import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import derived_inputs as d
import phyclone_preprocess as pp
from test_canonical import fixture


class DerivedInputsTests(unittest.TestCase):
    def test_hand_calculated_frequencies(self):
        _, observations = fixture()
        cases = [
            ({"alt_counts": 25, "ref_counts": 75, "depth": 100}, 0.5),
            ({"alt_counts": 2, "ref_counts": 98, "depth": 100, "purity": 0.1}, 0.4),
            ({"alt_counts": 15, "ref_counts": 85, "depth": 100, "purity": 0.5,
              "major_cn": 3, "minor_cn": 1}, 0.9),
            ({"alt_counts": 30, "ref_counts": 70, "depth": 100, "purity": 0.8,
              "major_cn": 6, "minor_cn": 2}, 2.55),
            ({}, 0.0),
            ({"alt_counts": 50000000, "ref_counts": 50000000, "depth": 100000000, "purity": 0.7}, 10 / 7),
        ]
        for changes, expected in cases:
            with self.subTest(changes=changes):
                result = d.estimate(dict(observations[0], **changes))
                self.assertAlmostEqual(result["mut_copy"], expected)
                self.assertAlmostEqual(result["ccf_obs"], min(1, expected))
                self.assertEqual(result["ccf_obs"], result["ccf_phylo"])
                self.assertEqual(result["clipped"], expected > 1)
                self.assertIsNone(result["reason"])

    def test_unsupported_observations_are_not_imputed(self):
        _, observations = fixture()
        cases = [
            ({"status": "missing", "alt_counts": None, "ref_counts": None, "depth": None}, "missing_sample"),
            ({"alt_counts": 0, "ref_counts": 0, "depth": 0}, "zero_depth"),
            ({"purity": None}, "missing_purity"),
            ({"major_cn": 1.5}, "unsupported_cn"),
            ({"normal_cn": None}, "unsupported_cn"),
            ({"major_cn": 0, "minor_cn": 0}, "zero_total_cn"),
        ]
        for changes, reason in cases:
            with self.subTest(reason=reason):
                result = d.estimate(dict(observations[0], **changes))
                self.assertEqual(result["reason"], reason)
                self.assertFalse(result["clipped"])
                self.assertIsNone(result["mut_copy"])
                self.assertIsNone(result["ccf_obs"])
                self.assertIsNone(result["ccf_phylo"])

    def test_invalid_counts_and_purity_fail_at_boundary(self):
        _, observations = fixture()
        for changes in ({"depth": 11}, {"alt_counts": -1}, {"alt_counts": True},
                        {"purity": 0}, {"purity": float("nan")}, {"status": "other"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                d.estimate(dict(observations[0], **changes))

    def test_artifact_repeat_hash_clipping_and_reuse_guard(self):
        metadata, observations = fixture()
        observations[0].update(alt_counts=10, ref_counts=0)
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            c.write_case(base / "case", metadata, observations)
            first = d.prepare(base / "case", output=base / "first")
            second = d.prepare(base / "case", output=base / "second")
            for name in ("frequencies.tsv", "artifact.json"):
                self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())
            self.assertEqual(d.prepare(base / "case", output=first), first)
            artifact = json.loads((first / "artifact.json").read_text())
            self.assertEqual(artifact["clipped_observations"], 1)
            self.assertEqual(artifact["files"]["frequencies.tsv"]["sha256"], c.sha256(first / "frequencies.tsv"))
            (first / "frequencies.tsv").write_text("changed")
            with self.assertRaisesRegex(ValueError, "retain"):
                d.prepare(base / "case", output=first)

    def test_evaluation_and_archived_fields_never_affect_derived_or_existing_exports(self):
        metadata, observations = fixture()
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            case = base / "case"
            c.write_case(case, metadata, observations, {"truth_tree": {"nodes": [{"id": "1", "snvs": ["a", "b"]}]}})
            canonical_before = {name: (case / name).read_bytes() for name in ("metadata.json", "observations.jsonl")}
            old_input = c.input_bytes(metadata, observations)
            for name in ("phyclone.tsv", "clusterer.tsv"):
                (base / name).write_bytes(old_input)
            sensitivity = base / "sensitivity"
            sensitivity.mkdir()
            pp.sensitivity_inputs(observations, metadata["universe"]["samples"], sensitivity)
            old_sensitivity = {p.name: p.read_bytes() for p in sensitivity.iterdir()}
            before = d.prepare(case, output=base / "before")
            self.assertEqual(canonical_before, {name: (case / name).read_bytes() for name in canonical_before})
            perturbed = copy.deepcopy(observations)
            for row in perturbed:
                row.update(MUT_COPY=999, CCF_OBS=-999, CCF_PHYLO=999, true_frequency=0.123)
            (case / "observations.jsonl").write_text("".join(json.dumps(row) + "\n" for row in perturbed))
            (case / "evaluation/evaluation.json").write_text(json.dumps({"truth_tree": {"nodes": [{"id": "1", "snvs": ["a", "b"]}]},
                "true_frequencies": [0.99], "noise_labels": [True], "reference_tree": "different"}))
            after = d.prepare(case, output=base / "after")
            for name in ("frequencies.tsv", "artifact.json"):
                self.assertEqual((before / name).read_bytes(), (after / name).read_bytes())
            for name in ("phyclone.tsv", "clusterer.tsv"):
                self.assertEqual((base / name).read_bytes(), c.input_bytes(*c.read_case(case)))
            pp.sensitivity_inputs(perturbed, metadata["universe"]["samples"], sensitivity)
            self.assertEqual(old_sensitivity, {p.name: p.read_bytes() for p in sensitivity.iterdir()})
            evaluation = json.loads((case / "evaluation/evaluation.json").read_text())
            self.assertEqual(pp.oracle_rows(evaluation, set("ab")),
                             [{"mutation_id": mutation, "cluster_id": "1"} for mutation in "ab"])


if __name__ == "__main__":
    unittest.main()
