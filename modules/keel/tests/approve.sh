#!/usr/bin/env bash
# Tests for the page's Approve as a pull takes it in (keel-approve-split S1): the seal, the verdict and the stamp, on the
# real `sheep pull`. A scratch HOME, config, state and origin; spacesheep's room and CLI are stand-ins. No network.
#   bash modules/keel/tests/approve.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d) && [ -n "$T" ] || exit 1
trap 'rm -rf "$T"' EXIT
. "$D/config.sh"; keel_config "$T/config"; keel_git_config "$T/git-config"; keel_midday
unset CLAUDE_CONFIG_DIR REGATTA_HOME SESSIONPIPE_STATE SESSIONPIPE_CONFIG BASH_ENV
mkdir -p "$T/home" "$T/state" "$T/bin" "$T/config/keel"
printf 'sam\n' > "$T/config/keel/owner-viewers"
export HOME="$T/home" REGATTA_CONFIG="$T/config" XDG_STATE_HOME="$T/state" XDG_CONFIG_HOME="$T/xdg-config"
export MEMO_SHEEP_STATE="$T/state/memo" MEMO_STATE_DIR="$T/state/keel" SPACESHEEP_CONFIG_DIR="$T/ss-config"
export KEEL_WATCH_LAUNCH_DIR="$T/no-agents" KEEL_CACHE_DIR="$T/cache" KEEL_MERMAID_FETCH=0 LOOKOUT_LOCK_WAIT=1
# the CLI: each deploy's page kept as the last, its `-m` label logged
cat > "$T/bin/spacesheep" <<'SH'
#!/usr/bin/env bash
[ "$1" = deploy ] || { echo '{"versions":[]}'; exit 0; }
cp "$2/index.html" "$(dirname "$0")/page.html"
printf '%s\n' "$@" | grep -A1 '^-m$' | tail -1 >> "$(dirname "$0")/deploys"
echo '{"uuid":"sp-1","url":"https://spacesheep.example/sp-1","is_update":true}'
SH
chmod +x "$T/bin/spacesheep"
export MEMO_SHEEP_BIN="$T/bin/spacesheep" SPACESHEEP_KEY=ss_test APPROVE_T="$T"
cp -R "$T/config" "$T/config-events"   # approve.py takes a key away for one of its cases
cp -R "$T/config" "$T/config-act"
cp -R "$T/bin" "$T/bin-act"
cp -R "$T/config" "$T/config-redeploy"
( python3 "$D/approve.py" && python3 "$D/approve_tip.py" ) & pull=$!   # one after the other: both read bin/deploys
REGATTA_CONFIG="$T/config-events" python3 "$D/approve_events.py" > "$T/events.out" 2>&1 & events_pid=$!
REGATTA_CONFIG="$T/config-act" MEMO_SHEEP_BIN="$T/bin-act/spacesheep" python3 "$D/approve_act.py" > "$T/act.out" 2>&1 & act_pid=$!
REGATTA_CONFIG="$T/config-redeploy" python3 "$D/approve_redeploy.py" > "$T/redeploy.out" 2>&1; redeploy=$?
wait "$events_pid"; events=$?
wait "$act_pid"; act=$?
wait "$pull"; pull=$?
cat "$T/events.out" "$T/act.out" "$T/redeploy.out"
[ "$pull" = 0 ] && [ "$events" = 0 ] && [ "$act" = 0 ] && [ "$redeploy" = 0 ]
