"""Run the public two-case example with the frozen qualification settings."""
import fcntl
import json
from pathlib import Path
import sys
import time

EXAMPLE = Path(__file__).resolve().parent
ROOT = EXAMPLE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bootstrap_execution as execution
import canonical
import consensus
import count_bootstrap
import evaluate
import figures
import input_policy_panel as panel
import load_cases
import replicate_runners as runners
import tables
from run_in_env import require_local_inputs

DETERMINISTIC = {"conipher", "fastbe"}


def run(settings, workspace, images):
    cases = settings["cases"]
    canonical_root = canonical.policy_root("canonical", "v2")
    staged = workspace / canonical_root
    require_local_inputs(workspace, [staged / case for case in cases])
    load_cases.main(["--cn-policy", "nearest_integer", "--output", str(staged),
                     *[arg for case in cases for arg in ("--case", case)]])
    conditions = {"example": settings, "panels": panel.source_hashes(ROOT), "caps": panel.CAPS}
    if images is not None:
        conditions["local_images"] = images
    settings_hash = execution.digest(conditions)
    expected_case_hashes = {(row["case_id"], row["mode"]): row["canonical_hashes"]
                            for row in panel.read_json(ROOT / panel.MANIFEST)["cases"]}
    checksums, deterministic_scores = {}, {}
    for case, mode in cases.items():
        relative = canonical_root / case
        hashes = panel.hashes(workspace / relative, panel.CASE_FILES)
        if hashes != expected_case_hashes[case, mode]:
            raise ValueError(f"canonical input hashes differ from the frozen archive for {case}")
        for name, checksum in hashes.items():
            require_local_inputs(ROOT, [ROOT / relative / name])
            runners.stage_input(workspace / relative / name, ROOT / relative / name)
            checksums[f"{case}/canonical/{name}"] = checksum

        reference = evaluate._panel_reference(case, root=ROOT)
        count_bootstrap.export_replicate(workspace, case, mode, root=ROOT)
        for tool in panel.TOOLS:
            result = runners.run_prepared(tool, case, mode, panel.PHASE, ROOT, workspace, images=images)
            if result["failure_class"]:
                raise ValueError(f"{case} {tool} failed: {result['failure_class']}")
            directory = ROOT / result["run_dir"]
            name = {"conipher": "default.tsv.gz", "phyclone": "map_pairs.tsv.gz"}.get(
                tool, "representative_pairs.tsv.gz")
            score = evaluate.score_pairs(directory / "pairs" / name, reference, outcome=result)
            execution.write_text(workspace / f"{case}-{tool}-score.json",
                                 json.dumps(score, sort_keys=True, allow_nan=False) + "\n")
            if tool in DETERMINISTIC:
                deterministic_scores[f"{case}/{tool}"] = score
                tree = runners.tree_outputs(ROOT, workspace, result["run_dir"], tool, case, mode, panel.PHASE)
                if tree is None:
                    raise ValueError(f"{case} {tool} is missing its validated tree")
                checksums[f"{case}/{tool}/tree"] = execution.digest(consensus.signature(tree[1]))
            print(f"{case} {tool}: scored", flush=True)

        ledger = execution.run_plan(ROOT, [case], mode, settings["replicates"], [settings["resampler"]],
                                    runners.SMOKE_PHASE, settings_hash, runners=runners.bindings(ROOT, images=images))
        outcomes = [json.loads(line) for line in ledger.read_text().splitlines()]
        expected = {(replicate, tool) for replicate in range(settings["replicates"]) for tool in panel.TOOLS}
        completed = {(row["replicate"], row["method"]) for row in outcomes if row["status"] == "validated"}
        if len(outcomes) != len(expected) or completed != expected:
            raise ValueError(f"incomplete replicate outcomes for {case}. See {ledger}")

    checksums["deterministic_scores.json"] = execution.digest(deterministic_scores)
    execution.write_text(workspace / "deterministic_scores.json", json.dumps(
        deterministic_scores, sort_keys=True, separators=(",", ":"), allow_nan=False))
    workflow = workspace / "workflow.json"
    execution.write_text(workflow, json.dumps({
        "workflow": ["Two archived cases", "Five methods", f'{settings["replicates"]} count replicates', "Pairwise scoring"],
        "support": {
            "native": "Summaries from individual inference tools",
            "resampling": "Same count draws for all five methods",
            "method_agreement": "One vote per method in the full benchmark",
        },
    }))
    figures.render(1, workflow, workspace / "workflow.svg")
    tables.main(["1", "--output", str(workspace / "algorithms.tsv")])
    execution.write_text(workspace / "checksums.json", json.dumps(checksums, sort_keys=True, indent=2) + "\n")
    if checksums != panel.read_json(EXAMPLE / "expected_checksums.json"):
        raise ValueError(f"deterministic outputs differ. See {workspace / 'checksums.json'}")
    print(f"Reproduction checks passed. Outputs: {workspace}", flush=True)


if __name__ == "__main__":
    start = time.monotonic()
    workspace = ROOT / "runs/reproduce-small"
    images = {tool: panel.read_json(ROOT / f"envs/{tool}/lock/image.json")["image_id"] for tool in panel.TOOLS}
    morris = panel.frozen_panel("pairtree", ROOT)["identity"]
    pins = {"fastbe": panel.frozen_panel("fastbe", ROOT)["identity"]["image_id"],
            **{tool: morris[tool]["image_id"] for tool in panel.TOOL_PANELS}}
    if any(images[tool] != image for tool, image in pins.items()):
        workspace /= execution.digest(images)
    else:
        images = None
    require_local_inputs(ROOT, [workspace])
    workspace.mkdir(parents=True, exist_ok=True)
    with (workspace / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run(panel.read_json(EXAMPLE / "settings.json"), workspace, images)
    print(f"Reproduction completed in {time.monotonic() - start:.0f} seconds.")
