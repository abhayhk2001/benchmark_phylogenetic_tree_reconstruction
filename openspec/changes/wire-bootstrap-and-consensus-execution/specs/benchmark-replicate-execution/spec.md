# Spec Delta

## Purpose

Connects count replicates to the five reconstruction runners and to consensus selection (protocol §11.1–§12.3).

## ADDED Requirements

### Requirement: Replicate runner bindings
Each of the five methods SHALL have a binding that runs one replicate through the method's existing `run_case` path. The binding SHALL read inputs only from the replicate root, use the replicate's shared tool seed, and return the run directory and the representative-tree extraction status. Without a replicate root, runner behaviour SHALL be unchanged.

#### Scenario: Default path unchanged
- **WHEN** a runner is called without a replicate root
- **THEN** its inputs, run identifier and execution record match those produced before this change

#### Scenario: Replicate isolation
- **WHEN** a binding runs replicate b of a case
- **THEN** every input it hashes lies under that replicate's root

### Requirement: Outcome ledger
Every `count_bootstrap.py smoke` or `run` invocation SHALL write a ledger with exactly one record per planned case × replicate × resampler × method. Each record SHALL contain a status and, if failed, a failure class. A rerun with an identical invocation hash SHALL reuse verified completed outcomes and SHALL NOT delete existing runs.

#### Scenario: Forced failure
- **WHEN** one tool binding raises during a replicate
- **THEN** the ledger records that outcome as `run_failed` and all other planned outcomes are still present

### Requirement: Main-phase gating
`count_bootstrap.py run` SHALL refuse to start unless every case is in the locked `uncertainty` panel and a frozen settings manifest exists.

#### Scenario: Settings not frozen
- **WHEN** `run` is invoked before the settings manifest is frozen
- **THEN** it exits non-zero before writing any replicate

### Requirement: Consensus collection and selection
`consensus.py select` SHALL build each method's replicate list from the ledger in index order, with `None` for failed replicates. It SHALL run `select_consensus` and write the support table, the consensus pair table and `selection.json`. A case lacking a validated original-input run SHALL be recorded as `not_selectable`.

#### Scenario: Smoke selection
- **WHEN** selection runs on the emulated smoke ledger
- **THEN** each of the five methods has a selection record or a `not_selectable` record, and no accuracy is written
