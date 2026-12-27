#!/usr/bin/env bash
# Real scratch git histories; alarm calls and process census stand-ins only.
set -eu
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/user" "$T/config"
export HOME="$T/user" REGATTA_CONFIG="$T/config" GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
export PYTHONDONTWRITEBYTECODE=1
python3 "$(dirname "$0")/health_ff_test.py"
