---
name: text_ops
description: 文本体检 skill。统计文件里的词数与高频词，或扫描私钥、API key、GitHub token、邮箱、手机号等敏感信息。当需要做词频分析或提交前排查泄露风险时使用。
---

# 文本体检（text_ops）

本 skill 以 Python 工具的形式提供能力，不需要执行 shell 脚本。

## 什么时候用

- 用户要求统计字数、词频、阅读时长
- 提交代码 / 配置前，想确认文件里没有密钥、内网邮箱、手机号
- 需要判断一段文本的风险等级

## 可用工具

### `count_terms`

统计英文单词与中文二元组的高频词，返回 JSON：

```json
{
  "path": "/abs/path/a.txt",
  "lines": 9,
  "words": 128,
  "top_terms": [{"term": "skill", "count": 7}]
}
```

参数：`path`、`top`（返回前 N 个，默认 5）。

### `scan_sensitive`

扫描敏感信息，返回 JSON：

```json
{
  "path": "/abs/path/.env",
  "count": 1,
  "risk": "high",
  "hits": [{"line": 3, "kind": "API key", "preview": "sk-d***0000"}]
}
```

参数：`path`。

`risk` 取值 `high` / `low` / `none`；`hits` 里的 `preview` 已做掩码。

## 回答要求

1. 只根据工具返回的 `hits` 下结论，不要自己再猜哪些内容算敏感。
2. **绝对不要**在回答里还原完整密钥，只能引用 `preview` 里的掩码形式。
3. `risk` 为 `high` 时，第一句话就要明确提示「存在泄露风险，先移除再提交」。
4. 没有命中时也要说明扫描了哪个文件、用的什么规则，避免用户误以为没扫。
