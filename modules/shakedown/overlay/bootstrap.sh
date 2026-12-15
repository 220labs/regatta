#!/usr/bin/env bash
# Synthetic node overlay; deliberately a folder, with no controller walk linked into it.
set -eu
exec python3 "$(dirname "$0")/render.py" "$@"
