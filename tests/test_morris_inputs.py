import copy
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import conipher_adapter
import morris_adapter as a
import phyclone_preprocess as pp
from test_canonical import fixture


def shared_partition(root, case, metadata, observations, mode):
    shared = root / "data/derived" / metadata["case_id"] / mode / "bundle-1"
    shared.mkdir(parents=True)
    for name in ("data.tsv", "clusterer.tsv"):
        (shared / name).write_bytes(c.input_bytes(metadata, observations))
    pp.write_table(shared / "clusters.tsv", ("mutation_id", "cluster_id"),
        [{"mutation_id": m, "cluster_id": str(i)} for i, m in enumerate(metadata["universe"]["mutations"], 1)])
    (shared / "exclusions.json").write_text("{}")
    (shared / "id_mapping.tsv").write_text("kind\texport_id\tcanonical_id\n")
    artifact = {"case_id": metadata["case_id"], "preprocessing_mode": mode, "seed_bundle": 1,
        "canonical_hashes": {name: c.sha256(case / name) for name in ("metadata.json", "observations.jsonl")},
        "observation_allowlist": list(c.INPUT_FIELDS),
        "files": {p.name: {"sha256": c.sha256(p), "preprocessing_mode": mode} for p in shared.iterdir()}}
    (shared / "artifact.json").write_text(json.dumps(artifact))
    return {"case_id": metadata["case_id"], "mode": mode, "artifact_sha256": c.sha256(shared / "artifact.json")}


class MorrisInputTests(unittest.TestCase):
    def test_safe_reversible_ids_distinguish_normalization_collisions(self):
        meta, obs = fixture()
        meta["universe"] = {"mutations": ["mutation: 1", "mutation_1"], "samples": ["sample: 1", "sample_1"]}
        obs = [dict(row, mutation_id=meta["universe"]["mutations"][i], sample_id=sample)
               for i, row in enumerate(obs) for sample in meta["universe"]["samples"]]
        payload, info = a.input_payload(meta, obs, {"mutation: 1": "clone:1", "mutation_1": "clone_1"})
        rows = list(csv.DictReader(io.StringIO(payload["inputs.ssm"]), delimiter="\t"))
        self.assertEqual([row["id"] for row in rows], ["s0", "s1"])
        self.assertEqual([row["name"] for row in rows], ["s0", "s1"])
        params = json.loads(payload["inputs.params.json"])
        self.assertEqual(params, {"samples": ["S1", "S2"], "clusters": [["s0"], ["s1"]], "garbage": []})
        mappings = list(csv.DictReader(io.StringIO(payload["id_mapping.tsv"]), delimiter="\t"))
        self.assertEqual({r["canonical_id"] for r in mappings if r["kind"] == "mutation"}, set(meta["universe"]["mutations"]))
        self.assertEqual(info["sample_codes"], {"sample: 1": "S1", "sample_1": "S2"})
        duplicate = copy.deepcopy(meta)
        duplicate["universe"]["mutations"] = ["mutation_1", "mutation_1"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            a.input_payload(duplicate, obs, {})

    def test_exclusions_empty_cluster_and_fixed_universe(self):
        meta, obs = fixture()
        obs[1].update(status="missing", alt_counts=None, ref_counts=None, depth=None, eligibility_reasons=["not_measured"])
        payload, info = a.input_payload(meta, obs, {"a": "survives", "b": "empty after exclusions"})
        self.assertEqual(json.loads(payload["inputs.params.json"])["clusters"], [["s0"]])
        self.assertEqual(info["input_clusters"], {"a": "1"})
        self.assertEqual(info["exclusions"]["b"]["reasons"], ["missing_sample", "not_measured"])
        self.assertTrue(info["exclusion_agreement"]["same_mutation_set"])
        self.assertEqual(meta["universe"]["mutations"], ["a", "b"])
        with self.assertRaises(a.AdapterError):
            a.input_payload(meta, obs, {"a": "1", "unknown": "2"})

    def test_selected_sample_only_no_truth_access_all_modes_and_hash_guards(self):
        meta, obs = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = root / "data/canonical/tiny"
            c.write_case(case, meta, obs, {})
            (case / "evaluation/evaluation.json").write_text("must not be read")
            panel = {"cases": [{"panel_id": "tiny", "preprocessing_modes": list(c.MODES)}], "shared_partitions": []}
            for mode in c.MODES:
                panel["shared_partitions"].append(shared_partition(root, case, meta, obs, mode))
                output = a.prepare(case, mode, panel, root=root)
                self.assertEqual(output, root / "data/derived/tiny" / mode / "bundle-1/morris")
                self.assertEqual(a.prepare(case, mode, panel, root=root), output)
                info = json.loads((output / "artifact.json").read_text())
                self.assertEqual(info["selected_samples"], ["s"])
                self.assertEqual(info["preprocessing_mode"], mode)
                self.assertEqual(info["canonical_hashes"]["observations.jsonl"], c.sha256(case / "observations.jsonl"))
                for name, digest in info["files"].items():
                    self.assertEqual(digest, c.sha256(output / name))
                (output / "inputs.ssm").write_text("changed")
                with self.assertRaisesRegex(a.AdapterError, "refusing reuse"):
                    a.prepare(case, mode, panel, root=root)
            (case / "observations.jsonl").write_text((case / "observations.jsonl").read_text() + "\n")
            with self.assertRaises(ValueError):
                a.prepare(case, c.MODES[0], panel, root=root)
        with self.assertRaisesRegex(ValueError, "outside fixed universe"):
            a.input_payload(meta, [*obs, dict(obs[0], sample_id="not selected")], {"a": "1", "b": "2"})

    def test_noise_oracle_is_unsupported_without_imputation(self):
        meta, obs = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = root / "tiny"
            c.write_case(case, meta, obs)
            panel = {"cases": [{"panel_id": "tiny", "unit": "CONIPHER_Noise", "preprocessing_modes": ["synthetic-oracle"]}],
                "shared_partitions": [{"case_id": "tiny", "mode": "synthetic-oracle", "artifact_sha256": None}]}
            with self.assertRaises(a.AdapterError) as error:
                a.prepare(case, "synthetic-oracle", panel, root=root)
            self.assertEqual(error.exception.failure_class, "unsupported_input")
            self.assertFalse((root / "data/derived/tiny/synthetic-oracle/bundle-1/morris").exists())

    def test_existing_phyclone_conipher_sensitivity_exports_unchanged(self):
        meta, obs = fixture()
        canonical_before = c.input_bytes(meta, obs)
        conipher_before, _ = conipher_adapter.input_payload(meta, obs, {"a": "1", "b": "2"}, case_code="BMK0001")
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            pp.sensitivity_inputs(obs, ["s"], output)
            sensitivity_before = {p.name: p.read_bytes() for p in output.iterdir()}
            a.input_payload(meta, obs, {"a": "1", "b": "2"})
            self.assertEqual(canonical_before, c.input_bytes(meta, obs))
            self.assertEqual(conipher_before, conipher_adapter.input_payload(meta, obs, {"a": "1", "b": "2"}, case_code="BMK0001")[0])
            pp.sensitivity_inputs(obs, ["s"], output)
            self.assertEqual(sensitivity_before, {p.name: p.read_bytes() for p in output.iterdir()})


if __name__ == "__main__":
    unittest.main()
