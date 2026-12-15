#!/usr/bin/env python3
"""Freeze and requalify the primary input policy alongside the historical panels."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import fcntl
import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import amendments_panel
import canonical as c
from run_in_env import daemonless_backend

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = Path("manifests/input_policy_v2.json")
PHASE = "input-policy-v2"
TOOLS = amendments_panel.TOOLS
TOOL_PANELS = {"pairtree": "pairtree_orchard", "orchard": "pairtree_orchard"}
SOURCE_PANELS = tuple(Path(f"manifests/{name}_panel.json") for name in amendments_panel.SOURCE_PANELS)
AMENDMENT_PANEL = Path("manifests/qualification_amendments.json")
CAPS = {"inference_seconds": 900, "extraction_seconds": 300, "memory": "6g", "cpus": 1}
BOOTSTRAP = {"resamples": 2000, "seed": 5001}
SENSITIVITIES = {"cn_policy": "exclude_fractional", "estimator": "one_copy"}
CASE_FILES = ("metadata.json", "observations.jsonl", "evaluation/evaluation.json")
PARTITION_FILES = ("clusters.tsv", "exclusions.json")
EXPORTS = {"phyclone": (Path("bundle-1"), ("data.tsv", "clusters.tsv")),
           "conipher": (Path("conipher"), ("input.tsv",)),
           "pairtree": (Path("bundle-1/morris"), ("inputs.ssm", "inputs.params.json")),
           "orchard": (Path("bundle-1/morris"), ("inputs.ssm", "inputs.params.json")),
           "fastbe": (Path("bundle-1/fastbe"), ("matrix.txt",))}
RESULTS = Path("runs/input-policy-v2/results.json")


def read_json(path):
    return json.loads(path.read_text())


def frozen_panel(tool, root):
    return read_json(root / f"manifests/{TOOL_PANELS.get(tool, tool)}_panel.json")


def source_hashes(root):
    return {str(path): c.sha256(root / path) for path in (*SOURCE_PANELS, AMENDMENT_PANEL)}


def catalog(root):
    """Use the common frozen case identities, plus the declared amendment cases."""
    primary = frozen_panel("phyclone", root)
    amendment = read_json(root / AMENDMENT_PANEL)
    entries = {entry["panel_id"]: entry for entry in (*amendment["cases"], *primary["cases"])}
    if any(not case_id.startswith(("D1-", "D2-")) for case_id in entries):
        raise ValueError("restricted or unrecognized case identity in source panels")
    return entries, amendment


def pilot_cases(tool, panel):
    variants = panel["pilot_variants"]
    if tool == "phyclone":
        return {(case, "estimated-pyclone-vi") for case in variants["cases"]}
    if tool in TOOL_PANELS:
        variants = variants[tool]
    return {(job["case_id"], job["mode"]) for job in variants}


def jobs_for(cases, amendment, root):
    outcomes = {}
    for tool in TOOLS:
        panel = frozen_panel(tool, root)
        mandated = {(job["case_id"], job["mode"]) for job in amendment["outcomes"][tool]
                    if job["case_id"].startswith(("D1-CONIPHER_Noise-", "D1-Copy_Number_Error-"))}
        jobs = []
        for row in cases:
            case, mode = row["case_id"], row["mode"]
            if not any(row["changes"]["tool_inputs"].values()) and (case, mode) not in mandated:
                continue
            job = {"case_id": case, "mode": mode, "bundle": 1, "phase": PHASE, "label": PHASE,
                   "same_seed_repeat": False, "repeat": 1}
            if tool == "phyclone":
                job["settings"] = panel["validation_variant"]
            elif tool == "conipher":
                job.update(n_clusters_to_move=5, path="primary", settings=panel["conipher_settings"])
            else:
                job["settings"] = panel["tool_settings"][tool] if tool in TOOL_PANELS else panel["tool_settings"]
            jobs.append(job)
        outcomes[tool] = jobs
    return outcomes


def effective_panel(manifest, tool, root):
    entries, _ = catalog(root)
    panel = frozen_panel(tool, root)
    existing = {entry["panel_id"] for entry in panel["cases"]}
    panel["cases"] += [entry for key, entry in entries.items() if key not in existing]
    jobs = manifest["outcomes"][tool]
    if tool in TOOL_PANELS:
        panel["validation_outcomes"][tool] = jobs
        budget = panel["budget"][tool]
    else:
        panel["validation_outcomes"] = jobs
        budget = panel["budget"]
    budget.update({f"{PHASE}_inference_seconds": CAPS["inference_seconds"],
                   f"{PHASE}_extraction_seconds": CAPS["extraction_seconds"],
                   f"{PHASE}_cpu_hours": len(jobs) * (CAPS["inference_seconds"] + CAPS["extraction_seconds"]) / 3600})
    panel["input_policy"] = "v2"
    panel["v2_cases"] = {(row["case_id"], row["mode"]): row for row in manifest["cases"]}
    panel["shared_partitions"] = [
        {"case_id": row["case_id"], "mode": row["mode"], "status": "prepared",
         "artifact_sha256": row["partition_hashes"]["artifact.json"]}
        for row in manifest["cases"] if "artifact.json" in row["partition_hashes"]
    ]
    return panel


def hashes(directory, names):
    return {name: c.sha256(directory / name) for name in names}


def existing_hashes(directory, names):
    return {name: c.sha256(directory / name) for name in names if (directory / name).is_file()}


def prepare_case(entry, root, panel):
    import conipher_adapter
    import derived_inputs
    import fastbe_adapter
    import load_cases
    import morris_adapter
    import phyclone_preprocess
    from run_phyclone import verify_artifact

    case = entry["panel_id"]
    previous_case = root / c.policy_root("canonical", "v1") / case
    case_dir = root / c.policy_root("canonical", "v2") / case
    if not case_dir.exists():
        with tempfile.TemporaryDirectory(dir=case_dir.parent) as temporary:
            staged = Path(temporary) / case
            c.write_case(staged, *load_cases.load_entry(entry, root, cn_policy="nearest_integer"))
            staged.rename(case_dir)
    c.require_policy("v2", read_json(case_dir / "metadata.json"))
    canonical_hashes = hashes(case_dir, CASE_FILES)
    projected = canonical_hashes["observations.jsonl"] != c.sha256(previous_case / "observations.jsonl")
    frequency = derived_inputs.prepare(case_dir, root=root, input_policy="v2")
    frequency_hashes = hashes(frequency, ("artifact.json", "frequencies.tsv"))
    rows = []
    for mode in entry["preprocessing_modes"]:
        old = root / c.policy_root("derived", "v1") / case / mode
        new = root / c.policy_root("derived", "v2") / case / mode
        shared = new / "bundle-1"
        if not (shared / "artifact.json").is_file():
            phyclone_preprocess.prepare(case_dir, mode, panel, root=root, input_policy="v2")
        partition = verify_artifact(shared, case_dir, mode)
        partition_hashes = hashes(shared, ("artifact.json", *partition["files"]))
        partition_changed = (hashes(shared, PARTITION_FILES)
                             != existing_hashes(old / "bundle-1", PARTITION_FILES))
        declaration = {"case_id": case, "mode": mode, "status": "prepared",
                       "artifact_sha256": partition_hashes["artifact.json"]}
        # Dry-run every exporter against the actual bundle. No inference is run here.
        for tool, adapter in (("conipher", conipher_adapter), ("pairtree", morris_adapter), ("fastbe", fastbe_adapter)):
            export_panel = frozen_panel(tool, root)
            if case not in {entry["panel_id"] for entry in export_panel["cases"]}:
                export_panel["cases"].append(entry)
            export_panel["shared_partitions"] = [declaration]
            adapter.prepare(case_dir, mode, export_panel, root=root, input_policy="v2")
        tool_inputs, tool_changes = {}, {}
        for tool, (relative, native_files) in EXPORTS.items():
            path = new / relative
            artifact = read_json(path / "artifact.json")
            c.require_policy("v2", artifact)
            tool_inputs[tool] = hashes(path, ("artifact.json", *artifact["files"]))
            native_hashes = {name: tool_inputs[tool][name] for name in native_files}
            tool_changes[tool] = native_hashes != existing_hashes(old / relative, native_files)
        rows.append({"case_id": case, "mode": mode, "canonical_hashes": canonical_hashes,
                     "frequency_hashes": frequency_hashes, "partition_hashes": partition_hashes,
                     "tool_inputs": tool_inputs, "changes": {"canonical": projected,
                        "partition": partition_changed, "tool_inputs": tool_changes}})
    return rows


def build(root=ROOT):
    root = Path(root)
    entries, amendment = catalog(root)
    source = source_hashes(root)
    prep_panel = frozen_panel("phyclone", root)
    known = {entry["panel_id"] for entry in prep_panel["cases"]}
    prep_panel["cases"] += [entry for key, entry in entries.items() if key not in known]
    prep_panel["input_policy"] = "v2"
    new_cluster_modes = ("estimated-pyclone-vi", "clustervars-sensitivity")
    prep_panel["budget"].update({f"{PHASE}-preprocessing_seconds": CAPS["inference_seconds"],
        f"{PHASE}-preprocessing_cpu_hours": sum(mode in new_cluster_modes for entry in entries.values()
            for mode in entry["preprocessing_modes"]) * CAPS["inference_seconds"] / 3600})
    (root / c.policy_root("canonical", "v2")).mkdir(parents=True, exist_ok=True)
    cases = []
    for case_id in sorted(entries):
        print(f"Preparing policy v2 inputs for {case_id}", flush=True)
        cases.extend(prepare_case(entries[case_id], root, prep_panel))
    if source != source_hashes(root):
        raise ValueError("a frozen panel changed during preparation")
    supersession = {tool: [{"case_id": case, "mode": mode, "partition_bundle": 1}
        for case, mode in sorted(pilot_cases(tool, frozen_panel(tool, root)))] for tool in TOOLS}
    return {"schema_version": 1, "id": PHASE, "source_panel_hashes": source,
            "policy": c.policy_fields("v2"), "sensitivities": SENSITIVITIES, "caps": CAPS,
            "evaluation_bootstrap": BOOTSTRAP, "cases": cases, "outcomes": jobs_for(cases, amendment, root),
            "pilot_supersession": supersession}


def valid_hashes(value, required, *, exact=False):
    return (isinstance(value, dict) and set(required) <= set(value)
            and (not exact or set(value) == set(required))
            and all(Path(name).name == name or name in CASE_FILES for name in value)
            and all(isinstance(digest, str) and len(digest) == 64
                    and all(char in "0123456789abcdef" for char in digest) for digest in value.values()))


def check(manifest, root=ROOT):
    root = Path(root)
    if manifest.get("source_panel_hashes") != source_hashes(root):
        raise ValueError("frozen source panel hash changed")
    pinned = {"schema_version": 1, "id": PHASE, "policy": c.policy_fields("v2"), "sensitivities": SENSITIVITIES,
              "caps": CAPS, "evaluation_bootstrap": BOOTSTRAP}
    if any(manifest.get(name) != value for name, value in pinned.items()):
        raise ValueError("input policy manifest settings changed")
    entries, amendment = catalog(root)
    expected = [(case, mode) for case, entry in sorted(entries.items()) for mode in entry["preprocessing_modes"]]
    if [(row["case_id"], row["mode"]) for row in manifest["cases"]] != expected:
        raise ValueError("undeclared, restricted, missing or duplicate case/mode")
    for row in manifest["cases"]:
        if (not valid_hashes(row["canonical_hashes"], CASE_FILES, exact=True)
                or not valid_hashes(row["frequency_hashes"], ("artifact.json", "frequencies.tsv"), exact=True)
                or not valid_hashes(row["partition_hashes"], ("artifact.json", *PARTITION_FILES))
                or set(row["tool_inputs"]) != set(TOOLS)
                or any(not valid_hashes(row["tool_inputs"][tool], ("artifact.json", *EXPORTS[tool][1])) for tool in TOOLS)
                or row["tool_inputs"]["pairtree"] != row["tool_inputs"]["orchard"]
                or row["tool_inputs"]["phyclone"] != row["partition_hashes"]):
            raise ValueError("missing or malformed v2 artifact hash")
        changes = row["changes"]
        if (set(changes) != {"canonical", "partition", "tool_inputs"}
                or set(changes["tool_inputs"]) != set(TOOLS)
                or any(type(flag) is not bool for flag in
                       (changes["canonical"], changes["partition"], *changes["tool_inputs"].values()))
                or changes["tool_inputs"]["pairtree"] != changes["tool_inputs"]["orchard"]):
            raise ValueError("missing or malformed input change flags")
    if manifest["outcomes"] != jobs_for(manifest["cases"], amendment, root):
        raise ValueError("undeclared or changed v2 requalification outcome")
    pilots = {tool: [{"case_id": case, "mode": mode, "partition_bundle": 1}
              for case, mode in sorted(pilot_cases(tool, frozen_panel(tool, root)))] for tool in TOOLS}
    if manifest["pilot_supersession"] != pilots:
        raise ValueError("undeclared or changed native pilot job identity")


def load_effective(tool, root=ROOT):
    root = Path(root)
    manifest = read_json(root / MANIFEST)
    check(manifest, root)
    return effective_panel(manifest, tool, root)


def verify_inputs(panel, tool, case, mode, root=ROOT):
    root = Path(root)
    declaration = panel["v2_cases"].get((case, mode))
    if declaration is None:
        raise ValueError("undeclared v2 case/mode")
    canonical = root / c.policy_root("canonical", "v2") / case
    derived = root / c.policy_root("derived", "v2") / case / mode
    export = derived / EXPORTS[tool][0]
    shared = derived / "bundle-1"
    integrated = tool == "conipher" and mode == c.RECOMMENDED_MODE
    # Read the policy before hashes so a copied historical artifact fails explicitly.
    try:
        for path in (canonical / "metadata.json", *((shared / "artifact.json",) if not integrated else ()),
                     export / "artifact.json"):
            c.require_policy("v2", read_json(path))
        partition = declaration.get("partition_hashes")
        if not isinstance(partition, dict) or bool(partition) == integrated:
            raise ValueError("input policy mismatch: unexpected shared partition declaration")
        canonical_inputs = {name: digest for name, digest in declaration["canonical_hashes"].items()
                            if name != "evaluation/evaluation.json"}
        if (hashes(canonical, canonical_inputs) != canonical_inputs
                or hashes(shared, partition) != partition
                or hashes(export, declaration["tool_inputs"][tool]) != declaration["tool_inputs"][tool]):
            raise ValueError("input policy mismatch: v2 artifact hash differs from the manifest")
    except OSError as exc:
        raise ValueError("input policy mismatch: a declared v2 artifact is unavailable") from exc
    return export


def load_pilot(tool, root=ROOT, cases=(), mode=None):
    panel = load_effective(tool, root)
    declared = pilot_cases(tool, panel)
    selected = {(case, m) for case, m in declared if (not cases or case in cases) and (mode is None or mode == m)}
    if not selected or set(cases) - {case for case, _ in selected}:
        raise ValueError("undeclared v2 pilot case/mode")
    for case, m in sorted(selected):
        verify_inputs(panel, tool, case, m, root)
    return panel


def verify_artifacts(manifest, root=ROOT):
    root = Path(root)
    for tool in TOOLS:
        panel = effective_panel(manifest, tool, root)
        for case, mode in panel["v2_cases"]:
            verify_inputs(panel, tool, case, mode, root)
    checked = set()
    for row in manifest["cases"]:
        case, mode = row["case_id"], row["mode"]
        canonical = root / c.policy_root("canonical", "v2") / case
        derived = root / c.policy_root("derived", "v2") / case
        if case not in checked:
            if (hashes(derived / "frequency-inputs", row["frequency_hashes"]) != row["frequency_hashes"]
                    or hashes(canonical, row["canonical_hashes"]) != row["canonical_hashes"]):
                raise ValueError("v2 frequency or canonical artifact hash changed")
            checked.add(case)
        old = root / c.policy_root("derived", "v1") / case / mode
        old_case = root / c.policy_root("canonical", "v1") / case
        measured = {"canonical": c.sha256(old_case / "observations.jsonl") != row["canonical_hashes"]["observations.jsonl"],
                    "partition": existing_hashes(old / "bundle-1", PARTITION_FILES)
                        != {name: row["partition_hashes"][name] for name in PARTITION_FILES},
                    "tool_inputs": {tool: existing_hashes(old / path, names)
                        != {name: row["tool_inputs"][tool][name] for name in names}
                        for tool, (path, names) in EXPORTS.items()}}
        if measured != row["changes"]:
            raise ValueError("v2 change flags differ from byte comparison")


def load_results(root=ROOT):
    root = Path(root)
    path = root / RESULTS
    digest = c.sha256(root / MANIFEST)
    if not path.exists():
        return {"manifest_sha256": digest, "outcomes": {}}
    result = read_json(path)
    if result["manifest_sha256"] != digest:
        raise ValueError("requalification results are tied to a different manifest")
    return result


def run_job(tool, panel, job):
    runner = importlib.import_module(f"run_{tool}")
    if tool == "phyclone":
        entry = next(entry for entry in panel["cases"] if entry["panel_id"] == job["case_id"])
        return runner.run_case(panel, entry, job["mode"], job["settings"], phase=PHASE)
    return runner.run_case(panel, job, phase=PHASE)


def run(manifest, tools, root=ROOT, cases=(), mode=None, *, workers=1):
    root = Path(root)
    if root != ROOT:
        raise ValueError("native runner execution requires the current benchmark root")
    if workers < 1:
        raise ValueError("worker count must be positive")
    destination = root / RESULTS
    destination.parent.mkdir(parents=True, exist_ok=True)
    with (destination.parent / ".run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("a v2 requalification is already in progress") from exc
        return run_locked(manifest, tools, root, cases, mode, workers)


def run_locked(manifest, tools, root, cases, mode, workers):
    record = load_results(root)
    pending = []
    positions = {}
    for tool in tools:
        panel = effective_panel(manifest, tool, root)
        jobs = [job for job in manifest["outcomes"][tool] if (not cases or job["case_id"] in cases)
                and (mode is None or mode == job["mode"])]
        if not jobs or set(cases) - {job["case_id"] for job in jobs}:
            raise ValueError("undeclared v2 requalification case or mode")
        outcomes = record["outcomes"].setdefault(tool, [])
        completed = {(result["case_id"], result["preprocessing_mode"]) for result in outcomes}
        positions[tool] = {(job["case_id"], job["mode"]): index
                           for index, job in enumerate(manifest["outcomes"][tool])}
        for job in jobs:
            case, preprocessing = job["case_id"], job["mode"]
            verify_inputs(panel, tool, case, preprocessing, root)
            if (case, preprocessing) not in completed:
                pending.append((tool, panel, job))
    if not pending:
        return record
    pending.sort(key=lambda item: positions[item[0]][item[2]["case_id"], item[2]["mode"]])
    if not daemonless_backend():
        docker = subprocess.run(["docker", "info", "--format", "{{.Architecture}}"],
                                capture_output=True, text=True, check=False)
        if docker.returncode:
            raise ValueError("Docker is unavailable for v2 requalification")

    def save(tool, result):
        outcomes = record["outcomes"][tool]
        outcomes.append(result)
        outcomes.sort(key=lambda row: positions[tool][row["case_id"], row["preprocessing_mode"]])
        amendments_panel.write_record(root / RESULTS, record)

    if workers == 1:
        for tool, panel, job in pending:
            save(tool, run_job(tool, panel, job))
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            submitted = {executor.submit(run_job, tool, panel, job): tool for tool, panel, job in pending}
            for future in as_completed(submitted):
                save(submitted[future], future.result())
    return record


def reextract(manifest, tool, case, mode, root=ROOT):
    """Re-export validated Morris native output after an export defect, retaining the failed record."""
    root = Path(root)
    if tool not in TOOL_PANELS:
        raise ValueError("re-extraction is defined only for the Morris tools")
    with (root / RESULTS.parent / ".run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("a v2 requalification is already in progress") from exc
        record = load_results(root)
        outcomes = record["outcomes"].get(tool, [])
        index = next((i for i, row in enumerate(outcomes)
                      if (row["case_id"], row["preprocessing_mode"]) == (case, mode)), None)
        if index is None:
            raise ValueError("no recorded v2 outcome to re-extract")
        failed = outcomes[index]
        if (failed["failure_class"] != "preprocessing_failure"
                or failed["stage_outcomes"] != {"inference": "validated", "extraction": "validated"}):
            raise ValueError("only a preprocessing failure after validated native stages can be re-extracted")
        prepared = verify_inputs(effective_panel(manifest, tool, root), tool, case, mode, root)
        if failed["input_artifact_sha256"] != c.sha256(prepared / "artifact.json"):
            raise ValueError("input policy mismatch: the failed outcome used different inputs")
        run_id = failed["run_id"]
        result_dir = root / "runs" / run_id
        retained = result_dir / "result.failed.json"
        if retained.exists():
            raise ValueError("a failed record is already retained; refusing overwrite")
        native = read_json(root / "runs" / f"{run_id}-extraction/out/native.json")
        retained.write_text((result_dir / "result.json").read_text())
        import morris_adapter
        result = {key: value for key, value in failed.items() if key not in ("failure_detail", "failure_coverage")}
        result["native_summary"] = morris_adapter.export_pairs(root / c.policy_root("canonical", "v2") / case,
            prepared, native, result_dir / "pairs", run_id, tool=tool)
        result["failure_class"] = result["native_summary"].get("failure_class")
        result["reextraction"] = {"retained_failure": str(retained.relative_to(root)),
                                  "failure_detail": failed.get("failure_detail")}
        amendments_panel.write_record(result_dir / "result.json", result)
        record.setdefault("retained_failures", {}).setdefault(tool, []).append(failed)
        outcomes[index] = result
        amendments_panel.write_record(root / RESULTS, record)
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "prepare", "check", "run", "reextract", "report"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--tool", choices=TOOLS, action="append")
    parser.add_argument("--case", action="append", default=[])
    parser.add_argument("--mode", choices=c.MODES)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--verify-artifacts", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.action == "create":
            if (root / MANIFEST).exists():
                raise ValueError("manifest already frozen")
            manifest = build(root)
            check(manifest, root)
            verify_artifacts(manifest, root)
            amendments_panel.write_record(root / MANIFEST, manifest)
        else:
            manifest = read_json(root / MANIFEST)
            check(manifest, root)
            if args.action == "prepare":
                if build(root) != manifest:
                    raise ValueError("regenerated inputs differ from the frozen v2 manifest")
                verify_artifacts(manifest, root)
            elif args.verify_artifacts:
                verify_artifacts(manifest, root)
            if args.action == "run":
                run(manifest, args.tool or TOOLS, root, args.case, args.mode, workers=args.workers)
            if args.action == "reextract":
                if len(args.tool or ()) != 1 or len(args.case) != 1 or args.mode is None:
                    raise ValueError("re-extraction needs exactly one --tool, --case and --mode")
                print(reextract(manifest, args.tool[0], args.case[0], args.mode, root)["failure_class"] or "validated")
            if args.action == "report":
                import input_policy_report
                output = root / "reports/input_policy_amendment.md"
                output.write_text(input_policy_report.render(manifest, load_results(root)["outcomes"], root))
    except (OSError, ValueError, KeyError) as exc:
        print(f"{PHASE} {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"{PHASE} {args.action} OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
