# -*- coding: utf-8 -*-
"""make_expert_site.py —— 把专家评分包打包成静态网站的数据文件。

    python scripts/make_expert_site.py

产出 bench/expert/site/data.js（index.html 直接引用，可离线双击打开）
数据里**只有题目、要点、答案文本**，不含方案名、不含判官分、不含盲法对照。
"""
import csv
import json
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EXP = os.path.join(ROOT, "bench", "expert")
SITE = os.path.join(EXP, "site")


def read_csv(name):
    with open(os.path.join(EXP, name), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    os.makedirs(SITE, exist_ok=True)
    t1 = read_csv("task1_question_rating.csv")
    t2 = read_csv("task2_keypoint_check.csv")
    t2m = read_csv("task2_missing_points.csv")
    t3 = read_csv("task3_blind_scoring.csv")
    key = {(r["qid"], r["answer_label"]): r["condition"]
           for r in read_csv("blind_key.csv")}

    # 题目元信息
    qmeta = {}
    for r in t1:
        qmeta[r["qid"]] = {"type": r["type"], "question": r["question"]}

    task1 = [{"qid": r["qid"], "type": r["type"], "question": r["question"]} for r in t1]

    # task2：按题聚合要点
    t2map = {}
    for r in t2:
        t2map.setdefault(r["qid"], {"qid": r["qid"], "type": r["type"],
                                    "question": r["question"], "key_points": []})
        t2map[r["qid"]]["key_points"].append({"no": int(r["kp_no"]), "text": r["key_point"]})
    missing = {r["qid"]: r["qid"] for r in t2m}
    task2 = [t2map[q] for q in missing if q in t2map]

    # task3：按题聚合答案，保留标签顺序
    t3map = {}
    for r in t3:
        t3map.setdefault(r["qid"], {"qid": r["qid"], "type": r["type"],
                                    "question": r["question"], "answers": []})
        t3map[r["qid"]]["answers"].append({"label": r["answer_label"],
                                           "text": r["answer_text"]})
    task3 = [t3map[q] for q in sorted(t3map)]

    # 安全校验：data.js 里不能出现方案名
    blob = json.dumps({"task1": task1, "task2": task2, "task3": task3}, ensure_ascii=False)
    for cond in set(key.values()):
        if cond in blob:
            raise SystemExit(f"数据里泄漏了方案名 {cond}")

    js = "const EXP_DATA = " + blob + ";\n"
    open(os.path.join(SITE, "data.js"), "w", encoding="utf-8", newline="\n").write(js)
    print(f"task1={len(task1)} task2={len(task2)} task3={len(task3)} "
          f"answers={sum(len(q['answers']) for q in task3)} -> {os.path.join(SITE, 'data.js')} "
          f"({len(js)/1024:.0f} KB)")


if __name__ == "__main__":
    main()
