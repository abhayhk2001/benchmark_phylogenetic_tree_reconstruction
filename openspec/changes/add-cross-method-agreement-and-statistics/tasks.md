# Tasks

All groups run on this host using fixtures and qualification outputs. Main-phase numbers need the production runs. Each task has one deliverable and one verification.

## 1. Decisions

- [ ] 1.1 Record the user's decisions on τ (design D2) and the hypothesis list (design D4) in `manifests/analysis_plan.json`, with a decision date. Verify that the plan hash is recorded and `evaluate.py plan-check` passes.

## 2. Agreement

- [ ] 2.1 Implement per-method votes and agreement classes in `scripts/agreement.py`. Verify with hand-written fixtures covering 5/5, 4/5, 3/2, unresolved rows and ties.
- [ ] 2.2 Implement the stable-and-agreed set and refusal without τ. Verify with fixtures at support exactly τ and just below τ.
- [ ] 2.3 Implement `equal_method_stability`. Verify that a method with a large native ensemble gets weight 1/5.
- [ ] 2.4 Implement the D1 shared-error analysis per tumour. Verify against a hand-computed two-tumour fixture.
- [ ] 2.5 Score `method_agreement` as a support source through `evaluate.score_pairs`. Verify that its identity label is never `native` or `resampling`.

## 3. Statistics

- [ ] 3.1 Add `aggregate_stratified` with family-balanced weights and within-family bootstrap. Verify with a fixture of 60 and 30 tumours that each family gets weight 1/2.
- [ ] 3.2 Add `holm` and bootstrap p-values for paired differences. Verify the spec scenario values.
- [ ] 3.3 Add an `evaluate.py` report command that emits per-dataset, per-family and per-stratum tables before the aggregate. Verify that robustness strata never enter the primary aggregate.

## 4. Integration

- [ ] 4.1 Run agreement on the qualification outputs into an ignored smoke root. Verify that every case has a table for all five methods and that no number enters `reports/`.
- [ ] 4.2 Run the test suite and `openspec validate add-cross-method-agreement-and-statistics --strict`. Update `README.md` and `docs/evaluation_metrics.md`. Verify that the listed commands run.
