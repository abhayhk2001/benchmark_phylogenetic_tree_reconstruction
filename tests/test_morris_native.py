"""Native tree mapping uses explicit best-score selection and named support."""
import copy
import csv
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import morris_adapter as adapter


CLUSTERS = {"a": "1", "b": "2", "c": "1", "d": "3"}
MAPPINGS = [{"kind": "mutation", "export_id": f"s{i}", "canonical_id": m, "node_id": n}
            for i, (m, n) in enumerate(CLUSTERS.items())]
NATIVE = {"tool": "pairtree", "struct": [[0, 0, 0], [0, 1, 0]], "count": [100, 1],
          "llh": [-1., 0.], "prob": [.8, .2], "phi": [[[1], [.5], [.4], [.1]]] * 2,
          "clusters": [["s0", "s2"], ["s1"], ["s3"]], "garbage": [], "accept_rate": [.5]}


class MorrisNativeTests(unittest.TestCase):
    def map(self, value=None, tool="pairtree"):
        return adapter.map_native(copy.deepcopy(value or NATIVE), MAPPINGS, CLUSTERS, {"e": "missing"}, tool=tool)

    def test_explicit_nonzero_representative_and_all_states(self):
        native = copy.deepcopy(NATIVE)
        native["prob"] = [.2, .8]
        mapped = self.map(native)
        self.assertEqual(mapped["representative_index"], 1)
        self.assertFalse(mapped["index_zero_is_representative"])
        rows = {(r["mutation_a"], r["mutation_b"]): r for r in c.pair_rows(
            list("abcde"), [mapped["representative"]], clusters=CLUSTERS, excluded={"e": "missing"},
            run_id="fixture", mode="synthetic-oracle", identity="representative")}
        for pair, state in ((("a", "b"), "a_ancestor_b"), (("b", "c"), "b_ancestor_a"),
                            (("a", "c"), "same_clone"), (("a", "d"), "separate_branches")):
            self.assertEqual(rows[pair][state], 1)
        self.assertEqual(rows["a", "e"]["unresolved_excluded"], 1)
        self.assertEqual(mapped["representative"]["parents"]["3"], "0")

    def test_pairtree_probability_and_llh_are_distinct(self):
        result = self.map()
        self.assertEqual(result["representative_index"], 0)
        self.assertFalse(result["argmax_prob_equals_argmax_llh"])
        self.assertEqual(result["normalization"], "pairtree_documented_tree_probability")

    def test_orchard_tie_preserves_native_order(self):
        native = copy.deepcopy(NATIVE)
        native["tool"] = "orchard"
        self.assertEqual(self.map(native, "orchard")["representative_index"], 1)
        native.update(tool="orchard", llh=[1., 1.], prob=[.1, .9])
        result = self.map(native, "orchard")
        self.assertEqual(result["representative_index"], 0)
        self.assertTrue(result["representative_tie"])
        self.assertEqual(result["normalization"], "orchard_approximate_candidate_support")

    def test_duplicate_candidates_aggregate_support(self):
        native = copy.deepcopy(NATIVE)
        native["struct"][1] = native["struct"][0]
        result = self.map(native)
        self.assertEqual(result["duplicate_structures"], 1)
        self.assertEqual(len(result["trees"]), 1)
        self.assertAlmostEqual(result["trees"][0]["weight"], 1)

    def test_cycles_unknown_nodes_and_cluster_changes_fail(self):
        for field, value in (("struct", [[2, 1, 0], [0, 1, 0]]),
                             ("struct", [[0, 4, 0], [0, 1, 0]]),
                             ("clusters", [["s0"], ["s1", "s2"], ["s3"]]),
                             ("garbage", ["s0"])):
            native = copy.deepcopy(NATIVE)
            native[field] = value
            with self.subTest(field=field), self.assertRaises(adapter.AdapterError) as caught:
                self.map(native)
            self.assertEqual(caught.exception.failure_class, "invalid_output")

    def test_bad_weights_keep_representative_but_no_support(self):
        for weights in ((-.1, 1.1), (None, .2), (.4, .4), (1e308, 1e308)):
            native = copy.deepcopy(NATIVE)
            native["prob"] = list(weights)
            result = self.map(native)
            self.assertEqual(result["failure_class"], "incomplete_uncertainty_extraction")
            self.assertIn("representative", result)
            self.assertEqual(result["trees"], [])

    def test_export_mass_coverage_forced_and_inferred(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case, prepared = root / "case", root / "prepared"
            prepared.mkdir()
            # The native exporter only needs the fixed canonical universe.
            from test_canonical import fixture
            meta, obs = fixture()
            meta["universe"]["mutations"] = list("abcde")
            obs = [dict(obs[0], mutation_id=m, position=i) for i, m in enumerate("abcde")]
            c.write_case(case, meta, obs)
            (prepared / "artifact.json").write_text(json.dumps({"case_id": "tiny", "preprocessing_mode": "synthetic-oracle",
                "input_clusters": CLUSTERS, "exclusions": {"e": "missing"},
                "variant_codes": {r["canonical_id"]: r["export_id"] for r in MAPPINGS}}))
            with (prepared / "id_mapping.tsv").open("w") as fh:
                writer = csv.DictWriter(fh, fieldnames=list(MAPPINGS[0]), delimiter="\t")
                writer.writeheader(); writer.writerows(MAPPINGS)
            summary = adapter.export_pairs(case, prepared, NATIVE, root / "pairs", "fixture", tool="pairtree")
            self.assertEqual(summary["representative_coverage"]["pairs"], 10)
            self.assertEqual(summary["representative_coverage"]["cluster_forced_pairs"], 1)
            self.assertEqual(summary["representative_coverage"]["inferred_pairs"], 9)
            self.assertAlmostEqual(summary["support_coverage"]["resolved_coverage"], .6)
            with gzip.open(root / "pairs/native_support_pairs.tsv.gz", "rt") as fh:
                rows = list(csv.DictReader(fh, delimiter="\t"))
            self.assertAlmostEqual(float(rows[0]["a_ancestor_b"]), .2)
            self.assertEqual(rows[0]["normalization"], "pairtree_documented_tree_probability")
            invalid = dict(NATIVE, prob=[None, .2])
            summary = adapter.export_pairs(case, prepared, invalid, root / "pairs", "fixture", tool="pairtree")
            self.assertEqual(summary["failure_class"], "incomplete_uncertainty_extraction")
            self.assertTrue((root / "pairs/representative_pairs.tsv.gz").exists())
            self.assertFalse((root / "pairs/native_support_pairs.tsv.gz").exists())


if __name__ == "__main__":
    unittest.main()
