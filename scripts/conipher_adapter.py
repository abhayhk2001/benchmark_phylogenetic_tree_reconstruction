"""Checked CONIPHER inputs and mutation relationships; native artifacts stay local."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import derived_inputs
import phyclone_preprocess as prep
from run_phyclone import verify_artifact

ROOT = Path(__file__).resolve().parent.parent
COLUMNS = ("CASE_ID", "SAMPLE", "CHR", "POS", "REF", "ALT", "CLUSTER", "CCF_PHYLO",
           "CCF_OBS", "MUT_COPY", "COPY_NUMBER_A", "COPY_NUMBER_B", "REF_COUNT", "VAR_COUNT",
           "DEPTH", "ACF", "PLOIDY")
NORMALIZATION = "unweighted_unique_alternative_tree_fraction"


class AdapterError(ValueError):
    def __init__(self, message, failure_class="invalid_output"):
        super().__init__(message)
        self.failure_class = failure_class


def tsv(fields, rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def input_payload(metadata, observations, clusters, *, case_code, prefix="BMK", excluded=None, input_policy="v1"):
    """Build everything in memory so identifier failures cannot leave an input table."""
    c.validate_case(metadata, observations)
    c.require_policy(input_policy, metadata)
    estimate_row, _ = derived_inputs.estimators(input_policy)
    context = metadata["case_id"]
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", case_code) or not case_code.startswith(prefix) or prefix != "BMK":
        raise AdapterError(f"{context}: native case prefix mismatch: {case_code}", "preprocessing_failure")
    samples = metadata["universe"]["samples"]
    sample_codes = {s: f"{case_code}_S{i}" for i, s in enumerate(samples, 1)}
    baseline = c.exclusions(observations) if excluded is None else excluded
    dropped = {m: {"stage": value["stage"], "reasons": list(value["reasons"])} for m, value in baseline.items()}
    estimates = {}
    for row in observations:
        estimate = estimate_row(row)
        estimates[row["mutation_id"], row["sample_id"]] = estimate
        if estimate["reason"]:
            item = dropped.setdefault(row["mutation_id"], {"stage": "preprocessing", "reasons": []})
            item["reasons"] = sorted(set(item["reasons"]) | {estimate["reason"]})
    kept = set(metadata["universe"]["mutations"]) - set(dropped)
    if clusters is not None and set(clusters) != kept:
        raise AdapterError(f"{context}: shared partition does not cover eligible mutations", "preprocessing_failure")
    cluster_codes = {cluster: str(i) for i, cluster in enumerate(sorted(set((clusters or {}).values())), 1)}
    mutation_codes, keys, rows = {}, {}, []
    for row in sorted(observations, key=lambda r: (r["mutation_id"], samples.index(r["sample_id"]))):
        mutation, sample = row["mutation_id"], row["sample_id"]
        if mutation not in kept:
            continue
        fields = [case_code, str(row["chrom"]), str(row["position"]),
                  row["ref_allele"] if row["ref_allele"] is not None else "N",
                  row["alt_allele"] if row["alt_allele"] is not None else "N"]
        if any(not isinstance(value, str) or not value or re.search(r"[:\s]", value) for value in fields):
            raise AdapterError(f"{context}/{mutation}: unsafe native mutation fields {fields}", "preprocessing_failure")
        key = ":".join(fields)
        if key in keys and keys[key] != mutation:
            raise AdapterError(f"{context}: native key collision: {keys[key]}, {mutation}", "preprocessing_failure")
        if mutation in mutation_codes and mutation_codes[mutation] != key:
            raise AdapterError(f"{context}/{mutation}: inconsistent coordinates", "preprocessing_failure")
        keys[key], mutation_codes[mutation] = mutation, key
        estimate = estimates[mutation, sample]
        rows.append(dict(zip(COLUMNS, [case_code, sample_codes[sample], *fields[1:],
            cluster_codes[clusters[mutation]] if clusters is not None else "", estimate["ccf_phylo"], estimate["ccf_obs"], estimate["mut_copy"],
            row["major_cn"], row["minor_cn"], row["ref_counts"], row["alt_counts"], row["depth"], row["purity"], "NA"])))
    mappings = [{"kind": kind, "export_id": code, "canonical_id": canonical}
                for kind, mapping in (("mutation", mutation_codes), ("sample", sample_codes), ("cluster", cluster_codes))
                for canonical, code in sorted(mapping.items())]
    return {"input.tsv": tsv(COLUMNS, rows),
            "id_mapping.tsv": tsv(("kind", "export_id", "canonical_id"), mappings),
            "exclusions.json": json.dumps(dropped, indent=2, sort_keys=True) + "\n"}, {
        "native_case": case_code, "prefix": prefix, "exported_mutations": len(kept),
        "excluded_mutations": len(dropped), "clipped_observations": sum(e["clipped"] for e in estimates.values()),
        "allele_placeholder": "N (identifier only, only where canonical allele is null)",
        "exclusion_agreement": {"same_mutation_set": set(dropped) == set(baseline),
            "phyclone_excluded": len(baseline), "conipher_excluded": len(dropped)},
        "input_clusters": {m: cluster_codes[clusters[m]] for m in sorted(clusters or {})}}


def prepare_integrated(case_dir, root):
    metadata, observations = c.read_case(case_dir)
    mode = c.RECOMMENDED_MODE
    if mode not in c.case_modes(metadata) or metadata.get("recommended_clusterer") != "conipher":
        raise AdapterError("integrated clustering requires a declared CONIPHER workflow")
    case_id = metadata["case_id"]
    output = root / c.policy_root("derived", "v2") / case_id / mode / "conipher"
    payload, artifact = input_payload(metadata, observations, None, case_code="BMK0001", input_policy="v2")
    artifact.update(case_id=case_id, preprocessing_mode=mode, integrated_clustering="PyClone 0.13.1",
                    canonical_hashes={name: c.sha256(case_dir / name) for name in ("metadata.json", "observations.jsonl")},
                    files={name: hashlib.sha256(value.encode()).hexdigest() for name, value in payload.items()},
                    **c.policy_fields("v2"))
    payload["artifact.json"] = json.dumps(artifact, indent=2, sort_keys=True) + "\n"
    from replicate_runners import stage_bytes

    for name, value in payload.items():
        stage_bytes(value.encode(), output / name)
    return output


def integrated_assignments(path, mappings, excluded):
    reverse = {row["export_id"]: row["canonical_id"] for row in mappings if row["kind"] == "mutation"}
    clusters = {}
    for row in prep.table(path):
        key = ":".join(row[field] for field in ("CASE_ID", "CHR", "POS", "REF", "ALT"))
        mutation = reverse.get(key)
        cluster = row["CLUSTER"]
        if mutation is None or not cluster or clusters.setdefault(mutation, cluster) != cluster:
            raise AdapterError("integrated CONIPHER clustering has unknown or inconsistent assignments")
    if not clusters:
        raise AdapterError("integrated CONIPHER clustering kept no mutations", "unsupported_input")
    excluded = {**excluded, **{mutation: {"stage": "conipher-clustering", "reasons": ["removed_by_integrated_clustering"]}
                              for mutation in reverse.values() if mutation not in clusters}}
    mappings = [row for row in mappings if row["kind"] != "mutation" or row["canonical_id"] in clusters]
    return mappings, clusters, excluded


def prepare(case_dir, mode, panel, *, root=ROOT, input_policy="v1"):
    case_dir, root = Path(case_dir), Path(root)
    metadata, observations = c.read_case(case_dir)
    c.require_policy(input_policy, metadata)
    case_id = metadata["case_id"]
    entries = [*panel["cases"], {"panel_id": "D3-selected", "preprocessing_modes": ["estimated-pyclone-vi"]}]
    entry = next((e for e in entries if e["panel_id"] == case_id), None)
    if entry is None or mode not in entry["preprocessing_modes"]:
        raise AdapterError("undeclared CONIPHER case/mode", "unsupported_input")
    shared = root / c.policy_root("derived", input_policy) / case_id / mode / "bundle-1"
    declared = next((p for p in panel["shared_partitions"] if p["case_id"] == case_id and p["mode"] == mode), None)
    if declared is None:
        raise AdapterError("undeclared shared partition", "preprocessing_failure")
    if not (shared / "artifact.json").exists():
        # The frozen source partition is never regenerated by a comparator.
        failure = "unsupported_input" if entry.get("unit") == "CONIPHER_Noise" and mode == "synthetic-oracle" else "preprocessing_failure"
        raise AdapterError("shared bundle-1 partition unavailable; retained source preprocessing failure", failure)
    shared_artifact = verify_artifact(shared, case_dir, mode)
    if c.sha256(shared / "artifact.json") != declared["artifact_sha256"]:
        raise AdapterError("shared partition differs from frozen CONIPHER panel", "preprocessing_failure")
    dropped = c.partition_exclusions(observations, json.loads((shared / "exclusions.json").read_text()), mode)
    clusters = prep.cluster_assignments(prep.table(shared / "clusters.tsv"),
        set(metadata["universe"]["mutations"]) - set(dropped), metadata["universe"]["samples"])
    frequency_dir = derived_inputs.prepare(case_dir, root=root, input_policy=input_policy)
    payload, info = input_payload(metadata, observations, clusters, case_code=f"BMK{entries.index(entry) + 1:04d}", excluded=dropped, input_policy=input_policy)
    output = root / c.policy_root("derived", input_policy) / case_id / mode / "conipher"
    info.update(case_id=case_id, preprocessing_mode=mode, seed_bundle=1,
        selected_samples=metadata["universe"]["samples"], shared_partition=str(shared.relative_to(root)),
        shared_artifact_sha256=c.sha256(shared / "artifact.json"),
        frequency_artifact_sha256=c.sha256(frequency_dir / "artifact.json"),
        canonical_hashes=shared_artifact["canonical_hashes"], **c.policy_fields(input_policy))
    info["files"] = {name: hashlib.sha256(content.encode()).hexdigest() for name, content in payload.items()}
    payload["artifact.json"] = json.dumps(info, indent=2, sort_keys=True) + "\n"
    if output.exists():
        if any(not (output / name).is_file() or (output / name).read_text() != value for name, value in payload.items()):
            raise AdapterError("existing CONIPHER export differs; refusing reuse", "preprocessing_failure")
        return output
    output.mkdir(parents=True)
    for name, content in payload.items():
        (output / name).write_text(content)
    return output


def native_tree(value, trunk, known, assignments):
    if not isinstance(value, dict) or "error" in value or not isinstance(value.get("edges"), list):
        raise AdapterError("missing or unparseable native tree")
    parents = {trunk: "__root__"}
    for edge in value["edges"]:
        if not isinstance(edge, list) or len(edge) != 2 or any(not isinstance(n, str) for n in edge):
            raise AdapterError("malformed native edge")
        parent, child = edge
        if parent not in known or child not in known or child in parents:
            raise AdapterError("unknown cluster or duplicate native tree node")
        parents[child] = parent
    tree = {"root": "__root__", "parents": parents, "assignments": assignments, "count": 1}
    try:
        c.validate_tree(tree)
    except (ValueError, KeyError, TypeError) as exc:
        raise AdapterError(f"invalid native tree: {exc}") from exc
    return tree


def map_native(extracted, mappings, input_clusters, pre_excluded):
    required = {"default_tree", "alt_trees", "trunk", "edgelength", "assignments", "merged_clusters", "cpn_removed_clusters", "parameters"}
    if not isinstance(extracted, dict) or not required.issubset(extracted):
        raise AdapterError("native RDS extraction lacks required fields")
    if any(not isinstance(extracted[field], list) for field in ("assignments", "merged_clusters", "cpn_removed_clusters")):
        raise AdapterError("malformed native assignment, merge or removal table")
    reverse = {r["export_id"]: r["canonical_id"] for r in mappings if r["kind"] == "mutation"}
    if len(reverse) != len([r for r in mappings if r["kind"] == "mutation"]) or set(reverse.values()) != set(input_clusters):
        raise AdapterError("mutation mapping differs from exported universe")
    known = set(input_clusters.values())
    trunk = extracted["trunk"]
    if not isinstance(trunk, str) or trunk not in known or not isinstance(extracted["parameters"], dict) or not extracted["parameters"]:
        raise AdapterError("unknown trunk or absent native parameters")
    lengths = extracted["edgelength"]
    if (not isinstance(lengths, dict) or not lengths or not set(lengths).issubset(known)
            or any(type(n) not in (int, float) or not math.isfinite(n) or n <= 0 for n in lengths.values())):
        raise AdapterError("invalid native cluster sizes")
    merges = {}
    for merge in extracted["merged_clusters"]:
        source, target = merge["from_cluster"], merge["to_cluster"]
        if source not in known or target not in known or source == target or source in merges and merges[source] != target:
            raise AdapterError("invalid native cluster merge")
        merges[source] = target
    def final(cluster):
        seen = set()
        while cluster in merges:
            if cluster in seen:
                raise AdapterError("cycle in native cluster merges")
            seen.add(cluster)
            cluster = merges[cluster]
        return cluster
    for cluster in known:
        final(cluster)
    removed = set(extracted["cpn_removed_clusters"])
    if not removed.issubset(known):
        raise AdapterError("unknown copy-number-removed cluster")
    assignments = {}
    for row in extracted["assignments"]:
        key, cluster = row["mutation_key"], row["cluster_id"]
        if key not in reverse or reverse[key] in assignments or cluster not in known:
            raise AdapterError("unknown or duplicate native mutation assignment")
        mutation = reverse[key]
        if cluster != final(input_clusters[mutation]) or cluster in removed:
            raise AdapterError("native assignment disagrees with merges/removals")
        assignments[mutation] = cluster
    expected = {m for m, cluster in input_clusters.items() if final(cluster) not in removed}
    if set(assignments) != expected:
        raise AdapterError("native assignment coverage disagrees with cluster removals")
    if lengths != dict(Counter(assignments.values())):
        raise AdapterError("native cluster sizes disagree with final assignments")
    # Validate topology before excluding clusters that did not reach the default tree.
    representative = native_tree(extracted["default_tree"], trunk, known, {})
    nodes = set(representative["parents"])
    if not nodes.issubset(lengths) or nodes & removed or any(final(n) != n for n in nodes):
        raise AdapterError("default tree retains a removed or merged-away cluster")
    excluded = dict(pre_excluded)
    for mutation, initial in input_clusters.items():
        cluster = final(initial)
        if mutation not in assignments or cluster not in nodes:
            reason = "copy_number_removed" if cluster in removed else "small_cluster_or_absent_from_tree"
            excluded[mutation] = {"stage": "conipher-native", "reasons": [reason]}
        elif cluster in removed:
            raise AdapterError("copy-number-removed mutation retained")
    retained = {m: n for m, n in assignments.items() if m not in excluded}
    representative["assignments"] = retained
    c.validate_tree(representative)
    alternatives, signatures, errors = [], set(), []
    if not isinstance(extracted["alt_trees"], list) or not extracted["alt_trees"]:
        errors.append("missing native alternative set")
    else:
        for index, value in enumerate(extracted["alt_trees"]):
            try:
                tree = native_tree(value, trunk, known, retained)
                if set(tree["parents"]) != nodes:
                    raise AdapterError("alternative tree node set differs from default")
                signature = tuple(sorted(tree["parents"].items()))
                if signature not in signatures:
                    alternatives.append(tree)
                    signatures.add(signature)
            except (AdapterError, ValueError, KeyError, TypeError) as exc:
                errors.append(f"alternative {index + 1}: {exc}")
    return representative, alternatives, excluded, errors


def export_pairs(case_dir, prepared_dir, extracted, output, run_id, *, native_partition=None):
    metadata, _ = c.read_case(case_dir)
    prepared_dir, output = Path(prepared_dir), Path(output)
    artifact = json.loads((prepared_dir / "artifact.json").read_text())
    pair_policy = dict(input_policy=c.input_policy(metadata), artifacts=(metadata, artifact))
    c.require_policy(pair_policy["input_policy"], artifact)
    mappings = prep.table(prepared_dir / "id_mapping.tsv")
    pre_excluded = json.loads((prepared_dir / "exclusions.json").read_text())
    clusters = artifact["input_clusters"]
    if native_partition is not None:
        mappings, clusters, pre_excluded = integrated_assignments(native_partition, mappings, pre_excluded)
    try:
        tree, alternatives, excluded, errors = map_native(extracted, mappings, clusters, pre_excluded)
    except (KeyError, TypeError) as exc:
        raise AdapterError("malformed native fields or mapping") from exc
    output.mkdir(parents=True, exist_ok=True)
    args = dict(clusters=clusters, excluded=excluded, run_id=run_id, mode=artifact["preprocessing_mode"])
    universe = metadata["universe"]["mutations"]
    coverage = c.write_pairs(output / "default.tsv.gz", c.pair_rows(universe, [tree], identity="native_default_tree", **args), **pair_policy)
    support = None
    if not errors:
        support = c.write_pairs(output / "alternatives.tsv.gz", c.pair_rows(universe, alternatives,
            identity="unique_native_alternative_set", normalization=NORMALIZATION, **args), **pair_policy)
    else:
        (output / "alternatives.tsv.gz").unlink(missing_ok=True)
    prep.write_table(output / "final_mapping.tsv", ("mutation_id", "input_cluster", "final_cluster", "status"),
        [{"mutation_id": m, "input_cluster": clusters.get(m, ""), "final_cluster": tree["assignments"].get(m, ""),
          "status": "excluded" if m in excluded else "retained"} for m in sorted(universe)])
    (output / "exclusions.json").write_text(json.dumps(excluded, indent=2, sort_keys=True) + "\n")
    # Count merge-induced pairs by cluster sizes, avoiding another quadratic traversal.
    final_counts = Counter(tree["assignments"].values())
    input_counts = Counter(clusters[m] for m in tree["assignments"])
    choose2 = lambda n: n * (n - 1) // 2
    merge_pairs = sum(map(choose2, final_counts.values())) - sum(map(choose2, input_counts.values()))
    return {"failure_class": "incomplete_uncertainty_extraction" if errors else None,
        "default_coverage": coverage, "alternative_coverage": support, "unique_alternatives": len(alternatives),
        "alternative_errors": errors, "merge_induced_same_clone_pairs": merge_pairs,
        "merged_clusters": len(extracted["merged_clusters"]), "copy_number_removed_clusters": len(extracted["cpn_removed_clusters"]),
        "native_excluded_mutations": len(set(excluded) - set(pre_excluded)),
        "pre_run_excluded_mutations": len(pre_excluded), "default_signature": sorted(tree["parents"].items()),
        "exclusion_agreement": artifact["exclusion_agreement"], "clipped_observations": artifact["clipped_observations"]}


def crosscheck(case_dir, prepared_dir, entry, *, root=ROOT):
    """Compare raw observations only; archived derived fields never select settings."""
    from load_cases import input_path
    source = input_path(entry, root, "conipher")
    mapping_rows = prep.table(Path(prepared_dir) / "id_mapping.tsv")
    mapping = {kind: {r["export_id"]: r["canonical_id"] for r in mapping_rows if r["kind"] == kind}
               for kind in ("mutation", "sample")}
    archived = {}
    selected = set(entry["selected_samples"])
    sample_aliases = {}
    for sample in selected:
        alias = "PREFIX_" + sample.replace(" ", "_") if entry["unit"] == "Pairtree" else (
            "PREFIX_" + sample if entry["collection"] == "D2" else sample)
        if alias in sample_aliases:
            raise AdapterError("archived sample normalization collides")
        sample_aliases[alias] = sample
    for row in prep.table(source):
        sample = sample_aliases.get(row["SAMPLE"])
        if sample in selected:
            key = row["mutation_id"], sample
            if key in archived:
                raise AdapterError("duplicate archived cross-check key")
            archived[key] = row
    differences, derived = {}, {field: 0 for field in ("MUT_COPY", "CCF_OBS", "CCF_PHYLO")}
    checked = 0
    for row in prep.table(Path(prepared_dir) / "input.tsv"):
        native = ":".join(row[f] for f in ("CASE_ID", "CHR", "POS", "REF", "ALT"))
        key = mapping["mutation"][native], mapping["sample"][row["SAMPLE"]]
        reference = archived.pop(key, None)
        checked += 1
        if reference is None:
            differences["missing_identity"] = differences.get("missing_identity", 0) + 1
            continue
        for field in ("CHR", "POS", "REF", "ALT", "REF_COUNT", "VAR_COUNT", "DEPTH", "ACF", "COPY_NUMBER_A", "COPY_NUMBER_B"):
            expected = reference[field]
            if field.startswith("COPY_NUMBER"):
                a, b = float(reference["COPY_NUMBER_A"]), float(reference["COPY_NUMBER_B"])
                expected = max(a, b) if field == "COPY_NUMBER_A" else min(a, b)
            same = str(row[field]) == str(expected) if field in ("CHR", "REF", "ALT") else math.isclose(float(row[field]), float(expected), rel_tol=1e-12, abs_tol=1e-12)
            if not same:
                differences[field] = differences.get(field, 0) + 1
        for field in derived:
            if field in reference and not math.isclose(float(row[field]), float(reference[field]), rel_tol=1e-12, abs_tol=1e-12):
                derived[field] += 1
    metadata, observations = c.read_case(case_dir)
    eligible = set(metadata["universe"]["mutations"]) - set(c.exclusions(observations))
    extra = sum(m in eligible for m, _ in archived)
    if extra:
        differences["unexported_archive_keys"] = extra
    return {"case_id": metadata["case_id"], "rows_checked": checked, "raw_differences": differences,
        "comparison": "independent counts; coordinate identity round-trip" if entry["unit"] == "Pairtree" else "round-trip canonical source file",
        "derived_field_differences": derived,
        "derived_explanation": "All exported frequencies use VAF*(p*CN_t+(1-p)*CN_n)/p and CCF=min(1,MUT_COPY); archived multiplicity and CCF are not estimator inputs.",
        "normalization": "Archived sample codes joined uniquely to declared samples (D2 PREFIX_; Pearsim PREFIX_ and spaces as underscores); CN sorted major/minor; selected samples and common eligibility only"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--mode", required=True, choices=c.MODES)
    parser.add_argument("--input-policy", choices=c.INPUT_POLICIES, default="v1")
    args = parser.parse_args(argv)
    if args.input_policy == "v2":
        import input_policy_panel
        panel = input_policy_panel.load_effective("conipher", ROOT)
    else:
        import conipher_panel
        panel = json.loads((ROOT / "manifests/conipher_panel.json").read_text())
        conipher_panel.check(panel, ROOT)
    output = prepare(ROOT / c.policy_root("canonical", args.input_policy) / args.case,
                     args.mode, panel, input_policy=args.input_policy)
    print(f"prepared {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
