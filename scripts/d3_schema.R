# Dump the schema (dimensions, column names/types, a few distinct values) of every D3 table
# so the eligibility audit uses real column names. Prints only column-level metadata and
# counts, never data rows (TRACERx421 is academic-use only).
# Run: inspect image with data/raw/D3 mounted at /inputs/D3.
suppressPackageStartupMessages({library(fst); library(data.table)})
d <- "/inputs/D3"
describe <- function(x, name) {
  cat(sprintf("\n## %s\nclass: %s\n", name, paste(class(x), collapse = ",")))
  if (is.data.frame(x)) {
    cat(sprintf("dim: %d x %d\n", nrow(x), ncol(x)))
    for (col in names(x)) {
      v <- x[[col]]
      cat(sprintf("  %-40s %-10s n_distinct=%-8d n_na=%d\n", col, class(v)[1],
                  length(unique(v)), sum(is.na(v))))
    }
  } else if (is.list(x)) {
    cat(sprintf("length: %d\nnames(head): %s\n", length(x), paste(head(names(x), 5), collapse = ",")))
    el <- x[[1]]
    cat(sprintf("first element class: %s; names: %s\n", paste(class(el), collapse = ","),
                paste(head(names(el), 40), collapse = ",")))
  }
}
for (f in sort(list.files(d, pattern = "\\.(fst|rds|RDS)$"))) {
  p <- file.path(d, f)
  x <- if (grepl("\\.fst$", f)) read_fst(p, as.data.table = TRUE) else readRDS(p)
  describe(x, f)
}
