#!/usr/bin/env python3
"""Step 1 术语表自检：术语和别名唯一、锚点可核。

用法:
    python build_glossary.py --glossary /app/work/glossary.json \
        --anchors /app/work/anchors.json --out /app/work/glossary_check.json

退出码: 0 = 无 error；1 = 有 error。
依赖: 仅 Python 标准库。
"""
import argparse
import json
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def norm(s):
    return " ".join(str(s or "").split()).strip().lower()


def term_matches(text, term):
    needle = norm(term)
    if not needle:
        return False
    left = r"(?<![a-z0-9])" if needle[0].isascii() and needle[0].isalnum() else ""
    right = r"(?![a-z0-9])" if needle[-1].isascii() and needle[-1].isalnum() else ""
    return bool(re.search(left + re.escape(needle) + right, norm(text)))


def validate_glossary(entries, anchors):
    errors, warnings, term_map = [], [], {}
    if not isinstance(entries, list):
        return term_map, ["glossary 必须是数组"], warnings
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"glossary[{i}] 不是对象")
            continue
        term, translation = entry.get("term"), entry.get("translation")
        if not norm(term) or not norm(translation):
            errors.append(f"glossary[{i}] 缺 term 或 translation")
            continue
        aliases = entry.get("aliases", [])
        if not isinstance(aliases, list) or any(not isinstance(a, str) or not a.strip() for a in aliases):
            errors.append(f"术语 {term!r} 的 aliases 必须是非空字符串的数组")
            aliases = []
        keys = dict.fromkeys(norm(value) for value in [term, *aliases])
        for key in keys:
            if key in term_map:
                errors.append(f"术语或别名 {key!r} 被多条词条定义")
            else:
                term_map[key] = entry
        aid = str(entry.get("anchor_id") or "")
        anchor = anchors.get(aid)
        if anchor is None:
            errors.append(f"术语 {term!r} 缺少有效的 anchor_id")
        else:
            if entry.get("source_id") and str(entry["source_id"]) != str(anchor.get("source_id") or ""):
                errors.append(f"术语 {term!r} 的 source_id 与锚点不符")
            if not any(term_matches(anchor.get("text"), key) for key in keys):
                warnings.append(f"术语 {term!r} 和别名未在锚点 {aid} 核到")
        if not norm(entry.get("decision_basis")):
            errors.append(f"术语 {term!r} 缺 decision_basis")
    return term_map, errors, warnings


def expected_terms(term_map, source_text):
    matched = {}
    for key, entry in term_map.items():
        if term_matches(source_text, key):
            matched[norm(entry["term"])] = entry
    return matched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--glossary", required=True)
    ap.add_argument("--anchors", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    glossary = json.loads(Path(args.glossary).read_text(encoding="utf-8"))
    anchors_doc = json.loads(Path(args.anchors).read_text(encoding="utf-8"))
    anchors = {str(a["anchor_id"]): a for a in anchors_doc.get("anchors", [])}

    entries = glossary.get("glossary", []) if isinstance(glossary, dict) else glossary
    _, errors, warnings = validate_glossary(entries, anchors)

    verdict = "PASS" if not errors else "FAIL"
    payload = {
        "verdict": verdict,
        "entry_count": len(entries) if isinstance(entries, list) else 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"verdict": verdict, "errors": len(errors),
                      "warnings": len(warnings), "out": str(out_path)}, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
