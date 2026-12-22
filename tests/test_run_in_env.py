"""Execution-record contracts and the Apptainer launch path; containers are mocked at the process boundary."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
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


class ApptainerTests(unittest.TestCase):
    """The cluster backend: a SIF built from the pinned `docker save` archive, bound to it by a sidecar."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.archives = self.root / "images"
        self.archives.mkdir()
        self.digest = write_archive(self.archives / "phyclone.tar")
        self.input = self.root / "input.tsv"
        self.input.write_text("observation\n")
        self.sif = self.archives / "phyclone.sif"
        self.sif.write_bytes(b"SIF fixture")
        self.write_sidecar(self.digest)

    def tearDown(self):
        self.tmp.cleanup()

    def write_sidecar(self, image_id):
        stat = self.sif.stat()
        (self.archives / "phyclone.sif.json").write_text(json.dumps(
            {"image_id": image_id, "sif_sha256": "f" * 64, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}))

    def run_case(self, outcome=(0, False), extra=(), env_extra=None):
        def launch(command, stdout, stderr, timeout):
            self.command, self.timeout = command, timeout
            (self.root / "runs/check/out/partial.txt").write_text("kept\n")
            if not outcome[1]:
                (self.root / "runs/check/meta/time.txt").write_text(TIME_TEXT)
            return outcome

        env = {k: v for k, v in os.environ.items() if not k.startswith("BENCH_")}
        env.update({"BENCH_BACKEND": "apptainer", "BENCH_IMAGE_ARCHIVES": str(self.archives), **(env_extra or {})})
        with mock.patch.object(run_in_env, "ROOT", self.root), mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(run_in_env, "apptainer_binary", return_value="/usr/bin/apptainer"), \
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
        self.assertEqual(record["backend"], "apptainer")
        self.assertEqual(record["image_id"], self.digest)
        self.assertEqual(record["tool_commit"], "abc123")
        self.assertEqual(record["image_sif"]["path"], str(self.sif))
        self.assertFalse(record["emulated"])
        self.assertEqual(record["container_arch"], "amd64")
        self.assertEqual(record["daemonless"]["enforcement"], run_in_env.daemonless_enforcement())
        self.assertIn("read-only", record["daemonless"]["enforcement"])
        self.assertEqual(record["limits"], {"cpus": "4", "memory": "6g"})  # Docker keys only; memory not enforced
        self.assertIn("cpu_model", record["host"])
        self.assertEqual(record["peak_rss_kib"], 1234)
        self.assertEqual(self.command[:2], ["taskset", "-c"])
        self.assertEqual(self.command[3:7], ["/usr/bin/apptainer", "exec", "--contain", "--cleanenv"])
        self.assertIn("--pwd=/out", self.command)
        self.assertIn(f"--bind={self.input.resolve()}:/inputs/input.tsv:ro", self.command)
        self.assertIn(f"--bind={(self.root / 'runs/check/out').resolve()}:/out", self.command)
        self.assertIn("--env=OMP_NUM_THREADS=1", self.command)
        self.assertFalse(any(arg.startswith("--env=HOME=") for arg in self.command))  # apptainer refuses it
        self.assertEqual(self.command[self.command.index(str(self.sif)) + 1:][:2], ["/usr/bin/time", "-v"])
        self.assertEqual(self.command[-2:], ["phyclone", "run"])

    def test_cpus_clamped_to_allowed_cpuset_and_recorded(self):
        # A Slurm cpuset need not include CPU 0: pin to the allowed CPUs, never 0-(n-1).
        with mock.patch.object(run_in_env, "allowed_cpus", return_value=[12, 13]), \
                mock.patch.object(run_in_env.os, "cpu_count", return_value=64):
            _, record = self.run_case()
        self.assertEqual(record["limits"]["cpus"], "4")
        self.assertEqual(record["daemonless"]["cpus_pinned"], 2)
        self.assertEqual(self.command[:3], ["taskset", "-c", "12,13"])
        self.assertEqual((record["host"]["nproc"], record["host"]["node_cpus"]), (2, 64))

    def test_allowed_cpus_prefix_used_when_cpuset_is_larger(self):
        with mock.patch.object(run_in_env, "allowed_cpus", return_value=[3, 5, 7, 9, 11, 13]):
            _, record = self.run_case()
        self.assertEqual(self.command[:3], ["taskset", "-c", "3,5,7,9"])
        self.assertEqual(record["daemonless"]["cpus_pinned"], 4)

    def test_each_run_gets_a_private_tmp_that_is_removed(self):
        self.run_case()
        workdirs = [arg for arg in self.command if arg.startswith("--workdir=")]
        self.assertEqual(len(workdirs), 1)
        scratch = Path(workdirs[0][len("--workdir="):])
        self.assertIn("bench-tmp-", scratch.name)
        self.assertFalse(scratch.exists())

    def test_slurm_job_records_shard_level_memory_enforcement(self):
        with mock.patch.dict(os.environ, {"SLURM_JOB_ID": "777", "SLURM_MEM_PER_NODE": "8192"}):
            _, record = self.run_case()
        self.assertIn("Slurm job cgroup", record["daemonless"]["enforcement"])
        self.assertIn("8192 MiB per node", record["daemonless"]["enforcement"])
        self.assertEqual(record["host"]["slurm_job_id"], "777")

    def test_without_slurm_memory_is_declared_unenforced(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("SLURM_")}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(run_in_env.daemonless_enforcement(), run_in_env.DAEMONLESS_ENFORCEMENT)
            self.assertIn("memory not enforced", run_in_env.daemonless_enforcement())
            self.assertIn("read-only", run_in_env.daemonless_enforcement())

    def test_timeout_record_retains_partial_artifacts(self):
        result, record = self.run_case(outcome=(124, True), extra=["--timeout", "5"])
        self.assertEqual(result, 1)
        self.assertEqual(self.timeout, 5.0)
        self.assertEqual(record["exit_reason"], "timeout")
        self.assertEqual(record["limits"], {"cpus": "4", "memory": "6g", "timeout_seconds": 5})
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

    def test_sif_built_from_another_image_is_refused_before_launch(self):
        self.write_sidecar("sha256:" + "1" * 64)
        with self.assertRaisesRegex(ValueError, "not the pinned archive"):
            self.run_case()
        self.assertFalse(hasattr(self, "command"))

    def test_sif_changed_after_build_is_refused(self):
        self.sif.write_bytes(b"a different SIF")
        with self.assertRaisesRegex(ValueError, "changed after it was built"):
            self.run_case()

    def test_missing_sif_is_refused(self):
        self.sif.unlink()
        with self.assertRaisesRegex(ValueError, "missing"):
            self.run_case()

    def test_sif_dir_can_differ_from_archive_dir(self):
        sifs = self.root / "sif"
        sifs.mkdir()
        self.sif = Path(shutil.move(str(self.sif), sifs / "phyclone.sif"))
        shutil.move(str(self.archives / "phyclone.sif.json"), sifs / "phyclone.sif.json")
        _, record = self.run_case(env_extra={"BENCH_SIF_DIR": str(sifs)})
        self.assertEqual(record["image_sif"]["path"], str(self.sif))

    def test_callers_sif_dir_does_not_leak_into_the_fixture(self):
        with mock.patch.dict(os.environ, {"BENCH_SIF_DIR": str(self.root / "elsewhere")}):
            _, record = self.run_case()
        self.assertEqual(record["image_sif"]["path"], str(self.sif))

    def test_backend_selection_needs_env_and_binary(self):
        with mock.patch.object(run_in_env, "apptainer_binary", return_value="/usr/bin/apptainer"):
            with mock.patch.dict(os.environ, {"BENCH_BACKEND": "apptainer"}):
                self.assertTrue(run_in_env.daemonless_backend())
            with mock.patch.dict(os.environ, {"BENCH_BACKEND": "docker"}):
                self.assertFalse(run_in_env.daemonless_backend())
        with mock.patch.object(run_in_env, "apptainer_binary", return_value=None), \
                mock.patch.dict(os.environ, {"BENCH_BACKEND": "apptainer"}):
            self.assertFalse(run_in_env.daemonless_backend())

    def test_apptainer_binary_falls_back_to_singularity(self):
        with mock.patch.object(run_in_env.shutil, "which", side_effect=lambda name: "/opt/singularity"
                               if name == "singularity" else None):
            self.assertEqual(run_in_env.apptainer_binary(), "/opt/singularity")


if __name__ == "__main__":
    unittest.main()
