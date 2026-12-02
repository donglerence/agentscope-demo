---
name: text-stats
description: 统计一段文本的词数、字符数、行数、高频词和预计阅读时长。当用户要求做文本统计、词频分析或文章字数统计时使用。
---

# 文本统计 Skill

本 skill 自带一个统计脚本，不要自己手写统计逻辑，直接调用脚本即可。

## 使用方法

1. 本 skill 的目录是 `demos/skills/text-stats`，脚本位于 `scripts/text_stats.py`。
2. 用 shell 执行（`<file>` 换成待统计文件的实际路径）：

   ```bash
   python <skill_dir>/scripts/text_stats.py --file <file> --top 5
   ```

3. 脚本会输出一段 JSON，字段含义：

   | 字段 | 含义 |
   | --- | --- |
   | `lines` | 行数 |
   | `chars` | 总字符数（含空白） |
   | `chars_without_spaces` | 去掉空白后的字符数 |
   | `words` | 词数（英文单词数 + 中文字符数） |
   | `english_words` / `cjk_chars` | 英文单词数 / 中文字符数 |
   | `reading_minutes` | 预计阅读时长（分钟） |
   | `top_terms` | 高频词列表（英文单词 + 中文二字组合） |

4. 最终回答用中文总结：先给整体统计，再列出 `top_terms` 里前 3 个词，不要编造脚本没有返回的数据。

## 注意事项

- 只支持 UTF-8 编码的纯文本文件。
- 如果脚本返回非 0 的 returncode，把 `<stderr>` 的内容原样告诉用户，不要假装统计成功。
