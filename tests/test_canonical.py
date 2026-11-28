import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c


def fixture():
    metadata = {"case_id": "tiny", "dataset": "D1", "universe": {"mutations": ["a", "b"], "samples": ["s"]},
                "field_provenance": {f: {"source": "input.tsv", "rule": "direct or declared fixture constant"}
                                     for f in c.OBS_FIELDS if f != "provenance"}}
    observations = [{"dataset": "D1", "case_id": "tiny", "patient_id": "p", "tumour_id": "t",
                     "mutation_id": m, "sample_id": "s", "chrom": "1", "position": i,
                     "ref_allele": None, "alt_allele": None, "alt_counts": 0, "ref_counts": 10,
                     "depth": 10, "purity": 1.0, "major_cn": 1, "minor_cn": 1, "normal_cn": 2,
                     "status": "measured", "eligibility_reasons": [],
                     "provenance": {"source": "input.tsv", "row": i + 2}} for i, m in enumerate(("a", "b"))]
    return metadata, observations


class CanonicalTests(unittest.TestCase):
    def test_native_support_stays_bounded_when_weights_accumulate_roundoff(self):
        tree = {"root": "root", "parents": {"parent": "root", "child": "parent"},
                "assignments": {"a": "parent", "b": "child"}, "weight": 0.05}
        rows = list(c.weighted_pair_rows("ab", [tree] * 20, clusters={}, excluded={},
            run_id="roundoff", mode="synthetic-oracle", identity="native_support", normalization="weighted"))
        self.assertEqual(rows[0]["a_ancestor_b"], 1.0)
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(c.write_pairs(Path(directory) / "pairs.tsv.gz", rows)["resolved_coverage"], 1.0)

    def test_saved_pairtree_v2_support_writes_despite_subset_roundoff(self):
        # 43 native trees whose subset sum exceeded the accepted total (a_ancestor_b = 1 + 4e-16).
        fixture = json.loads((Path(__file__).parent / "fixtures/pairtree_v2_weight_roundoff.json").read_text())
        rows = list(c.weighted_pair_rows(fixture["universe"], fixture["trees"], clusters={}, excluded={},
            run_id="roundoff", mode="synthetic-oracle", identity="native_support", normalization="weighted"))
        self.assertTrue(all(0 <= rows[0][state] <= 1 for state in c.STATES))
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(c.write_pairs(Path(directory) / "pairs.tsv.gz", rows)["pairs"], 1)

    def test_count_boundaries(self):
        for field, value in (("alt_counts", -1), ("ref_counts", 2.5), ("depth", 11), ("alt_counts", True)):
            with self.subTest(field=field, value=value):
                meta, obs = fixture()
                obs[0][field] = value
                with self.assertRaisesRegex(ValueError, "tiny/a/s"):
                    c.input_bytes(meta, obs)

    def test_duplicate_reports_both_rows(self):
        meta, obs = fixture()
        duplicate = copy.deepcopy(obs[0])
        duplicate["provenance"]["row"] = 99
        with self.assertRaisesRegex(ValueError, "first source=.*2.*source=.*99"):
            c.validate_case(meta, obs + [duplicate])

    def test_cn_and_purity_rejected_without_rounding(self):
        for field, value in (("major_cn", 1.5), ("normal_cn", -1), ("minor_cn", 2),
                             ("purity", 0), ("purity", 1.01), ("purity", float("nan"))):
            meta, obs = fixture()
            obs[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                c.validate_case(meta, obs)

    def test_ambiguous_joins_never_pick_first(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            c.unique_join([{"segment": 1}, {"segment": 2}], context="tiny/a/s CN")
        self.assertEqual(c.unique_join([1], context="sample"), 1)

    def test_missing_is_not_observed_zero_and_universe_stays_fixed(self):
        meta, obs = fixture()
        obs[1].update(status="missing", alt_counts=None, ref_counts=None, depth=None,
                      eligibility_reasons=["not_measured"])
        c.validate_case(meta, obs)
        self.assertIn(b"a\ts\t10\t0", c.input_bytes(meta, obs))
        self.assertNotIn(b"b\ts", c.input_bytes(meta, obs))
        self.assertEqual(meta["universe"]["mutations"], ["a", "b"])
        self.assertEqual(c.exclusions(obs)["b"]["reasons"], ["missing_sample", "not_measured"])
        obs[1]["alt_counts"] = 0
        with self.assertRaisesRegex(ValueError, "null counts"):
            c.validate_case(meta, obs)

    def test_complete_grid_and_provenance_required(self):
        meta, obs = fixture()
        with self.assertRaisesRegex(ValueError, "coverage"):
            c.validate_case(meta, obs[:1])
        del meta["field_provenance"]["purity"]
        with self.assertRaisesRegex(ValueError, "purity"):
            c.validate_case(meta, obs)

    def test_major_zero_excludes_whole_mutation(self):
        meta, obs = fixture()
        obs[0]["major_cn"] = obs[0]["minor_cn"] = 0
        self.assertEqual(c.exclusions(obs)["a"]["reasons"], ["major_cn_zero"])
        self.assertNotIn(b"a\ts", c.input_bytes(meta, obs))

    def test_evaluation_leakage_and_stable_roundtrip(self):
        meta, obs = fixture()
        with tempfile.TemporaryDirectory() as temp:
            c.write_case(temp, meta, obs, {"true_clusters": {"a": 1}, "true_frequencies": [0.99]})
            before = c.input_bytes(*c.read_case(temp))
            for export_name in ("phyclone", "clusterer"):
                Path(temp, "evaluation/evaluation.json").write_text(json.dumps({"true_clusters": {"a": 999},
                    "true_frequencies": [0.01], "reference_tree": "different", "noise_labels": [True]}))
                self.assertEqual(before, c.input_bytes(*c.read_case(temp)), export_name)
            self.assertEqual(c.read_case(temp), (meta, obs))
            self.assertNotIn(b"true_", before)

    def test_pair_states_mass_forcing_and_partial_representation(self):
        tree = {"root": "root", "parents": {"x": "root", "y": "x", "z": "root"},
                "assignments": {"a": "x", "b": "y", "c": "x", "d": "z", "e": "-1"}, "count": 3}
        rows = list(c.pair_rows(list("abcdef"), [tree], clusters={"a": "1", "c": "1"}, excluded={},
                    run_id="r", mode="synthetic-oracle", identity="native_support", denominator=4))
        pairs = {(r["mutation_a"], r["mutation_b"]): r for r in rows}
        self.assertEqual(pairs["a", "b"]["a_ancestor_b"], 0.75)
        self.assertEqual(pairs["b", "c"]["b_ancestor_a"], 0.75)
        self.assertEqual(pairs["a", "c"]["same_clone"], 0.75)
        self.assertTrue(pairs["a", "c"]["cluster_forced"])
        self.assertEqual(pairs["a", "d"]["separate_branches"], 0.75)
        self.assertEqual(pairs["a", "e"]["unresolved_lost_or_outlier"], 0.75)
        self.assertEqual(pairs["a", "f"]["unresolved_excluded"], 0.75)
        self.assertEqual(pairs["a", "b"]["unresolved_run_failed"], 0.25)
        with tempfile.TemporaryDirectory() as temp:
            coverage = c.write_pairs(Path(temp) / "pairs.tsv.gz", iter(rows))
            self.assertEqual(coverage["pairs"], 15)
            self.assertEqual(coverage["cluster_forced_pairs"], 1)
            self.assertAlmostEqual(coverage["resolved_coverage"], 6 * 0.75 / 15)
            rows[0]["same_clone"] = 1
            with self.assertRaisesRegex(ValueError, "mass"):
                c.write_pairs(Path(temp) / "bad.tsv", iter(rows))

    def test_failed_and_excluded_pairs_preserve_denominators(self):
        rows = list(c.pair_rows(["a", "b", "c"], [], clusters={}, excluded={"c": "missing"},
                    run_id="r", mode="estimated-pyclone-vi", identity="map", denominator=1))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["unresolved_run_failed"], 1)
        self.assertEqual(rows[1]["unresolved_excluded"], 1)

    def test_one_cluster_coverage_distinguishes_universe_and_retained_denominators(self):
        tree = {"root": "r", "parents": {"x": "r"}, "assignments": {"a": "x", "b": "x"}, "count": 1}
        kwargs = dict(clusters={"a": "1", "b": "1"}, excluded={"c": "missing"},
                      run_id="r", mode="estimated-pyclone-vi", identity="representative")
        with tempfile.TemporaryDirectory() as temp:
            coverage = c.write_pairs(Path(temp) / "pairs.tsv", c.pair_rows("abc", [tree], **kwargs))
            self.assertEqual(coverage["pairs"], 3)
            self.assertEqual(coverage["cluster_forced_pairs"], 1)
            self.assertEqual(coverage["inferred_pairs"], 2)
            self.assertEqual(coverage["cluster_forced_coverage"], 1)
            self.assertEqual(coverage["inferred_coverage"], 0)
            self.assertFalse(coverage["inferred_denominator_zero"])
            self.assertEqual(coverage["inferred_retained_pairs"], 0)
            self.assertTrue(coverage["inferred_retained_denominator_zero"])
            coverage = c.write_pairs(Path(temp) / "pairs.tsv", c.pair_rows("ab", [tree], **kwargs))
            self.assertIsNone(coverage["inferred_coverage"])
            self.assertTrue(coverage["inferred_denominator_zero"])

    def test_deterministic_pair_compression_does_not_encode_time_or_filename(self):
        kwargs = dict(clusters={}, excluded={}, run_id="r", mode="synthetic-oracle", identity="failed", denominator=1)
        with tempfile.TemporaryDirectory() as temp:
            paths = [Path(temp) / name for name in ("first.tsv.gz", "second.tsv.gz")]
            for path in paths:
                c.write_pairs(path, c.pair_rows("ab", [], **kwargs), deterministic=True)
            self.assertEqual(paths[0].read_bytes(), paths[1].read_bytes())

    def test_unresolved_components_and_labels_are_validated(self):
        row = next(c.pair_rows(["a", "b"], [], clusters={}, excluded={}, run_id="r",
                              mode="estimated-pyclone-vi", identity="failed", denominator=1))
        with tempfile.TemporaryDirectory() as temp:
            bad = dict(row, unresolved_excluded=-0.5, unresolved_run_failed=1.5)
            with self.assertRaisesRegex(ValueError, "reason"):
                c.write_pairs(Path(temp) / "bad.tsv", [bad])
            bad = dict(row, unresolved_reason="lost_or_outlier")
            with self.assertRaisesRegex(ValueError, "reason"):
                c.write_pairs(Path(temp) / "bad.tsv", [bad])

    def test_invalid_tree_cannot_be_summarized(self):
        for tree in ({"root": "r", "parents": {"a": "b", "b": "a"}, "assignments": {}},
                     {"root": "r", "parents": {"a": "r"}, "assignments": {"m": "r"}}):
            with self.assertRaises(ValueError):
                c.validate_tree(tree)


if __name__ == "__main__":
    unittest.main()
