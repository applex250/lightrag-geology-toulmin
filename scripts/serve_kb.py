# -*- coding: utf-8 -*-
"""serve_kb.py —— 用同一份 .env 启动 LightRAG 官方 Web 服务（WebUI + REST API）。

    python scripts/serve_kb.py                 # 默认 http://127.0.0.1:9621
    python scripts/serve_kb.py --port 9622 --host 0.0.0.0

启动后浏览器打开 http://127.0.0.1:9621/webui 可做文档管理、图谱浏览、对话式检索。
注意：WebUI 上传的新文件走服务端自己的解析/分块流程；命令行构建的文献不受影响。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K


def write_server_env(cfg: K.KBConfig) -> str:
    """服务端要求工作目录存在 .env，否则会交互式询问；按服务端变量名补一份。"""
    p = os.path.join(cfg.work_dir, ".env")
    if os.path.exists(p):
        return p
    text = "\n".join([
        "# 由 scripts/serve_kb.py 自动生成（LightRAG 服务端配置）",
        "LLM_BINDING=openai",
        f"LLM_BINDING_HOST={cfg.llm_base_url}",
        f"LLM_BINDING_API_KEY={cfg.llm_api_key}",
        f"LLM_MODEL={cfg.llm_model}",
        "EMBEDDING_BINDING=openai",
        f"EMBEDDING_BINDING_HOST={cfg.embed_base_url}",
        f"EMBEDDING_BINDING_API_KEY={cfg.embed_api_key}",
        f"EMBEDDING_MODEL={cfg.embed_model}",
        f"EMBEDDING_DIM={cfg.embed_dim}",
        f"WORKING_DIR={cfg.work_dir}",
        f"CHUNK_SIZE={cfg.chunk_tokens}",
        f"MAX_ASYNC={cfg.llm_max_async}",
        "",
    ])
    open(p, "w", encoding="utf-8", newline="\n").write(text)
    return p


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", default="9621")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    ap.add_argument("--key", default="", help="给 API 加访问口令（可空）")
    args = ap.parse_args()

    cfg = K.KBConfig.from_env(args.env)
    env = dict(os.environ)
    env.update({
        "LLM_BINDING": "openai",
        "LLM_BINDING_HOST": cfg.llm_base_url,
        "LLM_BINDING_API_KEY": cfg.llm_api_key,
        "LLM_MODEL": cfg.llm_model,
        "EMBEDDING_BINDING": "openai",
        "EMBEDDING_BINDING_HOST": cfg.embed_base_url,
        "EMBEDDING_BINDING_API_KEY": cfg.embed_api_key,
        "EMBEDDING_MODEL": cfg.embed_model,
        "EMBEDDING_DIM": str(cfg.embed_dim),
        "WORKING_DIR": cfg.work_dir,
        "CHUNK_SIZE": str(cfg.chunk_tokens),
        "MAX_ASYNC": str(cfg.llm_max_async),
        "HOST": args.host,
        "PORT": str(args.port),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
    })
    if args.key:
        env["LIGHTRAG_API_KEY"] = args.key

    os.makedirs(cfg.work_dir, exist_ok=True)
    env_file = write_server_env(cfg)
    print(f"服务端配置: {env_file}")

    exe = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       ".venv", "Scripts", "lightrag-server.exe")
    cmd = [exe, "--host", args.host, "--port", str(args.port),
           "--working-dir", cfg.work_dir, "--llm-binding", "openai",
           "--embedding-binding", "openai", "--log-level", "INFO"]
    if not os.path.exists(exe):
        cmd = [sys.executable, "-m", "lightrag.api.lightrag_server",
               "--host", args.host, "--port", str(args.port),
               "--working-dir", cfg.work_dir, "--llm-binding", "openai",
               "--embedding-binding", "openai", "--log-level", "INFO"]
    # 模型名/基址/密钥通过环境变量传入（服务端只从 env 读取，没有 --llm-model 参数）
    if args.key:
        cmd += ["--key", args.key]

    print("启动:", " ".join(cmd))
    print(f"WebUI: http://{args.host}:{args.port}/webui")
    try:
        # stdin 指向 DEVNULL：服务端在缺少工作目录 .env 时会交互式提问，非交互场景直接跳过
        return subprocess.call(cmd, env=env, cwd=cfg.work_dir,
                               stdin=subprocess.DEVNULL)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
