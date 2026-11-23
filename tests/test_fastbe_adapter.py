import copy
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import fastbe_adapter as a
import fastbe_panel
import derived_inputs
import conipher_adapter
import morris_adapter
from test_canonical import fixture
from test_morris_inputs import shared_partition


class MatrixTests(unittest.TestCase):
    def test_hand_means_root_and_clipped_counts(self):
        meta, obs = fixture()
        obs[0].update(alt_counts=2, ref_counts=8)
        obs[1].update(alt_counts=9, ref_counts=1)
        matrix, info = a.cluster_frequency_matrix(meta, obs, {"a": "x", "b": "x"})
        self.assertEqual(matrix, [[1.0, .7]])
        self.assertEqual(info["clipped_observations"], 1)
        self.assertEqual(info["input_clusters"], {"a": "1", "b": "1"})
        self.assertEqual(info["root_decision"], fastbe_panel.ROOT_DECISION)

    def test_exclusions_empty_clusters_and_comparator_agreement(self):
        for missing in (False, True):
            meta, obs = fixture()
            if missing:
                obs[1].update(status="missing", alt_counts=None, ref_counts=None, depth=None,
                              eligibility_reasons=["not_measured"])
            else:
                obs[1].update(major_cn=0, minor_cn=0)
            clusters = {"a": "x", "b": "y"}
            matrix, info = a.cluster_frequency_matrix(meta, obs, clusters)
            self.assertEqual(matrix, [[1.0, 0.0]])
            self.assertEqual(info["dropped_clusters"], ["y"])
            self.assertEqual(set(info["exclusions"]), set(c.exclusions(obs)))
            self.assertEqual(set(info["exclusions"]), set(json.loads(conipher_adapter.input_payload(meta, obs, {"a": "x"}, case_code="BMK0001")[0]["exclusions.json"])))
            self.assertEqual(set(info["exclusions"]), set(morris_adapter.input_payload(meta, obs, clusters)[1]["exclusions"]))

    def test_repeat_bytes_selected_samples_and_evaluation_isolation(self):
        meta, obs = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = root / "tiny"
            c.write_case(case, meta, obs, {})
            (case / "evaluation/evaluation.json").write_text("never read this")
            mode = "synthetic-oracle"
            declared = shared_partition(root, case, meta, obs, mode)
            panel = {"cases": [{"panel_id": "tiny", "preprocessing_modes": [mode]}], "shared_partitions": [declared]}
            shared = root / "data/derived/tiny" / mode / "bundle-1"
            before = {p.name: p.read_bytes() for p in shared.iterdir()}
            frequencies = derived_inputs.prepare(case, root=root)
            freq_before = {p.name: p.read_bytes() for p in frequencies.iterdir()}
            conipher_before = conipher_adapter.input_payload(meta, obs, {"a": "1", "b": "2"}, case_code="BMK0001")
            morris_before = morris_adapter.input_payload(meta, obs, {"a": "1", "b": "2"})
            output = a.prepare(case, mode, panel, root=root)
            first = {p.name: p.read_bytes() for p in output.iterdir()}
            self.assertEqual(a.prepare(case, mode, panel, root=root), output)
            self.assertEqual(first, {p.name: p.read_bytes() for p in output.iterdir()})
            self.assertEqual(before, {name: (shared / name).read_bytes() for name in before})
            self.assertEqual(freq_before, {p.name: p.read_bytes() for p in frequencies.iterdir()})
            self.assertEqual(conipher_before, conipher_adapter.input_payload(meta, obs, {"a": "1", "b": "2"}, case_code="BMK0001"))
            self.assertEqual(morris_before, morris_adapter.input_payload(meta, obs, {"a": "1", "b": "2"}))
            self.assertEqual(json.loads((output / "artifact.json").read_text())["selected_samples"], ["s"])
            (output / "matrix.txt").write_text("changed")
            with self.assertRaisesRegex(a.AdapterError, "refusing reuse"):
                a.prepare(case, mode, panel, root=root)
        with self.assertRaisesRegex(ValueError, "outside fixed universe"):
            a.cluster_frequency_matrix(meta, [*obs, dict(obs[0], sample_id="unselected")], {"a": "1", "b": "2"})

    def test_prepare_records_empty_cluster_without_mutating_shared_exclusions(self):
        meta, obs = fixture()
        obs[1].update(major_cn=0, minor_cn=0)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = root / "tiny"
            c.write_case(case, meta, obs)
            mode = "estimated-pyclone-vi"
            declared = shared_partition(root, case, meta, obs, mode)
            shared = root / "data/derived/tiny" / mode / "bundle-1"
            exclusions = c.exclusions(obs)
            (shared / "exclusions.json").write_text(json.dumps(exclusions))
            artifact_path = shared / "artifact.json"
            artifact = json.loads(artifact_path.read_text())
            artifact["files"]["exclusions.json"]["sha256"] = c.sha256(shared / "exclusions.json")
            artifact_path.write_text(json.dumps(artifact))
            declared["artifact_sha256"] = c.sha256(artifact_path)
            panel = {"cases": [{"panel_id": "tiny", "preprocessing_modes": [mode]}], "shared_partitions": [declared]}
            before = {path.name: path.read_bytes() for path in shared.iterdir()}
            output = a.prepare(case, mode, panel, root=root)
            info = json.loads((output / "artifact.json").read_text())
            self.assertEqual(info["dropped_clusters"], ["2"])
            self.assertEqual(info["input_clusters"], {"a": "1"})
            self.assertEqual(info["exclusions"]["b"]["reasons"], ["major_cn_zero", "zero_total_cn"])
            self.assertEqual(before, {name: (shared / name).read_bytes() for name in before})
            a.cluster_frequency_matrix(meta, obs, {"a": "1", "b": "2"}, excluded=exclusions)
            self.assertEqual(exclusions, c.exclusions(obs))


class NativeTests(unittest.TestCase):
    def test_four_states_root_excluded_mass_and_no_support(self):
        clusters = {"a": "1", "b": "2", "c": "1", "d": "3"}
        native = "0 1 3\n1 2\n2\n3\n"
        tree = a.map_native(native, {"objective_value": .1}, clusters)
        self.assertNotIn("0", tree["assignments"].values())
        rows = list(c.pair_rows(list("abcde"), [tree], clusters=clusters, excluded={"e": "missing"},
            run_id="r", mode="synthetic-oracle", identity="representative", normalization="fastbe_singleton_best_fit"))
        pairs = {(row["mutation_a"], row["mutation_b"]): row for row in rows}
        for pair, state in ((('a', 'b'), "a_ancestor_b"), (('b', 'c'), "b_ancestor_a"),
                            (('a', 'c'), "same_clone"), (('a', 'd'), "separate_branches")):
            self.assertEqual(pairs[pair][state], 1)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            meta, obs = fixture()
            meta["universe"]["mutations"] = list("abcde")
            obs = [dict(obs[0], mutation_id=m) for m in "abcde"]
            case = root / "case"
            c.write_case(case, meta, obs)
            prepared, native_dir = root / "prepared", root / "native"
            prepared.mkdir(); native_dir.mkdir()
            (prepared / "artifact.json").write_text(json.dumps({"case_id": "tiny", "input_clusters": clusters,
                "exclusions": {"e": {"stage": "preprocessing", "reasons": ["missing_sample"]}},
                "preprocessing_mode": "synthetic-oracle", "clipped_observations": 0}))
            (native_dir / "result_tree.txt").write_text(native)
            (native_dir / "result_results.json").write_text('{"objective_value":0.1}')
            output = root / "pairs"
            summary = a.export_pairs(case, prepared, native_dir, output, "r")
            self.assertEqual(summary["representative_coverage"]["cluster_forced_pairs"], 1)
            self.assertEqual(summary["representative_coverage"]["inferred_pairs"], 9)
            self.assertAlmostEqual(summary["representative_coverage"]["resolved_coverage"], .6)
            first = (output / "representative_pairs.tsv.gz").read_bytes()
            a.export_pairs(case, prepared, native_dir, output, "r")
            self.assertEqual(first, (output / "representative_pairs.tsv.gz").read_bytes())
            self.assertFalse((output / "native_support_pairs.tsv.gz").exists())
            self.assertIn(b"fastbe_singleton_best_fit", gzip.decompress(first))

    def test_invalid_native_graphs_and_json(self):
        for text in ("0\n1 2\n2 1", "0 1 1\n1 2\n2", "0 1 3\n1 2\n2", "0 1\n1", "0 1\n1 2\n1\n2"):
            with self.subTest(text=text), self.assertRaises(a.AdapterError) as error:
                a.map_native(text, {"objective_value": 0}, {"a": "1", "b": "2"})
            self.assertEqual(error.exception.classification, "invalid_output")
        for result in ({}, [], None, {"objective_value": float("nan")}, {"objective_value": True}):
            with self.assertRaises(a.AdapterError):
                a.map_native("0 1\n1", result, {"a": "1"})


if __name__ == "__main__":
    unittest.main()
