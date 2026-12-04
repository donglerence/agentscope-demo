"""Demo 10 的离线测试：验证代码型 skill 包的目录约定、注册、合并一致性。

覆盖：
1. 目录约定：skill.yaml / SKILL.md / __init__.py / tools/__init__.py 都在；
2. 注册一致：register_tools() 注册出的工具 == skill.yaml 里的清单；
3. 合并正确：workspace_ops 的工具是 file_ops + text_ops 的并集，且记录了来源；
4. 行为一致：合并包里的工具与源包对同一输入给出完全相同的结果；
5. 安全：scan_sensitive 只返回掩码，不泄露完整密钥；
6. 端到端：用合并后的 skill 跑完「扫描 → 查信息 → 结论」。

运行（二选一）：
    .venv/bin/python demos/test_10_skill_package.py
    .venv/bin/python -m pytest demos/test_10_skill_package.py -v
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import yaml

DEMOS_DIR = Path(__file__).resolve().parent
PACKAGES_DIR = DEMOS_DIR / "skill_packages"
sys.path.insert(0, str(PACKAGES_DIR))
sys.path.insert(0, str(DEMOS_DIR))

from agentscope.memory import InMemoryMemory  # noqa: E402
from agentscope.message import Msg  # noqa: E402
from agentscope.agent import ReActAgent  # noqa: E402
from agentscope.tool import Toolkit  # noqa: E402

import file_ops  # noqa: E402
import text_ops  # noqa: E402
import workspace_ops  # noqa: E402
from common import get_model_and_formatter  # noqa: E402
from file_ops.tools import file_tools as src_file_tools  # noqa: E402
from text_ops.tools import text_tools as src_text_tools  # noqa: E402
from workspace_ops.tools import file_tools as merged_file_tools  # noqa: E402
from workspace_ops.tools import text_tools as merged_text_tools  # noqa: E402

ALL_PACKAGES = (file_ops, text_ops, workspace_ops)
PREFLIGHT_FILE = workspace_ops.SKILL_DIR / "assets" / "preflight.env"
LEAKY_FILE = text_ops.SKILL_DIR / "assets" / "leaky.env"


def _tool_names(pkg) -> list[str]:
    toolkit = Toolkit()
    return pkg.register_tools(toolkit)


def _payload(response) -> dict:
    return json.loads(response.content[0]["text"])


# ------------------------------------------------------------ 1. 目录约定


def test_package_layout() -> None:
    """每个 skill 文件夹都要有完整的五件套（__pycache__ 由 import 生成）。"""
    for pkg in ALL_PACKAGES:
        root = pkg.SKILL_DIR
        for rel in ("skill.yaml", "SKILL.md", "__init__.py", "tools/__init__.py"):
            assert (root / rel).is_file(), f"{root.name} 缺少 {rel}"
        assert any((root / "tools").glob("*.py")), f"{root.name}/tools 里没有实现文件"


def test_skill_md_matches_manifest() -> None:
    """SKILL.md 的 front matter 必须与 skill.yaml 的 name 一致，且能被 register_agent_skill 接受。"""
    for pkg in ALL_PACKAGES:
        manifest = pkg.load_manifest()
        front = yaml.safe_load(
            (pkg.SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").split("---")[1],
        )
        assert front["name"] == manifest["name"], pkg.SKILL_DIR.name
        assert front["description"].strip()

        toolkit = Toolkit()
        toolkit.register_agent_skill(str(pkg.SKILL_DIR))
        assert manifest["name"] in toolkit.skills


# ------------------------------------------------------------ 2. 注册一致


def test_manifest_matches_registered_tools() -> None:
    """yaml 里写的工具，必须就是实际注册成功的那几个，数量也要对上。"""
    for pkg in ALL_PACKAGES:
        expected = [item["name"] for item in pkg.load_manifest()["tools"]]
        assert _tool_names(pkg) == expected, pkg.SKILL_DIR.name


def test_skill_md_documents_every_tool() -> None:
    """合并 SKILL.md 时最容易漏工具：清单里每个工具都必须能在文档里找到。"""
    for pkg in ALL_PACKAGES:
        md = (pkg.SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for item in pkg.load_manifest()["tools"]:
            assert item["name"] in md, f"{pkg.SKILL_DIR.name}/SKILL.md 没写 {item['name']}"


def test_skill_index_is_single_entry() -> None:
    """合并后只注册合并版：索引里只有 1 条，且描述覆盖全部能力的关键词。

    模型就是靠这段 description 决定用不用这个 skill，
    所以关键词缺一个，就等于那个能力对模型不存在。
    """
    toolkit = Toolkit()
    toolkit.register_agent_skill(str(workspace_ops.SKILL_DIR))
    prompt = toolkit.get_agent_skill_prompt() or ""

    assert prompt.count("## ") == 1, "索引里出现了多条 skill"
    for keyword in ("文件", "密钥", "词频", "按行"):
        assert keyword in prompt, f"description 缺少触发词：{keyword}"


# ------------------------------------------------------------ 3. 合并正确


def test_merged_is_union_of_sources() -> None:
    """合并包 = 两个源包的并集，并且 merged_from 记录了来源。"""
    merged = set(_tool_names(workspace_ops))
    assert merged == set(_tool_names(file_ops)) | set(_tool_names(text_ops))

    manifest = workspace_ops.load_manifest()
    assert manifest["merged_from"] == ["file_ops", "text_ops"]

    modules = {item["module"] for item in manifest["tools"]}
    assert modules == {"tools.file_tools", "tools.text_tools"}


# ------------------------------------------------------------ 4. 行为一致


def test_merged_tools_behave_like_sources() -> None:
    """合并只是搬运，不是重写：同一输入必须得到完全相同的 JSON。"""
    pairs = [
        (src_file_tools.get_file_info, merged_file_tools.get_file_info),
        (src_file_tools.read_lines, merged_file_tools.read_lines),
        (src_text_tools.scan_sensitive, merged_text_tools.scan_sensitive),
    ]
    for source, merged in pairs:
        assert source(str(PREFLIGHT_FILE)).content == merged(str(PREFLIGHT_FILE)).content


# ------------------------------------------------------------ 5. 安全


def test_scan_sensitive_masks_secrets() -> None:
    """命中结果只给掩码预览，完整密钥不能出现在工具返回里。"""
    payload = _payload(
        merged_text_tools.scan_sensitive(str(LEAKY_FILE)),
    )
    assert payload["risk"] == "high"
    assert {hit["kind"] for hit in payload["hits"]} >= {"API key", "邮箱地址"}

    raw = LEAKY_FILE.read_text(encoding="utf-8")
    secret = next(
        token for token in raw.split() if token.startswith("DASHSCOPE_API_KEY=")
    ).split("=", 1)[1]
    assert secret not in json.dumps(payload, ensure_ascii=False)
    assert any("***" in hit["preview"] for hit in payload["hits"])


def test_scan_reports_missing_file() -> None:
    """文件不存在时返回 error 字段，而不是抛异常。"""
    payload = _payload(
        merged_text_tools.scan_sensitive(str(PREFLIGHT_FILE) + ".nope"),
    )
    assert "error" in payload


# ------------------------------------------------------------ 6. 端到端


def _load_demo():
    spec = importlib.util.spec_from_file_location(
        "demo10_skill_package",
        DEMOS_DIR / "10_skill_package.py",
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_merged_skill_end_to_end() -> None:
    """用合并后的 skill 跑完整链路：先扫描，再查信息，最后给出结论。"""
    demo = _load_demo()
    model, formatter = get_model_and_formatter(
        stream=True,
        script=demo.MOCK_SCRIPT,
        provider="mock",
    )
    toolkit = Toolkit()
    workspace_ops.register_tools(toolkit)

    agent = ReActAgent(
        name="ReleaseBot",
        sys_prompt=demo.BASE_PROMPT,
        model=model,
        formatter=formatter,
        toolkit=toolkit,
        memory=InMemoryMemory(),
        max_iters=6,
    )
    agent.set_console_output_enabled(False)

    reply = asyncio.run(
        agent(Msg(name="user", role="user", content="这个文件能不能提交？")),
    )

    called = [
        block["name"]
        for message in asyncio.run(agent.memory.get_memory())
        for block in message.get_content_blocks("tool_use")
    ]
    assert called == ["scan_sensitive", "get_file_info"]

    answer = reply.get_text_content() or ""
    info = _payload(
        merged_file_tools.get_file_info(str(PREFLIGHT_FILE)),
    )
    assert "不能直接提交" in answer
    assert str(info["sha256"]) in answer
    assert str(info["lines"]) in answer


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
