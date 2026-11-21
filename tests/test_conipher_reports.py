"""Reports account for failures, preserve host gates, and emit no restricted IDs."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import conipher_reports as reports


class ConipherReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.secret = "RESTRICTED_D3_PATIENT_REGION_MUTATION_1234"
        cases = [{"panel_id": "D1-clean", "collection": "D1", "unit": "CONIPHER_No-Noise", "stratum": "conipher-clean"},
                 {"panel_id": "D1-hard", "collection": "D1", "unit": "Pairtree", "stratum": "pearsim/pairtree"}]
        for patient in (2, 3, 9):
            for config in ("wgs", "wgs_t"):
                cases.append({"panel_id": f"D2-p{patient}_{config}", "collection": "D2", "patient": str(patient), "stratum": "hgsoc"})
        self.jobs = [{"case_id": case, "mode": "estimated-pyclone-vi", "bundle": 1,
                      "n_clusters_to_move": 5, "path": "primary"} for case in ("D1-clean", "D1-hard", "D3-selected")]
        self.panel = {"cases": cases, "source_panel": {"sha256": "0" * 64}, "validation_outcomes": self.jobs,
            "pilot_variants": [*self.jobs[:2], {**self.jobs[0], "same_seed_repeat": True}],
            "budget": {"validation_cpu_hours": 8, "pilot_cpu_hours": 26, "cpus": 1, "memory": "6g",
                       "validation_inference_seconds": 900, "validation_extraction_seconds": 300,
                       "pilot_inference_seconds": 3600, "pilot_extraction_seconds": 600}}
        self.write("manifests/conipher_panel.json", self.panel)
        self.write("data/canonical/D3-selected/metadata.json", {"tumour_id": self.secret, "samples": [self.secret]})
        self.write("data/derived/D3-selected/estimated-pyclone-vi/conipher/artifact.json",
            {"selected_samples": [self.secret], "input_clusters": {self.secret: self.secret}, "excluded_mutations": 12,
             "clipped_observations": 7, "exclusion_agreement": {"same_mutation_set": True}})

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def result(self, job, phase="validation", native=False, failure=None):
        tag = phase + "-" + job["case_id"] + ("-repeat" if job.get("same_seed_repeat") else "")
        result = {"job": copy.deepcopy(job), "phase": phase, "case_id": job["case_id"],
                  "preprocessing_mode": job["mode"], "failure_class": failure, "failure_detail": self.secret,
                  "native_summary": {"failure_class": None, "default_signature": [[self.secret, self.secret]],
                     "unique_alternatives": 2, "copy_number_removed_clusters": 3, "native_excluded_mutations": 4,
                     "merge_induced_same_clone_pairs": 5, "default_coverage": {"resolved_coverage": .8,
                         "cluster_forced_coverage": 1, "inferred_coverage": .7}}, "execution_records": []}
        for step in ("inference", "extraction"):
            path = f"runs/{tag}-{step}/execution.json"
            self.write(path, {"run_id": f"{tag}-{step}", "emulated": not native, "exit_status": 0,
                "host": {"os": "Linux" if native else "Darwin", "arch": "amd64" if native else "arm64"},
                "container_arch": "amd64", "inputs": {"unchanged": True, "private": self.secret},
                "limits": {"cpus": "1"}, "elapsed_seconds": 2, "user_seconds": 1, "system_seconds": .1,
                "peak_rss_kib": 1024, "command": [self.secret]})
            result["execution_records"].append(path)
        return result

    def test_aggregate_reports_reproduce_without_private_fields(self):
        results = [self.result(self.jobs[0]), self.result(self.jobs[1], failure="timeout"), self.result(self.jobs[2])]
        self.write("runs/conipher_validation_results.json", results)
        self.write("runs/conipher-crosscheck.json", {"comparisons": [{"case_id": "D1-clean", "rows_checked": 10,
            "raw_differences": {}, "derived_field_differences": {"MUT_COPY": 2, "CCF_OBS": 3, "CCF_PHYLO": 4},
            "formula_fields_checked": 30, "formula_mismatches": {"MUT_COPY": 0, "CCF_OBS": 0, "CCF_PHYLO": 0}, "unexplained_derived_differences": 0,
            "derived_explanation": self.secret}]})
        paths = reports.generate(self.root)
        before = [path.read_bytes() for path in paths]
        reports.generate(self.root)
        self.assertEqual([path.read_bytes() for path in paths], before)
        text = "\n".join(path.read_text() for path in paths)
        self.assertNotIn(self.secret, text)
        self.assertIn("D3 aggregate", text)
        self.assertIn("6 assay configurations within 3 patients", text)
        self.assertIn("3/3 planned outcomes retained", text)
        self.assertIn("timeout=1", text)
        self.assertIn("synthetic chromosomes; removal is non-biological", text)
        self.assertIn("0.8000 | 1.0000 | 0.7000", text)
        self.assertIn("30 fields; 0 formula mismatches", text)
        self.assertIn("FS-CRP has no archived CONIPHER input", text)
        self.assertIn("reference circularity", text)
        self.assertIn("B = 100 and 20–30 tumours per cell", text)
        self.assertIn("original-input seed variation and future count-bootstrap stability", text)
        self.assertNotIn("|\n\n|", text)

    def test_missing_results_do_not_pass_and_emulation_never_native(self):
        self.write("runs/conipher_validation_results.json", [self.result(self.jobs[0])])
        self.write("runs/conipher_pilot_results.json", [self.result(self.jobs[0], "pilot")])
        _, phases = reports.collect(self.root)
        self.assertEqual(phases["validation"]["accounted"], 1)
        self.assertEqual(phases["pilot"]["native"], 0)
        adapter, pilot = reports.report_text(self.root)
        self.assertIn("panel is incomplete", adapter)
        self.assertIn("no native capacity or CONIPHER setting recommendation", pilot)

    def test_native_host_gate_and_repeat_are_separate(self):
        jobs = self.panel["pilot_variants"]
        self.write("runs/conipher_pilot_results.json", [self.result(jobs[0], "pilot", native=True),
                                                      self.result(jobs[-1], "pilot", native=True)])
        _, phases = reports.collect(self.root)
        self.assertEqual(phases["pilot"]["native"], 2)
        self.assertEqual(phases["pilot"]["accounted"], 2)

    def test_nonzero_exit_cannot_be_validated(self):
        result = self.result(self.jobs[0])
        path = result["execution_records"][0]
        record = json.loads((self.root / path).read_text())
        record["exit_status"] = 1
        self.write(path, record)
        self.write("runs/conipher_validation_results.json", [result])
        _, phases = reports.collect(self.root)
        self.assertEqual(phases["validation"]["counts"]["invalid_output"], 1)


if __name__ == "__main__":
    unittest.main()
