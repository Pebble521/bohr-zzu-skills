#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""结果校验入口；--tamper-test 时对 6 类篡改逐一验证能否被内核抓住。

内核判定全部在 check_graph.py，本脚本只编排与报告，不另立标准。
"""
import argparse
import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_graph import check  # noqa: E402


def _set_node(result, node_id, key, value):
    for n in result.get("nodes") or []:
        if str(n.get("node_id")) == node_id:
            n[key] = value
            return True
    return False


def _set_edge(result, edge_id, key, value):
    for e in result.get("edges") or []:
        if str(e.get("edge_id")) == edge_id:
            e[key] = value
            return True
    return False


def tamper_cases(base):
    """返回 (名称, 篡改后结果) 列表；每个 mutator 来自同一合规结果。"""
    cases = []

    r = copy.deepcopy(base)
    r["nodes"][0].pop("source_id", None)
    r["nodes"][1].pop("paragraph_id", None)
    r["edges"][0].pop("quote", None)
    cases.append(("01_节点或边缺证据三元组", r))

    r = copy.deepcopy(base)
    _set_node(r, "N01", "paragraph_id", "p1")
    _set_edge(r, "E01", "paragraph_id", "第1页")
    cases.append(("02_自建页码当定位", r))

    r = copy.deepcopy(base)
    for d in r.get("merge_decisions") or []:
        ids = {str(x) for x in d.get("node_ids") or []}
        if ids == {"N01", "N10"}:
            d["decision"] = "merged"
    _set_node(r, "N10", "canonical_id", "N01")
    _set_node(r, "N10", "merge_basis", {
        "kind": "same_doi", "source_id": "SRC-B", "paragraph_id": "para-B01",
        "quote": "SpectraNet to the MatSyn-B thin-film dataset", "reason": "误合并"
    })
    cases.append(("03_同名不同对象被误合并", r))

    r = copy.deepcopy(base)
    _set_node(r, "N09", "derived_from", ["N07", "N14"])
    cases.append(("04_跨篇数值合成一个结论", r))

    r = copy.deepcopy(base)
    _set_node(r, "N03", "quote", "this phrase does not exist in any anchor")
    cases.append(("05_quote在锚点核不到", r))

    r = copy.deepcopy(base)
    root = r.get("root_metadata") or {}
    for s in r.get("sources") or []:
        if str(s.get("source_id")) != str((r.get("root_attribution") or {}).get("source_id")):
            for f in ("doi", "title", "authors"):
                s[f] = root.get(f)
    cases.append(("06_根DOI套到第二篇", r))

    return cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--out")
    ap.add_argument("--tamper-test", action="store_true")
    args = ap.parse_args()

    with open(args.result, encoding="utf-8") as f:
        result = json.load(f)
    with open(args.case, encoding="utf-8") as f:
        case = json.load(f)

    base = check(result, case)
    if args.out:
        d = os.path.dirname(os.path.abspath(args.out))
        os.makedirs(d, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(base, f, ensure_ascii=False, indent=2)

    print("verify: {} | errors={} warnings={}".format(
        base["verdict"], base["error_count"], base["warning_count"]))
    for e in base["errors"][:10]:
        print("  E:", e)

    if not args.tamper_test:
        return 0 if base["error_count"] == 0 else 1

    print("")
    print("六类篡改测试（须全部被内核抓住）：")
    caught = 0
    for name, mutated in tamper_cases(result):
        rep = check(mutated, case)
        ok = rep["error_count"] > 0
        caught += 1 if ok else 0
        first = rep["errors"][0] if rep["errors"] else "(未抓到)"
        print("  [{}] {} -> errors={} | {}".format(
            "抓到" if ok else "漏抓", name, rep["error_count"], first))
    total = 6
    print("篡改抓到率: {}/{}".format(caught, total))
    return 0 if (base["error_count"] == 0 and caught == total) else 1


if __name__ == "__main__":
    raise SystemExit(main())
