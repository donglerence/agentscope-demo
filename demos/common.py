"""所有 demo 共用的模型/格式化器工厂。

用法：在项目根目录放一个 .env（参考 .env.example），或直接设置环境变量：

    # 选用哪家模型：dashscope / openai / deepseek / anthropic / ollama / mock
    export AS_PROVIDER=dashscope
    export DASHSCOPE_API_KEY=sk-xxx
    # 可选：覆盖默认模型名
    export AS_MODEL_NAME=qwen-max

没有配置任何 API key 时会自动降级为离线 MockChatModel，
所有 demo 仍可完整跑通流程（输出内容是脚本化的假回复，用于学习消息流转）。
"""

from __future__ import annotations

import os
from typing import Any, AsyncGenerator, Sequence

from dotenv import load_dotenv

from agentscope.formatter import (
    AnthropicChatFormatter,
    AnthropicMultiAgentFormatter,
    DashScopeChatFormatter,
    DashScopeMultiAgentFormatter,
    DeepSeekChatFormatter,
    DeepSeekMultiAgentFormatter,
    FormatterBase,
    OllamaChatFormatter,
    OllamaMultiAgentFormatter,
    OpenAIChatFormatter,
    OpenAIMultiAgentFormatter,
)
from agentscope.message import Msg, TextBlock, ToolUseBlock
from agentscope.model import (
    AnthropicChatModel,
    ChatModelBase,
    ChatResponse,
    DashScopeChatModel,
    OllamaChatModel,
    OpenAIChatModel,
)

load_dotenv()

# provider -> (默认模型名, key 所在环境变量)
_PROVIDERS: dict[str, tuple[str, str | None]] = {
    "dashscope": ("qwen-max", "DASHSCOPE_API_KEY"),
    "openai": ("gpt-4o-mini", "OPENAI_API_KEY"),
    "deepseek": ("deepseek-chat", "DEEPSEEK_API_KEY"),
    "anthropic": ("claude-sonnet-4-5", "ANTHROPIC_API_KEY"),
    "ollama": ("qwen2.5:7b", None),
}


class MockChatModel(ChatModelBase):
    """离线假模型：不发起网络请求，按脚本返回内容。

    只用于在没有 API key 时演示「消息如何流转」，并不会真正思考。
    """

    def __init__(
        self,
        script: Sequence[Any] | None = None,
        stream: bool = True,
        structured_output: dict | None = None,
    ) -> None:
        super().__init__(model_name="mock-offline", stream=stream)
        self._script = list(script or [])
        self._cursor = 0
        self._structured_output = structured_output

    async def __call__(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> ChatResponse | AsyncGenerator[ChatResponse, None]:
        blocks = self._next_blocks(messages, tools, tool_choice)
        if not self.stream:
            return ChatResponse(content=blocks)
        return self._stream(blocks)

    def _next_blocks(
        self,
        messages: list[dict],
        tools: list[dict] | None,
        tool_choice: str | None,
    ) -> list:
        tool_names = [t["function"]["name"] for t in tools or []]

        # 结构化输出时 Agent 会把 tool_choice 置为 "required"，要求调用 generate_response
        if (
            self._structured_output is not None
            and "generate_response" in tool_names
            and tool_choice == "required"
        ):
            return [
                ToolUseBlock(
                    type="tool_use",
                    id="mock-structured-output",
                    name="generate_response",
                    input=self._structured_output,
                ),
            ]

        if self._script:
            item = self._script[min(self._cursor, len(self._script) - 1)]
            self._cursor += 1
            if callable(item):
                item = item(messages, tools)
            if isinstance(item, str):
                return [TextBlock(type="text", text=item)]
            if isinstance(item, dict):
                return [ToolUseBlock(type="tool_use", **item)]
            return list(item)

        return [
            TextBlock(
                type="text",
                text="【离线 Mock 模型】收到消息，这里本应是一段真实的模型回复。",
            ),
        ]

    async def _stream(self, blocks: list) -> AsyncGenerator[ChatResponse, None]:
        """AgentScope 的流式响应是累积式的：每个 chunk 包含此前全部内容。"""
        for block in blocks:
            if block.get("type") != "text":
                yield ChatResponse(content=[block])
                continue
            text = block["text"]
            step = max(len(text) // 6, 4)
            for i in range(step, len(text) + step, step):
                yield ChatResponse(
                    content=[TextBlock(type="text", text=text[:i])],
                )
        yield ChatResponse(content=blocks)


def _pick_provider() -> str:
    explicit = os.getenv("AS_PROVIDER", "").strip().lower()
    if explicit:
        return explicit
    for name, (_, key_env) in _PROVIDERS.items():
        if key_env and os.getenv(key_env):
            return name
    return "mock"


def resolve_provider() -> str:
    """返回实际生效的 provider（缺少 key 时自动降级为 mock）。"""
    provider = _pick_provider()
    key_env = _PROVIDERS.get(provider, (None, None))[1]
    if key_env and not os.getenv(key_env):
        return "mock"
    return provider


def get_model_and_formatter(
    *,
    stream: bool = True,
    multi_agent: bool = False,
    script: Sequence[Any] | None = None,
    structured_output: dict | None = None,
    provider: str | None = None,
) -> tuple[ChatModelBase, FormatterBase]:
    """按环境变量创建（模型, 格式化器）组合。

    Args:
        stream: 是否流式输出。
        multi_agent: 多智能体场景需要使用 MultiAgent 系列格式化器。
        script: 仅 Mock 模型使用的脚本，每个元素是一条回复。
        structured_output: 仅 Mock 模型使用，模拟结构化输出。
        provider: 强制指定 provider，默认读 AS_PROVIDER 或自动探测。

    Returns:
        (model, formatter) 元组。
    """
    provider = (provider or _pick_provider()).lower()
    key_env = _PROVIDERS.get(provider, (None, None))[1]
    if key_env and not os.getenv(key_env):
        print(
            f"[common] 未检测到环境变量 {key_env}，"
            f"已自动切换到离线 Mock 模型（AS_PROVIDER=mock）",
        )
        provider = "mock"

    model_name = os.getenv("AS_MODEL_NAME") or _PROVIDERS.get(
        provider,
        ("mock-offline", None),
    )[0]

    if provider == "mock":
        return (
            MockChatModel(
                script=script,
                stream=stream,
                structured_output=structured_output,
            ),
            DashScopeMultiAgentFormatter()
            if multi_agent
            else DashScopeChatFormatter(),
        )

    if provider == "dashscope":
        model = DashScopeChatModel(
            model_name=model_name,
            api_key=os.environ["DASHSCOPE_API_KEY"],
            stream=stream,
        )
        formatter = (
            DashScopeMultiAgentFormatter()
            if multi_agent
            else DashScopeChatFormatter()
        )
    elif provider == "openai":
        model = OpenAIChatModel(
            model_name=model_name,
            api_key=os.environ["OPENAI_API_KEY"],
            stream=stream,
        )
        formatter = (
            OpenAIMultiAgentFormatter()
            if multi_agent
            else OpenAIChatFormatter()
        )
    elif provider == "deepseek":
        model = OpenAIChatModel(
            model_name=model_name,
            api_key=os.environ["DEEPSEEK_API_KEY"],
            stream=stream,
            client_kwargs={"base_url": "https://api.deepseek.com/v1"},
        )
        formatter = (
            DeepSeekMultiAgentFormatter()
            if multi_agent
            else DeepSeekChatFormatter()
        )
    elif provider == "anthropic":
        model = AnthropicChatModel(
            model_name=model_name,
            api_key=os.environ["ANTHROPIC_API_KEY"],
            stream=stream,
        )
        formatter = (
            AnthropicMultiAgentFormatter()
            if multi_agent
            else AnthropicChatFormatter()
        )
    elif provider == "ollama":
        model = OllamaChatModel(
            model_name=model_name,
            host=os.getenv("OLLAMA_HOST", "http://localhost:11434"),
            stream=stream,
        )
        formatter = (
            OllamaMultiAgentFormatter()
            if multi_agent
            else OllamaChatFormatter()
        )
    else:
        raise ValueError(
            f"未知 provider: {provider}，可选：{', '.join([*_PROVIDERS, 'mock'])}",
        )

    return model, formatter


def banner(title: str) -> None:
    """打印分节标题。"""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def print_msg(msg: Msg | None) -> None:
    """以简洁形式打印 Msg。"""
    if msg is None:
        return
    print(f"[{msg.name}] {msg.get_text_content()}")


def user(text: str) -> Msg:
    """快速构造一条 user 消息。"""
    return Msg(name="user", content=text, role="user")


__all__ = [
    "MockChatModel",
    "get_model_and_formatter",
    "resolve_provider",
    "banner",
    "print_msg",
    "user",
]
