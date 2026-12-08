#!/usr/bin/env python3
"""Account for the five methods on both fresh D1 anchor slots without scoring."""
import argparse
from collections import Counter
import fcntl
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootstrap_execution as execution
import canonical as c
import count_bootstrap as cb
import d1_grid as grid
import evaluation_panels as panels
import input_policy_panel as ipp
import replicate_runners as runners
from run_in_env import require_local_inputs

MODES = ("estimated-pyclone-vi", "synthetic-oracle")
CANONICAL = c.policy_root("canonical", "v2")


def smoke(root):
    root = Path(root).resolve()
    lock = panels.load_lock(root, "primary_grid")
    locked_cases = panels.listed(lock, "primary_grid")
    manifest = grid.read(root / grid.MANIFEST)
    cases = [grid.case_id(grid.tumour_id(family, "anchor", 0)) for family in grid.FAMILIES]
    inputs = {}
    for case in cases:
        if case not in locked_cases:
            raise ValueError(f"{case} is missing from the locked primary grid")
        source = root / CANONICAL / case
        require_local_inputs(root, [source / name for name in ipp.CASE_FILES])
        metadata = ipp.read_json(source / "metadata.json")
        c.require_policy("v2", metadata)
        if (metadata["case_id"] != case or metadata["grid_manifest_sha256"] != manifest["declaration_sha256"]
                or not set(MODES).issubset(c.case_modes(metadata))):
            raise ValueError(f"{case} lacks the declared fresh grid inputs or modes")
        inputs[case] = ipp.hashes(source, ipp.CASE_FILES)

    identity = {"inputs": inputs, "panel_sha256": lock["panel_sha256"], "caps": ipp.CAPS}
    workspace = root / "runs/grid-smoke" / execution.digest(identity)
    require_local_inputs(root, [workspace])
    workspace.mkdir(parents=True, exist_ok=True)
    outcomes = []
    with (workspace / ".lock").open("a") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        for case, mode in product(cases, MODES):
            target = workspace / case / mode
            preparation_failure = None
            try:
                files = ipp.CASE_FILES if mode == "synthetic-oracle" else ipp.CASE_FILES[:2]
                for name in files:
                    relative = CANONICAL / case / name
                    require_local_inputs(workspace, [target / relative])
                    runners.stage_input(root / relative, target / relative)
                cb.export_replicate(target, case, mode, root=root)
            except Exception as exc:
                preparation_failure = exc
            for tool in cb.EXPORT_TOOLS:
                row = {"case_id": case, "mode": mode, "method": tool}
                failure = preparation_failure
                if failure is None:
                    try:
                        result = runners.run_prepared(tool, case, mode, ipp.PHASE, root, target)
                        row.update(run_dir=result["run_dir"], failure_class=result["failure_class"])
                    except Exception as exc:
                        failure = exc
                if failure is not None:
                    classification = getattr(failure, "classification", None) or getattr(failure, "failure_class", None)
                    row.update(failure_class=classification or "preprocessing_failure", failure_detail=str(failure)[:500])
                row["status"] = row["failure_class"] or "validated"
                outcomes.append(row)
        ledger = workspace / "outcomes.jsonl"
        execution.write_text(ledger, "".join(json.dumps(row, sort_keys=True) + "\n" for row in outcomes))
    return ledger, dict(sorted(Counter(row["status"] for row in outcomes).items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=grid.ROOT)
    try:
        ledger, counts = smoke(parser.parse_args().root)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(f"{sum(counts.values())} outcomes: {counts} -> {ledger}")


if __name__ == "__main__":
    main()
