# fastBE source and output contract

This contract is for `c4613f0466b14e4e6626d8a0417285438a3c5d52`
(`v1.1.0-5-gc4613f0`), recorded in `envs/pins.json` and the fastBE image's
`org.opencontainers.image.revision` label. Source references below are relative
to the local pinned checkout, `envs/src/fastBE/`. No upstream patch is required.

## Input and root decision

`search` reads a headerless numeric text matrix: one sample per line, one
mutation or mutation cluster per column. C++ stream extraction accepts spaces
and other whitespace, including tabs. Rows must have equal column counts.
The parser checks file opening and rectangularity but does not enforce positive
dimensions, numeric-only suffixes, finite values or the interval [0,1]. The
adapter therefore supplies a nonempty, finite, rectangular matrix in [0,1].
[`README.md:115–122`; `src/fastbe.cxx:391–421,713–716`]

`-f` identifies a **zero-based input column**, not a frequency, root identifier
or extra hidden node. Search first orders columns by descending frequency sum,
then moves that column to the front. The README's suggested extra column is
still an actual vertex in the output. The actual long spelling is
`--assigned_root`, although the README uses `--assigned-root` in prose.
[`README.md:103–111`; `src/fastbe.cxx:720–739,848–851`]

**Frozen decision:** prepend a synthetic root column at index 0 with value
**1.0** in every sample. Use the unweighted mean of eligible members'
one-copy `ccf_obs` for each biological cluster, in selected-sample order:

```
VAF = alt_counts / depth
mut_copy = VAF * (purity*(major_cn+minor_cn) + (1-purity)*normal_cn) / purity
ccf_obs = min(1, mut_copy)
F[s, cluster] = sum(ccf_obs[m,s] for eligible members m) / number_of_members
F[s, 0] = 1
```

The source computes parent-minus-children frequencies and adds an explicit
`1-F[s,root]` term to the regression objective. The official example starts
with 1.0 in its first column. Thus a clonal unit-scale root and observed CCF
scale fit the source's unit-mass regression; this is a benchmark convention,
not a claim that the CLI estimates purity or converts VAF to CCF.
[`src/fastbe.cxx:149–163,184–206`; `README.md:124–143`;
benchmark `scripts/derived_inputs.py:29–63`]

Values above 1 and parent/child sum-condition violations are **not rejected or
clipped by fastBE's parser**. They are supplied to the L1 regression, whose
piecewise-linear objective handles imperfect fits; search minimizes that
objective rather than requiring the observed matrix to satisfy the sum
condition exactly. The adapter's member-level clipping is the shared estimator
operation above, never an upstream preprocessing step.
[`src/fastbe.cxx:118–120,149–206,391–421,368–375`]

## CLI defaults

The benchmark invokes `search` and supplies `-t`, `-f`, `-b` and `-o` explicitly.
Output prefixes depend only on the run directory; the scientific search
settings are `threads=1`, `assigned_root=0`, `beam_width=-1` for validation.
Pilot threads are 1 and 4. The source-defined CLI defaults are:

| Command / argument | Default or requirement | Source |
|---|---|---|
| `search frequency_matrix` | Required positional file | `src/fastbe.cxx:836–837` |
| `search -o/--output` | Required prefix; no default | `src/fastbe.cxx:839–841` |
| `search -t/--threads` | `std::thread::hardware_concurrency()` | `src/fastbe.cxx:843–846` |
| `search -f/--assigned_root` | 0 | `src/fastbe.cxx:848–851` |
| `search -b/--beam_width` | -1, choose automatic width | `src/fastbe.cxx:853–856` |
| `regress clone_tree frequency_matrix` | Required positional files | `src/fastbe.cxx:816–820` |
| `regress -o/--output` | Required prefix | `src/fastbe.cxx:822–824` |
| `regress -n/--num_reps` | 1 | `src/fastbe.cxx:826–829` |
| `regress -f/--assigned_root` | 0 | `src/fastbe.cxx:831–834` |
| `cluster clone_tree frequency_matrix` | Required positional files | `src/fastbe.cxx:858–862` |
| `cluster -k/--num_clusters` | Required; no default | `src/fastbe.cxx:864–867` |
| `cluster -o/--output` | Required prefix | `src/fastbe.cxx:869–871` |
| `cluster -l/--loss` | `L1`, allowed values `L1`, `L2` | `src/fastbe.cxx:873–876` |

Automatic beam width counts **all input columns, including the root**:
1000 for N≤10; 500 for N≤25; 250 for N≤50; 100 for N≤100;
25 for N≤200; 5 for N≤500; otherwise 1.
[`src/fastbe.cxx:741–759`]

## Native outputs and canonical interpretation

`search` writes `<prefix>_tree.txt` and `<prefix>_results.json`. Each tree line
contains its source column index followed by zero or more child indices;
leaf lines contain only the source index. The writer includes trailing spaces,
so parsing uses whitespace and does not depend on line ordering.
[`src/fastbe.cxx:774–782`; `include/digraph.hpp:152–163`]

The JSON has one field, `objective_value`, the fitted L1 objective. It has no
tree probability, posterior sample, seed or uncertainty field. The saved
official example (`runs/fastbe-example/out/sim_results.json`) contains
`objective_value: 0.7783998250961304`; its tree has the ten column vertices
0–9, rooted at 0, with edges 0→3,8,7,2; 2→6; 7→9; 6→1; 9→4; 8→5.
[`src/fastbe.cxx:771–782`; observed `sim_results.json:2`, `sim_tree.txt:1–10`]

Canonical node 0 is artificial and carries no mutations. The remaining
vertices map through `id_mapping.tsv`. The singleton tree is a representative
best fit, exported with normalization `fastbe_singleton_best_fit`; it is not
native uncertainty. Native support is **not applicable**, and no native-support
pair table is produced. This interpretation follows the benchmark's
`fastbe-benchmark-adapter` singleton requirement and the absence of native
probabilities in `src/fastbe.cxx:779–782`.

## Randomness and threads

The pinned `search` path has no RNG call or seed parameter: column ordering,
candidate placement, sorting and the objective define the computation.
However, multi-threaded workers append scored candidates behind a mutex,
and candidate comparison uses score alone. Equal-score candidates have no
explicit deterministic tie-break. Single-thread repeats and thread variants
must therefore be measured; source inspection does not establish byte
identity across thread counts. No artificial seed is assigned.
[`src/fastbe.cxx:311–337,368–375,720–739,836–856`]

## Archived convention and cross-check

Archived `program_inputs/fastBE/frequency_table.tsv` files have a `sample_id`
header, then `dummy_root`, then cluster labels; their corresponding
`fastbe_input_mtx.txt` files omit the header and sample labels. Observed HGSOC
p2 WGS `frequency_table.tsv:1–3` has `dummy_root=0.0`, with columns
`1,4,5,8,9,11`. The archived root is therefore **0.0**, not the new clonal root
1.0. Measured cross-checks show that archive biological values are **pooled
VAF**, `sum(member alt_counts)/sum(member depth)`, a depth-weighted VAF mean.
They are not generally the unweighted VAF means assumed in the proposal.
All 188 archive biological cells across the three comparisons match pooled
VAF; clean and p2 WGS unweighted VAF means differ by up to 0.003637895812 and
0.013070313424 respectively. Pearsim has constant depth, so both means agree.
The new matrix retains its declared **unweighted** CCF mean and frozen
partitions. In the pure diploid/purity-one, unclipped, equal-depth case with
identical members this gives `F_new=2*F_archive`. Other depths, partitions,
CN/purity values or clipping require applying each construction to its own
recorded members; a single factor is insufficient.
[observed local archive
`data/extracted/D2/HGSOC/configs/p2_wgs/data_archive/p2/program_inputs/fastBE/frequency_table.tsv:1–3`;
benchmark `scripts/derived_inputs.py:57–63`;
observed `runs/fastbe-crosscheck.json`, `comparisons[].archive_cells` and
`archive_operands`]

Archive round-trips preserve their own sample/cluster identity and column-zero
root index. Independent comparisons distinguish archived partitions from
fresh bundle-1 partitions and record membership, sample order, formula operands
and expected numerical differences; the frozen panel and settings never
change to imitate an archived result. Both images and derived data remain
local-only while licences are unconfirmed (`envs/pins.json`, fastBE image
`bench.redistributable=false`).

Reproduce the three saved comparisons with
`python3 -I scripts/fastbe_crosscheck.py`. Each stores every member's raw
counts and CCF formula operands, archive and export membership, sample-row
joins, root values, input hashes, and round-trip versus independent labels.

The four added positive-perturbation cases were initially loaded with the
legacy loader's generic `phyclone_panel.json` provenance label. Their actual
selection source is `qualification_amendments.json`. The local correction
receipt `runs/qualification_amendments_provenance.json` identifies each
unchanged metadata file by SHA-256 and records the corrected source manifest
hash. Prepared canonical/partition bytes are retained; fresh reproductions
use the corrected role-aware provenance label. Observations and scientific
inputs are unchanged by this label correction.
