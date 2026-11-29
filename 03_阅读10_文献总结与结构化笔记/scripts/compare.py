#!/usr/bin/env python3
"""生成公平对照表：基础 Agent vs 加载 Skill 后的实际产物差异。

用法:
    python compare.py --baseline baseline_result.json --skill skill_result.json \
        [--anchors /app/work/anchors.json] [--baseline-seconds 120] [--skill-seconds 95] \
        --out /app/output/comparison.md

注意：所有指标从输入文件真实计算；无数据时写"未提供"，禁止手写估算值。
"""
import argparse
import json
import re
from pathlib import Path
from verify_result import index_anchors, matching_anchor

TOP_REQUIRED = ["case_id", "input_id", "status", "paper_card", "section_notes",
                "knowledge_points", "claims", "source_map", "uncertainty", "changes"]
BLOCKS = ("research_question", "data", "method_conditions",
          "findings", "limitations", "preconditions")


def norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def load(path):
    if not path:
        return None
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def iter_evidence(node):
    out = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "evidence":
                vals = v if isinstance(v, list) else ([v] if isinstance(v, dict) else [])
                out.extend([e for e in vals if isinstance(e, dict)])
            else:
                out.extend(iter_evidence(v))
    elif isinstance(node, list):
        for v in node:
            out.extend(iter_evidence(v))
    return out


def rate(num, den):
    if not den:
        return "未提供"
    return "{}/{} ({:.1f}%)".format(num, den, 100.0 * num / den)


def metrics(result, anchors_doc):
    if not result:
        return {}
    card = result.get("paper_card") or {}
    anchors = (anchors_doc or {}).get("anchors") or []
    by_id = index_anchors(anchors)
    multi_source = len({a.get("source_id") for a in anchors}) > 1

    present = sum(1 for k in TOP_REQUIRED if k in result)
    blocks_present = sum(1 for b in BLOCKS if b in card)
    key_elements = 0
    for b in ("research_question", "data", "method_conditions"):
        v = card.get(b)
        if isinstance(v, dict) and norm(v.get("value")):
            key_elements += 1
    for b in ("findings", "limitations", "preconditions"):
        if isinstance(card.get(b), list) and card[b]:
            key_elements += 1

    claims = result.get("claims") or []
    claims_with_ev = sum(1 for c in claims if isinstance(c, dict) and c.get("evidence"))
    evs = iter_evidence(result)
    anchor_hits = 0
    quote_hits = 0
    for e in evs:
        anchor = matching_anchor(e, by_id, multi_source)
        if anchor is None:
            continue
        anchor_hits += 1
        quote = norm(e.get("quote"))
        if quote and quote in norm(anchor.get("text")):
            quote_hits += 1

    empty_blocks = []
    for b in ("research_question", "data", "method_conditions"):
        v = card.get(b)
        if not (isinstance(v, dict) and norm(v.get("value"))):
            empty_blocks.append(b)
    for b in ("findings", "limitations", "preconditions"):
        if not (isinstance(card.get(b), list) and card[b]):
            empty_blocks.append(b)
    unc_text = norm(json.dumps(result.get("uncertainty") or [], ensure_ascii=False))
    marked = sum(1 for b in empty_blocks if b.lower() in unc_text.lower())

    return {
        "顶层字段完整率": rate(present, len(TOP_REQUIRED)),
        "卡片六块齐备率": rate(blocks_present, len(BLOCKS)),
        "关键要素覆盖率": rate(key_elements, len(BLOCKS)),
        "论断有证据率": rate(claims_with_ev, len(claims)),
        "锚点命中率": rate(anchor_hits, len(evs) if anchors_doc is not None else 0),
        "引文可核率": rate(quote_hits, len(evs) if anchors_doc is not None else 0),
        "未报告标注率": rate(marked, len(empty_blocks)),
        "前提字段单列": "是" if isinstance(card.get("preconditions"), list) and card["preconditions"] else "否",
        "证据条数": str(len(evs)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--anchors", default=None)
    ap.add_argument("--baseline-seconds", default=None)
    ap.add_argument("--skill-seconds", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    baseline = load(args.baseline)
    skill = load(args.skill)
    anchors = load(args.anchors) if args.anchors else None
    mb, ms = metrics(baseline, anchors), metrics(skill, anchors)

    criteria = {
        "顶层字段完整率": "官方 output_contract 与本技能规范顶层字段是否齐全",
        "卡片六块齐备率": "研究问题/数据/方法条件/发现/局限/前提 六块是否都存在",
        "关键要素覆盖率": "上述六块是否有实际内容（null 或空数组不算）",
        "论断有证据率": "claims 中带非空 evidence 的比例",
        "锚点命中率": "所有证据中，能按来源和锚点 ID 唯一定位的比例",
        "引文可核率": "所有证据中，短引全文为对应锚点连续片段的比例（允许空白差异）",
        "未报告标注率": "null/空字段在 uncertainty 中有对应说明的比例",
        "前提字段单列": "preconditions 是否作为独立字段而非混在局限里",
        "证据条数": "本案实际产出的完整证据条目数",
    }

    lines = [
        "# 公平对照表：基础 Agent vs 加载 Skill",
        "",
        "> 对照条件：同论文材料、同解析方式、同预算、同评分口径；数据均由脚本从实际产物计算，无手写估算。",
        "",
        "| 指标 | 基础 Agent | 加载 Skill 后 | 判定口径 |",
        "|---|---|---|---|",
    ]
    for k in criteria:
        lines.append("| {} | {} | {} | {} |".format(
            k, mb.get(k, "未提供"), ms.get(k, "未提供"), criteria[k]))
    lines += [
        "| 处理耗时（秒） | {} | {} | 同一计时口径，由运行记录填入 |".format(
            args.baseline_seconds or "未提供", args.skill_seconds or "未提供"),
        "",
        "## 使用说明",
        "",
        "- 两个结果文件须来自同一 case、同一输入材料，否则本表无意义。",
        "- `anchors` 不提供时，锚点/引文指标写“未提供”，不得用人工估计填充。",
        "- 时效差异须同时报告是否牺牲了质量，不能只看秒数。",
        "- 本表是参赛材料的一部分；评审以固定案例与实际运行记录为准。",
        "",
    ]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"out": str(out), "metrics": len(criteria)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
