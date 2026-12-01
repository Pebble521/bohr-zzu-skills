#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""摸底输入案例：抽材料段、数值候选、配置/日志来源候选、六要素线索、合同键。

只读 case.json，不假设领域内容，不伪造页码。
输出：inspection.json / manifest.md
用法：python inspect_case.py --case C.json --out DIR
"""
import argparse
import json
import os
import re

TEXT_KEYS = ("text", "content", "body", "paragraph", "raw")
ID_KEYS = ("section_id", "paragraph_id", "block_id", "anchor_id", "id", "page")
ELEMENT_HINTS = {
    "steps": ["步骤", "流程", "操作", "step", "procedure", "pipeline"],
    "setup": ["设置", "硬件", "软件", "环境", "训练", "验证", "测试", "重复", "setup", "hardware", "software"],
    "parameters": ["参数", "配置", "学习率", "批大小", "参数表", "parameter", "config", "learning_rate", "batch_size", "seed"],
    "dataset": ["数据集", "队列", "划分", "版本", "训练集", "验证集", "测试集", "dataset", "split", "version"],
    "baseline": ["基线", "对照", "同预算", "统计", "paired", "baseline", "t-test"],
    "reproducibility": ["复现", "随机种子", "命令", "代码版本", "commit", "reproduce", "random seed", "command"],
}
CITATION_RE = re.compile(r"\[\s*\d+(?:\s*[,，\-]\s*\d+)*\s*\]|［\s*\d+(?:\s*[,，\-]\s*\d+)*\s*］")
FIGTAB_RE = re.compile(r"(?:图|表|Figures?|Fig\.?|Tables?)\s*\d+", re.I)
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*%?")


def numbers(text):
    s = CITATION_RE.sub(" ", text or "")
    s = FIGTAB_RE.sub(" ", s)
    return sorted(set(re.sub(r"\s+", "", m.group(0)) for m in NUM_RE.finditer(s)))


def collect_sections(node, path, out):
    if isinstance(node, list):
        for i, v in enumerate(node):
            collect_sections(v, "{}.{}".format(path, i), out)
        return
    if not isinstance(node, dict):
        return
    sid = None
    for k in ID_KEYS:
        if k in node and node[k] not in (None, ""):
            sid = "{}={}".format(k, node[k])
            break
    texts = [node[k] for k in TEXT_KEYS if isinstance(node.get(k), str) and node[k].strip()]
    if texts:
        out.append({
            "locator": sid or "path={}".format(path.strip(".")),
            "synthetic_id": sid is None,
            "text": "\n".join(texts),
        })
        return
    for k, v in node.items():
        if k in ("output_contract", "config", "log"):
            continue
        collect_sections(v, "{}.{}".format(path, k), out)


def collect_key_values(node, keys, out, path="root"):
    if isinstance(node, list):
        for i, v in enumerate(node):
            collect_key_values(v, keys, out, "{}.{}".format(path, i))
        return
    if not isinstance(node, dict):
        return
    hit = {k: node[k] for k in keys if k in node and node[k] not in (None, "", [], {})}
    if len(hit) >= 2:
        hit["_path"] = path
        out.append(hit)
    for k, v in node.items():
        collect_key_values(v, keys, out, "{}.{}".format(path, k))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    with open(args.case, encoding="utf-8") as f:
        case = json.load(f)

    sections = []
    collect_sections(case, "root", sections)

    coverage = {}
    for e, hints in ELEMENT_HINTS.items():
        hits = []
        for i, sec in enumerate(sections):
            low = sec["text"].lower()
            matched = [h for h in hints if h.lower() in low]
            if matched:
                hits.append({"section": i, "locator": sec["locator"], "hints": matched})
        coverage[e] = hits

    params = []
    collect_key_values(case.get("config") or {}, ("learning_rate", "batch_size", "epochs", "seed", "momentum"), params, "config")
    collect_key_values(case.get("log") or {}, ("learning_rate", "batch_size", "epochs", "seed", "baseline_accuracy"), params, "log")

    detail = []
    for i, sec in enumerate(sections):
        detail.append({
            "section": i,
            "locator": sec["locator"],
            "synthetic_id": sec["synthetic_id"],
            "char_count": len(sec["text"]),
            "numbers": numbers(sec["text"]),
            "element_hints": [e for e, hits in coverage.items() if any(h["section"] == i for h in hits)],
        })

    contract = case.get("output_contract") or {}
    if isinstance(contract, dict):
        contract_keys = contract.get("required") if isinstance(contract.get("required"), list) else [
            k for k in contract if k not in ("required", "optional")]
    elif isinstance(contract, list):
        contract_keys = contract
    else:
        contract_keys = []
    contract_keys = contract_keys or []

    inspection = {
        "case_id": case.get("case_id"),
        "section_count": len(sections),
        "sections": detail,
        "element_coverage": {e: len(h) for e, h in coverage.items()},
        "source_candidates": params,
        "output_contract_keys": contract_keys,
        "note": "EXAMPLE-ONLY 合成示例；定位只用材料真实 ID，临时键 synthetic_id=true 须在 uncertainty 标注",
    }
    with open(os.path.join(args.out, "inspection.json"), "w", encoding="utf-8") as f:
        json.dump(inspection, f, ensure_ascii=False, indent=2)

    lines = [
        "# 案例摸底清单",
        "",
        "- case_id: `{}`".format(case.get("case_id")),
        "- 材料段数: {}".format(len(sections)),
        "- 来源候选: {}".format(len(params)),
        "- output_contract 键: {}".format(", ".join(contract_keys) if contract_keys else "（未声明）"),
        "",
        "## 六要素线索覆盖（命中段数）",
        "",
    ]
    for e in ELEMENT_HINTS:
        lines.append("- {}: {}".format(e, coverage[e]))
    lines += ["", "## 材料段", ""]
    for d in detail:
        lines.append("- [{}] {} | {}字符 | 数字={} | 线索={}".format(
            d["section"], d["locator"], d["char_count"],
            ",".join(d["numbers"][:8]) or "无", ",".join(d["element_hints"]) or "无"))
    lines += ["", "> 合成示例，严禁作为正式案例提交。", ""]
    with open(os.path.join(args.out, "manifest.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("inspect: sections={} sources={} contract_keys={}".format(
        len(sections), len(params), len(contract_keys)))
    return 0


if __name__ == "__main__":
    main()
