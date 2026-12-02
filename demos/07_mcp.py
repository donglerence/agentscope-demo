"""Demo 07：接入 MCP（Model Context Protocol）工具。

知识点：
1. MCP 让你用标准协议复用外部工具生态，不必为每个服务写适配代码；
2. AgentScope 用 StdIOStatefulClient 拉起本地 MCP Server 子进程，
   用 HttpStatefulClient / HttpStatelessClient 连接远程服务；
3. register_mcp_client 之后，MCP 工具就和普通工具一样出现在 toolkit 里。

运行：
    python demos/07_mcp.py
本 demo 会拉起同目录下的 local_mcp_server.py（纯本地，不需要联网）。
"""

import asyncio
import sys
from pathlib import Path

from agentscope.agent import ReActAgent
from agentscope.memory import InMemoryMemory
from agentscope.mcp import StdIOStatefulClient
from agentscope.tool import Toolkit

from common import banner, get_model_and_formatter, user

MOCK_SCRIPT = [
    {
        "id": "call_mcp_1",
        "name": "get_world_time",
        "input": {"timezone": "Asia/Tokyo"},
    },
    "东京现在是这个时间，记得换算时差再安排会议。",
]


async def main() -> None:
    server = Path(__file__).with_name("local_mcp_server.py")

    # 1. 创建并连接 MCP 客户端（内部会 spawn 一个子进程）
    client = StdIOStatefulClient(
        name="local-demo",
        command=sys.executable,
        args=[str(server)],
    )
    await client.connect()
    print("已连接 MCP Server:", client.name)

    try:
        # 2. 看看这个 Server 提供了哪些工具
        tools = await client.list_tools()
        banner("MCP Server 提供的工具")
        for tool in tools:
            print(f"- {tool.name}: {(tool.description or '').strip()}")

        # 3. 注册到 Toolkit，交给 Agent 使用
        toolkit = Toolkit()
        await toolkit.register_mcp_client(client)
        print("\nToolkit 中的工具:", [t["function"]["name"] for t in toolkit.get_json_schemas()])

        model, formatter = get_model_and_formatter(stream=False, script=MOCK_SCRIPT)
        agent = ReActAgent(
            name="MCP-Agent",
            sys_prompt="你是一个助理，需要时间信息时请调用 MCP 工具。",
            model=model,
            formatter=formatter,
            toolkit=toolkit,
            memory=InMemoryMemory(),
        )
        banner("让 Agent 调用 MCP 工具（控制台会打印 tool_use / tool_result）")
        await agent(user("东京现在几点？"))
    finally:
        # 4. 用完记得关闭，否则子进程会残留
        await client.close()
        print("MCP 连接已关闭")

    banner("接入真实 MCP Server 的方式")
    print(
        "· 本地：StdIOStatefulClient(name=..., command='npx', args=['-y', '包名'])\n"
        "· 远程：HttpStatefulClient / HttpStatelessClient(url=...)\n"
        "· 社区 Server 列表：https://github.com/modelcontextprotocol/servers",
    )


if __name__ == "__main__":
    asyncio.run(main())
