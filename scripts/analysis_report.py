"""Lock the planned comparisons and report disaggregated mutation-pair scores."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path

import canonical as c
import d1_grid
import evaluate
import input_policy_panel as ipp
from bootstrap_execution import digest

MANIFEST = Path("manifests/analysis_plan.json")
WEIGHTS = {family: 0.5 for family in d1_grid.FAMILIES}
METRICS = {"f1": ("all", "ancestral", "f1"), "brier": ("all", "brier", "value")}
HYPOTHESIS_FIELDS = ("left", "right", "family", "mode", "support_source", "metric")


def check(plan):
    fields = {"schema_version", "decision_date", "tau", "family_weights", "alpha", "hypotheses", "plan_sha256"}
    if not isinstance(plan, dict) or plan.keys() != fields or plan["schema_version"] != 1:
        raise ValueError("invalid analysis plan schema")
    if plan["plan_sha256"] != digest({key: value for key, value in plan.items() if key != "plan_sha256"}):
        raise ValueError("analysis plan hash mismatch")
    if (type(plan["tau"]) not in (int, float) or not 0 < plan["tau"] <= 1
            or plan["family_weights"] != WEIGHTS or plan["alpha"] != 0.05
            or date.fromisoformat(plan["decision_date"]).isoformat() != plan["decision_date"]):
        raise ValueError("analysis plan requires τ, equal family weights, α = 0.05 and a decision date")
    if not isinstance(plan["hypotheses"], list):
        raise ValueError("analysis plan hypothesis list must be explicit")
    seen = set()
    for hypothesis in plan["hypotheses"]:
        if not isinstance(hypothesis, dict) or hypothesis.keys() != set(HYPOTHESIS_FIELDS):
            raise ValueError("invalid hypothesis fields")
        left, right, family, mode, support, metric = (hypothesis[field] for field in HYPOTHESIS_FIELDS)
        key = (frozenset((left, right)), family, mode, support, metric)
        if (key in seen or left == right or left not in ipp.TOOLS or right not in ipp.TOOLS
                or family not in WEIGHTS or mode not in c.MODES or metric not in METRICS
                or support not in ("representative", "native", "resampling")
                or (metric == "brier" and support == "representative")):
            raise ValueError("invalid or repeated prespecified comparison")
        seen.add(key)
    return plan


def require(root):
    root = Path(root)
    path = root / MANIFEST
    if not path.is_file():
        raise ValueError("locked analysis plan is missing")
    return check(ipp.read_json(path))


def score_context(score, method, root):
    if method not in (*ipp.TOOLS, "method_agreement"):
        raise ValueError("unknown score method")
    case_id = score["case_id"]
    if Path(case_id).name != case_id or not case_id.startswith(("D1-", "D2-")):
        raise ValueError("unknown canonical case")
    metadata = ipp.read_json(root / c.policy_root("canonical", score["input_policy"]) / case_id / "metadata.json")
    if metadata["case_id"] != case_id or metadata["dataset"] != score["dataset"]:
        raise ValueError("score and canonical case identity differ")
    unit = metadata["unit"]
    family = metadata.get("family", {"Pairtree": "pearsim", "CONIPHER_No-Noise": "conipher",
                                     "CONIPHER_Noise": "conipher", "Copy_Number_Error": "conipher",
                                     "FS-CRP_Loss": "fs-crp"}.get(unit))
    report_stratum = unit if metadata.get("family_type") == "model-violation" else metadata.get("cell", metadata.get("stratum"))
    return {**score, "method": method, "family": family,
            "family_type": "primary-clean" if metadata.get("source") == "d1-grid" else metadata.get("family_type"),
            "stratum": report_stratum}


def report(cases, *, family_weights, seed, resamples, plan=None):
    groups = defaultdict(list)
    cohorts = defaultdict(dict)
    for case in cases:
        settings = tuple(case[key] for key in ("dataset", "input_policy", "reference_kind",
                                                "preprocessing_mode", "support_source"))
        groups[(*settings, case["method"])].append(case)
        if case["dataset"] == "D1" and case["family_type"] == "primary-clean" and case["method"] in ipp.TOOLS:
            cohorts[(*settings, case["family"])].setdefault(case["method"], []).append(case)
    if not groups:
        raise ValueError("analysis report requires at least one score")
    result = {"by_dataset": [], "by_family": [], "by_stratum": [], "primary": [], "paired": []}
    for key, group in sorted(groups.items()):
        dataset, policy, reference, mode, source, method = key
        context = {"dataset": dataset, "input_policy": policy, "reference_kind": reference,
                   "mode": mode, "support_source": source, "method": method}
        # The dataset-level D1 table describes the primary cases only. Robustness has its own strata.
        primary = [case for case in group if dataset != "D1" or case["family_type"] == "primary-clean"]
        if primary:
            result["by_dataset"].append({**context, "scores": evaluate.aggregate(primary, seed=seed, resamples=resamples)})
        families, strata = defaultdict(list), defaultdict(list)
        for case in group:
            if dataset == "D1" and case["family_type"] == "primary-clean":
                families[case["family"]].append(case)
            strata[case["stratum"] or "unstratified"].append(case)
        for family, cohort in sorted(families.items()):
            result["by_family"].append({**context, "family": family,
                                        "scores": evaluate.aggregate(cohort, seed=seed, resamples=resamples)})
        for stratum, cohort in sorted(strata.items()):
            result["by_stratum"].append({**context, "stratum": stratum,
                                         "generator_origin": "PhyClone-originated" if stratum == "FS-CRP_Loss" else None,
                                         "scores": evaluate.aggregate(cohort, seed=seed, resamples=resamples)})
        if dataset == "D1" and {case["family"] for case in primary} == family_weights.keys():
            result["primary"].append({**context, "scores": evaluate.aggregate_stratified(
                primary, family_weights=family_weights, seed=seed, resamples=resamples)})
    contrasts = {}
    for key, methods in sorted(cohorts.items()):
        _, policy, reference, mode, source, family = key
        names = [tool for tool in ipp.TOOLS if tool in methods]
        for left, right in combinations(names, 2):
            first = {case["case_id"]: case for case in methods[left]}
            second = {case["case_id"]: case for case in methods[right]}
            common = sorted(first.keys() & second.keys())
            if not common:
                continue
            rows = [first[case] for case in common], [second[case] for case in common]
            item = {"left": left, "right": right, "family": family, "mode": mode, "support_source": source,
                    "input_policy": policy, "reference_kind": reference, "effects": evaluate.paired_differences(
                        *rows, seed=seed, resamples=resamples)}
            result["paired"].append(item)
            if policy == "v2" and reference == "truth":
                contrasts[frozenset((left, right)), family, mode, source] = (item, rows)
    if plan is not None:
        correction = []
        for hypothesis in plan["hypotheses"]:
            left, right, family, mode, source, metric = (hypothesis[field] for field in HYPOTHESIS_FIELDS)
            p_value = None
            contrast = contrasts.get((frozenset((left, right)), family, mode, source))
            if contrast is not None:
                item, rows = contrast
                path = METRICS[metric]
                differences = []
                for a, b in zip(*rows, strict=True):
                    x, y = evaluate._rates(a)[path], evaluate._rates(b)[path]
                    differences.append(x - y if x is not None and y is not None else None)
                p_value = evaluate.bootstrap_p_value(differences, seed=seed, resamples=resamples)
            correction.append({**hypothesis, "p_value": p_value})
        adjusted = evaluate.holm(row["p_value"] if row["p_value"] is not None else 1.0 for row in correction)
        for row, value in zip(correction, adjusted, strict=True):
            row["holm_p_value"] = value if row["p_value"] is not None else None
            row["significant"] = value <= plan["alpha"] if row["p_value"] is not None else None
        result["hypotheses"] = correction
        result["analysis_plan_sha256"] = plan["plan_sha256"]
    return result


def report_file(inputs, output, *, phase, root):
    import json
    from bootstrap_execution import write_text
    from run_in_env import require_local_inputs

    root = Path(root).resolve()
    plan = require(root) if phase == "main" else None
    output = Path(output).resolve()
    require_local_inputs(root / "runs", [output])
    with Path(inputs).open() as stream:
        records = [json.loads(line) for line in stream]
    cases = [score_context(record["score"], record["method"], root) for record in records]
    if phase == "main" and any(case["input_policy"] != "v2" for case in cases):
        raise ValueError("main reports require v2 scores")
    controls = ipp.read_json(root / ipp.MANIFEST)["evaluation_bootstrap"]
    summary = report(cases, family_weights=plan["family_weights"] if plan else WEIGHTS, plan=plan, **controls)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_text(output, json.dumps(summary, indent=2, allow_nan=False) + "\n")
    return output
