#!/usr/bin/env bash
# tailscale-rig's check: offline suite against a loopback API stub and a stand-in tailscale CLI
# (tests/tailscale.py). Scratch paths only; no network, no real credential; macOS and Linux.
#   bash modules/tailscale-rig/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "tailscale-rig's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
echo "== tailscale"
python3 -B "$D/tailscale.py" || rc=1
exit $rc
