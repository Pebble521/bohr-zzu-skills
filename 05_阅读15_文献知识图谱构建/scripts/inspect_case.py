#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""摸底输入案例：抽 JATS 段落锚点、来源清单、抽取提示与根归属。

不假设领域内容，不伪造页码。输出 anchors.json / source_candidates.json /
candidates.json / manifest.md。
"""
import argparse
import json
import os
import re

PAGE_PATTERNS = [
    re.compile(r"^p\s*\d+$", re.I),
    re.compile(r"^page\s*\d+$", re.I),
    re.compile(r"^第\s*\d+\s*页$"),
    re.compile(r"^\d+\s*页$"),
]
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:eV|%|nm|K)?")
TERM_RE = re.compile(r"\b[A-Z][A-Za-z0-9-]{2,}\b")
HINT_RE = re.compile(
    r"\b(and|but|however|whereas|while|outperform(?:s|ed)?|compared|achieved|indicate|obtained)\b", re.I)
META_KEYS = {"case_id", "input_id", "task", "output_contract", "_warning", "description", "locator_type"}


def is_page_like(s):
    v = str(s or "").strip()
    return any(p.fullmatch(v) for p in PAGE_PATTERNS)


def collect_paragraphs(node, inherited_sid, out):
    if isinstance(node, list):
        for v in node:
            collect_paragraphs(v, inherited_sid, out)
        return
    if not isinstance(node, dict):
        return
    sid = node.get("source_id") or inherited_sid
    pid, text = node.get("paragraph_id"), node.get("text")
    if pid and isinstance(text, str):
        out.append({
            "anchor_id": str(pid),
            "paragraph_id": str(pid),
            "locator": "paragraph_id={}".format(pid),
            "source_id": str(sid) if sid else None,
            "section": node.get("section"),
            "text": text.strip(),
            "synthetic": is_page_like(pid) or not sid,
        })
    for k, v in node.items():
        if k in META_KEYS:
            continue
        if isinstance(v, (dict, list)):
            collect_paragraphs(v, sid, out)


def collect_sources(case):
    out = []
    manifest = case.get("corpus_manifest")
    if isinstance(manifest, list):
        out.extend([dict(s) for s in manifest if isinstance(s, dict)])
    if not out:
        for key in ("primary_material", "secondary_material"):
            m = case.get(key)
            if isinstance(m, dict) and m.get("source_id"):
                s = {k: m.get(k) for k in ("source_id", "doi", "title", "authors", "role", "license") if m.get(k) is not None}
                out.append(s)
    seen, uniq = set(), []
    for s in out:
        sid = str(s.get("source_id"))
        if sid not in seen:
            seen.add(sid)
            uniq.append(s)
    return uniq


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    with open(args.case, encoding="utf-8") as f:
        case = json.load(f)

    paragraphs = []
    collect_paragraphs(case, None, paragraphs)
    anchors = []
    seen = set()
    for p in paragraphs:
        key = (p["source_id"], p["paragraph_id"])
        if key in seen:
            continue
        seen.add(key)
        anchors.append(p)

    sources = collect_sources(case)
    source_map = {str(s.get("source_id")): s for s in sources}
    primary = [s for s in sources if str(s.get("role", "")).lower() == "primary"]
    primary_sid = str(primary[0].get("source_id")) if primary else None
    root_fields = {k: case.get(k) for k in ("doi", "title", "authors") if case.get(k)}

    candidates = []
    for a in anchors:
        candidates.append({
            "anchor_id": a["anchor_id"],
            "source_id": a["source_id"],
            "numbers": NUM_RE.findall(a["text"]),
            "terms": sorted(set(TERM_RE.findall(a["text"]))),
            "hints": sorted(set(h.lower() for h in HINT_RE.findall(a["text"]))),
            "char_count": len(a["text"]),
        })

    contract = case.get("output_contract") or {}
    if isinstance(contract, dict):
        required = contract.get("required") or [k for k in contract if k != "required"]
    elif isinstance(contract, list):
        required = contract
    else:
        required = []

    with open(os.path.join(args.out, "anchors.json"), "w", encoding="utf-8") as f:
        json.dump({"anchor_count": len(anchors), "anchors": anchors}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "source_candidates.json"), "w", encoding="utf-8") as f:
        json.dump({"count": len(sources), "sources": sources, "root_fields": root_fields,
                   "root_owner": primary_sid}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "candidates.json"), "w", encoding="utf-8") as f:
        json.dump({"candidates": candidates, "output_contract_keys": required,
                   "case_id": case.get("case_id")}, f, ensure_ascii=False, indent=2)

    lines = ["# 案例摸底清单", "",
             "- case_id: `{}`".format(case.get("case_id")),
             "- 段落锚点数: {}".format(len(anchors)),
             "- 来源数: {}".format(len(sources)),
             "- 根归属（第一篇）: `{}`".format(primary_sid),
             "- 根字段: {}".format(", ".join(root_fields.keys()) if root_fields else "（未声明）"),
             "- 自建页码形锚点: {}".format(sum(1 for a in anchors if a["synthetic"])),
             "- output_contract 键: {}".format(", ".join(required) if required else "（未声明）"),
             "", "## 段落锚点", ""]
    for a in anchors:
        lines.append("- `{}` | {} | {}字符 | {}".format(
            a["anchor_id"], a["source_id"], len(a["text"]), a["text"][:80].replace("\n", " ")))
    lines += ["", "## 抽取提示", ""]
    for c in candidates:
        if c["hints"] or c["numbers"]:
            lines.append("- `{}` 提示: {} | 数字: {}".format(
                c["anchor_id"], ", ".join(c["hints"]) or "-", ", ".join(c["numbers"][:6]) or "-"))
    lines += ["", "> 位置口径：只用材料提供的 JATS paragraph_id；本包无 PDF 页码，禁止自建 p1 / 第1页。", ""]
    with open(os.path.join(args.out, "manifest.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("inspect: anchors={} sources={} root_owner={} contract_keys={}".format(
        len(anchors), len(sources), primary_sid, len(required)))


if __name__ == "__main__":
    main()
