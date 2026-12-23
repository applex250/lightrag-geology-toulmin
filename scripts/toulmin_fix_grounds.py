# -*- coding: utf-8 -*-
"""toulmin_fix_grounds.py —— 给第二遍补的 grounds 补做精确 span 定位（纯离线，不调模型）。

    python scripts/toulmin_fix_grounds.py

对每条 grounds.char_start < 0 的条目，用多级匹配（精确→去标点→省略号分段→
归一化→词窗口）回原文块定位；成功则写回 char_start/char_end，失败保持 -1。
随后重算 quotable（grounds 只有在全部定位成功时才算 all）与统计报表。
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("TIKTOKEN_CACHE_DIR", os.path.join(ROOT, ".cache", "tiktoken"))
import kb_common as K
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

OUT = os.path.join(K.KB_ROOT, "toulmin")
CLAIMS = os.path.join(OUT, "claims.jsonl")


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
    targets = ok = 0
    for c in claims:
        idx = int(c["chunk_id"].rsplit("-", 1)[-1])
        body = chunk_of(c["doc_id"], idx)
        for g in c.get("grounds") or []:
            if g.get("char_start", -1) >= 0:
                continue
            targets += 1
            s, e = K.locate_in_text(body, g.get("text") or "")
            if s >= 0:
                g["char_start"], g["char_end"] = s, e
                g["located"] = True
                ok += 1
            else:
                g["located"] = False

        # 重算 quotable
        gs = c.get("grounds") or []
        c["quotable"] = {
            "claim": c.get("char_start", -1) >= 0,
            "grounds": ("all" if gs and all(g.get("char_start", -1) >= 0 for g in gs)
                        else ("partial" if any(g.get("char_start", -1) >= 0 for g in gs)
                              else "none")),
            "warrant": bool((c.get("warrant") or {}).get("source_based")),
        }

    with open(CLAIMS, "w", encoding="utf-8") as f:
        for c in claims:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    stats = tb.recompute(claims, man)
    stats["ground_span_fixed"] = ok
    stats["ground_span_targets"] = targets
    json.dump(stats, open(os.path.join(OUT, "stats.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    # 重写 CSV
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

    print(f"待定位 grounds: {targets}  成功 {ok} ({ok/max(1,targets):.0%})")
    print(f"grounds=all 的 claim: {sum(1 for c in claims if c['quotable']['grounds']=='all')}"
          f" / partial {sum(1 for c in claims if c['quotable']['grounds']=='partial')}")


if __name__ == "__main__":
    main()
