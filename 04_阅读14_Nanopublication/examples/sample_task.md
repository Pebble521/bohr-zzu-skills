# 示例任务（合成，严禁提交）

对 `case.json` 中 Results 与 Discussion 的结论：

1. 把每段拆成单一可验证的原子断言。
2. 为每条断言绑定最小充分证据片段，保留原段落 ID 定位。
3. 记录来源元数据，缺失字段写 `null`。
4. 按 `rules/relation_vocab.yaml` 选关系类型，观察性研究不得用 `CAUSES`。
5. 输出 `result.json`。

本任务仅用于演示接口与跑通脚本，不代表官方案例。
