# CONIPHER adapter validation

CONIPHER manifest SHA-256: `4a74246e557c8b8788900460070e531639dd64238e3b92277ff0394ae872ec08`; frozen PhyClone source-panel SHA-256: `78d0e05b24594ff6cd85a2ed852d7ec14ea194b378804dd2863eab19c63a56ad`. Cases, selected samples, strata and bundle-1 partitions are reused unchanged. Archived clusters, CCFs, pass/fail status and outputs select no case or setting.

Validation accounting: **26/26 planned outcomes retained**; 23 have validated native artifacts. Every planned outcome has a result or classified failure.

## Observation-derived inputs and coverage

Common eligibility excludes fractional/unsupported CN, missing selected-sample observations, zero depth, missing purity and zero tumour CN before inference; excluded mutations retain unresolved mass in the fixed universe. The estimator assumes one mutant copy per affected cancer cell: MUT_COPY = VAF × (purity × tumour CN + (1 − purity) × normal CN) / purity, and CCF = min(1, MUT_COPY). Clipped observation counts diagnose multiplicity/CN mismatch; multiplicity-aware estimation and the labelled fractional-CN sensitivity remain deferred. D3 is CONIPHER's development cohort, and published trees are CONIPHER-derived; this reference circularity prevents independent agreement claims. Published trees and PhyloCCFs are never selectors or inputs. Full-benchmark B = 100 and 20–30 tumours per cell remain provisional pending native/comparator pilots and fresh held-out simulations.

| Case | Pre-run excluded mutations | Clipped observations | Same PhyClone exclusion set |
|---|---:|---:|---|
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | 0 | 3433 | yes |
| D1-CONIPHER_No-Noise-LTXSIM001 | 182 | 1255 | yes |
| D1-CONIPHER_Noise-LTXSIM001 | 374 | 1769 | yes |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | 0 | 1257 | yes |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | 0 | 1655 | yes |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | 0 | 0 | yes |
| D2-p2_wgs-p2 | 0 | 7435 | yes |
| D2-p2_wgs_t-p2 | 0 | 7430 | yes |
| D2-p3_wgs-p3 | 2 | 5824 | yes |
| D2-p3_wgs_t-p3 | 2 | 5821 | yes |
| D2-p9_wgs-p9 | 4 | 5601 | yes |
| D2-p9_wgs_t-p9 | 4 | 5618 | yes |
| D3 aggregate | 2 | 293 | yes |

Saved correctness evidence: Primary/direct path parity: passed; Four unconsumed-column invariance checks: passed; Existing pair-row byte compatibility: passed.

Clipping counts cover all estimator-supported observations in the selected-sample grid, including mutations excluded because another selected observation is unsupported.

Pinned R scalar comparison: 6 fixtures; maximum absolute error 1.1102e-16. This correctness check is separate from native pilot timing.

D2 comprises 6 assay configurations within 3 patients; six configurations are not six independent patients. Primary-clean and model-violation strata remain separate. The literal sorted panel includes zero-CN-error and zero-loss controls; positive-perturbation robustness is not established.

## Archived-input cross-check

| Case | Raw-field comparison | Observation rows | Unexplained raw differences | MUT_COPY differences | CCF_OBS differences | CCF_PHYLO differences |
|---|---|---:|---:|---:|---:|---:|
| D1-CONIPHER_No-Noise-LTXSIM001 | round-trip canonical source | 2370 | 0 | 2256 | 1835 | 1835 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | independent counts; coordinate round-trip | 24000 | 0 | 0 | 20327 | 20327 |
| D2-p2_wgs-p2 | round-trip canonical source | 20240 | 0 | 12374 | 12332 | 12332 |

Saved cross-check records: 3/3. Missing records do not establish agreement. Raw fields are matched after declared sample-code normalization, selected-biopsy filtering and common eligibility; CN alleles are sorted major/minor. Derived-field differences follow the declared observation-only estimator and capped CCF, rather than archived multiplicity/CCF. FS-CRP has no archived CONIPHER input; no cross-check or agreement is claimed.

Saved estimator formula checks: 139830 fields; 0 formula mismatches; 0 unexplained derived-field differences.

## Native outputs and retained failures

Alternative-tree support is an unweighted fraction over unique native alternatives (`unweighted_unique_alternative_tree_fraction`), with the unique alternative count as denominator. It is distinct from original-input seed variation and future count-bootstrap stability. SCE and edge-probability scores are diagnostics only. The representative is the native default tree; trunk mutations belong to a biological clone. Same-input-cluster pairs are cluster-forced; merge-induced same-clone pairs are inferred and reported separately.

| Case | Mode | Status | Unique alternatives | Default coverage | Forced coverage | Inferred coverage | Merge-induced pairs | Native excluded mutations |
|---|---|---|---:|---:|---:|---:|---:|---:|
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | estimated-pyclone-vi | timeout | — | — | — | — | — | — |
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | synthetic-oracle | timeout | — | — | — | — | — | — |
| D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 2 | 0.6604 | 1.0000 | 0.4733 | 0 | 0 |
| D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 52 | 0.6554 | 1.0000 | 0.4986 | 0 | 3 |
| D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 28 | 0.6438 | 0.9994 | 0.5766 | 0 | 10 |
| D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1 | 0.4229 | 1.0000 | 0.0000 | 0 | 0 |
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | unsupported_input | — | — | — | — | — | — |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 3 | 1.0000 | 1.0000 | 1.0000 | 0 | 0 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 109 | 0.9979 | 1.0000 | 0.9969 | 0 | 1 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | validated | 1 | 0.9088 | 0.9968 | 0.8703 | 0 | 28 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | validated | 1 | 0.9088 | 0.9967 | 0.8706 | 0 | 28 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | estimated-pyclone-vi | validated | 93 | 1.0000 | 1.0000 | 1.0000 | 0 | 0 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | synthetic-oracle | validated | 2168 | 0.8354 | 0.9440 | 0.8277 | 0 | 258 |
| D2-p2_wgs-p2 | estimated-pyclone-vi | validated | 1 | 0.9953 | 1.0000 | 0.9932 | 0 | 12 |
| D2-p2_wgs-p2 | archived-hgsoc-study | validated | 1 | 0.9130 | 0.9924 | 0.8851 | 0 | 225 |
| D2-p2_wgs_t-p2 | estimated-pyclone-vi | validated | 1 | 0.8416 | 0.9808 | 0.7796 | 0 | 418 |
| D2-p2_wgs_t-p2 | archived-hgsoc-study | validated | 1 | 0.9142 | 0.9927 | 0.8865 | 0 | 222 |
| D2-p3_wgs-p3 | estimated-pyclone-vi | validated | 1 | 0.8455 | 0.9928 | 0.7079 | 0 | 230 |
| D2-p3_wgs-p3 | archived-hgsoc-study | validated | 1 | 0.8576 | 0.9945 | 0.7905 | 0 | 211 |
| D2-p3_wgs_t-p3 | estimated-pyclone-vi | validated | 1 | 0.9311 | 0.9979 | 0.8493 | 0 | 99 |
| D2-p3_wgs_t-p3 | archived-hgsoc-study | validated | 1 | 0.8596 | 0.9946 | 0.7924 | 0 | 208 |
| D2-p9_wgs-p9 | estimated-pyclone-vi | validated | 1 | 0.9921 | 1.0000 | 0.9851 | 0 | 4 |
| D2-p9_wgs-p9 | archived-hgsoc-study | validated | 1 | 0.9960 | 1.0000 | 0.9926 | 0 | 0 |
| D2-p9_wgs_t-p9 | estimated-pyclone-vi | validated | 1 | 0.6654 | 0.9565 | 0.4255 | 0 | 367 |
| D2-p9_wgs_t-p9 | archived-hgsoc-study | validated | 1 | 0.9960 | 1.0000 | 0.9926 | 0 | 0 |
| D3 aggregate | estimated-pyclone-vi | validated | 2 | 0.9892 | 1.0000 | 0.9829 | 612 | 0 |

Statuses: timeout=2; unsupported_input=1; validated=23.

| Stratum | Planned outcomes | Outcomes with native summaries | CN-removed cluster occurrences | Chromosome interpretation |
|---|---:|---:|---:|---|
| D3 aggregate | 1 | 1 | 0 | source chromosomes |
| conipher-clean | 3 | 3 | 0 | source chromosomes |
| conipher-noise | 2 | 1 | 0 | source chromosomes |
| copy-number-error | 2 | 2 | 0 | source chromosomes |
| hgsoc | 12 | 12 | 0 | source chromosomes |
| mutation-loss | 2 | 2 | 0 | synthetic chromosomes; removal is non-biological |
| pearsim/pairtree | 4 | 2 | 0 | synthetic chromosomes; removal is non-biological |

Removal totals sum occurrences across case/mode outcomes; missing native summaries do not imply zero removals. A native nonzero exit is a failure even if it wrote an RDS. Failed cases keep run_failed mass; native removals remain excluded. An incomplete alternative extraction retains the valid default separately. See [pinned source contract](../docs/conipher_output_semantics.md).

## Resources and readiness

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 48 | 6403.66 | 1.7788 | 1.2695 | 1304.2 |

Emulated runtime and memory measurements establish correctness only and do not size the benchmark. Allocated CPU hours are CPUs × wall time; measured CPU hours are GNU time user + system time when available. Validation caps: 900 seconds inference and 300 seconds extraction, budget 8 CPU hours; limits are not silently relaxed. Native pilot timing, original-input stability and settings assessment remain separate gates.

## Reproduction

Run from `benchmarking/` with existing frozen canonical and bundle-1 partition artifacts:

```sh
python3 -I scripts/phyclone_panel.py check
python3 -I scripts/conipher_panel.py check
python3 -I scripts/conipher_crosscheck.py
python3 -I scripts/run_conipher.py example-parity
python3 -I scripts/conipher_checks.py
python3 -I scripts/run_conipher.py validation
python3 -I scripts/run_conipher.py pilot
python3 -I scripts/conipher_reports.py
python3 -I -m unittest discover -s tests
openspec validate validate-conipher-adapters-and-pilot --strict
```

The pilot requires native x86-64 Linux. Commands reproduce the workflow; this list
does not claim they all passed. Existing executions are verified before reuse;
failures and partial artifacts remain in ignored `runs/`. Restricted observations,
identifiers, mappings, pair tables and RDS extracts remain in ignored `data/` or `runs/`.

