# 变更记录

## v0.4.2（2026-12-01）修复 PDF-only 路径 + 补齐"关系准"保真类型

- **修复 `ingest` 丢 case_id / 契约的严重 bug**：旧版对 PDF-only 案例把 `case_id` 写成 `unknown`、
  把 `output_contract` 清空、锚点全标 `synthetic`。现改为读回原 `case.json`，保留 case_id、
  output_contract 与材料文件名，并把正文页码标记（`Page N`/`第N页`）转成 `locator=page=N`。
- `cmd_build` 增加防御：以 `case.json` 的 case_id 为唯一权威，覆盖工作稿可能残留的 unknown。
- 保真类型新增 `reference`（指代）与 `causal`（因果/让步/比较）；复核队列新增"指代与回指"、
  并把"关联、预测与因果"扩展为"关联、因果、让步与比较"，对齐细则"关系准"。
- **修复 `check` 把 16 字段信封误判为 draft 必填项**：draft 是内部 schema，信封字段由 `build`
  生成、`selfcheck` 复检。修复后按内部 schema 写 draft 不再报"缺少顶层字段"假错误。
- 修正 SKILL.md 的 PDF 流程矛盾：ingest 后**不要重跑 init**（会清空锚点）。

## v0.4.1（2026-12-01）修复数字抽取假阳性

- `inspect_case.py` 的 `NUMBER_RE` 增加 `(?<![A-Za-z]-)` 负向后顾：
  不再把 `COVID-19`、`IL-6` 等"字母-连字符-数字"复合词中的数字当作独立保真项。
  修复后"可机械核对项段落通过率"不再因 `COVID-19 → 新冠` 而被误判为 0%。
- 已知残留假阳性：`August 9 → 8月9日` 这类"月份词 → 数字"翻译会报"新增 8"，属合法翻译，需人工确认。

## v0.4.0（2026-12-01）对齐平台 result.json 契约 + agent-first 七步流程

- 新增 `scripts/main.py` 统一入口（`init/show/check/build/selfcheck`），`build` 无条件 finalize：
  工作稿缺失/不完整也产出"完整但降级"的最小 result.json，任何异常恒 0 退出码。
- result.json 改为 **16 字段信封 + 内部双语数据 + output_contract 原样回填**：
  新增 `summary/artifacts/primary_result/evidence/sources/coverage/verification/pending_human/errors/degradations/runtime/output_contract`。
- `inspect_case.py` 抽出 `build_inspection()`，`verify_result.py` 抽出 `run_checks()`，供 main.py 复用（单一锚点/校验口径）。
- SKILL.md 重写为七步流程（盘点→切段→建术语表→逐段翻译→机械核验→只改 fail 段→无条件 finalize）；
  明确"没有 quote 不锁定"、三种占位符语义（待补/未译/存疑）、状态由 coverage.rate 与 fail_count 驱动。
- 明确 PDF 材料处理阶梯（平台文本工具→渲染→OCR→降级登记缺口）。
- 更新 FIELD_DICT.md、README.md、rules/self_check.yaml、environment/resources.yaml。

## 2026-11-29 十题统一核验

- 复核冲突的保真记录，并在最小示例上验证新校验。


## v0.3.0（2026-11-29）

- 冻结原文锚点范围，并在最终校验时验证范围指纹。
- 生成语义复核队列，补充歧义术语首现标注及视觉文字清单操作。
- 核对常见统计或公式关系中量、比较符与阈值的绑定。来源见 README。

## v0.2.0（2026-11-29）

- 增加段落全文、输入顺序、本段连续短引和实际定位检查。
- 共享术语与别名校验器，检查锁定译名在每个对应译文中的使用。
- 直接比较译文中的数字、方括号引文、常见数值单位对、公式符号与图表编号，区分脚本检查与逐句复核。
- 缩短正式运行流程，支持按任务范围整理外部材料并保存部分结果。
- 开发对照使用同一锚点和公共术语表，漏译、缺证据计入分母，零分母记为未测。

## v0.1.0（2026-11-29）

初始骨架，由楷楷搭建。状态：**已搭好、脚本跑通、尚未用真实论文做增益验证**。

- 建立 `SKILL.md`：YAML frontmatter、9 条硬规则、5 步工作流、输出 schema、异常处理表、预算约束。
- 明确聚焦方向：术语锁定 + 段落级双语对照 + 保真核验 + 译法依据，四个关注点全覆盖。
- 建立 `FIELD_DICT.md`：字段字典与判定口径。
- 建立 `rules/`：术语锁定、保真核对、交付前 13 项自检。
- 建立 `scripts/`：
  - `inspect_case.py`：递归识别文本段落，抽锚点、候选术语、保真项候选；优先稳定 ID，禁造页码。
  - `build_glossary.py`：术语唯一性、译名唯一性、锚点可核、别名映射校验。
  - `verify_result.py`：段号对齐（漏段/重段/错序）、证据引文、术语一致、保真处理、未译标注、状态诚实。
  - `compare.py`：从两个结果文件真算五项指标，生成对照表。
- 建立 `examples/`：合成 case/task/glossary/result/baseline/bilingual，全部标注严禁提交。
- 建立 `README.md`、`environment/resources.yaml`、`GITHUB_URL.txt`（占位，待填真实链接）。

### 待完成（真实工作，非文档活）
1. 用 3 篇真实论文跑 baseline vs Skill 对照，拿到真数字。
2. 根据真实输入微调脚本的段号/字段解析规则。
3. 建 GitHub 公开仓库并填 `GITHUB_URL.txt`。
4. 按 rubric 逐项自查补分，预检后提交。
