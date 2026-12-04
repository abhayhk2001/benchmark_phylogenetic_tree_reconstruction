#!/usr/bin/env python3
"""Plan, run and account for original-input jobs under both main benchmark locks."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import fcntl
import importlib
import json
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootstrap_execution as storage
import canonical as c
import count_bootstrap as cb
import evaluation_panels as panels
import input_policy_panel as ipp
import main_settings
import replicate_runners as rr
import robustness_plan
from run_in_env import require_local_inputs

ROOT = ipp.ROOT
PLANS = Path("runs/main")


def canonical_hashes(root, case_id, mode):
    case_dir = root / c.policy_root("canonical", "v2") / case_id
    require_local_inputs(root, [case_dir])
    hashes = cb.case_hashes(case_dir)
    if mode == "synthetic-oracle":
        hashes["evaluation/evaluation.json"] = c.sha256(case_dir / "evaluation/evaluation.json")
    return hashes


def build_plan(root, panel, cases=(), *, mode=None, tools=ipp.TOOLS, experiment=None):
    root = Path(root).resolve()
    locked = panels.load_lock(root, panel)
    listed = panels.listed(locked, panel)
    robustness = None
    if experiment is not None:
        if experiment not in robustness_plan.LEVELS or panel != "uncertainty" or mode is None:
            raise ValueError("robustness plans require --panel uncertainty and one explicit --mode")
        robustness = robustness_plan.require(root)
        listed = set(robustness["cases"])
        if set(cases) - listed:
            raise ValueError("requested case is outside the locked robustness subset")
    cases = sorted(set(cases) if cases else listed)
    if not cases:
        raise ValueError(f"requested case is not in the locked {panel} panel")
    for case_id in set(cases) - listed:
        panels.require(case_id, panel=panel, root=root)
    settings = main_settings.require(root)
    configurations = {}
    for tool in tools:
        if robustness is None:
            configurations[tool] = [(settings["settings_sha256"], {})]
            continue
        source = ipp.frozen_panel(tool, root)
        budget = source["budget"][tool] if tool in ipp.TOOL_PANELS else source["budget"]
        configurations[tool] = [
            (robustness_plan.configure(tool, settings, request, robustness, cases[0], budget)["settings_sha256"],
             {"robustness_variant": request})
            for request in robustness_plan.requests(robustness, tool, experiment)]
    jobs = []
    for case_id in cases:
        if not storage.valid_case_id(case_id):
            raise ValueError("invalid case identifier in the locked panel")
        case_dir = root / c.policy_root("canonical", "v2") / case_id
        metadata = ipp.read_json(case_dir / "metadata.json")
        c.require_policy("v2", metadata)
        modes = c.case_modes(metadata)
        if metadata["case_id"] != case_id or (mode is not None and mode not in modes):
            raise ValueError(f"case identity or preprocessing mode is not declared: {case_id}")
        for selected_mode in (modes if mode is None else [mode]):
            if selected_mode not in c.MODES:
                raise ValueError(f"unknown mode {selected_mode}")
            hashes = canonical_hashes(root, case_id, selected_mode)
            for tool in tools:
                for digest, variant in configurations[tool]:
                    for bundle in main_settings.bundles(tool, settings):
                        jobs.append({"tool": tool, "case_id": case_id, "mode": selected_mode, "bundle": bundle,
                                     "run_id": main_settings.run_id(tool, case_id, selected_mode, bundle, digest),
                                     "phase": "main", "panel": panel, "panel_sha256": locked["panel_sha256"],
                                     "settings_sha256": digest, "input_hashes": hashes, **variant})
    return jobs


def write_plan(root, jobs):
    directory = Path(root).resolve() / PLANS / storage.digest(jobs)
    require_local_inputs(Path(root).resolve(), [directory])
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "plan.jsonl"
    storage.write_text(path, "".join(json.dumps(job, sort_keys=True) + "\n" for job in jobs))
    return path


def read_plan(root, path):
    path = Path(path).resolve()
    if path.name != "plan.jsonl" or path.parent.parent != Path(root).resolve() / PLANS:
        raise ValueError("plan must be under runs/main")
    with path.open() as stream:
        jobs = [json.loads(line) for line in stream]
    if not jobs or path.parent.name != storage.digest(jobs):
        raise ValueError("main plan hash mismatch")
    return jobs


def validate_plan(root, jobs):
    modes = defaultdict(set)
    first = jobs[0]
    tools = tuple(dict.fromkeys(job["tool"] for job in jobs))
    if set(tools) - set(ipp.TOOLS):
        raise ValueError("unknown tool in main plan")
    for job in jobs:
        modes[job["mode"]].add(job["case_id"])
    experiment = first.get("robustness_variant", {}).get("kind")
    expected = [job for mode, cases in modes.items()
                for job in build_plan(root, first["panel"], cases, mode=mode, tools=tools, experiment=experiment)]
    if sorted(expected, key=lambda job: job["run_id"]) != sorted(jobs, key=lambda job: job["run_id"]):
        raise ValueError("main plan no longer matches locked cases, input hashes or settings")


def run_tool(root, job):
    tool, case_id, mode = (job[key] for key in ("tool", "case_id", "mode"))
    panel = ipp.frozen_panel(tool, root)
    case_dir = root / c.policy_root("canonical", "v2") / case_id
    metadata = ipp.read_json(case_dir / "metadata.json")
    declaration = rr.declaration(root, tool, case_id, mode)
    panel.update(input_policy="v2", v2_cases={(case_id, mode): declaration},
                 settings_sha256=job["settings_sha256"])
    if "robustness_variant" in job:
        panel["robustness_variant"] = job["robustness_variant"]
    runner = importlib.import_module(f"run_{tool}")
    args = (({"panel_id": case_id, "preprocessing_modes": c.case_modes(metadata)}, mode,
             {"seed_bundle": job["bundle"]}) if tool == "phyclone" else
            ({"case_id": case_id, "mode": mode, "bundle": job["bundle"]},))
    return runner.run_case(panel, *args, phase="main", lock_panel=job["panel"])


def reusable(root, job, saved):
    # A case can appear in both the primary and uncertainty plans.
    shared = set(job) - {"panel", "panel_sha256"}
    if any(saved["job"][key] != job[key] for key in shared):
        return False
    if saved["status"] == "failed" and not saved["files"]:
        return saved["job"] == job
    try:
        return (saved["inputs"] == rr.declaration(root, job["tool"], job["case_id"], job["mode"])
                and all(c.sha256(root / name) == checksum for name, checksum in saved["files"].items()))
    except (OSError, ValueError, KeyError):
        return False


def run_group(root, destination, jobs, *, runner=None, prepare=None):
    runner = runner or run_tool
    if prepare is None:
        prepare = lambda case, mode: cb.export_replicate(root, case, mode, root=root)
    prepared = {}
    outcomes = []
    case_lock = root / PLANS / ".case-locks" / jobs[0]["case_id"]
    case_lock.parent.mkdir(exist_ok=True, parents=True)
    receipts = root / PLANS / "receipts"
    receipts.mkdir(exist_ok=True)
    with case_lock.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for job in jobs:
            record_file = destination / f"{job['run_id']}.json"
            receipt = receipts / record_file.name
            prior = record_file if record_file.is_file() else receipt
            if prior.is_file() and reusable(root, job, saved := ipp.read_json(prior)):
                outcome = {**saved, "job": job}
                if prior != record_file:
                    storage.write_text(record_file, json.dumps(outcome, sort_keys=True, allow_nan=False) + "\n")
                outcomes.append(outcome)
                continue
            outcome = {"job": job, "status": "failed", "failure_class": None, "files": {}, "inputs": None}
            try:
                case_id, mode = job["case_id"], job["mode"]
                if canonical_hashes(root, case_id, mode) != job["input_hashes"]:
                    raise ValueError("canonical inputs changed after planning")
                if mode not in prepared:
                    try:
                        prepare(case_id, mode)
                    except Exception as exc:
                        prepared[mode] = exc
                    else:
                        prepared[mode] = None
                if prepared[mode] is not None:
                    raise prepared[mode]
                outcome["inputs"] = rr.declaration(root, job["tool"], case_id, mode)
                retain_partial(root, job)
                result = runner(root, job)
                failure = result.get("failure_class")
                outcome.update(status="failed" if failure else "validated", failure_class=failure, result=result)
                outcome["files"] = {**result["execution_record_sha256"], **result["native_artifact_sha256"]}
                result_file = root / "runs" / job["run_id"] / "result.json"
                outcome["files"][str(result_file.relative_to(root))] = c.sha256(result_file)
            except Exception as exc:
                outcome.update(status="failed", failure_class=getattr(exc, "classification", "preprocessing_failure"),
                               failure_detail=str(exc)[:500])
            text = json.dumps(outcome, sort_keys=True, allow_nan=False) + "\n"
            if outcome["files"]:
                storage.write_text(receipt, text)
            storage.write_text(record_file, text)
            outcomes.append(outcome)
    return outcomes


def retain_partial(root, job):
    runs = root / "runs"
    run_id = job["run_id"]
    paths = [runs / (run_id + stage) for stage in ("", "-inference", "-extraction", "-summaries")]
    partial = [path for path in paths if path.exists()]
    if partial:
        retained = runs / "main" / "retained" / f"{run_id}-{uuid4().hex}"
        retained.mkdir(parents=True)
        for path in partial:
            path.rename(retained / path.name)


def run(root, path, *, workers=1):
    root = Path(root).resolve()
    if workers < 1:
        raise ValueError("worker count must be positive")
    jobs = read_plan(root, path)
    validate_plan(root, jobs)
    destination = Path(path).resolve().parent / "outcomes"
    destination.mkdir(exist_ok=True)
    groups = defaultdict(list)
    for job in jobs:
        groups[job["case_id"]].append(job)
    if workers == 1:
        for group in groups.values():
            run_group(root, destination, group)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(run_group, root, destination, group) for group in groups.values()]
            for future in futures:
                future.result()
    return status(root, path)


def status(root, path):
    jobs = read_plan(Path(root).resolve(), path)
    directory = Path(path).resolve().parent / "outcomes"
    completed = [ipp.read_json(outcome) for job in jobs
                 if (outcome := directory / f"{job['run_id']}.json").is_file()]
    classes = Counter(row["failure_class"] for row in completed if row["status"] == "failed")
    return {"planned": len(jobs), "completed": len(completed), "failed": sum(classes.values()),
            "validated": len(completed) - sum(classes.values()), "failure_classes": dict(sorted(classes.items()))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--panel", required=True, choices=panels.PANEL_NAMES)
    plan.add_argument("--phase", choices=("main",), default="main")
    plan.add_argument("--case", action="append", default=[])
    plan.add_argument("--mode", choices=c.MODES)
    plan.add_argument("--experiment", choices=robustness_plan.LEVELS)
    execute = commands.add_parser("run")
    execute.add_argument("--workers", type=int, default=1)
    report = commands.add_parser("status")
    for command in (execute, report):
        command.add_argument("--plan", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "plan":
            jobs = build_plan(ROOT, args.panel, args.case, mode=args.mode, experiment=args.experiment)
            print(write_plan(ROOT, jobs))
            return 0
        summary = run(ROOT, args.plan, workers=args.workers) if args.action == "run" else status(ROOT, args.plan)
        print(json.dumps(summary, sort_keys=True))
        return int(args.action == "run" and summary["failed"] > 0)
    except (ValueError, KeyError, OSError) as exc:
        print(f"benchmark {args.action} failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
