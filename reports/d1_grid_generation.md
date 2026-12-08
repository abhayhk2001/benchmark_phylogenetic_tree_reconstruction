# D1 grid generation

Grid declaration SHA-256 `404576dfb4660d5c6a6351215195944beffd008ad2a33e4ef05fc7dcdf10ab94`.
This report covers the receipts available locally. Unsupported cells have no placed tumours. An accepted attempt in such a cell is retained with its pilot evidence.

| Family | Cell | Pilot decision | Slots recorded | Accepted | Exhausted slots | Attempts | Generator failures | Acceptance rate |
| --- | --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| pearsim | anchor | — | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | clones-5 | pending | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | clones-20 | — | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | samples-2 | — | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | samples-8 | — | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | samples-16 | — | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | depth-100 | — | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | depth-1000 | — | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | structure-linear | pending | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | structure-broad | pending | 0/30 | 0 | — | 0 | 0 | — |
| pearsim | clones-40 | — | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | anchor | — | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | clones-5 | pending | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | clones-20 | — | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | samples-2 | — | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | samples-8 | — | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | samples-16 | — | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | depth-100 | — | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | depth-1000 | — | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | structure-linear | pending | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | structure-broad | pending | 0/30 | 0 | — | 0 | 0 | — |
| CONIPHER family | clones-40 | — | 0/30 | 0 | — | 0 | 0 | — |

## Drawn parameters

Drawn parameter ranges await the first accepted grid attempts.

## Estimator diagnostic

The separate `d1-calibration` block contributed 10 tumours.

| Estimator | Observation group | Observations | Multiplicity agreement | CCF MAE |
| --- | --- | ---: | ---: | ---: |
| v2 | `all` | 48792 | 98.87% | 0.0450 |
| v2 | `clonal` | 20323 | 99.48% | 0.0476 |
| v2 | `subclonal` | 28469 | 98.43% | 0.0431 |
| v2 | `major_cn_1` | 10334 | 99.48% | 0.0403 |
| v2 | `major_cn_gt_1` | 38458 | 98.70% | 0.0462 |
| v2 | `subclonal_major_cn_gt_1` | 22538 | 98.26% | 0.0450 |
| one_copy | `all` | 48792 | 78.98% | 0.0369 |
| one_copy | `clonal` | 20323 | 52.44% | 0.0276 |
| one_copy | `subclonal` | 28469 | 97.92% | 0.0435 |
| one_copy | `major_cn_1` | 10334 | 99.48% | 0.0403 |
| one_copy | `major_cn_gt_1` | 38458 | 73.47% | 0.0360 |
| one_copy | `subclonal_major_cn_gt_1` | 22538 | 97.62% | 0.0455 |

Truth multiplicity uses the nearest integer of MUT_CN (at least 1). Fractional truth multiplicities occurred in 3809 scored observations.
No observations were excluded.

The prespecified rule requires no escalation.
