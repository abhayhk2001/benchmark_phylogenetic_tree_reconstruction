import ast
import csv
import gzip
from itertools import zip_longest
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
import canonical
import reference_pairs as ref


def truth_tree():
    return {"nodes": [{"id": 0, "snvs": []}, {"id": 1, "snvs": ["a", "d"]},
                      {"id": 2, "snvs": ["b"]}, {"id": 3, "snvs": ["c"]},
                      {"id": -1, "snvs": ["n"]}],
            "edges": [{"parent": 0, "child": 1}, {"parent": 1, "child": 2}, {"parent": 0, "child": 3}]}


def keyed_rows(mutations, assignments, ancestors, **kwargs):
    return {(a, b): (state, reason, evidence)
            for a, b, state, reason, evidence in ref.pair_rows(mutations, assignments, ancestors, **kwargs)}


class ReferenceTests(unittest.TestCase):
    def test_truth_tree_with_every_state(self):
        assignments, ancestors = ref.reference_tree(truth_tree(), artificial_root="0")
        rows = keyed_rows("ndcbax", assignments, ancestors)
        self.assertEqual(next(iter(rows)), ("a", "b"))
        self.assertEqual(rows["a", "b"], ("a_ancestor_b", "", ""))
        self.assertEqual(rows["b", "d"], ("b_ancestor_a", "", ""))
        self.assertEqual(rows["a", "d"], ("same_clone", "", ""))
        self.assertEqual(rows["b", "c"], ("separate_branches", "", ""))
        self.assertEqual(rows["a", "n"], ("undefined", "truth_noise", ""))
        self.assertEqual(rows["a", "x"], ("undefined", "truth_noise", ""))
        self.assertEqual(len(rows), 15)

    def test_artificial_root_cannot_carry_mutations(self):
        tree = truth_tree()
        tree["nodes"][0]["snvs"] = ["root_mutation"]
        with self.assertRaisesRegex(ValueError, "artificial root"):
            ref.reference_tree(tree, artificial_root="0")

    def test_fs_crp_loss_is_only_undefined_on_deciding_path(self):
        tree = truth_tree()
        tree["nodes"].append({"id": 4, "snvs": ["e"]})
        tree["edges"].append({"parent": 2, "child": 4})
        assignments, ancestors = ref.reference_tree(tree)
        losses = ref.fs_crp_losses({"1": {"lost_at": 2, "snvs": ["n"]}}, assignments, ancestors)
        rows = keyed_rows("abcden", assignments, ancestors, losses=losses)
        self.assertEqual(rows["b", "n"], ("undefined", "mutation_loss", ""))
        self.assertEqual(rows["e", "n"], ("undefined", "mutation_loss", ""))
        self.assertEqual(rows["a", "n"], ("same_clone", "", ""))
        self.assertEqual(rows["c", "n"], ("separate_branches", "", ""))
        self.assertEqual(rows["a", "b"], ("a_ancestor_b", "", ""))
        with self.assertRaisesRegex(ValueError, "descendant"):
            ref.fs_crp_losses({"1": {"lost_at": 3, "snvs": ["n"]}}, assignments, ancestors)

    def test_restricted_reference_evidence_and_pair_order(self):
        tree = truth_tree()
        tree["nodes"][2]["lost_snvs"] = ["d"]
        assignments, ancestors = ref.reference_tree(tree)
        losses = ref.hgsoc_losses(tree, assignments, ancestors)
        rows = keyed_rows("xcabd", assignments, ancestors, losses=losses, kind="restricted_reference")
        self.assertEqual(list(rows), sorted(rows))
        self.assertEqual(rows["a", "b"], ("a_ancestor_b", "", "directed"))
        self.assertEqual(rows["a", "d"], ("same_clone", "", "co_occurrence_only"))
        self.assertEqual(rows["b", "c"], ("separate_branches", "", "directed"))
        self.assertEqual(rows["a", "x"], ("undefined", "not_in_reference", ""))
        self.assertEqual(rows["b", "d"], ("undefined", "mutation_loss", ""))

    def test_hgsoc_uses_hashed_study_tree_without_claiming_single_cell_support(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            truth = root / "data/extracted/D2/fixture/ground_truth"
            truth.mkdir(parents=True)
            tree = truth_tree()
            tree["nodes"].pop()
            (truth / "tree.json").write_text(json.dumps(tree))
            (truth / "results.tsv").write_text("mutation_id\tcluster_id\na\t1\nb\t2\nc\t1\nd\t3\nx\t1\n")
            sources = [{"relative_path": f"fixture/ground_truth/{name}", "role": "real_reference",
                        "sha256": canonical.sha256(truth / name)} for name in ("tree.json", "results.tsv")]
            for config in ("wgs", "wgs_t"):
                case_id = f"D2-fixture_{config}"
                case = root / case_id / "evaluation"
                case.mkdir(parents=True)
                context = {"case_id": case_id, "dataset": "D2", "unit": config, "input_policy": "v2",
                           "patient_id": "2", "tumour_id": "p2", "configuration": config,
                           "mutation_ids": list("abcdx")}
                (case / "evaluation.json").write_text(json.dumps({"reference_context": context,
                    "source_files": sources}))
                result = ref.build(case.parent, root=root)
                self.assertEqual(result["reference_kind"], "study_reference")
                self.assertEqual(result["patient_id"], "2")
                self.assertEqual(result["configuration"], config)
                self.assertEqual(result["undefined_counts"], {"not_in_reference": 4})
                self.assertEqual(result["defined_count"], 6)
                self.assertEqual(result["directed_count"], 0)
                with gzip.open(root / f"data/reference/{case_id}/study_reference/pairs.tsv.gz", "rt") as file:
                    rows = list(csv.DictReader(file, delimiter="\t"))
                self.assertEqual(rows[0]["state"], "a_ancestor_b")
                self.assertEqual(rows[0]["evidence"], "")
                self.assertEqual(rows[2]["state"], "same_clone")
            (truth / "tree.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "reference source hash mismatch"):
                ref.build(case.parent, root=root)

    def test_build_uses_only_v2_evaluation_records_and_hashes_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            top = Path(tmp)
            case = top / "case/evaluation"
            case.mkdir(parents=True)
            context = {"case_id": "D1-fixture", "dataset": "D1", "input_policy": "v2", "unit": "Pairtree",
                       "mutation_ids": ["c", "b", "a"], "patient_id": "p", "tumour_id": "t"}
            (case / "evaluation.json").write_text(json.dumps({"reference_context": context,
                "truth_tree": truth_tree(), "source_files": []}))
            first = ref.build(case.parent, top / "first")
            second = ref.build(case.parent, top / "second")
            self.assertEqual(first, second)
            self.assertEqual(first["pair_count"], 3)
            self.assertEqual(first["input_policy"], "v2")
            self.assertEqual(first["evaluation_sha256"], canonical.sha256(case / "evaluation.json"))
            output = top / "first/D1-fixture/truth"
            self.assertEqual(first["pairs_sha256"], canonical.sha256(output / "pairs.tsv.gz"))
            self.assertEqual(first, json.loads((output / "metadata.json").read_text()))

    def test_saved_noise_pair_table_has_identical_keys(self):
        case_id = "D1-CONIPHER_Noise-LTXSIM001"
        case = ROOT / "data/canonical" / case_id
        method = ROOT / ("runs/orchard-D1-CONIPHER_Noise-LTXSIM001-synthetic-oracle-amendment-b1-k1/"
                         "pairs/representative_pairs.tsv.gz")
        if not (case / "evaluation/evaluation.json").is_file() or not method.is_file():
            self.skipTest("local frozen CONIPHER_Noise qualification artifacts absent")
        with tempfile.TemporaryDirectory() as tmp:
            result = ref.build(case, tmp)
            path = Path(tmp) / case_id / "truth/pairs.tsv.gz"
            with gzip.open(path, "rt", newline="") as rfile, gzip.open(method, "rt", newline="") as mfile:
                def keys(file):
                    return ((r["mutation_a"], r["mutation_b"]) for r in csv.DictReader(file, delimiter="\t"))
                same = all(a == b for a, b in zip_longest(keys(rfile), keys(mfile)))
            self.assertTrue(same)
            self.assertEqual(result["pair_count"], 571915)
            self.assertEqual(result["undefined_counts"], {"truth_noise": 63379})


def literal_path(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Path" and len(node.args) == 1:
        return literal_path(node.args[0])
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.Add)):
        left, right = literal_path(node.left), literal_path(node.right)
        if right and (left or isinstance(node.op, ast.Div)):
            return (left or "") + ("/" if isinstance(node.op, ast.Div) else "") + right
    return ""


def reference_access(source):
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [alias.name for alias in node.names]
            if isinstance(node, ast.ImportFrom) and node.module:
                modules.append(node.module)
            if any("reference_pairs" in module.split(".") for module in modules):
                yield node.lineno
        if isinstance(node, (ast.BinOp, ast.Call, ast.Constant)):
            path = literal_path(node).replace("\\", "/").strip("/")
            if "/data/reference/" in f"/{path}/" or path.split(".")[-1] == "reference_pairs":
                yield node.lineno


class ReferenceIsolationTests(unittest.TestCase):
    def test_guard_detects_injected_import_and_reference_path(self):
        for source in ("import reference_pairs as ref", "from . import reference_pairs",
                       "import_module('scripts.reference_pairs')",
                       "(root / 'data' / 'reference' / case).open()", "open('data/reference/test.tsv')"):
            with self.subTest(source=source):
                self.assertIn(1, set(reference_access(source)))

    def test_method_modules_cannot_access_reference_tables(self):
        modules = [*SCRIPTS.glob("run_*.py"), *SCRIPTS.glob("*_adapter.py"),
                   *(SCRIPTS / name for name in ("phyclone_preprocess.py", "canonical.py", "derived_inputs.py",
                                                "morris_extract.py", "phyclone_trace.py", "phyclone_native.py"))]
        for path in modules:
            with self.subTest(path=path.name):
                self.assertEqual(list(reference_access(path.read_text())), [])


if __name__ == "__main__":
    unittest.main()
