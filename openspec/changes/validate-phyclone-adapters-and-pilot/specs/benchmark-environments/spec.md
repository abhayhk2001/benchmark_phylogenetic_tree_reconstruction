# Spec Delta

## MODIFIED Requirements

### Requirement: Controlled execution record
Every wrapped execution, whether an official example or a benchmark run, SHALL run with declared CPU and memory limits and single-threaded numerical libraries, mount inputs read-only, and write an execution record. An execution MAY declare a wall-clock safety limit; exceeding it SHALL terminate the container and be recorded as a timeout.

#### Scenario: Execution record contents
- **WHEN** a wrapped execution finishes
- **THEN** the record includes image identity, tool commit, command, seed, tool settings, thread environment, limits, host and container architecture, an emulation flag, start and end times, exit status, elapsed time, peak resident memory, and produced artifacts

#### Scenario: Inputs preserved
- **WHEN** a wrapped execution finishes
- **THEN** input checksums taken before and after the run are recorded and equal

#### Scenario: Safety limit exceeded
- **WHEN** an execution runs longer than its declared safety limit
- **THEN** the container is stopped and removed, and the record shows the exit reason `timeout`, the limit, elapsed time, and any partial artifacts

#### Scenario: Multi-process allocation recorded
- **WHEN** an execution runs several chains or processes
- **THEN** the declared CPU allocation is recorded with the settings so CPU effort can be compared across runs
