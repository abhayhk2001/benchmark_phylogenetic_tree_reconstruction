#!/usr/bin/env python3
"""Lock reproducible biopsy subsets and keep their parent mutation universe."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import fcntl
import hashlib
import io
from itertools import combinations
import json
import math
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bootstrap_execution import digest, valid_case_id, write_text
import canonical as c
from count_bootstrap import case_hashes
from run_in_env import require_local_inputs

ROOT = Path(__file__).resolve().parents[1]
SUBSETS = Path("data/biopsy-subsets")
ABSENT = "absent_in_subset"
SEED_NAMESPACE = "biopsy-subset"
IDENTITY = re.compile(r"(?P<parent>D[23]-[A-Za-z0-9_.-]+)-biopsy-k[1-9][0-9]*-[0-9]{2}\Z")


def seed(case_id, size):
    key = f"{SEED_NAMESPACE}|{case_id}|{size}"
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2**63


def subsets(case_id, samples, size):
    samples = sorted(samples)
    if not valid_case_id(case_id) or type(size) is not int or not 1 <= size < len(samples):
        raise ValueError("subset size must be smaller than the number of available samples")
    if len(set(samples)) != len(samples) or any(not isinstance(s, str) or not s for s in samples):
        raise ValueError("available samples must be distinct identifiers")
    total = math.comb(len(samples), size)
    if total <= 20:
        return list(combinations(samples, size))
    rng = np.random.default_rng(seed(case_id, size))
    if total <= 10_000:
        ordered = list(combinations(samples, size))
        return sorted(ordered[index] for index in rng.permutation(total)[:20])
    selected = set()
    while len(selected) < 20:
        indices = sorted(rng.choice(len(samples), size, replace=False))
        selected.add(tuple(samples[index] for index in indices))
    return sorted(selected)


def build_manifest(case_dirs, sizes):
    records = {}
    sizes = sorted(set(sizes))
    if not sizes or any(type(size) is not int or size < 1 for size in sizes):
        raise ValueError("declare at least one positive subset size")
    for case_dir in sorted(map(Path, case_dirs)):
        metadata, _ = c.read_case(case_dir)
        c.require_policy("v2", metadata)
        case_id, samples = metadata["case_id"], metadata["universe"]["samples"]
        if not valid_case_id(case_id) or case_id in records or case_dir.name != case_id:
            raise ValueError("duplicate or invalid canonical case for biopsy subsets")
        levels = {}
        for size in (size for size in sizes if size < len(samples)):
            selected = subsets(case_id, samples, size)
            levels[str(size)] = {"seed": seed(case_id, size), "combinations": math.comb(len(samples), size),
                                 "subsets": {f"{case_id}-biopsy-k{size}-{index:02d}": list(ids)
                                             for index, ids in enumerate(selected)}}
        if levels:
            records[case_id] = {"case_hashes": case_hashes(case_dir), "levels": levels}
    if not records:
        raise ValueError("no case has enough biopsies for the declared sizes")
    manifest = {"schema_version": 1, "seed_namespace": SEED_NAMESPACE, "sizes": sizes, "cases": records}
    return {**manifest, "manifest_sha256": digest(manifest)}


def check_manifest(manifest):
    if (manifest.get("schema_version") != 1 or manifest.get("seed_namespace") != SEED_NAMESPACE
            or manifest.get("manifest_sha256") != digest({key: value for key, value in manifest.items()
                                                          if key != "manifest_sha256"})):
        raise ValueError("biopsy subset manifest hash mismatch")
    return manifest


def save_manifest(root, manifest):
    root = Path(root).resolve()
    manifest = check_manifest(manifest)
    directory = root / SUBSETS
    path = directory / f"{manifest['manifest_sha256']}.json"
    require_local_inputs(root, [path])
    directory.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n")
    return path


def locked_parent(root, subset_id):
    match = IDENTITY.fullmatch(subset_id)
    if not match:
        raise ValueError("invalid biopsy subset ID")
    root = Path(root).resolve()
    cases = root / c.policy_root("canonical", "v2")
    subset_path = cases / subset_id / "metadata.json"
    require_local_inputs(root / "data", [subset_path])
    if not subset_path.is_file():
        raise ValueError("case is not in a locked biopsy subset manifest")
    metadata = json.loads(subset_path.read_text())
    declaration = metadata.get("biopsy_subset", {})
    parent = match["parent"]
    token = declaration.get("manifest_sha256")
    if declaration.get("parent_case_id") != parent or not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        raise ValueError("case is not in a locked biopsy subset manifest")
    path = root / SUBSETS / f"{token}.json"
    require_local_inputs(root / "data", [path])
    if not path.is_file():
        raise ValueError("case is not in a locked biopsy subset manifest")
    manifest = check_manifest(json.loads(path.read_text()))
    entry = manifest["cases"].get(parent, {})
    candidates = [level["subsets"][subset_id] for level in entry.get("levels", {}).values()
                  if subset_id in level["subsets"]]
    if (manifest["manifest_sha256"] != token or len(candidates) != 1
            or candidates[0] != metadata["universe"]["samples"]
            or entry["case_hashes"] != declaration.get("parent_hashes")
            or entry["case_hashes"] != case_hashes(cases / parent)):
        raise ValueError("case is not in a locked biopsy subset manifest or its parent has changed")
    return parent


def write_case(parent, target, manifest, subset_id):
    """Write the selected observations only. Evaluation records stay with the full-data case."""
    check_manifest(manifest)
    parent, target = Path(parent), Path(target)
    metadata, observations = c.read_case(parent)
    case_id = metadata["case_id"]
    declared = manifest["cases"].get(case_id)
    if declared is None or declared["case_hashes"] != case_hashes(parent):
        raise ValueError("parent case is unlisted or changed after the subset lock")
    selections = [level["subsets"][subset_id] for level in declared["levels"].values() if subset_id in level["subsets"]]
    if len(selections) != 1 or target.name != subset_id or not valid_case_id(subset_id):
        raise ValueError("subset is not in the locked manifest")
    selected = selections[0]
    if len(set(selected)) != len(selected) or not set(selected) < set(metadata["universe"]["samples"]):
        raise ValueError("invalid samples in the locked subset")
    retained = [row for row in observations if row["sample_id"] in selected]
    observed = {row["mutation_id"] for row in retained if row["status"] == "measured"}
    absent = set(metadata["universe"]["mutations"]) - observed
    rows = [{**row, "case_id": subset_id, "eligibility_reasons": sorted(set(row["eligibility_reasons"]) |
              ({ABSENT} if row["mutation_id"] in absent else set()))} for row in retained]
    subset = {**metadata, "case_id": subset_id, "panel_id": subset_id, "selected_samples": selected,
              "preprocessing_modes": list(c.SUBSET_MODES),
              "universe": {**metadata["universe"], "samples": selected},
              "biopsy_subset": {"parent_case_id": case_id, "parent_hashes": declared["case_hashes"],
                                "manifest_sha256": manifest["manifest_sha256"], "absent_mutations": sorted(absent)}}
    if target.exists():
        if c.read_case(target) != (subset, rows):
            raise ValueError("existing biopsy subset differs from the lock")
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as temporary:
            staged = Path(temporary) / target.name
            c.write_case(staged, subset, rows)
            staged.rename(target)
    return target


def stability(full_state, subset_states):
    states = list(subset_states)
    if not states:
        raise ValueError("subset stability needs at least one planned subset")
    if full_state not in c.STATES:
        return None
    return {"stability": sum(state == full_state for state in states) / len(states),
            "resolved_fraction": sum(state in c.STATES for state in states) / len(states)}


def tumour_stability(pairs):
    totals = {"stability": 0.0, "resolved_fraction": 0.0}
    defined = 0
    for full_state, subset_states in pairs:
        row = stability(full_state, subset_states)
        if row is not None:
            defined += 1
            for metric in totals:
                totals[metric] += row[metric]
    return {"reference_defined_pairs": defined, **{key: value / defined if defined else None
                                                   for key, value in totals.items()}}


def cohort_stability(tumours, *, seed, resamples=2000):
    from collections import defaultdict
    from evaluate import _bootstrap, _ratio

    patients = defaultdict(list)
    seen = set()
    for tumour in tumours:
        if not tumour["patient_id"] or tumour["tumour_id"] in seen:
            raise ValueError("cohort stability requires a patient and distinct tumour IDs")
        seen.add(tumour["tumour_id"])
        patients[tumour["patient_id"]].append(tumour)
    if not patients:
        raise ValueError("cohort stability requires at least one patient")
    rows = []
    for _, group in sorted(patients.items()):
        row = {}
        for key in ("stability", "resolved_fraction"):
            values = [tumour[key] for tumour in group if tumour[key] is not None]
            row[(key,)] = _ratio(math.fsum(values), len(values))
        rows.append(row)
    result = _bootstrap(rows, seed=seed, resamples=resamples)
    result["patients"] = result.pop("tumours")
    for metric in result["strata"].values():
        metric["contributing_patients"] = metric.pop("contributing_tumours")
    return result


def compare_representatives(universe, baseline, subset):
    from evaluate import _decision

    def states(tree):
        trees = [{**tree, "count": 1}] if tree else []
        for row in c.pair_rows(universe, trees, clusters={}, excluded={}, run_id="subset-stability",
                               mode="available-data", identity="representative", denominator=1):
            yield _decision(tuple(row[state] for state in c.STATES), False)[1]

    return tumour_stability((full_state, (subset_state,))
                            for full_state, subset_state in zip(states(baseline), states(subset), strict=True))


def smoke(root, case_id, size):
    """Run the five methods on the first locked D2 subset at the qualification caps."""
    from bootstrap_execution import original_runs
    import count_bootstrap as cb
    import input_policy_panel as ipp
    from replicate_runners import SMOKE_PHASE, run_prepared, tree_outputs

    root = Path(root).resolve()
    entries, _ = ipp.catalog(root)
    if case_id not in entries or not case_id.startswith("D2-") or size not in (1, 2):
        raise ValueError("biopsy smoke requires one archived D2 case and subset size 1 or 2")
    source = root / c.policy_root("canonical", "v2") / case_id
    manifest = build_manifest([source], [size])
    ids = manifest["cases"][case_id]["levels"][str(size)]["subsets"]
    subset_id = next(iter(ids))
    workspace = root / "runs/biopsy-smoke" / manifest["manifest_sha256"]
    require_local_inputs(root / "runs", [workspace])
    workspace.mkdir(parents=True, exist_ok=True)
    outcome_file = workspace / "outcomes.jsonl"
    with (workspace / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        save_manifest(workspace, manifest)
        subset = write_case(source, workspace / c.policy_root("canonical", "v2") / subset_id, manifest, subset_id)
        universe = json.loads((subset / "metadata.json").read_text())["universe"]["mutations"]
        outcomes, comparison = [], []
        modes = ("available-data",) if size == 1 else c.SUBSET_MODES
        base_mode = "estimated-pyclone-vi"
        originals = original_runs(root, [case_id], base_mode, cb.EXPORT_TOOLS, SMOKE_PHASE, None)[case_id]
        for mode in modes:
            error = None
            try:
                cb.export_replicate(workspace, subset_id, mode, root=root)
            except (KeyError, OSError, ValueError) as exc:
                error = exc
            for tool in cb.EXPORT_TOOLS:
                outcome = {"method": tool, "subset_case_id": subset_id, "size": size, "mode": mode}
                if error is None:
                    try:
                        result = run_prepared(tool, subset_id, mode, "biopsy-smoke", root, workspace)
                        outcome.update(run_dir=result["run_dir"], failure_class=result["failure_class"])
                    except (KeyError, OSError, ValueError) as exc:
                        outcome.update(failure_class=getattr(exc, "classification", "preprocessing_failure"))
                else:
                    outcome.update(failure_class=getattr(error, "failure_class", "preprocessing_failure"))
                outcome["status"] = outcome["failure_class"] or "validated"
                outcomes.append(outcome)
                if size != 2 or tool not in originals:
                    continue
                original = tree_outputs(root, root / "runs", originals[tool], tool, case_id, base_mode, ipp.PHASE)
                replica = (tree_outputs(root, workspace, outcome["run_dir"], tool, subset_id, mode, "biopsy-smoke")
                           if outcome["status"] == "validated" else None)
                if original:
                    comparison.append({"method": tool, "mode": mode, **compare_representatives(
                        universe, original[1], replica[1] if replica else None)})
        write_text(outcome_file, "".join(json.dumps(row, sort_keys=True) + "\n" for row in outcomes))
        if comparison:
            stream = io.StringIO(newline="")
            writer = csv.DictWriter(stream, fieldnames=list(comparison[0]), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(comparison)
            write_text(workspace / "stability.tsv", stream.getvalue())
    print(f"{len(outcomes)} subset outcomes {dict(sorted(Counter(row['status'] for row in outcomes).items()))}")
    return outcome_file


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--case", action="append", required=True)
    parser.add_argument("--size", action="append", required=True, type=int)
    parser.add_argument("--materialize", action="append", default=[], help="write a listed subset as a canonical case")
    parser.add_argument("--smoke", action="store_true", help="run all five tools on the first locked D2 subset")
    args = parser.parse_args(argv)
    try:
        if not all(map(valid_case_id, args.case)):
            raise ValueError("invalid canonical case identifier")
        root = args.root.resolve()
        if args.smoke:
            if len(args.case) != 1 or len(args.size) != 1 or args.materialize:
                raise ValueError("smoke requires exactly one case and one size")
            print(f"wrote {smoke(root, args.case[0], args.size[0])}")
            return
        canonical = root / c.policy_root("canonical", "v2")
        cases = [canonical / case for case in args.case]
        require_local_inputs(root, cases)
        manifest = build_manifest(cases, args.size)
        path = save_manifest(root, manifest)
        for subset_id in args.materialize:
            match = IDENTITY.fullmatch(subset_id)
            if match is None or match["parent"] not in set(args.case):
                raise ValueError("materialization requires a listed D2 or D3 subset")
            write_case(canonical / match["parent"], canonical / subset_id, manifest, subset_id)
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
