import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import derived_inputs as d
import phyclone_preprocess as pp
from test_canonical import fixture


class OmegaTests(unittest.TestCase):
    def test_hand_fixtures_identity_sensitivity_and_repeat_bytes(self):
        _, observations = fixture()
        cases = [({}, .5), ({"purity": .1}, .05),
            ({"purity": .5, "major_cn": 3, "minor_cn": 1}, 1 / 6),
            ({"purity": .8, "major_cn": 6, "minor_cn": 2}, 2 / 17),
            ({"purity": .5, "normal_cn": 1}, 1 / 3)]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            for changes, expected in cases:
                with self.subTest(changes=changes):
                    row = dict(observations[0], alt_counts=2, ref_counts=8, **changes)
                    result = d.omega(row)
                    self.assertAlmostEqual(result["omega"], expected)
                    self.assertIsNone(result["reason"])
                    self.assertEqual(json.dumps(result).encode(), json.dumps(d.omega(row)).encode())
                    self.assertAlmostEqual(result["omega"], (row["alt_counts"] / row["depth"]) / d.estimate(row)["mut_copy"])
                    pp.sensitivity_inputs([row], [row["sample_id"]], output)
                    self.assertEqual(float(pp.table(output / "sensitivity.ssm")[0]["var_read_prob"]), result["omega"])

    def test_unsupported_reasons_and_invalid_inputs_match_estimate(self):
        _, observations = fixture()
        cases = [({"status": "missing", "alt_counts": None, "ref_counts": None, "depth": None}, "missing_sample"),
            ({"alt_counts": 0, "ref_counts": 0, "depth": 0}, "zero_depth"),
            ({"purity": None}, "missing_purity"), ({"major_cn": 1.5}, "unsupported_cn"),
            ({"major_cn": 0, "minor_cn": 0}, "zero_total_cn")]
        for changes, expected in cases:
            row = dict(observations[0], **changes)
            with self.subTest(reason=expected):
                self.assertEqual(d.omega(row), {"omega": None, "reason": expected})
                self.assertEqual(d.omega(row)["reason"], d.estimate(row)["reason"])
        for changes in ({"depth": 11}, {"purity": 0}, {"purity": float("nan")}, {"alt_counts": True}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                d.omega(dict(observations[0], **changes))

    def test_existing_frequency_artifacts_unchanged(self):
        metadata, observations = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = root / "case"
            c.write_case(case, metadata, observations)
            before = d.prepare(case, output=root / "frequency")
            old = {p.name: p.read_bytes() for p in before.iterdir()}
            for row in observations:
                d.omega(row)
            d.prepare(case, output=before)
            self.assertEqual(old, {p.name: p.read_bytes() for p in before.iterdir()})


if __name__ == "__main__":
    unittest.main()
