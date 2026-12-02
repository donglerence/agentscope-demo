"""Demo 09：用「银行贷款预审」看懂 Agent Skill（08 的简化版）。

一句话理解 Skill：
    Skill = 一个文件夹，里面放一本「业务手册」SKILL.md，可以再配一个「计算器」脚本。
    Agent 平时只记得「有这本手册、是干嘛的」，真办这项业务时才翻开手册照着做。

类比银行柜台：
    柜员（Agent）不会把所有业务手册背下来，只记得「贷款预审手册在 3 号抽屉」。
    客户来办贷款 → 柜员翻开手册 → 用计算器算 → 按手册格式给结论。

文件：
    skills_bank/loan-precheck/
    ├── SKILL.md                ← 手册：预审规则、怎么调脚本、回答格式
    └── scripts/loan_check.py   ← 计算器：算月供、负债收入比，给出结论

运行：
    python demos/09_skill_bank.py
"""

import asyncio
import json
import shlex
import sys
from pathlib import Path

from agentscope.agent import ReActAgent
from agentscope.memory import InMemoryMemory
from agentscope.tool import Toolkit, execute_shell_command, view_text_file

from common import banner, get_model_and_formatter, resolve_provider, user

SKILL_DIR = Path(__file__).resolve().parent / "skills_bank" / "loan-precheck"
SKILL_MD = SKILL_DIR / "SKILL.md"
SCRIPT = SKILL_DIR / "scripts" / "loan_check.py"

# 客户的申请信息：改这里的数字，看预审结论怎么变
APPLICATION = {"income": 20000, "debt": 3000, "amount": 200000, "months": 36, "rate": 4.5}

QUESTION = (
    f"客户月收入 {APPLICATION['income']} 元，现有每月还款 {APPLICATION['debt']} 元，"
    f"想申请 {APPLICATION['amount']} 元消费贷，期限 {APPLICATION['months']} 个月，"
    f"年利率 {APPLICATION['rate']}%，请帮我做贷款预审。"
)


# ----------------------------------------------------------------------
# 离线 Mock 模型的「剧本」
# 没有 API key 时，用它模拟真实大模型会做的 3 步；有 key 时由真实模型自己决定，这段不起作用。
# ----------------------------------------------------------------------
def answer_from_script_output(messages: list[dict], tools) -> str:
    """第 3 步：把脚本输出的 JSON 按 SKILL.md 规定的格式翻译成人话。"""
    tool_output = next(
        str(m["content"]) for m in reversed(messages) if "<stdout>" in str(m.get("content", ""))
    )
    result = json.loads(tool_output.split("<stdout>")[1].split("</stdout>")[0])
    return (
        f"预审结论：{result['decision']}\n"
        f"- 新增月供：{result['monthly_payment']} 元\n"
        f"- 负债收入比：{result['dti_percent']}%\n"
        f"- 原因：{'；'.join(result['reasons'])}\n"
        "（预审结果仅供参考，最终以审批结果为准）"
    )


RUN_SCRIPT = " ".join(
    [shlex.quote(sys.executable), shlex.quote(str(SCRIPT))]
    + [f"--{key} {value}" for key, value in APPLICATION.items()],
)

MOCK_SCRIPT = [
    # 第 1 步：翻开手册
    {"id": "step1", "name": "view_text_file", "input": {"file_path": str(SKILL_MD)}},
    # 第 2 步：按手册调用计算器
    {"id": "step2", "name": "execute_shell_command", "input": {"command": RUN_SCRIPT}},
    # 第 3 步：按手册格式回答
    answer_from_script_output,
]


async def main() -> None:
    # 1. 准备工具箱：两个通用工具 + 一个 skill
    banner("1. 注册 skill")
    toolkit = Toolkit()
    toolkit.register_tool_function(view_text_file)  # 让 Agent 能「翻手册」
    toolkit.register_tool_function(execute_shell_command)  # 让 Agent 能「用计算器」
    toolkit.register_agent_skill(str(SKILL_DIR))  # 告诉 Agent「有这本手册」
    print("已注册：", list(toolkit.skills))

    # 2. 关键点：Agent 一开始只看到手册的「封面」，看不到正文
    banner("2. Agent 一开始只知道这些（手册封面，不是全文）")
    print(toolkit.get_agent_skill_prompt())

    # 3. 客户来办业务
    banner("3. 客户来办贷款预审")
    print("客户经理：", QUESTION)

    model, formatter = get_model_and_formatter(script=MOCK_SCRIPT)
    agent = ReActAgent(
        name="信贷助手",
        sys_prompt=(
            "你是银行信贷预审助手。办理业务前先看有没有相关的 skill，"
            "有的话先读它的 SKILL.md，再严格按手册执行。"
        ),
        model=model,
        formatter=formatter,
        toolkit=toolkit,
        memory=InMemoryMemory(),
        max_iters=6,
    )
    agent.set_console_output_enabled(False)  # 关掉框架自带的大段日志，下面自己打印关键步骤
    reply = await agent(user(QUESTION))

    # 4. 回看 Agent 做了哪几步
    banner("4. Agent 做了哪几步")
    step = 0
    for msg in await agent.memory.get_memory():
        for block in msg.get_content_blocks("tool_use"):
            step += 1
            if block["name"] == "view_text_file":
                print(f"  第 {step} 步：翻开手册  → 读取 {Path(block['input']['file_path']).name}")
            else:
                print(f"  第 {step} 步：用计算器  → {block['input']['command']}")
    print(f"  第 {step + 1} 步：按手册格式回答客户经理")

    banner("5. 最终回答")
    print(reply.get_text_content())

    banner("小结")
    print(
        "· Skill 就是一个文件夹：SKILL.md（业务手册）+ 可选脚本（计算器）；\n"
        "· 注册后 Agent 只看到名字和描述，用到时才去读正文 → 省上下文；\n"
        "· 业务规则变了，改 SKILL.md 或脚本就行，不用改 Agent 的 Python 代码。",
    )
    print(f"当前模型来源：{resolve_provider()}")


if __name__ == "__main__":
    asyncio.run(main())
