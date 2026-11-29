#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""摸底输入案例：抽锚点、来源元数据候选、候选断言段。

只读 case.json / task.md，不假设领域内容，不伪造页码。
输出：anchors.json / source_candidates.json / candidates.json / manifest.md
"""
import argparse
import json
import os
import re

TEXT_KEYS = {"text", "content", "body", "paragraph", "abstract", "sentence", "value"}
META_KEYS = {
    "case_id", "input_id", "task", "task_description", "instruction",
    "output_contract", "description", "title", "name", "label",
    "locator_type", "metadata", "scoring", "config", "relations",
}
ID_KEYS = ("paragraph_id", "block_id", "figure_id", "table_id", "section_id", "anchor_id", "id", "page")
SOURCE_KEYS = {
    "paper_id": {"paper_id", "pmid", "pmcid", "article_id", "doi"},
    "title": {"title", "article_title"},
    "authors": {"authors", "author", "author_list"},
    "year": {"year", "pub_year", "publication_year"},
    "version": {"version", "revision"},
    "doi": {"doi", "DOI"},
    "data_source": {"data_source", "database", "cohort", "trial_registration"},
}
SPLIT_HINT_RE = re.compile(
    r"\b(and|but|however|whereas|while|moreover|furthermore|additionally|because|therefore|thus|since|due to|led to|resulting in)\b",
    re.I,
)
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*%?")


def looks_like_text(v):
    return isinstance(v, str) and len(v.strip()) >= 8


def stable_locator(node, fallback):
    for k in ID_KEYS:
        if k in node and node[k] not in (None, ""):
            return "{}={}".format(k, node[k])
    return "path={}".format(fallback)


def collect_segments(node, path, out, source_id=None):
    """递归收集 (text, locator, source_id)。稳定 ID 作为子树标识向下传递。"""
    if isinstance(node, list):
        for i, v in enumerate(node):
            collect_segments(v, "{}.{}".format(path, i), out, source_id)
        return
    if not isinstance(node, dict):
        return

    own_sid = str(node.get("source_id")) if node.get("source_id") not in (None, "") else source_id
    loc = stable_locator(node, path.strip("."))
    doc_texts = []
    for k, v in node.items():
        if k in META_KEYS:
            continue
        if k in TEXT_KEYS and looks_like_text(v):
            doc_texts.append(v)
    if doc_texts:
        for v in doc_texts:
            out.append({"text": v.strip(), "locator": loc, "source_id": own_sid, "path": path})
        return
    for k, v in node.items():
        if k in META_KEYS:
            continue
        collect_segments(v, "{}.{}".format(path, k), out, own_sid)


def find_sources(node, out, path="root"):
    """递归找来源元数据候选。"""
    if isinstance(node, list):
        for i, v in enumerate(node):
            find_sources(v, out, "{}.{}".format(path, i))
        return
    if not isinstance(node, dict):
        return
    hit = {}
    for std, keys in SOURCE_KEYS.items():
        for k in keys:
            if k in node and node[k] not in (None, "", [], {}):
                hit[std] = node[k]
                break
    if len(hit) >= 2:
        hit["_path"] = path
        out.append(hit)
    for k, v in node.items():
        if k in META_KEYS:
            continue
        find_sources(v, out, "{}.{}".format(path, k))


def build_anchors(segments):
    anchors = []
    for i, seg in enumerate(segments, 1):
        anchors.append({
            "anchor_id": "s{}".format(i),
            "locator": seg["locator"],
            "source_id": seg.get("source_id"),
            "text": seg["text"],
            "synthetic": not any(seg["locator"].startswith(k + "=") for k in ID_KEYS),
        })
    return anchors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    with open(args.case, encoding="utf-8") as f:
        case = json.load(f)

    segments = []
    collect_segments(case, "root", segments)
    anchors = build_anchors(segments)

    sources = []
    find_sources(case, sources)

    candidates = []
    for a in anchors:
        hits = SPLIT_HINT_RE.findall(a["text"])
        nums = NUM_RE.findall(a["text"])
        candidates.append({
            "anchor_id": a["anchor_id"],
            "locator": a["locator"],
            "split_hints": sorted(set(h.lower() for h in hits)),
            "numbers": nums,
            "char_count": len(a["text"]),
        })

    contract = case.get("output_contract") or {}
    if isinstance(contract, dict):
        contract_keys = sorted(contract.get("required") or contract.keys())
    else:
        contract_keys = sorted(contract) if isinstance(contract, list) else []

    with open(os.path.join(args.out, "anchors.json"), "w", encoding="utf-8") as f:
        json.dump({"anchor_count": len(anchors), "anchors": anchors}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "source_candidates.json"), "w", encoding="utf-8") as f:
        json.dump({"count": len(sources), "sources": sources}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "candidates.json"), "w", encoding="utf-8") as f:
        json.dump({
            "candidates": candidates,
            "output_contract_keys": contract_keys,
            "case_id": case.get("case_id"),
        }, f, ensure_ascii=False, indent=2)

    lines = [
        "# 案例摸底清单",
        "",
        "- case_id: `{}`".format(case.get("case_id")),
        "- 锚点数: {}".format(len(anchors)),
        "- 稳定 ID 锚点: {}".format(sum(1 for a in anchors if not a["synthetic"])),
        "- 来源候选: {}".format(len(sources)),
        "- output_contract 键: {}".format(", ".join(contract_keys) if contract_keys else "（未声明）"),
        "",
        "## 锚点",
        "",
    ]
    for a in anchors:
        lines.append("- `{}` {} | {}字符 | {}".format(
            a["anchor_id"], a["locator"], len(a["text"]), a["text"][:70].replace("\n", " ")))
    lines += ["", "## 候选断言段（含拆分提示）", ""]
    for c in candidates:
        if c["split_hints"]:
            lines.append("- `{}` 提示词: {} | 数字: {}".format(
                c["anchor_id"], ", ".join(c["split_hints"]), ", ".join(c["numbers"][:6])))
    with open(os.path.join(args.out, "manifest.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print("anchors={} sources={} contract_keys={}".format(len(anchors), len(sources), len(contract_keys)))


if __name__ == "__main__":
    main()
