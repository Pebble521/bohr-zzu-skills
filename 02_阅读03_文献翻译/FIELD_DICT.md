# 字段字典 — 证据锁定式文献翻译

> 本文件定义 `result.json` 每个字段的必填性、类型、允许值与判定口径。脚本 `verify_result.py` 按此字典校验。
> 约定：字段名与本技能规范一致；若官方 `case.json` 的 `output_contract` 另有字段名，在交付时做映射，**不得删除官方字段**。

## 顶层字段

| 字段 | 类型 | 必填 | 允许值 / 说明 |
|---|---|---|---|
| `case_id` | string | 是 | 必须与输入 `case.json` 的 case_id 一致；不得自造 |
| `input_id` | string | 是 | 输入材料标识；材料没给可用锚点文件的 input_id |
| `translation_direction` | string | 否 | 如 `en-zh`、`zh-en`；从 `task.md` 判定，判不出写 `unclear` |
| `status` | enum | 是 | `success` / `partial` / `cannot_determine` / `refused` |
| `status_reason` | string | 非 success 必填 | 写明原因与可人工接管位置 |
| `glossary` | array | 是 | 术语表，见下表；可为空数组但须在 uncertainty 说明 |
| `segments` | array | 是 | 段落级双语对照，见下表 |
| `fidelity_check` | array | 是 | 保真项核对，见下表 |
| `source_map` | array | 是 | 输入材料清单 |
| `uncertainty` | array | 是 | 不确定/未报告/冲突项 |
| `changes` | array | 是 | 改动记录；无改动写空数组 |

## glossary[] 术语表

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `term` | string | 是 | 原文中的术语原文；大小写不敏感比对 |
| `aliases` | array[string] | 否 | 缩写、复数、同义写法 |
| `translation` | string | 是 | 全篇唯一译名；同一 term 出现第二个译名 → error |
| `anchor_id` | string | 是 | 该术语在原文出现的位置；必须能在 anchors.json 核到 |
| `decision_basis` | string | 是 | `术语表` / `领域惯例` / `原文定义` / `待人工确认`，可加理由 |
| `source_id` | string | 多文献必填 | 术语来自哪篇 |

**术语一致判定**：脚本收集 glossary 中每个 term 的 `translation` 及 `aliases`，扫描全部 `segments[*].translation`，若某 term 的译名在甲段用 A、乙段用 B（即同一 term 对应两个不同中文译名出现），记 error。更稳妥的做法是每段填 `terms_used`，脚本优先核对 `terms_used` 与 glossary 是否一致。

## segments[] 段落对照

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `segment_id` | string | 是 | 本技能生成的段落号，如 `s1`、`s2` |
| `order` | int | 是 | 从 1 起，按原文顺序严格递增，不跳号 |
| `source_anchor` | string | 是 | 对应锚点 ID；必须存在于 anchors.json，且全表唯一 |
| `source_id` | string | 多文献必填 | 来源材料标识 |
| `source_text` | string | 是 | 原文段落全文，不得为空；脚本核对与锚点文本一致（空白归一） |
| `translation` | string | 是 | 译文；`status=success` 时不得为空 |
| `terms_used` | array | 本段有术语时 | `[{term, translation}]`；本段实际用到的术语及译名 |
| `translation_note` | string | 有译文时 | 译法依据、难点取舍、承接上段说明 |
| `evidence` | array | 是 | 至少一条，见下表 |
| `untranslated` | array | 否 | 见下表 |

`evidence`：

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `anchor_id` | string | 是 | 必须等于所在段的 `source_anchor` |
| `quote` | string | 是 | 原文连续片段；脚本核对是否出现在锚点文本中（空白归一） |
| `location` | string | 是 | 使用锚点的原始 `locator`；缺失时用临时键并声明其来源 |

`untranslated`：

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `token` | string | 是 | 未能翻译的原文片段或对象 |
| `reason` | string | 是 | 如"图片无文字层""扫描模糊""原文残缺" |
| `action` | enum | 是 | `人工确认` / `需要OCR` / `需要原文` |

## fidelity_check[] 保真项

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `kind` | enum | 是 | `number` / `unit` / `formula` / `citation` / `negation` / `qualifier` / `figure_table` |
| `source_value` | string | 是 | 原文中的原样值，如 `12.5 mg`、`[7]`、`no significant difference` |
| `anchor_id` | string | 是 | 来源锚点 |
| `status` | enum | 是 | `kept`（原样保留）/ `changed`（译文调整，须说明）/ `missing`（原文有译文丢）/ `unclear`（读不清，须人工确认） |
| `note` | string | 条件必填 | `status != kept` 时必填，说明原因与处置 |

**保真核对口径**：脚本检查保真记录的来源片段，并直接比较译文与原文中的常见数字、方括号引文、数值单位对、公式符号与图表编号。正则候选需审阅；段内语义、复杂公式与适用条件由译者按句对照。

## source_map[]

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `source_id` | string | 是 | 材料标识 |
| `label` | string | 否 | 材料标题或文件名 |
| `locator_type` | enum | 是 | `paragraph_id` / `section_id` / `block_id` / `page` / `none`；无稳定标识写 `none`，不得自建页码 |

## uncertainty[] / changes[]

| 字段 | 类型 | 说明 |
|---|---|---|
| `uncertainty[].item` | string | 不确定项 |
| `uncertainty[].reason` | string | 为什么不确定 |
| `uncertainty[].action` | string | 建议的人工动作 |
| `changes[].field` | string | 改动的字段路径 |
| `changes[].from` / `to` | string | 改动前后 |
| `changes[].reason` | string | 改动依据 |

## 状态判定

| status | 何时使用 |
|---|---|
| `success` | 所有原文锚点都被覆盖、无 error、无未译项、保真项全部 `kept` |
| `partial` | 有 `untranslated` 或保真项 `changed/missing/unclear`，或部分段落无法翻译 |
| `cannot_determine` | 材料无文字层、扫描件不可读，无法给出任何可靠译文 |
| `refused` | 材料加密、权限受限或任务违反使用边界 |

## 严禁事项

1. 不把合成示例的字段值搬进正式结果。
2. 不写官方未提供的 case_id、页码、术语译名来源。
3. 不用"译文更通顺"掩盖数字、否定、限定条件的改变。
4. 不在 `translation` 里补原文没有的信息。
