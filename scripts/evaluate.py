"""Score aligned mutation-pair tables without retaining individual pairs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
from functools import lru_cache
import gzip
from itertools import zip_longest
import json
import math
from operator import itemgetter
from pathlib import Path
import random
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from canonical import STATES, sha256


ROOT = Path(__file__).resolve().parents[1]
KEYS = ("mutation_a", "mutation_b")
THRESHOLDS = (0.50, 0.70, 0.90, 0.95)
STRATA = ("all", "cluster_forced", "inferred")
MASS_FIELDS = (*STATES, "unresolved", "unresolved_excluded")
METHOD_FIELDS = (*KEYS, *MASS_FIELDS, "cluster_forced", "run_id", "preprocessing_mode",
                 "identity", "normalization", "input_policy")
REFERENCE_FIELDS = (*KEYS, "state", "undefined_reason", "evidence")
REFERENCE_KINDS = {"truth", "restricted_reference", "study_reference", "reference_hypothesis"}
UNDEFINED_REASONS = {"truth_noise", "mutation_loss", "not_in_reference", "not_in_published_tree",
                     "unresolved_full_data"}


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _read_cache(path):
    try:
        value = json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _tsv_rows(stack, path, fields, *, defaults=None):
    opener = gzip.open if path.suffix == ".gz" else open
    reader = csv.reader(stack.enter_context(opener(path, "rt", newline="")), delimiter="\t")
    header = next(reader, None)
    if header is None:
        return iter(())
    defaults = defaults or {}
    missing = set(fields).difference(header, defaults)
    if missing or len(set(header)) != len(header):
        raise ValueError(f"{path}: invalid pair-table header (missing {sorted(missing)})")
    indices = tuple(header.index(name) for name in fields if name in header)
    read_fields = itemgetter(*indices)
    trailing_defaults = tuple(defaults[name] for name in fields if name not in header)

    def rows():
        for row in reader:
            if len(row) != len(header):
                raise ValueError(f"{path}:{reader.line_num}: invalid pair-table row width")
            yield read_fields(row) + trailing_defaults

    return rows()


@lru_cache(maxsize=4096)
def _prediction(raw):
    *mass, unresolved, excluded, forced = raw
    mass = tuple(map(float, mass))
    unresolved, excluded = float(unresolved), float(excluded)
    if (not all(0 <= value <= 1 for value in (*mass, unresolved))
            or not 0 <= excluded <= unresolved
            or not math.isclose(sum(mass) + unresolved, 1, rel_tol=0, abs_tol=1e-9)):
        raise ValueError("invalid method pair mass")
    if forced not in ("True", "False"):
        raise ValueError("invalid cluster_forced value")
    return mass, unresolved, excluded, forced == "True"


@lru_cache(maxsize=4096)
def _decision(mass, co_occurrence):
    if co_occurrence:
        mass = (math.fsum(mass[:3]), mass[3])
        labels = ("same_lineage", "separate_branches")
    else:
        labels = STATES
    winner = max(range(len(mass)), key=mass.__getitem__)
    support = min(1.0, mass[winner])
    return support, labels[winner] if support else "unresolved"


class _Stratum:
    def __init__(self):
        self.profiles = Counter()
        self.mutations = set()
        self.defined_mutations = set()
        self.retained_mutations = set()
        self.mutation_support = {}

    def add(self, keys, state, reason, co_occurrence, mass, unresolved, excluded):
        self.profiles[state, reason, co_occurrence, mass, unresolved, excluded < 1] += 1
        self.mutations.update(keys)
        if state != "undefined":
            self.defined_mutations.update(keys)
            if excluded < 1:
                self.retained_mutations.update(keys)
            support, _ = _decision(mass, co_occurrence)
            if support >= THRESHOLDS[0]:
                for mutation in keys:
                    if support > self.mutation_support.get(mutation, 0):
                        self.mutation_support[mutation] = support

    def combine(self, other):
        combined = _Stratum()
        combined.profiles = self.profiles + other.profiles
        for field in ("mutations", "defined_mutations", "retained_mutations"):
            setattr(combined, field, getattr(self, field) | getattr(other, field))
        combined.mutation_support = self.mutation_support.copy()
        for mutation, support in other.mutation_support.items():
            if support > combined.mutation_support.get(mutation, 0):
                combined.mutation_support[mutation] = support
        return combined

    def summarize(self, *, support_source, real_data, d3=False):
        pairs = sum(self.profiles.values())
        resolved_mass = math.fsum(count * (1 - profile[4]) for profile, count in self.profiles.items())
        undefined = Counter()
        confusions = Counter()
        defined = retained = 0
        direction_pairs = true_positive = predicted_ancestral = true_ancestral = 0
        complete = partial = 0
        squared_errors = []
        thresholds = [[0, 0] for _ in THRESHOLDS]
        bins = [[0, 0.0, 0] for _ in range(10)]

        for (state, reason, co_occurrence, mass, unresolved, kept), count in self.profiles.items():
            if state == "undefined":
                undefined[reason] += count
                continue
            defined += count
            retained += count * kept
            if not co_occurrence:
                direction_pairs += count
                predicted_ancestral += count * (mass[0] + mass[1])
                if state in STATES[:2]:
                    true_ancestral += count
                    true_positive += count * mass[STATES.index(state)]

            if unresolved == 0:
                complete += count
                if not real_data and support_source in ("native", "resampling"):
                    squared_errors.append(count * math.fsum(
                        (p - (label == state)) ** 2 for label, p in zip(STATES, mass)))
            elif unresolved < 1:
                partial += count

            support, winner = _decision(mass, co_occurrence)
            truth = "same_lineage" if co_occurrence and state != "separate_branches" else state
            correct = winner == truth
            confusions[truth, winner] += count
            for threshold, values in zip(THRESHOLDS, thresholds):
                if support >= threshold:
                    values[0] += count
                    values[1] += count * correct
            bin_values = bins[min(int(10 * support), 9)]
            bin_values[0] += count
            bin_values[1] += count * support
            bin_values[2] += count * correct

        mutation_count = len(self.defined_mutations)
        retained_count = len(self.retained_mutations)
        score_label = "reference_concordance" if d3 else "reference_agreement" if real_data else "accuracy"
        curve = {}
        for threshold, (supported, correct) in zip(THRESHOLDS, thresholds):
            supported_mutations = sum(s >= threshold for s in self.mutation_support.values())
            curve[f"{threshold:.2f}"] = {
                "supported_pairs": supported, "coverage": _ratio(supported, defined),
                score_label: _ratio(correct, supported), "contributing_tumours": int(supported > 0),
                "supported_mutations": supported_mutations,
                "mutation_retention": _ratio(supported_mutations, mutation_count),
                "pair_retention": _ratio(supported, defined),
            }
        calibration = {f"{index / 10:.1f}-{(index + 1) / 10:.1f}": {
            "pairs": count, "mean_support": _ratio(total_support, count),
            score_label: _ratio(correct, count),
        } for index, (count, total_support, correct) in enumerate(bins)}

        return {
            "pairs": pairs, "method_resolved_coverage": _ratio(resolved_mass, pairs),
            "defined_pairs": defined, "undefined_pairs": sum(undefined.values()),
            "undefined_reasons": dict(sorted(undefined.items())),
            "mutations": len(self.mutations), "defined_mutations": mutation_count,
            "retained_pairs": retained, "pair_retention": _ratio(retained, defined),
            "retained_mutations": retained_count, "mutation_retention": _ratio(retained_count, mutation_count),
            "ancestral": _ancestral(direction_pairs, true_positive, predicted_ancestral, true_ancestral),
            "brier": {"support_source": support_source,
                      "value": _ratio(math.fsum(squared_errors), complete) if squared_errors else None,
                      "complete_cases": complete, "complete_case_coverage": _ratio(complete, defined),
                      "partially_unresolved_pairs": partial},
            f"{score_label}_vs_coverage": curve,
            f"{score_label}_bins" if real_data else "calibration": calibration,
            "confusions": [{"reference": truth, "prediction": predicted, "pairs": count}
                           for (truth, predicted), count in sorted(confusions.items())],
        }


def _ancestral(pairs, true_positive, predicted, true):
    empty_both = not (predicted or true)
    return {"direction_scored_pairs": pairs, "true_positive_mass": true_positive,
            "expected_predicted_ancestors": predicted, "true_ancestors": true,
            "precision": _ratio(true_positive, predicted), "recall": _ratio(true_positive, true),
            "f1": 1.0 if empty_both else _ratio(2 * true_positive, predicted + true),
            "empty_both": empty_both,
            "precision_undefined": not predicted, "recall_undefined": not true}


def _support_source(identity):
    if identity == "method_agreement":
        return identity
    if identity in ("native_support", "unique_native_alternative_set"):
        return "native"
    if identity == "resampling_support":
        return "resampling"
    return "representative"


def score_pairs(method_path, reference_path, *, outcome=None):
    """Stream an exact sorted join. Archived method tables without a policy column are v1."""
    method_path, reference_path = Path(method_path), Path(reference_path)
    metadata = json.loads(reference_path.with_name("metadata.json").read_text())
    policy, kind = metadata["input_policy"], metadata["reference_kind"]
    if policy not in ("v1", "v2") or kind not in REFERENCE_KINDS:
        raise ValueError("unsupported reference policy or reference kind")
    dataset = "D1" if kind == "truth" else "D3" if kind == "reference_hypothesis" else "D2"
    if metadata["dataset"] != dataset:
        raise ValueError("reference dataset and kind differ")
    if dataset == "D3":
        name, depends_on = metadata["reference_name"], metadata["depends_on"]
        if (not depends_on or (name != f"full_data_{depends_on}" and (name, depends_on) != ("published_reference", "conipher"))):
            raise ValueError("D3 reference hypothesis needs a matching dependence")
    if outcome is not None and (outcome["case_id"] != metadata["case_id"]
                                or outcome.get("input_policy", "v1") != policy):
        raise ValueError("outcome/reference case or input policy mismatch")
    inferred, forced = _Stratum(), _Stratum()
    identity = previous = None
    pairs = 0
    with ExitStack() as stack:
        method_rows = _tsv_rows(stack, method_path, METHOD_FIELDS, defaults={"input_policy": "v1"})
        reference_rows = _tsv_rows(stack, reference_path, REFERENCE_FIELDS)
        for method, reference in zip_longest(method_rows, reference_rows):
            if method is None or reference is None or method[:2] != reference[:2]:
                raise ValueError("method/reference pair keys differ")
            keys = method[:2]
            if not keys[0] or keys[0] >= keys[1] or (previous is not None and keys <= previous):
                raise ValueError("pair keys must be unique and in canonical order")
            previous = keys
            if method[-1] != policy:
                raise ValueError(f"method/reference input policy mismatch ({method[-1]} != {policy})")
            if identity is None:
                identity = method[-5:-1]
            elif identity != method[-5:-1]:
                raise ValueError("method pair-table identity changes between rows")

            state, reason, evidence = reference[2:]
            if state == "undefined":
                if reason not in UNDEFINED_REASONS or evidence:
                    raise ValueError("invalid undefined reference pair")
            elif (state not in STATES or reason
                  or evidence not in ({"directed", "co_occurrence_only"} if kind == "restricted_reference" else {""})):
                raise ValueError("invalid defined reference pair")
            mass, unresolved, excluded, cluster_forced = _prediction(method[2:9])
            stratum = forced if cluster_forced else inferred
            stratum.add(keys, state, reason, evidence == "co_occurrence_only", mass, unresolved, excluded)
            pairs += 1

    all_pairs = forced.combine(inferred)
    mutations = metadata.get("mutation_count")
    if mutations is not None and (pairs != mutations * (mutations - 1) // 2
                                  or (mutations > 1 and len(all_pairs.mutations) != mutations)):
        raise ValueError("pair keys do not cover the fixed mutation universe")
    run_id, mode, table_identity, normalization = identity or (None, None, None, None)
    if outcome is not None and identity is not None and (
            run_id != outcome["run_id"] or mode != outcome["preprocessing_mode"]):
        raise ValueError("pair-table identity does not match outcome")
    support_source = _support_source(table_identity)
    result = {
        "dataset": metadata["dataset"], "reference_kind": kind, "input_policy": policy,
        "case_id": metadata["case_id"], "tumour_id": metadata["tumour_id"],
        "patient_id": metadata.get("patient_id"), "configuration": metadata.get("configuration"),
        "run_id": run_id, "preprocessing_mode": mode, "identity": table_identity,
        "normalization": normalization, "support_source": support_source,
        "strata": {name: stratum.summarize(support_source=support_source, real_data=kind != "truth", d3=dataset == "D3")
                   for name, stratum in zip(STRATA, (all_pairs, forced, inferred))},
    }
    if dataset == "D3":
        result.update(reference_name=metadata["reference_name"], depends_on=metadata["depends_on"],
                      evaluation_label="reference_concordance")
    return result


def _rates(case):
    """Scalar outcomes that can be averaged across independent tumours."""
    rates = {}
    for name, stratum in case["strata"].items():
        for field in ("method_resolved_coverage", "mutation_retention", "pair_retention"):
            rates[name, field] = stratum[field]
        ancestral = stratum["ancestral"]
        for field in ("precision", "recall", "f1"):
            rates[name, "ancestral", field] = ancestral[field] if ancestral["direction_scored_pairs"] else None
        for field in ("value", "complete_case_coverage"):
            rates[name, "brier", field] = stratum["brier"][field]
        for family in ("accuracy_vs_coverage", "reference_agreement_vs_coverage",
                       "calibration", "reference_agreement_bins", "reference_concordance_vs_coverage",
                       "reference_concordance_bins"):
            for level, values in stratum.get(family, {}).items():
                for field in ("coverage", "accuracy", "reference_agreement", "reference_concordance", "mutation_retention",
                              "pair_retention", "mean_support"):
                    if field in values:
                        rates[name, family, level, field] = values[field]
    return rates


def _ensure_compatible(cases):
    comparable = ("dataset", "reference_kind", "reference_name", "input_policy", "preprocessing_mode", "support_source")
    if not cases or len({tuple(case.get(field) for field in comparable) for case in cases}) != 1:
        raise ValueError("scores must share dataset, reference kind, input policy, mode, and support source")


def _index_cases(cases, *, real_data):
    indexed = {}
    for case in cases:
        key = (case["patient_id"], case["case_id"]) if real_data else case["tumour_id"]
        if key in indexed or not (case["patient_id"] if real_data else key):
            raise ValueError("missing or duplicate patient/assay configuration or independent tumour")
        indexed[key] = case
    return indexed


def _percentile(ordered, quantile):
    position = (len(ordered) - 1) * quantile
    index = int(position)
    fraction = position - index
    return ordered[index] * (1 - fraction) + ordered[math.ceil(position)] * fraction


def _average(values, draws):
    observed = [value for value in values if value is not None]
    estimate = _ratio(math.fsum(observed), len(observed))
    interval = "not_reported"
    if len(observed) >= 5:
        replicates = []
        for draw in draws:
            values_in_draw = [values[i] for i in draw if values[i] is not None]
            if values_in_draw:
                replicates.append(math.fsum(values_in_draw) / len(values_in_draw))
        replicates.sort()
        if replicates:
            interval = [_percentile(replicates, q) for q in (0.025, 0.975)]
    return {"mean": estimate, "contributing_tumours": len(observed), "interval": interval}


def _bootstrap(rows, *, seed, resamples):
    if type(seed) is not int or type(resamples) is not int or resamples <= 0:
        raise ValueError("bootstrap requires an integer seed and positive resample count")
    rng = random.Random(seed)
    n = len(rows)
    draws = [rng.choices(range(n), k=n) for _ in range(resamples)] if n >= 5 else []
    metrics = {}
    for path in rows[0]:
        level = metrics
        for field in path[:-1]:
            level = level.setdefault(field, {})
        level[path[-1]] = _average([row[path] for row in rows], draws)
    return {"tumours": n, "seed": seed, "resamples": resamples, "confidence_level": 0.95,
            "strata": metrics}


def aggregate(cases, *, seed, resamples=2000):
    """Give each independent D1 tumour equal weight. Group D2 assays by patient."""
    cases = list(cases)
    _ensure_compatible(cases)
    real_data = cases[0]["dataset"] in ("D2", "D3")
    indexed = _index_cases(cases, real_data=real_data)
    if real_data:
        patients = {}
        for patient_id, case_id in sorted(indexed):
            patients.setdefault(patient_id, {})[case_id] = indexed[patient_id, case_id]
        return {"patients": patients}
    return _bootstrap([_rates(indexed[key]) for key in sorted(indexed)], seed=seed, resamples=resamples)


def paired_differences(left, right, *, seed, resamples=2000):
    """Subtract scores within a shared case, then resample the paired tumour differences."""
    left, right = list(left), list(right)
    if not left or not right:
        raise ValueError("paired methods each require at least one case")
    _ensure_compatible(left + right)
    real_data = left[0]["dataset"] in ("D2", "D3")
    left = _index_cases(left, real_data=real_data)
    right = _index_cases(right, real_data=real_data)
    common = sorted(left.keys() & right.keys())
    if not common or any(left[key]["case_id"] != right[key]["case_id"] for key in common):
        raise ValueError("paired methods require matching cases for shared tumours")
    differences = []
    for key in common:
        x, y = _rates(left[key]), _rates(right[key])
        differences.append({path: x[path] - y[path] if x[path] is not None and y[path] is not None else None
                            for path in x})
    if real_data:
        patients = {}
        for (patient_id, case_id), rates in zip(common, differences):
            patients.setdefault(patient_id, {})[case_id] = _bootstrap([rates], seed=seed, resamples=resamples)
        return {"patients": patients}
    return _bootstrap(differences, seed=seed, resamples=resamples)


def aggregate_stratified(cases, *, family_weights, seed, resamples=2000):
    """Average primary family means and resample whole tumours within each family."""
    from d1_grid import FAMILIES

    if (family_weights != {family: 1 / len(FAMILIES) for family in FAMILIES}
            or type(seed) is not int or type(resamples) is not int or resamples < 1):
        raise ValueError("stratified bootstrap requires balanced primary family weights, integer seed and positive resamples")
    groups = defaultdict(list)
    for case in cases:
        if case["dataset"] == "D1" and case.get("family_type") == "primary-clean":
            if case.get("family") not in family_weights:
                raise ValueError("unknown primary generator family")
            groups[case["family"]].append(case)
    if groups.keys() != family_weights.keys():
        raise ValueError("both primary generator families must contribute")
    primary = [case for family in sorted(groups) for case in groups[family]]
    _ensure_compatible(primary)
    _index_cases(primary, real_data=False)
    rng = random.Random(seed)
    rates, draws = {}, {}
    for family, group in sorted(groups.items()):
        rates[family] = [_rates(case) for case in sorted(group, key=itemgetter("tumour_id"))]
        count = len(group)
        draws[family] = [rng.choices(range(count), k=count) for _ in range(resamples)] if count >= 5 else []
    metrics = {}
    for path in _rates(primary[0]):
        values = {family: [row[path] for row in family_rates] for family, family_rates in rates.items()}
        counts = {family: sum(value is not None for value in group) for family, group in values.items()}
        weights = sorted(family_weights.items())
        mean = None
        if all(counts.values()):
            mean = math.fsum(weight * math.fsum(v for v in values[family] if v is not None) / counts[family]
                             for family, weight in weights)
        interval = "not_reported"
        if min(counts.values()) >= 5:
            estimates = []
            for index in range(resamples):
                means = []
                for family, weight in weights:
                    sampled = [values[family][i] for i in draws[family][index] if values[family][i] is not None]
                    if sampled:
                        means.append(weight * math.fsum(sampled) / len(sampled))
                if len(means) == len(weights):
                    estimates.append(math.fsum(means))
            if estimates:
                estimates.sort()
                interval = [_percentile(estimates, q) for q in (0.025, 0.975)]
        level = metrics
        for key in path[:-1]:
            level = level.setdefault(key, {})
        level[path[-1]] = {"mean": mean, "contributing_tumours": sum(counts.values()),
                           "contributing_by_family": counts, "interval": interval}
    return {"family_weights": family_weights, "tumours_by_family": {family: len(group) for family, group in groups.items()},
            "seed": seed, "resamples": resamples, "confidence_level": 0.95, "strata": metrics}


def holm(p_values):
    """Holm–Bonferroni adjusted values in the original hypothesis order."""
    p_values = list(p_values)
    if any(type(value) not in (int, float) or not 0 <= value <= 1 for value in p_values):
        raise ValueError("p-values must be numbers between zero and one")
    adjusted = [0.0] * len(p_values)
    previous = 0.0
    for rank, index in enumerate(sorted(range(len(p_values)), key=p_values.__getitem__)):
        previous = max(previous, min(1.0, (len(p_values) - rank) * p_values[index]))
        adjusted[index] = previous
    return adjusted


def bootstrap_p_value(differences, *, seed, resamples=2000):
    """Two-sided paired bootstrap tail area at zero for one prespecified contrast."""
    if type(seed) is not int or type(resamples) is not int or resamples < 1:
        raise ValueError("bootstrap requires an integer seed and positive resample count")
    values = [value for value in differences if value is not None]
    if len(values) < 5:
        return None
    observed = math.fsum(values)
    if observed == 0:
        return 1.0
    rng = random.Random(seed)
    opposite = sum(math.fsum(rng.choices(values, k=len(values))) * observed <= 0 for _ in range(resamples))
    return min(1.0, 2 * opposite / resamples)


def smoke_outcome(outcome_dir, reference_path, *, root=ROOT):
    """Score one validated v2 outcome. Write one completion record in the ignored smoke root."""
    outcome_dir, reference_path = Path(outcome_dir), Path(reference_path)
    result_path = outcome_dir / "result.json"
    outcome = json.loads(result_path.read_text())
    run_id = outcome["run_id"]
    if (outcome.get("input_policy") != "v2" or outcome["failure_class"] is not None
            or not run_id or Path(run_id).name != run_id or run_id in {".", ".."}):
        raise ValueError("smoke requires a validated v2 outcome")

    pair_dir = outcome_dir / "pairs"
    representatives = [path for name in ("representative_pairs.tsv.gz", "map_pairs.tsv.gz", "default.tsv.gz")
                       if (path := pair_dir / name).is_file()]
    if len(representatives) != 1:
        raise ValueError("expected exactly one representative pair table")
    native = [path for name in ("native_support_pairs.tsv.gz", "alternatives.tsv.gz")
              if (path := pair_dir / name).is_file()]
    if len(native) > 1 or (not run_id.startswith("fastbe-") and not native):
        raise ValueError("validated outcome is missing a unique native-support pair table")

    runs_dir = Path(root).resolve() / "runs"
    destination = runs_dir / "evaluation-smoke"
    if destination.resolve() != destination:
        raise ValueError("smoke outputs must stay under runs/evaluation-smoke/")
    destination.mkdir(parents=True, exist_ok=True)
    tables = (*representatives, *native)
    target = destination / f"{run_id}.json"
    hashes = {"scorer": sha256(__file__), "outcome": sha256(result_path),
              "reference": sha256(reference_path), "reference_metadata": sha256(reference_path.with_name("metadata.json")),
              "method_tables": {path.name: sha256(path) for path in tables}}
    retained = _read_cache(target)
    if (retained.get("run_id") == run_id and retained.get("input_hashes") == hashes
            and isinstance(retained.get("tables"), dict) and retained["tables"].keys() == hashes["method_tables"].keys()):
        return target
    scores = {path.name: score_pairs(path, reference_path, outcome=outcome) for path in tables}
    with NamedTemporaryFile(mode="w", dir=destination, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            json.dump({"run_id": run_id, "tables": scores, "input_hashes": hashes},
                      handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


def _panel_reference(case_id, *, root):
    import reference_pairs

    case_dir = root / "data/canonical-v2" / case_id
    kind = "truth" if case_id.startswith("D1-") else "study_reference"
    reference_root = root / "data/reference"
    if reference_root.resolve() != reference_root:
        raise ValueError("reference output must stay under data/reference/")
    directory = reference_root / case_id / kind
    if directory.resolve() != directory:
        raise ValueError("reference output directory must use the canonical case and kind")
    path = directory / "pairs.tsv.gz"
    evaluation_hash = sha256(case_dir / "evaluation/evaluation.json")
    if path.is_file():
        metadata = _read_cache(path.with_name("metadata.json"))
        if (metadata.get("input_policy") == "v2" and metadata.get("case_id") == case_id
                and metadata.get("evaluation_sha256") == evaluation_hash and metadata.get("pairs_sha256") == sha256(path)):
            return path
    metadata = reference_pairs.build(case_dir, root=root)
    return reference_root / case_id / metadata["reference_kind"] / "pairs.tsv.gz"


def smoke_panel(*, root=ROOT):
    """Score the validated results currently recorded for the v2 panel."""
    import input_policy_panel as panel

    root = Path(root).resolve()
    manifest = panel.read_json(root / panel.MANIFEST)
    results = panel.load_results(root)["outcomes"]
    expected = {(tool, job["case_id"], job["mode"])
                for tool, jobs in manifest["outcomes"].items() for job in jobs}
    seen, run_ids = set(), set()
    references = {}
    validated = completed = 0
    for tool, records in sorted(results.items()):
        for record in records:
            case_id, mode, run_id = (record[field] for field in ("case_id", "preprocessing_mode", "run_id"))
            key = tool, case_id, mode
            if (key not in expected or key in seen or run_id in run_ids or Path(run_id).name != run_id
                    or not run_id.startswith(f"{tool}-") or record.get("phase") != panel.PHASE
                    or not case_id.startswith(("D1-", "D2-")) or Path(case_id).name != case_id):
                raise ValueError("unknown or duplicate v2 result identity")
            seen.add(key)
            run_ids.add(run_id)
            if record["failure_class"] is not None:
                continue
            validated += 1
            outcome = root / "runs" / run_id
            if panel.read_json(outcome / "result.json") != record:
                raise ValueError("v2 result collection and run record differ")
            if case_id not in references:
                references[case_id] = _panel_reference(case_id, root=root)
            smoke_outcome(outcome, references[case_id], root=root)
            completed += 1
    return {"expected_outcomes": len(expected), "recorded_outcomes": len(seen),
            "validated_outcomes": validated, "completed_outcomes": completed}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    smoke = commands.add_parser("smoke", help="score one validated v2 outcome into the ignored smoke root")
    smoke.add_argument("--outcome", type=Path, required=True, help="run directory containing result.json")
    smoke.add_argument("--reference", type=Path, required=True, help="reference pairs.tsv.gz")
    commands.add_parser("smoke-panel", help="score the validated v2 outcomes recorded so far")
    commands.add_parser("plan-check", help="verify the locked analysis plan")
    report = commands.add_parser("report", help="report precomputed pair scores by dataset, family and stratum")
    report.add_argument("--scores", type=Path, required=True)
    report.add_argument("--output", type=Path, required=True)
    report.add_argument("--phase", choices=("main", "qualification"), required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "smoke-panel":
            print(json.dumps(smoke_panel(), sort_keys=True))
        elif args.command == "plan-check":
            import analysis_report
            print(f"analysis plan OK {analysis_report.require(ROOT)['plan_sha256']}")
        elif args.command == "report":
            import analysis_report
            print(analysis_report.report_file(args.scores, args.output, phase=args.phase, root=ROOT))
        else:
            print(smoke_outcome(args.outcome, args.reference))
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
