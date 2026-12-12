#!/usr/bin/env bash
# test_harness.sh's darwin part, for the Mac shard (harness-linux, 2026-11-22): Codex's research mode under the real
# sandbox-exec seatbelt, and the two live cases (the real list against `claude agents --json`, `codex sandbox` under
# the fence's profile). The portable part, every other case, runs on Linux as test_harness.sh with
# TEST_HARNESS_PART=portable; a plain test_harness.sh runs both on a Mac. Off macOS this part is skipped, said in one line.
#   bash modules/wharf-runs/tests/test_harness_mac.sh
set -eu
TEST_HARNESS_PART=darwin exec bash "$(dirname "$0")/test_harness.sh" "$@"
