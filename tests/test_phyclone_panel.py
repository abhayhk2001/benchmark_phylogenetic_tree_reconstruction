"""Panel selection uses metadata only and pins exact input content and sample order."""
import copy
import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import phyclone_panel as panel


def write_tsv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        d3 = self.root / "data/raw/D3/raw-counts.fst"
        d3.parent.mkdir(parents=True)
        d3.write_bytes(b"fixture counts")
        write_tsv(self.root / "reports/acquisition_inventory.tsv", [{
            "collection": "D3", "role": "observation:region-mutation-counts",
            "local_path": "data/raw/D3/raw-counts.fst", "sha256": panel.sha256(d3)}])
        d1 = [{"collection": "D1", "unit": unit, "case": f"{prefix}-{unit}", "K": "", "S": "",
               "archived_status": "DO NOT USE"}
              for unit in panel.UNITS for prefix in ("z", "a")]
        d1 += [{"collection": "D1", "unit": "Pairtree", "case": "hard-k30s10", "K": "30", "S": "10",
                "archived_status": "DO NOT USE"}]
        d2 = [{"collection": "D2", "unit": f"p{patient}_{config}", "case": f"p{patient}",
               "patient": str(patient), "configuration": config, "archived_status": "DO NOT USE"}
              for patient in (2, 3, 9) for config in ("wgs", "wgs_t")]
        for coll, cases in (("D1", d1), ("D2", d2)):
            write_tsv(self.root / f"reports/inventory_{coll}.tsv", cases)
            files = []
            for case in cases:
                rel = f"{case['unit']}/{case['case']}/program_inputs/phyclone_outliers/data.tsv"
                path = self.root / "data/extracted" / coll / rel
                sample_ids = [f"Sample {i}" for i in range(1, 11)] if case["case"] == "hard-k30s10" else ["s2", "s1"]
                write_tsv(path, [{"mutation_id": "m1", "sample_id": sample} for sample in sample_ids])
                files.append({"collection": coll, "unit": case["unit"], "case": case["case"],
                              "role": "program_input", "method": "phyclone_outliers", "relative_path": rel,
                              "bytes": path.stat().st_size})
                # It must not try to open this absent archived result.
                files.append({"collection": coll, "unit": case["unit"], "case": case["case"],
                              "role": "archived_output", "method": "phyclone_outliers",
                              "relative_path": "absent/program_outputs/result.tsv", "bytes": 999})
            write_tsv(self.root / f"reports/inventory_{coll}_files.tsv", files)

    def test_selection_nesting_labels_and_sample_order(self):
        manifest = panel.build(self.root)
        panel.check(manifest, self.root)
        self.assertEqual(len(manifest["cases"]), 12)
        validation_d1 = [c for c in manifest["cases"] if c["collection"] == "D1" and c["role"] == "validation"]
        self.assertTrue(all(c["case"].startswith("a-") for c in validation_d1))
        noise = next(c for c in validation_d1 if c["unit"] == "CONIPHER_Noise")
        self.assertEqual(noise["family_type"], "model-violation")
        self.assertIn("Inventory", noise["inventory_discrepancy"])
        hard = next(c for c in manifest["cases"] if c["role"] == "hard-case")
        self.assertEqual(hard["selected_samples"], [f"Sample {i}" for i in range(1, 9)])
        self.assertEqual(len(hard["source_samples"]), 10)
        d2 = [c for c in manifest["cases"] if c["collection"] == "D2"]
        self.assertEqual({c["patient"] for c in d2}, {"2", "3", "9"})
        self.assertTrue(all(c["selected_samples"] == ["s2", "s1"] for c in d2))
        self.assertEqual(len(manifest["seed_bundles"]), 5)

    def test_hash_tampering_and_sample_subset_rejected(self):
        manifest = panel.build(self.root)
        edited = copy.deepcopy(manifest)
        edited["cases"][0]["source_files"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "hashes differ"):
            panel.check(edited, self.root)
        edited = copy.deepcopy(manifest)
        edited["cases"][0]["selected_samples"].reverse()
        with self.assertRaisesRegex(ValueError, "sample subsets"):
            panel.check(edited, self.root)

    def test_changed_source_content_rejected(self):
        manifest = panel.build(self.root)
        case = manifest["cases"][0]
        path = self.root / "data/extracted" / case["collection"] / case["source_files"][0]["relative_path"]
        path.write_bytes(path.read_bytes().replace(b"m1", b"m2"))
        with self.assertRaisesRegex(ValueError, "hashes differ"):
            panel.check(manifest, self.root)

    def test_missing_hard_case_cannot_be_substituted(self):
        path = self.root / "reports/inventory_D1.tsv"
        rows = [row for row in panel.table(path) if row["case"] != "hard-k30s10"]
        write_tsv(path, rows)
        with self.assertRaisesRegex(ValueError, "do not substitute"):
            panel.build(self.root)

    def test_duplicate_or_badly_nested_d2_rejected(self):
        path = self.root / "reports/inventory_D2.tsv"
        rows = panel.table(path)
        rows[0]["patient"] = "9"
        write_tsv(path, rows)
        with self.assertRaisesRegex(ValueError, "patient/configuration mismatch"):
            panel.build(self.root)

    def test_create_will_not_overwrite_prespecified_manifest(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 0)
            path = self.root / "manifests/phyclone_panel.json"
            original = path.read_bytes()
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 1)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(panel.main(["check", "--root", str(self.root)]), 0)

    def test_invalid_seeds_and_public_d3_destination_rejected(self):
        manifest = panel.build(self.root)
        manifest["seed_bundles"][1]["phyclone"] = manifest["seed_bundles"][0]["phyclone"]
        with self.assertRaisesRegex(ValueError, "distinct"):
            panel.check(manifest, self.root)
        manifest = panel.build(self.root)
        manifest["d3_selection"]["resolved_identifiers"] = "reports/private.json"
        with self.assertRaisesRegex(ValueError, "git-ignored"):
            panel.check(manifest, self.root)


if __name__ == "__main__":
    unittest.main()
