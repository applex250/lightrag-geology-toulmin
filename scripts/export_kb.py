# -*- coding: utf-8 -*-
"""export_kb.py —— 把知识库导出成表格，便于人工核对与下游使用。

    python scripts/export_kb.py                 # 导出实体表、关系表、类型统计
    python scripts/export_kb.py --top 100       # 只导出度数最高的 100 个实体
    python scripts/export_kb.py --format md     # 额外生成 Markdown 摘要

输出（默认 E:\\RAGK\\ragkb\\exports\\）
    entities.csv     name, type, degree, description, source_file_path
    relations.csv    source, target, keywords, weight, description
    summary.md       规模、类型分布、Top 实体、Top 关系
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import re
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K


def clean(text) -> str:
    if text is None:
        return ""
    s = str(text)
    s = re.sub(r"<SEP>", " ", s)
    return " ".join(s.split())


async def run(cfg: K.KBConfig, args) -> int:
    outdir = args.out or os.path.join(K.KB_ROOT, "exports")
    os.makedirs(outdir, exist_ok=True)

    rag = await K.init_rag(cfg, with_llm=False)
    try:
        nodes = await rag.chunk_entity_relation_graph.get_all_nodes()
        edges = await rag.chunk_entity_relation_graph.get_all_edges()
    finally:
        await rag.finalize_storages()

    degree = Counter()
    for e in edges:
        degree[e.get("source")] += 1
        degree[e.get("target")] += 1

    nodes = sorted(nodes, key=lambda n: (-degree[n.get("id")], str(n.get("id"))))
    if args.top:
        nodes = nodes[: args.top]

    ent_path = os.path.join(outdir, "entities.csv")
    with open(ent_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name", "type", "degree", "description", "source_file_path"])
        for n in nodes:
            w.writerow([clean(n.get("id")), clean(n.get("entity_type")),
                        degree[n.get("id")], clean(n.get("description"))[:2000],
                        clean(n.get("file_path"))])

    rel_path = os.path.join(outdir, "relations.csv")
    with open(rel_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "target", "keywords", "weight", "description"])
        for e in sorted(edges, key=lambda x: -float(x.get("weight") or 0)):
            w.writerow([clean(e.get("source")), clean(e.get("target")),
                        clean(e.get("keywords")), e.get("weight"),
                        clean(e.get("description"))[:2000]])

    types = Counter(clean(n.get("entity_type")) or "?" for n in nodes)
    summary = {
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "kb_dir": cfg.work_dir, "entities": len(nodes), "relations": len(edges),
        "types": dict(types.most_common()),
    }
    json.dump(summary, open(os.path.join(outdir, "summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    if args.format == "md":
        lines = [f"# 知识库导出  ({summary['when']})", "",
                 f"- 知识库目录: `{cfg.work_dir}`",
                 f"- 实体: {len(nodes)}   关系: {len(edges)}", "",
                 "## 实体类型分布", ""]
        lines += [f"- {t}: {c}" for t, c in types.most_common()]
        lines += ["", "## 度数最高的实体", ""]
        for n in nodes[: min(30, len(nodes))]:
            lines.append(f"- **{clean(n.get('id'))}** [{clean(n.get('entity_type'))}] "
                         f"degree={degree[n.get('id')]} — {clean(n.get('description'))[:120]}")
        open(os.path.join(outdir, "summary.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
        print("Markdown:", os.path.join(outdir, "summary.md"))

    print(f"实体 {len(nodes)} 条 -> {ent_path}")
    print(f"关系 {len(edges)} 条 -> {rel_path}")
    print("类型分布:", dict(types.most_common(8)))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="导出知识库实体/关系")
    ap.add_argument("--out", default="")
    ap.add_argument("--top", type=int, default=0, help="只导出度数最高的 N 个实体")
    ap.add_argument("--format", default="csv", choices=["csv", "md"])
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    args = ap.parse_args()
    cfg = K.KBConfig.from_env(args.env)
    if not os.path.isdir(cfg.work_dir):
        print(f"知识库尚未构建: {cfg.work_dir}")
        return 4
    return asyncio.run(run(cfg, args))


if __name__ == "__main__":
    sys.exit(main())
