# -*- coding: utf-8 -*-
"""dedup_entities.py —— 合并知识图谱里的近重复实体（单复数、大小写、标点差异）。

建库后跑一次即可，降低图谱碎片化、提升检索命中。

    python scripts/dedup_entities.py --dry-run      # 只列出将会合并的组
    python scripts/dedup_entities.py --apply        # 真正合并
    python scripts/dedup_entities.py --apply --min-degree 2

判定规则（保守）
    归一化后完全相同才算候选：小写、去标点、压缩空格、末词去复数
    （Sandstones→Sandstone、Facies→Facies、Bodies→Body）。
    默认要求同类型；类型为 UNKNOWN/Other 的视为同一类。可用 --allow-type-mismatch 放开。

合并策略
    目标实体取组内度数最高者（并列取最短名），描述保留最长的，类型取最常见的非 UNKNOWN 类型。
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

PUNCT_RE = re.compile(r"[^\w\s]")  # 连字符、斜杠等一律视作空格
GENERIC_TYPES = {"unknown", "other", "", "none"}


def norm(name: str, singular: bool = True) -> str:
    s = PUNCT_RE.sub(" ", name.lower())
    s = " ".join(s.split())
    if singular:
        words = s.split()
        if words:
            w = words[-1]
            if w.endswith("ies") and len(w) > 4:
                w = w[:-3] + "y"
            elif re.search(r"(ses|xes|zes|ches|shes)$", w):
                w = w[:-2]
            elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
                w = w[:-1]
            words[-1] = w
            s = " ".join(words)
    return s


async def run(cfg: K.KBConfig, args) -> int:
    rag = await K.init_rag(cfg, with_llm=False)
    try:
        nodes = await rag.chunk_entity_relation_graph.get_all_nodes()
        edges = await rag.chunk_entity_relation_graph.get_all_edges()
        degree = Counter()
        for e in edges:
            degree[e.get("source")] += 1
            degree[e.get("target")] += 1

        info = {}
        for n in nodes:
            name = n.get("id")
            if not name:
                continue
            info[name] = {
                "name": name,
                "type": (n.get("entity_type") or "").strip(),
                "desc": (n.get("description") or "").strip(),
                "degree": degree[name],
            }
        print(f"实体总数: {len(info)}")

        groups: dict[str, list[dict]] = defaultdict(list)
        for it in info.values():
            if len(it["name"]) < 4:
                continue
            groups[norm(it["name"], singular=not args.no_singular)].append(it)

        plan = []
        for key, items in groups.items():
            if len(items) < 2:
                continue
            if max(i["degree"] for i in items) < args.min_degree:
                continue
            types = {i["type"].lower() for i in items}
            strong = {t for t in types if t not in GENERIC_TYPES}
            if len(strong) > 1 and not args.allow_type_mismatch:
                continue
            items.sort(key=lambda x: (-x["degree"], len(x["name"])))
            target = items[0]
            desc = max((i["desc"] for i in items), key=len, default="")
            tcount = Counter(i["type"] for i in items if i["type"].lower() not in GENERIC_TYPES)
            etype = tcount.most_common(1)[0][0] if tcount else (target["type"] or "Other")
            plan.append({"key": key, "target": target, "members": items,
                         "description": desc, "type": etype})

        plan.sort(key=lambda p: -sum(m["degree"] for m in p["members"]))
        print(f"待合并组: {len(plan)}（涉及 {sum(len(p['members']) for p in plan)} 个实体）\n")
        for p in plan[: args.show]:
            print(f"  [{p['type']}] {p['target']['name']}  (deg={p['target']['degree']})")
            for m in p["members"][1:]:
                print(f"      ← {m['name']}  (deg={m['degree']}, type={m['type']})")

        if not args.apply:
            print("\n[dry-run] 未改动。加 --apply 执行合并。")
            return 0

        done = failed = 0
        for i, p in enumerate(plan, 1):
            sources = [m["name"] for m in p["members"][1:]]
            try:
                await rag.amerge_entities(
                    source_entities=sources,
                    target_entity=p["target"]["name"],
                    merge_strategy={"description": "keep_first", "entity_type": "keep_first"},
                    target_entity_data={"description": p["description"], "entity_type": p["type"]},
                )
                done += 1
                if i % 20 == 0 or i == len(plan):
                    print(f"  已合并 {i}/{len(plan)} 组")
            except Exception as e:
                failed += 1
                print(f"  ✗ {p['target']['name']}: {e!r}")
        print(f"\n完成: {done} 组成功, {failed} 组失败")
        labels = await rag.chunk_entity_relation_graph.get_all_labels()
        print(f"合并后实体数: {len(labels)}")
    finally:
        await rag.finalize_storages()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="合并近重复实体")
    ap.add_argument("--apply", action="store_true", help="真正执行合并（默认只预览）")
    ap.add_argument("--dry-run", action="store_true", help="预览（默认行为）")
    ap.add_argument("--min-degree", type=int, default=1, help="组内最大度数低于此值则跳过")
    ap.add_argument("--show", type=int, default=25, help="预览显示的组数")
    ap.add_argument("--no-singular", action="store_true", help="不做单复归一")
    ap.add_argument("--allow-type-mismatch", action="store_true", help="允许跨实体类型合并")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    args = ap.parse_args()
    cfg = K.KBConfig.from_env(args.env)
    if not os.path.isdir(cfg.work_dir):
        print(f"知识库尚未构建: {cfg.work_dir}")
        return 4
    return asyncio.run(run(cfg, args))


if __name__ == "__main__":
    sys.exit(main())
