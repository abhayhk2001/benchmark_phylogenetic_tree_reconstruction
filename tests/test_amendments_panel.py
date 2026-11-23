"""Additive qualification selection, frozen provenance and runner isolation."""
import copy
from contextlib import redirect_stderr, redirect_stdout
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import amendments_panel as panel
import conipher_panel
import run_phyclone


class AmendmentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        cases = [{"panel_id": "D1-CONIPHER_Noise-noise", "unit": "CONIPHER_Noise", "role": "validation"},
                 {"panel_id": "D1-Pairtree-large", "unit": "Pairtree", "K": "100", "role": "validation"},
                 {"panel_id": "D1-Pairtree-hard-first8", "unit": "Pairtree", "K": "30", "role": "hard-case"}]
        for case in cases:
            case.update(preprocessing_modes=list(panel.MODES), selected_samples=["s"])
        self.source = {"cases": cases, "validation_variant": {"burnin": 100, "num_iters": 500,
                      "num_chains": 1, "seed_bundle": 1}, "budget": {}, "seed_bundles": [{"bundle": 1}]}
        for name in panel.SOURCE_PANELS:
            data = copy.deepcopy(self.source)
            if name == "conipher":
                data.update(conipher_settings={"n_clusters_to_move": 5}, shared_partitions=[], validation_outcomes=[])
            elif name == "pairtree_orchard":
                data.update(tool_settings={"pairtree": {"tree_chains": 1}, "orchard": {"beam_width": 1}},
                            budget={"pairtree": {}, "orchard": {}}, shared_partitions=[],
                            validation_outcomes={"pairtree": [], "orchard": []})
            elif name == "fastbe":
                data.update(tool_settings={"threads": 1, "assigned_root": 0}, shared_partitions=[], validation_outcomes=[])
            self.write(f"manifests/{name}_panel.json", data)
        self.inventory = [{"collection": "D1", "unit": unit, "case": case, "K": "", "S": "",
                           "archived_status": "FAIL" if run == 1 else "PASS"}
            for unit, prefix, suffix in (("FS-CRP_Loss", "loss_prop_", "_run"),
                                         ("Copy_Number_Error", "LTXSIM", "_error_"))
            for level in ("0.0", "0.1", "0.2") for run in (2, 1)
            for case in ([f"{prefix}{level}{suffix}{run}"] if unit == "FS-CRP_Loss" else [f"{prefix}{run:03d}{suffix}{level}"])]
        path = self.root / "reports/inventory_D1.tsv"
        path.parent.mkdir(parents=True)
        self.write_inventory(self.inventory)
        (self.root / "reports/inventory_D1_files.tsv").write_text("fixture\n")
        for target, value in (("source_files", [{"method": "phyclone_outliers", "relative_path": "input.tsv"}]),
                              ("samples", ["s"])):
            patch = mock.patch.object(panel.source, target, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n")

    def write_inventory(self, rows):
        with (self.root / "reports/inventory_D1.tsv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(self.inventory[0]), delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)

    def test_inventory_levels_sorted_identity_selection_and_separate_jobs(self):
        before = {path: path.read_bytes() for path in (self.root / "manifests").glob("*.json")}
        manifest = panel.build(self.root)
        panel.check(manifest, self.root)
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        for entry in manifest["perturbations"]:
            self.assertEqual(entry["positive_levels"], ["0.1", "0.2"])
            self.assertEqual(entry["absent_levels"], [])
            for chosen in entry["selected"]:
                self.assertIn(chosen["case"], {row["case"] for row in self.inventory})
                self.assertTrue(chosen["case"].endswith("run1") or chosen["case"].startswith("LTXSIM001_"))
        for tool, count in (("phyclone", 11), ("conipher", 9), ("pairtree", 9), ("orchard", 9), ("fastbe", 9)):
            jobs = manifest["outcomes"][tool]
            self.assertEqual(len(jobs), count)
            self.assertEqual(len({row["amendment_id"] for row in jobs}), count)
            self.assertTrue(all(row["phase"] == "amendment" and row["inference_seconds"] == 900
                                and row["extraction_seconds"] == 300 for row in jobs))
        self.assertFalse(any(row["case_id"].startswith("D3") for jobs in manifest["outcomes"].values() for row in jobs))
        # Pass/fail status never influences which identity is selected.
        changed = [{**row, "archived_status": "opposite"} for row in reversed(self.inventory)]
        self.assertEqual(panel.positive_selections(changed), manifest["perturbations"])

    def test_absent_level_recorded_without_substitution(self):
        rows = [row for row in self.inventory if "0.2" not in row["case"]]
        self.write_inventory(rows)
        manifest = panel.build(self.root)
        for entry in manifest["perturbations"]:
            self.assertEqual(entry["absent_levels"], ["0.2"])
            self.assertEqual(entry["positive_levels"], ["0.1"])
        self.assertEqual(len(manifest["outcomes"]["fastbe"]), 5)

    def test_hash_changes_and_modified_or_private_cases_rejected(self):
        manifest = panel.build(self.root)
        for item in manifest["source_panels"] + manifest["inventory_sources"]:
            path = self.root / item["path"]
            before = path.read_bytes()
            path.write_bytes(before + b"\n")
            with self.assertRaisesRegex(ValueError, "hash changed"):
                panel.check(manifest, self.root)
            path.write_bytes(before)
        for change in (lambda m: m["cases"][0].update(panel_id="private-D3-identifier"),
                       lambda m: m["outcomes"]["fastbe"][0]["settings"].update(threads=4),
                       lambda m: m["perturbations"][0].update(absent_levels=["0.3"])):
            changed = copy.deepcopy(manifest)
            change(changed)
            with self.assertRaisesRegex(ValueError, "D3 identifiers"):
                panel.check(changed, self.root)

    def test_request_rejects_undeclared_identity_mode_bundle_settings(self):
        manifest = panel.build(self.root)
        job = manifest["outcomes"]["fastbe"][0]
        self.assertEqual(panel.validate_request(manifest, "fastbe", job["case_id"], job["mode"]), job)
        for tool, case_id, mode, bundle, settings in (("other", job["case_id"], job["mode"], 1, None),
                ("fastbe", "undeclared", job["mode"], 1, None),
                ("fastbe", job["case_id"], "archived-hgsoc-study", 1, None),
                ("fastbe", job["case_id"], job["mode"], True, None),
                ("fastbe", job["case_id"], job["mode"], 1, {"threads": 4})):
            with self.assertRaises(ValueError):
                panel.validate_request(manifest, tool, case_id, mode, bundle, settings)

    def test_frozen_noise_unsupported_record_survives_new_amendment_partition(self):
        case_id = "D1-CONIPHER_Noise-LTXSIM001"
        before = conipher_panel.partition(self.root, case_id, "synthetic-oracle")
        self.write(f"data/derived/{case_id}/synthetic-oracle/bundle-1/artifact.json", {"new": "amendment"})
        self.assertEqual(conipher_panel.partition(self.root, case_id, "synthetic-oracle"), before)
        self.assertEqual(before["status"], "unsupported_input")

    def test_create_never_overwrites_manifest(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 0)
            path = self.root / "manifests/qualification_amendments.json"
            before = path.read_bytes()
            self.assertEqual(panel.main(["create", "--root", str(self.root)]), 1)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(panel.main(["check", "--root", str(self.root)]), 0)

    def test_phyclone_amendment_stages_use_harmonized_caps(self):
        with mock.patch.object(run_phyclone, "ROOT", self.root), mock.patch.object(run_phyclone.subprocess, "run") as launch:
            config = {"budget": {"amendment_inference_seconds": 900, "amendment_extraction_seconds": 300,
                                "amendment_cpu_hours": 1, "memory": "6g"}}
            for stage, seconds in (("inference", "900"), ("extraction", "300")):
                with self.assertRaisesRegex(run_phyclone.CaseFailure, "wrapper could not start"):
                    run_phyclone.execute(config, "amendment", "phyclone-new-" + stage, [], ["phyclone"], {}, 1, 1, stage=stage)
                args = launch.call_args.args[0]
                self.assertEqual(args[args.index("--timeout") + 1], seconds)

    def test_tool_receipts_merge_without_losing_historical_amendment_results(self):
        manifest = panel.build(self.root)
        self.write("manifests/qualification_amendments.json", manifest)
        digest = panel.source.sha256(self.root / "manifests/qualification_amendments.json")
        self.write(manifest["records"], {"manifest_sha256": digest, "outcomes": {"phyclone": [{"amendment_id": "existing"}]}})
        self.write("runs/qualification_amendments_fastbe_results.json", {"manifest_sha256": digest,
                   "outcomes": {"fastbe": [{"amendment_id": "new"}]}})
        combined = panel.merge_records(manifest, self.root)
        self.assertEqual(set(combined["outcomes"]), {"phyclone", "fastbe"})
        self.assertEqual(combined, json.loads((self.root / manifest["records"]).read_text()))
        job = manifest["outcomes"]["phyclone"][0]
        self.write(f"runs/phyclone-{job['case_id']}-{job['mode']}-amendment-b1-c1-n500/result.json",
            {"case_id": job["case_id"], "preprocessing_mode": job["mode"], "phase": "amendment", "failure_class": None})
        combined = panel.merge_records(manifest, self.root)
        self.assertEqual({row["amendment_id"] for row in combined["outcomes"]["phyclone"]},
                         {"existing", job["amendment_id"]})
        self.write("runs/qualification_amendments_fastbe_results.json", {"manifest_sha256": "changed", "outcomes": {}})
        with self.assertRaisesRegex(ValueError, "different amendment manifest"):
            panel.merge_records(manifest, self.root)

    def test_preprocessing_failure_is_retained_and_not_relaunched(self):
        import phyclone_preprocess as prep
        manifest = {"cases": [{"panel_id": "tiny"}], "outcomes": {"phyclone": [{"case_id": "tiny", "mode": "synthetic-oracle"}]}}
        self.write("manifests/qualification_amendments.json", manifest)
        (self.root / "data/canonical/tiny").mkdir(parents=True)
        with mock.patch.object(prep, "prepare", side_effect=prep.PreprocessingError("fixture retained failure")) as launch:
            first = panel.prepare(manifest, self.root)
            self.assertEqual(first[0]["failure_class"], "preprocessing_failure")
            self.assertEqual(first[0]["artifact_sha256"], None)
            self.assertEqual(panel.prepare(manifest, self.root), first)
            self.assertEqual(launch.call_count, 1)


if __name__ == "__main__":
    unittest.main()
