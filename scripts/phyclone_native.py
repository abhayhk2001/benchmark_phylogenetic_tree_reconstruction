"""Validate native PhyClone outputs and export canonical mutation relationships."""
from __future__ import annotations

import csv
import io
import json
import math
import re
import tarfile
from pathlib import Path

from canonical import pair_rows, sha256, validate_tree, write_pairs

PINNED_COMMIT = "27383246c1aff7b1d62c02662017bd61bfdfbc33"


class NativeOutputError(ValueError):
    def __init__(self, message, failure_class="invalid_output"):
        super().__init__(message)
        self.failure_class = failure_class


def parse_newick(text):
    """Parse the labelled, branch-length-free Newick emitted by pinned PhyClone."""
    tokens = re.findall(r"[(),;]|[^(),;\s]+", text)
    index, parents, nodes = 0, {}, set()

    def parse_node():
        nonlocal index
        children = []
        if index < len(tokens) and tokens[index] == "(":
            index += 1
            children.append(parse_node())
            while index < len(tokens) and tokens[index] == ",":
                index += 1
                children.append(parse_node())
            if index >= len(tokens) or tokens[index] != ")":
                raise NativeOutputError("malformed native Newick children")
            index += 1
        if index >= len(tokens) or not re.fullmatch(r"[A-Za-z0-9_.-]+", tokens[index]):
            raise NativeOutputError("native Newick node label missing or unsupported")
        label = tokens[index]
        index += 1
        if label in nodes or label == "-1":
            raise NativeOutputError("duplicate native node or outlier node in tree")
        nodes.add(label)
        parents.update({child: label for child in children})
        return label

    root = parse_node()
    if tokens[index:] != [";"]:
        raise NativeOutputError("native Newick must contain exactly one terminated tree")
    return root, parents


def _rows(text, required, context):
    reader = csv.DictReader(io.StringIO(text), delimiter="\t")
    if not reader.fieldnames or not set(required).issubset(reader.fieldnames):
        raise NativeOutputError(f"{context}: missing required columns")
    return list(reader)


def _probability(value, context):
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise NativeOutputError(f"{context}: invalid prevalence") from exc
    if not math.isfinite(result) or not -1e-9 <= result <= 1 + 1e-9:
        raise NativeOutputError(f"{context}: prevalence outside [0,1]")
    return result


def read_native_tree(newick, table, *, mutations, samples, clusters, prevalence=None):
    root, parents = parse_newick(newick)
    if root != "root":
        raise NativeOutputError("native artificial root must be named root")
    expected = {(mutation, sample) for mutation in mutations for sample in samples}
    seen, assignments, node_prevalences = set(), {}, {}
    rows = _rows(table, ("mutation_id", "sample_id", "clone_id", "cluster_id", "ccf", "clonal_prev"), "clone table")
    for row in rows:
        mutation, sample, node = row["mutation_id"], row["sample_id"], row["clone_id"]
        key = mutation, sample
        if key not in expected or key in seen:
            raise NativeOutputError("clone table contains unknown or duplicate mutation/sample")
        seen.add(key)
        if row["cluster_id"] != str(clusters[mutation]):
            raise NativeOutputError("clone table input cluster differs")
        if mutation in assignments and assignments[mutation] != node:
            raise NativeOutputError("mutation clone differs between samples")
        assignments[mutation] = node
        values = []
        for column in ("ccf", "clonal_prev"):
            value = _probability(row[column], column)
            values.append(value)
            if node == "-1" and value != 0:
                raise NativeOutputError("outlier prevalence must be native zero placeholder")
        node_key = node, sample
        if node_key in node_prevalences and node_prevalences[node_key] != values:
            raise NativeOutputError("mutations in one clone have inconsistent prevalence")
        node_prevalences[node_key] = values
    if seen != expected:
        raise NativeOutputError("clone table has incomplete mutation/sample coverage")
    tree = {"root": root, "parents": parents, "assignments": assignments, "count": 1}
    _validate(tree, mutations, clusters)
    if prevalence is not None:
        expected_prev = {(node, sample) for node in set(parents) | {root} for sample in samples}
        seen_prev = set()
        for row in _rows(prevalence, ("clone_id", "sample_id", "ccf", "clonal_prev"), "sample prevalence table"):
            key = row["clone_id"], row["sample_id"]
            if key not in expected_prev or key in seen_prev:
                raise NativeOutputError("sample prevalence table has unknown or duplicate node/sample")
            seen_prev.add(key)
            values = [_probability(row[column], column) for column in ("ccf", "clonal_prev")]
            if key in node_prevalences and any(not math.isclose(a, b, abs_tol=1e-9) for a, b in zip(values, node_prevalences[key])):
                raise NativeOutputError("clone and sample prevalence tables disagree")
        if seen_prev != expected_prev:
            raise NativeOutputError("sample prevalence table has incomplete node/sample coverage")
    return tree


def _validate(tree, mutations, clusters):
    if not isinstance(tree, dict) or not isinstance(tree.get("parents"), dict) or not isinstance(tree.get("assignments"), dict):
        raise NativeOutputError("malformed native tree object")
    if tree.get("root") != "root" or "-1" in tree["parents"]:
        raise NativeOutputError("invalid artificial-root or outlier-node convention")
    try:
        validate_tree(tree)
    except (KeyError, TypeError, ValueError) as exc:
        raise NativeOutputError(f"invalid native tree: {exc}") from exc
    if set(tree["assignments"]) != set(mutations):
        raise NativeOutputError("tree mutation mapping differs from input")
    cluster_nodes = {}
    for mutation, node in tree["assignments"].items():
        cluster = str(clusters[mutation])
        if cluster in cluster_nodes and cluster_nodes[cluster] != node:
            raise NativeOutputError("native tree splits an input cluster")
        cluster_nodes[cluster] = node


def _signature(tree):
    ancestors = validate_tree(tree)
    clades = {node: set() for node in tree["parents"]}
    outliers = []
    for mutation, node in tree["assignments"].items():
        if node == "-1":
            outliers.append(mutation)
        else:
            clades[node].add(mutation)
            for ancestor in ancestors[node]:
                if ancestor in clades:
                    clades[ancestor].add(mutation)
    return sorted(tuple(sorted(clade)) for clade in clades.values()), sorted(outliers)


def _read(path):
    try:
        return Path(path).read_text()
    except (OSError, UnicodeError) as exc:
        raise NativeOutputError(f"missing or unreadable native artifact {Path(path).name}") from exc


def summarize(native_dir, universe, clusters, excluded, run_id, mode, output_dir, *,
              input_policy="v1", artifacts=()):
    """Return aggregate validation/coverage after writing MAP, consensus and support.

    Partial trace representations retain the full declared denominator. They are
    explicitly classified incomplete; missing mass is unresolved run_failed.
    """
    native_dir, output_dir = Path(native_dir), Path(output_dir)
    mutations = set(universe) - set(excluded)
    if set(clusters) != mutations:
        raise NativeOutputError("cluster assignments differ from usable eligibility universe")
    try:
        trace = json.loads(_read(native_dir / "trace_validation.json"))
        denominator = trace["denominator"]
        trees, samples = trace["trees"], trace["samples"]
        if trace["pinned_commit"] != PINNED_COMMIT or trace["burnin_already_excluded"] is not True or trace["log_p_is_probability"] is not False:
            raise NativeOutputError("unverified trace semantics")
        if type(denominator) is not int or denominator <= 0 or not samples or len(samples) != len(set(samples)):
            raise NativeOutputError("invalid trace denominator or sample identifiers")
        if trace["normalization"] != "unconditional_post_burnin_stored_sample_counts":
            raise NativeOutputError("undeclared trace normalization")
        if trace["map_type"] != "joint-likelihood" or trace["consensus_weight_type"] != "joint-likelihood":
            raise NativeOutputError("undeclared MAP or consensus selection semantics")
        for tree in trees:
            _validate(tree, mutations, clusters)
            if type(tree["count"]) is not int or tree["count"] <= 0:
                raise NativeOutputError("invalid topology sample count")
        represented = sum(tree["count"] for tree in trees)
        if represented > denominator:
            raise NativeOutputError("topology counts exceed trace denominator")
        topologies = trace["topologies"]
        if not topologies:
            raise NativeOutputError("no topology report representation", "incomplete_uncertainty_extraction")
        topology_counts = {index: 0 for index in range(len(trees))}
        for row in topologies:
            if (not re.fullmatch(r"t_[0-9]+", row["topology_id"])
                    or any(type(row[key]) is not int or row[key] < 0 for key in ("chain_num", "iter", "tree_index"))
                    or row["tree_index"] not in topology_counts
                    or type(row["count"]) is not int or row["count"] <= 0
                    or not math.isfinite(row["log_p"])):
                raise NativeOutputError("invalid trace topology metadata")
            topology_counts[row["tree_index"]] += row["count"]
        if sum(topology_counts.values()) != denominator or any(tree["count"] > topology_counts[index] for index, tree in enumerate(trees)):
            raise NativeOutputError("trace topology counts disagree with retained sample counts")
        if type(trace["map_tree_index"]) is not int or trace["map_tree_index"] not in topology_counts:
            raise NativeOutputError("invalid native MAP selection provenance")
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise NativeOutputError("missing or malformed trace validation", "incomplete_uncertainty_extraction") from exc
    representatives = {}
    for name in ("map", "consensus"):
        representatives[name] = read_native_tree(
            _read(native_dir / f"{name}.nwk"), _read(native_dir / f"{name}.tsv"),
            mutations=mutations, samples=samples, clusters=clusters,
            prevalence=_read(native_dir / f"{name}_sample_prevalence.tsv"))
    reported = _rows(_read(native_dir / "TOPOLOGY_TABLE.tsv"), ("topology_id", "chain_num", "iter", "count", "log_p"), "topology report")
    expected_topologies = {row["topology_id"]: row for row in trace["topologies"]}
    if len(expected_topologies) != len(trace["topologies"]) or len(reported) != len(expected_topologies):
        raise NativeOutputError("topology report coverage differs from validated trace", "incomplete_uncertainty_extraction")
    if _signature(representatives["map"]) != _signature(trees[trace["map_tree_index"]]):
        raise NativeOutputError("MAP differs from native maximum joint-likelihood tree")
    seen = set()
    try:
        for row in reported:
            expected = expected_topologies[row["topology_id"]]
            if row["topology_id"] in seen or any(int(row[key]) != expected[key] for key in ("chain_num", "iter", "count")):
                raise NativeOutputError("topology report counts or representative differs from trace")
            if not math.isclose(float(row["log_p"]), expected["log_p"], rel_tol=1e-12, abs_tol=1e-9):
                raise NativeOutputError("topology report score differs from trace")
            seen.add(row["topology_id"])
        if sum(int(row["count"]) for row in reported) != denominator:
            raise NativeOutputError("topology report denominator differs from trace")
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, NativeOutputError):
            raise
        raise NativeOutputError("malformed topology report") from exc
    archive_path = native_dir / "SAMPLED_TOPOLOGIES.tar.gz"
    try:
        with tarfile.open(archive_path, "r:gz") as archive:
            members = {member.name: member for member in archive.getmembers()}
            if len(members) != len(archive.getmembers()) or any(not member.isfile() for member in members.values()):
                raise NativeOutputError("unsafe or duplicate topology archive members")
            expected_members = {f"{key}/{key}{suffix}" for key in expected_topologies
                                for suffix in (".nwk", "_results_table.tsv", "_sample_prevs_table.tsv")}
            if set(members) != expected_members:
                raise NativeOutputError("topology archive coverage differs", "incomplete_uncertainty_extraction")
            for topology_id, expected in expected_topologies.items():
                if not re.fullmatch(r"t_[0-9]+", topology_id):
                    raise NativeOutputError("invalid topology identifier")
                def member_text(filename):
                    member = members.get(f"{topology_id}/{filename}")
                    if member is None:
                        raise NativeOutputError("topology archive incomplete", "incomplete_uncertainty_extraction")
                    return archive.extractfile(member).read().decode()
                tree = read_native_tree(member_text(f"{topology_id}.nwk"), member_text(f"{topology_id}_results_table.tsv"),
                                        mutations=mutations, samples=samples, clusters=clusters,
                                        prevalence=member_text(f"{topology_id}_sample_prevs_table.tsv"))
                index = expected["tree_index"]
                if index < len(trees) and _signature(tree) != _signature(trees[index]):
                    raise NativeOutputError("archived topology differs from trace tree")
    except (OSError, tarfile.TarError, UnicodeError) as exc:
        raise NativeOutputError("missing or malformed topology archive") from exc
    output_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for identity, ensemble in [*[(key, [tree]) for key, tree in representatives.items()], ("native_support", trees)]:
        results[identity] = write_pairs(
            output_dir / f"{identity}_pairs.tsv.gz",
            pair_rows(universe, ensemble, clusters=clusters, excluded=excluded, run_id=run_id, mode=mode,
                      identity=identity, denominator=denominator if identity == "native_support" else 1),
            input_policy=input_policy, artifacts=artifacts)
    summary = {"failure_class": "incomplete_uncertainty_extraction" if represented < denominator else None,
               "denominator": denominator, "represented_samples": represented,
               "support_semantics": trace["normalization"], "map_type": trace["map_type"],
               "consensus_weight_type": trace["consensus_weight_type"], "pairs": results,
               "native_artifact_hashes": {path.name: sha256(path) for path in sorted(native_dir.iterdir()) if path.is_file()}}
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    return summary
