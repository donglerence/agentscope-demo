"""Demo 01：消息（Msg）与格式化器 —— AgentScope 的通用货币。

【先看这段，再看代码】
· Msg：Agent 之间只传 Msg 这一种对象。可以理解为「一条聊天记录」。
· name：谁说的（"user" / "Friday" / "system" ...），多智能体时靠它区分说话人。
· role：这条消息在「大模型 API」眼里属于谁，只有 user / assistant / system 三种。
· content：内容。既可以是纯字符串，也可以是「内容块列表」：
    - TextBlock      ：一段文字
    - ToolUseBlock   ：模型决定调用某个工具（工具名 + 参数）
    - ToolResultBlock：工具执行完的结果（由 AgentScope 自动回填）
· Formatter：把一组 Msg 翻译成某个模型厂商要求的具体格式（如 DashScope 的 dict 列表）。
    - *ChatFormatter      ：单聊（你一句我一句），靠 role 区分身份
    - *MultiAgentFormatter：群聊（多个 Agent），把历史合并成一条消息并保留 name
· 本 demo 完全离线，不需要任何 API key，也不会调用大模型。

阅读方法：先通读注释，再运行 `python demos/01_message.py` 对照输出看。
"""

import asyncio  # 标准库：提供事件循环，用来运行 async 函数
import json  # 标准库：把 dict 转成带缩进的 JSON 字符串，方便阅读

from agentscope.formatter import DashScopeChatFormatter  # 单聊格式化器（配 DashScope 模型用）
from agentscope.formatter import DashScopeMultiAgentFormatter  # 群聊格式化器（多智能体用）
from agentscope.message import Msg  # 消息对象，Agent 之间传递的基本单位
from agentscope.message import TextBlock  # 内容块：一段纯文本
from agentscope.message import ToolResultBlock  # 内容块：工具执行结果
from agentscope.message import ToolUseBlock  # 内容块：模型发起的工具调用
from common import banner  # 同目录 common.py 里的辅助函数：打印分节标题


async def main() -> None:  # 定义异步主函数（AgentScope 的接口基本都是 async）
    # ------------------------------------------------------------------
    # 1. 最简单的 Msg：content 直接就是字符串
    # ------------------------------------------------------------------
    banner("1. 创建 Msg")  # 打印一行分节标题，方便对照输出
    msg = Msg(  # 实例化一条消息
        name="user",  # 说话人叫 user（也可以写 "小明"、"Friday" 等任意名字）
        content="你好，帮我算一下 2 的 10 次方",  # 内容：这里用最省事的字符串写法
        role="user",  # 在大模型眼里，这条消息是「用户」发的
    )
    print(msg)  # 直接 print Msg 对象，会打印出完整结构
    print("纯文本内容:", msg.get_text_content())  # 提取所有 TextBlock 拼成的纯文本
    print(  # 打印序列化结果，演示 Msg 可以变成普通 dict
        "JSON 序列化:",  # 提示文字
        json.dumps(msg.to_dict(), ensure_ascii=False),  # ensure_ascii=False 让中文原样输出
    )

    # ------------------------------------------------------------------
    # 2. content 可以是「内容块」列表：文字 + 工具调用可以放在同一条消息里
    # ------------------------------------------------------------------
    banner("2. 内容块：TextBlock / ToolUseBlock / ToolResultBlock")  # 分节标题
    assistant_msg = Msg(  # 创建一条「助手」消息
        name="Friday",  # 说话人：助手 Friday
        role="assistant",  # 大模型眼里的角色：assistant
        content=[  # 内容是块列表，而不是字符串
            TextBlock(  # 第 1 块：一段文本
                type="text",  # 块类型，必须是 "text"
                text="我用 Python 算一下。",  # 文本内容
            ),
            ToolUseBlock(  # 第 2 块：模型决定调用工具
                type="tool_use",  # 块类型，必须是 "tool_use"
                id="call_1",  # 本次调用的唯一 id，稍后工具结果要按它配对
                name="execute_python_code",  # 要调用的工具名（必须已在 Toolkit 中注册）
                input={"code": "print(2 ** 10)"},  # 传给工具的参数（由模型生成）
            ),
        ],
    )
    print(assistant_msg)  # 打印这条带工具调用的消息
    print("取出所有文本块:", assistant_msg.get_content_blocks("text"))  # 只挑 text 类型的块
    print("取出所有工具调用:", assistant_msg.get_content_blocks("tool_use"))  # 只挑 tool_use 类型的块

    tool_result_msg = Msg(  # 创建一条「工具结果」消息
        name="system",  # 说话人写成 system，表示这是系统（框架）产生的
        role="user",  # 注意：工具结果在大模型 API 里用 user 角色回填（框架约定）
        content=[  # 同样用块列表
            ToolResultBlock(  # 工具执行结果块
                type="tool_result",  # 块类型，必须是 "tool_result"
                id="call_1",  # 必须和上面 ToolUseBlock 的 id 一致，才能配对
                name="execute_python_code",  # 工具名，和调用时一致
                output=[TextBlock(type="text", text="1024")],  # 工具真正返回的内容
            ),
        ],
    )
    print(tool_result_msg)  # 打印工具结果消息

    # ------------------------------------------------------------------
    # 3. 序列化 / 反序列化：消息可以存数据库、走网络，再还原回来
    # ------------------------------------------------------------------
    banner("3. Msg <-> dict")  # 分节标题
    restored = Msg.from_dict(assistant_msg.to_dict())  # dict -> Msg，模拟从存储中恢复
    print("恢复后的 Msg:", restored.name, restored.role)  # 检查基本字段是否一致
    print(  # 检查文本内容是否一致
        "文本是否一致:",  # 提示文字
        restored.get_text_content() == assistant_msg.get_text_content(),  # 相等则为 True
    )

    # ------------------------------------------------------------------
    # 4. 同一段对话，两种格式化方式（这一步才体会 role 和 name 的区别）
    # ------------------------------------------------------------------
    banner("4. 单聊格式化（ChatFormatter）")  # 分节标题
    conversation = [  # 一段有 4 条消息的对话历史
        Msg(name="system", role="system", content="你是一个乐于助人的助手。"),  # 系统提示词
        Msg(name="Alice", role="user", content="今天天气怎么样？"),  # Alice 以 user 身份提问
        Msg(name="Bob", role="assistant", content="北京今天晴，25 度。"),  # Bob 以 assistant 身份回答
        Msg(name="Charlie", role="assistant", content="上海今天下雨，记得带伞。"),  # Charlie 也以 assistant 身份回答
    ]
    chat_prompt = await DashScopeChatFormatter().format(conversation)  # 异步调用：格式化成模型输入
    print(json.dumps(chat_prompt, indent=2, ensure_ascii=False))  # 缩进 2 空格打印，中文不转义
    print(  # 打印结论
        "\n注意：ChatFormatter 依靠 role 区分身份，"  # 前半句
        "多个人说话时无法区分 Alice / Bob / Charlie。",  # 后半句
    )

    banner("4. 群聊格式化（MultiAgentFormatter）")  # 分节标题
    multi_prompt = await DashScopeMultiAgentFormatter().format(conversation)  # 用群聊格式化器处理同一段历史
    print(json.dumps(multi_prompt[:2], indent=2, ensure_ascii=False))  # 只打印前两条：system + 合并后的 user
    print("\n注意：MultiAgentFormatter 会把历史合并成一条 user 消息，并保留每句话的 name。")  # 打印结论

    # ------------------------------------------------------------------
    # 5. 小结
    # ------------------------------------------------------------------
    banner("小结")  # 分节标题
    print(  # 一次性打印三行结论
        "· Msg 是 Agent 间唯一的数据结构，name 表示说话人，role 表示这条消息在 LLM 侧的角色；\n"
        "· 工具调用/结果是 content 里的 block，而不是特殊字段；\n"
        "· 单聊用 *ChatFormatter，多智能体用 *MultiAgentFormatter，必须与模型配套。",
    )


if __name__ == "__main__":  # 只有直接运行本文件时才执行（被 import 时不执行）
    asyncio.run(main())  # 启动事件循环并运行 main()
