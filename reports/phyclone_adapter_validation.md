# PhyClone adapter validation

Panel manifest SHA-256: `78d0e05b24594ff6cd85a2ed852d7ec14ea194b378804dd2863eab19c63a56ad`. Selection follows identifiers and metadata; archived pass/fail status and accuracy do not select cases. D1 archived cases are qualification material; fresh held-out simulation experiments remain required.

Validation accounting: **27/27 planned case/mode/configuration runs retained**; 24 have validated native artifacts. Every planned run has a result.

## Canonical data and exclusions

Counts, purity and copy number come from observation sources. Evaluation records stay separate; oracle inputs use explicitly labelled clusters and observation-derived prevalence or the declared global loss prior. Fractional CN is excluded with its source value retained, never rounded. Exclusions retain the fixed mutation universe and unresolved pair denominators.

| Case | Mutations | Selected samples | Unsupported-CN observations | Unsupported-CN mutations | Pre-run excluded mutations |
|---|---:|---:|---:|---:|---:|
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | 10000 | 100 | 0 | 0 | 0 |
| D1-CONIPHER_No-Noise-LTXSIM001 | 972 | 3 | 456 | 182 | 182 |
| D1-CONIPHER_Noise-LTXSIM001 | 1070 | 3 | 874 | 374 | 374 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | 972 | 3 | 0 | 0 | 0 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | 600 | 8 | 0 | 0 | 0 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | 3000 | 8 | 0 | 0 | 0 |
| D2-p2_wgs-p2 | 5060 | 4 | 0 | 0 | 0 |
| D2-p2_wgs_t-p2 | 5060 | 4 | 0 | 0 | 0 |
| D2-p3_wgs-p3 | 2882 | 4 | 0 | 0 | 2 |
| D2-p3_wgs_t-p3 | 2882 | 4 | 0 | 0 | 2 |
| D2-p9_wgs-p9 | 2014 | 5 | 0 | 0 | 4 |
| D2-p9_wgs_t-p9 | 2014 | 5 | 0 | 0 | 4 |

D1/D2 canonical cases loaded: 12/12. HGSOC is nested as 3 patients with 6 assay configurations; configurations are not independent patients. CONIPHER noise is a model-violation stratum despite its acquisition inventory label. FS-CRP is PhyClone-originated and is reported separately.

Literal sorted selection picks loss 0.0 and CN-error 0.0 controls. Positive-perturbation robustness is not established by this panel. The prespecified cases are retained without replacement.

The hard case has 30 biological clones excluding artificial root 0 and eight prespecified samples. 0 clones have exactly zero clonal prevalence throughout the subset; 0 have exactly zero cellular prevalence. This is a timing/stability case, not an accuracy experiment.

D3 aggregate selection: 5 eligible regions, 371 mutations and 1855 observation-grid rows; 853 measured zero-alternate rows, 0 missing rows and 10 excluded rows. Resolved identifiers and derived tables remain local.

## Input cross-check and configuration

Archived-input cross-check records: 3; 1022610 observation rows checked; 0 field/key differences. Missing cross-check records are not evidence of agreement.

Observed coordinates, counts, CN and purity are compared with archived `phyclone_outliers` inputs. Cluster differences are intentional across estimated, oracle, archived HGSOC study and clustervars sensitivity modes. Unsupported CN and missing/zero-major-CN exclusions are accounted before inference.

Primary outlier configuration: frozen after cross-check as `--assign-loss-prob --outlier-prob 0.001 --high-loss-prob 0.4`. Observation-derived chrom and estimated/study cluster prevalence feed loss assignment; oracle/clustervars use the labelled global prior. The naive FS-CRP check is separate.

Historical flag uncertainty (manifest): Archived input files expose chrom and cellular_prevalence but no original run command. Exact historical flags are unverified. Chosen from pinned README outlier-modelling section and data/pyclone.py; not inferred from results.

## Native artifacts and retained failures

| Case | Preprocessing | Configuration | Status | Retained samples | Native-support coverage | Forced coverage | Inferred coverage | Forced pairs | Inferred pairs |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | estimated-pyclone-vi | primary | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 12524306 | 37470694 |
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | synthetic-oracle | primary | timeout | — | — | — | — | — | — |
| D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | primary | validated | 500 | 0.6604 | 1.0000 | 0.4733 | 167659 | 304247 |
| D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | primary | validated | 500 | 0.6604 | 1.0000 | 0.5059 | 147579 | 324327 |
| D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | primary | validated | 500 | 0.6604 | 1.0000 | 0.5962 | 75001 | 396905 |
| D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | primary | validated | 500 | 0.4229 | 1.0000 | 0.0000 | 241860 | 330055 |
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | primary | unsupported_input | — | — | — | — | — | — |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | primary | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 198718 | 273188 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | primary | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 157005 | 314901 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | primary | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 54611 | 125089 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | primary | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 54422 | 125278 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | naive | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 54611 | 125089 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | estimated-pyclone-vi | primary | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 447641 | 4050859 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | synthetic-oracle | primary | timeout | — | — | — | — | — | — |
| D2-p2_wgs-p2 | estimated-pyclone-vi | primary | validated | 500 | 0.9953 | 1.0000 | 0.9932 | 3912773 | 8886497 |
| D2-p2_wgs-p2 | archived-hgsoc-study | primary | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 3332378 | 9466892 |
| D2-p2_wgs_t-p2 | estimated-pyclone-vi | primary | validated | 500 | 0.9886 | 0.9999 | 0.9835 | 3943334 | 8855936 |
| D2-p2_wgs_t-p2 | archived-hgsoc-study | primary | validated | 500 | 1.0000 | 1.0000 | 1.0000 | 3339017 | 9460253 |
| D2-p3_wgs-p3 | estimated-pyclone-vi | primary | validated | 500 | 0.9986 | 1.0000 | 0.9973 | 2004941 | 2146580 |
| D2-p3_wgs-p3 | archived-hgsoc-study | primary | validated | 500 | 0.9039 | 0.9963 | 0.8586 | 1365569 | 2785952 |
| D2-p3_wgs_t-p3 | estimated-pyclone-vi | primary | validated | 500 | 0.9986 | 1.0000 | 0.9969 | 2286142 | 1865379 |
| D2-p3_wgs_t-p3 | archived-hgsoc-study | primary | validated | 500 | 0.9058 | 0.9964 | 0.8608 | 1378080 | 2773441 |
| D2-p9_wgs-p9 | estimated-pyclone-vi | primary | validated | 500 | 0.9891 | 1.0000 | 0.9795 | 950248 | 1076843 |
| D2-p9_wgs-p9 | archived-hgsoc-study | primary | validated | 500 | 0.9960 | 1.0000 | 0.9926 | 939384 | 1087707 |
| D2-p9_wgs_t-p9 | estimated-pyclone-vi | primary | validated | 500 | 0.9945 | 1.0000 | 0.9900 | 915925 | 1111166 |
| D2-p9_wgs_t-p9 | archived-hgsoc-study | primary | validated | 500 | 0.9960 | 1.0000 | 0.9926 | 941670 | 1085421 |
| D3 aggregate | estimated-pyclone-vi | primary | validated | 500 | 0.9892 | 1.0000 | 0.9829 | 25443 | 43192 |

Statuses: timeout=2; unsupported_input=1; validated=24.

The noise-case oracle is unsupported because 42 exported mutations have no true biological clone. Their evaluation assignment -1 is not exported as a biological input cluster. The full universe remains unresolved for this failed oracle run; estimated-input inference is separate.

Timeouts retain partial artifacts under the declared 300-second limit per wrapped job. Emulated timeout evidence does not establish native capacity.

The adapter initially rejected observed HGSOC cluster-prevalence estimates above 1 in 6 configurations. The check now matches the pinned native input schema: finite, nonnegative estimates are preserved without clamping. Original failed attempts remain in ignored retry archives.

Native support uses post-burn-in stored-sample counts with the full denominator. `log_p` is not a probability. MAP follows native joint-likelihood selection; consensus retains its separately labelled native joint-likelihood weighting. Artificial root is excluded; clone -1 is unresolved lost/outlier. Forced-cluster and inferred-pair coverage remain separate. Failed cases keep unresolved run_failed mass. See [verified source semantics](../docs/phyclone_trace_semantics.md).

## Correctness versus readiness

Unit fixtures and image-level checks establish adapter behavior; the validation table records actual successful artifacts and retained failures. Some planned artifacts are missing or failed, so complete panel artifact validation remains open.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 50 | 2013.86 | 0.5594 | 0.3886 | 1651.4 |

This resource table covers retained inference and summary jobs; preprocessing resources remain in their local wrapper records. Resource numbers on emulation are correctness evidence only. Seed/chain stability, native capacity and inference-setting recommendations remain separate pilot gates. Full-benchmark B = 100 and 20–30 tumours per cell remain provisional pending comparator pilots. fastBE and pearsim licence restrictions remain listed in the [foundation status](foundation_status.md).

Recorded integration verification: **77 unit tests passed**, including the acquisition suite. Strict OpenSpec validation passed.

## Reproduction

Run from `benchmarking/`, retaining restricted data and derived tables under ignored `data/` and `runs/`:

```sh
python3 -I scripts/check_manifest.py
python3 -I scripts/phyclone_panel.py check
python3 -I scripts/load_cases.py
python3 -I scripts/load_d3.py
python3 -I scripts/run_phyclone.py validation
python3 -I scripts/run_phyclone.py pilot
python3 -I scripts/phyclone_reports.py
python3 -I -m unittest discover -s tests
openspec validate validate-phyclone-adapters-and-pilot --strict
```

The pilot command requires native x86-64 Linux. Listed commands are reproduction instructions, not a claim that all checks passed. Existing runs are verified and reused; failed executions and partial artifacts remain local. For a repeated D3 loader check, choose a new `--run-id` or explicitly add `--force` to `load_d3.py`.

