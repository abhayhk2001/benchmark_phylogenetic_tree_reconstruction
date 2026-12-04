from pathlib import Path
import tempfile
import unittest

from test_replicate_runners import fixture_case
import canonical as c
import perturb_inputs as perturb


class PerturbationTests(unittest.TestCase):
    def test_seeded_variant_is_reusable_and_counts_and_truth_are_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            case_dir = fixture_case(root)
            metadata, original = c.read_case(case_dir)
            for row in original:
                row["major_cn"], row["minor_cn"], row["purity"] = 3, 1, 0.8
            c.write_case(case_dir, metadata, original)
            truth = case_dir / "evaluation/evaluation.json"
            for kind, level, extra in (("purity", 0.1, {}), ("copy_number", 0.95, {
                    "segments": {("a", "s"): "segment-1", ("b", "s"): "segment-1"}})):
                with self.subTest(kind=kind):
                    kwargs = dict(root=root, kind=kind, level=level, **extra)
                    variant = perturb.write_variant(case_dir, **kwargs)
                    self.assertEqual(variant, perturb.write_variant(case_dir, **kwargs))
                    _, rows = c.read_case(variant)
                    self.assertEqual(truth.read_bytes(), (variant / "evaluation/evaluation.json").read_bytes())
                    for source, updated in zip(original, rows, strict=True):
                        for key in ("alt_counts", "ref_counts", "depth", "mutation_id", "sample_id", "minor_cn"):
                            self.assertEqual(updated[key], source[key])
                    self.assertEqual(len({row["purity"] if kind == "purity" else row["major_cn"] for row in rows}), 1)

    def test_copy_number_requires_a_real_segment_mapping(self):
        with tempfile.TemporaryDirectory() as temporary:
            _, rows = c.read_case(fixture_case(Path(temporary)))
            with self.assertRaisesRegex(ValueError, "segment assignments"):
                perturb.perturb(rows, case_id="tiny", kind="copy_number", level=0.1)
