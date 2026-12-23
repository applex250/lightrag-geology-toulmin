# 文献知识库（LightRAG）

把 `E:\RAGK\描述-解释分节候选文献-PDF` 里的 **47 篇沉积学 / 地层学论文** 建成一个可问答、
可增量更新的知识图谱 + 向量混合检索知识库。底层使用 [LightRAG](https://github.com/HKUDS/LightRAG)
（HKUDS，版本 1.5.8），抽取与向量化走本地模型 API（OpenAI 兼容协议）。

```
PDF ──MinerU 解析──► Markdown ──清洗/分块──► LightRAG ──LLM 抽取──► 实体/关系图谱
                                                    └──Embedding──► 向量库
                                                                      │
                                                        查询：mix / hybrid / local / global / naive
```

## 开源说明

本仓库公开的是**代码 + 派生产物**，不包含论文原文与索引本体：

| 随仓库分发 | 不随仓库分发（见 `.gitignore`） |
|---|---|
| `scripts/` 全部脚本、`*.cmd` 包装、`README.md` | `docs/`（47 篇清洗后的论文正文）、`kb_storage/`（LightRAG 索引，含原文块）——**版权归各期刊/作者，不转载** |
| `toulmin/` 图尔敏论证库（1,470 条 claim）、`stance.csv` | `.env`（模型密钥）——请用 `.env.example` 复制填写 |
| `exports/` 实体/关系表、`analysis/` 分节索引、`manifest.json` 元数据 | `.venv/`、`logs/`、`*.npy`、`*.npz` 等本机环境与大缓存 |
| `bench/` 40 题六条件评测、240 条回答、判官评分与静态评分网站 | `docs/` 里的原文与 `kb_storage/` 需按下面流程自行重建 |

复现：把你有权限的 PDF 用 MinerU 解析成 `full.md` 放到 `build/mineru/`，再按本 README 的顺序跑
`prepare_docs.py → probe_api.py → build_kb.py → toulmin_* → bench 脚本`。

许可证：**MIT**（见 [LICENSE](LICENSE)）。

## 当前状态（2026-11-30 已建成）

| 项目 | 数值 |
|---|---|
| 入库文献 | **47 / 47**（0 失败），1,122 个文本块 |
| 图谱规模 | **15,961 个实体 / 24,765 条关系** |
| 存储体积 | 445 MB（`kb_storage\`） |
| 构建耗时 | 105 分钟（Qwen3.8-27B + BGE-M3，`LLM_MAX_ASYNC=4`） |
| 检索评测 | **Hit@1 = 0.846，Hit@3 = 1.000，Hit@5 = 1.000，MRR = 0.923**（13 道带标准答案的题） |
| 生成模型 | `Qwen3.8-27B-Coder390` @ `<LLM_BASE_URL>`（已关思考模式） |
| 向量模型 | `BAAI/bge-m3`（1024 维）@ `<EMBED_BASE_URL>` |

实体类型分布（前 8）：publication 2538、sedimentarystructure 1505、location 1489、process 1444、facies 1356、person 1275、depositionalsystem 1226、stratigraphicunit 817。

已知特性与遗留（不影响使用，可按需处理）：
- 图中约 3,800 个是**文献类实体**（publication / person，来自文内引用）。好处是能追“谁提出的”；若想要更纯的地质图谱，重建时可把这两类从 `GEOLOGY_ENTITY_TYPES` 里去掉。
- 实体去重只做了一部分（16,307 → 15,961）。完整去重有 1,055 组，但每次合并都会重写 200 MB+ 的向量库，速度过慢已中止；可择机用 `scripts\dedup_entities.py --apply` 分批再跑。
- `Wang_2018_Fluvial fan` 博士论文分章的 “Reference Cited” 子节当时未被剔除，库里有少量参考文献文本；`prepare_docs.py` 的正则已修好，重跑该篇即可去掉。

## 目录结构

```
ragkb\
├─ .venv\                    专用 Python 3.12 环境（已装 lightrag-hku 1.5.8 + api 组件）
├─ .env                      模型配置（由 probe_api.py 生成；目前尚未生成）
├─ docs\                     47 篇清洗后的 Markdown（H1=标题，H2+=章节）
├─ manifest.json             每篇的标题/作者/年份/DOI/PDF 路径/token 数
├─ eval\questions.json       检索评测题库（13 题，带期望命中的文献）
├─ toulmin\                  图尔敏论证层：claims.jsonl / claims.csv / report.md / 跨文献相似链接
├─ analysis\                 分节索引：sections.csv（1095 节，含 desc/interp 标注）+ sections_summary.md
├─ exports\                  导出目录（entities.csv / relations.csv / summary.md）
├─ kb_storage\               知识库本体（LightRAG 工作目录，构建后生成）
├─ logs\                     构建与查询日志
├─ report_prepare.txt        预处理报告（每篇 token 数、章节数、表格数）
├─ *.cmd                     双击可用的命令包装（setup-model / build-kb / ask-kb / status / eval / export / serve-kb）
└─ scripts\
   ├─ prepare_docs.py        MinerU full.md → docs/*.md（清洗、去参考文献、表格转 MD）
   ├─ kb_common.py           配置 / LLM 与 Embedding 封装（OpenAI 兼容 + Ollama）/ 分块器 / 地质实体类型
   ├─ probe_api.py           探测 API（自动识别 OpenAI 兼容 or Ollama）、测向量维度、写 .env、迷你抽取自检
   ├─ build_kb.py            增量构建（--dry-run / --limit / --only / --force / --reset）
   ├─ add_docs.py            追加零散 .md/.txt 到已有知识库（内容哈希做 id，幂等）
   ├─ ask_kb.py              命令行问答（多检索模式、引用片段、JSON 输出）
   ├─ eval_kb.py             检索召回评测（Hit@1/3/5、MRR）
   ├─ toulmin_extract.py     逐块抽取图尔敏论证结构（claim/grounds/warrant/…）
   ├─ toulmin_build.py       归一化 + 实体链接 + 报表 + 跨文献相似度
   ├─ toulmin_ground.py      二遍：给缺论据的 claim 补观测性证据
   ├─ ask_claims.py          查询 claim 库（筛选 / 语义问答）
   ├─ export_kb.py           导出实体/关系 CSV 与 Markdown 摘要
   ├─ section_index.py       生成全库分节索引（标注 description / interpretation）
   ├─ status.py              查看处理进度与图谱规模
   ├─ serve_kb.py            启动官方 WebUI + REST API
   ├─ mock_server.py         假 OpenAI 服务：无模型时跑通全链路
   └─ mock_ollama.py         假 Ollama 服务：验证原生接入分支
```

## 一、准备本机 API（需要你提供）

脚本支持两种接入方式，`probe_api.py` 会**自动识别**，你不用先声明：

| 接入方式 | 适用服务 | base-url 示例 |
|---|---|---|
| OpenAI 兼容（`/v1/*`） | vLLM、LM Studio、llama.cpp server、Xinference、OneAPI、Ollama 的 `/v1` | `http://127.0.0.1:8000/v1` |
| Ollama 原生（`/api/*`） | Ollama | `http://127.0.0.1:11434` |

> 模型建议：生成模型 ≥ 14B（Qwen2.5/Qwen3-32B、Llama-3.3-70B 等）且支持 8K 以上上下文；
> 向量模型建议 `bge-m3`(1024 维)、`Qwen3-Embedding-0.6B/4B`、`nomic-embed-text` 等。
> 抽取提示词约 2.1K token + 每块正文 ~0.9K token，**必须满足 4K 以上上下文**
> （Ollama 用户注意 `LLM_NUM_CTX` 默认给到 8192，可在 .env 里调大）。

一条命令完成探测 + 写配置 + 自检：

```powershell
cd E:\RAGK\ragkb

# OpenAI 兼容（vLLM / LM Studio / llama.cpp …）
.\.venv\Scripts\python.exe scripts\probe_api.py --base-url http://127.0.0.1:8000/v1 --selftest

# Ollama 原生
.\.venv\Scripts\python.exe scripts\probe_api.py --base-url http://127.0.0.1:11434 --selftest

# 指定模型 / 强制接入方式 / 指定上下文长度
.\.venv\Scripts\python.exe scripts\probe_api.py --base-url http://127.0.0.1:8000/v1 `
    --llm Qwen3-32B --embed bge-m3 --binding openai --selftest
```

自检会真的跑一次迷你抽取（几百 token），若输出 “✓ 自检通过”，说明模型能按 LightRAG
格式返回实体/关系，可以正式构建。若提示“连不上”，先确认服务已启动、端口正确。

向量模型若与生成模型不在同一服务，可以**先单独配置**（生成模型稍后再补）：

```powershell
.\.venv\Scripts\python.exe scripts\probe_api.py --embed-only `
    --embed-url <EMBED_BASE_URL> --embed BAAI/bge-m3
```

它会探测 `/v1/embeddings`（OpenAI 兼容）或 `/api/embed`（Ollama），实测向量维度后写回
`.env` 的 `EMBED_*`，不动 `LLM_*`。此时 `build_kb.py` 会提示缺少 `LLM_MODEL`，属正常。

## 二、构建知识库

```powershell
# 0) 先看分块规模（不调用任何模型，秒级）
.\.venv\Scripts\python.exe scripts\build_kb.py --dry-run

# 1) 先用 2 篇试跑，确认速度与抽取质量
.\.venv\Scripts\python.exe scripts\build_kb.py --limit 2

# 2) 看进度
.\.venv\Scripts\python.exe scripts\status.py --docs

# 3) 全量构建（可随时 Ctrl+C，重跑自动跳过已完成的文献）
.\.venv\Scripts\python.exe scripts\build_kb.py

# 只重做某几篇 / 强制重做 / 推倒重来
.\.venv\Scripts\python.exe scripts\build_kb.py --only Abels
.\.venv\Scripts\python.exe scripts\build_kb.py --force --limit 3
.\.venv\Scripts\python.exe scripts\build_kb.py --reset
```

当前语料规模：**47 篇 / 约 92 万 token / 1122 个文本块**（块上限 1200 token，均值 831）。
抽取调用约 1122 次（含 gleaning 最多 2 倍），中途结果有 LightRAG 的 LLM 缓存，
断点重跑不会重复消耗。

以后想往库里加新内容，两种方式：

```powershell
# A. 整篇文献：把清洗好的 md 放进 docs/，在 manifest.json 里加一条，再 build_kb.py
# B. 零散笔记/片段：直接追加，id 由内容哈希生成，重复运行自动跳过
.\.venv\Scripts\python.exe scripts\add_docs.py E:\somewhere\笔记.md --dry-run
.\.venv\Scripts\python.exe scripts\add_docs.py E:\somewhere\*.md
```

另外 `scripts\section_index.py` 会生成 `analysis\sections.csv`（全库 1095 个章节，
按标题关键词标注 description / interpretation / intro / methods …），可用于先看一眼
“描述-解释分节”在这批文献里的分布，再决定抽取策略。

## 三、查询

```powershell
# 默认 mix 模式（图谱 + 向量）
.\.venv\Scripts\python.exe scripts\ask_kb.py "潮汐影响的河流相沉积有哪些识别标志？" --show-refs

# 交互模式
.\.venv\Scripts\python.exe scripts\ask_kb.py

# 以实体为中心 / 以主题为中心 / 纯向量
.\.venv\Scripts\python.exe scripts\ask_kb.py "Willwood Formation 的旋回成因" --mode local --show-refs
.\.venv\Scripts\python.exe scripts\ask_kb.py "陆源碎屑供给的控制因素" --mode global

# 结构化输出（含引用与实体）
.\.venv\Scripts\python.exe scripts\ask_kb.py "下白垩统潮汐沉积" --json
```

中文提问没问题：实体描述以英文存储（抽取质量更稳），回答语言由查询提示词控制；
需要强制中文时加 `--instruction "用中文作答，并标注文献来源"`。

## 三·二五、评测与导出

建完库后建议先跑一次召回评测，确认检索质量（13 道题，期望文献写在 `eval/questions.json`）：

```powershell
.\.venv\Scripts\python.exe scripts\eval_kb.py                 # 或 eval.cmd
.\.venv\Scripts\python.exe scripts\eval_kb.py --mode local --verbose
```

输出 Hit@1 / Hit@3 / Hit@5 / MRR，并把每题命中位置写到 `eval/results_*.json`。
想加题就编辑 `eval/questions.json`：`expect` 填 `manifest.json` 里的 `doc_id`（可多个）。

导出实体/关系供人工核对或下游使用：

```powershell
.\.venv\Scripts\python.exe scripts\export_kb.py --format md   # 或 export.cmd
# 产出 exports\entities.csv、relations.csv、summary.md、summary.json
```

## 四、可选：Web 界面

同一份 `.env` 可以直接拉起 LightRAG 官方服务（WebUI + REST API，已装 `[api]` 依赖）：

```powershell
.\.venv\Scripts\python.exe scripts\serve_kb.py          # 或双击 serve-kb.cmd
# 浏览器打开 http://127.0.0.1:9621/webui
```

注意两点：
1. **同一时间只能有一个进程占用知识库目录**（LightRAG 的目录锁）。开 Web 服务时
   再跑 `build_kb.py` / `ask_kb.py` 会报 `WorkingDirectoryInUseError`，先停服务再跑。
2. WebUI 里上传的新文件走服务端自己的解析与分块流程，和本项目的 Markdown 分块不一致；
   新增文献建议走 `build_kb.py`（保持统一分块与引用可回溯）。

## 四·五、图尔敏论证层（47 篇已建）

在实体图谱之上另建的一层：抽取每篇文献中**解释性/论辩性**段落的主张及其论证结构。

| 指标 | 数值 |
|---|---|
| claim 总数 | **1,470** 条，覆盖 47/47 篇 |
| 带论据（grounds） | 1,364（93%），论据条目 2,144 |
| 有推理依据（warrant） | 1,449 |
| 有反驳/替代解释（rebuttal） | 176 |
| 有限定语（qualifier） | 1,137 |
| 类型分布 | interpretive 679 / causal 312 / mechanistic 202 / spatial 93 / comparative 76 / temporal 71 / methodological 24 / observational 13 |
| 模态分布 | asserted 887 / qualified 548 / hypothetical 35 |
| 可信度分级 | A 646 / B 770 / C 54 |
| 链接到主图谱实体 | 3,300 处 |
| 跨文献相似 claim | 969 条（相似度 ≥0.66 的候选对，用于找共识/分歧） |
| 立场判定 | **1,805 对**：different 1,459 / support 292 / **contradict 44** / refine 10 |
| warrant 原文有据 / 推断 | **1 / 1,469**（原文逐字匹配阈值 6 词以上） |
| claim 可在原文定位 | 1,248（85%） |
| grounds 全部可定位 | 1,312 条 claim（89%）；论据级：2,090/2,144 逐字定位（97.5%） |

```powershell
# 统计
.\.venv\Scripts\python.exe scripts\ask_claims.py --stats
# 跨文献矛盾 / 支持 / 细化
.\.venv\Scripts\python.exe scripts\ask_claims.py --contradictions --limit 10
.\.venv\Scripts\python.exe scripts\ask_claims.py --contradictions --relation support
# 按文献 / 实体 / 类型 / 模态筛选
.\.venv\Scripts\python.exe scripts\ask_claims.py --paper Abels --limit 10
.\.venv\Scripts\python.exe scripts\ask_claims.py --entity "Willwood Formation"
.\.venv\Scripts\python.exe scripts\ask_claims.py --type causal --modality qualified
# 语义问答（检索 claim 后让 LLM 作答，强制标注 claim_id）
.\.venv\Scripts\python.exe scripts\ask_claims.py --ask "Willwood 组旋回成因有哪些主张？证据是什么？"
```

**跨文献立场判定**（`scripts\toulmin_stance.py`）：拿 969 条 claim 之间的 1,805 个去重候选对，
让模型判定 `support / contradict / refine / different`，并给出理由和置信度。

| 关系 | 对数 | 含义 |
|---|---|---|
| different | 1,459 | 措辞相似但对象/区域/时代不同，不可比较（相似度候选的主要成分） |
| support | 292 | 相互印证或独立得出同一结论 |
| **contradict** | **44** | 互不兼容（相反解释、冲突数值、互斥机制） |
| refine | 10 | 同一现象，一方收窄/限定/扩展另一方 |

结果在 `toulmin\stance.csv`（对级明细）、`toulmin\stance_report.md`（矛盾与支持样例）、
`toulmin\stance_review.csv`（**人工抽检清单**，含空白的 `human_verdict` 列），
以及每条 claim 上的 `stance_links` 字段。重跑流程：

```powershell
.\.venv\Scripts\python.exe scripts\toulmin_stance.py                 # 判定（约 4 分钟）
.\.venv\Scripts\python.exe scripts\toulmin_stance.py --aggregate-only  # 只重算汇总
```

重跑流程（改提示词后）：

```powershell
.\.venv\Scripts\python.exe scripts\toulmin_extract.py            # 逐块抽结构（可断点续跑）
.\.venv\Scripts\python.exe scripts\toulmin_build.py              # 归一化 + 实体链接 + 报表
.\.venv\Scripts\python.exe scripts\toulmin_ground.py             # 给缺论据的 claim 补证据
.\.venv\Scripts\python.exe scripts\toulmin_fix_grounds.py        # 给补进来的论据做精确 span 定位
.\.venv\Scripts\python.exe scripts\toulmin_fix_warrant.py        # warrant 溯源 + source_based/quotable
.\.venv\Scripts\python.exe scripts\toulmin_build.py --embed-only --embed   # 跨文献相似 + 刷新统计
```

已知局限：**warrant 基本都是模型重构的推理前提**（字段 `warrant.source_based` 只有 1 条为真，其余 1,469 条找不到原文逐字依据），引用时必须写成“该文隐含的推理是……”，不能当作者原话；claim 与 grounds 多数是原文摘录（`quotable` 字段标明每条 claim 的 claim/grounds/warrant 能否直接引用，CSV 里也有同名列）；跨文献链接只做相似度候选，**没有做支持/矛盾判定**。

## 五、语料是怎么处理的

1. **解析**：沿用 `E:\RAGK\build\mineru\<doc_id>\full.md`（MinerU 云端版面还原结果，
   表格转 HTML、图注保留）。
2. **清洗**（`prepare_docs.py`）：
   - 去掉图片占位行，保留 `FIGURE n |` 图注；
   - `<table>` 转 Markdown 管道表（colspan 展开，失败则丢弃以免噪声）；
   - 删除 References / 致谢 / 基金 / 数据可用性 / 利益冲突 / 目录等章节；
   - 删除跨页重复页眉页脚、期刊样板句（Accepted Manuscript、Copyright 等）；
   - 规整连字、软连字符、多余空白；超长“一节挤一行”的段落按句切分。
3. **分块**（`kb_common.split_markdown`）：以段落/表格为单元，标题跟随正文，
   每块以 `[文献标题]` 面包屑开头；表格尽量整表保留。分块结果通过 LightRAG 的
   `chunking_func` 注入（`process_options="C"`），因此每块仍记录来源 PDF（`file_path`），
   查询引用可回溯到具体文献。
4. **抽取**：使用沉积学定制的实体类型（SedimentaryStructure / Facies / Lithology /
   DepositionalSystem / Process / StratigraphicUnit / TimeUnit / Location / Material /
   Measurement / Method / Concept …），比默认的人物-组织体系更适合本领域。

## 五·五、对比评测（bench）

六条件对比：C1 闭卷 / C2 RAG / C3 RAG+图谱 / C4 RAG+图谱+图尔敏 / C5 RAG+图尔敏 / C6 Oracle。

```powershell
.\.venv\Scripts\python.exe scripts\build_bench.py              # 生成 40 题（5 类 × 8）
.\.venv\Scripts\python.exe scripts\compare_eval.py --jobs 3    # 六条件跑批（约 20 分钟）
.\.venv\Scripts\python.exe scripts\compare_score.py            # 客观指标（bge-m3 相似度）
.\.venv\Scripts\python.exe scripts\judge_answers.py            # 判官评分（DeepSeek V4.1 Flash，约 15 分钟）
.\.venv\Scripts\python.exe scripts\build_site.py               # 打包评分网站数据
open-eval.cmd                                                  # 打开可视化评分页
```

**判官**：`scripts\judge_answers.py` 用 OpenCode Go 套餐的 `deepseek-v4.1-flash` 盲评
（不告诉它方案名），三维度打分（正确性/证据/覆盖，各 1–5）并标注是否含事实错误。
凭据读取 `~/.local/share/opencode/auth.json` 的 `opencode-go` 项，不落盘明文。

判官结果（合计 15 分）：C1 6.70 → C2 7.00 → C3 7.90 → **C4 8.75** → C5 8.43 → C6 12.85；
事实错误率 75% → 60% → 60% → **35%** → 50% → 17%。稳定性：20 条重评，合计分 MAE 0.79、r=0.94。

**评分网站** `bench\site\index.html`（双击即可，纯本地、无依赖）：左侧选题/筛题型，
右侧 6 个方案并排，按 1–5 打分、勾选"事实错误"、写备注；支持盲评模式、汇总页、
一键导出 `manual_scores.csv`。评分存在浏览器 localStorage，换机器前记得导出。

每张卡片底部还有**引用对照**：把答案里的 `[1]`、`[ee0b775f3ba19ab6-c0006]` 这类标记
解析成具体文献与原文片段，解析不到的直接标红（模型自造的编号）。

![评分网站](bench/site/preview.png)
![引用对照](bench/site/preview_cites.png)

40 题结果与解读见 [bench/report.md](bench/report.md)，人工复核表 `bench\review_sample.csv`。

**专家评分网站**（`open-expert.cmd` 打开 `bench\expert\site\index.html`）：三个任务标签页——
题目代表性 40 题、要点校验 10 题、答案盲评 10 题 × 6 份（A–F 打乱、方案名隐藏）。
评分存本机浏览器（按专家编号分开存），一键导出 4 个 CSV，放回 `bench\expert\` 后运行
`scripts\score_experts.py` 即得专家均分、专家间 ICC、专家与 LLM 判官的一致性。

## 六、常见问题

- **模型输出格式不听话 / 抽不到实体**：先用 `probe_api.py --selftest` 验证；
  小模型（<7B）常漏掉 `<|COMPLETE|>` 或把描述写进错误的列，建议换更大的模型。
- **速度太慢**：`--max-async 2` 下调并发可减轻本地显存抖动；`LLM_TIMEOUT` 调大避免长块超时。
- **显存不够**：调小 `.env` 里的 `CHUNK_TOKENS`（如 900）并重新 `--reset` 构建。
- **换向量模型**：向量维度变了必须 `--reset` 重建（旧向量无法混用）。
- **Ollama 用户**：确认 `ollama serve` 已运行，且 `ollama pull bge-m3`、`ollama pull qwen3:32b`；
  长文献块提取若被截断，把 `.env` 里的 `LLM_NUM_CTX` 调到 16384。
- **没有真实模型也想验证链路**：先启动假模型 `python scripts/mock_server.py`（OpenAI 兼容，8799）
  或 `python scripts/mock_ollama.py`（Ollama 原生，11499），再用对应 `--base-url` 跑一遍
  `probe_api.py --selftest`、`build_kb.py --limit 1`、`eval_kb.py`，可确认安装、分块、抽取、
  存储、查询、评测全部通。
