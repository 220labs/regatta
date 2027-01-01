#!/usr/bin/env bash
# The suite's one day: check.sh starts its suites in a zone where no midnight comes while they run (red in CI at 00:00
# UTC, 2026-12-28). A copy of check.sh runs one stand-in suite on a `date` whose clock is a file; the suite reads its day
# and week, the clock passes 00:00 UTC, and weekly-run then names its log. No network, no `claude`, no wait.
#   bash modules/aurora/tests/midnight.sh
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
set -u
D="$(cd "$(dirname "$0")/.." && pwd -P)"
T="$(mktemp -d)" && [ -n "$T" ] && T="$(cd "$T" && pwd -P)" || exit 2
trap 'rm -rf "$T"' EXIT
unset TZ REGATTA_HOME WEEKLY_CLOCK WEEKLY_NOW AURORA_TODAY AURORA_HOUR CLAUDE_REPOS_JSON
fails=0
mkdir -p "$T/bin" "$T/m/aurora/tests" "$T/m/regatta/tests/lib" "$T/u" "$T/config/aurora"
echo elsewhere > "$T/config/aurora/host"   # not this host: weekly-run writes its one line in the day's log and stops
# `date` at the clock file's second: GNU takes it as -d @N, BSD as -r N. Its other words pass as they are.
real=$(command -v date); if "$real" -d @0 +%s > /dev/null 2>&1; then at='-d @'; else at='-r '; fi
printf '#!/bin/sh\nexec "%s" %s"$(cat "%s")" "$@"\n' "$real" "$at" "$T/clock" > "$T/bin/date"; chmod +x "$T/bin/date"
cp "$D/tests/check.sh" "$T/m/aurora/tests/check.sh"
cp "$_SL" "$T/m/regatta/tests/lib/suite.sh"
cat > "$T/m/aurora/tests/aurora.sh" <<EOF
day=\$(date +%F); week=\$(date +%G-W%V); cat "$T/later" > "$T/clock"
[ -n "\${CLOCK_ONLY:-}" ] || HOME="$T/u" REGATTA_CONFIG="$T/config" WEEKLY_LOG_DIR="$T/logs" WEEKLY_CLAUDE=false "$D/bin/weekly-run" aurora "$T/u"
[ "\$day" = "\$(date +%F)" ] && echo "one day" || echo "the day changed"
[ "\$week" = "\$(date +%G-W%V)" ] && echo "one week" || echo "the week changed"
[ -n "\${CLOCK_ONLY:-}" ] || { [ -s "$T/logs/\$day-aurora.log" ] && echo "its log found" || echo "no log of \$day"; }
EOF
across() {  # START LATER (epochs): what the stand-in suite says; the suites check.sh lists beside it are not in the copy
  rm -rf "$T/logs"; echo "$1" > "$T/clock"; echo "$2" > "$T/later"
  PATH="$T/bin:$PATH" bash "$T/m/aurora/tests/check.sh" 2> /dev/null | grep -v '^== ' | paste -sd, -
}
TUE=1792540790 SUN=1792972790   # 2026-10-20 (a Tuesday) and 2026-10-25 (a Sunday), each 23:59:50 UTC
check "$(TZ=UTC "$real" $at$TUE '+%a %F %T' | cut -d' ' -f2-) $(TZ=UTC "$real" $at$SUN '+%F %T %G-W%V') $(TZ=UTC "$real" $at$((SUN + 20)) +%G-W%V)" \
  "2026-10-20 23:59:50 2026-10-25 23:59:50 2026-W43 2026-W44" "the two starts are ten seconds before a UTC midnight, the second one a week's end"

echo "a suite that is running at 00:00 UTC"
check "$(across $TUE $((TUE + 20)))" "one day,one week,its log found" "a day change: weekly-run's log has the name the suite read before it"
check "$(across $SUN $((SUN + 20)))" "one day,one week,its log found" "a week change: the same day, week and log"
bad=""; for h in 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23; do
  s=$((SUN + 10 - 86400 + h * 3600 + 3540))   # Sunday, h:59:00 UTC
  [ "$(CLOCK_ONLY=1 across $s $((s + 36000)))" = "one day,one week" ] || bad="$bad $h"
done
check "$bad" "" "whatever hour it starts at, the ten hours after it are one day of one week"
[ "$fails" -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
