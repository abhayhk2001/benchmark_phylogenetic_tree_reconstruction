import copy
from datetime import date
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import main_settings as settings


def pending_fixture(root):
    manifest = settings.template()
    (root / "reports").mkdir(parents=True)
    for tool, row in manifest["tools"].items():
        relative = f"reports/{tool}_pilot.md"
        (root / relative).write_text("## Native pilot evidence\n")
        source = f"{relative}#native-pilot-evidence"
        values = {"deterministic": tool == "fastbe", "inference_seconds": 900, "extraction_seconds": 300, "memory": "6g"}
        for key, value in values.items():
            row[key] = {"value": value, "source": source}
        row["settings"] = {key: {"value": value, "source": source}
                           for key, value in settings.tool_defaults(tool).items()}
    for key, value in {"B": 2, "seed_bundles": [1, 2, 3, 4, 5],
                       "beta_binomial_cases": ["D1-d1g-pearsim-anchor-00"]}.items():
        manifest["resampling"][key] = {"value": value, "source": "reports/fastbe_pilot.md#native-pilot-evidence"}
    path = root / settings.MANIFEST
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest))
    return manifest, path


class MainSettingsTests(unittest.TestCase):
    def test_template_and_inputs(self):
        self.assertEqual(settings.ipp.read_json(settings.ROOT / settings.MANIFEST), settings.template())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest, _ = pending_fixture(root)
            self.assertFalse(settings.check(manifest, root)["frozen"])
            for key in ("source", "unknown-tool", "unknown-setting"):
                with self.subTest(key=key):
                    changed = copy.deepcopy(manifest)
                    if key == "source":
                        changed["tools"]["conipher"]["settings"]["ccf_buffer"]["source"] = None
                    elif key == "unknown-tool":
                        changed["tools"]["other"] = {}
                    else:
                        changed["tools"]["fastbe"]["settings"]["other"] = {"value": 1, "source": None}
                    with self.assertRaisesRegex(ValueError, "pilot citation|settings .*key"):
                        settings.check(changed, root)

    def test_freeze_records_date_and_refuses_later_edits(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            _, path = pending_fixture(root)
            manifest = settings.freeze(root, today=date(2026, 12, 3))
            self.assertEqual(manifest, settings.require(root))
            self.assertEqual(manifest["frozen_date"], "2026-12-03")
            with self.assertRaisesRegex(ValueError, "already frozen"):
                settings.freeze(root)
            manifest["resampling"]["B"]["value"] = 3
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                settings.require(root)
