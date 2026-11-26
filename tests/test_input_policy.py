"""Cross-policy fixture and replay tests for the shared inputs."""
import contextlib
import importlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import conipher_adapter
import derived_inputs as d
import fastbe_adapter
import input_policy_panel as panel
import morris_adapter
import phyclone_preprocess
from test_canonical import fixture

ROOT = panel.ROOT
AMPLIFIED = {"alt_counts": 236, "ref_counts": 461, "depth": 697, "purity": 0.28,
             "major_cn": 3, "minor_cn": 1, "normal_cn": 2}


def tiny_v2():
    meta, rows = fixture()
    meta["field_provenance"]["cn_policy"] = {"rule": "nearest_integer"}
    meta["preprocessing_modes"] = ["synthetic-oracle"]
    rows[0].update(AMPLIFIED)
    return meta, rows


class EstimatorTests(unittest.TestCase):
    def test_estimator_matches_amplified_observation_fixture(self):
        _, obs = tiny_v2()
        result = d.estimate_multiplicity(obs[0])
        self.assertAlmostEqual(result["mut_copy"], 15104 / 4879)
        self.assertEqual(result["m"], 3)
        self.assertEqual(result["ccf_obs"], 1)
        self.assertEqual(result["ccf_phylo"], 1)
        self.assertTrue(result["clipped"])
        self.assertAlmostEqual(result["omega"], 21 / 64)
        self.assertEqual(d.omega_multiplicity(obs[0])["omega"], result["omega"])
        self.assertEqual(d.estimate_multiplicity(dict(obs[0], MUT_CN=17)), result)
        r = d.estimate_multiplicity(dict(obs[0], alt_counts=0, ref_counts=697))
        self.assertEqual((r["m"], r["ccf_obs"]), (1, 0))
        self.assertAlmostEqual(r["omega"], 7 / 64)
        # With valid nonnegative CN and m <= major CN, omega cannot exceed one.
        r = d.omega_multiplicity(dict(obs[0], purity=1, major_cn=3, minor_cn=0,
                                     alt_counts=697, ref_counts=0))
        self.assertEqual((r["omega"], r["clipped_omega"]), (1, False))

    def test_same_unsupported_reasons(self):
        _, obs = tiny_v2()
        for update in ({"status": "missing"}, {"depth": 0, "alt_counts": 0, "ref_counts": 0},
                       {"purity": None}, {"major_cn": None}, {"major_cn": 0, "minor_cn": 0}):
            with self.subTest(update=update):
                row = dict(obs[0], **update)
                result = d.estimate_multiplicity(row)
                self.assertEqual(result["reason"], d.estimate(row)["reason"])
                self.assertIsNone(result["m"])
                self.assertIsNone(result["omega"])

    def test_v2_exports_share_copy_numbers_and_frequency_fields(self):
        metadata, observations = tiny_v2()
        mode = "synthetic-oracle"
        entry = {"panel_id": "tiny", "preprocessing_modes": [mode]}
        candidate = {"cases": [entry], "seed_bundles": [{"bundle": 1}]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            case = root / c.policy_root("canonical", "v2") / "tiny"
            c.write_case(case, metadata, observations, {"truth_tree": {"nodes": [
                {"id": "1", "snvs": ["a", "b"]}]}})
            shared = phyclone_preprocess.prepare(case, mode, candidate, root=root, input_policy="v2")
            self.assertEqual((shared / "data.tsv").read_bytes(), (shared / "clusterer.tsv").read_bytes())
            phyclone = phyclone_preprocess.table(shared / "data.tsv")[0]
            self.assertEqual((phyclone["major_cn"], phyclone["minor_cn"]), ("3", "1"))

            declaration = {"case_id": "tiny", "mode": mode, "artifact_sha256": c.sha256(shared / "artifact.json")}
            candidate["shared_partitions"] = [declaration]
            conipher = conipher_adapter.prepare(case, mode, candidate, root=root, input_policy="v2")
            row = phyclone_preprocess.table(conipher / "input.tsv")[0]
            self.assertEqual((row["COPY_NUMBER_A"], row["COPY_NUMBER_B"]), (phyclone["major_cn"], phyclone["minor_cn"]))
            self.assertAlmostEqual(float(row["MUT_COPY"]), 15104 / 4879)
            self.assertEqual((row["CCF_OBS"], row["CCF_PHYLO"]), ("1.0", "1.0"))
            morris = morris_adapter.prepare(case, mode, candidate, root=root, input_policy="v2")
            self.assertEqual(morris, morris_adapter.prepare(case, mode, candidate, root=root, input_policy="v2"))
            ssm = phyclone_preprocess.table(morris / "inputs.ssm")
            self.assertAlmostEqual(float(ssm[0]["var_read_prob"]), 21 / 64)
            fastbe = fastbe_adapter.prepare(case, mode, candidate, root=root, input_policy="v2")
            self.assertEqual([float(value) for value in (fastbe / "matrix.txt").read_text().split()], [1, 0.5])
            for export in (conipher, morris, fastbe):
                artifact = panel.read_json(export / "artifact.json")
                self.assertEqual(artifact["shared_artifact_sha256"], declaration["artifact_sha256"])
                self.assertEqual(c.input_policy(artifact), "v2")
            frequency = d.prepare(case, root=root, input_policy="v2")
            artifact = panel.read_json(frequency / "artifact.json")
            self.assertEqual(artifact["files"]["frequencies.tsv"]["sha256"], c.sha256(frequency / "frequencies.tsv"))
            self.assertEqual(artifact["clipped_ccf_observations"], 1)
            self.assertEqual(artifact["clipped_omega_observations"], 0)
            self.assertEqual(artifact["amplified_observations"], 1)
            self.assertEqual(artifact["sample_inconsistent_multiplicity_mutations"], 0)
            before = artifact["input_sha256"]
            (case / "evaluation/evaluation.json").write_text('{"MUT_CN": 5000}')
            self.assertEqual(d.prepare(case, root=root, input_policy="v2"), frequency)
            observations[0].update(alt_counts=235, ref_counts=462)
            c.write_case(case, metadata, observations)
            changed = d.prepare(case, output=root / "changed", input_policy="v2")
            self.assertNotEqual(before, panel.read_json(changed / "artifact.json")["input_sha256"])

    def test_v1_frozen_inputs_regenerate_byte_for_byte(self):
        case_id = "D1-CONIPHER_No-Noise-LTXSIM001"
        mode = "synthetic-oracle"
        case = ROOT / c.policy_root("canonical", "v1") / case_id
        saved = ROOT / c.policy_root("derived", "v1") / case_id
        if not (saved / mode / "bundle-1/artifact.json").is_file():
            self.skipTest("frozen qualification inputs are local")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            regenerated = phyclone_preprocess.prepare(case, mode, panel.frozen_panel("phyclone", ROOT), root=root)
            for path in regenerated.iterdir():
                self.assertEqual(path.read_bytes(), (saved / mode / "bundle-1" / path.name).read_bytes(), path.name)
            for tool, adapter in (("conipher", conipher_adapter), ("pairtree", morris_adapter), ("fastbe", fastbe_adapter)):
                export = adapter.prepare(case, mode, panel.frozen_panel(tool, ROOT), root=root)
                for path in export.iterdir():
                    self.assertEqual(path.read_bytes(), (ROOT / path.relative_to(root)).read_bytes(), str(path.relative_to(root)))
            frequencies = d.prepare(case, root=root)
            for path in frequencies.iterdir():
                self.assertEqual(path.read_bytes(), (saved / "frequency-inputs" / path.name).read_bytes())

    def test_artifact_policy_mismatch_is_rejected_before_pair_output(self):
        metadata, _ = tiny_v2()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "pairs.tsv.gz"
            with self.assertRaisesRegex(ValueError, "policy mismatch"):
                c.write_pairs(output, [], input_policy="v2", artifacts=(metadata, {}))
            self.assertFalse(output.exists())


class PanelTests(unittest.TestCase):
    def test_manifest_rejects_changed_source_hash_and_undeclared_cases(self):
        manifest_path = ROOT / panel.MANIFEST
        if not manifest_path.exists():
            self.skipTest("v2 manifest not yet created")
        manifest = panel.read_json(manifest_path)
        panel.check(manifest, ROOT)
        for field, bad in (("case_id", "D1-undeclared"), ("mode", "undeclared"), ("case_id", "D3-selected")):
            with self.subTest(field=field, bad=bad):
                modified = {**manifest, "cases": [{**manifest["cases"][0], field: bad}, *manifest["cases"][1:]]}
                with self.assertRaisesRegex(ValueError, "case/mode"):
                    panel.check(modified, ROOT)
        changed = {**manifest, "source_panel_hashes": {**manifest["source_panel_hashes"],
                                                      str(panel.SOURCE_PANELS[0]): "0" * 64}}
        with self.assertRaisesRegex(ValueError, "source panel hash changed"):
            panel.check(changed, ROOT)

    def test_all_pilots_refuse_stale_partition_before_start(self):
        case = "D1-CONIPHER_No-Noise-LTXSIM001"
        mode = "estimated-pyclone-vi"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifests").mkdir()
            canonical = root / c.policy_root("canonical", "v2") / case
            canonical.mkdir(parents=True)
            (canonical / "metadata.json").write_text(json.dumps(c.policy_fields("v2")))
            partition = root / c.policy_root("derived", "v2") / case / mode / "bundle-1"
            partition.mkdir(parents=True)
            (partition / "artifact.json").write_text("{}")
            for tool in panel.TOOLS:
                with self.subTest(tool=tool):
                    module = importlib.import_module(f"run_{tool}")
                    name = panel.TOOL_PANELS.get(tool, tool)
                    source = importlib.import_module(f"{name}_panel")
                    path = root / f"manifests/{name}_panel.json"
                    shutil.copyfile(ROOT / path.relative_to(root), path)
                    frozen = panel.frozen_panel(tool, root)
                    effective = {**frozen, "v2_cases": {(case, mode): {}}}
                    error = io.StringIO()
                    with (patch.object(module, "ROOT", root), patch.object(source, "check"),
                          patch.object(panel, "load_effective", return_value=effective),
                          patch.object(module, "native_host") as host,
                          contextlib.redirect_stderr(error), self.assertRaises(SystemExit) as exc):
                        module.main(["pilot", "--input-policy", "v2", "--case", case])
                    self.assertEqual(exc.exception.code, 2)
                    self.assertIn("input policy mismatch", error.getvalue())
                    host.assert_not_called()
                    self.assertFalse((root / "runs").exists())


if __name__ == "__main__":
    unittest.main()
