# -*- coding: utf-8 -*-
"""build_bench.py —— 从 claim/立场数据自动生成 40 道对比测试题（5 类 × 8 题）。

    python scripts/build_bench.py --dry-run    # 只打印种子
    python scripts/build_bench.py              # 生成 bench/questions.json

每道题带 gold_docs（文献 id）、gold_claims（claim id）、key_points（评分要点）。
出题由 LLM 完成，但题目素材、金标准、文献范围全部来自本地数据，可复核。
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import importlib.util
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

OUT = os.path.join(K.KB_ROOT, "toulmin")
BENCH = os.path.join(K.KB_ROOT, "bench")

SYSTEM = """你是沉积学文献评测的出题专家。给定若干条来自真实论文的 claim（主张）及其出处，
请写一道**中文**测试题，用来考察一个问答系统能否跨文献、综合多条论据作答。

要求：
- 题目必须落到具体对象上（地层单元/构造/过程/地区），不能是"谈谈沉积相"这种泛题。
- 答题必须依赖至少 2 篇不同文献里的内容，闭卷常识答不完整。
- 不要直接引用 claim 原文，要改写成自然的问题。
- 不要提到"claim""材料"这类字眼，也不要提示答案在几篇文献里。
- 输出 JSON：{"question": "...", "key_points": ["要点1", "要点2", "要点3"], "why_hard": "一句话说明难在哪"}

key_points 是判分用的答案要点（每条一个短句，2-5 条），必须都能从给定 claim 推出。"""


def load_norm():
    spec = importlib.util.spec_from_file_location(
        "dd", os.path.join(os.path.dirname(os.path.abspath(__file__)), "dedup_entities.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.norm


def cluster_by_entity(claims):
    groups = defaultdict(list)
    ent_docs = defaultdict(set)
    for c in claims:
        for e in c["entities"]:
            name = e.get("graph") or e.get("name")
            if name and len(name) >= 4:
                groups[name].append(c)
                ent_docs[name].add(c["doc_id"])
    return groups, ent_docs


def pick_seeds(claims, stance_rows, norm):
    by_id = {c["claim_id"]: c for c in claims}
    seeds = []

    # ---------- S2 争议：取文献对互不相同的 8 组矛盾 ----------
    used_pairs = set()
    n2 = 0
    for r in stance_rows:
        a, b = by_id.get(r["claim_a"]), by_id.get(r["claim_b"])
        if not a or not b:
            continue
        key = tuple(sorted((a["doc_id"], b["doc_id"])))
        if key in used_pairs:
            continue
        used_pairs.add(key)
        seeds.append({"type": "S2", "claims": [a["claim_id"], b["claim_id"]],
                      "docs": [a["doc_id"], b["doc_id"]], "topic": "",
                      "stub": f"{a['claim'][:160]} || {b['claim'][:160]}",
                      "intent": "关于同一现象，文献中存在竞争性解释；问有哪些竞争观点、各自证据是什么。"})
        n2 += 1
        if n2 >= 8:
            break

    # ---------- 实体聚类 ----------
    groups, ent_docs = cluster_by_entity(claims)
    # 归并单复数/大小写
    merged = defaultdict(list)
    for name, cs in groups.items():
        merged[norm(name)].extend(cs)
    cand = []
    for key, cs in merged.items():
        docs = {c["doc_id"] for c in cs}
        if len(docs) >= 3 and len(cs) >= 4:
            rep = Counter()
            for c in cs:
                for e in c["entities"]:
                    nm = e.get("graph") or e.get("name") or ""
                    if norm(nm) == key:
                        rep[nm] += 1
            name = rep.most_common(1)[0][0] if rep else key
            cand.append((name, len(docs), len(cs), cs))
    cand.sort(key=lambda x: -x[2])

    # S1 共识：跨文献最多证据的实体
    for name, nd, nc, cs in cand[:8]:
        picked = cs[:6]
        seeds.append({"type": "S1", "claims": [c["claim_id"] for c in picked],
                      "docs": sorted({c["doc_id"] for c in picked}), "topic": name,
                      "stub": " | ".join(c["claim"][:110] for c in picked[:3]),
                      "intent": f"关于「{name}」，不同文献给出了哪些证据与结论？共识是什么？"})

    # S3 证据强度：同类主张里论据数量差异大的
    s3 = 0
    for name, nd, nc, cs in cand[8:]:
        if len({c["doc_id"] for c in cs}) < 2:
            continue
        with_g = [c for c in cs if len(c["grounds"]) >= 2]
        weak = [c for c in cs if len(c["grounds"]) <= 1]
        if with_g and weak:
            picked = (with_g[:2] + weak[:2])
            seeds.append({"type": "S3", "claims": [c["claim_id"] for c in picked],
                          "docs": sorted({c["doc_id"] for c in picked}), "topic": name,
                          "stub": " | ".join(c["claim"][:110] for c in picked[:3]),
                          "intent": f"关于「{name}」，哪些结论有独立的多类证据支撑、哪些只是推断？"})
            s3 += 1
            if s3 >= 8:
                break

    # S4 边界条件：同一对象在不同文献里的限定/例外（必须跨 ≥2 篇）
    s4 = 0
    by_ent = defaultdict(list)
    for c in claims:
        for e in c["entities"]:
            nm = e.get("graph") or e.get("name")
            if nm and len(nm) >= 5:
                by_ent[norm(nm)].append(c)
    for key, cs in sorted(by_ent.items(), key=lambda kv: -len(kv[1])):
        docs = {c["doc_id"] for c in cs}
        if len(docs) < 2:
            continue
        rich = [c for c in cs if c["rebuttals"] or len(c["qualifiers"]) >= 2]
        other = [c for c in cs if c["doc_id"] not in {x["doc_id"] for x in rich}]
        if not rich or not other:
            continue
        picked = rich[:2] + other[:2]
        seeds.append({"type": "S4", "claims": [c["claim_id"] for c in picked],
                      "docs": sorted({c["doc_id"] for c in picked}), "topic": key,
                      "stub": " | ".join(c["claim"][:110] for c in picked[:3]),
                      "intent": "该结论有哪些限定条件/例外/替代解释？在什么情况下不成立？"})
        s4 += 1
        if s4 >= 8:
            break

    # S5 跨维度：沉积构造 × 沉积环境
    STRUCT = re.compile(r"(antidune|hummocky|cross-strat|backset|cyclic step|climbing|"
                        r"lamination|ripple|megaripple|scour|deformation|bedform)", re.I)
    ENVIRON = re.compile(r"(delta|estuary|tidal flat|fluvial|river|shelf|fan|lake|"
                         r"shoreface|beach|lagoon|basin floor|slope)", re.I)
    dim_a = [x for x in cand if STRUCT.search(x[0])][:8]
    dim_b = [x for x in cand if ENVIRON.search(x[0])][:8]
    s5 = 0
    for i, a in enumerate(dim_a):
        if s5 >= 8:
            break
        b = dim_b[i % len(dim_b)]
        if a[0] == b[0]:
            continue
        picked = (a[3][:2] + b[3][:2])
        seeds.append({"type": "S5", "claims": [c["claim_id"] for c in picked],
                      "docs": sorted({c["doc_id"] for c in picked}),
                      "topic": f"{a[0]} vs {b[0]}",
                      "stub": f"{a[0]} || {b[0]}",
                      "intent": f"从沉积记录看，「{a[0]}」与「{b[0]}」相关的判据分别是什么？如何区分？"})
        s5 += 1
    return seeds


async def draft(client, cfg, seed, by_id, man):
    claims = [by_id[i] for i in seed["claims"]]
    blocks = []
    for c in claims:
        blocks.append(f"- 主张：{c['claim']}\n  文献：{c['authors']} ({c['year']}) {c['doc_title'][:80]}\n"
                      f"  论据：{'；'.join(g['text'][:110] for g in c['grounds'][:2]) or '（无）'}")
    prompt = (f"题型意图：{seed['intent']}\n\n素材：\n" + "\n".join(blocks) +
              "\n\n请按系统提示输出 JSON。")
    extra = {"chat_template_kwargs": {"enable_thinking": False}} if cfg.disable_thinking else None
    for _ in range(3):
        try:
            r = await client.chat.completions.create(
                model=cfg.llm_model,
                messages=[{"role": "system", "content": SYSTEM},
                          {"role": "user", "content": prompt}],
                temperature=0.3, max_tokens=600, extra_body=extra)
            t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (r.choices[0].message.content or "").strip())
            obj = json.loads(t)
            if obj.get("question"):
                return obj
        except Exception:
            await asyncio.sleep(1.5)
    return None


async def main_async(args):
    cfg = K.KBConfig.from_env()
    claims = [json.loads(l) for l in open(os.path.join(OUT, "claims.jsonl"), encoding="utf-8")]
    by_id = {c["claim_id"]: c for c in claims}
    man = {d["doc_id"]: d for d in K.load_manifest(cfg.manifest)["docs"]}
    norm = load_norm()
    stance_rows = [r for r in csv.DictReader(open(os.path.join(OUT, "stance.csv"), encoding="utf-8-sig"))
                   if r["relation"] == "contradict"]
    stance_rows.sort(key=lambda r: -float(r["confidence"] or 0))

    seeds = pick_seeds(claims, stance_rows, norm)
    cnt = Counter(s["type"] for s in seeds)
    print("种子类型分布:", dict(cnt), "总数:", len(seeds))
    for s in seeds:
        print(f"  {s['type']} {s['topic'][:30]:<30} docs={len(s['docs'])} claims={len(s['claims'])}")

    if args.dry_run:
        return 0

    os.makedirs(BENCH, exist_ok=True)
    from openai import AsyncOpenAI
    client = AsyncOpenAI(base_url=cfg.llm_base_url, api_key=cfg.llm_api_key or "EMPTY",
                         timeout=cfg.llm_timeout)
    sem = asyncio.Semaphore(4)
    out = []
    idx = Counter()

    async def one(seed):
        async with sem:
            obj = await draft(client, cfg, seed, by_id, man)
        idx[seed["type"]] += 1
        qid = f"{seed['type']}-{idx[seed['type']]:02d}"
        if not obj:
            print("  ! 出题失败:", seed["type"], seed["stub"][:60])
            return
        out.append({
            "id": qid, "type": seed["type"],
            "question": obj["question"],
            "key_points": obj.get("key_points", [])[:5],
            "why_hard": obj.get("why_hard", ""),
            "gold_docs": seed["docs"],
            "gold_claims": seed["claims"],
            "seed_topic": seed["topic"],
            "seed_stub": seed["stub"][:200],
        })
        print(f"  {qid} {obj['question'][:80]}")

    for s in seeds:
        await one(s)

    out.sort(key=lambda x: x["id"])
    json.dump({"generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
               "count": len(out), "questions": out},
              open(os.path.join(BENCH, "questions.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\n写出 {len(out)} 题 -> {os.path.join(BENCH, 'questions.json')}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    return asyncio.run(main_async(a))


if __name__ == "__main__":
    sys.exit(main())
