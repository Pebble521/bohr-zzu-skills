---
name: evidence-anchored-paper-notes
description: 把一篇或多篇科研论文材料转换成按论文本身章节组织、字段齐备、每条关键论断都能回到原文位置的结构化笔记。适用于"读论文做笔记、论文卡片、章节总结、知识点提取、来源回链、可检索笔记"类请求。遇到纯问答、文献翻译、参考文献格式整理、PDF 版式解析任务时不触发本技能。
---

# 证据锚定式文献笔记

## 1. 适用场景与边界

**触发**：用户给出论文全文、PDF 抽取文本、JATS/XML、Markdown 稿或多篇文献集合，并要求总结、做卡片、提知识点、按章节整理、保留出处、生成可复用笔记。

**不触发**：
- 只要一个结论、不做结构化笔记的纯问答；
- 逐段翻译或双语对照（交给翻译类技能）；
- 只做引用格式、编号、去重（交给引用管理技能）；
- 只修 PDF 双栏顺序、表格结构、OCR（交给文档解析技能）。

**任务边界**：先读 `task.md` 确认本案例的具体要求；题面未要求的内容不主动扩写。图表与公式若材料只给结构信息，就只记录其存在与位置，不解释科学含义。

## 2. 运行时输入输出

- 输入：`/input/case.json` 与 `task.md`；资源入口 `environment/resources.yaml`。**以实际读到的文件为准，不根据领域标签假设内容。**
- 工作目录：`/app/work`；最终产物放 `/app/output`。
- 必交：`/app/output/result.json`，必须包含 `case_id` 和 case 中 `output_contract` 声明的全部字段。若 `output_contract` 与本技能字段名不同，做字段映射，**不得删除官方字段**。
- 建议同时交：`notes.md`（人可读）、`notes.json`（结构化中间态）、`verification.json`（自检结果）、`change_log.md`（改动记录）。
- 禁止提交预制答案或预生成的正式案例结果；先保存诚实的部分结果，再增量改进。
- 脚本路径：随附脚本位于本 SKILL.md 所在目录的 `scripts/`；若运行目录不是该目录，先按 SKILL.md 所在目录解析脚本绝对路径再执行，不要依赖 `/app/work` 下的相对路径。

## 3. 硬规则（任何情况下不可违反）

| 编号 | 规则 |
|---|---|
| R1 证据优先 | `paper_card`、`section_notes`、`knowledge_points`、`claims` 中每一条关键论断都必须带 `evidence`，且 `evidence.anchor_id` 必须能在输入材料中找到。 |
| R2 位置忠实 | 优先使用输入给出的稳定标识（JATS `paragraph_id`、区块 ID、章节 ID）。只有材料**真实提供**页码时才写页码；没有就写 `null` 并在 `uncertainty` 注明"位置未提供"。**禁止自建页码冒充原 PDF 页码。** |
| R3 不编造 | 材料未报告 → 值写 `null` 并标 `"未报告"`；材料冲突 → 两说并存并标 `conflict`；无法判断 → 标 `cannot_determine`。不把"未报告"写成事实，不为顺畅补数值。 |
| R4 跨文献边界 | 多篇论文各自带独立 `source_id`。不得把不同论文的条件、样本、数值合并成一个结论；通用方法术语同名不等于同一实体或同一数据集。 |
| R5 结构对齐 | 笔记骨架按论文自身章节与论证顺序走，禁止套用通用摘要模板打乱原结构。 |
| R6 前提必录 | 单独记录"让结论成立的前提条件"：样本、范围、假设、方法条件、数据版本。没有就写"未报告"，不能省字段。 |
| R7 状态诚实 | `status` 只能取 `success` / `partial` / `cannot_determine` / `refused`；非 `success` 必须给 `status_reason` 与可人工接管位置。 |
| R8 可复用 | 字段字典、锚点格式、示例与限制写进交付文档；别人拿去能跑新论文。 |

## 4. 工作流

### Step 0 — 摸底（先跑脚本，别先写笔记）
1. 读 `task.md`，列出本案例明确要求的输出项与证据范围。
2. 运行 `python scripts/inspect_case.py --case /input/case.json --out /app/work`，得到 `anchors.json` 与 `manifest.md`。
3. 核对：材料有几篇？各自 `source_id` 是什么？有无文字层？锚点是原文 ID 还是脚本生成的临时 ID（`synthetic: true`）？可读材料清单写进 `change_log.md`。
4. 若 `case.json` 只引用附件，打开实际附件。对 JATS/XML 保留实际 ID 和章节层级。只有章节有 ID 时，把该 ID 用于整节证据，或为段落生成临时锚点并记录其章节位置。对带 OCR 文字层的扫描件，抽看关键段落、跨页接续与页眉页脚，再据此判断可用范围。

### Step 1 — 抽骨架（对齐原论文）
按原文顺序记录标题、摘要、章节层级、段落、图表题注、公式编号、参考文献。输出 `section_notes[*].section` 与 `order`，顺序必须与原文一致。不得把"讨论"的内容挪进"结果"。
短通讯、方法论文按实际标题或编号组织笔记。无独立章节的卡片字段可从正文定位。缺少某项材料时保留字段，按 R3 标注。

### Step 2 — 字段化（论文卡片）

**复核章节顺序**

按交付列表顺序把章节从 1 开始连续编号。多篇材料都要保留各自的 source_id；按任务指定的论文顺序组织，再按实际章节顺序排列。

对每篇论文填 `paper_card` 六个必填块：`research_question`、`data`、`method_conditions`、`findings`、`limitations`、`preconditions`。每个块的值是结构化对象或数组，不是一整段话。数组项形如：
```json
{"text": "...", "scope": "...", "evidence": [ ... ]}
```

### Step 3 — 抽知识点与论断
- `knowledge_points`：术语、变量、方法、结论拆成可检索条目；处理缩写、别名与同义表述，重复条目要归并并记录依据。
- `claims`：一条只写一个可判断真假的论断，保留条件与限定强度；不得把并列因果塞进一条。
- 每条 `evidence`：`{"anchor_id":"p12","source_id":"paperA","location":"paragraph_id=p12","quote":"原文短引","strength":"direct|inferred","reason":"推断依据"}`；`strength=inferred` 时 `reason` 必填，写清推断依据。
- 区分描述性对照、模型估计和作者的解释。数值随证据记录统计口径、样本组、单位与必要的区间。把数据覆盖范围和识别设计的限制留在对应论断中。遇到正文、摘要或图表的标注差异时，各自引用并说明冲突。

### Step 4 — 核验与交付
1. 运行 `python scripts/verify_result.py --result /app/output/result.json --anchors /app/work/anchors.json --case /input/case.json --out /app/output/verification.json`。
2. `errors` 非空则回到对应字段修正；`warnings` 逐条在 `uncertainty` 或 `change_log.md` 交代。
   脚本按来源与锚点核对整段短引是否为连续原文。另读证据上下文，确认短引支持论断的对象、时间、条件与结论强度。一个论断依赖跨段或跨页文字时，分别保留各处连续短引。
3. 写 `notes.md`：同一套内容的人可读版，章节顺序与 `section_notes` 一致，每条论断后附 `[anchor_id]`。
4. 对照实验：用 `scripts/compare.py` 生成同输入下基础 Agent 与本技能的差异表（同论文、同解析方式、同预算、同评分口径）。指标必须是真跑出来的，不能手写漂亮数字。

## 5. 输出字段（本技能规范）

```json
{
  "case_id": "官方 case_id",
  "input_id": "输入材料标识",
  "status": "success | partial | cannot_determine | refused",
  "status_reason": "非 success 时必填",
  "paper_card": {
    "research_question": {"value": "...", "evidence": []},
    "data": {"value": "...", "evidence": []},
    "method_conditions": {"value": "...", "evidence": []},
    "findings": [{"text": "...", "scope": "...", "evidence": []}],
    "limitations": [{"text": "...", "evidence": []}],
    "preconditions": [{"text": "...", "evidence": []}]
  },
  "section_notes": [{"section": "...", "order": 1, "summary": "...", "evidence": []}],
  "knowledge_points": [{"term": "...", "aliases": [], "definition": "...", "evidence": []}],
  "claims": [{"claim": "...", "scope": "...", "confidence": "high|medium|low", "evidence": []}],
  "source_map": [{"source_id": "...", "label": "...", "locator_type": "paragraph_id|page|none"}],
  "uncertainty": [{"item": "...", "reason": "...", "action": "人工确认"}],
  "changes": [{"field": "...", "from": "...", "to": "...", "reason": "..."}]
}
```

字段含义、必填性、允许值见 `FIELD_DICT.md`。

## 6. 异常处理

| 场景 | 处置 | status |
|---|---|---|
| PDF 无文字层 / 扫描件 | 不猜正文；记录页数与可见题注，请求 OCR 或人工提供文本 | `cannot_determine` |
| 扫描件带 OCR 层 | 对照页面核实关键证据，标出误识别与受影响位置；依据可核验范围选择状态 | `success` / `partial` / `cannot_determine` |
| 双栏错序、跨页续接 | 用版式信息重排；无法确认的段落标 `uncertainty` | `partial` |
| 图表/公式为图片、无底层数据 | 只记存在与位置，不推断数值 | `partial` |
| 两篇文献同术语但不同样本 | 分别保留，不合并；在 `uncertainty` 写明不可合并理由 | `success` |
| `task.md` 要求与材料冲突 | 以材料为准，冲突写入 `uncertainty`，不按任务暗示补事实 | `partial` |
| 材料加密/权限受限 | 说明缺口与可接管位置，拒答而非编造 | `refused` |

## 7. 预算与稳定性

- 执行预算：64 次模型请求、900 秒、单次响应 16384 tokens（含推理）。
- **先存部分结果**：Step 0 结束就写一次 `/app/output/result.json`（哪怕 status=partial），之后增量覆盖。
- 解析只做一次，缓存在 `/app/work/anchors.json`；不要在循环里重复解析同一材料。
- 失败重试不超过 2 次，且每次保留失败原因；不得伪造 benchmark 分数或软件状态。

## 8. 拉开差距的三个方法点

1. **锚点强校验**：脚本检查每个 `quote` 是否真的出现在对应锚点文本中，属于基础 Agent 不具备的自检能力。
2. **前提字段独立化**：把"结论成立的前提条件"从 limitation 里拆出来单独成字段，避免被通用摘要模板吞掉。
3. **跨文献防合并**：`source_id` 强制标注，同名术语不得自动合并，合并必须有可解释判据并留痕。
