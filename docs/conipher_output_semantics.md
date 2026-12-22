# CONIPHER native input and output contract

This contract applies only to CONIPHER commit `192a29c4ab078223b91aae5baf67752b2e6ea5db`
(`v2.2.0-5-g192a29c`), recorded in `envs/pins.json:8` and verified against
`envs/src/CONIPHER` with `git rev-parse HEAD`. Source links below pin that commit.
The adapter uses tree building with an external partition: the public wrapper calls
preprocessing and tree building directly, without integrated clustering
([main:42–65](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L42-L65)).

## Input columns and identifiers

`treebuilding_preprocess` explicitly requires `CASE_ID`, `SAMPLE`, `CHR`, `POS`,
`REF`, `ALT`, `CLUSTER`, `CCF_PHYLO`, `CCF_OBS`, `MUT_COPY`, `COPY_NUMBER_A`, and
`COPY_NUMBER_B`. It also unconditionally coerces `REF_COUNT`, `VAR_COUNT`, `DEPTH`,
`ACF`, and `PLOIDY` to numeric, so these columns must be present even though they
are absent from `required_cols`
([main:186–227](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L186-L227)).

Consumption in the pinned tree-building path is as follows:

| Fields | Native use |
|---|---|
| `CASE_ID`, `CHR`, `POS`, `REF`, `ALT` | Mutation row key `CASE_ID:CHR:POS:REF:ALT`; the first case ID also names the RDS. |
| `SAMPLE` | Per-sample column names and order. |
| `CLUSTER` | External cluster assignment, copied to `PycloneCluster`. |
| `CCF_PHYLO` | Corrected table's CCF columns; drives nesting, clonality, and tree growth. |
| `CCF_OBS` | Absolute table's CCF columns, used in merge compatibility testing. |
| `VAR_COUNT`, `DEPTH` | Stored count/coverage columns and `VAF = VAR_COUNT / DEPTH`. |
| `MUT_COPY` | Stored `_mut.cpn.num`; caps corrected CCF in merge-compatibility testing. |
| `COPY_NUMBER_A/B` | Stored `_nAraw`/`_nBraw`; no subsequent reads in the pinned tree helpers. |
| `REF_COUNT`, `ACF`, `PLOIDY` | Coerced but never subsequently read by this path. |

The table follows preprocessing assignments
([main:197–227](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L197-L227),
[main:269–367](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L269-L367))
and the complete `treebuilding_helper_functions.R` symbol scan. Mutation copy
number is read through a dynamically constructed column name and caps each
corrected CCF before the merge-compatibility Wilcoxon test
([helper:1237–1272](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L1237-L1272)). Absolute CCF's
merge role is explicit at
[main:534–558](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L534-L558).
The absolute-table loop writes its count columns into `input_format` rather than
`input_format_absolute` (main:341–343); their `NA` values in the example are native
behavior, not missing observations in the adapter.

The case prefix is checked with `grepl(prefix, CASE_ID[1])`
([main:209–214](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L209-L214)).
CCF selection first applies the same regular-expression prefix to column names
([helper:2411–2413](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L2411-L2413));
every exported sample therefore contains the fixed alphanumeric prefix `BMK`.
Mutation chromosome recovery splits the row key on `:` and takes field two
([helper:1433–1446](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L1433-L1446)).
Native fields cannot contain `:` or whitespace, and native mutation keys must be
unique. The adapter's reversible codes and identifier-only `N` allele placeholders
are prescribed by the active change's `design.md`, “Identifiers”.

Writers construct `data.frame` objects from native matrices
([main:108–112](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L108-L112),
[main:123](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L123)).
Observed in the wrapped R inspection: `data.frame("BMK sample:x"=1)` names its
column `BMK.sample.x`. Original sample IDs containing spaces or colons must never
be recovered from those mangled text headers.

## Native RDS fields

| Field | Interpretation and source |
|---|---|
| `graph_pyclone$default_tree` | Two-column parent → child edge matrix, returned by `grow.trees`; biological representative. |
| `graph_pyclone$trunk` | Biological trunk cluster, which carries mutations; no mutation-free artificial root is supplied. |
| `graph_pyclone$edgelength` | Named mutation counts by cluster, potentially including clusters omitted from the final tree. |
| `graph_pyclone$alt_trees` | Native list of unique alternative edge matrices, including the default. |
| `ccf_table_pyclone_clean` | Mutation-key row names and final `PycloneCluster` after merges and copy-number removals; rows may still name clusters omitted from the tree. |
| `merged_clusters` | Native merge-history matrix, or `NA` when there are no merges. |
| `cpn_removed_clusters` | Native copy-number-removal labels, or `NA` when none were removed. |
| `parameters` | Case/prefix/output path and the explicit tree-building settings through `min_cluster_size`; it omits the multi-tree flag and effort limit. |

Tree orientation follows the construction `cbind(i, nested descendants of i)`
([helper:447–461](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L447-L461));
trunk selection maximizes nesting-column sums
([main:505–511](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L505-L511)).
The adapter inserts a mutation-free synthetic root above that biological trunk only
to satisfy the canonical tree validator (`scripts/canonical.py:validate_tree`).
The single-cluster branch returns the sentinel edge `1 → 1`, with the actual trunk
separately recorded; it must be normalized as a one-node tree rather than accepted
as a general self-cycle
([helper:463–465](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L463-L465)).

The clean table is initialized from input and updated after merging and copy-number
filtering; merge and removal records are saved independently
([main:448–457](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L448-L457),
[main:560–618](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L560-L618)).
`parameters` is populated at
[main:429–441](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L429-L441).
Small clusters are excluded from nesting, and an insufficient total or largest
cluster raises `too few mutations to run tree building`
([helper:46–48](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L46-L48),
[main:489–490](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L489-L490)).

## Alternative trees and RNG

At this commit `alt_trees[[1]]` equals `default_tree` for a completed native run:
the search initializes both original and first accepted tree from the default
([helper:895](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L895),
[helper:1116–1118](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L1116-L1118));
the no-alternative fallback also wraps the default in a list. Final deduplication
sorts `parent:child` strings, keeps the first occurrence, and preserves that order
([main:674–702](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L674-L702)).
The adapter still reads the explicit default field rather than assuming a rank.

`n_clusters_to_move=5` bounds the number of clusters moved simultaneously, not the
number of resulting trees. A larger candidate set emits `Restricting number of
clusters to simultaneously move to ...`; combinations are enumerated up to that
bound
([helper:875–889](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L875-L889)).
The public wrapper accepts `...` but does not forward it to `treebuilding_run`
([main:13–26](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L13-L26),
[main:54–65](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L54-L65)).
The exported direct path exposes `n_clusters_to_move`
([main:411–423](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L411-L423)).
SCE and edge-probability scores are computed after topology construction; neither
changes `default_tree`
([main:714–727](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L714-L727)).
Under the active change's “Alternative support” decision they remain diagnostics;
the adapter reports an unweighted fraction over unique alternatives, not a posterior.

Cluster-CI bootstrap uses `boot()` on per-mutation CCFs with at least 5,000
replicates, increasing to the next thousand when total mutation count reaches
5,000
([helper:2445–2459](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L2445-L2459)).
It is called before checking `use_boot`, so disabling CI selection does not remove
that RNG consumption
([helper:50–59](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L50-L59),
[helper:110–118](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L110-L118)).
Chromosome-based removal also consumes RNG through repeated `sample()` calls
([helper:1452–1458](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/treebuilding_helper_functions.R#L1452-L1458)).
These native operations are distinct from the future count-bootstrap experiment
specified in the active change's `benchmark-pilot-readiness` delta.

## Text-output hazards, ordering, and observed example

`treeTable.tsv` applies `gsub(old_label, merged_label, treeCLUSTER)`, a substring
replacement that can change cluster `10` when cluster `1` merges. Use the clean
RDS mutation assignments and exact label lookups instead
([main:144–154](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L144-L154)).
The RDS is saved inside `treebuilding_run` before the wrapper attempts plotting or
text output
([main:773–791](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L773-L791),
[main:54–78](https://github.com/McGranahanLab/CONIPHER/blob/192a29c4ab078223b91aae5baf67752b2e6ea5db/R/main_treebuilding_functions.R#L54-L78)).
The wrapper's `if` guards only the immediately following `cat`, leaving its braced
plot/text block unconditional (main:70–74). A nonzero process exit remains a failure
even if an RDS exists (active change, “Success and failure”).

The wrapped inspection `runs/conipher-contract-inspect-permitted/execution.json`
and `meta/stdout.log` record these observations from
`runs/conipher-example/out/CRUKTOY001.tree.RDS`: all required fields exist;
`default_tree` has eight edges; `trunk="1"`; there are two alternatives;
`identical(alt_trees[[1]], default_tree)` is `TRUE`; the clean table has 577 rows;
`merged_clusters` and `cpn_removed_clusters` are `NA`; `tree_removed_clusters`
contains three labels. The graph has 12 named mutation-count entries but only
nine retained tree nodes. R reports `R version 4.0.2 (2020-06-22)`.

`envs/conipher/Dockerfile:2` still says R 4.1.3. The explicit lock instead pins
`r-base-4.0.2-h95c6c4b_0` (`envs/conipher/lock/conda-explicit.txt:136`), consistent
with the observed runtime. This documentation does not rebuild or patch the image.

The canonical-data and pilot-readiness capability deltas still belong to the active
[`validate-phyclone-adapters-and-pilot`](../openspec/changes/validate-phyclone-adapters-and-pilot/)
change. The CONIPHER proposal's dependency and integration task require keeping its
shared deltas intact and archiving PhyClone first. Emulated example evidence verifies
correctness only; the native pilot gate (Linux x86-64 with Apptainer, on the cluster) remains
required by the CONIPHER `benchmark-pilot-readiness` delta.
