import copy
import json
from pathlib import Path
import tempfile
import unittest

import test_evaluate

import agreement
import analysis_report
import evaluate
from bootstrap_execution import digest


ANCESTOR = ((1.0, 0.0, 0.0, 0.0), 0, 0, False)
SEPARATE = ((0.0, 0.0, 0.0, 1.0), 0, 0, False)
ABSTAIN = ((0.4, 0.0, 0.0, 0.0), 0.6, 0.0, False)


def methods(*predictions):
    return dict(zip(agreement.METHODS, predictions, strict=True))


class AgreementTests(unittest.TestCase):
    def test_vote_classes_and_canonical_ties(self):
        for predictions, label, count in (
            ((ANCESTOR,) * 5, "all_five", 5),
            ((ANCESTOR,) * 4 + (SEPARATE,), "four_of_five", 5),
            ((ANCESTOR,) * 3 + (SEPARATE,) * 2, "discordant", 5),
            ((SEPARATE,) * 3 + (ABSTAIN,) * 2, "insufficient_votes", 3),
            ((ANCESTOR,) + (ABSTAIN,) * 4, "insufficient_votes", 1),
        ):
            with self.subTest(label=label, count=count):
                record = agreement.vote(methods(*predictions))
                self.assertEqual((record["agreement_class"], record["methods_resolved"]), (label, count))
        record = agreement.vote(methods(((0.5, 0.5, 0, 0), 0, 0, False), *((ANCESTOR,) * 4)))
        self.assertEqual(record["agreed_state"], "a_ancestor_b")
        self.assertEqual(record["vote_counts"]["a_ancestor_b"], 5)

    def test_stable_and_agreed_threshold_is_inclusive(self):
        result = agreement.vote(methods(*((ANCESTOR,) * 4 + (SEPARATE,))))
        exact = ((0.90, 0, 0, 0), 0.10, 0, False)
        below = ((0.8999, 0, 0, 0), 0.1001, 0, False)
        support = methods(*((exact,) * 4 + (SEPARATE,)))
        self.assertTrue(agreement.stable_and_agreed(result, support, tau=0.90))
        support[agreement.METHODS[0]] = below
        self.assertFalse(agreement.stable_and_agreed(result, support, tau=0.90))
        with self.assertRaisesRegex(ValueError, "threshold"):
            agreement.stable_and_agreed(result, support, tau=None)

    def test_equal_method_weight(self):
        # These are normalized per-method masses, independently of native ensemble sizes.
        summary = agreement.equal_method_stability(methods(ANCESTOR, *((SEPARATE,) * 4)))
        self.assertEqual(summary["a_ancestor_b"], 0.2)
        self.assertEqual(summary["separate_branches"], 0.8)
        self.assertEqual(summary["identity"], "equal_method_stability")

    def test_tables_and_shared_error_by_tumour(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            reference = root / "reference.tsv.gz"
            test_evaluate.write_tsv(reference, evaluate.REFERENCE_FIELDS,
                      [("a", "b", "a_ancestor_b", "", ""), ("a", "c", "same_clone", "", "")])
            reference.with_name("metadata.json").write_text(json.dumps({
                "dataset": "D1", "reference_kind": "truth", "input_policy": "v2",
                "case_id": "tiny", "tumour_id": "t", "mutation_count": None}))
            records = []
            for index in range(2):
                tables = {}
                for tool_index, tool in enumerate(agreement.METHODS):
                    path = root / f"{tool}-{index}.tsv.gz"
                    tables[tool] = path
                    first = SEPARATE if tool_index < 4 or index == 1 else ANCESTOR
                    second = SEPARATE if index == 1 else ((0, 0, 1, 0), 0, 0, True)
                    test_evaluate.write_tsv(path, evaluate.METHOD_FIELDS,
                              [("a", partner, *row[0], row[1], row[2], str(row[3]), f"{tool}-{index}",
                                "synthetic-oracle", "representative", "unit", "v2")
                               for partner, row in (("b", first), ("c", second))])
                table = agreement.write_table(tables, kind="representative", policy="v2",
                                              mode="synthetic-oracle", output=root / str(index), run_id="fixture")
                scores = evaluate.score_pairs(table, reference)
                self.assertEqual(scores["support_source"], "method_agreement")
                self.assertIsNone(scores["strata"]["all"]["brier"]["value"])
                records.append({"tumour_id": str(index), "family": "pearsim", "stratum": "clean",
                                "counts": agreement.shared_errors(table, reference)})
        self.assertEqual(records[0]["counts"]["four_method_shared_errors"], 1)
        self.assertEqual(records[1]["counts"]["five_method_shared_errors"], 2)
        aggregate = agreement.aggregate_shared_errors(records, seed=15)["pearsim"]["clean"]["strata"]
        self.assertEqual(aggregate["four_method_shared_errors"]["mean"], 0.5)
        self.assertEqual(aggregate["five_method_shared_errors"]["mean"], 1.0)


class StratifiedStatisticsTests(unittest.TestCase):
    def fixture_score(self):
        fixture = test_evaluate.EvaluationTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.fixture([("a_ancestor_b", (1, 0, 0, 0), 0, 0, False, "", "")] * 3)
        return fixture.score()

    def test_family_means_have_equal_weight_despite_different_sizes(self):
        example = self.fixture_score()
        cases = []
        for family, size, coverage in (("pearsim", 60, 1.0), ("conipher", 30, 0.0)):
            for index in range(size):
                tumour = f"{family}-{index}"
                score = {**copy.deepcopy(example), "family": family, "family_type": "primary-clean",
                         "tumour_id": tumour, "case_id": tumour}
                score["strata"]["all"]["method_resolved_coverage"] = coverage
                cases.append(score)
        cases.append({**copy.deepcopy(cases[0]), "family_type": "model-violation"})
        result = evaluate.aggregate_stratified(cases, family_weights={"pearsim": 0.5, "conipher": 0.5},
                                               seed=19, resamples=20)
        self.assertEqual(result["tumours_by_family"], {"pearsim": 60, "conipher": 30})
        self.assertEqual(result["strata"]["all"]["method_resolved_coverage"]["mean"], 0.5)
        self.assertEqual(result["strata"]["all"]["method_resolved_coverage"]["interval"], [0.5, 0.5])

    def test_holm_and_paired_bootstrap_tails(self):
        self.assertEqual(evaluate.holm([0.04, 0.01, 0.02]), [0.04, 0.03, 0.04])
        self.assertEqual(evaluate.bootstrap_p_value([0.5] * 5, seed=17, resamples=20), 0.0)
        self.assertEqual(evaluate.bootstrap_p_value([-0.5] * 5, seed=17, resamples=20), 0.0)
        self.assertEqual(evaluate.bootstrap_p_value([0.0] * 5, seed=17, resamples=20), 1.0)

    def test_report_excludes_robustness_and_rejects_edited_plan(self):
        plan = {"schema_version": 1, "decision_date": "2026-12-03", "tau": 0.90,
                "family_weights": analysis_report.WEIGHTS.copy(), "alpha": 0.05, "hypotheses": []}
        plan["plan_sha256"] = digest(plan)
        self.assertEqual(analysis_report.check(plan), plan)
        altered = {**plan, "tau": 0.95}
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            analysis_report.check(altered)
        score = self.fixture_score()
        cases = [{**score, "case_id": family, "tumour_id": family, "method": "pairtree", "family": family,
                  "stratum": "anchor", "family_type": "primary-clean"} for family in analysis_report.WEIGHTS]
        cases.append({**cases[0], "case_id": "loss", "tumour_id": "loss", "stratum": "FS-CRP_Loss",
                      "family": "fs-crp", "family_type": "model-violation"})
        result = analysis_report.report(cases, family_weights=analysis_report.WEIGHTS, seed=9, resamples=10, plan=plan)
        self.assertEqual(list(result)[:4], ["by_dataset", "by_family", "by_stratum", "primary"])
        self.assertEqual(result["by_dataset"][0]["scores"]["tumours"], 2)
        loss, = (line for line in result["by_stratum"] if line["stratum"] == "FS-CRP_Loss")
        self.assertEqual(loss["generator_origin"], "PhyClone-originated")
        self.assertEqual(result["primary"][0]["scores"]["tumours_by_family"], {"pearsim": 1, "conipher": 1})
