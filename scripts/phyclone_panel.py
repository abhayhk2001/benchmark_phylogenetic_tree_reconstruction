#!/usr/bin/env python3
"""Create/check the prespecified PhyClone panel using identifiers and input metadata.

  python3 -I scripts/phyclone_panel.py create
  python3 -I scripts/phyclone_panel.py check

Never reads archived results, pass/fail status, truth, or reconstruction accuracy.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UNITS = {
    "Pairtree": ("primary-clean", "pearsim/pairtree"),
    "CONIPHER_No-Noise": ("primary-clean", "conipher-clean"),
    "CONIPHER_Noise": ("model-violation", "conipher-noise"),
    "Copy_Number_Error": ("model-violation", "copy-number-error"),
    "FS-CRP_Loss": ("model-violation", "mutation-loss"),
}
MODES = ["estimated-pyclone-vi", "synthetic-oracle", "archived-hgsoc-study", "clustervars-sensitivity"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def table(path: Path) -> list[dict]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def selected_cases(root: Path) -> list[tuple[dict, str]]:
    # Deliberately discard archived_status before applying any selection rule.
    d1 = [{k: row[k] for k in ("collection", "unit", "case", "K", "S")}
          for row in table(root / "reports/inventory_D1.tsv")]
    chosen = []
    for unit in UNITS:
        candidates = [row for row in d1 if row["unit"] == unit]
        if not candidates:
            raise ValueError(f"missing D1 unit: {unit}")
        chosen.append((min(candidates, key=lambda row: row["case"]), "validation"))
    hard = [row for row in d1 if row["unit"] == "Pairtree" and row["K"] == "30" and row["S"] == "10"]
    if not hard:
        raise ValueError("no K=30, S=10 Pearsim hard case; do not substitute an easier case")
    chosen.append((min(hard, key=lambda row: row["case"]), "hard-case"))
    d2 = [{k: row[k] for k in ("collection", "unit", "case", "patient", "configuration")}
          for row in table(root / "reports/inventory_D2.tsv")]
    expected = {f"p{patient}_{config}" for patient in (2, 3, 9) for config in ("wgs", "wgs_t")}
    if len(d2) != 6 or {row["unit"] for row in d2} != expected:
        raise ValueError("D2 must contain exactly six configurations nested in patients 2, 3, 9")
    for row in d2:
        if row["patient"] != row["unit"].split("_")[0][1:]:
            raise ValueError(f"D2 patient/configuration mismatch: {row['unit']}")
    chosen += [(row, "validation") for row in sorted(d2, key=lambda row: row["unit"])]
    return chosen


def source_files(root: Path, case: dict, inventory: list[dict]) -> list[dict]:
    files = []
    for row in inventory:
        if row["unit"] != case["unit"] or row["case"] != case["case"]:
            continue
        if row["role"] not in {"program_input", "archived_cluster", "study_cluster"}:
            continue
        rel = Path(row["relative_path"])
        if rel.is_absolute() or ".." in rel.parts or "program_outputs" in rel.parts or "ground_truth" in rel.parts:
            raise ValueError(f"invalid input inventory path: {rel}")
        path = root / "data/extracted" / case["collection"] / rel
        if path.stat().st_size != int(row["bytes"]):
            raise ValueError(f"inventory size mismatch: {rel}")
        files.append({"relative_path": rel.as_posix(), "role": row["role"], "method": row["method"],
                      "bytes": path.stat().st_size, "sha256": sha256(path)})
    if not files:
        raise ValueError(f"no input files for {case['unit']}/{case['case']}")
    return sorted(files, key=lambda row: row["relative_path"])


def samples(root: Path, case: dict, files: list[dict]) -> list[str]:
    native = [row for row in files if row["method"] == "phyclone_outliers"
              and Path(row["relative_path"]).name == "data.tsv"]
    if len(native) != 1:
        raise ValueError(f"expected one PhyClone observation input for {case['case']}")
    path = root / "data/extracted" / case["collection"] / native[0]["relative_path"]
    seen = dict()
    with path.open(newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            sample = row["sample_id"]
            if not sample:
                raise ValueError(f"empty sample identifier: {case['case']}")
            seen[sample] = None
    if not seen:
        raise ValueError(f"no samples: {case['case']}")
    return list(seen)


def build_cases(root: Path) -> list[dict]:
    inventories = {coll: table(root / f"reports/inventory_{coll}_files.tsv") for coll in ("D1", "D2")}
    cases = []
    for metadata, role in selected_cases(root):
        files = source_files(root, metadata, inventories[metadata["collection"]])
        source_samples = samples(root, metadata, files)
        subset = source_samples[:8] if role == "hard-case" else source_samples
        if role == "hard-case" and len(source_samples) != 10:
            raise ValueError("hard case does not have ten source samples")
        panel_id = f"{metadata['collection']}-{metadata['unit']}-{metadata['case']}"
        if role == "hard-case":
            panel_id += "-first8"
        entry = {"panel_id": panel_id, **metadata, "role": role, "selected_samples": subset,
                 "source_samples": source_samples, "sample_order": "first occurrence in archived input",
                 "source_files": files}
        if metadata["collection"] == "D1":
            entry["family_type"], entry["stratum"] = UNITS[metadata["unit"]]
            entry["preprocessing_modes"] = [MODES[0], MODES[1]]
            if metadata["unit"] == "FS-CRP_Loss":
                entry["origin"] = "PhyClone FS-CRP; report separately from primary families"
                entry["naive_check"] = True
            if metadata["unit"] == "CONIPHER_Noise":
                entry["inventory_discrepancy"] = "Inventory says family_type=primary; protocol 5.2 classifies noise as model violation. Inventory remains unchanged."
            if metadata["unit"] == "CONIPHER_No-Noise":
                entry["preprocessing_modes"].append(MODES[3])
        else:
            entry.update(family_type="clinical", stratum="hgsoc", preprocessing_modes=[MODES[0], MODES[2]])
        cases.append(entry)
    return cases


def d3_source_files(root: Path) -> list[dict]:
    files = []
    for row in table(root / "reports/acquisition_inventory.tsv"):
        if row["collection"] != "D3" or not row["role"].startswith(("observation:", "metadata:")):
            continue
        rel = Path(row["local_path"])
        if rel.is_absolute() or ".." in rel.parts or rel.parts[:3] != ("data", "raw", "D3"):
            raise ValueError("D3 source must be under data/raw/D3")
        path = root / rel
        digest = sha256(path)
        if digest != row["sha256"]:
            raise ValueError("D3 input differs from verified acquisition hash")
        files.append({"local_path": rel.as_posix(), "role": row["role"],
                      "bytes": path.stat().st_size, "sha256": digest})
    if not files:
        raise ValueError("D3 observation and metadata acquisition entries missing")
    return sorted(files, key=lambda row: row["local_path"])


def build(root: Path) -> dict:
    cases = build_cases(root)
    return {
        "schema_version": 1,
        "selection_rules": {
            "D1": "First case by lexicographic case identifier in each of the five archive units; all samples.",
            "D2": "All six configurations nested in patients 2, 3, 9; all samples; summarize three patients.",
            "hard-case": "First lexicographic Pairtree case with K=30 and S=10; first eight samples in archived-input order.",
            "selection_inputs": "Case identifiers, unit, K, S, sample identifiers only; no archived status, outputs, truth, or accuracy.",
            "changes_after_results": "Require an explicit recorded reason; never silently regenerate the panel.",
        },
        "cases": cases,
        "d3_source_files": d3_source_files(root),
        "d3_selection": {
            "rule": "First tumour by lexicographic identifier with at least four eligible regions; include all eligible regions in sorted identifier order.",
            "minimum_regions": 4,
            "minimum_depth": 1,
            "minimum_eligible_fraction": 0.5,
            "minimum_fraction_comparison": "strictly greater than",
            "supported_chromosomes": list(range(1, 23)),
            "copy_number": "Unique overlapping segment, integer major_cn >= minor_cn >= 0, major_cn > 0, normal_cn=2.",
            "purity": "Exactly one finite SCNA ACF per normalized sample identifier; 0 < ACF <= 1.",
            "counts": "Raw integer var_count and depth; 0 <= var_count <= depth; depth >= minimum_depth.",
            "eligible_region": "More than half of tumour loci have supported observations passing counts, purity, and CN criteria; retain explicit missing observations for other loci.",
            "joins": "Fail on normalized-ID collisions or multiple matching SCNA segments; no rounding or zero imputation.",
            "resolved_identifiers": "data/canonical/D3-selection.json (git-ignored); never reports/ or manifests/.",
            "preprocessing_modes": [MODES[0]],
        },
        "preprocessing_modes": MODES,
        "seed_bundles": [{"bundle": i, "phyclone": 1000 + i, "pyclone_vi": 2000 + i,
                          "clustervars": 3000 + i, "subsampling": 4000 + i, "bootstrap": 5000 + i}
                         for i in range(1, 6)],
        "phyclone_settings": {
            "source": "envs/src/PhyClone/phyclone/cli.py and data/pyclone.py at pinned commit 27383246c1aff7b1d62c02662017bd61bfdfbc33",
            "density": "beta-binomial", "precision": 400, "error_rate": 0.001, "grid_size": 101,
            "num_particles": 100, "thin": 1, "proposal": "semi-adapted",
            "num_samples_data_point": 1, "num_samples_prune_regraph": 1,
            "concentration_update": True, "concentration_value": 1.0, "subtree_update_prob": 0.0,
            "resample_threshold": 0.5, "high_loss_prob": 0.4,
            "cluster_file_required": True,
            "outlier_configuration": {"status": "pending-task-3.1-cross-check", "primary": "outlier/loss modelling; flag form frozen after input cross-check", "oracle": "observation-derived prevalence or labelled global outlier probability; never true frequencies", "naive": "--outlier-prob 0; labelled FS-CRP check only"},
        },
        "validation_variant": {"burnin": 100, "num_iters": 500, "num_chains": 1, "seed_bundle": 1,
                               "purpose": "Correctness only; cannot recommend inference settings."},
        "pilot_variants": {
            "cases": [next(case["panel_id"] for case in cases if case["unit"] == "CONIPHER_No-Noise"),
                      next(case["panel_id"] for case in cases if case["role"] == "hard-case")],
            "seed_bundles": [1, 2, 3, 4, 5], "num_chains": [1, 4],
            "iterations": [{"label": "default", "burnin": 1000, "num_iters": 10000},
                           {"label": "increased", "burnin": 2000, "num_iters": 20000}],
            "cpu_allocation": "cpus=num_chains; numerical libraries single-threaded",
            "host_gate": "Native x86-64 Linux with emulated=false; emulation provides correctness evidence only.",
        },
        "budget": {"validation_cpu_hours": 2, "pilot_cpu_hours": 48,
                   "validation_safety_limit_seconds": 300, "pilot_safety_limit_seconds": 3600,
                   "memory": "6g", "accounting": "Reserve declared cpus times safety limit before each job; retain timeout/failure evidence; stop when budget cannot fund the next job."},
        "provisional_full_benchmark": {"B": 100, "tumours_per_cell": "20–30", "freeze": False},
    }


def check(manifest: dict, root: Path) -> None:
    if manifest.get("schema_version") != 1:
        raise ValueError("unsupported panel schema")
    if manifest.get("cases") != build_cases(root):
        raise ValueError("panel cases, selection, sample subsets, input inventory entries, or input hashes differ")
    if manifest.get("d3_source_files") != d3_source_files(root):
        raise ValueError("D3 input inventory entries or hashes differ")
    if len(manifest.get("seed_bundles", [])) != 5:
        raise ValueError("five seed bundles are required")
    for key in ("phyclone", "pyclone_vi", "clustervars", "subsampling", "bootstrap"):
        seeds = [bundle[key] for bundle in manifest["seed_bundles"]]
        if len(set(seeds)) != 5 or any(type(seed) is not int or seed < 0 for seed in seeds):
            raise ValueError(f"five distinct nonnegative integer seeds required for {key}")
    if manifest.get("pilot_variants", {}).get("num_chains") != [1, 4]:
        raise ValueError("pilot must compare one and four chains")
    case_ids = {case["panel_id"] for case in manifest["cases"]}
    if any(case not in case_ids for case in manifest["pilot_variants"].get("cases", [])):
        raise ValueError("pilot references a case outside the panel")
    d3 = manifest.get("d3_selection", {})
    if d3.get("minimum_regions", 0) < 4 or d3.get("minimum_depth", 0) < 1:
        raise ValueError("invalid D3 QC limits")
    if not str(d3.get("resolved_identifiers", "")).startswith("data/"):
        raise ValueError("D3 identifiers must stay under git-ignored data/")
    if any(value <= 0 for key, value in manifest.get("budget", {}).items() if key.endswith(("hours", "seconds"))):
        raise ValueError("budgets and safety limits must be positive")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("create", "check"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    path = args.manifest or args.root / "manifests/phyclone_panel.json"
    try:
        if args.action == "create":
            if path.exists():
                raise ValueError(f"{path} exists; do not silently overwrite a prespecified panel")
            manifest = build(args.root)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(manifest, indent=2) + "\n")
        else:
            manifest = json.loads(path.read_text())
            check(manifest, args.root)
    except (OSError, ValueError, KeyError) as exc:
        print(f"panel {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"panel {args.action} OK: {len(manifest['cases'])} D1/D2 entries; D3 resolves locally")
    return 0


if __name__ == "__main__":
    sys.exit(main())
