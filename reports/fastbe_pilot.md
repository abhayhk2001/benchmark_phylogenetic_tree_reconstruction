# fastBE pilot readiness

fastBE panel SHA-256: `d7e06065cfe968a7e2f272d5e84b9d25d60ab64e87e058c2791830681a73bd75`. Frozen source-panel SHA-256: `78d0e05b24594ff6cd85a2ed852d7ec14ea194b378804dd2863eab19c63a56ad`.

The frozen fastBE matrix uses observed cancer-cell-fraction (CCF) scale and an empty synthetic clonal root at column 0 with value 1.0. For each eligible mutation/sample, MUT_COPY = (alt/depth) × (purity × tumour CN + (1 − purity) × normal CN) / purity and CCF = min(1, MUT_COPY), assuming one mutant copy per affected cancer cell. Each cluster cell is the unweighted mean of member CCFs. Clipped observation counts are reported per case; the multiplicity and fractional-CN decisions remain open for the settings freeze. Archived fastBE matrices instead use a zero-valued dummy root and pooled VAF sum(alt)/sum(depth), a depth-weighted mean; member-level scale, clipping, aggregation and fresh partition differences are explained separately in local cross-check records.

fastBE native support is not applicable. Its singleton best-fit representative uses fastbe_singleton_best_fit; it is never treated as calibrated certainty. Only synthetic-oracle preprocessing reads true partitions and excludes truth clone −1 with reason oracle_truth_noise; those mutations remain unresolved excluded against the fixed universe. Estimated, clustervars and archived-study inputs never read this label. fastBE and pearsim licence confirmation is deferred to the user (decision 2026-11-30) and is not an open gate; images and derived artifacts stay local-only and are not redistributed. Native pilots and the full-benchmark settings freeze remain open; B = 100 and 20–30 tumours per cell are provisional. D3 is a CONIPHER-derived cohort with no independent published-tree reference. Restricted identifiers, mappings and derived tables remain under ignored data/ and runs/.

fastBE: licence confirmation requested 2026-11-21 (America/Chicago) through [the upstream GitHub issue](https://github.com/raphael-group/fastBE/issues/2); confirmation deferred to the user (2026-11-30), not an open gate; redistribution remains blocked. pearsim: licence confirmation requested 2026-11-21 (America/Chicago) through [the upstream GitHub issue](https://github.com/morrislab/pearsim/issues/1); confirmation deferred to the user (2026-11-30), not an open gate; redistribution remains blocked.

Native resource gate: **0/12 declared pilot jobs validated on native x86-64 Linux**. Retained outcomes: 0/12. Statuses: not_run=12.

The declared panel is CONIPHER-clean LTXSIM001 and Pearsim K30/S10 first-eight samples, estimated mode, threads {1, 4}, three same-input repeats: 12 jobs. Each inference allocation equals its thread count. Caps are 3600 seconds inference and 600 seconds extraction, 6g memory and 30 allocated CPU-hours. No native seed argument exists.

| Case | Scope | Native repeats | Same input | Identical topology | Forced relationships | Inferred relationships | Native tree bytes |
|---|---|---:|---|---|---|---|---|
| D1-CONIPHER_No-Noise-LTXSIM001 | threads 1 | 0/3 | unavailable | unavailable | unavailable | unavailable | unavailable |
| D1-CONIPHER_No-Noise-LTXSIM001 | threads 4 | 0/3 | unavailable | unavailable | unavailable | unavailable | unavailable |
| D1-CONIPHER_No-Noise-LTXSIM001 | threads 1 vs 4 | 0/6 | unavailable | unavailable | unavailable | unavailable | unavailable |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | threads 1 | 0/3 | unavailable | unavailable | unavailable | unavailable | unavailable |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | threads 4 | 0/3 | unavailable | unavailable | unavailable | unavailable | unavailable |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | threads 1 vs 4 | 0/6 | unavailable | unavailable | unavailable | unavailable | unavailable |

Recorded allocated pilot CPU-hours: 0.0000/30; complete native resource-envelope evidence: no. Missing measurements, allocation/cap mismatches, exceeded budgets or peak RSS above 6 GiB leave the gate open.

No native settings recommendation or effective-determinism conclusion is justified until the full native panel and relationship comparisons are complete; any observed differences remain a stability concern.

Relationship comparisons are derived from validated canonical trees on cluster representatives; forced relationships compare the full membership groups. Same-input checks require both identical input-artifact hashes and identical canonical mutation-to-column mappings, which also fix excluded pairs. Topology identity uses canonical parent edges; raw native tree-byte hashes are compared separately. Native support is not applicable, and seed values are never invented for deterministic repeats.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| No retained executions | 0 | — | — | — | — |

Host-side extraction is outside wrapped CPU/memory measurements. Emulated evidence cannot close the native gate.

## Per-case clipping

| Case | Pre-run excluded mutations | Clipped observations |
|---|---:|---:|
| D1-CONIPHER_No-Noise-LTXSIM001 | 182 | 1255 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | 0 | 0 |

Clipping counts cover all estimator-supported selected-sample observations, including members excluded because a different sample is unsupported. Missing evidence is unavailable, not zero.

## Reproduction

Run from `benchmarking/` with the frozen local canonical cases and partitions:

```sh
python3 -I scripts/fastbe_panel.py check
python3 -I scripts/amendments_panel.py check
python3 -I scripts/fastbe_crosscheck.py
python3 -I scripts/run_fastbe.py example-parity
python3 -I scripts/run_fastbe.py validation
python3 -I scripts/amendments_panel.py run
python3 -I scripts/run_fastbe.py pilot
python3 -I scripts/fastbe_reports.py
python3 -I scripts/fastbe_reports.py --check
```

The pilot requires native x86-64 Linux (`emulated: false`). These commands describe
reproduction, not a claim that native execution occurred. Original qualification
records and failures are retained separately from amendment records.

