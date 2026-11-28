# Tasks

## 1. Common Integer CN Projection

- [x] 1.1 Add an explicit `cn_policy` argument to `scripts/load_cases.py`, with values `nearest_integer` (primary) and `exclude_fractional` (the current behaviour). Under `nearest_integer`, project each allele with `floor(x + 0.5)`, reorder so major ≥ minor, and record `cn_projection` and the original strings in provenance. Write the policy label into metadata `field_provenance`. Verify with unit tests for:
  - 2.21/1.79 → 2/2;
  - a 0.5 tie;
  - a projected zero total that keeps `zero_total_cn`;
  - negative or non-numeric values that still fail;
  - integer-only cases whose observation bytes are unchanged.
- [x] 1.2 Add a regression test confirming that `exclude_fractional` reproduces the saved canonical observation hashes for CONIPHER-clean and CONIPHER_Noise LTXSIM001. Also add a per-case loader summary of projected-observation and projected-mutation counts. Verify that the test passes against the existing `data/canonical/` artifacts and that the summary counts equal the current `unsupported_cn` counts (456/182 and 874/374).
- [x] 1.3 Write the CN section of `docs/input_policy.md` and update `docs/canonical_schema.md` ("Fractional CN is never rounded" → explicit labelled projection). Include the measured cluster-depletion table from design.md Context. Verify that every number cites a saved artifact or a reproducible command.

## 2. Multiplicity-Aware Estimator and Exports

- [x] 2.1 Add `estimate_multiplicity` and `omega_multiplicity` to `scripts/derived_inputs.py` (design D2), leaving `estimate` and `omega` byte-identical. Verify with unit tests for:
  - hand-computed values for alt 236 / depth 697 / purity 0.28 / CN 3+1 / normal 2;
  - `m` bounded by `major_cn`;
  - zero alternate reads → `m = 1`, `ccf = 0`;
  - clipping of ω at 1;
  - the same five unsupported reasons as `estimate`;
  - byte-identical outputs when only evaluation fields are perturbed;
  - determinism.
- [x] 2.2 Extend the frequency-inputs artifact with an `estimator` label. Under `multiplicity_aware`, write `m` per mutation/sample, separate clipped-CCF and clipped-ω counts, and the count of mutations whose `m` differs across samples, all under the v2 derived root. Verify that a v1 regeneration is byte-identical to `data/derived/*/frequency-inputs/` and that the v2 artifact hashes its estimator input projection.
- [x] 2.3 Add a `--input-policy {v1,v2}` argument to the CONIPHER exporter (`MUT_COPY`, `CCF_OBS` = `CCF_PHYLO` from the selected estimator; projected `COPY_NUMBER_A/B`). Verify that v1 exports are byte-identical to the frozen artifacts and that a v2 fixture matches hand-computed columns.
- [x] 2.4 Add the same argument to `scripts/morris_adapter.py` (ω) and `scripts/fastbe_adapter.py` (cluster mean of `ccf`). Verify that v1 is byte-identical for both, that v2 ω and matrix cells match hand-computed fixtures, and that Pairtree and Orchard still share identical input bytes.
- [x] 2.5 Add the same argument to `scripts/phyclone_preprocess.py` (projected CN for PhyClone and PyClone-VI inputs; no multiplicity input). Verify that v1 is byte-identical and that, for one v2 case, every copy number in the PhyClone, CONIPHER, Morris and fastBE exports equals the same canonical projected value (cross-tool equality test).
- [x] 2.6 Make every runner and `canonical.py` pair-table writer read the artifact's policy labels and refuse a comparison that mixes labels. Verify with a unit test that a v1 partition combined with v2 tool inputs gives a policy-mismatch error.
- [x] 2.7 Write the estimator section of `docs/input_policy.md`, covering:
  - the formulas;
  - the per-sample `m` rationale;
  - the tool-by-tool consumption table;
  - the one-copy sensitivity and its correspondence with the archived convention.

  Verify that the documented formulas are exercised by the task 2.1 fixtures.

## 3. Input-Policy Panel, Requalification and Pilot Supersession

- [x] 3.1 Add `scripts/input_policy_panel.py` and write `manifests/input_policy_v2.json` (design D3). The manifest records:
  - the SHA-256 of all five frozen panels and the amendment panel;
  - the policy and its sensitivities;
  - a per case/mode change flag for canonical, partition and tool-input bytes, computed by dry-run export;
  - the requalification outcomes.

  Verify with unit tests that reject a changed frozen hash, an undeclared case or mode, or a D3 identifier, and that `check` passes.
- [x] 3.2 Build `data/canonical-v2/` and `data/derived-v2/`. Re-run PyClone-VI with the frozen bundle-1 settings only where eligible-mutation sets change, and rebuild oracle partitions from truth, including oracle truth-noise exclusion. Verify that:
  - every artifact hash matches the manifest;
  - `data/canonical/` and `data/derived/` file hashes are unchanged before and after;
  - CONIPHER_Noise LTXSIM001 has zero `unsupported_cn` exclusions.
- [x] 3.3 Execute and account for the PhyClone and CONIPHER requalification outcomes under the harmonized 900 s / 300 s caps with seed bundle 1. Verify that every outcome has validated artifacts or a classified retained failure, and that records are stored separately from the original and amendment records.
- [x] 3.4 Execute and account for the Pairtree, Orchard and fastBE requalification outcomes under the same caps. Verify as in 3.3. Also verify that Pairtree and Orchard consumed identical v2 Morris inputs.
- [x] 3.4a Fix the Pairtree v2 pair-table mass defect before resuming 3.4. Three outcomes are currently recorded as `preprocessing_failure: pair-table mass does not sum to one`:
  - No-Noise LTXSIM001 synthetic-oracle;
  - No-Noise LTXSIM001 clustervars-sensitivity;
  - Copy_Number_Error error_0.0 synthetic-oracle.

  Their native `prob` vectors are valid (the No-Noise oracle vector has 43 trees with fsum = 1 − 3e-16), so the defect is in the weighted path of `_pair_rows` / `write_pairs` in `scripts/canonical.py`, not in the tool. Reproduce it with a regression fixture taken from the saved `native.json`. Fix the root cause. Re-extract the three outcomes, keeping the failed records. Then resume `input_policy_panel.py run`. Verify that the fixture fails before the fix and passes after it, and that Orchard and the validated Pairtree pair tables are byte-identical after the fix.
- [x] 3.5 Implement report generation in `scripts/input_policy_panel.py` and write `reports/input_policy_amendment.md`. Report per case:
  - projected-CN counts;
  - retained mutations and number of retained truth clusters (input-level only);
  - clipped CCF/ω under v1 and v2;
  - `m > 1` and sample-inconsistent-`m` counts;
  - total, forced and inferred coverage for each tool;
  - statuses and emulated resources.

  Verify with a regeneration test, a check that no D3 identifier appears, and a check that no truth-based accuracy value appears.
- [x] 3.6 Add `--input-policy v2` to the `pilot` command of all five runners, refusing a start on an input-hash mismatch (design D4). Add a one-line supersession note under the open native task in each of the four active changes' `tasks.md`, without changing their checkboxes. Verify with unit tests for refusal on stale input with no execution record created, and with `openspec validate --strict` for all five changes.

## 4. Reference Relationships

- [x] 4.1 Implement `scripts/reference_pairs.py` for D1 truth trees (Pearsim, CONIPHER family, CN-error), writing `data/reference/<panel-id>/truth/pairs.tsv.gz` with universe-aligned keys, `state` and `undefined_reason` (`truth_noise`). Verify with hand-checked fixtures (a root with no mutations, a chain, a branch, a multi-mutation clone, a clone −1 mutation) and with a key-identity join against one saved method pair table.
- [x] 4.2 Document the FS-CRP loss semantics from `loss_dict.json` (`lost_at`, `snvs`), the genotype columns and the PhyClone publication in `docs/reference_semantics.md`, then implement the `mutation_loss` rule (design D5). Verify with fixtures where loss decides a pair (undefined) and where it does not (state kept), and report the undefined counts at loss levels 0.0, 0.1 and 0.2.
- [x] 4.3 Establish which HGSOC mutations and relationships are single-cell supported, using the Zenodo 15065504 README, `ground_truth/{tree.json,results.tsv}` and the McPherson et al. 2016 / PhyClone publication. Record the source of each rule in `docs/reference_semantics.md`.
  - **If no supported subset is identifiable:** record the `study_reference` label and the needed protocol §6 amendment instead.

  Verify that the document cites a file field or a publication section for every rule.
- [x] 4.4 Implement D2 reference tables, restricted per 4.3, with the `directed` / `co_occurrence_only` evidence labels and `not_in_reference` undefined pairs, keeping assay configurations paired within patient. Verify with a fixture and with per-patient counts of defined, directed and undefined pairs.
- [x] 4.5 Extend the leakage tests so that no exporter, clusterer or runner imports `reference_pairs` or opens `data/reference/`. Verify that the test fails on an injected import fixture and passes on the repository.

## 5. Evaluation Metrics

- [x] 5.1 Implement the join and stratification core in `scripts/evaluate.py`. It joins a method pair table with a reference table, verifies identical keys and policy labels, drops undefined references with counts, and splits all, forced and inferred strata. Verify with fixtures for key mismatch (error), policy mismatch (error) and stratum counts.
- [x] 5.2 Implement ancestral precision, recall and F1 (spec: expected-mass formula; empty-set rules). Verify with hand-computed fixtures covering 0/1 tables, fractional support, unresolved mass, `empty_both`, and null recall/precision flags.
- [x] 5.3 Implement the complete-case four-state Brier score with complete-case coverage and partial-unresolved counts, labelled native or resampling. Verify with hand-computed fixtures, including a 0.2-unresolved pair being excluded.
- [x] 5.4 Implement accuracy versus coverage at {0.50, 0.70, 0.90, 0.95} and ten-bin calibration, with tumour, mutation and pair retention, and real-data output labelled reference agreement. Verify against hand-computed threshold and bin fixtures.
- [x] 5.5 Implement within-tumour aggregation with equal tumour weights, the tumour-level percentile bootstrap (2,000 resamples, seed recorded), paired method differences on identical resamples, `not_reported` for fewer than five tumours, and per-patient D2 output. Verify with fixtures showing equal weights despite unequal pair counts and byte-identical repeat output.
- [x] 5.6 Write `docs/evaluation_metrics.md` mapping each metric to protocol §13. Cover:
  - the formulas;
  - the undefined and unresolved handling;
  - the strata;
  - the interval method.

  Verify that every formula has a cited fixture test.
- [x] 5.7 Smoke-run the scorer end-to-end on every validated v2 qualification outcome for all five tools (representative and native-support tables, D1 and D2), writing outputs only under `runs/evaluation-smoke/`. Add the report-guard test (design D7). Verify that the completion count equals the validated-outcome count, that `git check-ignore` covers the outputs, and that the guard test passes.

## 6. Integration

- [x] 6.1 Run:
  - `python3 -I -m unittest discover -s tests`;
  - all five panel checks, the amendment check and the input-policy check;
  - `openspec validate freeze-shared-input-policy-and-build-evaluation-core --strict`.

  Then update from measured evidence:
  - `README.md` (new commands);
  - `../stage_1_benchmarking_protocol.md`: the status line, §9.2 (labelled projection and multiplicity-aware primary with one-copy sensitivity), §13 (link to the metric doc), Phase 1 gate 5 (resolved, with a link to `reports/input_policy_amendment.md`) and §6 (if 4.3 found no supported subset).

  Verify that restricted data, reference tables and smoke outputs are absent from tracked and distributable paths. Archive only after the four earlier changes are archived.
