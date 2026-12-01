---
name: methods-experiment-section-repro-kernel
description: 把散落的实验材料整理成可复现的方法与实验章节结构化结果，逐项写全步骤/设置/参数/数据集/对照/复现，逐参数溯源到 config/log/material/author_confirm，校验参数值与正文数值均可在原始材料回溯、不新增材料外事实，把缺口与冲突标为需人工确认。适用于方法与实验章节写作、改写、结构化、可复现性核查、参数溯源、数值可回溯类请求。遇到纯翻译、仅润色语言、仅整理参考文献格式、纯结果讨论段写作且不涉方法参数的任务时不触发本技能。
---

# 写作09｜方法与实验章节写作（可运行骨架）

按题面四个关注点工作：**写得全**（六类要素齐全）、**写得准**（参数溯源 + 数值可回溯）、**做得着**（复现清单齐全）、**说得住**（缺口显式标注、限制落到具体失效场景）。

**内核（得分点）**：参数溯源 + 数值可回溯（不新增材料外事实）+ 六要素齐全。三者全部由 `scripts/check_repro.py` 客观判定，不靠自述。

## 1. 触发与不触发

**触发**：方法与实验章节的写作、改写、校对、结构化；参数表生成与对齐；数据集与划分描述；对照实验可比性核查；复现清单核查；从配置/日志/代码说明抽取要素并发现缺口追问。

**不触发**：纯翻译；仅润色语言；仅整理参考文献格式；仅改 PDF 版式；纯结果/讨论段写作且不涉及方法参数。

## 2. 运行时输入输出

- 输入：`/input/case.json` 与 `task.md`；资源入口 `environment/resources.yaml`。**以实际读到的文件为准，不根据领域标签假设内容。**
- 工作目录：`/app/work`；最终产物放 `/app/output`。
- 必交：`/app/output/result.json`，含 `case_id` 与 case 中 `output_contract` 声明的全部字段。内部字段先生成并校验，再按官方字段映射，以官方字段类型为准。
- 建议同时交付：`verification.json`、`comparison.md`、`inspection.json`、`change_log.md`。
- 禁止提交预制答案或预生成正式案例结果；先保存诚实的部分结果，再增量改进。

## 3. 硬规则

| 编号 | 规则 |
|---|---|
| R1 六要素齐全 | `elements` 必须含 `steps/setup/parameters/dataset/baseline/reproducibility` 六类，逐类非空；缺一类报 `ELEMENT_MISSING`。 |
| R2 步骤可执行 | 每步写清输入、操作、输出、判断条件，禁止把多步压成一句。 |
| R3 设置不串台 | 训练/验证/测试分开描述，写清硬件、软件版本、重复次数。 |
| R4 参数五字段 | 每个参数含 `{name, value, unit, target, source}`；缺字段报 `PARAM_FIELD_MISSING`，空表报 `PARAM_TABLE_EMPTY`。 |
| R5 来源受控 | `source.type` 只能是 `config`/`log`/`material`/`author_confirm`；`material` 用于「数值来自原始材料正文」，`locator.file` 用材料段稳定 ID（如 `section_id`），不得自建页码或编造文件名；`locator` 须含 `file` 且含 `field` 或 `line`。否则报 `PARAM_UNSOURCED`，标 `unsourced` 并进 `uncertainty`。 |
| R6 不补数值 | 禁止为段落顺畅补数值。参数值与正文数值都须能在原始材料中找到，否则分别报 `VALUE_NOT_IN_MATERIAL` / `NARRATIVE_UNSOURCED_NUMBER`。 |
| R7 不新增材料外事实 | 参数表数值集合 ⊆ 材料数值集合，且正文数值集合 ⊆ 材料数值集合；抽取数值时剔除引用编号 `[12]` 与图表编号 `图3`/`Fig. 2`/`Table 1`。**不要求正文集合==参数表集合**：完整正文必然写入队列规模、划分比例、重复次数、基线/方法指标等非参数数值，集合相等会把它们误判为不一致。越出材料即报错。 |
| R8 数据集明确 | 名称/版本/规模/划分比例/随机方式/子集用途齐全；版本含混（最新、近期、待定等）报 `DATASET_VERSION_AMBIGUOUS`。 |
| R9 对照可比 | 基线对象及版本、同预算条件、评价指标、统计方式齐全，`observed` 含至少两个可比数值；「与基线比较」不得只是断言，否则报 `BASELINE_ASSERTION_ONLY`。 |
| R10 复现齐全 | 代码版本/环境/随机种子/命令/数据获取方式齐全，缺项报 `REPRO_INCOMPLETE`；种子须具体。 |
| R11 限制具体 | 限制须指向具体失效场景与适用范围；套话式限制报 `LIMITATION_VAGUE` warning。 |
| R12 状态诚实 | `status` 取 `success`/`partial`/`cannot_determine`/`refused`；非 success 必写 `status_reason` 与人工接管位。 |
| R13 不编造 | 材料未报告写 `null`；冲突两说并存并标 `CONFIG_CONFLICT`；找不到来源标 `unsourced` 保留条目，不删不编。 |
| R14 可复用 | 字段定义、判据、异常矩阵、示例与自检清单均随 Skill 交付，别人可在新案例上独立跑。 |

## 4. 工作流

### Step 0 — 摸底与运行准备

0. **脚本定位**：本 Skill 安装目录固定为 `/skills/weekly-skill`（题面 runtime contract）。运行脚本前先 `cd /skills/weekly-skill`，或用绝对路径 `python /skills/weekly-skill/scripts/inspect_case.py ...`；不要在 `/app/work` 下用相对路径 `scripts/...` 空跑。若 `python3`/`python` 都不可用，跳过脚本，退回人工按 `rules/self_check.yaml` 的 16 项逐一核对，并把未跑脚本的原因写入 `status_reason`。
1. 读 `task.md`，确认要求写全的要素、受众、文体与格式约束。
2. 运行 `python scripts/inspect_case.py --case /input/case.json --out /app/work`，得到 `inspection.json` 与 `manifest.md`。
3. 核对材料段定位：优先用材料真实稳定 ID（`section_id` 等）；临时键 `synthetic_id=true` 须在 `uncertainty` 标注，禁止自建页码。
4. 看 `element_coverage`：命中为 0 的要素重点追问；范围一旦确定先冻结。

### Step 1 — 逐要素成稿

1. 按 `rules/element_schema.yaml` 写六类要素与限制条件。
2. 参数逐条填五字段，来源按 `rules/source_vocab.yaml` 选 `config`/`log`/`material`/`author_confirm` 并补定位；材料正文来源用 `material` + 材料段稳定 ID，材料没给的写 `null`。
3. 正文 `manuscript.narrative` 中出现的每个数值都必须能在原始材料中找到；引用编号与图表编号保留在正文但会被脚本剔除，不得借此夹带无来源数值。

### Step 2 — 内核校验

**逐参数校对指定来源**

配置、日志和正文有同一个数值时，优先核对参数声明指向的原始字段。配置与实际运行有冲突时分别记录预设和执行值，说明用于哪次运行，并明确待确认项。干预类研究可用 TIDieR 复查实施者、材料、频率和变更。 [TIDieR](https://www.bmj.com/content/348/bmj.g1687.long)


1. 运行 `python scripts/check_repro.py --result /app/work/result.json --case /input/case.json --out /app/work/check.json`。
2. 逐条看 `errors`（含 `code`/`field`/`human_handoff`）：`ELEMENT_MISSING`、`PARAM_UNSOURCED`、`NARRATIVE_UNSOURCED_NUMBER`、`VALUE_NOT_IN_MATERIAL`、`DATASET_VERSION_AMBIGUOUS`、`REPRO_INCOMPLETE` 必须修复或显式标注人工接管，不得删条目绕过。
3. `warnings` 中的 `LIMITATION_VAGUE`、`CONFIG_CONFLICT` 须改写或请作者确认；`FIELD_UNREPORTED` 表示字段确实缺失且已在 `uncertainty` 标注——维持 `null`，向作者确认后补齐，不得编造。
4. 自检 `python scripts/check_repro.py --selftest` 应输出 `6/6 篡改被抓` 且缺口降级回归通过，证明内核未退化。

### Step 3 — 交付校验与对照

1. 运行 `python scripts/verify_result.py --result /app/output/result.json --case /input/case.json --out /app/output/verification.json`；目标 `error=0`。若只有 `FIELD_UNREPORTED`/`LIMITATION_*` 等 warning，按 `suggested_status` 把 status 设为 `partial`/`cannot_determine` 并在 `status_reason` 说明，不得为消除 warning 编数据。
2. 若环境确实提供了基础 Agent 的同案例结果，才运行 `python scripts/compare.py --baseline <基础Agent结果/路径> --skill /app/output/result.json --case /input/case.json --out /app/output/comparison.md`（数字必须真跑）；**若平台未提供 baseline 文件则不运行此步**，正式用例的对比由平台白板完成，本 Skill 不伪造白板。
3. 按 `rules/self_check.yaml` 逐项自查，改动写入 `change_log.md`。

### Step 4 — 状态与边界

1. 按 `rules/source_vocab.yaml` 的 `exception_matrix` 给状态与人工接管位。
2. 部分结果必须写明未完成项与限制；不得把合成示例数字写进正式输出。

## 5. 输出字段（核心）

```json
{
  "case_id": "...",
  "input_id": "...",
  "status": "success | partial | cannot_determine | refused",
  "status_reason": "...",
  "task_scope": {"requested": "...", "covered_sections": [], "skipped_sections": []},
  "manuscript": {
    "title": "...",
    "narrative": "可读通的完整正文；每个数值都须能在原始材料中找到，可在参数表/数据集/基线/复现字段之外再写队列规模、划分比例、重复次数等非参数数值（引用编号与图表编号会被剔除）"
  },
  "elements": {
    "steps": [{"step": 1, "input": "...", "operation": "...", "output": "...", "decision": "..."}],
    "setup": {"hardware": "...", "software": "...", "train": "...", "validation": "...", "test": "...", "repeats": 5},
    "parameters": [
      {
        "name": "learning_rate", "value": 0.01, "unit": "dimensionless", "target": "optimizer",
        "source": {"type": "config", "locator": {"file": "config.yaml", "field": "learning_rate"}}
      },
      {
        "name": "seed", "value": 42, "unit": "integer", "target": "random_state",
        "source": {"type": "material", "locator": {"file": "m2", "field": "seed=42"}}
      }
    ],
    "dataset": {
      "name": "...", "version": "2024-01", "size": 12000, "split_ratio": "7:1:2",
      "random_method": "stratified random split, seed=42",
      "subsets": {"train": "...", "validation": "...", "test": "..."}
    },
    "baseline": {
      "target": "...", "version": "v1.2", "same_budget": "...",
      "metrics": ["accuracy"], "statistical_method": "paired t-test",
      "observed": "基线值 ... vs 所提方法 ...，差值 ...，p=..."
    },
    "reproducibility": {
      "code_version": "...", "environment": "...", "random_seed": "42",
      "command": "...", "data_access": "..."
    }
  },
  "limitations": [{"scenario": "具体失效场景", "scope": "适用范围", "action": "处置建议"}],
  "uncertainty": [{"item": "...", "reason": "...", "value": null, "human_handoff": "..."}],
  "changes": []
}
```

## 6. 异常处理

| 情况 | 状态 | 人工接管位 |
|---|---|---|
| 原始材料缺失 | `cannot_determine` | 补齐材料；不得据领域标签补数据，见 `uncertainty[].human_handoff` |
| 配置冲突（config 与 log 同键不同值） | `partial` | 以配置文件为准并请作者书面确认，不得自行择一 |
| 参数无来源 | `partial` | 向作者追问出处并补定位；未确认前标 `unsourced`（材料正文来源用 `material` + 材料段稳定 ID） |
| 正文或参数表出现材料外数值 | `partial` | 删除无出处数值或补可靠来源，互不编造 |
| 某字段材料未报告但已在 `uncertainty` 标注 | `partial` | 维持 `null`（脚本标 `FIELD_UNREPORTED`），向作者确认后补齐 |
| 数据集版本不明 | `cannot_determine` | 向数据负责人确认确切版本或快照日期 |
| 复现清单缺项 / 对照只是断言 | `partial` | 补齐字段或补可比数值，不得写「优于基线」了事 |
| 限制为套话 | `success` 但带 warning | 改写为具体失效场景与适用范围 |

## 7. 预算与红线

- 资源：≤50 个 UTF-8 文本文件、单文件≤500KB、总≤2MB、禁符号链接。
- 运行：64 模型请求 / 900 秒 / 每次响应 16384 tokens。
- 不提交预制答案、白板或预生成正式结果；不虚构 benchmark 分数或日志。
- `examples/` 全部为合成示例并标 `EXAMPLE-ONLY`，其中数字严禁搬进提交材料。
- 四个脚本仅用 Python 标准库，不联网、不调 API。
