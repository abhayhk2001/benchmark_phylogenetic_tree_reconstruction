# Tasks

Groups 1–4 run on this host. Group 5 production work needs the settings freeze and the native host. Each task has one deliverable and one verification.

## 1. Decisions

- [ ] 1.1 Record the user's decision on the D3 panel scope and strata (design D4) and on the subset sizes (design D1), with a decision date in `docs/biopsy_subsampling.md`. Verify that the protocol §7.4 and §15.1 text links the doc.

## 2. D3 Cohort

- [x] 2.1 Generalise `load_d3.R` and `load_d3.py` to all eligible tumours under input policy v2. Verify that the loader's eligible-tumour count equals the audit's 169 or that every difference is explained by a recorded reason.
- [x] 2.2 Record exclusion counts by reason in an aggregate-only report section. Verify with the report guard that no identifier appears.
- [x] 2.3 Add the `d3` panel to `evaluation_panels.py` with hashed keys and an ignored resolution file. Verify with unit tests that an unlisted tumour is refused and that the tracked manifest has no identifiers.
- [x] 2.4 Build `published_reference` pairs in `reference_pairs.py` (design D5). Verify on the selected tumour that every reference key-joins the universe and that unmapped mutations carry `not_in_published_tree`.
- [x] 2.5 Add `full_data_<method>` references and `reference_concordance` labelling in `evaluate.py`. Verify that no D3 score is labelled accuracy.

## 3. Subsets

- [x] 3.1 Implement `scripts/biopsy_subsets.py` with the manifest and seed rule (design D1). Verify the spec scenarios and seed disjointness.
- [x] 3.2 Implement the subset case writer with `absent_in_subset` (design D2). Verify on a D2 case that the universe is unchanged and that flagged mutations equal those unobserved in the retained samples.
- [x] 3.3 Implement the `common-cluster` and `available-data` modes (design D3) and extend the leakage test. Verify that available-data opens no full-data partition.
- [x] 3.4 Wire subset cases into the five runners and the panel lock. Verify with one test per runner that an unlisted subset is refused.

## 4. Smoke

- [x] 4.1 Single-biopsy smoke on one D2 case for all five tools (emulated). Verify that every outcome is validated, `unsupported_input` or a classified failure.
- [x] 4.2 Emulated subset smoke: one D2 patient, k = 2, both modes, 5 tools. Verify outcome accounting and that stability tables compute without publishing numbers.
- [x] 4.3 Implement the stability metric (design D6). Verify the spec scenario with a hand-written fixture.

## 5. Production (gated)

- [ ] 5.1 Full-data D3 runs for all five tools on the locked `d3` panel (native host, frozen settings). Verify full outcome accounting.
- [ ] 5.2 Subset runs for both modes on the locked subset manifest. Verify outcome accounting against tumours × subsets × methods × modes.
- [x] 5.3 Run the test suite and `openspec validate add-biopsy-subsampling-and-d3-cohort --strict`. Update `README.md` and the protocol §7 and §15 progress from measured evidence.
