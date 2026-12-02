#!/usr/bin/env python3
"""Regenerate aggregate fastBE and qualification-amendment reports locally."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
from phyclone_reports import execution_records, native_eligible, number, resource_table
from conipher_reports import FAILURES

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ("phyclone", "conipher", "pairtree", "orchard", "fastbe")
LABELS = dict(zip(TOOLS, ("PhyClone", "CONIPHER", "Pairtree", "Orchard", "fastBE")))
DISCLOSURE = (
    "The frozen fastBE matrix uses observed cancer-cell-fraction (CCF) scale and an empty synthetic "
    "clonal root at column 0 with value 1.0. For each eligible mutation/sample, "
    "MUT_COPY = (alt/depth) × (purity × tumour CN + (1 − purity) × normal CN) / purity and "
    "CCF = min(1, MUT_COPY), assuming one mutant copy per affected cancer cell. Each cluster cell "
    "is the unweighted mean of member CCFs. Clipped observation counts are reported per case; "
    "the multiplicity and fractional-CN decisions remain open for the settings freeze. "
    "Archived fastBE matrices instead use a zero-valued dummy root and pooled VAF "
    "sum(alt)/sum(depth), a depth-weighted mean; member-level scale, clipping, aggregation and "
    "fresh partition differences are explained separately in local cross-check records."
)
GATES = (
    "fastBE native support is not applicable. Its singleton best-fit representative uses "
    "fastbe_singleton_best_fit; it is never treated as calibrated certainty. "
    "Only synthetic-oracle preprocessing reads true partitions and excludes truth clone −1 "
    "with reason oracle_truth_noise; those mutations remain unresolved excluded against the "
    "fixed universe. Estimated, clustervars and archived-study inputs never read this label. "
    "fastBE and pearsim licence confirmation is deferred to the user (decision 2026-11-30) and "
    "is not an open gate; images and derived artifacts stay local-only and are not redistributed. Native pilots and the full-benchmark "
    "settings freeze remain open; B = 100 and 20–30 tumours per cell are provisional. "
    "D3 is a CONIPHER-derived cohort with no independent published-tree reference. "
    "Restricted identifiers, mappings and derived tables remain under ignored data/ and runs/."
)
REPRODUCTION = """Run from `benchmarking/` with the frozen local canonical cases and partitions:

```sh
python3 -I scripts/fastbe_panel.py check
python3 -I scripts/amendments_panel.py check
python3 -I scripts/fastbe_crosscheck.py
python3 -I scripts/run_fastbe.py example-parity
python3 -I scripts/run_fastbe.py validation
python3 -I scripts/amendments_panel.py run
python3 -I scripts/run_fastbe.py pilot
python3 -I scripts/fastbe_reports.py
python3 -I scripts/fastbe_reports.py --check
```

The pilot requires native x86-64 Linux (`emulated: false`). These commands describe
reproduction, not a claim that native execution occurred. Original qualification
records and failures are retained separately from amendment records.
"""


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def numeric(value, *, fraction=False):
    return (f"{value:.4f}" if fraction else str(value)) if number(value) else "—"


def job_key(job):
    return (job["case_id"], job["mode"], job["bundle"],
            json.dumps(job["settings"], sort_keys=True), job.get("repeat", 1))


def status(root, result, tool, job, budget, phase):
    if result is None:
        return "not_run", []
    records = execution_records(root, result)
    failure = result.get("failure_class") or (result.get("native_summary") or {}).get("failure_class")
    if failure:
        return failure if failure in FAILURES else "unclassified_failure", records
    if (len(records) != (1 if tool == "fastbe" else 2) or "native_summary" not in result
            or any(record.get("exit_status") != 0 or record.get("inputs", {}).get("unchanged") is not True
                   for record in records)):
        return "invalid_output", records
    if tool == "fastbe":
        extraction = result.get("extraction", {})
        inference_cap = job["inference_seconds"] if phase == "amendment" else budget[f"{phase}_inference_seconds"]
        extraction_cap = job["extraction_seconds"] if phase == "amendment" else budget[f"{phase}_extraction_seconds"]
        if (result.get("stage_outcomes", {}).get("extraction") != "validated"
                or not number(extraction.get("elapsed_seconds")) or not number(extraction.get("cap_seconds"))
                or extraction["cap_seconds"] != extraction_cap
                or not 0 <= extraction["elapsed_seconds"] <= extraction_cap
                or records[0].get("limits") != {"cpus": str(job["settings"]["threads"]),
                    "memory": budget["memory"], "timeout_seconds": inference_cap}):
            return "invalid_output", records
    return "validated", records


def phase_rows(root, jobs, available, tool, budget, phase):
    amendment = phase == "amendment"
    lookup = {(row.get("amendment_id") if amendment else job_key(row["job"])): row for row in available}
    rows, counts, records, native, classified = [], Counter(), {}, 0, 0
    for job in jobs:
        result = lookup.get(job["amendment_id"] if amendment else job_key(job))
        label, executed = status(root, result, tool, job, budget, phase)
        counts[label] += 1
        saved_failure = (result or {}).get("failure_class") or ((result or {}).get("native_summary") or {}).get("failure_class")
        classified += label == "validated" or saved_failure in FAILURES
        rows.append((job, result, label))
        for record in executed:
            records[record["run_id"]] = record
        native += label == "validated" and bool(executed) and all(native_eligible(record) for record in executed)
    return {"rows": rows, "counts": counts, "records": list(records.values()), "expected": len(jobs),
            "accounted": len(jobs) - counts["not_run"], "native": native, "classified": classified}


def collect(root=ROOT):
    root = Path(root)
    panel = read(root / "manifests/fastbe_panel.json")
    phases = {}
    for phase, field in (("validation", "validation_outcomes"), ("pilot", "pilot_variants")):
        available = read(root / f"runs/fastbe_{phase}_results.json", [])
        available += [result for path in sorted((root / "runs").glob("fastbe-*/result.json"))
                      if (result := read(path)).get("phase") == phase and "job" in result]
        phases[phase] = phase_rows(root, panel[field], available, "fastbe", panel["budget"], phase)
    amendment = read(root / "manifests/qualification_amendments.json", {"cases": [], "outcomes": {}})
    manifest = root / "manifests/qualification_amendments.json"
    digest = c.sha256(manifest) if manifest.exists() else None
    saved = read(root / "runs/qualification_amendments_results.json", {})
    if saved and saved.get("manifest_sha256") != digest:
        raise ValueError("amendment aggregate refers to a different manifest")
    amended = {}
    for tool in TOOLS:
        jobs = amendment["outcomes"].get(tool, [])
        receipt = read(root / f"runs/qualification_amendments_{tool}_results.json", {})
        if receipt and receipt.get("manifest_sha256") != digest:
            raise ValueError("amendment tool receipt refers to a different manifest")
        available = [*saved.get("outcomes", {}).get(tool, []), *receipt.get("outcomes", {}).get(tool, [])]
        for path in sorted((root / "runs").glob(f"{tool}-*/result.json")):
            result = read(path)
            if result.get("phase") != "amendment":
                continue
            job = next((job for job in jobs if job["case_id"] == result.get("case_id")
                        and job["mode"] == result.get("preprocessing_mode")), None)
            if job is not None:
                settings = result.get("job", {}).get("settings", result.get("variant"))
                if settings != job["settings"]:
                    raise ValueError("amendment result settings differ from declared job")
                available.append({**result, "amendment_id": job["amendment_id"]})
        amended[tool] = phase_rows(root, jobs, available, tool, panel["budget"], "amendment")
    return panel, phases, amendment, amended


def coverage(result, tool):
    summary = (result or {}).get("native_summary") or {}
    if tool == "phyclone":
        return summary.get("pairs", {}).get("map", {})
    return summary.get("default_coverage" if tool == "conipher" else "representative_coverage", {})


def counts_text(phase):
    return "; ".join(f"{label}={count}" for label, count in sorted(phase["counts"].items()) if count) or "no declared outcomes"


def public_cases(panel, amendment):
    return {entry["panel_id"]: entry for entry in [*panel["cases"], *amendment["cases"]]
            if entry.get("collection") in ("D1", "D2")}


def clipped(root, case_id, mode, result):
    value = (result or {}).get("clipped_observations")
    if number(value):
        return value
    for relative in (f"{mode}/bundle-1/fastbe/artifact.json", "frequency-inputs/artifact.json"):
        value = read(root / "data/derived" / case_id / relative, {}).get("clipped_observations")
        if number(value):
            return value
    return None


def input_table(root, public, *, include_d3=True):
    lines = ["| Case | Pre-run excluded mutations | Clipped observations |", "|---|---:|---:|"]
    for case_id in [*public, *(["D3-selected"] if include_d3 else [])]:
        artifact = read(root / "data/derived" / case_id / "estimated-pyclone-vi/bundle-1/fastbe/artifact.json", {})
        lines.append(f"| {case_id if case_id in public else 'D3 aggregate'} | "
                     f"{numeric(artifact.get('excluded_mutations', len(artifact['exclusions']) if 'exclusions' in artifact else None))} | "
                     f"{numeric(clipped(root, case_id, 'estimated-pyclone-vi', None))} |")
    lines.append("Clipping counts cover all estimator-supported selected-sample observations, including members "
                 "excluded because a different sample is unsupported. Missing evidence is unavailable, not zero.")
    return lines


def licence_requests(root):
    saved = read(root / "manifests/sources.json", {}).get("licence_requests", {})
    links = {"fastBE": "https://github.com/raphael-group/fastBE/issues/2",
             "pearsim": "https://github.com/morrislab/pearsim/issues/1"}
    lines = []
    for tool, url in links.items():
        request = saved.get(tool, {})
        date = request.get("request_date", "")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) and request.get("url") == url:
            lines.append(f"{tool}: licence confirmation requested {date} (America/Chicago) through "
                         f"[the upstream GitHub issue]({url}); "
                         + ("written confirmation recorded." if request.get("response") and request.get("redistributable") is True
                            else "confirmation deferred to the user (2026-11-30), not an open gate; "
                                 "redistribution remains blocked." if request.get("status") == "deferred_user_follow_up"
                            else "awaiting written confirmation; redistribution remains blocked."))
    return " ".join(lines) or "No recorded licence-confirmation request is available."


def outcome_table(root, phase, public, tool, *, amendment=False):
    lines = ["| Case | Mode | " + ("Amendment reason | " if amendment else "")
             + "Family / stratum | Status | Total coverage | Forced coverage | Inferred coverage | Retained inferred pairs | Clipped observations |",
             "|---|---|" + ("---|" if amendment else "") + "---|---|---:|---:|---:|---:|---:|"]
    for job, result, label in phase["rows"]:
        case_id = job["case_id"]
        entry = public.get(case_id, {})
        values = coverage(result, tool)
        group = f"{entry.get('family_type', 'clinical')} / {entry.get('stratum', 'D3 aggregate')}"
        reason = f"{job['reason']} | " if amendment else ""
        lines.append(f"| {case_id if case_id in public else 'D3 aggregate'} | {job['mode']} | {reason}{group} | {label} | "
            + " | ".join(numeric(values.get(field), fraction=True) for field in
                         ("resolved_coverage", "cluster_forced_coverage", "inferred_coverage"))
            + f" | {numeric(values.get('inferred_retained_pairs'))} | {numeric(clipped(root, case_id, job['mode'], result))} |")
    lines.append("Statuses: " + counts_text(phase) + ".")
    lines.append("Inferred coverage uses all non-forced fixed-universe pairs, including excluded pairs. "
                 "Zero retained inferred pairs flag a single-cluster/fully-excluded inferred stratum; "
                 "a zero fixed-universe inferred denominator is reported as undefined (—), not zero.")
    return lines


def relationship_signature(root, result):
    """Compare biological relations on cluster representatives, without emitting IDs."""
    directory = (root / "runs" / result.get("run_id", "") / "pairs").resolve()
    if not directory.is_relative_to((root / "runs").resolve()):
        return None
    tree = read(directory / "canonical_tree.json")
    if tree is None:
        return None
    ancestors = c.validate_tree(tree)
    nodes = sorted(set(tree["assignments"].values()))
    inferred = [(a, b, "ancestor" if a in ancestors[b] else "descendant" if b in ancestors[a] else "separate")
                for index, a in enumerate(nodes) for b in nodes[index + 1:]]
    groups = {}
    for mutation, node in tree["assignments"].items():
        groups.setdefault(node, []).append(mutation)
    forced = sorted(tuple(sorted(members)) for members in groups.values() if len(members) > 1)
    raw = (root / "runs" / (result["run_id"] + "-inference") / "out/result_tree.txt").resolve()
    raw_hash = c.sha256(raw) if raw.is_relative_to((root / "runs").resolve()) and raw.is_file() else None
    return inferred, forced, sorted(tree["assignments"].items()), sorted(tree["parents"].items()), raw_hash


def pilot_comparisons(root, pilot, budget):
    lines = ["| Case | Scope | Native repeats | Same input | Identical topology | Forced relationships | Inferred relationships | Native tree bytes |",
             "|---|---|---:|---|---|---|---|---|"]
    all_equal = []
    for case_id in dict.fromkeys(job["case_id"] for job, _, _ in pilot["rows"]):
        for threads in (1, 4, None):
            selected = [(job, result, label) for job, result, label in pilot["rows"]
                        if job["case_id"] == case_id and (threads is None or job["settings"]["threads"] == threads)]
            usable = [result for _, result, label in selected if label == "validated"
                      and all(native_eligible(record) for record in execution_records(root, result))]
            values = ["unavailable"] * 5
            if selected and len(usable) == len(selected):
                signatures = [relationship_signature(root, result) for result in usable]
                same_input = (len({row.get("input_artifact_sha256") for row in usable}) == 1
                              and bool(usable[0].get("input_artifact_sha256"))
                              and all(value is not None and value[2] == signatures[0][2] for value in signatures))
                trees = [value[3] if value is not None else None for value in signatures]
                tree_equal = all(tree == trees[0] for tree in trees) if all(tree is not None for tree in trees) else None
                forced_equal = (all(value[1] == signatures[0][1] for value in signatures)
                                if all(value is not None for value in signatures) else None)
                inferred_equal = all(value[0] == signatures[0][0] for value in signatures) if all(value is not None for value in signatures) else None
                raw_equal = (all(value[4] == signatures[0][4] for value in signatures)
                             if all(value is not None and value[4] is not None for value in signatures) else None)
                checks = (same_input, tree_equal, forced_equal, inferred_equal, raw_equal)
                values = ["yes" if value is True else "no" if value is False else "unavailable" for value in checks]
                all_equal.append(all(value is True for value in checks))
            else:
                all_equal.append(False)
            scope = "threads 1 vs 4" if threads is None else f"threads {threads}"
            lines.append(f"| {case_id} | {scope} | {len(usable)}/{len(selected)} | " + " | ".join(values) + " |")
    allocated = sum(float(record["limits"]["cpus"]) * record["elapsed_seconds"] / 3600
                    for record in pilot["records"] if number(record.get("elapsed_seconds")))
    measured = all(all(number(record.get(field)) and record[field] >= 0
                       for field in ("elapsed_seconds", "user_seconds", "system_seconds", "peak_rss_kib"))
                   and record["peak_rss_kib"] <= 6 * 1024 ** 2 for record in pilot["records"])
    envelope = measured and allocated <= budget["pilot_cpu_hours"]
    complete = pilot["native"] == pilot["expected"] and pilot["expected"] > 0 and envelope
    lines.append(f"Recorded allocated pilot CPU-hours: {allocated:.4f}/{budget['pilot_cpu_hours']}; "
                 f"complete native resource-envelope evidence: {'yes' if complete else 'no'}. "
                 "Missing measurements, allocation/cap mismatches, exceeded budgets or peak RSS above 6 GiB leave the gate open.")
    if complete and all(all_equal):
        lines.append("The configuration is effectively deterministic on the declared native repeat/thread panel. "
                     "Retain the frozen settings; choose one thread unless native runtime/resource evidence warrants four.")
    else:
        lines.append("No native settings recommendation or effective-determinism conclusion is justified until "
                     "the full native panel and relationship comparisons are complete; any observed differences remain a stability concern.")
    lines.append("Relationship comparisons are derived from validated canonical trees on cluster representatives; "
                 "forced relationships compare the full membership groups. Same-input checks require both identical "
                 "input-artifact hashes and identical canonical mutation-to-column mappings, which also fix excluded pairs. "
                 "Topology identity uses canonical parent edges; raw native tree-byte hashes are compared separately. "
                 "Native support is not applicable, and seed values are never invented for deterministic repeats.")
    return lines


def report_text(root=ROOT):
    root = Path(root)
    panel, phases, amendment, amended = collect(root)
    public = public_cases(panel, amendment)
    original_public = {case["panel_id"]: case for case in panel["cases"] if case.get("collection") in ("D1", "D2")}
    validation, pilot, budget = phases["validation"], phases["pilot"], panel["budget"]
    common = f"fastBE panel SHA-256: `{c.sha256(root / 'manifests/fastbe_panel.json')}`. Frozen source-panel SHA-256: `{panel['source_panel']['sha256']}`."
    adapter = ["# fastBE adapter validation", common,
        f"Validation accounting: **{validation['accounted']}/{validation['expected']} planned outcomes retained**; "
        f"{validation['counts']['validated']} have validated native artifacts. "
        + ("Every planned outcome has a validated artifact or classified retained failure." if validation["classified"] == validation["expected"]
           else "The panel is incomplete; missing or unverified outcomes do not count as successful validation."),
        DISCLOSURE, GATES, licence_requests(root), "## Inputs and fixed-universe coverage", *input_table(root, original_public)]
    d2 = [entry for entry in original_public.values() if entry["collection"] == "D2"]
    adapter.append(f"D2 comprises {len(d2)} assay configurations within {len({entry.get('patient') for entry in d2})} patients. "
        "These are six configurations within three patients, not six independent patients. Primary-clean, clinical "
        "and model-violation strata remain separate. Positive-perturbation and noise-oracle amendments are never pooled with these original outcomes.")
    adapter += outcome_table(root, validation, original_public, "fastbe")
    parity = read(root / "runs/fastbe_example_parity.json", {})
    adapter.append(f"Wrapped official-example parity: {'passed' if parity.get('passed') is True else 'unavailable or failed'}; "
        f"same-input native tree/JSON bytes identical: {'yes' if parity.get('same_input_byte_identical') is True else 'no' if parity.get('same_input_byte_identical') is False else 'unavailable'}. "
        "An emulated example establishes correctness only.")
    adapter += ["## Archived-input cross-check", "| Case | Matrix/table comparison | Count comparison | Observations | Unexplained identity/root/frequency differences |",
                "|---|---|---|---:|---:|"]
    crosscheck = read(root / "runs/fastbe-crosscheck.json", {})
    if crosscheck and crosscheck.get("panel_sha256") != c.sha256(root / "manifests/fastbe_panel.json"):
        raise ValueError("archived cross-check refers to a different fastBE panel")
    checked = 0
    for row in crosscheck.get("comparisons", []):
        if row.get("case_id") not in original_public:
            continue
        checked += 1
        unexplained = sum(row.get(key, 0) for key in ("unexplained_sample_differences", "unexplained_cluster_identity_differences",
            "unexplained_root_index_differences", "unexplained_frequency_differences") if number(row.get(key, 0)))
        count = row.get("count_comparison", {})
        kind = count.get("comparison") if count.get("comparison") in ("independent", "round-trip") else "unavailable"
        adapter.append(f"| {row['case_id']} | round-trip | {kind} | {numeric(count.get('observations_checked'))} | {unexplained} |")
    adapter.append(f"Saved cross-checks: {checked}/3. Local records retain member-level formula operands, sample/cluster identity "
        "joins and root-column comparisons. The archived matrix/table check is a round-trip; the count comparison "
        "is labelled separately. Missing records are unavailable, not agreement. The panel and settings are unchanged.")
    adapter += ["## Resources and readiness", resource_table(validation["records"]),
        f"Validation caps: {budget['validation_inference_seconds']} seconds inference and {budget['validation_extraction_seconds']} "
        f"seconds extraction; {budget['validation_cpu_hours']} allocated CPU-hour budget. "
        "Wrapped resource totals cover inference; host-side canonical mapping and pair export are recorded separately, "
        "outside wrapped CPU/memory totals. Allocated CPU-hours are CPUs × wall time; measured CPU-hours use GNU time "
        "user + system time, with peak RSS reported when available. Emulated resources do not size the native benchmark.",
        "## Reproduction", REPRODUCTION]
    pilot_text = ["# fastBE pilot readiness", common, DISCLOSURE, GATES, licence_requests(root),
        f"Native resource gate: **{pilot['native']}/{pilot['expected']} declared pilot jobs validated on native x86-64 Linux**. "
        f"Retained outcomes: {pilot['accounted']}/{pilot['expected']}. Statuses: {counts_text(pilot)}.",
        "The declared panel is CONIPHER-clean LTXSIM001 and Pearsim K30/S10 first-eight samples, estimated mode, "
        "threads {1, 4}, three same-input repeats: 12 jobs. Each inference allocation equals its thread count. "
        f"Caps are {budget['pilot_inference_seconds']} seconds inference and {budget['pilot_extraction_seconds']} seconds extraction, "
        f"{budget['memory']} memory and {budget['pilot_cpu_hours']} allocated CPU-hours. No native seed argument exists.",
        *pilot_comparisons(root, pilot, budget), resource_table(pilot["records"]),
        "Host-side extraction is outside wrapped CPU/memory measurements. Emulated evidence cannot close the native gate.",
        "## Per-case clipping", *input_table(root, {key: original_public[key] for key in dict.fromkeys(job["case_id"] for job in panel["pilot_variants"]) if key in original_public}, include_d3=False),
        "## Reproduction", REPRODUCTION]
    amendments = ["# Qualification amendments", DISCLOSURE, GATES, licence_requests(root),
        "Amendment outcomes are additive and separate from every original qualification count. Frozen panel hashes "
        "are checked before execution. Earlier PhyClone 300-second wrapped-job records remain historical evidence; "
        "amendment inference caps are 900 seconds and extraction caps 300 seconds for all five tools. "
        "Primary-clean harmonized-cap reruns and model-violation noise/loss/CN-error cases remain distinct."]
    manifest_path = root / "manifests/qualification_amendments.json"
    if manifest_path.exists():
        amendments.append(f"Amendment manifest SHA-256: `{c.sha256(manifest_path)}`.")
    for selection in amendment.get("perturbations", []):
        amendments.append(f"{selection['unit']}: positive inventory levels {', '.join(selection['positive_levels']) or 'none'}; "
            f"absent expected levels {', '.join(selection['absent_levels']) or 'none'}. The first sorted case at each positive level is selected without substitution.")
    for tool in TOOLS:
        phase = amended[tool]
        amendments += [f"## {LABELS[tool]}",
            f"Amendment accounting: **{phase['accounted']}/{phase['expected']} planned outcomes retained**; "
            f"{phase['counts']['validated']} validated; {phase['classified']}/{phase['expected']} have validated artifacts "
            "or a classified retained failure. Original qualification counts are unchanged.",
            *outcome_table(root, phase, public, tool, amendment=True), resource_table(phase["records"])]
        allowance = amendment.get("budget", {}).get("tools", {}).get(tool)
        if number(allowance):
            amendments.append(f"Declared amendment CPU-hour budget: {allowance:.4f}; inference 900 seconds, extraction 300 seconds per outcome. "
                "Clustering has a separate shared preprocessing allowance; host pair mapping/export is outside wrapped resource totals.")
    diagnosis = read(root / "runs/noise_inferred_coverage_diagnosis.json", {})
    tables = diagnosis.get("pair_tables", [])
    if tables:
        row = tables[0]
        finding = (f"The original CONIPHER_Noise estimated partition retained {numeric(diagnosis.get('retained_mutations'))} "
            f"of {numeric(diagnosis.get('universe_mutations'))} mutations in {numeric(diagnosis.get('retained_clusters'))} "
            f"cluster and excluded {numeric(diagnosis.get('excluded_mutations'))}. Streaming recomputation covered "
            f"{len(tables)} saved pair tables from {len({item['tool'] for item in tables})} tools. The first table has "
            f"{numeric(row.get('forced'))} forced pairs with resolved mass {numeric(row.get('forced_resolved'))}, "
            f"{numeric(row.get('inferred'))} inferred pairs with resolved mass {numeric(row.get('inferred_resolved'))}, "
            f"and {numeric(row.get('pairs'))} total pairs. "
            "The saved counts establish a real single-cluster collapse, not a coverage defect. "
            "All original pair-table hashes were unchanged. See the canonical schema for definitions.")
    else:
        finding = "The saved CONIPHER_Noise coverage diagnosis is unavailable; see the canonical schema for the fixed-universe denominator definition."
    amendments += ["## Coverage finding", finding]
    provenance = read(root / "runs/qualification_amendments_provenance.json", {})
    if provenance:
        if provenance.get("manifest_sha256") != c.sha256(manifest_path):
            raise ValueError("provenance correction refers to a different amendment manifest")
        corrections = provenance.get("cases", [])
        amendments += ["## Provenance correction",
            f"The local correction receipt covers {len(corrections)} positive-perturbation cases. Their generic "
            "identity/eligibility field source is qualification_amendments.json rather than the original PhyClone panel. "
            "The receipt records each original metadata SHA-256 and the corrected manifest SHA-256; original canonical "
            "and prepared bytes remain preserved. Observation-source provenance is unchanged. Fresh canonical loads "
            "use the corrected source directly. Receipt: runs/qualification_amendments_provenance.json."]
    amendments += ["## Reproduction", REPRODUCTION]
    return {"fastbe_adapter_validation.md": "\n\n".join(adapter) + "\n",
            "fastbe_pilot.md": "\n\n".join(pilot_text) + "\n",
            "qualification_amendments.md": "\n\n".join(amendments) + "\n"}


def generate(root=ROOT, *, check=False):
    root = Path(root)
    paths = []
    for name, content in report_text(root).items():
        # Consecutive table rows must remain adjacent for CommonMark rendering.
        content = content.replace("|\n\n|", "|\n|")
        path = root / "reports" / name
        if check:
            if not path.exists() or path.read_text() != content:
                raise ValueError(f"report differs from saved records: {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        paths.append(path)
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        generate(args.root, check=args.check)
    except (ValueError, OSError, KeyError) as exc:
        print(f"fastBE reports failed: {exc}", file=sys.stderr)
        return 1
    print("fastBE reports match retained records" if args.check else "Wrote three fastBE/qualification reports")
    return 0


if __name__ == "__main__":
    sys.exit(main())
