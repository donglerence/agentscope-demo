"""Demo 02：最小的 ReAct Agent —— 会自己调用工具的智能体。

知识点：
1. ReActAgent = 推理(Reasoning) + 行动(Acting) 循环，直到不再调用工具；
2. Toolkit 负责把普通 Python 函数变成模型可调用的工具（自动从 docstring 生成 JSON Schema）；
3. 流式输出：stream=True 时控制台会逐字打印；
4. Agent 自带 memory，多轮对话自动累积上下文。

运行：
    python demos/02_react_agent.py
没有 API key 时会用离线 Mock 模型，能完整体验「调用工具 -> 回填结果 -> 生成回答」的流程。
"""

import asyncio
import json

from agentscope.agent import ReActAgent
from agentscope.memory import InMemoryMemory
from agentscope.tool import Toolkit, execute_python_code

from common import (
    banner,
    get_model_and_formatter,
    print_msg,
    resolve_provider,
    user,
)

# 离线 Mock 的脚本：先调用一次 execute_python_code，再根据工具结果总结
MOCK_SCRIPT = [
    {
        "id": "call_python_1",
        "name": "execute_python_code",
        "input": {"code": "print(sum(i * i for i in range(1, 11)))", "timeout": 300},
    },
    "1 到 10 的平方和是 385。计算过程已经在 Python 里跑完了。",
    "当然可以，我还能帮你算别的，比如阶乘或数列求和。",
]


async def main() -> None:
    # 1. 准备工具集：内置的 execute_python_code 让 Agent 拥有「写代码执行」的能力
    toolkit = Toolkit()
    toolkit.register_tool_function(execute_python_code)

    print("注册的工具 JSON Schema：")
    print(json.dumps(toolkit.get_json_schemas(), indent=2, ensure_ascii=False))

    # 2. 创建 ReAct Agent
    model, formatter = get_model_and_formatter(stream=True, script=MOCK_SCRIPT)
    jarvis = ReActAgent(
        name="Jarvis",
        sys_prompt="你是一个乐于助人的助手，名叫 Jarvis。需要计算时请编写并执行 Python 代码。",
        model=model,
        formatter=formatter,
        toolkit=toolkit,
        memory=InMemoryMemory(),
        max_iters=5,
    )

    banner("第 1 轮：需要用到工具的问题")
    reply = await jarvis(user("帮我算一下 1 到 10 的平方和。"))
    print_msg(reply)

    banner("第 2 轮：追问（验证 Agent 记得上下文）")
    reply = await jarvis(user("谢谢，你还能帮我算什么？"))
    print_msg(reply)

    banner("Agent 的记忆里现在有什么")
    for msg in await jarvis.memory.get_memory():
        text = msg.get_text_content()
        if text:
            print(f"- [{msg.role}] {msg.name}: {text[:80]}")

    banner("提示")
    print(
        "· tool_use 是模型输出的块，tool_result 是 AgentScope 自动执行工具后回填的消息；\n"
        "· 想接真实模型：在 .env 里配置 AS_PROVIDER 与对应 API key，本文件无需改动；\n"
        "· max_iters 控制「推理-行动」的最大轮数，防止死循环。",
    )
    print(f"当前模型来源：{resolve_provider()}")


if __name__ == "__main__":
    asyncio.run(main())
