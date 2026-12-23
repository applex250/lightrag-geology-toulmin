# -*- coding: utf-8 -*-
"""probe_api.py —— 探测本地模型 API（OpenAI 兼容 / Ollama 原生），写 .env，并做端到端小样本自检。

用法示例
    python scripts/probe_api.py --base-url http://127.0.0.1:8000/v1          # vLLM / LM Studio / llama.cpp
    python scripts/probe_api.py --base-url http://127.0.0.1:11434            # Ollama（自动识别原生接口）
    python scripts/probe_api.py --base-url http://127.0.0.1:11434/v1         # 也可以给 /v1，会自动归一
    python scripts/probe_api.py --base-url http://192.168.1.20:8000 --llm qwen3-32b --embed bge-m3
    python scripts/probe_api.py --selftest-only                              # 用现有 .env 复测

自动完成
    1. 识别接入方式：OpenAI 兼容(/v1/*) 还是 Ollama 原生(/api/*)
    2. 列出可用模型
    3. 验证生成模型（能否正常对话）与向量模型（并实测向量维度）
    4. 写入 .env（旧文件自动备份）
    5. --selftest：用真实抽取提示词跑一次迷你建库，检查模型是否按 LightRAG 格式输出实体/关系
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kb_common as K

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None


def die(msg: str, code: int = 1):
    print("✗ " + msg)
    sys.exit(code)


def split_host(url: str) -> tuple[str, str]:
    """返回 (host, v1_base)。host 用于 Ollama 原生接口。"""
    u = (url or "").strip().rstrip("/")
    if u.endswith("/v1"):
        host = u[:-3].rstrip("/")
        return host, u
    return u, u + "/v1"


CONN_ERRORS: list[str] = []


def get(url: str, key: str = "", timeout: float = 20):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    return httpx.get(url, headers=headers, timeout=timeout)


def post(url: str, key: str, payload: dict, timeout: float = 180):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    return httpx.post(url, headers=headers, json=payload, timeout=timeout)


# ------------------------------------------------------------------ OpenAI 兼容
def openai_models(v1: str, key: str) -> list[str] | None:
    try:
        r = get(v1 + "/models", key)
        if r.status_code != 200:
            return None
        data = r.json()
        items = data.get("data") or data.get("models") or []
        return [it.get("id") or it.get("name") for it in items if isinstance(it, dict)]
    except Exception as e:
        if "Connect" in type(e).__name__ or "Connection" in repr(e):
            CONN_ERRORS.append(f"{v1}: {type(e).__name__}")
        return None


def openai_chat(v1: str, key: str, model: str) -> tuple[bool, str, float]:
    payload = {"model": model, "messages": [
        {"role": "system", "content": "You are a concise assistant."},
        {"role": "user", "content": "Reply with exactly: PONG"}],
        "temperature": 0, "max_tokens": 32, "stream": False}
    t0 = time.time()
    try:
        r = post(v1 + "/chat/completions", key, payload)
    except Exception as e:
        return False, f"请求异常: {e!r}", time.time() - t0
    dt = time.time() - t0
    if r.status_code != 200:
        return False, f"HTTP {r.status_code}: {r.text[:300]}", dt
    try:
        j = r.json()
        msg = j["choices"][0]["message"]
        reply = msg.get("content") or msg.get("reasoning_content") or ""
        return True, f"{reply.strip()[:80]!r} usage={j.get('usage')}", dt
    except Exception as e:
        return False, f"解析失败: {e!r} / {r.text[:200]}", dt


def openai_embed(v1: str, key: str, model: str) -> tuple[bool, int, float, str]:
    t0 = time.time()
    try:
        r = post(v1 + "/embeddings", key,
                 {"model": model, "input": ["sedimentary facies and turbidite beds"]}, timeout=120)
    except Exception as e:
        return False, 0, time.time() - t0, repr(e)
    dt = time.time() - t0
    if r.status_code != 200:
        return False, 0, dt, f"HTTP {r.status_code}: {r.text[:300]}"
    try:
        v = r.json()["data"][0]["embedding"]
        return True, len(v), dt, ""
    except Exception as e:
        return False, 0, dt, f"解析失败 {e!r} / {r.text[:200]}"


# ------------------------------------------------------------------ Ollama 原生
def ollama_models(host: str) -> list[str] | None:
    try:
        r = get(host + "/api/tags", timeout=5)
        if r.status_code != 200:
            return None
        items = r.json().get("models") or []
        out = []
        for it in items:
            name = it.get("name") or it.get("model")
            if name:
                out.append(name)
        return out
    except Exception as e:
        if "Connect" in type(e).__name__ or "Connection" in repr(e):
            CONN_ERRORS.append(f"{host}: {type(e).__name__}")
        return None


def ollama_chat(host: str, model: str) -> tuple[bool, str, float]:
    payload = {"model": model, "messages": [
        {"role": "user", "content": "Reply with exactly: PONG"}],
        "stream": False, "options": {"temperature": 0, "num_predict": 32}}
    t0 = time.time()
    try:
        r = post(host + "/api/chat", "", payload)
    except Exception as e:
        return False, f"请求异常: {e!r}", time.time() - t0
    dt = time.time() - t0
    if r.status_code != 200:
        return False, f"HTTP {r.status_code}: {r.text[:300]}", dt
    try:
        j = r.json()
        reply = (j.get("message") or {}).get("content", "")
        return True, f"{reply.strip()[:80]!r} eval_count={j.get('eval_count')}", dt
    except Exception as e:
        return False, f"解析失败: {e!r} / {r.text[:200]}", dt


def ollama_embed(host: str, model: str) -> tuple[bool, int, float, str]:
    t0 = time.time()
    try:
        r = post(host + "/api/embed", "", {"model": model, "input": ["sedimentary facies"]}, timeout=120)
        if r.status_code == 200:
            vecs = r.json().get("embeddings") or []
            if vecs:
                return True, len(vecs[0]), time.time() - t0, ""
        # 旧版接口
        r2 = post(host + "/api/embeddings", "", {"model": model, "prompt": "sedimentary facies"}, timeout=120)
        if r2.status_code == 200:
            return True, len(r2.json().get("embedding") or []), time.time() - t0, ""
        return False, 0, time.time() - t0, f"HTTP {r.status_code}: {r.text[:200]}"
    except Exception as e:
        return False, 0, time.time() - t0, repr(e)


# ------------------------------------------------------------------ 配置写入
def build_env_text(cfg: K.KBConfig) -> str:
    return "\n".join([
        "# 由 scripts/probe_api.py 自动生成；手工修改后同样生效",
        f"LLM_BINDING={cfg.llm_binding}",
        f"EMBED_BINDING={cfg.embed_binding}",
        f"LLM_BASE_URL={cfg.llm_base_url}",
        f"LLM_API_KEY={cfg.llm_api_key}",
        f"LLM_MODEL={cfg.llm_model}",
        f"LLM_TIMEOUT={cfg.llm_timeout}",
        f"LLM_MAX_ASYNC={cfg.llm_max_async}",
        f"LLM_NUM_CTX={cfg.num_ctx}",
        f"LLM_DISABLE_THINKING={'true' if cfg.disable_thinking else 'false'}",
        "",
        f"EMBED_BASE_URL={cfg.embed_base_url}",
        f"EMBED_API_KEY={cfg.embed_api_key}",
        f"EMBED_MODEL={cfg.embed_model}",
        f"EMBED_DIM={cfg.embed_dim}",
        f"EMBED_MAX_TOKENS={cfg.embed_max_tokens}",
        f"EMBED_TIMEOUT={cfg.embed_timeout}",
        "",
        f"KB_WORK_DIR={cfg.work_dir}",
        f"KB_DOCS_DIR={cfg.docs_dir}",
        f"KB_MANIFEST={cfg.manifest}",
        "",
        f"CHUNK_TOKENS={cfg.chunk_tokens}",
        f"CHUNK_TARGET={cfg.chunk_target}",
        f"MAX_PARALLEL_INSERT={cfg.max_parallel_insert}",
        f"SUMMARY_LANGUAGE={cfg.summary_language}",
        "ENABLE_RERANK=false",
        "",
    ])


def write_env(cfg: K.KBConfig, path: str) -> None:
    if os.path.exists(path):
        bak = path + ".bak_" + time.strftime("%Y%m%d_%H%M%S")
        shutil.copyfile(path, bak)
        print(f"  旧配置已备份: {bak}")
    open(path, "w", encoding="utf-8", newline="\n").write(build_env_text(cfg))
    print(f"  已写入: {path}")


# ------------------------------------------------------------------ 自检
SAMPLE = """# Precession-scale cyclicity in the lower Eocene Willwood Formation, Bighorn Basin

[Precession-scale cyclicity in the fluvial lower Eocene Willwood Formation of the Bighorn Basin, Wyoming (USA)]
## 2 DEPOSITIONAL SETTING

The Willwood Formation consists of red palaeosol-bearing overbank mudstones interbedded with
drab heterolithic avulsion deposits and thin sheet sandstones. Channel-belt sandstones are
multistorey and erosively based. In the Deer Creek Amphitheater section, red palaeosol clusters
repeat with a dominant spacing of about 7 m and an estimated period of 21 kyr, which matches
the precession cycle. This cyclicity is interpreted as astronomically forced allogenic control
on floodplain stability and channel avulsion."""


async def selftest(cfg: K.KBConfig) -> int:
    import shutil as _sh
    from lightrag import LightRAG

    work = os.path.join(K.KB_ROOT, "_selftest_kb")
    if os.path.isdir(work):
        _sh.rmtree(work)
    os.makedirs(work, exist_ok=True)

    rag = LightRAG(
        working_dir=work,
        llm_model_func=K.make_llm_func(cfg),
        llm_model_name=cfg.llm_model,
        llm_model_max_async=2,
        chunking_func=K.markdown_chunker(cfg.chunk_tokens, cfg.chunk_target),
        chunk_token_size=cfg.chunk_tokens,
        embedding_func=K.make_embedding_func(cfg),
        addon_params={"language": cfg.summary_language,
                      "entity_types_guidance": K.GEOLOGY_ENTITY_TYPES},
        max_parallel_insert=1,
    )
    await rag.initialize_storages()
    t0 = time.time()
    try:
        await rag.apipeline_enqueue_documents([SAMPLE], ids=["selftest"],
                                              file_paths=["selftest.md"],
                                              process_options="C")
        await rag.apipeline_process_enqueue_documents()
    except Exception as e:
        print(f"✗ 自检失败: {e!r}")
        await rag.finalize_storages()
        return 1
    dt = time.time() - t0
    labels = await rag.chunk_entity_relation_graph.get_all_labels()
    nodes = await rag.chunk_entity_relation_graph.get_all_nodes()
    edges = await rag.chunk_entity_relation_graph.get_all_edges()
    print(f"\n[selftest] 用时 {dt:.1f}s  实体 {len(labels)} 个  关系 {len(edges)} 条")
    types: dict[str, int] = {}
    for n in nodes or []:
        t = n.get("entity_type", "?")
        types[t] = types.get(t, 0) + 1
    print("  实体类型分布:", types)
    for n in (nodes or [])[:6]:
        print(f"   - {n.get('id')} [{n.get('entity_type')}] {(n.get('description') or '')[:70]}")
    await rag.finalize_storages()
    _sh.rmtree(work, ignore_errors=True)
    if not labels:
        print("✗ 没抽到任何实体：模型可能没遵循 LightRAG 的输出格式。"
              "建议换更大/更听话的模型，或查看 logs 里的原始返回。")
        return 1
    print("✓ 自检通过：模型可以按 LightRAG 格式抽取实体与关系。")
    return 0


# ------------------------------------------------------------------ 主流程
def choose_models(binding: str, base: str, host: str, key: str,
                  want_llm: str, want_embed: str, want_dim: int):
    """跑通 chat / embed 测试，返回 (llm, embed, dim)。"""
    if binding == "ollama":
        listed = ollama_models(host) or []
        chat = lambda m: ollama_chat(host, m)
        emb = lambda m: ollama_embed(host, m)
    else:
        listed = openai_models(base, key) or []
        chat = lambda m: openai_chat(base, key, m)
        emb = lambda m: openai_embed(base, key, m)
    print(f"  可用模型({len(listed)}): {', '.join(listed[:15])}" + (" ..." if len(listed) > 15 else ""))

    # 生成模型
    llm = want_llm
    cands = [llm] if llm else (listed or [])
    if not cands:
        die("需要 --llm 指定生成模型名（服务未提供模型列表）")
    ok_llm = False
    for m in cands:
        ok, info, dt = chat(m)
        print(f"  chat  [{m}] {'OK ' if ok else 'FAIL'} {dt:.1f}s  {info[:150]}")
        if ok:
            llm, ok_llm = m, True
            break
    if not ok_llm:
        die("生成模型不可用，请检查 --base-url / --llm / --api-key")

    # 向量模型
    embed, dim = want_embed, want_dim
    if embed:
        ok, d, dt, err = emb(embed)
        print(f"  embed [{embed}] {'OK ' if ok else 'FAIL'} {dt:.1f}s  dim={d} {err[:140]}")
        if not ok:
            die("向量模型不可用")
        dim = d or dim
    else:
        for m in [x for x in listed if x != llm] or [llm]:
            ok, d, dt, err = emb(m)
            print(f"  embed [{m}] {'OK ' if ok else 'FAIL'} {dt:.1f}s  dim={d} {err[:120]}")
            if ok:
                embed, dim = m, d
                break
        if not embed:
            die("没有可用的向量模型，请用 --embed 指定")
    return llm, embed, dim


def main() -> int:
    ap = argparse.ArgumentParser(description="探测并配置本地模型 API")
    ap.add_argument("--base-url", default="", help="如 http://127.0.0.1:8000/v1 或 http://127.0.0.1:11434")
    ap.add_argument("--api-key", default="", help="没有鉴权就留空")
    ap.add_argument("--binding", default="auto", choices=["auto", "openai", "ollama"],
                    help="接入方式，默认自动识别")
    ap.add_argument("--llm", default="", help="生成模型名（不给则在模型列表里试）")
    ap.add_argument("--embed", default="", help="向量模型名（不给则自动试）")
    ap.add_argument("--dim", type=int, default=0, help="向量维度（不给则实测）")
    ap.add_argument("--max-tokens", type=int, default=0, help="向量模型单条最大 token（默认 8192）")
    ap.add_argument("--num-ctx", type=int, default=0, help="Ollama 生成模型上下文长度（默认 8192）")
    ap.add_argument("--env", default=K.DEFAULT_ENV)
    ap.add_argument("--selftest", action="store_true", help="写配置后立即跑迷你抽取自检")
    ap.add_argument("--selftest-only", action="store_true", help="用现有 .env 只做自检")
    ap.add_argument("--embed-only", action="store_true",
                    help="只探测/配置向量模型（生成模型稍后再配，适合先上线 embedding 服务）")
    ap.add_argument("--llm-only", action="store_true",
                    help="只探测/配置生成模型（保留 .env 里已有的 embedding 设置）")
    ap.add_argument("--embed-url", default="", help="向量服务地址（与生成模型不同时使用）")
    ap.add_argument("--llm-url", default="", help="生成模型服务地址（与 --base-url 等价）")
    ap.add_argument("--no-think", action="store_true",
                    help="关闭 Qwen3 思考模式（extra_body.chat_template_kwargs）")
    args = ap.parse_args()

    if httpx is None:
        die("缺少 httpx：pip install httpx")

    if args.llm_only:
        src = args.llm_url or args.base_url
        if not src:
            die("请提供 --llm-url 或 --base-url")
        host, v1 = split_host(src)
        key = args.api_key or "EMPTY"
        print(f"探测生成服务 {v1} ...")
        listed = openai_models(v1, key)
        if listed is None and ollama_models(host) is not None:
            die("该地址是 Ollama 原生接口，请用完整模式（不加 --llm-only）并配 --binding ollama")
        if listed is None and CONN_ERRORS:
            die(f"连不上 {src}（{CONN_ERRORS[0]}）")
        model = args.llm
        cands = [model] if model else (listed or [])
        if not cands:
            die("该服务未提供模型列表，请用 --llm 指定生成模型名")
        chosen, ok_chat = "", False
        for m in cands:
            ok, info, dt = openai_chat(v1, key, m)
            print(f"  chat [{m}] {'OK ' if ok else 'FAIL'} {dt:.2f}s  {info[:150]}")
            if ok:
                chosen, ok_chat = m, True
                break
        if not ok_chat:
            die("生成模型不可用，请检查地址/模型名/key")
        cfg = K.KBConfig.from_env(args.env)
        cfg.llm_binding = "openai"
        cfg.llm_base_url = v1
        cfg.llm_api_key = key
        cfg.llm_model = chosen
        if args.no_think:
            cfg.disable_thinking = True
        write_env(cfg, args.env)
        print(f"\n生成模型: {cfg.llm_model} @ {cfg.llm_base_url}")
        print(f"向量模型保持: {cfg.embed_model} (dim={cfg.embed_dim}) @ {cfg.embed_base_url}")
        if cfg.disable_thinking:
            print("已关闭思考模式（extra_body.chat_template_kwargs.enable_thinking=false）")
        if args.selftest:
            import asyncio
            return asyncio.run(selftest(cfg))
        return 0

    if args.embed_only:
        src = args.embed_url or args.base_url
        if not src:
            die("请提供 --embed-url 或 --base-url")
        host, v1 = split_host(src)
        key = args.api_key or "EMPTY"
        model = args.embed
        binding, base = "", ""
        # 先试 OpenAI 兼容，再试 Ollama 原生
        listed = openai_models(v1, key)
        if listed is not None:
            binding, base = "openai", v1
            cands = [model] if model else listed
        elif ollama_models(host) is not None:
            binding, base = "ollama", host
            cands = [model] if model else (ollama_models(host) or [])
        else:
            if CONN_ERRORS:
                die(f"连不上 {src}（{CONN_ERRORS[0]}）")
            binding, base = "openai", v1
            cands = [model] if model else []
        print(f"探测向量服务 {base}   接入方式={binding}")
        if not cands:
            die("该服务未提供模型列表接口，请用 --embed 指定向量模型名")
        chosen, dim = "", args.dim
        for m in cands:
            ok, d, dt, err = (ollama_embed(host, m) if binding == "ollama"
                              else openai_embed(v1, key, m))
            print(f"  embed [{m}] {'OK ' if ok else 'FAIL'} {dt:.2f}s  dim={d} {err[:140]}")
            if ok:
                chosen, dim = m, (d or dim)
                break
        if not chosen:
            die("向量模型不可用，请检查地址/模型名")
        cfg = K.KBConfig.from_env(args.env)
        cfg.embed_binding = binding
        cfg.embed_base_url = base
        cfg.embed_api_key = key
        cfg.embed_model = chosen
        cfg.embed_dim = dim or cfg.embed_dim
        if args.max_tokens:
            cfg.embed_max_tokens = args.max_tokens
        write_env(cfg, args.env)
        print(f"\n向量模型: {cfg.embed_model} (dim={cfg.embed_dim}, binding={binding})")
        print("生成模型尚未配置，build_kb.py 会提示缺少 LLM_MODEL；等 chat 服务就绪后再跑一次 probe_api.py。")
        return 0

    if not args.selftest_only:
        if not args.base_url:
            die("请提供 --base-url（例如 http://127.0.0.1:8000/v1 或 http://127.0.0.1:11434）")
        host, v1 = split_host(args.base_url)
        key = args.api_key or "EMPTY"

        # 1) 识别接入方式
        binding = args.binding
        if binding == "auto":
            order = ["openai", "ollama"] if args.base_url.rstrip("/").endswith("/v1") else ["ollama", "openai"]
            binding = ""
            for cand in order:
                if cand == "ollama" and ollama_models(host) is not None:
                    binding = "ollama"
                    break
                if cand == "openai" and openai_models(v1, key) is not None:
                    binding = "openai"
                    break
            if not binding:
                if CONN_ERRORS:
                    die(f"连不上 {args.base_url}（{CONN_ERRORS[0]}）。"
                        f"请确认本地模型服务已启动、端口/地址正确。")
                binding = "openai"
                print("  ! 两种接口都没探测到模型列表，按 OpenAI 兼容继续（可加 --binding 强制）")
        base = host if binding == "ollama" else v1
        print(f"探测 {base}   接入方式={binding}")

        # 2) 选模型
        llm, embed, dim = choose_models(binding, base, host, key,
                                        args.llm, args.embed, args.dim)

        # 3) 写配置
        cfg = K.KBConfig.from_env(args.env)
        cfg.llm_binding = binding
        cfg.embed_binding = binding
        cfg.llm_base_url = base
        cfg.llm_api_key = key
        cfg.llm_model = llm
        cfg.embed_base_url = base
        cfg.embed_api_key = key
        cfg.embed_model = embed
        cfg.embed_dim = dim or cfg.embed_dim
        if args.max_tokens:
            cfg.embed_max_tokens = args.max_tokens
        if args.num_ctx:
            cfg.num_ctx = args.num_ctx
        write_env(cfg, args.env)
        print(f"\n生成模型: {cfg.llm_model}\n向量模型: {cfg.embed_model} (dim={cfg.embed_dim})")
    else:
        cfg = K.KBConfig.from_env(args.env)
        missing = cfg.validate()
        if missing:
            die("现有 .env 缺少: " + ", ".join(missing))
        print(f"使用现有配置: binding={cfg.llm_binding} {cfg.llm_model} @ {cfg.llm_base_url} / "
              f"{cfg.embed_model} dim={cfg.embed_dim}")

    if args.selftest or args.selftest_only:
        import asyncio
        return asyncio.run(selftest(cfg))
    return 0


if __name__ == "__main__":
    sys.exit(main())
