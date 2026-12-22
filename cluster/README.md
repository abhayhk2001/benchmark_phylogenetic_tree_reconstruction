# Benchmark shards on the Campus Cluster (Slurm + Apptainer)

Every tool runs here. Each SIF is built from a pinned `docker save` archive, and every run
checks the SIF against that archive's image ID. The Slurm job cgroup enforces memory per shard,
not per run, and each shard checks the CPU-hour budget against its own checkout only. The shard
lists cover PhyClone and CONIPHER (D1 + D2) and the D3 published reference for now.

**Two stores.** D1/D2 shards run in `/scratch/ahk8/phylo-bench` from the default bundle, which
never contains D3. TRACERx421 (D3) data is academic-use only and runs in its own store,
`/scratch/ahk8/phylo-bench-d3`, from a bundle built with `--d3` (section 5). `cluster_run.py`
enforces the split: the default store refuses `d3-*` shards, and the D3 store runs only `d3-*`
shards and `score`, so D3 data never enters the D1/D2 checkouts.

**Stores are private.** `setup.sh` runs `chmod 700 $STORE` and every task runs with
`umask 077`; `cluster_run.py` refuses to run a D3 bundle, or build its SIFs, in a store that
other users can enter. `rsync -a` keeps the Mac's file modes, so the store's 0700 mode is the
real control. Check it with `stat -c '%a %U' /scratch/ahk8 /scratch/ahk8/phylo-bench*`.

Cluster facts: account `ahk8-ic` on partition `IllinoisComputes` (3-day walltime, 40 jobs per
account, shared). Apptainer is in `/usr/bin`; Python ≥ 3.12 comes from `anaconda3/2024.10`.
SSH to `icc` needs a Duo login (`ssh -fN icc` keeps a master open).

## Store layout

`STORE=/scratch/ahk8/phylo-bench` (Lustre, purged after about 30 days without access; never home).
The D3 store `/scratch/ahk8/phylo-bench-d3` has the same layout.

```
bundle/           bundle.tar, bundle_manifest.json, images/<image>.tar (the pinned docker-save archives)
sif/              <image>.sif built from bundle/images/<image>.tar, plus <image>.sif.json: the archive's
                  image ID, the SIF sha256, size and mtime
src/              cluster/, scripts/ and requirements-host.txt unpacked from bundle.tar
venv/             host Python with requirements-host.txt (not relocatable; setup.sh rebuilds it)
modules           the Lmod modules every task loads (written by setup.sh)
work/<shard>/     one checkout per shard, kept across attempts
shards/           <shard>-a<N>.started, <shard>-a<N>.tar, stats-<shard>-a<N>/, then
                  <shard>-a<N>.receipt.json, written last
stats-score/      shard_stats.csv and shard_tables.md from the `score` shard
logs/, lists/     Slurm logs and the shard list of each submission
```

Every run reads `bundle/images/<image>.tar` to check its image ID, so a SIF is useless without
its archive. The sidecar pins the SIF's size and mtime: move a SIF with `mv`, never `cp`. If the
purge removes the SIFs, `cluster_run.py images` rebuilds them from the archives;
`~/phylo-bench-images/` on the Mac is the durable copy.

## 1. Mac: build and copy the bundle

```
cd benchmarking
python3 -I scripts/cluster_bundle.py --output ~/phylo-bench-bundle --image-archives ~/phylo-bench-images
ssh icc 'install -d -m 700 /scratch/ahk8/phylo-bench'          # private before any data arrives
rsync -aP --chmod=Du=rwx,Dgo=,Fu=rw,Fgo= ~/phylo-bench-bundle/ icc:/scratch/ahk8/phylo-bench/bundle/
```

`--image-archives` copies the phyclone and conipher archives and checks each against
`envs/<image>/lock/image.json`, so Docker need not be running. Without it the bundle uses
`docker save`, which needs the images loaded (for example right after a rebuild). pearsim and
fastBE never enter the bundle.

## 1b. Cluster: Apptainer smoke test (while the bundle uploads)

Copy `cluster/smoke_apptainer.sh` over on its own, then run it on a login node and again under
`srun -c 2 -t 10`. It tests the exact Apptainer flags the runs use against `python:3.12-slim`
and must print `SMOKE PASSED`.

## 2. Cluster: one-time setup

Run the venv step on a login node (pip needs internet). Building the SIFs needs about 10 GB of
temporary space, and **Apptainer's build directory and cache must be node-local** (`/tmp`):
builds fail on Lustre. `setup.sh` uses `/tmp/apptainer-$USER-<job>` by default and removes it
afterwards. If the login node's limits stop the build, rerun `setup.sh` under
`srun -p IllinoisComputes -A ahk8-ic -c 4 --mem 16G --pty bash`.

```
export STORE=/scratch/ahk8/phylo-bench
mkdir -p $STORE/src && tar -xf $STORE/bundle/bundle.tar -C $STORE/src cluster scripts requirements-host.txt
MODULES="anaconda3/2024.10" bash $STORE/src/cluster/setup.sh   # venv + SIFs in $STORE/sif
```

## 3. Session 0 (gate), then production

```
export PARTITION=IllinoisComputes ACCOUNT=ahk8-ic    # WALLTIME defaults to 04:00:00
bash $STORE/src/cluster/submit.sh session0
```

Session 0 passes when its log under `$STORE/logs/` ends with `SESSION0 GATE PASSED`. The receipt
`$STORE/shards/session0-a1.receipt.json` lists any `gate_problems`. The driver computes the verdict:
every command exits 0, except the forced timeout, which must exit 1 and leave `exit_reason=timeout`.

It covers:
- the unit tests;
- CONIPHER example parity;
- the PhyClone example;
- the forced 5 s timeout, which must leave a record with `exit_reason=timeout`;
- two concurrent runs, each with a private `/tmp`.

Before production, check `daemonless.cpus_pinned` and the `taskset` list in one `execution.json`
under `$STORE/work/session0/runs/`.

**Canary.** Run one small eval shard before the arrays. A systematic Apptainer problem would
otherwise be recorded as a scientific failure in every shard, and the runners reuse those outcomes.

```
SHARDS=eval-D2-p2_wgs-p2 bash $STORE/src/cluster/submit.sh eval
```

Check its log, the outcomes under `work/eval-D2-p2_wgs-p2/runs/*/result.json`, and its scores
under `work/eval-D2-p2_wgs-p2/runs/evaluation-smoke/`. Check the shard's peak memory against
`--mem=8G` (`sacct -j <job> -o MaxRSS`), because it now also scores. If it failed for an
infrastructure reason, delete `work/eval-D2-p2_wgs-p2` and `shards/eval-D2-p2_wgs-p2-a*` (it has
no valid results), fix the cause, and run the canary again. If the log shows
`module: command not found`, change the first line of `shard.sbatch` to `#!/bin/bash -l`.

Then submit the arrays:

```
bash $STORE/src/cluster/submit.sh eval              # 14 shards (8 D1 + 6 D2), 1 CPU
bash $STORE/src/cluster/submit.sh pilot-conipher    # 10 shards, 1 CPU
bash $STORE/src/cluster/submit.sh pilot-phyclone    # 10 shards, 4 CPUs
$STORE/venv/bin/python -I $STORE/src/scripts/cluster_run.py status --store $STORE
```

**Walltime.** In the PhyClone pilot, inference and summaries are each capped at 3600 s (the
project's own limit in `manifests/phyclone_panel.json`, not a Slurm one). A 4-job
`pilot-phyclone` shard can therefore need about 8 h in the worst case; submit that group with
`WALLTIME=08:00:00` or more. Scoring adds about 17 s per outcome to each shard.

**Resume.** If a shard hit the walltime, run the same `submit.sh` line again once
`squeue -u $USER` is clear for that group. Each new attempt resumes in the shard's checkout and
moves partial run dirs (no `execution.json`) aside.

**Failures.**
- Scientific failures (timeout, crash, unsupported input) are kept and never rerun.
- An infrastructure failure shows as Apptainer errors (`FATAL:` lines) in
  `work/<shard>/runs/<run>/meta/stderr.log`. Move that run dir aside by hand, record why, and resubmit.

## 4. Bring the results home, then merge and score on the Mac

Copy every shard home as soon as its receipt appears; nothing is read before it is on the Mac.

```
bash cluster/sync.sh          # on the Mac, from benchmarking/; loops until no phylo-bench job is queued
python3 -I scripts/cluster_run.py run --shard score --store ../runs-cluster
```

`sync.sh` checks each archive's SHA-256 against its receipt before it writes the receipt locally.
Its settings come from the environment: `HOST` (icc), `CLUSTER_USER` (ahk8), `REMOTE`
(`/scratch/$CLUSTER_USER/phylo-bench`), `JOB_NAME` (phylo-bench), `LOCAL` (`../runs-cluster`)
and `INTERVAL` (300 s).

Each eval and pilot shard scored its own outcomes, and its archive carries
`runs/evaluation-smoke/`. The merge needs `../runs-cluster/bundle` to point at the bundle the
shards ran from. It restores every receipt-verified archive, reuses the cached scores (keyed
by content hashes, not paths) and writes `shard_stats.csv` and `shard_tables.md` to
`../runs-cluster/stats-score/`. The same merge can run on the cluster as the `score` shard
(`submit.sh score`).

## 5. D3 in its own store

The D3 store gets its own bundle, venv and SIFs, and its results come home into their own
private copy, `../runs-cluster-d3/`. The `--d3` bundle adds the D3 data the D3 steps read
(`data/raw/D3`, the `D3-*` canonical, derived and reference trees, `data/d3/`; about 0.9 GB) and
the `inspect` archive (0.5 GB) to the default contents.

```
# Mac
python3 -I scripts/cluster_bundle.py --output ~/phylo-bench-bundle-d3 --image-archives ~/phylo-bench-images --d3
ssh icc 'install -d -m 700 /scratch/ahk8/phylo-bench-d3'       # private before any D3 data arrives
rsync -aP --chmod=Du=rwx,Dgo=,Fu=rw,Fgo= ~/phylo-bench-bundle-d3/ icc:/scratch/ahk8/phylo-bench-d3/bundle/

# Cluster (as in section 2, with the D3 store); setup.sh also builds inspect.sif
export STORE=/scratch/ahk8/phylo-bench-d3
mkdir -p $STORE/src && tar -xf $STORE/bundle/bundle.tar -C $STORE/src cluster scripts requirements-host.txt
MODULES="anaconda3/2024.10" bash $STORE/src/cluster/setup.sh
PARTITION=IllinoisComputes ACCOUNT=ahk8-ic bash $STORE/src/cluster/submit.sh d3   # job name phylo-bench-d3

# Mac: sync and merge into the private D3 copy
REMOTE=/scratch/ahk8/phylo-bench-d3 JOB_NAME=phylo-bench-d3 LOCAL="$PWD/../runs-cluster-d3" bash cluster/sync.sh
ln -s ~/phylo-bench-bundle-d3 ../runs-cluster-d3/bundle
python3 -I scripts/cluster_run.py run --shard score --store ../runs-cluster-d3
```

The `d3` group has one shard, `d3-published-reference` (1 CPU): the published tree for
`D3-selected`, extracted in the `inspect` image. It is also the D3 canary: it exercises
`inspect.sif`, the raw-D3 hash check against `reports/acquisition_inventory.tsv` and the 300 s
timeout. D3 shard names never carry a case identifier. A D3 shard archive also carries every file
under `data/` that the shard created or changed (here
`data/reference/D3-selected/published_reference/`), and the merge restores those files.
`sync.sh` creates `../runs-cluster-d3/` with mode 0700 (it runs with `umask 077`); the merge
refuses the D3 copy if other users can enter it. `shard_tables.md` covers D1/D2 only.

Next in this store (next-tests plan): shards for the frozen `D3-selected` validation outcomes,
then the D3 evaluation panel once `data/d3/panel_resolution.json` is locked.
