# -*- coding: utf-8 -*-
"""ask_claims.py —— 查询图尔敏 claim 库（结构化筛选 + 语义问答）。

    python scripts/ask_claims.py --stats
    python scripts/ask_claims.py --paper Abels --limit 10
    python scripts/ask_claims.py --entity "Willwood Formation"
    python scripts/ask_claims.py --type causal --modality qualified
    python scripts/ask_claims.py --grep "precession" --limit 5
    python scripts/ask_claims.py --ask "Willwood 组的旋回成因有哪些主张？各自证据是什么？"
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

OUT = os.path.join(K.KB_ROOT, "toulmin")


def load_claims() -> list[dict]:
    path = os.path.join(OUT, "claims.jsonl")
    if not os.path.exists(path):
        print("还没有 claim 库，先跑 scripts/toulmin_build.py")
        sys.exit(2)
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def brief(c: dict, show_grounds=True) -> str:
    head = (f"[{c['claim_id']}] [{c['claim_type']}/{c['modality']}/{c['confidence']}] "
            f"{c['claim'][:260]}")
    meta = f"    《{c['doc_title'][:70]}》"
    if c.get("section"):
        meta += f"  · {c['section'][:40]}"
    lines = [head, meta]
    if show_grounds and c.get("grounds"):
        for g in c["grounds"][:2]:
            lines.append(f"    证据({g.get('evidence_type')}): {g['text'][:150]}")
    w = (c.get("warrant") or {}).get("text")
    if w:
        tag = "原文有据" if c["warrant"].get("source_based") else "模型推断"
        lines.append(f"    推理依据({tag}): {w[:140]}")
        if c["warrant"].get("span"):
            lines.append(f"      原文: {c['warrant']['span'].get('quote','')[:120]}")
    q = c.get("quotable") or {}
    if q:
        lines.append(f"    可引用性: claim={'是' if q.get('claim') else '否'} / "
                     f"grounds={q.get('grounds')} / warrant={'是' if q.get('warrant') else '否'}")
    if c.get("rebuttals"):
        lines.append(f"    反驳/例外: {c['rebuttals'][0].get('text','')[:120]}")
    if c.get("qualifiers"):
        lines.append(f"    限定: {', '.join(c['qualifiers'][:4])}")
    return "\n".join(lines)


def cmd_stats(claims):
    st = json.load(open(os.path.join(OUT, "stats.json"), encoding="utf-8"))
    print(f"claim 总数: {st['claims']}   覆盖文献: {st['docs']}/47")
    print(f"类型: {st['claim_type']}")
    print(f"模态: {st['modality']}")
    print(f"可信度: {st['confidence']}")
    print(f"有论据 {st['with_grounds']} | 有依据 {st['with_warrant']} | "
          f"有反驳 {st['with_rebuttal']} | 有限定 {st['with_qualifier']} | 论据条目 {st['grounds_total']}")
    print(f"链接图谱实体: {st['linked_entities']} 处")
    top = sorted(st["per_doc"].items(), key=lambda kv: -kv[1])[:10]
    print("\nclaim 最多的文献:")
    for did, n in top:
        t = next((c["doc_title"] for c in claims if c["doc_id"] == did), "")
        print(f"  {did}  {n:>3}  {t[:64]}")


def filter_claims(claims, a):
    out = claims
    if a.paper:
        k = a.paper.lower()
        out = [c for c in out if k in c["doc_id"].lower() or k in c["doc_title"].lower()
               or k in (c.get("authors") or "").lower()]
    if a.entity:
        k = a.entity.lower()
        out = [c for c in out
               if any(k in (e.get("graph") or e.get("name") or "").lower() for e in c["entities"])]
    if a.type:
        out = [c for c in out if c["claim_type"] == a.type]
    if a.modality:
        out = [c for c in out if c["modality"] == a.modality]
    if a.confidence:
        out = [c for c in out if c["confidence"] == a.confidence.upper()]
    if a.grep:
        rx = re.compile(a.grep, re.I)
        out = [c for c in out if rx.search(c["claim"]) or any(rx.search(g["text"]) for g in c["grounds"])]
    return out


async def cmd_ask(cfg, claims, question: str, topk: int):
    import numpy as np
    from openai import AsyncOpenAI

    vec_path = os.path.join(OUT, "claim_vectors.npy")
    if os.path.exists(vec_path):
        M = np.load(vec_path)
        emb = K.make_embedding_func(cfg)
        qv = np.asarray(await emb([question]), dtype=np.float32)[0]
        sims = M @ qv / (np.linalg.norm(M, axis=1) * (np.linalg.norm(qv) + 1e-9) + 1e-9)
        idx = np.argsort(-sims)[:topk]
    else:
        words = set(re.findall(r"\w+", question.lower()))
        scores = [len(words & set(re.findall(r"\w+", c["claim"].lower()))) for c in claims]
        idx = sorted(range(len(claims)), key=lambda i: -scores[i])[:topk]

    picks = [claims[int(i)] for i in idx]
    ctx = []
    for c in picks:
        gs = "; ".join(g["text"][:160] for g in c["grounds"][:2])
        ctx.append(f"[{c['claim_id']}] {c['claim']}\n"
                   f"  来源: {c['doc_title'][:80]} ({c['year']})\n"
                   f"  论据: {gs}\n"
                   f"  依据: {(c.get('warrant') or {}).get('text','')[:160]}")
    prompt = ("下面是文献论证库中检索到的 claim，请据此回答用户问题。\n"
              "要求：只使用给定 claim；每条结论后用 [claim_id] 标注来源；"
              "若 claim 之间互相矛盾，明确指出并分别引用；用中文回答。\n\n"
              f"---Claims---\n" + "\n\n".join(ctx) +
              f"\n\n---问题---\n{question}")
    client = AsyncOpenAI(base_url=cfg.llm_base_url, api_key=cfg.llm_api_key or "EMPTY",
                         timeout=cfg.llm_timeout)
    extra = {"chat_template_kwargs": {"enable_thinking": False}} if cfg.disable_thinking else None
    r = await client.chat.completions.create(
        model=cfg.llm_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2, max_tokens=1600, extra_body=extra)
    print("\n" + (r.choices[0].message.content or "").strip())
    print("\n--- 命中的 claim ---")
    for c in picks:
        print(f"  [{c['claim_id']}] {c['claim'][:120]}  《{c['doc_title'][:40]}》")


def cmd_contradictions(claims, limit: int, relation: str):
    import csv as _csv
    path = os.path.join(OUT, "stance.csv")
    if not os.path.exists(path):
        print("还没有立场判定结果，先跑 scripts/toulmin_stance.py")
        return 1
    rows = [r for r in _csv.DictReader(open(path, encoding="utf-8-sig"))
            if r["relation"] == relation]
    print(f"{relation} 对: {len(rows)}（显示前 {min(limit, len(rows))}）\n")
    for r in rows[:limit]:
        print(f"[{r['confidence']}] {r['title_a'][:60]}")
        print(f"   A: {r['claim_text_a'][:180]}")
        print(f"   B: {r['claim_text_b'][:180]}")
        print(f"   B 来自: {r['title_b'][:60]}")
        print(f"   判定理由: {r['reason'][:160]}\n")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", default="")
    ap.add_argument("--entity", default="")
    ap.add_argument("--type", default="", choices=["", "observational", "mechanistic", "causal",
                                                   "temporal", "spatial", "comparative",
                                                   "methodological", "interpretive"])
    ap.add_argument("--modality", default="", choices=["", "asserted", "qualified", "hypothetical"])
    ap.add_argument("--confidence", default="")
    ap.add_argument("--grep", default="")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--ask", default="")
    ap.add_argument("--contradictions", action="store_true", help="列出跨文献矛盾对")
    ap.add_argument("--relation", default="contradict",
                    choices=["contradict", "support", "refine"], help="配合 --contradictions 使用")
    ap.add_argument("--topk", type=int, default=10)
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    a = ap.parse_args()

    claims = load_claims()
    if a.stats:
        cmd_stats(claims)
        return 0
    if a.contradictions:
        return cmd_contradictions(claims, a.limit, a.relation)
    if a.ask:
        cfg = K.KBConfig.from_env(a.env)
        asyncio.run(cmd_ask(cfg, claims, a.ask, a.topk))
        return 0

    hits = filter_claims(claims, a)
    print(f"命中 {len(hits)} 条（共 {len(claims)}）\n")
    for c in hits[: a.limit]:
        print(brief(c))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
