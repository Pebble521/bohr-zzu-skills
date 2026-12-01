#!/usr/bin/env python3
"""evidence-locked-bilingual-translation 统一入口（agent-first）。

评测事实：输入 /input/case.json + task.md；工作目录 /app/work；产物写 /app/output，
必须含 result.json（case_id + output_contract 全部字段）。预算 64 请求 / 900 秒。

子命令（写进 SKILL.md 的主路径）：
  init      盘点：解析 case.json/材料 → anchors.json/candidates.json/manifest.md，并先落一份 partial result.json
  ingest    把外部抽取的正文（PDF 文本工具/OCR 输出）登记为锚点，供 PDF-only 案例使用
  show      打印带 locator 的原文锚点，供 Agent 逐字复制引用
  check     机械校验 /app/work/draft.json（内部 schema）→ /app/work/verification.json
  build     把 draft.json 映射为 result.json（16 字段信封 + 内部双语数据）+ translation.md + glossary.csv；无条件 finalize
  selfcheck 复检已产出的 /app/output/result.json（不重做）

所有子命令都捕获异常并恒以 0 退出码结束（除 --help 与参数错误）；
build 在工作稿缺失/不完整时也产出"完整但降级"的最小 result.json，绝不空目录。
依赖仅 Python 标准库；不联网；不依赖当前工作目录。

路径可用环境变量覆盖：INPUT_DIR / WORK_DIR / OUTPUT_DIR（评测时不需要，直接走默认）。
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

# 评测环境为 UTF-8；本地 Windows 控制台可能是 GBK。统一 stdout 编码，避免特殊字符打印崩溃。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import inspect_case as ic
import build_glossary as bg
import verify_result as vr

INPUT_DIR = Path(os.environ.get("INPUT_DIR", "/input"))
WORK_DIR = Path(os.environ.get("WORK_DIR", "/app/work"))
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", "/app/output"))

START_TIME = time.time()

STATUS_ENUM = ("success", "partial", "cannot_determine", "refused")
CONTRACT_KEYS = ("output_contract", "output_schema", "contract")
FILE_SUFFIXES = (".pdf", ".txt", ".docx", ".html", ".htm", ".xml", ".md", ".tex", ".csv")
PLACEHOLDER_MARKS = ("〔待补:", "〔未译:", "〔存疑:")

# 16 字段信封（与平台 result.json 契约一致；缺值 null/[]/{}，不改名、不删键）
ENVELOPE_KEYS = (
    "case_id", "status", "summary", "artifacts", "primary_result",
    "evidence", "sources", "coverage", "verification", "uncertainty",
    "pending_human", "errors", "degradations", "changes", "runtime",
    "output_contract",
)


def log(msg):
    print(msg, flush=True)


def load_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def save_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def find_contract(data, path="$"):
    """递归找 output_contract/output_schema/contract，返回 (对象, 定位) 或 (None, None)。"""
    if isinstance(data, dict):
        for k, v in data.items():
            if k in CONTRACT_KEYS and isinstance(v, (dict, list)):
                return v, "{}.{}".format(path, k)
        for k, v in data.items():
            found, p = find_contract(v, "{}.{}".format(path, k))
            if found is not None:
                return found, p
    elif isinstance(data, list):
        for i, v in enumerate(data):
            found, p = find_contract(v, "{}[{}]".format(path, i))
            if found is not None:
                return found, p
    return None, None


def contract_keys(contract):
    """从 output_contract 提取顶层字段名（兼容 dict 声明 / 字段清单 / 键->规格）。"""
    keys = set()
    if isinstance(contract, dict):
        for k in ("required", "fields", "required_fields", "properties", "result", "output"):
            v = contract.get(k)
            if isinstance(v, dict):
                keys.update(v.keys())
            elif isinstance(v, list):
                keys.update(str(x) for x in v if isinstance(x, str))
        # contract 本身可能是 {字段名: 规格} 的扁平映射
        meta = {"required", "fields", "required_fields", "properties", "result", "output",
                "type", "description", "title", "additionalProperties"}
        for k, v in contract.items():
            if k not in meta and isinstance(v, (dict, list, str, int, float, bool, type(None))):
                keys.add(k)
    elif isinstance(contract, list):
        keys.update(str(x) for x in contract if isinstance(x, str))
    return sorted(keys)


def detect_material_files(data, base_dir=None):
    """扫 case.json 里出现的文件路径，并列出 base_dir（默认 /input）下的材料文件。"""
    found = []

    def walk(node):
        if isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for x in node:
                walk(x)
        elif isinstance(node, str):
            low = node.strip().lower()
            if low.endswith(FILE_SUFFIXES) and re.search(r"[/\\]|\.pdf$|\.docx$|\.html$", low):
                found.append(node.strip())

    walk(data)
    base = base_dir or INPUT_DIR
    try:
        if base.is_dir():
            for p in sorted(base.iterdir()):
                if p.is_file() and p.suffix.lower() in FILE_SUFFIXES \
                        and p.name not in ("case.json", "task.md"):
                    found.append(str(p))
    except OSError:
        pass
    return sorted(set(found))


def has_placeholder(text):
    return any(m in (text or "") for m in PLACEHOLDER_MARKS)


def envelope(case_id, status, summary=""):
    return {
        "case_id": case_id or "unknown",
        "status": status if status in STATUS_ENUM else "partial",
        "summary": summary,
        "artifacts": [],
        "primary_result": {},
        "evidence": [],
        "sources": [],
        "coverage": {},
        "verification": {},
        "uncertainty": [],
        "pending_human": [],
        "errors": [],
        "degradations": [],
        "changes": [],
        "runtime": {"requests": None, "elapsed_seconds": None, "script_versions": {}},
        "output_contract": {},
    }


def anchor_lookup(anchors_doc):
    anchors = anchors_doc.get("anchors", []) if isinstance(anchors_doc, dict) else []
    return {str(a.get("anchor_id")): a for a in anchors}


def fill_contract_keys(result, contract):
    """确保 result 含 output_contract 声明的全部顶层字段；缺失写 null（不改名、不删键）。"""
    for k in contract_keys(contract):
        if k not in result:
            result[k] = None
    return result


# ---------------- ingest 辅助 ----------------

def _as_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


PAGE_MARK_RE = re.compile(r"\[?\s*[Pp]age\s*(\d+)\s*\]?\s*$|第\s*(\d+)\s*页")


def _paragraphs_from_text(raw):
    """按空行与页码标记把纯文本切段；返回 [(pid, page, text)]，pid 恒 None。"""
    out = []
    page = None
    buf = []

    def flush():
        nonlocal buf
        txt = " ".join(x.strip() for x in buf if x.strip()).strip()
        if txt:
            out.append((None, page, txt))
        buf = []

    for line in raw.split("\n"):
        s = line.strip()
        if not s:
            flush()
            continue
        m = PAGE_MARK_RE.match(s)
        if m and len(s) <= 40:
            page = _as_int(m.group(1) or m.group(2))
            flush()
            continue
        buf.append(s)
    flush()
    return out


def _paragraphs_from_json(data):
    """把 JSON 抽取结果转成 [(pid, page, text)]。兼容 paragraphs/blocks/sections/pages/text/content。"""
    out = []

    def add(item):
        if isinstance(item, dict):
            txt = str(item.get("text") or item.get("content") or "").strip()
            if txt:
                pid = str(item.get("paragraph_id") or item.get("id") or "").strip() or None
                page = _as_int(item.get("page") or item.get("page_number") or item.get("page_num"))
                out.append((pid, page, txt))
        elif isinstance(item, str):
            s = item.strip()
            if s:
                out.append((None, None, s))

    if isinstance(data, dict):
        hit = False
        for key in ("paragraphs", "blocks", "text", "content", "sections"):
            v = data.get(key)
            if isinstance(v, list):
                hit = True
                for item in v:
                    add(item)
        pages = data.get("pages")
        if isinstance(pages, list):
            hit = True
            for pg in pages:
                if isinstance(pg, dict):
                    pnum = _as_int(pg.get("page") or pg.get("page_number") or pg.get("page_num"))
                    ptxt = str(pg.get("text") or pg.get("content") or "").strip()
                    if ptxt:
                        out.append((None, pnum, ptxt))
                    for blk in (pg.get("blocks") or pg.get("paragraphs") or []):
                        if isinstance(blk, dict):
                            add(blk)
        if not hit and data.get("text"):
            out.append((None, None, str(data["text"]).strip()))
    elif isinstance(data, list):
        for item in data:
            add(item)
    return [x for x in out if x[2]]


# ---------------- init ----------------

def cmd_init(args):
    case_path = args.case or INPUT_DIR / "case.json"
    out_dir = args.work or WORK_DIR
    output_dir = args.output or OUTPUT_DIR
    out_dir = Path(out_dir)
    output_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    data = load_json(case_path)
    if data is None:
        case_id = "unknown"
        if case_path.exists():
            case_id = case_path.parent.name or "unknown"
        result = envelope(case_id, "refused",
                          "无法解析 /input/case.json：文件缺失或不是合法 JSON。")
        result["errors"].append("case.json 缺失或不可解析: {}".format(case_path))
        result["runtime"] = {"requests": None, "elapsed_seconds": round(time.time() - START_TIME, 1),
                             "script_versions": {}}
        save_json(output_dir / "result.json", result)
        save_json(out_dir / "anchors.json", {"case_id": case_id, "input_id": case_id,
                                             "anchor_count": 0, "synthetic_count": 0, "anchors": []})
        log(json.dumps({"case_id": case_id, "anchors": 0, "status": "input_error"}, ensure_ascii=False))
        return 0

    try:
        anchors_doc, candidates_doc = ic.build_inspection(data)
    except Exception as exc:  # 极端坏输入也要落盘
        case_id = str(data.get("case_id") or data.get("id") or "unknown")
        result = envelope(case_id, "refused", "盘点阶段异常: {}".format(exc))
        result["errors"].append("inspect 失败: {}".format(exc))
        result["runtime"] = {"requests": None, "elapsed_seconds": round(time.time() - START_TIME, 1),
                             "script_versions": {}}
        save_json(output_dir / "result.json", result)
        log(json.dumps({"case_id": case_id, "anchors": 0, "status": "input_error"}, ensure_ascii=False))
        return 0

    case_id = anchors_doc["case_id"]
    anchors = anchors_doc["anchors"]
    contract, contract_path = find_contract(data)
    files = detect_material_files(data, INPUT_DIR)

    # 冻结范围指纹（后续校验用）
    scope_digest = ic.scope_digest(anchors_doc)
    (out_dir / "anchors.sha256").write_text(scope_digest + "\n", encoding="utf-8")

    save_json(out_dir / "anchors.json", anchors_doc)
    save_json(out_dir / "candidates.json", candidates_doc)

    manifest = [
        "# 摸底报告（init）", "",
        "- case_id: {}".format(case_id),
        "- input_id: {}".format(anchors_doc.get("input_id", "")),
        "- 锚点数: {}（synthetic {}）".format(len(anchors), anchors_doc["synthetic_count"]),
        "- output_contract 位置: {}".format(contract_path or "（未声明）"),
        "- output_contract 字段: {}".format(", ".join(contract_keys(contract)) if contract is not None else "（未声明）"),
        "- 材料文件（需用平台工具抽取文字/核对版式）: {}".format(", ".join(files) if files else "（case.json 内嵌正文，无外部文件）"),
        "",
        "## 锚点清单", "",
    ]
    for a in anchors:
        manifest.append("- `{}` [{}] {}: {}".format(
            a["anchor_id"], a["locator"] or "synthetic", a.get("source_id") or "-",
            a["text"][:80].replace("\n", " ") + ("…" if len(a["text"]) > 80 else "")))
    manifest.append("")
    manifest.append("## 复核队列（含否定/限定/统计/因果风险的段落）")
    for q in candidates_doc.get("review_queue", [])[:30]:
        manifest.append("- `{}`: {}".format(q.get("anchor_id"), ", ".join(q.get("checks", []))))
    (out_dir / "manifest.md").write_text("\n".join(manifest), encoding="utf-8")

    # 先写一份 partial 骨架（任何后续失败都有 result.json 可交）
    result = envelope(case_id, "partial", "已盘点输入，翻译尚未开始。")
    result["output_contract"] = contract if contract is not None else {}
    if files:
        result["sources"] = [{"id": "S{}".format(i + 1), "file": f,
                              "kind": Path(f).suffix.lstrip("."), "readable": True}
                             for i, f in enumerate(files)]
    elif anchors:
        result["sources"] = [{"id": a.get("source_id") or "S1", "file": "case.json",
                              "kind": "inline", "readable": True} for a in [anchors[0]]]
    result["coverage"] = {"required": len(anchors), "done": 0, "rate": 0.0,
                          "missing": [a["anchor_id"] for a in anchors],
                          "notes": "未开始翻译"}
    result["pending_human"] = []
    # 内部 schema 字段也要在骨架里出现，避免契约字段缺失
    result["translation_direction"] = "unclear"
    result["segments"] = []
    result["glossary"] = []
    result["fidelity_check"] = []
    result["source_map"] = []
    result["uncertainty"] = []
    result["changes"] = []
    result = fill_contract_keys(result, contract)
    result["runtime"]["elapsed_seconds"] = round(time.time() - START_TIME, 1)
    save_json(output_dir / "result.json", result)

    log(json.dumps({"case_id": case_id, "anchors": len(anchors),
                    "candidate_terms": len(candidates_doc.get("candidate_terms", [])),
                    "fidelity_candidates": len(candidates_doc.get("fidelity_candidates", [])),
                    "contract": contract_path or None,
                    "material_files": files,
                    "out": str(out_dir)}, ensure_ascii=False))
    return 0


# ---------------- ingest ----------------

def cmd_ingest(args):
    """把外部抽取的正文（PDF 文本工具/OCR 输出）登记为锚点，供 PDF-only 案例使用。

    与旧版关键区别：保留原 case.json 的 case_id、output_contract 与材料文件，
    不再把 case_id 写成 unknown、把契约清空；正文中的页码标记会转成 locator。
    """
    work_dir = Path(args.work or WORK_DIR)
    output_dir = Path(args.output or OUTPUT_DIR)
    work_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    src = Path(args.text)
    if not src.exists():
        log(json.dumps({"error": "抽取文本不存在: {}".format(src)}, ensure_ascii=False))
        return 0

    # ---- 读原 case.json，保留 case_id / 契约 / 材料文件（修复：旧版全丢）----
    case_data = load_json(INPUT_DIR / "case.json", {}) or {}
    case_id = None
    if isinstance(case_data, dict):
        case_id = str(case_data.get("case_id") or case_data.get("id") or "").strip() or None
    contract, contract_path = find_contract(case_data) if isinstance(case_data, dict) else (None, None)
    files = detect_material_files(case_data, INPUT_DIR) if isinstance(case_data, dict) else []
    source_id = Path(files[0]).name if files else "extracted"

    # ---- 解析抽取文本 → [(pid, page, text)] ----
    raw = src.read_text(encoding="utf-8-sig", errors="replace")
    paragraphs = []
    if src.suffix.lower() == ".json":
        paragraphs = _paragraphs_from_json(load_json(src, {}))
    if not paragraphs:
        paragraphs = _paragraphs_from_text(raw)

    anchors = []
    for i, (pid, page, text) in enumerate(paragraphs, 1):
        if pid:
            loc = "paragraph_id={}".format(pid)
            synthetic = False
        elif page is not None:
            loc = "page={}".format(page)
            synthetic = False
        else:
            loc = None
            synthetic = True
        anchors.append({"anchor_id": "s{}".format(i), "source_id": source_id,
                        "locator": loc, "synthetic": synthetic, "text": text.strip()})

    if not anchors:
        anchors = [{"anchor_id": "s1", "source_id": source_id, "locator": None,
                    "synthetic": True, "text": ""}]

    case_id = case_id or "unknown"
    anchors_doc = {"case_id": case_id, "input_id": case_id if case_id != "unknown" else src.stem,
                   "anchor_count": len(anchors),
                   "synthetic_count": sum(1 for a in anchors if a["synthetic"]),
                   "anchors": anchors}
    save_json(work_dir / "anchors.json", anchors_doc)
    (work_dir / "anchors.sha256").write_text(ic.scope_digest(anchors_doc) + "\n", encoding="utf-8")

    manifest = ["# 摸底报告（ingest）", "", "- 来源: {}".format(src), "",
                "- case_id: {}".format(case_id),
                "- output_contract 位置: {}".format(contract_path or "（未声明）"),
                "- output_contract 字段: {}".format(
                    ", ".join(contract_keys(contract)) if contract is not None else "（未声明）"),
                "- 锚点数: {}（synthetic {}）".format(len(anchors), anchors_doc["synthetic_count"]),
                "", "## 锚点清单", ""]
    for a in anchors:
        manifest.append("- `{}` [{}] {}: {}".format(
            a["anchor_id"], a["locator"] or "synthetic", a["source_id"],
            a["text"][:80].replace("\n", " ") + ("…" if len(a["text"]) > 80 else "")))
    (work_dir / "manifest.md").write_text("\n".join(manifest), encoding="utf-8")

    result = envelope(case_id, "partial",
                      "已从 {} 登记 {} 段外部抽取正文，翻译尚未开始。".format(src.name, len(anchors)))
    result["output_contract"] = contract if contract is not None else {}
    result["sources"] = [{"id": "S1", "file": str(src), "kind": src.suffix.lstrip(".") or "text",
                          "readable": True}]
    result["coverage"] = {"required": len(anchors), "done": 0, "rate": 0.0,
                          "missing": [a["anchor_id"] for a in anchors], "notes": "未开始翻译"}
    result["translation_direction"] = "unclear"
    result["segments"] = []
    result["glossary"] = []
    result["fidelity_check"] = []
    result["source_map"] = [{"source_id": source_id, "label": source_id,
                             "locator_type": "page" if any(
                                 a["locator"] and str(a["locator"]).startswith("page=") for a in anchors)
                             else "none"}]
    result["uncertainty"] = []
    result["changes"] = []
    result = fill_contract_keys(result, contract)
    result["runtime"]["elapsed_seconds"] = round(time.time() - START_TIME, 1)
    save_json(output_dir / "result.json", result)

    log(json.dumps({"case_id": case_id, "anchors": len(anchors), "source": str(src),
                    "contract": contract_path or None, "out": str(work_dir)}, ensure_ascii=False))
    return 0


# ---------------- show ----------------

def cmd_show(args):
    work_dir = args.work or WORK_DIR
    anchors_doc = load_json(work_dir / "anchors.json")
    if not anchors_doc:
        log("未找到 anchors.json，请先运行 init")
        return 0
    anchors = anchors_doc.get("anchors", [])
    for a in anchors:
        loc = a.get("locator") or ("synthetic:" + a.get("anchor_id", ""))
        print("### [{}] {}".format(a.get("anchor_id"), loc))
        print(a.get("text", ""))
        print()
    log(json.dumps({"anchors": len(anchors)}, ensure_ascii=False))
    return 0


# ---------------- check ----------------

def cmd_check(args):
    work_dir = args.work or WORK_DIR
    output_dir = args.output or OUTPUT_DIR
    draft = load_json(work_dir / "draft.json")
    anchors_doc = load_json(work_dir / "anchors.json")
    case_data = load_json(INPUT_DIR / "case.json", {})
    if draft is None:
        draft = {"case_id": (anchors_doc or {}).get("case_id", "unknown"),
                 "input_id": (anchors_doc or {}).get("input_id", "unknown"),
                 "status": "partial", "glossary": [], "segments": [],
                 "fidelity_check": [], "source_map": [], "uncertainty": [],
                 "changes": []}
    if not anchors_doc:
        save_json(work_dir / "verification.json",
                  {"verdict": "FAIL", "error_count": 1, "warning_count": 0,
                   "errors": ["缺少 anchors.json，请先 init"], "warnings": []})
        log(json.dumps({"verdict": "FAIL", "errors": 1}, ensure_ascii=False))
        return 0

    official_keys = ic.find_output_contract_keys(case_data)
    scope_digest_expected = None
    lock = work_dir / "anchors.sha256"
    if lock.exists():
        scope_digest_expected = lock.read_text(encoding="utf-8").strip()

    errors, warnings, stats = vr.run_checks(draft, anchors_doc, official_keys, scope_digest_expected)
    verdict = "PASS" if not errors else "FAIL"
    payload = {"verdict": verdict, "error_count": len(errors), "warning_count": len(warnings),
               "errors": errors, "warnings": warnings, **stats,
               "official_contract_keys": sorted(official_keys),
               "note": "只改 errors 指向的段落；逐句语义、复杂公式和未覆盖单位需回原文复核。"}
    save_json(work_dir / "verification.json", payload)
    log(json.dumps({"verdict": verdict, "errors": len(errors),
                    "warnings": len(warnings), "out": str(work_dir / "verification.json")},
                   ensure_ascii=False))
    return 0


# ---------------- build ----------------

def build_result(draft, anchors_doc, contract, contract_path, files):
    """把内部 draft 映射为 result.json 全量字典（16 字段信封 + 内部双语数据）。"""
    anchors = anchors_doc.get("anchors", []) if isinstance(anchors_doc, dict) else []
    by_id = anchor_lookup(anchors_doc)
    case_id = (draft or {}).get("case_id") or anchors_doc.get("case_id", "unknown")
    status = (draft or {}).get("status", "partial")
    if status not in STATUS_ENUM:
        status = "partial"

    segments = (draft or {}).get("segments") or []
    glossary = (draft or {}).get("glossary") or []
    fidelity = (draft or {}).get("fidelity_check") or []
    uncertainty = (draft or {}).get("uncertainty") or []
    changes = (draft or {}).get("changes") or []
    source_map = (draft or {}).get("source_map") or []

    # 覆盖统计
    covered = set()
    translated = 0
    placeholder_hits = 0
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        aid = str(seg.get("source_anchor") or "")
        if aid:
            covered.add(aid)
        if (seg.get("translation") or "").strip() and not seg.get("untranslated") \
                and not has_placeholder(seg.get("translation")):
            translated += 1
        if has_placeholder(seg.get("translation")):
            placeholder_hits += 1
    total = len(anchors)
    missing = [a["anchor_id"] for a in anchors if a["anchor_id"] not in covered]

    # 主结果索引（可程序读取）
    primary_result = {
        "unit_index": [
            {"id": seg.get("segment_id"), "order": seg.get("order"),
             "locator": (by_id.get(str(seg.get("source_anchor"))) or {}).get("locator"),
             "src_chars": len((seg.get("source_text") or "")),
             "translated": bool((seg.get("translation") or "").strip())}
            for seg in segments if isinstance(seg, dict)
        ],
        "glossary": [
            {"src": g.get("term"), "aliases": g.get("aliases", []),
             "tgt": g.get("translation"),
             "status": "pending" if g.get("decision_basis") == "待人工确认" else "locked",
             "anchor_id": g.get("anchor_id"), "basis": g.get("decision_basis")}
            for g in glossary if isinstance(g, dict)
        ],
        "coverage": {"units_total": total, "units_translated": translated,
                     "units_pending": max(total - translated, 0),
                     "placeholder_hits": placeholder_hits},
    }

    # 顶层 evidence：每个 segment 一条（key claim = 该段首个 evidence quote 或译法依据）
    evidence = []
    for i, seg in enumerate(segments, 1):
        if not isinstance(seg, dict):
            continue
        aid = str(seg.get("source_anchor") or "")
        ev = seg.get("evidence")
        ev_list = [ev] if isinstance(ev, dict) else (ev or [])
        quote = (ev_list[0].get("quote") if ev_list and isinstance(ev_list[0], dict) else None) \
            or (seg.get("source_text") or "")[:80]
        locator = (ev_list[0].get("location") if ev_list and isinstance(ev_list[0], dict) else None) \
            or (by_id.get(aid) or {}).get("locator")
        evidence.append({
            "id": "E{}".format(i),
            "claim": "段落 {} 的译文".format(seg.get("segment_id")),
            "quote": quote,
            "locator": locator,
            "kind": "direct",
            "verified": bool(ev_list),
        })

    sources = [{"id": s.get("source_id") or ("S{}".format(i + 1)),
                "label": s.get("label", ""), "locator_type": s.get("locator_type", "none")}
               for i, s in enumerate(source_map)] if source_map else [
        {"id": "S1", "file": files[0] if files else "case.json",
         "kind": Path(files[0]).suffix.lstrip(".") if files else "inline", "readable": True}]

    coverage = {"required": total, "done": translated, "rate": round(translated / total, 4) if total else None,
                "missing": missing,
                "notes": "{} 处占位符待补".format(placeholder_hits) if placeholder_hits else ""}

    result = envelope(case_id, status,
                      "已翻译 {}/{} 段，术语 {} 条，保真项 {} 条。".format(translated, total, len(glossary), len(fidelity)))
    result["input_id"] = (draft or {}).get("input_id") or anchors_doc.get("input_id", case_id)
    if status != "success":
        result["status_reason"] = (draft or {}).get("status_reason") or "非 success 状态"
    result["translation_direction"] = (draft or {}).get("translation_direction", "unclear")
    result["segments"] = segments
    result["glossary"] = glossary
    result["fidelity_check"] = fidelity
    result["source_map"] = source_map
    result["uncertainty"] = uncertainty
    result["changes"] = changes
    result["primary_result"] = primary_result
    result["evidence"] = evidence
    result["sources"] = sources
    result["coverage"] = coverage
    result["output_contract"] = contract if contract is not None else {}
    result["runtime"] = {"requests": None,
                         "elapsed_seconds": round(time.time() - START_TIME, 1),
                         "script_versions": {"main.py": "1.0.0"}}
    return result


def write_bilingual_md(segments, glossary, anchors_doc):
    by_id = anchor_lookup(anchors_doc)
    lines = ["# 段落级双语对照", ""]
    if glossary:
        lines += ["## 术语表", "", "| 原文术语 | 别名 | 锁定译名 | 状态 | 依据 |", "|---|---|---|---|---|"]
        for g in glossary:
            lines.append("| {} | {} | {} | {} | {} |".format(
                g.get("term", ""), "、".join(g.get("aliases", [])), g.get("translation", ""),
                "pending" if g.get("decision_basis") == "待人工确认" else "locked",
                g.get("decision_basis", "")))
        lines.append("")
    lines += ["## 逐段对照", ""]
    for seg in segments:
        if not isinstance(seg, dict):
            continue
        aid = str(seg.get("source_anchor") or "")
        loc = (by_id.get(aid) or {}).get("locator") or aid
        lines.append("### [{} / {}]".format(seg.get("segment_id"), loc))
        lines.append("")
        lines.append("**原文**：" + (seg.get("source_text") or ""))
        lines.append("")
        translation = seg.get("translation") or "〔待补:未翻译〕"
        lines.append("**译文**：" + translation)
        lines.append("")
        if seg.get("translation_note"):
            lines.append("> 译法依据：" + seg.get("translation_note"))
            lines.append("")
        if seg.get("untranslated"):
            for u in seg.get("untranslated"):
                if isinstance(u, dict):
                    lines.append("> 未译：`{}`（{}，动作：{}）".format(
                        u.get("token", ""), u.get("reason", ""), u.get("action", "")))
                    lines.append("")
    return "\n".join(lines) + "\n"


def write_glossary_csv(glossary, by_id):
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["源词", "别名", "锁定译名", "状态", "证据段号", "quote", "依据"])
    for g in glossary:
        aid = str(g.get("anchor_id") or "")
        quote = (by_id.get(aid) or {}).get("text", "")[:120]
        w.writerow([g.get("term", ""), ";".join(g.get("aliases", [])), g.get("translation", ""),
                    "pending" if g.get("decision_basis") == "待人工确认" else "locked",
                    aid, quote, g.get("decision_basis", "")])
    return buf.getvalue()


def cmd_build(args):
    work_dir = args.work or WORK_DIR
    output_dir = args.output or OUTPUT_DIR
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    draft = load_json(work_dir / "draft.json")
    anchors_doc = load_json(work_dir / "anchors.json")
    case_data = load_json(INPUT_DIR / "case.json", {})
    contract, contract_path = find_contract(case_data)
    files = detect_material_files(case_data, INPUT_DIR)

    # 防御：case.json 的 case_id 是唯一权威来源，覆盖 ingest/工作稿可能残留的 unknown
    official_case_id = str((case_data or {}).get("case_id") or (case_data or {}).get("id") or "").strip()
    if official_case_id:
        if anchors_doc and isinstance(anchors_doc, dict):
            anchors_doc["case_id"] = official_case_id
        if draft and isinstance(draft, dict):
            draft["case_id"] = official_case_id

    if not anchors_doc:
        anchors_doc = {"case_id": (case_data or {}).get("case_id", "unknown"),
                       "input_id": "unknown", "anchor_count": 0, "synthetic_count": 0, "anchors": []}

    if draft is None:
        # 兜底：工作稿缺失也产出"完整但降级"的最小交付
        anchors = anchors_doc.get("anchors", [])
        draft = {"case_id": anchors_doc.get("case_id", "unknown"),
                 "input_id": anchors_doc.get("input_id", "unknown"),
                 "translation_direction": "unclear",
                 "status": "partial",
                 "status_reason": "工作稿 draft.json 缺失：翻译未开始或预算耗尽。",
                 "glossary": [], "segments": [], "fidelity_check": [], "source_map": [],
                 "uncertainty": [{"item": "翻译未开始", "reason": "draft.json 缺失", "action": "人工确认"}],
                 "changes": []}

    result = build_result(draft, anchors_doc, contract, contract_path, files)
    result = fill_contract_keys(result, contract)

    # 用内部校验器评估，并把结果并入 verification
    official_keys = ic.find_output_contract_keys(case_data)
    errors, warnings, stats = vr.run_checks(draft, anchors_doc, official_keys)
    result["verification"] = {
        "checks": [
            {"id": "C1", "name": "quote 逐字匹配", "checked": stats.get("checked_evidence", 0),
             "passed": stats.get("checked_evidence", 0) - len([e for e in errors if "短引" in e]),
             "failed": len([e for e in errors if "短引" in e])},
            {"id": "C2", "name": "段落对齐与覆盖", "checked": len(anchors_doc.get("anchors", [])),
             "passed": len(anchors_doc.get("anchors", [])) - len([e for e in errors if "覆盖" in e or "order" in e or "顺序" in e]),
             "failed": len([e for e in errors if "覆盖" in e or "order" in e or "顺序" in e])},
            {"id": "C3", "name": "术语锁定", "checked": stats.get("checked_glossary", 0),
             "passed": stats.get("checked_glossary", 0) - len([e for e in errors if "术语" in e]),
             "failed": len([e for e in errors if "术语" in e])},
        ],
        "fail_count": len(errors), "warn_count": len(warnings),
    }
    if errors:
        result["errors"] = errors[:50]
    if warnings:
        result.setdefault("degradations", []).extend(
            {"item": w, "reason": "机械校验 warning", "impact": "不影响交付，需人工复核"} for w in warnings[:30])

    # 落盘主产物（先写附件，再登记 artifacts，最后一次性写 result.json）
    anchors = anchors_doc.get("anchors", [])
    by_id = anchor_lookup(anchors_doc)
    (output_dir / "translation.md").write_text(
        write_bilingual_md(result["segments"], result["glossary"], anchors_doc), encoding="utf-8")
    (output_dir / "glossary.csv").write_text(
        write_glossary_csv(result["glossary"], by_id), encoding="utf-8")
    result["artifacts"] = [
        {"path": "result.json", "kind": "json", "description": "结构化结果（契约+双语数据）"},
        {"path": "translation.md", "kind": "markdown", "description": "段落级双语对照（人可读）"},
        {"path": "glossary.csv", "kind": "csv", "description": "术语表（源词/译名/证据）"},
    ]
    save_json(output_dir / "result.json", result)

    log(json.dumps({"case_id": result["case_id"], "status": result["status"],
                    "segments": len(result["segments"]), "glossary": len(result["glossary"]),
                    "fail_count": len(errors), "warn_count": len(warnings),
                    "out": str(output_dir)}, ensure_ascii=False))
    return 0


# ---------------- selfcheck ----------------

def cmd_selfcheck(args):
    work_dir = args.work or WORK_DIR
    output_dir = args.output or OUTPUT_DIR
    result = load_json(output_dir / "result.json")
    anchors_doc = load_json(work_dir / "anchors.json")
    case_data = load_json(INPUT_DIR / "case.json", {})
    if result is None:
        log(json.dumps({"verdict": "FAIL", "errors": ["result.json 缺失"], "out": str(output_dir)},
                       ensure_ascii=False))
        return 0
    if not anchors_doc:
        anchors_doc = {"case_id": result.get("case_id", "unknown"), "input_id": "unknown",
                       "anchor_count": 0, "synthetic_count": 0, "anchors": []}
    official_keys = ic.find_output_contract_keys(case_data)
    missing_env = [k for k in ENVELOPE_KEYS if k not in result]
    errors, warnings, stats = vr.run_checks(result, anchors_doc, official_keys)
    if missing_env:
        errors.append("信封字段缺失: {}".format(", ".join(missing_env)))
    verdict = "PASS" if not errors else "FAIL"
    payload = {"verdict": verdict, "error_count": len(errors), "warning_count": len(warnings),
               "errors": errors, "warnings": warnings, **stats,
               "envelope_missing": missing_env,
               "note": "selfcheck 只复检，不重做。"}
    save_json(output_dir / "selfcheck.json", payload)
    log(json.dumps({"verdict": verdict, "errors": len(errors), "warnings": len(warnings),
                    "envelope_missing": missing_env, "out": str(output_dir / "selfcheck.json")},
                   ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="盘点输入并落 partial 骨架")
    p.add_argument("--case", default=None)
    p.add_argument("--work", default=None)
    p.add_argument("--output", default=None)
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("ingest", help="把外部抽取的正文登记为锚点（PDF-only 案例）")
    p.add_argument("--text", required=True, help="抽取文本文件（纯文本按空行分段，或 JSON paragraphs 列表）")
    p.add_argument("--work", default=None)
    p.add_argument("--output", default=None)
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("show", help="打印原文锚点")
    p.add_argument("--work", default=None)
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("check", help="校验 draft.json")
    p.add_argument("--work", default=None)
    p.add_argument("--output", default=None)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("build", help="映射并最终落盘（无条件 finalize）")
    p.add_argument("--work", default=None)
    p.add_argument("--output", default=None)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("selfcheck", help="复检 result.json")
    p.add_argument("--work", default=None)
    p.add_argument("--output", default=None)
    p.set_defaults(func=cmd_selfcheck)

    args = ap.parse_args()
    try:
        return args.func(args)
    except SystemExit:
        raise
    except Exception as exc:  # 任何异常都写降级结果，恒 0 退出
        out = Path(args.output) if getattr(args, "output", None) else OUTPUT_DIR
        try:
            out.mkdir(parents=True, exist_ok=True)
            r = envelope("unknown", "cannot_determine", "命令 {} 异常: {}".format(args.cmd, exc))
            r["errors"].append("{} 失败: {}".format(args.cmd, exc))
            r["runtime"]["elapsed_seconds"] = round(time.time() - START_TIME, 1)
            save_json(out / "result.json", r)
        except Exception:
            pass
        log(json.dumps({"error": "{} 失败: {}".format(args.cmd, exc)}, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    sys.exit(main())
