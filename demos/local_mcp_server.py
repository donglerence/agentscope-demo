"""一个最小的本地 MCP Server，供 07_mcp.py 演示使用。

它通过 stdio 与 AgentScope 通信，提供两个工具：
- get_world_time：查询某个时区的当前时间
- word_count：统计一段文本的词数 / 字数
"""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from mcp.server.fastmcp import FastMCP

logging.getLogger("mcp").setLevel(logging.WARNING)

mcp = FastMCP("local-demo")


@mcp.tool()
def get_world_time(timezone: str = "Asia/Shanghai") -> str:
    """获取指定时区的当前时间。

    Args:
        timezone: IANA 时区名，例如 Asia/Shanghai、America/New_York。
    """
    try:
        now = datetime.now(ZoneInfo(timezone))
    except Exception as e:  # noqa: BLE001
        return f"无效的时区 {timezone}: {e}"
    return now.strftime("%Y-%m-%d %H:%M:%S %Z")


@mcp.tool()
def word_count(text: str) -> str:
    """统计文本的字数和空格分隔的词数。

    Args:
        text: 需要统计的文本。
    """
    return f"字符数={len(text)}，词数={len(text.split())}"


if __name__ == "__main__":
    mcp.run()
