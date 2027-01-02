#!/usr/bin/env bash
# shakedown's check: scenario contract, runner verdicts, memory/wall/cost bounds, unattended refusal,
# and live adapter stubs (tests/test_shakedown.py).
# Scratch paths and stand-ins only; no VM, no model, no network; macOS and Linux.
#   bash modules/shakedown/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"
[ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || { echo "shakedown: suite.sh missing at $_SL" >&2; exit 2; }
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "shakedown's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
T="$(mktemp -d "${TMPDIR:-/tmp}/shakedown-test.XXXXXX")" && T="$(cd "$T" && pwd -P)" && [ -n "$T" ] \
  || { echo "shakedown: no temp root" >&2; exit 2; }
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(SHAKEDOWN_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(AUTOFINISH_CALLER_UNATTENDED\)=.*/\1/p'); do unset "$v"; done
export HOME="$T/hm" REGATTA_CONFIG="$T/config" REGATTA_STATE="$T/state" GIT_CONFIG_GLOBAL="$T/gitconfig" PYTHONPYCACHEPREFIX="$T/pycache" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$HOME" "$(cfg_own)" "$REGATTA_STATE"
printf '[user]\n\tname = CI\n\temail = ci%sexample.invalid\n[init]\n\tdefaultBranch = main\n' '@' > "$GIT_CONFIG_GLOBAL"
echo "== shakedown"
# The ledger's cases mostly wait on git: three parts, and the hosts' three, beside the others, each output kept whole and printed at the end.
pids=""
for k in 1 2 3; do TEST_BUILD_PART="$k/3" python3 "$D/test_build.py" "$T" > "$T/build.$k" 2>&1 & pids="$pids $!"; done
for k in 4 5 6; do TEST_BUILD_PART="$((k - 3))/3" python3 "$D/test_hosts.py" "$T" > "$T/build.$k" 2>&1 & pids="$pids $!"; done
trap '[ -z "$pids" ] || kill $pids 2>/dev/null; wait; rm -rf "$T"' EXIT
python3 "$D/test_shakedown.py" "$T" || exit $?
python3 "$D/test_targets.py" "$T" || exit $?
python3 "$D/test_live.py" "$T" || exit $?
for slot in "$D"/test_slot-*.py; do [ ! -f "$slot" ] || python3 "$slot" || exit $?; done
python3 "$D/test_node.py" "$T" || exit $?
python3 "$D/test_env.py" "$T" || exit $?
# node-up.py stays off the public twin, and so does the case that runs it.
if [ -f "$D/../../wharf-runs/node/node-up.py" ] && [ -f "$D/test_node_up.py" ]; then
  python3 "$D/test_node_up.py" "$T" || exit $?
else
  echo "SKIP test_node_up.py: wharf-runs' node/node-up.py is not in this tree (the public twin)"
fi
k=0 rc=0; for pid in $pids; do k=$((k+1)); wait "$pid" || rc=1; cat "$T/build.$k"; done
pids=""   # reaped: the exit trap must not signal a number another process may hold now
exit "$rc"
