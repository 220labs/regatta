#!/usr/bin/env bash
# Focused event-clock and retry cases, using the vendor suite's isolated fixtures.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
# A named class bypasses slicing. Omit the whole runner's unrelated merge prelude.
export TEST_VENDOR_PART=1/2
exec bash "$D/test_vendor.sh" AgySilenceTests SilenceQueueTests \
  VendorTests.test_silent_split_design_retries_once_and_stops_on_second_silence \
  VendorTests.test_silent_split_design_resumes_its_saved_section \
  VendorTests.test_tainted_split_design_is_held_without_retry \
  VendorTests.test_s13_a_stop_in_the_pass_keeps_the_split_and_asks_nobody \
  VendorTests.test_s13_a_limit_in_the_pass_keeps_the_split_and_asks_nobody \
  VendorTests.test_a_signal_in_the_narrow_round_is_a_stop_not_the_cap \
  VendorTests.test_a_narrow_round_that_cannot_run_keeps_the_cap
