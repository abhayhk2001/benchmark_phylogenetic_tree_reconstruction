#!/usr/bin/env Rscript
# Extract the native RDS in the pinned image; text outputs do not preserve assignments.
suppressPackageStartupMessages(library(jsonlite))
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2) stop("usage: conipher_extract.R INPUT.tree.RDS OUTPUT.json")
x <- readRDS(args[1])
need <- function(object, fields) {
  if (!is.list(object) || !all(fields %in% names(object)))
    stop(paste("required RDS fields missing:", paste(setdiff(fields, names(object)), collapse = ",")))
}
need(x, c("graph_pyclone", "ccf_table_pyclone_clean", "merged_clusters", "cpn_removed_clusters", "parameters"))
g <- x$graph_pyclone
need(g, c("default_tree", "alt_trees", "trunk", "edgelength"))
if (length(g$trunk) != 1 || is.na(g$trunk)) stop("invalid trunk")
trunk <- as.character(g$trunk)
if (is.null(names(g$edgelength)) || anyDuplicated(names(g$edgelength)) || anyNA(g$edgelength))
  stop("invalid named edgelength")
single <- length(g$edgelength) == 1 && identical(names(g$edgelength), trunk)
tree <- function(value) {
  if (is.null(dim(value)) || ncol(value) != 2 || anyNA(value)) stop("invalid native edge matrix")
  sentinel <- single && nrow(value) == 1 && all(as.character(value) == "1")
  edges <- if (sentinel || nrow(value) == 0) list() else
    lapply(seq_len(nrow(value)), function(i) unname(as.character(value[i, ])))
  list(edges = edges, native_single_cluster_sentinel = sentinel)
}
default <- tree(g$default_tree)
alts <- if (!is.list(g$alt_trees)) list(list(error = "invalid alternative-tree list")) else
  unname(lapply(g$alt_trees, function(value) tryCatch(tree(value), error = function(e) list(error = conditionMessage(e)))))
a <- x$ccf_table_pyclone_clean
if (is.null(dim(a)) || !("PycloneCluster" %in% colnames(a)) ||
    is.null(rownames(a)) || anyDuplicated(rownames(a)) || anyNA(a[, "PycloneCluster"]))
  stop("invalid per-mutation assignment table")
assignments <- lapply(seq_len(nrow(a)), function(i)
  list(mutation_key = rownames(a)[i], cluster_id = as.character(a[i, "PycloneCluster"])))
merges <- x$merged_clusters
if (length(merges) == 0 || (length(merges) == 1 && is.na(merges))) merges <- list() else {
  if (is.null(dim(merges)) || ncol(merges) != 3 || anyNA(merges)) stop("invalid merge table")
  merges <- lapply(seq_len(nrow(merges)), function(i)
    list(from_cluster = as.character(merges[i, 1]), to_cluster = as.character(merges[i, 3])))
}
removed <- as.character(x$cpn_removed_clusters[!is.na(x$cpn_removed_clusters)])
out <- list(schema_version = 1L, default_tree = default, alt_trees = alts, trunk = trunk,
  edgelength = as.list(g$edgelength), assignments = assignments, merged_clusters = merges,
  cpn_removed_clusters = as.list(unname(removed)), parameters = x$parameters,
  diagnostics = list(alt_trees_sum_condition_error = g$alt_trees_sum_condition_error,
    alt_trees_edge_probability = g$alt_trees_edge_probability,
    cluster_qc = x$nested_pyclone$cluster_qc))
write_json(out, args[2], auto_unbox = TRUE, pretty = TRUE, na = "null", null = "null", digits = NA)
