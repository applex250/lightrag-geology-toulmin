# 图尔敏论证结构 · 抽取样例

数据来自 `toulmin/claims.jsonl`（47 篇文献，1,470 条 claim）。每条 claim 记录的结构：

| 字段 | 含义 | 可引用性 |
|---|---|---|
| `claim` | 作者的主张（原文摘录） | ✅ 可引，`quotable.claim=true` |
| `grounds` | 论据，原文摘录 + `char_start/char_end` 字符定位 | ✅ 可引 |
| `warrant` | 从 grounds 走到 claim 的推理前提 | ❌ 模型重构（`source_based=false`），只能写成“该文隐含的推理是…” |
| `qualifiers` | 限定词 / 模态 | ✅ 原文词 |
| `rebuttals` | 反驳 / 替代解释 | ✅ 原文短语 |
| `backing` | 引用的文献（对 warrant 的支撑） | ✅ 原文引文 |
| `claim_type` | causal / mechanistic / interpretive / spatial / temporal / comparative / … | 模型分类 |
| `modality` | asserted / qualified / hypothetical | 模型标注 |
| `confidence` | A / B / C（模型给的可信度分级） | 模型标注 |

---

## 例 1 · 机制型 + 限定 + 反驳

**Tinterri et al. (2022)** · *Contained-Reflected Megaturbidites…* · `001c21cfb2c1454a-c0008`
`mechanistic` / `qualified` / `B`

> **Claim**　the first RL, which can be deposited by the tail rich in carbonaceous matter and mica of the upper turbulent flow bypassing the deposits of unit A. This bypass can be induced by lateral flow reflections rather than a well-developed reversing flow, since no well-developed reversing megaripples directed towards the southwest are present

**Grounds**（原文，char 1931–2013 / 2347–2480）
1. "no well-developed reversing megaripples directed towards the southwest are present"
2. "facies B1b in which megaripples directed towards northeast and southwest, i.e., roughly perpendicular to the primary flow, are common"

**Warrant**（模型推断）
> The absence of reversing megaripples indicates that bypass was caused by lateral reflections rather than a reversing flow.

| 要素 | 内容 |
|---|---|
| Qualifier | `can be deposited`；`can be induced` |
| Rebuttal | "rather than a well-developed reversing flow"（alternative_explanation） |
| Entities | RL · Unit A · upper turbulent flow · lateral flow reflections · Reversing Megaripples |

---

## 例 2 · 图件论据 + 文献依据 + 跨文献互证

**Tinterri et al. (2022)** · `001c21cfb2c1454a-c0037`
`mechanistic` / `qualified` / `B`

> **Claim**　This evidence can be interpreted as linked to an increase in deceleration and fallout rates and, more probably, to the collapse of the reversing-reflected flow that must occur in a pulsating way as testified by the alternation of laminated and massive units characterized by load casts near the bounding slope (see Postma et al., 2009; Tinterri et al., 2016).

**Grounds**
1. "progressive increase, towards the bounding slope, in thin massive units with basal load casts"（text，2422–2515）
2. "Fi 10"（figure，2521–2526）

**Warrant**（模型推断）
> The transition from laminated to massive structures with load casts indicates flow deceleration and collapse, characteristic of reversing-reflected turbidity currents.

| 要素 | 内容 |
|---|---|
| Qualifier | `more probably`；`near the bounding slope` |
| Rebuttal | "increase in deceleration and fallout rates"（alternative_explanation） |
| Backing | Postma et al., 2009；Tinterri et al., 2016 |
| 跨文献 | `support` ×2（`8d95f1c91fc9b58a-c0003` 0.90；`db141f629d2c19cb-c0014` 0.90） |

---

## 例 3 · 因果型，论据是“引文 + 露头分布”

**Tinterri et al. (2022)** · `001c21cfb2c1454a-c0007`
`causal` / `asserted` / `A`

> **Claim**　These types of variations can be induced by constructive and destructive interferences between internal wave trains, produced by lateral reflections against the basin margins, and the unidirectional turbidity current directed towards the north

**Grounds**
1. "Tinterri, 2011; Patel et al., 2021"（citation，1395–1429）
2. "facies A4 is well developed to the south of the following tectonic structures: Verghereto (Log 4), Lamone (Logs 13, 14, 15) and Diaterna anticline (Logs 21, 22)"（text，1440–1600）

**Warrant**（模型推断）
> Interference between internal wave trains from lateral reflections and the main turbidity current flow induces variations in flow velocity and turbulence energy.

| 要素 | 内容 |
|---|---|
| Qualifier | —（`asserted`） |
| Rebuttal | — |
| Backing | Tinterri, 2011；Patel et al., 2021 |
| Entities | internal wave trains · lateral reflections · basin margins · Turbidity Current |

---

## 例 4 · 时间型，论据是测年数据

**Englert et al. (2020)** · `5f14822fcef0c7dc-c0001`
`temporal` / `asserted` / `A`

> **Claim**　We document five phases of submarine-channel evolution over 16.0 ± 1.7 m.y. including: an initial phase dominated by incision, sediment bypass, and limited deposition (phase 1); followed by increasingly shorter and more rapid phases of deposition on the slope by laterally migrating (phase 2) and aggrading channels (phase 3); a long period of deep incision (phase 4); and a final rapid phase of vertical channel aggradation (phase 5).

**Grounds**
1. "Twelve detrital zircon samples (n = 300/ sample) were used to calculate maximum depositional ages, which identified a new age range for the succession from ca. 79 to 63 Ma."（data，1131–1303）
2. "horizontally to vertically aligned channel-fill stacking patterns in a Nanaimo Group channel system exposed on Hornby and Denman Islands, British Columbia, Canada"（text，967–1129）

**Warrant**（模型推断）
> Detrital zircon maximum depositional ages combined with stratigraphic stacking patterns allow the temporal sequencing of channel evolution phases.

| 要素 | 内容 |
|---|---|
| Qualifier | `over 16.0 ± 1.7 m.y.` |
| Rebuttal / Backing | — |
| 出处分节 | `[The evolution of submarine slope-channel systems…]` |

---

## 例 5 · 空间型（相带归属）

**Peng et al. (2017)** · `0a767b18365d0ad6-c0004`
`spatial` / `asserted` / `A`

> **Claim**　The very large collapse blocks of consolidated hummocky and swaley cross-stratified sandstones (Facies F1) strongly support that the setting was below the shelf edge and not landward of the shelf edge.

**Grounds**
1. "The upper slope environment was dominated by muddy and sandy turbidites, debrites and blocks collapsed from the outer shelf (Figs 2 and 3)."（text，909–1048）
2. "The abundance of turbidites, debrites, slumped blocks and other soft-sediment deformed units (Facies F1 to F6) all suggest that the lower part of the study succession, was situated in the upper-slope environment."（text，1477–1689）

**Warrant**（模型推断）
> The presence of large collapse blocks of consolidated shelf-edge deposits indicates a depositional setting below the shelf edge rather than landward of it.

| 要素 | 内容 |
|---|---|
| Qualifier | `strongly support` |
| Rebuttal / Backing | — |

---

## 例 6 · 比较型（“不只在…也在…”）

**Tinterri et al. (2022)** · `001c21cfb2c1454a-c0031`
`comparative` / `asserted` / `A`

> **Claim**　Contained-reflected beds characterized by thin massive units with load structures can be present not only in small-scale confined basin, as indicated by Patacci et al. (2015), but also in relatively large basins as in the case of the MAF beds deposited in a foredeep and M. Cassio and Solignano helminthoid flysches deposited in an ocean basin.

**Grounds**
1. "MAF beds deposited in a foredeep and M. Cassio and Solignano helminthoid flysches deposited in an ocean basin"（text，2232–2341）
2. "data coming from the MAF and MT5 megaturbidite in the Pyrenees show that these massive units within the strata become more and more evident as the degree of tectonic confinement versus flow volume increases"（text，2506–2712）

**Warrant**（模型推断）
> The occurrence of contained-reflected beds is not restricted to small, confined basins but can also occur in large foredeep and oceanic basins, indicating that basin scale is not the primary controlling factor for their formation.

| 要素 | 内容 |
|---|---|
| Qualifier | — |
| Rebuttal | — |
| Backing | Patacci et al. (2015) |

---

## 读这些例子时的三个提醒

1. **别把 warrant 当作者原话**：六例的 `warrant` 全部是模型补写的（`source_based=false`），只能作为“这条主张隐含的推理前提”来读。1,470 条里只有 1 条能在原文找到逐字对应。
2. **grounds 的“原文”强度不一**：`evidence_type` 有 `text / citation / figure / data` 之分——`citation` 只是参考文献标记，`figure` 是图号指针，不是可引用句子。
3. **被标注的 `rebuttal` 不一定是真正的反驳**：例如例 1 的 “rather than a well-developed reversing flow” 其实是作者在排除替代解释，属于 qualified claim 的一部分，不是别人提出的反驳。
