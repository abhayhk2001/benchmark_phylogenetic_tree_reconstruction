#!/usr/bin/env bash
# Pre-flight for the Apptainer flags that run_in_env.py uses. It needs no bundle, so run it while the
# upload is still going:
#   bash smoke_apptainer.sh [DIR]                         # login node: pulls python:3.12-slim once
#   srun -c 2 -t 10 bash smoke_apptainer.sh [DIR]         # compute node: the check that matters
# It checks:
#   - --env is accepted;
#   - binds to targets missing from the image work (a writable /out and a read-only /inputs/x);
#   - --contain --workdir gives a writable private /tmp;
#   - --pwd works;
#   - Apptainer does not convert the SIF to a sandbox on every exec;
#   - taskset can pin to the job's cpuset.
set -euo pipefail
DIR=${1:-${STORE:-$PWD}/smoke}
mkdir -p "$DIR/out" "$DIR/in" "$DIR/work"
echo "read-only input" > "$DIR/in/x.txt"
APP=$(command -v apptainer || command -v singularity) || { echo "no apptainer/singularity on PATH" >&2; exit 1; }
"$APP" --version
[ -s "$DIR/py.sif" ] || "$APP" pull "$DIR/py.sif" docker://python:3.12-slim
cpus=$(python3 -c 'import os; print(",".join(map(str, sorted(os.sched_getaffinity(0))[:1])))')
echo "allowed CPUs: $(python3 -c 'import os; print(sorted(os.sched_getaffinity(0)))')  pinning to: $cpus"
set +e
taskset -c "$cpus" "$APP" exec --contain --cleanenv --workdir="$DIR/work" --pwd=/out \
  --bind="$DIR/out:/out" --bind="$DIR/in:/inputs/in:ro" --env=OMP_NUM_THREADS=1 --env=NUMBA_CACHE_DIR=/tmp/numba \
  "$DIR/py.sif" python -c '
import os
open("/tmp/t", "w").write("ok"); assert open("/tmp/t").read() == "ok"
assert os.getcwd() == "/out", os.getcwd()
assert os.environ["OMP_NUM_THREADS"] == "1"
assert open("/inputs/in/x.txt").read().startswith("read-only")
try:
    open("/inputs/in/x.txt", "a").write("x"); print("FAIL: input is writable")
except OSError:
    print("input is read-only")
open("/out/written.txt", "w").write("out ok")
print("HOME", os.environ.get("HOME"), "cwd", os.getcwd(), "affinity", sorted(os.sched_getaffinity(0)))
' 2> "$DIR/stderr.log"
status=$?
set -e
cat "$DIR/stderr.log"
grep -q "temporary sandbox" "$DIR/stderr.log" && echo "WARNING: SIF is converted to a sandbox on every exec"
[ -s "$DIR/out/written.txt" ] || status=1
echo "SMOKE $([ $status -eq 0 ] && echo PASSED || echo FAILED) (exit $status)"
exit $status
