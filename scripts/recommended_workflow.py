#!/usr/bin/env python3
"""Exercise method-specific preprocessing on an archived qualification case."""
import argparse
import fcntl
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootstrap_execution as execution
import canonical as c
import conipher_adapter
import count_bootstrap as cb
import input_policy_panel as ipp
from replicate_runners import run_prepared, stage_bytes, stage_input
from run_in_env import require_local_inputs

WORKFLOWS = {
    "conipher": "conipher",
    "phyclone": "estimated-pyclone-vi",
    "fastbe": "estimated-pyclone-vi",
    "pairtree": "clustervars-sensitivity",
    "orchard": "clustervars-sensitivity",
}


def smoke(case_id, root=ipp.ROOT):
    root = Path(root).resolve()
    entries, _ = ipp.catalog(root)
    if case_id not in entries:
        raise ValueError("recommended-workflow smoke requires an archived qualification case")
    relative = c.policy_root("canonical", "v2") / case_id
    source = root / relative
    require_local_inputs(root, [source])
    hashes = cb.case_hashes(source)
    identity = {"inputs": hashes, "workflows": WORKFLOWS, "panels": ipp.source_hashes(root), "caps": ipp.CAPS}
    workspace = root / "runs/recommended-workflow" / execution.digest(identity)
    require_local_inputs(root / "runs", [workspace])
    workspace.mkdir(parents=True, exist_ok=True)
    outcomes = []
    with (workspace / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for clusterer in dict.fromkeys(WORKFLOWS.values()):
            tools = [tool for tool, workflow in WORKFLOWS.items() if workflow == clusterer]
            target = workspace / clusterer
            case = target / relative
            metadata = {**ipp.read_json(source / "metadata.json"), "preprocessing_modes": [c.RECOMMENDED_MODE],
                        "recommended_clusterer": clusterer, "parent_input_hashes": hashes}
            try:
                stage_bytes((json.dumps(metadata, indent=2) + "\n").encode(), case / "metadata.json")
                stage_input(source / "observations.jsonl", case / "observations.jsonl")
                if clusterer == "conipher":
                    conipher_adapter.prepare_integrated(case, target)
                else:
                    cb.export_replicate(target, case_id, c.RECOMMENDED_MODE, root=root, tools=tools)
            except (OSError, KeyError, ValueError) as exc:
                for tool in tools:
                    outcomes.append({"tool": tool, "clusterer": clusterer, "failure_class": "preprocessing_failure",
                                     "failure_detail": str(exc)})
                continue
            for tool in tools:
                try:
                    result = run_prepared(tool, case_id, c.RECOMMENDED_MODE, ipp.PHASE, root, target)
                except (OSError, KeyError, ValueError) as exc:
                    result = {"failure_class": getattr(exc, "classification", "preprocessing_failure"),
                              "failure_detail": str(exc)}
                outcomes.append({**result, "tool": tool, "clusterer": clusterer})
        ledger = workspace / "outcomes.json"
        execution.write_text(ledger, json.dumps(outcomes, indent=2, allow_nan=False) + "\n")
    return ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True)
    args = parser.parse_args()
    try:
        ledger = smoke(args.case)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    outcomes = ipp.read_json(ledger)
    print(dict(Counter(row["failure_class"] or "validated" for row in outcomes)), ledger)
    return int(any(row["failure_class"] for row in outcomes))


if __name__ == "__main__":
    sys.exit(main())
