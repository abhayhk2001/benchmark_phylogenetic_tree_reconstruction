# fastBE adapter validation

fastBE panel SHA-256: `d7e06065cfe968a7e2f272d5e84b9d25d60ab64e87e058c2791830681a73bd75`. Frozen source-panel SHA-256: `78d0e05b24594ff6cd85a2ed852d7ec14ea194b378804dd2863eab19c63a56ad`.

Validation accounting: **26/26 planned outcomes retained**; 25 have validated native artifacts. Every planned outcome has a validated artifact or classified retained failure.

The frozen fastBE matrix uses observed cancer-cell-fraction (CCF) scale and an empty synthetic clonal root at column 0 with value 1.0. For each eligible mutation/sample, MUT_COPY = (alt/depth) × (purity × tumour CN + (1 − purity) × normal CN) / purity and CCF = min(1, MUT_COPY), assuming one mutant copy per affected cancer cell. Each cluster cell is the unweighted mean of member CCFs. Clipped observation counts are reported per case; the multiplicity and fractional-CN decisions remain open for the settings freeze. Archived fastBE matrices instead use a zero-valued dummy root and pooled VAF sum(alt)/sum(depth), a depth-weighted mean; member-level scale, clipping, aggregation and fresh partition differences are explained separately in local cross-check records.

fastBE native support is not applicable. Its singleton best-fit representative uses fastbe_singleton_best_fit; it is never treated as calibrated certainty. Only synthetic-oracle preprocessing reads true partitions and excludes truth clone −1 with reason oracle_truth_noise; those mutations remain unresolved excluded against the fixed universe. Estimated, clustervars and archived-study inputs never read this label. fastBE and pearsim licence confirmation is deferred to the user (decision 2026-11-30) and is not an open gate; images and derived artifacts stay local-only and are not redistributed. Native pilots and the full-benchmark settings freeze remain open; B = 100 and 20–30 tumours per cell are provisional. D3 is a CONIPHER-derived cohort with no independent published-tree reference. Restricted identifiers, mappings and derived tables remain under ignored data/ and runs/.

fastBE: licence confirmation requested 2026-11-21 (America/Chicago) through [the upstream GitHub issue](https://github.com/raphael-group/fastBE/issues/2); confirmation deferred to the user (2026-11-30), not an open gate; redistribution remains blocked. pearsim: licence confirmation requested 2026-11-21 (America/Chicago) through [the upstream GitHub issue](https://github.com/morrislab/pearsim/issues/1); confirmation deferred to the user (2026-11-30), not an open gate; redistribution remains blocked.

## Inputs and fixed-universe coverage

| Case | Pre-run excluded mutations | Clipped observations |
|---|---:|---:|
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | 0 | 3433 |
| D1-CONIPHER_No-Noise-LTXSIM001 | 182 | 1255 |
| D1-CONIPHER_Noise-LTXSIM001 | 374 | 1769 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | 0 | 1257 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | 0 | 1655 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | 0 | 0 |
| D2-p2_wgs-p2 | 0 | 7435 |
| D2-p2_wgs_t-p2 | 0 | 7430 |
| D2-p3_wgs-p3 | 2 | 5824 |
| D2-p3_wgs_t-p3 | 2 | 5821 |
| D2-p9_wgs-p9 | 4 | 5601 |
| D2-p9_wgs_t-p9 | 4 | 5618 |
| D3 aggregate | 2 | 293 |

Clipping counts cover all estimator-supported selected-sample observations, including members excluded because a different sample is unsupported. Missing evidence is unavailable, not zero.

D2 comprises 6 assay configurations within 3 patients. These are six configurations within three patients, not six independent patients. Primary-clean, clinical and model-violation strata remain separate. Positive-perturbation and noise-oracle amendments are never pooled with these original outcomes.

| Case | Mode | Family / stratum | Status | Total coverage | Forced coverage | Inferred coverage | Retained inferred pairs | Clipped observations |
|---|---|---|---|---:|---:|---:|---:|---:|
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | estimated-pyclone-vi | primary-clean / pearsim/pairtree | validated | 1.0000 | 1.0000 | 1.0000 | 37470694 | 3433 |
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | synthetic-oracle | primary-clean / pearsim/pairtree | validated | 1.0000 | 1.0000 | 1.0000 | 49088306 | 3433 |
| D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | primary-clean / conipher-clean | validated | 0.6604 | 1.0000 | 0.4733 | 143996 | 1255 |
| D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | primary-clean / conipher-clean | validated | 0.6604 | 1.0000 | 0.5059 | 164076 | 1255 |
| D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | primary-clean / conipher-clean | validated | 0.6604 | 1.0000 | 0.5962 | 236654 | 1255 |
| D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | model-violation / conipher-noise | validated | 0.4229 | 1.0000 | 0.0000 | 0 | 1769 |
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | model-violation / conipher-noise | unsupported_input | — | — | — | — | 1769 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 273188 | 1257 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1257 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 125089 | 1655 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 125278 | 1655 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | estimated-pyclone-vi | primary-clean / pearsim/pairtree | validated | 1.0000 | 1.0000 | 1.0000 | 4050859 | 0 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | synthetic-oracle | primary-clean / pearsim/pairtree | validated | 1.0000 | 1.0000 | 1.0000 | 4201564 | 0 |
| D2-p2_wgs-p2 | estimated-pyclone-vi | clinical / hgsoc | validated | 1.0000 | 1.0000 | 1.0000 | 8886497 | 7435 |
| D2-p2_wgs-p2 | archived-hgsoc-study | clinical / hgsoc | validated | 1.0000 | 1.0000 | 1.0000 | 9466892 | 7435 |
| D2-p2_wgs_t-p2 | estimated-pyclone-vi | clinical / hgsoc | validated | 1.0000 | 1.0000 | 1.0000 | 8855936 | 7430 |
| D2-p2_wgs_t-p2 | archived-hgsoc-study | clinical / hgsoc | validated | 1.0000 | 1.0000 | 1.0000 | 9460253 | 7430 |
| D2-p3_wgs-p3 | estimated-pyclone-vi | clinical / hgsoc | validated | 0.9986 | 1.0000 | 0.9973 | 2140819 | 5824 |
| D2-p3_wgs-p3 | archived-hgsoc-study | clinical / hgsoc | validated | 0.9986 | 1.0000 | 0.9979 | 2780191 | 5824 |
| D2-p3_wgs_t-p3 | estimated-pyclone-vi | clinical / hgsoc | validated | 0.9986 | 1.0000 | 0.9969 | 1859618 | 5821 |
| D2-p3_wgs_t-p3 | archived-hgsoc-study | clinical / hgsoc | validated | 0.9986 | 1.0000 | 0.9979 | 2767680 | 5821 |
| D2-p9_wgs-p9 | estimated-pyclone-vi | clinical / hgsoc | validated | 0.9960 | 1.0000 | 0.9925 | 1068797 | 5601 |
| D2-p9_wgs-p9 | archived-hgsoc-study | clinical / hgsoc | validated | 0.9960 | 1.0000 | 0.9926 | 1079661 | 5601 |
| D2-p9_wgs_t-p9 | estimated-pyclone-vi | clinical / hgsoc | validated | 0.9960 | 1.0000 | 0.9928 | 1103120 | 5618 |
| D2-p9_wgs_t-p9 | archived-hgsoc-study | clinical / hgsoc | validated | 0.9960 | 1.0000 | 0.9926 | 1077375 | 5618 |
| D3 aggregate | estimated-pyclone-vi | clinical / D3 aggregate | validated | 0.9892 | 1.0000 | 0.9829 | 42453 | 293 |

Statuses: unsupported_input=1; validated=25.

Inferred coverage uses all non-forced fixed-universe pairs, including excluded pairs. Zero retained inferred pairs flag a single-cluster/fully-excluded inferred stratum; a zero fixed-universe inferred denominator is reported as undefined (—), not zero.

Wrapped official-example parity: passed; same-input native tree/JSON bytes identical: yes. An emulated example establishes correctness only.

## Archived-input cross-check

| Case | Matrix/table comparison | Count comparison | Observations | Unexplained identity/root/frequency differences |
|---|---|---|---:|---:|
| D1-CONIPHER_No-Noise-LTXSIM001 | round-trip | independent | 2916 | 0 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | round-trip | independent | 24000 | 0 |
| D2-p2_wgs-p2 | round-trip | independent | 20240 | 0 |

Saved cross-checks: 3/3. Local records retain member-level formula operands, sample/cluster identity joins and root-column comparisons. The archived matrix/table check is a round-trip; the count comparison is labelled separately. Missing records are unavailable, not agreement. The panel and settings are unchanged.

## Resources and readiness

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 25 | 316.04 | 0.0878 | 0.0863 | 166.0 |

Validation caps: 900 seconds inference and 300 seconds extraction; 4 allocated CPU-hour budget. Wrapped resource totals cover inference; host-side canonical mapping and pair export are recorded separately, outside wrapped CPU/memory totals. Allocated CPU-hours are CPUs × wall time; measured CPU-hours use GNU time user + system time, with peak RSS reported when available. Emulated resources do not size the native benchmark.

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

