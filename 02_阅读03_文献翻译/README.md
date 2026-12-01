# 阅读10｜文献总结与结构化笔记 · Skill 参赛包（骨架 v0.3）

> 状态：**可运行骨架**，不是成品。官方固定案例与 `output_contract` 在运行时才给出，本地只验证了脚本与字段写法。所有示例为合成数据，严禁提交。

## 1. 目录结构

```
SKILL.md                  技能本体（必须提交）
FIELD_DICT.md             字段字典
README.md                 本文件
CHANGELOG.md              改动记录
GITHUB_URL.txt            GitHub 公开链接占位（+5 分）
environment/
  resources.yaml            资源入口声明
rules/
  evidence_and_status.yaml  锚点格式、状态判据、禁止事项
  self_check.yaml           交付前 13 项自检
scripts/
  inspect_case.py           摸底：从 case.json 抽锚点
  verify_result.py          自检：证据/字段/状态校验
  compare.py                对照：基础 Agent vs Skill 指标表
examples/
  sample_case.json          合成输入
  sample_task.md            合成任务
  sample_result.json        合成结果（演示证据写法）
  sample_notes.md           合成人可读笔记
```

## 2. 三步跑通（本地自测）

```bash
# 0) 用合成案例验证脚本链路
python scripts/inspect_case.py --case examples/sample_case.json --out /tmp/work
python scripts/verify_result.py --result examples/sample_result.json \
    --anchors /tmp/work/anchors.json --case examples/sample_case.json \
    --out /tmp/work/verification.json
python scripts/compare.py --baseline examples/sample_result.json \
    --skill examples/sample_result.json --anchors /tmp/work/anchors.json \
    --out /tmp/work/comparison.md
```

预期：`verify_result.py` 返回 `PASS`；`comparison.md` 两个输入相同，所有指标一致（这正说明它不会凭空造增益）。

> Windows 下把 `/tmp/work` 换成任意本地目录即可。

## 3. 换到官方案例时要改什么

1. **不要改 `SKILL.md` 的硬规则**；只在 Step 0 读真实 `case.json` 与 `task.md`。
2. 若 `output_contract` 的字段名与本包不同：以官方字段为准，本包字段做映射，`verify_result.py --case` 会自动读取官方必填键并纳入检查。
3. 若官方锚点是 JATS `paragraph_id`：直接用，不要自建页码。
4. 若只有纯文本：脚本会生成 `synthetic:` 临时锚点，必须在 `uncertainty` 声明。
5. 真实提交时删除 `examples/` 或明确标注为示例，避免被误认为预制答案。

## 4. 评分点对应表（这份骨架为什么这么写）

| 评分维度 | 本包对应设计 |
|---|---|
| 实际效果 40 | 六块论文卡片 + 原文章节顺序 + 每条论断强制 evidence + quote 可核 |
| 使用增益 25 | `compare.py` 输出同输入对照表，指标真算，不手写 |
| 创新增益 15 | 锚点强校验、前提字段单列、跨文献防合并三条基线不具备的能力 |
| 可靠体验 10 | 状态枚举 + 异常处置表 + 容错解析 + 预算上限 |
| 生态贡献 10 | 字段字典、规则文件、示例、自检清单、可复用脚本 |

## 5. 已知限制（必须如实说明）

- 官方隐藏案例的 `case.json` 具体结构未公开；`inspect_case.py` 采用递归容错识别，**不能保证覆盖所有可能字段**。第一次拿到真实输入后要按实际结构调整解析规则，并在 `change_log.md` 记录。
- 本包只覆盖"结构化笔记"这一题，不含 PDF 解析、OCR、翻译；若官方案例给的是扫描件，本技能按 R7 返回 `cannot_determine`，不假装读懂。
- 合成示例的两篇论文是虚构的，不能用于评估真实增益；真实增益必须用真实论文跑出来（选文标准见第 6 节）。
- `compare.py` 只计算客观可核的指标；"质量增益"的主观部分仍需人工盲评，并在材料中说明评分人同口径。

## 6. 自测论文怎么选（开发用，不随作品提交）

题面明确说：参赛者**无须另交**测试案例、白板或预先生成的正式答案。这里的论文只是你自己开发和算增益用的自测集。

**不是随便类型都可以。** 题面「可靠体验 10 分」点名要考：不同论文类型、篇幅、重复运行下的稳定性，以及扫描件、加密或权限受限文档、双栏错序、图表公式缺失、超长文、非中文论文的识别与处置。选文要能考出这些，不要全挑同一类。

**篇数：3 篇起步，最多 5 篇。** 平台固定跑 3 个案例；「使用增益」又要求同论文集合、同解析方式、同预算的公平对照——baseline 与 Skill 必须跑同样的这 3 篇。超过 5 篇边际收益很低，且会挤占有限的开发时间。

| 序号 | 选什么 | 主要考什么 |
|---|---|---|
| 1 | 你自己领域的论文（如县域住院费用 / BSTVC） | 你一眼能看出对错；校准方法条件、局限、不确定性是否"留得住" |
| 2 | 一篇英文、结构规整的 IMRaD 论文 | 章节对齐"对得上"，以及非中文论文的处置 |
| 3 | 一篇结构不规整或短篇（综述 / 病例报告 / 短通讯 / 双栏错序 / 扫描件） | 异常识别，验证能否按 R7 返回 `cannot_determine` 而不是假装读懂 |
| 4—5（可选） | 超长文、表格公式密集或图表引用多的论文 | 长文截断、锚点粒度、图表引用回链 |

**两条红线：**
- 不要 3 篇全用同一领域同一写法的论文——同领域过拟合，平台换一篇就塌。
- 自测产出的 `result.json` / `notes.md` **不能当作品交**。题面禁止预制答案；自测材料只用于 README 里标明为"示例"的最小样例和方法说明。

**每篇怎么跑：** 同输入、同预算跑两遍（裸 Agent 与加载 Skill），记录锚点命中率、字段齐全率、人工返修条数、耗时四个数。跑不通就如实写 `cannot_determine`——这本身就是「可靠体验」的得分点。

## 7. 提交前清单

- [ ] `SKILL.md` frontmatter 合法（`name` / `description`）
- [ ] `/app/output/result.json` 含 `case_id` 与官方 `output_contract` 全部字段
- [ ] `verification.json` 无 error
- [ ] `notes.md` 与 `result.json` 章节顺序一致
- [ ] `comparison.md` 的指标来自真实运行
- [ ] 文件数 ≤50、总量 ≤2MB、无符号链接
- [ ] `GITHUB_URL.txt` 第一行是公开链接，未登录浏览器可打开
- [ ] 不含任何预制答案或正式案例结果

## 处理单独提供的附件

先阅读 task.md 确定实际文件及来源标识。对仅引用附件的 case.json，在原抽取命令加上 `--material SOURCE_ID=PATH`，每篇一项。JATS 保留实际段落或章节位置，Markdown 和纯文本使用文件行号。已安装 pypdf 时，PDF 可以按文件物理页抽取；复杂版面需核对文字顺序和原页。

输出合同与内部字段不同时，把内部工作结果放在工作目录，然后对 `verify_result.py` 传入 `--result`（内部结果）与 `--official-result`（最终结果）。核验器检查正式文件的字段存在及 case_id，另外按题目要求核对类型和内容。
