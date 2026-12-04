#!/usr/bin/env python3
"""Generate evaluation-only pair references for canonical D1 or D2 cases."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
import fcntl
import gzip
import hashlib
import io
from itertools import combinations, zip_longest
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical

ROOT = Path(__file__).resolve().parent.parent
FIELDS = ("mutation_a", "mutation_b", "state", "undefined_reason", "evidence")


def reference_tree(tree, *, artificial_root=None):
    """Normalize archive node-link JSON to the canonical ancestry contract."""
    nodes = {str(node["id"]): node.get("snvs", []) for node in tree["nodes"]}
    parents = {str(edge["child"]): str(edge["parent"]) for edge in tree["edges"]}
    if len(nodes) != len(tree["nodes"]) or len(parents) != len(tree["edges"]):
        raise ValueError("duplicate node or multiple parents in reference tree")
    if (set(parents) | set(parents.values())) - (nodes.keys() - {"-1"}):
        raise ValueError("reference edge involves an absent node or noise node -1")
    if artificial_root is not None:
        if nodes.get(artificial_root) != [] or artificial_root in parents:
            raise ValueError("artificial root must be present, empty and parentless")
        root = artificial_root
    else:
        # Archive forests and trees with a biological root need an empty artificial root.
        root = None
        for node in nodes.keys() - parents.keys() - {"-1"}:
            parents[node] = root
    assignments = {}
    for node, mutations in nodes.items():
        for mutation in mutations:
            if mutation in assignments:
                raise ValueError(f"duplicate reference assignment: {mutation}")
            assignments[mutation] = node
    ancestors = canonical.validate_tree({"root": root, "parents": parents, "assignments": assignments})
    return assignments, ancestors


def record_loss(losses, ancestors, mutation, origin, lost_at):
    if origin is None or lost_at not in ancestors or origin not in ancestors[lost_at]:
        raise ValueError(f"loss of {mutation} must be at a descendant of its origin")
    losses[mutation].add(lost_at)


def fs_crp_losses(records, assignments, ancestors):
    """Recover historical origins for archive outliers with explicit loss records."""
    losses = defaultdict(set)
    for node, entry in records.items():
        origin, lost_at = str(node), str(entry["lost_at"])
        for mutation in entry["snvs"]:
            if assignments.get(mutation) not in (origin, "-1"):
                raise ValueError(f"loss record conflicts with archived assignment: {mutation}")
            record_loss(losses, ancestors, mutation, origin, lost_at)
            assignments[mutation] = origin
    return losses


def hgsoc_losses(tree, assignments, ancestors):
    losses = defaultdict(set)
    for node in tree["nodes"]:
        for mutation in node.get("lost_snvs", []):
            record_loss(losses, ancestors, mutation, assignments.get(mutation), str(node["id"]))
    return losses


def pair_rows(mutations, assignments, ancestors, *, losses=None, kind="truth"):
    """Yield every fixed-universe pair in canonical lexicographic key order."""
    reasons = {"truth": "truth_noise", "study_reference": "not_in_reference",
               "restricted_reference": "not_in_reference", "reference_hypothesis": "not_in_published_tree"}
    if kind not in reasons:
        raise ValueError(f"unknown reference kind: {kind}")
    universe = sorted(mutations)
    if len(universe) != len(set(universe)):
        raise ValueError("duplicate mutation in reference universe")
    missing_reason = reasons[kind]
    restricted = kind == "restricted_reference"
    clone_ids = {m: assignments.get(m, "-1") for m in universe}
    losses = losses or {}
    for a, b in combinations(universe, 2):
        x, y = clone_ids[a], clone_ids[b]
        if "-1" in (x, y):
            yield a, b, "undefined", missing_reason, ""
            continue
        if x == y:
            state = "same_clone"
        elif x in ancestors[y]:
            lost = losses.get(a)
            if lost and (y in lost or not ancestors[y].isdisjoint(lost)):
                yield a, b, "undefined", "mutation_loss", ""
                continue
            state = "a_ancestor_b"
        elif y in ancestors[x]:
            lost = losses.get(b)
            if lost and (x in lost or not ancestors[x].isdisjoint(lost)):
                yield a, b, "undefined", "mutation_loss", ""
                continue
            state = "b_ancestor_a"
        else:
            state = "separate_branches"
        evidence = ("co_occurrence_only" if state == "same_clone" else "directed") if restricted else ""
        yield a, b, state, "", evidence


def ground_truth_file(evaluation, dataset, filename, root):
    role = "simulated_truth" if dataset == "D1" else "real_reference"
    records = [record for record in evaluation["source_files"]
               if Path(record["relative_path"]).name == filename and record["role"] == role]
    record = canonical.unique_join(records, context=f"{dataset}/{filename} evaluation source")
    base = (root / "data/extracted" / dataset).resolve()
    path = (base / record["relative_path"]).resolve()
    if not path.is_relative_to(base) or path.parent.name != "ground_truth":
        raise ValueError(f"invalid archive reference path: {record['relative_path']}")
    if canonical.sha256(path) != record["sha256"]:
        raise ValueError(f"reference source hash mismatch: {record['relative_path']}")
    return path


def case_context(metadata):
    """Project only the immutable pair keys and case identity into evaluation records."""
    return {"case_id": metadata["case_id"], "dataset": metadata["dataset"], "unit": metadata["unit"],
            "patient_id": str(metadata.get("patient", metadata["case"])), "tumour_id": metadata["case"],
            "configuration": metadata.get("configuration"), "mutation_ids": metadata["universe"]["mutations"],
            "input_policy": canonical.input_policy(metadata)}


def reference_context(case_dir, evaluation):
    if "reference_context" in evaluation:
        return evaluation["reference_context"]
    # Frozen v1 records kept the universe and case labels in canonical metadata.
    context = case_context(json.loads((case_dir / "metadata.json").read_text()))
    if context["input_policy"] != "v1":
        raise ValueError("v2 reference context must be stored with the evaluation record")
    return context


def build(case_dir, output_root=None, *, root=ROOT):
    """Write deterministic pair rows plus policy, counts and source provenance."""
    root, case_dir = Path(root), Path(case_dir)
    evaluation_bytes = (case_dir / "evaluation/evaluation.json").read_bytes()
    evaluation = json.loads(evaluation_bytes)
    context = reference_context(case_dir, evaluation)
    case_id, dataset = context["case_id"], context["dataset"]
    if dataset not in ("D1", "D2") or not case_id.startswith(dataset + "-") or Path(case_id).name != case_id:
        raise ValueError("reference construction requires a D1 or D2 canonical case")
    if context["input_policy"] not in ("v1", "v2"):
        raise ValueError("unknown reference input policy")
    mutations = context["mutation_ids"]
    kind = "study_reference" if dataset == "D2" else "truth"
    if dataset == "D2":
        tree = json.loads(ground_truth_file(evaluation, dataset, "tree.json", root).read_text())
    else:
        tree = evaluation["truth_tree"]
    assignments, ancestors = reference_tree(tree, artificial_root="0" if context["unit"] in ("Pairtree", "d1-grid-pearsim") else None)
    losses = {}
    if dataset == "D2":
        with ground_truth_file(evaluation, dataset, "results.tsv", root).open(newline="") as file:
            study_mutations = {row["mutation_id"] for row in csv.DictReader(file, delimiter="\t")}
        if set(assignments) - study_mutations:
            raise ValueError("HGSOC reference tree markers absent from archived results")
        losses = hgsoc_losses(tree, assignments, ancestors)
    elif context["unit"] == "FS-CRP_Loss":
        records = json.loads(ground_truth_file(evaluation, dataset, "loss_dict.json", root).read_text())
        losses = fs_crp_losses(records, assignments, ancestors)
    directory = (Path(output_root) if output_root is not None else root / "data/reference") / case_id / kind
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as stage:
        staging = Path(stage)
        pairs = staging / "pairs.tsv.gz"
        undefined, evidence_types = Counter(), Counter()
        with (pairs.open("wb") as raw,
              gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=1) as compressed,
              io.TextIOWrapper(compressed, newline="") as file):
            writer = csv.writer(file, delimiter="\t", lineterminator="\n")
            writer.writerow(FIELDS)
            for row in pair_rows(mutations, assignments, ancestors, losses=losses, kind=kind):
                writer.writerow(row)
                reason, evidence = row[3:]
                if reason:
                    undefined[reason] += 1
                elif evidence:
                    evidence_types[evidence] += 1
        pair_count = len(mutations) * (len(mutations) - 1) // 2
        result = {key: value for key, value in context.items() if key != "mutation_ids"}
        result.update(reference_kind=kind, mutation_count=len(mutations), pair_count=pair_count,
                      reference_mutation_count=sum(assignments.get(m, "-1") != "-1" for m in mutations),
                      defined_count=pair_count - undefined.total(), undefined_counts=dict(sorted(undefined.items())),
                      directed_count=evidence_types["directed"], co_occurrence_only_count=evidence_types["co_occurrence_only"],
                      source_files=evaluation["source_files"], pairs_sha256=canonical.sha256(pairs),
                      evaluation_sha256=hashlib.sha256(evaluation_bytes).hexdigest())
        result_path = staging / "metadata.json"
        result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        pairs.replace(directory / pairs.name)
        result_path.replace(directory / result_path.name)
    return result


def build_full_data(case_dir, method, table, *, root=ROOT):
    """Use a validated D3 full-data representative as a method-dependent reference."""
    import evaluate
    import input_policy_panel
    from run_in_env import require_local_inputs

    root, case_dir, table = Path(root).resolve(), Path(case_dir).resolve(), Path(table).resolve()
    require_local_inputs(root / "data", [case_dir])
    require_local_inputs(root / "runs", [table])
    metadata, _ = canonical.read_case(case_dir)
    case_id = metadata["case_id"]
    if (method not in input_policy_panel.TOOLS or metadata["dataset"] != "D3" or Path(case_id).name != case_id
            or not case_id.startswith("D3-") or metadata.get("biopsy_subset")):
        raise ValueError("a D3 full-data case and a known method are required")
    case_policy = canonical.input_policy(metadata)
    outcome = json.loads((table.parent.parent / "result.json").read_text())
    if (outcome["case_id"] != case_id or outcome["failure_class"] is not None
            or outcome["input_policy"] != case_policy or not outcome["run_id"].startswith(method + "-")):
        raise ValueError("full-data reference requires a validated representative for the requested method and case")
    universe = sorted(metadata["universe"]["mutations"])

    def states():
        with ExitStack() as stack:
            rows = evaluate._tsv_rows(stack, table, evaluate.METHOD_FIELDS, defaults={"input_policy": "v1"})
            for keys, row in zip_longest(combinations(universe, 2), rows):
                if row is None or keys != row[:2]:
                    raise ValueError("full-data representative pair keys differ from the fixed universe")
                if (row[-5] != outcome["run_id"] or row[-4] != outcome["preprocessing_mode"] or row[-1] != case_policy
                        or row[-3] not in ("representative", "map", "native_default_tree")):
                    raise ValueError("full-data reference requires the original representative pair table")
                mass, unresolved, _, _ = evaluate._prediction(row[2:9])
                _, state = evaluate._decision(mass, False)
                if unresolved >= 0.5 or state == "unresolved":
                    yield *keys, "undefined", "unresolved_full_data", ""
                else:
                    yield *keys, state, "", ""

    return write_hypothesis(root, metadata, f"full_data_{method}", method, states(),
                            {"full_data_run_id": outcome["run_id"], "full_data_pairs_sha256": canonical.sha256(table)})


def write_hypothesis(root, metadata, name, source, rows, provenance):
    from run_in_env import require_local_inputs

    case_id = metadata["case_id"]
    directory = root / "data/reference" / case_id / name
    require_local_inputs(root / "data", [directory])
    directory.mkdir(parents=True, exist_ok=True)
    mutations = len(metadata["universe"]["mutations"])
    count = mutations * (mutations - 1) // 2
    undefined = Counter()
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        target = Path(staging) / "pairs.tsv.gz"
        with (target.open("wb") as raw,
              gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=1) as archive,
              io.TextIOWrapper(archive, newline="") as stream):
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(FIELDS)
            for row in rows:
                writer.writerow(row)
                if row[2] == "undefined":
                    undefined[row[3]] += 1
        result = {"dataset": "D3", "case_id": case_id, "patient_id": metadata["patient_id"],
                  "tumour_id": metadata["tumour_id"], "input_policy": canonical.input_policy(metadata),
                  "kind": "reference_hypothesis", "reference_kind": "reference_hypothesis",
                  "reference_name": name, "depends_on": source, "mutation_count": mutations,
                  "defined_count": count - undefined.total(), "pair_count": count,
                  "undefined_counts": dict(undefined), "pairs_sha256": canonical.sha256(target), **provenance}
        receipt = Path(staging) / "metadata.json"
        receipt.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        target.replace(directory / target.name)
        receipt.replace(directory / receipt.name)
    return result


def build_published(case_dir, *, root=ROOT):
    from run_in_env import checksum_tree, require_local_inputs

    root, case_dir = Path(root).resolve(), Path(case_dir).resolve()
    require_local_inputs(root / "data", [case_dir])
    metadata_path = case_dir / "metadata.json"
    metadata = json.loads(metadata_path.read_text())
    if metadata["dataset"] != "D3" or metadata["case_id"] != case_dir.name or not case_dir.name.startswith("D3-"):
        raise ValueError("published tree requires a canonical D3 case")
    filenames = ("20221109_TRACERx421_phylogenetic_trees.rds", "20221109_TRACERx421_mutation_table.fst")
    inputs = [root / "data/raw/D3" / name for name in filenames]
    with (root / "reports/acquisition_inventory.tsv").open(newline="") as stream:
        inventory = {row["local_path"]: row for row in csv.DictReader(stream, delimiter="\t") if row["collection"] == "D3"}
    sources = {}
    for path in inputs:
        row = inventory[str(path.relative_to(root))]
        sources[path.name] = canonical.sha256(path)
        if int(row["size"]) != path.stat().st_size or row["sha256"] != sources[path.name]:
            raise ValueError("published reference source differs from its verified acquisition")
    inputs += [metadata_path, root / "scripts/d3_published_reference.R"]
    hashes = checksum_tree(inputs)
    identity = hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    run_id = f"d3-published-reference-{identity[:20]}"
    run = root / "runs" / run_id
    execution = run / "execution.json"
    run.parent.mkdir(parents=True, exist_ok=True)
    lock_path = run.with_name(f".{run_id}.lock")
    require_local_inputs(run.parent, [run, lock_path])
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not execution.is_file():
            if run.exists():
                run.rename(run.with_name(f"{run_id}-incomplete-{uuid4().hex}"))
            command = [sys.executable, "-I", str(root / "scripts/run_in_env.py"), "--image", "inspect",
                       "--run-id", run_id, "--timeout", "300"]
            for path in inputs:
                command.extend(("--input", str(path)))
            subprocess.run([*command, "--", "Rscript", "/inputs/d3_published_reference.R"], check=True)
    record = json.loads(execution.read_text())
    if record["exit_status"] or record["inputs"]["checksums_before"] != hashes or not record["inputs"]["unchanged"]:
        raise ValueError("published reference extraction is missing or failed verification")
    tree = json.loads((run / "out/tree.json").read_text())
    if tree["assignments"] == []:
        tree["assignments"] = {}
    universe = metadata["universe"]["mutations"]
    if set(tree["assignments"]) - set(universe):
        raise ValueError("published tree maps mutations outside the canonical universe")
    ancestors = canonical.validate_tree(tree)
    rows = pair_rows(universe, tree["assignments"], ancestors, kind="reference_hypothesis")
    return write_hypothesis(root, metadata, "published_reference", "conipher", rows,
                            {"source_hashes": sources, "extraction_inputs_sha256": hashes})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--canonical-root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--case", action="append", required=True)
    d3 = parser.add_mutually_exclusive_group()
    d3.add_argument("--published", action="store_true", help="build the selected D3 published reference")
    d3.add_argument("--full-data", metavar="METHOD", help="build a D3 reference from an original representative")
    parser.add_argument("--representative", type=Path)
    args = parser.parse_args(argv)
    if bool(args.full_data) != bool(args.representative) or (args.full_data and len(args.case) != 1):
        parser.error("--full-data requires --representative and exactly one D3 case")
    source = args.canonical_root or args.root / "data/canonical-v2"
    for case_id in args.case:
        if args.published or args.full_data:
            if args.output or Path(case_id).name != case_id or not case_id.startswith("D3-"):
                parser.error("D3 references require a D3 case and the default ignored output")
            try:
                result = (build_published(source / case_id, root=args.root) if args.published else
                          build_full_data(source / case_id, args.full_data, args.representative, root=args.root))
            except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
                parser.error(f"D3 reference generation failed ({type(exc).__name__}). See the local execution record.")
            print(f"{result['reference_name']}: {result['defined_count']} defined of {result['pair_count']} D3 pairs")
            continue
        if Path(case_id).name != case_id or not case_id.startswith(("D1-", "D2-")):
            parser.error("--case must be a D1 or D2 panel identifier")
        result = build(source / case_id, args.output, root=args.root)
        print(f"{case_id}: {result['reference_kind']}, {result['defined_count']} defined of {result['pair_count']} pairs, "
              f"undefined={result['undefined_counts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
