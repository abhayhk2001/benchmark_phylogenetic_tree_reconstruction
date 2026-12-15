#!/usr/bin/env python3
"""Run the prespecified PhyClone validation panel or native-host pilot.

  python3 -I scripts/run_phyclone.py validation
  python3 -I scripts/run_phyclone.py amendment
  python3 -I scripts/run_phyclone.py pilot

Original validation records replay their verified historical 300-second cap. Fresh
validation and amendment jobs use a 900-second inference cap and a 300-second
extraction cap; original records stay intact.

Completed artifacts are verified and reused. Failures and partial outputs remain
under runs/; this command never deletes an existing run.
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
import platform
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import evaluation_panels
import phyclone_native as native
import phyclone_preprocess as prep
import phyclone_panel
from run_in_env import checksum_tree, daemonless_backend, require_local_inputs

ROOT = Path(__file__).resolve().parent.parent


class CaseFailure(ValueError):
    def __init__(self, classification, message):
        super().__init__(message)
        self.classification = classification


def verify_artifact(directory, case_dir, mode):
    artifact = json.loads((directory / "artifact.json").read_text())
    metadata = json.loads((case_dir / "metadata.json").read_text())
    c.require_policy(c.input_policy(metadata), artifact)
    required_files = {"data.tsv", "clusterer.tsv", "clusters.tsv", "exclusions.json", "id_mapping.tsv"}
    if (artifact["preprocessing_mode"] != mode or artifact["case_id"] != case_dir.name
            or directory.name != f"bundle-{artifact['seed_bundle']}"):
        raise CaseFailure("preprocessing_failure", "artifact case/mode/seed-bundle mismatch")
    if (set(artifact["canonical_hashes"]) != {"metadata.json", "observations.jsonl"}
            or not required_files.issubset(artifact["files"])
            or artifact["observation_allowlist"] != list(c.INPUT_FIELDS)):
        raise CaseFailure("preprocessing_failure", "artifact lacks required input provenance")
    for name, digest in artifact["canonical_hashes"].items():
        if c.sha256(case_dir / name) != digest:
            raise CaseFailure("preprocessing_failure", "canonical input changed since clustering")
    for name, info in artifact["files"].items():
        if Path(name).name != name or info["preprocessing_mode"] != mode or c.sha256(directory / name) != info["sha256"]:
            raise CaseFailure("preprocessing_failure", "derived artifact hash/mode mismatch")
    return artifact


def classify(record):
    if not record["inputs"]["unchanged"]:
        return "invalid_output"
    if record.get("exit_reason") == "timeout":
        return "timeout"
    if record["exit_status"] in (137, -9):
        return "memory_limit"
    return "numerical_failure"


def execute(panel, phase, run_id, inputs, command, settings, seed, cpus, *, stage="inference"):
    execution_root = panel.get("replicate_root", ROOT)
    if execution_root != ROOT:
        require_local_inputs(execution_root, inputs)
    record_path = execution_root / "runs" / run_id / "execution.json"
    limit = (panel["budget"][f"{phase}_{stage}_seconds"] if phase in ("amendment", "input-policy-v2", "bootstrap-smoke", "biopsy-smoke", "main")
             else panel["budget"][f"{phase}_safety_limit_seconds"])
    if phase == "validation":
        limit = 900 if stage == "inference" else 300
        if record_path.exists():
            recorded_limit = json.loads(record_path.read_text()).get("limits", {}).get("timeout_seconds")
            if type(recorded_limit) not in (int, float) or recorded_limit not in (300, limit):
                raise CaseFailure("invalid_output", "unrecognized validation execution cap; refusing reuse")
            limit = recorded_limit
    if not record_path.exists():
        spent = 0.0
        for path in (execution_root / "runs").glob("*/execution.json"):
            record = json.loads(path.read_text())
            record_phase = record.get("settings", {}).get("phase")
            if record_phase is None and record["run_id"].startswith("cluster-"):
                record_phase = "validation"
            if (record_phase == phase and record.get("settings", {}).get("input_policy", "v1")
                    == settings.get("input_policy", "v1")
                    and (phase not in ("amendment", "input-policy-v2", "bootstrap-smoke", "biopsy-smoke", "main")
                         or record["run_id"].startswith("phyclone-"))):
                spent += float(record["limits"]["cpus"]) * float(record.get("elapsed_seconds") or 0)
        if spent + cpus * limit > panel["budget"][f"{phase}_cpu_hours"] * 3600:
            raise CaseFailure("stability_concern", "declared CPU-hour budget cannot fund next job; not executed")
        args = [sys.executable, "-I", str(ROOT / "scripts/run_in_env.py"), "--image", "phyclone",
                "--run-id", run_id, "--cpus", str(cpus), "--memory", panel["budget"]["memory"],
                "--timeout", str(limit)]
        if seed is not None:
            args += ["--seed", str(seed)]
        for path in inputs:
            args += ["--input", str(path)]
        for key, value in settings.items():
            args += ["--setting", f"{key}={value}"]
        if execution_root != ROOT:
            args += ["--runs-dir", str(execution_root / "runs")]
        subprocess.run([*args, "--", *command], check=False)
    if not record_path.exists():
        raise CaseFailure("unsupported_input", "wrapper could not start; no execution record")
    record = json.loads(record_path.read_text())
    if record["command"] != command or record["seed"] != seed or record["settings"] != {k: str(v) for k, v in settings.items()}:
        raise CaseFailure("invalid_output", "existing execution settings differ; refusing reuse")
    if record["tool_commit"] != native.PINNED_COMMIT:
        raise CaseFailure("invalid_output", "image does not match pinned PhyClone commit")
    expected_limits = {"cpus": str(cpus), "memory": panel["budget"]["memory"], "timeout_seconds": limit}
    expected_mounts = {str(path.resolve()): f"/inputs/{path.name}" for path in inputs}
    if record["limits"] != expected_limits or record["inputs"]["mounts"] != expected_mounts:
        raise CaseFailure("invalid_output", "execution resource limits or mounted inputs differ; refusing reuse")
    if (record["inputs"]["checksums_before"] != checksum_tree(inputs)
            or record["inputs"]["checksums_after"] != record["inputs"]["checksums_before"]):
        raise CaseFailure("invalid_output", "execution inputs changed; refusing reuse")
    if record["exit_status"] or not record["inputs"]["unchanged"]:
        raise CaseFailure(classify(record), f"failed execution: {record_path.relative_to(execution_root)}")
    if phase == "pilot" and (record["emulated"] or record["container_arch"] != "amd64"
                             or record["host"]["os"] != "Linux" or record["host"]["arch"] != "amd64"):
        raise CaseFailure("stability_concern", "pilot execution did not meet native x86-64 Linux gate")
    return record_path.parent / "out"


def settings_for(panel, variant, mode, naive):
    settings = {k: v for k, v in panel["phyclone_settings"].items()
                if k not in ("source", "outlier_configuration", "cluster_file_required")}
    settings.update({k: variant[k] for k in ("burnin", "num_iters", "num_chains")})
    configuration = panel["phyclone_settings"]["outlier_configuration"]
    if configuration.get("status") != "frozen-after-input-cross-check":
        raise CaseFailure("unsupported_input", "outlier configuration has not passed task 3.1")
    assign = mode in ("estimated-pyclone-vi", "archived-hgsoc-study", "available-data", c.RECOMMENDED_MODE) and not naive
    settings.update(outlier_prob=0 if naive else configuration["outlier_prob"],
                    assign_loss_prob=assign, preprocessing_mode=mode,
                    configuration_label="naive" if naive else "primary-loss" if assign else "global-loss")
    return settings


def run_case(panel, entry, mode, variant, phase="validation", naive=False, lock_panel=None, *, replicate_root=None):
    evaluation_panels.runner_guard(phase, entry.get("panel_id"), lock_panel)  # before any execution record
    if phase == "main":
        import main_settings
        panel, job = main_settings.admit("phyclone", panel, {"bundle": variant["seed_bundle"], "case_id": entry["panel_id"]}, ROOT,
                                         replicated=replicate_root is not None)
        variant = job["settings"]
    case_id, bundle = entry["panel_id"], variant["seed_bundle"]
    seed = next(s["phyclone"] for s in panel["seed_bundles"] if s["bundle"] == bundle)
    tag = f"{phase}-b{bundle}-c{variant['num_chains']}-n{variant['num_iters']}"
    if naive:
        tag += "-naive"
    run_id = f"phyclone-{case_id}-{mode}-{tag}"
    policy = panel.get("input_policy", "v1")
    input_root = panel.get("replicate_root", ROOT) if replicate_root is None else Path(replicate_root)
    case_dir = input_root / c.policy_root("canonical", policy) / case_id
    prepared = None
    if policy == "v2":
        import input_policy_panel
        prepared = input_policy_panel.verify_inputs(panel, "phyclone", case_id, mode, input_root)
        if phase == "pilot":
            run_id += "-input-policy-v2"
    if phase == "main":
        run_id = main_settings.run_id("phyclone", case_id, mode, bundle, panel["settings_sha256"])
    if replicate_root is not None:
        from replicate_runners import identity
        run_id, replicate_seed = identity(run_id, case_dir, mode)
        panel = {**panel, "replicate_root": input_root}
        seed = replicate_seed
    result_dir = input_root / "runs" / run_id
    result_dir.mkdir(parents=True, exist_ok=True)
    result = {"case_id": case_id, "preprocessing_mode": mode, "phase": phase, "variant": variant,
              "run_id": run_id, "seed": seed, "naive": naive, "failure_class": None}
    metadata, assignments = None, {}
    artifact_dir = prepared or input_root / "data/derived" / case_id / mode / f"bundle-{bundle}"
    try:
        try:
            metadata, observations = c.read_case(case_dir)
        except (OSError, KeyError, ValueError) as exc:
            raise CaseFailure("unsupported_input", "canonical case is missing or invalid; universe unavailable") from exc
        dropped = c.exclusions(observations)
        if not artifact_dir.exists():
            prep.prepare(case_dir, mode, panel, bundle=bundle, root=input_root)
        artifact = verify_artifact(artifact_dir, case_dir, mode)
        dropped = c.partition_exclusions(observations, json.loads((artifact_dir / "exclusions.json").read_text()), mode)
        assignments = prep.cluster_assignments(prep.table(artifact_dir / "clusters.tsv"),
            set(metadata["universe"]["mutations"]) - set(dropped), metadata["universe"]["samples"])
        settings = settings_for(panel, variant, mode, naive)
        settings.update(cluster_sha256=c.sha256(artifact_dir / "clusters.tsv"),
                        preprocessing_artifact_sha256=c.sha256(artifact_dir / "artifact.json"),
                        data_sha256=c.sha256(artifact_dir / "data.tsv"), seed_bundle=bundle, phase=phase,
                        **c.policy_fields(policy))
        if phase == "main":
            settings["settings_sha256"] = panel["settings_sha256"]
        inp = f"/inputs/{artifact_dir.name}"
        command = ["phyclone", "run", "-i", f"{inp}/data.tsv", "-c", f"{inp}/clusters.tsv", "-o", "/out/trace.h5", "--seed", str(seed)]
        for key in ("burnin", "num_iters", "num_chains", "thin", "density", "precision", "grid_size", "num_particles",
                    "proposal", "num_samples_data_point", "num_samples_prune_regraph", "concentration_value",
                    "subtree_update_prob", "resample_threshold", "high_loss_prob", "outlier_prob"):
            command += ["--" + key.replace("_", "-"), str(settings[key])]
        command += ["--concentration-update" if settings["concentration_update"] else "--no-concentration-update"]
        if settings["assign_loss_prob"]:
            command += ["--assign-loss-prob"]
        output = execute(panel, phase, run_id + "-inference", [artifact_dir], command, settings, seed, variant["num_chains"])
        summary_command = ["sh", "-c",
            'phyclone map -i "$1" -t /out/map.nwk -o /out/map.tsv -s /out/map_sample_prevalence.tsv && '
            'phyclone consensus -i "$1" -t /out/consensus.nwk -o /out/consensus.tsv -s /out/consensus_sample_prevalence.tsv && '
            'phyclone topology-report -i "$1" -o /out/TOPOLOGY_TABLE.tsv -t /out/SAMPLED_TOPOLOGIES.tar.gz && '
            'python /inputs/phyclone_trace.py --trace "$1" --data "$2" --clusters "$3" --output /out/trace_validation.json '
            '--chains "$4" --num-iters "$5" --thin "$6" --seed "$7"', "summarize",
            "/inputs/out/trace.h5", f"{inp}/data.tsv", f"{inp}/clusters.tsv", str(variant["num_chains"]),
            str(variant["num_iters"]), str(settings["thin"]), str(seed)]
        summary_output = execute(panel, phase, run_id + "-summaries", [output, artifact_dir, input_root / "scripts/phyclone_trace.py"],
                                 summary_command, settings, None, 1, stage="extraction")
        result["native_summary"] = native.summarize(summary_output, metadata["universe"]["mutations"], assignments,
            dropped, run_id, mode, result_dir / "pairs", input_policy=policy, artifacts=(metadata, artifact))
        result["failure_class"] = result["native_summary"]["failure_class"]
        result["preprocessing_artifact_sha256"] = settings["preprocessing_artifact_sha256"]
        result["execution_records"] = [f"runs/{run_id}-{stage}/execution.json" for stage in ("inference", "summaries")]
    except (CaseFailure, native.NativeOutputError, prep.PreprocessingError, OSError, KeyError, ValueError) as exc:
        result["failure_class"] = getattr(exc, "classification", getattr(exc, "failure_class", "preprocessing_failure"))
        result["failure_detail"] = str(exc)
        # Failed cases retain every universe pair in the denominator.
        if metadata is None:
            result["failure_coverage"] = None
            result["universe_unavailable"] = True
        else:
            pairs_dir = result_dir / "pairs"
            pairs_dir.mkdir(exist_ok=True)
            result["failure_coverage"] = c.write_pairs(pairs_dir / "failed.tsv.gz",
                c.pair_rows(metadata["universe"]["mutations"], [], clusters=assignments, excluded=dropped, run_id=run_id,
                            mode=mode, identity="run_failed", denominator=1), input_policy=policy, artifacts=(metadata,))
    result["execution_records"] = [f"runs/{run_id}-{stage}/execution.json" for stage in ("inference", "summaries")
                                    if (input_root / "runs" / f"{run_id}-{stage}" / "execution.json").exists()]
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
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("phase", choices=("validation", "pilot", "amendment", "main"))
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
        return evaluation_panels.runner_main("phyclone", args, parser)
    if args.input_policy is None:
        args.input_policy = "v2" if args.phase == "pilot" else "v1"
    if args.input_policy == "v2" and args.phase != "pilot":
        parser.error("use input_policy_panel.py run for v2 requalification")
    if args.phase == "amendment":
        import amendments_panel
        selection = [value for case in (args.case or []) for value in ("--case", case)]
        if args.mode:
            selection += ["--mode", args.mode]
        return amendments_panel.main(["run", "--tool", "phyclone", *selection])
    if args.phase == "pilot" and args.input_policy == "v2":
        import input_policy_panel
        try:
            panel = input_policy_panel.load_pilot("phyclone", ROOT, args.case, args.mode)
        except (OSError, ValueError, KeyError) as exc:
            parser.exit(2, f"v2 pilot input preflight failed: {exc}\n")
    else:
        panel = json.loads((ROOT / "manifests/phyclone_panel.json").read_text())
        phyclone_panel.check(panel, ROOT)
    if args.phase == "pilot" and not native_host():
        print("Native x86-64 Linux pilot gate is open: this host cannot supply capacity/settings evidence.")
        return 2
    entries = list(panel["cases"])
    if args.phase == "validation":
        entries.append({"panel_id": "D3-selected", "preprocessing_modes": ["estimated-pyclone-vi"]})
    if args.case:
        known = {entry["panel_id"] for entry in entries}
        if set(args.case) - known:
            parser.error("unknown panel case")
        entries = [entry for entry in entries if entry["panel_id"] in args.case]
    results = []
    if args.phase == "validation":
        for entry in entries:
            for mode in entry["preprocessing_modes"]:
                if args.mode and args.mode != mode:
                    continue
                results.append(run_case(panel, entry, mode, panel["validation_variant"]))
            if entry.get("naive_check") and not args.mode:
                results.append(run_case(panel, entry, "estimated-pyclone-vi", panel["validation_variant"], naive=True))
    else:
        for entry in entries:
            if (entry["panel_id"] not in panel["pilot_variants"]["cases"]
                    or args.mode not in (None, "estimated-pyclone-vi")):
                continue
            bundles = [b for b in panel["pilot_variants"]["seed_bundles"]
                       if not args.seed_bundle or b in args.seed_bundle]
            for bundle, chains, effort in itertools.product(bundles,
                    panel["pilot_variants"]["num_chains"], panel["pilot_variants"]["iterations"]):
                results.append(run_case(panel, entry, "estimated-pyclone-vi",
                    {"seed_bundle": bundle, "num_chains": chains, "burnin": effort["burnin"], "num_iters": effort["num_iters"]}, phase="pilot"))
    policy_suffix = "_input_policy_v2" if args.input_policy == "v2" else ""
    destination = ROOT / "runs" / f"phyclone_{args.phase}{policy_suffix}_results.json"
    destination.write_text(json.dumps(results, indent=2) + "\n")
    return int(any(result["failure_class"] for result in results))


if __name__ == "__main__":
    sys.exit(main())
