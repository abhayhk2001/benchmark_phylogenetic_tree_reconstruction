#!/usr/bin/env python3
"""Regenerate aggregate Pairtree/Orchard reports from retained local records."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from canonical import sha256
from phyclone_reports import execution_records, native_eligible, number, resource_table
from conipher_reports import FAILURES

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ("pairtree", "orchard")
LABELS = {"pairtree": "Pairtree", "orchard": "Orchard"}
NORMALIZATION = {"pairtree": "pairtree_documented_tree_probability",
                 "orchard": "orchard_approximate_candidate_support"}
LIMITATIONS = (
    "The observation-only estimator assumes one mutant copy per affected cancer cell: "
    "ω = purity / (purity × tumour CN + (1 − purity) × normal CN). "
    "MUT_COPY = VAF / ω and CCF = min(1, MUT_COPY). Clipped observation counts diagnose "
    "multiplicity/CN mismatch and are not corrected by changing the frozen estimator. "
    "Common eligibility excludes fractional/unsupported CN, missing selected-sample observations, "
    "zero depth, missing purity and zero tumour CN before inference; excluded mutations retain "
    "unresolved excluded mass in the fixed universe. The one-copy estimator/multiplicity and "
    "fractional-CN eligibility decisions remain open items for the settings freeze. "
    "Full-benchmark B = 100 and 20–30 tumours per cell remain provisional pending native pilots, "
    "fresh held-out simulations and the remaining comparator gates (fastBE/pearsim licence confirmation is deferred to the user and is not a gate; those artifacts stay local-only). D3 has no independent "
    "published-tree reference: the cohort and trees are CONIPHER-derived; published outputs never "
    "select inputs, partitions, settings or eligibility."
)


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def key(job):
    return (job["case_id"], job["mode"], job["bundle"],
            json.dumps(job["settings"], sort_keys=True), bool(job.get("same_seed_repeat")))


def collect(root):
    root = Path(root)
    panel = read(root / "manifests/pairtree_orchard_panel.json")
    tools = {}
    for tool in TOOLS:
        available = {phase: {} for phase in ("validation", "pilot")}
        for phase in available:
            for result in read(root / f"runs/{tool}_{phase}_results.json", []):
                available[phase][key(result["job"])] = result
        for path in sorted((root / "runs").glob(f"{tool}-*/result.json")):
            result = read(path)
            if result.get("phase") in available and "job" in result:
                available[result["phase"]][key(result["job"])] = result
        phases = {}
        for phase, jobs in (("validation", panel["validation_outcomes"][tool]),
                            ("pilot", panel["pilot_variants"][tool])):
            rows, counts, records, native = [], Counter(), {}, 0
            for job in jobs:
                result = available[phase].get(key(job))
                executed = execution_records(root, result) if result else []
                failure = (result or {}).get("failure_class") or (result or {}).get("native_summary", {}).get("failure_class")
                if result is None:
                    label = "not_run"
                elif failure:
                    label = failure if failure in FAILURES else "unclassified_failure"
                elif (len(executed) != 2 or "native_summary" not in result or any(
                        record.get("exit_status") != 0 or record.get("inputs", {}).get("unchanged") is not True
                        for record in executed)):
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
        tools[tool] = phases
    return panel, tools


def numeric(value, fraction=False):
    return (f"{value:.4f}" if fraction else str(value)) if number(value) else "—"


def outcome_counts(phase):
    return "; ".join(f"{name}={count}" for name, count in sorted(phase["counts"].items()) if count)


def uncertainty(tool):
    if tool == "pairtree":
        native = ("The representative is explicit argmax prob. Native support uses "
            "prob = softmax(log count + llh) over unique structures; count is not applied again. "
            "It is not the proportion of sampled MCMC trees. Per-chain acceptance rates and "
            "clustrel_posterior are diagnostics only.")
    else:
        native = ("The representative is explicit argmax llh, with native array order retained on "
            "ties and the tie recorded. The pinned source computes but does not apply parsimony "
            "scores. Native support uses prob = softmax(llh) over unique returned candidates; "
            "it is approximate candidate support, never a posterior or an enumeration.")
    return (native + f" Normalization: `{NORMALIZATION[tool]}`. Native support, original-input seed "
        "variation and future count-bootstrap stability are distinct quantities. Same-input-cluster "
        "pairs are cluster-forced; other pairs are inferred. Neither tool merges or splits supplied "
        "clusters. Invalid support weights produce incomplete_uncertainty_extraction while the valid "
        "representative is retained separately.")


def reproduction(tool):
    return f"""Run from `benchmarking/` with existing frozen canonical cases and bundle-1 partitions:

```sh
python3 -I scripts/phyclone_panel.py check
python3 -I scripts/conipher_panel.py check
python3 -I scripts/pairtree_orchard_panel.py check
python3 -I scripts/morris_adapter.py crosscheck
python3 -I scripts/run_{tool}.py example-parity
python3 -I scripts/run_{tool}.py validation
python3 -I scripts/run_{tool}.py pilot
python3 -I scripts/pairtree_orchard_reports.py
python3 -I -m unittest discover -s tests
openspec validate validate-pairtree-orchard-adapters-and-pilot --strict
```

The pilot requires native x86-64 Linux. These are reproduction instructions, not a claim that every
command passed. Failed runs and partial artifacts are retained. Canonical observations, identifiers,
input mappings, `.npz` extracts, native pair tables and run-level records remain under ignored
`data/` and `runs/`. Reports contain public D1/D2 case labels and numeric D3 aggregates only.
"""


def report_text(root=ROOT):
    root = Path(root)
    panel, tools = collect(root)
    public = {entry["panel_id"]: entry for entry in panel["cases"] if entry.get("collection") in ("D1", "D2")}
    header = (f"Shared manifest SHA-256: `{sha256(root / 'manifests/pairtree_orchard_panel.json')}`; "
        f"frozen PhyClone source-panel SHA-256: `{panel['source_panel']['sha256']}`. "
        "Cases, selected samples, strata and bundle-1 partitions are reused unchanged. Archived "
        "clusters, output status and reconstructions select no input or setting.")
    inputs = ["## Observation-derived inputs and coverage", LIMITATIONS,
        "| Case | Pre-run excluded mutations | Clipped observations | Same PhyClone/CONIPHER exclusion sets |",
        "|---|---:|---:|---|"]
    for case_id in [*public, "D3-selected"]:
        artifact = read(root / "data/derived" / case_id / "estimated-pyclone-vi/bundle-1/morris/artifact.json", {})
        frequency = read(root / "data/derived" / case_id / "frequency-inputs/artifact.json", {})
        agreement = artifact.get("exclusion_agreement", {}).get("same_mutation_set")
        inputs.append(f"| {case_id if case_id in public else 'D3 aggregate'} | "
            f"{numeric(artifact.get('excluded_mutations'))} | "
            f"{numeric(frequency.get('clipped_observations', artifact.get('clipped_observations')))} | "
            f"{'yes' if agreement is True else 'no' if agreement is False else 'unavailable'} |")
    inputs.append("Clipping counts cover all estimator-supported observations, including mutations "
        "excluded because another selected observation is unsupported. Missing artifacts are unavailable, not zero.")
    d2 = [entry for entry in public.values() if entry["collection"] == "D2"]
    inputs.append(f"D2 comprises {len(d2)} assay configurations within {len({entry['patient'] for entry in d2})} patients; "
        "six configurations are not six independent patients. Primary-clean and model-violation strata "
        "are reported separately. CONIPHER noise is a model-violation stratum despite its unchanged "
        "source-panel label conipher-noise. Literal source-panel zero-CN-error and zero-loss controls do not establish "
        "robustness to positive perturbations.")
    shared_hashes = []
    for (_, left, _), (_, right, _) in zip(tools["pairtree"]["validation"]["rows"], tools["orchard"]["validation"]["rows"]):
        if left and right and left.get("input_file_hashes") and right.get("input_file_hashes"):
            shared_hashes.append(left["input_file_hashes"] == right["input_file_hashes"]
                and left.get("input_artifact_sha256") == right.get("input_artifact_sha256"))
    shared_note = (f"Paired execution-result input checks: {sum(shared_hashes)}/{len(shared_hashes)} "
        "available case/mode outcomes have identical input artifact and .ssm/.params.json hashes. "
        "Missing input hashes do not establish shared-byte agreement.")
    comparisons = read(root / "runs/morris-crosscheck.json", {}).get("comparisons", [])
    texts = {}
    for tool in TOOLS:
        name, validation, pilot, budget = LABELS[tool], tools[tool]["validation"], tools[tool]["pilot"], panel["budget"][tool]
        parity = read(root / f"runs/{tool}_example_parity.json", {})
        adapter = [f"# {name} adapter validation", header,
            f"Validation accounting: **{validation['accounted']}/{validation['expected']} planned outcomes retained**; "
            f"{validation['counts']['validated']} have validated native artifacts. "
            + ("Every planned outcome has a result or classified failure." if validation["accounted"] == validation["expected"]
               else "The panel is incomplete; missing outcomes are not successful validation."), *inputs,
            shared_note,
            f"Official example parity: {'passed' if parity.get('passed') is True else 'unavailable or failed'}. "
            f"Same-seed extracted values identical: {parity.get('same_seed_extracted_identical') is True}. "
            f"Same-seed archive bytes identical: {'yes' if parity.get('same_seed_bit_identical') is True else 'no' if parity.get('same_seed_bit_identical') is False else 'not assessed'}. "
            f"Same-seed member payloads identical: {'yes' if parity.get('same_seed_member_payloads_identical') is True else 'no' if parity.get('same_seed_member_payloads_identical') is False else 'not assessed'}. "
            "Archive-byte equality is distinct from extracted-value equality; one official example cannot "
            "establish effective determinism across cases or distinct seeds.",
            "## Archived-input cross-check",
            "| Case | Raw-field comparison | Observations | Unexplained count/identity differences | Explained ω differences | Unexplained ω differences | Archived garbage mutations |",
            "|---|---|---:|---:|---:|---:|---:|"]
        seen, provenance = 0, []
        for case in comparisons:
            case_id = case.get("case_id")
            if case_id not in public:
                continue
            for row in case.get("comparisons", []):
                if row.get("tool") != tool:
                    continue
                seen += 1
                comparison = row.get("comparison") if row.get("comparison") in ("round-trip", "independent") else "unavailable"
                raw = row.get("raw_differences", {})
                adapter.append(f"| {case_id} | {comparison} | {numeric(row.get('observations_checked'))} | "
                    f"{sum(value for value in raw.values() if number(value))} | {numeric(row.get('omega_differences'))} | "
                    f"{numeric(row.get('unexplained_omega_differences'))} | "
                    f"{numeric(row.get('garbage_policy', {}).get('archived_garbage_mutations'))} |")
                sources = row.get("raw_field_comparisons", {})
                # Only public panel source-file paths may be emitted; arbitrary record text stays local.
                allowed = {f"data/extracted/{public[case_id]['collection']}/{item['relative_path']}"
                           for item in public[case_id].get("source_files", [])}
                for field in ("alt_counts", "ref_counts", "depth"):
                    value = sources.get(field, {})
                    canonical_source = value.get("canonical_source")
                    archive_source = value.get("archived_source")
                    if canonical_source in allowed and archive_source in allowed:
                        provenance.append(f"{case_id} `{field}`: {comparison}; canonical source "
                            f"`{canonical_source}`; archived comparison `{archive_source}`.")
        adapter.extend(provenance)
        adapter.append(f"Saved cross-check records: {seen}/3. Missing records do not establish agreement. "
            "All ω differences are checked against purity/(purity × tumour CN + (1 − purity) × normal CN); "
            "local records retain the formula operands and archived/exported values. Archived garbage "
            "differs by exclusion policy: the benchmark drops common/estimator exclusions and writes "
            "garbage=[]; archived flags do not choose eligibility. FS-CRP has no archived Pairtree or "
            "Orchard input; no agreement is claimed. Raw-field independence or round-trip status names "
            "the actual canonical source file; a same-file count comparison is not independent validation.")
        adapter += ["## Representatives, native support and retained failures", uncertainty(tool),
            "| Case | Mode | Status | Candidates | Unique structures | Representative index | Tie | Representative coverage | Forced coverage | Inferred coverage | Forced pairs | Inferred pairs | Native-support coverage |",
            "|---|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|"]
        strata = {}
        for job, result, label in validation["rows"]:
            summary = (result or {}).get("native_summary", {})
            coverage = summary.get("representative_coverage", {})
            case_id = job["case_id"]
            adapter.append(f"| {case_id if case_id in public else 'D3 aggregate'} | {job['mode']} | {label} | "
                f"{numeric(summary.get('candidate_count'))} | {numeric(summary.get('unique_structures'))} | "
                f"{numeric(summary.get('representative_index'))} | "
                f"{'yes' if summary.get('representative_tie') is True else 'no' if summary.get('representative_tie') is False else '—'} | "
                + " | ".join(numeric(coverage.get(field), fraction=True) for field in
                    ("resolved_coverage", "cluster_forced_coverage", "inferred_coverage")) + " | "
                + " | ".join(numeric(coverage.get(field)) for field in ("cluster_forced_pairs", "inferred_pairs")) + " | "
                + numeric((summary.get("support_coverage") or {}).get("resolved_coverage"), fraction=True) + " |")
            stratum = public.get(case_id, {}).get("stratum", "D3 aggregate")
            counts = strata.setdefault(stratum, Counter())
            counts[label] += 1
        adapter.append("Statuses: " + outcome_counts(validation) + ".")
        adapter += ["| Stratum | Outcomes | Validated | Classified failures | Missing |", "|---|---:|---:|---:|---:|"]
        for stratum, counts in sorted(strata.items()):
            adapter.append(f"| {stratum} | {sum(counts.values())} | {counts['validated']} | "
                f"{sum(counts.values()) - counts['validated'] - counts['not_run']} | {counts['not_run']} |")
        adapter += ["A nonzero native exit is a failure even if it wrote an .npz; partial outputs are never salvaged. "
            "A valid representative with invalid support remains labelled incomplete_uncertainty_extraction. "
            "See the [pinned source contract](../docs/pairtree_orchard_output_semantics.md).",
            "## Resources and readiness", resource_table(validation["records"]),
            f"Validation caps: {budget['validation_inference_seconds']} seconds inference and "
            f"{budget['validation_extraction_seconds']} seconds extraction; {budget['validation_cpu_hours']} "
            "allocated CPU-hour budget per tool. Allocated CPU-hours are CPUs × wall time; measured "
            "CPU-hours are GNU time user + system time when available. Host-side canonical mapping and "
            "pair-table export are outside these wrapped measurements. Emulated measurements establish "
            "correctness only and never size the benchmark. Native pilot and full-benchmark gates remain open.",
            "## Reproduction", reproduction(tool)]
        variants = ("two cases × five seed bundles × chains {1, 4} × trees per chain {3000, 6000}; "
                    "CPUs equal chains for inference and one CPU for extraction" if tool == "pairtree" else
                    "two cases × five seed bundles × beam widths {1, 10}, plus one same-seed repeat; -n 1 -i 1")
        pilot_text = [f"# {name} pilot readiness", header,
            f"Native resource gate: **{pilot['native']}/{pilot['expected']} declared pilot inference/extraction pairs validated on native x86-64 Linux**. "
            "The gate remains open until the complete native pilot and stability assessment exist; "
            f"no native capacity or {name} setting recommendation is made.",
            f"Declared variants: {variants}. Every seed uses the same hashed bundle-1 partition. "
            f"There are {pilot['expected']} inference and {pilot['expected']} extraction jobs, with "
            f"{budget['pilot_inference_seconds']}-second inference and {budget['pilot_extraction_seconds']}-second "
            f"extraction caps, {budget['memory']} memory, single numerical-library threads and "
            f"{budget['pilot_cpu_hours']} allocated CPU-hour budget. Increased-effort outputs are never pooled "
            "with defaults.",
            "## Accounted outcomes and resources",
            f"Retained pilot outcomes: {pilot['accounted']}/{pilot['expected']}; native eligible: {pilot['native']}. "
            f"Pending inference/extraction pairs: {pilot['counts']['not_run']}. Statuses: {outcome_counts(pilot)}.",
            resource_table(pilot["records"]),
            "Missing RSS or CPU measurements are unavailable, not zero. Both execution records must "
            "have emulated=false, Linux x86-64 hosts and x86-64 containers to count toward the native gate.",
            "## Stability and setting recommendation", uncertainty(tool),
            "Seed-to-seed representative identity and relationship variation, with forced and inferred "
            "pairs separated, search-effort effects, native failures and resource cost remain unassessed "
            "until the native pilot assessment. "
            + ("Pairtree additionally requires per-chain acceptance diagnostics and separate chain-count "
               "and trees-per-chain effects." if tool == "pairtree" else
               "Orchard additionally requires same-seed repeat identity, candidate-set size and beam-width "
               "effects. Identical outputs across distinct seeds must be reported as effectively deterministic; "
               "artificial seed repetition is forbidden. Same-seed example extracted identity alone is insufficient."),
            *inputs,
            "The change stays active. Archive only after both native gates and all integration tasks are "
            "complete and after the active PhyClone and CONIPHER changes are archived.",
            "## Reproduction", reproduction(tool)]
        for suffix, parts in (("adapter_validation", adapter), ("pilot", pilot_text)):
            texts[f"{tool}_{suffix}.md"] = "\n\n".join(parts).replace("|\n\n|", "|\n|") + "\n"
    return texts


def generate(root=ROOT, output=None):
    root = Path(root)
    destination = Path(output) if output else root / "reports"
    destination.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, content in report_text(root).items():
        path = destination / name
        path.write_text(content)
        paths.append(path)
    return paths


def main(argv=None):
    import pairtree_orchard_panel
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    pairtree_orchard_panel.check(read(args.root / "manifests/pairtree_orchard_panel.json"), args.root)
    for path in generate(args.root, args.output):
        print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
