#!/usr/bin/env python3
"""Summarize recorded executions and the native records eligible for sizing."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
from bootstrap_execution import write_text
from run_in_env import require_local_inputs

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("-inference", "-extraction", "-summaries")


def read(path):
    return json.loads(path.read_text())


def case_result(path):
    run = path.parent
    candidates = [run / "result.json"]
    candidates += [run.with_name(run.name.removesuffix(stage)) / "result.json"
                   for stage in STAGES if run.name.endswith(stage)]
    return next((read(candidate) for candidate in candidates if candidate.is_file()), {})


def classification(record, result, stage):
    if record.get("inputs", {}).get("unchanged") is False:
        return "invalid_output"
    status = record["exit_status"]
    if record.get("exit_reason") == "timeout" or status == 124:
        return "timeout"
    if status in (137, -9):
        return "memory_limit"
    extraction = stage in ("extraction", "summaries")
    outcome = result.get("stage_outcomes", {}).get(stage)
    if isinstance(outcome, dict) and outcome.get("failure_class"):
        return outcome["failure_class"]
    if extraction and result.get("failure_class") in ("invalid_output", "incomplete_uncertainty_extraction",
                                                      "no_valid_reconstruction"):
        return result["failure_class"]
    if status:
        return (result.get("failure_class") or ("invalid_output" if extraction else "numerical_failure"))
    return "validated"


def context(root, path, result, record):
    settings = record.get("settings", {})
    case_id = result.get("case_id", settings.get("case_id"))
    metadata = {}
    if case_id and Path(case_id).name == case_id:
        policy = result.get("input_policy", settings.get("input_policy", "v1"))
        candidates = (path.parent.parent.parent, root)
        for base in candidates:
            candidate = base / c.policy_root("canonical", policy) / case_id / "metadata.json"
            if candidate.is_file() and candidate.resolve().is_relative_to(root):
                metadata = read(candidate)
                break
    dataset = metadata.get("dataset") or (case_id[:2] if case_id and case_id[:2] in ("D1", "D2", "D3") else "unspecified")
    stratum = metadata.get("stratum") or metadata.get("cell") or ("restricted" if dataset == "D3" else "unspecified")
    tool = record.get("tool") or result.get("tool") or record["image"].split("/")[-1].split(":")[0]
    return tool, dataset, stratum, settings.get("phase") or result.get("phase") or "unspecified"


def sizes(records):
    totals = {"observed": 0, "wall_seconds": 0.0, "cpu_hours": 0.0, "peak_rss_kib": None,
              "runtime_observed": 0, "cpu_observed": 0, "rss_observed": 0}
    for record in records:
        totals["observed"] += 1
        wall = record.get("elapsed_seconds")
        cpu = (record.get("user_seconds"), record.get("system_seconds"))
        rss = record.get("peak_rss_kib")
        if wall is not None and math.isfinite(wall) and wall >= 0:
            totals["wall_seconds"] += wall
            totals["runtime_observed"] += 1
        if all(seconds is not None and math.isfinite(seconds) and seconds >= 0 for seconds in cpu):
            totals["cpu_hours"] += sum(cpu) / 3600
            totals["cpu_observed"] += 1
        if rss is not None and math.isfinite(rss) and rss >= 0:
            totals["peak_rss_kib"] = max(totals["peak_rss_kib"] or 0, rss)
            totals["rss_observed"] += 1
    return totals


def summarize(root=ROOT):
    root = Path(root).resolve()
    groups = defaultdict(lambda: {"counts": Counter(), "records": [], "emulated": 0})
    for path in sorted((root / "runs").rglob("execution.json")):
        if path.is_symlink() or not path.resolve().is_relative_to(root / "runs"):
            raise ValueError("execution record escaped the run directory")
        record = read(path)
        result = case_result(path)
        stage = next((suffix[1:] for suffix in STAGES if path.parent.name.endswith(suffix)), "execution")
        group = groups[context(root, path, result, record)]
        group["counts"][classification(record, result, stage)] += 1
        group["emulated"] += record["emulated"] is True
        group["records"].append(record)
    rows = []
    for (tool, dataset, stratum, phase), group in sorted(groups.items()):
        rows.append({"tool": tool, "dataset": dataset, "stratum": stratum, "phase": phase,
                     "failure_classes": dict(sorted(group["counts"].items())), "emulated": group["emulated"],
                     "execution_resources": sizes(group["records"]),
                     "native_sizing": sizes(record for record in group["records"]
                                           if record["emulated"] is False and record.get("container_arch") == "amd64"
                                           and record.get("host", {}).get("os") == "Linux"
                                           and record.get("host", {}).get("arch") == "amd64")})
    return {"execution_records": sum(sum(row["failure_classes"].values()) for row in rows), "groups": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        output = args.root.resolve() / "runs/execution-summary/summary.json"
        require_local_inputs(args.root.resolve(), [output])
        summary = summarize(args.root)
        output.parent.mkdir(parents=True, exist_ok=True)
        write_text(output, json.dumps(summary, indent=2, allow_nan=False) + "\n")
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{summary['execution_records']} execution records")


if __name__ == "__main__":
    main()
