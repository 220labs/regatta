#!/usr/bin/env bash
# Shared-builder placement: scratch HOME/config, no fleet, vendor CLI or live registry.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/shared-builders.XXXXXX")
[ -n "$T" ] || exit 2
T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
export PYTHONPYCACHEPREFIX="$T/pycache"   # before the next line, which fills it
. "$D/config_fixture.sh"; fixture_config "$T/config" || exit 2
unset $(compgen -v | grep '^DISPATCH_' || true)
unset AUTOFINISH_HOST BERTH_HOST CLAUDE_CONFIG_DIR SKIPPER_SCOPE HARNESS_HOST
export HOME="$T/hm" CLAUDE_REPOS_JSON="$T/registry.json"
export REGATTA_DRIVE_LIMITS=off
mkdir -p "$HOME"
python3 "$D/test_shared_builders.py" "$D/../bin" "$T" "$@"
