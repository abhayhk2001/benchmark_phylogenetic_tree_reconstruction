#!/usr/bin/env python3
"""Select D3 in inspect; keep restricted rows and identifiers in data/ and runs/."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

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


def convert(directory, output, rule, source_hashes, *, case_id="D3-selected", input_policy="v1"):
    directory, output = Path(directory), Path(output)
    selection = json.loads((directory / "selection.json").read_text())
    metadata = {"dataset": "D3", "case_id": case_id, "patient_id": selection["patient_id"],
                "tumour_id": selection["tumour_id"], "selection_rule": rule,
                "preprocessing_modes": rule.get("preprocessing_modes", ["estimated-pyclone-vi"]),
                "universe": {"mutations": selection["mutations"], "samples": selection["samples"]},
                "source_hashes": source_hashes, "field_provenance": {}}
    rules = {
        "dataset": ("manifest", "D3 collection"),
        "case_id": ("manifest", "local D3-selected alias" if input_policy == "v1" else "hash of the tumour identity"),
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
    if input_policy == "v2":
        metadata.update(canonical.policy_fields("v2"), unit="TRACERx421", family_type="clinical", stratum="tracerx")
        metadata["field_provenance"]["cn_policy"] = {
            "source": FILES["scna"], "rule": "nearest_integer",
            "note": "The D3 eligibility rule admits only integer CN, so v2 does not change admitted values."}
    observations = []
    with (directory / "selected.tsv").open(newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            record = {field: row[field] for field in ("mutation_id", "sample_id", "patient_id", "tumour_id",
                      "chrom", "ref_allele", "alt_allele", "status")}
            record.update(dataset="D3", case_id=case_id)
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
    if input_policy == "v1":
        (output.parent / "D3-selection.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return selection["aggregates"]


def convert_cohort(directory, output, rule, source_hashes, *, audited_patients):
    directory, output = Path(directory), Path(output)
    summary = json.loads((directory / "cohort_summary.json").read_text())
    cases = sorted(directory.glob("case-*/selection.json"))
    if (len(cases) != summary["eligible_tumours"]
            or summary["audit_screen_patients"] != audited_patients
            or audited_patients - sum(summary["excluded_patients"].values()) + summary["included_outside_screen"]
            != summary["eligible_patients"]):
        raise ValueError("cohort counts do not reconcile with the eligibility audit")
    output.mkdir(parents=True, exist_ok=True)
    seen = set()
    for path in cases:
        selection = json.loads(path.read_text())
        case_id = "D3-" + hashlib.sha256(selection["tumour_id"].encode()).hexdigest()
        if case_id in seen:
            raise ValueError("duplicate D3 tumour in cohort loader")
        seen.add(case_id)
        with TemporaryDirectory(dir=output) as temporary:
            staged, target = Path(temporary) / case_id, output / case_id
            convert(path.parent, staged, rule, source_hashes, case_id=case_id, input_policy="v2")
            if target.exists():
                if any(canonical.sha256(staged / name) != canonical.sha256(target / name)
                       for name in ("metadata.json", "observations.jsonl")):
                    raise ValueError("existing canonical D3 case differs from the cohort selection")
            else:
                staged.rename(target)
    return {**summary, "audited_patients": audited_patients, "canonical_cases": len(seen),
            "tumours_beyond_one_per_included_patient": len(seen) - summary["eligible_patients"]}


def cohort_report(summary):
    from release_guard import verify

    verify({**summary, "dataset": "D3"})
    lines = [
        "# D3 cohort loading", "",
        "The v2 loader applies the existing count, purity, integer copy-number, and region rules.",
        "The preliminary audit uses positive-depth and purity checks. The cohort loader also checks",
        "supported autosomal loci and unique segments. Cases and individual observations stay under ignored paths.", "",
        "| Accounting item | Count |",
        "| --- | ---: |",
        f"| Patients meeting the preliminary audit | {summary['audited_patients']} |",
        f"| Patients retained by the full loader | {summary['eligible_patients']} |",
        f"| v2 canonical tumours written | {summary['canonical_cases']} |",
        f"| Tumours beyond one per included patient | {summary['tumours_beyond_one_per_included_patient']} |",
        f"| Included outside the preliminary screen | {summary['included_outside_screen']} |",
    ]
    for group, field in (("Patient exclusions after the preliminary screen", "excluded_patients"),
                         ("Tumour eligibility", "tumour_accounting"), ("Region eligibility", "region_accounting")):
        lines += ["", f"## {group}", "", "| Reason | Count |", "| --- | ---: |"]
        lines += [f"| {reason.replace('_', ' ')} | {count} |" for reason, count in sorted(summary[field].items())]
    return "\n".join([*lines, ""])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "manifests/phyclone_panel.json")
    parser.add_argument("--run-id")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cohort", action="store_true")
    parser.add_argument("--cohort-report", action="store_true", help="render the local cohort receipt")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    # Restrict derived patient records even if a caller changes the destination.
    default_output = ROOT / ("data/canonical-v2" if args.cohort else "data/canonical/D3-selected")
    output = (args.output or default_output).resolve()
    run_id = args.run_id or ("d3-cohort-load" if args.cohort or args.cohort_report else "d3-panel-load")
    if not run_id or Path(run_id).name != run_id or run_id in (".", ".."):
        parser.error("D3 run ID must be a single path component")
    out = ROOT / "runs" / run_id / "out"
    if args.cohort_report:
        summary = json.loads((out / "aggregate_receipt.json").read_text())
        report = ROOT / "reports/d3_cohort_loading.md"
        report.write_text(cohort_report(summary))
        print("wrote reports/d3_cohort_loading.md")
        return 0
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
           "--run-id", run_id, "--timeout", "600", "--input", str(ROOT / "data/raw/D3"),
           "--input", str(ROOT / "scripts/load_d3.R"), "--input", str(rule_snapshot)]
    if args.force:
        cmd.append("--force")
    cmd += ["--", "Rscript", "/inputs/load_d3.R", f"/inputs/{rule_snapshot.name}"]
    if args.cohort:
        cmd.append("--cohort")
    subprocess.run(cmd, check=True)
    source_hashes = validate_sources(manifest_data)
    if args.cohort:
        audit = json.loads((ROOT / "reports/d3_eligibility.json").read_text())
        summary = convert_cohort(out, output, rule, source_hashes,
                                 audited_patients=audit["criteria"]["eligible_biopsies"]["patients_ge4"])
        from release_guard import verify
        verify({**summary, "dataset": "D3"})
        (out / "aggregate_receipt.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    else:
        summary = convert(out, output, rule, source_hashes)
    print(json.dumps({"dataset": "D3", "validation": "passed", **summary}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
