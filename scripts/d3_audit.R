# D3 (TRACERx421) eligibility audit (protocol 7.3; criteria in the revised plan / design.md).
# Run via scripts/d3_audit.sh (inspect image; data/raw/D3 mounted read-only at /inputs/D3).
# Writes only aggregate counts and column names to /out/d3_eligibility.{json,md}; never data rows
# (TRACERx421 is academic-use only).
suppressPackageStartupMessages({library(fst); library(data.table); library(jsonlite)})
d <- "/inputs/D3"
MIN_REGIONS <- 4L

reg  <- read_fst(file.path(d, "20221123_TRACERx421_mutation_table_region.fst"), as.data.table = TRUE)
mut  <- read_fst(file.path(d, "20221109_TRACERx421_mutation_table.fst"), as.data.table = TRUE,
                 columns = c("mutation_id", "patient_id", "tumour_id", "chr", "start"))
scna <- read_fst(file.path(d, "20221109_TRACERx421_scna_table.fst"), as.data.table = TRUE)
tum  <- readRDS(file.path(d, "20221109_TRACERx421_all_tumour_df.rds")); setDT(tum)
pat  <- readRDS(file.path(d, "20221109_TRACERx421_all_patient_df.rds")); setDT(pat)
clin <- read_fst(file.path(d, "2022-10-14_clinicohistopathological_data.fst"), as.data.table = TRUE)
trees <- readRDS(file.path(d, "20221109_TRACERx421_phylogenetic_trees.rds"))

crit <- list()
add <- function(name, pass, evidence, ...) crit[[name]] <<- c(list(pass = isTRUE(pass), evidence = evidence), list(...))
frac <- function(x) round(mean(x), 4)
norm_id <- function(x) gsub("[^A-Za-z0-9]", "", toupper(x))

# 1. Region-level counts -------------------------------------------------------------------------
has_counts <- all(c("var_count", "depth") %in% names(reg)) && is.numeric(reg$var_count) && is.numeric(reg$depth)
na_counts <- sum(is.na(reg$var_count) | is.na(reg$depth))
bad_counts <- sum(reg$var_count < 0 | reg$depth < reg$var_count, na.rm = TRUE)
add("counts", has_counts && na_counts == 0 && bad_counts == 0,
    sprintf("region table has numeric var_count and depth (ref = depth - var_count) for %d mutation-region rows; %d NA, %d with var_count > depth",
            nrow(reg), na_counts, bad_counts),
    rows = nrow(reg), na_rows = na_counts, inconsistent_rows = bad_counts)

# Region <-> SCNA sample identifier matching ---------------------------------------------------
regions <- unique(reg[, .(tumour_id, RegionID)])
samp <- unique(scna[, .(sample, ACF, Ploidy)])
exact <- regions$RegionID %in% samp$sample
samp[, key := norm_id(sample)]
regions[, key := norm_id(RegionID)]
normalised <- regions$key %in% samp$key
match_mode <- if (mean(exact) >= mean(normalised)) "exact" else "normalised (non-alphanumerics removed, upper-case)"
regions[, scna_key := if (match_mode == "exact") RegionID else key]
samp[, scna_key := if (match_mode == "exact") sample else key]
dup_keys <- samp[, .N, by = scna_key][N > 1, .N]

# 2. Purity ----------------------------------------------------------------------------------------
purity <- unique(samp[, .(scna_key, ACF)])[, .(ACF = ACF[1], n_acf = uniqueN(ACF)), by = scna_key]
regions <- merge(regions, purity, by = "scna_key", all.x = TRUE)
regions[, has_purity := !is.na(ACF) & ACF > 0 & ACF <= 1]
add("purity", mean(regions$has_purity) > 0.9,
    sprintf("per-sample ACF from SCNA table; %d/%d regions (%.1f%%) matched (%s IDs); ACF range %.2f-%.2f; %d samples with >1 ACF value",
            sum(regions$has_purity), nrow(regions), 100 * mean(regions$has_purity), match_mode,
            min(regions$ACF, na.rm = TRUE), max(regions$ACF, na.rm = TRUE), purity[n_acf > 1, .N]),
    regions = nrow(regions), regions_with_purity = sum(regions$has_purity),
    exact_id_match = frac(exact), normalised_id_match = frac(normalised), duplicate_normalised_keys = dup_keys)

# 3. Allele-specific copy number at mutation positions -----------------------------------------
pos <- unique(mut[, .(mutation_id, chr = sub("^chr", "", chr), pos = as.integer(start))])
pos <- pos[chr %in% as.character(1:22)]
rp <- merge(reg[, .(mutation_id, RegionID, depth)], pos, by = "mutation_id")
rp <- merge(rp, regions[, .(RegionID, scna_key)], by = "RegionID")
rp[, `:=`(chr = as.integer(chr), start = pos, end = pos)]
seg <- scna[, .(scna_key = if (match_mode == "exact") sample else norm_id(sample), chr, start = startpos,
                end = endpos, nMajor, nMinor)]
setkey(seg, scna_key, chr, start, end)
ov <- foverlaps(rp, seg, by.x = c("scna_key", "chr", "start", "end"), type = "within", mult = "first", nomatch = NA)
cn_ok <- !is.na(ov$nMajor) & !is.na(ov$nMinor)
major0 <- sum(ov$nMajor == 0, na.rm = TRUE)
add("copy_number", mean(cn_ok) > 0.9,
    sprintf("nMajor/nMinor from SCNA segments overlap %.1f%% of autosomal mutation-region rows (%d/%d); %d rows with nMajor == 0 (PhyClone removes these)",
            100 * mean(cn_ok), sum(cn_ok), length(cn_ok), major0),
    autosomal_rows = length(cn_ok), rows_with_cn = sum(cn_ok), rows_major_cn_zero = major0,
    region_table_also_has = intersect(c("MajorCPN_SC", "MinorCPN_SC"), names(reg)))

# 4. Identifier joins -----------------------------------------------------------------------------
reg_tum_in_tum <- frac(unique(reg$tumour_id) %in% tum$tumour_id_muttable_cruk)
mut_in_tab <- frac(unique(reg$mutation_id) %in% mut$mutation_id)
mut_pat_in_pat <- frac(unique(mut$patient_id) %in% pat$cruk_id)
tree_in_pat <- frac(names(trees) %in% c(pat$cruk_id, tum$tumour_id_muttable_cruk))
clin_regions <- frac(regions$RegionID %in% clin$sample_name_cruk | regions$key %in% norm_id(clin$sample_name_cruk))
add("identifier_joins", min(reg_tum_in_tum, mut_in_tab, mut_pat_in_pat) == 1 && tree_in_pat > 0.95,
    sprintf("region tumour_id in tumour table %.3f; region mutation_id in mutation table %.3f; mutation patient_id in patient table %.3f; tree names in patient/tumour IDs %.3f; region IDs in clinical samples %.3f; regions in SCNA samples %.3f (%s)",
            reg_tum_in_tum, mut_in_tab, mut_pat_in_pat, tree_in_pat, clin_regions,
            max(mean(exact), mean(normalised)), match_mode),
    tumours = uniqueN(reg$tumour_id), patients = uniqueN(mut$patient_id), trees = length(trees))

# 5. Missing versus zero ----------------------------------------------------------------------------
zero_measured <- reg[var_count == 0 & depth > 0, .N]
zero_depth <- reg[depth == 0, .N]
grid <- reg[, .(n_mut = uniqueN(mutation_id), n_reg = uniqueN(RegionID), n_rows = .N), by = tumour_id]
expected <- sum(as.numeric(grid$n_mut) * grid$n_reg)
add("missing_vs_zero", zero_measured > 0,
    sprintf("%d rows with var_count == 0 and depth > 0 (measured absence is represented); %d rows with depth == 0 (unmeasured); rows present %d of %d tumour-level mutation x region combinations (%.2f%%)",
            zero_measured, zero_depth, nrow(reg), as.integer(expected), 100 * nrow(reg) / expected),
    zero_count_measured_rows = zero_measured, zero_depth_rows = zero_depth,
    grid_completeness = round(nrow(reg) / expected, 4))

# 6. Eligible biopsies per patient --------------------------------------------------------------
rcnt <- reg[, .(depth_pos = mean(depth > 0)), by = RegionID]
regions <- merge(regions, rcnt, by = "RegionID", all.x = TRUE)
regions[, eligible := has_purity & depth_pos > 0.5]
regions <- merge(regions, unique(mut[, .(tumour_id, patient_id)]), by = "tumour_id", all.x = TRUE)
per_tum <- regions[, .(eligible_regions = sum(eligible), regions = .N), by = .(patient_id, tumour_id)]
per_pat <- per_tum[, .(max_eligible = max(eligible_regions)), by = patient_id]
n_ge4 <- per_pat[max_eligible >= MIN_REGIONS, .N]
dist <- as.list(table(cut(per_pat$max_eligible, c(-Inf, 0, 1, 3, 7, Inf),
                          labels = c("0", "1", "2-3", "4-7", "8+"))))
add("eligible_biopsies", n_ge4 > 0,
    sprintf("%d eligible regions (counts with depth > 0 at most loci, plus purity); %d/%d patients have >= %d eligible regions in one tumour",
            sum(regions$eligible), n_ge4, nrow(per_pat), MIN_REGIONS),
    eligible_regions = sum(regions$eligible), patients = nrow(per_pat), patients_ge4 = n_ge4,
    patients_by_eligible_region_count = dist)

# 7. Independence from tree-corrected values -----------------------------------------------------
tree_cols <- grep("phylo|TB_corrected|CCF|Cluster|Clonal|clean", c(names(reg), metadata_fst(file.path(d, "20221109_TRACERx421_mutation_table.fst"))$columnNames), value = TRUE, ignore.case = TRUE)
add("tree_independence", has_counts,
    sprintf("raw var_count/depth plus SCNA purity and copy number suffice for shared preprocessing; tree-derived columns to exclude from inputs: %s",
            paste(unique(tree_cols), collapse = ", ")),
    tree_derived_columns = unique(tree_cols))

required <- c("counts", "purity", "copy_number", "identifier_joins", "missing_vs_zero", "eligible_biopsies", "tree_independence")
include <- all(vapply(crit[required], `[[`, logical(1), "pass"))
out <- list(collection = "D3", dataset = "TRACERx421 (Zenodo 7683605)", audited = format(Sys.time(), tz = "UTC", usetz = TRUE),
            decision = if (include) "include" else "exclude", contingency_7_6_activated = !include,
            min_regions = MIN_REGIONS, criteria = crit,
            notes = c("Missing mutation-region combinations are not imputed as zero (protocol 7.6).",
                      "Published PhyloCCF / tree-corrected clusters must not be used as method inputs (protocol 9.2.1).",
                      "Published trees are CONIPHER-derived reference hypotheses only (protocol 7.5)."))
write_json(out, "/out/d3_eligibility.json", auto_unbox = TRUE, pretty = TRUE, digits = NA)

md <- c("# D3 Eligibility Audit: TRACERx421", "",
        sprintf("Audited %s by `scripts/d3_audit.R` (inspect image). Aggregate counts only; no data rows.", out$audited), "",
        sprintf("**Decision: %s.** Protocol §7.6 contingency: **%s**.", toupper(out$decision),
                if (include) "not activated" else "activated (proceed with D1 and D2; narrow real-data claims)"), "",
        "| Criterion | Result | Evidence |", "|---|---|---|",
        vapply(names(crit), function(k) sprintf("| %s | %s | %s |", k, if (crit[[k]]$pass) "pass" else "**FAIL**",
                                                 crit[[k]]$evidence), character(1)), "",
        "Patients by maximum eligible regions in one tumour:", "",
        paste0("- ", names(dist), ": ", unlist(dist)), "",
        "## Notes", "", paste0("- ", out$notes))
writeLines(md, "/out/d3_eligibility.md")
cat(sprintf("D3 decision: %s\n", out$decision))
