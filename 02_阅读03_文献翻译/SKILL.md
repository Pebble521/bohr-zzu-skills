---
name: evidence-locked-bilingual-translation
description: 把真实科研论文翻译成段落级原文-译文双语对照，术语全篇锁定、数字/单位/公式/引用与否定/限定保真、每段可指回原文并说明译法依据。适用于"翻译这篇论文/逐段翻译/双语对照/术语表统一/长文分段续译/译文核验"类请求。遇到纯问答、仅做摘要笔记、仅整理参考文献格式、仅修 PDF 版式或纯 OCR 的任务时不触发本技能。
version: 1.0.0
---

# 证据锁定式文献翻译

把真实文献译成**可复核的双语对照**。四个关注点全部落到脚本可核验的动作上：

- **术语稳**：术语表全篇锁定（10–40 条），脚本回扫同一术语是否出现第二个译名；
- **段落全**：段号与原文锚点一一对应，脚本判漏段、重段、错序、跨页错位；
- **关系准**：数字、单位、公式、引用、否定、限定词抽成保真项逐项核对，否定范围与限定强度不变；
- **可核验**：每段带原文定位、逐字 quote 与译法依据，译不准的明确标注，不静默含混。

## 1. 运行契约（事实，不是建议）

| 项 | 要求 |
|---|---|
| 输入 | `/input/case.json` + `/input/task.md`；材料可能内嵌正文，也可能是 `/input/` 下的 PDF/TXT/DOCX/HTML（PDF 无预抽取答案层） |
| 安装路径 | 本 Skill 被装在 `/skills/weekly-skill`；脚本在 `/skills/weekly-skill/scripts/`（命令用绝对路径，不依赖当前工作目录） |
| 工作区 | `/app/work`（中间产物）；产物写 `/app/output`，必含 `result.json` |
| 预算 | 64 次模型请求、900 秒、单次回复 ≤16384 词元；接近 780 秒立即 finalize |
| 依赖 | 仅 Python 标准库；不联网；不依赖当前工作目录 |
| 稳健 | 第一步就写 partial `result.json`；任何异常捕获并记入 `errors`/`degradations`；**退出码恒 0** |
| 包体 | UTF-8 文本 ≤50 个、单文件 ≤500KB、总量 ≤2MB、无符号链接 |

`result.json` 必须包含 `case_id` 与 `output_contract` 声明的**全部字段**（原样回填，不改名、不删未知键，缺值写 `null`/`[]`）。字段口径见 `FIELD_DICT.md`。

## 2. 主路径（七步；脚本不会代替你阅读理解）

> **先读材料再翻译**。脚本只做抽取与机械校验；译文与术语判定必须由你亲自读原文做出。
> **禁止只跑 `build` 就结束**。`build` 是"把已写的工作稿最终落盘"，不是"替我翻译"。

```bash
# 脚本用绝对路径，避免依赖当前工作目录（评测环境固定装在 /skills/weekly-skill）
python3 /skills/weekly-skill/scripts/main.py init       # Step 1 盘点：anchors.json/candidates.json/manifest.md + 先写 partial result.json
# 若 case.json 只引用 PDF（无内嵌正文）：用平台 PDF 文本工具/OCR 抽出正文存 /app/work/extracted.txt，再 ingest
python3 /skills/weekly-skill/scripts/main.py ingest --text /app/work/extracted.txt   # 把抽取正文登记为锚点（PDF-only 案例）
python3 /skills/weekly-skill/scripts/main.py show       # Step 2 切段确认：打印带 locator 的原文锚点，逐字复制引用
# Step 3 建术语表 → /app/work/glossary.json；Step 4 逐段翻译 → /app/work/draft.json（你读材料，脚本不代答）
python3 /skills/weekly-skill/scripts/main.py check      # Step 5 机械核验 draft.json
# Step 6 只改 errors 指向的段（不要整篇重译）
python3 /skills/weekly-skill/scripts/main.py build      # Step 7 无条件 finalize：result.json + translation.md + glossary.csv
python3 /skills/weekly-skill/scripts/main.py selfcheck  # 复检 result.json（不重做）
```

路径可用环境变量覆盖：`INPUT_DIR` / `WORK_DIR` / `OUTPUT_DIR`（评测时直接走默认）。

### Step 1 — 盘点（init）

`main.py init` 递归解析 `case.json`，产出：

- `/app/work/anchors.json`：每段一个锚点 `s1..sn`，含原文全文、`locator`（材料自带的 `paragraph_id`/`block_id`/`section_id`/页码，**不造页码**）、`source_id`、`synthetic` 标记；
- `/app/work/candidates.json`：候选术语 + 保真项候选 + 含否定/限定/统计/因果风险的 `review_queue`；
- `/app/work/manifest.md`：锚点清单 + 材料文件清单 + 契约字段；
- `/app/output/result.json`：partial 骨架（16 字段信封 + 契约键全回填），供任何后续失败时兜底。

**材料可能是 PDF**：`manifest.md` 的"材料文件"列出需抽取的文件。优先调用平台工具（PDF 文本抽取 / PDF 渲染 / OCR），失败再降级：

1. 有文字层 → PDF 文本工具抽取，逐段核对；
2. 扫描件/无文字层 → PDF 渲染成图 → OCR；读不清的区域登记缺口，不猜；
3. 双栏/跨页 → 用渲染核对阅读序，跨页段落合并为同一锚点并在 `locator` 保留页码范围。

PDF 情况分清两条路：若 `case.json` 内嵌了正文，`init` 已生成锚点，直接进 Step 2。若只引用 PDF、没有内嵌正文，用平台工具抽出正文存到 `/app/work/extracted.txt`，再 `main.py ingest --text /app/work/extracted.txt` 登记锚点——ingest 会**保留原 case.json 的 case_id 与 output_contract**，并把正文里的页码标记（`Page N` / `第N页`）转成 `locator=page=N`。**不要重跑 `init`**：那会用空锚点覆盖 ingest 的结果。**实际读文件，不根据领域标签假设内容。**

### Step 2 — 切段确认（show）

`main.py show` 打印全部锚点。逐段核对：标题、短句、题注、表头、公式是否都进锚点；段号是否按原文顺序。确认后范围指纹已由 `init` 写入 `anchors.sha256`，后续 `check` 会比对，防止翻译中锚点被改。

### Step 3 — 建术语表（先锁定，再翻译）

从 `candidates.json` + 你的阅读，确定 10–40 条领域术语（缩写、专有名词、反复出现的方法名）。**没有逐字 quote 不锁定**——每条术语必须能在 `anchors.json` 核到原文：

```json
{"term": "Heart failure", "aliases": ["HF"], "translation": "心力衰竭",
 "anchor_id": "s1", "decision_basis": "领域惯例/原文定义/术语表/待人工确认", "source_id": "paperA"}
```

- 全称与缩写合并为一条词条，同一译名；同一缩写指向多个概念时按展开式判定；
- `decision_basis` 写明依据；"待人工确认"的术语进 `uncertainty`；
- 脚本自检：`python3 /skills/weekly-skill/scripts/build_glossary.py --glossary /app/work/glossary.json --anchors /app/work/anchors.json --out /app/work/glossary_check.json`。

### Step 4 — 逐段翻译（写 draft.json）

按锚点顺序逐段翻译，写 `/app/work/draft.json`（内部 schema，字段见 `FIELD_DICT.md`）：

- 每段：`segment_id`、`order`（1 起严格递增）、`source_anchor`、`source_id`、`source_text`（与锚点原文逐字一致）、`translation`、`terms_used`、`translation_note`、`evidence`（`anchor_id`+逐字 `quote`+`location`）、`untranslated`；
- 以连续锚点分批翻译，携带上一批末段语境、未决指代与冻结词表；
- 保留数值、单位、符号、引用标记、公式编号；逐句核对单位与数值配对、比较对象与方向、否定作用域、可能性与因果强度；统计量带效应量名、区间、分析人群/条件；
- 图表题注、表头、公式、引用标记也要翻或照录编号，写进对应段或单独登记。

**三种占位符语义严格分开**（脚本据此判覆盖率）：

| 占位符 | 含义 |
|---|---|
| `〔待补:…〕` | 未做，稍后补 |
| `〔未译:…〕` | 脚本/工具无法处理（如图片公式、无文字层） |
| `〔存疑:…〕` | 已译但不确信，需人工确认 |

### Step 5 — 机械核验（check）

`main.py check` 校验 `draft.json`，输出 `/app/work/verification.json`：

- 段号对齐（漏段/重段/错序）、`source_text` 与锚点一致、证据 quote 逐字命中、定位与输入一致；
- 术语表唯一性 + 每段 `terms_used` 与译文落实锁定译名；
- 保真项：数字、方括号引文、数值单位对、公式符号、图表编号逐项比对原文/译文；`changed/missing/unclear` 必须写 `note`；
- 否定显著性反向误译检测（`no significant` 被译成"显著"会报警）。

### Step 6 — 只改 fail 段

只看 `verification.json` 的 `errors` 指向的段落，逐段修正后重跑 `check`。**不要整篇重译**（省预算、避免引入新错）。`warnings` 逐项审阅，未解决的问题写进 `uncertainty`。

### Step 7 — 无条件 finalize（build + selfcheck）

`main.py build` 把 `draft.json` 映射为最终产物并落盘，**无论工作稿是否完整**：

- `/app/output/result.json`：16 字段信封 + 内部双语数据 + `output_contract` 原样回填；
- `/app/output/translation.md`：人可读段落级双语对照（段号 + 原文 + 译文 + 译法依据 + 未译标注）；
- `/app/output/glossary.csv`：术语表（源词/别名/锁定译名/状态/证据段号/quote/依据）。

`main.py selfcheck` 复检 `result.json`，不重做。**只有 `coverage.rate == 1.0` 且 `fail_count == 0` 才允许 `status = success`**；有占位符、未译项或保真项 `changed/missing/unclear` 未解决时，写 `partial` 并说明缺口。

## 3. 输出字段（result.json）

顶层 = **16 字段信封** + **内部双语数据** + **契约键**。字段含义、必填性与判定口径见 `FIELD_DICT.md`。

```json
{
  "case_id": "官方 case_id",
  "status": "success | partial | cannot_determine | refused",
  "summary": "2–4 句：做了什么、覆盖范围、主要结论、限制",
  "artifacts": [{"path": "translation.md", "kind": "markdown", "description": ""}],
  "primary_result": {
    "unit_index": [{"id": "s1", "order": 1, "locator": "paragraph_id=p1", "src_chars": 200, "translated": true}],
    "glossary": [{"src": "Heart failure", "aliases": ["HF"], "tgt": "心力衰竭", "status": "locked", "anchor_id": "s1"}],
    "coverage": {"units_total": 12, "units_translated": 12, "units_pending": 0, "placeholder_hits": 0}
  },
  "evidence": [{"id": "E1", "claim": "", "quote": "逐字原文", "locator": "", "kind": "direct", "verified": true}],
  "sources": [{"id": "S1", "file": "paper.pdf", "kind": "pdf", "readable": true}],
  "coverage": {"required": 12, "done": 12, "rate": 1.0, "missing": [], "notes": ""},
  "verification": {"checks": [], "fail_count": 0, "warn_count": 0},
  "uncertainty": [{"item": "", "reason": "", "action": "人工确认"}],
  "pending_human": [{"item": "", "locator": "", "action": ""}],
  "errors": [], "degradations": [], "changes": [],
  "runtime": {"requests": null, "elapsed_seconds": 0.0, "script_versions": {"main.py": "1.0.0"}},
  "output_contract": {},

  "input_id": "输入标识",
  "translation_direction": "en-zh | zh-en | unclear",
  "segments": [{"segment_id": "s1", "order": 1, "source_anchor": "s1", "source_id": "paperA",
                "source_text": "原文段落", "translation": "译文段落",
                "terms_used": [{"term": "", "translation": ""}], "translation_note": "译法依据",
                "evidence": [{"anchor_id": "s1", "quote": "原文连续片段", "location": "paragraph_id=p1"}],
                "untranslated": [{"token": "图中公式", "reason": "图片无文字层", "action": "人工确认"}]}],
  "glossary": [{"term": "", "aliases": [], "translation": "", "anchor_id": "", "decision_basis": "", "source_id": ""}],
  "fidelity_check": [{"kind": "number|unit|formula|citation|negation|qualifier|figure_table|reference|causal",
                      "source_value": "12.5 mg", "anchor_id": "s1", "status": "kept|changed|missing|unclear", "note": ""}],
  "source_map": [{"source_id": "paperA", "label": "", "locator_type": "paragraph_id|section_id|block_id|page|none"}]
}
```

## 4. 硬规则（不可违反）

| 编号 | 规则 |
|---|---|
| R1 逐段对照 | 每段必须同时有 `source_text`、`translation`、`source_anchor`、`evidence`；不得只给大意/摘要/改写 |
| R2 锚点必回 | `source_anchor` 必须在 `anchors.json`；`evidence.quote` 是该锚点原文的连续片段（允许空白归一）；**禁止自造页码**，只用材料真实标识 |
| R3 术语锁定 | 全称与缩写合并为一条，按段检查译文与 `terms_used` 落实同一译名；没有 quote 不锁定 |
| R4 保真优先 | 数字、单位、公式、引用、否定、限定逐项进 `fidelity_check`；改动/丢失标 `changed/missing` 并写 `note`，禁止静默省略 |
| R5 段号对齐 | `order` 按原文顺序递增；范围内每锚点覆盖一次且仅一次；部分完成保留已译顺序并说明未覆盖锚点 |
| R6 未译标注 | 译不准/图片公式/扫描模糊/语言混杂写 `untranslated`，给 `reason` 与 `action`；禁止按上下文猜数值 |
| R7 不编造 | 未报告写"未报告"；冲突两说并存标 `conflict`；无法判断标 `cannot_determine`；不为通顺补数值/引用/公式 |
| R8 状态诚实 | 非 `success` 必给 `status_reason` 与可人工接管位置；状态由覆盖率与 fail_count 驱动，不自评 |
| R9 可复用 | 术语表格式、段号约定、保真项类型、占位符语义写进交付文档，别人拿去能跑新文献 |

## 5. 异常处理

| 场景 | 处置 | status |
|---|---|---|
| PDF 无文字层 / 扫描件模糊 | 先用 OCR 与渲染；保留可靠部分，读不清区域进 `untranslated`；全不可读请求原文 | `partial`/`cannot_determine` |
| 双栏错序、跨页续接 | 用版式信息重排，跨页段合并同一锚点；无法确认的标 `uncertainty` | `partial` |
| 公式/表格为图片、无底层数据 | 照录编号与位置，`untranslated` 标"图片无文字层"，不推断数值 | `partial` |
| 文献引用编号无法解析 | 原样保留标记，`fidelity_check` 标 `unclear`，请求人工核对 | `partial` |
| 原文残缺、语言混杂 | 可译部分照译，残缺部分 `untranslated` + `reason` | `partial` |
| 术语表与原文定义冲突 | 两说并存，`decision_basis` 写明，提交人工确认 | `partial` |
| `task.md` 要求与材料冲突 | 以材料为准，冲突写入 `uncertainty` | `partial` |
| 材料加密/权限受限 | 说明缺口与可接管位置，拒答而非编造 | `refused` |
| `case.json` 缺失/坏 JSON | 落 `input_error` 等价状态（`refused`），写 `errors`，exit 0 | `refused` |

## 6. 预算与稳定性

- 解析只做一次，缓存在 `/app/work/anchors.json`；不要循环重解析同一材料。
- 先落盘首批有证据的译文，逐批更新 `draft.json`；接近 780 秒立即 `build`。
- 失败重试 ≤2 次，每次保留失败原因；不伪造 benchmark 分数或软件状态。
- `build` 无条件 finalize：工作稿缺失/不完整也产出"完整但降级"的最小 `result.json`。

## 7. 维护与自测

- 脚本全部标准库；`python3 /skills/weekly-skill/scripts/main.py --help` 与各子命令 `--help` 退出码必须 0（本地开发用相对路径 `scripts/main.py`）。
- 提交前按 eval 等价路径自测：`/input`、`/app/work`、`/app/output` 同名目录起跑，空输入、坏 JSON、缺材料三种都要产出合法 partial/refused `result.json`。
- 字段字典 `FIELD_DICT.md`、自检清单 `rules/self_check.yaml`、术语规则 `rules/terminology.yaml`、保真规则 `rules/fidelity.yaml` 与脚本保持一致。
- `examples/` 全部为合成示例，**严禁作为正式案例结果提交**。
