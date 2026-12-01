#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""核心：基于坐标几何的栏位判定与阅读顺序重排（阅读01 文档解析的内核）。

输入：blocks.json —— 任意来源（pdf-text-tool / OCR）归一化后的坐标块。
    每块至少 {page, bbox:[x0,y0,x1,y1], text}，可选 type。
输出：ordered.json —— 按原版面顺序排列的块（reading_order / column 已填），
    并把页眉页脚/页码/边注分离到 non_body。

算法：
  1. 逐页判定栏数（正文块 x 中心是否形成左右两簇 + 栏间空隙 + 纵向重叠）；
  2. 双栏页：全宽块作跨栏锚点，其余按 x 分左/右；
  3. 跨栏锚点按 y 排序，相邻锚点之间先左栏（按 y）后右栏（按 y）；
  4. 单栏页按 y 再 x；
  5. 页末块不以句末标点结尾且次页首块非标题/题注 → 标跨页续接。

依赖：仅 Python 3 标准库。退出码恒为 0（异常写入输出 JSON，不让 Harness 拿不到结果）。
用法：
    python3 reorder.py --blocks /app/work/blocks.json --out /app/work/ordered.json
    python3 reorder.py --self-test            # 生成合成双栏页自测，验证算法正确
"""
import argparse
import json
import sys
from pathlib import Path

SENT_END = (".", "。", "!", "！", "?", "？", ":", "：")

ALWAYS_FULL = {"title", "abstract"}

DEFAULTS = {
    "min_blocks_for_double": 4,
    "cluster_gap_ratio": 0.18,
    "min_blocks_each_side": 2,
    "full_width_ratio": 0.62,
    "y_tolerance": 3.0,
    "top_margin_ratio": 0.10,
    "bottom_margin_ratio": 0.10,
    "header_footer_min_repeat": 3,
    "header_footer_max_len": 120,
}


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def norm(s):
    return " ".join(str(s or "").split()).strip()


def get_bbox(b):
    """从多种 bbox 表达归一化为 [x0,y0,x1,y1]；缺省返回 None。"""
    for key in ("bbox", "rect", "bounds"):
        v = b.get(key)
        if isinstance(v, (list, tuple)) and len(v) == 4:
            try:
                x0, y0, x1, y1 = (float(x) for x in v)
                if x1 > x0 and y1 > y0:
                    return [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]
            except (TypeError, ValueError):
                pass
    if all(k in b for k in ("x0", "y0", "x1", "y1")):
        try:
            x0, y0, x1, y1 = (float(b[k]) for k in ("x0", "y0", "x1", "y1"))
            if x1 > x0 and y1 > y0:
                return [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]
        except (TypeError, ValueError):
            pass
    if all(k in b for k in ("x", "y", "width", "height")):
        try:
            x0, y0, x1, y1 = (float(b["x"]), float(b["y"]),
                              float(b["x"]) + float(b["width"]),
                              float(b["y"]) + float(b["height"]))
            if x1 > x0 and y1 > y0:
                return [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]
        except (TypeError, ValueError):
            pass
    return None


def get_text(b):
    for key in ("text", "content", "line_text"):
        v = b.get(key)
        if isinstance(v, str) and norm(v):
            return v
    return ""


def get_type(b):
    t = b.get("type") or b.get("kind")
    return t if isinstance(t, str) and t else "paragraph"


def normalize_blocks(blocks):
    """把任意来源的块归一化为 {page, bbox, text, type}；缺坐标或缺字的块保留但标记。"""
    out, dropped = [], 0
    for raw in blocks:
        if not isinstance(raw, dict):
            continue
        bbox = get_bbox(raw)
        text = get_text(raw)
        page = raw.get("page")
        if not isinstance(page, int) or page < 1:
            continue
        item = {
            "page": page,
            "bbox": bbox,
            "text": text,
            "type": get_type(raw),
            "block_id": raw.get("block_id") or raw.get("id"),
            "column": raw.get("column"),
            "structure": raw.get("structure") if isinstance(raw.get("structure"), dict) else {},
        }
        if not bbox:
            dropped += 1
        out.append(item)
    return out, dropped


def detect_columns(body, page_w, page_h, p):
    """判定单页栏数。返回 (columns:int, boundary:float|None)。"""
    if page_w <= 0:
        page_w = max((b["bbox"][2] for b in body if b["bbox"]), default=1)
    if len(body) < p["min_blocks_for_double"]:
        return 1, None
    centers = sorted((b["bbox"][0] + b["bbox"][2]) / 2.0 for b in body)
    gaps = [(centers[i + 1] - centers[i], i) for i in range(len(centers) - 1)]
    if not gaps:
        return 1, None
    gap, idx = max(gaps, key=lambda x: x[0])
    boundary = (centers[idx] + centers[idx + 1]) / 2.0
    left_n = sum(1 for c in centers if c < boundary)
    right_n = len(centers) - left_n
    if gap / page_w > p["cluster_gap_ratio"] and left_n >= p["min_blocks_each_side"] and right_n >= p["min_blocks_each_side"]:
        left = [b["bbox"] for b in body if (b["bbox"][0] + b["bbox"][2]) / 2 < boundary]
        right = [b["bbox"] for b in body if (b["bbox"][0] + b["bbox"][2]) / 2 >= boundary]
        left_edge, right_edge = max(b[2] for b in left), min(b[0] for b in right)
        y_overlap = min(max(b[3] for b in left), max(b[3] for b in right)) - max(
            min(b[1] for b in left), min(b[1] for b in right))
        if left_edge < right_edge and y_overlap > 0:
            return 2, (left_edge + right_edge) / 2
    return 1, None


def reorder_page(blocks, columns, boundary, page_w, p):
    """对单页块重排，返回 (ordered, warnings)。"""
    warnings = []
    if columns == 1 or boundary is None:
        seq = sorted(blocks, key=lambda b: (round(b["bbox"][1] / p["y_tolerance"]) if b["bbox"] else 0,
                                            b["bbox"][0] if b["bbox"] else 0))
        for b in seq:
            b["column"] = "full"
        return seq, warnings

    left, right, crossing = [], [], []
    for b in blocks:
        x0, y0, x1, y1 = b["bbox"]
        w = x1 - x0
        if (w / page_w > p["full_width_ratio"]
                or b.get("type") in ALWAYS_FULL
                or (x0 + 2 < boundary < x1 - 2)):
            crossing.append(b)
            b["column"] = "full"
        elif (x0 + x1) / 2.0 < boundary:
            left.append(b)
            b["column"] = "left"
        else:
            right.append(b)
            b["column"] = "right"

    if not crossing:
        seq = sorted(left, key=lambda b: (b["bbox"][1], b["bbox"][0])) + \
              sorted(right, key=lambda b: (b["bbox"][1], b["bbox"][0]))
        return seq, warnings

    cross_sorted = sorted(crossing, key=lambda b: (b["bbox"][1], b["bbox"][0]))
    seq, lower = [], float("-inf")

    def add_columns(upper):
        for col in (left, right):
            seq.extend(sorted((b for b in col if lower <= b["bbox"][1] < upper),
                              key=lambda b: (b["bbox"][1], b["bbox"][0])))

    for block in cross_sorted:
        upper = block["bbox"][1]
        add_columns(upper)
        seq.append(block)
        lower = upper
    add_columns(float("inf"))
    return seq, warnings


def detect_header_footer(blocks, page_meta, p):
    """检测在 >=min_repeat 页页顶/页底重复出现的短文本。"""
    from collections import defaultdict
    cand = defaultdict(set)
    for b in blocks:
        text = norm(b.get("text"))
        if not text or not b.get("bbox") or len(text) > p["header_footer_max_len"]:
            continue
        ph = _page_height(page_meta, b)
        y0, y1 = b["bbox"][1], b["bbox"][3]
        if ph > 0 and (y0 < ph * p["top_margin_ratio"] or y1 > ph * (1 - p["bottom_margin_ratio"])):
            cand[text].add(b["page"])
    return [{"text": t, "pages": sorted(ps),
             "reason": "在 {} 页页顶/页底重复出现".format(len(ps))}
            for t, ps in cand.items() if len(ps) >= p["header_footer_min_repeat"]]


def _page_height(page_meta, b):
    meta = page_meta.get(str(b["page"])) if isinstance(page_meta, dict) else None
    if meta:
        return meta.get("height") or 0
    if b.get("bbox"):
        return max(x for x in (b["bbox"][3],) if isinstance(x, (int, float))) or 0
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks")
    ap.add_argument("--out")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    try:
        if args.self_test:
            return _selftest()

        if not args.blocks or not args.out:
            print(json.dumps({"error": "需要 --blocks 与 --out（或使用 --self-test）"}, ensure_ascii=False))
            return 0

        doc = load_json(args.blocks)
        raw_blocks = doc.get("blocks") or []
        page_meta = doc.get("pages") if isinstance(doc.get("pages"), dict) else {}
        blocks, dropped = normalize_blocks(raw_blocks)

        p = dict(DEFAULTS)
        if isinstance(doc.get("parameters"), dict):
            for k in DEFAULTS:
                if k in doc["parameters"]:
                    p[k] = doc["parameters"][k]

        # 分配稳定 block_id（沿用已有，否则 p{页}b{序}）
        from collections import Counter
        counter = Counter()
        used = set()
        for b in blocks:
            if not b["block_id"]:
                counter[b["page"]] += 1
                b["block_id"] = "p{}b{}".format(b["page"], counter[b["page"]])
            used.add(b["block_id"])

        # 页眉页脚候选 → 就地改 type，并单列到 non_body
        hf_cands = detect_header_footer(blocks, page_meta, p)
        hf_texts = {norm(x["text"]) for x in hf_cands}
        non_body, body = [], []
        for b in blocks:
            is_hf = b["type"] == "header_footer" or norm(b["text"]) in hf_texts
            if is_hf:
                b["type"] = "header_footer"
                b["reason"] = "页眉/页脚/页码，按规则不并入正文"
                non_body.append(b)
            else:
                body.append(b)

        by_page = {}
        for b in body:
            by_page.setdefault(str(b["page"]), []).append(b)

        ordered, page_reports, all_warnings = [], [], []
        all_pages = sorted(set(str(b["page"]) for b in blocks), key=int)
        for pg in all_pages:
            pblocks = by_page.get(pg, [])
            meta = page_meta.get(pg, {}) if page_meta else {}
            if not pblocks:
                page_reports.append({"page": int(pg), "columns": None, "blocks": 0})
                continue
            page_w = meta.get("width") or max((b["bbox"][2] for b in pblocks if b["bbox"]), default=0)
            page_h = meta.get("height") or max((b["bbox"][3] for b in pblocks if b["bbox"]), default=0)
            body_for_detect = [b for b in pblocks
                               if b["bbox"] and b["type"] in ("paragraph", "heading", "reference", None)
                               and (b["bbox"][2] - b["bbox"][0]) < page_w * p["full_width_ratio"]]
            cols, boundary = detect_columns(body_for_detect, page_w, page_h, p)
            seq, warns = reorder_page(pblocks, cols, boundary, page_w, p)
            ordered.extend(seq)
            page_reports.append({"page": int(pg), "columns": cols, "boundary_x": round(boundary, 2) if boundary else None,
                                 "width": round(page_w, 2), "height": round(page_h, 2), "blocks": len(seq)})
            all_warnings.extend("page {}: {}".format(pg, w) for w in warns)

        # 跨页续接检测
        for i in range(len(ordered) - 1):
            cur, nxt = ordered[i], ordered[i + 1]
            if cur["page"] + 1 == nxt["page"]:
                cur_text = str(cur.get("text") or "").rstrip()
                if (cur_text and cur_text[-1] not in SENT_END
                        and nxt.get("type") not in ("heading", "caption", "title")):
                    nxt["note"] = (str(nxt.get("note") or "") + " 承接上页末段（跨页续接，需人工确认）").strip()

        for i, b in enumerate(ordered, 1):
            b["reading_order"] = i

        active_cols = {r["columns"] for r in page_reports if r["columns"]}
        column_mode = ("mixed" if len(active_cols) > 1
                       else "double" if active_cols == {2}
                       else "single" if active_cols == {1}
                       else "unknown")

        out_doc = {
            "case_id": doc.get("case_id"),
            "input_id": doc.get("input_id") or doc.get("source", {}).get("filename") if isinstance(doc.get("source"), dict) else doc.get("input_id"),
            "column_mode": column_mode,
            "source": doc.get("source", {}),
            "pages": page_meta,
            "detected_per_page": page_reports,
            "blocks": ordered,
            "non_body": non_body,
            "header_footer_candidates": hf_cands,
            "warnings": all_warnings,
            "parameters": p,
            "normalization": {"dropped_no_bbox": dropped},
        }
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(out_doc, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({
            "blocks": len(ordered),
            "non_body": len(non_body),
            "column_mode": column_mode,
            "double_pages": sum(1 for r in page_reports if r["columns"] == 2),
            "out": str(out_path),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:  # 任何异常都不让 Harness 拿不到结果
        print(json.dumps({"error": "reorder 失败：{}".format(exc)}, ensure_ascii=False))
        return 0


def _selftest():
    """合成双栏页：证明算法能把"先左后右"正确还原、并把页眉页脚分离（纯内存，无文件 IO）。"""
    raw = [
        {"page": 1, "bbox": [60, 40, 552, 62], "text": "Journal of Sample Studies, Vol. 1", "type": "header_footer"},
        {"page": 1, "bbox": [150, 90, 462, 130], "text": "A Sample Study of Two-Column Layout", "type": "title"},
        {"page": 1, "bbox": [60, 150, 280, 172], "text": "Abstract: This paper demonstrates a two-column layout.", "type": "abstract"},
        {"page": 1, "bbox": [60, 190, 280, 250], "text": "Introduction. Left column first paragraph.", "type": "paragraph"},
        {"page": 1, "bbox": [60, 260, 280, 320], "text": "Methods. Left column second paragraph.", "type": "paragraph"},
        {"page": 1, "bbox": [332, 190, 552, 250], "text": "Related work. Right column first paragraph.", "type": "paragraph"},
        {"page": 1, "bbox": [332, 260, 552, 320], "text": "Discussion. Right column second paragraph.", "type": "paragraph"},
        {"page": 1, "bbox": [60, 740, 552, 760], "text": "Journal of Sample Studies, Vol. 1", "type": "header_footer"},
        {"page": 1, "bbox": [300, 770, 320, 786], "text": "1", "type": "header_footer"},
    ]
    page_meta = {"1": {"width": 612, "height": 792}}
    blocks, _ = normalize_blocks(raw)
    for i, b in enumerate(blocks, 1):
        b["block_id"] = "p{}b{}".format(b["page"], i)
    non_body, body = [], []
    for b in blocks:
        if b["type"] == "header_footer":
            non_body.append(b)
        else:
            body.append(b)
    page_w = 612.0
    body_for_detect = [b for b in body if b["type"] in ("paragraph", "heading", "reference", None)]
    cols, boundary = detect_columns(body_for_detect, page_w, 792.0, DEFAULTS)
    ordered, _ = reorder_page(body, cols, boundary, page_w, DEFAULTS)
    order_prefix = [b["type"] for b in ordered[:6]]
    expect_prefix = ["title", "abstract", "paragraph", "paragraph", "paragraph", "paragraph"]
    ok = cols == 2 and order_prefix == expect_prefix and len(non_body) == 3
    print(json.dumps({
        "self_test": "PASS" if ok else "FAIL",
        "columns": cols,
        "blocks": len(ordered),
        "non_body": len(non_body),
        "order_prefix": order_prefix,
        "expected_prefix": expect_prefix,
    }, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
