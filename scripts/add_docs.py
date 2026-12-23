# -*- coding: utf-8 -*-
"""add_docs.py —— 往已建好的知识库里追加零散文档（.md / .txt），不必改 manifest。

适合“以后又找到几篇、先手工转成 Markdown 再入库”的场景。doc_id 由内容哈希生成，
重复运行同一文件会自动跳过（幂等）。

    python scripts/add_docs.py paperA.md paperB.txt
    python scripts/add_docs.py D:\\new_papers\\*.md --dry-run
    python scripts/add_docs.py extras\\ --recursive
    python scripts/add_docs.py new.md --title "自定义标题"
"""
from __future__ import annotations

import argparse
import asyncio
import glob
import hashlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

EXTS = {".md", ".markdown", ".txt"}


def collect(paths: list[str], recursive: bool) -> list[str]:
    out: list[str] = []
    for p in paths:
        if os.path.isdir(p):
            if recursive:
                for root, _d, files in os.walk(p):
                    for f in files:
                        if os.path.splitext(f)[1].lower() in EXTS:
                            out.append(os.path.join(root, f))
            else:
                for f in sorted(os.listdir(p)):
                    fp = os.path.join(p, f)
                    if os.path.isfile(fp) and os.path.splitext(f)[1].lower() in EXTS:
                        out.append(fp)
        elif any(ch in p for ch in "*?["):
            out.extend(sorted(glob.glob(p)))
        else:
            out.append(p)
    seen, uniq = set(), []
    for f in out:
        if not os.path.isfile(f):
            print(f"  ! 跳过（不存在）: {f}")
            continue
        if os.path.splitext(f)[1].lower() not in EXTS:
            print(f"  ! 跳过（非 md/txt）: {f}")
            continue
        a = os.path.abspath(f)
        if a not in seen:
            seen.add(a)
            uniq.append(a)
    return uniq


def doc_id_of(text: str) -> str:
    return "ext-" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def title_of(text: str, fallback: str) -> str:
    for line in text.splitlines()[:20]:
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


async def run(cfg: K.KBConfig, files: list[str], args) -> int:
    tok = K.get_tokenizer()

    plan = []
    for f in files:
        text = open(f, encoding="utf-8", errors="replace").read()
        if not text.strip():
            print(f"  ! 跳过（空文件）: {f}")
            continue
        did = doc_id_of(text)
        chunks = K.split_markdown(text, tok, max_tokens=cfg.chunk_tokens, target=cfg.chunk_target)
        plan.append({"file": f, "id": did, "text": text,
                     "title": args.title or title_of(text, os.path.splitext(os.path.basename(f))[0]),
                     "chunks": chunks})

    if not plan:
        print("没有可入库的文件。")
        return 2
    total_chunks = sum(len(p["chunks"]) for p in plan)
    total_tok = sum(c["tokens"] for p in plan for c in p["chunks"])
    print(f"待入库: {len(plan)} 个文件 | {total_chunks} 块 | {total_tok:,} token")
    for p in plan:
        print(f"  {p['id']}  {len(p['chunks']):>4} 块  {p['title'][:60]}")

    if args.dry_run:
        print("[dry-run] 未写库。")
        return 0

    missing = cfg.validate()
    if missing:
        print("缺少模型配置: " + ", ".join(missing))
        return 3
    if not os.path.isdir(cfg.work_dir):
        print(f"知识库尚未构建（{cfg.work_dir}），先跑 build_kb.py")
        return 4

    rag = await K.init_rag(cfg)
    try:
        statuses = await K.doc_status_map(rag, [p["id"] for p in plan])
        todo = [p for p in plan if statuses.get(p["id"]) != "processed" or args.force]
        print(f"新增: {len(todo)} 个（已存在跳过 {len(plan) - len(todo)} 个）")
        for i, p in enumerate(todo, 1):
            t0 = time.time()
            print(f"[{i}/{len(todo)}] {p['title'][:60]}  {len(p['chunks'])} 块")
            try:
                await rag.apipeline_enqueue_documents(
                    [p["text"]], ids=[p["id"]], file_paths=[p["file"]], process_options="C")
                await rag.apipeline_process_enqueue_documents()
                print(f"    ✓ {time.time() - t0:.1f}s")
            except Exception as e:
                print(f"    ✗ {e!r}")
        counts = {}
        try:
            counts["entities"] = len(await rag.chunk_entity_relation_graph.get_all_labels())
            counts["relations"] = len(await rag.chunk_entity_relation_graph.get_all_edges())
        except Exception:
            pass
        print("知识库现状:", counts)
    finally:
        await rag.finalize_storages()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="追加零散 Markdown/TXT 到知识库")
    ap.add_argument("paths", nargs="+", help="文件、目录或通配符")
    ap.add_argument("--recursive", action="store_true")
    ap.add_argument("--title", default="", help="单文件时覆盖标题")
    ap.add_argument("--force", action="store_true", help="已入库的也重做")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    args = ap.parse_args()

    files = collect(args.paths, args.recursive)
    if not files:
        print("没有找到 md/txt 文件。")
        return 2
    cfg = K.KBConfig.from_env(args.env)
    return asyncio.run(run(cfg, files, args))


if __name__ == "__main__":
    sys.exit(main())
