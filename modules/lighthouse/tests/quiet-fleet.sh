#!/usr/bin/env bash
# Self and fleet against launchctl and an ssh that joins its command words; no real login touched.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
Q="$(cd "$(dirname "$0")/../bin" && pwd)/quiet-account"
T=$(mktemp -d) || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/acct-root" REGATTA_CONFIG="$T/config" QUIET_TEST_ROOT="$T"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
mkdir -p "$T/bin" "$HOME" "$(cfg_own lighthouse)"
fails=0
cat > "$T/bin/id" <<'SH'
#!/bin/sh
[ "$1" = -u ] || exit 1
echo "${STUB_UID:-501}"
SH
cat > "$T/bin/launchctl" <<'SH'
#!/bin/sh
echo "$*" >> "$QUIET_TEST_ROOT/calls"
case "$1" in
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
echo "$*" >> "$QUIET_TEST_ROOT/ssh-calls"
while [ "${1:-}" = -o ]; do shift 2; done
alias=$1; shift
case "$alias" in
  offline) exit 255;;
  acct-wedged) exec sleep 30;;
  acct-forced) exit 0;;
  acct-stuck) export STUB_NO_EFFECT=1;;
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
out=$(STUB_READ_FAIL=1 run --self --check); check "$?" 1 "unreadable state never passes"
out=$(STUB_DISABLE_FAIL=1 run --self); check "$?" 3 "failed disables fail apply"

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
: > "$T/ssh-calls"
printf '%s\n' '-oProxyCommand=bad' > "$(cfg_own lighthouse/quiet-logins)"
out=$(run --fleet); check "$?" 2 "option-shaped alias refused"
check "$(cat "$T/ssh-calls")" "" "invalid key starts no ssh"
echo
[ "$fails" -eq 0 ] && echo "quiet-fleet: all passed" || { echo "quiet-fleet: $fails failed"; exit 1; }
