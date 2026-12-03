"""文件体检工具：查元信息、按行读取。

合并来源：file_ops/tools/file_tools.py（保持逐字一致，便于两边同步）。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from agentscope.message import TextBlock
from agentscope.tool import ToolResponse

MAX_LINE_CHARS = 200
MAX_READ_LINES = 200


def _result(payload: dict) -> ToolResponse:
    return ToolResponse(
        content=[
            TextBlock(
                type="text",
                text=json.dumps(payload, ensure_ascii=False, indent=2),
            ),
        ],
    )


def _resolve(path: str) -> Path:
    return Path(path).expanduser()


def get_file_info(path: str) -> ToolResponse:
    """查看文件元信息：大小、行数、SHA-256 前 12 位、最后修改时间。

    Args:
        path (str):
            文件路径，支持 `~` 展开。
    """
    target = _resolve(path)
    if not target.exists():
        return _result({"error": f"文件不存在：{target}"})
    if not target.is_file():
        return _result({"error": f"不是普通文件：{target}"})

    data = target.read_bytes()
    lines = data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)

    return _result(
        {
            "path": str(target),
            "size_bytes": len(data),
            "lines": lines,
            "sha256": hashlib.sha256(data).hexdigest()[:12],
            "modified": datetime.fromtimestamp(target.stat().st_mtime).strftime(
                "%Y-%m-%d %H:%M:%S",
            ),
        },
    )


def read_lines(path: str, start: int = 1, end: int = 50) -> ToolResponse:
    """按行号范围读取文件内容，单行过长会被截断。

    Args:
        path (str):
            文件路径，支持 `~` 展开。
        start (int):
            起始行号，从 1 开始，默认 1。
        end (int):
            结束行号（含），默认 50，单次最多 200 行。
    """
    target = _resolve(path)
    if not target.is_file():
        return _result({"error": f"文件不存在或不是普通文件：{target}"})

    start = max(1, start)
    end = min(max(start, end), start + MAX_READ_LINES - 1)

    all_lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    picked = all_lines[start - 1 : end]

    return _result(
        {
            "path": str(target),
            "start": start,
            "end": min(end, len(all_lines)),
            "total_lines": len(all_lines),
            "lines": [
                {"no": start + i, "text": line[:MAX_LINE_CHARS]}
                for i, line in enumerate(picked)
            ],
            "truncated": len(all_lines) > end,
        },
    )
