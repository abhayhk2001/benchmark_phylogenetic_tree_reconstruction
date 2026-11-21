#!/usr/bin/env python3
"""Query envs/pins.json from shell scripts.

  pins.py commit <source>          -> commit SHA
  pins.py repo <source>            -> repository URL
  pins.py build-args <image>       -> --build-arg KEY=VALUE ... for docker build
  pins.py redistributable <image>  -> true|false
  pins.py list-sources | list-images
"""
import json
import re
import sys
from pathlib import Path

PINS = json.loads((Path(__file__).resolve().parent.parent / "envs" / "pins.json").read_text())


def arg_name(source: str) -> str:
    return re.sub(r"[^A-Z0-9]", "_", source.upper())


def main(argv):
    cmd, *rest = argv
    if cmd == "commit":
        print(PINS["sources"][rest[0]]["commit"])
    elif cmd == "repo":
        print(PINS["sources"][rest[0]]["repo"])
    elif cmd == "build-args":
        out = []
        for s in PINS["images"][rest[0]]["sources"]:
            src = PINS["sources"][s]
            out += ["--build-arg", f"{arg_name(s)}_REPO={src['repo']}",
                    "--build-arg", f"{arg_name(s)}_COMMIT={src['commit']}"]
        print(" ".join(out))
    elif cmd == "redistributable":
        print(str(PINS["images"][rest[0]]["redistributable"]).lower())
    elif cmd == "list-sources":
        print("\n".join(PINS["sources"]))
    elif cmd == "list-images":
        print("\n".join(PINS["images"]))
    else:
        sys.exit(f"unknown command {cmd}")


if __name__ == "__main__":
    main(sys.argv[1:])
