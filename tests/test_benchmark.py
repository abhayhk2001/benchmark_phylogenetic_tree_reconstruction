from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from test_main_settings import pending_fixture
from test_replicate_runners import fixture_case

import benchmark as bench
import canonical as c
import evaluation_panels as panels
import main_settings
import robustness_plan
from recommended_workflow import WORKFLOWS
from run_conipher import CaseFailure

CASE = "D1-d1g-pearsim-anchor-00"


def locked_fixture(root):
    manifest = {"sources": {}, "panels": {
        "primary_grid": {"families": {"pearsim": {"anchor": [CASE]}}},
        "uncertainty": {"families": {"pearsim": {"tumours": [CASE]}}, "d2": {}}}}
    manifest["panel_sha256"] = panels.panel_hash(manifest)
    (root / panels.MANIFEST).write_text(json.dumps(manifest))


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        pending_fixture(self.root)
        locked_fixture(self.root)
        main_settings.freeze(self.root)
        fixture_case(self.root, CASE)
        self.inputs = {"shared": "fixture"}

    def test_main_plan_bundles_and_cli_outcome_accounting(self):
        jobs = bench.build_plan(self.root, "primary_grid")
        self.assertEqual(Counter(job["tool"] for job in jobs),
                         {"fastbe": 1, "orchard": 5, "pairtree": 5, "phyclone": 5, "conipher": 5})
        self.assertEqual({job["bundle"] for job in jobs if job["tool"] == "pairtree"}, set(range(1, 6)))
        path = bench.write_plan(self.root, jobs)
        self.assertEqual(bench.status(self.root, path)["completed"], 0)
        with mock.patch.object(bench.rr, "declaration", return_value=self.inputs), \
                mock.patch.object(bench.cb, "export_replicate"), \
                mock.patch.object(bench, "run_tool", side_effect=self.fixture_runner):
            result = bench.run(self.root, path)
        self.assertEqual(result, {"planned": 21, "completed": 21, "validated": 20,
                                  "failed": 1, "failure_classes": {"timeout": 1}})

    def run_fixture(self, root, destination, jobs, runner=None):
        if runner is None:
            runner = self.fixture_runner
        return bench.run_group(root, destination, jobs, runner=runner, prepare=lambda *_: None)

    def fixture_runner(self, root, job):
        if job["tool"] == "conipher" and job["bundle"] == 3:
            raise CaseFailure("timeout", "forced failure")
        destination = root / "runs" / job["run_id"]
        destination.mkdir()
        result = {"run_id": job["run_id"], "failure_class": None, "execution_records": []}
        main_settings.capture(result, root, job["settings_sha256"])
        (destination / "result.json").write_text(json.dumps(result))
        return result

    def test_interrupted_plan_retains_partial_and_reuses_completed(self):
        jobs = bench.build_plan(self.root, "primary_grid", tools=("fastbe",))
        path = bench.write_plan(self.root, jobs)
        outcomes = path.parent / "outcomes"
        outcomes.mkdir()
        partial = self.root / "runs" / f"{jobs[0]['run_id']}-inference"
        partial.mkdir()
        (partial / "interrupted.txt").write_text("retained")
        stub = mock.Mock(side_effect=self.fixture_runner)
        with mock.patch.object(bench.rr, "declaration", return_value=self.inputs):
            first = self.run_fixture(self.root, outcomes, jobs, stub)
            self.assertEqual(self.run_fixture(self.root, outcomes, jobs, stub), first)
        self.assertEqual(stub.call_count, 1)
        self.assertFalse(partial.exists())
        retained, = (self.root / "runs/main/retained").rglob("interrupted.txt")
        self.assertEqual(retained.read_text(), "retained")

    def test_capture_keeps_native_archive_and_trace_hashes(self):
        directory = self.root / "runs/example-inference"
        out = directory / "out"
        out.mkdir(parents=True)
        files = ("trace.h5", "results.npz")
        for name in files:
            (out / name).write_bytes(name.encode())
        execution = directory / "execution.json"
        execution.write_text(json.dumps({"artifacts": files}))
        result = {"execution_records": [str(execution.relative_to(self.root))]}
        main_settings.capture(result, self.root, "fixture")
        self.assertEqual(result["native_artifact_sha256"],
                         {str((out / name).relative_to(self.root)): c.sha256(out / name) for name in files})

    def test_robustness_plan_uses_separate_settings_and_run_ids(self):
        plan = {"schema_version": 1, "decision_date": "2026-12-03", "cases": [CASE], "effort_multiples": [1, 3],
                "cpu_hour_budgets": [0.05, 0.10], "purity_levels": [0.07], "cn_probabilities": [0.13],
                "workflows": {tool: {"clusterer": workflow, "source": "upstream README fixture"}
                              for tool, workflow in WORKFLOWS.items()}}
        plan["plan_sha256"] = bench.storage.digest(plan)
        path = self.root / robustness_plan.MANIFEST
        path.write_text(json.dumps(plan))
        source = bench.ipp.frozen_panel
        with mock.patch.object(bench.ipp, "frozen_panel", side_effect=lambda tool, _: source(tool, bench.ROOT)):
            efforts = bench.build_plan(self.root, "uncertainty", mode="synthetic-oracle", experiment="effort")
            budgets = bench.build_plan(self.root, "uncertainty", mode="synthetic-oracle", experiment="budget")
            bench.validate_plan(self.root, efforts)
            bench.validate_plan(self.root, budgets)
        runs = efforts + budgets
        self.assertEqual(len({job["run_id"] for job in runs}), len(runs))
        for jobs in (efforts, budgets):
            self.assertEqual(Counter(job["tool"] for job in jobs),
                             {"fastbe": 1, "phyclone": 10, "pairtree": 10, "orchard": 10, "conipher": 10})
        baseline = main_settings.require(self.root)
        for jobs in (efforts, budgets):
            pairtree = [job for job in jobs if job["tool"] == "pairtree" and job["bundle"] == 1]
            configured = []
            for job in pairtree:
                panel = source("pairtree", bench.ROOT)
                panel.update(input_policy="v2", settings_sha256=job["settings_sha256"],
                             robustness_variant=job["robustness_variant"])
                panel, actual = main_settings.admit("pairtree", panel, job, self.root)
                configured.append((actual["settings"]["trees_per_chain"], panel["budget"]["pairtree"]["main_inference_seconds"]))
            self.assertNotEqual(configured[0], configured[1])
        self.assertEqual(main_settings.require(self.root), baseline)
        path.write_text(json.dumps({**plan, "effort_multiples": [1, 4]}))
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            robustness_plan.require(self.root)
