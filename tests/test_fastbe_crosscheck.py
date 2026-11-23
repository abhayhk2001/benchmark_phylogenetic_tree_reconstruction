"""The archive uses pooled VAF, while the frozen export averages member CCF."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import fastbe_crosscheck as check
import fastbe_panel
import phyclone_preprocess as prep
from test_canonical import fixture


class FastbeCrosscheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        meta, obs = fixture()
        obs[0].update(alt_counts=1, ref_counts=9, depth=10)
        obs[1].update(alt_counts=9, ref_counts=21, depth=30)
        self.case = self.root / "case"
        c.write_case(self.case, meta, obs)
        self.archive = self.root / "data/extracted/D1/archive"
        self.archive.mkdir(parents=True)
        prep.write_table(self.archive / "frequency_table.tsv", ("sample_id", "dummy_root", "4"),
                         [{"sample_id": "s", "dummy_root": 0, "4": .25}])
        (self.archive / "fastbe_input_mtx.txt").write_text("0.0000 0.2500\n")
        prep.write_table(self.archive / "data.tsv", ("mutation_id", "sample_id", "alt_counts", "ref_counts"),
            [{key: row[key] for key in ("mutation_id", "sample_id", "alt_counts", "ref_counts")} for row in obs])
        prep.write_table(self.archive / "results.tsv", ("mutation_id", "sample_id", "cluster_id"),
                         [{"mutation_id": mutation, "sample_id": "s", "cluster_id": "4"} for mutation in ("a", "b")])
        self.prepared = self.root / "prepared"
        self.prepared.mkdir()
        (self.prepared / "matrix.txt").write_text("1 0.2 0.6\n")
        artifact = {"selected_samples": ["s"], "root_decision": fastbe_panel.ROOT_DECISION,
                    "input_clusters": {"a": "1", "b": "2"}, "cluster_columns": {"10": "1", "20": "2"},
                    "exclusions": {}}
        (self.prepared / "artifact.json").write_text(json.dumps(artifact))
        self.entry = {"panel_id": "tiny", "collection": "D1", "source_files": [
            {"method": method, "relative_path": f"archive/{name}"}
            for method, names in (("fastBE", ("frequency_table.tsv", "fastbe_input_mtx.txt")),
                                  ("phyclone_outliers", ("data.tsv", "results.tsv"))) for name in names]}

    def run_check(self):
        return check.crosscheck(self.case, self.prepared, self.entry, root=self.root)

    def test_pooled_vaf_new_members_and_formula_operands(self):
        result = self.run_check()
        self.assertEqual(result["archive_roundtrip"]["comparison"], "round-trip")
        self.assertEqual(result["count_comparison"]["comparison"], "independent")
        self.assertEqual(result["unexplained_frequency_differences"], 0)
        self.assertEqual(result["archive_cells"][0]["expected_pooled_vaf"], .25)
        self.assertEqual(result["archive_cells"][0]["unweighted_vaf"], .2)
        self.assertEqual(result["archive_cells"][0]["sum_alt_counts"], 10)
        self.assertEqual(result["archive_cells"][0]["sum_depth"], 40)
        self.assertEqual([row["expected_unweighted_ccf"] for row in result["export_cells"]], [.2, .6])
        self.assertEqual(result["cluster_overlap"], [
            {"archived_cluster": "4", "export_cluster": "10", "mutations": ["a"]},
            {"archived_cluster": "4", "export_cluster": "20", "mutations": ["b"]}])
        self.assertEqual(len(result["export_operands"]), 2)
        self.assertEqual(result["root_mapping"]["archive_column"], 0)
        self.assertEqual(result["root_mapping"]["export_column"], 0)
        self.assertEqual(result, self.run_check())

    def test_corrupt_archive_formula_or_rounded_matrix_fails(self):
        (self.archive / "frequency_table.tsv").write_text("sample_id\tdummy_root\t4\ns\t0\t0.2\n")
        (self.archive / "fastbe_input_mtx.txt").write_text("0.0000 0.2000\n")
        with self.assertRaisesRegex(ValueError, "pooled-VAF"):
            self.run_check()
        (self.archive / "frequency_table.tsv").write_text("sample_id\tdummy_root\t4\ns\t0\t0.25\n")
        with self.assertRaisesRegex(ValueError, "rounded-matrix"):
            self.run_check()

    def test_exported_value_is_verified_not_merely_labelled_explained(self):
        (self.prepared / "matrix.txt").write_text("1 0.3 0.6\n")
        with self.assertRaisesRegex(ValueError, "CCF formula"):
            self.run_check()

    def test_root_unknown_cluster_duplicate_sample_and_raw_counts_fail(self):
        archive = self.archive / "frequency_table.tsv"
        for content, message in (("sample_id\tdummy_root\t4\ns\t1\t0.25\n", "root"),
                ("sample_id\tdummy_root\t99\ns\t0\t0.25\n", "cluster"),
                ("sample_id\tdummy_root\t4\ns\t0\t0.25\ns\t0\t0.25\n", "sample")):
            archive.write_text(content)
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.run_check()
        archive.write_text("sample_id\tdummy_root\t4\ns\t0\t0.25\n")
        # Preserve the pooled value while corrupting member counts.
        (self.archive / "data.tsv").write_text("mutation_id\tsample_id\talt_counts\tref_counts\na\ts\t2\t8\nb\ts\t8\t22\n")
        with self.assertRaisesRegex(ValueError, "count difference"):
            self.run_check()


if __name__ == "__main__":
    unittest.main()
