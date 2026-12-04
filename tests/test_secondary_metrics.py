import json
from pathlib import Path
import tempfile
import unittest

from test_count_bootstrap import observation

import execution_summary
import secondary_metrics as metrics


def tree(parents, assignments):
    return {"root": "0", "parents": parents, "assignments": assignments}


class SecondaryMetricsTests(unittest.TestCase):
    def test_common_fit_refits_exactly_the_same_records(self):
        rows = [observation("a", "s", 40, 100, 0), observation("b", "s", 20, 100, 1)]
        representatives = {"first": tree({"1": "0"}, {"a": "1", "b": "1"}),
                           "second": tree({"1": "0"}, {"a": "1"})}
        fit = metrics.read_count_fit(representatives, rows, input_policy="v2")
        self.assertEqual(fit["common_records"], 1)
        first, second = [result["common"] for result in fit["methods"].values()]
        self.assertEqual(first, second)
        # Binomial mass of 40 out of 100 at its maximum-likelihood p = 0.4.
        import math
        expected = math.log(math.comb(100, 40)) + 40 * math.log(0.4) + 60 * math.log(0.6)
        self.assertAlmostEqual(first["loglik_per_mutation"], expected)
        self.assertEqual(fit["methods"]["first"]["all_retained"]["observations"], 2)

    def test_mae_and_v_measure(self):
        truth = {("a", "s"): 0.75, ("b", "s"): 0.5, ("c", "s"): 0.1}
        predicted = {("a", "s"): 0.5, ("b", "s"): 0.5625}
        self.assertEqual(metrics.ccf_mae(predicted, truth)["mae"], 0.15625)
        self.assertEqual(metrics.ccf_mae(predicted, truth)["coverage"], 2 / 3)
        self.assertEqual(metrics.ccf_mae(None, truth), {"status": "not_applicable"})
        known = {"a": "A", "b": "A", "c": "B", "d": "B"}
        merged = {m: "one" for m in known}
        self.assertEqual(metrics.v_measure(known, known)["v_measure"], 1)
        self.assertEqual(metrics.v_measure(merged, known)["v_measure"], 0)
        split = {m: m for m in known}
        self.assertAlmostEqual(metrics.v_measure(split, known)["v_measure"], 2 / 3)

    def test_compatibility_and_seed_stability(self):
        first = tree({"1": "0", "2": "1"}, {"a": "1", "b": "2"})
        second = tree({"1": "0", "2": "0"}, {"a": "1", "b": "2"})
        diagnostic = metrics.frequency_compatibility(first, {("a", "s"): 0.8, ("b", "s"): 0.7})
        self.assertEqual(diagnostic["identity"], "compatibility_diagnostic")
        self.assertEqual(diagnostic["violation_mass"], 0)
        result = metrics.seed_stability("ab", [first, second, first], deterministic=False,
                                        run_id="toy", mode="synthetic-oracle", clusters={}, excluded={})
        self.assertEqual(result["distinct_representative_topologies"], 2)
        row, = result["rows"]
        self.assertEqual(row["winner_agreement"], 2 / 3)
        self.assertEqual(metrics.seed_stability("ab", [first], deterministic=True, run_id="toy",
                                                mode="synthetic-oracle", clusters={}, excluded={}),
                         {"status": "not_applicable"})

    def test_execution_summary_separates_emulated_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, emulated in enumerate((False, True)):
                path = root / "runs" / str(index) / "execution.json"
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps({"image": "bench/pairtree:latest", "exit_status": 124 if emulated else 0,
                                            "emulated": emulated, "elapsed_seconds": 10, "user_seconds": 5,
                                            "system_seconds": 1, "peak_rss_kib": 42, "container_arch": "amd64",
                                            "host": {"os": "Linux", "arch": "amd64"}}))
            summary = execution_summary.summarize(root)
            self.assertEqual(summary["execution_records"], 2)
            group, = summary["groups"]
            self.assertEqual(group["failure_classes"], {"timeout": 1, "validated": 1})
            self.assertEqual(group["execution_resources"]["wall_seconds"], 20)
            self.assertEqual(group["native_sizing"]["wall_seconds"], 10)
            self.assertEqual(group["native_sizing"]["cpu_hours"], 6 / 3600)
