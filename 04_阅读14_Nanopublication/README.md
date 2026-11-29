# 阅读14｜Nanopublication Skill 使用说明

## 1. 这个 Skill 解决什么

把论文结论拆成**单一可验证的原子断言**，逐条绑定**最小充分证据片段**与**原文定位**，记录**可回溯的来源元数据**，按**受控关系词表**导出机器可读结构。

对应题面四个关注点：

| 关注点 | 机制 | 落地位置 |
|---|---|---|
| 拆得细 | 并列/因果/多数值判据强制拆断言 | `scripts/check_granularity.py` + `rules/granularity.yaml` |
| 对得上 | 证据须是锚点内连续片段，数字/否定/方向比对 | `scripts/verify_result.py` + `rules/evidence_binding.yaml` |
| 追得回 | 逐断言 `source_ref`，链路断裂必显形 | `verify_result.py` 来源链路检查 |
| 读得懂 | 受控关系/证据类型/状态词表 + 固定导出字段 | `rules/relation_vocab.yaml` + `nanopub_export.json` |

**创新内核**：断言粒度判据 + 证据最小充分性判据 + 因果红线（观察性研究禁用 `CAUSES`）。三者都能脚本客观判定，不是自述。

## 2. 目录结构

```
阅读14_Nanopublication/
├── SKILL.md                 技能本体（触发条件/10条规则/5步工作流/异常处置）
├── FIELD_DICT.md            字段字典与判定口径
├── rules/
│   ├── relation_vocab.yaml  受控词表（关系/证据类型/状态/因果红线）
│   ├── granularity.yaml     断言粒度判据
│   ├── evidence_binding.yaml 证据绑定与来源判据
│   └── self_check.yaml      交付前14项自检
├── scripts/
│   ├── inspect_case.py      摸底：锚点/来源候选/拆分提示
│   ├── check_granularity.py 粒度判据（needs_split/overbroad）
│   ├── verify_result.py     结果校验（证据/词表/来源/状态）
│   └── compare.py           同口径对照表
├── examples/                全部标注 EXAMPLE-ONLY，严禁提交
│   ├── sample_case.json     合成观察性研究案例
│   ├── sample_task.md       示例任务
│   ├── sample_result.json   合规示例结果
│   ├── baseline_result.json 基础 Agent 失败模式示例
│   ├── assertions.jsonl     20 条断言样例（生态贡献要求）
│   └── nanopub_export.json  受控词表导出示例
├── environment/resources.yaml
├── GITHUB_URL.txt           占位符，提交前必须替换
├── CHANGELOG.md
└── README.md
```

## 3. 运行步骤

```bash
PY=python

# Step 0 摸底
$PY scripts/inspect_case.py --case /input/case.json --out /app/work

# Step 1 拆断言后检查粒度（工作结果断言数组）
$PY scripts/check_granularity.py --result /app/work/assertions.json --out /app/work/granularity.json

# Step 2-3 生成正式结果，逐条绑定证据与来源、受控导出

# Step 4 校验
$PY scripts/verify_result.py --result /app/output/result.json \
  --anchors /app/work/anchors.json --case /input/case.json \
  --out /app/output/verification.json

# 对照（数字必须真跑）
$PY scripts/compare.py --baseline <基础Agent结果> --skill /app/output/result.json \
  --anchors /app/work/anchors.json --out /app/output/comparison.md
```

## 4. 实测记录（合成案例，仅证明脚本可用）

用 `examples/sample_case.json`（一篇虚构的无对照前后对照研究）跑通：

- 摸底：5 个锚点全部识别为原文稳定 ID（`paragraph_id=p1..p5`），来源元数据抽到 1 组，output_contract 4 个键识别正确。
- 粒度判据：合规示例 8 条断言 `needs_split=0` → PASS；基础版整段塞断言 → `needs_split=1`，长度 278>160，判 FAIL。
- 结果校验：合规示例 `PASS`（0 error / 0 warning）。
- **六类篡改全部显形**：
  1. 证据错指 → "quote 无法在锚点中核到连续片段"
  2. 来源缺失 → "source_ref 缺 paper_id/authors/year/version，靠顶层 source 兜底"
  3. 因果误用 → "使用 CAUSES 但 confidence_basis 未说明因果识别策略"
  4. 数字不一致 → "断言['0.01'] vs 证据['0.21']"
  5. 整段塞断言 → 数字不一致 + 粒度 FAIL
  6. 否定反转 → 否定方向与证据相反
- 对照表（合成数字，**不可用于提交**）：原子断言比例 0%→100%，证据可核率 50%→100%，来源完整率 0%→100%，否定方向一致率 0%→100%。

> 开发中修过一个真实判据缺陷：单句锚点里证据占整句大部分是正常的，原 60% 阈值会误报。已改为——多句长段才用阈值，单句锚点只在证据几乎等于整句（≥95%）时告警。

## 5. 与已有三题的关系

结构对齐阅读01/03/10，可复用同一套"锚点→变换→证据绑定→状态→result.json"内核，但**关系词表、粒度判据、因果红线、受控导出是本题独有**。本题是人工评审，不要指望靠平台分数迭代；改进依据必须来自本地对照闭环。

## 6. 待办（真活，不属于骨架）

1. 用 3 篇真实论文跑 baseline vs Skill 成对对照，真数字填进增益表。
2. 按真实 `case.json` 结构微调解析（官方隐藏字段未公开，脚本递归容错识别）。
3. 建 GitHub 公开仓库，替换 `GITHUB_URL.txt` 占位符（+5 分），用未登录浏览器验证可见。
4. 按 rubric 逐项自查补分；改动写进 `CHANGELOG.md`。
5. `trace validate` → `submit --dry-run` → `submit`，显式 `--trace` 指向本次原生日志，存 Attempt ID。

## 7. 红线

1. 不提交预制答案、白板或预生成正式结果。
2. `examples/` 里的合成数字一个都不能搬进提交材料。
3. 观察性/横断面/无对照研究禁用 `CAUSES`；用 `ASSOCIATED_WITH` 或 `REPORTS` 并说明。
4. 材料未报告写 `null`；冲突两说并存；找不到证据标 `unsourced` 保留断言，不删不编。
5. 不自建页码；证据定位只用材料真实提供的 ID。
6. 一个 Agent 会话 = 一道题 = 一份原生 trace 日志；trace 分 <30 终分归零。
