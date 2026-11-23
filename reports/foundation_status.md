# Foundation Status: prepare-benchmark-environments-and-data

Generated 2026-11-22T03:37:26+00:00 by `scripts/foundation_status.py`.

## Software versions

| Image | Sources (commit) | Licence | Redistributable | Image ID | Size |
|---|---|---|---|---|---|
| `inspect` | base + lock only | - | yes | `df73816d72e7` | 0.50 GB |
| `pairtree` | pairtree `13e33dd5e1` (v1.0.1-5-g13e33dd)<br>projectppm `8f2882a41b` (HEAD 2026-11-20) | MIT<br>see repository | yes | `476cd2cf2c76` | 0.30 GB |
| `conipher` | CONIPHER `192a29c4ab` (v2.2.0-5-g192a29c) | BSD-3-Clause | yes | `98f44ed997ed` | 0.79 GB |
| `phyclone` | PhyClone `27383246c1` (0.8.0) | GPL-3.0 | yes | `b7bd1b5bb51c` | 0.22 GB |
| `fastbe` | fastBE `c4613f0466` (v1.1.0-5-gc4613f0) | NOT STATED - confirm before redistribution | **no (local only)** | `577b76cedbe3` | 0.03 GB |
| `orchard` | orchard `5d19f32cc8` (HEAD 2025-01-28)<br>projectppm `8f2882a41b` (HEAD 2026-11-20) | MIT<br>see repository | yes | `6d0455a2b08c` | 0.30 GB |
| `pyclone-vi` | pyclone-vi `07306831a9` (0.2.0) | GPL-3.0 | yes | `7815e7c350ae` | 0.21 GB |
| `pearsim` | pearsim `f22db4856d` (HEAD 2021-04-28)<br>pairtree `13e33dd5e1` (v1.0.1-5-g13e33dd)<br>pairtree-experiments `bd04426504` (HEAD 2020-12-17) | NO LICENCE FILE - confirm before redistribution<br>MIT<br>see repository | **no (local only)** | `1021c85a616c` | 0.69 GB |
| `tracerx-sim` | TRACERx_simulation_tool `facd2d707d` (HEAD 2025-04-03) | BSD-3-Clause | yes | `133e9f14d5a2` | 0.20 GB |

Locked package sets live in `envs/<image>/lock/` (`requirements.txt`/`conda-explicit.txt` inputs; `installed-*.txt` exports). Base images are digest-pinned in each Dockerfile.

## Official examples (execution records)

| Image | Run | Exit | Inputs unchanged | Elapsed (s) | Peak RSS (MiB) | CPUs | Emulated | Seed |
|---|---|---|---|---|---|---|---|---|
| `inspect` | `inspect-readers` | 0 | True | 1.95 | 148 | 1 | True | None |
| `pairtree` | `pairtree-example` | 0 | True | 29.97 | 369 | 1 | True | 1 |
| `pairtree` | `clustervars-example` | 0 | True | 28.96 | 331 | 1 | True | 1 |
| `conipher` | `conipher-example` | 0 | True | 45.42 | 245 | 1 | True | 1 |
| `phyclone` | `phyclone-example-run` | 0 | True | 14.98 | 454 | 1 | True | 1 |
| `phyclone` | `phyclone-example-summaries` | 0 | True | 21.95 | 451 | 1 | True | None |
| `fastbe` | `fastbe-example` | 0 | True | 2.41 | 75 | 1 | True | None |
| `orchard` | `orchard-example` | 0 | True | 1.58 | 145 | 1 | True | 123 |
| `orchard` | `orchard-example-besttree` | 0 | True | 0.28 | 41 | 1 | True | None |
| `pyclone-vi` | `pyclone-vi-example` | 0 | True | 12.96 | 399 | 1 | True | 1 |
| `pearsim` | `pearsim-example` | 0 | True | 5.2 | 246 | 1 | True | 1 |
| `tracerx-sim` | `tracerx-sim-example-a` | 0 | True | 2.73 | 198 | 1 | True | 1 |
| `tracerx-sim` | `tracerx-sim-example-b` | 0 | True | 2.7 | 198 | 1 | True | 1 |

> Timings above were measured under linux/amd64 emulation on an Apple Silicon development host. They validate installation only and must not be used to set resource limits, B, or per-cell tumour counts.

## Upstream licence confirmation

- **fastBE**: requested 2026-11-21 (America/Chicago) via [GitHub upstream issue](https://github.com/raphael-group/fastBE/issues/2); awaiting_written_confirmation. Image and derived artifacts remain local-only pending written confirmation.
- **pearsim**: requested 2026-11-21 (America/Chicago) via [GitHub upstream issue](https://github.com/morrislab/pearsim/issues/1); awaiting_written_confirmation. Image and derived artifacts remain local-only pending written confirmation.

## Dataset acquisition

| Collection | File | Role | Status | Size (MB) | MD5 verified | Licence / usage |
|---|---|---|---|---|---|---|
| D1 | `README.md` | documentation | reused | 0.0 | yes | CC-BY-4.0: Redistributable with attribution |
| D1 | `Pairtree.tar.gz` | primary-family:pearsim | reused | 2077.0 | yes | CC-BY-4.0: Redistributable with attribution |
| D1 | `CONIPHER_No-Noise.tar.gz` | primary-family:conipher-clean | reused | 104.1 | yes | CC-BY-4.0: Redistributable with attribution |
| D1 | `CONIPHER_Noise.tar.gz` | primary-family:conipher-noise | reused | 110.2 | yes | CC-BY-4.0: Redistributable with attribution |
| D1 | `Copy_Number_Error.tar.gz` | robustness:copy-number-error | reused | 396.8 | yes | CC-BY-4.0: Redistributable with attribution |
| D1 | `FS-CRP_Loss.tar.gz` | robustness:mutation-loss (PhyClone-originated generator) | reused | 68.9 | yes | CC-BY-4.0: Redistributable with attribution |
| D2 | `HGSOC.tar.gz` | real-data:hgsoc | reused | 13.8 | yes | CC-BY-4.0: Redistributable with attribution |
| D1 | `TSSB_High.tar.gz` | excluded:protocol-section-8 | excluded | 1872.2 | - | CC-BY-4.0: Redistributable with attribution |
| D1 | `TSSB_Low.tar.gz` | excluded:protocol-section-8 | excluded | 1444.2 | - | CC-BY-4.0: Redistributable with attribution |
| D3 | `figurecode.zip` | code-and-tables | reused | 178.4 | yes | Custom: academic-use only: Academic use only; do not redistribute data or derived tables |
| D3 | `20221123_TRACERx421_mutation_table_region.fst` | observation:region-mutation-counts | reused | 78.2 | yes | Custom: academic-use only: Academic use only; do not redistribute data or derived tables |
| D3 | `20221109_TRACERx421_scna_table.fst` | observation:scna | reused | 18.1 | yes | Custom: academic-use only: Academic use only; do not redistribute data or derived tables |
| D3 | `20221109_TRACERx421_phylogenetic_trees.rds` | reference:published-conipher-trees | reused | 39.4 | yes | Custom: academic-use only: Academic use only; do not redistribute data or derived tables |
| D3 | `20221109_TRACERx421_all_patient_df.rds` | metadata:patient | reused | 0.0 | yes | Custom: academic-use only: Academic use only; do not redistribute data or derived tables |
| D3 | `20221109_TRACERx421_all_tumour_df.rds` | metadata:tumour | reused | 0.0 | yes | Custom: academic-use only: Academic use only; do not redistribute data or derived tables |
| D3 | `20221109_TRACERx421_mutation_table.fst` | observation:tumour-mutation-table (cross-check) | reused | 82.8 | yes | Custom: academic-use only: Academic use only; do not redistribute data or derived tables |
| D3 | `2022-10-14_clinicohistopathological_data.fst` | metadata:clinical | reused | 0.0 | yes | Custom: academic-use only: Academic use only; do not redistribute data or derived tables |

## Collection inventories

- **D2**: 6 cases; files by role {'real_reference': 24, 'program_input': 36, 'study_cluster': 18, 'archived_output': 132}; cases by unit {'p2_wgs': 1, 'p2_wgs_t': 1, 'p3_wgs': 1, 'p3_wgs_t': 1, 'p9_wgs': 1, 'p9_wgs_t': 1}; checks {'six_configs_three_patients': True, 'two_configs_per_patient': True, 'references_present': True, 'study_clusters_present': True} → OK
- **D1**: 1626 cases; files by role {'simulated_truth': 5502, 'program_input': 10032, 'archived_cluster': 4428, 'archived_output': 31296}; cases by unit {'CONIPHER_No-Noise': 150, 'CONIPHER_Noise': 150, 'Copy_Number_Error': 450, 'FS-CRP_Loss': 300, 'Pairtree': 576}; checks {'all_strata_present': True, 'every_case_has_truth': True, 'every_case_has_inputs': True, 'no_truth_under_inputs': True} → OK

## D3 eligibility

Decision: **include**. Protocol §7.6 contingency: **not activated**. See `reports/d3_eligibility.md`.
- counts: pass (region table has numeric var_count and depth (ref = depth - var_count) for 1403378 mutation-region rows; 0 NA, 0 with var_count > depth)
- purity: pass (per-sample ACF from SCNA table; 1428/1553 regions (92.0%) matched (normalised (non-alphanumerics removed, upper-case) IDs); ACF range 0.06-0.93; 0 samples with >1 ACF value)
- copy_number: pass (nMajor/nMinor from SCNA segments overlap 91.8% of autosomal mutation-region rows (1230198/1340693); 171 rows with nMajor == 0 (PhyClone removes these))
- identifier_joins: pass (region tumour_id in tumour table 1.000; region mutation_id in mutation table 1.000; mutation patient_id in patient table 1.000; tree names in patient/tumour IDs 1.000; region IDs in clinical samples 0.975; regions in SCNA samples 0.920 (normalised (non-alphanumerics removed, upper-case)))
- missing_vs_zero: pass (303357 rows with var_count == 0 and depth > 0 (measured absence is represented); 0 rows with depth == 0 (unmeasured); rows present 1403378 of 1403378 tumour-level mutation x region combinations (100.00%))
- eligible_biopsies: pass (1428 eligible regions (counts with depth > 0 at most loci, plus purity); 169/421 patients have >= 4 eligible regions in one tumour)
- tree_independence: pass (raw var_count/depth plus SCNA purity and copy number suffice for shared preprocessing; tree-derived columns to exclude from inputs: CCF_pyclone_SC, CCF_phylo_SC, PyCloneCluster_SC, PyCloneClonal_SC, cleanCluster_SC, PyCloneClonal_SC_TB_corrected, PyCloneCluster_SC_TB_corrected, PhyloCCF_SC)

## Remaining blockers and follow-ups

- Re-measure example and pilot timings on the native x86-64 Linux benchmark host.
- fastBE licence is not stated in its repository; the `fastbe` image is local-only until confirmed.
- pearsim has no licence file; the `pearsim` image is local-only until confirmed.
- CONIPHER runs R 4.0.2 (every bioconda `conipher` build requires R < 4.1), not the README's R 4.1.3.
- Upstream pearsim fails for `G=0` and with `--write-numpy`; fresh-simulation work must handle this before generating `G=0` cells.
