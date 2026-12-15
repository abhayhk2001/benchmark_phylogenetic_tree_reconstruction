#!/usr/bin/env python3
"""Run the frozen CONIPHER panel through the resource-recording wrapper.

  python3 -I scripts/run_conipher.py example-parity
  python3 -I scripts/run_conipher.py validation
  python3 -I scripts/run_conipher.py pilot  # native x86-64 Linux only
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import evaluation_panels
from run_in_env import THREAD_ENV, checksum_tree, daemonless_backend, require_local_inputs

ROOT = Path(__file__).resolve().parent.parent
PINNED_COMMIT = "192a29c4ab078223b91aae5baf67752b2e6ea5db"
DEFAULTS = {"ccf_buffer": 10, "pval_cutoff": 0.01, "use_boot": True,
    "merge_clusters": True, "correct_cpn_clusters": True, "adjust_noisy_clusters": False,
    "adjust_noisy_clusters_prop": 0.05, "min_ccf": 0.01, "min_cluster_size": 5,
    "multi_trees": True, "n_clusters_to_move": 5}


class CaseFailure(ValueError):
    def __init__(self, classification, message):
        super().__init__(message)
        self.classification = classification


def classify(record, stderr=""):
    if not record.get("inputs", {}).get("unchanged", False):
        return "invalid_output"
    if record.get("exit_reason") == "timeout":
        return "timeout"
    if record.get("exit_status") in (137, -9) or "cannot allocate vector" in stderr or "std::bad_alloc" in stderr:
        return "memory_limit"
    if "too few mutations to run tree building" in stderr or "No mutations passed filtering" in stderr:
        return "unsupported_input"
    return "numerical_failure"


def execute(panel, phase, stage, run_id, inputs, command, settings, seed):
    """Reuse only exact recorded requests; retain all failures and partial files."""
    execution_root = panel.get("replicate_root", ROOT)
    if execution_root != ROOT:
        require_local_inputs(execution_root, inputs)
    path = execution_root / "runs" / run_id / "execution.json"
    budget = panel["budget"]
    limit = budget[f"{phase}_{stage}_seconds"]
    cpus = budget["cpus"]
    if not path.exists():
        spent = 0.0
        for prior in (execution_root / "runs").glob("conipher-*/execution.json"):
            record = json.loads(prior.read_text())
            if record.get("settings", {}).get("phase") == phase and (
                    record.get("settings", {}).get("input_policy", "v1") == settings.get("input_policy", "v1")):
                spent += float(record["limits"]["cpus"]) * float(record.get("elapsed_seconds") or 0)
        if spent + cpus * limit > budget[f"{phase}_cpu_hours"] * 3600:
            raise CaseFailure("stability_concern", "declared CPU-hour budget cannot fund next job; not executed")
        args = [sys.executable, "-I", str(ROOT / "scripts/run_in_env.py"), "--image", "conipher",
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
    image = json.loads((ROOT / "envs/conipher/lock/image.json").read_text())
    if record["tool_commit"] != PINNED_COMMIT or record["image_id"] != image["image_id"]:
        raise CaseFailure("invalid_output", "image does not match pinned CONIPHER identity; refusing reuse")
    expected_limits = {"cpus": str(cpus), "memory": budget["memory"], "timeout_seconds": limit}
    mounts = {str(p.resolve()): f"/inputs/{p.name}" for p in inputs}
    if record["limits"] != expected_limits or record["inputs"]["mounts"] != mounts:
        raise CaseFailure("invalid_output", "execution resource limits or mounted inputs differ; refusing reuse")
    expected_env = {**THREAD_ENV, **({"BENCH_SEED": str(seed)} if seed is not None else {})}
    if record.get("thread_env") != expected_env:
        raise CaseFailure("invalid_output", "execution thread environment differs; refusing reuse")
    if (record["inputs"]["checksums_before"] != checksum_tree(inputs) or
            record["inputs"]["checksums_after"] != record["inputs"]["checksums_before"]):
        raise CaseFailure("invalid_output", "execution inputs changed; refusing reuse")
    runtime = path.parent / "out/rng.json"
    if stage == "inference" and runtime.exists():
        try:
            native_runtime = json.loads(runtime.read_text())
        except ValueError as exc:
            raise CaseFailure("invalid_output", "invalid native R/RNG metadata") from exc
        if (native_runtime.get("seed") != seed or not native_runtime.get("R_version")
                or not isinstance(native_runtime.get("RNGkind"), list)
                or native_runtime.get("execution_path") != settings.get("execution_path", native_runtime.get("execution_path"))):
            raise CaseFailure("invalid_output", "native R/RNG metadata differs from the declared request")
        if record.get("native_runtime") not in (None, native_runtime):
            raise CaseFailure("invalid_output", "native R/RNG metadata changed; refusing reuse")
        record["native_runtime"] = native_runtime
        path.write_text(json.dumps(record, indent=2) + "\n")
    if record["exit_status"] or not record["inputs"]["unchanged"]:
        stderr = path.parent / "meta/stderr.log"
        stdout = path.parent / "meta/stdout.log"
        logs = "\n".join(p.read_text(errors="replace") for p in (stderr, stdout) if p.exists())
        classification = classify(record, logs)
        if stage == "extraction" and classification not in ("timeout", "memory_limit"):
            classification = "invalid_output"
        raise CaseFailure(classification, f"failed {stage}: {path.relative_to(execution_root)}")
    if phase == "pilot" and (record["emulated"] or record["container_arch"] != "amd64" or
            record["host"]["os"] != "Linux" or record["host"]["arch"] != "amd64"):
        raise CaseFailure("stability_concern", "pilot execution did not meet native x86-64 Linux gate")
    return path.parent / "out"


def r_command(input_path, prefix, settings, seed, path="primary", *, case_code=None):
    if path not in ("primary", "direct", "integrated") or (path != "direct" and settings["n_clusters_to_move"] != 5):
        raise CaseFailure("unsupported_input", "invalid execution path or primary search limit")
    def literal(value):
        return "TRUE" if value is True else "FALSE" if value is False else json.dumps(value)
    args = ",".join(f"{key}={literal(value)}" for key, value in settings.items()
                    if key != "n_clusters_to_move")
    script = ("suppressPackageStartupMessages(library(CONIPHER)); "
        f"set.seed({seed}); jsonlite::write_json(list(seed={seed},R_version=R.version.string,"
        f"RNGkind=as.list(RNGkind()),execution_path={json.dumps(path)}),'/out/rng.json',auto_unbox=TRUE,pretty=TRUE); ")
    if path == "primary":
        script += f"conipher_treebuilding(input_tsv_loc={json.dumps(input_path)},out_dir='/out/',prefix={json.dumps(prefix)},{args})"
    elif path == "integrated":
        if case_code is None:
            raise CaseFailure("preprocessing_failure", "integrated CONIPHER requires a native case code")
        script += (f"conipher_run(case_id={json.dumps(case_code)},prefix={json.dumps(prefix)},out_dir='/out',"
                   f"input_tsv_loc={json.dumps(input_path)},seed={seed},{args})")
    else:
        args = args.replace("multi_trees=", "run.multi.trees=")
        script += (f"input <- read.delim({json.dumps(input_path)},stringsAsFactors=FALSE,header=TRUE,fill=TRUE,quote=''); "
            f"pre <- treebuilding_preprocess(input,{json.dumps(prefix)},'/out/'); "
            f"treebuilding_run(sample_input_list=pre,{args},n_clusters_to_move={settings['n_clusters_to_move']})")
    return ["Rscript", "-e", script]


def extract(panel, phase, run_id, output, settings):
    files = list(output.glob("*.tree.RDS"))
    if len(files) != 1:
        raise CaseFailure("invalid_output", "expected exactly one native tree RDS")
    command = ["Rscript", "/inputs/conipher_extract.R", f"/inputs/{output.name}/{files[0].name}", "/out/native.json"]
    extracted = execute(panel, phase, "extraction", run_id + "-extraction",
        [output, panel.get("replicate_root", ROOT) / "scripts/conipher_extract.R"], command, settings, None)
    try:
        native = json.loads((extracted / "native.json").read_text())
        required = {"default_tree", "alt_trees", "trunk", "edgelength", "assignments",
                    "merged_clusters", "cpn_removed_clusters", "parameters"}
        if not required.issubset(native):
            raise ValueError("required native fields missing")
    except (OSError, ValueError) as exc:
        raise CaseFailure("invalid_output", "missing or invalid extracted RDS fields") from exc
    return native


def parity_signature(native):
    def edges(tree):
        return sorted(tuple(edge) for edge in tree["edges"])
    return {"default": edges(native["default_tree"]), "trunk": native["trunk"],
        "alternatives": sorted(edges(tree) for tree in native["alt_trees"]),
        "assignments": sorted((r["mutation_key"], r["cluster_id"]) for r in native["assignments"]),
        "merges": native["merged_clusters"], "removals": native["cpn_removed_clusters"]}


def example_parity(panel):
    source = ROOT / "envs/src/CONIPHER/inst/extdata"
    settings = {**DEFAULTS, "phase": "validation", "check": "execution-path-parity"}
    results = {}
    executions = []
    for path in ("primary", "direct"):
        command = r_command("/inputs/extdata/input_table.tsv", "CRUK", DEFAULTS, 6001, path)
        signature = hashlib.sha256(json.dumps(command).encode()).hexdigest()[:12]
        run_id = f"conipher-example-parity-{path}-{signature}"
        output = execute(panel, "validation", "inference", run_id + "-inference", [source], command, settings, 6001)
        extraction_id = f"{run_id}-extractor-{c.sha256(ROOT / 'scripts/conipher_extract.R')[:12]}"
        results[path] = parity_signature(extract(panel, "validation", extraction_id, output, settings))
        executions.extend((f"runs/{run_id}-inference/execution.json", f"runs/{extraction_id}-extraction/execution.json"))
    result = {"passed": results["primary"] == results["direct"], "seed": 6001,
        "settings": DEFAULTS, "tool_commit": PINNED_COMMIT,
        "image_id": json.loads((ROOT / "envs/conipher/lock/image.json").read_text())["image_id"],
        "input_sha256": c.sha256(source / "input_table.tsv"),
        "extractor_sha256": c.sha256(ROOT / "scripts/conipher_extract.R"),
        "commands": {path: r_command("/inputs/extdata/input_table.tsv", "CRUK", DEFAULTS, 6001, path)
            for path in ("primary", "direct")},
        "execution_records": executions,
        "signatures": results}
    (ROOT / "runs/conipher_path_parity.json").write_text(json.dumps(result, indent=2) + "\n")
    if not result["passed"]:
        raise CaseFailure("stability_concern", "direct execution path diverged at the default search limit")
    return result


def require_parity():
    try:
        result = json.loads((ROOT / "runs/conipher_path_parity.json").read_text())
        image = json.loads((ROOT / "envs/conipher/lock/image.json").read_text())
        valid = (result["passed"] and result["settings"] == DEFAULTS and result["tool_commit"] == PINNED_COMMIT
            and result["image_id"] == image["image_id"]
            and result["input_sha256"] == c.sha256(ROOT / "envs/src/CONIPHER/inst/extdata/input_table.tsv")
            and result["extractor_sha256"] == c.sha256(ROOT / "scripts/conipher_extract.R")
            and result["commands"] == {path: r_command("/inputs/extdata/input_table.tsv", "CRUK", DEFAULTS, 6001, path)
                for path in ("primary", "direct")})
    except (OSError, ValueError, KeyError):
        valid = False
    if not valid:
        raise CaseFailure("stability_concern", "increased-effort path lacks matching primary/direct parity evidence")


def run_case(panel, job, phase="validation", lock_panel=None, *, replicate_root=None):
    evaluation_panels.runner_guard(phase, job.get("case_id"), lock_panel)  # before any execution record
    if phase == "main":
        import main_settings
        panel, job = main_settings.admit("conipher", panel, job, ROOT, replicated=replicate_root is not None)
    import conipher_adapter as adapter
    import conipher_panel
    if c.sha256(ROOT / panel["source_panel"]["path"]) != panel["source_panel"]["sha256"]:
        raise CaseFailure("unsupported_input", "source-panel hash changed; no CONIPHER run may start")
    case_id, mode, bundle = job["case_id"], job["mode"], job["bundle"]
    effort, path = job["n_clusters_to_move"], job["path"]
    if phase != "main":
        conipher_panel.validate_request(panel, case_id, mode, bundle, effort=effort, path=path)
    seed = next(row["conipher"] for row in panel["seed_bundles"] if row["bundle"] == bundle)
    tag = f"{phase}-b{bundle}-m{effort}-{path}" + ("-repeat" if job.get("same_seed_repeat") else "")
    run_id = f"conipher-{case_id}-{mode}-{tag}"
    policy = panel.get("input_policy", "v1")
    input_root = panel.get("replicate_root", ROOT) if replicate_root is None else Path(replicate_root)
    case_dir = input_root / c.policy_root("canonical", policy) / case_id
    prepared = None
    if policy == "v2":
        import input_policy_panel
        prepared = input_policy_panel.verify_inputs(panel, "conipher", case_id, mode, input_root)
        if phase == "pilot":
            run_id += "-input-policy-v2"
    if phase == "main":
        run_id = main_settings.run_id("conipher", case_id, mode, bundle, panel["settings_sha256"])
    if replicate_root is not None:
        from replicate_runners import identity
        run_id, replicate_seed = identity(run_id, case_dir, mode)
        panel = {**panel, "replicate_root": input_root}
        seed = replicate_seed
    result_dir = input_root / "runs" / run_id
    result_dir.mkdir(parents=True, exist_ok=True)
    result = {"case_id": case_id, "preprocessing_mode": mode, "phase": phase, "job": job,
        "run_id": run_id, "seed": seed, "failure_class": None,
        "variant_label": "increased-effort" if effort > 5 else "primary",
        "stage_outcomes": {"inference": "not_started", "extraction": "not_started"}}
    metadata, assignments = None, {}
    try:
        metadata, _ = c.read_case(case_dir)
        if path == "direct":
            require_parity()
        prepared = prepared or adapter.prepare(case_dir, mode, panel, root=input_root)
        artifact = json.loads((prepared / "artifact.json").read_text())
        if (path == "integrated") != (artifact.get("integrated_clustering") == "PyClone 0.13.1"):
            raise CaseFailure("preprocessing_failure", "CONIPHER clustering and execution paths differ")
        assignments = artifact["input_clusters"]
        settings = {**panel["conipher_settings"], "n_clusters_to_move": effort,
            "phase": phase, "preprocessing_mode": mode, "execution_path": path, "seed_bundle": bundle,
            "input_artifact_sha256": c.sha256(prepared / "artifact.json"), **c.policy_fields(policy)}
        native_settings = {k: settings[k] for k in DEFAULTS}
        prefix = artifact.get("prefix", "BMK")
        command = r_command(f"/inputs/{prepared.name}/input.tsv", prefix, native_settings, seed, path,
                            case_code=artifact["native_case"] if path == "integrated" else None)
        if phase == "main":
            settings["settings_sha256"] = panel["settings_sha256"]
        result["stage_outcomes"]["inference"] = "started"
        output = execute(panel, phase, "inference", run_id + "-inference", [prepared], command, settings, seed)
        result["stage_outcomes"]["inference"] = "validated"
        try:
            result["rng"] = json.loads((output / "rng.json").read_text())
        except (OSError, ValueError) as exc:
            raise CaseFailure("invalid_output", "native R/RNG metadata missing or invalid") from exc
        result["stage_outcomes"]["extraction"] = "started"
        partition = None
        if path == "integrated":
            partition = output / "Clustering" / f"{artifact['native_case']}.SCoutput.CLEAN.tsv"
            require_local_inputs(input_root, [partition])
            result["native_partition_sha256"] = c.sha256(partition)
        native = extract(panel, phase, run_id, output / "Trees" if partition else output, settings)
        result["stage_outcomes"]["extraction"] = "validated"
        result["native_summary"] = adapter.export_pairs(case_dir, prepared,
            native, result_dir / "pairs", run_id, native_partition=partition)
        result["failure_class"] = result["native_summary"].get("failure_class")
        result["input_artifact_sha256"] = settings["input_artifact_sha256"]
    except (OSError, ValueError, KeyError) as exc:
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
                c.pair_rows(metadata["universe"]["mutations"], [], clusters=assignments, excluded={},
                    run_id=run_id, mode=mode, identity="run_failed", denominator=1), input_policy=policy, artifacts=(metadata,))
    logs = [input_root / "runs" / f"{run_id}-inference/meta" / name for name in ("stdout.log", "stderr.log")]
    result["search_limit_warning"] = any("Restricting number of clusters" in p.read_text(errors="replace") for p in logs if p.exists())
    result["execution_records"] = [f"runs/{run_id}-{stage}/execution.json" for stage in ("inference", "extraction")
        if (input_root / "runs" / f"{run_id}-{stage}/execution.json").exists()]
    result.update(c.policy_fields(policy))
    if phase == "main":
        main_settings.capture(result, input_root, panel["settings_sha256"])
    (result_dir / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"{case_id} {mode} {tag}: {result['failure_class'] or 'validated'}", flush=True)
    return result


def native_host():
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "amd64"):
        return False
    if daemonless_backend():  # execution records still gate emulated=false and an amd64 container
        return True
    proc = subprocess.run(["docker", "info", "--format", "{{.Architecture}}"], capture_output=True, text=True, check=False)
    return proc.returncode == 0 and proc.stdout.strip() in ("x86_64", "amd64")


def main(argv=None):
    import conipher_panel
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("phase", choices=("example-parity", "validation", "pilot", "amendment", "main"))
    parser.add_argument("--case", action="append", default=[])
    parser.add_argument("--mode", choices=c.MODES)
    parser.add_argument("--input-policy", choices=c.INPUT_POLICIES)
    parser.add_argument("--panel", choices=evaluation_panels.PANEL_NAMES,
                        help="locked evaluation panel (main-benchmark phase only)")
    parser.add_argument("--seed-bundle", type=int, action="append", default=[],
                        help="pilot only: run just this seed bundle (repeatable; splits a pilot case into shards)")
    args = parser.parse_args(argv)
    if args.seed_bundle and args.phase != "pilot":
        parser.error("--seed-bundle applies to the pilot phase only")
    if args.phase == evaluation_panels.MAIN_PHASE or args.panel:
        return evaluation_panels.runner_main("conipher", args, parser)
    if args.input_policy is None:
        args.input_policy = "v2" if args.phase == "pilot" else "v1"
    if args.input_policy == "v2" and args.phase != "pilot":
        parser.error("use input_policy_panel.py run for v2 requalification")
    if args.phase == "amendment":
        import amendments_panel
        selection = [value for case in (args.case or []) for value in ("--case", case)]
        if args.mode:
            selection += ["--mode", args.mode]
        return amendments_panel.main(["run", "--tool", "conipher", *selection])
    if args.phase == "pilot" and args.input_policy == "v2":
        import input_policy_panel
        try:
            panel = input_policy_panel.load_pilot("conipher", ROOT, args.case, args.mode)
        except (OSError, ValueError, KeyError) as exc:
            parser.exit(2, f"v2 pilot input preflight failed: {exc}\n")
    else:
        panel = json.loads((ROOT / "manifests/conipher_panel.json").read_text())
        # check() rebuilds the panel from data/extracted; the parity example reads only extdata.
        if args.phase != "example-parity":
            conipher_panel.check(panel, ROOT)
    if args.phase == "example-parity":
        example_parity(panel)
        return 0
    if args.phase == "pilot" and not native_host():
        print("Native x86-64 Linux pilot gate is open: this host cannot supply capacity/settings evidence.")
        return 2
    jobs = panel["validation_outcomes" if args.phase == "validation" else "pilot_variants"]
    if set(args.case) - {job["case_id"] for job in jobs}:
        parser.error("unknown panel case")
    if args.mode and any(not any(job["case_id"] == case and job["mode"] == args.mode for job in jobs)
                         for case in args.case):
        parser.error("undeclared CONIPHER case/mode combination")
    jobs = [job for job in jobs if (not args.case or job["case_id"] in args.case)
            and (not args.mode or job["mode"] == args.mode)
            and (not args.seed_bundle or job["bundle"] in args.seed_bundle)]
    results = [run_case(panel, job, args.phase) for job in jobs]
    policy_suffix = "_input_policy_v2" if args.input_policy == "v2" else ""
    (ROOT / "runs" / f"conipher_{args.phase}{policy_suffix}_results.json").write_text(json.dumps(results, indent=2) + "\n")
    return int(any(result["failure_class"] for result in results))


if __name__ == "__main__":
    sys.exit(main())
