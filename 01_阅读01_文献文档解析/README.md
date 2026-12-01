# 版面顺序感知的 PDF 解析（layout-ordered-pdf-parser）

面向玻尔高校挑战赛「阅读01｜文献文档解析」（题目 ID `product-arena-08-3027d350`）的 Skill。把真实科研 PDF 解析成**逐块可回到页码与区块定位、按原版面阅读顺序排列**的结构化结果，聚焦双栏/多栏阅读顺序修正这一可被客观判定的内核。

## 1. 它解决什么

真实科研 PDF 解析最容易被机器判定、也最容易出错的是四件事，本 Skill 逐项覆盖：

| 关注点 | 本 Skill 的机制 | 落点 |
|---|---|---|
| **排得对（内核）** | 坐标几何判栏 + 双栏先左后右 + 跨栏元素按 y 锚点插入 + 跨页续接标注 | `scripts/reorder.py` |
| **提得全** | 逐块抽取正文、题注、脚注、参考文献；页眉页脚单独分离不混入正文 | `primary_result.document` + `non_body` |
| **拆得清** | 章节层级、表格行列与合并单元格、公式上下标与希腊字母还原为结构 | `primary_result.document` |
| **核得回** | 每块带真实 `page` + `bbox` + 逐字 `anchor_text`，评委可逐块复核 | 每块 `evidence` |

**不追求**完整 PDF 解析系统；图表与公式按结构元素识别，不解释其科学含义（题面明确要求）。

## 2. 目录结构

```
阅读01_文档解析/
├── SKILL.md / FIELD_DICT.md / README.md / CHANGELOG.md / GITHUB_URL.txt
├── environment/resources.yaml   资源入口声明
├── rules/   layout_rules.yaml（栏位阈值）、self_check.yaml（自检）
├── scripts/
│   ├── reorder.py   核心：坐标几何判栏 + 阅读顺序重排 + 页眉页脚分离 + --self-test
│   └── finalize.py  组装 result.json（16 字段契约）+ parsed.md + verification.json
└── examples/   合成示例（标明"示例，非正式案例结果"）
```

## 3. 依赖与运行环境

- Python 3.9+，两个脚本**仅标准库**，不联网、不调用模型 API、无第三方依赖。
- 文本抽取**优先使用平台工具**：`pdf-text-tool`（带坐标文本）、`pdf-render-tool` + `ocr-tool`（扫描件）、`font-discovery`（乱码字体）。脚本不内置 PDF 解析，不依赖 PyMuPDF。
- 运行预算：64 次模型请求 / 900 秒 / 单次响应 16384 tokens。

## 4. 调用步骤

```bash
# 1) 平台工具抽块 → 规范化为 blocks.json（每块 {page, bbox:[x0,y0,x1,y1], text, type}）
# 2) 阅读顺序重排（内核）
python3 /skills/weekly-skill/scripts/reorder.py --blocks /app/work/blocks.json --out /app/work/ordered.json
# 3) 组装交付
python3 /skills/weekly-skill/scripts/finalize.py --ordered /app/work/ordered.json --case /input/case.json --out /app/output
# 4) 自证内核
python3 /skills/weekly-skill/scripts/reorder.py --self-test
```

产出：`result.json`（16 字段契约 + `output_contract` 原样回填）、`parsed.md`（人可读）、`verification.json`（机械校验）。

## 5. 关键约定

**坐标约定**：`bbox=[x0,y0,x1,y1]`，原点左上、y 向下。`block_id` 分配 `p{页}b{序}`，全程沿用。

**栏位判定阈值**（`rules/layout_rules.yaml`，可调，调整须写 `change_log`）：
- 页内正文块 ≥4 才判双栏；左右簇中心间距 / 页宽 > 0.18；每侧 ≥2 块。
- 块宽 / 页宽 > 0.62 视为跨栏；`title`/`abstract` 恒视为跨栏锚点。
- 双栏排序：跨栏块按 y 作锚点，区间内先左栏（按 y）后右栏（按 y）。
- 页眉页脚：类型为 `header_footer`，或同一短文本在 ≥3 页页顶/页底重复出现 → `non_body`。

**块类型**：`title`/`author`/`abstract`/`heading`/`paragraph`/`caption`/`table`/`formula`/`reference`/`footnote`/`header_footer`。

**未读标注**：读不出写 `unreadable:true` + `note` 原因，不猜字符、不补数值。

## 6. 输出

`result.json` 必含 `case_id` 与官方 `output_contract` 全部字段（映射保留，不删未知键）。16 字段契约与逐块结构见 `FIELD_DICT.md`。

## 7. 如何证明增益（使用增益 25 分）

本题为机器评分，正式的质量/效率增益由平台以相同案例跑"基础 Agent vs 加载本 Skill"对照得出。本 Skill 在机制上提供三个可观察、可复核的增益来源：

1. **确定性阅读顺序**：坐标几何重排把"双栏串栏、跨栏标题错位、跨页断句"这类基础 Agent 最常见、且最难靠提示词稳定的失败，转成脚本可判定的确定性步骤（`--self-test` 可复现）。
2. **逐块证据链**：每个块带 `page`+`bbox`+逐字 `anchor_text`，评委无需通读拼接文本即可逐块复核。
3. **机械校验**：`finalize.py` 自动检查块唯一性、顺序递增、bbox 合法、页码范围、证据短引命中、页眉页脚分离，失败项可直接定位。

`README`/`examples` 中不出现无对照数据的"提升 X%"式自述；合成示例只证明脚本可工作，不作为正式案例结果。

## 8. 限制

- 栏位阈值是启发式；三栏、不规则分栏、浮动插入可能误判，需人工覆盖并在 `note` 留痕。
- 脚本判定结构与顺序，不判定逐字语义正确性；逐字正确性仍需人工抽样比对。
- 无文字层/扫描件依赖平台 `ocr-tool`，本包不内置 OCR。
- 真实隐藏案例的 `case.json` 字段未公开，`finalize.py` 递归容错识别并原样回填契约，拿到真实输入后可能要微调（不臆造 schema）。

## 9. GitHub 公开链接（+5 分）

见 `GITHUB_URL.txt` 第一行；提交前用未登录浏览器打开确认可见。
