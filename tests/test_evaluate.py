import csv
import gzip
from itertools import combinations
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import evaluate as ev
import input_policy_panel as panel
import reference_pairs


def write_tsv(path, fields, rows):
    with gzip.open(path, "wt", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(fields)
        writer.writerows(rows)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.method = self.root / "method.tsv.gz"
        self.reference = self.root / "pairs.tsv.gz"
        self.metadata = {"dataset": "D1", "input_policy": "v2", "reference_kind": "truth",
                         "case_id": "tiny", "tumour_id": "tiny", "mutation_count": 3}

    def fixture(self, rows, *, identity="native_support", policy="v2", keys=None, historical=False):
        keys = keys or list(combinations("abc", 2))
        method_rows, reference_rows = [], []
        for key, (state, mass, unresolved, excluded, forced, reason, evidence) in zip(keys, rows, strict=True):
            method = (*key, *mass, unresolved, excluded, forced, "pairtree-tiny", "synthetic-oracle", identity,
                      "unconditional_sample_counts", policy)
            method_rows.append(method[:-1] if historical else method)
            reference_rows.append((*key, state, reason, evidence))
        write_tsv(self.method, ev.METHOD_FIELDS[:-1] if historical else ev.METHOD_FIELDS, method_rows)
        write_tsv(self.reference, ev.REFERENCE_FIELDS, reference_rows)
        self.reference.with_name("metadata.json").write_text(json.dumps(self.metadata))

    def score(self):
        return ev.score_pairs(self.method, self.reference)

    def test_exact_key_policy_and_stratum_checks(self):
        rows = [
            ("a_ancestor_b", (1, 0, 0, 0), 0, 0, False, "", ""),
            ("same_clone", (0, 0, 1, 0), 0, 0, True, "", ""),
            ("undefined", (0, 0, 0, 0), 1, 1, False, "truth_noise", ""),
        ]
        self.fixture(rows)
        strata = self.score()["strata"]
        self.assertEqual([strata[key]["pairs"] for key in ev.STRATA], [3, 1, 2])
        self.assertEqual(strata["all"]["defined_pairs"], 2)
        self.assertEqual(strata["inferred"]["undefined_reasons"], {"truth_noise": 1})
        self.assertAlmostEqual(strata["all"]["method_resolved_coverage"], 2 / 3)
        self.assertEqual(strata["all"]["accuracy_vs_coverage"]["0.50"]["coverage"], 1.0)
        with gzip.open(self.reference, "rt") as stream:
            reference = stream.read()
        with gzip.open(self.reference, "wt") as stream:
            stream.write(reference.replace("a\tc", "a\td"))
        with self.assertRaisesRegex(ValueError, "pair keys differ"):
            self.score()
        self.fixture(rows, policy="v1")
        with self.assertRaisesRegex(ValueError, "input policy mismatch"):
            self.score()
        self.metadata["input_policy"] = "v1"
        self.fixture(rows, historical=True)
        self.assertEqual(self.score()["input_policy"], "v1")

    def test_incomplete_or_repeated_keys_are_rejected(self):
        row = ("same_clone", (0, 0, 1, 0), 0, 0, True, "", "")
        self.fixture([row, row], keys=[("a", "b"), ("a", "c")])
        with self.assertRaisesRegex(ValueError, "fixed mutation universe"):
            self.score()
        self.fixture([row, row, row], keys=[("a", "b"), ("a", "b"), ("b", "c")])
        with self.assertRaisesRegex(ValueError, "canonical order"):
            self.score()

    def test_binary_and_fractional_ancestral_metrics(self):
        fractional = [
            ("a_ancestor_b", (0.6, 0, 0.2, 0), 0.2, 0, False, "", ""),
            ("b_ancestor_a", (0.25, 0.25, 0.5, 0), 0, 0, False, "", ""),
            ("same_clone", (0.1, 0.3, 0.6, 0), 0, 0, True, "", ""),
        ]
        self.fixture(fractional)
        result = self.score()["strata"]["all"]["ancestral"]
        self.assertAlmostEqual(result["expected_predicted_ancestors"], 1.5)
        self.assertAlmostEqual(result["true_positive_mass"], 0.85)
        self.assertAlmostEqual(result["precision"], 0.85 / 1.5)
        self.assertAlmostEqual(result["recall"], 0.85 / 2)
        self.assertAlmostEqual(result["f1"], 1.7 / 3.5)
        binary = [
            ("a_ancestor_b", (1, 0, 0, 0), 0, 0, False, "", ""),
            ("b_ancestor_a", (0, 0, 0, 0), 1, 0, False, "", ""),
            ("same_clone", (0, 1, 0, 0), 0, 0, True, "", ""),
        ]
        self.fixture(binary, identity="representative")
        result = self.score()["strata"]["all"]["ancestral"]
        self.assertEqual([result[key] for key in ("precision", "recall", "f1")], [0.5, 0.5, 0.5])

    def test_ancestral_empty_sets(self):
        self.metadata["mutation_count"] = 2
        for state, mass, precision, recall, f1, empty_both in (
            ("same_clone", (0, 0, 1, 0), None, None, 1.0, True),
            ("same_clone", (1, 0, 0, 0), 0.0, None, 0.0, False),
            ("a_ancestor_b", (0, 0, 1, 0), None, 0.0, 0.0, False),
        ):
            with self.subTest(state=state, mass=mass):
                self.fixture([(state, mass, 0, 0, False, "", "")], keys=[("a", "b")])
                result = self.score()["strata"]["all"]["ancestral"]
                self.assertEqual((result["precision"], result["recall"], result["f1"], result["empty_both"]),
                                 (precision, recall, f1, empty_both))
                self.assertEqual(result["precision_undefined"], precision is None)
                self.assertEqual(result["recall_undefined"], recall is None)
                empty_stratum = self.score()["strata"]["cluster_forced"]["ancestral"]
                self.assertEqual(empty_stratum["f1"], 1.0)
                self.assertEqual(empty_stratum["direction_scored_pairs"], 0)

    def test_complete_case_brier_has_no_renormalization(self):
        rows = [
            ("a_ancestor_b", (0.6, 0, 0.2, 0), 0.2, 0, False, "", ""),
            ("b_ancestor_a", (0.25, 0.25, 0.5, 0), 0, 0, False, "", ""),
            ("same_clone", (0, 0, 1, 0), 0, 0, True, "", ""),
        ]
        for identity, source in (("native_support", "native"), ("resampling_support", "resampling"),
                                 ("representative", "representative")):
            self.fixture(rows, identity=identity)
            brier = self.score()["strata"]["all"]["brier"]
            self.assertEqual(brier["support_source"], source)
            self.assertEqual(brier["value"], None if source == "representative" else 0.4375)
            self.assertEqual(brier["partially_unresolved_pairs"], 1)
            self.assertEqual(brier["complete_cases"], 2)
            self.assertAlmostEqual(brier["complete_case_coverage"], 2 / 3)

    def test_thresholds_bins_and_retention(self):
        rows = [
            ("a_ancestor_b", (0.95, 0, 0.05, 0), 0, 0, False, "", ""),
            ("b_ancestor_a", (0, 0, 0.70, 0), 0.30, 0, False, "", ""),
            ("same_clone", (0, 0, 0, 0), 1, 1, True, "", ""),
        ]
        self.fixture(rows)
        result = self.score()["strata"]["all"]
        for level, supported, accuracy, mutation_retention in (
            ("0.50", 2, 0.5, 1.0), ("0.70", 2, 0.5, 1.0),
            ("0.90", 1, 1.0, 2 / 3), ("0.95", 1, 1.0, 2 / 3),
        ):
            with self.subTest(level=level):
                curve = result["accuracy_vs_coverage"][level]
                self.assertEqual(curve["supported_pairs"], supported)
                self.assertAlmostEqual(curve["coverage"], supported / 3)
                self.assertEqual(curve["accuracy"], accuracy)
                self.assertAlmostEqual(curve["mutation_retention"], mutation_retention)
                self.assertEqual(curve["pair_retention"], curve["coverage"])
                self.assertEqual(curve["contributing_tumours"], 1)
        self.assertEqual(result["retained_pairs"], 2)
        self.assertEqual(result["retained_mutations"], 3)
        bins = result["calibration"]
        self.assertEqual(len(bins), 10)
        self.assertEqual(bins["0.7-0.8"], {"pairs": 1, "mean_support": 0.7, "accuracy": 0.0})
        self.assertEqual(bins["0.9-1.0"], {"pairs": 1, "mean_support": 0.95, "accuracy": 1.0})
        self.assertEqual(bins["0.0-0.1"], {"pairs": 1, "mean_support": 0.0, "accuracy": 0.0})

    def test_d2_binary_projection_and_patient_assay_groups(self):
        self.metadata.update(dataset="D2", reference_kind="restricted_reference", patient_id="p2",
                             configuration="WGS")
        self.fixture([
            ("same_clone", (0.3, 0.3, 0, 0.4), 0, 0, True, "", "co_occurrence_only"),
            ("a_ancestor_b", (0.8, 0, 0, 0.2), 0, 0, False, "", "directed"),
            ("undefined", (0, 0, 0, 1), 0, 0, False, "not_in_reference", ""),
        ])
        case = self.score()
        result = case["strata"]["all"]
        self.assertEqual(result["ancestral"]["true_ancestors"], 1)
        self.assertEqual(result["ancestral"]["expected_predicted_ancestors"], 0.8)
        self.assertEqual(result["reference_agreement_vs_coverage"]["0.50"]["reference_agreement"], 1.0)
        self.assertEqual(result["reference_agreement_vs_coverage"]["0.50"]["supported_pairs"], 2)
        self.assertIn("reference_agreement_bins", result)
        self.assertNotIn("calibration", result)
        self.assertIsNone(result["brier"]["value"])
        cases = [case, dict(case, case_id="targeted", configuration="WGS + Targeted"),
                 dict(case, patient_id="p3")]
        patients = ev.aggregate(cases, seed=5001)["patients"]
        self.assertEqual(set(patients), {"p2", "p3"})
        self.assertEqual(set(patients["p2"]), {"tiny", "targeted"})

    def test_equal_tumour_weights_and_paired_bootstrap(self):
        self.metadata["mutation_count"] = 2
        self.fixture([("same_clone", (0, 0, 1, 0), 0, 0, True, "", "")], keys=[("a", "b")])
        small = self.score()
        self.metadata.update(mutation_count=6, tumour_id="large", case_id="large")
        keys = list(combinations("abcdef", 2))
        self.fixture([("same_clone", (0, 0, 0, 1), 0, 0, True, "", "")] * len(keys), keys=keys)
        large = self.score()
        result = ev.aggregate([small, large], seed=5001)
        metric = result["strata"]["all"]["accuracy_vs_coverage"]["0.50"]["accuracy"]
        self.assertEqual(metric, {"mean": 0.5, "contributing_tumours": 2, "interval": "not_reported"})
        cases = [dict(small if i < 2 else large, tumour_id=str(i), case_id=str(i)) for i in range(5)]
        first = json.dumps(ev.aggregate(cases, seed=5001), sort_keys=True, allow_nan=False).encode()
        self.assertEqual(first, json.dumps(ev.aggregate(reversed(cases), seed=5001), sort_keys=True,
                                          allow_nan=False).encode())
        bootstrapped = json.loads(first)
        self.assertEqual(bootstrapped["resamples"], 2000)
        # Five draws with two correct tumours give a Binomial(5, 0.4) numerator.
        accuracy = bootstrapped["strata"]["all"]["accuracy_vs_coverage"]["0.50"]["accuracy"]
        self.assertEqual(accuracy, {"mean": 0.4, "contributing_tumours": 5, "interval": [0.0, 0.8]})
        point = ev.paired_differences(cases, list(reversed(cases)), seed=5001)
        difference = point["strata"]["all"]["accuracy_vs_coverage"]["0.50"]["accuracy"]
        self.assertEqual(difference, {"mean": 0.0, "contributing_tumours": 5, "interval": [0.0, 0.0]})

    def test_smoke_v2_one_record_with_representative_and_native_tables(self):
        run = self.root / "runs" / "pairtree-tiny"
        pairs = run / "pairs"
        pairs.mkdir(parents=True)
        self.metadata["mutation_count"] = 2
        rows = [("a_ancestor_b", (1, 0, 0, 0), 0, 0, False, "", "")]
        for identity in ("representative", "native_support"):
            self.fixture(rows, identity=identity, keys=[("a", "b")])
            self.method.replace(pairs / f"{identity}_pairs.tsv.gz")
        outcome = {"run_id": "pairtree-tiny", "case_id": "tiny", "failure_class": None,
                   "input_policy": "v2", "preprocessing_mode": "synthetic-oracle"}
        (run / "result.json").write_text(json.dumps(outcome))
        expected = self.root / "runs/evaluation-smoke/pairtree-tiny.json"
        self.assertEqual(ev.smoke_outcome(run, self.reference, root=self.root), expected)
        first = expected.read_bytes()
        self.assertEqual(set(json.loads(first)["tables"]), {"representative_pairs.tsv.gz", "native_support_pairs.tsv.gz"})
        ev.smoke_outcome(run, self.reference, root=self.root)
        self.assertEqual(first, expected.read_bytes())

    def test_smoke_panel_tracks_partial_results_and_reuses_only_matching_inputs(self):
        case = "D1-tiny"
        mode = "synthetic-oracle"
        manifest_path = self.root / panel.MANIFEST
        manifest_path.parent.mkdir()
        manifest_path.write_text(json.dumps({"outcomes": {
            "pairtree": [{"case_id": case, "mode": mode}], "fastbe": [{"case_id": case, "mode": mode}],
        }}))
        expected = {"expected_outcomes": 2, "recorded_outcomes": 0, "validated_outcomes": 0,
                    "completed_outcomes": 0}
        self.assertEqual(ev.smoke_panel(root=self.root), expected)

        record = {"run_id": "pairtree-tiny", "case_id": case, "preprocessing_mode": mode,
                  "input_policy": "v2", "phase": panel.PHASE, "failure_class": None}
        result_dir = self.root / "runs" / record["run_id"]
        pair_dir = result_dir / "pairs"
        pair_dir.mkdir(parents=True)
        (result_dir / "result.json").write_text(json.dumps(record))
        results_path = self.root / panel.RESULTS
        results_path.parent.mkdir()
        results_path.write_text(json.dumps({"outcomes": {"pairtree": [record]},
                                            "manifest_sha256": ev.sha256(manifest_path)}))
        for identity in ("representative", "native_support"):
            self.fixture([("a_ancestor_b", (1, 0, 0, 0), 0, 0, False, "", "")],
                         identity=identity, keys=[("a", "b")])
            self.method.replace(pair_dir / f"{identity}_pairs.tsv.gz")

        eval_path = self.root / "data/canonical-v2" / case / "evaluation/evaluation.json"
        eval_path.parent.mkdir(parents=True)
        evaluation = {"reference_context": {"case_id": case, "dataset": "D1", "unit": "CONIPHER_Noise",
                                            "tumour_id": "tiny", "input_policy": "v2", "mutation_ids": ["a", "b"]},
                      "source_files": [],
                      "truth_tree": {"nodes": [{"id": "root", "snvs": []}, {"id": "node1", "snvs": ["a"]},
                                              {"id": "node2", "snvs": ["b"]}],
                                     "edges": [{"parent": "root", "child": "node1"},
                                               {"parent": "node1", "child": "node2"}]}}
        eval_path.write_text(json.dumps(evaluation))
        expected.update(recorded_outcomes=1, validated_outcomes=1, completed_outcomes=1)
        self.assertEqual(ev.smoke_panel(root=self.root), expected)
        with (patch.object(reference_pairs, "build", side_effect=AssertionError("reference cache missed")),
              patch.object(ev, "score_pairs", side_effect=AssertionError("score cache missed"))):
            self.assertEqual(ev.smoke_panel(root=self.root), expected)

        evaluation["truth_tree"]["edges"][1]["parent"] = "root"
        eval_path.write_text(json.dumps(evaluation))
        with (patch.object(reference_pairs, "build", wraps=reference_pairs.build) as build,
              patch.object(ev, "score_pairs", wraps=ev.score_pairs) as score):
            self.assertEqual(ev.smoke_panel(root=self.root), expected)
        self.assertEqual(build.call_count, 1)
        self.assertEqual(score.call_count, 2)


if __name__ == "__main__":
    unittest.main()
