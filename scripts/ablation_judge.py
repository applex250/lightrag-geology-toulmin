# -*- coding: utf-8 -*-
"""ablation_judge.py —— 给匹配对照答案打分并做配对统计。

    python scripts/ablation_judge.py                # 判分（断点续跑，约 12 分钟）
    python scripts/ablation_judge.py --stats-only   # 只重算统计

产出
    bench/judge/ablation_judged.jsonl
    bench/runs/ablation_stats.json
    bench/report_ablation.md
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge_answers as J
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BENCH = J.BENCH
RAW = os.path.join(BENCH, "judge", "ablation_judged.jsonl")
VARIANTS = ["C4", "A1_rand", "A2_mismatch", "A3_grounds", "A4_claims", "A5_keywords"]
NAMES = {
    "C4": "C4 完整图尔敏（claim+grounds+warrant）",
    "A1_rand": "A1 随机 claim（等量、内容无关）",
    "A2_mismatch": "A2 claim 对、证据错配",
    "A3_grounds": "A3 只给 grounds",
    "A4_claims": "A4 只给 claim 句",
    "A5_keywords": "A5 只给关键词",
}


def load_all():
    ans = json.load(open(os.path.join(BENCH, "runs", "ablation_answers.json"), encoding="utf-8"))
    claims = {c["claim_id"]: c for c in
              (json.loads(l) for l in open(os.path.join(ROOT, "toulmin", "claims.jsonl"), encoding="utf-8"))}
    man = {d["doc_id"]: d for d in
           json.load(open(os.path.join(ROOT, "manifest.json"), encoding="utf-8"))["docs"]}
    for a in ans:
        a["gold_claim_texts"] = [claims[c] for c in a["gold_claims"] if c in claims][:4]
        a["gold_docs"] = [{"id": d, "authors": man.get(d, {}).get("authors", d),
                           "year": man.get(d, {}).get("year", "")} for d in a["gold_docs"]]
    return ans


async def judge(args):
    ans = load_all()
    done = set()
    if os.path.exists(RAW):
        for line in open(RAW, encoding="utf-8"):
            try:
                d = json.loads(line)
                done.add((d["qid"], d["variant"]))
            except Exception:
                pass
    tasks = [(a["id"], v) for a in ans for v in VARIANTS if v in a["conditions"]]
    todo = [t for t in tasks if t not in done]
    print(f"总 {len(tasks)}，已完成 {len(done)}，本次 {len(todo)}")
    if not todo:
        return stats()

    cl = J.client()
    sem = asyncio.Semaphore(args.concurrency)
    amap = {a["id"]: a for a in ans}
    done_n = 0

    async def one(qid, v):
        nonlocal done_n
        a = amap[qid]
        prompt = J.build_prompt(a, a["conditions"][v]["answer"])
        async with sem:
            res = None
            for attempt, mt in enumerate((2500, 4000)):
                try:
                    r = await cl.chat.completions.create(
                        model="deepseek-v4.1-flash",
                        messages=[{"role": "system", "content": J.SYSTEM},
                                  {"role": "user", "content": prompt}],
                        temperature=0, max_tokens=mt)
                    res = J.parse(r.choices[0].message.content or "")
                    if res:
                        break
                except Exception:
                    await asyncio.sleep(2 * (attempt + 1))
            if res is None:
                res = {"correctness": None, "evidence": None, "coverage": None,
                       "wrong_fact": None, "rationale": "PARSE_FAIL"}
        done_n += 1
        if done_n % 20 == 0:
            print(f"  {done_n}/{len(todo)}", flush=True)
        with open(RAW, "a", encoding="utf-8") as f:
            f.write(json.dumps({"qid": qid, "variant": v, **res}, ensure_ascii=False) + "\n")

    await asyncio.gather(*(one(*t) for t in todo))
    return stats()


# ------------------------------------------------------------------ 统计
def bootstrap_ci(x, B=10000, seed=0):
    rng = np.random.default_rng(seed)
    n = len(x)
    means = np.array([rng.choice(x, n, replace=True).mean() for _ in range(B)])
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def perm_p(x, B=10000, seed=0):
    """符号翻转置换检验（配对），双侧。"""
    rng = np.random.default_rng(seed)
    obs = abs(x.mean())
    cnt = 0
    for _ in range(B):
        s = rng.choice([-1, 1], len(x))
        if abs((x * s).mean()) >= obs:
            cnt += 1
    return (cnt + 1) / (B + 1)


def cliffs_delta(x, y):
    """x 相对 y 的优势；>0 表示 x 更大。"""
    gt = sum(1 for a in x for b in y if a > b)
    lt = sum(1 for a in x for b in y if a < b)
    return (gt - lt) / (len(x) * len(y))


def stats():
    rows = [json.loads(l) for l in open(RAW, encoding="utf-8")]
    rows = [r for r in rows if r.get("correctness")]
    by = defaultdict(dict)
    for r in rows:
        by[r["qid"]][r["variant"]] = r["correctness"] + r["evidence"] + r["coverage"]
    ans = {a["id"]: a for a in load_all()}

    # 条件均值
    lines = ["# 匹配对照实验（isolating argument structure）", ""]
    lines += ["| 条件 | n | 正确性 | 证据 | 覆盖 | 合计 | 判错率 | 上下文均长 |",
              "|---|---|---|---|---|---|---|---|"]
    for v in VARIANTS:
        sel = [r for r in rows if r["variant"] == v]
        if not sel:
            continue
        c = np.mean([r["correctness"] for r in sel])
        e = np.mean([r["evidence"] for r in sel])
        cov = np.mean([r["coverage"] for r in sel])
        tot = np.mean([r["correctness"] + r["evidence"] + r["coverage"] for r in sel])
        wr = np.mean([1 if r["wrong_fact"] else 0 for r in sel])
        cl = np.mean([ans[r["qid"]]["conditions"][v]["ctx_chars"] for r in sel])
        lines.append(f"| {NAMES[v]} | {len(sel)} | {c:.2f} | {e:.2f} | {cov:.2f} | "
                     f"**{tot:.2f}** | {wr*100:.0f}% | {cl:.0f} |")

    # 配对检验：C4 vs 每个对照
    lines += ["", "## 配对检验（C4 减对照，题目为配对单位）", "",
              "| 对照 | Δ合计 | 95% CI | 置换 p | Cliff's δ | C4胜/平/负 |",
              "|---|---|---|---|---|---|"]
    stat_out = {}
    for v in VARIANTS[1:]:
        pairs = [(q, by[q]["C4"] - by[q][v]) for q in by if "C4" in by[q] and v in by[q]]
        if len(pairs) < 5:
            continue
        d = np.array([p[1] for p in pairs])
        lo, hi = bootstrap_ci(d)
        p = perm_p(d)
        wins = sum(1 for x in d if x > 0)
        flat = sum(1 for x in d if x == 0)
        loss = sum(1 for x in d if x < 0)
        delta = cliffs_delta([by[q]["C4"] for q, _ in pairs], [by[q][v] for q, _ in pairs])
        lines.append(f"| {NAMES[v]} | {d.mean():+.2f} | [{lo:+.2f}, {hi:+.2f}] | "
                     f"{'<0.001' if p < 0.001 else f'{p:.3f}'} | {delta:+.2f} | "
                     f"{wins}/{flat}/{loss} |")
        stat_out[v] = {"delta": float(d.mean()), "ci": [lo, hi], "p": float(p),
                       "cliffs_delta": float(delta), "w/t/l": [wins, flat, loss], "n": len(d)}

    # 分题型
    lines += ["", "## 分题型（合计分）", "",
              "| 题型 | " + " | ".join(VARIANTS) + " |", "|---" * (len(VARIANTS) + 1) + "|"]
    for t in ("S1", "S2", "S3", "S4", "S5"):
        cells = []
        for v in VARIANTS:
            sel = [r["correctness"] + r["evidence"] + r["coverage"] for r in rows
                   if r["variant"] == v and ans[r["qid"]]["type"] == t]
            cells.append(f"{np.mean(sel):.2f}" if sel else "-")
        lines.append(f"| {t} | " + " | ".join(cells) + " |")

    json.dump({"table": {v: {"n": sum(1 for r in rows if r["variant"] == v)} for v in VARIANTS},
               "paired": stat_out},
              open(os.path.join(BENCH, "runs", "ablation_stats.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    open(os.path.join(BENCH, "report_ablation.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--stats-only", action="store_true")
    a = ap.parse_args()
    return stats() if a.stats_only else asyncio.run(judge(a))


if __name__ == "__main__":
    sys.exit(main())
