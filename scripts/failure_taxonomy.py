# -*- coding: utf-8 -*-
"""failure_taxonomy.py —— 用判官理由做失败分类的第一遍（规则/关键词），产出频次表。

    python scripts/failure_taxonomy.py

这只作为给专家编码的起点，不是最终结论。
"""
import json
import os
import re
from collections import Counter, defaultdict
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BENCH = os.path.join(ROOT, "bench")
CONDS = ["C1_closed", "C2_rag", "C3_rag_kg", "C4_rag_kg_toulmin", "C5_rag_toulmin", "C6_oracle"]

# 规则：命中哪个类别就记哪个（多标签）
RULES = [
    ("observation_interpretation", r"(观测|推断|混淆|描述与解释|把.*当成.*解释|未区分)"),
    ("omission", r"(遗漏|未提及|漏掉|缺少|未覆盖|未说明|不完整|不全)"),
    ("factual_error", r"(错误|误把|误认为|说成|张冠李戴|不符|与参考相反|与事实相反|矛盾)"),
    ("terminology", r"(术语|命名|概念|定义|混淆了.*与.*|名实)"),
    ("evidence_weak", r"(空泛|笼统|无具体|证据不足|缺少证据|未给出|没有出处|泛泛|不够具体)"),
    ("citation", r"(引用|编号|标注|出处|文献号|无法核对)"),
    ("off_topic", r"(答非所问|偏题|无关|跑题|未回答问题)"),
]


def classify(text):
    hits = [k for k, pat in RULES if re.search(pat, text or "")]
    return hits or ["other"]


def main():
    rows = [json.loads(l) for l in open(os.path.join(BENCH, "judge", "judged.jsonl"),
                                        encoding="utf-8")]
    rows = [r for r in rows if r.get("correctness")]
    print(f"样本 {len(rows)} 条")

    by_cond = defaultdict(Counter)
    examples = defaultdict(list)
    for r in rows:
        cats = classify(r.get("rationale", ""))
        for c in cats:
            by_cond[r["cond"]][c] += 1
            if len(examples[c]) < 3:
                examples[c].append((r["cond"], r.get("rationale", "")[:70]))

    cats = [k for k, _ in RULES] + ["other"]
    print("\n按条件的失败类型计数（多标签）：")
    print(f"{'类型':<28}" + "".join(f"{c.split('_')[0]:>7}" for c in CONDS))
    for c in cats:
        line = f"{c:<28}"
        for cond in CONDS:
            line += f"{by_cond[cond].get(c, 0):>7}"
        print(line)

    print("\n各类示例：")
    for c in cats:
        if examples[c]:
            print(f"\n[{c}]")
            for cond, ex in examples[c][:2]:
                print(f"   {cond[:10]}: {ex}")

    out = {"n": len(rows),
           "counts": {c: dict(by_cond[c]) for c in CONDS},
           "rules": [{"name": k, "pattern": v} for k, v in RULES]}
    json.dump(out, open(os.path.join(BENCH, "audit", "failure_taxonomy_rules.json"), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n-> bench/audit/failure_taxonomy_rules.json")


if __name__ == "__main__":
    os.makedirs(os.path.join(BENCH, "audit"), exist_ok=True)
    main()
