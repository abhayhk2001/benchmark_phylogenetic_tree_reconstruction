"""Observation-only fastBE matrices and validated singleton tree exports."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import derived_inputs
import fastbe_panel
import phyclone_preprocess as prep
from morris_adapter import AdapterError, tsv
from run_phyclone import verify_artifact

ROOT = Path(__file__).resolve().parent.parent


def cluster_frequency_matrix(metadata, observations, partition, *, excluded=None, mode="estimated-pyclone-vi", input_policy="v1"):
    """Return a selected-sample matrix and provenance; never read evaluation data."""
    c.validate_case(metadata, observations)
    c.require_policy(input_policy, metadata)
    universe, samples = metadata["universe"]["mutations"], metadata["universe"]["samples"]
    reference = (c.partition_exclusions(observations, excluded, mode) if excluded is not None
                 else c.exclusions(observations))
    dropped = {m: {"stage": value["stage"], "reasons": list(value["reasons"])}
               for m, value in reference.items()}
    if set(partition) - set(universe) or (set(universe) - set(dropped)) - set(partition):
        raise AdapterError("partition does not cover eligible mutations", "preprocessing_failure")
    estimate_row, _ = derived_inputs.estimators(input_policy)
    estimates = {}
    for row in observations:
        value = estimate_row(row)
        estimates[row["mutation_id"], row["sample_id"]] = value
        if value["reason"]:
            item = dropped.setdefault(row["mutation_id"], {"stage": "preprocessing", "reasons": []})
            item["reasons"] = sorted(set(item["reasons"]) | {value["reason"]})
    members = {cluster: sorted(m for m, assigned in partition.items() if assigned == cluster and m not in dropped)
               for cluster in sorted(set(partition.values()))}
    empty = [cluster for cluster, mutations in members.items() if not mutations]
    members = {cluster: mutations for cluster, mutations in members.items() if mutations}
    if not members:
        raise AdapterError("no supported clusters remain", "unsupported_input")
    columns = {cluster: str(index) for index, cluster in enumerate(members, 1)}
    matrix = [[fastbe_panel.ROOT_DECISION["value"],
               *(math.fsum(estimates[m, sample]["ccf_obs"] for m in mutations) / len(mutations)
                 for mutations in members.values())] for sample in samples]
    kept = set(universe) - set(dropped)
    # All comparators use the same observation eligibility, plus labelled oracle exclusions.
    info = {"selected_samples": samples, "cluster_columns": columns, "dropped_clusters": empty,
        "input_clusters": {m: columns[partition[m]] for m in sorted(kept)}, "exclusions": dropped,
        "root_decision": fastbe_panel.ROOT_DECISION,
        "clipped_observations": sum(value["clipped"] for value in estimates.values()),
        "retained_clipped_observations": sum(value["clipped"] for (m, _), value in estimates.items() if m in kept),
        "exclusion_agreement": {"same_mutation_set": set(reference) == set(dropped),
            "symmetric_difference": sorted(set(reference) ^ set(dropped)),
            "comparators": ["phyclone", "conipher", "pairtree", "orchard"]}}
    return matrix, info


def prepare(case_dir, mode, panel, *, root=ROOT, input_policy="v1"):
    case_dir, root = Path(case_dir), Path(root)
    metadata, observations = c.read_case(case_dir)
    c.require_policy(input_policy, metadata)
    case_id = metadata["case_id"]
    entries = [*panel["cases"], {"panel_id": "D3-selected", "preprocessing_modes": [c.MODES[0]]}]
    entry = next((entry for entry in entries if entry["panel_id"] == case_id), None)
    if entry is None or mode not in entry["preprocessing_modes"]:
        raise AdapterError("undeclared fastBE case/mode", "unsupported_input")
    declared = next((item for item in panel["shared_partitions"] if item["case_id"] == case_id and item["mode"] == mode), None)
    if declared is None:
        raise AdapterError("undeclared shared partition", "preprocessing_failure")
    if declared.get("status") == "unsupported_input":
        raise AdapterError("historical noise-oracle outcome; use the amendment panel", "unsupported_input")
    shared = root / c.policy_root("derived", input_policy) / case_id / mode / "bundle-1"
    if not (shared / "artifact.json").exists():
        raise AdapterError("shared partition differs from declared hash", "preprocessing_failure")
    provenance = verify_artifact(shared, case_dir, mode)
    if c.sha256(shared / "artifact.json") != declared["artifact_sha256"]:
        raise AdapterError("shared partition differs from declared hash", "preprocessing_failure")
    dropped = json.loads((shared / "exclusions.json").read_text())
    dropped = c.partition_exclusions(observations, dropped, mode)
    rows = prep.table(shared / "clusters.tsv")
    partition = prep.cluster_assignments(rows, {row["mutation_id"] for row in rows},
                                         metadata["universe"]["samples"])
    matrix, info = cluster_frequency_matrix(metadata, observations, partition, excluded=dropped,
                                            mode=mode, input_policy=input_policy)
    mappings = [{"kind": "root", "export_id": "0", "canonical_id": "artificial_root"}]
    mappings += [{"kind": "cluster", "export_id": column, "canonical_id": cluster}
                 for cluster, column in info["cluster_columns"].items()]
    mappings += [{"kind": "sample", "export_id": str(i), "canonical_id": sample}
                 for i, sample in enumerate(info["selected_samples"])]
    mappings += [{"kind": "mutation", "export_id": column, "canonical_id": mutation}
                 for mutation, column in info["input_clusters"].items()]
    payload = {"matrix.txt": "".join(" ".join(format(value, ".17g") for value in row) + "\n" for row in matrix),
        "id_mapping.tsv": tsv(("kind", "export_id", "canonical_id"), mappings),
        "exclusions.tsv": tsv(("mutation_id", "stage", "reasons"),
            [{"mutation_id": m, "stage": value["stage"], "reasons": ";".join(value["reasons"])}
             for m, value in sorted(info["exclusions"].items())])}
    info.update(schema_version=1, case_id=case_id, preprocessing_mode=mode, seed_bundle=1,
        estimator=derived_inputs.ESTIMATOR, shared_partition=str(shared.relative_to(root)),
        shared_artifact_sha256=c.sha256(shared / "artifact.json"), canonical_hashes=provenance["canonical_hashes"])
    info.update(c.policy_fields(input_policy))
    info["files"] = {name: hashlib.sha256(value.encode()).hexdigest() for name, value in payload.items()}
    payload["artifact.json"] = json.dumps(info, indent=2, sort_keys=True, allow_nan=False) + "\n"
    output = shared / "fastbe"
    if output.exists():
        if any(not (output / name).is_file() or (output / name).read_bytes() != value.encode() for name, value in payload.items()):
            raise AdapterError("existing fastBE export differs; refusing reuse", "preprocessing_failure")
        return output
    output.mkdir()
    for name, value in payload.items():
        (output / name).write_text(value)
    return output


def map_native(tree_text, result, input_clusters):
    objective = result.get("objective_value") if isinstance(result, dict) else None
    if type(objective) not in (int, float) or not math.isfinite(objective) or objective < 0:
        raise AdapterError("missing or invalid native objective value")
    expected = set(range(len(set(input_clusters.values())) + 1))
    if not input_clusters or set(input_clusters.values()) != {str(n) for n in expected - {0}}:
        raise AdapterError("input cluster columns must be consecutive and start at one")
    rows, parents = set(), {}
    try:
        for line in tree_text.splitlines():
            nodes = [int(value) for value in line.split()]
            if not nodes or nodes[0] in rows or set(nodes) - expected:
                raise AdapterError("duplicate row, empty row or unknown native node")
            rows.add(nodes[0])
            for child in nodes[1:]:
                if child == 0 or str(child) in parents:
                    raise AdapterError("duplicate edge/parent or non-root column zero")
                parents[str(child)] = str(nodes[0])
    except ValueError as exc:
        raise AdapterError("invalid native adjacency list") from exc
    if rows != expected or set(parents) != {str(n) for n in expected - {0}}:
        raise AdapterError("native adjacency list omits a declared node")
    tree = {"root": "0", "parents": parents, "assignments": dict(input_clusters), "count": 1}
    try:
        c.validate_tree(tree)
    except ValueError as exc:
        raise AdapterError("native adjacency list is not one rooted tree") from exc
    return tree


def read_native(prepared, native_dir):
    try:
        artifact = json.loads((Path(prepared) / "artifact.json").read_text())
        native = Path(native_dir)
        return map_native((native / "result_tree.txt").read_text(),
            json.loads((native / "result_results.json").read_text()), artifact["input_clusters"])
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise AdapterError("missing or invalid native tree/JSON output") from exc


def export_pairs(case_dir, prepared, native_dir, output, run_id, *, tree=None):
    metadata, _ = c.read_case(case_dir)
    artifact = json.loads((Path(prepared) / "artifact.json").read_text())
    if artifact["case_id"] != metadata["case_id"]:
        raise AdapterError("prepared artifact belongs to another case")
    policy = c.input_policy(metadata)
    c.require_policy(policy, artifact)
    tree = read_native(prepared, native_dir) if tree is None else tree
    if (tree["root"] != "0" or tree["count"] != 1
            or tree["assignments"] != artifact["input_clusters"]):
        raise AdapterError("native tree differs from declared cluster mapping")
    c.validate_tree(tree)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    coverage = c.write_pairs(output / "representative_pairs.tsv.gz", c.pair_rows(
        metadata["universe"]["mutations"], [tree], clusters=artifact["input_clusters"],
        excluded=artifact["exclusions"], run_id=run_id, mode=artifact["preprocessing_mode"],
        identity="representative", normalization="fastbe_singleton_best_fit"), deterministic=True,
        input_policy=policy, artifacts=(metadata, artifact))
    (output / "canonical_tree.json").write_text(json.dumps(tree, indent=2, sort_keys=True) + "\n")
    summary = {"representative_coverage": coverage, "representative_signature": sorted(tree["parents"].items()),
        "normalization": "fastbe_singleton_best_fit", "native_support": "not_applicable",
        "clipped_observations": artifact["clipped_observations"], "failure_class": None}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--mode", required=True, choices=c.MODES)
    parser.add_argument("--input-policy", choices=c.INPUT_POLICIES, default="v1")
    args = parser.parse_args(argv)
    panel = json.loads((ROOT / "manifests/fastbe_panel.json").read_text())
    fastbe_panel.check(panel, ROOT)
    if args.input_policy == "v2":
        import input_policy_panel
        panel = input_policy_panel.load_effective("fastbe", ROOT)
    print(prepare(ROOT / c.policy_root("canonical", args.input_policy) / args.case,
                  args.mode, panel, input_policy=args.input_policy))


if __name__ == "__main__":
    main()
