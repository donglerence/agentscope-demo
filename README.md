# AgentScope 1.0 快速上手 Demo 集

一套可以直接运行的最小示例，覆盖 AgentScope **1.0.21** 的核心用法：
消息 → ReAct Agent → 工具 → 多智能体 → 路由/转交 → 记忆与状态 → MCP → Agent Skills。

所有 demo 都支持**离线运行**：没有配置 API key 时会自动切换成 `MockChatModel`，
你能完整看到消息如何流转、工具如何被调用、多智能体如何广播，只是回复内容是脚本化的假数据。

---

## 1. 环境准备

需要 Python 3.10 ~ 3.13（推荐 3.12）。

```bash
cd /Users/dongle/code-demo/demo

# 方式 A：uv（已为你创建好 .venv）
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt

# 方式 B：venv + pip
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
# 注意：uv venv 默认不安装 pip，用方式 A 即可
```

验证安装：

```bash
.venv/bin/python -c "import agentscope; print(agentscope.__version__)"   # 1.0.21
```

> `requirements.txt` 里额外钉住了 `mcp<2` 和 `sqlalchemy[asyncio]`、`tqdm`：
> 前者是 1.0.x 的兼容性要求，后两个是官方包漏声明的运行时依赖。

## 2. 配置模型（可选）

```bash
cp .env.example .env
```

编辑 `.env`，选一个 provider 填 key：

| AS_PROVIDER | 说明 | 必填环境变量 | 默认模型 |
| --- | --- | --- | --- |
| `dashscope` | 阿里云百炼 / 通义千问（官方示例默认） | `DASHSCOPE_API_KEY` | `qwen-max` |
| `openai` | OpenAI 官方 | `OPENAI_API_KEY` | `gpt-4o-mini` |
| `deepseek` | DeepSeek（走 OpenAI 兼容接口） | `DEEPSEEK_API_KEY` | `deepseek-chat` |
| `anthropic` | Claude | `ANTHROPIC_API_KEY` | `claude-sonnet-4-5` |
| `ollama` | 本地模型，无需联网 | 无 | `qwen2.5:7b` |
| `mock` | 离线假模型 | 无 | — |

不填任何 key 时自动使用 `mock`；即使写了 `AS_PROVIDER=dashscope` 但忘了填 key，也会自动降级到 `mock` 并给出提示。
想强制离线：`AS_PROVIDER=mock .venv/bin/python demos/02_react_agent.py`。

## 3. Demo 清单与学习路线

按顺序做，每个大约 5~10 分钟：先跑一遍看输出，再改参数/脚本观察变化。

| # | 文件 | 学什么 | 需要 key |
| --- | --- | --- | --- |
| 01 | [demos/01_message.py](demos/01_message.py) | `Msg`、内容块、序列化、Chat vs MultiAgent Formatter | 否 |
| 02 | [demos/02_react_agent.py](demos/02_react_agent.py) | 最小 ReAct Agent、内置 Python 工具、流式输出、多轮记忆 | 否（mock 可跑） |
| 03 | [demos/03_custom_tools.py](demos/03_custom_tools.py) | 自定义同步/异步/流式工具、`preset_kwargs`、结构化输出 | 否（mock 可跑） |
| 04 | [demos/04_multi_agent.py](demos/04_multi_agent.py) | `MsgHub` 广播、`fanout_pipeline`、`sequential_pipeline` | 否（mock 可跑） |
| 05 | [demos/05_routing_handoff.py](demos/05_routing_handoff.py) | 用结构化输出做路由、Handoff 上下文转交、兜底分支 | 否（mock 可跑） |
| 06 | [demos/06_memory_state.py](demos/06_memory_state.py) | 记忆增删查、mark 标记、`state_dict` 持久化与恢复 | 否 |
| 07 | [demos/07_mcp.py](demos/07_mcp.py) | 通过 MCP 协议接入外部工具（含本地 MCP Server） | 否 |
| 08 | [demos/08_skill.py](demos/08_skill.py) | Agent Skills：`SKILL.md` 元数据、渐进式披露、skill 目录里的脚本 | 否（mock 可跑） |
| 09 | [demos/09_skill_bank.py](demos/09_skill_bank.py) | 一个完整 skill 示例：业务手册 + 计算脚本 + 预审结论 | 否（mock 可跑） |
| 10 | [demos/10_skill_package.py](demos/10_skill_package.py) | 代码型 skill 包：`skill.yaml` + `tools/` + `__init__.py`，以及两个 skill 合并 | 否（mock 可跑） |

运行示例：

```bash
.venv/bin/python demos/01_message.py
.venv/bin/python demos/02_react_agent.py
# ... 以此类推
```

一次跑完所有 demo（离线）：

```bash
bash run_all.sh
```

### 3.1 离线测试 Skill（Demo 08）

`demos/test_08_skill.py` 不需要 API key，分三层验证 skill：

| 层 | 验证什么 |
| --- | --- |
| 契约层 | 每个 skill 目录能被 `register_agent_skill` 接受，`SKILL.md` 有 `name` / `description`；system prompt 里只有索引，没有正文 |
| 脚本层 | 直接执行 skill 自带脚本，用独立复算的数字校验输出字段，并验证文件不存在时返回非 0 |
| 链路层 | 用 `MockChatModel` 驱动 `ReActAgent`，断言「读 `SKILL.md` → 执行脚本 → 回答含真实统计值」全部发生 |

```bash
# 方式 A：零额外依赖
.venv/bin/python demos/test_08_skill.py

# 方式 B：pytest（先 uv pip install --python .venv/bin/python -r requirements-dev.txt）
.venv/bin/python -m pytest demos/test_08_skill.py -v
```

只想手工验证脚本本身，不涉及模型：

```bash
.venv/bin/python demos/skills/text-stats/scripts/text_stats.py \
  --file demos/skills/text-stats/assets/sample.txt --top 3
```

> 离线测试验证的是「接线是否正确」（注册、读文件、跑脚本、解析结果），
> 不验证模型是否**判断得对**——那部分需要用真实模型或本地 Ollama 才能测到。

### 3.2 测试大模型接口（`demos/test_llm_api.py`）

`test_08_skill.py` 用 Mock 跳过了 HTTP；这一层专门测**接口本身**：客户端到底发了什么、SSE 怎么拼、错误码怎么抛。

做法是起一个本地 OpenAI 兼容服务 [demos/fake_llm_server.py](demos/fake_llm_server.py)，把 `base_url` 指过去——
HTTP、鉴权头、SSE、超时全是真实的，只有服务端是假的，不联网也不花钱。

| 测试 | 验证什么 |
| --- | --- |
| `test_request_contract` | 路径 `/v1/chat/completions`、`Authorization: Bearer`、`model` / `messages` / `stream` 字段 |
| `test_tools_schema_is_sent` | Agent 把 Toolkit 的 JSON Schema 放进了 `tools`，system prompt 在第一条 |
| `test_stream_sse_deltas_reassemble` | 用官方 SDK 直连假服务，多个 delta 拼回完整回复 |
| `test_agentscope_stream_is_cumulative` | AgentScope 的流式输出是**累积**文本而不是增量 |
| `test_auth_error_is_raised` | 服务端 401 → 抛 `AuthenticationError` |
| `test_timeout_is_raised` | 服务端过慢 → 抛 `APITimeoutError`，不会挂死 |
| `test_real_llm_smoke` | 真实接口冒烟，默认跳过（`RUN_REAL_LLM=1` 才跑，会消耗 token） |

```bash
.venv/bin/python -m pytest demos/test_llm_api.py -v
# 单独启动假服务，用 curl / 任意 SDK 手工试：
.venv/bin/python demos/fake_llm_server.py
```

> 顺带发现一个真实兼容性问题：`agentscope 1.0.21` + `openai 3.x` 的流式解析会因
> `choice.delta.audio` 为 `None` 抛 `TypeError`（`test_agentscope_stream_is_cumulative` 已标注为跳过）。
> 这正是接口层测试的价值——Mock 测不出这类问题。

### 3.3 代码型 Skill 包（Demo 10）

`demos/skills/` 里的 skill 是「说明书 + 脚本」；`demos/skill_packages/` 里的是**可直接 import 的 Python 包**，
工具以函数形式注册，不经过 shell。每个包固定五件套：

```
<skill_name>/
├── skill.yaml        元数据 + 工具清单（唯一事实来源）
├── SKILL.md          给模型看的说明书（front matter 必须有 name / description）
├── __init__.py       读 skill.yaml → 批量注册工具
├── tools/            工具实现（含 __init__.py）
└── __pycache__/      import 时自动生成，不是手写的，不要提交
```

| 包 | 工具 | 说明 |
| --- | --- | --- |
| `file_ops` | `get_file_info`、`read_lines` | 文件体检 |
| `text_ops` | `count_terms`、`scan_sensitive` | 词频统计 + 敏感信息屏蔽 |
| `workspace_ops` | 上面 4 个 | 由前两者合并，做「提交前自检」 |

合并规则与目录说明见 [demos/skill_packages/README.md](demos/skill_packages/README.md)；
`demos/test_10_skill_package.py` 会校验「合并包的工具 == 两个源包的并集」以及「合并后工具行为与源包完全一致」。

```bash
.venv/bin/python demos/10_skill_package.py
.venv/bin/python -m pytest demos/test_10_skill_package.py -v
```

## 4. 最小可用代码（背下来这 15 行就够）

```python
import asyncio
from agentscope.agent import ReActAgent
from agentscope.formatter import DashScopeChatFormatter
from agentscope.memory import InMemoryMemory
from agentscope.message import Msg
from agentscope.model import DashScopeChatModel
from agentscope.tool import Toolkit, execute_python_code
import os

async def main():
    toolkit = Toolkit()
    toolkit.register_tool_function(execute_python_code)

    agent = ReActAgent(
        name="Jarvis",
        sys_prompt="你是一个乐于助人的助手，需要计算时请执行 Python 代码。",
        model=DashScopeChatModel(
            model_name="qwen-max",
            api_key=os.environ["DASHSCOPE_API_KEY"],
            stream=True,
        ),
        formatter=DashScopeChatFormatter(),
        toolkit=toolkit,
        memory=InMemoryMemory(),
    )
    print(await agent(Msg("user", "1 到 100 的和是多少？", "user")))

asyncio.run(main())
```

## 5. 核心概念速查

| 概念 | 作用 | 代码位置 |
| --- | --- | --- |
| `Msg` | Agent 之间唯一的数据结构，`name` 是谁说的，`role` 是 LLM 侧角色 | `agentscope.message` |
| `*ChatFormatter` | 单聊 prompt 构造，靠 `role` 区分你和 Agent | `agentscope.formatter` |
| `*MultiAgentFormatter` | 群聊 prompt 构造，把历史合并并保留每句话的 `name` | `agentscope.formatter` |
| `ReActAgent` | 推理-行动循环，自动执行工具直到给出答案 | `agentscope.agent` |
| `Toolkit` | 注册/管理工具，从 docstring 自动生成 JSON Schema | `agentscope.tool` |
| `ToolResponse` | 工具统一返回值（可流式） | `agentscope.tool` |
| `InMemoryMemory` | 短期记忆（消息列表），可打 mark、可替换为 Redis/SQL 实现 | `agentscope.memory` |
| `MsgHub` | 多智能体消息广播上下文管理器 | `agentscope.pipeline` |
| `fanout_pipeline` / `sequential_pipeline` | 并行分发 / 串行串联 Agent | `agentscope.pipeline` |
| `state_dict` / `load_state_dict` | Agent 状态序列化与恢复 | `agentscope.agent` |
| `StdIOStatefulClient` | 连接本地 MCP Server（子进程） | `agentscope.mcp` |
| Agent Skill | 目录 + `SKILL.md`（YAML front matter 写 `name`/`description`），按需加载的流程与脚本包；`register_agent_skill` 只把索引注入 system prompt | `agentscope.tool` |

## 6. 容易踩的坑

1. **Formatter 必须和模型配套**：`DashScopeChatModel` 配 `DashScopeChatFormatter`，OpenAI 配 `OpenAIChatFormatter`，否则消息格式会错。
2. **多智能体一定要用 `*MultiAgentFormatter`**，否则模型分不清谁在说话（demo 01 有对比）。
3. **流式响应是累积式的**：每个 chunk 都包含之前的所有内容，直接覆盖显示即可，不要拼接。
4. **工具结果以 `role="user"` 回填**，`ToolResultBlock` 里的 `id` 必须和 `ToolUseBlock` 对应。
5. `agentscope==1.0.21` 与 `mcp>=2` 不兼容，务必保持 `mcp<2`。
6. 需要真实推理效果时才配 key；`mock` 只用来观察流程，回复是写死的。
7. **Skill 注册失败**通常是目录里没有 `SKILL.md`，或 front matter 缺少 `name` / `description`；另外 Agent 必须注册 `view_text_file` / `execute_shell_command` 这类工具，否则拿到索引也读不了正文。

## 7. 接下来学什么

- **Hooks / Middleware**：在 `reply`、`reasoning`、`acting` 前后插入日志、风控、改写逻辑（`register_instance_hook`）。
- **长时记忆**：`Mem0LongTermMemory`、`ReMe*`，让 Agent 跨会话记住用户。
- **Plan / RAG / Evaluation**：`PlanNotebook`、`KnowledgeBase`、评测模块。
- **AgentScope Studio + Tracing**：可视化调试与链路追踪。
- **MCP / A2A**：接入外部工具生态、Agent 间互调。
- 官方文档：<https://doc.agentscope.io/>

---

### 目录结构

```
demo/
├── .env.example          # 模型配置模板
├── requirements.txt
├── requirements-dev.txt  # 测试依赖（可选，pytest）
├── run_all.sh            # 离线跑完所有 demo
└── demos/
    ├── common.py         # 模型/Formatter 工厂 + 离线 Mock 模型
    ├── fake_llm_server.py # 本地 OpenAI 兼容假服务（测接口用）
    ├── test_08_skill.py  # Demo 08 的离线测试
    ├── test_10_skill_package.py  # Demo 10 的离线测试
    ├── test_llm_api.py   # 模型接口层测试
    ├── 01_message.py
    ├── 02_react_agent.py
    ├── 03_custom_tools.py
    ├── 04_multi_agent.py
    ├── 05_routing_handoff.py
    ├── 06_memory_state.py
    ├── 07_mcp.py
    ├── 08_skill.py
    ├── 09_skill_bank.py
    ├── 10_skill_package.py
    ├── local_mcp_server.py
    ├── skills/                 # Demo 08：说明书 + 脚本型 skill
    │   ├── reply-style/
    │   │   └── SKILL.md
    │   └── text-stats/
    │       ├── SKILL.md
    │       ├── assets/sample.txt
    │       └── scripts/text_stats.py
    ├── skills_bank/            # Demo 09：贷款预审 skill
    │   └── loan-precheck/
    │       ├── SKILL.md
    │       └── scripts/loan_check.py
    └── skill_packages/         # Demo 10：代码型 skill 包
        ├── README.md
        ├── file_ops/           # skill.yaml / SKILL.md / __init__.py / tools/
        ├── text_ops/
        └── workspace_ops/      # file_ops + text_ops 合并
```
