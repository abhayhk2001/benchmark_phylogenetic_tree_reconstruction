#!/usr/bin/env python3
"""Extract trusted pinned-tool archives inside their image, without host pickles.

  python3 /inputs/morris_extract.py pairtree input.npz /out/native.json
"""
from __future__ import annotations

import argparse
import io
import json
import math
from pathlib import Path
import sys
import zipfile


class ExtractionFailure(ValueError):
    def __init__(self, classification, message):
        super().__init__(message)
        self.classification = classification


def validate_native(native, tool):
    """Validate structure/data independently of optional uncertainty weights."""
    required = {"struct", "count", "llh", "prob", "clusters", "garbage"}
    if tool == "pairtree":
        required |= {"phi", "accept_rate"}
    if tool not in ("pairtree", "orchard") or not required.issubset(native):
        raise ExtractionFailure("invalid_output", "missing required native key or unknown tool")
    trees = native["struct"]
    if not isinstance(trees, list) or not trees:
        raise ExtractionFailure("no_valid_reconstruction", "no returned structures")
    clusters = native["clusters"]
    if not isinstance(clusters, list) or not clusters or any(not isinstance(c, list) or not c for c in clusters):
        raise ExtractionFailure("invalid_output", "invalid native clusters")
    variants = [v for cluster in clusters for v in cluster]
    if (any(not isinstance(v, str) for v in variants) or len(set(variants)) != len(variants)
            or not isinstance(native["garbage"], list)):
        raise ExtractionFailure("invalid_output", "invalid native variant assignments")
    for vector in trees:
        if not isinstance(vector, list) or len(vector) != len(clusters):
            raise ExtractionFailure("invalid_output", "parents vector length differs from cluster count")
        if any(type(p) is not int or not 0 <= p <= len(clusters) for p in vector):
            raise ExtractionFailure("invalid_output", "unknown or noninteger parent node")
        for start in range(1, len(vector) + 1):
            node, seen = start, set()
            while node != 0:
                if node in seen:
                    raise ExtractionFailure("invalid_output", "cycle in parents vector")
                seen.add(node)
                node = vector[node - 1]
    for field in ("count", "llh", "prob"):
        if not isinstance(native[field], list) or len(native[field]) != len(trees):
            raise ExtractionFailure("invalid_output", f"mismatched native {field} length")
    if any(type(n) is not int or n <= 0 for n in native["count"]):
        raise ExtractionFailure("invalid_output", "counts must be positive integers")
    if any(type(n) not in (int, float) or not math.isfinite(n) for n in native["llh"]):
        raise ExtractionFailure("invalid_output", "non-finite native log-likelihood")
    def finite_array(value):
        if isinstance(value, list):
            return bool(value) and all(finite_array(v) for v in value)
        return type(value) in (int, float) and math.isfinite(value)
    if tool == "pairtree":
        if (not isinstance(native["phi"], list) or len(native["phi"]) != len(trees)
                or not finite_array(native["phi"]) or not finite_array(native["accept_rate"])):
            raise ExtractionFailure("invalid_output", "non-finite or mismatched Pairtree phi/accept_rate")
        if any(len(phi) != len(clusters) + 1 for phi in native["phi"]):
            raise ExtractionFailure("invalid_output", "Pairtree phi node dimension differs")
    # Invalid weights must not discard an otherwise valid representative.
    if any(type(p) not in (int, float) or not math.isfinite(p) for p in native["prob"]):
        native["prob"] = [p if type(p) in (int, float) and math.isfinite(p) else None for p in native["prob"]]
        native["uncertainty_error"] = "non-finite native probability"
    return native


def extract(path, tool):
    import numpy as np
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        keys = sorted({name.rsplit(".", 1)[0] for name in names})
        fields = ("struct", "count", "llh", "prob", "clusters", "garbage", "phi", "accept_rate", "seed", "sampnames")
        native = {"tool": tool, "keys": keys}
        for field in fields:
            if field + ".json" in names:
                native[field] = json.loads(archive.read(field + ".json"))
            elif field + ".npy" in names:
                native[field] = np.load(io.BytesIO(archive.read(field + ".npy")), allow_pickle=False).tolist()
    return validate_native(native, tool)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=("pairtree", "orchard"))
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        result = extract(args.archive, args.tool)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        result = {"failure_class": getattr(exc, "classification", "invalid_output"), "failure_detail": str(exc)}
        args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
        print(f"native extraction failed: {result['failure_class']}", file=sys.stderr)
        return 1
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
