# Design

## Context

What exists:

- `count_bootstrap.drive(cases, replicates, resamplers, methods, *, runners, phase, mode, panel, rho_records, prepare)` writes each replicate. It also exports it through `export_replicate` and calls `runners[method](**job, replicate_root=...)`. Every planned outcome is accounted for, and exceptions become `run_failed`.
- `consensus.select_consensus(method, metadata, observations, representative, native, replicates, *, clusters, excluded, run_id, mode, output_dir)` expects `replicates` as a list of trees or `None`.
- Each runner has `run_case(panel, job|entry, ..., phase, lock_panel)`, which writes `runs/<run-id>/` and an extraction stage producing the representative and native-support pair tables.

## Goals / Non-Goals

**Goals:**

- Run one replicate per tool with no change to adapter or estimator behaviour.
- Account for every planned outcome on disk.
- Make the smoke run reproducible from one command.

**Non-Goals:**

- New settings.
- Production runs.
- Any accuracy computation. The smoke run publishes counts only.

## Decisions

### D1. Bindings reuse `run_case`; replicates only redirect inputs

Each binding builds the same job dictionary the validation phase uses. It adds a `replicate_root` so the adapter export and the input-hash check read `<replicate_root>/data/...` instead of the repository data. Run identifiers append `-rep<resampler>-b<index>`, so replicate runs never collide with existing runs. The tool seed is `count_bootstrap.tool_seed(case_id, b)` (one seed per replicate, §11.3).

### D2. Settings variant in smoke

Smoke uses each tool's qualification `validation_variant` at the harmonized 900 s / 300 s caps. Main-phase `run` reads the frozen settings manifest of `add-main-benchmark-runner` and refuses if it is absent or not frozen.

### D3. Ledger

The ledger file is `runs/count-bootstrap/<phase>/<invocation-hash>/outcomes.jsonl`. It holds one line per planned outcome, with the replicate hashes, run id, status and failure class. The invocation hash covers the cases, B, resamplers, methods, mode and the settings hash. A rerun with the same hash reuses completed outcomes after their input hashes are verified. Existing runs are never deleted, as with the current runners.

### D4. Collector

For each (method, case, mode, resampler), the collector loads the representative tree from each replicate run's extraction output in replicate-index order. A missing or failed extraction becomes `None`. Native candidates and the original-input representative come from the case's original-input run named in the ledger header. A case without a validated original-input run is recorded as `not_selectable`; it is not skipped silently.

## Risks / Trade-offs

- Emulated smoke at B = 3 for 1 case × 2 resamplers × 5 tools is 30 runs. The slowest is PhyClone at up to 900 s each, so the worst case is about 2–3 h. This is acceptable for a smoke run.
- Adding `replicate_root` touches all five runners. The unit tests assert that the default path is byte-identical to the current behaviour.
