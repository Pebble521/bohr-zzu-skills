#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公平对照：同输入、同锚点表、同口径下比较基础 Agent 与 Skill Agent 结果。

计算客观可核指标，不计算主观"质量"分数；数字必须来自真实运行结果。
"""
import argparse
import json
import os
import re

RELATIONS = {"ASSERTS", "REPORTS", "MEASURES", "COMPARES", "ASSOCIATED_WITH", "LIMITS", "CONTRASTS", "CAUSES"}
NEG = re.compile(r"(无显著|没有显著|not significant|no significant|\bno\b|\bnot\b|无差异)", re.I)
NUM = re.compile(r"\d+(?:\.\d+)?\s*%?")


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def stats(data, anchors):
    assertions = (data.get("assertions") or []) if isinstance(data, dict) else []
    amap = {a["anchor_id"]: a for a in anchors}
    n = len(assertions)
    if not n:
        return {"count": 0, "avg_chars": 0, "atomic_pct": 0, "quote_hit_pct": 0,
                "relation_ok_pct": 0, "source_complete_pct": 0, "negation_align_pct": 0}

    atomic = 0
    quote_hit = 0
    rel_ok = 0
    src_ok = 0
    neg_align = 0
    chars = 0

    for a in assertions:
        text = a.get("text") or ""
        chars += len(text)
        # 原子性代理指标：不含并列/转折连接词且长度 <= 160
        simple = not re.search(r"\b(and|but|however|whereas|while|moreover|furthermore)\b", text, re.I) \
            and not re.search(r"(并且|但是|然而|以及|此外|同时)", text) and len(text) <= 160
        atomic += 1 if simple else 0

        ev = a.get("evidence") or {}
        quote = ev.get("quote") or ""
        anchor = amap.get(a.get("anchor_id"))
        if anchor and norm(quote) and norm(quote) in norm(anchor["text"]):
            quote_hit += 1

        if a.get("relation") in RELATIONS:
            rel_ok += 1

        ref = a.get("source_ref") or {}
        if all(ref.get(k) for k in ("paper_id", "authors", "year", "version")):
            src_ok += 1

        # 否定对齐（代理指标）
        a_neg = bool(NEG.search(text))
        e_neg = bool(NEG.search(quote))
        if a_neg == e_neg:
            neg_align += 1

    return {
        "count": n,
        "avg_chars": round(chars / n, 1),
        "atomic_pct": round(100 * atomic / n, 1),
        "quote_hit_pct": round(100 * quote_hit / n, 1),
        "relation_ok_pct": round(100 * rel_ok / n, 1),
        "source_complete_pct": round(100 * src_ok / n, 1),
        "negation_align_pct": round(100 * neg_align / n, 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--anchors", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.baseline, encoding="utf-8") as f:
        baseline = json.load(f)
    with open(args.skill, encoding="utf-8") as f:
        skill = json.load(f)
    with open(args.anchors, encoding="utf-8") as f:
        adata = json.load(f)
    anchors = adata.get("anchors", [])

    b = stats(baseline, anchors)
    s = stats(skill, anchors)
    metrics = [
        ("断言条数", "count"),
        ("平均断言字数", "avg_chars"),
        ("原子断言比例(%)", "atomic_pct"),
        ("证据可核率(%)", "quote_hit_pct"),
        ("关系词表合规率(%)", "relation_ok_pct"),
        ("来源元数据完整率(%)", "source_complete_pct"),
        ("否定方向一致率(%)", "negation_align_pct"),
    ]
    lines = [
        "# 使用增益对照表（Nanopublication）",
        "",
        "> 本表由 `compare.py` 从两份真实运行结果直接计算。",
        "> 对照条件：同一案例输入、同一锚点表、同一任务说明、同一工具权限与预算。",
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
        "- 原子性用连接词代理判据，不等于人工语义判断；最终以 `check_granularity.py` + 人工复核为准。",
        "- 证据可核率 = quote 在锚点原文中可作连续片段匹配的断言占比。",
        "- 来源完整率 = paper_id/authors/year/version 四项齐全的断言占比。",
        "- 主观质量（是否真正支撑、是否过宽）不计入本表，须人工盲评并记录。",
        "",
    ]
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("comparison written; quote_hit {}% -> {}%, atomic {}% -> {}%".format(
        b["quote_hit_pct"], s["quote_hit_pct"], b["atomic_pct"], s["atomic_pct"]))


if __name__ == "__main__":
    main()
