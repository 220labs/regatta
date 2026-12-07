#!/usr/bin/env bash
# imessage-rig's check: iMessage on a synthetic store and registry (tests/imessage.py). Scratch
# paths only; no network, no app, no grant; macOS and Linux.
#   bash modules/imessage-rig/tests/check.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
echo "== imessage"
python3 "$D/imessage.py" || rc=1
exit $rc
