# Tasks

## 1. Execution Foundation

- [x] 1.1 Add `scripts/preflight.sh` (runtime, architecture/emulation, writable storage, manifest-derived free disk, memory) and verify it passes on this host with an emulation warning and fails with actionable messages when given an impossible disk requirement
- [x] 1.2 Add `envs/pins.json`, `scripts/pins.py`, `scripts/fetch_sources.sh`, `scripts/lock_python.sh`, `scripts/lock_conda.sh`, `scripts/build_images.sh`, and verify `fetch_sources.sh` checks out every source at its pinned commit
- [x] 1.3 Build the `inspect` image and verify `envs/inspect/example.sh` reads TSV, JSON, FST, and RDS fixtures with matching contents
- [x] 1.4 Add `scripts/run_in_env.py` and verify a trivial wrapped command writes `execution.json` with peak RSS, thread settings, the emulation flag, and unchanged input checksums

## 2. Reconstruction Algorithms

- [x] 2.1 Build `pairtree` and verify `envs/pairtree/example.sh` (example data, `--parallel 1`, `--tree-chains 1`, `--seed 1`) writes the native results `.npz` and an execution record
- [x] 2.2 Build `conipher` and verify `envs/conipher/example.sh` runs `conipher_treebuilding` on the packaged clustered toy input and writes `CRUKTOY001.tree.RDS` (bioconda env resolves to R 4.0.2, not the README's 4.1.3; recorded)
- [x] 2.3 Build `phyclone` and verify `envs/phyclone/example.sh` (`run` with seed and one chain, then `map`, `consensus`, `topology-report`) writes the trace, MAP, consensus, and topology outputs
- [x] 2.4 Build `fastbe` (local-only label) and verify `envs/fastbe/example.sh` runs `search` on `sim_obs_frequency_matrix.txt` with root column 0 and writes the tree and JSON metadata
- [x] 2.5 Build `orchard` and verify `envs/orchard/example.sh` (`-n 1 -i 1 -k 1 --seed 123`) writes the results `.npz`, and that the best tree is identified by maximum log-likelihood

## 3. Supporting Software

- [x] 3.1 Build `pyclone-vi` and verify `envs/pyclone-vi/example.sh` fits the supplied TRACERx example and writes the results file. Verify `envs/pairtree/example_clustervars.sh` clusters the Pairtree example
- [x] 3.2 Build `pearsim` (local-only) and `tracerx-sim`. Verify `envs/pearsim/example.sh` simulates a small seeded case (`G=3`; upstream fails for `G=0` and `--write-numpy`, recorded as known issues), that Pairtree experiment inputs are present, and that `envs/tracerx-sim/example.sh` produces identical output for two runs with the same seed

## 4. Acquisition Tooling

- [x] 4.1 Generate `manifests/sources.json` from the Zenodo API with all selected D1/D2/D3 assets and the excluded TSSB archives. Verify every entry has the required fields with `scripts/check_manifest.py`
- [x] 4.2 Implement `scripts/acquire.py` and verify `python3 -I -m unittest discover -s tests` covers download, rerun reuse, interrupted-download resume, checksum rejection, corrupt-file replacement, excluded assets, and unsafe tar/zip rejection

## 5. Collections

- [x] 5.1 Acquire D1 and verify all five archives and the README pass MD5 checks. Verify `reports/inventory_D1.tsv` attributes cases to families/strata with separate truth, input, and archived-output roles
- [x] 5.2 Acquire D2 and verify `reports/inventory_D2.tsv` shows patients 2, 3, and 9 with WGS and WGS+targeted configurations, study clusters, and references
- [x] 5.3 Acquire D3 and verify every file passes its MD5 check, opens in the `inspect` image, and exposes patient/sample identifiers; inventory rows are flagged academic-use only

## 6. Readiness and Hand-off

- [x] 6.1 Run `scripts/d3_audit.R` and verify `reports/d3_eligibility.{md,json}` give an include/exclude decision with evidence for every criterion, and the §7.6 contingency status
- [x] 6.2 Re-run all examples and acquisition (all reused), write `reports/foundation_status.md` (versions, emulated resource measurements, dataset status, blockers), and verify `openspec validate prepare-benchmark-environments-and-data --strict` passes
