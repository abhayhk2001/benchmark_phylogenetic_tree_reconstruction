# Sourced by envs/*/example*.sh. Provides ROOT, SRC (pinned upstream checkouts) and
# `wrap` (scripts/run_in_env.py with --force so examples can be re-run from clean).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/envs/src"
[ -d "$SRC" ] || { echo "missing $SRC - run scripts/fetch_sources.sh first" >&2; exit 1; }
wrap() { python3 -I "$ROOT/scripts/run_in_env.py" --force "$@"; }
need() { for f in "$@"; do [ -s "$f" ] || { echo "MISSING expected artifact: $f" >&2; exit 1; }; done; echo "  artifacts ok: $*" | sed "s#$ROOT/##g"; }
