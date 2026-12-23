# -*- coding: utf-8 -*-
"""main_stats.py —— 主实验（40 题 × 6 条件）的配对统计与置信区间。

    python scripts/main_stats.py
产出 bench/report_stats.md
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ablation_judge import bootstrap_ci, perm_p, cliffs_delta
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BENCH = os.path.join(ROOT, "bench")
CONDS = ["C1_closed", "C2_rag", "C3_rag_kg", "C4_rag_kg_toulmin", "C5_rag_toulmin", "C6_oracle"]
NAMES = {"C1_closed": "C1 闭卷", "C2_rag": "C2 RAG", "C3_rag_kg": "C3 RAG+图谱",
         "C4_rag_kg_toulmin": "C4 RAG+图谱+图尔敏", "C5_rag_toulmin": "C5 RAG+图尔敏",
         "C6_oracle": "C6 Oracle"}


def main():
    rows = [json.loads(l) for l in open(os.path.join(BENCH, "judge", "judged.jsonl"),
                                        encoding="utf-8")]
    by = {}
    for r in rows:
        if not r.get("correctness"):
            continue
        by.setdefault(r["qid"], {})[r["cond"]] = r["correctness"] + r["evidence"] + r["coverage"]

    lines = ["# 主实验统计（40 题，配对单位 = 题目）", "",
             "| 条件 | n | 合计均值 | 95% CI | 判错率 |", "|---|---|---|---|---|"]
    means = {}
    for c in CONDS:
        vals = np.array([by[q][c] for q in by if c in by[q]])
        means[c] = vals.mean()
        lo, hi = bootstrap_ci(vals)
        flags = [1 if r.get("wrong_fact") else 0 for r in rows
                 if r["cond"] == c and r.get("correctness")]
        wr = float(np.mean(flags)) if flags else 0.0
        lines.append(f"| {NAMES[c]} | {len(vals)} | {vals.mean():.2f} | "
                     f"[{lo:.2f}, {hi:.2f}] | {wr*100:.0f}% |")

    lines += ["", "## 关键配对比较", "",
              "| 比较 | Δ | 95% CI | 置换 p | Cliff's δ | 胜/平/负 |", "|---|---|---|---|---|---|"]
    pairs = [("C4_rag_kg_toulmin", "C3_rag_kg"), ("C3_rag_kg", "C2_rag"),
             ("C4_rag_kg_toulmin", "C5_rag_toulmin"), ("C4_rag_kg_toulmin", "C1_closed"),
             ("C6_oracle", "C4_rag_kg_toulmin")]
    for a, b in pairs:
        ks = [q for q in by if a in by[q] and b in by[q]]
        d = np.array([by[q][a] - by[q][b] for q in ks])
        lo, hi = bootstrap_ci(d)
        p = perm_p(d)
        delta = cliffs_delta([by[q][a] for q in ks], [by[q][b] for q in ks])
        w = sum(1 for x in d if x > 0); f = sum(1 for x in d if x == 0); l = sum(1 for x in d if x < 0)
        lines.append(f"| {NAMES[a]} − {NAMES[b]} | {d.mean():+.2f} | [{lo:+.2f}, {hi:+.2f}] | "
                     f"{'<0.001' if p < 0.001 else f'{p:.3f}'} | {delta:+.2f} | {w}/{f}/{l} |")

    # 题目间方差
    allv = np.array([by[q][c] for q in by for c in CONDS if c in by[q]])
    lines += ["", f"题目间标准差（所有条件合并）= {allv.std(ddof=1):.2f}；"
                  f"条件均值的极差 = {max(means.values()) - min(means.values()):.2f}。"]
    open(os.path.join(BENCH, "report_stats.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
