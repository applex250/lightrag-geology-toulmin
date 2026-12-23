# -*- coding: utf-8 -*-
"""sample_extraction_audit.py —— 上游抽取质量抽检（100 条 claim+ground）。

    python scripts/sample_extraction_audit.py                 # 抽样 + LLM 预筛
    python scripts/sample_extraction_audit.py --no-llm        # 只抽样，不做预筛

产出
    bench/audit/extraction_sample.csv   人工复核表（verdict 列留空）
    bench/audit/extraction_llm.csv      LLM 预筛结果
    bench/audit/summary.json            预筛统计
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge_answers as J
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BENCH = J.BENCH
OUT = os.path.join(BENCH, "audit")
TOUL = os.path.join(ROOT, "toulmin")

SYSTEM = """你是沉积学论文的审稿人。给定一条从论文中抽取的"主张"，以及抽取到的"论据"（原文摘录），
判断：这些论据是否真的支持该主张？

三档：
- "support"：论据直接支持主张（是同一段论述里的观察/数据/引用）。
- "partial"：论据相关但不足以支撑，或只支撑主张的一部分。
- "no"：论据与该主张无关，或论据只是复述主张。

另给一个 error_type（可选）：
- "restate"（论据只是复述主张）
- "irrelevant"（论据跑题）
- "overreach"（主张超出论据能推出的范围）
- "misquote"（论据与原文不符）
- ""（无问题）

只输出 JSON：
{"support": "support|partial|no", "error_type": "...", "reason": "<=25 字"}"""


def load_claims():
    return [json.loads(l) for l in open(os.path.join(TOUL, "claims.jsonl"), encoding="utf-8")]


def build_prompt(c):
    gs = "\n".join(f"- {g['text']}" for g in (c.get("grounds") or [])[:3]) or "（无论据）"
    w = (c.get("warrant") or {}).get("text", "")
    return (f"主张：{c['claim']}\n\n论据：\n{gs}\n\n推理依据（模型补写）：{w[:200]}\n\n"
            f"出处：{c.get('authors','')} ({c.get('year')}) {c['doc_title'][:80]}")


def parse(txt):
    import re
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (txt or "").strip())
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        t = m.group(0)
    try:
        o = json.loads(t)
        return o if isinstance(o, dict) else None
    except Exception:
        return None


async def main_async(args):
    os.makedirs(OUT, exist_ok=True)
    claims = load_claims()
    rng = random.Random(20261206)
    sample = rng.sample(claims, min(100, len(claims)))

    rows = []
    for c in sample:
        rows.append({
            "claim_id": c["claim_id"], "doc": c["doc_title"][:80],
            "claim": c["claim"][:400],
            "grounds": " || ".join(g["text"][:200] for g in (c.get("grounds") or [])[:3]),
            "n_grounds": len(c.get("grounds") or []),
            "error_type": "", "verdict": "", "note": "",
        })

    with open(os.path.join(OUT, "extraction_sample.csv"), "w", encoding="utf-8-sig",
              newline="") as f:
        w = csv.DictWriter(f, fieldnames=["claim_id", "doc", "claim", "grounds", "n_grounds",
                                          "verdict", "error_type", "note"])
        w.writeheader()
        w.writerows(rows)
    print(f"抽样 {len(rows)} 条 -> {os.path.join(OUT, 'extraction_sample.csv')}")

    if args.no_llm:
        return 0

    cl = J.client()
    sem = asyncio.Semaphore(args.concurrency)
    out = []

    async def one(c):
        async with sem:
            for _ in range(3):
                try:
                    r = await cl.chat.completions.create(
                        model="deepseek-v4.1-flash",
                        messages=[{"role": "system", "content": SYSTEM},
                                  {"role": "user", "content": build_prompt(c)}],
                        temperature=0, max_tokens=600)
                    o = parse(r.choices[0].message.content or "")
                    if o and o.get("support"):
                        out.append({"claim_id": c["claim_id"], **o})
                        return
                except Exception:
                    await asyncio.sleep(1.5)
        out.append({"claim_id": c["claim_id"], "support": "ERROR", "error_type": "", "reason": ""})

    await asyncio.gather(*(one(c) for c in sample))

    with open(os.path.join(OUT, "extraction_llm.csv"), "w", encoding="utf-8-sig",
              newline="") as f:
        w = csv.DictWriter(f, fieldnames=["claim_id", "support", "error_type", "reason"])
        w.writeheader()
        w.writerows(out)

    from collections import Counter
    dist = Counter(r["support"] for r in out)
    err = Counter(r.get("error_type") or "" for r in out)
    summary = {"n": len(out), "support": dict(dist), "error_type": dict(err)}
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    ok = dist.get("support", 0) + dist.get("partial", 0)
    print(f"预筛：support={dist.get('support',0)} partial={dist.get('partial',0)} "
          f"no={dist.get('no',0)}  （可接受率 {(ok)/max(1,len(out)):.0%}）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--no-llm", action="store_true")
    a = ap.parse_args()
    return asyncio.run(main_async(a))


if __name__ == "__main__":
    sys.exit(main())
