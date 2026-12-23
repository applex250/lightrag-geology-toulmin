# -*- coding: utf-8 -*-
"""ablation_eval.py —— 匹配对照实验：隔离"多给文本"与"论证结构"两种解释。

在同一套检索（chunks + graph）与同一段回答提示词下，比较：
    C4      选中 claim（claim + grounds + warrant + 限定）        ← 实验组
    A1 rand 同样数量的随机 claim（内容无关）                        ← 控制"任何-claim 文本"
    A2 mism 选中 claim 的 claim 句保留，但 ground/warrant 换成别的 claim 的 ← 控制"claim 与证据的绑定"
    A3 gnd  只给 grounds，不给 claim 句                              ← 控制"论证结构"
    A4 clm  只给 claim 句，不给 grounds/warrant                      ← 控制"论证结构"
    A5 kw   只给关键词列表（从选中 claim 的实体名提取）               ← 控制"关键词等价"

用法:
    python scripts/ablation_eval.py --limit 2      # 试跑
    python scripts/ablation_eval.py --jobs 3       # 全量 40 题
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K
import compare_eval as CE

BENCH = CE.BENCH
OUT = os.path.join(BENCH, "runs")
TOUL = CE.TOUL
VARIANTS = ["C4", "A1_rand", "A2_mismatch", "A3_grounds", "A4_claims", "A5_keywords"]


def render(claims, mode) -> str:
    """按对照条件渲染候选对比。mode: c4 / rand / mismatch / grounds / claims / keywords"""
    if mode == "keywords":
        words = []
        for c in claims:
            for e in c.get("entities") or []:
                n = e.get("graph") or e.get("name")
                if n and n not in words:
                    words.append(n)
        return "=== 关键词 ===\n" + "、".join(words[:40])
    parts = []
    for c in claims:
        if mode == "c4":
            parts.append(CE.render_claim(c))
        elif mode == "rand":
            parts.append(CE.render_claim(c))
        elif mode == "mismatch":
            gs = "；".join(g["text"][:120] for g in (c.get("_wrong_grounds") or [])[:2]) or "（无论据）"
            parts.append(f"[{c['claim_id']}] {c['claim']}\n  论据: {gs}\n  "
                         f"出处: {c.get('authors','')} ({c.get('year')}) {c['doc_title'][:70]}")
        elif mode == "grounds":
            gs = "；".join(g["text"][:140] for g in c["grounds"][:2]) or "（无论据）"
            parts.append(f"[{c['claim_id']}] {gs}")
        elif mode == "claims":
            parts.append(f"[{c['claim_id']}] {c['claim']}")
    return "=== 候选主张 ===\n" + "\n\n".join(parts)


async def run_question(cl, cfg, rag, item, vecs, claims, idx, rng):
    q = item["question"]
    base = await CE.cond_contexts(rag, q, vecs, claims, cfg)
    # 选择步骤与 C4 完全一致，只做一次，所有对照共用
    cand_txt = "\n".join(f"{c['claim_id']}: {c['claim']}" for c in base["top_claims"])
    sel_raw = await CE.chat(cl, cfg, CE.SELECT_SYS,
                            f"问题：{q}\n\n候选主张：\n{cand_txt}", max_tokens=400)
    sel_ids = set(re.findall(r'"([A-Za-z0-9\-]+-c\d{4})"', sel_raw or "") or [])
    sel = [c for c in base["top_claims"] if c["claim_id"] in sel_ids] or base["top_claims"][:4]

    n = len(sel)
    # A1：随机 claim（排除已选）
    pool = [c for c in claims if c["claim_id"] not in {x["claim_id"] for x in sel}]
    rand_claims = rng.sample(pool, min(n, len(pool)))
    # A2：claim 句保留，grounds 换成其他 claim 的
    mism = []
    for c in sel:
        donor = rng.choice([x for x in pool if x["grounds"]]) if any(x["grounds"] for x in pool) else c
        cc = dict(c)
        cc["_wrong_grounds"] = donor["grounds"]
        mism.append(cc)

    variants = {
        "C4": render(sel, "c4"),
        "A1_rand": render(rand_claims, "rand"),
        "A2_mismatch": render(mism, "mismatch"),
        "A3_grounds": render(sel, "grounds"),
        "A4_claims": render(sel, "claims"),
        "A5_keywords": render(sel, "keywords"),
    }

    out = {"id": item["id"], "type": item["type"], "question": q,
           "selected_claims": [c["claim_id"] for c in sel], "conditions": {}}
    for name, cond_text in variants.items():
        ctx = CE.render_ctx(base["mix_chunks"], base["ents"], base["rels"], []) 
        ctx = ctx.replace("=== 原文片段 ===", "")  # 保持格式一致，仅拼接
        full = ctx + "\n\n" + cond_text
        t0 = time.time()
        ans = await CE.chat(cl, cfg, CE.ANSWER_SYS, f"回答材料如下：\n{full}\n\n---问题---\n{q}")
        out["conditions"][name] = {"answer": ans, "ctx_chars": len(full),
                                   "secs": round(time.time() - t0, 1)}
        print(f"    {name}: {len(ans)} 字, ctx {len(full)}", flush=True)
    return out


async def main_async(args):
    cfg = K.KBConfig.from_env()
    qs = json.load(open(os.path.join(BENCH, "questions.json"), encoding="utf-8"))["questions"]
    if args.limit:
        qs = qs[: args.limit]
    claims = CE.load_claims()
    import numpy as np
    vecs = np.load(os.path.join(TOUL, "claim_vectors.npy"))

    rag = await K.init_rag(cfg, with_llm=True)
    cl = CE.client_of(cfg)
    sem = asyncio.Semaphore(max(1, args.jobs))
    lock = asyncio.Lock()
    results = []
    rng = random.Random(20261206)

    async def one(i, item):
        async with sem:
            print(f"[{i}/{len(qs)}] {item['id']}", flush=True)
            try:
                out = await run_question(cl, cfg, rag, item, vecs, claims, i, rng)
            except Exception as e:
                print("  ! 失败:", e)
                return
            out["gold_docs"] = item["gold_docs"]
            out["gold_claims"] = item["gold_claims"]
            out["key_points"] = item.get("key_points", [])
            async with lock:
                results.append(out)
                results.sort(key=lambda x: x["id"])
                json.dump(results, open(os.path.join(OUT, "ablation_answers.json"),
                                        "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    try:
        await asyncio.gather(*(one(i, it) for i, it in enumerate(qs, 1)))
    finally:
        await rag.finalize_storages()
    print(f"完成 {len(results)} 题 -> {os.path.join(OUT, 'ablation_answers.json')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    return asyncio.run(main_async(a))


if __name__ == "__main__":
    sys.exit(main())
