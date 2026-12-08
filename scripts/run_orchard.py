#!/usr/bin/env python3
"""Run the frozen orchard panel through the resource-recording wrapper.

  python3 -I scripts/run_orchard.py example-parity
  python3 -I scripts/run_orchard.py validation
  python3 -I scripts/run_orchard.py pilot  # native x86-64 Linux only
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import evaluation_panels
import morris_extract
from run_in_env import THREAD_ENV, checksum_tree, require_local_inputs

ROOT = Path(__file__).resolve().parent.parent
TOOL = "orchard"
PINNED_COMMIT = "5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e"


class CaseFailure(ValueError):
    def __init__(self, classification, message):
        super().__init__(message)
        self.classification = classification


def classify(record, stderr=""):
    if not record.get("inputs", {}).get("unchanged", False):
        return "invalid_output"
    if record.get("exit_reason") == "timeout":
        return "timeout"
    if record.get("exit_status") in (137, -9) or any(s in stderr for s in ("MemoryError", "bad_alloc", "Cannot allocate memory")):
        return "memory_limit"
    return "numerical_failure"


def execute(panel, phase, stage, run_id, inputs, command, settings, seed, cpus=1):
    """Reuse only exact requests; retain failed and partial native outputs."""
    if stage == "inference" and not {"-n", "-i"}.issubset(command):
        raise CaseFailure("unsupported_input", "Orchard command requires explicit -n and -i")
    execution_root = panel.get("replicate_root", ROOT)
    if execution_root != ROOT:
        require_local_inputs(execution_root, inputs)
    path = execution_root / "runs" / run_id / "execution.json"
    budget = panel["budget"][TOOL]
    limit = budget[f"{phase}_{stage}_seconds"]
    if not path.exists():
        spent = 0.0
        for prior in (execution_root / "runs").glob(f"{TOOL}-*/execution.json"):
            record = json.loads(prior.read_text())
            if record.get("settings", {}).get("phase") == phase and (
                    record.get("settings", {}).get("input_policy", "v1") == settings.get("input_policy", "v1")):
                spent += float(record["limits"]["cpus"]) * float(record.get("elapsed_seconds") or 0)
        if spent + cpus * limit > budget[f"{phase}_cpu_hours"] * 3600:
            raise CaseFailure("stability_concern", "declared CPU-hour budget cannot fund next job; not executed")
        args = [sys.executable, "-I", str(ROOT / "scripts/run_in_env.py"), "--image", TOOL,
            "--run-id", run_id, "--cpus", str(cpus), "--memory", budget["memory"], "--timeout", str(limit)]
        if seed is not None:
            args += ["--seed", str(seed)]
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
    if (record["command"] != command or record["seed"] != seed or
            record["settings"] != {k: str(v) for k, v in settings.items()}):
        raise CaseFailure("invalid_output", "existing execution settings differ; refusing reuse")
    identity = panel["identity"][TOOL]
    image = json.loads((ROOT / f"envs/{TOOL}/lock/image.json").read_text())
    if (record["tool_commit"] != PINNED_COMMIT or record["image_id"] != image["image_id"]
            or identity["tool_commit"] != PINNED_COMMIT or identity["image_id"] != record["image_id"]):
        raise CaseFailure("invalid_output", "image does not match pinned orchard identity; refusing reuse")
    limits = {"cpus": str(cpus), "memory": budget["memory"], "timeout_seconds": limit}
    mounts = {str(p.resolve()): f"/inputs/{p.name}" for p in inputs}
    if record["limits"] != limits or record["inputs"]["mounts"] != mounts:
        raise CaseFailure("invalid_output", "execution resource limits or mounted inputs differ; refusing reuse")
    expected_env = {**THREAD_ENV, **({"BENCH_SEED": str(seed)} if seed is not None else {})}
    if record.get("thread_env") != expected_env:
        raise CaseFailure("invalid_output", "execution thread environment differs; refusing reuse")
    if (record["inputs"]["checksums_before"] != checksum_tree(inputs)
            or record["inputs"]["checksums_after"] != record["inputs"]["checksums_before"]):
        raise CaseFailure("invalid_output", "execution inputs changed; refusing reuse")
    if record["exit_status"] or not record["inputs"]["unchanged"]:
        logs = "\n".join(p.read_text(errors="replace") for p in (path.parent / "meta").glob("*.log"))
        classification = classify(record, logs)
        if stage == "extraction" and classification not in ("timeout", "memory_limit"):
            classification = "invalid_output"
            try:
                error = json.loads((path.parent / "out/native.json").read_text())
                if error.get("failure_class") in ("invalid_output", "no_valid_reconstruction"):
                    classification = error["failure_class"]
            except (OSError, ValueError):
                pass
        raise CaseFailure(classification, f"failed {stage}: {path.relative_to(execution_root)}")
    if phase == "pilot" and (record["emulated"] or record["container_arch"] != "amd64"
            or record["host"]["os"] != "Linux" or record["host"]["arch"] != "amd64"):
        raise CaseFailure("stability_concern", "pilot execution did not meet native x86-64 Linux gate")
    return path.parent / "out"


def native_command(ssm, params, output, settings, seed):
    if settings["num_cpu_cores"] != 1 or settings["num_instances"] != 1:
        raise CaseFailure("unsupported_input", "Orchard requires explicit single-core, single-instance settings")
    command = ["python3", "/opt/orchard/bin/orchard", ssm, params, output, "-s", str(seed)]
    for flag, key in (("-n", "num_cpu_cores"), ("-i", "num_instances"), ("-k", "beam_width"),
            ("-e", "expansion_factor"), ("-f", "branching_factor"), ("-x", "max_placements"),
            ("-w", "node_order"), ("-m", "model")):
        command += [flag, str(settings[key])]
    for flag, key in (("-p", "force_monoprimary"), ("-z", "ignore_zero_probs"), ("-r", "rescale_depth"), ("-d", "debug")):
        if settings[key] is not False:
            raise CaseFailure("unsupported_input", f"undeclared enabled Orchard flag: {flag}")
    return command


def extract(panel, phase, run_id, output, settings):
    files = list(output.glob("*.npz"))
    if len(files) != 1:
        raise CaseFailure("invalid_output", "expected exactly one native npz")
    extractor = panel.get("replicate_root", ROOT) / "scripts/morris_extract.py"
    command = ["python3", "/inputs/morris_extract.py", TOOL, f"/inputs/{output.name}/{files[0].name}", "/out/native.json"]
    extracted = execute(panel, phase, "extraction", run_id + "-extraction", [output, extractor], command, settings, None)
    try:
        native = json.loads((extracted / "native.json").read_text())
        morris_extract.validate_native(native, TOOL)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CaseFailure(getattr(exc, "classification", "invalid_output"), "missing or invalid extracted native fields") from exc
    return native


def example_parity(panel):
    settings = panel["tool_settings"][TOOL]
    source = ROOT / "envs/src/orchard/examples/example1"
    basename = "example1"
    seed = 123
    recorded = {**settings, "phase": "validation", "check": "official-example-parity"}
    command = native_command(f"/inputs/{source.name}/{basename}.ssm",
        f"/inputs/{source.name}/{basename}.params.json", "/out/results.npz", settings, seed)
    signature = hashlib.sha256(json.dumps(command).encode()).hexdigest()[:12]
    extractions, executions, archives, member_hashes = [], [], [], []
    for repeat in range(2):
        run_id = f"{TOOL}-example-parity-{signature}-r{repeat + 1}"
        output = execute(panel, "validation", "inference", run_id + "-inference", [source], command, recorded, seed)
        extracted_id = run_id + "-" + c.sha256(ROOT / "scripts/morris_extract.py")[:12]
        extractions.append(extract(panel, "validation", extracted_id, output, recorded))
        archives.append(c.sha256(output / "results.npz"))
        with zipfile.ZipFile(output / "results.npz") as archive:
            member_hashes.append({name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()})
        executions.extend((f"runs/{run_id}-inference/execution.json", f"runs/{extracted_id}-extraction/execution.json"))
    official = ROOT / "runs/orchard-example/out/example1.orchard.npz"
    # The official fixture is extracted through the same image and validated separately.
    original_id = f"{TOOL}-official-extraction-" + c.sha256(ROOT / "scripts/morris_extract.py")[:12]
    original = extract(panel, "validation", original_id, official.parent, recorded)
    fields = ("struct", "count", "llh", "prob", "clusters", "garbage")
    result = {"tool": TOOL, "passed": all(original[k] == extractions[0][k] for k in fields),
        "same_seed_bit_identical": len(set(archives)) == 1 if len(archives) > 1 else None,
        "same_seed_extracted_identical": all(n == extractions[0] for n in extractions),
        "same_seed_member_payloads_identical": all(n == member_hashes[0] for n in member_hashes) if len(member_hashes) > 1 else None,
        "archive_sha256": archives, "seed": seed, "settings": settings,
        "official_archive_sha256": c.sha256(official), "execution_records": executions + [f"runs/{original_id}-extraction/execution.json"],
        "differences": [k for k in fields if original[k] != extractions[0][k]],
        "comparison": "Pinned official example rerun with every declared setting; raw archive equality is distinct from extracted-value equality."}
    (ROOT / f"runs/{TOOL}_example_parity.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["passed"] or not result["same_seed_extracted_identical"]:
        raise CaseFailure("stability_concern", "official example or same-seed extracted values differ; inspect retained parity record")
    return result


def run_case(panel, job, phase="validation", lock_panel=None, *, replicate_root=None):
    evaluation_panels.runner_guard(phase, job.get("case_id"), lock_panel)  # before any execution record
    if phase == "main":
        import main_settings
        panel, job = main_settings.admit("orchard", panel, job, ROOT, replicated=replicate_root is not None)
    import morris_adapter as adapter
    import pairtree_orchard_panel
    if c.sha256(ROOT / panel["source_panel"]["path"]) != panel["source_panel"]["sha256"]:
        raise CaseFailure("unsupported_input", "source-panel hash changed; no orchard run may start")
    case_id, mode, bundle = job["case_id"], job["mode"], job["bundle"]
    native_settings = job["settings"]
    if phase != "main":
        pairtree_orchard_panel.validate_request(panel, TOOL, case_id, mode, bundle,
            settings=native_settings, same_seed_repeat=job.get("same_seed_repeat", False))
    seed = next(row[TOOL] for row in panel["seed_bundles"] if row["bundle"] == bundle)
    tag = f"k{native_settings['beam_width']}"
    run_id = f"{TOOL}-{case_id}-{mode}-{phase}-b{bundle}-{tag}" + ("-repeat" if job.get("same_seed_repeat") else "")
    policy = panel.get("input_policy", "v1")
    input_root = panel.get("replicate_root", ROOT) if replicate_root is None else Path(replicate_root)
    case_dir = input_root / c.policy_root("canonical", policy) / case_id
    prepared = None
    if policy == "v2":
        import input_policy_panel
        prepared = input_policy_panel.verify_inputs(panel, "orchard", case_id, mode, input_root)
        if phase == "pilot":
            run_id += "-input-policy-v2"
    if phase == "main":
        run_id = main_settings.run_id("orchard", case_id, mode, bundle, panel["settings_sha256"])
    if replicate_root is not None:
        from replicate_runners import identity
        run_id, replicate_seed = identity(run_id, case_dir, mode)
        panel = {**panel, "replicate_root": input_root}
        seed = replicate_seed
    result_dir = input_root / "runs" / run_id
    result_dir.mkdir(parents=True, exist_ok=True)
    result = {"case_id": case_id, "preprocessing_mode": mode, "phase": phase, "job": job,
        "tool": TOOL, "run_id": run_id, "seed": seed, "failure_class": None,
        "variant_label": job["label"], "stage_outcomes": {"inference": "not_started", "extraction": "not_started"}}
    metadata, assignments, exclusions = None, {}, {}
    try:
        metadata, observations = c.read_case(case_dir)
        exclusions = c.exclusions(observations)
        prepared = prepared or adapter.prepare(case_dir, mode, panel, root=input_root)
        artifact = json.loads((prepared / "artifact.json").read_text())
        assignments, exclusions = artifact["input_clusters"], artifact["exclusions"]
        result["input_artifact_sha256"] = c.sha256(prepared / "artifact.json")
        result["input_file_hashes"] = {name: c.sha256(prepared / name) for name in ("inputs.ssm", "inputs.params.json")}
        settings = {**native_settings, "phase": phase, "preprocessing_mode": mode, "seed_bundle": bundle,
            "input_artifact_sha256": result["input_artifact_sha256"], **c.policy_fields(policy)}
        command = native_command(f"/inputs/{prepared.name}/inputs.ssm", f"/inputs/{prepared.name}/inputs.params.json",
            "/out/results.npz", native_settings, seed)
        if phase == "main":
            settings["settings_sha256"] = panel["settings_sha256"]
        result["stage_outcomes"]["inference"] = "started"
        output = execute(panel, phase, "inference", run_id + "-inference", [prepared], command, settings, seed, 1)
        result["stage_outcomes"]["inference"] = "validated"
        result["stage_outcomes"]["extraction"] = "started"
        native = extract(panel, phase, run_id, output, settings)
        result["stage_outcomes"]["extraction"] = "validated"
        result["native_summary"] = adapter.export_pairs(case_dir, prepared, native,
            result_dir / "pairs", run_id, tool=TOOL)
        result["failure_class"] = result["native_summary"].get("failure_class")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        fallback = "unsupported_input" if metadata is None else "preprocessing_failure"
        result["failure_class"] = getattr(exc, "classification", getattr(exc, "failure_class", fallback))
        result["failure_detail"] = str(exc)
        for stage, outcome in result["stage_outcomes"].items():
            if outcome != "validated":
                result["stage_outcomes"][stage] = {"failure_class": result["failure_class"],
                    "executed": (input_root / "runs" / f"{run_id}-{stage}/execution.json").exists()}
        if metadata is None:
            result["universe_unavailable"] = True
        else:
            pairs = result_dir / "pairs"
            pairs.mkdir(exist_ok=True)
            result["failure_coverage"] = c.write_pairs(pairs / "failed.tsv.gz",
                c.pair_rows(metadata["universe"]["mutations"], [], clusters=assignments, excluded=exclusions,
                    run_id=run_id, mode=mode, identity="run_failed", denominator=1), input_policy=policy, artifacts=(metadata,))
    result["execution_records"] = [f"runs/{run_id}-{stage}/execution.json" for stage in ("inference", "extraction")
        if (input_root / "runs" / f"{run_id}-{stage}/execution.json").exists()]
    result.update(c.policy_fields(policy))
    if phase == "main":
        main_settings.capture(result, input_root, panel["settings_sha256"])
    (result_dir / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(f"{case_id} {mode} {phase} b{bundle} {tag}: {result['failure_class'] or 'validated'}", flush=True)
    return result


def native_host():
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "amd64"):
        return False
    proc = subprocess.run(["docker", "info", "--format", "{{.Architecture}}"], capture_output=True, text=True, check=False)
    return proc.returncode == 0 and proc.stdout.strip() in ("x86_64", "amd64")


def main(argv=None):
    import pairtree_orchard_panel
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("phase", choices=("example-parity", "validation", "pilot", "amendment", "main"))
    parser.add_argument("--case", action="append", default=[])
    parser.add_argument("--mode", choices=c.MODES)
    parser.add_argument("--input-policy", choices=c.INPUT_POLICIES)
    parser.add_argument("--panel", choices=evaluation_panels.PANEL_NAMES,
                        help="locked evaluation panel (main-benchmark phase only)")
    args = parser.parse_args(argv)
    if args.phase == evaluation_panels.MAIN_PHASE or args.panel:
        return evaluation_panels.runner_main("orchard", args, parser)
    if args.input_policy is None:
        args.input_policy = "v2" if args.phase == "pilot" else "v1"
    if args.input_policy == "v2" and args.phase != "pilot":
        parser.error("use input_policy_panel.py run for v2 requalification")
    if args.phase == "amendment":
        import amendments_panel
        selection = [value for case in (args.case or []) for value in ("--case", case)]
        if args.mode:
            selection += ["--mode", args.mode]
        return amendments_panel.main(["run", "--tool", "orchard", *selection])
    if args.phase == "pilot" and args.input_policy == "v2":
        import input_policy_panel
        try:
            panel = input_policy_panel.load_pilot("orchard", ROOT, args.case, args.mode)
        except (OSError, ValueError, KeyError) as exc:
            parser.exit(2, f"v2 pilot input preflight failed: {exc}\n")
    else:
        panel = json.loads((ROOT / "manifests/pairtree_orchard_panel.json").read_text())
        pairtree_orchard_panel.check(panel, ROOT)
    if args.phase == "example-parity":
        example_parity(panel)
        return 0
    if args.phase == "pilot" and not native_host():
        print("Native x86-64 Linux pilot gate is open: this host cannot supply capacity/settings evidence.")
        return 2
    jobs = panel["validation_outcomes" if args.phase == "validation" else "pilot_variants"][TOOL]
    if set(args.case) - {job["case_id"] for job in jobs}:
        parser.error("unknown panel case")
    if args.mode and any(not any(job["case_id"] == case and job["mode"] == args.mode for job in jobs) for case in args.case):
        parser.error("undeclared orchard case/mode combination")
    jobs = [job for job in jobs if (not args.case or job["case_id"] in args.case) and (not args.mode or job["mode"] == args.mode)]
    results = [run_case(panel, job, args.phase) for job in jobs]
    policy_suffix = "_input_policy_v2" if args.input_policy == "v2" else ""
    (ROOT / "runs" / f"{TOOL}_{args.phase}{policy_suffix}_results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    return int(any(result["failure_class"] for result in results))


if __name__ == "__main__":
    sys.exit(main())
