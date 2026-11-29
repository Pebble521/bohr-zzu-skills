# CHANGELOG｜阅读15 文献知识图谱构建

## 2026-11-29 十题统一核验

- 复核查询结果的证据，并在最小示例上验证新校验。


## v0.1（2026-11-29）

**搭建（可运行骨架，非成品）**
- 定内核：证据绑定 + 别名合并决策 + 跨篇隔离红线；三者全部由 `scripts/check_graph.py` 客观判定。
- 按题面「输入修订」设计两篇独立论文结构：`corpus_manifest` + `primary_material`/`secondary_material` + `material` 汇总索引；根 DOI/title/authors 归属 `SRC-A`；位置用 JATS `paragraph_id`，无 PDF 页码。
- 写 `SKILL.md`（触发/不触发 + 13 条硬规则 + 5 步工作流 + 输出 schema + 6 类异常）、`FIELD_DICT.md`。
- 写 4 份规则：`graph_kernel.yaml`、`alias_merge.yaml`、`relation_vocab.yaml`、`self_check.yaml`。
- 写 4 个纯标准库脚本：`inspect_case.py` / `check_graph.py` / `verify_result.py` / `compare.py`。
- 写合成示例：两篇论文 case、task、合规 result、基础版 result、`queries.jsonl`；全部标注 EXAMPLE-ONLY。
- 写 `README.md`、`environment/resources.yaml`、`CHANGELOG.md`、`GITHUB_URL.txt`（占位符）。

**实测（合成案例，仅证明脚本可用，数字不可提交）**
- 摸底：7 个 JATS 锚点全部为真实 ID，来源 2，根归属 `SRC-A`，contract 10 键。
- `check_graph.py` / `verify_result.py`：`PASS | errors=0 warnings=0`（16 节点 / 6 边 / 4 查询）。
- `--tamper-test`：6 类篡改全部抓到（6/6）：缺证据三元组、自建页码、同名误合并、跨篇数值合成、quote 核不到、根 DOI 套第二篇。
- 基线：`FAIL | errors=16 warnings=1`，退出码 1（预期）。
- `compare.py`：真算 11 项指标，证据完整率 71.4%→100.0%、quote 可核率 42.9%→100.0%、内核 error 16→0。

**开发中修正**
- `compare.py` 的别名指标原只查 `kind` 与 quote 非空，未核引文是否在锚点；改为核引文，并把表头改为「别名合并引文可核率」，区分「引文可核」与「依据语义成立」。
- 位置口径判据显式覆盖 `p\d+` / `page \d+` / `第\d+页` / `\d+页` / `p\d+-\d+` 五种自建页码形式。

**已知限制**
- 未用真实材料跑成对对照；合成数字严禁进提交材料。
- 官方隐藏 `case.json` 结构未公开，脚本递归容错识别，真实结构可能需微调。
- `GITHUB_URL.txt` 仍为占位符。

**下一步**
1. 真实成对材料 baseline vs Skill 对照，真数字填增益表。
2. 按官方字段微调解析；rubric 自查补分。
3. 建 GitHub 公开仓库并替换链接（+5 分），未登录浏览器验证可见。
4. 预检提交，显式 `--trace` 指向本次原生日志。
