# Mutation-pair references

`scripts/reference_pairs.py` writes an evaluation-only `pairs.tsv.gz` and `metadata.json` under `data/reference/<case-id>/<reference-kind>/`. Pair keys are lexicographically sorted combinations of the complete fixed mutation universe. Exclusions from method inputs do not remove rows from this reference. The metadata records the input policy, source hashes, table hash, and defined and undefined counts. The v2 universe and case identity come from the evaluation record. Frozen v1 cases store those fields in canonical metadata and use `--canonical-root data/canonical`.

## D1 simulated truth

The canonical `evaluation/evaluation.json` contains the archive's `ground_truth/tree.json`. `nodes[].snvs` identifies the clone where each mutation arose and `edges[].parent` and `edges[].child` determine ancestry. The empty Pearsim node `0` is an artificial root. For archives with a biological root, the evaluator attaches an empty artificial root above it and retains the biological root's mutations. Pairs of mutations on the same node are `same_clone`. Pairs on a shared rooted path have an ancestral direction, and pairs on different branches are `separate_branches`. [Zenodo archive README, General Dataset Archive Structure](https://zenodo.org/records/15065504/files/README.md?download=1)

Pairs involving a mutation placed at node `-1` or absent from the tree are `undefined` with reason `truth_noise`, except when the FS-CRP loss record supplies its historical origin. In CONIPHER-clean and the CN-error cases, the archived truth `CLUSTER` assignments agree with the tree. In the noise case, the 61 tree outliers are placed at `-1` even though the `CLUSTER` field names the noise cluster `23`. This produces 63,379 undefined pairs in the fixed 1,070-mutation universe. The test `test_saved_noise_pair_table_has_identical_keys` checks all 571,915 ordered row keys against the saved Orchard oracle pair table, including excluded mutations. [Zenodo archive, CONIPHER_Noise and Copy_Number_Error](https://zenodo.org/records/15065504)

### FS-CRP mutation loss

`ground_truth/loss_dict.json` keys events by origin clone. Each event lists the lost mutations in `snvs` and the descendant clone where the loss begins in `lost_at`. The event affects that clone and its descendants. The archive places loss-listed mutations in tree node `-1`, so the evaluator restores each historical origin from the loss record. The `ground_truth/data.tsv` columns `g_n`, `g_r` and `g_v` encode the normal, reference tumour and variant tumour genotypes. In `g_v`, `B` denotes an alternate copy. All loss-listed mutations in these three cases still carry at least one `B` in each archived sample row. The loss event describes inheritance along a branch, while `g_v` describes the variant-bearing genotype. The evaluator obtains the event from `loss_dict.json`, including when the archived genotype has alternate copies. [PhyClone §2.4.1.1](https://pmc.ncbi.nlm.nih.gov/articles/PMC12964358/) · [Zenodo archive, FS-CRP_Loss](https://zenodo.org/records/15065504)

A pair is `undefined` with reason `mutation_loss` when the ancestral mutation was lost at the other mutation's origin node or on the intervening path. For example, if a mutation originates at a parent and is lost on one daughter branch, its relationship to a newly arisen mutation on the loss branch is undefined. Its relationship to a mutation on the other daughter branch remains ancestral. A pair originating in the same clone keeps its historical co-clustering state. `test_fs_crp_loss_is_only_undefined_on_deciding_path` covers loss at the other origin, loss at an intermediate node and loss elsewhere.

| Frozen case | Fixed pairs | Loss-listed mutations | Pairs undefined from loss |
| --- | ---: | ---: | ---: |
| `loss_prop_0.0_run0` | 179,700 | 0 | 0 |
| `loss_prop_0.1_run0` | 179,700 | 28 | 3,500 |
| `loss_prop_0.2_run0` | 179,700 | 58 | 870 |

At level 0.1, the loss is at clone 0 with 125 mutations of its own. At level 0.2, the loss is at clone 5 with 15 mutations of its own. Both loss nodes are leaves in `ground_truth/tree.json`, so the counts are `28 × 125` and `58 × 15`. These are path-specific counts from the archived run0 loss records.

```sh
python3 -I scripts/reference_pairs.py --canonical-root data/canonical --output "$(mktemp -d)" \
  --case D1-FS-CRP_Loss-loss_prop_0.0_run0 \
  --case D1-FS-CRP_Loss-loss_prop_0.1_run0 \
  --case D1-FS-CRP_Loss-loss_prop_0.2_run0
```

## D2 HGSOC study-reference agreement

The archive README identifies `ground_truth/tree.json` as its benchmark reference. The HGSOC tree contains clone IDs, rooted edges, and the IDs of mutations assigned to each clone. `ground_truth/results.tsv` gives bulk `mutation_id`, `sample_id`, and `cluster_id` values for the larger mutation universe. Every assigned tree mutation appears in that table, whose fields describe bulk clusters and prevalence estimates. The two assay configurations have the same reference assignments, topology and loss annotations within each patient. [Zenodo archive README, Datasets and General Dataset Archive Structure](https://zenodo.org/records/15065504/files/README.md?download=1)

McPherson et al. used single-nucleus genotypes to infer clone phylogenies. Their Table 2 gives 43, 84 and 43 SNV targets for patients 2, 3 and 9, and Figure 3 summarizes their single-nucleus genotype matrices. PhyClone §2.4.1.5 describes a tree-defining subset selected for single-cell targeted sequencing. The archived `nodes[].snvs` counts are 43, 149 and 112, respectively. The archive's `tree.json` and `results.tsv` have no per-mutation fields that map these assignments to the single-nucleus panel, and matching totals in patient 2 alone do not establish an ID crosswalk. [McPherson et al. 2016, Table 2 and Figure 3](https://doi.org/10.1038/ng.3573) · [PhyClone §2.4.1.5](https://pmc.ncbi.nlm.nih.gov/articles/PMC12964358/)

Until a traceable mutation-level crosswalk is established, protocol §6 treats D2 as patient-level **study-reference concordance**. The `study_reference` table scores agreement with the archived topology only. Pairs involving a mutation absent from `nodes[].snvs` are `undefined` with `not_in_reference`. Patient 3 has `nodes[].lost_snvs` records at the affected clones. The same deciding-path mask applies to these annotations. The `evidence` field stays empty because archived topology does not establish independent support for each pair. A restricted reference with proven support can use `directed` for relationships established between nodes by rooted topology and `co_occurrence_only` for pairs that share a clone without ordered support. Only the same-lineage versus separate-branches distinction is scored for `co_occurrence_only` pairs. [PhyClone Figure 6](https://academic.oup.com/view-large/figure/527155325/btaf344f6.tif) · [Protocol §6](../../stage_1_benchmarking_protocol.md#6-d2-prepared-hgsoc-cases)

| Patient | Bulk mutations | Archived tree mutations | Defined concordance pairs | Directed evidence pairs | Undefined pairs |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 5,060 | 43 | 903 | 0 | 12,798,367 |
| 3 | 2,882 | 149 | 10,618 | 0 | 4,140,903 |
| 9 | 2,014 | 112 | 6,216 | 0 | 2,020,875 |

Counts are per assay configuration. Patient 3 has 408 path-loss undefined pairs. All other undefined D2 pairs have reason `not_in_reference`. The generated pair tables have identical hashes within each patient's WGS and WGS + Targeted configurations. The two configurations remain paired for patient-level reporting.

```sh
python3 -I scripts/reference_pairs.py --canonical-root data/canonical --output "$(mktemp -d)" \
  --case D2-p2_wgs-p2 --case D2-p2_wgs_t-p2 \
  --case D2-p3_wgs-p3 --case D2-p3_wgs_t-p3 \
  --case D2-p9_wgs-p9 --case D2-p9_wgs_t-p9
```
