# -*- coding: utf-8 -*-
"""toulmin_fix_warrant.py —— 给 warrant 加原文定位，字段改名为 source_based，并计算 quotable。

    python scripts/toulmin_fix_warrant.py

对每条 claim：
    1. 拿 warrant.text 去它所属的原文块里找最长的可匹配词串
       - 找到 -> warrant.source_based = true，记录 span（原文位置与片段）
       - 找不到 -> warrant.source_based = false（明确标记为模型重构）
    2. warrant.explicit -> warrant.source_based（字段改名，含旧值兜底）
    3. 计算 quotable：claim / grounds / warrant 各自能否当作者原话引用
并重算 stats.json / report.md / claims.csv。
"""
from __future__ import annotations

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


def load_build():
    spec = importlib.util.spec_from_file_location(
        "tb", os.path.join(os.path.dirname(os.path.abspath(__file__)), "toulmin_build.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def find_span(body: str, text: str, min_words: int = 6):
    """在原文块里定位 warrant 文本；返回 (start, end, fragment) 或 None。"""
    if not body or not text:
        return None
    words = text.split()
    if not words:
        return None
    for n in range(min(16, len(words)), min_words - 1, -1):
        frag = " ".join(words[:n])
        i = body.find(frag)
        if i >= 0:
            return i, i + len(frag), frag
    return None


def main():
    tb = load_build()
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
    n_true = n_false = n_none = 0
    for c in claims:
        w = c.get("warrant") or {}
        old_explicit = w.get("explicit", w.get("source_based", False))
        text = (w.get("text") or "").strip()
        idx = int(c["chunk_id"].rsplit("-", 1)[-1])
        body = chunk_of(c["doc_id"], idx)
        hit = find_span(body, text) if text else None
        if hit:
            s, e, frag = hit
            w["span"] = {"char_start": s, "char_end": e, "quote": frag}
            w["source_based"] = True
            n_true += 1
        else:
            w["span"] = None
            w["source_based"] = False
            n_false += 1
        if not text:
            n_none += 1
        w.pop("explicit", None)
        c["warrant"] = w

        # quotable：claim 是否原文定位成功；grounds 是否全部带位置；warrant 是否原文有据
        claim_located = c.get("char_start", -1) >= 0
        grounded = [g for g in c.get("grounds") or []]
        grounds_all_located = bool(grounded) and all(g.get("char_start", -1) >= 0 for g in grounded)
        grounds_any = bool(grounded)
        c["quotable"] = {
            "claim": bool(claim_located),
            "grounds": "all" if grounds_all_located else ("partial" if grounds_any else "none"),
            "warrant": bool(w.get("source_based")),
        }

    with open(CLAIMS, "w", encoding="utf-8") as f:
        for c in claims:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    # 重算统计与报表
    stats = tb.recompute(claims, man)
    stats["warrant_source_based"] = n_true
    stats["warrant_inferred"] = n_false
    stats["warrant_missing"] = n_none
    json.dump(stats, open(os.path.join(OUT, "stats.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # 重写 CSV（带 quotable 列）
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

    print(f"warrant: source_based={n_true}  inferred={n_false}  无文本={n_none}")
    print(f"quotable: claim={sum(1 for c in claims if c['quotable']['claim'])}  "
          f"grounds_all={sum(1 for c in claims if c['quotable']['grounds']=='all')}")
    print("已更新 claims.jsonl / claims.csv / stats.json / report.md")


if __name__ == "__main__":
    main()
