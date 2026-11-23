import copy
import csv
import gzip
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import conipher_adapter
import morris_adapter
import phyclone_preprocess as prep
import run_phyclone
from test_canonical import fixture
from test_run_phyclone import panel_fixture


class OracleTruthNoiseTests(unittest.TestCase):
    def test_amendment_clustering_has_its_own_cap_and_cpu_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            historical = root / "runs/cluster-historical/execution.json"
            historical.parent.mkdir(parents=True)
            historical.write_text(json.dumps({"run_id": "cluster-historical", "settings": {},
                "limits": {"cpus": "1"}, "elapsed_seconds": 36000}))
            panel = {"amendment": True, "budget": {"memory": "6g",
                "amendment_preprocessing_seconds": 900, "amendment_preprocessing_cpu_hours": .5}}

            def launch(args, **kwargs):
                path = root / "runs/cluster-new/execution.json"
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps({"run_id": "cluster-new", "exit_status": 0,
                    "inputs": {"unchanged": True}, "limits": {"cpus": "1"}, "elapsed_seconds": 901,
                    "settings": {"phase": "amendment-preprocessing"}}))
                return type("Result", (), {"returncode": 0})()

            with mock.patch.object(prep.subprocess, "run", side_effect=launch) as execute:
                prep.wrapped(root, "pyclone-vi", "cluster-new", [], ["cluster"], {}, 1, panel)
            args = execute.call_args.args[0]
            self.assertEqual(args[args.index("--timeout") + 1], "900")
            self.assertIn("phase=amendment-preprocessing", args)
            with mock.patch.object(prep.subprocess, "run") as execute:
                with self.assertRaisesRegex(prep.PreprocessingError, "budget cannot fund"):
                    prep.wrapped(root, "pyclone-vi", "cluster-next", [], ["cluster"], {}, 1, panel)
                execute.assert_not_called()

    def test_42_noise_mutations_remain_excluded_and_all_shared_exports_build(self):
        metadata, observations = fixture()
        noise = [f"noise{i:02d}" for i in range(42)]
        metadata["preprocessing_modes"] = ["synthetic-oracle"]
        metadata["universe"]["mutations"] += noise
        observations += [dict(observations[0], mutation_id=m, position=i + 10) for i, m in enumerate(noise)]
        evaluation = {"truth_tree": {"nodes": [{"id": 1, "snvs": ["a", "b"]},
                                                 {"id": -1, "snvs": noise}]}}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = root / "data/canonical/tiny"
            c.write_case(case, metadata, observations, evaluation)
            primary_before = c.input_bytes(metadata, observations)
            clustering_panel = {"seed_bundles": [{"bundle": 1}]}
            shared = prep.prepare(case, "synthetic-oracle", clustering_panel, root=root)
            dropped = json.loads((shared / "exclusions.json").read_text())
            self.assertEqual(set(dropped), set(noise))
            self.assertTrue(all(value == {"stage": "preprocessing", "reasons": [c.ORACLE_TRUTH_NOISE]}
                                for value in dropped.values()))
            self.assertEqual({row["mutation_id"] for row in prep.table(shared / "data.tsv")}, {"a", "b"})
            self.assertEqual(prep.cluster_assignments(prep.table(shared / "clusters.tsv"), {"a", "b"}, ["s"]),
                             {"a": "1", "b": "1"})
            self.assertEqual(c.input_bytes(*c.read_case(case)), primary_before)
            panel = {"cases": [{"panel_id": "tiny", "preprocessing_modes": ["synthetic-oracle"]}],
                     "shared_partitions": [{"case_id": "tiny", "mode": "synthetic-oracle",
                                            "artifact_sha256": c.sha256(shared / "artifact.json")}]}
            # Comparators consume the already labelled partition and never reopen truth.
            (case / "evaluation/evaluation.json").write_text("must never be read")
            for adapter in (conipher_adapter, morris_adapter):
                prepared = adapter.prepare(case, "synthetic-oracle", panel, root=root)
                info = json.loads((prepared / "artifact.json").read_text())
                self.assertEqual(info["exported_mutations"], 2)
                self.assertEqual(info["excluded_mutations"], 42)
                self.assertTrue(info["exclusion_agreement"]["same_mutation_set"])
            variant = {"seed_bundle": 1, "burnin": 2, "num_iters": 10, "num_chains": 1}
            with mock.patch.object(run_phyclone, "ROOT", root), \
                    mock.patch.object(run_phyclone, "execute", side_effect=run_phyclone.CaseFailure("timeout", "fixture")), \
                    mock.patch("sys.stdout", new=io.StringIO()):
                result = run_phyclone.run_case(panel_fixture(), panel["cases"][0], "synthetic-oracle", variant)
            self.assertEqual(result["failure_class"], "timeout")
            with gzip.open(root / "runs" / result["run_id"] / "pairs/failed.tsv.gz", "rt") as stream:
                rows = list(csv.DictReader(stream, delimiter="\t"))
            self.assertEqual(len(rows), 44 * 43 // 2)
            self.assertEqual(sum(float(row["unresolved_excluded"]) for row in rows), len(rows) - 1)

    def test_noise_reason_is_only_accepted_for_oracle_and_cannot_remove_observation_reasons(self):
        _, observations = fixture()
        declared = {"b": {"stage": "preprocessing", "reasons": [c.ORACLE_TRUTH_NOISE]}}
        self.assertEqual(c.partition_exclusions(observations, declared, "synthetic-oracle"), declared)
        for mode in ("estimated-pyclone-vi", "clustervars-sensitivity", "archived-hgsoc-study"):
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "policy"):
                c.partition_exclusions(observations, declared, mode)
        observations[1]["major_cn"] = observations[1]["minor_cn"] = 0
        with self.assertRaisesRegex(ValueError, "policy"):
            c.partition_exclusions(observations, declared, "synthetic-oracle")
        declared["b"]["reasons"] = ["major_cn_zero", c.ORACLE_TRUTH_NOISE]
        self.assertEqual(c.partition_exclusions(observations, declared, "synthetic-oracle"), declared)
        bad = copy.deepcopy(declared)
        bad["unknown"] = bad.pop("b")
        with self.assertRaisesRegex(ValueError, "unknown or missing"):
            c.partition_exclusions(observations, bad, "synthetic-oracle")


if __name__ == "__main__":
    unittest.main()
