# Design

## Context

See proposal.md (Why). The full review, with the evidence behind each decision, is in `../openspec_conipher_adapters_and_pilot_plan.md` §3. Current state:

- **Foundation and PhyClone change.** The canonical cases (`data/canonical/`), the shared preprocessing artifacts (`data/derived/<case>/<mode>/bundle-1/`, each with a hashed `artifact.json`), `scripts/canonical.py` (validation, `pair_rows`, `write_pairs`), `scripts/run_in_env.py` (with `--timeout`), and `manifests/phyclone_panel.json` all exist. That change is active, with task 5.1 open. The capabilities `benchmark-canonical-data` and `benchmark-pilot-readiness` exist only as its ADDED deltas.
- **Image.** The `conipher` image pins CONIPHER `192a29c4ab078223b91aae5baf67752b2e6ea5db` (`v2.2.0-5-g192a29c`). Its lock resolves R 4.0.2 with `boot`, `igraph`, and `jsonlite`; the Dockerfile comment saying "R 4.1.3" is stale. `runs/conipher-example` holds the official example's RDS and text outputs, produced under emulation.

Facts from the pinned source that shape the approach:

- **Input columns.**
  - `treebuilding_preprocess` requires `CASE_ID, SAMPLE, CHR, POS, REF, ALT, CLUSTER, CCF_PHYLO, CCF_OBS, MUT_COPY, COPY_NUMBER_A, COPY_NUMBER_B`.
  - It also coerces `REF_COUNT, VAR_COUNT, DEPTH, ACF, PLOIDY` with `as.numeric`, so those columns must exist (an absent column fails the coercion).
  - `ACF`, `PLOIDY`, and the CN columns are never read afterwards. VAF = `VAR_COUNT/DEPTH`.
- **Identifier constraints.**
  - The mutation key is `CASE_ID:CHR:POS:REF:ALT`, and `remove_clustered_clones` splits it on `:` to recover chromosomes.
  - `grepl(prefix, CASE_ID[1])` validates the prefix, and `grepl(prefix, colnames)` selects the per-sample CCF columns, so every sample name must contain the prefix.
  - The output writers call `data.frame()`, which mangles names that contain spaces or `:`.
- **Mapping hazards.** `treeTable.tsv` remaps `treeCLUSTER` with `gsub` substring replacement, which corrupts labels such as `10` when `1` merges. The RDS `ccf_table_pyclone_clean` holds per-mutation final clusters after merges and copy-number removals.
- **Execution ordering.** `treebuilding_run` saves `<CASE_ID>.tree.RDS` before plotting and text output, and the text-output block runs regardless of its guarding `if`. The native `stop('too few mutations to run tree building')` fires when the largest cluster has fewer than `min_cluster_size` mutations.
- **Alternative trees.** `alt_trees` is natively deduplicated by sorted edge strings and bounded by `n_clusters_to_move` (default 5, with a "Restricting number of clusters" warning). `conipher_treebuilding` does not forward `...`, so that parameter is reachable only through the exported `treebuilding_preprocess` + `treebuilding_run`.
- **RNG.** It is consumed by `boot()` in `calc.pyclone.ci` (≥5,000 replicates, called on every nesting test regardless of `use_boot`) and by `sample()` in `remove_clustered_clones`.
- **Archived inputs.** D1 CONIPHER-family and D2 canonical cases were loaded from the archived CONIPHER inputs. Pairtree counts come from `pairtree/` inputs. FS-CRP has no archived CONIPHER input and no alleles. Under the common rule, fractional CN excludes 182/972 (clean) and 374/1,070 (noise) mutations.
- **Pair-table constraints.** `canonical.validate_tree` needs an artificial root that carries no mutations, and `pair_rows` hard-codes `normalization: unconditional_sample_counts`.
- **Host.** The development host is emulated, so its timings never size anything.

## Goals / Non-Goals

**Goals:**
- A CONIPHER path in which every derived field, identifier, exclusion, merge/removal, and support number can be traced and is checked on fixtures.
- One shared derived-frequency estimator that future frequency-based adapters and count-bootstrap replicates can call unchanged.
- Pilot evidence that separates adapter correctness, original-input seed stability, alternative-tree support, search-effort sensitivity, and resource cost.

**Non-Goals:**
- Changing the canonical eligibility rules, the loaders, or PhyClone exports.
- Patching or rebuilding the CONIPHER image, or using CONIPHER's integrated PyClone clustering.
- Accuracy metrics, or selecting anything by them or by archived outputs.
- A generic adapter framework or workflow engine.

## Decisions

### Layout
- **New files:**
  - `scripts/derived_inputs.py`: the estimator.
  - `scripts/conipher_adapter.py`: export, `id_mapping.tsv`, final mapping, and pair export.
  - `scripts/run_conipher.py`: the case runner.
  - `scripts/conipher_extract.R`: reads the RDS and writes JSON/TSV inside the image.
  - `scripts/conipher_panel.py`: builds and checks the manifest.
  - `manifests/conipher_panel.json` and `docs/conipher_output_semantics.md`.
  - Two reports, plus tests and fixtures under `tests/`.
- **Shared-code edit:** an optional `normalization` keyword on `canonical.pair_rows`, defaulting to the current label.
- **Where code runs:** Python logic stays host-testable; RDS reading runs through `run_in_env.py`.

*Alternative:* parse `allTrees.txt` and `clusterInfo.txt` on the host. Rejected because they lack per-mutation final assignments, and `treeTable.tsv` carries the gsub hazard.

### Shared estimator: closed-form, one-mutant-copy
`MUT_COPY = VAF·(p·CN_t + (1−p)·CN_n)/p`, unrounded and unclipped, where `CN_t = major + minor` and `CN_n = normal_cn`. Then `CCF_OBS = min(1, MUT_COPY)` and `CCF_PHYLO = CCF_OBS`.

The estimator is a pure function of one observation: no RNG, no cohort fitting. It is therefore re-runnable inside count-bootstrap replicates (protocol §9.2.1).

Unsupported observations are excluded before export with a reason: missing, depth 0, missing purity, `unsupported_cn`, or `CN_t = 0`. Clipped observations (`MUT_COPY > 1`) are counted per case as a multiplicity/CN-error diagnostic. Estimates are stored as a separate derived artifact.

*Alternatives:*
- CONIPHER's grid absolute-CCF. Rejected because underflow forces CCF = 1 at high depth, and its 0.01 grid floor makes alt = 0 meet `min_ccf`. The continuous MLE of the same model avoids both.
- Multiplicity inference by rounding `MUT_COPY`. Rejected because it is unidentifiable without timing and CN models, and the clustervars mode already declares one copy.
- Archived `MUT_COPY`/`CCF` values. Rejected because they are not observation-derived, and some may be simulator multiplicities.

### Unconsumed columns
Export `ACF` as canonical purity, `PLOIDY = NA`, and `COPY_NUMBER_A/B` as canonical major/minor. An invariance fixture proves that changing them alone leaves trees and assignments unchanged. A locus total CN never stands in for ploidy.

*Alternative:* a new ploidy metadata join in the loaders. Rejected because the pinned path never reads ploidy, and a loader change risks the frozen PhyClone exports.

### Common eligibility retained
Fractional-CN, missing-sample, and `CN_t = 0` mutations are excluded before the run. They stay in the universe as unresolved `excluded`, and their agreement with PhyClone's pre-run exclusion set is reported.

*Alternative:* feed CONIPHER its native fractional CN. Rejected for the primary run because protocol §9.3 requires common eligibility. It is deferred to a labelled sensitivity in the robustness change.

### Identifiers
- Fixed alphanumeric prefix `BMK`. `CASE_ID = BMK` followed by a zero-padded panel index. `SAMPLE = <CASE_ID>_S<k>` in selected-sample order.
- `CHR`/`POS` canonical.
- `REF`/`ALT` canonical, or the declared identifier-only placeholder `N` where canonical alleles are null.
- `id_mapping.tsv` reverses every native mutation key, sample code, and cluster label.
- Export fails on a collision, on `:` or whitespace in a native field, or on a prefix mismatch.

*Alternative:* pass canonical IDs through, as archived inputs used `PREFIX_<sample>`. Rejected because D3 `:` and Pearsim spaces break the native key split and the `data.frame` names.

### Execution paths
- **Primary:** `set.seed(seed); conipher_treebuilding(...)` with every pinned default passed explicitly (implicit `n_clusters_to_move=5`).
- **Increased effort (pilot only):** exported `treebuilding_preprocess` then `treebuilding_run(..., n_clusters_to_move=10)`. It is admitted only after the direct path at 5 reproduces the primary RDS trees, assignments, and merges at the same seed.
- **Recorded per run:** R version, `RNGkind()`, seed, command, input hashes, image/source identity, threads, and wrapper resources.

*Alternative:* report "no effort control". Rejected because a supported, unpatched control exists.

### Success and failure
- **Success:** exit 0, the RDS present, and the required fields valid (`graph_pyclone$default_tree`, `alt_trees`, `trunk`, `edgelength`, `ccf_table_pyclone_clean`, `merged_clusters`, `cpn_removed_clusters`, `parameters`).
- **Failure:** any non-zero exit, even when an RDS exists. Partial artifacts are retained and not salvaged.
- **Classes:** the protocol §17.3 classes. The native "too few mutations" stop is `unsupported_input`. A case's pairs are all `run_failed` when it fails.
- **Reuse:** only when settings, input hashes, identity, and allocation match exactly.

### Final mapping and relationships
- **Final assignment:** `ccf_table_pyclone_clean` rownames and `PycloneCluster` via `id_mapping.tsv`, cross-checked against chained `merged_clusters`, `cpn_removed_clusters`, and the default-tree nodes. Mutations that are removed, in small clusters, or absent from the tree are unresolved `excluded` at stage `conipher-native`.
- **Representative:** `default_tree`, with edges parent → child and the trunk as the biological root.
- **Reusing `pair_rows`:** a synthetic root carrying no mutations is inserted above the trunk only to satisfy `validate_tree`, so trunk mutations stay ancestral to all others.
- **Alternative support:** unique alternatives (re-deduplicated), each with count 1, with denominator equal to their number. An unparseable alternative makes the run `incomplete_uncertainty_extraction` and the representative is kept.
- **Labels:** `normalization=unweighted_unique_alternative_tree_fraction`. SCE and edge-probability scores are diagnostics only.
- **Pair flags:** `cluster_forced` = same input cluster (CONIPHER never splits clusters). Merge-induced same-clone pairs stay inferred and are counted separately.

*Alternatives:*
- Weighting alternatives by SCE or edge probability. Rejected because neither is a normalized posterior.
- Using the lowest-SCE tree as the representative. Rejected because protocol §11 specifies the native default tree.

### Panel and pilot
- **Manifest:** `conipher_panel.json` references the `phyclone_panel.json` SHA-256 and copies its selections. It adds CONIPHER R seeds 6001–6005 and fixes the bundle-1 shared partitions.
- **Validation outcomes:** the PhyClone set minus its naive-FS-CRP configuration, giving 26.
- **Validation caps:** 900 s for inference, 300 s for extraction, and 8 CPU-hours, with reservations of cpus × cap.
- **Pilot:** CONIPHER-clean LTXSIM001 and Pearsim K30/S10 first-8, in estimated mode. The variants are 5 seed bundles × {5, 10} `n_clusters_to_move` (20), plus one same-seed repeat (21 inference jobs, each with an extraction job).
- **Pilot envelope:** 1 CPU, single-threaded, 6 GiB, a 3,600 s inference cap, a 600 s extraction cap, and 26 CPU-hours.
- **Host gate:** only `emulated: false` x86-64 Linux records count toward timing and settings.

*Alternative:* PhyClone-style chain and iteration variants. Rejected because CONIPHER has no such controls.

### Cross-check framing
Compare CONIPHER-clean LTXSIM001, Pearsim K30/S10 first-8, and HGSOC p2 WGS against the archived CONIPHER inputs. Raw-field agreement is labelled a round-trip check where canonical data came from that file, and independent for Pearsim counts. Derived-field differences are explained against the estimator. The missing FS-CRP input is reported. Archived clusters, CCFs, outputs, and status are never selectors.

## Risks / Trade-offs

- [No native host] → Task 4.2 stays open and the change is not archived. Correctness proceeds under emulation.
- [The one-copy CCF misstates amplified mutations] → Clipped counts are reported per case and the assumption is disclosed. Multiplicity-aware estimation is deferred with a recorded reason.
- [Common eligibility removes up to a third of CONIPHER-family mutations] → They are reported as unresolved coverage, with the deferred fractional-CN sensitivity named as a limitation.
- [Synthetic Pearsim/FS-CRP chromosomes make `correct_cpn_clusters` non-biological] → The default is kept, and removals are reported per stratum without post-hoc setting changes.
- [K100/S100 and oracle runs hit the caps] → `timeout` outcomes are retained; caps are not relaxed silently.
- [`n_clusters_to_move=10` explodes combinatorially on 30 clusters] → It runs under the same cap; timeouts are evidence about search cost.
- [Seeds never change the output] → The configuration is reported as effectively deterministic (protocol §11.3), and all prespecified variants are still accounted for.
- [The direct path diverges from `conipher_treebuilding`] → The effort variant is excluded and the divergence documented.
- [D3 is CONIPHER's development cohort, and its published trees are CONIPHER-derived] → D3 is used for qualification only; published trees and PhyloCCFs are never inputs, selectors, or agreement evidence.
- [The PhyClone change is archived or altered first] → Deltas are ADDED-only with distinct names. Validate strictly again after any sync.

## Migration Plan

Additive only. The optional `pair_rows` keyword keeps PhyClone pair output byte-identical, and the existing fixtures are rerun to prove it. Rollback means removing the new scripts, manifest, docs, and reports and dropping the keyword.

## Open Questions

- Whether `alt_trees[[1]]` always equals `default_tree` at the pinned commit. Task 1.1 resolves this; the representative is the default tree either way.
