#!/usr/bin/env bash
# imessage-rig's check: iMessage on a synthetic store and registry (tests/imessage.py), each
# chat's key on comms' contact book (tests/keys.py), and who sees which chat with a list there
# (tests/view.py), and the Antigravity kit's reader window (tests/window.py). Scratch paths only; no network, no app, no grant; macOS and Linux.
#   bash modules/imessage-rig/tests/check.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
echo "== imessage"
python3 "$D/imessage.py" || rc=1
python3 "$D/keys.py" || rc=1
python3 "$D/view.py" || rc=1
python3 "$D/window.py" || rc=1
exit $rc
