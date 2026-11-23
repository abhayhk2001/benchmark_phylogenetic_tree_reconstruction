# Design

## Context

Motivation is in proposal.md (Why). This section covers only the current state.

**From the three active changes.** These already exist and are reused:

- canonical cases under `data/canonical/`;
- frozen, hashed bundle-1 partitions under `data/derived/<case>/<mode>/bundle-1/`;
- `scripts/canonical.py`, providing `validate_tree`, `pair_rows`, `weighted_pair_rows` and `write_pairs`;
- `scripts/derived_inputs.py`, providing `estimate` (one-mutant-copy, `ccf_obs = min(1, mut_copy)`) and `omega`;
- `scripts/run_in_env.py`, with `--timeout`;
- `manifests/{phyclone,conipher,pairtree_orchard}_panel.json`;
- the four runners and report generators, which follow one pattern (`run_conipher.py`, `run_pairtree.py`, `run_orchard.py`, `pairtree_orchard_reports.py`).

Every active change has its native pilot task open. The shared capabilities exist only as ADDED deltas.

**fastBE image.** `envs/fastbe` pins fastBE `c4613f0` (v1.1.0-5) and is local-only because the repository states no licence. `envs/fastbe/example.sh` runs `fastbe search <matrix> -o /out/sim -t 1 -f 0`, which writes `sim_tree.txt` (an adjacency list) and `sim_results.json`. The example passed under emulation.

**Archived fastBE inputs.** Zenodo 15065504 has `program_inputs/fastBE/{fastbe_input_mtx.txt, frequency_table.tsv}` for:

- Pearsim K30/S10 run1;
- CONIPHER-clean LTXSIM001;
- HGSOC p2/p3/p9.

`frequency_table.tsv` has the columns `sample_id`, `dummy_root`, then one column per cluster. `dummy_root` is 0.0. Task 2.2 measured all three inputs and found pooled VAF, `sum(member alt_counts)/sum(member depth)`, rather than the initially assumed unweighted mean. Equal-depth Pearsim makes the two means coincide. The saved cross-check records all operands, archive/fresh partition differences and sample joins; the declared unweighted CCF export remains unchanged.

**Qualification findings** (from the four adapter reports):

| Finding | Evidence |
|---|---|
| Noise-oracle `unsupported_input` | 42 exported mutations with truth clone `-1` (phyclone report line 78); repeated for CONIPHER, Pairtree and Orchard |
| Inferred coverage 0.0000 | CONIPHER_Noise estimated mode, all four tools; forced coverage 1.0; native coverage 0.4229 |
| Zero-perturbation strata only | "Literal sorted selection picks loss 0.0 and CN-error 0.0 controls" (phyclone report line 28) |
| Cap mismatch | PhyClone wrapped-job cap 300 s; others 900 s inference |

## Goals / Non-Goals

**Goals:**
- A fastBE adapter with the same guarantees as the other four: traceable identity, fixed-universe exclusions, explicit root mapping, classified failures, and a byte-stable pair export.
- A complete, comparable qualification across all five tools before the native pilots and the settings freeze.
- Frozen panels stay frozen. Every amendment is additive and hashed against its sources.

**Non-Goals:**
- Changing the estimator, multiplicity, or fractional-CN eligibility. Those are decided by the settings freeze.
- Running the other tools' native pilots.
- Patching or rebuilding the fastBE image.
- Adding uncertainty to fastBE beyond what it natively returns. That comes later through the common resampler.

## Decisions

### Layout

| File | Purpose |
|---|---|
| `docs/fastbe_output_semantics.md` | Source contract |
| `scripts/fastbe_panel.py`, `manifests/fastbe_panel.json` | Panel derived from `phyclone_panel.json` |
| `scripts/fastbe_adapter.py` | Matrix export, ID mapping, cross-check, tree → canonical mapping, pair export |
| `scripts/run_fastbe.py` | Runner, following `run_orchard.py` |
| `scripts/fastbe_reports.py` | Reports |
| `scripts/amendments_panel.py`, `manifests/qualification_amendments.json` | Amendment panel and check |

### Frequency scale and root column

The protocol (§3.3) asks for a synthetic **clonal** root column. The archive uses a VAF-scale matrix with a 0.0 dummy root.

Task 1.1 settles from the pinned source (`src/fastbe.cxx` and the README) what scale and root value fastBE's regression expects. Two outcomes are allowed:

- **Default:** a cancer-cell-fraction scale, using the per-sample unweighted mean of eligible members' `ccf_obs`, with root column value 1.0. This holds if the source accepts a root column whose frequency dominates its children.
- **Fallback:** the declared root value is whatever the source shows is required, and the reason is recorded.

In both cases, the difference from the archive is explained by formula in the cross-check, and the choice is frozen in `fastbe_panel.json` before any qualification run.

We rejected copying the archive's VAF-scale matrix. It would make fastBE's input inconsistent with the CCF and ω used by the other comparators, and halve the frequencies on diploid tumours.

### Cluster frequency matrix

`cluster_frequency_matrix(case, partition)` is a pure function over the outputs of `derived_inputs.estimate`:

- Rows are selected samples in panel order. Column 0 is the synthetic root, and cluster k maps to column k + 1.
- A cell value is the unweighted mean `ccf_obs` of the cluster's eligible, non-excluded members in that sample.
- A cluster with no eligible members after exclusion is dropped, and the dropped cluster is recorded. Node numbering is recorded in `id_mapping.tsv`.
- Exclusions are the shared estimator-unsupported set, plus mutations missing in any selected sample, plus `major_cn == 0`. Agreement with the PhyClone, CONIPHER and Pairtree/Orchard exclusion sets is reported.
- Clipped observation counts are reported per case.
- There is no RNG, so the function can run unchanged inside future count-bootstrap replicates.

We retain the declared unweighted mean as the primary choice. Task 2.2 found that the archive instead uses a depth-weighted VAF mean; the cross-check therefore explains aggregation and fresh-partition membership differences in addition to scale, root and sample ordering, without changing the frozen settings or panel.

### Execution and outputs

`run_fastbe.py` passes `-t`, `-f 0` and `-o` explicitly. It pins thread environment variables, and it records the seed (or that none is used), settings, resources and input hashes through the wrapper.

A run succeeds only when all of the following hold:
- exit status 0;
- `<prefix>_tree.txt` and `<prefix>_results.json` exist;
- the adjacency list forms one rooted tree over nodes 0..K, rooted at column 0, with no cycles, duplicates or unknown nodes.

The failure classes are the same as for the earlier adapters.

The tree maps to canonical form with node 0 as the artificial root carrying no mutations. The single tree is exported through `pair_rows` with count 1 and normalization `fastbe_singleton_best_fit`. Same-cluster pairs are `cluster_forced`. fastBE writes no native-support table. The reports say explicitly that native support is not applicable, and never treat the singleton as certainty (§13.2).

### Oracle truth-noise exclusion

In `phyclone_preprocess.oracle_rows`, and only for the `synthetic-oracle` mode, mutations whose evaluation truth clone is `-1` are added to the case's pre-run exclusions with the reason `oracle_truth_noise`. They are unresolved `excluded` in the fixed universe, and coverage is reported against the full universe.

This reveals noise labels to the input. That is acceptable only because the oracle mode already reveals the true partition. The label makes the leakage explicit, and estimated-mode exports never read it.

We rejected the alternative of putting each truth-noise mutation in its own singleton cluster. That would hand tools non-biological "clones" and contaminate ancestry scoring.

### Coverage diagnosis

Recompute inferred coverage for CONIPHER_Noise estimated mode by hand from the pair tables. There are three possible outcomes:

- **(a)** A definitional defect, for example a denominator that counts excluded pairs. Fix it in `canonical.write_pairs` or the report code, add a regression fixture, and regenerate the affected reports.
- **(b)** All retained mutations fall in one input cluster. Document the cause and state the definition in `docs/canonical_schema.md`.
- **(c)** Anything else is a defect handled as in (a).

### Amendment panel

`manifests/qualification_amendments.json` records the SHA-256 of every frozen panel and never edits them. It declares the following outcomes:

1. Noise-oracle reruns for all five tools.
2. Positive-perturbation cases. For FS-CRP loss, the first case by sorted ID at each positive loss level in the inventory (0.1 and 0.2). For CN-error, the first case at each positive level present. Each runs in estimated and synthetic-oracle modes for all five tools.
3. PhyClone reruns of `K100` oracle and the hard-case oracle under the harmonized 900-second inference cap.

Existing outcomes keep their original records. Amendment outcomes are reported in their own table and are never pooled with the originals. Inventory-defined levels are listed in the manifest. If a level is absent, it is recorded as absent and nothing is substituted.

### Harmonized caps

| Phase | Inference cap | Extraction cap |
|---|---|---|
| Validation, all tools from this change on | 900 s | 300 s |
| Pilot | 3,600 s | 600 s |

Earlier 300-second PhyClone records stay as historical evidence, labelled with their cap.

### fastBE panel and pilot

| Field | Value |
|---|---|
| Validation | 26 outcomes on the CONIPHER/Pairtree case/mode grid; noise-oracle `unsupported_input` until task 3.2 lands, then re-declared in the amendment panel |
| Validation budget | 4 allocated CPU-hours |
| Pilot | CONIPHER-clean LTXSIM001 and Pearsim K30/S10 first-8 (estimated mode) × threads {1, 4} × 3 same-input repeats = 12 jobs, 3,600 s cap, 6 GiB, budget 30 CPU-hours |

fastBE is treated as deterministic unless the repeats show otherwise. If they do, seed and thread nondeterminism is reported as a stability concern, and seeds are never repeated artificially (§11.3).

## Risks / Trade-offs

- **The source may not settle the root and scale question.** → Task 1.1 blocks task 2.1. Any choice the source cannot settle is recorded as an open question for the settings freeze, and the default is used with disclosure.
- **The one-copy CCF is biased on aneuploid cases.** → Disclose clipped counts per case. The freeze change decides multiplicity.
- **The oracle truth-noise exclusion uses truth.** → It applies in oracle mode only, with its own reason label, and leakage tests confirm estimated-mode bytes are unchanged.
- **Licences may never be confirmed.** → The adapter work proceeds locally. If no licence is obtained, the reports state that fastBE and pearsim artifacts cannot be redistributed, and the protocol release plan (§22) is adjusted in the freeze change.
- **Amendment reruns change the reported counts of existing adapters.** → They get separate tables, and the originals are never rewritten.

## Migration Plan

The change is additive. Rollback is deleting the new scripts, manifests, docs and reports, and reverting the oracle exclusion. Estimated-mode artifacts are unaffected. Archive order: PhyClone, then CONIPHER, then Pairtree/Orchard, then this change.

## Open Questions

- What root value and frequency scale does fastBE require? Resolved in task 1.1.
- Is fastBE bit-identical across thread counts? Measured in task 4.2. This affects reporting only.
- Which CN-error perturbation levels exist in the archive? Enumerated in task 3.3.
