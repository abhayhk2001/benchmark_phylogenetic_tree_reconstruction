#!/usr/bin/env python3
"""Select D3 in inspect; keep restricted rows and identifiers in data/ and runs/."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical

ROOT = Path(__file__).resolve().parent.parent
FILES = {
    "region": "20221123_TRACERx421_mutation_table_region.fst",
    "mutation": "20221109_TRACERx421_mutation_table.fst",
    "scna": "20221109_TRACERx421_scna_table.fst",
}


def validate_sources(manifest, root=ROOT):
    hashes = {}
    for name in FILES.values():
        relative = f"data/raw/D3/{name}"
        matches = [entry for entry in manifest["d3_source_files"] if entry["local_path"] == relative]
        if len(matches) != 1:
            raise ValueError(f"D3 source must have exactly one manifest entry: {relative}")
        entry, path = matches[0], Path(root) / relative
        digest = canonical.sha256(path)
        if path.stat().st_size != entry["bytes"] or digest != entry["sha256"]:
            raise ValueError(f"D3 input size or hash mismatch: {relative}")
        hashes[name] = digest
    return hashes


def convert(directory, output, rule, source_hashes):
    directory, output = Path(directory), Path(output)
    selection = json.loads((directory / "selection.json").read_text())
    metadata = {"dataset": "D3", "case_id": "D3-selected", "patient_id": selection["patient_id"],
                "tumour_id": selection["tumour_id"], "selection_rule": rule,
                "preprocessing_modes": rule.get("preprocessing_modes", ["estimated-pyclone-vi"]),
                "universe": {"mutations": selection["mutations"], "samples": selection["samples"]},
                "source_hashes": source_hashes, "field_provenance": {}}
    rules = {
        "dataset": ("manifest", "D3 collection"), "case_id": ("manifest", "local D3-selected alias"),
        "patient_id": ("mutation", "patient_id"), "tumour_id": ("region", "tumour_id"),
        "mutation_id": ("region", "mutation_id, preserved permanently"),
        "sample_id": ("region", "RegionID, preserved; normalized only for SCNA join"),
        "chrom": ("mutation", "chr, remove chr prefix; supported autosomes only"),
        "position": ("mutation", "start, checked integer"), "ref_allele": ("mutation", "ref"),
        "alt_allele": ("mutation", "var"), "alt_counts": ("region", "raw var_count; missing stays null"),
        "ref_counts": ("region", "raw depth - var_count; missing stays null"),
        "depth": ("region", "raw depth; missing stays null"),
        "purity": ("scna", "unique finite ACF per normalized sample, independently of trees"),
        "major_cn": ("scna", "nMajor from unique overlapping segment; unsupported values excluded, never rounded"),
        "minor_cn": ("scna", "nMinor from unique overlapping segment; unsupported values excluded, never rounded"),
        "normal_cn": ("manifest", "autosomal diploid normal copy number = 2"),
        "status": ("region", "measured when a raw observation exists; absent grid rows are missing"),
        "eligibility_reasons": ("manifest", "prespecified counts, depth, purity and CN checks"),
    }
    for field, (source, derivation) in rules.items():
        metadata["field_provenance"][field] = {"source": FILES.get(source, "phyclone panel manifest"), "rule": derivation}
    observations = []
    with (directory / "selected.tsv").open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            record = {field: row[field] for field in ("mutation_id", "sample_id", "patient_id", "tumour_id",
                      "chrom", "ref_allele", "alt_allele", "status")}
            record.update(dataset="D3", case_id="D3-selected")
            for field in ("position", "alt_counts", "ref_counts", "depth", "major_cn", "minor_cn", "normal_cn"):
                record[field] = int(row[field]) if row[field] else None
            record["purity"] = float(row["purity"]) if row["purity"] else None
            record["eligibility_reasons"] = row["eligibility_reasons"].split(";") if row["eligibility_reasons"] else []
            record["provenance"] = {"source": FILES["region"], "row": int(row["observation_row"]) if row["observation_row"] else None,
                                    "mutation_source_row": int(row["mutation_row"]),
                                    "scna_source_row": int(row["scna_row"]) if row["scna_row"] else None,
                                    "missing_rule": "explicit selected mutation-sample grid" if record["status"] == "missing" else None}
            observations.append(record)
    canonical.write_case(output, metadata, observations)
    canonical.read_case(output)
    receipt = {**selection, "canonical_hashes": {name: canonical.sha256(output / name)
               for name in ("metadata.json", "observations.jsonl")}, "source_hashes": source_hashes}
    (output.parent / "D3-selection.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return selection["aggregates"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "manifests/phyclone_panel.json")
    parser.add_argument("--run-id", default="d3-panel-load")
    parser.add_argument("--output", type=Path, default=ROOT / "data/canonical/D3-selected")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    # Restrict derived patient records even if a caller changes the destination.
    output = args.output.resolve()
    if not any(output.parent.is_relative_to(ROOT / allowed) for allowed in ("data", "runs")):
        parser.error("D3 output must be under git-ignored data/ or runs/")
    manifest = args.manifest.resolve()
    manifest_data = json.loads(manifest.read_text())
    validate_sources(manifest_data)
    rule = manifest_data["d3_selection"]
    rule_snapshot = ROOT / "data/canonical/D3-selection-rule.json"
    rule_snapshot.parent.mkdir(parents=True, exist_ok=True)
    rule_snapshot.write_text(json.dumps({"d3_selection": rule}, sort_keys=True, indent=2) + "\n")
    cmd = [sys.executable, "-I", str(ROOT / "scripts/run_in_env.py"), "--image", "inspect",
           "--run-id", args.run_id, "--timeout", "600", "--input", str(ROOT / "data/raw/D3"),
           "--input", str(ROOT / "scripts/load_d3.R"), "--input", str(rule_snapshot)]
    if args.force:
        cmd.append("--force")
    cmd += ["--", "Rscript", "/inputs/load_d3.R", f"/inputs/{rule_snapshot.name}"]
    subprocess.run(cmd, check=True)
    source_hashes = validate_sources(manifest_data)
    summary = convert(ROOT / "runs" / args.run_id / "out", output, rule, source_hashes)
    print(json.dumps({"dataset": "D3", "validation": "passed", **summary}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
