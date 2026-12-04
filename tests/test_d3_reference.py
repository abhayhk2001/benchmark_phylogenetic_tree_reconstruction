import json
from pathlib import Path
import tempfile
import unittest

from test_count_bootstrap import case, observation

import canonical as c
import evaluate
import evaluation_panels as panels
import reference_pairs
from release_guard import verify


class D3ReferenceTests(unittest.TestCase):
    def test_d3_panel_hashes_identifiers_and_refuses_an_unlisted_tumour(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / "manifests").mkdir()
            case_id = "D3-fixture"
            path = root / "data/canonical-v2" / case_id / "metadata.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({"dataset": "D3", "case_id": case_id, **c.policy_fields("v2")}))
            manifest = panels.create_d3(root, [case_id])
            self.assertEqual(manifest["included_count"], 1)
            verify(json.loads((root / panels.D3_MANIFEST).read_text()))
            self.assertNotIn(case_id, (root / panels.D3_MANIFEST).read_text())
            self.assertEqual(panels.listed(panels.require(case_id, panel="d3", root=root), "d3"), {case_id})
            with self.assertRaisesRegex(ValueError, "not in the locked d3 panel"):
                panels.runner_guard("main", "D3-unlisted", "d3", root=root)
            self.assertFalse((root / "runs").exists())
            file = root / panels.D3_RESOLUTION
            file.write_text(file.read_text().replace(case_id, "D3-changed"))
            with self.assertRaisesRegex(ValueError, "resolution hash mismatch"):
                panels.require(case_id, panel="d3", root=root)

    def test_full_data_reference_only_reports_concordance(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            case_dir = root / "data/canonical-v2/D3-fixture"
            run = root / "runs/pairtree-d3-fixture"
            rows = [observation(m, "s", 30, 100, index) for index, m in enumerate("abc")]
            metadata, rows = case(rows)
            metadata.update(dataset="D3", case_id=case_dir.name, patient_id="fixture", tumour_id="fictional")
            for row in rows:
                row.update(dataset="D3", case_id=case_dir.name)
            c.write_case(case_dir, metadata, rows)
            pairs = run / "pairs"
            pairs.mkdir(parents=True)
            outcome = {"case_id": case_dir.name, "failure_class": None, "input_policy": "v2",
                       "run_id": run.name, "preprocessing_mode": "estimated-pyclone-vi"}
            (run / "result.json").write_text(json.dumps(outcome))
            method = pairs / "representative_pairs.tsv.gz"
            tree = {"root": "0", "parents": {"1": "0", "2": "1"}, "assignments": {"a": "1", "b": "2"}, "count": 1}
            c.write_pairs(method, c.pair_rows("abc", [tree], clusters={}, excluded={}, run_id=run.name,
                                             mode=outcome["preprocessing_mode"], identity="representative"),
                          input_policy="v2", deterministic=True)
            receipt = reference_pairs.build_full_data(case_dir, "pairtree", method, root=root)
            self.assertEqual(receipt["kind"], "reference_hypothesis")
            self.assertEqual(receipt["reference_name"], "full_data_pairtree")
            self.assertEqual(receipt["depends_on"], "pairtree")
            self.assertEqual(receipt["undefined_counts"], {"unresolved_full_data": 2})
            reference = root / "data/reference/D3-fixture/full_data_pairtree/pairs.tsv.gz"
            score = evaluate.score_pairs(method, reference)
            self.assertEqual(score["evaluation_label"], "reference_concordance")
            self.assertIn("reference_concordance_vs_coverage", score["strata"]["all"])
            self.assertNotIn("accuracy", json.dumps(score))
