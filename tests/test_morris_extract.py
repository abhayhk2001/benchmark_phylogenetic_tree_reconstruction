import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import morris_extract as extractor


def native(tool="pairtree"):
    return {"tool": tool, "struct": [[0, 1], [0, 0]], "count": [2, 1],
        "llh": [-10.0, -11.0], "prob": [0.8, 0.2], "clusters": [["s0"], ["s1"]],
        "garbage": [], "phi": [[[1.0], [0.6], [0.3]], [[1.0], [0.6], [0.3]]],
        "accept_rate": [0.5]}


class ExtractorTests(unittest.TestCase):
    def test_required_keys_lengths_and_finite_values(self):
        for tool in ("pairtree", "orchard"):
            expected = native(tool)
            self.assertEqual(extractor.validate_native(copy.deepcopy(expected), tool), expected)
            for field in ("struct", "count", "llh", "prob", "clusters", "garbage"):
                changed = copy.deepcopy(expected)
                changed.pop(field)
                with self.subTest(tool=tool, missing=field), self.assertRaises(extractor.ExtractionFailure):
                    extractor.validate_native(changed, tool)
            for field in ("count", "llh", "prob"):
                changed = copy.deepcopy(expected)
                changed[field].pop()
                with self.subTest(tool=tool, length=field), self.assertRaises(extractor.ExtractionFailure):
                    extractor.validate_native(changed, tool)
            changed = copy.deepcopy(expected)
            changed["llh"][0] = float("inf")
            with self.assertRaisesRegex(extractor.ExtractionFailure, "non-finite"):
                extractor.validate_native(changed, tool)
        changed = native()
        changed["phi"][0][0][0] = float("nan")
        with self.assertRaisesRegex(extractor.ExtractionFailure, "phi"):
            extractor.validate_native(changed, "pairtree")

    def test_bad_prob_keeps_valid_structure_for_incomplete_uncertainty(self):
        changed = native()
        changed["prob"] = [float("nan"), 0.2]
        result = extractor.validate_native(changed, "pairtree")
        self.assertEqual(result["prob"], [None, 0.2])
        self.assertEqual(result["struct"], native()["struct"])
        self.assertIn("uncertainty_error", result)
        json.dumps(result, allow_nan=False)

    def test_cycles_unknown_nodes_and_empty_reconstruction(self):
        for vector in ([2, 1], [0, 3], [0, 1.5]):
            changed = native()
            changed["struct"][0] = vector
            with self.subTest(vector=vector), self.assertRaises(extractor.ExtractionFailure) as failure:
                extractor.validate_native(changed, "pairtree")
            self.assertEqual(failure.exception.classification, "invalid_output")
        changed = native()
        changed["struct"] = []
        with self.assertRaises(extractor.ExtractionFailure) as failure:
            extractor.validate_native(changed, "pairtree")
        self.assertEqual(failure.exception.classification, "no_valid_reconstruction")

    @unittest.skipUnless(importlib.util.find_spec("numpy"), "archive loading is exercised inside the pinned images")
    def test_mixed_json_and_npy_archive_without_pickle(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "fixture.npz"
            expected = native()
            with zipfile.ZipFile(archive, "w") as output:
                for field, value in expected.items():
                    if field == "tool":
                        continue
                    if field in ("clusters", "garbage", "accept_rate"):
                        output.writestr(field + ".json", json.dumps(value))
                    else:
                        buffer = io.BytesIO()
                        np.save(buffer, np.array(value), allow_pickle=False)
                        output.writestr(field + ".npy", buffer.getvalue())
            result = extractor.extract(archive, "pairtree")
            for field in expected:
                self.assertEqual(result[field], expected[field])


if __name__ == "__main__":
    unittest.main()
