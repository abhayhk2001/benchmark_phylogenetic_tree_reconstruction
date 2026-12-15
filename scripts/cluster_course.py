#!/usr/bin/env python3
"""Course-scope PhyClone + CONIPHER runs on a Slurm cluster (headless port of the Colab notebook).

  python3 -I scripts/cluster_course.py list [--group eval|pilot-phyclone|pilot-conipher|session0|score]
  python3 -I scripts/cluster_course.py images --store STORE        # once: build SIFs from the bundle archives
  python3 -I scripts/cluster_course.py run --shard SHARD --store STORE [--attempt N]
  python3 -I scripts/cluster_course.py status --store STORE [--pending] [--group GROUP]

STORE holds:
  bundle/           course_bundle.tar, bundle_manifest.json, images/ (from course_bundle.py)
  sif/              <image>.sif built from bundle/images/<image>.tar, plus a <image>.sif.json sidecar
                    holding the archive's image ID, the SIF sha256, size and mtime
  work/<shard>/     one checkout per shard. Runners write shared files (results records,
                    budget scans), so two shards never share a checkout.
  shards/           <shard>-a<N>.started, <shard>-a<N>.tar, stats-<shard>-a<N>/, then
                    <shard>-a<N>.receipt.json, written last
  stats-score/      course_stats.csv and course_tables.md from the `score` shard

A shard's checkout persists across attempts. An attempt cut off by the walltime is
resubmitted: the next attempt moves partial run dirs (no execution.json) aside, and the
runners reuse completed and classified outcomes, so only pending jobs run. Scientific
failures are never rerun. The attempt number defaults to one more than the last
started attempt. Every run uses the Apptainer backend (BENCH_BACKEND=apptainer).
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import course_bundle
import run_in_env

ROOT = Path(__file__).resolve().parent.parent
# The Pairtree-sim cases have no v2 outcomes in manifests/input_policy_v2.json, so an eval shard for
# them would only fail ("undeclared v2 requalification case"). K30-first8 still runs as the hard pilot.
EVAL_CASES = tuple(case for case in course_bundle.D1_CASES if "Pairtree-sim" not in case) + course_bundle.D2_CASES
PILOT_CASES = {"nonoise": "D1-CONIPHER_No-Noise-LTXSIM001",
               "hard": "D1-Pairtree-sim_K30_S10_T1000_M3000_run1-first8"}
SEED_BUNDLES = (1, 2, 3, 4, 5)
TOOLS = ("phyclone", "conipher")
IMAGES = course_bundle.IMAGES
UNIT_TESTS = ("test_run_in_env", "test_run_in_env_udocker", "test_run_phyclone", "test_run_conipher",
              "test_course_stats", "test_course_bundle", "test_cluster_course", "test_phyclone_native",
              "test_conipher_adapter", "test_evaluate")
TIMEOUT_SLEEP = "3607"  # an unusual duration, so a surviving forced-timeout process is easy to find
SANDBOX_MESSAGE = "temporary sandbox"  # Apptainer unpacks the SIF on every exec when it cannot mount it
# Each concurrent probe writes its own /tmp/probe, waits, and must read back its own value.
PROBE = ("import sys, time, phyclone; open('/tmp/probe', 'w').write(sys.argv[1]); time.sleep(5); "
         "assert open('/tmp/probe').read() == sys.argv[1], 'shared /tmp'")


def shards(group=None):
    groups = {
        "session0": ["session0"],
        "eval": [f"eval-{case}" for case in EVAL_CASES],
        **{f"pilot-{tool}": [f"pilot-{tool}-{label}-b{bundle}" for label in PILOT_CASES for bundle in SEED_BUNDLES]
           for tool in TOOLS},
        "score": ["score"],
    }
    if group is not None:
        return groups[group]
    return [shard for names in groups.values() for shard in names]


def commands(shard, attempt, python=sys.executable):
    """The shard's commands, run in order from the checkout. A tuple entry runs its commands concurrently."""
    py = [python, "-I"]
    if shard == "session0":
        wrap = [*py, "scripts/run_in_env.py", "--image", "phyclone"]
        return [
            # Not -I: unittest imports the test modules from the tests/ working directory.
            [python, "-m", "unittest", *UNIT_TESTS],
            [*py, "scripts/run_conipher.py", "example-parity"],
            ["bash", "envs/phyclone/example.sh"],
            # Forced timeout: must leave a record with exit_reason=timeout and no surviving process.
            [*wrap, "--run-id", f"course-timeout-check-a{attempt}", "--timeout", "5", "--", "sleep", TIMEOUT_SLEEP],
            tuple([*wrap, "--run-id", f"course-concurrency-{n}-a{attempt}", "--", "python", "-c", PROBE, str(n)]
                  for n in (1, 2)),
        ]
    if shard.startswith("eval-"):
        case = shard[len("eval-"):]
        return [[*py, "scripts/input_policy_panel.py", "run", "--tool", "phyclone", "--tool", "conipher",
                 "--case", case, "--workers", "1"]]
    match = re.fullmatch(r"pilot-(phyclone|conipher)-(\w+)-b(\d+)", shard)
    if match and match[2] in PILOT_CASES:
        return [[*py, f"scripts/run_{match[1]}.py", "pilot", "--input-policy", "v2",
                 "--case", PILOT_CASES[match[2]], "--seed-bundle", match[3]]]
    if shard == "score":
        return [[*py, "scripts/course_stats.py", "score"]]
    raise ValueError(f"unknown shard: {shard}")


def sha256(path):
    return course_bundle.sha256(path)


def build_images(store, images=IMAGES):
    """Build each SIF from its pinned `docker save` archive and write the sidecar run_in_env.py checks."""
    binary = run_in_env.apptainer_binary()
    if binary is None:
        raise SystemExit("apptainer is not on PATH (try `module load apptainer`)")
    version = subprocess.run([binary, "--version"], capture_output=True, text=True).stdout.strip()
    (store / "sif").mkdir(exist_ok=True)
    tmp = store / "tmp"
    tmp.mkdir(exist_ok=True)
    for image in images:
        archive, sif = store / "bundle/images" / f"{image}.tar", store / "sif" / f"{image}.sif"
        sidecar = sif.with_name(sif.name + ".json")
        image_id = run_in_env.archive_identity(archive)["Id"]
        if sidecar.exists():
            try:
                run_in_env.sif_image(image, image_id)  # BENCH_SIF_DIR is set by the caller
                print(f"{sif} is current", flush=True)
                continue
            except ValueError as stale:
                print(f"rebuilding: {stale}", flush=True)
        built = subprocess.run([binary, "build", "--force", str(sif), f"docker-archive://{archive}"]).returncode == 0
        if not built:
            # Fall back to the flattened OCI layout (same layers, simpler index) used for udocker.
            copy = tmp / f"oci-{image}.tar"
            course_bundle.udocker_archive(archive, copy)
            try:
                subprocess.run([binary, "build", "--force", str(sif), f"oci-archive://{copy}"], check=True)
            finally:
                copy.unlink(missing_ok=True)
        stat = sif.stat()
        sidecar.write_text(json.dumps({"image_id": image_id, "archive": archive.name, "sif_sha256": sha256(sif),
                                       "size": stat.st_size, "mtime_ns": stat.st_mtime_ns,
                                       "built_by": version}, indent=2) + "\n")
        print(f"built {sif} from {image_id}", flush=True)
    return 0


def backend_env(store):
    return {**os.environ, "BENCH_BACKEND": "apptainer", "BENCH_IMAGE_ARCHIVES": str(store / "bundle/images"),
            "BENCH_SIF_DIR": str(store / "sif")}


def runtime_facts(shard, attempt):
    meminfo = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines()) \
        if Path("/proc/meminfo").exists() else {}
    slurm = {key: os.environ[key] for key in ("SLURM_JOB_ID", "SLURM_ARRAY_JOB_ID", "SLURM_ARRAY_TASK_ID",
                                               "SLURM_JOB_PARTITION", "SLURM_CPUS_PER_TASK", "SLURM_MEM_PER_NODE",
                                               "SLURM_MEM_PER_CPU") if key in os.environ}
    return {"shard": shard, "attempt": attempt, "hostname": socket.gethostname(), "machine": platform.machine(),
            "nproc": len(run_in_env.allowed_cpus()), "node_cpus": os.cpu_count(), "cpu_model": run_in_env.cpu_model(),
            "MemTotal": meminfo.get("MemTotal", "").strip() or None,
            "SwapTotal": meminfo.get("SwapTotal", "").strip() or None, "slurm": slurm}


def checkout(store, shard):
    """Unpack and verify the bundle into work/<shard> once; later attempts reuse the checkout."""
    bundle, work = store / "bundle", store / "work" / shard
    marker = work / ".course-checkout.json"
    manifest_digest = sha256(bundle / "bundle_manifest.json")
    if marker.exists():
        if json.loads(marker.read_text())["bundle_manifest_sha256"] != manifest_digest:
            raise ValueError(f"{work} was unpacked from a different bundle; use a new STORE")
        return work
    if work.exists():  # no marker: an interrupted unpack, which never started a run
        shutil.rmtree(work)
    work.mkdir(parents=True)
    with tarfile.open(bundle / "course_bundle.tar") as tar:
        if sys.version_info >= (3, 12):
            tar.extractall(work, filter="data")
        else:
            tar.extractall(work)
    print(f"verified {course_bundle.verify(bundle, work)} files in {work}", flush=True)
    marker.write_text(json.dumps({"bundle_manifest_sha256": manifest_digest}) + "\n")
    return work


def move_partial_runs(work, attempt):
    """Interrupted runs leave dirs without execution.json; run_in_env.py refuses to reuse them."""
    moved = []
    runs = work / "runs"
    if not runs.is_dir():
        return moved
    aside = work / f"retained-partial-a{attempt}"
    for run in sorted(runs.iterdir()):
        if (run / "meta").is_dir() and not (run / "execution.json").exists():
            aside.mkdir(exist_ok=True)
            shutil.move(str(run), aside / run.name)
            moved.append(run.name)
            print("moved aside partial run", run.name, flush=True)
    return moved


def run_dirs(work):
    runs = work / "runs"
    return sorted(p.name for p in runs.iterdir() if p.is_dir() and p.name != "course-shards") if runs.is_dir() else []


def new_listing(work, shard, attempt):
    """Run dirs that no earlier attempt of this shard listed; the current attempt is credited with them."""
    listed = set()
    for path in (work / "runs/course-shards").glob(f"{shard}-a*.txt"):
        if path.stem != f"{shard}-a{attempt}":
            listed.update(path.read_text().split())
    return [name for name in run_dirs(work) if name not in listed]


def attempt_number(path):
    return int(re.search(r"-a(\d+)\.(?:started|receipt\.json|tar|txt)$", path.name).group(1))


def started_attempts(store, shard):
    return sorted(attempt_number(p) for p in (store / "shards").glob(f"{shard}-a*.started")
                  if re.fullmatch(rf"{re.escape(shard)}-a\d+\.started", p.name))


def receipts(store, shard="*"):
    found = [p for p in (store / "shards").glob(f"{shard}-a*.receipt.json")
             if shard != "*" or not p.name.startswith("score-")]
    if shard != "*":
        found = [p for p in found if re.fullmatch(rf"{re.escape(shard)}-a\d+\.receipt\.json", p.name)]
    return sorted(found, key=attempt_number)


def restore(store, work):
    """Score: merge every receipt-verified shard archive; later attempts replace whole run dirs."""
    restored = 0
    (work / "runs/course-shards").mkdir(parents=True, exist_ok=True)
    for receipt in receipts(store):
        meta = json.loads(receipt.read_text())
        archive = store / "shards" / meta["archive"]
        if sha256(archive) != meta["sha256"]:
            raise ValueError(f"{archive} does not match its receipt")
        with tempfile.TemporaryDirectory(dir=store) as tmp, tarfile.open(archive) as tar:
            if sys.version_info >= (3, 12):
                tar.extractall(tmp, filter="data")
            else:
                tar.extractall(tmp)
            for item in sorted((Path(tmp) / "runs").iterdir()):
                target = work / "runs" / item.name
                if item.name == "course-shards":  # per-shard run lists accumulate across shards
                    shutil.copytree(item, target, dirs_exist_ok=True)
                    continue
                if target.is_dir():
                    shutil.rmtree(target)
                shutil.move(str(item), target)
        restored += 1
        print("restored", archive.name, flush=True)
    return restored


def execute(command, cwd, env):
    """Run one command (or a tuple of concurrent commands); return a list of {command, exit, seconds}."""
    group = list(command) if isinstance(command, tuple) else [command]
    started = time.time()
    print("$", " | ".join(" ".join(map(str, c)) for c in group), flush=True)
    procs = [subprocess.Popen(list(map(str, c)), cwd=cwd, env=env) for c in group]
    statuses = [proc.wait() for proc in procs]
    seconds = round(time.time() - started, 1)
    for c, status in zip(group, statuses):
        print(f"exit={status} after {seconds:.0f}s: {' '.join(map(str, c[2:5]))}", flush=True)
    return [{"command": list(map(str, c)), "exit": status, "seconds": seconds} for c, status in zip(group, statuses)]


def run_shard(store, shard, attempt=None):
    store = store.resolve()
    (store / "shards").mkdir(parents=True, exist_ok=True)
    lock_path = store / "shards" / f"{shard}.lock"
    with open(lock_path, "w") as lock:
        try:
            fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno in (errno.EAGAIN, errno.EACCES):
                raise SystemExit(f"shard {shard} is already running (lock {lock_path})")
            raise  # e.g. ENOLCK on a filesystem without locks: show the real error
        return _run_locked(store, shard, attempt)


def _run_locked(store, shard, attempt):
    if shard != "score" and run_in_env.apptainer_binary() is None:  # checked before an attempt is recorded
        raise SystemExit("apptainer is not on PATH; load its module (cluster/setup.sh records it)")
    if attempt is None:
        attempt = max(started_attempts(store, shard), default=0) + 1
    if (store / "shards" / f"{shard}-a{attempt}.receipt.json").exists():
        raise SystemExit(f"{shard} attempt {attempt} already has a receipt")
    runtime = runtime_facts(shard, attempt)
    (store / "shards" / f"{shard}-a{attempt}.started").write_text(json.dumps(runtime, indent=2) + "\n")
    print(json.dumps(runtime, indent=2), flush=True)

    work = checkout(store, shard)
    (work / "runs").mkdir(exist_ok=True)
    if shard == "score":
        restore(store, work)
    moved = move_partial_runs(work, attempt)
    env = backend_env(store)
    executed = []
    for command in commands(shard, attempt):
        unit_tests = not isinstance(command, tuple) and command[1:3] == ["-m", "unittest"]
        # Unit tests run without any BENCH_* variable: the Docker-path tests keep testing the Docker
        # path, and the fixtures never see the real $STORE/sif or bundle images.
        command_env = {k: v for k, v in env.items() if not k.startswith("BENCH_")} if unit_tests else env
        executed += execute(command, work / "tests" if unit_tests else work, command_env)

    if shard == "score":
        output = store / "stats-score"
        subprocess.run([sys.executable, "-I", str(work / "scripts/course_stats.py"), "collect", "--root", str(work),
                        "--output", str(output)], check=True)
        (output / f"score-a{attempt}.json").write_text(json.dumps(
            {"runtime": runtime, "commands": executed, "restored_receipts": len(receipts(store))}, indent=2) + "\n")
        print(f"score written to {output}")
        return int(any(item["exit"] for item in executed))

    # Export: listing, stats, archive of every run dir; the receipt is written last.
    listing_dir = work / "runs/course-shards"
    listing_dir.mkdir(exist_ok=True)
    new = new_listing(work, shard, attempt)
    (listing_dir / f"{shard}-a{attempt}.txt").write_text("".join(f"{name}\n" for name in new))
    (listing_dir / f"{shard}-a{attempt}.runtime.json").write_text(json.dumps(runtime, indent=2) + "\n")
    stats = store / "shards" / f"stats-{shard}-a{attempt}"
    subprocess.run([sys.executable, "-I", str(work / "scripts/course_stats.py"), "collect", "--root", str(work),
                    "--output", str(stats)], check=True)
    name = f"{shard}-a{attempt}.tar"
    staged = store / "shards" / f".{name}.tmp"
    with tarfile.open(staged, "w") as tar:
        for run in [*run_dirs(work), "course-shards"]:
            tar.add(work / "runs" / run, arcname=f"runs/{run}")
    staged.replace(store / "shards" / name)
    receipt = {"archive": name, "sha256": sha256(store / "shards" / name), "runs": len(run_dirs(work)),
               "new_runs": len(new), "moved_partial": moved, "commands": executed, "runtime": runtime}
    if shard == "session0":
        receipt["gate_problems"] = session0_gate(work, attempt, executed)
    staged_receipt = store / "shards" / f".{shard}-a{attempt}.receipt.json.tmp"
    staged_receipt.write_text(json.dumps(receipt, indent=2) + "\n")
    staged_receipt.replace(store / "shards" / f"{shard}-a{attempt}.receipt.json")
    print(f"exported {len(run_dirs(work))} run dirs ({len(new)} new) to {store / 'shards' / name}")
    if shard == "session0":
        for problem in receipt["gate_problems"]:
            print("SESSION0 GATE FAILED:", problem)
        print("SESSION0 GATE", "FAILED" if receipt["gate_problems"] else "PASSED")
        return int(bool(receipt["gate_problems"]))
    return 0  # runners exit 1 when an outcome failed scientifically; that is a result, not a shard failure


def surviving_timeout_processes():
    """PIDs of this user's forced-timeout `sleep` that outlived the process-group kill (then killed)."""
    found = subprocess.run(["pgrep", "-u", str(os.getuid()), "-f", f"sleep {TIMEOUT_SLEEP}"],
                           capture_output=True, text=True).stdout.split()
    if found:
        subprocess.run(["pkill", "-u", str(os.getuid()), "-f", f"sleep {TIMEOUT_SLEEP}"])
    return found


def session0_gate(work, attempt, executed):
    """Problems that fail Session 0.

    Every command exits 0, except the forced timeout, which exits 1, leaves exit_reason=timeout
    and no surviving process. No run may show Apptainer unpacking the SIF into a sandbox.
    """
    timeout_id = f"course-timeout-check-a{attempt}"
    problems = []
    for item in executed:
        expected = 1 if timeout_id in item["command"] else 0
        if item["exit"] != expected:
            problems.append(f"exit {item['exit']} (expected {expected}): {' '.join(item['command'][2:6])}")
    record = work / "runs" / timeout_id / "execution.json"
    if not record.exists() or json.loads(record.read_text()).get("exit_reason") != "timeout":
        problems.append(f"{timeout_id}: no record with exit_reason=timeout")
    survivors = surviving_timeout_processes()
    if survivors:
        problems.append(f"{timeout_id}: container process survived the timeout kill (pids {', '.join(survivors)})")
    for log in sorted((work / "runs").glob("*/meta/stderr.log")):
        if SANDBOX_MESSAGE in log.read_text(errors="replace"):
            problems.append(f"{log.parent.parent.name}: Apptainer converts the SIF to a sandbox on every run; "
                            "build sandbox images instead")
            break
    return problems


def outcome_counts(work):
    validated = failed = 0
    for path in (work / "runs").glob("*/result.json") if (work / "runs").is_dir() else ():
        try:
            record = json.loads(path.read_text())
        except ValueError:
            continue
        if record.get("failure_class") is None:
            validated += 1
        else:
            failed += 1
    return validated, failed


def status(store, group=None, pending_only=False):
    store = store.resolve()
    rows = []
    for shard in shards(group):
        if shard == "score":
            continue
        started = started_attempts(store, shard)
        done = receipts(store, shard)
        complete = bool(done) and (not started or attempt_number(done[-1]) == started[-1])
        if pending_only:
            if not complete:
                print(shard)
            continue
        validated, failed = outcome_counts(store / "work" / shard)
        rows.append((shard, started[-1] if started else "-", attempt_number(done[-1]) if done else "-",
                     "done" if complete else ("pending" if not started else "running?"), validated, failed))
    if not pending_only:
        print(f"{'shard':72} {'started':>7} {'receipt':>7} {'state':>10} {'valid':>5} {'failed':>6}")
        for row in rows:
            print(f"{row[0]:72} {row[1]!s:>7} {row[2]!s:>7} {row[3]:>10} {row[4]:>5} {row[5]:>6}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("list", "images", "run", "status"))
    parser.add_argument("--group", choices=("session0", "eval", "pilot-phyclone", "pilot-conipher", "score"))
    parser.add_argument("--shard")
    parser.add_argument("--store", type=Path, help="course store (bundle/, work/, shards/)")
    parser.add_argument("--attempt", type=int, help="default: one more than the last started attempt")
    parser.add_argument("--pending", action="store_true", help="status: print only shards without a current receipt")
    args = parser.parse_args(argv)
    if args.action == "list":
        print("\n".join(shards(args.group)))
        return 0
    if args.store is None:
        parser.error(f"{args.action} requires --store")
    if args.store.resolve().is_relative_to(ROOT):
        parser.error("the store must live outside the benchmarking checkout")
    if args.action == "images":
        store = args.store.resolve()
        os.environ.update({k: v for k, v in backend_env(store).items() if k.startswith("BENCH_")})
        return build_images(store)
    if args.action == "status":
        return status(args.store, args.group, args.pending)
    if args.shard not in shards():
        parser.error(f"unknown shard {args.shard!r}; see `list`")
    return run_shard(args.store, args.shard, args.attempt)


if __name__ == "__main__":
    sys.exit(main())
