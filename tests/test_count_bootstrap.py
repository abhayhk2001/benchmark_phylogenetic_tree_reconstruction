import builtins
import copy
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canonical as c
import count_bootstrap as cb


def observation(mutation, sample, alt, depth, i, **fields):
    row = {"dataset": "D1", "case_id": "tiny", "patient_id": "p", "tumour_id": "t",
           "mutation_id": mutation, "sample_id": sample, "chrom": "1", "position": i,
           "ref_allele": None, "alt_allele": None, "alt_counts": alt, "ref_counts": depth - alt,
           "depth": depth, "purity": 1.0, "major_cn": 1, "minor_cn": 1, "normal_cn": 2,
           "status": "measured", "eligibility_reasons": [], "provenance": {"source": "input.tsv", "row": i + 2}}
    row.update(fields)
    return row


def case(observations):
    metadata = {"case_id": "tiny", "dataset": "D1", "input_policy": "v2", "cn_policy": "nearest_integer",
                "estimator": "multiplicity_aware",
                "universe": {"mutations": sorted({r["mutation_id"] for r in observations}),
                             "samples": sorted({r["sample_id"] for r in observations})},
                "field_provenance": {f: {"source": "input.tsv", "rule": "fixture"}
                                     for f in c.OBS_FIELDS if f != "provenance"}}
    metadata["field_provenance"]["cn_policy"] = {"source": "fixture", "rule": "nearest_integer"}
    return metadata, observations


def edge_case():
    """a = 0, a = d, ordinary, missing, zero-depth and a canonically excluded mutation."""
    rows = [observation("m0", "s1", 0, 100, 0), observation("m1", "s1", 100, 100, 1),
            observation("m2", "s1", 37, 100, 2), observation("m3", "s1", 0, 0, 3),
            observation("m4", "s1", 0, 0, 4, status="missing", eligibility_reasons=["missing_sample"]),
            observation("m5", "s1", 20, 80, 5, major_cn=0, minor_cn=0),
            observation("m6", "s1", 12, 60, 6, purity=None, eligibility_reasons=["missing_purity"])]
    rows[4].update(alt_counts=None, ref_counts=None, depth=None)
    return case(rows)


def synthetic(rho, *, clusters=4, samples=4, per_pair=50, depth=300, seed=7):
    """Beta-binomial counts over a known partition; ω = 0.5 (purity 1, CN 1/1, m = 1)."""
    rng = np.random.default_rng(seed)
    rows, partition, i = [], {}, 0
    phis = rng.uniform(0.2, 0.9, size=(clusters, samples))
    for k in range(clusters):
        for v in range(per_pair):
            mutation = f"k{k}v{v:03d}"
            partition[mutation] = str(k)
            for s in range(samples):
                mu = 0.5 * phis[k, s]
                scale = (1 - rho) / rho
                alt = int(rng.binomial(depth, rng.beta(mu * scale, (1 - mu) * scale)))
                rows.append(observation(mutation, f"s{s}", alt, depth, i))
                i += 1
    return case(rows), partition


class BinomialBaselineTests(unittest.TestCase):
    def test_edges_vary_and_stay_in_range(self):
        alt, depth = np.array([0, 100] * 500), np.array([100] * 1000)
        drawn = cb.draw(alt, depth, np.random.default_rng(1))
        self.assertTrue((drawn[alt == 0] > 0).any(), "a = 0 never varied")
        self.assertTrue((drawn[alt == 100] < 100).any(), "a = d never varied")
        self.assertTrue(((drawn >= 0) & (drawn <= depth)).all())

    def test_mean_within_three_standard_errors(self):
        for a, d in ((0, 100), (37, 100), (100, 100), (3, 1000)):
            with self.subTest(a=a, d=d):
                p = (a + 0.5) / (d + 1)
                drawn = cb.draw(np.full(20_000, a), np.full(20_000, d), np.random.default_rng(a + d))
                se = math.sqrt(d * p * (1 - p) / 20_000)
                self.assertLess(abs(drawn.mean() - d * p), 3 * se)

    def test_spec_scenarios_use_fixed_smoothed_probability(self):
        self.assertEqual(cb.smoothed_p(0, 100), 0.5 / 101)
        self.assertEqual(cb.smoothed_p(7, 7), 7.5 / 8)

    def test_non_count_fields_and_unresampled_entries_are_byte_identical(self):
        metadata, rows = edge_case()
        before = copy.deepcopy(rows)
        replicate, info = cb.resample(rows, np.random.default_rng(3))
        self.assertEqual(rows, before, "input rows were mutated")
        self.assertEqual(info["resampled_observations"], 3)
        changed = {r["mutation_id"] for r, o in zip(replicate, before) if r != o}
        self.assertLessEqual(changed, {"m0", "m1", "m2"})
        for new, old in zip(replicate, before):
            if new["mutation_id"] not in {"m0", "m1", "m2"}:
                self.assertEqual(json.dumps(new), json.dumps(old))
            else:
                self.assertEqual({k: v for k, v in new.items() if k not in ("alt_counts", "ref_counts")},
                                 {k: v for k, v in old.items() if k not in ("alt_counts", "ref_counts")})
                self.assertEqual(new["alt_counts"] + new["ref_counts"], new["depth"])
        c.validate_case(metadata, replicate)

    def test_missing_and_zero_depth_never_become_measured(self):
        _, rows = edge_case()
        for seed in range(20):
            replicate, _ = cb.resample(rows, np.random.default_rng(seed))
            by_id = {r["mutation_id"]: r for r in replicate}
            self.assertEqual(by_id["m4"]["status"], "missing")
            self.assertIsNone(by_id["m4"]["alt_counts"])
            self.assertEqual((by_id["m3"]["alt_counts"], by_id["m3"]["depth"]), (0, 0))


class BetaBinomialDrawTests(unittest.TestCase):
    def test_variance_matches_mean_icc_form(self):
        n, d = 200_000, 200
        for a, rho in ((40, 0.02), (100, 0.05), (10, 0.005)):
            with self.subTest(a=a, rho=rho):
                mu = (a + 0.5) / (d + 1)
                drawn = cb.draw(np.full(n, a), np.full(n, d), np.random.default_rng(11), rho=rho)
                expected = d * mu * (1 - mu) * (1 + (d - 1) * rho)
                self.assertLess(abs(drawn.mean() - d * mu), 4 * math.sqrt(expected / n))
                self.assertLess(abs(drawn.var() / expected - 1), 0.03)

    def test_floor_is_close_to_binomial(self):
        n, d, a = 200_000, 100, 30
        mu = (a + 0.5) / (d + 1)
        drawn = cb.draw(np.full(n, a), np.full(n, d), np.random.default_rng(5), rho=1e-4)
        binomial = d * mu * (1 - mu)
        self.assertLess(abs(drawn.var() / binomial - 1), 0.03)

    def test_rho_outside_clamp_is_refused(self):
        with self.assertRaisesRegex(ValueError, "clamp"):
            cb.draw([1], [10], np.random.default_rng(0), rho=0.5)

    def test_logpmf_normalises(self):
        d = 40
        total = np.exp(cb.betabinomial_logpmf(np.arange(d + 1.0), d, 0.3, 0.04)).sum()
        self.assertAlmostEqual(total, 1.0, places=10)


class DispersionEstimationTests(unittest.TestCase):
    def test_recovery_on_synthetic_beta_binomial_counts(self):
        for rho in (0.005, 0.02, 0.05):
            with self.subTest(rho=rho):
                (_, rows), partition = synthetic(rho)
                fit = cb.estimate_rho(rows, partition, input_policy="v2")
                self.assertEqual(fit["rho_source"], "case")
                self.assertEqual(fit["informative_pairs"], 16)
                self.assertLess(abs(fit["rho"] / rho - 1), 0.25, fit)

    def test_clamps_at_both_bounds(self):
        (_, rows), partition = synthetic(0.3, seed=3)
        high = cb.estimate_rho(rows, partition, input_policy="v2")["rho"]
        self.assertTrue(math.isclose(high, cb.RHO_CEILING, rel_tol=1e-4), high)
        rows = [{**r, "alt_counts": r["depth"] // 4, "ref_counts": r["depth"] - r["depth"] // 4}
                for r in rows]
        low = cb.estimate_rho(rows, partition, input_policy="v2")["rho"]
        self.assertTrue(math.isclose(low, cb.RHO_FLOOR, rel_tol=1e-4), low)

    def test_small_pairs_dropped_and_ineligible_rows_ignored(self):
        (_, rows), partition = synthetic(0.02, clusters=2, samples=2, per_pair=3)
        self.assertEqual(cb.estimate_rho(rows, partition, input_policy="v2")["informative_pairs"], 4)
        # One missing-purity row leaves its cluster-sample pair with two eligible mutations.
        rows = [dict(r) for r in rows]
        rows[0].update(purity=None, eligibility_reasons=["missing_purity"])
        fit = cb.estimate_rho(rows, partition, input_policy="v2")
        self.assertEqual((fit["informative_pairs"], fit["rho"], fit["rho_source"]), (2, None, None))
        partition_excluded = cb.estimate_rho(rows, partition, input_policy="v2", excluded={"k1v000": {}})
        self.assertEqual(partition_excluded["informative_pairs"], 0)

    def test_collection_median_and_floor_fallbacks(self):
        estimates = {"D1-a": {"rho": 0.01, "rho_source": "case"}, "D1-b": {"rho": 0.03, "rho_source": "case"},
                     "D1-c": {"rho": 0.02, "rho_source": "case"},
                     "D1-small": {"rho": None, "rho_source": None, "informative_pairs": 4},
                     "D2-small": {"rho": None, "rho_source": None, "informative_pairs": 0}}
        collections = {"D1-a": "D1:conipher", "D1-b": "D1:conipher", "D1-c": "D1:conipher",
                       "D1-small": "D1:conipher", "D2-small": "D2"}
        resolved = cb.apply_fallbacks(estimates, collections)
        self.assertEqual((resolved["D1-small"]["rho"], resolved["D1-small"]["rho_source"]), (0.02, "collection_median"))
        self.assertEqual(resolved["D1-small"]["informative_pairs"], 4)
        self.assertEqual((resolved["D2-small"]["rho"], resolved["D2-small"]["rho_source"]), (cb.RHO_FLOOR, "floor"))
        self.assertEqual(resolved["D1-a"], estimates["D1-a"])

    def test_fallback_end_to_end_with_fewer_than_five_pairs(self):
        (_, small), small_partition = synthetic(0.02, clusters=2, samples=2)
        (_, large), large_partition = synthetic(0.02)
        estimates = {"D1-small": cb.estimate_rho(small, small_partition, input_policy="v2"),
                     "D1-large": cb.estimate_rho(large, large_partition, input_policy="v2")}
        self.assertEqual(estimates["D1-small"]["informative_pairs"], 4)
        resolved = cb.apply_fallbacks(estimates, {k: "D1:conipher" for k in estimates})
        self.assertEqual(resolved["D1-small"]["rho"], resolved["D1-large"]["rho"])
        self.assertEqual(resolved["D1-small"]["rho_source"], "collection_median")

    def test_collection_names(self):
        self.assertEqual(cb.collection("D2-p2_wgs-p2"), "D2")
        self.assertEqual(cb.collection("D3-selected"), "D3")
        self.assertEqual(cb.collection("D1-x", "pearsim"), "D1:pearsim")
        with self.assertRaises(ValueError):
            cb.collection("D1-x")


class RhoReportTests(unittest.TestCase):
    def test_report_lists_diagnostics_and_hides_d3_identifiers(self):
        record = {"rho": 0.01, "rho_source": "case", "informative_pairs": 7, "eligible_observations": 90,
                  "input_policy": "v1"}
        text = cb.report_text({("D3-secret-patient", "estimated-pyclone-vi"): record,
                               ("D2-p2_wgs-p2", "estimated-pyclone-vi"): {**record, "input_policy": "v2"}})
        self.assertNotIn("D3-", text)
        self.assertIn("D3 (restricted case)", text)
        for column in ("Informative pairs", "ρ", "`rho_source`"):
            self.assertIn(column, text)

    def test_saved_report_carries_no_d3_identifier(self):
        path = Path(__file__).resolve().parents[1] / cb.REPORT
        if not path.is_file():
            self.skipTest("rho report not generated")
        text = path.read_text()
        self.assertNotRegex(text, r"\bD3-[A-Za-z0-9]")
        self.assertIn("`rho_source`", text)


class ReplicateTests(unittest.TestCase):
    def write_base(self, root):
        (metadata, rows), _ = synthetic(0.02, clusters=2, samples=2, per_pair=5)
        base = Path(root) / "data/canonical-v2/tiny"
        c.write_case(base, metadata, rows)
        return base

    def test_determinism_index_sensitivity_and_provenance(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            first = cb.write_replicate(self.write_base(one), cb.BINOMIAL, 3, root=one)
            second = cb.write_replicate(self.write_base(two), cb.BINOMIAL, 3, root=two)
            for name in ("metadata.json", "observations.jsonl"):
                self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())
            self.assertEqual(cb.write_replicate(Path(one) / "data/canonical-v2/tiny", cb.BINOMIAL, 3, root=one), first)
            other = cb.write_replicate(Path(one) / "data/canonical-v2/tiny", cb.BINOMIAL, 4, root=one)
            self.assertNotEqual((first / "observations.jsonl").read_bytes(), (other / "observations.jsonl").read_bytes())
            metadata, _ = c.read_case(first)
            record = metadata["count_resampling"]
            self.assertEqual(record["base_case_hashes"], cb.case_hashes(Path(one) / "data/canonical-v2/tiny"))
            self.assertEqual((record["resampler"], record["replicate"]), (cb.BINOMIAL, 3))
            self.assertEqual(record["seed"], cb.replicate_seed(cb.BINOMIAL, "tiny", 3))
            self.assertEqual(record["tool_seed"], cb.tool_seed("tiny", 3))
            self.assertIsNone(record["rho"])
            self.assertEqual(c.input_policy(metadata), "v2")
            self.assertEqual(first, cb.replicate_root(one, cb.BINOMIAL, "tiny", 3) / "data/canonical-v2/tiny")

    def test_beta_binomial_records_rho_and_mode(self):
        with tempfile.TemporaryDirectory() as root:
            base = self.write_base(root)
            with self.assertRaises(ValueError):
                cb.write_replicate(base, cb.BETABINOMIAL, 0, root=root)
            rho = {"rho": 0.02, "rho_source": "collection_median"}
            path = cb.write_replicate(base, cb.BETABINOMIAL, 0, root=root, rho=rho, mode="synthetic-oracle")
            self.assertIn("synthetic-oracle", path.parts)
            record = c.read_case(path)[0]["count_resampling"]
            self.assertEqual((record["rho"], record["rho_source"], record["preprocessing_mode"]),
                             (0.02, "collection_median", "synthetic-oracle"))

    def test_different_existing_bytes_are_refused(self):
        with tempfile.TemporaryDirectory() as root:
            base = self.write_base(root)
            path = cb.write_replicate(base, cb.BINOMIAL, 0, root=root)
            lines = (path / "observations.jsonl").read_text().splitlines(keepends=True)
            row = json.loads(lines[0])
            row["alt_counts"], row["ref_counts"] = row["depth"], 0
            (path / "observations.jsonl").write_text(json.dumps(row, separators=(",", ":")) + "\n" + "".join(lines[1:]))
            with self.assertRaisesRegex(ValueError, "different bytes"):
                cb.write_replicate(base, cb.BINOMIAL, 0, root=root)
            self.assertFalse(any(p.name.endswith(".staging") for p in path.parent.iterdir()))

    def test_seeds_disjoint_from_grid_calibration_and_qualification(self):
        import d1_grid
        root = Path(__file__).resolve().parents[1]
        reserved = d1_grid.reserved_seeds(root)
        generator = set(d1_grid.seed_table(reserved).values()) | reserved
        cases = [d.name for d in sorted((root / "data/canonical-v2").iterdir())] or ["tiny"]
        replicate = {cb.replicate_seed(r, case, b) for r in cb.RESAMPLERS for case in cases for b in range(200)}
        self.assertEqual(len(replicate), 2 * len(cases) * 200)
        self.assertFalse(replicate & generator)
        tools = {cb.tool_seed(case, b) for case in cases for b in range(200)}
        self.assertFalse(tools & reserved)
        self.assertNotEqual(cb.replicate_seed(cb.BINOMIAL, "tiny", 0), cb.replicate_seed(cb.BETABINOMIAL, "tiny", 0))


class ReplicateExportTests(unittest.TestCase):
    CASE = "D1-CONIPHER_No-Noise-LTXSIM001"

    def test_all_five_exports_run_unchanged_and_trace_to_one_replicate_hash(self):
        root = Path(__file__).resolve().parents[1]
        base = root / "data/canonical-v2" / self.CASE
        if not (base / "metadata.json").is_file():
            self.skipTest("archived qualification case not loaded")
        with tempfile.TemporaryDirectory() as temp:
            path = cb.write_replicate(base, cb.BINOMIAL, 0, root=temp)
            replicate = cb.replicate_root(temp, cb.BINOMIAL, self.CASE, 0)
            traced = cb.export_replicate(replicate, self.CASE, "synthetic-oracle", root=root)
            self.assertEqual(set(traced), set(cb.EXPORT_TOOLS))
            own = cb.case_hashes(path)
            self.assertNotEqual(own, cb.case_hashes(base))
            for tool, hashes in traced.items():
                self.assertEqual(hashes, own, tool)
            bundle = "data/derived-v2/{}/synthetic-oracle/bundle-1/data.tsv".format(self.CASE)
            self.assertNotEqual((replicate / bundle).read_bytes(), (root / bundle).read_bytes())


class DriverTests(unittest.TestCase):
    def base(self, root, case_id="tiny"):
        (metadata, rows), _ = synthetic(0.02, clusters=2, samples=2, per_pair=5)
        c.write_case(Path(root) / "data/canonical-v2" / case_id, metadata, rows)

    def test_unlisted_case_is_refused_before_any_replicate(self):
        import evaluation_panels
        with tempfile.TemporaryDirectory() as root:
            self.base(root)
            self.base(root, "unlisted")

            def require(case_id, *, panel=None, root=None):
                if case_id != "tiny":
                    raise ValueError(f"{case_id} is not in the locked {panel} panel")
            with mock.patch.object(evaluation_panels, "require", require):
                with self.assertRaisesRegex(ValueError, "not in the locked uncertainty panel"):
                    cb.drive(["tiny", "unlisted"], 2, [cb.BINOMIAL], ["a"], runners={"a": lambda **_: {}},
                             phase="main", panel="uncertainty", mode="synthetic-oracle", root=root,
                             prepare=lambda *_: None)
            self.assertFalse((Path(root) / cb.REPLICATES).exists())
            with self.assertRaisesRegex(ValueError, "no panel lock"):
                cb.drive(["tiny"], 1, [cb.BINOMIAL], ["a"], runners={"a": lambda **_: {}}, phase="main",
                         panel="uncertainty", mode="synthetic-oracle", root=root, prepare=lambda *_: None)
            self.assertFalse((Path(root) / cb.REPLICATES).exists())

    def test_forced_failures_are_retained_and_every_outcome_accounted(self):
        seen = []

        def ok(**job):
            seen.append((job["resampler"], job["replicate"], job["tool_seed"], job["replicate_root"]))
            return {"output": "x"}

        def broken(**job):
            raise RuntimeError("forced tool failure")
        with tempfile.TemporaryDirectory() as root:
            self.base(root)
            rho = {"tiny": {"rho": 0.01, "rho_source": "case"}}
            outcomes = cb.drive(["tiny"], 3, list(cb.RESAMPLERS), ["ok", "broken"],
                                runners={"ok": ok, "broken": broken}, phase="count-bootstrap-smoke",
                                mode="synthetic-oracle", root=root, rho_records=rho, prepare=lambda *_: None)
        self.assertEqual(len(outcomes), 2 * 3 * 2)
        failed = [o for o in outcomes if o["status"] == "run_failed"]
        self.assertEqual({o["method"] for o in failed}, {"broken"})
        self.assertEqual(len(failed), 6)
        self.assertTrue(all(o["message"] == "forced tool failure" for o in failed))
        # One tool seed per replicate, shared across methods and both resamplers.
        self.assertEqual({(b, s) for _, b, s, _ in seen}, {(b, cb.tool_seed("tiny", b)) for b in range(3)})
        for o in outcomes:
            self.assertNotIn("accuracy", json.dumps(o).lower())

    def test_preparation_failure_accounts_every_method(self):
        def fail(*_):
            raise RuntimeError("clustering failed")
        with tempfile.TemporaryDirectory() as root:
            self.base(root)
            outcomes = cb.drive(["tiny"], 2, [cb.BINOMIAL], ["a", "b"], runners={"a": None, "b": None},
                                phase="smoke", mode="synthetic-oracle", root=root, prepare=fail)
        self.assertEqual(len(outcomes), 4)
        self.assertTrue(all(o["status"] == "run_failed" and o["failure_stage"] == "replicate_preparation"
                            for o in outcomes))


class TruthIsolationTests(unittest.TestCase):
    def test_estimator_opens_no_truth_or_reference_path(self):
        (metadata, rows), partition = synthetic(0.02)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case_dir = root / "data/canonical-v2/tiny"
            c.write_case(case_dir, metadata, rows, {"true_clusters": {m: 0 for m in partition}})
            reference = root / "data/reference/tiny"
            reference.mkdir(parents=True)
            (reference / "pairs.tsv").write_text("truth\n")
            bundle = root / "data/derived-v2/tiny/synthetic-oracle/bundle-1"
            bundle.mkdir(parents=True)
            (bundle / "exclusions.json").write_text("{}\n")
            (bundle / "clusters.tsv").write_text("mutation_id\tcluster_id\n"
                                                 + "".join(f"{m}\t{k}\n" for m, k in partition.items()))
            opened = []
            real_open, real_io_open = builtins.open, io.open

            def spy(opener):
                def wrapped(file, *args, **kwargs):
                    opened.append(str(file))
                    return opener(file, *args, **kwargs)
                return wrapped
            with mock.patch("builtins.open", spy(real_open)), mock.patch("io.open", spy(real_io_open)):
                _, observations = c.read_case(case_dir)
                clusters, excluded = cb.shared_clusters("tiny", "synthetic-oracle", root=root)
                fit = cb.estimate_rho(observations, clusters, input_policy="v2", excluded=excluded)
            self.assertEqual(fit["rho_source"], "case")
            self.assertTrue(opened)
            for path in opened:
                self.assertNotIn("evaluation", path)
                self.assertNotIn("reference", path)
                self.assertNotIn("truth", path)


if __name__ == "__main__":
    unittest.main()
