#!/usr/bin/env bash
# comms' check: the book reader, closed shapes, caller_scope, decide() and the CLI verbs on
# synthetic checkouts and registries under a scratch temp root. No network, no live config;
# runs on macOS and Linux.
#   bash modules/comms/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "comms' check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
# Resolved: macOS's TMPDIR ends in `/`, and the `//` it leaves makes cfg_own refuse the suite's own dir.
# Two steps, and stop when either fails: `cd ""` stays put, so a failed mktemp inside one substitution
# would make T the caller's folder, which the EXIT trap below would then delete.
T="$(mktemp -d "${TMPDIR:-/tmp}/comms-test.XXXXXX")" && T="$(cd "$T" && pwd -P)" && [ -n "$T" ] \
  || { echo "comms: no temp root" >&2; exit 2; }
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(AUTOFINISH_CALLER_UNATTENDED\)=.*/\1/p'); do unset "$v"; done
export HOME="$T/hm" REGATTA_CONFIG="$T/config" REGATTA_STATE="$T/state" GIT_CONFIG_GLOBAL="$T/gitconfig" PYTHONPYCACHEPREFIX="$T/pycache" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$HOME" "$(cfg_own)" "$REGATTA_STATE"
printf '[user]\n\tname = CI\n\temail = ci%sexample.invalid\n[init]\n\tdefaultBranch = main\n' '@' > "$GIT_CONFIG_GLOBAL"
echo "== comms"
python3 "$D/comms.py" "$T" || exit $?
python3 "$D/switch.py" "$T" || exit $?
python3 "$D/imessage_book.py" "$T" || exit $?
python3 "$D/imessage_preview.py" "$T" || exit $?
python3 "$D/imessage_apply.py" "$T" || exit $?
python3 "$D/imessage_back.py" "$T" || exit $?
python3 "$D/reserve.py" "$T" || exit $?
python3 "$D/migration.py" "$T" || exit $?
python3 "$D/telegram_switch.py" "$T" || exit $?
python3 "$D/reply.py" "$T" || exit $?
echo "== the contacts_scope hook"
if [ -f "$D/contacts_scope.sh" ]; then bash "$D/contacts_scope.sh"; else echo "  skipped: this copy holds no contacts_scope hook"; fi
