#!/usr/bin/env bash
# Build benchmark images (linux/amd64) from envs/<image>/Dockerfile with sources pinned in
# envs/pins.json, then export what was actually installed to envs/<image>/lock/installed-*.txt
# and envs/<image>/lock/image.json.
# Usage: scripts/build_images.sh [image ...]   (default: all images)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PINS="python3 -I $ROOT/scripts/pins.py"
images=("$@"); [ ${#images[@]} -gt 0 ] || images=($($PINS list-images))
for img in "${images[@]}"; do
  dir="$ROOT/envs/$img"; tag="bench/$img:latest"
  echo "=== building $tag"
  # shellcheck disable=SC2046
  docker build --platform linux/amd64 $($PINS build-args "$img") -t "$tag" "$dir"
  run() { docker run --rm --platform linux/amd64 --entrypoint "" "$tag" sh -c "$1"; }
  run 'dpkg-query -W -f="\${Package}=\${Version}\n" 2>/dev/null' > "$dir/lock/installed-dpkg.txt" || true
  run 'command -v pip >/dev/null && pip freeze --all || true' > "$dir/lock/installed-pip.txt"
  run 'command -v Rscript >/dev/null && Rscript -e "ip<-installed.packages()[,c(\"Package\",\"Version\")];write.table(ip,row.names=FALSE,col.names=FALSE,quote=FALSE,sep=\"=\")" || true' \
    > "$dir/lock/installed-R.txt"
  run 'cat /opt/lock/fastbe-submodules.txt 2>/dev/null || true' > "$dir/lock/installed-submodules.txt"
  for f in "$dir"/lock/installed-*.txt; do [ -s "$f" ] || rm -f "$f"; done
  docker image inspect "$tag" | python3 -I -c '
import json, sys
i = json.load(sys.stdin)[0]
print(json.dumps({"tag": sys.argv[1], "image_id": i["Id"], "architecture": i["Architecture"],
  "created": i["Created"], "size_bytes": i["Size"], "labels": i["Config"].get("Labels") or {},
  "base": sys.argv[2]}, indent=2))' "$tag" "$(sed -n 's/^ARG BASE=//p' "$dir/Dockerfile" | head -1)" > "$dir/lock/image.json"
  if [ "$($PINS redistributable "$img")" = false ]; then
    echo "NOTE: $tag is LOCAL ONLY (unconfirmed licence) - do not push or redistribute."
  fi
done
