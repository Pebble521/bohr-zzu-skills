#!/usr/bin/env python3
"""Run the PDF pipeline and save an evidence-linked working result for document review."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def run(name, *args):
    return subprocess.run([sys.executable, str(HERE / name), *map(str, args)],
                          check=False).returncode


def make_result(case, ordered):
    blocks, uncertainty = [], []
    source = ordered.get("source", {})
    pages = ordered.get("detected_per_page", [])
    for row in pages:
        if row.get("route") in {"visual_only", "visual_review"}:
            uncertainty.append({"item": f"PDF 物理页 {row['page']}",
                                "reason": "需核对扫描文字、读序或图片与题注",
                                "action": "回看原页，补录可证实的区块"})
    for page, meta in ordered.get("pages", {}).items():
        if meta.get("structure_warning"):
            uncertainty.append({"item": f"PDF 物理页 {page} 的表格",
                                "reason": meta["structure_warning"], "action": "根据原页核对单元格"})
    for block in ordered.get("blocks", []):
        item = dict(block)
        page, bid = item["page"], item["block_id"]
        text = item.get("text") or ""
        short_quote = text.splitlines()[0].split(" | ")[0][:100] if text else ""
        item.setdefault("structure", {})
        item["unreadable"] = not bool(text.strip())
        item["evidence"] = {"locator": f"page={page}&block={bid}", "anchor_text": short_quote}
        if item["unreadable"]:
            item["note"] = item.get("note") or "原始区块未抽出可核文字"
            uncertainty.append({"item": bid, "reason": item["note"], "action": "回看原页"})
        if item["type"] == "table":
            uncertainty.append({"item": bid, "reason": "自动表格候选的表头、空单元格和行列尚需原件确认",
                                "action": "对照原页核验；同步修正已核准的工作清单"})
        if item["type"] == "heading":
            item["level"] = item["structure"].get("level")
        blocks.append(item)
    if not blocks:
        uncertainty.append({"item": "正文章节", "reason": "未得到可核正文", "action": "核对 PDF 访问和文字层"})
    return {
        "case_id": case.get("case_id"),
        "input_id": case.get("input_id") or source.get("filename") or case.get("case_id"),
        "status": "partial" if blocks else "cannot_determine",
        "status_reason": "已生成来源可核的初稿，待回看版面与题面所需结构" if blocks else "未读取可核正文",
        "source": source,
        "layout": {"column_mode": ordered.get("column_mode", "unknown"), "detected_per_page": pages,
                   "image_regions": {p: m["image_regions"] for p, m in ordered.get("pages", {}).items()
                                     if m.get("image_regions")}},
        "blocks": blocks,
        "non_body": ordered.get("non_body", []),
        "uncertainty": uncertainty,
        "changes": [],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    ordered = args.work / "ordered.json"
    case = load(args.case)
    code = run("inspect_pdf.py", "--pdf", args.pdf, "--case", args.case, "--out", args.work)
    if not code:
        code = run("reorder.py", "--blocks", args.work / "blocks.json", "--out", ordered)
    if code:
        return code
    result = make_result(case, load(ordered))
    (args.out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    lines = [f"# {result['source'].get('filename', '解析初稿')}", ""]
    for block in result["blocks"]:
        lines.extend([f"### 物理页 {block['page']} · {block['block_id']} · {block['type']}", "",
                      block["text"], ""])
    (args.out / "parsed.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"saved {len(result['blocks'])} source blocks to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
