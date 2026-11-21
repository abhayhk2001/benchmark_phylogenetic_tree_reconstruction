from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import conipher_adapter as adapter
import conipher_crosscheck as check
import phyclone_preprocess as prep
from test_canonical import fixture


class ConipherCrosscheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.metadata, self.observations = fixture()
        self.metadata["universe"]["samples"] = ["Sample 1"]
        for row in self.observations:
            row["sample_id"] = "Sample 1"
            row.update(alt_counts=2, ref_counts=8)
        self.case_dir, self.prepared = self.root / "case", self.root / "prepared"
        c.write_case(self.case_dir, self.metadata, self.observations)
        self.prepared.mkdir()
        payload, _ = adapter.input_payload(self.metadata, self.observations, {"a": "1", "b": "2"}, case_code="BMK0001")
        for name, content in payload.items():
            (self.prepared / name).write_text(content)
        rows = prep.table(self.prepared / "input.tsv")
        mappings = {row["export_id"]: row["canonical_id"] for row in prep.table(self.prepared / "id_mapping.tsv")
                    if row["kind"] == "mutation"}
        for row in rows:
            native_key = ":".join(row[field] for field in ("CASE_ID", "CHR", "POS", "REF", "ALT"))
            row["mutation_id"] = mappings[native_key]
            row["SAMPLE"] = "PREFIX_Sample_1"
            row["MUT_COPY"] = "9"
            row["CCF_OBS"] = "0.99"
            row["CCF_PHYLO"] = "0.75"
        self.archive = self.root / "data/extracted/D1/input.tsv"
        self.archive.parent.mkdir(parents=True)
        prep.write_table(self.archive, [*adapter.COLUMNS, "mutation_id"], rows)
        self.entry = {"panel_id": "tiny", "unit": "Pairtree", "collection": "D1",
                      "selected_samples": ["Sample 1"],
                      "source_files": [{"method": "conipher", "relative_path": "input.tsv"}]}

    def test_independent_counts_identity_normalization_and_derived_explanation(self):
        record = check.checked_crosscheck(self.case_dir, self.prepared, self.entry, root=self.root)
        self.assertEqual(record["raw_differences"], {})
        self.assertIn("independent counts", record["comparison"])
        self.assertEqual(record["derived_field_differences"], {field: 2 for field in check.FIELDS})
        self.assertEqual(record["formula_fields_checked"], 6)
        self.assertEqual(record["formula_mismatches"], {field: 0 for field in check.FIELDS})
        self.assertEqual(record["unexplained_derived_differences"], 0)

    def test_round_trip_is_labelled_and_raw_field_perturbation_fails(self):
        rows = prep.table(self.archive)
        for row in rows:
            row["SAMPLE"] = "Sample 1"
        prep.write_table(self.archive, list(rows[0]), rows)
        self.entry["unit"] = "CONIPHER_No-Noise"
        record = check.checked_crosscheck(self.case_dir, self.prepared, self.entry, root=self.root)
        self.assertEqual(record["comparison"], "round-trip canonical source file")
        rows[0]["VAR_COUNT"] = "3"
        prep.write_table(self.archive, list(rows[0]), rows)
        with self.assertRaisesRegex(adapter.AdapterError, "unexplained"):
            check.checked_crosscheck(self.case_dir, self.prepared, self.entry, root=self.root)

    def test_corrupt_exported_ccf_is_not_explained_by_estimator_label(self):
        rows = prep.table(self.prepared / "input.tsv")
        rows[0]["CCF_OBS"] = "0.12345"
        prep.write_table(self.prepared / "input.tsv", list(rows[0]), rows)
        validation = check.verify_frequencies(self.case_dir, self.prepared)
        self.assertEqual(validation["formula_mismatches"]["CCF_OBS"], 1)
        with self.assertRaisesRegex(adapter.AdapterError, "unexplained"):
            check.checked_crosscheck(self.case_dir, self.prepared, self.entry, root=self.root)

    def test_duplicate_export_observation_fails(self):
        rows = prep.table(self.prepared / "input.tsv")
        prep.write_table(self.prepared / "input.tsv", list(rows[0]), [*rows, rows[0]])
        with self.assertRaisesRegex(adapter.AdapterError, "duplicate"):
            check.verify_frequencies(self.case_dir, self.prepared)


if __name__ == "__main__":
    unittest.main()
