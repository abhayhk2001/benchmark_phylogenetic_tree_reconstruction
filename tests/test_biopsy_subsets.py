import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_count_bootstrap import case, observation

import biopsy_subsets as biopsies
import canonical as c
import count_bootstrap as cb
import d1_grid
import phyclone_preprocess as prep


class BiopsySubsetsTests(unittest.TestCase):
    def test_enumeration_and_seeded_sampling(self):
        self.assertEqual(len(biopsies.subsets("D2-small", "abcde", 2)), 10)
        for count, size in ((9, 4), (25, 8)):
            samples = [str(index) for index in range(count)]
            first = biopsies.subsets("D2-small", samples, size)
            self.assertEqual(first, biopsies.subsets("D2-small", reversed(samples), size))
            self.assertEqual(len(set(first)), 20)
            self.assertTrue(all(len(selection) == size for selection in first))
        seeds = {biopsies.seed("D2-small", size) for size in (2, 4, 8, 12, 16)}
        self.assertEqual(len(seeds), 5)
        self.assertTrue(seeds.isdisjoint(d1_grid.reserved_seeds(biopsies.ROOT)))
        self.assertTrue(seeds.isdisjoint({cb.replicate_seed(r, "D2-small", b)
                                          for r in cb.RESAMPLERS for b in range(200)}))

    def test_subset_writer_keeps_unobserved_mutation_and_does_not_read_truth(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp) / "D2-small"
            rows = [observation("a", "a", 55, 100, 0), observation("a", "b", 30, 100, 0),
                    observation("private", "b", 30, 100, 1),
                    {**observation("private", "a", 0, 0, 1, status="missing"),
                     "alt_counts": None, "ref_counts": None, "depth": None,
                     "eligibility_reasons": ["missing_sample"]}]
            metadata, rows = case(rows)
            metadata.update(case_id=parent.name, dataset="D2")
            for row in rows:
                row.update(case_id=parent.name, dataset="D2")
            c.write_case(parent, metadata, rows, {"restricted": True})
            (parent / "evaluation/evaluation.json").write_text("deliberately invalid JSON")
            manifest = biopsies.build_manifest([parent], [1])
            self.assertEqual(json.dumps(manifest), json.dumps(biopsies.build_manifest([parent], [1])))
            subset_id = f"{parent.name}-biopsy-k1-00"
            target = Path(tmp) / subset_id
            self.assertEqual(biopsies.write_case(parent, target, manifest, subset_id), target)
            actual, observed = c.read_case(target)
            self.assertEqual(actual["universe"], {"mutations": ["a", "private"], "samples": ["a"]})
            self.assertEqual(actual["biopsy_subset"]["absent_mutations"], ["private"])
            self.assertIn("absent_in_subset", c.exclusions(observed)["private"]["reasons"])
            self.assertFalse((target / "evaluation").exists())
            with self.assertRaisesRegex(ValueError, "not in the locked"):
                biopsies.write_case(parent, target, manifest, "unlisted")

    def test_stability_keeps_unresolved_subsets_in_denominator(self):
        state = "a_ancestor_b"
        self.assertEqual(biopsies.stability(state, [state] * 15 + [None] * 5),
                         {"stability": 0.75, "resolved_fraction": 0.75})
        score = biopsies.tumour_stability([(state, [state, None]), (None, [state, state])])
        self.assertEqual(score["reference_defined_pairs"], 1)
        tumours = [{"tumour_id": str(index), "patient_id": patient, **values}
                   for index, (patient, values) in enumerate((
                       ("patient1", score), ("patient1", score),
                       ("patient2", {"stability": 1.0, "resolved_fraction": 1.0})))]
        report = biopsies.cohort_stability(tumours, seed=7)
        self.assertEqual(report["patients"], 2)
        self.assertEqual(report["strata"]["stability"]["mean"], 0.75)

    def test_available_data_opens_only_the_retained_observations(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            original_id = "D2-example"
            cases = root / c.policy_root("canonical", "v2")
            parent = cases / original_id
            metadata, observations = case([observation(m, s, 10, 100, i) for i, m in enumerate("ab") for s in ("s1", "s2")])
            metadata.update(case_id=original_id, dataset="D2", preprocessing_modes=[c.MODES[0]])
            for row in observations:
                row.update(case_id=original_id, dataset="D2")
            c.write_case(parent, metadata, observations, {"secret": 1})
            lock = biopsies.build_manifest([parent], [1])
            biopsies.save_manifest(root, lock)
            subset = cases / f"{original_id}-biopsy-k1-00"
            biopsies.write_case(parent, subset, lock, subset.name)
            self.assertEqual(biopsies.locked_parent(root, subset.name), original_id)
            panel = {"seed_bundles": [{"bundle": 1, "pyclone_vi": 242}],
                     "clustering_settings": {c.MODES[0]: {"num_clusters": 10, "num_restarts": 1}}}
            native = root / "native"
            native.mkdir()
            (native / "clusters.tsv").write_text("mutation_id\tsample_id\tcluster_id\tcellular_prevalence\n"
                                                 "a\ts1\t1\t0.6\nb\ts1\t2\t0.3\n")
            original_open = Path.open

            def guarded(path, *args, **kwargs):
                if path.is_relative_to(parent) or "PhyloCCF" in str(path):
                    self.fail("available-data mode opened full-data evidence")
                if original_id in path.parts and "derived-v2" in path.parts:
                    self.fail("available-data mode opened the parent partition")
                return original_open(path, *args, **kwargs)

            def run_cluster(root_arg, tool, run_id, inputs, command, settings, seed, panel_arg):
                self.assertEqual(seed, 242)
                data = prep.table(inputs[0] / "clusterer.tsv")
                self.assertEqual({row["sample_id"] for row in data}, {"s1"})
                return native, "runs/fixture/execution.json"

            with patch.object(Path, "open", guarded), patch.object(prep, "wrapped", side_effect=run_cluster):
                result = prep.prepare(subset, "available-data", panel, root=root, input_policy="v2")
            artifact = json.loads((result / "artifact.json").read_text())
            self.assertNotIn("full_data_partition_sha256", artifact)
            full = root / "data/derived-v2" / original_id / "estimated-pyclone-vi/bundle-1"
            full.mkdir(parents=True)
            (full / "clusters.tsv").write_text("mutation_id\tcluster_id\na\t1\nb\t1\n")
            for name in ("data.tsv", "clusterer.tsv", "id_mapping.tsv", "exclusions.json"):
                (full / name).write_text("{}\n")
            value = {**c.policy_fields("v2"), "case_id": original_id, "preprocessing_mode": c.MODES[0],
                     "seed_bundle": 1, "observation_allowlist": list(c.INPUT_FIELDS),
                     "canonical_hashes": biopsies.case_hashes(parent),
                     "files": {p.name: {"preprocessing_mode": c.MODES[0], "sha256": c.sha256(p)} for p in full.iterdir()}}
            (full / "artifact.json").write_text(json.dumps(value))
            result = prep.prepare(subset, "common-cluster", panel, root=root, input_policy="v2")
            artifact = json.loads((result / "artifact.json").read_text())
            self.assertTrue(artifact["uses_nonretained_biopsy_information"])
            self.assertEqual(artifact["clusters"], 1)
