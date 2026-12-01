---
name: evidence-bound-literature-kg
description: 把两篇独立科研论文的正文段落转成带原文证据的知识图谱：每个实体节点与关系边绑定独立 source_id、JATS paragraph_id 和原文短引；处理别名归一与同名冲突（合并须有依据、不同对象禁止强制合并）；严守跨篇隔离（不把不同论文的样本/条件/数值合成一个结论，根 DOI/title/authors 只属第一篇）；按受控关系词表导出，给出至少三个带证据的查询和增量更新记录，并用脚本客观判定。适用于"文献知识图谱/实体关系抽取/证据绑定/别名合并/跨篇对齐/图谱查询/增量更新"类请求。纯翻译、仅润色、仅排参考文献格式、仅修 PDF 版式、单篇文献只要摘要式总结时不触发本技能。
---

# 证据绑定的文献知识图谱构建

按题面四个关注点工作，全部落到可脚本客观判定的规则上：

| 关注点 | 机制 | 判定位置 |
|---|---|---|
| 抽得准 | 节点/边必须回指原文连续片段，不凭常识补概念 | `rules/graph_kernel.yaml` + `check_graph.py` |
| 连得对 | 受控关系词表、方向固定，共现/综述转述/推测不得当直接证据 | `rules/relation_vocab.yaml` |
| 对得齐 | 别名合并须有 merge_basis；同名不同对象标 distinct | `rules/alias_merge.yaml` |
| 查得到、回得去 | ≥3 个真实查询给结果子图+证据；无结果标「无法确定」 | `check_graph.py` 查询检查 |

**内核 = 证据绑定 + 别名合并决策 + 跨篇隔离红线。**

## 1. 输入事实边界（不可协商）

- 输入为两篇**独立、真实、许可可再分发**的论文文本：`corpus-manifest.json` 列各 DOI/作者/来源哈希/许可证；`material.json` 是两篇正文段落的汇总索引；`primary-material.json` 为第一篇，`secondary-material.json` 为新增第二篇。
- **根级 DOI / title / authors 属于第一篇**，不得套到第二篇；归属以 `corpus_manifest.role=primary` 的 `source_id` 为准。
- 位置是组织方 **JATS 段落 ID**，不是 PDF 页码。本包**无 PDF 页码**，禁止把自建 `p1` / `第1页` 当定位；「自建」指该 ID 不在材料真实锚点表中，材料真实 JATS ID 恰好形如 `p1` 时不算自建。
- 正文行内公式/上下标已线性化；原 `secondary-publisher.xml` 仅供核对。不提供图像像素、补充附件、底层临床或实验数据，**不推断其中数值**。
- 同一篇的 JSON / Markdown / XML 多种文件格式**不算跨篇证据**。
- 以实际读到的文件为准，不根据领域标签假设内容；材料缺失、源内冲突、未报告一律如实保留。

## 2. 硬规则

| 编号 | 规则 |
|---|---|
| R1 证据绑定 | 每个实质节点和每条边必须同时含 `source_id`、`paragraph_id`、`quote`；缺任一即 error。 |
| R2 原文可核 | `quote` 经空白归一后须在对应段落原文中核到**连续片段**；不得拼接、不得改写。 |
| R3 位置口径 | `paragraph_id` 只用材料真实 JATS ID；出现 `p1` / `第1页` 等自建页码一律 error。「自建」= 该 ID 不在材料真实锚点表中。 |
| R4 别名合并 | 有 `canonical_id` 指向他人即构成合并，必须给 `merge_basis`（`same_doi` / `full_abbrev` / `author_stated_same_object`），且依据本身也要有来源与引文。跨来源合并只允许 `same_doi` 且 DOI 必须一致。 |
| R5 同名冲突 | 同名节点来自不同 `source_id` 且 dataset/sample/model/condition 不同，必须标 `distinct` 并写入 `merge_decisions`；禁止用 `canonical_id` 或 `decision=merged` 强制合并。 |
| R6 跨篇隔离 | 每个节点/边只属于一个 `source_id`；`derived_from` 与边端点不得跨来源；不同论文的条件、样本、数值不得合成一个结论节点或边。 |
| R7 根归属 | 根 DOI/title/authors 只出现在 primary 来源；非 primary 来源不得与之相同。 |
| R8 关系受控 | `relation` 只能取 `USES/COMPARES/OUTPERFORMS/SUPPORTS/CONTRADICTS/ASSOCIATED_WITH/MEASURES/LIMITS`；方向固定 `forward`；共现、综述转述、推测不得当直接证据。 |
| R9 查询可回溯 | ≥3 个真实查询，每个给 `result_nodes`/`result_edges` 与逐条证据；无结果 `status=no_result` 且 `answer=无法确定`。 |
| R10 增量更新 | 新论文加入保留既有节点编号；新增/合并/冲突/不变均须记录。 |
| R11 状态诚实 | `status` 取 `success/partial/cannot_determine/refused`；非 success 必给 `status_reason` 与人工接管位置。 |
| R12 不编造 | 材料未报告写 `null` 并进 `uncertainty`；冲突两说并存；不推断图像/附件/底层数据中的数值。 |
| R13 示例红线 | `examples/` 全为合成、标注 EXAMPLE-ONLY；合成数字不得进入提交材料；不虚构日志/trace/分数。 |

## 3. 工作流

### Step 0 — 识别输入与锚点

1. 读 `task.md`，确认任务范围、必须交付项与证据范围。
2. `python scripts/inspect_case.py --case /input/case.json --out /app/work`
   → `anchors.json`（真实 JATS 段落 ID）、`source_candidates.json`（含根归属）、`candidates.json`、`manifest.md`。
3. 核对两篇来源与根归属；确认段落 ID 不是页码。若锚点形似页码，先回到原材料找真实 ID，不得沿用。

### Step 1 — 建图并绑定证据

1. 逐段抽实体节点：填 `node_id`/`label`/`type`/`source_id`/`paragraph_id`/`quote`；同名实体填 `identity`（dataset/sample/model/condition）供冲突判定。
2. 逐段抽关系边：填 `edge_id`/`subject`/`relation`/`object`/`direction=forward`/`source_id`/`paragraph_id`/`quote`/`evidence_type`/`condition`。
3. 别名：缩写/全称指向同一对象时，别名节点保留自己的证据，`canonical_id` 指向规范节点并写 `merge_basis`。
4. 跨篇同名不同对象：各自保留独立节点，写 `decision=distinct` 的 `merge_decisions` 记录，不画跨篇证据边。

### Step 2 — 查询与增量

**复核查询结果的证据**

查询证据沿用图谱的来源、原段号、连续原文三元组。回看返回的节点与边是否支撑该回答，空结果保持空节点、空边和空证据。结构校验与语义复核分开执行。 [W3C SHACL](https://www.w3.org/TR/shacl/)


1. 执行 ≥3 个真实查询，每个给结果子图与逐条证据；查不到写 `status=no_result` + `answer=无法确定`。
2. 写 `incremental_update`：`preserved_node_ids` 保留第一篇编号，`records` 登记 added/distinct/conflict/unchanged。

### Step 3 — 客观校验

1. `python scripts/check_graph.py --result /app/output/result.json --case /input/case.json --out /app/output/verification.json`
2. `python scripts/verify_result.py --result /app/output/result.json --case /input/case.json --out /app/output/verification.json`
   - 加 `--tamper-test` 可在本地对 6 类篡改回归，确认内核仍全部抓住。
3. 有 error 逐条修复后重跑；**不得删节点/边绕过检查**，不得把未报告项写成事实。
4. 对照：`python scripts/compare.py --baseline <基础Agent结果> --skill /app/output/result.json --case /input/case.json --out /app/output/comparison.md`。数字必须真跑。

### Step 4 — 交付

输出 `/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ `verification.json` + `comparison.md`；改动写入 `change_log.md`。不提交预制答案或预生成正式结果。

## 4. 输出 schema（核心）

```json
{
  "case_id": "...",
  "status": "success | partial | cannot_determine | refused",
  "status_reason": "...",
  "sources": [{"source_id": "SRC-A", "role": "primary", "doi": null, "title": null, "authors": [], "source_hash": null, "license": null}],
  "root_metadata": {"doi": null, "title": null, "authors": []},
  "root_attribution": {"source_id": "SRC-A", "basis": "..."},
  "nodes": [{
    "node_id": "N01", "label": "...", "type": "method | material | dataset | sample | model | metric | value | conclusion",
    "source_id": "SRC-A", "paragraph_id": "para-A01", "quote": "原文连续片段",
    "identity": {"dataset": null, "sample": null, "model": null, "condition": null},
    "canonical_id": null, "merge_basis": null, "derived_from": [], "evidence_strength": null
  }],
  "edges": [{
    "edge_id": "E01", "subject": "N01", "relation": "USES", "object": "N04",
    "direction": "forward", "source_id": "SRC-A", "paragraph_id": "para-A01",
    "quote": "原文连续片段", "evidence_type": "direct_statement", "condition": null
  }],
  "merge_decisions": [{"decision": "merged | distinct | candidate_rejected", "node_ids": [], "basis": null, "reason": null, "evidence": null}],
  "queries": [{
    "query_id": "Q1", "question": "...", "status": "success | no_result", "answer": "...",
    "result_nodes": [], "result_edges": [],
    "evidence": [{"source_id": "SRC-A", "paragraph_id": "para-A01", "quote": "..."}]
  }],
  "incremental_update": {"base_source_id": "SRC-A", "added_source_id": "SRC-B",
    "preserved_node_ids": [], "numbering_policy": "...",
    "records": [{"action": "added | merged | distinct | conflict | unchanged", "node_ids": [], "reason": "..."}]},
  "uncertainty": [{"item": "...", "reason": "...", "value": null}],
  "changes": []
}
```

## 5. 异常处理

| 情况 | 处置 |
|---|---|
| 文献缺失 / 材料不完整 | `status=partial` 或 `cannot_determine`，写 `status_reason` 与人工接管位置；不凭标签补内容。 |
| PDF 无法解析 / 无文本层 | 如实记 `status=partial`；**不 OCR 猜内容**、不自建页码；仅用已提供的 JATS 文本。 |
| 实体同名 / 疑似同一对象 | 给 `identity` 对照；有合并依据才合并；不同对象标 `distinct` 并写决策记录，不强迫合并。 |
| 关系证据冲突 | 两说并存，`status=partial`，写 `uncertainty`；不把冲突压成单一结论。 |
| 跨篇候选合并 | 跨来源只允许 `same_doi` 且 DOI 一致；否则保留为不同节点并记 `candidate_rejected`。 |
| 查询无结果 | `status=no_result`，`answer=无法确定`，可空 `evidence`，并给 `note` 说明材料未报告什么。 |
| 字段缺失 / 数值不可得 | 写 `null` + `uncertainty`；不编造作者、DOI、数值，不推断图像/附件/底层数据。 |

## 6. 预算与红线

- 资源：≤50 UTF-8 文本文件、单文件≤500KB、总≤2MB、禁符号链接；脚本仅用 Python 标准库，不联网、不调 API。
- 运行：64 模型请求 / 900 秒 / 每次响应 16384 tokens（平台记录，不自造）。
- 本题为人工评审，无机器分数；改 Skill 的依据必须来自本地对照闭环。
- `examples/` 合成样例严禁提交；README 实测数字须标注「合成、不可提交」；`GITHUB_URL.txt` 仅占位符。
- GitHub 公开作品链接为 +5 附加分，须用未登录浏览器验证可见后再替换占位符。
