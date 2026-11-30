# 版面顺序感知的 PDF 解析（layout-ordered-pdf-parser）

面向玻尔高校挑战赛「阅读01｜文献文档解析」（题目 ID `product-arena-08-3027d350`）的 Skill 作品。

## 1. 它解决什么

真实科研 PDF 解析最容易丢分、又最容易被机器判定的四件事：

- **排得对（内核）**：按坐标判定栏位，双栏先左后右、跨栏元素按 y 插入、跨页续接标注；
- **提得全**：逐块抽取正文、题注、脚注、参考文献；页眉页脚单独归类不混入正文；
- **拆得清**：章节层级、表格行列与单元格归属、公式符号保留为结构；
- **核得回**：每块带真实 page + bbox + 原文片段，评委可逐块复核。

**不追求**完整 PDF 解析系统，不解释图表公式的科学含义（题面明确"按结构元素识别"）。

## 2. 正式交付

按阅读01题面交付 Harbor Skill，入口是 SKILL.md。运行时读取平台给的实际 PDF 并生成 result.json。提交目录只含本题 Skill 和必要资源。下载缓存、开发试跑、会话日志和历史 ARM 占位留在提交目录外，日志由 CLI 单独传入。
## 3. 目录结构

```
阅读01_文档解析/
├── SKILL.md / FIELD_DICT.md / README.md / CHANGELOG.md / GITHUB_URL.txt
├── environment/resources.yaml   资源入口声明
├── rules/   layout_rules.yaml（栏位判定阈值）、self_check.yaml（12 项自检）
├── scripts/
│   ├── prepare_result.py 从原件生成带证据的初稿
│   ├── inspect_pdf.py   Step 0 抽带坐标的块（PyMuPDF 可选，缺失时读 blocks-json，不伪造）
│   ├── reorder.py       核心算法：栏位判定 + 阅读顺序重排 + 跨页续接
│   ├── verify_result.py Step 3 结构与可核验性校验
│   └── compare.py       Step 4 公平对照表
└── examples/  合成示例（sample_blocks / sample_result），严禁作为正式答案提交
```

## 4. 依赖与安装

- Python 3.9+，核心脚本仅标准库。
- **PyMuPDF（可选）**：仅 `--pdf` 直接解析时需要；`pip install pymupdf`。缺失时脚本明确报错，不伪造解析结果，可改用 `--blocks-json` 提供坐标块。
- 运行时不调用外部模型 API；预算 64 请求 / 900 秒 / 16384 tokens。

## 5. 调用步骤

```bash
# Step 0 抽块（有 PyMuPDF 时直接读 PDF；否则读坐标块）
python scripts/inspect_pdf.py --pdf /input/paper.pdf --out /app/work
# 或：python scripts/inspect_pdf.py --blocks-json /app/work/blocks.json --out /app/work

# Step 1 阅读顺序重排（内核）
python scripts/reorder.py --blocks /app/work/blocks.json --out /app/work/ordered.json

# Step 2 Agent 据 ordered.json 逐块结构化，写 /app/output/result.json（先存部分结果）

# Step 3 校验
python scripts/verify_result.py --result /app/output/result.json \
    --ordered /app/work/ordered.json --case /input/case.json \
    --out /app/output/verification.json

# Step 4 对照
python scripts/compare.py --baseline /app/work/baseline.json \
    --skill /app/output/result.json --ordered /app/work/ordered.json \
    --out /app/output/comparison.md
```

## 6. 关键约定

**坐标约定**：`bbox = [x0, y0, x1, y1]`，原点左上，y 向下（PyMuPDF 原生）。`block_id` 在抽块阶段分配（`p{页}b{序}`），后续全程沿用。

**栏位判定阈值**（`rules/layout_rules.yaml`，可调，调整须写 change_log）：
- 页内正文块 ≥4 才判双栏；左右簇中心间距 / 页宽 > 0.18；每侧 ≥2 块。
- 块宽 / 页宽 > 0.62 视为跨栏；`title`/`abstract` 恒视为跨栏。
- 双栏排序：跨栏块按 y 作锚点，区间内先左栏（按 y）后右栏（按 y）。
- 页眉页脚：同一短文本在 ≥3 页页顶/页底重复出现 → `non_body`。

**块类型**：`title`/`author`/`abstract`/`heading`/`paragraph`/`caption`/`table`/`formula`/`reference`/`footnote`/`header_footer`。

**未读标注**：读不出写 `unreadable: true` + `note` 原因，不猜字符、不补数值。

**人工覆盖**：算法判错时可 `manual_order_override`，但必须写 `note` 理由，脚本会核对留痕。

## 7. 输出

`/app/output/result.json` 必含 `case_id` 与官方 `output_contract` 全部字段（做映射，不删官方字段）。建议另交 `parsed.md`、`blocks.json`、`verification.json`、`comparison.md`、`change_log.md`。字段定义见 `FIELD_DICT.md`。

## 8. 限制

- 脚本判定**结构与顺序**，不判定逐字准确性；逐字正确性需人工抽样比对。
- 栏位阈值是启发式，复杂版式（三栏、不规则分栏、浮动插入）可能误判，需人工覆盖并留痕。
- 无文字层/扫描件需要 OCR，本技能不内置 OCR，按 `cannot_determine` 处理。
- 真实隐藏案例的 `case.json` 字段未公开，脚本递归容错；拿到真实输入后可能要微调。

## 9. 实测记录（合成示例，数字仅证明脚本工作）

- 双栏示例 2 页 19 块 → 正确识别 2 个双栏页（第 2 页含左栏"结论/参考文献"、右栏"致谢/附录"），重排出"标题→摘要→左栏→右栏"，6 个页眉页脚全分离，跨页续接标注触发。
- 合规结果校验 `PASS`，0 error / 0 warning。
- 五类篡改全部抓到：串栏、漏块、伪造页码、页眉混入正文、伪造证据锚点。
- 对照：串栏版顺序正确率 53.8% vs Skill 版 100%，页眉页脚分离 0% vs 100%。

> ⚠️ 这些数字全部来自合成示例，**只证明脚本能工作**，不是作品得分。正式增益必须用真实 PDF 跑出来，合成数字一个都不能搬进提交材料。
>
> 注意：`compare.py` 的"顺序正确率"是相对 `ordered.json`（算法自身输出）的一致率，不是相对人工标注真值的正确率。要证明"排得对"的真实增益，须对自测 PDF 人工标注真值顺序后再比对；否则"100%"只说明结果和算法输出一致，不代表顺序真的正确。

## 10. 自测 PDF 怎么选

3 篇（最多 5 篇）：① 规整单栏论文（基线）；② **双栏论文**（内核主战场）；③ 含复杂表格/公式或扫描件的论文（考异常处理）。baseline 与 Skill 必须跑同一组 PDF、同一预算。

## 11. GitHub +5

`GITHUB_URL.txt` (https://github.com/Pebble521/bohr-zzu-skills/blob/main/01_%E9%98%85%E8%AF%BB01_%E6%96%87%E7%8C%AE%E6%96%87%E6%A1%A3%E8%A7%A3%E6%9E%90/SKILL.md)

## 从真实 PDF 生成工作初稿

从 Skill 目录执行 `python scripts/prepare_result.py --pdf <PDF> --case <case.json> --work <工作目录> --out <输出目录>`。检查初稿及原页，核对标题、图表、公式、读序和未读区域，再按任务更新正式结果。PyMuPDF 不可用时会尝试宿主自带的 pdftotext。两者均不可用时，用可用宿主工具取得带真实坐标的文字，或如实交待不可读的范围。

若平台字段和内部模板不同，先保留内部工作结果，再把正式结果作为 `verify_result.py --official-result <正式结果>` 额外检查。此项检查对应字段是否存在；字段类型和值以实际任务合同为准。
