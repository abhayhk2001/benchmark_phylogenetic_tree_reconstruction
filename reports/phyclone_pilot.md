# PhyClone pilot readiness

Panel manifest SHA-256: `78d0e05b24594ff6cd85a2ed852d7ec14ea194b378804dd2863eab19c63a56ad`. Selection follows identifiers and metadata; archived pass/fail status and accuracy do not select cases. D1 archived cases are qualification material; fresh held-out simulation experiments remain required.

Native resource gate: **0/40 planned pilot variants validated on native x86-64 Linux**. The gate is open; no native capacity or inference settings are recommended.

The prespecified pilot contains 2 representative/hard cases, 5 seed bundles, chain variants 1, 4, and 2 iteration efforts. Budget: 48 allocated CPU hours, safety limit 3600 seconds per wrapped job, memory 6g. CPUs equal chain count; numerical libraries use one thread.

## Adapter correctness

Validation accounting is 27/27; 24 runs have validated artifacts. See [adapter validation](phyclone_adapter_validation.md) for exclusions, failures and support semantics. Emulated validation cannot establish native resource needs.

## Inference stability

Pilot results retained: 0/40; native eligible: 0. Search stability has not been established. Cross-run MAP/relationship variation by seed, chain count and effort, separated into forced-cluster and inferred pairs, still requires the native pilot assessment. Available per-chain iteration, log-score and concentration ranges are diagnostics rather than a convergence proof. No chain/iteration recommendation is made from the correctness run.

| Execution host | Jobs | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|
| No retained executions | 0 | — | — | — | — |

Timeouts and unavailable peak-RSS readings remain recorded; missing measurements are not treated as zero. Allocated CPU hours use CPUs × wall time; measured CPU hours use GNU time user + system time where available.

## Full-benchmark readiness

Open gates include native representative/hard-case timing and stability, comparator adapters/pilots, and fresh held-out simulations. fastBE/pearsim licence confirmation is deferred to the user and is not a gate; those artifacts stay local-only. B = 100 and 20–30 tumours per cell remain provisional. PhyClone qualification alone does not freeze comparator settings or full-benchmark capacity. Archived D1 qualification cases do not replace the fresh simulation grid. D3 identifiers and derived tables remain confined to ignored local paths.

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

