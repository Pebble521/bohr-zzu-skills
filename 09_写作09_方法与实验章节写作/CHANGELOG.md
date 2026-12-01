# CHANGELOG｜写作09 方法与实验章节写作

## v0.2（2026-12-01）评审后修正

- **C3 判据改为单向「数值可回溯」**：由「正文数值集合 == 参数表数值集合」改为「参数值 ⊆ 材料数值、正文数值 ⊆ 材料数值」。旧集合相等会惩罚写全队列规模/划分比例/重复次数/基线指标等非参数数值的完整正文；新判据仍抓补数（`NARRATIVE_UNSOURCED_NUMBER` / `VALUE_NOT_IN_MATERIAL`）。
- **来源受控词表新增 `material`**：材料正文来源的参数不再被迫编造 `config.yaml`/`author_confirmation.md` 文件名，`locator.file` 用材料段稳定 ID。
- **补齐「写得全」子字段检查**：新增 C1b（步骤 input/operation/output/decision）与 C1c（setup 六字段），内核检查由 9 项增至 11 项。
- **新增缺口降级规则**：steps/setup/dataset/baseline/reproducibility 子字段缺失但已在 `uncertainty` 显式标注时，降级为 `FIELD_UNREPORTED` warning（`suggested_status=partial`），不再报错逼 Agent 编造。
- **运行健壮性**：明确脚本相对 `/skills/weekly-skill` 定位；`python` 不可用时退回 `rules/self_check.yaml`；`compare.py` 仅在环境提供 baseline 结果时运行，修复 `resources.yaml` entry_points 基准口径。
- **示例与自检同步**：`sample_result.json` 正文改为完整成稿并引入 `material` 来源；`sample_case.json` 补「重复评估 5 次」来源；selftest 期望码更新（③→`NARRATIVE_UNSOURCED_NUMBER`），并增加缺口降级回归。样例全流程实测 `PASS | errors=0 warnings=0 checks=11`，`6/6 篡改被抓 + 缺口降级回归通过`。

题目ID：`product-arena-05-64faa4a2`。
- 校验失败返回非零进程退出码，批处理可以及时停止。

## v0.1（2026-11-29）

**搭建**
- 确定聚焦方向：参数溯源 + 数值三方对齐 + 六要素齐全为内核，复现清单与限制具体化为延伸判据。
- 写入 `SKILL.md`（触发/不触发、14 条硬规则、4 步工作流、输出 schema、6 类异常、红线）与 `FIELD_DICT.md`。
- 写入 4 份规则文件：`kernel.yaml`（C0-C7/X1 判据与错误码）、`source_vocab.yaml`（来源受控 + 异常状态与人工接管位）、`element_schema.yaml`（六要素字段）、`self_check.yaml`（16 项自检）。
- 写入 4 个纯标准库脚本：`inspect_case.py` / `check_repro.py` / `verify_result.py` / `compare.py`。
- 写入合成示例四件套：case、task、合规 result、基础版 result，全部标注 `EXAMPLE-ONLY`。
- 写入 `README.md`、`environment/resources.yaml`、`GITHUB_URL.txt`（占位）。

**实测（合成案例，指定 Python）**
- 摸底：`sections=6 sources=2 contract_keys=5`。
- 内核 CLI：`PASS | errors=0 warnings=0 checks=9`。
- 交付校验：`verify: PASS | errors=0 warnings=0 checks=9`。
- `--selftest`：基线 PASS(0/0)，6/6 类篡改全部抓到（六要素缺项、参数无来源、正文数值不一致、材料外数值、复现缺种子、版本含混）。
- 对照：`compare.py` 从两份结果真算 9 项指标（合成数字，不可提交）。

**开发中修正**
- `run_checks` 初始化把 `checks` 误赋为 `{}`，导致 `.append` 报错；改为 `errors, warnings, checks, metrics = [], [], [], {}`。
- 引用编号正则原含多余可选前缀，简化为直接匹配方括号编号，避免误伤普通括号数值；文中 `[12]` 与 `图3` 均可正确剔除。

**已知限制**
- 官方隐藏 `case.json` 字段未公开，脚本递归容错识别，真实结构可能需微调。
- 这是可运行骨架，未用真实案例做 baseline vs Skill 成对对照；合成数字严禁进提交材料。
- 数值对齐按集合相等判定，不做单位换算；语义质量仍须人工复核。
- `GITHUB_URL.txt` 仍为占位符。

**下一步**
1. 3 个真实案例跑 baseline vs Skill 成对对照，真数字填增益表。
2. rubric 自查补分，按真实合同字段微调映射。
3. 建 GitHub 公开仓库替换链接，未登录浏览器验证。
4. 预检提交，显式 `--trace` 指向本次原生日志。
