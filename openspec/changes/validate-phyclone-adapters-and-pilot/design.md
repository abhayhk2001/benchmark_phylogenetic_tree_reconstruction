# Design

## Context

See proposal.md (Why). The foundation provides:
- pinned images, including `phyclone` (PhyClone 0.8.0, commit `27383246c1`), `inspect`, `pyclone-vi`, and `pairtree` with `clustervars`
- `scripts/run_in_env.py`, which writes an execution record but has no time limit and defaults to `--cpus 1`
- `manifests/sources.json`
- the role-separated inventories `reports/inventory_D1*.tsv` and `reports/inventory_D2*.tsv`
- the D3 audit (`reports/d3_eligibility.{md,json}`)

Constraints shaping the approach:
- **Archived PhyClone runs come in two variants.** `phyclone_outliers` covers all 1,626 D1 cases and the D2 configurations; `phyclone_naive` covers only the 300 FS-CRP cases.
- **D1 inventory labels need correcting in the panel.** The inventory labels `CONIPHER_Noise` `family_type=primary`, but protocol §5.2 treats it as model violation.
- **D1 Pearsim has no native 8-sample case.** It offers K ∈ {3, 10, 30, 100} and S ∈ {1, 3, 10, 30, 100}.
- **File formats need specific images.** D3 tables are FST/RDS and the PhyClone trace is HDF5, so their readers need the `inspect` and `phyclone` images.
- **The development host is emulated.** Its timings must not size anything.

## Goals / Non-Goals

**Goals:**
- One canonical contract, including the pair table, that comparator adapters can reuse unchanged.
- A PhyClone path whose every conversion, exclusion, and support number is traceable and has been hand-checked on fixtures.
- Pilot evidence that separates adapter correctness, inference stability, and resource cost.

**Non-Goals:**
- Accuracy metrics against truth or references, and selecting anything on them.
- A workflow engine, new images, or rebuilding working images.
- Unclustered PhyClone runs. A cluster file is always supplied.
- Editing the acquisition inventories.

## Decisions

### Layout and execution
New code follows the existing layout: scripts in `scripts/`, tests and small fixtures in `tests/`, and the panel manifest in `manifests/`. Pure-Python logic covers schema validation, conversion, the eligibility universe, and tree-to-pair conversion. It stays host-testable with `python3 -I -m unittest discover -s tests`. Steps that read FST/RDS or HDF5 run through `run_in_env.py` in the `inspect` or `phyclone` image. Canonical data, cluster tables, and run outputs go to git-ignored `data/` and `runs/`. `reports/` receives only aggregate summaries.
*Alternative:* a workflow engine such as Snakemake. Rejected because the panel is small and the wrapper already gives provenance.

### Canonical records as long-format tables
Each case has one long-format mutation–sample observation table, a case metadata file, and a separate evaluation-record directory. Exports read observations through an explicit field allowlist. The leakage test perturbs evaluation-only fields and asserts that the PhyClone and clusterer exports are byte-identical.
*Alternative:* one wide table per case with truth columns hidden. Rejected because it is too easy to leak truth by mistake.

### Dataset-specific loading
- **Pearsim (D1):** the deterministic diploid, normal-CN, purity-1.0 mapping with synthetic coordinates is applied only after the read-probability assumption (ω = 0.5) is checked.
- **HGSOC (D2):** patient/configuration pairing is kept, and archived study clusters stay a separate mode.
- **D3:** raw counts are used, with SCNA purity and CN joined independently. Supported autosomal observations only. Normalized-ID collisions and multi-segment matches fail loudly.

### Primary PhyClone configuration: outlier/loss modelling
This matches the archived `phyclone_outliers` inputs and protocol §3.1, where clone `-1` is unresolved. During the cross-check, the exact flag form is read from the archived inputs: `--assign-loss-prob` with `chrom` and PyClone-VI `cellular_prevalence`, or a global `--outlier-prob`. The flags are then frozen in the manifest.

In oracle mode, cluster prevalence must come from observations rather than true frequencies. Otherwise oracle runs use the global `--outlier-prob` form and are labelled accordingly. A naive (`--outlier-prob 0`) run appears only as a labelled check on the FS-CRP loss case.
*Alternative:* naive as the primary configuration. Rejected because it discards PhyClone's distinctive loss handling, which the robustness strata exist to test.

### Pair table owned by canonical data
The pair table belongs to the canonical-data capability, not to the PhyClone adapter, so comparators produce the same object (protocol §12.1). Rows hold unordered eligible pairs in canonical order (sorted permanent IDs), so A/B direction is stable. A representative tree is a 0/1 row. An ensemble gives fractional support.

Unresolved mass carries a reason: `excluded`, `lost_or_outlier`, or `run_failed`. With a cluster file, PhyClone moves whole clusters, so within-cluster pairs are always same clone or jointly `-1`. These pairs are marked `cluster_forced` and summarized apart from inferred pairs, so that preprocessing does not appear as inferred certainty.

### Native support
Native support is computed from post-burn-in sampled topologies, weighted by their counts, after the trace and topology-report semantics of the pinned commit have been confirmed. `log_p` is not normalized into probabilities. Partial representation is kept as unresolved mass. Any conditional normalization is labelled.

Native posterior support, seed variability, and (later) bootstrap stability stay distinct quantities (protocol §10).

### Wrapper safety limit
`run_in_env.py` gains `--timeout SECONDS`. When it expires, the wrapper stops and removes the container and writes the record with `exit_reason: timeout`, plus the limit, elapsed time, and partial artifacts. The default is no limit, so existing example runs and records keep their behaviour.

Multi-chain runs set `--cpus` to the chain count, and the record keeps the allocation.
*Alternative:* PhyClone's own `--max-time`. Rejected because it is tool-specific and stops sampling rather than enforcing a resource limit. It can still be recorded as a setting.

### Panel and pilot design
The manifest is written before loading and fixes selection rules, so no case is chosen by inspection.

| Dataset | Selection |
|---|---|
| D1 | One clean case per primary family (Pearsim/Pairtree, CONIPHER-clean), plus CONIPHER-noise, copy-number-error, and FS-CRP loss cases, chosen by sorted identifier within each stratum |
| D2 | All six configurations |
| D3 | A rule giving the QC criteria (supported autosomal CN, `major_cn > 0`, counts and purity present, minimum depth) and picking the first tumour in sorted order with at least four eligible regions. The resolved ID is stored only locally |
| Hard case | The first K=30, S=10 Pearsim case by identifier, restricted to its first eight samples. K is verified to exclude the root, and clones with zero prevalence in the subset are recorded |

Pilot variants are five seed bundles (protocol §11.3), 1 versus 4 chains, and default versus increased iterations, all under a declared CPU-hour budget and safety limit. Only `emulated: false` records count toward resource and setting gates.

### Optional archived-output comparison
New MAP relationships may be compared with archived `phyclone_outliers` outputs as a sanity check of the adapter. The comparison is never used to select cases, settings, or representatives.

## Risks / Trade-offs

- [No native x86-64 host available] → Task 5.1 stays incomplete and the change is not archived. Correctness tasks proceed on emulation, and the reports state that the gate is open.
- [Archived inputs do not reveal the exact outlier flags] → The configuration is decided from the README and the `chrom`/`cellular_prevalence` columns present. The choice is documented and the cross-check reports the uncertainty.
- [The trace or topology semantics differ from the documentation] → Verify against the pinned source and a hand-built ensemble before reporting support.
- [The K=30 eight-sample subset has clones with zero prevalence] → The subset is still valid for timing and stability. Unobservable clones are recorded, and the case is not used for accuracy.
- [The D3 rule selects an atypical tumour] → Accepted to avoid outcome-driven selection. Its aggregate characteristics are reported.
- [Hard-case runs exhaust the budget] → The safety limit and `timeout` classification keep the failure as evidence rather than a silent gap.

## Migration Plan

Additive only. `--timeout` is optional and existing scripts are unchanged. Rollback means removing the new scripts and manifest.

## Open Questions

- The exact post-burn-in handling in the pinned `topology-report`. It is resolved by source inspection in task 4.2 and does not change the specs.
