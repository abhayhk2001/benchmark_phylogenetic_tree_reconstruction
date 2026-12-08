#!/usr/bin/env python3
"""Run fastBE qualification (or native-only pilots) through run_in_env.py.

  python3 -I scripts/run_fastbe.py example-parity
  python3 -I scripts/run_fastbe.py validation
  python3 -I scripts/run_fastbe.py pilot
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import evaluation_panels
import fastbe_adapter as adapter
import fastbe_panel
from run_in_env import THREAD_ENV, checksum_tree, require_local_inputs
from run_orchard import CaseFailure, classify, native_host

ROOT = Path(__file__).resolve().parent.parent


def native_command(matrix, prefix, settings):
    if (set(settings) != set(fastbe_panel.SETTINGS) or any(type(value) is not int for value in settings.values())
            or settings["threads"] not in (1, 4)
            or settings["assigned_root"] != 0 or settings["beam_width"] != -1):
        raise CaseFailure("unsupported_input", "undeclared fastBE setting")
    return ["fastbe", "search", matrix, "-o", prefix, "-t", str(settings["threads"]),
            "-f", str(settings["assigned_root"]), "-b", str(settings["beam_width"])]


def execute(panel, phase, run_id, inputs, command, settings, cpus=1):
    if not set(fastbe_panel.SETTINGS).issubset(settings) or len(command) < 3:
        raise CaseFailure("unsupported_input", "missing declared fastBE command or setting")
    native = {key: settings[key] for key in fastbe_panel.SETTINGS}
    if (command != native_command(command[2], "/out/result", native)
            or type(cpus) is not int or cpus != native["threads"]):
        raise CaseFailure("unsupported_input", "fastBE command requires explicit declared -t, -f, -o and -b")
    budget = panel["budget"]
    limit = budget[f"{phase}_inference_seconds"]
    execution_root = panel.get("replicate_root", ROOT)
    if execution_root != ROOT:
        require_local_inputs(execution_root, inputs)
    path = execution_root / "runs" / run_id / "execution.json"
    if not path.exists():
        spent = sum(float(record["limits"]["cpus"]) * float(record.get("elapsed_seconds") or 0)
            for prior in (execution_root / "runs").glob("fastbe-*/execution.json")
            if (record := json.loads(prior.read_text())).get("settings", {}).get("phase") == phase
            and record.get("settings", {}).get("input_policy", "v1") == settings.get("input_policy", "v1"))
        if spent + cpus * limit > budget[f"{phase}_cpu_hours"] * 3600:
            raise CaseFailure("stability_concern", "declared CPU-hour budget cannot fund next job; not executed")
        args = [sys.executable, "-I", str(ROOT / "scripts/run_in_env.py"), "--image", "fastbe",
            "--run-id", run_id, "--cpus", str(cpus), "--memory", budget["memory"], "--timeout", str(limit)]
        for item in inputs:
            args += ["--input", str(item)]
        for key, value in settings.items():
            args += ["--setting", f"{key}={value}"]
        if execution_root != ROOT:
            args += ["--runs-dir", str(execution_root / "runs")]
        subprocess.run([*args, "--", *command], check=False)
    if not path.exists():
        raise CaseFailure("unsupported_input", "wrapper could not start; no execution record")
    record = json.loads(path.read_text())
    image = json.loads((ROOT / "envs/fastbe/lock/image.json").read_text())
    identity = panel["identity"]
    if (record["command"] != command or record["seed"] is not None or
            record["settings"] != {key: str(value) for key, value in settings.items()}):
        raise CaseFailure("invalid_output", "existing execution settings differ; refusing reuse")
    if (record["tool_commit"] != fastbe_panel.PINNED_COMMIT or identity["tool_commit"] != record["tool_commit"]
            or record["image_id"] != image["image_id"] or identity["image_id"] != record["image_id"]):
        raise CaseFailure("invalid_output", "image differs from pinned identity; refusing reuse")
    if (record["limits"] != {"cpus": str(cpus), "memory": budget["memory"], "timeout_seconds": limit}
            or record["thread_env"] != THREAD_ENV or record["inputs"]["mounts"] !=
                {str(p.resolve()): f"/inputs/{p.name}" for p in inputs}):
        raise CaseFailure("invalid_output", "execution allocation or mounts differ; refusing reuse")
    if (record["inputs"]["checksums_before"] != checksum_tree(inputs)
            or record["inputs"]["checksums_after"] != record["inputs"]["checksums_before"]):
        raise CaseFailure("invalid_output", "input hashes changed; refusing reuse")
    if record["exit_status"] or not record["inputs"]["unchanged"]:
        logs = "\n".join(p.read_text(errors="replace") for p in (path.parent / "meta").glob("*.log"))
        raise CaseFailure(classify(record, logs), "fastBE inference failed; partial outputs retained")
    if phase == "pilot" and (record["emulated"] or record["container_arch"] != "amd64"
            or record["host"]["os"] != "Linux" or record["host"]["arch"] != "amd64"):
        raise CaseFailure("stability_concern", "pilot did not meet native x86-64 Linux gate")
    output = path.parent / "out"
    if any(not (output / name).is_file() for name in ("result_tree.txt", "result_results.json")):
        raise CaseFailure("invalid_output", "missing native tree or JSON output")
    return output


def extract(prepared, output, limit):
    """Interrupt native output parsing at the declared Unix wall-clock cap."""
    def timeout(_signum, _frame):
        raise CaseFailure("timeout", "host extraction exceeded declared cap")

    previous_handler = signal.signal(signal.SIGALRM, timeout)
    previous_timer = signal.setitimer(signal.ITIMER_REAL, limit)
    try:
        return adapter.read_native(prepared, output)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        if previous_timer[0]:
            signal.setitimer(signal.ITIMER_REAL, *previous_timer)


def run_case(panel, job, phase="validation", lock_panel=None, *, replicate_root=None):
    evaluation_panels.runner_guard(phase, job.get("case_id"), lock_panel)  # before any execution record
    if phase == "main":
        import main_settings
        panel, job = main_settings.admit("fastbe", panel, job, ROOT, replicated=replicate_root is not None)
    case_id, mode = job["case_id"], job["mode"]
    if phase == "amendment":
        import amendments_panel
        manifest = json.loads((ROOT / "manifests/qualification_amendments.json").read_text())
        if panel.get("amendment", {}).get("manifest_sha256") != c.sha256(ROOT / "manifests/qualification_amendments.json"):
            raise CaseFailure("unsupported_input", "amendment manifest identity changed")
        amendments_panel.validate_request(manifest, "fastbe", case_id, mode,
            job["bundle"], settings=job["settings"])
    elif phase != "main":
        fastbe_panel.validate_request(panel, case_id, mode, job["bundle"], settings=job["settings"], repeat=job.get("repeat", 1))
    if c.sha256(ROOT / panel["source_panel"]["path"]) != panel["source_panel"]["sha256"]:
        raise CaseFailure("unsupported_input", "source-panel hash changed; no fastBE run may start")
    run_id = f"fastbe-{case_id}-{mode}-{phase}-b1-t{job['settings']['threads']}-r{job.get('repeat', 1)}"
    policy = panel.get("input_policy", "v1")
    input_root = panel.get("replicate_root", ROOT) if replicate_root is None else Path(replicate_root)
    case_dir = input_root / c.policy_root("canonical", policy) / case_id
    prepared = None
    if policy == "v2":
        import input_policy_panel
        prepared = input_policy_panel.verify_inputs(panel, "fastbe", case_id, mode, input_root)
        if phase == "pilot":
            run_id += "-input-policy-v2"
    if phase == "main":
        run_id = main_settings.run_id("fastbe", case_id, mode, job["bundle"], panel["settings_sha256"])
    if replicate_root is not None:
        from replicate_runners import identity
        run_id, _ = identity(run_id, case_dir, mode)
        panel = {**panel, "replicate_root": input_root}
    result_dir = input_root / "runs" / run_id
    result_dir.mkdir(parents=True, exist_ok=True)
    result = {"tool": "fastbe", "case_id": case_id, "preprocessing_mode": mode, "phase": phase,
        "job": job, "run_id": run_id, "seed": None, "failure_class": None,
        "native_support": "not_applicable", "stage_outcomes": {"inference": "not_started", "extraction": "not_started"}}
    metadata, clusters, exclusions = None, {}, {}
    try:
        metadata, observations = c.read_case(case_dir)
        exclusions = c.exclusions(observations)
        prepared = prepared or adapter.prepare(case_dir, mode, panel, root=input_root)
        artifact = json.loads((prepared / "artifact.json").read_text())
        clusters, exclusions = artifact["input_clusters"], artifact["exclusions"]
        result.update(input_artifact_sha256=c.sha256(prepared / "artifact.json"),
            input_file_hashes=artifact["files"], clipped_observations=artifact["clipped_observations"])
        settings = {**job["settings"], "phase": phase, "preprocessing_mode": mode, "seed_bundle": 1,
            "repeat": job.get("repeat", 1), "input_artifact_sha256": result["input_artifact_sha256"], **c.policy_fields(policy)}
        command = native_command(f"/inputs/{prepared.name}/matrix.txt", "/out/result", job["settings"])
        if phase == "main":
            settings["settings_sha256"] = panel["settings_sha256"]
        result["stage_outcomes"]["inference"] = "started"
        output = execute(panel, phase, run_id + "-inference", [prepared], command, settings, job["settings"]["threads"])
        result["stage_outcomes"]["inference"] = "validated"
        result["stage_outcomes"]["extraction"] = "started"
        started = time.monotonic()
        cpu_started = time.process_time()
        try:
            tree = extract(prepared, output, panel["budget"][f"{phase}_extraction_seconds"])
        finally:
            result["extraction"] = {"elapsed_seconds": time.monotonic() - started,
                "cpu_seconds": time.process_time() - cpu_started,
                "cap_seconds": panel["budget"][f"{phase}_extraction_seconds"],
                "execution": "Host native tree/JSON parsing and validation; SIGALRM enforces wall-clock cap."}
        result["stage_outcomes"]["extraction"] = "validated"
        result["stage_outcomes"]["postprocessing"] = "started"
        started, cpu_started = time.monotonic(), time.process_time()
        try:
            result["native_summary"] = adapter.export_pairs(case_dir, prepared, output, result_dir / "pairs", run_id, tree=tree)
        finally:
            result["postprocessing"] = {"elapsed_seconds": time.monotonic() - started,
                "cpu_seconds": time.process_time() - cpu_started,
                "execution": "Shared canonical pair export; separate from capped native extraction, as for other adapters."}
        result["stage_outcomes"]["postprocessing"] = "validated"
    except (OSError, ValueError, KeyError, TypeError) as exc:
        fallback = ("unsupported_input" if metadata is None else "invalid_output"
                    if "started" in result["stage_outcomes"].values() else "preprocessing_failure")
        result["failure_class"] = getattr(exc, "classification", getattr(exc, "failure_class", fallback))
        result["failure_detail"] = str(exc)
        if metadata is None:
            result["universe_unavailable"] = True
        else:
            pairs = result_dir / "pairs"
            pairs.mkdir(exist_ok=True)
            result["failure_coverage"] = c.write_pairs(pairs / "failed.tsv.gz", c.pair_rows(
                metadata["universe"]["mutations"], [], clusters=clusters, excluded=exclusions,
                run_id=run_id, mode=mode, identity="run_failed", denominator=1), deterministic=True,
                input_policy=policy, artifacts=(metadata,))
    result["execution_records"] = [f"runs/{run_id}-inference/execution.json"] if (input_root / "runs" / f"{run_id}-inference/execution.json").exists() else []
    result.update(c.policy_fields(policy))
    if phase == "main":
        main_settings.capture(result, input_root, panel["settings_sha256"])
    (result_dir / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(f"{case_id} {mode} {phase}: {result['failure_class'] or 'validated'}", flush=True)
    return result


def example_parity(panel):
    source = ROOT / "envs/src/fastBE/examples"
    matrix = source / "sim_obs_frequency_matrix.txt"
    settings = {**panel["tool_settings"], "phase": "validation", "check": "official-example-parity"}
    command = native_command(f"/inputs/{source.name}/{matrix.name}", "/out/result", panel["tool_settings"])
    outputs = [execute(panel, "validation", f"fastbe-example-parity-r{repeat}", [source], command, settings) for repeat in (1, 2)]
    official = ROOT / "runs/fastbe-example/out"
    count = len(matrix.read_text().splitlines()[0].split()) - 1
    clusters = {f"m{i}": str(i) for i in range(1, count + 1)}
    reference = adapter.map_native((official / "sim_tree.txt").read_text(), json.loads((official / "sim_results.json").read_text()), clusters)
    trees = [adapter.map_native((output / "result_tree.txt").read_text(),
        json.loads((output / "result_results.json").read_text()), clusters) for output in outputs]
    result = {"passed": all(tree == reference for tree in trees), "settings": panel["tool_settings"],
        "same_input_byte_identical": all((outputs[0] / name).read_bytes() == (outputs[1] / name).read_bytes()
            for name in ("result_tree.txt", "result_results.json")),
        "objective_matches": all(json.loads((output / "result_results.json").read_text()) ==
            json.loads((official / "sim_results.json").read_text()) for output in outputs),
        "execution_records": [str((output.parent / "execution.json").relative_to(ROOT)) for output in outputs]}
    (ROOT / "runs/fastbe_example_parity.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["passed"] or not result["objective_matches"]:
        raise CaseFailure("stability_concern", "wrapped official example differs")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("example-parity", "validation", "pilot", "amendment", "main"))
    parser.add_argument("--case", action="append", default=[])
    parser.add_argument("--mode", choices=c.MODES)
    parser.add_argument("--input-policy", choices=c.INPUT_POLICIES)
    parser.add_argument("--panel", choices=evaluation_panels.PANEL_NAMES,
                        help="locked evaluation panel (main-benchmark phase only)")
    args = parser.parse_args(argv)
    if args.phase == evaluation_panels.MAIN_PHASE or args.panel:
        return evaluation_panels.runner_main("fastbe", args, parser)
    if args.input_policy is None:
        args.input_policy = "v2" if args.phase == "pilot" else "v1"
    if args.input_policy == "v2" and args.phase != "pilot":
        parser.error("use input_policy_panel.py run for v2 requalification")
    if args.phase == "amendment":
        import amendments_panel
        selection = [value for case in args.case for value in ("--case", case)]
        if args.mode:
            selection += ["--mode", args.mode]
        return amendments_panel.main(["run", "--tool", "fastbe", *selection])
    if args.phase == "pilot" and args.input_policy == "v2":
        import input_policy_panel
        try:
            panel = input_policy_panel.load_pilot("fastbe", ROOT, args.case, args.mode)
        except (OSError, ValueError, KeyError) as exc:
            parser.exit(2, f"v2 pilot input preflight failed: {exc}\n")
    else:
        panel = json.loads((ROOT / "manifests/fastbe_panel.json").read_text())
        fastbe_panel.check(panel, ROOT)
    if args.phase == "example-parity":
        example_parity(panel)
        return 0
    jobs = panel["validation_outcomes" if args.phase == "validation" else "pilot_variants"]
    if set(args.case) - {job["case_id"] for job in jobs}:
        parser.error("unknown panel case")
    if args.mode and any(not any(job["case_id"] == case and job["mode"] == args.mode for job in jobs) for case in args.case):
        parser.error("undeclared fastBE case/mode combination")
    jobs = [job for job in jobs if (not args.case or job["case_id"] in args.case) and (not args.mode or job["mode"] == args.mode)]
    if not jobs:
        parser.error("no declared fastBE jobs match the selection")
    if args.phase == "pilot" and not native_host():
        print("Native x86-64 Linux pilot gate is open; this host cannot supply settings evidence.")
        return 2
    results = [run_case(panel, job, args.phase) for job in jobs]
    policy_suffix = "_input_policy_v2" if args.input_policy == "v2" else ""
    (ROOT / f"runs/fastbe_{args.phase}{policy_suffix}_results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    return int(any(result["failure_class"] for result in results))


if __name__ == "__main__":
    sys.exit(main())
