#!/usr/bin/env python3
"""Check archived fastBE identities and both frequency formulas without changing inputs.

  python3 -I scripts/fastbe_crosscheck.py
"""
from __future__ import annotations

from collections import defaultdict
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import derived_inputs
import fastbe_adapter as adapter
import fastbe_panel
from load_cases import input_path
import phyclone_preprocess as prep

ROOT = Path(__file__).resolve().parent.parent


def matrix(path):
    rows = [[float(value) for value in line.split()] for line in Path(path).read_text().splitlines()]
    if (not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows)
            or any(not math.isfinite(value) for row in rows for value in row)):
        raise adapter.AdapterError("invalid frequency cross-check matrix")
    return rows


def crosscheck(case_dir, prepared_dir, entry, *, root=ROOT):
    """Independently recompute archive pooled VAF and declared unweighted CCF."""
    root, prepared_dir = Path(root), Path(prepared_dir)
    metadata, observations = c.read_case(case_dir)
    artifact = json.loads((prepared_dir / "artifact.json").read_text())
    frequencies = input_path(entry, root, "fastBE", "frequency_table.tsv")
    archived_matrix = input_path(entry, root, "fastBE", "fastbe_input_mtx.txt")
    counts = input_path(entry, root, "phyclone_outliers", "data.tsv")
    names = {Path(row["relative_path"]).name for row in entry["source_files"]
             if row["method"] == "phyclone_outliers"}
    clusters = input_path(entry, root, "phyclone_outliers",
                          "clusters.tsv.gz" if "clusters.tsv.gz" in names else "results.tsv")
    archive_rows = prep.table(frequencies)
    if not archive_rows or list(archive_rows[0])[:2] != ["sample_id", "dummy_root"]:
        raise adapter.AdapterError("archived sample/root header mismatch")
    archive_samples = [row["sample_id"] for row in archive_rows]
    labels = list(archive_rows[0])[2:]
    if len(archive_samples) != len(set(archive_samples)) or not set(artifact["selected_samples"]).issubset(archive_samples):
        raise adapter.AdapterError("duplicate or missing archived sample identity")
    source_observations = {}
    for row in prep.table(counts):
        key = row["mutation_id"], row["sample_id"]
        if key in source_observations:
            raise adapter.AdapterError("duplicate archived count identity")
        alt, ref = int(row["alt_counts"]), int(row["ref_counts"])
        if alt < 0 or ref < 0 or alt + ref <= 0:
            raise adapter.AdapterError("invalid archived counts")
        source_observations[key] = {"alt_counts": alt, "ref_counts": ref, "depth": alt + ref}
    assignments = {}
    for row in prep.table(clusters):
        mutation, cluster = row["mutation_id"], row["cluster_id"]
        if mutation in assignments and assignments[mutation] != cluster:
            raise adapter.AdapterError("split archived cluster identity")
        assignments[mutation] = cluster
    if set(assignments.values()) != set(labels) or set(assignments) != set(metadata["universe"]["mutations"]):
        raise adapter.AdapterError("unexplained archived cluster/mutation identity difference")
    archive_members = {cluster: sorted(m for m, assigned in assignments.items() if assigned == cluster)
                       for cluster in labels}
    rounded = matrix(archived_matrix)
    if len(rounded) != len(archive_rows) or any(len(row) != len(labels) + 1 for row in rounded):
        raise adapter.AdapterError("archived table/matrix dimensions differ")
    archive_cells, operands = [], []
    for index, row in enumerate(archive_rows):
        sample = row["sample_id"]
        if float(row["dummy_root"]) != 0 or rounded[index][0] != 0:
            raise adapter.AdapterError("archived root is not column-zero dummy 0")
        for column, cluster in enumerate(labels, 1):
            member_rows = [source_observations[mutation, sample] for mutation in archive_members[cluster]]
            alt = sum(value["alt_counts"] for value in member_rows)
            depth = sum(value["depth"] for value in member_rows)
            pooled = alt / depth
            if (not math.isclose(float(row[cluster]), pooled, rel_tol=1e-12, abs_tol=1e-12)
                    or not math.isclose(rounded[index][column], float(format(float(row[cluster]), ".4f")), abs_tol=1e-12)):
                raise adapter.AdapterError("unexplained archived pooled-VAF or rounded-matrix difference")
            archive_cells.append({"sample_id": sample, "cluster_id": cluster, "column": column,
                "member_count": len(member_rows), "sum_alt_counts": alt, "sum_depth": depth,
                "archived_value": float(row[cluster]), "expected_pooled_vaf": pooled,
                "unweighted_vaf": math.fsum(value["alt_counts"] / value["depth"] for value in member_rows) / len(member_rows)})
        operands.extend({"mutation_id": mutation, "sample_id": sample, **source_observations[mutation, sample]}
                        for mutation in sorted(assignments))
    selected = metadata["universe"]["samples"]
    if selected != artifact["selected_samples"] or artifact["root_decision"] != fastbe_panel.ROOT_DECISION:
        raise adapter.AdapterError("exported sample/root decision differs from declared input")
    if set(artifact["input_clusters"]) | set(artifact["exclusions"]) != set(assignments):
        raise adapter.AdapterError("exported cluster/exclusion identities do not cover universe")
    exported = matrix(prepared_dir / "matrix.txt")
    columns = artifact["cluster_columns"]
    if (set(columns.values()) != {str(i) for i in range(1, len(columns) + 1)}
            or len(exported) != len(selected) or any(len(row) != len(columns) + 1 for row in exported)):
        raise adapter.AdapterError("exported column mapping/dimensions differ")
    reverse_columns = {column: cluster for cluster, column in columns.items()}
    members = {column: sorted(m for m, assigned in artifact["input_clusters"].items() if assigned == column)
               for column in reverse_columns}
    expected = {(row["mutation_id"], row["sample_id"]): row for row in observations}
    current_cells, current_operands = [], []
    for sample in selected:
        for mutation in sorted(assignments):
            observed = expected[mutation, sample]
            source = source_observations[mutation, sample]
            if any(observed[field] != source[field] for field in ("alt_counts", "ref_counts", "depth")):
                raise adapter.AdapterError("unexplained archived/canonical count difference")
    for index, sample in enumerate(selected):
        if exported[index][0] != fastbe_panel.ROOT_DECISION["value"]:
            raise adapter.AdapterError("exported root value differs")
        for column, mutations in members.items():
            values = [derived_inputs.estimate(expected[mutation, sample]) for mutation in mutations]
            if not mutations or any(value["reason"] for value in values):
                raise adapter.AdapterError("invalid retained cluster member")
            mean = math.fsum(value["ccf_obs"] for value in values) / len(values)
            actual = exported[index][int(column)]
            if not math.isclose(actual, mean, rel_tol=1e-12, abs_tol=1e-12):
                raise adapter.AdapterError("unexplained exported CCF formula difference")
            current_cells.append({"sample_id": sample, "cluster_id": reverse_columns[column],
                "column": int(column), "member_count": len(values), "sum_ccf_obs": math.fsum(value["ccf_obs"] for value in values),
                "exported_value": actual, "expected_unweighted_ccf": mean})
            current_operands.extend({"mutation_id": mutation, "sample_id": sample,
                **{field: expected[mutation, sample][field] for field in
                   ("alt_counts", "depth", "purity", "major_cn", "minor_cn", "normal_cn")},
                "ccf_obs": value["ccf_obs"], "clipped": value["clipped"]}
                for mutation, value in zip(mutations, values))
    overlap = defaultdict(list)
    for mutation, column in artifact["input_clusters"].items():
        overlap[assignments[mutation], reverse_columns[column]].append(mutation)
    count_source = counts.relative_to(root).as_posix()
    return {"case_id": metadata["case_id"], "unexplained_sample_differences": 0,
        "unexplained_cluster_identity_differences": 0, "unexplained_root_index_differences": 0,
        "unexplained_frequency_differences": 0,
        "archive_roundtrip": {"comparison": "round-trip", "frequency_table": frequencies.relative_to(root).as_posix(),
            "matrix": archived_matrix.relative_to(root).as_posix(), "rounding": "4 decimal places", "cells_checked": len(archive_cells)},
        "count_comparison": {"comparison": "round-trip" if metadata["field_provenance"]["alt_counts"]["source"] == count_source else "independent",
            "canonical_source": metadata["field_provenance"]["alt_counts"]["source"], "archived_source": count_source,
            "observations_checked": len(observations), "differences": 0},
        "sample_mapping": {"archived_order": archive_samples, "selected_order": selected,
            "archive_row_indices": [archive_samples.index(sample) for sample in selected],
            "omitted_unselected_samples": [sample for sample in archive_samples if sample not in selected]},
        "root_mapping": {"archive_column": 0, "export_column": 0, "archive_value": 0.0, "export_value": 1.0,
            "explanation": "Declared synthetic clonal root replaces archived zero dummy; identical column index."},
        "archive_cluster_members": archive_members,
        "export_cluster_members": {reverse_columns[column]: mutations for column, mutations in members.items()},
        "cluster_overlap": [{"archived_cluster": old, "export_cluster": new, "mutations": sorted(mutations)}
                            for (old, new), mutations in sorted(overlap.items())],
        "excluded_mutations": sorted(artifact["exclusions"]),
        "archived_formula": "sum(member alt_counts)/sum(member depth), a depth-weighted VAF mean; not generally the unweighted VAF mean assumed in the proposal.",
        "export_formula": "mean(min(1,(alt_counts/depth)*(purity*(major_cn+minor_cn)+(1-purity)*normal_cn)/purity)) over frozen eligible members.",
        "difference_explanation": "Root replacement, selected-sample identity reordering, declared fresh partition membership and member-level CN/purity/clipping plus aggregation account for all differences; archived inputs never alter panel/settings.",
        "archive_cells": archive_cells, "archive_operands": operands,
        "export_cells": current_cells, "export_operands": current_operands,
        "input_hashes": {path.relative_to(root).as_posix(): c.sha256(path)
                         for path in (frequencies, archived_matrix, counts, clusters, prepared_dir / "matrix.txt")}}


def build(root=ROOT):
    root = Path(root)
    path = root / "manifests/fastbe_panel.json"
    panel = json.loads(path.read_text())
    fastbe_panel.check(panel, root)
    entries = [next(entry for entry in panel["cases"] if entry["unit"] == "CONIPHER_No-Noise"),
               next(entry for entry in panel["cases"] if entry["role"] == "hard-case"),
               next(entry for entry in panel["cases"] if entry["unit"] == "p2_wgs")]
    comparisons = []
    for entry in entries:
        case_dir = root / "data/canonical" / entry["panel_id"]
        prepared = adapter.prepare(case_dir, "estimated-pyclone-vi", panel, root=root)
        comparisons.append(crosscheck(case_dir, prepared, entry, root=root))
    return {"schema_version": 1, "panel_sha256": c.sha256(path), "comparisons": comparisons,
            "settings_unchanged": True, "reproduction": "python3 -I scripts/fastbe_crosscheck.py"}


def main():
    try:
        result = build()
        target = ROOT / "runs/fastbe-crosscheck.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n")
    except (ValueError, OSError, KeyError) as exc:
        print(f"fastBE cross-check failed: {type(exc).__name__}; inspect local inputs and exports", file=sys.stderr)
        return 1
    print("fastBE cross-check passed: three cases, zero unexplained identity/root/frequency differences; archived pooled VAF differs from declared unweighted CCF")
    return 0


if __name__ == "__main__":
    sys.exit(main())
