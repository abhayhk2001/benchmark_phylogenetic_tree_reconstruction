import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import d1_grid as g
import evaluation_panels as e

IMAGES = {family: {"tag": f"bench/{g.IMAGES[family]}:test", "image_id": f"sha256:{family}", "redistributable": False}
          for family in g.FAMILIES}
LEVELS = ("0.0", "0.1", "0.2")


def T(*args):
    """Canonical case id of a fresh grid tumour."""
    return g.case_id(g.tumour_id(*args))


def make_root(directory, decisions=None):
    root = Path(directory)
    for source in g.SEED_SOURCES:
        (root / source).parent.mkdir(parents=True, exist_ok=True)
        (root / source).write_bytes((g.ROOT / source).read_bytes())
    grid = g.build(root, images=IMAGES)
    grid["cell_decisions"] = decisions or {}
    g.write(grid, root / g.MANIFEST)
    archive = root / e.ARCHIVE
    names = {"CONIPHER_Noise": [f"LTXSIM{i:03d}" for i in range(1, 41)],
             "Copy_Number_Error": [f"LTXSIM{i:03d}_error_{lv}" for i in range(1, 41) for lv in LEVELS],
             "FS-CRP_Loss": [f"loss_prop_{lv}_run{k}" for k in range(40) for lv in LEVELS]}
    for family, entries in names.items():
        for name in entries:
            outputs = archive / family / "data_archive" / name / "program_outputs"
            outputs.mkdir(parents=True)
            (outputs / "status.json").write_text('{"pass": false}')
    for path in ("runs/x/result.json", "data/reference/D1-x/truth/metadata.json"):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text("{}")
    return root


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = make_root(self.directory.name)
        self.grid = g.read(self.root / g.MANIFEST)

    def tearDown(self):
        self.directory.cleanup()

    # 5.1 primary grid
    def test_primary_prefix_is_exact_slot_prefix(self):
        declared = [cell["id"] for cell in g.cells()]
        for n in range(20, 31):
            panel = e.primary_panel(self.grid, n)
            for family in g.FAMILIES:
                self.assertEqual(list(panel[family]), declared)
                for cell in declared:
                    self.assertEqual(panel[family][cell], [T(family, cell, s) for s in range(n)])
        for n in (19, 31):
            with self.assertRaises(ValueError):
                e.primary_panel(self.grid, n)

    def test_primary_omits_unsupported_cell(self):
        self.grid["cell_decisions"] = {"conipher": {"structure-linear": {"decision": "unsupported"}}}
        panel = e.primary_panel(self.grid, 20)
        self.assertNotIn("structure-linear", panel["conipher"])
        self.assertIn("structure-linear", panel["pearsim"])

    def test_manifest_records_all_source_hashes(self):
        manifest = e.build(self.root)
        self.assertEqual(set(manifest["sources"]), {str(g.MANIFEST), *g.SEED_SOURCES})
        self.assertEqual(manifest["grid_declaration_sha256"], self.grid["declaration_sha256"])
        self.assertEqual(manifest["panel_sha256"], e.panel_hash(manifest))

    # 5.2 uncertainty panel
    def test_uncertainty_allocation_and_nesting(self):
        panel = e.uncertainty_panel(self.grid)
        calibration = {T(g.CALIBRATION["family"], g.CALIBRATION["cell"], s, g.CALIBRATION["namespace"])
                       for s in range(g.CALIBRATION["tumours"])}
        for family in g.FAMILIES:
            value = panel["families"][family]
            self.assertEqual(len(value["tumours"]), 60)
            self.assertEqual(list(value["allocation"].values()), [9, 9, 9, 9, 8, 8, 8])
            self.assertIsNone(value["redistribution"])
            self.assertFalse(set(value["tumours"]) & calibration)
            self.assertTrue(all(t.startswith("D1-d1g-") for t in value["tumours"]))
            for n in range(20, 31):
                prefix = {t for ids in e.primary_panel(self.grid, n)[family].values() for t in ids}
                self.assertLessEqual(set(value["tumours"]), prefix)
        prefix9 = {T(f, c, s) for f in g.FAMILIES for c in e.UNCERTAINTY_CELLS for s in range(9)}
        self.assertLessEqual({t for v in panel["families"].values() for t in v["tumours"]}, prefix9)
        self.assertEqual(set(panel["scope"]["excluded"]), {"samples-16", "structure-linear", "structure-broad",
                                                           "clones-40"})
        self.assertEqual(sorted(c for ids in panel["d2"].values() for c in ids),
                         sorted(f"D2-{p}_{c}-{p}" for p in ("p2", "p3", "p9") for c in ("wgs", "wgs_t")))

    def test_unsupported_clone5_redistributes_to_sixty(self):
        self.grid["cell_decisions"] = {"conipher": {"clones-5": {"decision": "unsupported", "acceptance_rate": 0.0}}}
        value = e.uncertainty_panel(self.grid)["families"]["conipher"]
        self.assertEqual(len(value["tumours"]), 60)
        self.assertNotIn("clones-5", value["allocation"])
        counts = list(value["allocation"].values())
        self.assertEqual(len(counts), 6)
        self.assertLessEqual(max(counts) - min(counts), 1)
        self.assertEqual(value["redistribution"]["unsupported"], ["clones-5"])
        self.assertFalse(any("-clones-5-" in t for t in value["tumours"]))
        self.assertEqual(len(e.uncertainty_panel(self.grid)["families"]["pearsim"]["tumours"]), 60)

    # 5.3 robustness strata
    def test_robustness_excludes_qualification_lineages_and_keeps_levels(self):
        panels = e.robustness_panels(self.root)
        exposed = set(e.qualification_lineages(self.root))
        self.assertLessEqual({"conipher:LTXSIM001", "conipher-noise:LTXSIM001", "fs-crp:run0"}, exposed)
        every = set()
        for family, value in panels.items():
            self.assertEqual(len(value["selected"]), 30)
            self.assertFalse(set(value["selected"]) & exposed)
            self.assertEqual(list(value["selected"]), sorted(value["selected"]))
            eligible = sorted({e.lineage(c) for c in e.archived_cases(family, self.root)} - exposed)
            self.assertEqual(list(value["selected"]), eligible[:30])
            for lineage, cases in value["selected"].items():
                self.assertEqual(len(cases), 1 if family == "CONIPHER_Noise" else 3)
                self.assertTrue(all(e.lineage(c) == lineage for c in cases))
            every |= {c for cases in value["selected"].values() for c in cases}
        self.assertFalse({c for c in every if "LTXSIM001" in c or c.endswith("_run0")})

    def test_lineage_rule(self):
        self.assertEqual(e.lineage("D1-Copy_Number_Error-LTXSIM007_error_0.2"), "conipher:LTXSIM007")
        self.assertEqual(e.lineage("D1-CONIPHER_No-Noise-LTXSIM007"), "conipher:LTXSIM007")
        self.assertEqual(e.lineage("D1-CONIPHER_Noise-LTXSIM007"), "conipher-noise:LTXSIM007")
        self.assertEqual(e.lineage("D1-FS-CRP_Loss-loss_prop_0.1_run12"), "fs-crp:run12")
        self.assertEqual(e._text_lineage("D1-CONIPHER_Noise-LTXSIM001-synthetic-oracle"), "conipher-noise:LTXSIM001")

    # 5.4 D2 panel and D3 refusal
    def test_d2_rejects_unpaired_and_d3(self):
        full = [f"D2-{p}_{c}-{p}" for p in ("p2", "p3", "p9") for c in ("wgs", "wgs_t")]
        self.assertEqual(len([c for ids in e.d2_panel(full).values() for c in ids]), 6)
        with self.assertRaisesRegex(ValueError, "unpaired"):
            e.d2_panel(full[:-1] + ["D2-p9_wgs-p9"])
        with self.assertRaisesRegex(ValueError, "three declared patients"):
            e.d2_panel(full[:-2])
        with self.assertRaisesRegex(ValueError, "D3"):
            e.d2_panel(full + ["D3-selected"])

    # 5.6 lock helper
    def lock(self):
        (self.root / e.MANIFEST).write_text(json.dumps(e.build(self.root), indent=2, sort_keys=True) + "\n")

    def test_lock_passes_listed_and_refuses_unlisted(self):
        self.lock()
        e.require("D1-d1g-pearsim-anchor-29", root=self.root)
        e.require("D1-d1g-conipher-clones-5-08", panel="uncertainty", root=self.root)
        e.require("D2-p3_wgs_t-p3", panel="d2", root=self.root)
        e.require("D1-Copy_Number_Error-LTXSIM002_error_0.1", panel="robustness", root=self.root)
        for case, panel in (("D1-d1g-pearsim-anchor-30", None), ("D1-d1c-conipher-anchor-00", None), ("d1g-pearsim-anchor-00", None),
                            ("D1-d1g-conipher-clones-5-09", "uncertainty"),
                            ("D1-Copy_Number_Error-LTXSIM001_error_0.1", None), ("D1-CONIPHER_Noise-LTXSIM001", None)):
            with self.assertRaisesRegex(ValueError, "not in the locked"):
                e.require(case, panel=panel, root=self.root)
        with self.assertRaisesRegex(ValueError, "D3"):
            e.require("D3-selected", root=self.root)

    def test_lock_refuses_hash_mismatch(self):
        self.lock()
        manifest = json.loads((self.root / e.MANIFEST).read_text())
        edited = copy.deepcopy(manifest)
        edited["panels"]["primary_grid"]["families"]["pearsim"]["anchor"].append("D1-d1g-pearsim-anchor-30")
        (self.root / e.MANIFEST).write_text(json.dumps(edited))
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            e.require("D1-d1g-pearsim-anchor-30", root=self.root)
        (self.root / e.MANIFEST).write_text(json.dumps(manifest))
        source = self.root / "manifests/input_policy_v2.json"
        source.write_text(source.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "input_policy_v2.json changed"):
            e.require("D1-d1g-pearsim-anchor-00", root=self.root)

    def test_lock_refuses_without_manifest(self):
        with self.assertRaisesRegex(ValueError, "no panel lock"):
            e.require("D1-d1g-pearsim-anchor-00", root=self.root)


# 5.5 leakage: the builder opens nothing under runs/, data/reference/ or program_outputs/.
HARNESS = textwrap.dedent("""
    import json, os, sys
    root, mode, inject = sys.argv[1], sys.argv[2], sys.argv[3]
    root = os.path.realpath(root)
    forbidden = [os.path.join(root, "runs"), os.path.join(root, "data", "reference")]
    hits = []
    def hook(event, args):
        if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = os.path.realpath(os.fsdecode(args[0]))
            if any(path == f or path.startswith(f + os.sep) for f in forbidden) or "program_outputs" in path.split(os.sep):
                hits.append(path)
    sys.path.insert(0, sys.argv[4])
    import evaluation_panels as e
    sys.addaudithook(hook)
    if mode == "build":
        e.build(root)
    else:
        e.qualification_lineages(root)
        e.robustness_panels(root)
        e.d2_panel()
    if inject:
        open(os.path.join(root, inject)).close()
    print(json.dumps(hits))
""")


def opened(root, mode="build", inject=""):
    result = subprocess.run([sys.executable, "-I", "-c", HARNESS, str(root), mode, inject, str(g.ROOT / "scripts")],
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


class LeakageTests(unittest.TestCase):
    def test_builder_opens_no_forbidden_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = make_root(directory)
            self.assertEqual(opened(root), [])
            for inject in ("runs/x/result.json", "data/reference/D1-x/truth/metadata.json",
                           "data/extracted/D1/CONIPHER_Noise/data_archive/LTXSIM002/program_outputs/status.json"):
                self.assertEqual(len(opened(root, inject=inject)), 1, inject)

    def test_repository_selection_opens_no_forbidden_path(self):
        if not (g.ROOT / e.ARCHIVE).is_dir():
            self.skipTest("archived D1 data not extracted")
        self.assertEqual(opened(g.ROOT, mode="repository"), [])


if __name__ == "__main__":
    unittest.main()
