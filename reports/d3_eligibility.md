# D3 Eligibility Audit: TRACERx421

Audited 2026-11-20 22:07:38 UTC by `scripts/d3_audit.R` (inspect image). Aggregate counts only; no data rows.

**Decision: INCLUDE.** Protocol §7.6 contingency: **not activated**.

| Criterion | Result | Evidence |
|---|---|---|
| counts | pass | region table has numeric var_count and depth (ref = depth - var_count) for 1403378 mutation-region rows; 0 NA, 0 with var_count > depth |
| purity | pass | per-sample ACF from SCNA table; 1428/1553 regions (92.0%) matched (normalised (non-alphanumerics removed, upper-case) IDs); ACF range 0.06-0.93; 0 samples with >1 ACF value |
| copy_number | pass | nMajor/nMinor from SCNA segments overlap 91.8% of autosomal mutation-region rows (1230198/1340693); 171 rows with nMajor == 0 (PhyClone removes these) |
| identifier_joins | pass | region tumour_id in tumour table 1.000; region mutation_id in mutation table 1.000; mutation patient_id in patient table 1.000; tree names in patient/tumour IDs 1.000; region IDs in clinical samples 0.975; regions in SCNA samples 0.920 (normalised (non-alphanumerics removed, upper-case)) |
| missing_vs_zero | pass | 303357 rows with var_count == 0 and depth > 0 (measured absence is represented); 0 rows with depth == 0 (unmeasured); rows present 1403378 of 1403378 tumour-level mutation x region combinations (100.00%) |
| eligible_biopsies | pass | 1428 eligible regions (counts with depth > 0 at most loci, plus purity); 169/421 patients have >= 4 eligible regions in one tumour |
| tree_independence | pass | raw var_count/depth plus SCNA purity and copy number suffice for shared preprocessing; tree-derived columns to exclude from inputs: CCF_pyclone_SC, CCF_phylo_SC, PyCloneCluster_SC, PyCloneClonal_SC, cleanCluster_SC, PyCloneClonal_SC_TB_corrected, PyCloneCluster_SC_TB_corrected, PhyloCCF_SC |

Patients by maximum eligible regions in one tumour:

- 0: 27
- 1: 0
- 2-3: 225
- 4-7: 149
- 8+: 20

## Notes

- Missing mutation-region combinations are not imputed as zero (protocol 7.6).
- Published PhyloCCF / tree-corrected clusters must not be used as method inputs (protocol 9.2.1).
- Published trees are CONIPHER-derived reference hypotheses only (protocol 7.5).
