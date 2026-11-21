"""Execution-record contracts; Docker is mocked at the subprocess boundary."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import run_in_env


TIME_TEXT = """User time (seconds): 0.10
System time (seconds): 0.02
Percent of CPU this job got: 12%
Elapsed (wall clock) time (h:mm:ss or m:ss): 0:01.00
Maximum resident set size (kbytes): 1234
Exit status: 0
"""


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.input = self.root / "input.tsv"
        self.input.write_text("observation\n")
        self.calls = []
        self.timeout = False
        self.cleanup_timeout = False
        self.killed = False
        self.unfinished_time = False

    def tearDown(self):
        self.tmp.cleanup()

    def subprocess(self, cmd, **kwargs):
        self.calls.append(cmd)
        if cmd[:2] == ["docker", "info"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="aarch64\n")
        if cmd[:2] == ["docker", "run"]:
            (self.root / "runs/check/out/partial.txt").write_text("retained\n")
            if self.unfinished_time:
                (self.root / "runs/check/meta/time.txt").write_text("")
            if self.timeout:
                raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
            if self.killed:
                return subprocess.CompletedProcess(cmd, 137)
            (self.root / "runs/check/meta/time.txt").write_text(TIME_TEXT)
        if cmd[:2] == ["docker", "rm"] and self.cleanup_timeout:
            raise subprocess.TimeoutExpired(cmd, 30)
        return subprocess.CompletedProcess(cmd, 0)

    def run_case(self, extra=()):
        info = [{"Architecture": "amd64", "Id": "sha256:test", "Config": {"Labels": {}}}]
        with patch.object(run_in_env, "ROOT", self.root), \
                patch.object(run_in_env, "docker_json", return_value=info), \
                patch.object(run_in_env.subprocess, "run", side_effect=self.subprocess):
            result = run_in_env.main(["--image", "inspect", "--run-id", "check", "--input", str(self.input),
                                      "--cpus", "4", "--setting", "num_chains=4", *extra, "--", "sleep", "20"])
        return result, json.loads((self.root / "runs/check/execution.json").read_text())

    def test_default_record_shape_and_cpu_allocation_unchanged(self):
        result, record = self.run_case()
        self.assertEqual(result, 0)
        self.assertEqual(set(record), {
            "run_id", "image", "image_id", "tool", "tool_source", "tool_commit", "redistributable",
            "command", "seed", "settings", "thread_env", "limits", "host", "container_arch", "emulated",
            "started", "ended", "exit_status", "elapsed_seconds", "user_seconds", "system_seconds",
            "peak_rss_kib", "percent_cpu", "time_exit_status", "inputs", "artifacts", "docker_command",
        })
        self.assertEqual(record["limits"], {"cpus": "4", "memory": "6g"})
        self.assertEqual(record["settings"], {"num_chains": "4"})
        self.assertTrue(record["inputs"]["unchanged"])
        self.assertEqual(record["elapsed_seconds"], 1.0)
        self.assertNotIn("--name", record["docker_command"])

    def test_timeout_removes_container_and_retains_partial_artifacts(self):
        self.timeout = True
        result, record = self.run_case(["--timeout", "0.1"])
        self.assertEqual(result, 1)
        self.assertEqual(record["exit_reason"], "timeout")
        self.assertEqual(record["exit_status"], 124)
        self.assertEqual(record["limits"]["timeout_seconds"], 0.1)
        self.assertGreaterEqual(record["elapsed_seconds"], 0)
        self.assertEqual(record["artifacts"], ["partial.txt"])
        self.assertTrue(record["inputs"]["unchanged"])
        self.assertEqual(record["container_cleanup_exit_status"], 0)
        name = record["docker_command"][record["docker_command"].index("--name") + 1]
        self.assertIn(["docker", "rm", "--force", name], self.calls)

    def test_cleanup_failure_still_writes_timeout_record(self):
        self.timeout = self.cleanup_timeout = True
        result, record = self.run_case(["--timeout", "0.1"])
        self.assertEqual(result, 1)
        self.assertEqual(record["exit_reason"], "timeout")
        self.assertIn("container_cleanup_error", record)
        self.assertIsNone(record["container_cleanup_exit_status"])
        self.assertEqual(record["artifacts"], ["partial.txt"])

    def test_killed_container_retains_elapsed_when_time_cannot_finalize(self):
        self.killed = self.unfinished_time = True
        result, record = self.run_case()
        self.assertEqual(result, 1)
        self.assertEqual(record["exit_status"], 137)
        self.assertGreaterEqual(record["elapsed_seconds"], 0)
        self.assertIsNone(record["peak_rss_kib"])
        self.assertEqual(record["artifacts"], ["partial.txt"])
        self.assertIsNone(record["user_seconds"])
        json.dumps(record, allow_nan=False)

    def test_timeout_with_empty_time_file_writes_standard_json_nulls(self):
        self.timeout = self.unfinished_time = True
        _, record = self.run_case(["--timeout", "0.1"])
        self.assertIsNone(record["user_seconds"])
        self.assertIsNone(record["system_seconds"])
        self.assertGreaterEqual(record["elapsed_seconds"], 0)
        json.dumps(record, allow_nan=False)

    def test_invalid_timeout_rejected_before_any_run(self):
        for value in ("0", "-1", "nan", "inf"):
            with self.subTest(value=value), self.assertRaises(SystemExit) as raised:
                self.run_case(["--timeout", value])
            self.assertEqual(raised.exception.code, 2)
        self.assertFalse((self.root / "runs").exists())


if __name__ == "__main__":
    unittest.main()
