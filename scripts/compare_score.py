# -*- coding: utf-8 -*-
"""compare_score.py —— 对比评测的客观指标计算（不调生成模型，只用 bge-m3 算相似度）。

    python scripts/compare_score.py

指标（每题 × 每条件）
    kp_cov     金标准要点覆盖：答案句子与 key_points 的最大余弦，按点平均
    claim_cov  金标准 claim 覆盖：答案句子与 gold claim 原文的最大余弦，按条平均
    grounded   有据率：答案句子与「该条件看到的材料」最大余弦 ≥0.60 的比例
    both_sides S2 专用：对争议双方 claim 的覆盖最小值（是否两面都说）
    chars      答案长度（控制变量）
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

BENCH = os.path.join(K.KB_ROOT, "bench")
RUNS = os.path.join(BENCH, "runs")
TOUL = os.path.join(K.KB_ROOT, "toulmin")
CACHE = os.path.join(RUNS, "vec_cache.npz")

COND_ORDER = ["C1_closed", "C2_rag", "C3_rag_kg", "C4_rag_kg_toulmin",
              "C5_rag_toulmin", "C6_oracle"]


def split_sents(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？；\n])", text or "")
    out = []
    for p in parts:
        p = p.strip()
        if len(p) >= 12:
            out.append(p)
    return out or ([text.strip()] if text.strip() else [])


def split_passages(ctx: str, max_n: int = 30) -> list[str]:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", ctx or "") if len(b.strip()) >= 40]
    return blocks[:max_n]


async def embed_all(texts: list[str], batch: int = 32) -> np.ndarray:
    emb = K.make_embedding_func(K.KBConfig.from_env())
    vecs = []
    for i in range(0, len(texts), batch):
        v = await emb(texts[i:i + batch])
        vecs.append(np.asarray(v, dtype=np.float32))
    return np.vstack(vecs) if vecs else np.zeros((0, 1024), dtype=np.float32)


def cos_mat(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    if A.size == 0 or B.size == 0:
        return np.zeros((len(A), len(B)), dtype=np.float32)
    An = A / (np.linalg.norm(A, axis=1, keepdims=True) + 1e-9)
    Bn = B / (np.linalg.norm(B, axis=1, keepdims=True) + 1e-9)
    return An @ Bn.T


async def main():
    answers = json.load(open(os.path.join(RUNS, "answers.json"), encoding="utf-8"))
    bench = {q["id"]: q for q in json.load(open(os.path.join(BENCH, "questions.json"),
                                                encoding="utf-8"))["questions"]}
    claims = {c["claim_id"]: c for c in
              (json.loads(l) for l in open(os.path.join(TOUL, "claims.jsonl"), encoding="utf-8"))}

    # 收集所有待嵌入文本
    texts, index = [], {}

    def add(t: str) -> int:
        if t not in index:
            index[t] = len(texts)
            texts.append(t)
        return index[t]

    items = []
    for r in answers:
        q = bench[r["id"]]
        gold_claims = [claims[cid] for cid in q["gold_claims"] if cid in claims]
        kps = q.get("key_points") or []
        for cond in COND_ORDER:
            c = r["conditions"].get(cond)
            if not c:
                continue
            sents = split_sents(c["answer"])
            ctx_pass = split_passages(c.get("ctx_text") or "")
            items.append({
                "qid": r["id"], "type": r["type"], "cond": cond,
                "sent_idx": [add(s) for s in sents],
                "kp_idx": [add(k) for k in kps],
                "gc_idx": [add(g["claim"]) for g in gold_claims],
                "ctx_idx": [add(p) for p in ctx_pass],
                "chars": len(c["answer"]),
            })

    print(f"待嵌入文本 {len(texts)} 条 ...")
    V = await embed_all(texts)
    np.savez_compressed(CACHE, V=V)
    print(f"向量矩阵 {V.shape}")

    rows = []
    for it in items:
        A = V[it["sent_idx"]]
        kp = V[it["kp_idx"]]
        gc = V[it["gc_idx"]]
        ctx = V[it["ctx_idx"]]
        sk = cos_mat(A, kp) if len(kp) else np.zeros((len(A), 0))
        sg = cos_mat(A, gc) if len(gc) else np.zeros((len(A), 0))
        row = {
            "qid": it["qid"], "type": it["type"], "cond": it["cond"],
            "chars": it["chars"],
            "kp_cov": round(float(sk.max(axis=0).mean()), 3) if sk.size else None,
            "claim_cov": round(float(sg.max(axis=0).mean()), 3) if sg.size else None,
            "both_sides": round(float(sg.max(axis=0).min()), 3) if sg.size >= 2 else None,
        }
        if len(ctx):
            sc = cos_mat(A, ctx)
            row["grounded"] = round(float((sc.max(axis=1) >= 0.60).mean()), 3)
        else:
            # C1 无材料：以金 claim + 金块为参照，衡量"外部知识是否与文献吻合"
            row["grounded"] = None
        rows.append(row)

    # C1 的 grounded 用金 claim 作参照替代
    for it in items:
        if it["cond"] == "C1_closed" and it["gc_idx"]:
            A = V[it["sent_idx"]]
            sg = cos_mat(A, V[it["gc_idx"]])
            for r in rows:
                if r["qid"] == it["qid"] and r["cond"] == "C1_closed":
                    r["grounded"] = round(float((sg.max(axis=1) >= 0.60).mean()), 3)

    # 汇总
    def agg(sel):
        out = {}
        for metric in ("kp_cov", "claim_cov", "grounded", "both_sides"):
            vals = [r[metric] for r in sel if r.get(metric) is not None]
            out[metric] = round(sum(vals) / len(vals), 3) if vals else None
        out["chars"] = round(sum(r["chars"] for r in sel) / len(sel), 0) if sel else 0
        return out

    print("\n=== 总表（40 题 × 6 条件）===")
    print(f"{'条件':<20}{'kp_cov':>8}{'claim_cov':>10}{'grounded':>10}{'both':>8}{'chars':>7}")
    summary = {}
    for cond in COND_ORDER:
        sel = [r for r in rows if r["cond"] == cond]
        if not sel:
            continue
        a = agg(sel)
        summary[cond] = a
        print(f"{cond:<20}{a['kp_cov'] or 0:>8.3f}{a['claim_cov'] or 0:>10.3f}"
              f"{(a['grounded'] or 0):>10.3f}{(a['both_sides'] or 0):>8.3f}{a['chars']:>7.0f}")

    print("\n=== 分题型（kp_cov / claim_cov）===")
    print(f"{'题型':<6}" + "".join(f"{c[:12]:>14}" for c in COND_ORDER))
    for t in ("S1", "S2", "S3", "S4", "S5"):
        line = f"{t:<6}"
        for cond in COND_ORDER:
            sel = [r for r in rows if r["cond"] == cond and r["type"] == t]
            a = agg(sel) if sel else {}
            line += f"{(a.get('kp_cov') or 0):>7.3f}/{(a.get('claim_cov') or 0):<6.3f}"
        print(line)

    json.dump({"summary": summary, "rows": rows},
              open(os.path.join(RUNS, "scores.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\n明细 -> {os.path.join(RUNS, 'scores.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
