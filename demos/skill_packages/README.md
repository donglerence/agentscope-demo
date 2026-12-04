# 代码型 skill 包（不是纯文本 skill）

`demos/skills/` 里的 skill 只有说明书 + 脚本；这里的 skill 是**可直接 import 的 Python 包**，
工具以函数形式注册进 `Toolkit`，不经过 shell。

## 目录约定

```
<skill_name>/
├── skill.yaml        元数据 + 工具清单（唯一事实来源）
├── SKILL.md          给模型看的说明书（front matter 必须有 name / description）
├── __init__.py       读 skill.yaml，批量注册工具
├── tools/
│   ├── __init__.py
│   └── *_tools.py    真正的工具实现
├── assets/           示例素材（可选）
└── __pycache__/      Python 自动生成，不要提交（已在 .gitignore）
```

`__init__.py` 里的 `register_tools(toolkit)` 按 `skill.yaml` 的 `tools` 清单
`importlib` 导入并注册，所以**新增工具只改 yaml + 加函数**，不用改注册代码。

## 三个包

| 包 | 工具 | 说明 |
| --- | --- | --- |
| `file_ops` | `get_file_info`、`read_lines` | 文件体检 |
| `text_ops` | `count_terms`、`scan_sensitive` | 文本体检 + 敏感信息扫描 |
| `workspace_ops` | 上面 4 个 | 由前两者合并，做「提交前自检」 |

> 路由信号只有一个：**`SKILL.md` front matter 里的 `description`**。
> 它会被注入 system prompt，模型据此决定读不读这个 skill。
> `skill.yaml` 里的 `description` 只是给人看的元数据，不参与路由。
> 所以合并后要检查 front matter 是否覆盖了所有能力的触发词。

## 合并规则

1. 工具实现原样复制进 `workspace_ops/tools/`，不改写，保证两边行为一致；
2. `skill.yaml` 的 `tools` 是并集，并用 `merged_from` 记录来源；
3. `SKILL.md` 只写「合并后才成立的跨 skill 流程」，单项细节回源 skill 查；
4. 合并后如果某个工具名冲突，就在 `skill.yaml` 里改名并同步函数名，不要静默覆盖
   （`Toolkit.register_tool_function` 默认 `namesake_strategy="raise"`）。

## 使用

```python
import sys
sys.path.insert(0, "demos/skill_packages")

from agentscope.tool import Toolkit
from workspace_ops import register_tools

toolkit = Toolkit()
register_tools(toolkit)      # 一次注册 4 个工具
```

跑 demo：`.venv/bin/python demos/10_skill_package.py`
