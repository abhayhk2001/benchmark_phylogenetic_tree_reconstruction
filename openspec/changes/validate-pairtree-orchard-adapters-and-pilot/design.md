# Design

## Context

Motivation is in proposal.md (Why). This section covers only the current state.

**From the two active changes.** These already exist and are reused:

- canonical cases under `data/canonical/`;
- frozen, hashed bundle-1 shared partitions under `data/derived/<case>/<mode>/bundle-1/`;
- `scripts/canonical.py`, providing `validate_tree`, `pair_rows` with its `normalization` keyword, and `write_pairs`;
- `scripts/derived_inputs.py`, the one-mutant-copy estimator;
- `scripts/run_in_env.py`, with `--timeout`;
- `manifests/phyclone_panel.json` and `manifests/conipher_panel.json`.

The PhyClone change has native task 5.1 open. The CONIPHER change has native task 4.2 and integration task 5.1 open. The shared capabilities `benchmark-canonical-data` and `benchmark-pilot-readiness` exist only as ADDED deltas in those two changes.

**Images.**

| Image | Pinned source | Example outputs |
|---|---|---|
| `pairtree` | Pairtree `13e33dd5e100f515dc411d6251c10c2aa4844da7` (`v1.0.1-5-g13e33dd`) plus projectppm | `runs/pairtree-example` |
| `orchard` | Orchard `5d19f32cc858ee12db1eaa5393bb8a43ff1e0e4e` plus projectppm | `runs/orchard-example`; `envs/orchard/best_tree.py` already selects by maximum log-likelihood |

All example outputs were produced under emulation.

**Existing `.ssm` export.** `phyclone_preprocess.sensitivity_inputs` already writes a `.ssm` for the clustervars sensitivity mode. It uses ω = p / (p·CN_t + (1 − p)·CN_n), `s<i>` identifiers and singleton clusters.

### Pinned Pairtree facts

| Topic | Fact |
|---|---|
| Inputs | `bin/pairtree` requires `--params` with `clusters` and `garbage` (lines 107–118). Variant IDs are sorted by `int(V[1:])` (`lib/common.py:18`), so IDs must be `s<int>`. |
| Defaults (lines 26–45) | `--trees-per-chain` 3000; `--tree-chains` and `--parallel` default to the CPU count; `--burnin` 1/3; `--thinned-frac` 1; `--phi-fitter projection`. Posterior sorting is enabled. |
| Output | `compute_posterior` (`lib/tree_sampler.py:678`) deduplicates sampled structures by parents vector, counts them, and sorts by `log(count) + llh`. It sets `prob = softmax(log(count) + llh)`. |
| `.npz` contents | `struct`, `count`, `phi`, `llh`, `prob`, `clusters`, `garbage`, `clustrel_posterior`, per-chain `accept_rate`. |

### Pinned Orchard facts

| Topic | Fact |
|---|---|
| Defaults (`lib/orchard/input/parse_arguments.py`) | `-k` beam width 1; `-e` expansion factor 1; `-f` branching factor 20; `-n` = all cores; `-i` = `-n`; `-w fsum` (the literal value of `F_SUM_NODE_ORDER`, `constants.py:63`); `-x` 10; `-s` seed None. `-p` (force monoprimary) and `-z` are off. |
| Output | `lib/orchard/result/results.py:95–105` sorts unique returned trees by descending log-likelihood. Although its comment says likelihood and parsimony, the calculated parsimony scores are unused at this pin. It sets `prob = softmax(llh)`, without counts. |
| Ordering | The README is internally inconsistent about the `.npz` tree order (protocol §3.3). |

### Shared tree form

Both tools return a parents vector in which node 0 is the artificial normal root and cluster k (0-based in `params.clusters`) maps to node k + 1. This already satisfies `canonical.validate_tree`, which requires a root carrying no mutations. Neither tool merges or splits input clusters when external clusters are supplied. Task 1.1 confirms both facts in the pinned source.

### Constraints

- Under the common eligibility rule, fractional copy number excludes 182/972 mutations in CONIPHER-clean and 374/1,070 in CONIPHER-noise.
- The one-copy estimator clips about 37% of HGSOC observations.
- The development host is emulated, so its timings never size anything.

## Goals / Non-Goals

**Goals:**
- One input export, byte-identical for both tools, in which every ω, identifier and exclusion can be traced and is checked on fixtures.
- Representative selection and support semantics that follow each tool's documented formula, computed explicitly and never by array index.
- Pilot evidence that keeps adapter correctness, seed and chain stability, search-effort sensitivity, native support and resource cost apart.

**Non-Goals:**
- Changing canonical eligibility, the estimator's existing outputs, the loaders, or the PhyClone and CONIPHER exports.
- Patching or rebuilding either image.
- Using Pairtree's or Orchard's own clustering in primary runs.
- A generic adapter framework. Shared helpers sit in one module because the two tools share one format, not as a plug-in system.

## Decisions

### Layout

| File | Purpose |
|---|---|
| `scripts/pairtree_orchard_panel.py` | Builds and checks the panel |
| `manifests/pairtree_orchard_panel.json` | The panel |
| `scripts/morris_adapter.py` | Shared `.ssm`/`.params.json` export, `id_mapping.tsv`, cross-check, and `.npz` → canonical mapping and pair export |
| `scripts/morris_extract.py` | Runs inside each image through the wrapper and writes small JSON intermediates from the `.npz`, so the host never needs the tools' NumPy pickles |
| `scripts/run_pairtree.py`, `scripts/run_orchard.py` | Runners, following `run_conipher.py` |
| `scripts/pairtree_orchard_reports.py` | Report generator |
| `docs/pairtree_orchard_output_semantics.md` | Output semantics note |

Each file has its own tests. Two separate runners are preferred over one parametrised runner because the two tools' settings, determinism and failure surfaces differ. Merging them would hide those differences.

### ω_v from the shared observation

Add `omega(observation)` to `derived_inputs.py`:

- ω = p / (p·CN_t + (1 − p)·CN_n), with no RNG and no fitting.
- It returns the same unsupported reasons as `estimate()`: `missing_sample`, `zero_depth`, `missing_purity`, `unsupported_cn`, `zero_total_cn`.
- It is mathematically VAF / MUT_COPY, so ω and CONIPHER's `MUT_COPY` stay consistent.

We considered reusing the inline formula in `sensitivity_inputs` instead. It was rejected because count-bootstrap replicates need one importable function. `sensitivity_inputs` is left untouched, and an equality test pins agreement with it. Multiplicity-aware ω is out of scope and is disclosed as a limitation.

### One shared input artifact

Per case and mode, write `inputs.ssm`, `inputs.params.json`, `id_mapping.tsv`, `exclusions.tsv` and `artifact.json` under `data/derived/<case>/<mode>/bundle-1/morris/`. `artifact.json` records the hashes of the source partition and canonical case.

- **Variant IDs** are `s<i>` in sorted canonical mutation order. The `.ssm` `name` column carries the safe code, never a D3 identifier.
- **Samples** are coded `S<k>` in selected-sample order.
- **Garbage** is `[]`. Pre-run exclusions are dropped from the export and stay unresolved `excluded` in the universe. Exclusions are estimator-unsupported observations plus mutations missing in any selected sample. Their agreement with the PhyClone and CONIPHER exclusion sets is reported.
- **Clusters** that become empty after exclusion are dropped from `params.clusters`. Node numbering is recorded in `id_mapping.tsv`.

Both runners hash-check and mount this same directory. We considered per-tool exports and rejected them, because identical bytes are the strongest guarantee that the two tools receive identical evidence.

### Execution settings

All settings are passed explicitly, and thread environment variables are pinned to 1.

| | Pairtree | Orchard |
|---|---|---|
| Validation settings | `--seed`, `--parallel` = `--tree-chains` = CPUs, `--trees-per-chain 3000`, `--burnin 0.3333333333`, `--thinned-frac 1`, `--phi-fitter projection`, `--phi-iterations 10000`, posterior sort on | `-s`, `-n 1`, `-i 1`, `-k 1`, `-e 1`, `-f 20`, `-x 10`, `-w fsum`, `-p` off, `-z` off, `-m` default |
| Validation CPUs | 1 (one chain) | 1 |
| Seeds | 7001–7005 | 8001–8005 |

Seeds are per bundle and fixed in the manifest. Same-seed determinism for Orchard is checked on the official example before the pilot. If seeds never change the output, the configuration is reported as effectively deterministic, and the protocol forbids artificial seed repetition (§11.3).

### Success and failure

A run succeeds only when all of the following hold:

- exit status 0;
- the `.npz` exists;
- the required keys (`struct`, `count`, `llh`, `prob`, plus `phi` for Pairtree) are present, have consistent lengths, and are finite where numeric;
- every parents vector is a valid rooted tree over nodes 1..K.

Failure classes match the earlier adapters: `unsupported_input`, `preprocessing_failure`, `no_valid_reconstruction`, `numerical_failure`, `memory_limit`, `timeout`, `invalid_output`, `incomplete_uncertainty_extraction` and `stability_concern`. A non-zero exit is a failure even if an `.npz` exists. Partial artifacts are retained and never salvaged. A run is reused only when its input hashes, settings, pinned identity and allocation all match.

### Representatives and native support

**Pairtree.**
- The representative is argmax `prob`, the documented best-scoring tree (protocol §11.2). It is computed explicitly. The extraction records whether index 0 is argmax `prob` and whether argmax `prob` equals argmax `llh`.
- Support is the `prob` weight over unique structures, with normalization `pairtree_documented_tree_probability`.
- `count` is not used as a separate weight, because `prob` already includes it. Search counts are diagnostics (protocol §3.1).
- `clustrel_posterior` and per-chain `accept_rate` are diagnostics only.

**Orchard.**
- The representative is argmax `llh` (protocol §11.2). Ties retain native output order, and the tie is recorded. Source verification (`results.py:99–100`) corrected the initial parsimony assumption: the pinned serializer computes parsimony scores but does not apply them, so the adapter does not claim a parsimony guarantee.
- Support is the `prob` weight over unique returned candidates, with normalization `orchard_approximate_candidate_support`. It is approximate support, never a posterior or an enumeration (protocol §3.1).

**Both tools.**
- Same-input-cluster pairs are `cluster_forced`. All other pairs are inferred. There is no merge-induced category, because the partitions are fixed.
- Native support, seed variation and future count-bootstrap stability are distinct quantities.
- A weight vector that is invalid (NaN, negative, or not summing to 1 within 1e-9) makes the run `incomplete_uncertainty_extraction`, and the valid representative is kept.

### Weighted pair rows

`pair_rows` accepts positive integer counts only. Add `weighted_pair_rows(universe, trees, ...)`, in which each tree carries a float `weight`, the weights sum to 1 within tolerance, and normalization is required. It shares the state-classification internals with `pair_rows` through a small private helper.

We considered changing `pair_rows` to accept floats directly. That was rejected, because it would alter the integer-mass arithmetic behind existing PhyClone and CONIPHER bytes. Their existing fixtures are re-run unchanged.

### Panel and pilot

**Panel.** `manifests/pairtree_orchard_panel.json` holds:

- the SHA-256 of `phyclone_panel.json` and the bundle-1 partition hashes;
- 26 validation outcomes per tool, on the same case/mode grid as CONIPHER;
- noise-oracle declared as an expected `unsupported_input`;
- seeds, settings, caps and budgets.

| Phase | Inference cap | Extraction cap | Budget |
|---|---|---|---|
| Validation | 900 s | 300 s | 12 allocated CPU-hours per tool |
| Pilot | 3,600 s | 600 s | Pairtree: inference 20 × 1 CPU × 1 h + 20 × 4 CPU × 1 h = 100 h, plus extraction 40 × 600 s ≈ 6.7 h, so ≈ 106.7 h reserved, declared as 110; Orchard: 21 × (3,600 + 600) s ≈ 24.5 h, declared as 26 |

All pilot jobs run with 6 GiB of memory.

**Pilot cases.** CONIPHER-clean LTXSIM001 and Pearsim K30/S10 first-8, both in estimated mode.

**Pairtree pilot.** 5 seed bundles × tree chains {1, 4} × trees per chain {3000, 6000} = 40 inference jobs, with CPUs equal to chains, each followed by an extraction job.

**Orchard pilot.** 5 seed bundles × beam width {1, 10} = 20 inference jobs, plus one same-seed repeat (representative case, bundle 1, beam 1) = 21. Each runs at 1 CPU (`-n 1 -i 1`) and is followed by an extraction job.

Larger settings are increased-effort variants and are never pooled with the default. Only execution records with `emulated: false`, a Linux x86-64 host and an x86-64 container count toward the gate.

### Cross-check framing

The archived D1 inputs are `program_inputs/pairtree/{corrected_ssms.tsv, rem_garb_params_corrected.json}` and `program_inputs/orchard/{ssms.tsv, params.json}`. HGSOC uses `program_inputs/pairtree/{ssms.tsv, params.json}` instead. Compare against them for:

- CONIPHER-clean LTXSIM001;
- Pearsim K30/S10 first-8;
- HGSOC p2 WGS.

Every export is checked as a round-trip of its canonical observations. Against the archived tool files, TRACERx-sim and HGSOC are independent file comparisons because their canonical counts came from CONIPHER tables. Pearsim's Pairtree comparison is a round-trip of `pairtree/corrected_ssms.tsv`, which supplied its canonical counts; its Orchard comparison uses a distinct archived file. The report names the source of each canonical raw field and labels each comparison accordingly.

The archived ω is 0.25 throughout LTXSIM001 and 0.5 throughout Pearsim; HGSOC values vary with sample and mutation. Differences from the declared estimator's ω are explained by formula, recording the archived/exported values and purity/CN operands. Archived garbage removal is reported as a difference in exclusion policy. FS-CRP is checked only if an archived input exists; otherwise its absence is reported. Archived clusters, outputs and pass/fail status never select inputs or settings.

## Risks / Trade-offs

- **The one-copy ω is biased on aneuploid cases**, as shown by about 37% clipping in HGSOC. → Disclose the clipped counts per case in the reports. Flag the estimator and fractional-CN decision as an open settings-freeze decision in the README and protocol status. Do not change it in this change.
- **Pairtree slows above about 30 clusters, and K100/S100 is far outside its documented range.** → Retain validation timeouts as classified failures and never relax the caps. The 30-cluster hard case is the pilot.
- **Pairtree's `prob` mixes counts and likelihoods, so it is not a pure MCMC frequency.** → Label it by its documented formula, and never call it a posterior proportion of samples.
- **Orchard with `-i 1` explores less than its multi-instance default.** → The beam-width variant measures search-effort sensitivity. Multi-instance settings remain a resource-budget question for the settings freeze.
- **Weighted pair rows could drift from the count-based semantics.** → Use the shared classification helper, with byte-identity fixtures for the existing outputs.
- **Host gap.** → The pilot tasks stay unchecked without native evidence, as in the earlier changes.

## Migration Plan

The change is additive. Rollback is deleting the new scripts, manifest, docs and reports, and reverting the two additive functions. No existing artifact is rewritten. Archive order: PhyClone, then CONIPHER, then this change.

## Open Questions

- Whether Orchard's same-seed output is bit-identical under `-n 1`. This is measured in task 3.2 and affects only how results are reported.
