"""Fresh D1 grid: manifest declaration and structure statistics."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import d1_grid as g
import d1_grid_report as report

IMAGES = {"pearsim": {"tag": "bench/pearsim:latest", "image_id": "sha256:" + "1" * 64, "redistributable": False},
          "conipher": {"tag": "bench/tracerx-sim:latest", "image_id": "sha256:" + "2" * 64, "redistributable": True}}
ARCHIVE = g.ROOT / "data/extracted/D1"
ARCHIVED_TREES = {
    "conipher": ARCHIVE / "CONIPHER_No-Noise/data_archive/LTXSIM001/ground_truth/tree.json",
    "pearsim": ARCHIVE / "Pairtree/data_archive/sim_K10_S3_T50_M1000_run4/ground_truth/tree.json",
}


def chain(n):
    return {str(i): (str(i - 1) if i else None) for i in range(n)}


class ManifestTests(unittest.TestCase):
    def test_declares_eleven_cells_thirty_slots_and_limits(self):
        manifest = g.build(images=IMAGES)
        self.assertEqual(len(manifest["cells"]), 11)
        self.assertEqual(len({cell["id"] for cell in manifest["cells"]}), 11)
        self.assertEqual(manifest["slots"], 30)
        self.assertEqual((manifest["structure"]["attempt_limit"], manifest["structure"]["acceptance_floor"]), (200, 0.02))
        self.assertEqual(manifest["families"]["conipher"]["clean_settings"],
                         {"fract_noise": 0, "n_noise_clones": 0, "prop_mutloss_positions": 0, "mutloss_truncal": False})
        for family in g.FAMILIES:
            self.assertEqual(set(manifest["families"][family]["cells"]), {cell["id"] for cell in manifest["cells"]})
        pearsim = manifest["families"]["pearsim"]["cells"]
        self.assertEqual(pearsim["anchor"], {"K": 10, "S": 4, "T": 300, "M": 500, "G": 0})
        self.assertEqual(pearsim["clones-40"]["M"], 2000)

    def test_round_trip_and_stable_hash(self):
        manifest = g.build(images=IMAGES)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "d1_grid.json"
            g.write(manifest, path)
            self.assertEqual(g.read(path), manifest)
            first = path.read_bytes()
            g.write(g.build(images=IMAGES), path)
            self.assertEqual(path.read_bytes(), first)
        self.assertEqual(g.declaration_hash(manifest), manifest["declaration_sha256"])
        self.assertEqual(g.declaration_hash(json.loads(json.dumps(manifest))), manifest["declaration_sha256"])

    def test_hash_covers_declaration_but_not_recorded_decisions(self):
        manifest = g.build(images=IMAGES)
        edited = copy.deepcopy(manifest)
        edited["families"]["pearsim"]["cells"]["anchor"]["K"] = 11
        self.assertNotEqual(g.declaration_hash(edited), manifest["declaration_sha256"])
        decided = copy.deepcopy(manifest)
        decided["cell_decisions"]["pearsim"] = {"structure-linear": {"decision": "unsupported"}}
        self.assertEqual(g.declaration_hash(decided), manifest["declaration_sha256"])

    def test_every_cell_has_one_statistic_and_non_structure_cells_use_the_anchors(self):
        declared = {cell["id"]: cell for cell in g.cells()}
        anchor = declared["anchor"]["statistic"]
        self.assertEqual(anchor, "branching")
        for cell_id, cell in declared.items():
            with self.subTest(cell=cell_id):
                self.assertIn(cell["statistic"], g.STATISTICS)
                if cell["factor"] != "structure":
                    self.assertEqual(cell["statistic"], anchor)
                    # One-factor contrast: every other factor equals the anchor's.
                    differing = {k for k in ("clones", "samples", "depth", "structure") if cell[k] != g.ANCHOR[k]}
                    self.assertEqual(differing, set() if cell["factor"] is None else {cell["factor"]})
        self.assertEqual(declared["structure-linear"]["statistic"], "linear")
        self.assertEqual(declared["structure-broad"]["statistic"], "broad")


class SeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = g.build(images=IMAGES)
        cls.table = g.seeds(cls.manifest)

    def test_unique_over_families_cells_slots_and_attempts(self):
        expected = len(g.FAMILIES) * 11 * 30 * 200 + 10 * 200
        self.assertEqual(len(self.table), expected)
        self.assertEqual(len(set(self.table.values())), expected)
        self.assertTrue(all(0 <= seed < 2 ** 32 for seed in self.table.values()))
        namespaces = {key[0] for key in self.table}
        self.assertEqual(namespaces, {"d1-grid", "d1-calibration"})

    def test_disjoint_from_every_earlier_manifest_seed(self):
        reserved = g.reserved_seeds()
        self.assertTrue({7001, 1001, 2001, 3001, 5001, 6001} <= reserved)
        self.assertFalse(reserved & set(self.table.values()))

    def test_measured_collision_is_rehashed_deterministically(self):
        first = ("d1-grid", "pearsim", "samples-2", 12, 30)
        second = ("d1-grid", "pearsim", "structure-linear", 13, 92)
        self.assertEqual(g.raw_seed(first), g.raw_seed(second))
        self.assertEqual(self.table[first], g.raw_seed(first))
        self.assertEqual(self.table[second], g.raw_seed(second, 1))
        self.assertEqual([key for key, seed in self.table.items() if seed != g.raw_seed(key)], [second])

    def test_reserved_seed_is_skipped(self):
        key = next(g.seed_keys())
        self.assertNotEqual(g.seed_table({g.raw_seed(key)})[key], g.raw_seed(key))


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        for source in g.SEED_SOURCES:
            (self.root / source).parent.mkdir(parents=True, exist_ok=True)
            (self.root / source).write_bytes((g.ROOT / source).read_bytes())
        self.manifest = g.build(self.root, images=IMAGES)

    def tearDown(self):
        self.directory.cleanup()

    def rehash(self, manifest):
        manifest["declaration_sha256"] = g.declaration_hash(manifest)
        return manifest

    def test_passes_frozen_manifest(self):
        self.assertEqual(len(g.check(self.manifest, self.root)), 134000)

    def test_rejects_edited_factor_value_even_with_new_hash(self):
        edited = copy.deepcopy(self.manifest)
        edited["families"]["conipher"]["cells"]["depth-100"]["coverage"] = 150
        with self.assertRaisesRegex(ValueError, "stale manifest hash"):
            g.check(edited, self.root)
        with self.assertRaisesRegex(ValueError, "edited factor value"):
            g.check(self.rehash(edited), self.root)

    def test_rejects_undeclared_cell(self):
        edited = copy.deepcopy(self.manifest)
        edited["cells"].append({**edited["cells"][0], "id": "clones-7", "clones": 7})
        with self.assertRaisesRegex(ValueError, "undeclared"):
            g.check(self.rehash(edited), self.root)
        decided = copy.deepcopy(self.manifest)
        decided["cell_decisions"] = {"pearsim": {"clones-7": {"decision": "supported"}}}
        with self.assertRaisesRegex(ValueError, "undeclared grid cell"):
            g.check(decided, self.root)

    def test_rejects_seed_collision_with_a_later_manifest(self):
        source = self.root / "manifests/input_policy_v2.json"
        value = json.loads(source.read_text())
        value["evaluation_bootstrap"]["seed"] = g.seeds(self.manifest)[("d1-grid", "conipher", "anchor", 0, 0)]
        source.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, "seed collision"):
            g.check(self.manifest, self.root)

    def test_rejects_tampered_seed_table(self):
        edited = copy.deepcopy(self.manifest)
        edited["seed_rule"]["table_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "seed collision"):
            g.check(self.rehash(edited), self.root)

    def test_rejects_stale_hash(self):
        stale = copy.deepcopy(self.manifest)
        stale["slots"] = 20
        with self.assertRaisesRegex(ValueError, "stale manifest hash"):
            g.check(stale, self.root)


class StructureTests(unittest.TestCase):
    def check(self, parents, expected):
        self.assertEqual({s: g.satisfies(s, parents) for s in g.STATISTICS}, expected)

    def test_chain(self):
        self.assertEqual(g.shape(chain(5))["depth"], 4)
        self.check(chain(5), {"linear": True, "branching": False, "broad": False})

    def test_star(self):
        star = {"r": None, **{str(i): "r" for i in range(4)}}
        self.check(star, {"linear": False, "branching": False, "broad": True})

    def test_depth_two_broad(self):
        tree = {"r": None, "a": "r", "b": "r", "c": "r", "a1": "a", "b1": "b"}
        self.assertEqual(g.shape(tree)["depth"], 2)
        self.check(tree, {"linear": False, "branching": False, "broad": True})

    def test_depth_two_with_two_root_children_is_not_broad(self):
        self.check({"r": None, "a": "r", "b": "r", "a1": "a"}, {"linear": False, "branching": False, "broad": False})

    def test_depth_three_branching(self):
        tree = {"r": None, "a": "r", "b": "a", "c": "b", "d": "a"}
        self.assertEqual(g.shape(tree)["depth"], 3)
        self.check(tree, {"linear": False, "branching": True, "broad": False})

    def test_single_node(self):
        self.assertEqual(g.shape({"r": None}), {"depth": 0, "root_out_degree": 0, "max_out_degree": 0, "nodes": 1})
        self.check({"r": None}, {"linear": True, "branching": False, "broad": False})

    def test_invalid_trees(self):
        for parents in ({"a": None, "b": None}, {"a": "b", "b": "a"}, {"r": None, "a": "x"}):
            with self.subTest(parents=parents), self.assertRaises(ValueError):
                g.shape(parents)

    def test_archived_truth_tree_per_family(self):
        for family, path in ARCHIVED_TREES.items():
            with self.subTest(family=family):
                if not path.exists():
                    self.skipTest("archived D1 truth is local-only")
                parents = g.node_link_parents(json.loads(path.read_text()))
                self.assertNotIn("-1", parents)
                self.check(parents, {"linear": False, "branching": True, "broad": False})
        conipher = g.shape(g.node_link_parents(json.loads(ARCHIVED_TREES["conipher"].read_text())))
        pearsim = g.shape(g.node_link_parents(json.loads(ARCHIVED_TREES["pearsim"].read_text())))
        self.assertEqual((conipher["depth"], conipher["root_out_degree"], conipher["nodes"]), (8, 2, 13))
        self.assertEqual((pearsim["depth"], pearsim["root_out_degree"], pearsim["nodes"]), (7, 2, 11))



BRANCHING_EDGES = [("9", "1", "Yes"), ("1", "2", "No"), ("2", "3", "No"), ("3", "4", "No"), ("1", "5", "No")]
LINEAR_EDGES = [("9", "1", "Yes"), ("1", "2", "No"), ("2", "3", "No")]
FULL = ("PATIENT", "SAMPLE", "VAR_POS", "CHR", "POS", "REF", "ALT", "REF_COUNT", "VAR_COUNT", "DEPTH", "TRUE_VAF",
        "VAF_OBS", "TRUE_CCF", "TRUE_DCF", "CCF_OBS", "MUT_CN", "CN_A", "CN_B", "TOTAL_CN", "CN_PREVALENCE",
        "PURITY", "PLOIDY", "CLUSTER", "NOISE")
TX = ("PATIENT", "SAMPLE", "CHR", "POS", "REF", "ALT", "REF_COUNT", "VAR_COUNT", "DEPTH", "CLUSTER", "CCF_PHYLO",
      "CCF_OBS", "MUT_COPY", "COPY_NUMBER_A", "COPY_NUMBER_B", "ACF", "PLOIDY")


def fake_conipher(out, name, edges):
    directory = out / "sim" / name
    directory.mkdir(parents=True)
    with (directory / f"{name}_treeedges.tsv").open("w") as fh:
        fh.write("\tParent\tChild\tCNA_gains\tCNA_losses\tSNVs\tWGD\tTruncal\n")
        for i, (parent, child, truncal) in enumerate(edges):
            fh.write(f"{i}\t{parent}\t{child}\t0\t0\t1\t0\t{truncal}\n")
    clones = [child for _, child, _ in edges]
    full, tx = [], []
    for sample in ("S1", "S2"):
        for pos, clone in enumerate(clones):
            common = {"PATIENT": name, "SAMPLE": sample, "CHR": "1", "POS": str(100 + pos), "REF": "A", "ALT": "C",
                      "REF_COUNT": "90", "VAR_COUNT": "10", "DEPTH": "100", "PLOIDY": "2.0"}
            full.append({**common, "VAR_POS": str(pos), "TRUE_VAF": "0.1", "VAF_OBS": "0.1", "TRUE_CCF": "0.4",
                         "TRUE_DCF": "0.4", "CCF_OBS": "0.4", "MUT_CN": "1.0", "CN_A": "1.0", "CN_B": "1.0",
                         "TOTAL_CN": "2.0", "CN_PREVALENCE": "0.5", "PURITY": "0.5", "CLUSTER": clone, "NOISE": "False"})
            tx.append({**common, "CLUSTER": clone, "CCF_PHYLO": "0.4", "CCF_OBS": "0.4", "MUT_COPY": "1.0",
                       "COPY_NUMBER_A": "1.0", "COPY_NUMBER_B": "1.0", "ACF": "0.5"})
    for path, fields, rows in ((directory / f"{name}.tsv", FULL, full), (directory / f"{name}_TX.tsv", TX, tx)):
        with path.open("w") as fh:
            fh.write("\t" + "\t".join(fields) + "\n")
            fh.writelines(f"{i}\t" + "\t".join(row[f] for f in fields) + "\n" for i, row in enumerate(rows))
    (directory / f"{name}_params.json").write_text(json.dumps({
        "tx_simulation_arguments": {key: 1 for _, key in report.DRAWN_PARAMETERS},
        "sample_purity": {"S1": 0.3, "S2": 0.6},
    }))


class Runner:
    """Stands in for the pinned image: a scripted outcome per attempt."""
    def __init__(self, root, outcomes):
        self.root, self.outcomes, self.calls = Path(root), list(outcomes), []

    def __call__(self, family, command, seed, run_id):
        self.calls.append((seed, run_id, command))
        kind = self.outcomes.pop(0)
        out = self.root / "runs" / run_id / "out"
        out.mkdir(parents=True)
        if kind == "crash":
            return {"exit_status": 1, "out": out, "stderr_tail": "Traceback: boom", "execution_record": run_id}
        name = command[command.index("--name") + 1]
        fake_conipher(out, name, BRANCHING_EDGES if kind == "branching" else LINEAR_EDGES)
        return {"exit_status": 0, "out": out, "stderr_tail": "", "execution_record": run_id}


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        for source in g.SEED_SOURCES:
            (self.root / source).parent.mkdir(parents=True, exist_ok=True)
            (self.root / source).write_bytes((g.ROOT / source).read_bytes())
        self.manifest = g.build(self.root, images=IMAGES)
        g.write(self.manifest, self.root / g.MANIFEST)
        self.table = g.seeds(self.manifest)
        self.images = {image["tag"]: image["image_id"] for image in IMAGES.values()}

    def tearDown(self):
        self.directory.cleanup()

    def generate(self, outcomes, cell="anchor", **kwargs):
        runner = Runner(self.root, outcomes)
        record = g.generate_slot(self.manifest, "conipher", cell, 0, root=self.root, runner=runner,
                                 image_id=self.images.get, table=self.table, **kwargs)
        return record, runner

    def test_crash_is_retained_and_the_next_seed_is_used(self):
        record, runner = self.generate(["crash", "linear", "branching"])
        self.assertEqual(record["status"], "validated")
        crash, rejected, accepted = record["attempts"]
        self.assertEqual((crash["outcome"], crash["exit_status"], crash["stderr_tail"]), ("generator_failure", 1, "Traceback: boom"))
        self.assertEqual(rejected["outcome"], "rejected")
        self.assertEqual([seed for seed, _, _ in runner.calls],
                         [self.table[("d1-grid", "conipher", "anchor", 0, a)] for a in range(3)])
        self.assertEqual((record["accepted_attempt"], record["attempts_used"], record["generator_failures"]), (2, 3, 1))
        self.assertAlmostEqual(record["acceptance_rate"], 1 / 3)
        stored = json.loads((self.root / g.TRUTH_ROOT / "conipher/anchor/00/generation.json").read_text())
        self.assertEqual(stored, record)

    def test_exhausted_slot_is_classified(self):
        with patch.object(g, "ATTEMPT_LIMIT", 2):
            manifest = g.build(self.root, images=IMAGES)
            g.write(manifest, self.root / g.MANIFEST)
            runner = Runner(self.root, ["linear", "crash"])
            record = g.generate_slot(manifest, "conipher", "anchor", 0, root=self.root, runner=runner,
                                     image_id=self.images.get)
        self.assertEqual((record["status"], record["attempts_used"], record["acceptance_rate"]), ("attempts_exhausted", 2, 0.0))
        self.assertEqual([a["outcome"] for a in record["attempts"]], ["rejected", "generator_failure"])
        self.assertFalse((self.root / g.INPUT_ROOT / "conipher/anchor/00").exists())
        self.assertTrue((self.root / g.TRUTH_ROOT / "conipher/anchor/00/generation.json").exists())

    def test_stale_manifest_is_refused(self):
        manifest = copy.deepcopy(self.manifest)
        manifest["structure"]["attempt_limit"] = 2
        runner = Runner(self.root, ["linear"])
        with self.assertRaisesRegex(ValueError, "stale manifest hash"):
            g.generate_slot(manifest, "conipher", "anchor", 0, root=self.root, runner=runner, image_id=self.images.get)
        self.assertEqual(runner.calls, [])

    def test_refuses_manifest_hash_mismatch_before_any_output(self):
        edited = copy.deepcopy(self.manifest)
        edited["cells"][0]["clones"] = 12
        edited["declaration_sha256"] = g.declaration_hash(edited)
        runner = Runner(self.root, ["branching"])
        with self.assertRaises(ValueError):
            g.generate_slot(edited, "conipher", "anchor", 0, root=self.root, runner=runner, image_id=self.images.get)
        self.assertEqual(runner.calls, [])
        self.assertFalse((self.root / g.INPUT_ROOT).exists() or (self.root / g.TRUTH_ROOT).exists())

    def test_refuses_image_digest_mismatch_before_any_output(self):
        runner = Runner(self.root, ["branching"])
        with self.assertRaisesRegex(ValueError, "image digest"):
            g.generate_slot(self.manifest, "conipher", "anchor", 0, root=self.root, runner=runner,
                            image_id=lambda tag: "sha256:" + "9" * 64)
        self.assertEqual(runner.calls, [])
        self.assertFalse((self.root / g.INPUT_ROOT).exists())

    def test_image_id_comes_from_the_archive_and_its_sif_without_docker(self):
        import os
        from test_run_in_env import write_archive
        archives = self.root / "images"
        archives.mkdir()
        with patch.dict(os.environ, {"BENCH_IMAGE_ARCHIVES": str(archives), "BENCH_SIF_DIR": str(archives)}), \
                patch.object(g.subprocess, "run") as docker:
            self.assertIsNone(g.archive_image_id("bench/tracerx-sim:latest"))  # no archive: refuse_stale fails
            digest = write_archive(archives / "tracerx-sim.tar")
            with self.assertRaisesRegex(ValueError, "missing"):  # archive without its SIF
                g.archive_image_id("bench/tracerx-sim:latest")
            sif = archives / "tracerx-sim.sif"
            sif.write_bytes(b"SIF")
            stat = sif.stat()
            (archives / "tracerx-sim.sif.json").write_text(json.dumps(
                {"image_id": digest, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}))
            self.assertEqual(g.archive_image_id("bench/tracerx-sim:latest"), digest)
            docker.assert_not_called()

    def test_split_writes_only_allow_listed_inputs(self):
        self.generate(["branching"])
        inputs = self.root / g.INPUT_ROOT / "conipher/anchor/00"
        truth = self.root / g.TRUTH_ROOT / "conipher/anchor/00"
        self.assertEqual(sorted(p.name for p in inputs.iterdir()), ["input.tsv"])
        g.check_inputs("conipher", inputs)
        header = (inputs / "input.tsv").read_text().split("\n", 1)[0].split("\t")
        for leaked in ("CLUSTER", "CCF_PHYLO", "CCF_OBS", "MUT_COPY", "MUT_CN", "TRUE_CCF", "NOISE"):
            self.assertNotIn(leaked, header)
        name = g.tumour_id("conipher", "anchor", 0)
        self.assertTrue({f"{name}.tsv", f"{name}_TX.tsv", f"{name}_treeedges.tsv", "tree.json",
                         f"{name}_full_truth_with_mut_id.tsv"} <= {p.name for p in truth.iterdir()})
        tree = json.loads((truth / "tree.json").read_text())
        self.assertEqual(g.shape(g.node_link_parents(tree))["depth"], 3)
        self.assertEqual(sorted(m for node in tree["nodes"] for m in node["snvs"]), ["s0", "s1", "s2", "s3", "s4"])
        self.assertFalse(list((self.root / "runs").rglob("*_TX.tsv")))

    def test_allow_list_rejects_injected_truth_columns(self):
        self.generate(["branching"])
        inputs = self.root / g.INPUT_ROOT / "conipher/anchor/00"
        original = (inputs / "input.tsv").read_text()
        for column in ("CCF_PHYLO", "CLUSTER", "MUT_CN", "NOISE"):
            with self.subTest(column=column):
                header, body = original.split("\n", 1)
                (inputs / "input.tsv").write_text(header + "\t" + column + "\n" + body)
                with self.assertRaisesRegex(ValueError, "allow-list"):
                    g.check_inputs("conipher", inputs)
        (inputs / "input.tsv").write_text(original)
        (inputs / "tree.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "allow-list"):
            g.check_inputs("conipher", inputs)

    def test_pearsim_params_keep_only_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            inputs = Path(directory)
            (inputs / "sim.ssm").write_text("id\tname\tvar_reads\ttotal_reads\tvar_read_prob\n")
            (inputs / "sim.params.json").write_text(json.dumps({"samples": [], "clusters": [["s0"]]}))
            with self.assertRaisesRegex(ValueError, "allow-list"):
                g.check_inputs("pearsim", inputs)
            (inputs / "sim.params.json").write_text(json.dumps({"samples": []}))
            g.check_inputs("pearsim", inputs)


def observation(mid, alt, ref, major, minor, truth_m, truth_ccf, status="measured"):
    """Purity 1, so mut_copy = VAF * (major + minor) and every value below is hand-computable."""
    return {"mutation_id": mid, "sample_id": "S1", "status": status, "alt_counts": alt, "ref_counts": ref,
            "depth": alt + ref, "purity": 1.0, "major_cn": major, "minor_cn": minor, "normal_cn": 2,
            "truth_m": truth_m, "truth_ccf": truth_ccf}


# A: clonal 1+1, VAF .5 -> mut_copy 1, m 1, CCF 1 (truth m 1, CCF 1).
A = lambda mid="a": observation(mid, 50, 50, 1, 1, 1, 1.0)
# B: clonal 2+0, VAF 1 -> mut_copy 2, v2 m 2 CCF 1; one-copy m 1 CCF 1 (truth m 2, CCF 1).
B = observation("b", 100, 0, 2, 0, 2, 1.0)
# C: subclonal 3+1, VAF .25 -> mut_copy 1, v2 m 1 CCF 1 (truth m 2, CCF .5): both errors .5.
C = observation("c", 25, 75, 3, 1, 2, 0.5)
# D: subclonal 3+1, VAF .4 -> mut_copy 1.6, v2 m 2 CCF .8; one-copy CCF 1 (truth m 1, CCF .95).
D = observation("d", 40, 60, 3, 1, 1, 0.95)
# F: zero depth -> excluded, never scored.
F = observation("f", 0, 0, 1, 1, 1, 1.0)


class EstimatorDiagnosticTests(unittest.TestCase):
    def assertCell(self, cell, observations, agreement, mae):
        self.assertEqual(cell["observations"], observations)
        self.assertAlmostEqual(cell["m_agreement"], agreement)
        self.assertAlmostEqual(cell["ccf_mae"], mae)

    def test_hand_checked_splits_and_agreement_escalation(self):
        result = g.estimator_diagnostic([A(), B, C, F])
        v2, one = result["estimators"]["v2"], result["estimators"]["one_copy"]
        self.assertEqual(result["excluded_by_reason"], {"zero_depth": 1})
        self.assertCell(v2["all"], 3, 2 / 3, 0.5 / 3)
        self.assertCell(one["all"], 3, 1 / 3, 0.5 / 3)
        self.assertCell(v2["clonal"], 2, 1.0, 0.0)
        self.assertCell(one["clonal"], 2, 0.5, 0.0)
        self.assertCell(v2["subclonal"], 1, 0.0, 0.5)
        self.assertCell(v2["major_cn_1"], 1, 1.0, 0.0)
        self.assertCell(v2["major_cn_gt_1"], 2, 0.5, 0.25)
        self.assertCell(one["major_cn_gt_1"], 2, 0.0, 0.25)
        self.assertCell(v2["subclonal_major_cn_gt_1"], 1, 0.0, 0.5)
        rule = result["escalation"]
        self.assertFalse(rule["subclonal_amplified_ccf_mae"]["triggered"])  # .5 is not > .5
        self.assertTrue(rule["m_agreement_floor"]["triggered"])  # 2/3 < .8
        self.assertTrue(rule["escalate"])
        self.assertIn("input policy v2 unchanged", rule["finding"])

    def test_mae_escalation_alone(self):
        result = g.estimator_diagnostic([A(f"a{i}") for i in range(4)] + [B, D])
        v2, one = result["estimators"]["v2"], result["estimators"]["one_copy"]
        self.assertCell(v2["all"], 6, 5 / 6, 0.15 / 6)
        self.assertCell(v2["subclonal_major_cn_gt_1"], 1, 0.0, 0.15)
        self.assertCell(one["subclonal_major_cn_gt_1"], 1, 1.0, 0.05)
        rule = result["escalation"]
        self.assertFalse(rule["m_agreement_floor"]["triggered"])  # 5/6 >= .8
        self.assertTrue(rule["subclonal_amplified_ccf_mae"]["triggered"])  # .15 > .05
        self.assertTrue(rule["escalate"])

    def test_no_escalation_and_unevaluable_target(self):
        result = g.estimator_diagnostic([A(f"a{i}") for i in range(5)])
        self.assertEqual(result["estimators"]["v2"]["subclonal"]["observations"], 0)
        self.assertIsNone(result["estimators"]["v2"]["subclonal"]["ccf_mae"])
        rule = result["escalation"]
        self.assertFalse(rule["subclonal_amplified_ccf_mae"]["evaluable"])
        self.assertFalse(rule["escalate"])
        self.assertIsNone(rule["finding"])

    def test_truth_join(self):
        fractional = [{"mutation_id": "s1", "SAMPLE": "S1", "MUT_CN": "1.73", "TRUE_CCF": "0.5"},
                      {"mutation_id": "s2", "SAMPLE": "S1", "MUT_CN": "3.22", "TRUE_CCF": "0.5"}]
        base0 = {key: value for key, value in C.items() if not key.startswith("truth_")}
        joined = g.diagnostic_rows([{**base0, "mutation_id": "s1"}, {**base0, "mutation_id": "s2"}], fractional)
        self.assertEqual([row["truth_m"] for row in joined], [2, 3])  # nearest integer, not truncation
        self.assertEqual(g.estimator_diagnostic(joined)["fractional_truth_m_observations"], 2)
        truth = [{"mutation_id": "s1", "SAMPLE": "S1", "MUT_CN": "2.0", "TRUE_CCF": "0.5"}]
        base = {key: value for key, value in C.items() if not key.startswith("truth_")}
        rows = g.diagnostic_rows([{**base, "mutation_id": "s1"},
                                  {**base, "mutation_id": "s9", "status": "missing"}], truth)
        self.assertEqual([(row["truth_m"], row["truth_ccf"]) for row in rows], [(2, 0.5)])
        with self.assertRaisesRegex(ValueError, "no truth row"):
            g.diagnostic_rows([{**base, "mutation_id": "s2"}], truth)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            g.diagnostic_rows([], truth * 2)


class PinnedPatchTests(unittest.TestCase):
    def test_pearsim_patch_hash_and_dockerfile(self):
        import hashlib
        pins = json.loads((g.ROOT / "envs/pins.json").read_text())
        patch = pins["patches"]["pearsim"]
        self.assertEqual(hashlib.sha256((g.ROOT / patch["file"]).read_bytes()).hexdigest(), patch["sha256"])
        dockerfile = (g.ROOT / "envs/pearsim/Dockerfile").read_text()
        self.assertIn("git apply --verbose /opt/pearsim-grid/g0-garbage.patch", dockerfile)
        self.assertIn("COPY pearsim_truth.py /opt/pearsim-grid/pearsim_truth.py", dockerfile)
        self.assertIn('bench.redistributable="false"', dockerfile)
        self.assertFalse(pins["images"]["pearsim"]["redistributable"])

    def test_tracerx_allele_patch_hash_and_dockerfile(self):
        import hashlib
        patch = json.loads((g.ROOT / "envs/pins.json").read_text())["patches"]["tracerx-sim"]
        self.assertEqual(hashlib.sha256((g.ROOT / patch["file"]).read_bytes()).hexdigest(), patch["sha256"])
        dockerfile = (g.ROOT / "envs/tracerx-sim/Dockerfile").read_text()
        self.assertIn("git apply --verbose bench/alleles-per-position.patch", dockerfile)
        self.assertIn("COPY simulate_grid.py /opt/tracerx-sim/scripts/simulate_grid.py", dockerfile)


class SimulateGridTests(unittest.TestCase):
    """envs/tracerx-sim/simulate_grid.py passes exactly the declared settings plus the 1.2 draws."""

    @classmethod
    def setUpClass(cls):
        import ast
        import importlib.util
        spec = importlib.util.spec_from_file_location("simulate_grid", g.ROOT / "envs/tracerx-sim/simulate_grid.py")
        cls.sim = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.sim)
        source = (g.ROOT / "envs/src/TRACERx_simulation_tool/src/simulate.py").read_text()
        function = next(node for node in ast.parse(source).body
                        if isinstance(node, ast.FunctionDef) and node.name == "tx_simulation")
        cls.signature = [arg.arg for arg in function.args.args]

    def test_arguments_are_declared_settings_plus_draws(self):
        draws = {"NMutations": 399, "%MutTruncal": 0.32, "Gain_Loss": [0.4, 0.45], "%GainTruncal": 0.2,
                 "%LossTruncal": 0.66, "Purity": [0.7, 0.87], "WGD": {"clonal": False, "subclonal": True}}
        kwargs = self.sim.grid_arguments("d1g-x", 10, 4, 300, draws, 12345)
        passed = set(kwargs) | {"output_directory"} | set(self.sim.OUTPUT_CONTROL)
        self.assertEqual(passed, set(self.signature))
        self.assertEqual({k: kwargs[k] for k in self.sim.CLEAN}, g.CLEAN["conipher"])
        self.assertEqual((kwargs["n_nodes"], kwargs["n_samples"], kwargs["coverage"]), (10, 4, 300))
        self.assertEqual({k: kwargs[k] for k in self.sim.FIXED}, {
            "min_clones_per_sample": 3, "max_clones_per_sample": 8, "max_positions": 20, "minimum_branch_length": 1,
            "constant_multiplicity": True, "gain_events": None, "loss_events": None, "all_leaf_observed": True,
            "noise_type": "random"})
        self.assertEqual((kwargs["n_positions"], kwargs["prop_truncal_snvs"], kwargs["prop_pos_gained"],
                          kwargs["prop_pos_lost"], kwargs["prop_gained_truncal"], kwargs["prop_lost_truncal"],
                          kwargs["min_tumour_purity"], kwargs["max_tumour_purity"], kwargs["clonal_wgd"],
                          kwargs["subclonal_wgd"], kwargs["n_subclonal_wgd"], kwargs["rs"]),
                         (399, 0.32, 0.4, 0.45, 0.2, 0.66, 0.7, 0.87, False, True, 1, 12345))
        self.assertEqual(self.sim.DRAWN, ("NMutations", "%MutTruncal", "Gain_Loss", "%GainTruncal",
                                          "%LossTruncal", "Purity", "WGD"))
        self.assertEqual(self.sim.OUTPUT_CONTROL["save_output"], True)


class RealSlotSplitTests(unittest.TestCase):
    """The allow-list passes on real generator output from the pinned images (task 3.2)."""

    SLOTS = (("conipher", "runs/tracerx-grid-check-a/out", "d1g-check"), ("pearsim", "runs/pearsim-g0-k3-check/out", "x"))

    def test_real_outputs_split_cleanly(self):
        import shutil
        for family, source, name in self.SLOTS:
            if not (g.ROOT / source).is_dir():
                self.skipTest(f"{source} not generated on this host")
            with tempfile.TemporaryDirectory() as directory:
                out = Path(directory) / "out"
                shutil.copytree(g.ROOT / source, out)
                inputs, truth = Path(directory) / "inputs", Path(directory) / "truth"
                g.split_outputs(family, out, name, inputs, truth)
                g.check_inputs(family, inputs)
                self.assertEqual(sorted(p.name for p in inputs.iterdir()), sorted(g.INPUT_FIELDS[family]))
                self.assertFalse([p for p in out.rglob("*") if p.is_file()])
                self.assertTrue((truth / "tree.json").is_file())


class PilotTests(unittest.TestCase):
    """Task 3.3 driver: decisions are recorded before other cells, and unsupported cells hold no tumour."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        for source in g.SEED_SOURCES:
            (self.root / source).parent.mkdir(parents=True, exist_ok=True)
            (self.root / source).write_bytes((g.ROOT / source).read_bytes())
        self.patches = [patch.object(g, "SLOTS", 2), patch.object(g, "ATTEMPT_LIMIT", 3)]
        for p in self.patches:
            p.start()
        g.write(g.build(self.root, images=IMAGES), self.root / g.MANIFEST)
        self.images = {image["tag"]: image["image_id"] for image in IMAGES.values()}

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.directory.cleanup()

    def test_pilot_records_decisions_and_empties_unsupported_cells(self):
        frozen = g.read(self.root / g.MANIFEST)["declaration_sha256"]
        # linear cell: 2 accepted; broad cell: 2 slots x 3 rejected; clones-5 (branching): 2 accepted.
        runner = Runner(self.root, ["linear"] * 2 + ["linear"] * 6 + ["branching"] * 2)
        with self.assertRaisesRegex(ValueError, "pilot decisions are not all recorded"):
            g.generate("conipher", "anchor", self.root, runner=runner, image_id=self.images.get, log=lambda _: None)
        decisions = g.pilot(self.root, runner=runner, image_id=self.images.get, families=("conipher",),
                            log=lambda _: None)["conipher"]
        self.assertEqual({cell: d["decision"] for cell, d in decisions.items()},
                         {"structure-linear": "supported", "structure-broad": "unsupported", "clones-5": "supported"})
        self.assertEqual((decisions["structure-broad"]["attempts"], decisions["structure-broad"]["acceptance_rate"]),
                         (6, 0.0))
        self.assertEqual(decisions["structure-linear"]["acceptance_rate"], 1.0)
        manifest = g.read(self.root / g.MANIFEST)
        self.assertEqual(manifest["declaration_sha256"], frozen)
        g.check(manifest, self.root)
        self.assertFalse((self.root / g.INPUT_ROOT / "conipher/structure-broad").exists())
        self.assertFalse((self.root / g.TRUTH_ROOT / "conipher/structure-broad").exists())
        moved = self.root / g.UNSUPPORTED_ROOT / "truth/conipher/structure-broad/00/generation.json"
        self.assertEqual(json.loads(moved.read_text())["status"], "attempts_exhausted")
        self.assertTrue((self.root / g.INPUT_ROOT / "conipher/structure-linear/01/input.tsv").is_file())
        self.assertIn("| CONIPHER family | structure-broad | unsupported | 2/2 | 0 | 0, 1 | 6 | 0 | 0.00% |",
                      report.render(self.root))
        # Rerunning the pilot reuses every recorded decision and starts no attempt.
        idle = Runner(self.root, [])
        g.pilot(self.root, runner=idle, image_id=self.images.get, families=("conipher",), log=lambda _: None)
        self.assertEqual(idle.calls, [])
        # Other cells wait for every family's decisions, and pilot cells are refused outside the pilot.
        with self.assertRaisesRegex(ValueError, "pearsim"):
            g.generate("conipher", "anchor", self.root, runner=idle, image_id=self.images.get, log=lambda _: None)
        manifest["cell_decisions"]["pearsim"] = {c: {"decision": "supported"} for c in g.PILOT_CELLS}
        g.write(manifest, self.root / g.MANIFEST)
        with self.assertRaisesRegex(ValueError, "pilot cell"):
            g.generate("conipher", "clones-5", self.root, runner=idle, image_id=self.images.get, log=lambda _: None)
        records = g.generate("conipher", "anchor", self.root, runner=Runner(self.root, ["branching"] * 2),
                             image_id=self.images.get, log=lambda _: None)
        self.assertEqual([r["status"] for r in records], ["validated", "validated"])

    def test_resume_skips_finished_slots(self):
        manifest = g.read(self.root / g.MANIFEST)
        g.generate_slot(manifest, "conipher", "anchor", 0, root=self.root, runner=Runner(self.root, ["branching"]),
                        image_id=self.images.get)
        runner = Runner(self.root, ["branching"])
        records = g.generate_cell(manifest, "conipher", "anchor", root=self.root, runner=runner,
                                  image_id=self.images.get, log=lambda _: None)
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual([r["slot"] for r in records], [0, 1])

    def test_calibration_uses_separate_slots_and_seeds(self):
        manifest = g.read(self.root / g.MANIFEST)
        block = manifest["calibration"]
        table = g.seeds(manifest)
        runner = Runner(self.root, ["branching"] * block["tumours"])
        records = g.generate_cell(manifest, "conipher", "anchor", root=self.root, runner=runner,
                                  image_id=self.images.get, log=lambda _: None, namespace=block["namespace"])
        self.assertEqual(len(records), block["tumours"])
        for slot, record in enumerate(records):
            self.assertEqual(record["seed"], table[("d1-calibration", "conipher", "anchor", slot, 0)])
            self.assertNotEqual(record["tumour_id"], g.tumour_id("conipher", "anchor", slot))
            self.assertIsNone(g.slot_record(self.root, "conipher", "anchor", slot))

    def test_report_regenerates_exactly_from_retained_receipts(self):
        manifest = g.read(self.root / g.MANIFEST)
        g.generate_slot(manifest, "conipher", "anchor", 0, root=self.root,
                        runner=Runner(self.root, ["crash", "branching"]), image_id=self.images.get)
        text = report.render(self.root)
        self.assertIn("| CONIPHER family | anchor | — | 1/2 | 1 | — | 2 | 1 | 50.00% |", text)
        self.assertIn("| Sample purity | 0.3–0.6 |", text)
        self.assertEqual(report.render(self.root).encode(), text.encode())


if __name__ == "__main__":
    unittest.main()
