#!/usr/bin/env python3
"""Count one mutation-pair vote per reconstruction method."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import csv
from functools import lru_cache, partial
import gzip
import io
from itertools import zip_longest
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c
import evaluate
import input_policy_panel as ipp

METHODS = ipp.TOOLS
IDENTITY = "method_agreement"
NORMALIZATION = "equal_method_vote_fraction"
TABLE_IDENTITIES = {"representative": {"representative", "native_default_tree", "map"},
                    "consensus": {"consensus_selected"}}


def vote(predictions):
    """Predictions are the canonical scorer's (mass, unresolved, excluded, forced) tuples."""
    if predictions.keys() != set(METHODS):
        raise ValueError("agreement requires exactly one row from each of the five methods")
    choices = {}
    for method in METHODS:
        mass, unresolved, _, _ = predictions[method]
        _, state = evaluate._decision(mass, False)
        choices[method] = state if unresolved < 0.5 and state in c.STATES else None
    counts = Counter(choice for choice in choices.values() if choice is not None)
    resolved = counts.total()
    winner = max(c.STATES, key=counts.__getitem__)
    agreement = {5: "all_five", 4: "four_of_five"}.get(counts[winner])
    if agreement is None:
        agreement = "discordant" if len(counts) > 1 else "insufficient_votes"
    return {"votes": choices, "vote_counts": {state: counts[state] for state in c.STATES},
            "methods_resolved": resolved, "agreement_class": agreement,
            "agreed_state": winner if counts[winner] >= 4 else None}


def stable_and_agreed(agreement, support, *, tau):
    if type(tau) not in (int, float) or not 0 < tau <= 1:
        raise ValueError("stable-and-agreed requires an explicit threshold τ")
    if support.keys() != set(METHODS):
        raise ValueError("stable-and-agreed requires support from all five methods")
    agreed = agreement["agreed_state"]
    if agreed is None:
        return False
    index = c.STATES.index(agreed)
    return all(support[method][0][index] >= tau for method in METHODS if agreement["votes"][method] == agreed)


def equal_method_stability(support):
    if support.keys() != set(METHODS):
        raise ValueError("equal-method stability requires support from all five methods")
    averaged = {state: math.fsum(row[0][index] for row in support.values()) / len(METHODS)
                for index, state in enumerate(c.STATES)}
    return {"identity": "equal_method_stability", **averaged,
            "unresolved": math.fsum(row[1] for row in support.values()) / len(METHODS)}


def aligned(streams):
    previous = None
    for rows in zip_longest(*streams.values()):
        if any(row is None for row in rows) or len({row[:2] for row in rows}) != 1:
            raise ValueError("method pair-table keys differ")
        key = rows[0][:2]
        if not key[0] or key[0] >= key[1] or (previous is not None and key <= previous):
            raise ValueError("pair keys must be unique and in canonical order")
        previous = key
        yield key, dict(zip(streams, rows))


def rows(tables, *, kind, policy, mode, run_id, counts):
    if tables.keys() != set(METHODS) or kind not in TABLE_IDENTITIES:
        raise ValueError("supply all five methods and one representative or consensus input kind")
    fields = evaluate.METHOD_FIELDS

    @lru_cache(maxsize=4096)
    def decision(predictions):
        return vote(dict(zip(METHODS, predictions, strict=True)))

    with ExitStack() as stack:
        streams = {method: evaluate._tsv_rows(stack, Path(path), fields, defaults={"input_policy": "v1"})
                   for method, path in tables.items()}
        identities = {}
        for (a, b), values in aligned(streams):
            for method, row in values.items():
                identity = row[-5:]
                if ((row[-3] not in TABLE_IDENTITIES[kind] and row[-3] != "run_failed")
                        or row[-1] != policy or row[-4] != mode
                        or identities.setdefault(method, identity) != identity):
                    raise ValueError("method pair tables differ in evidence kind, policy, mode or run identity")
            predictions = tuple(evaluate._prediction(values[method][2:9]) for method in METHODS)
            result = decision(predictions)
            resolved, label = result["methods_resolved"], result["agreement_class"]
            counts["all_pairs"][label] += 1
            if resolved == len(METHODS):
                counts["all_five_resolved"][label] += 1
            unresolved = (len(METHODS) - resolved) / len(METHODS)
            excluded = sum(row[2] >= 0.5 for row in predictions) / len(METHODS)
            yield {"mutation_a": a, "mutation_b": b,
                   **{state: count / len(METHODS) for state, count in result["vote_counts"].items()},
                   "unresolved": unresolved, "unresolved_excluded": excluded,
                   "run_id": run_id, "preprocessing_mode": mode, "identity": IDENTITY, "denominator": len(METHODS),
                   "normalization": NORMALIZATION, "input_policy": policy,
                   "cluster_forced": all(row[3] for row in predictions),
                   "methods_resolved": resolved, "agreement_class": label, "agreed_state": result["agreed_state"],
                   **{f"votes_{state}": count for state, count in result["vote_counts"].items()},
                   **{f"vote_{method}": state for method, state in result["votes"].items()}}


def shared_errors(agreement, reference):
    metadata = ipp.read_json(Path(reference).with_name("metadata.json"))
    if metadata["dataset"] != "D1" or metadata["reference_kind"] != "truth":
        raise ValueError("shared reconstruction errors require D1 truth")
    counts = {"defined_pairs": 0, "four_method_shared_errors": 0, "five_method_shared_errors": 0}
    with ExitStack() as stack:
        streams = {"agreement": evaluate._tsv_rows(stack, Path(agreement), (*evaluate.KEYS, "agreement_class", "agreed_state")),
                   "truth": evaluate._tsv_rows(stack, Path(reference), evaluate.REFERENCE_FIELDS)}
        for _, values in aligned(streams):
            state = values["truth"][2]
            if state == "undefined":
                continue
            if state not in c.STATES:
                raise ValueError("shared reconstruction errors require D1 truth")
            counts["defined_pairs"] += 1
            _, _, label, agreed = values["agreement"]
            if label in ("all_five", "four_of_five") and agreed != state:
                key = "five_method_shared_errors" if label == "all_five" else "four_method_shared_errors"
                counts[key] += 1
    return counts


def aggregate_shared_errors(tumours, *, seed, resamples=2000):
    groups, identities = {}, set()
    for tumour in tumours:
        if tumour["tumour_id"] in identities:
            raise ValueError("shared error aggregation requires distinct tumours")
        identities.add(tumour["tumour_id"])
        key = tumour["family"], tumour["stratum"]
        rates = {(field,): value for field, value in tumour["counts"].items()}
        groups.setdefault(key, {})[tumour["tumour_id"]] = rates
    result = {}
    for (family, stratum), group in sorted(groups.items()):
        result.setdefault(family, {})[stratum] = evaluate._bootstrap(
            [group[key] for key in sorted(group)], seed=seed, resamples=resamples)
    return result


def write_table(tables, *, kind, policy, mode, output, run_id):
    from bootstrap_execution import write_text
    from tempfile import TemporaryDirectory

    output.mkdir(parents=True, exist_ok=True)
    counts = {"all_pairs": Counter(), "all_five_resolved": Counter()}
    path = output / "agreement.tsv.gz"
    with TemporaryDirectory(dir=output) as staging:
        table = Path(staging) / path.name
        fields = (*evaluate.METHOD_FIELDS, "denominator", "methods_resolved", "agreement_class", "agreed_state",
                  *(f"votes_{state}" for state in c.STATES), *(f"vote_{method}" for method in METHODS))
        with (table.open("wb") as raw,
              gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=1) as archive,
              io.TextIOWrapper(archive, newline="") as stream):
            writer = csv.DictWriter(stream, fields, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows(tables, kind=kind, mode=mode, policy=policy, run_id=run_id, counts=counts))
        table.replace(path)
    write_text(output / "summary.json", json.dumps({"input_kind": kind, "methods": list(METHODS), **counts},
                                                   indent=2, sort_keys=True) + "\n")
    return path


def smoke(case, mode, *, root=ipp.ROOT):
    from bootstrap_execution import original_runs
    from replicate_runners import SMOKE_PHASE
    from run_in_env import require_local_inputs

    root = Path(root).resolve()
    catalog, _ = ipp.catalog(root)
    if case not in catalog or mode not in catalog[case]["preprocessing_modes"]:
        raise ValueError("agreement smoke requires a declared archived case and mode")
    originals = original_runs(root, [case], mode, METHODS, SMOKE_PHASE, None)[case]
    names = {"phyclone": "map_pairs.tsv.gz", "conipher": "default.tsv.gz"}
    tables = {method: root / path / "pairs" / names.get(method, "representative_pairs.tsv.gz")
              for method, path in originals.items()}
    if tables.keys() != set(METHODS):
        raise ValueError("agreement smoke requires validated v2 original-input outcomes from all five methods")
    output = root / "runs/agreement-smoke" / case / mode
    require_local_inputs(root / "runs", [output, *tables.values()])
    return write_table(tables, kind="representative", policy="v2", mode=mode, output=output,
                       run_id=f"agreement-{case}-{mode}")


def smoke_panel(*, root=ipp.ROOT, workers=1):
    if workers < 1:
        raise ValueError("worker count must be positive")
    results = ipp.load_results(root)["outcomes"]
    keys = {}
    for method, records in results.items():
        for record in records:
            if record["failure_class"] is None:
                key = record["case_id"], record["preprocessing_mode"]
                keys.setdefault(key, set()).add(method)
    if not keys or any(methods != set(METHODS) for methods in keys.values()):
        raise ValueError("qualification results need one validated input table for all five methods in each case and mode")
    cases, modes = zip(*sorted(keys), strict=True)
    run = partial(smoke, root=root)
    if workers == 1:
        paths = list(map(run, cases, modes))
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            paths = list(pool.map(run, cases, modes))
    return {"case_modes": len(paths), "methods_per_case_mode": len(METHODS)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    single = commands.add_parser("smoke")
    single.add_argument("--case", required=True)
    single.add_argument("--mode", choices=c.MODES, default="synthetic-oracle")
    all_cases = commands.add_parser("smoke-panel")
    all_cases.add_argument("--workers", type=int, default=1)
    args = parser.parse_args(argv)
    try:
        if args.action == "smoke":
            print(smoke(args.case, args.mode))
        else:
            print(json.dumps(smoke_panel(workers=args.workers), sort_keys=True))
    except (OSError, KeyError, ValueError) as exc:
        print(f"agreement {args.action} failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
