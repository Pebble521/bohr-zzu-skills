#!/usr/bin/env python3
"""Step 0 摸底：从 case.json 抽取锚点、候选术语与保真项候选。

只读输入，不改 case.json。输出：
  <out>/anchors.json    段落锚点（供 verify_result.py 核 quote）
  <out>/candidates.json 候选术语 + 保真项候选（供人工建术语表/填 fidelity_check）
  <out>/manifest.md     人可读摸底报告

用法:
    python inspect_case.py --case /input/case.json --out /app/work

依赖: 仅 Python 标准库。无需 pip 安装。
锚点策略：优先用材料自带的稳定标识（paragraph_id / block_id / id / section_id），
没有则生成 synthetic 锚点 s1..sn 并在 synthetic=true 标注。禁止伪造页码。
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# ---------- 文本抽取 ----------

META_KEYS = {"case_id", "input_id", "task", "task_description", "instruction",
             "output_contract", "description", "title", "name", "label",
             "warning", "_warning", "source_id", "locator_type", "metadata",
             "scoring", "config", "source_label", "paper_title", "filename"}
ID_KEYS = ("paragraph_id", "block_id", "section_id", "para_id", "id", "locator")
TEXT_KEYS = ("text", "content", "paragraph", "body", "sentence", "raw", "value", "full_text", "abstract")
EXTRA_TEXT_KEYS = {"heading", "caption", "table_header", "formula", "equation"}
TEXT_LIST_KEYS = {"paragraphs", "blocks", "sentences", "captions", "headers", "cells"}
MATERIAL_KEYS = ("material", "materials", "document", "documents", "papers", "sources", "input", "inputs")


def looks_like_text(s):
    if not isinstance(s, str) or len(s) < 25:
        return False
    letters = sum(1 for c in s if c.isalpha())
    return letters >= 15 and (" " in s or "\n" in s or "\u4e00" <= s[:1] <= "\u9fff")


def stable_locator(node, key):
    """从材料自带字段里找稳定标识；找不到返回 None。不造页码。"""
    if not isinstance(node, dict):
        return None
    for k in ID_KEYS:
        if k in node and node[k] not in (None, ""):
            value = str(node[k])
            return value if k == "locator" and "=" in value else "{}={}".format(k, value)
    if node.get("page") not in (None, ""):
        return "page={}".format(node["page"])
    if key and isinstance(key, str) and re.fullmatch(r"p\d+|s\d+|para\d+|block\d+", key):
        return "key={}".format(key)
    return None


def collect_segments(node, source_id="", path="$", out=None, allow_short=False):
    """递归收集文本段落，返回 [(text, locator, source_id)]。"""
    if out is None:
        out = []
    if isinstance(node, dict):
        # source_id 作为整棵子树的来源标识向下传递（即使它在 META_KEYS 里，也不当正文）
        own_sid = source_id
        if node.get("source_id") not in (None, ""):
            own_sid = str(node["source_id"])
        # 若本节点自身带稳定 ID 且有文本字段，优先作为一段
        loc = stable_locator(node, path.split(".")[-1])
        # 优先选择同一块的正文，兼容有 text/content 两种表示的输入。
        body_key = next((k for k in TEXT_KEYS if isinstance(node.get(k), str) and node[k].strip()), None)
        for k, v in node.items():
            if isinstance(v, str):
                if k == body_key or k in EXTRA_TEXT_KEYS or (k == "title" and path != "$"):
                    if v.strip():
                        out.append((v, loc, own_sid))
                elif body_key is None and k not in META_KEYS and k not in ID_KEYS:
                    collect_segments(v, own_sid, "{}.{}".format(path, k), out)
            elif k not in META_KEYS and k not in ID_KEYS:
                collect_segments(v, own_sid, "{}.{}".format(path, k), out, k in TEXT_LIST_KEYS)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            collect_segments(v, source_id, "{}[{}]".format(path, i), out, allow_short)
    elif looks_like_text(node) or (allow_short and isinstance(node, str) and node.strip()):
        out.append((node, None, source_id))
    return out


def find_case_meta(data):
    case_id = str(data.get("case_id") or data.get("id") or "unknown")
    input_id = str(data.get("input_id") or data.get("inputId") or case_id)
    return case_id, input_id


def find_output_contract_keys(data, depth=0):
    keys = set()
    if depth > 8:
        return keys
    if isinstance(data, dict):
        for k, v in data.items():
            if k == "output_contract":
                if isinstance(v, dict):
                    for kk in ("required", "fields", "required_fields", "properties"):
                        vv = v.get(kk)
                        if isinstance(vv, dict):
                            keys.update(vv.keys())
                        elif isinstance(vv, list):
                            keys.update(str(x) for x in vv if isinstance(x, str))
                elif isinstance(v, list):
                    keys.update(str(x) for x in v if isinstance(x, str))
            keys |= find_output_contract_keys(v, depth + 1)
    elif isinstance(data, list):
        for x in data:
            keys |= find_output_contract_keys(x, depth + 1)
    return keys


# ---------- 候选抽取 ----------

STOP = set(("the and of in for to a an is are was were this that with from by on at as "
            "we our it its be been or but not no if then than into over under between "
            "which who whom whose their they them he she his her its also may can will "
            "have has had do does did done using used use based results result study "
            "studies data analysis method methods group groups patients patient").split())

WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-']{2,}")
ABBR_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,9})\b")


def candidate_terms(anchors):
    """抽候选术语：高频英文 n-gram + 括号缩写。返回按频次排序的条目。"""
    unigram = Counter()
    bigram = Counter()
    trigram = Counter()
    abbrev = Counter()
    for a in anchors:
        text = a.get("text", "")
        words = [w.lower() for w in WORD_RE.findall(text)]
        clean = [w for w in words if w not in STOP]
        unigram.update(clean)
        bigram.update(" ".join(clean[i:i + 2]) for i in range(len(clean) - 1))
        trigram.update(" ".join(clean[i:i + 3]) for i in range(len(clean) - 2))
        for m in ABBR_RE.finditer(text):
            a = m.group(1)
            if a.lower() not in STOP and len(a) >= 2:
                abbrev[a] += 1

    items = []
    seen = set()
    for label, counter, minf in (("unigram", unigram, 3),
                                 ("bigram", bigram, 2),
                                 ("trigram", trigram, 2)):
        for term, freq in counter.most_common(60):
            if freq < minf or term in seen:
                continue
            seen.add(term)
            items.append({"term": term, "kind": label, "frequency": freq,
                          "decision_basis": "待人工确认"})
    for a, freq in abbrev.most_common(30):
        if freq >= 2 and ("abbr:" + a) not in seen:
            seen.add("abbr:" + a)
            items.append({"term": a, "kind": "abbreviation", "frequency": freq,
                          "decision_basis": "待人工确认"})
    return items


# ---------- 保真项候选 ----------

CITATION_RE = re.compile(r"\[\s*\d+(?:\s*[-–,;]\s*\d+)*\s*\]")
NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9_.])(?<![A-Za-z]-)(?:[+−-])?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+−-]?\d+)?(?:\s*[%‰])?"
)
# 仅匹配显式的量/统计符号与数值关系，避免把普通句中的夹注当作公式。
NUMERIC_OPERAND = r"(?:[+−-])?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+−-]?\d+)?"
SYMBOL_OPERAND = r"(?:[A-Za-zα-ωΑ-Ω](?:_[A-Za-z0-9]+)?|HR|OR|RR|CI|SD|AUC)"
RELATION_OP = r"(?:<=|>=|!=|≤|≥|≠|<|>|=)"
RELATION_RE = re.compile(
    rf"(?<![A-Za-z0-9_.])(?:{SYMBOL_OPERAND}\s*{RELATION_OP}\s*{NUMERIC_OPERAND}"
    rf"|{NUMERIC_OPERAND}\s*{RELATION_OP}\s*{SYMBOL_OPERAND})(?![A-Za-z0-9_]|\.\d|,\d{{3}})"
)
RELATION_TRANSLATION = str.maketrans({"≤": "<=", "≥": ">=", "≠": "!="})

UNIT_PAIRS = (
    ("mmHg", ("mmHg", "毫米汞柱")), ("kPa", ("kPa", "千帕")),
    ("mg", ("mg", "毫克")), ("kg", ("kg", "千克", "公斤")),
    ("μg", ("μg", "µg", "ug", "微克")), ("mL", ("mL", "ml", "毫升")),
    ("mmol", ("mmol", "毫摩尔")), ("°C", ("°C", "摄氏度")),
)
UNIT_LOOKUP = {alias: canonical for canonical, aliases in UNIT_PAIRS for alias in aliases}
UNIT_RE = re.compile(
    r"(?P<value>" + NUMBER_RE.pattern + r")\s*(?P<unit>" + "|".join(map(re.escape, UNIT_LOOKUP)) + r")(?![A-Za-z])"
)
OBJECT_RE = re.compile(
    r"(?P<label>\b(?:Fig(?:ure)?s?\.?|Tables?)|图|表)\s*(?P<id>[A-Z]?\d+[A-Z]?)(?![A-Za-z0-9])", re.I
)
MATH_MARKS = frozenset("<>≤≥≠=±×÷∑∫√∞")
TOKEN_TRANSLATION = str.maketrans("０１２３４５６７８９％．［］＋－−–", "0123456789%.[]+---")


def protected_tokens(value):
    """从正文提取可机械复核的数字、方括号引用与明确单位，保留出现次数。"""
    text = value.translate(TOKEN_TRANSLATION)
    citations = Counter(re.sub(r"\s", "", match.group()) for match in CITATION_RE.finditer(text))
    body = CITATION_RE.sub(" ", text)
    numbers = Counter(re.sub(r"\s", "", match.group()) for match in NUMBER_RE.finditer(body))
    units = Counter(match["value"].strip() + " " + UNIT_LOOKUP[match["unit"]]
                    for match in UNIT_RE.finditer(body))
    objects = Counter(
        ("figure" if match["label"] == "图" or match["label"].lower().startswith("fig") else "table",
         match["id"].lower())
        for match in OBJECT_RE.finditer(body)
    )
    relations = Counter(
        re.sub(r"\s+", "", match.group()).translate(RELATION_TRANSLATION)
        for match in RELATION_RE.finditer(body)
    )
    return {"number": numbers, "citation": citations, "unit": units, "relation": relations,
            "formula": Counter(mark for mark in RELATION_RE.sub(" ", body) if mark in MATH_MARKS),
            "figure_table": objects}


PATTERNS = OrderedDict([
    ("number", NUMBER_RE),
    ("unit", re.compile(r"\b(?:mg|g|kg|mL|ml|L|mmol|mol|μm|um|nm|mm|cm|m|mmHg|kPa|min|h|s|days?|weeks?|years?)\b")),
    ("citation", re.compile(CITATION_RE.pattern + r"|\(\s*\d{4}[a-z]?\s*\)")),
    ("formula", re.compile(r"[∑∫√±×÷≤≥≈≠αβγδθλμσπχ²³=<>]")),
    ("negation", re.compile(r"\b(?:no|not|never|none|without|neither|nor|hardly|rarely|cannot|failed to|lack of|absence of|significant(?:ly)?|non-?significant)\b|(?:没有|不显著|无显著|未见|未能|并非|显著)")),
    ("figure_table", OBJECT_RE),
    ("qualifier", re.compile(r"\b(?:may|might|could|suggest|indicate|likely|possibly|approximately|about|roughly|only|predominantly|primarily|however|although|whereas|while|but)\b|(?:可能|似乎|提示|表明|大约|仅限|主要|然而|尽管)")),
])


def fidelity_candidates(anchors):
    out = []
    for a in anchors:
        text = a.get("text", "")
        numeric_text = CITATION_RE.sub(lambda m: " " * len(m.group()), text)
        for kind, pat in PATTERNS.items():
            for m in pat.finditer(numeric_text if kind == "number" else text):
                val = m.group(0).strip()
                if not val:
                    continue
                out.append({"kind": kind, "source_value": val,
                            "anchor_id": a["anchor_id"],
                            "status": "kept",
                            "note": ""})
    # 去重
    uniq, seen = [], set()
    for x in out:
        key = (x["kind"], x["source_value"], x["anchor_id"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(x)
    return uniq


REVIEW_PATTERNS = {
    "否定与限定": (PATTERNS["negation"], PATTERNS["qualifier"]),
    "关联、因果、让步与比较": (re.compile(
        r"\b(?:associat\w*|correlat\w*|predict\w*|caus\w*|lead(?:s)? to|result(?:s)? in"
        r"|although|though|whereas|while|despite|in contrast|by contrast|compared (?:with|to)"
        r"|rather than|instead|because|since|therefore|thus|hence)\b"
        r"|相关|关联|预测|因果|导致|尽管|虽然|然而|相比之下|而非", re.I),),
    "指代与回指": (re.compile(
        r"\b(?:this|that|these|those|it|they|them|their|its|which|the former|the latter)\b"
        r"|其|该|此|这|那|前者|后者|其中"),),
    "统计与量表": (re.compile(
        r"\b(?:confidence interval|hazard ratio|odds ratio|adjusted|per.protocol|reverse.scor\w*|Likert)\b"
        r"|置信区间|调整后|按方案|反向计分", re.I), RELATION_RE),
}


def review_queue(anchors):
    queue = []
    for anchor in anchors:
        tags = [label for label, patterns in REVIEW_PATTERNS.items()
                if any(pattern.search(anchor["text"]) for pattern in patterns)]
        if tags:
            queue.append({"anchor_id": anchor["anchor_id"], "checks": tags})
    return queue


def scope_digest(anchors_doc):
    scope = {key: anchors_doc.get(key) for key in ("case_id", "input_id", "anchors")}
    canonical = json.dumps(scope, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_inspection(data):
    """从已解析的 case.json 构建锚点与候选，返回 (anchors_doc, candidates_doc)。

    供 inspect_case.main() 与 main.py 的 init 复用，保证单一锚点口径。
    """
    case_id, input_id = find_case_meta(data)
    roots = [data[k] for k in MATERIAL_KEYS if isinstance(data.get(k), (dict, list))]
    raw = collect_segments(roots or data, str(data.get("source_id") or ""))
    anchors = []
    for i, (text, loc, sid) in enumerate(raw, 1):
        synthetic = loc is None
        anchor_id = "s{}".format(i)
        anchors.append({
            "anchor_id": anchor_id,
            "source_id": sid or "",
            "locator": loc,
            "synthetic": synthetic,
            "text": text,
        })

    terms = candidate_terms(anchors)
    fidelity = fidelity_candidates(anchors)
    contract_keys = sorted(find_output_contract_keys(data))

    anchors_doc = {
        "case_id": case_id,
        "input_id": input_id,
        "anchor_count": len(anchors),
        "synthetic_count": sum(1 for a in anchors if a["synthetic"]),
        "anchors": anchors,
    }
    candidates_doc = {
        "case_id": case_id,
        "output_contract_keys": contract_keys,
        "candidate_terms": terms,
        "fidelity_candidates": fidelity,
        "review_queue": review_queue(anchors),
    }
    return anchors_doc, candidates_doc


# ---------- 主流程 ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True, help="输入 case.json 路径")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--freeze-scope", type=Path, help="首次保存原文锚点指纹")
    args = ap.parse_args()

    case_path = Path(args.case)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    with case_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    anchors_doc, candidates_doc = build_inspection(data)
    case_id = anchors_doc["case_id"]
    input_id = anchors_doc["input_id"]
    anchors = anchors_doc["anchors"]
    terms = candidates_doc["candidate_terms"]
    fidelity = candidates_doc["fidelity_candidates"]
    contract_keys = candidates_doc["output_contract_keys"]

    if args.freeze_scope:
        digest = scope_digest(anchors_doc)
        try:
            with args.freeze_scope.open("x", encoding="utf-8") as lock:
                lock.write(digest + "\n")
        except FileExistsError:
            if args.freeze_scope.read_text(encoding="utf-8").strip() != digest:
                ap.error("范围已冻结，锚点发生变化。重新核对原始任务后另建版本。")

    (out_dir / "anchors.json").write_text(
        json.dumps(anchors_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "candidates.json").write_text(
        json.dumps(candidates_doc, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 摸底报告（Step 0）",
        "",
        "- case_id: {}".format(case_id),
        "- input_id: {}".format(input_id),
        "- 锚点数: {}（其中 synthetic {}）".format(len(anchors), anchors_doc["synthetic_count"]),
        "- 候选术语: {}".format(len(terms)),
        "- 保真项候选: {}".format(len(fidelity)),
        "- output_contract 字段: {}".format(", ".join(contract_keys) if contract_keys else "（输入未声明）"),
        "",
        "## 锚点清单",
        "",
    ]
    for a in anchors:
        loc = a["locator"] or "synthetic"
        lines.append("- `{}` [{}] {}: {}".format(
            a["anchor_id"], loc, a["source_id"] or "-",
            a["text"][:80].replace("\n", " ") + ("…" if len(a["text"]) > 80 else "")))
    lines += ["", "## 候选术语（前 20）", ""]
    for t in terms[:20]:
        lines.append("- `{}` ({}, {})".format(t["term"], t["kind"], t["frequency"]))
    lines += ["", "## 保真项候选（前 30）", ""]
    for f in fidelity[:30]:
        lines.append("- {} `{}` @ {}".format(f["kind"], f["source_value"], f["anchor_id"]))
    (out_dir / "manifest.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps({
        "case_id": case_id,
        "anchors": len(anchors),
        "candidate_terms": len(terms),
        "fidelity_candidates": len(fidelity),
        "out": str(out_dir),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
