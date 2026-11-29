# ARM 兼容层占位（不伪造执行证据）

本题接口 `scoring.expected_artifacts` 列出了 ARM bundle 文件：`arm_manifest.json`、`src/reproduce.py`、`execution/run.log`、`execution/results/`、`characterization.json`、`trace/trace.jsonl`。

**本目录目前只作占位，不含任何伪造的执行日志、轨迹或 benchmark 分数。** 原因：

1. 本题主评分策略是 `llm_judge_topic_markdown`（按题面 rubric 打 Pass/Good/Excellent），Harbor Skill 契约才是主交付路径；
2. ARM bundle 的 `characterization.json` 评分靠"复现结果与论文报告数值的偏差"，与本题"把 PDF 解析成结构化结果"不是同一类任务，硬造数值就是编造 benchmark；
3. `trace/trace.jsonl` 必须是 Agent 真实运行的原生日志，只能由 `--trace` 指向真实会话产生，不能手写。

**如果平台最终确认按 ARM 打包**，需在真实运行后补齐：
- `src/reproduce.py`：真实可运行的复现/解析脚本；
- `execution/run.log`：真实运行日志（含 exit_code）；
- `characterization.json`：基于真实产物的对照，不编数值；
- `trace/trace.jsonl`：原生会话日志（用平台的 trace-record 生成）。

补齐前请先在飞书群确认评审到底按哪套约定。宁可少交一个文件，也不要交一份假的。
