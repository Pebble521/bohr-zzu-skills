#!/usr/bin/env python3
"""Step 3 校验：块唯一性、阅读顺序、栏位、定位可回、页眉页脚分离、状态诚实。

用法:
    python verify_result.py --result /app/output/result.json \
        --ordered /app/work/ordered.json [--case /input/case.json] \
        --out /app/output/verification.json

退出码 0=无 error，1=有 error。
依赖: 仅标准库。判定结构与可核验性，不判定文字是否"看起来像全文"。
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

STATUS_ENUM = {"success", "partial", "cannot_determine", "refused"}
TOP_REQUIRED = {"case_id", "input_id", "status", "source", "layout", "blocks",
                "non_body", "uncertainty", "changes"}
BLOCK_TYPES = {"title", "author", "abstract", "heading", "paragraph", "caption",
               "table", "formula", "reference", "footnote", "header_footer"}
COLUMN_ENUM = {"left", "right", "full", "na"}


def norm(s):
    return " ".join(str(s or "").split()).strip()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def evidence_errors(block, original):
    evidence = block.get("evidence")
    if not isinstance(evidence, dict):
        return ["缺 evidence 对象"]
    loc = str(evidence.get("locator") or "")
    page = re.search(r"(?:^|[&;, ])page=(\d+)(?:$|[&;, ])", loc)
    reference = re.search(r"(?:^|[&;, ])block(?:_id)?=([^&;, ]+)", loc)
    errors = []
    if not page or original is None or int(page.group(1)) != original.get("page"):
        errors.append("evidence.locator 页码与原始块不符")
    if not reference or reference.group(1) != str(block.get("block_id")):
        errors.append("evidence.locator 区块 ID 与本块不符")
    quote = norm(evidence.get("anchor_text"))
    if not quote or original is None or quote not in norm(original.get("text")) or quote not in norm(block.get("text")):
        errors.append("evidence.anchor_text 不能在同一原始块与交付块中完整核到")
    return errors


def contract_keys(case_path):
    if not case_path:
        return set()
    contract = load(case_path).get("output_contract", {})
    if isinstance(contract, list):
        return {x for x in contract if isinstance(x, str)}
    if isinstance(contract, dict):
        for key in ("required", "required_fields", "fields"):
            if key in contract and isinstance(contract[key], (list, dict)):
                return {x for x in contract[key] if isinstance(x, str)}
        if not ({"properties", "optional", "type", "$schema"} & contract.keys()):
            return set(contract)
    return set()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--ordered", required=True)
    ap.add_argument("--case", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--official-result", help="官方合同字段不同，另验映射后的正式结果")
    args = ap.parse_args()

    errors, warnings = [], []
    result = load(args.result)
    ordered = load(args.ordered)
    oblocks = ordered.get("blocks", [])
    o_by_id = {str(b.get("block_id")): b for b in oblocks}
    official = contract_keys(args.case)
    page_count = (result.get("source") or {}).get("page_count")
    text_layer = (result.get("source") or {}).get("text_layer")

    # 1 顶层
    submitted = load(args.official_result) if args.official_result else result
    for key in sorted(TOP_REQUIRED - result.keys()):
        errors.append(f"内部结果缺少字段: {key}")
    for key in sorted((official | {"case_id"}) - submitted.keys()):
        errors.append(f"正式结果缺少字段: {key}")
    if submitted.get("case_id") != result.get("case_id"):
        errors.append("正式结果的 case_id 与内部结果不一致")
    expected_pages = (ordered.get("source") or {}).get("page_count")
    if expected_pages is not None and page_count != expected_pages:
        errors.append("页数与实际抽取的来源文档不一致")
    status = result.get("status")
    if status not in STATUS_ENUM:
        errors.append("status 非法: {}".format(status))
    elif status != "success" and not norm(result.get("status_reason")):
        errors.append("status={} 但 status_reason 为空".format(status))
    if text_layer == "no" and status == "success":
        errors.append("text_layer=no 但 status=success，无文字层不得报成功")

    unresolved = [row["page"] for row in ordered.get("detected_per_page", [])
                  if row.get("route") == "visual_only" and not row.get("blocks")]
    if unresolved:
        (errors if status == "success" else warnings).append(f"缺少已核实内容的视觉页: {unresolved}")

    # 2 块唯一性 / 类型 / 坐标
    blocks = result.get("blocks") or []
    seen_ids = set()
    orders = []
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            errors.append("blocks[{}] 不是对象".format(i))
            continue
        bid = str(b.get("block_id") or "")
        if not bid:
            errors.append("blocks[{}] 缺 block_id".format(i))
        elif bid in seen_ids:
            errors.append("block_id 重复: {}".format(bid))
        seen_ids.add(bid)
        o = b.get("order") if "order" in b else b.get("reading_order")
        if not isinstance(o, int):
            errors.append("blocks[{}] 缺合法 reading_order/order".format(i))
        else:
            orders.append(o)
        if b.get("type") not in BLOCK_TYPES:
            errors.append("blocks[{}].type 非法: {}".format(i, b.get("type")))
        if b.get("column") not in COLUMN_ENUM:
            errors.append("blocks[{}].column 非法: {}".format(i, b.get("column")))
        bb = b.get("bbox")
        if not (isinstance(bb, list) and len(bb) == 4 and all(isinstance(x, (int, float)) for x in bb)):
            errors.append("blocks[{}].bbox 非法".format(i))
        elif not (bb[2] > bb[0] and bb[3] > bb[1]):
            errors.append("blocks[{}].bbox 坐标不满足 x1>x0,y1>y0".format(i))
        p = b.get("page")
        if not isinstance(p, int) or p < 1:
            errors.append("blocks[{}].page 非法: {}".format(i, p))
        elif isinstance(page_count, int) and p > page_count:
            errors.append("blocks[{}].page={} 超过 page_count={}".format(i, p, page_count))
        if b.get("unreadable"):
            if not norm(b.get("note")):
                errors.append("blocks[{}] unreadable=true 但 note 为空".format(i))
        elif "error" not in result and not norm(b.get("text")):
            errors.append("blocks[{}].text 为空但 unreadable=false".format(i))

    # 3 order 严格递增
    if orders:
        if orders != list(range(1, len(orders) + 1)):
            errors.append("reading_order 不是严格递增 1..N: {}".format(orders[:20]))

    # 4 与 ordered.json 对齐（串栏检测的核心）
    result_ids = [str(b.get("block_id")) for b in blocks if isinstance(b, dict)]
    ordered_ids = [str(b.get("block_id")) for b in oblocks]
    if result_ids != ordered_ids:
        # 找出第一个不同的位置
        diff_at = None
        for i, (a, c) in enumerate(zip(result_ids, ordered_ids)):
            if a != c:
                diff_at = i
                break
        if diff_at is None:
            diff_at = min(len(result_ids), len(ordered_ids))
        errors.append("阅读顺序与 ordered.json 不一致（疑似串栏/错位），首个差异位置 index={}：result={} ordered={}".format(
            diff_at,
            result_ids[diff_at:diff_at + 3],
            ordered_ids[diff_at:diff_at + 3]))
    missing_ids = [b for b in ordered_ids if b not in result_ids]
    extra_ids = [b for b in result_ids if b not in ordered_ids]
    if missing_ids:
        errors.append("漏块（ordered 有、result 无）: {}".format(missing_ids[:10]))
    if extra_ids:
        errors.append("多块（result 有、ordered 无）: {}".format(extra_ids[:10]))

    # 5 双栏页 column 一致性
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            continue
        bid = str(b.get("block_id"))
        ob = o_by_id.get(bid)
        if ob and ob.get("column") in ("left", "right") and b.get("column") != ob.get("column"):
            errors.append("blocks[{}] column={} 与 ordered 判定 {} 不符".format(
                i, b.get("column"), ob.get("column")))
        if ob and isinstance(page_count, int) and b.get("page") != ob.get("page"):
            errors.append("blocks[{}].page 与 ordered 不符".format(i))

        if ob and not b.get("unreadable") and norm(b.get("text")) != norm(ob.get("text")):
            errors.append(f"blocks[{i}].text 与来源区块全文不一致")
        if ob and b.get("type") == "table":
            rows = (b.get("structure") or {}).get("rows")
            original_rows = (ob.get("structure") or {}).get("rows")
            if original_rows and rows != original_rows:
                errors.append(f"blocks[{i}] 的表格行列与已核准的抽取数据不一致")
        if ob and isinstance(b.get("bbox"), list) and len(b["bbox"]) == 4:
            if b["bbox"] != ob.get("bbox"):
                errors.append(f"blocks[{i}].bbox 与来源块坐标不符")
    if ordered.get("case_id") and result.get("case_id") != ordered["case_id"]:
        errors.append("case_id 与来源范围不一致")

    # 6 人工覆盖必须留痕
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            continue
        if b.get("manual_order_override") and not norm(b.get("note")):
            errors.append("blocks[{}] 有 manual_order_override 但 note 为空".format(i))

    # 7 evidence 可回
    ev_count = 0
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            continue
        original = o_by_id.get(str(b.get("block_id")))
        if b.get("unreadable") and status != "success":
            continue
        problems = evidence_errors(b, original)
        errors.extend(f"blocks[{i}] {issue}" for issue in problems)
        ev_count += not problems

    # 8 页眉页脚不得混入正文
    nb_texts = {norm(x.get("text")) for x in (result.get("non_body") or []) if isinstance(x, dict)}
    for i, b in enumerate(blocks):
        if isinstance(b, dict) and b.get("type") != "header_footer":
            if norm(b.get("text")) in nb_texts and b.get("text"):
                errors.append("blocks[{}] 的 text 同时出现在 non_body（页眉页脚混入正文）".format(i))

    # 9 ordered 中的非正文块是否都在 result.non_body 中处理（warning）
    hf_cands = {norm(x.get("text")) for x in (ordered.get("non_body") or []) if isinstance(x, dict)}
    if hf_cands:
        nbdump = norm(json.dumps(result.get("non_body") or [], ensure_ascii=False))
        unhandled = [t for t in hf_cands if t and t not in nb_texts and t[:40] not in nbdump]
        if unhandled:
            warnings.append("有 {} 个非正文块（页眉页脚）未在 result.non_body 中处理".format(len(unhandled)))

    verdict = "PASS" if not errors else "FAIL"
    payload = {
        "verdict": verdict,
        "error_count": len(errors), "warning_count": len(warnings),
        "errors": errors, "warnings": warnings,
        "checked_blocks": len(blocks), "checked_evidence": ev_count,
        "official_contract_keys": sorted(official),
        "note": "判定结构与可核验性；不判定文字语义或逐字准确性。",
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"verdict": verdict, "errors": len(errors),
                      "warnings": len(warnings), "out": str(out)}, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
