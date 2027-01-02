#!/usr/bin/env bash
# A login whose usage answer lacks its week, refused by the last week it read (unread-primary-over-bar). Each case in
# tests/last_reading.py makes its own scratch home and config dir; this runs it, its exit the suite's.
#   bash modules/lighthouse/tests/last_reading.sh
set -u
exec python3 "$(cd "$(dirname "$0")" && pwd)/last_reading.py"
