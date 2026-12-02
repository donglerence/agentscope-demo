"""Demo 08 的离线测试：不联网、不需要 API key，验证 skill 能被正确注册和使用。

测试分三层，由浅入深：
1. 契约层：skill 目录结构、SKILL.md 元数据、注册结果、prompt 里只有索引没有正文；
2. 脚本层：直接执行 skill 自带的统计脚本，校验输出字段与错误处理；
3. 链路层：用 MockChatModel 脚本驱动 ReActAgent，断言「读 SKILL.md -> 执行脚本 -> 回答」全部发生。

运行（二选一）：
    python demos/test_08_skill.py          # 自带极简 runner，零额外依赖
    .venv/bin/python -m pytest demos/test_08_skill.py -v   # 装了 pytest 时
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

DEMOS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DEMOS_DIR))  # 让 demo 里的 `from common import ...` 能被解析

from agentscope.agent import ReActAgent  # noqa: E402
from agentscope.memory import InMemoryMemory  # noqa: E402
from agentscope.message import Msg  # noqa: E402
from agentscope.tool import Toolkit, execute_shell_command, view_text_file  # noqa: E402

from common import get_model_and_formatter  # noqa: E402

SKILLS_DIR = DEMOS_DIR / "skills"
TEXT_STATS_DIR = SKILLS_DIR / "text-stats"
TEXT_STATS_MD = TEXT_STATS_DIR / "SKILL.md"
TEXT_STATS_SCRIPT = TEXT_STATS_DIR / "scripts" / "text_stats.py"
SAMPLE_FILE = TEXT_STATS_DIR / "assets" / "sample.txt"


def _load_demo():
    """以模块方式加载 08_skill.py，复用它的 MOCK_SCRIPT / SHELL_COMMAND。"""
    spec = importlib.util.spec_from_file_location("demo08_skill", DEMOS_DIR / "08_skill.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


demo = _load_demo()


def _build_toolkit() -> Toolkit:
    toolkit = Toolkit()
    toolkit.register_tool_function(view_text_file)
    toolkit.register_tool_function(execute_shell_command)
    for skill_dir in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
        toolkit.register_agent_skill(str(skill_dir))
    return toolkit


def _run_script(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TEXT_STATS_SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


# ------------------------------------------------------------------ 1. 契约层


def test_skill_dirs_are_registrable() -> None:
    """每个 skill 目录都能被 register_agent_skill 接受，且 name 唯一。"""
    toolkit = _build_toolkit()
    assert set(toolkit.skills) == {"text-stats", "reply-style"}

    for name, skill in toolkit.skills.items():
        assert (Path(skill["dir"]) / "SKILL.md").is_file(), f"{name} 缺少 SKILL.md"
        assert skill["description"].strip(), f"{name} 的描述为空"


def test_prompt_contains_index_only() -> None:
    """system prompt 里只有索引，不含 SKILL.md 正文（渐进式披露）。"""
    toolkit = _build_toolkit()
    prompt = toolkit.get_agent_skill_prompt() or ""

    assert "text-stats" in prompt
    assert str(TEXT_STATS_MD) in prompt
    assert "本 skill 自带一个统计脚本" not in prompt


def test_agent_sys_prompt_is_index_only() -> None:
    """ReActAgent 初始化的 system prompt 同样是索引，正文要靠工具读取。"""
    model, formatter = get_model_and_formatter(stream=True, script=[], provider="mock")
    agent = ReActAgent(
        name="Analyst",
        sys_prompt=demo.BASE_PROMPT,
        model=model,
        formatter=formatter,
        toolkit=_build_toolkit(),
        memory=InMemoryMemory(),
    )
    assert "text-stats" in agent.sys_prompt
    assert "本 skill 自带一个统计脚本" not in agent.sys_prompt


# ------------------------------------------------------------------ 2. 脚本层


def test_script_reports_consistent_stats() -> None:
    """脚本返回的数字要能被独立复算出来，而不是写死的。"""
    proc = _run_script("--file", str(SAMPLE_FILE), "--top", "3")
    assert proc.returncode == 0, proc.stderr

    stats = json.loads(proc.stdout)
    text = SAMPLE_FILE.read_text(encoding="utf-8")

    assert stats["lines"] == len(text.splitlines())
    assert stats["chars"] == len(text)
    assert stats["chars_without_spaces"] == len(re.sub(r"\s", "", text))
    assert stats["words"] == stats["english_words"] + stats["cjk_chars"]

    counts = [item["count"] for item in stats["top_terms"]]
    assert len(stats["top_terms"]) == 3
    assert counts == sorted(counts, reverse=True)
    assert stats["top_terms"][0]["term"] == "skill"


def test_script_fails_loudly_on_missing_file() -> None:
    """SKILL.md 要求脚本失败时原样上报 stderr，这里验证确实会失败。"""
    proc = _run_script("--file", str(SAMPLE_FILE) + ".missing")
    assert proc.returncode == 1
    assert "文件不存在" in proc.stderr


# ------------------------------------------------------------------ 3. 链路层


def _tool_calls(messages) -> list[tuple[str, dict]]:
    calls = []
    for message in messages:
        for block in message.get_content_blocks("tool_use"):
            calls.append((block["name"], block["input"]))
    return calls


def test_agent_reads_skill_then_runs_script() -> None:
    """离线端到端：Agent 先读 SKILL.md，再跑脚本，最后用真实输出回答。"""
    model, formatter = get_model_and_formatter(
        stream=True,
        script=demo.MOCK_SCRIPT,
        provider="mock",
    )
    agent = ReActAgent(
        name="Analyst",
        sys_prompt=demo.BASE_PROMPT,
        model=model,
        formatter=formatter,
        toolkit=_build_toolkit(),
        memory=InMemoryMemory(),
        max_iters=6,
    )
    # 测试里关掉 Agent 的控制台输出，只保留断言结果
    agent.set_console_output_enabled(False)

    reply = asyncio.run(
        agent(Msg(name="user", role="user", content="统计 sample.txt 的词频")),
    )

    calls = _tool_calls(asyncio.run(agent.memory.get_memory()))
    assert ("view_text_file", {"file_path": str(TEXT_STATS_MD)}) in calls
    assert any(name == "execute_shell_command" for name, _ in calls)

    stats = json.loads(_run_script("--file", str(SAMPLE_FILE), "--top", "5").stdout)
    answer = reply.get_text_content() or ""
    assert str(stats["words"]) in answer
    assert str(stats["chars"]) in answer


if __name__ == "__main__":
    tests = [
        (name, func)
        for name, func in sorted(globals().items())
        if name.startswith("test_") and callable(func)
    ]
    failures = 0
    for name, func in tests:
        try:
            func()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
        else:
            print(f"PASS {name}")

    summary = "全部通过" if not failures else f"{failures} 个失败"
    print(f"\n{len(tests)} 个测试，{summary}")
    sys.exit(1 if failures else 0)
