# 字段字典｜阅读14 Nanopublication

> 所有字段均为内部工作字段；若官方 `output_contract` 使用不同名称，按官方字段优先映射，内部字段用于脚本校验。

## 顶层

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `case_id` | string | ✅ | 输入案例标识，原样取自 `case.json` |
| `input_id` | string | 建议 | 材料标识 |
| `status` | enum | ✅ | `success`/`partial`/`cannot_determine`/`refused` |
| `status_reason` | string | 条件必填 | 非 success 时必填，说明原因与人工接管位置 |
| `task_scope` | object | ✅ | `requested`、`covered_anchors[]`、`skipped_anchors[]` |
| `source` | object | ✅ | 论文级来源元数据 |
| `assertions` | array | ✅ | 原子断言列表，每条见下 |
| `dedup_decisions` | array | 建议 | 合并/不合并的判定依据 |
| `quality_check` | array | 建议 | 质量检查记录 |
| `uncertainty` | array | ✅ | 未报告/冲突/无法判断/证据不足项 |
| `changes` | array | 建议 | 迭代改动记录 |

## source

| 字段 | 类型 | 说明 |
|---|---|---|
| `paper_id` | string | 论文标识（材料有则填，无则 `null`） |
| `title` | string | 标题 |
| `authors` | array[string] | 作者列表，缺失 `null` |
| `year` | int/null | 年份，缺失 `null` |
| `version` | string/null | 版本，缺失 `null` |
| `doi` | string/null | DOI，缺失 `null` |
| `data_source` | string/null | 数据来源（数据库/队列/试验注册号等） |

## assertions[*]

| 字段 | 类型 | 说明 |
|---|---|---|
| `assertion_id` | string | 稳定 ID，如 `a1` |
| `text` | string | 单一可独立判真假的事实；不含并列复合 |
| `subject` | string | 主体（人群/干预/变量/研究对象） |
| `relation` | enum | 受控关系，见 `rules/relation_vocab.yaml` |
| `object` | string | 客体（结果/数值/结论/对象） |
| `qualifier` | object | `population`/`condition`/`timeframe`/`scope`，缺失 `null` |
| `anchor_id` | string | 证据所在锚点，必须在 `anchors.json` 中 |
| `evidence.quote` | string | 原文连续片段，空白归一后须能在锚点文本中匹配 |
| `evidence.locator` | string | 材料真实提供的定位，禁止自建页码 |
| `evidence.evidence_type` | enum | `direct_observation`/`statistical_estimate`/`author_interpretation`/`indirect_inference`/`figure_table` |
| `evidence.sufficiency` | enum | `minimal_sufficient`/`partial`/`insufficient` |
| `source_ref` | object | `paper_id`/`authors`/`year`/`version`/`doi`，逐断言独立 |
| `confidence_basis` | string | 为什么给出这个置信度/证据类型 |
| `quality_flags` | array[string] | `overbroad`/`needs_split`/`mismatch`/`non_minimal`/`unsourced`/`conflict` 等 |

## 锚点（工作文件 anchors.json，由 inspect_case.py 生成）

| 字段 | 类型 | 说明 |
|---|---|---|
| `anchor_id` | string | 稳定键，优先材料真实 ID |
| `locator` | string | 材料真实定位 |
| `text` | string | 原文片段 |
| `synthetic` | bool | 是否为临时键（true 时须在 uncertainty 标注） |

## 受控词表

见 `rules/relation_vocab.yaml`。核心关系：

- `ASSERTS`：作者主张/结论
- `REPORTS`：研究报告的数值或观察
- `MEASURES`：测量了某指标
- `COMPARES`：比较了两组/两条件
- `ASSOCIATED_WITH`：统计关联（不得写成因果）
- `LIMITS`：限定条件/局限
- `CONTRASTS`：对比或不一致结果
- `CAUSES`：仅在原文明确因果设计且限定成立时使用

## 判定口径

- **原子性**：一条断言只判一件事；含并列连词、多主体、多结局、因果堆叠者为 `needs_split`。
- **最小充分证据**：证据片段短到只覆盖该断言所需，且长到足以支撑；整段摘要为 `non_minimal`。
- **来源可追**：断言→证据→论文→作者→年份→版本链路缺任一环须说明，不得编造。
- **导出合规**：`relation`/`evidence_type`/`sufficiency` 超出词表即 error。
