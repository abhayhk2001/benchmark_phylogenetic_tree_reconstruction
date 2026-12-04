"""Apply seeded purity or segment-level copy-number perturbations to canonical inputs."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import canonical as c
from bootstrap_execution import digest, valid_case_id
from count_bootstrap import case_hashes
from run_in_env import require_local_inputs

NAMESPACE = "robustness-perturb"


def seed(case_id, kind, level, replicate):
    if not valid_case_id(case_id) or type(replicate) is not int or replicate < 0:
        raise ValueError("invalid case or perturbation replicate")
    key = f"{NAMESPACE}|{case_id}|{kind}|{float(level):.17g}|{replicate}"
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2**63


def perturb(observations, *, case_id, kind, level, replicate=0, segments=None):
    """Use one sign per biopsy for purity and one event per declared CN segment."""
    if type(level) not in (float, int) or not math.isfinite(level) or not 0 < level < 1:
        raise ValueError("perturbation level must be strictly between zero and one")
    if kind not in ("purity", "copy_number"):
        raise ValueError("unknown perturbation kind")
    if any(row["case_id"] != case_id for row in observations):
        raise ValueError("observations must belong to one canonical case")
    draw_seed = seed(case_id, kind, level, replicate)
    rng = np.random.default_rng(draw_seed)
    if kind == "purity":
        original = {}
        for row in observations:
            value, sample = row["purity"], row["sample_id"]
            if value is not None and (not 0 < value <= 1 or original.setdefault(sample, value) != value):
                raise ValueError("purity is not uniquely defined per biopsy")
        perturbed = {sample: min(1.0, original[sample] * (1 + int(rng.choice((-1, 1))) * level))
                     for sample in sorted(original)}
        rows = [{**row, "purity": perturbed[row["sample_id"]]} if row["purity"] is not None else dict(row)
                for row in observations]
        changes = sum(value != perturbed[sample] for sample, value in original.items())
    else:
        if segments is None:
            raise ValueError("copy-number perturbations require observation-to-segment assignments")
        original, assignment = {}, {}
        for row in observations:
            major, minor = row["major_cn"], row["minor_cn"]
            if major is None or minor is None or major == 0:
                continue
            key = row["mutation_id"], row["sample_id"]
            segment = segments.get(key)
            if row["status"] == "missing" and segment is None:
                continue
            if not isinstance(segment, str) or not segment:
                raise ValueError("an eligible observation has no declared copy-number segment")
            group = row["sample_id"], row["chrom"], segment
            if original.setdefault(group, (major, minor)) != (major, minor):
                raise ValueError("copy number differs within a declared segment")
            assignment[key] = group
        perturbed = {}
        for group, (major, minor) in sorted(original.items()):
            shift = int(rng.choice((-1, 1))) if rng.random() < level else 0
            perturbed[group] = max(1, minor, major + shift)
        rows = []
        for row in observations:
            key = row["mutation_id"], row["sample_id"]
            group = assignment.get(key)
            rows.append({**row, "major_cn": perturbed[group]} if group is not None else dict(row))
        changes = sum(major != perturbed[group] for group, (major, _) in original.items())
    return rows, {"kind": kind, "level": level, "replicate": replicate, "seed": draw_seed,
                  "eligible_units": len(original), "changed_units": changes}


def write_variant(parent, *, root, kind, level, replicate=0, segments=None):
    root, parent = Path(root).resolve(), Path(parent).resolve()
    require_local_inputs(root / "data", [parent])
    metadata, observations = c.read_case(parent)
    c.require_policy("v2", metadata)
    rows, provenance = perturb(observations, case_id=metadata["case_id"], kind=kind, level=level,
                               replicate=replicate, segments=segments)
    truth = parent / "evaluation/evaluation.json"
    if not truth.is_file():
        raise ValueError("robustness variant requires the original evaluation records")
    provenance.update(parent_case_id=metadata["case_id"], parent_hashes=case_hashes(parent),
                      evaluation_sha256=c.sha256(truth))
    if kind == "copy_number":
        provenance["segment_map_sha256"] = digest(sorted((list(key), value) for key, value in segments.items()))
    target = root / "data/robustness-perturb" / digest(provenance) / c.policy_root("canonical", "v2") / metadata["case_id"]
    require_local_inputs(root / "data", [target])
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as staging:
        variant = Path(staging) / target.name
        c.write_case(variant, {**metadata, "robustness_perturbation": provenance}, rows)
        (variant / "evaluation").mkdir()
        (variant / "evaluation/evaluation.json").write_bytes(truth.read_bytes())
        if target.exists():
            if (case_hashes(target) != case_hashes(variant)
                    or c.sha256(target / "evaluation/evaluation.json") != provenance["evaluation_sha256"]):
                raise ValueError("existing perturbation differs from its declared inputs")
        else:
            variant.rename(target)
    return target
