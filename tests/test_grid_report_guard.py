"""Report guard for reports/d1_grid_generation.md (grid change task 4.8).

The generation report describes inputs only. It fails if it names a method next to an
output, names a tool-accuracy metric, or points at a path under runs/. Generator-family
labels (CONIPHER family, CONIPHER_No-Noise, Pearsim/Pairtree) are not method outputs.
"""

import re
import unittest
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "reports" / "d1_grid_generation.md"

FAMILY_LABEL = re.compile(
    r"\bCONIPHER(?:[-_ ](?:family|families|No-Noise|Noise|clean))\b|\bPearsim/Pairtree\b"
    r"|\bPairtree[- ](?:family|families|experiments)\b",
    re.IGNORECASE)
METHOD = re.compile(r"\b(?:phyclone|conipher|pairtree|orchard|fastbe)\b", re.IGNORECASE)
OUTPUT = re.compile(
    r"\b(?:outputs?|results?|runs?|outcomes?|MAP|representative|consensus|support|scores?|scored"
    r"|inferred|reconstruct\w*|predict\w*|trees? (?:from|by|of)|returned|npz|RDS)\b",
    re.IGNORECASE)
ACCURACY = re.compile(
    r"(?<![A-Za-z])(?:accuracy|precision|recall|f1|brier|reference[ _-]agreement"
    r"|true[ _-]positive)(?![A-Za-z])",
    re.IGNORECASE)
RUNS_PATH = re.compile(r"(?<![\w.-])runs/")


def violations(text):
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        if RUNS_PATH.search(line):
            found.append((number, "runs/ path"))
        if ACCURACY.search(line):
            found.append((number, "accuracy metric"))
        if METHOD.search(FAMILY_LABEL.sub(" ", line)) and OUTPUT.search(line):
            found.append((number, "method output"))
    return found


class GridReportGuardTests(unittest.TestCase):
    CLEAN = """# D1 grid generation

| Family | Cell | Slots validated | Acceptance rate |
|---|---|---|---|
| pearsim | anchor | 30 | 0.41 |
| CONIPHER family | linear | 30 | 0.12 |

CONIPHER_No-Noise lineage stems are excluded. The Pearsim/Pairtree family uses M = 50·K.
The d1-calibration block holds 10 tumours. Estimator diagnostic: v2 CCF MAE 0.031, `m` agreement 0.93.
Inputs live under data/derived-grid/ and truth under data/truth-grid/.
"""

    def test_clean_report_passes(self):
        self.assertEqual(violations(self.CLEAN), [])

    def test_flags_method_tied_to_output(self):
        self.assertEqual(violations("PhyClone MAP trees were checked on slot 0.\n"), [(1, "method output")])
        self.assertEqual(violations("Orchard returned 12 candidates.\n"), [(1, "method output")])
        self.assertEqual(violations("CONIPHER default tree outputs agree.\n"), [(1, "method output")])

    def test_flags_accuracy_metric_names(self):
        for line in ("Anchor F1 is high.", "Brier = 0.2", "precision and recall", "reference agreement"):
            with self.subTest(line=line):
                self.assertIn((1, "accuracy metric"), violations(line + "\n"))

    def test_flags_runs_paths(self):
        for path in ("runs/grid-smoke/execution.json", "./runs/x", "../benchmarking/runs/x", "/workspace/runs/x"):
            with self.subTest(path=path):
                self.assertIn((1, "runs/ path"), violations(f"See {path}.\n"))
        self.assertEqual(violations("See benchmarking-reruns/x and data/runs_index.\n"), [])

    def test_family_labels_alone_are_not_method_outputs(self):
        self.assertEqual(violations("CONIPHER-family cells and Pairtree-family cells were generated.\n"), [])

    def test_real_report_passes(self):
        if not REPORT.exists():
            self.skipTest("reports/d1_grid_generation.md not written yet (grid task 4.7)")
        self.assertEqual(violations(REPORT.read_text()), [])


if __name__ == "__main__":
    unittest.main()
