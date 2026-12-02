#!/usr/bin/env python3
"""Assemble reports/foundation_status.md from pins, image locks, execution records,
acquisition and collection inventories, and the D3 eligibility audit.

  python3 -I scripts/foundation_status.py
"""
import csv
import datetime as dt
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = [  # (image, run ids that constitute its official-example check)
    ("inspect", ["inspect-readers"]),
    ("pairtree", ["pairtree-example", "clustervars-example"]),
    ("conipher", ["conipher-example"]),
    ("phyclone", ["phyclone-example-run", "phyclone-example-summaries"]),
    ("fastbe", ["fastbe-example"]),
    ("orchard", ["orchard-example", "orchard-example-besttree"]),
    ("pyclone-vi", ["pyclone-vi-example"]),
    ("pearsim", ["pearsim-example"]),
    ("tracerx-sim", ["tracerx-sim-example-a", "tracerx-sim-example-b"]),
]


def load(p):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else None


def main():
    pins = load(ROOT / "envs" / "pins.json")
    lines = [f"# Foundation Status: prepare-benchmark-environments-and-data",
             "", f"Generated {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')} by "
             "`scripts/foundation_status.py`.", ""]
    blockers = []

    lines += ["## Software versions", "",
              "| Image | Sources (commit) | Licence | Redistributable | Image ID | Size |", "|---|---|---|---|---|---|"]
    for img, spec in pins["images"].items():
        meta = load(ROOT / "envs" / img / "lock" / "image.json") or {}
        srcs = "<br>".join(f"{s} `{pins['sources'][s]['commit'][:10]}` ({pins['sources'][s]['describe']})"
                           for s in spec["sources"]) or "base + lock only"
        lic = "<br>".join(pins["sources"][s]["licence"] for s in spec["sources"]) or "-"
        lines.append(f"| `{img}` | {srcs} | {lic} | {'yes' if spec['redistributable'] else '**no (local only)**'} | "
                     f"`{meta.get('image_id', 'not built')[7:19]}` | {meta.get('size_bytes', 0) / 1e9:.2f} GB |")
        if not meta:
            blockers.append(f"Image `{img}` has not been built.")
    lines += ["", "Locked package sets live in `envs/<image>/lock/` (`requirements.txt`/`conda-explicit.txt` "
              "inputs; `installed-*.txt` exports). Base images are digest-pinned in each Dockerfile.", ""]

    lines += ["## Official examples (execution records)", "",
              "| Image | Run | Exit | Inputs unchanged | Elapsed (s) | Peak RSS (MiB) | CPUs | Emulated | Seed |",
              "|---|---|---|---|---|---|---|---|---|"]
    any_emulated = False
    for img, runs in EXAMPLES:
        for r in runs:
            rec = load(ROOT / "runs" / r / "execution.json")
            if not rec:
                lines.append(f"| `{img}` | `{r}` | not run | | | | | | |")
                blockers.append(f"Example run `{r}` ({img}) missing.")
                continue
            ok = rec["exit_status"] == 0 and rec["inputs"]["unchanged"]
            any_emulated |= rec["emulated"]
            rss = rec.get("peak_rss_kib")
            lines.append(f"| `{img}` | `{r}` | {rec['exit_status']} | {rec['inputs']['unchanged']} | "
                         f"{rec.get('elapsed_seconds')} | {rss / 1024:.0f} | {rec['limits']['cpus']} | "
                         f"{rec['emulated']} | {rec.get('seed')} |" if rss else
                         f"| `{img}` | `{r}` | {rec['exit_status']} | {rec['inputs']['unchanged']} | | | | | |")
            if not ok:
                blockers.append(f"Example run `{r}` ({img}) failed.")
    if any_emulated:
        lines += ["", "> Timings above were measured under linux/amd64 emulation on an Apple Silicon "
                  "development host. They validate installation only and must not be used to set "
                  "resource limits, B, or per-cell tumour counts."]
        blockers.append("Re-measure example and pilot timings on the native x86-64 Linux benchmark host.")
    lines.append("")

    requests = (load(ROOT / "manifests/sources.json") or {}).get("licence_requests", {})
    lines += ["## Upstream licence confirmation", ""]
    for tool, request in requests.items():
        lines.append(f"- **{tool}**: requested {request['request_date']} ({request['timezone']}) via "
                     f"[{request['channel']}]({request['url']}); {request['status']}. "
                     + ("Confirmation is deferred to the user (decision "
                        f"{request['decision']['date']}) and is not an open gate. "
                        if request.get("status") == "deferred_user_follow_up" else "")
                     + "Image and derived artifacts remain local-only pending written confirmation.")
    lines.append("")

    lines += ["## Dataset acquisition", "",
              "| Collection | File | Role | Status | Size (MB) | MD5 verified | Licence / usage |",
              "|---|---|---|---|---|---|---|"]
    inv = ROOT / "reports" / "acquisition_inventory.tsv"
    if inv.exists():
        for r in csv.DictReader(open(inv), delimiter="\t"):
            verified = "yes" if r["md5"] else "-"
            lines.append(f"| {r['collection']} | `{r['filename']}` | {r['role']} | {r['action']} | "
                         f"{int(r['size']) / 1e6:.1f} | {verified} | {r['licence']}: {r['usage']} |")
            if r["action"].startswith("failed") or r["action"] == "planned":
                blockers.append(f"Asset {r['filename']} not acquired ({r['action']}).")
    else:
        blockers.append("Acquisition inventory missing.")
    lines.append("")

    summ = load(ROOT / "reports" / "inventory_summary.json") or {}
    lines += ["## Collection inventories", ""]
    for c, s in summ.items():
        lines.append(f"- **{c}**: {s['cases']} cases; files by role {s['files_by_role']}; "
                     f"cases by unit {s['cases_by_unit']}; checks {s['checks']} → {'OK' if s['ok'] else 'FAILED'}")
        if not s["ok"]:
            blockers.append(f"{c} inventory checks failed.")
    lines.append("")

    d3 = load(ROOT / "reports" / "d3_eligibility.json")
    lines += ["## D3 eligibility", ""]
    if d3:
        lines.append(f"Decision: **{d3['decision']}**. Protocol §7.6 contingency: "
                     f"**{'activated' if d3['contingency_7_6_activated'] else 'not activated'}**. "
                     f"See `reports/d3_eligibility.md`.")
        lines += [f"- {k}: {'pass' if v['pass'] else 'FAIL'} ({v['evidence']})" for k, v in d3["criteria"].items()]
    else:
        lines.append("Not yet audited.")
        blockers.append("D3 eligibility audit not run.")
    lines.append("")

    deferred = {tool for tool, request in requests.items() if request.get("status") == "deferred_user_follow_up"}
    blockers += [
        *(["fastBE licence is not stated in its repository; the `fastbe` image is local-only until confirmed."]
          if "fastBE" not in deferred else []),
        *(["pearsim has no licence file; the `pearsim` image is local-only until confirmed."]
          if "pearsim" not in deferred else []),
        "CONIPHER runs R 4.0.2 (every bioconda `conipher` build requires R < 4.1), not the README's R 4.1.3.",
        "Upstream pearsim fails for `G=0` and with `--write-numpy`; fresh-simulation work must handle this "
        "before generating `G=0` cells.",
    ]
    lines += ["## Remaining blockers and follow-ups", ""] + [f"- {b}" for b in dict.fromkeys(blockers)] + [""]
    out = ROOT / "reports" / "foundation_status.md"
    out.write_text("\n".join(lines))
    print(f"wrote {out} ({len(blockers)} blockers)")


if __name__ == "__main__":
    main()
