# Qualification amendments

The frozen fastBE matrix uses observed cancer-cell-fraction (CCF) scale and an empty synthetic clonal root at column 0 with value 1.0. For each eligible mutation/sample, MUT_COPY = (alt/depth) × (purity × tumour CN + (1 − purity) × normal CN) / purity and CCF = min(1, MUT_COPY), assuming one mutant copy per affected cancer cell. Each cluster cell is the unweighted mean of member CCFs. Clipped observation counts are reported per case; the multiplicity and fractional-CN decisions remain open for the settings freeze. Archived fastBE matrices instead use a zero-valued dummy root and pooled VAF sum(alt)/sum(depth), a depth-weighted mean; member-level scale, clipping, aggregation and fresh partition differences are explained separately in local cross-check records.

fastBE native support is not applicable. Its singleton best-fit representative uses fastbe_singleton_best_fit; it is never treated as calibrated certainty. Only synthetic-oracle preprocessing reads true partitions and excludes truth clone −1 with reason oracle_truth_noise; those mutations remain unresolved excluded against the fixed universe. Estimated, clustervars and archived-study inputs never read this label. fastBE and pearsim licence confirmation is deferred to the user (decision 2026-11-30) and is not an open gate; images and derived artifacts stay local-only and are not redistributed. Native pilots and the full-benchmark settings freeze remain open; B = 100 and 20–30 tumours per cell are provisional. D3 is a CONIPHER-derived cohort with no independent published-tree reference. Restricted identifiers, mappings and derived tables remain under ignored data/ and runs/.

fastBE: licence confirmation requested 2026-11-21 (America/Chicago) through [the upstream GitHub issue](https://github.com/raphael-group/fastBE/issues/2); confirmation deferred to the user (2026-11-30), not an open gate; redistribution remains blocked. pearsim: licence confirmation requested 2026-11-21 (America/Chicago) through [the upstream GitHub issue](https://github.com/morrislab/pearsim/issues/1); confirmation deferred to the user (2026-11-30), not an open gate; redistribution remains blocked.

Amendment outcomes are additive and separate from every original qualification count. Frozen panel hashes are checked before execution. Earlier PhyClone 300-second wrapped-job records remain historical evidence; amendment inference caps are 900 seconds and extraction caps 300 seconds for all five tools. Primary-clean harmonized-cap reruns and model-violation noise/loss/CN-error cases remain distinct.

Amendment manifest SHA-256: `e3d3e7b12b6b05dcd3a88bac1f5e76fc68ec21cca45b7442747cdfe06e5e7e99`.

FS-CRP_Loss: positive inventory levels 0.1, 0.2; absent expected levels none. The first sorted case at each positive level is selected without substitution.

Copy_Number_Error: positive inventory levels 0.1, 0.2; absent expected levels none. The first sorted case at each positive level is selected without substitution.

## PhyClone

Amendment accounting: **11/11 planned outcomes retained**; 10 validated; 11/11 have validated artifacts or a classified retained failure. Original qualification counts are unchanged.

| Case | Mode | Amendment reason | Family / stratum | Status | Total coverage | Forced coverage | Inferred coverage | Retained inferred pairs | Clipped observations |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | oracle-truth-noise-exclusion | model-violation / conipher-noise | validated | 0.3734 | 1.0000 | 0.0000 | 0 | 1769 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 132306 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.9088 | 1.0000 | 0.8768 | 116626 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 123052 | 1496 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.8159 | 1.0000 | 0.7644 | 107356 | 1496 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 273683 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 270683 | 1255 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1255 |
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | synthetic-oracle | harmonized-cap-rerun | primary-clean / pearsim/pairtree | timeout | — | — | — | — | 3433 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | synthetic-oracle | harmonized-cap-rerun | primary-clean / pearsim/pairtree | validated | 1.0000 | 1.0000 | 1.0000 | 4201564 | 0 |

Statuses: timeout=1; validated=10.

Inferred coverage uses all non-forced fixed-universe pairs, including excluded pairs. Zero retained inferred pairs flag a single-cluster/fully-excluded inferred stratum; a zero fixed-universe inferred denominator is reported as undefined (—), not zero.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 21 | 3039.32 | 0.8443 | 0.5864 | 534.3 |

Declared amendment CPU-hour budget: 3.6667; inference 900 seconds, extraction 300 seconds per outcome. Clustering has a separate shared preprocessing allowance; host pair mapping/export is outside wrapped resource totals.

## CONIPHER

Amendment accounting: **9/9 planned outcomes retained**; 9 validated; 9/9 have validated artifacts or a classified retained failure. Original qualification counts are unchanged.

| Case | Mode | Amendment reason | Family / stratum | Status | Total coverage | Forced coverage | Inferred coverage | Retained inferred pairs | Clipped observations |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | oracle-truth-noise-exclusion | model-violation / conipher-noise | validated | 0.3734 | 1.0000 | 0.0000 | 0 | 1769 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 0.8463 | 0.9880 | 0.7955 | 105250 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.7831 | 0.9945 | 0.7089 | 94294 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 123052 | 1496 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.8129 | 1.0000 | 0.7605 | 106815 | 1496 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 273683 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 0.9979 | 1.0000 | 0.9969 | 313930 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 270683 | 1255 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 0.9979 | 1.0000 | 0.9969 | 313930 | 1255 |

Statuses: validated=9.

Inferred coverage uses all non-forced fixed-universe pairs, including excluded pairs. Zero retained inferred pairs flag a single-cluster/fully-excluded inferred stratum; a zero fixed-universe inferred denominator is reported as undefined (—), not zero.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 18 | 1312.49 | 0.3646 | 0.3596 | 436.2 |

Declared amendment CPU-hour budget: 3.0000; inference 900 seconds, extraction 300 seconds per outcome. Clustering has a separate shared preprocessing allowance; host pair mapping/export is outside wrapped resource totals.

## Pairtree

Amendment accounting: **9/9 planned outcomes retained**; 9 validated; 9/9 have validated artifacts or a classified retained failure. Original qualification counts are unchanged.

| Case | Mode | Amendment reason | Family / stratum | Status | Total coverage | Forced coverage | Inferred coverage | Retained inferred pairs | Clipped observations |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | oracle-truth-noise-exclusion | model-violation / conipher-noise | validated | 0.3734 | 1.0000 | 0.0000 | 0 | 1769 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 132306 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.9088 | 1.0000 | 0.8768 | 116626 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 123052 | 1496 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.8159 | 1.0000 | 0.7644 | 107356 | 1496 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 273683 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 270683 | 1255 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1255 |

Statuses: validated=9.

Inferred coverage uses all non-forced fixed-universe pairs, including excluded pairs. Zero retained inferred pairs flag a single-cluster/fully-excluded inferred stratum; a zero fixed-universe inferred denominator is reported as undefined (—), not zero.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 18 | 850.47 | 0.2362 | 0.2191 | 371.1 |

Declared amendment CPU-hour budget: 3.0000; inference 900 seconds, extraction 300 seconds per outcome. Clustering has a separate shared preprocessing allowance; host pair mapping/export is outside wrapped resource totals.

## Orchard

Amendment accounting: **9/9 planned outcomes retained**; 9 validated; 9/9 have validated artifacts or a classified retained failure. Original qualification counts are unchanged.

| Case | Mode | Amendment reason | Family / stratum | Status | Total coverage | Forced coverage | Inferred coverage | Retained inferred pairs | Clipped observations |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | oracle-truth-noise-exclusion | model-violation / conipher-noise | validated | 0.3734 | 1.0000 | 0.0000 | 0 | 1769 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 132306 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.9088 | 1.0000 | 0.8768 | 116626 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 123052 | 1496 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.8159 | 1.0000 | 0.7644 | 107356 | 1496 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 273683 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 270683 | 1255 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1255 |

Statuses: validated=9.

Inferred coverage uses all non-forced fixed-universe pairs, including excluded pairs. Zero retained inferred pairs flag a single-cluster/fully-excluded inferred stratum; a zero fixed-universe inferred denominator is reported as undefined (—), not zero.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 18 | 40.64 | 0.0113 | 0.0108 | 146.5 |

Declared amendment CPU-hour budget: 3.0000; inference 900 seconds, extraction 300 seconds per outcome. Clustering has a separate shared preprocessing allowance; host pair mapping/export is outside wrapped resource totals.

## fastBE

Amendment accounting: **9/9 planned outcomes retained**; 9 validated; 9/9 have validated artifacts or a classified retained failure. Original qualification counts are unchanged.

| Case | Mode | Amendment reason | Family / stratum | Status | Total coverage | Forced coverage | Inferred coverage | Retained inferred pairs | Clipped observations |
|---|---|---|---|---|---:|---:|---:|---:|---:|
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | oracle-truth-noise-exclusion | model-violation / conipher-noise | validated | 0.3734 | 1.0000 | 0.0000 | 0 | 1769 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 132306 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.9088 | 1.0000 | 0.8768 | 116626 | 1584 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | positive-perturbation | model-violation / mutation-loss | validated | 1.0000 | 1.0000 | 1.0000 | 123052 | 1496 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | positive-perturbation | model-violation / mutation-loss | validated | 0.8159 | 1.0000 | 0.7644 | 107356 | 1496 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 273683 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1253 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 270683 | 1255 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | positive-perturbation | model-violation / copy-number-error | validated | 1.0000 | 1.0000 | 1.0000 | 314901 | 1255 |

Statuses: validated=9.

Inferred coverage uses all non-forced fixed-universe pairs, including excluded pairs. Zero retained inferred pairs flag a single-cluster/fully-excluded inferred stratum; a zero fixed-universe inferred denominator is reported as undefined (—), not zero.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 9 | 11.34 | 0.0032 | 0.0029 | 54.5 |

Declared amendment CPU-hour budget: 3.0000; inference 900 seconds, extraction 300 seconds per outcome. Clustering has a separate shared preprocessing allowance; host pair mapping/export is outside wrapped resource totals.

## Coverage finding

The original CONIPHER_Noise estimated partition retained 696 of 1070 mutations in 1 cluster and excluded 374. Streaming recomputation covered 9 saved pair tables from 4 tools. The first table has 241860 forced pairs with resolved mass 241860.0, 330055 inferred pairs with resolved mass 0.0, and 571915 total pairs. The saved counts establish a real single-cluster collapse, not a coverage defect. All original pair-table hashes were unchanged. See the canonical schema for definitions.

## Provenance correction

The local correction receipt covers 4 positive-perturbation cases. Their generic identity/eligibility field source is qualification_amendments.json rather than the original PhyClone panel. The receipt records each original metadata SHA-256 and the corrected manifest SHA-256; original canonical and prepared bytes remain preserved. Observation-source provenance is unchanged. Fresh canonical loads use the corrected source directly. Receipt: runs/qualification_amendments_provenance.json.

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

