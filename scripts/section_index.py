# -*- coding: utf-8 -*-
"""section_index.py —— 生成全库“分节索引”，用于核对描述/解释分节结构。

    python scripts/section_index.py
    python scripts/section_index.py --min-chars 200

输出（analysis/）
    sections.csv        每节一行：doc_id, 标题, 年份, 层级, 章节名, 分类, 字符数, token, 开头摘录
    sections_summary.md 每篇文献的分节统计 + 全库分类分布 + 疑似结构异常清单

分类规则（按章节名关键词，宁缺毋滥）
    description    Description / Observations / Facies (description) / 描述 …
    interpretation Interpretation / Discussion / Implications / 解释 …
    methods        Method(s) / Methodology / Materials
    results        Results / Findings
    intro          Introduction / Background / Geological setting / Previous work
    conclusion     Conclusion(s) / Summary / Outlook
    abstract       Abstract / Graphical abstract
    other          其余
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

HEAD_RE = re.compile(r"^(#{2,4})\s+(.*\S)\s*$")

RULES = [
    ("description", r"\bdescript|observations?\b|观察|描述|record of|facies (?:analysis|description)|lithofacies"),
    ("interpretation", r"interpret|discussion|implicat|significance|palaeoenvironment|paleoenvironment|解释|讨论"),
    ("methods", r"\bmethod|materials?|approach|methodolog|techniques?\b"),
    ("results", r"\bresults?\b|\bfindings?\b"),
    ("intro", r"introduction|background|geological setting|regional setting|previous work|study area|introduction and"),
    ("conclusion", r"conclusion|summary|outlook|final remarks|concluding"),
    ("abstract", r"abstract"),
]
RULES = [(k, re.compile(p, re.I)) for k, p in RULES]


def classify(heading: str) -> str:
    for kind, rx in RULES:
        if rx.search(heading):
            return kind
    return "other"


def sections_of(text: str) -> list[dict]:
    out, cur = [], None
    stack: list[tuple[int, str]] = []  # (level, kind)，用于子节继承父节分类
    for line in text.splitlines():
        m = HEAD_RE.match(line)
        if m:
            if cur:
                out.append(cur)
            level = len(m.group(1))
            heading = m.group(2).strip()
            kind = classify(heading)
            while stack and stack[-1][0] >= level:
                stack.pop()
            if kind == "other" and stack:
                parent_kind = next((k for _lv, k in reversed(stack) if k != "other"), "other")
                kind = parent_kind
            stack.append((level, kind))
            cur = {"level": level, "heading": heading, "body": [], "tokens": 0, "kind": kind}
        elif cur is not None:
            cur["body"].append(line)
    if cur:
        out.append(cur)
    for s in out:
        body = "\n".join(s["body"]).strip()
        s["chars"] = len(body)
        s["preview"] = " ".join(body.split())[:180]
        s["tokens"] = int(s["chars"] / 4)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="生成分节索引")
    ap.add_argument("--manifest", default=os.path.join(K.KB_ROOT, "manifest.json"))
    ap.add_argument("--out", default=os.path.join(K.KB_ROOT, "analysis"))
    ap.add_argument("--min-chars", type=int, default=0, help="小于该字符数的节不写入 CSV")
    args = ap.parse_args()

    man = json.load(open(args.manifest, encoding="utf-8"))
    os.makedirs(args.out, exist_ok=True)
    rows = []
    per_doc = []
    kind_total = Counter()
    kind_chars = Counter()

    for d in man["docs"]:
        text = open(d["md"], encoding="utf-8").read()
        secs = sections_of(text)
        counts = Counter(s["kind"] for s in secs)
        per_doc.append({"doc_id": d["doc_id"], "title": d["title"], "year": d.get("year"),
                        "sections": len(secs), **{f"n_{k}": counts.get(k, 0) for k, _ in RULES},
                        "n_other": counts.get("other", 0),
                        "chars": sum(s["chars"] for s in secs)})
        for i, s in enumerate(secs, 1):
            kind_total[s["kind"]] += 1
            kind_chars[s["kind"]] += s["chars"]
            if s["chars"] < args.min_chars:
                continue
            rows.append({
                "doc_id": d["doc_id"], "doc_title": d["title"], "year": d.get("year") or "",
                "index": i, "level": s["level"], "heading": s["heading"], "kind": s["kind"],
                "chars": s["chars"], "tokens_est": s["tokens"], "preview": s["preview"],
            })

    csv_path = os.path.join(args.out, "sections.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    total = sum(kind_total.values())
    lines = [f"# 分节索引摘要（{man['count']} 篇 / {total} 节）", "",
             "## 全库分类分布", "", "| 分类 | 节数 | 占比 | 字符数 |", "|---|---|---|---|"]
    for k, n in kind_total.most_common():
        lines.append(f"| {k} | {n} | {n / total:.1%} | {kind_chars[k]:,} |")
    lines += ["", "## 每篇分节统计", "",
              "| doc_id | 年份 | 节数 | desc | interp | method | result | intro | concl | other | 标题 |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(per_doc, key=lambda x: -(x["n_description"] + x["n_interpretation"])):
        lines.append(f"| {r['doc_id']} | {r['year']} | {r['sections']} | {r['n_description']} | "
                     f"{r['n_interpretation']} | {r['n_methods']} | {r['n_results']} | "
                     f"{r['n_intro']} | {r['n_conclusion']} | {r['n_other']} | {r['title'][:60]} |")

    weak = [r for r in per_doc if r["n_description"] + r["n_interpretation"] <= 1]
    lines += ["", f"## 描述/解释分节偏少的文献（<=1 节）：{len(weak)} 篇", ""]
    for r in weak:
        lines.append(f"- {r['doc_id']} 《{r['title'][:70]}》 节数={r['sections']}")
    md_path = os.path.join(args.out, "sections_summary.md")
    open(md_path, "w", encoding="utf-8").write("\n".join(lines) + "\n")

    print(f"节数总计 {total}（{man['count']} 篇）")
    print("分类分布:", dict(kind_total.most_common()))
    print("CSV :", csv_path)
    print("摘要:", md_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
