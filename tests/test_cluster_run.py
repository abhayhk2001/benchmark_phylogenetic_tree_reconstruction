"""Slurm shard driver: shard catalogue, checkouts, attempts, partial runs, export and score restore."""
import json
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import cluster_bundle
import cluster_run
from test_run_in_env import write_archive


def make_bundle(store):
    """A minimal bundle: shard_stats.py (collect runs from the checkout) plus one data file."""
    source = store / "source"
    (source / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPTS / "shard_stats.py", source / "scripts/shard_stats.py")
    (source / "data").mkdir()
    (source / "data/case.tsv").write_text("x\n")
    bundle = store / "bundle"
    (bundle / "images").mkdir(parents=True)
    names = ["scripts/shard_stats.py", "data/case.tsv"]
    with tarfile.open(bundle / "bundle.tar", "w") as tar:
        for name in names:
            tar.add(source / name, arcname=name)
    manifest = {"files": {name: cluster_bundle.sha256(source / name) for name in names}, "images": {}}
    (bundle / "bundle_manifest.json").write_text(json.dumps(manifest))


def fake_runs(*names, partial=(), scores=False):
    """Stand-in for the shard commands: create completed run dirs (and optionally partial ones and scores)."""
    def execute(command, cwd, env):
        assert env["BENCH_BACKEND"] == "apptainer" and env["BENCH_SIF_DIR"].endswith("/sif")
        for name in names:
            (cwd / "runs" / name / "meta").mkdir(parents=True, exist_ok=True)
            (cwd / "runs" / name / "execution.json").write_text("{}")
            if scores:
                (cwd / "runs/evaluation-smoke").mkdir(exist_ok=True)
                (cwd / "runs/evaluation-smoke" / f"{name}.json").write_text(json.dumps({"run_id": name}))
        for name in partial:
            (cwd / "runs" / name / "meta").mkdir(parents=True, exist_ok=True)
        return [{"command": ["fake"], "exit": 1, "seconds": 0}]
    return execute


class CatalogueTests(unittest.TestCase):
    def test_shard_groups(self):
        evals = cluster_run.shards("eval")
        self.assertEqual(len(evals), 14)  # 8 D1 + 6 D2: the Pairtree-sim cases have no v2 outcomes
        self.assertFalse(any("Pairtree-sim" in shard for shard in evals))
        # D3 shard names never carry a case identifier (they reach list files, receipts and logs).
        self.assertFalse(any("D3-" in shard for shard in cluster_run.shards()))
        self.assertEqual(cluster_run.shards("d3"), ["d3-published-reference"])
        self.assertEqual(len(cluster_run.shards("pilot-phyclone")), 10)
        self.assertEqual(len(cluster_run.shards("pilot-conipher")), 10)
        self.assertEqual(len(cluster_run.shards()), 1 + 14 + 20 + 1 + 1)

    def test_d3_shard_extracts_the_published_reference(self):
        command = cluster_run.commands("d3-published-reference", 1, python="py")
        self.assertEqual(command, [["py", "-I", "scripts/reference_pairs.py", "--canonical-root", "data/canonical",
                                    "--case", "D3-selected", "--published"]])

    def test_every_eval_case_has_v2_outcomes_for_both_tools(self):
        # input_policy_panel.py refuses an undeclared case, and the shard would still get a receipt.
        manifest = json.loads((cluster_run.ROOT / "manifests/input_policy_v2.json").read_text())
        for tool in cluster_run.TOOLS:
            declared = {job["case_id"] for job in manifest["outcomes"][tool]}
            self.assertEqual(set(cluster_run.EVAL_CASES) - declared, set(), tool)

    def test_session0_unit_tests_exist(self):
        # session0 runs these by module name; a renamed or deleted module would fail it on the cluster.
        tests = Path(__file__).resolve().parent
        self.assertEqual([name for name in cluster_run.UNIT_TESTS if not (tests / f"{name}.py").is_file()], [])

    def test_eval_and_pilot_shards_score_their_own_outcomes_last(self):
        for shard in ("eval-D2-p3_wgs-p3", "pilot-phyclone-nonoise-b2", "pilot-conipher-hard-b5"):
            with self.subTest(shard=shard):
                steps = cluster_run.commands(shard, 1, python="py")
                self.assertEqual(steps[-1], ["py", "-I", "scripts/shard_stats.py", "score"])
                self.assertEqual(len(steps), 2)
        self.assertEqual(cluster_run.commands("score", 1, python="py"), [["py", "-I", "scripts/shard_stats.py", "score"]])

    def test_commands(self):
        pilot = cluster_run.commands("pilot-conipher-hard-b3", 1, python="py")[0]
        self.assertEqual(pilot[2:4], ["scripts/run_conipher.py", "pilot"])
        self.assertEqual(pilot[pilot.index("--seed-bundle") + 1], "3")
        self.assertEqual(pilot[pilot.index("--case") + 1], cluster_run.PILOT_CASES["hard"])
        evaluation = cluster_run.commands("eval-D2-p3_wgs-p3", 1, python="py")[0]
        self.assertEqual(evaluation[evaluation.index("--case") + 1], "D2-p3_wgs-p3")
        self.assertEqual([evaluation[i + 1] for i, a in enumerate(evaluation) if a == "--tool"], ["phyclone", "conipher"])
        concurrent = cluster_run.commands("session0", 2, python="py")[-1]
        self.assertIsInstance(concurrent, tuple)
        self.assertEqual(len(concurrent), 2)
        with self.assertRaises(ValueError):
            cluster_run.commands("pilot-phyclone-other-b1", 1)


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        make_bundle(self.store)
        patches = [mock.patch.object(cluster_run.run_in_env, "apptainer_binary", return_value="/usr/bin/apptainer")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_attempts_resume_in_place_and_credit_only_new_runs(self):
        shard = "pilot-phyclone-hard-b1"
        # A pilot shard returns 0 even when a runner reports scientific failures (exit 1).
        self.assertEqual(self.run_shard(shard, fake_runs("run-a")), 0)
        shards = self.store / "shards"
        receipt = json.loads((shards / f"{shard}-a1.receipt.json").read_text())
        self.assertEqual(receipt["sha256"], cluster_bundle.sha256(shards / receipt["archive"]))
        self.assertTrue((shards / f"stats-{shard}-a1/shard_stats.csv").exists())

        # Attempt 2 was cut off mid-run: a partial dir is left in the persistent checkout.
        work = self.store / "work" / shard
        (work / "runs/run-partial/meta").mkdir(parents=True)
        self.run_shard(shard, fake_runs("run-a", "run-b"))
        self.assertTrue((work / "retained-partial-a2/run-partial").is_dir())
        self.assertFalse((work / "runs/run-partial").exists())
        listing = work / "runs/shards"
        self.assertEqual((listing / f"{shard}-a1.txt").read_text().split(), ["run-a"])
        self.assertEqual((listing / f"{shard}-a2.txt").read_text().split(), ["run-b"])
        with tarfile.open(shards / f"{shard}-a2.tar") as tar:
            names = {Path(n).parts[1] for n in tar.getnames() if len(Path(n).parts) > 1}
        self.assertEqual(names, {"run-a", "run-b", "shards"})
        self.assertEqual(cluster_run.started_attempts(self.store, shard), [1, 2])

    def test_in_shard_score_runs_before_collect_and_rides_in_the_archive(self):
        shard = "eval-D2-p2_wgs-p2"
        seen = []
        def execute(command, cwd, env):
            seen.append((command, (self.store / "shards" / f"stats-{shard}-a1").exists()))
            return fake_runs("phyclone-x", scores=True)(command, cwd, env)
        self.run_shard(shard, execute)
        score = [collected for command, collected in seen if command[2:4] == ["scripts/shard_stats.py", "score"]]
        self.assertEqual(score, [False])  # scored before the shard's stats were collected
        shards = self.store / "shards"
        receipt = json.loads((shards / f"{shard}-a1.receipt.json").read_text())
        self.assertEqual(receipt["runs"], 1)  # evaluation-smoke is not a run dir
        work = self.store / "work" / shard
        self.assertEqual((work / f"runs/shards/{shard}-a1.txt").read_text().split(), ["phyclone-x"])
        with tarfile.open(shards / f"{shard}-a1.tar") as tar:
            self.assertIn("runs/evaluation-smoke/phyclone-x.json", tar.getnames())

    def test_score_merges_the_scores_of_every_shard(self):
        self.run_shard("eval-D2-p2_wgs-p2", fake_runs("phyclone-x", scores=True))
        self.run_shard("eval-D2-p2_wgs_t-p2", fake_runs("conipher-y", scores=True))
        self.run_shard("score", fake_runs())
        smoke = self.store / "work/score/runs/evaluation-smoke"
        self.assertEqual(sorted(p.name for p in smoke.iterdir()), ["conipher-y.json", "phyclone-x.json"])

    def test_score_merges_every_shard_receipt(self):
        self.run_shard("eval-D2-p2_wgs-p2", fake_runs("phyclone-x"))
        self.run_shard("eval-D2-p2_wgs_t-p2", fake_runs("conipher-y"))
        self.assertEqual(self.run_shard("score", fake_runs()), 1)  # fake score command exits 1
        runs = self.store / "work/score/runs"
        self.assertTrue((runs / "phyclone-x/execution.json").exists())
        self.assertTrue((runs / "conipher-y/execution.json").exists())
        self.assertEqual(sorted(p.name for p in (runs / "shards").glob("*.txt")),
                         ["eval-D2-p2_wgs-p2-a1.txt", "eval-D2-p2_wgs_t-p2-a1.txt"])
        self.assertTrue((self.store / "stats-score/shard_tables.md").exists())

    def test_tampered_shard_archive_stops_the_score(self):
        self.run_shard("eval-D2-p2_wgs-p2", fake_runs("phyclone-x"))
        with open(self.store / "shards/eval-D2-p2_wgs-p2-a1.tar", "ab") as handle:
            handle.write(b"\0")
        with self.assertRaisesRegex(ValueError, "does not match its receipt"):
            self.run_shard("score", fake_runs())

    def mark_d3(self):
        path = self.store / "bundle/bundle_manifest.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "d3": True}))

    def test_d3_shard_needs_a_d3_bundle(self):
        with self.assertRaisesRegex(SystemExit, "--d3"):
            self.run_shard("d3-published-reference", fake_runs())
        self.assertFalse((self.store / "shards").exists())

    def test_d3_store_runs_only_d3_shards_and_score(self):
        self.mark_d3()
        for shard in ("eval-D2-p2_wgs-p2", "pilot-phyclone-hard-b1", "session0"):
            with self.subTest(shard=shard), self.assertRaisesRegex(SystemExit, "D3 store"):
                self.run_shard(shard, fake_runs())
        self.assertFalse((self.store / "shards").exists())
        self.run_shard("d3-published-reference", fake_runs("d3-published-reference-abc"))
        self.run_shard("score", fake_runs())  # the merge runs in the D3 store too
        self.assertTrue((self.store / "work/score/runs/d3-published-reference-abc/execution.json").is_file())

    def test_d3_bundle_runs_only_in_a_private_store(self):
        self.mark_d3()
        self.store.chmod(0o755)
        with self.assertRaisesRegex(SystemExit, "chmod 700"):
            self.run_shard("d3-published-reference", fake_runs())
        with mock.patch("sys.stderr"), self.assertRaisesRegex(SystemExit, "chmod 700"):
            cluster_run.main(["images", "--store", str(self.store)])
        self.assertFalse((self.store / "shards").exists())
        self.store.chmod(0o700)
        self.assertEqual(self.run_shard("d3-published-reference", fake_runs("d3-published-reference-abc")), 0)

    def test_outputs_written_under_data_are_exported_and_merged(self):
        def execute(command, cwd, env):
            target = cwd / "data/reference/D3-selected/published_reference/metadata.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("{}")
            return fake_runs("d3-published-reference-abc")(command, cwd, env)
        self.mark_d3()
        self.run_shard("d3-published-reference", execute)
        receipt = json.loads((self.store / "shards/d3-published-reference-a1.receipt.json").read_text())
        self.assertEqual(receipt["data_files"], 1)  # the unchanged bundle file data/case.tsv stays out
        with tarfile.open(self.store / "shards/d3-published-reference-a1.tar") as tar:
            names = tar.getnames()
        self.assertIn("data/reference/D3-selected/published_reference/metadata.json", names)
        self.assertNotIn("data/case.tsv", names)
        self.run_shard("score", fake_runs())
        self.assertTrue((self.store / "work/score/data/reference/D3-selected/published_reference/metadata.json").is_file())

    def test_d1_d2_shards_export_runs_only(self):
        def execute(command, cwd, env):  # scoring may rebuild a reference table under data/
            target = cwd / "data/reference/D2-p2_wgs-p2/truth/pairs.tsv.gz"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x")
            return fake_runs("phyclone-x")(command, cwd, env)
        self.run_shard("eval-D2-p2_wgs-p2", execute)
        with tarfile.open(self.store / "shards/eval-D2-p2_wgs-p2-a1.tar") as tar:
            self.assertFalse([n for n in tar.getnames() if n.startswith("data")])

    def test_checkout_never_deletes_a_course_era_checkout(self):
        work = self.store / "work/score"
        work.mkdir(parents=True)
        (work / cluster_run.LEGACY_MARKER).write_text("{}")
        (work / "runs").mkdir()
        with self.assertRaisesRegex(ValueError, "course-era"):
            cluster_run.checkout(self.store, "score")
        self.assertTrue((work / "runs").is_dir())
        with self.assertRaisesRegex(SystemExit, "course-era"):
            self.run_shard("score", fake_runs())
        self.assertFalse((self.store / "shards").exists())  # nothing written into the store

    def test_checkout_refuses_a_changed_bundle(self):
        self.run_shard("eval-D2-p2_wgs-p2", fake_runs("phyclone-x"))
        manifest = self.store / "bundle/bundle_manifest.json"
        manifest.write_text(manifest.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "different bundle"):
            self.run_shard("eval-D2-p2_wgs-p2", fake_runs())

    def test_status_pending_lists_shards_without_a_current_receipt(self):
        self.run_shard("eval-D2-p2_wgs-p2", fake_runs("phyclone-x"))
        (self.store / "shards/eval-D2-p3_wgs-p3-a1.started").write_text("{}")
        with mock.patch("builtins.print") as printed:
            cluster_run.status(self.store, "eval", pending_only=True)
        pending = [call.args[0] for call in printed.call_args_list]
        self.assertNotIn("eval-D2-p2_wgs-p2", pending)
        self.assertIn("eval-D2-p3_wgs-p3", pending)
        self.assertEqual(len(pending), 13)

    def test_missing_apptainer_stops_before_an_attempt_is_recorded(self):
        with mock.patch.object(cluster_run.run_in_env, "apptainer_binary", return_value=None), \
                self.assertRaisesRegex(SystemExit, "apptainer is not on PATH"):
            self.run_shard("eval-D2-p2_wgs-p2", fake_runs())
        self.assertEqual(cluster_run.started_attempts(self.store, "eval-D2-p2_wgs-p2"), [])

    def session0(self, timeout_exit, reason):
        def execute(command, cwd, env):
            group = list(command) if isinstance(command, tuple) else [command]
            results = []
            for c in group:
                timeout_check = "timeout-check-a1" in c
                if timeout_check and reason:
                    run = cwd.parent / "runs" / "timeout-check-a1" if cwd.name == "tests" else cwd / "runs/timeout-check-a1"
                    run.mkdir(parents=True, exist_ok=True)
                    (run / "execution.json").write_text(json.dumps({"exit_reason": reason}))
                results.append({"command": list(map(str, c)), "exit": timeout_exit if timeout_check else 0, "seconds": 0})
            return results
        return execute

    def run_shard(self, shard, execute, survivors=()):
        with mock.patch.object(cluster_run, "execute", side_effect=execute), \
                mock.patch.object(cluster_run, "surviving_timeout_processes", return_value=list(survivors)):
            return cluster_run.run_shard(self.store, shard)

    def test_session0_gate_expects_the_forced_timeout_to_exit_1(self):
        self.assertEqual(self.run_shard("session0", self.session0(1, "timeout")), 0)
        receipt = json.loads((self.store / "shards/session0-a1.receipt.json").read_text())
        self.assertEqual(receipt["gate_problems"], [])

    def test_session0_unit_tests_see_no_bench_variables(self):
        # A leaked BENCH_SIF_DIR would point the Apptainer fixtures at the real $STORE/sif.
        envs = {}
        def execute(command, cwd, env):
            envs[cwd.name] = env
            return self.session0(1, "timeout")(command, cwd, env)
        self.assertEqual(self.run_shard("session0", execute), 0)
        self.assertFalse([k for k in envs["tests"] if k.startswith("BENCH_")])
        self.assertEqual(envs["session0"]["BENCH_BACKEND"], "apptainer")

    def test_session0_gate_fails_when_the_timed_out_process_survives(self):
        self.assertEqual(self.run_shard("session0", self.session0(1, "timeout"), survivors=["4242"]), 1)
        receipt = json.loads((self.store / "shards/session0-a1.receipt.json").read_text())
        self.assertIn("survived", receipt["gate_problems"][0])

    def test_session0_gate_fails_on_per_run_sandbox_conversion(self):
        log = self.store / "work/session0/runs/phyclone-example-run/meta/stderr.log"
        def execute(command, cwd, env):
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text("INFO:    Converting SIF file to temporary sandbox...\n")
            return self.session0(1, "timeout")(command, cwd, env)
        self.assertEqual(self.run_shard("session0", execute), 1)
        receipt = json.loads((self.store / "shards/session0-a1.receipt.json").read_text())
        self.assertTrue(any("sandbox" in problem for problem in receipt["gate_problems"]))

    def test_session0_gate_fails_without_a_timeout_record(self):
        self.assertEqual(self.run_shard("session0", self.session0(0, None)), 1)
        receipt = json.loads((self.store / "shards/session0-a1.receipt.json").read_text())
        self.assertEqual(len(receipt["gate_problems"]), 2)

    def test_lock_errors_other_than_contention_are_not_reported_as_running(self):
        error = OSError(cluster_run.errno.ENOLCK, "No locks available")
        with mock.patch.object(cluster_run.fcntl, "lockf", side_effect=error), \
                self.assertRaises(OSError) as raised:
            self.run_shard("eval-D2-p2_wgs-p2", fake_runs())
        self.assertNotIsInstance(raised.exception, SystemExit)
        busy = OSError(cluster_run.errno.EAGAIN, "busy")
        with mock.patch.object(cluster_run.fcntl, "lockf", side_effect=busy), \
                self.assertRaisesRegex(SystemExit, "already running"):
            self.run_shard("eval-D2-p2_wgs-p2", fake_runs())

    def test_store_inside_checkout_is_refused(self):
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            cluster_run.main(["status", "--store", str(cluster_run.ROOT / "runs")])



class ImageBuildTests(unittest.TestCase):
    """`images`: SIFs built from the pinned archives, with sidecars that run_in_env.sif_image accepts."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        (self.store / "bundle/images").mkdir(parents=True)
        self.digest = write_archive(self.store / "bundle/images/phyclone.tar")
        self.calls = []
        for patch in (mock.patch.object(cluster_run.run_in_env, "apptainer_binary", return_value="apptainer"),
                      mock.patch.dict(cluster_run.os.environ, {
                          "BENCH_IMAGE_ARCHIVES": str(self.store / "bundle/images"),
                          "BENCH_SIF_DIR": str(self.store / "sif")})):
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def fake_apptainer(self, docker_archive_works=True):
        def run(command, **kwargs):
            self.calls.append(command)
            if command[1] == "--version":
                return mock.Mock(returncode=0, stdout="apptainer version 1.3.4\n")
            source = command[-1]
            if source.startswith("docker-archive://") and not docker_archive_works:
                return mock.Mock(returncode=255)
            Path(command[3]).write_bytes(b"SIF from " + source.encode())
            return mock.Mock(returncode=0)
        return run

    def build(self, images=("phyclone",), **kwargs):
        with mock.patch.object(cluster_run.subprocess, "run", side_effect=self.fake_apptainer(**kwargs)):
            return cluster_run.build_images(self.store, images=images)

    def test_default_builds_every_image_the_bundle_carries(self):
        write_archive(self.store / "bundle/images/inspect.tar")
        (self.store / "bundle/bundle_manifest.json").write_text(json.dumps(
            {"d3": True, "images": {"phyclone": "x", "inspect": "y"}}))
        self.build(images=None)
        built = sorted(Path(c[3]).name for c in self.calls if c[1] == "build")
        self.assertEqual(built, ["inspect.sif", "phyclone.sif"])

    def test_build_writes_a_sidecar_that_the_launcher_accepts_and_is_not_repeated(self):
        self.build()
        sif = cluster_run.run_in_env.sif_image("phyclone", self.digest)
        self.assertEqual(sif["image_id"], self.digest)
        self.assertEqual(sif["sif_sha256"], cluster_bundle.sha256(self.store / "sif/phyclone.sif"))
        self.assertEqual(sif["built_by"], "apptainer version 1.3.4")
        builds = [c for c in self.calls if c[1] == "build"]
        self.assertEqual(builds[0][-1], f"docker-archive://{self.store / 'bundle/images/phyclone.tar'}")
        self.build()
        self.assertEqual(len([c for c in self.calls if c[1] == "build"]), 1)

    def test_docker_archive_failure_falls_back_to_the_flattened_oci_copy(self):
        with mock.patch.object(cluster_run.cluster_bundle, "flatten_oci_archive",
                               side_effect=lambda src, dst: Path(dst).write_bytes(b"oci")) as flatten:
            self.build(docker_archive_works=False)
        flatten.assert_called_once()
        builds = [c for c in self.calls if c[1] == "build"]
        self.assertTrue(builds[-1][-1].startswith("oci-archive://"))
        self.assertFalse(list((self.store / "tmp").glob("oci-*.tar")))
        cluster_run.run_in_env.sif_image("phyclone", self.digest)

    def test_a_stale_sif_is_rebuilt(self):
        self.build()
        (self.store / "sif/phyclone.sif").write_bytes(b"tampered SIF")
        self.build()
        self.assertEqual(len([c for c in self.calls if c[1] == "build"]), 2)
        cluster_run.run_in_env.sif_image("phyclone", self.digest)


if __name__ == "__main__":
    unittest.main()
