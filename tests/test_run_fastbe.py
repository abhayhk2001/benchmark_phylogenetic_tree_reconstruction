import copy
import io
import json
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fastbe_panel
import run_fastbe as r
import canonical as c
from run_in_env import THREAD_ENV, checksum_tree
from test_canonical import fixture


class RunnerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.panel = {"tool_settings": fastbe_panel.SETTINGS,
            "identity": {"tool_commit": fastbe_panel.PINNED_COMMIT, "image_id": "pinned"},
            "budget": {"validation_cpu_hours": 4, "validation_inference_seconds": 900, "memory": "6g"}}
        image = self.root / "envs/fastbe/lock/image.json"
        image.parent.mkdir(parents=True)
        image.write_text('{"image_id":"pinned"}')
        self.inputs = [self.root / "prepared"]
        self.inputs[0].mkdir()
        (self.inputs[0] / "matrix.txt").write_text("1 .5\n")
        self.command = r.native_command("/inputs/prepared/matrix.txt", "/out/result", fastbe_panel.SETTINGS)
        self.settings = {**fastbe_panel.SETTINGS, "phase": "validation"}
        self.directory = self.root / "runs/fastbe-test"
        (self.directory / "out").mkdir(parents=True)
        for name in ("result_tree.txt", "result_results.json"):
            (self.directory / "out" / name).write_text("present")
        self.record = {"command": self.command, "seed": None,
            "settings": {k: str(v) for k, v in self.settings.items()},
            "tool_commit": fastbe_panel.PINNED_COMMIT, "image_id": "pinned",
            "limits": {"cpus": "1", "memory": "6g", "timeout_seconds": 900}, "thread_env": THREAD_ENV,
            "inputs": {"mounts": {str(self.inputs[0]): "/inputs/prepared"},
                "checksums_before": checksum_tree(self.inputs), "checksums_after": checksum_tree(self.inputs), "unchanged": True},
            "exit_status": 0}

    def execute(self):
        (self.directory / "execution.json").write_text(json.dumps(self.record))
        with mock.patch.object(r, "ROOT", self.root):
            return r.execute(self.panel, "validation", "fastbe-test", self.inputs, self.command, self.settings)

    def test_exact_reuse_and_failures_never_salvage_outputs(self):
        self.assertEqual(self.execute(), self.directory / "out")
        self.record["exit_status"] = 1
        with self.assertRaises(r.CaseFailure) as failure:
            self.execute()
        self.assertEqual(failure.exception.classification, "numerical_failure")
        self.record["exit_status"] = 124
        self.record["exit_reason"] = "timeout"
        with self.assertRaises(r.CaseFailure) as failure:
            self.execute()
        self.assertEqual(failure.exception.classification, "timeout")

    def test_missing_output_is_invalid(self):
        for name in ("result_tree.txt", "result_results.json"):
            target = self.directory / "out" / name
            target.unlink()
            with self.assertRaises(r.CaseFailure) as failure:
                self.execute()
            self.assertEqual(failure.exception.classification, "invalid_output")
            target.write_text("present")

    def test_changed_settings_allocation_identity_or_inputs_refuse_reuse(self):
        original = copy.deepcopy(self.record)
        for key, value in (("settings", {}), ("limits", {}), ("image_id", "other"), ("thread_env", {})):
            self.record = {**copy.deepcopy(original), key: value}
            with self.assertRaisesRegex(r.CaseFailure, "refusing reuse"):
                self.execute()
        self.record = original
        (self.inputs[0] / "matrix.txt").write_text("1 .6\n")
        with self.assertRaisesRegex(r.CaseFailure, "refusing reuse"):
            self.execute()

    def test_undeclared_or_missing_options_refuse_before_launch(self):
        for flag in ("-t", "-f", "-b", "-o"):
            command = self.command.copy()
            index = command.index(flag)
            del command[index:index + 2]
            with mock.patch.object(r.subprocess, "run") as launch:
                with self.assertRaises(r.CaseFailure):
                    r.execute(self.panel, "validation", "new", [], command, self.settings)
                launch.assert_not_called()

    def test_noninteger_settings_or_truncated_command_refuse_before_launch(self):
        for value in (True, 1.0, "1"):
            with self.subTest(value=value), self.assertRaises(r.CaseFailure):
                r.native_command("matrix", "prefix", {**fastbe_panel.SETTINGS, "threads": value})
        with self.assertRaises(r.CaseFailure):
            r.execute(self.panel, "validation", "new", [], [], self.settings)

    def test_native_extraction_interrupts_and_restores_alarm(self):
        handler = signal.getsignal(signal.SIGALRM)
        with mock.patch.object(r.adapter, "read_native", side_effect=lambda *_: time.sleep(1)):
            started = time.monotonic()
            with self.assertRaises(r.CaseFailure) as failure:
                r.extract(Path("prepared"), Path("native"), .02)
        self.assertEqual(failure.exception.classification, "timeout")
        self.assertLess(time.monotonic() - started, .5)
        self.assertEqual(signal.getsignal(signal.SIGALRM), handler)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))
        with mock.patch.object(r.adapter, "read_native", side_effect=ValueError("malformed")):
            with self.assertRaisesRegex(ValueError, "malformed"):
                r.extract(Path("prepared"), Path("native"), 1)
        self.assertEqual(signal.getsignal(signal.SIGALRM), handler)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0, 0))

    def test_shared_pair_export_runs_outside_native_extraction_cap(self):
        meta, obs = fixture()
        case = self.root / "data/canonical/tiny"
        c.write_case(case, meta, obs)
        prepared = self.inputs[0]
        (prepared / "artifact.json").write_text(json.dumps({"case_id": "tiny", "input_clusters": {"a": "1", "b": "1"},
            "exclusions": {}, "files": {}, "clipped_observations": 0}))
        native = self.directory / "out"
        (native / "result_tree.txt").write_text("0 1\n1\n")
        (native / "result_results.json").write_text('{"objective_value":0}')
        source = self.root / "source.json"
        source.write_text("{}")
        job = {"case_id": "tiny", "mode": "estimated-pyclone-vi", "bundle": 1, "settings": fastbe_panel.SETTINGS, "repeat": 1}
        panel = {**self.panel, "source_panel": {"path": "source.json", "sha256": c.sha256(source)},
            "seed_bundles": [{"bundle": 1, "fastbe": None, "partition_bundle": 1}],
            "validation_outcomes": [job], "pilot_variants": [],
            "budget": {**self.panel["budget"], "validation_extraction_seconds": .1}}
        with (mock.patch.object(r, "ROOT", self.root), mock.patch.object(r.adapter, "prepare", return_value=prepared),
              mock.patch.object(r, "execute", return_value=native),
              mock.patch.object(r.adapter, "export_pairs", side_effect=lambda *_, **__: time.sleep(.15) or {})):
            result = r.run_case(panel, job)
        self.assertIsNone(result["failure_class"])
        self.assertEqual(result["stage_outcomes"]["extraction"], "validated")
        self.assertGreater(result["postprocessing"]["elapsed_seconds"], .1)

    def test_amendment_cli_preserves_case_and_mode_filters(self):
        with mock.patch("amendments_panel.main", return_value=7) as delegate:
            self.assertEqual(r.main(["amendment", "--case", "first", "--case", "second",
                                     "--mode", "synthetic-oracle"]), 7)
        delegate.assert_called_once_with(["run", "--tool", "fastbe", "--case", "first", "--case", "second",
                                          "--mode", "synthetic-oracle"])

    def test_empty_or_incompatible_selection_never_replaces_result_aggregate(self):
        manifest = self.root / "manifests/fastbe_panel.json"
        manifest.parent.mkdir()
        job = {"case_id": "tiny", "mode": "estimated-pyclone-vi", "bundle": 1, "settings": fastbe_panel.SETTINGS}
        manifest.write_text(json.dumps({"validation_outcomes": [job], "pilot_variants": [job]}))
        aggregate = self.root / "runs/fastbe_validation_results.json"
        aggregate.write_text('[{"retained":"original"}]')
        before = aggregate.read_bytes()
        for args in (["validation", "--case", "tiny", "--mode", "synthetic-oracle"],
                     ["validation", "--mode", "archived-hgsoc-study"],
                     ["pilot", "--mode", "clustervars-sensitivity"]):
            with (self.subTest(args=args), mock.patch.object(r, "ROOT", self.root),
                  mock.patch.object(r.fastbe_panel, "check"), mock.patch.object(r, "run_case") as launch,
                  redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error):
                r.main(args)
            self.assertEqual(error.exception.code, 2)
            launch.assert_not_called()
            self.assertEqual(aggregate.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
