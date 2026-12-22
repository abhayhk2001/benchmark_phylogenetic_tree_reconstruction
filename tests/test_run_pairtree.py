import copy
import csv
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pairtree_orchard_panel
import run_in_env
import run_pairtree
import run_orchard


class RunnerContract:
    tool = "pairtree"
    runner = run_pairtree

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        patch = mock.patch.object(self.runner, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)
        self.settings = copy.deepcopy(pairtree_orchard_panel.SETTINGS[self.tool])
        self.panel = {"budget": {self.tool: {"memory": "6g", "validation_inference_seconds": 30,
            "validation_extraction_seconds": 10, "pilot_inference_seconds": 60,
            "pilot_extraction_seconds": 20, "validation_cpu_hours": 1, "pilot_cpu_hours": 1}},
            "identity": {self.tool: {"tool_commit": self.runner.PINNED_COMMIT, "image_id": "sha256:fixture"}}}
        identity = self.root / f"envs/{self.tool}/lock/image.json"
        identity.parent.mkdir(parents=True)
        identity.write_text(json.dumps({"image_id": "sha256:fixture"}))

    def record(self, inputs=(), stage="inference"):
        command = self.runner.native_command("input.ssm", "input.params.json", "/out/results.npz", self.settings, 7001)
        digest = self.runner.checksum_tree(inputs)
        record = {"run_id": f"{self.tool}-fixture-{stage}", "command": command,
            "seed": 7001, "settings": {"phase": "validation"}, "tool_commit": self.runner.PINNED_COMMIT,
            "image_id": "sha256:fixture", "limits": {"cpus": "1", "memory": "6g",
                "timeout_seconds": self.panel["budget"][self.tool][f"validation_{stage}_seconds"]},
            "thread_env": {**self.runner.THREAD_ENV, "BENCH_SEED": "7001"},
            "inputs": {"unchanged": True, "checksums_before": digest, "checksums_after": digest,
                "mounts": {str(p.resolve()): f"/inputs/{p.name}" for p in inputs}},
            "exit_status": 0, "elapsed_seconds": 1, "emulated": False,
            "container_arch": "amd64", "host": {"os": "Linux", "arch": "amd64"}}
        path = self.root / "runs" / record["run_id"] / "execution.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(record))
        return path, record

    def execute(self, record, inputs=(), phase="validation", stage="inference"):
        return self.runner.execute(self.panel, phase, stage, record["run_id"], list(inputs),
            record["command"], {"phase": phase}, 7001)

    def test_exact_reuse_and_input_identity_settings_allocation_mismatches(self):
        source = self.root / "inputs.ssm"
        source.write_text("original")
        path, record = self.record([source])
        with mock.patch.object(self.runner.subprocess, "run") as launch:
            self.execute(record, [source])
            launch.assert_not_called()
        source.write_text("changed")
        with self.assertRaisesRegex(self.runner.CaseFailure, "inputs changed"):
            self.execute(record, [source])
        source.write_text("original")
        for mutate, message in ((lambda r: r.update(seed=999), "settings differ"),
                (lambda r: r["settings"].update(unrequested="True"), "settings differ"),
                (lambda r: r["limits"].update(cpus="4"), "resource limits"),
                (lambda r: r["thread_env"].update(OMP_NUM_THREADS="4"), "thread environment"),
                (lambda r: r.update(image_id="foreign"), "pinned"),
                (lambda r: r.update(tool_commit="foreign"), "pinned")):
            changed = copy.deepcopy(record)
            mutate(changed)
            path.write_text(json.dumps(changed))
            with self.subTest(message=message), self.assertRaisesRegex(self.runner.CaseFailure, message):
                self.execute(record, [source])

    def test_nonzero_never_salvages_partial_npz_and_timeouts_are_classified(self):
        path, record = self.record()
        output = path.parent / "out"
        output.mkdir()
        (output / "results.npz").write_bytes(b"partial")
        for code, reason, expected in ((1, None, "numerical_failure"), (124, "timeout", "timeout"),
                (137, None, "memory_limit")):
            path.write_text(json.dumps({**record, "exit_status": code, "exit_reason": reason}))
            with self.subTest(expected=expected), self.assertRaises(self.runner.CaseFailure) as failure:
                self.execute(record)
            self.assertEqual(failure.exception.classification, expected)
            self.assertTrue((output / "results.npz").exists())

    def test_missing_npz_or_extracted_key_is_invalid_output(self):
        output = self.root / "native"
        output.mkdir()
        with self.assertRaises(self.runner.CaseFailure) as failure:
            self.runner.extract(self.panel, "validation", "fixture", output, {})
        self.assertEqual(failure.exception.classification, "invalid_output")
        (output / "results.npz").write_bytes(b"fixture")
        (output / "native.json").write_text(json.dumps({"struct": [[0]]}))
        with mock.patch.object(self.runner, "execute", return_value=output):
            with self.assertRaises(self.runner.CaseFailure) as failure:
                self.runner.extract(self.panel, "validation", "fixture", output, {})
        self.assertEqual(failure.exception.classification, "invalid_output")

    def test_cap_reserved_before_launch_and_emulated_pilot_refused(self):
        self.panel["budget"][self.tool]["validation_cpu_hours"] = 29 / 3600
        command = self.runner.native_command("ssm", "params", "out", self.settings, 7001)
        with mock.patch.object(self.runner.subprocess, "run") as launch:
            with self.assertRaisesRegex(self.runner.CaseFailure, "cannot fund"):
                self.runner.execute(self.panel, "validation", "inference", f"{self.tool}-new", [], command, {}, 7001)
            launch.assert_not_called()
        path, record = self.record()
        changed = {**record, "settings": {"phase": "pilot"}, "emulated": True,
            "limits": {**record["limits"], "timeout_seconds": 60}}
        path.write_text(json.dumps(changed))
        with self.assertRaisesRegex(self.runner.CaseFailure, "native x86-64 Linux gate"):
            self.execute(record, phase="pilot")
        with mock.patch.object(run_in_env.platform, "system", return_value="Darwin"), \
                mock.patch.object(self.runner.subprocess, "run") as launch:
            self.assertFalse(self.runner.native_host())
            launch.assert_not_called()

    def test_source_hash_change_blocks_new_case(self):
        self.panel["source_panel"] = {"path": "manifests/phyclone_panel.json", "sha256": "frozen"}
        with mock.patch.object(self.runner.c, "sha256", return_value="changed"), \
                mock.patch.object(self.runner, "execute") as execute:
            with self.assertRaisesRegex(self.runner.CaseFailure, "source-panel hash changed"):
                self.runner.run_case(self.panel, {})
            execute.assert_not_called()

    def test_failed_preparation_preserves_known_pre_run_exclusions(self):
        import morris_adapter
        self.panel["source_panel"] = {"path": "manifests/phyclone_panel.json", "sha256": "frozen"}
        self.panel["seed_bundles"] = [{"bundle": 1, self.tool: 7001}]
        job = {"case_id": "tiny", "mode": "synthetic-oracle", "bundle": 1,
            "settings": self.settings, "label": "default", "same_seed_repeat": False}
        metadata = {"universe": {"mutations": ["a", "b", "e"]}}
        observations = [{"mutation_id": "e", "status": "measured", "major_cn": 0,
            "depth": 10, "eligibility_reasons": ["unsupported_cn"]}]
        with mock.patch.object(self.runner.c, "sha256", return_value="frozen"), \
                mock.patch.object(self.runner.c, "read_case", return_value=(metadata, observations)), \
                mock.patch.object(pairtree_orchard_panel, "validate_request", return_value=job), \
                mock.patch.object(morris_adapter, "prepare", side_effect=morris_adapter.AdapterError(
                    "no supported partition", "unsupported_input")), \
                mock.patch.object(self.runner, "execute") as execute:
            result = self.runner.run_case(self.panel, job)
            execute.assert_not_called()
        self.assertEqual(result["failure_class"], "unsupported_input")
        with gzip.open(self.root / "runs" / result["run_id"] / "pairs/failed.tsv.gz", "rt") as stream:
            pairs = {(r["mutation_a"], r["mutation_b"]): r for r in csv.DictReader(stream, delimiter="\t")}
        self.assertEqual(float(pairs["a", "e"]["unresolved_excluded"]), 1)
        self.assertEqual(float(pairs["a", "b"]["unresolved_run_failed"]), 1)


class PairtreeRunnerTests(RunnerContract, unittest.TestCase):
    def test_all_declared_pairtree_options_and_chain_allocation(self):
        command = self.runner.native_command("in.ssm", "in.params.json", "out.npz", self.settings, 7001)
        self.assertEqual(command[command.index("--seed") + 1], "7001")
        self.assertNotIn("--disable-posterior-sort", command)
        for key in self.settings:
            if key != "sort_by_llh":
                flag = "--" + key.replace("_", "-")
                self.assertEqual(command[command.index(flag) + 1], str(self.settings[key]))
        with self.assertRaisesRegex(self.runner.CaseFailure, "parallel allocation"):
            self.runner.native_command("ssm", "params", "out", {**self.settings, "tree_chains": 4}, 7001)


if __name__ == "__main__":
    unittest.main()
