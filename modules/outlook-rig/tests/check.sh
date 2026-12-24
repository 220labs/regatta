#!/usr/bin/env bash
# Outlook OAuth and Graph stand-in, in memory: no sockets, account or outside network.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
t_base="${TMPDIR:-/tmp}"
T="$(mktemp -d "${t_base%/}/outlook-rig.XXXXXX")" && T="$(cd "$T" && pwd -P)" && [ -n "$T" ] \
  || { echo "outlook-rig: no temp root" >&2; exit 2; }
trap 'rm -rf "$T"' EXIT
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(REGATTA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p; s/^\(OUTLOOK_RIG_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset AUTOFINISH_CALLER_UNATTENDED HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
export HOME="$T/hm" REGATTA_CONFIG="$T/cfg" REGATTA_STATE="$T/state" TMPDIR="$T"
export PYTHONPYCACHEPREFIX="$T/pycache" GIT_CONFIG_GLOBAL="$T/gitconfig"
mkdir -p "$HOME"
printf '[user]\n\tname = Test\n\temail = test%sexample.invalid\n[init]\n\tdefaultBranch = main\n' '@' > "$GIT_CONFIG_GLOBAL"
python3 "$D/outlook.py" "$T"
python3 "$D/watching.py" "$T" </dev/null
python3 "$D/replying.py" "$T" </dev/null
