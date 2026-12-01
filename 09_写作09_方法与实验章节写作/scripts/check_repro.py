#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""内核判据：参数溯源 + 数值可回溯 + 六要素齐全。

对 result.json 与原始 case.json 做客观判定，不修改输入文件。
判定项 C0-C7 与 X1，输出 errors/warnings（含错误码、字段、人工接管位）。

核心口径（对应题面“写得准 / 做得着 / 说得住”，不惩罚“写得全”）：
- 参数值集合必须是原始材料数值集合的子集（补数值被抓，VALUE_NOT_IN_MATERIAL）；
- 正文数值集合必须是原始材料数值集合的子集（正文补数值被抓，NARRATIVE_UNSOURCED_NUMBER）；
- 不再要求“正文集合 == 参数表集合”，因为完整正文必然含队列规模、划分比例、
  重复次数、基线/方法指标等非参数数值，集合相等会把它们误判为不一致。

用法：
  python check_repro.py --result R.json --case C.json --out V.json
  python check_repro.py --selftest                 # 跑 6 类合成篡改 + 1 项缺口降级回归
"""
import argparse
import copy
import json
import os
import re

SOURCE_TYPES = {"config", "log", "material", "author_confirm"}
STATUSES = {"success", "partial", "cannot_determine", "refused"}
REQUIRED_ELEMENTS = ["steps", "setup", "parameters", "dataset", "baseline", "reproducibility"]
REQUIRED_STEP_FIELDS = ["input", "operation", "output", "decision"]
REQUIRED_SETUP_FIELDS = ["hardware", "software", "train", "validation", "test", "repeats"]
REQUIRED_DATASET = ["name", "version", "size", "split_ratio", "random_method", "subsets"]
REQUIRED_BASELINE = ["target", "version", "same_budget", "metrics", "statistical_method", "observed"]
REQUIRED_REPRO = ["code_version", "environment", "random_seed", "command", "data_access"]
REQUIRED_PARAM_FIELDS = ["name", "value", "unit", "target", "source"]

TEXT_KEYS = ("text", "content", "body", "paragraph", "raw")

# 抽取数值时先剔除引用编号 [12] / ［12］、图表编号 图3 / Fig. 2 / Table 1、
# 以及括号式年份引用 (2020)，避免把非实验数值当成参数值。
CITATION_RE = re.compile(r"\[\s*\d+(?:\s*[,，\-\u2013]\s*\d+)*\s*\]|［\s*\d+(?:\s*[,，\-\u2013]\s*\d+)*\s*］")
FIGTAB_RE = re.compile(r"(?:图|表|Figures?|Fig\.?|Tables?)\s*\d+(?:[.\-\u2013]\d+)?", re.I)
YEAR_CITE_RE = re.compile(r"\(\s*(?:19|20)\d{2}[a-z]?\s*\)", re.I)
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*%?")

VAGUE_VERSION_TOKENS = [
    "latest", "newest", "recent", "unknown", "tbd", "n/a", "none", "null",
    "最新", "近期", "最近", "某个", "不详", "版本不明", "待定", "?", "？",
]
VAGUE_LIMIT_RE = re.compile(
    r"(存在一定局限|存在局限|有一定局限|仍存在不足|存在一些不足|有待进一步|"
    r"需要进一步研究|有待更多研究|未来研究|尚需进一步|"
    r"some limitations|limitations remain|need further study|further research is needed)",
    re.I,
)

# 字段短名 -> 用于在 uncertainty 中识别“该字段已标注为材料未报告”的锚词。
# 目的：字段确实缺失但已在 uncertainty 显式标注时，降级为 FIELD_UNREPORTED 警告，
# 而不是报错逼 Agent 编造数据，落实“说得住”。
FIELD_ALIASES = {
    "input": ["输入", "input"],
    "operation": ["操作", "operation", "步骤内容"],
    "output": ["输出", "output"],
    "decision": ["判断", "终止", "决策", "decision", "条件"],
    "hardware": ["硬件", "hardware"],
    "software": ["软件", "software", "依赖版本"],
    "train": ["训练", "train"],
    "validation": ["验证", "验证集", "validation", "val"],
    "test": ["测试", "测试集", "test"],
    "repeats": ["重复", "repeats", "次数"],
    "size": ["规模", "样本量", "数量", "size"],
    "version": ["版本", "version"],
    "split_ratio": ["划分", "split", "比例"],
    "random_method": ["随机", "random", "划分方式"],
    "same_budget": ["预算", "budget", "同预算"],
    "metrics": ["指标", "metric"],
    "statistical_method": ["统计", "statistical", "检验"],
    "observed": ["结果", "observed", "数值", "指标值", "基线值"],
    "code_version": ["代码版本", "commit", "code"],
    "environment": ["环境", "environment", "依赖"],
    "random_seed": ["种子", "seed", "随机种子"],
    "command": ["命令", "command"],
    "data_access": ["数据获取", "data", "数据"],
}


def present(v):
    """字段是否实际有内容；0 与 False 视为有值。"""
    if v is None:
        return False
    if isinstance(v, (str, list, dict, tuple, set)):
        return len(v) > 0
    return True


def norm_num(v):
    return re.sub(r"\s+", "", str(v).strip())


def extract_numbers(text):
    """抽取数值集合，剔除引用编号、图表编号、括号年份引用。"""
    if not isinstance(text, str):
        return set()
    s = CITATION_RE.sub(" ", text)
    s = FIGTAB_RE.sub(" ", s)
    s = YEAR_CITE_RE.sub(" ", s)
    out = set()
    for m in NUM_RE.finditer(s):
        out.add(re.sub(r"\s+", "", m.group(0)))
    return out


def uncertainty_covers(uncertainty, key):
    """判断 uncertainty 是否显式提到某字段（用于缺口降级，避免逼 Agent 编数据）。"""
    if not isinstance(uncertainty, list):
        return False
    anchors = [a for a in FIELD_ALIASES.get(key, [key]) if a]
    if not anchors:
        anchors = [key]
    parts = []
    for u in uncertainty:
        if isinstance(u, dict):
            parts.append(str(u.get("item", "")))
            parts.append(str(u.get("reason", "")))
            parts.append(str(u.get("human_handoff", "")))
        else:
            parts.append(str(u))
    text = " ".join(parts).lower()
    return any(a.lower() in text for a in anchors)


def collect_dict_values(node, out):
    """递归收集 config/log 等结构化字段中的标量值，使仅出现在配置/日志里的数值也可回溯。"""
    if isinstance(node, dict):
        for v in node.values():
            collect_dict_values(v, out)
    elif isinstance(node, list):
        for v in node:
            collect_dict_values(v, out)
    elif isinstance(node, (int, float, bool)):
        out.append(str(node))
    elif isinstance(node, str) and node.strip():
        out.append(node)


def collect_material_text(case):
    """收集 case 中全部原始材料文本与 config/log 标量，用于数值可回溯判定。"""
    chunks = []
    mats = case.get("materials") if isinstance(case, dict) else None
    if isinstance(mats, list):
        for item in mats:
            if isinstance(item, dict):
                for k in TEXT_KEYS:
                    if isinstance(item.get(k), str):
                        chunks.append(item[k])
            elif isinstance(item, str):
                chunks.append(item)
    if not chunks:
        walk_text(case, chunks)
    if isinstance(case, dict):
        for key in ("config", "log"):
            collect_dict_values(case.get(key), chunks)
    return "\n".join(chunks)


def walk_text(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in TEXT_KEYS and isinstance(v, str):
                out.append(v)
            else:
                walk_text(v, out)
    elif isinstance(node, list):
        for v in node:
            walk_text(v, out)


def is_vague_version(v):
    s = str(v).strip().lower()
    if not s:
        return True
    for token in VAGUE_VERSION_TOKENS:
        if token in s:
            return True
    return bool(re.fullmatch(r"v?\?+", s))


def mk(code, message, field, handoff, status=None):
    d = {"code": code, "message": message, "field": field, "human_handoff": handoff}
    if status:
        d["status"] = status
    return d


def append_missing_or_unreported(errors, warnings, missing, uncertainty, prefix,
                                 err_code, handoff_err):
    """缺失字段：已在 uncertainty 标注 -> FIELD_UNREPORTED 警告；否则报错。"""
    for f in missing:
        field_path = prefix + "." + str(f)
        if uncertainty_covers(uncertainty, f):
            warnings.append(mk(
                "FIELD_UNREPORTED",
                "字段缺失但已在 uncertainty 标注为材料未报告: {}".format(field_path),
                field_path, "维持 null 并保留 uncertainty 条目，向作者确认后补齐；不得编造", "partial"))
        else:
            errors.append(mk(err_code, "缺字段: {}".format(field_path), field_path,
                             handoff_err, "partial"))


def run_checks(result, case):
    """执行内核判据。返回 verdict/errors/warnings/checks/metrics/suggested_status。"""
    if not isinstance(result, dict):
        result = {}
    if not isinstance(case, dict):
        case = {}
    elements = result.get("elements") if isinstance(result.get("elements"), dict) else {}
    materials_text = collect_material_text(case)
    config = case.get("config") if isinstance(case.get("config"), dict) else {}
    log = case.get("log") if isinstance(case.get("log"), dict) else {}
    uncertainty = result.get("uncertainty")
    errors, warnings, checks, metrics = [], [], [], {}

    # C0 原始材料可用
    bad = not materials_text.strip()
    if bad:
        errors.append(mk("MATERIAL_MISSING", "原始材料为空，无法进行数值可回溯判定",
                         "materials", "补齐原始材料；否则标 status=cannot_determine", "cannot_determine"))
    metrics["material_available"] = not bad
    checks.append({"id": "C0", "name": "原始材料可用", "ok": not bad,
                   "detail": "材料字符数={}".format(len(materials_text))})

    # C1 六要素齐全（顶层结构必须存在）
    missing_e = [e for e in REQUIRED_ELEMENTS if not present(elements.get(e))]
    for e in missing_e:
        errors.append(mk("ELEMENT_MISSING", "六要素缺失: {}".format(e), "elements." + e,
                         "按 element_schema.yaml 补写该类要素；材料不足时该类要素也要存在，内部字段写 null 并进 uncertainty", "partial"))
    metrics["elements_present"] = 6 - len(missing_e)
    metrics["elements_total"] = 6
    checks.append({"id": "C1", "name": "六要素齐全", "ok": not missing_e,
                   "detail": "缺失={}".format(",".join(missing_e) if missing_e else "无")})

    # C1b 步骤可执行：每步含 input/operation/output/decision
    steps = elements.get("steps")
    steps = steps if isinstance(steps, list) else []
    step_bad = False
    for i, st in enumerate(steps):
        pfx = "elements.steps[{}]".format(i)
        if not isinstance(st, dict):
            errors.append(mk("STEP_SHAPE", "步骤项不是对象: {}".format(pfx), pfx,
                             "按 {step,input,operation,output,decision} 结构重写", "partial"))
            step_bad = True
            continue
        miss = [f for f in REQUIRED_STEP_FIELDS if not present(st.get(f))]
        if miss:
            step_bad = True
            append_missing_or_unreported(errors, warnings, miss, uncertainty, pfx,
                                         "STEP_INCOMPLETE", "补写该字段；材料未报告写 null 并进 uncertainty")
    metrics["steps_complete"] = not step_bad
    checks.append({"id": "C1b", "name": "步骤可执行", "ok": not step_bad,
                   "detail": "{} 个步骤".format(len(steps))})

    # C1c 设置不串台：setup 六字段齐全
    setup = elements.get("setup") if isinstance(elements.get("setup"), dict) else {}
    miss_s = [f for f in REQUIRED_SETUP_FIELDS if not present(setup.get(f))]
    setup_bad = bool(miss_s)
    append_missing_or_unreported(errors, warnings, miss_s, uncertainty, "elements.setup",
                                 "SETUP_INCOMPLETE", "训练/验证/测试分开写，硬件软件重复次数齐全；材料未报告写 null 并进 uncertainty")
    metrics["setup_fields_present"] = 6 - len(miss_s)
    checks.append({"id": "C1c", "name": "实验设置齐全", "ok": not setup_bad,
                   "detail": "字段={}/6".format(6 - len(miss_s))})

    # C2 参数溯源（每个参数须含 name/value/unit/target/source；source 受控且有定位）
    params = elements.get("parameters")
    params = params if isinstance(params, list) else []
    param_bad = False
    if not params:
        errors.append(mk("PARAM_TABLE_EMPTY", "参数表为空，无法逐项溯源", "elements.parameters",
                         "按参数表模板逐项补写，禁止只写正文", "partial"))
        param_bad = True
    param_nums = set()
    sourced = 0
    for i, p in enumerate(params):
        if not isinstance(p, dict):
            errors.append(mk("PARAM_SHAPE", "参数项不是对象", "elements.parameters[{}]".format(i),
                             "按 {name,value,unit,target,source} 结构重写", "partial"))
            param_bad = True
            continue
        pfx = "elements.parameters[{}]".format(i)
        name = p.get("name") or "#{}".format(i)
        for f in REQUIRED_PARAM_FIELDS:
            if f == "source":
                continue
            if not present(p.get(f)):
                errors.append(mk("PARAM_FIELD_MISSING", "参数 {} 缺字段 {}".format(name, f),
                                 pfx + "." + f, "向作者确认该字段，禁止为段落顺畅补数值", "partial"))
                param_bad = True
        src = p.get("source")
        ok_src = False
        stype = None
        if isinstance(src, dict):
            stype = src.get("type")
            loc = src.get("locator")
            if stype in SOURCE_TYPES and isinstance(loc, dict):
                f = loc.get("file")
                field = loc.get("field")
                line = loc.get("line")
                if present(f) and (present(field) or present(line)):
                    ok_src = True
        if ok_src:
            # 仅当来源是 config/log 且 case 内有同名键时，做“声明来源取值一致”校验。
            # material 来源的可回溯性由 C3（参数值 ⊆ 材料数值）统一把关。
            if stype in ("config", "log") and isinstance(case, dict):
                supplied = case.get(stype)
                key = (src.get("locator") or {}).get("field")
                if isinstance(supplied, dict) and key in supplied:
                    if norm_num(p.get("value")) != norm_num(supplied[key]):
                        errors.append(mk("PARAM_SOURCE_VALUE_MISMATCH",
                                         "参数 {} 与 {}.{} 的输入取值不一致".format(name, stype, key),
                                         pfx + ".value", "回查指定来源字段并同步正文", "partial"))
                        param_bad = True
            sourced += 1
        else:
            errors.append(mk("PARAM_UNSOURCED",
                             "参数无来源: {} （source 须为 config/log/material/author_confirm 且含文件+字段或行）".format(name),
                             pfx + ".source", "向作者确认来源并补定位；否则标 unsourced 进 uncertainty", "partial"))
            param_bad = True
        val = p.get("value")
        if present(val):
            param_nums.add(norm_num(val))
        else:
            errors.append(mk("PARAM_VALUE_MISSING", "参数 {} 缺 value".format(name), pfx + ".value",
                             "向作者确认取值，禁止补造；确实不可得则不在参数表列出", "partial"))
            param_bad = True
    metrics["param_total"] = len(params)
    metrics["param_sourced"] = sourced
    checks.append({"id": "C2", "name": "参数溯源", "ok": not param_bad,
                   "detail": "{}/{} 参数有来源".format(sourced, len(params))})

    # C3 数值可回溯：参数值 ⊆ 材料；正文数值 ⊆ 材料。不再要求正文==参数表集合。
    manuscript = result.get("manuscript") if isinstance(result.get("manuscript"), dict) else {}
    narrative = manuscript.get("narrative") or ""
    if not narrative.strip():
        errors.append(mk("NARRATIVE_EMPTY", "正文叙述为空，无法做数值可回溯判定", "manuscript.narrative",
                         "补写正文叙述，且数值须可在原始材料回溯", "partial"))
    narr_nums = extract_numbers(narrative)
    mat_nums = extract_numbers(materials_text)
    narr_not_in_mat = sorted(narr_nums - mat_nums)
    if narr_not_in_mat:
        errors.append(mk("NARRATIVE_UNSOURCED_NUMBER",
                         "正文出现原始材料中找不到的数值（疑似补数值）: {}".format(narr_not_in_mat),
                         "manuscript.narrative <-> materials",
                         "删除无出处数值，或标注来源；不得为段落顺畅补数值", "partial"))
    param_not_in_mat = sorted(param_nums - mat_nums)
    if param_not_in_mat:
        errors.append(mk("VALUE_NOT_IN_MATERIAL",
                         "参数数值未在原始材料中找到（疑似补数值）: {}".format(param_not_in_mat),
                         "elements.parameters <-> materials",
                         "删除无出处数值或补原始材料定位", "partial"))
    metrics["narrative_trace"] = not narr_not_in_mat
    metrics["param_material_trace"] = not param_not_in_mat
    checks.append({"id": "C3", "name": "数值可回溯（不新增材料外事实）", "ok": not (narr_not_in_mat or param_not_in_mat),
                   "detail": "正文数值={} 未在材料中找到={} 参数表未回溯={}".format(
                       sorted(narr_nums), narr_not_in_mat, param_not_in_mat)})

    # C4 数据集与划分：名称/版本/规模/比例/随机方式/子集用途齐全，版本含混报错
    ds = elements.get("dataset") if isinstance(elements.get("dataset"), dict) else {}
    missing_d = [f for f in REQUIRED_DATASET if not present(ds.get(f))]
    append_missing_or_unreported(errors, warnings, missing_d, uncertainty, "elements.dataset",
                                 "DATASET_INCOMPLETE", "向数据负责人确认并补齐，禁止猜测；未报告写 null 并进 uncertainty")
    version = ds.get("version")
    version_ok = present(version) and not is_vague_version(version)
    if present(version) and not version_ok:
        errors.append(mk("DATASET_VERSION_AMBIGUOUS", "数据集版本含混: {}".format(version),
                         "elements.dataset.version",
                         "向数据集负责人确认确切版本/快照日期，不可写最新/近期/待定", "cannot_determine"))
    subsets = ds.get("subsets")
    if isinstance(subsets, dict):
        for k, v in subsets.items():
            if not present(v):
                append_missing_or_unreported(errors, warnings, [k], uncertainty, "elements.dataset.subsets",
                                             "SUBSET_PURPOSE_MISSING", "补写该子集用途；材料未报告写 null 并进 uncertainty")
    metrics["dataset_fields_present"] = 6 - len(missing_d)
    metrics["dataset_version_ok"] = version_ok
    checks.append({"id": "C4", "name": "数据集与划分", "ok": not missing_d and version_ok,
                   "detail": "版本={} 字段={}/6".format(version, 6 - len(missing_d))})

    # C5 对照实验：基线对象及版本、同预算、指标、统计方式齐全，不得只是断言
    bl = elements.get("baseline") if isinstance(elements.get("baseline"), dict) else {}
    missing_b = [f for f in REQUIRED_BASELINE if not present(bl.get(f))]
    append_missing_or_unreported(errors, warnings, missing_b, uncertainty, "elements.baseline",
                                 "BASELINE_INCOMPLETE", "补齐基线版本/同预算条件/指标/统计方式；未报告写 null 并进 uncertainty")
    c5_err = bool([f for f in missing_b if not uncertainty_covers(uncertainty, f)])
    obs = bl.get("observed")
    obs_reported = present(obs)
    obs_nums = set()
    if obs_reported:
        obs_nums = extract_numbers(obs if isinstance(obs, str) else "")
        if len(obs_nums) < 2:
            errors.append(mk("BASELINE_ASSERTION_ONLY",
                             "「与基线比较」只是断言，缺少可比数值（至少两个数值: 基线值/方法值/统计量）",
                             "elements.baseline.observed", "补基线值、方法值、差值与统计量", "partial"))
            c5_err = True
    baseline_comparable = (not c5_err) and not missing_b and obs_reported and len(obs_nums) >= 2
    metrics["baseline_fields_present"] = 6 - len(missing_b)
    metrics["baseline_comparable"] = baseline_comparable
    checks.append({"id": "C5", "name": "对照可比", "ok": baseline_comparable,
                   "detail": "字段={}/6 观测数值={}".format(6 - len(missing_b), sorted(obs_nums))})

    # C6 复现清单：代码版本/环境/随机种子/命令/数据获取方式齐全
    rp = elements.get("reproducibility") if isinstance(elements.get("reproducibility"), dict) else {}
    missing_r = [f for f in REQUIRED_REPRO if not present(rp.get(f))]
    append_missing_or_unreported(errors, warnings, missing_r, uncertainty, "elements.reproducibility",
                                 "REPRO_INCOMPLETE", "补代码版本/环境/种子/命令/数据获取方式；未报告写 null 并进 uncertainty")
    c6_err = bool([f for f in missing_r if not uncertainty_covers(uncertainty, f)])
    seed = rp.get("random_seed")
    if present(seed) and not re.search(r"\d", str(seed)):
        errors.append(mk("REPRO_SEED_INVALID", "随机种子不是具体数值: {}".format(seed),
                         "elements.reproducibility.random_seed", "改为具体整数种子或说明为何不可固定", "partial"))
        c6_err = True
    metrics["repro_fields_present"] = 5 - len(missing_r)
    checks.append({"id": "C6", "name": "复现清单完整", "ok": not c6_err and not missing_r,
                   "detail": "字段={}/5".format(5 - len(missing_r))})

    # C7 限制条件：须指向具体失效场景，套话报 warning
    ltds = result.get("limitations")
    ltds = ltds if isinstance(ltds, list) else []
    if not ltds:
        warnings.append(mk("LIMITATION_MISSING", "缺少限制条件，未落到具体失效场景",
                           "limitations", "补写至少一条具体失效场景与适用范围"))
    specific = 0
    for i, l in enumerate(ltds):
        if isinstance(l, dict):
            sc = l.get("scenario") or l.get("text") or ""
        else:
            sc = str(l)
        sc = str(sc)
        if not sc.strip() or VAGUE_LIMIT_RE.search(sc):
            warnings.append(mk("LIMITATION_VAGUE", "套话式限制: {}".format(sc[:40]),
                               "limitations[{}]".format(i), "改为具体失效场景/适用范围/失效条件"))
        else:
            specific += 1
    metrics["limitations_total"] = len(ltds)
    metrics["limitations_specific"] = specific
    checks.append({"id": "C7", "name": "限制具体化", "ok": bool(ltds) and specific == len(ltds),
                   "detail": "具体={}/{}".format(specific, len(ltds))})

    # X1 配置冲突（config 与 log 同键取值不一致）
    conflict_keys = sorted(set(config) & set(log))
    conflict_keys = [k for k in conflict_keys if config[k] != log[k]]
    if conflict_keys:
        for k in conflict_keys:
            warnings.append(mk("CONFIG_CONFLICT",
                               "配置冲突: {} config={} log={}".format(k, config[k], log[k]),
                               "config/log." + str(k), "以配置文件为准并请作者确认，不得自行择一", "partial"))
    metrics["config_conflict"] = bool(conflict_keys)
    checks.append({"id": "X1", "name": "配置一致", "ok": not conflict_keys,
                   "detail": "冲突键={}".format(conflict_keys if conflict_keys else "无")})

    all_codes = {d["code"] for d in errors + warnings}
    explicit = {d["status"] for d in errors + warnings if d.get("status")}
    has_unreported = "FIELD_UNREPORTED" in all_codes
    if "MATERIAL_MISSING" in all_codes or "DATASET_VERSION_AMBIGUOUS" in all_codes or "cannot_determine" in explicit:
        suggested = "cannot_determine"
    elif errors or "CONFIG_CONFLICT" in all_codes or "partial" in explicit or has_unreported:
        suggested = "partial"
    else:
        suggested = "success"

    verdict = "FAIL" if errors else ("PASS_WITH_WARNINGS" if warnings else "PASS")
    return {
        "verdict": verdict,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
        "metrics": metrics,
        "suggested_status": suggested,
        "case_id": result.get("case_id"),
    }


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CASE = os.path.normpath(os.path.join(HERE, "..", "examples", "sample_case.json"))
DEFAULT_RESULT = os.path.normpath(os.path.join(HERE, "..", "examples", "sample_result.json"))


def selftest():
    """用合成样例构造 6 类篡改 + 1 项缺口降级回归，验证内核全部抓到且不误伤。"""
    case = load_json(DEFAULT_CASE)
    base = load_json(DEFAULT_RESULT)
    r = run_checks(base, case)
    print("selftest baseline: {} errors={} warnings={}".format(
        r["verdict"], r["error_count"], r["warning_count"]))
    if r["verdict"] != "PASS":
        print("  baseline 未达 PASS(0/0)，终止篡改测试")
        return 1

    tests = [
        ("①六要素缺一类", lambda d: d["elements"].pop("reproducibility", None), "ELEMENT_MISSING"),
        ("②参数无来源", lambda d: d["elements"]["parameters"][1].__setitem__("source", None), "PARAM_UNSOURCED"),
        ("③正文补材料外数值",
         lambda d: d["manuscript"].__setitem__(
             "narrative", d["manuscript"]["narrative"].replace("0.01", "0.02")), "NARRATIVE_UNSOURCED_NUMBER"),
        ("④参数表补材料外数值",
         lambda d: d["elements"]["parameters"].append({
             "name": "momentum", "value": 0.9, "unit": "dimensionless", "target": "optimizer",
             "source": {"type": "config", "locator": {"file": "config.yaml", "field": "momentum"}}
         }), "VALUE_NOT_IN_MATERIAL"),
        ("⑤复现清单缺随机种子",
         lambda d: d["elements"]["reproducibility"].pop("random_seed", None), "REPRO_INCOMPLETE"),
        ("⑥数据集版本含混",
         lambda d: d["elements"]["dataset"].__setitem__("version", "最新版本"), "DATASET_VERSION_AMBIGUOUS"),
    ]
    caught = 0
    for label, mutate, expected in tests:
        d = copy.deepcopy(base)
        mutate(d)
        rr = run_checks(d, case)
        codes = {e["code"] for e in rr["errors"]} | {w["code"] for w in rr["warnings"]}
        ok = expected in codes
        caught += 1 if ok else 0
        print("  {} -> {} | 期望={} 抓到={} | errors={}".format(
            label, rr["verdict"], expected, ok, [e["code"] for e in rr["errors"]][:4]))

    # 回归：字段缺失但已在 uncertainty 标注时，应降级为 FIELD_UNREPORTED 警告而非报错
    reg = copy.deepcopy(base)
    reg["elements"]["reproducibility"]["data_access"] = None
    reg["uncertainty"].append({
        "item": "数据获取方式未报告", "reason": "材料未说明", "value": None,
        "human_handoff": "向作者确认数据获取方式"})
    rr = run_checks(reg, case)
    reg_codes = {w["code"] for w in rr["warnings"]} | {e["code"] for e in rr["errors"]}
    reg_err_codes = {e["code"] for e in rr["errors"]}
    reg_ok = ("FIELD_UNREPORTED" in reg_codes) and ("REPRO_INCOMPLETE" not in reg_err_codes)
    print("  ⑦缺口已标注降级 -> {} | FIELD_UNREPORTED={} 无误伤={} | status={}".format(
        rr["verdict"], "FIELD_UNREPORTED" in reg_codes, reg_ok, rr["suggested_status"]))

    print("selftest: {}/6 篡改被抓，缺口降级回归 {}".format(caught, "通过" if reg_ok else "失败"))
    return 0 if (caught == 6 and reg_ok) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", help="待校验的 result.json")
    ap.add_argument("--case", help="原始 case.json")
    ap.add_argument("--out", help="verification.json 输出路径")
    ap.add_argument("--selftest", action="store_true", help="跑 6 类合成篡改 + 缺口降级测试")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not (args.result and args.case and args.out):
        ap.error("需要 --result/--case/--out，或使用 --selftest")

    result = load_json(args.result)
    case = load_json(args.case)
    r = run_checks(result, case)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=2)
    print("check_repro: {} | errors={} warnings={} checks={}".format(
        r["verdict"], r["error_count"], r["warning_count"], len(r["checks"])))
    for e in r["errors"][:8]:
        print("  E:", e["message"])
    for w in r["warnings"][:8]:
        print("  W:", w["message"])
    return 0 if r["verdict"] != "FAIL" else 1


if __name__ == "__main__":
    main()