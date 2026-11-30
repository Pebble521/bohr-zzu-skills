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
import shutil
import subprocess
from xml.etree import ElementTree as ET
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

TYPE_PATTERNS = [
    ("abstract", re.compile(r"^\s*abstract\b", re.I)),
    ("caption", re.compile(r"^\s*(figure|fig\.|table|图|表)\s*\d", re.I)),
    ("reference", re.compile(r"^\s*\[\s*\d+\s*\]")),
]


HEADING_RE = re.compile(
    r"^(?:(?:\d+(?:\.\d+)*|[IVX]+)[.)]?\s+)?(?:introduction|background|materials and methods|"
    r"methods|results|discussion|conclusions?|references|acknowledg(?:e)?ments|appendix|"
    r"引言|背景|材料与方法|方法|结果|讨论|结论|参考文献|附录|致谢)$", re.I
)
FORMULA_RE = re.compile(r"^.{1,65}\s*(?:=|≤|≥|≈)\s*.{1,100}$")


def guess_type(text):
    one_line = " ".join(text.split())
    if len(one_line) < 100 and (HEADING_RE.fullmatch(one_line) or
            (re.match(r"^\d+(?:\.\d+)+[.)]?\s+\D", one_line) and not one_line.endswith((".", "。")))):
        return "heading"
    if len(text.splitlines()) == 1 and FORMULA_RE.fullmatch(text):
        left = re.split(r"[=≤≥≈]", one_line, maxsplit=1)[0]
        if len(left.split()) <= 4:
            return "formula"
    for name, pat in TYPE_PATTERNS:
        if pat.search(text):
            return name
    return "paragraph"


def structure_for(text, subtype):
    if subtype == "heading":
        number = re.match(r"^(\d+(?:\.\d+)*)[.)]?\s+", text)
        if number:
            return {"number": number[1], "level": number[1].count(".") + 1}
    if subtype == "formula":
        number = re.search(r"\(\s*(\d+[a-z]?)\s*\)\s*$", text)
        return {"literal": text, "formula_id": number[1] if number else None}
    return {}


def block_record(page, bbox, text):
    subtype = guess_type(text)
    return {"page": page, "bbox": [round(x, 2) for x in bbox], "text": text,
            "type": subtype, "structure": structure_for(text, subtype)}


def finish_document(pdf_path, blocks, pages, extractor):
    text_pages = sum(meta["text_chars"] > 0 for meta in pages.values())
    layer = "no" if not text_pages else ("yes" if text_pages == len(pages) else "partial")
    source = {"filename": Path(pdf_path).name, "page_count": len(pages), "text_layer": layer,
              "extractor": extractor}
    return {"blocks": blocks, "pages": pages, "page_count": len(pages), "text_layer": layer,
            "source": source}


def extract_tables(page, page_number, drawings):
    if not drawings or not hasattr(page, "find_tables"):
        return []
    tables = []
    for table in page.find_tables(paths=drawings).tables:
        matrix = table.extract()
        if table.row_count < 2 or table.col_count < 2 or not any(any(row) for row in matrix):
            continue
        kept_columns = [
            j for j in range(table.col_count)
            if any(row[j] for row in matrix)
            or any(bbox is not None and bbox[2] - bbox[0] > 4 for bbox in
                   (row.cells[j] for row in table.rows))
        ]
        if len(kept_columns) < 2:
            continue
        cells = []
        for i, row in enumerate(matrix):
            for column, j in enumerate(kept_columns, 1):
                bbox = table.rows[i].cells[j]
                cells.append({"row": i + 1, "column": column, "text": row[j],
                              "bbox": [round(n, 2) for n in bbox] if bbox else None})
        matrix = [[row[j] for j in kept_columns] for row in matrix]
        literal = "\n".join(" | ".join(x or "" for x in row) for row in matrix)
        tables.append({"page": page_number, "type": "table", "text": literal,
                       "bbox": [round(x, 2) for x in table.bbox],
                       "structure": {"rows": matrix, "cells": cells,
                                     "merged_cells": None, "extraction_status": "candidate", "header_names": [table.header.names[j] for j in kept_columns if j < len(table.header.names)]}})
    return tables


def mark_title(page, fitz, blocks):
    fields = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]
    sizes = {}
    for group in fields:
        spans = [span["size"] for line in group.get("lines", []) for span in line["spans"]
                 if len(span["text"].strip()) > 3]
        if spans:
            sizes[tuple(round(x, 2) for x in group["bbox"])] = median(spans)
    if len(sizes) < 4:
        return
    usual = median(sizes.values())
    candidates = [b for b in blocks if b["type"] == "paragraph"
                  and 0.04 * page.cropbox.height < b["bbox"][1] < 0.48 * page.cropbox.height
                  and 16 < len(b["text"]) < 240 and len(b["text"].splitlines()) <= 5
                  and sizes.get(tuple(b["bbox"]), 0) >= usual * 1.35]
    if candidates:
        best = max(candidates, key=lambda b: (sizes[tuple(b["bbox"])], -b["bbox"][1]))
        best["type"] = "title"
        best["note"] = "基于首面字号与位置定位，需回看确认"


def extract_with_pymupdf(pdf_path):
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            return None, "PyMuPDF 未安装"
    blocks, pages = [], {}
    with fitz.open(pdf_path) as doc:
        if doc.needs_pass:
            return None, "PDF 已加密，需要可读取的原件"
        for pi, page in enumerate(doc, 1):
            bounds = fitz.Rect(0, 0, page.cropbox.width, page.cropbox.height)
            page_blocks = []
            for x0, y0, x1, y1, raw, _, kind in page.get_text("blocks"):
                text = raw.strip()
                if kind == 0 and text:
                    page_blocks.append(block_record(pi, (x0, y0, x1, y1), text))
            if pi == 1:
                mark_title(page, fitz, page_blocks)
            chars = sum(len(re.sub(r"\s+", "", block["text"])) for block in page_blocks)
            image_regions = [fitz.Rect(img["bbox"]) & bounds for img in page.get_image_info()]
            image_fraction = max((rect.get_area() / bounds.get_area() for rect in image_regions), default=0)
            route = "visual_only" if not chars else "visual_review" if image_fraction >= 0.16 or chars < 80 else "text"
            meta = {"width": bounds.width, "height": bounds.height, "rotation": page.rotation,
                    "text_chars": chars, "largest_image_fraction": round(image_fraction, 3),
                    "route": route, "image_regions": [
                        [round(x, 2) for x in rect] for rect in image_regions if rect.get_area() > 0]}
            if chars:
                try:
                    tables = extract_tables(page, pi, page.get_drawings())
                except (RuntimeError, ValueError, TypeError) as exc:
                    meta["structure_warning"] = "表格检测不可用：" + str(exc)
                    tables = []
                for table in tables:
                    rows = table["structure"]["rows"]
                    if len(rows) >= 45 or len(rows[0]) >= 12:
                        meta["structure_warning"] = "大型或密集表格候选需重新对照行列，已保留原始文字块"
                        continue
                    outer = fitz.Rect(table["bbox"]) + (-2, -2, 2, 2)
                    table_text = re.sub(r"\s+", "", table["text"].replace(" | ", ""))
                    page_blocks = [block for block in page_blocks if not (
                        block["type"] == "paragraph" and outer.contains(fitz.Rect(block["bbox"]))
                        and re.sub(r"\s+", "", block["text"]) in table_text)]
                page_blocks.extend(tables)
            pages[str(pi)] = meta
            blocks.extend(page_blocks)
    return finish_document(pdf_path, blocks, pages, "PyMuPDF"), None


def extract_with_poppler(pdf_path):
    executable = shutil.which("pdftotext")
    if not executable:
        return None, "当前环境没有 pdftotext"
    proc = subprocess.run([executable, "-bbox-layout", "-enc", "UTF-8", str(pdf_path), "-"],
                          capture_output=True, timeout=75, check=False)
    if proc.returncode:
        return None, proc.stderr.decode("utf-8", errors="replace").strip()
    root = ET.fromstring(proc.stdout)
    pages, blocks = {}, []
    for pi, page in enumerate(root.findall(".//{*}page"), 1):
        count = 0
        for block in page.findall(".//{*}block"):
            text = "\n".join(" ".join(word.text or "" for word in line.findall("{*}word"))
                             for line in block.findall("{*}line")).strip()
            if text:
                bbox = [float(block.attrib[k]) for k in ("xMin", "yMin", "xMax", "yMax")]
                blocks.append(block_record(pi, bbox, text))
                count += len(re.sub(r"\s+", "", text))
        pages[str(pi)] = {"width": float(page.attrib["width"]), "height": float(page.attrib["height"]),
                          "text_chars": count, "largest_image_fraction": 0,
                          "route": "visual_review" if count else "visual_only"}
    return finish_document(pdf_path, blocks, pages, "Poppler"), None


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
        try:
            doc, err = extract_with_pymupdf(args.pdf)
            if doc is None and "加密" not in (err or ""):
                doc, fallback_err = extract_with_poppler(args.pdf)
                if doc is None:
                    err = f"{err}；{fallback_err}"
        except (OSError, RuntimeError, ValueError, ET.ParseError, subprocess.TimeoutExpired) as exc:
            doc, err = None, str(exc)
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
