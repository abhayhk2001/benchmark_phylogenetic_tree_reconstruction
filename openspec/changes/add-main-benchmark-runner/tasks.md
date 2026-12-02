# Tasks

Groups 1–3 run on this host with an unfrozen template and a test-only frozen fixture. Task 4.1 needs all five native pilots. Each task has one deliverable and one verification.

## 1. Settings Manifest

- [ ] 1.1 Implement the `main_settings.json` schema, an unfrozen template, and `main_settings.py check`. Verify that a missing citation, an unknown tool key and a hash mismatch are each rejected.
- [ ] 1.2 Implement `main_settings.py freeze`. Verify on a fixture that it sets the date and hash and that a later edit fails `check`.

## 2. Runners

- [ ] 2.1 Replace the `runner_main` stub with the double-lock main path in all five runners (design D1). Verify with one test per runner that an unfrozen manifest and an unlisted case each leave no execution record.
- [ ] 2.2 Apply seed bundles 1–5 to stochastic tools and one bundle to deterministic configurations (design D3). Verify the planned job counts per tool.
- [ ] 2.3 Preserve native convergence outputs with each main run. Verify on an emulated fixture run that the trace files are present and hashed.

## 3. Orchestrator

- [ ] 3.1 Implement `benchmark.py plan`, `run` and `status` (design D4). Verify with a fixture panel and stub runners that the plan count equals cases × modes × bundles × tools and that a forced failure is retained.
- [ ] 3.2 Implement interrupted-plan reuse. Verify that partial directories are moved aside and completed jobs are reused.

## 4. Freeze and Integration (gated)

- [ ] 4.1 Fill and freeze `main_settings.json` from the five native pilot reports. Verify that every value cites a report section.
- [ ] 4.2 Run the test suite and `openspec validate add-main-benchmark-runner --strict`. Update `README.md` and the protocol status line.
