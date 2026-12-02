"""Demo 05：路由（Routing）与转交（Handoff）。

真实业务里，一个 Agent 很难同时精通所有领域。常见做法是：
    先用一个「分诊 Agent」判断意图（结构化输出）-> 把对话转交给对应的专家 Agent。

知识点：
1. structured_model 输出可以直接驱动程序分支（这就是「路由」）；
2. handoff 的本质是「把上下文交给另一个 Agent」，用 MsgHub 广播历史即可；
3. 一定要处理兜底分支（例如转人工），不要让流程卡死。

运行：
    python demos/05_routing_handoff.py
"""

import asyncio
from typing import Literal

from pydantic import BaseModel, Field

from agentscope.agent import ReActAgent
from agentscope.message import Msg
from agentscope.pipeline import MsgHub

from common import banner, get_model_and_formatter, print_msg, user


class RouteDecision(BaseModel):
    """分诊结果。"""

    intent: Literal["退款", "技术故障", "账单咨询", "其他"] = Field(
        description="用户诉求所属类别",
    )
    reason: str = Field(description="做出该判断的简要理由")


# 离线 Mock：分诊 Agent 直接给出结构化结果
TRIAGE_STRUCTURED = {
    "intent": "退款",
    "reason": "用户明确表示商品损坏并要求退货退款",
}

SPECIALISTS = {
    "退款": (
        "你是售后专员，负责退款与退货流程。",
        ["已核实订单，为您创建退货退款工单（编号 R20261125），仓库签收后 3 天内原路退款。"],
    ),
    "技术故障": (
        "你是技术支持工程师，负责排查产品故障。",
        ["请先长按电源键 10 秒重启；若仍无法开机，我为您安排换新。"],
    ),
    "账单咨询": (
        "你是财务客服，负责账单与发票问题。",
        ["您的账单已核对：本月订阅费 39 元，发票可在「设置-发票」中开具。"],
    ),
}


def build_specialist(intent: str) -> ReActAgent:
    sys_prompt, script = SPECIALISTS[intent]
    model, formatter = get_model_and_formatter(stream=False, script=script)
    return ReActAgent(
        name=f"{intent}专员",
        sys_prompt=sys_prompt,
        model=model,
        formatter=formatter,
    )


async def triage_and_handoff(user_text: str, structured: dict) -> None:
    banner(f"用户输入：{user_text}")

    # 1) 分诊：用结构化输出得到可编程的意图
    triage_model, triage_formatter = get_model_and_formatter(
        stream=False,
        script=["我来判断一下用户的诉求。"],
        structured_output=structured,
    )
    triage = ReActAgent(
        name="分诊台",
        sys_prompt="你负责判断用户诉求类型，不需要解决问题本身。",
        model=triage_model,
        formatter=triage_formatter,
    )
    triage.set_console_output_enabled(False)
    decision_msg = await triage(user(user_text), structured_model=RouteDecision)
    decision = RouteDecision(**decision_msg.metadata)
    print(f"分诊结果：{decision.intent}（理由：{decision.reason}）")

    # 2) 路由：命中专家 or 兜底转人工
    if decision.intent not in SPECIALISTS:
        print("→ 未命中任何专家，转人工坐席（兜底分支）")
        return

    specialist = build_specialist(decision.intent)
    specialist.set_console_output_enabled(False)
    print(f"→ 转交给 {specialist.name}")

    # 3) Handoff：把「用户原话 + 分诊结论」作为共享上下文交给专家
    async with MsgHub(
        participants=[specialist],
        announcement=[
            user(user_text),
            Msg(
                name="分诊台",
                role="assistant",
                content=f"分诊结论：{decision.intent}。{decision.reason}",
            ),
        ],
    ):
        print_msg(await specialist())

    print("\n该专家看到的对话历史：")
    for msg in await specialist.memory.get_memory():
        text = msg.get_text_content()
        if text:
            print(f"  - {msg.name}: {text}")


async def main() -> None:
    await triage_and_handoff(
        "我上周买的耳机坏了，想退货退款。",
        TRIAGE_STRUCTURED,
    )
    await triage_and_handoff(
        "你们公司股票明天会涨吗？",
        {"intent": "其他", "reason": "与售后业务无关"},
    )

    banner("提示")
    print(
        "· 路由的判断依据可以是结构化输出、关键词、向量检索，甚至另一个模型；\n"
        "· handoff 不要求用 MsgHub，把历史消息显式写进新 Agent 的 memory 也一样；\n"
        "· 生产环境记得限制转交次数，避免多个 Agent 之间来回踢皮球。",
    )


if __name__ == "__main__":
    asyncio.run(main())
