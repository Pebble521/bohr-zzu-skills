# 字段字典 — 版面顺序感知的 PDF 解析

> 定义 `result.json` 各字段的必填性、类型、允许值与判定口径。`scripts/finalize.py` 据此组装并校验。
> 若官方 `output_contract` 另有字段名，以官方为准做映射，**不得删除或改名官方字段**（见 `output_contract` 回填规则）。

## 顶层字段（16 个，必须齐全）

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `case_id` | string | 是 | 与输入一致；取不到才用 `unknown` 并说明来源 |
| `status` | enum | 是 | `ok` / `partial` / `failed` |
| `summary` | string | 是 | 2–4 句：做了什么、覆盖范围、主要结论、限制 |
| `artifacts` | array | 是 | 每个主产物 `{path, kind, description?}`，路径真实存在 |
| `primary_result` | object | 是 | 主结果，见下 |
| `evidence` | array | 是 | 关键结构的逐字证据，见下 |
| `sources` | array | 是 | 输入来源清单 |
| `coverage` | object | 是 | `{required, done, rate, missing, detected}` |
| `verification` | object | 是 | `{checks, fail_count, warn_count, errors, warnings}` |
| `uncertainty` | array | 是 | 已交付但不确信的点 `{item, reason, action}` |
| `pending_human` | array | 是 | 必须人工接管项 `{item, reason, action}` |
| `errors` | array | 是 | 运行错误/异常记录 |
| `degradations` | array | 是 | 降级路径 `{item, detail, consequence}` |
| `changes` | array | 是 | 改动记录 `{field, from, to, reason}` |
| `runtime` | object | 是 | `{elapsed_seconds, script_versions}` 真实值 |
| `output_contract` | object | 是 | 输入 `output_contract` 原样回填 |

**`output_contract` 回填规则**：在 `case.json` 任意层级递归找 `output_contract`（也接受 `output_schema`/`contract`），**整对象原样**放入；键名、层级、未知键全保留；能映射到同名字段的尽量映射，映射不上的置 `null` 并记入 `degradations`；输入无契约时写 `{}`。

## primary_result

```json
{
  "document": {
    "title": "标题或 null",
    "authors": ["作者..."],
    "affiliations": ["单位..."],
    "abstract": "摘要或 null",
    "sections": [{"heading", "number", "level", "page", "block_id"}],
    "tables": [{"page", "block_id", "caption", "rows", "cells", "merged_cells", "extraction_status"}],
    "figures": [{"page", "block_id", "caption"}],
    "formulas": [{"page", "block_id", "literal", "formula_id"}],
    "references": [{"page", "block_id", "text"}],
    "footnotes": [{"page", "block_id", "text"}],
    "non_body": [{"page", "type", "text", "reason"}],
    "block_count": 13
  },
  "blocks": ["逐块解析结果，见下"],
  "layout": {"column_mode": "single|double|mixed|unknown", "detected_per_page": [{"page", "columns", "boundary_x", "width", "height", "blocks"}]}
}
```

## blocks[]

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `block_id` | string | 是 | 全局唯一，如 `p1b2` |
| `reading_order` | int | 是 | 从 1 起严格递增不跳号 |
| `page` | int | 是 | 真实页码，1 ≤ page ≤ page_count |
| `bbox` | array[4] | 是 | `[x0,y0,x1,y1]`，数值型，x1>x0、y1>y0 |
| `type` | enum | 是 | `title`/`author`/`abstract`/`heading`/`paragraph`/`caption`/`table`/`formula`/`reference`/`footnote`/`header_footer` |
| `text` | string | 条件必填 | `unreadable=false` 时不得为空；须逐字，不改写 |
| `section` | string | 否 | 所属章节编号 |
| `level` | int | 否 | 标题层级 |
| `column` | enum | 是 | `left`/`right`/`full`/`na`；双栏页的块必须标 left/right/full |
| `structure` | object | 否 | 表格 `rows`/`cells`/`merged_cells`；公式 `formula_id` |
| `unreadable` | bool | 是 | 读不出时为 true，并给 `note` 原因 |
| `note` | string | 否 | 跨页续接、人工覆盖、OCR 来源说明 |
| `evidence` | object | 是 | `{locator, anchor_text}`；locator 形如 `page=1&block=p1b2`；anchor_text 必须是本块 text 的连续片段 |

## evidence[]

| 字段 | 说明 |
|---|---|
| `id` | `E1`、`E2`… |
| `claim` | 结论简述 |
| `quote` | 原文连续逐字片段 |
| `locator` | `page=页码&block=区块ID` |
| `kind` | `direct`/`derived` |
| `verified` | bool：quote 是否能在原文逐字命中 |

## 状态判定

| status | 何时使用 |
|---|---|
| `ok` | 主产物齐备 + 关键证据可核验 + 自检通过 + 覆盖率达标 |
| `partial` | 有可用产物，但存在缺口、降级、未核验或待人工项 |
| `failed` | 无法产出主产物（无输入/解析全失败/预算耗尽且未落盘） |

有占位符、`unreadable` 块、未解决项时不允许 `ok`。

## 严禁事项

1. 不把页眉页脚写进正文块。
2. 不自建页码或估算 bbox。
3. 不把跨栏标题排到左栏或右栏末尾（应按 y 作锚点插入）。
4. 不为顺畅补出乱码/缺字。
5. 不提交预制解析结果；`examples/` 合成示例不得当正式答案。
