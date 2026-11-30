# 变更记录

## 首投后的运行改造（2026-11-29）

- 新增从实际 PDF 到可编辑解析初稿的命令，自动绑定物理页、区块坐标与连续短引。
- 修复等高跨栏锚点漏块，并核对排序前后的区块总集合。分栏判定加入实际栏间空隙和纵向重叠。
- 增加标题、章节、简单公式编号和有坐标的表格候选。密集候选保留原始文字，实际行列需回看。
- 校验区块全文、页数和已核准的表格行列；支持对单独映射的正式结果检查合同。
- 实测含跨栏等高区块的回归，以及 PLOS 的混合版式论文和 CWI 扫描论文。试跑中的表格识别为候选，未把自动校验等同于完整语义或版面验收。


## 2026-11-29 十题统一核验

- 核对坐标与来源范围，并在最小示例上验证新校验。


## v0.1.1（2026-11-29，评审优化）

外部评审实测复现并修复三个问题：

1. **双栏稀疏页误判（核心）**：`min_blocks_for_double` 由 6 降为 4（= 2×每侧最小块数）。原阈值把"正文块 <6 的双栏页"压成单栏、按 y 再 x 重排，产生串栏。合成示例第 2 页（4 个正文块、真实双栏）修前顺序为"结论→致谢→参考文献→附录"（串栏），修后为"结论→参考文献→致谢→附录"（正确）。`reorder.py` 与 `rules/layout_rules.yaml` 已同步。
2. **页眉页脚分离未生效**：`inspect_pdf.py` 此前只计算 `header_footer_candidates` 而不改块类型，`--pdf` 路径下页眉页脚会以 paragraph 流入正文。现把命中候选且位于页顶/页底的块就地标记为 `header_footer`。
3. **类型误判**：`guess_type` 不再把 `Introduction/Methods/Results/Discussion/Conclusion` 开头的正文判为 `title`（`title` 在重排中被恒视为跨栏锚点，误判会破坏双栏顺序）；`abstract`/`references` 归入自身类型。

`examples/sample_result.json` 已同步为修正后的正确顺序；复测 `reorder` 正确识别 2 个双栏页、`verify_result` PASS（0 error / 0 warning）。

## v0.1.0（2026-11-29）

初始骨架，由楷楷搭建。状态：**脚本跑通、五类篡改测试通过；尚未用真实 PDF 做增益验证**。

- 建立 `SKILL.md`：YAML frontmatter、8 条硬规则、5 步工作流、输出 schema、异常处理、预算约束。
- 聚焦方向：以"阅读顺序修正"为内核（坐标几何可客观判定、是基础 Agent 典型失败点），章节/表格/公式/逐块定位为标配，覆盖题面四关注点（提得全/排得对/拆得清/核得回）。
- 建立 `FIELD_DICT.md`、`rules/layout_rules.yaml`、`rules/self_check.yaml`。
- 四个纯标准库脚本：
  - `inspect_pdf.py`：PyMuPDF 抽带坐标块（可选依赖），缺失时读 blocks-json 不伪造；分配稳定 block_id；检测页眉页脚候选。
  - `reorder.py`：核心算法——x 中心聚类判栏、跨栏锚点插入、双栏先左后右、跨页续接标注。
  - `verify_result.py`：块唯一性、reading_order、栏位一致性、定位可回、页眉页脚分离、人工覆盖留痕。
  - `compare.py`：五项客观指标真算对照表。
- 实测（合成双栏示例）：正确识别双栏页、重排顺序正确、6 个页眉页脚全分离、跨页续接触发；合规结果 PASS；五类篡改（串栏/漏块/伪造页码/页眉混入/伪造证据）全部 FAIL。
- 建立 `examples/`、`environment/resources.yaml`、`GITHUB_URL.txt`（占位）、`arm/`（ARM 兼容占位，不伪造执行证据）。

### 开发中修过的 bug
1. `inspect_pdf.py` manifest 行多一个右括号导致语法错误。
2. 标题宽度未达跨栏阈值被判进右栏 → `title`/`abstract` 恒视为跨栏块。
3. 页眉页脚混入正文排序 → reorder 将其单列到 `non_body`。
4. `block_id` 原在结果阶段手工补，导致 ordered/result 对不上 → 改在抽块阶段分配 `p{页}b{序}`。

### 待完成（真活）
1. 用 3 篇真实 PDF（含一篇双栏）跑 baseline vs Skill 对照，拿真数字。
2. 按真实 case 结构微调解析与字段映射；按真实版式调栏位阈值。
3. 建 GitHub 公开仓库并填 `GITHUB_URL.txt`。
4. 飞书群确认评审按 Harbor Skill 还是 ARM bundle；若后者，真实运行后补 ARM 文件（不伪造）。
5. rubric 自查补分，预检（trace validate → dry-run）后提交。
