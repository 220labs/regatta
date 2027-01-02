#!/usr/bin/env bash
# The merge judge's cases (test_remedy.py) behind a Mac's own writes wall, in the Mac shard `macos`: the wall is the
# seatbelt here and Landlock on Linux, so the Linux shard `vendor-3` proves the other half. They are what test_vendor.sh
# runs before the cases it is asked for, so this names one quick case and takes that road, its scratch and its live-config
# refusal with it. Apart from test_vendor_mac.sh since 2026-12-29 (mac-rounds-lighter): that wrapper asks test_vendor.sh
# twice, so these ran twice in every Mac check, 11 to 23 minutes of about 25 seconds' Mac cases, and a build round may
# leave them out by themselves (.github/ci/test-tiers.json).
#   bash modules/wharf-runs/tests/test_remedy_mac.sh
set -eu
if [ "$(uname)" != Darwin ]; then echo "  --   skipped: the merge judge behind a Mac's seatbelt (test_vendor.sh runs the same cases on Linux)"; exit 0; fi
unset TEST_VENDOR_PART   # a part leaves out what test_vendor.sh runs first
exec bash "$(cd "$(dirname "$0")" && pwd)/test_vendor.sh" ScratchParentTests.test_a_folder_per_checkout_under_home
