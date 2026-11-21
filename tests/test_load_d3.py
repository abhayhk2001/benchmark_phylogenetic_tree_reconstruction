import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical
import load_d3


class D3ConversionTests(unittest.TestCase):
    def sources(self, root):
        directory = root / "data/raw/D3"
        directory.mkdir(parents=True)
        entries = []
        for name in load_d3.FILES.values():
            path = directory / name
            path.write_bytes(b"synthetic source")
            entries.append({"local_path": path.relative_to(root).as_posix(),
                            "bytes": path.stat().st_size, "sha256": canonical.sha256(path)})
        return {"d3_source_files": entries}

    def fixture(self, root):
        directory = root / "run"
        directory.mkdir()
        selection = {"patient_id": "synthetic-patient", "tumour_id": "synthetic-tumour",
                     "samples": ["synthetic-s1", "synthetic-s2"], "mutations": ["m1", "m2"],
                     "aggregates": {"eligible_regions": 2, "mutations": 2, "observations": 4}}
        (directory / "selection.json").write_text(json.dumps(selection))
        rows = []
        for mutation in selection["mutations"]:
            for sample in selection["samples"]:
                missing = mutation == "m2" and sample == "synthetic-s2"
                rows.append({"mutation_id": mutation, "sample_id": sample,
                             "patient_id": selection["patient_id"], "tumour_id": selection["tumour_id"],
                             "chrom": "1", "position": "10", "ref_allele": "A", "alt_allele": "T",
                             "alt_counts": "" if missing else "0", "ref_counts": "" if missing else "10",
                             "depth": "" if missing else "10", "purity": "0.8", "major_cn": "" if missing else "1",
                             "minor_cn": "" if missing else "1", "normal_cn": "2",
                             "status": "missing" if missing else "measured",
                             "eligibility_reasons": "missing_sample;missing_cn" if missing else "",
                             "observation_row": "" if missing else "1", "mutation_row": "1", "scna_row": "" if missing else "1"})
        with (directory / "selected.tsv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)
        return directory, rows

    def test_conversion_retains_zero_missing_provenance_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, _ = self.fixture(root)
            output = root / "canonical/D3-selected"
            load_d3.convert(source, output, {"minimum_depth": 1}, {"source": "digest"})
            before = {p.name: p.read_bytes() for p in output.iterdir()}
            metadata, observations = canonical.read_case(output)
            self.assertEqual(len(observations), 4)
            self.assertEqual(observations[0]["alt_counts"], 0)
            self.assertIsNone(observations[-1]["alt_counts"])
            self.assertEqual(observations[-1]["status"], "missing")
            self.assertEqual(canonical.exclusions(observations).keys(), {"m2"})
            self.assertEqual(set(metadata["field_provenance"]), set(canonical.OBS_FIELDS) - {"provenance"})
            self.assertFalse((output / "evaluation").exists())
            load_d3.convert(source, output, {"minimum_depth": 1}, {"source": "digest"})
            self.assertEqual(before, {p.name: p.read_bytes() for p in output.iterdir()})

    def test_fractional_cn_is_never_rounded(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, rows = self.fixture(root)
            rows[0]["major_cn"] = "1.5"
            with (source / "selected.tsv").open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter="\t")
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaises(ValueError):
                load_d3.convert(source, root / "canonical/D3-selected", {}, {})
            self.assertFalse((root / "canonical/D3-selected/observations.jsonl").exists())

    def test_three_raw_sources_must_match_prespecified_size_and_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = self.sources(root)
            expected = {Path(entry["local_path"]).name: entry["sha256"] for entry in manifest["d3_source_files"]}
            self.assertEqual(load_d3.validate_sources(manifest, root), expected)
            path = root / manifest["d3_source_files"][0]["local_path"]
            path.write_bytes(b"synthetic sourcE")  # Same size; the digest must still reject it.
            with self.assertRaisesRegex(ValueError, "input size or hash mismatch"):
                load_d3.validate_sources(manifest, root)
            path.write_bytes(b"synthetic source")
            manifest["d3_source_files"][0]["bytes"] += 1
            with self.assertRaisesRegex(ValueError, "input size or hash mismatch"):
                load_d3.validate_sources(manifest, root)

    def test_raw_source_paths_cannot_be_missing_ambiguous_or_substituted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = self.sources(root)
            entry = manifest["d3_source_files"].pop()
            with self.assertRaisesRegex(ValueError, "exactly one manifest entry"):
                load_d3.validate_sources(manifest, root)
            manifest["d3_source_files"].extend([entry, entry])
            with self.assertRaisesRegex(ValueError, "exactly one manifest entry"):
                load_d3.validate_sources(manifest, root)
            manifest["d3_source_files"] = [dict(entry, local_path="data/raw/D3/other.fst")]
            with self.assertRaisesRegex(ValueError, "exactly one manifest entry"):
                load_d3.validate_sources(manifest, root)


if __name__ == "__main__":
    unittest.main()
