# Spec Delta

## Purpose

Cross-method agreement over mutation-pair relationships (protocol §12.4, RQ4).

## ADDED Requirements

### Requirement: One vote per method
Each method SHALL contribute at most one vote per eligible pair: its winning biological state. A pair with unresolved mass ≥ 0.5, or with no winner, SHALL cast no vote. Pooling returned trees across methods SHALL NOT be used.

#### Scenario: Unresolved row
- **WHEN** a method's row has `unresolved = 0.6`
- **THEN** that method casts no vote for the pair and the pair's `methods_resolved` excludes it

### Requirement: Agreement classes
Each pair SHALL be classed as `all_five`, `four_of_five`, `discordant` or `insufficient_votes` following design D1. Vote counts for each state SHALL be recorded.

#### Scenario: Four agree
- **WHEN** four methods vote `a_ancestor_b` and one votes `same_clone`
- **THEN** the class is `four_of_five`

### Requirement: Stable-and-agreed set
A pair SHALL be in the stable-and-agreed set when its class is `all_five` or `four_of_five` and every agreeing method's resampling support for the agreed state is ≥ τ, where τ is read from the locked analysis plan.

#### Scenario: Missing threshold
- **WHEN** the analysis plan has no τ
- **THEN** the stable-and-agreed computation refuses to run

### Requirement: Equal-method stability summary
The optional aggregate SHALL average the five methods' support vectors with weight 1/5 each and SHALL be labelled `equal_method_stability`.

#### Scenario: Ensemble size does not matter
- **WHEN** one method returns 1,000 candidate trees and another returns one
- **THEN** both contribute weight 1/5

### Requirement: Shared-error analysis
On D1, for pairs whose agreed state differs from truth, the analysis SHALL report per tumour how many methods share the error, by generator family and stratum, aggregated over tumours.

#### Scenario: Shared error
- **WHEN** four methods agree on `separate_branches` and the truth is `a_ancestor_b`
- **THEN** the pair counts as a four-method shared error for that tumour
