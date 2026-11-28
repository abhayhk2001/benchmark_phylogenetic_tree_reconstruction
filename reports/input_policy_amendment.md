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
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | validated | 0.9088 / 1.0000 / 0.8768 | 0.9088 / 1.0000 / 0.8768 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | validated | 0.8159 / 1.0000 / 0.7644 | 0.8159 / 1.0000 / 0.7644 |
| PhyClone | D2-p2_wgs-p2 | archived-hgsoc-study | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D2-p2_wgs-p2 | estimated-pyclone-vi | validated | 0.9953 / 1.0000 / 0.9932 | 0.9953 / 1.0000 / 0.9932 |
| PhyClone | D2-p2_wgs_t-p2 | archived-hgsoc-study | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| PhyClone | D2-p2_wgs_t-p2 | estimated-pyclone-vi | validated | 0.9886 / 0.9999 / 0.9835 | 0.9886 / 0.9999 / 0.9835 |
| PhyClone | D2-p3_wgs-p3 | archived-hgsoc-study | validated | 0.9039 / 0.9963 / 0.8586 | 0.9039 / 0.9963 / 0.8586 |
| PhyClone | D2-p3_wgs-p3 | estimated-pyclone-vi | validated | 0.9986 / 1.0000 / 0.9973 | 0.9986 / 1.0000 / 0.9973 |
| PhyClone | D2-p3_wgs_t-p3 | archived-hgsoc-study | validated | 0.9058 / 0.9964 / 0.8608 | 0.9058 / 0.9964 / 0.8608 |
| PhyClone | D2-p3_wgs_t-p3 | estimated-pyclone-vi | validated | 0.9986 / 1.0000 / 0.9969 | 0.9986 / 1.0000 / 0.9969 |
| PhyClone | D2-p9_wgs-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | 0.9960 / 1.0000 / 0.9926 |
| PhyClone | D2-p9_wgs-p9 | estimated-pyclone-vi | validated | 0.9891 / 1.0000 / 0.9795 | 0.9891 / 1.0000 / 0.9795 |
| PhyClone | D2-p9_wgs_t-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | 0.9960 / 1.0000 / 0.9926 |
| PhyClone | D2-p9_wgs_t-p9 | estimated-pyclone-vi | validated | 0.9960 / 1.0000 / 0.9928 | 0.9945 / 1.0000 / 0.9900 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 0.9472 / 0.9951 / 0.9413 | 0.9472 / 0.9951 / 0.9413 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 0.9979 / 1.0000 / 0.9969 | 0.9979 / 1.0000 / 0.9969 |
| CONIPHER | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8439 / 0.9997 / 0.5675 | 0.8439 / 0.9997 / 0.5675 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 0.9979 / 1.0000 / 0.9969 | 0.9979 / 1.0000 / 0.9969 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | validated | 0.9979 / 1.0000 / 0.9969 | 0.9979 / 1.0000 / 0.9969 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | validated | 0.9979 / 1.0000 / 0.9969 | 0.9979 / 1.0000 / 0.9969 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | validated | 0.9088 / 0.9968 / 0.8703 | 0.9088 / 0.9968 / 0.8703 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | validated | 0.9088 / 0.9967 / 0.8706 | 0.9088 / 0.9967 / 0.8706 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | validated | 0.8463 / 0.9880 / 0.7955 | 0.8463 / 0.9880 / 0.7955 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | validated | 0.8219 / 0.9961 / 0.7608 | 0.8219 / 0.9961 / 0.7608 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | validated | 0.8129 / 1.0000 / 0.7605 | 0.8129 / 1.0000 / 0.7605 |
| CONIPHER | D2-p2_wgs-p2 | archived-hgsoc-study | validated | 0.9130 / 0.9924 / 0.8851 | 0.9130 / 0.9924 / 0.8851 |
| CONIPHER | D2-p2_wgs-p2 | estimated-pyclone-vi | validated | 0.9953 / 1.0000 / 0.9932 | 0.9953 / 1.0000 / 0.9932 |
| CONIPHER | D2-p2_wgs_t-p2 | archived-hgsoc-study | validated | 0.9142 / 0.9927 / 0.8865 | 0.9142 / 0.9927 / 0.8865 |
| CONIPHER | D2-p2_wgs_t-p2 | estimated-pyclone-vi | validated | 0.8416 / 0.9808 / 0.7796 | 0.8416 / 0.9808 / 0.7796 |
| CONIPHER | D2-p3_wgs-p3 | archived-hgsoc-study | validated | 0.8576 / 0.9945 / 0.7905 | 0.8576 / 0.9945 / 0.7905 |
| CONIPHER | D2-p3_wgs-p3 | estimated-pyclone-vi | validated | 0.8455 / 0.9928 / 0.7079 | 0.8455 / 0.9928 / 0.7079 |
| CONIPHER | D2-p3_wgs_t-p3 | archived-hgsoc-study | validated | 0.8596 / 0.9946 / 0.7924 | 0.8596 / 0.9946 / 0.7924 |
| CONIPHER | D2-p3_wgs_t-p3 | estimated-pyclone-vi | validated | 0.9311 / 0.9979 / 0.8493 | 0.9311 / 0.9979 / 0.8493 |
| CONIPHER | D2-p9_wgs-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | 0.9960 / 1.0000 / 0.9926 |
| CONIPHER | D2-p9_wgs-p9 | estimated-pyclone-vi | validated | 0.9921 / 1.0000 / 0.9851 | 0.9921 / 1.0000 / 0.9851 |
| CONIPHER | D2-p9_wgs_t-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | 0.9960 / 1.0000 / 0.9926 |
| CONIPHER | D2-p9_wgs_t-p9 | estimated-pyclone-vi | validated | 0.6654 / 0.9565 / 0.4255 | 0.6654 / 0.9565 / 0.4255 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8892 / 1.0000 / 0.6925 | 0.8892 / 1.0000 / 0.6925 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | validated | 0.9088 / 1.0000 / 0.8768 | 0.9088 / 1.0000 / 0.8768 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | validated | 0.8159 / 1.0000 / 0.7644 | 0.8159 / 1.0000 / 0.7644 |
| Pairtree | D2-p2_wgs-p2 | archived-hgsoc-study | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D2-p2_wgs-p2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D2-p2_wgs_t-p2 | archived-hgsoc-study | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D2-p2_wgs_t-p2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Pairtree | D2-p3_wgs-p3 | archived-hgsoc-study | validated | 0.9986 / 1.0000 / 0.9979 | 0.9986 / 1.0000 / 0.9979 |
| Pairtree | D2-p3_wgs-p3 | estimated-pyclone-vi | validated | 0.9986 / 1.0000 / 0.9973 | 0.9986 / 1.0000 / 0.9973 |
| Pairtree | D2-p3_wgs_t-p3 | archived-hgsoc-study | validated | 0.9986 / 1.0000 / 0.9979 | 0.9986 / 1.0000 / 0.9979 |
| Pairtree | D2-p3_wgs_t-p3 | estimated-pyclone-vi | validated | 0.9986 / 1.0000 / 0.9969 | 0.9986 / 1.0000 / 0.9969 |
| Pairtree | D2-p9_wgs-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | 0.9960 / 1.0000 / 0.9926 |
| Pairtree | D2-p9_wgs-p9 | estimated-pyclone-vi | validated | 0.9960 / 1.0000 / 0.9925 | 0.9960 / 1.0000 / 0.9925 |
| Pairtree | D2-p9_wgs_t-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | 0.9960 / 1.0000 / 0.9926 |
| Pairtree | D2-p9_wgs_t-p9 | estimated-pyclone-vi | validated | 0.9960 / 1.0000 / 0.9928 | 0.9960 / 1.0000 / 0.9928 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8892 / 1.0000 / 0.6925 | 0.8892 / 1.0000 / 0.6925 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | validated | 0.9088 / 1.0000 / 0.8768 | 0.9088 / 1.0000 / 0.8768 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | validated | 0.8159 / 1.0000 / 0.7644 | 0.8159 / 1.0000 / 0.7644 |
| Orchard | D2-p2_wgs-p2 | archived-hgsoc-study | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D2-p2_wgs-p2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D2-p2_wgs_t-p2 | archived-hgsoc-study | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D2-p2_wgs_t-p2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | 1.0000 / 1.0000 / 1.0000 |
| Orchard | D2-p3_wgs-p3 | archived-hgsoc-study | validated | 0.9986 / 1.0000 / 0.9979 | 0.9986 / 1.0000 / 0.9979 |
| Orchard | D2-p3_wgs-p3 | estimated-pyclone-vi | validated | 0.9986 / 1.0000 / 0.9973 | 0.9986 / 1.0000 / 0.9973 |
| Orchard | D2-p3_wgs_t-p3 | archived-hgsoc-study | validated | 0.9986 / 1.0000 / 0.9979 | 0.9986 / 1.0000 / 0.9979 |
| Orchard | D2-p3_wgs_t-p3 | estimated-pyclone-vi | validated | 0.9986 / 1.0000 / 0.9969 | 0.9986 / 1.0000 / 0.9969 |
| Orchard | D2-p9_wgs-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | 0.9960 / 1.0000 / 0.9926 |
| Orchard | D2-p9_wgs-p9 | estimated-pyclone-vi | validated | 0.9960 / 1.0000 / 0.9925 | 0.9960 / 1.0000 / 0.9925 |
| Orchard | D2-p9_wgs_t-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | 0.9960 / 1.0000 / 0.9926 |
| Orchard | D2-p9_wgs_t-p9 | estimated-pyclone-vi | validated | 0.9960 / 1.0000 / 0.9928 | 0.9960 / 1.0000 / 0.9928 |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | validated | 0.8892 / 1.0000 / 0.6925 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | validated | 0.9088 / 1.0000 / 0.8768 | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | validated | 0.8159 / 1.0000 / 0.7644 | — / — / — |
| fastBE | D2-p2_wgs-p2 | archived-hgsoc-study | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D2-p2_wgs-p2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D2-p2_wgs_t-p2 | archived-hgsoc-study | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D2-p2_wgs_t-p2 | estimated-pyclone-vi | validated | 1.0000 / 1.0000 / 1.0000 | — / — / — |
| fastBE | D2-p3_wgs-p3 | archived-hgsoc-study | validated | 0.9986 / 1.0000 / 0.9979 | — / — / — |
| fastBE | D2-p3_wgs-p3 | estimated-pyclone-vi | validated | 0.9986 / 1.0000 / 0.9973 | — / — / — |
| fastBE | D2-p3_wgs_t-p3 | archived-hgsoc-study | validated | 0.9986 / 1.0000 / 0.9979 | — / — / — |
| fastBE | D2-p3_wgs_t-p3 | estimated-pyclone-vi | validated | 0.9986 / 1.0000 / 0.9969 | — / — / — |
| fastBE | D2-p9_wgs-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | — / — / — |
| fastBE | D2-p9_wgs-p9 | estimated-pyclone-vi | validated | 0.9960 / 1.0000 / 0.9925 | — / — / — |
| fastBE | D2-p9_wgs_t-p9 | archived-hgsoc-study | validated | 0.9960 / 1.0000 / 0.9926 | — / — / — |
| fastBE | D2-p9_wgs_t-p9 | estimated-pyclone-vi | validated | 0.9960 / 1.0000 / 0.9928 | — / — / — |

Recorded 145 `validated` outcomes.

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
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 2 / 2 | 177.43 | 0.0493 | 0.0491 | 474.0 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 2 / 2 | 61.56 | 0.0171 | 0.0170 | 456.6 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | 2 / 2 | 3693.65 | 1.0260 | 0.0417 | 472.3 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | 2 / 2 | 3595.55 | 0.9988 | 0.0144 | 458.1 |
| PhyClone | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | 2 / 2 | 113.00 | 0.0314 | 0.0312 | 474.2 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | 2 / 2 | 65.50 | 0.0182 | 0.0180 | 500.8 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | 2 / 2 | 68.44 | 0.0190 | 0.0189 | 502.0 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | 2 / 2 | 45.38 | 0.0126 | 0.0125 | 497.0 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | 2 / 2 | 73.18 | 0.0203 | 0.0202 | 501.8 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | 2 / 2 | 40.93 | 0.0114 | 0.0113 | 462.5 |
| PhyClone | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | 2 / 2 | 62.58 | 0.0174 | 0.0173 | 503.6 |
| PhyClone | D2-p2_wgs-p2 | archived-hgsoc-study | 2 / 2 | 43.04 | 0.0120 | 0.0118 | 480.3 |
| PhyClone | D2-p2_wgs-p2 | estimated-pyclone-vi | 2 / 2 | 41.22 | 0.0115 | 0.0114 | 474.0 |
| PhyClone | D2-p2_wgs_t-p2 | archived-hgsoc-study | 2 / 2 | 41.89 | 0.0116 | 0.0115 | 480.3 |
| PhyClone | D2-p2_wgs_t-p2 | estimated-pyclone-vi | 2 / 2 | 41.79 | 0.0116 | 0.0115 | 473.6 |
| PhyClone | D2-p3_wgs-p3 | archived-hgsoc-study | 2 / 2 | 43.58 | 0.0121 | 0.0119 | 474.6 |
| PhyClone | D2-p3_wgs-p3 | estimated-pyclone-vi | 2 / 2 | 37.98 | 0.0106 | 0.0104 | 463.3 |
| PhyClone | D2-p3_wgs_t-p3 | archived-hgsoc-study | 2 / 2 | 43.10 | 0.0120 | 0.0119 | 473.3 |
| PhyClone | D2-p3_wgs_t-p3 | estimated-pyclone-vi | 2 / 2 | 39.66 | 0.0110 | 0.0109 | 464.1 |
| PhyClone | D2-p9_wgs-p9 | archived-hgsoc-study | 2 / 2 | 34.65 | 0.0096 | 0.0095 | 461.4 |
| PhyClone | D2-p9_wgs-p9 | estimated-pyclone-vi | 2 / 2 | 39.83 | 0.0111 | 0.0110 | 467.0 |
| PhyClone | D2-p9_wgs_t-p9 | archived-hgsoc-study | 2 / 2 | 34.81 | 0.0097 | 0.0096 | 461.6 |
| PhyClone | D2-p9_wgs_t-p9 | estimated-pyclone-vi | 2 / 2 | 37.60 | 0.0104 | 0.0103 | 461.5 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 2 / 2 | 70.14 | 0.0195 | 0.0194 | 291.8 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 53.06 | 0.0147 | 0.0147 | 407.7 |
| CONIPHER | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 65.13 | 0.0181 | 0.0180 | 372.2 |
| CONIPHER | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 70.04 | 0.0195 | 0.0194 | 613.5 |
| CONIPHER | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 86.14 | 0.0239 | 0.0239 | 585.2 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 2 / 2 | 66.46 | 0.0185 | 0.0184 | 394.4 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 2 / 2 | 78.81 | 0.0219 | 0.0218 | 369.1 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 2 / 2 | 69.88 | 0.0194 | 0.0193 | 410.7 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | 2 / 2 | 1633.25 | 0.4537 | 0.0217 | 378.8 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | 2 / 2 | 2896.51 | 0.8046 | 0.0163 | 379.8 |
| CONIPHER | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | 2 / 2 | 53.22 | 0.0148 | 0.0147 | 376.4 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | 2 / 2 | 81.90 | 0.0228 | 0.0226 | 312.6 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | 2 / 2 | 76.23 | 0.0212 | 0.0211 | 301.0 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | 2 / 2 | 76.36 | 0.0212 | 0.0211 | 311.8 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | 2 / 2 | 74.25 | 0.0206 | 0.0205 | 303.2 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | 2 / 2 | 70.33 | 0.0195 | 0.0195 | 313.4 |
| CONIPHER | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | 2 / 2 | 64.62 | 0.0179 | 0.0179 | 290.4 |
| CONIPHER | D2-p2_wgs-p2 | archived-hgsoc-study | 2 / 2 | 422.27 | 0.1173 | 0.1164 | 1224.8 |
| CONIPHER | D2-p2_wgs-p2 | estimated-pyclone-vi | 2 / 2 | 470.89 | 0.1308 | 0.1292 | 1220.0 |
| CONIPHER | D2-p2_wgs_t-p2 | archived-hgsoc-study | 2 / 2 | 418.50 | 0.1163 | 0.1148 | 1196.8 |
| CONIPHER | D2-p2_wgs_t-p2 | estimated-pyclone-vi | 2 / 2 | 523.44 | 0.1454 | 0.1436 | 1219.0 |
| CONIPHER | D2-p3_wgs-p3 | archived-hgsoc-study | 2 / 2 | 179.18 | 0.0498 | 0.0493 | 835.2 |
| CONIPHER | D2-p3_wgs-p3 | estimated-pyclone-vi | 2 / 2 | 189.63 | 0.0527 | 0.0521 | 905.9 |
| CONIPHER | D2-p3_wgs_t-p3 | archived-hgsoc-study | 2 / 2 | 183.10 | 0.0509 | 0.0503 | 891.9 |
| CONIPHER | D2-p3_wgs_t-p3 | estimated-pyclone-vi | 2 / 2 | 218.19 | 0.0606 | 0.0598 | 1031.3 |
| CONIPHER | D2-p9_wgs-p9 | archived-hgsoc-study | 2 / 2 | 152.46 | 0.0423 | 0.0420 | 816.5 |
| CONIPHER | D2-p9_wgs-p9 | estimated-pyclone-vi | 2 / 2 | 156.25 | 0.0434 | 0.0429 | 782.5 |
| CONIPHER | D2-p9_wgs_t-p9 | archived-hgsoc-study | 2 / 2 | 152.86 | 0.0425 | 0.0421 | 796.8 |
| CONIPHER | D2-p9_wgs_t-p9 | estimated-pyclone-vi | 2 / 2 | 155.85 | 0.0433 | 0.0428 | 770.4 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 2 / 2 | 51.00 | 0.0142 | 0.0127 | 370.7 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 35.28 | 0.0098 | 0.0084 | 369.9 |
| Pairtree | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 41.89 | 0.0116 | 0.0102 | 371.3 |
| Pairtree | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 43.43 | 0.0121 | 0.0106 | 369.8 |
| Pairtree | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 44.28 | 0.0123 | 0.0109 | 370.6 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 2 / 2 | 40.58 | 0.0113 | 0.0098 | 370.9 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 2 / 2 | 57.74 | 0.0160 | 0.0146 | 370.2 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 2 / 2 | 50.72 | 0.0141 | 0.0127 | 369.5 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | 2 / 2 | 1610.11 | 0.4473 | 0.0141 | 369.9 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | 2 / 2 | 886.60 | 0.2463 | 0.0094 | 369.7 |
| Pairtree | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | 2 / 2 | 52.33 | 0.0145 | 0.0130 | 370.4 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | 2 / 2 | 30.97 | 0.0086 | 0.0072 | 369.8 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | 2 / 2 | 30.63 | 0.0085 | 0.0071 | 369.7 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | 2 / 2 | 31.75 | 0.0088 | 0.0074 | 369.8 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | 2 / 2 | 30.07 | 0.0084 | 0.0070 | 369.9 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | 2 / 2 | 27.31 | 0.0076 | 0.0062 | 369.6 |
| Pairtree | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | 2 / 2 | 29.61 | 0.0082 | 0.0068 | 369.4 |
| Pairtree | D2-p2_wgs-p2 | archived-hgsoc-study | 2 / 2 | 27.46 | 0.0076 | 0.0062 | 373.1 |
| Pairtree | D2-p2_wgs-p2 | estimated-pyclone-vi | 2 / 2 | 27.54 | 0.0076 | 0.0062 | 372.7 |
| Pairtree | D2-p2_wgs_t-p2 | archived-hgsoc-study | 2 / 2 | 27.38 | 0.0076 | 0.0062 | 372.8 |
| Pairtree | D2-p2_wgs_t-p2 | estimated-pyclone-vi | 2 / 2 | 28.83 | 0.0080 | 0.0066 | 372.9 |
| Pairtree | D2-p3_wgs-p3 | archived-hgsoc-study | 2 / 2 | 28.39 | 0.0079 | 0.0064 | 371.5 |
| Pairtree | D2-p3_wgs-p3 | estimated-pyclone-vi | 2 / 2 | 26.27 | 0.0073 | 0.0059 | 371.2 |
| Pairtree | D2-p3_wgs_t-p3 | archived-hgsoc-study | 2 / 2 | 28.19 | 0.0078 | 0.0064 | 371.4 |
| Pairtree | D2-p3_wgs_t-p3 | estimated-pyclone-vi | 2 / 2 | 27.01 | 0.0075 | 0.0061 | 371.3 |
| Pairtree | D2-p9_wgs-p9 | archived-hgsoc-study | 2 / 2 | 25.12 | 0.0070 | 0.0056 | 370.5 |
| Pairtree | D2-p9_wgs-p9 | estimated-pyclone-vi | 2 / 2 | 26.94 | 0.0075 | 0.0060 | 371.2 |
| Pairtree | D2-p9_wgs_t-p9 | archived-hgsoc-study | 2 / 2 | 25.49 | 0.0071 | 0.0056 | 370.8 |
| Pairtree | D2-p9_wgs_t-p9 | estimated-pyclone-vi | 2 / 2 | 26.49 | 0.0074 | 0.0059 | 370.8 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 2 / 2 | 2.24 | 0.0006 | 0.0006 | 145.9 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 3.33 | 0.0009 | 0.0009 | 145.4 |
| Orchard | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 2.21 | 0.0006 | 0.0006 | 145.8 |
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 2 / 2 | 2.00 | 0.0006 | 0.0006 | 145.4 |
| Orchard | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 2 / 2 | 2.30 | 0.0006 | 0.0006 | 145.8 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 2 / 2 | 2.26 | 0.0006 | 0.0006 | 145.6 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 2 / 2 | 2.54 | 0.0007 | 0.0007 | 145.8 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 2 / 2 | 3.23 | 0.0009 | 0.0009 | 144.8 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | 2 / 2 | 3.36 | 0.0009 | 0.0009 | 146.0 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | 2 / 2 | 3.36 | 0.0009 | 0.0009 | 145.5 |
| Orchard | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | 2 / 2 | 2.71 | 0.0008 | 0.0007 | 145.7 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | 2 / 2 | 1.64 | 0.0005 | 0.0004 | 145.7 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | 2 / 2 | 1.81 | 0.0005 | 0.0005 | 145.7 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | 2 / 2 | 1.61 | 0.0004 | 0.0004 | 145.6 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | 2 / 2 | 1.73 | 0.0005 | 0.0005 | 145.4 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | 2 / 2 | 1.46 | 0.0004 | 0.0004 | 147.9 |
| Orchard | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | 2 / 2 | 1.58 | 0.0004 | 0.0004 | 145.7 |
| Orchard | D2-p2_wgs-p2 | archived-hgsoc-study | 2 / 2 | 1.84 | 0.0005 | 0.0005 | 149.6 |
| Orchard | D2-p2_wgs-p2 | estimated-pyclone-vi | 2 / 2 | 1.83 | 0.0005 | 0.0005 | 149.9 |
| Orchard | D2-p2_wgs_t-p2 | archived-hgsoc-study | 2 / 2 | 1.77 | 0.0005 | 0.0005 | 150.0 |
| Orchard | D2-p2_wgs_t-p2 | estimated-pyclone-vi | 2 / 2 | 1.89 | 0.0005 | 0.0005 | 148.0 |
| Orchard | D2-p3_wgs-p3 | archived-hgsoc-study | 2 / 2 | 1.63 | 0.0005 | 0.0004 | 148.3 |
| Orchard | D2-p3_wgs-p3 | estimated-pyclone-vi | 2 / 2 | 1.57 | 0.0004 | 0.0004 | 147.7 |
| Orchard | D2-p3_wgs_t-p3 | archived-hgsoc-study | 2 / 2 | 1.65 | 0.0005 | 0.0005 | 147.6 |
| Orchard | D2-p3_wgs_t-p3 | estimated-pyclone-vi | 2 / 2 | 1.58 | 0.0004 | 0.0004 | 147.7 |
| Orchard | D2-p9_wgs-p9 | archived-hgsoc-study | 2 / 2 | 1.48 | 0.0004 | 0.0004 | 146.4 |
| Orchard | D2-p9_wgs-p9 | estimated-pyclone-vi | 2 / 2 | 1.54 | 0.0004 | 0.0004 | 146.7 |
| Orchard | D2-p9_wgs_t-p9 | archived-hgsoc-study | 2 / 2 | 1.49 | 0.0004 | 0.0004 | 146.5 |
| Orchard | D2-p9_wgs_t-p9 | estimated-pyclone-vi | 2 / 2 | 1.52 | 0.0004 | 0.0004 | 146.7 |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | clustervars-sensitivity | 1 / 1 | 3.41 | 0.0009 | 0.0009 | 41.2 |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | estimated-pyclone-vi | 1 / 1 | 0.06 | 0.0000 | 0.0000 | 8.2 |
| fastBE | D1-CONIPHER_No-Noise-LTXSIM001 | synthetic-oracle | 1 / 1 | 1.27 | 0.0004 | 0.0003 | 28.8 |
| fastBE | D1-CONIPHER_Noise-LTXSIM001 | estimated-pyclone-vi | 1 / 1 | 0.31 | 0.0001 | 0.0001 | 23.4 |
| fastBE | D1-CONIPHER_Noise-LTXSIM001 | synthetic-oracle | 1 / 1 | 0.98 | 0.0003 | 0.0003 | 40.0 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.0 | estimated-pyclone-vi | 1 / 1 | 0.08 | 0.0000 | 0.0000 | 8.3 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.0 | synthetic-oracle | 1 / 1 | 1.52 | 0.0004 | 0.0004 | 32.7 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.1 | estimated-pyclone-vi | 1 / 1 | 0.08 | 0.0000 | 0.0000 | 7.5 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.1 | synthetic-oracle | 1 / 1 | 2.35 | 0.0007 | 0.0006 | 34.5 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.2 | estimated-pyclone-vi | 1 / 1 | 0.05 | 0.0000 | 0.0000 | 7.9 |
| fastBE | D1-Copy_Number_Error-LTXSIM001_error_0.2 | synthetic-oracle | 1 / 1 | 1.17 | 0.0003 | 0.0003 | 50.9 |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.0_run0 | estimated-pyclone-vi | 1 / 1 | 0.90 | 0.0003 | 0.0002 | 43.1 |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.0_run0 | synthetic-oracle | 1 / 1 | 1.36 | 0.0004 | 0.0004 | 56.1 |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.1_run0 | estimated-pyclone-vi | 1 / 1 | 1.02 | 0.0003 | 0.0003 | 35.7 |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.1_run0 | synthetic-oracle | 1 / 1 | 1.26 | 0.0003 | 0.0003 | 38.0 |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.2_run0 | estimated-pyclone-vi | 1 / 1 | 0.31 | 0.0001 | 0.0001 | 31.3 |
| fastBE | D1-FS-CRP_Loss-loss_prop_0.2_run0 | synthetic-oracle | 1 / 1 | 1.27 | 0.0004 | 0.0003 | 60.7 |
| fastBE | D2-p2_wgs-p2 | archived-hgsoc-study | 1 / 1 | 0.24 | 0.0001 | 0.0001 | 27.6 |
| fastBE | D2-p2_wgs-p2 | estimated-pyclone-vi | 1 / 1 | 0.10 | 0.0000 | 0.0000 | 16.2 |
| fastBE | D2-p2_wgs_t-p2 | archived-hgsoc-study | 1 / 1 | 0.24 | 0.0001 | 0.0001 | 27.6 |
| fastBE | D2-p2_wgs_t-p2 | estimated-pyclone-vi | 1 / 1 | 0.10 | 0.0000 | 0.0000 | 16.2 |
| fastBE | D2-p3_wgs-p3 | archived-hgsoc-study | 1 / 1 | 0.66 | 0.0002 | 0.0002 | 46.1 |
| fastBE | D2-p3_wgs-p3 | estimated-pyclone-vi | 1 / 1 | 0.08 | 0.0000 | 0.0000 | 16.0 |
| fastBE | D2-p3_wgs_t-p3 | archived-hgsoc-study | 1 / 1 | 0.66 | 0.0002 | 0.0002 | 45.8 |
| fastBE | D2-p3_wgs_t-p3 | estimated-pyclone-vi | 1 / 1 | 0.24 | 0.0001 | 0.0001 | 27.6 |
| fastBE | D2-p9_wgs-p9 | archived-hgsoc-study | 1 / 1 | 0.08 | 0.0000 | 0.0000 | 7.0 |
| fastBE | D2-p9_wgs-p9 | estimated-pyclone-vi | 1 / 1 | 0.25 | 0.0001 | 0.0001 | 27.5 |
| fastBE | D2-p9_wgs_t-p9 | archived-hgsoc-study | 1 / 1 | 0.04 | 0.0000 | 0.0000 | 7.7 |
| fastBE | D2-p9_wgs_t-p9 | estimated-pyclone-vi | 1 / 1 | 0.09 | 0.0000 | 0.0000 | 16.9 |

Regenerate from `benchmarking/` with the saved local artifacts.

```sh
python3 -I scripts/input_policy_panel.py report
```
