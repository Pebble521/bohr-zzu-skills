#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公平对照：同输入、同锚点表、同口径下计算基础 Agent 与 Skill Agent 的可核指标。

数字全部由本脚本从运行结果计算，不手写、不估计主观质量分。
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_graph import RELATIONS, build_anchor_map, is_page_locator, norm  # noqa: E402

MERGE_KINDS = {"same_doi", "full_abbrev", "author_stated_same_object"}


def pct(num, den):
    return round(100.0 * num / den, 1) if den else 0.0


def stats(data, case, rep):
    nodes = data.get("nodes") or []
    edges = data.get("edges") or []
    anchors = build_anchor_map(case)
    items = [(n, "node") for n in nodes] + [(e, "edge") for e in edges]

    binding = sum(1 for it, _ in items
                  if it.get("source_id") and it.get("paragraph_id") and it.get("quote"))
    quote_hit = 0
    locator_ok = 0
    for it, _ in items:
        sid, pid, quote = it.get("source_id"), it.get("paragraph_id"), it.get("quote")
        if not is_page_locator(pid):
            locator_ok += 1
        text = anchors.get((str(sid), str(pid)))
        if sid and pid and quote and text is not None and norm(quote) in norm(text):
            quote_hit += 1

    alias_nodes = [n for n in nodes if n.get("canonical_id") and
                   str(n.get("canonical_id")) != str(n.get("node_id"))]
    alias_basis = 0
    for n in alias_nodes:
        mb = n.get("merge_basis") or {}
        text = anchors.get((str(mb.get("source_id")), str(mb.get("paragraph_id"))))
        if mb.get("kind") in MERGE_KINDS and text is not None and \
                mb.get("quote") and norm(mb["quote"]) in norm(text):
            alias_basis += 1

    rel_ok = sum(1 for e in edges if e.get("relation") in RELATIONS)
    decisions = data.get("merge_decisions") or []
    distinct_records = sum(1 for d in decisions if d.get("decision") == "distinct")
    cross_violations = sum(1 for e in rep["errors"] if "跨篇" in e or "同名不同对象" in e)

    queries = data.get("queries") or []
    query_with_evidence = sum(1 for q in queries if q.get("evidence") or q.get("status") == "no_result")

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "query_count": len(queries),
        "binding_complete_pct": pct(binding, len(items)),
        "quote_hit_pct": pct(quote_hit, len(items)),
        "locator_ok_pct": pct(locator_ok, len(items)),
        "alias_basis_pct": pct(alias_basis, len(alias_nodes)) if alias_nodes else 0.0,
        "relation_ok_pct": pct(rel_ok, len(edges)),
        "distinct_records": distinct_records,
        "cross_violations": cross_violations,
        "kernel_errors": rep["error_count"],
        "query_with_evidence_pct": pct(query_with_evidence, len(queries)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    with open(args.baseline, encoding="utf-8") as f:
        baseline = json.load(f)
    with open(args.skill, encoding="utf-8") as f:
        skill = json.load(f)
    with open(args.case, encoding="utf-8") as f:
        case = json.load(f)

    from check_graph import check
    b_rep = check(baseline, case)
    s_rep = check(skill, case)
    b = stats(baseline, case, b_rep)
    s = stats(skill, case, s_rep)

    metrics = [
        ("节点数", "node_count"),
        ("边数", "edge_count"),
        ("查询数", "query_count"),
        ("证据三元组完整率(%)", "binding_complete_pct"),
        ("quote 可核率(%)", "quote_hit_pct"),
        ("位置口径合规率(%)", "locator_ok_pct"),
        ("别名合并引文可核率(%)", "alias_basis_pct"),
        ("关系词表合规率(%)", "relation_ok_pct"),
        ("同名不同对象 distinct 记录数", "distinct_records"),
        ("跨篇隔离违规数", "cross_violations"),
        ("内核 error 数", "kernel_errors"),
        ("查询带证据率(%)", "query_with_evidence_pct"),
    ]
    lines = [
        "# 使用增益对照表（文献知识图谱构建）",
        "",
        "> 本表由 `compare.py` 从两份运行结果直接计算，数字非手写。",
        "> 对照条件：同一案例输入、同一段落锚点表、同一任务说明。",
        "> 注意：此处示例为合成材料，实测数字严禁进入提交材料。",
        "",
        "| 指标 | 基础 Agent | 加载 Skill | 差值 |",
        "|---|---:|---:|---:|",
    ]
    for label, key in metrics:
        bv, sv = b[key], s[key]
        diff = round(sv - bv, 1) if isinstance(sv, (int, float)) and isinstance(bv, (int, float)) else ""
        lines.append("| {} | {} | {} | {} |".format(label, bv, sv, diff))
    lines += [
        "",
        "## 口径说明",
        "",
        "- 证据三元组完整率：节点与边同时具备 source_id / paragraph_id / quote 的比例。",
        "- quote 可核率：quote 经空白归一后可在对应段落原文中核到连续片段的比例。",
        "- 位置口径合规率：定位不是自建页码（p1 / 第1页）的比例。",
        "- 别名合并引文可核率：存在 canonical 指向的节点中，merge_basis.kind 合法且引文可核的比例；合并依据是否语义成立另由内核 error 数与 distinct 记录数体现。",
        "- 跨篇隔离违规数与内核 error 数来自 `check_graph.check()` 的真实返回。",
        "- 主观质量（是否真正支撑、是否恰当合并）不计入本表，须人工盲评。",
        "",
    ]
    d = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(d, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("compare: binding {}% -> {}%, quote {}% -> {}, kernel_errors {} -> {}".format(
        b["binding_complete_pct"], s["binding_complete_pct"],
        b["quote_hit_pct"], s["quote_hit_pct"], b["kernel_errors"], s["kernel_errors"]))


if __name__ == "__main__":
    main()
