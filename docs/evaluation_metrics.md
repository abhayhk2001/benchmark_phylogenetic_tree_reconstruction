# Mutation-pair evaluation

The scorer implements the outcomes in [protocol §13](../../stage_1_benchmarking_protocol.md#13-primary-evaluation-metrics). It reads a method pair table and a reference pair table in canonical mutation order. The tables must have identical keys, cover the fixed mutation universe, and share the reference metadata's input-policy label. Historical method tables with no policy column use `v1`.

Scores are computed for all pairs, pairs marked `cluster_forced` by the method's input partition, and the remaining inferred pairs. Reference-undefined pairs are counted by reason and excluded from scientific metrics. Method resolved coverage includes those pairs and equals the mean of `1 − unresolved` across every pair in the stratum. [Join and stratification fixture.](../tests/test_evaluate.py)

## Ancestral precision, recall and F1 (§13.1)

Each unordered row contributes two possible ordered ancestral relationships. `P` is the sum of both ancestral masses. `A` is the count of true directed ancestral relationships. `T` is the sum of predicted mass on the matching directed relationships. Precision is `T / P`, recall is `T / A`, and F1 is `2T / (P + A)`. Unresolved mass contributes zero to predicted mass and leaves true ancestors in the recall denominator.

A zero precision or recall denominator produces `null` and its corresponding undefined flag. If `P = A = 0`, F1 is 1 and `empty_both` is true. The aggregate excludes strata with zero direction-evaluable pairs. Co-occurrence-only reference pairs are excluded from the directional totals. The confusion summary counts each reference relationship and corresponding winning prediction, including unresolved predictions. [Expected-mass and empty-set fixtures.](../tests/test_evaluate.py)

## Four-state Brier score (§13.2)

For each complete D1 pair, compare the four biological support values `pₖ` to the one-hot reference `yₖ` and sum `(pₖ − yₖ)²` across the four states. The case score averages these sums over defined pairs with zero unresolved mass. Complete-case coverage uses all defined pairs as its denominator. Partially unresolved pairs have unresolved mass strictly between 0 and 1 and are counted separately. The scorer uses the original support masses.

Native-support and resampling-support scores carry their support source and original normalization label. The native source includes CONIPHER's unique alternative set. Representative and D2 tables report the completeness diagnostics with null Brier values. [Complete-case and D2 fixtures.](../tests/test_evaluate.py)

## Accuracy, coverage and retention (§13.3)

At each threshold of 0.50, 0.70, 0.90 and 0.95, supported pairs have a maximum biological support at least as large as the threshold. Coverage divides the count of supported pairs by the count of defined pairs. Accuracy divides supported pairs with a correct winning state by all supported pairs. Ties use canonical state order. A completely unresolved row has no winner. A tumour contributes to accuracy when it has at least one supported pair.

At each threshold, pair retention equals coverage. Mutation retention divides the number of distinct mutations in at least one supported pair by the number of distinct mutations in defined pairs in that stratum. The summary also reports retention before thresholding. A pair is retained when its `unresolved_excluded` mass is less than 1, and a mutation is retained when it occurs in at least one retained pair. These counts use the defined-reference subset and describe mutations visible in a pair. [Threshold, undefined and retention fixtures.](../tests/test_evaluate.py)

For D2, accuracy is labelled reference agreement. When evidence is co-occurrence-only, the first three state masses are summed into `same_lineage` and compared against `separate_branches`. Thresholds then apply to the larger of those two masses. A `study_reference` table measures concordance with the archived topology, with the evidence limitation recorded in the reference metadata. [Co-occurrence and patient-group fixtures.](../tests/test_evaluate.py)

## Calibration and uncertainty (§13.4)

The ten bins span support 0 to 1 in intervals of width 0.1. Bins include their lower endpoint, with 1 included in the last bin. Each bin gives pair count, mean support and the proportion of correct winning predictions. A fully unresolved pair contributes a support of 0 and no correct prediction. D2 names the analogous output `reference_agreement_bins`. [Support-bin fixture.](../tests/test_evaluate.py)

Compute rates within each tumour and average the defined rates across independent tumours with equal weights. Each 95% percentile interval uses 2,000 draws of whole tumours with replacement. Use the `evaluation_bootstrap` seed in the input-policy manifest. A draw averages the observed rates of its selected tumours, skipping null rates and discarding draws with no defined rate. Fewer than five tumours with a defined rate gives `interval: not_reported`. Paired differences subtract the two rates within each shared tumour before bootstrapping, which uses exactly the same resampled tumour for both methods. D2 reports each assay configuration within its patient. [Aggregation and pairing fixtures.](../tests/test_evaluate.py)

## Local qualification smoke test

Run `python3 -I scripts/evaluate.py smoke-panel` to score the validated outcomes currently recorded in the v2 panel. The command builds missing references, reuses completed records with matching input hashes, and prints expected, recorded, validated and completed outcome counts. To score one outcome, pass its result directory and reference table explicitly.

```shell
python3 -I scripts/evaluate.py smoke \
  --outcome runs/<validated-v2-run-id> \
  --reference data/reference/<case-id>/<reference-id>/pairs.tsv.gz
```

Each successful smoke run writes one local JSON record under `runs/evaluation-smoke/`, with the method's representative table and available native-support table scored separately. Completion counts can be reported. Numeric qualification results stay in the ignored smoke directory. [Smoke fixture.](../tests/test_evaluate.py) [Report guard.](../tests/test_qualification_metric_guard.py)

## Cross-method agreement and reporting

Each method casts one vote for its winning biological state when unresolved mass is below 0.50. Ties use canonical state order. The agreement table reports the number of voting methods and counts by state. Two or three unanimous votes enter `insufficient_votes`. Agreement fractions carry the `method_agreement` identity and can be used for accuracy–coverage scoring.

```shell
python3 -I scripts/agreement.py smoke --case D1-CONIPHER_No-Noise-LTXSIM001 --mode synthetic-oracle
```

The report command accepts JSON Lines records with `method` and `score` fields, where `score` is a result of `score_pairs`. It reads case metadata to label each dataset, family, and stratum. The D1 primary aggregate gives the two generator families equal weight and bootstraps tumours within families. Model-violation strata appear in separate tables. Main-phase reports require `manifests/analysis_plan.json` with the recorded decisions and lock hash.

```shell
python3 -I scripts/evaluate.py report --phase qualification --scores "$scores" --output runs/qualification-report.json
```

## Secondary metrics and robustness

The secondary metrics refit each representative against the same eligible original read counts under one sum-rule binomial model. D1 diagnostics compare cellular prevalence, clustering, and outlier calls with evaluation-only truth. Frequency-compatibility output measures sum-rule violation mass as a diagnostic. Seed stability summarises the representative trees from original-input seed bundles.

```shell
python3 -I scripts/execution_summary.py
```

The execution summary counts all recorded outcomes and groups observed runtime, CPU-hours, and peak RSS by tool, dataset, stratum, and phase. Native sizing includes only native records (`"emulated": false`, from the cluster).

`recommended-workflow` uses integrated PyClone 0.13.1 for CONIPHER, PyClone-VI
for PhyClone, and `clustervars` for Pairtree and Orchard. fastBE receives the
shared PyClone-VI partition. Each method exports pairs in the same canonical
mutation universe. [Pinned upstream tools](../envs/pins.json)

```sh
python3 -I scripts/recommended_workflow.py --case D1-CONIPHER_No-Noise-LTXSIM001
python3 -I scripts/benchmark.py plan --panel uncertainty --mode estimated-pyclone-vi --experiment effort
python3 -I scripts/benchmark.py plan --panel uncertainty --mode estimated-pyclone-vi --experiment budget
```

Both plans read the recorded levels and subset from `manifests/robustness_plan.json`.
Effort scales PhyClone burn-in and iterations, Pairtree trees per chain, Orchard
beam width, and CONIPHER's alternative search limit. Budget levels cap inference
wall time at the allotted CPU seconds divided by the allocated cores, within the
native safety cap. Extraction has its own measured resource record. fastBE
contributes one baseline per comparison.

The CONIPHER no-noise smoke under Mac emulation (to be redone on the cluster) validated PhyClone, Pairtree, Orchard, and
fastBE. CONIPHER reached the 900-second cap during integrated PyClone clustering.
An isolated retry used the same inference settings and seed with a 3,600-second
cap. It validated CONIPHER's inference and extraction, and its integrated
partition hash matched the execution receipt. Both ledgers are under
`runs/recommended-workflow/`.
