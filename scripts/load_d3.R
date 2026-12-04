# Read only raw counts, coordinates and independently called SCNA annotations.
# Restricted identifiers and derived rows stay in /out (a git-ignored run).
suppressPackageStartupMessages({library(fst); library(data.table); library(jsonlite)})

norm_id <- function(x) gsub("[^A-Za-z0-9]", "", toupper(x))
integer_value <- function(x) !is.na(x) & is.finite(x) & x == floor(x)
assert_unique_ids <- function(x) {
  ids <- unique(data.table(original = x, normalized = norm_id(x)))
  if (anyDuplicated(ids$normalized) || any(!nzchar(ids$normalized))) stop("normalized identifier collision or empty identifier")
}

select_d3 <- function(reg, mut, scna, rule, emit = NULL) {
  reg <- copy(reg); mut <- copy(mut); scna <- copy(scna)
  reg[, observation_row := .I]; mut[, mutation_row := .I]; scna[, scna_row := .I]
  if (anyDuplicated(mut$mutation_id)) stop("duplicate mutation identifier")
  if (anyDuplicated(reg, by = c("mutation_id", "RegionID"))) stop("duplicate mutation-region observation")
  assert_unique_ids(reg$RegionID); assert_unique_ids(scna$sample)
  reg[, sample_key := norm_id(RegionID)]; scna[, sample_key := norm_id(sample)]
  all_regions <- unique(reg[, .(tumour_id, RegionID)])
  all_tumours <- unique(mut[, .(tumour_id, patient_id)])
  if (anyDuplicated(all_tumours$tumour_id)) stop("tumour-to-patient identity is ambiguous")
  if (any(!integer_value(reg$var_count) | !integer_value(reg$depth) |
          reg$var_count < 0 | reg$var_count > reg$depth)) stop("invalid raw counts")
  if (any(!reg$mutation_id %in% mut$mutation_id)) stop("mutation coordinate join is absent")
  mut[, chrom := sub("^chr", "", chr)]
  mut <- mut[chrom %in% as.character(rule$supported_chromosomes)]
  mut[, position := suppressWarnings(as.numeric(start))]
  if (any(!integer_value(mut$position) | mut$position < 0)) stop("invalid mutation position")
  mut[, position := as.integer(position)]
  positions <- mut[, .(mutation_id, tumour_id, patient_id, chrom, position, ref, var, mutation_row)]
  rp <- merge(reg, positions, by = c("mutation_id", "tumour_id"), sort = FALSE)
  if (!nrow(rp)) stop("no supported autosomal observations")
  purity <- unique(scna[, .(sample_key, ACF)])
  if (anyDuplicated(purity$sample_key)) stop("multiple SCNA purity values for sample")
  rp <- merge(rp, purity, by = "sample_key", all.x = TRUE, sort = FALSE)
  rp[, `:=`(chr = as.integer(chrom), start = position, end = position)]
  seg <- scna[, .(sample_key, chr, start = startpos, end = endpos, nMajor, nMinor, scna_row)]
  if (anyNA(seg[, .(sample_key, chr, start, end)]) || any(seg$start > seg$end)) stop("invalid SCNA segment coordinates")
  setkey(seg, sample_key, chr, start, end)
  matches <- foverlaps(rp, seg, by.x = c("sample_key", "chr", "start", "end"),
                       type = "within", mult = "all", nomatch = NA, which = TRUE)
  ambiguous <- unique(rp$tumour_id[matches$xid[duplicated(matches$xid)]])
  if (length(ambiguous) && is.null(emit)) stop("ambiguous SCNA join: multiple matching segments")
  matches <- matches[!rp$tumour_id[xid] %in% ambiguous]
  rp[matches$xid, `:=`(nMajor = seg$nMajor[matches$yid], nMinor = seg$nMinor[matches$yid],
                        scna_row = seg$scna_row[matches$yid])]
  rp <- rp[!tumour_id %in% ambiguous]
  rp[, valid_purity := !is.na(ACF) & is.finite(ACF) & ACF > 0 & ACF <= 1]
  rp[, valid_cn := integer_value(nMajor) & integer_value(nMinor) & nMajor >= nMinor & nMinor >= 0]
  rp[, eligible := valid_purity & valid_cn & nMajor > 0 & depth >= rule$minimum_depth]
  totals <- mut[, .(tumour_loci = .N), by = tumour_id]
  regions <- rp[, .(passing_loci = sum(eligible, na.rm = TRUE)), by = .(tumour_id, RegionID)]
  regions <- merge(regions, totals, by = "tumour_id")
  eligible_regions <- regions[passing_loci / tumour_loci > rule$minimum_eligible_fraction]
  if (!is.null(emit)) {
    quality <- merge(all_regions, regions, by = c("tumour_id", "RegionID"), all.x = TRUE)
    quality[, reason := ifelse(tumour_id %in% ambiguous, "ambiguous_scna_join",
                       ifelse(is.na(passing_loci), "no_supported_autosomal_observations",
                       ifelse(passing_loci / tumour_loci > rule$minimum_eligible_fraction, "eligible",
                              "insufficient_supported_loci")))]
  }
  regions <- eligible_regions
  tumours <- regions[, .(eligible_regions = .N), by = tumour_id][eligible_regions >= rule$minimum_regions]
  eligible_tumours <- sort(tumours$tumour_id, method = "radix")
  if (!is.null(emit)) {
    for (i in seq_along(eligible_tumours)) {
      emit(select_tumour(eligible_tumours[i], rp, mut, regions, positions, purity, rule, nrow(tumours)), i)
    }
    all_tumours[, reason := ifelse(tumour_id %in% ambiguous, "ambiguous_scna_join",
                           ifelse(tumour_id %in% eligible_tumours, "eligible", "fewer_than_minimum_regions"))]
    screened <- reg[, .(passing_depth = mean(depth > 0) > 0.5), by = .(tumour_id, RegionID, sample_key)]
    screened <- merge(screened, purity, by = "sample_key", all.x = TRUE)
    screened_tumours <- screened[passing_depth & !is.na(ACF) & ACF > 0 & ACF <= 1,
                                 .N, by = tumour_id][N >= rule$minimum_regions, tumour_id]
    screened_patients <- all_tumours[tumour_id %in% screened_tumours, unique(patient_id)]
    included_patients <- all_tumours[reason == "eligible", unique(patient_id)]
    lost <- setdiff(screened_patients, included_patients)
    ambiguous_patients <- all_tumours[tumour_id %in% intersect(ambiguous, screened_tumours), unique(patient_id)]
    return(list(eligible_tumours = length(eligible_tumours),
                eligible_patients = length(included_patients),
                audit_screen_patients = length(screened_patients),
                excluded_patients = list(ambiguous_scna_join = length(intersect(lost, ambiguous_patients)),
                                         insufficient_supported_loci = length(setdiff(lost, ambiguous_patients))),
                included_outside_screen = length(setdiff(included_patients, screened_patients)),
                tumour_accounting = as.list(table(all_tumours$reason)),
                region_accounting = as.list(table(quality$reason))))
  }
  if (!nrow(tumours)) stop("no tumour satisfies the prespecified D3 rule")
  select_tumour(eligible_tumours[1], rp, mut, regions, positions, purity, rule, nrow(tumours))
}

select_tumour <- function(tumour, rp, mut, regions, positions, purity, rule, candidate_count) {
  samples <- sort(regions[tumour_id == tumour, RegionID], method = "radix")
  mutations <- sort(mut[tumour_id == tumour, mutation_id], method = "radix")
  grid <- CJ(mutation_id = mutations, RegionID = samples, sorted = TRUE)
  selected <- merge(grid, rp[tumour_id == tumour], by = c("mutation_id", "RegionID"), all.x = TRUE, sort = TRUE)
  # Missing rows get coordinates from mutation metadata, never fabricated reads.
  missing <- which(is.na(selected$observation_row))
  for (i in missing) {
    m <- positions[mutation_id == selected$mutation_id[i]]
    for (field in names(m)) set(selected, i, field, m[[field]])
    set(selected, i, "sample_key", norm_id(selected$RegionID[i]))
    acf <- purity[sample_key == selected$sample_key[i], ACF]
    set(selected, i, "ACF", if (length(acf)) acf else NA_real_)
  }
  selected[, status := ifelse(is.na(observation_row), "missing", "measured")]
  selected[, eligibility_reasons := vapply(seq_len(.N), function(i) {
    reasons <- character()
    if (status[i] == "missing") reasons <- c(reasons, "missing_sample")
    if (!is.na(depth[i]) && depth[i] < rule$minimum_depth) reasons <- c(reasons, "below_minimum_depth")
    if (is.na(ACF[i]) || !is.finite(ACF[i]) || ACF[i] <= 0 || ACF[i] > 1) reasons <- c(reasons, "missing_purity")
    if (is.na(nMajor[i]) || is.na(nMinor[i])) reasons <- c(reasons, "missing_cn")
    else if (!integer_value(nMajor[i]) || !integer_value(nMinor[i]) || nMajor[i] < nMinor[i] || nMinor[i] < 0)
      reasons <- c(reasons, "unsupported_cn")
    else if (nMajor[i] == 0) reasons <- c(reasons, "major_cn_zero")
    paste(sort(reasons), collapse = ";")
  }, character(1))]
  selected[!integer_value(nMajor) | !integer_value(nMinor) | nMajor < nMinor | nMinor < 0,
           `:=`(nMajor = NA_real_, nMinor = NA_real_)]
  selected[is.na(ACF) | !is.finite(ACF) | ACF <= 0 | ACF > 1, ACF := NA_real_]
  result <- selected[, .(mutation_id, sample_id = RegionID, patient_id, tumour_id, chrom, position,
                         ref_allele = ref, alt_allele = var, alt_counts = var_count,
                         ref_counts = depth - var_count, depth, purity = ACF,
                         major_cn = nMajor, minor_cn = nMinor, normal_cn = 2L, status,
                         eligibility_reasons, observation_row, mutation_row, scna_row)]
  list(observations = result,
       selection = list(tumour_id = tumour, patient_id = unique(result$patient_id),
                        samples = samples, mutations = mutations,
                        aggregates = list(candidate_tumours = candidate_count, eligible_regions = length(samples),
                                          mutations = length(mutations), observations = nrow(result),
                                          measured_zero_alt = sum(result$alt_counts == 0 & result$depth > 0, na.rm = TRUE),
                                          missing_observations = sum(result$status == "missing"),
                                          excluded_observations = sum(nzchar(result$eligibility_reasons)))) )
}

write_selection <- function(result, directory) {
  dir.create(directory, recursive = TRUE, showWarnings = FALSE)
  fwrite(result$observations, file.path(directory, "selected.tsv"), sep = "\t", na = "", quote = TRUE)
  write_json(result$selection, file.path(directory, "selection.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
}

self_test <- function() {
  rule <- list(supported_chromosomes = 1:22, minimum_depth = 1, minimum_regions = 4, minimum_eligible_fraction = 0.5)
  reg <- CJ(mutation_id = c("m1", "m2", "m3"), RegionID = paste0("s-", 1:4))
  reg[, `:=`(tumour_id = "t", var_count = 1, depth = 10)]
  reg[mutation_id == "m1", var_count := 0]
  reg <- reg[!(mutation_id == "m3" & RegionID == "s-1")]
  mut <- data.table(mutation_id = c("m1", "m2", "m3"), tumour_id = "t", patient_id = "p",
                    chr = "1", start = c("10", "20", "30"), ref = "A", var = "T")
  scna <- data.table(sample = paste0("s", 1:4), chr = 1L, startpos = 1L, endpos = 100L,
                     nMajor = 1, nMinor = 1, ACF = 0.8)
  a <- select_d3(reg, mut, scna, rule)
  b <- select_d3(reg, mut, scna, rule)
  stopifnot(identical(a, b), nrow(a$observations) == 12,
            sum(a$observations$status == "missing") == 1,
            sum(a$observations$alt_counts == 0, na.rm = TRUE) == 4)
  fails <- function(expr, expected) {
    error <- tryCatch({force(expr); NULL}, error = identity)
    stopifnot(inherits(error, "error"), grepl(expected, conditionMessage(error), fixed = TRUE))
  }
  fails(select_d3(reg, mut, rbind(scna, transform(scna[1], sample = "s-1")), rule), "normalized identifier collision")
  fails(select_d3(reg, mut, rbind(scna, scna[1]), rule), "ambiguous SCNA join")
  retained <- character()
  cohort <- select_d3(reg, mut, scna, rule, emit = function(result, index) retained <<- c(retained, index))
  stopifnot(cohort$eligible_tumours == 1L, cohort$eligible_patients == 1L, identical(retained, "1"))
  failed <- select_d3(reg, mut, rbind(scna, scna[1]), rule, emit = function(...) stop("ambiguous tumour was emitted"))
  stopifnot(failed$eligible_tumours == 0L, failed$tumour_accounting$ambiguous_scna_join == 1L)
  fractional <- copy(scna); fractional[1, nMajor := 1.5]
  fractional_result <- select_d3(reg, mut, fractional, modifyList(rule, list(minimum_regions = 3)))
  stopifnot(!"s-1" %in% fractional_result$selection$samples)
  partial <- copy(scna); partial[2, endpos := 25L]
  partial <- rbind(partial, transform(scna[2], startpos = 26L, nMajor = 1.5))
  unsupported <- select_d3(reg, mut, partial, rule)$observations[mutation_id == "m3" & sample_id == "s-2"]
  stopifnot(nrow(unsupported) == 1L, is.na(unsupported$major_cn),
            grepl("unsupported_cn", unsupported$eligibility_reasons, fixed = TRUE))
  cat("D3 loader self-check passed: deterministic selection, missing/zero, collisions, ambiguous joins, fractional CN.\n")
}

args <- commandArgs(trailingOnly = TRUE)
if (identical(args, "--self-test")) {
  self_test()
} else {
  rule <- fromJSON(args[1])$d3_selection
  d <- "/inputs/D3"
  reg <- read_fst(file.path(d, "20221123_TRACERx421_mutation_table_region.fst"), as.data.table = TRUE,
                   columns = c("mutation_id", "tumour_id", "RegionID", "var_count", "depth"))
  mut <- read_fst(file.path(d, "20221109_TRACERx421_mutation_table.fst"), as.data.table = TRUE,
                   columns = c("mutation_id", "patient_id", "tumour_id", "chr", "start", "ref", "var"))
  scna <- read_fst(file.path(d, "20221109_TRACERx421_scna_table.fst"), as.data.table = TRUE,
                    columns = c("sample", "chr", "startpos", "endpos", "nMajor", "nMinor", "ACF"))
  if ("--cohort" %in% args) {
    result <- select_d3(reg, mut, scna, rule, emit = function(selection, index) {
      write_selection(selection, file.path("/out", sprintf("case-%04d", index)))
    })
    write_json(result, "/out/cohort_summary.json", auto_unbox = TRUE, pretty = TRUE)
  } else {
    result <- select_d3(reg, mut, scna, rule)
    write_selection(result, "/out")
    cat(sprintf("D3 selected: %d eligible regions, %d autosomal mutations; identifiers retained locally.\n",
                length(result$selection$samples), length(result$selection$mutations)))
  }
}
