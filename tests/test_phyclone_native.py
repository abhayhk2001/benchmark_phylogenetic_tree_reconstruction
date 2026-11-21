"""Hand-checked native trees/ensembles; no inference or truth-based selection."""
import copy
import csv
import gzip
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from canonical import pair_rows
from phyclone_native import NativeOutputError, PINNED_COMMIT, parse_newick, read_native_tree, summarize

CLUSTERS = {"a": "0", "z": "0", "b": "1", "c": "2", "d": "3"}
UNIVERSE = sorted([*CLUSTERS, "x"])
SAMPLES = ["S1", "S2"]
FIRST = {"root": "root", "parents": {"7": "root", "2": "7", "9": "root"},
         "assignments": {"a": "7", "z": "7", "b": "2", "c": "9", "d": "-1"}, "count": 3}
SECOND = {"root": "root", "parents": {"4": "root", "6": "root", "8": "root"},
          "assignments": {"a": "-1", "z": "-1", "b": "4", "c": "6", "d": "8"}, "count": 1}
NWKS = ["((2)7,9)root;", "(4,6,8)root;"]


def table_text(tree):
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(["mutation_id", "clone_id", "cluster_id", "sample_id", "ccf", "clonal_prev"])
    for mutation, node in tree["assignments"].items():
        for sample in SAMPLES:
            writer.writerow([mutation, node, CLUSTERS[mutation], sample, 0 if node == "-1" else 1, 0])
    return output.getvalue()


def prevalence_text(tree):
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(["sample_id", "clone_id", "ccf", "clonal_prev"])
    for sample in SAMPLES:
        for node in ["root", *tree["parents"]]:
            writer.writerow([sample, node, 1, 0])
    return output.getvalue()


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.native, self.output = self.root / "native", self.root / "pairs"
        self.native.mkdir()
        self.trace = {
            "pinned_commit": PINNED_COMMIT, "burnin_already_excluded": True, "log_p_is_probability": False,
            "denominator": 4, "trees": copy.deepcopy([FIRST, SECOND]), "samples": SAMPLES,
            "map_tree_index": 1,
            "normalization": "unconditional_post_burnin_stored_sample_counts",
            "map_type": "joint-likelihood", "consensus_weight_type": "joint-likelihood",
            "topologies": [{"topology_id": "t_0", "chain_num": 0, "iter": 3, "count": 1, "log_p": 100.0, "tree_index": 1},
                           {"topology_id": "t_1", "chain_num": 0, "iter": 0, "count": 3, "log_p": 0.0, "tree_index": 0}],
        }
        self.write_fixture()

    def tearDown(self):
        self.tmp.cleanup()

    def write_fixture(self):
        (self.native / "trace_validation.json").write_text(json.dumps(self.trace))
        for name, index in (("map", 1), ("consensus", 0)):
            tree = [FIRST, SECOND][index]
            (self.native / f"{name}.nwk").write_text(NWKS[index])
            (self.native / f"{name}.tsv").write_text(table_text(tree))
            (self.native / f"{name}_sample_prevalence.tsv").write_text(prevalence_text(tree))
        (self.native / "TOPOLOGY_TABLE.tsv").write_text("topology_id\tchain_num\titer\tcount\tlog_p\nt_0\t0\t3\t1\t100\nt_1\t0\t0\t3\t0\n")
        with tarfile.open(self.native / "SAMPLED_TOPOLOGIES.tar.gz", "w:gz") as archive:
            for topology, index in (("t_0", 1), ("t_1", 0)):
                tree = [FIRST, SECOND][index]
                for suffix, text in ((".nwk", NWKS[index]), ("_results_table.tsv", table_text(tree)),
                                     ("_sample_prevs_table.tsv", prevalence_text(tree))):
                    payload = text.encode()
                    member = tarfile.TarInfo(f"{topology}/{topology}{suffix}")
                    member.size = len(payload)
                    archive.addfile(member, io.BytesIO(payload))

    def summarize(self):
        return summarize(self.native, UNIVERSE, CLUSTERS, {"x": "missing_sample"}, "fixture", "synthetic-oracle", self.output)

    def test_all_states_artificial_root_and_relabelled_nodes(self):
        first = read_native_tree(NWKS[0], table_text(FIRST), mutations=CLUSTERS, samples=SAMPLES, clusters=CLUSTERS)
        rows = {(row["mutation_a"], row["mutation_b"]): row for row in pair_rows(
            UNIVERSE, [first], clusters=CLUSTERS, excluded={"x": "missing_sample"},
            run_id="fixture", mode="synthetic-oracle", identity="map")}
        self.assertEqual(rows["a", "b"]["a_ancestor_b"], 1)
        self.assertEqual(rows["b", "z"]["b_ancestor_a"], 1)
        self.assertEqual(rows["a", "z"]["same_clone"], 1)
        self.assertTrue(rows["a", "z"]["cluster_forced"])
        self.assertEqual(rows["b", "c"]["separate_branches"], 1)
        self.assertEqual(rows["a", "d"]["unresolved_lost_or_outlier"], 1)
        self.assertEqual(rows["a", "x"]["unresolved_excluded"], 1)
        renamed_tree = copy.deepcopy(FIRST)
        labels = {"7": "17", "2": "22", "9": "19", "-1": "-1"}
        renamed_tree["assignments"] = {mutation: labels[node] for mutation, node in FIRST["assignments"].items()}
        renamed = table_text(renamed_tree)
        relabelled = read_native_tree("((22)17,19)root;", renamed, mutations=CLUSTERS, samples=SAMPLES, clusters=CLUSTERS)
        relabelled_rows = list(pair_rows(UNIVERSE, [relabelled], clusters=CLUSTERS, excluded={"x": "missing_sample"},
                                        run_id="fixture", mode="synthetic-oracle", identity="map"))
        self.assertEqual(list(rows.values()), relabelled_rows)

    def test_counts_not_likelihood_support_and_coverage(self):
        result = self.summarize()
        self.assertIsNone(result["failure_class"])
        self.assertEqual(result["denominator"], 4)
        with gzip.open(self.output / "native_support_pairs.tsv.gz", "rt") as fh:
            rows = {(row["mutation_a"], row["mutation_b"]): row for row in csv.DictReader(fh, delimiter="\t")}
        self.assertEqual(float(rows["a", "b"]["a_ancestor_b"]), .75)
        self.assertEqual(float(rows["a", "b"]["unresolved_lost_or_outlier"]), .25)
        self.assertEqual(float(rows["a", "z"]["same_clone"]), .75)
        self.assertEqual(rows["a", "z"]["cluster_forced"], "True")
        self.assertEqual(float(rows["a", "x"]["unresolved_excluded"]), 1)
        self.assertEqual(result["pairs"]["native_support"]["pairs"], 15)
        self.assertEqual(result["pairs"]["native_support"]["cluster_forced_pairs"], 1)
        # FIRST resolves 6 of 15 pairs; SECOND resolves 3; weighted coverage=21/60.
        self.assertAlmostEqual(result["pairs"]["native_support"]["resolved_coverage"], .35)
        self.assertAlmostEqual(result["pairs"]["native_support"]["cluster_forced_coverage"], .75)
        self.assertAlmostEqual(result["pairs"]["native_support"]["inferred_coverage"], 4.5 / 14)

    def test_partial_representation_preserves_denominator(self):
        self.trace["trees"][0]["count"] = 1
        (self.native / "trace_validation.json").write_text(json.dumps(self.trace))
        result = self.summarize()
        self.assertEqual(result["failure_class"], "incomplete_uncertainty_extraction")
        with gzip.open(self.output / "native_support_pairs.tsv.gz", "rt") as fh:
            rows = {(row["mutation_a"], row["mutation_b"]): row for row in csv.DictReader(fh, delimiter="\t")}
        self.assertEqual(float(rows["a", "b"]["a_ancestor_b"]), .25)
        self.assertEqual(float(rows["a", "b"]["unresolved_run_failed"]), .5)
        self.assertEqual(float(rows["a", "b"]["unresolved_lost_or_outlier"]), .25)

    def test_unknown_or_duplicate_sample_and_root_assignment_rejected(self):
        table = table_text(FIRST)
        for changed in (table.replace("S1", "unknown"), table + table.splitlines()[1] + "\n", table.replace("\t7\t", "\troot\t")):
            with self.subTest(changed=changed), self.assertRaises(NativeOutputError):
                read_native_tree(NWKS[0], changed, mutations=CLUSTERS, samples=SAMPLES, clusters=CLUSTERS)

    def test_cluster_split_and_malformed_tree_rejected(self):
        changed = table_text(FIRST).replace("z\t7\t", "z\t2\t")
        with self.assertRaisesRegex(NativeOutputError, "splits"):
            read_native_tree(NWKS[0], changed, mutations=CLUSTERS, samples=SAMPLES, clusters=CLUSTERS)
        for newick in ("(1,1)root;", "(1,-1)root;", "(1)root", "(1:0.2)root;", "()root;", "(1)root;extra;"):
            with self.subTest(newick=newick), self.assertRaises(NativeOutputError):
                parse_newick(newick)

    def test_clone_prevalence_tables_must_agree(self):
        changed = table_text(FIRST).replace("a\t7\t0\tS1\t1\t0", "a\t7\t0\tS1\t0.5\t0")
        with self.assertRaisesRegex(NativeOutputError, "inconsistent prevalence"):
            read_native_tree(NWKS[0], changed, mutations=CLUSTERS, samples=SAMPLES, clusters=CLUSTERS)
        changed = prevalence_text(FIRST).replace("S1\t7\t1\t0", "S1\t7\t0.5\t0")
        with self.assertRaisesRegex(NativeOutputError, "tables disagree"):
            read_native_tree(NWKS[0], table_text(FIRST), mutations=CLUSTERS, samples=SAMPLES, clusters=CLUSTERS, prevalence=changed)

    def test_map_must_match_native_maximum_and_topology_count_checked(self):
        (self.native / "map.nwk").write_text(NWKS[0])
        (self.native / "map.tsv").write_text(table_text(FIRST))
        (self.native / "map_sample_prevalence.tsv").write_text(prevalence_text(FIRST))
        with self.assertRaisesRegex(NativeOutputError, "MAP differs"):
            self.summarize()
        self.write_fixture()
        path = self.native / "TOPOLOGY_TABLE.tsv"
        path.write_text(path.read_text().replace("\t3\t0\n", "\t2\t0\n"))
        with self.assertRaisesRegex(NativeOutputError, "counts"):
            self.summarize()

    def test_missing_archive_is_retained_classified_failure(self):
        (self.native / "SAMPLED_TOPOLOGIES.tar.gz").unlink()
        with self.assertRaises(NativeOutputError) as raised:
            self.summarize()
        self.assertEqual(raised.exception.failure_class, "invalid_output")
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
