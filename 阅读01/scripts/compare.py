#!/usr/bin/env python3
"""Step 4 公平对照：从两个 result.json 真算指标，生成对照表。

用法:
    python compare.py --baseline <基础Agent.json> --skill <加载Skill.json> \
        --ordered /app/work/ordered.json --out /app/output/comparison.md

指标：顺序正确率、块覆盖率、定位可回率、页眉页脚分离率、未读标注率。
依赖: 仅标准库。数字全部真算，禁止手写。
"""
import argparse
import json
import sys
from pathlib import Path

from verify_result import evidence_errors


def norm(s):
    return " ".join(str(s or "").split()).strip()


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def pct(a, b):
    return 0.0 if not b else round(100.0 * a / b, 1)


def metrics(result, ordered):
    if not result:
        return None
    oblocks = ordered.get("blocks", [])
    o_ids = [str(b.get("block_id")) for b in oblocks]
    r_blocks = [b for b in (result.get("blocks") or []) if isinstance(b, dict)]
    r_ids = [str(b.get("block_id")) for b in r_blocks]

    # 顺序正确率：result 块 id 序列与 ordered 一致的比例（按位置逐个比对）
    matched = sum(1 for a, b in zip(r_ids, o_ids) if a == b)
    order_acc = pct(matched, max(len(o_ids), 1))

    # 块覆盖率：ordered 中的块被 result 覆盖
    covered = len(set(o_ids) & set(r_ids))
    coverage = pct(covered, len(o_ids))

    # 核对完整引文及其在原始清单中的页与区块。
    originals = {str(block["block_id"]): block for block in oblocks}
    loc_ok = sum(not evidence_errors(block, originals.get(str(block.get("block_id"))))
                 for block in r_blocks)
    loc_rate = pct(loc_ok, len(r_blocks))

    # 页眉页脚分离率：non_body 中确有条目
    nb = [x for x in (result.get("non_body") or []) if isinstance(x, dict)]
    hf_sep = 100.0 if nb else 0.0

    # 未读标注率：unreadable 块有 note
    unread = [b for b in r_blocks if b.get("unreadable")]
    unread_ok = sum(1 for b in unread if norm(b.get("note")))
    unread_rate = pct(unread_ok, len(unread)) if unread else 100.0

    return {
        "顺序正确率": (matched, len(o_ids), order_acc),
        "块覆盖率": (covered, len(o_ids), coverage),
        "定位可回率": (loc_ok, len(r_blocks), loc_rate),
        "页眉页脚分离率": (len(nb), len(nb), hf_sep),
        "未读标注率": (unread_ok, len(unread), unread_rate),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--ordered", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    ordered = load(args.ordered)
    mb = metrics(load(args.baseline), ordered)
    ms = metrics(load(args.skill), ordered)

    lines = [
        "# 公平对照表（使用增益证据）", "",
        "> 由 `scripts/compare.py` 从两个结果文件真实计算，不手写数字。",
        "> 对照条件：同一 PDF、同一预算、同一 ordered 基准、同一页眉页脚判定口径。", "",
        "| 指标 | 基础 Agent | 加载 Skill | 提升 |", "|---|---|---|---|",
    ]
    if mb and ms:
        for name in mb:
            _, _, bp = mb[name]
            _, _, sp = ms[name]
            lines.append("| {} | {}% | {}% | {:+} 个百分点 |".format(
                name, bp, sp, round(sp - bp, 1)))

    lines += ["", "## 口径说明", "",
              "- 顺序正确率：result 块序列与坐标重排结果逐位置一致的占比（串栏会掉分）。",
              "- 块覆盖率：ordered 中的块被 result 覆盖的占比。",
              "- 定位可回率：页码、区块 ID 与来源相符且完整短引可核的块占比。",
              "- 页眉页脚分离率：non_body 中确有非正文条目。",
              "- 未读标注率：unreadable 块有原因说明的占比。",
              "- 客观指标由脚本算；逐字准确性仍需人工抽样比对。", ""]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"out": str(out), "baseline": bool(mb), "skill": bool(ms)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
