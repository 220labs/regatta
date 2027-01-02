#!/usr/bin/env bash
# test_vendor.py's Mac-only cases, in the Mac shard `macos` (mac-light, 2026-11-22): RenderRelayTests' three that need
# a Mac: its sandbox-exec wall, the refusal of full Chrome behind it, and chrome-headless-shell. They skip off a Mac, so the Linux shard `vendor`
# (test_vendor.sh, every class, VendorTests included since vendor-linux pinned its builder wall to the Mac's answer)
# runs all the rest; a Mac's whole line runs these cases twice, and the merge judge's (test_vendor.sh, test_remedy_mac.sh). ScratchParentTests' live case
# (`codex sandbox`, where a Mac has codex) runs here too: a run's mkdir -p and git inside its scratch.
# TEST_VENDOR_PART=1/2: test_vendor.sh runs the merge judge's cases (about 11 minutes) in its last part alone, beside the slices, and
# named cases read no part, so these calls run their own cases only. In the Mac's share the judge's run once, in test_remedy_mac.sh.
#   bash modules/wharf-runs/tests/test_vendor_mac.sh
set -eu
if [ "$(uname)" != Darwin ]; then echo "  --   skipped: RenderRelayTests' three Mac cases (sandbox-exec, full Chrome's refusal, chrome-headless-shell) and the live Codex scratch case"; exit 0; fi
D="$(cd "$(dirname "$0")" && pwd)"
# the Codex case in /var/tmp: `:workspace` grants /tmp's writes, so its case of a refused write needs T elsewhere
export TEST_VENDOR_PART=1/2
TEST_VENDOR_TMPDIR=/var/tmp bash "$D/test_vendor.sh" ScratchParentTests.test_live_mkdir_p_and_git_in_the_scratch
exec bash "$D/test_vendor.sh" \
  RenderRelayTests.test_the_wall_denies_a_pages_reads_past_the_roots \
  RenderRelayTests.test_full_chrome_is_refused_under_the_wall_on_a_mac \
  RenderRelayTests.test_real_shell_reads_no_token_past_the_wall
