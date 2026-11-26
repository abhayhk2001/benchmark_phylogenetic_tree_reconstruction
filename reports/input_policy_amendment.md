# Input policy v2 qualification

The primary policy uses nearest-integer copy-number projection and observation-derived multiplicity. The historical input policy used fractional-CN exclusion and one mutant copy per affected cancer cell. The v2 qualification records are reported separately from the original adapter runs and the 47 amendment outcomes. [Earlier amendments](qualification_amendments.md)

## Input changes

Projection and clipping counts use the selected observation grid. The one-copy ω is at most one for eligible integer CN. An amplified mutation has `m > 1` in at least one eligible sample. A dash marks an unavailable count.

| Case | Projected observations | Projected mutations | Unsupported-CN mutations v1 / v2 | Clipped CCF v1 / v2 | Clipped ω v1 / v2 | Amplified observations | Amplified mutations | Sample-inconsistent mutations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| D1-CONIPHER_No-Noise-LTXSIM001 | 456 | 182 | 182 / 0 | 1255 / 810 | 0 / 0 | 851 | 284 | 1 |
| D1-CONIPHER_Noise-LTXSIM001 | 874 | 374 | 374 / 0 | 1769 / 1282 | 0 / 0 | 1484 | 517 | 50 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | 0 | 0 | 0 / 0 | 1257 / 810 | 0 / 0 | 851 | 284 | 1 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | 0 | 0 | 0 / 0 | 1253 / 804 | 0 / 0 | 840 | 284 | 31 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | 0 | 0 | 0 / 0 | 1255 / 822 | 0 / 0 | 828 | 287 | 47 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | 0 | 0 | 0 / 0 | 1655 / 1307 | 0 / 0 | 670 | 337 | 337 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | 0 | 0 | 0 / 0 | 1584 / 1199 | 0 / 0 | 689 | 351 | 351 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | 0 | 0 | 0 / 0 | 1496 / 1119 | 0 / 0 | 647 | 344 | 344 |
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | 0 | 0 | 0 / 0 | 3433 / 3433 | 0 / 0 | 0 | 0 | 0 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | 0 | 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| D2-p2_wgs-p2 | 0 | 0 | 0 / 0 | 7435 / 5873 | 0 / 0 | 2510 | 1735 | 1700 |
| D2-p2_wgs_t-p2 | 0 | 0 | 0 / 0 | 7430 / 5873 | 0 / 0 | 2504 | 1727 | 1691 |
| D2-p3_wgs-p3 | 0 | 0 | 0 / 0 | 5824 / 4635 | 0 / 0 | 2055 | 1057 | 964 |
| D2-p3_wgs_t-p3 | 0 | 0 | 0 / 0 | 5821 / 4648 | 0 / 0 | 2037 | 1045 | 952 |
| D2-p9_wgs-p9 | 0 | 0 | 0 / 0 | 5601 / 4029 | 0 / 0 | 2931 | 1291 | 1204 |
| D2-p9_wgs_t-p9 | 0 | 0 | 0 / 0 | 5618 / 4055 | 0 / 0 | 2937 | 1291 | 1200 |

Retained counts use shared bundle-1 partitions. A simulated biological truth clone is counted if the partition retained any of its mutations. Clone `-1` is the truth-noise group.

| Case | Mode | Retained mutations v1 / v2 | Retained biological truth clones v1 / v2 |
|---|---|---:|---:|
| D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 790 / 972 | 12 / 13 |
| D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 790 / 972 | 12 / 13 |
| D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 790 / 972 | 12 / 13 |
| D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 696 / 1070 | 1 / 11 |
| D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 654 / 1009 | 1 / 11 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 972 / 972 | 13 / 13 |
| D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 972 / 972 | 13 / 13 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 972 / 972 | 13 / 13 |
| D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | 972 / 972 | 13 / 13 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | 972 / 972 | 13 / 13 |
| D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | 972 / 972 | 13 / 13 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | 600 / 600 | 9 / 9 |
| D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | 600 / 600 | 9 / 9 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | 600 / 600 | 9 / 9 |
| D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | 572 / 572 | 9 / 9 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | 600 / 600 | 9 / 9 |
| D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | 542 / 542 | 9 / 9 |
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | estimated-pyclone-vi | 10000 / 10000 | 100 / 100 |
| D1-Pairtree-sim_K100_S100_T1000_M10000_run1 | synthetic-oracle | 10000 / 10000 | 100 / 100 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | estimated-pyclone-vi | 3000 / 3000 | 30 / 30 |
| D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8 | synthetic-oracle | 3000 / 3000 | 30 / 30 |
| D2-p2_wgs-p2 | archived-hgsoc-study | 5060 / 5060 | — / — |
| D2-p2_wgs-p2 | estimated-pyclone-vi | 5060 / 5060 | — / — |
| D2-p2_wgs_t-p2 | archived-hgsoc-study | 5060 / 5060 | — / — |
| D2-p2_wgs_t-p2 | estimated-pyclone-vi | 5060 / 5060 | — / — |
| D2-p3_wgs-p3 | archived-hgsoc-study | 2880 / 2880 | — / — |
| D2-p3_wgs-p3 | estimated-pyclone-vi | 2880 / 2880 | — / — |
| D2-p3_wgs_t-p3 | archived-hgsoc-study | 2880 / 2880 | — / — |
| D2-p3_wgs_t-p3 | estimated-pyclone-vi | 2880 / 2880 | — / — |
| D2-p9_wgs-p9 | archived-hgsoc-study | 2010 / 2010 | — / — |
| D2-p9_wgs-p9 | estimated-pyclone-vi | 2010 / 2010 | — / — |
| D2-p9_wgs_t-p9 | archived-hgsoc-study | 2010 / 2010 | — / — |
| D2-p9_wgs_t-p9 | estimated-pyclone-vi | 2010 / 2010 | — / — |

## Requalification outcomes

The coverage columns give total / cluster-forced / inferred resolved fractions over fixed-universe pairs. For PhyClone the representative is MAP. fastBE supplies a representative tree only. A dash marks unavailable coverage or an empty stratum.

| Tool | Case | Mode | Status | Representative coverage | Native-support coverage |
|---|---|---|---|---:|---:|
| PhyClone | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8892 / 1.0000 / 0.6925 | 0.8892 / 1.0000 / 0.6925 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | not_run | — / — / — | — / — / — |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | not_run | — / — / — | — / — / — |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| PhyClone | D2-p2_wgs-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| PhyClone | D2-p2_wgs-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D2-p2_wgs_t-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| PhyClone | D2-p2_wgs_t-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D2-p3_wgs-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| PhyClone | D2-p3_wgs-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D2-p3_wgs_t-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| PhyClone | D2-p3_wgs_t-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D2-p9_wgs-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| PhyClone | D2-p9_wgs-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| PhyClone | D2-p9_wgs_t-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| PhyClone | D2-p9_wgs_t-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 0.9472 / 0.9951 / 0.9413 | 0.9472 / 0.9951 / 0.9413 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 0.9979 / 1.0000 / 0.9969 | 0.9979 / 1.0000 / 0.9969 |
| CONIPHER | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8439 / 0.9997 / 0.5675 | 0.8439 / 0.9997 / 0.5675 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 0.9979 / 1.0000 / 0.9969 | 0.9979 / 1.0000 / 0.9969 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | not_run | — / — / — | — / — / — |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | not_run | — / — / — | — / — / — |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p2_wgs-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p2_wgs-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p2_wgs_t-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p2_wgs_t-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p3_wgs-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p3_wgs-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p3_wgs_t-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p3_wgs_t-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p9_wgs-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p9_wgs-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p9_wgs_t-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| CONIPHER | D2-p9_wgs_t-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | preprocessing_failure | 0.0000 / 0.0000 / 0.0000 | — / — / — |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | preprocessing_failure | 0.0000 / 0.0000 / 0.0000 | — / — / — |
| Pairtree | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8892 / 1.0000 / 0.6925 | 0.8892 / 1.0000 / 0.6925 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | preprocessing_failure | 0.0000 / 0.0000 / 0.0000 | — / — / — |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Pairtree | D2-p2_wgs-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Pairtree | D2-p2_wgs-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D2-p2_wgs_t-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Pairtree | D2-p2_wgs_t-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D2-p3_wgs-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Pairtree | D2-p3_wgs-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D2-p3_wgs_t-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Pairtree | D2-p3_wgs_t-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D2-p9_wgs-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Pairtree | D2-p9_wgs-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Pairtree | D2-p9_wgs_t-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Pairtree | D2-p9_wgs_t-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8892 / 1.0000 / 0.6925 | 0.8892 / 1.0000 / 0.6925 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| Orchard | D2-p2_wgs-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Orchard | D2-p2_wgs-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D2-p2_wgs_t-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Orchard | D2-p2_wgs_t-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D2-p3_wgs-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Orchard | D2-p3_wgs-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D2-p3_wgs_t-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Orchard | D2-p3_wgs_t-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D2-p9_wgs-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Orchard | D2-p9_wgs-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| Orchard | D2-p9_wgs_t-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| Orchard | D2-p9_wgs_t-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8892 / 1.0000 / 0.6925 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | not_run | — / — / — | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | not_run | — / — / — | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | not_run | — / — / — | — / — / — |
| fastBE | D2-p2_wgs-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| fastBE | D2-p2_wgs-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D2-p2_wgs_t-p2 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| fastBE | D2-p2_wgs_t-p2 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D2-p3_wgs-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| fastBE | D2-p3_wgs-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D2-p3_wgs_t-p3 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| fastBE | D2-p3_wgs_t-p3 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D2-p9_wgs-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| fastBE | D2-p9_wgs-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |
| fastBE | D2-p9_wgs_t-p9 | archived-hgsoc-study | not_run | — / — / — | — / — / — |
| fastBE | D2-p9_wgs_t-p9 | estimated-pyclone-vi | not_run | — / — / — | — / — / — |

Recorded 107 `not_run`, 3 `preprocessing_failure`, 35 `validated` outcomes.

## Execution resources

Resources cover retained wrapped inference and extraction stages. fastBE extraction runs on the host. Emulated timings provide qualification evidence for the declared 900 s inference and 300 s extraction caps.

| Tool | Case | Mode | Emulated / wrapped stages | Wall seconds | Allocated CPU hours | Measured CPU hours | Peak RSS MiB |
|---|---|---|---:|---:|---:|---:|---:|
| PhyClone | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 2 / 2 | 160.10 | 0.0445 | 0.0443 | 473.2 |
| PhyClone | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 48.26 | 0.0134 | 0.0133 | 456.2 |
| PhyClone | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 138.07 | 0.0384 | 0.0382 | 473.0 |
| PhyClone | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 57.52 | 0.0160 | 0.0159 | 457.0 |
| PhyClone | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 134.49 | 0.0374 | 0.0372 | 471.7 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 2 / 2 | 53.06 | 0.0147 | 0.0147 | 456.9 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 2 / 2 | 61.56 | 0.0171 | 0.0170 | 456.6 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 2 / 2 | 70.14 | 0.0195 | 0.0194 | 291.8 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 53.06 | 0.0147 | 0.0147 | 407.7 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 65.13 | 0.0181 | 0.0180 | 372.2 |
| CONIPHER | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 70.04 | 0.0195 | 0.0194 | 613.5 |
| CONIPHER | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 86.14 | 0.0239 | 0.0239 | 585.2 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 2 / 2 | 66.46 | 0.0185 | 0.0184 | 394.4 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 2 / 2 | 78.81 | 0.0219 | 0.0218 | 369.1 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 2 / 2 | 51.00 | 0.0142 | 0.0127 | 370.7 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 35.28 | 0.0098 | 0.0084 | 369.9 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 41.89 | 0.0116 | 0.0102 | 371.3 |
| Pairtree | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 43.43 | 0.0121 | 0.0106 | 369.8 |
| Pairtree | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 44.28 | 0.0123 | 0.0109 | 370.6 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 2 / 2 | 40.58 | 0.0113 | 0.0098 | 370.9 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 2 / 2 | 57.74 | 0.0160 | 0.0146 | 370.2 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 2 / 2 | 50.72 | 0.0141 | 0.0127 | 369.5 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 2 / 2 | 2.24 | 0.0006 | 0.0006 | 145.9 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 3.33 | 0.0009 | 0.0009 | 145.4 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 2.21 | 0.0006 | 0.0006 | 145.8 |
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 2.00 | 0.0006 | 0.0006 | 145.4 |
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 2.30 | 0.0006 | 0.0006 | 145.8 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 2 / 2 | 2.26 | 0.0006 | 0.0006 | 145.6 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 2 / 2 | 2.54 | 0.0007 | 0.0007 | 145.8 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 2 / 2 | 3.23 | 0.0009 | 0.0009 | 144.8 |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 1 / 1 | 3.41 | 0.0009 | 0.0009 | 41.2 |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 1 / 1 | 0.06 | 0.0000 | 0.0000 | 8.2 |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 1 / 1 | 1.27 | 0.0004 | 0.0003 | 28.8 |
| fastBE | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 1 / 1 | 0.31 | 0.0001 | 0.0001 | 23.4 |
| fastBE | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 1 / 1 | 0.98 | 0.0003 | 0.0003 | 40.0 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 1 / 1 | 0.08 | 0.0000 | 0.0000 | 8.3 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 1 / 1 | 1.52 | 0.0004 | 0.0004 | 32.7 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 1 / 1 | 0.08 | 0.0000 | 0.0000 | 7.5 |

Regenerate from `benchmarking/` with the saved local artifacts.

```sh
python3 -I scripts/input_policy_panel.py report
```
