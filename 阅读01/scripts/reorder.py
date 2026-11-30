#!/usr/bin/env python3
"""核心算法：基于坐标几何的栏位判定与阅读顺序重排。

输入 blocks.json（来自 inspect_pdf.py 或人工标注的坐标块），输出 ordered.json。
算法：
  1. 逐页判定栏数（x 中心是否形成左右两簇）；
  2. 双栏页：宽块作跨栏锚点，其余按 x 分左/右；
  3. 跨栏锚点按 y 排序，相邻锚点之间先左栏（按 y）后右栏（按 y）；
  4. 单栏页按 y 再 x；
  5. 检测跨页续接并在 note 标注。

用法:
    python reorder.py --blocks /app/work/blocks.json --out /app/work/ordered.json
    # 可调阈值
    python reorder.py --blocks ... --min-blocks 4 --gap-ratio 0.18 --out ...

依赖: 仅标准库。
"""
import argparse
import json
import sys
from pathlib import Path

SENT_END = (".", "。", "!", "！", "?", "？", ":", "：")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def page_size(block):
    """返回该页尺寸 (w,h)，优先用输入声明，否则从 bbox 推断。"""
    return block


def detect_columns(blocks, page_meta, min_blocks, gap_ratio, full_ratio, min_each):
    """判定单页栏数。返回 (columns:int, boundary_x:float|None, page_w, page_h)。"""
    meta = page_meta.get(str(blocks[0]["page"])) if isinstance(page_meta, dict) else None
    pw = (meta or {}).get("width") or max(b["bbox"][2] for b in blocks)
    ph = (meta or {}).get("height") or max(b["bbox"][3] for b in blocks)

    # 只用正文类块判定栏位
    body = [b for b in blocks if b.get("type") in (None, "paragraph", "heading", "reference")
            and b["bbox"][2] - b["bbox"][0] < pw * 0.62]
    if len(body) < min_blocks:
        return 1, None, pw, ph

    centers = sorted((b["bbox"][0] + b["bbox"][2]) / 2.0 for b in body)
    # 找最大间隙作为潜在分栏线
    gaps = [(centers[i + 1] - centers[i], i) for i in range(len(centers) - 1)]
    if not gaps:
        return 1, None, pw, ph
    gap, idx = max(gaps, key=lambda x: x[0])
    boundary = (centers[idx] + centers[idx + 1]) / 2.0
    left_n = sum(1 for c in centers if c < boundary)
    right_n = len(centers) - left_n

    if gap / pw > gap_ratio and left_n >= min_each and right_n >= min_each:
        left = [b["bbox"] for b in body if (b["bbox"][0] + b["bbox"][2]) / 2 < boundary]
        right = [b["bbox"] for b in body if (b["bbox"][0] + b["bbox"][2]) / 2 >= boundary]
        left_edge, right_edge = max(b[2] for b in left), min(b[0] for b in right)
        y_overlap = min(max(b[3] for b in left), max(b[3] for b in right)) - max(
            min(b[1] for b in left), min(b[1] for b in right))
        if left_edge < right_edge and y_overlap > 0:
            return 2, (left_edge + right_edge) / 2, pw, ph
    return 1, None, pw, ph


def reorder_page(blocks, columns, boundary, pw, ph, full_ratio, y_tol):
    """对单页块重排，返回 (ordered_blocks, warnings)。"""
    warnings = []
    if columns == 1 or boundary is None:
        # 单栏：按 y，再按 x（同一 y 带内）
        sorted_b = sorted(blocks, key=lambda b: (round(b["bbox"][1] / y_tol), b["bbox"][0]))
        for b in sorted_b:
            b["column"] = "full"
        return sorted_b, warnings

    # 双栏
    left, right, crossing = [], [], []
    # 学术 PDF 中 title/abstract 通常跨栏，即使宽度未达阈值也作跨栏锚点
    ALWAYS_FULL = {"title", "abstract"}
    for b in blocks:
        x0, y0, x1, y1 = b["bbox"]
        w = x1 - x0
        if w / pw > full_ratio or b.get("type") in ALWAYS_FULL or (x0 + 2 < boundary < x1 - 2):
            crossing.append(b)
            b["column"] = "full"
        elif (x0 + x1) / 2.0 < boundary:
            left.append(b)
            b["column"] = "left"
        else:
            right.append(b)
            b["column"] = "right"

    if not crossing:
        # 无跨栏锚点：整页先左栏（按 y）后右栏（按 y）
        seq = sorted(left, key=lambda b: (b["bbox"][1], b["bbox"][0])) + \
              sorted(right, key=lambda b: (b["bbox"][1], b["bbox"][0]))
        return seq, warnings

    # 有跨栏锚点：按 y 排序作分割，区间内先左后右
    cross_sorted = sorted(crossing, key=lambda b: (b["bbox"][1], b["bbox"][0]))
    seq = []
    lower = float("-inf")

    def add_columns(upper):
        for column in (left, right):
            seq.extend(sorted((b for b in column if lower <= b["bbox"][1] < upper),
                              key=lambda b: (b["bbox"][1], b["bbox"][0])))

    for block in cross_sorted:
        upper = block["bbox"][1]
        add_columns(upper)
        seq.append(block)
        lower = upper
    add_columns(float("inf"))
    return seq, warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-blocks", type=int, default=4)
    ap.add_argument("--gap-ratio", type=float, default=0.18)
    ap.add_argument("--full-ratio", type=float, default=0.62)
    ap.add_argument("--min-each", type=int, default=2)
    ap.add_argument("--y-tol", type=float, default=3.0)
    args = ap.parse_args()

    doc = load(args.blocks)
    blocks = doc.get("blocks", [])
    page_meta = doc.get("pages", {})
    if not blocks and not page_meta:
        print(json.dumps({"error": "blocks 为空"}, ensure_ascii=False))
        return 2

    by_page = {}
    non_body = []
    for b in blocks:
        # 页眉页脚/页码不进正文顺序，单列到 non_body
        if b.get("type") == "header_footer":
            nb = dict(b)
            nb["reason"] = nb.get("note") or "页眉/页脚/页码，按规则不并入正文"
            non_body.append(nb)
            continue
        by_page.setdefault(str(b["page"]), []).append(b)

    ordered = []
    page_reports = []
    all_warnings = []
    for p in sorted(set(by_page) | set(page_meta), key=int):
        pblocks = by_page.get(p, [])
        meta = page_meta.get(p, {})
        if not pblocks:
            page_reports.append({"page": int(p), "columns": None, "blocks": 0,
                                 "route": meta.get("route", "no_body_blocks")})
            continue
        cols, boundary, pw, ph = detect_columns(
            pblocks, page_meta, args.min_blocks, args.gap_ratio, args.full_ratio, args.min_each)
        seq, warns = reorder_page(pblocks, cols, boundary, pw, ph, args.full_ratio, args.y_tol)
        ordered.extend(seq)
        page_reports.append({"page": int(p), "columns": cols, "boundary_x": boundary,
                             "width": pw, "height": ph, "blocks": len(seq), "route": meta.get("route")})
        all_warnings.extend("page {}: {}".format(p, w) for w in warns)

    # 跨页续接检测
    for i in range(len(ordered) - 1):
        cur, nxt = ordered[i], ordered[i + 1]
        if cur["page"] + 1 == nxt["page"]:
            cur_text = str(cur.get("text") or "").rstrip()
            nxt_type = nxt.get("type")
            if (cur_text and cur_text[-1] not in SENT_END
                    and nxt_type not in ("heading", "caption", "title")):
                nxt["note"] = (str(nxt.get("note") or "") + " 承接上页末段（跨页续接，需人工确认）").strip()

    for i, b in enumerate(ordered, 1):
        b["reading_order"] = i

    if sorted(b["block_id"] for b in [*ordered, *non_body]) != sorted(b["block_id"] for b in blocks):
        raise ValueError("排序前后的区块清单不一致")
    active_column_counts = {r["columns"] for r in page_reports if r["columns"]}
    out = {
        "case_id": doc.get("case_id"),
        "column_mode": ("mixed" if len(active_column_counts) > 1
                        else "double" if active_column_counts == {2}
                        else "single" if active_column_counts else "unknown"),
        "source": doc.get("source", {}),
        "pages": page_meta,
        "detected_per_page": page_reports,
        "blocks": ordered,
        "non_body": non_body,
        "warnings": all_warnings,
        "parameters": {
            "min_blocks": args.min_blocks, "gap_ratio": args.gap_ratio,
            "full_ratio": args.full_ratio, "min_each": args.min_each, "y_tol": args.y_tol,
        },
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "blocks": len(ordered),
        "column_mode": out["column_mode"],
        "pages": len(page_reports),
        "double_pages": sum(1 for r in page_reports if r["columns"] == 2),
        "out": str(out_path),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
