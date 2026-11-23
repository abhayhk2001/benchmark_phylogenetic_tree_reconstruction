"""Weighted support keeps the existing integer-mass wire format unchanged."""
import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c


FIRST = {"root": "0", "parents": {"1": "0", "2": "1", "3": "0"},
         "assignments": {"a": "1", "b": "2", "c": "1", "d": "3", "e": "-1"}, "count": 3}
ARGS = dict(clusters={"a": "1", "c": "1"}, excluded={}, run_id="fixture",
            mode="synthetic-oracle", identity="native")


class WeightedPairTests(unittest.TestCase):
    def trees(self):
        first = dict(copy.deepcopy(FIRST), weight=.75)
        second = dict(copy.deepcopy(FIRST), weight=.25)
        second["parents"]["2"] = "0"
        second["assignments"]["e"] = "3"
        return [first, second]

    def test_hand_weighted_states_exclusions_and_coverage(self):
        rows = list(c.weighted_pair_rows(list("abcdef"), self.trees(), **ARGS,
                                        normalization="fixture_weights"))
        pairs = {(r["mutation_a"], r["mutation_b"]): r for r in rows}
        self.assertEqual(pairs["a", "b"]["a_ancestor_b"], .75)
        self.assertEqual(pairs["a", "b"]["separate_branches"], .25)
        self.assertEqual(pairs["b", "c"]["b_ancestor_a"], .75)
        self.assertEqual(pairs["a", "c"]["same_clone"], 1)
        self.assertTrue(pairs["a", "c"]["cluster_forced"])
        self.assertEqual(pairs["a", "e"]["unresolved_lost_or_outlier"], .75)
        self.assertEqual(pairs["a", "f"]["unresolved_excluded"], 1)
        for row in rows:
            self.assertAlmostEqual(sum(row[s] for s in c.STATES) + row["unresolved"], 1)
        with tempfile.TemporaryDirectory() as temp:
            summary = c.write_pairs(Path(temp) / "pairs.tsv", rows)
        self.assertEqual(summary["pairs"], 15)
        self.assertEqual(summary["cluster_forced_pairs"], 1)

    def test_invalid_weights_and_label_fail_before_first_row(self):
        for weights in ((-.1, 1.1), (float("nan"), 1), (.4, .4), (True, 0), (1e308, 1e308)):
            trees = self.trees()
            for tree, weight in zip(trees, weights):
                tree["weight"] = weight
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                next(c.weighted_pair_rows(list("abcdef"), trees, **ARGS, normalization="fixture"))
        with self.assertRaisesRegex(ValueError, "normalization"):
            next(c.weighted_pair_rows(list("abcdef"), self.trees(), **ARGS))

    def test_zero_weight_and_normalization_tolerance(self):
        trees = self.trees()
        trees[0]["weight"], trees[1]["weight"] = 0, 1 + 5e-10
        rows = list(c.weighted_pair_rows(list("abcdef"), trees, **ARGS, normalization="fixture"))
        self.assertEqual(rows[0]["separate_branches"], 1)

    def test_existing_count_bytes_match_frozen_before_change(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "pairs.tsv"
            c.write_pairs(path, c.pair_rows(list("abcdef"), [FIRST], **ARGS, denominator=4))
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                             "c4f38ca1d1e77f4899fcaf58ab3c17aa097ecba1638327a0e89b92794cbb4c77")


if __name__ == "__main__":
    unittest.main()
