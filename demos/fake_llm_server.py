"""本地假大模型服务：不需要 API key，就能测试「模型接口」这一层。

它实现 OpenAI 兼容的 `POST /v1/chat/completions`：
- 记录每个请求的 path / headers / body，方便断言「客户端到底发了什么」；
- 支持普通 JSON 返回、SSE 流式返回，以及 401 / 500 / 超时三种故障注入。

单独运行可以看到 base_url，然后手动用 curl 或任意 OpenAI SDK 调用：

    python demos/fake_llm_server.py
    # 另开一个终端：
    curl http://127.0.0.1:8009/v1/chat/completions \
      -H 'Authorization: Bearer test-key' -H 'Content-Type: application/json' \
      -d '{"model":"fake-model","messages":[{"role":"user","content":"hi"}]}'
"""

from __future__ import annotations

import contextlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Iterator, NamedTuple

DEFAULT_TEXT = "你好，我是本地假模型。"


class RecordedRequest(NamedTuple):
    """一条被记录下来的请求，测试里直接断言它的字段。"""

    path: str
    headers: dict[str, str]
    body: dict[str, Any]


class FakeLLMServer(ThreadingHTTPServer):
    """返回 OpenAI 兼容响应的本地服务。

    Args:
        text: 正常返回时模型「说」的内容。
        delay: 每次响应前等待的秒数，用来测客户端超时。
        error_status: 非 None 时直接返回该 HTTP 状态码，用来测错误处理。
    """

    daemon_threads = True

    def __init__(
        self,
        text: str = DEFAULT_TEXT,
        delay: float = 0.0,
        error_status: int | None = None,
        port: int = 0,
    ) -> None:
        super().__init__(("127.0.0.1", port), _Handler)
        self.text = text
        self.delay = delay
        self.error_status = error_status
        self.requests: list[RecordedRequest] = []

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/v1"

    def handle_error(self, request: Any, client_address: Any) -> None:
        """客户端提前断开（如超时测试）时不要打印 traceback。"""
        pass


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # 让客户端复用连接，这也是真实 API 的行为

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        server: FakeLLMServer = self.server  # type: ignore[assignment]
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        server.requests.append(
            RecordedRequest(
                path=self.path,
                headers={k.lower(): v for k, v in self.headers.items()},
                body=body,
            ),
        )

        if server.error_status is not None:
            self._send_json(
                server.error_status,
                {"error": {"message": "fake error", "type": "fake_error"}},
            )
            return

        if server.delay:
            time.sleep(server.delay)

        if body.get("stream"):
            self._send_stream(server.text)
        else:
            self._send_json(200, self._completion(server.text))

    # ---------------------------------------------------------- 响应构造

    def _completion(self, text: str) -> dict[str, Any]:
        return {
            "id": "chatcmpl-fake",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": "fake-model",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                },
            ],
            "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10},
        }

    def _chunk(self, content: str | None, finish_reason: str | None = None) -> dict:
        return {
            "id": "chatcmpl-fake",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": "fake-model",
            "choices": [
                {
                    "index": 0,
                    "delta": {} if content is None else {"content": content},
                    "finish_reason": finish_reason,
                },
            ],
        }

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_stream(self, text: str) -> None:
        """按 SSE 协议分块返回，每块是一段增量文本。"""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        step = max(len(text) // 4, 1)
        pieces = [text[i : i + step] for i in range(0, len(text), step)]
        for piece in pieces:
            self._write_sse(self._chunk(piece))
            time.sleep(0.01)  # 模拟真实网络的分块到达
        self._write_sse(self._chunk(None, finish_reason="stop"))
        self._write_sse("[DONE]")
        self.wfile.write(b"0\r\n\r\n")  # chunked 结束标记
        self.wfile.flush()

    def _write_sse(self, payload: dict[str, Any] | str) -> None:
        data = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        raw = f"data: {data}\n\n".encode("utf-8")
        self.wfile.write(f"{len(raw):X}\r\n".encode() + raw + b"\r\n")
        self.wfile.flush()

    def log_message(self, *args: Any) -> None:
        pass  # 关掉访问日志，避免干扰测试输出


@contextlib.contextmanager
def running_server(**kwargs: Any) -> Iterator[FakeLLMServer]:
    """以上下文管理器方式启动/关闭服务，端口自动分配。"""
    server = FakeLLMServer(**kwargs)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    with running_server(port=8009) as srv:
        print(f"假模型服务已启动：{srv.base_url}")
        print("按 Ctrl+C 退出")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n已退出")
