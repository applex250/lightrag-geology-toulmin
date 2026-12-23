# -*- coding: utf-8 -*-
"""judge_answers.py —— 用 opencode-go / deepseek-v4.1-flash 做盲评打分。

    python scripts/judge_answers.py --limit 6      # 先试 6 条
    python scripts/judge_answers.py                # 全部 240 条（断点续跑）
    python scripts/judge_answers.py --report-only  # 只重算汇总

每个答案独立评分（不告诉它属于哪个方案），三个维度 + 是否事实错误：
    correctness 正确性 / evidence 证据具体度 / coverage 覆盖度，各 1-5
结果写 bench/judge/judged.jsonl，汇总写 bench/judge/scores.csv 与 report_judge.md。
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import re
import sys
import time
import uuid
from collections import defaultdict
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BENCH = os.path.join(ROOT, "bench")
OUT = os.path.join(BENCH, "judge")
RAW = os.path.join(OUT, "judged.jsonl")
CONDS = ["C1_closed", "C2_rag", "C3_rag_kg", "C4_rag_kg_toulmin", "C5_rag_toulmin", "C6_oracle"]
NAMES = {"C1_closed": "C1 闭卷", "C2_rag": "C2 RAG", "C3_rag_kg": "C3 RAG+图谱",
         "C4_rag_kg_toulmin": "C4 RAG+图谱+图尔敏", "C5_rag_toulmin": "C5 RAG+图尔敏",
         "C6_oracle": "C6 Oracle"}

SYSTEM = """你是沉积学与地层学领域的资深审稿人，正在给一份问答系统的答案打分。

只依据【问题】【参考答案要点】【参考答案要点之外的事实清单】和【答案】判断，不要臆测答案没写的内容。

三个维度，各给 1-5 的整数：
- correctness 正确性：事实是否正确、是否与参考要点冲突。有明显事实错误给 1-2。
- evidence 证据：是否给出具体可核查的证据（地点、层位、沉积构造名称、数值、文献作者）。空泛笼统给 1-2。
- coverage 覆盖度：是否回答了问题的全部要求（例如"分别说明""各自的证据""有哪些"）。漏项给低分。

另外两个字段：
- wrong_fact：答案中是否存在至少一处明确的事实错误（true / false）。
- rationale：一句话说明给分或扣分的关键原因，不超过 40 个汉字。

评分锚点：1 = 错误或答非所问；3 = 方向正确但证据空泛或有遗漏；5 = 正确、证据具体、覆盖完整。

只输出 JSON，不要任何解释文字：
{"correctness": 3, "evidence": 2, "coverage": 3, "wrong_fact": false, "rationale": "..."}"""


def client():
    from openai import AsyncOpenAI
    auth = json.load(open(os.path.join(os.environ["USERPROFILE"], ".local", "share", "opencode",
                                       "auth.json"), encoding="utf-8"))
    key = (auth.get("opencode-go") or {}).get("key")
    if not key:
        raise SystemExit("auth.json 里没有 opencode-go 的 key")
    return AsyncOpenAI(base_url="https://opencode.ai/inference/go/openai/v1", api_key=key,
                       timeout=240,
                       default_headers={"x-opencode-session": f"ses_{uuid.uuid4().hex[:24]}"})


def build_prompt(q, answer):
    kps = "\n".join(f"- {k}" for k in q.get("key_points") or [])
    claims = "\n".join(f"- {c['claim'][:180]}" for c in q.get("gold_claim_texts") or [])
    docs = "；".join(f"{d['authors']} ({d['year']})" for d in q.get("gold_docs") or [])
    return (f"---问题---\n{q['question']}\n\n"
            f"---参考答案要点---\n{kps}\n\n"
            f"---参考要点之外的事实清单---\n{claims or '（无）'}\n\n"
            f"（以上内容出自：{docs}）\n\n"
            f"---答案---\n{answer[:6000]}\n\n"
            f"请按要求输出 JSON。")


def parse(txt: str):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (txt or "").strip())
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        t = m.group(0)
    try:
        o = json.loads(t)
    except Exception:
        try:
            from json_repair import repair_json
            o = repair_json(t, return_objects=True)
        except Exception:
            return None
    if not isinstance(o, dict) or "correctness" not in o:
        return None
    def clamp(v):
        try:
            return max(1, min(5, int(round(float(v)))))
        except Exception:
            return 3
    return {"correctness": clamp(o.get("correctness")),
            "evidence": clamp(o.get("evidence")),
            "coverage": clamp(o.get("coverage")),
            "wrong_fact": bool(o.get("wrong_fact")),
            "rationale": str(o.get("rationale") or "")[:120]}


async def run(args):
    os.makedirs(OUT, exist_ok=True)
    qs = {q["id"]: q for q in json.load(open(os.path.join(BENCH, "questions.json"),
                                             encoding="utf-8"))["questions"]}
    ans = json.load(open(os.path.join(BENCH, "runs", "answers.json"), encoding="utf-8"))

    # 补上 gold claim 原文，供判官参考
    claims = {c["claim_id"]: c for c in
              (json.loads(l) for l in open(os.path.join(ROOT, "toulmin", "claims.jsonl"), encoding="utf-8"))}
    man = {d["doc_id"]: d for d in
           json.load(open(os.path.join(ROOT, "manifest.json"), encoding="utf-8"))["docs"]}
    for q in qs.values():
        q["gold_claim_texts"] = [claims[c] for c in q["gold_claims"] if c in claims][:4]
        q["gold_docs"] = [{"id": d, "authors": man.get(d, {}).get("authors", d),
                           "year": man.get(d, {}).get("year", "")} for d in q["gold_docs"]]

    done = set()
    if os.path.exists(RAW):
        for line in open(RAW, encoding="utf-8"):
            try:
                d = json.loads(line)
                done.add((d["qid"], d["cond"]))
            except Exception:
                pass

    tasks = [(a["id"], c, a["conditions"].get(c)) for a in ans for c in CONDS
             if a["conditions"].get(c)]
    if args.only:
        ids = {x.strip() for x in args.only.split(",") if x.strip()}
        tasks = [t for t in tasks if t[0] in ids]
        done = {d for d in done if d[0] not in ids}
    todo = [t for t in tasks if (t[0], t[1]) not in done]
    if args.limit:
        todo = todo[: args.limit]
    print(f"总任务 {len(tasks)}，已完成 {len(done)}，本次 {len(todo)}")
    if args.report_only or not todo:
        return report()

    cl = client()
    sem = asyncio.Semaphore(args.concurrency)
    t0 = time.time()
    cnt = 0

    async def one(qid, cond, cc):
        nonlocal cnt
        q = qs[qid]
        prompt = build_prompt(q, cc.get("answer", ""))
        async with sem:
            res = None
            last_raw = ""
            for attempt, mt in enumerate((2500, 4000, 4000)):
                try:
                    r = await cl.chat.completions.create(
                        model="deepseek-v4.1-flash",
                        messages=[{"role": "system", "content": SYSTEM},
                                  {"role": "user", "content": prompt}],
                        temperature=0, max_tokens=mt)
                    last_raw = (r.choices[0].message.content or "")
                    res = parse(last_raw)
                    if res:
                        break
                    if last_raw.strip() == "":
                        await asyncio.sleep(1.5)
                except Exception as e:
                    last_raw = f"ERR {e!r}"[:200]
                    await asyncio.sleep(2 * (attempt + 1))
            if res is None:
                res = {"correctness": None, "evidence": None, "coverage": None,
                       "wrong_fact": None, "rationale": ("PARSE_FAIL: " + last_raw)[:160]}
                if cnt < 3:
                    print("  ! 解析失败，原始返回前 200 字：", last_raw[:200], flush=True)
        cnt += 1
        if cnt % 20 == 0:
            print(f"  {cnt}/{len(todo)}  {(time.time()-t0)/60:.1f} min", flush=True)
        with open(RAW, "a", encoding="utf-8") as f:
            f.write(json.dumps({"qid": qid, "cond": cond, "type": q["type"], **res},
                               ensure_ascii=False) + "\n")

    await asyncio.gather(*(one(*t) for t in todo))
    print(f"完成 {len(todo)} 条，用时 {(time.time()-t0)/60:.1f} 分钟")
    return report()


def report():
    rows = [json.loads(l) for l in open(RAW, encoding="utf-8")]
    ok = [r for r in rows if r.get("correctness")]
    print(f"有效评分 {len(ok)} / {len(rows)}")

    def agg(sel):
        n = len(sel)
        if not n:
            return None
        return {"n": n,
                "correct": round(sum(r["correctness"] for r in sel) / n, 2),
                "evidence": round(sum(r["evidence"] for r in sel) / n, 2),
                "coverage": round(sum(r["coverage"] for r in sel) / n, 2),
                "total": round(sum(r["correctness"] + r["evidence"] + r["coverage"] for r in sel) / n, 2),
                "wrong": round(sum(1 for r in sel if r["wrong_fact"]) / n, 2)}

    by_cond = {c: agg([r for r in ok if r["cond"] == c]) for c in CONDS}
    print(f"\n{'方案':<22}{'n':>4}{'正确':>7}{'证据':>7}{'覆盖':>7}{'合计':>7}{'事实错误率':>10}")
    for c in CONDS:
        a = by_cond[c]
        if not a:
            continue
        print(f"{NAMES[c]:<22}{a['n']:>4}{a['correct']:>7.2f}{a['evidence']:>7.2f}"
              f"{a['coverage']:>7.2f}{a['total']:>7.2f}{a['wrong']*100:>9.0f}%")

    print(f"\n{'题型':<6}" + "".join(f"{c.replace('_',' ')[:10]:>12}" for c in CONDS))
    for t in ("S1", "S2", "S3", "S4", "S5"):
        line = f"{t:<6}"
        for c in CONDS:
            a = agg([r for r in ok if r["cond"] == c and r["type"] == t])
            line += f"{(a['total'] if a else 0):>12.2f}"
        print(line)

    with open(os.path.join(OUT, "scores.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "type", "cond", "correctness", "evidence", "coverage", "wrong_fact", "rationale"])
        for r in sorted(ok, key=lambda x: (x["qid"], x["cond"])):
            w.writerow([r["qid"], r["type"], r["cond"], r["correctness"], r["evidence"],
                        r["coverage"], int(bool(r["wrong_fact"])), r["rationale"]])

    lines = ["# 判官评分（deepseek-v4.1-flash，盲评）", "",
             f"有效评分 {len(ok)} 条（{len({r['qid'] for r in ok})} 题 × 6 方案）。"
             "三个维度各 1–5：正确性 / 证据具体度 / 覆盖度；合计为三项之和（3–15）。", "",
             "## 总表", "",
             "| 方案 | n | 正确性 | 证据 | 覆盖 | 合计 | 事实错误率 |", "|---|---|---|---|---|---|---|"]
    for c in CONDS:
        a = by_cond[c]
        if not a:
            continue
        lines.append(f"| {NAMES[c]} | {a['n']} | {a['correct']:.2f} | {a['evidence']:.2f} | "
                     f"{a['coverage']:.2f} | **{a['total']:.2f}** | {a['wrong']*100:.0f}% |")
    lines += ["", "## 分题型（合计分）", "",
              "| 题型 | " + " | ".join(NAMES[c] for c in CONDS) + " |",
              "|---" * (len(CONDS) + 1) + "|"]
    for t in ("S1", "S2", "S3", "S4", "S5"):
        cells = []
        for c in CONDS:
            a = agg([r for r in ok if r["cond"] == c and r["type"] == t])
            cells.append(f"{a['total']:.2f}" if a else "-")
        lines.append(f"| {t} | " + " | ".join(cells) + " |")
    open(os.path.join(OUT, "report_judge.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"\n输出 {OUT}\\scores.csv 与 report_judge.md")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--concurrency", type=int, default=5)
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--only", default="", help="只评指定题目 id，逗号分隔")
    a = ap.parse_args()
    return asyncio.run(run(a))


if __name__ == "__main__":
    sys.exit(main())
