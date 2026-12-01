#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公平对照：同输入、同 case、同判据，计算基础 Agent 与 Skill Agent 的客观指标。

所有数字由 check_repro.run_checks 的 metrics 真算得出，不手写、不计算主观质量分。
用法：python compare.py --baseline B.json --skill S.json --case C.json --out comparison.md
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_repro import run_checks  # noqa: E402


def pct(a, b):
    return round(100.0 * a / b, 1) if b else 0.0


def collect(result, case):
    r = run_checks(result, case)
    m = r["metrics"]
    return {
        "errors": r["error_count"],
        "warnings": r["warning_count"],
        "elements_complete_pct": pct(m.get("elements_present", 0), 6),
        "param_sourced_pct": pct(m.get("param_sourced", 0), m.get("param_total", 0)),
        "narrative_trace_pct": 100.0 if m.get("narrative_trace") else 0.0,
        "material_trace_pct": 100.0 if m.get("param_material_trace") else 0.0,
        "dataset_version_ok_pct": 100.0 if m.get("dataset_version_ok") else 0.0,
        "baseline_comparable_pct": 100.0 if m.get("baseline_comparable") else 0.0,
        "repro_complete_pct": pct(m.get("repro_fields_present", 0), 5),
        "limitation_specific_pct": pct(m.get("limitations_specific", 0), m.get("limitations_total", 0)),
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

    b = collect(baseline, case)
    s = collect(skill, case)
    metrics = [
        ("六要素齐全率(%)", "elements_complete_pct"),
        ("参数溯源率(%)", "param_sourced_pct"),
        ("正文数值可回溯率(%)", "narrative_trace_pct"),
        ("参数值可在材料回溯率(%)", "material_trace_pct"),
        ("数据集版本明确率(%)", "dataset_version_ok_pct"),
        ("对照可比率(%)", "baseline_comparable_pct"),
        ("复现清单完整率(%)", "repro_complete_pct"),
        ("限制具体率(%)", "limitation_specific_pct"),
        ("内核 error 数", "errors"),
    ]
    lines = [
        "# 使用增益对照表｜写作09 方法与实验章节写作",
        "",
        "> 本表由 `compare.py` 调用 `check_repro.run_checks` 从两份真实运行结果直接计算。",
        "> 对照条件：同一案例输入、同一任务说明、同一内核判据、同一工具权限与预算。",
        "> **本表数字来自合成示例，仅证明脚本可算，严禁用于提交或代替平台白板。**",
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
        "- 六要素齐全率 = 六类要素实际存在且非空的类别数 / 6。",
        "- 参数溯源率 = source 类型合法且含文件+字段/行的参数数 / 参数总数。",
        "- 正文数值可回溯率：正文数值（剔除引用编号与图表编号后）全部可在原始材料中找到记 100，否则 0（不新增材料外事实）。",
        "- 参数值可在材料回溯率：参数值全部可在原始材料中找到记 100，否则 0。",
        "- 数据集版本明确率：版本具体且不含最新/近期/待定等含混词记 100，否则 0。",
        "- 对照可比率：基线对象/版本/同预算/指标/统计方式齐全且观测含至少两个数值记 100，否则 0。",
        "- 复现清单完整率 = 代码版本/环境/随机种子/命令/数据获取方式齐全项数 / 5。",
        "- 限制具体率 = 指向具体失效场景的条数 / 限制条数；套话式限制不计入。",
        "- 主观质量（是否真正写得全/准/着/住）不入本表，须人工盲评并记录。",
        "",
    ]
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("comparison written: elements {}%->{}%, param_sourced {}%->{}%, repro {}%->{}%".format(
        b["elements_complete_pct"], s["elements_complete_pct"],
        b["param_sourced_pct"], s["param_sourced_pct"],
        b["repro_complete_pct"], s["repro_complete_pct"]))
    return 0


if __name__ == "__main__":
    main()
