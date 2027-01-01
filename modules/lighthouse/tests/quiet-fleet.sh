#!/usr/bin/env bash
# Self and fleet against launchctl and an ssh that joins its command words; no real login touched.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
Q="$(cd "$(dirname "$0")/../bin" && pwd)/quiet-account"
T=$(mktemp -d) || exit 2
trap 'rm -rf "$T"' EXIT
QUIET_TEST_ME=$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_name)') || exit 2   # the tool's own read
export QUIET_TEST_ME
export HOME="$T/acct-root" REGATTA_CONFIG="$T/config" QUIET_TEST_ROOT="$T"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
mkdir -p "$T/bin" "$HOME" "$(cfg_own lighthouse)"
fails=0
cat > "$T/bin/id" <<'SH'
#!/bin/sh
[ "$1" = -u ] || exit 1
echo "${STUB_UID:-501}"
SH
# STUB_NO_GUI: no desktop session, so no gui domain: every verb on it fails, as launchctl's does. STUB_NO_USER: the
# user domain gives nothing either. Both domains read one list, as macOS keeps one per user.
cat > "$T/bin/launchctl" <<'SH'
#!/bin/sh
echo "$*" >> "$QUIET_TEST_ROOT/calls"
# STUB_GUI_ENDS: the desktop session ends once the first disable is made; STUB_ALL_ENDS: so does every read
if [ -n "${STUB_GUI_ENDS:-}${STUB_ALL_ENDS:-}" ] && [ "$1" != disable ] && grep -q '^disable ' "$QUIET_TEST_ROOT/calls"; then
  [ -z "${STUB_ALL_ENDS:-}" ] || exit 113
  STUB_NO_GUI=1
fi
case "$2" in
  gui/501|gui/501/*) [ -z "${STUB_NO_GUI:-}" ] || exit 113;;
  user/501|user/501/*) [ -z "${STUB_NO_USER:-}" ] || exit 113;;
  *) exit 9;;
esac
case "$1" in
  print) :;;
  print-disabled)
    [ -z "${STUB_READ_FAIL:-}" ] || exit 1
    [ ! -f "$QUIET_TEST_ROOT/disabled" ] || cat "$QUIET_TEST_ROOT/disabled";;
  disable)
    [ -z "${STUB_DISABLE_FAIL:-}" ] || exit 1
    [ -n "${STUB_NO_EFFECT:-}" ] || printf '"%s" => disabled\n' "${2##*/}" >> "$QUIET_TEST_ROOT/disabled";;
  *) exit 9;;
esac
SH
cat > "$T/bin/ssh" <<'SH'
#!/bin/sh
if [ "$1" = -G ]; then   # the config read alone: no login is reached
  echo "$2" >> "$QUIET_TEST_ROOT/ssh-g"
  [ -z "${STUB_G_FAIL:-}" ] || exit 1
  # STUB_G_UNKNOWN: no stanza for the alias, so ssh gives its defaults: the caller, and the alias as its own HostName
  h="$2.example"; [ -z "${STUB_G_UNKNOWN:-}" ] || h=$2
  printf 'host %s\nuser %s\nhostname %s\n' "$2" "${STUB_SSH_USER:-$QUIET_TEST_ME}" "$h"; exit 0
fi
echo "$*" >> "$QUIET_TEST_ROOT/ssh-calls"
while [ "${1:-}" = -o ]; do shift 2; done
alias=$1; shift
case "$alias" in
  offline) exit 255;;
  acct-wedged) exec sleep 30;;
  acct-forced) exit 0;;
  acct-stuck) export STUB_NO_EFFECT=1;;
  acct-headless) export STUB_NO_GUI=1;;
  acct-mute) export STUB_NO_GUI=1 STUB_NO_USER=1;;
  acct-four) exit 4;;
esac
# No remote checkout, and the remote shell re-parses ssh's joined command.
cd "$QUIET_TEST_ROOT" || exit 1
exec sh -c "$*"
SH
chmod +x "$T/bin/"*
run() { PATH="$T/bin:$PATH" sh "$Q" "$@" 2>&1; }
echo "-- self"
: > "$T/calls"
STUB_UID=0 run --self > /dev/null; check "$?" 2 "refuses root"
run --self --console > /dev/null; check "$?" 2 "refuses logout flags"
run --self --check extra > /dev/null; check "$?" 2 "refuses extra arguments"
check "$(cat "$T/calls")" "" "refusals never touch launchctl"
out=$(run --self --check); check "$?" 1 "check owes absent disables"
check "$(printf '%s\n' "$out" | grep -c '^owed ')" 11 "all eleven labels owed"
check "$(grep -c '^disable ' "$T/calls")" 0 "check writes nothing"
: > "$T/calls"
out=$(run --self); check "$?" 0 "applies as the login"
for l in mediaanalysisd photoanalysisd photolibraryd corespotlightd managedcorespotlightd knowledge-agent siriknowledged suggestd spotlightknowledged spotlightknowledged.importer spotlightknowledged.updater; do
  check "$(grep -Fxc "disable gui/501/com.apple.$l" "$T/calls")" 1 "disables $l once"
done
check "$(grep -c '^disable ' "$T/calls")" 11 "exactly eleven disables"
check "$(grep -c bootout "$T/calls")" 0 "never logs out"
check "$(printf '%s\n' "$out" | grep -c '^made ')" 11 "made after readback"
out=$(run --self --check); check "$?" 0 "check reads disabled labels"
check "$(printf '%s\n' "$out" | grep -c '^ok ')" 11 "eleven ok labels"
out=$(run --self); check "$?" 0 "idempotent apply"
check "$(printf '%s\n' "$out" | grep -c '^made ')" 0 "already quiet never claims made"
for word in false enabled; do
  printf '"com.apple.spotlightknowledged" => %s\n' "$word" > "$T/disabled"
  out=$(run --self --check); check "$?" 1 "$word in the disabled map remains owed"
  check "$(printf '%s\n' "$out" | grep -c '^owed ')" 11 "presence alone is no disabled setting ($word)"
done
for l in mediaanalysisd photoanalysisd photolibraryd corespotlightd managedcorespotlightd knowledge-agent siriknowledged suggestd spotlightknowledged spotlightknowledged.importer spotlightknowledged.updater; do
  printf '"com.apple.%s" => true\n' "$l"
done > "$T/disabled"
out=$(run --self --check); check "$?" 0 "the older true shape reads disabled"
run --self > /dev/null
sed '/"com.apple.spotlightknowledged"/d' "$T/disabled" > "$T/partial"
mv "$T/partial" "$T/disabled"
out=$(run --self --check); check "$?" 1 "missing exact label owed despite importer and updater"
check "$(printf '%s\n' "$out" | grep -xc 'owed com.apple.spotlightknowledged')" 1 "exact label named"
out=$(STUB_NO_EFFECT=1 run --self); check "$?" 3 "successful disable without readback remains owed"
check "$(grep -c 'user/501' "$T/calls")" 0 "with a desktop session the user domain is never asked"
out=$(STUB_READ_FAIL=1 run --self --check); check "$?" 4 "unreadable state never passes, and is not owed"
out=$(STUB_DISABLE_FAIL=1 run --self); check "$?" 3 "failed disables fail apply"

echo "-- self, no desktop session: the user domain"
rm -f "$T/disabled"; : > "$T/calls"
out=$(STUB_NO_GUI=1 run --self --check); check "$?" 1 "a user-only login that is not quiet: owed"
check "$(printf '%s\n' "$out" | grep -c '^owed ')" 11 "  all eleven"
check "$(grep -c '^disable ' "$T/calls")" 0 "  check writes nothing"
out=$(STUB_NO_GUI=1 run --self); check "$?" 0 "applies through the user domain"
check "$(printf '%s\n' "$out" | grep -c '^made ')" 11 "  made after readback"
check "$(grep -c '^disable user/501/com\.apple\.' "$T/calls") $(grep -c '^disable gui/' "$T/calls")" "11 0" "  written to user/<uid> alone"
out=$(STUB_NO_GUI=1 run --self --check); check "$?" 0 "a user-only login that is quiet: ok"
check "$(printf '%s\n' "$out" | grep -c '^ok ')" 11 "  eleven ok labels"
for how in --check ""; do
  : > "$T/calls"
  # shellcheck disable=SC2086  # empty is no argument
  out=$(STUB_NO_GUI=1 STUB_NO_USER=1 run --self $how); check "$?" 4 "neither domain answers: its own exit code (${how:-apply})"
  check "$out" "not verified: no list of disabled agents from gui/501 or user/501" "  said, with no ok and no owed"
  check "$(grep -c '^disable ' "$T/calls")" 0 "  nothing written"
done
rm -f "$T/disabled"; : > "$T/calls"
out=$(STUB_GUI_ENDS=1 run --self); check "$?" 0 "a desktop session that ends during the apply: read back through the user domain"
check "$(printf '%s\n' "$out" | grep -c '^made ') $(grep -c '^print-disabled user/501' "$T/calls")" "11 1" "  made, from that list"
rm -f "$T/disabled"; : > "$T/calls"
out=$(STUB_ALL_ENDS=1 run --self); check "$? $out" "4 not verified: written, but no list to read it back from" "an apply nothing reads back says it wrote"

echo "-- fleet"
rm -f "$T/disabled"
printf 'offline\nacct-worker\n' > "$(cfg_own lighthouse/quiet-logins)"
out=$(run --fleet); check "$?" 0 "offline alias does not fail fleet or stop later aliases"
check "$out" "$(printf 'offline: unreachable\nacct-worker: made')" "one result per alias"
check "$(grep -c 'BatchMode=yes' "$T/ssh-calls")" 2 "ssh cannot prompt"
check "$(grep -c 'sh -s -- --self' "$T/ssh-calls")" 2 "script sent to self mode on stdin"
out=$(run --fleet --check); check "$?" 0 "check succeeds for reachable quiet login"
check "$out" "$(printf 'offline: unreachable\nacct-worker: ok')" "fleet reports ok"
rm -f "$T/disabled"; : > "$T/calls"
out=$(run --fleet --check); check "$?" 1 "check propagates owed"
check "$out" "$(printf 'offline: unreachable\nacct-worker: owed')" "names owed login"
check "$(grep -c '^disable ' "$T/calls")" 0 "fleet check changes nothing"
printf 'acct-stuck acct-worker\n' > "$(cfg_own lighthouse/quiet-logins)"
out=$(run --fleet); check "$?" 1 "apply retains owed after unsuccessful readback"
check "$out" "$(printf 'acct-stuck: owed\nacct-worker: made')" "later alias applied after owed"
for mode in empty absent; do
  : > "$(cfg_own lighthouse/quiet-logins)"
  [ "$mode" = empty ] || rm "$(cfg_own lighthouse/quiet-logins)"
  : > "$T/ssh-calls"
  out=$(run --fleet); check "$?" 0 "$mode key is nothing to do"
  check "$out$(cat "$T/ssh-calls")" "" "$mode key sends no ssh"
done
printf 'acct-wedged acct-worker\n' > "$(cfg_own lighthouse/quiet-logins)"
start=$(date +%s)
out=$(QUIET_SSH_TIMEOUT=5 run --fleet --check); check "$?" 0 "a wedged alias never fails the run"
check "$out" "$(printf 'acct-wedged: unreachable (timeout)\nacct-worker: ok')" "a wedged alias is bounded and later aliases run"
check "$(( $(date +%s) - start < 30 ))" 1 "the bound ends the wait long before the stall"
printf 'acct-forced acct-worker\n' > "$(cfg_own lighthouse/quiet-logins)"
out=$(run --fleet --check); check "$?" 1 "a clean exit with no answer is no pass"
check "$out" "$(printf 'acct-forced: owed\nacct-worker: ok')" "a remote that ran nothing is owed"
out=$(QUIET_SSH_TIMEOUT=2m run --fleet --check); check "$?" 2 "a wrapper failure is no owed setting"
check "$(printf '%s\n' "$out" | grep -c '^quiet-account: could not convert')" 2 "  and says why"
check "$(printf '%s\n' "$out" | grep -v '^quiet-account: ')" "$(printf 'acct-forced: unchecked (the local ssh wrapper failed)\nacct-worker: unchecked (the local ssh wrapper failed)')" "  each alias says it went unchecked"

echo "-- fleet: the three answers"
rm -f "$T/disabled"
printf 'acct-headless\n' > "$(cfg_own lighthouse/quiet-logins)"
out=$(run --fleet --check); check "$? $out" "1 acct-headless: owed" "no desktop session, not quiet: owed"
out=$(run --fleet); check "$? $out" "0 acct-headless: made" "  apply makes it so"
out=$(run --fleet --check); check "$? $out" "0 acct-headless: ok" "  and it reads ok"
printf 'acct-mute acct-worker\n' > "$(cfg_own lighthouse/quiet-logins)"
for how in --check ""; do
  # shellcheck disable=SC2086  # empty is no argument
  out=$(run --fleet $how); check "$?" 4 "an alias not verified: the fleet's own exit code (${how:-apply})"
  check "$out" "$(printf 'acct-mute: not verified\nacct-worker: ok')" "  said, and later aliases run"
done
printf 'acct-mute acct-forced\n' > "$(cfg_own lighthouse/quiet-logins)"
run --fleet --check > /dev/null; check "$?" 1 "an owed alias outranks one not verified"
printf 'acct-forced acct-mute\n' > "$(cfg_own lighthouse/quiet-logins)"
run --fleet --check > /dev/null; check "$?" 1 "  in either order"
printf 'acct-four\n' > "$(cfg_own lighthouse/quiet-logins)"
out=$(run --fleet --check); check "$? $out" "1 acct-four: owed" "exit 4 without the script's own line is no such answer"

echo "-- fleet: this login's own alias"
mkdir -p "$(cfg_own wharf-runs)" "$(cfg_own regatta)"
echo acct-mac > "$(cfg_own wharf-runs/host)"
printf 'acct-other:acct-far\nacct-mac:acct-own\n' > "$(cfg_own wharf-runs/ssh)"
echo 'acct-mac:acct-own2' > "$(cfg_own regatta/fleet-ssh)"
own() {   # own ALIAS: one check of ALIAS alone; "<exit> <answer> <times ssh was asked to connect>"
  local o r
  printf '%s\n' "$1" > "$(cfg_own lighthouse/quiet-logins)"; : > "$T/ssh-calls"
  o=$(run --fleet --check); r=$?; o=$(printf '%s\n' "$o" | grep -v '^quiet-account: .* is this login, ')
  echo "$r $o $(grep -c . "$T/ssh-calls")"
}
for a in acct-own acct-own2 acct-mac "$QUIET_TEST_ME@acct-mac" "$QUIET_TEST_ME@acct-own"; do
  check "$(own "$a")" "0 $a: ok 0" "this host and login, no ssh: ${a/$QUIET_TEST_ME/<me>}"
done
check "$(STUB_G_FAIL=1 own acct-own)" "0 acct-own: ok 1" "an ssh config that does not read is no word for this login: ssh"
printf 'acct-mac:\nacct-own\n' > "$(cfg_own wharf-runs/ssh)"
check "$(own acct-own)" "0 acct-own: ok 0" "the key written one word per line names it too"
printf 'acct-other:acct-far\nacct-mac:acct-own\n' > "$(cfg_own wharf-runs/ssh)"
printf 'acct-own\n' > "$(cfg_own lighthouse/quiet-logins)"
check "$(run --fleet --check | head -1)" "quiet-account: acct-own is this login, $QUIET_TEST_ME: no ssh" "the login it was read in is named"
check "$(own acct-far)" "0 acct-far: ok 1" "another host's alias goes over ssh"
check "$(STUB_SSH_USER=acct-else own acct-own)" "0 acct-own: ok 1" "this host's alias for another login goes over ssh"
check "$(own acct-else@acct-mac)" "0 acct-else@acct-mac: ok 1" "  and so does another user at this host"
for how in --check ""; do
  printf 'acct-own offline\n' > "$(cfg_own lighthouse/quiet-logins)"; : > "$T/ssh-calls"; : > "$T/calls"
  # shellcheck disable=SC2086  # empty is no argument
  out=$(STUB_G_UNKNOWN=1 run --fleet $how); check "$?" 4 "an alias ssh's config does not know may be another login's: exit 4 (${how:-apply})"
  check "$(printf '%s\n' "$out" | sed 1d)" "$(printf 'acct-own: not verified\noffline: unreachable')" "  not verified, and later aliases run"
  check "$(printf '%s\n' "$out" | grep -c 'list it as <user>@acct-own$')" 1 "  saying how to list it"
  check "$(grep -c . "$T/ssh-calls") $(grep -c . "$T/calls")" "1 0" "  and launchctl is never asked here"
done
rm -f "$T/disabled"
STUB_G_UNKNOWN=1 own acct-own > /dev/null
STUB_G_UNKNOWN=1 run --fleet > /dev/null; check "$([ -e "$T/disabled" ] && echo written || echo none)" none "  and an apply writes nothing in this login"
check "$(STUB_G_UNKNOWN=1 own "$QUIET_TEST_ME@acct-own")" "1 $QUIET_TEST_ME@acct-own: owed 0" "  listed with its user, it is this login"
check "$(own acct-own)" "1 acct-own: owed 0" "its own alias reads owed when it is"
printf 'offline acct-own\n' > "$(cfg_own lighthouse/quiet-logins)"
out=$(run --fleet); check "$?" 0 "apply beside an unreachable alias"
check "$(printf '%s\n' "$out" | sed 1d)" "$(printf 'offline: unreachable\nacct-own: made')" "  its own login is made quiet"
check "$(STUB_NO_GUI=1 STUB_NO_USER=1 own acct-own)" "4 acct-own: not verified 0" "its own alias, neither domain: not verified"

: > "$T/ssh-calls"
printf '%s\n' '-oProxyCommand=bad' > "$(cfg_own lighthouse/quiet-logins)"
out=$(run --fleet); check "$?" 2 "option-shaped alias refused"
check "$(cat "$T/ssh-calls")" "" "invalid key starts no ssh"
echo
[ "$fails" -eq 0 ] && echo "quiet-fleet: all passed" || { echo "quiet-fleet: $fails failed"; exit 1; }
