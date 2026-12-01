#!/usr/bin/env bash
# test_rc_hosts.sh's darwin part, for the Mac shard (harness-linux, 2026-11-22): claude-host's build and every case after
# it (clang, codesign and the hardened runtime, an injected dylib, TCC's rows through csreq, plutil). The portable part,
# every case before claude-host's, runs on Linux as test_rc_hosts.sh with TEST_RC_HOSTS_PART=portable; a plain
# test_rc_hosts.sh runs both on a Mac. Off macOS this part is skipped, said in one line.
#   bash modules/wharf-runs/tests/test_rc_hosts_mac.sh
set -eu
TEST_RC_HOSTS_PART=darwin exec bash "$(dirname "$0")/test_rc_hosts.sh" "$@"
