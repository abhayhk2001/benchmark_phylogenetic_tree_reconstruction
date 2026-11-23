"""fastBE freezes its source panel, root convention and bounded repeat grid."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fastbe_panel as panel


class FastbePanelTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        check = patch.object(panel.source_panel, "check")
        check.start()
        self.addCleanup(check.stop)
        cases = []
        for i, unit in enumerate(("Pairtree", "CONIPHER_No-Noise", "CONIPHER_Noise",
                                  "Copy_Number_Error", "FS-CRP_Loss", "Pairtree")):
            case_id = "D1-CONIPHER_Noise-LTXSIM001" if unit == "CONIPHER_Noise" else f"D1-{unit}-{i}"
            modes = ["estimated-pyclone-vi", "synthetic-oracle"]
            if unit == "CONIPHER_No-Noise":
                modes.append("clustervars-sensitivity")
            cases.append({"panel_id": case_id, "unit": unit, "collection": "D1",
                "role": "hard-case" if i == 5 else "validation", "stratum": unit,
                "selected_samples": ["Sample 1", "Sample 2"], "preprocessing_modes": modes})
        for patient in (2, 3, 9):
            for config in ("wgs", "wgs_t"):
                cases.append({"panel_id": f"D2-p{patient}_{config}-p{patient}", "unit": f"p{patient}_{config}",
                    "collection": "D2", "role": "validation", "patient": str(patient), "stratum": "hgsoc",
                    "selected_samples": ["s1", "s2"],
                    "preprocessing_modes": ["estimated-pyclone-vi", "archived-hgsoc-study"]})
        self.write("manifests/phyclone_panel.json", {"cases": cases,
            "d3_selection": {"resolved_identifiers": "data/canonical/D3-selection.json"},
            "d3_source_files": [], "provisional_full_benchmark": {"B": 100, "freeze": False}})
        self.write("envs/pins.json", {"sources": {"fastBE": {"commit": panel.PINNED_COMMIT}}})
        self.write("envs/fastbe/lock/image.json", {"tag": "bench/fastbe:latest", "image_id": "fixture-fastbe",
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

    def test_source_selections_root_jobs_and_caps(self):
        manifest = panel.build(self.root)
        panel.check(manifest, self.root)
        self.assertEqual(manifest["cases"], json.loads((self.root / "manifests/phyclone_panel.json").read_text())["cases"])
        self.assertEqual(len(manifest["shared_partitions"]), 26)
        self.assertEqual(len(manifest["validation_outcomes"]), 26)
        self.assertEqual(sum(job["expected_failure"] == "unsupported_input" for job in manifest["validation_outcomes"]), 1)
        self.assertEqual(manifest["root_decision"]["column"], 0)
        self.assertEqual(manifest["root_decision"]["value"], 1)
        self.assertEqual(manifest["root_decision"]["frequency_scale"], "ccf_obs")
        self.assertEqual(len(manifest["pilot_variants"]), 12)
        self.assertEqual({job["settings"]["threads"] for job in manifest["pilot_variants"]}, {1, 4})
        self.assertEqual({job["repeat"] for job in manifest["pilot_variants"]}, {1, 2, 3})
        for key, expected in {"validation_cpu_hours": 4, "pilot_cpu_hours": 30,
                "validation_inference_seconds": 900, "validation_extraction_seconds": 300,
                "pilot_inference_seconds": 3600, "pilot_extraction_seconds": 600, "memory": "6g"}.items():
            self.assertEqual(manifest["budget"][key], expected)

    def test_changed_source_partition_pin_root_setting_or_identifier_rejected(self):
        manifest = panel.build(self.root)
        path = self.root / "manifests/phyclone_panel.json"
        before = path.read_bytes()
        path.write_bytes(before + b"\n")
        with self.assertRaisesRegex(ValueError, "source-panel hash changed"):
            panel.check(manifest, self.root)
        path.write_bytes(before)
        part = self.root / manifest["shared_partitions"][0]["artifact_path"]
        (part.parent / "clusters.tsv").write_text("changed\n")
        with self.assertRaisesRegex(ValueError, "partition file hash"):
            panel.check(manifest, self.root)
        (part.parent / "clusters.tsv").write_text("mutation_id\tcluster_id\nm1\t1\n")
        for change in (lambda m: m["root_decision"].update(value=0),
                       lambda m: m["tool_settings"].update(threads=8),
                       lambda m: m["d3_selection"].update(resolved_tumour="private-D3-identifier"),
                       lambda m: m["validation_outcomes"][0].update(case_id="undeclared")):
            altered = copy.deepcopy(manifest)
            change(altered)
            with self.assertRaisesRegex(ValueError, "restricted D3 identifiers"):
                panel.check(altered, self.root)
        self.write("envs/pins.json", {"sources": {"fastBE": {"commit": "changed"}}})
        with self.assertRaisesRegex(ValueError, "pinned commit"):
            panel.check(manifest, self.root)

    def test_requests_reject_undeclared_case_mode_bundle_setting_repeat(self):
        manifest = panel.build(self.root)
        for job in manifest["validation_outcomes"] + manifest["pilot_variants"]:
            self.assertTrue(panel.validate_request(manifest, job["case_id"], job["mode"], job["bundle"],
                                                   job["settings"], job["repeat"]))
        case = manifest["cases"][0]["panel_id"]
        for kwargs in ({"case_id": "absent"}, {"mode": "unknown"}, {"bundle": 2}, {"bundle": True},
                       {"settings": {"threads": 1}}, {"settings": {**panel.SETTINGS, "seed": 1}},
                       {"settings": {**panel.SETTINGS, "threads": True}},
                       {"repeat": 4}, {"repeat": True}):
            request = {"case_id": case, "mode": "estimated-pyclone-vi", **kwargs}
            with self.subTest(request=request), self.assertRaises(ValueError):
                panel.validate_request(manifest, **request)

    def test_historical_noise_outcome_survives_new_amendment_partition(self):
        manifest = panel.build(self.root)
        self.write("data/derived/D1-CONIPHER_Noise-LTXSIM001/synthetic-oracle/bundle-1/artifact.json",
                   {"amendment": True})
        panel.check(manifest, self.root)

    def test_create_refuses_overwrite(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 0)
            path = self.root / "manifests/fastbe_panel.json"
            before = path.read_bytes()
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 1)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(panel.main(["check", "--root", str(self.root)]), 0)


if __name__ == "__main__":
    unittest.main()
