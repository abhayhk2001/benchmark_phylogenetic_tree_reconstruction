# Proposal

## Why

`add-count-bootstrap-resampler` and `add-resampling-support-and-consensus-selection` built the library functions. Nothing calls them yet:

- `count_bootstrap.drive()` needs caller-supplied `runners`. No module binds it to the five `run_<tool>.py` scripts, and the CLI offers only `rho-report`.
- `consensus.select_consensus()` has no CLI. Nothing collects the per-replicate representative trees from run outputs.

As a result, the emulated smoke tasks of both changes (their task 5.1) cannot run, although neither needs the native host. RQ3 (§11–12) depends on this wiring.

## What Changes

- **Runner bindings.** One function per tool runs a single replicate through that tool's existing `run_case` path. It uses the replicate root, the replicate's shared tool seed and a declared settings variant, and returns the run directory plus the extracted representative tree.
- **`count_bootstrap.py smoke` and `count_bootstrap.py run`.**
  - `smoke` runs in a non-main phase on archived qualification cases, at the 900 s / 300 s caps.
  - `run` is the main phase on the locked `uncertainty` panel and refuses unless a settings manifest is frozen (see `add-main-benchmark-runner`).
  - Both write one outcome ledger per invocation, with every case × replicate × resampler × method accounted for.
- **Replicate-output collector.** Reads the ledger and loads each method's replicate representative tree. A failed replicate becomes `None`, which `consensus.Support` already counts as `run_failed` mass. It also loads the original-input representative and native candidates from the existing original-input runs.
- **`consensus.py select`.** Runs `select_consensus` per method and case, writing `resampling_support_pairs.tsv.gz`, `consensus_pairs.tsv.gz` and `selection.json` under an ignored root.
- **Emulated smoke runs.** These close task 5.1 of both upstream changes.

## Capabilities

### New Capabilities

- `benchmark-replicate-execution`: binding of count replicates to the five runners, outcome ledgers, and collection of replicate outputs into consensus selection.

### Modified Capabilities

None. The upstream changes are still active; their task 5.1 is ticked by this change's evidence.

## Impact

- **Code:**
  - `scripts/count_bootstrap.py` gains `smoke` and `run` actions.
  - New `scripts/replicate_runners.py` holds the tool bindings and collector.
  - `scripts/consensus.py` gains a CLI.
  - The runners gain a `replicate_root` parameter that only redirects input paths, with no other behaviour change.
- **Data:** replicates, runs and selections stay under ignored `data/` and `runs/`.
- **Dependencies:** production use (`run`) needs the locked uncertainty panel and the settings freeze.
- **Out of scope:** choosing B, the beta-binomial scope and native-host production runs.
