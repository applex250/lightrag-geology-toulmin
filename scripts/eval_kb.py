# -*- coding: utf-8 -*-
"""eval_kb.py —— 检索召回评测：用一组“期望命中文献”的题目量化知识库质量。

    python scripts/eval_kb.py                     # 全部题目，默认 mix
    python scripts/eval_kb.py --mode local        # 换检索模式
    python scripts/eval_kb.py --limit 3           # 只跑前 3 题（省时间）
    python scripts/eval_kb.py --show-chunks       # 打印每题命中的块预览

指标
    Hit@1 / Hit@3 / Hit@5  —— 期望文献是否出现在前 k 个检索块里
    MRR                    —— 第一条命中位置的倒数均值
题目与期望文献见 eval/questions.json（可自行增删）。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K


def build_map(manifest: dict) -> dict[str, str]:
    m = {}
    for d in manifest["docs"]:
        m[os.path.basename(d.get("pdf_name") or d.get("pdf") or "")] = d["doc_id"]
        m[d["doc_id"]] = d["doc_id"]
    return m


def path_to_doc(file_path: str | None, mapping: dict[str, str]) -> str | None:
    if not file_path:
        return None
    base = os.path.basename(file_path)
    if base in mapping:
        return mapping[base]
    # 兜底：按前缀匹配（file_path 可能被截断）
    for k, v in mapping.items():
        if k.endswith(".pdf") and (base.startswith(k[:40]) or k.startswith(base[:40])):
            return v
    return None


async def run(cfg: K.KBConfig, args) -> int:
    from lightrag import QueryParam

    qfile = args.questions or os.path.join(K.KB_ROOT, "eval", "questions.json")
    qs = json.load(open(qfile, encoding="utf-8"))
    if args.limit:
        qs = qs[: args.limit]
    manifest = K.load_manifest(cfg.manifest)
    mapping = build_map(manifest)

    rag = await K.init_rag(cfg)
    rows, hits = [], {1: 0, 3: 0, 5: 0}
    rr_sum = 0.0
    t0 = time.time()
    try:
        for item in qs:
            param = QueryParam(mode=args.mode, top_k=args.top_k,
                               chunk_top_k=args.chunk_top_k, enable_rerank=False)
            res = await rag.aquery_data(item["q"], param=param)
            data = res.get("data") or {}
            chunks = data.get("chunks") or []
            got = [path_to_doc(c.get("file_path"), mapping) for c in chunks]
            expect = set(item["expect"])
            rank = next((i + 1 for i, d in enumerate(got) if d in expect), 0)
            if rank:
                rr_sum += 1.0 / rank
                for k in hits:
                    if rank <= k:
                        hits[k] += 1
            rows.append({
                "id": item["id"], "q": item["q"], "expect": item["expect"],
                "rank": rank, "retrieved": [d for d in got if d],
                "chunks": [{"file_path": c.get("file_path"),
                            "content": (c.get("content") or "")[:220]} for c in chunks],
            })
            mark = f"top-{rank}" if rank else "MISS"
            print(f"{item['id']}  {mark:<7} {item['q'][:52]}")
            if rank == 0 and args.verbose:
                print("       retrieved:", [d for d in got if d][:6])
            if args.show_chunks and chunks:
                print("       " + " ".join((chunks[0].get("content") or "").split())[:160])
    finally:
        await rag.finalize_storages()

    n = len(rows)
    summary = {
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": args.mode, "top_k": args.top_k, "chunk_top_k": args.chunk_top_k,
        "questions": n,
        "hit@1": round(hits[1] / n, 3),
        "hit@3": round(hits[3] / n, 3),
        "hit@5": round(hits[5] / n, 3),
        "mrr": round(rr_sum / n, 3),
        "elapsed_s": round(time.time() - t0, 1),
        "detail": rows,
    }
    os.makedirs(os.path.join(K.KB_ROOT, "eval"), exist_ok=True)
    out = os.path.join(K.KB_ROOT, "eval", f"results_{time.strftime('%Y%m%d_%H%M%S')}.json")
    json.dump(summary, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n=== 评测汇总（mode={args.mode}, n={n}）===")
    print(f"Hit@1={summary['hit@1']:.3f}  Hit@3={summary['hit@3']:.3f}  "
          f"Hit@5={summary['hit@5']:.3f}  MRR={summary['mrr']:.3f}  "
          f"用时 {summary['elapsed_s']}s")
    print(f"明细: {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="知识库检索召回评测")
    ap.add_argument("--mode", default="mix",
                    choices=["mix", "hybrid", "local", "global", "naive"])
    ap.add_argument("--top-k", type=int, default=40)
    ap.add_argument("--chunk-top-k", type=int, default=20)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--questions", default="")
    ap.add_argument("--show-chunks", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    args = ap.parse_args()
    cfg = K.KBConfig.from_env(args.env)
    missing = cfg.validate()
    if missing:
        print("缺少模型配置: " + ", ".join(missing))
        return 3
    if not os.path.isdir(cfg.work_dir):
        print(f"知识库尚未构建: {cfg.work_dir}")
        return 4
    return asyncio.run(run(cfg, args))


if __name__ == "__main__":
    sys.exit(main())
