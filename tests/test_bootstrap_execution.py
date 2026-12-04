import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from test_replicate_runners import ENTRY, MODE, fixture_case

import bootstrap_execution as execution
import consensus
import count_bootstrap as cb
import evaluate


class BootstrapExecutionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.cases = ("tiny", "second")
        for case_id in self.cases:
            fixture_case(self.root, case_id)
        self.rho = {case: {"rho": cb.RHO_FLOOR, "rho_source": "floor"} for case in self.cases}

    def test_smoke_ledger_accounts_for_every_job_and_failure(self):
        def failed(**_):
            raise RuntimeError("forced failure")

        binding = mock.Mock(return_value={"run_id": "fixture"})
        bindings = {tool: (failed if tool == "conipher" else binding) for tool in cb.EXPORT_TOOLS}
        catalog = {case: {**ENTRY, "panel_id": case} for case in self.cases}
        with mock.patch.object(execution.ipp, "catalog", return_value=(catalog, {})), \
                mock.patch.object(execution.ipp, "source_hashes", return_value={}), \
                mock.patch.object(execution, "rho_records", return_value=self.rho), \
                mock.patch.object(execution.rr, "bindings", return_value=bindings), \
                mock.patch.object(cb, "export_replicate"), redirect_stdout(io.StringIO()):
            ledger = execution.smoke(self.cases, MODE, 3, root=self.root)
        rows = [json.loads(line) for line in ledger.read_text().splitlines()]
        self.assertEqual(len(rows), 2 * 3 * 2 * 5)
        self.assertEqual(len({(row["case_id"], row["replicate"], row["resampler"], row["method"])
                              for row in rows}), len(rows))
        self.assertTrue(all(row["phase"] == execution.rr.SMOKE_PHASE for row in rows))
        self.assertEqual({row["method"] for row in rows if row["status"] == "run_failed"}, {"conipher"})
        self.assertEqual(binding.call_count, 2 * 3 * 2 * 4)
        self.assertNotIn("accuracy", ledger.read_text())

    def test_production_requires_both_locks_before_creating_artifacts(self):
        panel = {"panel_sha256": "fixture", "panels": {
            "uncertainty": {"families": {"a": {"tumours": ["tiny"]}}, "d2": {}}}}
        settings = self.root / execution.main_settings.MANIFEST
        settings.parent.mkdir()
        args = ["run", "--root", str(self.root), "--case", "tiny", "--mode", MODE]
        with mock.patch.object(execution.evaluation_panels, "require", return_value=panel), \
                mock.patch.object(execution.rr, "bindings") as bindings:
            for suffix, message in ((["--case", "second"], "not in the locked uncertainty panel"),
                                    ([], "settings manifest is missing"),
                                    ([], "settings are not frozen")):
                with self.subTest(message=message), redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(cb.main(args + suffix), 1)
                    self.assertIn(message, stderr.getvalue())
                if "missing" in message:
                    settings.write_text(json.dumps(execution.main_settings.template()))
            bindings.assert_not_called()
        self.assertFalse((self.root / "runs").exists())
        self.assertFalse((self.root / cb.REPLICATES).exists())

    def test_verified_outcome_reuse_and_changed_inputs_get_new_runs(self):
        def prepare(replicate, case):
            derived = replicate / "data/derived-v2" / case / MODE
            derived.mkdir(parents=True)
            (derived / "export.tsv").write_text("original input\n")

        def run(replicate_root, **_):
            out = replicate_root / "runs" / "fixture"
            out.mkdir(parents=True, exist_ok=True)
            (out / "result.json").write_text("{}\n")
            return {"run_id": "fixture", "run_dir": str(out.relative_to(self.root))}

        binding = mock.Mock(side_effect=run)
        jobs = {tool: binding for tool in cb.EXPORT_TOOLS}

        def invoke():
            with redirect_stdout(io.StringIO()):
                return execution.run_plan(self.root, ["tiny"], MODE, 1, [cb.BINOMIAL],
                                          execution.rr.SMOKE_PHASE, "settings", runners=jobs, prepare=prepare)

        ledger = invoke()
        previous = ledger.read_bytes()
        first_row = json.loads(previous.splitlines()[0])
        old_result = self.root / first_row["run_dir"] / "result.json"
        original = ledger.parent / cb.REPLICATES / cb.BINOMIAL / "all-modes/tiny/b0000"
        self.assertEqual(binding.call_count, 5)
        self.assertEqual(invoke().read_bytes(), previous)
        self.assertEqual(binding.call_count, 5)
        (original / "data/derived-v2" / "tiny" / MODE / "export.tsv").write_text("changed\n")
        updated = invoke().read_bytes()
        self.assertEqual(binding.call_count, 10)
        self.assertNotEqual(updated, previous)
        self.assertTrue(old_result.is_file())
        self.assertEqual(invoke().read_bytes(), updated)
        self.assertEqual(binding.call_count, 10)

    def ledger_fixture(self):
        identity = {"cases": ["tiny"], "mode": MODE, "replicates": 3, "resamplers": [cb.BINOMIAL],
                    "methods": ["fastbe", "pairtree"], "phase": execution.rr.SMOKE_PHASE}
        directory = self.root / execution.LEDGERS / identity["phase"] / execution.digest(identity)
        directory.mkdir(parents=True)
        original = self.root / "runs/fastbe-tiny-original"
        tree = {"root": "0", "parents": {"1": "0", "2": "1"}, "assignments": {"a": "1", "b": "2"}}

        def native(run_dir, phase, topology):
            pairs = run_dir / "pairs"
            pairs.mkdir(parents=True)
            (pairs / "canonical_tree.json").write_text(json.dumps(topology))
            (run_dir / "result.json").write_text(json.dumps({
                "run_id": run_dir.name, "case_id": "tiny", "phase": phase, "preprocessing_mode": MODE,
                "failure_class": None, "input_policy": "v2"}))

        native(original, execution.ipp.PHASE, tree)
        rows = []
        for tool in identity["methods"]:
            for index in (2, 1, 0):
                run = directory / "jobs" / f"{tool}-rep{index}"
                if tool == "fastbe" and index != 1:
                    topology = {**tree, "assignments": {"b": "1", "a": "2"}} if index == 2 else tree
                    native(run, identity["phase"], topology)
                rows.append({"case_id": "tiny", "resampler": cb.BINOMIAL, "method": tool, "replicate": index,
                             "phase": identity["phase"], "mode": MODE, "run_id": run.name,
                             "run_dir": str(run.relative_to(self.root)),
                             "status": "run_failed" if index == 1 else "completed"})
        (directory / "plan.json").write_text(json.dumps({"identity": identity, "original_runs": {
            "tiny": {"fastbe": str(original.relative_to(self.root))}}}))
        ledger = directory / "outcomes.jsonl"
        ledger.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return ledger

    def test_collector_keeps_index_order_and_missing_original(self):
        ledger = self.ledger_fixture()
        groups = {group["method"]: group for group, _ in execution.rr.collect(ledger, root=self.root)}
        fastbe = groups["fastbe"]
        self.assertEqual(fastbe["status"], "ready")
        self.assertEqual([tree["assignments"]["a"] if tree else None for tree in fastbe["replicates"]], ["1", None, "2"])
        self.assertEqual(groups["pairtree"]["status"], "not_selectable")
        self.assertEqual(groups["pairtree"]["replicates"], [None, None, None])

    def test_select_cli_outputs_join_original_mutation_universe(self):
        ledger = self.ledger_fixture()
        bundle = self.root / "data/derived-v2" / "tiny" / MODE / "bundle-1"
        bundle.mkdir(parents=True)
        (bundle / "clusters.tsv").write_text("mutation_id\tcluster_id\na\t1\nb\t2\n")
        (bundle / "exclusions.json").write_text("{}\n")
        reference = self.root / "data/reference/tiny"
        reference.mkdir(parents=True)
        (reference / "metadata.json").write_text(json.dumps({
            "dataset": "D1", "reference_kind": "truth", "input_policy": "v2",
            "case_id": "tiny", "tumour_id": "tiny", "mutation_count": 2}))
        pairs = reference / "pairs.tsv"
        pairs.write_text("mutation_a\tmutation_b\tstate\tundefined_reason\tevidence\na\tb\ta_ancestor_b\t\t\n")
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(consensus.main(["select", "--ledger", str(ledger), "--root", str(self.root)]), 0)
            self.assertNotIn("accuracy", stdout.getvalue())
        outputs = ledger.parent / "selections" / cb.BINOMIAL / "tiny"
        for name, identity in (("resampling_support_pairs.tsv.gz", "resampling_support"),
                               ("consensus_pairs.tsv.gz", "consensus_selected")):
            self.assertEqual(evaluate.score_pairs(outputs / "fastbe" / name, pairs)["identity"], identity)
        record = json.loads((outputs / "pairtree/selection.json").read_text())
        self.assertEqual(record["status"], "not_selectable")
