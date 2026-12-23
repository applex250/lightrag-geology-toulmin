# -*- coding: utf-8 -*-
"""score_experts.py —— 汇总专家评分：描述统计、专家间一致性、专家 vs LLM 判官。

    python scripts/score_experts.py                # 读 bench/expert/ 下填好的表
    python scripts/score_experts.py --selftest     # 用合成的假数据自检流程

专家可有多份文件，命名 task3_blind_scoring*.csv（第二份起随意后缀），
只要有 expert_id 列或文件名里带 expert2 即可区分。
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import random
import statistics as st
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BENCH = os.path.join(ROOT, "bench")
EXP = os.path.join(BENCH, "expert")
DIMS = ["correctness_1to5", "evidence_1to5", "coverage_1to5"]


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def to_num(x):
    try:
        v = float(str(x).strip())
        return v if 1 <= v <= 5 else None
    except Exception:
        return None


def load_experts():
    files = sorted(glob.glob(os.path.join(EXP, "task3_blind_scoring*.csv")))
    key = {(r["qid"], r["answer_label"]): r["condition"]
           for r in read_csv(os.path.join(EXP, "blind_key.csv"))}
    out = {}
    for i, path in enumerate(files):
        rows = read_csv(path)
        if not rows:
            continue
        # 跳过全空（未填）
        filled = [r for r in rows if any(to_num(r.get(d)) for d in DIMS)]
        if not filled:
            continue
        name = next((r.get("expert_id") for r in filled if r.get("expert_id")), "") or f"E{i+1}"
        recs = {}
        for r in filled:
            k = (r["qid"], r["answer_label"])
            if k not in key:
                continue
            cond = key[k]
            vals = {d: to_num(r.get(d)) for d in DIMS}
            recs[(r["qid"], cond)] = {
                "vals": vals,
                "wrong": str(r.get("wrong_fact_Y/N", "")).strip().upper().startswith("Y"),
                "total": sum(v for v in vals.values() if v),
            }
        if recs:
            out[name] = recs
    return out


def icc21(pairs):
    """ICC(2,1) 绝对一致性；pairs = [(a,b), ...] 完整配对。"""
    pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
    n = len(pairs)
    if n < 3:
        return None
    k = 2
    grand = sum(a + b for a, b in pairs) / (n * k)
    msr = k * sum(((a + b) / 2 - grand) ** 2 for a, b in pairs) / (n - 1)
    mean_a = sum(a for a, _ in pairs) / n
    mean_b = sum(b for _, b in pairs) / n
    msc = n * ((mean_a - grand) ** 2 + (mean_b - grand) ** 2) / (k - 1)
    sse = sum((a - (a + b) / 2) ** 2 + (b - (a + b) / 2) ** 2 for a, b in pairs)
    mse = sse / ((n - 1) * (k - 1)) if n > 1 else 0
    denom = msr + (k - 1) * mse + k * (msc - mse) / n
    return (msr - mse) / denom if denom else None


def pearson(xs, ys):
    if len(xs) < 3:
        return None
    try:
        return st.correlation(xs, ys)
    except Exception:
        return None


def judge_scores():
    path = os.path.join(BENCH, "judge", "judged.jsonl")
    out = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                r = json.loads(line)
                out[(r["qid"], r["cond"])] = r
            except Exception:
                pass
    return out


def analyse():
    experts = load_experts()
    if not experts:
        print("还没有填好的 task3 表。把专家填完的 csv 放到 bench/expert/ 下再运行。")
        return 1
    names = list(experts)
    print(f"专家: {names}")

    # 每题每维度的专家均值（按条件）
    from collections import defaultdict
    cond_vals = defaultdict(lambda: defaultdict(list))
    cond_wrong = defaultdict(list)
    for name, recs in experts.items():
        for (qid, cond), r in recs.items():
            for d in DIMS:
                if r["vals"][d]:
                    cond_vals[cond][d].append(r["vals"][d])
            cond_wrong[cond].append(1 if r["wrong"] else 0)

    print(f"\n{'条件':<22}{'n':>4}{'正确':>7}{'证据':>7}{'覆盖':>7}{'合计':>8}{'判错率':>8}")
    rows = []
    for cond in ["C1_closed", "C2_rag", "C3_rag_kg", "C4_rag_kg_toulmin",
                 "C5_rag_toulmin", "C6_oracle"]:
        cv = cond_vals.get(cond)
        if not cv:
            continue
        n = len(cv["correctness_1to5"])
        means = {d: st.mean(cv[d]) if cv[d] else None for d in DIMS}
        total = sum(v for v in means.values() if v) if all(means.values()) else None
        wr = st.mean(cond_wrong[cond]) * 100 if cond_wrong[cond] else None
        rows.append((cond, n, means, total, wr))
        print(f"{cond:<22}{n:>4}{means['correctness_1to5']:>7.2f}"
              f"{means['evidence_1to5']:>7.2f}{means['coverage_1to5']:>7.2f}"
              f"{total:>8.2f}{wr:>7.0f}%")

    # 专家间一致性
    print("\n专家间一致性：")
    pair_stats = []
    if len(names) >= 2:
        a, b = experts[names[0]], experts[names[1]]
        common = sorted(set(a) & set(b))
        for d in DIMS:
            xs = [a[k]["vals"][d] for k in common if a[k]["vals"][d] and b[k]["vals"][d]]
            ys = [b[k]["vals"][d] for k in common if a[k]["vals"][d] and b[k]["vals"][d]]
            if len(xs) < 3:
                continue
            mae = st.mean(abs(x - y) for x, y in zip(xs, ys))
            exact = sum(1 for x, y in zip(xs, ys) if x == y) / len(xs)
            r = pearson(xs, ys)
            ic = icc21(list(zip(xs, ys)))
            pair_stats.append((d, len(xs), mae, exact, r, ic))
            print(f"  {d:<20} n={len(xs):<3} MAE={mae:.2f} 完全相同={exact:.0%} "
                  f"r={r if r is None else round(r,2)} ICC={ic if ic is None else round(ic,2)}")
        # 合计分
        xs = [a[k]["total"] for k in common]
        ys = [b[k]["total"] for k in common]
        mae = st.mean(abs(x - y) for x, y in zip(xs, ys))
        print(f"  {'total':<20} n={len(xs):<3} MAE={mae:.2f} r={round(pearson(xs,ys),2)} "
              f"ICC={round(icc21(list(zip(xs,ys))) or 0, 2)}")
    else:
        print("  只有一位专家，跳过专家间一致性。")

    # 专家 vs 判官
    j = judge_scores()
    print("\n专家 vs LLM 判官：")
    for name, recs in experts.items():
        pairs = [(recs[k]["total"], j[k]["correctness"] + j[k]["evidence"] + j[k]["coverage"])
                 for k in recs if k in j and j[k].get("correctness")]
        if len(pairs) < 3:
            continue
        mae = st.mean(abs(x - y) for x, y in pairs)
        r = pearson([p[0] for p in pairs], [p[1] for p in pairs])
        print(f"  {name}: n={len(pairs)} 合计分 MAE={mae:.2f} r={r if r is None else round(r,2)} "
              f"ICC={round(icc21(pairs) or 0,2)}")
        wr = [(1 if recs[k]["wrong"] else 0, 1 if j[k].get("wrong_fact") else 0)
              for k in recs if k in j]
        if wr:
            agree = sum(1 for x, y in wr if x == y) / len(wr)
            print(f"    事实错误判定一致率: {agree:.0%}（n={len(wr)}）")

    return 0


def selftest():
    """生成一份合成的专家评分，验证统计流程可跑通。"""
    random.seed(7)
    rows = read_csv(os.path.join(EXP, "task3_blind_scoring.csv"))
    for k, (lo, hi) in enumerate([(2, 3), (3, 5)]):
        for r in rows:
            base = random.randint(lo, hi)
            r["expert_id"] = f"E{k+1}"
            for d in DIMS:
                r[d] = str(max(1, min(5, base + random.choice([-1, 0, 0, 1]))))
            r["wrong_fact_Y/N"] = "Y" if base <= 2 else "N"
        out = os.path.join(EXP, f"task3_blind_scoring_selftest{k+1}.csv")
        with open(out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print("已生成合成数据，开始分析：\n")
    return analyse()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    return selftest() if a.selftest else analyse()


if __name__ == "__main__":
    raise SystemExit(main())
