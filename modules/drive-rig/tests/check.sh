#!/usr/bin/env bash
# drive-rig's suite: the real command against a stand-in Drive on 127.0.0.1. No Keychain, no gcloud, no Google.
#   bash modules/drive-rig/tests/check.sh
set -eu
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "drive-rig's check" "$0" ${1+"$@"} || exit 2
for v in $(env | sed -nE 's/^((CLAUDE|REGATTA|DISPATCH|DRIVE_LIMITS|DRIVE_RIG|PUBLISH)[A-Za-z0-9_]*)=.*/\1/p'); do unset "$v"; done
unset AUTOFINISH_CALLER_UNATTENDED HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
D="$(cd "$(dirname "$0")" && pwd)"
t_base="${TMPDIR:-/tmp}"
T="$(mktemp -d "${t_base%/}/drive-rig.XXXXXX")" && T="$(cd "$T" && pwd -P)" && [ -n "$T" ] \
  || { echo "drive-rig: no temp root" >&2; exit 2; }
trap 'rm -rf "$T"' EXIT
export GIT_CONFIG_GLOBAL="$T/gitconfig" PYTHONPYCACHEPREFIX="$T/pycache"
printf '[user]\n\tname = Test\n\temail = test%sexample.invalid\n[init]\n\tdefaultBranch = main\n' '@' > "$GIT_CONFIG_GLOBAL"
# each group has a stand-in, a home and a config of its own, so they run at once; every group's words are printed
pids=""
for g in Share Stops Scope Find Download Login; do
  mkdir -p "$T/$g/u"
  HOME="$T/$g/u" REGATTA_CONFIG="$T/$g/cfg" REGATTA_STATE="$T/$g/st" \
    python3 "$D/drive.py" "$T/$g" "$g" </dev/null >"$T/$g.out" 2>&1 &
  pids="$pids $g:$!"
done
rc=0
for p in $pids; do
  wait "${p#*:}" || rc=1
  echo "== drive-rig ${p%%:*}"; cat "$T/${p%%:*}.out"
done
exit "$rc"
