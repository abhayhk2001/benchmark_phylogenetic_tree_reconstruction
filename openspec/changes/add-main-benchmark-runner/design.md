# Design

## Context

Panels are locked by `manifests/evaluation_panels.json`, and `evaluation_panels.runner_guard` refuses unlisted cases. Each runner's `run_case` takes a panel/job, a phase and `lock_panel`. `run_in_env.py` already enforces `--timeout`, `--cpus` and `--memory` and records peak RSS and `emulated`. Seed bundles are defined per tool panel (bundle-1 in qualification, and pilot bundles).

## Goals / Non-Goals

**Goals:**

- No main run without both locks.
- Every planned job is accounted for.
- Settings provenance is traceable to pilot evidence.

**Non-Goals:**

- Selecting setting values.
- Scheduling across machines; the orchestrator is single-host.

## Decisions

### D1. Two locks

A main-phase job starts only if the case is in the named locked panel **and** `main_settings.json` is frozen with a matching hash. Either refusal happens before any execution record is created, which is the existing runner contract.

### D2. Settings provenance

Every numeric setting carries a `source` that points to a pilot report section. `check` fails on a missing source. While unfrozen, the manifest may hold `null` values. Tests use a separate fixture manifest, so the real one is never frozen by tests.

### D3. Seeds

Bundles 1–5 come from the existing per-tool seed derivation. They are applied only on original inputs. Replicates use `count_bootstrap.tool_seed`. Deterministic configurations run one bundle.

### D4. Orchestrator

`benchmark.py plan --panel P --phase main` writes `runs/main/<plan-hash>/plan.jsonl`. `run` executes it with a `--workers` bound, reusing verified completed jobs as the existing runners do. `status` prints planned, completed, validated and failed counts by failure class.

## Risks / Trade-offs

- Long jobs (up to 48 h) make reruns costly. Reuse depends on verified input and settings hashes, so an interrupted plan resumes safely. Partial run directories are moved aside, never deleted, matching the existing practice.
