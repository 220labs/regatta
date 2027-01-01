#!/usr/bin/env bash
# The pictures on a finished ship's card and the numbers of its goals (bin/day_figures.py;
# docs/daily-report-v3-2026-12-29.md, part B): day_figures_cases.py, on a fixture checkout. keel's drawing and Chrome are
# stand-ins, so it runs on Linux with no browser; the stand-in Chrome fetches the page through the module's own server, and
# keel's real safe_svg cleans the fixtures' pictures. No network, no model.
#   bash modules/helm/tests/test_day_figures.sh
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"
TD="$(cd "$(dirname "$0")" && pwd)"
R="$(cd "$TD/../../.." && pwd)"
export REGATTA_HOME="$R"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
. "$TD/config_fixture.sh"; fixture_config "$T/config"
export PLAN_CACHE_DIR="$T/cache" HOME="$T/h"
unset CLAUDE_CONFIG_DIR KEEL_CHROME KEEL_CACHE_DIR XDG_CACHE_HOME
mkdir -p "$HOME"

if python3 -B "$TD/day_figures_cases.py" "$T" "$B"; then echo; echo "test_day_figures: all passed"
else echo; echo "test_day_figures: failed"; exit 1; fi
