# Spec Delta

## Purpose

Recommended-workflow, correction-input and search-effort experiments (protocol §9.4.3, §16, §17.2).

## ADDED Requirements

### Requirement: Recommended-workflow mode
A `recommended-workflow` preprocessing mode SHALL run each method's documented default preprocessing as pinned in the robustness plan. Its results SHALL be reported separately from common-preprocessing results.

#### Scenario: Separate reporting
- **WHEN** results are aggregated
- **THEN** `recommended-workflow` outcomes never pool with `estimated-pyclone-vi` outcomes

### Requirement: Purity and copy-number perturbation
A perturbation stratum SHALL alter only purity or CN inputs at the levels in the locked robustness plan, with seeds from the `robustness-perturb` namespace. Counts and truth SHALL be unchanged.

#### Scenario: Determinism
- **WHEN** a perturbed case is regenerated with the same seed
- **THEN** it is byte-identical and its counts equal the parent's

### Requirement: Search-effort and budget comparison
Each stochastic method SHALL run at the prespecified effort multiples and resource budgets on the locked subset. Quality and cost SHALL be reported per level. The resource-budget comparison SHALL be reported separately from the adequate-inference comparison.

#### Scenario: Persisting uncertainty
- **WHEN** a pair is unstable at 1× and 16× effort
- **THEN** it is reported as uncertainty that persists after increased search
