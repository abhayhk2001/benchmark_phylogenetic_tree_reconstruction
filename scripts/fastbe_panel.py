#!/usr/bin/env python3
"""Freeze/check fastBE's source-derived panel and declared settings.

  python3 -I scripts/fastbe_panel.py create
  python3 -I scripts/fastbe_panel.py check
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
PINNED_COMMIT = "c4613f0466b14e4e6626d8a0417285438a3c5d52"
SETTINGS = {"threads": 1, "assigned_root": 0, "beam_width": -1}
ROOT_DECISION = {
    "column": 0, "value": 1.0, "frequency_scale": "ccf_obs",
    "aggregation": "unweighted_mean", "estimator": "one_mutant_copy",
    "source": "envs/src/fastBE/src/fastbe.cxx:149-163,198-206; README.md:103-124",
    "archive_difference": "Archived root is 0.0 and members are VAF means; export uses root 1.0 and mean(min(1,VAF*(purity*(major_cn+minor_cn)+(1-purity)*normal_cn)/purity)).",
}


def shared_partition(root, case_id, mode):
    if case_id == "D1-CONIPHER_Noise-LTXSIM001" and mode == "synthetic-oracle":
        # The original outcome remains historical after the amendment supplies its partition.
        return {"case_id": case_id, "mode": mode, "partition_bundle": 1,
                "artifact_path": f"data/derived/{case_id}/{mode}/bundle-1/artifact.json",
                "status": "unsupported_input", "artifact_sha256": None,
                "reason": "Original qualification: 42 truth-noise mutations lacked a biological partition; rerun only in qualification_amendments.json."}
    return partition(root, case_id, mode)


def build(root: Path = ROOT) -> dict:
    root = Path(root)
    source_path = root / "manifests/phyclone_panel.json"
    source = json.loads(source_path.read_text())
    source_panel.check(source, root)
    cases = copy.deepcopy(source["cases"])
    jobs = [{"case_id": case["panel_id"], "mode": mode, "bundle": 1,
             "settings": copy.deepcopy(SETTINGS), "repeat": 1, "label": "default",
             "expected_failure": "unsupported_input" if case["unit"] == "CONIPHER_Noise"
                 and mode == "synthetic-oracle" else None}
            for case in cases for mode in case["preprocessing_modes"]]
    jobs.append({"case_id": "D3-selected", "mode": "estimated-pyclone-vi", "bundle": 1,
                 "settings": copy.deepcopy(SETTINGS), "repeat": 1, "label": "default",
                 "expected_failure": None})
    if len(jobs) != 26:
        raise ValueError("fastBE requires exactly 26 validation outcomes")
    pilot_cases = [next(c["panel_id"] for c in cases if c["unit"] == "CONIPHER_No-Noise"),
                   next(c["panel_id"] for c in cases if c["role"] == "hard-case")]
    pilot = [{"case_id": case_id, "mode": "estimated-pyclone-vi", "bundle": 1,
              "settings": {**SETTINGS, "threads": threads}, "repeat": repeat,
              "label": "same-input-repeat"}
             for case_id in pilot_cases for threads in (1, 4) for repeat in (1, 2, 3)]
    pins = json.loads((root / "envs/pins.json").read_text())
    image = json.loads((root / "envs/fastbe/lock/image.json").read_text())
    if (pins["sources"]["fastBE"]["commit"] != PINNED_COMMIT
            or image["labels"]["org.opencontainers.image.revision"] != PINNED_COMMIT):
        raise ValueError("fastBE source/image differs from declared pinned commit")
    return {
        "schema_version": 1,
        "source_panel": {"path": "manifests/phyclone_panel.json",
                         "sha256": source_panel.sha256(source_path)},
        "cases": cases, "d3_selection": copy.deepcopy(source["d3_selection"]),
        "d3_source_files": copy.deepcopy(source["d3_source_files"]),
        "selection_rule": "Copied unchanged from the hashed PhyClone panel; D3 identifiers resolve only locally.",
        "shared_partitions": [shared_partition(root, job["case_id"], job["mode"]) for job in jobs],
        "root_decision": copy.deepcopy(ROOT_DECISION),
        "tool_settings": copy.deepcopy(SETTINGS),
        "seed_bundles": [{"bundle": 1, "fastbe": None, "partition_bundle": 1}],
        "rng": "No RNG or seed argument in pinned search; repeats measure tie/thread nondeterminism.",
        "identity": {"tool_commit": PINNED_COMMIT, "image_id": image["image_id"], "image": image["tag"]},
        "validation_outcomes": jobs, "pilot_variants": pilot,
        "pilot_host_gate": "Native x86-64 Linux, emulated=false; emulated runs establish correctness only.",
        "budget": {"validation_cpu_hours": 4, "pilot_cpu_hours": 30,
                   "validation_inference_seconds": 900, "validation_extraction_seconds": 300,
                   "pilot_inference_seconds": 3600, "pilot_extraction_seconds": 600,
                   "cpus": 1, "memory": "6g", "threads": 1, "extraction_cpus": 1,
                   "inference_allocation": "CPUs equal declared threads (1 or 4).",
                   "accounting": "Reserve cpus times the next declared cap against cumulative allocated CPU-hours before launch; retain failures and stop when the next job cannot be funded."},
        "licence_gate": "Local-only until fastBE and pearsim licences are confirmed in writing; no derived artifact redistribution.",
        "provisional_full_benchmark": copy.deepcopy(source["provisional_full_benchmark"]),
    }


def check(manifest: dict, root: Path = ROOT) -> None:
    root = Path(root)
    source = manifest.get("source_panel", {})
    if (source.get("path") != "manifests/phyclone_panel.json"
            or source.get("sha256") != source_panel.sha256(root / "manifests/phyclone_panel.json")):
        raise ValueError("source-panel hash changed; no fastBE run may start")
    if manifest != build(root):
        raise ValueError("panel differs from frozen cases, modes, partition hashes, root, settings, or jobs; restricted D3 identifiers are forbidden")


def validate_request(manifest, case_id, mode, bundle=1, settings=None, repeat=1):
    if (type(bundle) is not int or bundle != 1
            or manifest.get("seed_bundles") != [{"bundle": 1, "fastbe": None, "partition_bundle": 1}]):
        raise ValueError("undeclared or changed partition bundle")
    if type(repeat) is not int:
        raise ValueError("undeclared repeat")
    settings = SETTINGS if settings is None else settings
    if (not isinstance(settings, dict) or set(settings) != set(SETTINGS)
            or any(type(value) is not int for value in settings.values())):
        raise ValueError("undeclared setting")
    request = {"case_id": case_id, "mode": mode, "bundle": bundle,
               "settings": settings, "repeat": repeat}
    for job in manifest["validation_outcomes"] + manifest["pilot_variants"]:
        if all(job.get(key) == value for key, value in request.items()):
            return job
    raise ValueError("undeclared case, mode, bundle, setting, or repeat")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "check"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args(argv)
    path = args.manifest or args.root / "manifests/fastbe_panel.json"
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
        print(f"fastBE panel {args.action} failed: {exc}", file=sys.stderr)
        return 1
    print(f"fastBE panel {args.action} OK: 26 validation outcomes; 12 native pilot jobs; D3 resolves locally")
    return 0


if __name__ == "__main__":
    sys.exit(main())
