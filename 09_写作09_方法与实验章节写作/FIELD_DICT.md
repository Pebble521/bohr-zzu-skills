# 字段字典｜写作09 方法与实验章节写作

> 所有字段均为内部工作字段；若官方 `output_contract` 使用不同名称，按官方字段优先映射，内部字段用于脚本校验。

## 顶层

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `case_id` | string | 是 | 原样取自 case.json；不匹配报 `CASE_ID_MISMATCH` |
| `input_id` | string | 建议 | 材料标识 |
| `status` | enum | 是 | `success`/`partial`/`cannot_determine`/`refused` |
| `status_reason` | string | 条件必填 | 非 success 必填，说明原因与人工接管位置 |
| `task_scope` | object | 建议 | `requested`/`covered_sections[]`/`skipped_sections[]` |
| `manuscript` | object | 是 | `title`/`narrative`；narrative 参与数值可回溯判定 |
| `elements` | object | 是 | 六类要素，见下 |
| `limitations` | array | 是 | 至少一条具体失效场景 |
| `uncertainty` | array | 是 | 未报告/冲突/无来源/版本不明项及人工接管位 |
| `changes` | array | 建议 | 迭代改动记录 |

## manuscript

| 字段 | 类型 | 说明 |
|---|---|---|
| `title` | string | 章节标题 |
| `narrative` | string | 正文叙述。出现的每个数值须能在原始材料中找到（`NARRATIVE_EMPTY`/`NARRATIVE_UNSOURCED_NUMBER`），可含队列规模、划分比例、重复次数、基线/方法指标等非参数数值。引用编号与图表编号会先被剔除。 |

## elements — 六要素

### steps

| 字段 | 类型 | 说明 |
|---|---|---|
| `step` | int | 序号 |
| `input` | string | 本步输入 |
| `operation` | string | 具体操作 |
| `output` | string | 本步输出 |
| `decision` | string | 判断条件/终止条件 |

### setup

| 字段 | 类型 | 说明 |
|---|---|---|
| `hardware` | string/null | 硬件配置 |
| `software` | string/null | 软件及版本 |
| `train` / `validation` / `test` | string/null | 三个流程分开描述，禁止条件串台 |
| `repeats` | int/null | 重复次数 |

### parameters[*]（内核重点）

| 字段 | 类型 | 说明 |
|---|---|---|
| `name` | string | 参数名 |
| `value` | number/string | 取值；纯数值，单位放 `unit`，不写进 value |
| `unit` | string | 单位 |
| `target` | string | 作用对象（优化器/数据加载器/随机状态等） |
| `source.type` | enum | 仅 `config`/`log`/`material`/`author_confirm`，越界即 `PARAM_UNSOURCED`；`material` 的 `locator.file` 用材料段稳定 ID |
| `source.locator.file` | string | 配置文件/日志/确认记录文件名 |
| `source.locator.field` | string | 字段路径；与 `line` 至少有一个 |
| `source.locator.line` | int | 行号；与 `field` 至少有一个 |

### dataset

| 字段 | 类型 | 说明 |
|---|---|---|
| `name` | string | 数据集名称 |
| `version` | string | 具体版本/快照；含 `最新`/`近期`/`待定`/`latest` 等即 `DATASET_VERSION_AMBIGUOUS` |
| `size` | int | 规模 |
| `split_ratio` | string | 划分比例，如 `7:1:2` |
| `random_method` | string | 随机方式与种子 |
| `subsets.train` / `subsets.validation` / `subsets.test` | string | 各子集用途，不得为空 |

### baseline

| 字段 | 类型 | 说明 |
|---|---|---|
| `target` | string | 基线对象 |
| `version` | string | 基线版本 |
| `same_budget` | string | 同预算条件说明 |
| `metrics` | array[string] | 评价指标 |
| `statistical_method` | string | 统计方式 |
| `observed` | string | 可比结果；须含至少两个数值，否则 `BASELINE_ASSERTION_ONLY` |

### reproducibility

| 字段 | 类型 | 说明 |
|---|---|---|
| `code_version` | string | 代码版本/commit |
| `environment` | string | 运行环境与依赖版本 |
| `random_seed` | string/int | 具体随机种子 |
| `command` | string | 复现命令 |
| `data_access` | string | 数据获取方式 |

## limitations[*]

| 字段 | 类型 | 说明 |
|---|---|---|
| `scenario` | string | 具体失效场景（必填，套话报 `LIMITATION_VAGUE`） |
| `scope` | string | 适用范围 |
| `action` | string | 处置建议 |

## uncertainty[*]

| 字段 | 类型 | 说明 |
|---|---|---|
| `item` | string | 缺口项 |
| `reason` | string | 原因 |
| `value` | null | 材料未给一律 null |
| `human_handoff` | string | 人工接管位置 |

## 数值抽取口径

- 先剔除引用编号 `[12]`、`[12,15-17]`、`［12］`，图表编号 `图3`、`Fig. 2`、`Table 1`，括号年份引用 `(2020)`。
- 再匹配 `\d+(?:\.\d+)?%?`，去掉内部空白后形成数值集合。
- **参数表可回溯**：参数表每个数值必须能在原始材料中找到（`VALUE_NOT_IN_MATERIAL`）。
- **正文可回溯**：正文每个数值必须能在原始材料中找到（`NARRATIVE_UNSOURCED_NUMBER`）。
- 不再要求「正文数值集合 == 参数表数值集合」：完整正文必然写入队列规模、划分比例、
  重复次数、基线/方法指标等非参数数值，集合相等会把这些数值误判为不一致。
- 材料可含未被正文或参数表使用的额外数值（如别的参数、统计量），不要求材料集合等于正文集合。
- steps/setup/dataset/baseline/reproducibility 的子字段确实缺失时，若已在 `uncertainty`
  显式标注，脚本降级为 `FIELD_UNREPORTED` warning（`suggested_status=partial`），不再报错逼编造。

## 判定口径速查

| 判定 | 口径 |
|---|---|
| 齐全 | 六类要素逐类存在且非空；每条步骤含输入/操作/输出/判断条件；setup 六字段齐全 |
| 溯源 | 五字段齐全 + 来源类型受控（config/log/material/author_confirm）+ 文件与字段/行定位齐全 |
| 可回溯 | 参数表值 ⊆ 材料数值，且正文数值 ⊆ 材料数值；二者任一越界即报错 |
| 明确 | 数据集版本具体，不含含混词 |
| 可比 | 基线六字段齐全 + observed 至少两个数值 |
| 可复现 | 复现五项齐全 + 种子具体 |
| 具体 | 限制指向失效场景，不含套话 |
| 缺口诚实 | 字段缺失且已列 uncertainty → `FIELD_UNREPORTED` warning；未标注 → 对应 error |
| 状态 | 有 error 通常 partial，`MATERIAL_MISSING`/`DATASET_VERSION_AMBIGUOUS` 为 cannot_determine，有 `FIELD_UNREPORTED`/`CONFIG_CONFLICT` 为 partial |
