"""Demo 08：Agent Skills —— 给 Agent 装一份「按需加载的说明书」。

【先看这段，再看代码】
· Skill 是什么：一个目录，里面必须有 SKILL.md（顶部 YAML front matter 写 name / description），
  还可以带脚本、模板、素材。它把「一类任务的做事流程」沉淀下来，可以被多个 Agent 复用。
· 与 Tool 的区别：
    - Tool 是可执行函数，JSON Schema 常驻上下文，模型随时调用；
    - Skill 是知识与流程，启动时只把 name / description / 目录路径放进 system prompt，
      模型判断相关后，才去读 SKILL.md（渐进式披露），再按说明调用工具或脚本。
· 与 MCP 的区别：MCP 解决「工具怎么跨进程接入」，Skill 解决「流程和资料怎么组织和按需加载」。

本 demo 注册了两个 skill：
    text-stats  —— 带脚本，真正执行统计（mock 下会完整跑通）
    reply-style —— 只有文字规范，演示 skill 也可以只是「做事风格」
运行：
    python demos/08_skill.py
没有 API key 时用离线 Mock 模型，按脚本模拟「读 SKILL.md -> 执行脚本 -> 总结」的链路。
"""

import asyncio
import json
import shlex
import sys
from pathlib import Path
from typing import Any

from agentscope.agent import ReActAgent
from agentscope.memory import InMemoryMemory
from agentscope.tool import Toolkit, execute_shell_command, view_text_file

from common import (
    banner,
    get_model_and_formatter,
    print_msg,
    resolve_provider,
    user,
)

DEMOS_DIR = Path(__file__).resolve().parent
SKILLS_DIR = DEMOS_DIR / "skills"
TEXT_STATS_DIR = SKILLS_DIR / "text-stats"
TEXT_STATS_MD = TEXT_STATS_DIR / "SKILL.md"
TEXT_STATS_SCRIPT = TEXT_STATS_DIR / "scripts" / "text_stats.py"
SAMPLE_FILE = TEXT_STATS_DIR / "assets" / "sample.txt"

BASE_PROMPT = (
    "你是一个严谨的数据分析助手。"
    "遇到专门任务时先查看可用的 Agent Skills，"
    "如果某个 skill 与任务相关，必须先读它的 SKILL.md，再严格按说明执行。"
)

# 离线 Mock 模型要执行的真实命令（真实模型会自己拼出类似命令）
SHELL_COMMAND = " ".join(
    [
        shlex.quote(sys.executable),
        shlex.quote(str(TEXT_STATS_SCRIPT)),
        "--file",
        shlex.quote(str(SAMPLE_FILE)),
        "--top",
        "5",
    ],
)


def mock_final_answer(messages: list[dict], tools: Any) -> str:
    """Mock 模型的最后一步：把上一次工具输出里的 JSON 变成自然语言。"""
    for message in reversed(messages):
        if message.get("role") != "tool":
            continue
        text = str(message.get("content", ""))
        if "<stdout>" not in text:
            continue
        stdout = text.split("<stdout>", 1)[1].split("</stdout>", 1)[0]
        try:
            stats = json.loads(stdout)
        except json.JSONDecodeError:
            return f"脚本执行完成，原始输出：\n{stdout}"
        top = "、".join(
            f"{item['term']}×{item['count']}" for item in stats["top_terms"][:3]
        )
        return (
            f"统计完成：{stats['words']} 个词、{stats['chars']} 个字符，"
            f"高频词是 {top}。"
        )
    return "（Mock）没有拿到脚本输出。"


# 每一步都对应真实模型的一个决策：先读说明书，再执行脚本，最后总结
MOCK_SCRIPT = [
    {
        "id": "call_read_skill",
        "name": "view_text_file",
        "input": {"file_path": str(TEXT_STATS_MD)},
    },
    {
        "id": "call_run_script",
        "name": "execute_shell_command",
        "input": {"command": SHELL_COMMAND},
    },
    mock_final_answer,
]


async def main() -> None:
    # ------------------------------------------------------------------
    # 1. 看看一个 skill 目录里有什么
    # ------------------------------------------------------------------
    banner("1. skill 目录结构")
    for path in sorted(SKILLS_DIR.rglob("*")):
        if path.is_file():
            relative = path.relative_to(SKILLS_DIR).as_posix()
            print(f"  skills/{relative}  ({path.stat().st_size} B)")

    # ------------------------------------------------------------------
    # 2. 注册 skill
    # ------------------------------------------------------------------
    banner("2. 注册 skill：只有索引进入 system prompt")
    toolkit = Toolkit()
    # 模型要读 SKILL.md、要跑脚本，所以这两个工具必须注册
    toolkit.register_tool_function(view_text_file)
    toolkit.register_tool_function(execute_shell_command)

    for skill_dir in sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir()):
        toolkit.register_agent_skill(str(skill_dir))

    print("已注册的 skill：", list(toolkit.skills))
    print("\n--- toolkit.get_agent_skill_prompt() 的内容 ---")
    print(toolkit.get_agent_skill_prompt())

    # ------------------------------------------------------------------
    # 3. 验证「索引 vs 全文」：正文并没有常驻上下文
    # ------------------------------------------------------------------
    banner("3. 渐进式披露：上下文里只有索引")
    model, formatter = get_model_and_formatter(stream=True, script=MOCK_SCRIPT)
    agent = ReActAgent(
        name="Analyst",
        sys_prompt=BASE_PROMPT,
        model=model,
        formatter=formatter,
        toolkit=toolkit,
        memory=InMemoryMemory(),
        max_iters=6,
    )

    skill_index = toolkit.get_agent_skill_prompt() or ""
    full_skill_md = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(SKILLS_DIR.rglob("SKILL.md"))
    )
    print(f"skill 索引：{len(skill_index)} 字符")
    print(f"所有 SKILL.md 全文：{len(full_skill_md)} 字符")
    print(f"最终 sys_prompt：{len(agent.sys_prompt)} 字符")
    print(
        "SKILL.md 正文是否常驻上下文：",
        "本 skill 自带一个统计脚本" in agent.sys_prompt,
    )
    print("→ 正文只在模型调用 view_text_file 时才被读进来。")

    # ------------------------------------------------------------------
    # 4. 让 Agent 用 skill 完成任务
    # ------------------------------------------------------------------
    banner("4. 让 Agent 用 skill 统计词频")
    reply = await agent(
        user(f"帮我统计 {SAMPLE_FILE.relative_to(DEMOS_DIR)} 的词频，并告诉我最常出现的 3 个词。"),
    )
    print_msg(reply)

    # ------------------------------------------------------------------
    # 5. 回看调用链
    # ------------------------------------------------------------------
    banner("5. 调用链（从 memory 里回看）")
    for message in await agent.memory.get_memory():
        if message.role == "system":
            for block in message.get_content_blocks("tool_result"):
                print(f"  ← 工具结果：{block['name']}")
            continue

        tool_uses = message.get_content_blocks("tool_use")
        for block in tool_uses:
            args = json.dumps(block["input"], ensure_ascii=False)
            print(f"  → 调用工具：{block['name']}  {args}")

        text = message.get_text_content()
        if message.role == "assistant" and text:
            print(f"  Agent 回答：{text}")

    # ------------------------------------------------------------------
    # 6. 小结
    # ------------------------------------------------------------------
    banner("小结")
    print(
        "· Skill = 目录 + SKILL.md（YAML front matter 必须有 name / description）；\n"
        "· register_agent_skill() 只把「名字 + 描述 + 路径」注入 prompt，正文按需读取；\n"
        "· skill 里可以放脚本/模板/素材，Agent 用普通工具（读文件、跑命令）去使用它们；\n"
        "· 新增 skill 不用改 Python 代码：放进目录、注册一下即可，多个 Agent 可复用。",
    )
    print(f"当前模型来源：{resolve_provider()}")


if __name__ == "__main__":
    asyncio.run(main())
