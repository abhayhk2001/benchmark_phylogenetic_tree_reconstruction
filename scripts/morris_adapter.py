"""Shared checked Pairtree/Orchard inputs; identifiers and derived data stay local."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import derived_inputs
import phyclone_preprocess as prep
from run_phyclone import verify_artifact

ROOT = Path(__file__).resolve().parent.parent
SSM_FIELDS = ("id", "name", "var_reads", "total_reads", "var_read_prob")


class AdapterError(ValueError):
    def __init__(self, message, failure_class="invalid_output"):
        super().__init__(message)
        self.failure_class = failure_class
        self.classification = failure_class


def tsv(fields, rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def input_payload(metadata, observations, clusters, *, excluded=None, input_policy="v1"):
    """Code a selected-sample grid without consulting truth or archived frequencies."""
    c.validate_case(metadata, observations)
    c.require_policy(input_policy, metadata)
    universe, samples = metadata["universe"]["mutations"], metadata["universe"]["samples"]
    canonical_dropped = c.exclusions(observations) if excluded is None else excluded
    if set(clusters) - set(universe) or (set(universe) - set(canonical_dropped)) - set(clusters):
        raise AdapterError("shared partition does not cover eligible mutations", "preprocessing_failure")
    dropped = {m: {"stage": value["stage"], "reasons": list(value["reasons"])}
               for m, value in canonical_dropped.items()}
    estimate_row, read_probability = derived_inputs.estimators(input_policy)
    observed, estimates, probabilities = {}, {}, {}
    for row in observations:
        key = row["mutation_id"], row["sample_id"]
        observed[key] = row
        estimates[key] = estimate_row(row)
        probabilities[key] = read_probability(row)
        if probabilities[key]["reason"]:
            item = dropped.setdefault(row["mutation_id"], {"stage": "preprocessing", "reasons": []})
            item["reasons"] = sorted(set(item["reasons"]) | {probabilities[key]["reason"]})
    kept = set(universe) - set(dropped)
    if not kept:
        raise AdapterError("no supported mutations remain after pre-run exclusions", "unsupported_input")
    variant_codes = {m: f"s{i}" for i, m in enumerate(sorted(universe)) if m in kept}
    sample_codes = {sample: f"S{i}" for i, sample in enumerate(samples, 1)}
    retained_clusters = sorted({clusters[m] for m in kept})
    nodes = {cluster: str(i) for i, cluster in enumerate(retained_clusters, 1)}
    input_clusters = {m: nodes[clusters[m]] for m in sorted(kept)}
    params_clusters = [[variant_codes[m] for m in sorted(kept) if clusters[m] == cluster]
                       for cluster in retained_clusters]
    rows = []
    for mutation in sorted(kept):
        ordered = [observed[mutation, sample] for sample in samples]
        code = variant_codes[mutation]
        rows.append({"id": code, "name": code,
            "var_reads": ",".join(str(row["alt_counts"]) for row in ordered),
            "total_reads": ",".join(str(row["depth"]) for row in ordered),
            "var_read_prob": ",".join(str(probabilities[mutation, sample]["omega"]) for sample in samples)})
    mappings = [{"kind": "mutation", "export_id": variant_codes[m], "canonical_id": m,
                 "node_id": input_clusters[m]} for m in sorted(kept)]
    mappings += [{"kind": "sample", "export_id": sample_codes[s], "canonical_id": s, "node_id": ""}
                 for s in samples]
    mappings += [{"kind": "cluster", "export_id": nodes[n], "canonical_id": n, "node_id": nodes[n]}
                 for n in retained_clusters]
    excluded_rows = [{"mutation_id": m, "stage": dropped[m]["stage"], "reasons": ";".join(dropped[m]["reasons"])}
                     for m in sorted(dropped)]
    # CONIPHER applies the same estimate() eligibility on top of the common exclusions.
    conipher_dropped = set(canonical_dropped) | {m for (m, _), result in estimates.items() if result["reason"]}
    info = {"schema_version": 1, "input_clusters": input_clusters, "exclusions": dropped,
        "variant_codes": variant_codes, "sample_codes": sample_codes, "params_clusters": params_clusters,
        "exported_mutations": len(kept), "exported_clusters": len(params_clusters), "excluded_mutations": len(dropped),
        "clipped_observations": sum(result["clipped"] for result in estimates.values()),
        "omega_assumption": "one mutant copy per affected cancer cell; no multiplicity inference",
        "omega_formula": "p / (p * (major_cn + minor_cn) + (1 - p) * normal_cn)",
        "exclusion_agreement": {"same_mutation_set": set(dropped) == set(canonical_dropped) == conipher_dropped,
            "phyclone_excluded": len(canonical_dropped), "conipher_excluded": len(conipher_dropped),
            "morris_excluded": len(dropped), "phyclone_symmetric_difference": sorted(set(dropped) ^ set(canonical_dropped)),
            "conipher_symmetric_difference": sorted(set(dropped) ^ conipher_dropped)}}
    if input_policy == "v2":
        info.update(omega_assumption="per-observation multiplicity bounded by tumor major CN",
                    omega_formula="min(1, m * p / (p * (major_cn + minor_cn) + (1 - p) * normal_cn))")
    return {"inputs.ssm": tsv(SSM_FIELDS, rows),
        "inputs.params.json": json.dumps({"samples": list(sample_codes.values()), "clusters": params_clusters,
                                          "garbage": []}, indent=2) + "\n",
        "id_mapping.tsv": tsv(("kind", "export_id", "canonical_id", "node_id"), mappings),
        "exclusions.tsv": tsv(("mutation_id", "stage", "reasons"), excluded_rows)}, info


def prepare(case_dir, mode, panel, *, root=ROOT, input_policy="v1"):
    case_dir, root = Path(case_dir), Path(root)
    metadata, observations = c.read_case(case_dir)
    c.require_policy(input_policy, metadata)
    case_id = metadata["case_id"]
    entries = [*panel["cases"], {"panel_id": "D3-selected", "preprocessing_modes": ["estimated-pyclone-vi"]}]
    entry = next((entry for entry in entries if entry["panel_id"] == case_id), None)
    if entry is None or mode not in entry["preprocessing_modes"]:
        raise AdapterError("undeclared Pairtree/Orchard case/mode", "unsupported_input")
    declared = next((item for item in panel["shared_partitions"] if item["case_id"] == case_id and item["mode"] == mode), None)
    if declared is None:
        raise AdapterError("undeclared shared partition", "preprocessing_failure")
    shared = root / c.policy_root("derived", input_policy) / case_id / mode / "bundle-1"
    if not (shared / "artifact.json").exists():
        failure = "unsupported_input" if entry.get("unit") == "CONIPHER_Noise" and mode == "synthetic-oracle" else "preprocessing_failure"
        raise AdapterError("shared bundle-1 partition unavailable; no partition imputed", failure)
    shared_artifact = verify_artifact(shared, case_dir, mode)
    if c.sha256(shared / "artifact.json") != declared["artifact_sha256"]:
        raise AdapterError("shared partition differs from frozen panel", "preprocessing_failure")
    dropped = c.partition_exclusions(observations, json.loads((shared / "exclusions.json").read_text()), mode)
    clusters = prep.cluster_assignments(prep.table(shared / "clusters.tsv"),
        set(metadata["universe"]["mutations"]) - set(dropped), metadata["universe"]["samples"])
    payload, info = input_payload(metadata, observations, clusters, excluded=dropped, input_policy=input_policy)
    info.update(case_id=case_id, preprocessing_mode=mode, seed_bundle=1,
        selected_samples=metadata["universe"]["samples"], shared_partition=str(shared.relative_to(root)),
        shared_artifact_sha256=c.sha256(shared / "artifact.json"), canonical_hashes=shared_artifact["canonical_hashes"], **c.policy_fields(input_policy))
    info["files"] = {name: hashlib.sha256(value.encode()).hexdigest() for name, value in payload.items()}
    payload["artifact.json"] = json.dumps(info, indent=2, sort_keys=True, allow_nan=False) + "\n"
    output = shared / "morris"
    if output.exists():
        if any(not (output / name).is_file() or (output / name).read_bytes() != value.encode() for name, value in payload.items()):
            raise AdapterError("existing shared export differs; refusing reuse", "preprocessing_failure")
        return output
    output.mkdir(parents=True)
    for name, value in payload.items():
        (output / name).write_text(value)
    return output


def map_native(extracted, mappings, input_clusters, pre_excluded, *, tool):
    """Map fixed clusters and select a representative explicitly, never by index."""
    if tool not in ("pairtree", "orchard") or extracted.get("tool") != tool:
        raise AdapterError("unknown or mismatched native tool")
    required = {"struct", "count", "llh", "prob", "clusters", "garbage"}
    if tool == "pairtree":
        required |= {"phi", "accept_rate"}
    if not required.issubset(extracted):
        raise AdapterError("native extraction lacks required fields")
    reverse = {r["export_id"]: r["canonical_id"] for r in mappings if r["kind"] == "mutation"}
    if (len(reverse) != len([r for r in mappings if r["kind"] == "mutation"])
            or len(set(reverse.values())) != len(reverse) or set(reverse.values()) != set(input_clusters)
            or set(input_clusters) & set(pre_excluded)):
        raise AdapterError("native identifier mapping differs from exported universe")
    nodes = set(input_clusters.values())
    expected_nodes = {str(i) for i in range(1, len(nodes) + 1)}
    if not nodes or nodes != expected_nodes:
        raise AdapterError("input cluster nodes must be consecutive and start at one")
    clusters = extracted["clusters"]
    if not isinstance(clusters, list) or len(clusters) != len(nodes) or extracted["garbage"] != []:
        raise AdapterError("native cluster count or garbage differs from fixed input")
    for i, cluster in enumerate(clusters, 1):
        expected = {code for code, m in reverse.items() if input_clusters[m] == str(i)}
        if not isinstance(cluster, list) or len(cluster) != len(expected) or set(cluster) != expected:
            raise AdapterError("native cluster membership differs from fixed input")
    structures = extracted["struct"]
    if not isinstance(structures, list) or not structures:
        raise AdapterError("no native candidate structures", "no_valid_reconstruction")
    n = len(structures)
    if any(not isinstance(extracted[key], list) or len(extracted[key]) != n for key in ("count", "llh", "prob")):
        raise AdapterError("native candidate array lengths differ")
    if (any(type(v) is not int or v <= 0 for v in extracted["count"])
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in extracted["llh"])):
        raise AdapterError("non-finite likelihood or invalid search count")
    if tool == "pairtree" and (not isinstance(extracted["phi"], list) or len(extracted["phi"]) != n):
        raise AdapterError("native phi length differs")
    trees = []
    for parents in structures:
        if (not isinstance(parents, list) or len(parents) != len(nodes)
                or any(type(p) is not int or not 0 <= p <= len(nodes) for p in parents)):
            raise AdapterError("native parents vector has an unknown or missing node")
        tree = {"root": "0", "parents": {str(i): str(p) for i, p in enumerate(parents, 1)},
                "assignments": dict(input_clusters), "count": 1}
        try:
            c.validate_tree(tree)
        except (KeyError, ValueError) as exc:
            raise AdapterError("invalid rooted native parents vector") from exc
        trees.append(tree)
    probs = extracted["prob"]
    finite_probs = all(type(p) in (int, float) and math.isfinite(p) for p in probs)
    weights_valid = (finite_probs and all(0 <= p <= 1 + 1e-9 for p in probs)
                     and math.isclose(math.fsum(probs), 1, rel_tol=0, abs_tol=1e-9))
    llh_best = max(range(n), key=lambda i: extracted["llh"][i])
    prob_best = max(range(n), key=lambda i: probs[i]) if finite_probs else None
    selection = "argmax_prob" if tool == "pairtree" else "argmax_llh_native_tie_order"
    if tool == "pairtree" and prob_best is None:
        # Invalid support cannot erase a valid representative under the documented score.
        score = [math.log(count) + llh for count, llh in zip(extracted["count"], extracted["llh"])]
        index = max(range(n), key=lambda i: score[i])
        selection = "argmax_log_count_plus_llh_invalid_prob"
    else:
        index = prob_best if tool == "pairtree" else llh_best
        score = probs if tool == "pairtree" else extracted["llh"]
    unique = {}
    for i, (parents, tree) in enumerate(zip(structures, trees)):
        signature = tuple(parents)
        if signature not in unique:
            unique[signature] = dict(tree, weight=0.0)
        if weights_valid:
            unique[signature]["weight"] += probs[i]
    return {"representative": trees[index], "representative_index": index,
        "index_zero_is_representative": index == 0,
        "index_zero_is_argmax_prob": None if prob_best is None else prob_best == 0,
        "index_zero_is_argmax_llh": llh_best == 0,
        "argmax_prob_equals_argmax_llh": None if prob_best is None else prob_best == llh_best,
        "representative_tie": sum(value == score[index] for value in score) > 1,
        "representative_selection": selection,
        "tie_policy": "first in native array order; pinned Orchard parsimony score is unused",
        "candidate_count": n, "unique_structures": len(unique), "duplicate_structures": n - len(unique),
        "trees": list(unique.values()) if weights_valid else [],
        "normalization": "pairtree_documented_tree_probability" if tool == "pairtree" else "orchard_approximate_candidate_support",
        "failure_class": None if weights_valid else "incomplete_uncertainty_extraction",
        "accept_rate": extracted.get("accept_rate"), "search_counts": extracted["count"]}


def export_pairs(case_dir, prepared, extracted, output, run_id, *, tool):
    """Write representative and separately labelled weighted support artifacts locally."""
    metadata, _ = c.read_case(case_dir)
    prepared, output = Path(prepared), Path(output)
    artifact = json.loads((prepared / "artifact.json").read_text())
    if artifact["case_id"] != metadata["case_id"]:
        raise AdapterError("prepared artifact belongs to a different canonical case")
    pair_policy = dict(input_policy=c.input_policy(metadata), artifacts=(metadata, artifact))
    c.require_policy(pair_policy["input_policy"], artifact)
    mapped = map_native(extracted, prep.table(prepared / "id_mapping.tsv"), artifact["input_clusters"],
                        artifact["exclusions"], tool=tool)
    output.mkdir(parents=True, exist_ok=True)
    kwargs = dict(clusters=artifact["input_clusters"], excluded=artifact["exclusions"], run_id=run_id,
                  mode=artifact["preprocessing_mode"])
    universe = metadata["universe"]["mutations"]
    representative = c.write_pairs(output / "representative_pairs.tsv.gz",
        c.pair_rows(universe, [mapped["representative"]], **kwargs, identity="representative",
                    normalization=f"{tool}_representative_tree"), **pair_policy)
    support = None
    if mapped["failure_class"] is None:
        support = c.write_pairs(output / "native_support_pairs.tsv.gz",
            c.weighted_pair_rows(universe, mapped["trees"], **kwargs, identity="native_support",
                                 normalization=mapped["normalization"]), **pair_policy)
    else:
        (output / "native_support_pairs.tsv.gz").unlink(missing_ok=True)
    (output / "canonical_trees.json").write_text(json.dumps(mapped, indent=2, allow_nan=False) + "\n")
    summary = {key: value for key, value in mapped.items() if key not in ("trees", "representative")}
    summary.update(representative_signature=sorted(mapped["representative"]["parents"].items()),
                   representative_coverage=representative, support_coverage=support)
    (output / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    return summary


def crosscheck(case_dir, prepared_dir, entry, *, root=ROOT):
    """Check archived identities/counts and explain derived-omega policy separately."""
    from load_cases import input_path, integer
    metadata, observations = c.read_case(case_dir)
    artifact = json.loads((Path(prepared_dir) / "artifact.json").read_text())
    expected = {(r["mutation_id"], r["sample_id"]): r for r in observations}
    exported = prep.table(Path(prepared_dir) / "inputs.ssm")
    codes = {code: mutation for mutation, code in artifact["variant_codes"].items()}
    if len(exported) != len(codes) or {row["id"] for row in exported} != set(codes):
        raise AdapterError("duplicate, missing or unknown exported mutation identity")
    counts_source = metadata["field_provenance"]["alt_counts"]["source"]
    results = []
    for tool in ("pairtree", "orchard"):
        files = [source for source in entry["source_files"] if source["method"] == tool]
        if not files:
            results.append({"tool": tool, "comparison": "unavailable", "reason": "No archived input exists; no agreement claimed."})
            continue
        ssm_name = "corrected_ssms.tsv" if any(Path(item["relative_path"]).name == "corrected_ssms.tsv" for item in files) else "ssms.tsv"
        params_name = "rem_garb_params_corrected.json" if any(Path(item["relative_path"]).name == "rem_garb_params_corrected.json" for item in files) else "params.json"
        ssm_path, params_path = (input_path(entry, root, tool, name) for name in (ssm_name, params_name))
        params = json.loads(params_path.read_text())
        source_samples = params["samples"]
        if len(source_samples) != len(set(source_samples)) or not set(metadata["universe"]["samples"]).issubset(source_samples):
            raise AdapterError("archived sample identities are missing or collide")
        archived, archive_ids = {}, {}
        for row in prep.table(ssm_path):
            mutation = row["name"]
            if mutation in archived or row["id"] in archive_ids:
                raise AdapterError("duplicate archived mutation identity")
            vectors = {field: row[field].split(",") for field in ("var_reads", "total_reads", "var_read_prob")}
            if any(len(values) != len(source_samples) for values in vectors.values()):
                raise AdapterError("archived sample vector length mismatch")
            archived[mutation], archive_ids[row["id"]] = vectors, mutation
        differences, omega_differences, formula_mismatches, checked = {}, 0, 0, 0
        omega_groups = {}
        for row in exported:
            mutation = codes[row["id"]]
            reference = archived.get(mutation)
            if reference is None:
                differences["missing_mutation"] = differences.get("missing_mutation", 0) + 1
                continue
            for index, sample in enumerate(metadata["universe"]["samples"]):
                checked += 1
                source_index = source_samples.index(sample)
                observation = expected[mutation, sample]
                for field, canonical_field in (("var_reads", "alt_counts"), ("total_reads", "depth")):
                    value = integer(row[field].split(",")[index], "shared export count")
                    archived_value = integer(reference[field][source_index], "archived count")
                    if value != archived_value or value != observation[canonical_field]:
                        differences[field] = differences.get(field, 0) + 1
                value = float(row["var_read_prob"].split(",")[index])
                formula = derived_inputs.omega(observation)["omega"]
                if formula is None or not math.isclose(value, formula, rel_tol=1e-12, abs_tol=1e-12):
                    formula_mismatches += 1
                if not math.isclose(value, float(reference["var_read_prob"][source_index]), rel_tol=1e-12, abs_tol=1e-12):
                    omega_differences += 1
                    group = (float(reference["var_read_prob"][source_index]), value, observation["purity"],
                             observation["major_cn"] + observation["minor_cn"], observation["normal_cn"])
                    omega_groups[group] = omega_groups.get(group, 0) + 1
        canonical_retained = set(artifact["variant_codes"])
        unknown = set(archived) - set(metadata["universe"]["mutations"])
        if unknown:
            differences["archive_identity_outside_universe"] = len(unknown)
        if set(params.get("garbage", [])) - set(archive_ids):
            raise AdapterError("unknown archived garbage mutation")
        garbage = {archive_ids[code] for code in params.get("garbage", [])}
        source_name = ssm_path.relative_to(root).as_posix()
        comparison = "round-trip" if counts_source == source_name else "independent"
        results.append({"tool": tool, "comparison": comparison,
            "raw_field_comparisons": {field: {"comparison": comparison,
                "canonical_source": metadata["field_provenance"][field]["source"], "archived_source": source_name}
                for field in ("alt_counts", "ref_counts", "depth")},
            "identity_comparison": {"canonical_source": metadata["field_provenance"]["mutation_id"]["source"],
                "archived_source": source_name, "join": "archive name to canonical mutation_id; params.samples to selected sample_id"},
            "archived_ssm": source_name, "archived_params": params_path.relative_to(root).as_posix(),
            "observations_checked": checked, "raw_differences": differences,
            "omega_differences": omega_differences, "unexplained_omega_differences": formula_mismatches,
            "omega_difference_groups": [{"archived_omega": group[0], "exported_omega": group[1],
                "purity": group[2], "tumour_total_cn": group[3], "normal_cn": group[4], "observations": count}
                for group, count in sorted(omega_groups.items())],
            "omega_explanation": "Every exported omega is checked as p/(p*CN_t+(1-p)*CN_n) from canonical observations; each difference group records the exact formula operands and both values. Archived omega is replaced by this declared one-copy policy and is never input or selector.",
            "garbage_policy": {"archived_garbage_mutations": len(garbage), "exported_garbage_mutations": 0,
                "pre_run_excluded_mutations": len(artifact["exclusions"]),
                "archived_present_but_pre_run_excluded": len(set(archived) - canonical_retained),
                "archived_garbage_retained_by_common_policy": len(garbage & canonical_retained),
                "explanation": "Exclusion-policy difference: common canonical and estimator unsupported mutations are dropped before export; garbage=[]; archived garbage flags never select eligibility."},
            "cluster_policy": "Frozen bundle-1 partition only; archived clusters and outputs are not used."})
    return {"case_id": metadata["case_id"], "comparisons": results,
        "unexplained_count_or_identity_differences": sum(sum(item.get("raw_differences", {}).values()) for item in results),
        "unexplained_omega_differences": sum(item.get("unexplained_omega_differences", 0) for item in results)}


def crosscheck_panel(panel, *, root=ROOT):
    root = Path(root)
    entries = [next(entry for entry in panel["cases"] if entry["unit"] == "CONIPHER_No-Noise"),
        next(entry for entry in panel["cases"] if entry["role"] == "hard-case"),
        next(entry for entry in panel["cases"] if entry["unit"] == "p2_wgs")]
    records = []
    for entry in entries:
        case_dir = root / "data/canonical" / entry["panel_id"]
        prepared = prepare(case_dir, "estimated-pyclone-vi", panel, root=root)
        record = crosscheck(case_dir, prepared, entry, root=root)
        if record["unexplained_count_or_identity_differences"] or record["unexplained_omega_differences"]:
            raise AdapterError("archived cross-check has unexplained count, identity or omega differences")
        records.append(record)
    fscrp = next(entry for entry in panel["cases"] if entry["unit"] == "FS-CRP_Loss")
    availability = {tool: any(source["method"] == tool for source in fscrp["source_files"])
                    for tool in ("pairtree", "orchard")}
    if any(availability.values()):
        raise AdapterError("FS-CRP archived input unexpectedly exists; review the declared cross-check")
    return {"schema_version": 1, "comparisons": records,
        "no_archived_input": {"case_id": fscrp["panel_id"], "availability": availability,
            "reason": "No archived Pairtree or Orchard FS-CRP input exists; no agreement claimed."},
        "selection_inputs": "Frozen panel and bundle-1 partitions only; archived fields, clusters and output status never select inputs or settings."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "crosscheck"))
    parser.add_argument("--case")
    parser.add_argument("--mode", choices=c.MODES, default="estimated-pyclone-vi")
    parser.add_argument("--input-policy", choices=c.INPUT_POLICIES, default="v1")
    args = parser.parse_args(argv)
    import pairtree_orchard_panel
    panel = json.loads((ROOT / "manifests/pairtree_orchard_panel.json").read_text())
    pairtree_orchard_panel.check(panel, ROOT)
    if args.action == "prepare":
        if args.case is None:
            parser.error("prepare requires --case")
        if args.input_policy == "v2":
            import input_policy_panel
            panel = input_policy_panel.load_effective("pairtree", ROOT)
        output = prepare(ROOT / c.policy_root("canonical", args.input_policy) / args.case,
                         args.mode, panel, input_policy=args.input_policy)
        print(f"prepared {output.relative_to(ROOT)}")
    else:
        if args.input_policy != "v1":
            parser.error("archive crosscheck uses v1")
        result = crosscheck_panel(panel)
        result["panel_sha256"] = c.sha256(ROOT / "manifests/pairtree_orchard_panel.json")
        target = ROOT / "runs/morris-crosscheck.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print("Shared archived-input cross-check passed: three cases; zero unexplained differences; FS-CRP unavailable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
