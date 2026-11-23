#!/usr/bin/env python3
"""Freeze/check the shared Pairtree and Orchard panel and search settings.

  python3 -I scripts/pairtree_orchard_panel.py create
  python3 -I scripts/pairtree_orchard_panel.py check
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phyclone_panel as source_panel
from conipher_panel import partition

ROOT = Path(__file__).resolve().parent.parent
PINNED_COMMITS = {
    "pairtree": "13e33dd5e100f515dc411d6251c10c2aa4844da7",
    "orchard": "5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e",
}
PAIRTREE_SETTINGS = {
    "parallel": 1, "tree_chains": 1, "trees_per_chain": 3000,
    "burnin": 0.3333333333, "thinned_frac": 1, "phi_fitter": "projection",
    "phi_iterations": 10000, "sort_by_llh": True,
    "gamma": 0.7, "zeta": 0.7, "iota": 0.7,
}
ORCHARD_SETTINGS = {
    "num_cpu_cores": 1, "num_instances": 1, "beam_width": 1,
    "expansion_factor": 1, "branching_factor": 20, "max_placements": 10,
    "node_order": "fsum", "force_monoprimary": False,
    "ignore_zero_probs": False, "rescale_depth": False, "model": "sbs", "debug": False,
}
SETTINGS = {"pairtree": PAIRTREE_SETTINGS, "orchard": ORCHARD_SETTINGS}


def build(root: Path = ROOT) -> dict:
    root = Path(root)
    source_path = root / "manifests/phyclone_panel.json"
    source = json.loads(source_path.read_text())
    source_panel.check(source, root)
    cases = copy.deepcopy(source["cases"])
    outcomes = [{"case_id": case["panel_id"], "mode": mode, "bundle": 1}
                for case in cases for mode in case["preprocessing_modes"]]
    outcomes.append({"case_id": "D3-selected", "mode": "estimated-pyclone-vi", "bundle": 1})
    if len(outcomes) != 26:
        raise ValueError("Pairtree/Orchard require exactly 26 validation outcomes each")
    shared = [partition(root, job["case_id"], job["mode"]) for job in outcomes]
    validation = {}
    for tool, settings in SETTINGS.items():
        validation[tool] = [{**job, "settings": copy.deepcopy(settings), "label": "default",
            "same_seed_repeat": False,
            "expected_failure": "unsupported_input" if part["status"] == "unsupported_input" else None}
            for job, part in zip(outcomes, shared)]
    pilot_cases = [next(c["panel_id"] for c in cases if c["unit"] == "CONIPHER_No-Noise"),
                   next(c["panel_id"] for c in cases if c["role"] == "hard-case")]
    pairtree = [{"case_id": case_id, "mode": "estimated-pyclone-vi", "bundle": bundle,
        "settings": {**PAIRTREE_SETTINGS, "tree_chains": chains, "parallel": chains,
                     "trees_per_chain": trees},
        "label": "default" if chains == 1 and trees == 3000 else "increased-effort",
        "same_seed_repeat": False}
        for case_id in pilot_cases for bundle in range(1, 6)
        for chains in (1, 4) for trees in (3000, 6000)]
    orchard = [{"case_id": case_id, "mode": "estimated-pyclone-vi", "bundle": bundle,
        "settings": {**ORCHARD_SETTINGS, "beam_width": beam},
        "label": "default" if beam == 1 else "increased-effort", "same_seed_repeat": False}
        for case_id in pilot_cases for bundle in range(1, 6) for beam in (1, 10)]
    orchard.append({**copy.deepcopy(orchard[0]), "label": "same-seed-repeat", "same_seed_repeat": True})
    pins = json.loads((root / "envs/pins.json").read_text())
    identities, budgets = {}, {}
    for tool in SETTINGS:
        image = json.loads((root / f"envs/{tool}/lock/image.json").read_text())
        if (pins["sources"][tool]["commit"] != PINNED_COMMITS[tool]
                or image["labels"]["org.opencontainers.image.revision"] != PINNED_COMMITS[tool]):
            raise ValueError(f"{tool} source/image differs from declared pinned commit")
        identities[tool] = {"tool_commit": PINNED_COMMITS[tool], "image_id": image["image_id"], "image": image["tag"]}
        budgets[tool] = {
            "validation_cpu_hours": 12, "pilot_cpu_hours": 110 if tool == "pairtree" else 26,
            "validation_inference_seconds": 900, "validation_extraction_seconds": 300,
            "pilot_inference_seconds": 3600, "pilot_extraction_seconds": 600,
            "cpus": 1, "memory": "6g", "threads": 1,
            "inference_allocation": "CPUs equal tree_chains" if tool == "pairtree" else "1 CPU (-n 1 -i 1)",
            "extraction_cpus": 1,
            "accounting": "Reserve cpus times each declared cap before launch; retain failures and stop when the next job cannot be funded.",
        }
    return {
        "schema_version": 1,
        "source_panel": {"path": "manifests/phyclone_panel.json", "sha256": source_panel.sha256(source_path)},
        "cases": cases, "d3_selection": copy.deepcopy(source["d3_selection"]),
        "d3_source_files": copy.deepcopy(source["d3_source_files"]),
        "selection_rule": "Copied unchanged from the hashed PhyClone panel; D3 identifiers resolve only locally.",
        "shared_partitions": shared,
        "seed_bundles": [{"bundle": i, "pairtree": 7000 + i, "orchard": 8000 + i,
                          "partition_bundle": 1} for i in range(1, 6)],
        "tool_settings": copy.deepcopy(SETTINGS), "identity": identities, "budget": budgets,
        "validation_outcomes": validation, "pilot_variants": {"pairtree": pairtree, "orchard": orchard},
        "pilot_host_gate": "Native x86-64 Linux, emulated=false; emulated runs establish correctness only.",
        "provisional_full_benchmark": copy.deepcopy(source["provisional_full_benchmark"]),
    }


def check(manifest: dict, root: Path = ROOT) -> None:
    root = Path(root)
    source = manifest.get("source_panel", {})
    if (source.get("path") != "manifests/phyclone_panel.json"
            or source.get("sha256") != source_panel.sha256(root / "manifests/phyclone_panel.json")):
        raise ValueError("source-panel hash changed; no Pairtree/Orchard run may start")
    if manifest != build(root):
        raise ValueError("panel differs from frozen cases, modes, partition hashes, seeds, settings, or jobs; restricted D3 identifiers are forbidden")


def validate_request(manifest, tool, case_id, mode, bundle, settings=None, same_seed_repeat=False):
    if tool not in SETTINGS:
        raise ValueError("undeclared tool")
    if (type(bundle) is not int or not any(
            seed == {"bundle": bundle, "pairtree": 7000 + bundle, "orchard": 8000 + bundle,
                     "partition_bundle": 1} for seed in manifest["seed_bundles"])):
        raise ValueError("undeclared or changed seed bundle")
    settings = SETTINGS[tool] if settings is None else settings
    request = {"case_id": case_id, "mode": mode, "bundle": bundle, "settings": settings,
               "same_seed_repeat": same_seed_repeat}
    for job in manifest["validation_outcomes"][tool] + manifest["pilot_variants"][tool]:
        if all(job.get(key) == value for key, value in request.items()):
            return job
    raise ValueError("undeclared case, mode, seed bundle, setting, or repeat")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "check"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    path = args.manifest or args.root / "manifests/pairtree_orchard_panel.json"
    try:
        if args.action == "create":
            if path.exists():
                raise ValueError("manifest exists; do not silently overwrite the frozen panel")
            manifest = build(args.root)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(manifest, indent=2) + "\n")
        else:
            check(json.loads(path.read_text()), args.root)
    except (OSError, KeyError, ValueError) as exc:
        print(f"Pairtree/Orchard panel {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"Pairtree/Orchard panel {args.action} OK: 26 validation outcomes each; 40/21 pilot inference jobs; D3 resolves locally")
    return 0


if __name__ == "__main__":
    sys.exit(main())
