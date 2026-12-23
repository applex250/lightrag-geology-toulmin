# -*- coding: utf-8 -*-
"""toulmin_build.py —— 把 toulmin_extract.py 的原始结果整理成可查询的 claim 库。

    python scripts/toulmin_build.py                # 归一化 + 实体链接 + 报表
    python scripts/toulmin_build.py --embed        # 额外算跨文献相似度（需要 bge-m3）

产出（toulmin\）
    claims.jsonl     每条 claim 一行（含 span、grounds、warrant、实体链接）
    claims.csv       扁平表，便于 Excel 查看
    stats.json       统计
    report.md        人类可读报告
    claim_vectors.npy / claim_ids.json   （--embed 时）
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

OUT = os.path.join(K.KB_ROOT, "toulmin")
RAW = os.path.join(OUT, "raw")
TYPES = {"observational", "mechanistic", "causal", "temporal", "spatial",
         "comparative", "methodological", "interpretive"}
MODS = {"asserted", "qualified", "hypothetical"}


def norm_text(s: str) -> str:
    s = re.sub(r"[^\w\s]", " ", (s or "").lower())
    return " ".join(s.split())


def ground_text(g) -> str:
    """LLM 偶尔把 grounds 写成字符串/嵌套列表，统一取文本。"""
    if isinstance(g, str):
        return g.strip()
    if isinstance(g, dict):
        return str(g.get("text") or g.get("evidence") or "").strip()
    if isinstance(g, (list, tuple)):
        return " ".join(x for x in (ground_text(i) for i in g) if x).strip()
    return ""


def as_dict_list(items, key="text") -> list[dict]:
    out = []
    for it in items or []:
        if isinstance(it, dict):
            out.append(it)
        elif isinstance(it, str) and it.strip():
            out.append({key: it.strip()})
        elif isinstance(it, (list, tuple)):
            s = " ".join(str(x) for x in it if isinstance(x, (str, int, float)))
            if s.strip():
                out.append({key: s.strip()})
    return out


def entity_names(items) -> list[str]:
    out = []
    for it in items or []:
        if isinstance(it, str):
            out.append(it.strip())
        elif isinstance(it, dict):
            nm = it.get("name") or it.get("entity") or it.get("text")
            if isinstance(nm, str) and nm.strip():
                out.append(nm.strip())
    return [x for x in out if x][:8]


def chunk_contents(doc, tok) -> list[str]:
    text = open(doc["md"], encoding="utf-8").read()
    return [c["content"] for c in K.split_markdown(text, tok, max_tokens=1200, target=950)]


def circular(ground: str, claim: str) -> bool:
    g, c = norm_text(ground), norm_text(claim)
    if not g or not c:
        return False
    if g in c and len(g) / max(1, len(c)) > 0.35:
        return True
    # 词汇重合率过高也算复述
    gs, cs = set(g.split()), set(c.split())
    return len(gs & cs) / max(1, len(gs)) > 0.85 and len(gs) < len(cs) * 0.8


def locate(text: str, needle: str):
    if not needle:
        return -1, -1
    i = text.find(needle)
    if i >= 0:
        return i, i + len(needle)
    frag = " ".join(needle.split())[:80]
    flat = " ".join(text.split())
    j = flat.find(frag)
    return (-1, -1) if j < 0 else (j, -1)


def load_entity_index():
    import csv as _csv
    path = os.path.join(K.KB_ROOT, "exports", "entities.csv")
    idx = {}
    if os.path.exists(path):
        for r in _csv.DictReader(open(path, encoding="utf-8-sig")):
            name = r["name"]
            idx[norm_text(name)] = {"name": name, "type": r["type"], "degree": int(r["degree"] or 0)}
    return idx


def recompute(claims, man):
    from collections import Counter
    per_doc = Counter(c["doc_id"] for c in claims)
    stats = {
        "claims": len(claims),
        "docs": len(per_doc),
        "per_doc": dict(per_doc.most_common()),
        "claim_type": dict(Counter(c["claim_type"] for c in claims).most_common()),
        "modality": dict(Counter(c["modality"] for c in claims).most_common()),
        "confidence": dict(Counter(c["confidence"] for c in claims).most_common()),
        "with_grounds": sum(1 for c in claims if c["grounds"]),
        "with_warrant": sum(1 for c in claims if c["warrant"]["text"]),
        "with_rebuttal": sum(1 for c in claims if c["rebuttals"]),
        "with_qualifier": sum(1 for c in claims if c["qualifiers"]),
        "grounds_total": sum(len(c["grounds"]) for c in claims),
        "linked_entities": sum(1 for c in claims for e in c["entities"] if e.get("graph")),
        "with_related": sum(1 for c in claims if c.get("related_claims")),
        "warrant_source_based": sum(1 for c in claims if (c.get("warrant") or {}).get("source_based")),
        "warrant_inferred": sum(1 for c in claims
                                if (c.get("warrant") or {}).get("text")
                                and not (c.get("warrant") or {}).get("source_based")),
        "warrant_missing": sum(1 for c in claims if not (c.get("warrant") or {}).get("text")),
        "grounds_all_located": sum(1 for c in claims if (c.get("quotable") or {}).get("grounds") == "all"),
        "grounds_partial": sum(1 for c in claims if (c.get("quotable") or {}).get("grounds") == "partial"),
    }
    json.dump(stats, open(os.path.join(OUT, "stats.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    lines = [f"# 图尔敏论证结构库（{stats['claims']} 条 claim / {stats['docs']} 篇）", "",
             "| 指标 | 数值 |", "|---|---|",
             f"| claim 总数 | {stats['claims']} |",
             f"| 覆盖文献 | {stats['docs']} / 47 |",
             f"| 带论据(grounds) | {stats['with_grounds']} ({stats['with_grounds']/max(1,stats['claims']):.0%}) |",
             f"| 有推理依据(warrant) | {stats['with_warrant']} |",
             f"| 有反驳(rebuttal) | {stats['with_rebuttal']} |",
             f"| 有限定语(qualifier) | {stats['with_qualifier']} |",
             f"| 论据条目 | {stats['grounds_total']} |",
             f"| 链接到图谱实体 | {stats['linked_entities']} 处 |",
             f"| 有跨文献相似 claim | {stats['with_related']} |",
             "", "## 类型 / 模态 / 可信度", "",
             f"- 类型: {stats['claim_type']}",
             f"- 模态: {stats['modality']}",
             f"- 可信度: {stats['confidence']}",
             "", "## claim 最多的文献", ""]
    for did, n in list(per_doc.most_common(12)):
        lines.append(f"- {did}  {n} 条  {man[did]['title'][:70]}")
    lines += ["", "## 示例（各类型取一条）", ""]
    shown = set()
    for c in claims:
        if c["claim_type"] in shown:
            continue
        shown.add(c["claim_type"])
        lines.append(f"- **[{c['claim_type']}/{c['modality']}]** {c['claim'][:220]}  ")
        lines.append(f"  —— 《{c['doc_title'][:60]}》 论据 {len(c['grounds'])} 条")
    open(os.path.join(OUT, "report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--embed", action="store_true")
    ap.add_argument("--embed-only", action="store_true",
                    help="不重建 claims.jsonl，只算相似度并刷新统计")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    args = ap.parse_args()

    cfg = K.KBConfig.from_env(args.env)
    man = {d["doc_id"]: d for d in K.load_manifest(cfg.manifest)["docs"]}

    if args.embed_only:
        claims = [json.loads(l) for l in open(os.path.join(OUT, "claims.jsonl"), encoding="utf-8")]
        if args.embed:
            asyncio.run(embed_claims(cfg, claims))
        st = recompute(claims, man)
        print(f"claims={st['claims']} grounds={st['grounds_total']} "
              f"with_grounds={st['with_grounds']} related={st['with_related']}")
        return

    tok = K.get_tokenizer()
    ent_idx = load_entity_index()
    print(f"实体索引: {len(ent_idx)} 个")

    claims_out = []
    per_doc = Counter()
    dropped = Counter()
    seen_keys = set()

    for fn in sorted(os.listdir(RAW)):
        if not fn.endswith(".jsonl"):
            continue
        doc_id = fn[:-6]
        doc = man.get(doc_id)
        if not doc:
            continue
        contents = chunk_contents(doc, tok)
        n = 0
        for line in open(os.path.join(RAW, fn), encoding="utf-8"):
            try:
                rec = json.loads(line)
            except Exception:
                continue
            idx = int(rec["chunk_id"].rsplit("-", 1)[-1])
            content = contents[idx] if idx < len(contents) else ""
            for i, c in enumerate(rec.get("claims") or []):
                text = (c.get("claim") or "").strip()
                if len(text) < 25:
                    dropped["too_short"] += 1
                    continue
                key = norm_text(text)[:100]
                if key in seen_keys:
                    dropped["dup_in_doc"] += 1
                    continue
                seen_keys.add(key)

                grounds = []
                for g in as_dict_list(c.get("grounds")):
                    gt = ground_text(g)
                    if not gt or circular(gt, text):
                        dropped["circular_ground"] += 1
                        continue
                    s, e = locate(content, gt)
                    grounds.append({"text": gt[:400],
                                    "evidence_type": g.get("evidence_type") or "text",
                                    "source": str(g.get("source") or "")[:160],
                                    "char_start": s, "char_end": e})

                start, end = locate(content, text)
                ents = []
                for name in entity_names(c.get("entities")):
                    hit = ent_idx.get(norm_text(name))
                    ents.append({"name": name, "graph": hit["name"] if hit else None,
                                 "type": hit["type"] if hit else None})

                warrant = c.get("warrant")
                if isinstance(warrant, str):
                    warrant = {"text": warrant, "explicit": False}
                warrant = warrant if isinstance(warrant, dict) else {}

                claim = {
                    "claim_id": f"{doc_id}-c{n + 1:04d}",
                    "doc_id": doc_id,
                    "doc_title": doc["title"],
                    "authors": doc.get("authors", ""),
                    "year": doc.get("year"),
                    "pdf": os.path.basename(doc.get("pdf", "")),
                    "chunk_id": rec["chunk_id"],
                    "section": rec.get("section", ""),
                    "claim": text,
                    "claim_type": c.get("claim_type") if c.get("claim_type") in TYPES else "interpretive",
                    "modality": c.get("modality") if c.get("modality") in MODS else "asserted",
                    "confidence": (c.get("confidence") or "B")[:1].upper(),
                    "qualifiers": [q for q in (c.get("qualifiers") or []) if isinstance(q, str)][:6],
                    "grounds": grounds,
                    "warrant": {
                        "text": str(warrant.get("text") or "").strip()[:500],
                        "source_based": bool(warrant.get("explicit", warrant.get("source_based", False))),
                        "span": None,
                    },
                    "backing": as_dict_list(c.get("backing"), key="citation")[:6],
                    "rebuttals": as_dict_list(c.get("rebuttals"))[:5],
                    "entities": ents,
                    "char_start": start,
                    "char_end": end,
                }
                claims_out.append(claim)
                n += 1
                per_doc[doc_id] += 1

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "claims.jsonl"), "w", encoding="utf-8") as f:
        for c in claims_out:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    flat = os.path.join(OUT, "claims.csv")
    with open(flat, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["claim_id", "year", "doc_id", "doc_title", "section", "claim_type",
                    "modality", "confidence", "n_grounds", "warrant_explicit",
                    "n_rebuttals", "n_qualifiers", "entities", "claim"])
        for c in claims_out:
            w.writerow([c["claim_id"], c["year"], c["doc_id"], c["doc_title"][:120],
                        c["section"][:80], c["claim_type"], c["modality"], c["confidence"],
                        len(c["grounds"]), c["warrant"]["explicit"], len(c["rebuttals"]),
                        len(c["qualifiers"]),
                        "; ".join(e.get("graph") or e["name"] for e in c["entities"])[:200],
                        c["claim"][:500]])

    stats = {
        "claims": len(claims_out),
        "docs": len(per_doc),
        "per_doc": dict(per_doc.most_common()),
        "claim_type": dict(Counter(c["claim_type"] for c in claims_out).most_common()),
        "modality": dict(Counter(c["modality"] for c in claims_out).most_common()),
        "confidence": dict(Counter(c["confidence"] for c in claims_out).most_common()),
        "with_grounds": sum(1 for c in claims_out if c["grounds"]),
        "with_warrant": sum(1 for c in claims_out if c["warrant"]["text"]),
        "with_rebuttal": sum(1 for c in claims_out if c["rebuttals"]),
        "with_qualifier": sum(1 for c in claims_out if c["qualifiers"]),
        "grounds_total": sum(len(c["grounds"]) for c in claims_out),
        "linked_entities": sum(1 for c in claims_out for e in c["entities"] if e["graph"]),
        "dropped": dict(dropped),
    }
    json.dump(stats, open(os.path.join(OUT, "stats.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    lines = [f"# 图尔敏论证结构库（{stats['claims']} 条 claim / {stats['docs']} 篇）", "",
             "| 指标 | 数值 |", "|---|---|",
             f"| claim 总数 | {stats['claims']} |",
             f"| 覆盖文献 | {stats['docs']} / 47 |",
             f"| 带论据(grounds) | {stats['with_grounds']} ({stats['with_grounds']/max(1,stats['claims']):.0%}) |",
             f"| 有推理依据(warrant) | {stats['with_warrant']} |",
             f"| 有反驳(rebuttal) | {stats['with_rebuttal']} |",
             f"| 有限定语(qualifier) | {stats['with_qualifier']} |",
             f"| 论据条目 | {stats['grounds_total']} |",
             f"| 链接到图谱实体 | {stats['linked_entities']} 处 |",
             "", "## 类型 / 模态 / 可信度", "",
             f"- 类型: {stats['claim_type']}",
             f"- 模态: {stats['modality']}",
             f"- 可信度: {stats['confidence']}",
             "", "## claim 最多的文献", ""]
    for did, n in list(per_doc.most_common(12)):
        lines.append(f"- {did}  {n} 条  {man[did]['title'][:70]}")
    lines += ["", "## 示例（各类型取一条）", ""]
    shown = set()
    for c in claims_out:
        if c["claim_type"] in shown:
            continue
        shown.add(c["claim_type"])
        lines.append(f"- **[{c['claim_type']}/{c['modality']}]** {c['claim'][:220]}  ")
        lines.append(f"  —— 《{c['doc_title'][:60]}》  论据 {len(c['grounds'])} 条")
    open(os.path.join(OUT, "report.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")

    print(f"claims={len(claims_out)}  docs={len(per_doc)}  "
          f"grounds={stats['grounds_total']}  linked_entities={stats['linked_entities']}")
    print("类型:", stats["claim_type"])
    print("丢弃:", stats["dropped"])
    print("输出:", OUT)

    if args.embed:
        asyncio.run(embed_claims(cfg, claims_out))


async def embed_claims(cfg: K.KBConfig, claims):
    import numpy as np
    emb = K.make_embedding_func(cfg)
    texts = [c["claim"] for c in claims]
    vecs = []
    B = 32
    for i in range(0, len(texts), B):
        v = await emb(texts[i:i + B])
        vecs.append(np.asarray(v, dtype=np.float32))
    M = np.vstack(vecs)
    np.save(os.path.join(OUT, "claim_vectors.npy"), M)
    json.dump([c["claim_id"] for c in claims],
              open(os.path.join(OUT, "claim_ids.json"), "w"), indent=0)

    # 跨文献相似 claim（不做 LLM 判定，只给候选）
    S = M @ M.T
    np.fill_diagonal(S, 0)
    related = defaultdict(list)
    for i, c in enumerate(claims):
        order = np.argsort(-S[i])[:40]
        for j in order:
            j = int(j)
            if claims[j]["doc_id"] == c["doc_id"]:
                continue
            if S[i, j] < 0.66:
                break
            related[c["claim_id"]].append(
                {"claim_id": claims[j]["claim_id"], "sim": round(float(S[i, j]), 3),
                 "doc_id": claims[j]["doc_id"]})
            if len(related[c["claim_id"]]) >= 3:
                break
    for c in claims:
        c["related_claims"] = related.get(c["claim_id"], [])
    with open(os.path.join(OUT, "claims.jsonl"), "w", encoding="utf-8") as f:
        for c in claims:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    n = sum(1 for c in claims if c["related_claims"])
    print(f"跨文献相似链接: {n} 条 claim 有候选")


if __name__ == "__main__":
    main()
