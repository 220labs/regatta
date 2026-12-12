#!/usr/bin/env bash
# test_vendor.py's Mac-only cases, in the Mac shard `macos` (mac-light, 2026-11-22): RenderRelayTests' three that need
# a Mac's sandbox-exec wall, a real Chrome and chrome-headless-shell. They skip off a Mac, so the Linux shard `vendor`
# (test_vendor.sh, every class, VendorTests included since vendor-linux pinned its builder wall to the Mac's answer)
# runs all the rest; a Mac's whole line runs them twice, these three cases only.
#   bash modules/wharf-runs/tests/test_vendor_mac.sh
set -eu
if [ "$(uname)" != Darwin ]; then echo "  --   skipped: RenderRelayTests' three Mac cases (sandbox-exec, Chrome, chrome-headless-shell)"; exit 0; fi
exec bash "$(dirname "$0")/test_vendor.sh" \
  RenderRelayTests.test_the_wall_denies_a_pages_reads_past_the_roots \
  RenderRelayTests.test_real_chrome_reads_no_token_past_the_wall \
  RenderRelayTests.test_real_shell_reads_no_token_past_the_wall
