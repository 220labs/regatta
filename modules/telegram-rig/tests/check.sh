#!/usr/bin/env bash
# telegram-rig's check: the bot road on a stub Bot API (tests/telegram.py). Scratch paths and a loopback
# stub only; no network, no token, no account; macOS and Linux.
#   bash modules/telegram-rig/tests/check.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
echo "== telegram"
python3 "$D/telegram.py" || rc=1
exit $rc
