#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交付前结果校验：在内核七项判据之上追加 case_id / output_contract / 状态诚实检查。

不修改 result.json；输出 verification.json。
用法：python verify_result.py --result R.json --case C.json --out V.json
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_repro import mk, run_checks, STATUSES  # noqa: E402


def required_contract_keys(case):
    contract = case.get("output_contract") if isinstance(case, dict) else None
    if isinstance(contract, dict):
        req = contract.get("required")
        if isinstance(req, list):
            return req
        return [k for k in contract if k not in ("required", "optional")]
    if isinstance(contract, list):
        return contract
    return []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    with open(args.result, encoding="utf-8") as f:
        result = json.load(f)
    with open(args.case, encoding="utf-8") as f:
        case = json.load(f)

    r = run_checks(result, case)
    errors = list(r["errors"])
    warnings = list(r["warnings"])

    # 输入标识一致
    if result.get("case_id") != case.get("case_id"):
        errors.append(mk("CASE_ID_MISMATCH",
                         "case_id 不匹配: result={} case={}".format(result.get("case_id"), case.get("case_id")),
                         "case_id", "以 case.json 为准修正结果标识"))

    # output_contract 必填字段
    for k in required_contract_keys(case):
        if k not in result:
            errors.append(mk("CONTRACT_FIELD_MISSING", "output_contract 必填字段缺失: {}".format(k),
                             "$." + str(k), "按官方合同字段补齐，内部字段先生成再映射"))

    # 状态诚实
    status = result.get("status")
    if status not in STATUSES:
        errors.append(mk("STATUS_INVALID", "status 非法: {}".format(status), "status",
                         "取 success/partial/cannot_determine/refused 之一"))
    if status and status != "success" and not result.get("status_reason"):
        errors.append(mk("STATUS_REASON_MISSING", "非 success 状态缺少 status_reason", "status_reason",
                         "写明原因与人工接管位置"))
    if status == "success" and r["suggested_status"] != "success":
        warnings.append(mk("STATUS_INCONSISTENT",
                           "结果标 success，但内核建议 {}".format(r["suggested_status"]), "status",
                           "按内核判定修正状态，或说明为何可维持 success"))

    verdict = "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS")
    out = {
        "verdict": verdict,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "checks": r["checks"],
        "metrics": r["metrics"],
        "suggested_status": r["suggested_status"],
        "case_id": case.get("case_id"),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print("verify: {} | errors={} warnings={} checks={}".format(
        verdict, len(errors), len(warnings), len(r["checks"])))
    for e in errors[:8]:
        print("  E:", e["message"])
    for w in warnings[:8]:
        print("  W:", w["message"])
    return 0 if verdict != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
