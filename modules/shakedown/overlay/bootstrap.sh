#!/usr/bin/env bash
# Synthetic node or environment overlay: --config, --hooks, --schedule, --check.
set -eu
exec python3 "$(dirname "$0")/render.py" "$@"
