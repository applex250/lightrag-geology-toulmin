# 图尔敏抽取样例 · 完整字段版

来源：`toulmin/claims.jsonl`。每条记录的全部字段照录，不截断。

## 例 1 · `001c21cfb2c1454a-c0008`

**Tinterri et al. (2022)** · Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysches (Northern Apennines, Italy) and Hecho Group (South-Western Pyrenees)

| 字段 | 值 |
|---|---|
| claim_id | `001c21cfb2c1454a-c0008` |
| doc_id | `001c21cfb2c1454a` |
| authors / year | Tinterri et al. / 2022 |
| pdf | Tinterri et al._2022_Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminth.pdf |
| chunk_id | `001c21cfb2c1454a-chunk-007` |
| section | [Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysch] |
| claim_type / modality / confidence | mechanistic / qualified / B |
| claim 字符定位 | 1679 – 1735（chunk 内） |
| quotable | claim=True · grounds=all · warrant=False |

**Claim**

> the first RL, which can be deposited by the tail rich in carbonaceous matter and mica of the upper turbulent flow bypassing the deposits of unit A. This bypass can be induced by lateral flow reflections rather than a well-developed reversing flow, since no well-developed reversing megaripples directed towards the southwest are present

**Qualifiers**：`can be deposited`；`can be induced`

**Grounds**

| # | text | evidence_type | source | char_start | char_end | span_type | located |
|---|---|---|---|---|---|---|---|
| 1 | no well-developed reversing megaripples directed towards the southwest are present | text | second-pass | 1931 | 2013 | exact | True |
| 2 | facies B1b in which megaripples directed towards northeast and southwest, i.e., roughly perpendicular to the primary flow, are common | text | second-pass | 2347 | 2480 | exact | True |

**Warrant**（模型推断）

> The absence of reversing megaripples indicates that bypass was caused by lateral reflections rather than a reversing flow.

- `source_based`: False
- `span`: None

**Backing**：—

**Rebuttals**

| text | type |
|---|---|
| rather than a well-developed reversing flow | alternative_explanation |

**Entities**

| name | graph | type |
|---|---|---|
| RL | None | None |
| unit A | Unit A | stratigraphicunit |
| upper turbulent flow | None | None |
| lateral flow reflections | None | None |
| reversing megaripples | Reversing Megaripples | sedimentarystructure |

**related_claims**（跨文献相似候选）

| claim_id | sim | doc_id |
|---|---|---|
| `db141f629d2c19cb-c0020` | 0.66 | `db141f629d2c19cb` |

**stance_links**（共 1 条）

| claim_id | relation | confidence | direction | reason |
|---|---|---|---|---|
| `db141f629d2c19cb-c0020` | different | 0.95 | A_to_B | Claim A discusses specific field observations of bypass in the Marnoso-arenacea Formation; Claim B describes experimental channel dynamics. |

<details><summary>原始 JSON</summary>

```json
{
 "claim_id": "001c21cfb2c1454a-c0008",
 "doc_id": "001c21cfb2c1454a",
 "doc_title": "Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysches (Northern Apennines, Italy) and Hecho Group (South-Western Pyrenees)",
 "year": 2022,
 "pdf": "Tinterri et al._2022_Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminth.pdf",
 "chunk_id": "001c21cfb2c1454a-chunk-007",
 "section": "[Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysch]",
 "claim": "the first RL, which can be deposited by the tail rich in carbonaceous matter and mica of the upper turbulent flow bypassing the deposits of unit A. This bypass can be induced by lateral flow reflections rather than a well-developed reversing flow, since no well-developed reversing megaripples directed towards the southwest are present",
 "claim_type": "mechanistic",
 "modality": "qualified",
 "confidence": "B",
 "qualifiers": [
  "can be deposited",
  "can be induced"
 ],
 "grounds": [
  {
   "text": "no well-developed reversing megaripples directed towards the southwest are present",
   "evidence_type": "text",
   "source": "second-pass",
   "char_start": 1931,
   "char_end": 2013,
   "located": true,
   "span_type": "exact"
  },
  {
   "text": "facies B1b in which megaripples directed towards northeast and southwest, i.e., roughly perpendicular to the primary flow, are common",
   "evidence_type": "text",
   "source": "second-pass",
   "char_start": 2347,
   "char_end": 2480,
   "located": true,
   "span_type": "exact"
  }
 ],
 "warrant": {
  "text": "The absence of reversing megaripples indicates that bypass was caused by lateral reflections rather than a reversing flow.",
  "span": null,
  "source_based": false
 },
 "backing": [],
 "rebuttals": [
  {
   "text": "rather than a well-developed reversing flow",
   "type": "alternative_explanation"
  }
 ],
 "entities": [
  {
   "name": "RL",
   "graph": null,
   "type": null
  },
  {
   "name": "unit A",
   "graph": "Unit A",
   "type": "stratigraphicunit"
  },
  {
   "name": "upper turbulent flow",
   "graph": null,
   "type": null
  },
  {
   "name": "lateral flow reflections",
   "graph": null,
   "type": null
  },
  {
   "name": "reversing megaripples",
   "graph": "Reversing Megaripples",
   "type": "sedimentarystructure"
  }
 ],
 "char_start": 1679,
 "char_end": 1735,
 "related_claims": [
  {
   "claim_id": "db141f629d2c19cb-c0020",
   "sim": 0.66,
   "doc_id": "db141f629d2c19cb"
  }
 ],
 "authors": "Tinterri et al.",
 "quotable": {
  "claim": true,
  "grounds": "all",
  "warrant": false
 },
 "stance_links": [
  {
   "claim_id": "db141f629d2c19cb-c0020",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses specific field observations of bypass in the Marnoso-arenacea Formation; Claim B describes experimental channel dynamics.",
   "direction": "A_to_B"
  }
 ]
}
```
</details>

---

## 例 2 · `001c21cfb2c1454a-c0037`

**Tinterri et al. (2022)** · Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysches (Northern Apennines, Italy) and Hecho Group (South-Western Pyrenees)

| 字段 | 值 |
|---|---|
| claim_id | `001c21cfb2c1454a-c0037` |
| doc_id | `001c21cfb2c1454a` |
| authors / year | Tinterri et al. / 2022 |
| pdf | Tinterri et al._2022_Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminth.pdf |
| chunk_id | `001c21cfb2c1454a-chunk-013` |
| section | [Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysch] |
| claim_type / modality / confidence | mechanistic / qualified / B |
| claim 字符定位 | 2529 – 2888（chunk 内） |
| quotable | claim=True · grounds=all · warrant=False |

**Claim**

> This evidence can be interpreted as linked to an increase in deceleration and fallout rates and, more probably, to the collapse of the reversing-reflected flow that must occur in a pulsating way as testified by the alternation of laminated and massive units characterized by load casts near the bounding slope (see Postma et al., 2009; Tinterri et al., 2016).

**Qualifiers**：`more probably`；`near the bounding slope`

**Grounds**

| # | text | evidence_type | source | char_start | char_end | span_type | located |
|---|---|---|---|---|---|---|---|
| 1 | progressive increase, towards the bounding slope, in thin massive units with basal load casts | text | this passage | 2422 | 2515 | exact | None |
| 2 | Fi 10 | figure | Figure 10 | 2521 | 2526 | exact | None |

**Warrant**（模型推断）

> The transition from laminated to massive structures with load casts indicates flow deceleration and collapse, characteristic of reversing-reflected turbidity currents.

- `source_based`: False
- `span`: None

**Backing**：Postma et al., 2009（surface: Postma et al., 2009）；Tinterri et al., 2016（surface: Tinterri et al., 2016）

**Rebuttals**

| text | type |
|---|---|
| increase in deceleration and fallout rates | alternative_explanation |

**Entities**

| name | graph | type |
|---|---|---|
| reversing-reflected flow | None | None |
| load casts | Load Casts | sedimentarystructure |
| bounding slope | Bounding Slope | location |
| Marnoso-arenacea Formation | Marnoso-arenacea Formation | stratigraphicunit |

**related_claims**（跨文献相似候选）

| claim_id | sim | doc_id |
|---|---|---|
| `45816ff3af16d12e-c0022` | 0.731 | `45816ff3af16d12e` |
| `a3106b06b11ea9c7-c0011` | 0.725 | `a3106b06b11ea9c7` |
| `8d95f1c91fc9b58a-c0003` | 0.713 | `8d95f1c91fc9b58a` |

**stance_links**（共 11 条）

| claim_id | relation | confidence | direction | reason |
|---|---|---|---|---|
| `45816ff3af16d12e-c0022` | different | 0.95 | A_to_B | Claim A discusses turbidite flow collapse; Claim B discusses waning flood flow and dune formation. |
| `776731eacf8e37fe-c0012` | different | 0.95 | A_to_B | Claim A discusses reversing-reflected flow collapse in megaturbidites; Claim B discusses chute-and-pool bedforms and backset laminae. |
| `8d95f1c91fc9b58a-c0003` | support | 0.9 | B_to_A | Both attribute massive units with load casts to flow collapse, with B citing Jobe et al. (2012) supporting A's interpretation. |
| `db141f629d2c19cb-c0006` | different | 0.95 | A_to_B | Claim A discusses flow collapse in natural megaturbidites; Claim B discusses flow acceleration in experimental topography. |
| `a3106b06b11ea9c7-c0011` | different | 0.95 | A_to_B | Claim A links deceleration to flow collapse in a specific formation; Claim B links it to flow expansion generally. |
| `db141f629d2c19cb-c0009` | different | 0.95 | A_to_B | Claim A discusses flow collapse in natural megaturbidites; Claim B discusses ridge formation in experimental flows. |
| `8d95f1c91fc9b58a-c0015` | different | 0.95 | A_to_B | Claim A discusses turbidite flow dynamics in the Marnoso-arenacea Formation; Claim B discusses aggradation in the Ganges River. |
| `db141f629d2c19cb-c0013` | different | 0.95 | A_to_B | Claim A discusses reversing-reflected flows in natural megaturbidites; Claim B discusses deceleration against a barrier in experimental confined flows. |
| `db141f629d2c19cb-c0017` | different | 0.95 | A_to_B | Claim A discusses vertical stratification and flow collapse; Claim B discusses lateral thinning and flow expansion. |
| `db141f629d2c19cb-c0014` | support | 0.9 | A_to_B | Both attribute distal sedimentary features (massive units/thickening) to flow deceleration and increased fallout rates. |
| `db141f629d2c19cb-c0036` | different | 0.95 | A_to_B | Claim A discusses natural turbidite flow collapse; Claim B discusses experimental pyroclastic density currents and backset steepening. |

<details><summary>原始 JSON</summary>

```json
{
 "claim_id": "001c21cfb2c1454a-c0037",
 "doc_id": "001c21cfb2c1454a",
 "doc_title": "Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysches (Northern Apennines, Italy) and Hecho Group (South-Western Pyrenees)",
 "year": 2022,
 "pdf": "Tinterri et al._2022_Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminth.pdf",
 "chunk_id": "001c21cfb2c1454a-chunk-013",
 "section": "[Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysch]",
 "claim": "This evidence can be interpreted as linked to an increase in deceleration and fallout rates and, more probably, to the collapse of the reversing-reflected flow that must occur in a pulsating way as testified by the alternation of laminated and massive units characterized by load casts near the bounding slope (see Postma et al., 2009; Tinterri et al., 2016).",
 "claim_type": "mechanistic",
 "modality": "qualified",
 "confidence": "B",
 "qualifiers": [
  "more probably",
  "near the bounding slope"
 ],
 "grounds": [
  {
   "text": "progressive increase, towards the bounding slope, in thin massive units with basal load casts",
   "evidence_type": "text",
   "source": "this passage",
   "char_start": 2422,
   "char_end": 2515,
   "span_type": "exact"
  },
  {
   "text": "Fi 10",
   "evidence_type": "figure",
   "source": "Figure 10",
   "char_start": 2521,
   "char_end": 2526,
   "span_type": "exact"
  }
 ],
 "warrant": {
  "text": "The transition from laminated to massive structures with load casts indicates flow deceleration and collapse, characteristic of reversing-reflected turbidity currents.",
  "span": null,
  "source_based": false
 },
 "backing": [
  {
   "citation": "Postma et al., 2009",
   "surface": "Postma et al., 2009"
  },
  {
   "citation": "Tinterri et al., 2016",
   "surface": "Tinterri et al., 2016"
  }
 ],
 "rebuttals": [
  {
   "text": "increase in deceleration and fallout rates",
   "type": "alternative_explanation"
  }
 ],
 "entities": [
  {
   "name": "reversing-reflected flow",
   "graph": null,
   "type": null
  },
  {
   "name": "load casts",
   "graph": "Load Casts",
   "type": "sedimentarystructure"
  },
  {
   "name": "bounding slope",
   "graph": "Bounding Slope",
   "type": "location"
  },
  {
   "name": "Marnoso-arenacea Formation",
   "graph": "Marnoso-arenacea Formation",
   "type": "stratigraphicunit"
  }
 ],
 "char_start": 2529,
 "char_end": 2888,
 "related_claims": [
  {
   "claim_id": "45816ff3af16d12e-c0022",
   "sim": 0.731,
   "doc_id": "45816ff3af16d12e"
  },
  {
   "claim_id": "a3106b06b11ea9c7-c0011",
   "sim": 0.725,
   "doc_id": "a3106b06b11ea9c7"
  },
  {
   "claim_id": "8d95f1c91fc9b58a-c0003",
   "sim": 0.713,
   "doc_id": "8d95f1c91fc9b58a"
  }
 ],
 "authors": "Tinterri et al.",
 "quotable": {
  "claim": true,
  "grounds": "all",
  "warrant": false
 },
 "stance_links": [
  {
   "claim_id": "45816ff3af16d12e-c0022",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses turbidite flow collapse; Claim B discusses waning flood flow and dune formation.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "776731eacf8e37fe-c0012",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses reversing-reflected flow collapse in megaturbidites; Claim B discusses chute-and-pool bedforms and backset laminae.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "8d95f1c91fc9b58a-c0003",
   "relation": "support",
   "confidence": 0.9,
   "reason": "Both attribute massive units with load casts to flow collapse, with B citing Jobe et al. (2012) supporting A's interpretation.",
   "direction": "B_to_A"
  },
  {
   "claim_id": "db141f629d2c19cb-c0006",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses flow collapse in natural megaturbidites; Claim B discusses flow acceleration in experimental topography.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "a3106b06b11ea9c7-c0011",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A links deceleration to flow collapse in a specific formation; Claim B links it to flow expansion generally.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "db141f629d2c19cb-c0009",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses flow collapse in natural megaturbidites; Claim B discusses ridge formation in experimental flows.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "8d95f1c91fc9b58a-c0015",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses turbidite flow dynamics in the Marnoso-arenacea Formation; Claim B discusses aggradation in the Ganges River.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "db141f629d2c19cb-c0013",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses reversing-reflected flows in natural megaturbidites; Claim B discusses deceleration against a barrier in experimental confined flows.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "db141f629d2c19cb-c0017",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses vertical stratification and flow collapse; Claim B discusses lateral thinning and flow expansion.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "db141f629d2c19cb-c0014",
   "relation": "support",
   "confidence": 0.9,
   "reason": "Both attribute distal sedimentary features (massive units/thickening) to flow deceleration and increased fallout rates.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "db141f629d2c19cb-c0036",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses natural turbidite flow collapse; Claim B discusses experimental pyroclastic density currents and backset steepening.",
   "direction": "A_to_B"
  }
 ]
}
```
</details>

---

## 例 3 · `001c21cfb2c1454a-c0007`

**Tinterri et al. (2022)** · Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysches (Northern Apennines, Italy) and Hecho Group (South-Western Pyrenees)

| 字段 | 值 |
|---|---|
| claim_id | `001c21cfb2c1454a-c0007` |
| doc_id | `001c21cfb2c1454a` |
| authors / year | Tinterri et al. / 2022 |
| pdf | Tinterri et al._2022_Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminth.pdf |
| chunk_id | `001c21cfb2c1454a-chunk-007` |
| section | [Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysch] |
| claim_type / modality / confidence | causal / asserted / A |
| claim 字符定位 | 1150 – 1393（chunk 内） |
| quotable | claim=True · grounds=all · warrant=False |

**Claim**

> These types of variations can be induced by constructive and destructive interferences between internal wave trains, produced by lateral reflections against the basin margins, and the unidirectional turbidity current directed towards the north

**Qualifiers**：—

**Grounds**

| # | text | evidence_type | source | char_start | char_end | span_type | located |
|---|---|---|---|---|---|---|---|
| 1 | Tinterri, 2011; Patel et al., 2021 | citation | second-pass | 1395 | 1429 | exact | True |
| 2 | facies A4 is well developed to the south of the following tectonic structures: Verghereto (Log 4), Lamone (Logs 13, 14, 15) and Diaterna anticline (Logs 21, 22) | text | second-pass | 1440 | 1600 | exact | True |

**Warrant**（模型推断）

> Interference between internal wave trains from lateral reflections and the main turbidity current flow induces variations in flow velocity and turbulence energy.

- `source_based`: False
- `span`: None

**Backing**：Tinterri, 2011（surface: Tinterri, 2011）；Patel et al., 2021（surface: Patel et al., 2021）

**Rebuttals**：—

**Entities**

| name | graph | type |
|---|---|---|
| internal wave trains | None | None |
| lateral reflections | None | None |
| basin margins | None | None |
| turbidity current | Turbidity Current | process |

**related_claims**（跨文献相似候选）

| claim_id | sim | doc_id |
|---|---|---|
| `6eec107c11a70829-c0033` | 0.67 | `6eec107c11a70829` |
| `0b73187ae3195eeb-c0017` | 0.668 | `0b73187ae3195eeb` |
| `f99285bf5a4d817c-c0002` | 0.661 | `f99285bf5a4d817c` |

**stance_links**（共 3 条）

| claim_id | relation | confidence | direction | reason |
|---|---|---|---|---|
| `0b73187ae3195eeb-c0017` | different | 0.95 | A_to_B | Claim A discusses wave interference mechanisms in a specific formation; Claim B describes sedimentary structures indicating high-density currents in a different context. |
| `f99285bf5a4d817c-c0002` | different | 0.95 | A_to_B | Claim A discusses internal wave interference in turbidites; Claim B discusses tidal modulation of wave deposition. |
| `6eec107c11a70829-c0033` | different | 0.95 | A_to_B | Claim A discusses internal wave interference in turbidity currents; Claim B discusses sediment sourcing via canyons and mass wasting. |

<details><summary>原始 JSON</summary>

```json
{
 "claim_id": "001c21cfb2c1454a-c0007",
 "doc_id": "001c21cfb2c1454a",
 "doc_title": "Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysches (Northern Apennines, Italy) and Hecho Group (South-Western Pyrenees)",
 "year": 2022,
 "pdf": "Tinterri et al._2022_Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminth.pdf",
 "chunk_id": "001c21cfb2c1454a-chunk-007",
 "section": "[Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysch]",
 "claim": "These types of variations can be induced by constructive and destructive interferences between internal wave trains, produced by lateral reflections against the basin margins, and the unidirectional turbidity current directed towards the north",
 "claim_type": "causal",
 "modality": "asserted",
 "confidence": "A",
 "qualifiers": [],
 "grounds": [
  {
   "text": "Tinterri, 2011; Patel et al., 2021",
   "evidence_type": "citation",
   "source": "second-pass",
   "char_start": 1395,
   "char_end": 1429,
   "located": true,
   "span_type": "exact"
  },
  {
   "text": "facies A4 is well developed to the south of the following tectonic structures: Verghereto (Log 4), Lamone (Logs 13, 14, 15) and Diaterna anticline (Logs 21, 22)",
   "evidence_type": "text",
   "source": "second-pass",
   "char_start": 1440,
   "char_end": 1600,
   "located": true,
   "span_type": "exact"
  }
 ],
 "warrant": {
  "text": "Interference between internal wave trains from lateral reflections and the main turbidity current flow induces variations in flow velocity and turbulence energy.",
  "span": null,
  "source_based": false
 },
 "backing": [
  {
   "citation": "Tinterri, 2011",
   "surface": "Tinterri, 2011"
  },
  {
   "citation": "Patel et al., 2021",
   "surface": "Patel et al., 2021"
  }
 ],
 "rebuttals": [],
 "entities": [
  {
   "name": "internal wave trains",
   "graph": null,
   "type": null
  },
  {
   "name": "lateral reflections",
   "graph": null,
   "type": null
  },
  {
   "name": "basin margins",
   "graph": null,
   "type": null
  },
  {
   "name": "turbidity current",
   "graph": "Turbidity Current",
   "type": "process"
  }
 ],
 "char_start": 1150,
 "char_end": 1393,
 "related_claims": [
  {
   "claim_id": "6eec107c11a70829-c0033",
   "sim": 0.67,
   "doc_id": "6eec107c11a70829"
  },
  {
   "claim_id": "0b73187ae3195eeb-c0017",
   "sim": 0.668,
   "doc_id": "0b73187ae3195eeb"
  },
  {
   "claim_id": "f99285bf5a4d817c-c0002",
   "sim": 0.661,
   "doc_id": "f99285bf5a4d817c"
  }
 ],
 "authors": "Tinterri et al.",
 "quotable": {
  "claim": true,
  "grounds": "all",
  "warrant": false
 },
 "stance_links": [
  {
   "claim_id": "0b73187ae3195eeb-c0017",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses wave interference mechanisms in a specific formation; Claim B describes sedimentary structures indicating high-density currents in a different context.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "f99285bf5a4d817c-c0002",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses internal wave interference in turbidites; Claim B discusses tidal modulation of wave deposition.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "6eec107c11a70829-c0033",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A discusses internal wave interference in turbidity currents; Claim B discusses sediment sourcing via canyons and mass wasting.",
   "direction": "A_to_B"
  }
 ]
}
```
</details>

---

## 例 4 · `5f14822fcef0c7dc-c0001`

**Englert et al. (2020)** · The evolution of submarine slope-channel systems: Timing of incision, bypass, and aggradation in Late Cretaceous Nanaimo Group channel-system strata, British Columbia, Canada

| 字段 | 值 |
|---|---|
| claim_id | `5f14822fcef0c7dc-c0001` |
| doc_id | `5f14822fcef0c7dc` |
| authors / year | Englert et al. / 2020 |
| pdf | Englert et al._2020_The evolution of submarine slope-channel systems Timing of incision, bypass, and aggradation in Lat.pdf |
| chunk_id | `5f14822fcef0c7dc-chunk-000` |
| section | [The evolution of submarine slope-channel systems: Timing of incision, bypass, and aggradation in Late Cretaceo] |
| claim_type / modality / confidence | temporal / asserted / A |
| claim 字符定位 | 1304 – 1739（chunk 内） |
| quotable | claim=True · grounds=all · warrant=False |

**Claim**

> We document five phases of submarine-channel evolution over 16.0 ± 1.7 m.y. including: an initial phase dominated by incision, sediment bypass, and limited deposition (phase 1); followed by increasingly shorter and more rapid phases of deposition on the slope by laterally migrating (phase 2) and aggrading channels (phase 3); a long period of deep incision (phase 4); and a final rapid phase of vertical channel aggradation (phase 5).

**Qualifiers**：`over 16.0 ± 1.7 m.y.`

**Grounds**

| # | text | evidence_type | source | char_start | char_end | span_type | located |
|---|---|---|---|---|---|---|---|
| 1 | Twelve detrital zircon samples (n = 300/ sample) were used to calculate maximum depositional ages, which identified a new age range for the succession from ca. 79 to 63 Ma. | data | this passage | 1131 | 1303 | exact | None |
| 2 | horizontally to vertically aligned channel-fill stacking patterns in a Nanaimo Group channel system exposed on Hornby and Denman Islands, British Columbia, Canada | text | this passage | 967 | 1129 | exact | None |

**Warrant**（模型推断）

> Detrital zircon maximum depositional ages combined with stratigraphic stacking patterns allow the temporal sequencing of channel evolution phases.

- `source_based`: False
- `span`: None

**Backing**：—

**Rebuttals**：—

**Entities**

| name | graph | type |
|---|---|---|
| submarine-channel evolution | None | None |
| Nanaimo Group | Nanaimo Group | stratigraphicunit |
| Hornby and Denman Islands | Hornby And Denman Islands | location |
| detrital zircon samples | None | None |

**related_claims**（跨文献相似候选）

| claim_id | sim | doc_id |
|---|---|---|
| `b8bf18a57cbb7944-c0015` | 0.677 | `b8bf18a57cbb7944` |
| `2cc0079c07c89784-c0037` | 0.666 | `2cc0079c07c89784` |
| `db141f629d2c19cb-c0020` | 0.662 | `db141f629d2c19cb` |

**stance_links**（共 3 条）

| claim_id | relation | confidence | direction | reason |
|---|---|---|---|---|
| `2cc0079c07c89784-c0037` | different | 0.95 | A_to_B | Claim A focuses on cyclic step bedforms; Claim B describes long-term channel evolution phases. |
| `b8bf18a57cbb7944-c0015` | different | 0.95 | A_to_B | Claim A describes submarine slope-channel evolution; Claim B describes fluvial avulsion processes in the Willwood Formation. |
| `db141f629d2c19cb-c0020` | different | 0.95 | A_to_B | Claim A describes a 16 Myr geological evolution of slope channels; Claim B describes a single experimental bypass/aggradation event. |

<details><summary>原始 JSON</summary>

```json
{
 "claim_id": "5f14822fcef0c7dc-c0001",
 "doc_id": "5f14822fcef0c7dc",
 "doc_title": "The evolution of submarine slope-channel systems: Timing of incision, bypass, and aggradation in Late Cretaceous Nanaimo Group channel-system strata, British Columbia, Canada",
 "year": 2020,
 "pdf": "Englert et al._2020_The evolution of submarine slope-channel systems Timing of incision, bypass, and aggradation in Lat.pdf",
 "chunk_id": "5f14822fcef0c7dc-chunk-000",
 "section": "[The evolution of submarine slope-channel systems: Timing of incision, bypass, and aggradation in Late Cretaceo]",
 "claim": "We document five phases of submarine-channel evolution over 16.0 ± 1.7 m.y. including: an initial phase dominated by incision, sediment bypass, and limited deposition (phase 1); followed by increasingly shorter and more rapid phases of deposition on the slope by laterally migrating (phase 2) and aggrading channels (phase 3); a long period of deep incision (phase 4); and a final rapid phase of vertical channel aggradation (phase 5).",
 "claim_type": "temporal",
 "modality": "asserted",
 "confidence": "A",
 "qualifiers": [
  "over 16.0 ± 1.7 m.y."
 ],
 "grounds": [
  {
   "text": "Twelve detrital zircon samples (n = 300/ sample) were used to calculate maximum depositional ages, which identified a new age range for the succession from ca. 79 to 63 Ma.",
   "evidence_type": "data",
   "source": "this passage",
   "char_start": 1131,
   "char_end": 1303,
   "span_type": "exact"
  },
  {
   "text": "horizontally to vertically aligned channel-fill stacking patterns in a Nanaimo Group channel system exposed on Hornby and Denman Islands, British Columbia, Canada",
   "evidence_type": "text",
   "source": "this passage",
   "char_start": 967,
   "char_end": 1129,
   "span_type": "exact"
  }
 ],
 "warrant": {
  "text": "Detrital zircon maximum depositional ages combined with stratigraphic stacking patterns allow the temporal sequencing of channel evolution phases.",
  "span": null,
  "source_based": false
 },
 "backing": [],
 "rebuttals": [],
 "entities": [
  {
   "name": "submarine-channel evolution",
   "graph": null,
   "type": null
  },
  {
   "name": "Nanaimo Group",
   "graph": "Nanaimo Group",
   "type": "stratigraphicunit"
  },
  {
   "name": "Hornby and Denman Islands",
   "graph": "Hornby And Denman Islands",
   "type": "location"
  },
  {
   "name": "detrital zircon samples",
   "graph": null,
   "type": null
  }
 ],
 "char_start": 1304,
 "char_end": 1739,
 "related_claims": [
  {
   "claim_id": "b8bf18a57cbb7944-c0015",
   "sim": 0.677,
   "doc_id": "b8bf18a57cbb7944"
  },
  {
   "claim_id": "2cc0079c07c89784-c0037",
   "sim": 0.666,
   "doc_id": "2cc0079c07c89784"
  },
  {
   "claim_id": "db141f629d2c19cb-c0020",
   "sim": 0.662,
   "doc_id": "db141f629d2c19cb"
  }
 ],
 "authors": "Englert et al.",
 "quotable": {
  "claim": true,
  "grounds": "all",
  "warrant": false
 },
 "stance_links": [
  {
   "claim_id": "2cc0079c07c89784-c0037",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A focuses on cyclic step bedforms; Claim B describes long-term channel evolution phases.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "b8bf18a57cbb7944-c0015",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A describes submarine slope-channel evolution; Claim B describes fluvial avulsion processes in the Willwood Formation.",
   "direction": "A_to_B"
  },
  {
   "claim_id": "db141f629d2c19cb-c0020",
   "relation": "different",
   "confidence": 0.95,
   "reason": "Claim A describes a 16 Myr geological evolution of slope channels; Claim B describes a single experimental bypass/aggradation event.",
   "direction": "A_to_B"
  }
 ]
}
```
</details>

---

## 例 5 · `0a767b18365d0ad6-c0004`

**Peng et al. (2017)** · Transition from storm wave-dominated outer shelf to gullied upper slope: The mid-Pliocene Orinoco shelf margin, South Trinidad

| 字段 | 值 |
|---|---|
| claim_id | `0a767b18365d0ad6-c0004` |
| doc_id | `0a767b18365d0ad6` |
| authors / year | Peng et al. / 2017 |
| pdf | Peng et al._2017_Transition from storm wave-dominated outer shelf to gullied upper slope The mid-Pliocene Orinoco sh.pdf |
| chunk_id | `0a767b18365d0ad6-chunk-008` |
| section | [Transition from storm wave-dominated outer shelf to gullied upper slope: The mid-Pliocene Orinoco shelf margin] |
| claim_type / modality / confidence | spatial / asserted / A |
| claim 字符定位 | -1 – -1（chunk 内） |
| quotable | claim=False · grounds=all · warrant=False |

**Claim**

> The very large collapse blocks of consolidated hummocky and swaley cross-stratified sandstones (Facies F1) strongly support that the setting was below the shelf edge and not landward of the shelf edge.

**Qualifiers**：`strongly support`

**Grounds**

| # | text | evidence_type | source | char_start | char_end | span_type | located |
|---|---|---|---|---|---|---|---|
| 1 | The upper slope environment was dominated by muddy and sandy turbidites, debrites and blocks collapsed from the outer shelf (Figs 2 and 3). | text | second-pass | 909 | 1048 | exact | True |
| 2 | The abundance of turbidites, debrites, slumped blocks and other soft-sediment deformed units (Facies F1 to F6) all suggest that the lower part of the study succession, was situated in the upper-slope environment. | text | second-pass | 1477 | 1689 | exact | True |

**Warrant**（模型推断）

> The presence of large collapse blocks of consolidated shelf-edge deposits indicates a depositional setting below the shelf edge rather than landward of it.

- `source_based`: False
- `span`: None

**Backing**：—

**Rebuttals**：—

**Entities**

| name | graph | type |
|---|---|---|
| collapse blocks | None | None |
| shelf edge | Shelf Edge | depositionalsystem |
| Facies F1 | Facies F1 | facies |

**related_claims**（跨文献相似候选）

—

**stance_links**（共 0 条）

—

<details><summary>原始 JSON</summary>

```json
{
 "claim_id": "0a767b18365d0ad6-c0004",
 "doc_id": "0a767b18365d0ad6",
 "doc_title": "Transition from storm wave-dominated outer shelf to gullied upper slope: The mid-Pliocene Orinoco shelf margin, South Trinidad",
 "year": 2017,
 "pdf": "Peng et al._2017_Transition from storm wave-dominated outer shelf to gullied upper slope The mid-Pliocene Orinoco sh.pdf",
 "chunk_id": "0a767b18365d0ad6-chunk-008",
 "section": "[Transition from storm wave-dominated outer shelf to gullied upper slope: The mid-Pliocene Orinoco shelf margin]",
 "claim": "The very large collapse blocks of consolidated hummocky and swaley cross-stratified sandstones (Facies F1) strongly support that the setting was below the shelf edge and not landward of the shelf edge.",
 "claim_type": "spatial",
 "modality": "asserted",
 "confidence": "A",
 "qualifiers": [
  "strongly support"
 ],
 "grounds": [
  {
   "text": "The upper slope environment was dominated by muddy and sandy turbidites, debrites and blocks collapsed from the outer shelf (Figs 2 and 3).",
   "evidence_type": "text",
   "source": "second-pass",
   "char_start": 909,
   "char_end": 1048,
   "located": true,
   "span_type": "exact"
  },
  {
   "text": "The abundance of turbidites, debrites, slumped blocks and other soft-sediment deformed units (Facies F1 to F6) all suggest that the lower part of the study succession, was situated in the upper-slope environment.",
   "evidence_type": "text",
   "source": "second-pass",
   "char_start": 1477,
   "char_end": 1689,
   "located": true,
   "span_type": "exact"
  }
 ],
 "warrant": {
  "text": "The presence of large collapse blocks of consolidated shelf-edge deposits indicates a depositional setting below the shelf edge rather than landward of it.",
  "span": null,
  "source_based": false
 },
 "backing": [],
 "rebuttals": [],
 "entities": [
  {
   "name": "collapse blocks",
   "graph": null,
   "type": null
  },
  {
   "name": "shelf edge",
   "graph": "Shelf Edge",
   "type": "depositionalsystem"
  },
  {
   "name": "Facies F1",
   "graph": "Facies F1",
   "type": "facies"
  }
 ],
 "char_start": -1,
 "char_end": -1,
 "related_claims": [],
 "authors": "Peng et al.",
 "quotable": {
  "claim": false,
  "grounds": "all",
  "warrant": false
 },
 "stance_links": []
}
```
</details>

---

## 例 6 · `001c21cfb2c1454a-c0031`

**Tinterri et al. (2022)** · Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysches (Northern Apennines, Italy) and Hecho Group (South-Western Pyrenees)

| 字段 | 值 |
|---|---|
| claim_id | `001c21cfb2c1454a-c0031` |
| doc_id | `001c21cfb2c1454a` |
| authors / year | Tinterri et al. / 2022 |
| pdf | Tinterri et al._2022_Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminth.pdf |
| chunk_id | `001c21cfb2c1454a-chunk-016` |
| section | [Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysch] |
| claim_type / modality / confidence | comparative / asserted / A |
| claim 字符定位 | -1 – -1（chunk 内） |
| quotable | claim=False · grounds=all · warrant=False |

**Claim**

> Contained-reflected beds characterized by thin massive units with load structures can be present not only in small-scale confined basin, as indicated by Patacci et al. (2015), but also in relatively large basins as in the case of the MAF beds deposited in a foredeep and M. Cassio and Solignano helminthoid flysches deposited in an ocean basin.

**Qualifiers**：—

**Grounds**

| # | text | evidence_type | source | char_start | char_end | span_type | located |
|---|---|---|---|---|---|---|---|
| 1 | MAF beds deposited in a foredeep and M. Cassio and Solignano helminthoid flysches deposited in an ocean basin | text | second-pass | 2232 | 2341 | exact | True |
| 2 | data coming from the MAF and MT5 megaturbidite in the Pyrenees show that these massive units within the strata become more and more evident as the degree of tectonic confinement versus flow volume increases | text | second-pass | 2506 | 2712 | exact | True |

**Warrant**（模型推断）

> The occurrence of contained-reflected beds is not restricted to small, confined basins but can also occur in large foredeep and oceanic basins, indicating that basin scale is not the primary controlling factor for their formation.

- `source_based`: False
- `span`: None

**Backing**：Patacci et al. (2015)（surface: Patacci et al. (2015)）

**Rebuttals**：—

**Entities**

| name | graph | type |
|---|---|---|
| contained-reflected beds | Contained Reflected Beds | facies |
| MAF beds | None | None |
| M. Cassio helminthoid flysch | M. Cassio Helminthoid Flysch | depositionalsystem |
| Solignano helminthoid flysch | Solignano Helminthoid Flysch | depositionalsystem |
| foredeep | Foredeep | depositionalsystem |
| ocean basin | Ocean Basin | depositionalsystem |

**related_claims**（跨文献相似候选）

—

**stance_links**（共 0 条）

—

<details><summary>原始 JSON</summary>

```json
{
 "claim_id": "001c21cfb2c1454a-c0031",
 "doc_id": "001c21cfb2c1454a",
 "doc_title": "Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysches (Northern Apennines, Italy) and Hecho Group (South-Western Pyrenees)",
 "year": 2022,
 "pdf": "Tinterri et al._2022_Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminth.pdf",
 "chunk_id": "001c21cfb2c1454a-chunk-016",
 "section": "[Contained-Reflected Megaturbidites of the Marnoso-arenacea Formation (Contessa Key Bed) and Helminthoid Flysch]",
 "claim": "Contained-reflected beds characterized by thin massive units with load structures can be present not only in small-scale confined basin, as indicated by Patacci et al. (2015), but also in relatively large basins as in the case of the MAF beds deposited in a foredeep and M. Cassio and Solignano helminthoid flysches deposited in an ocean basin.",
 "claim_type": "comparative",
 "modality": "asserted",
 "confidence": "A",
 "qualifiers": [],
 "grounds": [
  {
   "text": "MAF beds deposited in a foredeep and M. Cassio and Solignano helminthoid flysches deposited in an ocean basin",
   "evidence_type": "text",
   "source": "second-pass",
   "char_start": 2232,
   "char_end": 2341,
   "located": true,
   "span_type": "exact"
  },
  {
   "text": "data coming from the MAF and MT5 megaturbidite in the Pyrenees show that these massive units within the strata become more and more evident as the degree of tectonic confinement versus flow volume increases",
   "evidence_type": "text",
   "source": "second-pass",
   "char_start": 2506,
   "char_end": 2712,
   "located": true,
   "span_type": "exact"
  }
 ],
 "warrant": {
  "text": "The occurrence of contained-reflected beds is not restricted to small, confined basins but can also occur in large foredeep and oceanic basins, indicating that basin scale is not the primary controlling factor for their formation.",
  "span": null,
  "source_based": false
 },
 "backing": [
  {
   "citation": "Patacci et al. (2015)",
   "surface": "Patacci et al. (2015)"
  }
 ],
 "rebuttals": [],
 "entities": [
  {
   "name": "contained-reflected beds",
   "graph": "Contained Reflected Beds",
   "type": "facies"
  },
  {
   "name": "MAF beds",
   "graph": null,
   "type": null
  },
  {
   "name": "M. Cassio helminthoid flysch",
   "graph": "M. Cassio Helminthoid Flysch",
   "type": "depositionalsystem"
  },
  {
   "name": "Solignano helminthoid flysch",
   "graph": "Solignano Helminthoid Flysch",
   "type": "depositionalsystem"
  },
  {
   "name": "foredeep",
   "graph": "Foredeep",
   "type": "depositionalsystem"
  },
  {
   "name": "ocean basin",
   "graph": "Ocean Basin",
   "type": "depositionalsystem"
  }
 ],
 "char_start": -1,
 "char_end": -1,
 "related_claims": [],
 "authors": "Tinterri et al.",
 "quotable": {
  "claim": false,
  "grounds": "all",
  "warrant": false
 },
 "stance_links": []
}
```
</details>

---
