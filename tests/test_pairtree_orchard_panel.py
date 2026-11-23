"""The two tools share a frozen panel, while search settings stay separate."""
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
import pairtree_orchard_panel as panel


class PairtreeOrchardPanelTests(unittest.TestCase):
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
        source = {"cases": cases, "d3_selection": {"resolved_identifiers": "data/canonical/D3-selection.json"},
                  "d3_source_files": [], "provisional_full_benchmark": {"B": 100, "freeze": False}}
        self.write("manifests/phyclone_panel.json", source)
        self.write("envs/pins.json", {"sources": {tool: {"commit": commit}
                   for tool, commit in panel.PINNED_COMMITS.items()}})
        for tool, commit in panel.PINNED_COMMITS.items():
            self.write(f"envs/{tool}/lock/image.json", {"tag": f"bench/{tool}:latest", "image_id": f"fixture-{tool}",
                       "labels": {"org.opencontainers.image.revision": commit}})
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

    def test_frozen_cases_partitions_jobs_seeds_and_budgets(self):
        manifest = panel.build(self.root)
        panel.check(manifest, self.root)
        self.assertEqual(manifest["cases"], json.loads((self.root / "manifests/phyclone_panel.json").read_text())["cases"])
        self.assertEqual(len(manifest["shared_partitions"]), 26)
        self.assertTrue(all(row["partition_bundle"] == 1 for row in manifest["shared_partitions"]))
        for tool, pilot_count in (("pairtree", 40), ("orchard", 21)):
            jobs = manifest["validation_outcomes"][tool]
            self.assertEqual(len(jobs), 26)
            self.assertEqual(sum(job["expected_failure"] == "unsupported_input" for job in jobs), 1)
            self.assertEqual(len(manifest["pilot_variants"][tool]), pilot_count)
            self.assertEqual([row[tool] for row in manifest["seed_bundles"]],
                             list(range(7001 if tool == "pairtree" else 8001, 7006 if tool == "pairtree" else 8006)))
            self.assertEqual(manifest["budget"][tool]["memory"], "6g")
            cap_hours = sum((job["settings"].get("tree_chains", 1) * 3600 + 600) / 3600
                            for job in manifest["pilot_variants"][tool])
            self.assertLessEqual(cap_hours, manifest["budget"][tool]["pilot_cpu_hours"])
        self.assertEqual(sum(job["same_seed_repeat"] for job in manifest["pilot_variants"]["orchard"]), 1)
        self.assertEqual(manifest["tool_settings"]["orchard"]["node_order"], "fsum")

    def test_source_hash_partition_content_and_pin_changes_rejected(self):
        manifest = panel.build(self.root)
        path = self.root / "manifests/phyclone_panel.json"
        before = path.read_text()
        path.write_text(before + "\n")
        with self.assertRaisesRegex(ValueError, "source-panel hash changed"):
            panel.check(manifest, self.root)
        path.write_text(before)
        part = self.root / manifest["shared_partitions"][0]["artifact_path"]
        (part.parent / "clusters.tsv").write_text("changed\n")
        with self.assertRaisesRegex(ValueError, "partition file hash"):
            panel.check(manifest, self.root)
        (part.parent / "clusters.tsv").write_text("mutation_id\tcluster_id\nm1\t1\n")
        image = self.root / "envs/orchard/lock/image.json"
        data = json.loads(image.read_text())
        data["labels"]["org.opencontainers.image.revision"] = "changed"
        image.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "pinned commit"):
            panel.check(manifest, self.root)

    def test_changed_manifest_and_restricted_identifier_rejected(self):
        original = panel.build(self.root)
        for change in (lambda m: m["seed_bundles"][0].update(pairtree=1),
                       lambda m: m["tool_settings"]["orchard"].update(beam_width=2),
                       lambda m: m["d3_selection"].update(resolved_tumour="private-D3-identifier"),
                       lambda m: m["validation_outcomes"]["pairtree"][0].update(case_id="undeclared")):
            manifest = copy.deepcopy(original)
            change(manifest)
            with self.assertRaisesRegex(ValueError, "restricted D3 identifiers"):
                panel.check(manifest, self.root)

    def test_undeclared_case_mode_seed_and_setting_rejected(self):
        manifest = panel.build(self.root)
        for tool in panel.SETTINGS:
            case = manifest["cases"][0]["panel_id"]
            panel.validate_request(manifest, tool, case, "estimated-pyclone-vi", 1)
            for job in manifest["pilot_variants"][tool]:
                validated = panel.validate_request(manifest, tool, job["case_id"], job["mode"], job["bundle"],
                                                   job["settings"], job["same_seed_repeat"])
                self.assertTrue(all(validated[key] == job[key]
                                    for key in ("case_id", "mode", "bundle", "settings", "same_seed_repeat")))
            for case_id, mode, bundle, settings in (("absent", "estimated-pyclone-vi", 1, None),
                    (case, "archived-hgsoc-study", 1, None), (case, "estimated-pyclone-vi", 6, None),
                    (case, "estimated-pyclone-vi", True, None),
                    (case, "estimated-pyclone-vi", 1, {**panel.SETTINGS[tool], "undeclared_setting": 1})):
                with self.subTest(tool=tool, case=case_id, mode=mode, bundle=bundle):
                    with self.assertRaises(ValueError):
                        panel.validate_request(manifest, tool, case_id, mode, bundle, settings)
        manifest["seed_bundles"][0]["orchard"] = 1
        with self.assertRaisesRegex(ValueError, "seed"):
            panel.validate_request(manifest, "orchard", case, "estimated-pyclone-vi", 1)

    def test_create_refuses_overwrite(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 0)
            path = self.root / "manifests/pairtree_orchard_panel.json"
            before = path.read_bytes()
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 1)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(panel.main(["check", "--root", str(self.root)]), 0)


if __name__ == "__main__":
    unittest.main()
