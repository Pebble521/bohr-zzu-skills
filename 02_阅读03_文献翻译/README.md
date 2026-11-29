# 证据锁定式文献翻译（evidence-locked-bilingual-translation）

面向玻尔高校挑战赛「阅读03｜文献翻译」（题目 ID `product-arena-01-5a9928c1`）的 Skill 作品。

## 1. 它解决什么

真实科研论文翻译的四个高频失分点，且每个都用脚本变成可核验动作：

- **术语稳**：术语表全篇锁定，脚本反查同一术语是否出现第二个译名；
- **段落全**：段号与原文锚点一一对应，脚本判漏段、重段、错序；
- **关系准**：数字、单位、公式、引用、否定、限定词抽成保真项逐项核对；
- **可核验**：每段带原文定位、证据引文与译法依据，译不准的明确标注。

翻译交付保留原文、译文、证据位置和未决问题。

## 2. 目录结构

```
阅读03_文献翻译/
├── SKILL.md                    技能本体（YAML frontmatter + 硬规则 + 工作流 + 输出 schema）
├── FIELD_DICT.md               字段字典（必填性、类型、判定口径）
├── README.md                   本文件
├── CHANGELOG.md                版本记录
├── GITHUB_URL.txt              GitHub 公开链接（+5 分，须填真实链接）
├── environment/
│   └── resources.yaml          资源入口声明
├── rules/
│   ├── terminology.yaml        术语锁定规则
│   ├── fidelity.yaml           保真抽取与核对规则
│   └── self_check.yaml         交付前 13 项自检
├── scripts/
│   ├── inspect_case.py         Step 0 摸底：抽锚点、候选术语、保真项
│   ├── build_glossary.py       Step 1 术语表自检
│   ├── verify_result.py        Step 3 结构与可核验性校验（核心）
│   └── compare.py              Step 4 公平对照表
└── examples/                   合成示例（严禁提交为正式答案）
    ├── sample_case.json
    ├── sample_task.md
    ├── sample_glossary.json
    ├── sample_result.json
    ├── baseline_result.json
    └── sample_bilingual.md
```

## 3. 依赖与安装

- Python 3.9+，**仅标准库**，无需 pip 安装，无网络依赖。
- 运行时不需要外部模型 API；翻译由加载本 Skill 的 Agent 在平台固定 Harness 内完成（预算 64 请求 / 900 秒 / 16384 tokens）。

## 4. 输入要求

- 官方输入：`/input/case.json` 与 `task.md`。资源入口 `environment/resources.yaml`。
- **以实际读到的文件为准，不根据领域标签假设内容**。
- 材料可能是 PDF 抽取文本、JATS/XML、Markdown 或纯 JSON 字段。脚本递归识别文本段落。
- `s1..sn` 是本次运行内部锚点键。稳定的段号、区块 ID 或物理页位置留在 `locator`，缺定位的锚点标 `synthetic: true`。

## 5. 调用步骤（端到端）

```bash
# Step 0 摸底：解析输入，产出锚点与候选
python scripts/inspect_case.py --case /input/case.json --out /app/work
# 结果：/app/work/{anchors.json, candidates.json, manifest.md}

# Step 1 建术语表：人工/Agent 读 candidates.json 写 glossary.json，然后自检
python scripts/build_glossary.py --glossary /app/work/glossary.json \
    --anchors /app/work/anchors.json --out /app/work/glossary_check.json

# Step 2 逐段翻译：Agent 按 anchors.json 顺序翻译，写 /app/output/result.json
#       先存一份部分结果，再逐段补齐

# Step 3 校验：结构与可核验性
python scripts/verify_result.py --result /app/output/result.json \
    --anchors /app/work/anchors.json --case /input/case.json \
    --out /app/output/verification.json
# errors 非空必须修正；verdict=PASS 才允许标 status=success

# 开发对照：有两组同条件实跑结果时生成对照表
python scripts/compare.py --baseline /app/work/baseline.json \
    --skill /app/output/result.json --anchors /app/work/anchors.json --glossary /app/work/shared_glossary.json \
    --out /app/output/comparison.md
```

## 6. 关键约定

### 术语表格式
```json
{"term": "原文术语", "aliases": ["缩写/复数"], "translation": "唯一译名",
 "anchor_id": "s1", "decision_basis": "领域惯例|待人工确认", "source_id": "paperA"}
```
- 术语和别名各自只能指向一条主词条。存在同形异义时，选择可区分的展开词。
- 缩写与全称放进 `aliases` 绑定同一译名。
- `decision_basis` 写明用户术语表、定义、领域惯例或暂定理由，并在 `uncertainty` 记录需确认的语义问题。

### 段号约定
- `segments[*].order` 从 1 起严格递增，不跳号。
- `source_anchor` 与原文锚点一一对应，覆盖一次且仅一次。
- 重段、错序会报错；有漏段的结果须标部分完成并说明缺口。

### 未译标注规则
译不准、图片公式、扫描模糊、语言混杂的部分写 `untranslated`：`token` + `reason` + `action`（人工确认/需要OCR/需要原文），禁止按上下文猜数值。

### 保真项类型
`number` / `unit` / `formula` / `citation` / `negation` / `qualifier` / `figure_table`。标 `changed/missing/unclear` 必须写 note。

## 7. 输出

`/app/output/result.json` 必含 `case_id` 及官方 `output_contract` 的全部字段（做映射，不删官方字段）。建议另交 `bilingual.md`、`glossary.json`、`verification.json`、`change_log.md`。字段定义见 `FIELD_DICT.md`。

## 8. 限制

- 数字与单位检查覆盖常见书写形式；逐句复查段内遗漏、公式结构、未覆盖的单位、条件和指代。
- 候选术语与保真项由正则抽取，会有噪声；需人工/Agent 判断哪些是真术语、哪些要保留。
- 图片中的公式与表格无法读取时，只能标未译，不能推断数值。
- 隐藏案例的 `case.json` 具体字段未公开，脚本递归容错识别；拿到真实输入后可能需要微调解析规则。

## 9. 自测论文怎么选（真实增益验证用）

以三种不同输入排版或语言难点做开发自测：

1. 你自己的领域论文（卫生政策/住院费用类）——你一眼能看出术语与数字对错；
2. 一篇结构规整的英文 IMRaD 论文——考章节对齐与英文术语抽取；
3. 一篇含表格、公式、引用编号密集或排版不规整的论文——考保真核验与异常处理。

**红线**：这 3 篇不随作品提交（题面明确无须另交测试案例）；自测产出的 `result.json` 不能当作品交；合成示例里的数字一个都不能搬进正式材料。基础 Agent 和 Skill 使用同一组论文、冻结的公共术语表、输入锚点与预算。比较报告的保真处理率衡量登记覆盖，人工盲评检查公式与句义并记录耗时。零分母指标记为未测。

## 10. GitHub +5

在 `GITHUB_URL.txt` 第一行写公开仓库/目录链接，第二行可选写本次提交目录中的相对路径。提交前用**未登录**的浏览器窗口打开确认可见。


## 11. 本轮借鉴的公开 Skill

| GitHub Skill | 本题采用的做法 |
|---|---|
| [translate-paper-zh](https://github.com/vittta/translate-paper-zh/blob/main/references/manifest.md) | 对原文覆盖清单做版本绑定；按任务范围补录正文抽取遗漏的视觉文字。这里把原文范围指纹接到现有段落锚点，使用标准库运行。 |
| [academic-pdf-translation](https://github.com/ezra-y/academic-pdf-translation/blob/main/references/semantic-review.md) | 把否定、关联与因果、统计和量表等高风险句列为复核重点；译文和审阅意见分别记录。 |
| [scholarly-agent-skills 的 Academic Paper Translation](https://github.com/hideshi/scholarly-agent-skills/blob/main/skills/en/academic-paper-translation/SKILL.md) | 在关键歧义术语首次出现时按需保留原词，在术语表记录该论文中的语境。 |

确认锚点范围后，向摸底命令添加 `--freeze-scope /app/work/anchors.sha256`。校验时用 `--scope-lock /app/work/anchors.sha256` 比对。同一份锚点可复跑，改动了范围要另建版本并重新回看原件。候选清单中的 `review_queue` 供风险句复核。
