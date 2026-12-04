import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from figure_summaries import validate
import figures
import release_index
import tables
from release_guard import verify

FIXTURES = Path(__file__).parent / "fixtures/figures"


class FiguresAndTablesTests(unittest.TestCase):
    def test_each_schema_and_svg_rerun(self):
        source = FIXTURES / "summaries.json"
        summaries = json.loads(source.read_text())
        with tempfile.TemporaryDirectory() as temp:
            for index in range(1, 9):
                with self.subTest(figure=index):
                    validate(index, summaries[str(index)])
                    first, second = (Path(temp) / name for name in ("first.svg", "second.svg"))
                    figures.render(index, source, first)
                    figures.render(index, source, second)
                    self.assertEqual(first.read_bytes(), second.read_bytes())
                    self.assertIn(b"<svg", first.read_bytes())
            with self.assertRaisesRegex(ValueError, "Figure 3 missing scored summary"):
                figures.render(3, Path(temp) / "missing.json", first)

    def test_real_support_label_and_restricted_rows(self):
        source = FIXTURES / "summaries.json"
        summaries = json.loads(source.read_text())
        validate(3, {"series": [summaries["3"]["series"][-1]]})
        with self.assertRaisesRegex(ValueError, "reference agreement"):
            validate(3, {"series": [{**summaries["3"]["series"][0], "dataset": "D2"}]})
        verify({"dataset": "D3", "scope": "aggregate", "included_cases": 169})
        with self.assertRaisesRegex(ValueError, "non-aggregate D3"):
            verify({"dataset": "D3", "rows": [{"tumour_id": "fixture", "value": 0.7}]})
        with self.assertRaisesRegex(ValueError, "restricted D3 identifier"):
            verify({"details": "CRUK1234_R1"})

    def test_software_pins_and_execution_summary_totals(self):
        pins = json.loads((ROOT / "envs/pins.json").read_text())
        self.assertEqual({row["method"]: row["commit"] for row in tables.algorithm_table(pins)},
                         {tool: pins["sources"][tool]["commit"] for tool in tables.METHODS})
        source = FIXTURES / "execution.json"
        with tempfile.TemporaryDirectory() as temp:
            output = tables.render(4, Path(temp) / "table.tsv", summary=source)
            with output.open(newline="") as stream:
                rows = list(csv.DictReader(stream, delimiter="\t"))
            self.assertEqual(sum(int(row["records"]) for row in rows), json.loads(source.read_text())["execution_records"])

    def test_release_index_changes_with_software_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "envs").mkdir()
            pin = root / "envs/pins.json"
            pin.write_text("{}")
            (root / "requirements-host.txt").write_text("matplotlib==3.11.2\n")
            first = release_index.build(root)
            pin.write_text('{"edited": true}')
            second = release_index.build(root)
            self.assertNotEqual(first["files"]["envs/pins.json"], second["files"]["envs/pins.json"])
            self.assertEqual(first["pending_locks"], second["pending_locks"])
