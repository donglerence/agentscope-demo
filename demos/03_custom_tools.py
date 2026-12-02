"""Demo 03：自定义工具 + 结构化输出。

知识点：
1. 任何「有 docstring 的函数」都能注册成工具，返回 ToolResponse；
2. 同步函数、异步函数、流式生成器都可以做工具；
3. preset_kwargs 可以把 API key 之类的敏感参数从工具参数里隐藏；
4. structured_model 让 Agent 直接返回 Pydantic 对象，而不是一段自然语言。

运行：
    python demos/03_custom_tools.py
"""

import asyncio
import json
from typing import AsyncGenerator

from pydantic import BaseModel, Field

from agentscope.agent import ReActAgent
from agentscope.memory import InMemoryMemory
from agentscope.message import TextBlock, ToolUseBlock
from agentscope.tool import ToolResponse, Toolkit

from common import banner, get_model_and_formatter, print_msg, user

# ---------------------------------------------------------------- 自定义工具


def get_weather(city: str) -> ToolResponse:
    """查询指定城市的当前天气。

    Args:
        city (str):
            城市名称，例如「杭州」。
    """
    fake_data = {
        "杭州": "多云，26°C，东南风 2 级",
        "北京": "晴，18°C，北风 3 级",
    }
    return ToolResponse(
        content=[
            TextBlock(
                type="text",
                text=f"{city}：{fake_data.get(city, '暂无数据')}",
            ),
        ],
    )


async def search_hotel(city: str, max_price: int = 600) -> ToolResponse:
    """异步查询酒店（演示 async 工具）。

    Args:
        city (str):
            城市名称。
        max_price (int):
            每晚最高预算，单位元。
    """
    await asyncio.sleep(0.1)  # 模拟网络请求
    return ToolResponse(
        content=[
            TextBlock(
                type="text",
                text=f"{city} 找到 3 家 {max_price} 元以内的酒店：A(480)、B(520)、C(560)",
            ),
        ],
    )


async def stream_progress(steps: int = 3) -> AsyncGenerator[ToolResponse, None]:
    """流式返回任务进度（演示流式工具）。

    Args:
        steps (int):
            总步数。
    """
    for i in range(1, steps + 1):
        await asyncio.sleep(0.2)
        yield ToolResponse(
            content=[TextBlock(type="text", text=f"进度 {i}/{steps}")],
            stream=True,
        )


async def with_secret(query: str, api_key: str) -> ToolResponse:
    """演示 preset_kwargs：api_key 不会出现在 JSON Schema 里。

    Args:
        query (str):
            查询关键词。
    """
    return ToolResponse(
        content=[TextBlock(type="text", text=f"用 key(...{api_key[-3:]}) 查询了 {query}")],
    )


# ------------------------------------------------------------ 结构化输出模型


class WeatherReport(BaseModel):
    """结构化的天气报告。"""

    city: str = Field(description="城市名")
    temperature: int = Field(description="摄氏度温度")
    advice: str = Field(description="一句话出行建议")


MOCK_SCRIPT = [
    {
        "id": "call_weather_1",
        "name": "get_weather",
        "input": {"city": "杭州"},
    },
    "杭州现在多云 26 度，适合出门，但建议带把伞。",
    "结构化报告已经生成好了。",
]


async def main() -> None:
    toolkit = Toolkit()
    toolkit.register_tool_function(get_weather)
    toolkit.register_tool_function(search_hotel)
    toolkit.register_tool_function(stream_progress)
    # preset_kwargs：模型看不到 api_key，也无法篡改它
    toolkit.register_tool_function(with_secret, preset_kwargs={"api_key": "sk-demo-123456"})

    banner("1. Toolkit 自动生成的 JSON Schema（注意 with_secret 没有 api_key）")
    print(json.dumps(toolkit.get_json_schemas(), indent=2, ensure_ascii=False)[:1800])

    banner("2. 直接调用流式工具（不经过模型）")
    response = await toolkit.call_tool_function(
        ToolUseBlock(type="tool_use", id="t1", name="stream_progress", input={"steps": 3}),
    )
    async for chunk in response:
        print("chunk:", chunk.content[0]["text"], "| last:", chunk.is_last)

    banner("3. 让 Agent 使用工具")
    model, formatter = get_model_and_formatter(stream=True, script=MOCK_SCRIPT)
    agent = ReActAgent(
        name="Trip",
        sys_prompt="你是旅行助手，需要信息时调用工具，不要编造。",
        model=model,
        formatter=formatter,
        toolkit=toolkit,
        memory=InMemoryMemory(),
    )
    print_msg(await agent(user("杭州今天天气怎么样？")))

    banner("4. 结构化输出：让模型直接返回 Pydantic 对象")
    # 换成支持结构化输出的假数据（真实模型会自己填这些字段）
    model, formatter = get_model_and_formatter(
        stream=True,
        script=["结构化报告已经生成好了。"],
        structured_output={
            "city": "杭州",
            "temperature": 26,
            "advice": "多云，建议带伞。",
        },
    )
    agent = ReActAgent(
        name="Trip",
        sys_prompt="你是旅行助手。",
        model=model,
        formatter=formatter,
        toolkit=toolkit,
        memory=InMemoryMemory(),
    )
    reply = await agent(user("用结构化格式给我杭州的天气报告。"), structured_model=WeatherReport)
    print("reply.metadata =", reply.metadata)

    banner("提示")
    print(
        "· 工具返回值必须是 ToolResponse（或 ToolResponse 的生成器）；\n"
        "· docstring 的 Args 会被解析成参数说明，写得越清楚模型调用越准；\n"
        "· structured_model 适合把 Agent 接到后续程序里（如入库、路由、校验）。",
    )


if __name__ == "__main__":
    asyncio.run(main())
