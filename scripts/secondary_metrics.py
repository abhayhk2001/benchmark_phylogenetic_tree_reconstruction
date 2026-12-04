"""Common fit, truth-based diagnostics and original-input seed stability."""
from __future__ import annotations

from collections import Counter, defaultdict
import json
import math
from pathlib import Path

import canonical as c
import consensus
import derived_inputs
import reference_pairs


def rate(numerator, denominator):
    return numerator / denominator if denominator else None


def read_count_fit(representatives, observations, *, input_policy):
    """Refit every method using identical eligible observations on their shared mutations."""
    if not representatives or any(tree is None for tree in representatives.values()):
        raise ValueError("common fit requires a representative from every selected method")
    entries = [{"tree": tree} for tree in representatives.values()]
    common = consensus.common_mutations(entries)
    _, omega = derived_inputs.estimators(input_policy)
    eligible = [row for row in observations if row["status"] == "measured" and row["depth"] and omega(row)["omega"]]
    records = [row for row in eligible if row["mutation_id"] in common]
    result = {"common_records": len(records), "common_mutations": len({row["mutation_id"] for row in records}),
              "methods": {}}
    for method, tree in representatives.items():
        retained = {mutation for mutation, node in tree["assignments"].items() if node != "-1"}
        fits = {}
        for label, rows, mutations in (("common", records, common), ("all_retained", eligible, retained)):
            fit = consensus.fit_tree(tree, rows, mutations, input_policy=input_policy)
            used = len({row["mutation_id"] for row in rows if row["mutation_id"] in mutations})
            fits[label] = {"observations": fit["observations"], "mutations": used,
                           "loglik_per_mutation": rate(fit["loglik"], used)}
        result["methods"][method] = fits
    return result


def ccf_mae(prediction, truth):
    """Per-mutation/sample CCF errors on the truth-defined intersection."""
    if prediction is None:
        return {"status": "not_applicable"}
    common = prediction.keys() & truth.keys()
    differences = [abs(prediction[key] - truth[key]) for key in sorted(common)]
    if any(not math.isfinite(value) for value in differences):
        raise ValueError("nonfinite cellular prevalence")
    return {"mae": rate(math.fsum(differences), len(common)), "compared": len(common), "truth": len(truth),
            "coverage": rate(len(common), len(truth))}


def v_measure(prediction, reference):
    """V-measure on shared, non-outlier mutation assignments."""
    if prediction is None:
        return {"status": "not_applicable"}
    keep = {m for m, node in reference.items() if node != "-1"}
    overlap = keep & {m for m, node in prediction.items() if node != "-1"}
    n = len(overlap)
    summary = {"compared": n, "reference": len(keep), "coverage": rate(n, len(keep))}
    if not overlap:
        return {**summary, "homogeneity": None, "completeness": None, "v_measure": None}
    cells = Counter((reference[m], prediction[m]) for m in overlap)
    truth = Counter(reference[m] for m in overlap)
    predicted = Counter(prediction[m] for m in overlap)

    def entropy(marginal):
        return -math.fsum(count / n * math.log(count / n) for count in marginal.values())

    def conditional(marginal, index):
        return -math.fsum(count / n * math.log(count / marginal[key[index]]) for key, count in cells.items())

    h_truth, h_predicted = entropy(truth), entropy(predicted)
    h = max(0, 1 - conditional(predicted, 1) / h_truth) if h_truth else 1.0
    k = max(0, 1 - conditional(truth, 0) / h_predicted) if h_predicted else 1.0
    return {**summary, "homogeneity": h, "completeness": k, "v_measure": rate(2 * h * k, h + k) or 0.0}


def outlier_precision_recall(case_dir, tree, excluded, *, root):
    """Read the declared evaluation-only noise or loss labels and score one case."""
    case_dir = Path(case_dir)
    evaluation = json.loads((case_dir / "evaluation/evaluation.json").read_text())
    context = reference_pairs.reference_context(case_dir, evaluation)
    if context["dataset"] != "D1" or context["unit"] not in ("CONIPHER_Noise", "FS-CRP_Loss"):
        return {"status": "not_applicable"}
    assignments, ancestors = reference_pairs.reference_tree(evaluation["truth_tree"])
    if context["unit"] == "FS-CRP_Loss":
        path = reference_pairs.ground_truth_file(evaluation, "D1", "loss_dict.json", Path(root))
        truth = set(reference_pairs.fs_crp_losses(json.loads(path.read_text()), assignments, ancestors))
    else:
        truth = {m for m, node in assignments.items() if node == "-1"}
    universe = set(context["mutation_ids"])
    predicted = (set(excluded) | {m for m, node in tree["assignments"].items() if node == "-1"}) & universe
    truth &= universe
    tp = len(predicted & truth)
    return {"true_positive": tp, "predicted": len(predicted), "truth": len(truth),
            "precision": rate(tp, len(predicted)), "recall": rate(tp, len(truth)), "universe": len(universe)}


def frequency_compatibility(tree, frequencies):
    """Sum positive parent/child prevalence excesses for comparable samples."""
    c.validate_tree(tree)
    groups = defaultdict(list)
    for (mutation, sample), frequency in frequencies.items():
        node = tree["assignments"].get(mutation)
        if node not in (None, "-1") and frequency is not None:
            if not math.isfinite(frequency) or not 0 <= frequency <= 1:
                raise ValueError("input frequency must be in [0, 1]")
            groups[sample, node].append(frequency)
    means = {key: math.fsum(values) / len(values) for key, values in groups.items()}
    children = defaultdict(list)
    for node, parent in tree["parents"].items():
        children[parent].append(node)
    excesses = []
    for sample in sorted({sample for sample, _ in groups}):
        for parent, nodes in children.items():
            capacity = 1.0 if parent == tree["root"] else means.get((sample, parent))
            measured = [means.get((sample, node)) for node in nodes]
            if capacity is not None and all(value is not None for value in measured):
                excesses.append(max(0.0, math.fsum(measured) - capacity))
    return {"identity": "compatibility_diagnostic", "comparisons": len(excesses),
            "violation_mass": math.fsum(excesses), "source": "input frequencies"}


def seed_stability(universe, representatives, *, deterministic, clusters, excluded, run_id, mode):
    if deterministic:
        return {"status": "not_applicable"}
    trees = [tree for tree in representatives if tree is not None]
    distinct = len({consensus.signature(tree) for tree in trees})
    supports = consensus.support_rows(universe, representatives, clusters=clusters, excluded=excluded,
                                     run_id=run_id, mode=mode)
    rows = ({**row, "identity": "original_input_seed_stability", "normalization": "equal_seed_bundle_frequency",
             "winner_agreement": max(row[state] for state in c.STATES)} for row in supports)
    return {"status": "applicable", "bundles": len(representatives), "validated": len(trees),
            "distinct_representative_topologies": distinct, "rows": rows}
