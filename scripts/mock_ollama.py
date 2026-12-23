# -*- coding: utf-8 -*-
"""本地假 Ollama 服务：用于在没有真实 Ollama 时验证原生接入分支。

GET  /api/tags     —— 模型列表
POST /api/chat     —— 抽取 / 关键词 / 问答三种返回
POST /api/embed    —— 64 维哈希向量（新版接口）
POST /api/embeddings —— 旧版单条接口
"""
import hashlib
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EXTRACT = """entity<|#|>Turbidity current<|#|>Process<|#|>A sediment gravity flow that travels downslope and deposits graded beds.<|#|>
entity<|#|>Bouma sequence<|#|>Concept<|#|>An idealised fining-upward turbidite bed with divisions Ta to Te.<|#|>
entity<|#|>Willwood Formation<|#|>StratigraphicUnit<|#|>A lower Eocene fluvial formation in the Bighorn Basin, Wyoming.<|#|>
entity<|#|>Precession<|#|>TimeUnit<|#|>Orbital climate cycle with a period of about 21 kyr.<|#|>
relation<|#|>Turbidity current<|#|>Bouma sequence<|#|>depositional model<|#|>Turbidity currents deposit the Bouma sequence.<|#|>
relation<|#|>Willwood Formation<|#|>Precession<|#|>orbital forcing<|#|>Willwood cyclicity is paced by precession.<|#|>
<|COMPLETE|>"""


def vec(text: str, dim: int = 64):
    h = hashlib.sha256(text.encode("utf-8")).digest()
    out = [(b / 255.0 - 0.5) for b in h]
    out = (out * ((dim // len(out)) + 1))[:dim]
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
        if self.path.rstrip("/") == "/api/tags":
            return self._send(200, {"models": [
                {"name": "mock-llm:latest", "model": "mock-llm:latest", "size": 1},
                {"name": "mock-embed:latest", "model": "mock-embed:latest", "size": 1}]})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(n) or b"{}")
        path = self.path.rstrip("/")
        if path in ("/api/embed", "/api/embeddings"):
            if path == "/api/embeddings":
                return self._send(200, {"embedding": vec(payload.get("prompt", ""))})
            texts = payload.get("input") or []
            if isinstance(texts, str):
                texts = [texts]
            return self._send(200, {"embeddings": [vec(t) for t in texts],
                                    "prompt_eval_count": 8})
        if path == "/api/chat":
            msgs = payload.get("messages") or []
            system = " ".join(m.get("content", "") for m in msgs if m.get("role") == "system")
            user = " ".join(m.get("content", "") for m in msgs if m.get("role") == "user")
            if "<|#|>" in system:
                content = EXTRACT
            elif "high_level_keywords" in (system + user) or "keywords" in user.lower():
                content = json.dumps({"high_level_keywords": ["turbidity current", "alluvial cyclicity"],
                                      "low_level_keywords": ["Bouma sequence", "Willwood Formation"]})
            else:
                content = "（模拟 Ollama 回答）沉积记录中浊流形成的鲍马序列、Willwood 组岁差旋回均有文献支持。"
            return self._send(200, {
                "model": payload.get("model", "mock-llm"),
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "message": {"role": "assistant", "content": content},
                "done": True, "done_reason": "stop",
                "prompt_eval_count": 120, "eval_count": 60,
            })
        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", 11499), Handler)
    print("mock ollama on http://127.0.0.1:11499")
    srv.serve_forever()
