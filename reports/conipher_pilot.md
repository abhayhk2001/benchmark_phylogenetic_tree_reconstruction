# CONIPHER pilot readiness

CONIPHER manifest SHA-256: `4a74246e557c8b8788900460070e531639dd64238e3b92277ff0394ae872ec08`; frozen PhyClone source-panel SHA-256: `78d0e05b24594ff6cd85a2ed852d7ec14ea194b378804dd2863eab19c63a56ad`. Cases, selected samples, strata and bundle-1 partitions are reused unchanged. Archived clusters, CCFs, pass/fail status and outputs select no case or setting.

Native resource gate: **0/21 declared pilot inference/extraction pairs validated on native x86-64 Linux**. The gate remains open until the full native pilot and its stability assessment are complete; no native capacity or CONIPHER setting recommendation is made.

The panel declares 21 inference jobs and 21 extraction jobs: two representative/hard cases × five R seed bundles × alternative-search limits {5, 10}, plus one same-seed repeat. Every seed uses the same hashed bundle-1 input partition. The direct path at limit 5 must reproduce primary trees, assignments and merges before the increased-effort path is admitted. Envelope: 1 CPU, one numerical-library thread, 6g memory, 3600-second inference and 600-second extraction caps, 26 allocated CPU-hour budget.

## Accounted outcomes and resources

Retained pilot outcomes: 0/21; native eligible: 0. Pending inference/extraction job pairs: 21. Statuses: not_run=21.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| No retained executions | 0 | — | — | — | — |

Missing peak-RSS or CPU measurements are unavailable, not zero. Native eligibility requires emulated=false, a Linux x86-64 host and an x86-64 container in both execution records. Emulated validation cannot establish timing or settings.

## Stability and open gates

Alternative-tree support is an unweighted fraction over unique native alternatives (`unweighted_unique_alternative_tree_fraction`), with the unique alternative count as denominator. It is distinct from original-input seed variation and future count-bootstrap stability. SCE and edge-probability scores are diagnostics only. The representative is the native default tree; trunk mutations belong to a biological clone. Same-input-cluster pairs are cluster-forced; merge-induced same-clone pairs are inferred and reported separately.

Native seed-to-seed default-tree identity and relationship variation (forced and inferred separately), same-seed reproducibility, alternative-set size/overlap, effort effects and search-restriction warnings, merges/removals and resource/failure assessment remain unassessed until native evidence exists. Identical outputs across distinct seeds must be reported as effectively deterministic; artificial seed repetition is not requested for later experiments. Increased-effort results are never pooled with primary outputs.

Common eligibility excludes fractional/unsupported CN, missing selected-sample observations, zero depth, missing purity and zero tumour CN before inference; excluded mutations retain unresolved mass in the fixed universe. The estimator assumes one mutant copy per affected cancer cell: MUT_COPY = VAF × (purity × tumour CN + (1 − purity) × normal CN) / purity, and CCF = min(1, MUT_COPY). Clipped observation counts diagnose multiplicity/CN mismatch; multiplicity-aware estimation and the labelled fractional-CN sensitivity remain deferred. D3 is CONIPHER's development cohort, and published trees are CONIPHER-derived; this reference circularity prevents independent agreement claims. Published trees and PhyloCCFs are never selectors or inputs. Full-benchmark B = 100 and 20–30 tumours per cell remain provisional pending native/comparator pilots and fresh held-out simulations.

The CONIPHER change remains active. Archive only after the native gate is complete and the dependent PhyClone change has been archived.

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

