---
name: evidence-locked-bilingual-translation
description: 把真实科研论文段落翻译成段落级原文-译文双语对照，术语全篇锁定、数字单位公式引用与否定限定保真、每段可指回原文并标注译法依据。适用于"翻译这篇论文/逐段翻译/双语对照/术语表统一/长文分段续译/译文核验"类请求。遇到纯问答、仅做论文摘要笔记、仅整理参考文献格式、仅修 PDF 版式或 OCR 的任务时不触发本技能。
---

# 证据锁定式文献翻译

按任务指定范围，输出可定位的段落级双语对照。重点核验原文覆盖、术语在实际译文中的落实，以及数字、单位、公式、引用和逻辑限定。

## 1. 运行时输入输出

- 输入：`/input/case.json` 与 `task.md`；资源入口 `environment/resources.yaml`。**以实际读到的文件为准，不根据领域标签假设内容。**
- 工作目录：`/app/work`；最终产物放 `/app/output`。
- 必交：`/app/output/result.json`，必须包含 `case_id` 和 case 中 `output_contract` 声明的全部字段。若 `output_contract` 与内部字段名不同，先使用 Skill 字段生成并核对工作结果，再映射为官方字段并按官方类型自查。正式字段和约束优先。
- 建议同时交付`bilingual.md`（人可读双语对照）、`glossary.json`（术语表）、`verification.json`（自检结果）、`change_log.md`（改动记录）。
- 禁止提交预制答案或预生成的正式案例结果；先保存诚实的部分结果，再增量改进。

## 2. 交付规则

| 编号 | 规则 |
|---|---|
| R1 逐段对照 | 每个 `segment` 必须同时有 `source_text`、`translation`、`source_anchor`；不得只给大意、摘要或改写。 |
| R2 锚点必回 | `source_anchor` 必须能在 `anchors.json` 中找到；`evidence.quote` 必须是该锚点原文中的连续片段（允许空白归一）。**禁止自建页码冒充原 PDF 页码**；只用材料真实提供的标识（JATS `paragraph_id`、区块 ID、页码）。 |
| R3 术语锁定 | 全称和对应缩写合并为一条词条，按段检查实际译文和 `terms_used`。每条词条保留 `anchor_id` 与 `decision_basis`。 |
| R4 保真优先 | 原文中的数字、单位、公式、文献编号、否定词、限定条件必须逐项出现在 `fidelity_check`；译文改变或丢失必须标 `status=changed/missing` 并在 `note` 说明，禁止静默省略。 |
| R5 段号对齐 | `segments[*].order` 按原文顺序递增；任务范围内每个锚点覆盖一次且仅一次。部分完成时保留已译段落的原文顺序，并说明尚未覆盖的锚点。 |
| R6 未译标注 | 译不准、图片公式、扫描模糊、语言混杂的部分写入 `untranslated`，给 `reason` 与 `action: 人工确认`；禁止含混带过或按上下文猜数值。 |
| R7 不编造 | 材料未报告 → 写 `null` 并标"未报告"；材料冲突 → 两说并存并标 `conflict`；无法判断 → 标 `cannot_determine`。不把"未报告"写成事实，不为顺畅补数值、补引用、补公式。 |
| R8 状态诚实 | `status` 只能取 `success` / `partial` / `cannot_determine` / `refused`；非 `success` 必须给 `status_reason` 与可人工接管位置。 |
| R9 可复用 | 术语表格式、段号约定、保真项类型、未译标注规则写进交付文档；别人拿去能跑新文献。 |

## 3. 工作流

### Step 0 — 确定范围与锚点

1. 读 `task.md`，列出本案例的翻译方向、段落范围、必须交付项与证据范围。
2. 运行 `python scripts/inspect_case.py --case /input/case.json --out /app/work`，得到 `anchors.json`、`candidates.json`、`manifest.md`。
3. 看原材料核对清单中的标题、短句、题注、表头和公式。锚点 `sN` 是本次运行的内部键，证据定位取实际 `locator`。无定位时以 `sN` 定位并在 `uncertainty` 标注临时性。
4. 若 `case.json` 只引用附件，或抽取顺序/范围不对，打开实际附件。在 `/app/work` 生成工作副本，保留输入标识，按原文顺序将指定范围整理成 `materials[].paragraphs[]`，每项含 `text` 及输入可确认的 `paragraph_id`、`block_id` 或 `locator`。JATS 只有章节 ID 时，可使用由该 ID 与该节中实际段落顺序构成的定位，如 `section_id=s4/p[2]`，其中 `p[2]` 表示该节直属的第 2 个段落。PDF 用可用工具核对双栏、跨页、脚注及表图；来源缺失时保留缺口。在工作副本上重跑摸底，校验时用工作锚点并传原始 `--case /input/case.json`。先回看原件确认范围和阅读顺序。对于任务要求的图内标签、图例、表头或脚注，若文字抽取不可见，单独登记可定位的内容；无法可靠读取的项也保留在清单里并标明缺口。
5. 确认范围后，用同一输入重跑摸底并加 `--freeze-scope /app/work/anchors.sha256`。后续用此指纹核对锚点文本、来源、位置与顺序。若原件核实后确需调整范围，另存带版本的清单和指纹，在改动记录说明原因，并重新核对受影响的段落。

### Step 1 — 建术语表（先锁定，再翻译）

1. 从 `candidates.json` 挑出领域术语（缩写、专有名词、反复出现的方法名），为每个确定一个译名。
2. 每条术语填 `term`、`translation`、`aliases[]`、`anchor_id`、`decision_basis`。原文语义可判断但标准译名未确定时，记录暂定译法及依据；语义本身无法确认时写入 `uncertainty`。别名只收录同义全称、缩写或词形；同一缩写指向多个概念时，按展开式判定，避免把缩写锁成全篇同义。
3. 歧义较高、依赖学科语境的术语，首次出现可在锁定译名后加原词或缩写以便回查。先核对论文定义或具体用法，将语境依据写进 `decision_basis`；普通重复术语沿用锁定译名。
4. 运行 `python scripts/build_glossary.py --glossary /app/work/glossary.json --anchors /app/work/anchors.json --out /app/work/glossary_check.json`，确认术语在原文可核、译名无冲突。
5. 保存首批有证据的译文和诚实的部分状态。分批更新同一份结果，记录待译锚点，译完再复核状态。

### Step 2 — 逐段翻译（携带上下文）

**复核冲突的保真记录**

按锚点、类别和原文值核对重复的保真记录。同一保真项只有一个最终状态，修订过程记入 changes。长段中相同值承担多个角色时，在 note 说明各处语义。


1. 按 `anchors.json` 的顺序逐段翻译，每段填 `segment_id`、`order`、`source_anchor`、`source_text`、`translation`。
2. 以连续锚点分批翻译，附带上一批的末段语境、未决指代和冻结词表。只写本批锚点。原文段落跨页时先看版面确认是否属于同一段；在定位中保留可确认的页或区块范围。
3. 每段填 `terms_used`（本段用到的术语及译名）与 `translation_note`（译法依据：为何这样译、难点、取舍）。
4. 保留数值、符号、引用标记和公式。逐句核对单位与数值配对、比较对象与方向、否定作用域、可能性与因果强度。统计估计值必须带上原文相应的效应量名称、区间、分析人群或条件。表格保持行列关系和脚注归属。

### Step 3 — 保真核对

1. 对照 `inspect_case.py` 抽出的保真项，为实际的保真项填 `fidelity_check`（跳过正则误报，并补入脚本未抽到的真实项目）：`kind`（number/unit/formula/citation/negation/qualifier/figure_table）、`source_value`、`anchor_id`、`status`（kept/changed/missing/unclear）、`note`。
2. 译不准或图片内容无法读取的，进 `untranslated`，禁止猜。
3. 如果官方合同新增字段，先把它们写入结果。运行 `python scripts/verify_result.py --result /app/output/result.json --anchors /app/work/anchors.json --case /input/case.json --scope-lock /app/work/anchors.sha256 --out /app/output/verification.json`。
   若合同只允许官方字段，用内部结果与同一锚点先做脚本校验，再将正式结果按原合同另行核对。
4. 根据段号修正 `errors`。逐项审阅 `warnings`，在 `uncertainty` 留下未解决的问题。脚本直接比较数字、方括号引文、常见数值单位对、公式符号和图表编号，并按整体核对 `p < 0.05` 这类量、比较符与阈值的绑定。
5. 参考 `candidates.json` 的 `review_queue` 优先复查含否定、推测、关联/预测/因果或统计量表风险的段。另核查摘要、结论、局限及关键图表，队列是提示。对照原句确认谁对谁、何时、在什么条件下以及作者主张的强度。把修改及依据记到 `changes`，审阅者补充的限制留在备注或 `uncertainty`，译文保留作者实际表达。

### Step 4 — 交付

1. 写 `bilingual.md`：同一套内容的人可读版，段落级原文—译文并排，每段后附 `[source_anchor]` 与译法依据。
2. 有实际的两组结果时按 [README.md](README.md) 生成开发对照报告。正式案例运行优先交付本案译文，平台负责对照。

## 4. 输出字段

```json
{
  "case_id": "官方 case_id",
  "input_id": "输入材料标识",
  "translation_direction": "en-zh | zh-en | 其他",
  "status": "success | partial | cannot_determine | refused",
  "status_reason": "非 success 时必填",
  "glossary": [
    {"term": "term", "aliases": [], "translation": "译名", "anchor_id": "p3",
     "decision_basis": "术语表/领域惯例/原文定义", "source_id": "paperA"}
  ],
  "segments": [
    {"segment_id": "s1", "order": 1, "source_anchor": "p3", "source_id": "paperA",
     "source_text": "原文段落", "translation": "译文段落",
     "terms_used": [{"term": "term", "translation": "译名"}],
     "translation_note": "译法依据/承接说明",
     "evidence": [{"anchor_id": "p3", "quote": "原文连续片段", "location": "paragraph_id=p3"}],
     "untranslated": [{"token": "图中公式", "reason": "图片无文字层", "action": "人工确认"}]}
  ],
  "fidelity_check": [
    {"kind": "number | unit | formula | citation | negation | qualifier | figure_table",
     "source_value": "12.5 mg", "anchor_id": "p3",
     "status": "kept | changed | missing | unclear", "note": "说明"}
  ],
  "source_map": [{"source_id": "paperA", "label": "原文标题", "locator_type": "paragraph_id | section_id | block_id | page | none"}],
  "uncertainty": [{"item": "...", "reason": "...", "action": "人工确认"}],
  "changes": [{"field": "...", "from": "...", "to": "...", "reason": "..."}]
}
```

字段含义、必填性、允许值见 `FIELD_DICT.md`。

## 5. 异常处理

| 场景 | 处置 | status |
|---|---|---|
| PDF 无文字层 / 扫描件模糊 | 先核对可用 OCR 与版面；保留可靠部分并定位读不清的区域。如范围内没有可可靠翻译的正文，请求 OCR 或原文 | `partial` / `cannot_determine` |
| 双栏错序、跨页续接 | 用版式信息重排；承接处写 `translation_note`；无法确认的段落标 `uncertainty` | `partial` |
| 公式/表格为图片、无底层数据 | 照录编号与位置，`untranslated` 标"图片无文字层"，不推断数值 | `partial` |
| 文献引用编号无法解析 | 原样保留标记，`fidelity_check` 标 `unclear`，请求人工核对 | `partial` |
| 原文残缺、语言混杂 | 可译部分照译，残缺部分 `untranslated` + `reason` | `partial` |
| 术语表与原文定义冲突 | 两说并存，`decision_basis` 写明，提交人工确认 | `partial` |
| `task.md` 要求与材料冲突 | 以材料为准，冲突写入 `uncertainty` | `partial` |
| 材料加密/权限受限 | 说明缺口与可接管位置，拒答而非编造 | `refused` |

## 6. 预算与稳定性

- 执行预算：64 次模型请求、900 秒、单次响应 16384 tokens（含推理）。
- 优先落盘首批有证据的译文，逐批更新结果。
- 解析只做一次，缓存在 `/app/work/anchors.json`；不要在循环里重复解析同一材料。
- 失败重试不超过 2 次，且每次保留失败原因；不得伪造 benchmark 分数或软件状态。

