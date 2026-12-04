"""Demo 10：代码型 Skill 包 —— 两个 skill 各自的目录结构，以及合并后的效果。

【和 demo 08 / 09 的区别】
· 08 的 skill 是「说明书 + 脚本」，模型要用 shell 去执行脚本；
· 09 的 skill 是「业务手册 + 计算器脚本」，同样是脚本驱动；
· 本 demo 的 skill 是 **Python 包**：工具就是函数，直接注册进 Toolkit，不经过 shell。

【目录约定】每个 skill 文件夹都有这五样东西：
    <skill>/
    ├── skill.yaml      元数据 + 工具清单（唯一事实来源）
    ├── SKILL.md        给模型看的说明书（front matter: name / description）
    ├── __init__.py     读 skill.yaml → 批量注册工具
    ├── tools/          真正的工具实现（含 __init__.py）
    └── __pycache__/    Python  import 时自动生成，不是手写的

【三个包】
    file_ops        get_file_info / read_lines
    text_ops        count_terms / scan_sensitive
    workspace_ops   ← 前两者合并，4 个工具，做「提交前自检」

运行：
    python demos/10_skill_package.py
没有 API key 时用离线 Mock 模型，端到端链路仍然完整跑通。
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

DEMOS_DIR = Path(__file__).resolve().parent
PACKAGES_DIR = DEMOS_DIR / "skill_packages"
sys.path.insert(0, str(PACKAGES_DIR))

from agentscope.agent import ReActAgent  # noqa: E402
from agentscope.memory import InMemoryMemory  # noqa: E402
from agentscope.tool import Toolkit  # noqa: E402

import file_ops  # noqa: E402
import text_ops  # noqa: E402
import workspace_ops  # noqa: E402
from common import (  # noqa: E402
    banner,
    get_model_and_formatter,
    print_msg,
    resolve_provider,
    user,
)

PREFLIGHT_FILE = workspace_ops.SKILL_DIR / "assets" / "preflight.env"

BASE_PROMPT = (
    "你是一个严谨的发布助手。做任何判断前先调用工具拿真实数据，"
    "并在回答里严格遵守 workspace_ops 的 SKILL.md 要求。"
)


def mock_final_answer(messages: list[dict], tools: Any) -> str:
    """Mock 模型最后一步：把两个工具返回的 JSON 拼成一句人话。"""
    scan: dict | None = None
    info: dict | None = None
    for message in reversed(messages):
        if message.get("role") != "tool":
            continue
        try:
            payload = json.loads(str(message.get("content", "")))
        except json.JSONDecodeError:
            continue
        if scan is None and "hits" in payload:
            scan = payload
        elif info is None and "sha256" in payload:
            info = payload
        if scan is not None and info is not None:
            break

    if scan is None or info is None:
        return "（Mock）没拿到完整的工具结果。"

    kinds = "、".join(sorted({hit["kind"] for hit in scan["hits"]})) or "无"
    conclusion = "不能直接提交" if scan["risk"] == "high" else "可以提交"
    return (
        f"{conclusion}：命中 {scan['count']} 处（{kinds}），风险 {scan['risk']}；"
        f"文件 {info['lines']} 行 / {info['size_bytes']} 字节，"
        f"sha256 {info['sha256']}。先把密钥换成占位符再推。"
    )


MOCK_SCRIPT = [
    {
        "id": "call_scan",
        "name": "scan_sensitive",
        "input": {"path": str(PREFLIGHT_FILE)},
    },
    {
        "id": "call_info",
        "name": "get_file_info",
        "input": {"path": str(PREFLIGHT_FILE)},
    },
    mock_final_answer,
]


def show_tree() -> None:
    """打印三个 skill 文件夹的真实内容，__pycache__ 单独标注。"""
    for pkg in (file_ops, text_ops, workspace_ops):
        print(f"\n{pkg.SKILL_DIR.name}/")
        for path in sorted(pkg.SKILL_DIR.rglob("*")):
            rel = path.relative_to(pkg.SKILL_DIR).as_posix()
            if "__pycache__" in rel:
                continue
            print(f"  {rel}{'/' if path.is_dir() else ''}")
        pycache = sorted(pkg.SKILL_DIR.rglob("__pycache__"))
        print(f"  __pycache__/  ({len(pycache)} 处，import 时自动生成)")


async def main() -> None:
    # ------------------------------------------------------------------
    # 1. 目录结构
    # ------------------------------------------------------------------
    banner("1. 三个 skill 文件夹长什么样")
    show_tree()

    # ------------------------------------------------------------------
    # 2. skill.yaml 是工具清单的唯一事实来源
    # ------------------------------------------------------------------
    banner("2. skill.yaml：元数据 + 工具清单")
    for pkg in (file_ops, text_ops, workspace_ops):
        manifest = pkg.load_manifest()
        tools = [item["name"] for item in manifest["tools"]]
        merged = manifest.get("merged_from")
        extra = f"，合并自 {merged}" if merged else ""
        print(f"{manifest['name']:<14} v{manifest['version']}  tools={tools}{extra}")

    # ------------------------------------------------------------------
    # 3. 单独注册：每个 skill 只带来自己的工具
    # ------------------------------------------------------------------
    banner("3. 分别注册两个 skill")
    file_toolkit = Toolkit()
    file_names = file_ops.register_tools(file_toolkit)
    text_toolkit = Toolkit()
    text_names = text_ops.register_tools(text_toolkit)

    print("file_ops ->", file_names)
    print("text_ops ->", text_names)
    print("\nfile_ops 生成的 JSON Schema 之一：")
    schema = next(
        s for s in file_toolkit.get_json_schemas()
        if s["function"]["name"] == "get_file_info"
    )
    print(json.dumps(schema, indent=2, ensure_ascii=False))

    # ------------------------------------------------------------------
    # 4. 合并：一个包同时提供两边的能力
    # ------------------------------------------------------------------
    banner("4. 合并后的 workspace_ops")
    merged_toolkit = Toolkit()
    merged_names = workspace_ops.register_tools(merged_toolkit)

    print("合并后注册到的工具：", merged_names)
    print("是否等于两者并集：", set(merged_names) == set(file_names) | set(text_names))
    print("数量：单独 2 + 2，合并 1 次注册 4 个")

    # ------------------------------------------------------------------
    # 5. 端到端：用合并后的 skill 做「提交前自检」
    # ------------------------------------------------------------------
    banner("5. 让 Agent 用合并后的 skill 做提交前自检")
    model, formatter = get_model_and_formatter(
        stream=True,
        script=MOCK_SCRIPT,
        provider="mock",
    )
    agent = ReActAgent(
        name="ReleaseBot",
        sys_prompt=BASE_PROMPT,
        model=model,
        formatter=formatter,
        toolkit=merged_toolkit,
        memory=InMemoryMemory(),
        max_iters=6,
    )
    agent.set_console_output_enabled(True)

    reply = await agent(
        user(f"我要提交 {PREFLIGHT_FILE.name}，帮我确认能不能推。"),
    )
    print_msg(reply)

    # ------------------------------------------------------------------
    # 6. 同一个文件夹也能喂给 agentscope 的 skill 索引机制
    # ------------------------------------------------------------------
    banner("6. 合并后别重复注册：索引里应该只剩一个入口")
    # 错误示范：合并了还把两个源包一起注册 → 三份 description 互相竞争
    wrong = Toolkit()
    for pkg in (file_ops, text_ops, workspace_ops):
        wrong.register_agent_skill(str(pkg.SKILL_DIR))
    wrong_prompt = wrong.get_agent_skill_prompt() or ""

    # 正确做法：只注册合并版
    right = Toolkit()
    right.register_agent_skill(str(workspace_ops.SKILL_DIR))
    right_prompt = right.get_agent_skill_prompt() or ""

    print(
        f"合并版 + 两个源包：{len(wrong.skills)} 个 skill，"
        f"索引 {len(wrong_prompt)} 字符，{wrong_prompt.count('## ')} 条",
    )
    print(
        f"只注册合并版    ：{len(right.skills)} 个 skill，"
        f"索引 {len(right_prompt)} 字符，{right_prompt.count('## ')} 条",
    )
    print("\n模型能看到的全部内容（就这么多）：")
    print(right_prompt)
    print(
        "\n模型靠这段 description 自己判断要不要用这个 skill ——"
        "不需要额外写「意图识别」模块。",
    )

    # ------------------------------------------------------------------
    # 7. 小结
    # ------------------------------------------------------------------
    banner("小结")
    print(
        "· 代码型 skill = skill.yaml（清单）+ SKILL.md（说明书）+ tools/（函数）+ __init__.py（注册）；\n"
        "· register_tools() 读 yaml 批量注册，加工具只改 yaml + 加函数；\n"
        "· 合并 = 工具实现原样搬入 + yaml 取并集 + merged_from 记来源，行为与源 skill 一致；\n"
        "· 合并后只注册合并版，别再注册源包，否则索引里三份描述互相竞争；\n"
        "· 路由不靠代码：模型读 description 决定用不用，所以 description 要覆盖所有触发词；\n"
        "· __pycache__ 是 import 产生的字节码缓存，不要提交（.gitignore 已忽略）。",
    )
    print(f"当前模型来源：{resolve_provider()}")


if __name__ == "__main__":
    asyncio.run(main())
