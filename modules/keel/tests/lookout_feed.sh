#!/usr/bin/env bash
# lib/lookout_feed.py: what the watch takes from the account's event feed, what it drops unread, and where its cursor stops.
# One process, no network: the page server is a class in the test. The real one-doc pass over a feed is test_lookout.sh's.
#   bash modules/keel/tests/lookout_feed.sh [Feed.test_<case>…]
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d) && T=$(cd "$T" && pwd -P) || exit 2
trap 'rm -rf "$T"' EXIT
unset CLAUDE_CONFIG_DIR CLAUDE_REPOS_JSON CLAUDE_PROJECT_DIR SHEEP_POLICY_HOME BASH_ENV MEMO_NOW
for v in $(env | sed -n 's/^\(LOOKOUT_WATCH_[A-Z]*\)=.*/\1/p'); do unset "$v"; done
. "$D/config.sh"; keel_config "$T/config"; (cd "$D/../../.." && pwd) > "$T/config/home"
mkdir -p "$T/userdir" "$T/state" "$T/sheep"
export HOME="$T/userdir" XDG_STATE_HOME="$T/xdg" XDG_CONFIG_HOME="$T/xdg-config" SPACESHEEP_CONFIG_DIR="$T/ss-config"
export MEMO_STATE_DIR="$T/state" MEMO_SHEEP_STATE="$T/sheep" LOOKOUT_HOST=laptop REGATTA_LAPTOP=laptop
python3 -W ignore::ResourceWarning "$D/lookout_feed.py" "$@" || { echo "FAIL lookout_feed"; exit 1; }
echo "lookout_feed: all ok"
