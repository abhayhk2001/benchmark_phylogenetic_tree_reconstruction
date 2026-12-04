#!/usr/bin/env python3
"""Export canonical observations and run explicitly labelled clustering modes."""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import derived_inputs
from run_in_env import require_local_inputs

ROOT = Path(__file__).resolve().parent.parent


class PreprocessingError(ValueError):
    def __init__(self, message, *, failure_class="preprocessing_failure"):
        super().__init__(message)
        self.failure_class = failure_class


def table(path):
    opener = gzip.open if Path(path).suffix == ".gz" else open
    with opener(path, "rt", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write_table(path, fields, rows):
    with Path(path).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def cluster_assignments(rows, mutations, samples):
    """Reject incomplete, split, or foreign assignments instead of silently dropping."""
    assignments, seen = {}, set()
    has_samples = bool(rows) and "sample_id" in rows[0]
    for row in rows:
        mutation, cluster = str(row["mutation_id"]), str(row["cluster_id"])
        if mutation not in mutations or not cluster or cluster == "-1":
            raise PreprocessingError("unknown mutation or invalid cluster assignment")
        if mutation in assignments and assignments[mutation] != cluster:
            raise PreprocessingError(f"mutation split across input clusters: {mutation}")
        assignments[mutation] = cluster
        key = (mutation, row["sample_id"]) if has_samples else mutation
        if key in seen:
            raise PreprocessingError("duplicate cluster key")
        seen.add(key)
        if has_samples and row["sample_id"] not in samples:
            raise PreprocessingError("unselected sample reached cluster artifact")
        if "cellular_prevalence" in row:
            value = float(row["cellular_prevalence"])
            # Archived observed CCF estimates can exceed 1; pinned input schema allows them.
            if not math.isfinite(value) or value < 0:
                raise PreprocessingError("invalid cluster prevalence")
    if set(assignments) != set(mutations):
        raise PreprocessingError("cluster artifact does not cover exported mutations")
    if has_samples and len(seen) != len(mutations) * len(samples):
        raise PreprocessingError("incomplete cluster sample coverage")
    return assignments


def oracle_rows(evaluation, mutations, *, excluded=None):
    assignments = {}
    for node in evaluation["truth_tree"]["nodes"]:
        for mutation in node.get("snvs", []):
            if mutation in assignments:
                raise PreprocessingError("duplicate mutation in oracle clusters")
            assignments[mutation] = str(node["id"])
    if set(mutations) - set(assignments):
        raise PreprocessingError("true cluster missing for exported mutation")
    for mutation in sorted(mutations):
        if assignments[mutation] == "-1" and excluded is not None:
            value = excluded.setdefault(mutation, {"stage": "preprocessing", "reasons": []})
            value["reasons"] = sorted(set(value["reasons"]) | {c.ORACLE_TRUTH_NOISE})
    # Only the mutation partition is read; prevalence/frequency fields are unused.
    return [{"mutation_id": m, "cluster_id": assignments[m]} for m in sorted(mutations) if assignments[m] != "-1"]


def wrapped(root, image, run_id, inputs, command, settings, seed, panel, *, wrapper_root=None):
    amendment = panel.get("amendment", False)
    v2 = panel.get("input_policy") == "v2"
    stage = "input-policy-v2-preprocessing" if v2 else "amendment-preprocessing" if amendment else None
    if stage:
        settings = {**settings, "phase": stage}
    spent = 0.0
    previous = () if wrapper_root is not None else (root / "runs").glob("*/execution.json")
    for path in previous:
        record = json.loads(path.read_text())
        phase = record.get("settings", {}).get("phase")
        matches = (phase == stage if stage else
                   phase != "input-policy-v2-preprocessing"
                   and record["run_id"].startswith(("cluster-", "phyclone-"))
                   and "-pilot-" not in record["run_id"])
        if matches:
            spent += float(record["limits"]["cpus"]) * float(record.get("elapsed_seconds") or 0)
    reserve = panel["budget"][f"{stage}_seconds" if v2 else
                              "amendment_preprocessing_seconds" if amendment else "validation_safety_limit_seconds"]
    budget = panel["budget"][f"{stage}_cpu_hours" if v2 else
                             "amendment_preprocessing_cpu_hours" if amendment else "validation_cpu_hours"]
    if spent + reserve > budget * 3600:
        raise PreprocessingError("validation CPU-hour budget cannot fund next clustering job")
    args = [sys.executable, "-I", str((wrapper_root or root) / "scripts/run_in_env.py"), "--image", image,
            "--run-id", run_id, "--seed", str(seed), "--cpus", "1", "--memory", panel["budget"]["memory"],
            "--timeout", str(reserve)]
    if wrapper_root is not None:
        require_local_inputs(root, inputs)
        args += ["--runs-dir", str(root / "runs")]
    for path in inputs:
        args += ["--input", str(path)]
    for key, value in settings.items():
        args += ["--setting", f"{key}={value}"]
    result = subprocess.run([*args, "--", *command], check=False)
    execution = root / "runs" / run_id / "execution.json"
    if not execution.exists():
        raise PreprocessingError("execution wrapper failed before writing its record")
    record = json.loads(execution.read_text())
    if result.returncode or record["exit_status"] or not record["inputs"]["unchanged"]:
        raise PreprocessingError(f"clustering failed; see {execution.relative_to(root)}")
    return root / "runs" / run_id / "out", str(execution.relative_to(root))


def sensitivity_inputs(observations, samples, output, *, input_policy="v1"):
    by_mutation = {}
    for row in observations:
        by_mutation.setdefault(row["mutation_id"], {})[row["sample_id"]] = row
    mapping, rows = {}, []
    for i, mutation in enumerate(sorted(by_mutation)):
        export_id = f"s{i}"
        mapping[export_id] = mutation
        ordered = [by_mutation[mutation][sample] for sample in samples]
        if input_policy == "v2":
            omega = [derived_inputs.omega_multiplicity(row)["omega"] for row in ordered]
        else:
            omega = [r["purity"] / (r["purity"] * (r["major_cn"] + r["minor_cn"])
                     + (1 - r["purity"]) * r["normal_cn"]) for r in ordered]
        rows.append({"id": export_id, "name": mutation,
                     "var_reads": ",".join(str(r["alt_counts"]) for r in ordered),
                     "total_reads": ",".join(str(r["depth"]) for r in ordered),
                     "var_read_prob": ",".join(map(str, omega))})
    write_table(output / "sensitivity.ssm", ["id", "name", "var_reads", "total_reads", "var_read_prob"], rows)
    (output / "sensitivity.params.json").write_text(json.dumps({"samples": samples,
        "clusters": [[export_id] for export_id in mapping], "garbage": []}) + "\n")
    return mapping


def prepare(case_dir, mode, panel, *, bundle=1, root=ROOT, input_policy="v1", wrapper_root=None):
    metadata, observations = c.read_case(case_dir)
    c.require_policy(input_policy, metadata)
    if mode not in c.case_modes(metadata):
        raise PreprocessingError(f"mode {mode} is not declared for this case")
    clusterer = metadata["recommended_clusterer"] if mode == c.RECOMMENDED_MODE else mode
    output = root / c.policy_root("derived", input_policy) / metadata["case_id"] / mode / f"bundle-{bundle}"
    if output.exists():
        raise PreprocessingError(f"{output} exists; retain provenance rather than overwrite")
    dropped = c.exclusions(observations)
    baseline_exclusions = set(dropped)
    mutations = set(metadata["universe"]["mutations"]) - set(dropped)
    samples = metadata["universe"]["samples"]
    oracle = None
    full_data = None
    borrowed = None
    if mode in c.SUBSET_MODES and "biopsy_subset" not in metadata:
        raise PreprocessingError("biopsy preprocessing modes require a declared subset")
    if mode == "common-cluster":
        from run_phyclone import verify_artifact

        parent = metadata["biopsy_subset"]["parent_case_id"]
        parent_root = wrapper_root or root
        parent_case = parent_root / c.policy_root("canonical", input_policy) / parent
        full = parent_root / c.policy_root("derived", input_policy) / parent / "estimated-pyclone-vi/bundle-1"
        full_data = verify_artifact(full, parent_case, "estimated-pyclone-vi")
        if full_data["canonical_hashes"] != metadata["biopsy_subset"]["parent_hashes"]:
            raise PreprocessingError("full-data partition differs from the parent recorded for this subset")
        full_data = c.sha256(full / "artifact.json")
        assignment = {}
        for row in table(full / "clusters.tsv"):
            mutation, cluster = row["mutation_id"], row["cluster_id"]
            if assignment.setdefault(mutation, cluster) != cluster:
                raise PreprocessingError("full-data mutation has ambiguous clusters")
        missing = mutations - assignment.keys()
        dropped.update({m: {"stage": "preprocessing", "reasons": [c.FULL_DATA_PARTITION_EXCLUSION]}
                        for m in sorted(missing)})
        mutations -= missing
        borrowed = [{"mutation_id": m, "cluster_id": assignment[m]} for m in sorted(mutations)]
    if mode == "synthetic-oracle":
        evaluation = json.loads((Path(case_dir) / "evaluation/evaluation.json").read_text())
        oracle = oracle_rows(evaluation, mutations, excluded=dropped)
        mutations -= set(dropped)
    if not mutations:
        raise PreprocessingError("no supported mutations remain after pre-run exclusions")
    reused = None
    if input_policy == "v2" and mode == "estimated-pyclone-vi":
        from run_phyclone import verify_artifact

        old_case = root / c.policy_root("canonical", "v1") / metadata["case_id"]
        old_partition = root / c.policy_root("derived", "v1") / metadata["case_id"] / mode / output.name
        if old_case.exists() and (old_partition / "artifact.json").exists():
            old_metadata, old_observations = c.read_case(old_case)
            old_mutations = set(old_metadata["universe"]["mutations"]) - set(c.exclusions(old_observations))
            if old_mutations == mutations:
                reused = verify_artifact(old_partition, old_case, mode)
    payload = c.input_bytes(metadata, observations)
    if set(dropped) - baseline_exclusions:
        lines = list(csv.DictReader(payload.decode().splitlines(), delimiter="\t"))
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=c.INPUT_FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(row for row in lines if row["mutation_id"] not in dropped)
        payload = stream.getvalue().encode()
    output.mkdir(parents=True)
    (output / "data.tsv").write_bytes(payload)
    (output / "clusterer.tsv").write_bytes(payload)
    (output / "exclusions.json").write_text(json.dumps(dropped, indent=2) + "\n")
    write_table(output / "id_mapping.tsv", ["kind", "export_id", "canonical_id"],
                [{"kind": kind, "export_id": value, "canonical_id": value}
                 for kind, values in (("mutation", sorted(mutations)), ("sample", samples)) for value in values])
    seed = next(s for s in panel["seed_bundles"] if s["bundle"] == bundle)
    execution, settings, prevalence = None, {}, None
    if clusterer in ("estimated-pyclone-vi", "available-data"):
        settings = panel["clustering_settings"]["estimated-pyclone-vi"]
        if reused:
            rows = table(old_partition / "clusters.tsv")
            execution = reused["execution_record"]
        else:
            run_id = f"cluster-{metadata['case_id']}-{mode}-b{bundle}"
            if input_policy == "v2":
                run_id += "-input-policy-v2"
            native, execution = wrapped(root, "pyclone-vi", run_id, [output],
                ["sh", "-c", 'pyclone-vi fit -i "$1" -o /out/clusters.h5 -c "$2" -d beta-binomial -r "$3" --seed "$4" && '
                 'pyclone-vi write-results-file -i /out/clusters.h5 -o /out/clusters.tsv', "cluster",
                 f"/inputs/{output.name}/clusterer.tsv", str(settings["num_clusters"]),
                 str(settings["num_restarts"]), str(seed["pyclone_vi"])],
                {**settings, "preprocessing_mode": mode, "input_sha256": c.sha256(output / "data.tsv")},
                seed["pyclone_vi"], panel, **({"wrapper_root": wrapper_root} if wrapper_root is not None else {}))
            rows = table(native / "clusters.tsv")
        prevalence = "PyClone-VI estimated from selected-biopsy counts, purity, and CN only"
    elif mode == "synthetic-oracle":
        rows = oracle
    elif mode == "common-cluster":
        rows = borrowed
    elif mode == "archived-hgsoc-study":
        entry = next(entry for entry in panel["cases"] if entry["panel_id"] == metadata["case_id"])
        source = next(f for f in entry["source_files"] if f["method"] == "phyclone_outliers"
                      and f["role"] == "study_cluster")
        path = root / "data/extracted" / entry["collection"] / source["relative_path"]
        rows = [{field: row[field] for field in ("mutation_id", "sample_id", "cluster_id", "cellular_prevalence")}
                for row in table(path) if row["mutation_id"] in mutations and row["sample_id"] in samples]
        prevalence = "archived HGSOC study-cluster cellular_prevalence (separate study mode)"
    elif clusterer == "clustervars-sensitivity":
        kept = [r for r in observations if r["mutation_id"] in mutations]
        mapping = sensitivity_inputs(kept, samples, output, input_policy=input_policy)
        settings = panel["clustering_settings"][clusterer]
        run_id = f"cluster-{metadata['case_id']}-{mode}-b{bundle}"
        if input_policy == "v2":
            run_id += "-input-policy-v2"
        native, execution = wrapped(root, "pairtree", run_id, [output],
            ["clustervars", "--seed", str(seed["clustervars"]), "--parallel", "1", "--chains", "1",
             "--iterations", str(settings["iterations"]), f"/inputs/{output.name}/sensitivity.ssm",
             f"/inputs/{output.name}/sensitivity.params.json", "/out/clustered.params.json"],
            {**settings, "preprocessing_mode": mode, "input_sha256": c.sha256(output / "data.tsv")},
            seed["clustervars"], panel, **({"wrapper_root": wrapper_root} if wrapper_root is not None else {}))
        result = json.loads((native / "clustered.params.json").read_text())
        if result.get("garbage"):
            raise PreprocessingError("sensitivity clustering marked garbage; exclusion accounting required")
        rows = [{"mutation_id": mapping[m], "cluster_id": str(i)}
                for i, cluster in enumerate(result["clusters"]) for m in cluster]
    else:
        raise PreprocessingError("unknown preprocessing mode")
    assignments = cluster_assignments(rows, mutations, samples)
    chrom = {r["mutation_id"]: r["chrom"] for r in observations if r["mutation_id"] in mutations}
    fields = ["mutation_id", "cluster_id"]
    if prevalence:
        fields += ["sample_id", "cellular_prevalence", "chrom"]
    clusters = [{field: chrom[row["mutation_id"]] if field == "chrom" else row[field] for field in fields}
                for row in sorted(rows, key=lambda r: (r["mutation_id"], r.get("sample_id", "")))]
    write_table(output / "clusters.tsv", fields, clusters)
    artifact = {"case_id": metadata["case_id"], "preprocessing_mode": mode, "seed_bundle": bundle,
        "selected_samples": samples, "universe_mutations": len(metadata["universe"]["mutations"]),
        "exported_mutations": len(mutations), "excluded_mutations": len(dropped), "clusters": len(set(assignments.values())),
        "canonical_hashes": {name: c.sha256(Path(case_dir) / name) for name in ("metadata.json", "observations.jsonl")},
        "settings": settings, "execution_record": execution, "cellular_prevalence_source": prevalence,
        "outlier_configuration": "assign-loss-prob" if prevalence else "global-outlier-prob-0.001",
        "observation_allowlist": list(c.INPUT_FIELDS),
        "files": {p.name: {"sha256": c.sha256(p), "preprocessing_mode": mode} for p in sorted(output.iterdir()) if p.is_file()}}
    artifact.update(c.policy_fields(input_policy))
    if reused:
        artifact["reused_partition_sha256"] = c.sha256(old_partition / "artifact.json")
    if full_data:
        artifact.update(full_data_partition_sha256=full_data, uses_nonretained_biopsy_information=True)
    (output / "artifact.json").write_text(json.dumps(artifact, indent=2) + "\n")
    return output


def crosscheck(case_dir, entry, *, root=ROOT):
    metadata, observations = c.read_case(case_dir)
    exported = list(csv.DictReader(c.input_bytes(metadata, observations).decode().splitlines(), delimiter="\t"))
    archived = next(f for f in entry["source_files"] if f["method"] == "phyclone_outliers"
                    and Path(f["relative_path"]).name == "data.tsv")
    source = root / "data/extracted" / entry["collection"] / archived["relative_path"]
    dropped = c.exclusions(observations)
    samples = set(metadata["universe"]["samples"])
    expected = {(r["mutation_id"], r["sample_id"]): r for r in table(source)
                if r["sample_id"] in samples and r["mutation_id"] not in dropped}
    differences = {}
    for row in exported:
        key = row["mutation_id"], row["sample_id"]
        reference = expected.pop(key, None)
        if reference is None:
            differences["missing_archive_key"] = differences.get("missing_archive_key", 0) + 1
            continue
        for field in c.INPUT_FIELDS:
            same = row[field] == reference[field] if field in ("mutation_id", "sample_id", "chrom") else math.isclose(float(row[field]), float(reference[field]), rel_tol=1e-12, abs_tol=1e-12)
            if not same:
                differences[field] = differences.get(field, 0) + 1
    if expected:
        differences["unexported_archive_keys"] = len(expected)
    return {"case_id": metadata["case_id"], "rows_checked": len(exported), "differences": differences,
            "exclusions": {reason: sum(reason in d["reasons"] for d in dropped.values())
                           for reason in sorted({r for d in dropped.values() for r in d["reasons"]})},
            "cluster_difference": "fresh estimated / labelled oracle or study partition; archive cluster not primary input"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    parser.add_argument("--mode", required=True, choices=c.MODES)
    parser.add_argument("--bundle", type=int, default=1, choices=range(1, 6))
    parser.add_argument("--input-policy", choices=c.INPUT_POLICIES, default="v1")
    args = parser.parse_args(argv)
    panel = json.loads((ROOT / "manifests/phyclone_panel.json").read_text())
    try:
        if args.input_policy == "v2":
            import input_policy_panel
            if args.bundle != 1:
                parser.error("the v2 panel declares bundle-1 input partitions")
            panel = input_policy_panel.load_effective("phyclone", ROOT)
            output = input_policy_panel.verify_inputs(panel, "phyclone", args.case, args.mode, ROOT)
        else:
            output = prepare(ROOT / c.policy_root("canonical", "v1") / args.case, args.mode, panel,
                             bundle=args.bundle)
    except (ValueError, OSError, KeyError) as exc:
        print(f"preprocessing failed: {type(exc).__name__}; inspect local artifacts", file=sys.stderr)
        return 1
    print(f"prepared {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
