# -*- coding: utf-8 -*-
"""ask_kb.py —— 查询 LightRAG 知识库。

用法
    python scripts/ask_kb.py "河流相砂岩中潮汐影响的识别标志有哪些？"
    python scripts/ask_kb.py "..." --mode global --top-k 60 --show-refs
    python scripts/ask_kb.py                              # 交互模式
    python scripts/ask_kb.py "..." --json                 # 结构化输出（含引用）

mode 说明
    mix     图谱 + 向量（默认，最全面）
    hybrid  图谱局部 + 全局
    local   以实体为中心（问“某地/某组/某构造是什么”）
    global  以关系/主题为中心（问“有哪些控制因素/模式”）
    naive   纯向量检索（不看图谱）
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K


def extract_citation(chunk_text: str, file_path: str | None) -> str:
    """从块的 '[...]' 面包屑或 file_path 里整理出可读来源。"""
    label = ""
    for line in (chunk_text or "").strip().splitlines()[:1]:
        line = line.strip()
        if line.startswith("[") and "]" in line:
            label = line[1: line.index("]")].strip()
    if label and file_path:
        return f"{label} ({os.path.basename(file_path)})"
    return label or (os.path.basename(file_path) if file_path else "?")


async def do_ask(rag, cfg: K.KBConfig, query: str, args) -> None:
    from lightrag import QueryParam

    param = QueryParam(
        mode=args.mode,
        top_k=args.top_k,
        chunk_top_k=args.chunk_top_k,
        enable_rerank=bool(cfg.rerank),
        include_references=bool(args.show_refs),
        user_prompt=args.instruction or None,
    )
    result = await rag.aquery_llm(query, param=param)

    content, data = "", {}
    if isinstance(result, dict):
        lr = result.get("llm_response") or {}
        content = lr.get("content") if isinstance(lr, dict) else str(lr)
        data = result.get("data") or {}
    else:
        content = str(result)

    if args.json:
        print(json.dumps({
            "query": query,
            "answer": content,
            "references": data.get("references") or [],
            "entities": [e.get("entity") for e in (data.get("entities") or [])],
            "relationships": len(data.get("relationships") or []),
        }, ensure_ascii=False, indent=1))
        return

    print("\n" + (content or "（空回答）").strip() + "\n")
    if args.show_refs:
        chunks = data.get("chunks") or data.get("references") or []
        print("--- 引用片段 ---")
        for i, c in enumerate(chunks[: args.max_refs], 1):
            if isinstance(c, dict):
                txt, fp = c.get("content", ""), c.get("file_path")
            else:
                txt, fp = str(c), None
            print(f"[{i}] {extract_citation(txt, fp)}")
            print("    " + " ".join(txt.replace("\n", " ").split())[:220] + " ...")


async def run(cfg: K.KBConfig, args, question: str) -> int:
    rag = await K.init_rag(cfg)
    try:
        if question:
            await do_ask(rag, cfg, question, args)
            return 0
        print("进入交互模式，输入问题回车；空行或 exit 退出。")
        while True:
            try:
                line = input("\nQ> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not line or line.lower() in ("exit", "quit", "q"):
                break
            try:
                await do_ask(rag, cfg, line, args)
            except Exception as e:
                print(f"[查询失败] {e!r}")
        return 0
    finally:
        await rag.finalize_storages()


def main() -> int:
    ap = argparse.ArgumentParser(description="查询 LightRAG 知识库")
    ap.add_argument("question", nargs="*", help="问题文本（省略则进入交互模式）")
    ap.add_argument("--mode", default="mix",
                    choices=["mix", "hybrid", "local", "global", "naive"])
    ap.add_argument("--top-k", type=int, default=40)
    ap.add_argument("--chunk-top-k", type=int, default=20)
    ap.add_argument("--show-refs", action="store_true", help="显示引用片段")
    ap.add_argument("--max-refs", type=int, default=6)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--instruction", default="", help="附加回答要求，例如“用中文作答，标注文献来源”")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    args = ap.parse_args()

    cfg = K.KBConfig.from_env(args.env)
    missing = cfg.validate()
    if missing:
        print("缺少模型配置: " + ", ".join(missing) +
              "\n请先运行: python scripts/probe_api.py --base-url <本地API> --selftest")
        return 3
    if not os.path.isdir(cfg.work_dir):
        print(f"知识库尚未构建（{cfg.work_dir} 不存在），先运行 scripts/build_kb.py")
        return 4

    return asyncio.run(run(cfg, args, " ".join(args.question).strip()))


if __name__ == "__main__":
    sys.exit(main())
