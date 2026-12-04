"""Validate prespecified robustness choices and derive per-tool search settings."""
from copy import deepcopy
from datetime import date
import math
from pathlib import Path

import bootstrap_execution as execution
import evaluation_panels as panels
import input_policy_panel as ipp

MANIFEST = Path("manifests/robustness_plan.json")
LEVELS = {"effort": "effort_multiples", "budget": "cpu_hour_budgets"}
EFFORT = {"phyclone": ("burnin", "num_iters"), "pairtree": ("trees_per_chain",),
          "orchard": ("beam_width",), "conipher": ("n_clusters_to_move",)}


def require(root):
    from recommended_workflow import WORKFLOWS

    root = Path(root)
    path = root / MANIFEST
    if not path.is_file():
        raise ValueError("locked robustness plan is missing")
    plan = ipp.read_json(path)
    fields = {"schema_version", "decision_date", "cases", "purity_levels", "cn_probabilities",
              "workflows", "plan_sha256", *LEVELS.values()}
    if not isinstance(plan, dict) or plan.keys() != fields or type(plan["schema_version"]) is not int or plan["schema_version"] != 1:
        raise ValueError("invalid robustness plan schema")
    if plan["plan_sha256"] != execution.digest({k: plan[k] for k in plan if k != "plan_sha256"}):
        raise ValueError("robustness plan hash mismatch")
    decision_date = plan["decision_date"]
    if not isinstance(decision_date, str) or date.fromisoformat(decision_date).isoformat() != decision_date:
        raise ValueError("robustness plan needs an ISO decision date")
    for field, unit in (("effort_multiples", (int,)), ("cpu_hour_budgets", (int, float)),
                        ("purity_levels", (int, float)), ("cn_probabilities", (int, float))):
        values = plan[field]
        if (not isinstance(values, list) or not values or
                any(type(x) not in unit or not math.isfinite(x) or x <= 0 for x in values)
                or values != sorted(set(values))):
            raise ValueError(f"robustness plan requires ascending positive levels for {field}")
    if (plan["effort_multiples"][0] != 1 or max(plan["cn_probabilities"]) > 1
            or max(plan["purity_levels"]) >= 1):
        raise ValueError("invalid baseline effort or perturbation level")
    if not isinstance(plan["workflows"], dict) or plan["workflows"].keys() != WORKFLOWS.keys() or any(
            not isinstance(row, dict) or row.keys() != {"clusterer", "source"} or row["clusterer"] != WORKFLOWS[tool]
            or not isinstance(row["source"], str) or not row["source"].strip()
            for tool, row in plan["workflows"].items()):
        raise ValueError("robustness plan needs each method's workflow and source")
    cases = plan["cases"]
    lock = panels.load_lock(root, "uncertainty")
    if (not isinstance(cases, list) or not cases or any(not isinstance(case, str) for case in cases)
            or len(set(cases)) != len(cases) or set(cases) - panels.listed(lock, "uncertainty")):
        raise ValueError("robustness cases must be distinct members of the locked uncertainty panel")
    return plan


def requests(plan, tool, kind):
    levels = plan[LEVELS[kind]] if tool != "fastbe" else [1 if kind == "effort" else None]
    return [{"kind": kind, "level": level, "plan_sha256": plan["plan_sha256"]} for level in levels]


def configure(tool, settings, request, plan, case, budget):
    kind, level = request["kind"], request["level"]
    if (kind not in LEVELS or case not in plan["cases"]
            or not any(request == item and type(level) is type(item["level"])
                       for item in requests(plan, tool, kind))):
        raise ValueError("robustness variant is outside the locked plan")
    settings = deepcopy(settings)
    tool_config = settings["tools"][tool]
    native = tool_config["settings"]
    if kind == "effort" and tool in EFFORT:
        for key in EFFORT[tool]:
            native[key]["value"] *= level
    if kind == "budget" and level is not None:
        cpu_field = {"phyclone": "num_chains", "pairtree": "tree_chains"}.get(tool)
        cpus = native[cpu_field]["value"] if cpu_field else budget.get("cpus", 1)
        cap = math.floor(3600 * level / cpus)
        if cap < 1:
            raise ValueError("CPU-hour budget does not fund one second of inference")
        tool_config["inference_seconds"]["value"] = min(cap, tool_config["inference_seconds"]["value"])
    settings["settings_sha256"] = execution.digest({
        "base": settings["settings_sha256"], "tool": tool, "variant": request, "configuration": tool_config,
    })
    return settings
