# 字段字典｜阅读15 文献知识图谱构建

> 均为内部工作字段；若官方 `output_contract` 使用不同名称，按官方字段优先映射，内部字段用于脚本校验。
> 位置字段一律是材料真实 JATS `paragraph_id`，不是 PDF 页码。

## 顶层

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `case_id` | string | ✅ | 原样取自输入 |
| `input_id` | string | 建议 | 材料标识 |
| `status` | enum | ✅ | `success`/`partial`/`cannot_determine`/`refused` |
| `status_reason` | string | 条件必填 | 非 success 必填，含原因与人工接管位置 |
| `task_scope` | object | 建议 | `requested`/`covered_sources`/`covered_paragraphs`/`skipped_paragraphs` |
| `sources` | array | ✅ | 两篇独立来源，逐篇独立元数据 |
| `root_metadata` | object | ✅ | 只属于第一根来源的 DOI/title/authors |
| `root_attribution` | object | ✅ | `source_id`（primary）+ `basis` |
| `nodes` | array | ✅ | 实体节点 |
| `edges` | array | ✅ | 关系边 |
| `merge_decisions` | array | 建议 | 合并/distinct/候选否决记录 |
| `queries` | array | ✅ | ≥3 个真实查询 |
| `incremental_update` | object | ✅ | 新增论文的编号保留与处置记录 |
| `uncertainty` | array | ✅ | 未报告/冲突/无法判断项 |
| `changes` | array | 建议 | 迭代改动记录 |

## sources[*]

| 字段 | 类型 | 说明 |
|---|---|---|
| `source_id` | string | 独立论文标识，如 `SRC-A`/`SRC-B` |
| `role` | enum | `primary` / `secondary` |
| `doi` | string/null | 论文 DOI；缺失写 null |
| `title` | string/null | 标题 |
| `authors` | array/null | 作者列表 |
| `source_hash` | string/null | corpus-manifest 的来源哈希 |
| `license` | string/null | 许可证 |

## root_metadata / root_attribution

| 字段 | 说明 |
|---|---|
| `root_metadata.doi/title/authors` | 根级元数据，**只属于第一篇**；不得出现在非 primary 来源 |
| `root_attribution.source_id` | 归属来源，须等于 `role=primary` 的 `source_id` |
| `root_attribution.basis` | 归属依据（corpus-manifest 或字段一致） |

## nodes[*]

| 字段 | 类型 | 说明 |
|---|---|---|
| `node_id` | string | 稳定编号；增量更新时旧编号不变 |
| `label` | string | 原文实体名 |
| `type` | enum | `method`/`material`/`dataset`/`sample`/`model`/`metric`/`value`/`conclusion`/`researcher`/`task` 等（不强制枚举但建议稳定） |
| `source_id` | string | **必填**，所属独立论文 |
| `paragraph_id` | string | **必填**，材料真实 JATS 段落 ID |
| `quote` | string | **必填**，该段落原文连续短引 |
| `identity` | object | `dataset`/`sample`/`model`/`condition`，用于同名不同对象判定 |
| `canonical_id` | string/null | 别名指向的规范节点；指向他人即构成合并 |
| `merge_basis` | object/null | `kind`/`source_id`/`paragraph_id`/`quote`/`reason`，合并必填 |
| `derived_from` | array | 结论所依赖的节点编号；不得跨 source_id |
| `evidence_strength` | string/null | `direct_statement`/`measured_value`/`author_interpretation` 等 |

## edges[*]

| 字段 | 类型 | 说明 |
|---|---|---|
| `edge_id` | string | 稳定编号 |
| `subject` / `object` | string | 必须是已存在的 `node_id`，且与边同 `source_id` |
| `relation` | enum | 见 `rules/relation_vocab.yaml` |
| `direction` | enum | 固定 `forward` |
| `source_id` / `paragraph_id` / `quote` | string | **必填**，边的证据三元组 |
| `evidence_type` | enum | `direct_statement`/`measured_value`/`author_interpretation`；禁用 `cooccurrence`/`review_restatement`/`speculation`/`figure_table` 当直接证据 |
| `condition` | string/null | 适用条件（样本/数据集/范围） |

## merge_decisions[*]

| 字段 | 说明 |
|---|---|
| `decision` | `merged`/`distinct`/`candidate_rejected` |
| `node_ids` | 涉及的节点编号 |
| `basis` / `reason` | 合并依据或不合并原因 |
| `evidence` | 合并依据的来源与引文（建议） |

## queries[*]

| 字段 | 说明 |
|---|---|
| `query_id` / `question` | 查询标识与问题 |
| `status` | `success` / `no_result` |
| `answer` | 答案；`no_result` 时必须为 `无法确定` |
| `result_nodes` / `result_edges` | 结果子图，引用须存在 |
| `evidence` | 逐条 `{source_id, paragraph_id, quote}`；`no_result` 可为空 |
| `note` | 无结果时说明材料未报告什么 |

## incremental_update

| 字段 | 说明 |
|---|---|
| `base_source_id` / `added_source_id` | 原有来源 / 新增来源 |
| `preserved_node_ids` | 保留的既有节点编号，须全部存在 |
| `numbering_policy` | 编号策略说明 |
| `records` | `action` ∈ `added`/`merged`/`distinct`/`conflict`/`unchanged`，附 `node_ids` 与 `reason` |

## 判定口径

- **证据绑定**：`source_id + paragraph_id + quote` 缺一即 error；quote 必须空白归一后可在段落原文中连续匹配。
- **位置口径**：`p1`/`page 1`/`第1页` 等自建页码当定位即 error；锚点须来自材料真实 JATS ID。「自建」= 该 ID 不在材料真实锚点表中，材料真实 JATS ID 形如 `p1` 不算自建。
- **别名合并**：`canonical_id` 指向他人而缺 `merge_basis`、`merge_basis` 缺字段或引文不可核、跨来源非 `same_doi` 或 DOI 不一致，均 error。
- **同名冲突**：跨来源同名且 `identity` 不同须有 `distinct` 记录；被 `merged` 或 `canonical_id` 强并即 error。
- **跨篇隔离**：节点/边单来源；`derived_from` 与边端点不跨来源；根元数据不得套到非 primary 来源。
- **查询**：数量 ≥3；无结果标 `无法确定`；引用节点/边须存在。
- **增量**：`preserved_node_ids` 全存在，`records` 非空且 action 合法。
