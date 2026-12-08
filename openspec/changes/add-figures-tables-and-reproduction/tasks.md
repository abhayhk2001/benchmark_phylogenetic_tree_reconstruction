# Tasks

Groups 1–3 run on this host with fixture summaries. Task 4.1 needs the main results. Each task has one deliverable and one verification.

## 1. Setup

- [x] 1.1 Pin matplotlib in a host requirements file and add fixture summaries under `tests/fixtures/figures/`. Verify that the fixtures validate against each declared summary schema.

## 2. Figures and Tables

- [x] 2.1 Implement Figures 1–8 in `scripts/figures.py` (designs D1–D3). Verify byte-stable SVG output per figure on fixtures and refusal on missing input.
- [x] 2.2 Implement Tables 1–4 in `scripts/tables.py`. Verify that Table 1 matches `envs/pins.json` and that Table 4 counts match the execution summary fixture.
- [x] 2.3 Add the restricted-data release guard. Verify that it fails on an injected D3 row and passes on fixtures.

## 3. Reproduction

- [ ] 3.1 Build `examples/reproduce_small/` with `run.sh`, a README and expected checksums (design D4). Verify an end-to-end emulated run.
  - Progress 2026-12-04: the example now reads replicate outcomes through the shared ledger validator. Both original-input cases scored all five methods and matched all 11 expected checksums. D1 validated all 15 replicates. D2 replicate verification is in progress.
- [x] 3.2 Write `manifests/release_index.json` listing every data, software, seed and subset manifest with hashes. Verify that each listed hash matches its file.

## 4. Final (gated)

- [ ] 4.1 Generate the real figures and tables from the main results. Verify that every figure input traces to a locked panel and a frozen settings hash.
- [x] 4.2 Run the test suite and `openspec validate add-figures-tables-and-reproduction --strict`. Update `README.md`.
