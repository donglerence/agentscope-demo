"""text_ops —— 文本体检 skill 包。

目录约定：
    skill.yaml     元数据与工具清单（唯一事实来源，register_tools 按它注册）
    SKILL.md       给模型看的说明书（front matter 必须有 name / description）
    tools/         真正的工具实现
    assets/        示例素材（供 demo / 测试使用）
    __init__.py    把 tools 里的函数批量注册进 Toolkit

单独使用：
    from text_ops import register_tools
    register_tools(toolkit)
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Any

from agentscope.tool import Toolkit

SKILL_DIR = Path(__file__).resolve().parent
MANIFEST_PATH = SKILL_DIR / "skill.yaml"

__all__ = ["SKILL_DIR", "MANIFEST_PATH", "load_manifest", "register_tools"]


def load_manifest() -> dict[str, Any]:
    """读取并解析 skill.yaml。"""
    import yaml

    manifest = yaml.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError(f"{MANIFEST_PATH} 的内容不是 YAML 映射")
    return manifest


def register_tools(toolkit: Toolkit) -> list[str]:
    """按 skill.yaml 的工具清单注册函数，返回实际注册成功的名字。"""
    registered: list[str] = []
    for item in load_manifest().get("tools", []):
        module = importlib.import_module(f"{__name__}.{item['module']}")
        func = getattr(module, item["name"])
        toolkit.register_tool_function(func)
        registered.append(item["name"])
    return registered
