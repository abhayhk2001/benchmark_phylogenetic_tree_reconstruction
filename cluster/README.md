# Course runs on the campus cluster (PhyClone + CONIPHER, D1 + D2)

These are course-scope runs, a declared deviation from protocol §3.3/§17, and they are not pilot-gate evidence:
- they run on Apptainer instead of Docker: each SIF is built from the pinned `docker save` archive, and every run checks the SIF against that archive's image ID;
- the Slurm job cgroup enforces memory per shard, not per run;
- each shard checks the CPU-hour budget against its own checkout only.

Scope and statistics are as in `../../colab_course_plan.md`.

## 1. Mac: build and copy the bundle

Docker Desktop must be running. `docker save` writes the pinned images, and their IDs are checked.

```
cd benchmarking && python3 -I scripts/course_bundle.py --output ~/course-bundle
rsync -aP ~/course-bundle/ CLUSTER:$STORE/bundle/        # about 6 GB
```

## 1b. Cluster: Apptainer smoke test (while the bundle uploads)

Copy `cluster/smoke_apptainer.sh` over on its own, then run it on a login node and again under `srun -c 2 -t 10`.
It tests the exact Apptainer flags the runs use against `python:3.12-slim` and has to print `SMOKE PASSED`.

## 2. Cluster: one-time setup

Run this on a login node. `STORE` must be on scratch or project space, not home: it needs about 2 GB per shard, and there are 36 shards.

```
export STORE=/scratch/users/$USER/bio-course   # adjust
mkdir -p $STORE/src && tar -xf $STORE/bundle/course_bundle.tar -C $STORE/src cluster scripts requirements-host.txt
module avail python apptainer          # pick the names for MODULES below
MODULES="python/3.12 apptainer" bash $STORE/src/cluster/setup.sh   # venv + SIFs in $STORE/sif
```

## 3. Session 0 (gate), then production

```
export PARTITION=secondary ACCOUNT=...           # from sinfo / sacctmgr; WALLTIME defaults to 04:00:00
bash $STORE/src/cluster/submit.sh session0
```

Session 0 passes when its log under `$STORE/logs/` ends with `SESSION0 GATE PASSED`. The receipt
`$STORE/shards/session0-a1.receipt.json` lists any `gate_problems`. The driver computes the verdict: every
command exits 0, except the forced timeout, which must exit 1 and leave `exit_reason=timeout`.

It covers:
- the unit tests;
- CONIPHER example parity;
- the PhyClone example;
- the forced 5 s timeout, which must leave a record with `exit_reason=timeout`;
- two concurrent runs, each with a private `/tmp`.

Before production, check `daemonless.cpus_pinned` and the `taskset` list in one `execution.json` under `$STORE/work/session0/runs/`.

**Canary.** Run one small eval shard before the arrays. A systematic Apptainer problem would otherwise be
recorded as a scientific failure in every shard, and the runners reuse those outcomes.

```
SHARDS=eval-D2-p2_wgs-p2 bash $STORE/src/cluster/submit.sh eval
```

Check its log and the outcomes under `work/eval-D2-p2_wgs-p2/runs/*/result.json`. If it failed for an
infrastructure reason, delete `work/eval-D2-p2_wgs-p2` and `shards/eval-D2-p2_wgs-p2-a*` (it has no valid
results), fix the cause, and run the canary again. If the log shows `module: command not found`, change the first
line of `course.sbatch` to `#!/bin/bash -l`.

Then submit the arrays:

```
bash $STORE/src/cluster/submit.sh eval              # 14 shards (8 D1 + 6 D2), 1 CPU: D1 accuracy + D2 concordance (core)
bash $STORE/src/cluster/submit.sh pilot-conipher    # 10 shards, 1 CPU (best effort)
bash $STORE/src/cluster/submit.sh pilot-phyclone    # 10 shards, 4 CPUs (best effort)
$STORE/venv/bin/python -I $STORE/src/scripts/cluster_course.py status --store $STORE
```

**Walltime.** In the PhyClone pilot, inference and summaries are each capped at 3600 s. A 4-job
`pilot-phyclone` shard can therefore need about 8 h in the worst case. If the partition allows it, submit that group with
`WALLTIME=08:00:00`. Native runs are expected to be far faster than the emulated history.

**Resume.** If a shard hit the walltime, run the same `submit.sh` line again once `squeue -u $USER` is clear for that group. Each new attempt resumes in the shard's checkout.

**Failures.**
- Scientific failures (timeout, crash, unsupported input) are kept and never rerun.
- An infrastructure failure shows as Apptainer errors (`FATAL:` lines) in `work/<shard>/runs/<run>/meta/stderr.log`. Move that run dir aside by hand, record why, and resubmit.

## 4. Score and bring the results home

```
bash $STORE/src/cluster/submit.sh score   # merges every receipt, scores, writes $STORE/stats-score/
rsync -aP CLUSTER:$STORE/stats-score/ ../runs-cluster/stats-score/    # project root, never benchmarking/runs/
```

`course_stats.csv` and `course_tables.md` are the inputs for the report.
