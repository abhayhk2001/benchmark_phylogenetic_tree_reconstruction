# Inspection-environment reader check (task 1.3). Reads the TSV/JSON fixtures, writes FST and
# RDS copies of the TSV, reads them back, and checks contents round-trip. Then writes
# /out/r_check.json for the Python side to compare against.
suppressPackageStartupMessages({library(fst); library(data.table); library(jsonlite)})
fx <- "/inputs/inspect"
tsv <- fread(file.path(fx, "table.tsv"))
js <- fromJSON(file.path(fx, "meta.json"))
write_fst(tsv, "/out/table.fst"); saveRDS(tsv, "/out/table.rds")
fst_back <- as.data.table(read_fst("/out/table.fst")); rds_back <- readRDS("/out/table.rds")
stopifnot(identical(dim(tsv), c(3L, 5L)), all.equal(tsv, fst_back), all.equal(tsv, rds_back),
          identical(js$patients, c("P1", "P2")), js$n_regions == 3L)
res <- list(tsv_rows = nrow(tsv), tsv_cols = names(tsv), var_count_sum = sum(tsv$var_count),
            fst_equal = isTRUE(all.equal(tsv, fst_back)), rds_equal = isTRUE(all.equal(tsv, rds_back)),
            json_patients = js$patients, R = R.version.string,
            fst = as.character(packageVersion("fst")), data.table = as.character(packageVersion("data.table")))
write_json(res, "/out/r_check.json", auto_unbox = TRUE, pretty = TRUE)
cat("R readers ok\n")
