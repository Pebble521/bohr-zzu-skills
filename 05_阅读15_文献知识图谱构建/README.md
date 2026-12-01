# 阅读15｜文献知识图谱构建 Skill 使用说明

## 1. 解决什么

把两篇独立科研论文的段落转成**带原文证据的知识图谱**：每个实体节点与关系边绑定独立 `source_id` + JATS `paragraph_id` + 原文短引；处理别名归一与同名冲突；严守跨篇隔离；按受控词表导出；给出 ≥3 个带证据的查询和增量更新记录。

| 内核 | 落地位 |
|---|---|
| 证据绑定（三元组齐全 + quote 可核） | `scripts/check_graph.py` + `rules/graph_kernel.yaml` |
| 别名合并决策（有依据才合并，同名不同对象禁并） | `rules/alias_merge.yaml` + `check_graph.py` |
| 跨篇隔离红线（单来源、根归属第一篇） | `check_graph.py` |

本题为**人工评审，无机器分数**；改 Skill 的依据必须来自本地对照闭环，文字自述不能替代实际运行。

### 1.1 相对基础 Agent 的增量能力

| 基础 Agent 常见失败 | 本 Skill 的落地位 |
|---|---|
| 节点/边缺证据或 quote 核不到原文 | `check_graph.py` 逐条核 `source_id + paragraph_id + quote` 连续片段 |
| 自建 `p1`/`第1页` 当定位 | 位置口径只认材料真实 JATS ID；形似页码且不在锚点表才判自建 |
| 同名不同对象被误合并 | `merge_basis` 必填且依据可核；跨来源只允许 `same_doi` 且 DOI 一致 |
| 跨篇条件/样本/数值合成一个结论 | `derived_from` 与边端点单来源；根 DOI/title/authors 只属第一篇 |
| 共现/综述转述/推测当直接证据 | `relation_vocab.yaml` 显式禁用四类非直接证据 |
| 查询空结果硬编答案 | `no_result` 强制 `answer=无法确定`，可空证据并说明未报告项 |

### 1.2 增益如何被验证

`compare.py` 在同一案例、同一锚点表、同一任务说明下，对基础 Agent 与 Skill Agent 的两份结果逐项真算（证据三元组完整率、quote 可核率、位置口径合规率、别名合并引文可核率、跨篇隔离违规数、内核 error 数、查询带证据率），输出可直接复核的对照表；`verify_result.py --tamper-test` 用六类篡改回归证明内核不被绕过。主观质量（关系是否真正成立、合并是否恰当）不入机器分，留待人工盲评。

## 2. 目录结构

```
05_阅读15_文献知识图谱构建/
├── SKILL.md                  技能本体（触发/不触发 + 13 条硬规则 + 5 步工作流 + schema + 异常）
├── FIELD_DICT.md             字段字典与判定口径
├── rules/
│   ├── graph_kernel.yaml     证据绑定/位置口径/跨篇隔离/查询/增量判据
│   ├── alias_merge.yaml      别名合并依据与同名 distinct 判据
│   ├── relation_vocab.yaml   关系与证据类型受控词表、方向固定
│   └── self_check.yaml       交付前 14 项自检
├── scripts/                  全部仅用 Python 标准库
│   ├── inspect_case.py       摸底：JATS 锚点/来源清单/根归属/抽取提示
│   ├── check_graph.py        内核判定（GET 校验与报告）
│   ├── verify_result.py      校验入口 + --tamper-test 六类篡改回归
│   └── compare.py            同口径对照，数字真算
├── examples/                 全部 EXAMPLE-ONLY，严禁提交
│   ├── sample_case.json      两篇独立论文的合成案例（corpus_manifest + 主/次材料）
│   ├── sample_task.md        示例任务
│   ├── sample_result.json    合规示例结果（PASS 基准）
│   ├── baseline_result.json  基础 Agent 失败模式示例
│   └── queries.jsonl         合成查询模板
├── environment/resources.yaml
├── GITHUB_URL.txt            本题公开链接（已填）
├── CHANGELOG.md
└── README.md
```

## 3. 依赖与运行

- 语言：Python 3.8+；**无第三方依赖、不联网、不调 API**。
- 验证用解释器：`C:/Users/35516/.workbuddy/binaries/python/versions/3.13.12/python.exe`。
- 官方运行时：输入 `/input/case.json` + `task.md`，工作区 `/app/work`，交付 `/app/output/result.json`。
- 资源入口：`environment/resources.yaml`（bundled 路径相对该文件所在目录）。

```bash
PY=python3
D=/path/to/05_阅读15_文献知识图谱构建

# Step 0 摸底
$PY "$D/scripts/inspect_case.py" --case /input/case.json --out /app/work

# Step 3 内核校验 + 结果校验
$PY "$D/scripts/check_graph.py" --result /app/output/result.json --case /input/case.json --out /app/output/verification.json
$PY "$D/scripts/verify_result.py" --result /app/output/result.json --case /input/case.json --out /app/output/verification.json

# 六类篡改回归（合成基准，须 6/6）
$PY "$D/scripts/verify_result.py" --result "$D/examples/sample_result.json" --case "$D/examples/sample_case.json" --tamper-test

# 对照（数字必须真跑）
$PY "$D/scripts/compare.py" --baseline BASELINE.json --skill /app/output/result.json --case /input/case.json --out /app/output/comparison.md
```

## 4. 关键约定

1. **两篇独立论文**：`corpus-manifest.json` 列各 DOI/作者/来源哈希/许可证；`primary-material.json` 是第一篇，`secondary-material.json` 是新增第二篇；`material.json` 为汇总索引。脚本对 `corpus_manifest`/`corpus-manifest` 与 `primary_material`/`primary-material` 两种键名均兼容，段落正文字段兼容 `text`/`content`/`body`。
2. **根归属**：根 DOI/title/authors 只属第一篇，以 `role=primary` 的 `source_id` 为准，不得套到第二篇。
3. **位置口径**：只用材料真实 JATS `paragraph_id`；本包无 PDF 页码，禁止自建 `p1`/`第1页` 当定位。判据只对「不在材料真实锚点表中」的 ID 触发，材料真实 JATS ID 恰好形如 `p1` 时不误伤。
4. **证据绑定**：每个实质节点/边都要 `source_id + paragraph_id + quote`，且 quote 能在对应段落原文中核到连续片段。
5. **别名与同名**：合并须有 `merge_basis`（同 DOI / 全称缩写 / 作者自述同一对象）；同名但样品、模型实例或数据集不同，标 `distinct`，不强迫合并。
6. **跨篇隔离**：不同 `source_id` 的条件、样本、数值不合成一个结论；同篇多种文件格式不算跨篇证据。
7. **关系**：只取受控词表，方向固定 `forward`；共现/综述转述/推测不得当直接证据。
8. **查询**：≥3 个真实查询，给结果子图与逐条证据；查不到写「无法确定」。
9. **增量**：新论文加入保留既有节点编号，新增/合并/冲突有记录。
10. **ASCII 直引号**：代码、JSON、YAML 用 ASCII 直引号；中文文档可用中文标点。

## 5. 输出

`/app/output/result.json` 含 `case_id` 与 `output_contract` 全部字段；核心为 `sources`/`root_metadata`/`root_attribution`/`nodes`/`edges`/`merge_decisions`/`queries`/`incremental_update`/`uncertainty`。字段定义见 `FIELD_DICT.md`，schema 见 `SKILL.md` 第 4 节。附加 `verification.json`（verdict/errors/warnings/stats）与 `comparison.md`（真算对照表）。

## 6. 实测记录

### 6.1 合成自测（`examples/`，仅证明脚本可用，数字严禁进入提交材料）

用 `examples/sample_case.json`（两篇虚构论文，7 个 JATS 段落、2 个来源）实跑：

- 摸底：7 个段落锚点全部识别为真实 JATS ID（`synthetic=false`），来源 2 个，根归属 `SRC-A`，contract 10 键。
- 结果校验：`PASS | errors=0 warnings=0`；节点 16、边 6、查询 4。
- **六类篡改全部抓到（6/6）**：
  1. 节点/边缺 `source_id`/`paragraph_id`/`quote` → errors=7
  2. 自建 `p1`/`第1页` 当定位 → errors=2（判据只对不在材料真实锚点表中的 ID 触发；材料真实 JATS ID 形如 `p1` 不算自建）
  3. 同名不同对象被误合并 → errors=3（same_doi 依据不成立）
  4. 跨篇数值合成一个结论 → errors=1（derived_from 跨 SRC-A/SRC-B）
  5. quote 在锚点核不到 → errors=1
  6. 根 DOI 套到第二篇 → errors=3
- 基线示例跑 `verify_result.py`：`FAIL | errors=14 warnings=1`，退出码 1（预期）。
- `compare.py` 真算（**合成数字，不可提交**）：证据三元组完整率 71.4%→100.0%，quote 可核率 42.9%→100.0%，位置口径合规率 71.4%→100.0%，内核 error 数 14→0，跨篇隔离违规数 4→0，查询带证据率 0.0%→100.0%。

> 开发中修正：`compare.py` 的「别名合并引文可核率」最初只查 `merge_basis.kind` 与 quote 非空，未核引文是否在锚点；已改为核引文，并把表头改为「引文可核率」，避免把「依据语义成立」与「引文可核」混为一谈。

### 6.2 真实两篇成对自测（开发目录，数字由脚本真算）

两篇独立、真实、开放论文：Wu 等 2023（`10.1016/j.socscimed.2023.115695`）与 Xu 等 2021（`10.3389/fpubh.2021.779720`，CC BY 4.0），共 14 个 JATS 段落锚点。自测材料在开发目录 `开发自测/阅读15/成对试跑/`，**不随作品提交**；正式案例由平台提供。

| 条件 | 校验 | 规模 |
|---|---|---|
| 基础 Agent（无 Skill） | `FAIL | errors=437 warnings=13` | 63 节点 / 64 边 / 7 查询 |
| 加载 Skill | `PASS | errors=0 warnings=0` | 40 节点 / 29 边 / 6 查询 |

`compare.py` 真算：

| 指标 | 基础 Agent | 加载 Skill | 差值 |
|---|---:|---:|---:|
| 证据三元组完整率(%) | 44.9 | 100.0 | +55.1 |
| quote 可核率(%) | 44.9 | 100.0 | +55.1 |
| 别名合并引文可核率(%) | 0.0 | 100.0 | +100.0 |
| 关系词表合规率(%) | 0.0 | 100.0 | +100.0 |
| 同名不同对象 distinct 记录数 | 0 | 1 | +1 |
| 跨篇隔离违规数 | 3 | 0 | -3 |
| 内核 error 数 | 437 | 0 | -437 |

耗时（单次观察，待 trace/回执佐证）：基础 Agent 245 s、人工核对 20 分钟；加载 Skill 327 s、人工核对 5 分钟。Agent 端 +82 s，人工端 -15 分钟（-75%），合计省约 13.6 分钟/案例。

> 口径：位置口径合规率与查询带证据率两项因基线大量缺 `paragraph_id` 而趋近 100%，不代表基线正确；真实差距以证据三元组完整率、quote 可核率、内核 error 数为准。效率增益的落点是「人工返工与校对时间下降」，不是 Agent 更快；单次观察不据以估算稳定速度增益。

## 7. 限制

- 已用两篇真实开放论文做过一次成对自测（见 6.2），但官方三个固定案例与重复评测仍由平台提供；本包不携带正式案例、白板或预生成正式结果。
- 官方隐藏 `case.json` 字段未公开，脚本对段落/来源结构做递归容错识别，真实结构可能需微调。
- 不解析图像像素、补充附件与底层临床/实验数据，不推断其中数值。
- 同名判定依赖 `identity`（dataset/sample/model/condition）；材料未给出时只能记为候选，不能断言同一对象。
- 公开链接见 `GITHUB_URL.txt`；提交前用未登录浏览器确认可见（+5 分才有效）。

## 8. 待办（真活，不属于骨架）

1. 真实成对自测已完成（见 6.2）；补三次重复运行与计时回执，把单次观察升级为可复核的效率证据。
2. 按官方 `case.json` 结构微调解析字段。
3. 用未登录浏览器确认 `GITHUB_URL.txt` 中的作品链接可见（+5 分才有效）。
4. 按 rubric 逐项自查补分；改动写进 `CHANGELOG.md`。
5. 提交前预检并显式 `--trace` 指向本次原生日志；不虚构分数。

## 9. 红线

1. 不提交预制答案、白板或预生成正式结果。
2. `examples/` 合成数字一个都不能搬进提交材料；README 实测数字必须标注「合成、不可提交」。
3. 不自建页码；证据定位只用材料真实 JATS ID。
4. 同名不同对象不强制合并；跨篇条件/样本/数值不合成一个结论；根 DOI/title/authors 只属第一篇。
5. 仅标准库、不联网、不调 API；不伪造日志/trace/分数。
6. 一个 Agent 会话 = 一道题 = 一份原生 trace 日志。