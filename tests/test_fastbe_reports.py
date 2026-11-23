import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fastbe_reports as reports


class FastbeReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.secret = "PRIVATE_D3_PATIENT_SAMPLE_MUTATION_12345"
        self.settings = {"threads": 1, "assigned_root": 0, "beam_width": -1}
        cases = [{"panel_id": "D1-clean", "collection": "D1", "family_type": "primary-clean", "stratum": "clean"},
                 {"panel_id": "D1-hard", "collection": "D1", "family_type": "primary-clean", "stratum": "pearsim"},
                 {"panel_id": "D1-noise", "collection": "D1", "family_type": "model-violation", "stratum": "noise"}]
        cases += [{"panel_id": f"D2-p{patient}-{assay}", "collection": "D2", "patient": str(patient),
                   "family_type": "clinical", "stratum": "hgsoc"}
                  for patient in (2, 3, 9) for assay in ("wgs", "wgs_t")]
        self.jobs = [self.job(case) for case in ("D1-clean", "D1-noise", "D3-selected")]
        self.pilot = [self.job(case, threads=threads, repeat=repeat) for case in ("D1-clean", "D1-hard")
                      for threads in (1, 4) for repeat in (1, 2, 3)]
        self.panel = {"cases": cases, "source_panel": {"sha256": "0" * 64},
            "validation_outcomes": self.jobs, "pilot_variants": self.pilot,
            "budget": {"validation_cpu_hours": 4, "pilot_cpu_hours": 30, "validation_inference_seconds": 900,
                       "validation_extraction_seconds": 300, "pilot_inference_seconds": 3600,
                       "pilot_extraction_seconds": 600, "memory": "6g"}}
        self.amendment = {"cases": [cases[2]], "outcomes": {tool: [dict(self.job("D1-noise"),
            amendment_id=f"{tool}-noise", reason="oracle-truth-noise-exclusion", inference_seconds=900,
            extraction_seconds=300)] for tool in reports.TOOLS}}
        self.write("manifests/fastbe_panel.json", self.panel)
        self.write("manifests/qualification_amendments.json", self.amendment)
        self.amendment_hash = reports.c.sha256(self.root / "manifests/qualification_amendments.json")
        self.write("data/derived/D3-selected/estimated-pyclone-vi/bundle-1/fastbe/artifact.json",
            {"excluded_mutations": 12, "clipped_observations": 7, "selected_samples": [self.secret],
             "exclusions": {self.secret: {"reasons": [self.secret]}}})
        self.write("manifests/sources.json", {"licence_requests": {"fastBE": {
            "request_date": "2026-11-21", "url": "https://github.com/raphael-group/fastBE/issues/2",
            "response": None, "redistributable": False}}})

    def job(self, case, threads=1, repeat=1):
        return {"case_id": case, "mode": "estimated-pyclone-vi", "bundle": 1,
                "settings": {**self.settings, "threads": threads}, "repeat": repeat}

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def result(self, job, phase="validation", *, tool="fastbe", native=False, failure=None):
        run_id = f"{tool}-{job['case_id']}-{phase}-t{job['settings']['threads']}-r{job['repeat']}"
        values = {"resolved_coverage": .8, "cluster_forced_coverage": 1, "inferred_coverage": 0,
                  "cluster_forced_pairs": 2, "inferred_pairs": 8, "inferred_retained_pairs": 0,
                  "inferred_retained_denominator_zero": True}
        summary = ({"pairs": {"map": values}} if tool == "phyclone" else
                   {"default_coverage" if tool == "conipher" else "representative_coverage": values})
        summary["representative_signature"] = [["1", "0"], ["2", "1"]]
        result = {"job": copy.deepcopy(job), "phase": phase, "tool": tool, "case_id": job["case_id"],
            "preprocessing_mode": job["mode"], "run_id": run_id, "failure_class": failure,
            "failure_detail": self.secret, "input_artifact_sha256": "same-input-hash", "private": self.secret,
            "native_summary": summary, "execution_records": [], "clipped_observations": 17,
            "extraction": {"elapsed_seconds": .1, "cap_seconds": 600 if phase == "pilot" else 300},
            "stage_outcomes": {"extraction": "validated"}, "native_support": "not_applicable"}
        if "amendment_id" in job:
            result["amendment_id"] = job["amendment_id"]
        for step in (("inference",) if tool == "fastbe" else ("inference", "extraction")):
            path = f"runs/{run_id}-{step}/execution.json"
            self.write(path, {"run_id": f"{run_id}-{step}", "emulated": not native, "exit_status": 0,
                "inputs": {"unchanged": True, "private": self.secret}, "container_arch": "amd64",
                "host": {"os": "Linux" if native else "Darwin", "arch": "amd64" if native else "arm64"},
                "limits": {"cpus": str(job["settings"]["threads"]), "memory": "6g",
                           "timeout_seconds": 3600 if phase == "pilot" else 900}, "elapsed_seconds": 2,
                "user_seconds": 1, "system_seconds": .1, "peak_rss_kib": 1024, "command": [self.secret]})
            result["execution_records"].append(path)
        self.write(f"runs/{run_id}/pairs/canonical_tree.json", {"root": "0", "parents": {"1": "0", "2": "1"},
            "assignments": {self.secret: "1", "a": "1", "b": "2"}, "count": 1})
        raw = self.root / "runs" / (run_id + "-inference") / "out/result_tree.txt"
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_text("0 1\n1 2\n2\n")
        return result

    def test_regeneration_keeps_private_fields_local_and_amendments_separate(self):
        self.write("runs/fastbe_validation_results.json", [self.result(self.jobs[0]),
            self.result(self.jobs[1], failure="unsupported_input"), self.result(self.jobs[2])])
        amended = {tool: [self.result(self.amendment["outcomes"][tool][0], phase="amendment", tool=tool)]
                   for tool in reports.TOOLS}
        self.write("runs/qualification_amendments_results.json", {"manifest_sha256": self.amendment_hash, "outcomes": amended})
        paths = reports.generate(self.root)
        before = [path.read_bytes() for path in paths]
        reports.generate(self.root, check=True)
        reports.generate(self.root)
        self.assertEqual(before, [path.read_bytes() for path in paths])
        text = "\n".join(path.read_text() for path in paths)
        self.assertNotIn(self.secret, text)
        self.assertIn("D3 aggregate", text)
        self.assertIn("D3 aggregate | 12 | 7", text)
        self.assertIn("6 assay configurations within 3 patients", text)
        self.assertIn("3/3 planned outcomes retained", text)
        self.assertIn("2 have validated native artifacts", text)
        self.assertIn("1/1 planned outcomes retained", text)
        self.assertIn("unsupported_input=1", text)
        self.assertIn("model-violation / noise", text)
        self.assertIn("0.8000 | 1.0000 | 0.0000 | 0 | 17", text)
        for phrase in ("oracle_truth_noise", "native support is not applicable", "B = 100 and 20–30 tumours per cell",
                       "one mutant copy", "pooled VAF", "root at column 0 with value 1.0",
                       "awaiting written confirmation", "python3 -I scripts/fastbe_reports.py --check"):
            self.assertIn(phrase, text)
        self.assertNotIn("|\n\n|", text)
        for path in paths:
            original = path.read_bytes()
            path.write_text("edited")
            with self.subTest(report=path.name), self.assertRaisesRegex(ValueError, "differs from saved records"):
                reports.generate(self.root, check=True)
            path.write_bytes(original)

    def test_emulated_or_missing_pilot_never_closes_native_gate(self):
        self.write("runs/fastbe_pilot_results.json", [self.result(job, "pilot") for job in self.pilot])
        _, phases, _, _ = reports.collect(self.root)
        self.assertEqual(phases["pilot"]["native"], 0)
        text = reports.report_text(self.root)["fastbe_pilot.md"]
        self.assertIn("0/12 declared pilot jobs validated on native", text)
        self.assertIn("No native settings recommendation", text)
        self.assertNotIn("effectively deterministic on", text)
        self.assertNotIn("D3 aggregate", text)

    def test_nonzero_exit_or_incomplete_extraction_is_never_validated(self):
        results = [self.result(self.jobs[0]), self.result(self.jobs[1])]
        execution = results[0]["execution_records"][0]
        record = json.loads((self.root / execution).read_text())
        record["exit_status"] = 1
        self.write(execution, record)
        results[1]["extraction"]["elapsed_seconds"] = 301
        self.write("runs/fastbe_validation_results.json", results)
        _, phases, _, _ = reports.collect(self.root)
        self.assertEqual(phases["validation"]["counts"]["invalid_output"], 2)
        self.assertEqual(phases["validation"]["counts"]["not_run"], 1)
        self.assertIn("panel is incomplete", reports.report_text(self.root)["fastbe_adapter_validation.md"])

    def test_native_repeats_measure_thread_tree_and_relationship_effects(self):
        results = [self.result(job, "pilot", native=True) for job in self.pilot]
        self.write("runs/fastbe_pilot_results.json", results)
        text = reports.report_text(self.root)["fastbe_pilot.md"]
        self.assertIn("12/12 declared pilot jobs validated on native", text)
        self.assertIn("effectively deterministic on the declared native", text)
        self.assertIn("threads 1 vs 4 | 6/6 | yes | yes | yes | yes", text)
        for result in results:
            if result["job"]["settings"]["threads"] == 4:
                result["native_summary"]["representative_signature"] = [["1", "0"], ["2", "0"]]
                tree = {"root": "0", "parents": {"1": "0", "2": "0"},
                        "assignments": {self.secret: "1", "a": "1", "b": "2"}, "count": 1}
                self.write(f"runs/{result['run_id']}/pairs/canonical_tree.json", tree)
                (self.root / "runs" / (result["run_id"] + "-inference") / "out/result_tree.txt").write_text("0 1 2\n1\n2\n")
        self.write("runs/fastbe_pilot_results.json", results)
        text = reports.report_text(self.root)["fastbe_pilot.md"]
        self.assertIn("threads 1 vs 4 | 6/6 | yes | no | yes | no", text)
        self.assertIn("No native settings recommendation", text)
        self.assertNotIn("effectively deterministic on", text)

    def test_manifest_identity_mismatches_are_rejected(self):
        aggregate = "runs/qualification_amendments_results.json"
        self.write(aggregate, {"manifest_sha256": "wrong", "outcomes": {}})
        with self.assertRaisesRegex(ValueError, "aggregate refers to a different manifest"):
            reports.collect(self.root)
        (self.root / aggregate).unlink()
        receipt = "runs/qualification_amendments_fastbe_results.json"
        self.write(receipt, {"manifest_sha256": "wrong", "outcomes": {}})
        with self.assertRaisesRegex(ValueError, "tool receipt refers to a different manifest"):
            reports.collect(self.root)
        (self.root / receipt).unlink()
        self.write("runs/fastbe-crosscheck.json", {"panel_sha256": "wrong"})
        with self.assertRaisesRegex(ValueError, "cross-check refers to a different fastBE panel"):
            reports.report_text(self.root)

    def test_partial_receipts_union_with_aggregate_and_individual_results(self):
        job = self.amendment["outcomes"]["fastbe"][0]
        extra = dict(job, case_id="D1-clean", amendment_id="fastbe-clean")
        self.amendment["outcomes"]["fastbe"].append(extra)
        self.write("manifests/qualification_amendments.json", self.amendment)
        digest = reports.c.sha256(self.root / "manifests/qualification_amendments.json")
        original = self.result(job, "amendment")
        self.write("runs/qualification_amendments_results.json", {"manifest_sha256": digest,
            "outcomes": {"fastbe": [original]}})
        self.write("runs/qualification_amendments_fastbe_results.json", {"manifest_sha256": digest,
            "outcomes": {"fastbe": []}})
        latest = self.result(extra, "amendment")
        latest.pop("amendment_id")
        self.write(f"runs/{latest['run_id']}/result.json", latest)
        _, _, _, amended = reports.collect(self.root)
        self.assertEqual(amended["fastbe"]["counts"]["validated"], 2)
        self.assertEqual(amended["fastbe"]["accounted"], 2)

    def test_unclassified_failure_never_establishes_complete_accounting(self):
        results = [self.result(job, failure="unexpected_unknown_failure") for job in self.jobs]
        self.write("runs/fastbe_validation_results.json", results)
        text = reports.report_text(self.root)["fastbe_adapter_validation.md"]
        self.assertIn("3/3 planned outcomes retained", text)
        self.assertIn("panel is incomplete", text)
        self.assertIn("unclassified_failure=3", text)
        self.assertNotIn("Every planned outcome has a validated artifact or classified retained failure", text)

    def test_native_budget_allocation_memory_and_mapping_proof_are_required(self):
        results = [self.result(job, "pilot", native=True) for job in self.pilot]
        self.write("runs/fastbe_pilot_results.json", results)
        self.panel["budget"]["pilot_cpu_hours"] = .0001
        self.write("manifests/fastbe_panel.json", self.panel)
        self.assertIn("No native settings recommendation", reports.report_text(self.root)["fastbe_pilot.md"])
        self.panel["budget"]["pilot_cpu_hours"] = 30
        self.write("manifests/fastbe_panel.json", self.panel)
        record_path = results[0]["execution_records"][0]
        record = json.loads((self.root / record_path).read_text())
        record["peak_rss_kib"] = 7 * 1024 ** 2
        self.write(record_path, record)
        self.assertIn("No native settings recommendation", reports.report_text(self.root)["fastbe_pilot.md"])
        record["peak_rss_kib"] = 1024
        record["limits"]["memory"] = "8g"
        self.write(record_path, record)
        _, phases, _, _ = reports.collect(self.root)
        self.assertEqual(phases["pilot"]["counts"]["invalid_output"], 1)
        record["limits"]["memory"] = "6g"
        self.write(record_path, record)
        tree_path = self.root / "runs" / results[0]["run_id"] / "pairs/canonical_tree.json"
        tree = json.loads(tree_path.read_text())
        tree["assignments"][self.secret] = "2"
        tree_path.write_text(json.dumps(tree))
        text = reports.report_text(self.root)["fastbe_pilot.md"]
        self.assertIn("threads 1 | 3/3 | no | yes | no | yes", text)
        self.assertIn("No native settings recommendation", text)

    def test_provenance_correction_is_disclosed_without_record_identifiers(self):
        self.write("runs/qualification_amendments_provenance.json", {"manifest_sha256": self.amendment_hash,
            "cases": [{"private": self.secret}] * 4})
        text = reports.report_text(self.root)["qualification_amendments.md"]
        self.assertIn("correction receipt covers 4 positive-perturbation cases", text)
        self.assertIn("Observation-source provenance is unchanged", text)
        self.assertNotIn(self.secret, text)


if __name__ == "__main__":
    unittest.main()
