"""Each runner refuses an unlocked main-benchmark case before creating any execution record."""

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluation_panels as e
import main_settings
import run_conipher
import run_fastbe
import run_orchard
import run_pairtree
import run_phyclone
from test_evaluation_panels import make_root

RUNNERS = {"phyclone": run_phyclone, "conipher": run_conipher, "pairtree": run_pairtree,
           "orchard": run_orchard, "fastbe": run_fastbe}
UNLISTED = "D1-Copy_Number_Error-LTXSIM001_error_0.1"
LISTED = "D1-d1g-pearsim-anchor-00"
UNLISTED_SUBSET = "D2-p2_wgs-p2-biopsy-k2-99"


class RunnerPanelLockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.root = make_root(cls.directory.name)
        (cls.root / e.MANIFEST).write_text(json.dumps(e.build(cls.root), sort_keys=True))
        (cls.root / main_settings.MANIFEST).write_text(json.dumps(main_settings.template()))

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def call(self, tool, case):
        runner = RUNNERS[tool]
        if tool == "phyclone":
            return runner.run_case({}, {"panel_id": case}, "synthetic-oracle", {"seed_bundle": 1}, phase="main",
                                   lock_panel="primary_grid")
        return runner.run_case({}, {"case_id": case, "mode": "synthetic-oracle", "bundle": 1}, phase="main",
                               lock_panel="primary_grid")

    def check_refusal(self, tool):
        runner = RUNNERS[tool]
        before = sorted(p.relative_to(self.root) for p in self.root.rglob("*"))
        with (patch.object(e, "ROOT", self.root), patch.object(runner, "ROOT", self.root),
              patch.object(runner, "execute", side_effect=AssertionError("execution started")) as execute,
              patch("subprocess.run", side_effect=AssertionError("subprocess started"))):
            with self.assertRaisesRegex(ValueError, "not in the locked primary_grid panel"):
                self.call(tool, UNLISTED)
            with self.assertRaisesRegex(ValueError, "not in a locked biopsy subset manifest"):
                self.call(tool, UNLISTED_SUBSET)
            with self.assertRaisesRegex(ValueError, "settings are not frozen"):
                self.call(tool, LISTED)
            with self.assertRaisesRegex(ValueError, "need --panel"):
                runner.run_case({}, {"case_id": LISTED, "panel_id": LISTED}, *(
                    ("synthetic-oracle", {"seed_bundle": 1}) if tool == "phyclone" else ()), phase="main")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as exit_:
                runner.main(["main", "--panel", "primary_grid", "--case", UNLISTED])
            self.assertEqual(exit_.exception.code, 2)
            self.assertIn("panel lock refused", stderr.getvalue())
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(runner.main(["main", "--panel", "primary_grid", "--case", LISTED]), 2)
            self.assertIn("settings are not frozen", stderr.getvalue())
            execute.assert_not_called()
        self.assertEqual(sorted(p.relative_to(self.root) for p in self.root.rglob("*")), before)
        self.assertFalse((self.root / "runs" / "execution.json").exists())

    def test_phyclone_refuses_unlisted_case(self):
        self.check_refusal("phyclone")

    def test_conipher_refuses_unlisted_case(self):
        self.check_refusal("conipher")

    def test_pairtree_refuses_unlisted_case(self):
        self.check_refusal("pairtree")

    def test_orchard_refuses_unlisted_case(self):
        self.check_refusal("orchard")

    def test_fastbe_refuses_unlisted_case(self):
        self.check_refusal("fastbe")

    def test_qualification_phases_reject_panel_flag(self):
        with self.assertRaisesRegex(ValueError, "only to the main-benchmark phase"):
            e.runner_guard("validation", LISTED, "primary_grid")
        self.assertIsNone(e.runner_guard("validation", LISTED))


if __name__ == "__main__":
    unittest.main()
