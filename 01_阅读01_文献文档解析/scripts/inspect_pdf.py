#!/usr/bin/env python3
"""Step 0：从 PDF 抽取带坐标的文本块；无 PyMuPDF 时降级为读取已有坐标块。

输出：
  <out>/blocks.json   每块 {page,bbox,text,type}，供 reorder.py 使用
  <out>/manifest.md   人可读摸底报告（页眉页脚候选、页数、文字层）

用法:
    python inspect_pdf.py --pdf /input/paper.pdf --out /app/work
    # 无 PDF 或测试时，直接给坐标块 JSON：
    python inspect_pdf.py --blocks-json examples/sample_blocks.json --out /app/work

依赖: PyMuPDF（可选，仅 --pdf 时需要）。缺失时不伪造解析结果。
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

TYPE_PATTERNS = [
    ("abstract", re.compile(r"^\s*abstract\b", re.I)),
    ("caption", re.compile(r"^\s*(figure|fig\.|table|图|表)\s*\d", re.I)),
    ("reference", re.compile(r"^\s*\[\s*\d+\s*\]")),
]


def guess_type(text):
    for name, pat in TYPE_PATTERNS:
        if pat.search(text):
            return name
    return "paragraph"


def extract_with_pymupdf(pdf_path):
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return None, "PyMuPDF 未安装"
    blocks, pages = [], {}
    with fitz.open(pdf_path) as doc:
        if doc.needs_pass:
            return None, "PDF 已加密，需要可读取的原件"
        for pi, page in enumerate(doc, 1):
            # Fitz 的提取坐标未旋转，页尺寸使用同一坐标空间。
            bounds = fitz.Rect(0, 0, page.cropbox.width, page.cropbox.height)
            page_blocks = []
            for x0, y0, x1, y1, raw, _, kind in page.get_text("blocks"):
                text = raw.strip()
                if kind == 0 and text:
                    page_blocks.append({"page": pi, "bbox": [round(x, 2) for x in (x0,y0,x1,y1)],
                                        "text": text, "type": guess_type(text)})
            blocks.extend(page_blocks)
            chars = sum(len(re.sub(r"\s+", "", block["text"])) for block in page_blocks)
            image_fraction = max(
                ((fitz.Rect(image["bbox"]) & bounds).get_area() / bounds.get_area()
                 for image in page.get_image_info()), default=0.0
            )
            if not chars:
                route = "visual_only"
            elif image_fraction >= 0.5 or chars < 80:
                route = "visual_review"
            else:
                route = "text"
            pages[str(pi)] = {"width": bounds.width, "height": bounds.height,
                              "rotation": page.rotation, "text_chars": chars,
                              "largest_image_fraction": round(image_fraction, 3), "route": route}
    text_pages = sum(meta["text_chars"] > 0 for meta in pages.values())
    layer = "no" if not text_pages else ("yes" if text_pages == len(pages) else "partial")
    return {"blocks": blocks, "pages": pages, "page_count": len(pages), "text_layer": layer}, None


def detect_header_footer(blocks, pages, min_repeat=3):
    """检测在 >=min_repeat 页页顶/页底重复出现的短文本。"""
    cand = defaultdict(set)
    for b in blocks:
        text = b.get("text", "").strip()
        if not text or len(text) > 120:
            continue
        pm = pages.get(str(b["page"]), {})
        ph = pm.get("height") or b["bbox"][3]
        y0, y1 = b["bbox"][1], b["bbox"][3]
        if y0 < ph * 0.10 or y1 > ph * 0.90:
            cand[text].add(b["page"])
    return [{"text": t, "pages": sorted(ps), "reason": "在 {} 页页顶/页底重复出现".format(len(ps))}
            for t, ps in cand.items() if len(ps) >= min_repeat]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", default=None)
    ap.add_argument("--blocks-json", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--case", default=None)
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    deps = {}

    if args.blocks_json:
        doc = json.loads(Path(args.blocks_json).read_text(encoding="utf-8"))
        deps["source"] = "blocks-json: " + args.blocks_json
    elif args.pdf:
        doc, err = extract_with_pymupdf(args.pdf)
        if doc is None:
            print(json.dumps({"error": err,
                              "hint": "安装 PyMuPDF: pip install pymupdf；或提供 --blocks-json。"},
                             ensure_ascii=False))
            return 3
        deps["source"] = "pdf: " + args.pdf
    else:
        print(json.dumps({"error": "需要 --pdf 或 --blocks-json"}, ensure_ascii=False))
        return 2

    if args.case:
        try:
            case = json.loads(Path(args.case).read_text(encoding="utf-8"))
            doc["case_id"] = case.get("case_id", doc.get("case_id"))
        except Exception:
            pass

    # 分配稳定 block_id（按页序+页内序号），供 reorder / result / verify 对齐
    counter = defaultdict(int)
    for b in doc.get("blocks", []):
        p = b.get("page", 0)
        counter[p] += 1
        b["block_id"] = "p{}b{}".format(p, counter[p])

    hf = detect_header_footer(doc.get("blocks", []), doc.get("pages", {}))
    doc["header_footer_candidates"] = hf
    # 把命中候选的块就地标记为 header_footer，使 --pdf 路径真正把页眉页脚分离到 non_body
    hf_texts = {x["text"] for x in hf}
    for b in doc.get("blocks", []):
        if b.get("type") == "header_footer":
            continue
        if (b.get("text") or "").strip() in hf_texts:
            pm = doc.get("pages", {}).get(str(b.get("page")), {})
            ph = pm.get("height") or b["bbox"][3]
            if b["bbox"][1] < ph * 0.10 or b["bbox"][3] > ph * 0.90:
                b["type"] = "header_footer"
    doc["dependencies"] = deps

    (out_dir / "blocks.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 摸底报告（Step 0）", "",
        "- 来源: {}".format(deps.get("source")),
        "- case_id: {}".format(doc.get("case_id")),
        "- 页数: {}".format(doc.get("page_count", len(doc.get("pages", {})))),
        "- 文字层: {}".format(doc.get("text_layer", "unknown")),
        "- 块数: {}".format(len(doc.get("blocks", []))),
        "- 页眉页脚候选: {}".format(len(hf)), "",
        "## 页眉页脚候选", "",
    ]
    for x in hf:
        lines.append("- p{}: {} — {}".format(",".join(map(str, x["pages"])), x["text"][:60], x["reason"]))
    lines += ["", "## 建议回看原件的页", ""]
    for page, meta in doc.get("pages", {}).items():
        if meta.get("route") in {"visual_only", "visual_review"}:
            lines.append(f"- p{page} {meta['route']}，文字 {meta['text_chars']} 个字符，最大图像覆盖 {meta['largest_image_fraction']:.0%}")
    lines += ["", "## 前 20 块", ""]
    for b in doc.get("blocks", [])[:20]:
        lines.append("- p{} {} {} [{}] {}".format(
            b["page"], b.get("type"), b["bbox"], b.get("column", "-"),
            str(b.get("text", ""))[:50].replace("\n", " ")))
    (out_dir / "manifest.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "blocks": len(doc.get("blocks", [])),
        "pages": doc.get("page_count", len(doc.get("pages", {}))),
        "text_layer": doc.get("text_layer", "unknown"),
        "header_footer_candidates": len(hf),
        "out": str(out_dir),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
