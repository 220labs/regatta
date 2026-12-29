#!/usr/bin/env bash
# early-redesign S27: vendorredesign.promote's cases (test_vendor_promote.py) in a temp root, HOME and config dir of their
# own; words after the script's name pick cases.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/test-vendor-promote.XXXXXX"); T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
export HOME="$T/home" REGATTA_CONFIG="$T/config" PYTHONPYCACHEPREFIX="$T/pycache"
mkdir -p "$HOME" "$T/config"
python3 "$D/test_vendor_promote.py" "$D/../bin" "$T" "$@"
