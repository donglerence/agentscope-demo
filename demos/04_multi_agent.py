"""Demo 04：多智能体协作 —— MsgHub 广播 + Pipeline 编排。

知识点：
1. 多智能体场景要用 *MultiAgentFormatter，让模型能区分「谁在说话」；
2. MsgHub 是一个异步上下文管理器：进入后所有参与者的回复会自动广播给其他人，
   不用手动把消息一个个喂给下一个 Agent；
3. sequential_pipeline：串行链式，上一个 Agent 的输出 = 下一个 Agent 的输入；
4. fanout_pipeline：同一问题同时分发给多个 Agent，再收集所有回答。

运行：
    python demos/04_multi_agent.py
"""

import asyncio

from agentscope.agent import ReActAgent
from agentscope.message import Msg
from agentscope.pipeline import MsgHub, fanout_pipeline, sequential_pipeline

from common import banner, get_model_and_formatter, print_msg, user

TOPIC = "我们是否应该上线一个 AI 客服机器人？"

# 每个 Agent 独立的离线脚本（换成真实模型后这些脚本会被忽略）
PRODUCT_SCRIPT = ["从产品角度：AI 客服能覆盖约 70% 的常见问题，建议先灰度 10% 流量验证满意度。"]
TECH_SCRIPT = ["从技术角度：需要对接工单系统，预计 2 人月；主要风险是多轮上下文丢失。"]
LEGAL_SCRIPT = ["从法务角度：用户对话属于个人信息，训练前必须脱敏，并保留人工兜底通道。"]
JUDGE_SCRIPT = ["结论：建议小范围试点，前提是完成数据脱敏并保留人工兜底，两项都满足后再扩大。"]

DEBATERS = [
    ("产品经理", "你是一位注重用户体验和落地节奏的产品经理。", PRODUCT_SCRIPT),
    ("技术负责人", "你是一位关注架构风险和工作量的技术负责人。", TECH_SCRIPT),
    ("法务顾问", "你是一位谨慎的合规律师，关注个人信息保护。", LEGAL_SCRIPT),
]


def create_agent(name: str, sys_prompt: str, script: list[str]) -> ReActAgent:
    """创建一个使用多智能体格式化器的 ReAct Agent。"""
    model, formatter = get_model_and_formatter(
        stream=False,
        multi_agent=True,
        script=script,
    )
    return ReActAgent(
        name=name,
        sys_prompt=sys_prompt,
        model=model,
        formatter=formatter,
    )


async def part_a_msghub() -> None:
    banner("Part A：圆桌讨论（MsgHub 自动广播）")
    agents = [create_agent(*item) for item in DEBATERS]
    judge = create_agent("主持人", "你负责总结多方观点并给出决策建议。", JUDGE_SCRIPT)

    async with MsgHub(
        participants=[*agents, judge],
        announcement=Msg(
            name="user",
            role="user",
            content=f"议题：{TOPIC} 请每人用一句话给出你的专业意见。",
        ),
    ):
        for agent in agents:
            await agent()  # 不需要把上一个人的话手动传下去
        await judge(Msg(name="user", role="user", content="请总结并给出结论。"))

    banner("主持人看到的记忆（说明广播机制生效了）")
    for msg in await judge.memory.get_memory():
        text = msg.get_text_content()
        if text and msg.name != "主持人":
            print(f"- {msg.name}: {text[:60]}")


async def part_b_pipelines() -> None:
    banner("Part B：fanout_pipeline 并行收集观点")
    parallel_agents = [create_agent(*item) for item in DEBATERS]
    for agent in parallel_agents:
        agent.set_console_output_enabled(False)  # 关闭内置打印，改为收集返回值
    replies = await fanout_pipeline(
        agents=parallel_agents,
        msg=user(f"请评估：{TOPIC}"),
        enable_gather=True,  # True=并发调用，False=顺序调用
    )
    for reply in replies:
        print_msg(reply)

    banner("Part B：sequential_pipeline 串联「汇总」环节")
    summarizer = create_agent(
        "汇总",
        "你把多位专家的意见压缩成一条可执行结论。",
        ["三位专家的意见已汇总：先做灰度试点，同时补齐数据脱敏和人工兜底，再决定是否全量。"],
    )
    summarizer.set_console_output_enabled(False)
    final = await sequential_pipeline(
        agents=[summarizer],
        msg=user(
            "以下是三位专家的意见，请汇总：\n"
            + "\n".join(f"- {r.name}: {r.get_text_content()}" for r in replies),
        ),
    )
    print_msg(final)

    banner("提示")
    print(
        "· 同一个 MsgHub 内的 Agent 共享所有发言；新加入的 Agent 不会收到历史消息；\n"
        "· fanout_pipeline 的 enable_gather=False 可强制串行，便于控制速率；\n"
        "· 复杂系统通常是 MsgHub + pipeline + 自定义条件路由组合使用（见 demo 05）。",
    )


async def main() -> None:
    await part_a_msghub()
    await part_b_pipelines()


if __name__ == "__main__":
    asyncio.run(main())
