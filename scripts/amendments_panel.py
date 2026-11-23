#!/usr/bin/env python3
"""Freeze, check, prepare and execute additive qualification amendments.

  python3 -I scripts/amendments_panel.py create
  python3 -I scripts/amendments_panel.py check
  python3 -I scripts/amendments_panel.py run --tool phyclone
"""
from __future__ import annotations

import argparse
import copy
from decimal import Decimal
import importlib
import json
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phyclone_panel as source

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ("phyclone", "conipher", "pairtree", "orchard", "fastbe")
SOURCE_PANELS = ("phyclone", "conipher", "pairtree_orchard", "fastbe")
MODES = ("estimated-pyclone-vi", "synthetic-oracle")
LEVEL_PATTERNS = {"FS-CRP_Loss": r"loss_prop_([0-9]+(?:\.[0-9]+)?)_run[0-9]+",
                  "Copy_Number_Error": r"LTXSIM[0-9]+_error_([0-9]+(?:\.[0-9]+)?)"}


def positive_selections(inventory):
    """Only case identity and its encoded perturbation enter selection."""
    result = []
    for unit, pattern in LEVEL_PATTERNS.items():
        levels = {}
        for row in inventory:
            if row["unit"] != unit:
                continue
            match = re.fullmatch(pattern, row["case"])
            if not match:
                raise ValueError(f"unrecognized perturbation case: {unit}/{row['case']}")
            level = Decimal(match[1])
            levels.setdefault(level, []).append({key: row[key] for key in ("collection", "unit", "case", "K", "S")})
        positive = sorted(level for level in levels if level > 0)
        result.append({"unit": unit, "inventory_levels": [str(x.normalize()) for x in sorted(levels)],
            "positive_levels": [str(x.normalize()) for x in positive],
            "absent_levels": [str(x) for x in (Decimal("0.1"), Decimal("0.2")) if x not in levels],
            "selected": [{"level": str(level.normalize()), **min(levels[level], key=lambda row: row["case"])}
                         for level in positive]})
    return result


def additional_case(metadata, root):
    files = source.source_files(root, metadata, source.table(root / "reports/inventory_D1_files.tsv"))
    samples = source.samples(root, metadata, files)
    family, stratum = source.UNITS[metadata["unit"]]
    return {"panel_id": f"D1-{metadata['unit']}-{metadata['case']}",
        **{k: metadata[k] for k in ("collection", "unit", "case", "K", "S")},
        "role": "qualification-amendment", "selected_samples": samples, "source_samples": samples,
        "sample_order": "first occurrence in archived input", "source_files": files,
        "family_type": family, "stratum": stratum, "perturbation_level": metadata["level"],
        "preprocessing_modes": list(MODES)}


def build(root=ROOT):
    root = Path(root)
    paths = [root / f"manifests/{name}_panel.json" for name in SOURCE_PANELS]
    panels = {name: json.loads(path.read_text()) for name, path in zip(SOURCE_PANELS, paths)}
    frozen = panels["phyclone"]
    selections = positive_selections(source.table(root / "reports/inventory_D1.tsv"))
    extra = [additional_case(row, root) for selection in selections for row in selection["selected"]]
    noise = next(case for case in frozen["cases"] if case["unit"] == "CONIPHER_Noise")
    cap_cases = [next(case for case in frozen["cases"] if case["unit"] == "Pairtree" and case.get("K") == "100"),
                 next(case for case in frozen["cases"] if case["role"] == "hard-case")]
    cases = [copy.deepcopy(noise), *extra, *copy.deepcopy(cap_cases)]
    common = [{"case_id": noise["panel_id"], "mode": "synthetic-oracle", "reason": "oracle-truth-noise-exclusion"}]
    common += [{"case_id": case["panel_id"], "mode": mode, "reason": "positive-perturbation"}
               for case in extra for mode in MODES]
    outcomes = {}
    for tool in TOOLS:
        jobs = copy.deepcopy(common)
        if tool == "phyclone":
            jobs += [{"case_id": case["panel_id"], "mode": "synthetic-oracle", "reason": "harmonized-cap-rerun"}
                     for case in cap_cases]
        for job in jobs:
            job.update(bundle=1, phase="amendment", label="qualification-amendment", same_seed_repeat=False,
                       inference_seconds=900, extraction_seconds=300, expected_failure=None, repeat=1)
            job["amendment_id"] = f"{tool}-{job['reason']}-{job['case_id']}-{job['mode']}"
            if tool == "phyclone":
                job["settings"] = copy.deepcopy(frozen["validation_variant"])
            elif tool == "conipher":
                job.update(n_clusters_to_move=5, path="primary")
                job["settings"] = copy.deepcopy(panels[tool]["conipher_settings"])
            elif tool in ("pairtree", "orchard"):
                job["settings"] = copy.deepcopy(panels["pairtree_orchard"]["tool_settings"][tool])
            else:
                job["settings"] = copy.deepcopy(panels[tool]["tool_settings"])
        outcomes[tool] = jobs
    return {"schema_version": 1, "source_panels": [{"path": str(path.relative_to(root)), "sha256": source.sha256(path)} for path in paths],
        "inventory_sources": [{"path": f"reports/{name}", "sha256": source.sha256(root / "reports" / name)}
                              for name in ("inventory_D1.tsv", "inventory_D1_files.tsv")],
        "selection_rule": "First sorted case ID at every positive inventory level; no status, output, truth, or accuracy selection; missing expected levels are recorded without substitution.",
        "perturbations": selections, "cases": cases, "outcomes": outcomes,
        "caps": {"inference_seconds": 900, "extraction_seconds": 300, "memory": "6g", "cpus": 1},
        "budget": {"preprocessing_cpu_hours": 1,
                   "tools": {tool: len(jobs) / 3 for tool, jobs in outcomes.items()}},
        "records": "runs/qualification_amendments_results.json",
        "historical_records": "Original panel manifests and qualification records remain unchanged; amendments are reported separately.",
        "restricted_artifacts": "Canonical, derived and execution artifacts remain under ignored data/ and runs/; D3 is excluded from amendments."}


def check(manifest, root=ROOT):
    root = Path(root)
    for item in manifest.get("source_panels", []) + manifest.get("inventory_sources", []):
        path = Path(item["path"])
        if path.is_absolute() or ".." in path.parts or source.sha256(root / path) != item["sha256"]:
            raise ValueError("frozen panel or inventory hash changed; no amendment may start")
    if manifest != build(root):
        raise ValueError("amendment differs from declared cases, levels, settings, hashes, or jobs; D3 identifiers are forbidden")


def validate_request(manifest, tool, case_id, mode, bundle=1, settings=None):
    if tool not in TOOLS or type(bundle) is not int or bundle != 1:
        raise ValueError("undeclared tool or bundle")
    for job in manifest["outcomes"][tool]:
        if job["case_id"] == case_id and job["mode"] == mode and (settings is None or job["settings"] == settings):
            return job
    raise ValueError("undeclared amendment case, mode, or setting")


def effective_panel(manifest, tool, root=ROOT):
    """Adapt existing runner contracts without changing any frozen manifest."""
    root = Path(root)
    name = "pairtree_orchard" if tool in ("pairtree", "orchard") else tool
    panel = json.loads((root / f"manifests/{name}_panel.json").read_text())
    known = {case["panel_id"] for case in panel["cases"]}
    panel["cases"] += [copy.deepcopy(case) for case in manifest["cases"] if case["panel_id"] not in known]
    jobs = copy.deepcopy(manifest["outcomes"][tool])
    if tool in ("pairtree", "orchard"):
        panel["validation_outcomes"][tool] = jobs
    else:
        panel["validation_outcomes"] = jobs
    panel["amendment"] = {"manifest_sha256": source.sha256(root / "manifests/qualification_amendments.json"),
                           "tool": tool}
    budget = panel["budget"][tool] if tool in ("pairtree", "orchard") else panel["budget"]
    budget.update(amendment_inference_seconds=900, amendment_extraction_seconds=300,
                  amendment_safety_limit_seconds=900, amendment_cpu_hours=manifest["budget"]["tools"][tool])
    if tool == "phyclone":
        # Four new estimated partitions have their own capped preprocessing allowance.
        budget.update(amendment_preprocessing_seconds=900, amendment_preprocessing_cpu_hours=1)
    if "shared_partitions" in panel:
        from run_phyclone import verify_artifact
        for job in jobs:
            case_id, mode = job["case_id"], job["mode"]
            relative = f"data/derived/{case_id}/{mode}/bundle-1/artifact.json"
            path = root / relative
            declaration = {"case_id": case_id, "mode": mode, "partition_bundle": 1,
                "artifact_path": relative, "status": "preprocessing_failure", "artifact_sha256": None}
            if path.exists():
                artifact = verify_artifact(path.parent, root / "data/canonical" / case_id, mode)
                declaration.update(status="prepared", artifact_sha256=source.sha256(path),
                    clusters_sha256=artifact["files"]["clusters.tsv"]["sha256"])
            panel["shared_partitions"] = [row for row in panel["shared_partitions"] if (row["case_id"], row["mode"]) != (case_id, mode)]
            panel["shared_partitions"].append(declaration)
    return panel


def prepare(manifest, root=ROOT):
    import canonical as c
    import load_cases
    import phyclone_preprocess as prep
    from run_phyclone import verify_artifact
    root = Path(root)
    panel = json.loads((root / "manifests/phyclone_panel.json").read_text())
    known = {row["panel_id"] for row in panel["cases"]}
    panel["cases"] += [row for row in manifest["cases"] if row["panel_id"] not in known]
    panel["budget"].update(amendment_preprocessing_seconds=900, amendment_preprocessing_cpu_hours=1)
    panel["amendment"] = {"preprocessing": True}
    receipt = root / "runs/qualification_amendments_preprocessing.json"
    previous = json.loads(receipt.read_text()) if receipt.exists() else {}
    manifest_hash = source.sha256(root / "manifests/qualification_amendments.json")
    if previous and previous.get("manifest_sha256") != manifest_hash:
        raise ValueError("saved preprocessing refers to a different amendment manifest")
    failures = {(item["case_id"], item["mode"]): item for item in previous.get("partitions", [])
                if item.get("failure_class")}
    prepared = []
    for entry in manifest["cases"]:
        directory = root / "data/canonical" / entry["panel_id"]
        if not directory.exists():
            c.write_case(directory, *load_cases.load_entry(entry, root))
    for job in manifest["outcomes"]["phyclone"]:
        case_id, mode = job["case_id"], job["mode"]
        directory = root / "data/derived" / case_id / mode / "bundle-1"
        if (case_id, mode) in failures:
            prepared.append(failures[case_id, mode])
            continue
        if directory.exists() and not (directory / "artifact.json").exists():
            historical = root / "data/derived/historical-pre-amendment" / case_id / mode / "bundle-1"
            historical.parent.mkdir(parents=True, exist_ok=True)
            if historical.exists():
                raise ValueError("historical partial partition already retained; refusing overwrite")
            directory.rename(historical)
        item = {"case_id": case_id, "mode": mode, "artifact_sha256": None, "failure_class": None}
        try:
            if not directory.exists():
                prep.prepare(root / "data/canonical" / case_id, mode, panel, root=root)
            verify_artifact(directory, root / "data/canonical" / case_id, mode)
            item["artifact_sha256"] = source.sha256(directory / "artifact.json")
        except (OSError, ValueError, KeyError) as exc:
            item.update(failure_class=getattr(exc, "failure_class", "preprocessing_failure"),
                        failure_detail=str(exc))
        prepared.append(item)
        write_record(receipt, {"manifest_sha256": manifest_hash, "partitions": prepared})
    return prepared


def write_record(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")
        temporary = Path(stream.name)
    temporary.replace(path)


def merge_records(manifest, root=ROOT):
    """Rebuild the combined view from separate tool receipts."""
    root = Path(root)
    output = root / manifest["records"]
    digest = source.sha256(root / "manifests/qualification_amendments.json")
    record = json.loads(output.read_text()) if output.exists() else {"manifest_sha256": digest, "outcomes": {}}
    if record["manifest_sha256"] != digest:
        raise ValueError("saved amendment records refer to a different manifest")
    for tool in TOOLS:
        path = root / f"runs/qualification_amendments_{tool}_results.json"
        if path.exists():
            saved = json.loads(path.read_text())
            if saved["manifest_sha256"] != digest:
                raise ValueError("saved tool receipt refers to a different amendment manifest")
            by_id = {row["amendment_id"]: row for row in record["outcomes"].get(tool, [])}
            by_id.update({row["amendment_id"]: row for row in saved["outcomes"][tool]})
            record["outcomes"][tool] = list(by_id.values())
        # Existing runner result files also cover independent subsets of one tool.
        by_id = {row["amendment_id"]: row for row in record["outcomes"].get(tool, [])}
        for job in manifest["outcomes"][tool]:
            pattern = f"{tool}-{job['case_id']}-{job['mode']}-amendment-*/result.json"
            for result_path in (root / "runs").glob(pattern):
                try:
                    result = json.loads(result_path.read_text())
                except json.JSONDecodeError:
                    continue  # A concurrent runner has not finished writing its result yet.
                if (result.get("phase") != "amendment" or result.get("case_id") != job["case_id"]
                        or result.get("preprocessing_mode") != job["mode"]):
                    raise ValueError("saved runner result differs from amendment identity")
                result["amendment_id"] = job["amendment_id"]
                by_id[job["amendment_id"]] = result
        if by_id:
            record["outcomes"][tool] = list(by_id.values())
    write_record(output, record)
    return record


def run(manifest, tools, root=ROOT, case_ids=None, mode=None):
    root = Path(root)
    check(manifest, root)
    if not tools or set(tools) - set(TOOLS):
        raise ValueError("undeclared amendment tool")
    for tool in tools:
        declared = [job for job in manifest["outcomes"][tool] if not mode or job["mode"] == mode]
        if set(case_ids or []) - {job["case_id"] for job in declared}:
            raise ValueError("undeclared amendment case or mode")
    prepare(manifest, root)
    record = merge_records(manifest, root)
    for tool in tools:
        panel = effective_panel(manifest, tool, root)
        runner = importlib.import_module(f"run_{tool}")
        jobs = [job for job in manifest["outcomes"][tool] if (not case_ids or job["case_id"] in case_ids) and (not mode or job["mode"] == mode)]
        results = record["outcomes"].setdefault(tool, [])
        for job in jobs:
            validate_request(manifest, tool, job["case_id"], job["mode"], job["bundle"], job["settings"])
            if tool == "phyclone":
                entry = next(row for row in panel["cases"] if row["panel_id"] == job["case_id"])
                result = runner.run_case(panel, entry, job["mode"], job["settings"], phase="amendment")
            else:
                result = runner.run_case(panel, job, phase="amendment")
            result["amendment_id"] = job["amendment_id"]
            results[:] = [row for row in results if row["amendment_id"] != job["amendment_id"]]
            results.append(result)
            receipt = root / f"runs/qualification_amendments_{tool}_results.json"
            write_record(receipt, {"manifest_sha256": record["manifest_sha256"], "outcomes": {tool: results}})
            merge_records(manifest, root)
    return merge_records(manifest, root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "check", "prepare", "run"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--tool", choices=TOOLS, action="append")
    parser.add_argument("--case", action="append")
    parser.add_argument("--mode", choices=MODES)
    args = parser.parse_args(argv)
    path = args.manifest or args.root / "manifests/qualification_amendments.json"
    try:
        if args.action == "create":
            if path.exists():
                raise ValueError("manifest exists; retain the frozen amendment panel")
            manifest = build(args.root)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(manifest, indent=2) + "\n")
        else:
            manifest = json.loads(path.read_text())
            check(manifest, args.root)
            if args.action == "prepare":
                prepare(manifest, args.root)
            elif args.action == "run":
                run(manifest, args.tool or list(TOOLS), args.root, args.case, args.mode)
    except (OSError, ValueError, KeyError) as exc:
        print(f"qualification amendments {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"qualification amendments {args.action} OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
