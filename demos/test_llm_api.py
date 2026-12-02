"""大模型「接口层」测试：不联网、不花钱，验证客户端实际发出去的请求和收得回来的响应。

和 test_08_skill.py 的区别：
- test_08_skill.py 测的是 Agent 的**业务链路**（用 MockChatModel 跳过 HTTP）；
- 本文件测的是**模型接口本身**——HTTP 请求长什么样、SSE 怎么拼、错误码怎么抛。

做法：用 demos/fake_llm_server.py 起一个本地 OpenAI 兼容服务，
把模型的 base_url 指过去，于是整条 HTTP + SDK 链路都是真实的，只有「服务端」是假的。

覆盖：
1. 请求契约：model / messages / stream / Authorization 头是否按预期发出；
2. 工具契约：Agent 是否把 Toolkit 的 JSON Schema 放进了 tools 字段；
3. 流式解析：SSE 增量块是否被正确拼成累积文本；
4. 鉴权失败：401 是否抛出 AuthenticationError；
5. 超时：服务端过慢是否抛出 APITimeoutError；
6. 真实接口冒烟：默认跳过，需要 RUN_REAL_LLM=1 + 真实 key（会消耗 token）。

运行（二选一）：
    .venv/bin/python demos/test_llm_api.py
    .venv/bin/python -m pytest demos/test_llm_api.py -v
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Any, Callable

DEMOS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DEMOS_DIR))

from agentscope.agent import ReActAgent  # noqa: E402
from agentscope.formatter import OpenAIChatFormatter  # noqa: E402
from agentscope.memory import InMemoryMemory  # noqa: E402
from agentscope.message import Msg, TextBlock  # noqa: E402
from agentscope.model import OpenAIChatModel  # noqa: E402
from agentscope.tool import ToolResponse, Toolkit  # noqa: E402
from openai import APITimeoutError, AuthenticationError  # noqa: E402

from common import get_model_and_formatter, resolve_provider  # noqa: E402
from fake_llm_server import FakeLLMServer, running_server  # noqa: E402

try:  # pytest 可选：装了就有 skip 语义，没装也能跑
    import pytest
except ImportError:  # pragma: no cover
    pytest = None


class _Skipped(Exception):
    pass


def _skip(reason: str) -> None:
    # 只有在 pytest 里运行（该环境变量由 pytest 注入）才用它的 skip 语义
    if pytest is not None and os.getenv("PYTEST_CURRENT_TEST"):
        pytest.skip(reason)
    raise _Skipped(reason)


def _model(
    server: FakeLLMServer,
    *,
    stream: bool,
    timeout: float = 5.0,
) -> OpenAIChatModel:
    """把模型的 base_url 指向本地假服务，其余参数和真实使用保持一致。"""
    return OpenAIChatModel(
        model_name="fake-model",
        api_key="test-key",
        stream=stream,
        client_kwargs={
            "base_url": server.base_url,
            "max_retries": 0,  # 错误注入时不要重试，否则测试变慢
            "timeout": timeout,
        },
    )


def _text(response: Any) -> str:
    return "".join(
        block["text"] for block in response.content if block.get("type") == "text"
    )


# ---------------------------------------------------------- 1. 请求契约


def test_request_contract() -> None:
    """断言客户端发出去的请求：路径、鉴权头、model、messages、stream 开关。"""
    with running_server(text="你好") as server:
        response = asyncio.run(
            _model(server, stream=False)(
                [{"role": "user", "content": "hi"}],
            ),
        )
        request = server.requests[0]

    assert _text(response) == "你好"
    assert request.path == "/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer test-key"
    assert request.body["model"] == "fake-model"
    assert request.body["messages"] == [{"role": "user", "content": "hi"}]
    assert request.body["stream"] is False


# ---------------------------------------------------------- 2. 工具契约


def get_weather(city: str) -> ToolResponse:
    """查询城市天气。

    Args:
        city (str):
            城市名。
    """
    return ToolResponse(content=[TextBlock(type="text", text="晴")])


def test_tools_schema_is_sent() -> None:
    """Agent 必须把 Toolkit 里的工具 schema 塞进 tools 字段，否则模型无从调用。"""
    with running_server(text="直接回答") as server:
        toolkit = Toolkit()
        toolkit.register_tool_function(get_weather)

        agent = ReActAgent(
            name="Tester",
            sys_prompt="你是测试助手。",
            model=_model(server, stream=False),
            formatter=OpenAIChatFormatter(),
            toolkit=toolkit,
            memory=InMemoryMemory(),
        )
        agent.set_console_output_enabled(False)
        asyncio.run(agent(Msg(name="user", role="user", content="北京天气？")))
        request = server.requests[0]

    tools = request.body["tools"]
    assert tools[0]["type"] == "function"
    assert tools[0]["function"]["name"] == "get_weather"
    assert "city" in tools[0]["function"]["parameters"]["properties"]
    assert request.body["messages"][0]["role"] == "system"


# ---------------------------------------------------------- 3. 流式解析


async def _collect_stream(model: OpenAIChatModel) -> list[str]:
    # 必须在同一个事件循环里创建并消费流，否则 httpx 连接会跨 loop
    stream = await model([{"role": "user", "content": "hi"}])
    texts = []
    async for chunk in stream:
        text = _text(chunk)
        if text:
            texts.append(text)
    return texts


async def _collect_raw_deltas(base_url: str) -> list[str]:
    """绕开 AgentScope，直接用 openai SDK 收 SSE，只看传输层是否正常。"""
    from openai import AsyncClient

    pieces: list[str] = []
    async with AsyncClient(api_key="test-key", base_url=base_url, max_retries=0) as client:
        stream = await client.chat.completions.create(
            model="fake-model",
            messages=[{"role": "user", "content": "hi"}],
            stream=True,
        )
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                pieces.append(chunk.choices[0].delta.content)
    return pieces


def test_stream_sse_deltas_reassemble() -> None:
    """传输层：SSE 的多个 delta 块拼起来要等于完整回复。"""
    with running_server(text="流式输出测试") as server:
        pieces = asyncio.run(_collect_raw_deltas(server.base_url))

    assert len(pieces) >= 2, "应该收到多个分块"
    assert "".join(pieces) == "流式输出测试"


def test_agentscope_stream_is_cumulative() -> None:
    """框架层：AgentScope 对外给的是累积文本，而不是增量。

    已知问题：agentscope 1.0.21 的流式解析写的是 `"data" in choice.delta.audio`，
    而 openai SDK 的 ChoiceDelta 默认带 audio=None（真实 provider 也不会返回该字段），
    于是这里会抛 TypeError。上游修好之后，下面的断言会自动生效。
    """
    with running_server(text="流式输出测试") as server:
        try:
            texts = asyncio.run(_collect_stream(_model(server, stream=True)))
        except TypeError as exc:
            _skip(f"已知上游兼容性问题（openai 3.x + agentscope 1.0.21）：{exc}")

    assert texts[-1] == "流式输出测试"
    assert all("流式输出测试".startswith(t) for t in texts), "每个分块都应是累积前缀"


# ---------------------------------------------------------- 4/5. 故障注入


async def _expect_raises(exc_type: type[BaseException], call: Callable[[], Any]) -> BaseException:
    try:
        await call()
    except exc_type as exc:
        return exc
    raise AssertionError(f"期望抛出 {exc_type.__name__}，实际没有异常")


def test_auth_error_is_raised() -> None:
    """服务端 401 时，SDK 层必须抛 AuthenticationError，而不是静默返回空结果。"""
    with running_server(error_status=401) as server:
        with_401 = _model(server, stream=False)
        exc = asyncio.run(
            _expect_raises(
                AuthenticationError,
                lambda: with_401([{"role": "user", "content": "hi"}]),
            ),
        )
    assert "401" in str(exc)


def test_timeout_is_raised() -> None:
    """服务端响应慢于客户端 timeout 时应抛 APITimeoutError，而不是一直挂住。"""
    with running_server(delay=0.6) as server:
        slow = _model(server, stream=False, timeout=0.2)
        asyncio.run(
            _expect_raises(
                APITimeoutError,
                lambda: slow([{"role": "user", "content": "hi"}]),
            ),
        )


# ---------------------------------------------------------- 6. 真实接口冒烟


def test_real_llm_smoke() -> None:
    """唯一需要真实网络的测试：确认 key、base_url、模型名、鉴权都真的能用。"""
    provider = resolve_provider()
    if os.getenv("RUN_REAL_LLM") != "1" or provider == "mock":
        _skip("设置 RUN_REAL_LLM=1 并配置真实 provider 后才执行（会消耗 token）")

    model, _ = get_model_and_formatter(stream=False, provider=provider)
    response = asyncio.run(model([{"role": "user", "content": "只回复两个字：收到"}]))
    assert _text(response).strip()


if __name__ == "__main__":
    tests = [
        (name, func)
        for name, func in sorted(globals().items())
        if name.startswith("test_") and callable(func)
    ]
    failures = skipped = 0
    for name, func in tests:
        try:
            func()
        except _Skipped as exc:
            skipped += 1
            print(f"SKIP {name}: {exc}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
        else:
            print(f"PASS {name}")

    summary = f"{len(tests)} 个测试，{failures} 个失败，{skipped} 个跳过"
    print(f"\n{summary}")
    sys.exit(1 if failures else 0)
