# 字段字典（阅读10｜文献总结与结构化笔记）

> 若官方 case 的 `output_contract` 定义了不同字段名，**以官方为准**，本表字段做映射；不得删除官方字段。

## 顶层

| 字段 | 类型 | 必填 | 允许值 / 说明 |
|---|---|---|---|
| `case_id` | string | 是 | 必须与输入 case 的 `case_id` 一致 |
| `input_id` | string | 是 | 输入材料标识；多材料时写数组或逗号分隔 |
| `status` | enum | 是 | `success` / `partial` / `cannot_determine` / `refused` |
| `status_reason` | string | 条件必填 | `status != success` 时必填，说明原因与可人工接管位置 |
| `paper_card` | object | 内部结果必填 | 主文献的六块论文卡片，见下 |
| `paper_cards` | array | 按任务需要 | 每个对象含同样六块及自己的 `source_id`，按官方合同映射 |
| `section_notes` | array | 是 | 按原论文章节顺序的笔记 |
| `knowledge_points` | array | 是 | 可检索知识点条目 |
| `claims` | array | 是 | 单一可验证论断 |
| `source_map` | array | 多文献必填 | `source_id` / `label` / `locator_type` |
| `uncertainty` | array | 是 | 未报告、冲突、无法判断、人工确认项；无则 `[]` |
| `changes` | array | 是 | 字段级改动记录；无改动写 `[]` |

## paper_card（六块必填）

| 字段 | 类型 | 说明 | 缺失时写法 |
|---|---|---|---|
| `research_question` | `{value, evidence}` | 研究问题，不是摘要复述 | `value: null` + uncertainty |
| `data` | `{value, evidence}` | 数据来源、规模、版本、划分 | 同上 |
| `method_conditions` | `{value, evidence}` | 方法、参数、运行环境、条件 | 同上 |
| `findings` | `[{text, scope, evidence}]` | 主要发现，`scope` 写适用范围 | 空数组 + uncertainty |
| `limitations` | `[{text, evidence}]` | 作者明示的限制，不替作者发挥 | 空数组 + "作者未报告限制" |
| `preconditions` | `[{text, evidence}]` | 让结论成立的前提/假设/样本条件 | 空数组 + "未报告" |

## section_notes

| 字段 | 说明 |
|---|---|
| `section` | 原论文标题原文，不改写 |
| `order` | 从 1 开始，按原文顺序 |
| `summary` | 该节目的、方法、结果、结论的简短笔记，不脱离结构 |
| `evidence` | 至少 1 条证据；缺证据则该条不得写入 |

## knowledge_points

| 字段 | 说明 |
|---|---|
| `term` | 术语/变量/方法/结论的规范写法 |
| `aliases` | 缩写、同义表述、原文不同写法 |
| `definition` | 来自原文的定义；原文未定义则写"原文未定义"并标 uncertainty |
| `evidence` | 至少 1 条 |

## claims

| 字段 | 说明 |
|---|---|
| `claim` | 单一、可判断真假的论断，保留限定词与条件 |
| `scope` | 该论断成立的样本/条件/范围；无则 "未报告" |
| `confidence` | `high` / `medium` / `low`；依据证据强度与是否直接陈述 |
| `evidence` | 至少 1 条 |

## evidence（证据对象）

| 字段 | 类型 | 说明 |
|---|---|---|
| `anchor_id` | string | 输入材料中段的稳定 ID；`synthetic:` 开头表示脚本临时生成，须标 uncertainty |
| `source_id` | string | 论文标识；单篇也要写 |
| `location` | string | 例：`paragraph_id=p12` / `page=3` / `section=2.1`；无位置写 `"none"` |
| `quote` | string | 原文短引，必须能在对应锚点文本中核到（允许空白差异） |
| `role` | enum | `supports`（默认）或 `context`，实质条目至少要有支撑引文 |
| `reason` | string | `strength=inferred` 时填推断依据 |
| `strength` | enum | `direct`（原文直接陈述）/ `inferred`（推断，必须写明依据） |
| `reason` | string | 条件必填：`strength=inferred` 时必填，写明推断依据 |

## source_map

| 字段 | 说明 |
|---|---|
| `source_id` | 与 evidence 中的 source_id 一一对应 |
| `label` | 题名或输入文件名 |
| `locator_type` | `paragraph_id` / `section_id` / `pdf_page` / `lines` / `none` |

## uncertainty

| 字段 | 说明 |
|---|---|
| `item` | 哪个字段/哪条笔记有问题 |
| `reason` | `未报告` / `源内冲突` / `无文字层` / `位置未提供` / `需人工确认` 等 |
| `action` | 建议的人工动作 |

## changes

| 字段 | 说明 |
|---|---|
| `field` | 改动字段路径 |
| `from` / `to` | 改动前后（可为 null） |
| `reason` | 为什么改；合并别名的给出判据 |
