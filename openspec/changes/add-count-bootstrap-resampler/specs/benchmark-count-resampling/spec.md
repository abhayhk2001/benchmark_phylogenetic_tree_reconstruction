# Spec Delta

## Purpose

Produces paired, seeded, method-independent sequencing-count replicates for the common uncertainty experiment (protocol §11.1), with a smoothed binomial baseline and a beta-binomial sensitivity analysis.

## ADDED Requirements

### Requirement: Smoothed binomial baseline
The baseline resampler SHALL draw, for every measured observation with depth `d > 0` and alternate count `a`, `a* ~ Binomial(d, (a + 0.5)/(d + 1))` and set `ref* = d − a*`. The smoothing probability SHALL be fixed per observation and not itself drawn.

#### Scenario: Zero alternate reads
- **WHEN** an observation has `a = 0` and `d = 100`
- **THEN** replicates draw from `Binomial(100, 0.5/101)`, so a non-zero `a*` is possible

#### Scenario: All reads alternate
- **WHEN** an observation has `a = d`
- **THEN** replicates draw from `Binomial(d, (d + 0.5)/(d + 1))`, so `a* < d` is possible

### Requirement: Fixed non-count evidence
A replicate SHALL copy depth, purity, allele-specific and normal CN, observation status and canonical exclusions unchanged from the original case. Missing and zero-depth observations SHALL NOT be resampled.

#### Scenario: Missing sample
- **WHEN** an observation has `status = missing`
- **THEN** it is `missing` with identical fields in every replicate

### Requirement: Beta-binomial dispersion estimation
The sensitivity resampler SHALL draw `a* ~ BetaBinomial(d, (a + 0.5)/(d + 1), ρ)`. ρ is estimated once per case by maximum likelihood over the case's original-input partition for the run's preprocessing mode, with cluster-sample means `ω_i·φ_ks`. Cluster-sample pairs with fewer than 3 eligible mutations SHALL be dropped. ρ SHALL be clamped to [1e-4, 0.1]. With fewer than 5 informative cluster-sample pairs, ρ SHALL be the collection median, or 1e-4 if none exists. The source SHALL be recorded. Simulated truth SHALL NOT be read.

#### Scenario: Recovery on synthetic counts
- **WHEN** counts are generated from a known beta-binomial with ρ = 0.02 over a fixture partition
- **THEN** the estimate is within the declared tolerance of 0.02 and `rho_source = case`

#### Scenario: Too few informative clusters
- **WHEN** a case has fewer than 5 cluster-sample pairs with at least 3 eligible mutations
- **THEN** ρ equals its collection median and `rho_source = collection_median`

#### Scenario: Truth isolation
- **WHEN** the estimator runs under the leakage test
- **THEN** it opens no truth or reference path

### Requirement: Paired seeded replicates
Each replicate SHALL be written once as a canonical case. Its provenance SHALL record the base case hash, resampler identifier, ρ and its source, replicate index and seed. The seed SHALL derive deterministically from (resampler, case, replicate index) in the `count-bootstrap` namespace. Every method SHALL read the same replicate bytes. The declared preprocessing policy SHALL be re-run on each replicate.

#### Scenario: Determinism
- **WHEN** a replicate is generated twice with the same resampler, case and index
- **THEN** the bytes are identical, and a different index changes the counts

#### Scenario: Pairing
- **WHEN** two methods run replicate b of a case
- **THEN** both exports trace to the same replicate hash

### Requirement: Replicate execution accounting
The driver SHALL run main-benchmark replicates only for cases in the locked uncertainty panel. It SHALL use one tool seed per replicate, shared across stochastic methods. Every planned case × replicate × method outcome SHALL be retained, and failures SHALL be recorded as `run_failed`.

#### Scenario: Unlisted case
- **WHEN** the driver is asked to run replicates for a case absent from the uncertainty panel
- **THEN** it refuses before writing any replicate
