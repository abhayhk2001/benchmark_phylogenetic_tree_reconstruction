# Proposal

## Why

Every `run_<tool>.py main --panel <name>` call passes the panel lock in `evaluation_panels.runner_main` and then stops: "main-benchmark settings are not frozen, so no run starts". No code path runs a locked panel case with frozen settings. There is also no settings manifest to freeze.

Protocol §11.3 asks for five seed bundles on original inputs for stochastic methods. Only bundle 1 is used outside the pilots. §17.1 asks for per-job safety limits, recorded thread counts and CPU-hours, and preserved convergence output. §22 calls for one benchmark runner.

The values in the settings freeze depend on the native pilots. The code that reads, verifies and applies them does not, so it can be built now.

## What Changes

- **New `manifests/main_settings.json` and `scripts/main_settings.py`.**
  - Per-tool settings: chains, iterations, threads, `-k`, `-n` and `-i`, and the other tool-specific settings.
  - Seed bundles 1–5, the per-job wall-clock safety limit (initially 48 h), memory limits, B and the beta-binomial scope.
  - A `frozen` flag with a date and a citation to the pilot report each value comes from.
  - `check` verifies the schema and the citations. `freeze` sets the flag and locks the hash.
- **The main phase in all five runners.** Replaces the `runner_main` stub with:
  - panel lock, then settings lock;
  - for each (case, mode, seed bundle), one execution through the existing `run_case` path using the frozen settings;
  - seed repetition skipped for deterministic configurations (§11.3).
- **New `scripts/benchmark.py`, a single orchestrator.**
  - `plan` lists every planned job for a panel and phase, with counts.
  - `run` executes the jobs with bounded parallelism over independent cases.
  - `status` gives outcome accounting against the plan.
  - Failed runs are retained and never retried silently.
  - It covers the original-input main runs. Replicate and subset runs delegate to `count_bootstrap.py run` and the subset runner.
- **Convergence capture.** Native traces and diagnostics (PhyClone trace, Pairtree and Orchard sample counts and log-likelihoods) are preserved with each main run.

## Capabilities

### New Capabilities

- `benchmark-main-execution`: the settings manifest and freeze, main-phase runner execution, and the orchestrator.

### Modified Capabilities

None.

## Impact

- **Code:** new `scripts/main_settings.py` and `scripts/benchmark.py`; the five runners; `scripts/evaluation_panels.py` (`runner_main`).
- **Manifests:** `manifests/main_settings.json` (unfrozen template until the pilots).
- **Dependencies:**
  - Freezing needs all five native pilot reports.
  - Panels need the grid generation.
  - Code and tests can be completed with an unfrozen template and a test-only frozen fixture.
- **Out of scope:** choosing any setting value.
