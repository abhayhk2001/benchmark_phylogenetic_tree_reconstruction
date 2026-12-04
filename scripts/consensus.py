#!/usr/bin/env python3
"""Resampling support and prespecified consensus selection per method (protocol §12.3).

Decisions and reasons: docs/consensus_selection.md.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import statistics
import sys

import numpy as np
from scipy import optimize, special

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import derived_inputs

ROOT = Path(__file__).resolve().parent.parent
METHODS = ("pairtree", "orchard", "conipher", "phyclone", "fastbe")
SUPPORT_IDENTITY = "resampling_support"
SUPPORT_NORMALIZATION = "count_bootstrap_replicates"
UNRESOLVED_RULE = "conditional_resolved"
DEFERRED_RULES = ("unconditional", "drop_above_0.5", "weight_resolved")
TIE_TOLERANCE = 1e-9
CONSENSUS_IDENTITY = "consensus_selected"
CONSENSUS_NORMALIZATION = "consensus_selected_tree"
P_CLIP = 1e-6


# Resampling support (design D1).

def support_rows(universe, replicates, *, clusters, excluded, run_id, mode):
    """Four-state pair rows over B replicate representatives; `None` marks a failed replicate.

    Each completed replicate enters `pair_rows` with count 1 and the denominator is B, so a
    failed replicate stays as `run_failed` mass.
    """
    if not replicates:
        raise ValueError("resampling support needs at least one planned replicate")
    trees = [{**tree, "count": 1} for tree in replicates if tree is not None]
    return c.pair_rows(universe, trees, clusters=clusters, excluded=excluded, run_id=run_id, mode=mode,
                       identity=SUPPORT_IDENTITY, denominator=len(replicates),
                       normalization=SUPPORT_NORMALIZATION)


# Candidate pool (design D2).

def _strip(tree):
    """Topology and assignments only; counts and weights belong to the source ensemble."""
    return {"root": tree["root"], "parents": dict(tree["parents"]), "assignments": dict(tree["assignments"])}


def signature(tree):
    """(own, clade) mutation sets per non-empty node plus clone −1: equal signatures give equal pair relations."""
    ancestors = c.validate_tree(tree)
    own, outliers = {}, []
    for mutation, node in tree["assignments"].items():
        if node == "-1":
            outliers.append(mutation)
        else:
            own.setdefault(node, []).append(mutation)
    clades = {node: list(members) for node, members in own.items()}
    for node, members in own.items():
        for ancestor in ancestors[node]:
            if ancestor in clades:
                clades[ancestor].extend(members)
    nodes = sorted((tuple(sorted(own[node])), tuple(sorted(clades[node]))) for node in own)
    return tuple(nodes), tuple(sorted(outliers))


def native_outputs(method, payload):
    """(original representative, native candidates in native order) from an adapter's mapped output.

    - pairtree/orchard: `morris_adapter.map_native` result (or its `canonical_trees.json`);
    - conipher: the `conipher_adapter.map_native` tuple (representative, alternatives, excluded, errors);
    - phyclone: the validated trace (`trace_validation.json`): trees in tree-index order and the MAP index;
    - fastbe: the single best-fit tree; fastBE has no native alternatives.
    """
    if method in ("pairtree", "orchard"):
        return payload["representative"], list(payload["trees"])
    if method == "conipher":
        representative, alternatives, _excluded, _errors = payload
        return representative, list(alternatives)
    if method == "phyclone":
        trees = payload["trees"]
        return trees[payload["map_tree_index"]], list(trees)
    if method == "fastbe":
        return payload, []
    raise ValueError(f"unknown method: {method}")


def pool(method, representative, native, replicates):
    """Ordered, deduplicated pool: original representative, native order, replicate index.

    Only this method's own reconstructed trees enter; no tree is assembled from parts of others.
    A duplicate keeps the first (tie-break) position and is recorded under `duplicates`.
    """
    if method not in METHODS:
        raise ValueError(f"unknown method: {method}")
    if method == "fastbe" and native:
        raise ValueError("fastBE has no native alternatives; its pool is the best-fit tree plus replicates")
    if representative is None:
        raise ValueError("the original-input representative is required")
    sources = [("original_representative", None, representative)]
    sources += [("native", i, tree) for i, tree in enumerate(native)]
    sources += [("replicate", b, tree) for b, tree in enumerate(replicates) if tree is not None]
    entries, seen = [], {}
    for source, index, tree in sources:
        label = source if index is None else f"{source}:{index}"
        key = signature(tree)
        if key in seen:
            entries[seen[key]]["duplicates"].append(label)
            continue
        seen[key] = len(entries)
        entries.append({"label": label, "source": source, "index": index, "tree": _strip(tree), "duplicates": []})
    return entries


# Conditional score and tie-break (design D2).

class Support:
    """Index of the D1 pair rows by mutation signature, filled while the rows stream to disk.

    `pair_rows` gives every pair whose mutations share the same replicate assignments and exclusion
    flag the same masses, so the table is held once per template, not once per pair.
    """

    def __init__(self, universe, replicates, *, excluded):
        self.universe = sorted(universe)
        completed = [tree for tree in replicates if tree is not None]
        self.keys = {m: (m in excluded, tuple(t["assignments"].get(m) for t in completed)) for m in self.universe}
        self.templates, self.template_ids, self.masses, self.unresolved = {}, [], [], []

    def index(self, rows):
        pairs = iter(zip(*np.triu_indices(len(self.universe), 1)))
        for row in rows:
            i, j = next(pairs)
            if (row["mutation_a"], row["mutation_b"]) != (self.universe[i], self.universe[j]):
                raise ValueError("support rows are not in canonical pair order")
            key = self.keys[row["mutation_a"]], self.keys[row["mutation_b"]]
            if key not in self.templates:
                self.templates[key] = len(self.masses)
                self.masses.append([row[s] for s in c.STATES])
                self.unresolved.append(row["unresolved"])
            self.template_ids.append(self.templates[key])
            yield row
        if next(pairs, None) is not None:
            raise ValueError("support rows do not cover the universe")

    def conditional(self):
        """Per template: support for each state divided by the resolved fraction; 0 when u = 1."""
        masses, unresolved = np.array(self.masses, float).reshape(-1, len(c.STATES)), np.array(self.unresolved, float)
        resolved = 1 - unresolved
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(resolved[:, None] > 0, masses / resolved[:, None], 0.0), unresolved


def relation_codes(tree, universe):
    """State index (canonical.STATES order) of each canonical pair under `tree`; −1 where unresolved."""
    ancestors = c.validate_tree(tree)
    nodes = sorted(set(tree["parents"]))
    position = {node: k for k, node in enumerate(nodes)}
    above = np.zeros((len(nodes), len(nodes)), bool)  # above[i, j]: node i is an ancestor of node j
    for node in nodes:
        for ancestor in ancestors[node]:
            if ancestor in position:
                above[position[ancestor], position[node]] = True
    node_of = np.array([position.get(tree["assignments"].get(m), -1) for m in universe])
    ia, ib = np.triu_indices(len(universe), 1)
    x, y = node_of[ia], node_of[ib]
    codes = np.full(len(ia), c.STATES.index("separate_branches"))
    resolved = (x >= 0) & (y >= 0)
    xs, ys = np.where(resolved, x, 0), np.where(resolved, y, 0)
    codes[above[xs, ys]] = c.STATES.index("a_ancestor_b")
    codes[above[ys, xs]] = c.STATES.index("b_ancestor_a")
    codes[xs == ys] = c.STATES.index("same_clone")
    codes[~resolved] = -1
    return codes


def score_pool(support, entries):
    """S(T) = Σ over pairs T resolves of s_T(a,b) / (1 − u(a,b)); adds score, resolved_pairs, mean_unresolved."""
    conditional, unresolved = support.conditional()
    template_ids = np.array(support.template_ids, int)
    for entry in entries:
        codes = relation_codes(entry["tree"], support.universe)
        resolved = codes >= 0
        ids = template_ids[resolved]
        entry["score"] = math.fsum(conditional[ids, codes[resolved]])
        entry["resolved_pairs"] = int(resolved.sum())
        entry["mean_unresolved"] = float(unresolved[ids].mean()) if ids.size else None
    return entries


def select(entries):
    """Highest score; ties within relative 1e-9 go to the first in pool (tie-break) order."""
    best = max(entry["score"] for entry in entries)
    tied = [e["label"] for e in entries if math.isclose(e["score"], best, rel_tol=TIE_TOLERANCE, abs_tol=0)]
    return {"selected": tied[0], "tied": tied, "unresolved_rule": UNRESOLVED_RULE,
            "tie_break": "original_representative, native order, lowest replicate index"}


# Common original-evidence fitter (design D3).

def fit_tree(tree, observations, mutations, *, input_policy):
    """Maximum binomial log-likelihood of the original counts under the tree sum rule.

    Per sample: η_node ≥ 0, Σ η ≤ 1, φ_node = Σ_subtree η, and observation i has expected VAF
    ω_i · φ_node(i) with ω from the declared input policy. Only `mutations` enter; missing,
    zero-depth and ω-ineligible observations are dropped. SLSQP starts from pooled node VAFs, so
    the fit is deterministic and identical for every tree.
    """
    _, omega_of = derived_inputs.estimators(input_policy)
    ancestors = c.validate_tree(tree)
    nodes = sorted(tree["parents"])
    position = {node: k for k, node in enumerate(nodes)}
    subtree = np.eye(len(nodes))  # subtree[i, j] = 1 when node j is node i or below it
    for node in nodes:
        for ancestor in ancestors[node]:
            if ancestor in position:
                subtree[position[ancestor], position[node]] = 1
    children = {k: [position[n] for n in nodes if tree["parents"][n] == node] for k, node in enumerate(nodes)}
    by_sample = {}
    for row in sorted(observations, key=lambda r: (r["sample_id"], r["mutation_id"])):
        node = tree["assignments"].get(row["mutation_id"])
        if row["mutation_id"] not in mutations or node in (None, "-1"):
            continue
        if row["status"] != "measured" or not row["depth"]:
            continue
        omega = omega_of(row)
        if omega["reason"] is not None or not omega["omega"]:
            continue
        by_sample.setdefault(row["sample_id"], []).append(
            (row["alt_counts"], row["depth"], omega["omega"], position[node]))
    loglik, phi = 0.0, {}
    for sample, rows in by_sample.items():
        alt, depth, omega, node = (np.array(column, float) for column in zip(*rows))
        node = node.astype(int)
        result = _fit_sample(alt, depth, omega, node, subtree, children)
        constant = math.fsum(special.gammaln(depth + 1) - special.gammaln(alt + 1) - special.gammaln(depth - alt + 1))
        loglik += constant - result.fun
        phi[sample] = {n: float(v) for n, v in zip(nodes, subtree @ result.x)}
    return {"loglik": float(loglik), "phi": phi, "observations": sum(map(len, by_sample.values()))}


def _fit_sample(alt, depth, omega, node, subtree, children):
    k = subtree.shape[0]
    observed = np.zeros(k)
    for j in range(k):
        mask = node == j
        if mask.any():
            observed[j] = min(1.0, alt[mask].sum() / (depth[mask] * omega[mask]).sum())
    start = observed.copy()
    for j in sorted(range(k), key=lambda j: -subtree[:, j].sum()):  # deepest first: enforce φ ≥ Σ children
        start[j] = max(start[j], sum(start[child] for child in children[j]))
    eta = np.maximum(start - np.array([sum(start[child] for child in children[j]) for j in range(k)]), 0)
    eta = np.maximum(eta, P_CLIP)
    if eta.sum() > 1:
        eta /= eta.sum()

    def objective(eta):
        raw = omega * (subtree @ eta)[node]
        p = np.clip(raw, P_CLIP, 1 - P_CLIP)
        value = -np.sum(alt * np.log(p) + (depth - alt) * np.log1p(-p))
        slope = np.where(raw == p, omega * (alt / p - (depth - alt) / (1 - p)), 0.0)
        gradient = -subtree.T @ np.bincount(node, weights=slope, minlength=k)
        return value, gradient

    result = optimize.minimize(objective, eta, jac=True, method="SLSQP", bounds=[(0, 1)] * k,
                               constraints=[{"type": "ineq", "fun": lambda e: 1 - e.sum(),
                                             "jac": lambda e: -np.ones_like(e)}],
                               options={"maxiter": 1000, "ftol": 1e-12})
    return result


# Fit table, flag and selection record (design D3, D5).

def common_mutations(entries):
    """Mutations that every pool tree assigns to a non-lost node."""
    sets = [{m for m, node in e["tree"]["assignments"].items() if node != "-1"} for e in entries]
    return set.intersection(*sets) if sets else set()


def fit_check(entries, selected, observations, *, input_policy):
    """Refit every pool tree on the common set; flag a below-median consensus. Never changes `selected`."""
    common = common_mutations(entries)
    record = {"common_mutations": len(common), "pool_size": len(entries)}
    if not common:
        for entry in entries:
            entry["loglik"] = None
        return {**record, "consensus_loglik": None, "representative_loglik": None, "consensus_rank": None,
                "pool_median_loglik": None, "fit_flag": "not_assessable"}
    for entry in entries:
        entry["loglik"] = fit_tree(entry["tree"], observations, common, input_policy=input_policy)["loglik"]
    values = [e["loglik"] for e in entries]
    consensus = next(e["loglik"] for e in entries if e["label"] == selected)
    representative = next(e["loglik"] for e in entries if e["source"] == "original_representative")
    median = statistics.median(values)
    tolerance = TIE_TOLERANCE * max(1.0, abs(median))
    return {**record, "consensus_loglik": consensus, "representative_loglik": representative,
            "consensus_rank": 1 + sum(v > consensus + tolerance for v in values),
            "pool_median_loglik": median,
            "fit_flag": "below_pool_median" if consensus < median - tolerance else "none"}


def select_consensus(method, metadata, observations, representative, native, replicates, *, clusters, excluded,
                     run_id, mode, output_dir=None):
    """Support table, pool, score, tie-break and fit check for one method and case.

    With `output_dir`, writes resampling_support_pairs.tsv.gz, consensus_pairs.tsv.gz and selection.json.
    """
    policy = c.input_policy(metadata)
    universe = metadata["universe"]["mutations"]
    entries = pool(method, representative, native, replicates)
    support = Support(universe, replicates, excluded=excluded)
    rows = support.index(support_rows(universe, replicates, clusters=clusters, excluded=excluded,
                                      run_id=run_id, mode=mode))
    write = dict(deterministic=True, input_policy=policy, artifacts=(metadata,))
    if output_dir is None:
        for _ in rows:
            pass
        coverage = None
    else:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        coverage = {"support": c.write_pairs(output_dir / "resampling_support_pairs.tsv.gz", rows, **write)}
    score_pool(support, entries)
    selection = select(entries)
    fit = fit_check(entries, selection["selected"], observations, input_policy=policy)
    chosen = next(e for e in entries if e["label"] == selection["selected"])
    if output_dir is not None:
        coverage["consensus"] = c.write_pairs(output_dir / "consensus_pairs.tsv.gz", consensus_rows(
            universe, chosen["tree"], clusters=clusters, excluded=excluded, run_id=run_id, mode=mode), **write)
    record = {
        "method": method, "case_id": metadata["case_id"], "run_id": run_id, "preprocessing_mode": mode,
        "input_policy": policy, "replicates_planned": len(replicates),
        "replicates_failed": sum(tree is None for tree in replicates),
        "unresolved_rule": UNRESOLVED_RULE, "deferred_unresolved_rules": list(DEFERRED_RULES),
        "pool": [{key: e[key] for key in ("label", "source", "index", "duplicates", "score", "resolved_pairs",
                                          "mean_unresolved", "loglik")} for e in entries],
        "selection": selection, "selected_tree": chosen["tree"], "fit": fit, "coverage": coverage,
    }
    if output_dir is not None:
        (output_dir / "selection.json").write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")
    return record


def consensus_rows(universe, tree, *, clusters, excluded, run_id, mode):
    """The selected tree as a single-tree pair table, scored exactly like a representative table."""
    return c.pair_rows(universe, [{**tree, "count": 1}], clusters=clusters, excluded=excluded, run_id=run_id,
                       mode=mode, identity=CONSENSUS_IDENTITY, normalization=CONSENSUS_NORMALIZATION)


def select_ledger(ledger, *, root=ROOT):
    from bootstrap_execution import write_text
    from count_bootstrap import shared_clusters
    from replicate_runners import collect
    from run_in_env import require_local_inputs

    root = Path(root).resolve()
    counts = Counter()
    for group, path in collect(ledger, root=root):
        case_id, method, mode = (group[key] for key in ("case_id", "method", "mode"))
        resampler, replicates = group["resampler"], group["replicates"]
        output = path.parent / "selections" / resampler / case_id / method
        require_local_inputs(path.parent, [output])
        output.mkdir(parents=True, exist_ok=True)
        original = group["original"]
        partition = shared_clusters(case_id, mode, root=root) if original else None
        if original and partition is not None:
            run_id, representative, native = original
            clusters, excluded = partition
            metadata, observations = c.read_case(root / c.policy_root("canonical", "v2") / case_id)
            record = select_consensus(method, metadata, observations, representative, native, replicates,
                                      clusters=clusters, excluded=excluded, run_id=f"{run_id}-{resampler}",
                                      mode=mode, output_dir=output)
            record.update(status="selected", original_run_id=run_id)
        else:
            record = {"status": "not_selectable", "case_id": case_id, "method": method, "preprocessing_mode": mode,
                      "reason": "missing_validated_original_run" if original is None else "missing_original_partition",
                      "replicates_planned": len(replicates), "replicates_failed": sum(tree is None for tree in replicates)}
        record["resampler"] = resampler
        write_text(output / "selection.json", json.dumps(record, indent=2, allow_nan=False) + "\n")
        counts[record["status"]] += 1
    return dict(sorted(counts.items()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("select",))
    parser.add_argument("--ledger", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        counts = select_ledger(args.ledger, root=args.root)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"consensus selection failed: {exc}", file=sys.stderr)
        return 1
    print(f"{sum(counts.values())} consensus records: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
