#!/usr/bin/env python3
"""Paired, seeded count replicates for the common uncertainty experiment (protocol §11.1).

Decisions and reasons: docs/count_resampling.md.

  python3 -I scripts/count_bootstrap.py rho-report      # per-case ρ on archived qualification cases
"""
from __future__ import annotations

import argparse
import copy
import hashlib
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
BINOMIAL = "binomial-jeffreys-v1"
BETABINOMIAL = "betabinomial-ml-v1"
RESAMPLERS = (BINOMIAL, BETABINOMIAL)
PSEUDOCOUNT = 0.5
RHO_FLOOR, RHO_CEILING = 1e-4, 0.1
MU_CLIP = 1e-6
MIN_PAIR_MUTATIONS = 3
MIN_INFORMATIVE_PAIRS = 5
SEED_NAMESPACE = "count-bootstrap"
TOOL_SEED_NAMESPACE = "count-bootstrap-tool"
RHO_SOURCES = ("case", "collection_median", "floor")


# Resamplers (design D1, D2).

def smoothed_p(alt, depth):
    """Fixed Jeffreys estimate (a + 0.5)/(d + 1); never drawn."""
    return (alt + PSEUDOCOUNT) / (depth + 2 * PSEUDOCOUNT)


def resampled_keys(observations):
    """Measured, positive-depth entries of mutations canonical preprocessing keeps, in sorted order."""
    dropped = c.exclusions(observations)
    return [(row["mutation_id"], row["sample_id"]) for row in
            sorted(observations, key=lambda r: (r["mutation_id"], r["sample_id"]))
            if row["status"] == "measured" and row["depth"] > 0 and row["mutation_id"] not in dropped]


def draw(alt, depth, rng, rho=None):
    """a* for arrays of counts: Binomial(d, p̂), or BetaBinomial(d, p̂, ρ) in mean/ICC form."""
    alt, depth = np.asarray(alt, dtype=np.int64), np.asarray(depth, dtype=np.int64)
    if alt.shape != depth.shape or (depth <= 0).any() or (alt < 0).any() or (alt > depth).any():
        raise ValueError("draws need 0 <= a <= d and d > 0")
    p = smoothed_p(alt, depth)
    if rho is not None:
        if not RHO_FLOOR <= rho <= RHO_CEILING:
            raise ValueError("rho outside the declared clamp")
        scale = (1 - rho) / rho
        p = rng.beta(p * scale, (1 - p) * scale)
    return rng.binomial(depth, p)


def resample(observations, rng, rho=None):
    """New observation rows; only alt_counts/ref_counts of resampled entries change."""
    keys = resampled_keys(observations)
    index = {(row["mutation_id"], row["sample_id"]): row for row in observations}
    alt = [index[k]["alt_counts"] for k in keys]
    depth = [index[k]["depth"] for k in keys]
    drawn = draw(alt, depth, rng, rho) if keys else []
    changed = dict(zip(keys, (int(a) for a in drawn)))
    rows, zero_to_nonzero = [], 0
    for row in observations:
        key = (row["mutation_id"], row["sample_id"])
        if key in changed:
            zero_to_nonzero += row["alt_counts"] == 0 and changed[key] > 0
            row = {**row, "alt_counts": changed[key], "ref_counts": row["depth"] - changed[key]}
        rows.append(row)
    return rows, {"resampled_observations": len(keys), "zero_alt_became_nonzero": zero_to_nonzero}


# Dispersion estimation (design D2).

def betabinomial_logpmf(alt, depth, mu, rho):
    """Mean/ICC beta-binomial log mass; a scalar rho broadcasts over the arrays."""
    scale = (1 - rho) / rho
    a, b = mu * scale, (1 - mu) * scale
    return (special.gammaln(depth + 1) - special.gammaln(alt + 1) - special.gammaln(depth - alt + 1)
            + special.betaln(alt + a, depth - alt + b) - special.betaln(a, b))


def rho_inputs(observations, clusters, *, input_policy, excluded=()):
    """(alt, depth, mu) arrays over informative cluster-sample pairs; reads no truth."""
    _, omega_of = derived_inputs.estimators(input_policy)
    dropped = set(c.exclusions(observations)) | set(excluded)
    groups = {}
    for row in sorted(observations, key=lambda r: (r["mutation_id"], r["sample_id"])):
        mutation = row["mutation_id"]
        if mutation in dropped or mutation not in clusters or row["status"] != "measured" or row["depth"] == 0:
            continue
        result = omega_of(row)
        if result["reason"] is not None or not result["omega"]:
            continue
        groups.setdefault((str(clusters[mutation]), row["sample_id"]), []).append(
            (row["alt_counts"], row["depth"], result["omega"]))
    informative = {key: rows for key, rows in sorted(groups.items()) if len(rows) >= MIN_PAIR_MUTATIONS}
    alt, depth, mu = [], [], []
    for rows in informative.values():
        phi = sum(a for a, _, _ in rows) / sum(d * w for _, d, w in rows)
        for a, d, w in rows:
            alt.append(a)
            depth.append(d)
            mu.append(min(1 - MU_CLIP, max(MU_CLIP, w * phi)))
    return np.array(alt, float), np.array(depth, float), np.array(mu, float), len(informative)


def estimate_rho(observations, clusters, *, input_policy, excluded=()):
    """Per-case ML ρ on [1e-4, 0.1], or rho=None when fewer than 5 informative pairs remain."""
    alt, depth, mu, pairs = rho_inputs(observations, clusters, input_policy=input_policy, excluded=excluded)
    record = {"informative_pairs": pairs, "eligible_observations": int(alt.size)}
    if pairs < MIN_INFORMATIVE_PAIRS:
        return {"rho": None, "rho_source": None, **record}
    fit = optimize.minimize_scalar(lambda x: -betabinomial_logpmf(alt, depth, mu, math.exp(x)).sum(),
        bounds=(math.log(RHO_FLOOR), math.log(RHO_CEILING)), method="bounded", options={"xatol": 1e-6})
    rho = min(RHO_CEILING, max(RHO_FLOOR, math.exp(fit.x)))
    return {"rho": rho, "rho_source": "case", **record}


def collection(case_id, family=None):
    """D1 cases pool by generator family; D2 and D3 are one collection each."""
    if case_id.startswith(("D2-", "D3-")):
        return case_id[:2]
    if case_id.startswith("D1"):
        if family is None:
            raise ValueError(f"{case_id}: a D1 collection needs its family")
        return f"D1:{family}"
    raise ValueError(f"unrecognised case identifier: {case_id}")


def apply_fallbacks(estimates, collections):
    """Fill missing ρ with the collection median of case estimates, else the floor."""
    pooled = {}
    for case_id, record in estimates.items():
        if record["rho_source"] == "case":
            pooled.setdefault(collections[case_id], []).append(record["rho"])
    resolved = {}
    for case_id, record in estimates.items():
        if record["rho_source"] != "case":
            values = pooled.get(collections[case_id])
            record = {**record, "rho": statistics.median(values) if values else RHO_FLOOR,
                      "rho_source": "collection_median" if values else "floor"}
        resolved[case_id] = record
    return resolved


# Seeds (design D3).

def replicate_seed(resampler, case_id, b):
    if resampler not in RESAMPLERS or type(b) is not int or b < 0:
        raise ValueError("unknown resampler or replicate index")
    text = f"{SEED_NAMESPACE}|{resampler}|{case_id}|{b}"
    return int(hashlib.sha256(text.encode()).hexdigest(), 16) % 2**63


def tool_seed(case_id, b):
    """One tool seed per count replicate, shared by every stochastic method and both resamplers."""
    text = f"{TOOL_SEED_NAMESPACE}|{case_id}|{b}"
    return int(hashlib.sha256(text.encode()).hexdigest(), 16) % 2**31


# Replicates (design D3). Each replicate is its own root that mirrors the repository data
# layout, so the existing loaders, preprocessing and adapter exports take it as `root=`.

REPLICATES = Path("data/count-bootstrap")


def replicate_root(root, resampler, case_id, b, mode=None):
    """Binomial replicates are mode-independent; beta-binomial ρ, and so the bytes, depend on the mode."""
    if (resampler == BETABINOMIAL) != (mode is not None):
        raise ValueError("a beta-binomial replicate needs its preprocessing mode; a binomial one takes none")
    if mode is not None and mode not in c.MODES:
        raise ValueError(f"unknown preprocessing mode: {mode}")
    return Path(root) / REPLICATES / resampler / (mode or "all-modes") / case_id / f"b{b:04d}"


def case_hashes(case_dir):
    return {name: c.sha256(Path(case_dir) / name) for name in ("metadata.json", "observations.jsonl")}


def write_replicate(base_dir, resampler, b, *, root=ROOT, rho=None, mode=None):
    """Write replicate b of a canonical case once; identical bytes are reused, different bytes refused.

    `rho` is the resolved estimate record ({"rho", "rho_source", ...}) for the beta-binomial resampler.
    """
    base_dir = Path(base_dir)
    metadata, observations = c.read_case(base_dir)
    policy = c.input_policy(metadata)
    case_id = metadata["case_id"]
    if (resampler == BETABINOMIAL) != (rho is not None) or (rho is not None and rho.get("rho_source") not in RHO_SOURCES):
        raise ValueError("the beta-binomial resampler needs a resolved ρ record; the binomial one takes none")
    seed = replicate_seed(resampler, case_id, b)
    rows, counts = resample(observations, np.random.Generator(np.random.PCG64(seed)),
                            None if rho is None else rho["rho"])
    provenance = {"base_case_hashes": case_hashes(base_dir), "resampler": resampler, "replicate": b,
                  "seed": seed, "seed_rule": f"sha256('{SEED_NAMESPACE}|<resampler>|<case_id>|<b>') mod 2^63",
                  "tool_seed": tool_seed(case_id, b), "preprocessing_mode": mode,
                  "rho": None if rho is None else rho["rho"],
                  "rho_source": None if rho is None else rho["rho_source"], **counts}
    replicate = {**copy.deepcopy(metadata), "count_resampling": provenance}
    evaluation_path = base_dir / "evaluation/evaluation.json"
    evaluation = json.loads(evaluation_path.read_text()) if evaluation_path.is_file() else None
    target = replicate_root(root, resampler, case_id, b, mode) / c.policy_root("canonical", policy) / case_id
    staged = target.parent / f".{target.name}.staging"
    if staged.exists():
        raise ValueError(f"{staged} is left from an interrupted write; move it aside before resuming")
    # Evaluation truth is copied unread: only synthetic-oracle preprocessing consumes it, as for the base case.
    c.write_case(staged, replicate, rows, evaluation)
    if target.exists():
        same = all((target / name).is_file() and (target / name).read_bytes() == (staged / name).read_bytes()
                   for name in ("metadata.json", "observations.jsonl"))
        for path in sorted(staged.rglob("*"), reverse=True):
            path.unlink() if path.is_file() else path.rmdir()
        staged.rmdir()
        if not same:
            raise ValueError(f"{target} exists with different bytes; retain it rather than overwrite")
        return target
    staged.rename(target)
    return target


EXPORT_TOOLS = ("phyclone", "conipher", "pairtree", "orchard", "fastbe")


def export_replicate(replicate, case_id, mode, *, root=ROOT, tools=EXPORT_TOOLS):
    """Run v2 preprocessing and the selected adapter exports inside one isolated root.

    Returns {tool: canonical hashes its export records}; all must equal the replicate's own hashes.
    """
    import conipher_adapter
    import fastbe_adapter
    import input_policy_panel as ipp
    import morris_adapter
    import phyclone_preprocess
    from replicate_runners import stage_input
    from run_in_env import require_local_inputs
    from run_phyclone import verify_artifact

    replicate, root = Path(replicate), Path(root)
    case_dir = replicate / c.policy_root("canonical", "v2") / case_id
    entries, _ = ipp.catalog(root)
    metadata = ipp.read_json(case_dir / "metadata.json")
    c.require_policy("v2", metadata)
    entry = entries.get(case_id, {"panel_id": case_id, "preprocessing_modes": c.case_modes(metadata)})
    if mode == c.RECOMMENDED_MODE:
        entry = {**entry, "preprocessing_modes": c.case_modes(metadata)}
    shared = replicate / c.policy_root("derived", "v2") / case_id / mode / "bundle-1"
    if not (shared / "artifact.json").is_file():
        panel = {**ipp.frozen_panel("phyclone", root), "input_policy": "v2"}
        existing = {e["panel_id"] for e in panel["cases"]}
        if case_id not in existing:
            panel["cases"].append(entry)
        if mode == "archived-hgsoc-study":
            source = next(f for f in entry["source_files"] if f["method"] == "phyclone_outliers"
                          and f["role"] == "study_cluster")
            relative = Path("data/extracted") / entry["collection"] / source["relative_path"]
            require_local_inputs(root, [root / relative])
            require_local_inputs(replicate, [replicate / relative])
            if c.sha256(root / relative) != source["sha256"]:
                raise ValueError("archived study cluster hash changed")
            stage_input(root / relative, replicate / relative)
        cap = ipp.CAPS["inference_seconds"]
        panel["budget"].update({"input-policy-v2-preprocessing_seconds": cap,
                                "input-policy-v2-preprocessing_cpu_hours": 2 * cap / 3600})
        phyclone_preprocess.prepare(case_dir, mode, panel, root=replicate, input_policy="v2",
                                    wrapper_root=root)
    verify_artifact(shared, case_dir, mode)
    declaration = {"case_id": case_id, "mode": mode, "status": "prepared",
                   "artifact_sha256": c.sha256(shared / "artifact.json")}
    for tool, adapter in (("conipher", conipher_adapter), ("pairtree", morris_adapter), ("fastbe", fastbe_adapter)):
        if tool not in tools and (tool != "pairtree" or "orchard" not in tools):
            continue
        panel = ipp.frozen_panel(tool, root)
        if mode == c.RECOMMENDED_MODE:
            panel["cases"] = [e for e in panel["cases"] if e["panel_id"] != case_id]
            panel["cases"].append(entry)
        elif case_id not in {e["panel_id"] for e in panel["cases"]}:
            panel["cases"].append(entry)
        panel["shared_partitions"] = [declaration]
        adapter.prepare(case_dir, mode, panel, root=replicate, input_policy="v2")
    traced = {}
    for tool in tools:
        relative, _ = ipp.EXPORTS[tool]
        artifact = json.loads((shared.parent / relative / "artifact.json").read_text())
        c.require_policy("v2", artifact)
        traced[tool] = artifact.get("canonical_hashes")
    return traced


# Execution driver (design D4).

def drive(cases, replicates, resamplers, methods, *, runners, phase, mode, panel=None, root=ROOT,
          rho_records=None, prepare=None, workspace=None, beta_cases=None, choose_workspace=None):
    """Run case × replicate × method for each resampler and account for every planned outcome.

    For a main-benchmark phase, every case must be in the locked panel (`runner_guard`). The check
    runs for all cases before any replicate is written. `runners[method](**job)` runs one tool and
    returns a dict; any exception it raises is kept as `run_failed`. No accuracy is computed here.
    """
    import evaluation_panels

    root = Path(root)
    workspace = root if workspace is None else Path(workspace)
    for case_id in cases:
        evaluation_panels.runner_guard(phase, case_id, panel, root)
    if set(resamplers) - set(RESAMPLERS) or set(methods) - set(runners):
        raise ValueError("unknown resampler or a method without a runner")
    beta_cases = set(cases if beta_cases is None else beta_cases)
    if BETABINOMIAL in resamplers and (beta_cases - set(cases) or beta_cases - set(rho_records or {})):
        raise ValueError("beta-binomial replicates need a resolved ρ record for every case")
    prepare = prepare or (lambda replicate, case_id: export_replicate(replicate, case_id, mode, root=root))
    outcomes = []
    for resampler in resamplers:
        for case_id in (case for case in cases if resampler != BETABINOMIAL or case in beta_cases):
            for b in range(replicates):
                job = {"resampler": resampler, "case_id": case_id, "replicate": b, "mode": mode,
                       "phase": phase, "tool_seed": tool_seed(case_id, b)}
                try:
                    rho = rho_records[case_id] if resampler == BETABINOMIAL else None
                    target = workspace if choose_workspace is None else choose_workspace(job)
                    path = write_replicate(root / c.policy_root("canonical", "v2") / case_id, resampler, b,
                                           root=target, rho=rho, mode=mode if rho else None)
                    replicate = replicate_root(target, resampler, case_id, b, mode if rho else None)
                    prepare(replicate, case_id)
                    hashes = case_hashes(path)
                except Exception as exc:  # every planned job is still accounted for
                    for method in methods:
                        outcomes.append({**job, "method": method, "status": "run_failed",
                                         "failure_class": getattr(exc, "failure_class", "preprocessing_failure"),
                                         "failure_stage": "replicate_preparation", "error": type(exc).__name__,
                                         "message": str(exc)[:500]})
                    continue
                for method in methods:
                    record = {**job, "method": method, "replicate_hashes": hashes}
                    try:
                        result = runners[method](**job, replicate_root=replicate)
                        failure = result.get("failure_class")
                        outcomes.append({**record, "status": "run_failed" if failure else "completed",
                                         "failure_class": failure, "result": result})
                    except Exception as exc:  # retained, never retried or dropped
                        outcomes.append({**record, "status": "run_failed", "failure_stage": "inference",
                                         "failure_class": getattr(exc, "classification", "run_failed"),
                                         "error": type(exc).__name__, "message": str(exc)[:500]})
    planned = sum(len(beta_cases) if r == BETABINOMIAL else len(cases) for r in resamplers) * replicates * len(methods)
    if len(outcomes) != planned:
        raise AssertionError(f"accounted {len(outcomes)} of {planned} planned outcomes")
    return outcomes


# Archived-case diagnostics (task 3.4).

def shared_clusters(case_id, mode, *, root=ROOT, input_policy="v2"):
    """Original-input bundle-1 partition and its declared exclusions; None if unavailable."""
    import phyclone_preprocess as prep
    bundle = Path(root) / c.policy_root("derived", input_policy) / case_id / mode / "bundle-1"
    if not (bundle / "clusters.tsv").is_file():
        return None
    excluded = json.loads((bundle / "exclusions.json").read_text())
    clusters = {str(row["mutation_id"]): str(row["cluster_id"]) for row in prep.table(bundle / "clusters.tsv")}
    return clusters, excluded


REPORT = Path("reports/count_resampling_rho.md")


def archived_collection(case_id):
    """Archived D1 cases pool by source lineage family; D2 and D3 by dataset."""
    import evaluation_panels
    family = None if case_id.startswith(("D2-", "D3-")) else evaluation_panels.lineage(case_id).split(":")[0]
    return collection(case_id, family)


def rho_diagnostics(root=ROOT):
    """Per (case, mode) ρ over the archived qualification cases; reads canonical inputs and partitions only."""
    import input_policy_panel as ipp

    root = Path(root)
    entries, _ = ipp.catalog(root)
    v2_root = root / c.policy_root("canonical", "v2")
    targets = [(case_id, "v2") for case_id in sorted(entries)
               if (v2_root / case_id / "metadata.json").is_file()]
    targets += [(d.name, "v1") for d in sorted((root / c.policy_root("canonical", "v1")).iterdir())
                if d.name.startswith("D3-") and (d / "metadata.json").is_file()]
    estimates, groups = {}, {}
    for case_id, policy in targets:
        _, observations = c.read_case(root / c.policy_root("canonical", policy) / case_id)
        for mode in c.MODES:
            partition = shared_clusters(case_id, mode, root=root, input_policy=policy)
            if partition is None:
                continue
            clusters, excluded = partition
            key = (case_id, mode)
            estimates[key] = {**estimate_rho(observations, clusters, input_policy=policy, excluded=excluded),
                              "input_policy": policy}
            groups[key] = (archived_collection(case_id), mode)
    return apply_fallbacks(estimates, groups)


def report_text(diagnostics):
    lines = ["# Count-resampling dispersion diagnostics", "",
             "Per-case beta-binomial ρ (design D2 of `add-count-bootstrap-resampler`, "
             "[docs](../docs/count_resampling.md)) on the archived qualification cases, estimated from canonical "
             "inputs and each mode's frozen bundle-1 shared partition. No method output, truth or reference "
             "table is read. ρ is clamped to [1e-4, 0.1]; fallbacks pool within (collection, mode). "
             "The restricted D3 case is listed without its identifier and uses its v1 inputs.", "",
             "Generated by `python3 -I scripts/count_bootstrap.py rho-report`.", "",
             "| Case | Mode | Input policy | Collection | Informative pairs | Eligible observations | ρ | `rho_source` |",
             "| --- | --- | --- | --- | ---: | ---: | ---: | --- |"]
    for (case_id, mode), record in sorted(diagnostics.items()):
        label = "D3 (restricted case)" if case_id.startswith("D3-") else f"`{case_id}`"
        group = archived_collection(case_id)
        lines.append(f"| {label} | {mode} | {record['input_policy']} | {group} | {record['informative_pairs']} | "
                     f"{record['eligible_observations']} | {record['rho']:.3g} | {record['rho_source']} |")
    counts = {s: sum(r["rho_source"] == s for r in diagnostics.values()) for s in RHO_SOURCES}
    lines += ["", "Sources: " + ", ".join(f"{s} {n}" for s, n in counts.items()) + ".", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="action", required=True)
    report = subparsers.add_parser("rho-report")
    smoke = subparsers.add_parser("smoke")
    production = subparsers.add_parser("run")
    for command in (report, smoke, production):
        command.add_argument("--root", type=Path, default=ROOT)
    for command in (smoke, production):
        command.add_argument("--case", action="append", required=True)
    smoke.add_argument("--mode", choices=c.MODES, default="synthetic-oracle")
    smoke.add_argument("--replicates", type=int, default=3)
    production.add_argument("--mode", choices=c.MODES, default="estimated-pyclone-vi")
    args = parser.parse_args(argv)
    try:
        if args.action in ("smoke", "run"):
            import bootstrap_execution
            ledger = (bootstrap_execution.smoke(args.case, args.mode, args.replicates, root=args.root)
                      if args.action == "smoke" else bootstrap_execution.production(args.case, args.mode, root=args.root))
            print(f"wrote {ledger}")
            return 0
        text = report_text(rho_diagnostics(args.root))
    except (OSError, ValueError, KeyError) as exc:
        print(f"count-bootstrap {args.action} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    (args.root / REPORT).write_text(text)
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
