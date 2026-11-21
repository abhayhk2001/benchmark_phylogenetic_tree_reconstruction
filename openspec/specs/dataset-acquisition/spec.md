# dataset-acquisition Specification

## Purpose

Acquires the benchmark's selected source datasets in a verified, repeatable way, records their provenance, roles and usage conditions, and reports whether each collection is eligible for the locked benchmark.

## Requirements

### Requirement: Source manifest
The system SHALL maintain a manifest listing every selected and excluded dataset asset. Each entry records collection, role, source record and concept identifiers, URL, filename, expected size, publisher checksum, local path, licence, and usage conditions.

#### Scenario: Complete entries
- **WHEN** the manifest is validated
- **THEN** every planned D1, D2, and D3 asset and every excluded asset has all required fields

### Requirement: Verified downloads
Acquisition SHALL verify each downloaded file against the manifest's size and publisher checksum, record a locally computed SHA-256, and reject files that fail verification.

#### Scenario: Corrupt download rejected
- **WHEN** a downloaded file's checksum does not match the manifest
- **THEN** the file is discarded, never promoted to its final path, and the asset is reported as failed

#### Scenario: Corrupt local file replaced
- **WHEN** an existing local file no longer matches its checksum
- **THEN** it is rejected and re-acquired

### Requirement: Repeatable and resumable acquisition
Re-running acquisition SHALL reuse already-verified files without re-downloading them, and SHALL resume interrupted downloads where the server supports byte ranges. Retries SHALL be bounded.

#### Scenario: Rerun reuses verified files
- **WHEN** acquisition is run again after a successful run
- **THEN** no file is downloaded again and every asset is reported as reused

#### Scenario: Interrupted download
- **WHEN** a transfer is interrupted part-way
- **THEN** the next attempt continues from the received bytes and the completed file verifies

### Requirement: Safe extraction
Archive extraction SHALL write only inside the asset's extraction directory, and source archives SHALL remain unchanged.

#### Scenario: Unsafe archive rejected
- **WHEN** an archive contains an absolute path, a `..` traversal, a device file, or a link pointing outside the target
- **THEN** extraction fails and nothing is written outside the target directory

### Requirement: Excluded datasets recorded
Assets the protocol excludes SHALL appear in the manifest and inventory as excluded and SHALL NOT be downloaded.

#### Scenario: TSSB archives skipped
- **WHEN** acquisition runs over all collections
- **THEN** `TSSB_High.tar.gz` and `TSSB_Low.tar.gz` are listed as excluded and no request is made for them

### Requirement: Role-separated inventories
Collection inventories SHALL assign every acquired file an explicit role, distinguishing observations or program inputs, simulated truth, real-data references, archived study clusters, and archived algorithm outputs.

#### Scenario: D1 inventory
- **WHEN** the D1 inventory is generated
- **THEN** each case is attributed to its family or stratum (Pearsim/Pairtree, CONIPHER clean, CONIPHER noise, copy-number error, mutation loss), and its truth files are listed separately from its inputs and archived outputs

#### Scenario: HGSOC patient structure
- **WHEN** the D2 inventory is generated
- **THEN** six assay configurations map to patients 2, 3, and 9, each with whole-genome and targeted-sequencing configurations, and the archived study clusters and reference files are identified

### Requirement: Usage restrictions enforced
Datasets with restricted usage SHALL be flagged in the inventory with their usage conditions and stored only under paths excluded from version control.

#### Scenario: TRACERx421 restriction
- **WHEN** D3 files are acquired
- **THEN** they are stored under the git-ignored data directory and the inventory marks them academic-use only and not redistributable

### Requirement: D3 eligibility decision
The system SHALL produce a D3 eligibility report covering read counts, purity, allele-specific copy number, identifier joins, missing-versus-zero observations, eligible biopsy counts per patient, and independence from tree-corrected values. The report ends in an explicit include or exclude decision.

#### Scenario: Required evidence absent
- **WHEN** region-level counts or another required field is absent
- **THEN** D3 is marked ineligible and the report records activation of the protocol §7.6 D1/D2 contingency

#### Scenario: Required evidence present
- **WHEN** all required fields are present and joinable
- **THEN** D3 is marked eligible and the report lists the number of patients with at least four eligible regions
