import csv
from pathlib import Path
import re
import unittest


REPORTS = Path(__file__).resolve().parents[1] / "reports"
METRIC = r"\b(?:accuracy|ancestral[ _-](?:precision|recall)|precision|recall|f1|brier|reference[ _-]agreement)\b"
NUMBER = r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[-+]?\d+)?%?"
NUMERIC_CELL = re.compile(rf"{NUMBER}", re.IGNORECASE)
LABELED_VALUE = re.compile(
    rf"(?:{METRIC})(?:[ `_*\"']|[ _-](?:score|value|rate))*\s*"
    rf"(?:(?:of|was|is|at)\s+|[:=]\s*|\(\s*){NUMBER}"
    rf"|{NUMBER}\s+(?:{METRIC})", re.IGNORECASE)
METRIC_HEADER = re.compile(METRIC, re.IGNORECASE)
CASE_OR_METHOD = re.compile(
    r"\b(?:D[12]-|phyclone|conipher|pairtree|orchard|fastbe|qualification)\b", re.IGNORECASE)


def metric_lines(report):
    """Allow explicitly labelled fixtures. Detect numeric columns and inline metric values."""
    violation_lines = []
    metric_columns = set()
    sections = {}
    for i, line in enumerate(report.splitlines(), 1):
        stripped = line.strip()
        if heading := re.match(r"^(#+)\s+(.*)$", stripped):
            depth = len(heading[1])
            sections = {level: label for level, label in sections.items() if level < depth}
            sections[depth] = heading[2]
        if not stripped.startswith("|"):
            metric_columns = set()
        fixture = (any("fixture" in label.lower() for label in sections.values())
                   and not CASE_OR_METHOD.search(line))
        if stripped.startswith("|"):
            columns = [value.strip(" *_`") for value in stripped.strip("|").split("|")]
            if not fixture and any(j < len(columns) and NUMERIC_CELL.fullmatch(columns[j]) for j in metric_columns):
                violation_lines.append(i)
                continue
            if headers := {j for j, value in enumerate(columns) if METRIC_HEADER.search(value)}:
                metric_columns = headers
        if not fixture and LABELED_VALUE.search(stripped):
            violation_lines.append(i)
    return violation_lines


def delimited_metric_lines(path):
    with path.open(newline="") as stream:
        reader = csv.reader(stream, delimiter="\t" if path.suffix == ".tsv" else ",")
        columns = [j for j, field in enumerate(next(reader, [])) if METRIC_HEADER.search(field.replace("_", " "))]
        return [reader.line_num for row in reader if any(
            j < len(row) and NUMERIC_CELL.fullmatch(row[j].strip()) for j in columns)]


class QualificationMetricGuardTests(unittest.TestCase):
    def test_injected_prose_and_table_fail_while_fixture_passes(self):
        report = """# Input policy amendment

Pairtree accuracy = 0.92 on D1-CONIPHER_Noise-LTXSIM001.

| Method | Case | Coverage | Brier score |
|---|---|---|---|
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | 0.92 | 0.81 |

## Hand-computed fixtures

Expected accuracy = 0.5.

## Qualification smoke

Completed 25 smoke runs.
"""
        self.assertEqual(metric_lines(report), [3, 7])

    def test_reports_contain_no_qualification_metrics(self):
        violations = []
        for path in sorted(REPORTS.rglob("*")):
            if path.suffix in (".md", ".json", ".txt"):
                lines = metric_lines(path.read_text())
            elif path.suffix in (".tsv", ".csv"):
                lines = delimited_metric_lines(path)
            else:
                continue
            violations.extend(f"{path.relative_to(REPORTS)}:{line}" for line in lines)
        self.assertEqual(violations, [])


if __name__ == "__main__":
    unittest.main()
