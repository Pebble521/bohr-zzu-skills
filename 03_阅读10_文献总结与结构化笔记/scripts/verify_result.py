#!/usr/bin/env python3
"""Step 4 自检：校验 result.json 的证据锚点、字段完整性与状态诚实性。

用法:
    python verify_result.py --result /app/output/result.json \
        --anchors /app/work/anchors.json [--case /input/case.json] \
        --out /app/output/verification.json

退出码: 0 = 无 error；1 = 有 error。warnings 不阻塞但必须写入 uncertainty/change_log。
"""
import argparse
import json
import re
import sys
from pathlib import Path

STATUS_ENUM = {"success", "partial", "cannot_determine", "refused"}
TOP_REQUIRED = {"case_id", "input_id", "status", "paper_card", "section_notes",
                "knowledge_points", "claims", "source_map", "uncertainty", "changes"}
CARD_BLOCKS = ("research_question", "data", "method_conditions",
               "findings", "limitations", "preconditions")


def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def load_json(path):
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def index_anchors(anchors):
    by_id = {}
    for anchor in anchors:
        by_id.setdefault(str(anchor.get("anchor_id")), []).append(anchor)
    return by_id


def matching_anchor(evidence, by_id, multi_source):
    candidates = by_id.get(str(evidence.get("anchor_id")), [])
    source_id = evidence.get("source_id")
    if source_id:
        candidates = [a for a in candidates if str(a.get("source_id")) == str(source_id)]
    elif multi_source:
        return None
    return candidates[0] if len(candidates) == 1 else None


def iter_evidence(node, path="$"):
    """递归收集所有 evidence 对象，返回 (path, evidence_dict)。"""
    out = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "evidence":
                if isinstance(v, dict):
                    v = [v]
                if isinstance(v, list):
                    for i, e in enumerate(v):
                        if isinstance(e, dict):
                            out.append(("{}.evidence[{}]".format(path, i), e))
            else:
                out.extend(iter_evidence(v, "{}.{}".format(path, k)))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            out.extend(iter_evidence(v, "{}[{}]".format(path, i)))
    return out


def extract_contract_keys(case_path):
    if not case_path:
        return set()
    try:
        data = load_json(case_path)
    except Exception:
        return set()
    keys = set()

    def walk(node, depth=0):
        if depth > 8:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "output_contract":
                    if isinstance(v, dict):
                        for kk in ("required", "fields", "required_fields", "properties"):
                            vv = v.get(kk)
                            if isinstance(vv, dict):
                                keys.update(vv.keys())
                            elif isinstance(vv, list):
                                keys.update(str(x) for x in vv if isinstance(x, str))
                    elif isinstance(v, list):
                        keys.update(str(x) for x in v if isinstance(x, str))
                walk(v, depth + 1)
        elif isinstance(node, list):
            for x in node:
                walk(x, depth + 1)

    walk(data)
    return keys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--anchors", required=True)
    ap.add_argument("--case", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    errors, warnings = [], []
    result = load_json(args.result)
    anchors_doc = load_json(args.anchors)
    anchor_list = anchors_doc.get("anchors", [])
    by_id = index_anchors(anchor_list)
    official_keys = extract_contract_keys(args.case)

    # 1. 顶层字段
    for k in sorted(TOP_REQUIRED | official_keys):
        if k not in result:
            errors.append("缺少顶层字段: {}".format(k))
    if result.get("case_id") and anchors_doc.get("case_id") not in (None, "unknown"):
        if str(result["case_id"]) != str(anchors_doc["case_id"]):
            errors.append("case_id 与输入不一致: result={} input={}".format(
                result["case_id"], anchors_doc["case_id"]))

    status = result.get("status")
    if status not in STATUS_ENUM:
        errors.append("status 非法: {}".format(status))
    elif status != "success" and not norm(result.get("status_reason")):
        errors.append("status={} 但 status_reason 为空".format(status))

    # 2. paper_card 六块
    card = result.get("paper_card") or {}
    for block in CARD_BLOCKS:
        if block not in card:
            errors.append("paper_card 缺少块: {}".format(block))
    for block in ("research_question", "data", "method_conditions"):
        v = card.get(block)
        if isinstance(v, dict) and v.get("value") is None:
            warnings.append("{} 为 null，须在 uncertainty 说明".format(block))
    for block in ("findings", "limitations", "preconditions"):
        if isinstance(card.get(block), list) and not card[block]:
            warnings.append("{} 为空数组，须在 uncertainty 说明".format(block))

    # 3. 每类条目必须有 evidence
    for section in ("section_notes", "knowledge_points", "claims"):
        for i, item in enumerate(result.get(section) or []):
            ev = item.get("evidence") if isinstance(item, dict) else None
            if not ev:
                errors.append("{s}[{i}] 无 evidence".format(s=section, i=i))

    section_notes = result.get("section_notes")
    if isinstance(section_notes, list) and all(isinstance(note, dict) for note in section_notes):
        if [note.get("order") for note in section_notes] != list(range(1, len(section_notes) + 1)):
            errors.append("section_notes 的 order 必须按交付顺序从 1 连续编号")

    # 4. 证据逐条核验
    multi_source = len({a.get("source_id") for a in anchor_list}) > 1
    for path, e in iter_evidence(result):
        aid = str(e.get("anchor_id") or "")
        if not aid:
            errors.append("{} 缺少 anchor_id".format(path))
            continue
        if aid not in by_id:
            errors.append("{} 的 anchor_id 不存在于输入: {}".format(path, aid))
            continue
        if multi_source and not e.get("source_id"):
            errors.append("{} 多文献场景下缺少 source_id".format(path))
            continue
        anchor = matching_anchor(e, by_id, multi_source)
        if anchor is None:
            errors.append("{} 的 source_id 与锚点不符，或来源内的锚点不唯一: {}".format(path, aid))
            continue
        if anchor.get("synthetic"):
            warnings.append("{} 使用 synthetic 锚点 {}，须写入 uncertainty".format(path, aid))
        quote = norm(e.get("quote"))
        atext = norm(anchor.get("text"))
        if not quote:
            errors.append("{} 的 quote 为空".format(path))
        elif quote not in atext:
            errors.append("{} 的 quote 无法在锚点 {} 中核到".format(path, aid))
        loc = str(e.get("location") or "")
        if loc.startswith("page=") and "page=" not in str(anchor.get("locator") or ""):
            errors.append("{} 写了页码但锚点无真实页码: {}".format(path, loc))
        if e.get("strength") == "inferred" and not e.get("reason"):
            warnings.append("{} 标为 inferred 但未写依据".format(path))

    # 5. uncertainty 覆盖
    unc = result.get("uncertainty") or []
    unc_text = norm(json.dumps(unc, ensure_ascii=False))
    if status == "success" and warnings:
        warnings.append("存在 warnings 但 status=success，请复核是否应改为 partial")

    verdict = "PASS" if not errors else "FAIL"
    payload = {
        "verdict": verdict,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "checked_evidence": len(iter_evidence(result)),
        "official_contract_keys": sorted(official_keys),
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"verdict": verdict, "errors": len(errors),
                      "warnings": len(warnings), "out": str(out_path)}, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
