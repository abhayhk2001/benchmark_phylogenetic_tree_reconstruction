"""Readiness gates and privacy for artifact-derived aggregate reports."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import phyclone_reports as reports


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.secret = "PRIVATE_PATIENT_TUMOUR_REGION_MUTATION_9128"
        cases = [{"panel_id": "D1-clean", "collection": "D1", "K": "3", "preprocessing_modes": ["estimated-pyclone-vi", "synthetic-oracle"], "naive_check": True},
                 {"panel_id": "D1-hard", "collection": "D1", "K": "30", "role": "hard-case", "preprocessing_modes": ["estimated-pyclone-vi"]}]
        for patient in ("2", "3", "9"):
            for config in ("WGS", "WGS-targeted"):
                cases.append({"panel_id": f"D2-{patient}-{config}", "collection": "D2", "patient": patient,
                              "preprocessing_modes": ["estimated-pyclone-vi", "archived-hgsoc-study"]})
        self.panel = {
            "cases": cases, "validation_variant": {"seed_bundle": 1, "num_chains": 1, "burnin": 100, "num_iters": 500},
            "pilot_variants": {"cases": ["D1-clean", "D1-hard"], "seed_bundles": list(range(1, 6)), "num_chains": [1, 4],
                               "iterations": [{"burnin": 1000, "num_iters": 10000}, {"burnin": 2000, "num_iters": 20000}]},
            "budget": {"validation_safety_limit_seconds": 300, "pilot_cpu_hours": 48,
                       "pilot_safety_limit_seconds": 3600, "memory": "6g"},
            "phyclone_settings": {"outlier_configuration": {"status": "frozen-after-input-cross-check"}},
        }
        self.write("manifests/phyclone_panel.json", self.panel)
        self.write("data/canonical/D3-selected/metadata.json", {
            "patient_id": self.secret, "tumour_id": self.secret,
            "universe": {"samples": [self.secret], "mutations": [self.secret]}})
        self.write("data/canonical/D3-selection.json", {
            "patient_id": self.secret, "tumour_id": self.secret, "samples": [self.secret],
            "aggregates": {"eligible_regions": 4, "mutations": 20, "observations": 80,
                           "measured_zero_alt": 3, "missing_observations": 2, "excluded_observations": 4}})

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def result(self, planned, phase="validation", native=False):
        result = copy.deepcopy(planned)
        result.update(phase=phase, run_id="phyclone-fixture", failure_class=None,
                      failure_detail=self.secret, patient_id=self.secret, sample_ids=[self.secret],
                      native_summary={"failure_class": None, "denominator": 4, "private_mutation": self.secret,
                                      "pairs": {"native_support": {"resolved_coverage": .75, "cluster_forced_coverage": 1,
                                                                    "inferred_coverage": .625, "cluster_forced_pairs": 2, "inferred_pairs": 4}}})
        paths = []
        for stage in ("inference", "summaries"):
            path = f"runs/{phase}-{stage}/execution.json"
            self.write(path, {"run_id": f"{phase}-{stage}", "exit_status": 0, "emulated": not native,
                              "host": {"os": "Linux" if native else "Darwin", "arch": "amd64" if native else "arm64"},
                              "container_arch": "amd64", "inputs": {"unchanged": True, "private_id": self.secret},
                              "limits": {"cpus": "1"}, "elapsed_seconds": 2, "user_seconds": 1, "system_seconds": .1,
                              "peak_rss_kib": 1024, "command": [self.secret]})
            paths.append(path)
        result["execution_records"] = paths
        return result

    def test_generated_reports_keep_d3_identifiers_private(self):
        self.panel["cases"] += [
            {"panel_id": "loss-control", "collection": "D1", "unit": "FS-CRP_Loss", "case": "loss_prop_0.0_run0", "preprocessing_modes": ["estimated-pyclone-vi"]},
            {"panel_id": "cn-control", "collection": "D1", "unit": "Copy_Number_Error", "case": "case_error_0.0", "preprocessing_modes": ["estimated-pyclone-vi"]}]
        self.panel["phyclone_settings"]["outlier_configuration"]["archived_flag_uncertainty"] = "Original command flags unavailable; pinned README and available columns determine the declared choice."
        self.write("manifests/phyclone_panel.json", self.panel)
        planned = next(item for item in reports.expected_runs(self.panel, "validation") if item["case_id"] == "D3-selected")
        result = self.result(planned)
        result["failure_class"] = "timeout"
        oracle = self.result(next(item for item in reports.expected_runs(self.panel, "validation")
                                  if item["preprocessing_mode"] == "synthetic-oracle"))
        oracle.update(failure_class="unsupported_input",
                      failure_detail="synthetic oracle unsupported: 42 mutations have no true biological clone (-1); universe retained")
        self.write("runs/phyclone_validation_results.json", [result, oracle])
        self.write("runs/phyclone_preprocessing_retries.json", [{"case_id": "D2-2-WGS", "mode": "archived-hgsoc-study",
                                                                "private": self.secret}])
        self.write("runs/phyclone_unit_checks.json", {"unit_tests": {"status": "passed", "exit_status": 0, "tests_run": 74, "private": self.secret},
                                                     "openspec": {"status": "passed", "exit_status": 0}})
        paths = reports.generate(self.root)
        text = "\n".join(path.read_text() for path in paths)
        self.assertNotIn(self.secret, text)
        self.assertIn("42 exported mutations have no true biological clone", text)
        self.assertIn("preserved without clamping", text)
        self.assertIn("4 eligible regions, 20 mutations and 80 observation-grid rows", text)
        self.assertIn("D3 aggregate", text)
        self.assertIn("3 patients with 6 assay configurations", text)
        self.assertIn("B = 100 and 20–30 tumours per cell remain provisional", text)
        self.assertIn("timeout", text)
        self.assertIn("74 unit tests passed", text)
        self.assertIn("--assign-loss-prob --outlier-prob 0.001", text)
        self.assertIn("Original command flags unavailable", text)
        self.assertIn("Positive-perturbation robustness is not established", text)
        self.assertIn("Forced coverage | Inferred coverage", text)
        self.assertIn("0.7500 | 1.0000 | 0.6250", text)
        self.assertNotIn("|\n\n|", text)

    def test_incomplete_panel_cannot_pass(self):
        planned = next(reports.expected_runs(self.panel, "validation"))
        self.write("runs/phyclone_validation_results.json", [self.result(planned)])
        _, phases = reports.collect(self.root)
        self.assertEqual(phases["validation"]["accounted"], 1)
        self.assertFalse(phases["validation"]["all_validated"])
        adapter, pilot = reports.report_text(self.root)
        self.assertIn("panel is incomplete", adapter)
        self.assertIn("gate is open", pilot)
        self.assertIn("no native capacity or inference settings are recommended", pilot)

    def test_native_gate_requires_nonemulated_x86_linux(self):
        planned = next(reports.expected_runs(self.panel, "pilot"))
        result = self.result(planned, "pilot", native=True)
        self.write("runs/phyclone_pilot_results.json", [result])
        _, phases = reports.collect(self.root)
        self.assertEqual(phases["pilot"]["native"], 1)
        self.assertFalse(phases["pilot"]["native_complete"])
        self.assertIn("**1/40 planned pilot variants", reports.report_text(self.root)[1])
        for path in result["execution_records"]:
            record = reports.read_json(self.root / path)
            record["emulated"] = True
            self.write(path, record)
        _, phases = reports.collect(self.root)
        self.assertEqual(phases["pilot"]["native"], 0)
        self.assertIn("Emulated (correctness only)", reports.report_text(self.root)[1])
        for record in ({"emulated": False, "host": {"os": "Darwin", "arch": "amd64"}, "container_arch": "amd64"},
                       {"emulated": None, "host": {"os": "Linux", "arch": "amd64"}, "container_arch": "amd64"}):
            self.assertFalse(reports.native_eligible(record))

    def test_claimed_success_without_native_artifacts_is_invalid(self):
        planned = next(reports.expected_runs(self.panel, "validation"))
        result = self.result(planned)
        del result["native_summary"]
        self.write("runs/phyclone_validation_results.json", [result])
        _, phases = reports.collect(self.root)
        self.assertEqual(phases["validation"]["counts"]["invalid_output"], 1)
        self.assertEqual(phases["validation"]["counts"]["validated"], 0)

    def test_current_per_run_result_overrides_stale_aggregate(self):
        planned = next(reports.expected_runs(self.panel, "validation"))
        stale = self.result(planned)
        self.write("runs/phyclone_validation_results.json", [stale])
        current = copy.deepcopy(stale)
        current["failure_class"] = "invalid_output"
        self.write("runs/phyclone-fixture/result.json", current)
        _, phases = reports.collect(self.root)
        self.assertEqual(phases["validation"]["counts"]["invalid_output"], 1)
        self.assertEqual(phases["validation"]["counts"]["validated"], 0)


if __name__ == "__main__":
    unittest.main()
