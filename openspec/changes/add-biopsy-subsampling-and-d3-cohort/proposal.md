# Proposal

## Why

RQ5 and protocol §15 need a biopsy-subsampling experiment, and §7 needs D3 (TRACERx421) at cohort scale. Neither exists:

- No code enumerates or samples biopsy subsets or writes a subset manifest. Nothing implements the common-cluster versus available-data versions (§15.2), the single-biopsy smoke test (§15.3) or subset stability metrics.
- Only one D3 tumour is loaded (`data/canonical/D3-selected`, under input policy v1 only). `evaluation_panels.py` refuses every D3 identifier. No reference pairs are built from the published `20221109_TRACERx421_phylogenetic_trees.rds`, and no alternative full-data references exist (§7.5).

The column-level audit already passed: 169 patients have at least four eligible regions. The data are already downloaded.

## What Changes

- **D3 cohort loading.**
  - Generalise `load_d3.py` and `load_d3.R` from the single selected tumour to every tumour meeting the existing `D3-selection-rule.json` criteria.
  - Write the cases under `canonical-v2`, with exclusions documented before any method runs.
  - Identifiers stay in ignored paths. Reports carry aggregate counts only.
- **D3 panel.**
  - Add a `d3` panel to `evaluation_panels.py`, replacing the blanket D3 refusal with a lock that lists hashed case keys in an ignored resolution file.
  - The tracked manifest holds only the panel hash and counts.
  - If compute requires a subset, it is drawn by prespecified biological and data-quality strata (§7.4; design D4).
- **D3 references.**
  - `published_reference` pairs come from the CONIPHER-derived published trees. Their dependency on CONIPHER is disclosed in the metadata.
  - `full_data_<method>` reference pairs come from each method's full-data representative.
  - All are labelled reference hypotheses. Scores against them are reported as concordance, never as accuracy.
- **Biopsy-subset manifest (`scripts/biopsy_subsets.py`).** For each eligible tumour and each size k ∈ {2, 4, 8, …} up to n − 1:
  - enumerate all subsets when C(n, k) ≤ 20;
  - otherwise draw 20 without replacement using a seeded rule in a `biopsy-subset` seed namespace.
  - The manifest is hash-locked.
- **Subset case writer.** Derives a canonical case from a parent by keeping the subset's samples. It records the parent hash and subset id. The mutation universe stays that of the parent full-data case, and mutations unobserved in the subset are flagged, not dropped silently.
- **Two preprocessing versions.**
  - `common-cluster`: reuses the declared full-data partition.
  - `available-data`: re-runs PyClone-VI on the retained biopsies only.
  - Both labels propagate into run ids and pair tables.
- **Single-biopsy smoke.** One subset of size 1 per tool on one D2 case. Unsupported tools are recorded as `unsupported_input`, separately from failures.
- **Subset stability metrics.**
  - Per pair: the fraction of subsets of size k whose winning state matches the full-data state, and the fraction resolved.
  - Per tumour: the mean over pairs, summarised within patient before cohort aggregation.
  - Concordance with each reference at each k.
- **Subset runner integration.** The five runners accept subset cases through the same panel-lock path.

## Capabilities

### New Capabilities

- `benchmark-biopsy-subsampling`: subset manifest, subset cases, the two preprocessing versions, the single-biopsy smoke and stability metrics.
- `benchmark-d3-cohort`: D3 cohort loading, panel lock, published and full-data references, and the restriction rules.

### Modified Capabilities

None. The D3 refusal in `generate-fresh-d1-grid-and-lock-evaluation-panels` stays in force for its own panels. The new `d3` panel is separate.

## Impact

- **Code:** `scripts/load_d3.py`, `scripts/load_d3.R`, `scripts/evaluation_panels.py`, `scripts/reference_pairs.py`, new `scripts/biopsy_subsets.py`, `scripts/canonical.py` (the subset-case writer), the runners (mode labels) and tests.
- **Data:** all D3 cases, references, subsets and runs stay in ignored local paths (academic-use only).
- **Dependencies:**
  - Main-phase subset runs need the settings freeze.
  - Full-data references need full-data main runs.
  - D2 subsampling is descriptive only (three patients).
- **Out of scope:** clinically motivated selection rules, unless region metadata supports them (§15.4; recorded as a follow-up).
