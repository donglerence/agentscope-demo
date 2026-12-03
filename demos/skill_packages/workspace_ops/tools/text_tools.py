"""文本体检工具：词频统计、敏感信息扫描。

合并来源：text_ops/tools/text_tools.py（保持逐字一致，便于两边同步）。
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from agentscope.message import TextBlock
from agentscope.tool import ToolResponse

CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
ENGLISH_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_'-]*")

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "is", "are", "was", "were",
    "in", "on", "at", "for", "it", "this", "that", "with", "as", "be", "by",
    "you", "we", "then", "when", "only",
}

# (类型, 正则, 风险等级)
SENSITIVE_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("私钥文件头", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "high"),
    ("API key", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"), "high"),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "high"),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "high"),
    ("邮箱地址", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b"), "low"),
    ("手机号", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "low"),
]

EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]+\b")


def _result(payload: dict) -> ToolResponse:
    return ToolResponse(
        content=[
            TextBlock(
                type="text",
                text=json.dumps(payload, ensure_ascii=False, indent=2),
            ),
        ],
    )


def _mask(value: str, keep: int = 4) -> str:
    """只保留首尾各 keep 个字符，中间打码，避免工具结果把密钥带入上下文。"""
    if len(value) <= keep * 2:
        return "*" * len(value)
    return f"{value[:keep]}***{value[-keep:]}"


def _mask_email(value: str) -> str:
    local, _, domain = value.partition("@")
    return f"{local[:1]}***@{domain}"


def _read_text(path: str) -> tuple[Path, str] | dict:
    target = Path(path).expanduser()
    if not target.is_file():
        return {"error": f"文件不存在或不是普通文件：{target}"}
    return target, target.read_text(encoding="utf-8", errors="replace")


def count_terms(path: str, top: int = 5) -> ToolResponse:
    """统计英文单词与中文二元组的高频词。

    Args:
        path (str):
            待统计的 UTF-8 文本文件路径。
        top (int):
            返回前 N 个高频词，默认 5。
    """
    loaded = _read_text(path)
    if isinstance(loaded, dict):
        return _result(loaded)
    target, text = loaded

    terms: Counter[str] = Counter()
    for word in ENGLISH_WORD_RE.findall(text):
        lowered = word.lower()
        if len(lowered) > 1 and lowered not in STOPWORDS:
            terms[lowered] += 1
    for run in CJK_RUN_RE.findall(text):
        if len(run) == 1:
            terms[run] += 1
        else:
            terms.update(run[i : i + 2] for i in range(len(run) - 1))

    english_words = ENGLISH_WORD_RE.findall(text)
    cjk_chars = sum(len(run) for run in CJK_RUN_RE.findall(text))

    return _result(
        {
            "path": str(target),
            "lines": len(text.splitlines()),
            "words": len(english_words) + cjk_chars,
            "top_terms": [
                {"term": term, "count": count}
                for term, count in terms.most_common(max(1, top))
            ],
        },
    )


def scan_sensitive(path: str) -> ToolResponse:
    """扫描文件中的密钥、token、邮箱、手机号，返回命中行与掩码预览。

    Args:
        path (str):
            待扫描的文件路径。
    """
    loaded = _read_text(path)
    if isinstance(loaded, dict):
        return _result(loaded)
    target, text = loaded

    hits: list[dict] = []
    levels: set[str] = set()
    for lineno, line in enumerate(text.splitlines(), start=1):
        for kind, pattern, level in SENSITIVE_PATTERNS:
            for match in pattern.finditer(line):
                value = match.group(0)
                preview = (
                    _mask_email(value)
                    if kind == "邮箱地址"
                    else _mask(value)
                )
                hits.append({"line": lineno, "kind": kind, "preview": preview})
                levels.add(level)

    risk = "high" if "high" in levels else ("low" if levels else "none")
    return _result(
        {
            "path": str(target),
            "count": len(hits),
            "risk": risk,
            "hits": hits,
        },
    )
