"""Daemonless (udocker) launch path: identity from a `docker save` archive, record fields, timeouts."""
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import run_in_env

TIME_TEXT = """User time (seconds): 0.10
System time (seconds): 0.02
Elapsed (wall clock) time (h:mm:ss or m:ss): 0:01.00
Maximum resident set size (kbytes): 1234
Exit status: 0
"""
LABELS = {"bench.tool": "phyclone", "org.opencontainers.image.revision": "abc123",
          "bench.redistributable": "true"}


def write_archive(path, *, tamper=False):
    """A minimal `docker save` OCI archive: index.json -> index blob; manifest.json -> config blob."""
    config = json.dumps({"architecture": "amd64", "config": {"Labels": LABELS}}).encode()
    config_name = f"blobs/sha256/{hashlib.sha256(config).hexdigest()}"
    index_blob = json.dumps({"manifests": [{"digest": "sha256:" + "0" * 64}]}).encode()
    digest = hashlib.sha256(index_blob).hexdigest()
    members = {"index.json": json.dumps({"manifests": [{"digest": f"sha256:{digest}"}]}).encode(),
               f"blobs/sha256/{digest}": b"tampered" if tamper else index_blob,
               "manifest.json": json.dumps([{"Config": config_name}]).encode(), config_name: config}
    with tarfile.open(path, "w") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return f"sha256:{digest}"


class UdockerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.archives = self.root / "images"
        self.archives.mkdir()
        self.digest = write_archive(self.archives / "phyclone.tar")
        self.input = self.root / "input.tsv"
        self.input.write_text("observation\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_case(self, outcome=(0, False), extra=()):
        def launch(command, stdout, stderr, timeout):
            self.command, self.timeout = command, timeout
            (self.root / "runs/check/out/partial.txt").write_text("kept\n")
            if not outcome[1]:
                (self.root / "runs/check/meta/time.txt").write_text(TIME_TEXT)
            return outcome

        env = {"BENCH_BACKEND": "udocker", "BENCH_IMAGE_ARCHIVES": str(self.archives)}
        with mock.patch.object(run_in_env, "ROOT", self.root), mock.patch.dict(os.environ, env), \
                mock.patch.object(run_in_env.platform, "machine", return_value="x86_64"), \
                mock.patch.object(run_in_env, "run_process_group", side_effect=launch), \
                mock.patch.object(run_in_env.subprocess, "run") as docker:
            result = run_in_env.main(["--image", "phyclone", "--run-id", "check", "--input", str(self.input),
                                      "--cpus", "4", *extra, "--", "phyclone", "run"])
            docker.assert_not_called()  # no `docker image inspect` / `docker info`
        return result, json.loads((self.root / "runs/check/execution.json").read_text())

    def test_archive_identity_matches_index_digest_and_reads_labels(self):
        identity = run_in_env.archive_identity(self.archives / "phyclone.tar")
        self.assertEqual(identity["Id"], self.digest)
        self.assertEqual(identity["Architecture"], "amd64")
        self.assertEqual(identity["Config"]["Labels"], LABELS)

    def test_digest_mismatch_aborts_before_launch(self):
        write_archive(self.archives / "phyclone.tar", tamper=True)
        with self.assertRaisesRegex(ValueError, "does not hash"):
            self.run_case()
        self.assertFalse(hasattr(self, "command"))

    def test_record_keeps_schema_and_declares_backend(self):
        result, record = self.run_case()
        self.assertEqual(result, 0)
        self.assertEqual(record["image_id"], self.digest)
        self.assertEqual(record["tool_commit"], "abc123")
        self.assertEqual(record["backend"], "udocker")
        self.assertFalse(record["emulated"])
        self.assertEqual(record["container_arch"], "amd64")
        self.assertEqual(record["limits"]["enforcement"], run_in_env.UDOCKER_ENFORCEMENT)
        self.assertEqual(record["limits"]["memory"], "6g")  # declared, recorded, not enforced
        self.assertIn("cpu_model", record["host"])
        self.assertEqual(record["peak_rss_kib"], 1234)
        self.assertEqual(self.command[:2], ["taskset", "-c"])
        self.assertIn(f"--volume={self.input.resolve()}:/inputs/input.tsv", self.command)
        self.assertIn("--env=OMP_NUM_THREADS=1", self.command)
        self.assertEqual(self.command[-2:], ["phyclone", "run"])

    def test_cpus_clamped_to_host_and_recorded(self):
        with mock.patch.object(run_in_env.os, "cpu_count", return_value=2):
            _, record = self.run_case()
        self.assertEqual(record["limits"]["cpus"], "4")
        self.assertEqual(record["limits"]["cpus_pinned"], 2)
        self.assertEqual(self.command[:3], ["taskset", "-c", "0-1"])

    def test_timeout_record_retains_partial_artifacts(self):
        result, record = self.run_case(outcome=(124, True), extra=["--timeout", "5"])
        self.assertEqual(result, 1)
        self.assertEqual(self.timeout, 5.0)
        self.assertEqual(record["exit_reason"], "timeout")
        self.assertEqual(record["exit_status"], 124)
        self.assertEqual(record["artifacts"], ["partial.txt"])
        self.assertNotIn("container_cleanup_exit_status", record)
        json.dumps(record, allow_nan=False)

    def test_process_group_kill_reaches_background_children(self):
        pid_file = self.root / "child.pid"
        with open(self.root / "o", "wb") as out:
            status, timed_out = run_in_env.run_process_group(
                ["sh", "-c", f"sleep 30 & echo $! > {pid_file}; wait"], out, out, timeout=1)
        self.assertEqual((status, timed_out), (124, True))
        child = int(pid_file.read_text())
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            self.fail("background child survived the process-group kill")

    def test_backend_selection_needs_env_and_binary(self):
        with mock.patch.object(run_in_env.shutil, "which", return_value="/usr/bin/udocker"):
            with mock.patch.dict(os.environ, {"BENCH_BACKEND": "udocker"}):
                self.assertTrue(run_in_env.udocker_backend())
            with mock.patch.dict(os.environ, {"BENCH_BACKEND": "docker"}):
                self.assertFalse(run_in_env.udocker_backend())
        with mock.patch.object(run_in_env.shutil, "which", return_value=None), \
                mock.patch.dict(os.environ, {"BENCH_BACKEND": "udocker"}):
            self.assertFalse(run_in_env.udocker_backend())


if __name__ == "__main__":
    unittest.main()
