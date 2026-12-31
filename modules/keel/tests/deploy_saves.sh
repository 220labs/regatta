#!/usr/bin/env bash
# Tests for keel's strict reads, settlements, lost pages, unshown receipts and publication guard (keel-deploy-saves S12–S16): a room, a pin map or a git that does not read
# whole moves no cursor, writes no pin and draws no page, and settled Saves follow one exact rule. A scratch HOME, config,
# state and origin; spacesheep's CLI and its MCP server are local stand-ins.
#   bash modules/keel/tests/deploy_saves.sh [DeploySaves.test_<case>…]
# Without a case named, each runs in a process and scratch dir of its own, four at once.
# DEPLOY_SAVES_MEMORY=1 uses the same HTTP handlers over byte streams and fresh loaded Keel commands, without sockets.
# KEEL_SAVE_NOTES_ONLY=1 selects the S2 cases when check --only names keel.sh, routed.sh or scope_pages.sh; their full
# default runs retain the subprocess, loopback and broader integration cases for CI.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
if [ "$#" = 0 ]; then
  cases=$(sed -n 's/^    def \(test_[A-Za-z0-9_]*\)(self).*/DeploySaves.\1/p' "$D/deploy_saves.py")
  [ -n "$cases" ] || { echo "FAIL deploy_saves: no case found"; exit 1; }   # an empty list: GNU xargs would run this script again
  printf '%s\n' "$cases" | xargs -n 1 -P 4 bash "$D/deploy_saves.sh" || exit 1
  echo "deploy_saves: all ok"; exit 0
fi
T=$(mktemp -d) && T=$(cd "$T" && pwd -P) || exit 2
trap 'rm -rf "$T"' EXIT
unset CLAUDE_CONFIG_DIR CLAUDE_REPOS_JSON CLAUDE_PROJECT_DIR SHEEP_POLICY_HOME BASH_ENV MEMO_NOW KEEL_CHROME
unset CLAUDE_CODE_SESSION_ID CLAUDE_CODE_ENTRYPOINT CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
. "$D/config.sh"; keel_config "$T/config"; (cd "$D/../../.." && pwd) > "$T/config/home"  # printed commands name this tree's keel
keel_git_config "$T/git"
mkdir -p "$T/config/keel" "$T/userdir"; printf 'sam\n' > "$T/config/keel/owner-viewers"
export HOME="$T/userdir" XDG_STATE_HOME="$T/xdg" XDG_CONFIG_HOME="$T/xdg-config" SPACESHEEP_CONFIG_DIR="$T/ss-config"
export MEMO_SHEEP_STATE="$T/sheep" MEMO_STATE_DIR="$T/state" REGATTA_SHEEP_DIR="$T/budget" KEEL_CACHE_DIR="$T/cache"
export KEEL_MERMAID_FETCH=0 DEPLOY_SAVES_T="$T"
export LOOKOUT_HAIL= LOOKOUT_HARNESS= LOOKOUT_PICKUP= LOOKOUT_DISPATCH= LOOKOUT_DISPATCH_QUEUE= LOOKOUT_AUTOFINISH=
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1" no_proxy="${no_proxy:+$no_proxy,}127.0.0.1"
python3 -W ignore::ResourceWarning "$D/deploy_saves.py" "$@" || exit 1
