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
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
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
        "user_seconds": float(grab("User time (seconds)") or "nan"),
        "system_seconds": float(grab("System time (seconds)") or "nan"),
        "peak_rss_kib": int(rss) if rss else None,
        "percent_cpu": grab("Percent of CPU this job got"),
        "time_exit_status": int(grab("Exit status") or -1),
    }


def docker_json(*args) -> object:
    return json.loads(subprocess.run(["docker", *args], check=True, capture_output=True,
                                     text=True).stdout)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", required=True, help="image short name (bench/<name>:latest) or full ref")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--input", action="append", default=[], type=Path, help="host path, mounted read-only")
    ap.add_argument("--seed", type=int, help="recorded; also exported as BENCH_SEED")
    ap.add_argument("--cpus", default="1")
    ap.add_argument("--memory", default="6g")
    ap.add_argument("--workdir", default="/out")
    ap.add_argument("--setting", action="append", default=[], metavar="KEY=VALUE",
                    help="tool settings to record (chains, processes, beam width, ...)")
    ap.add_argument("--force", action="store_true", help="replace an existing run directory")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args(argv)
    cmd = args.cmd[1:] if args.cmd[:1] == ["--"] else args.cmd
    if not cmd:
        ap.error("no command given after --")

    image = args.image if ("/" in args.image or ":" in args.image) else f"{IMAGE_PREFIX}/{args.image}:latest"
    run_dir = ROOT / "runs" / args.run_id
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

    info = docker_json("image", "inspect", image)[0]
    daemon_arch = ARCH_ALIASES.get(subprocess.run(["docker", "info", "--format", "{{.Architecture}}"],
                                                  capture_output=True, text=True).stdout.strip(), "unknown")
    image_arch = ARCH_ALIASES.get(info.get("Architecture", ""), info.get("Architecture"))
    labels = (info.get("Config") or {}).get("Labels") or {}

    env = dict(THREAD_ENV)
    if args.seed is not None:
        env["BENCH_SEED"] = str(args.seed)
    docker_cmd = ["docker", "run", "--rm", "--platform", f"linux/{image_arch}",
                  "--cpus", args.cpus, "--memory", args.memory, "--memory-swap", args.memory,
                  "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
                  "-e", "NUMBA_CACHE_DIR=/tmp/numba", "-e", "MPLCONFIGDIR=/tmp/mpl",
                  "-v", f"{out_dir}:/out", "-v", f"{meta_dir}:/meta", "-w", args.workdir]
    for p in inputs:
        docker_cmd += ["-v", f"{p}:/inputs/{p.name}:ro"]
    for k, v in env.items():
        docker_cmd += ["-e", f"{k}={v}"]
    docker_cmd += [image, "/usr/bin/time", "-v", "-o", "/meta/time.txt", *cmd]

    started = now()
    with open(meta_dir / "stdout.log", "wb") as so, open(meta_dir / "stderr.log", "wb") as se:
        proc = subprocess.run(docker_cmd, stdout=so, stderr=se)
    ended = now()

    after = checksum_tree(inputs)
    time_txt = meta_dir / "time.txt"
    timing = parse_gnu_time(time_txt.read_text()) if time_txt.exists() else {}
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
        "exit_status": proc.returncode,
        **timing,
        "inputs": {"mounts": {str(p): f"/inputs/{p.name}" for p in inputs},
                   "checksums_before": before, "checksums_after": after,
                   "unchanged": before == after},
        "artifacts": artifacts,
        "docker_command": docker_cmd,
    }
    (run_dir / "execution.json").write_text(json.dumps(record, indent=2))
    status = "ok" if proc.returncode == 0 and record["inputs"]["unchanged"] else "FAILED"
    print(f"[{status}] {args.run_id}: exit={proc.returncode} elapsed={timing.get('elapsed_seconds')}s "
          f"peak_rss={timing.get('peak_rss_kib')}KiB emulated={record['emulated']} -> {run_dir}/execution.json")
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
