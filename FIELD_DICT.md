# 字段字典 — evidence-locked-bilingual-translation

> 本文件定义 `result.json` 每个字段的必填性、类型、允许值与判定口径。
> 核心约定：`result.json` = **16 字段信封** + **内部双语数据** + **`output_contract` 原样回填的全部键**。
> `output_contract` 声明的键若与内部字段同名，直接用内部值；否则写 `null`/`[]`。**不改名、不删未知键、不遗漏。**

## 1. 16 字段信封（每次都存在；缺值 null/[]/{}）

| 字段 | 类型 | 必填内容 |
|---|---|---|
| `case_id` | string | 与输入 `case.json` 一致，不自造 |
| `status` | enum | `success` / `partial` / `cannot_determine` / `refused`（对应题面"成功/部分完成/无法判断/拒答"） |
| `summary` | string | 2–4 句：做了什么、覆盖范围、主要结论、限制 |
| `artifacts` | array | 每个主产物一条 `{path, kind, description}`，路径真实存在且非空 |
| `primary_result` | object | 可程序读取的主结果索引（见 §3） |
| `evidence` | array | 关键结论的证据条目，quote 逐字可检索（见 §4） |
| `sources` | array | 输入材料清单：文件、类型、可读性 |
| `coverage` | object | `{required, done, rate, missing[], notes}`，必须有分母与缺失项 |
| `verification` | object | 机械校验摘要 `{checks[], fail_count, warn_count}` |
| `uncertainty` | array | 已交付但不确信/未报告/冲突的点，逐条"是什么+为什么+需要什么" |
| `pending_human` | array | 必须人工接管的项，每条给定位与可执行动作 |
| `errors` | array | 运行错误、异常、脚本失败记录 |
| `degradations` | array | 降级路径：用了哪个后备方案、损失了什么、影响范围 |
| `changes` | array | 相对输入的改动记录（无改动写空数组） |
| `runtime` | object | `{requests, elapsed_seconds, script_versions}`，真实值，不知道写 null |
| `output_contract` | object | 输入里的 `output_contract` **原样透传**；输入没有写 `{}` |

## 2. 状态判定（由计数驱动，不自评）

| status | 何时使用 |
|---|---|
| `success` | `coverage.rate == 1.0` 且 `fail_count == 0`，无占位符、无未译项、保真项全部 `kept` |
| `partial` | 有可用译文，但存在缺口/降级/未核验/待人工项 |
| `cannot_determine` | 材料无文字层且 OCR 不可用、无法给出任何可靠译文，或脚本异常无法判断 |
| `refused` | 材料加密/权限受限，或 `case.json` 缺失/坏 JSON（输入不可读，拒答而非编造） |

非 `success` 必须写 `status_reason` 与可人工接管位置。

## 3. `primary_result`（翻译类主结果索引）

```json
{
  "unit_index": [{"id": "s1", "order": 1, "locator": "paragraph_id=p1", "src_chars": 200, "translated": true}],
  "glossary": [{"src": "Heart failure", "aliases": ["HF"], "tgt": "心力衰竭", "status": "locked|pending", "anchor_id": "s1", "basis": "领域惯例"}],
  "coverage": {"units_total": 12, "units_translated": 12, "units_pending": 0, "placeholder_hits": 0}
}
```

主结果要能被程序读取；行文正文放 `translation.md`，`primary_result` 只放可核对的索引。

## 4. `evidence` 条目

```json
{"id": "E1", "claim": "段落 s1 的译文", "quote": "逐字原文片段", "locator": "paragraph_id=p1", "kind": "direct|derived", "verified": true}
```

- `quote` 必须逐字可检索（可跨行不跨段）；匹配失败要 `verified:false` 并进 `uncertainty`，不能删掉了事。

## 5. 内部双语数据

### glossary[] 术语表

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `term` | string | 是 | 原文术语；大小写不敏感比对 |
| `aliases` | array[string] | 否 | 缩写、复数、同义写法 |
| `translation` | string | 是 | 全篇唯一译名；同一 term 出现第二个译名 → error |
| `anchor_id` | string | 是 | 术语出现位置，必须在 anchors.json 核到；**没有 quote 不锁定** |
| `decision_basis` | string | 是 | `领域惯例` / `原文定义` / `术语表` / `待人工确认` |
| `source_id` | string | 多文献必填 | 术语来自哪篇 |

### segments[] 段落对照

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `segment_id` | string | 是 | 本技能段落号，如 `s1` |
| `order` | int | 是 | 从 1 起严格递增，不跳号 |
| `source_anchor` | string | 是 | 对应锚点 ID，存在于 anchors.json 且全表唯一 |
| `source_id` | string | 多文献必填 | 来源材料标识 |
| `source_text` | string | 是 | 与锚点原文逐字一致（空白归一） |
| `translation` | string | 是 | 译文；`success` 时不得为空、不得含占位符 |
| `terms_used` | array | 本段有术语时 | `[{term, translation}]`，与 glossary 一致 |
| `translation_note` | string | 有译文时 | 译法依据、难点取舍、承接说明 |
| `evidence` | array | 是 | 至少一条 `{anchor_id, quote, location}` |
| `untranslated` | array | 否 | `{token, reason, action}`，action ∈ `人工确认/需要OCR/需要原文` |

**三种占位符语义**：`〔待补:…〕` 未做 / `〔未译:…〕` 工具无法处理 / `〔存疑:…〕` 已译不确信。脚本据此判覆盖率。

### fidelity_check[] 保真项

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `kind` | enum | 是 | `number`/`unit`/`formula`/`citation`/`negation`/`qualifier`/`figure_table`/`reference`(指代)/`causal`(因果·让步·比较) |
| `source_value` | string | 是 | 原文原样值，如 `12.5 mg`、`[7]`、`no significant difference` |
| `anchor_id` | string | 是 | 来源锚点 |
| `status` | enum | 是 | `kept`（原样）/`changed`（调整）/`missing`（原文有译文丢）/`unclear`（读不清） |
| `note` | string | 条件必填 | `status != kept` 时必填 |

### source_map[] / uncertainty[] / changes[]

| 字段 | 说明 |
|---|---|
| `source_map[].source_id` | 材料标识 |
| `source_map[].label` | 材料标题/文件名（可选） |
| `source_map[].locator_type` | `paragraph_id`/`section_id`/`block_id`/`page`/`none`；无稳定标识写 `none`，**不得自建页码** |
| `uncertainty[].item/reason/action` | 不确定项 + 为什么 + 建议人工动作 |
| `changes[].field/from/to/reason` | 改动字段路径 + 前后值 + 依据 |

## 6. 严禁事项

1. 不把合成示例的字段值搬进正式结果。
2. 不写官方未提供的 case_id、页码、术语译名来源。
3. 不用"译文更通顺"掩盖数字、否定、限定条件的改变。
4. 不在 `translation` 里补原文没有的信息。
5. 不伪造 `runtime`、benchmark 分数或软件状态。
