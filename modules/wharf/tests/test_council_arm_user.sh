#!/usr/bin/env bash
# Tests for bin/council-arm-user (the council's Gemini arm as a dedicated macOS user; the isolation design's D3
# amendment): against a scratch folder of homes, a sudoers folder and stand-ins for dscl, dseditgroup, dsmemberutil,
# sysadminctl, chmod, chown, ls, sudo, visudo, id, uname and scutil. No user, sudoers rule or ACL is touched. Every name
# is synthetic. Portable: it runs on Linux too.
#   bash modules/wharf/tests/test_council_arm_user.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
T="$(cd "$T" && pwd -P)"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if printf '%s\n' "$1" | grep -qF -- "$2"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; printf '%s\n' "$1" | sed 's/^/         | /' | head -40; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if printf '%s\n' "$1" | grep -qF -- "$2"; then echo "  FAIL $3: unexpected [$2]"; printf '%s\n' "$1" | sed 's/^/         | /' | head -40; fails=$((fails+1)); else echo "  ok   $3"; fi; }
CHMOD="$(command -v chmod)"; LS="$(command -v ls)"

U="$T/Users"; S="$T/stubs"; DS="$T/ds"; SD="$T/sudoers.d"; mkdir -p "$U/sam" "$U/Shared" "$S" "$DS/acl" "$SD"
echo "sam 501 20" > "$DS/users"; echo "staff 20" > "$DS/groups"; : > "$DS/hidden"; : > "$DS/real"; : > "$DS/greal"; : > "$DS/admin"
stub() { printf '#!/bin/bash\n%s\n' "$2" > "$S/$1"; chmod +x "$S/$1"; }
stub uname 'echo Darwin'
stub scutil 'echo Test-Mac'
stub id 'DS='"$DS"'
if [ "$1" = -u ] && [ $# = 1 ]; then echo 0; exit 0; fi
n="${!#}"; grep -q "^$n " "$DS/users" || exit 1; echo "uid=$(grep "^$n " "$DS/users" | cut -d" " -f2)($n)"'
stub dscl 'DS='"$DS"'
n=${3##*/}
case "$2 $4" in
  "-read RealName") f="$DS/real"; case "$3" in /Groups/*) f="$DS/greal";; esac; r=$(grep "^$n	" "$f" | cut -f2) || exit 56; printf "RealName:\n %s\n" "$r"; exit 0;;
  "-read IsHidden") grep -qx "$n" "$DS/hidden" && echo "IsHidden: 1"; exit 0;;
  "-create IsHidden") echo "$n" >> "$DS/hidden"; exit 0;;
esac
case "$2" in
  -read) case "$3" in /Groups/*) r=$(grep "^$n " "$DS/groups") || exit 56;; *) r=$(grep "^$n " "$DS/users") || exit 56;; esac; echo "PrimaryGroupID: ${r##* }";;
  -create) sed -i.bak "s/^$n \([0-9]*\) .*/$n \1 $5/" "$DS/users" && rm -f "$DS/users.bak";;
esac'
stub dseditgroup 'DS='"$DS"'; echo "${!#} 600" >> "$DS/groups"; printf "%s\t%s\n" "${!#}" "$4" >> "$DS/greal"'
stub dsmemberutil 'DS='"$DS"'; case "$1" in checkmembership) [ "$5" = admin ] && grep -qx "$3" "$DS/admin" && { echo "user is a member of the group"; exit 0; }; echo "user is not a member of the group";; esac'
stub sysadminctl 'DS='"$DS"' U='"$U"'; echo "$2 601 20" >> "$DS/users"; printf "%s\t%s\n" "$2" "$4" >> "$DS/real"; mkdir -p "$U/$2"; echo "$*" | grep -q -- "-password [A-Za-z0-9]\{32\}" && touch '"$T"'/pw-ok'
stub chmod 'DS='"$DS"'; if [ "$1" = +a ]; then echo "$2" >> "$DS/acl/$(basename "$3")"; exit 0; fi; exec '"$CHMOD"' "$@"'
stub chown 'exit 0'
stub ls 'DS='"$DS"'
if [ "$1" = -led ]; then echo "drwxr-x---+ 1 x staff 0 $2"; [ -f "$DS/acl/$(basename "$2")" ] && sed "s/^/ 0: /" "$DS/acl/$(basename "$2")"; exit 0; fi
exec '"$LS"' "$@"'
stub visudo '[ -n "${STUB_VISUDO_FAIL:-}" ] && exit 1; grep -Eq "^[a-z_][a-z0-9_.-]* ALL=\([a-z_][a-z0-9_.-]*\) NOPASSWD: ALL$" "${!#}"'
# sudo -u USER CMD…: the listing of another home refused where its ACL denies USER; sudo -n -u NAME as the runner
# works only once the rule is in place
stub sudo 'DS='"$DS"' SD='"$SD"'
[ "$1" = -u ] || exit 9; who="$2"; shift 2
if [ "$1" = /bin/ls ]; then h=$(basename "$2"); grep -qs "^user:$who deny" "$DS/acl/$h" && exit 1; exit 0; fi
if [ "$1" = sudo ] && [ "$2" = -n ] && [ "$3" = -u ]; then grep -qs "^$who ALL=($4) NOPASSWD: ALL$" "$SD/council-arm-$4" && exit 0; exit 1; fi
exit 9'
export COUNCIL_ARM_USER_STUBS="$S" COUNCIL_ARM_USER_HOMES="$U" COUNCIL_ARM_USER_SUDOERS="$SD"
A() { PATH="$S:$PATH" bash "$B/council-arm-user" "$@" 2>&1; }

echo "council-arm-user: the arm's own account, its deny entries and the runner's sudo to it alone"
out=$(A arm-x --runner sam --check); rc=$?
check "$rc" 1 "--check on a Mac with no arm account fails"
has "$out" "FAIL   user arm-x missing" "  …naming the missing user"
check "$(ls "$SD")" "" "  …and writes nothing"
out=$( (trap '' PIPE; PATH="$S:$PATH" timeout 60 bash "$B/council-arm-user" arm-x --runner sam) 2>&1); rc=$?
check "$rc" 0 "a first run makes everything, SIGPIPE ignored as a runner's children have it"
has "$out" "made   user arm-x (random password, unprinted)" "  …the user, its password never printed"
check "$([ -e "$T/pw-ok" ] && echo random)" random "  …a random 32-character password"
has "$out" "made   hidden" "  …hidden from the login window"
has "$out" "made   primary group 600" "  …its own primary group"
has "$out" "made   deny entry on $U/sam" "  …the deny entry on the runner's home"
has "$out" "ok     arm-x cannot list $U/sam" "  …and the arm's user cannot list it"
check "$(cat "$SD/council-arm-arm-x")" "sam ALL=(arm-x) NOPASSWD: ALL" "  …the sudoers rule: the runner as the arm's user alone, no password"
has "$out" "ok     sam runs as arm-x with no password" "  …and it works"
has "$out" "owed   the road on: the line test-mac:arm-x in sam's config dir, key regatta/council-agy-user" "  …the config line left to the owner"
hasnt "$out" "-password" "  …no password on its output"
out=$(A arm-x --runner sam); rc=$?
check "$rc" 0 "a second run: everything ok, nothing made again"
hasnt "$out" "made" "  …no step made twice"
check "$(grep -c 'deny list,search' "$DS/acl/sam")" 1 "  …one deny entry"
out=$(A arm-x --runner sam --check); rc=$?
check "$rc" 0 "--check after: no failure"
mkdir -p "$U/sam/.config/regatta/wharf-runs"; printf '\n  Test-Mac-Codex \n' > "$U/sam/.config/regatta/wharf-runs/host"
has "$(A arm-x --runner sam --check)" "owed   the road on: the line test-mac-codex:arm-x in sam's config dir" \
  "the config line names the host as fence's host_name() reads it: the runner's wharf-runs/host first (the second landing review)"
rm -r -f "${U:?}/sam/.config"
rm -f "$SD/council-arm-arm-x"
out=$(STUB_VISUDO_FAIL=1 A arm-x --runner sam); rc=$?
check "$rc/$(ls -A "$SD")" "1/" "a rule visudo refuses is never put in place, nor its temp file left"
ln -s "$T/elsewhere" "$SD/council-arm-arm-x"
out=$(A arm-x --runner sam); rc=$?
check "$rc/$([ -e "$T/elsewhere" ] && echo written)" "1/" "a rule path that is a link fails and is never written through"
rm -f "$SD/council-arm-arm-x"

echo "council-arm-user: never a builder's account, root or the runner"
out=$(A antigravity --runner sam); rc=$?
check "$rc" 2 "a builder host's vendor name is refused"
has "$out" "builder host's user" "  …saying why"
check "$(A root --runner sam >/dev/null; echo $?)/$(A sam --runner sam >/dev/null; echo $?)" "2/2" "root and the runner are refused"
echo "arm-b 602 20" >> "$DS/users"; mkdir -p "$U/arm-b/.config/gh"; : > "$U/arm-b/.config/gh/hosts.yml"
out=$(A arm-b --runner sam); rc=$?
check "$rc/$(ls "$SD")" "1/" "an existing account with gh logged in is refused, nothing written"
mkdir -p "$U/arm-c/Library/Keychains"; echo "arm-c 603 20" >> "$DS/users"; : > "$U/arm-c/Library/Keychains/builder-agy.keychain-db"
check "$(A arm-c --runner sam >/dev/null; echo $?)" 1 "  …and one whose home holds a builder keychain"
echo "alice 604 20" >> "$DS/users"; mkdir -p "$U/alice/Documents"; printf 'alice\tAlice Example\n' >> "$DS/real"
out=$(A alice --runner sam); rc=$?
check "$rc/$(ls "$SD")/$(grep -cx alice "$DS/hidden")" "1//0" \
  "an existing account this script did not make (a person's) is refused: never hidden, regrouped or given the runner's sudo (the build review's round 2)"
has "$out" "did not make" "  …saying why"
echo "arm-d 605 20" >> "$DS/users"; printf 'arm-d\tarm-d council arm\n' >> "$DS/real"; echo arm-d >> "$DS/admin"
check "$(A arm-d --runner sam >/dev/null; echo $?)/$(ls "$SD")" "1/" "  …and one in admin, even with the arm's full name"
check "$(A codex --runner sam >/dev/null; echo $?)" 2 "  …and codex, builder-host's other vendor's user"
echo "wheel 0" >> "$DS/groups"
out=$(A wheel --runner sam); rc=$?
check "$rc/$(ls "$SD")/$(grep -c '^wheel ' "$DS/users")" "1//0" \
  "a NAME that is a system group's (wheel) is refused: no user made with it as primary group, no sudoers rule (the build review's round 3)"
has "$out" "did not make" "  …saying why"
check "$(timeout 20 bash "$B/council-arm-user" arm-x --runner >/dev/null 2>&1; echo $?)" 2 \
  "a --runner with no value is refused, never a loop that spins (the build review's round 1)"
check "$(A arm.x --runner sam >/dev/null; echo $?)/$(ls "$SD")" "2/" \
  "a NAME with a dot is refused before anything is made: sudo's includedir would skip its rule's file (the build review's round 1)"
check "$(A 'Bad;name' --runner sam >/dev/null; echo $?)/$(A arm-x >/dev/null; echo $?)/$(A arm-x --runner nobody-here >/dev/null; echo $?)" "2/2/2" \
  "a name that is not one, no runner, or a runner not on this Mac: refused before anything runs"

echo "council-arm-user: the one account maker (vendoruser.py) keeps the shell tools' refusals"
printf 'arm-y 700\n' >> "$DS/groups"; printf 'arm-y\tarm-y  council arm\n' >> "$DS/greal"
out=$(A arm-y --runner sam); rc=$?
check "$rc/$(ls "$SD")" "1/" "a group whose full name differs by an inner space is not the arm's: refused, nothing written (round 1)"
printf 'arm-z 701\n' >> "$DS/groups"; printf 'arm-z\tarm-z council arm\377\n' >> "$DS/greal"
out=$(LC_ALL=C A arm-z --runner sam); rc=$?
check "$rc/$(ls "$SD")" "1/" "  …and one whose full name is not text: refused, no deny entry or sudoers rule after it (round 1)"
hasnt "$out" "made   deny entry" "  …the deny step never ran"
stub sudo 'DS='"$DS"' SD='"$SD"'
[ "$1" = -u ] || exit 9; who="$2"; shift 2
if [ "$1" = /bin/ls ]; then sleep 5; exit 1; fi
if [ "$1" = sudo ] && [ "$2" = -n ] && [ "$3" = -u ]; then grep -qs "^$who ALL=($4) NOPASSWD: ALL$" "$SD/council-arm-$4" && exit 0; exit 1; fi
exit 9'
out=$(VENDORUSER_TIMEOUT_S=1 A arm-x --runner sam --check); rc=$?
check "$rc" 1 "a proof whose sudo does not answer in its bound fails the run (round 1)"
has "$out" "FAIL   could not tell whether arm-x can list $U/sam: sudo did not answer in 1 s" "  …saying so, never \`ok … cannot list\`"
printf 'arm-t 702\n' >> "$DS/groups"; printf 'arm-t\tarm-t council arm \n' >> "$DS/greal"
out=$(A arm-t --runner sam); rc=$?
check "$rc/$(ls "$SD")" "1/" "a group whose full name has a trailing space is not the arm's: refused, as the shell's read refused it (round 2)"
echo "slow 520 20" >> "$DS/users"; mkdir -p "$U/slow"
stub id 'DS='"$DS"'
if [ "$1" = -u ] && [ $# = 1 ]; then echo 0; exit 0; fi
n="${!#}"; [ "$n" = slow ] && sleep 5
grep -q "^$n " "$DS/users" || exit 1; echo "uid=$(grep "^$n " "$DS/users" | cut -d" " -f2)($n)"'
out=$(VENDORUSER_TIMEOUT_S=1 A arm-x --runner sam); rc=$?
check "$rc/$(ls "$SD")" "1/" "a home whose owner's lookup does not answer stops the run, never skipped: no sudoers rule after it (round 2)"
has "$out" "FAIL   deny arm-x stopped: \`id slow\` did not answer in 1 s" "  …saying which lookup"
hasnt "$out" "deny entry on $U/sam" "  …and no home is judged past it"

FENCE_PY="$B/../../regatta/hooks/fence.py"
if [ -f "$FENCE_PY" ]; then
  check "$(python3 -c "import re,sys; f=open(sys.argv[1]).read(); s=open(sys.argv[2]).read(); print(sorted(eval(re.search(r'^BUILDER_USERS = (.*)$', f, re.M).group(1))) == sorted(re.search(r'^BUILDER_USERS=\"(.*)\"', s, re.M).group(1).split()))" "$FENCE_PY" "$B/council-arm-user")" "True" \
    "the script's builder names are the core's fence.BUILDER_USERS"
fi

[ "$fails" -eq 0 ] && echo "council-arm-user: all ok" || echo "council-arm-user: $fails failed"
[ "$fails" -eq 0 ]
