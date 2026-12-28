#!/usr/bin/env bash
# whatsapp-rig's check: WhatsApp on a synthetic store (tests/whatsapp.py). Scratch paths only; no
# network, no app, no grant; macOS and Linux.
#   bash modules/whatsapp-rig/tests/check.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
echo "== whatsapp"
python3 "$D/whatsapp.py" || rc=1
exit $rc
