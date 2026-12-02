# Proposal

## Why

Protocol §21 plans eight figures and four tables. §22 requires figure-generation scripts, seed and subset manifests, and a documented small reproduction example. §23 criterion 10 requires that the published workflow reproduce the principal figures and tables. The repository has no plotting or table-building code and no reproduction example.

## What Changes

- **New `scripts/figures.py`.** One function per figure, each reading only scored summary files (JSON or TSV), never raw runs or truth.
  - Figure 1: workflow diagram and the three support types (static SVG).
  - Figure 2: accuracy by generator and difficulty.
  - Figure 3: calibration and accuracy-coverage curves.
  - Figure 4: representative trees, native summaries and support heatmaps.
  - Figure 5: biopsy count against stability and concordance.
  - Figure 6: cross-method agreement and shared errors.
  - Figure 7: robustness.
  - Figure 8: quality against effort.
- **New `scripts/tables.py`.**
  - Table 1: algorithm inputs, outputs, versions and links, from `envs/pins.json` and the panels.
  - Table 2: dataset suitability and included counts, from inventories and panel manifests.
  - Table 3: primary outcomes with intervals and coverage.
  - Table 4: failures, exclusions, convergence and resources, from the execution summary.
- **Release guard.** Figures and tables derived from D3 are written only to ignored paths unless they hold aggregate values. A guard test enforces this.
- **New `examples/reproduce_small/`.** A documented run on one CC BY 4.0 D1 case and one D2 configuration:
  - all five tools at minimal settings;
  - B = 3 replicates;
  - scoring and one figure and one table.
  - A single script executes it end to end and compares checksums of deterministic outputs.
- **Manifest index.** One `manifests/release_index.json` listing the data, software, seed and subset manifests with hashes (§22).

## Capabilities

### New Capabilities

- `benchmark-reporting-and-reproduction`: figure and table generation from scored summaries, the release guard, the reproduction example and the manifest index.

### Modified Capabilities

None.

## Impact

- **Code:** new `scripts/figures.py`, `scripts/tables.py`, `examples/reproduce_small/` and tests.
- **Dependencies:** a pinned plotting library (matplotlib) in a host requirements file. Figures use fixture summaries until the main results exist. The reproduction example uses only redistributable data. fastBE and pearsim images stay local-only, so the example documents building them locally.
- **Out of scope:** manuscript text.
