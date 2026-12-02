#!/usr/bin/env python3
"""统计文本的词数、字符数、行数、高频词和阅读时长，结果以 JSON 输出。

用法：
    python text_stats.py --file path/to/text.txt [--top 5]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
ENGLISH_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_'-]*")

STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "to",
    "is",
    "are",
    "was",
    "were",
    "in",
    "on",
    "at",
    "for",
    "it",
    "this",
    "that",
    "with",
    "as",
    "be",
    "by",
    "you",
    "we",
    "then",
    "when",
    "only",
}


def extract_terms(text: str) -> Counter[str]:
    """英文按单词计数，中文按二元组计数（单字句子则按单字）。"""
    terms: Counter[str] = Counter()

    for word in ENGLISH_WORD_RE.findall(text):
        word = word.lower()
        if len(word) > 1 and word not in STOPWORDS:
            terms[word] += 1

    for run in CJK_RUN_RE.findall(text):
        if len(run) == 1:
            terms[run] += 1
        else:
            terms.update(run[i : i + 2] for i in range(len(run) - 1))

    return terms


def collect_stats(text: str, top: int) -> dict:
    english_words = ENGLISH_WORD_RE.findall(text)
    cjk_chars = sum(len(run) for run in CJK_RUN_RE.findall(text))
    word_count = len(english_words) + cjk_chars
    terms = extract_terms(text)

    return {
        "lines": len(text.splitlines()),
        "chars": len(text),
        "chars_without_spaces": len(re.sub(r"\s", "", text)),
        "words": word_count,
        "english_words": len(english_words),
        "cjk_chars": cjk_chars,
        "reading_minutes": round(word_count / 300, 1),
        "top_terms": [
            {"term": term, "count": count}
            for term, count in terms.most_common(top)
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="统计文本的词频和字数")
    parser.add_argument("--file", required=True, help="待统计的 UTF-8 文本文件")
    parser.add_argument("--top", type=int, default=5, help="输出前 N 个高频词")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.is_file():
        print(f"文件不存在：{path}", file=sys.stderr)
        return 1

    result = collect_stats(path.read_text(encoding="utf-8"), args.top)
    result["file"] = str(path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
