# Tasks

Groups 1–4 can run on this host using fixtures. Task 5.1 needs the emulated smoke outputs of `add-count-bootstrap-resampler` (its task 5.1). Task 5.2 needs that change's production runs. Each task has one deliverable and one verification.

## 1. Documentation of Decisions

- [x] 1.1 Write `docs/consensus_selection.md` covering design D1–D5, the five D2 reasons and the D3 reason, with decision date 2026-11-30. Verify that the three deferred alternatives (`unconditional`, `drop_above_0.5`, `weight_resolved`) and `conditional_resolved` appear.
- [x] 1.2 Update protocol §12.3 with the pool, score, tie-break, the flag-only validation and the deferred alternatives, linking the doc. Verify by grep inside §12.3.

## 2. Support Aggregation and Pool

- [x] 2.1 Implement resampling-support aggregation in `scripts/consensus.py` on top of `canonical.pair_rows`. Verify with the failed-replicate scenario fixture (0.75 / 0.25).
- [x] 2.2 Implement pool assembly from adapter outputs (replicate representatives, native candidates, original representative), with signature deduplication. Verify on fixture outputs for each of the five methods, including fastBE's singleton pool.

## 3. Score and Selection

- [x] 3.1 Build hand-computed fixtures under `tests/fixtures/consensus/` covering partial unresolved mass, fully unresolved pairs, pairs a tree leaves unresolved, and ties. Verify that the expected values are written by hand in the test, not computed by the code under test.
- [x] 3.2 Implement the conditional score and the tie-break. Verify that every fixture score and selection matches.

## 4. Fit Check and Output

- [x] 4.1 Implement the common sum-rule binomial fitter. Verify on toy trees with known optimal proportions, and that it is deterministic across runs.
- [x] 4.2 Implement the fit table, the pool-common set, `fit_flag` and the selection record. Verify that the flag never changes the selection, and that an empty common set gives `not_assessable`.
- [x] 4.3 Write the consensus single-tree pair table. Verify that `evaluate.score_pairs` accepts it with the same universe and denominator as the representative table.

## 5. Smoke and Production

- [ ] 5.1 Run aggregation and selection on the resampler's emulated smoke outputs. Verify that all five methods produce a selection record and that no accuracy is published.
- [ ] 5.2 Production selection on the locked uncertainty panel. Verify complete per-method, per-case accounting.
