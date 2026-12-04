#!/usr/bin/env python3
"""Index the benchmark's current manifests and software locks by SHA-256."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from biopsy_subsets import SUBSETS
from bootstrap_execution import write_text
from canonical import sha256
from release_guard import verify

ROOT = Path(__file__).resolve().parents[1]
INDEX = Path("manifests/release_index.json")
PENDING = ("manifests/analysis_plan.json", "manifests/d3_panel.json", "manifests/evaluation_panels.json",
           "manifests/robustness_plan.json")


def build(root):
    root = Path(root).resolve()
    files = [root / "requirements-host.txt", root / "envs/pins.json"]
    files.extend((root / "examples/reproduce_small").glob("*.json"))
    files.extend(p for p in (root / "manifests").glob("*.json") if p != root / INDEX)
    files.extend((root / "envs").glob("*/lock/*"))
    files.extend(p for p in (root / SUBSETS).glob("*.json") if re.fullmatch(r"[a-f0-9]{64}\.json", p.name))
    result = {}
    for file in sorted(files):
        if file.is_symlink() or not file.resolve().is_relative_to(root) or not file.is_file():
            raise ValueError("index requires regular manifest files inside the repository")
        relative = str(file.relative_to(root))
        result[relative] = sha256(file)
    pending = [path for path in PENDING if path not in result]
    index = {"schema_version": 1, "files": result, "pending_locks": pending}
    verify(index)
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("write", "check"))
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        index = build(args.root)
        path = args.root / INDEX
        if args.action == "write":
            write_text(path, json.dumps(index, indent=2, sort_keys=True) + "\n")
        elif json.loads(path.read_text()) != index:
            raise ValueError("release index lists changed, missing, or new manifests")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"release index {args.action} OK ({len(index['files'])} files)")


if __name__ == "__main__":
    main()
