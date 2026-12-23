# -*- coding: utf-8 -*-
"""compare_eval.py —— 六条件对比评测（C1 闭卷 / C2 RAG / C3 RAG+图谱 /
C4 RAG+图谱+图尔敏 / C5 RAG+图尔敏 / C6 Oracle 金证据）。

    python scripts/compare_eval.py --limit 2          # 先跑 2 题检查
    python scripts/compare_eval.py                    # 全量 40 题 × 6 条件
    python scripts/compare_eval.py --score-only       # 只重算指标

统一约定：所有条件使用**同一段回答提示词**，只有上下文不同，保证可比。
C4/C5 为两阶段：先让模型从候选 claim 里挑证据，再作答。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

BENCH = os.path.join(K.KB_ROOT, "bench")
OUT = os.path.join(BENCH, "runs")
TOUL = os.path.join(K.KB_ROOT, "toulmin")

ANSWER_SYS = """你是沉积学与地层学专家。请只依据给出的材料回答问题。

要求：
1. 用中文回答，分条陈述，每条尽量落到具体证据（地层、构造、地区、数值）。
2. 材料里没有的内容不要编；材料不足时明确说"材料不足以判断"。
3. 如果材料中存在相互冲突的观点，要分别列出并说明各自依据。
4. 如果给了"主张(claim)"条目，优先使用它们，并可用 [C编号] 标注出处。"""

ANSWER_SYS_CLOSED = """你是沉积学与地层学专家。请凭你已有的专业知识回答问题。

要求：
1. 用中文回答，分条陈述，尽量给出具体的沉积构造、地层单元、地区或数值作为依据。
2. 不确定的地方要说明，不要编造具体的文献名或数值。
3. 如果该问题存在相互冲突的观点，请分别列出。"""

SELECT_SYS = """你从候选主张(claims)中挑选能回答问题的证据。
只输出 JSON：{"selected": ["claim_id1", ...], "reason": "一句话"}
规则：最多选 10 条；只选与问题直接相关的；宁缺毋滥；全不相关就返回空列表。"""


# ------------------------------------------------------------------ 数据
def load_claims():
    return [json.loads(l) for l in open(os.path.join(TOUL, "claims.jsonl"), encoding="utf-8")]


def render_claim(c, short=False):
    gs = "；".join(g["text"][:120] for g in c["grounds"][:2]) or "（无论据）"
    w = (c.get("warrant") or {}).get("text", "")
    q = "、".join(c.get("qualifiers", [])[:2])
    s = f"[{c['claim_id']}] {c['claim']}\n  论据: {gs}"
    if not short:
        s += f"\n  推理: {w[:120]}"
        if q:
            s += f"\n  限定: {q}"
        if c.get("rebuttals"):
            s += f"\n  例外: {c['rebuttals'][0].get('text','')[:100]}"
    s += f"\n  出处: {c.get('authors','')} ({c.get('year')}) {c['doc_title'][:70]}"
    return s


def render_ctx(chunks, ents, rels, claims) -> str:
    parts = []
    if claims:
        parts.append("=== 候选主张（含论据） ===\n" +
                     "\n\n".join(render_claim(c) for c in claims))
    if ents:
        parts.append("=== 图谱实体 ===\n" + "\n".join(
            f"- {e.get('entity','')} [{e.get('entity_type','')}] {(e.get('description','') or '')[:160]}"
            for e in ents[:12]))
    if rels:
        parts.append("=== 图谱关系 ===\n" + "\n".join(
            f"- {r.get('src','')} --{r.get('keywords','')}--> {r.get('tgt','')}: "
            f"{(r.get('description','') or '')[:120]}" for r in rels[:12]))
    if chunks:
        parts.append("=== 原文片段 ===\n" + "\n\n".join(
            f"[{c.get('reference_id','?')}] ({c.get('file_path','?')})\n{c.get('content','')[:1600]}"
            for c in chunks[:8]))
    return "\n\n".join(parts)


# ------------------------------------------------------------------ LLM
def client_of(cfg):
    from openai import AsyncOpenAI
    return AsyncOpenAI(base_url=cfg.llm_base_url, api_key=cfg.llm_api_key or "EMPTY",
                       timeout=cfg.llm_timeout)


async def chat(cl, cfg, system, user, max_tokens=1100, temperature=0.2):
    extra = {"chat_template_kwargs": {"enable_thinking": False}} if cfg.disable_thinking else None
    for attempt in range(3):
        try:
            r = await cl.chat.completions.create(
                model=cfg.llm_model,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                temperature=temperature, max_tokens=max_tokens, extra_body=extra)
            return r.choices[0].message.content or ""
        except Exception as e:
            if attempt == 2:
                return f"[LLM 错误] {e!r}"
            await asyncio.sleep(2 * (attempt + 1))


# ------------------------------------------------------------------ 各条件
async def cond_contexts(rag, q, claim_vecs, claims, cfg):
    """返回各条件的上下文（同一套检索结果复用，保证公平）。"""
    import numpy as np
    from lightrag import QueryParam

    # 块：朴素向量检索（C2/C4/C5 共用）
    naive = await rag.aquery_data(q, param=QueryParam(mode="naive", only_need_context=True,
                                                      enable_rerank=False))
    chunks = (naive.get("data") or {}).get("chunks") or []

    # 图谱 + 块：mix 检索（C3 用）
    mix = await rag.aquery_data(q, param=QueryParam(mode="mix", only_need_context=True,
                                                    enable_rerank=False))
    mdata = mix.get("data") or {}
    g_chunks = mdata.get("chunks") or chunks
    ents = mdata.get("entities") or []
    rels = mdata.get("relationships") or []

    # claim：向量召回
    emb = K.make_embedding_func(cfg)
    qv = np.asarray(await emb([q]), dtype=np.float32)[0]
    sims = claim_vecs @ qv / (np.linalg.norm(claim_vecs, axis=1) * (np.linalg.norm(qv) + 1e-9) + 1e-9)
    top = [claims[int(i)] for i in np.argsort(-sims)[:12]]

    return {"chunks": chunks, "mix_chunks": g_chunks, "ents": ents, "rels": rels,
            "top_claims": top, "sims": {claims[int(i)]["claim_id"]: float(sims[int(i)])
                                        for i in np.argsort(-sims)[:12]}}


async def run_question(cl, cfg, rag, item, claim_vecs, claims):
    q = item["question"]
    base = await cond_contexts(rag, q, claim_vecs, claims, cfg)
    out = {"id": item["id"], "type": item["type"], "question": q, "conditions": {}}

    async def answer(ctx_text, name, extra_note=""):
        if ctx_text:
            user = f"回答材料如下：\n{ctx_text}\n\n---问题---\n{q}{extra_note}"
            system = ANSWER_SYS
        else:
            user = f"{q}{extra_note}"
            system = ANSWER_SYS_CLOSED
        t0 = time.time()
        a = await chat(cl, cfg, system, user)
        out["conditions"][name] = {"answer": a, "ctx_chars": len(ctx_text),
                                   "secs": round(time.time() - t0, 1),
                                   "ctx_text": ctx_text[:20000]}
        print(f"    {name}: {len(a)} 字, ctx {len(ctx_text)} 字, {time.time()-t0:.0f}s", flush=True)

    # C1 闭卷
    await answer("", "C1_closed")

    # C2 朴素 RAG（只要块）
    await answer(render_ctx(base["chunks"], [], [], []), "C2_rag")

    # C3 RAG + 图谱（图谱实体/关系 + mix 块）
    await answer(render_ctx(base["mix_chunks"], base["ents"], base["rels"], []), "C3_rag_kg")

    # C4 两阶段：先选 claim，再给 图谱 + 块 + 选中 claim
    cand_txt = "\n".join(f"{c['claim_id']}: {c['claim']}" for c in base["top_claims"])
    sel_raw = await chat(cl, cfg, SELECT_SYS, f"问题：{q}\n\n候选主张：\n{cand_txt}", max_tokens=400)
    sel_ids = set(re.findall(r'"([A-Za-z0-9\-]+-c\d{4})"', sel_raw) or [])
    sel_claims = [c for c in base["top_claims"] if c["claim_id"] in sel_ids] or base["top_claims"][:4]
    await answer(render_ctx(base["mix_chunks"], base["ents"], base["rels"], sel_claims),
                 "C4_rag_kg_toulmin", f"\n（已筛出 {len(sel_claims)} 条候选主张）")
    out["selected_claims"] = [c["claim_id"] for c in sel_claims]

    # C5 只有块 + claim（无图谱）
    await answer(render_ctx(base["chunks"], [], [], sel_claims), "C5_rag_toulmin")

    # C6 Oracle：金 claim 所在块 + 金 claim
    gold_claims = [c for c in claims if c["claim_id"] in set(item["gold_claims"])]
    chunk_ids = {c["chunk_id"] for c in gold_claims}
    oracle_chunks = [ch for ch in base["chunks"] if ch.get("chunk_id") in chunk_ids]
    if not oracle_chunks:  # 检索没覆盖到金块，直接从库外拼接金块内容
        oracle_chunks = await oracle_fetch(rag, chunk_ids)
    await answer(render_ctx(oracle_chunks, [], [], gold_claims), "C6_oracle")
    return out


async def oracle_fetch(rag, chunk_ids):
    rows = []
    for cid in chunk_ids:
        r = await rag.text_chunks.get_by_id(cid)
        if r:
            rows.append({"reference_id": cid, "file_path": (r.get("file_path") or ""),
                         "chunk_id": cid, "content": r.get("content", "")})
    return rows


# ------------------------------------------------------------------ 主流程
async def main_async(args):
    cfg = K.KBConfig.from_env()
    bench = json.load(open(os.path.join(BENCH, "questions.json"), encoding="utf-8"))
    qs = bench["questions"]
    if args.only:
        ids = {x.strip() for x in args.only.split(",") if x.strip()}
        qs = [q for q in qs if q["id"] in ids]
    if args.limit:
        qs = qs[: args.limit]
    claims = load_claims()
    import numpy as np
    claim_vecs = np.load(os.path.join(TOUL, "claim_vectors.npy"))

    os.makedirs(OUT, exist_ok=True)
    cl = client_of(cfg)
    if args.score_only:
        return score(qs)

    rag = await K.init_rag(cfg, with_llm=True)  # mix 检索需要 LLM 提关键词
    ans_path = os.path.join(OUT, "answers.json")
    # 已有结果先读进来（--only 时只替换对应题目，不能覆盖全量）
    results = json.load(open(ans_path, encoding="utf-8")) if (args.only and os.path.exists(ans_path)) else []
    run_ids = {q["id"] for q in qs}
    results = [r for r in results if r["id"] not in run_ids]
    lock = asyncio.Lock()
    sem = asyncio.Semaphore(max(1, args.jobs))

    async def one(i, item):
        async with sem:
            print(f"[{i}/{len(qs)}] {item['id']} {item['question'][:60]}", flush=True)
            try:
                out = await run_question(cl, cfg, rag, item, claim_vecs, claims)
            except Exception as e:
                print("  ! 失败:", e)
                return
            out["gold_docs"] = item["gold_docs"]
            out["gold_claims"] = item["gold_claims"]
            out["key_points"] = item.get("key_points", [])
            async with lock:
                results.append(out)
                results.sort(key=lambda x: x["id"])
                json.dump(results, open(os.path.join(OUT, "answers.json"), "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)

    try:
        await asyncio.gather(*(one(i, it) for i, it in enumerate(qs, 1)))
    finally:
        await rag.finalize_storages()

    print(f"\n完成 {len(results)} 题 -> {os.path.join(OUT, 'answers.json')}")
    return score(results)


def score(results):
    print("打分需要另跑 scripts/compare_score.py（或加 --score 参数）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=3, help="并行题目数")
    ap.add_argument("--only", default="", help="只跑指定题目 id，逗号分隔")
    ap.add_argument("--score-only", action="store_true")
    a = ap.parse_args()
    return asyncio.run(main_async(a))


if __name__ == "__main__":
    sys.exit(main())
