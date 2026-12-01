#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""组装最终交付：/app/output/result.json（16 字段契约）+ parsed.md + verification.json。

纯标准库；退出码恒 0；第一条动作就是写一份合法的 partial result.json，
随后每完成一块就重写，最后无条件 finalize。

用法：
    python3 finalize.py --ordered /app/work/ordered.json \
        --case /input/case.json --out /app/output
"""
import argparse
import json
import sys
import time
from pathlib import Path

STATUS_ENUM = {"ok", "partial", "failed"}

BLOCK_TYPES = {"title", "author", "abstract", "heading", "paragraph", "caption",
               "table", "formula", "reference", "footnote", "header_footer"}

ENVELOPE = {
    "case_id": "unknown", "status": "partial", "summary": "",
    "artifacts": [], "primary_result": {}, "evidence": [], "sources": [],
    "coverage": {}, "verification": {}, "uncertainty": [], "pending_human": [],
    "errors": [], "degradations": [], "changes": [], "runtime": {},
    "output_contract": {},
}


def norm(s):
    return " ".join(str(s or "").split()).strip()


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def write_json(path, obj):
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return True
    except Exception as exc:
        return False


def find_case_id(obj, _depth=0):
    if _depth > 8:
        return None
    if isinstance(obj, dict):
        for k in ("case_id", "caseId", "case-id", "id"):
            if k in obj and isinstance(obj[k], str) and obj[k].strip():
                return obj[k].strip()
        for v in obj.values():
            r = find_case_id(v, _depth + 1)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_case_id(v, _depth + 1)
            if r:
                return r
    return None


def find_contract(obj, _depth=0):
    """递归找 output_contract（也接受 output_schema / contract），整对象原样返回。"""
    if _depth > 8:
        return None
    if isinstance(obj, dict):
        for k in ("output_contract", "output_schema", "contract"):
            if k in obj and isinstance(obj[k], (dict, list)):
                return obj[k]
        for v in obj.values():
            r = find_contract(v, _depth + 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_contract(v, _depth + 1)
            if r is not None:
                return r
    return None


def find_material_files(case, workdir):
    """尽力从 case.json 中找输入材料文件（PDF/其他），返回真实存在的路径列表。"""
    found = []

    def walk(v):
        if isinstance(v, str):
            s = v.strip()
            if s.lower().endswith((".pdf", ".txt", ".md", ".xml", ".docx", ".html")):
                found.append(s)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(case)
    # 也扫 /input 目录
    for d in ("/input", str(workdir)):
        p = Path(d)
        if p.is_dir():
            for f in p.iterdir():
                if f.is_file() and f.suffix.lower() in (".pdf", ".txt", ".md", ".xml", ".docx", ".html"):
                    found.append(str(f))
    return found


def build_document(ordered):
    blocks = ordered.get("blocks") or []
    non_body = ordered.get("non_body") or []

    doc = {
        "title": None, "authors": [], "affiliations": [], "abstract": None,
        "sections": [], "blocks": blocks,
        "tables": [], "figures": [], "formulas": [],
        "references": [], "footnotes": [], "non_body": non_body,
    }
    section_by_number = {}

    for b in blocks:
        t = b.get("type")
        text = str(b.get("text") or "")
        if t == "title":
            doc["title"] = doc["title"] or text.strip()
        elif t == "author":
            doc["authors"].append(text.strip())
        elif t == "abstract":
            doc["abstract"] = doc["abstract"] or text.strip()
        elif t == "heading":
            st = b.get("structure") or {}
            number = st.get("number") or b.get("section") or ""
            doc["sections"].append({
                "heading": text.strip(), "number": number,
                "level": b.get("level") or st.get("level"),
                "page": b.get("page"), "block_id": b.get("block_id"),
            })
            section_by_number[number] = text.strip()
        elif t == "table":
            st = b.get("structure") or {}
            doc["tables"].append({
                "page": b.get("page"), "block_id": b.get("block_id"),
                "caption": text.strip()[:200],
                "rows": st.get("rows"), "cells": st.get("cells"),
                "merged_cells": st.get("merged_cells"),
                "extraction_status": st.get("extraction_status", "candidate"),
            })
        elif t == "formula":
            st = b.get("structure") or {}
            doc["formulas"].append({
                "page": b.get("page"), "block_id": b.get("block_id"),
                "literal": text.strip(), "formula_id": st.get("formula_id"),
            })
        elif t == "caption":
            low = text.lower()
            if low.startswith(("figure", "fig.")) or "图" in low[:6]:
                doc["figures"].append({
                    "page": b.get("page"), "block_id": b.get("block_id"),
                    "caption": text.strip(),
                })
            else:
                doc["tables"].append({
                    "page": b.get("page"), "block_id": b.get("block_id"),
                    "caption": text.strip(), "rows": None,
                })
        elif t == "reference":
            doc["references"].append({
                "page": b.get("page"), "block_id": b.get("block_id"),
                "text": text.strip(),
            })
        elif t == "footnote":
            doc["footnotes"].append({
                "page": b.get("page"), "block_id": b.get("block_id"),
                "text": text.strip(),
            })

    # 每块补逐块证据（页码 + 区块 + 连续短引），供"核得回"逐块复核
    for b in blocks:
        if not isinstance(b, dict):
            continue
        bid = b.get("block_id") or "p{}b{}".format(b.get("page"), blocks.index(b) + 1)
        b["block_id"] = bid
        b.setdefault("unreadable", not bool(norm(b.get("text"))))
        b.setdefault("note", "")
        quote = anchor_quote(b.get("text") or "")
        b["evidence"] = {"locator": "page={}&block={}".format(b.get("page"), bid), "anchor_text": quote}
    return doc


def anchor_quote(text, maxlen=120):
    t = norm(text)
    return t[:maxlen] if t else ""


def build_evidence(doc, ordered):
    evidence = []
    seen = set()
    blocks = doc["blocks"]

    def emit(claim, block, kind="direct"):
        if not block or not block.get("text"):
            return
        bid = str(block.get("block_id"))
        key = (bid, norm(claim))
        if key in seen:
            return
        seen.add(key)
        quote = anchor_quote(block.get("text"))
        evidence.append({
            "id": "E{}".format(len(evidence) + 1),
            "claim": claim,
            "quote": quote,
            "locator": "page={}&block={}".format(block.get("page"), bid),
            "kind": kind,
            "verified": bool(quote) and norm(quote) in norm(block.get("text")),
        })

    for b in blocks:
        t = b.get("type")
        if t == "title":
            emit("论文标题", b)
        elif t == "abstract":
            emit("摘要", b)
        elif t == "heading":
            emit("章节标题：" + (b.get("text") or "").strip()[:60], b)
        elif t == "table":
            emit("表格（结构见 primary_result.document.tables）", b)
        elif t == "formula":
            emit("公式：" + (b.get("text") or "").strip()[:60], b)
        elif t == "caption":
            emit("图表题注", b)
    return evidence


def build_verification(result, ordered):
    checks = []
    blocks = result["primary_result"]["blocks"]
    errors, warnings = [], []

    # C1 块唯一性
    ids = [str(b.get("block_id")) for b in blocks if isinstance(b, dict)]
    dup = len(ids) != len(set(ids))
    checks.append({"id": "C1", "name": "block_id 唯一", "checked": len(ids), "passed": 0 if dup else len(ids), "failed": 1 if dup else 0})
    if dup:
        errors.append("block_id 存在重复")

    # C2 reading_order 严格递增
    orders = [b.get("reading_order") for b in blocks if isinstance(b, dict)]
    good_order = all(isinstance(o, int) for o in orders) and orders == list(range(1, len(orders) + 1))
    checks.append({"id": "C2", "name": "reading_order 1..N 递增", "checked": len(orders), "passed": len(orders) if good_order else 0, "failed": 0 if good_order else 1})
    if not good_order:
        errors.append("reading_order 不是严格 1..N")

    # C3 bbox 合法
    bad_bbox = [b.get("block_id") for b in blocks if isinstance(b, dict)
                and (not isinstance(b.get("bbox"), list) or len(b.get("bbox")) != 4
                     or b["bbox"][2] <= b["bbox"][0] or b["bbox"][3] <= b["bbox"][1])]
    checks.append({"id": "C3", "name": "bbox 合法", "checked": len(blocks), "passed": len(blocks) - len(bad_bbox), "failed": len(bad_bbox)})
    if bad_bbox:
        errors.append("bbox 非法: {}".format(bad_bbox[:5]))

    # C4 页码范围
    page_count = (ordered.get("source") or {}).get("page_count")
    if isinstance(page_count, int):
        bad_page = [b.get("block_id") for b in blocks if isinstance(b, dict)
                    and (not isinstance(b.get("page"), int) or b["page"] < 1 or b["page"] > page_count)]
        checks.append({"id": "C4", "name": "page 在 1..page_count", "checked": len(blocks), "passed": len(blocks) - len(bad_page), "failed": len(bad_page)})
        if bad_page:
            errors.append("页码越界: {}".format(bad_page[:5]))

    # C5 evidence.anchor_text 是本块 text 连续片段
    ok_ev = sum(1 for b in blocks if isinstance(b, dict)
                and isinstance(b.get("evidence"), dict)
                and norm(b["evidence"].get("anchor_text") or "") in norm(b.get("text") or ""))
    ev_total = sum(1 for b in blocks if isinstance(b, dict))
    checks.append({"id": "C5", "name": "evidence.anchor_text 可回本块", "checked": ev_total, "passed": ok_ev, "failed": ev_total - ok_ev})
    if ok_ev < ev_total:
        warnings.append("{} 块证据短引未在本块逐字命中".format(ev_total - ok_ev))

    # C6 页眉页脚不混入正文
    nb_texts = {norm(x.get("text")) for x in result["primary_result"]["document"].get("non_body", []) if isinstance(x, dict)}
    mixed = [b.get("block_id") for b in blocks if isinstance(b, dict)
             and b.get("type") != "header_footer" and norm(b.get("text")) in nb_texts and b.get("text")]
    checks.append({"id": "C6", "name": "页眉页脚不混入正文", "checked": len(nb_texts), "passed": len(nb_texts) - len(mixed), "failed": len(mixed)})
    if mixed:
        errors.append("页眉页脚混入正文: {}".format(mixed[:5]))

    # C7 未读块有 note
    unread = [b for b in blocks if isinstance(b, dict) and b.get("unreadable")]
    unread_ok = sum(1 for b in unread if norm(b.get("note")))
    checks.append({"id": "C7", "name": "unreadable 块有 note", "checked": len(unread), "passed": unread_ok, "failed": len(unread) - unread_ok})
    if unread_ok < len(unread):
        errors.append("{} 个未读块缺 note".format(len(unread) - unread_ok))

    fail = sum(1 for c in checks if c["failed"])
    return {
        "checks": checks,
        "fail_count": fail,
        "warn_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def build_parsed_md(doc):
    lines = ["# {}".format(doc["title"] or "解析结果"), ""]
    for b in doc["blocks"]:
        loc = "[p{} {}]".format(b.get("page"), b.get("block_id"))
        head = "## {} · {} {}".format(b.get("page"), b.get("block_id"), b.get("type"))
        note = " · {}".format(b["note"]) if b.get("note") else ""
        lines += [head, "", (b.get("text") or "").strip(), "",
                  "> {} · column={}{}".format(loc, b.get("column"), note), ""]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ordered", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    start = time.time()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    ordered = load_json(args.ordered)
    case = load_json(args.case)
    case_id = find_case_id(case) or find_case_id(ordered) or "unknown"
    contract = find_contract(case)

    # 1) 立即写一份 partial 骨架，保证任何异常下 result.json 也存在
    partial = dict(ENVELOPE)
    partial["case_id"] = case_id
    partial["summary"] = "解析进行中（partial 初稿）。"
    partial["output_contract"] = contract if contract is not None else {}
    write_json(out_dir / "result.json", partial)

    try:
        doc = build_document(ordered)
        blocks = doc["blocks"]
        non_body = doc.get("non_body", [])
        evidence = build_evidence(doc, ordered)

        sources = []
        src = ordered.get("source") if isinstance(ordered.get("source"), dict) else {}
        materials = find_material_files(case, Path("/app/work"))
        sources.append({
            "id": "S1", "file": src.get("filename") or (materials[0] if materials else "unknown"),
            "kind": "pdf", "pages": src.get("page_count"),
            "readable": bool(blocks), "text_layer": src.get("text_layer"),
        })

        # coverage：题面要求的结构项
        required = ["title", "authors", "abstract", "sections", "tables", "figures",
                    "formulas", "references", "footnotes", "non_body"]
        detected = {
            "title": bool(doc["title"]),
            "authors": bool(doc["authors"]),
            "abstract": bool(doc["abstract"]),
            "sections": bool(doc["sections"]),
            "tables": bool(doc["tables"]),
            "figures": bool(doc["figures"]),
            "formulas": bool(doc["formulas"]),
            "references": bool(doc["references"]),
            "footnotes": bool(doc["footnotes"]),
            "non_body": bool(non_body),
        }
        done = sum(1 for k in required if detected.get(k))
        missing = [k for k in required if not detected.get(k)]
        coverage = {
            "required": required, "done": done, "rate": round(done / len(required), 3),
            "missing": missing, "detected": detected,
            "notes": "未命中项表示该材料中可能本无此类结构，或抽取未覆盖；见 uncertainty。",
        }

        doc_without_blocks = {k: v for k, v in doc.items() if k != "blocks"}
        doc_without_blocks["block_count"] = len(blocks)

        result = dict(ENVELOPE)
        result.update({
            "case_id": case_id,
            "status": "partial",  # 下面按校验结果修正
            "summary": "",
            "artifacts": [
                {"path": str(out_dir / "parsed.md"), "kind": "markdown", "description": "按阅读顺序的人可读解析结果"},
                {"path": str(out_dir / "verification.json"), "kind": "json", "description": "机械校验结果"},
            ],
            "primary_result": {
                "document": doc_without_blocks,
                "blocks": blocks,
                "layout": {
                    "column_mode": ordered.get("column_mode", "unknown"),
                    "detected_per_page": ordered.get("detected_per_page", []),
                },
            },
            "evidence": evidence,
            "sources": sources,
            "coverage": coverage,
            "uncertainty": [],
            "pending_human": [],
            "errors": [],
            "degradations": [],
            "changes": [],
            "runtime": {"elapsed_seconds": 0, "script_versions": {"reorder": "2.0", "finalize": "2.0"}},
            "output_contract": contract if contract is not None else {},
        })

        # 未读块 → uncertainty
        for b in blocks:
            if isinstance(b, dict) and b.get("unreadable"):
                result["uncertainty"].append({
                    "item": str(b.get("block_id")),
                    "reason": b.get("note") or "原始区块未抽出可核文字",
                    "action": "回看原页或 OCR 补录",
                })
        for warn in ordered.get("warnings", []) or []:
            result["uncertainty"].append({"item": "阅读顺序", "reason": warn, "action": "人工复核"})
        if ordered.get("normalization", {}).get("dropped_no_bbox"):
            result["degradations"].append({
                "item": "坐标缺失块", "detail": "{} 块无可用 bbox，已跳过".format(ordered["normalization"]["dropped_no_bbox"]),
                "consequence": "这些块无法参与阅读顺序重排",
            })
        if missing:
            result["uncertainty"].append({
                "item": "结构项缺失", "reason": "未检测到: {}".format(", ".join(missing)),
                "action": "确认材料是否本无此项，或回看对应页补录",
            })

        # 校验
        verification = build_verification(result, ordered)
        result["verification"] = verification
        for e in verification["errors"]:
            result["errors"].append({"item": "verification", "detail": e})

        # 状态判定
        if not blocks:
            result["status"] = "failed"
            result["summary"] = "未能抽取可核正文，已保留来源与缺口说明。"
            result["errors"].append({"item": "extraction", "detail": "blocks 为空：无输入、无文字层或抽取失败"})
        elif verification["fail_count"] == 0 and not result["uncertainty"] and coverage["rate"] >= 0.5:
            result["status"] = "ok"
            result["summary"] = "已完成解析：{} 块按阅读顺序排布，{} 项结构覆盖，逐块带页码/区块定位。".format(
                len(blocks), coverage["done"])
        else:
            result["status"] = "partial"
            result["summary"] = "已产出可核的结构化解析（{} 块，结构覆盖 {}/{}），存在 {} 项校验失败或待确认项，见 errors/uncertainty。".format(
                len(blocks), coverage["done"], len(required), verification["fail_count"] + len(result["uncertainty"]))

        result["runtime"]["elapsed_seconds"] = round(time.time() - start, 1)

        # 写 parsed.md
        parsed_md = build_parsed_md(doc)
        (out_dir / "parsed.md").write_text(parsed_md, encoding="utf-8")

        write_json(out_dir / "result.json", result)
        write_json(out_dir / "verification.json", verification)

        print(json.dumps({
            "status": result["status"],
            "blocks": len(blocks),
            "coverage": coverage["rate"],
            "verification_fail": verification["fail_count"],
            "out": str(out_dir),
        }, ensure_ascii=False))
        return 0
    except Exception as exc:
        partial["status"] = "failed"
        partial["errors"] = [{"item": "finalize", "detail": str(exc)}]
        partial["summary"] = "finalize 异常，已保留部分结果。"
        write_json(out_dir / "result.json", partial)
        print(json.dumps({"error": "finalize 失败：{}".format(exc)}, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(main())
