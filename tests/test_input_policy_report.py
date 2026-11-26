"""Public input-policy reports stay reproducible and use aggregate fields only."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import input_policy_report as report


class InputPolicyReportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.case = "D1-fixture"
        self.mode = "synthetic-oracle"
        self.job = {"case_id": self.case, "mode": self.mode}
        self.manifest = {"cases": [self.job], "outcomes": {tool: [self.job] for tool in report.TOOLS}}
        self.coverage = dict(resolved_coverage=0.25, cluster_forced_coverage=1.0, inferred_coverage=None,
                             accuracy=0.1234567)

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content))
        return relative

    def result(self, **fields):
        return {"case_id": self.case, "preprocessing_mode": self.mode, **fields}

    def test_render_reproduces_saved_diagnostics_and_only_wraps_public_values(self):
        for root, omitted, retained in (("", ["subclone", "noise"], 1), ("-v2", ["noise"], 2)):
            canonical = f"data/canonical{root}/{self.case}"
            partition = f"data/derived{root}/{self.case}/{self.mode}/bundle-1"
            self.write(f"{canonical}/metadata.json", {"universe": {"mutations": ["trunk", "subclone", "noise"]},
                "loading_summary": {"projected_cn_observations": 4, "projected_cn_mutations": 2,
                                    "unsupported_cn_mutations": 0 if root else 2}})
            self.write(f"{canonical}/evaluation/evaluation.json", {"truth_tree": {"nodes": [
                {"id": 1, "snvs": ["trunk"]}, {"id": 2, "snvs": ["subclone"]}, {"id": -1, "snvs": ["noise"]}]}})
            self.write(f"{partition}/exclusions.json", dict.fromkeys(omitted, {}))
            self.write(f"{partition}/artifact.json", {"exported_mutations": retained})
        self.write(f"data/derived/{self.case}/frequency-inputs/artifact.json", {"clipped_observations": 5})
        self.write(f"data/derived-v2/{self.case}/frequency-inputs/artifact.json", {
            "clipped_ccf_observations": 2, "clipped_omega_observations": 0, "amplified_observations": 4,
            "amplified_mutations": 2, "sample_inconsistent_multiplicity_mutations": 1})
        execution = self.write("runs/example/execution.json", {"exit_status": 0, "inputs": {"unchanged": True},
            "elapsed_seconds": 3.6, "limits": {"cpus": "1"}, "user_seconds": 1.0, "system_seconds": 0.8,
            "peak_rss_kib": 10240, "emulated": True, "command": ["D3-restricted-identifier"]})
        results = {
            "phyclone": [self.result(native_summary={"pairs": {"map": self.coverage, "native_support": self.coverage}},
                                      execution_records=[execution, execution])],
            "conipher": [self.result(failure_class="timeout", failure_detail="D3-restricted-identifier")],
            "pairtree": [self.result(native_summary={"representative_coverage": self.coverage})],
            "fastbe": [self.result(native_summary={"representative_coverage": self.coverage}, execution_records=[execution]),
                       {"case_id": "D3-restricted-identifier", "preprocessing_mode": self.mode}],
        }
        first = report.render(self.manifest, results, self.root)
        self.assertEqual(first, report.render(self.manifest, results, self.root))
        self.assertIn(f"| {self.case} | 4 | 2 | 2 / 0 | 5 / 2 | 0 / 0 | 4 | 2 | 1 |", first)
        self.assertIn(f"| {self.case} | {self.mode} | 1 / 2 | 1 / 2 |", first)
        self.assertIn(f"| PhyClone | {self.case} | {self.mode} | validated | 0.2500 / 1.0000 / — | 0.2500 / 1.0000 / — |", first)
        self.assertIn(f"| fastBE | {self.case} | {self.mode} | validated | 0.2500 / 1.0000 / — | — / — / — |", first)
        self.assertIn(f"| fastBE | {self.case} | {self.mode} | 1 / 1 | 3.60 | 0.0010 | 0.0005 | 10.0 |", first)
        self.assertIn(f"| CONIPHER | {self.case} | {self.mode} | timeout |", first)
        self.assertIn(f"| Pairtree | {self.case} | {self.mode} | invalid_output |", first)
        self.assertIn(f"| Orchard | {self.case} | {self.mode} | not_run |", first)
        self.assertNotIn("D3", first)
        self.assertNotIn("accuracy", first)
        self.assertNotIn("0.1234567", first)

    def test_rejects_restricted_manifest_entries(self):
        restricted = {"case_id": "D3-restricted-identifier", "mode": self.mode}
        for manifest in ({**self.manifest, "cases": [restricted]},
                         {**self.manifest, "outcomes": {"fastbe": [restricted]}}):
            with self.subTest(manifest=manifest), self.assertRaisesRegex(ValueError, "declared D1/D2"):
                report.render(manifest, {}, self.root)


if __name__ == "__main__":
    unittest.main()
