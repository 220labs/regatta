#!/usr/bin/env bash
# lighthouse's bin/quiet-account against stand-ins for id, launchctl and pgrep (no root, no real account): its
# refusals, the agents it disables, the session it logs out, and what it reads back.
#   bash modules/lighthouse/tests/quiet-account.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
unset SUDO_USER SUDO_UID   # the tool reads both: never the caller's
C="$(cd "$(dirname "$0")/.." && pwd)"; Q="$C/bin/quiet-account"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/bin"
fails=0
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:400}]"; fails=$((fails+1));; esac; }
# id: `id -u` is the caller's uid (STUB_ROOT 0, else 501); `id -u NAME` is acct-svc's 503, acct-sys's 200, acct-me (or 501) 501, else none
cat > "$T/bin/id" <<'SH'
#!/bin/sh
[ "$1" = "-u" ] || exit 1
if [ -z "${2:-}" ]; then echo "${STUB_ROOT:-501}"; exit 0; fi
case "$2" in acct-svc) echo 503;; acct-sys) echo 200;; acct-me|501) echo 501;; *) exit 1;; esac
SH
cat > "$T/bin/launchctl" <<SH
#!/bin/sh
echo "launchctl \$*" >> "$T/calls"
case "\$1" in
  print) case "\$2" in gui/*) [ -e "$T/session" ];; esac;;
  bootout) rm -f "$T/session"; [ -z "\${STUB_BOOTOUT_FAIL:-}" ];;
  print-disabled) [ -z "\${STUB_NO_LIST:-}" ] || exit 113; echo '	"com.apple.mediaanalysisd" => disabled';;
  disable) [ -z "\${STUB_DISABLE_FAIL:-}" ];;
  *) exit 0;;
esac
SH
cat > "$T/bin/pgrep" <<SH
#!/bin/sh
[ -e "$T/session" ] && [ "\$4" = mediaanalysisd ]
SH
# stat: `stat -f %u /dev/console` is the screen's owner, STUB_CONSOLE (root's 0 by default); STUB_STAT_FAIL fails it
cat > "$T/bin/stat" <<'SH'
#!/bin/sh
[ "$1 $2 $3" = "-f %u /dev/console" ] || exit 1
[ -z "${STUB_STAT_FAIL:-}" ] || exit 1
echo "${STUB_CONSOLE:-0}"
SH
cat > "$T/bin/sleep" <<'SH'
#!/bin/sh
exit 0
SH
chmod +x "$T/bin/"*
run() { PATH="$T/bin:$PATH" sh "$Q" "$@" 2>&1; }

echo "-- refusals"
run acct-svc > /dev/null; check "$?" "2" "not root: refused"
STUB_ROOT=0 run > /dev/null; check "$?" "2" "no user: refused"
out=$(STUB_ROOT=0 run acct-nobody); check "$?" "2" "an unknown user: refused"
has "$out" "no user acct-nobody" "…saying so"
out=$(STUB_ROOT=0 run acct-sys); check "$?" "2" "a system account: refused"
out=$(STUB_ROOT=0 SUDO_USER=acct-me run acct-me); check "$?" "2" "the account sudo was called from: refused"
out=$(STUB_ROOT=0 SUDO_USER=acct-me SUDO_UID=501 run 501); check "$?" "2" "the caller's own account by uid: refused"
has "$out" "the account sudo was called from" "…saying so"
out=$(STUB_ROOT=0 run acct-svc --keep-sesion); check "$?" "2" "a misspelt flag: refused"
has "$out" "usage:" "…with the usage line"
STUB_ROOT=0 run acct-svc --keep-session extra > /dev/null; check "$?" "2" "a third argument: refused"
out=$(STUB_ROOT=0 run acct-svc ""); check "$?" "2" "an empty argument: refused"
has "$out" "usage:" "…with the usage line"
out=$(STUB_ROOT=0 STUB_CONSOLE=503 run acct-svc); check "$?" "2" "the account that holds the screen: refused"
has "$out" "acct-svc holds the screen now" "…saying so"
out=$(STUB_ROOT=0 STUB_STAT_FAIL=1 run acct-svc); check "$?" "2" "a screen owner it cannot read: refused"
check "$([ -e "$T/calls" ] && echo called || echo none)" "none" "no refusal touched launchctl"

echo "-- a desktop session open"
: > "$T/session"; : > "$T/calls"
out=$(STUB_ROOT=0 SUDO_USER=acct-me run acct-svc); check "$?" "0" "exit 0"
for l in mediaanalysisd photoanalysisd photolibraryd corespotlightd managedcorespotlightd knowledge-agent siriknowledged suggestd spotlightknowledged spotlightknowledged.importer spotlightknowledged.updater; do
  has "$(cat "$T/calls")" "launchctl disable gui/503/com.apple.$l" "disables $l in its gui domain"
done
has "$(cat "$T/calls")" "launchctl bootout gui/503" "logs its desktop session out"
has "$out" "acct-svc is quiet" "and says it is quiet"
: > "$T/calls"; out=$(STUB_ROOT=0 run acct-svc); check "$?" "0" "a second run: exit 0"
has "$out" "no desktop session for acct-svc" "…finding no session"

has "$(cat "$T/calls")" "launchctl disable user/503/com.apple.mediaanalysisd" "…and disabling through the user domain"
case "$(cat "$T/calls")" in *"disable gui/"*) check "gui" "none" "…not the gui domain, which is not there";; *) check "none" "none" "…not the gui domain, which is not there";; esac
has "$out" '"com.apple.mediaanalysisd" => disabled' "…and reads the list back"

out=$(STUB_ROOT=0 STUB_NO_LIST=1 run acct-svc); check "$?" "4" "no domain to read back from: exit 4"
has "$out" "acct-svc not verified" "…saying so"
case "$out" in *"is quiet"*) check "quiet" "none" "…and never quiet";; *) check "none" "none" "…and never quiet";; esac
out=$(STUB_ROOT=0 STUB_NO_LIST=1 STUB_DISABLE_FAIL=1 run acct-svc); check "$?" "3" "…a disable that failed outranks it"

echo "-- the account at the screen, by --console or --keep-session"
: > "$T/session"; : > "$T/calls"
out=$(STUB_ROOT=0 STUB_CONSOLE=503 run acct-svc --console); check "$?" "0" "--console: exit 0"
has "$(cat "$T/calls")" "launchctl bootout gui/503" "…logs the screen's account out"
: > "$T/session"; : > "$T/calls"
out=$(STUB_ROOT=0 STUB_CONSOLE=503 run acct-svc --keep-session); check "$?" "0" "--keep-session at the screen: exit 0"
case "$(cat "$T/calls")" in *bootout*) check "bootout" "none" "…logging nothing out";; *) check "none" "none" "…logging nothing out";; esac
out=$(STUB_ROOT=0 STUB_CONSOLE=503 run acct-svc --console --keep-session); check "$?" "0" "both flags, either order: exit 0"

echo "-- --keep-session, and a bootout that fails"
: > "$T/session"; : > "$T/calls"
out=$(STUB_ROOT=0 run acct-svc --keep-session); check "$?" "0" "--keep-session: exit 0"
case "$(cat "$T/calls")" in *bootout*) check "bootout" "none" "--keep-session logs nothing out";; *) check "none" "none" "--keep-session logs nothing out";; esac
has "$out" "mediaanalysisd still runs (--keep-session)" "…and says the agent stops at the session's end"
out=$(STUB_ROOT=0 STUB_BOOTOUT_FAIL=1 run acct-svc); check "$?" "3" "a bootout that fails: exit 3"
has "$out" "bootout gui/503 failed" "…saying so"

echo "-- a disable that fails"
rm -f "$T/session"; : > "$T/calls"
out=$(STUB_ROOT=0 STUB_DISABLE_FAIL=1 run acct-svc); check "$?" "3" "every disable fails: exit 3"
case "$out" in *"disabled for"*) check "claimed" "none" "…and claims nothing disabled";; *) check "none" "none" "…and claims nothing disabled";; esac

echo
[ "$fails" -eq 0 ] && echo "quiet-account: all passed" || { echo "quiet-account: $fails failed"; exit 1; }
