#!/usr/bin/env bash
# whatsapp-rig's check: WhatsApp on a synthetic store (tests/whatsapp.py). Scratch paths only; no
# network, no app, no grant; macOS and Linux.
#   bash modules/whatsapp-rig/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "whatsapp-rig's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
echo "== whatsapp"
python3 "$D/whatsapp.py" || rc=1
exit $rc
