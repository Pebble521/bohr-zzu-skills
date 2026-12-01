---
name: evidence-anchored-paper-notes
description: 为科研论文生成按原文章节组织的结构化笔记和论文卡片，提取研究问题、数据、方法条件、结果、结论、局限及适用前提，并为关键论断绑定可核对的原文证据。适用于给定论文、论文片段或多篇文献的总结、比较和笔记整理。
---

# 阅读10｜文献总结与结构化笔记

把实际提供的论文材料整理成可继续阅读、写作和比较的笔记。任务给定的论文、章节范围、语言与输出合同优先。

## 1. 确认输入和证据范围

1. 读取 /input/case.json 和同目录 task.md，确认任务范围、输出合同以及实际提供的原文和附件。只有摘要或节选时，记录可读范围和缺失章节。
2. 从本 Skill 目录运行 `python scripts/inspect_case.py --case /input/case.json --out /app/work`。实际附件为 JATS/XML、Markdown 或纯文本时，每篇追加 `--material SOURCE_ID=文件路径`。PDF 有可用 pypdf 时也可用此选项，输出的 pdf_page 是文件物理页。不要把物理页号写成印刷页码。
3. 打开 `/app/work/manifest.md` 和 `anchors.json`，确认索引实际覆盖所需材料。遇到双栏、图片表格、OCR 或加密，先用可用的宿主工具复核原页。必要时，把核实过的正文或 OCR 文字按实际阅读顺序整理到 /app/work 下的工作 JSON，沿用 case_id，用 materials[].paragraphs[] 提供 text、实际 section 和 locator，再运行同一脚本。能处理的材料继续记录，缺口写入 uncertainty。
4. 引用可定位的原段、表行、图注或章节。JATS 有章节 ID 时保留它与直属段落序号。仅有临时锚点时，明确临时 ID 与原件位置的区别。

## 2. 写出可复用的论文笔记

- **章节笔记**按原文标题、层级和顺序组织。摘要用于定位主张，作者的主要发现用正文结果或图表核对，结论和局限用实际章节补全。短通讯或方法论文沿用原有编号或标题；节选中未出现的章节按缺项处理。
- **论文卡片**覆盖 research_question、data、method_conditions、findings、limitations、preconditions。数据写来源、规模、范围和版本；方法写关键设置、对照或假设；发现写样本、单位、效应量、区间及适用范围；把作者明确报告的局限与结论依赖的前提分别记录。未报告写 null 或空数组，并在 uncertainty 中标明字段和原因。核心结论放在对应的章节笔记和 claims。
- **知识点和论断**按术语、变量、方法和可判断真假的主张拆分。使用同一来源可核实的定义做别名归并。对多篇论文分别记录样本、参数与结论。任务要求每篇卡片时，用 paper_cards 为各篇分列并带 source_id，再按官方合同映射；若合同另要求单数 paper_card，则其中只写一篇指定的主文献。
- **统计与证据边界**区分描述性结果、模型估计和作者解释。表、正文、摘要表述有出入时分别定位并说明差异。每条关键笔记带 source_id、anchor_id、location 和连续短引 quote。支撑内容用 role=supports，辅助语境用 role=context；每个实质条目至少带一条支撑。strength=direct 表示原文直接报告，strength=inferred 必须写 reason，解释从原文如何推出该笔记。

## 3. 核验与交付

- 先保存可核验的部分结果，再按证据逐项补齐。将正式结果写入 `/app/output/result.json`，保留输入 case_id、官方 output_contract 的字段、状态与交接信息。可写 `notes.md` 供阅读，内容与正式结果一致。
- 运行 `python scripts/verify_result.py --case /input/case.json --anchors /app/work/anchors.json --result /app/output/result.json --out /app/output/verification.json`。若官方字段和内部模板不同，`--result` 指向 /app/work 内部结果，再加 `--official-result /app/output/result.json` 检查映射后的必填字段，并按官方合同核对字段类型、值域和内容等价性。
- 校验通过后还须回读短引上下文。确认数字、对象、比较条件和适用范围均被证据支持。对于读取失败或缺少实质材料的结果，用 status_reason 和 uncertainty 说明受影响的章节或字段。有可核内容但缺必需部分用 partial；没有足够材料判断用 cannot_determine；权限限制无法继续用 refused。只在完成指定范围且证据齐全时用 success。
- 字段与示例见 [FIELD_DICT.md](FIELD_DICT.md) 和 [README.md](README.md)。对照实验只在开发时用实际成对结果运行；正式案例和白板由平台负责。
