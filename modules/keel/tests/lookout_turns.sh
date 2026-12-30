#!/usr/bin/env bash
# Tests for how fast and in which order the lookout takes a Save in (lookout-pass-faster): a pass's line says where its time
# went, a full pass lets a one-doc pass through between docs, a Save's own doc comes before every other read, and a Save a pull
# by hand took first ends well. A scratch HOME, config, state and origin; every peer and the page are local stand-ins.
#   bash modules/keel/tests/lookout_turns.sh [Turns.test_<case>…]
# Without a case named, each runs in a process and scratch dir of its own, four at once.
#   bash modules/keel/tests/lookout_turns.sh --bench [N]     (N Saves over stand-ins as slow as the real ones; not in the suite)
# The caller's environment keeps its unattended marks: no case here needs an attended one (the armed file is a fixture).
set -u
D="$(cd "$(dirname "$0")" && pwd)"
if [ "$#" = 0 ]; then
  cases=$(sed -n 's/^    def \(test_[A-Za-z0-9_]*\)(self).*/Turns.\1/p' "$D/lookout_turns.py")
  [ -n "$cases" ] || { echo "FAIL lookout_turns: no case found"; exit 1; }   # an empty list: GNU xargs would run this script again
  printf '%s\n' "$cases" | xargs -n 1 -P 4 bash "$D/lookout_turns.sh" || exit 1
  echo "lookout_turns: all ok"; exit 0
fi
T=$(mktemp -d) && T=$(cd "$T" && pwd -P) || exit 2
trap 'rm -rf "$T"' EXIT
unset CLAUDE_CONFIG_DIR CLAUDE_REPOS_JSON CLAUDE_PROJECT_DIR SHEEP_POLICY_HOME BASH_ENV MEMO_NOW KEEL_CHROME CLAUDE_BIN KEEL_VIEWER
. "$D/config.sh"; keel_config "$T/config"; (cd "$D/../../.." && pwd) > "$T/config/home"
keel_git_config "$T/git"
mkdir -p "$T/userdir" "$T/config/keel"; printf 'owner\n' > "$T/config/keel/owner-viewers"
export HOME="$T/userdir" XDG_STATE_HOME="$T/xdg" XDG_CONFIG_HOME="$T/xdg-config" SPACESHEEP_CONFIG_DIR="$T/ss-config"
export KEEL_CACHE_DIR="$T/cache" KEEL_MERMAID_FETCH=0 KEEL_WATCH_LAUNCH_DIR="$T/no-agents" TURNS_T="$T"
export LOOKOUT_PICKUP="" LOOKOUT_DISPATCH="" LOOKOUT_AUTOFINISH="" LOOKOUT_SPARKS="" LOOKOUT_HOST=laptop REGATTA_LAPTOP=laptop
export LOOKOUT_CLAIM_WAIT=0 LOOKOUT_CLAIM_PASS=0
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1" no_proxy="${no_proxy:+$no_proxy,}127.0.0.1"
python3 -W ignore::ResourceWarning "$D/lookout_turns.py" "$@" || exit 1
