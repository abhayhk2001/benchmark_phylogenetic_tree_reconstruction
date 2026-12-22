import copy
import csv
import gzip
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import run_phyclone as runner


def panel_fixture():
    return {"budget": {"validation_cpu_hours": 1, "pilot_cpu_hours": 1,
                       "validation_safety_limit_seconds": 300, "pilot_safety_limit_seconds": 60, "memory": "6g"},
            "seed_bundles": [{"bundle": 1, "phyclone": 1001}],
            "phyclone_settings": {"density": "beta-binomial", "precision": 400, "error_rate": 0.001,
                "grid_size": 101, "num_particles": 100, "thin": 1, "proposal": "semi-adapted",
                "num_samples_data_point": 1, "num_samples_prune_regraph": 1,
                "concentration_update": True, "concentration_value": 1.0, "subtree_update_prob": 0,
                "resample_threshold": 0.5, "high_loss_prob": 0.4,
                "outlier_configuration": {"status": "frozen-after-input-cross-check", "outlier_prob": 0.001}}}


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.patch = mock.patch.object(runner, "ROOT", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.temp.cleanup)
        self.panel = panel_fixture()
        self.mode = "estimated-pyclone-vi"
        self.variant = {"seed_bundle": 1, "burnin": 2, "num_iters": 10, "num_chains": 4}

    def case(self):
        metadata = {"case_id": "tiny", "dataset": "D1", "preprocessing_modes": [self.mode],
                    "universe": {"mutations": ["a", "b"], "samples": ["s"]},
                    "field_provenance": {f: {"source": "fixture.tsv", "rule": "synthetic observation"}
                                         for f in c.OBS_FIELDS if f != "provenance"}}
        observations = [{"dataset": "D1", "case_id": "tiny", "patient_id": "p", "tumour_id": "t",
                         "mutation_id": m, "sample_id": "s", "chrom": "1", "position": i,
                         "ref_allele": None, "alt_allele": None, "alt_counts": 0, "ref_counts": 10,
                         "depth": 10, "purity": 1, "major_cn": 1, "minor_cn": 1, "normal_cn": 2,
                         "status": "measured", "eligibility_reasons": [],
                         "provenance": {"source": "fixture.tsv", "row": i + 2}} for i, m in enumerate(("a", "b"))]
        directory = self.root / "data/canonical/tiny"
        c.write_case(directory, metadata, observations)
        artifact_dir = self.root / "data/derived/tiny" / self.mode / "bundle-1"
        artifact_dir.mkdir(parents=True)
        for name, content in {"data.tsv": c.input_bytes(metadata, observations),
                              "clusterer.tsv": c.input_bytes(metadata, observations),
                              "clusters.tsv": b"mutation_id\tcluster_id\na\t0\nb\t0\n",
                              "id_mapping.tsv": b"kind\texport_id\tcanonical_id\n",
                              "exclusions.json": b"{}\n"}.items():
            (artifact_dir / name).write_bytes(content)
        artifact = {"case_id": "tiny", "preprocessing_mode": self.mode, "seed_bundle": 1,
                    "canonical_hashes": {name: c.sha256(directory / name) for name in ("metadata.json", "observations.jsonl")},
                    "observation_allowlist": list(c.INPUT_FIELDS),
                    "files": {p.name: {"sha256": c.sha256(p), "preprocessing_mode": self.mode} for p in artifact_dir.iterdir()}}
        (artifact_dir / "artifact.json").write_text(json.dumps(artifact))
        return directory, artifact_dir, artifact

    def record(self, run_id="phyclone-tiny-validation-inference", inputs=None, command=None, settings=None):
        inputs = inputs or []
        digests = runner.checksum_tree(inputs)
        record = {"run_id": run_id, "command": command or ["phyclone", "run"], "seed": 1001,
                  "settings": settings or {"phase": "validation"}, "tool_commit": runner.native.PINNED_COMMIT,
                  "limits": {"cpus": "4", "memory": "6g", "timeout_seconds": 300},
                  "inputs": {"unchanged": True, "checksums_before": digests, "checksums_after": digests,
                             "mounts": {str(p.resolve()): f"/inputs/{p.name}" for p in inputs}},
                  "exit_status": 0, "elapsed_seconds": 1, "emulated": False,
                  "container_arch": "amd64", "host": {"os": "Linux", "arch": "amd64"}}
        path = self.root / "runs" / run_id / "execution.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(record))
        return path, record

    def test_completed_execution_reuse_requires_unchanged_inputs_and_allocation(self):
        source = self.root / "input.tsv"
        source.write_text("original")
        path, record = self.record(inputs=[source])
        with mock.patch.object(runner.subprocess, "run") as launch:
            runner.execute(self.panel, "validation", record["run_id"], [source], record["command"], record["settings"], 1001, 4)
            launch.assert_not_called()
            source.write_text("changed")
            with self.assertRaisesRegex(runner.CaseFailure, "inputs changed"):
                runner.execute(self.panel, "validation", record["run_id"], [source], record["command"], record["settings"], 1001, 4)
            source.write_text("original")
            record["limits"]["cpus"] = "1"
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(runner.CaseFailure, "resource limits"):
                runner.execute(self.panel, "validation", record["run_id"], [source], record["command"], record["settings"], 1001, 4)

    def test_execution_settings_and_pinned_commit_cannot_be_reused_as_other_runs(self):
        path, record = self.record()
        for field, value, message in (("seed", 9, "settings differ"), ("tool_commit", "foreign", "pinned PhyClone")):
            changed = copy.deepcopy(record)
            changed[field] = value
            path.write_text(json.dumps(changed))
            with self.subTest(field=field), self.assertRaisesRegex(runner.CaseFailure, message):
                runner.execute(self.panel, "validation", record["run_id"], [], record["command"], record["settings"], 1001, 4)

    def test_budget_reserves_cpu_allocation_and_never_launches_unfunded_job(self):
        self.panel["budget"]["validation_cpu_hours"] = 119 / 3600
        with mock.patch.object(runner.subprocess, "run") as launch:
            with self.assertRaisesRegex(runner.CaseFailure, "cannot fund"):
                runner.execute(self.panel, "validation", "new", [], ["phyclone"], {}, 1, 4)
            launch.assert_not_called()

    def test_fresh_validation_uses_harmonized_stage_caps(self):
        with mock.patch.object(runner.subprocess, "run") as launch:
            for stage, seconds in (("inference", "900"), ("extraction", "300")):
                with self.assertRaisesRegex(runner.CaseFailure, "wrapper could not start"):
                    runner.execute(self.panel, "validation", "new-" + stage, [], ["phyclone"], {}, 1, 1, stage=stage)
                args = launch.call_args.args[0]
                self.assertEqual(args[args.index("--timeout") + 1], seconds)

    def test_validation_replays_only_frozen_historical_or_current_cap(self):
        self.panel["budget"]["validation_safety_limit_seconds"] = 300
        path, record = self.record()
        with mock.patch.object(runner.subprocess, "run") as launch:
            for seconds in (300, 900):
                record["limits"]["timeout_seconds"] = seconds
                path.write_text(json.dumps(record))
                runner.execute(self.panel, "validation", record["run_id"], [], record["command"], record["settings"], 1001, 4)
            self.panel["budget"]["validation_safety_limit_seconds"] = 301
            record["limits"]["timeout_seconds"] = 301
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(runner.CaseFailure, "unrecognized validation execution cap"):
                runner.execute(self.panel, "validation", record["run_id"], [], record["command"], record["settings"], 1001, 4)
            launch.assert_not_called()

    def test_failure_classes_do_not_turn_missing_inputs_into_relationships(self):
        for status, reason, expected in ((124, "timeout", "timeout"), (137, None, "memory_limit"), (1, None, "numerical_failure")):
            record = {"inputs": {"unchanged": True}, "exit_status": status, "exit_reason": reason}
            self.assertEqual(runner.classify(record), expected)
        self.assertEqual(runner.classify({"inputs": {"unchanged": False}, "exit_status": 124,
                                         "exit_reason": "timeout"}), "invalid_output")
        with mock.patch("sys.stdout", new=io.StringIO()):
            result = runner.run_case(self.panel, {"panel_id": "absent"}, self.mode, self.variant)
        self.assertEqual(result["failure_class"], "unsupported_input")
        self.assertTrue(result["universe_unavailable"])
        self.assertIsNone(result["failure_coverage"])
        self.assertTrue((self.root / "runs" / result["run_id"] / "result.json").exists())

    def test_failed_case_retains_universe_and_cluster_forced_flag(self):
        self.case()
        with mock.patch.object(runner, "execute", side_effect=runner.CaseFailure("timeout", "fixture timeout")), \
                mock.patch("sys.stdout", new=io.StringIO()):
            result = runner.run_case(self.panel, {"panel_id": "tiny"}, self.mode, self.variant)
        self.assertEqual(result["failure_class"], "timeout")
        with gzip.open(self.root / "runs" / result["run_id"] / "pairs/failed.tsv.gz", "rt") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["unresolved_run_failed"], "1.0")
        self.assertEqual(rows[0]["cluster_forced"], "True")
        self.assertTrue(all(float(rows[0][state]) == 0 for state in c.STATES))

    def test_artifact_provenance_is_required_and_hashes_are_checked(self):
        case_dir, artifact_dir, original = self.case()
        self.assertEqual(runner.verify_artifact(artifact_dir, case_dir, self.mode), original)
        for alter in (lambda a: a.update(canonical_hashes={}), lambda a: a["files"].pop("data.tsv"),
                      lambda a: a.update(preprocessing_mode="synthetic-oracle"), lambda a: a.update(seed_bundle=2)):
            artifact = copy.deepcopy(original)
            alter(artifact)
            (artifact_dir / "artifact.json").write_text(json.dumps(artifact))
            with self.assertRaises(runner.CaseFailure):
                runner.verify_artifact(artifact_dir, case_dir, self.mode)
        (artifact_dir / "artifact.json").write_text(json.dumps(original))
        (artifact_dir / "data.tsv").write_text("changed")
        with self.assertRaisesRegex(runner.CaseFailure, "hash/mode"):
            runner.verify_artifact(artifact_dir, case_dir, self.mode)

    def test_native_commands_use_pinned_flags_and_chain_allocation(self):
        self.case()
        output = self.root / "runs/inference/out"
        output.mkdir(parents=True)
        with mock.patch.object(runner, "execute", return_value=output) as execute, \
                mock.patch.object(runner.native, "summarize", return_value={"failure_class": None}), \
                mock.patch("sys.stdout", new=io.StringIO()):
            result = runner.run_case(self.panel, {"panel_id": "tiny"}, self.mode, self.variant)
        self.assertIsNone(result["failure_class"])
        inference, summary = execute.call_args_list
        command = inference.args[4]
        self.assertEqual(command[command.index("--num-chains") + 1], "4")
        self.assertIn("--assign-loss-prob", command)
        self.assertNotIn("--error-rate", command)
        self.assertEqual(inference.args[-1], 4)
        self.assertEqual(inference.args[5]["error_rate"], 0.001)
        self.assertIn("--chains", summary.args[4][2])
        self.assertEqual(summary.args[-1], 1)

    def test_unfrozen_configuration_and_emulation_cannot_pass_gates(self):
        self.panel["phyclone_settings"]["outlier_configuration"]["status"] = "pending-task-3.1-cross-check"
        with self.assertRaisesRegex(runner.CaseFailure, "has not passed"):
            runner.settings_for(self.panel, self.variant, self.mode, False)
        with mock.patch.object(runner.platform, "system", return_value="Darwin"), \
                mock.patch.object(runner.subprocess, "run") as launch:
            self.assertFalse(runner.native_host())
            launch.assert_not_called()
        import run_in_env
        with mock.patch.object(runner.platform, "system", return_value="Linux"), \
                mock.patch.object(runner.platform, "machine", return_value="x86_64"), \
                mock.patch.dict(run_in_env.os.environ, {"BENCH_BACKEND": "apptainer"}), \
                mock.patch.object(run_in_env.shutil, "which", return_value="/usr/local/bin/apptainer"), \
                mock.patch.object(runner.subprocess, "run") as launch:
            self.assertTrue(runner.native_host())  # daemonless backend: no `docker info`
            launch.assert_not_called()
        run_id = "phyclone-tiny-pilot-inference"
        path, record = self.record(run_id=run_id, settings={"phase": "pilot"})
        record["limits"]["timeout_seconds"] = 60
        record["emulated"] = True
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(runner.CaseFailure, "native x86-64 Linux gate"):
            runner.execute(self.panel, "pilot", run_id, [], record["command"], record["settings"], 1001, 4)

    def test_seed_bundle_filter_runs_only_the_named_pilot_bundles(self):
        import input_policy_panel
        panel = {**self.panel, "cases": [{"panel_id": "tiny"}],
                 "pilot_variants": {"cases": ["tiny"], "seed_bundles": [1, 2, 3], "num_chains": [1, 4],
                                    "iterations": [{"burnin": 1, "num_iters": 2}]}}
        (self.root / "runs").mkdir()
        with mock.patch.object(input_policy_panel, "load_pilot", return_value=panel), \
                mock.patch.object(runner, "native_host", return_value=True), \
                mock.patch.object(runner, "run_case", return_value={"failure_class": None}) as run_case:
            self.assertEqual(runner.main(["pilot", "--case", "tiny", "--seed-bundle", "2"]), 0)
        self.assertEqual([call.args[3]["seed_bundle"] for call in run_case.call_args_list], [2, 2])
        self.assertEqual(sorted(call.args[3]["num_chains"] for call in run_case.call_args_list), [1, 4])

    def test_seed_bundle_is_refused_outside_the_pilot(self):
        with mock.patch("sys.stderr", new=io.StringIO()), self.assertRaises(SystemExit):
            runner.main(["validation", "--seed-bundle", "1"])


if __name__ == "__main__":
    unittest.main()
