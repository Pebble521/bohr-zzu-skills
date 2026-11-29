#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""图谱内核校验：证据绑定 / 位置口径 / 别名合并 / 跨篇隔离 / 关系词表 / 查询 / 增量。

只读输入，不改结果文件；输出 verification.json。
"""
import argparse
import json
import os
import re

RELATIONS = {
    "USES", "COMPARES", "OUTPERFORMS", "SUPPORTS", "CONTRADICTS",
    "ASSOCIATED_WITH", "MEASURES", "LIMITS",
}
DIRECT_EVIDENCE = {"direct_statement", "measured_value", "author_interpretation"}
FORBIDDEN_EVIDENCE = {"cooccurrence", "review_restatement", "speculation", "figure_table"}
EVIDENCE_TYPES = DIRECT_EVIDENCE | FORBIDDEN_EVIDENCE
STATUSES = {"success", "partial", "cannot_determine", "refused"}
MERGE_KINDS = {"same_doi", "full_abbrev", "author_stated_same_object"}
DECISIONS = {"merged", "distinct", "candidate_rejected"}
ROOT_FIELDS = ("doi", "title", "authors")
IDENTITY_KEYS = ("dataset", "sample", "model", "condition")

PAGE_PATTERNS = [
    re.compile(r"^p\s*\d+$", re.I),
    re.compile(r"^page\s*\d+$", re.I),
    re.compile(r"^第\s*\d+\s*页$"),
    re.compile(r"^\d+\s*页$"),
    re.compile(r"^p\s*\d+\s*[-/]\s*\d+$", re.I),
]


def norm(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def is_page_locator(s):
    v = str(s or "").strip()
    return any(p.fullmatch(v) for p in PAGE_PATTERNS)


def collect_paragraphs(node, inherited_sid, out):
    if isinstance(node, list):
        for v in node:
            collect_paragraphs(v, inherited_sid, out)
        return
    if not isinstance(node, dict):
        return
    sid = node.get("source_id") or inherited_sid
    pid = node.get("paragraph_id")
    text = node.get("text")
    if pid and isinstance(text, str):
        out[(str(sid), str(pid))] = text
    for v in node.values():
        if isinstance(v, (dict, list)):
            collect_paragraphs(v, sid, out)


def build_anchor_map(case):
    out = {}
    collect_paragraphs(case, None, out)
    return out


def doi_map(result):
    m = {}
    for s in result.get("sources") or []:
        if s.get("source_id"):
            m[str(s["source_id"])] = s.get("doi")
    return m


def check_evidence(item, prefix, anchors, errors, warnings, kind):
    """校验 source_id/paragraph_id/quote 三元组；返回该条目涉及的来源集合。"""
    sid = item.get("source_id")
    pid = item.get("paragraph_id")
    quote = item.get("quote")
    if not sid:
        errors.append("{} 缺 source_id".format(prefix))
    if not pid:
        errors.append("{} 缺 paragraph_id".format(prefix))
    elif is_page_locator(pid):
        errors.append("{} 用自建页码当定位: {}（本包无 PDF 页码）".format(prefix, pid))
    if not quote:
        errors.append("{} 缺 quote".format(prefix))
    if sid and pid and quote:
        text = anchors.get((str(sid), str(pid)))
        if text is None:
            errors.append("{} (source_id,paragraph_id)=({}, {}) 不在材料段落表中".format(prefix, sid, pid))
        elif norm(quote) not in norm(text):
            errors.append("{} quote 无法在锚点 {}/{} 中核到连续片段: {}".format(prefix, sid, pid, quote))
        else:
            ratio = len(norm(quote)) / max(1, len(norm(text)))
            if ratio > 0.6:
                warnings.append("{} quote 占段落 {:.0%}，可能非最小充分".format(prefix, ratio))
    return {str(sid)} if sid else set()


def find_decision(decisions, nid_a, nid_b):
    for d in decisions:
        ids = {str(x) for x in (d.get("node_ids") or [])}
        if nid_a in ids and nid_b in ids:
            return d
    return None


def check(result, case):
    errors, warnings = [], []
    anchors = build_anchor_map(case)
    dois = doi_map(result)

    if result.get("case_id") != case.get("case_id"):
        errors.append("case_id 不匹配: result={} case={}".format(result.get("case_id"), case.get("case_id")))

    contract = case.get("output_contract") or {}
    required = contract.get("required") if isinstance(contract, dict) else (contract if isinstance(contract, list) else [])
    for k in required or []:
        if k not in result:
            errors.append("output_contract 必填字段缺失: {}".format(k))

    status = result.get("status")
    if status not in STATUSES:
        errors.append("status 非法: {}".format(status))
    if status and status != "success" and not result.get("status_reason"):
        errors.append("非 success 状态缺 status_reason")

    nodes = result.get("nodes") or []
    edges = result.get("edges") or []
    node_by_id = {}
    for i, n in enumerate(nodes):
        nid = str(n.get("node_id") or "node[{}]".format(i))
        if nid in node_by_id:
            errors.append("重复 node_id: {}".format(nid))
        node_by_id[nid] = n

    for i, n in enumerate(nodes):
        nid = str(n.get("node_id") or "node[{}]".format(i))
        prefix = "$.nodes[{}] ({})".format(i, nid)
        check_evidence(n, prefix, anchors, errors, warnings, "node")

        canonical = n.get("canonical_id")
        if canonical and str(canonical) != nid:
            mb = n.get("merge_basis") or {}
            if not mb:
                errors.append("{} 别名合并缺 merge_basis".format(prefix))
            else:
                for f in ("kind", "source_id", "paragraph_id", "quote"):
                    if not mb.get(f):
                        errors.append("{} merge_basis 缺 {}".format(prefix, f))
                if mb.get("kind") not in MERGE_KINDS:
                    errors.append("{} merge_basis.kind 非法: {}".format(prefix, mb.get("kind")))
                if mb.get("source_id") and mb.get("paragraph_id") and mb.get("quote"):
                    t = anchors.get((str(mb["source_id"]), str(mb["paragraph_id"])))
                    if t is None or norm(mb["quote"]) not in norm(t):
                        errors.append("{} merge_basis 引文无法在锚点核到".format(prefix))
                cn = node_by_id.get(str(canonical))
                if cn is not None and str(cn.get("source_id")) != str(n.get("source_id")):
                    if mb.get("kind") != "same_doi":
                        errors.append("{} 跨来源别名合并只允许 same_doi 依据".format(prefix))
                    elif not dois.get(str(n.get("source_id"))) or \
                            dois.get(str(n.get("source_id"))) != dois.get(str(cn.get("source_id"))):
                        errors.append("{} same_doi 依据不成立：两来源 DOI 不同".format(prefix))

        derived = n.get("derived_from") or []
        d_sids = {str(node_by_id[x].get("source_id")) for x in derived if x in node_by_id}
        if len(d_sids) > 1:
            errors.append("{} 跨篇合成结论：derived_from 涉及多个 source_id {}".format(prefix, sorted(d_sids)))

    edge_ids = set()
    for i, e in enumerate(edges):
        eid = str(e.get("edge_id") or "edge[{}]".format(i))
        prefix = "$.edges[{}] ({})".format(i, eid)
        if eid in edge_ids:
            errors.append("重复 edge_id: {}".format(eid))
        edge_ids.add(eid)
        check_evidence(e, prefix, anchors, errors, warnings, "edge")

        if e.get("relation") not in RELATIONS:
            errors.append("{} relation 不在受控词表: {}".format(prefix, e.get("relation")))
        et = e.get("evidence_type")
        if et in FORBIDDEN_EVIDENCE:
            errors.append("{} 共现/综述转述/推测不得当直接证据: {}".format(prefix, et))
        elif et not in EVIDENCE_TYPES:
            errors.append("{} evidence_type 非法: {}".format(prefix, et))
        if e.get("direction") and e.get("direction") != "forward":
            errors.append("{} 关系方向固定为 forward".format(prefix))

        for role in ("subject", "object"):
            ref = node_by_id.get(str(e.get(role)))
            if ref is None:
                errors.append("{} {} 节点不存在: {}".format(prefix, role, e.get(role)))
            elif e.get("source_id") and str(ref.get("source_id")) != str(e.get("source_id")):
                errors.append("{} 跨篇隔离：边端点 {} 与边来源不同".format(prefix, role))

        derived = e.get("derived_from") or []
        d_sids = {str(node_by_id[x].get("source_id")) for x in derived if x in node_by_id}
        if len(d_sids) > 1:
            errors.append("{} 跨篇合成边：derived_from 涉及多个 source_id".format(prefix))

    # 别名合并决策：同名跨篇不同对象
    decisions = result.get("merge_decisions") or []
    label_groups = {}
    for n in nodes:
        label_groups.setdefault(norm(n.get("label")), []).append(n)
    for label, group in label_groups.items():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if str(a.get("source_id")) == str(b.get("source_id")):
                    continue
                ia, ib = a.get("identity") or {}, b.get("identity") or {}
                diffs = [k for k in IDENTITY_KEYS if ia.get(k) and ib.get(k) and ia.get(k) != ib.get(k)]
                if not diffs:
                    continue
                na, nb = str(a.get("node_id")), str(b.get("node_id"))
                d = find_decision(decisions, na, nb)
                if d is None:
                    errors.append("同名跨篇不同对象未记录 distinct: {} / {}".format(na, nb))
                elif d.get("decision") == "merged":
                    errors.append("同名不同对象被强制合并: {} / {}".format(na, nb))
                if str(a.get("canonical_id")) == nb or str(b.get("canonical_id")) == na:
                    errors.append("同名不同对象被 canonical_id 强制合并: {} / {}".format(na, nb))

    for d in decisions:
        if d.get("decision") not in DECISIONS:
            errors.append("merge_decision.decision 非法: {}".format(d.get("decision")))

    # 跨篇隔离：根元数据归属
    root = result.get("root_metadata") or {}
    primary_sid = str((result.get("root_attribution") or {}).get("source_id"))
    for s in result.get("sources") or []:
        if str(s.get("source_id")) == primary_sid:
            continue
        for f in ROOT_FIELDS:
            rv, sv = root.get(f), s.get(f)
            if rv and sv and rv == sv:
                errors.append("跨篇隔离：根 {} 被套到非第一篇来源 {}".format(f, s.get("source_id")))

    # 查询
    queries = result.get("queries") or []
    if len(queries) < 3:
        errors.append("查询数少于 3 个: {}".format(len(queries)))
    for i, q in enumerate(queries):
        prefix = "$.queries[{}]".format(i)
        for f in ("query_id", "question", "status", "answer"):
            if not q.get(f):
                errors.append("{} 缺 {}".format(prefix, f))
        qstatus = q.get("status")
        if qstatus == "no_result" and q.get("answer") != "无法确定":
            errors.append("{} 无结果查询未标 无法确定".format(prefix))
        for nid in q.get("result_nodes") or []:
            if str(nid) not in node_by_id:
                errors.append("{} result_nodes 引用不存在节点: {}".format(prefix, nid))
        for eid in q.get("result_edges") or []:
            if str(eid) not in edge_ids:
                errors.append("{} result_edges 引用不存在边: {}".format(prefix, eid))
        evidence = q.get("evidence") or []
        if qstatus != "no_result" and not evidence:
            warnings.append("{} 查询缺支撑证据".format(prefix))
        if qstatus == "no_result" and (evidence or q.get("result_nodes") or q.get("result_edges")):
            errors.append("{} no_result 与已返回的节点、边或证据冲突".format(prefix))
        for idx, entry in enumerate(evidence):
            if not isinstance(entry, dict):
                errors.append("{} evidence[{}] 不是对象".format(prefix, idx))
                continue
            check_evidence(entry, "{}.evidence[{}]".format(prefix, idx), anchors, errors, warnings, "query")

    # 增量更新
    inc = result.get("incremental_update") or {}
    for f in ("base_source_id", "added_source_id", "preserved_node_ids", "records"):
        if not inc.get(f):
            errors.append("incremental_update 缺 {}".format(f))
    for nid in inc.get("preserved_node_ids") or []:
        if str(nid) not in node_by_id:
            errors.append("增量更新保留的节点不存在: {}".format(nid))
    for r in inc.get("records") or []:
        if r.get("action") not in {"added", "merged", "distinct", "conflict", "unchanged"}:
            errors.append("增量更新 action 非法: {}".format(r.get("action")))

    verdict = "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS")
    return {
        "verdict": verdict,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "query_count": len(queries),
            "distinct_records": sum(1 for d in decisions if d.get("decision") == "distinct"),
            "merged_records": sum(1 for d in decisions if d.get("decision") == "merged"),
            "anchor_count": len(anchors),
        },
        "case_id": case.get("case_id"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--case", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()
    with open(args.result, encoding="utf-8") as f:
        result = json.load(f)
    with open(args.case, encoding="utf-8") as f:
        case = json.load(f)
    out = check(result, case)
    if args.out:
        d = os.path.dirname(os.path.abspath(args.out))
        os.makedirs(d, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    print("check_graph: {} | errors={} warnings={} nodes={} edges={} queries={}".format(
        out["verdict"], out["error_count"], out["warning_count"],
        out["stats"]["node_count"], out["stats"]["edge_count"], out["stats"]["query_count"]))
    for e in out["errors"][:10]:
        print("  E:", e)
    return 1 if out["error_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
