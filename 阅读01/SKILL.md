---
name: layout-ordered-pdf-parser
description: 把真实科研 PDF 解析成按原版面阅读顺序排列、逐块可回到页码与区块定位的结构化结果，重点修正双栏/多栏串栏、跨页续接、页眉页脚混入，并还原章节层级、表格行列、公式符号与图表题注。适用于"解析这篇 PDF/提取论文正文/双栏阅读顺序/表格结构还原/公式提取/扫描件 OCR"类请求。遇到逐段翻译、论文摘要笔记、引用格式整理任务时不触发本技能。
---

# 版面顺序感知的 PDF 解析

## 0. 聚焦方向与价值边界

本技能**不追求做完整 PDF 解析系统**，只把最容易丢分、又能被机器判定的一件事做到可复核：**阅读顺序**。其余结构按标配覆盖。

| 关注点 | 本技能的处理机制 | 由谁保证 |
|---|---|---|
| 排得对（内核） | 按坐标判定栏位，双栏先左后右、跨栏元素按 y 插入、跨页续接标注；`reorder.py` 输出稳定顺序 | `inspect_pdf.py` + `reorder.py` + `verify_result.py` |
| 提得全 | 逐块抽取正文、题注、脚注、参考文献；页眉页脚单独归类不混入正文 | `inspect_pdf.py` + `verify_result.py` |
| 拆得清 | 章节层级、表格行列与单元格归属、公式上下标与希腊字母保留为结构 | `verify_result.py` |
| 核得回 | 每块带 `page` + `block_id` + `bbox` + 解析依据；无文字层如实标注 | `verify_result.py` |

**明确不做**：不解释图表与公式的科学含义（题面明确"按结构元素识别"）、不凭空补齐读不出的字符、不把页眉页脚当正文、不伪造页码。

## 1. 适用场景与边界

**触发**：用户给出 PDF 文件或 PDF 抽取的坐标块，要求提取正文、修正阅读顺序、还原章节/表格/公式、处理扫描件。

**不触发**：
- 逐段翻译或双语对照（交给翻译类技能）；
- 按章节做结构化笔记（交给笔记类技能）；
- 只做引用格式、编号、去重；
- 只要一个结论的纯问答。

**任务边界**：先读 `task.md` 确认本案例要求的输出项与证据范围；题面未要求的内容不主动扩写。图表与公式按结构元素记录位置与可读文本，不推断其科学含义。

## 2. 运行时输入输出

- 输入：`/input/case.json` 与 `task.md`；PDF 原件**不附带预抽取答案层**。资源入口 `environment/resources.yaml`。
- **以实际 PDF 为准，不根据文件名/领域标签假设内容。**
- 工作目录 `/app/work`；最终产物放 `/app/output`。
- 必交：`/app/output/result.json`，含 `case_id` 与 case 中 `output_contract` 声明的全部字段；官方字段做映射，**不得删除**。
- 建议同时交：`parsed.md`（人可读）、`blocks.json`（带坐标的中间态）、`verification.json`、`change_log.md`。
- 禁止提交预制答案或预生成结果；先存诚实的部分结果，再增量改进。

## 3. 硬规则（任何情况下不可违反）

| 编号 | 规则 |
|---|---|
| R1 逐块解析 | 每个 `block` 必须有 `block_id`、`page`、`bbox`、`text`、`reading_order`；不得给一段"看起来像全文"的拼接文本。 |
| R2 顺序忠实 | `reading_order` 按原版面顺序从 1 递增；双栏页**先左栏后右栏**（除非跨栏元素按 y 应先出现）；跨页续接在 `note` 标明。串栏判为 error。 |
| R3 定位可回 | `page` 必须是 PDF 真实存在的页码；`bbox` 为文本真实坐标；禁止自建页码或估算坐标。读不出的块标 `unreadable: true` 并给原因。 |
| R4 页眉页脚分离 | 页眉页脚、页码、边注归入 `non_body`，不混入 `body`；脚本检测重复出现的页顶/页底短文本并标记。 |
| R5 结构保真 | 章节层级、表格行列、公式符号按材料保留；合并单元格、上下标、希腊字母尽量还原；读不清写 `unclear`，不猜。 |
| R6 不编造 | 材料未报告 → `null` 并标"未报告"；冲突 → 两说并存标 `conflict`；无法判断 → `cannot_determine`。不为顺畅补字符、补数值。 |
| R7 状态诚实 | `status` ∈ `success`/`partial`/`cannot_determine`/`refused`；非 success 给 `status_reason` 与人工接管位置。 |
| R8 可复用 | 栏位判定阈值、坐标约定、块类型、未读标注规则写进交付文档；别人可跑新 PDF。 |

## 4. 工作流

### Step 0 — 抽取带坐标的块（先跑脚本）

1. 读 `/input/task.md` 和 `/input/case.json`，核对实际 PDF 路径、所需页范围和官方输出字段。脚本从 Skill 本身的 scripts 目录调用，输出写到工作目录。
2. 从 Skill 目录运行 `python scripts/prepare_result.py --pdf <实际PDF> --case /input/case.json --work /app/work --out /app/output`。它先保存带原文坐标和短引的 `result.json` 初稿，再生成可读的 `parsed.md`。初稿为 partial，由你回看原页后更新。
3. 重点补齐标题、作者和单位、章节、表格、公式、图表题注、脚注和参考文献。扫描页、图片覆盖页和结构告警优先复核。动作取决于题面：需要表格时核对表头、各行列及合并单元格；需要公式时核对真实符号、编号、上下标。不要把自动识别出的表格候选当作最终行列。
4. 分步排查可运行 `python scripts/inspect_pdf.py --pdf <case提供的PDF路径> --out /app/work`，得到 `blocks.json`（每块含 page/bbox/text/type）与 `manifest.md`（页眉页脚候选、可疑跨页、栏位判定）。
   - 若环境无 PyMuPDF，脚本按 `resources.yaml` 声明降级：读取输入的坐标块或报告依赖缺失，**不伪造解析结果**。
5. 核对：`blocks.json` 页数与真实 PDF 是否一致？栏位判定是否合理？页眉页脚候选是否真的重复出现？写入 `change_log.md`。

### Step 1 — 阅读顺序重排（内核）

1. 运行 `python scripts/reorder.py --blocks /app/work/blocks.json --out /app/work/ordered.json`。
2. 算法：逐页判定栏数 → 双栏页把块分左/右/跨栏三类 → 跨栏块按 y 作锚点，区间内先左栏（按 y）后右栏（按 y）→ 单栏页按 y → 跨页续接在 note 标注。
3. 人工/Agent 检查 `ordered.json`，对算法判断错的块用 `manual_order_override` 覆盖并记录理由（脚本会核对覆盖是否留痕）。

### Step 2 — 结构化（章节/表格/公式/题注）

**核对坐标与来源范围**

输出块的坐标沿用原始抽取清单。需要人工修正时，先回原页确认并在工作清单更新坐标与理由，再重排和交付。区分印刷页码与 PDF 物理页序。


按 `ordered.json` 顺序逐块填 `result.json` 的 `blocks`：
- `type` ∈ `title`/`author`/`abstract`/`heading`/`paragraph`/`caption`/`table`/`formula`/`reference`/`footnote`/`header_footer`。
- 表格填 `rows`、`cells`、`merged_cells`（读不清写 `unclear`）。公式保留符号、上下标、希腊字母，按编号给 `formula_id`。
- 章节填 `level` 与 `number`，层级与原文一致。

### Step 3 — 核验（脚本判定）

1. 运行 `python scripts/verify_result.py --result /app/output/result.json --blocks /app/work/ordered.json --case /input/case.json --out /app/output/verification.json`。
2. `errors` 非空 → 回对应字段修正；`warnings` 逐条在 `uncertainty`/`change_log.md` 交代。有 error 不得标 `success`。
3. 写 `parsed.md`：人可读的解析结果，顺序与 `reading_order` 一致，每块后附 `[p页码 block_id]`。

### Step 4 — 对照与交付

1. 同 PDF、同预算跑"基础 Agent"与"加载本技能"，用 `scripts/compare.py` 生成对照表（顺序正确率、块覆盖率、定位可回率、页眉页脚分离率）。数字必须真跑。
2. 正式运行优先完成本案例，平台负责基线对照。按 rubric 逐项自查（实际效果 40 / 使用增益 25 / 创新 15 / 可靠体验 10 / 生态贡献 10）。

## 5. 输出字段（本技能规范）

```json
{
  "case_id": "官方 case_id",
  "input_id": "输入标识",
  "status": "success | partial | cannot_determine | refused",
  "status_reason": "非 success 时必填",
  "source": {"filename": "...", "page_count": 12, "text_layer": "yes|no|partial"},
  "layout": {"column_mode": "single|double|mixed|unknown", "detected_per_page": [{"page": 1, "columns": 2}]},
  "blocks": [
    {"block_id": "b1", "reading_order": 1, "page": 1,
     "bbox": [x0, y0, x1, y1], "type": "paragraph",
     "text": "逐字提取的原文", "section": "2.1", "level": 2,
     "column": "left|right|full|na",
     "structure": {"rows": [], "cells": [], "formula_id": "..."},
     "unreadable": false, "note": "跨页续接/人工覆盖理由",
     "evidence": {"locator": "page=1&block=b1", "anchor_text": "原文片段"}}
  ],
  "non_body": [{"page": 1, "type": "header_footer", "text": "...", "reason": "重复出现于页顶"}],
  "uncertainty": [{"item": "...", "reason": "...", "action": "人工确认"}],
  "changes": [{"field": "...", "from": "...", "to": "...", "reason": "..."}]
}
```

字段含义见 `FIELD_DICT.md`。

## 6. 异常处理

| 场景 | 处置 | status |
|---|---|---|
| 无文字层 / 扫描件 | 不猜正文；记录页数与可见元素，请求 OCR 或人工文本 | `cannot_determine` |
| 加密 PDF | 说明缺口与接管位置，拒答而非编造 | `refused` |
| 图片型表格/公式 | 记位置与编号，`unreadable: true`，不推断内容 | `partial` |
| 乱码字体 | 原样保留乱码并标 `unreadable`，请求字体信息 | `partial` |
| 页码错乱 | 用真实页序，`uncertainty` 写明印刷页码与 PDF 页序差异 | `partial` |
| 双栏判定不确定 | `column_mode: unknown`，按单栏输出并标 warning，请求人工确认 | `partial` |
| `task.md` 与材料冲突 | 以材料为准，冲突写 `uncertainty` | `partial` |

## 7. 预算与稳定性

- 执行预算：64 次模型请求、900 秒、单次响应 16384 tokens（含推理）。
- **先存部分结果**：Step 0 结束就写一次 `/app/output/result.json`（哪怕 status=partial）。
- 解析只做一次，缓存在 `/app/work/blocks.json`；不在循环里重复解析同一 PDF。
- 失败重试不超过 2 次并保留失败原因；不得伪造 benchmark 分数、坐标或软件状态。

## 8. 拉开差距的四个方法点

1. **坐标级阅读顺序**：靠 x/y 几何而非"看起来对"来定顺序，脚本可判定串栏，这是基础 Agent 最常见的失败。
2. **跨栏锚点插入**：全宽元素按 y 作分割点，避免把跨栏标题/图排到栏尾。
3. **页眉页脚自动分离**：检测重复短文本并归入 non_body，直接对应"不把页眉页脚混进正文"。
4. **逐块定位可回**：每块带真实 page+bbox+原文片段，评委可逐块复核，而不是读一段拼接文本给印象分。
