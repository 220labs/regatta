#!/usr/bin/env bash
# imessage-rig's check: iMessage on a synthetic store and registry (tests/imessage.py), the same list
# suite on comms' contact book after a synthetic apply (tests/book.py), each chat's key on comms'
# contact book (tests/keys.py), who sees which chat with a list there (tests/view.py), what `send`
# does with stand-ins for osascript and the outbox (tests/send.py), what `ideas` files and skips
# (tests/ideas.py), and the Antigravity kit's reader window (tests/window.py). Scratch paths only; no network, no app, no grant; macOS and Linux.
#   bash modules/imessage-rig/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "imessage-rig's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
echo "== imessage"
python3 "$D/imessage.py" || rc=1
python3 "$D/book.py" || rc=1
python3 "$D/keys.py" || rc=1
python3 "$D/view.py" || rc=1
python3 "$D/send.py" || rc=1
python3 "$D/ideas.py" || rc=1
python3 "$D/window.py" || rc=1
exit $rc
