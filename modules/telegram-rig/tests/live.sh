#!/usr/bin/env bash
# telegram-rig's live proof of the user road: the real Telethon adapter against the owner's own account, on a
# host where `api set`, `setup` and `login` ran. Opt-in and attended, never in tests/check.sh: it lists five
# chats, reads Saved Messages and sends one message there, proved by reading it back. Every user verb refuses
# an unattended caller, and so does this script.
#   bash modules/telegram-rig/tests/live.sh
set -u
D="$(cd "$(dirname "$0")/.." && pwd)"
T="$D/bin/telegram-rig"
for m in REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED; do
  if [ -n "${!m:-}" ]; then
    echo "live.sh: refused under $m: it reads and writes the owner's own account" >&2
    exit 2
  fi
done
if [ -n "${TELEGRAM_RIG_USER_FAKE:-}" ]; then
  echo "live.sh: TELEGRAM_RIG_USER_FAKE is set, and this proves the real adapter: unset it" >&2
  exit 2
fi
fail=0
step() {
  echo "== $*"
  "$@" || { echo "FAIL  $*"; fail=1; }
}
echo "== $T check (the bot road may be owed on this host: its lines are read, not judged here)"
"$T" check
step "$T" setup --check
step "$T" chats --limit 5
step "$T" read --chat self --last 3
mark="telegram-rig live.sh $(date -u +%Y-%m-%dT%H:%M:%SZ)"
step "$T" send --to self "$mark"
echo "== $T read --chat self --last 1, which holds the message just sent"
if "$T" read --chat self --last 1 | grep -qF "$mark"; then
  echo "ok    the send reads back from Saved Messages"
else
  echo "FAIL  the send did not read back from Saved Messages"
  fail=1
fi
if [ "$fail" = 0 ]; then echo "live.sh: the user road is proved on this host"; else echo "live.sh: FAILED"; fi
exit "$fail"
