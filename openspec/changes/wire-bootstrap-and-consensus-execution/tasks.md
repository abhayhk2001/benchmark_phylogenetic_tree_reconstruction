# Tasks

Groups 1–3 run on this host. Task 4.1 is the emulated smoke run and also closes task 5.1 of `add-count-bootstrap-resampler` and of `add-resampling-support-and-consensus-selection`. Each task has one deliverable and one verification.

## 1. Runner Bindings

- [x] 1.1 Add an optional `replicate_root` to the five runners' input resolution. Verify with one test per runner that the default path produces a byte-identical job, run id and input hash list.
- [x] 1.2 Implement `scripts/replicate_runners.py` with one binding per tool (design D1). Verify with a stubbed `execute` that every hashed input lies under the replicate root and that the tool seed equals `count_bootstrap.tool_seed`.

## 2. Driver CLI and Ledger

- [x] 2.1 Add `count_bootstrap.py smoke` (non-main phase, qualification variant, 900 s / 300 s caps). Verify with a fixture that the ledger has cases × B × resamplers × methods records.
- [x] 2.2 Add `count_bootstrap.py run` with the main-phase gating requirement. Verify that it refuses an unlisted case and a missing or unfrozen settings manifest before writing any replicate.
- [x] 2.3 Implement ledger reuse (design D3). Verify that a rerun reuses completed outcomes and that a changed input hash forces a rerun without deleting the old run.

## 3. Collector and Consensus CLI

- [x] 3.1 Implement the collector (design D4). Verify on fixture ledgers that failed replicates become `None` in index order and that a missing original-input run gives `not_selectable`.
- [x] 3.2 Add `consensus.py select`. Verify that its output tables pass `evaluate.score_pairs` key checks against the case reference universe.

## 4. Smoke and Integration

- [x] 4.1 Emulated smoke: 1 archived qualification case × B = 3 × both resamplers × 5 tools, then `consensus.py select`. Verify that 30 outcomes are accounted for, every method has a selection record, and nothing reports accuracy. Then tick task 5.1 in both upstream changes.
- [x] 4.2 Run the full test suite, all panel checks and `openspec validate wire-bootstrap-and-consensus-execution --strict`. Update `README.md` with the smoke and select commands. Verify that every listed command runs as written.
  - Verified 2026-12-04: 418 tests ran with one skip for the pending D1 generation report. The qualification, amendment, v2 input-policy and grid declaration checks passed. The evaluation panel check confirmed the pending production lock. The documented smoke and select commands verified 30 outcomes and produced 10 selections, and all three resampling OpenSpec changes passed strict validation.
