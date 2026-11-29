#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""断言粒度判据：检测一条断言是否单一可验证。

判据来自 rules/granularity.yaml：
- 并列/转折/条件连接词连接两个独立事实 → needs_split
- 因果/条件标记堆叠 → needs_split
- 多数值端点 / 多主体 / 多结局 → 提示拆分
不做语义判断，只给可复现的客观信号；使用者据此回原文重拆。
"""
import argparse
import json
import os
import re

EN_CONNECTIVES = ["and", "but", "however", "whereas", "while", "moreover", "furthermore", "additionally"]
ZH_CONNECTIVES = ["并且", "而且", "但是", "然而", "同时", "此外", "以及"]
STACK_MARKERS = ["because", "therefore", "thus", "since", "due to", "led to", "resulting in", "associated with",
                 "因为", "因此", "由于", "导致", "从而"]
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*%?")
MAX_CHARS = 160
MAX_NUMS = 2

# 例外：单一统计估计内部的连接/数字不算拆分信号
STAT_BLOCK_RE = re.compile(
    r"(HR|OR|RR|CI|95%|P\s*[=<>]|mean|SD|median|IQR)\b[^;。；]{0,80}", re.I)


def masked(text):
    """把统计估计块替换成占位，避免误报。"""
    return STAT_BLOCK_RE.sub(lambda m: " " * len(m.group(0)), text)


def check_one(a):
    text = a.get("text") or ""
    m = masked(text)
    low = m.lower()
    flags = []
    reasons = []

    hits = [w for w in EN_CONNECTIVES if re.search(r"\b{}\b".format(re.escape(w)), low)]
    hits += [w for w in ZH_CONNECTIVES if w in m]
    if hits:
        flags.append("needs_split")
        reasons.append("连接词: {}".format(", ".join(hits)))

    stack = [w for w in STACK_MARKERS if (re.search(r"\b{}\b".format(re.escape(w)), low) if re.match(r"[a-z]", w) else w in m)]
    if len(stack) >= 2:
        flags.append("needs_split")
        reasons.append("条件/因果堆叠: {}".format(", ".join(stack)))

    nums = NUM_RE.findall(m)
    uniq = sorted(set(x.strip() for x in nums))
    if len(uniq) > MAX_NUMS:
        flags.append("needs_split")
        reasons.append("数值端点过多: {}".format(", ".join(uniq[:6])))

    if len(text) > MAX_CHARS:
        flags.append("long_assertion")
        reasons.append("长度 {} > {}".format(len(text), MAX_CHARS))

    subj = a.get("subject") or ""
    obj = a.get("object") or ""
    qual = a.get("qualifier") or {}
    if not any(v not in (None, "") for v in qual.values()):
        flags.append("overbroad")
        reasons.append("qualifier 全空，限定语可能丢失")

    if not subj or not obj:
        flags.append("incomplete_triple")
        reasons.append("subject/object 为空")

    return {
        "assertion_id": a.get("assertion_id"),
        "flags": flags,
        "reasons": reasons,
        "connectives": hits,
        "numbers": uniq,
        "char_count": len(text),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True, help="含 assertions 数组的 JSON（工作结果或正式结果）")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.result, encoding="utf-8") as f:
        data = json.load(f)
    assertions = data.get("assertions") if isinstance(data, dict) else data
    assertions = assertions or []

    checks = [check_one(a) for a in assertions]
    needs_split = [c for c in checks if "needs_split" in c["flags"]]
    report = {
        "assertion_count": len(assertions),
        "needs_split_count": len(needs_split),
        "overbroad_count": sum(1 for c in checks if "overbroad" in c["flags"]),
        "checks": checks,
        "verdict": "PASS" if not needs_split else "FAIL",
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("granularity: {} assertions, needs_split={}, verdict={}".format(
        len(assertions), len(needs_split), report["verdict"]))
    for c in needs_split[:5]:
        print("  - {}: {}".format(c["assertion_id"], "; ".join(c["reasons"])))


if __name__ == "__main__":
    main()
