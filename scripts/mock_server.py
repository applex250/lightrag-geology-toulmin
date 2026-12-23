# -*- coding: utf-8 -*-
"""本地假 OpenAI 服务：仅用于在拿到真实模型前，端到端验证脚本链路。

POST /v1/chat/completions   —— 按提示词类型返回不同格式（抽取 / 关键词 / 问答）
POST /v1/embeddings         —— 返回 64 维哈希向量
GET  /v1/models             —— 返回假模型名
"""
import hashlib
import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EXTRACT = """entity<|#|>Turbidity current<|#|>Process<|#|>A sediment gravity flow that travels downslope and deposits graded beds.<|#|>
entity<|#|>Bouma sequence<|#|>Concept<|#|>An idealised fining-upward turbidite bed with divisions Ta to Te.<|#|>
entity<|#|>Willwood Formation<|#|>StratigraphicUnit<|#|>A lower Eocene fluvial formation in the Bighorn Basin, Wyoming.<|#|>
entity<|#|>Precession<|#|>TimeUnit<|#|>Orbital climate cycle with a period of about 21 kyr.<|#|>
relation<|#|>Turbidity current<|#|>Bouma sequence<|#|>depositional model<|#|>Turbidity currents deposit the Bouma sequence.<|#|>
relation<|#|>Willwood Formation<|#|>Precession<|#|>orbital forcing, alluvial cyclicity<|#|>Willwood cyclicity is paced by precession.<|#|>
<|COMPLETE|>"""


def vec(text: str, dim: int = 64):
    h = hashlib.sha256(text.encode("utf-8")).digest()
    raw = [(b / 255.0 - 0.5) for b in h]
    out = (raw * ((dim // len(raw)) + 1))[:dim]
    n = sum(x * x for x in out) ** 0.5 or 1.0
    return [round(x / n, 6) for x in out]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self._send(200, {"object": "list", "data": [
                {"id": "mock-chat", "object": "model"},
                {"id": "mock-embed", "object": "model"}]})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(n) or b"{}")
        path = self.path.rstrip("/")
        if path.endswith("/embeddings"):
            texts = payload.get("input") or []
            if isinstance(texts, str):
                texts = [texts]
            return self._send(200, {
                "object": "list",
                "data": [{"object": "embedding", "index": i, "embedding": vec(t)}
                         for i, t in enumerate(texts)],
                "model": payload.get("model", "mock-embed"),
                "usage": {"prompt_tokens": 8, "total_tokens": 8},
            })
        if path.endswith("/chat/completions"):
            msgs = payload.get("messages") or []
            system = " ".join(m.get("content", "") for m in msgs if m.get("role") == "system")
            user = " ".join(m.get("content", "") for m in msgs if m.get("role") == "user")
            if "<|#|>" in system:
                content = EXTRACT
            elif "high_level_keywords" in (system + user) or "keywords" in user.lower():
                content = json.dumps({"high_level_keywords": ["turbidity current", "alluvial cyclicity"],
                                      "low_level_keywords": ["Bouma sequence", "Willwood Formation"]})
            else:
                content = ("（模拟回答）沉积记录中浊流形成的鲍马序列、Willwood 组的岁差旋回等"
                           "均由文献证据支持。")
            return self._send(200, {
                "id": "chatcmpl-mock", "object": "chat.completion",
                "created": int(time.time()), "model": payload.get("model", "mock-chat"),
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            })
        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", 8799), Handler)
    print("mock openai server on http://127.0.0.1:8799/v1")
    srv.serve_forever()
