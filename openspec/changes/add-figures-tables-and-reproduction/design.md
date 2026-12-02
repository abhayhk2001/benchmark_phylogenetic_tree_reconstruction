# Design

## Context

Scored outputs come from `evaluate.py`, plus `agreement.py`, `secondary_metrics.py`, `execution_summary.py` and the subset stability tables from the other changes. Tool versions live in `envs/pins.json`, and dataset roles live in `manifests/sources.json` and the inventories.

## Goals / Non-Goals

**Goals:**

- Figures are pure functions of summary files.
- Rerunning gives byte-stable SVG/PDF output, using a fixed backend, fonts and metadata dates.
- No restricted data leaks into release outputs.

**Non-Goals:**

- Interactive dashboards.
- Composite rankings (§18).

## Decisions

### D1. Inputs

Each figure declares its input summary schema. A missing input gives a clear refusal, not an empty plot. Fixtures under `tests/fixtures/figures/` exercise every figure before the real results exist.

### D2. Determinism

The setup is matplotlib with the Agg backend, `svg.hashsalt` set, `metadata={'Date': None}` and bundled DejaVu fonts. Tests compare SVG hashes on fixtures.

### D3. Uncertainty display

Every rate is drawn with its tumour-bootstrap interval and an annotation for the number of contributing tumours. Real-data support plots are titled "reference agreement" or "stability", never "calibration" (§13.4).

### D4. Reproduction example

The case choice is one archived CONIPHER_No-Noise tumour and HGSOC p2 WGS, both CC BY 4.0. `run.sh` calls the same CLIs as the main workflow with an example settings fixture. The expected checksums cover canonical inputs, deterministic tool outputs (fastBE, CONIPHER) and the scored JSON. Stochastic tools are checked for completion only.

## Risks / Trade-offs

- Emulated execution on Apple Silicon makes the example slow. Its README states the expected runtime and that timings are not benchmark evidence.
