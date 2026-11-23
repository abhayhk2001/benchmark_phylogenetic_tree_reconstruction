"""Independent observation loaders, fixed sample subsets, and separated truth."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import canonical
import load_cases


def write_tsv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, list(rows[0]), delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)


class LoadCasesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def entry(self, unit, samples, *, collection="D1", selected=None):
        return {"panel_id": f"{collection}-{unit}-test", "collection": collection, "unit": unit,
                "case": "test", "role": "validation", "source_samples": samples,
                "selected_samples": selected or samples, "source_files": [], "stratum": "fixture",
                "family_type": "primary-clean" if collection == "D1" else "clinical"}

    def source(self, entry, method, filename, rows=None, content=None):
        rel = f"{entry['unit']}/test/program_inputs/{method}/{filename}"
        path = self.root / "data/extracted" / entry["collection"] / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if rows is not None:
            write_tsv(path, rows)
        else:
            path.write_text(json.dumps(content))
        entry["source_files"].append({"relative_path": rel, "method": method, "role": "program_input",
                                      "sha256": canonical.sha256(path), "bytes": path.stat().st_size})
        return path

    def evaluation(self, entry, tree):
        rel = f"{entry['unit']}/test/ground_truth/tree.json"
        path = self.root / "data/extracted" / entry["collection"] / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(tree))
        write_tsv(self.root / f"reports/inventory_{entry['collection']}_files.tsv", [{
            "collection": entry["collection"], "unit": entry["unit"], "case": "test",
            "role": "simulated_truth" if entry["collection"] == "D1" else "real_reference",
            "relative_path": rel}])
        return path

    def pearsim(self, *, role="validation", omega="0.5,0.5,0.5"):
        entry = self.entry("Pairtree", ["a", "b", "c"], selected=["a", "b"])
        entry["role"] = role
        self.source(entry, "pairtree", "corrected_ssms.tsv", [{
            "id": "s0", "name": "S_0", "var_reads": "0,2,4", "total_reads": "10,10,10", "var_read_prob": omega}])
        self.source(entry, "pairtree", "rem_garb_params_corrected.json", content={"samples": ["a", "b", "c"]})
        self.source(entry, "conipher", "input.tsv", [{"mutation_id": "S_0", "CHR": "1", "POS": "0", "REF": "A", "ALT": "C"}])
        self.evaluation(entry, {"graph": {"samples": ["a", "b", "c"]}, "nodes": [{"id": 0, "snvs": []}, {"id": 1, "snvs": ["S_0"], "cellular_prev": [0.9]}], "edges": [{"parent": 0, "child": 1}]})
        return entry

    def test_pearsim_mapping_subset_and_truth_separation(self):
        entry = self.pearsim()
        meta, obs, evaluation = load_cases.load_entry(entry, self.root)
        self.assertEqual(meta["universe"], {"mutations": ["S_0"], "samples": ["a", "b"]})
        self.assertEqual([(r["sample_id"], r["alt_counts"], r["ref_counts"]) for r in obs], [("a", 0, 10), ("b", 2, 8)])
        self.assertTrue(all((r["major_cn"], r["minor_cn"], r["normal_cn"], r["purity"]) == (1, 1, 2, 1.0) for r in obs))
        self.assertIn("truth_tree", evaluation)
        self.assertNotIn("truth_tree", meta)
        self.assertEqual(set(meta["field_provenance"]), set(canonical.OBS_FIELDS) - {"provenance"})

    def test_omega_in_unselected_sample_still_checked(self):
        entry = self.pearsim(omega="0.5,0.5,0.6")
        with self.assertRaisesRegex(ValueError, "omega must be 0.5"):
            load_cases.load_entry(entry, self.root)

    def test_truth_changes_do_not_change_primary_export(self):
        entry = self.pearsim()
        before = canonical.input_bytes(*load_cases.load_entry(entry, self.root)[:2])
        self.evaluation(entry, {"nodes": [{"id": 99, "snvs": [], "cellular_prev": [0.1]}]})
        after = canonical.input_bytes(*load_cases.load_entry(entry, self.root)[:2])
        self.assertEqual(before, after)

    def test_amendment_identity_provenance_names_its_actual_selection_manifest(self):
        entry = self.pearsim()
        original = load_cases.load_entry(entry, self.root)
        entry["role"] = "qualification-amendment"
        amended = load_cases.load_entry(entry, self.root)
        generic_fields = {"dataset", "case_id", "patient_id", "tumour_id", "mutation_id", "status", "eligibility_reasons"}
        for field in generic_fields:
            self.assertEqual(original[0]["field_provenance"][field]["source"], "manifests/phyclone_panel.json")
            self.assertEqual(amended[0]["field_provenance"][field]["source"], "manifests/qualification_amendments.json")
        self.assertEqual(original[1:], amended[1:])
        self.assertEqual(canonical.input_bytes(*original[:2]), canonical.input_bytes(*amended[:2]))
        for field in set(original[0]["field_provenance"]) - generic_fields:
            self.assertEqual(original[0]["field_provenance"][field], amended[0]["field_provenance"][field])

    def conipher(self, *, d2=False):
        entry = self.entry("p2_wgs" if d2 else "CONIPHER_No-Noise", ["a", "b"], collection="D2" if d2 else "D1")
        if d2:
            entry.update(patient="2", configuration="WGS")
        rows = []
        for mutation, sample in (("m1", "a"), ("m2", "b")):
            rows.append({"mutation_id": mutation, "SAMPLE": ("PREFIX_" if d2 else "") + sample,
                         "CHR": "2", "POS": "20" if mutation == "m1" else "30", "REF": "A", "ALT": "T",
                         "REF_COUNT": "9", "VAR_COUNT": "1", "DEPTH": "10", "COPY_NUMBER_A": "2.0",
                         "COPY_NUMBER_B": "3.0", "ACF": "0.5", "CCF_PHYLO": "999", "CLUSTER": "secret"})
        self.source(entry, "conipher", "input.tsv", rows)
        self.evaluation(entry, {"nodes": [{"id": 1, "snvs": ["m1", "m2"]}], "edges": []})
        return entry

    def test_allele_cn_order_and_missing_grid_are_explicit(self):
        meta, obs, _ = load_cases.load_entry(self.conipher(), self.root)
        self.assertEqual(len(obs), 4)
        measured = [r for r in obs if r["status"] == "measured"]
        self.assertTrue(all((r["major_cn"], r["minor_cn"]) == (3, 2) for r in measured))
        missing = [r for r in obs if r["status"] == "missing"]
        self.assertEqual(len(missing), 2)
        self.assertTrue(all(r["alt_counts"] is None and r["ref_counts"] is None and r["depth"] is None for r in missing))
        self.assertNotIn(b"999", canonical.input_bytes(meta, obs))

    def test_hgsoc_prefix_mapping_and_patient_nesting(self):
        meta, obs, evaluation = load_cases.load_entry(self.conipher(d2=True), self.root)
        self.assertEqual(meta["patient"], "2")
        self.assertTrue(all(row["patient_id"] == "2" for row in obs))
        self.assertEqual({row["sample_id"] for row in obs}, {"a", "b"})
        self.assertNotIn("truth_tree", evaluation)

    def test_subsetting_keeps_unmeasured_mutations_in_universe(self):
        entry = self.conipher()
        entry["selected_samples"] = ["a"]
        meta, obs, _ = load_cases.load_entry(entry, self.root)
        self.assertEqual(meta["universe"], {"mutations": ["m1", "m2"], "samples": ["a"]})
        self.assertEqual({row["sample_id"] for row in obs}, {"a"})
        absent = next(row for row in obs if row["mutation_id"] == "m2")
        self.assertEqual(absent["status"], "missing")
        self.assertIsNone(absent["alt_counts"])

    def test_source_hash_mismatch_rejected(self):
        entry = self.pearsim()
        entry["source_files"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "input hash mismatch"):
            load_cases.load_entry(entry, self.root)

    def test_fractional_counts_or_cn_are_never_rounded(self):
        for value in ("1.5", "NaN", "inf"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                load_cases.integer(value, "case/mutation/sample:field")
        self.assertEqual(load_cases.integer("2.0", "major_cn"), 2)

    def test_fractional_conipher_cn_is_explicitly_excluded(self):
        entry = self.conipher()
        source = entry["source_files"][0]
        path = self.root / "data/extracted/D1" / source["relative_path"]
        with path.open() as fh:
            rows = list(csv.DictReader(fh, delimiter="\t"))
        rows[0]["COPY_NUMBER_B"] = "1.91"
        write_tsv(path, rows)
        source["sha256"] = canonical.sha256(path)
        meta, obs, _ = load_cases.load_entry(entry, self.root)
        excluded = next(row for row in obs if row["mutation_id"] == "m1" and row["status"] == "measured")
        self.assertIsNone(excluded["major_cn"])
        self.assertIsNone(excluded["minor_cn"])
        self.assertIn("unsupported_cn", excluded["eligibility_reasons"])
        self.assertEqual(excluded["provenance"]["unsupported_cn_values"]["COPY_NUMBER_B"], "1.91")
        self.assertEqual(meta["loading_summary"]["unsupported_cn_mutations"], 1)
        self.assertIn("unsupported_cn", canonical.exclusions(obs)["m1"]["reasons"])

    def test_stable_roundtrip(self):
        entry = self.pearsim()
        first = load_cases.load_entry(entry, self.root)
        output = self.root / "data/canonical/test"
        canonical.write_case(output, *first)
        hashes = {path.name: canonical.sha256(path) for path in output.rglob("*") if path.is_file()}
        canonical.write_case(output, *load_cases.load_entry(entry, self.root))
        self.assertEqual(hashes, {path.name: canonical.sha256(path) for path in output.rglob("*") if path.is_file()})

    def test_hard_case_root_clone_count_and_zero_prevalence(self):
        samples = [f"s{i}" for i in range(10)]
        entry = self.entry("Pairtree", samples, selected=samples[:8])
        entry["role"] = "hard-case"
        tree = {"graph": {"samples": samples},
                "nodes": [{"id": i, "snvs": [] if i == 0 else [f"m{i}"],
                           "clonal_prev": [0] * 8 + [1, 1] if i == 30 else [0.1] * 10,
                           "cellular_prev": [0] * 8 + [1, 1] if i == 30 else [0.2] * 10}
                          for i in range(31)],
                "edges": [{"parent": 0, "child": i} for i in range(1, 31)]}
        self.evaluation(entry, tree)
        result = load_cases.evaluation_records(entry, self.root)["hard_case_validation"]
        self.assertEqual(result["biological_clones"], 30)
        self.assertEqual(result["zero_clonal_prevalence_clones"], ["30"])
        self.assertEqual(result["zero_cellular_prevalence_clones"], ["30"])
        tree["nodes"][0]["snvs"] = ["root-mutation"]
        self.evaluation(entry, tree)
        with self.assertRaisesRegex(ValueError, "empty artificial root"):
            load_cases.evaluation_records(entry, self.root)


if __name__ == "__main__":
    unittest.main()
