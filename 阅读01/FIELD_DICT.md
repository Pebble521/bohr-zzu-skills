# 字段字典 — 版面顺序感知的 PDF 解析

> 定义 `result.json` 每字段的必填性、类型、允许值与判定口径。`verify_result.py` 按此校验。
> 若官方 `output_contract` 另有字段名，交付时做映射，**不得删除官方字段**。

## 顶层字段

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `case_id` | string | 是 | 与输入一致，不自造 |
| `input_id` | string | 是 | 输入材料标识 |
| `status` | enum | 是 | `success`/`partial`/`cannot_determine`/`refused` |
| `status_reason` | string | 非 success 必填 | 原因 + 人工接管位置 |
| `source` | object | 是 | 见下 |
| `layout` | object | 是 | 栏位判定 |
| `blocks` | array | 是 | 逐块解析结果，见下 |
| `non_body` | array | 是 | 页眉页脚/边注，可为空 |
| `uncertainty` | array | 是 | 不确定项 |
| `changes` | array | 是 | 改动记录，无改动写空数组 |

## source

| 字段 | 类型 | 必填 | 判定 |
|---|---|---|---|
| `filename` | string | 否 | 真实文件名 |
| `page_count` | int | 是 | 必须等于真实 PDF 页数 |
| `text_layer` | enum | 是 | `yes`/`no`/`partial`；no 时 status 不能是 success |

## layout

| 字段 | 类型 | 说明 |
|---|---|---|
| `column_mode` | enum | `single`/`double`/`mixed`/`unknown` |
| `detected_per_page` | array | `[{page, columns}]`，columns ∈ 1/2/unknown |

## blocks[]

| 字段 | 类型 | 必填 | 判定口径 |
|---|---|---|---|
| `block_id` | string | 是 | 全局唯一，如 `b1` |
| `reading_order` | int | 是 | 从 1 起严格递增不跳号；顺序须与 `ordered.json` 一致（除非有 `manual_order_override` 留痕） |
| `page` | int | 是 | 真实页码，1 ≤ page ≤ page_count |
| `bbox` | array[4] | 是 | `[x0,y0,x1,y1]`，数值型，x1>x0、y1>y0 |
| `type` | enum | 是 | `title`/`author`/`abstract`/`heading`/`paragraph`/`caption`/`table`/`formula`/`reference`/`footnote`/`header_footer` |
| `text` | string | 条件必填 | `unreadable=false` 时不得为空；须逐字，不改写 |
| `section` | string | 否 | 所属章节编号 |
| `level` | int | 否 | 标题层级 |
| `column` | enum | 是 | `left`/`right`/`full`/`na`；双栏页的块必须标 left/right/full |
| `structure` | object | 否 | 表格 `rows`/`cells`/`merged_cells`；公式 `formula_id`/`symbols` |
| `unreadable` | bool | 是 | 读不出时为 true，并给 `note` 原因 |
| `note` | string | 否 | 跨页续接、人工覆盖、结构不确定说明 |
| `evidence` | object | 是 | `{locator, anchor_text}`；locator 形如 `page=1&block=b1`；anchor_text 必须是本块 text 的连续片段 |

## non_body[]

| 字段 | 类型 | 说明 |
|---|---|---|
| `page` | int | 所在页 |
| `type` | enum | `header_footer`/`margin_note`/`page_number` |
| `text` | string | 原文 |
| `reason` | string | 为何判为非正文，如"在 ≥3 页的页顶重复出现" |

## uncertainty[] / changes[]

字段通与前两题一致：`item`/`reason`/`action`；`field`/`from`/`to`/`reason`。

## 状态判定

| status | 何时使用 |
|---|---|
| `success` | 所有块可读、顺序与 ordered 一致、定位可回、无 error |
| `partial` | 有 `unreadable` 块、栏位 unknown、或结构不确定 |
| `cannot_determine` | 无文字层、扫描件不可读 |
| `refused` | 加密或权限受限 |

## 严禁事项

1. 不把页眉页脚写进 `blocks[*].text`。
2. 不自建页码或估算 bbox。
3. 不把跨栏标题排到左栏或右栏末尾（应按 y 作锚点插入）。
4. 不为顺畅补出乱码/缺字。
5. 不提交预制解析结果；合成示例不得当正式答案。
