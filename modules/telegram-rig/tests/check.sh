#!/usr/bin/env bash
# telegram-rig's check: the bot and user roads on a stub Bot API and a fake user API (tests/telegram.py), and
# which list each verb runs on (tests/book.py) and voice notes (tests/voice.py), all at once. Scratch paths and a loopback stub only; no
# network, no token, no account; macOS and Linux.
#   bash modules/telegram-rig/tests/check.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
out="$(mktemp)" || exit 1
trap 'rm -f "$out" "$out.voice"' EXIT
python3 "$D/book.py" >"$out" 2>&1 &
book=$!
python3 "$D/voice.py" >"$out.voice" 2>&1 &
voice=$!
echo "== telegram"
python3 "$D/telegram.py" || rc=1
echo "== the comms book"
wait "$book" || rc=1
cat "$out"
echo "== voice notes"
wait "$voice" || rc=1
cat "$out.voice"
exit $rc
