"""Course bundle allowlist: restricted data never enters the Colab bundle."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import course_bundle


class CourseBundleTests(unittest.TestCase):
    def test_rejects_d3_anywhere_and_local_only_tools_in_data(self):
        for code, data in ((["scripts/x.py"], ["data/canonical-v2/D3-abc/case.json"]),
                           (["tests/fixtures/D3-abc.json"], []),
                           ([], ["data/derived-v2/D1-x/mode/bundle-1/fastbe/artifact.json"]),
                           ([], ["data/generated/pearsim/slot.json"])):
            with self.subTest(code=code, data=data), self.assertRaises(ValueError):
                course_bundle.refuse_restricted(code, data)
        course_bundle.refuse_restricted(["scripts/run_fastbe.py"], ["data/canonical-v2/D2-p2_wgs-p2/case.json"])

    def test_data_files_follow_case_allowlist_and_skip_other_tool_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("data/canonical-v2/D2-p2_wgs-p2/case.json", "data/canonical-v2/D3-abc/case.json",
                         "data/derived-v2/D2-p2_wgs-p2/m/bundle-1/data.tsv",
                         "data/derived-v2/D2-p2_wgs-p2/m/bundle-1/fastbe/in.tsv",
                         "data/derived-v2/D2-p2_wgs-p2/m/bundle-1/morris/in.ssm"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("x")
            files = course_bundle.data_files(root, cases=("D2-p2_wgs-p2",))
        self.assertEqual(files, ["data/canonical-v2/D2-p2_wgs-p2/case.json",
                                 "data/derived-v2/D2-p2_wgs-p2/m/bundle-1/data.tsv"])

    def test_allowlist_has_no_d3_cases(self):
        self.assertFalse([case for case in course_bundle.D1_CASES + course_bundle.D2_CASES if case.startswith("D3")])
        self.assertEqual(len(course_bundle.D2_CASES), 6)


if __name__ == "__main__":
    unittest.main()
