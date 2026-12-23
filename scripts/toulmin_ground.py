# -*- coding: utf-8 -*-
"""toulmin_ground.py —— 第二遍：给缺少论据的 claim 补 grounds（只做观测性证据，禁止复述 claim）。

    python scripts/toulmin_ground.py --dry-run
    python scripts/toulmin_ground.py --limit 50
    python scripts/toulmin_ground.py            # 全部（可断点续跑：toulmin/ground_raw.jsonl）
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

OUT = os.path.join(K.KB_ROOT, "toulmin")
RAW = os.path.join(OUT, "ground_raw.jsonl")

SYSTEM = """You are an evidence-linking assistant for sedimentology papers.
Given a CLAIM and the PASSAGE it came from, quote the sentences (or figure/table references)
in the passage that provide OBSERVATIONAL support for the claim: measured values, localities,
stratigraphic positions, figure/table data, or cited findings.

Hard rules:
- Do NOT restate or paraphrase the claim itself.
- If the passage contains no independent support, return {"grounds": []}.
- Prefer verbatim excerpts of at most 40 words.
- Output JSON only: {"grounds": [{"text": "...", "evidence_type": "text|figure|table|data|citation"}]}"""


def user_prompt(claim: dict, passage: str) -> str:
    return (f"---CLAIM---\n{claim['claim']}\n\n---PASSAGE---\n```\n{passage}\n```\n\n"
            f"Return the JSON now.")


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


async def main_async(args):
    cfg = K.KBConfig.from_env(args.env)
    claims = [json.loads(l) for l in open(os.path.join(OUT, "claims.jsonl"), encoding="utf-8")]
    man = {d["doc_id"]: d for d in K.load_manifest(cfg.manifest)["docs"]}
    tok = K.get_tokenizer()

    # 重建每篇的块内容
    cache = {}

    def content_of(doc_id, idx):
        if doc_id not in cache:
            text = open(man[doc_id]["md"], encoding="utf-8").read()
            cache[doc_id] = [c["content"] for c in
                             K.split_markdown(text, tok, max_tokens=1200, target=950)]
        lst = cache[doc_id]
        return lst[idx] if idx < len(lst) else ""

    need = [c for c in claims if not c["grounds"]]
    print(f"缺论据的 claim: {len(need)} / {len(claims)}")
    if args.dry_run:
        for c in need[:5]:
            print("  ", c["claim_id"], c["claim"][:90])
        return 0
    if args.limit:
        need = need[: args.limit]

    done = set()
    if os.path.exists(RAW):
        for line in open(RAW, encoding="utf-8"):
            try:
                done.add(json.loads(line)["claim_id"])
            except Exception:
                pass
    todo = [c for c in need if c["claim_id"] not in done]
    print(f"待补: {len(todo)}（已完成 {len(done)}）")
    if not todo:
        return merge(claims)

    from openai import AsyncOpenAI
    client = AsyncOpenAI(base_url=cfg.llm_base_url, api_key=cfg.llm_api_key or "EMPTY",
                         timeout=cfg.llm_timeout)
    sem = asyncio.Semaphore(args.concurrency)
    extra = {"chat_template_kwargs": {"enable_thinking": False}} if cfg.disable_thinking else None
    n_ok = 0

    async def one(c):
        nonlocal n_ok
        idx = int(c["chunk_id"].rsplit("-", 1)[-1])
        passage = content_of(c["doc_id"], idx)
        async with sem:
            try:
                r = await client.chat.completions.create(
                    model=cfg.llm_model,
                    messages=[{"role": "system", "content": SYSTEM},
                              {"role": "user", "content": user_prompt(c, passage)}],
                    temperature=0.1, max_tokens=600, extra_body=extra)
                obj = clean(r.choices[0].message.content or "")
                gs = obj.get("grounds") or []
                gs = [g for g in gs if isinstance(g, dict) and (g.get("text") or "").strip()]
                n_ok += 1 if gs else 0
            except Exception as e:
                gs = []
        with open(RAW, "a", encoding="utf-8") as f:
            f.write(json.dumps({"claim_id": c["claim_id"], "grounds": gs},
                               ensure_ascii=False) + "\n")

    t0 = time.time()
    await asyncio.gather(*(one(c) for c in todo))
    print(f"补充完成：{len(todo)} 条，得到论据 {n_ok} 条，用时 {(time.time()-t0)/60:.1f} 分钟")
    return merge(claims)


def merge(claims):
    path = os.path.join(OUT, "claims.jsonl")
    add = {}
    if os.path.exists(RAW):
        for line in open(RAW, encoding="utf-8"):
            try:
                r = json.loads(line)
                add[r["claim_id"]] = [g for g in r.get("grounds", [])
                                      if isinstance(g, dict) and (g.get("text") or "").strip()]
            except Exception:
                pass
    n = 0
    for c in claims:
        if c["grounds"]:
            continue
        gs = add.get(c["claim_id"]) or []
        if not gs:
            continue
        c["grounds"] = [{"text": str(g.get("text"))[:400],
                         "evidence_type": g.get("evidence_type") or "text",
                         "source": "second-pass", "char_start": -1, "char_end": -1}
                        for g in gs[:2]]
        n += 1
    with open(path, "w", encoding="utf-8") as f:
        for c in claims:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"合并：{n} 条 claim 补上论据；现在有论据 {sum(1 for c in claims if c['grounds'])}/{len(claims)}")
    print("提示：接着运行 scripts/toulmin_fix_grounds.py 给这些论据补精确 span 定位")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    ap.add_argument("--concurrency", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    return asyncio.run(main_async(a))


if __name__ == "__main__":
    sys.exit(main())
