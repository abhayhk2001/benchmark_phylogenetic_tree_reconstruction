# Extract one published CONIPHER tree and its corrected mutation assignments for evaluation.
suppressPackageStartupMessages({library(fst); library(jsonlite)})

case <- fromJSON("/inputs/metadata.json")
trees <- readRDS("/inputs/20221109_TRACERx421_phylogenetic_trees.rds")
matches <- which(vapply(trees, function(tree) identical(as.character(tree$tumour_id), case$tumour_id), logical(1)))
if (length(matches) != 1L) stop("expected exactly one published tree for the requested tumour")
graph <- trees[[matches]]$graph_pyclone
edges <- graph$Corrected_tree
trunk <- as.character(graph$trunk)
if ((!is.matrix(edges) && !is.data.frame(edges)) || ncol(edges) != 2L || length(trunk) != 1L)
  stop("invalid published CONIPHER corrected tree")
child <- as.character(edges[, 2])
parent <- as.character(edges[, 1])
if (anyDuplicated(child) || trunk %in% child || !all(parent %in% c(trunk, child)))
  stop("published tree cannot be rooted at its declared trunk")
parents <- as.list(setNames(c("__root__", parent), c(trunk, child)))
columns <- c("mutation_id", "tumour_id", "PyCloneCluster_SC_TB_corrected")
records <- read_fst("/inputs/20221109_TRACERx421_mutation_table.fst", columns = columns)
records <- records[records$tumour_id == case$tumour_id & records$mutation_id %in% case$universe$mutations, ]
if (anyDuplicated(records$mutation_id)) stop("ambiguous published mutation mapping")
nodes <- as.character(records$PyCloneCluster_SC_TB_corrected)
mapped <- !is.na(nodes) & nodes %in% names(parents)
assignments <- as.list(setNames(nodes[mapped], records$mutation_id[mapped]))
write_json(list(root = "__root__", parents = parents, assignments = assignments),
           "/out/tree.json", auto_unbox = TRUE, pretty = TRUE)
