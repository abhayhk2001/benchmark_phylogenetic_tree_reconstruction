# Tasks

## 1. Source Contract and Panel

- [x] 1.1 Write `docs/conipher_output_semantics.md` from the pinned source and the example RDS (`runs/conipher-example/out/CRUKTOY001.tree.RDS`). Cover:
  - required and coerced input columns, and which ones are actually consumed;
  - prefix and mutation-key constraints, and `data.frame` name mangling;
  - the RDS fields used: `default_tree`, `alt_trees`, `trunk`, `edgelength`, `ccf_table_pyclone_clean`, `merged_clusters`, `cpn_removed_clusters`, `parameters`;
  - edge orientation and trunk semantics, and whether `alt_trees[[1]]` equals `default_tree`;
  - native alternative deduplication and the `n_clusters_to_move` bound;
  - the `treeTable.tsv` gsub hazard and RDS-before-plot ordering;
  - RNG consumers and the native cluster-CI bootstrap;
  - the stale R 4.1.3 Dockerfile comment;
  - the dependency on the active `validate-phyclone-adapters-and-pilot` change.

  Verify that every stated behavior cites a source file and line or an observed example RDS field.
- [x] 1.2 Add `scripts/conipher_panel.py` and write `manifests/conipher_panel.json`. The manifest holds:
  - the `phyclone_panel.json` SHA-256 and the copied case/sample selections and strata;
  - the bundle-1 partition artifact hashes and CONIPHER R seeds 6001–6005;
  - the declared settings and both execution paths;
  - the 26 validation outcomes;
  - the pilot variants (2 cases × 5 bundles × `n_clusters_to_move` {5, 10}, plus one same-seed repeat);
  - caps and budgets: validation 900 s / 300 s / 8 CPU-hours; pilot 3,600 s / 600 s / 26 CPU-hours, 1 CPU, 6 GiB.

  Verify with unit tests that reject a changed source-panel hash, an undeclared case or mode, a changed seed, and a D3 identifier.

## 2. Observation-Derived Conversion

- [x] 2.1 Implement `scripts/derived_inputs.py` (`MUT_COPY`; `CCF_OBS = min(1, MUT_COPY)`; unsupported-observation reasons; per-case clipped counts), stored as a separate hashed derived artifact, and document it in `docs/canonical_schema.md`. Verify with:
  - hand-calculated fixtures (diploid, low purity, CN-altered, amplified/clipped, alt = 0, high depth);
  - agreement with the pinned R `get.mut.mult` on the same fixtures, run through the wrapper;
  - missing, zero-depth, missing-purity, fractional-CN, and zero-total-CN exclusions;
  - byte-identical repeat output;
  - evaluation and archived `MUT_COPY`/`CCF` perturbation tests;
  - unchanged PhyClone and clusterer export bytes.
- [x] 2.2 Implement CONIPHER export in `scripts/conipher_adapter.py` for all four preprocessing modes. It writes the input table, `id_mapping.tsv`, the pre-run exclusions against the universe, and mode labels and hashes. Verify with:
  - unit tests for space- and `:`-containing IDs, null alleles (placeholder), key collisions, prefix mismatch, and selected-biopsy-only input;
  - oracle partition-only access, with the noise-oracle case giving `unsupported_input`;
  - a report of the agreement with PhyClone's pre-run exclusion set;
  - a wrapped invariance run showing that changing `ACF`, `PLOIDY`, or `COPY_NUMBER_A/B` alone leaves the native trees and assignments unchanged.
- [x] 2.3 Cross-check CONIPHER-clean LTXSIM001, Pearsim K30/S10 first-8, and HGSOC p2 WGS exports against the archived `program_inputs/conipher` files. Verify that the saved cross-check records:
  - label each raw-field comparison as a round-trip or as independent;
  - report zero unexplained raw-field or identity differences;
  - explain every derived-field difference by the declared estimator;
  - state that no FS-CRP archived input exists.

  The panel and settings must remain unchanged.

## 3. Execution and Native Outputs

- [x] 3.1 Implement `scripts/run_conipher.py` (the primary `conipher_treebuilding` path and the exported `treebuilding_preprocess` + `treebuilding_run` effort path) and `scripts/conipher_extract.R`, both run through `run_in_env.py`. Record seeds, R version and `RNGkind()`, settings, path, and resources. Verify with:
  - unit tests classifying a non-zero exit with an RDS present, a missing RDS or field, the native "too few mutations" stop, a timeout, and refused reuse after an input-hash, setting, or allocation mismatch;
  - a wrapped run on the official example showing that the direct path at `n_clusters_to_move=5` reproduces the primary path's trees, assignments, and merges at the same seed.
- [x] 3.2 Implement the final mapping from `ccf_table_pyclone_clean`, cross-checked against merges, removals, and default-tree nodes. Export the default-tree pair table (with a synthetic root above the trunk) and the unweighted unique-alternative pair table. Add an optional `normalization` keyword to `canonical.pair_rows`, defaulting to `unconditional_sample_counts`. Verify with hand-checked fixtures:
  - all four states, and trunk mutations ancestral to every other retained mutation;
  - a single cluster, chained merges, and the overlapping labels `1` and `10`;
  - copy-number-removed and small-cluster mutations unresolved `excluded`;
  - a duplicate alternative counted once;
  - an unparseable alternative giving `incomplete_uncertainty_extraction` while the representative is kept;
  - the default tree chosen over a better-scored alternative;
  - forced, inferred, and merge-induced counts;
  - mass and coverage.

  Re-run the existing PhyClone pair and native tests and confirm that they pass unchanged.

## 4. Qualification and Pilot

- [x] 4.1 Execute and account for all 26 declared validation outcomes with seed bundle 1, within the validation caps and budget. Store restricted artifacts locally. Verify that:
  - every outcome has validated artifacts or a classified retained failure;
  - copy-number cluster removals are reported per stratum, with synthetic-chromosome strata labelled;
  - D2 is summarized as six configurations within three patients;
  - primary and model-violation strata stay separate;
  - no D3 identifier or derived table reaches a tracked path.
- [ ] 4.2 On native x86-64 Linux (`emulated: false`), execute and account for the 21 declared pilot inference jobs and their extraction jobs within the envelope. Report:
  - seed-to-seed default-tree identity and relationship variation (forced and inferred separately);
  - same-seed reproducibility, and whether the configuration is effectively deterministic;
  - alternative-set size and overlap;
  - the increased-effort effect and whether the restriction warning fired;
  - merges and removals, failures, runtime, allocated and measured CPU-hours, and peak memory.

  Recommend CONIPHER settings with limitations, or state why no recommendation can be made. Leave this task unchecked if only emulated evidence exists or no defensible assessment can be made.

  Run the native pilot with `--input-policy v2` after the input-policy panel is built and verified.
- [x] 4.3 Write aggregate `reports/conipher_adapter_validation.md` and `reports/conipher_pilot.md`, each with a reproduction command. Verify that both:
  - regenerate exactly from the saved records;
  - keep alternative-tree support, seed variation, and future count-bootstrap stability separate;
  - disclose the common-eligibility exclusions, the one-copy CCF assumption and clipped counts, the D3 reference circularity, and the open native and full-benchmark gates (B = 100 and 20–30 tumours per cell provisional);
  - contain no D3 identifiers.

## 5. Integration

- [x] 5.1 Run `python3 -I -m unittest discover -s tests` (all existing and new tests), the PhyClone and CONIPHER manifest and source-hash checks, and `openspec validate validate-conipher-adapters-and-pilot --strict`. Confirm that restricted data and derived D3 tables are absent from tracked and distributable paths, and update the README and protocol progress using measured evidence only. Archive only after every task, including the native gate, is complete and after `validate-phyclone-adapters-and-pilot` has been archived.
  - Verified 2026-12-04: the suite ran 418 tests with one skip for the pending fresh-grid report. Manifest, source-hash, strict OpenSpec and release index checks passed. The v2 CONIPHER pilot verified its inputs in a D1/D2-only checkout and stopped at the native-host check. The saved primary/direct parity receipt passed verification.
