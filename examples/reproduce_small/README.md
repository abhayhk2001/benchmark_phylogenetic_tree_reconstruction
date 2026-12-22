# Two-case reproduction

Run all five methods on the archived CONIPHER no-noise simulation and HGSOC
patient 2 WGS. The example uses the pinned qualification settings, the simulated
oracle partition for D1, and the archived study partition for D2. It runs three
paired binomial count replicates per case. Both datasets are distributed under
CC BY 4.0 by the authors of the archived benchmark. [Dataset manifest](../../manifests/sources.json)

From the repository root, install the host dependencies, build the pinned images on
the Mac, and download the public D1 and D2 sources. The tools run only through
Apptainer (see the [cluster README](../../cluster/README.md)), so `run.sh` runs on a
Linux x86-64 node with `BENCH_BACKEND=apptainer`, `BENCH_IMAGE_ARCHIVES` and
`BENCH_SIF_DIR` set to the five images' archives and SIFs.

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
results. The example needs the fastBE image, which is local-only (see the
repository README's Restrictions); the cluster bundle does not carry it.

The script writes scores, a workflow figure, and an algorithm table under
`runs/reproduce-small/`. It checks the canonical inputs, CONIPHER and fastBE
representative tree signatures, and their scored JSON against
`expected_checksums.json`. All five original runs and 30 replicate runs must
validate. Stochastic tool scores stay local and are unchecked by checksum.

The unthinned WGS case has 5,060 mutations, so pair extraction and scoring can
take minutes per method. Allow at least 30 minutes and several gigabytes for the
example. `expected_checksums.json` was recorded from an earlier emulated run and may
need a new baseline after the first native run.
