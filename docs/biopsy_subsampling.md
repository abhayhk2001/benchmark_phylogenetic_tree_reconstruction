# Biopsy subsampling and D3

The [D3 cohort loading report](../reports/d3_cohort_loading.md) records the
aggregate eligibility check. The loader produced one canonical v2 tumour for each
of the 169 eligible patients. A check on the selected D3 tumour matched all
68,635 published-reference pair keys to its fixed canonical mutation universe.

The [OpenSpec design](../openspec/changes/add-biopsy-subsampling-and-d3-cohort/design.md)
records the proposed D3 cohort scope, strata, and biopsy counts. These choices
await confirmation before the panel and subset manifests are locked.

`common-cluster` restricts the verified full-data partition to mutations retained
in the subset. The partition provenance records that it uses additional biopsies.
`available-data` reruns PyClone-VI with only the retained observations. Both modes
preserve the parent mutation universe so that absent loci reduce coverage.

```sh
python3 -I scripts/biopsy_subsets.py --case D2-p9_wgs-p9 --size 1 --smoke
python3 -I scripts/biopsy_subsets.py --case D2-p9_wgs-p9 --size 2 --smoke
```

Under Mac emulation (correctness evidence, to be redone on the cluster), the single-biopsy run
validated all five tools on this D2 case. The two-biopsy run validated all ten method-and-mode combinations and produced
ten stability rows. The ledgers and stability table stay under
`runs/biopsy-smoke/`. Native pilot timings will inform the production allocation.
