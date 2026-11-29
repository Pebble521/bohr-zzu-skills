#!/usr/bin/env python3
"""Step 0 摸底：从 case.json 中抽取可读文本与稳定锚点，生成 anchors.json / manifest.md。

用法:
    python inspect_case.py --case /input/case.json --out /app/work

设计原则：
- 不假设官方 case.json 的固定 schema，递归识别材料字段。
- 原文给出的 paragraph_id/block_id/section_id 优先；无 ID 的文本生成 synthetic 锚点并标记。
- 不修改输入，不产出笔记结论。
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

ID_KEYS = ("paragraph_id", "para_id", "block_id", "section_id", "span_id", "id")
TEXT_KEYS = ("text", "content", "body", "paragraph", "sentence", "abstract", "full_text", "value")
SOURCE_KEYS = ("source_id", "paper_id", "doc_id", "document_id", "file_id")
MATERIAL_KEYS = ("materials", "documents", "papers", "sources", "paragraphs", "sections",
                 "material", "document", "paper", "input", "inputs", "content", "body")
SKIP_KEYS = {"output_contract", "case_id", "id", "task", "question", "instruction", "answer"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).strip()


def short_hash(s: str, n: int = 6) -> str:
    return hashlib.sha1(norm(s).encode("utf-8")).hexdigest()[:n]


def pick_source(obj: dict, inherited: str) -> str:
    for k in SOURCE_KEYS:
        if k in obj and obj[k] not in (None, ""):
            return str(obj[k])
    return inherited


def add_anchor(anchors, seen, anchor_id, source_id, text, synthetic=False, locator=None, extra=None):
    text = norm(text)
    if len(text) < 2:
        return
    key = (str(source_id or "default"), str(anchor_id), text)
    if key in seen:
        return
    seen.add(key)
    rec = {
        "anchor_id": str(anchor_id),
        "source_id": str(source_id or "default"),
        "text": text,
        "synthetic": bool(synthetic),
        "locator": locator or ("paragraph_id=" + str(anchor_id) if not synthetic else "auto"),
    }
    if extra:
        rec["extra"] = extra
    anchors.append(rec)


def walk(node, anchors, seen, inherited_source, counter, depth=0):
    if depth > 40:
        return
    if isinstance(node, str):
        return
    if isinstance(node, list):
        for item in node:
            walk(item, anchors, seen, inherited_source, counter, depth + 1)
        return
    if not isinstance(node, dict):
        return

    source = pick_source(node, inherited_source)

    # 有稳定 ID + 文本：优先作为原文锚点
    anchor_id = None
    for k in ID_KEYS:
        if k in node and node[k] not in (None, ""):
            id_key = k
            anchor_id = node[k]
            break
    if anchor_id is not None:
        for k in TEXT_KEYS:
            v = node.get(k)
            if isinstance(v, str) and norm(v):
                add_anchor(anchors, seen, anchor_id, source, v,
                           synthetic=any(str(anchor_id).startswith(p) for p in ("auto", "synthetic")),
                           locator=id_key + "=" + str(anchor_id))
                break

    # 遍历其余字段
    for k, v in node.items():
        if k in SKIP_KEYS and k != "content":
            continue
        if isinstance(v, str):
            if k in TEXT_KEYS and norm(v):
                if anchor_id is None:
                    counter[0] += 1
                    add_anchor(anchors, seen,
                               "auto:{}:{}".format(short_hash(v), counter[0]),
                               source, v, synthetic=True, locator="auto:" + k)
            continue
        if isinstance(v, (list, dict)):
            walk(v, anchors, seen, source, counter, depth + 1)


def extract_case_id(data):
    for k in ("case_id", "caseId", "id"):
        if isinstance(data, dict) and data.get(k) not in (None, ""):
            return str(data[k])
    return "unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True, help="case.json 路径")
    ap.add_argument("--out", required=True, help="工作目录，输出 anchors.json 与 manifest.md")
    args = ap.parse_args()

    case_path = Path(args.case)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    with case_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    anchors, seen = [], set()
    walk(data, anchors, seen, "default", [0])

    payload = {
        "case_id": extract_case_id(data),
        "source_case": str(case_path),
        "anchor_count": len(anchors),
        "synthetic_count": sum(1 for a in anchors if a["synthetic"]),
        "source_ids": sorted({a["source_id"] for a in anchors}),
        "anchors": anchors,
    }
    (out_dir / "anchors.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 输入材料清单（自动生成）",
        "",
        "- case_id: {}".format(payload["case_id"]),
        "- 锚点总数: {}".format(payload["anchor_count"]),
        "- 其中 synthetic（临时生成）: {}".format(payload["synthetic_count"]),
        "- source_id: {}".format(", ".join(payload["source_ids"]) or "无"),
        "",
        "> synthetic 锚点不是原文 ID，使用时必须写入 uncertainty。",
        "",
    ]
    for a in anchors[:200]:
        preview = a["text"][:120].replace("\n", " ")
        flag = " [synthetic]" if a["synthetic"] else ""
        lines.append("- `{}` ({}) {}{}".format(a["anchor_id"], a["source_id"], preview, flag))
    if len(anchors) > 200:
        lines.append("- ... 其余 {} 条见 anchors.json".format(len(anchors) - 200))
    (out_dir / "manifest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({"anchors": payload["anchor_count"],
                      "synthetic": payload["synthetic_count"],
                      "sources": payload["source_ids"],
                      "out": str(out_dir)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
