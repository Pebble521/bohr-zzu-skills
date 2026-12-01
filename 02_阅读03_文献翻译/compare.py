#!/usr/bin/env python3
"""Step 4 公平对照：从两个 result.json 真算指标，生成对照表（使用增益的证据）。

用法:
    python compare.py --baseline <基础Agent结果.json> --skill <加载Skill结果.json> \
        --anchors /app/work/anchors.json --out /app/output/comparison.md
    # 可选：把人工盲评/耗时记录传入，做更完整的对照
    python compare.py ... --review baseline_review.json --skill-review skill_review.json

指标全部由脚本从结果文件计算，禁止手写漂亮数字。
依赖: 仅 Python 标准库。

比较双方使用同一锚点及公共术语表；指标口径见生成报告。
"""
import argparse
import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from build_glossary import expected_terms, term_matches, validate_glossary
from inspect_case import fidelity_candidates
from verify_result import candidate_documented, evidence_matches, token_differences


def norm(s):
    return " ".join(str(s or "").split()).strip()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pct(num, den):
    return round(100.0 * num / den, 1) if den else None


def metrics(result, anchors, term_map):
    if not result:
        return None
    anchor_list = anchors.get("anchors", [])
    anchor_map = {str(a["anchor_id"]): a for a in anchor_list}
    segs = [s for s in (result.get("segments") or []) if isinstance(s, dict)]
    grouped = {}
    for seg in segs:
        grouped.setdefault(str(seg.get("source_anchor")), []).append(seg)
    aligned = {}
    for aid, anchor in anchor_map.items():
        matches = grouped.get(aid, [])
        if len(matches) != 1:
            continue
        seg = matches[0]
        if (norm(seg.get("source_text")) == norm(anchor.get("text"))
                and (not seg.get("source_id") or seg["source_id"] == anchor.get("source_id"))
                and norm(seg.get("translation")) and not seg.get("untranslated")):
            aligned[aid] = seg

    tu_total = tu_ok = token_ok = ev_total = ev_ok = 0
    for aid, anchor in anchor_map.items():
        source = norm(anchor.get("text"))
        translation = norm(aligned.get(aid, {}).get("translation"))
        needed = expected_terms(term_map, source)
        tu_total += len(needed)
        tu_ok += sum(term_matches(translation, entry["translation"]) for entry in needed.values())
        token_ok += bool(aid in aligned and not list(token_differences(source, translation)))
        evidence = aligned.get(aid, {}).get("evidence")
        evidence = [evidence] if isinstance(evidence, dict) else evidence or []
        ev_total += len(evidence) or 1
        ev_ok += sum(evidence_matches(item, anchor) for item in evidence)

    fid = result.get("fidelity_check") or []
    declared = {(f.get("kind"), norm(f.get("source_value")), str(f.get("anchor_id")))
                for f in fid if isinstance(f, dict)}
    candidates = fidelity_candidates(anchor_list)
    cand_ok = sum(candidate_documented(f, declared) for f in candidates)
    total_anchors = len(anchor_map)
    covered_valid = len(aligned)
    cand_total = len(candidates)

    # 未译标注率
    un_total = un_ok = 0
    for s in segs:
        for u in s.get("untranslated") or []:
            if not isinstance(u, dict):
                continue
            un_total += 1
            if norm(u.get("reason")) and norm(u.get("action")):
                un_ok += 1

    return {
        "锁定术语覆盖率": (tu_ok, tu_total, pct(tu_ok, tu_total)),
        "段落完整率": (covered_valid, total_anchors, pct(covered_valid, total_anchors)),
        "保真处理率": (cand_ok, cand_total, pct(cand_ok, cand_total)),
        "证据可核率": (ev_ok, ev_total, pct(ev_ok, ev_total)),
        "未译标注率": (un_ok, un_total, pct(un_ok, un_total)),
        "可机械核对项段落通过率": (token_ok, total_anchors, pct(token_ok, total_anchors)),
    }


def review_metrics(path):
    if not path:
        return None
    try:
        d = load_json(path)
    except Exception:
        return None
    return d  # 人工盲评/耗时原样保留，脚本不加工


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--anchors", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--glossary", help="对照前冻结的公共术语表。未提供时不计算术语覆盖率")
    ap.add_argument("--review", default=None, help="可选：基础 Agent 人工盲评/耗时 JSON")
    ap.add_argument("--skill-review", default=None, help="可选：加载 Skill 人工盲评/耗时 JSON")
    args = ap.parse_args()

    anchors = load_json(args.anchors)
    base = load_json(args.baseline)
    skill = load_json(args.skill)
    term_map = {}
    if args.glossary:
        glossary = load_json(args.glossary)
        entries = glossary.get("glossary", []) if isinstance(glossary, dict) else glossary
        term_map, errors, _ = validate_glossary(entries, {a["anchor_id"]: a for a in anchors["anchors"]})
        if errors:
            ap.error("公共术语表不合法: " + "；".join(errors))
    mb = metrics(base, anchors, term_map)
    ms = metrics(skill, anchors, term_map)

    lines = [
        "# 公平对照表（使用增益证据）",
        "",
        "> 本表由 `scripts/compare.py` 从两个结果文件真实计算，不手写数字。",
        "> 对照条件：同一文献、同一术语表口径、同一预算、同一锚点集合。",
        "",
        "| 指标 | 基础 Agent | 加载 Skill | 提升 |",
        "|---|---|---|---|",
    ]
    if mb and ms:
        for name in mb:
            b_ok, b_tot, b_pct = mb[name]
            s_ok, s_tot, s_pct = ms[name]
            b_display = "未测" if b_pct is None else f"{b_ok}/{b_tot}（{b_pct}%）"
            s_display = "未测" if s_pct is None else f"{s_ok}/{s_tot}（{s_pct}%）"
            delta = "—" if b_pct is None or s_pct is None else f"{100 * (s_ok / s_tot - b_ok / b_tot):+.1f} 个百分点"
            lines.append(f"| {name} | {b_display} | {s_display} | {delta} |")

    lines += ["", "## 口径说明", "",
              "- 锁定术语覆盖率：按预先冻结的公共术语表，统计原文有对应术语且实际译文落实译名的段落-术语对。",
              "- 段落完整率：唯一对照整段原文且有译文、无未译声明的锚点占比。",
              "- 保真处理率：抽出的候选中有 fidelity_check 记录的占比。",
              "- 证据可核率：完整短引能在本段核到的占比，每个缺少证据的原文段计一次未命中。",
              "- 未译标注率：untranslated 项中有 reason 和 action 的占比。",
              "- 可机械核对项段落通过率：原文与译文中的可识别数字、引文、数值单位对、公式符号和图表编号均保留的段落占比。",
              ""]

    rb = review_metrics(args.review)
    rs = review_metrics(args.skill_review)
    if rb or rs:
        lines += ["## 人工盲评 / 耗时（原始记录，脚本不加工）", "",
                  "| 来源 | 原始记录 |", "|---|---|",
                  "| 基础 Agent | {} |".format(json.dumps(rb, ensure_ascii=False) if rb else "（未提供）"),
                  "| 加载 Skill | {} |".format(json.dumps(rs, ensure_ascii=False) if rs else "（未提供）"), ""]

    lines += ["## 复现命令", "",
              "```bash",
              "python scripts/compare.py --baseline <基础Agent.json> --skill <加载Skill.json> \\",
              "    --anchors /app/work/anchors.json --out /app/output/comparison.md",
              "```", ""]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"out": str(out_path), "baseline_metrics": bool(mb),
                      "skill_metrics": bool(ms)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
