# Pairtree adapter validation

Shared manifest SHA-256: `e737989ef40f06ad2e6a2870297682686ff1c71870473f6450bbbf52a5128d43`; frozen PhyClone source-panel SHA-256: `78d0e05b24594ff6cd85a2ed852d7ec14ea194b378804dd2863eab19c63a56ad`. Cases, selected samples, strata and bundle-1 partitions are reused unchanged. Archived clusters, output status and reconstructions select no input or setting.

Validation accounting: **26/26 planned outcomes retained**; 24 have validated native artifacts. Every planned outcome has a result or classified failure.

## Observation-derived inputs and coverage

The observation-only estimator assumes one mutant copy per affected cancer cell: ω = purity / (purity × tumour CN + (1 − purity) × normal CN). MUT_COPY = VAF / ω and CCF = min(1, MUT_COPY). Clipped observation counts diagnose multiplicity/CN mismatch and are not corrected by changing the frozen estimator. Common eligibility excludes fractional/unsupported CN, missing selected-sample observations, zero depth, missing purity and zero tumour CN before inference; excluded mutations retain unresolved excluded mass in the fixed universe. The one-copy estimator/multiplicity and fractional-CN eligibility decisions remain open items for the settings freeze. Full-benchmark B = 100 and 20–30 tumours per cell remain provisional pending native pilots, fresh held-out simulations and the remaining comparator gates (fastBE/pearsim licence confirmation is deferred to the user and is not a gate; those artifacts stay local-only). D3 has no independent published-tree reference: the cohort and trees are CONIPHER-derived; published outputs never select inputs, partitions, settings or eligibility.

| Case | Pre-run excluded mutations | Clipped observations | Same PhyClone/CONIPHER exclusion sets |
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

Clipping counts cover all estimator-supported observations, including mutations excluded because another selected observation is unsupported. Missing artifacts are unavailable, not zero.

D2 comprises 6 assay configurations within 3 patients; six configurations are not six independent patients. Primary-clean and model-violation strata are reported separately. CONIPHER noise is a model-violation stratum despite its unchanged source-panel label conipher-noise. Literal source-panel zero-CN-error and zero-loss controls do not establish robustness to positive perturbations.

Paired execution-result input checks: 25/25 available case/mode outcomes have identical input artifact and .ssm/.params.json hashes. Missing input hashes do not establish shared-byte agreement.

Official example parity: passed. Same-seed extracted values identical: True. Same-seed archive bytes identical: not assessed. Same-seed member payloads identical: not assessed. Archive-byte equality is distinct from extracted-value equality; one official example cannot establish effective determinism across cases or distinct seeds.

## Archived-input cross-check

| Case | Raw-field comparison | Observations | Unexplained count/identity differences | Explained ω differences | Unexplained ω differences | Archived garbage mutations |
|---|---|---:|---:|---:|---:|---:|
| D1-CONIPHER_No-Noise-LTXSIM001 | independent | 2370 | 0 | 2370 | 0 | 0 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | round-trip | 24000 | 0 | 0 | 0 | 0 |
| D2-p2_wgs-p2 | independent | 20240 | 0 | 20240 | 0 | 0 |

D1-CONIPHER_No-Noise-LTXSIM001 `alt_counts`: independent; canonical source `data/extracted/D1/CONIPHER_No-Noise/data_archive/LTXSIM001/program_inputs/conipher/LTXSIM001_TX.tsv`; archived comparison `data/extracted/D1/CONIPHER_No-Noise/data_archive/LTXSIM001/program_inputs/pairtree/corrected_ssms.tsv`.

D1-CONIPHER_No-Noise-LTXSIM001 `ref_counts`: independent; canonical source `data/extracted/D1/CONIPHER_No-Noise/data_archive/LTXSIM001/program_inputs/conipher/LTXSIM001_TX.tsv`; archived comparison `data/extracted/D1/CONIPHER_No-Noise/data_archive/LTXSIM001/program_inputs/pairtree/corrected_ssms.tsv`.

D1-CONIPHER_No-Noise-LTXSIM001 `depth`: independent; canonical source `data/extracted/D1/CONIPHER_No-Noise/data_archive/LTXSIM001/program_inputs/conipher/LTXSIM001_TX.tsv`; archived comparison `data/extracted/D1/CONIPHER_No-Noise/data_archive/LTXSIM001/program_inputs/pairtree/corrected_ssms.tsv`.

D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 `alt_counts`: round-trip; canonical source `data/extracted/D1/Pairtree/data_archive/sim_K30_S10_T1000_M3000_run1/program_inputs/pairtree/corrected_ssms.tsv`; archived comparison `data/extracted/D1/Pairtree/data_archive/sim_K30_S10_T1000_M3000_run1/program_inputs/pairtree/corrected_ssms.tsv`.

D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 `ref_counts`: round-trip; canonical source `data/extracted/D1/Pairtree/data_archive/sim_K30_S10_T1000_M3000_run1/program_inputs/pairtree/corrected_ssms.tsv`; archived comparison `data/extracted/D1/Pairtree/data_archive/sim_K30_S10_T1000_M3000_run1/program_inputs/pairtree/corrected_ssms.tsv`.

D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 `depth`: round-trip; canonical source `data/extracted/D1/Pairtree/data_archive/sim_K30_S10_T1000_M3000_run1/program_inputs/pairtree/corrected_ssms.tsv`; archived comparison `data/extracted/D1/Pairtree/data_archive/sim_K30_S10_T1000_M3000_run1/program_inputs/pairtree/corrected_ssms.tsv`.

D2-p2_wgs-p2 `alt_counts`: independent; canonical source `data/extracted/D2/HGSOC/configs/p2_wgs/data_archive/p2/program_inputs/conipher/conipher_tree_build_only_input.tsv`; archived comparison `data/extracted/D2/HGSOC/configs/p2_wgs/data_archive/p2/program_inputs/pairtree/ssms.tsv`.

D2-p2_wgs-p2 `ref_counts`: independent; canonical source `data/extracted/D2/HGSOC/configs/p2_wgs/data_archive/p2/program_inputs/conipher/conipher_tree_build_only_input.tsv`; archived comparison `data/extracted/D2/HGSOC/configs/p2_wgs/data_archive/p2/program_inputs/pairtree/ssms.tsv`.

D2-p2_wgs-p2 `depth`: independent; canonical source `data/extracted/D2/HGSOC/configs/p2_wgs/data_archive/p2/program_inputs/conipher/conipher_tree_build_only_input.tsv`; archived comparison `data/extracted/D2/HGSOC/configs/p2_wgs/data_archive/p2/program_inputs/pairtree/ssms.tsv`.

Saved cross-check records: 3/3. Missing records do not establish agreement. All ω differences are checked against purity/(purity × tumour CN + (1 − purity) × normal CN); local records retain the formula operands and archived/exported values. Archived garbage differs by exclusion policy: the benchmark drops common/estimator exclusions and writes garbage=[]; archived flags do not choose eligibility. FS-CRP has no archived Pairtree or Orchard input; no agreement is claimed. Raw-field independence or round-trip status names the actual canonical source file; a same-file count comparison is not independent validation.

## Representatives, native support and retained failures

The representative is explicit argmax prob. Native support uses prob = softmax(log count + llh) over unique structures; count is not applied again. It is not the proportion of sampled MCMC trees. Per-chain acceptance rates and clustrel_posterior are diagnostics only. Normalization: `pairtree_documented_tree_probability`. Native support, original-input seed variation and future count-bootstrap stability are distinct quantities. Same-input-cluster pairs are cluster-forced; other pairs are inferred. Neither tool merges or splits supplied clusters. Invalid support weights produce incomplete_uncertainty_extraction while the valid representative is retained separately.

| Case | Mode | Status | Candidates | Unique structures | Representative index | Tie | Representative coverage | Forced coverage | Inferred coverage | Forced pairs | Inferred pairs | Native-support coverage |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 12524306 | 37470694 | 1.0000 |
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | synthetic-oracle | timeout | — | — | — | — | — | — | — | — | — | — |
| D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 2 | 2 | 0 | no | 0.6604 | 1.0000 | 0.4733 | 167659 | 304247 | 0.6604 |
| D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 25 | 25 | 0 | no | 0.6604 | 1.0000 | 0.5059 | 147579 | 324327 | 0.6604 |
| D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 25 | 25 | 0 | no | 0.6604 | 1.0000 | 0.5962 | 75001 | 396905 | 0.6604 |
| D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 0.4229 | 1.0000 | 0.0000 | 241860 | 330055 | 0.4229 |
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | unsupported_input | — | — | — | — | — | — | — | — | — | — |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 3 | 3 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 198718 | 273188 | 1.0000 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 33 | 33 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 157005 | 314901 | 1.0000 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 54611 | 125089 | 1.0000 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | validated | 1 | 1 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 54422 | 125278 | 1.0000 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | estimated-pyclone-vi | validated | 2 | 2 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 447641 | 4050859 | 1.0000 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | synthetic-oracle | validated | 56 | 56 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 296936 | 4201564 | 1.0000 |
| D2-p2_wgs-p2 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 3912773 | 8886497 | 1.0000 |
| D2-p2_wgs-p2 | archived-hgsoc-study | validated | 2 | 2 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 3332378 | 9466892 | 1.0000 |
| D2-p2_wgs_t-p2 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 3943334 | 8855936 | 1.0000 |
| D2-p2_wgs_t-p2 | archived-hgsoc-study | validated | 2 | 2 | 0 | no | 1.0000 | 1.0000 | 1.0000 | 3339017 | 9460253 | 1.0000 |
| D2-p3_wgs-p3 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 0.9986 | 1.0000 | 0.9973 | 2004941 | 2146580 | 0.9986 |
| D2-p3_wgs-p3 | archived-hgsoc-study | validated | 1 | 1 | 0 | no | 0.9986 | 1.0000 | 0.9979 | 1365569 | 2785952 | 0.9986 |
| D2-p3_wgs_t-p3 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 0.9986 | 1.0000 | 0.9969 | 2286142 | 1865379 | 0.9986 |
| D2-p3_wgs_t-p3 | archived-hgsoc-study | validated | 1 | 1 | 0 | no | 0.9986 | 1.0000 | 0.9979 | 1378080 | 2773441 | 0.9986 |
| D2-p9_wgs-p9 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 0.9960 | 1.0000 | 0.9925 | 950248 | 1076843 | 0.9960 |
| D2-p9_wgs-p9 | archived-hgsoc-study | validated | 1 | 1 | 0 | no | 0.9960 | 1.0000 | 0.9926 | 939384 | 1087707 | 0.9960 |
| D2-p9_wgs_t-p9 | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 0.9960 | 1.0000 | 0.9928 | 915925 | 1111166 | 0.9960 |
| D2-p9_wgs_t-p9 | archived-hgsoc-study | validated | 1 | 1 | 0 | no | 0.9960 | 1.0000 | 0.9926 | 941670 | 1085421 | 0.9960 |
| D3 aggregate | estimated-pyclone-vi | validated | 1 | 1 | 0 | no | 0.9892 | 1.0000 | 0.9829 | 25443 | 43192 | 0.9892 |

Statuses: timeout=1; unsupported_input=1; validated=24.

| Stratum | Outcomes | Validated | Classified failures | Missing |
|---|---:|---:|---:|---:|
| D3 aggregate | 1 | 1 | 0 | 0 |
| conipher-clean | 3 | 3 | 0 | 0 |
| conipher-noise | 2 | 1 | 1 | 0 |
| copy-number-error | 2 | 2 | 0 | 0 |
| hgsoc | 12 | 12 | 0 | 0 |
| mutation-loss | 2 | 2 | 0 | 0 |
| pearsim/pairtree | 4 | 3 | 1 | 0 |

A nonzero native exit is a failure even if it wrote an .npz; partial outputs are never salvaged. A valid representative with invalid support remains labelled incomplete_uncertainty_extraction. See the [pinned source contract](../docs/pairtree_orchard_output_semantics.md).

## Resources and readiness

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| Emulated (correctness only) | 49 | 1852.42 | 0.5146 | 0.2298 | 397.2 |

Validation caps: 900 seconds inference and 300 seconds extraction; 12 allocated CPU-hour budget per tool. Allocated CPU-hours are CPUs × wall time; measured CPU-hours are GNU time user + system time when available. Host-side canonical mapping and pair-table export are outside these wrapped measurements. Emulated measurements establish correctness only and never size the benchmark. Native pilot and full-benchmark gates remain open.

## Reproduction

Run from `benchmarking/` with existing frozen canonical cases and bundle-1 partitions:

```sh
python3 -I scripts/phyclone_panel.py check
python3 -I scripts/conipher_panel.py check
python3 -I scripts/pairtree_orchard_panel.py check
python3 -I scripts/morris_adapter.py crosscheck
python3 -I scripts/run_pairtree.py example-parity
python3 -I scripts/run_pairtree.py validation
python3 -I scripts/run_pairtree.py pilot
python3 -I scripts/pairtree_orchard_reports.py
python3 -I -m unittest discover -s tests
openspec validate validate-pairtree-orchard-adapters-and-pilot --strict
```

The pilot requires native x86-64 Linux. These are reproduction instructions, not a claim that every
command passed. Failed runs and partial artifacts are retained. Canonical observations, identifiers,
input mappings, `.npz` extracts, native pair tables and run-level records remain under ignored
`data/` and `runs/`. Reports contain public D1/D2 case labels and numeric D3 aggregates only.

