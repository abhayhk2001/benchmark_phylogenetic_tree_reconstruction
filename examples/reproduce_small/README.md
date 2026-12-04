# Two-case reproduction

Run all five methods on the archived CONIPHER no-noise simulation and HGSOC
patient 2 WGS. The example uses the pinned qualification settings, the simulated
oracle partition for D1, and the archived study partition for D2. It runs three
paired binomial count replicates per case. Both datasets are distributed under
CC BY 4.0 by the authors of the archived benchmark. [Dataset manifest](../../manifests/sources.json)

From the repository root, install the host dependencies, build the pinned images
locally, and download the public D1 and D2 sources.

```sh
python3 -m pip install -r requirements-host.txt
scripts/fetch_sources.sh
scripts/build_images.sh phyclone conipher pairtree orchard fastbe
python3 -I scripts/acquire.py --collection D1 --collection D2
python3 -I scripts/inventory.py --collection D2
examples/reproduce_small/run.sh
```

Locally built images are recorded by ID in an isolated workspace. The runners
verify the pinned source commits and the checksums verify the deterministic
results. Keep the fastBE image local.

The script writes scores, a workflow figure, and an algorithm table under
`runs/reproduce-small/`. It checks the canonical inputs, CONIPHER and fastBE
representative tree signatures, and their scored JSON against
`expected_checksums.json`. All five original runs and 30 replicate runs must
validate. Stochastic tool scores stay local and are unchecked by checksum.

The unthinned WGS case has 5,060 mutations, so pair extraction and scoring can
take minutes per method. Allow at least 30 minutes and several gigabytes for the
example on Apple Silicon. Its emulated timings are for reproduction only.
