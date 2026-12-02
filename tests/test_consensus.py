import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import consensus as cs

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "consensus"


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


def tree(parents, assignments, root="0"):
    return {"root": root, "parents": parents, "assignments": assignments}


class SupportAggregation(unittest.TestCase):
    def test_failed_replicate(self):
        same = tree({"1": "0"}, {"a": "1", "b": "1"})
        rows = list(cs.support_rows(["a", "b"], [same, None, same, same], clusters={}, excluded={},
                                    run_id="r", mode="synthetic-oracle"))
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["same_clone"], 0.75)
        self.assertEqual(row["unresolved_run_failed"], 0.25)
        self.assertEqual(row["unresolved"], 0.25)
        self.assertEqual(row["denominator"], 4)
        self.assertEqual(row["identity"], "resampling_support")
        self.assertEqual(row["normalization"], "count_bootstrap_replicates")

    def test_all_failed_is_run_failed(self):
        row, = cs.support_rows(["a", "b"], [None, None], clusters={}, excluded={}, run_id="r",
                               mode="synthetic-oracle")
        self.assertEqual(row["unresolved_run_failed"], 1.0)

    def test_needs_planned_replicates(self):
        with self.assertRaises(ValueError):
            cs.support_rows(["a", "b"], [], clusters={}, excluded={}, run_id="r", mode="synthetic-oracle")


class Pool(unittest.TestCase):
    def setUp(self):
        self.outputs = fixture("adapter_outputs.json")

    def labels(self, method, replicates):
        representative, native = cs.native_outputs(method, self.outputs[method])
        entries = cs.pool(method, representative, native, replicates)
        return [(e["label"], e["duplicates"]) for e in entries], entries

    def test_pairtree(self):
        new = tree({"1": "0", "2": "1"}, {"m1": "2", "m2": "1", "m3": "1"})
        labels, entries = self.labels("pairtree", [self.outputs["pairtree"]["representative"], None, new])
        self.assertEqual(labels, [("original_representative", ["native:0", "replicate:0"]),
                                  ("native:1", []), ("replicate:2", [])])
        self.assertNotIn("weight", entries[1]["tree"])
        self.assertNotIn("count", entries[0]["tree"])

    def test_orchard_representative_first_even_if_not_native_first(self):
        labels, _ = self.labels("orchard", [None])
        self.assertEqual(labels, [("original_representative", ["native:1"]), ("native:0", [])])

    def test_conipher(self):
        labels, _ = self.labels("conipher", [tree({"Q": "R"}, {"m1": "Q", "m2": "Q"}, root="R")])
        self.assertEqual(labels, [("original_representative", ["native:0"]), ("native:1", []),
                                  ("replicate:0", [])])

    def test_phyclone_relabelled_topologies_deduplicate(self):
        labels, _ = self.labels("phyclone", [])
        self.assertEqual(labels, [("original_representative", ["native:1"]), ("native:0", ["native:2"])])

    def test_fastbe_singleton_pool(self):
        representative, native = cs.native_outputs("fastbe", self.outputs["fastbe"])
        self.assertEqual(native, [])
        entries = cs.pool("fastbe", representative, native, [None, representative])
        self.assertEqual([(e["label"], e["duplicates"]) for e in entries],
                         [("original_representative", ["replicate:1"])])
        with self.assertRaises(ValueError):
            cs.pool("fastbe", representative, [representative], [])

    def test_unknown_method_rejected(self):
        with self.assertRaises(ValueError):
            cs.pool("pyclone", self.outputs["fastbe"], [], [])

    def test_signature_ignores_labels_but_not_relations(self):
        a = tree({"1": "0", "2": "1"}, {"m1": "1", "m2": "2"})
        relabelled = tree({"x": "r", "y": "x"}, {"m1": "x", "m2": "y"}, root="r")
        branched = tree({"1": "0", "2": "0"}, {"m1": "1", "m2": "2"})
        outlier = tree({"1": "0", "2": "1"}, {"m1": "1", "m2": "-1"})
        self.assertEqual(cs.signature(a), cs.signature(relabelled))
        self.assertNotEqual(cs.signature(a), cs.signature(branched))
        self.assertNotEqual(cs.signature(a), cs.signature(outlier))


def scored(universe, replicates, representative, native, *, method="pairtree", excluded=None, clusters=None):
    entries = cs.pool(method, representative, native, replicates)
    support = cs.Support(universe, replicates, excluded=excluded or {})
    rows = list(support.index(cs.support_rows(universe, replicates, clusters=clusters or {},
                                              excluded=excluded or {}, run_id="r", mode="synthetic-oracle")))
    cs.score_pool(support, entries)
    return entries, cs.select(entries), rows


class ScoreAndSelection(unittest.TestCase):
    """Expected values are hand-computed from the fixture and written here, never by the code under test.

    selection.json, B = 4 (replicate 3 failed), d canonically excluded:
      (a,b): r0 a→b, r1 a→b, r2 separate      -> a→b 2/4, sep 1/4, u = 1/4 -> conditional a→b 2/3, sep 1/3
      (a,c): r0 a→c, r1 c lost, r2 separate   -> a→c 1/4, sep 1/4, u = 2/4 -> conditional a→c 1/2, sep 1/2
      (b,c): r0 same, r1 c lost, r2 same      -> same 2/4, u = 2/4        -> conditional same 1
      (·,d): u = 1                            -> contributes 0
    """

    def test_hand_computed_selection(self):
        f = fixture("selection.json")
        entries, selection, rows = scored(f["universe"], f["replicates"], f["representative"], f["native"],
                                          excluded=f["excluded"], clusters=f["clusters"])
        by_label = {e["label"]: e for e in entries}
        expected = {
            # label: (score, resolved pairs, mean unresolved over them, duplicates)
            "original_representative": (2 / 3 + 1 / 2 + 1, 3, (1 / 4 + 1 / 2 + 1 / 2) / 3, ["replicate:0"]),
            "native:0": (1 / 3 + 1 / 2 + 1, 3, (1 / 4 + 1 / 2 + 1 / 2) / 3, ["replicate:2"]),
            "native:1": (2 / 3, 1, 1 / 4, ["replicate:1"]),
            "native:2": (1.0, 6, (1 / 4 + 1 / 2 + 1 / 2 + 1 + 1 + 1) / 6, []),
            "native:3": (0.0, 3, (1 / 4 + 1 / 2 + 1 / 2) / 3, []),
        }
        self.assertEqual(list(by_label), list(expected))
        for label, (score, pairs, unresolved, duplicates) in expected.items():
            entry = by_label[label]
            self.assertAlmostEqual(entry["score"], score, places=12, msg=label)
            self.assertEqual(entry["resolved_pairs"], pairs, msg=label)
            self.assertAlmostEqual(entry["mean_unresolved"], unresolved, places=12, msg=label)
            self.assertEqual(entry["duplicates"], duplicates, msg=label)
        self.assertEqual(selection["selected"], "original_representative")
        self.assertEqual(selection["tied"], ["original_representative"])
        self.assertEqual(selection["unresolved_rule"], "conditional_resolved")
        ab = next(r for r in rows if (r["mutation_a"], r["mutation_b"]) == ("a", "b"))
        self.assertEqual((ab["a_ancestor_b"], ab["separate_branches"], ab["unresolved"]), (0.5, 0.25, 0.25))

    def test_tie_goes_to_original_representative(self):
        f = fixture("ties.json")
        # Each relation has support 1/3 and nothing is unresolved, so a→b (original) and b→a (replicate:1)
        # and separate (replicate:2) all score 1/3.
        entries, selection, _ = scored(f["universe"], f["replicates"], f["ancestor"], [], method="fastbe")
        self.assertEqual([(e["label"], e["score"]) for e in entries],
                         [("original_representative", 1 / 3), ("replicate:1", 1 / 3), ("replicate:2", 1 / 3)])
        self.assertEqual(selection["selected"], "original_representative")
        self.assertEqual(selection["tied"], ["original_representative", "replicate:1", "replicate:2"])

    def test_tie_goes_to_native_then_lowest_replicate(self):
        f = fixture("ties.json")
        # Original representative puts a and b in one clone: support 0. Native b→a ties the replicates at 1/3.
        _, selection, _ = scored(f["universe"], f["replicates"], f["same_clone"], [f["reverse"]])
        self.assertEqual(selection["selected"], "native:0")
        _, selection, _ = scored(f["universe"], f["replicates"], f["same_clone"], [])
        self.assertEqual(selection["selected"], "replicate:0")

    def test_score_ignores_pool_order_beyond_ties(self):
        f = fixture("selection.json")
        # A worse original representative never wins outside a tie.
        _, selection, _ = scored(f["universe"], f["replicates"], f["native"][3], f["native"][:3],
                                 excluded=f["excluded"])
        self.assertEqual(selection["selected"], "replicate:0")


def observation(mutation, sample, alt, depth, i=0, **fields):
    """Purity 1, CN 1/1 and normal CN 2 give ω = 0.5 under the v2 multiplicity policy."""
    row = {"dataset": "D1", "case_id": "tiny", "patient_id": "p", "tumour_id": "t",
           "mutation_id": mutation, "sample_id": sample, "chrom": "1", "position": i,
           "ref_allele": None, "alt_allele": None, "alt_counts": alt, "ref_counts": None if depth is None else depth - alt,
           "depth": depth, "purity": 1.0, "major_cn": 1, "minor_cn": 1, "normal_cn": 2,
           "status": "measured", "eligibility_reasons": [], "provenance": {"source": "input.tsv", "row": i + 2}}
    row.update(fields)
    return row


class Fitter(unittest.TestCase):
    def test_linear_tree_recovers_known_prevalences(self):
        # φ1 = 0.8 and φ2 = 0.3 (η1 = 0.5, η2 = 0.3) are interior and exactly matched by VAF = ω·φ.
        linear = tree({"1": "0", "2": "1"}, {"m1": "1", "m2": "2"})
        rows = [observation("m1", "s1", 400, 1000), observation("m2", "s1", 150, 1000)]
        fit = cs.fit_tree(linear, rows, {"m1", "m2"}, input_policy="v2")
        self.assertAlmostEqual(fit["phi"]["s1"]["1"], 0.8, places=4)
        self.assertAlmostEqual(fit["phi"]["s1"]["2"], 0.3, places=4)
        # Hand-written optimum: binomial log-pmf of 400/1000 at 0.4 plus 150/1000 at 0.15.
        expected = -7.0030889  # = binom.logpmf(400, 1000, .4) + binom.logpmf(150, 1000, .15)
        self.assertAlmostEqual(fit["loglik"], expected, places=4)
        self.assertEqual(fit["observations"], 2)

    def test_sum_rule_binds_for_siblings(self):
        # Siblings each observed at φ = 0.6 cannot both reach it: Σ η ≤ 1 gives φ = 0.5 each.
        branched = tree({"1": "0", "2": "0"}, {"m1": "1", "m2": "2"})
        rows = [observation("m1", "s1", 300, 1000), observation("m2", "s1", 300, 1000),
                observation("m1", "s2", 100, 1000), observation("m2", "s2", 50, 1000)]
        fit = cs.fit_tree(branched, rows, {"m1", "m2"}, input_policy="v2")
        self.assertAlmostEqual(fit["phi"]["s1"]["1"], 0.5, places=4)
        self.assertAlmostEqual(fit["phi"]["s1"]["2"], 0.5, places=4)
        # The second sample is fitted independently and is interior.
        self.assertAlmostEqual(fit["phi"]["s2"]["1"], 0.2, places=4)
        self.assertAlmostEqual(fit["phi"]["s2"]["2"], 0.1, places=4)

    def test_only_listed_resolved_and_eligible_observations_enter(self):
        linear = tree({"1": "0", "2": "1"}, {"m1": "1", "m2": "2", "m3": "-1"})
        rows = [observation("m1", "s1", 400, 1000), observation("m2", "s1", 150, 1000),
                observation("m3", "s1", 10, 1000), observation("m4", "s1", 5, 100),
                observation("m2", "s2", 0, 0)]
        fit = cs.fit_tree(linear, rows, {"m1", "m3", "m4"}, input_policy="v2")
        self.assertEqual(fit["observations"], 1)
        self.assertEqual(set(fit["phi"]), {"s1"})

    def test_deterministic(self):
        bushy = tree({"1": "0", "2": "1", "3": "1", "4": "0"}, {"a": "1", "b": "2", "c": "3", "d": "4"})
        rows = [observation(m, s, alt, 500) for s, counts in (("s1", (210, 60, 90, 40)), ("s2", (150, 120, 5, 70)))
                for m, alt in zip("abcd", counts)]
        first = cs.fit_tree(bushy, rows, set("abcd"), input_policy="v2")
        for _ in range(3):
            self.assertEqual(cs.fit_tree(bushy, rows, set("abcd"), input_policy="v2"), first)


def metadata(mutations, samples=("s1",)):
    return {"case_id": "tiny", "dataset": "D1", "input_policy": "v2", "cn_policy": "nearest_integer",
            "estimator": "multiplicity_aware", "universe": {"mutations": list(mutations), "samples": list(samples)}}


A_TO_B = tree({"1": "0", "2": "1"}, {"a": "1", "b": "2"})
B_TO_A = tree({"1": "0", "2": "1"}, {"b": "1", "a": "2"})
SEPARATE = tree({"1": "0", "2": "0"}, {"a": "1", "b": "2"})


class FitFlagAndRecord(unittest.TestCase):
    """a has VAF 0.05 and b has VAF 0.45 (φ 0.1 and 0.9): b→a and separate branches fit exactly, a→b cannot."""

    rows = [observation("a", "s1", 50, 1000), observation("b", "s1", 450, 1000)]
    replicates = [A_TO_B, A_TO_B, B_TO_A, SEPARATE]  # support a→b 1/2, b→a 1/4, separate 1/4

    def record(self, native, replicates=None, rows=None):
        return cs.select_consensus("pairtree", metadata("ab"), rows or self.rows, A_TO_B, native,
                                   replicates or self.replicates, clusters={}, excluded={}, run_id="r",
                                   mode="synthetic-oracle")

    def test_flag_never_changes_selection(self):
        record = self.record([B_TO_A, SEPARATE])
        entries = cs.pool("pairtree", A_TO_B, [B_TO_A, SEPARATE], self.replicates)
        support = cs.Support(["a", "b"], self.replicates, excluded={})
        for _ in support.index(cs.support_rows(["a", "b"], self.replicates, clusters={}, excluded={},
                                               run_id="r", mode="synthetic-oracle")):
            pass
        unchecked = cs.select(cs.score_pool(support, entries))
        self.assertEqual(record["selection"], unchecked)
        self.assertEqual(record["selection"]["selected"], "original_representative")
        fit = record["fit"]
        self.assertEqual(fit["fit_flag"], "below_pool_median")
        self.assertEqual((fit["common_mutations"], fit["pool_size"], fit["consensus_rank"]), (2, 3, 3))
        self.assertEqual(fit["consensus_loglik"], fit["representative_loglik"])
        self.assertLess(fit["consensus_loglik"], fit["pool_median_loglik"])
        self.assertEqual([p["label"] for p in record["pool"]], ["original_representative", "native:0", "native:1"])
        self.assertEqual(record["replicates_failed"], 0)
        self.assertEqual(record["unresolved_rule"], "conditional_resolved")

    def test_good_fit_is_not_flagged(self):
        rows = [observation("a", "s1", 450, 1000), observation("b", "s1", 50, 1000)]
        record = self.record([B_TO_A, SEPARATE], rows=rows)
        self.assertEqual((record["fit"]["fit_flag"], record["fit"]["consensus_rank"]), ("none", 1))

    def test_empty_common_set_is_not_assessable(self):
        a_lost = tree({"1": "0"}, {"a": "-1", "b": "1"})
        b_lost = tree({"1": "0"}, {"a": "1", "b": "-1"})
        record = self.record([], replicates=[a_lost, b_lost, None])
        fit = record["fit"]
        self.assertEqual((fit["fit_flag"], fit["common_mutations"], fit["consensus_loglik"]), ("not_assessable", 0, None))
        self.assertEqual(record["selection"]["selected"], "original_representative")
        self.assertEqual(record["replicates_failed"], 1)


class ComparableOutput(unittest.TestCase):
    def test_score_pairs_accepts_consensus_and_representative_alike(self):
        import tempfile
        import canonical as c
        import evaluate

        universe = ["a", "b", "c"]
        excluded = {"c": {"stage": "preprocessing", "reasons": ["missing_sample"]}}
        rows = [observation(m, "s1", alt, 1000) for m, alt in (("a", 450), ("b", 50))]
        rows.append(observation("c", "s1", None, None, status="missing", eligibility_reasons=["missing_sample"]))
        meta = metadata(universe)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            reference = tmp / "reference" / "pairs.tsv"
            reference.parent.mkdir()
            reference.write_text("mutation_a\tmutation_b\tstate\tundefined_reason\tevidence\n"
                                 "a\tb\ta_ancestor_b\t\t\n"
                                 "a\tc\tundefined\tnot_in_reference\t\n"
                                 "b\tc\tundefined\tnot_in_reference\t\n")
            reference.with_name("metadata.json").write_text(json.dumps(
                {"dataset": "D1", "reference_kind": "truth", "input_policy": "v2", "case_id": "tiny",
                 "tumour_id": "t", "mutation_count": 3}))
            record = cs.select_consensus("fastbe", meta, rows, A_TO_B, [], [B_TO_A, A_TO_B, None],
                                         clusters={"a": "1", "b": "2"}, excluded=excluded, run_id="r",
                                         mode="synthetic-oracle", output_dir=tmp / "out")
            self.assertEqual(record["selection"]["selected"], "original_representative")
            representative = tmp / "representative_pairs.tsv.gz"
            c.write_pairs(representative, c.pair_rows(universe, [{**A_TO_B, "count": 1}], clusters={"a": "1", "b": "2"},
                          excluded=excluded, run_id="r", mode="synthetic-oracle", identity="representative",
                          normalization="fastbe_singleton_best_fit"), deterministic=True, input_policy="v2",
                          artifacts=(meta,))
            consensus = evaluate.score_pairs(tmp / "out" / "consensus_pairs.tsv.gz", reference)
            native = evaluate.score_pairs(representative, reference)
            self.assertEqual(consensus["support_source"], native["support_source"])
            self.assertEqual(consensus["strata"], native["strata"])
            self.assertEqual(consensus["identity"], "consensus_selected")
            support = evaluate.score_pairs(tmp / "out" / "resampling_support_pairs.tsv.gz", reference)
            self.assertEqual(support["support_source"], "resampling")
            for path in ("consensus_pairs.tsv.gz", "resampling_support_pairs.tsv.gz"):
                self.assertTrue((tmp / "out" / path).is_file())
            import gzip
            def column(path, name):
                with gzip.open(path, "rt") as handle:
                    lines = [line.rstrip("\n").split("\t") for line in handle]
                index = lines[0].index(name)
                return [(row[0], row[1], row[index]) for row in lines[1:]]
            self.assertEqual(column(tmp / "out" / "consensus_pairs.tsv.gz", "denominator"),
                             column(representative, "denominator"))
            self.assertTrue(json.loads((tmp / "out" / "selection.json").read_text())["pool"])


if __name__ == "__main__":
    unittest.main()
