# -*- coding: utf-8 -*-
"""make_expert_pack.py —— 生成专家盲评包（三张表 + 盲法键 + 说明）。

    python scripts/make_expert_pack.py

产出 bench/expert/ 下：
    README_专家说明.md
    task1_question_rating.csv     40 题代表性评分
    task2_keypoint_check.csv      10 题的要点校验（必须/可选/错误）
    task2_missing_points.csv      10 题：还缺什么（自由填写）
    task3_blind_scoring.csv       10 题 × 6 方案，打乱并隐藏方案名
    blind_key.csv                 字母 → 方案 的对照（不要发给专家）
"""
from __future__ import annotations

import csv
import json
import os
import random
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BENCH = os.path.join(ROOT, "bench")
EXP = os.path.join(BENCH, "expert")
CONDS = ["C1_closed", "C2_rag", "C3_rag_kg", "C4_rag_kg_toulmin", "C5_rag_toulmin", "C6_oracle"]
LABELS = "ABCDEF"
SEED = 20261206
N_SAMPLE_Q = 10          # task2/task3 抽样的题目数
PER_TYPE = 2             # 每个题型抽几题


def load():
    qs = json.load(open(os.path.join(BENCH, "questions.json"), encoding="utf-8"))["questions"]
    ans = {a["id"]: a for a in json.load(open(os.path.join(BENCH, "runs", "answers.json"),
                                              encoding="utf-8"))}
    return qs, ans


def main():
    os.makedirs(EXP, exist_ok=True)
    rng = random.Random(SEED)
    qs, ans = load()

    # ---------- task1：40 题代表性 ----------
    with open(os.path.join(EXP, "task1_question_rating.csv"), "w", encoding="utf-8-sig",
              newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "type", "question", "representativeness_1to5",
                    "is_valid_question_Y/N", "comment"])
        for q in qs:
            w.writerow([q["id"], q["type"], q["question"], "", "", ""])

    # ---------- 抽样 10 题（每类 2 题） ----------
    sample = []
    for t in ("S1", "S2", "S3", "S4", "S5"):
        group = [q for q in qs if q["type"] == t]
        sample.extend(rng.sample(group, min(PER_TYPE, len(group))))
    sample.sort(key=lambda q: q["id"])

    # ---------- task2：要点校验 ----------
    with open(os.path.join(EXP, "task2_keypoint_check.csv"), "w", encoding="utf-8-sig",
              newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "type", "question", "kp_no", "key_point",
                    "verdict_必须/可选/错误"])
        for q in sample:
            for i, kp in enumerate(q.get("key_points") or [], 1):
                w.writerow([q["id"], q["type"], q["question"], i, kp, ""])

    with open(os.path.join(EXP, "task2_missing_points.csv"), "w", encoding="utf-8-sig",
              newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "type", "question", "missing_points_请补充缺失的要点"])
        for q in sample:
            w.writerow([q["id"], q["type"], q["question"], ""])

    # ---------- task3：盲评 ----------
    key_rows = []
    with open(os.path.join(EXP, "task3_blind_scoring.csv"), "w", encoding="utf-8-sig",
              newline="") as f:
        w = csv.writer(f)
        w.writerow(["expert_id", "qid", "type", "question", "answer_label", "answer_text",
                    "correctness_1to5", "evidence_1to5", "coverage_1to5",
                    "wrong_fact_Y/N", "note"])
        for q in sample:
            a = ans.get(q["id"], {})
            conds = [c for c in CONDS if (a.get("conditions") or {}).get(c)]
            order = conds[:]
            rng.shuffle(order)
            for label, cond in zip(LABELS, order):
                text = a["conditions"][cond].get("answer", "")
                w.writerow(["", q["id"], q["type"], q["question"], label, text,
                            "", "", "", "", ""])
                key_rows.append([q["id"], label, cond])

    with open(os.path.join(EXP, "blind_key.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "answer_label", "condition"])
        w.writerows(key_rows)

    # ---------- 说明 ----------
    readme = f"""# 专家评分材料说明（约 3 小时）

感谢帮忙。这是一项关于"地质文献问答系统"的评测，需要您以沉积学/地层学专业判断参与三件
独立的小任务。**不需要使用任何 AI 工具**，按您的专业经验判断即可。

## 背景（1 分钟）

我们从 47 篇沉积学/地层学文献中抽取主张与证据，构建了一个问答系统。现在要检验：
① 我们出的题是不是地学里真正困难的问题；② 参考答案要点对不对、全不全；
③ 不同方案的回答在地质上是否站得住。材料中的问题与答案均为中文，文献为英文。

## 任务 1：题目代表性（约 25 分钟）

文件：`task1_question_rating.csv`（40 行）

对每题判断两件事：
- `representativeness_1to5`：这个问题在沉积学/地层学里是否**真困难、真重要**？
  1 = 常识题，5 = 领域内确实棘手、需要综合多篇文献才能回答。
- `is_valid_question_Y/N`：题目本身是否成立（有无歧义、是否问错了对象）。
- `comment`：有问题时写一句原因，没问题留空。

## 任务 2：要点校验（约 35 分钟）

文件：`task2_keypoint_check.csv`（{len(sample)} 题，共若干行，每行一条参考要点）

我们先用机器生成了一组"参考答案要点"，需要您判定每条：
- `必须`：回答此题必须包含这条，缺了就算不完整；
- `可选`：正确但不是必需；
- `错误`：这条本身不对。

文件：`task2_missing_points.csv`：每题还**缺了哪些必须有的要点**，用一句话补充（1–3 条即可；
确实不缺就写"无"）。

## 任务 3：答案盲评（约 1.5–2 小时）

文件：`task3_blind_scoring.csv`（{len(sample)} 题 × 6 份答案，共 {len(sample)*6} 行）

同一题有 6 份来自不同方案的回答，**顺序已打乱，方案名已隐藏**（A–F）。请对每份独立打分：

| 维度 | 1 分 | 3 分 | 5 分 |
|---|---|---|---|
| `correctness_1to5` 正确性 | 核心事实错误 | 方向对但有错 | 正确 |
| `evidence_1to5` 证据 | 空泛、无出处 | 有证据但不够具体 | 具体可核查（地点/层位/构造/数值） |
| `coverage_1to5` 覆盖 | 答非所问 | 有遗漏 | 覆盖问题全部要求 |

`wrong_fact_Y/N`：答案里是否有**至少一处明确的地质事实错误**（如有，请在 note 里写一句）。

> 请对每份答案独立判断，不要横向比较；同一题内部顺序与方案无关。
> 不必追求打分分布均匀，按您的真实判断即可。

## 两种填写方式（任选其一）

**方式一：网页版（推荐）**
双击 `site/index.html`（或运行 `open-expert.cmd`），在浏览器里直接打分：
- 三个任务分三个标签页，进度实时显示；
- 评分自动保存在本机浏览器，关掉再打开不丢；
- 填完点"导出全部 CSV"，会下载 4 个文件，文件名与下面完全一致，直接发回即可。

**方式二：Excel**
直接填上面提到的 4 个 CSV（保持列名不变）。

## 返回

把三个 CSV 填好后发回即可（保持文件名与列名不变）。若某行不确定，留空并写 note。

## 隐私与用途

评分仅用于学术论文的方法学检验；您的姓名不会出现在稿件中（如需致谢会另行征求同意）。
"""
    open(os.path.join(EXP, "README_专家说明.md"), "w", encoding="utf-8").write(readme)

    print(f"抽样题目: {[q['id'] for q in sample]}")
    print(f"task1 行数: {len(qs)}")
    print(f"task2 要点行数: {sum(len(q.get('key_points') or []) for q in sample)}")
    print(f"task3 答案行数: {len(key_rows)}")
    print(f"输出目录: {EXP}")


if __name__ == "__main__":
    main()
