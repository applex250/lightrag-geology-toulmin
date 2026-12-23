# -*- coding: utf-8 -*-
"""kb_common.py —— LightRAG 知识库的公共构件：配置、模型函数、分块器。

设计要点
    - 只依赖 OpenAI 兼容接口（vLLM / LM Studio / llama.cpp / Ollama /v1 / 云 API 都支持）
    - 分块由本模块完成（Markdown 感知 + 章节面包屑），再交给 LightRAG 的
      ainsert_custom_chunks，保证块边界可读、可复现、可断点续跑
    - 实体类型针对沉积学/地层学文献定制，显著优于默认的人物/组织体系
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field, asdict
from functools import partial
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KB_ROOT = os.environ.get("KB_ROOT") or ROOT
DEFAULT_ENV = os.path.join(KB_ROOT, ".env")

# 沉积学 / 地层学专用实体类型（写入抽取提示词）
GEOLOGY_ENTITY_TYPES = """Classify each entity using one of the following types. If no type fits, use `Other`.

- SedimentaryStructure: physical and biogenic sedimentary structures and bedforms (trough cross-bedding, hummocky cross-stratification, climbing ripples, antidunes, cyclic steps, backset lamination, load casts, bioturbation)
- Facies: named facies, lithofacies codes, facies associations and architectural elements (e.g. Sm, St, Sh, Fm, "Facies Association 2", "FA1")
- Lithology: rock types and textural classes (sandstone, mudstone, conglomerate, diamictite, coal, carbonate, siltstone, gravel)
- DepositionalSystem: depositional environments, systems and sub-environments (delta, estuary, shelf, slope channel, turbidite lobe, fluvial fan, lacustrine, tidal flat, beachface)
- Process: sedimentary processes, flow types and mechanisms (turbidity current, hyperpycnal flow, supercritical flow, tidal current, wave reworking, avulsion, channel incision, sediment gravity flow)
- StratigraphicUnit: formations, members, beds, key beds, parasequences and sequence-stratigraphic surfaces (Willwood Formation, Contessa key bed, maximum flooding surface, falling-stage systems tract)
- TimeUnit: geological periods, epochs, ages, stages and hyperthermal events (PETM, EECO, Miocene, Cambrian, Late Ordovician)
- Location: basins, regions, localities, outcrop and core sites, countries (Bighorn Basin, Uinta Basin, northern Apennines, Bangladesh)
- Material: minerals, clasts, fossils, organic matter and geochemical components (quartz, glauconite, shell debris, organic carbon, Chicxulub ejecta)
- Measurement: measured attributes, parameters, proxies and datasets (grain size, palaeocurrent azimuth, gamma-ray log, Th/U ratio, discharge variability, biostratigraphic datum)
- Method: field, laboratory or analytical techniques and workflows (facies analysis, sequence stratigraphy, GPR, XRF, photogrammetry, palynology)
- Concept: models, hypotheses, interpretations and principles (Bouma sequence, equilibrium profile, autogenic versus allogenic forcing, depositional model)
- Person: named researchers where they are the subject of the statement
- Organization: institutions, universities, surveys, companies
- Publication: cited works and their authors when they are the subject of the statement"""


# --------------------------------------------------------------------------- 配置
def load_env(path: str = DEFAULT_ENV) -> dict[str, str]:
    env: dict[str, str] = {}
    if not os.path.exists(path):
        return env
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        env[k.strip()] = v
    return env


def _get(env: dict[str, str], *keys: str, default: str = "") -> str:
    for k in keys:
        if k in env and env[k] != "":
            return env[k]
        if os.environ.get(k):
            return os.environ[k]
    return default


@dataclass
class KBConfig:
    # 接入方式：openai = OpenAI 兼容 /v1；ollama = Ollama 原生 /api
    llm_binding: str = "openai"
    embed_binding: str = "openai"
    # 生成模型
    llm_base_url: str = "http://127.0.0.1:8000/v1"
    llm_api_key: str = "EMPTY"
    llm_model: str = ""
    llm_timeout: int = 300
    llm_max_async: int = 4
    # 向量模型
    embed_base_url: str = ""
    embed_api_key: str = ""
    embed_model: str = ""
    embed_dim: int = 1024
    embed_max_tokens: int = 8192
    embed_timeout: int = 120
    embed_batch_num: int = 16
    num_ctx: int = 8192
    # Qwen3 等模型的思考开关：关闭后抽取更快、输出更干净（通过 extra_body 传给服务端）
    disable_thinking: bool = False
    # 知识库
    work_dir: str = os.path.join(KB_ROOT, "kb_storage")
    docs_dir: str = os.path.join(KB_ROOT, "docs")
    manifest: str = os.path.join(KB_ROOT, "manifest.json")
    chunk_tokens: int = 1200
    chunk_target: int = 950
    chunk_overlap: int = 0
    max_parallel_insert: int = 2
    summary_language: str = "English"
    rerank: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_env(cls, path: str = DEFAULT_ENV) -> "KBConfig":
        e = load_env(path)
        llm_binding = _get(e, "LLM_BINDING", "LLM_BINDING_TYPE", default="openai").lower()
        embed_binding = _get(e, "EMBED_BINDING", "EMBEDDING_BINDING", default="").lower()
        llm_base = _get(e, "LLM_BASE_URL", "LLM_BINDING_HOST", default=cls.llm_base_url)
        cfg = cls(
            llm_binding=llm_binding,
            embed_binding=embed_binding or llm_binding,
            llm_base_url=norm_base_url(llm_base, llm_binding),
            llm_api_key=_get(e, "LLM_API_KEY", "LLM_BINDING_API_KEY", default="EMPTY"),
            llm_model=_get(e, "LLM_MODEL", default=""),
            llm_timeout=int(_get(e, "LLM_TIMEOUT", default="300")),
            llm_max_async=int(_get(e, "LLM_MAX_ASYNC", default="4")),
            embed_base_url=norm_base_url(_get(e, "EMBED_BASE_URL", default=llm_base),
                                         embed_binding or llm_binding),
            embed_api_key=_get(e, "EMBED_API_KEY", default=_get(e, "LLM_API_KEY", default="EMPTY")),
            embed_model=_get(e, "EMBED_MODEL", default=""),
            embed_dim=int(_get(e, "EMBED_DIM", default="1024")),
            embed_max_tokens=int(_get(e, "EMBED_MAX_TOKENS", default="8192")),
            embed_timeout=int(_get(e, "EMBED_TIMEOUT", default="120")),
            embed_batch_num=int(_get(e, "EMBED_BATCH_NUM", default="16")),
            work_dir=_get(e, "KB_WORK_DIR", default=os.path.join(KB_ROOT, "kb_storage")),
            docs_dir=_get(e, "KB_DOCS_DIR", default=os.path.join(KB_ROOT, "docs")),
            manifest=_get(e, "KB_MANIFEST", default=os.path.join(KB_ROOT, "manifest.json")),
            chunk_tokens=int(_get(e, "CHUNK_TOKENS", default="1200")),
            chunk_target=int(_get(e, "CHUNK_TARGET", default="950")),
            chunk_overlap=int(_get(e, "CHUNK_OVERLAP", default="0")),
            max_parallel_insert=int(_get(e, "MAX_PARALLEL_INSERT", default="2")),
            summary_language=_get(e, "SUMMARY_LANGUAGE", default="English"),
            num_ctx=int(_get(e, "LLM_NUM_CTX", default="8192")),
            disable_thinking=_get(e, "LLM_DISABLE_THINKING", default="false").lower()
            in ("1", "true", "yes"),
            rerank=_get(e, "ENABLE_RERANK", default="false").lower() in ("1", "true", "yes"),
        )
        if not cfg.embed_base_url:
            cfg.embed_base_url = cfg.llm_base_url
        return cfg

    def validate(self) -> list[str]:
        missing = []
        if not self.llm_model:
            missing.append("LLM_MODEL")
        if not self.embed_model:
            missing.append("EMBED_MODEL")
        if not self.llm_base_url:
            missing.append("LLM_BASE_URL")
        return missing


def norm_base_url(url: str, binding: str = "openai") -> str:
    url = (url or "").strip().rstrip("/")
    if not url:
        return url
    if binding == "ollama":
        # Ollama 原生接口用 http://host:11434，不带 /v1
        if url.endswith("/v1"):
            url = url[:-3].rstrip("/")
        return url
    if re.search(r"/v\d+$", url):
        return url
    return url + "/v1"


def host_of(cfg: "KBConfig") -> str:
    """Ollama 需要的纯 host（去掉 /v1）。"""
    u = cfg.llm_base_url.rstrip("/")
    return u[:-3].rstrip("/") if u.endswith("/v1") else u


# --------------------------------------------------------------------------- LightRAG
def make_llm_func(cfg: KBConfig):
    """LightRAG 以 (prompt, system_prompt=..., history_messages=...) 位置参数调用，
    这里包一层固定 model/base_url，避免 partial 与位置参数冲突。"""
    if cfg.llm_binding == "ollama":
        from lightrag.llm.ollama import ollama_model_complete

        async def llm(prompt, system_prompt=None, history_messages=None, **kwargs):
            return await ollama_model_complete(
                prompt,
                system_prompt=system_prompt,
                history_messages=history_messages or [],
                host=host_of(cfg),
                options={"num_ctx": cfg.num_ctx, "temperature": 0},
                **kwargs,
            )

        return llm

    from lightrag.llm.openai import openai_complete_if_cache

    async def llm(prompt, system_prompt=None, history_messages=None, **kwargs):
        extra = dict(kwargs.pop("extra_body", None) or {})
        if cfg.disable_thinking:
            extra.setdefault("chat_template_kwargs", {"enable_thinking": False})
        return await openai_complete_if_cache(
            model=cfg.llm_model,
            prompt=prompt,
            system_prompt=system_prompt,
            history_messages=history_messages or [],
            base_url=cfg.llm_base_url,
            api_key=cfg.llm_api_key,
            timeout=cfg.llm_timeout,
            extra_body=extra or None,
            **kwargs,
        )

    return llm


def make_embedding_func(cfg: KBConfig):
    import numpy as np
    from lightrag.utils import EmbeddingFunc

    if cfg.embed_binding == "ollama":
        from lightrag.llm.ollama import ollama_embed

        base = ollama_embed.func if isinstance(ollama_embed, EmbeddingFunc) else ollama_embed

        async def embed(texts, **kw):
            arr = await base(texts, embed_model=cfg.embed_model, host=host_of(cfg),
                             timeout=cfg.embed_timeout)
            return np.asarray(arr, dtype=np.float32)

    else:
        from lightrag.llm.openai import openai_embed

        base = openai_embed.func if isinstance(openai_embed, EmbeddingFunc) else openai_embed

        async def embed(texts, **kw):
            arr = await base(
                texts=texts,
                model=cfg.embed_model,
                base_url=cfg.embed_base_url,
                api_key=cfg.embed_api_key,
                max_token_size=cfg.embed_max_tokens,
                timeout=cfg.embed_timeout,
            )
            return np.asarray(arr, dtype=np.float32)

    return EmbeddingFunc(
        embedding_dim=cfg.embed_dim,
        max_token_size=cfg.embed_max_tokens,
        model_name=cfg.embed_model,
        send_dimensions=False,
        func=embed,
    )


def create_rag(cfg: KBConfig, *, with_llm: bool = True):
    from lightrag import LightRAG
    from lightrag.parser.routing import default_chunker_config

    chunker = default_chunker_config()
    chunker["fixed_token"]["chunk_token_size"] = cfg.chunk_tokens
    chunker["recursive_character"]["chunk_token_size"] = cfg.chunk_tokens

    kwargs: dict[str, Any] = dict(
        working_dir=cfg.work_dir,
        embedding_func=make_embedding_func(cfg),
        chunk_token_size=cfg.chunk_tokens,
        chunk_overlap_token_size=max(0, cfg.chunk_overlap),
        chunking_func=markdown_chunker(cfg.chunk_tokens, cfg.chunk_target),
        embedding_batch_num=cfg.embed_batch_num,
        embedding_func_max_async=max(1, cfg.llm_max_async),
        default_llm_timeout=cfg.llm_timeout,
        default_embedding_timeout=cfg.embed_timeout,
        max_parallel_insert=cfg.max_parallel_insert,
        llm_model_max_async=cfg.llm_max_async,
        addon_params={
            "language": cfg.summary_language,
            "entity_types_guidance": GEOLOGY_ENTITY_TYPES,
            "chunker": chunker,
        },
        enable_llm_cache=True,
        enable_llm_cache_for_entity_extract=True,
    )
    if with_llm:
        kwargs["llm_model_func"] = make_llm_func(cfg)
        kwargs["llm_model_name"] = cfg.llm_model
    else:
        kwargs["llm_model_func"] = _no_llm
        kwargs["llm_model_name"] = cfg.llm_model or "(none)"
    return LightRAG(**kwargs)


async def _no_llm(prompt, **kwargs):  # 只读操作（status 等）占位，避免触发真实调用
    raise RuntimeError("当前为只读模式，未配置 LLM；请设置 .env 后重试。")


def _norm_with_map(s: str):
    """返回 (归一化文本, 归一化字符 -> 原文下标)。用于跨空白/标点的定位。"""
    out, idx = [], []
    prev_space = True
    for i, ch in enumerate(s):
        if ch.isspace():
            if not prev_space:
                out.append(" ")
                idx.append(i)
            prev_space = True
        else:
            out.append(ch)
            idx.append(i)
            prev_space = False
    return "".join(out), idx


def locate_in_text(text: str, needle: str, min_words: int = 5) -> tuple[int, int]:
    """在 text 中定位 needle，返回原文坐标；失败返回 (-1, -1)。

    依次尝试：精确 → 去首尾标点 → 按省略号分段拼接 → 归一化空白/大小写
    → 取最长可匹配词窗口（>= min_words 词）。
    """
    if not text or not needle:
        return -1, -1
    needle = needle.strip()
    i = text.find(needle)
    if i >= 0:
        return i, i + len(needle)

    stripped = needle.strip(" .,;:)]}\"'")
    i = text.find(stripped)
    if i >= 0:
        return i, i + len(stripped)

    # 模型常用 "..." 省略中间内容：分别定位首段与末段，取包络
    parts = [p.strip() for p in re.split(r"\.\.\.|…", needle) if len(p.strip()) >= 20]
    if len(parts) >= 2:
        a = text.find(parts[0])
        b = text.rfind(parts[-1])
        if a >= 0 and b > a:
            return a, b + len(parts[-1])

    # 归一化后匹配
    norm, idx = _norm_with_map(text)
    nneedle, _ = _norm_with_map(needle)
    nneedle = nneedle.strip()
    j = norm.lower().find(nneedle.lower())
    if j >= 0 and nneedle:
        return idx[j], idx[j + len(nneedle) - 1] + 1

    # 词窗口兜底：从 12 词递减到 min_words
    words = needle.split()
    for n in range(min(12, len(words)), min_words - 1, -1):
        frag = " ".join(words[:n])
        j = norm.lower().find(frag.lower())
        if j >= 0:
            return idx[j], idx[j + len(frag) - 1] + 1
    return -1, -1


async def init_rag(cfg: KBConfig, *, with_llm: bool = True):
    rag = create_rag(cfg, with_llm=with_llm)
    await rag.initialize_storages()
    return rag


async def get_doc_status(rag, doc_id: str) -> str:
    """读取单篇文献的处理状态（统一成 'processed' / 'failed' / ''）。"""
    try:
        row = await rag.doc_status.get_by_id(doc_id)
    except Exception:
        return ""
    if not row:
        return ""
    st = getattr(row.get("status"), "value", row.get("status"))
    return str(st).split(".")[-1].lower()


async def doc_status_map(rag, ids: list[str]) -> dict[str, str]:
    out = {}
    for i in ids:
        s = await get_doc_status(rag, i)
        if s:
            out[i] = s
    return out


# --------------------------------------------------------------------------- 分块
def get_tokenizer(model_name: str = "gpt-4o-mini"):
    os.environ.setdefault("TIKTOKEN_CACHE_DIR", os.path.join(KB_ROOT, ".cache", "tiktoken"))
    from lightrag.utils import TiktokenTokenizer

    return TiktokenTokenizer(model_name=model_name)


HEAD_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
TABLE_ROW_RE = re.compile(r"^\s*\|")


def _token_len(tok, s: str) -> int:
    return len(tok.encode(s))


def _split_long(text: str, tok, limit: int) -> list[str]:
    """把超长段落按句子切成 <= limit token 的片段。"""
    sents = re.split(r"(?<=[.!?;:])\s+", text)
    out, cur = [], ""
    for s in sents:
        if not s:
            continue
        cand = (cur + " " + s).strip() if cur else s
        if _token_len(tok, cand) <= limit or not cur:
            cur = cand
        else:
            out.append(cur)
            cur = s
    if cur:
        out.append(cur)
    # 极端情况（单句超长）按字符硬切
    fixed = []
    for piece in out:
        if _token_len(tok, piece) <= limit:
            fixed.append(piece)
            continue
        step = max(200, int(limit * 0.8 * 3))
        for i in range(0, len(piece), step):
            fixed.append(piece[i: i + step])
    return fixed


def _split_long_table(block: str, tok, limit: int) -> list[str]:
    lines = block.splitlines()
    header = lines[:2]
    rows = lines[2:]
    out, cur = [], list(header)
    for r in rows:
        cand = cur + [r]
        if _token_len(tok, "\n".join(cand)) > limit and len(cur) > 2:
            out.append("\n".join(cur))
            cur = list(header) + [r]
        else:
            cur = cand
    if cur:
        out.append("\n".join(cur))
    return out


def split_markdown(text: str, tok, max_tokens: int = 1200, target: int = 950) -> list[dict]:
    """Markdown 感知分块：以段落/表格为基本单元，标题行跟随其后正文。

    - 每个块以 ``[文献标题]`` 面包屑开头（无文件路径信息时也能溯源）
    - 章节标题保留在正文里（``## xxx``），跨小节打包但仍受 target 约束
    - 表格整表尽量不拆；超长时按行拆且重复表头

    返回 [{"content", "tokens", "chunk_order_index"}]
    """
    lines = text.splitlines()
    title = ""
    blocks: list[str] = []
    pending_heads: list[str] = []
    buf: list[str] = []

    def attach_heads(body: str) -> str:
        if pending_heads:
            body = "\n".join(pending_heads) + "\n\n" + body
            pending_heads.clear()
        return body

    def flush():
        nonlocal buf
        if buf:
            body = "\n".join(buf).strip()
            if body:
                blocks.append(attach_heads(body))
            buf = []

    i = 0
    while i < len(lines):
        line = lines[i]
        m = HEAD_RE.match(line)
        if m:
            flush()
            level = len(m.group(1))
            heading = m.group(2).strip()
            if level == 1 and not title:
                title = heading
            else:
                pending_heads.append("#" * min(level, 4) + " " + heading)
            i += 1
            continue
        if TABLE_ROW_RE.match(line):
            flush()
            rows = []
            while i < len(lines) and TABLE_ROW_RE.match(lines[i]):
                rows.append(lines[i])
                i += 1
            blocks.append(attach_heads("\n".join(rows)))
            continue
        if not line.strip():
            flush()
        else:
            buf.append(line)
        i += 1
    flush()
    if pending_heads and blocks:  # 文末孤立标题，挂到最后一块
        blocks[-1] = blocks[-1] + "\n\n" + "\n".join(pending_heads)

    doc_title = title.strip()[:110]
    head = f"[{doc_title}]" if doc_title else ""
    budget = max(200, max_tokens - _token_len(tok, head) - 4)
    tgt = max(200, min(target, budget))

    units: list[str] = []
    for body in blocks:
        if _token_len(tok, body) <= budget:
            units.append(body)
        elif body.lstrip().startswith("|"):
            units.extend(_split_long_table(body, tok, budget))
        else:
            units.extend(_split_long(body, tok, budget))

    chunks: list[dict] = []
    cur: list[str] = []
    cur_tokens = 0

    def emit():
        nonlocal cur, cur_tokens
        if not cur:
            return
        body = "\n\n".join(cur)
        content = (head + "\n" + body).strip() if head else body
        chunks.append({"content": content, "tokens": _token_len(tok, content)})
        cur = []
        cur_tokens = 0

    for u in units:
        t = _token_len(tok, u)
        if cur and cur_tokens + t > tgt:
            emit()
        cur.append(u)
        cur_tokens += t
        if cur_tokens >= tgt:
            emit()
    emit()

    # 尾部过小的块并入前一块
    if len(chunks) >= 2 and chunks[-1]["tokens"] < 180:
        merged = chunks[-2]["content"] + "\n\n" + chunks[-1]["content"]
        if _token_len(tok, merged) <= max_tokens:
            chunks[-2] = {"content": merged, "tokens": _token_len(tok, merged)}
            chunks.pop()

    # 保险：任何超限块再切
    final: list[dict] = []
    for c in chunks:
        if c["tokens"] <= max_tokens:
            final.append(c)
            continue
        for part in _split_long(c["content"], tok, max_tokens - 20):
            final.append({"content": part, "tokens": _token_len(tok, part)})
    for idx, c in enumerate(final):
        c["chunk_order_index"] = idx
    return final


def markdown_chunker(max_tokens: int = 1200, target: int = 950):
    """适配 LightRAG 旧版 chunking_func 6 参数签名（process_options 含 "C" 时调用）。"""

    def _chunk(tokenizer, content, split_by_character=None, split_by_character_only=False,
               chunk_overlap_token_size=0, chunk_token_size=None):
        mt = int(chunk_token_size or max_tokens)
        tg = min(int(mt * 0.8), max(200, target))
        return split_markdown(content, tokenizer, max_tokens=mt, target=tg)

    return _chunk


def load_manifest(path: str) -> dict:
    """载入 manifest；md 若为相对路径则解析到 manifest 所在目录。"""
    m = json.load(open(path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(path))
    for d in m.get("docs", []):
        md = d.get("md")
        if md and not os.path.isabs(md):
            d["md"] = os.path.join(base, md)
    return m
