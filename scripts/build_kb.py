# -*- coding: utf-8 -*-
"""build_kb.py —— 把 docs/*.md 增量灌入 LightRAG 知识库（实体/关系抽取 + 向量索引）。

用法
    python scripts/build_kb.py --dry-run              # 只分块统计，不调用模型
    python scripts/build_kb.py                        # 正式构建（读 .env 配置）
    python scripts/build_kb.py --limit 2              # 先跑 2 篇试试水
    python scripts/build_kb.py --only Abels           # 按 doc_id 前缀 / 标题关键字过滤
    python scripts/build_kb.py --force                # 已处理的文献也重做
    python scripts/build_kb.py --reset                # 清空 kb_storage 后重来（不可逆）

幂等与断点续跑
    每篇文献以 doc_id 为 LightRAG 文档 id；已 PROCESSED 的默认跳过。
    LLM 抽取结果走 LightRAG 自带缓存，中断后重跑不会重复付费/重复等待。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K


def setup_logging(log_path: str) -> None:
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for h in list(root.handlers):
        root.removeHandler(h)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root.addHandler(sh)
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)


def select_docs(manifest: dict, only: str | None, limit: int) -> list[dict]:
    docs = manifest["docs"]
    if only:
        key = only.lower()
        docs = [d for d in docs
                if key in d["doc_id"].lower() or key in d["title"].lower()
                or key in d.get("pdf_name", "").lower()]
    if limit:
        docs = docs[:limit]
    return docs


async def doc_status_map(rag, doc_ids: list[str]) -> dict[str, str]:
    """兼容旧接口：改为使用 kb_common 的逐条读取。"""
    return await K.doc_status_map(rag, doc_ids)


async def run(args) -> int:
    cfg = K.KBConfig.from_env(args.env)
    if args.chunk_tokens:
        cfg.chunk_tokens = args.chunk_tokens
    if args.max_async:
        cfg.llm_max_async = args.max_async
    if args.parallel:
        cfg.max_parallel_insert = args.parallel

    manifest = K.load_manifest(cfg.manifest)
    docs = select_docs(manifest, args.only, args.limit)
    if not docs:
        print("没有匹配的文献。")
        return 2

    tok = K.get_tokenizer()
    plan = []
    for d in docs:
        text = open(d["md"], encoding="utf-8").read()
        chunks = K.split_markdown(text, tok, max_tokens=cfg.chunk_tokens,
                                  target=cfg.chunk_target)
        plan.append((d, text, chunks))

    total_chunks = sum(len(p[2]) for p in plan)
    total_tokens = sum(c["tokens"] for p in plan for c in p[2])
    print(f"待处理文献: {len(plan)} 篇 | 分块: {total_chunks} | 分块 token 合计: {total_tokens:,}")
    print(f"分块参数: max={cfg.chunk_tokens} target={cfg.chunk_target} "
          f"| 平均 {total_tokens / max(1, total_chunks):.0f} token/块")

    if args.dry_run:
        print("\n每篇明细:")
        for d, _t, ch in plan[: args.verbose or 12]:
            print(f"  {d['doc_id']}  {len(ch):>4} 块  {sum(c['tokens'] for c in ch):>7,} tok  "
                  f"{d['title'][:64]}")
        if len(plan) > (args.verbose or 12):
            print(f"  ... 其余 {len(plan) - (args.verbose or 12)} 篇省略")
        print(f"\n[dry-run] 未调用任何模型。预计抽取调用 {total_chunks}~{total_chunks * 2} 次"
              f"（含 gleaning），输入 {total_tokens:,} token 量级。")
        return 0

    missing = cfg.validate()
    if missing:
        print("缺少模型配置: " + ", ".join(missing))
        print(f"请先运行: python scripts/probe_api.py --base-url <你的本地API> 生成 {args.env}")
        return 3

    print(f"LLM   : {cfg.llm_model} @ {cfg.llm_base_url}  [{cfg.llm_binding}]")
    print(f"Embed : {cfg.embed_model} @ {cfg.embed_base_url} (dim={cfg.embed_dim})  [{cfg.embed_binding}]")
    print(f"存储  : {cfg.work_dir}")

    if args.reset:
        if os.path.isdir(cfg.work_dir):
            shutil.rmtree(cfg.work_dir)
            print(f"已清空 {cfg.work_dir}")
        os.makedirs(cfg.work_dir, exist_ok=True)

    rag = await K.init_rag(cfg)
    logging.info("storages ready, workspace=%s", rag.workspace or "(default)")

    statuses = await K.doc_status_map(rag, [d["doc_id"] for d, _t, _c in plan])
    todo = []
    for d, text, chunks in plan:
        st = statuses.get(d["doc_id"], "")
        if st == "processed" and not args.force:
            logging.info("skip %s (already processed)", d["doc_id"])
            continue
        todo.append((d, text, chunks))
    if not todo:
        print("全部文献都已处理，无需重建。用 --force 可强制重做。")
        await rag.finalize_storages()
        return 0

    print(f"本次需要抽取: {len(todo)} 篇 / {sum(len(c) for _d, _t, c in todo)} 块\n")
    t_start = time.time()
    done_chunks = 0
    failed = []
    for idx, (d, text, chunks) in enumerate(todo, 1):
        t0 = time.time()
        print(f"[{idx}/{len(todo)}] {d['doc_id']}  {len(chunks)} 块  {d['title'][:70]}")
        try:
            await rag.apipeline_enqueue_documents(
                [text],
                ids=[d["doc_id"]],
                file_paths=[d["pdf"]],
                process_options="C",
            )
            await rag.apipeline_process_enqueue_documents()
            dt = time.time() - t0
            done_chunks += len(chunks)
            print(f"    ✓ 完成 {dt / 60:.1f} min  "
                  f"({sum(c['tokens'] for c in chunks) / max(dt, 1e-6):.0f} token/s)")
        except Exception as e:
            failed.append((d["doc_id"], repr(e)))
            print(f"    ✗ 失败: {e!r}")
            logging.exception("document failed: %s", d["doc_id"])

    # 汇总
    try:
        counts = await storage_counts(rag)
    except Exception as e:
        counts = {"error": repr(e)}
    elapsed = time.time() - t_start
    summary = {
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "docs_processed": len(todo) - len(failed),
        "docs_failed": failed,
        "chunks": done_chunks,
        "elapsed_min": round(elapsed / 60, 1),
        "storages": counts,
    }
    out = os.path.join(K.KB_ROOT, "build_summary.json")
    json.dump(summary, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n=== 构建汇总 ===")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    await rag.finalize_storages()
    return 0 if not failed else 1


async def storage_counts(rag) -> dict:
    """统计实体/关系/文本块数量。"""
    out: dict = {}
    try:
        out["entities"] = len(await rag.chunk_entity_relation_graph.get_all_labels())
    except Exception:
        pass
    try:
        out["relations"] = len(await rag.chunk_entity_relation_graph.get_all_edges())
    except Exception:
        pass
    try:
        rows = await rag.text_chunks.list_keys() if hasattr(rag.text_chunks, "list_keys") else None
        if rows is not None:
            out["chunks"] = len(rows)
    except Exception:
        pass
    try:
        st = await rag.doc_status.get_all_status_counts()
        st = {getattr(k, "value", k): v for k, v in (st or {}).items()}
        out["doc_status"] = st
        out["docs_total"] = sum(v for k, v in st.items() if str(k).lower() != "all")
    except Exception:
        pass
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="构建 LightRAG 知识库")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    ap.add_argument("--dry-run", action="store_true", help="只分块统计")
    ap.add_argument("--only", default="", help="按 doc_id/标题/文件名过滤")
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 篇")
    ap.add_argument("--force", action="store_true", help="已处理的也重做")
    ap.add_argument("--reset", action="store_true", help="清空知识库后重建（不可逆）")
    ap.add_argument("--chunk-tokens", type=int, default=0)
    ap.add_argument("--max-async", type=int, default=0)
    ap.add_argument("--parallel", type=int, default=0)
    ap.add_argument("--verbose", type=int, default=0)
    ap.add_argument("--log", default=os.path.join(K.KB_ROOT, "logs", "build.log"))
    args = ap.parse_args()

    setup_logging(os.path.join(K.KB_ROOT, "logs",
                               f"build_{time.strftime('%Y%m%d_%H%M%S')}.log"))
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
