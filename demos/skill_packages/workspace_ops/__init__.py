"""workspace_ops —— 提交前自检 skill 包（由 file_ops 与 text_ops 合并）。

合并规则：
    1. 工具实现原样复制进 tools/，不做改写，保证与源 skill 行为一致；
    2. skill.yaml 的 tools 清单是两边清单的并集，并记录 merged_from；
    3. SKILL.md 只保留「合并后才成立」的跨 skill 工作流，单项说明仍回源 skill 查。

单独使用：
    from workspace_ops import register_tools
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
