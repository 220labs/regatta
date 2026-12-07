#!/usr/bin/env bash
# tailscale-rig's check: offline suite against a loopback API stub and a stand-in tailscale CLI
# (tests/tailscale.py). Scratch paths only; no network, no real credential; macOS and Linux.
#   bash modules/tailscale-rig/tests/check.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
echo "== tailscale"
python3 -B "$D/tailscale.py" || rc=1
exit $rc
