# Tasks

## 1. Scope, Panel, and Execution Limit

- [x] 1.1 Update `../stage_1_benchmarking_protocol.md` so PhyClone is the only focal method (header, §1.4), with four comparators and equal scoring retained. Revise stratum rationales that cite both focal methods (§1.4 and the §§4–5.1 table rows) and replace pending-foundation statements with linked evidence. Verify by grep that no statement still names two focal methods and that the licence and pilot gates remain listed
- [x] 1.2 Write the prespecified panel manifest under `manifests/`. It covers D1 stratum labels (CONIPHER-noise as model-violation, with the inventory discrepancy noted), D2 patient/configuration nesting, the D3 selection rule, the hard-case rule (first K=30, S=10 case, first eight samples), sample subsets, five seed bundles, chain and iteration variants, budget, safety limit, and input hashes. Verify with a manifest check that every referenced case exists in the inventories and that its hashes match
- [x] 1.3 Add an optional `--timeout` to `scripts/run_in_env.py` that stops and removes the container and records `exit_reason: timeout`, the limit, elapsed time, and partial artifacts. Record CPU allocation for multi-chain runs. Verify with a sleeping-command test that times out, and confirm a rerun of the `inspect` example writes an unchanged record shape

## 2. Canonical Cases

- [x] 2.1 Implement and document the observation/metadata schema, validation, eligibility universe, field provenance, separate evaluation records, and the mutation-pair relationship table schema. Verify with unit tests for invalid counts, duplicate keys, fractional CN, ambiguous joins, missing-versus-zero, pair-table mass, coverage and unresolved reasons, and leakage, where perturbing evaluation fields leaves the PhyClone and clusterer exports byte-identical
- [x] 2.2 Load the selected D1 and D2 cases from the inventories. Verify the Pearsim ω assumption and the mapping, the stratum labels, the hard-case subset (clones excluding root, clones with zero prevalence in the subset), and all six HGSOC configurations nested in three patients
- [x] 2.3 Load D3 raw counts and SCNA in the `inspect` image, apply the manifest rule, and store the resolved tumour ID locally. Verify collision-free IDs, unique segment joins, supported CN, at least four eligible regions, repeatable selection, and that `reports/` receives only aggregates

## 3. Preprocessing and PhyClone Conversion

- [x] 3.1 Export PhyClone inputs and ID mappings. Cross-check one case per primary synthetic family and one HGSOC patient against archived `phyclone_outliers` inputs, derive the primary outlier/loss configuration and its `chrom`/`cellular_prevalence` sourcing, and freeze it in the manifest. Verify agreement or documented differences, and pre-run accounting of missing-sample and `major_cn == 0` mutations against the universe
- [x] 3.2 Run estimated PyClone-VI clustering, synthetic oracle and archived HGSOC study-cluster modes, and a small `clustervars` sensitivity check. Verify mode labels and hashes on every artifact, that only selected-biopsy observations reach the clusterer, and that oracle prevalence never reads true frequencies

## 4. PhyClone Execution and Summaries

- [x] 4.1 Add the PhyClone case runner (`run`, `map`, `consensus`, `topology-report`) using the wrapper. Validate native outputs, recorded settings, seed and chain provenance, input integrity, and failure classification on the validation panel, including the labelled naive FS-CRP check. Verify that every panel case has either validated artifacts or a classified retained failure
- [x] 4.2 Confirm the post-burn-in trace and topology semantics in the pinned source. Export MAP and consensus relationships and native support into the pair table. Verify on hand-checked fixtures: artificial root, relabelled nodes, all four states, `cluster_forced` pairs, clone `-1`, probability mass, denominators, and coverage

## 5. Pilot and Hand-off

- [ ] 5.1 On native x86-64 Linux (`emulated: false`), run the representative and hard cases with the declared seed, chain, and iteration variants. Record runtime, CPU effort, peak RSS, failures, MAP and relationship variation (cluster-forced and inferred separately), and convergence diagnostics, and recommend PhyClone settings. Leave this task unchecked if only emulated evidence exists

  Run the native pilot with `--input-policy v2` after the input-policy panel is built and verified.
- [x] 5.2 Write `reports/phyclone_adapter_validation.md` and `reports/phyclone_pilot.md` with a reproduction command. Verify that the reports separate adapter correctness, inference stability, and full-benchmark readiness, list B = 100 and 20–30 tumours per cell as provisional, and contain no D3 identifiers
- [x] 5.3 Integration check: run all unit tests (`python3 -I -m unittest discover -s tests`, including the existing acquisition suite) and `openspec validate validate-phyclone-adapters-and-pilot --strict`. Confirm that restricted data and derived tables are absent from tracked or distributable paths
