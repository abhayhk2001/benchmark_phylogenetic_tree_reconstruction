# Tasks

## 1. Source Contract and Panel

- [x] 1.1 Write `docs/pairtree_orchard_output_semantics.md` from the pinned sources and the example `.npz` outputs (`runs/pairtree-example/out/example.results.npz`, `runs/orchard-example/out/example1.orchard.npz`). Cover:
  - required `.ssm` and `.params.json` fields, the `s<int>` variant ordering (`pairtree/lib/common.py:18`), and garbage handling;
  - the parents-vector convention: node 0 is the artificial root, and cluster k maps to node k + 1;
  - whether either tool merges or splits supplied clusters;
  - Pairtree `compute_posterior` deduplication, sort order and `prob = softmax(log count + llh)` (`lib/tree_sampler.py:678`);
  - Orchard sorting by log-likelihood (the computed parsimony scores are unused), and `prob = softmax(llh)` (`lib/orchard/result/results.py:95–105`);
  - the README ordering inconsistency;
  - all CLI defaults, including host-dependent `-n`/`-i`/`--parallel`/`--tree-chains`;
  - RNG and parallel determinism;
  - the dependency on both active changes.

  Verify that every stated behavior cites a source file and line or an observed example field.
- [x] 1.2 Add `scripts/pairtree_orchard_panel.py` and write `manifests/pairtree_orchard_panel.json`, following the pattern of `scripts/conipher_panel.py`. The manifest holds:
  - the `phyclone_panel.json` SHA-256, the copied selections and strata, and the bundle-1 partition hashes;
  - Pairtree seeds 7001–7005 and Orchard seeds 8001–8005;
  - every declared setting;
  - 26 validation outcomes per tool, with noise-oracle as an expected `unsupported_input`;
  - the Pairtree pilot (2 cases × 5 bundles × chains {1, 4} × trees per chain {3000, 6000});
  - the Orchard pilot (2 cases × 5 bundles × beam {1, 10}, plus one same-seed repeat);
  - caps and budgets: validation 900 s / 300 s / 12 CPU-hours per tool; pilot 3,600 s / 600 s, 6 GiB, with 110 CPU-hours for Pairtree and 26 for Orchard.

  Verify with unit tests that reject a changed source hash, an undeclared case, mode, seed or setting, and a D3 identifier.

## 2. Shared Conversion

- [x] 2.1 Add `omega()` to `scripts/derived_inputs.py` and document it in `docs/canonical_schema.md`. Verify with:
  - hand fixtures: diploid, low purity, CN-altered, amplified, and `normal_cn ≠ 2`;
  - ω = VAF / MUT_COPY wherever both are defined;
  - equality with the ω in `phyclone_preprocess.sensitivity_inputs`;
  - the five unsupported reasons;
  - byte-identical repeat calls;
  - unchanged existing `frequency-inputs` artifact bytes.
- [x] 2.2 Implement the shared export in `scripts/morris_adapter.py` for all four preprocessing modes. It writes `inputs.ssm`, `inputs.params.json`, `id_mapping.tsv`, `exclusions.tsv` and a hashed `artifact.json` under `data/derived/<case>/<mode>/bundle-1/morris/`. Verify with unit tests for:
  - `s<int>` codes and sample codes for space- and `:`-containing IDs;
  - collisions and empty clusters;
  - selected-biopsy-only input;
  - oracle partition-only access, with noise-oracle giving `unsupported_input`;
  - `garbage: []`;
  - a report of agreement with the PhyClone and CONIPHER pre-run exclusion sets;
  - byte-identical PhyClone, CONIPHER and clustervars sensitivity exports.
- [x] 2.3 Add `weighted_pair_rows` to `scripts/canonical.py`, sharing a private state-classification helper with `pair_rows`. Verify with:
  - a hand-computed two-tree fixture covering all four states;
  - mass summing to one with excluded mutations;
  - rejection of a missing normalization label and of negative, NaN or non-normalized weights;
  - byte-identical re-runs of the existing PhyClone and CONIPHER pair and native tests.
- [x] 2.4 Add the archived-input cross-check to `scripts/morris_adapter.py`. Run it on CONIPHER-clean LTXSIM001, Pearsim K30/S10 first-8 and HGSOC p2 WGS, against `program_inputs/pairtree/{corrected_ssms.tsv, rem_garb_params_corrected.json}` and `program_inputs/orchard/{ssms.tsv, params.json}` (HGSOC's Pairtree archive uses `ssms.tsv` and `params.json`). Verify that the saved records:
  - label each raw-field comparison as a round-trip (naming the file the canonical field came from) or as independent;
  - report zero unexplained count or identity differences;
  - explain every ω difference by formula and every garbage difference as exclusion policy;
  - state where no archived input exists.

  The panel and settings must remain unchanged.

## 3. Execution and Native Outputs

- [x] 3.1 Implement `scripts/morris_extract.py`, run inside each image through `run_in_env.py`, to write JSON intermediates from an `.npz`: structures, counts, log-likelihoods, `prob`, plus Pairtree `accept_rate`, clusters and garbage. Verify on both official example outputs and on fixtures with a missing key, mismatched lengths and non-finite values.
- [x] 3.2 Implement `scripts/run_pairtree.py` through the wrapper. Pass every setting explicitly, allocate CPUs equal to chains, and record the seed, settings, resources and input hashes. Verify with unit tests that classify a non-zero exit with an `.npz` present, a missing `.npz` or key, a timeout, and refused reuse after an input-hash, setting or allocation mismatch. Also run a wrapped parity check on the official example.
- [x] 3.3 Implement `scripts/run_orchard.py` the same way, with explicit `-n/-i/-k/-e/-f/-x/-w/-s` and rejection of commands that lack `-n` or `-i`. Verify with the same unit tests plus a same-seed repeat on the official example, recording whether outputs are bit-identical.
- [x] 3.4 Implement the `.npz` → canonical mapping and pair export in `scripts/morris_adapter.py`. It covers cluster-to-node mapping, the Pairtree argmax-`prob` and Orchard argmax-llh representatives with index-0 and tie flags, and the weighted support tables with their normalization labels. Verify with hand-checked fixtures for:
  - all four states and a polyclonal root;
  - the best tree at a non-zero index;
  - argmax `prob` ≠ argmax llh for Pairtree;
  - an Orchard llh tie;
  - duplicate structures;
  - a cycle or unknown node giving `invalid_output`;
  - invalid weights giving `incomplete_uncertainty_extraction` while the representative is kept;
  - forced and inferred counts;
  - mass and coverage.

## 4. Qualification and Pilot

- [x] 4.1 Execute and account for all 26 Pairtree validation outcomes with seed bundle 1, within the validation caps and budget, storing restricted artifacts locally. Verify that:
  - every outcome has validated artifacts or a classified retained failure;
  - D2 is summarized as six configurations within three patients;
  - primary and model-violation strata stay separate;
  - no D3 identifier or derived table reaches a tracked path.
- [x] 4.2 Execute and account for all 26 Orchard validation outcomes under the same conditions and checks as 4.1, reusing the identical input artifact bytes, as shown by matching input hashes in both tools' execution records.
- [ ] 4.3 On native x86-64 Linux (`emulated: false`), execute and account for the 40 Pairtree pilot inference jobs and their extractions within the envelope. Report:
  - seed-to-seed representative identity and relationship variation, for forced and inferred pairs separately;
  - chain-count and trees-per-chain effects;
  - per-chain acceptance rates as diagnostics;
  - failures, runtime, allocated and measured CPU-hours, and peak memory.

  Recommend settings with limitations, or state why no recommendation can be made. Leave this task unchecked if only emulated evidence exists.
- [ ] 4.4 On native x86-64 Linux (`emulated: false`), execute and account for the 21 Orchard pilot inference jobs and their extractions within the envelope. Report:
  - seed-to-seed and same-seed representative identity and relationship variation (forced and inferred separately), and whether the configuration is effectively deterministic;
  - the beam-width effect and candidate-set size;
  - failures, runtime, allocated and measured CPU-hours, and peak memory.

  Recommend settings or state why none can be made. Leave this task unchecked if only emulated evidence exists.

  Run both native pilots with `--input-policy v2` after the input-policy panel is built and verified.
- [x] 4.5 Implement `scripts/pairtree_orchard_reports.py` and write `reports/pairtree_adapter_validation.md`, `reports/orchard_adapter_validation.md`, `reports/pairtree_pilot.md` and `reports/orchard_pilot.md`, each with a reproduction command. Verify with unit tests and a regeneration check that the reports:
  - regenerate exactly from the saved records;
  - keep native support, seed variation and future count-bootstrap stability separate;
  - disclose the one-copy ω assumption with per-case clipped counts, the common-eligibility exclusions, and the open native and full-benchmark gates (B = 100 and 20–30 tumours per cell provisional);
  - contain no D3 identifiers.

## 5. Integration

- [x] 5.1 Run `python3 -I -m unittest discover -s tests`, all three panel checks and `openspec validate validate-pairtree-orchard-adapters-and-pilot --strict`. Confirm that restricted data and derived D3 tables are absent from tracked and distributable paths. Update the README and the protocol status line from measured evidence, listing the one-copy estimator/multiplicity and fractional-CN eligibility decisions as open items for the settings freeze. Archive only after every task, including both native gates, is complete and after `validate-phyclone-adapters-and-pilot` and `validate-conipher-adapters-and-pilot` have been archived.

Execution note (2026-11-21): tasks 4.3 and 4.4 intentionally remain open at the user's request. Qualification is complete on emulation; the change stays active and no native settings/capacity recommendation is made.
