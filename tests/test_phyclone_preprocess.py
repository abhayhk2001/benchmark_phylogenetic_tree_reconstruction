import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import phyclone_preprocess as p


class PreprocessTests(unittest.TestCase):
    def test_cluster_boundary(self):
        good = [{"mutation_id": "a", "sample_id": s, "cluster_id": "1", "cellular_prevalence": "0.2"}
                for s in ("s1", "s2")]
        self.assertEqual(p.cluster_assignments(good, {"a"}, ["s1", "s2"]), {"a": "1"})
        for bad in (good[:1], good + [good[0]], [dict(good[0], sample_id="s3"), good[1]],
                    [good[0], dict(good[1], cluster_id="2")],
                    [dict(row, cellular_prevalence="nan") for row in good],
                    [dict(row, cellular_prevalence="-0.01") for row in good]):
            with self.subTest(bad=bad), self.assertRaises(p.PreprocessingError):
                p.cluster_assignments(bad, {"a"}, ["s1", "s2"])

    def test_archived_observed_prevalence_above_one_is_preserved(self):
        rows = [{"mutation_id": "a", "sample_id": "s", "cluster_id": "2",
                 "cellular_prevalence": "1.7226890756302522"}]
        self.assertEqual(p.cluster_assignments(rows, {"a"}, ["s"]), {"a": "2"})
        self.assertEqual(rows[0]["cellular_prevalence"], "1.7226890756302522")

    def test_oracle_only_consumes_partition(self):
        evaluation = {"truth_tree": {"nodes": [{"id": 2, "snvs": ["a", "b"],
                        "cellular_prev": [0.9], "clonal_prev": [0.8]}]}, "true_frequencies": [0.9]}
        before = p.oracle_rows(evaluation, {"a", "b"})
        altered = copy.deepcopy(evaluation)
        altered["truth_tree"]["nodes"][0]["cellular_prev"] = [0.001]
        altered["truth_tree"]["nodes"][0]["clonal_prev"] = [0.003]
        altered["true_frequencies"] = [0.001]
        self.assertEqual(before, p.oracle_rows(altered, {"a", "b"}))
        self.assertEqual(before, [{"mutation_id": "a", "cluster_id": "2"},
                                  {"mutation_id": "b", "cluster_id": "2"}])

    def test_oracle_does_not_invent_a_biological_clone_for_unassigned_noise(self):
        evaluation = {"truth_tree": {"nodes": [{"id": 2, "snvs": ["a"]},
                                                  {"id": -1, "snvs": ["noise"]}]}}
        excluded = {}
        self.assertEqual(p.oracle_rows(evaluation, {"a", "noise"}, excluded=excluded),
                         [{"mutation_id": "a", "cluster_id": "2"}])
        self.assertEqual(excluded, {"noise": {"stage": "preprocessing", "reasons": ["oracle_truth_noise"]}})
        self.assertEqual(p.oracle_rows(evaluation, {"a"}), [{"mutation_id": "a", "cluster_id": "2"}])

    def test_sensitivity_selected_samples_and_omega(self):
        obs = [{"mutation_id": "a", "sample_id": s, "alt_counts": alt, "depth": 10,
                "purity": 1, "major_cn": 1, "minor_cn": 1, "normal_cn": 2}
               for s, alt in (("s1", 2), ("s2", 9))]
        with tempfile.TemporaryDirectory() as temp:
            mapping = p.sensitivity_inputs(obs, ["s1"], Path(temp))
            self.assertEqual(mapping, {"s0": "a"})
            row = p.table(Path(temp) / "sensitivity.ssm")[0]
            self.assertEqual(row["var_reads"], "2")
            self.assertEqual(row["total_reads"], "10")
            self.assertEqual(row["var_read_prob"], "0.5")


if __name__ == "__main__":
    unittest.main()
