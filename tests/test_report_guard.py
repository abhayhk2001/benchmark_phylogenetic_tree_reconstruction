"""No-peeking guard (design D7 of freeze-shared-input-policy-and-build-evaluation-core).

Reports may carry metric-correctness evidence (fixture results, smoke completion counts)
but never a scorer metric value for a qualification case. A record leaks when it names a
qualification case and holds a number under a scorer-metric name.
"""

import csv
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"

# Every canonical case id (archived D1/D2/D3 and fresh D1-d1g-/D1-d1c-) is matched; reports carry no metric for any.
CASE = re.compile(r"\bD[123]-[A-Za-z0-9_.\-]+")
# Metric names emitted by scripts/evaluate.py.
METRIC = re.compile(r"(?<![A-Za-z])(accuracy|reference[ _]agreement|precision|recall|f1|brier|calibration"
                    r"|true[ _]positive[ _]mass)(?![A-Za-z])", re.IGNORECASE)
NUMBER = re.compile(r"(?<![\w.])-?(?:\d+\.\d+|\.\d+|\d+(?:\.\d+)?%|[01])(?!\w|\.\d)")


def _table_cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _markdown_leaks(text):
    leaks, header = [], None
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("|"):
            cells = _table_cells(line)
            if header is None:
                header = cells
                continue
            if all(set(cell) <= set(":- ") for cell in cells):
                continue
            if CASE.search(line):
                for name, cell in zip(header, cells):
                    if METRIC.search(name) and NUMBER.search(cell):
                        leaks.append((number, line))
                        break
            continue
        header = None
        if CASE.search(line):
            for match in METRIC.finditer(line):
                if NUMBER.search(line[match.end():]):
                    leaks.append((number, line))
                    break
    return leaks


def _tsv_leaks(text):
    rows = list(csv.reader(io.StringIO(text), delimiter="\t"))
    if not rows:
        return []
    header, leaks = rows[0], []
    for number, row in enumerate(rows[1:], 2):
        if any(CASE.search(cell) for cell in row):
            if any(METRIC.search(name) and NUMBER.fullmatch(cell.strip() or "x")
                   for name, cell in zip(header, row)):
                leaks.append((number, "\t".join(row)))
    return leaks


def _json_leaks(value, path="", named=False):
    """Yield metric-keyed numbers inside any object whose subtree names a qualification case."""
    if isinstance(value, dict):
        named = named or any(CASE.search(str(key)) or (isinstance(item, str) and CASE.search(item))
                             for key, item in value.items())
        for key, item in value.items():
            child = f"{path}.{key}"
            if (named and METRIC.search(str(key)) and isinstance(item, (int, float))
                    and not isinstance(item, bool)):
                yield child
            yield from _json_leaks(item, child, named or bool(CASE.search(str(key))))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _json_leaks(item, f"{path}[{index}]", named)


def leaks(path):
    text = Path(path).read_text(errors="replace")
    suffix = Path(path).suffix
    if suffix == ".json":
        return list(_json_leaks(json.loads(text)))
    if suffix == ".tsv":
        return _tsv_leaks(text)
    return _markdown_leaks(text)


def report_leaks(directory=REPORTS):
    found = {}
    for path in sorted(Path(directory).rglob("*")):
        if path.is_file() and (hits := leaks(path)):
            found[str(path.relative_to(directory))] = hits
    return found


class ReportGuardTests(unittest.TestCase):
    def test_reports_hold_no_qualification_metric_values(self):
        self.assertTrue(REPORTS.is_dir())
        self.assertEqual(report_leaks(), {})

    def _scan(self, name, text):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / name).write_text(text)
            return report_leaks(directory)

    def test_flags_metric_column_in_markdown_table(self):
        text = ("| Tool | Case | Mode | F1 |\n|---|---|---|---|\n"
                "| PhyClone | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 0.9132 |\n")
        self.assertIn("r.md", self._scan("r.md", text))

    def test_flags_metric_in_prose(self):
        self.assertTrue(self._scan("r.md", "Pairtree on D2-p9_wgs-p9 reached reference agreement 87%.\n"))
        self.assertTrue(self._scan("r.md", "D1-FS-CRP_Loss-loss_prop_0.1_run0: Brier = .12\n"))

    def test_flags_metric_column_in_tsv(self):
        text = "run_id\tcase_id\tbrier\nx\tD1-CONIPHER_Noise-LTXSIM001\t0.21\n"
        self.assertTrue(self._scan("r.tsv", text))

    def test_flags_nested_json_metric(self):
        record = {"outcomes": [{"case_id": "D1-CONIPHER_Noise-LTXSIM001",
                                "tables": {"map": {"all": {"ancestral": {"precision": 0.7}}}}}]}
        self.assertTrue(self._scan("r.json", json.dumps(record)))
        keyed = {"D2-p9_wgs-p9": {"accuracy_vs_coverage": [{"accuracy": 1}]}}
        self.assertTrue(self._scan("r.json", json.dumps(keyed)))

    def test_allows_coverage_counts_and_metric_free_prose(self):
        text = ("| Tool | Case | Mode | Status | Representative coverage |\n|---|---|---|---|---|\n"
                "| PhyClone | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8892 |\n\n"
                "Archived pass/fail status and accuracy do not select cases.\n"
                "Smoke run: 145 of 145 validated outcomes scored; D1-CONIPHER_Noise-LTXSIM001 included.\n"
                "Precision fixture `test_fractional_support` passes.\n")
        self.assertEqual(self._scan("r.md", text), {})
        record = {"case_id": "D1-CONIPHER_Noise-LTXSIM001", "completed_outcomes": 29,
                  "metrics_checked": ["precision", "f1"]}
        self.assertEqual(self._scan("r.json", json.dumps(record)), {})

    def test_allows_fixture_metrics_without_a_case(self):
        self.assertEqual(self._scan("r.md", "| Fixture | F1 |\n|---|---|\n| fractional | 0.6667 |\n"), {})


if __name__ == "__main__":
    unittest.main()
