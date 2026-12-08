"""Fresh D1-grid sources in load_cases.py (task 4.2): schema parity, truth isolation, loader summary."""

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import d1_grid as g
import grid_smoke
import load_cases as lc

IMAGES = {family: {"tag": f"bench/{g.IMAGES[family]}:test", "image_id": f"sha256:{family}", "redistributable": False}
          for family in g.FAMILIES}
GENERATED = {"conipher": ("runs/tracerx-grid-check-a/out", "d1g-check"), "pearsim": ("runs/pearsim-g0-k3-check/out", "x")}
ARCHIVED = {"conipher": "D1-CONIPHER_No-Noise-LTXSIM001", "pearsim": "D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8"}


def place_slot(root, manifest, family, cell="anchor", slot=0, status="validated"):
    """Split a real generator output (from the pinned image) into a grid slot with its record."""
    source, name = GENERATED[family]
    out = Path(root) / "scratch" / f"{family}-{cell}-{slot}"
    shutil.copytree(g.ROOT / source, out)
    inputs, truth = g.slot_dirs(root, family, cell, slot)
    if status == "validated":
        g.split_outputs(family, out, name, inputs, truth)
    else:
        truth.mkdir(parents=True)
    record = {"tumour_id": g.tumour_id(family, cell, slot), "family": family, "cell": cell, "slot": slot,
              "namespace": "d1-grid", "status": status, "seed": 123, "attempts_used": 1,
              "manifest_sha256": manifest["declaration_sha256"]}
    (truth / "generation.json").write_text(json.dumps(record))
    return record


@unittest.skipUnless(all((g.ROOT / s).is_dir() for s, _ in GENERATED.values()), "generator check outputs absent")
class FreshLoaderTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        for source in g.SEED_SOURCES:
            (self.root / source).parent.mkdir(parents=True, exist_ok=True)
            (self.root / source).write_bytes((g.ROOT / source).read_bytes())
        self.manifest = g.build(self.root, images=IMAGES)
        g.write(self.manifest, self.root / g.MANIFEST)
        self.records = {family: place_slot(self.root, self.manifest, family) for family in g.FAMILIES}

    def tearDown(self):
        self.directory.cleanup()

    def load(self, family):
        entry = lc.fresh_entry(self.records[family], self.root, self.manifest)
        return entry, lc.load_entry(entry, self.root, cn_policy="nearest_integer")

    def archived(self, family):
        if not (g.ROOT / "data/extracted/D1").is_dir():
            self.skipTest("archived D1 data not extracted")
        entries = json.loads((g.ROOT / "manifests/phyclone_panel.json").read_text())["cases"]
        entry = next(e for e in entries if e["panel_id"] == ARCHIVED[family])
        return lc.load_entry(entry, g.ROOT, cn_policy="nearest_integer")

    def test_schema_parity_with_one_archived_tumour_per_family(self):
        for family in g.FAMILIES:
            with self.subTest(family=family):
                entry, (meta, obs, evaluation) = self.load(family)
                old_meta, old_obs, old_evaluation = self.archived(family)
                self.assertEqual(entry["panel_id"], g.case_id(self.records[family]["tumour_id"]))
                self.assertEqual({tuple(sorted(row)) for row in obs}, {tuple(sorted(row)) for row in old_obs})
                measured = next(row for row in obs if row["status"] == "measured")
                old_measured = next(row for row in old_obs if row["status"] == "measured")
                self.assertEqual({k: type(v) for k, v in measured.items() if k not in ("ref_allele", "alt_allele")},
                                 {k: type(v) for k, v in old_measured.items() if k not in ("ref_allele", "alt_allele")})
                self.assertEqual(set(meta["field_provenance"]), set(old_meta["field_provenance"]))
                self.assertEqual(set(meta["loading_summary"]), set(old_meta["loading_summary"]))
                self.assertEqual(c.input_policy(meta), c.input_policy(old_meta))
                for key in ("case_id", "dataset", "universe", "source_hashes", "unit", "case", "selected_samples"):
                    self.assertIn(key, meta)
                self.assertEqual(meta["grid_manifest_sha256"], self.manifest["declaration_sha256"])
                self.assertEqual(set(evaluation) | {"hard_case_validation"},
                                 set(old_evaluation) | {"hard_case_validation"})
                self.assertEqual(set(evaluation["reference_context"]), set(old_evaluation["reference_context"]))
                c.validate_case(meta, obs)
                self.assertTrue(c.input_bytes(meta, obs))

    def test_evaluation_comes_from_the_truth_root_only(self):
        for family in g.FAMILIES:
            _, (meta, _, evaluation) = self.load(family)
            self.assertTrue(evaluation["source_files"])
            for record in evaluation["source_files"]:
                self.assertTrue(record["relative_path"].startswith(str(g.TRUTH_ROOT) + "/"), record)
                self.assertEqual(record["role"], "simulated_truth")
            for path in meta["source_hashes"]:
                self.assertTrue(path.startswith(str(g.INPUT_ROOT) + "/"), path)

    def test_input_bytes_ignore_truth_changes(self):
        for family in g.FAMILIES:
            _, (meta, obs, _) = self.load(family)
            before = c.input_bytes(meta, obs)
            _, truth = g.slot_dirs(self.root, family, "anchor", 0)
            tree = json.loads((truth / "tree.json").read_text())
            tree["edges"] = tree["edges"][:1]
            (truth / "tree.json").write_text(json.dumps(tree))
            for path in truth.glob("*.tsv"):
                path.write_text(path.read_text().replace("False", "True"))
            _, (meta2, obs2, evaluation) = self.load(family)
            self.assertEqual(before, c.input_bytes(meta2, obs2))
            self.assertEqual(evaluation["truth_tree"]["edges"], tree["edges"])
            self.assertNotIn(b"TRUE_CCF", before)
            self.assertNotIn(b"CLUSTER", before)

    def test_observation_loading_opens_nothing_under_the_truth_root(self):
        harness = textwrap.dedent("""
            import json, os, sys
            root, scripts = sys.argv[1], sys.argv[2]
            sys.path.insert(0, scripts)
            import load_cases as lc, d1_grid as g
            truth_root = os.path.realpath(os.path.join(root, str(g.TRUTH_ROOT)))
            manifest = g.read(os.path.join(root, str(g.MANIFEST)))
            records = [g.slot_record(root, f, "anchor", 0) for f in g.FAMILIES]
            lc.fresh_evaluation = lambda entry, root: {"source_files": [], "truth_tree": {}}
            hits = []
            def hook(event, args):
                if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
                    path = os.path.realpath(os.fsdecode(args[0]))
                    if path.startswith(truth_root + os.sep):
                        hits.append(path)
            sys.addaudithook(hook)
            for record in records:
                lc.load_entry(lc.fresh_entry(record, root, manifest), root, cn_policy="nearest_integer")
            if len(sys.argv) > 3:
                open(os.path.join(truth_root, sys.argv[3])).close()
            print(json.dumps(hits))
        """)
        def run(*extra):
            result = subprocess.run([sys.executable, "-I", "-c", harness, str(self.root), str(g.ROOT / "scripts"), *extra],
                                    capture_output=True, text=True, check=True)
            return json.loads(result.stdout)
        self.assertEqual(run(), [])
        self.assertEqual(len(run("conipher/anchor/00/tree.json")), 1)  # the harness sees an injected read

    def test_loader_summary_counts_validated_slots_only(self):
        place_slot(self.root, self.manifest, "conipher", slot=1, status="attempts_exhausted")
        output = self.root / "data/canonical-v2"
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(lc.load_fresh(self.root, output), 0)
        summary = json.loads(stdout.getvalue())
        self.assertEqual((summary["validated_slots"], summary["loaded_cases"]), (2, 2))
        self.assertEqual(sorted(p.name for p in output.iterdir()),
                         sorted(g.case_id(r["tumour_id"]) for r in self.records.values()))
        meta, _ = c.read_case(output / g.case_id(self.records["pearsim"]["tumour_id"]))
        self.assertEqual(meta["grid_manifest_sha256"], self.manifest["declaration_sha256"])

    def test_refuses_other_manifest_and_unvalidated_slot(self):
        with self.assertRaisesRegex(ValueError, "different grid manifest"):
            lc.fresh_entry({**self.records["conipher"], "manifest_sha256": "0" * 64}, self.root, self.manifest)
        with self.assertRaisesRegex(ValueError, "only validated"):
            lc.fresh_entry({**self.records["conipher"], "status": "attempts_exhausted"}, self.root, self.manifest)

    def test_grid_smoke_accounts_for_every_job_and_isolates_oracle_inputs(self):
        with contextlib.redirect_stdout(io.StringIO()):
            lc.load_fresh(self.root, self.root / grid_smoke.CANONICAL)
        cases = {family: g.case_id(record["tumour_id"]) for family, record in self.records.items()}
        lock = {"panel_sha256": "fixture", "panels": {"primary_grid": {"families": {
            family: {"anchor": [case]} for family, case in cases.items()}}}}

        def prepare(target, case, mode, **_):
            evaluation = target / grid_smoke.CANONICAL / case / "evaluation/evaluation.json"
            self.assertEqual(evaluation.is_file(), mode == "synthetic-oracle")
            if case == cases["conipher"] and mode == "estimated-pyclone-vi":
                raise ValueError("injected preprocessing failure")

        def run(tool, case, mode, phase, root, target):
            self.assertEqual(phase, grid_smoke.ipp.PHASE)
            return {"run_dir": str(target.relative_to(root) / tool), "failure_class": "timeout" if tool == "fastbe" else None}

        with patch.object(grid_smoke.panels, "load_lock", return_value=lock), \
                patch.object(grid_smoke.cb, "export_replicate", side_effect=prepare), \
                patch.object(grid_smoke.runners, "run_prepared", side_effect=run):
            ledger, counts = grid_smoke.smoke(self.root)
        outcomes = [json.loads(line) for line in ledger.read_text().splitlines()]
        self.assertEqual(counts, {"preprocessing_failure": 5, "timeout": 3, "validated": 12})
        self.assertEqual(len({(r["case_id"], r["mode"], r["method"]) for r in outcomes}), 20)
        self.assertNotIn("accuracy", ledger.read_text())


if __name__ == "__main__":
    unittest.main()
