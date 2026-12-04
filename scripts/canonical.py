"""Method-independent observations and mutation-pair relationships (stdlib only)."""
from __future__ import annotations

import csv
from contextlib import ExitStack
import gzip
import hashlib
import io
import itertools
import json
import math
from pathlib import Path

OBS_FIELDS = (
    "dataset", "case_id", "patient_id", "tumour_id", "mutation_id", "sample_id",
    "chrom", "position", "ref_allele", "alt_allele", "alt_counts", "ref_counts",
    "depth", "purity", "major_cn", "minor_cn", "normal_cn", "status",
    "eligibility_reasons", "provenance",
)
INPUT_FIELDS = ("mutation_id", "sample_id", "ref_counts", "alt_counts", "major_cn",
                "minor_cn", "normal_cn", "tumour_content", "chrom")
STATES = ("a_ancestor_b", "b_ancestor_a", "same_clone", "separate_branches")
REASONS = ("excluded", "lost_or_outlier", "run_failed")
ORACLE_TRUTH_NOISE = "oracle_truth_noise"
FULL_DATA_PARTITION_EXCLUSION = "not_in_full_data_partition"
SUBSET_MODES = ("common-cluster", "available-data")
RECOMMENDED_MODE = "recommended-workflow"
MODES = ("estimated-pyclone-vi", "synthetic-oracle", "archived-hgsoc-study",
         "clustervars-sensitivity", *SUBSET_MODES, RECOMMENDED_MODE)
INPUT_POLICIES = ("v1", "v2")


def policy_fields(policy):
    if policy == "v1":
        return {}
    if policy == "v2":
        return {"input_policy": "v2", "cn_policy": "nearest_integer", "estimator": "multiplicity_aware"}
    raise ValueError("unknown input policy")


def case_modes(metadata):
    """Early fresh D1 records predate the explicit modes on their case metadata."""
    if metadata.get("source") == "d1-grid":
        return metadata.get("preprocessing_modes", MODES[:2])
    return metadata["preprocessing_modes"]


def input_policy(artifact):
    """Read the policy, treating unlabelled frozen artifacts as v1."""
    field = artifact.get("field_provenance", {}).get("cn_policy", {}).get("rule")
    if field is not None:
        policies = {"exclude_fractional": "v1", "nearest_integer": "v2"}
        if field not in policies:
            raise ValueError("unknown canonical copy-number policy")
        if (artifact.get("input_policy", policies[field]) != policies[field]
                or artifact.get("cn_policy", field) != field):
            raise ValueError("input policy mismatch in canonical provenance")
        return policies[field]
    policy = artifact.get("input_policy", "v1")
    if any(artifact.get(key) != value for key, value in policy_fields(policy).items()):
        raise ValueError("input policy mismatch in artifact labels")
    if policy == "v1" and (artifact.get("cn_policy", "exclude_fractional") != "exclude_fractional"
            or artifact.get("estimator", "one_copy") not in ("one_copy", "one-mutant-copy-observed-frequency-v1")):
        raise ValueError("input policy mismatch in historical artifact labels")
    return policy


def require_policy(policy, *artifacts):
    if any(input_policy(artifact) != policy for artifact in artifacts):
        raise ValueError(f"input policy mismatch: expected {policy}")


def policy_root(kind, policy):
    if kind not in ("canonical", "derived") or policy not in INPUT_POLICIES:
        raise ValueError("unknown input policy or artifact kind")
    return Path("data") / (kind if policy == "v1" else f"{kind}-v2")


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def validate_case(metadata, observations):
    """Validate a complete selected-sample grid; never impute missing reads."""
    case_id = metadata["case_id"]
    mutations, samples = metadata["universe"]["mutations"], metadata["universe"]["samples"]
    if not mutations or not samples or len(set(mutations)) != len(mutations) or len(set(samples)) != len(samples):
        raise ValueError(f"{case_id}: empty or duplicate eligibility universe")
    mutations, samples = set(mutations), set(samples)
    provenance = metadata["field_provenance"]
    for field in OBS_FIELDS:
        if field != "provenance" and (field not in provenance or not provenance[field].get("source")
                                      or not provenance[field].get("rule")):
            raise ValueError(f"{case_id}: missing field provenance: {field}")
    seen = {}
    for row in observations:
        key = row.get("mutation_id"), row.get("sample_id")
        context = f"{case_id}/{key[0]}/{key[1]}"
        def fail(field, why):
            raise ValueError(f"{context}: {field}: {why}; source={row.get('provenance')}")
        for field in OBS_FIELDS:
            if field not in row:
                fail(field, "absent field")
        if key in seen:
            fail("key", f"duplicate; first source={seen[key]}")
        seen[key] = row["provenance"]
        if key[0] not in mutations or key[1] not in samples or row["case_id"] != case_id:
            fail("key", "outside fixed universe")
        if row["dataset"] != metadata["dataset"]:
            fail("dataset", "does not match metadata")
        if not isinstance(row["provenance"], dict) or not row["provenance"].get("source") or "row" not in row["provenance"]:
            fail("provenance", "source and source row required")
        if not isinstance(row["eligibility_reasons"], list):
            fail("eligibility_reasons", "must be a list")
        if row["status"] == "missing":
            if any(row[f] is not None for f in ("alt_counts", "ref_counts", "depth")):
                fail("status", "missing observations must have null counts and depth")
            if not row["eligibility_reasons"]:
                fail("eligibility_reasons", "missing evidence requires a reason")
        elif row["status"] == "measured":
            for field in ("alt_counts", "ref_counts", "depth"):
                if type(row[field]) is not int or row[field] < 0:
                    fail(field, "must be a nonnegative integer")
            if row["alt_counts"] + row["ref_counts"] != row["depth"]:
                fail("depth", "alt + ref differs from depth")
        else:
            fail("status", "must be measured or missing")
        purity = row["purity"]
        if purity is None:
            if "missing_purity" not in row["eligibility_reasons"]:
                fail("purity", "missing without missing_purity reason")
        elif type(purity) not in (int, float) or not math.isfinite(purity) or not 0 < purity <= 1:
            fail("purity", "must be in (0, 1]")
        for field in ("major_cn", "minor_cn", "normal_cn"):
            value = row[field]
            if value is None:
                if not {"missing_cn", "unsupported_cn"}.intersection(row["eligibility_reasons"]):
                    fail(field, "missing without CN reason")
            elif type(value) is not int or value < 0:
                fail(field, "must be a nonnegative integer")
        if row["major_cn"] is not None and row["minor_cn"] is not None and row["major_cn"] < row["minor_cn"]:
            fail("major_cn", "less than minor_cn")
        if not row["chrom"] or type(row["position"]) is not int or row["position"] < 0:
            fail("coordinates", "chromosome and nonnegative integer position required")
    if len(seen) != len(mutations) * len(samples):
        raise ValueError(f"{case_id}: incomplete sample coverage; explicit missing rows required")


def unique_join(matches, *, context):
    """Never choose an arbitrary segment or normalized identifier collision."""
    if len(matches) != 1:
        raise ValueError(f"{context}: ambiguous or absent join ({len(matches)} matches)")
    return matches[0]


def exclusions(observations):
    dropped = {}
    for row in observations:
        reasons = list(row["eligibility_reasons"])
        if row["status"] == "missing":
            reasons.append("missing_sample")
        if row["major_cn"] == 0:
            reasons.append("major_cn_zero")
        if row["depth"] == 0:
            reasons.append("zero_depth")
        if reasons:
            dropped.setdefault(row["mutation_id"], set()).update(reasons)
    return {m: {"stage": "preprocessing", "reasons": sorted(r)} for m, r in sorted(dropped.items())}


def partition_exclusions(observations, declared, mode):
    """Accept only observation exclusions plus explicitly labelled oracle noise."""
    baseline = exclusions(observations)
    known = {row["mutation_id"] for row in observations}
    if not isinstance(declared, dict) or set(declared) - known or set(baseline) - set(declared):
        raise ValueError("shared partition has unknown or missing exclusions")
    for mutation, value in declared.items():
        if not isinstance(value, dict) or value.get("stage") != "preprocessing" or not isinstance(value.get("reasons"), list):
            raise ValueError("malformed shared partition exclusion")
        reasons = value["reasons"]
        expected = baseline.get(mutation, {"reasons": []})["reasons"]
        if mode == "synthetic-oracle" and ORACLE_TRUTH_NOISE in reasons:
            expected = sorted(set(expected) | {ORACLE_TRUTH_NOISE})
        if mode == "common-cluster" and FULL_DATA_PARTITION_EXCLUSION in reasons:
            expected = sorted(set(expected) | {FULL_DATA_PARTITION_EXCLUSION})
        if not reasons or reasons != expected:
            raise ValueError("shared partition exclusion differs from declared mode policy")
    return declared


def input_bytes(metadata, observations):
    """Explicit allowlist shared by estimated clustering and PhyClone exports."""
    validate_case(metadata, observations)
    dropped = exclusions(observations)
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=INPUT_FIELDS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in sorted(observations, key=lambda r: (r["mutation_id"], r["sample_id"])):
        if row["mutation_id"] not in dropped:
            writer.writerow({f: row["purity"] if f == "tumour_content" else row[f] for f in INPUT_FIELDS})
    return output.getvalue().encode()


def write_case(directory, metadata, observations, evaluation=None):
    validate_case(metadata, observations)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")
    with (directory / "observations.jsonl").open("w") as f:
        for row in sorted(observations, key=lambda r: (r["mutation_id"], r["sample_id"])):
            f.write(json.dumps({k: row[k] for k in OBS_FIELDS}, separators=(",", ":")) + "\n")
    if evaluation is not None:
        (directory / "evaluation").mkdir(exist_ok=True)
        (directory / "evaluation/evaluation.json").write_text(json.dumps(evaluation) + "\n")


def read_case(directory):
    directory = Path(directory)
    metadata = json.loads((directory / "metadata.json").read_text())
    with (directory / "observations.jsonl").open() as f:
        observations = [json.loads(line) for line in f]
    validate_case(metadata, observations)
    return metadata, observations


def validate_tree(tree):
    parents, assignments, root = tree["parents"], tree["assignments"], tree["root"]
    if root in parents or root == "-1":
        raise ValueError("artificial root must have no parent and differ from outlier -1")
    nodes = set(parents) | {root}
    if any(p not in nodes for p in parents.values()):
        raise ValueError("unknown parent")
    ancestors = {root: set()}
    for node in parents:
        trail, current = set(), node
        while current != root:
            if current in trail:
                raise ValueError("cycle in tree")
            trail.add(current)
            current = parents[current]
        ancestors[node] = trail - {node}
    if any(n == root or (n != "-1" and n not in nodes) for n in assignments.values()):
        raise ValueError("mutation assigned to artificial root or unknown node")
    return ancestors


def pair_rows(universe, trees, *, clusters, excluded, run_id, mode, identity, denominator=None,
              normalization="unconditional_sample_counts"):
    """Trees have integer sample counts; absent ensemble mass stays unresolved."""
    for tree in trees:
        if type(tree["count"]) is not int or tree["count"] <= 0:
            raise ValueError("sample counts must be positive integers")
    total = sum(t["count"] for t in trees)
    denominator = total if denominator is None else denominator
    if denominator <= 0 or denominator < total:
        raise ValueError("invalid ensemble denominator")
    yield from _pair_rows(universe, trees, clusters=clusters, excluded=excluded, run_id=run_id,
        mode=mode, identity=identity, denominator=denominator, total=total,
        normalization=normalization, mass_field="count")


def weighted_pair_rows(universe, trees, *, clusters, excluded, run_id, mode, identity,
                       normalization=None):
    """Normalized native tree weights, distinct from integer sample counts."""
    weights = [tree["weight"] for tree in trees]
    if (not weights or any(type(w) not in (int, float) or not math.isfinite(w) or not 0 <= w <= 1 + 1e-9 for w in weights)
            or not math.isclose(math.fsum(weights), 1.0, rel_tol=0, abs_tol=1e-9)):
        raise ValueError("tree weights must be finite, nonnegative and sum to one")
    # Divide by the accepted total to remove floating-point normalization drift.
    total = sum(weights)
    yield from _pair_rows(universe, trees, clusters=clusters, excluded=excluded, run_id=run_id,
        mode=mode, identity=identity, denominator=total, total=total,
        normalization=normalization, mass_field="weight")


def _pair_rows(universe, trees, *, clusters, excluded, run_id, mode, identity,
               denominator, total, normalization, mass_field):
    if mode not in MODES:
        raise ValueError(f"unknown preprocessing mode: {mode}")
    if not isinstance(normalization, str) or not normalization:
        raise ValueError("pair-table normalization must be named")
    universe = sorted(universe)
    if len(universe) != len(set(universe)):
        raise ValueError("duplicate mutation in universe")
    prepared = []
    for tree in trees:
        if set(tree["assignments"]) - set(universe):
            raise ValueError("unknown mutations in tree")
        prepared.append((tree, validate_tree(tree)))
    signatures, signature_ids = {}, {}
    for mutation in universe:
        signature = tuple(tree["assignments"].get(mutation) for tree, _ in prepared)
        signatures[mutation] = signature_ids.setdefault(signature, len(signature_ids))
    templates = {}
    for a, b in itertools.combinations(universe, 2):
        key = (signatures[a], signatures[b], a in excluded, b in excluded)
        if key not in templates:
            mass = {s: 0 for s in (*STATES, *REASONS)}
            if a in excluded or b in excluded:
                mass["excluded"] = denominator
            else:
                mass["run_failed"] = denominator - total
                for tree, ancestors in prepared:
                    x, y = tree["assignments"].get(a), tree["assignments"].get(b)
                    if x is None or y is None:
                        state = "excluded"
                    elif "-1" in (x, y):
                        state = "lost_or_outlier"
                    elif x == y:
                        state = "same_clone"
                    elif x in ancestors[y]:
                        state = "a_ancestor_b"
                    elif y in ancestors[x]:
                        state = "b_ancestor_a"
                    else:
                        state = "separate_branches"
                    mass[state] += tree[mass_field]
            unresolved = sum(mass[r] for r in REASONS)
            if mass_field == "weight":
                # Naive bucket addition can exceed the accurately summed total by roundoff.
                mass = {state: min(value, denominator) for state, value in mass.items()}
                unresolved = min(unresolved, denominator)
            templates[key] = {**{s: mass[s] / denominator for s in STATES},
                "unresolved": unresolved / denominator,
                **{f"unresolved_{r}": mass[r] / denominator for r in REASONS},
                "unresolved_reason": ";".join(r for r in REASONS if mass[r]),
                "run_id": run_id, "preprocessing_mode": mode, "identity": identity,
                "denominator": denominator, "normalization": normalization}
        yield {"mutation_a": a, "mutation_b": b, **templates[key],
               "cluster_forced": a in clusters and b in clusters and clusters[a] == clusters[b]}



def write_pairs(path, rows, *, deterministic=False, input_policy="v1", artifacts=()):
    if input_policy not in INPUT_POLICIES:
        raise ValueError("unknown input policy")
    require_policy(input_policy, *artifacts)
    path = Path(path)
    opener = gzip.open if path.suffix == ".gz" else open
    count, resolved, forced, forced_resolved, inferred_retained = 0, 0.0, 0, 0.0, 0
    compression = {"compresslevel": 1} if path.suffix == ".gz" else {}
    validated_masses = set()
    with ExitStack() as stack:
        if deterministic and path.suffix == ".gz":
            raw = stack.enter_context(path.open("wb"))
            compressed = stack.enter_context(gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, **compression))
            f = stack.enter_context(io.TextIOWrapper(compressed, newline=""))
        else:
            f = stack.enter_context(opener(path, "wt", newline="", **compression))
        writer = None
        for row in rows:
            if row.get("input_policy", input_policy) != input_policy:
                raise ValueError("input policy mismatch in pair rows")
            if input_policy == "v2":
                row = {**row, "input_policy": input_policy}
            supports = tuple(row[s] for s in STATES) + (row["unresolved"],)
            reason_mass = tuple(row[f"unresolved_{r}"] for r in REASONS)
            mass_key = (*supports, *reason_mass, row["unresolved_reason"])
            if mass_key not in validated_masses:
                if any(not math.isfinite(p) or not 0 <= p <= 1 for p in supports) or not math.isclose(sum(supports), 1, abs_tol=1e-9):
                    raise ValueError("pair-table mass does not sum to one")
                if (any(not math.isfinite(p) or not 0 <= p <= 1 for p in reason_mass)
                        or not math.isclose(sum(reason_mass), row["unresolved"], abs_tol=1e-9)
                        or row["unresolved_reason"] != ";".join(r for r, p in zip(REASONS, reason_mass) if p)):
                    raise ValueError("unresolved mass lacks a reason")
                validated_masses.add(mass_key)
            if writer is None:
                writer = csv.DictWriter(f, fieldnames=list(row), delimiter="\t", lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            count += 1
            resolved += 1 - row["unresolved"]
            if row["cluster_forced"]:
                forced += 1
                forced_resolved += 1 - row["unresolved"]
            elif row["unresolved_excluded"] < 1:
                inferred_retained += 1
    return {"pairs": count, "resolved_coverage": resolved / count if count else None,
            "cluster_forced_pairs": forced, "inferred_pairs": count - forced,
            "cluster_forced_coverage": forced_resolved / forced if forced else None,
            "inferred_coverage": (resolved - forced_resolved) / (count - forced) if count != forced else None,
            "inferred_denominator_zero": count == forced,
            "inferred_retained_pairs": inferred_retained,
            "inferred_retained_denominator_zero": inferred_retained == 0,
            **policy_fields(input_policy)}
