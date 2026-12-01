#!/usr/bin/env python3
"""Step 3 自检：段号对齐、证据锚点、术语一致、保真处理、状态诚实。

用法:
    python verify_result.py --result /app/output/result.json \
        --anchors /app/work/anchors.json [--case /input/case.json] \
        --out /app/output/verification.json

退出码: 0 = 无 error；1 = 有 error。warnings 不阻塞但必须写入 uncertainty/change_log。
依赖: 仅 Python 标准库。

检查逐段对齐、可核短引、锁定译名和可机械比较的保真项。
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from build_glossary import expected_terms, term_matches, validate_glossary
from inspect_case import fidelity_candidates, find_output_contract_keys, protected_tokens, scope_digest

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

STATUS_ENUM = {"success", "partial", "cannot_determine", "refused"}
TOP_REQUIRED = {"case_id", "input_id", "status", "glossary", "segments",
                "fidelity_check", "source_map", "uncertainty", "changes"}
FIDELITY_KINDS = {"number", "unit", "formula", "citation",
                  "negation", "qualifier", "figure_table",
                  "reference", "causal"}
FIDELITY_STATUS = {"kept", "changed", "missing", "unclear"}
UNTRANSLATED_ACTIONS = {"人工确认", "需要OCR", "需要原文"}
PLACEHOLDER_MARKS = ("〔待补:", "〔未译:", "〔存疑:")


def has_placeholder(text):
    return any(m in (text or "") for m in PLACEHOLDER_MARKS)


NEGATIVE_SIGNIFICANCE = re.compile(r"\b(?:no|not)\s+(?:statistically\s+)?significant\b", re.I)
SIGNIFICANCE = re.compile(r"\bsignificant(?:ly)?\b", re.I)
AFFIRMATIVE_SIGNIFICANCE_ZH = re.compile(r"差异(?:具有|有)统计学意义|(?:存在|有)显著差异|差异显著")
NEGATIVE_SIGNIFICANCE_ZH = re.compile(r"不显著|未达|没有|并无|并不|无显著|无统计学意义|无差异|无实质性差异")



def norm(s):
    return " ".join(str(s or "").split()).strip()


def norm_lower(s):
    return norm(s).lower()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def evidence_matches(evidence, anchor):
    if not isinstance(evidence, dict) or anchor is None:
        return False
    quote = norm(evidence.get("quote"))
    return bool(quote and str(evidence.get("anchor_id")) == str(anchor["anchor_id"])
                and quote in norm(anchor.get("text"))
                and (not evidence.get("source_id") or evidence["source_id"] == anchor.get("source_id")))


def token_differences(source, translation):
    original = protected_tokens(source)
    translated = protected_tokens(translation)
    for kind in original:
        missing = list((original[kind] - translated[kind]).elements())
        added = list((translated[kind] - original[kind]).elements())
        if missing or added:
            yield kind, missing, added


def candidate_documented(candidate, records):
    kind = candidate["kind"]
    value = norm(candidate["source_value"])
    aid = candidate["anchor_id"]
    if (kind, value, aid) in records:
        return True
    return kind == "formula" and any(
        k == kind and a == aid and value in recorded for k, recorded, a in records
    )


def result_array(result, key, errors):
    value = result.get(key, [])
    if isinstance(value, list):
        return value
    errors.append(f"{key} 必须是数组")
    return []


def run_checks(result, anchors_doc, official_keys=None, scope_digest_expected=None):
    """对内部 schema 的 result/draft 做机械校验，返回 (errors, warnings, stats)。

    stats 含 checked_evidence/checked_segments/checked_glossary/checked_fidelity，
    供 main() 与 main.py 的 check/build 复用；不写文件、不打印、不决定退出码。
    """
    errors, warnings = [], []
    official_keys = set(official_keys or ())
    if scope_digest_expected is not None:
        if scope_digest(anchors_doc) != scope_digest_expected:
            errors.append("原文锚点与翻译前冻结的范围不一致")
    anchor_list = anchors_doc.get("anchors", [])
    by_id = {str(a["anchor_id"]): a for a in anchor_list}
    multi_source = len({str(a.get("source_id") or "") for a in anchor_list}) > 1

    for k in sorted(TOP_REQUIRED):
        if k not in result:
            errors.append(f"缺少顶层字段: {k}")
    # 契约字段的完整性由 build 的 fill_contract_keys 保证、selfcheck 复检，
    # 不在 draft 校验阶段强制（draft 是内部 schema，不含信封字段）。
    if not norm(result.get("case_id")):
        errors.append("case_id 为空")
    elif anchors_doc.get("case_id") not in (None, "unknown", str(result["case_id"])):
        errors.append("case_id 与输入不一致")

    status = result.get("status")
    success = status == "success"
    if status not in STATUS_ENUM:
        errors.append(f"status 非法: {status}")
    elif not success and not norm(result.get("status_reason")):
        errors.append(f"status={status} 但 status_reason 为空")
    for key in ("source_map", "changes"):
        result_array(result, key, errors)
    uncertainty = result_array(result, "uncertainty", errors)
    if not success and not uncertainty:
        errors.append("未完成结果的 uncertainty 应记录缺口和人工接管位置")

    glossary = result_array(result, "glossary", errors)
    term_map, glossary_errors, glossary_warnings = validate_glossary(glossary, by_id)
    errors.extend(glossary_errors)
    warnings.extend(glossary_warnings)
    segments = result_array(result, "segments", errors)
    if not segments and success:
        errors.append("segments 为空但 status=success")
    covered = []
    segment_ids = set()
    checked_evidence = 0
    for i, seg in enumerate(segments):
        at = f"segments[{i}]"
        if not isinstance(seg, dict):
            errors.append(f"{at} 不是对象")
            continue
        sid = norm(seg.get("segment_id"))
        if not sid or sid in segment_ids:
            errors.append(f"{at} 的 segment_id 缺失或重复")
        segment_ids.add(sid)
        if type(seg.get("order")) is not int or seg["order"] != i + 1:
            errors.append(f"{at}.order 应为 {i + 1}")
        aid = str(seg.get("source_anchor") or "")
        anchor = by_id.get(aid)
        if anchor is None:
            errors.append(f"{at} 的 source_anchor {aid!r} 不在输入锚点中")
            continue
        covered.append(aid)
        source_text = norm(anchor.get("text"))
        translated = norm(seg.get("translation"))
        if norm(seg.get("source_text")) != source_text:
            errors.append(f"{at}.source_text 与 {aid} 的整段原文不一致")
        if (multi_source or seg.get("source_id")) and str(seg.get("source_id") or "") != str(anchor.get("source_id") or ""):
            errors.append(f"{at}.source_id 与 {aid} 不符")
        if multi_source and not seg.get("source_id"):
            errors.append(f"{at} 多文献场景缺 source_id")
        if translated and not norm(seg.get("translation_note")):
            errors.append(f"{at} 缺少译法依据")
        if not translated and success:
            errors.append(f"{at}.translation 为空但 status=success")
        if translated and success and has_placeholder(translated):
            errors.append(f"{at} 含占位符但 status=success")

        evidence = seg.get("evidence")
        ev_list = [evidence] if isinstance(evidence, dict) else evidence
        if not isinstance(ev_list, list) or not ev_list:
            errors.append(f"{at} 缺少原文证据")
            ev_list = []
        for j, ev in enumerate(ev_list):
            checked_evidence += 1
            if not evidence_matches(ev, anchor):
                errors.append(f"{at}.evidence[{j}] 的锚点、来源或连续短引与本段原文不符")
                continue
            location = norm(ev.get("location"))
            actual = norm(anchor.get("locator"))
            if not location or (actual and location != actual) or (not actual and location != aid):
                errors.append(f"{at}.evidence[{j}] 定位应与输入一致: {actual or aid}")
        if anchor.get("synthetic") and not uncertainty:
            warnings.append(f"{at} 使用临时锚点 {aid}，须在 uncertainty 声明")

        untranslated = result_array(seg, "untranslated", errors)
        for item in untranslated:
            if not isinstance(item, dict) or not norm(item.get("token")) or not norm(item.get("reason")) or item.get("action") not in UNTRANSLATED_ACTIONS:
                errors.append(f"{at} 的未译项缺原文片段、原因或有效接管动作")
        if success and untranslated:
            errors.append(f"{at} 含未译项但 status=success")
        issues = errors if success else warnings
        if translated:
            for kind, missing, added in token_differences(source_text, translated):
                issues.append(f"{at}（{aid}）{kind} 与原文不一致。缺少 {missing}，新增 {added}")
        if (translated and NEGATIVE_SIGNIFICANCE.search(source_text)
                and not SIGNIFICANCE.search(NEGATIVE_SIGNIFICANCE.sub("", source_text))
                and AFFIRMATIVE_SIGNIFICANCE_ZH.search(translated)
                and not NEGATIVE_SIGNIFICANCE_ZH.search(translated)):
            issues.append(f"{at}（{aid}）否定显著性疑似被译为肯定，请核对原句")
        declared_terms = set()
        needed = expected_terms(term_map, source_text)
        for tu in result_array(seg, "terms_used", errors):
            entry = term_map.get(norm_lower(tu.get("term"))) if isinstance(tu, dict) else None
            if entry is None or norm_lower(entry["term"]) not in needed:
                issues.append(f"{at}.terms_used 含未在本段出现或未锁定的术语")
                continue
            if norm(tu.get("translation")) != norm(entry["translation"]):
                issues.append(f"{at}.terms_used 中 {entry['term']!r} 的译名与术语表不符")
            else:
                declared_terms.add(norm_lower(entry["term"]))
        if translated:
            for key, entry in needed.items():
                if key not in declared_terms or not term_matches(translated, entry["translation"]):
                    issues.append(f"{at}（{aid}）未同时在译文和 terms_used 使用锁定译名 {entry['translation']!r}")

    duplicates = [aid for aid, count in Counter(covered).items() if count > 1]
    if duplicates:
        errors.append(f"重复覆盖的锚点: {', '.join(duplicates)}")
    covered_set = set(covered)
    if covered != [aid for aid in by_id if aid in covered_set]:
        errors.append("段落顺序与原文锚点顺序不一致")
    missing = [aid for aid in by_id if aid not in covered_set]
    if missing:
        (errors if success else warnings).append(f"未覆盖锚点: {', '.join(missing)}")

    fid = result_array(result, "fidelity_check", errors)
    declared = set()
    recorded_states = {}
    for i, f in enumerate(fid):
        at = f"fidelity_check[{i}]"
        if not isinstance(f, dict):
            errors.append(f"{at} 不是对象")
            continue
        kind, value, aid, state = f.get("kind"), norm(f.get("source_value")), str(f.get("anchor_id") or ""), f.get("status")
        if kind not in FIDELITY_KINDS or state not in FIDELITY_STATUS:
            errors.append(f"{at} 的 kind 或 status 非法")
            continue
        if not value or aid not in by_id or value not in norm(by_id[aid].get("text")):
            errors.append(f"{at} 的 source_value 未在对应原文锚点核到")
        key = (kind, value, aid)
        if key in recorded_states and recorded_states[key] != state:
            errors.append(f"{at} 对同一保真项给出了互相冲突的状态")
        recorded_states[key] = state
        declared.add(key)
        if state != "kept":
            if not norm(f.get("note")):
                errors.append(f"{at} 缺少异常说明")
            if success and state in {"missing", "unclear"}:
                errors.append(f"{at} 有未解决的保真问题但 status=success")
    candidates = fidelity_candidates(anchor_list)
    undeclared = sum(not candidate_documented(f, declared) for f in candidates)
    if undeclared and segments:
        warnings.append(f"{undeclared} 项启发式保真候选未登记，请核对真实保真项并记录未决问题")

    stats = {
        "checked_evidence": checked_evidence,
        "checked_segments": len(segments),
        "checked_glossary": len(glossary),
        "checked_fidelity": len(fid),
    }
    return errors, warnings, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--anchors", required=True)
    ap.add_argument("--case", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scope-lock", type=Path, help="翻译前保存的原文锚点指纹")
    args = ap.parse_args()

    result = load_json(args.result)
    anchors_doc = load_json(args.anchors)
    official_keys = find_output_contract_keys(load_json(args.case)) if args.case else set()
    scope_errors, expected_digest = [], None
    if args.scope_lock:
        try:
            expected_digest = args.scope_lock.read_text(encoding="utf-8").strip()
        except OSError:
            scope_errors.append("无法读取原文范围指纹")
    errors, warnings, stats = run_checks(result, anchors_doc, official_keys, expected_digest)
    errors = scope_errors + errors

    verdict = "PASS" if not errors else "FAIL"
    payload = {
        "verdict": verdict,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        **stats,
        "official_contract_keys": sorted(official_keys),
        "note": "逐句语义、复杂公式和未覆盖单位需回到原文复核。",
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"verdict": verdict, "errors": len(errors),
                      "warnings": len(warnings), "out": str(out_path)}, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
