# -*- coding: utf-8 -*-
"""toulmin_extract.py —— 在图谱之上再抽一层「图尔敏论证结构」。

对每篇文献中“有论辩内容”的块（讨论/解释/结论/摘要，或含推断-限定词），
让 LLM 抽出 claim（主张）及其 grounds（论据）/ warrant（推理依据）/
backing（文献支撑）/ qualifiers（限定）/ rebuttals（反驳），并保留原文 span。

    python scripts/toulmin_extract.py --dry-run          # 只看会处理哪些块
    python scripts/toulmin_extract.py --limit 3          # 先跑 3 篇
    python scripts/toulmin_extract.py                    # 全量 47 篇（可断点续跑）
    python scripts/toulmin_extract.py --doc f00fd61e502229ed --verbose

产出
    toulmin\raw\<doc_id>.jsonl    每块一条原始结果（断点续跑依据）
    toulmin\claims.jsonl          汇总的 claim（后处理脚本会再补链接）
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

OUT_DIR = os.path.join(K.KB_ROOT, "toulmin")
RAW_DIR = os.path.join(OUT_DIR, "raw")

CLAIM_SECTION = re.compile(
    r"(abstract|discussion|interpretation|conclusion|summary|implication|synthesis|"
    r"outlook|concluding|remarks|significance)", re.I)
CUE = re.compile(
    r"\b(interpret|suggest|indicat|infer|impl(y|ies)|propos|hypothes|conclud|argue|"
    r"suggests?|likely|probably|may be|might|could be|consistent with|we think|"
    r"in our view|alternatively|however|nevertheless|whereas|rather than|"
    r"evidence (?:of|for)|implies|attribute[ds]?|ascrib|reinterpret|"
    r"cannot be excluded|remains? (?:unclear|uncertain)|support(?:s|ed)? the)\b", re.I)

SYSTEM = """You are an argument-structure analyst working on sedimentology and stratigraphy papers.
Your job: extract Toulmin-style argument structures from one passage of a paper.

Extract ONLY interpretive/argumentative claims — propositions the authors assert or infer,
not plain descriptions of what was observed (descriptions belong in `grounds`).
If the passage is purely descriptive or has no claim, return {"claims": []}.

For each claim produce:
- "claim": the claim text, copied VERBATIM from the passage where possible (one to three sentences).
- "claim_type": one of observational | mechanistic | causal | temporal | spatial | comparative | methodological | interpretive.
- "modality": asserted | qualified | hypothetical.
- "grounds": list of evidence items stated in the passage that support this claim.
    each: {"text": short verbatim excerpt or precise paraphrase, "evidence_type": text | figure | table | data | citation, "source": where it comes from, e.g. "this passage", "Figure 4", "Table 2", "Smith et al., 2010"}
- "warrant": {"text": the general principle or reasoning rule that licenses the inference, "explicit": true|false}
    false when you had to reconstruct it (enthymeme). Keep it one sentence, do NOT quote it as if the authors wrote it.
- "qualifiers": list of hedges/scope limits actually present (e.g. "may", "in the Bighorn Basin", "during the early Eocene").
- "rebuttals": list of alternatives/exceptions/counter-evidence the authors acknowledge.
    each: {"text": short excerpt/paraphrase, "type": alternative_explanation | exception | counter_evidence | uncertainty}
- "backing": list of cited works used to support the warrant, each {"citation": "Smith et al., 2010", "surface": the exact in-text citation string}.
- "entities": list of key geological entities the claim is about (formations, locations, processes, structures), 1-6 items.
- "confidence": A (explicit evidence chain, asserted) | B (evidence present but hedged/partial) | C (hypothesis-level).

Rules:
- Grounds must be INDEPENDENT of the claim: an observation, measurement, locality, figure/table datum,
  or cited finding. Do NOT put a restatement of the claim into "grounds".
- Do NOT pad the list to four. Output only claims that genuinely exist (0 to 4).
  If the passage only describes rocks or methods without inferring anything, return {"claims": []}.
- Keep "claim" and "grounds[].text" in the passage's original language (English).
- Output a single JSON object: {"claims": [...]}. No markdown fences, no commentary."""


def build_user_prompt(doc_title: str, section: str, text: str) -> str:
    return (f"---Paper---\n{doc_title}\n\n---Section---\n{section or '(no heading)'}\n\n"
            f"---Passage---\n```\n{text}\n```\n\nReturn the JSON object now.")


def select_chunks(text: str, tok) -> list[dict]:
    chunks = K.split_markdown(text, tok, max_tokens=1200, target=950)
    out = []
    for i, c in enumerate(chunks):
        head = c["content"].split("\n", 1)[0]
        is_claim_section = bool(CLAIM_SECTION.search(head)) or bool(
            re.search(r"^##\s*(abstract|discussion|interpret|conclusion)", c["content"], re.I | re.M))
        cues = len(CUE.findall(c["content"]))
        if is_claim_section or cues >= 4:
            out.append({"index": i, "chunk": c, "section": head, "cues": cues,
                        "claim_section": is_claim_section})
    return out


def clean_json(text: str) -> dict:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        return json.loads(t)
    except Exception:
        try:
            from json_repair import repair_json
            obj = repair_json(t, return_objects=True)
            return obj if isinstance(obj, dict) else {}
        except Exception:
            m = re.search(r"\{.*\}", t, re.S)
            if m:
                try:
                    return json.loads(m.group(0))
                except Exception:
                    return {}
            return {}


def locate(text: str, needle: str) -> tuple[int, int]:
    """在块里定位 claim 原文，失败则返回 (-1,-1)。"""
    if not needle:
        return -1, -1
    i = text.find(needle)
    if i >= 0:
        return i, i + len(needle)
    frag = re.sub(r"\s+", " ", needle)[:80]
    flat = re.sub(r"\s+", " ", text)
    j = flat.find(frag)
    return (-1, -1) if j < 0 else (j, -1)


def make_client(cfg: K.KBConfig):
    from openai import AsyncOpenAI
    return AsyncOpenAI(base_url=cfg.llm_base_url, api_key=cfg.llm_api_key or "EMPTY",
                       timeout=cfg.llm_timeout, max_retries=0)


async def call_llm(client, cfg, prompt: str) -> str:
    extra = {"chat_template_kwargs": {"enable_thinking": False}} if cfg.disable_thinking else None
    for attempt in range(3):
        try:
            r = await client.chat.completions.create(
                model=cfg.llm_model,
                messages=[{"role": "system", "content": SYSTEM},
                          {"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=2000,
                extra_body=extra,
            )
            return r.choices[0].message.content or ""
        except Exception as e:
            if attempt == 2:
                raise
            await asyncio.sleep(2 * (attempt + 1))


async def process_doc(client, cfg, doc, sem, verbose=False):
    path = os.path.join(RAW_DIR, f"{doc['doc_id']}.jsonl")
    done = set()
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                done.add(json.loads(line)["chunk_id"])
            except Exception:
                pass
    text = open(doc["md"], encoding="utf-8").read()
    chunks = select_chunks(text, K.get_tokenizer())
    todo = [c for c in chunks if f"{doc['doc_id']}-chunk-{c['index']:03d}" not in done]
    if not todo:
        return 0, 0, 0
    n_claim = n_err = 0

    async def one(item):
        nonlocal n_claim, n_err
        cid = f"{doc['doc_id']}-chunk-{item['index']:03d}"
        async with sem:
            try:
                raw = await call_llm(client, cfg,
                                     build_user_prompt(doc["title"], item["section"], item["chunk"]["content"]))
                obj = clean_json(raw)
                claims = obj.get("claims") or []
                rec = {"doc_id": doc["doc_id"], "doc_title": doc["title"], "chunk_id": cid,
                       "section": item["section"], "claims": claims, "raw_len": len(raw),
                       "at": time.strftime("%Y-%m-%d %H:%M:%S")}
                n_claim += len(claims)
                if verbose:
                    print(f"  {cid}  {len(claims)} claim(s)")
            except Exception as e:
                rec = {"doc_id": doc["doc_id"], "chunk_id": cid, "error": repr(e),
                       "at": time.strftime("%Y-%m-%d %H:%M:%S")}
                n_err += 1
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    await asyncio.gather(*(one(c) for c in todo))
    return len(todo), n_claim, n_err


async def run(args):
    cfg = K.KBConfig.from_env(args.env)
    if not cfg.llm_model:
        print("缺少 LLM 配置"); return 3
    man = K.load_manifest(cfg.manifest)
    docs = man["docs"]
    if args.doc:
        docs = [d for d in docs if args.doc.lower() in d["doc_id"].lower()
                or args.doc.lower() in d["title"].lower()]
    if args.limit:
        docs = docs[: args.limit]

    tok = K.get_tokenizer()
    if args.dry_run:
        tot = sel = 0
        for d in docs:
            ch = select_chunks(open(d["md"], encoding="utf-8").read(), tok)
            tot += len(ch)
            sel += len(ch)
            print(f"  {d['doc_id']}  {len(ch):>3} 块  {d['title'][:60]}")
        print(f"\n文献 {len(docs)} 篇 / 待抽取块 {sel}")
        return 0

    os.makedirs(RAW_DIR, exist_ok=True)
    client = make_client(cfg)
    sem = asyncio.Semaphore(args.concurrency)
    t0 = time.time()
    total_chunks = total_claims = total_err = 0
    for i, d in enumerate(docs, 1):
        n, nc, ne = await process_doc(client, cfg, d, sem, args.verbose)
        total_chunks += n; total_claims += nc; total_err += ne
        print(f"[{i}/{len(docs)}] {d['doc_id']}  新增 {n} 块 / {nc} claim"
              + (f" / {ne} 失败" if ne else "") + f"   {d['title'][:48]}", flush=True)
    dt = time.time() - t0
    print(f"\n完成：{total_chunks} 块，{total_claims} 条 claim，{total_err} 次失败，"
          f"用时 {dt/60:.1f} 分钟")
    print(f"原始结果: {RAW_DIR}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    ap.add_argument("--doc", default="", help="只处理某篇（doc_id 或标题片段）")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
