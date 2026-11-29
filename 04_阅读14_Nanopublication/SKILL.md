---
name: evidence-bound-atomic-assertions
description: 把科研论文段落拆成单一可验证的原子断言，为每条绑定最小充分证据片段与原文定位，记录可回溯的来源元数据，按受控关系词表导出机器可读结构，并对断言粒度/证据对齐/来源链路/导出合规做脚本校验。适用于"拆解结论/提取断言/构建nanopublication/证据绑定/结构化导出/断言核验"类请求。遇到纯翻译、仅润色语言、仅整理参考文献格式、仅修PDF版式的任务时不触发本技能。
---

# 证据绑定的原子断言抽取（Nanopublication）

按题面四个关注点工作：**拆得细**（一条断言只判一件事）、**对得上**（最小充分证据可指回原文）、**追得回**（断言→证据→论文→作者→年份→版本链路完整）、**读得懂**（受控词表+约定字段，下游直接解析）。

## 1. 运行时输入输出

- 输入：`/input/case.json` 与 `task.md`；资源入口 `environment/resources.yaml`。**以实际读到的文件为准，不根据领域标签假设内容。**
- 工作目录：`/app/work`；最终产物放 `/app/output`。
- 必交：`/app/output/result.json`，含 `case_id` 与 case 中 `output_contract` 声明的全部字段。若合同字段与内部字段不同名，先按内部字段生成并校验工作结果，再映射为官方字段，以官方字段类型为准。
- 建议同时交付：`assertions.jsonl`（20 条以上断言样例库）、`nanopub_export.json`（受控词表导出）、`verification.json`（自检）、`comparison.md`（对照）、`change_log.md`。
- 禁止提交预制答案或预生成正式案例结果；先保存诚实的部分结果，再增量改进。

## 2. 交付规则

| 编号 | 规则 |
|---|---|
| R1 原子化 | 每个 `assertion.text` 只表达**一条**可独立判真假的事实。复合句（并列、因果、对比、多主体、多结局）必须拆成多条，不能用 "and/but/however" 把两件事塞进一条。 |
| R2 限定范围 | 断言保留主体、关系、客体和限定条件（人群/条件/时间/范围）。限定语丢失导致断言过宽时，判 `quality_flags` 含 `overbroad`。 |
| R3 最小证据 | 每条断言绑定 `evidence.quote`，必须是该锚点原文中的**连续片段**（空白归一后），且不长于支撑该断言所必需——不得把整段摘要当证据。太长标 `non_minimal`。 |
| R4 证据真支撑 | 证据必须与断言方向一致。数字、单位、否定、比较对象、效应量、置信区间不一致即判 `mismatch`。禁止把间接推论标成直接证据。 |
| R5 来源可追 | 每条断言带 `source_ref`，含论文标识、作者、年份、版本/DOI（材料有则填）。缺失字段写 `null` 并在 `uncertainty` 标注，禁止编造作者或年份。 |
| R6 受控词表 | `relation` 只能取 `rules/relation_vocab.yaml` 中的值；`evidence_type`、`status` 同理。不在词表内的关系先归入最接近的合法值并在 `note` 说明，不得自造词。 |
| R7 去重合并 | 同一事实的不同表述合并为一条，保留所有证据锚点；不同条件/人群/结局的相似断言不得合并。判定依据写入 `dedup_decisions`。 |
| R8 不编造 | 材料未报告→`null`+标"未报告"；冲突→两说并存+标 `conflict`；找不到支撑→`unsourced`，不得猜测或跨论文借证据。 |
| R9 状态诚实 | `status` 取 `success`/`partial`/`cannot_determine`/`refused`；非 success 必须给 `status_reason` 与人工接管位置。 |
| R10 可复用 | 字段定义、受控词表、粒度判据、证据定位方法、≥20 条断言样例写进交付材料，别人拿去能在新论文上跑。 |

## 3. 工作流

### Step 0 — 确定范围与锚点

1. 读 `task.md`，列出本案例要求拆解的结论范围、必须交付项与证据范围。
2. 运行 `python scripts/inspect_case.py --case /input/case.json --out /app/work`，得到 `anchors.json`、`source_candidates.json`、`candidates.json`、`manifest.md`。
3. 核对锚点：优先用材料真实提供的稳定 ID（JATS `paragraph_id`、区块 ID、页码）。无稳定 ID 时用 `sN` 临时键并在 `uncertainty` 标注临时性。**禁止自建页码冒充原 PDF 页码。**
4. 若 `case.json` 只引用附件，打开实际附件，在 `/app/work` 按原文顺序整理成工作副本，重跑摸底。范围一旦确定先冻结，避免后续漏段被排除出核对。

### Step 1 — 拆原子断言

1. 按锚点顺序逐段拆断言。每条填 `assertion_id`、`text`、`subject`、`relation`、`object`、`qualifier`、`anchor_id`。
2. 用 `python scripts/check_granularity.py --result /app/work/assertions.json --out /app/work/granularity.json` 检查粒度：并列连词、多主体、多结局、因果堆叠会被标 `needs_split`。
3. 对 `needs_split` 的断言回到原文重拆；确认单条可判真假后进入证据绑定。不要把拆不开的长句硬标 success。

### Step 2 — 绑定证据与来源

**核对断言、证据与发布信息**

断言中的数字必须出现在支撑短引内。涉及图表时将真正含数值的单位建为锚点。证据定位复用输入锚点的 locator。只有任务要求 RDF 时才导出，按 assertion、provenance、publication info 与 head 分图；本地 ID 可用作预览，实际发布状态按回执记录。 [Nanopublication Guidelines](https://nanopub.net/docs/guidelines/)


1. 每条断言在**同一锚点内**找最小充分片段作 `evidence.quote`，填 `locator`、`evidence_type`、`sufficiency`。
2. 直接观察/统计估计/作者解读/间接推论要区分；间接推论不得标 `direct_observation`。
3. 填 `source_ref`（论文标识、作者、年份、版本/DOI、数据来源）。材料没给的字段写 `null`。
4. 找不到支撑的断言标 `unsourced`，保留断言并写入 `uncertainty`，不得删除来"美化"结果。

### Step 3 — 去重与受控导出

1. 合并同事实不同表述，保留全部证据锚点；判定写入 `dedup_decisions`。
2. 把断言按 `rules/relation_vocab.yaml` 导出为 `nanopub_export.json`（subject/relation/object/qualifier/evidence/source_ref/assertion_id）。
3. 保存 ≥20 条断言样例到 `assertions.jsonl`（示例材料也可，须标注"示例"）。

### Step 4 — 校验与交付

1. 运行 `python scripts/verify_result.py --result /app/output/result.json --anchors /app/work/anchors.json --case /input/case.json --out /app/output/verification.json`。
2. 若 `verification.json` 有 error，逐条修复后重跑；不得删断言来绕过检查。
3. 运行对照：`python scripts/compare.py --baseline <基础Agent结果> --skill /app/output/result.json --anchors /app/work/anchors.json --out /app/output/comparison.md`。数字必须真跑。
4. 对齐 rubric 逐项自查，改动写入 `change_log.md`。

## 4. 输出字段（核心）

```json
{
  "case_id": "...",
  "input_id": "...",
  "status": "success | partial | cannot_determine | refused",
  "status_reason": "...",
  "task_scope": {"requested": "...", "covered_anchors": ["..."], "skipped_anchors": []},
  "source": {"paper_id": "...", "title": "...", "authors": [], "year": null, "version": null, "doi": null, "data_source": null},
  "assertions": [
    {
      "assertion_id": "a1",
      "text": "一条可独立判真假的事实",
      "subject": "...", "relation": "ASSERTS", "object": "...",
      "qualifier": {"population": null, "condition": null, "timeframe": null, "scope": null},
      "anchor_id": "p3",
      "evidence": {
        "quote": "原文连续片段", "locator": "section_id=p3/p[2]",
        "evidence_type": "direct_observation | statistical_estimate | author_interpretation | indirect_inference",
        "sufficiency": "minimal_sufficient | partial | insufficient"
      },
      "source_ref": {"paper_id": "...", "authors": [], "year": null, "version": null, "doi": null},
      "confidence_basis": "...",
      "quality_flags": []
    }
  ],
  "dedup_decisions": [],
  "quality_check": [],
  "uncertainty": [],
  "changes": []
}
```

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 扫描版无文本层 | `status=partial`，写 `status_reason`，进 `uncertainty`；不OCR猜内容 |
| 证据跨图表 | `evidence_type` 标 `figure_table`，`locator` 写图/表号，标人工核对 |
| 断言找不到支撑 | 保留断言，标 `unsourced`，进 `uncertainty`；不删不编 |
| 断言与证据冲突 | 两说并存，标 `conflict` 与 `mismatch`，`status=partial` |
| 字段缺失 | 写 `null` + 原因；不补造作者、年份、DOI |
| 多论文材料 | 每断言的 `source_ref` 独立指向所属论文，禁止跨论文借证据 |

## 6. 预算与红线

- 资源：≤50 UTF-8 文本文件、单文件≤500KB、总≤2MB、禁符号链接。
- 运行：64 模型请求 / 900 秒 / 每次响应 16384 tokens。
- 不提交预制答案、白板或预生成正式结果；不虚构 benchmark 分数。
- 合成示例中的数字只证明脚本能工作，**严禁搬进提交材料**。
