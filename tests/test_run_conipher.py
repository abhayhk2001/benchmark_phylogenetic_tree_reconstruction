import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_conipher as runner


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        patch = mock.patch.object(runner, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.temp.cleanup)
        self.panel = {"budget": {"cpus": 1, "memory": "6g", "validation_inference_seconds": 30,
            "validation_extraction_seconds": 10, "pilot_inference_seconds": 60,
            "pilot_extraction_seconds": 20, "validation_cpu_hours": 1, "pilot_cpu_hours": 1}}
        identity = self.root / "envs/conipher/lock/image.json"
        identity.parent.mkdir(parents=True)
        identity.write_text(json.dumps({"image_id": "sha256:fixture"}))

    def record(self, *, inputs=None, stage="inference"):
        inputs = inputs or []
        digest = runner.checksum_tree(inputs)
        record = {"run_id": f"conipher-tiny-{stage}", "command": ["Rscript", "-e", "fixture"],
            "seed": 6001, "settings": {"phase": "validation"}, "tool_commit": runner.PINNED_COMMIT,
            "image_id": "sha256:fixture", "limits": {"cpus": "1", "memory": "6g",
                "timeout_seconds": self.panel["budget"][f"validation_{stage}_seconds"]},
            "thread_env": {**runner.THREAD_ENV, "BENCH_SEED": "6001"},
            "inputs": {"unchanged": True, "checksums_before": digest, "checksums_after": digest,
                "mounts": {str(p.resolve()): f"/inputs/{p.name}" for p in inputs}},
            "exit_status": 0, "elapsed_seconds": 1, "emulated": False,
            "container_arch": "amd64", "host": {"os": "Linux", "arch": "amd64"}}
        path = self.root / "runs" / record["run_id"] / "execution.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(record))
        return path, record

    def execute(self, record, inputs=None, stage="inference"):
        return runner.execute(self.panel, "validation", stage, record["run_id"], inputs or [],
            record["command"], {"phase": "validation"}, 6001)

    def test_reuse_checks_settings_input_hashes_identity_and_allocation(self):
        source = self.root / "input.tsv"
        source.write_text("original")
        path, record = self.record(inputs=[source])
        with mock.patch.object(runner.subprocess, "run") as launch:
            self.execute(record, [source])
            launch.assert_not_called()
        source.write_text("modified")
        with self.assertRaisesRegex(runner.CaseFailure, "inputs changed"):
            self.execute(record, [source])
        source.write_text("original")
        for mutate, message in ((lambda r: r.update(seed=999), "settings differ"),
                (lambda r: r["settings"].update(use_boot="False"), "settings differ"),
                (lambda r: r["limits"].update(cpus="2"), "resource limits"),
                (lambda r: r["thread_env"].update(OMP_NUM_THREADS="2"), "thread environment"),
                (lambda r: r.update(image_id="sha256:other"), "pinned CONIPHER"),
                (lambda r: r.update(tool_commit="foreign"), "pinned CONIPHER")):
            changed = copy.deepcopy(record)
            mutate(changed)
            path.write_text(json.dumps(changed))
            with self.subTest(message=message), self.assertRaisesRegex(runner.CaseFailure, message):
                self.execute(record, [source])

    def test_nonzero_exit_never_salvages_an_existing_rds(self):
        path, record = self.record()
        output = path.parent / "out"
        output.mkdir()
        (output / "tiny.tree.RDS").write_bytes(b"partial")
        for code, reason, log, expected in ((1, None, "plot error", "numerical_failure"),
                (1, None, "too few mutations to run tree building", "unsupported_input"),
                (124, "timeout", "", "timeout"), (137, None, "", "memory_limit"),
                (1, None, "cannot allocate vector of size 1.2 Gb", "memory_limit")):
            changed = {**record, "exit_status": code, "exit_reason": reason}
            path.write_text(json.dumps(changed))
            meta = path.parent / "meta"
            meta.mkdir(exist_ok=True)
            (meta / "stderr.log").write_text(log)
            with self.subTest(expected=expected), self.assertRaises(runner.CaseFailure) as failure:
                self.execute(record)
            self.assertEqual(failure.exception.classification, expected)
            self.assertTrue((output / "tiny.tree.RDS").exists())

    def test_runtime_metadata_is_recorded_and_changed_seed_is_refused(self):
        path, record = self.record()
        output = path.parent / "out"
        output.mkdir()
        runtime = {"seed": 6001, "R_version": "R version 4.0.2", "RNGkind": ["Mersenne-Twister"],
            "execution_path": "primary"}
        (output / "rng.json").write_text(json.dumps(runtime))
        self.execute(record)
        self.assertEqual(json.loads(path.read_text())["native_runtime"], runtime)
        (output / "rng.json").write_text(json.dumps({**runtime, "seed": 999}))
        with self.assertRaisesRegex(runner.CaseFailure, "R/RNG metadata"):
            self.execute(record)

    def test_missing_rds_or_native_field_is_invalid_output(self):
        output = self.root / "native"
        output.mkdir()
        with self.assertRaises(runner.CaseFailure) as failure:
            runner.extract(self.panel, "validation", "tiny", output, {})
        self.assertEqual(failure.exception.classification, "invalid_output")
        (output / "tiny.tree.RDS").write_bytes(b"fixture")
        (output / "native.json").write_text(json.dumps({"default_tree": {"edges": []}}))
        with mock.patch.object(runner, "execute", return_value=output):
            with self.assertRaises(runner.CaseFailure) as failure:
                runner.extract(self.panel, "validation", "tiny", output, {})
        self.assertEqual(failure.exception.classification, "invalid_output")

    def test_budget_reserves_the_step_cap_before_starting(self):
        self.panel["budget"]["validation_cpu_hours"] = 29 / 3600
        with mock.patch.object(runner.subprocess, "run") as launch:
            with self.assertRaisesRegex(runner.CaseFailure, "cannot fund"):
                runner.execute(self.panel, "validation", "inference", "conipher-new", [], ["Rscript"], {}, 6001)
            launch.assert_not_called()

    def test_commands_pass_defaults_and_record_r_rng(self):
        primary = runner.r_command("/inputs/case/input.tsv", "BMK", runner.DEFAULTS, 6001)[2]
        self.assertIn("set.seed(6001)", primary)
        self.assertIn("R.version.string", primary)
        self.assertIn("RNGkind()", primary)
        self.assertIn("conipher_treebuilding(", primary)
        for field in runner.DEFAULTS:
            if field != "n_clusters_to_move":
                self.assertIn(field + "=", primary)
        direct = runner.r_command("/inputs/case/input.tsv", "BMK",
            {**runner.DEFAULTS, "n_clusters_to_move": 10}, 6002, "direct")[2]
        self.assertIn("treebuilding_preprocess(", direct)
        self.assertIn("treebuilding_run(", direct)
        self.assertIn("run.multi.trees=TRUE", direct)
        self.assertIn("n_clusters_to_move=10", direct)
        with self.assertRaises(runner.CaseFailure):
            runner.r_command("in", "BMK", {**runner.DEFAULTS, "n_clusters_to_move": 10}, 6001)

    def test_unqualified_direct_path_and_emulated_host_cannot_pass_pilot(self):
        with self.assertRaisesRegex(runner.CaseFailure, "parity evidence"):
            runner.require_parity()
        with mock.patch.object(runner.platform, "system", return_value="Darwin"), \
                mock.patch.object(runner.subprocess, "run") as launch:
            self.assertFalse(runner.native_host())
            launch.assert_not_called()

    def test_daemonless_backends_pass_host_gate_without_docker_daemon(self):
        import run_in_env
        for backend in ("udocker", "apptainer"):
            with self.subTest(backend=backend), \
                    mock.patch.object(runner.platform, "system", return_value="Linux"), \
                    mock.patch.object(runner.platform, "machine", return_value="x86_64"), \
                    mock.patch.dict(run_in_env.os.environ, {"BENCH_BACKEND": backend}), \
                    mock.patch.object(run_in_env.shutil, "which", return_value=f"/usr/local/bin/{backend}"), \
                    mock.patch.object(runner.subprocess, "run") as launch:
                self.assertTrue(runner.native_host())
                launch.assert_not_called()
        with mock.patch.object(runner.platform, "system", return_value="Linux"), \
                mock.patch.object(runner.platform, "machine", return_value="x86_64"), \
                mock.patch.dict(run_in_env.os.environ, {"BENCH_BACKEND": "udocker"}), \
                mock.patch.object(run_in_env.shutil, "which", return_value=None), \
                mock.patch.object(runner.subprocess, "run") as launch:
            launch.return_value.returncode = 1
            self.assertFalse(runner.native_host())  # udocker missing: falls back to the Docker check

    def test_source_panel_change_blocks_each_new_case_before_launch(self):
        self.panel["source_panel"] = {"path": "manifests/phyclone_panel.json", "sha256": "frozen"}
        with mock.patch.object(runner.c, "sha256", return_value="changed"), \
                mock.patch.object(runner, "execute") as execute:
            with self.assertRaisesRegex(runner.CaseFailure, "source-panel hash changed"):
                runner.run_case(self.panel, {})
            execute.assert_not_called()

    def test_cli_rejects_an_undeclared_case_mode_instead_of_succeeding_empty(self):
        import conipher_panel
        panel = {**self.panel, "validation_outcomes": [{"case_id": "tiny", "mode": "estimated-pyclone-vi"}]}
        path = self.root / "manifests/conipher_panel.json"
        path.parent.mkdir()
        path.write_text(json.dumps(panel))
        with mock.patch.object(conipher_panel, "check"), mock.patch.object(runner, "run_case") as run_case, \
                mock.patch("sys.stderr", new=io.StringIO()):
            with self.assertRaises(SystemExit) as failure:
                runner.main(["validation", "--case", "tiny", "--mode", "archived-hgsoc-study"])
            self.assertEqual(failure.exception.code, 2)
            run_case.assert_not_called()

    def test_seed_bundle_filter_runs_only_the_named_pilot_bundles(self):
        import input_policy_panel
        jobs = [{"case_id": "tiny", "mode": "m", "bundle": b, "n_clusters_to_move": n}
                for b in (1, 2) for n in (5, 10)]
        (self.root / "runs").mkdir()
        with mock.patch.object(input_policy_panel, "load_pilot", return_value={**self.panel, "pilot_variants": jobs}), \
                mock.patch.object(runner, "native_host", return_value=True), \
                mock.patch.object(runner, "run_case", return_value={"failure_class": None}) as run_case:
            self.assertEqual(runner.main(["pilot", "--case", "tiny", "--seed-bundle", "2"]), 0)
        self.assertEqual([(call.args[1]["bundle"], call.args[1]["n_clusters_to_move"])
                          for call in run_case.call_args_list], [(2, 5), (2, 10)])

    def test_seed_bundle_is_refused_outside_the_pilot(self):
        with mock.patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit):
            runner.main(["validation", "--seed-bundle", "1"])


if __name__ == "__main__":
    unittest.main()
