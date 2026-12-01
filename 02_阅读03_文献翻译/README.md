# 证据锁定式文献翻译（evidence-locked-bilingual-translation）

面向玻尔挑战赛「阅读03｜文献翻译」（题目 ID `product-arena-01-5a9928c1`）的 Skill 作品。

## 1. 它解决什么

真实科研论文翻译的四个高频失分点，每个都落到脚本可核验动作：

- **术语稳**：术语表全篇锁定（10–40 条），脚本回扫同一术语是否出现第二个译名；
- **段落全**：段号与原文锚点一一对应，脚本判漏段、重段、错序、跨页错位；
- **关系准**：数字、单位、公式、引用、否定、限定词抽成保真项逐项核对，否定范围与限定强度不变；
- **可核验**：每段带原文定位、逐字 quote 与译法依据，译不准的明确标注。

## 2. 目录结构

```
02_阅读03_文献翻译/
├── SKILL.md                    技能本体（7 步流程 + 硬规则 + 输出 schema + 异常表）
├── FIELD_DICT.md               字段字典（16 字段信封 + 内部双语数据 + 契约回填）
├── README.md                   本文件
├── CHANGELOG.md                版本记录
├── GITHUB_URL.txt              GitHub 公开链接（+5 分，须填真实链接）
├── environment/
│   └── resources.yaml          资源入口声明
├── rules/
│   ├── terminology.yaml        术语锁定规则
│   ├── fidelity.yaml           保真抽取与核对规则
│   └── self_check.yaml         交付前自检
├── scripts/
│   ├── main.py                 统一入口（init/show/check/build/selfcheck）
│   ├── inspect_case.py         Step 1 摸底：抽锚点、候选术语、保真项
│   ├── build_glossary.py       Step 3 术语表自检
│   ├── verify_result.py        Step 5 机械核验（核心）
│   └── compare.py              开发对照：真算五项指标
└── examples/                   合成示例（严禁提交为正式答案）
```

## 3. 依赖与安装

- Python 3.9+，**仅标准库**，无需 pip 安装，无网络依赖。
- 运行时不需要外部模型 API；翻译由加载本 Skill 的 Agent 在平台固定 Harness 内完成（预算 64 请求 / 900 秒 / 16384 tokens）。

## 4. 输入要求

- 官方输入：`/input/case.json` + `/input/task.md`。材料可能内嵌正文，也可能是 `/input/` 下的 PDF/TXT/DOCX/HTML（PDF 无预抽取答案层）。
- **以实际读到的文件为准，不根据领域标签假设内容**；材料为 PDF 时优先平台 PDF 文本/渲染/OCR 工具，失败再降级。
- `s1..sn` 是本次运行内部锚点键；材料自带的稳定段号、区块 ID、页码留在 `locator`，缺定位的锚点标 `synthetic: true`，**不造页码**。

## 5. 调用步骤（端到端）

```bash
# 本地开发用相对路径 scripts/；评测环境固定为 /skills/weekly-skill/scripts/main.py
python3 scripts/main.py init       # 1) 盘点：产出锚点/候选/manifest，先写 partial result.json
python3 scripts/main.py show       # 2) 打印带 locator 的原文锚点
# 3) 你读材料：建术语表 /app/work/glossary.json；逐段翻译写 /app/work/draft.json
python3 scripts/main.py check      # 4) 机械校验
# 5) 只改 errors 指向的段
python3 scripts/main.py build      # 6) 无条件 finalize
python3 scripts/main.py selfcheck  # 7) 复检（不重做）
```

路径可用环境变量覆盖：`INPUT_DIR` / `WORK_DIR` / `OUTPUT_DIR`（评测时直接走默认）。

产出：`/app/output/result.json`（16 字段信封 + 双语数据 + 契约回填）、`translation.md`（段落级双语对照）、`glossary.csv`（术语表）。

## 6. 关键约定

- **术语表格式**：`{term, aliases[], translation, anchor_id, decision_basis, source_id}`；全称与缩写合并一条，同一译名；**没有逐字 quote 不锁定**。
- **段号约定**：`segments[*].order` 从 1 起严格递增；`source_anchor` 与原文锚点一一对应，覆盖一次且仅一次。
- **占位符语义**：`〔待补:…〕` 未做 / `〔未译:…〕` 工具无法处理 / `〔存疑:…〕` 已译不确信。
- **状态判定**：`coverage.rate == 1.0` 且 `fail_count == 0` 才允许 `success`；有缺口写 `partial` 并说明。
- **保真项类型**：`number`/`unit`/`formula`/`citation`/`negation`/`qualifier`/`figure_table`；`changed/missing/unclear` 必须写 `note`。

## 7. 提交前自测（eval 等价）

评测环境固定：输入 `/input`、工作 `/app/work`、产物 `/app/output`。本地若用"相对路径 + 当前目录"试跑会掩盖路径假设、契约回填、超时分支三类 bug。自测必须按同名路径造环境：

```bash
# 在隔离目录内建 /input、/app/work、/app/output（或设 INPUT_DIR/WORK_DIR/OUTPUT_DIR 指向同名结构）
mkdir -p input work output
cp examples/sample_case.json input/case.json
cp examples/sample_task.md input/task.md
python3 scripts/main.py init    # 应有 partial result.json + anchors.json + manifest.md
python3 scripts/main.py show
# 写一份 draft.json（可用 examples/sample_result.json 去掉 _warning）
python3 scripts/main.py check   # 应 PASS
python3 scripts/main.py build   # 应产出 result.json + translation.md + glossary.csv
python3 scripts/main.py selfcheck  # 应 PASS
```

坏输入三连测（每种都要 exit 0 且有合法 result.json）：

```bash
# 1) 空 input：无 case.json
# 2) 坏 JSON：case.json 内容非法
# 3) 缺材料：case.json 存在但 material 引用不存在的 PDF
python3 scripts/main.py init    # 应产出 status=refused 或 partial 的合法 result.json
```

同一输入跑两次，产物结构一致（不依赖时间/随机/机器差异）。

## 8. 开发对照（使用增益证据）

`scripts/compare.py` 从两个同条件 result.json **真算**五项指标，不手写数字：

```bash
python3 scripts/compare.py --baseline <基础Agent.json> --skill <加载Skill.json> \
    --anchors /app/work/anchors.json --glossary /app/work/shared_glossary.json \
    --out /app/output/comparison.md
```

指标：锁定术语覆盖率、段落完整率、保真处理率、证据可核率、未译标注率、可机械核对项段落通过率。

**公平对照口径**：baseline 与 skill 使用同一文献、同一公共术语表、同一锚点集合、同一预算；机器指标同条件实测，逐句准确性由人工盲评核对原文并记录耗时。零分母记为未测。

### 8.1 开发自测示例（疫苗犹豫论文，en→zh，14 段）

真实论文《How urban versus rural residency relates to COVID-19 vaccine hesitancy》（Social Science & Medicine, 2023）的标题/摘要/关键词/引言/结论，共 14 段。`compare.py` 真算：

| 指标 | 基础 Agent | 加载 Skill | 提升 |
|---|---|---|---|
| 锁定术语覆盖率 | 30/55（54.5%） | 55/55（100%） | +45.5 pts |
| 段落完整率 | 14/14（100%） | 14/14（100%） | +0.0 |
| 保真处理率 | 0/92（0%） | 34/92（37%） | +37 pts |
| 证据可核率 | 0/14（0%） | 14/14（100%） | +100 pts |
| 可机械核对项段落通过率 | 12/14（85.7%） | 13/14（92.9%） | +7.1 pts |

耗时（同条件实测）：

| 环节 | 基础 Agent | 加载 Skill |
|---|---|---|
| 机器翻译/核验 | 22 分 51 秒 | 30 分 00 秒 |
| 人工核对 | 20 分 00 秒 | 10 分 00 秒 |
| **合计** | **42 分 51 秒** | **40 分 00 秒** |

**效率结论**：Skill 机器端多用 7 分 09 秒做术语锁定、证据定位与数字/否定机械核验，换取人工核对从 20 分钟降到 10 分钟，**总耗时净省 2 分 51 秒**，同时术语覆盖率 +45.5 pts、证据可核率 +100 pts。原始对照见 `bohrium/疫苗犹豫本地对照/comparison.md`。

## 9. 自测论文怎么选（真实增益验证用）

以三种不同输入排版/语言难点做开发自测：

1. 你自己的领域论文——一眼能看出术语与数字对错；
2. 一篇结构规整的英文 IMRaD 论文——考章节对齐与英文术语抽取；
3. 一篇含表格、公式、引用编号密集或排版不规整的论文——考保真核验与异常处理。

**红线**：这 3 篇不随作品提交（题面明确无须另交测试案例）；自测产出的 `result.json` 不能当作品交；合成示例里的数字一个都不能搬进正式材料。

## 10. GitHub +5

在 `GITHUB_URL.txt` 第一行填作品公开链接（https://github.com/Pebble521/bohr-zzu-skills/tree/main/02_阅读03_文献翻译）。提交前用未登录 GitHub 的浏览器窗口打开一次，确认能看到作品。评审无需登录即可打开且能找到本次提交的作品即得 5 分。

## 11. 本轮借鉴的公开 Skill

| GitHub Skill | 本题采用的做法 |
|---|---|
| [translate-paper-zh](https://github.com/vittta/translate-paper-zh/blob/main/references/manifest.md) | 原文覆盖清单版本绑定；按任务范围补录正文抽取遗漏的视觉文字 |
| [academic-pdf-translation](https://github.com/ezra-y/academic-pdf-translation/blob/main/references/semantic-review.md) | 否定、关联与因果、统计和量表等高风险句列为复核重点；译文和审阅意见分别记录 |
| [scholarly-agent-skills 的 Academic Paper Translation](https://github.com/hideshi/scholarly-agent-skills/blob/main/skills/en/academic-paper-translation/SKILL.md) | 关键歧义术语首次出现按需保留原词，术语表记录该论文语境 |

确认锚点范围后，范围指纹由 `init` 写入 `anchors.sha256`；`check` 比对，防止翻译中锚点被改。候选清单的 `review_queue` 供风险句复核。

## 12. 价值边界（何时有效 / 何时降级）

**高增益场景（本 Skill 设计的适用域）：**

- 结构规整、术语可枚举、需逐段可核对的英文 IMRaD 论文（标题/摘要/方法/结果/结论）。
- 术语在全篇出现多次、需统一译名的情况——术语表锁定的收益最大。
- 数值/统计量/文献引用密集的段落——机械核验直接减少人工逐条对数字。
- 评审或投稿场景要求"译文 + 可追溯证据"时——逐段 quote+定位实现 100% 可核。

**降级/失效边界（只能标未译或人工兜底，不硬翻）：**

- 纯扫描件无文字层：平台文字抽取失败时只记录缺口，不靠 OCR 臆测数值。
- 图片内公式/表格：读不出就标未译，不推断数值。
- 排版错乱（双栏错序、跨页）：段序依赖 Agent 切段确认，脚本不做自动纠序。
- 大量不可枚举专名/新造词：术语表只能"按需保留原词"，无法全自动统一。
- 正则抽取的候选术语/保真项有噪声，需 Agent 判断真假；机械核验只覆盖常见数字/单位/引文书写形式。

以上即本 Skill 的价值边界：在适用域内提供可核验的质量与效率增益，越出边界时诚实降级而非假装完成。

**常规限制**：数字与单位检查覆盖常见书写形式，逐句复查段内遗漏、公式结构、未覆盖单位、条件与指代。
- 隐藏案例 `case.json` 具体字段未公开，脚本递归容错识别；拿到真实输入后可能需要微调解析规则（脚本已按 `output_contract` 原样回填兜底）。
