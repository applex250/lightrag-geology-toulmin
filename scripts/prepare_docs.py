# -*- coding: utf-8 -*-
"""prepare_docs.py —— 把 MinerU 解析结果整理成 LightRAG 可直接摄入的 Markdown 文献库。

输入
    E:\\RAGK\\build\\mineru\\<doc_id>\\full.md   MinerU(云端 vlm) 逐篇解析结果
    E:\\RAGK\\build\\mineru\\manifest.json       doc_id -> 原始 PDF 文件名

输出
    E:\\RAGK\\ragkb\\docs\\<doc_id>.md           清洗后的正文（H1=标题，H2+=章节）
    E:\\RAGK\\ragkb\\manifest.json              每篇文献的元数据 + 规模统计
    E:\\RAGK\\ragkb\\report_prepare.txt          预处理报告

清洗规则
    1. 删除图片占位行 ![](images/xxx.jpg)，保留图注文字（FIGURE n | ...）
    2. <table> HTML 转 Markdown 管道表（colspan 展开；失败则退化为纯文本行）
    3. 丢弃 References / 致谢 / 基金 / 数据可用性 / 利益冲突等章节
    4. 丢弃跨页重复的页眉页脚（同一行出现 >3 次且 <120 字符）
    5. 丢弃期刊社论样板句（OPEN ACCESS / Edited by / Copyright © 等）
    6. 连字、软连字符、多余空白规范化
    7. 生成 H1 标题 + 一行引用信息（作者/年份/期刊/DOI）
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import unicodedata
from html.parser import HTMLParser

ROOT = os.environ.get("RAGK_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MD_ROOT = os.path.join(ROOT, "build", "mineru")
DEFAULT_OUT = os.path.join(ROOT, "ragkb")

# ---------------------------------------------------------------- 文本规范化
LIGATURES = {
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi",
    "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st", "\u00ad": "",
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "–", "\u2014": "—",
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
}


def normalize_text(s: str) -> str:
    for k, v in LIGATURES.items():
        if k in s:
            s = s.replace(k, v)
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("\u00a0", " ").replace("\u2002", " ").replace("\u2003", " ")
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"(\w)-\n(\w)", r"\1\2", s)  # 行末连字符粘连
    return s


# ---------------------------------------------------------------- HTML 表格
class _TableParser(HTMLParser):
    """极简 <table> 解析：按行收集单元格，colspan 展开，rowspan 占位。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._colspan = 1

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th"):
            self._cell = []
            try:
                self._colspan = max(1, int(a.get("colspan", 1)))
            except Exception:
                self._colspan = 1
            if tag == "th" and self._row is not None and not self._row:
                pass
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            txt = re.sub(r"\s+", " ", "".join(self._cell)).strip()
            self._row.append(txt)
            for _ in range(self._colspan - 1):
                self._row.append("")
            self._cell = None
            self._colspan = 1
        elif tag == "tr" and self._row is not None:
            if any(c for c in self._row):
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def html_table_to_md(table_html: str) -> str:
    p = _TableParser()
    try:
        p.feed(table_html)
    except Exception:
        return ""
    rows = [r for r in p.rows if any(c.strip() for c in r)]
    if len(rows) < 2:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    def cell(x: str) -> str:
        x = strip_inline_tags(x)
        x = unicodedata.normalize("NFKC", x).replace("|", "\\|").strip()
        return x or " "
    out = ["| " + " | ".join(cell(c) for c in rows[0]) + " |",
           "| " + " | ".join("---" for _ in range(width)) + " |"]
    for r in rows[1:]:
        out.append("| " + " | ".join(cell(c) for c in r) + " |")
    return "\n".join(out)


TABLE_RE = re.compile(r"<table\b.*?</table>", re.S | re.I)
INLINE_TAG_RE = re.compile(r"</?(?:sub|sup|span|b|i|em|strong|u|font)\b[^>]*>", re.I)


def strip_inline_tags(s: str) -> str:
    if "<" not in s:
        return s
    s = INLINE_TAG_RE.sub("", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s


def convert_tables(text: str) -> tuple[str, int, int]:
    stats = {"ok": 0, "fail": 0}

    def repl(m):
        md = html_table_to_md(m.group(0))
        if md:
            stats["ok"] += 1
            return "\n\n" + md + "\n\n"
        stats["fail"] += 1
        return "\n"  # 转换失败直接丢弃，避免把 <td> 噪声喂给抽取模型

    return TABLE_RE.sub(repl, text), stats["ok"], stats["fail"]


# ---------------------------------------------------------------- 章节解析
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")

DROP_SECTION_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?"  # 可选的章节编号
    r"(references?|bibliography|literature cited|works cited|references? cited|"
    r"reference cited|references? and notes|"
    r"acknowledge?ments?|acknowledgements?|funding|financial support|"
    r"data availability(?: statement)?|availability of data|"
    r"supplementary material|supplementary data|"
    r"conflict(?:s)? of interest|competing interests?|declaration of competing interest|"
    r"author contributions?|authors'? contributions?|credits?|"
    r"table of contents|contents|list of figures|list of tables|dedication|"
    r"article ?info|abstractgraphical|graphical abstract|highlights?|"
    r"keywords?|abbreviations?|nomenclature|"
    r"ethics statement|publisher'?s note|erratum)$",
    re.I,
)

LETTER_SPACED_RE = re.compile(r"^(?:[A-Za-z]\s+){2,}[A-Za-z]$")


def normalize_heading(h: str) -> str:
    """'a r t i c l e i n f o' -> 'articleinfo'；'a b s t r a c t' -> 'abstract'。"""
    h = h.strip()
    if LETTER_SPACED_RE.match(h):
        return "".join(h.split())
    return h

# 期刊/出版商样板句（整行匹配即删除）
BOILERPLATE_RE = re.compile(
    r"^(?:open access|accepted manuscript|article in press|in press|preprint|"
    r"edited by[:\s].*|reviewed by[:\s].*|\*?correspondence[:\s].*|"
    r"specialty section[:\s].*|received[:\s].*accepted[:\s].*published[:\s].*|"
    r"received[:\s].*|accepted[:\s].*|"
    r"citation[:\s].*|copyright\s*©.*|published by .*|frontiers in .*|"
    r"downloaded from .*|to access the most recent version.*|"
    r"please cite this article as.*|"
    r"science editor[:\s].*|associate editor[:\s].*|handling editor[:\s].*|"
    r"manuscript received.*|revised manuscript received.*|manuscript accepted.*|"
    r"printed in the (?:usa|u\.s\.a\.).*|"
    r"https?://(?:dx\.)?doi\.org/\S+|"
    r"all claims expressed in this article.*|the remaining authors declare.*|"
    r"the authors declare (?:that )?(?:no|the).*|"
    r"this is an open[- ]access article.*|"
    r"keywords?[:\s].*|article history[:\s].*|"
    r"pii[:\s].*|reference[:\s].*|to appear in[:\s].*|"
    r"(?:revised|accepted|received)\s+date[:\s].*|available online.*|"
    r"journal homepage.*|elsevier.*|"
    r"this is a pdf file of an unedited manuscript.*|"
    r"©\s*\d{4}.*|"
    r"table \d+\s*\|.*|figure \d+\s*\|.*|\d{1,4})$",
    re.I,
)


def parse_sections(text: str) -> list[dict]:
    """把 Markdown 拆成 [{level, title, lines}]，H1 之前的正文放进 preamble。"""
    sections: list[dict] = [{"level": 0, "title": "", "lines": []}]
    for line in text.splitlines():
        m = HEADING_RE.match(line)
        if m:
            sections.append({"level": len(m.group(1)), "title": m.group(2).strip(), "lines": []})
        else:
            sections[-1]["lines"].append(line)
    return sections


def clean_sections(sections: list[dict]) -> tuple[list[dict], dict]:
    """丢弃参考文献及其后所有内容、致谢/基金/目录等章节，以及反复出现的页眉式标题。

    - 标题做“字母被拆开”归一（Elsevier 的 a r t i c l e i n f o）
    - 同一标题在文内出现 >=4 次：视为页眉而非章节，删标题但把正文并入上一节
    """
    from collections import Counter

    counts = Counter(normalize_heading(s["title"]).lower()
                     for s in sections if s["title"])
    body_chars: Counter = Counter()
    for s in sections:
        if s["title"]:
            body_chars[normalize_heading(s["title"]).lower()] += sum(len(l) for l in s["lines"])

    def is_page_header(title: str) -> bool:
        """同一标题多次出现且几乎不带正文 -> 页眉式伪标题。"""
        k = title.lower()
        return counts[k] >= 4 and body_chars[k] / max(1, counts[k]) < 300
    kept: list[dict] = []
    dropped: list[str] = []
    for sec in sections:
        title = normalize_heading(sec["title"])
        sec["title"] = title
        if title and (BOILERPLATE_RE.match(title.strip()) or DROP_SECTION_RE.match(title.strip())):
            dropped.append(title)
            if re.match(r"^(?:\d+(?:\.\d+)*\.?\s+)?(references?|bibliography|"
                        r"literature cited|works cited|references cited)$", title.strip(), re.I):
                break  # 参考文献一般是文末，其后全部丢弃
            # 被删章节的正文并入上一节，避免丢内容
            if kept and any(l.strip() for l in sec["lines"]):
                kept[-1]["lines"].extend(sec["lines"])
            continue
        if title and is_page_header(title):
            dropped.append(title)
            if kept and any(l.strip() for l in sec["lines"]):
                kept[-1]["lines"].extend(sec["lines"])
            continue
        kept.append(sec)
    return kept, {"dropped_sections": dropped}


def strip_running_headers(lines: list[str], min_count: int = 4, max_len: int = 120) -> tuple[list[str], list[str]]:
    counts: dict[str, int] = {}
    norm = {}
    for ln in lines:
        s = ln.strip()
        if not s or len(s) > max_len or HEADING_RE.match(s):
            continue
        key = re.sub(r"\d+", "#", s).lower()
        counts[key] = counts.get(key, 0) + 1
        norm.setdefault(key, s)
    repeated = {k for k, c in counts.items() if c >= min_count}
    out, removed = [], []
    for ln in lines:
        s = ln.strip()
        key = re.sub(r"\d+", "#", s).lower() if s and len(s) <= max_len else None
        if key in repeated:
            removed.append(s)
            continue
        out.append(ln)
    return out, removed


def clean_body(lines: list[str]) -> tuple[list[str], dict]:
    text = "\n".join(lines)
    text, tables_ok, tables_fail = convert_tables(text)
    lines = []
    for ln in text.splitlines():
        s = strip_inline_tags(ln.rstrip())
        # 图片占位行
        if re.fullmatch(r"!\[[^\]]*\]\([^)]*\)", s.strip()):
            continue
        if BOILERPLATE_RE.match(s.strip()):
            continue
        lines.append(s)
    lines, removed = strip_running_headers(lines)
    lines = wrap_long_lines(lines)
    # 压缩空行
    out, blank = [], 0
    for ln in lines:
        if not ln.strip():
            blank += 1
            if blank <= 1:
                out.append("")
        else:
            blank = 0
            out.append(ln)
    return out, {"tables_ok": tables_ok, "tables_fail": tables_fail,
                 "running_headers_removed": len(removed)}


SENT_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+")


def wrap_long_lines(lines: list[str], limit: int = 2200, target: int = 1100) -> list[str]:
    """把 MinerU 偶发的“整节挤成一行”的超长行拆成若干段落，改善分块边界。"""
    out: list[str] = []
    for ln in lines:
        if len(ln) <= limit:
            out.append(ln)
            continue
        parts, cur = [], ""
        for sent in SENT_SPLIT_RE.split(ln):
            if len(cur) + len(sent) + 1 > target and cur:
                parts.append(cur.strip())
                cur = sent
            else:
                cur = (cur + " " + sent).strip()
        if cur:
            parts.append(cur.strip())
        out.extend(parts)
        out.append("")
    return out


# ---------------------------------------------------------------- 元数据
NAME_RE = re.compile(r"^(?P<authors>.+?)_(?P<year>(?:19|20)\d{2})_(?P<title>.+)$")


def meta_from_filename(fname: str) -> dict:
    stem = os.path.splitext(os.path.basename(fname))[0]
    m = NAME_RE.match(stem)
    if not m:
        return {"authors_raw": "", "year": None, "title": stem.replace("_", " ").strip()}
    return {
        "authors_raw": m.group("authors").replace("_", " ").strip(),
        "year": int(m.group("year")),
        "title": m.group("title").replace("_", " ").strip(),
    }


DOI_RE = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")

BAD_TITLE_RE = re.compile(
    r"^(?:accepted manuscript|article in press|in press|preprint|"
    r"journal of .*|proceedings of .*|download.*|article|research article|"
    r"table of contents|list of figures|list of tables|dedication|"
    r"-+|—+|_+|\.+|\W{0,4})$", re.I)
CAPTION_RE = re.compile(r"^(?:figure|fig\.?|table|plate|scheme|appendix)\s*\d", re.I)


def find_doi(head: str) -> str:
    """只在正文开头找 DOI，避免抓到参考文献里的 DOI。"""
    best = ""
    for m in DOI_RE.finditer(head):
        cand = m.group(0).rstrip(".,;)").rstrip()
        # 优先取同一行里带 doi 字样的
        line_start = head.rfind("\n", 0, m.start()) + 1
        line = head[line_start: m.end()]
        if re.search(r"doi", line, re.I):
            return cand
        if not best:
            best = cand
    return best


def pick_title(secs: list[dict], fallback: str) -> tuple[int | None, str]:
    """从开头几个标题里挑一个像论文标题的（跳过 'Accepted Manuscript'、图注式标题等）。

    规则：先剔除样板/图注候选，再在剩余候选中取“最像标题”的一个——
    长度越长越像，H1 加权，图注/表格题注降权。
    """
    best_i, best_t, best_score = None, fallback, -1
    for i, s in enumerate(secs):
        t = s["title"].strip()
        if not t:
            continue
        if len(t) < 25 or len(t.split()) < 4:
            continue
        if BAD_TITLE_RE.match(t) or CAPTION_RE.match(t):
            continue
        if re.search(r"(downloaded|copyright|manuscript received|reviewed|editor)", t, re.I):
            continue
        score = len(t) + (60 if s["level"] == 1 else 0)
        if t.endswith("."):
            score -= 120
        if i > 6:
            break
        if score > best_score:
            best_i, best_t, best_score = i, t, score
    return best_i, best_t


def count_tokens(text: str) -> int:
    global _ENC
    try:
        return len(_ENC.encode(text, disallowed_special=()))
    except Exception:
        return int(len(text) / 4)


_ENC = None


def main() -> int:
    ap = argparse.ArgumentParser(description="MinerU full.md -> LightRAG 文档库")
    ap.add_argument("--md-root", default=DEFAULT_MD_ROOT)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 篇（调试用）")
    ap.add_argument("--keep-refs", action="store_true", help="保留参考文献章节")
    args = ap.parse_args()

    global _ENC
    os.environ.setdefault("TIKTOKEN_CACHE_DIR", os.path.join(args.out, ".cache", "tiktoken"))
    import tiktoken
    _ENC = tiktoken.get_encoding("cl100k_base")

    manifest_path = os.path.join(args.md_root, "manifest.json")
    mman = json.load(open(manifest_path, encoding="utf-8"))
    docs_dir = os.path.join(args.out, "docs")
    os.makedirs(docs_dir, exist_ok=True)

    # 两篇同名 PDF（Ghienne 2010 重复上传）只保留一份
    seen_titles: dict[str, str] = {}
    records = []
    report_lines = []
    total_tokens = 0

    items = sorted(mman.items(), key=lambda kv: kv[1].get("file", ""))
    if args.limit:
        items = items[: args.limit]

    for doc_id, info in items:
        pdf_name = info.get("file", "")
        md_path = os.path.join(args.md_root, doc_id, "full.md")
        if not os.path.exists(md_path):
            report_lines.append(f"SKIP {doc_id}: full.md missing")
            continue
        raw = open(md_path, encoding="utf-8").read()
        base = meta_from_filename(pdf_name)

        secs = parse_sections(normalize_text(raw))
        if not args.keep_refs:
            secs, drop_info = clean_sections(secs)
        else:
            drop_info = {"dropped_sections": []}

        # 标题：从开头标题里挑一个像标题的，否则退回文件名
        title, preamble_lines, body_secs = base["title"], [], []
        chosen_idx, title = pick_title(secs, base["title"])
        for i, sec in enumerate(secs):
            if i == chosen_idx:
                if sec["level"] > 1:
                    preamble_lines.extend(sec["lines"])  # 该标题其实就是正题，其正文并入前言
                continue
            if not sec["title"]:
                preamble_lines.extend(sec["lines"])
            else:
                body_secs.append(sec)

        # 去重（同一标题的重复 PDF）
        key = re.sub(r"\W+", "", title.lower())[:80]
        if key in seen_titles:
            report_lines.append(f"DUP  {doc_id} == {seen_titles[key]}  ({pdf_name})")
            continue
        seen_titles[key] = doc_id

        all_lines, stats = clean_body(preamble_lines)
        # 附录式封面页常见：正文开头重复一遍标题
        title_key = re.sub(r"\W+", "", title.lower())
        all_lines = [l for l in all_lines
                     if re.sub(r"\W+", "", l.lower()) != title_key]
        chunks_md = []
        for sec in body_secs:
            body, st = clean_body(sec["lines"])
            stats["tables_ok"] += st["tables_ok"]
            stats["tables_fail"] += st["tables_fail"]
            stats["running_headers_removed"] += st["running_headers_removed"]
            if not any(l.strip() for l in body):
                continue
            level = min(max(sec["level"], 2), 4)
            chunks_md.append("#" * level + " " + sec["title"].strip())
            chunks_md.extend(body)
            chunks_md.append("")

        doi = find_doi(raw[:8000])
        meta_bits = [b for b in (base["authors_raw"], str(base["year"]) if base["year"] else "") if b]
        meta_line = " ".join(meta_bits)
        if meta_line:
            meta_line = f"> {meta_line}."
        if doi:
            meta_line = (meta_line + f" DOI: {doi}").strip()

        md_out = [f"# {title}", ""]
        if meta_line:
            md_out += [meta_line, ""]
        md_out.extend(all_lines)
        if all_lines and all_lines[-1].strip():
            md_out.append("")
        md_out.extend(chunks_md)
        text = "\n".join(md_out).strip() + "\n"

        # 结构自检：确保至少有两个二级标题
        if len(re.findall(r"^##\s+", text, re.M)) < 2:
            report_lines.append(f"WARN {doc_id}: few H2 sections ({pdf_name[:60]})")

        out_path = os.path.join(docs_dir, f"{doc_id}.md")
        open(out_path, "w", encoding="utf-8", newline="\n").write(text)

        tokens = count_tokens(text)
        total_tokens += tokens
        rec = {
            "doc_id": doc_id,
            "pdf": os.path.join(ROOT, "描述-解释分节候选文献-PDF", pdf_name),
            "pdf_name": pdf_name,
            "md": out_path,
            "title": title,
            "authors": base["authors_raw"],
            "year": base["year"],
            "doi": doi,
            "chars": len(text),
            "tokens": tokens,
            "sections": len(re.findall(r"^#{2,4}\s+", text, re.M)),
            "tables_md": stats["tables_ok"],
            "tables_dropped": stats["tables_fail"],
            "dropped_sections": drop_info["dropped_sections"],
        }
        records.append(rec)
        report_lines.append(
            f"OK   {doc_id}  {tokens:>7,} tok  {rec['sections']:>3} sec  "
            f"{stats['tables_ok']:>2} tab  {title[:70]}"
        )

    records.sort(key=lambda r: (r["year"] or 0, r["authors"]))
    manifest = {
        "generated_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        "source_md_root": args.md_root,
        "docs_dir": docs_dir,
        "count": len(records),
        "total_tokens": total_tokens,
        "total_chars": sum(r["chars"] for r in records),
        "docs": records,
    }
    json.dump(manifest, open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    header = [
        f"# 预处理报告  ({manifest['generated_at']})",
        f"文献数: {len(records)}   总字符: {manifest['total_chars']:,}   "
        f"估算 token: {total_tokens:,}   "
        f"平均: {total_tokens // max(1, len(records)):,} token/篇",
        "",
    ]
    open(os.path.join(args.out, "report_prepare.txt"), "w", encoding="utf-8").write(
        "\n".join(header + report_lines) + "\n")
    print("\n".join(header + report_lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
