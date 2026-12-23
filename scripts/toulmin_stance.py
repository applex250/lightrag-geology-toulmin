# -*- coding: utf-8 -*-
"""toulmin_stance.py —— 判定跨文献 claim 对的立场关系：支持 / 矛盾 / 细化 / 无关。

    python scripts/toulmin_stance.py --dry-run
    python scripts/toulmin_stance.py --limit 50
    python scripts/toulmin_stance.py                 # 全量（断点续跑）
    python scripts/toulmin_stance.py --aggregate-only # 只汇总，不调模型

产出
    toulmin\stance_raw.jsonl   每对一个结果（断点续跑依据）
    toulmin\stance.csv         对级明细，按关系与置信度排序
    toulmin\claims.jsonl       回填 stance_links
    toulmin\stance_report.md   统计 + 矛盾/支持样例
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

OUT = os.path.join(K.KB_ROOT, "toulmin")
RAW = os.path.join(OUT, "stance_raw.jsonl")

SYSTEM = """You compare two CLAIMS taken from different sedimentology / stratigraphy papers
and decide how claim B relates to claim A.

Key distinction: same TOPIC is not the same as same ASSERTION. Two claims may both be about
"turbidites" yet concern different objects, regions, ages or scales — that is "different".

Choose exactly one relation:
- "support": B provides evidence for A's assertion, or independently reaches the same conclusion.
- "contradict": B asserts something INCOMPATIBLE with A — opposite interpretation, conflicting
  age/value/trend, or a mechanism that excludes A's.
- "refine": B addresses the same phenomenon and narrows, qualifies or extends A, without conflict.
- "different": similar wording but different objects / regions / ages / scales; the claims are
  not about the same thing and cannot support or contradict each other.
- "unclear": not enough information.

Output JSON only:
{"relation": "support|contradict|refine|different|unclear",
 "direction": "A_to_B|B_to_A|mutual",
 "reason": "<=25 words, concrete: what makes them agree/conflict",
 "confidence": 0.0-1.0}"""


def claim_block(c: dict) -> str:
    g = ""
    if c.get("grounds"):
        g = "\n  key evidence: " + (c["grounds"][0].get("text") or "")[:180]
    return (f"{c['claim']}\n  source: {c.get('authors','?')} ({c.get('year','?')}) — "
            f"{c['doc_title'][:90]}{g}")


def pair_key(a: str, b: str) -> str:
    x, y = sorted((a, b))
    return f"{x}|{y}"


def clean(text: str) -> dict:
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    try:
        return json.loads(t)
    except Exception:
        try:
            from json_repair import repair_json
            o = repair_json(t, return_objects=True)
            return o if isinstance(o, dict) else {}
        except Exception:
            return {}


async def run(args):
    cfg = K.KBConfig.from_env(args.env)
    claims = [json.loads(l) for l in open(os.path.join(OUT, "claims.jsonl"), encoding="utf-8")]
    by_id = {c["claim_id"]: c for c in claims}

    pairs = set()
    for c in claims:
        for r in c.get("related_claims") or []:
            a, b = c["claim_id"], r.get("claim_id")
            if a and b and a != b:
                pairs.add(tuple(sorted((a, b))))
    pairs = sorted(pairs)
    print(f"待判定 claim 对: {len(pairs)}")

    if args.dry_run:
        for a, b in pairs[:5]:
            print(f"  {a} ~ {b}")
        return 0

    if not args.aggregate_only:
        done = set()
        if os.path.exists(RAW):
            for line in open(RAW, encoding="utf-8"):
                try:
                    done.add(json.loads(line)["key"])
                except Exception:
                    pass
        todo = [(a, b) for a, b in pairs if pair_key(a, b) not in done]
        if args.limit:
            todo = todo[: args.limit]
        print(f"已完成 {len(done)}，本次处理 {len(todo)}")

        if todo:
            from openai import AsyncOpenAI
            client = AsyncOpenAI(base_url=cfg.llm_base_url, api_key=cfg.llm_api_key or "EMPTY",
                                 timeout=cfg.llm_timeout)
            sem = asyncio.Semaphore(args.concurrency)
            extra = {"chat_template_kwargs": {"enable_thinking": False}} if cfg.disable_thinking else None
            t0 = time.time()
            n_done = 0

            async def one(a, b):
                nonlocal n_done
                ca, cb = by_id[a], by_id[b]
                prompt = (f"---CLAIM A---\n{claim_block(ca)}\n\n"
                          f"---CLAIM B---\n{claim_block(cb)}\n\nReturn the JSON now.")
                rel = {"relation": "unclear", "direction": "mutual", "reason": "", "confidence": 0.0}
                async with sem:
                    for attempt in range(2):
                        try:
                            r = await client.chat.completions.create(
                                model=cfg.llm_model,
                                messages=[{"role": "system", "content": SYSTEM},
                                          {"role": "user", "content": prompt}],
                                temperature=0.1, max_tokens=300, extra_body=extra)
                            obj = clean(r.choices[0].message.content or "")
                            if obj.get("relation"):
                                rel = obj
                                break
                        except Exception:
                            await asyncio.sleep(1.5 * (attempt + 1))
                n_done += 1
                if n_done % 100 == 0:
                    print(f"  {n_done}/{len(todo)}  {(time.time()-t0)/60:.1f} min", flush=True)
                with open(RAW, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"key": pair_key(a, b), "a": a, "b": b, **rel},
                                       ensure_ascii=False) + "\n")

            await asyncio.gather(*(one(a, b) for a, b in todo))
            print(f"判定完成，用时 {(time.time()-t0)/60:.1f} 分钟")

    aggregate(claims, by_id)


def aggregate(claims, by_id):
    rels = {}
    if os.path.exists(RAW):
        for line in open(RAW, encoding="utf-8"):
            try:
                r = json.loads(line)
                rels[r["key"]] = r
            except Exception:
                pass
    print(f"读到判定结果: {len(rels)} 对")

    links = defaultdict(list)
    for key, r in rels.items():
        a, b = r["a"], r["b"]
        rel = r.get("relation") or "unclear"
        conf = float(r.get("confidence") or 0)
        reason = (r.get("reason") or "")[:220]
        links[a].append({"claim_id": b, "relation": rel, "confidence": conf,
                         "reason": reason, "direction": r.get("direction", "mutual")})
        links[b].append({"claim_id": a, "relation": rel, "confidence": conf,
                         "reason": reason, "direction": r.get("direction", "mutual")})

    for c in claims:
        c["stance_links"] = links.get(c["claim_id"], [])
    with open(os.path.join(OUT, "claims.jsonl"), "w", encoding="utf-8") as f:
        for c in claims:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    # 对级 CSV
    import csv as _csv
    rows = sorted(rels.values(), key=lambda r: (r.get("relation") != "contradict",
                                                -float(r.get("confidence") or 0)))
    with open(os.path.join(OUT, "stance.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = _csv.writer(f)
        w.writerow(["relation", "confidence", "claim_a", "claim_b", "title_a", "title_b",
                    "claim_text_a", "claim_text_b", "reason"])
        for r in rows:
            ca, cb = by_id.get(r["a"], {}), by_id.get(r["b"], {})
            w.writerow([r.get("relation"), r.get("confidence"), r["a"], r["b"],
                        ca.get("doc_title", "")[:80], cb.get("doc_title", "")[:80],
                        ca.get("claim", "")[:300], cb.get("claim", "")[:300], r.get("reason")])

    dist = Counter(r.get("relation") for r in rels.values())
    print("关系分布:", dict(dist))
    n_contra = dist.get("contradict", 0)

    # 人工抽检清单：只挑矛盾对与支持对，留空 verdict 列
    review = os.path.join(OUT, "stance_review.csv")
    with open(review, "w", encoding="utf-8-sig", newline="") as f:
        w = _csv.writer(f)
        w.writerow(["relation", "confidence", "claim_a", "claim_b", "authors_a", "year_a",
                    "authors_b", "year_b", "title_a", "title_b", "claim_text_a", "claim_text_b",
                    "evidence_a", "evidence_b", "reason", "human_verdict", "note"])
        for r in rows:
            if r.get("relation") not in ("contradict", "support"):
                continue
            ca, cb = by_id.get(r["a"], {}), by_id.get(r["b"], {})
            w.writerow([r.get("relation"), r.get("confidence"), r["a"], r["b"],
                        ca.get("authors", ""), ca.get("year", ""),
                        cb.get("authors", ""), cb.get("year", ""),
                        ca.get("doc_title", "")[:100], cb.get("doc_title", "")[:100],
                        ca.get("claim", "")[:400], cb.get("claim", "")[:400],
                        (ca.get("grounds") or [{}])[0].get("text", "")[:250],
                        (cb.get("grounds") or [{}])[0].get("text", "")[:250],
                        r.get("reason", ""), "", ""])
    json.dump({"pairs": len(rels), "relation": dict(dist),
               "generated_at": time.strftime("%Y-%m-%d %H:%M:%S")},
              open(os.path.join(OUT, "stance_stats.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    lines = [f"# 跨文献立场判定（{len(rels)} 对）", "",
             "| 关系 | 对数 |", "|---|---|"]
    for k, v in dist.most_common():
        lines.append(f"| {k} | {v} |")
    lines += ["", "## 矛盾对（按置信度排序）", ""]
    contra = [r for r in rels.values() if r.get("relation") == "contradict"]
    contra.sort(key=lambda r: -float(r.get("confidence") or 0))
    for r in contra[:15]:
        ca, cb = by_id.get(r["a"], {}), by_id.get(r["b"], {})
        lines.append(f"- **[{r.get('confidence')}]** A: {ca.get('claim','')[:150]}")
        lines.append(f"  B: {cb.get('claim','')[:150]}")
        lines.append(f"  理由: {r.get('reason','')}  ")
        lines.append(f"  来源: {ca.get('authors','')} ({ca.get('year')}) vs "
                     f"{cb.get('authors','')} ({cb.get('year')})")
    lines += ["", "## 支持对（示例）", ""]
    sup = [r for r in rels.values() if r.get("relation") == "support"]
    sup.sort(key=lambda r: -float(r.get("confidence") or 0))
    for r in sup[:8]:
        ca, cb = by_id.get(r["a"], {}), by_id.get(r["b"], {})
        lines.append(f"- [{r.get('confidence')}] {ca.get('claim','')[:120]}  ↔  "
                     f"{cb.get('claim','')[:120]}  理由: {r.get('reason','')}")
    open(os.path.join(OUT, "stance_report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("输出: stance.csv / stance_report.md / claims.jsonl(stance_links)")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--aggregate-only", action="store_true")
    a = ap.parse_args()
    return asyncio.run(run(a))


if __name__ == "__main__":
    sys.exit(main())
