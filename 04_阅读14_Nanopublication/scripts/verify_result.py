#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结果校验：锚点可核、证据最小充分、方向一致、受控词表、来源链路、状态诚实。

不修改结果文件；输出 verification.json（verdict/errors/warnings）。
"""
import argparse
import json
import os
import re

RELATIONS = {"ASSERTS", "REPORTS", "MEASURES", "COMPARES", "ASSOCIATED_WITH", "LIMITS", "CONTRASTS", "CAUSES"}
EVIDENCE_TYPES = {"direct_observation", "statistical_estimate", "author_interpretation", "indirect_inference", "figure_table"}
SUFFICIENCY = {"minimal_sufficient", "partial", "insufficient"}
STATUSES = {"success", "partial", "cannot_determine", "refused"}
MAX_RATIO = 0.6
MIN_QUOTE = 8

NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*%?")
NEG_EN = re.compile(r"\b(no|not|non|none|neither|nor|without|failed|lack(?:s|ed)?|absence)\b", re.I)
NEG_ZH = re.compile(r"(无|未|不|非|没有|缺乏|未达|无显著)")
AFFIRM_EN = re.compile(r"\b(significant(?:ly)?|increased|decreased|improved|reduced|associated|higher|lower)\b", re.I)
AFFIRM_ZH = re.compile(r"(显著|升高|降低|改善|改善|增加|减少|高于|低于|相关)")
CAUSAL_RE = re.compile(r"\b(caus(?:e|es|ed|ing)|due to|led to|because of|effect of)\b", re.I)


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def numbers(s):
    return sorted(set(x.strip() for x in NUM_RE.findall(s or "")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--anchors", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.result, encoding="utf-8") as f:
        result = json.load(f)
    with open(args.anchors, encoding="utf-8") as f:
        adata = json.load(f)
    with open(args.case, encoding="utf-8") as f:
        case = json.load(f)

    anchors = {a["anchor_id"]: a for a in adata.get("anchors", [])}
    errors, warnings = [], []

    # 1 case_id
    if result.get("case_id") != case.get("case_id"):
        errors.append("case_id 不匹配：result={} case={}".format(result.get("case_id"), case.get("case_id")))

    # 2 output_contract
    contract = case.get("output_contract") or {}
    if isinstance(contract, dict):
        required = contract.get("required") or [k for k in contract if k not in ("required", "optional")]
    elif isinstance(contract, list):
        required = contract
    else:
        required = []
    for k in required:
        if k not in result:
            errors.append("output_contract 必填字段缺失: {}".format(k))

    # 3 status
    status = result.get("status")
    if status not in STATUSES:
        errors.append("status 非法: {}".format(status))
    if status and status != "success" and not result.get("status_reason"):
        errors.append("非 success 状态缺少 status_reason")

    assertions = result.get("assertions") or []
    if not assertions:
        errors.append("assertions 为空")

    seen_ids = set()
    for idx, a in enumerate(assertions):
        aid = a.get("assertion_id") or "assertion[{}]".format(idx)
        prefix = "$.assertions[{}] ({})".format(idx, aid)
        if aid in seen_ids:
            errors.append("{} 重复 assertion_id".format(prefix))
        seen_ids.add(aid)

        text = a.get("text") or ""
        if len(text) < 5:
            errors.append("{} text 过短".format(prefix))

        # 受控关系
        rel = a.get("relation")
        if rel not in RELATIONS:
            errors.append("{} relation 不在受控词表: {}".format(prefix, rel))

        # 三元组完整性
        if not a.get("subject") or not a.get("object"):
            errors.append("{} subject/object 缺失".format(prefix))

        # 锚点
        anchor_id = a.get("anchor_id")
        if anchor_id not in anchors:
            errors.append("{} anchor_id 不在锚点表: {}".format(prefix, anchor_id))
            continue
        anchor = anchors[anchor_id]

        # 证据
        ev = a.get("evidence") or {}
        quote = ev.get("quote") or ""
        if norm(ev.get("locator") or "") != norm(anchor.get("locator") or ""):
            errors.append("{} evidence.locator 与原始锚点不符".format(prefix))
        if len(norm(quote)) < MIN_QUOTE:
            errors.append("{} evidence.quote 过短".format(prefix))
        if norm(quote) not in norm(anchor["text"]):
            errors.append("{} evidence.quote 无法在锚点 {} 中核到连续片段".format(prefix, anchor_id))
        if ev.get("evidence_type") not in EVIDENCE_TYPES:
            errors.append("{} evidence_type 非法: {}".format(prefix, ev.get("evidence_type")))
        if ev.get("sufficiency") not in SUFFICIENCY:
            errors.append("{} sufficiency 非法: {}".format(prefix, ev.get("sufficiency")))
        ratio = len(norm(quote)) / max(1, len(norm(anchor["text"])))
        # 单句锚点里证据占整句大部分是正常的；真正的非最小充分是"塞整段摘要"。
        # 仅当锚点为多句长段（>200字符 或 含>=2句末标点）且证据超过阈值时告警；
        # 单句锚点只在证据几乎等于整段（>=95%）时告警。
        anchor_norm = norm(anchor["text"])
        sentence_ends = len(re.findall(r"[.!?。！？]", anchor["text"]))
        is_multisentence = len(anchor_norm) > 200 or sentence_ends >= 2
        if is_multisentence and ratio > MAX_RATIO:
            warnings.append("{} 证据片段占多句锚点 {:.0%}，可能非最小充分".format(prefix, ratio))
        elif not is_multisentence and ratio >= 0.95:
            warnings.append("{} 证据几乎等于整个单句锚点，建议核对是否真正取到最小片段".format(prefix))

        # 数字一致
        a_num, e_num = numbers(text), numbers(quote)
        if not set(a_num).issubset(e_num):
            errors.append("{} 数字不一致：断言{} vs 证据{}".format(prefix, a_num, e_num))

        # 否定方向
        a_neg = bool(NEG_EN.search(text) or NEG_ZH.search(text))
        e_neg = bool(NEG_EN.search(quote) or NEG_ZH.search(quote))
        if a_neg != e_neg:
            a_aff = bool(AFFIRM_EN.search(text) or AFFIRM_ZH.search(text))
            e_aff = bool(AFFIRM_EN.search(quote) or AFFIRM_ZH.search(quote))
            if a_aff or e_aff:
                errors.append("{} 否定方向与证据相反（断言否定={} 证据否定={}）".format(prefix, a_neg, e_neg))

        # 因果红线
        if rel == "CAUSES":
            basis = (a.get("confidence_basis") or "")
            if not re.search(r"random|RCT|difference-in-differences|DID|instrumental|regression-discontinuity", basis, re.I):
                errors.append("{} 使用 CAUSES 但 confidence_basis 未说明因果识别策略".format(prefix))

        # 来源链路：逐断言的 source_ref 是主链路，缺字段须显形；
        # 顶层 source 可作兜底但不能让断裂静默通过。
        ref = a.get("source_ref") or {}
        info = result.get("source") or {}
        missing_in_ref = []
        for fld in ("paper_id", "authors", "year", "version"):
            if not ref.get(fld):
                missing_in_ref.append(fld)
                if not info.get(fld):
                    errors.append("{} source_ref.{} 缺失且顶层 source 也无该字段，来源链路断裂".format(prefix, fld))
        if missing_in_ref and not errors:
            warnings.append("{} source_ref 缺 {}，靠顶层 source 兜底（逐断言链路不完整）".format(
                prefix, ", ".join(missing_in_ref)))
        if not a.get("confidence_basis"):
            warnings.append("{} confidence_basis 为空".format(prefix))

        flags = a.get("quality_flags") or []
        if "unsourced" in flags:
            warnings.append("{} 标为 unsourced（保留断言，须在 uncertainty 说明）".format(prefix))
        if "mismatch" in flags:
            warnings.append("{} 标为 mismatch（须在 uncertainty 说明）".format(prefix))

    # 4 uncertainty 覆盖
    unc = result.get("uncertainty") or []
    if not unc and status != "success":
        warnings.append("status 非 success 但 uncertainty 为空")

    verdict = "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS")
    out = {
        "verdict": verdict,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "assertion_count": len(assertions),
        "case_id": case.get("case_id"),
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("verify: {} | errors={} warnings={} assertions={}".format(verdict, len(errors), len(warnings), len(assertions)))
    for e in errors[:8]:
        print("  E:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
