#!/usr/bin/env python3
"""Write aggregate-only PhyClone qualification reports from retained artifacts."""
from __future__ import annotations

import argparse
from collections import Counter
import itertools
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from canonical import MODES, sha256

ROOT = Path(__file__).resolve().parent.parent
FAILURES = {"unsupported_input", "preprocessing_failure", "invalid_output", "numerical_failure",
            "memory_limit", "timeout", "incomplete_uncertainty_extraction", "stability_concern"}
REPRODUCTION = """Run from `benchmarking/`, retaining restricted data and derived tables under ignored `data/` and `runs/`:

```sh
python3 -I scripts/check_manifest.py
python3 -I scripts/phyclone_panel.py check
python3 -I scripts/load_cases.py
python3 -I scripts/load_d3.py
python3 -I scripts/run_phyclone.py validation
python3 -I scripts/run_phyclone.py pilot
python3 -I scripts/phyclone_reports.py
python3 -I -m unittest discover -s tests
openspec validate validate-phyclone-adapters-and-pilot --strict
```

The pilot command requires native x86-64 Linux. Listed commands are reproduction instructions, not a claim that all checks passed. Existing runs are verified and reused; failed executions and partial artifacts remain local. For a repeated D3 loader check, choose a new `--run-id` or explicitly add `--force` to `load_d3.py`.
"""


def read_json(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def key(result):
    variant = result.get("variant", {})
    return (result.get("case_id"), result.get("preprocessing_mode"), bool(result.get("naive")),
            *(variant.get(name) for name in ("seed_bundle", "num_chains", "burnin", "num_iters")))


def expected_runs(panel, phase):
    if phase == "validation":
        entries = [*panel["cases"], {"panel_id": "D3-selected", "preprocessing_modes": ["estimated-pyclone-vi"]}]
        for entry in entries:
            for mode in entry["preprocessing_modes"]:
                yield {"case_id": entry["panel_id"], "preprocessing_mode": mode, "naive": False,
                       "variant": panel["validation_variant"]}
            if entry.get("naive_check"):
                yield {"case_id": entry["panel_id"], "preprocessing_mode": "estimated-pyclone-vi", "naive": True,
                       "variant": panel["validation_variant"]}
    else:
        variants = panel["pilot_variants"]
        for case, bundle, chains, effort in itertools.product(variants["cases"], variants["seed_bundles"],
                                                             variants["num_chains"], variants["iterations"]):
            yield {"case_id": case, "preprocessing_mode": "estimated-pyclone-vi", "naive": False,
                   "variant": {"seed_bundle": bundle, "num_chains": chains,
                               "burnin": effort["burnin"], "num_iters": effort["num_iters"]}}


def native_eligible(record):
    host = record.get("host", {})
    return (record.get("emulated") is False and host.get("os") == "Linux"
            and host.get("arch") in ("amd64", "x86_64") and record.get("container_arch") in ("amd64", "x86_64"))


def execution_records(root, result):
    records = []
    for name in result.get("execution_records", []):
        path = (root / name).resolve()
        if not path.is_relative_to((root / "runs").resolve()):
            return []
        value = read_json(path)
        if value is None:
            return []
        records.append(value)
    return records


def status(root, result):
    if result is None:
        return "not_run", []
    records = execution_records(root, result)
    failure = result.get("failure_class") or result.get("native_summary", {}).get("failure_class")
    if failure:
        return failure if failure in FAILURES else "unclassified_failure", records
    if len(records) != 2 or "native_summary" not in result:
        return "invalid_output", records
    if any(record.get("exit_status") != 0 or record.get("inputs", {}).get("unchanged") is not True for record in records):
        return "invalid_output", records
    return "validated", records


def collect(root):
    root = Path(root)
    panel = read_json(root / "manifests/phyclone_panel.json")
    results = {"validation": {}, "pilot": {}}
    for phase in results:
        for result in read_json(root / f"runs/phyclone_{phase}_results.json", []):
            results[phase][key(result)] = result
    for path in sorted((root / "runs").glob("phyclone-*/result.json")):
        result = read_json(path)
        if result.get("phase") in results:
            results[result["phase"]][key(result)] = result
    phases = {}
    for phase, available in results.items():
        expected = list(expected_runs(panel, phase))
        rows, counts, records = [], Counter(), {}
        native = 0
        for planned in expected:
            result = available.get(key(planned))
            label, executed = status(root, result)
            counts[label] += 1
            rows.append((planned, result, label))
            for record in executed:
                records[record["run_id"]] = record
            native += label == "validated" and bool(executed) and all(native_eligible(record) for record in executed)
        phases[phase] = {"rows": rows, "counts": counts, "records": list(records.values()),
                         "expected": len(expected), "native": native,
                         "accounted": len(expected) - counts["not_run"],
                         "all_validated": counts["validated"] == len(expected),
                         "native_complete": native == len(expected)}
    return panel, phases


def resource_table(records):
    lines = ["| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |",
             "|---|---:|---:|---:|---:|---:|"]
    groups = {"Emulated (correctness only)": [], "Native x86-64 Linux": [], "Other / unknown": []}
    for record in records:
        name = "Native x86-64 Linux" if native_eligible(record) else "Emulated (correctness only)" if record.get("emulated") is True else "Other / unknown"
        groups[name].append(record)
    for name, group in groups.items():
        if not group:
            continue
        wall = sum(record["elapsed_seconds"] for record in group if number(record.get("elapsed_seconds")))
        allocation = sum(float(record["limits"]["cpus"]) * record["elapsed_seconds"] for record in group if number(record.get("elapsed_seconds"))) / 3600
        cpu_values = [record["user_seconds"] + record["system_seconds"] for record in group
                      if number(record.get("user_seconds")) and number(record.get("system_seconds"))]
        rss = [record["peak_rss_kib"] / 1024 for record in group if number(record.get("peak_rss_kib"))]
        cpu, peak = f"{sum(cpu_values) / 3600:.4f}" if cpu_values else "unavailable", f"{max(rss):.1f}" if rss else "unavailable"
        lines.append(f"| {name} | {len(group)} | {wall:.2f} | {allocation:.4f} | {cpu} | {peak} |")
    if not records:
        lines.append("| No retained executions | 0 | — | — | — | — |")
    return "\n".join(lines)


def report_text(root):
    root = Path(root)
    panel, phases = collect(root)
    validation, pilot = phases["validation"], phases["pilot"]
    public = {entry["panel_id"]: entry for entry in panel["cases"] if entry.get("collection") in ("D1", "D2")}
    manifest_hash = sha256(root / "manifests/phyclone_panel.json")
    common = (f"Panel manifest SHA-256: `{manifest_hash}`. Selection follows identifiers and metadata; archived pass/fail status and accuracy do not select cases. "
              "D1 archived cases are qualification material; fresh held-out simulation experiments remain required.")
    adapter = ["# PhyClone adapter validation", common,
               f"Validation accounting: **{validation['accounted']}/{validation['expected']} planned case/mode/configuration runs retained**; "
               f"{validation['counts']['validated']} have validated native artifacts. "
               + ("Every planned run has a result." if validation["accounted"] == validation["expected"] else "The panel is incomplete; missing runs do not count as successful validation."),
               "## Canonical data and exclusions",
               "Counts, purity and copy number come from observation sources. Evaluation records stay separate; oracle inputs use explicitly labelled clusters and observation-derived prevalence or the declared global loss prior. Fractional CN is excluded with its source value retained, never rounded. Exclusions retain the fixed mutation universe and unresolved pair denominators.",
               "| Case | Mutations | Selected samples | Unsupported-CN observations | Unsupported-CN mutations | Pre-run excluded mutations |",
               "|---|---:|---:|---:|---:|---:|"]
    loaded = 0
    for case, entry in public.items():
        metadata = read_json(root / "data/canonical" / case / "metadata.json")
        artifact = read_json(root / "data/derived" / case / "estimated-pyclone-vi/bundle-1/artifact.json", {})
        if metadata is None:
            adapter.append(f"| {case} | not loaded | — | — | — | — |")
            continue
        loaded += 1
        loading = metadata.get("loading_summary", {})
        adapter.append(f"| {case} | {len(metadata['universe']['mutations'])} | {len(metadata['universe']['samples'])} | "
                       f"{loading.get('unsupported_cn_observations', 0)} | {loading.get('unsupported_cn_mutations', 0)} | {artifact.get('excluded_mutations', 'unavailable')} |")
    d2 = [entry for entry in public.values() if entry["collection"] == "D2"]
    adapter.append(f"D1/D2 canonical cases loaded: {loaded}/{len(public)}. HGSOC is nested as {len({entry['patient'] for entry in d2})} patients with {len(d2)} assay configurations; configurations are not independent patients. CONIPHER noise is a model-violation stratum despite its acquisition inventory label. FS-CRP is PhyClone-originated and is reported separately.")
    zero_loss = any(entry.get("unit") == "FS-CRP_Loss" and "loss_prop_0.0" in entry.get("case", "") for entry in public.values())
    zero_cn = any(entry.get("unit") == "Copy_Number_Error" and "error_0.0" in entry.get("case", "") for entry in public.values())
    if zero_loss and zero_cn:
        adapter.append("Literal sorted selection picks loss 0.0 and CN-error 0.0 controls. Positive-perturbation robustness is not established by this panel. The prespecified cases are retained without replacement.")
    hard = next((case for case, entry in public.items() if entry.get("role") == "hard-case" or case in panel["pilot_variants"]["cases"] and entry.get("K") == "30"), None)
    hard_check = read_json(root / "data/canonical" / hard / "evaluation/evaluation.json", {}).get("hard_case_validation") if hard else None
    if hard_check:
        adapter.append(f"The hard case has {hard_check['biological_clones']} biological clones excluding artificial root 0 and eight prespecified samples. "
                       f"{len(hard_check['zero_clonal_prevalence_clones'])} clones have exactly zero clonal prevalence throughout the subset; "
                       f"{len(hard_check['zero_cellular_prevalence_clones'])} have exactly zero cellular prevalence. This is a timing/stability case, not an accuracy experiment.")
    else:
        adapter.append("Hard-case clone/root/subset verification is not yet available; its gate remains open.")
    d3 = read_json(root / "data/canonical/D3-selection.json", {}).get("aggregates", {})
    if d3:
        adapter.append(f"D3 aggregate selection: {d3.get('eligible_regions', 0)} eligible regions, {d3.get('mutations', 0)} mutations and {d3.get('observations', 0)} observation-grid rows; "
                       f"{d3.get('measured_zero_alt', 0)} measured zero-alternate rows, {d3.get('missing_observations', 0)} missing rows and {d3.get('excluded_observations', 0)} excluded rows. Resolved identifiers and derived tables remain local.")
    else:
        adapter.append("D3 aggregate selection evidence is not yet available; its gate remains open.")
    checks = read_json(root / "data/validation/phyclone_input_crosscheck.json", [])
    if isinstance(checks, dict):
        checks = checks.get("checks", checks.get("crosschecks", []))
    checks = [check for check in checks if check.get("case_id") in public]
    adapter += ["## Input cross-check and configuration",
                f"Archived-input cross-check records: {len(checks)}; {sum(check.get('rows_checked', 0) for check in checks)} observation rows checked; "
                f"{sum(sum(check.get('differences', {}).values()) for check in checks)} field/key differences. Missing cross-check records are not evidence of agreement.",
                "Observed coordinates, counts, CN and purity are compared with archived `phyclone_outliers` inputs. Cluster differences are intentional across estimated, oracle, archived HGSOC study and clustervars sensitivity modes. Unsupported CN and missing/zero-major-CN exclusions are accounted before inference."]
    configuration = panel["phyclone_settings"]["outlier_configuration"]
    frozen = configuration.get("status") == "frozen-after-input-cross-check"
    adapter.append("Primary outlier configuration: " + (f"frozen after cross-check as `--assign-loss-prob --outlier-prob {configuration.get('outlier_prob', 0.001):g} --high-loss-prob {configuration.get('high_loss_prob', 0.4):g}`. "
                   "Observation-derived chrom and estimated/study cluster prevalence feed loss assignment; oracle/clustervars use the labelled global prior. The naive FS-CRP check is separate." if frozen else "not yet frozen; configuration gate remains open."))
    adapter.append("Historical flag uncertainty (manifest): " + configuration.get("archived_flag_uncertainty", "Original archived command flags are unavailable. The choice follows the pinned README and available chrom/cellular_prevalence columns; identical historical settings are not established."))
    adapter += ["## Native artifacts and retained failures",
                "| Case | Preprocessing | Configuration | Status | Retained samples | Native-support coverage | Forced coverage | Inferred coverage | Forced pairs | Inferred pairs |",
                "|---|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for planned, result, label in validation["rows"]:
        case = planned["case_id"] if planned["case_id"] in public else "D3 aggregate"
        mode = planned["preprocessing_mode"] if planned["preprocessing_mode"] in MODES else "unknown mode"
        summary = (result or {}).get("native_summary", {})
        pairs = summary.get("pairs", {}).get("native_support", {})
        coverage = pairs.get("resolved_coverage")
        forced, inferred = pairs.get("cluster_forced_coverage"), pairs.get("inferred_coverage")
        adapter.append(f"| {case} | {mode} | {'naive' if planned['naive'] else 'primary'} | {label} | "
                       f"{summary.get('denominator', '—')} | {f'{coverage:.4f}' if number(coverage) else '—'} | "
                       f"{f'{forced:.4f}' if number(forced) else '—'} | {f'{inferred:.4f}' if number(inferred) else '—'} | "
                       f"{pairs.get('cluster_forced_pairs', '—')} | {pairs.get('inferred_pairs', '—')} |")
    adapter.append("Statuses: " + "; ".join(f"{name}={count}" for name, count in sorted(validation["counts"].items()) if count) + ".")
    for planned, result, label in validation["rows"]:
        if planned["case_id"] in public and label == "unsupported_input":
            reason = re.fullmatch(r"synthetic oracle unsupported: ([0-9]+) mutations have no true biological clone \(-1\); universe retained",
                                  (result or {}).get("failure_detail", ""))
            if reason:
                adapter.append(f"The noise-case oracle is unsupported because {reason[1]} exported mutations have no true biological clone. "
                               "Their evaluation assignment -1 is not exported as a biological input cluster. The full universe remains unresolved for this failed oracle run; estimated-input inference is separate.")
    if validation["counts"]["timeout"]:
        adapter.append(f"Timeouts retain partial artifacts under the declared {panel['budget']['validation_safety_limit_seconds']}-second limit per wrapped job. "
                       "Emulated timeout evidence does not establish native capacity.")
    retries = read_json(root / "runs/phyclone_preprocessing_retries.json", [])
    study_retries = sum(item.get("case_id") in public and item.get("mode") == "archived-hgsoc-study" for item in retries)
    if study_retries:
        adapter.append(f"The adapter initially rejected observed HGSOC cluster-prevalence estimates above 1 in {study_retries} configurations. "
                       "The check now matches the pinned native input schema: finite, nonnegative estimates are preserved without clamping. Original failed attempts remain in ignored retry archives.")
    adapter += ["Native support uses post-burn-in stored-sample counts with the full denominator. `log_p` is not a probability. MAP follows native joint-likelihood selection; consensus retains its separately labelled native joint-likelihood weighting. Artificial root is excluded; clone -1 is unresolved lost/outlier. Forced-cluster and inferred-pair coverage remain separate. Failed cases keep unresolved run_failed mass. See [verified source semantics](../docs/phyclone_trace_semantics.md).",
                "## Correctness versus readiness",
                "Unit fixtures and image-level checks establish adapter behavior; the validation table records actual successful artifacts and retained failures. "
                + ("All planned native artifacts validated." if validation["all_validated"] else "Some planned artifacts are missing or failed, so complete panel artifact validation remains open."),
                resource_table(validation["records"]),
                "This resource table covers retained inference and summary jobs; preprocessing resources remain in their local wrapper records. Resource numbers on emulation are correctness evidence only. Seed/chain stability, native capacity and inference-setting recommendations remain separate pilot gates. "
                "Full-benchmark B = 100 and 20–30 tumours per cell remain provisional pending comparator pilots. fastBE and pearsim licence restrictions remain listed in the [foundation status](foundation_status.md).",
                "## Reproduction", REPRODUCTION]
    verification = read_json(root / "runs/phyclone_unit_checks.json", {})
    suite, spec = verification.get("unit_tests", {}), verification.get("openspec", {})
    if suite.get("status") == "passed" and suite.get("exit_status") == 0 and type(suite.get("tests_run")) is int:
        adapter.insert(-2, f"Recorded integration verification: **{suite['tests_run']} unit tests passed**, including the acquisition suite. "
                       + ("Strict OpenSpec validation passed." if spec.get("status") == "passed" and spec.get("exit_status") == 0 else "Strict OpenSpec validation has no passing receipt."))
    variants = panel["pilot_variants"]
    pilot_text = ["# PhyClone pilot readiness", common,
                  f"Native resource gate: **{pilot['native']}/{pilot['expected']} planned pilot variants validated on native x86-64 Linux**. "
                  + ("Native resource records are complete; stability assessment is still required." if pilot["native_complete"] else "The gate is open; no native capacity or inference settings are recommended."),
                  f"The prespecified pilot contains {len(variants['cases'])} representative/hard cases, {len(variants['seed_bundles'])} seed bundles, "
                  f"chain variants {', '.join(str(value) for value in variants['num_chains'])}, and {len(variants['iterations'])} iteration efforts. "
                  f"Budget: {panel['budget']['pilot_cpu_hours']} allocated CPU hours, safety limit {panel['budget']['pilot_safety_limit_seconds']} seconds per wrapped job, memory {panel['budget']['memory']}. CPUs equal chain count; numerical libraries use one thread.",
                  "## Adapter correctness",
                  f"Validation accounting is {validation['accounted']}/{validation['expected']}; {validation['counts']['validated']} runs have validated artifacts. "
                  "See [adapter validation](phyclone_adapter_validation.md) for exclusions, failures and support semantics. Emulated validation cannot establish native resource needs.",
                  "## Inference stability",
                  f"Pilot results retained: {pilot['accounted']}/{pilot['expected']}; native eligible: {pilot['native']}. "
                  "Search stability has not been established. Cross-run MAP/relationship variation by seed, chain count and effort, separated into forced-cluster and inferred pairs, still requires the native pilot assessment. "
                  "Available per-chain iteration, log-score and concentration ranges are diagnostics rather than a convergence proof. No chain/iteration recommendation is made from the correctness run.",
                  resource_table(pilot["records"]),
                  "Timeouts and unavailable peak-RSS readings remain recorded; missing measurements are not treated as zero. Allocated CPU hours use CPUs × wall time; measured CPU hours use GNU time user + system time where available.",
                  "## Full-benchmark readiness",
                  "Open gates include native representative/hard-case timing and stability, comparator adapters/pilots, and fresh held-out simulations. fastBE/pearsim licence confirmation is deferred to the user and is not a gate; those artifacts stay local-only. "
                  "B = 100 and 20–30 tumours per cell remain provisional. PhyClone qualification alone does not freeze comparator settings or full-benchmark capacity. "
                  "Archived D1 qualification cases do not replace the fresh simulation grid. D3 identifiers and derived tables remain confined to ignored local paths.",
                  "## Reproduction", REPRODUCTION]
    return tuple("\n\n".join(parts).replace("|\n\n|", "|\n|") + "\n" for parts in (adapter, pilot_text))


def generate(root=ROOT, output=None):
    root, destination = Path(root), Path(output) if output else Path(root) / "reports"
    texts = report_text(root)
    destination.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in zip(("phyclone_adapter_validation.md", "phyclone_pilot.md"), texts):
        path = destination / name
        path.write_text(text)
        paths.append(path)
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    for path in generate(args.root, args.output):
        print(f"wrote {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
