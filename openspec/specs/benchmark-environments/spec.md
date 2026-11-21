# benchmark-environments Specification

## Purpose

Provides reproducible, isolated software environments for the five tumour phylogeny reconstruction algorithms and their supporting preprocessing, inspection, and simulation tools, with controlled and recorded execution.

## Requirements

### Requirement: Host preflight
The system SHALL provide a preflight check that validates the container runtime, execution architecture, writable data and output storage, free disk relative to the dataset manifest, and available memory before environments or datasets are used.

#### Scenario: Runtime unavailable
- **WHEN** preflight runs and the container daemon is not reachable
- **THEN** it exits non-zero and states how to start or install the runtime

#### Scenario: Insufficient disk
- **WHEN** free disk is below the manifest-derived requirement
- **THEN** preflight exits non-zero and states the required and available space

#### Scenario: Emulated architecture
- **WHEN** the host executes `linux/amd64` images through emulation
- **THEN** preflight passes with a warning that the host is for development only and timings must not size the benchmark

### Requirement: Isolated pinned algorithm environments
Each of Pairtree, CONIPHER, PhyClone, fastBE, and Orchard SHALL have its own container image built from a digest-pinned base image and a source commit recorded in a single pins file. The full installed package set SHALL be exported alongside the image definition.

#### Scenario: Rebuild from pins
- **WHEN** an image is built
- **THEN** its source commit comes from the pins file, its labels record that commit, and the installed packages are exported to the environment's lock directory

#### Scenario: Dependency isolation
- **WHEN** two tools require conflicting dependency versions
- **THEN** each runs in its own image without sharing an interpreter or package set

### Requirement: Official example validation
Each algorithm environment SHALL run its official example with explicit seed and parallelism settings and produce the tool's documented native artifacts.

#### Scenario: Example produces native artifacts
- **WHEN** an algorithm's documented example command runs through the run wrapper
- **THEN** it exits successfully and the expected native outputs exist (Pairtree results archive; CONIPHER tree RDS; PhyClone trace, MAP, consensus, and topology report; fastBE tree and metadata; Orchard results archive)

### Requirement: Controlled execution record
Every example execution SHALL run with declared CPU and memory limits and single-threaded numerical libraries, mount inputs read-only, and write an execution record.

#### Scenario: Execution record contents
- **WHEN** a wrapped execution finishes
- **THEN** the record includes image identity, tool commit, command, seed, tool settings, thread environment, limits, host and container architecture, an emulation flag, start and end times, exit status, elapsed time, peak resident memory, and produced artifacts

#### Scenario: Inputs preserved
- **WHEN** a wrapped execution finishes
- **THEN** input checksums taken before and after the run are recorded and equal

### Requirement: Supporting software environments
The system SHALL provide checked environments for data inspection (reading TSV, JSON, FST, and RDS), preprocessing (PyClone-VI and Pairtree `clustervars`), and simulation (Pearsim with Pairtree experiment resources, and the TRACERx simulation tool through a seeded non-interactive entry point).

#### Scenario: Inspection fixtures
- **WHEN** the inspection environment reads small TSV, JSON, FST, and RDS fixtures
- **THEN** each file is read and its contents match the fixture

#### Scenario: Supplied minimal examples
- **WHEN** each supporting tool's minimal example runs through the run wrapper
- **THEN** it exits successfully and writes its documented outputs

#### Scenario: Seeded simulation is reproducible
- **WHEN** the TRACERx simulation entry point runs twice with the same seed
- **THEN** both runs produce identical outputs

### Requirement: Licence-restricted software stays local
Images containing software without a confirmed licence SHALL be labelled as not redistributable and SHALL NOT be pushed to a registry or distributed.

#### Scenario: Unconfirmed licence
- **WHEN** an image containing fastBE or pearsim is built
- **THEN** it carries a not-redistributable label and the build output states that it is local-only
