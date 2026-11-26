# Shared input policy

## Copy-number projection

The primary policy, `nearest_integer`, applies `floor(x + 0.5)` to each tumour
allele's copy number and assigns the larger integer to `major_cn`. For example,
`2.21/1.79` becomes `2/2`. In each affected observation,
`provenance.cn_projection` is `nearest_integer` and
`provenance.original_cn_values` holds both source strings. Normal copy number
follows the existing integer mapping. Nonfinite, non-numeric and negative allele
values fail validation. Rounding both alleles to zero adds the `zero_total_cn`
exclusion, and canonical preprocessing also records `major_cn_zero`.

`metadata.json` records the label in `field_provenance.cn_policy`. Its
`loading_summary` counts projected observations and their distinct mutations
within the selected sample grid. The labelled `exclude_fractional` sensitivity
preserves the original observation bytes and the `unsupported_cn` exclusion.
The loader's default invocation reproduces the frozen v1 artifacts.

```sh
python3 -I scripts/load_cases.py --cn-policy nearest_integer --case D1-CONIPHER_No-Noise-LTXSIM001
python3 -I scripts/load_cases.py --cn-policy exclude_fractional --case D1-CONIPHER_No-Noise-LTXSIM001
python3 -I -m unittest discover -s tests -p test_load_cases.py
```

The explicit primary policy writes to `data/canonical-v2/`. The explicit
sensitivity writes to `data/canonical-v2/sensitivities/exclude_fractional/`.
The regression test verifies the two saved CONIPHER observation hashes and checks
that each primary projection count equals the corresponding v1 exclusion count.

### Measured depletion under fractional-CN exclusion

| Frozen LTXSIM001 case | Universe mutations | `unsupported_cn` observations | `unsupported_cn` mutations | Retained / total mutation-bearing biological truth clones |
| --- | ---: | ---: | ---: | ---: |
| CONIPHER clean | 972 | 456 | 182 | 12 / 13 |
| CONIPHER Noise | 1,070 | 874 | 374 | 1 / 11 |

In CONIPHER clean, the clonal truth clone 14 retained all 535 mutations. Clone
24 lost 13 of its 23 members to `unsupported_cn`. In CONIPHER Noise, clone 12
retained 654 of its 854 mutations. Including the truth-noise group `-1`, two of
12 assignment groups retained mutations. The biological clone column excludes
`-1`.

| Frozen cases | Universe mutations per case | `unsupported_cn` mutations | One-copy clipped observations / observations | Truth `MUT_CN > 1` mutations |
| --- | ---: | ---: | ---: | ---: |
| CONIPHER clean LTXSIM001 | 972 | 182 | 1,255 / 2,916 | 289 |
| CONIPHER Noise LTXSIM001 | 1,070 | 374 | 1,769 / 3,210 | 522 |
| CN-error LTXSIM001, levels 0.0, 0.1 and 0.2 | 972 | 0 | 1,253–1,257 / 2,916 | — |
| FS-CRP loss, levels 0.0, 0.1 and 0.2 | 600 | 0 | 1,496–1,655 / 4,800 | — |
| HGSOC p2, p3 and p9 | Varies by case | 0 | 36.7–55.8% | — |
| Pearsim | Varies by case | 0 | 0–0.3433% | — |

The universe and unsupported-CN counts come from `loading_summary` in
`data/canonical/<panel-id>/metadata.json`. Clipping counts and denominators are
`clipped_observations` and `observation_count` in
`data/derived/<panel-id>/frequency-inputs/artifact.json`. The command below
reproduces the cluster counts and truth multiplicities from the two saved
CONIPHER canonical cases and their recorded truth files. Truth is used here to
describe input depletion only.

```sh
python3 -I - <<'PY'
import csv
import json
from pathlib import Path

for case in ('D1-CONIPHER_No-Noise-LTXSIM001', 'D1-CONIPHER_Noise-LTXSIM001'):
    root = Path('data/canonical') / case
    evaluation = json.loads((root / 'evaluation/evaluation.json').read_text())
    with (root / 'observations.jsonl').open() as source:
        excluded = {
            row['mutation_id'] for row in map(json.loads, source)
            if 'unsupported_cn' in row['eligibility_reasons']
        }
    clusters = {
        node['id']: set(node['snvs']) for node in evaluation['truth_tree']['nodes']
        if node['snvs']
    }
    print(case, [(clone, len(mutations), len(mutations - excluded))
                 for clone, mutations in clusters.items()])
    truth_file = next(item['relative_path'] for item in evaluation['source_files']
                      if item['relative_path'].endswith('full_truth_with_mut_id.tsv'))
    with (Path('data/extracted/D1') / truth_file).open() as source:
        print('MUT_CN > 1', len({row['mutation_id']
                                  for row in csv.DictReader(source, delimiter='\t')
                                  if float(row['MUT_CN']) > 1}))
PY
```

## Multiplicity-aware frequencies

For each eligible observation, let `p` be purity, `CN_t` the sum of the
projected tumour alleles, `CN_n` normal copy number and `vaf = alt / depth`.
The primary estimator uses these formulas.

```text
mixed_cn = p * CN_t + (1 - p) * CN_n
mut_copy = vaf * mixed_cn / p
m        = min(major_cn, max(1, floor(mut_copy + 0.5)))
ccf      = min(1, mut_copy / m)
omega    = min(1, m * p / mixed_cn)
```

Each sample has its own read counts and copy number, so `m` is estimated
per mutation and sample. The same function can run on resampled counts.
A measured observation with zero alternate reads has `m = 1` and `ccf = 0`.
The bound on `m` and nonnegative copy numbers keep ω at or below 1 for
valid observations. The artifact keeps separate counters for both clips,
amplified observations and mutations, and mutations with sample-inconsistent
multiplicity. It also hashes the observation fields used by the estimator.
The [hand-calculated fixture](../tests/test_input_policy.py) exercises these
formulas and the exported fields.

| Tool | Fields derived from the selected policy |
| --- | --- |
| PhyClone and PyClone-VI | Counts, purity and the projected allele copy numbers. PhyClone handles multiplicity in its genotype model. |
| CONIPHER | `MUT_COPY = mut_copy`, `CCF_OBS = CCF_PHYLO = ccf`, and projected `COPY_NUMBER_A/B`. |
| Pairtree and Orchard | Identical Morris input files with `var_read_prob = omega`. |
| fastBE | Unweighted mean of member CCFs per sample and cluster, with a synthetic root column of 1. |

The `one_copy` estimator sensitivity uses the original convention of one
mutant copy per affected cancer cell, `ccf = min(1, mut_copy)` and
`omega = p / mixed_cn`. The frozen v1 path combines that estimator with
`exclude_fractional` and reproduces the original frequency artifacts and
tool exports.

## Frozen artifacts and native pilots

The [v2 manifest](../manifests/input_policy_v2.json) pins the original panel
hashes and the v2 inputs. Canonical and derived v2 data are stored under
`data/canonical-v2/` and `data/derived-v2/`. Change flags compare canonical
observation bytes, partition assignments and exclusions, and the native input
files each tool reads. Estimated partitions reuse the
frozen bundle-1 assignments when the eligible mutation set is identical.
The oracle partition is rebuilt from truth assignments after observation
eligibility and truth-noise exclusion. The labelled clustervars sensitivity
uses the selected policy's ω and its original settings.

The native pilots use the manifest's bundle-1 partition for each pilot case.
The frozen inference seed, chain and effort variants still apply. Each pilot
preflights the canonical, partition and tool-input bytes against their v2 hashes.
