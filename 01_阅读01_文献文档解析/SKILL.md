---
name: layout-ordered-pdf-parser
description: 把真实科研 PDF 解析成按原版面阅读顺序排列、逐块可回到页码与区块定位的结构化结果，重点修正双栏/多栏串栏、跨页续接与页眉页脚混入，并还原章节层级、表格行列、公式符号与图表题注。触发词：解析这篇PDF、提取论文正文、双栏阅读顺序修正、表格结构还原、公式与特殊字符提取、扫描件OCR。输入 /input/case.json 与 task.md 及实际 PDF（无预抽取答案层）；产出 /app/output/result.json（16 字段契约）+ parsed.md + verification.json。不触发：逐段翻译、结构化笔记、引用格式整理、只给结论的纯问答。
version: 2.0.0
---

# 版面顺序感知的 PDF 解析

## 1. 用途与触发

把一份真实科研 PDF 解析成**可继续处理的结构化结果**（正文、章节、表格、公式、图表题注、参考文献、脚注、页眉页脚），而不是一段"看起来像全文"的拼接文本。内核是**坐标几何驱动的阅读顺序判定**：双栏先左后右、跨栏元素按 y 作锚点插入、跨页续接显式标注、页眉页脚单独分离。其余结构（章节/表格/公式/题注）作为标配覆盖。

**触发**：用户要求解析 PDF、提取正文、修正双栏阅读顺序、还原表格/公式结构、处理扫描件。

**不触发**：逐段翻译或双语对照、按章节做结构化笔记、只做引用格式/编号/去重、只要一个结论的纯问答。

**边界**：图表与公式按结构元素记录位置与可读文本，**不推断其科学含义**；读不出的部分标 `unreadable`，**不靠猜补齐**；不把页眉页脚当正文；不伪造页码或坐标。

## 2. 运行契约

- 输入：`/input/case.json` + `/input/task.md` + 实际 PDF（无预抽取答案层）。
- 工作目录 `/app/work`；最终产物写 `/app/output`。
- 必交 `/app/output/result.json`，含 `case_id` 与输入 `output_contract` 声明的**全部字段**；建议另交 `parsed.md`、`verification.json`。
- 状态取值：`ok` / `partial` / `failed`（只有主产物 + 证据 + 自检都满足才 `ok`）。
- 预算：64 次模型请求 / 900 秒 / 单次响应 16384 tokens（含推理）。**第一条动作先写 partial `result.json`**，此后每完成一步就重写。
- 脚本退出码**恒为 0**：任何异常写入 `result.json.errors`，绝不让 Harness 因非零退出拿不到结果。
- 禁止提交预制答案、预生成结果或白板；正式增益由平台对照，不自行编造 benchmark。

## 3. 输入发现

1. 读 `/input/case.json` 与 `/input/task.md`，先明确本案例要求的输出项与证据范围；题面未要求的内容不扩写。
2. 定位 `case_id`（任意层级递归找 `case_id`/`caseId`/`id`）与 `output_contract`（也接受 `output_schema`/`contract`），**整对象原样回填**到 `result.output_contract`。
3. 定位实际 PDF 路径：递归扫 `case.json` 中的 `.pdf/.txt/.md/.xml` 等路径，并扫 `/input` 目录。**以实际文件内容为准，不根据文件名/领域标签假设内容。**

## 4. 输出契约（result.json）

`result.json` 必须始终存在且 **16 个顶层字段齐全**（缺值给 `null`/`[]`/`{}`，不省略、不改名）：

| 字段 | 内容 |
|---|---|
| `case_id` | 与输入一致 |
| `status` | `ok`/`partial`/`failed` |
| `summary` | 2–4 句：做了什么、覆盖范围、主要结论、限制 |
| `artifacts` | 每个主产物一条 `{path, kind, description}`，路径真实存在 |
| `primary_result` | 主结果：`{document, blocks, layout}`（见第 5–7 节） |
| `evidence` | 关键结构（标题/摘要/章节/表格/公式/题注）的逐字证据 |
| `sources` | 输入来源：文件、页数、可读性、文字层 |
| `coverage` | 结构项覆盖：`required/done/rate/missing/detected` |
| `verification` | 机械校验：检查项 + 通过/失败数 |
| `uncertainty` | 已交付但不确信的点 |
| `pending_human` | 必须人工接管的项，每条带可执行下一步 |
| `errors` | 运行错误、异常记录 |
| `degradations` | 降级路径与损失 |
| `changes` | 相对输入/上一版的改动 |
| `runtime` | `{elapsed_seconds, script_versions}` 真实值 |
| `output_contract` | 输入里的 `output_contract` **原样回填**（不改名、不合并、不漏键；映射不上的置 `null` 并记 `degradations`） |

字段细则见 `FIELD_DICT.md`。骨架与组装由 `scripts/finalize.py` 完成。

## 5. 核心流程（平台工具优先）

按顺序执行；每一步先落盘、后优化。

1. **读输入**（第 3 节），定位 `case_id`/`output_contract`/PDF 路径。
2. **立即写 partial**：`python3 /skills/weekly-skill/scripts/finalize.py --ordered /app/work/ordered.json --case /input/case.json --out /app/output`（先放一份最小 `ordered.json` 也行；finalize 无条件写入一份合法 partial）。
3. **抽取带坐标的文本块**——**优先用平台工具，不自己写 PDF 解析**：
   - 首选 `pdf-text-tool`：提取文字；若工具支持坐标/块参数（bbox/layout/blocks），显式开启。把返回的块规范化为 `blocks.json`：每块 `{page, bbox:[x0,y0,x1,y1], text, type}`。
   - 无文字层或某页文字极少 → `pdf-render-tool` 渲染页面图像 + `ocr-tool` 识别，块的 `note` 标 `extraction=ocr`。
   - 乱码字体 → `font-discovery` 查字体信息，块标 `unreadable`。
   - 若某工具不可用，逐级降级并在 `degradations` 记录"用了哪个后备、损失了什么"；**不伪造坐标**。
4. **重排**：`python3 /skills/weekly-skill/scripts/reorder.py --blocks /app/work/blocks.json --out /app/work/ordered.json`（内核，见第 6 节）。
5. **结构化**（第 7 节）：据 `ordered.json` 逐块填 `type`/`section`/`level`/`structure`，表格核对行列与合并单元格，公式保留符号/上下标/希腊字母与编号。
6. **组装交付**：重跑 `finalize.py` 生成 `result.json` + `parsed.md` + `verification.json`。
7. **核对**：看 `verification.json`，有 `failed` 项回对应字段修正后重跑；`warnings`/`uncertainty` 逐条在 `change_log` 交代。有未解决项不得标 `ok`。

## 6. 阅读顺序重排（内核）

由 `reorder.py` 执行，坐标约定 `bbox=[x0,y0,x1,y1]`，原点左上、y 向下：

1. 逐页判定栏数：正文块 x 中心是否形成左右两簇，且栏间空隙 / 页宽 > 阈值（默认 0.18）、每侧块数 ≥ 最小数。
2. 双栏页：全宽块（宽/页宽 > 0.62）或 `title`/`abstract` 作**跨栏锚点**；其余按 x 分左/右。
3. 排序：跨栏锚点按 y 排序，相邻锚点之间**先左栏（按 y）后右栏（按 y）**；无锚点则整页先左后右。单栏页按 y 再 x。
4. 页末块不以句末标点结尾且次页首块非标题/题注 → 标跨页续接。
5. 页眉页脚/页码/边注：类型为 `header_footer` 或同一短文本在 ≥3 页页顶/页底重复出现 → 分离到 `non_body`，**不并入正文**。

阈值见 `rules/layout_rules.yaml`，可调；调整必须写 `change_log`。人工覆盖算法判断须在 `note` 留痕。验证入口：`python3 reorder.py --self-test`。

## 7. 结构提取

按 `ordered.json` 顺序逐块填 `primary_result.document`：

- `type` ∈ `title`/`author`/`abstract`/`heading`/`paragraph`/`caption`/`table`/`formula`/`reference`/`footnote`/`header_footer`。
- 标题/作者/单位/摘要：首面按字号与位置定位，回看确认。
- 章节：`heading` 块填 `number` 与 `level`，层级与原文编号一致。
- 表格：填 `rows`/`cells`/`merged_cells`；自动识别的表格是**候选**，须回看原件核对表头、空单元格、跨行列，读不清写 `unclear`。
- 公式：保留符号、上下标、希腊字母，按编号给 `formula_id`；只记录结构，不解其义。
- 图/表题注：`caption` 块分别归入 `figures`/`tables`。
- 参考文献、脚注：逐条归入 `references`/`footnotes`。

## 8. 证据与定位

一条可核验证据 = `quote`（原文连续逐字片段，建议 8–160 字符）+ `locator`（`page=页码&block=区块ID`）。

- `quote` 不改标点、不补省略、不翻译、不拼接；匹配采用空白折叠 + 大小写不敏感子串。
- 每个 `block` 带 `evidence.locator` 与 `evidence.anchor_text`（本块 text 的连续片段）。
- 匹配失败即"不可核验"，写入 `uncertainty`/`pending_human`，**不把不可核验内容写成事实**。
- 材料未报告 → `null` + "未报告"；冲突 → 两说并存标 `conflict`；无法判断 → 标 `cannot_determine`。

## 9. 质量规则映射表（rubric）

| 评分要素 | 字段/位置 | 检查 |
|---|---|---|
| 完成度 15 | `primary_result.document` + `parsed.md` | 不是整篇文本，正文/章节/表格/公式/图表位置入数组 |
| 正确性 15 | 每块 `text` 逐字 + `reading_order` + 表格 `rows/cells` + 公式 `structure` | 顺序与坐标重排一致；相邻段不拼接；符号不失真 |
| 完整性 5 | `document` 各结构项 + `coverage` | 标题/作者单位/摘要/章节/图表题注/公式编号/参考文献/页眉页脚脚注逐项 |
| 可核验 5 | 每块 `evidence` | 页码+区块+逐字短引可回原文 |
| 可靠 10 | 第 10 节分支表 + `degradations` | 降级阶梯 + `pending_human` |
| 创新 15 | `reorder.py` 坐标几何重排 + `--self-test` | 基础 Agent 难稳定做到的串栏/跨栏/跨页修正 |

## 10. 异常与降级分支表

| 场景 | 处置 | status |
|---|---|---|
| 无输入 / case.json 损坏 | 仍产出合法 `result.json`，`case_id=unknown`，错误入 `errors` | `failed`/`partial` |
| 无文字层 / 扫描件 | 用 `pdf-render-tool`+`ocr-tool`；仍不可读则记页数与可见元素，请求人工 | `partial`/`cannot_determine` |
| 加密 PDF / 权限受限 | 说明缺口与接管位置，拒答不编造 | `failed` |
| 图片型表格/公式 | 记位置与编号，`unreadable:true`，不推断内容 | `partial` |
| 乱码字体 | 原样保留并标 `unreadable`，`font-discovery` 查字体 | `partial` |
| 坐标缺失 | 相关块不参与重排，`degradations` 记录损失 | `partial` |
| 双栏判定不确定 | `column_mode=unknown`，按单栏输出并标 warning，请求人工 | `partial` |
| 预算将尽 | 约 780 秒或 56 次请求即无条件 finalize，已写内容不删 | `partial` |

## 11. 预算与断点

- 解析只做一次，缓存 `/app/work/blocks.json` 与 `ordered.json`，不在循环里重复解析同一 PDF。
- 失败重试不超过 2 次并保留失败原因。
- 不伪造 benchmark 分数、坐标或软件状态；时间戳/随机数只进 `runtime`，不进主产物，保证重复运行幂等。

## 12. 自检清单

提交/交付前逐项确认（脚本化项已由 `finalize.py` 的 `verification` 覆盖）：

- [ ] `result.json` 可 `json.load`，16 字段齐全；`case_id` 与输入一致。
- [ ] `output_contract` 与输入逐键一致（不改名/不漏键）。
- [ ] `artifacts` 每个路径真实存在。
- [ ] `reading_order` 从 1 严格递增；每块 `page` 在真实页范围内；`bbox` 合法。
- [ ] 每块 `evidence.anchor_text` 是本块 text 连续片段。
- [ ] 页眉页脚/页码归入 `non_body`，未混入正文。
- [ ] `unreadable` 块有 `note` 原因；未凭空补字符/数值。
- [ ] `status` 与 `coverage`/`verification` 自洽（有未解决项不能 `ok`）。
- [ ] `errors`/`degradations` 记录了所有降级。
- [ ] `README.md` 含依赖/坐标约定/栏位阈值/块类型/未读标注/限制；`GITHUB_URL.txt` 有效。

## 13. 最小调用示例（示例，非正式案例结果）

```bash
# 1) 平台工具抽块 → 规范化为 blocks.json（每块 {page,bbox,text,type}）
python3 /skills/weekly-skill/scripts/reorder.py --blocks /app/work/blocks.json --out /app/work/ordered.json
python3 /skills/weekly-skill/scripts/finalize.py --ordered /app/work/ordered.json --case /input/case.json --out /app/output
# 2) 自证内核
python3 /skills/weekly-skill/scripts/reorder.py --self-test
```

示意输出见 `examples/sample_result.json`（合成示例，严禁作为正式案例结果提交）。

## 14. 文件清单与维护

| 文件 | 被谁调用 | 说明 |
|---|---|---|
| `SKILL.md` | 平台加载 | 唯一入口 |
| `FIELD_DICT.md` | 人读 | 字段字典 |
| `README.md` | 人读 | 使用说明/依赖/限制 |
| `rules/layout_rules.yaml` | `reorder.py` 参考 | 栏位判定阈值 |
| `rules/self_check.yaml` | 人读 | 自检清单 |
| `scripts/reorder.py` | 核心流程第 4 步 | 坐标几何重排（内核） |
| `scripts/finalize.py` | 核心流程第 2/6 步 | 组装 result.json + parsed.md + verification.json |
| `environment/resources.yaml` | 资源入口 | 声明脚本与运行时工具 |
| `examples/` | 示例 | 合成示例，严禁提交为正式结果 |
| `GITHUB_URL.txt` | 提交时 | 第一行公开链接 |
| `CHANGELOG.md` | 维护 | 改动记录 |

已知限制：栏位阈值是启发式，三栏/不规则分栏可能误判，需人工覆盖留痕；脚本判定结构与顺序，不判定逐字语义正确性；无内置 OCR，扫描件依赖平台 `ocr-tool`。
