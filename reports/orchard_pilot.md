# Orchard pilot readiness

Shared manifest SHA-256: `e737989ef40f06ad2e6a2870297682686ff1c71870473f6450bbbf52a5128d43`; frozen PhyClone source-panel SHA-256: `78d0e05b24594ff6cd85a2ed852d7ec14ea194b378804dd2863eab19c63a56ad`. Cases, selected samples, strata and bundle-1 partitions are reused unchanged. Archived clusters, output status and reconstructions select no input or setting.

Native resource gate: **0/21 declared pilot inference/extraction pairs validated on native x86-64 Linux**. The gate remains open until the complete native pilot and stability assessment exist; no native capacity or Orchard setting recommendation is made.

Declared variants: two cases × five seed bundles × beam widths {1, 10}, plus one same-seed repeat; -n 1 -i 1. Every seed uses the same hashed bundle-1 partition. There are 21 inference and 21 extraction jobs, with 3600-second inference and 600-second extraction caps, 6g memory, single numerical-library threads and 26 allocated CPU-hour budget. Increased-effort outputs are never pooled with defaults.

## Accounted outcomes and resources

Retained pilot outcomes: 0/21; native eligible: 0. Pending inference/extraction pairs: 21. Statuses: not_run=21.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| No retained executions | 0 | — | — | — | — |

Missing RSS or CPU measurements are unavailable, not zero. Both execution records must have emulated=false, Linux x86-64 hosts and x86-64 containers to count toward the native gate.

## Stability and setting recommendation

The representative is explicit argmax llh, with native array order retained on ties and the tie recorded. The pinned source computes but does not apply parsimony scores. Native support uses prob = softmax(llh) over unique returned candidates; it is approximate candidate support, never a posterior or an enumeration. Normalization: `orchard_approximate_candidate_support`. Native support, original-input seed variation and future count-bootstrap stability are distinct quantities. Same-input-cluster pairs are cluster-forced; other pairs are inferred. Neither tool merges or splits supplied clusters. Invalid support weights produce incomplete_uncertainty_extraction while the valid representative is retained separately.

Seed-to-seed representative identity and relationship variation, with forced and inferred pairs separated, search-effort effects, native failures and resource cost remain unassessed until the native pilot assessment. Orchard additionally requires same-seed repeat identity, candidate-set size and beam-width effects. Identical outputs across distinct seeds must be reported as effectively deterministic; artificial seed repetition is forbidden. Same-seed example extracted identity alone is insufficient.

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

The change stays active. Archive only after both native gates and all integration tasks are complete and after the active PhyClone and CONIPHER changes are archived.

## Reproduction

Run from `benchmarking/` with existing frozen canonical cases and bundle-1 partitions:

```sh
python3 -I scripts/phyclone_panel.py check
python3 -I scripts/conipher_panel.py check
python3 -I scripts/pairtree_orchard_panel.py check
python3 -I scripts/morris_adapter.py crosscheck
python3 -I scripts/run_orchard.py example-parity
python3 -I scripts/run_orchard.py validation
python3 -I scripts/run_orchard.py pilot
python3 -I scripts/pairtree_orchard_reports.py
python3 -I -m unittest discover -s tests
openspec validate validate-pairtree-orchard-adapters-and-pilot --strict
```

The pilot requires native x86-64 Linux. These are reproduction instructions, not a claim that every
command passed. Failed runs and partial artifacts are retained. Canonical observations, identifiers,
input mappings, `.npz` extracts, native pair tables and run-level records remain under ignored
`data/` and `runs/`. Reports contain public D1/D2 case labels and numeric D3 aggregates only.

