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
import conipher_adapter as a
from test_canonical import fixture


def native_fixture():
    # Biological trunk 10 -> 2 -> 3, with a sibling 4; cluster 1 merges into 10.
    clusters = {"a": "10", "b": "2", "c": "2", "d": "3", "e": "4", "f": "1", "g": "5", "h": "6"}
    mappings = [{"kind": "mutation", "export_id": m, "canonical_id": m} for m in clusters]
    native = {"default_tree": {"edges": [["10", "2"], ["2", "3"], ["10", "4"]]},
        "alt_trees": [{"edges": [["10", "2"], ["10", "3"], ["10", "4"]]},
                      {"edges": [["10", "2"], ["2", "3"], ["10", "4"]]}],
        "trunk": "10", "edgelength": {"10": 2, "2": 2, "3": 1, "4": 1, "6": 1},
        "assignments": [{"mutation_key": m, "cluster_id": "10" if n == "1" else n}
                        for m, n in clusters.items() if n != "5"],
        "merged_clusters": [{"from_cluster": "1", "to_cluster": "10"}], "cpn_removed_clusters": ["5"],
        "parameters": {"min_cluster_size": 1}, "diagnostics": {"alt_trees_sum_condition_error": [0, 99]}}
    return clusters, mappings, native


class ConipherAdapterTests(unittest.TestCase):
    def test_integrated_partition_is_joined_to_native_ids(self):
        metadata, observations = fixture()
        payload, artifact = a.input_payload(metadata, observations, None, case_code="BMK0001")
        self.assertEqual(artifact["input_clusters"], {})
        rows = list(csv.DictReader(io.StringIO(payload["input.tsv"]), delimiter="\t"))
        self.assertTrue(all(row["CLUSTER"] == "" for row in rows))
        mappings = list(csv.DictReader(io.StringIO(payload["id_mapping.tsv"]), delimiter="\t"))
        with tempfile.TemporaryDirectory() as temp:
            partition = Path(temp) / "BMK0001.SCoutput.CLEAN.tsv"
            fields = ("CASE_ID", "CHR", "POS", "REF", "ALT", "CLUSTER")
            selected = {field: rows[0][field] for field in fields}
            selected["CLUSTER"] = "5"
            partition.write_text(a.tsv(fields, [selected]))
            retained, clusters, exclusions = a.integrated_assignments(partition, mappings, {})
            self.assertEqual(clusters, {"a": "5"})
            self.assertEqual(exclusions["b"]["reasons"], ["removed_by_integrated_clustering"])
            self.assertEqual([row["canonical_id"] for row in retained if row["kind"] == "mutation"], ["a"])
            partition.write_text(a.tsv(fields, [selected, {**selected, "CLUSTER": "6"}]))
            with self.assertRaisesRegex(a.AdapterError, "inconsistent assignments"):
                a.integrated_assignments(partition, mappings, {})

    def test_identifiers_null_alleles_and_selected_samples(self):
        meta, obs = fixture()
        meta["universe"]["samples"] = ["sample: with spaces"]
        for row in obs:
            row["sample_id"] = meta["universe"]["samples"][0]
        payload, info = a.input_payload(meta, obs, {"a": "clone:1", "b": "clone 2"}, case_code="BMK0001")
        rows = list(csv.DictReader(io.StringIO(payload["input.tsv"]), delimiter="\t"))
        self.assertEqual({r["SAMPLE"] for r in rows}, {"BMK0001_S1"})
        self.assertTrue(all(r["REF"] == r["ALT"] == "N" and r["PLOIDY"] == "NA" for r in rows))
        mapping = list(csv.DictReader(io.StringIO(payload["id_mapping.tsv"]), delimiter="\t"))
        self.assertIn({"kind": "sample", "export_id": "BMK0001_S1", "canonical_id": "sample: with spaces"}, mapping)
        self.assertTrue(info["exclusion_agreement"]["same_mutation_set"])
        self.assertEqual(len(rows), len(meta["universe"]["samples"]) * 2)

    def test_collisions_unsafe_fields_and_prefix_rejected(self):
        meta, obs = fixture()
        for change in ("collision", "unsafe", "prefix"):
            changed = copy.deepcopy(obs)
            case = "BMK0001"
            if change == "collision":
                changed[1]["position"] = changed[0]["position"]
            elif change == "unsafe":
                changed[0]["chrom"] = "chr:1"
            else:
                case = "OTHER0001"
            with self.subTest(change=change), self.assertRaises(a.AdapterError):
                a.input_payload(meta, changed, {"a": "1", "b": "2"}, case_code=case)

    def test_no_frequency_or_evaluation_leakage(self):
        meta, obs = fixture()
        first, _ = a.input_payload(meta, obs, {"a": "1", "b": "2"}, case_code="BMK0001")
        meta["true_frequencies"] = [0.99]
        for row in obs:
            row.update(MUT_COPY=400, CCF=0.99, noise_label=True, reference_tree="secret")
        second, _ = a.input_payload(meta, obs, {"a": "1", "b": "2"}, case_code="BMK0001")
        self.assertEqual(first, second)

    def test_all_modes_use_frozen_partition_without_evaluation_access(self):
        meta, obs = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = root / "data/canonical/tiny"
            c.write_case(case, meta, obs, {})
            (case / "evaluation/evaluation.json").write_text("evaluation must never be read")
            panel = {"cases": [{"panel_id": "tiny", "preprocessing_modes": list(c.MODES)}], "shared_partitions": []}
            for mode in c.MODES:
                shared = root / "data/derived/tiny" / mode / "bundle-1"
                shared.mkdir(parents=True)
                payload = c.input_bytes(meta, obs)
                for name in ("data.tsv", "clusterer.tsv"):
                    (shared / name).write_bytes(payload)
                (shared / "clusters.tsv").write_text("mutation_id\tcluster_id\na\t1\nb\t2\n")
                (shared / "exclusions.json").write_text("{}")
                (shared / "id_mapping.tsv").write_text("kind\texport_id\tcanonical_id\n")
                artifact = {"case_id": "tiny", "preprocessing_mode": mode, "seed_bundle": 1,
                    "canonical_hashes": {name: c.sha256(case / name) for name in ("metadata.json", "observations.jsonl")},
                    "observation_allowlist": list(c.INPUT_FIELDS),
                    "files": {p.name: {"sha256": c.sha256(p), "preprocessing_mode": mode} for p in shared.iterdir()}}
                (shared / "artifact.json").write_text(json.dumps(artifact))
                panel["shared_partitions"].append({"case_id": "tiny", "mode": mode,
                    "artifact_sha256": c.sha256(shared / "artifact.json")})
                output = a.prepare(case, mode, panel, root=root)
                self.assertEqual(a.prepare(case, mode, panel, root=root), output)
                self.assertEqual(json.loads((output / "artifact.json").read_text())["preprocessing_mode"], mode)
                (shared / "artifact.json").write_text(json.dumps(artifact) + "\n")
                with self.assertRaisesRegex(a.AdapterError, "frozen CONIPHER panel"):
                    a.prepare(case, mode, panel, root=root)

    def test_missing_noise_oracle_partition_is_unsupported(self):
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
            self.assertFalse((root / "data/derived/tiny/synthetic-oracle/conipher/input.tsv").exists())

    def test_default_all_states_trunk_merges_exclusions_and_mass(self):
        clusters, mapping, native = native_fixture()
        tree, alternatives, excluded, errors = a.map_native(native, mapping, clusters, {})
        self.assertFalse(errors)
        self.assertEqual(tree["parents"]["3"], "2")  # Default retained despite worse score.
        rows = {(r["mutation_a"], r["mutation_b"]): r for r in c.pair_rows(clusters, [tree],
            clusters=clusters, excluded=excluded, run_id="test", mode="synthetic-oracle", identity="default")}
        self.assertEqual(rows["a", "d"]["a_ancestor_b"], 1)
        self.assertEqual(rows["d", "f"]["b_ancestor_a"], 1)
        self.assertEqual(rows["b", "c"]["same_clone"], 1)
        self.assertTrue(rows["b", "c"]["cluster_forced"])
        self.assertEqual(rows["d", "e"]["separate_branches"], 1)
        self.assertEqual(rows["a", "f"]["same_clone"], 1)
        self.assertFalse(rows["a", "f"]["cluster_forced"])
        for mutation in ("g", "h"):
            self.assertEqual(excluded[mutation]["stage"], "conipher-native")
            self.assertEqual(rows["a", mutation]["unresolved_excluded"], 1)
        with tempfile.TemporaryDirectory() as temp:
            coverage = c.write_pairs(Path(temp) / "pairs.tsv", rows.values())
        self.assertEqual(coverage["pairs"], 28)
        self.assertAlmostEqual(coverage["resolved_coverage"], 15 / 28)
        self.assertEqual(len(alternatives), 2)

    def test_alternative_fractions_dedup_and_incomplete_preserves_default(self):
        clusters, mapping, native = native_fixture()
        native["alt_trees"].append(copy.deepcopy(native["alt_trees"][0]))
        tree, alternatives, excluded, errors = a.map_native(native, mapping, clusters, {})
        self.assertEqual(len(alternatives), 2)
        row = next(r for r in c.pair_rows(clusters, alternatives, clusters=clusters, excluded=excluded,
            run_id="test", mode="synthetic-oracle", identity="alternatives", normalization=a.NORMALIZATION)
            if r["mutation_a"] == "b" and r["mutation_b"] == "d")
        self.assertEqual(row["a_ancestor_b"], .5)
        self.assertEqual(row["separate_branches"], .5)
        self.assertEqual(row["denominator"], 2)
        self.assertEqual(row["normalization"], a.NORMALIZATION)
        native["alt_trees"].append({"error": "unparseable native matrix"})
        representative, _, _, errors = a.map_native(native, mapping, clusters, {})
        self.assertEqual(representative, tree)
        self.assertTrue(errors)

    def test_single_cluster_and_chained_merges_with_overlapping_labels(self):
        clusters = {"a": "1", "b": "2", "c": "10"}
        mappings = [{"kind": "mutation", "export_id": m, "canonical_id": m} for m in clusters]
        native = {"default_tree": {"edges": []}, "alt_trees": [{"edges": []}], "trunk": "10",
            "edgelength": {"10": 3}, "assignments": [{"mutation_key": m, "cluster_id": "10"} for m in clusters],
            "merged_clusters": [{"from_cluster": "2", "to_cluster": "10"}, {"from_cluster": "1", "to_cluster": "2"}],
            "cpn_removed_clusters": [], "parameters": {"min_cluster_size": 1}}
        tree, alternatives, excluded, errors = a.map_native(native, mappings, clusters, {})
        self.assertEqual(set(tree["assignments"].values()), {"10"})
        self.assertFalse(excluded or errors)
        self.assertEqual(len(alternatives), 1)
        self.assertEqual(tree["parents"], {"10": "__root__"})

    def test_invalid_native_fields_topology_and_mapping(self):
        clusters, mapping, native = native_fixture()
        for kind in ("field", "cycle", "duplicate", "unknown", "assignment", "merge", "missing_assignment", "size"):
            changed = copy.deepcopy(native)
            if kind == "field":
                del changed["parameters"]
            elif kind == "cycle":
                changed["default_tree"]["edges"] = [["3", "2"], ["2", "3"]]
            elif kind == "duplicate":
                changed["default_tree"]["edges"].append(["10", "2"])
            elif kind == "unknown":
                changed["default_tree"]["edges"].append(["10", "999"])
            elif kind == "assignment":
                changed["assignments"][0]["cluster_id"] = "1"
            elif kind == "merge":
                changed["merged_clusters"].append({"from_cluster": "10", "to_cluster": "1"})
            elif kind == "missing_assignment":
                changed["assignments"].pop(0)
            else:
                changed["edgelength"]["10"] = 9999
            with self.subTest(kind=kind), self.assertRaises(a.AdapterError):
                a.map_native(changed, mapping, clusters, {})

    def test_optional_normalization_preserves_existing_rows(self):
        kwargs = dict(clusters={}, excluded={}, run_id="r", mode="synthetic-oracle", identity="failed", denominator=1)
        rows = list(c.pair_rows(["a", "b"], [], **kwargs))
        self.assertEqual(rows, list(c.pair_rows(["a", "b"], [], normalization="unconditional_sample_counts", **kwargs)))
        self.assertEqual(rows[0]["normalization"], "unconditional_sample_counts")
        with self.assertRaisesRegex(ValueError, "normalization"):
            list(c.pair_rows(["a", "b"], [], normalization=None, **kwargs))

    def test_export_counts_merge_pairs_and_keeps_default_when_uncertainty_breaks(self):
        clusters, mapping, native = native_fixture()
        meta, obs = fixture()
        meta["universe"]["mutations"] = list(clusters)
        obs = [dict(obs[0], mutation_id=m, position=i) for i, m in enumerate(clusters)]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case, prepared, output = root / "case", root / "prepared", root / "pairs"
            c.write_case(case, meta, obs)
            prepared.mkdir()
            (prepared / "artifact.json").write_text(json.dumps({"input_clusters": clusters,
                "preprocessing_mode": "synthetic-oracle", "exclusion_agreement": {"same_mutation_set": True},
                "clipped_observations": 0}))
            (prepared / "id_mapping.tsv").write_text(a.tsv(("kind", "export_id", "canonical_id"), mapping))
            (prepared / "exclusions.json").write_text("{}")
            summary = a.export_pairs(case, prepared, native, output, "run")
            self.assertEqual(summary["merge_induced_same_clone_pairs"], 1)
            self.assertEqual(summary["default_coverage"]["cluster_forced_pairs"], 1)
            self.assertEqual(summary["default_coverage"]["inferred_pairs"], 27)
            self.assertTrue((output / "alternatives.tsv.gz").is_file())
            native["alt_trees"].append({"error": "broken"})
            summary = a.export_pairs(case, prepared, native, output, "run")
            self.assertEqual(summary["failure_class"], "incomplete_uncertainty_extraction")
            self.assertTrue((output / "default.tsv.gz").is_file())
            self.assertFalse((output / "alternatives.tsv.gz").exists())


if __name__ == "__main__":
    unittest.main()
