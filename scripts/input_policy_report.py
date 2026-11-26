"""Render the public input-policy report from local qualification artifacts."""
from collections import Counter
from pathlib import Path
import re

from canonical import MODES, policy_root
from conipher_reports import FAILURES
from fastbe_reports import LABELS, TOOLS, coverage
from phyclone_reports import execution_records, number, read_json


COVERAGE_FIELDS = ("resolved_coverage", "cluster_forced_coverage", "inferred_coverage")


def _identity(entry):
    case_id, mode = entry["case_id"], entry["mode"]
    if not re.fullmatch(r"D[12]-[a-zA-Z0-9_.-]+", case_id) or mode not in MODES:
        raise ValueError("the public input-policy report requires a declared D1/D2 case and mode")
    return case_id, mode


def _counts(*values):
    return " / ".join(str(value) if type(value) is int and value >= 0 else "—" for value in values)


def _coverage(values):
    return " / ".join(f"{value:.4f}" if number(value) and 0 <= value <= 1 else "—"
                      for value in map(values.get, COVERAGE_FIELDS))


def _row(*values):
    return "| " + " | ".join(str(value) for value in values) + " |"


def _case_data(root, case_id, policy):
    canonical = root / policy_root("canonical", policy) / case_id
    derived = root / policy_root("derived", policy) / case_id
    metadata = read_json(canonical / "metadata.json", {})
    loading = metadata.get("loading_summary", {})
    universe = set(metadata.get("universe", {}).get("mutations", []))
    evaluation = read_json(canonical / "evaluation/evaluation.json", {}) if case_id.startswith("D1-") else {}
    clones = [set(node["snvs"]) for node in evaluation.get("truth_tree", {}).get("nodes", [])
              if str(node["id"]) != "-1" and node.get("snvs")]
    frequency = read_json(derived / "frequency-inputs/artifact.json", {})
    return loading, universe, clones, frequency


def _retained(partition, universe, clones):
    exclusions = read_json(partition / "exclusions.json")
    artifact = read_json(partition / "artifact.json")
    if exclusions is None or artifact is None or not universe:
        return None, None
    kept = universe.difference(exclusions)
    if len(kept) != artifact["exported_mutations"]:
        raise ValueError("retained mutations differ from the partition record")
    return len(kept), sum(bool(mutations & kept) for mutations in clones) if clones else None


def _outcome(root, tool, result):
    if result is None:
        return "not_run", {}, {}, []
    summary = result.get("native_summary") or {}
    records = execution_records(root, result)
    failure = result.get("failure_class") or summary.get("failure_class")
    if failure:
        status = failure if failure in FAILURES else "unclassified_failure"
    elif (len(records) == (1 if tool == "fastbe" else 2) and summary
          and all(record.get("exit_status") == 0 and record.get("inputs", {}).get("unchanged") is True
                  for record in records)):
        status = "validated"
    else:
        status = "invalid_output"
    representative = coverage(result, tool) or result.get("failure_coverage") or {}
    if tool == "phyclone":
        support = summary.get("pairs", {}).get("native_support")
    else:
        support = summary.get("alternative_coverage" if tool == "conipher" else "support_coverage")
    return status, representative, support or {}, records


def _resources(records):
    emulated = sum(record.get("emulated") is True for record in records)
    wall = [record["elapsed_seconds"] for record in records if number(record.get("elapsed_seconds"))]
    allocated = [float(record["limits"]["cpus"]) * record["elapsed_seconds"] for record in records
                 if number(record.get("elapsed_seconds")) and "cpus" in record.get("limits", {})]
    measured = [record["user_seconds"] + record["system_seconds"] for record in records
                if number(record.get("user_seconds")) and number(record.get("system_seconds"))]
    rss = [record["peak_rss_kib"] / 1024 for record in records if number(record.get("peak_rss_kib"))]
    return (_counts(emulated, len(records)), f"{sum(wall):.2f}" if wall else "—",
            f"{sum(allocated) / 3600:.4f}" if allocated else "—",
            f"{sum(measured) / 3600:.4f}" if measured else "—", f"{max(rss):.1f}" if rss else "—")


def render(manifest, results, root):
    """Return deterministic Markdown using aggregate input diagnostics and run coverage."""
    root = Path(root)
    modes = sorted({_identity(entry) for entry in manifest["cases"]})
    cases = sorted({case_id for case_id, _ in modes})
    inputs = {policy: {case_id: _case_data(root, case_id, policy) for case_id in cases}
              for policy in ("v1", "v2")}
    lines = [
        "# Input policy v2 qualification",
        "",
        "The primary policy uses nearest-integer copy-number projection and observation-derived multiplicity. "
        "The historical input policy used fractional-CN exclusion and one mutant copy per affected cancer cell. "
        "The v2 qualification records are reported separately from the original adapter runs and the 47 amendment outcomes. "
        "[Earlier amendments](qualification_amendments.md)",
        "",
        "## Input changes",
        "",
        "Projection and clipping counts use the selected observation grid. The one-copy ω is at most one for eligible integer CN. "
        "An amplified mutation has `m > 1` in at least one eligible sample. A dash marks an unavailable count.",
        "",
        "| Case | Projected observations | Projected mutations | Unsupported-CN mutations v1 / v2 | "
        "Clipped CCF v1 / v2 | Clipped ω v1 / v2 | "
        "Amplified observations | Amplified mutations | Sample-inconsistent mutations |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for case_id in cases:
        loading, _, _, v2 = inputs["v2"][case_id]
        original_loading, _, _, v1 = inputs["v1"][case_id]
        lines.append(_row(case_id, _counts(loading.get("projected_cn_observations")),
                          _counts(loading.get("projected_cn_mutations")),
                          _counts(original_loading.get("unsupported_cn_mutations"),
                                  loading.get("unsupported_cn_mutations")),
                          _counts(v1.get("clipped_observations"), v2.get("clipped_ccf_observations")),
                          _counts(0 if v1 else None, v2.get("clipped_omega_observations")),
                          _counts(v2.get("amplified_observations")), _counts(v2.get("amplified_mutations")),
                          _counts(v2.get("sample_inconsistent_multiplicity_mutations"))))
    lines += ["", "Retained counts use shared bundle-1 partitions. A simulated biological truth clone is counted "
              "if the partition retained any of its mutations. Clone `-1` is the truth-noise group.", "",
              "| Case | Mode | Retained mutations v1 / v2 | Retained biological truth clones v1 / v2 |",
              "|---|---|---:|---:|"]
    for case_id, mode in modes:
        retained, clones = [], []
        for policy in ("v1", "v2"):
            partition = root / policy_root("derived", policy) / case_id / mode / "bundle-1"
            _, universe, truth, _ = inputs[policy][case_id]
            count, truth_count = _retained(partition, universe, truth)
            retained.append(count)
            clones.append(truth_count)
        lines.append(_row(case_id, mode, _counts(*retained), _counts(*clones)))

    lines += ["", "## Requalification outcomes", "", "The coverage columns give total / cluster-forced / inferred "
              "resolved fractions over fixed-universe pairs. For PhyClone the representative is MAP. fastBE supplies "
              "a representative tree only. A dash marks unavailable coverage or an empty stratum.", "",
              "| Tool | Case | Mode | Status | Representative coverage | Native-support coverage |",
              "|---|---|---|---|---:|---:|"]
    totals = Counter()
    resource_rows = []
    for tool in TOOLS:
        lookup = {(row["case_id"], row["preprocessing_mode"]): row for row in results.get(tool, [])}
        for case_id, mode in sorted(_identity(job) for job in manifest["outcomes"].get(tool, [])):
            result = lookup.get((case_id, mode))
            status, representative, support, records = _outcome(root, tool, result)
            totals[status] += 1
            lines.append(_row(LABELS[tool], case_id, mode, status, _coverage(representative), _coverage(support)))
            if records:
                resource_rows.append(_row(LABELS[tool], case_id, mode, *_resources(records)))
    lines += ["", "Recorded " + ", ".join(f"{count} `{status}`" for status, count in sorted(totals.items())) + " outcomes."
              if totals else "No requalification outcomes are declared.",
              "", "## Execution resources", "",
              "Resources cover retained wrapped inference and extraction stages. fastBE extraction runs on the host. "
              "Emulated timings provide qualification evidence for the declared 900 s inference and 300 s extraction caps.", "",
              "| Tool | Case | Mode | Emulated / wrapped stages | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |",
              "|---|---|---|---:|---:|---:|---:|---:|",
              *(resource_rows or [_row("No retained executions", *(["—"] * 7))]),
              "", "Regenerate from `benchmarking/` with the saved local artifacts.", "", "```sh",
              "python3 -I scripts/input_policy_panel.py report", "```", ""]
    return "\n".join(lines)
