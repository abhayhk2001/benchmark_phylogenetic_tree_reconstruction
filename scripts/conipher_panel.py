#!/usr/bin/env python3
"""Freeze/check CONIPHER's panel without regenerating the PhyClone selections.

  python3 -I scripts/conipher_panel.py create
  python3 -I scripts/conipher_panel.py check
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phyclone_panel as source_panel

ROOT = Path(__file__).resolve().parent.parent
PINNED_COMMIT = "192a29c4ab078223b91aae5baf67752b2e6ea5db"
SETTINGS = {
    "ccf_buffer": 10, "pval_cutoff": 0.01, "use_boot": True,
    "merge_clusters": True, "correct_cpn_clusters": True,
    "adjust_noisy_clusters": False, "adjust_noisy_clusters_prop": 0.05,
    "min_ccf": 0.01, "min_cluster_size": 5, "multi_trees": True,
    "n_clusters_to_move": 5,
}


def partition(root, case_id, mode):
    relative = f"data/derived/{case_id}/{mode}/bundle-1/artifact.json"
    path = root / relative
    result = {"case_id": case_id, "mode": mode, "partition_bundle": 1,
              "artifact_path": relative}
    if case_id == "D1-CONIPHER_Noise-LTXSIM001" and mode == "synthetic-oracle":
        if path.exists():
            raise ValueError("noise-oracle unexpectedly has a partition; review the frozen unsupported outcome")
        return {**result, "status": "unsupported_input", "artifact_sha256": None,
                "reason": "True biological partition is unavailable for 42 mutations; no partition imputed."}
    artifact = json.loads(path.read_text())
    if (artifact["case_id"] != case_id or artifact["preprocessing_mode"] != mode
            or artifact["seed_bundle"] != 1):
        raise ValueError("shared partition case/mode/bundle mismatch")
    for name, info in artifact["files"].items():
        if Path(name).name != name or source_panel.sha256(path.parent / name) != info["sha256"]:
            raise ValueError("shared partition file hash mismatch")
    return {**result, "status": "prepared", "artifact_sha256": source_panel.sha256(path),
            "clusters_sha256": artifact["files"]["clusters.tsv"]["sha256"]}


def build(root: Path = ROOT) -> dict:
    root = Path(root)
    source_path = root / "manifests/phyclone_panel.json"
    source = json.loads(source_path.read_text())
    source_panel.check(source, root)
    cases = copy.deepcopy(source["cases"])
    jobs = [{"case_id": case["panel_id"], "mode": mode, "bundle": 1,
             "n_clusters_to_move": 5, "path": "primary"}
            for case in cases for mode in case["preprocessing_modes"]]
    jobs.append({"case_id": "D3-selected", "mode": "estimated-pyclone-vi", "bundle": 1,
                 "n_clusters_to_move": 5, "path": "primary"})
    if len(jobs) != 26:
        raise ValueError("CONIPHER requires exactly 26 validation outcomes")
    pilot_cases = [next(c["panel_id"] for c in cases if c["unit"] == "CONIPHER_No-Noise"),
                   next(c["panel_id"] for c in cases if c["role"] == "hard-case")]
    pilot = [{"case_id": case_id, "mode": "estimated-pyclone-vi", "bundle": bundle,
              "n_clusters_to_move": effort, "path": "primary" if effort == 5 else "direct",
              "label": "default" if effort == 5 else "increased-effort", "same_seed_repeat": False}
             for case_id in pilot_cases for bundle in range(1, 6) for effort in (5, 10)]
    pilot.append({**pilot[0], "label": "same-seed-repeat", "same_seed_repeat": True})
    pins = json.loads((root / "envs/pins.json").read_text())
    image = json.loads((root / "envs/conipher/lock/image.json").read_text())
    if (pins["sources"]["CONIPHER"]["commit"] != PINNED_COMMIT
            or image["labels"]["org.opencontainers.image.revision"] != PINNED_COMMIT):
        raise ValueError("CONIPHER source/image differs from declared pinned commit")
    return {
        "schema_version": 1,
        "source_panel": {"path": "manifests/phyclone_panel.json",
                         "sha256": source_panel.sha256(source_path)},
        "cases": cases, "d3_selection": copy.deepcopy(source["d3_selection"]),
        "d3_source_files": copy.deepcopy(source["d3_source_files"]),
        "selection_rule": "Copied unchanged from the hashed PhyClone panel; D3 identifiers resolve only locally.",
        "shared_partitions": [partition(root, job["case_id"], job["mode"]) for job in jobs],
        "seed_bundles": [{"bundle": i, "conipher": 6000 + i, "partition_bundle": 1} for i in range(1, 6)],
        "conipher_settings": copy.deepcopy(SETTINGS),
        "execution_paths": {
            "primary": "set.seed(seed); conipher_treebuilding with explicit public defaults; implicit n_clusters_to_move=5.",
            "direct": "set.seed(seed); treebuilding_preprocess then treebuilding_run; explicit run.multi.trees and n_clusters_to_move.",
            "increased_effort_gate": "Admit limit 10 only after direct limit 5 matches primary trees, assignments, and merges at the same seed.",
        },
        "identity": {"tool_commit": PINNED_COMMIT, "image_id": image["image_id"], "image": image["tag"]},
        "validation_outcomes": jobs, "pilot_variants": pilot,
        "pilot_host_gate": "Native x86-64 Linux, emulated=false; emulated runs establish correctness only.",
        "budget": {"validation_cpu_hours": 8, "pilot_cpu_hours": 26,
                   "validation_inference_seconds": 900, "validation_extraction_seconds": 300,
                   "pilot_inference_seconds": 3600, "pilot_extraction_seconds": 600,
                   "cpus": 1, "memory": "6g", "threads": 1,
                   "accounting": "Reserve cpus times each declared cap before launch; retain failures and stop when the next job cannot be funded."},
        "provisional_full_benchmark": copy.deepcopy(source["provisional_full_benchmark"]),
    }


def check(manifest: dict, root: Path = ROOT) -> None:
    root = Path(root)
    source = manifest.get("source_panel", {})
    if (source.get("path") != "manifests/phyclone_panel.json"
            or source.get("sha256") != source_panel.sha256(root / "manifests/phyclone_panel.json")):
        raise ValueError("source-panel hash changed; no CONIPHER run may start")
    if manifest != build(root):
        raise ValueError("panel differs from frozen source selections, partition hashes, seeds, settings, or jobs; restricted D3 identifiers are forbidden")


def validate_request(manifest, case_id, mode, bundle, effort=5, path="primary"):
    """Reject undeclared jobs; direct-at-five is admitted for path equivalence only."""
    request = {"case_id": case_id, "mode": mode, "bundle": bundle,
               "n_clusters_to_move": effort, "path": path}
    if (type(bundle) is not int or not any(
            s == {"bundle": bundle, "conipher": 6000 + bundle, "partition_bundle": 1}
            for s in manifest["seed_bundles"])):
        raise ValueError("undeclared or changed CONIPHER seed")
    if path == "direct" and effort == 5:
        primary = {**request, "path": "primary"}
        if primary in manifest["validation_outcomes"]:
            return request
    for job in manifest["validation_outcomes"] + manifest["pilot_variants"]:
        if all(job.get(key) == value for key, value in request.items()):
            return job
    raise ValueError("undeclared CONIPHER case, mode, seed bundle, effort, or path")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "check"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    path = args.manifest or args.root / "manifests/conipher_panel.json"
    try:
        if args.action == "create":
            if path.exists():
                raise ValueError("manifest exists; do not silently overwrite the frozen panel")
            manifest = build(args.root)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(manifest, indent=2) + "\n")
        else:
            manifest = json.loads(path.read_text())
            check(manifest, args.root)
    except (OSError, KeyError, ValueError) as exc:
        print(f"CONIPHER panel {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"CONIPHER panel {args.action} OK: 26 validation outcomes, 21 pilot inference jobs; D3 resolves locally")
    return 0


if __name__ == "__main__":
    sys.exit(main())
