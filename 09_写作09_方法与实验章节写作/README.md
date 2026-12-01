# 写作09｜方法与实验章节写作 Skill 使用说明

> 题目ID：`product-arena-05-64faa4a2`。交付定位为可运行骨架；真实材料成对对照是后续工作。

## 1. 解决什么

把散落的实验材料整理成可复现的方法与实验章节结构化结果，落到一个可脚本判定的内核：**参数溯源 + 数值可回溯 + 六要素齐全**。

| 关注点 | 机制 | 落地位置 |
|---|---|---|
| 写得全 | 六类要素逐类非空 + 步骤/设置子字段齐全检查 | `scripts/check_repro.py` C1/C1b/C1c + `rules/element_schema.yaml` |
| 写得准 | 参数五字段 + 来源受控（config/log/material/author_confirm）+ 数值可回溯 | C2/C3 + `rules/source_vocab.yaml` |
| 数据集明确 | 六字段齐全 + 版本含混识别 | C4 |
| 对照可比 | 基线六字段 + observed 至少两个数值 | C5 |
| 做得着 | 复现五项齐全 + 种子具体 | C6 |
| 说得住 | 限制指向具体失效场景，套话告警；缺口显式标注降级 `FIELD_UNREPORTED` | C7 + `FIELD_DICT.md` |
| 公平对照 | 同 case 同判据真算指标 | `scripts/compare.py` |

**创新内核**：把「有没有为段落顺畅补数值」转化为「参数值能否在原始材料回溯 + 正文数值能否在原始材料回溯」两条客观判据；把「复现写没写全」转化为五项字段检查。三者都能脚本客观判定，不是自述。判据刻意采用单向「子集」而非「正文集合==参数表集合」，这样写全队列规模、划分比例、重复次数与基线指标等非参数数值的完整正文不会被误伤。

## 2. 目录结构

```
写作09_方法与实验章节写作/
├── SKILL.md                    技能本体（触发/不触发/14条硬规则/4步工作流/异常/红线）
├── FIELD_DICT.md               字段字典与判定口径
├── rules/
│   ├── kernel.yaml             内核判据与错误码（C0-C7/C1b/C1c/X1 + 缺口降级规则）
│   ├── source_vocab.yaml       来源受控词表 + 四类异常状态与人工接管位
│   ├── element_schema.yaml     六要素字段清单
│   └── self_check.yaml         交付前16项自检
├── scripts/                    四个脚本，纯 Python 标准库
│   ├── inspect_case.py         摸底：材料段/数值候选/来源候选/要素线索
│   ├── check_repro.py          内核：七项判据 + --selftest 六类篡改测试
│   ├── verify_result.py        交付校验：内核 + case_id + 合同字段 + 状态诚实
│   └── compare.py              同口径对照，指标真算
├── examples/                   全部 EXAMPLE-ONLY 合成，严禁提交
│   ├── sample_case.json        合成公共卫生监测队列案例
│   ├── sample_task.md          示例任务
│   ├── sample_result.json      合规示例结果
│   └── baseline_result.json    基础 Agent 失败模式示例
├── environment/resources.yaml  资源声明与入口
├── GITHUB_URL.txt            本题公开链接（已填）
├── CHANGELOG.md
└── README.md
```

## 3. 依赖

- Python 3.8+，仅标准库（`argparse`/`json`/`os`/`re`/`copy`/`sys`）。不联网、不调 API、不装包。
- 实测解释器：`C:/Users/35516/.workbuddy/binaries/python/versions/3.13.12/python.exe`（显示版本 3.13.14）。
- 无需外部下载资源；`resources.yaml` 不声明未确认的预装路径。

## 4. 运行步骤

```bash
PY=python
D=09_写作09_方法与实验章节写作

# Step 0 摸底
$PY $D/scripts/inspect_case.py --case /input/case.json --out /app/work

# Step 1 成稿：按 rules/element_schema.yaml 写 result.json（六要素 + 限制 + 正文）

# Step 2 内核校验；自检应输出 6/6 篡改被抓
$PY $D/scripts/check_repro.py --result /app/work/result.json --case /input/case.json --out /app/work/check.json
$PY $D/scripts/check_repro.py --selftest

# Step 3 交付校验与对照（数字必须真跑）
$PY $D/scripts/verify_result.py --result /app/output/result.json --case /input/case.json --out /app/output/verification.json
$PY $D/scripts/compare.py --baseline BASELINE.json --skill /app/output/result.json --case /input/case.json --out /app/output/comparison.md
```

## 5. 约定

1. 以实际读到的文件为准，不根据领域标签假设内容；不自建页码。
2. 官方 `output_contract` 字段优先；内部字段先生成校验再映射。
3. 参数值写纯数值，单位放 `unit`；无来源的数值一律不写。
4. `source.locator` 必须含 `file` 且含 `field` 或 `line`；`source.type` 取 `config`/`log`/`material`/`author_confirm`，材料正文来源一律用 `material` 并把 `file` 写为材料段稳定 ID。
5. 材料未报告写 `null` 并进 `uncertainty`（脚本降级为 `FIELD_UNREPORTED` warning，不逼编造），冲突两说并存，找不到来源标 `unsourced` 保留条目。
6. 非 success 状态必须写 `status_reason` 与人工接管位。
7. 合成示例中的数字只证明脚本能工作，**严禁搬进提交材料**。
8. 运行期脚本已安装在 `/skills/weekly-skill/scripts/`，先 `cd /skills/weekly-skill` 或用绝对路径；`python3`/`python` 不可用时按 `rules/self_check.yaml` 人工核对并写明原因，`compare.py` 仅在环境提供 baseline 结果时运行。

## 6. 输出

- 主产物：`/app/output/result.json`，字段见 SKILL.md 第 5 节与 FIELD_DICT.md。
- 核验产物：`verification.json`（verdict/errors/warnings/checks/metrics/suggested_status）、`comparison.md`（同口径对照表）。
- 工作产物：`inspection.json`、`manifest.md`、`check.json`。

## 7. 实测记录（合成案例，仅证明脚本可用；数字不可提交）

用 `examples/sample_case.json` 跑通，解释器为指定 Python：

- 摸底：`inspect: sections=6 sources=2 contract_keys=5`；6 段材料稳定 ID 全识别，来源候选 2 组，output_contract 5 键。
- 内核 CLI：`check_repro: PASS | errors=0 warnings=0 checks=11`。
- 交付校验：`verify: PASS | errors=0 warnings=0 checks=11`。
- 篡改自检（`check_repro.py --selftest`）：基线 PASS(0/0)，**6/6 全部抓到 + 缺口降级回归通过**：

| 篡改 | 期望错误码 | 结果 |
|---|---|---|
| ①六要素缺一类 | `ELEMENT_MISSING` | 抓到 |
| ②参数无来源 | `PARAM_UNSOURCED` | 抓到 |
| ③正文补材料外数值 | `NARRATIVE_UNSOURCED_NUMBER` | 抓到 |
| ④参数表补材料外数值（凭空多一个参数） | `VALUE_NOT_IN_MATERIAL` | 抓到（同时触发 `NARRATIVE_UNSOURCED_NUMBER`） |
| ⑤复现清单缺随机种子 | `REPRO_INCOMPLETE` | 抓到 |
| ⑥数据集版本含混 | `DATASET_VERSION_AMBIGUOUS` | 抓到 |
| ⑦缺口已在 uncertainty 标注 | 降级 `FIELD_UNREPORTED`，不误报 `REPRO_INCOMPLETE` | 通过 |

- 对照（`compare.py` 真算，**合成数字，不可用于提交**）：六要素齐全率 83.3%→100.0%，参数溯源率 50.0%→100.0%，正文数值可回溯率 0.0%→100.0%，参数值可在材料回溯率 100.0%→100.0%，数据集版本明确率 0.0%→100.0%，对照可比率 0.0%→100.0%，复现清单完整率 0.0%→100.0%，限制具体率 0.0%→100.0%，内核 error 数 19→0。

> 说明：示例正文含 `[12]` 与 `图3`，且完整写入了队列规模 12000、划分比例 7:1:2、重复 5 次、基线 0.71 vs 0.82、p=0.01 等非参数数值；脚本剔除引用/图表编号后仍 PASS(0/0)，证明「数值可回溯」不惩罚写全。

## 8. 限制

- 这是**可运行骨架**，不是成品；真实材料成对对照（平台固定 3 案例 vs 基础 Agent）是后续工作，本题不做。
- 官方隐藏 `case.json` 字段未公开，脚本按 `materials`/`text`/`config`/`log` 递归容错识别，真实结构可能需微调。
- 数值可回溯按「参数值 ⊆ 材料数值、正文数值 ⊆ 材料数值」判定，不解析单位换算；不同单位需作者统一口径；参数名与正文数值的逐参数一致性在材料内按 config/log 键校验，纯段落语义仍须人工复核。
- 限制具体化、步骤可执行性等仍涉及语义判断，脚本只给客观信号，最终须人工复核。
- 不生成 trace、benchmark 分数或白板；这些由平台记录与提供。

## 9. GitHub 公开链接（分享用，不计附加分）

**口径**：本题题面无 GitHub 附加分条款（有 +5 分条款的只有 5 道阅读题）；公开仓库用于作品分享与可核验，不额外计分。

`GITHUB_URL.txt` 已填入本作品的实际公开链接：

```
https://github.com/Pebble521/bohr-zzu-skills/tree/main/09_写作09_方法与实验章节写作
SKILL.md
```

提交前须用**未登录浏览器**打开该链接确认可见。

## 10. 待办（真活，不属于骨架）

1. 用平台固定 3 个真实案例跑 baseline vs Skill 成对对照，真数字填增益表。
2. 按真实 `case.json` 结构微调解析与 `output_contract` 映射。
3. 用未登录浏览器复核 `GITHUB_URL.txt` 中的目录链接可见（本次核验工具不可达，暂未确认）。
4. 按 rubric 逐项自查补分，改动写入 `CHANGELOG.md`。
5. `trace validate` → `submit --dry-run` → `submit`，显式 `--trace` 指向本次原生日志，存 Attempt ID。

## 11. 红线

1. 不提交预制答案、白板或预生成正式结果。
2. `examples/` 的合成数字一个都不能搬进提交材料。
3. 无来源数值一律不补；正文、参数表、原始材料三方不一致即报错。
4. 数据集版本不明、材料缺失不得猜测，须交人工确认。
5. 「与基线比较」不得只是断言；限制不得写套话。
6. 一个 Agent 会话 = 一道题 = 一份原生 trace 日志；不伪造日志或分数。