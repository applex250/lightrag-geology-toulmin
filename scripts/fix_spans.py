# -*- coding: utf-8 -*-
"""fix_spans.py —— 修复 char_end=-1 的“半定位”claim/ground。

原 locate() 在空白归一化后的文本里找到片段时只返回 (start, -1)——start 还是 flat 文本
里的偏移，对不上原文。这里用 kb_common.locate_in_text 重新定位：
  成功 -> 写回正确的 char_start/char_end
  失败 -> 置 -1/-1，并更新 quotable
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
    n_claim_fix = n_claim_fail = n_ground_fix = n_ground_fail = 0

    for c in claims:
        body = chunk_of(c["doc_id"], int(c["chunk_id"].rsplit("-", 1)[-1]))
        if c.get("char_start", -1) >= 0 and c.get("char_end", -1) < 0:
            s, e = K.locate_in_text(body, c["claim"])
            if e > s >= 0:
                c["char_start"], c["char_end"] = s, e
                n_claim_fix += 1
            else:
                c["char_start"], c["char_end"] = -1, -1
                n_claim_fail += 1
        for g in c.get("grounds") or []:
            if g.get("char_start", -1) >= 0 and g.get("char_end", -1) < 0:
                s, e = K.locate_in_text(body, g.get("text") or "")
                if e > s >= 0:
                    g["char_start"], g["char_end"] = s, e
                    g["span_type"] = "exact"
                    n_ground_fix += 1
                else:
                    g["char_start"], g["char_end"] = -1, -1
                    n_ground_fail += 1
        gs = c.get("grounds") or []
        c["quotable"] = {
            "claim": c.get("char_start", -1) >= 0 and c.get("char_end", -1) > 0,
            "grounds": ("all" if gs and all(g.get("char_start", -1) >= 0 and g.get("char_end", -1) > 0
                                             for g in gs)
                        else ("partial" if any(g.get("char_start", -1) >= 0 for g in gs)
                              else "none")),
            "warrant": bool((c.get("warrant") or {}).get("source_based")),
        }

    with open(CLAIMS, "w", encoding="utf-8") as f:
        for c in claims:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    spec = importlib.util.spec_from_file_location(
        "tb", os.path.join(os.path.dirname(os.path.abspath(__file__)), "toulmin_build.py"))
    tb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tb)
    tb.recompute(claims, man)

    print(f"claim 修复 {n_claim_fix}，仍失败 {n_claim_fail}")
    print(f"ground 修复 {n_ground_fix}，仍失败 {n_ground_fail}")
    print("quotable.claim=true:", sum(1 for c in claims if c["quotable"]["claim"]),
          "| grounds=all:", sum(1 for c in claims if c["quotable"]["grounds"] == "all"))


if __name__ == "__main__":
    main()
