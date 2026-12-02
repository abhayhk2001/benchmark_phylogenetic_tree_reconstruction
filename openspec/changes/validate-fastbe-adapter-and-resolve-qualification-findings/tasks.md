# Tasks

## 1. Source Contract, Panel, and Licence Gate

- [x] 1.1 Write `docs/fastbe_output_semantics.md` from the pinned source (`envs/src/fastBE`, `c4613f0`) and the official example outputs (`runs/fastbe-example/out/`). Cover:
  - the input matrix format (whitespace, header, orientation);
  - the `-f` root column semantics, and the root value and frequency scale the regression expects;
  - every CLI default, including `-t`;
  - how values above 1 or rows that violate the sum condition are handled;
  - the output adjacency-list and JSON fields;
  - RNG and thread determinism;
  - the archived `dummy_root = 0.0` VAF-scale convention.

  Record the resolved root and scale decision (design: Frequency scale and root column). Verify that every stated behaviour cites a source file and line or an observed example field.
- [x] 1.2 Add `scripts/fastbe_panel.py` and write `manifests/fastbe_panel.json`, following `scripts/pairtree_orchard_panel.py`. The manifest holds:
  - the `phyclone_panel.json` SHA-256 and the copied selections, strata and bundle-1 partition hashes;
  - the frozen root and scale decision from 1.1;
  - every declared setting;
  - 26 validation outcomes, with noise-oracle as an expected `unsupported_input`;
  - the pilot (2 cases × threads {1, 4} × 3 repeats);
  - caps of 900 s / 300 s for validation and 3,600 s / 6 GiB for the pilot, with budgets of 4 and 30 CPU-hours.

  Verify with unit tests that reject a changed source hash, an undeclared case, mode or setting, and a D3 identifier.
- [x] 1.3 Request licence confirmation from the fastBE and pearsim maintainers through an upstream issue or by email. Record the request date, channel and response in `manifests/sources.json` and the foundation status output. Until a licence is confirmed, verify that `build_images.sh` still marks both images local-only and that no fastBE- or pearsim-derived artifact sits in a distributable path. Requested 2026-11-21 through the upstream issues. **Decision 2026-11-30:** confirmation is deferred to the user, who follows up out of band and reports back. It is not an open gate for this change or the benchmark. Redistribution stays blocked (`redistributable: false`, local-only images) until written confirmation is recorded in `manifests/sources.json`.

## 2. fastBE Conversion and Execution

- [x] 2.1 Implement `cluster_frequency_matrix` and the export in `scripts/fastbe_adapter.py`. It writes `matrix.txt`, `id_mapping.tsv`, `exclusions.tsv` and a hashed `artifact.json` under `data/derived/<case>/<mode>/bundle-1/fastbe/`. Verify with unit tests for:
  - hand-computed means, including clipped members;
  - the root column at index 0 with the declared value;
  - clusters emptied by exclusion being dropped and recorded;
  - `major_cn == 0` and missing-sample exclusions, with agreement against the PhyClone, CONIPHER and Pairtree/Orchard exclusion sets;
  - selected-biopsy-only input;
  - oracle partition-only access;
  - byte-identical repeat calls;
  - byte-identical existing PhyClone, CONIPHER, Morris and frequency-input artifacts.
- [x] 2.2 Add the archived-input cross-check against `program_inputs/fastBE/{frequency_table.tsv, fastbe_input_mtx.txt}` for Pearsim K30/S10 run1 (first-8), CONIPHER-clean LTXSIM001, and HGSOC p2 WGS. Verify that the saved records:
  - report zero unexplained sample, cluster-identity or root-index differences;
  - explain every frequency difference by formula (measured archived pooled VAF `sum(alt)/sum(depth)` versus declared unweighted CCF mean, including archive/fresh membership differences), with the operands recorded;
  - label each comparison as a round-trip or independent, as in the Morris cross-check.

  The panel and settings must remain unchanged.
- [x] 2.3 Implement `scripts/run_fastbe.py` through `run_in_env.py`, passing `-t`, `-f 0` and `-o` explicitly and recording settings, resources and input hashes. Verify with unit tests that classify:
  - a non-zero exit with outputs present;
  - a missing tree or JSON file;
  - a timeout;
  - refused reuse after an input-hash, setting or allocation mismatch.

  Also run a wrapped parity check on the official example.
- [x] 2.4 Implement the adjacency-list → canonical mapping and the pair export with normalization `fastbe_singleton_best_fit`. Verify with hand-checked fixtures for:
  - all four states;
  - the root at column 0 carrying no mutations;
  - a dropped cluster;
  - a cycle, duplicate edge or unknown node giving `invalid_output`;
  - forced and inferred counts;
  - mass and coverage;
  - no native-support table being written.

## 3. Qualification-Finding Fixes

- [x] 3.1 Diagnose the 0.0000 inferred coverage on the CONIPHER_Noise estimated-mode outcomes by recomputing it by hand from the saved pair tables of all four tools.
  - **If it is a defect:** fix it in `scripts/canonical.py` or the report generators, add a regression fixture, and regenerate the affected reports.
  - **Otherwise:** document the cause and the inferred-coverage definition in `docs/canonical_schema.md`.

  Verify that existing pair-table bytes are unchanged unless the defect is in the table itself, and that every regenerated report matches its saved records.
- [x] 3.2 Add the `oracle_truth_noise` pre-run exclusion to the synthetic-oracle path in `scripts/phyclone_preprocess.py` (`oracle_rows`), with its reason in `scripts/canonical.py`. Verify with unit tests that:
  - the 42 CONIPHER_Noise truth-noise mutations become unresolved `excluded` against the fixed universe;
  - estimated-mode, clustervars and archived-study exports are byte-identical;
  - the existing leakage tests pass;
  - noise-oracle exports now build for PhyClone, CONIPHER, Pairtree/Orchard and fastBE.
- [x] 3.3 Add `scripts/amendments_panel.py` and write `manifests/qualification_amendments.json` (design: Amendment panel). It records:
  - the SHA-256 of every frozen panel;
  - noise-oracle reruns for all five tools;
  - the positive-perturbation FS-CRP loss and CN-error cases, using the first case by sorted ID at each positive level found in the inventory, in estimated and oracle modes;
  - PhyClone K100-oracle and hard-case-oracle reruns at the harmonized 900 s cap.

  Verify with unit tests that frozen-panel hashes are unchanged, every case exists in the inventories, absent levels are recorded rather than substituted, and no D3 identifier appears.
- [x] 3.4 Execute and account for the amendment outcomes for PhyClone, CONIPHER, Pairtree and Orchard with the existing runners, storing restricted artifacts locally. Verify that:
  - every outcome has validated artifacts or a classified retained failure;
  - amendment outcomes are recorded separately from the original qualification records;
  - model-violation strata stay separate from primary families.

## 4. fastBE Qualification, Pilot, and Reports

- [x] 4.1 Execute and account for the 26 fastBE validation outcomes and the fastBE amendment outcomes, with seed bundle 1, within the validation caps and budget. Verify that:
  - every outcome has validated artifacts or a classified retained failure;
  - D2 is summarized as six configurations within three patients;
  - primary and model-violation strata stay separate;
  - no D3 identifier or derived table reaches a tracked path.
- [ ] 4.2 On native x86-64 Linux (`emulated: false`), execute and account for the 12 fastBE pilot jobs within the envelope. Report:
  - same-input repeat identity, and thread-count effects on the tree and relationships (forced and inferred separately);
  - whether the configuration is effectively deterministic;
  - failures, runtime, allocated and measured CPU-hours, and peak memory.

  Recommend settings or state why none can be made. Leave this task unchecked if only emulated evidence exists.

  Run the native pilot with `--input-policy v2` after the input-policy panel is built and verified.
- [x] 4.3 Implement `scripts/fastbe_reports.py` and write `reports/fastbe_adapter_validation.md`, `reports/fastbe_pilot.md` and `reports/qualification_amendments.md`, each with a reproduction command. Verify with unit tests and a regeneration check that the reports:
  - regenerate exactly from the saved records;
  - state that fastBE native support is not applicable;
  - disclose the root and scale decision, the one-copy CCF with per-case clipped counts, the oracle truth-noise exclusion, the licence status, and the open native and full-benchmark gates (B = 100 and 20–30 tumours per cell provisional);
  - contain no D3 identifiers.

## 5. Integration

- [x] 5.1 Run `python3 -I -m unittest discover -s tests`, all five panel checks plus the amendment check, and `openspec validate validate-fastbe-adapter-and-resolve-qualification-findings --strict`. Confirm that restricted data and fastBE/pearsim-derived artifacts are absent from tracked and distributable paths. Then update from measured evidence:
  - `README.md`;
  - the protocol status line and Phase 1 gate 3 in `../stage_1_benchmarking_protocol.md`, adding a fastBE adapter report link and clarifying §11.2 Pairtree as "argmax documented `prob`".

  Archive only after tasks 1.3 and 4.2 are complete and after the three earlier changes have been archived.


Execution note (2026-11-22): all 13 locally executable tasks are complete. The
217-test unittest suite, checks covering all five tools and the amendment panel,
strict OpenSpec validation, and exact regeneration of all three new reports pass.
fastBE retains all 26 original outcomes (25 validated, one declared historical
noise-oracle unsupported input) and validates all nine amendments. Across all
five tools, all 47 amendments are retained: 46 validated and the PhyClone
K100-oracle rerun timed out under its 900-second cap; the hard-case oracle rerun
validated. Frozen panel hashes, 2,272 historical run files, and 413 baseline
derived files are preserved (four historical partial noise-oracle files were
retained in the separate historical directory). No restricted identifiers or
raw/derived artifacts occur in tracked/distributable paths.

Task 4.2 remains unchecked. Licence requests were submitted on 2026-11-21
through [fastBE issue 2](https://github.com/raphael-group/fastBE/issues/2) and
[pearsim issue 1](https://github.com/morrislab/pearsim/issues/1). On 2026-11-30
confirmation was deferred to the user and is no longer an open gate; redistribution
stays blocked until written confirmation is recorded. This Darwin/arm64 host provides emulated
correctness evidence, not the required 12-job native x86-64 Linux pilot. Images
and derived artifacts remain local-only; no native settings/capacity
recommendation is made. The change remains active and is not archived.
