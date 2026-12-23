# -*- coding: utf-8 -*-
"""build_site.py —— 把 40 题 × 6 条件的答案打包成静态评分网站的数据文件。

    python scripts/build_site.py
产出 bench/site/data.js（index.html 直接引用，file:// 可打开）
"""
import json
import os, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BENCH = os.path.join(ROOT, "bench")
SITE = os.path.join(BENCH, "site")
CONDS = ["C1_closed", "C2_rag", "C3_rag_kg", "C4_rag_kg_toulmin", "C5_rag_toulmin", "C6_oracle"]
LABEL = {
    "C1_closed": "C1 闭卷（无材料）",
    "C2_rag": "C2 RAG（仅文本块）",
    "C3_rag_kg": "C3 RAG + 知识图谱",
    "C4_rag_kg_toulmin": "C4 RAG + 图谱 + 图尔敏",
    "C5_rag_toulmin": "C5 RAG + 图尔敏",
    "C6_oracle": "C6 Oracle（金证据）",
}

CHUNK_RE = re.compile(r"^\[(\d{1,2})\] \((.*?)\)\n(.*?)(?=\n\n\[\d{1,2}\] \(|\n\n===|\Z)",
                      re.S | re.M)
CLAIM_RE = re.compile(r"^\[([0-9a-f]{16}-c\d{4})\] (.*?)\n(.*?)(?=\n\n\[[0-9a-f]{16}-c\d{4}\]|\n\n===|\Z)",
                      re.S | re.M)


def parse_cites(ctx: str):
    """从上下文中抽出 [n] 原文块 与 [claim_id] 主张，返回解析表。"""
    chunks, claims = {}, {}
    for m in CHUNK_RE.finditer(ctx or ""):
        num, path, body = m.group(1), m.group(2), m.group(3)
        title = ""
        t = re.search(r"^\[(.+?)\]", body.strip())
        if t:
            title = t.group(1)
        else:
            title = os.path.basename(path).replace(".pdf", "")
        chunks[num] = {"file": os.path.basename(path)[:90], "title": title[:80],
                       "preview": re.sub(r"\s+", " ", body).strip()[:220]}
    for m in CLAIM_RE.finditer(ctx or ""):
        cid, head, rest = m.group(1), m.group(2), m.group(3)
        src = re.search(r"出处: (.+)", rest)
        claims[cid] = {"text": head.strip()[:240],
                       "source": (src.group(1).strip() if src else "")[:100]}
    return chunks, claims


def used_markers(ans: str, chunks: dict, claims: dict):
    nums = sorted({int(x) for x in re.findall(r"\[(\d{1,2})\]", ans)})
    cids = sorted(set(re.findall(r"\[([0-9a-f]{16}-c\d{4})\]", ans)))
    pseudo = sorted(set(re.findall(r"\[C(\d+)\]", ans)))
    return nums, cids, pseudo


def resolve_pseudo(digits: str, claims: dict):
    """[C0006] 这类简写：按末四位去上下文里的 claim 里匹配。"""
    d = digits.zfill(4)
    hits = [cid for cid in claims if cid.endswith(f"-c{d}")]
    if len(hits) == 1:
        return hits[0], "shorthand"
    return None, ("ambiguous" if hits else "fabricated")




def main():
    os.makedirs(SITE, exist_ok=True)
    qs = json.load(open(os.path.join(BENCH, "questions.json"), encoding="utf-8"))["questions"]
    ans = {r["id"]: r for r in json.load(open(os.path.join(BENCH, "runs", "answers.json"),
                                              encoding="utf-8"))}
    scores = json.load(open(os.path.join(BENCH, "runs", "scores.json"), encoding="utf-8"))["rows"]
    smap = {(r["qid"], r["cond"]): r for r in scores}
    jpath = os.path.join(BENCH, "judge", "judged.jsonl")
    jmap = {}
    if os.path.exists(jpath):
        for line in open(jpath, encoding="utf-8"):
            try:
                r = json.loads(line)
                jmap[(r["qid"], r["cond"])] = r
            except Exception:
                pass
    man = {d["doc_id"]: d for d in json.load(open(os.path.join(ROOT, "manifest.json"),
                                                  encoding="utf-8"))["docs"]}

    out = []
    for q in qs:
        a = ans.get(q["id"], {})
        rec = {
            "id": q["id"], "type": q["type"], "question": q["question"],
            "key_points": q.get("key_points") or [],
            "gold_docs": [{"id": d, "title": man.get(d, {}).get("title", d),
                           "authors": man.get(d, {}).get("authors", ""),
                           "year": man.get(d, {}).get("year", "")} for d in q["gold_docs"]],
            "gold_claims": q["gold_claims"],
            "answers": [],
        }
        for c in CONDS:
            cc = (a.get("conditions") or {}).get(c)
            if not cc:
                continue
            m = smap.get((q["id"], c), {})
            ctx = cc.get("ctx_text") or ""
            chunks, cclaims = parse_cites(ctx)
            nums, cids, pseudo = used_markers(cc.get("answer", ""), chunks, cclaims)
            cites = []
            for n in nums:
                info = chunks.get(str(n))
                cites.append({"kind": "chunk", "mark": f"[{n}]",
                              "resolved": bool(info),
                              "title": (info or {}).get("title", ""),
                              "file": (info or {}).get("file", ""),
                              "preview": (info or {}).get("preview", "")})
            for cid in cids:
                info = cclaims.get(cid)
                cites.append({"kind": "claim", "mark": f"[{cid}]",
                              "resolved": bool(info),
                              "title": (info or {}).get("source", ""),
                              "file": "",
                              "preview": (info or {}).get("text", "")})
            for pm in pseudo:
                cid, state = resolve_pseudo(pm, cclaims)
                info = cclaims.get(cid) if cid else None
                cite = {"kind": "shorthand", "mark": f"[C{pm}]", "resolved": bool(info),
                        "title": (info or {}).get("source", ""), "file": "",
                        "preview": (info or {}).get("text", "")}
                if not info:
                    cite["title"] = ("上下文里有多条 claim 末四位相同，无法唯一定位"
                                     if state == "ambiguous" else "上下文里没有这条主张，属模型自造")
                cites.append(cite)
            rec["answers"].append({
                "cond": c, "label": LABEL[c],
                "text": cc.get("answer", ""),
                "chars": cc.get("chars", len(cc.get("answer", ""))),
                "secs": cc.get("secs"),
                "kp_cov": m.get("kp_cov"), "claim_cov": m.get("claim_cov"),
                "grounded": m.get("grounded"),
                "cites": cites,
                "judge": ({k: jmap[(q["id"], c)].get(k) for k in
                           ("correctness", "evidence", "coverage", "wrong_fact", "rationale")}
                          if (q["id"], c) in jmap else None),
            })
        out.append(rec)

    data = {"generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
            "conditions": [{"id": c, "label": LABEL[c]} for c in CONDS],
            "questions": out}
    js = "const EVAL_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n"
    path = os.path.join(SITE, "data.js")
    open(path, "w", encoding="utf-8", newline="\n").write(js)
    print(f"{len(out)} 题 -> {path}  ({len(js)/1024:.0f} KB)")


if __name__ == "__main__":
    main()
