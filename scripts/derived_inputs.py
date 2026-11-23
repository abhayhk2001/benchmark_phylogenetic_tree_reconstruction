#!/usr/bin/env python3
"""Deterministic observation-only frequency inputs under one mutant copy.

  python3 -I scripts/derived_inputs.py --case PANEL_ID
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonical as c

ROOT = Path(__file__).resolve().parent.parent
INPUT_FIELDS = ("mutation_id", "sample_id", "status", "alt_counts", "ref_counts",
                "depth", "purity", "major_cn", "minor_cn", "normal_cn")
OUTPUT_FIELDS = ("mutation_id", "sample_id", "mut_copy", "ccf_obs", "ccf_phylo",
                 "clipped", "reason")
ESTIMATOR = "one-mutant-copy-observed-frequency-v1"


def estimate(observation):
    """Return frequencies or an explicit unsupported reason; never infer multiplicity."""
    row = observation
    reason = None
    if row["status"] == "missing":
        reason = "missing_sample"
    elif row["status"] != "measured":
        raise ValueError("observation status must be measured or missing")
    else:
        if any(type(row[f]) is not int or row[f] < 0 for f in ("alt_counts", "ref_counts", "depth")):
            raise ValueError("read counts and depth must be nonnegative integers")
        if row["alt_counts"] + row["ref_counts"] != row["depth"]:
            raise ValueError("alternate + reference counts must equal depth")
        if row["depth"] == 0:
            reason = "zero_depth"
        elif row["purity"] is None:
            reason = "missing_purity"
        elif (type(row["purity"]) not in (int, float) or not math.isfinite(row["purity"])
              or not 0 < row["purity"] <= 1):
            raise ValueError("purity must be finite and in (0, 1]")
        elif (any(type(row[f]) is not int or row[f] < 0 for f in ("major_cn", "minor_cn", "normal_cn"))
              or row["major_cn"] < row["minor_cn"]):
            reason = "unsupported_cn"
        elif row["major_cn"] + row["minor_cn"] == 0:
            reason = "zero_total_cn"
    if reason:
        return {"mut_copy": None, "ccf_obs": None, "ccf_phylo": None, "clipped": False, "reason": reason}
    purity = row["purity"]
    mut_copy = (row["alt_counts"] / row["depth"]
                * (purity * (row["major_cn"] + row["minor_cn"])
                   + (1 - purity) * row["normal_cn"]) / purity)
    if not math.isfinite(mut_copy):
        raise ValueError("derived mutation copy number is not finite")
    return {"mut_copy": mut_copy, "ccf_obs": min(1.0, mut_copy), "ccf_phylo": min(1.0, mut_copy),
            "clipped": mut_copy > 1, "reason": None}


def omega(observation):
    """One-copy variant read probability, with the estimator's eligibility rules."""
    result = estimate(observation)
    if result["reason"]:
        return {"omega": None, "reason": result["reason"]}
    purity = observation["purity"]
    value = purity / (purity * (observation["major_cn"] + observation["minor_cn"])
                      + (1 - purity) * observation["normal_cn"])
    return {"omega": value, "reason": None}


def prepare(case_dir, *, output=None, root=ROOT):
    """Write a hashed artifact apart from canonical records; reuse only identical bytes."""
    metadata, observations = c.read_case(case_dir)
    observations = sorted(observations, key=lambda row: (row["mutation_id"], row["sample_id"]))
    inputs = [{field: row[field] for field in INPUT_FIELDS} for row in observations]
    rows = [{"mutation_id": row["mutation_id"], "sample_id": row["sample_id"], **estimate(row)}
            for row in inputs]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=OUTPUT_FIELDS, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    payload = buffer.getvalue().encode()
    estimator_inputs = {"case_id": metadata["case_id"], "universe": metadata["universe"], "observations": inputs}
    artifact = {"schema_version": 1, "case_id": metadata["case_id"], "estimator": ESTIMATOR,
        "assumption": "one mutant copy per affected cancer cell; no multiplicity inference",
        "formula": "VAF * (purity * (major_cn + minor_cn) + (1 - purity) * normal_cn) / purity",
        "input_fields": list(INPUT_FIELDS), "selected_samples": metadata["universe"]["samples"],
        "input_sha256": hashlib.sha256(json.dumps(estimator_inputs, sort_keys=True, separators=(",", ":"),
                                                allow_nan=False).encode()).hexdigest(),
        "observation_count": len(rows), "estimated_observations": sum(row["reason"] is None for row in rows),
        "unsupported_observations": sum(row["reason"] is not None for row in rows),
        "unsupported_by_reason": dict(sorted(Counter(row["reason"] for row in rows if row["reason"]).items())),
        "clipped_observations": sum(row["clipped"] for row in rows),
        "files": {"frequencies.tsv": {"sha256": hashlib.sha256(payload).hexdigest()}}}
    files = {"frequencies.tsv": payload,
             "artifact.json": (json.dumps(artifact, indent=2, allow_nan=False) + "\n").encode()}
    output = Path(output) if output is not None else root / "data/derived" / metadata["case_id"] / "frequency-inputs"
    if output.exists():
        if any(not (output / name).is_file() or (output / name).read_bytes() != data for name, data in files.items()):
            raise ValueError("derived frequency artifact differs; retain it rather than overwrite")
        return output
    output.mkdir(parents=True)
    for name, data in files.items():
        (output / name).write_bytes(data)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    args = parser.parse_args(argv)
    try:
        output = prepare(ROOT / "data/canonical" / args.case)
    except (ValueError, OSError, KeyError) as exc:
        print(f"frequency estimation failed: {type(exc).__name__}; inspect local canonical/artifact files", file=sys.stderr)
        return 1
    print(f"prepared {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
