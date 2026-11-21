"""CONIPHER reuses frozen selections and partitions; rejects undeclared runs."""
import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import conipher_panel as panel


class ConipherPanelTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        check = patch.object(panel.source_panel, "check")
        check.start()
        self.addCleanup(check.stop)
        cases = []
        units = ["Pairtree", "CONIPHER_No-Noise", "CONIPHER_Noise", "Copy_Number_Error", "FS-CRP_Loss", "Pairtree"]
        for i, unit in enumerate(units):
            case_id = "D1-CONIPHER_Noise-LTXSIM001" if unit == "CONIPHER_Noise" else f"D1-{unit}-{i}"
            modes = ["estimated-pyclone-vi", "synthetic-oracle"]
            if unit == "CONIPHER_No-Noise":
                modes.append("clustervars-sensitivity")
            cases.append({"panel_id": case_id, "unit": unit, "collection": "D1",
                          "role": "hard-case" if i == 5 else "validation",
                          "selected_samples": ["Sample 1", "Sample 2"], "stratum": unit,
                          "preprocessing_modes": modes})
        for patient in (2, 3, 9):
            for config in ("wgs", "wgs_t"):
                cases.append({"panel_id": f"D2-p{patient}_{config}-p{patient}", "unit": f"p{patient}_{config}",
                              "collection": "D2", "role": "validation", "patient": str(patient),
                              "selected_samples": ["s1", "s2"], "stratum": "hgsoc",
                              "preprocessing_modes": ["estimated-pyclone-vi", "archived-hgsoc-study"]})
        source = {"cases": cases, "d3_selection": {"resolved_identifiers": "data/canonical/D3-selection.json"},
                  "d3_source_files": [], "provisional_full_benchmark": {"B": 100, "freeze": False}}
        self.write("manifests/phyclone_panel.json", source)
        self.write("envs/pins.json", {"sources": {"CONIPHER": {"commit": panel.PINNED_COMMIT}}})
        self.write("envs/conipher/lock/image.json", {"tag": "bench/conipher:latest", "image_id": "fixture-image",
                   "labels": {"org.opencontainers.image.revision": panel.PINNED_COMMIT}})
        for case in [*cases, {"panel_id": "D3-selected", "preprocessing_modes": ["estimated-pyclone-vi"]}]:
            for mode in case["preprocessing_modes"]:
                if case["panel_id"] == "D1-CONIPHER_Noise-LTXSIM001" and mode == "synthetic-oracle":
                    continue
                relative = f"data/derived/{case['panel_id']}/{mode}/bundle-1"
                path = self.root / relative / "clusters.tsv"
                path.parent.mkdir(parents=True)
                path.write_text("mutation_id\tcluster_id\nm1\t1\n")
                self.write(relative + "/artifact.json", {"case_id": case["panel_id"], "preprocessing_mode": mode,
                           "seed_bundle": 1, "files": {"clusters.tsv": {"sha256": panel.source_panel.sha256(path)}}})

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2) + "\n")

    def test_frozen_cases_jobs_seeds_and_partition_bundle(self):
        manifest = panel.build(self.root)
        panel.check(manifest, self.root)
        self.assertEqual(manifest["cases"], json.loads((self.root / "manifests/phyclone_panel.json").read_text())["cases"])
        self.assertEqual(len(manifest["validation_outcomes"]), 26)
        self.assertEqual(len(manifest["pilot_variants"]), 21)
        self.assertEqual(sum(job["same_seed_repeat"] for job in manifest["pilot_variants"]), 1)
        self.assertEqual([s["conipher"] for s in manifest["seed_bundles"]], [6001, 6002, 6003, 6004, 6005])
        self.assertTrue(all(p["partition_bundle"] == 1 for p in manifest["shared_partitions"]))
        self.assertEqual(sum(p["status"] == "unsupported_input" for p in manifest["shared_partitions"]), 1)

    def test_changed_source_panel_hash_rejected(self):
        manifest = panel.build(self.root)
        path = self.root / "manifests/phyclone_panel.json"
        path.write_text(path.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "source-panel hash changed"):
            panel.check(manifest, self.root)

    def test_changed_seed_or_restricted_identifier_rejected(self):
        original = panel.build(self.root)
        manifest = copy.deepcopy(original)
        manifest["seed_bundles"][0]["conipher"] = 1
        with self.assertRaisesRegex(ValueError, "seeds"):
            panel.check(manifest, self.root)
        with self.assertRaisesRegex(ValueError, "seed"):
            panel.validate_request(manifest, original["cases"][0]["panel_id"], "estimated-pyclone-vi", 1)
        manifest = copy.deepcopy(original)
        manifest["d3_selection"]["resolved_tumour"] = "private-D3-identifier"
        with self.assertRaisesRegex(ValueError, "restricted D3 identifiers"):
            panel.check(manifest, self.root)

    def test_undeclared_case_mode_bundle_and_path_rejected(self):
        manifest = panel.build(self.root)
        case = manifest["cases"][0]["panel_id"]
        panel.validate_request(manifest, case, "estimated-pyclone-vi", 1)
        panel.validate_request(manifest, case, "estimated-pyclone-vi", 1, path="direct")
        for case_id, mode, bundle, effort, path in (("absent", "estimated-pyclone-vi", 1, 5, "primary"),
                    (case, "archived-hgsoc-study", 1, 5, "primary"), (case, "estimated-pyclone-vi", 6, 5, "primary"),
                    (case, "estimated-pyclone-vi", 1, 10, "primary")):
            with self.subTest(case=case_id, mode=mode, bundle=bundle, effort=effort):
                with self.assertRaises(ValueError):
                    panel.validate_request(manifest, case_id, mode, bundle, effort, path)

    def test_modified_partition_content_rejected(self):
        manifest = panel.build(self.root)
        first = manifest["shared_partitions"][0]
        path = self.root / first["artifact_path"]
        (path.parent / "clusters.tsv").write_text("modified\n")
        with self.assertRaisesRegex(ValueError, "partition file hash"):
            panel.check(manifest, self.root)

    def test_create_refuses_overwrite(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 0)
            path = self.root / "manifests/conipher_panel.json"
            before = path.read_bytes()
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 1)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(panel.main(["check", "--root", str(self.root)]), 0)


if __name__ == "__main__":
    unittest.main()
