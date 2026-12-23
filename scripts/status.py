# -*- coding: utf-8 -*-
"""status.py —— 查看知识库现状：文档处理进度、实体/关系/文本块规模、存储占用。

    python scripts/status.py            # 概要
    python scripts/status.py --docs     # 列出每篇文献的处理状态
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K


def dir_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


async def run(cfg: K.KBConfig, show_docs: bool) -> int:
    if not os.path.isdir(cfg.work_dir):
        print(f"知识库目录不存在: {cfg.work_dir}")
        return 4
    rag = await K.init_rag(cfg, with_llm=False)
    try:
        print(f"知识库目录 : {cfg.work_dir}  ({human(dir_size(cfg.work_dir))})")
        print(f"工作空间   : {rag.workspace or '(default)'}")
        try:
            counts = await rag.doc_status.get_all_status_counts()
            counts = {getattr(k, "value", k): v for k, v in (counts or {}).items()}
            print("文档状态   :", counts or "{}")
        except Exception as e:
            print("文档状态   : 读取失败", repr(e))
        try:
            labels = await rag.chunk_entity_relation_graph.get_all_labels()
            edges = await rag.chunk_entity_relation_graph.get_all_edges()
            print(f"图谱       : {len(labels):,} 个实体 / {len(edges):,} 条关系")
        except Exception as e:
            print("图谱       : 读取失败", repr(e))
        try:
            n = 0
            async for _row in rag.text_chunks.iter_rows():
                n += 1
            print(f"文本块     : {n:,}")
        except Exception:
            pass

        if show_docs:
            manifest = K.load_manifest(cfg.manifest)
            ids = [d["doc_id"] for d in manifest["docs"]]
            by_id = await K.doc_status_map(rag, ids)
            print("\n文献处理状态:")
            for d in manifest["docs"]:
                st = by_id.get(d["doc_id"], "未处理")
                mark = "✓" if st == "processed" else ("·" if st == "未处理" else "!")
                print(f"  {mark} {d['doc_id']}  {st:<10} {d['title'][:70]}")
        return 0
    finally:
        await rag.finalize_storages()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", action="store_true")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    args = ap.parse_args()
    cfg = K.KBConfig.from_env(args.env)
    return asyncio.run(run(cfg, args.docs))


if __name__ == "__main__":
    sys.exit(main())
