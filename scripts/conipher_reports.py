#!/usr/bin/env python3
"""Regenerate aggregate CONIPHER reports from retained local records."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from canonical import sha256
from phyclone_reports import execution_records, native_eligible, number, resource_table

ROOT = Path(__file__).resolve().parent.parent
FAILURES = {"unsupported_input", "preprocessing_failure", "no_valid_reconstruction", "numerical_failure",
            "memory_limit", "timeout", "invalid_output", "incomplete_uncertainty_extraction", "stability_concern"}
REPRODUCTION = """Run from `benchmarking/` with existing frozen canonical and bundle-1 partition artifacts:

```sh
python3 -I scripts/phyclone_panel.py check
python3 -I scripts/conipher_panel.py check
python3 -I scripts/conipher_crosscheck.py
python3 -I scripts/run_conipher.py example-parity
python3 -I scripts/conipher_checks.py
python3 -I scripts/run_conipher.py validation
python3 -I scripts/run_conipher.py pilot
python3 -I scripts/conipher_reports.py
python3 -I -m unittest discover -s tests
openspec validate validate-conipher-adapters-and-pilot --strict
```

The pilot requires native x86-64 Linux. Commands reproduce the workflow; this list
does not claim they all passed. Existing executions are verified before reuse;
failures and partial artifacts remain in ignored `runs/`. Restricted observations,
identifiers, mappings, pair tables and RDS extracts remain in ignored `data/` or `runs/`.
"""
LIMITATIONS = ("Common eligibility excludes fractional/unsupported CN, missing selected-sample observations, "
    "zero depth, missing purity and zero tumour CN before inference; excluded mutations retain unresolved "
    "mass in the fixed universe. The estimator assumes one mutant copy per affected cancer cell: "
    "MUT_COPY = VAF × (purity × tumour CN + (1 − purity) × normal CN) / purity, and CCF = min(1, MUT_COPY). "
    "Clipped observation counts diagnose multiplicity/CN mismatch; multiplicity-aware estimation and the "
    "labelled fractional-CN sensitivity remain deferred. D3 is CONIPHER's development cohort, and published "
    "trees are CONIPHER-derived; this reference circularity prevents independent agreement claims. Published "
    "trees and PhyloCCFs are never selectors or inputs. Full-benchmark B = 100 and 20–30 tumours per cell "
    "remain provisional pending native/comparator pilots and fresh held-out simulations.")
UNCERTAINTY = ("Alternative-tree support is an unweighted fraction over unique native alternatives "
    "(`unweighted_unique_alternative_tree_fraction`), with the unique alternative count as denominator. "
    "It is distinct from original-input seed variation and future count-bootstrap stability. SCE and "
    "edge-probability scores are diagnostics only. The representative is the native default tree; "
    "trunk mutations belong to a biological clone. Same-input-cluster pairs are cluster-forced; "
    "merge-induced same-clone pairs are inferred and reported separately.")


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def key(job):
    return tuple(job.get(name) for name in ("case_id", "mode", "bundle", "n_clusters_to_move", "path")) + (bool(job.get("same_seed_repeat")),)


def collect(root):
    root = Path(root)
    panel = read(root / "manifests/conipher_panel.json")
    available = {phase: {} for phase in ("validation", "pilot")}
    for phase in available:
        for result in read(root / f"runs/conipher_{phase}_results.json", []):
            available[phase][key(result["job"])] = result
    for path in sorted((root / "runs").glob("conipher-*/result.json")):
        result = read(path)
        if result.get("phase") in available and "job" in result:
            available[result["phase"]][key(result["job"])] = result
    phases = {}
    for phase, jobs in (("validation", panel["validation_outcomes"]), ("pilot", panel["pilot_variants"])):
        rows, counts, records, native = [], Counter(), {}, 0
        for job in jobs:
            result = available[phase].get(key(job))
            executed = execution_records(root, result) if result else []
            failure = (result or {}).get("failure_class") or (result or {}).get("native_summary", {}).get("failure_class")
            if result is None:
                label = "not_run"
            elif failure:
                label = failure if failure in FAILURES else "unclassified_failure"
            elif (len(executed) != 2 or "native_summary" not in result
                    or any(r.get("exit_status") != 0 or r.get("inputs", {}).get("unchanged") is not True for r in executed)):
                label = "invalid_output"
            else:
                label = "validated"
            rows.append((job, result, label))
            counts[label] += 1
            for record in executed:
                records[record["run_id"]] = record
            native += label == "validated" and len(executed) == 2 and all(native_eligible(r) for r in executed)
        phases[phase] = {"rows": rows, "counts": counts, "records": list(records.values()),
                         "expected": len(jobs), "accounted": len(jobs) - counts["not_run"], "native": native}
    return panel, phases


def numeric(value):
    return str(value) if number(value) else "—"


def fraction(value):
    return f"{value:.4f}" if number(value) else "—"


def report_text(root=ROOT):
    root = Path(root)
    panel, phases = collect(root)
    validation, pilot = phases["validation"], phases["pilot"]
    public = {entry["panel_id"]: entry for entry in panel["cases"] if entry.get("collection") in ("D1", "D2")}
    header = (f"CONIPHER manifest SHA-256: `{sha256(root / 'manifests/conipher_panel.json')}`; "
              f"frozen PhyClone source-panel SHA-256: `{panel['source_panel']['sha256']}`. "
              "Cases, selected samples, strata and bundle-1 partitions are reused unchanged. "
              "Archived clusters, CCFs, pass/fail status and outputs select no case or setting.")
    adapter = ["# CONIPHER adapter validation", header,
        f"Validation accounting: **{validation['accounted']}/{validation['expected']} planned outcomes retained**; "
        f"{validation['counts']['validated']} have validated native artifacts. "
        + ("Every planned outcome has a result or classified failure." if validation["accounted"] == validation["expected"]
           else "The panel is incomplete; missing outcomes are not successful validation."),
        "## Observation-derived inputs and coverage", LIMITATIONS,
        "| Case | Pre-run excluded mutations | Clipped observations | Same PhyClone exclusion set |",
        "|---|---:|---:|---|"]
    all_cases = [*public, "D3-selected"]
    for case_id in all_cases:
        artifact = read(root / "data/derived" / case_id / "estimated-pyclone-vi/conipher/artifact.json", {})
        frequency = read(root / "data/derived" / case_id / "frequency-inputs/artifact.json", {})
        agreement = artifact.get("exclusion_agreement", {}).get("same_mutation_set")
        adapter.append(f"| {case_id if case_id in public else 'D3 aggregate'} | "
            f"{numeric(artifact.get('excluded_mutations'))} | {numeric(frequency.get('clipped_observations', artifact.get('clipped_observations')))} | "
            f"{'yes' if agreement is True else 'no' if agreement is False else 'unavailable'} |")
    proofs = [("conipher_path_parity.json", "Primary/direct path parity"),
              ("conipher_invariance.json", "Four unconsumed-column invariance checks"),
              ("conipher_pair_compatibility.json", "Existing pair-row byte compatibility")]
    adapter.append("Saved correctness evidence: " + "; ".join(
        f"{label}: {'passed' if read(root / 'runs' / name, {}).get('passed') is True else 'unavailable'}"
        for name, label in proofs) + ".")
    adapter.append("Clipping counts cover all estimator-supported observations in the selected-sample grid, "
        "including mutations excluded because another selected observation is unsupported.")
    estimator = read(root / "runs/conipher-derived-inputs-check/out/comparison.json", {})
    if estimator:
        adapter.append(f"Pinned R scalar comparison: {numeric(estimator.get('fixtures'))} fixtures; "
            f"maximum absolute error {numeric(estimator.get('max_absolute_error'))}. "
            "This correctness check is separate from native pilot timing.")
    d2 = [entry for entry in public.values() if entry["collection"] == "D2"]
    adapter.append(f"D2 comprises {len(d2)} assay configurations within {len({entry['patient'] for entry in d2})} patients; "
        "six configurations are not six independent patients. Primary-clean and model-violation strata remain separate. "
        "The literal sorted panel includes zero-CN-error and zero-loss controls; positive-perturbation robustness is not established.")
    crosschecks = read(root / "runs/conipher-crosscheck.json", [])
    if isinstance(crosschecks, dict):
        crosschecks = crosschecks.get("comparisons", crosschecks.get("checks", crosschecks.get("crosschecks", [])))
    crosschecks = [row for row in crosschecks if row.get("case_id") in public]
    adapter += ["## Archived-input cross-check",
        "| Case | Raw-field comparison | Observation rows | Unexplained raw differences | MUT_COPY differences | CCF_OBS differences | CCF_PHYLO differences |",
        "|---|---|---:|---:|---:|---:|---:|"]
    for row in crosschecks:
        case_id = row["case_id"]
        comparison = "independent counts; coordinate round-trip" if public[case_id].get("unit") == "Pairtree" else "round-trip canonical source"
        differences = row.get("derived_field_differences", {})
        raw = row.get("raw_differences", {})
        adapter.append(f"| {case_id} | {comparison} | {numeric(row.get('rows_checked'))} | "
            f"{sum(value for value in raw.values() if number(value))} | "
            + " | ".join(numeric(differences.get(name)) for name in ("MUT_COPY", "CCF_OBS", "CCF_PHYLO")) + " |")
    adapter.append(f"Saved cross-check records: {len(crosschecks)}/3. Missing records do not establish agreement. "
        "Raw fields are matched after declared sample-code normalization, selected-biopsy filtering and common eligibility; CN alleles are sorted major/minor. "
        "Derived-field differences follow the declared observation-only estimator and capped CCF, rather than archived multiplicity/CCF. "
        "FS-CRP has no archived CONIPHER input; no cross-check or agreement is claimed.")
    if crosschecks:
        adapter.append("Saved estimator formula checks: "
            f"{sum(row.get('formula_fields_checked', 0) for row in crosschecks)} fields; "
            f"{sum(sum(row.get('formula_mismatches', {}).values()) for row in crosschecks)} formula mismatches; "
            f"{sum(row.get('unexplained_derived_differences', 0) for row in crosschecks)} unexplained derived-field differences.")
    adapter += ["## Native outputs and retained failures", UNCERTAINTY,
        "| Case | Mode | Status | Unique alternatives | Default coverage | Forced coverage | Inferred coverage | Merge-induced pairs | Native excluded mutations |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    strata = {}
    for job, result, label in validation["rows"]:
        summary = (result or {}).get("native_summary", {})
        coverage = summary.get("default_coverage", {})
        case_id = job["case_id"]
        adapter.append(f"| {case_id if case_id in public else 'D3 aggregate'} | {job['mode']} | {label} | "
            f"{numeric(summary.get('unique_alternatives'))} | {fraction(coverage.get('resolved_coverage'))} | "
            f"{fraction(coverage.get('cluster_forced_coverage'))} | {fraction(coverage.get('inferred_coverage'))} | "
            f"{numeric(summary.get('merge_induced_same_clone_pairs'))} | {numeric(summary.get('native_excluded_mutations'))} |")
        entry = public.get(case_id, {})
        stratum = entry.get("stratum", "D3 aggregate")
        group = strata.setdefault(stratum, {"outcomes": 0, "with_native_summary": 0, "removals": 0,
                                           "synthetic": entry.get("unit") in ("Pairtree", "FS-CRP_Loss")})
        group["outcomes"] += 1
        group["with_native_summary"] += bool(summary)
        group["removals"] += summary.get("copy_number_removed_clusters", 0)
    adapter.append("Statuses: " + "; ".join(f"{name}={count}" for name, count in sorted(validation["counts"].items()) if count) + ".")
    adapter += ["| Stratum | Planned outcomes | Outcomes with native summaries | CN-removed cluster occurrences | Chromosome interpretation |",
                "|---|---:|---:|---:|---|"]
    for name, group in sorted(strata.items()):
        adapter.append(f"| {name} | {group['outcomes']} | {group['with_native_summary']} | {group['removals']} | "
            f"{'synthetic chromosomes; removal is non-biological' if group['synthetic'] else 'source chromosomes'} |")
    adapter += ["Removal totals sum occurrences across case/mode outcomes; missing native summaries do not imply zero removals. "
        "A native nonzero exit is a failure even if it wrote an RDS. Failed cases keep run_failed mass; native removals remain excluded. "
        "An incomplete alternative extraction retains the valid default separately. See [pinned source contract](../docs/conipher_output_semantics.md).",
        "## Resources and readiness", resource_table(validation["records"]),
        "Emulated runtime and memory measurements establish correctness only and do not size the benchmark. "
        "Allocated CPU hours are CPUs × wall time; measured CPU hours are GNU time user + system time when available. "
        f"Validation caps: {panel['budget']['validation_inference_seconds']} seconds inference and "
        f"{panel['budget']['validation_extraction_seconds']} seconds extraction, budget {panel['budget']['validation_cpu_hours']} CPU hours; "
        "limits are not silently relaxed. Native pilot timing, original-input stability and settings assessment remain separate gates.",
        "## Reproduction", REPRODUCTION]
    pilot_text = ["# CONIPHER pilot readiness", header,
        f"Native resource gate: **{pilot['native']}/{pilot['expected']} declared pilot inference/extraction pairs validated on native x86-64 Linux**. "
        "The gate remains open until the full native pilot and its stability assessment are complete; no native capacity or CONIPHER setting recommendation is made.",
        f"The panel declares {len(panel['pilot_variants'])} inference jobs and {len(panel['pilot_variants'])} extraction jobs: "
        "two representative/hard cases × five R seed bundles × alternative-search limits {5, 10}, plus one same-seed repeat. "
        "Every seed uses the same hashed bundle-1 input partition. The direct path at limit 5 must reproduce primary trees, assignments and merges before the increased-effort path is admitted. "
        f"Envelope: {panel['budget']['cpus']} CPU, one numerical-library thread, {panel['budget']['memory']} memory, "
        f"{panel['budget']['pilot_inference_seconds']}-second inference and {panel['budget']['pilot_extraction_seconds']}-second extraction caps, "
        f"{panel['budget']['pilot_cpu_hours']} allocated CPU-hour budget.",
        "## Accounted outcomes and resources",
        f"Retained pilot outcomes: {pilot['accounted']}/{pilot['expected']}; native eligible: {pilot['native']}. "
        f"Pending inference/extraction job pairs: {pilot['counts']['not_run']}. "
        "Statuses: " + ("; ".join(f"{name}={count}" for name, count in sorted(pilot["counts"].items()) if count)) + ".",
        resource_table(pilot["records"]),
        "Missing peak-RSS or CPU measurements are unavailable, not zero. Native eligibility requires emulated=false, "
        "a Linux x86-64 host and an x86-64 container in both execution records. Emulated validation cannot establish timing or settings.",
        "## Stability and open gates", UNCERTAINTY,
        "Native seed-to-seed default-tree identity and relationship variation (forced and inferred separately), same-seed reproducibility, "
        "alternative-set size/overlap, effort effects and search-restriction warnings, merges/removals and resource/failure assessment "
        "remain unassessed until native evidence exists. Identical outputs across distinct seeds must be reported as effectively deterministic; "
        "artificial seed repetition is not requested for later experiments. Increased-effort results are never pooled with primary outputs.",
        LIMITATIONS, "The CONIPHER change remains active. Archive only after the native gate is complete and the dependent PhyClone change has been archived.",
        "## Reproduction", REPRODUCTION]
    return tuple("\n\n".join(parts).replace("|\n\n|", "|\n|") + "\n" for parts in (adapter, pilot_text))


def generate(root=ROOT, output=None):
    root = Path(root)
    destination = Path(output) if output else root / "reports"
    texts = report_text(root)
    destination.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, content in zip(("conipher_adapter_validation.md", "conipher_pilot.md"), texts):
        path = destination / name
        path.write_text(content)
        paths.append(path)
    return paths


def main(argv=None):
    import conipher_panel
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    conipher_panel.check(read(args.root / "manifests/conipher_panel.json"), args.root)
    for path in generate(args.root, args.output):
        print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
