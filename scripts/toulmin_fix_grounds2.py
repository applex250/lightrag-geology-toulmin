# -*- coding: utf-8 -*-
"""toulmin_fix_grounds2.py —— 处理剩下定位失败的论据分两类：

    A. 其实是"指针"（Figures 7A, 8 and S1 / see S1 / text）→ 标成 evidence_type=pointer，不再当句子
    B. 是人话但被改写 → 用句级对齐给它一个"近似 span"（span_type=approx），明确不是逐字

    python scripts/toulmin_fix_grounds2.py
"""
from __future__ import annotations

import difflib
import importlib.util
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("TIKTOKEN_CACHE_DIR", os.path.join(ROOT, ".cache", "tiktoken"))
import kb_common as K
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

OUT = os.path.join(K.KB_ROOT, "toulmin")
CLAIMS = os.path.join(OUT, "claims.jsonl")

POINTER_RE = re.compile(
    r"^(?:see\s+|cf\.\s*|e\.g\.\s*,?\s*)?(?:fig(?:ure)?s?|tab(?:le)?s?|plate|appendix|supp\.?|"
    r"text\b|discussion\b|data\b|images?\b)", re.I)
VERB_RE = re.compile(r"\b(is|are|was|were|shows?|show|indicat|suggest|consist|record|display|"
                     r"contain|form|occur|display)", re.I)


def sentence_spans(body: str) -> list[tuple[int, int]]:
    """返回块内每句的 (start, end)。"""
    out = []
    for m in re.finditer(r"[^.!?]+[.!?]+|\S[^.!?]*$", body):
        s, e = m.start(), m.end()
        while s < e and body[s].isspace():
            s += 1
        if e - s >= 40:
            out.append((s, e))
    return out


def main():
    spec = importlib.util.spec_from_file_location(
        "tb", os.path.join(os.path.dirname(os.path.abspath(__file__)), "toulmin_build.py"))
    tb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tb)

    cfg = K.KBConfig.from_env()
    man = {d["doc_id"]: d for d in K.load_manifest(cfg.manifest)["docs"]}
    tok = K.get_tokenizer()
    cache: dict[str, list[str]] = {}

    def chunk_of(doc_id, idx):
        if doc_id not in cache:
            text = open(man[doc_id]["md"], encoding="utf-8").read()
            cache[doc_id] = [c["content"] for c in
                             K.split_markdown(text, tok, max_tokens=1200, target=950)]
        return cache[doc_id][idx] if idx < len(cache[doc_id]) else ""

    claims = [json.loads(l) for l in open(CLAIMS, encoding="utf-8")]
    n_approx = n_pointer = n_left = n_fragment = 0
    for c in claims:
        body = chunk_of(c["doc_id"], int(c["chunk_id"].rsplit("-", 1)[-1]))
        sents = sentence_spans(body)
        for g in c.get("grounds") or []:
            if g.get("char_start", -1) >= 0:
                g.setdefault("span_type", "exact")
                continue
            gt = (g.get("text") or "").strip()
            if not gt:
                continue
            # A. 指针类
            if POINTER_RE.match(gt) and (len(gt) < 90) and not VERB_RE.search(gt):
                g["evidence_type"] = "figure" if re.match(r"^(fig|plate|image)", gt, re.I) else (
                    "table" if re.match(r"^tab", gt, re.I) else "pointer")
                g["span_type"] = None
                g["note"] = "pointer-only"
                n_pointer += 1
                continue
            # B. 非句子的片段（岩相列表、地点对比等）——不是可引用句
            if not VERB_RE.search(gt) and len(gt) < 100:
                g["span_type"] = None
                g["note"] = "fragment"
                n_fragment += 1
                continue
            # C. 句级对齐
            best, bi = 0.0, -1
            for i, (s, e) in enumerate(sents):
                r = difflib.SequenceMatcher(None, body[s:e][:300].lower(), gt[:300].lower()).ratio()
                if r > best:
                    best, bi = r, i
            if bi >= 0 and best >= 0.72:
                s, e = sents[bi]
                g["char_start"], g["char_end"] = s, e
                g["span_type"] = "approx"
                g["note"] = f"sentence-aligned sim={best:.2f}"
                n_approx += 1
            else:
                g["span_type"] = None
                n_left += 1

        gs = c.get("grounds") or []
        exact = [g for g in gs if g.get("span_type") == "exact"]
        located = [g for g in gs if g.get("char_start", -1) >= 0]
        c["quotable"] = {
            "claim": c.get("char_start", -1) >= 0,
            "grounds": ("all" if gs and len(exact) == len(gs)
                        else ("partial" if located else "none")),
            "warrant": bool((c.get("warrant") or {}).get("source_based")),
        }

    with open(CLAIMS, "w", encoding="utf-8") as f:
        for c in claims:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    stats = tb.recompute(claims, man)
    stats["ground_approx"] = n_approx
    stats["ground_pointer"] = n_pointer
    stats["ground_fragment"] = n_fragment
    stats["ground_unresolved"] = n_left
    json.dump(stats, open(os.path.join(OUT, "stats.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    import csv as _csv
    with open(os.path.join(OUT, "claims.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = _csv.writer(f)
        w.writerow(["claim_id", "year", "authors", "doc_id", "doc_title", "section",
                    "claim_type", "modality", "confidence", "n_grounds", "warrant_source_based",
                    "n_rebuttals", "n_qualifiers", "quotable", "entities", "claim"])
        for c in claims:
            w.writerow([c["claim_id"], c.get("year"), c.get("authors", ""), c["doc_id"],
                        c["doc_title"][:120], c["section"][:80], c["claim_type"],
                        c["modality"], c["confidence"], len(c["grounds"]),
                        c["warrant"].get("source_based"), len(c["rebuttals"]),
                        len(c["qualifiers"]),
                        f"claim={c['quotable']['claim']};grounds={c['quotable']['grounds']};"
                        f"warrant={c['quotable']['warrant']}",
                        "; ".join(e.get("graph") or e["name"] for e in c["entities"])[:200],
                        c["claim"][:500]])

    print(f"句级近似定位: {n_approx}   指针: {n_pointer}   片段: {n_fragment}   仍未解决: {n_left}")
    print("quotable.grounds:",
          {k: sum(1 for c in claims if c["quotable"]["grounds"] == k) for k in ("all", "partial", "none")})


if __name__ == "__main__":
    main()
