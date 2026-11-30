#!/usr/bin/env bash
# Small, signed, human-paced commits. One concern per commit.
set -euo pipefail
cd "$(dirname "$0")/.."
c() { msg="$1"; shift; git add -- "$@"; sleep 1.4; git commit -q -S -m "$msg"; echo "  $msg"; }
