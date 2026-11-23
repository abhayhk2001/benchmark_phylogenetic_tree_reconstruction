"""Reports regenerate exactly, account for failures, and emit D3 aggregates only."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pairtree_orchard_reports as reports


class PairtreeOrchardReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.secret = "RESTRICTED_D3_PATIENT_REGION_MUTATION_1234"
        cases = [{"panel_id": "D1-clean", "collection": "D1", "unit": "CONIPHER_No-Noise", "stratum": "primary-clean",
                  "source_files": [{"relative_path": "clean/input.tsv"}, {"relative_path": "clean/corrected_ssms.tsv"}]},
                 {"panel_id": "D1-hard", "collection": "D1", "unit": "Pairtree", "stratum": "model-violation"}]
        for patient in (2, 3, 9):
            for config in ("wgs", "wgs_t"):
                cases.append({"panel_id": f"D2-p{patient}_{config}", "collection": "D2", "patient": str(patient), "stratum": "hgsoc"})
        self.jobs = {tool: [{"case_id": case, "mode": "estimated-pyclone-vi", "bundle": 1,
                            "settings": {"effort": 1}, "same_seed_repeat": False}
                           for case in ("D1-clean", "D1-hard", "D3-selected")] for tool in reports.TOOLS}
        self.panel = {"cases": cases, "source_panel": {"sha256": "0" * 64}, "validation_outcomes": self.jobs,
            "pilot_variants": {tool: [*jobs[:2], {**jobs[0], "same_seed_repeat": True}]
                               for tool, jobs in self.jobs.items()},
            "budget": {tool: {"validation_cpu_hours": 12, "pilot_cpu_hours": 110 if tool == "pairtree" else 26,
                       "cpus": 1, "memory": "6g", "validation_inference_seconds": 900,
                       "validation_extraction_seconds": 300, "pilot_inference_seconds": 3600,
                       "pilot_extraction_seconds": 600} for tool in reports.TOOLS}}
        self.write("manifests/pairtree_orchard_panel.json", self.panel)
        self.write("data/canonical/D3-selected/metadata.json", {"tumour_id": self.secret, "samples": [self.secret]})
        self.write("data/derived/D3-selected/estimated-pyclone-vi/bundle-1/morris/artifact.json",
            {"selected_samples": [self.secret], "input_clusters": {self.secret: self.secret},
             "exclusions": {self.secret: {"reasons": [self.secret]}}, "excluded_mutations": 12,
             "clipped_observations": 7, "exclusion_agreement": {"same_mutation_set": True}})

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def result(self, tool, job, phase="validation", native=False, failure=None):
        tag = tool + "-" + phase + "-" + job["case_id"] + ("-repeat" if job.get("same_seed_repeat") else "")
        result = {"job": copy.deepcopy(job), "tool": tool, "phase": phase, "case_id": job["case_id"],
            "preprocessing_mode": job["mode"], "failure_class": failure, "failure_detail": self.secret,
            "input_file_hashes": {"inputs.ssm": "ssm-hash", "inputs.params.json": "params-hash"},
            "input_artifact_sha256": "artifact-hash", "native_summary": {"failure_class": None,
                "representative_signature": [[self.secret, self.secret]], "candidate_count": 2,
                "unique_structures": 2, "representative_index": 1, "representative_tie": False,
                "representative_coverage": {"resolved_coverage": .8, "cluster_forced_coverage": 1,
                    "inferred_coverage": .7, "cluster_forced_pairs": 2, "inferred_pairs": 8}},
            "execution_records": []}
        for step in ("inference", "extraction"):
            path = f"runs/{tag}-{step}/execution.json"
            self.write(path, {"run_id": f"{tag}-{step}", "emulated": not native, "exit_status": 0,
                "host": {"os": "Linux" if native else "Darwin", "arch": "amd64" if native else "arm64"},
                "container_arch": "amd64", "inputs": {"unchanged": True, "private": self.secret},
                "limits": {"cpus": "1"}, "elapsed_seconds": 2, "user_seconds": 1, "system_seconds": .1,
                "peak_rss_kib": 1024, "command": [self.secret]})
            result["execution_records"].append(path)
        return result

    def test_regeneration_aggregates_private_fields_and_source_provenance(self):
        for tool in reports.TOOLS:
            self.write(f"runs/{tool}_validation_results.json", [self.result(tool, self.jobs[tool][0]),
                self.result(tool, self.jobs[tool][1], failure="timeout"), self.result(tool, self.jobs[tool][2])])
            self.write(f"runs/{tool}_example_parity.json", {"passed": True,
                "same_seed_extracted_identical": True, "same_seed_bit_identical": False,
                "same_seed_member_payloads_identical": True, "command": [self.secret]})
        sources = {field: {"comparison": "independent", "canonical_source": "data/extracted/D1/clean/input.tsv",
            "archived_source": "data/extracted/D1/clean/corrected_ssms.tsv"} for field in ("alt_counts", "ref_counts", "depth")}
        self.write("runs/morris-crosscheck.json", {"comparisons": [{"case_id": "D1-clean", "comparisons": [
            {"tool": tool, "comparison": "independent", "observations_checked": 10, "raw_differences": {},
             "omega_differences": 3, "unexplained_omega_differences": 0, "raw_field_comparisons": sources,
             "garbage_policy": {"archived_garbage_mutations": 5}, "omega_explanation": self.secret}
            for tool in reports.TOOLS]}, {"case_id": "D3-selected", "comparisons": [
                {"tool": "pairtree", "comparison": self.secret}]}]})
        paths = reports.generate(self.root)
        self.assertEqual(len(paths), 4)
        before = [path.read_bytes() for path in paths]
        reports.generate(self.root)
        self.assertEqual([path.read_bytes() for path in paths], before)
        text = "\n".join(path.read_text() for path in paths)
        self.assertNotIn(self.secret, text)
        self.assertIn("D3 aggregate", text)
        self.assertIn("6 assay configurations within 3 patients", text)
        self.assertIn("3/3 planned outcomes retained", text)
        self.assertIn("3/3 available case/mode outcomes have identical", text)
        self.assertIn("timeout=1", text)
        self.assertIn("0.8000 | 1.0000 | 0.7000 | 2 | 8", text)
        self.assertIn("canonical source `data/extracted/D1/clean/input.tsv`", text)
        self.assertIn("B = 100 and 20–30 tumours per cell", text)
        self.assertIn("original-input seed variation and future count-bootstrap stability", text)
        self.assertIn("pairtree_documented_tree_probability", text)
        self.assertIn("orchard_approximate_candidate_support", text)
        self.assertIn("Same-seed archive bytes identical: no", text)
        self.assertIn("Same-seed member payloads identical: yes", text)
        self.assertIn("fractional-CN eligibility decisions remain open", text)
        for path in paths:
            self.assertIn("D3 aggregate | 12 | 7 | yes", path.read_text())
            self.assertIn("CONIPHER noise is a model-violation stratum", path.read_text())
        self.assertNotIn("|\n\n|", text)

    def test_missing_and_emulated_results_never_satisfy_native_gate(self):
        for tool in reports.TOOLS:
            self.write(f"runs/{tool}_validation_results.json", [self.result(tool, self.jobs[tool][0])])
            self.write(f"runs/{tool}_pilot_results.json", [self.result(tool, self.jobs[tool][0], "pilot")])
        _, tools = reports.collect(self.root)
        for phases in tools.values():
            self.assertEqual(phases["validation"]["accounted"], 1)
            self.assertEqual(phases["pilot"]["native"], 0)
        texts = reports.report_text(self.root)
        self.assertIn("panel is incomplete", texts["pairtree_adapter_validation.md"])
        self.assertIn("no native capacity or Orchard setting recommendation", texts["orchard_pilot.md"])

    def test_native_repeat_separate_and_nonzero_exit_invalid(self):
        for tool in reports.TOOLS:
            jobs = self.panel["pilot_variants"][tool]
            results = [self.result(tool, jobs[0], "pilot", native=True),
                       self.result(tool, jobs[-1], "pilot", native=True)]
            self.write(f"runs/{tool}_pilot_results.json", results)
            result = self.result(tool, self.jobs[tool][0])
            record = json.loads((self.root / result["execution_records"][0]).read_text())
            record["exit_status"] = 1
            self.write(result["execution_records"][0], record)
            self.write(f"runs/{tool}_validation_results.json", [result])
        _, tools = reports.collect(self.root)
        for phases in tools.values():
            self.assertEqual(phases["pilot"]["native"], 2)
            self.assertEqual(phases["pilot"]["accounted"], 2)
            self.assertEqual(phases["validation"]["counts"]["invalid_output"], 1)

    def test_invalid_weights_keep_representative_but_never_count_as_validated(self):
        result = self.result("pairtree", self.jobs["pairtree"][0], failure="incomplete_uncertainty_extraction")
        self.write("runs/pairtree_validation_results.json", [result])
        text = reports.report_text(self.root)["pairtree_adapter_validation.md"]
        self.assertIn("incomplete_uncertainty_extraction", text)
        self.assertIn("0 have validated native artifacts", text)
        self.assertIn("0.8000 | 1.0000 | 0.7000", text)


if __name__ == "__main__":
    unittest.main()
