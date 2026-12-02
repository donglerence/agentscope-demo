"""Demo 06：记忆（Memory）与状态持久化（State）。

知识点：
1. Agent 的短期记忆就是一个 Msg 列表，默认是 InMemoryMemory；
2. 记忆可以打 mark，用来实现「重要信息」筛选、压缩、删除；
3. state_dict() / load_state_dict() 可以把整个 Agent 的状态存成 JSON，
   进程重启、热迁移、断点续跑都靠它；
4. 自定义字段通过 register_state() 纳入状态管理。

运行：
    python demos/06_memory_state.py
本 demo 不需要模型；最后一段会用离线 Mock 模型演示「恢复记忆后接着聊」。
"""

import asyncio
import json
import tempfile
from pathlib import Path

from agentscope.agent import ReActAgent
from agentscope.memory import InMemoryMemory
from agentscope.message import Msg

from common import banner, get_model_and_formatter, print_msg, user


class ProfileAgent(ReActAgent):
    """演示：把自定义属性纳入 Agent 状态。"""

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.user_profile: dict = {}
        self.register_state("user_profile")


async def main() -> None:
    # ---------------------------------------------------------------- 记忆操作
    banner("1. Memory 基础操作")
    memory = InMemoryMemory()
    await memory.add(
        [
            Msg(name="user", role="user", content="我叫小明，在杭州工作。"),
            Msg(name="assistant", role="assistant", content="很高兴认识你，小明。"),
        ],
    )
    await memory.add(
        Msg(name="user", role="user", content="记住：我的会员等级是黄金会员。"),
        marks="important",  # 打上标记，方便后续筛选
    )
    print("消息数量:", await memory.size())
    print("全部记忆:")
    for msg in await memory.get_memory():
        print(f"  [{msg.role}] {msg.name}: {msg.get_text_content()}")

    important = await memory.get_memory(mark="important")
    print("\n只看 important 标记:", [m.get_text_content() for m in important])
    print("排除 important 标记:", [m.get_text_content() for m in await memory.get_memory(exclude_mark="important")])

    removed = await memory.delete([important[0].id])
    print(f"\n删除 {removed} 条后，剩余 {await memory.size()} 条")

    # ---------------------------------------------------------------- 状态保存
    banner("2. Agent 状态：保存 -> 新进程恢复")
    model, formatter = get_model_and_formatter(
        stream=False,
        script=["记住了，你叫小明，是黄金会员。", "你叫小明，是黄金会员。"],
    )
    agent = ProfileAgent(
        name="小艾",
        sys_prompt="你是一个会记住用户信息的助手。",
        model=model,
        formatter=formatter,
    )
    agent.set_console_output_enabled(False)
    agent.user_profile = {"name": "小明", "city": "杭州", "level": "黄金会员"}

    await agent(user("我叫小明，是黄金会员。"))
    state = agent.state_dict()
    print("state_dict 包含的字段:", list(state.keys()))

    with tempfile.TemporaryDirectory() as tmp:
        state_path = Path(tmp) / "agent_state.json"
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入 {state_path}（{state_path.stat().st_size} 字节）")

        # 模拟「进程重启」：全新的 model / formatter / agent
        restored_model, restored_formatter = get_model_and_formatter(
            stream=False,
            script=["你叫小明，是黄金会员。"],
        )
        revived = ProfileAgent(
            name="小艾",
            sys_prompt="你是一个会记住用户信息的助手。",
            model=restored_model,
            formatter=restored_formatter,
        )
        revived.set_console_output_enabled(False)
        revived.load_state_dict(json.loads(state_path.read_text(encoding="utf-8")))

        print("\n恢复后的记忆:", [m.get_text_content() for m in await revived.memory.get_memory()])
        print("恢复后的自定义状态:", revived.user_profile)
        print_msg(await revived(user("你还记得我叫什么吗？")))

    banner("生产环境怎么做持久化")
    print(
        "· 短期记忆可换成 AsyncSQLAlchemyMemory / RedisMemory / TablestoreMemory（同一套接口）；\n"
        "· 状态建议按 session_id 存到 Redis / 数据库 / 对象存储；\n"
        "· 也支持把状态交给 AgentScope Studio 管理，详见官方文档 task_state。",
    )


if __name__ == "__main__":
    asyncio.run(main())
