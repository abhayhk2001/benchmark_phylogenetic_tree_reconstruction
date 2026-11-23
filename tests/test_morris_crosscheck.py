import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import morris_adapter as a
import phyclone_preprocess as pp
from test_canonical import fixture


class MorrisCrosscheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        meta, obs = fixture()
        meta["field_provenance"]["alt_counts"]["source"] = "data/extracted/D1/pairtree/corrected_ssms.tsv"
        for field in ("ref_counts", "depth"):
            meta["field_provenance"][field] = copy.deepcopy(meta["field_provenance"]["alt_counts"])
        self.case, self.prepared = self.root / "case", self.root / "prepared"
        c.write_case(self.case, meta, obs)
        self.prepared.mkdir()
        payload, info = a.input_payload(meta, obs, {"a": "1", "b": "2"})
        for name, value in payload.items():
            (self.prepared / name).write_text(value)
        (self.prepared / "artifact.json").write_text(json.dumps(info))
        self.entry = {"panel_id": "tiny", "collection": "D1", "source_files": []}
        self.archives = {}
        for tool in ("pairtree", "orchard"):
            folder = self.root / "data/extracted/D1" / tool
            folder.mkdir(parents=True)
            ssm, params = (("corrected_ssms.tsv", "rem_garb_params_corrected.json") if tool == "pairtree" else ("ssms.tsv", "params.json"))
            rows = pp.table(self.prepared / "inputs.ssm")
            for i, row in enumerate(rows):
                row["name"] = "ab"[i]
                row["var_read_prob"] = "0.25"
            pp.write_table(folder / ssm, a.SSM_FIELDS, rows)
            (folder / params).write_text(json.dumps({"samples": ["s"], "clusters": [["s0"], ["s1"]], "garbage": ["s1"]}))
            self.archives[tool] = folder / ssm
            self.entry["source_files"] += [{"method": tool, "relative_path": f"{tool}/{name}"} for name in (ssm, params)]

    def test_provenance_labels_formula_groups_and_garbage_policy(self):
        result = a.crosscheck(self.case, self.prepared, self.entry, root=self.root)
        self.assertEqual(result["unexplained_count_or_identity_differences"], 0)
        self.assertEqual(result["unexplained_omega_differences"], 0)
        pairtree, orchard = result["comparisons"]
        self.assertEqual(pairtree["comparison"], "round-trip")
        self.assertEqual(orchard["comparison"], "independent")
        self.assertEqual(pairtree["raw_field_comparisons"]["ref_counts"]["canonical_source"], "data/extracted/D1/pairtree/corrected_ssms.tsv")
        self.assertEqual(pairtree["omega_differences"], 2)
        self.assertEqual(pairtree["omega_difference_groups"], [{"archived_omega": .25, "exported_omega": .5,
            "purity": 1.0, "tumour_total_cn": 2, "normal_cn": 2, "observations": 2}])
        self.assertEqual(pairtree["garbage_policy"]["archived_garbage_retained_by_common_policy"], 1)
        self.assertEqual(pairtree["garbage_policy"]["exported_garbage_mutations"], 0)

    def test_count_identity_and_formula_corruption_remain_unexplained(self):
        rows = pp.table(self.archives["pairtree"])
        rows[0]["var_reads"] = "1"
        rows[1]["name"] = "unknown"
        pp.write_table(self.archives["pairtree"], a.SSM_FIELDS, rows)
        exported = pp.table(self.prepared / "inputs.ssm")
        exported[0]["var_read_prob"] = "0.3"
        pp.write_table(self.prepared / "inputs.ssm", a.SSM_FIELDS, exported)
        result = a.crosscheck(self.case, self.prepared, self.entry, root=self.root)
        self.assertGreater(result["unexplained_count_or_identity_differences"], 0)
        self.assertEqual(result["unexplained_omega_differences"], 2)

    def test_duplicate_exports_or_archive_names_fail(self):
        rows = pp.table(self.prepared / "inputs.ssm")
        pp.write_table(self.prepared / "inputs.ssm", a.SSM_FIELDS, [rows[0], rows[0]])
        with self.assertRaisesRegex(a.AdapterError, "duplicate"):
            a.crosscheck(self.case, self.prepared, self.entry, root=self.root)
        pp.write_table(self.prepared / "inputs.ssm", a.SSM_FIELDS, rows)
        archived = pp.table(self.archives["pairtree"])
        archived[1]["name"] = archived[0]["name"]
        pp.write_table(self.archives["pairtree"], a.SSM_FIELDS, archived)
        with self.assertRaisesRegex(a.AdapterError, "duplicate"):
            a.crosscheck(self.case, self.prepared, self.entry, root=self.root)

    def test_absent_archive_is_reported(self):
        self.entry["source_files"] = []
        result = a.crosscheck(self.case, self.prepared, self.entry, root=self.root)
        self.assertEqual([item["comparison"] for item in result["comparisons"]], ["unavailable", "unavailable"])


if __name__ == "__main__":
    unittest.main()
