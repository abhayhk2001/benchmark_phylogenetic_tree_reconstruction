"""Course statistics: one row per outcome, failures kept in denominators, re-attempts counted."""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import course_stats

CONFUSIONS = [{"prediction": "same_clone", "reference": "same_clone", "pairs": 6},
              {"prediction": "a_ancestor_b", "reference": "same_clone", "pairs": 2}]


class CourseStatsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "runs/course-shards").mkdir(parents=True)
        (self.root / "runs/evaluation-smoke").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def outcome(self, run_id, case_id, seed, failure=None, timeout=False, rss_kib=2048, scored=True):
        execution = {"elapsed_seconds": 100.0, "user_seconds": 90.0, "system_seconds": 5.0,
                     "peak_rss_kib": rss_kib, "image_id": "sha256:img", "tool_commit": "abc", "emulated": False,
                     "backend": "apptainer", "limits": {"cpus": "1", "memory": "6g", "timeout_seconds": 3600},
                     "host": {"cpu_model": "Xeon", "nproc": 2}}
        if timeout:
            execution["exit_reason"] = "timeout"
        stage = self.root / "runs" / f"{run_id}-inference"
        stage.mkdir()
        (stage / "execution.json").write_text(json.dumps(execution))
        result = {"run_id": run_id, "case_id": case_id, "preprocessing_mode": "synthetic-oracle",
                  "phase": "pilot", "seed": seed, "failure_class": failure, "input_policy": "v2",
                  "variant": {"num_chains": 1, "num_iters": 10000},
                  "native_summary": {"native_artifact_hashes": {"map.nwk": "f" * 64}},
                  "execution_records": [f"runs/{run_id}-inference/execution.json"]}
        (self.root / "runs" / run_id).mkdir()
        (self.root / "runs" / run_id / "result.json").write_text(json.dumps(result))
        if scored and failure is None:
            strata = {name: {"confusions": CONFUSIONS, "undefined_pairs": 0}
                      for name in ("all", "cluster_forced", "inferred")}
            (self.root / "runs/evaluation-smoke" / f"{run_id}.json").write_text(json.dumps(
                {"tables": {"map_pairs.tsv.gz": {"strata": strata, "reference_kind": "truth"}}}))

    def collect(self):
        output = self.root / "out"
        course_stats.collect(self.root, output)
        with open(output / "course_stats.csv") as handle:
            rows = {row["run_id"]: row for row in csv.DictReader(handle)}
        return rows, (output / "course_tables.md").read_text()

    def test_rows_scores_failures_and_reattempts(self):
        case = "D1-CONIPHER_No-Noise-LTXSIM001"
        self.outcome("phyclone-a", case, 1001)
        self.outcome("phyclone-b", case, 1002, failure="timeout", timeout=True)
        self.outcome("phyclone-c", case, 1003, rss_kib=7 * 1024 * 1024)
        self.outcome("pairtree-x", case, 1)  # out-of-scope tool: ignored
        (self.root / "runs/course-shards/phyclone-nonoise-a1.txt").write_text("phyclone-a\nphyclone-c\n")
        (self.root / "runs/course-shards/phyclone-nonoise-a2.txt").write_text("phyclone-b\nphyclone-c\n")
        rows, tables = self.collect()

        self.assertEqual(set(rows), {"phyclone-a", "phyclone-b", "phyclone-c"})
        self.assertEqual(tuple(next(iter(rows.values()))), course_stats.FIELDS)
        a, b, c = rows["phyclone-a"], rows["phyclone-b"], rows["phyclone-c"]
        self.assertEqual(a["accuracy_all"], "0.75")
        self.assertEqual(a["wall_seconds"], "100.0")
        self.assertEqual(a["cpu_seconds"], "95.0")
        self.assertEqual(a["cpu_model"], "Xeon")
        self.assertEqual(a["setting"], "chains=1 iters=10000")
        self.assertEqual((a["shard"], a["attempts"]), ("phyclone-nonoise-a1", "1"))
        self.assertEqual((c["shard"], c["attempts"]), ("phyclone-nonoise-a2", "2"))
        self.assertEqual(c["over_6gib"], "True")
        self.assertEqual((b["status"], b["exit_reason"], b["accuracy_all"]), ("timeout", "timeout", ""))
        # The timeout stays in the stability denominator: 3 runs, 2 validated, one distinct tree.
        self.assertIn("| phyclone | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | chains=1 iters=10000 | 3 | 2 | 1 |",
                      tables)
        self.assertIn("timeout=1", tables)
        self.assertIn("| 1 | 1 | timeout=1 |", tables)  # one over 6 GiB, one infra re-attempt

    def test_unscoreable_outcome_does_not_stop_scoring(self):
        from unittest import mock
        import evaluate
        self.outcome("phyclone-bad", "D1-CONIPHER_Noise-LTXSIM001", 1001, scored=False)
        self.outcome("phyclone-good", "D2-p2_wgs-p2", 1001, scored=False)

        def reference(case_id, root):
            if case_id.startswith("D1-"):
                raise ValueError("reference build failed")
            return Path("ref.tsv.gz")
        with mock.patch.object(evaluate, "_panel_reference", side_effect=reference), \
                mock.patch.object(evaluate, "smoke_outcome") as smoke:
            self.assertEqual(course_stats.score(self.root), 1)
        self.assertEqual(smoke.call_args.args[0].name, "phyclone-good")

    def test_never_writes_into_reports(self):
        with self.assertRaises(SystemExit):
            course_stats.main(["collect", "--root", str(self.root), "--output", str(self.root / "reports/x")])


if __name__ == "__main__":
    unittest.main()
