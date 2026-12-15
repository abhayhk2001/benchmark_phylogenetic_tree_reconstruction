#!/usr/bin/env python3
"""Run a command inside a benchmark image under controlled resources and write an
execution record.

  python3 -I scripts/run_in_env.py --image pairtree --run-id pairtree-example \
      --input envs/src/pairtree/example --seed 1 -- pairtree ... /out/result.npz

Each --input HOST_PATH is mounted read-only at /inputs/<basename>. The run writes
only to runs/<run-id>/out (mounted at /out). The command runs under GNU
`/usr/bin/time -v` with --cpus/--memory limits and single-threaded BLAS/OpenMP/numba.
runs/<run-id>/execution.json records the image, commit, command, seed, thread
environment, limits, host/container architecture, emulation, timings, peak RSS,
exit status, input checksums before/after, and produced artifacts.
An optional --timeout SECONDS removes the container on expiry and retains partial
artifacts with exit_reason=timeout. Without it, record fields are unchanged.

Daemonless backends (course-scope runs only; Docker stays the default) run the same
pinned image without a Docker daemon. Identity always comes from the `docker save`
archive $BENCH_IMAGE_ARCHIVES/<name>.tar.
  BENCH_BACKEND=apptainer (campus cluster): runs $BENCH_SIF_DIR/<name>.sif, which was
    built from that archive. The sidecar <name>.sif.json binds the SIF to the archive's
    image ID (cluster_course.py images writes it). Inputs are bound read-only, and
    --contain --workdir gives each run a private /tmp, /var/tmp and $HOME.
  BENCH_BACKEND=udocker (Colab): runs the udocker container <name>, prepared once per
    runtime, with a private /tmp bound per run.
Both backends pin CPUs with taskset to CPUs this process may use (a Slurm cpuset need not
start at CPU 0), and a timeout kills the whole process group. Memory is enforced only by a
surrounding Slurm job's cgroup, if any. The record keeps the Docker schema: `limits` holds
only the Docker keys (the runners compare it exactly), and the backend adds `backend` and
`daemonless` = {enforcement, cpus_pinned}.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THREAD_ENV = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
              "NUMBA_NUM_THREADS": "1", "VECLIB_MAXIMUM_THREADS": "1"}
IMAGE_PREFIX = "bench"
ARCH_ALIASES = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def checksum_tree(paths: list[Path]) -> dict[str, str]:
    out = {}
    for base in paths:
        files = [base] if base.is_file() else sorted(p for p in base.rglob("*") if p.is_file())
        for f in files:
            h = hashlib.sha256()
            with open(f, "rb") as fh:
                for block in iter(lambda: fh.read(1 << 20), b""):
                    h.update(block)
            rel = f.name if base.is_file() else f"{base.name}/{f.relative_to(base)}"
            out[rel] = h.hexdigest()
    return out


def require_local_inputs(root, inputs):
    """Refuse mount paths and nested links that escape an isolated execution root."""
    root = root.resolve()
    for path in inputs:
        if not path.resolve().is_relative_to(root) or any(p.is_symlink() for p in path.rglob("*")):
            raise ValueError(f"execution input escapes replicate root or contains a symlink: {path}")


def parse_gnu_time(text: str) -> dict:
    def grab(label):
        m = re.search(rf"^\s*{re.escape(label)}:\s*(.+)$", text, re.M)
        return m.group(1).strip() if m else None

    def to_seconds(s):
        if s is None:
            return None
        parts = [float(p) for p in s.split(":")]
        sec = 0.0
        for p in parts:
            sec = sec * 60 + p
        return sec

    rss = grab("Maximum resident set size (kbytes)")
    return {
        "elapsed_seconds": to_seconds(grab("Elapsed (wall clock) time (h:mm:ss or m:ss)")),
        "user_seconds": float(grab("User time (seconds)")) if grab("User time (seconds)") else None,
        "system_seconds": float(grab("System time (seconds)")) if grab("System time (seconds)") else None,
        "peak_rss_kib": int(rss) if rss else None,
        "percent_cpu": grab("Percent of CPU this job got"),
        "time_exit_status": int(grab("Exit status") or -1),
    }


def docker_json(*args) -> object:
    return json.loads(subprocess.run(["docker", *args], check=True, capture_output=True,
                                     text=True).stdout)


DAEMONLESS = ("udocker", "apptainer")


def apptainer_binary() -> str | None:
    """`apptainer`, or `singularity` on hosts that still ship the old name."""
    return shutil.which("apptainer") or shutil.which("singularity")


def daemonless_backend() -> bool:
    """True when a daemonless backend is selected and available (replaces `docker info` host checks)."""
    backend = os.environ.get("BENCH_BACKEND")
    if backend == "udocker":
        return shutil.which("udocker") is not None
    if backend == "apptainer":
        return apptainer_binary() is not None
    return False


DAEMONLESS_ENFORCEMENT ="taskset+process-group timeout; memory not enforced; inputs checksum-verified"


def daemonless_enforcement(backend="udocker") -> str:
    """Under Slurm, the job cgroup caps memory for every run in the shard (not per run)."""
    inputs = "inputs read-only and checksum-verified" if backend == "apptainer" else "inputs checksum-verified"
    memory = os.environ.get("SLURM_MEM_PER_NODE") or os.environ.get("SLURM_MEM_PER_CPU")
    if not memory:
        return DAEMONLESS_ENFORCEMENT.replace("inputs checksum-verified", inputs)
    scope = "per node" if os.environ.get("SLURM_MEM_PER_NODE") else "per CPU"
    return ("taskset+process-group timeout; memory enforced by the Slurm job cgroup at shard level "
            f"({memory} MiB {scope}), not per run; {inputs}")


def sif_image(short: str, image_id: str) -> dict:
    """The SIF for `short`, checked against its sidecar: same image ID, size and mtime as when it was built."""
    sif = Path(os.environ.get("BENCH_SIF_DIR") or os.environ["BENCH_IMAGE_ARCHIVES"]) / f"{short}.sif"
    sidecar = sif.with_name(sif.name + ".json")
    if not sif.exists() or not sidecar.exists():
        raise ValueError(f"{sif} or its sidecar is missing; build it with `cluster_course.py images`")
    meta = json.loads(sidecar.read_text())
    if meta["image_id"] != image_id:
        raise ValueError(f"{sif} was built from {meta['image_id']}, not the pinned archive {image_id}")
    stat = sif.stat()
    if (stat.st_size, stat.st_mtime_ns) != (meta["size"], meta["mtime_ns"]):
        raise ValueError(f"{sif} changed after it was built; rebuild it with `cluster_course.py images`")
    return {"path": str(sif), **meta}


def archive_identity(archive: Path) -> dict:
    """Return the image identity recorded in a `docker save` archive.

    The image ID is the digest that index.json references. That blob must hash to
    the digest, which is the check proven against the pinned IDs on 2026-12-07.
    Architecture and labels come from the config blob named in manifest.json.
    """
    with tarfile.open(archive) as tar:
        def blob(name):
            return tar.extractfile(name).read()
        digest = json.loads(blob("index.json"))["manifests"][0]["digest"]
        algorithm, hexdigest = digest.split(":", 1)
        if hashlib.new(algorithm, blob(f"blobs/{algorithm}/{hexdigest}")).hexdigest() != hexdigest:
            raise ValueError(f"{archive}: index blob does not hash to {digest}")
        config = json.loads(blob(json.loads(blob("manifest.json"))[0]["Config"]))
    return {"Id": digest, "Architecture": config.get("architecture"),
            "Config": {"Labels": (config.get("config") or {}).get("Labels") or {}}}


def allowed_cpus() -> list[int]:
    """CPUs this process may run on (the Slurm cpuset on a cluster); all CPUs where affinity is unknown."""
    if hasattr(os, "sched_getaffinity"):
        return sorted(os.sched_getaffinity(0))
    return list(range(os.cpu_count() or 1))


def pinned_cores(cpus) -> int:
    """Declared CPUs, clamped to the allowed CPUs; the record keeps both so a shortfall stays visible."""
    return max(1, min(math.ceil(float(cpus)), len(allowed_cpus())))


def cpu_model() -> str | None:
    try:
        match = re.search(r"^model name\s*:\s*(.+)$", Path("/proc/cpuinfo").read_text(), re.M)
    except OSError:
        return None
    return match.group(1).strip() if match else None


def apptainer_command(sif, cores, env, binds, scratch, workdir, cmd) -> list[str]:
    """Build the launch command; binds are (host, target, read_only) and `scratch` backs /tmp, /var/tmp, $HOME."""
    launch = ["taskset", "-c", ",".join(map(str, allowed_cpus()[:cores])), apptainer_binary() or "apptainer",
              "exec", "--contain", "--cleanenv", f"--workdir={scratch}", f"--pwd={workdir}"]
    launch += [f"--bind={host}:{target}" + (":ro" if read_only else "") for host, target, read_only in binds]
    launch += [f"--env={k}={v}" for k, v in env.items()]
    return [*launch, str(sif), "/usr/bin/time", "-v", "-o", "/meta/time.txt", *cmd]


def udocker_command(container, cores, env, mounts, workdir, cmd) -> list[str]:
    """Build the launch command: taskset pins the job to the first `cores` allowed CPUs."""
    launch = ["taskset", "-c", ",".join(map(str, allowed_cpus()[:cores])), "udocker"]
    if os.getuid() == 0:  # Colab runs as root; udocker refuses root without this flag.
        launch.append("--allow-root")
    launch += ["run", f"--workdir={workdir}"]
    launch += [f"--volume={host}:{target}" for host, target in mounts]
    launch += [f"--env={k}={v}" for k, v in env.items()]
    return [*launch, container, "/usr/bin/time", "-v", "-o", "/meta/time.txt", *cmd]


def run_process_group(command, stdout, stderr, timeout):
    """Run in a new session and kill the whole group on timeout; return (status, timed_out)."""
    proc = subprocess.Popen(command, stdout=stdout, stderr=stderr, start_new_session=True)
    try:
        return proc.wait(timeout=timeout), False
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        return 124, True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", required=True, help="image short name (bench/<name>:latest) or full ref")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    ap.add_argument("--input", action="append", default=[], type=Path, help="host path, mounted read-only")
    ap.add_argument("--seed", type=int, help="recorded; also exported as BENCH_SEED")
    ap.add_argument("--cpus", default="1")
    ap.add_argument("--memory", default="6g")
    ap.add_argument("--timeout", type=float, help="optional positive wall-clock safety limit in seconds")
    ap.add_argument("--workdir", default="/out")
    ap.add_argument("--setting", action="append", default=[], metavar="KEY=VALUE",
                    help="tool settings to record (chains, processes, beam width, ...)")
    ap.add_argument("--force", action="store_true", help="replace an existing run directory")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    if not cmd:
        ap.error("no command given after --")
    if args.timeout is not None and (not math.isfinite(args.timeout) or args.timeout <= 0):
        ap.error("--timeout must be finite and greater than zero")

    image = args.image if ("/" in args.image or ":" in args.image) else f"{IMAGE_PREFIX}/{args.image}:latest"
    run_dir = args.runs_dir.resolve() / args.run_id
    if run_dir.exists():
        if not args.force:
            sys.exit(f"{run_dir} exists; pass --force to replace it")
        shutil.rmtree(run_dir)
    out_dir, meta_dir = run_dir / "out", run_dir / "meta"
    out_dir.mkdir(parents=True)
    meta_dir.mkdir()

    inputs = [p.resolve() for p in args.input]
    for p in inputs:
        if not p.exists():
            sys.exit(f"input does not exist: {p}")
    before = checksum_tree(inputs)

    backend = os.environ.get("BENCH_BACKEND", "docker")
    daemonless = backend in DAEMONLESS
    if daemonless:
        short = image.split("/")[-1].split(":")[0]
        info = archive_identity(Path(os.environ["BENCH_IMAGE_ARCHIVES"]) / f"{short}.tar")
        sif = sif_image(short, info["Id"]) if backend == "apptainer" else None
        # No daemon: the host itself runs the container, so its arch stands in for the daemon's.
        daemon_arch = ARCH_ALIASES.get(platform.machine(), platform.machine())
    else:
        info = docker_json("image", "inspect", image)[0]
        daemon_arch = ARCH_ALIASES.get(subprocess.run(["docker", "info", "--format", "{{.Architecture}}"],
                                                      capture_output=True, text=True).stdout.strip(), "unknown")
    image_arch = ARCH_ALIASES.get(info.get("Architecture", ""), info.get("Architecture"))
    labels = (info.get("Config") or {}).get("Labels") or {}

    env = dict(THREAD_ENV)
    if args.seed is not None:
        env["BENCH_SEED"] = str(args.seed)
    if daemonless:
        # Runs share one image, so /tmp (numba and matplotlib caches) is private per run.
        private_tmp = Path(tempfile.mkdtemp(prefix="bench-tmp-"))
        cache_env = {"NUMBA_CACHE_DIR": "/tmp/numba", "MPLCONFIGDIR": "/tmp/mpl", **env}
        if backend == "apptainer":
            # Apptainer refuses to override HOME; --contain --workdir makes $HOME private instead.
            binds = [(out_dir, "/out", False), (meta_dir, "/meta", False),
                     *((p, f"/inputs/{p.name}", True) for p in inputs)]
            docker_cmd = apptainer_command(sif["path"], pinned_cores(args.cpus), cache_env, binds, private_tmp,
                                           args.workdir, cmd)
        else:
            # udocker has no read-only bind; input immutability rests on the before/after checksums.
            mounts = [(out_dir, "/out"), (meta_dir, "/meta"), (private_tmp, "/tmp"),
                      *((p, f"/inputs/{p.name}") for p in inputs)]
            docker_cmd = udocker_command(short, pinned_cores(args.cpus), {"HOME": "/tmp", **cache_env}, mounts,
                                         args.workdir, cmd)
    else:
        docker_cmd = ["docker", "run", "--rm", "--platform", f"linux/{image_arch}",
                      "--cpus", args.cpus, "--memory", args.memory, "--memory-swap", args.memory,
                      "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
                      "-e", "NUMBA_CACHE_DIR=/tmp/numba", "-e", "MPLCONFIGDIR=/tmp/mpl",
                      "-v", f"{out_dir}:/out", "-v", f"{meta_dir}:/meta", "-w", args.workdir]
        container_name = f"bench-timeout-{uuid.uuid4().hex}" if args.timeout is not None else None
        if container_name:
            docker_cmd += ["--name", container_name]
        for p in inputs:
            docker_cmd += ["-v", f"{p}:/inputs/{p.name}:ro"]
        for k, v in env.items():
            docker_cmd += ["-e", f"{k}={v}"]
        docker_cmd += [image, "/usr/bin/time", "-v", "-o", "/meta/time.txt", *cmd]

    started = now()
    clock_start = time.monotonic()
    timed_out = False
    cleanup_exit_status, cleanup_error = None, None
    with open(meta_dir / "stdout.log", "wb") as so, open(meta_dir / "stderr.log", "wb") as se:
        if daemonless:
            try:
                exit_status, timed_out = run_process_group(docker_cmd, so, se, args.timeout)
            finally:
                shutil.rmtree(private_tmp, ignore_errors=True)
        else:
            try:
                proc = subprocess.run(docker_cmd, stdout=so, stderr=se, timeout=args.timeout)
                exit_status = proc.returncode
            except subprocess.TimeoutExpired:
                timed_out = True
                exit_status = 124
                # Killing the Docker client alone leaves its workload running.
                try:
                    cleanup = subprocess.run(["docker", "rm", "--force", container_name],
                                             stdout=so, stderr=se, timeout=30)
                    cleanup_exit_status = cleanup.returncode
                except (OSError, subprocess.TimeoutExpired) as exc:
                    cleanup_error = str(exc)
    ended = now()

    after = checksum_tree(inputs)
    time_txt = meta_dir / "time.txt"
    timing = parse_gnu_time(time_txt.read_text()) if time_txt.exists() else {}
    if timed_out:
        timing["elapsed_seconds"] = time.monotonic() - clock_start
    if timing.get("elapsed_seconds") is None:
        timing["elapsed_seconds"] = time.monotonic() - clock_start
    timing.setdefault("peak_rss_kib", None)
    artifacts = sorted(str(p.relative_to(out_dir)) for p in out_dir.rglob("*") if p.is_file())
    record = {
        "run_id": args.run_id,
        "image": image,
        "image_id": info["Id"],
        "tool": labels.get("bench.tool"),
        "tool_source": labels.get("org.opencontainers.image.source"),
        "tool_commit": labels.get("org.opencontainers.image.revision"),
        "redistributable": labels.get("bench.redistributable"),
        "command": cmd,
        "seed": args.seed,
        "settings": dict(s.split("=", 1) for s in args.setting),
        "thread_env": env,
        "limits": {"cpus": args.cpus, "memory": args.memory},
        "host": {"os": platform.system(), "arch": ARCH_ALIASES.get(platform.machine(), platform.machine()),
                 "docker_daemon_arch": daemon_arch},
        "container_arch": image_arch,
        "emulated": image_arch != daemon_arch,
        "started": started,
        "ended": ended,
        "exit_status": exit_status,
        **timing,
        "inputs": {"mounts": {str(p): f"/inputs/{p.name}" for p in inputs},
                   "checksums_before": before, "checksums_after": after,
                   "unchanged": before == after},
        "artifacts": artifacts,
        "docker_command": docker_cmd,
    }
    if args.timeout is not None:
        record["limits"]["timeout_seconds"] = args.timeout
    if daemonless:
        record["backend"] = backend
        # Not under `limits`: the runners refuse any record whose limits differ from the Docker keys.
        record["daemonless"] = {"enforcement": daemonless_enforcement(backend), "cpus_pinned": pinned_cores(args.cpus)}
        record["host"].update(cpu_model=cpu_model(), nproc=len(allowed_cpus()), node_cpus=os.cpu_count())
        if os.environ.get("SLURM_JOB_ID"):
            record["host"]["slurm_job_id"] = os.environ["SLURM_JOB_ID"]
        if sif:
            record["image_sif"] = sif
    if timed_out:
        record["exit_reason"] = "timeout"
    if timed_out and not daemonless:
        record["container_cleanup_exit_status"] = cleanup_exit_status
        if cleanup_error:
            record["container_cleanup_error"] = cleanup_error
    staged_record = run_dir / ".execution.json.tmp"
    staged_record.write_text(json.dumps(record, indent=2, allow_nan=False))
    staged_record.replace(run_dir / "execution.json")
    status = "ok" if exit_status == 0 and record["inputs"]["unchanged"] else "FAILED"
    print(f"[{status}] {args.run_id}: exit={exit_status} elapsed={timing.get('elapsed_seconds')}s "
          f"peak_rss={timing.get('peak_rss_kib')}KiB emulated={record['emulated']} -> {run_dir}/execution.json")
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
