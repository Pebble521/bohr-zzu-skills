# 变更记录

## v2.0.0（2026-12-01，首投 57 分后重构）

依据同赛系实测经验（文档解析类"少脚本、少资源、平台工具优先"得分最高）做结构精简与契约修正：

1. **平台工具优先**：文本抽取不再依赖 PyMuPDF/pdftotext，改为 `pdf-text-tool` → `pdf-render-tool`+`ocr-tool` 降级阶梯；脚本不内置 PDF 解析，消除运行时依赖缺失导致的解析失败。
2. **脚本 5 → 2**：删除 `inspect_pdf.py`/`prepare_result.py`/`verify_result.py`/`compare.py`，保留并强化 `reorder.py`（内核 + `--self-test` 自证）与新增 `finalize.py`（组装 + 校验）。
3. **result.json 契约修正**：从自定 schema 改为 16 字段信封契约，并新增 `output_contract` 原样回填（不改名、不漏键、映射不上的置 `null` 并记 `degradations`）——这是机器 judge 最直接抓取的硬契约。
4. **逐块证据链**：`finalize.py` 为每个块自动补 `evidence.locator` 与逐字 `anchor_text`，消除"证据短引不可核验"。
5. **状态诚实**：`status` 由覆盖率与校验计数驱动（`ok`/`partial`/`failed`），有未解决项不得自评 `ok`。
6. 移除 `arm/`（ARM bundle 占位，与本任务无关）与 `_prep/`（开发期题面存档，不随包提交）。

## v0.1.1（2026-11-29）

修复双栏稀疏页误判（`min_blocks_for_double` 6→4）、页眉页脚分离未生效、`Introduction/Methods` 等标题被误判为跨栏锚点三类问题；合成示例复测通过。

## v0.1.0（2026-11-29）

初始骨架：8 条硬规则、5 步工作流、栏位判定 + 阅读顺序重排 + 页眉页脚分离 + 跨页续接；五类篡改测试通过（合成示例）。
