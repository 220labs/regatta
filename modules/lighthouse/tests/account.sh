#!/usr/bin/env bash
# Tests for bin/account — a scratch HOME with two config dirs, a fixture registry and a stub
# `claude` that answers the get_usage control request and `auth status` from per-dir fixtures and
# logs every probe. No network, no real login touched.
# Every name is made up: labels, hosts, repos. The config dir is a scratch one that plays an
# overlay (its regatta/overlay marker names a checkout holding a worktree_allow.py and a bootstrap.sh
# stub), with the private values the core asks for there; since B14b the core never looks for a tool there.
#   bash modules/lighthouse/tests/account.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
fails=0
# local check(): dumps $T/out on failure (kept as variant of suite.sh)
check() { broke check "$@" && { fails=$((fails+1)); return; }; if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; [ ! -f "$T/out" ] || sed 's/^/         | /' "$T/out"; fails=$((fails+1)); fi; }
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }

# a dispatched or unattended run's environment (CLAUDE_UNATTENDED refuses `refresh --force`): hooks.sh's reset
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_HOME REGATTA_LEGACY REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED WEEKLY_RUN
# account reads these (doctor's `blind`, orca-sync's VS Code step): a run over ssh, as dispatch's
# are, would otherwise fail seven cases (B9 review)
unset SSH_CONNECTION SSH_CLIENT SSH_TTY
python3 "$(dirname "$0")/account_finish.py" || exit 1
[ "${1:-}" != --finish-ceiling ] || exit 0
python3 "$(dirname "$0")/account_drive.py" || exit 1
# Outside claude-host unless a case says otherwise: a dispatched session runs this suite under claude-host,
# a terminal and the CI runner outside it, and the Drive-backed reads differ by it (S4, the core's claude_host())
export REGATTA_CLAUDE_HOST=0
# the stand-in drive: a link under $T is a link into a cloud drive (the core's drive_backed()); a plain file is not
export REGATTA_DRIVE_ROOTS="$T"
export HOME="$T/home" TZ=America/Los_Angeles REGATTA_CONFIG="$T/config"
# a recursive delete under HOME goes through rm_own: only under this suite's own $T, so a block of the
# suite run outside it (its HOME the real one; F2, 2026-10-25) deletes nothing (the core's check, home_rm)
# the scratch commits' identity: with HOME moved, check.yml's is gone (AGENTS.md, the HOME-move trap)
export GIT_CONFIG_GLOBAL="$T/gitconfig"
git config --global user.name t; git config --global user.email t@t; git config --global init.defaultBranch main
OV="$T/overlay"; mkdir -p "$(cfg_own regatta)" "$(cfg_own lighthouse)" "$(cfg_own wharf-runs)" "$OV/hooks"
echo "$OV" > "$(cfg_own regatta/overlay)"; : > "$OV/hooks/worktree_allow.py"; printf '#!/bin/sh
exit 0
' > "$OV/bootstrap.sh"; chmod +x "$OV/bootstrap.sh"
echo Owner > "$(cfg_own regatta/owner)"; printf 'cv
privy
' > "$(cfg_own regatta/guarded)"
: > "$(cfg_own regatta/orca-deny)"; echo '~/usage' > "$(cfg_own regatta/log-dir)"   # orca-deny: written empty, as the overlay does, read by nothing since deny-drift
echo '~/projects' > "$(cfg_own regatta/projects)"; echo privy > "$(cfg_own lighthouse/vault)"
echo server:server-claude > "$(cfg_own wharf-runs/ssh)"
printf '*:mode=advise\n' > "$(cfg_own lighthouse/drain)"   # the cases below are the static walk; the shipped default is on (account-drain S7)
unset CLAUDE_CONFIG_DIR
P1="$HOME/.claude"; S1="$HOME/.claude-spare"
mkdir -p "$P1" "$S1"
# each holds the /finish skill, as a linked login dir does (another dir's skills/ a link to the default's, as account add
# makes it): a landing's pick skips a Claude home without it
mkdir -p "$P1/skills/finish"; : > "$P1/skills/finish/SKILL.md"; ln -s "$P1/skills" "$S1/skills"
# Signed in, as the login guard reads a home (bin/account's header, "The login guard"): .claude.json's oauthAccount
# and a credential. The keychain is a stand-in on every OS (ACCOUNT_SECURITY): an entry is a file named for its
# service under $T/keychain, $T/keychain-locked makes every lookup answer as a locked keychain does over ssh (36).
creds() { echo '{"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}' > "$1/.credentials.json"; }
# signed: both homes back to the baseline sign-in, after a section that rewrote or removed it
signed() {
  echo '{"oauthAccount": {"accountUuid": "u-main-0001", "emailAddress": "m@example.com"}}' > "$HOME/.claude.json"
  echo '{"oauthAccount": {"accountUuid": "u-spare-0001", "emailAddress": "y@example.com"}}' > "$S1/.claude.json"
  creds "$P1"; creds "$S1"
}
signed
# a logins file that describes no row: every row is judged as before but for (a); the guard's cases write their own
echo '{"logins": {}}' > "$(cfg_own lighthouse/logins.json)"
mkdir -p "$T/keychain"
cat > "$T/security" <<'EOF'
#!/bin/sh
[ "$1" = find-generic-password ] && [ "$2" = -s ] || exit 2
[ -f "$T_KEYCHAIN-locked" ] && exit 36
[ -f "$T_KEYCHAIN/$3" ] && exit 0
exit 44
EOF
chmod +x "$T/security"; export ACCOUNT_SECURITY="$T/security" T_KEYCHAIN="$T/keychain"
# what a plain bootstrap.sh run leaves in ~/.claude: the full memory file and the employer one
# (bin/account links a dir's CLAUDE.md to them, and never to a file that does not exist)
printf '@~/projects/privy/me/core.md\n' > "$P1/CLAUDE.md"; printf '@~/projects/privy/me/core.md\n' > "$P1/CLAUDE-work.md"
export ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_CLAUDE="$T/claude" ACCOUNT_CODE="$T/no-code" ACCOUNT_ORCA="$T/no-orca" ACCOUNT_AGY="$T/no-agy"   # never the real VS Code, Orca or agy
cat > "$ACCOUNTS_FILE" <<'EOF'
{"accounts": [
  {"label": "spare", "provider": "claude", "home": "~/.claude-spare",
   "rules": {"week_max": 70, "window_max": 50, "reserve": {"day": "Saturday", "week_max": 100}}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}},
  {"label": "oa", "provider": "codex", "home": "~/.codex-oa", "enabled": false,
   "rules": {"week_max": 90, "window_max": 50}}],
 "capabilities": {"codex": ["review"]}}
EOF
# The stub: usage from <dir>/stub-usage.json as "5h week [locked]", where <dir> is
# CLAUDE_CONFIG_DIR or ~/.claude; one line per probe in $T/probes. <dir>/stub-resets, when present,
# is the 5-hour reset as a JSON value (a quoted time, or null): pace's cases set it.
cat > "$T/claude" <<'EOF'
#!/bin/sh
dir="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
[ "$1" = --version ] && { [ -f "$T_NOVERSION" ] || echo "2.1.310 (Claude Code)"; exit 0; }
if [ "$1" = auth ]; then
  [ -n "${T_AUTH_PROBES:-}" ] && echo "$dir" >> "$T_AUTH_PROBES"
  # <dir>/stub-login-ends: loginExpiresAt as a JSON value (Claude Code 2.1.318+; the login's end, orca-logins S2)
  [ -f "$dir/stub-auth-none" ] && { echo "not json"; exit 1; }   # an answer that does not read (a timeout's stand-in)
  le=; [ -f "$dir/stub-login-ends" ] && le=", \"loginExpiresAt\": $(cat "$dir/stub-login-ends")"
  # an API key or token in the env outranks the dir's login and names no end date (Claude Code 2.1.330, probed);
  # <dir>/stub-auth-method answers that shape unless an env override below reaches the call
  am='"claude.ai"'; [ -f "$dir/stub-auth-method" ] && { am="\"$(cat "$dir/stub-auth-method")\""; le=; }
  [ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}${ANTHROPIC_AUTH_TOKEN:-}" ] && { am='"oauth_token"'; le=; }
  [ -n "${ANTHROPIC_API_KEY:-}" ] && { am='"api_key"'; le=; }
  [ -n "${CLAUDE_CODE_USE_BEDROCK:-}" ] && { am='"third_party"'; le=; }
  [ -n "${ANTHROPIC_FEDERATION_RULE_ID:-}" ] && [ -n "${ANTHROPIC_ORGANIZATION_ID:-}" ] && { am='"oauth_token"'; le=; }
  [ -n "${ANTHROPIC_UNIX_SOCKET:-}" ] && [ -z "${CLAUDE_CODE_OAUTH_TOKEN:-}" ] && le=   # claude.ai kept, its date hidden
  [ -n "${CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR:-}" ] && le=   # its name alone, the fd closed: claude.ai kept, the date hidden (2.1.331)
  # every override name that reached the call, one a line in $T_AUTH_ENV (account's login_env must drop each)
  [ -n "${T_AUTH_ENV:-}" ] && { env | grep -oE '^(CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_AUTH_TOKEN|ANTHROPIC_API_KEY|ANTHROPIC_FEDERATION_RULE_ID|ANTHROPIC_ORGANIZATION_ID|ANTHROPIC_PROFILE|ANTHROPIC_UNIX_SOCKET|CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR|CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR|CLAUDE_CODE_USE_[A-Z_]*)=' >> "$T_AUTH_ENV" || true; }
  if [ -f "$dir/stub-login" ]; then echo "{\"loggedIn\": true, \"authMethod\": $am, \"email\": \"$(cat "$dir/stub-login")\", \"subscriptionType\": \"pro\"$le}"
  elif [ -f "$dir/.oauth-token" ] && [ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}" ] && [ ! -f "$dir/stub-token-dead" ]; then echo '{"loggedIn": true, "authMethod": "oauth_token"}'
  else echo '{"loggedIn": false, "authMethod": "none", "loginExpiresAt": null}'; exit 1; fi   # 2.1.330's own shape
  exit 0
fi
# a token row's Fable room call (fable_room): <dir>/stub-fable-call is its stream-json answer, none an answer of nothing
case " $* " in *" --model fable "*)
  echo "$dir:fable" >> "$T_PROBES"
  [ -f "$dir/stub-fable-call" ] && cat "$dir/stub-fable-call"
  exit 0;;
esac
if [ "$1" = -p ] && [ "${2:-}" = ok ] && [ -f "$dir/stub-haiku-rl" ]; then
  echo "$dir:haiku" >> "$T_PROBES"
  cat "$dir/stub-haiku-rl"
  exit "${T_HAIKU_RC:-0}"
fi
cat > /dev/null
echo "$dir" >> "$T_PROBES"
# what get_usage answers when no login reaches the server: success, every figure null (the always-on Mac, 2026-10-18)
[ -f "$dir/stub-nologin" ] && { echo '{"type":"control_response","response":{"subtype":"success","request_id":"u1","response":{"subscription_type":null,"rate_limits_available":false,"rate_limits":null}}}'; exit 0; }
[ -f "$dir/stub-usage" ] || exit 1
# another probe of the login, begun later, cached its answer while this one ran (claude-lock-reread's race cases)
[ -f "$dir/stub-precache" ] && cp "$dir/stub-precache" "$dir/usage-probe.json"
set -- $(cat "$dir/stub-usage")
lock=null; [ "${3:-}" = locked ] && lock='"rate_limited"'
fr='"2026-10-07T22:00:00+00:00"'; [ -f "$dir/stub-resets" ] && fr=$(cat "$dir/stub-resets")
wr='"2026-10-10T20:00:00+00:00"'; [ -f "$dir/stub-week-resets" ] && wr=$(cat "$dir/stub-week-resets")
echo '{"type":"system","subtype":"init"}'
lim=''
fw=37; [ -s "$dir/stub-fable" ] && fw=$(cat "$dir/stub-fable")   # stub-fable's text, when any, is Fable's week
[ -f "$dir/stub-fable" ] && lim=',"limits":[{"kind":"weekly_all","scope":null},{"kind":"weekly_scoped","percent":'"$fw"',"resets_at":'"$wr"',"scope":{"model":{"id":null,"display_name":"Fable"}}}]'
[ -f "$dir/stub-nofable" ] && lim=',"limits":[{"kind":"session","scope":null},{"kind":"weekly_all","scope":null}]'
# paid overage on, in the get_usage answer's shape (probed 2026-10-24: rate_limits.extra_usage)
[ -f "$dir/stub-overage" ] && lim="$lim"',"extra_usage":{"is_enabled":true,"monthly_limit":4000,"used_credits":120,"utilization":3,"currency":"USD","user_disabled":false,"spend_limit_reached":false}'
# on for the org, switched off by the user: it cannot bill (the /usage cache's field; the finish review)
[ -f "$dir/stub-overage-off" ] && lim="$lim"',"extra_usage":{"is_enabled":true,"user_disabled":true}'
echo "{\"type\":\"control_response\",\"response\":{\"subtype\":\"success\",\"request_id\":\"u1\",\"response\":{\"subscription_type\":\"pro\",\"rate_limits\":{\"five_hour\":{\"utilization\":$1,\"resets_at\":$fr,\"locked_reason\":$lock},\"seven_day\":{\"utilization\":$2,\"resets_at\":$wr,\"locked_reason\":null}$lim}}}}"
EOF
chmod +x "$T/claude"
export T_PROBES="$T/probes" T_NOVERSION="$T/no-version" ACCOUNT_SETTLE=0
export CLOCK_CANARY_DIR="$T/canary"
at() { python3 -c "import datetime as d,zoneinfo as z;print(d.datetime($1,tzinfo=z.ZoneInfo('America/Los_Angeles')).timestamp())"; }
WED=$(at 2026,10,7,12); SAT=$(at 2026,10,10,10); THU=$(at 2026,10,8,12); TUE=$(at 2026,10,6,12)
A() { python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
reset() { rm -f "$P1/usage-probe.json" "$S1/usage-probe.json" "$P1/usage-probe.tried" "$S1/usage-probe.tried" "$P1/exhaustion.jsonl" "$S1/exhaustion.jsonl" "$T/probes" "$P1/stub-resets" "$S1/stub-resets" "$P1/stub-week-resets" "$S1/stub-week-resets"; }
# the 5-hour reset <minutes> after <epoch>, as the stub's stub-resets wants it (a quoted UTC time)
resets() { python3 -c "import datetime as d;print('\"%s\"' % d.datetime.fromtimestamp($2 + $3 * 60, d.timezone.utc).isoformat())" > "$1/stub-resets"; }
use() { echo "$2" > "$1/stub-usage"; }
field() { python3 -c "import json,sys;d=json.load(open('$T/out'));print(d$1)"; }

echo "times sent between hosts name their zone (accounts-todo)"
python3 - "$B/account" <<'PY' || fails=$((fails+1))
import datetime as dt
import importlib.machinery
import importlib.util
import os
import sys
import time

loader = importlib.machinery.SourceFileLoader("account_times", sys.argv[1])
a = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(a)
for zone, expected in (
    ("UTC", ("Sun 08:30 UTC", "Sun 09:30 UTC", "Nov 9 09:30 UTC", "Oct 30 08:30 UTC")),
    ("America/Los_Angeles", ("Sun 01:30 PDT", "Sun 01:30 PST", "Nov 9 01:30 PST", "Oct 30 01:30 PDT")),
):
    os.environ["TZ"] = zone
    time.tzset()
    # The repeated hour at the autumn transition: the same clock face names different instants.
    before = dt.datetime(2026, 11, 1, 8, 30, tzinfo=dt.timezone.utc).timestamp()
    after = before + 3600
    a.now = lambda: before - 3600
    got = (a.when(before), a.when(after), a.when(after + 8 * 86400), a.ended_when(before - 2 * 86400))
    assert got == expected, (zone, got, expected)
    assert a.fable_src({"fable_probe": {"at": after, "status": "allowed"}}) == (
        "probed " + expected[1][4:] + ", allowed")
    assert a.when(None) == a.ended_when(None) == "?"
print("  ok   UTC and Pacific, repeated daylight-saving hour, distant resets, past ends and probe times")
PY

echo "pick — the walk (design section 2c, D2)"
reset; use "$S1" "10 40"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$WED A pick --json)" 0 "a secondary with room"
check "$(field "['account']") $(field "['env']['CLAUDE_CONFIG_DIR']")" "spare $S1" "…is picked first, with its config dir as the env"
check "$(wc -l < "$T/probes" | tr -d ' ')" 1 "…and the primary is never probed (stops at the first that qualifies)"
check "$(ACCOUNT_NOW=$WED A pick --json; wc -l < "$T/probes" | tr -d ' ')" "0
1" "a second pick within 60 s probes nothing (R4)"
reset; use "$S1" "10 75"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']") $(field "['env']")" "0 main {}" "75% of the week on a Wednesday → the primary, with an empty env"
has "$T/out" "week 75% ≥ 70% (week ceiling)" "…naming why the secondary was skipped"
reset; use "$S1" "10 75"
check "$(ACCOUNT_NOW=$SAT A pick --json) $(field "['account']")" "0 spare" "75% on a Saturday → the secondary (its reserve day)"
has "$T/out" "Saturday reserve" "…and says so"

echo "finish ceiling — a launcher receipt, never a build flag"
cat > "$T/finish-pick.py" <<'PY'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import common
with common.finish_pick_env() as (env, fds):
    result = subprocess.run([sys.executable, sys.argv[2], "pick", "--for", "finish", "--json"] + sys.argv[3:],
                            env=env, pass_fds=fds)
sys.exit(result.returncode)
PY
FC="$(cfg_own lighthouse/week-max-finish)"
F() { python3 "$T/finish-pick.py" "$B/../../regatta/hooks" "$B/account" "$@" > "$T/out" 2> "$T/finish.err"; echo $?; }
reset; use "$S1" "10 92"; use "$P1" "10 100"
printf 'spare:97\n' > "$FC"
check "$(ACCOUNT_NOW=$WED F) $(field "['account']")" "0 spare" "a finish at 92% runs under its 97% ceiling"
has "$T/out" "week 92% < 97% (finish ceiling)" "the verdict names the finish ceiling"
check "$(ACCOUNT_NOW=$WED A pick --json)" 3 "the same reading refuses a build"
check "$(REGATTA_UNATTENDED=dispatch ACCOUNT_NOW=$WED A pick --for finish --json)" 3 "an unattended build naming finish by hand is still a build"
check "$(ACCOUNT_NOW=$WED A pick --for finish --json)" 3 "an attended caller naming finish also needs the launcher receipt"
check "$(REGATTA_FINISH_PICK_FD=finish ACCOUNT_NOW=$WED A pick --for finish --json)" 3 "an environment word is no receipt"
check "$(REGATTA_FINISH_PICK_FD=999999 ACCOUNT_NOW=$WED A pick --for finish --json)" 3 "a closed descriptor grants nothing"
reset; use "$S1" "10 97"
check "$(ACCOUNT_NOW=$WED F)" 3 "at the finish ceiling the login is refused"
has "$T/out" "week 97% ≥ 97% (finish ceiling)" "the refusal names the finish ceiling"
reset; use "$S1" "10 98"
check "$(ACCOUNT_NOW=$WED F)" 3 "above the finish ceiling is refused too"
# every launcher's pick passes --overdraw: the shape the cases above must also hold in
reset; use "$S1" "10 97"
check "$(ACCOUNT_NOW=$WED F --overdraw --job b)" 3 "the overdraw never lifts a landing at its finish ceiling"
has "$T/out" "week 97% ≥ 97% (finish ceiling)" "…the finish ceiling refused it"
reset; use "$S1" "10 98"
check "$(ACCOUNT_NOW=$WED F --overdraw --job b)" 3 "…nor over it"
reset; use "$S1" "10 92"
check "$(ACCOUNT_NOW=$WED F --overdraw --job b) $(field "['account']")" "0 spare" "under it, the launcher's own shape picks the login"
hasnt "$T/out" '"overdraw"' "…as a finish ceiling, no overdraw to log"
rm -f "$FC"; reset; use "$S1" "10 98"
check "$(ACCOUNT_NOW=$WED F --overdraw --job b) $(field "['account']")" "0 spare" "with no finish line the overdraw still lifts a landing"
printf 'spare:97\n' > "$FC"
# the /finish skill guard (node-login-links, 2026-11-09): a landing's pick skips a Claude home without the skill, a
# build's never asks, and a pinned ship moves (wharf-runs' has_finish, the rule it reads, is test_finish_capable's)
reset; use "$S1" "10 92"; use "$P1" "10 10"; mv "$S1/skills" "$S1/skills.away"
check "$(ACCOUNT_NOW=$WED F) $(field "['account']")" "0 main" "a landing's pick passes over a login dir with no /finish skill"
has "$T/out" "no /finish skill in $S1/skills, so a landing there reads 'Unknown command: /finish'" "…naming the dir and why"
reset; use "$S1" "10 20"   # under spare's own build bar (70%): only the guard can refuse it
check "$(ACCOUNT_NOW=$WED A pick --for finish --json) $(field "['account']")" "0 main" "…with no launcher receipt too (the guard reads the purpose, the receipt the ceiling)"
has "$T/out" "no /finish skill in $S1/skills" "…refused by the guard, not by a ceiling"
reset; use "$S1" "10 20"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a build's pick never asks for the skill"
reset; use "$S1" "10 92"
mv "$P1/skills" "$P1/skills.away"
check "$(ACCOUNT_NOW=$WED F)" 3 "neither home holds it: no landing runs, the primary's at-once road included"
has "$T/out" "no /finish skill in $P1/skills" "…the primary's reason names its dir"
rm_own "$P1/usage-probe.json"; : > "$P1/stub-nologin"
check "$(ACCOUNT_NOW=$WED F)" 3 "…the primary's at-once road on unknown limits passes it over too"
rm -f "$P1/stub-nologin"; mv "$P1/skills.away" "$P1/skills"
reset; use "$S1" "10 92"; use "$P1" "10 10"
ACCOUNT_NOW=$WED A ships --pin pr/landing spare > /dev/null
check "$(ACCOUNT_NOW=$WED F --ship pr/landing) $(field "['account']")" "0 main" "a ship pinned to that login moves off it for a landing"
has "$T/out" "spare is without the /finish skill" "…saying why it moved"
rm -f "$P1/account-ships.json"; mv "$S1/skills.away" "$S1/skills"; use "$P1" "10 100"   # the block above's reading again
# a row that sets no ceiling of its own, under a fleet-wide week-max: where a `*:` finish line may stand at all, so
# a bad own line above it would widen if it fell through
cat > "$T/finish-open.json" <<'EOF'
{"accounts": [
  {"label": "spare", "provider": "claude", "home": "~/.claude-spare", "rules": {"window_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "rules": {"week_max": 95, "window_max": 80}}]}
EOF
sed 's/"window_max": 50}/"window_max": 50, "overdraw": false}/' "$T/finish-open.json" > "$T/finish-seat.json"
sed 's/"window_max": 50}/"window_max": 50, "overdraw": "no"}/' "$T/finish-open.json" > "$T/finish-stray.json"
cat > "$T/finish-prim.json" <<'EOF'
{"accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "rules": {"window_max": 80}}]}
EOF
WM="$(cfg_own lighthouse/week-max)"
printf '*:80\n' > "$WM"
reset; use "$S1" "10 92"; printf '*:97\n' > "$FC"
check "$(ACCOUNTS_FILE=$T/finish-open.json ACCOUNT_NOW=$WED F) $(field "['account']")" "0 spare" "a wildcard raises a row that sets no ceiling of its own"
has "$T/out" "week 92% < 97% (finish ceiling)" "…named as the finish ceiling"
reset; use "$S1" "10 92"
check "$(ACCOUNTS_FILE=$T/finish-seat.json ACCOUNT_NOW=$WED F)" 3 "a wildcard never raises a seat kept out of the overdraw"
reset; use "$S1" "10 92"
check "$(ACCOUNTS_FILE=$T/finish-stray.json ACCOUNT_NOW=$WED F)" 3 "nor a row whose rules.overdraw is no boolean"
check "$(grep -c 'is not true or false' "$T/finish.err")" 1 "…said once, though every judge asks"
reset; use "$P1" "10 92"
check "$(ACCOUNTS_FILE=$T/finish-prim.json ACCOUNT_NOW=$WED F)" 3 "nor a primary with no overdraw key, whose routines need its week"
reset; use "$P1" "10 100"; use "$S1" "10 92"
reset; use "$S1" "10 92"; printf 'spare:85\n*:80\n' > "$WM"
check "$(ACCOUNTS_FILE=$T/finish-open.json ACCOUNT_NOW=$WED F)" 3 "a wildcard never raises a login's own live week-max line"
has "$T/out" "week 92% ≥ 85% (week ceiling, live)" "…which still judges"
printf '*:80\n' > "$WM"
for bad in bad nan inf 101 0 -1; do
  reset; use "$S1" "10 92"; printf 'spare:%s\n*:99\n' "$bad" > "$FC"
  check "$(ACCOUNTS_FILE=$T/finish-open.json ACCOUNT_NOW=$WED F)" 3 "a finish line of $bad leaves the week ceiling, never the wildcard"
  has "$T/out" "week 92% ≥ 80% (week ceiling, live)" "the normal ceiling still judges"
  check "$(grep -c 'is no ceiling' "$T/finish.err")" 1 "the bad line is said once on stderr, outside the JSON"
done
for bad in 'spare 60' 'spare=60' '60'; do
  reset; use "$S1" "10 92"; printf '%s\n*:99\n' "$bad" > "$FC"
  check "$(ACCOUNTS_FILE=$T/finish-open.json ACCOUNT_NOW=$WED F)" 3 "a finish line [$bad] with no login in it takes the wildcard out"
  check "$(grep -c 'is no login ceiling' "$T/finish.err")" 1 "…said once on stderr"
  # after a good line the core folds it into that entry, so no line has no login: the value is what shows it
  reset; use "$S1" "10 92"; printf 'other:95\n%s\n*:99\n' "$bad" > "$FC"
  check "$(ACCOUNTS_FILE=$T/finish-open.json ACCOUNT_NOW=$WED F)" 3 "…and after a good line too"
  has "$T/finish.err" "its \`*:\` line raises nothing" "…said on stderr"
done
reset; use "$S1" "10 92"; printf 'spare:97\nother:bad\n*:99\n' > "$FC"
check "$(ACCOUNTS_FILE=$T/finish-open.json ACCOUNT_NOW=$WED F) $(field "['account']")" "0 spare" "another login's bad line leaves a good own line standing"
rm -f "$WM"
# the brief's amendment: a finish line is per login of any provider, and every pick that judges a week ceiling reads it
CX="$T/codex-fin"; mkdir -p "$CX"
cat > "$T/finish-codex.json" <<EOF
{"accounts": [{"label": "codex-fin", "provider": "codex", "home": "$CX", "rules": {"week_max": 90}}]}
EOF
python3 -c "import json,sys;json.dump({'at': float(sys.argv[2]), 'limits': {'five_hour': 10, 'seven_day': 92}}, open(sys.argv[1] + '/usage-probe.json', 'w'))" "$CX" "$WED"
printf 'codex-fin:97\n' > "$FC"
check "$(ACCOUNTS_FILE=$T/finish-codex.json ACCOUNT_NOW=$WED F --provider codex --cached) $(field "['account']")" "0 codex-fin" "a Codex login's finish past its week ceiling, under its finish line"
has "$T/out" "week 92% < 97% (finish ceiling)" "…named as the finish ceiling"
check "$(ACCOUNTS_FILE=$T/finish-codex.json ACCOUNT_NOW=$WED A pick --provider codex --cached --json)" 3 "the same reading refuses a Codex build"
has "$T/out" "week 92% ≥ 90% (week ceiling)" "…at its week ceiling"
reset; use "$S1" "10 92"; printf '*:97\n' > "$FC"
check "$(ACCOUNT_NOW=$WED F)" 3 "a wildcard never raises a row's own registry ceiling"
has "$T/out" "week 92% ≥ 70% (week ceiling)" "…which still judges"
printf 'spare:60\n*:99\n' > "$FC"
check "$(ACCOUNT_NOW=$WED F)" 3 "a lower own line leaves the normal ceiling and shadows the wildcard"
rm -f "$FC"
check "$(ACCOUNT_NOW=$WED F)" 3 "an absent finish limit leaves the normal ceiling"
printf 'spare:97\n' > "$FC"
reset; use "$S1" "90 92"
check "$(ACCOUNT_NOW=$WED F)" 3 "the finish allowance does not lift the 5-hour limit"
reset; use "$S1" "10 92 locked"
check "$(ACCOUNT_NOW=$WED F)" 3 "a finish ceiling does not lift a cooldown"
reset; use "$S1" "10 92"
mkdir -p "$(cfg_own live/lighthouse)"
printf '\377' > "$(cfg_own live/lighthouse/week-max-finish)"
check "$(ACCOUNT_NOW=$WED F)" 3 "an unreadable live layer never falls back to a widening base"
has "$T/finish.err" "could not be read; the week ceiling judges" "the unreadable key is said once"
rm -f "$(cfg_own live/lighthouse/week-max-finish)"
cat > "$T/finish-denied.py" <<'PY'
import errno, os, runpy, sys
from pathlib import Path
from unittest.mock import patch

tool = sys.argv.pop()
layer = Path(os.environ["REGATTA_CONFIG"]) / "live/lighthouse/week-max-finish"
def denied(method):
    def call(path, *args, **kwargs):
        if path == layer:
            raise PermissionError(errno.EACCES, "Permission denied", str(path))
        return method(path, *args, **kwargs)
    return call
def predicate(method):
    def call(path, *args, **kwargs):
        try:
            return method(path, *args, **kwargs)
        except OSError:
            return False
    return call
# Python 3.14 predicates hide the inaccessible directory. Explicit status and read calls still
# raise: simulate both on every supported Python, without depending on the test user's privileges.
with patch.object(Path, "stat", denied(Path.stat)), patch.object(Path, "lstat", denied(Path.lstat)), \
     patch.object(Path, "read_text", denied(Path.read_text)), \
     patch.object(Path, "is_file", predicate(Path.is_file)), \
     patch.object(Path, "exists", predicate(Path.exists)), \
     patch.object(Path, "is_symlink", predicate(Path.is_symlink)):
    sys.argv[0] = tool
    runpy.run_path(tool, run_name="__main__")
PY
ACCOUNT_NOW=$WED python3 "$T/finish-pick.py" "$B/../../regatta/hooks" "$T/finish-denied.py" "$B/account" > "$T/out" 2> "$T/finish.err"
check "$?" 3 "an inaccessible live directory never admits a finish from a readable base (Python 3.14 predicates)"
has "$T/out" "week 92% ≥ 70% (week ceiling)" "the inaccessible layer retains the normal ceiling"
check "$(grep -c 'could not be read; the week ceiling judges' "$T/finish.err")" 1 "the inaccessible layer is said once, outside the JSON"
ln -s "$T/missing-finish-limit" "$(cfg_own live/lighthouse/week-max-finish)"
check "$(ACCOUNT_NOW=$WED F)" 3 "a dangling live layer never falls back to a widening base"
check "$(grep -c 'could not be read; the week ceiling judges' "$T/finish.err")" 1 "the dangling layer is said once"
rm -f "$(cfg_own live/lighthouse/week-max-finish)" "$FC"
reset
reset; use "$S1" "60 10"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a 5-hour window over 50% → the primary"
reset; use "$S1" "10 10"
check "$(ACCOUNT_NOW=$WED A pick --bound --json) $(field "['account']")" "0 main" "--bound (account-bound work) → the primary, even with room elsewhere"

echo "budgets — the owner's file overrides a row's ceilings (2026-10-31)"
BF="$ACCOUNTS_FILE.budgets"
reset; use "$S1" "10 75"; use "$P1" "10 10"
echo '{"_note": "the owner edits this", "spare": {"week_max": 100}}' > "$BF"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "75% on a Wednesday with spare's week_max 100 in budgets.json → the secondary"
has "$T/out" "week 75% < 100% (week ceiling, budgets.json)" "…naming the file as the ceiling's source"
reset; use "$S1" "10 75"
echo '{"spare": {"week_max": "lots", "colour": 3}}' > "$BF"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a value that is no number → the registry's 70% stands"
A pick > /dev/null
has "$T/out" "spare.week_max 'lots' is not one of" "…said on stderr, outside --json"
has "$T/out" "spare.colour 3 is not one of" "…an unknown key too"
reset; use "$S1" "10 99"
echo '{"spare": {"week_max": NaN, "window_max": -5}}' > "$BF"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a NaN week_max (json reads it as a number) is skipped: the registry's 70% stands"
A pick > /dev/null
has "$T/out" "spare.week_max nan is not one of" "…said on stderr, as is a negative one"
has "$T/out" "spare.window_max -5 is not one of" "…a negative window_max too"
reset; use "$S1" "10 75"
rm -f "$(dirname "$BF")/.$(basename "$BF").last"; echo '{"spare": {"week_max": 100' > "$BF"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a torn budgets file with no copy → the registry's ceilings stand, never a failed pick"
A pick > /dev/null
has "$T/out" "the registry's ceilings stand" "…said on stderr, outside --json"
rm -f "$BF" "$(dirname "$BF")/.$(basename "$BF").last"
echo "budgets — an owner's cap is a cap: it caps the reserve too (budgets-edges, 2026-11-02)"
reset; use "$S1" "10 75"; use "$P1" "10 10"; echo '"2026-10-14T20:00:00+00:00"' > "$S1/stub-week-resets"
echo '{"spare": {"week_max": 60}}' > "$BF"
check "$(ACCOUNT_NOW=$SAT A pick --json) $(field "['account']")" "0 main" "75% on spare's Saturday reserve (100) with budgets.json's week_max 60 (mid-week reset, above week pace) → the primary"
has "$T/out" "week 75% ≥ 60% (Saturday reserve, capped by budgets.json)" "…the reason naming both"
reset; use "$S1" "10 75"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$SAT A pick --json) $(field "['account']")" "0 spare" "…near week reset (3 h left, pace 98%), D1 week pace lifts the capped soft reserve"
has "$T/out" "under pace 98% (soft 60% Saturday reserve, capped by budgets.json)" "…naming week pace and the capped soft reserve"
reset; use "$S1" "10 75"
echo '{"spare": {"week_max": 100}}' > "$BF"
check "$(ACCOUNT_NOW=$SAT A pick --json) $(field "['account']")" "0 spare" "a budget no tighter than the reserve leaves the reserve's 100"
has "$T/out" "week 75% < 100% (Saturday reserve)" "…named as the reserve alone"
reset; use "$S1" "10 90"
echo '{"spare": {"week_max": 85}}' > "$BF"
check "$(ACCOUNT_NOW=$SAT A pick --json) $(field "['account']")" "0 spare" \
  "a loosening budget (85 over the registry's 70) is no cap: 90% on the Saturday reserve still runs under its 100"
has "$T/out" "week 90% < 100% (Saturday reserve)" "…named as the reserve alone"
check "$(python3 - "$B/account" <<'PY2' 2>&1
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_res", sys.argv[1]).load_module()
t = 1_800_000_000
row = {"label": "acct-res", "rules": {"week_max": 50, "reserve": {"last_hours": 24, "week_max": 100}}}
print(a.ceiling(dict(row, budgeted=["week_max"]), {"seven_day_resets": t + 3600}, t),
      a.ceiling(row, {"seven_day_resets": t + 3600}, t),
      a.ceiling(dict(row, budgeted=["week_max"]), {"seven_day_resets": t + 90000}, t))
print(a.ceiling(dict(row, budgeted=["week_max"], registry_week_max=40), {"seven_day_resets": t + 3600}, t),
      a.ceiling({"label": "acct-res", "budgeted": ["week_max"], "rules": {"week_max": 50, "reserve": {"last_hours": 24, "week_max": float("nan")}}},
                {"seven_day_resets": t + 3600}, t))
low = {"label": "acct-res", "budgeted": ["week_max"], "registry_week_max": 70, "rules": {"week_max": 60, "reserve": {"last_hours": 24, "week_max": 50}}}
print(a.ceiling(low, {"seven_day_resets": t + 3600}, t))
lr = dict(row, budgeted=["week_max"], registry_week_max=70)
a._WEEK_MAX = {"acct-res": "95"}
print(a.ceiling(lr, {"seven_day_resets": t + 3600}, t), a.ceiling(lr, {"seven_day_resets": t + 90000}, t))
a._WEEK_MAX = {"acct-res": "25"}
print(a.ceiling(lr, {"seven_day_resets": t + 3600}, t), a.ceiling(lr, {"seven_day_resets": t + 90000}, t))
loose = dict(row, budgeted=["week_max"], registry_week_max=40)   # the budget's 50 loosens the registry's 40
a._WEEK_MAX = {"acct-res": "30"}
print(a.ceiling(loose, {"seven_day_resets": t + 3600}, t), a.ceiling(row, {"seven_day_resets": t + 3600}, t))
PY2
)" "(50, 'last 24 h of the week, capped by budgets.json') (100, 'last 24 h of the week') (50, 'week ceiling, budgets.json')
(100, 'last 24 h of the week') (50, 'last 24 h of the week, capped by budgets.json')
(50, 'last 24 h of the week')
(100, 'last 24 h of the week') (95, 'week ceiling, live')
(25, 'last 24 h of the week, capped by lighthouse/week-max') (25, 'week ceiling, live')
(100, 'last 24 h of the week') (100, 'last 24 h of the week')" \
  "last_hours: a tightening budget caps the reserve inside its window; unbudgeted, the reserve's own; outside it, the budget; a loosening budget (over the registry's 40) no cap; a NaN reserve capped; a reserve below the budget stands; a login's own live line takes the budget's place, a looser one no cap, a tighter one the cap; on a loosening budget's row, or a row with none, a live line leaves the reserve as on main"
echo "budgets — a label no row has is named, never silent (budgets-edges)"
reset; use "$S1" "10 10"
echo '{"acct-gone": {"week_max": 50}, "spare": {"week_max": 70}}' > "$BF"
check "$(ACCOUNT_NOW=$WED A pick) $(ACCOUNT_NOW=$WED A pick --json; field "['account']")" "0 0
spare" "a budgets label that matches no row changes no row's pick"
ACCOUNT_NOW=$WED A pick > /dev/null
has "$T/out" "names acct-gone, which no login row has; its rules reach nothing" "…said on stderr, outside --json"
ACCOUNT_NOW=$WED A pick --json > /dev/null
hasnt "$T/out" "acct-gone" "…and quiet under --json"
echo '{"logins": {"acct-gone": {"macs": ["mac-b"]}}}' > "$T/.bl-logins.json.last"
ACCOUNT_HOST=mac-here ACCOUNT_LOGINS="$T/bl-logins.json" ACCOUNT_NOW=$WED A pick > /dev/null
hasnt "$T/out" "acct-gone" "…and quiet for a label the logins file's copy lists for another host"
echo '{"logins": {"acct-gone": {"macs": ["mac-here"]}}}' > "$T/.bl-logins.json.last"
ACCOUNT_HOST=mac-here ACCOUNT_LOGINS="$T/bl-logins.json" ACCOUNT_NOW=$WED A pick > /dev/null
has "$T/out" "names acct-gone, which no login row has" "…but said for one it lists for this host (its row is missing here)"
rm -f "$T/.bl-logins.json.last"; echo '{"logins": {"acct-gone": {"macs": ["mac-b"]}}}' > "$T/bl-logins.json"
ACCOUNT_HOST=mac-here ACCOUNT_LOGINS="$T/bl-logins.json" ACCOUNT_NOW=$WED A pick > /dev/null
hasnt "$T/out" "acct-gone" "…a plain logins file, with no copy, read as it is"
rm -f "$T/bl-logins.json"
check "$(ACCOUNT_HOST=mac-here python3 - "$B/account" <<'PY2' 2>/dev/null
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_unm", sys.argv[1]).load_module()
reg = a.load_registry()
print(reg["budgets_unmatched"])
for lg in ({}, {"acct-gone": {"macs": ["mac-b"]}}, {"acct-gone": {"macs": ["mac-here"]}}, {"acct-gone": {"macs": [1, 2]}}):
  for x in a.doctor_local(reg, lg, record=False):
    if "names" in x["text"]:
        print(x["level"], x["text"], "|", " ".join((x.get("fix") or "None").split()[:3]))
PY2
)" "['acct-gone']
fix accounts.json.budgets names acct-gone, which no login row has | correct the label
info accounts.json.budgets names acct-gone, which no login row here has; the logins file lists it for mac-b | None
fix accounts.json.budgets names acct-gone, which no login row has | add acct-gone's row
info accounts.json.budgets names acct-gone, which no login row here has; the logins file lists it for 1, 2 | None" \
  "doctor names it as a fix, or as info where the logins file lists that login for another Mac"
echo '{"walk": ["acct-gone", "acct-gone", "*"]}' > "$BF"
check "$(ACCOUNT_HOST=mac-here python3 - "$B/account" <<'PY2' 2>/dev/null
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_walk", sys.argv[1]).load_module()
reg = a.load_registry()
print(reg["walk"], reg["budgets_unmatched"])
print(*[x["level"] + " " + x["text"] for x in a.doctor_local(reg, {}, record=False) if "names" in x["text"]], sep="\n")
PY2
)" "['acct-gone', '*'] ['*', 'acct-gone']
fix accounts.json.budgets names *, which no login row has
fix accounts.json.budgets names acct-gone, which no login row has" \
  "…and a label only the budgets file's walk names, once, \`*\` among them"
rm -f "$BF" "$(dirname "$BF")/.$(basename "$BF").last"

echo "overdraw — no login under its bar: the first past that bar alone runs, noted in the logbook (2026-11-04)"
# helm's real ask files the note; a stand-in GitHub, called as \`gh api\` is (ASK_GH_API), records each call,
# answers a GET with the issues it opened, numbers them from 41 and fails while $T/odfail exists
mkdir -p "$(cfg_own helm)"; printf '%s\n' acme/logbook > "$(cfg_own helm/logbook-repo)"
printf '%s\n' '@acme-owner' > "$(cfg_own helm/mention)"
cat > "$T/odgh" <<'EOF'
#!/usr/bin/env python3
import json, os, sys
T = os.environ["OD_T"]
a = sys.argv[1:]
m, path = a[a.index("--method") + 1], a[a.index("--method") + 2]
body = sys.stdin.read()
with open(T + "/od.calls", "a") as f:
    f.write("%s %s %s\n" % (m, path, body))
if os.path.exists(T + "/odfail"):
    print("HTTP 502", file=sys.stderr)
    sys.exit(1)
op = T + "/od-open"
issues = json.load(open(op)) if os.path.exists(op) else []
if m == "GET":
    print(json.dumps(issues))
elif path.endswith("/issues"):
    n = 41 + len(issues)
    issues.append({"number": n, "title": json.loads(body)["title"]})
    json.dump(issues, open(op, "w"))
    print(json.dumps({"number": n}))
else:
    print(json.dumps({"id": 1}))
EOF
chmod +x "$T/odgh"
OD() { OD_T="$T" ASK_GH_API="$T/odgh" A "$@"; }
ODL="$(dirname "$P1")"; ODL="$ODL/usage/overdraw.jsonl"; calls() { test -e "$T/od.calls" && echo called || echo quiet; }
# the pick only decides; the caller hands its overdraw object to overdraw-log once the job began
ODLOG() { OD_T="$T" ASK_GH_API="$T/odgh" python3 "$B/account" overdraw-log < "$T/out" > "$T/olog" 2>&1; echo $?; }
reset; use "$S1" "10 75"; use "$P1" "10 97"; rm -f "$T/od.calls" "$T/od-open" "$ODL"
check "$(ACCOUNT_NOW=$WED OD pick --json) $(calls)" "3 quiet" "both rows past their week bars, no --overdraw: none may run, nothing filed"
reset; use "$S1" "10 75"; use "$P1" "10 97"
check "$(ACCOUNT_NOW=$WED OD pick --overdraw --job claude/x/2026-10-07-demo --json) $(field "['account']") $(calls)" "0 spare quiet" \
  "--overdraw: the first row in the walk refused by its bar alone runs it, its week under 100%; the pick logs nothing"
has "$T/out" "week 75% < 100% (overdraw: no login was under its bar)" "…judged with the bar at 100"
has "$T/out" "past its own bar: week 75% ≥ 70% (week ceiling)" "…naming the bar it crossed"
check "$(field "['overdraw']['account']") $(field "['overdraw']['job']") $(field "['overdraw']['week']")" "spare claude/x/2026-10-07-demo 75" \
  "…its answer carries the overdraw object the caller logs"
echo '{"repos": {}}' > "$T/od-none.json"   # one that reads: an overlay install with no registry fences every note
check "$(CLAUDE_REPOS_JSON="$T/od-none.json" ACCOUNT_NOW=$WED ODLOG) $(cat "$T/olog")" "0 overdraw on spare: logbook issue #41 opened" "overdraw-log: a logbook issue opened"
has "$T/od.calls" "POST /repos/acme/logbook/issues {" "…in helm/logbook-repo"
has "$T/od.calls" '"title": "Overdraw: spare past its week bar, the week to 2026-10-10"' "…titled by the login and the week's UTC reset date"
has "$T/od.calls" '"labels": ["overdraw", "budget"]' "…labelled overdraw and budget"
has "$T/od.calls" '"body": "@acme-owner' "…led by helm/mention: the owner's phone hears the first one"
has "$T/od.calls" "claude/x/2026-10-07-demo in (no repo given) started on spare at week 75%" "…naming the job"
check "$(wc -l < "$ODL" | tr -d ' ') $(python3 -c 'import json,sys; r=json.loads(open(sys.argv[1]).readline()); print(r["account"], r["job"], r["week"])' "$ODL")" \
  "1 spare claude/x/2026-10-07-demo 75" "…and a line in the log dir's overdraw.jsonl"
reset; use "$S1" "10 75"; use "$P1" "10 97"
ACCOUNT_NOW=$WED OD pick --overdraw --job claude/x/2026-10-07-two --json > /dev/null
check "$(ACCOUNT_NOW=$WED ODLOG) $(cat "$T/olog")" "0 overdraw on spare: logbook issue #41, a comment" "a second overdraw that week: a comment on the open issue"
check "$(grep -c '^POST /repos/acme/logbook/issues {' "$T/od.calls") $(grep -c '^POST /repos/acme/logbook/issues/41/comments' "$T/od.calls")" \
  "1 1" "…one issue opened in all, one comment"
echo '{"account": null}' > "$T/out"
check "$(ODLOG)" 1 "overdraw-log: input that names no overdraw is refused"
echo '{"account": "spare", "reason": "week 10% < 70%", "skipped": []}' > "$T/out"
check "$(ODLOG)" 1 "…and so is a plain pick's answer, which carries none: no incident"
reset; use "$S1" "10 75"; use "$P1" "10 97"
ACCOUNT_NOW=$WED OD pick --overdraw --job claude/x/2026-10-07-secret --json > /dev/null
echo '{"scopes": {' > "$T/torn-repos.json"
check "$(CLAUDE_REPOS_JSON="$T/torn-repos.json" ACCOUNT_NOW=$WED ODLOG)" 0 "a registry that will not read: the note still goes…"
hasnt "$T/od.calls" "claude/x/2026-10-07-secret" "…not naming the job on GitHub (fenced, as a confidential scope's)"
check "$(tail -1 "$ODL" | python3 -c 'import json,sys; print(json.load(sys.stdin)["job"])')" "claude/x/2026-10-07-secret" "…while this host's overdraw.jsonl keeps it"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["overdraw"]["skipped"]=[["acct-q", "zz-secret-repo is on its deny list"], ["acct-r", "scope zz-scope runs on acct-s"]]; json.dump(d, open(sys.argv[1], "w"))' "$T/out"
check "$(CLAUDE_REPOS_JSON="$T/torn-repos.json" ACCOUNT_NOW=$WED ODLOG)" 0 "a fenced note whose skipped reasons name a repo key and a scope: still goes…"
hasnt "$T/od.calls" "zz-secret-repo" "…with the other logins' labels alone: no skip reason reaches GitHub"
hasnt "$T/od.calls" "zz-scope" "…and no scope name"
has "$T/od.calls" "acct-q; acct-r" "…the labels themselves still named"
check "$(tail -1 "$ODL" | python3 -c 'import json,sys; print(json.load(sys.stdin)["skipped"][0][1])')" "zz-secret-repo is on its deny list" "…while overdraw.jsonl keeps the reasons"
rm -f "$T/od.calls"
check "$(CLAUDE_REPOS_JSON="$T/no-such-repos.json" ACCOUNT_NOW=$WED ODLOG)" 0 "a configured registry that is gone: the note still goes…"
has "$T/od.calls" "a job (not named here)" "…fenced, as with a torn one: no job…"
hasnt "$T/od.calls" "zz-secret-repo" "…and no skip reason"
# a repo's name is never confidential (the owner, 2026-12-25): a fenced repo's note gives the name, no path and no job
mkdir -p "$HOME/projects/grp/odr"; git -C "$HOME/projects/grp/odr" init -q
git -C "$HOME/projects/grp/odr" -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m one
git -C "$HOME/projects/grp/odr" worktree add -q .claude/worktrees/od-topic -b od-topic
git -C "$HOME/projects/grp/odr" worktree add -q "$T/od-wts/od-topic3" -b od-topic3
mkdir -p "$HOME/projects/grp/odr/.git/modules"
git init -q --separate-git-dir "$HOME/projects/grp/odr/.git/modules/od-sub" "$HOME/projects/grp/odr/od-sub" || exit 1
mkdir -p "$HOME/projects/grp/odb"; git clone -q --bare "$HOME/projects/grp/odr" "$HOME/projects/grp/odb/.bare"
git -C "$HOME/projects/grp/odb/.bare" worktree add -q "$HOME/projects/grp/odb/od-topic4" -b od-topic4
git clone -q "$HOME/projects/grp/odr" "$HOME/projects/grp/odr/.claude/worktrees/od-topic/vendor/od-lib"
git clone -q "$HOME/projects/grp/odr" "$T/od-out"; mkdir -p "$T/od-out/od-subdir"
git -C "$T/od-out" worktree add -q "$T/od-wts/od-topic5" -b od-topic5
printf '{"repos": {"grp": {}, "grp/odr": {}, "gone-odr": {}, "docs": {}, "privy": {}, "open-app": {}}, "scopes": {"zz-scope": {"repos": ["grp/odr", "gone-odr", "docs", "unlisted-dir/*", "%s"], "confidential": true}}}\n' "$T/od-out" > "$T/od-repos.json"
odnote() { # repo path [registry]: the note's own words for a loan of a job in it
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["overdraw"]["repo"]=sys.argv[2]; json.dump(d, open(sys.argv[1], "w"))' "$T/out" "$1"
  rm -f "$T/od.calls"; CLAUDE_REPOS_JSON="${2:-$T/od-repos.json}" ACCOUNT_NOW=$WED ODLOG > /dev/null
  grep -o 'a job (not named here) in .* started on spare' "$T/od.calls" | sort -u; }
check "$(odnote "$HOME/projects/grp/odr")" "a job (not named here) in grp/odr started on spare" "a confidential scope's repo: the note names the repo, not the job"
hasnt "$T/od.calls" "$HOME" "…by its name, no path"
hasnt "$T/od.calls" "zz-secret-repo" "…and no skip reason"
check "$(odnote "$HOME/projects/grp/odr/.claude/worktrees/od-topic")" "a job (not named here) in grp/odr started on spare" "…a worktree by its repo, its topic unsaid"
check "$(odnote "$HOME/projects/grp/odr" "$T/torn-repos.json")" "a job (not named here) in grp/odr started on spare" "…and with a registry that will not read"
check "$(odnote "$HOME/projects/gone-odr/.claude/worktrees/od-topic")" "a job (not named here) in gone-odr started on spare" "…a gone worktree by the repo's folder"
check "$(tail -1 "$ODL" | python3 -c 'import json,sys; print(json.load(sys.stdin)["repo"])')" "$HOME/projects/gone-odr/.claude/worktrees/od-topic" "…while overdraw.jsonl keeps the path"
check "$(odnote "$HOME/projects/grp/odr/.claude/worktrees/od-gone")" "a job (not named here) in grp/odr started on spare" "…a gone worktree of a repo still here by its whole key"
check "$(odnote "$T/od-wts/od-topic3")" "a job (not named here) in grp/odr started on spare" "…a worktree outside .claude by its repo"
check "$(odnote "$HOME/projects/grp/odr/.claude/worktrees/od-topic/vendor/od-lib")" "a job (not named here) in grp/odr started on spare" "…a clone inside its worktree by the repo, no topic"
check "$(odnote "$HOME/projects/privy")" "a job (not named here) in privy started on spare" "…a guard-listed repo by its name"
check "$(odnote "$HOME/projects/grp/odr/secret-sub")" "a job (not named here) in grp/odr started on spare" "…a gone folder inside a registered repo uses the longest registered key above it, never the folder's own name (names-open S19)"
hasnt "$T/od.calls" "secret-sub" "…never prints the gone descendant folder name"
check "$(odnote "grp/odr/secret-sub")" "a job (not named here) in grp/odr started on spare" "…a relative gone descendant key also resolves to the longest registered key above it"
hasnt "$T/od.calls" "secret-sub" "…never prints the relative gone descendant folder name"
check "$(odnote "gone-odr")" "a job (not named here) in gone-odr started on spare" "…a relative gone registered key still resolves to its key"
# Bare relative repo keys resolve exclusively under projects_dir(), never against cwd (even when cwd is a confidential repo)
mkdir -p "$HOME/projects/grp/odr/docs" "$HOME/projects/open-app"
git -C "$HOME/projects/open-app" init -q && git -C "$HOME/projects/open-app" -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m init
check "$(cd "$HOME/projects/grp/odr" && odnote "gone-odr")" "a job (not named here) in gone-odr started on spare" "…bare relative key from confidential cwd resolves under projects_dir, not cwd"
check "$(cd "$HOME/projects/grp/odr" && odnote "unlisted-dir/secret-leaf")" "a job (not named here) in (repo not known) started on spare" "…unlisted bare relative key from confidential cwd stays (repo not known)"
check "$(cd "$HOME/projects/grp/odr" && odnote "docs")" "a job (not named here) in docs started on spare" "…bare relative key colliding with cwd ./docs resolves to registered docs, not cwd's repo"
(cd "$HOME/projects/grp/odr" && python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["overdraw"]["repo"]="open-app"; json.dump(d, open(sys.argv[1], "w"))' "$T/out" && rm -f "$T/od.calls" && CLAUDE_REPOS_JSON="$T/od-repos.json" ACCOUNT_NOW=$WED ODLOG > /dev/null)
has "$T/od.calls" "claude/x/2026-10-07-secret in open-app started on spare" "…live open bare relative key from confidential cwd stays unfenced"
rm_own "$HOME/projects/open-app"
rmdir "$HOME/projects/grp/odr/docs" 2>/dev/null
# Bare relative keys through symlinks targeting outside projects_dir() still resolve to registered keys and stay fenced
mkdir -p "$T/od-ext/real-sec"
git -C "$T/od-ext/real-sec" init -q && git -C "$T/od-ext/real-sec" -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m init
ln -s "$T/od-ext/real-sec" "$HOME/projects/grp/sec-lnk"
ln -s "$T/od-ext/no-such-dir" "$HOME/projects/grp/gone-lnk"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["repos"]["grp/sec-lnk"]={}; d["repos"]["grp/gone-lnk"]={}; d["scopes"]["zz-scope"]["repos"]+=["grp/sec-lnk","grp/gone-lnk"]; json.dump(d, open(sys.argv[1], "w"))' "$T/od-repos.json"
check "$(odnote "grp/sec-lnk/gone-sub")" "a job (not named here) in grp/sec-lnk started on spare" "…bare relative gone subpath under symlinked confidential repo stays fenced and named"
hasnt "$T/od.calls" "gone-sub" "…never prints gone subpath under symlinked repo"
check "$(odnote "grp/sec-lnk/.claude/worktrees/gone")" "a job (not named here) in real-sec started on spare" "…bare relative gone worktree under symlinked confidential repo stays fenced and named"
check "$(odnote "grp/gone-lnk")" "a job (not named here) in grp/gone-lnk started on spare" "…bare relative dangling symlinked registered key resolves to its key"
check "$(odnote "$T/od-ext/real-sec/gone-sub")" "a job (not named here) in grp/sec-lnk started on spare" "…a gone folder given by the link's target too"
rm -f "$HOME/projects/grp/sec-lnk" "$HOME/projects/grp/gone-lnk"
check "$(odnote "$HOME/projects/gone-odr/nested/secret-sub")" "a job (not named here) in gone-odr started on spare" "…a gone descendant of a gone registered repo still uses its registered key"
check "$(odnote "$HOME/projects/unlisted-dir/secret-leaf")" "a job (not named here) in (repo not known) started on spare" "…a gone folder under no registered key says the repo is not known"
hasnt "$T/od.calls" "secret-leaf" "…never prints the unregistered gone folder name"
check "$(odnote "grp/app-typed" "$T/torn-repos.json")" "a job (not named here) in grp/app-typed started on spare" "…a plain key typed keeps its name with a registry that will not read"
git init -q "$HOME/projects/od-torn"; printf '[core\n' > "$HOME/projects/od-torn/.git/config"
check "$(odnote "od-torn/od-topic6" "$T/torn-repos.json")" "a job (not named here) in (repo not known) started on spare" "…but not a folder below a checkout git cannot read"
check "$(python3 - "$B/account" <<'PY'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
l = importlib.machinery.SourceFileLoader("account_keys", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("account_keys", l)); l.exec_module(m)
print(m._resolved(["/", "/x\0", "/x\ud800"]) == ["/", "/x\0", "/x\ud800"])
print(m._registered_ancestor("/od-none/gone", {"repos": {"a": {}, "x\0": {}, "x\ud800": {}}}))
PY
)" "True
None" "a registry key no path can be stands for itself: a gone folder under no key is not read as fenced"
check "$(odnote "grp/odr/secret-sub" "$T/torn-repos.json")" "a job (not named here) in (repo not known) started on spare" "…but never a folder below a checkout here"
# no note looks up another key itself: one may link onto a share that has stopped answering
git init -q "$HOME/projects/od-live"; mkdir -p "$T/od-share/repo"; ln -s "$T/od-share/repo" "$HOME/projects/od-share-lnk"
printf '{"repos": {"od-live": {}, "od-share-lnk": {}}, "scopes": {}}\n' > "$T/od-share.json"
cat > "$T/od-look.py" <<'PY'
import importlib.machinery, importlib.util, json, os, pathlib, sys, time
ld = importlib.machinery.SourceFileLoader("account_look", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("account_look", ld)); ld.exec_module(m)
seen = []
for name in ("lstat", "stat", "readlink"):
    def spy(path, *a, _real=getattr(os, name), **k):
        seen.append(os.fspath(path) if not isinstance(path, int) else "")
        return _real(path, *a, **k)
    setattr(os, name, spy)
m.helm_ask = lambda: (None, "off here")
for repo in sys.argv[2:]:
    del seen[:]
    m._overdraw_record({"account": "spare", "repo": repo, "job": "j", "bar": 70, "week": 75, "resets": 1, "skipped": []})
    print(any("od-share-lnk" in str(p) or "od-share/" in str(p) for p in seen))
m.KEY_LINKS, m.KEY_LINKS_SECONDS = "import time; time.sleep(20)", 0.5   # links that do not answer: fenced, and not waited for
reg, at = json.load(open(os.environ["CLAUDE_REPOS_JSON"])), time.monotonic()
m._overdraw_record({"account": "spare", "repo": sys.argv[-1], "job": "j", "bar": 70, "week": 75, "resets": 1, "skipped": [], "lend": True})
print(json.loads(pathlib.Path(m.core().LOG_DIR, "drain.jsonl").read_text().splitlines()[-1])["fenced"], time.monotonic() - at < 10,
      m.repo_name(sys.argv[-1], reg=reg))
PY
check "$(CLAUDE_REPOS_JSON="$T/od-share.json" ACCOUNT_NOW=$WED python3 "$T/od-look.py" "$B/account" "$HOME/projects/od-live" "$HOME/projects/od-gone" 2>&1 | tail -3 | tr '\n' ' ')" "False False True True (repo not known) " \
  "a note looks up no other registered key itself, a live checkout's or a gone folder's; links that do not answer read as fenced"
rm_own "$HOME/projects/od-live"; rm -f "$HOME/projects/od-share-lnk"
# D2-A host rule: ordinary host keeps on <host> and Filed by ... on <host>; confidential node drops both while keeping overdraw.jsonl
rm -f "$T/od-open"
mkdir -p "$(cfg_own wharf-runs)"
printf 'ordinary-host\n' > "$(cfg_own wharf-runs/host)"
odnote "$HOME/projects/grp/odr" > /dev/null
has "$T/od.calls" " on ordinary-host: a job (not named here) in grp/odr started on spare" "fenced job on an ordinary host keeps on <host> in the note"
has "$T/od.calls" "Filed by lighthouse's \`account overdraw-log\` on ordinary-host." "…and in Filed by"
cat > "$T/od-old.py" <<'PY'
import importlib.machinery, importlib.util, json, pathlib, sys
ld = importlib.machinery.SourceFileLoader("account_old_core", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("account_old_core", ld)); ld.exec_module(m)
real = m.core()
class Old:
    def __getattr__(self, name):
        if name == "confidential_host":
            raise AttributeError(name)
        return getattr(real, name)
old = Old()
if sys.argv[2:] == ["bare"]:   # no registry and no overlay, and an overlay_installed from before dangling_too
    old.read_registry, old.repos_json, old.overlay_installed = (lambda *a, **k: (None, False)), (lambda: None), (lambda: False)
m.core, m.helm_ask = lambda: old, lambda: (None, "off here")
m._overdraw_record({"account": "spare", "repo": "open-app", "job": "j", "bar": 70, "week": 75, "resets": 1, "skipped": [], "lend": True})
print(json.loads(pathlib.Path(real.LOG_DIR, "drain.jsonl").read_text().splitlines()[-1])["fenced"])
PY
check "$(CLAUDE_REPOS_JSON="$T/od-repos.json" ACCOUNT_NOW=$WED python3 "$T/od-old.py" "$B/account" 2>&1 | tail -1)" "False" \
  "a core too old to have confidential_host: an open repo's loan is still recorded unfenced, so the desk's back-off counts it"
check "$(CLAUDE_REPOS_JSON="$T/od-repos.json" ACCOUNT_NOW=$WED python3 "$T/od-old.py" "$B/account" bare 2>&1 | tail -1)" "False" \
  "…and so is one on a host with no registry, whose core's overlay_installed takes no argument"
check "$(tail -1 "$ODL" | python3 -c 'import json,sys; print(json.load(sys.stdin)["host"])')" "ordinary-host" "…and in overdraw.jsonl"
rm -f "$T/od-open"
mkdir -p "$(cfg_own wharf-runs/node)"; echo zz-scope > "$(cfg_own wharf-runs/node/scope)"
printf 'secret-box\n' > "$(cfg_own wharf-runs/host)"
odnote "$HOME/projects/grp/odr" > /dev/null
hasnt "$T/od.calls" "secret-box" "fenced job on a confidential node (wharf-runs/node/scope) drops both host names from the GitHub note (D2-A)"
has "$T/od.calls" "Filed by lighthouse's \`account overdraw-log\`." "…closing Filed by cleanly without a host"
check "$(tail -1 "$ODL" | python3 -c 'import json,sys; print(json.load(sys.stdin)["host"])')" "secret-box" "…while overdraw.jsonl keeps the host"
rm -f "$(cfg_own wharf-runs/node/scope)"
rm -f "$T/od-open"
printf 'zz-scope-agent\n' > "$(cfg_own wharf-runs/host)"
odnote "$HOME/projects/grp/odr" > /dev/null
hasnt "$T/od.calls" "zz-scope-agent" "fenced job on a host naming a confidential scope also drops both host names (D2-A)"
check "$(tail -1 "$ODL" | python3 -c 'import json,sys; print(json.load(sys.stdin)["host"])')" "zz-scope-agent" "…while overdraw.jsonl keeps the host"
rm -f "$(cfg_own wharf-runs/host)"
check "$(odnote "$T/od-wts/od-topic5")" "a job (not named here) in od-out started on spare" "a repo outside the projects folder: its worktree elsewhere by its repo, no topic"
check "$(odnote "$T/od-wts/od-topic5" "$T/torn-repos.json")" "a job (not named here) in od-out started on spare" "…and with a registry that will not read"
check "$(odnote "$T/od-out/od-subdir")" "a job (not named here) in od-out started on spare" "…a subfolder of it by its repo"
check "$(odnote "$HOME/projects/grp/odr/od-sub" "$T/torn-repos.json")" "a job (not named here) in grp/odr started on spare" "a git dir inside another's .git (a submodule): its superproject, no .git path"
check "$(odnote "$HOME/projects/grp/odb/od-topic4" "$T/torn-repos.json")" "a job (not named here) in grp/odb started on spare" "a .bare layout's worktree: the layout's folder"
rm_own "$HOME/projects/grp/odr"; rm_own "$HOME/projects/grp/odb"; rmdir "$HOME/projects/grp" 2>/dev/null
reset; use "$S1" "10 75"; use "$P1" "10 97"
check "$(ACCOUNT_NOW=$WED A pick --json; ACCOUNT_NOW=$WED OD pick --overdraw --cached --json) $(field "['account']")" "3
0 spare" "--cached (a dry run, a typed landing): the overdraw is judged on the cached readings"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["accounts"][0]["rules"]["overdraw"]=False; json.dump(d,open(sys.argv[2],"w"))' "$ACCOUNTS_FILE" "$ACCOUNTS_FILE.od"
reset; use "$S1" "10 75"; use "$P1" "10 97"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.od" ACCOUNT_NOW=$WED OD pick --overdraw --json)" 3 \
  "a row whose rules say overdraw: false is never lifted, nor a primary whose rules say nothing: none may run"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["accounts"][0]["rules"]["overdraw"]="no"; json.dump(d,open(sys.argv[2],"w"))' "$ACCOUNTS_FILE" "$ACCOUNTS_FILE.odx"
reset; use "$S1" "10 75"; use "$P1" "10 97"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.odx" ACCOUNT_NOW=$WED OD pick --overdraw)" 3 "an overdraw value that is not true or false lifts nothing (it only narrows)…"
has "$T/out" "spare's rules.overdraw 'no' is not true or false; the row is never overdrawn" "…said on stderr"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["accounts"][1]["rules"]["overdraw"]=True; json.dump(d,open(sys.argv[1],"w"))' "$ACCOUNTS_FILE.od"
reset; use "$S1" "10 75"; use "$P1" "10 97"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.od" ACCOUNT_NOW=$WED OD pick --overdraw --json) $(field "['account']")" "0 main" \
  "a primary whose rules say overdraw: true is lifted: the next row past its bar runs it"
reset; use "$S1" "10 75"; use "$P1" "10 100"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.od" ACCOUNT_NOW=$WED OD pick --overdraw --json)" 3 "…and a row whose week is at 100% has no credits left: none may run"
reset; use "$S1" "60 75"; use "$P1" "10 100"
check "$(ACCOUNT_NOW=$WED OD pick --overdraw --json)" 3 "past its bar with its 5-hour window over its rules: the 5-hour rules still judge"
printf 'spare:70\n' > "$(cfg_own lighthouse/week-max)"
reset; use "$S1" "10 75"; use "$P1" "10 97"
check "$(ACCOUNT_NOW=$WED OD pick --overdraw --json)" 3 "a login's own live week-max line holds: the owner's newest word on that seat"
printf '*:70\n' > "$(cfg_own lighthouse/week-max)"
reset; use "$S1" "10 75"; use "$P1" "10 97"
check "$(ACCOUNT_NOW=$WED OD pick --overdraw --json) $(field "['account']")" "0 spare" "…a fleet-wide * line does not"
rm -f "$(cfg_own lighthouse/week-max)"
reset; use "$S1" "10 75"; rm -f "$P1/stub-usage"
check "$(ACCOUNT_NOW=$WED OD pick --overdraw --json) $(field "['account']")" "0 spare" \
  "with --overdraw a primary of unknown limits waits for the pass: a row with credits left goes first"
reset; use "$S1" "10 75"; rm -f "$P1/stub-usage"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "…without it, the primary's guess as ever"
reset; use "$S1" "10 75"; use "$P1" "10 97"; rm -f "$(cfg_own helm/logbook-repo)"
ACCOUNT_NOW=$WED OD pick --overdraw --json > /dev/null
check "$(ACCOUNT_NOW=$WED ODLOG) $(cat "$T/olog")" \
  "0 overdraw on spare: not in the logbook (no helm/logbook-repo value in the config dir)" "no logbook: said, never raised"
check "$(wc -l < "$ODL" | tr -d ' ')" 43 "…its line in overdraw.jsonl kept all the same (forty-three logged so far)"
rm -f "$T/od.calls" "$T/od-open" "$ODL" "$ACCOUNTS_FILE.od" "$ACCOUNTS_FILE.odx" "$(cfg_own helm/mention)"

echo "overdraw-max — per-login ceiling on lifted rows (lighthouse/overdraw-max)"
OX="$HOME/.claude-acct-x"; OY="$HOME/.claude-acct-y"; mkdir -p "$OX" "$OY"
for d in "$OX" "$OY"; do ln -s "$P1/skills" "$d/skills"; done   # /finish linked, as account add links a login dir
# signed in, each as its own account (the login guard refuses a home that is not)
echo '{"oauthAccount": {"accountUuid": "u-acct-x-01", "emailAddress": "x@example.com"}}' > "$OX/.claude.json"
echo '{"oauthAccount": {"accountUuid": "u-acct-y-01", "emailAddress": "q@example.com"}}' > "$OY/.claude.json"
creds "$OX"; creds "$OY"
cat > "$ACCOUNTS_FILE.odm" <<'EOF'
{"accounts": [
  {"label": "acct-x", "provider": "claude", "home": "~/.claude-acct-x", "rules": {"week_max": 40, "window_max": 50}},
  {"label": "acct-y", "provider": "claude", "home": "~/.claude-acct-y", "rules": {"week_max": 40, "window_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "rules": {"week_max": 95, "window_max": 80}}]}
EOF
OM="$(cfg_own lighthouse/overdraw-max)"
ODM() { ACCOUNTS_FILE="$ACCOUNTS_FILE.odm" ACCOUNT_NOW=$TUE python3 "$B/account" "$@" > "$T/out" 2> "$T/odm.err"; echo $?; }
odm_reset() { rm -f "$OX/usage-probe.json" "$OY/usage-probe.json" "$P1/usage-probe.json" "$OX/exhaustion.jsonl" "$OY/exhaustion.jsonl" "$P1/exhaustion.jsonl" "$T/probes"; }
rm -f "$OM"; odm_reset; use "$OX" "10 55"; use "$OY" "10 100"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json) $(field "['account']")" "0 acct-x" "with no overdraw-max line, a lifted row reads 100 as before"
check "$(field "['reason'].split('; past')[0]")" "week 55% < 100% (overdraw: no login was under its bar), 5h 10% ≤ 50%" "…with the exact reason text unchanged"
printf 'acct-x:60\n' > "$OM"
odm_reset; use "$OX" "10 55"; use "$OY" "10 100"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json) $(field "['account']")" "0 acct-x" "acct-x:60 lifts a row at 55%"
has "$T/out" "week 55% < 60% (overdraw: no login was under its bar, to the overdraw ceiling 60%)" "…naming the overdraw ceiling"
odm_reset; use "$OX" "10 60"; use "$OY" "10 100"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json)" 3 "acct-x:60 refuses a row at 60%"
has "$T/out" "week 60% ≥ 60% (overdraw: no login was under its bar, to the overdraw ceiling 60%)" "…with the overdraw ceiling named"
odm_reset; use "$OX" "10 60"; use "$OY" "10 75"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json) $(field "['account']")" "0 acct-y" "past acct-x's overdraw ceiling, the next row without one lifts to 100"
has "$T/out" "week 60% ≥ 60% (overdraw: no login was under its bar, to the overdraw ceiling 60%)" "…recording acct-x's ceiling refusal in skipped"
printf 'acct-x:80\n*:60\n' > "$OM"
odm_reset; use "$OX" "10 80"; use "$OY" "10 55"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json) $(field "['account']")" "0 acct-y" "*:60 applies to a row without its own line under 60%"
has "$T/out" "week 55% < 60% (overdraw: no login was under its bar, to the overdraw ceiling 60%)" "…naming *:60 as the overdraw ceiling"
odm_reset; use "$OX" "10 80"; use "$OY" "10 60"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json)" 3 "*:60 refuses a row without its own line at 60%"
has "$T/out" "week 60% ≥ 60% (overdraw: no login was under its bar, to the overdraw ceiling 60%)" "…naming *:60 in the refusal"
odm_reset; use "$OX" "10 70"; use "$OY" "10 60"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json) $(field "['account']")" "0 acct-x" "a login's own overdraw-max line wins over *:60"
for bad in "acct-x:bad" "acct-x:0" "acct-x:101" "*:nan"; do
  printf '%s\n' "$bad" > "$OM"; odm_reset; use "$OX" "10 75"; use "$OY" "10 100"; use "$P1" "10 97"
  check "$(ODM pick --overdraw --json) $(field "['account']")" "0 acct-x" "a value that does not read ($bad) lifts to 100"
  has "$T/out" "week 75% < 100% (overdraw: no login was under its bar)" "…keeping the uncapped reason text ($bad)"
  has "$T/odm.err" "is no ceiling" "…said on stderr ($bad)"
done
printf 'acct-x:6O\n*:60\n' > "$OM"; odm_reset; use "$OX" "10 75"; use "$OY" "10 100"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json)" 3 "a login's own line that does not read leaves its *:60 to serve it, never 100"
has "$T/out" "week 75% ≥ 60% (overdraw: no login was under its bar, to the overdraw ceiling 60%)" "…naming the *: ceiling"
has "$T/odm.err" "its \`*:\` line, else 100, serves acct-x" "…said on stderr"
check "$(ODM week-max acct-x --for overdraw) $(cat "$T/out")" "2 60 (lighthouse/overdraw-max *:)" "…and the trial read still exits 2 on the bad own line"
rm -f "$OM"; mkdir -p "$OM"; odm_reset; use "$OX" "10 75"; use "$OY" "10 100"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json) $(field "['account']")" "0 acct-x" "an overdraw-max that cannot be read lifts to 100"
has "$T/odm.err" "lighthouse/overdraw-max could not be read" "…said on stderr, never silent"
rmdir "$OM"
OL="$(cfg_own live/lighthouse/overdraw-max)"; mkdir -p "$OL"; printf '*:60\n' > "$OM"
check "$(ODM week-max acct-x --for overdraw) $(cat "$T/out")" "0 60 (lighthouse/overdraw-max *:)" "a live layer that cannot be read leaves the base to serve"
has "$T/odm.err" "could not be read (its live layer:" "…said on stderr, naming the live layer"
has "$T/odm.err" "what did read serves, else 100" "…and that what did read serves"
rmdir "$OL"; rm -f "$OM"
printf 'acct-x:60\n*:75\n' > "$OM"
check "$(ODM week-max acct-x --for overdraw) $(cat "$T/out")" "0 60 (lighthouse/overdraw-max acct-x:)" "week-max --for overdraw reads the login's line"
check "$(ODM week-max acct-y --for overdraw) $(cat "$T/out")" "0 75 (lighthouse/overdraw-max *:)" "…and the * line"
printf 'acct-x:101\n' > "$OM"
check "$(ODM week-max acct-x --for overdraw) $(cat "$T/out")" "2 none" "…exiting 2 on a value above 100"
printf 'acct-x:80\n' > "$OM"; printf 'acct-x:40\n' > "$(cfg_own lighthouse/week-max)"
odm_reset; use "$OX" "10 55"; use "$OY" "10 100"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json)" 3 "a row with an own live week-max line is still never lifted"
rm -f "$(cfg_own lighthouse/week-max)"
printf 'acct-x:20\n' > "$OM"; odm_reset; use "$OX" "10 30"; use "$OY" "10 100"; use "$P1" "10 97"
check "$(ODM pick --overdraw --json) $(field "['account']")" "0 acct-x" "overdraw-max binds lifted rows alone: a row under its week ceiling still runs"
hasnt "$T/out" '"overdraw"' "…without overdrawing"
printf 'acct-x:60\n' > "$OM"; printf 'acct-x:97\n' > "$FC"
odm_reset; use "$OX" "10 92"; use "$OY" "10 100"; use "$P1" "10 100"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.odm" ACCOUNT_NOW=$TUE F --overdraw --job b) $(field "['account']")" "0 acct-x" "finishes keep week-max-finish past a lower overdraw-max"
has "$T/out" "week 92% < 97% (finish ceiling)" "…judged by the finish ceiling"
printf 'acct-x:99\n' > "$OM"
odm_reset; use "$OX" "10 97"; use "$OY" "10 100"; use "$P1" "10 100"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.odm" ACCOUNT_NOW=$TUE F --overdraw --job b)" 3 "a finish-ceiling row is still never lifted, even under a higher overdraw-max"
rm -f "$OM" "$FC" "$ACCOUNTS_FILE.odm" "$T/odm.err"; rm_own "$OX" "$OY"


echo "pick — the per-login canary (orca-launcher S6: a login whose last probe start reached no first turn)"
# the start file of probe@L is written by dispatch --probe before the session, its beat file by its watcher at the first
# turn; the same fixtures are in wharf-runs' test_clock.sh, which judges them from the other side
PF="$CLOCK_CANARY_DIR/probe@"   # the files' prefix
pstart() { mkdir -p "$CLOCK_CANARY_DIR"; python3 -c "import json,sys;json.dump({'at': int(($WED + float(sys.argv[2])) * 1000), 'path': 'probe', 'login': sys.argv[1]}, open('$CLOCK_CANARY_DIR/probe@' + sys.argv[1] + '.start', 'w'))" "$1" "$2"; }
pbeat() { mkdir -p "$CLOCK_CANARY_DIR"; python3 -c "import json,sys;json.dump({'at': int(($WED + float(sys.argv[2])) * 1000), 'path': 'probe', 'login': sys.argv[1], 'via': 'session'}, open('$CLOCK_CANARY_DIR/probe@' + sys.argv[1] + '.beat', 'w'))" "$1" "$2"; }
reset; use "$S1" "10 10"; use "$P1" "10 10"; rm -rf "$CLOCK_CANARY_DIR"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "no probe files (a Mac that runs no probe): no verdict, the walk as before"
pstart spare -3600
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a start an hour old with no beat: the login is skipped, the next row picks"
has "$T/out" "its last probe start" "…and the skip says it was a probe start"
has "$T/out" "reached no first turn" "…that reached no first turn"
has "$T/out" "canary-probe --login spare" "…and names what clears it"
check "$(field "['skipped'][0][0]")" "spare" "…in the skipped list, by label"
reset; use "$S1" "10 10"; use "$P1" "10 10"
ACCOUNT_NOW=$WED python3 "$B/account" pick --json > "$T/out" 2>&1
check "$(grep -c "$S1" "$T/probes" 2>/dev/null)" 0 "…without probing its limits (a row that cannot run anyway)"
pstart spare -300
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a start five minutes old may still be on its way: not skipped"
pstart spare -3600; pbeat spare -3550
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a beat from after the start: the first turn was reached"
pbeat spare -7200
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a beat from before the start proves nothing: skipped"
has "$T/out" "the last beat: " "…and the skip names the old beat"
pbeat spare -3602
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a beat a couple of seconds before its start (one Mac's clock): the slack counts it"
printf '{ not json' > "${PF}spare.start"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a torn start file: no verdict, never a refusal"
printf '{"at": "x"}' > "${PF}spare.start"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a start with no time: no verdict"
rm -f "${PF}spare.beat"; pstart main -3600
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "another login's failed start leaves this one alone"
pstart spare -3600
check "$(ACCOUNT_NOW=$WED A pick --json)" "3" "both starts failed: nobody runs it, the primary included (exit 3)"
check "$(field "['skipped']" | python3 -c "import sys,ast;print([l for l,_ in ast.literal_eval(sys.stdin.read())])")" "['spare', 'main']" "…both named in the skipped list"
check "$(ACCOUNT_NOW=$WED A pick --bound --json)" "3" "--bound: the primary's failed start refuses it too"
rm -f "${PF}main.start"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "the primary clear: it runs what the failed login cannot"
check "$(ACCOUNT_NOW=$WED A limits spare --json; field "[0]['eligible']")" "0
True" "limits spare (dispatch's --account, the probe itself): not refused by the verdict"
check "$(ACCOUNT_NOW=$WED A limits spare --json; field "[0]['probe'] is not None")" "0
True" "…but the row carries the verdict as \`probe\`, for a reader that hands out work (helm's eligible_rows)"
# a ship stays on its login — unless that login's start blanks
ACCOUNT_NOW=$WED python3 "$B/account" ships --pin canary/s6 spare
check "$(ACCOUNT_NOW=$WED A pick --ship canary/s6 --json) $(field "['account']")" "0 main" "a ship pinned to a login whose start failed moves to the next"
has "$T/out" "spare is its last probe start" "…and says why it moved"
check "$(A check)" 1 "check: a failed probe start is a problem"
has "$T/out" "PROBE: its last probe start" "…named on the row"
has "$T/out" "⚠   spare" "…marked ⚠"
pbeat spare -3000
A check > /dev/null
hasnt "$T/out" "PROBE:" "check: the beat clears it (the row's other findings are these fixtures' own)"
python3 "$B/account" ships --release canary/s6 > /dev/null; rm -rf "$CLOCK_CANARY_DIR"; reset

echo "exhaustion — cooldown and margin (D6)"
reset; use "$S1" "10 10"; use "$P1" "10 10"
mkdir -p "$S1"; echo "{\"at\": $WED, \"window\": \"five_hour\", \"resets_at\": $(python3 -c "print($WED + 3600)")}" > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a locked window → skipped until it resets"
has "$T/out" "cooling down until" "…with the reason"
check "$(grep -c "$S1" "$T/probes")" 1 "…read once more by the live walk (cooled: claude-lock-reread), whose open reading, begun the second the lock was written, does not outdate it"
rm -f "$T/probes"; use "$S1" "45 10"; resets "$S1" "$WED" 390   # 270 min left at the case's time, two hours on: pace 10%
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 7200)") A pick --json) $(field "['account']")" "0 main" "after the reset, 45% is over 50 − 10 points of margin (and over pace)"
has "$T/out" "10 points of margin after an exhaustion" "…and the margin is named"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 8 * 86400)") A pick --json) $(field "['account']")" "0 spare" "a week later the margin is gone"
reset; use "$S1" "100 20 locked"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a probe reading a locked window → the primary"
check "$(python3 -c "import json;print(json.loads(open('$S1/exhaustion.jsonl').readline())['window'])")" "five_hour" "…and the probe wrote the exhaustion record (R11)"
reset
check "$(CLAUDE_CONFIG_DIR="$S1" ACCOUNT_NOW=$WED A exhausted --window seven_day --resets-at 1791000000 --session s1 --used 100)" 0 "exhausted (the statusline's call)"
CLAUDE_CONFIG_DIR="$S1" ACCOUNT_NOW=$WED python3 "$B/account" exhausted --window seven_day --resets-at 1791000000 --session s1
check "$(wc -l < "$S1/exhaustion.jsonl" | tr -d ' ')" 1 "…written once per session and window, into that dir's log"

reset
CLAUDE_CONFIG_DIR="$S1" python3 "$B/account" exhausted --window five_hour --resets-at 1791000000 --session s2
use "$S1" "100 20 locked"
sed -i.bak 's/2026-10-07T22:00:00+00:00/2026-10-07T22:00:00.202144+00:00/' "$T/claude" && rm -f "$T/claude.bak"  # -i.bak: GNU and BSD alike
CLAUDE_CONFIG_DIR="$S1" python3 "$B/account" exhausted --window five_hour --resets-at "$(python3 -c 'import datetime as d;print(int(d.datetime(2026,10,7,22,tzinfo=d.timezone.utc).timestamp()))')" --session s3
ACCOUNT_NOW=$WED python3 "$B/account" limits spare > /dev/null
rm -f "$S1/usage-probe.json"; ACCOUNT_NOW=$(python3 -c "print($WED + 120)") python3 "$B/account" limits spare > /dev/null
check "$(grep -c five_hour "$S1/exhaustion.jsonl")" 2 "one lock read by the status line and twice by probes is one record (microseconds and seconds agree)"
sed -i.bak 's/2026-10-07T22:00:00.202144+00:00/2026-10-07T22:00:00+00:00/' "$T/claude" && rm -f "$T/claude.bak"
reset; use "$S1" "25 10"; use "$P1" "10 10"; resets "$S1" "$WED" 270
for i in 1 2 3 4; do echo "{\"at\": $WED, \"window\": \"five_hour\", \"resets_at\": $(python3 -c "print($WED - $i * 3600)")}" >> "$S1/exhaustion.jsonl"; done
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "four exhaustions in a week: margin capped at 30 points"
has "$T/out" "5h 25% > 20%, 30 points of margin" "…50 − 30, not 50 − 40"

echo "exhaustion — a row counts only its own login's records (cooldown-account, 2026-11-02)"
# the primary's week lock, mirrored into an Orca login's profile, held that login past its own reset: the
# record's `account` (the writer's login, login_ids) is read now; a record without one counts, as before
echo '{"oauthAccount": {"accountUuid": "u-spare-0001", "emailAddress": "t@example.com"}}' > "$S1/.claude.json"
rec() { echo "{\"at\": $WED, \"window\": \"$1\", \"resets_at\": $(python3 -c "print($WED + $2)")${3:+, \"account\": \"$3\"}}"; }
reset; use "$S1" "10 10"; use "$P1" "10 10"
rec seven_day 432000 u-main-0 > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "another login's locked week in the log → ignored, the row is picked"
hasnt "$T/out" "cooling down" "…no cooldown named"
reset; rec seven_day 432000 u-spare- > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "its own login's locked week → skipped until it resets"
has "$T/out" "cooling down until" "…with the reason"
reset; rec five_hour 3600 > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a record with no account → counted, as before (nothing says whose it is)"
reset; use "$S1" "45 10"; resets "$S1" "$WED" 270
for i in 1 2 3 4; do rec five_hour "-$((i * 3600))" u-main-0 >> "$S1/exhaustion.jsonl"; done
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "four exhaustions of another login: no margin asked (45% under 50%)"
reset; use "$S1" "45 10"; resets "$S1" "$WED" 270; rec five_hour -3600 u-spare- > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "one of its own: 10 points of margin (45% over 40%)"
reset; use "$S1" "10 10"; rec seven_day 432000 u-main-0 > "$S1/exhaustion.jsonl"
ACCOUNT_NOW=$WED A check > /dev/null
has "$T/out" "exhaustion log $S1/exhaustion.jsonl holds 1 record in force of u-main-0 (not this login's u-spare-; not counted)" "check names a log holding another login's records"
CLAUDE_CONFIG_DIR="$S1" ACCOUNT_NOW=$WED python3 "$B/account" exhausted --window seven_day --resets-at "$(python3 -c "print($WED + 432000)")" --session s9 --used 100
check "$(wc -l < "$S1/exhaustion.jsonl" | tr -d ' ') $(python3 -c "import json;print([json.loads(l)['account'] for l in open('$S1/exhaustion.jsonl')])")" "2 ['u-main-0', 'u-spare-']" \
  "the status line's write: its own lock on the same week is recorded (another's never dedupes it); a plain file keeps the other's"
reset; rec seven_day 432000 u-main-0 > "$T/main-log.jsonl"; ln -s "$T/main-log.jsonl" "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a log that is a link to another login's (Orca's mirror) → its records ignored"
ACCOUNT_NOW=$WED A check > /dev/null
has "$T/out" "exhaustion log $S1/exhaustion.jsonl is a link to" "check names the link"
has "$T/out" "shared with that dir's login (each counts its own records only); it holds 1 record in force of u-main-0" "…and the other login's records in it"
CLAUDE_CONFIG_DIR="$S1" ACCOUNT_NOW=$WED python3 "$B/account" exhausted --window seven_day --resets-at "$(python3 -c "print($WED + 432000)")" --session s10 --used 100
check "$([ -L "$S1/exhaustion.jsonl" ] && echo link || echo file) $(python3 -c "import json;print([json.loads(l)['account'] for l in open('$T/main-log.jsonl')])")" "link ['u-main-0', 'u-spare-']" \
  "a write through such a link: the link left as Orca made it, the row's own record beside the other's (never deduped by it)"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "…and that own lock holds the row"
rm -f "$S1/exhaustion.jsonl"; echo '{"oauthAccount": {}}' > "$S1/.claude.json"; rec seven_day 432000 u-main-0 > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a home whose own login does not read → every record counts, as before"
check "$(CLAUDE_CONFIG_DIR="$S1" ACCOUNT_NOW=$WED A exhausted --window five_hour --resets-at "$(python3 -c "print($WED + 3600)")" --session s14 --used 100) $(wc -l < "$S1/exhaustion.jsonl" | tr -d ' ')" "0 1" \
  "…and a lock it reads is not recorded with no account (it would count for every login sharing the log): exit 0, so the status line does not retry at every render"
has "$T/out" "no login reads in $S1/.claude.json" "…saying why"
rm -f "$S1/exhaustion.jsonl"; rec seven_day 432000 u-main-0 > "$T/main-log.jsonl"; ln -s "$T/main-log.jsonl" "$S1/exhaustion.jsonl"
ACCOUNT_NOW=$WED A check > /dev/null
# account names the link's target by its real path: under a runner's TMPDIR, whose path passes through a
# system link, that is not $T's spelling, so the case expects the resolved one (runner-paths, 2026-11-03)
RT=$(cd "$T" && pwd -P)
has "$T/out" "is a link to $RT/main-log.jsonl, and this login does not read: every record in it counts here" "…a link on such a row is named as the hold it is"
rm -f "$S1/exhaustion.jsonl" "$T/main-log.jsonl"; echo '{"oauthAccount": {"accountUuid": "u-spare-0001"}}' > "$S1/.claude.json"
{ rec seven_day -864000 u-main-0 | sed "s/\"at\": [0-9.]*/\"at\": $(python3 -c "print($WED - 1036800)")/"; rec five_hour 3600 u-spare- | sed 's/"resets_at": [0-9.]*/"resets_at": "2026-10-07T20:00:00+00:00"/'; } > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a hand-edited reset (an ISO time) is read as a time: no crash, the lock holds"
rec seven_day 432000 u-spare- | sed "s/\"resets_at\": \([0-9.]*\)/\"resets_at\": \"\1\"/" > "$T/numstr.jsonl"
check "$(grep -c '"resets_at": "' "$T/numstr.jsonl")" 1 "  (the fixture holds a reset written as a quoted number)"
cp "$S1/exhaustion.jsonl" "$T/iso.jsonl"; cp "$T/numstr.jsonl" "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "…and one written as a quoted number too: the lock holds"
cp "$T/iso.jsonl" "$S1/exhaustion.jsonl"; rm -f "$T/iso.jsonl" "$T/numstr.jsonl"
ACCOUNT_NOW=$WED A check > /dev/null
hasnt "$T/out" "u-main-0" "…and another login's lock long reset and past margin is not named"
rm -f "$S1/exhaustion.jsonl"; rec seven_day 432000 u-spare- | sed 's/"u-spare-"/12345/' > "$S1/exhaustion.jsonl"
echo '{"oauthAccount": {"accountUuid": "u-spare-0001"}}' > "$S1/.claude.json"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a record whose account is no id → read as none: counted, never freed"
echo '{"oauthAccount": {"accountUuid": "u-spare-0001", "organizationUuid": "org-aaaa-1"}}' > "$S1/.claude.json"
rm -f "$S1/exhaustion.jsonl"
{ rec seven_day 432000 u-spare- | sed 's/}$/, "org": "org-bbbb"}/'; rec five_hour -3600 u-spare- | sed 's/}$/, "org": "org-bbbb"}/'; } > "$S1/exhaustion.jsonl"
use "$S1" "45 10"; resets "$S1" "$WED" 270
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "one account in another org (another seat): its lock and margin ignored"
ACCOUNT_NOW=$WED A check > /dev/null
has "$T/out" "holds 2 records in force of u-spare-/org-bbbb (not this login's u-spare-/org-aaaa; not counted)" "…check names the other seat by its org"
rec seven_day 432000 u-spare- > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "…a record of the account with no org (written before the field) still counts"
rm -f "$S1/exhaustion.jsonl"; use "$S1" "10 10"
CLAUDE_CONFIG_DIR="$S1" ACCOUNT_NOW=$WED python3 "$B/account" exhausted --window five_hour --resets-at "$(python3 -c "print($WED + 3600)")" --session s12 --used 100
check "$(python3 -c "import json;r=json.loads(open('$S1/exhaustion.jsonl').readline());print(r['account'], r['org'])")" "u-spare- org-aaaa" "a new record carries its writer's org"
rm -f "$S1/exhaustion.jsonl"; echo '{"oauthAccount": {"accountUuid": 12345}}' > "$S1/.claude.json"; rec seven_day 432000 u-main-0 > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "an accountUuid that is no string: no crash, every record counts"
echo '{"oauthAccount": {"accountUuid": "u-spare-0001"}}' > "$S1/.claude.json"
{ printf '\377\376 torn\n'; rec seven_day 432000 u-spare-; } > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a log with a byte that is no UTF-8: that line skipped, the next still read"
check "$(CLAUDE_CONFIG_DIR="$S1" ACCOUNT_NOW=$WED A exhausted --window five_hour --resets-at "$(python3 -c "print($WED + 3600)")" --session s13 --used 100) $(grep -c five_hour "$S1/exhaustion.jsonl")" "0 1" "…and a write beside it succeeds"
rm -f "$S1/exhaustion.jsonl" "$T/main-log.jsonl"; signed; unset -f rec

echo "exhaustion — a newer open reading outdates a Claude lock, and a live walk reads a cooled row again (claude-lock-reread, 2026-11-24)"
# Anthropic refreshes a week early: one host read a login's week at 26 % while every other held it "cooling down until
# Sat 12:00" on a probe's record of the day before. cl_lock writes the spare login's week lock stamped AGE seconds
# before $WED, reset at the stub's week reset (Sat 13:00), with the login's account (u-spare-, signed's)
WR=$(python3 -c "import datetime as d;print(d.datetime(2026,10,10,20,tzinfo=d.timezone.utc).timestamp())")
cl_lock() { python3 -c "import json; print(json.dumps({'at': $WED - $1, 'window': '${2:-seven_day}', 'used': 100,
  'resets_at': $WR, 'session': 'probe', 'account': '${3:-u-spare-}'}))" > "$S1/exhaustion.jsonl"; }
cl_probes() { cat "$T/probes" 2>/dev/null | grep -c "^${1:-$S1}\$"; }   # from stdin: 0 where nothing probed yet
reset; use "$P1" "10 10"; use "$S1" "10 26"; cl_lock 86400            # a day-old week lock; the login reads week 26 % now
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 main" \
  "stale week lock, no newer reading cached: a --cached pick still cools it down"
has "$T/out" "cooling down until" "  saying so"
check "$(cl_probes)" 0 "  --cached never probes"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" \
  "stale week lock, live pick: the cooled row is probed, and its newer open week outdates the lock"
check "$(cl_probes)" 1 "  probed once (the walk's second read hits the cache)"
check "$(python3 -c "import json;c=json.load(open('$S1/usage-probe.json'));print(c['from'] == c['at'] == $WED, c['account'])")" "True u-spare-" \
  "  the cache keeps when its probe began (from) and whose reading it is"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 30)") A pick --cached --json) $(field "['account']")" "0 spare" \
  "  and a --cached pick after it reads the lock outdated"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 30)") A limits --all --parked --json --cached)" 0 "  limits --all --parked --json --cached"
check "$(python3 -c "import json; o=[x for x in json.load(open('$T/out')) if x['label'] == 'spare'][0]; print(o['eligible'], 'cooling' in o['why'])")" \
  "True False" "  reads the row eligible, not cooling down"
check "$(wc -l < "$S1/exhaustion.jsonl" | tr -d ' ')" 1 "  the record stays in the log, outdated, never deleted"
reset; use "$P1" "10 10"; use "$S1" "10 26"; cl_lock 86400 five_hour
python3 -c "import json;r=json.load(open('$S1/exhaustion.jsonl'));r['resets_at']=$WED+3600;print(json.dumps(r))" > "$T/l5" && mv "$T/l5" "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a stale 5-hour lock is outdated the same way"
reset; use "$P1" "10 10"; use "$S1" "10 100"; cl_lock 86400            # the newer reading still reads the week spent
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a newer reading with the week still spent: the lock stands"
has "$T/out" "cooling down until" "  cooling down"
check "$(wc -l < "$S1/exhaustion.jsonl" | tr -d ' ')" 1 "  and that spent reading adds no second record of the same reset"
reset; use "$P1" "10 10"; use "$S1" "40 26 locked"; cl_lock 86400 five_hour
python3 -c "import json;r=json.load(open('$S1/exhaustion.jsonl'));r['resets_at']=$(python3 -c "import datetime as d;print(d.datetime(2026,10,7,22,tzinfo=d.timezone.utc).timestamp())");print(json.dumps(r))" > "$T/l5" && mv "$T/l5" "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a newer reading whose window carries a locked_reason (5h 40 %, under 100 %): the lock stands"
has "$T/out" "cooling down until" "  cooling down, not judged on its 40 %"
reset; use "$P1" "10 10"; rm -f "$S1/stub-usage"; cl_lock 86400       # the probe gives no reading
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a cooled row whose probe gives no reading: the lock stands"
check "$(cl_probes)" 2 "  probed once (and its one retry)"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 30)") A pick --json) $(field "['account']")" "0 main" "  a second live pick within CACHE_S"
check "$(cl_probes)" 2 "  does not probe again (the try is stamped)"
use "$S1" "10 26"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 61)") A pick --json) $(field "['account']")" "0 spare" \
  "  past CACHE_S it is read again, and its open week outdates the lock"
check "$(cl_probes)" 3 "  one more probe"
reset; use "$P1" "10 10"; use "$S1" "10 26"; cl_lock 86400; : > "$S1/logged-out.json"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a cooled row marked logged out: not read again"
check "$(cl_probes)" 0 "  never probed (it would fail, at two starts' cost)"
rm -f "$S1/logged-out.json"
reset; use "$P1" "10 10"; use "$S1" "10 26"
ACCOUNT_NOW=$(python3 -c "print($WED - 7200)") A limits spare > /dev/null   # an open reading two hours before the lock
cl_lock 3600
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 main" \
  "an old record is not outdated by a reading taken before it: the lock stands"
python3 - "$S1/usage-probe.json" "$WED" <<'PY2'
import json, sys
w = float(sys.argv[2]); c = json.load(open(sys.argv[1])); c["from"] = w - 3700; c["at"] = w - 60
json.dump(c, open(sys.argv[1], "w"))
PY2
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 main" \
  "an open reading whose probe began before the lock and landed after it does not outdate it"
python3 - "$S1/usage-probe.json" "$WED" <<'PY2'
import json, sys
w = float(sys.argv[2]); c = json.load(open(sys.argv[1])); c["at"] = w - 60; c.pop("from")
json.dump(c, open(sys.argv[1], "w"))
PY2
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 main" \
  "an open reading with no from (cached before claude-lock-reread) does not outdate it"
python3 - "$S1/usage-probe.json" "$WED" <<'PY2'
import json, sys
w = float(sys.argv[2]); c = json.load(open(sys.argv[1])); c["at"] = c["from"] = w - 60; c["account"] = "u-main-0"
json.dump(c, open(sys.argv[1], "w"))
PY2
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 main" \
  "a newer open reading of another login does not outdate the lock"
has "$T/out" "cooling down until" "  cooling down (not merely unread)"
python3 - "$S1/usage-probe.json" "$WED" <<'PY2'
import json, sys
w = float(sys.argv[2]); c = json.load(open(sys.argv[1])); c["at"] = c["from"] = w - 60; c.pop("account")
json.dump(c, open(sys.argv[1], "w"))
PY2
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 main" \
  "a newer open reading with no login stamp does not outdate it"
python3 - "$S1/usage-probe.json" "$WED" <<'PY2'
import json, sys
w = float(sys.argv[2]); c = json.load(open(sys.argv[1])); c["at"] = c["from"] = w + 3600; c["account"] = "u-spare-"
json.dump(c, open(sys.argv[1], "w"))
PY2
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 main" \
  "a reading stamped in the future does not outdate the lock"
cl_lock 86400 seven_day u-other-
python3 - "$S1/usage-probe.json" "$WED" <<'PY2'
import json, sys
w = float(sys.argv[2]); c = json.load(open(sys.argv[1])); c["at"] = c["from"] = w - 60
json.dump(c, open(sys.argv[1], "w"))
PY2
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 spare" "  (another login's lock never held the row anyway: own_record)"
echo '{"oauthAccount": {}}' > "$S1/.claude.json"; cl_lock 86400
# the login guard refuses such a row before any walk judges its cooldown: asked of cooldown() itself
check "$(ACCOUNT_NOW=$WED python3 - "$B/account" "$S1" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
a = SourceFileLoader("acct_cl", sys.argv[1]).load_module()
print(a.cooldown({"home": Path(sys.argv[2]), "provider": "claude", "label": "spare"}, a.now()) is not None)
PY2
)" "True" "a home whose own login does not read: no reading outdates a lock"
signed
# two probes of one login at once: the stub's answer begins at $WED, and another, begun at $WED + 5, caches its own
# while this one runs (stub-precache); the later-begun is the newer word whichever lands last
pre() { python3 -c "import json; print(json.dumps({'at': $WED + 6, 'from': $WED + 5, 'account': 'u-spare-', 'limits':
  {'seven_day': $1, 'five_hour': 20, 'locked': [$2]}}))" > "$S1/stub-precache"; }
reset; use "$P1" "10 10"; use "$S1" "10 26"; cl_lock 86400; pre 100 "'seven_day'"
ACCOUNT_NOW=$WED A limits spare > /dev/null
check "$(cl_probes) $(python3 -c "import json; c=json.load(open('$S1/usage-probe.json')); print(c['from'], c['limits']['locked'])")" \
  "1 $(python3 -c "print(float($WED) + 5)") ['seven_day']" \
  "an answer begun before the cached one is not cached over it (its lock may sit in an older record of the same reset)"
reset; use "$P1" "10 10"; use "$S1" "10 100"; cl_lock 86400; pre 26 ""
ACCOUNT_NOW=$WED A limits spare > /dev/null
check "$(cl_probes) $(wc -l < "$S1/exhaustion.jsonl" | tr -d ' ')" "1 1" \
  "a spent answer begun before a cached open one records no new lock (the old record of its reset dedups it)"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 10)") A pick --cached --json) $(field "['account']")" "0 spare" \
  "  so the later-begun open reading still frees the row"
rm -f "$S1/stub-precache"
# the same race on the Antigravity road, asked of record_exhaustion itself (agy_read passes its probe's start)
check "$(ACCOUNT_NOW=$WED python3 - "$B/account" "$T/agy-race" "$WED" <<'PY2'
import json, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
a = SourceFileLoader("acct_race", sys.argv[1]).load_module()
h, w = Path(sys.argv[2]), float(sys.argv[3]); h.mkdir(parents=True, exist_ok=True)
row = {"home": h, "provider": "antigravity", "label": "acct-agy", "email": "acct-agy-id"}
(h / "exhaustion.jsonl").write_text(json.dumps({"at": w - 86400, "window": "seven_day", "used": 100,
                                                  "resets_at": w + 345600, "session": "probe"}) + "\n")
(h / "usage-probe.json").write_text(json.dumps({"at": w - 2, "from": w - 5, "limits": {"seven_day": 16, "five_hour": 20,
                                     "locked": [], "window_buckets": [], "email": "acct-agy-id"}}))
older = a.record_exhaustion(h, "seven_day", w + 345600, 100, "probe", row=row, started=w - 9)
newer = a.record_exhaustion(h, "seven_day", w + 345600, 100, "probe", row=row, started=w - 1)
print(older, newer, len((h / "exhaustion.jsonl").read_text().splitlines()))
PY2
)" "False True 2" "Antigravity: a spent answer begun before the cached open one dedups on the old record; one begun after it is recorded"

echo "exhaustion — a lock after an outdated one of the same reset is recorded again (claude-lock-reread)"
reset; use "$P1" "10 10"; use "$S1" "10 26"; cl_lock 86400
ACCOUNT_NOW=$WED A pick --json > /dev/null   # the open reading outdates the day-old lock
CLAUDE_CONFIG_DIR="$S1" ACCOUNT_NOW=$(python3 -c "print($WED + 60)") python3 "$B/account" exhausted --window seven_day --resets-at "$WR" --session s20 --used 100
check "$(wc -l < "$S1/exhaustion.jsonl" | tr -d ' ')" 2 "the status line's lock after the open reading: recorded beside the outdated one"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 61)") A pick --cached --json) $(field "['account']")" "0 main" "  and it holds the row"
reset; use "$P1" "10 10"; use "$S1" "10 26"; cl_lock 86400
ACCOUNT_NOW=$WED A pick --json > /dev/null
use "$S1" "10 100"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 61)") A pick --json) $(field "['account']")" "0 main" \
  "a later probe that reads the week spent again: the lock holds again"
check "$(wc -l < "$S1/exhaustion.jsonl" | tr -d ' ')" 1 "  its record of the same reset stands again, so no second is written"

echo "account reread — every row here cooling down read once more (the sweep's sampler runs it hourly)"
reset; use "$P1" "10 10"; use "$S1" "10 26"
check "$(ACCOUNT_NOW=$WED A reread)" 0 "reread"
has "$T/out" "account reread: no row here is cooling down" "  with no lock: says so"
check "$(cl_probes)" 0 "  and probes nothing"
cl_lock 86400
check "$(ACCOUNT_NOW=$WED A reread)" 0 "reread with a stale week lock"
has "$T/out" "spare: cooling down until Sat 13:00 PDT — free now" "  the row read again, its newer open week frees it"
check "$(cl_probes) $(cl_probes "$P1")" "1 0" "  only the cooled row probed"
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 spare" "  and a --cached pick after it takes the row"
reset; use "$P1" "10 10"; use "$S1" "10 100"; cl_lock 86400
check "$(ACCOUNT_NOW=$WED A reread)" 0 "reread while the week is still spent"
has "$T/out" "spare: cooling down until Sat 13:00 PDT — still cooling down until Sat 13:00 PDT" "  says it still cools down"
ACCOUNT_NOW=$(python3 -c "print($WED + 30)") A reread > /dev/null
has "$T/out" "spare: cooling down until Sat 13:00 PDT — not re-read" "  read again within CACHE_S: not re-read"
check "$(cl_probes)" 1 "  one probe in all"
reset

echo "usage-probe.json — a row reads only its own login's cached reading (cooldown-account D1, 2026-11-02)"
# Orca copies ~/.claude's top-level files into a profile at each selection, usage-probe.json too: the profile's row
# read the primary's whole reading, its locked week included, until its own next probe
echo '{"oauthAccount": {"accountUuid": "u-spare-0001", "organizationUuid": "org-aaaa-1"}}' > "$S1/.claude.json"
cache() { echo "{\"at\": $WED, \"limits\": {\"plan\": \"max\", \"locked\": [\"seven_day\"], \"kinds\": [], \"five_hour\": 10, \"five_hour_resets\": null, \"seven_day\": 100, \"seven_day_resets\": $(python3 -c "print($WED + 432000)")}${1:+, \"account\": \"$1\"}${2:+, \"org\": \"$2\"}}"; }
probed() { cat "$T/probes" 2>/dev/null | grep -c "^$1\$"; }
reset; use "$S1" "10 10"; use "$P1" "10 10"; cache u-main-0 > "$S1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']") $(probed "$S1")" "0 spare 1" "another login's cached reading (Orca's copy) → not read: the row is probed, and picked on its own"
check "$(python3 -c "import json;d=json.load(open('$S1/usage-probe.json'));print(d['account'], d['org'], d['limits']['seven_day'])")" \
  "u-spare- org-aaaa 10" "…and the new reading carries the login it read"
reset; cache u-spare- org-aaaa > "$S1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']") $(probed "$S1")" "0 main 0" "its own login's cached reading → read, no probe: its locked week holds it"
reset; cache u-spare- > "$S1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']") $(probed "$S1")" "0 main 0" "…as is one of its account with no org stamp"
reset; cache > "$S1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']") $(probed "$S1")" "0 main 0" \
  "a reading with no login stamp on a row Orca does not set up → its own (written before the stamp): read, no probe"
reset; cache u-spare- org-bbbb > "$S1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']") $(probed "$S1")" "0 spare 1" "the account in another org (another seat) → probed again"
reset; cache u-main-0 > "$S1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A limits spare --cached --json) $(field "[0]['limits'], d[0]['sampled']") $(probed "$S1")" "0 None None 0" \
  "--cached (the hooks' read): another login's reading is no reading, and nothing probes"
rm -f "$S1/stub-usage"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 600)") A pick --json) $(field "['account']")" "0 main" "a failed probe never falls back to another login's reading"
hasnt "$T/out" "week 100%" "…its locked week is not named as the row's"
ACCOUNT_NOW=$WED A check > /dev/null
has "$T/out" "usage cache $S1/usage-probe.json holds u-main-0's reading (not this login's u-spare-/org-aaaa; not used — the next probe replaces it)" \
  "check names a usage cache holding another login's reading"
cache > "$S1/usage-probe.json"; ACCOUNT_NOW=$WED A check > /dev/null
hasnt "$T/out" "usage cache" "…but not one with no stamp on such a row"
cache u-spare- org-aaaa > "$S1/usage-probe.json"; ACCOUNT_NOW=$WED A check > /dev/null
hasnt "$T/out" "usage cache" "…never its own"
echo '{"oauthAccount": {}}' > "$S1/.claude.json"; cache u-main-0 > "$S1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_or", sys.argv[1]).load_module()
r = next(x for x in a.load_registry()["accounts"] if x["label"] == "spare")
print(a.limits(r, cached=True)[0]["seven_day"])' "$B/account")" "100" "a home whose login does not read takes any reading, as before (limits())"
check "$(ACCOUNT_NOW=$WED A limits spare --cached --json) $(field "[0]['limits'], d[0]['login_off'][:13]")" "0 None not signed in" \
  "…while \`limits\` shows none for it: the login guard refuses the row, and its figures are not its own"
echo '[1]' > "$S1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A limits spare --cached --json) $(field "[0]['limits']")" "0 None" "a cache that is no object reads as none, no crash"
rm -f "$S1/usage-probe.json"; signed; unset -f cache probed
reset; use "$S1" "80 10"; rm -f "$P1/stub-usage"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "the primary's probe fails → the primary runs it rather than nothing"
has "$T/out" "limits unknown — the primary runs it rather than nothing" "…and says so"
check "$(ACCOUNT_NOW=$WED A pick --cached --json) $(field "['account']")" "0 main" "…the same with --cached, so a dry run agrees with the real one"
reset; use "$S1" "80 10"; use "$P1" "10 98"
check "$(ACCOUNT_NOW=$WED A limits main)" 0 "a probe of the primary at 98% of its week"
rm "$P1/stub-usage"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 600)") A pick --json)" 3 "…then a failed probe uses that stale reading: refused, not guessed"
has "$T/out" "week 98% ≥ 95% (week ceiling)" "…naming the stale figure"

echo "a Claude plan with no 5-hour window; --hide (2026-11-01)"
# the primary's answer that day: five_hour null, and limits[] a week and Fable's week, no session window
reset; use "$S1" "80 10"; use "$P1" "null 11"; touch "$P1/stub-fable"
check "$(ACCOUNT_NOW=$WED A limits main --json) $(field "[0]['eligible'], d[0]['why']")" \
  "0 True week 11% < 95% (week ceiling); no 5-hour window" "limits[] with no session window: judged on the week, never 'unknown'"
check "$(ACCOUNT_NOW=$WED A limits main --cached --json) $(field "[0]['no_five_hour']")" "0 True" "…--json says no_five_hour, which the widget and the tier check read"
check "$(ACCOUNT_NOW=$WED A limits main)" 0 "…and said in words"
has "$T/out" "main: no 5-hour window, week 11%" "…as no 5-hour window"
reset; rm -f "$P1/stub-fable"; touch "$P1/stub-nofable"
check "$(ACCOUNT_NOW=$WED A limits main --json) $(field "[0]['eligible'], d[0]['why'], d[0]['no_five_hour']")" \
  "0 False limits unknown (no window figures) False" "a session window listed and no figure for it: a lost reading, still unknown"
check "$(ACCOUNT_NOW=$WED A limits main --cached)" 0 "…said in words"
has "$T/out" "main: 5h unknown, week 11%" "…as 5h unknown, never as no 5-hour window"
nf=$(python3 - "$B/account" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("acct_nf", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("acct_nf", l)); l.exec_module(m)
a = {"provider": "claude"}
for kinds in (["weekly_all", "weekly_scoped"], ["weekly_all"], ["weekly_scoped"], [], None, [None], ["session_v2", "weekly_all"]):
    print(m.no_five_hour(a, {"five_hour": None, "seven_day": 11, "kinds": kinds}), end=" ")
print(m.no_five_hour({"provider": "codex"}, {"five_hour": None, "seven_day": 20}))
PY
)
check "$nf" "True True False False False False False True" \
  "no_five_hour: the week and only weekly kinds; Fable's week alone, none, an empty or unknown kind stay unknown; Codex by the window's absence"
reset; rm -f "$P1/stub-nofable"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$WED A limits --all --hide 'spare, nobody' --json) $(python3 -c "import json;print([r['label'] for r in json.load(open('$T/out'))])")" "0 ['main']" "--hide: the row is left out"
check "$(grep -c spare "$T/probes")" 0 "…and never probed"
check "$(ACCOUNT_NOW=$WED A limits --all --hide '' --json) $(python3 -c "import json;print(len(json.load(open('$T/out'))))")" "0 2" "an empty --hide (the widget with no plumb/widget-hide) hides nothing"
reset

echo "pace — a 5-hour window under its elapsed share runs (2026-10-30)"
# WED is 12:00; the spare row's flat limit is 50%, its week 70%. resets <dir> WED <m>: the window ends m minutes on.
reset; use "$S1" "55 10"; use "$P1" "10 10"; resets "$S1" "$WED" 25
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "55% with 25 minutes left (pace 92%, 45 points free) → runs, over the flat 50% limit"
check "$(field "['reason']")" "week 10% < 70% (week ceiling), 5h 55% under pace 92% (10 points headroom)" "…and the reason names pace"
check "$(ACCOUNT_NOW=$WED A limits --all --cached --json; field "[0]['eligible']")" "0
True" "limits --all agrees (dispatch and tier_check read this verdict)"
reset; use "$S1" "95 10"; use "$P1" "10 10"; resets "$S1" "$WED" 2
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "95% with 2 minutes left: under pace 99%, but 5 points free < 10 → refused"
check "$(field "['skipped'][0][1]" | sed 's/; resets .*//')" "5h 95% > 50%; under pace 99%, but 5 points left < 10 of headroom" "…saying why"
reset; use "$S1" "60 10"; use "$P1" "10 10"; resets "$S1" "$WED" 180
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "60% with 3 hours left (pace 40%) → over pace, refused"
check "$(field "['skipped'][0][1]" | sed 's/; resets .*//')" "5h 60% > 50%, over pace 40%" "…naming the pace it is over"
reset; use "$S1" "45 10"; use "$P1" "10 10"; resets "$S1" "$WED" 25; echo "{\"at\": $(python3 -c "print($WED - 86400)"), \"window\": \"five_hour\", \"resets_at\": $(python3 -c "print($WED - 72000)")}" > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "an exhaustion yesterday (flat limit 40%) → pace still applies"
check "$(field "['reason']" | sed 's/.*, 5h/5h/')" "5h 45% under pace 92% (10 points headroom)" "…the same reason"
for r in null '"2026-10-07T18:00:00+00:00"' '"2026-10-08T01:00:00+00:00"'; do
  reset; use "$S1" "60 10"; use "$P1" "10 10"; echo "$r" > "$S1/stub-resets"
  check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']") $(field "['skipped'][0][1]" | sed 's/; resets .*//')" "0 main 5h 60% > 50%" "no reset inside the window's future ($r) → the flat limit alone"
done
python3 - "$ACCOUNTS_FILE" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["accounts"][0]["rules"]["pace_headroom"] = 30
json.dump(d, open(p + ".room", "w"))
PY2
reset; use "$S1" "75 10"; use "$P1" "10 10"; resets "$S1" "$WED" 10
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "75% with 10 minutes left: 25 points free ≥ the default 10 → runs"
reset; use "$S1" "75 10"; use "$P1" "10 10"; resets "$S1" "$WED" 10
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.room" ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "…and with the row's pace_headroom 30, refused"
has "$T/out" "but 25 points left < 30 of headroom" "…naming the row's own headroom"
reset; use "$S1" "10 75"; use "$P1" "10 10"; resets "$S1" "$WED" 25
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "pace lifts the 5-hour limit only: a week at 75% ≥ 70% still refuses"

echo "free below 70% — under it the 5-hour window runs whatever the limit, margin or pace (2026-10-30)"
# free_below is off by default, so the cases above judge the flat limit, margin and pace; .free sets 70 on the spare row
python3 - "$ACCOUNTS_FILE" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["accounts"][0]["rules"]["free_below"] = 70
json.dump(d, open(p + ".free", "w"))
PY2
F() { ACCOUNTS_FILE="$ACCOUNTS_FILE.free" ACCOUNT_NOW=$WED A pick --json; }
reset; use "$S1" "60 10"; use "$P1" "10 10"; resets "$S1" "$WED" 180
check "$(F) $(field "['account']")" "0 spare" "60% with 3 hours left (over pace 40%) → runs: under the row's free_below 70%"
check "$(field "['reason']")" "week 10% < 70% (week ceiling), 5h 60% under 70% (runs whatever the pace)" "…and the reason says so"
reset; use "$S1" "45 10"; use "$P1" "10 10"; resets "$S1" "$WED" 180; echo "{\"at\": $(python3 -c "print($WED - 86400)"), \"window\": \"five_hour\", \"resets_at\": $(python3 -c "print($WED - 72000)")}" > "$S1/exhaustion.jsonl"
check "$(F) $(field "['account']")" "0 spare" "45% after an exhaustion (flat limit 40%), over pace → runs: the margin judges only from 70% up"
reset; use "$S1" "75 10"; use "$P1" "10 10"; resets "$S1" "$WED" 180
check "$(F) $(field "['account']")" "0 main" "75% with 3 hours left → pace judges again: over pace 40%, refused"
reset; use "$S1" "70 10"; use "$P1" "10 10"; resets "$S1" "$WED" 180
check "$(F) $(field "['account']")" "0 main" "exactly 70% is not under 70%: pace judges, over pace 40%, refused"
reset; use "$S1" "75 10"; use "$P1" "10 10"; resets "$S1" "$WED" 10
check "$(F) $(field "['account']")" "0 spare" "75% with 10 minutes left → under pace 97% with 25 points free: runs"
reset; use "$S1" "10 75"; use "$P1" "10 10"; resets "$S1" "$WED" 180
check "$(F) $(field "['account']")" "0 main" "a week at 75% ≥ 70% still refuses with the 5-hour window under 70%"

echo "pace reads a reading at its own sample time, and a rule that is no number is off (landing review, 2026-10-30)"
reset; use "$S1" "60 10"; use "$P1" "10 10"; resets "$S1" "$WED" 180
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "60% with 3 hours left, sampled now: over pace 40%, refused"
rm "$S1/stub-usage"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 9000)") A pick --json) $(field "['account']")" "0 main" "…2.5 hours on a failed probe falls back to that reading: still refused, not under a pace of 90%"
check "$(field "['skipped'][0][1]" | sed 's/; resets .*//')" "5h 60% > 50%, over pace 40%" "…judged at the pace it was sampled at"
python3 - "$ACCOUNTS_FILE" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["accounts"][0]["rules"]["free_below"] = "70"
d["accounts"][0]["rules"]["pace_headroom"] = None
json.dump(d, open(p + ".bad", "w"))
PY2
reset; use "$S1" "60 10"; use "$P1" "10 10"; resets "$S1" "$WED" 180
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.bad" ACCOUNT_NOW=$WED A pick)" 0 "free_below \"70\" and pace_headroom null: pick still answers (no TypeError)"
has "$T/out" "rules.free_below '70' is not a number; using 0" "…free_below reads as off, said on stderr"
has "$T/out" "over pace 40%" "…and the row is judged by pace, refused"

echo "the end of the walk"
reset; use "$S1" "10 80"; use "$P1" "10 96"
check "$(ACCOUNT_NOW=$WED A pick)" 3 "every account short → exit 3, nothing picked"
has "$T/out" "main: week 96% ≥ 95%" "…each row's reason and reset"
check "$(ACCOUNT_NOW=$WED A pick --provider codex)" 3 "provider codex with no enabled Codex row → exit 3"
has "$T/out" "no enabled codex account" "…naming it"
check "$(ACCOUNT_NOW=$WED A pick --kind review)" 3 "a kind listed under capabilities.codex routes to Codex (D7)"
check "$(A limits oa)" 1 "limits of a disabled row: refused, not an empty list"
has "$T/out" "oa is disabled" "…naming it"
reset; use "$S1" "10 10"; use "$P1" "10 10"; mv "$S1" "$T/gone"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a row not set up on this machine (the always-on Mac) → skipped"
check "$(cat "$T/probes" 2>/dev/null | grep -c gone)" 0 "…without a probe"
mv "$T/gone" "$S1"
check "$(ACCOUNTS_FILE="$T/none.json" A pick)" 4 "no registry → exit 4 (callers start as before)"
python3 - "$ACCOUNTS_FILE" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["accounts"][0]["rules"]["reserve"] = {"last_hours": 24, "week_max": 100}
json.dump(d, open(p + ".last", "w"))
PY
reset; use "$S1" "10 80"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.last" ACCOUNT_NOW=$(python3 -c "print($SAT)") A pick --json) $(field "['account']")" "0 spare" "reserve.last_hours: inside the last 24 h before the reset → 100%"
reset; use "$S1" "10 80"; use "$P1" "10 10"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.last" ACCOUNT_NOW=$THU A pick --json) $(field "['account']")" "0 main" "…and not before"

echo "pick --room fable — only a seat whose plan carries Fable, with room (the principal tier's S6)"
reset; use "$S1" "10 10"; use "$P1" "10 10"; touch "$S1/stub-nofable" "$P1/stub-fable"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "control: without --room the Pro-plan row first in the walk runs it"
reset
check "$(ACCOUNT_NOW=$WED A pick --room fable --json) $(field "['account']")" "0 main" "--room fable: the row whose plan lacks Fable is skipped, the next with Fable picked"
check "$(field "['skipped']")" "[['spare', 'no Fable on its plan (pro): --room fable']]" "…the skip names the plan"
has "$T/out" "Fable's week 37%" "…and the pick's reason carries Fable's week"
reset; rm -f "$S1/stub-nofable"; touch "$S1/stub-fable"
check "$(ACCOUNT_NOW=$WED A pick --room fable --json) $(field "['account']")" "0 spare" "both carry Fable: the walk's order holds"
reset; echo 100 > "$S1/stub-fable"
check "$(ACCOUNT_NOW=$WED A pick --room fable --json) $(field "['account']")" "0 main" "the first row's Fable week full: skipped"
has "$T/out" "Fable's week 100% ≥ 70% (week ceiling)" "…by its week ceiling"
reset; echo 96 > "$P1/stub-fable"; rm -f "$S1/stub-fable"; touch "$S1/stub-nofable"
check "$(ACCOUNT_NOW=$WED A pick --room fable)" 3 "no row with Fable room → exit 3, nothing picked"
has "$T/out" "spare: no Fable on its plan" "…the Pro-plan row named"
has "$T/out" "main: Fable's week 96% ≥ 95%" "…and the primary's full Fable week"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "…while a plain pick still runs on the Pro-plan row"
reset; rm -f "$P1/stub-usage"; use "$S1" "10 90"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "control: a plain pick's unreadable primary runs it rather than nothing"
reset
check "$(ACCOUNT_NOW=$WED A pick --room fable)" 3 "--room fable: an unreadable primary is no Fable room (never a guess)"
has "$T/out" "main: Fable room unknown (no reading with limits[])" "…saying so, the room's reason alone (judge's \"limits unknown\" is the same unread probe)"
# a refusal no reset lifts still leads: extra usage on, the room unknown behind it (dispatch's resets() reads the start)
use "$P1" "10 10"; reset; touch "$P1/stub-overage"; rm -f "$P1/stub-fable"
check "$(ACCOUNT_NOW=$WED A pick --room fable --json; field "['skipped'][1][1][:14]")" "3
extra usage on" "under --room, extra usage on leads the primary's skip, never an unknown room a retry may lift"
rm -f "$P1/stub-overage"; rm -f "$P1/stub-usage"; reset
# a reading with no window figures but a full Fable week: the room's reason leads, one Fable's reset lifts
echo "{\"at\": $WED, \"limits\": {\"plan\": \"max\", \"locked\": [], \"kinds\": [], \"fable\": true, \"fable_week\": 99, \"fable_week_resets\": $(python3 -c "print($WED + 86400)"), \"five_hour\": null, \"seven_day\": null}}" > "$P1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A pick --room fable --cached --json; field "['skipped'][1][1][:16]")" "3
Fable's week 99%" "a primary with no window figures and a full Fable week: Fable's week leads (a reset lifts it)"
reset
use "$P1" "10 10"; use "$S1" "10 10"; reset; : > "$P1/stub-fable"
check "$(ACCOUNT_NOW=$WED A pick --room opus --json)" 3 "an unknown room refuses (exit 3), never the plain walk an unknown --kind falls back to"
check "$(field "['skipped']")" "[['room', \"unknown room 'opus': --room takes fable\"]]" "…naming the rooms it takes"
check "$(cat "$T/probes" 2>/dev/null | wc -l | tr -d ' ')" "0" "…before any probe"
check "$(ACCOUNT_NOW=$WED A pick --room fable --provider codex)" 3 "--room fable with a Codex provider refuses"
has "$T/out" "codex rows carry no Fable" "…saying why"
check "$(ACCOUNT_NOW=$WED A pick --room fable --kind review)" 3 "…and with a kind that routes to Codex"
has "$T/out" "codex rows carry no Fable" "…saying why (not the walk's own refusal: no enabled Codex row)"
# a plan without Fable is a refusal no reset lifts: it leads the row's reason, never judge's week or a cooldown
# (dispatch's resets() reads a leading week or cooldown as SHORT and requeues; the S6 landing review)
reset; use "$S1" "10 80"; use "$P1" "10 10"; echo 99 > "$P1/stub-fable"
check "$(ACCOUNT_NOW=$WED A pick --room fable --json; field "['skipped'][0][1]")" "3
no Fable on its plan (pro): --room fable" "a Pro row over its week ceiling: its skip is the plan, not the week"
reset; use "$S1" "10 10"; ACCOUNT_NOW=$WED A pick --json > /dev/null   # spare's reading cached: no Fable
echo "{\"at\": $WED, \"window\": \"seven_day\", \"resets_at\": $(python3 -c "print($WED + 5 * 86400)")}" > "$S1/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED A pick --room fable --json; field "['skipped'][0][1]")" "3
no Fable on its plan (pro): --room fable" "a Pro row cooling down: its cached reading's plan is said, not the cooldown"
rm -f "$P1/account-ships.json"; ACCOUNT_NOW=$WED A ships --pin pr/cool spare > /dev/null; echo 37 > "$P1/stub-fable"; rm -f "$P1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED A pick --room fable --ship pr/cool --json; field "['account']")" "0
main" "a ship pinned to a Pro row cooling down moves, never waits out the cooldown"
check "$(ACCOUNT_NOW=$WED A pick --ship pr/cool --json; field "['account']")" "0
main" "…(pinned there now)"
rm -f "$P1/account-ships.json" "$S1/exhaustion.jsonl"; : > "$P1/stub-fable"; reset
check "$(ACCOUNTS_FILE="$T/none.json" A pick --room opus)" 3 "an unknown room with no registry: refused (exit 3), never read as no registry (exit 4)"
has "$T/out" "unknown room 'opus'" "…naming it"
check "$(ACCOUNTS_FILE="$T/none.json" A pick --room fable)" 4 "…while --room fable with no registry is no registry, as a plain pick"
# a ship pinned to a row whose Fable is unknown moves, as pick skips such a row (never waits on a reading)
reset; rm -f "$S1/stub-nofable"; use "$S1" "10 10"; ACCOUNT_NOW=$WED A ships --pin pr/unk spare > /dev/null
check "$(ACCOUNT_NOW=$WED A pick --room fable --ship pr/unk --json; field "['account']")" "0
main" "a ship pinned to a row with no limits[] reading moves under --room fable"
has "$T/out" "moved: spare is of unknown Fable room" "…saying why"
rm -f "$P1/account-ships.json"; touch "$S1/stub-nofable"; reset
reset; rm -f "$P1/account-ships.json"
check "$(ACCOUNT_NOW=$WED A ships --pin pr/ship spare; ACCOUNT_NOW=$WED A pick --room fable --ship pr/ship --json) $(field "['account']")" "0
0 main" "a ship pinned to a row whose plan lacks Fable moves under --room fable"
has "$T/out" "moved: spare is on a plan without Fable (pro)" "…saying why"
reset; echo 99 > "$P1/stub-fable"
check "$(ACCOUNT_NOW=$WED A pick --room fable --ship pr/ship)" 3 "a ship on a row whose Fable week is full waits there (exit 3)"
has "$T/out" "ship pr/ship stays on main and waits: Fable's week 99%" "…saying so"
check "$(ACCOUNT_NOW=$WED A pick --room nope --ship pr/ship)" 3 "…and an unknown room refuses a ship too"
rm -f "$P1/account-ships.json" "$S1/stub-nofable" "$P1/stub-fable"; reset

echo "paid overage — judge refuses a row whose extra usage is on (costs S8)"
reset; use "$S1" "10 10"; use "$P1" "10 10"; touch "$S1/stub-overage"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "the first row's extra usage on → skipped, the primary picks it"
check "$(field "['skipped']")" "[['spare', 'extra usage on: work here may bill past the plan (account pick --allow-overage, attended only)']]" "…and the skip says why"
check "$(python3 -c "import json;print(json.load(open('$S1/usage-probe.json'))['limits']['extra_usage'])")" \
  "{'enabled': True, 'user_disabled': False, 'spend_limit_reached': False, 'used_credits': 120, 'monthly_limit': 4000, 'utilization': 3}" \
  "the probe's cache carries extra_usage, in the core's parse"
check "$(python3 -c "import json;print(json.load(open('$P1/usage-probe.json'))['limits']['extra_usage'])")" \
  "None" "…an answer without the field caches None (no reading), never a refusal"
check "$(ACCOUNT_NOW=$WED env -u CLAUDE_UNATTENDED python3 "$B/account" pick --allow-overage --json > "$T/out" 2>&1; echo $?) $(field "['account']")" "0 spare" \
  "--allow-overage, attended: the first row runs it after all"
check "$(ACCOUNT_NOW=$WED CLAUDE_UNATTENDED=dispatch python3 "$B/account" pick --allow-overage --json > "$T/out" 2>&1; echo $?)" "2" \
  "--allow-overage from an unattended caller: refused, exit 2"
has "$T/out" "may not pass it" "…said on stderr"
# a later row: pick returns at the first eligible one, so a refusal there is only seen once the rows
# before it are refused (AGENTS.md's \`account pick\` trap)
rm -f "$S1/stub-overage"; touch "$P1/stub-overage"; reset; use "$S1" "10 90"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$WED A pick --json)" "3" "the first row full, the later primary's extra usage on → nobody runs it (exit 3)"
check "$(field "['skipped'][1]")" "['main', 'extra usage on: work here may bill past the plan (account pick --allow-overage, attended only)']" \
  "…the primary refused for overage, never taken as 'limits unknown'"
check "$(ACCOUNT_NOW=$WED A limits --all --cached --json; field "[1]['eligible']"; field "[1]['why']")" "0
False
extra usage on: work here may bill past the plan (account pick --allow-overage, attended only)" \
  "limits --all --json: the later row's own verdict says overage"
check "$(ACCOUNT_NOW=$WED A limits --all --cached --json; field "[1]['overage']"; field "[0]['overage']")" "0
True
False" "…and its overage flag, which dispatch's --force reads"
check "$(ACCOUNT_NOW=$WED A pick --bound --json)" "3" "--bound: the primary with overage on is refused too"
check "$(ACCOUNT_NOW=$WED env -u CLAUDE_UNATTENDED python3 "$B/account" pick --bound --allow-overage --json > "$T/out" 2>&1; echo $?) $(field "['account']")" "0 main" \
  "…unless a person passes --allow-overage"
rm -f "$P1/stub-overage"; reset
touch "$S1/stub-overage-off"; reset; use "$S1" "10 10"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "extra usage on but switched off by the user: it cannot bill, the row runs it"
rm -f "$S1/stub-overage-off"; reset

echo "env, limits, check"
check "$(python3 "$B/account" env spare)" "CLAUDE_CONFIG_DIR=$S1" "env of a secondary"
check "$(python3 "$B/account" env main | wc -c | tr -d ' ')" 0 "env of the default dir is empty — CLAUDE_CONFIG_DIR=~/.claude would log it out"
check "$(env -u CLAUDE_CONFIG_DIR python3 "$B/account" which; echo "rc=$?")" "rc=1" "which on the default dir: no label, so dispatch --next stays auto (review 2026-10-06)"
reset; use "$S1" "12 41"
check "$(A limits spare)" 0 "limits"
has "$T/out" "spare: 5h 12% (resets" "…prints the windows"
has "$T/out" "plan pro" "…and the plan the probe reports (R5)"
check "$(A limits --all --cached --json; field "[1]['limits']")" "0
None" "--cached never probes: the primary has no cache"
mkdir -p "$P1/themes"   # account add makes it; this fixture links by hand
for n in projects sessions skills plugins agents rules themes; do ln -s "$P1/$n" "$S1/$n"; done
echo t@example.com > "$S1/stub-login"
check "$(A check)" 1 "check: a logged-out row is a problem"
has "$T/out" "spare: t@example.com (pro)" "…the logged-in row names its login"
has "$T/out" "main (primary): NOT logged in" "…the other says so, with the command"
echo p@example.com > "$P1/stub-login"; rm "$S1/sessions"; mkdir "$S1/sessions"
check "$(A check)" 1 "check: a shared link that became a real directory (R2)"
has "$T/out" "links: sessions is a real directory" "…is named"

echo "two dirs on one login (2026-10-05: spare signed in as the primary's account)"
# a signed-in dir has started once, so it carries the first-start keys (bare_login: one that has not)
# each writes the credential too (the login guard reads both): beside the file, or in <dir>/.claude where the file is
# a home folder's (the default dir keeps its .claude.json one level up)
login() { echo "{\"hasCompletedOnboarding\": true, \"lastOnboardingVersion\": \"2.1.300\", \"numStartups\": 3, \"claudeInChromeDefaultEnabled\": true, \"oauthAccount\": {\"accountUuid\": \"$2\", \"emailAddress\": \"$3\"}}" > "$1"; creds_of "$1"; }
bare_login() { echo "{\"oauthAccount\": {\"accountUuid\": \"$2\", \"emailAddress\": \"$3\"}}" > "$1"; creds_of "$1"; }
creds_of() { local d; d=$(dirname "$1"); if [ -d "$d/.claude" ]; then creds "$d/.claude"; else creds "$d"; fi; }
login "$HOME/.claude.json" u-primary p@example.com; login "$S1/.claude.json" u-primary p@example.com
echo p@example.com > "$S1/stub-login"; ln -s "$P1/CLAUDE.md" "$S1/CLAUDE.md"
reset; use "$S1" "10 10"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "a secondary on the primary's login → the primary, never the duplicate"
check "$(grep -c "$S1" "$T/probes")" 0 "…without probing it"
check "$(ACCOUNT_NOW=$WED A limits --all --cached --json; field "[0]['eligible']")" "0
False" "limits: the duplicate is not eligible"
has "$T/out" "same login as main (p@example.com)" "…and says whose login it carries"
rm_own "$S1/sessions"; ln -s "$P1/sessions" "$S1/sessions"
check "$(A check)" 1 "check: a duplicate login is a problem"
has "$T/out" "⚠   spare" "…marked ⚠"
has "$T/out" "auth login" "…with the re-login line"
login "$S1/.claude.json" u-second t@example.com; echo t@example.com > "$S1/stub-login"
reset; use "$S1" "10 10"; use "$P1" "10 10"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "its own login again → picked as before"
check "$(A check)" 0 "check: clean once it has its own login"
echo "check — the first-start keys (orca-launcher S2)"
# what the always-on Mac's fallback dir held: a login, trust on each project, no onboarding (the design's S1, finding 1)
cat > "$S1/.claude.json" <<'J'
{"oauthAccount": {"accountUuid": "u-second", "emailAddress": "t@example.com"},
 "projects": {"/p/plain": {"hasTrustDialogAccepted": true},
              "/p/yes": {"hasTrustDialogAccepted": true, "hasClaudeMdExternalIncludesWarningShown": true, "hasClaudeMdExternalIncludesApproved": true},
              "/p/untrusted": {"hasTrustDialogAccepted": false}}}
J
check "$(A check)" 1 "check: a signed-in dir without the first-start keys is a problem"
has "$T/out" "⚠   spare" "…marked ⚠"
has "$T/out" "first start: lacks hasCompletedOnboarding, lastOnboardingVersion, numStartups, claudeInChromeDefaultEnabled; 1 trusted project without the imports answer — $B/account setup" \
  "…naming each key and the projects owed the answer (a Yes kept, an untrusted one not counted), with the fix"
cat > "$S1/.claude.json" <<'J'
{"oauthAccount": {"accountUuid": "u-second", "emailAddress": "t@example.com"},
 "hasCompletedOnboarding": false, "lastOnboardingVersion": "2.1.300", "numStartups": 2, "claudeInChromeDefaultEnabled": false}
J
check "$(A check)" 1 "check: hasCompletedOnboarding false waits at the theme picker as an absent key does"
has "$T/out" "first start: lacks hasCompletedOnboarding — " "…and only that key is named"
echo '{"oauthAccount": ' > "$S1/.claude.json"
check "$(A check)" 1 "check: a .claude.json that does not parse passes nothing"
has "$T/out" "first start: $S1/.claude.json does not parse" "…and says so"
login "$S1/.claude.json" u-second t@example.com
check "$(A check)" 0 "…clean again with the keys"
python3 - "$ACCOUNTS_FILE" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["accounts"].insert(0, {"label": "old", "provider": "claude", "home": "~/.claude-old", "enabled": False})
json.dump(d, open(p + ".old", "w"))
PY
mkdir -p "$HOME/.claude-old"; login "$HOME/.claude-old/.claude.json" u-second t@example.com
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.old" ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 spare" "a disabled row on the same login claims nothing"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.old" A limits --all --parked --cached --json; python3 -c "import json;print(dict((r['label'], r['same_as']) for r in json.load(open('$T/out')) if r['label'] in ('old', 'spare')))")" "0
{'old': 'spare', 'spare': None}" "limits --all --parked: the parked row is the duplicate, never the enabled one (one week, one card)"
echo '[]' > "$S1/.claude.json"
check "$(ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 main" "an unreadable .claude.json marks nothing and crashes nothing (and holds no login: the guard passes it by)"
login "$S1/.claude.json" u-second t@example.com

echo "setup — a Mac built from the logins file (work-account E1)"
export ACCOUNT_LOGINS="$T/logins.json" ACCOUNT_HOST=laptop
# privy (the vault) and cv are the owner tenant's: work, no tenant's, is refused them (deny-drift, 2026-11-03:
# what its deny list said until then)
cat > "$ACCOUNTS_FILE.f" <<'J'
{"accounts": [
  {"label": "work", "provider": "claude", "home": "~/.claude-work", "enabled": false,
   "rules": {"week_max": 90, "window_max": 80}},
  {"label": "spare", "provider": "claude", "home": "~/.claude-spare", "enabled": false, "tenant": "owner"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "tenant": "owner"}],
 "tenants": {"owner": {"repos": ["privy", "cv"]}}}
J
cat > "$ACCOUNT_LOGINS" <<'J'
{"logins": {"main": {"email": "p@example.com", "plan": "max", "macs": ["laptop", "server"]},
            "work": {"email": null, "paid_by": "employer", "macs": ["laptop", "server"]},
            "spare": {"email": "t@example.com", "macs": [], "note": "parked"}},
 "share": {"design": [{"email": "z@example.com", "access": "edit"}]}}
J
F="$HOME/.claude-work"
login "$HOME/.claude.json" u-primary p@example.com
SA() { ACCOUNTS_FILE="$ACCOUNTS_FILE.f" A setup "$@"; }
check "$(SA)" 1 "setup: a dir the file lists for this Mac and no login → exit 1"
check "$([ -L "$F/projects" ] && [ -L "$F/CLAUDE.md" ] && echo linked)" linked "…the missing dir is made with its links (add --no-login)"
check "$(python3 -c "import json;d=json.load(open('$F/.claude.json'));print(d['hasCompletedOnboarding'], d['lastOnboardingVersion'], d['numStartups'], d['claudeInChromeDefaultEnabled'])")" "True 2.1.310 1 False" \
  "…and its first-start keys, the version read from \`claude --version\` (orca-launcher S2)"
has "$T/out" "work: not signed in on laptop" "…and the login it owes is named"
has "$T/out" "CLAUDE_CONFIG_DIR=$F claude auth login" "…with the line to run"
has "$T/out" "spare: not listed for laptop (parked)" "a parked row (macs: []) is left alone"
has "$T/out" "ok  main: p@example.com (max)" "the primary agrees with the file"
login "$F/.claude.json" u-f f@example.com; echo f@example.com > "$F/stub-login"
check "$(SA --no-record)" 0 "--no-record (the always-on Mac's leg): a login the file lacks is not written"
check "$(python3 -c "import json;print(json.load(open('$ACCOUNT_LOGINS'))['logins']['work']['email'])")" None "…the file is untouched"
check "$(SA)" 0 "a login the file lacks → recorded"
check "$(python3 -c "import json;e=json.load(open('$ACCOUNT_LOGINS'))['logins']['work'];print(e['email'], e['plan'], e['paid_by'])")" "f@example.com pro employer" "…e-mail and plan read back, the rest kept"
check "$(python3 -c "import json;print(json.load(open('$ACCOUNT_LOGINS'))['share']['design'][0]['email'])")" "z@example.com" "…and the file's other keys (share, hooks/design_route.py) kept"
check "$(SA)" 0 "a second run changes nothing"
check "$(grep -c '^  ok  ' "$T/out")" 3 "…and prints ok per row it builds, and one for the memory links"
has "$T/out" "ok  memory: nothing to link or change here" "…no registry here: nothing to link, said once"
echo "setup — every registered repo's memory behind its link (memory-links, atlas's knowledge-home adopt --all)"
mkdir -p "$HOME/projects/mrepo" "$T/mvault/memory"; git -C "$HOME/projects/mrepo" init -q
echo '{"repos": {"mrepo": {}}, "scopes": {}}' > "$T/mrepos.json"
ms=$(python3 -c "import re,sys;print(re.sub('[^A-Za-z0-9]','-',sys.argv[1]))" "$(cd "$HOME/projects/mrepo" && pwd -P)")
mkdir -p "$HOME/.claude/projects/$ms/memory"; echo n > "$HOME/.claude/projects/$ms/memory/n.md"   # $F/projects links here
check "$(CLAUDE_REPOS_JSON="$T/mrepos.json" ATLAS_VAULT="$T/mvault" SA)" 0 "a plain memory folder: setup still exits 0…"
check "$(readlink "$F/projects/$ms/memory")|$(cat "$T/mvault/memory/mrepo/n.md" 2>/dev/null)" "$(cd "$T" && pwd -P)/mvault/memory/mrepo|n" "…the folder moved into its home and linked back"
has "$T/out" "mem move" "…named in setup's output"
mkdir -p "$HOME/projects/ck"; echo '{"repos": {"mrepo": {}, "ck": {}}, "scopes": {"c": {"repos": ["ck", "mrepo"], "confidential": true}}}' > "$T/mrepos2.json"
check "$(CLAUDE_REPOS_JSON="$T/mrepos2.json" ATLAS_VAULT="$T/mvault" SA)" 1 "a repo refused (its scope's knowledge repo has no memory/): setup owes it, exit 1…"
has "$T/out" "held back" "…the refusal said as a count…"
hasnt "$T/out" "mrepo" "…the confidential repo never named (--hold-confidential)"
printf '{"repos": {' > "$T/mrepos3.json"
check "$(CLAUDE_REPOS_JSON="$T/mrepos3.json" ATLAS_VAULT="$T/mvault" SA)" 1 "a registry that does not read: setup exits 1…"
has "$T/out" "⚠   knowledge-home: the registry" "…with a ⚠ line saying why"
rm_own "$T/mrepos3.json"
rm_own "$T/mvault" "$T/mrepos.json" "$T/mrepos2.json"; rm -f "$HOME/.claude/projects/$ms/memory"; rm_own "$HOME/projects/mrepo" "$HOME/projects/ck"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.f" A limits --all --cached --json; python3 -c "import json;print([r['label'] for r in json.load(open('$T/out'))])")" "0
['main']" "limits --all: a parked row is not listed (the walk, the tier check)"
rm -f "$P1/usage-probe.json"   # setup probed the primary once login() gave it a credential (doctor's blind reads it)
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.f" A limits --all --parked --cached --json; python3 -c "import json;print([(r['label'], r['enabled'], r['eligible'], r['why']) for r in json.load(open('$T/out'))])")" \
  "0
[('work', False, False, 'parked (enabled: false in accounts.json.f); limits unknown (no probe answered, none cached)'), ('spare', False, False, 'parked (enabled: false in accounts.json.f); week 0% < 100% (week ceiling), 5h 0% ≤ 100%'), ('main', True, False, 'limits unknown (no probe answered, none cached)')]" "limits --all --parked: the parked rows too, never eligible, judge's own reason kept (the widget draws them as off)"
login "$F/.claude.json" u-other x@example.com
check "$(SA)" 1 "a dir signed in as another account than the file says → exit 1"
has "$T/out" "signed in as x@example.com on laptop, the logins file says f@example.com" "…naming both"
check "$(SA --peer server-claude)" 1 "the peer's form of the line"
has "$T/out" "ssh -t server-claude 'CLAUDE_CONFIG_DIR=$F $T/claude auth login'" "…is ssh -t with the binary spelled out"
check "$(ACCOUNT_SSH=false ACCOUNTS_FILE="$ACCOUNTS_FILE.f" A setup --host server)" 1 "setup --host: an unreachable peer is one line"
mkdir -p "$HOME/projects/overlay"; ln -sfn "$B" "$HOME/projects/overlay/bin"; ln -sfn "$B/../hooks" "$HOME/projects/overlay/hooks"
check "$(ACCOUNT_SSH="sh -c" ACCOUNTS_FILE="$ACCOUNTS_FILE.f" A setup --host server)" 1 "setup --host runs on the peer (a stub ssh: sh -c) and passes its exit"
has "$T/out" "ssh -t server-claude" "…its lines in the ssh -t form"
check "$(ACCOUNT_LOGINS="$T/none.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.f" A setup)" 1 "no logins file → says so, exit 1"

echo "setup — the first-start keys an unattended interactive start needs (orca-launcher S2)"
# that dir's shape: signed in, trusted, never through onboarding; written whole and atomically, as a
# Claude Code save is, so a read never meets half a file
fixture() { python3 - "$F/.claude.json" <<'PY'
import json, os, sys
d = {"oauthAccount": {"accountUuid": "u-f", "emailAddress": "f@example.com"}, "theme": "dark",
     "projects": {"/p/plain": {"hasTrustDialogAccepted": True, "allowedTools": ["Read"]},
                  "/p/yes": {"hasTrustDialogAccepted": True, "hasClaudeMdExternalIncludesWarningShown": True,
                             "hasClaudeMdExternalIncludesApproved": True},
                  "/p/unshown": {"hasTrustDialogAccepted": True, "hasClaudeMdExternalIncludesWarningShown": False,
                                 "hasClaudeMdExternalIncludesApproved": False},
                  "/p/untrusted": {"hasTrustDialogAccepted": False}}}
open(sys.argv[1] + ".fx", "w").write(json.dumps(d))
os.replace(sys.argv[1] + ".fx", sys.argv[1])
PY
}
keys() { python3 -c "
import json, os, sys
d = json.load(open(sys.argv[1])); p = d['projects']
a = lambda k: (p[k].get('hasClaudeMdExternalIncludesWarningShown'), p[k].get('hasClaudeMdExternalIncludesApproved'))
print(d.get('hasCompletedOnboarding'), d.get('lastOnboardingVersion'), d.get('numStartups'), d.get('claudeInChromeDefaultEnabled'), d['theme'], d['oauthAccount']['emailAddress'],
      '|', a('/p/plain'), p['/p/plain']['allowedTools'], '|', a('/p/yes'), '|', a('/p/unshown'), '|', sorted(p['/p/untrusted']),
      '|', oct(os.stat(sys.argv[1]).st_mode & 0o777))" "$F/.claude.json"; }
fixture; chmod 600 "$F/.claude.json"
check "$(SA)" 0 "setup: a signed-in dir without the first-start keys → written, nothing owed"
has "$T/out" "keys work: 7 first-start keys written to $F/.claude.json" "…counted and named"
check "$(keys)" "True 2.1.310 1 False dark f@example.com | (True, False) ['Read'] | (True, True) | (True, False) | ['hasTrustDialogAccepted'] | 0o600" \
  "…onboarding done at the installed version, the Chrome offer and the imports answered No (each trusted project); a Yes, an untrusted project, every other key and the file's mode kept"
check "$(python3 -c "import json;d=json.load(open('$HOME/.claude.json'));print(d['lastOnboardingVersion'], d['numStartups'], d['claudeInChromeDefaultEnabled'])")" "2.1.300 3 True" \
  "…a dir that has started keeps its own version, count and Yes to Chrome"
check "$(SA)" 0 "a second run writes nothing"
hasnt "$T/out" "keys work" "…and prints no keys line"
fixture; touch "$T_NOVERSION"
check "$(SA)" 1 "claude gives no version → owed, never a guessed lastOnboardingVersion"
has "$T/out" "work: first-start keys owed — \`$T/claude --version\` gave no version" "…naming the command"
check "$(keys | cut -d' ' -f1-4)" "None None None None" "…and the file untouched"
rm -f "$T_NOVERSION"
echo '{"oauthAccount": ' > "$F/.claude.json"
check "$(SA)" 1 "a .claude.json that does not parse → owed"
has "$T/out" "work: first-start keys owed — $F/.claude.json:" "…naming the file"
check "$(cat "$F/.claude.json")" '{"oauthAccount": ' "…which is left as it was"
# Land an atomic Claude Code save at setup's settling point, $1 times. A background grep
# racing a 0.6-second delay missed the second write on loaded Linux runners. Exercise setup's
# real entry point, but control only the work row's settling events, never subprocess's clock.
setup_saves() {
  ACCOUNTS_FILE="$ACCOUNTS_FILE.f" python3 - "$B/account" "$1" > "$T/out" 2>&1 <<'PY'
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import os, sys, types
from unittest.mock import patch

loader = SourceFileLoader("account_saves", sys.argv[1])
a = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(a)
wanted = int(sys.argv[2])
write = a.write_first_start
calls = []

def write_with_saves(row, version):
    if row["label"] != "work":
        return write(row, version)
    p = a.claude_json(row)
    stale = p.read_bytes()
    def save(delay):
        calls.append(delay)
        assert len(calls) <= 2, "setup must retry at most once"
        if len(calls) <= wanted:
            tmp = p.with_name(p.name + ".save")
            tmp.write_bytes(stale)
            os.chmod(tmp, p.stat().st_mode & 0o7777)
            os.replace(tmp, p)
    with patch.object(a, "time", types.SimpleNamespace(sleep=save)):
        return write(row, version)

with patch.object(a, "write_first_start", write_with_saves):
    rc = a.main(["setup"])
assert calls == [a.SETTLE, a.SETTLE], calls
sys.exit(rc)
PY
  echo $?
}
fixture
check "$(setup_saves 1)" 0 "a save that takes the keys once → read back and written again"
check "$(keys | cut -d' ' -f1-4)" "True 2.1.310 1 False" "…and they hold"
fixture
check "$(setup_saves 2)" 1 "…twice → owed, never a loop"
has "$T/out" "work: first-start keys owed — a Claude Code save took the keys twice from $F/.claude.json — run setup again" "…saying so"

echo "setup — a dir a login's first run made: its own skills/ adopted, rules linked (issue [account-link-real-dirs])"
# what a Claude login's first run leaves before anything links its dir: a real skills/ holding only synced/, a bucket's
# folder beside its .bucket-* marker; one bucket the shared folder holds already, with its own copy
SH="$P1/skills/synced"; G="$F/skills.pre-link-2026-10-07"
mkdir -p "$SH/b-shared"; echo shared > "$SH/b-shared/x"
rm -f "$F/skills" "$F/rules"; mkdir -p "$F/skills/synced/b-new" "$F/skills/synced/b-shared"
echo new > "$F/skills/synced/b-new/x"; : > "$F/skills/synced/.bucket-b-new"; echo own > "$F/skills/synced/b-shared/x"
fixture
SAW() { ACCOUNT_NOW=$WED SA "$@"; }
check "$(SAW)" 0 "setup: an existing dir whose skills/ holds only synced/ → linked, nothing owed"
check "$(readlink "$F/skills") $(readlink "$P1/skills-work/synced")" "$P1/skills-work $SH" "…skills/ is a link to the employer logins' folder (work is one), which links the shared synced/"
check "$(cat "$SH/b-new/x"; [ -f "$SH/.bucket-b-new" ] && echo marker)" "new
marker" "…the login's bucket and its marker moved into the shared synced/"
check "$(cat "$SH/b-shared/x") $(cat "$G/synced/b-shared/x")" "shared own" "…a bucket already shared kept, the login's copy left in the renamed folder"
check "$(ls -d "$F"/skills.pre-link-* | wc -l | tr -d ' ')" 1 "…the folder renamed with the day, never deleted"
has "$T/out" "linked  $F/skills → $P1/skills-work (its own folder kept as skills.pre-link-2026-10-07; synced/: 2 moved to $SH, 1 already there kept)" "…and said"
check "$(readlink "$F/rules")" "$P1/rules" "a missing rules is linked"
has "$T/out" "linked  $F/rules → $P1/rules" "…and said"
has "$T/out" "keys work: 7 first-start keys written to $F/.claude.json" "the first-start keys written in the same run"
check "$(SAW)" 0 "a second run changes nothing"
hasnt "$T/out" "linked" "…links nothing"
hasnt "$T/out" "keys work" "…writes no keys"
check "$(ls -d "$F"/skills.pre-link-* | wc -l | tr -d ' ')" 1 "…and renames nothing"
check "$(grep -c '^  ok  ' "$T/out")" 3 "…printing ok per row, as before, and one for the memory links"
rm -f "$F/skills"; mkdir -p "$F/skills/synced" "$F/skills/mine"; : > "$F/skills/mine/SKILL.md"
check "$(SAW)" 0 "a skills/ folder holding more than synced/ → left"
has "$T/out" "⚠ left  $F/skills: a real folder holding more than synced/" "…with the warning"
check "$([ -d "$F/skills/mine" ] && ! [ -L "$F/skills" ] && echo kept) $(ls -d "$F"/skills.pre-link-* | wc -l | tr -d ' ')" "kept 1" "…untouched, nothing renamed"
rm_own "$F/skills/mine"; rm_own "$F/skills/synced"; ln -s "$T" "$F/skills/synced"
check "$(SAW)" 0 "a synced/ that is a link → left"
has "$T/out" "⚠ left  $F/skills: a real folder holding more than synced/" "…with the warning"
rm -f "$F/skills/synced"
check "$(SAW)" 0 "an empty skills/ folder → linked"
check "$(readlink "$F/skills") $([ -d "$G-1" ] && echo "$(basename "$G-1")")" "$P1/skills-work skills.pre-link-2026-10-07-1" \
  "…its folder renamed beside the day's first, never onto it"
# the shared skills/ reached by another path is the login's own folder: never linked to itself (the build review)
mv "$P1/skills" "$T/p1-skills"; rm -f "$F/skills"; mkdir -p "$F/skills/synced/b-z"; ln -s "$F/skills" "$P1/skills"
check "$(SAW)" 0 "a skills/ folder the shared one is by another path → left"
has "$T/out" "⚠ left  $F/skills: it is $P1/skills by another path — never linked to itself" "…with the warning"
check "$([ -d "$F/skills/synced/b-z" ] && ! [ -L "$F/skills" ] && echo kept) $(ls -d "$F"/skills.pre-link-* | wc -l | tr -d ' ')" "kept 2" \
  "…untouched, nothing renamed"
rm -f "$P1/skills"; mv "$T/p1-skills" "$P1/skills"; rm_own "$F/skills/synced"
if [ "$(id -u)" != 0 ]; then   # root writes past the mode
  chmod 555 "$F"
  check "$(SAW)" 1 "a link that cannot be made → owed, exit 1"
  has "$T/out" "⚠ fail  $F/skills:" "…said as a fail"
  chmod 755 "$F"
fi
rm_own "$F/skills" "$P1/skills-work"; ln -s "$P1/skills" "$F/skills"
# the build review's round 2: a home reaching the default dir by another path links nothing; a shared synced/
# that is a link into the login's folder, or a symlink loop at the shared skills/, is left, never followed
cat > "$T/self-links.py" <<'PY'
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import os, sys
sys.dont_write_bytecode = True
loader = SourceFileLoader("account_self", sys.argv[1])
a = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(a)
t = Path(sys.argv[2])
alias = t / "alias-default"
alias.symlink_to(a.DEFAULT_DIR)
before = sorted(os.listdir(a.DEFAULT_DIR))
lines, owed = a.link_dir({"label": "acct-alias"}, alias, quiet=True)
print(len(lines), owed, lines[0].endswith("by another path — never linked to itself"), sorted(os.listdir(a.DEFAULT_DIR)) == before)
login, shared = t / "acct-x", t / "shared"
(login / "skills" / "synced" / "b-1").mkdir(parents=True)
shared.mkdir()
(shared / "synced").symlink_to(login / "skills" / "synced")
print(a.adopt_skills(login / "skills", shared) is not None, (login / "skills").is_dir() and not (login / "skills").is_symlink())
loop = t / "loop-skills"
loop.symlink_to(loop)
line = a.adopt_skills(login / "skills", loop)
# before 3.13 resolve() raises on the loop (⚠ left); from 3.13 it returns, and the mkdir in it fails (⚠ fail)
print(line.startswith("  ⚠ "), (login / "skills").is_dir() and not (login / "skills").is_symlink())
PY
mkdir -p "$T/self"
check "$(python3 "$T/self-links.py" "$B/account" "$T/self" 2>&1)" "1 True True True
True True
True True" "a home that is the default dir by another path links nothing, owed; a shared synced/ into the login or a loop is left"
rm_own "$T/self" "$T/self-links.py"
# profile-themes (2026-11-27): Orca's theme sync wrote themes/orca.json and `"theme": "custom:orca"` into the dirs
# that existed at its run; a login made later had neither. themes/ is linked, a real copy folded in, the theme carried
cat > "$T/themes.py" <<'PY'
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import json, os, sys
sys.dont_write_bytecode = True
loader = SourceFileLoader("account_themes", sys.argv[1])
a = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(a)
t = Path(sys.argv[2])
d = a.DEFAULT_DIR = t / "default"
a.employer = lambda row: False
d.mkdir(); (d / "CLAUDE.md").write_text("x\n")
(d / "settings.json").write_text('{"theme": "custom:orca"}\n')
out = []
new = t / "acct-new"; new.mkdir()
s = new / "settings.json"; s.write_text('{"keep": 1}\n'); os.chmod(s, 0o600)
out.append(any("no theme" in x for x in a.link_problems({"label": "acct-new", "provider": "claude", "home": new})))
lines, owed = a.link_dir({"label": "acct-new"}, new, quiet=True)
out.append(os.readlink(new / "themes") == str(d / "themes") and (d / "themes").is_dir())   # a missing target made
out.append(json.loads(s.read_text()) == {"keep": 1, "theme": "custom:orca"} and s.stat().st_mode & 0o777 == 0o600)
out.append(f"  theme   custom:orca in {s}" in lines and not owed)
out.append(a.link_dir({"label": "acct-new"}, new, quiet=True) == ([], False))   # a second run does nothing
out.append(a.link_problems({"label": "acct-new", "provider": "claude", "home": new}) == [])
mine = t / "acct-dark"; mine.mkdir(); (mine / "settings.json").write_text('{"theme": "dark"}\n')
out.append(a.carry_theme(mine) is None and json.loads((mine / "settings.json").read_text()) == {"theme": "dark"})
bare = t / "acct-bare"; bare.mkdir()
out.append(a.carry_theme(bare) is not None and json.loads((bare / "settings.json").read_text()) == {"theme": "custom:orca"})
(d / "themes" / "orca.json").write_text("orca\n")
old = t / "acct-old"; (old / "themes").mkdir(parents=True)
(old / "themes" / "orca.json").write_text("orca\n"); (old / "themes" / "own.json").write_text("own\n")
line = a.adopt_themes(old / "themes", d / "themes")
out.append(os.readlink(old / "themes") == str(d / "themes") and (d / "themes" / "own.json").read_text() == "own\n"
           and "1 moved, 1 equal removed" in line)
odd = t / "acct-odd"; (odd / "themes").mkdir(parents=True); (odd / "themes" / "orca.json").write_text("other\n")
lines, _ = a.link_dir({"label": "acct-odd"}, odd, quiet=True)
out.append(any(x.startswith(f"  ⚠ left  {odd / 'themes'}: its orca.json differs") for x in lines)
           and (odd / "themes" / "orca.json").read_text() == "other\n" and not (odd / "themes").is_symlink())
(d / "settings.json").write_text("{}\n")
out.append(a.carry_theme(t / "acct-none") is None and not (t / "acct-none" / "settings.json").exists())
for bad in ("[]", "null", '"x"'):   # a default settings.json that is no object carries nothing, never a traceback
    (d / "settings.json").write_text(bad + "\n")
    out.append(a.carry_theme(bare) is None and a.carry_theme(t / "acct-none", fix=False) is None)
(d / "settings.json").write_text('{"theme": "custom:orca"}\n')
nest = t / "acct-nest"; (nest / "themes" / "sub").mkdir(parents=True)
out.append(a.adopt_themes(nest / "themes", d / "themes").startswith(f"  ⚠ left  {nest / 'themes'}: sub there is not a plain file"))
orca = t / "acct-orca"; (orca / "themes").mkdir(parents=True); (orca / "themes" / "orca.json").write_text("other\n")
(orca / "settings.json").write_text("{}\n")
for n in a.LINKS:
    if n != "themes":
        (orca / n).symlink_to(d / n)
row = {"label": "acct-orca", "provider": "claude", "home": orca, "via": "orca"}
out.append(a.link_problems(row) == [] and a.link_problems({**row, "via": None}) != [])   # Orca wires its own profile
import shutil; shutil.rmtree(d / "themes")   # the shared folder gone: said by check, made again by link_dir
row = {"label": "acct-new", "provider": "claude", "home": new}
out.append(any("which does not exist" in x for x in a.link_problems(row)))
a.link_dir({"label": "acct-new"}, new, quiet=True)
out.append((d / "themes").is_dir() and a.link_problems(row) == [])
shutil.rmtree(d / "themes"); (d / "themes").write_text("x\n")   # a file where the shared folder goes
out.append(any("which is not a folder" in x for x in a.link_problems(row)))
(d / "themes").unlink(); (d / "themes").mkdir()
mid = t / "acct-mid"; (mid / "themes").mkdir(parents=True); (mid / "themes" / "late.json").write_text("mine\n")
real_link = os.link
def racing(src, dst):   # Orca's write lands between the two passes
    Path(dst).write_text("orca-new\n"); real_link(src, dst)
a.os.link = racing
line = a.adopt_themes(mid / "themes", d / "themes")
a.os.link = real_link
out.append("gained a file meanwhile" in line and (d / "themes" / "late.json").read_text() == "orca-new\n"
           and (mid / "themes" / "late.json").read_text() == "mine\n")
print(" ".join("T" if x else "F" for x in out))
PY
mkdir -p "$T/themes"
check "$(python3 "$T/themes.py" "$B/account" "$T/themes" 2>&1)" "T T T T T T T T T T T T T T T T T T T T" \
  "themes/ linked (its target made, again when gone), a real copy folded in or left with its reason, never over a file written meanwhile; Orca rows not judged; the default dir's theme carried only where none is set, mode kept, a non-object read as none"
rm_own "$T/themes" "$T/themes.py"
rm_own "$SH" "$G" "$G-1"
login "$F/.claude.json" u-other x@example.com

echo "tenancy in pick, limits and allowed, and Fable (work-account E2; a deny list until deny-drift)"
PR="$HOME/projects"; mkdir -p "$PR/cv" "$PR/studio"
for r in privy overlay app app2 studio/pipeline; do git init -q "$PR/$r"; git -C "$PR/$r" commit -q --allow-empty -m init; done
git -C "$PR/privy" worktree add -q "$PR/privy/.claude/worktrees/x" -b x 2>/dev/null
mkdir -p "$PR/privy/memory"
python3 - "$ACCOUNTS_FILE.f" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["accounts"][0]["enabled"] = True
json.dump(d, open(p + ".on", "w"))
PY2
DA() { ACCOUNTS_FILE="$ACCOUNTS_FILE.f.on" ACCOUNT_NOW=$WED A "$@"; }
login "$F/.claude.json" u-f f@example.com
rm -f "$F/usage-probe.json" "$P1/usage-probe.json" "$T/probes"; use "$F" "10 10"; use "$P1" "10 10"
for r in overlay app app2 studio/pipeline; do
  check "$(DA pick --repo "$PR/$r" --json) $(field "['account']")" "0 work" "pick --repo $r → work (no tenant's)"
done
check "$(DA pick --repo "$PR/privy" --json) $(field "['account']")" "0 main" "pick --repo privy → main"
has "$T/out" "privy is owner's: it runs on main only (tenants)" "…naming why work was skipped"
check "$(DA pick --repo "$PR/privy/memory" --json) $(field "['account']")" "0 main" "…a folder inside it too"
check "$(DA pick --repo "$PR/privy/.claude/worktrees/x" --json) $(field "['account']")" "0 main" "…a worktree of it (git-common-dir)"
check "$(DA pick --repo "$PR/cv" --json) $(field "['account']")" "0 main" "cv, a folder in no git repo → main (by path)"
check "$(DA pick --repo "$PR" --json) $(field "['account']")" "0 work" "~/projects itself is no repo → allowed (fails open, by design)"
check "$(DA pick --json) $(field "['account']")" "0 work" "no --repo → the walk as before"
# --repo takes a registry key as well as a path (found 2026-10-24: a key read as a path in the cwd matched no refusal)
check "$(DA pick --repo privy --json) $(field "['account']")" "0 main" "pick --repo <key>: the key's tenancy binds, as the path's does"
has "$T/out" "privy is owner's: it runs on main only (tenants)" "…naming why work was skipped"
check "$(cd "$T" && DA pick --repo privy --json) $(field "['account']")" "0 main" "…from any cwd (the key is no path in it)"
check "$(DA pick --repo cv --json) $(field "['account']")" "0 main" "…a key that is a folder in no git repo"
check "$(DA pick --repo studio/pipeline --json) $(field "['account']")" "0 work" "…a nested key, not on the list → work"
check "$(DA pick --repo privy/ --json) $(field "['account']")" "0 main" "…a trailing slash"
check "$(DA pick --repo nosuchrepo --json) $(field "['account']")" "3 None" "an unknown key → refused (exit 3, the callers' stop), never picked as if no rule applied"
has "$T/out" "no repo key or path of that name" "…saying so, in the JSON alone (weekly-run reads stderr merged in)"
check "$(DA pick --repo "" --json)" 3 "an empty --repo → refused"
printf '{"repos": {"ghost": {}}}\n' > "$T/ghost.json"
check "$(CLAUDE_REPOS_JSON="$T/ghost.json" DA pick --repo ghost --json) $(field "['account']")" "0 work" "a key repos.json lists whose clone is absent here → known (allowed, no rule names it)"
check "$(DA limits --all --cached --repo privy --json; field "[0]['eligible']")" "0
False" "limits --repo <key>: work not eligible"
check "$(DA limits --all --cached --repo nosuchrepo --json)" 3 "limits --repo, an unknown key → refused"
# a scope's login (repos.json, knowledge-layers D3): its repos' runs start on that row alone
printf '{"repos": {"app": {}, "app2": {}, "privy": {}},\n "scopes": {"node": {"file": "n.code-workspace", "repos": ["app2"], "confidential": true, "login": "main"},\n  "lab": {"file": "l.code-workspace", "repos": ["app", "privy"]}}}\n' > "$T/scoped.json"
SDA() { CLAUDE_REPOS_JSON="$T/scoped.json" DA "$@"; }
check "$(SDA pick --repo "$PR/app2" --json) $(field "['account']")" "0 main" "pick --repo app2, in a scope whose login is main → main, though work is first and allowed"
has "$T/out" "scope node runs on main" "…naming why work was skipped"
check "$(SDA pick --repo "$PR/app" --json) $(field "['account']")" "0 work" "…a repo in a scope with no login → the walk as before"
check "$(SDA pick --repo "$PR/app2" --json) $(field "['owns']") $(SDA pick --repo "$PR/app" --json) $(field "['owns']")" "0 True 0 False" \
  "…pick's JSON says whether the repo is the row's own (\`owns\`, vendor-fence): the scope's login yes, a walk's row no"
check "$(DA pick --json) $(python3 -c "import json; print('owns' in json.load(open('$T/out')))")" "0 False" \
  "…and without --repo says nothing of it"
check "$(sed 's/"login": "main"/"login": "nobody"/' "$T/scoped.json" > "$T/scoped2.json"; CLAUDE_REPOS_JSON="$T/scoped2.json" DA pick --repo "$PR/app2" --json)" 3 \
  "…a login no enabled row has → exit 3, never another seat"
has "$T/out" "scope node runs on nobody, which is no enabled claude account" "…saying so"
check "$(SDA limits work --cached --repo "$PR/app2" --json; field "[0]['eligible']"; field "[0]['denied']")" "0
False
scope node" "limits --repo app2 on another row: not eligible, and denied (dispatch's --force never crosses it)"
printf '{"repos": {"cv": {}}, "scopes": {"cvs": {"file": "c.code-workspace", "repos": ["cv"], "login": "main"}}}\n' > "$T/scoped4.json"
mkdir -p "$PR/cv/sub"
check "$(CLAUDE_REPOS_JSON="$T/scoped4.json" DA pick --repo "$PR/cv/sub" --json) $(field "['account']")" "0 main" \
  "…a scope member that is a folder in no git repo: its path finds the login"
head -c 50 "$T/scoped.json" > "$T/torn.json"
check "$(CLAUDE_REPOS_JSON="$T/torn.json" DA pick --repo "$PR/app" --json)" 3 "…a registry that does not read: every pick waits (exit 3)"
has "$T/out" "the registry does not read" "…saying so"
check "$(DA limits --all --cached --repo "$PR/privy" --json; field "[0]['eligible']")" "0
False" "limits --repo privy: work not eligible"
check "$(CLAUDE_CONFIG_DIR="$F" DA allowed "$PR/privy")" 1 "allowed: privy under work's dir → exit 1"
has "$T/out" "privy is off work: it is owner's, which runs on main only" "…with the line the guard prints"
check "$(CLAUDE_CONFIG_DIR="$F" DA allowed "$PR/app2")" 0 "allowed: app2 → exit 0"
check "$(CLAUDE_CONFIG_DIR="$F" DA allowed "$PR")" 1 "allowed: ~/projects, which holds privy, is off work (its ~/.claude/CLAUDE.md imports would load there, 2026-10-18)"
has "$T/out" "is off work: it holds privy" "…with the guard's ' is off ' line"
check "$(CLAUDE_CONFIG_DIR="$F" DA allowed "$HOME")" 1 "…and ~ too"
check "$(DA allowed "$PR")" 0 "…while the default dir may start there, as before"
check "$(DA allowed "$PR/privy")" 0 "allowed: the default dir, the owner tenant's login, may open the vault"
UO="$T/unsynced-orca"; mkdir -p "$UO/claude-profiles/p1/home"
UA() { CLAUDE_CONFIG_DIR="$UO/claude-profiles/p1/home" ACCOUNT_ORCA_DATA="$UO" ACCOUNT_ORCA_FILE="$T/no-orca.json" DA "$@"; }
check "$(UA allowed "$PR/privy")" 1 "allowed: an Orca login orca-sync has not recorded is refused privy, no tenant's (ORCA_ROW's list until deny-drift)"
has "$T/out" "privy is off this Orca login, which no row names yet" "…with a line the guard reads (' is off ')"
check "$(UA allowed "$PR/cv")" 1 "…and cv, the other repo the old regatta/orca-deny named: every repo it refused is still refused, by tenancy"
check "$(UA allowed "$PR/app")" 0 "…and allowed in any other repo"
check "$(CLAUDE_CONFIG_DIR="$T/elsewhere" DA allowed "$PR/app")" 0 "allowed: a dir no row names outside Orca's profiles fails open in a repo no tenant holds, as before"
check "$(CLAUDE_CONFIG_DIR="$T/elsewhere" DA allowed "$PR/privy")" 1 "…and is refused a tenant's, being no tenant's (review 2026-10-20)"
mkdir -p "$UO/claude-profiles/p4/home" "$UO/claude-profiles/pi/home"
login "$UO/claude-profiles/p4/home/.claude.json" u-primary p@example.com
login "$UO/claude-profiles/pi/home/.claude.json" u-f f@example.com
UB() { CLAUDE_CONFIG_DIR="$UO/claude-profiles/$1/home" ACCOUNT_ORCA_DATA="$UO" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_LOGINS="$T/no-logins.json" DA "${@:2}"; }
check "$(UB p4 allowed "$PR/privy")" 0 "allowed: an Orca dir signed in as main's own login is main's, so privy is open (orca-sync never records it)"
check "$(UB pi allowed "$PR/privy")" 1 "allowed: an Orca dir signed in as work's login gets work's tenancy"
has "$T/out" "privy is off work: it is owner's" "…named as work's, the label then a colon (the overlay's contact-book hook reads it so)"
mkdir -p "$UO/claude-profiles/pz/home" "$UO/claude-profiles/pu/home"
login "$UO/claude-profiles/pz/home/.claude.json" u-z z@example.com
login "$UO/claude-profiles/pu/home/.claude.json" u-u nobody@example.com
echo '{"logins": {"work": {"email": "Z@example.com"}}}' > "$T/logins-z.json"
check "$(ACCOUNT_LOGINS="$T/logins-z.json" CLAUDE_CONFIG_DIR="$UO/claude-profiles/pz/home" ACCOUNT_ORCA_DATA="$UO" ACCOUNT_ORCA_FILE="$T/no-orca.json" DA allowed "$PR/privy")" 1 \
  "allowed: an Orca dir signed in as an e-mail only the logins file gives a row (work) gets that row's tenancy"
check "$(UB pu allowed "$PR/privy")" 1 "allowed: an Orca dir signed in as an e-mail no row owns is no tenant's"
has "$T/out" "privy is off this Orca login, which no row names yet (\`account orca-sync\` records it): it is owner's" "…said as the login no row names"
echo '{not json' > "$T/logins-bad.json"
check "$(ACCOUNT_LOGINS="$T/logins-bad.json" CLAUDE_CONFIG_DIR="$UO/claude-profiles/p4/home" ACCOUNT_ORCA_DATA="$UO" ACCOUNT_ORCA_FILE="$T/no-orca.json" DA allowed "$PR/privy")" 0 \
  "allowed: an unreadable logins file is no traceback; main's own login still answers"
echo "allowed: the logins file read from its local copy outside claude-host (S4)"
mkdir -p "$T/ldrive"; echo '{"logins": {"work": {"email": "Z@example.com"}}}' > "$T/ldrive/logins.json"; ln -s "$T/ldrive/logins.json" "$T/logins-link.json"
LZ() { ACCOUNT_LOGINS="$T/logins-link.json" CLAUDE_CONFIG_DIR="$UO/claude-profiles/pz/home" ACCOUNT_ORCA_DATA="$UO" ACCOUNT_ORCA_FILE="$T/no-orca.json" DA allowed "$PR/privy"; }
check "$(LZ)" 1 "no copy yet: the link is read once, to seed it (work's tenancy)"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["logins"]["work"]["email"])' "$T/.logins-link.json.last" 2>&1)" "Z@example.com" "…and the copy is written beside the link"
echo '{"logins": {"main": {"email": "Z@example.com"}}}' > "$T/ldrive/logins.json"
check "$(LZ)" 1 "the drive's file changed: outside claude-host the copy answers, the link unopened (still work's)"
check "$(REGATTA_CLAUDE_HOST=1 LZ)" 0 "under claude-host the link is read: main's login now, privy open"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["logins"]))' "$T/.logins-link.json.last")" "['main']" "…and that read refreshes the copy"
check "$(LZ)" 0 "outside claude-host again: the refreshed copy answers"
mem=$(python3 - "$B/account" "$T/mem" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
m = SourceFileLoader("acct_mem", sys.argv[1]).load_module()
base = Path(sys.argv[2]); base.mkdir(parents=True, exist_ok=True)
emp = {"label": "x", "provider": "claude", "routed": {"privy": {"tenant": "owner", "logins": ["y"]}}}   # refused the vault by tenancy
mine = {"label": "y", "provider": "claude"}
work, full = str(m.DEFAULT_DIR / m.WORK_MEMORY), str(m.DEFAULT_DIR / "CLAUDE.md")
z = base / "z"; z.mkdir()   # the work file missing: never a link to nothing
held = Path(work).read_text() if Path(work).exists() else None
if held is not None:
    Path(work).unlink()
miss = m.point_memory(emp, z)
nolink = not (z / "CLAUDE.md").is_symlink()
if held is not None:
    Path(work).write_text(held)
m.DEFAULT_DIR.mkdir(parents=True, exist_ok=True)
for f in (work, full):
    if not Path(f).exists():
        Path(f).write_text("x\n")
out = [str(m.link_target(emp, "CLAUDE.md")) == work, str(m.link_target(mine, "CLAUDE.md")) == full,
       str(m.link_target(emp, "rules")) == str(m.DEFAULT_DIR / "rules")]
a = base / "a"; a.mkdir(); (a / "CLAUDE.md").write_text(m.ORCA_MEMORY_STUB)
m.point_memory(emp, a); out.append(os.readlink(a / "CLAUDE.md") == work)
b = base / "b"; b.mkdir(); (b / "CLAUDE.md").symlink_to(full)
m.point_memory(emp, b); out.append(os.readlink(b / "CLAUDE.md") == work)
c = base / "c"; c.mkdir(); (c / "CLAUDE.md").write_text("mine\n")
line = m.point_memory(emp, c); out.append((c / "CLAUDE.md").read_text() == "mine\n" and "left" in line)
d = base / "d"; d.mkdir(); m.point_memory(mine, d); out.append(os.readlink(d / "CLAUDE.md") == full)
out.append(m.point_memory(mine, d) is None)
out.append("does not exist" in miss and nolink)
e = base / "e"; e.mkdir(); (e / "CLAUDE.md").symlink_to(work)
for n in m.LINKS:
    if n != "CLAUDE.md":
        (e / n).symlink_to(m.DEFAULT_DIR / n)
Path(work).unlink()
out.append(any("does not exist" in x for x in m.link_problems(dict(emp, home=e))))
Path(work).write_text("x\n")
import json
s = base / "s"; s.mkdir(); (s / "settings.json").write_text('{"keep": 1}\n')
line = m.home_memory_excluded(emp, s)
cfg = json.loads((s / "settings.json").read_text())
out.append(bool(line) and cfg.get("keep") == 1 and cfg.get("claudeMdExcludes") == [full])
out.append(m.home_memory_excluded(emp, s) is None)
n = base / "n"; n.mkdir(); (n / "settings.json").write_text("{}\n")
out.append(m.home_memory_excluded(mine, n) is None and json.loads((n / "settings.json").read_text()) == {})
l = base / "l"; l.mkdir(); (l / "settings.json").symlink_to(n / "settings.json")
out.append("left" in (m.home_memory_excluded(emp, l) or "") and json.loads((n / "settings.json").read_text()) == {})
(e / "settings.json").write_text("{}\n")
out.append(any("claudeMdExcludes" in x for x in m.link_problems(dict(emp, home=e))))
print(" ".join("T" if x else "F" for x in out))
PY
)
check "$mem" "T T T T T T T T T T T T T T T" \
  "an employer row's CLAUDE.md links the work file (others keep the full one); Orca's stub and an older link are re-pointed, a file someone wrote is left and named, a second run does nothing (2026-10-18)"
echo "account work-skills — an employer login's own skills folder (the vault's skills never reach it)"
WK="$P1/skills-work"; SK="$P1/skills"
sk_ls() { LC_ALL=C ls -A "$WK" 2>/dev/null | tr '\n' ' '; }
sk_state() { (cd "$WK" && for x in * .[!.]*; do [ -L "$x" ] && printf '%s>%s ' "$x" "$(readlink "$x")"; done); readlink "$F/skills"; readlink "$S1/skills"; }
mkdir -p "$T/mod/open" "$PR/privy/skills/diary" "$SK/synced/b-1" "$SK/half" "$SK/.trash/old"
: > "$T/mod/open/SKILL.md"; : > "$PR/privy/skills/diary/SKILL.md"
ln -s "$T/mod/open" "$SK/open"; ln -s "$PR/privy/skills/diary" "$SK/diary"; ln -s "$T/mod/none" "$SK/dangling"
ln -s "$PR/privy/skills/diary/SKILL.md" "$SK/half/SKILL.md"   # a plain folder whose body is the vault's
rm -f "$SK/skills" "$F/skills"; ln -s "$SK" "$F/skills"
check "$(DA work-skills --check)" 1 "--check: an employer row on the shared folder → owed, exit 1"
has "$T/out" "⚠ owed  $F/skills: links $SK, not $WK" "…naming the row's link"
hasnt "$T/out" "diary" "…and never a kept-out skill's name"
check "$([ -e "$WK" ] && echo made || echo none) $(readlink "$F/skills")" "none $SK" "…and writes nothing"
DA check > /dev/null
has "$T/out" "skills → $SK, not $WK" "account check names an employer row still on the shared folder"
check "$(DA work-skills)" 0 "work-skills: filled, the row re-pointed"
check "$(sk_ls)" "finish open synced " "…one link per shared skill, synced/ included; the vault's, one whose SKILL.md is the vault's, a dangling one and a dot name left out"
check "$([ -f "$SK/diary/SKILL.md" ] && echo shared) $([ -f "$SK/finish/SKILL.md" ] && [ -f "$F/skills/finish/SKILL.md" ] && echo finish) $([ -d "$F/skills/synced/b-1" ] && echo synced)" \
  "shared finish synced" "…the vault's skill stays in skills/, /finish is in both"
check "$(readlink "$F/skills") $(readlink "$S1/skills")" "$WK $SK" "…the employer row links its own folder, another row the shared one"
was=$(sk_state)
check "$(DA work-skills)" 0 "a second run"
check "$(sk_state)" "$was" "…changes nothing"
check "$(grep -c . "$T/out")" 1 "…and prints its count alone"
check "$(DA work-skills --check)" 0 "…and --check finds nothing owed"
mkdir -p "$T/mod/late" "$WK/mine"; : > "$WK/note.md"; ln -s "$T/mod/open" "$WK/hand"; rm -f "$SK/open"; ln -s "$T/mod/late" "$SK/late"
check "$(DA work-skills --check)" 1 "a new shared skill and one that went: owed under --check"
has "$T/out" "$WK/open: still linked, though the shared folder has it no more" "…the one that went named"
has "$T/out" "not linked yet: late" "…and the new one"
check "$(sk_ls)" "finish hand mine note.md open synced " "…and removes and makes nothing"
check "$(DA work-skills)" 0 "…a run settles both"
check "$(sk_ls)" "finish hand late mine note.md synced " "…the dangling link removed, the new one made; a folder, a file and a link nobody of ours made stay"
has "$T/out" "⚠ left  $WK/mine: not a link of ours" "…each said"
has "$T/out" "⚠ left  $WK/hand: not a link of ours" "…the hand-made link too"
rm -f "$SK/late"; ln -s "$PR/privy/skills/diary" "$SK/late"   # a shared name that became the vault's
check "$(DA work-skills)" 0 "a shared skill that moved into the vault"
check "$([ -L "$WK/late" ] && echo there || echo gone)" gone "…leaves the employer's folder at the next run"
ln -s "$PR/privy/skills/diary" "$WK/own-diary"
DA check > /dev/null
has "$T/out" "skills-work holds the vault's own-diary" "account check names a vault skill found in the employer's folder"
check "$(DA work-skills)" 1 "…which work-skills leaves, said as owed: no link of ours"
has "$T/out" "⚠ fail  $WK/own-diary: not a link of ours, and it is the vault's" "…with what to do"
rm -f "$WK/own-diary" "$WK/hand" "$WK/note.md" "$SK/late"; rm_own "$WK/mine"
# the row's own link: missing → made, another link → left, a real folder of synced/ alone → adopted by add's step
rm -f "$F/skills"; ln -s "$T/mod" "$F/skills"
check "$(DA work-skills) $(readlink "$F/skills")" "1 $T/mod" "a link of someone else's on the row → left, exit 1"
has "$T/out" "⚠ left  $F/skills: not a link of ours" "…and said"
rm -f "$F/skills"
check "$(DA work-skills) $(readlink "$F/skills")" "0 $WK" "a missing one → made"
if [ "$(id -u)" != 0 ]; then   # root reads past the mode
  mkdir -p "$T/mod/shut"; ln -s "$T/mod/shut" "$SK/shut"; chmod 000 "$T/mod/shut"
  check "$(DA work-skills) $([ -L "$WK/shut" ] && echo there || echo out)" "0 out" "a shared skill this login cannot read stays out"
  rm -f "$SK/shut"; mv "$SK/finish" "$T/fin"; ln -s "$T/mod/shut" "$SK/finish"; rm -f "$F/skills"; ln -s "$SK" "$F/skills"
  check "$(DA work-skills) $(readlink "$F/skills")" "1 $WK" "a /finish this login may not read → owed, the row moved all the same: the vault's skills load in the shared folder"
  has "$T/out" "no /finish in it" "…and said, no traceback"
  check "$([ -e "$F/skills/diary" ] && echo loads || echo out)" out "…the vault's skill out of its reach"
  check "$(DA check > /dev/null; grep -c Traceback "$T/out")" 0 "account check says its rows all the same"
  rm -f "$SK/finish"; mv "$T/fin" "$SK/finish"; DA work-skills > /dev/null
  chmod 755 "$T/mod/shut"
fi
ln -s "$SK" "$SK/loop"; ln -s "$PR" "$SK/above"   # each would hand the vault's skills on, one level down
check "$(DA work-skills) $(sk_ls)" "0 finish synced " "a link to the shared folder itself, or to a folder that holds the vault, stays out"
rm -f "$SK/loop" "$SK/above"
ln -sfn "$WK" "$S1/skills"
check "$(DA work-skills) $(readlink "$S1/skills")" "0 $SK" "a row that is no employer's, still on the employer's folder → back on the shared one"
ln -sfn "$WK" "$S1/skills"; mv "$WK" "$T/wk-away"; echo x > "$WK"
check "$(DA work-skills) $(readlink "$S1/skills")" "1 $SK" "…even where that folder cannot be filled"
rm -f "$WK"; mv "$T/wk-away" "$WK"
# a yard node: link-logins fills the shared folder alone, so an employer row stays there, or goes back
mkdir -p "$(cfg_own wharf-runs/node)"; echo work > "$(cfg_own wharf-runs/node/logins)"
check "$(ACCOUNT_PLATFORM=linux DA work-skills) $(readlink "$F/skills")" "0 $SK" "on a yard node the employer row links the shared folder"
check "$(ACCOUNT_PLATFORM=linux DA work-skills)" 0 "…and nothing is owed there"
has "$T/out" "nothing to do" "…as it says"
rm -f "$F/skills"; mkdir "$F/skills"; ACCOUNT_PLATFORM=linux DA pick --for finish --json > /dev/null
has "$T/out" "yard-link.service" "…and pick's reason names the node's own timer"
rmdir "$F/skills"; ln -s "$SK" "$F/skills"
check "$(ACCOUNT_PLATFORM=darwin DA work-skills) $(readlink "$F/skills")" "0 $WK" "a Mac holding its node's copy of that file is no node"
rm_own "$(cfg_own wharf-runs/node)"
# /finish away for a moment, or the whole shared folder: said and owed, and never read as every skill gone
mv "$SK/finish" "$T/fin"; ln -s "$T/mod/none" "$SK/finish"
check "$(DA work-skills) $([ -L "$WK/finish" ] && echo there || echo gone)" "1 gone" "a /finish that does not read → owed, exit 1"
has "$T/out" "no /finish in it" "…and said"
rm -f "$F/skills"; ln -s "$SK" "$F/skills"
check "$(DA work-skills) $(readlink "$F/skills")" "1 $WK" "…and a row still on the shared folder is moved, since that one's /finish does not read either"
rm -f "$SK/finish" "$F/skills"; ln -s "$PR/privy/skills/diary" "$SK/finish"; ln -s "$SK" "$F/skills"
check "$(DA work-skills) $(readlink "$F/skills")" "1 $WK" "a /finish that is the vault's holds no row on the shared folder either"
rm -f "$SK/finish"; mv "$T/fin" "$SK/finish"
DA check > /dev/null
has "$T/out" "skills-work has no /finish" "account check says so once the shared one is back"
DA pick --for finish --json > /dev/null
has "$T/out" "work-skills fills an employer login's skills" "…and pick's reason names the verb, never the shared folder"
DA work-skills > /dev/null; was=$(sk_ls); mv "$SK" "$T/sk-away"
check "$(DA work-skills) $(sk_ls)" "1 $was" "the shared folder away → owed, nothing removed"
has "$T/out" "is not there — nothing removed" "…and said"
mv "$T/sk-away" "$SK"
# the employer's login held by Orca too, in a dir no row names; and one signed in as nobody the registry knows
WO="$T/ws-orca"; mkdir -p "$WO/claude-profiles/p1/dir" "$WO/claude-profiles/p2/dir" "$WO/claude-profiles/p3/dir"
login "$WO/claude-profiles/p1/dir/.claude.json" u-f f@example.com; login "$WO/claude-profiles/p2/dir/.claude.json" u-n nobody@example.com
login "$WO/claude-profiles/p3/dir/.claude.json" u-primary p@example.com
for p in p1 p2 p3; do ln -s "$SK" "$WO/claude-profiles/$p/dir/skills"; done
mkdir -p "$WO/claude-profiles/p4/dir/skills/own" "$WO/claude-profiles/p5/dir"
login "$WO/claude-profiles/p4/dir/.claude.json" u-n nobody@example.com; login "$WO/claude-profiles/p5/dir/.claude.json" u-n nobody@example.com
WD() { ACCOUNT_ORCA_DATA="$WO" ACCOUNT_LOGINS="$T/no-logins.json" DA "$@"; }
check "$(WD work-skills --check)" 1 "--check: an Orca dir holding the employer's login is owed too"
has "$T/out" "⚠ owed  $WO/claude-profiles/p1/dir/skills" "…named"
check "$(WD work-skills) $(for p in p1 p2 p3; do basename "$(readlink "$WO/claude-profiles/$p/dir/skills")"; done | tr '\n' ' ')" "1 skills-work skills-work skills " \
  "work-skills re-points it, and one no row's login is; the primary's own Orca dir keeps the shared folder"
has "$T/out" "⚠ left  $WO/claude-profiles/p4/dir/skills" "…a real folder there is named and owed (Orca links personal skills into one)"
check "$(readlink "$WO/claude-profiles/p5/dir/skills")" "$WK" "…and a missing one made, before Orca links the shared folder"
rm_own "$WO"
printf '%s\n' '{"accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}]}' > "$T/one.json"
rm_own "$WK"
check "$(ACCOUNTS_FILE="$T/one.json" A work-skills --check) $(ACCOUNTS_FILE="$T/one.json" A work-skills) $([ -e "$WK" ] && echo made || echo none)" "0 0 none" "no employer login here → nothing to do, no folder made"
rm -f "$T/one.json"; DA work-skills > /dev/null
cp -a "$F" "$T/f-was"; cp -a "$S1" "$T/s1-was"; cp "$HOME/.claude.json" "$T/home-was.json"   # setup writes keys and trust too
for v in add setup; do   # both wire the row: the folder filled again, an older link re-pointed
  rm -f "$F/skills" "$WK/finish"; ln -s "$SK" "$F/skills"
  if [ "$v" = add ]; then DA add work --no-login > /dev/null; else DA setup --no-record > /dev/null; fi
  check "$(readlink "$F/skills") $([ -f "$WK/finish/SKILL.md" ] && echo filled)" "$WK filled" "account $v: the employer row re-pointed, its folder filled"
done
rm_own "$F" "$S1"; mv "$T/f-was" "$F"; mv "$T/s1-was" "$S1"; mv "$T/home-was.json" "$HOME/.claude.json"
cat > "$T/work-skills.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest.mock import patch
sys.dont_write_bytecode = True
loader = SourceFileLoader("acct_ws", sys.argv[1])
m = module_from_spec(spec_from_loader(loader.name, loader)); loader.exec_module(m)
t = Path(sys.argv[2]); d = t / "dflt"; m.DEFAULT_DIR = d; out = []
emp = {"label": "x", "provider": "claude", "routed": {"privy": {"tenant": "owner", "logins": ["y"]}}}
mine = {"label": "y", "provider": "claude"}
src, work = d / "skills", d / m.WORK_SKILLS
(src / "finish").mkdir(parents=True); (src / "finish" / "SKILL.md").write_text("x\n")
out.append(m.link_target(emp, "skills") == work and m.link_target(mine, "skills") == src)
def home(n, to=None):
    h = t / n; h.mkdir()
    if to:
        (h / "skills").symlink_to(to)
    return h
# no shared synced/ yet: made and linked first, so the login's own first run fills the shared one
out.append(m.fill_work_skills(fix=False)[1] and not (src / "synced").exists())
m.fill_work_skills(); (work / "synced" / "b-0").mkdir()
out.append((src / "synced" / "b-0").is_dir() and m.fill_work_skills()[:3] == ([], False, True))
# the folder is full before the link moves: at the rename, /finish is already there
a, seen, real = home("a", src), [], os.replace
def spy(x, y):
    seen.append((work / "finish" / "SKILL.md").is_file() and (a / "skills" / "finish" / "SKILL.md").is_file()); real(x, y)
with patch.object(m.os, "replace", spy):
    m.wire_skills(emp, a)
out.append(seen == [True] and os.readlink(a / "skills") == str(work))
out.append(m.wire_skills(emp, a) == ([], False))
# another run takes a stale link away between the list and the read: no traceback, and no word of a foreign one
(work / "went").symlink_to(src / "went"); rl = os.readlink
def gone_first(p, *k):
    if str(p) == str(work / "went") and os.path.lexists(p):
        os.unlink(p)
    return rl(p, *k)
with patch.object(m.os, "readlink", gone_first):
    out.append(m.fill_work_skills()[:3] == ([], False, True))
# a shared name that becomes the vault's between the judging and the link: never left linked
(src / "memo").mkdir(); (src / "memo" / "SKILL.md").write_text("x\n"); vault = t / "projects" / m.VAULT
(vault / "s").mkdir(parents=True); (vault / "s" / "SKILL.md").write_text("x\n"); mk = Path.symlink_to
def turned(self, to, *k):
    if self == work / "memo":
        os.rename(src / "memo", t / "memo-was"); mk(src / "memo", vault / "s")
    return mk(self, to, *k)
with patch.object(m, "projects_dir", lambda: t / "projects"):
    with patch.object(m.Path, "symlink_to", turned):
        m.fill_work_skills()
    out.append(not os.path.lexists(work / "memo") and m.fill_work_skills()[1] is False)
(src / "memo").unlink()
out.append(m.wire_skills(mine, a)[1] is False and os.readlink(a / "skills") == str(src))   # no employer's any more: back
# a login's own skills/ of synced/ alone: its buckets join the shared synced/, never a real folder in skills-work/
b = home("b"); (b / "skills" / "synced" / "b-9").mkdir(parents=True)
lines, owed = m.wire_skills(emp, b)
out.append(not owed and os.readlink(b / "skills") == str(work) and (src / "synced" / "b-9").is_dir()
           and os.readlink(work / "synced") == str(src / "synced") and (b / "skills" / "synced" / "b-9").is_dir())
# a real folder holding more is left
c = home("c"); (c / "skills" / "own").mkdir(parents=True)
lines, owed = m.wire_skills(emp, c)
out.append(not owed and "⚠ left" in lines[-1] and (c / "skills" / "own").is_dir() and not (c / "skills").is_symlink())
# the folder cannot be filled: the old link stands
e = home("e", src); keep = d / "kept"; os.rename(work, keep); work.symlink_to(src)
lines, owed = m.wire_skills(emp, e)
out.append(owed and os.readlink(e / "skills") == str(src) and "not a folder of its own" in lines[0] and "left as it is" in lines[-1])
out.append(any("not a folder of its own" in x for x in m.link_problems(dict(emp, home=a))) is False)
(a / "skills").unlink(); (a / "skills").symlink_to(work)
out.append(any("not a folder of its own" in x for x in m.link_problems(dict(emp, home=a))))
work.unlink(); os.rename(keep, work)
# somebody's own folder in /finish's place: the row keeps the shared one
(work / "finish").unlink(); (work / "finish").mkdir()
lines, owed = m.wire_skills(emp, e)
out.append(owed and "has no /finish" in lines[-1] and os.readlink(e / "skills") == str(src))
# …unless the shared one does not read either: nothing to lose there, and the vault's skills load from it
os.rename(src / "finish" / "SKILL.md", src / "finish" / "was")
lines, owed = m.wire_skills(emp, e)
out.append(owed and os.readlink(e / "skills") == str(work)); os.rename(src / "finish" / "was", src / "finish" / "SKILL.md")
(e / "skills").unlink(); (e / "skills").symlink_to(src)
# …and a dir with no link has no /finish to lose: linked, or Orca would link the shared folder there
h, i = home("h"), home("i")
out.append(m.wire_skills(emp, h)[1] and os.readlink(h / "skills") == str(work)
           and m.orca_skills(emp, i)[1] and os.readlink(i / "skills") == str(work))
(work / "finish").rmdir()
# an Orca profile: a link re-pointed, a missing one made, a real folder left and owed, another row's untouched
out.append(m.orca_skills(emp, e) [1] is False and os.readlink(e / "skills") == str(work))
f = home("f"); g = home("g", src)
out.append(m.orca_skills(emp, f)[1] is False and os.readlink(f / "skills") == str(work)
           and m.orca_skills(mine, g) == ([], False) and os.readlink(g / "skills") == str(src))
(f / "skills").unlink(); (f / "skills" / "own").mkdir(parents=True)
lines, owed = m.orca_skills(emp, f)
out.append(owed and "⚠ left" in lines[0] and (f / "skills" / "own").is_dir())
def gone(rel):
    raise ImportError(rel + " missing")
with patch.object(m, "VAULT", ""), patch.object(m, "overlay_key_missing", gone):   # an installed overlay without the key
    out.append(m.cmd_work_skills({"accounts": []}) == 1)
print(" ".join("T" if x else "F" for x in out))
PY
mkdir -p "$T/ws"
check "$(python3 "$T/work-skills.py" "$B/account" "$T/ws" 2>/dev/null)" "T T T T T T T T T T T T T T T T T T T T" \
  "an employer row's folder is full before its link moves, once, a shared synced/ made with it; a row no employer's any more goes back; synced/ buckets are adopted into the shared folder; a real folder, an unfilled folder and a /finish only the shared folder has leave the link; Orca's own links are re-pointed only; a missing vault key beside an overlay is refused"
printf '' > "$(cfg_own lighthouse/vault)"
check "$(DA work-skills)" 0 "no vault named → no login is an employer's, nothing done"
has "$T/out" "nothing to do" "…and said"
echo privy > "$(cfg_own lighthouse/vault)"
rm_own "$T/ws" "$T/work-skills.py" "$WK" "$T/mod" "$PR/privy/skills" "$SK/synced" "$SK/half" "$SK/.trash"; rm -f "$SK/diary" "$SK/dangling"
DA work-skills > /dev/null   # the doctor cases below read a row wired as it should be
rm -f "$F/usage-probe.json"; touch "$F/stub-fable"
check "$(DA limits work)" 0 "limits work"
has "$T/out" "fable: yes, its week 37%" "…a weekly window scoped to Fable → fable: yes, with its week"
check "$(DA limits work --cached --json; field "[0]['limits']['fable_week']")" "0
37" "…--json carries fable_week for the widget"
check "$(DA limits work --cached --json; field "[0]['limits']['fable_week_resets']")" "0
1791662400.0" "…and when that week resets (2026-10-10 20:00 UTC)"
# A reading cached before fable_week existed: plain "yes", never a week it does not have. Unstamped, as every
# reading before cooldown-account: work is no Orca row, so it is still read.
echo '{"at": 1, "limits": {"plan": "pro", "locked": [], "fable": true, "five_hour": 1, "five_hour_resets": 1791504000, "seven_day": 2, "seven_day_resets": 1791662400}}' > "$F/usage-probe.json"
check "$(DA limits work --cached)" 0 "limits work from an older cache"
check "$(grep -o 'fable: [^;]*' "$T/out" | head -1)" "fable: yes" "…→ fable: yes, with no week"
# A reading cached before Fable's week reset: it rolls to 0 % like the 5-hour and the week (review 2026-10-10).
echo '{"at": 1, "limits": {"plan": "max", "locked": [], "fable": true, "five_hour": 1, "five_hour_resets": 1791504000, "seven_day": 2, "seven_day_resets": 1791662400, "fable_week": 37, "fable_week_resets": 2}}' > "$F/usage-probe.json"
check "$(DA limits work --cached)" 0 "limits work from a cache older than Fable's reset"
has "$T/out" "fable: yes, its week 0%" "…→ Fable's week read as rolled over, not the stale 37%"
rm -f "$F/usage-probe.json" "$F/stub-fable"; touch "$F/stub-nofable"
check "$(DA limits work)" 0 "limits work without a Fable row"
has "$T/out" "fable: no" "…→ fable: no"
rm -f "$F/usage-probe.json" "$F/stub-nofable"
check "$(DA limits work)" 0 "limits work with no limits[] at all"
has "$T/out" "fable: unknown" "…→ fable: unknown, never a guess"

echo "doctor — both Macs against the logins file, a fix per problem (work-account E3)"
export ACCOUNT_VSCODE_USER="$T/vsc"; mkdir -p "$T/vsc/globalStorage" "$T/vsc/profiles/p1"
echo '{"userDataProfiles": [], "profileAssociations": {"workspaces": {}}}' > "$T/vsc/globalStorage/storage.json"
IH="$T/ihome"; mkdir -p "$IH/.claude" "$IH/projects/overlay"; ln -sfn "$B" "$IH/projects/overlay/bin"; ln -sfn "$B/../hooks" "$IH/projects/overlay/hooks"
login "$IH/.claude.json" u-primary p@example.com; echo p@example.com > "$IH/.claude/stub-login"; echo "10 10" > "$IH/.claude/stub-usage"; touch "$IH/.claude/stub-fable"
cat > "$T/ssh-peer" <<SH
#!/bin/sh
exec env -u ACCOUNT_VSCODE_USER HOME="$IH" ACCOUNT_HOST=server sh -c "\$1"
SH
chmod +x "$T/ssh-peer"
cat > "$ACCOUNT_LOGINS.d" <<'J'
{"logins": {"main": {"email": "p@example.com", "plan": "max", "macs": ["laptop", "server"]},
            "work": {"email": "f@example.com", "plan": "max", "macs": ["laptop", "server"]},
            "spare": {"email": "t@example.com", "macs": [], "note": "parked"}}}
J
DR() { ACCOUNTS_FILE="$ACCOUNTS_FILE.f.on" ACCOUNT_LOGINS="$ACCOUNT_LOGINS.d" ACCOUNT_HOST=laptop ACCOUNT_SSH="$T/ssh-peer" ACCOUNT_NOW=$WED A doctor "$@"; }
rm -f "$F/usage-probe.json" "$P1/usage-probe.json"; use "$F" "10 10"; use "$P1" "10 10"; touch "$P1/stub-fable" "$F/stub-nofable"
echo f@example.com > "$F/stub-login"; echo p@example.com > "$P1/stub-login"; echo '{}' > "$F/settings.json"
echo "{\"at\": $WED, \"window\": \"seven_day\", \"resets_at\": $(python3 -c "print($WED + 432000)"), \"account\": \"u-other\"}" > "$F/exhaustion.jsonl"
check "$(DR)" 1 "doctor: problems on both Macs → exit 1"
has "$T/out" "work: exhaustion log $F/exhaustion.jsonl holds 1 record in force of u-other (not this login's u-f; not counted)" "doctor names a log holding another login's records (cooldown-account)"
rm -f "$F/exhaustion.jsonl"
# the cases below run doctor again: the first run's output and work's cache are kept for the block's later lines
cp "$T/out" "$T/out.dr"; cp "$F/usage-probe.json" "$T/f-probe.json"
fcache() { echo "{\"at\": $WED, \"limits\": {\"plan\": \"max\", \"locked\": [], \"kinds\": [], \"five_hour\": 10, \"seven_day\": 10}, \"account\": \"u-other\"}" > "$F/usage-probe.json"; }
fcache; mv "$F/stub-usage" "$F/stub-usage.off"; DR > /dev/null; mv "$F/stub-usage.off" "$F/stub-usage"
has "$T/out" "work: usage cache $F/usage-probe.json holds u-other's reading (not this login's u-f; not used — the next probe replaces it)" \
  "doctor names a usage cache of another login's reading, where its live call failed (cooldown-account D1)"
has "$T/out" "work: no answer to a live call" "…and that reading is never taken for the call's answer"
fcache; DR > /dev/null
hasnt "$T/out" "usage cache" "…where the live call answers, it replaced the reading: no such line"
cp "$T/out.dr" "$T/out"; cp "$T/f-probe.json" "$F/usage-probe.json"; rm -f "$T/out.dr" "$T/f-probe.json"; unset -f fcache
has "$T/out" "laptop:" "…the laptop's block"
has "$T/out" "server:" "…and the peer's, reached over ssh"
has "$T/out" "work: guard: missing (hooks/account_guard.py, E4)" "the guard not wired in work's dir"
has "$T/out" "CLAUDE_CONFIG_DIR=$F " "…its fix names the dir"
has "$T/out" "bootstrap.sh --hooks" "…and bootstrap.sh --hooks"
has "$T/out" "work: worktree hook: missing (hooks/worktree_allow.py), EnterWorktree can ask" "the worktree hook not wired (the owner, 2026-10-06: never ask)"
has "$T/out" "work: trust: 0/" "an untrusted dir"
has "$T/out" "trust-projects" "…with trust-projects as the fix"
has "$T/out" "work: fable: no — not safe for main sessions" "fable: no on an enabled row"
has "$T/out" "\"enabled\": false on work" "…the fix: disable it"
has "$T/out" "work: no VS Code profile work" "no work profile (D2-C)"
has "$T/out" "account vscode work" "…the verb that makes it, not a click"
has "$T/out" "work: $IH/.claude-work missing" "the peer lacks a dir the file lists for it"
has "$T/out" "$B/account setup --host server" "…its fix: the laptop's setup --host (PATH and the ssh -t login lines)"
has "$T/out" "spare: $S1 exists but the logins file lists spare for no Mac (parked)" "a parked dir is informational"
# one fix at a time, each verified by the doctor
CLAUDE_CONFIG_DIR="$F" "$B/trust-projects" --no-external-imports > /dev/null 2>&1
printf '{"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python3 \\"x/hooks/account_guard.py\\""}]}]}}' > "$F/settings.json"
python3 -c "import json,sys,os; p=sys.argv[1]; c=json.load(open(p)) if os.path.exists(p) else {}; c['claudeMdExcludes']=[sys.argv[2]]; json.dump(c, open(p,'w'))" "$F/settings.json" "$P1/CLAUDE.md"   # what account add / orca-sync write for an employer dir
# the worktree hook in every Claude dir the doctor reads, the peer's included (merged, nothing else touched)
for d in "$F" "$P1" "$IH/.claude"; do python3 - "$d/settings.json" <<'PY2'
import json, os, sys
p = sys.argv[1]
d = json.load(open(p)) if os.path.exists(p) else {}
d.setdefault("hooks", {})["PermissionRequest"] = [{"matcher": "EnterWorktree|ExitWorktree",
    "hooks": [{"type": "command", "command": "python3 \"x/hooks/worktree_allow.py\""}]}]
json.dump(d, open(p, "w"))
PY2
done
rm -f "$F/stub-nofable" "$F/usage-probe.json"; touch "$F/stub-fable"
python3 - "$T/vsc" "$F" <<'PY2'
import json, sys
v, f = sys.argv[1], sys.argv[2]
json.dump({"userDataProfiles": [{"location": "p1", "name": "work"}], "profileAssociations": {"workspaces": {}}}, open(v + "/globalStorage/storage.json", "w"))
json.dump({"claudeCode.environmentVariables": [{"name": "CLAUDE_CONFIG_DIR", "value": f}]}, open(v + "/profiles/p1/settings.json", "w"))
PY2
python3 - "$ACCOUNT_LOGINS.d" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["logins"]["work"]["macs"] = ["laptop"]; json.dump(d, open(p, "w"))
PY2
check "$(DR)" 0 "every fix applied → exit 0"
has "$T/out" "every row ok" "…and says so"
has "$T/out" "ok  work: f@example.com (max); guard wired" "…work with its login and guard"
has "$T/out" "ok  work: VS Code profile work runs its panel on $F" "…the profile carries the entry"
has "$T/out" "ok  main: p@example.com (max)" "…the peer's primary"
echo '{"folders": [{"path": "overlay"}, {"path": "privy"},]}' > "$HOME/projects/atlas.code-workspace"
python3 - "$T/vsc" "$HOME/projects/atlas.code-workspace" <<'PY2'
import json, sys, pathlib
v, ws = sys.argv[1], sys.argv[2]
d = json.load(open(v + "/globalStorage/storage.json"))
d["profileAssociations"]["workspaces"][pathlib.Path(ws).resolve().as_uri()] = "p1"
json.dump(d, open(v + "/globalStorage/storage.json", "w"))
PY2
check "$(DR --local)" 1 "a workspace with privy opened with the work profile → a problem"
has "$T/out" "atlas.code-workspace opens on VS Code profile work, which is refused owner's repos" "…naming the workspace and the profile (tenant_ties since deny-drift)"
has "$T/out" "switch its window to the Default profile" "…and the way out"
rm "$HOME/projects/atlas.code-workspace"
login "$F/.claude.json" u-x x@example.com
check "$(DR --local)" 1 "a dir signed in as another account than the file says"
has "$T/out" "work: signed in as x@example.com, the logins file says f@example.com" "…naming both"
has "$T/out" "CLAUDE_CONFIG_DIR=$F claude auth login" "…with the login line"
login "$F/.claude.json" u-f f@example.com; CLAUDE_CONFIG_DIR="$F" "$B/trust-projects" --no-external-imports > /dev/null 2>&1  # the helper rewrote the file, trust with it
login "$S1/.claude.json" u-f f@example.com
check "$(DR --local)" 1 "a parked dir signed in to work's seat → a problem (review 2026-10-06)"
has "$T/out" "a second way into work's seat that its tenancy does not cover (cv, privy)" "…naming the seat and what it would bypass"
has "$T/out" "CLAUDE_CONFIG_DIR=$S1 claude auth logout" "…with the logout line"
login "$S1/.claude.json" u-primary p@example.com
mkdir -p "$HOME/.claude-stray"; touch "$F/remote-settings.json"
check "$(DR --local)" 0 "informational findings never fail the doctor"
has "$T/out" "$HOME/.claude-stray is in no registry row" "…a stray ~/.claude-* dir"
has "$T/out" "$F/remote-settings.json exists — managed settings reached this dir" "…a remote-settings file (P5)"
rm -f "$F/remote-settings.json"
python3 -c "import json;json.dump({'claudeAiOauth': {'accessToken': 'SECRET', 'expiresAt': int(($WED + 3600) * 1000)}}, open('$IH/.claude/.credentials.json', 'w'))"
check "$(DR)" 0 "the peer's credentials file: read for its expiry"
has "$T/out" "main: access token expires" "…the expiry said"
check "$(grep -c SECRET "$T/out")" 0 "…the token never printed"
# the always-on Mac's primary: .claude.json and auth status both said signed in over a dead token (TODO, 2026-10-18)
mv "$IH/.claude/stub-usage" "$IH/.claude/stub-usage.off"; rm -f "$IH/.claude/usage-probe.json"
check "$(DR)" 1 "the peer's login answers no live call → a problem, though auth status says logged in"
has "$T/out" "main: no answer to a live call (get_usage, two tries)" "…naming the live call"
has "$T/out" "ssh -t server-claude" "…with the peer's login line"
mv "$IH/.claude/stub-usage.off" "$IH/.claude/stub-usage"; touch "$IH/.claude/stub-nologin"; rm -f "$IH/.claude/usage-probe.json"
check "$(DR)" 1 "…and a \"success\" answer with no plan and no window is no live answer either"
has "$T/out" "main: no answer to a live call" "…named the same way"
rm -f "$IH/.claude/stub-nologin" "$IH/.claude/usage-probe.json"; mv "$IH/.claude/stub-login" "$IH/.claude/stub-login.off"
check "$(DR)" 1 "auth status says logged out while .claude.json keeps the e-mail → a problem"
has "$T/out" "main: p@example.com in $IH/.claude.json, but \`claude auth status\` says logged out" "…naming both readings"
mv "$IH/.claude/stub-login.off" "$IH/.claude/stub-login"
check "$(DR)" 0 "…both restored → clean again"
mv "$IH/.claude/.credentials.json" "$T/creds.off"; touch "$IH/.claude/stub-nologin"; rm -f "$IH/.claude/usage-probe.json"
mv "$IH/.claude/stub-login" "$IH/.claude/stub-login.off"
touch "$T_KEYCHAIN-locked"   # the keychain over ssh: the login guard cannot tell, so it skips the store (never "empty")
check "$(DR)" 0 "the peer's login in its keychain (no .credentials.json): ssh cannot read it, so no false alarm"
has "$T/out" "main: its login is in the keychain, which ssh cannot read" "…said, not judged"
check "$(grep -c 'says logged out' "$T/out")" 0 "…auth status's logged-out reading not judged either"
check "$(if test -f "$IH/.claude/usage-probe.json"; then echo 0; else echo 1; fi)" 1 "…and no probe, so no null answer cached for the hooks"
# the fix line for a failed peer leg runs `doctor --local` over ssh with no --peer: SSH_CONNECTION says it
printf '#!/bin/sh\nexec env -u ACCOUNT_VSCODE_USER HOME="%s" ACCOUNT_HOST=server SSH_CONNECTION="10.0.0.1 1 10.0.0.2 22" sh -c "$(echo "$1" | sed "s/ --peer [^ ]*//")"\n' "$IH" > "$T/ssh-nopeer"; chmod +x "$T/ssh-nopeer"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.f.on" ACCOUNT_LOGINS="$ACCOUNT_LOGINS.d" ACCOUNT_HOST=laptop ACCOUNT_SSH="$T/ssh-nopeer" ACCOUNT_NOW=$WED A doctor)" 0 "…and the same over ssh without --peer"
has "$T/out" "main: its login is in the keychain, which ssh cannot read" "…said the same way"
mv "$IH/.claude/stub-login.off" "$IH/.claude/stub-login"; rm -f "$T_KEYCHAIN-locked"
mv "$T/creds.off" "$IH/.claude/.credentials.json"; rm -f "$IH/.claude/stub-nologin" "$IH/.claude/usage-probe.json"
check "$(DR --local --json; python3 -c "import json;print(len([x for x in json.load(open('$T/out')) if x['mac'] == 'laptop']) > 0)")" "0
True" "--local --json: the peer leg's form"
printf '#!/bin/sh\necho "ssh: connect to host server port 22: Host is down" >&2; exit 255\n' > "$T/ssh-down"; chmod +x "$T/ssh-down"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.f.on" ACCOUNT_LOGINS="$ACCOUNT_LOGINS.d" ACCOUNT_HOST=laptop ACCOUNT_SSH="$T/ssh-down" A doctor)" 1 "the peer unreachable (ssh exit 255) → a problem"
has "$T/out" "/move --to-home" "…naming the way back to the LAN"
printf '#!/bin/sh\necho "account: no logins file here (Drive not mounted)"; exit 1\n' > "$T/ssh-text"; chmod +x "$T/ssh-text"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.f.on" ACCOUNT_LOGINS="$ACCOUNT_LOGINS.d" ACCOUNT_HOST=laptop ACCOUNT_SSH="$T/ssh-text" A doctor)" 1 "the peer reached but its doctor answered in text → a problem"
has "$T/out" "its doctor answered: account: no logins file" "…its own words, not \"unreachable\""
python3 - "$ACCOUNT_LOGINS.d" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["logins"]["work"]["email"] = None; json.dump(d, open(p, "w"))
PY2
check "$(DR)" 0 "doctor: a login the file lacks"
check "$(python3 -c "import json;print(json.load(open('$ACCOUNT_LOGINS.d'))['logins']['work']['email'])")" "f@example.com" "…is recorded in the logins file"
unset ACCOUNT_VSCODE_USER
unset ACCOUNT_LOGINS ACCOUNT_HOST

echo "a login Orca holds (via: orca, docs/record/orca-accounts-2026-10-16.md) and ships that stay on one login"
OD="$T/orca-data"; G="$OD/claude-profiles/acc-g/home"; X="$HOME/.claude-stray2"; mkdir -p "$G" "$X" "$OD/claude-profiles/acc-z/home"
login "$X/.claude.json" u-stray2 c@example.com   # signed in, so the walk reaches past it on its limits alone
cat > "$ACCOUNTS_FILE.g" <<'EOF'
{"accounts": [
  {"label": "work2", "provider": "claude", "via": "orca",
   "rules": {"week_max": 70, "window_max": 50}},
  {"label": "stray2", "provider": "claude", "home": "~/.claude-stray2",
   "rules": {"week_max": 70, "window_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}}]}
EOF
cp "$ACCOUNTS_FILE.g" "$T/registry-before"
# Orca's list as 1.4.225 shapes it (summarize(): id, email, auth fields — no dir); STUB_ORCA_EMAIL plays another sign-in
cat > "$T/orca" <<EOF
#!/bin/sh
[ "\$1 \$2" = "account list" ] || exit 9
[ -n "\${ELECTRON_RUN_AS_NODE:-}" ] && { echo "run as node" >&2; exit 8; }
[ -f "$T/orca-empty" ] && { echo '{"ok":true,"result":{"claude":{"accounts":[],"activeAccountId":null}}}'; exit 0; }
echo "{\"ok\":true,\"result\":{\"claude\":{\"accounts\":[{\"id\":\"\${STUB_ORCA_ID:-acc-g}\",\"email\":\"\${STUB_ORCA_EMAIL:-g@example.com}\",\"authMethod\":\"oauth\"}],\"activeAccountId\":null}}}"
EOF
chmod +x "$T/orca"
# VS Code's state and its `code` CLI, stood in for: --profile X --new-window makes profile X (location loc-X)
VS="$T/vscode"; mkdir -p "$VS/globalStorage" "$VS/profiles/d60c2e9"
echo '{"userDataProfiles": [{"name": "work", "location": "d60c2e9"}]}' > "$VS/globalStorage/storage.json"
echo '{"editor.fontSize": 13}' > "$VS/settings.json"
cat > "$T/code" <<EOF
#!/usr/bin/env python3
import json, sys
a = sys.argv[1:]
open("$T/code.calls", "a").write(" ".join(a) + "\\n")
st = "$VS/globalStorage/storage.json"
prof = a[a.index("--profile") + 1] if "--profile" in a else None
if prof and "--new-window" in a:
    d = json.load(open(st)); d["userDataProfiles"].append({"name": prof, "location": "loc-" + prof}); json.dump(d, open(st, "w"))
elif "--list-extensions" in a:
    print("anthropic.claude-code\\nms-python.python" if not prof else open("$T/ext-" + prof).read() if __import__("os").path.exists("$T/ext-" + prof) else "")
elif "--install-extension" in a:
    open("$T/ext-" + prof, "a").write(a[a.index("--install-extension") + 1] + "\\n")
EOF
chmod +x "$T/code"
AG() { ACCOUNTS_FILE="$ACCOUNTS_FILE.g" ACCOUNT_ORCA="$T/orca" ACCOUNT_ORCA_DATA="$OD" ACCOUNT_CODE="$T/code" ACCOUNT_VSCODE_USER="$VS" ELECTRON_RUN_AS_NODE=1 python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
reset; rm -f "$P1/account-ships.json" "$P1/account-orca.json" "$G/usage-probe.json" "$X/usage-probe.json"
use "$X" "10 40"; use "$P1" "10 10"; use "$G" "5 20"
check "$(ACCOUNT_NOW=$WED AG pick --json) $(field "['account']")" "0 stray2" "unsynced, an Orca row is walked past"
has "$T/out" "its login is not in Orca here" "…saying why"
check "$(AG env work2)" 1 "env of an unsynced Orca row: refused (no made-up dir handed out)"
check "$(AG run work2)" 1 "run of it: refused"
check "$(AG add work2 --no-login)" 1 "add on an Orca row, even --no-login: refused — Orca builds that dir"
check "$([ -e "$HOME/.orca-unsynced" ] && echo made || echo none)" "none" "…and no dir of ours made"
touch "$T/orca-empty"
check "$(AG orca-sync)" 1 "orca-sync with no Claude account in Orca → exit 1"
rm "$T/orca-empty"
check "$(AG orca-sync)" 1 "orca-sync: Orca has the account, but no dir there is signed in as it yet"
has "$T/out" "no dir under $OD is signed in as g@example.com yet" "…said, nothing guessed"
echo '{"oauthAccount": {"accountUuid": "u-g", "emailAddress": "g@example.com"}}' > "$G/.claude.json"
echo '{"oauthAccount": {"accountUuid": "u-z", "emailAddress": "z@example.com"}}' > "$OD/claude-profiles/acc-z/home/.claude.json"
creds "$G"; creds "$OD/claude-profiles/acc-z/home"
check "$(AG orca-sync)" 1 "the dir found, but Claude Code reads no login there → nothing recorded"
check "$([ -f "$P1/account-orca.json" ] && echo written || echo none)" "none" "…ORCA_FILE untouched"
echo g@example.com > "$G/stub-login"
check "$(AG orca-sync)" 0 "orca-sync: the one Orca account, its dir found by e-mail, its login read back"
check "$(python3 -c "import json;d=json.load(open('$P1/account-orca.json'))['work2'];print(d['home'], d['orca_id'], d['email'])")" "$G acc-g g@example.com" "…recorded in this Mac's ORCA_FILE"
check "$(cmp -s "$ACCOUNTS_FILE.g" "$T/registry-before" && echo same || echo changed)" "same" "…the shared registry untouched"
check "$([ -L "$G/projects" ] && readlink "$G/projects") $([ -L "$G/skills" ] && echo linked || echo none)" "$P1/projects none" "…projects linked to ~/.claude (one transcript store); the rest left to Orca"
has "$T/out" "signed in as g@example.com" "…the login read through Claude Code, not assumed"
check "$(python3 -c "import json;print([x['name'] for x in json.load(open('$VS/globalStorage/storage.json'))['userDataProfiles']])")" "['work', 'work2']" "…and a VS Code profile work2 made (orca-accounts D2)"
check "$(python3 -c "import json;print(json.load(open('$VS/profiles/loc-work2/settings.json'))['claudeCode.environmentVariables'])")" "[{'name': 'CLAUDE_CONFIG_DIR', 'value': '$G'}]" "…its panel on work2's Orca dir"
check "$(sort "$T/ext-work2" | tr '\n' ' ')" "anthropic.claude-code ms-python.python " "…with the default profile's extensions"
check "$(cat "$VS/settings.json")" '{"editor.fontSize": 13}' "…the default profile's settings untouched"
check "$(grep -c -- '--new-window' "$T/code.calls")" 1 "…one new window, once"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.g" python3 "$B/account" env work2)" "CLAUDE_CONFIG_DIR=$G" "env of work2: Orca's dir for it"
check "$(ACCOUNT_NOW=$WED AG pick --json) $(field "['account']")" "0 work2" "synced, it is first in the walk"
cp -a "$G" "$T/g-before"; cp "$P1/account-orca.json" "$T/orca-before"; ln -s "$P1/skills" "$G/skills"
python3 - "$ACCOUNTS_FILE.g" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
d["tenants"] = {"owner": {"repos": ["privy"]}}; d["accounts"][-1]["tenant"] = "owner"
json.dump(d, open(p, "w"))
PY2
cp "$HOME/.claude.json" "$T/home-was.json"   # setup writes keys and trust there too
echo '{"logins": {"work2": {"email": "g@example.com", "plan": "max", "macs": ["laptop"]}}}' > "$T/logins-g.json"
ln -sfn "$P1/skills" "$G/skills"; ACCOUNT_LOGINS="$T/logins-g.json" ACCOUNT_HOST=laptop AG setup --no-record > /dev/null
mv "$T/home-was.json" "$HOME/.claude.json"
check "$(readlink "$G/skills")" "$P1/skills-work" "setup: an employer's Orca profile is re-pointed too"
ln -sfn "$P1/skills" "$G/skills"; AG orca-sync > /dev/null
check "$(readlink "$G/skills")" "$P1/skills-work" "orca-sync: an employer's Orca profile is re-pointed at the employer logins' skills folder"
cp "$T/registry-before" "$ACCOUNTS_FILE.g"; AG orca-sync > /dev/null
check "$(readlink "$G/skills")" "$P1/skills" "…and back once the row is no employer's"
rm_own "$G" "$P1/skills-work"; mv "$T/g-before" "$G"; mv "$T/orca-before" "$P1/account-orca.json"
check "$(AG orca-sync)" 0 "a second sync: idempotent"
has "$T/out" "ok  work2: $G" "…ok, same dir"
# Orca's profile setup copies the default dir's top-level files into the profile at each selection (read live,
# 2026-11-02): its exhaustion log the primary's records, whose week lock then held work2. A link, tested here, reads
# the same way (cooldown-account)
echo "{\"at\": $WED, \"window\": \"seven_day\", \"resets_at\": $(python3 -c "print($WED + 432000)"), \"account\": \"u-primar\"}" > "$P1/exhaustion.jsonl"
ln -s "$P1/exhaustion.jsonl" "$G/exhaustion.jsonl"
check "$(ACCOUNT_NOW=$WED AG pick --json) $(field "['account']")" "0 work2" "an Orca dir whose log links to the primary's: the primary's lock never holds it"
ACCOUNT_NOW=$WED AG check > /dev/null
has "$T/out" "exhaustion log $G/exhaustion.jsonl is a link to" "check names the shared log"
check "$(AG orca-sync; [ -L "$G/exhaustion.jsonl" ] && echo link)" "0
link" "orca-sync leaves Orca's link as it is (its setup reruns at each selection; the filter makes it harmless)"
CLAUDE_CONFIG_DIR="$G" ACCOUNT_NOW=$WED python3 "$B/account" exhausted --window five_hour --resets-at "$(python3 -c "print($WED + 3600)")" --session sg --used 100
ACCOUNT_NOW=$WED AG check > /dev/null
has "$T/out" "exhaustion log $P1/exhaustion.jsonl holds 1 record in force of u-g (not this login's u-primar; not counted)" "…the primary's check names work2's record written through the link"
check "$(ACCOUNT_NOW=$WED AG pick --json) $(field "['account']")" "0 stray2" "…which holds work2 (its own lock): the walk goes on past it"
# …and the copy took usage-probe.json: on an Orca row a reading with no stamp is no reading (cooldown-account D1)
rm -f "$T/g-probe.json"; [ ! -f "$G/usage-probe.json" ] || cp "$G/usage-probe.json" "$T/g-probe.json"
echo "{\"at\": $WED, \"limits\": {\"plan\": \"max\", \"locked\": [\"seven_day\"], \"kinds\": [], \"five_hour\": 10, \"seven_day\": 100}}" > "$G/usage-probe.json"
check "$(ACCOUNT_NOW=$WED AG limits work2 --cached --json) $(field "[0]['limits']")" "0 None" "an Orca row's reading with no login stamp (the primary's, copied) → no reading"
ACCOUNT_NOW=$WED AG check > /dev/null
has "$T/out" "usage cache $G/usage-probe.json holds a reading with no login stamp (not this login's u-g; not used" "…check names it"
check "$(grep '^  .. *work2:' "$T/out" | grep -c 'no reading of its own cached')" 1 "…and says no reading of its own is cached, never \"never probed\""
echo "{\"at\": $WED, \"account\": \"u-g\", \"limits\": {\"plan\": \"max\", \"locked\": [\"seven_day\"], \"kinds\": [], \"five_hour\": 10, \"seven_day\": 100}}" > "$G/usage-probe.json"
check "$(ACCOUNT_NOW=$WED AG limits work2 --cached --json) $(field "[0]['limits']['seven_day']")" "0 100" "…its own stamped reading is read"
if [ -f "$T/g-probe.json" ]; then mv "$T/g-probe.json" "$G/usage-probe.json"; else rm -f "$G/usage-probe.json"; fi
rm -f "$P1/exhaustion.jsonl" "$G/exhaustion.jsonl"
check "$(grep -c -- '--new-window' "$T/code.calls") $(grep -c -- '--install-extension' "$T/code.calls")" "1 2" "…no second window, no extension twice"
check "$(grep -c 'VS Code profile' "$T/out")" 0 "…the VS Code step only when a login is first synced (a deleted profile stays deleted)"
check "$(AG vscode main)" 1 "vscode on the default dir: refused (the default profile is it)"
check "$(AG vscode stray2; python3 -c "import json;print(json.load(open('$VS/profiles/loc-stray2/settings.json'))['claudeCode.environmentVariables'][0]['value'])")" "0
$X" "vscode on one of our own dirs: its profile too"
check "$(python3 -c "import json;print(sorted(json.load(open('$VS/profiles/loc-stray2/settings.json'))))")" "['claudeCode.environmentVariables']" \
  "…a default with no Pylance setting carries nothing"
cp "$VS/settings.json" "$T/vs-default-before"
echo '{"editor.fontSize": 13, "python.analysis.languageServerMode": "light", "python.analysis.exclude": ["**/.*", "**/x"], "python.languageServer": "Pylance"}' > "$VS/settings.json"
python3 - "$VS/profiles/loc-stray2/settings.json" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["python.analysis.languageServerMode"] = "default"; d["python.analysis.indexing"] = True; d["a"] = 1; json.dump(d, open(sys.argv[1], "w"))
PY2
check "$(AG vscode stray2; python3 -c "
import json;d=json.load(open('$VS/profiles/loc-stray2/settings.json'))
print(d['python.analysis.languageServerMode'], d['python.analysis.exclude'], d['python.analysis.indexing'], d['a'], 'python.languageServer' in d, 'editor.fontSize' in d)")" "0
light ['**/.*', '**/x'] True 1 False False" "the default profile's python.analysis.* keys follow into the profile; its own other keys stay, nothing else travels"
has "$T/out" 'python.analysis.languageServerMode="light" (the default profile' "…each carried key said"
check "$(AG vscode stray2 >/dev/null; grep -c 'setting(s) as the default profile' "$T/out")" 1 "…a rerun: ok, nothing written"
printf '{\n  // a comment\n  "python.analysis.languageServerMode": "full"\n}\n' > "$VS/settings.json"
check "$(AG vscode stray2; python3 -c "import json;print(json.load(open('$VS/profiles/loc-stray2/settings.json'))['python.analysis.languageServerMode'])")" "0
light" "a default settings.json with comments: nothing carried, the profile kept"
has "$T/out" "is not plain JSON" "…saying why"
cp "$T/vs-default-before" "$VS/settings.json"
printf '{\n  // a comment\n  "a": 1\n}\n' > "$VS/profiles/loc-stray2/settings.json"; cp "$VS/profiles/loc-stray2/settings.json" "$T/jsonc-before"
check "$(AG vscode stray2; cmp -s "$VS/profiles/loc-stray2/settings.json" "$T/jsonc-before" && echo same)" "1
same" "a settings.json with comments: refused, the file unchanged"
python3 - "$VS/globalStorage/storage.json" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["userDataProfiles"][-1]["useDefaultFlags"] = {"settings": True}; json.dump(d, open(sys.argv[1], "w"))
PY2
check "$(AG vscode stray2)" 1 "a profile sharing the default profile's settings: refused"
has "$T/out" "shares the default profile's settings" "…saying why"
python3 - "$ACCOUNTS_FILE.g" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["accounts"][1]["enabled"] = False; json.dump(d, open(p, "w"))
PY2
check "$(AG vscode stray2)" 1 "a parked login: no profile for it"
python3 - "$ACCOUNTS_FILE.g" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["accounts"][1]["enabled"] = True; json.dump(d, open(p, "w"))
PY2
# A token login's profile starts its panel through bin/vscode-claude, which reads the login's .oauth-token at each
# start (vscode-token-profiles, 2026-12-09); a row that stops being one loses it; a wrapper the checkout lacks refuses
python3 - "$VS/globalStorage/storage.json" "$VS/profiles/loc-stray2/settings.json" "$ACCOUNTS_FILE.g" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["userDataProfiles"][-1].pop("useDefaultFlags", None); json.dump(d, open(sys.argv[1], "w"))
open(sys.argv[2], "w").write("{}\n")
p = sys.argv[3]; d = json.load(open(p)); d["accounts"][1]["token_secret"] = "x.env:K"; json.dump(d, open(p, "w"))
PY2
check "$(ACCOUNT_VSCODE_WRAPPER="$B/vscode-claude" AG vscode stray2; python3 -c "import json;print(json.load(open('$VS/profiles/loc-stray2/settings.json')).get('claudeCode.claudeProcessWrapper'))")" "0
$B/vscode-claude" "a token login gets a profile: its panel through the wrapper"
has "$T/out" "reads $X/.oauth-token at each start" "…saying what the wrapper reads"
check "$(ACCOUNT_VSCODE_WRAPPER="$B/vscode-claude" AG vscode stray2 >/dev/null; grep -c 'its panel through' "$T/out")" 1 "…a rerun: ok, nothing written"
echo "$T/no-checkout" > "$(cfg_own home)"
check "$(AG vscode stray2)" 1 "…with the home file naming a checkout that lacks the wrapper: refused, never a worktree's path"
has "$T/out" "no executable $T/no-checkout/modules/lighthouse/bin/vscode-claude" "…naming the missing wrapper"
rm -f "$(cfg_own home)"
python3 - "$ACCOUNTS_FILE.g" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["accounts"][1].pop("token_secret"); json.dump(d, open(p, "w"))
PY2
check "$(AG vscode stray2; python3 -c "import json;print('claudeCode.claudeProcessWrapper' in json.load(open('$VS/profiles/loc-stray2/settings.json')))")" "0
False" "a row no longer a token login: its profile's wrapper taken away"
has "$T/out" "unset" "…saying so"
# The wrapper: the bundled claude first, then its arguments; the token from `account env --panel`'s line, never
# inherited; account's exit 4 stops the panel
mkdir -p "$T/vsw/tokdir" "$T/vsw/bin"; printf 'tk1\n' > "$T/vsw/tokdir/.oauth-token"
cat > "$T/vsw/account" <<'EOF'
import os, sys
d = os.path.dirname(os.path.abspath(__file__))
assert sys.argv[1:] == ["env", "--panel"], sys.argv
if os.environ.get("CLAUDE_CONFIG_DIR") == d + "/tokdir":
    print("CLAUDE_CONFIG_DIR=" + d + "/tokdir")
    print('CLAUDE_CODE_OAUTH_TOKEN="$(tr -d ' + "'\\r\\n'" + " < " + d + '/tokdir/.oauth-token)"')
elif os.environ.get("CLAUDE_CONFIG_DIR") == d + "/owed":
    print("account: seat: not signed in — deliver its token", file=sys.stderr)
    sys.exit(4)
EOF
cat > "$T/vsw/bin/claude" <<'EOF'
#!/bin/sh
printf 'via=%s dir=%s tok=%s n=%s' "$0" "$CLAUDE_CONFIG_DIR" "${CLAUDE_CODE_OAUTH_TOKEN-unset}" "$#"
for a in "$@"; do printf ' [%s]' "$a"; done
echo
EOF
chmod +x "$T/vsw/bin/claude"
VSW() { VSCODE_CLAUDE_ACCOUNT="$T/vsw/account" PATH="$T/vsw/bin:$PATH" "$B/vscode-claude" "$@"; }
check "$(CLAUDE_CONFIG_DIR="$T/vsw/tokdir" VSW "$T/vsw/bin/claude" -p 'a b')" "via=$T/vsw/bin/claude dir=$T/vsw/tokdir tok=tk1 n=2 [-p] [a b]" \
  "vscode-claude: a token login's dir starts the bundled claude with its token, argv as given"
check "$(CLAUDE_CONFIG_DIR="$T/vsw/other" CLAUDE_CODE_OAUTH_TOKEN=leak VSW "$T/vsw/bin/claude" x)" "via=$T/vsw/bin/claude dir=$T/vsw/other tok=unset n=1 [x]" \
  "…a dir account does not know starts as the profile alone would, an inherited token dropped"
check "$(CLAUDE_CONFIG_DIR="$T/vsw/tokdir" VSW --version)" "via=$T/vsw/bin/claude dir=$T/vsw/tokdir tok=tk1 n=1 [--version]" \
  "…no bundled path first: claude from PATH takes the arguments"
check "$(CLAUDE_CONFIG_DIR="$T/vsw/tokdir" VSCODE_CLAUDE_ACCOUNT="$T/vsw/missing" PATH="$T/vsw/bin:$PATH" "$B/vscode-claude" "$T/vsw/bin/claude" y)" \
  "via=$T/vsw/bin/claude dir=$T/vsw/tokdir tok=unset n=1 [y]" "…an account that cannot answer still starts claude, with no token"
check "$(CLAUDE_CONFIG_DIR="$T/vsw/owed" VSW "$T/vsw/bin/claude" z 2>"$T/vsw/err"; echo "rc=$?"; cat "$T/vsw/err")" \
  "rc=4
account: seat: not signed in — deliver its token" "…a token owed (account's exit 4): the panel stops with account's reason, never on the dir's own sign-in"
printf '#!/bin/sh\necho "key=${ANTHROPIC_API_KEY-unset} auth=${ANTHROPIC_AUTH_TOKEN-unset} tok=${CLAUDE_CODE_OAUTH_TOKEN-unset}"\n' > "$T/vsw/bin/envp"
chmod +x "$T/vsw/bin/envp"
check "$(CLAUDE_CONFIG_DIR="$T/vsw/tokdir" ANTHROPIC_API_KEY=k ANTHROPIC_AUTH_TOKEN=a VSW "$T/vsw/bin/envp")" "key=unset auth=unset tok=tk1" \
  "…an inherited API key or auth token is cleared, so the login's token is what claude uses"
printf '#!/bin/sh\necho bundled\n' > "$T/vsw/bin/noexec"
check "$(CLAUDE_CONFIG_DIR="$T/vsw/tokdir" VSW "$T/vsw/bin/noexec" q 2>/dev/null; echo "rc=$?")" "rc=126" \
  "…a bundled path without its execute bit is still the program (exec says why), never a prompt to PATH's claude"
rm_own "$T/vsw"
cat > "$T/logins.json" <<'EOF'
{"logins": {"work2": {"email": "g@example.com"}}}
EOF
rm "$P1/account-orca.json"
check "$(STUB_ORCA_EMAIL=other@example.com ACCOUNT_LOGINS="$T/logins.json" AG orca-sync)" 1 "the logins file says g@, Orca's one account is another: refused, never bound"
has "$T/out" "none signed in as g@example.com" "…saying which login is wanted"
check "$(ACCOUNT_LOGINS="$T/logins.json" AG orca-sync)" 0 "…and with the right sign-in: bound by e-mail"
echo "ships"
reset; rm -f "$G/usage-probe.json" "$X/usage-probe.json"; use "$X" "10 40"; use "$G" "5 20"
check "$(ACCOUNT_NOW=$WED AG pick --ship overlay/b7 --json) $(field "['account']")" "0 work2" "a new ship gets the walk's pick"
has "$T/out" "ship overlay/b7 pinned" "…and is pinned to it"
rm -f "$G/usage-probe.json"; use "$G" "60 20"
check "$(ACCOUNT_NOW=$WED AG pick --json) $(field "['account']")" "0 stray2" "work2's 5 hours over 50%: a new ship goes elsewhere"
check "$(ACCOUNT_NOW=$WED AG pick --ship overlay/b7)" 3 "…but the pinned ship stays on work2 and waits (exit 3)"
has "$T/out" "ship overlay/b7 stays on work2 and waits" "…saying so"
check "$(ACCOUNT_NOW=$WED AG pick --ship overlay/other --no-pin --json) $(field "['account']")" "0 stray2" "--no-pin: picked, not pinned"
check "$(python3 -c "import json;print('overlay/other' in json.load(open('$P1/account-ships.json')))")" "False" "…nothing written"
check "$(ACCOUNT_NOW=$WED AG ships --pin overlay/other stray2)" 0 "ships --pin: the caller pins once its worker started"
rm -f "$G/usage-probe.json"; use "$G" "10 20"
check "$(ACCOUNT_NOW=$WED AG pick --ship overlay/b7 --json) $(field "['account']")" "0 work2" "room again: the ship carries on on work2"
check "$(ACCOUNT_NOW=$WED AG ships)" 0 "ships lists the pins"
has "$T/out" "overlay/b7: work2" "…b7 on work2"
has "$T/out" "overlay/other: stray2" "…other on stray2"
printf '{"repos": {"app2": {}}, "scopes": {"node": {"file": "n.code-workspace", "repos": ["app2"], "login": "stray2"}}}\n' > "$T/scoped3.json"
check "$(CLAUDE_REPOS_JSON="$T/scoped3.json" ACCOUNT_NOW=$WED AG pick --ship overlay/b7 --repo "$PR/app2" --json) $(field "['account']")" "0 stray2" \
  "a ship pinned to work2, run in a repo whose scope's login is stray2: it moves there"
has "$T/out" "moved: work2 is not scope node's login stray2" "…saying why"
check "$(ACCOUNT_NOW=$WED AG ships --pin overlay/b7 work2)" 0 "…(pinned back for the cases after)"
rm -f "$P1/usage-probe.json"; rm -f "$P1/stub-usage"
check "$(ACCOUNT_NOW=$WED AG ships --pin overlay/p main; ACCOUNT_NOW=$WED AG pick --ship overlay/p --json) $(field "['account']")" "0
0 main" "a ship pinned to the primary whose limits cannot be read: runs, as plain pick has it"
use "$P1" "10 10"
python3 - "$ACCOUNTS_FILE.g" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["accounts"][0]["enabled"] = False; json.dump(d, open(p, "w"))
PY2
check "$(ACCOUNT_NOW=$WED AG pick --ship overlay/b7 --json) $(field "['account']")" "0 stray2" "the owner parks work2: the ship moves (a parked login is no login)"
has "$T/out" "moved: work2 is disabled" "…and says it moved"
check "$(ACCOUNT_NOW=$WED AG pick --ship overlay/new --cached --json; python3 -c "import json;print('overlay/new' in json.load(open('$P1/account-ships.json')))")" "0
False" "--cached (a dry run) pins nothing"
check "$(ACCOUNT_NOW=$WED AG ships --release overlay/b7)" 0 "ships --release"
check "$(python3 -c "import json;print(sorted(json.load(open('$P1/account-ships.json'))))")" "['overlay/other', 'overlay/p']" "…unpins that ship only"
check "$(ACCOUNT_NOW=$(python3 -c "print($WED + 15 * 86400)") AG ships; cat "$T/out" | wc -l | tr -d ' ')" "0
0" "a pin unused for 15 days is gone (PIN_DAYS)"
check "$(AG pick --ship x --bound)" 1 "--ship with --bound: refused"
check "$(AG pick --ship x --no-notes)" 1 "--ship with --no-notes: refused"
echo "every Orca login in the walk by default, no registry row needed (the owner, 2026-10-16)"
H2="$OD/claude-profiles/acc-h/home"; mkdir -p "$H2"
echo '{"oauthAccount": {"accountUuid": "u-h", "emailAddress": "h@example.com"}}' > "$H2/.claude.json"
echo h@example.com > "$H2/stub-login"; use "$H2" "5 10"; creds "$H2"
cat > "$ACCOUNTS_FILE.h" <<'EOF'
{"accounts": [
  {"label": "stray2", "provider": "claude", "home": "~/.claude-stray2", "rules": {"week_max": 70, "window_max": 50}, "tenant": "owner"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "rules": {"week_max": 95, "window_max": 80}, "tenant": "owner"}],
 "tenants": {"owner": {"repos": ["privy", "cv"]}}}
EOF
AH() { ACCOUNTS_FILE="$ACCOUNTS_FILE.h" ACCOUNT_ORCA="$T/orca" ACCOUNT_ORCA_DATA="$OD" STUB_ORCA_EMAIL=h@example.com python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
reset; rm -f "$P1/account-orca.json" "$X/usage-probe.json" "$H2/usage-probe.json"; use "$X" "60 40"; use "$P1" "10 10"
check "$(AH orca-sync)" 0 "orca-sync with no row for an Orca login: synced as a row of its own"
has "$T/out" "new orca-h: $H2" "…labelled from its e-mail"
has "$T/out" "in the walk" "…and in the walk by default"
check "$(ACCOUNT_NOW=$WED AH pick --json) $(field "['account']")" "0 orca-h" "pick: the Orca login, before the primary"
check "$(AH limits orca-h --repo "$HOME/projects/privy" --cached --json) $(field "[0]['denied']")" "0 privy" "…refused the owner tenant's repo, being no tenant's (ORCA_ROW's deny list until deny-drift)"
check "$(AH orca off orca-h; ACCOUNT_NOW=$WED AH pick --json) $(field "['account']")" "0
0 main" "orca off: out of the walk at once, no commit"
check "$(AH limits --all --parked --cached --json; python3 -c "import json;print('orca-h' in [r['label'] for r in json.load(open('$T/out'))])")" "0
False" "orca off: hidden from limits --all --parked too (how a login leaves the widget)"
check "$(AH orca on orca-h; ACCOUNT_NOW=$WED AH pick --json) $(field "['account']")" "0
0 orca-h" "orca on: back in"
check "$(AH orca off nobody)" 1 "orca off on a login never synced: refused"
python3 - "$P1/account-orca.json" <<'PY2'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d["codex-owner"] = {"home": "/c", "provider": "codex"}; json.dump(d, open(p, "w"))
PY2
check "$(AH orca-sync; python3 -c "import json;print('codex-owner' in json.load(open('$P1/account-orca.json')))"; ACCOUNT_NOW=$WED AH pick --json; field "['account']")" "0
True
0
orca-h" "a Codex login in the read-back: never pruned by a Claude sync, never picked for Claude work"
check "$(AH orca default off; ACCOUNT_NOW=$WED AH pick --json) $(field "['account']")" "0
0 orca-h" "orca default off moves no login already synced"
rm -f "$P1/account-orca.json"
check "$(AH orca default off; AH orca-sync; ACCOUNT_NOW=$WED AH pick --json) $(field "['account']")" "0
0
0 main" "orca default off: a login found later is recorded off"
check "$(python3 -c "import json;print(json.load(open('$P1/account-orca.json'))['orca-h']['enabled'])")" "False" "…its switch in the overlay"
rm -f "$P1/account-orca.json"
check "$(AH orca-sync --off; python3 -c "import json;print(json.load(open('$P1/account-orca.json'))['orca-h'].get('enabled'))")" "0
False" "orca-sync --off: this run's new logins off"
rm -f "$P1/account-orca.json"
check "$(AH orca-sync >/dev/null; AH orca off orca-h >/dev/null; touch "$T/orca-empty"; AH orca-sync; rm -f "$T/orca-empty"; grep -c 'kept as it was' "$T/out"; python3 -c "import json;print(json.load(open('$P1/account-orca.json'))['orca-h']['enabled'])"; AH orca on orca-h >/dev/null)" "0
1
False" "Orca listing no account at all: every login kept, its switch too (Orca not ready)"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.h" ACCOUNT_ORCA="$T/orca" ACCOUNT_ORCA_DATA="$OD" STUB_ORCA_ID=acc-other STUB_ORCA_EMAIL=other@example.com python3 "$B/account" orca-sync > "$T/out" 2>&1; echo $?; grep -c 'gone    orca-h' "$T/out"; ACCOUNT_NOW=$WED AH pick --json; field "['account']")" "1
1
0
main" "a login removed from Orca (another still there) leaves the walk"
rm -f "$P1/account-orca.json"
echo '{"work2": {"home": "'"$G"'", "orca_id": "acc-g", "enabled": false}}' > "$P1/account-orca.json"
check "$(ACCOUNT_NOW=$WED AG pick --json) $(field "['account']")" "0 main" "the overlay's switch also turns off a registry row of Orca's (work2 has room; stray2 is full)"
rm -f "$P1/account-orca.json"
rm -f "$P1/account-ships.json" "$P1/account-orca.json"

echo "Codex logins Orca uses: rows, read by codex app-server (widget, 2026-10-16)"
# The stub app-server: account/read from <CODEX_HOME>/stub-email, rateLimits from stub-limits as "used% window-minutes"
cat > "$T/codex" <<EOF
#!/usr/bin/env python3
import json, os, sys
h = os.environ["CODEX_HOME"]; rd = lambda n: open(os.path.join(h, n)).read().strip() if os.path.exists(os.path.join(h, n)) else ""
open("$T/codex.calls", "a").write(h + "\\n")
while True:
  chunk = os.read(0, 65536)
  if not chunk: break
  out = []
  for line in chunk.decode().splitlines():
    m = json.loads(line)
    if "id" not in m: continue
    if m["method"] == "initialize": r = {"codexHome": h}
    elif m["method"] == "account/read": r = {"account": {"type": "chatgpt", "email": rd("stub-email"), "planType": "prolite"} if rd("stub-email") else None}
    elif m["method"] == "account/rateLimits/read":
        if not rd("stub-email"):  # signed out: the real server's error (probed 2026-10-16)
            out.append(json.dumps({"error": {"code": -32600, "message": "codex account authentication required to read rate limits"}, "id": m["id"]})); continue
        u, w = (rd("stub-limits") or "0 10080").split()
        r = {"rateLimits": {"limitId": "codex", "primary": {"usedPercent": int(u), "windowDurationMins": int(w), "resetsAt": 1792650034}, "secondary": None, "planType": "prolite"}}
        if rd("stub-reached"):  # the server says the limit is reached, with no reset time
            r["rateLimits"].update(rateLimitReachedType="rate_limit_reached"); r["rateLimits"]["primary"]["resetsAt"] = None
    out.append(json.dumps({"id": m["id"], "result": r}))
  # every reply to one read goes out in one write: the burst a buffered readline under select() missed
  sys.stdout.write("".join(l + "\\n" for l in out)); sys.stdout.flush()
EOF
chmod +x "$T/codex"
C1="$HOME/.codex"; CM="$OD/codex-accounts/cx-1/home"; mkdir -p "$C1" "$CM"
echo c@example.com > "$C1/stub-email"; echo "13 10080" > "$C1/stub-limits"; echo m@example.com > "$CM/stub-email"
cat > "$ACCOUNTS_FILE.c" <<'EOF'
{"accounts": [
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}}]}
EOF
cat > "$T/orca-c" <<EOF
#!/bin/sh
managed='{"id":"cx-1","email":"m@example.com"}'; [ -f "$T/orca-c-nomanaged" ] && managed=''
auth=true; [ -f "$T/orca-c-empty" ] && { managed=''; auth=false; }
echo "{\"ok\":true,\"result\":{\"claude\":{\"accounts\":[]},\"codex\":{\"accounts\":[\$managed],\"systemDefault\":{\"hasAuth\":\$auth,\"email\":\"c@example.com\"}}}}"
EOF
chmod +x "$T/orca-c"
AC() { ACCOUNTS_FILE="$ACCOUNTS_FILE.c" ACCOUNT_ORCA="$T/orca-c" ACCOUNT_ORCA_DATA="$OD" ACCOUNT_CODEX="$T/codex" python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
reset; rm -f "$P1/account-orca.json" "$C1/usage-probe.json"; use "$P1" "10 10"
check "$(AC orca-sync)" 0 "orca-sync: Orca's Codex system default and its managed login, each read back in its home"
check "$(python3 -c "import json;d=json.load(open('$P1/account-orca.json'));print(sorted((k, v['provider'], v['home']) for k, v in d.items()))")" \
  "[('codex-c', 'codex', '$C1'), ('codex-m', 'codex', '$CM')]" "…recorded as codex rows, labelled from the e-mail"
check "$(ACCOUNT_NOW=$WED AC limits --all --json) $(python3 -c "import json;print([(r['label'], r['provider'], r['limits'] and r['limits']['seven_day'], r['limits'] and r['limits']['five_hour']) for r in json.load(open('$T/out'))])")" \
  "0 [('codex-c', 'codex', 13, None), ('codex-m', 'codex', 0, None), ('main', 'claude', 10, 10)]" "limits --all: the Codex rows' week from app-server, beside Claude's"
check "$(field "[0]['eligible']")" "True" "…a week-only plan's missing 5-hour window is no limit"
check "$(ACCOUNT_NOW=$WED AC pick --json) $(field "['account']")" "0 main" "a Codex row never enters the Claude walk"
check "$(AC orca-sync; python3 -c "import json;print(len(json.load(open('$P1/account-orca.json'))))")" "0
2" "a second sync: idempotent, the Claude half's gone-sweep leaves Codex entries alone"
echo other@example.com > "$CM/stub-email"; rm -f "$P1/account-orca.json"
check "$(AC orca-sync)" 1 "a managed home signed in as another e-mail: not recorded"
has "$T/out" "is signed in as other@example.com, Orca says m@example.com" "…saying why"
echo m@example.com > "$CM/stub-email"; AC orca-sync > /dev/null; touch "$T/orca-c-nomanaged"
check "$(AC orca-sync; grep -c 'gone    codex-m' "$T/out")" "0
1" "a Codex login gone from Orca leaves the rows"
rm -f "$T/orca-c-nomanaged" "$P1/account-orca.json"
AC orca-sync > /dev/null; AC orca off codex-m > /dev/null; touch "$T/orca-c-empty"
check "$(AC orca-sync; python3 -c "import json;d=json.load(open('$P1/account-orca.json'));print(sorted(d), d['codex-m'].get('enabled'))")" "0
['codex-c', 'codex-m'] False" "an empty Codex list is Orca not ready: every entry and its switch kept (review 2026-10-16)"
rm -f "$T/orca-c-empty"; echo other@example.com > "$CM/stub-email"
check "$(AC orca-sync; python3 -c "import json;print(sorted(json.load(open('$P1/account-orca.json'))))")" "1
['codex-c']" "a recorded home signed in as another e-mail leaves the rows, not left probing the wrong quota"
echo m@example.com > "$CM/stub-email"; rm -f "$P1/account-orca.json"; AC orca-sync > /dev/null
echo 1 > "$C1/stub-reached"; rm -f "$C1/usage-probe.json"
check "$(ACCOUNT_NOW=$WED AC limits codex-c --json) $(field "[0]['eligible']")" "0 False" "a limit Codex says is reached, with no reset time: not eligible"
rm -f "$C1/stub-reached" "$C1/usage-probe.json" "$C1/exhaustion.jsonl"
check "$(AC run codex-c)" 1 "run refuses a Codex row: it would start claude on the default login"
rm -f "$C1/stub-email" "$C1/usage-probe.json"; s=$(date +%s)
check "$(ACCOUNT_NOW=$WED AC limits codex-c --json) $(field "[0]['limits']")" "0 None" "a signed-out Codex home: no reading…"
check "$(( $(date +%s) - s < 5 ))" 1 "…at once, not after a timeout (the error reply is an answer)"
echo c@example.com > "$C1/stub-email"
AC orca-sync > /dev/null; AC orca off codex-c > /dev/null
chmod -x "$T/codex"   # the binary will not start: no answer at all
check "$(AC orca-sync; python3 -c "import json;print(json.load(open('$P1/account-orca.json'))['codex-c'].get('enabled'))")" "1
False" "a Codex home that gives no answer: the entry and its off switch are kept"
chmod +x "$T/codex"
cat > "$T/parse.py" <<'PY'
import runpy, sys
m = runpy.run_path(sys.argv[1], run_name="account_test")
l = m["parse_codex"]({"rateLimits": {"primary": {"usedPercent": 10, "windowDurationMins": 10080, "resetsAt": 1}},
                      "rateLimitsByLimitId": {"x": {"primary": {"usedPercent": 60, "windowDurationMins": 300, "resetsAt": 2},
                                                    "spendControlReached": True}}})
print(l["seven_day"], l["five_hour"], l["locked"])
PY
check "$(python3 "$T/parse.py" "$B/account")" "10 None ['seven_day']" \
  "parse_codex: a per-model bucket feeds no window, but its spend control locks the login's"
cat > "$T/parse.py" <<'PY'
import runpy, sys
m = runpy.run_path(sys.argv[1], run_name="account_test")
l = m["parse_codex"]({"rateLimits": {"primary": {"usedPercent": 60, "windowDurationMins": 120, "resetsAt": 1000 + 1800}}})
print(l["five_hour_window_s"], round(m["pace"](l, 1000)), m["pace"]({"five_hour_resets": 1000 + 1800}, 1000))
PY
check "$(python3 "$T/parse.py" "$B/account")" "7200 75 90.0" \
  "parse_codex keeps a short window's length, and pace reads it (30 min left of 2 h → 75%, not 5 h's 90%)"
rm -f "$P1/account-orca.json"
cat > "$ACCOUNTS_FILE.l" <<'EOF'
{"accounts": [
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}},
  {"label": "spare", "provider": "claude", "home": "~/.claude-spare",
   "rules": {"week_max": 70, "window_max": 50}}]}
EOF
reset; rm -f "$P1/stub-usage"; use "$S1" "10 10"; login "$S1/.claude.json" u-last t@example.com
check "$(ACCOUNT_NOW=$WED ACCOUNTS_FILE="$ACCOUNTS_FILE.l" A pick --json) $(field "['account']")" "0 main" \
  "a row after the primary (spare, the last resort) never runs ahead of a primary whose limits are unknown"
use "$P1" "10 99"
check "$(ACCOUNT_NOW=$WED ACCOUNTS_FILE="$ACCOUNTS_FILE.l" A pick --json) $(field "['account']")" "0 spare" "…and runs once the primary has no room"
reset

echo "limits --orca: every other agent Orca reads limits for, as report-only rows (2026-10-20)"
# Orca's rateLimits as 1.4.x shapes it: Claude and Codex (probed here per login, so never repeated),
# an agent with quota buckets, one with a month and no buckets, one with no login, one whose
# reading failed, and the non-agent keys beside them. Times are milliseconds.
ms() { python3 -c "print(int(($WED + $1) * 1000))"; }
cat > "$T/orca-r.json" <<EOF
{"ok": true, "result": {"claude": {"accounts": []}, "rateLimits": {
  "claude": {"provider": "claude", "status": "ok", "weekly": {"usedPercent": 99, "windowMinutes": 10080, "resetsAt": $(ms 86400)}},
  "codex": {"provider": "codex", "status": "ok", "weekly": {"usedPercent": 99, "windowMinutes": 10080, "resetsAt": $(ms 86400)}},
  "agy": {"provider": "agy", "status": "ok", "session": null, "updatedAt": $(ms -600),
          "weekly": {"usedPercent": 40, "windowMinutes": 10080, "resetsAt": $(ms 432000)},
          "buckets": [{"name": "Fast Models", "usedPercent": 12, "windowMinutes": 10080, "resetsAt": $(ms 432000)},
                      {"name": "Big models", "usedPercent": 40, "windowMinutes": 10080, "resetsAt": $(ms 432000)}]},
  "monthly-one": {"provider": "mon", "status": "ok", "planType": "free", "updatedAt": $(ms -60),
                  "weekly": {"usedPercent": 7, "windowMinutes": 10080, "resetsAt": $(ms 259200)},
                  "monthly": {"usedPercent": 5, "windowMinutes": 44640, "resetsAt": $(ms 1728000)}},
  "nologin": {"provider": "nologin", "status": "unavailable", "error": "Not signed in"},
  "flaky": {"provider": "flaky", "status": "error", "error": "token expired", "weekly": null},
  "claudeTarget": {"runtime": "host"}, "nologinConfigured": false, "inactiveClaudeAccounts": []}}}
EOF
# the stub logs each call; -down plays an app not running, -empty one headless from a cold start (each
# entry null, one left unavailable, as seen 2026-10-26), -bad an answer whose shape changed (a buckets
# list that is a number); `open` logs itself and ends -empty, as a focused window ends the null readings
cat > "$T/orca-r" <<EOF
#!/bin/sh
[ "\$1" = open ] && { echo open >> "$T/orca-r-opens"; rm -f "$T/orca-r-empty"; echo '{"ok": true}'; exit 0; }
[ "\$1 \$2" = "account list" ] || exit 9
echo call >> "$T/orca-r-calls"
[ -f "$T/orca-r-down" ] && { echo "connect ECONNREFUSED" >&2; exit 1; }
[ -f "$T/orca-r-empty" ] && { echo '{"ok": true, "result": {"rateLimits": {"claude": null, "agy": null, "mon": null, "gone": {"provider": "gone", "status": "unavailable", "usageMetadata": {"failureKind": "missing-credentials"}}, "claudeTarget": {"runtime": "host"}}}}'; exit 0; }
[ -f "$T/orca-r-bad" ] && { sed 's/"buckets": \[/"buckets": 5, "x": [/' "$T/orca-r.json"; exit 0; }
cat "$T/orca-r.json"
EOF
chmod +x "$T/orca-r"
AR() { CLAUDE_UNATTENDED=${CLAUDE_UNATTENDED-1} ACCOUNTS_FILE="$ACCOUNTS_FILE.c" ACCOUNT_ORCA="$T/orca-r" ACCOUNT_NOW=${NOW_AT:-$WED} python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
reset; rm -f "$P1/account-orca.json" "$P1/account-orca-limits.json" "$T/orca-r-calls"; use "$P1" "10 10"
rows() { python3 -c "import json;print([$1 for r in json.load(open('$T/out')) if ${2:-True}])"; }
check "$(AR limits --all --orca --json; rows "r['label']")" "0
['main', 'agy', 'mon', 'flaky']" "limits --all --orca: one row per agent Orca reads, bar Claude and Codex (probed here) and one with no login"
check "$(rows "(r['label'], r['provider'], r['eligible'], r.get('report'), r['limits'] and [(b['name'], b['percent']) for b in r['limits']['buckets'] + r['limits']['windows']])" "r.get('via') == 'orca'")" \
  "[('agy', 'agy', False, True, [('Fast Models', 12), ('Big models', 40)]), ('mon', 'mon', False, True, [('month', 5)]), ('flaky', 'flaky', False, True, None)]" \
  "…report only, never eligible: an agent's own buckets and its other windows by name; a failed reading has none"
check "$(rows "(r['limits']['seven_day'], r['limits']['five_hour'], r['limits']['locked'], r['sampled'] == $WED - 600)" "r['label'] == 'agy'")" \
  "[(40, None, [], True)]" "…Orca's week as the week, its time as the sample's"
check "$(rows "(r['limits']['seven_day'], r['limits']['buckets'])" "r['label'] == 'mon'")" "[(7, [])]" \
  "…an agent with a month and no buckets keeps its week beside the month (review 2026-10-21)"
check "$(field "[3]['why']")" "Orca: token expired" "…and a failed one says Orca's error"
check "$(AR limits --all --orca --cached --hide agy --json; rows "r['label']")" "0
['main', 'mon']" "--hide: an Orca agent's card left out by its name (the widget's plumb/widget-hide: cursor)"
check "$(AR limits --all --orca --cached --hide 'agy: Big' --json; rows "([(b['family'], b['percent']) for b in r['limits']['buckets']], r['limits']['seven_day'])" "r['label'] == 'agy'")" "0
[([('Fast', 12)], 12)]" "--hide AGENT:FAMILY: that bucket family dropped, the week taken again from the buckets left (no 40 from Big)"
check "$(AR limits --all --orca --cached --json; rows "(len(r['limits']['buckets']), r['limits']['seven_day'])" "r['label'] == 'agy'")" "0
[(2, 40)]" "…a call without it reads every bucket (the desk's)"
cat > "$T/bw.py" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("acct_bw", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("acct_bw", l)); l.exec_module(m)
print([m.bucket_words(n) for n in ("Gemini Models · Five Hour Limit Remaining", "Claude and GPT models · Weekly Limit Remaining", "Other Models")])
b = lambda n, p, r: dict(name=n, percent=p, resets=r, **dict(zip(("family", "win"), m.bucket_words(n))))
row = {"label": "antigravity", "provider": "antigravity", "limits": {"five_hour": 90, "five_hour_resets": 3, "seven_day": 70, "seven_day_resets": 4,
       "locked": [], "buckets": [b("Gemini Models · Weekly Limit Remaining", 8, 1), b("Gemini Models · Five Hour Limit Remaining", 2, 2),
                                 b("Claude and GPT models · Weekly Limit Remaining", 70, 4), b("Claude and GPT models · Five Hour Limit Remaining", 90, 3)]}}
lim = m.hide_families(row, [("antigravity", "claude/gpt")])["limits"]
print(lim["five_hour"], lim["five_hour_resets"], lim["seven_day"], lim["seven_day_resets"], len(lim["buckets"]))
lim = m.hide_families(row, [("antigravity", "claude/gpt"), ("antigravity", "gemini")])["limits"]
print(lim["five_hour"], lim["seven_day"], lim["buckets"], lim["hidden"])
print(m.hide_families(row, [("cursor", "other")]) is row)
PY
check "$(python3 "$T/bw.py" "$B/account")" "[('Gemini', '5h'), ('Claude/GPT', 'week'), ('Other', '')]
2 2 8 1 2
None None [] ['claude/gpt', 'gemini']
True" "bucket_words in the cards' words; hide_families takes the 5h and week again from the family left, none when none is left (said hidden), and leaves another agent's row alone"
cat > "$T/bw2.py" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("acct_bw2", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("acct_bw2", l)); l.exec_module(m)
b = lambda n, p: dict(name=n, percent=p, resets=9, **dict(zip(("family", "win"), m.bucket_words(n))))
row = {"label": "cursor", "provider": "cursor", "limits": {"seven_day": None, "buckets": [b("Cursor Models", 3), b("Other Models", 5)]}}
print(m.hide_families(row, [("cursor", "other")])["limits"]["seven_day"])
PY
check "$(python3 "$T/bw2.py" "$B/account")" "None" "…an agent with no week (Cursor's month buckets) gains none when a family is hidden"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.c" ACCOUNT_ORCA="$T/orca-r" python3 "$B/account" limits --all --cached --json 2>/dev/null | python3 -c "import json,sys;print([r['label'] for r in json.load(sys.stdin)])")" \
  "['main']" "without --orca: no such row (the walk, the tier check, usage-report)"
check "$(AR limits --all --orca; grep -c '(Orca)' "$T/out")" "0
3" "the text form: a line per agent"
has "$T/out" "agy (Orca): week 40% (resets Mon 12:00 PDT); Fast Models 12% (resets Mon 12:00 PDT); Big models 40%" "…its week and buckets"
has "$T/out" "mon (Orca): week 7% (resets Sat 12:00 PDT); month 5% (resets Oct 27 12:00 PDT)" "…a reset more than a week ahead by its date"
has "$T/out" "flaky (Orca): no reading; Orca: token expired" "…and no figure as 'no reading'"
check "$(wc -l < "$T/orca-r-calls" | tr -d ' '; AR limits --all --orca --cached --json; wc -l < "$T/orca-r-calls" | tr -d ' '; rows "(r['label'], r['why'][:19])" "r.get('via')")" \
  "2
0
2
[('agy', \"Orca's last reading\"), ('mon', \"Orca's last reading\")]" "--cached asks Orca nothing: the last readings (review 2026-10-21)"
touch "$T/orca-r-down"
check "$(AR limits --all --orca --json; rows "(r['label'], r['why'][:16])" "r.get('via')")" \
  "0
[('agy', 'Orca unreadable '), ('mon', 'Orca unreadable ')]" "Orca down: each agent's last reading, said so; no output on stderr (the widget's reply would fail)"
check "$(NOW_AT=$(python3 -c "print($WED + 6 * 86400)") AR limits --all --orca --json; rows "[b['percent'] for b in r['limits']['buckets']]" "r['label'] == 'agy'")" \
  "0
[[0, 0]]" "…a bucket past its reset reads 0, as a window does"
rm -f "$T/orca-r-down" "$P1/account-orca-wake" "$T/orca-r-opens"
# AR's runs are unattended, so no case wakes Orca unless it asks; OW asks. The stub's newest reading is
# $WED - 60, so it is over an hour old from $WED + 3540 on.
OW() { CLAUDE_UNATTENDED= ACCOUNT_ORCA_WAKE_WAIT=6 AR "$@"; }
opens() { cat "$T/orca-r-opens" 2>/dev/null | wc -l | tr -d ' '; }
check "$(OW limits --all --orca --json; rows "r['why'][:16]" "r.get('via')"; opens)" "0
['reported by Orca', 'reported by Orca', 'Orca: token expi']
0" "Orca's newest reading under an hour old: Orca not opened"
touch "$T/orca-r-empty"
check "$(OW limits --all --orca --json; rows "(r['label'], r['why'][:16])" "r.get('via')"; opens)" "0
[('agy', 'reported by Orca'), ('mon', 'reported by Orca'), ('flaky', 'Orca: token expi')]
1" "…headless from a cold start (each entry null, one left unavailable): Orca opened, then a fresh reading (2026-10-26: 5 days stale)"
check "$(NOW_AT=$(python3 -c "print($WED + 3590)") OW limits --all --orca --json; rows "r['why'][:16]" "r.get('via')"; opens)" "0
['reported by Orca', 'reported by Orca', 'Orca: token expi']
1" "…a reading over an hour old within an hour of the last open: not opened again (Orca takes focus)"
check "$(NOW_AT=$(python3 -c "print($WED + 7200)") OW limits --all --orca --json; rows "r['why'][:16]" "r.get('via')"; opens)" "0
['reported by Orca', 'reported by Orca', 'Orca: token expi']
2" "…an hour on: opened again, as Orca keeps its last reading after its window closes; a reading not renewed is served as it is"
python3 -c "print($WED + 86400)" > "$P1/account-orca-wake"; touch "$T/orca-r-empty"
check "$(OW limits --all --orca --json; rows "r['why'][:16]" "r.get('via')"; opens)" "0
['reported by Orca', 'reported by Orca', 'Orca: token expi']
3" "…a stamp from the future (a clock set back) is stale, not too soon: opened"
python3 -c "print($WED - 7200)" > "$P1/account-orca-wake"; touch "$T/orca-r-empty"
check "$(CLAUDE_UNATTENDED=dispatch AR limits --all --orca --json; rows "(r['label'], r['why'][:20])" "r.get('via')"; python3 -c "import json;print(sorted(json.load(open('$P1/account-orca-limits.json'))))"; opens)" "0
[('agy', 'Orca listed no agent'), ('mon', 'Orca listed no agent')]
['agy', 'flaky', 'mon']
3" "…never under CLAUDE_UNATTENDED; an answer with no agent's reading keeps every last one, none wiped by the one left unavailable (review 2026-10-21, 2026-10-26)"
rm -f "$T/orca-r-empty"; touch "$T/orca-r-bad"
check "$(AR limits --all --orca --json; rows "(r['label'], r['why'][:40])" "r.get('via')")" \
  "0
[('agy', \"Orca's answer unreadable (TypeError); it\"), ('mon', \"Orca's answer unreadable (TypeError); it\")]" \
  "an answer of a changed shape: the last readings, said so, never a traceback on stderr"
rm -f "$T/orca-r-bad"
check "$(AR orca off agy; AR limits --all --orca --json; rows "r['label']")" "0
0
['main', 'mon', 'flaky']" "orca off: an agent's card hidden"
check "$(AR orca on agy; AR limits --all --orca --json; rows "r['label']")" "0
0
['main', 'agy', 'mon', 'flaky']" "…orca on: back"
rm -f "$P1/account-orca-limits.json"
check "$(AR orca off mon; python3 -c "import json;print(json.load(open('$P1/account-orca-limits.json'))['mon'])")" "0
{'enabled': False}" "orca off for an agent not read yet: looked up in Orca, switched (review 2026-10-21)"
check "$(AR orca off nosuch)" 1 "…one Orca has no agent or login by that name: refused"
has "$T/out" "no agent Orca reads limits for" "…saying so"
AR orca on mon > /dev/null
python3 - "$T/run-parse.py" "$B/account" <<'PY'
import sys
open(sys.argv[1], "w").write('''import runpy, sys
m = runpy.run_path(sys.argv[1], run_name="account_test")
w = {"usedPercent": 100, "windowMinutes": 10080, "resetsAt": 1}
print(m["parse_orca"]({"weekly": w, "buckets": [dict(w, name="A"), dict(w, name="B", usedPercent=20)]})["locked"],
      m["parse_orca"]({"weekly": w})["locked"])
mo = dict(w, windowMinutes=44640)
print(m["parse_orca"]({"monthly": mo, "buckets": [dict(mo, name="A")]})["windows"])
''')
PY
check "$(python3 "$T/run-parse.py" "$B/account")" "[] ['seven_day']
[]" \
  "parse_orca: a full week that is an agent's fuller bucket locks nothing; a week alone locks; a month of its buckets' span is their summary, no bar of its own (review 2026-10-21)"
AR limits --all --orca --json > /dev/null   # a good reading of agy first
python3 - "$T/orca-r.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); a = d["result"]["rateLimits"]["agy"]
a.update(status="error", error="auth expired"); json.dump(d, open(sys.argv[1], "w"))
PY
check "$(AR limits --all --orca --json; rows "(r['limits']['seven_day'], r['why'])" "r['label'] == 'agy'")" \
  "0
[(40, 'Orca: auth expired; its last reading')]" "a reading that fails after a good one keeps the good one, said so"
python3 - "$T/orca-r.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); a = d["result"]["rateLimits"]["agy"]
a.update(status="unavailable", error="Update agy", usageMetadata={"failureKind": "usage-unavailable"}); json.dump(d, open(sys.argv[1], "w"))
PY
check "$(AR limits --all --orca --json; rows "(r['limits']['seven_day'], r['why'])" "r['label'] == 'agy'")" \
  "0
[(40, 'Orca: Update agy; its last reading')]" "Orca's unavailable for a CLI too old keeps the card and says why (review 2026-10-21)"
python3 - "$T/orca-r.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); a = d["result"]["rateLimits"]["agy"]
a.update(usageMetadata={"failureKind": "missing-credentials"}); json.dump(d, open(sys.argv[1], "w"))
PY
check "$(AR limits --all --orca --json; rows "r['label']")" "0
['main', 'mon', 'flaky']" "…signed out: no card"
cat > "$ACCOUNTS_FILE.o" <<'EOF'
{"accounts": [
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "rules": {"week_max": 95, "window_max": 80}},
  {"label": "mon", "provider": "claude", "home": "~/.claude-mon", "enabled": false, "rules": {}},
  {"label": "orca-mon", "provider": "claude", "home": "~/.claude-orca-mon", "enabled": false, "rules": {}}]}
EOF
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.o" ACCOUNT_ORCA="$T/orca-r" ACCOUNT_NOW=$WED python3 "$B/account" limits --all --orca --json 2>/dev/null | python3 -c "import json,sys;print([(r['label'], r['provider']) for r in json.load(sys.stdin)])")" \
  "[('main', 'claude'), ('orca-mon-2', 'mon'), ('flaky', 'flaky')]" \
  "an agent named as a row, and its orca- name taken too, gets a unique label, never a shadow; its provider stays Orca's"
rm -f "$P1/account-orca-limits.json" "$P1/account-orca-wake" "$T/orca-r-calls" "$T/orca-r-opens"; reset

echo "peers absent: wharf's window and worktree hook, plumb's usage column (G16, G18)"
peer() { python3 -c 'import sys, importlib.machinery as m, importlib.util as u
sp = u.spec_from_loader("acct", m.SourceFileLoader("acct", sys.argv[1])); a = u.module_from_spec(sp); sp.loader.exec_module(a)
print(a.worktree_allow_present(), a.attribution("main"))
a.open_in_terminal(["claude", "auth", "login"], {"CLAUDE_CONFIG_DIR": "/x"})' "$1" 2>&1; }
# wharf is in this repo since B5, so the absent case runs from a copy of the core and lighthouse
# without it (AGENTS.md's "peer absent" trap).
NW="$T/nowharf"; mkdir -p "$NW/modules" "$T/nothing"
cp -R "$B/../../regatta" "$NW/modules/regatta"; cp -R "$B/.." "$NW/modules/lighthouse"
check "$(peer "$NW/modules/lighthouse/bin/account" | tr '\n' '|')" "False None|  (wharf's fork_claude_session.py not installed: no window opened — run it yourself:) CLAUDE_CONFIG_DIR=/x claude auth login|" \
  "no wharf, no plumb: the worktree check skipped, no usage column, the window's command printed"
# The overlay's checkout holds a worktree_allow.py, and the marker names it: since B14b the core
# never finds a tool there, so the wharf-less copy still has none.
check "$(peer "$NW/modules/lighthouse/bin/account" | head -1)" "False None" \
  "  B14b: the overlay's worktree_allow.py is no fallback"

echo "tenants: a tenant's repos run on its own login, routed, not banned (2026-10-20)"
export ACCOUNT_VSCODE_USER="$T/vsc-t"; mkdir -p "$T/vsc-t/globalStorage" "$T/vsc-t/profiles/pl"
L="$HOME/.claude-lab"; mkdir -p "$L"; login "$L/.claude.json" u-lab c@example.com
for r in acme-one acme-two; do git init -q "$PR/$r"; git -C "$PR/$r" commit -q --allow-empty -m init; done
git -C "$PR/acme-one" worktree add -q "$PR/acme-one/.claude/worktrees/y" -b y 2>/dev/null
cat > "$ACCOUNTS_FILE.t" <<'J'
{"accounts": [
  {"label": "work", "provider": "claude", "home": "~/.claude-work"},
  {"label": "lab", "provider": "claude", "home": "~/.claude-lab", "tenant": "acme"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}],
 "tenants": {"acme": {"repos": ["acme-*"]}, "bad": "not an object"}}
J
TA() { ACCOUNTS_FILE="$ACCOUNTS_FILE.t" ACCOUNT_NOW=$WED A "$@"; }
rm -f "$F/usage-probe.json" "$P1/usage-probe.json" "$L/usage-probe.json"; use "$F" "10 10"; use "$P1" "10 10"; use "$L" "10 10"
check "$(TA pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 lab" "pick --repo a tenant's repo → its login, past the rows before it"
has "$T/out" "acme-one is acme's: it runs on lab only (tenants)" "…naming why work was skipped"
check "$(TA pick --repo "$PR/acme-two" --json) $(field "['account']")" "0 lab" "a glob entry: a second repo is the tenant's too"
check "$(TA pick --repo "$PR/acme-one/.claude/worktrees/y" --json) $(field "['account']")" "0 lab" "…and a worktree of one"
check "$(TA pick --repo "$PR/acme-one/.claude/worktrees/y" --json) $(field "['owns']") $(TA pick --repo "$PR/app" --json) $(field "['owns']")" "0 True 0 False" \
  "…\`owns\`: the tenant's login owns its repo (the vendor fence's yes); another row another repo, no"
check "$(TA pick --repo "$PR/app" --json) $(field "['account']")" "0 work" "another repo: the walk as before"
check "$(TA limits --all --cached --repo "$PR/privy" --json; python3 -c "import json;print([(r['label'], r['eligible'], r['denied']) for r in json.load(open('$T/out'))])")" "0
[('work', True, None), ('lab', True, None), ('main', False, None)]" "a repo no tenant holds: denied to no row, and the tenant's login eligible (it is not confined to its repos; main is the primary, kept)"
use "$L" "100 100"; rm -f "$L/usage-probe.json"
check "$(TA pick --repo "$PR/acme-one" --json)" 3 "the tenant's login out of room → exit 3, never the primary's or another seat"
use "$L" "10 10"; rm -f "$L/usage-probe.json" "$L/exhaustion.jsonl"
check "$(TA limits --all --repo "$PR/acme-one" --json; python3 -c "import json;print([(r['label'], r['eligible']) for r in json.load(open('$T/out'))])")" "0
[('work', False), ('lab', True), ('main', False)]" "limits --repo: only the tenant's login is eligible"
check "$(TA pick --repo acme-one --json) $(field "['account']")" "0 lab" "pick --repo <key> of a tenant's repo (a glob match, no clone here) → its login"
check "$(TA limits --all --repo acme-one --json; python3 -c "import json;print([(r['label'], r['eligible']) for r in json.load(open('$T/out'))])")" "0
[('work', False), ('lab', True), ('main', False)]" "limits --repo <key>: the default dir's row judged as the path's is"
check "$(TA allowed "$PR/acme-one")" 1 "allowed: the default dir in a tenant's repo → exit 1"
has "$T/out" "acme-one is off main: it is acme's, which runs on lab only (accounts.json tenants) — open it in VS Code profile lab, or \`$B/account run lab\` in a Terminal" "…the guard's line, with the way in"
check "$(TA allowed "$PR/privy")" 0 "…the default dir still denies nothing else"
check "$(TA allowed "$PR")" 0 "…nor ~/projects, which holds the tenant's repo (holds_denied ignores tenancy)"
check "$(CLAUDE_CONFIG_DIR="$L" TA allowed "$PR/acme-one")" 0 "allowed: the tenant's own login → exit 0"
check "$(CLAUDE_CONFIG_DIR="$F" TA allowed "$PR/acme-two")" 1 "allowed: another secondary → exit 1"
has "$T/out" "acme-two is off work: it is acme's" "…named as the tenant's"
check "$(CLAUDE_CONFIG_DIR="$F" TA allowed "$PR")" 0 "…nor for work: the vault is no tenant's here, and no deny list holds ~/projects since deny-drift"
echo l > "$(cfg_own lighthouse/cc-prefix)"
cat > "$ACCOUNTS_FILE.t2" <<'J'
{"accounts": [{"label": "la", "provider": "claude", "home": "~/.claude-lab", "tenant": "acme"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}],
 "tenants": {"acme": {"repos": ["acme-one"]}}}
J
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t2" A allowed "$PR/acme-one")" 1 "a login the cc prefix reaches…"
has "$T/out" "or \`cc a\` in a Terminal" "…is named as its cc letter"
rm -f "$(cfg_own lighthouse/cc-prefix)"
check "$(cd "$PR/acme-one" && TA run main --version)" 1 "run: the default dir in a tenant's repo is refused before claude starts"
has "$T/out" "account: acme-one is off main: it is acme's" "…with the same line"
check "$(cd "$PR/acme-one" && TA run work --version)" 1 "run: another secondary too"
has "$T/out" "account: acme-one is off work: it is acme's" "…refused by tenancy, not by a claude that failed to start"
mkdir -p "$PR/acme-nogit"
check "$(TA allowed "$PR/acme-nogit")" 1 "a glob entry matches by path where git has no answer (a folder in no repo)"
rm -f "$L/stub-usage" "$L/usage-probe.json"
check "$(TA pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 lab" "the tenant login's limits unreadable → it runs there rather than nothing (no other row may)"
has "$T/out" "the tenant's own login runs it rather than nothing" "…saying so"
check "$(TA pick --repo "$PR/app" --json) $(field "['account']")" "0 work" "…while elsewhere an unreadable non-primary is skipped, as before"
# a tenant of two logins, the unreadable one first (a login not signed in yet): the readable one runs it
# (tenant-unknown-last, 2026-11-04: a tenant's new login, not signed in yet, shadowed an eligible one)
echo '{"accounts": [{"label": "lab", "provider": "claude", "home": "~/.claude-lab", "tenant": "acme"},
  {"label": "work", "provider": "claude", "home": "~/.claude-work", "tenant": "acme"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}],
 "tenants": {"acme": {"repos": ["acme-*"]}}}' > "$ACCOUNTS_FILE.tu"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tu" ACCOUNT_NOW=$WED A pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 work" "a tenant's unreadable first login never shadows its eligible second"
check "$(python3 -c "import json;print([x[0] for x in json.load(open('$T/out'))['skipped']])")" "['lab']" "…which skips it, saying so"
touch "$L/stub-nologin"; rm -f "$L/usage-probe.json"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tu" ACCOUNT_NOW=$WED A pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 work" "…nor does one whose reading has no window figures (signed out)"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tu" ACCOUNT_NOW=$WED A ships --pin acme/s1 lab; ACCOUNTS_FILE="$ACCOUNTS_FILE.tu" ACCOUNT_NOW=$WED A pick --ship acme/s1 --repo "$PR/acme-one" --json) $(field "['account']")" "0
0 work" "a ship pinned to the unread tenant login moves to the tenant's login with room"
has "$T/out" "lab is of unknown limits, and work has room" "…saying why"
rm -f "$L/stub-nologin" "$L/usage-probe.json"
mv "$F/stub-usage" "$F/stub-usage.off"; rm -f "$F/usage-probe.json"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tu" ACCOUNT_NOW=$WED A pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 lab" "…and with both unreadable the first still runs it rather than nothing"
has "$T/out" "the tenant's own login runs it rather than nothing" "…saying so"
check "$(python3 -c "import json;print([x[0] for x in json.load(open('$T/out'))['skipped']])")" "['work', 'main']" "…the others listed as tried"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tu" ACCOUNT_NOW=$WED A ships --pin acme/s2 lab; ACCOUNTS_FILE="$ACCOUNTS_FILE.tu" ACCOUNT_NOW=$WED A pick --ship acme/s2 --repo "$PR/acme-one" --json) $(field "['account']")" "0
0 lab" "…and a ship pinned there stays on it when no other row has room"
mv "$F/stub-usage.off" "$F/stub-usage"; rm -f "$F/usage-probe.json"
# the lend bar: past rules.lend_max a tenant's login takes only its tenant's work (the owner, 2026-11-05: one at 50%)
echo '{"accounts": [{"label": "lab", "provider": "claude", "home": "~/.claude-lab", "tenant": "acme", "rules": {"lend_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}],
 "tenants": {"acme": {"repos": ["acme-*"]}}}' > "$ACCOUNTS_FILE.tl"
TL() { ACCOUNTS_FILE="$ACCOUNTS_FILE.tl" ACCOUNT_NOW=$WED A "$@"; }
use "$L" "10 60"; rm -f "$L/usage-probe.json"
check "$(TL pick --repo "$PR/app" --json) $(field "['account']")" "0 main" "lend bar: a tenant login at 60% past its lend_max 50 → another's repo goes on"
check "$(python3 -c "import json;print(json.load(open('$T/out'))['skipped'][0][1].split('; resets')[0])")" "week 60% ≥ 50% (lend bar: past it, acme's work only)" "…naming the bar as a week refusal (the overdraw pass reads it as one)"
check "$(TL pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 lab" "…while its own tenant's repo still runs there, under its week_max"
check "$(TL pick --json) $(field "['account']")" "0 main" "…and a pick with no repo is not its own: the bar judges it"
use "$L" "10 40"; rm -f "$L/usage-probe.json"
check "$(TL pick --repo "$PR/app" --json) $(field "['account']")" "0 lab" "…under the bar (40%) another's repo runs there"
sed 's#, "rules": {"lend_max": 50}##' "$ACCOUNTS_FILE.tl" > "$ACCOUNTS_FILE.tl2"
echo '{"lab": {"lend_max": 30}}' > "$ACCOUNTS_FILE.tl2.budgets"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl2" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --json) $(field "['account']")" "0 main" "…budgets.json's lend_max sets the bar too (40% ≥ 30)"
has "$T/out" "(lend bar, budgets.json: past it, acme's work only)" "…naming the file"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl2" ACCOUNT_NOW=$WED A pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 lab" "…and its own repo still runs"
rm -f "$ACCOUNTS_FILE.tl2.budgets" "$(dirname "$ACCOUNTS_FILE")/.$(basename "$ACCOUNTS_FILE").tl2.budgets.last"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl2" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --json) $(field "['account']")" "0 lab" "…and with no key there is no bar"
use "$L" "10 40"; rm -f "$L/usage-probe.json"
check "$(TL ships --pin acme/l1 lab; TL pick --ship acme/l1 --repo "$PR/app" --json) $(field "['account']")" "0
0 lab" "lend bar: a ship pinned to the login under the bar stays on it"
use "$L" "10 60"; rm -f "$L/usage-probe.json"
check "$(TL pick --ship acme/l1 --repo "$PR/app" --json) $(field "['account']")" "0 main" "…past it, the pinned ship moves on rather than wait for the reset (the second review, 2026-11-05)"
has "$T/out" "lab is past its lend bar for this repo" "…saying why"
check "$(TL ships --pin acme/l2 lab; TL pick --ship acme/l2 --repo "$PR/acme-one" --json) $(field "['account']")" "0
0 lab" "…while a ship of the tenant's own repo stays on it"
check "$(TL limits lab --repo "$PR/app" --json) $(field "[0]['eligible']")" "0 False" "limits --repo (dispatch --account): another's repo past the bar is not eligible"
has "$T/out" "lend bar" "…naming the bar"
check "$(TL limits lab --repo "$PR/acme-one" --json) $(field "[0]['eligible']")" "0 True" "…its own repo is"
check "$(TL limits lab --json) $(field "[0]['eligible']")" "0 True" "…and limits with no repo never applies the bar"
check "$(TL limits lab --repo "$PR/app" --json) $(field "[0]['lends']") $(TL limits lab --repo "$PR/acme-one" --json) $(field "[0]['lends']") $(TL limits lab --json) $(field "[0]['lends']")" \
  "0 True 0 False 0 False" "limits' lends (dispatch --next walks past it): another's repo yes, its own no, no repo no"
sed 's#"lend_max": 50#"lend_max": NaN#' "$ACCOUNTS_FILE.tl" > "$ACCOUNTS_FILE.tl3"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl3" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --json) $(field "['account']")" "0 main" "a NaN lend_max in the registry lends nothing: the key only narrows (AGENTS.md's narrowing trap)"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl3" ACCOUNT_NOW=$WED A pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 lab" "…its own work still runs there"
sed 's#"lend_max": 50#"lend_max": "half"#' "$ACCOUNTS_FILE.tl" > "$ACCOUNTS_FILE.tl4"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl4" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --json) $(field "['account']")" "0 main" "…and so does a string"
ACCOUNTS_FILE="$ACCOUNTS_FILE.tl4" ACCOUNT_NOW=$WED A pick --repo "$PR/app" >/dev/null
has "$T/out" "rules.lend_max 'half' is not a number from 0 to 100; it lends nothing" "…said on stderr, outside --json"
echo '{"lab": {"lend_max": "half"}}' > "$ACCOUNTS_FILE.tl2.budgets"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl2" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --json) $(field "['account']")" "0 main" "…a budgets.json lend_max that does not read lends nothing too, on a row with none in the registry"
rm -f "$ACCOUNTS_FILE.tl2.budgets" "$(dirname "$ACCOUNTS_FILE")/.$(basename "$ACCOUNTS_FILE").tl2.budgets.last"
use "$L" "10 20"; rm -f "$L/usage-probe.json"
check "$(TL limits lab --repo "$PR/app" --json) $(field "[0]['lends'], d[0]['eligible']")" "0 True True" "…lends says the login has a bar for the repo, under it too (eligible): a --next walks, the fire-time pick judges"
# the overdraw lifts a lent row last: another row past its own week ceiling goes first (TODO.md's lend-bar-overdraw, 2026-11-06)
echo '{"accounts": [{"label": "lab", "provider": "claude", "home": "~/.claude-lab", "tenant": "acme", "rules": {"lend_max": 50}},
  {"label": "work", "provider": "claude", "home": "~/.claude-work", "rules": {"week_max": 90}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "rules": {"week_max": 90}}],
 "tenants": {"acme": {"repos": ["acme-*"]}}}' > "$ACCOUNTS_FILE.tl5"
cp "$F/stub-usage" "$T/f-usage.keep"; cp "$P1/stub-usage" "$T/p-usage.keep"
use "$L" "10 60"; use "$F" "10 95"; use "$P1" "10 95"; rm -f "$L/usage-probe.json" "$F/usage-probe.json" "$P1/usage-probe.json"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl5" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --json; field "['skipped'][0][1].split('; resets')[0]")" "3
week 60% ≥ 50% (lend bar: past it, acme's work only)" "overdraw's walk: the lent login refused by its bar, the other past its ceiling, the primary its own"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl5" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --overdraw --json) $(field "['account']")" "0 work" "…the overdraw lifts the other row first, never the lent one ahead of it in the walk"
sed 's#"week_max": 90#"week_max": 90, "overdraw": false#' "$ACCOUNTS_FILE.tl5" > "$ACCOUNTS_FILE.tl6"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tl6" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --overdraw --json)" 3 "…and never lifts a row past its hard lend bar, even when no other row may be lifted"
has "$T/out" "lend bar: past it, acme's work only" "…keeping the lend bar refusal"
mv "$T/f-usage.keep" "$F/stub-usage"; mv "$T/p-usage.keep" "$P1/stub-usage"; rm -f "$F/usage-probe.json" "$P1/usage-probe.json"
use "$L" "10 10"; rm -f "$L/usage-probe.json"
echo '{"accounts": [{"label": "lab", "provider": "claude", "home": "~/.claude-lab", "tenant": "acme"},
  {"label": "spare", "provider": "claude", "home": "~/.claude-spare", "primary": true}],
 "tenants": {"acme": {"repos": ["acme-*"]}}}' > "$ACCOUNTS_FILE.t5"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t5" A allowed "$PR/acme-one")" 1 "a registry with no row for the default dir: the default dir is still refused a tenant's repo"
has "$T/out" "acme-one is off this login (no row): it is acme's" "…named as no row's"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t5" A allowed "$PR/app")" 0 "…and allowed elsewhere"
echo '{"accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}], "tenants": {"acme": {"repos": "a*"}, "num": {"repos": 5}, "abs": {"repos": ["/x/*", "~/y"]}}}' > "$ACCOUNTS_FILE.t6"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t6" A allowed "$PR/app")" 0 "a string repos is dropped, never split into letters (a* would route app)"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t6" ACCOUNT_NOW=$WED A pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 main" "…a number and absolute entries too: no crash, nothing routed"
echo '{"accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}, {"label": "lab", "provider": "claude", "home": "~/.claude-lab", "tenant": "acme"}], "tenants": {"acme": {"repos": ["acme-*/"]}}}' > "$ACCOUNTS_FILE.t7"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t7" A allowed "$PR/acme-one")" 1 "a glob with a trailing slash is the same glob: the default dir is refused (review 2026-10-21)"
sed 's#"acme-\*/"#"./acme-*"#' "$ACCOUNTS_FILE.t7" > "$ACCOUNTS_FILE.t8"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t8" A allowed "$PR/acme-one")" 1 "…and one with a leading ./"
echo '{"accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}, {"label": "lab", "provider": "claude", "home": "~/.claude-lab", "tenant": ["acme"]}], "tenants": {"acme": {"repos": ["acme-*"]}}}' > "$ACCOUNTS_FILE.t9"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t9" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --json >/dev/null; grep -c Traceback "$T/out")" "0" "a row whose tenant is a list is no tenant's: no traceback (review 2026-10-21)"
mkdir -p "$PR/notes[old]"
echo '{"accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "tenant": "own"}, {"label": "work", "provider": "claude", "home": "~/.claude-work"}], "tenants": {"own": {"repos": ["notes[old]"]}}}' > "$ACCOUNTS_FILE.t10"
check "$(CLAUDE_CONFIG_DIR="$HOME/.claude-work" ACCOUNTS_FILE="$ACCOUNTS_FILE.t10" A allowed "$PR/notes[old]")" 1 "a literal tenant entry holding [ still refuses its folder (review 2026-10-21; a deny entry until deny-drift)"
echo '{"accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}], "tenants": {"acme": {"repos": ["acme-one"]}}}' > "$ACCOUNTS_FILE.t3"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.t3" ACCOUNT_NOW=$WED A pick --repo "$PR/acme-one" --json)" 3 "a tenant with no login: its repos run nowhere (exit 3), never on the primary"
has "$T/out" "acme-one is acme's: it runs on no login only (tenants)" "…saying so"

echo "tenants: the tenants file, its logins named there, is the whole of tenancy (2026-10-22)"
cat > "$ACCOUNTS_FILE.tf" <<'J'
{"accounts": [
  {"label": "work", "provider": "claude", "home": "~/.claude-work"},
  {"label": "lab", "provider": "claude", "home": "~/.claude-lab", "tenant": "beta"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}],
 "tenants": {"beta": {"repos": ["app"]}}}
J
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}, "bad": "not an object"}' > "$T/tenants.json"
TF() { TENANTS_FILE="$T/tenants.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_NOW=$WED A "$@"; }
check "$(TF pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 lab" "pick --repo a tenant's repo → the login the file names"
check "$(TF allowed "$PR/acme-one")" 1 "allowed: the default dir in the file's tenant's repo → exit 1"
has "$T/out" "acme-one is off main: it is acme's, which runs on lab only (tenants.json) — open it in VS Code profile lab" "…naming the file"
check "$(TF allowed "$PR/app")" 0 "the registry's own tenants and row marks are ignored beside the file"
check "$(CLAUDE_CONFIG_DIR="$L" TF allowed "$PR/acme-one")" 0 "the file's login in its tenant's repo → exit 0"
echo '{"acme": {"repos": ["acme-one"]}}' > "$T/tenants-nologin.json"
check "$(TENANTS_FILE="$T/tenants-nologin.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_NOW=$WED A allowed "$PR/acme-one")" 1 "a file tenant with no logins: its repos run nowhere"
has "$T/out" "no enabled login is acme's in tenants-nologin.json" "…saying where to name one"
ln -s "$T/nowhere.json" "$T/tenants-gone.json"
check "$(TENANTS_FILE="$T/tenants-gone.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.t" A allowed "$PR/acme-one")" 1 "a link that reads nothing, no copy: tenancy closed, the default dir refused (S7b), the registry's tenants not read instead"
has "$T/out" "acme-one is off main: tenancy does not read ($T/tenants-gone.json:" "…the refusal says why, never \"tenancy is off\""
has "$T/out" "so every repo is closed to every login until it reads — $B/account refresh --force once its drive is mounted" "…and the read that opens it"
check "$(TENANTS_FILE="$T/tenants-gone.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.t" A allowed "$PR/app")" 1 "…every repo, one no tenant ever named included"
check "$(CLAUDE_CONFIG_DIR="$F" TENANTS_FILE="$T/tenants-gone.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.t" A allowed "$PR/privy")" 1 "…and every row"
check "$(TENANTS_FILE="$T/tenants-gone.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.t" A allowed "$T/vt")" 0 "…but a folder outside the projects folder, and above none of it, holds no repo: allowed"
check "$(TENANTS_FILE="$T/tenants-gone.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_NOW=$WED A pick --repo "$PR/app" --json) $(field "['account']")" "3 None" "…pick --repo waits (exit 3), and --json stays parseable with stderr merged in (dispatch reads it so; review 2026-10-22)"
has "$T/out" "app: tenancy does not read and has no last good copy (closed until it reads)" "…naming why each row was skipped"
check "$(TENANTS_FILE="$T/tenants-gone.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 work" "…while a pick with no repo still runs"
check "$(TENANTS_FILE="$T/no-such-tenants.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.t" A allowed "$PR/cv")" 0 "no tenants key at all, no copy: tenancy off (only {} or no key turns it off)"
echo "tenancy: which tenant's logins alone may run a repo, and which are here (scope-anywhere, 2026-11-11)"
check "$(TF tenancy acme-one --json) $(field "['tenant']") $(field "['here']")" "0 acme ['lab']" "a tenant's repo with its login set up here: exit 0, naming it"
check "$(TF tenancy "$PR/acme-one" --json) $(field "['here']")" "0 ['lab']" "…by its path too"
check "$(TF tenancy acme-one --provider codex --json) $(field "['here']")" "3 []" "--provider: a tenant whose only login here is Claude's is no host for its Codex run (the build review)"
check "$(TF tenancy acme-one --provider claude --json) $(field "['here']")" "0 ['lab']" "…and is for its Claude run"
check "$(TF tenancy app --json) $(field "['tenant']")" "4 None" "a repo no tenant of the file holds: exit 4 (the registry's own tenants not read beside the file)"
check "$(TENANTS_FILE="$T/tenants-nologin.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" A tenancy acme-one --json) $(field "['here']")" "3 []" "a tenant whose logins name none here: exit 3"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["accounts"].append({"label": "acct-gone", "provider": "claude", "home": "~/.claude-acct-gone"}); json.dump(d, open(sys.argv[1] + ".gone", "w"))' "$ACCOUNTS_FILE.tf"
echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-gone"]}}' > "$T/tenants-acct-gone.json"
check "$(test -d "$HOME/.claude-acct-gone" && echo there || echo absent) $(TENANTS_FILE="$T/tenants-acct-gone.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf.gone" A tenancy acme-one)" "absent 3" "a tenant login whose home is not set up on this machine is not here: exit 3"
has "$T/out" "acme-one is acme's: it runs on acct-gone only, and none of them is set up and signed in here" "…saying so"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["accounts"].append({"label": "acct-bare", "provider": "claude", "home": "~/.claude-acct-bare"}); json.dump(d, open(sys.argv[1] + ".bare", "w"))' "$ACCOUNTS_FILE.tf"
mkdir -p "$HOME/.claude-acct-bare"
echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-bare"]}}' > "$T/tenants-acct-bare.json"
check "$(TENANTS_FILE="$T/tenants-acct-bare.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf.bare" A tenancy acme-one)" 3 "a tenant login whose home is there but never signed in is not here: exit 3, as pick's login guard says (the build review, round 2)"
rmdir "$HOME/.claude-acct-bare"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}, "acct-dup": {"repos": ["acme-one"], "logins": ["work"]}}' > "$T/tenants-dup.json"
check "$(TENANTS_FILE="$T/tenants-dup.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" A tenancy acme-one --json) $(field "['tenant']")" "4 None" "a repo two tenants hold: exit 4, as every pick there refuses (the build review, round 2)"
has "$T/out" "is held by more than one tenant" "…saying so"
touch "$L/logged-out.json"
check "$(TF tenancy acme-one)" 3 "a Claude login marked logged out is not here: exit 3"
rm -f "$L/logged-out.json"
check "$(TENANTS_FILE="$T/tenants-gone.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" A tenancy acme-one)" 4 "a tenants link that reads nothing: no tenancy names it, exit 4 (a gate refuses, never fails open)"
has "$T/out" "acme-one: tenancy does not read" "…saying why"
check "$(TF tenancy no-such-repo)" 4 "an argument that names no repo: exit 4"
printf '{"repos": {"acme-one": {}}, "scopes": {"acs": {"file": "a.code-workspace", "repos": ["acme-one"], "confidential": true, "fence": "logins", "login": "SL"}}}\n' > "$T/scoped-tf.json"
check "$(sed 's/"SL"/"lab"/' "$T/scoped-tf.json" > "$T/scoped-tf1.json"; CLAUDE_REPOS_JSON="$T/scoped-tf1.json" TF tenancy acme-one --json) $(field "['here']")" "0 ['lab']" \
  "a scope's \`login\` that is the tenant's login here: still here"
check "$(sed 's/"SL"/"main"/' "$T/scoped-tf.json" > "$T/scoped-tf2.json"; CLAUDE_REPOS_JSON="$T/scoped-tf2.json" TF tenancy acme-one --json) $(field "['here']")" "3 []" \
  "a scope whose \`login\` is another row: the tenant's login is no host for it, as pick runs it on that row alone (exit 3)"
cp "$T/tenants.json" "$T/tenants-drive.json"; ln -s "$T/tenants-drive.json" "$T/tenants-link.json"
check "$(CLAUDE_CONFIG_DIR="$F" TENANTS_FILE="$T/tenants-link.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" A allowed "$PR/acme-one")" 1 "a link that reads: a secondary is refused the tenant's repo…"
check "$(test -f "$T/.tenants-link.json.last" && echo kept)" "kept" "…and the good read is copied beside the link"
rm "$T/tenants-drive.json"
check "$(CLAUDE_CONFIG_DIR="$F" TENANTS_FILE="$T/tenants-link.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" A allowed "$PR/acme-one")" 1 "the link's drive away: the copy holds, the secondary still refused (never fail open; review 2026-10-22)"
has "$T/out" "acme-one is off work: it is acme's" "…named as the tenant's"
rm "$T/tenants-link.json"
check "$(CLAUDE_CONFIG_DIR="$F" TENANTS_FILE="$T/tenants-link.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" A allowed "$PR/acme-one")" 1 "the link removed (bootstrap.sh --config, its target away): the copy still holds (code review 2026-10-22)"
echo "the tenants file: its local copy first outside claude-host, the link under it, refresh (S4)"
mkdir -p "$T/tdrive"; cp "$T/tenants.json" "$T/tdrive/tenants.json"; ln -s "$T/tdrive/tenants.json" "$T/tenants-s4.json"
TS() { CLAUDE_CONFIG_DIR="$F" TENANTS_FILE="$T/tenants-s4.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" A "$@"; }
check "$(TS allowed "$PR/acme-one")" 1 "no copy yet: the link is read once to seed it (work refused acme's repo)"
check "$(test -f "$T/.tenants-s4.json.last" && echo kept)" "kept" "…the copy written"
echo '{"acme": {"repos": ["acme-*"], "logins": ["work"]}}' > "$T/tdrive/tenants.json"
check "$(TS allowed "$PR/acme-one")" 1 "the drive's file changed: outside claude-host the copy answers, the link unopened"
check "$(grep -c '"lab"' "$T/.tenants-s4.json.last")" 1 "…the copy as it was"
check "$(REGATTA_CLAUDE_HOST=1 TS allowed "$PR/acme-one")" 0 "under claude-host the link is read: acme is work's now"
check "$(grep -c '"work"' "$T/.tenants-s4.json.last")" 1 "…and the read refreshed the copy"
check "$(TS allowed "$PR/acme-one")" 0 "outside claude-host again: the refreshed copy answers"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$T/tdrive/tenants.json"
check "$(TS refresh)" 3 "refresh outside claude-host refuses, exit 3 (a tick without claude-host would prompt every 15 min)"
has "$T/out" "not under claude-host — the local copies stay as they are" "…saying so"
check "$(grep -c '"work"' "$T/.tenants-s4.json.last")" 1 "…the copy untouched"
check "$(TS refresh --force)" 0 "refresh --force reads the links anyway"
has "$T/out" "refresh: tenants-s4.json → .tenants-s4.json.last" "…naming the copy it wrote"
check "$(grep -c '"lab"' "$T/.tenants-s4.json.last")" 1 "…which now holds the drive's file"
echo '{"acme": {"repos": ["acme-*"], "logins": ["work"]}}' > "$T/tdrive/tenants.json"
check "$(REGATTA_CLAUDE_HOST=1 ACCOUNT_LOGINS="$T/logins-link.json" TS refresh)" 0 "refresh under claude-host (the usage tick): exit 0"
has "$T/out" "refresh: logins-link.json → .logins-link.json.last" "…the logins file's copy too"
check "$(grep -c '"work"' "$T/.tenants-s4.json.last")" 1 "…and the tenants copy follows the drive"
rm "$T/tdrive/tenants.json"
check "$(REGATTA_CLAUDE_HOST=1 TS refresh)" 1 "refresh with the drive away: exit 1…"
has "$T/out" "did not read" "…saying so"
has "$T/out" ".tenants-s4.json.last holds as it was" "…and the copy holds"
check "$(TS allowed "$PR/acme-one")" 0 "…which still answers (work's)"
sc() { TENANTS_FILE="$T/tenants-s4.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_LOGINS="$T/no-logins.json" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_sc", sys.argv[1]).load_module()
for t in a.stale_copies(): print(t[1], t[2])' "$B/account" 2>&1; }
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$T/tdrive/tenants.json"
check "$(sc)" "" "doctor: a copy that differs from the file but was refreshed within 30 min: nothing yet (the next tick takes it)"
python3 -c 'import os,sys,time; t=time.time()-2*3600; os.utime(sys.argv[1],(t,t))' "$T/.tenants-s4.json.last"
check "$(sc)" "fix the hooks read .tenants-s4.json.last, which differs from tenants-s4.json (last refreshed 2 h ago)" "…differing and 2 h old: a fix (the tick is not refreshing it through claude-host)"
cp "$T/tdrive/tenants.json" "$T/.tenants-s4.json.last"; python3 -c 'import os,sys,time; t=time.time()-2*3600; os.utime(sys.argv[1],(t,t))' "$T/.tenants-s4.json.last"
check "$(sc)" "" "…the same content however old: nothing (an unchanged file is never refreshed outside claude-host)"
rm "$T/.tenants-s4.json.last"
check "$(sc)" "fix no local copy of tenants-s4.json: the hooks open the link, which an ungranted app blocks on" "…no copy at all: a fix"
echo "a plain tenants file, or a link outside any drive, reads as it is outside claude-host (S4 finish review)"
printf '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$T/tenants-plain.json"
TP() { CLAUDE_CONFIG_DIR="$F" TENANTS_FILE="$T/tenants-plain.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" A "$@"; }
check "$(TP allowed "$PR/acme-one")" 1 "a plain file naming acme for lab: work refused"
echo '{}' > "$T/tenants-plain.json"
check "$(TP allowed "$PR/acme-one")" 0 "…the file edited to {} ends tenancy at once, the copy notwithstanding"
check "$(TP refresh)" 0 "refresh over a plain file needs no claude-host: exit 0, not 3"
printf '{"acme": {"repos": ["acme-*"], "logins": ["work"]}}' > "$T/.tenants-s4.json.last"
check "$(TS allowed "$PR/acme-one")" 0 "a link into the drive: the copy answers (work's)"
check "$(REGATTA_DRIVE_ROOTS="$T/elsewhere" TS allowed "$PR/acme-one")" 1 "a link outside every drive root reads the link itself (lab's now, work refused)"
check "$(CLAUDE_UNATTENDED=1 TS refresh --force)" 3 "refresh --force refuses an unattended caller (a person's yes; AGENTS.md Traps)"
has "$T/out" "this run is unattended" "…saying so"
echo "the budgets key: refresh links it beside the tenants link's target (budgets-link, 2026-11-01)"
mkdir -p "$T/bdrive" "$T/bl"; echo '{}' > "$T/bdrive/tenants.json"; echo '{"_note": "the owner'"'"'s"}' > "$T/bdrive/budgets.json"
ln -s "$T/bdrive/tenants.json" "$T/bl/tenants.json"; BD="$(cd "$T/bdrive" && pwd -P)"   # the target as realpath reads it
BL() { TENANTS_FILE="$T/bl/tenants.json" ACCOUNT_BUDGETS="${BLB:-$T/bl/budgets.json}" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_LOGINS="$T/no-logins.json" A "$@"; }
bd() { TENANTS_FILE="$T/bl/tenants.json" ACCOUNT_BUDGETS="$T/bl/budgets.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_LOGINS="$T/no-logins.json" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_bl", sys.argv[1]).load_module()
for t in a.stale_copies():
    if "budgets" in t[2]: print(t[1], t[2])' "$B/account" 2>&1; }
bdfix() { TENANTS_FILE="$T/bl/tenants.json" ACCOUNT_BUDGETS="$T/bl/budgets.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_LOGINS="$T/no-logins.json" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_blf", sys.argv[1]).load_module()
for t in a.stale_copies():
    if "budgets" in t[2]: print(t[3] or "none")' "$B/account" 2>&1; }
check "$(bd)" "fix budgets.json: no link; refresh links it to $BD/budgets.json (until then the hooks judge by the registry's ceilings alone)" \
  "doctor: no budgets key, a tenants link, a budgets.json beside its target: refresh would link it"
check "$(BL refresh)" 3 "outside claude-host refresh refuses before it makes the link (the sibling is in the drive)…"
check "$(test -L "$T/bl/budgets.json" || test -e "$T/bl/budgets.json" || echo none)" "none" "…and makes none"
check "$(CLAUDE_UNATTENDED=1 BL refresh --force) $(test -L "$T/bl/budgets.json" || test -e "$T/bl/budgets.json" || echo none)" "3 none" \
  "an unattended --force refuses before the link too"
check "$(BL refresh --force) $(readlink "$T/bl/budgets.json")" "0 $BD/budgets.json" "a person's --force outside claude-host makes it"
rm -f "$T/bl/budgets.json" "$T/bl/.budgets.json.last"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh)" 0 "under claude-host (the usage tick) refresh makes the link: exit 0"
check "$(readlink "$T/bl/budgets.json")" "$BD/budgets.json" "…to the budgets.json beside the tenants link's target"
has "$T/out" "refresh: budgets.json linked to $BD/budgets.json, beside tenants.json's target" "…saying so"
has "$T/out" "refresh: budgets.json → .budgets.json.last" "…and the same pass copies it for the hooks"
if [ "$(id -u)" != 0 ]; then   # root writes through a read-only folder
  rm "$T/bl/budgets.json"; chmod a-w "$T/bl"
  check "$(REGATTA_CLAUDE_HOST=1 BL refresh)" 1 "a link refresh cannot write: exit 1…"
  has "$T/out" "refresh: budgets.json not linked to $BD/budgets.json" "…naming it"
  chmod u+w "$T/bl"; check "$(REGATTA_CLAUDE_HOST=1 BL refresh)" 0 "…and the next pass makes it"
fi
check "$(bd)" "" "doctor: the link made and its copy fresh: quiet"
echo '{"_note": "kept"}' > "$T/elsewhere-budgets.json"; rm "$T/bl/budgets.json"; ln -s "$T/elsewhere-budgets.json" "$T/bl/budgets.json"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(readlink "$T/bl/budgets.json")" "0 $T/elsewhere-budgets.json" "an existing link is kept, wherever it leads"
check "$(bd)" "info budgets.json links to $T/elsewhere-budgets.json, not to the budgets.json beside tenants.json's target ($BD/budgets.json); refresh never replaces a link" \
  "doctor: a link away from the tenants link's target (the tenants key relinked) is named"
rm "$T/bl/budgets.json"; ln -s "$T/gone/budgets.json" "$T/bl/budgets.json"
check "$(bd)" "info budgets.json links to $T/gone/budgets.json, which is not there, outside the folder of tenants.json's target (the vault moved, or a drive of its own away): the hooks hold its last copy, and refresh keeps the link" \
  "doctor: a dead link outside the sibling's folder while the sibling reads (the vault moved, or the owner's own drive away): info…"
check "$(bdfix)" "rm $T/bl/budgets.json && $B/account refresh --force   (refresh links it again to $BD/budgets.json)" "…offering the rm refresh follows with the sibling's link"
mkdir -p "$T/gone"
check "$(bd)" "fix budgets.json links to $T/gone/budgets.json, which is not there, outside the folder of tenants.json's target (the vault moved, or a drive of its own away): the hooks hold its last copy, and refresh keeps the link" \
  "  …a fix once its folder is there: the vault moved, and the copy holds the cap only until a person relinks"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -f "$T/bl/.budgets.json.last" && echo kept || echo gone)" "1 kept" \
  "  …and refresh keeps the copy while a sibling reads: a vault move never drops a tightening cap (budgets-edges' /finish review)"
has "$T/out" "holds as it was (a budgets.json reads beside tenants.json's target: the vault moved" "  …saying why, and where the relink is"
rmdir "$T/gone"
mv "$T/bdrive/budgets.json" "$T/bdrive/budgets.json.away"
check "$(bd)" "info budgets.json links to $T/gone/budgets.json, whose folder is not there (the drive away?): the hooks hold its last copy, and the link reads again once it mounts" \
  "doctor: a link whose folder is away and no sibling reads gets no rm (it would drop the key and the hooks' copy)"
check "$(bdfix)" "none" "…no rm offered"
mv "$T/bdrive/budgets.json.away" "$T/bdrive/budgets.json"
rm "$T/bl/budgets.json"; echo '{"_note": "plain"}' > "$T/bl/budgets.json"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -L "$T/bl/budgets.json" && echo link || cat "$T/bl/budgets.json")" '0 {"_note": "plain"}' \
  "an existing plain file is kept (a host with no drive)"
check "$(bd)" "" "doctor: quiet on a plain file"
rm -f "$T/bl/budgets.json" "$T/bl/.budgets.json.last" "$T/bl/tenants.json"; cp "$T/bdrive/tenants.json" "$T/bl/tenants.json"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -L "$T/bl/budgets.json" || test -e "$T/bl/budgets.json" || echo none)" "0 none" \
  "no tenants link (a plain tenants file): nothing made"
check "$(bd)" "" "doctor: no tenants link, nothing to say"
rm "$T/bl/tenants.json"; ln -s "$T/bdrive/tenants.json" "$T/bl/tenants.json"; mv "$T/bdrive/budgets.json" "$T/bdrive/budgets.json.away"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -L "$T/bl/budgets.json" || test -e "$T/bl/budgets.json" || echo none)" "0 none" \
  "no budgets.json beside the tenants link's target: nothing made (never a dangling link)"
check "$(bd)" "" "doctor: no sibling, nothing to say"
mv "$T/bdrive/budgets.json.away" "$T/bdrive/budgets.json"; rm "$T/bl/tenants.json"; ln -s ../bdrive/tenants.json "$T/bl/tenants.json"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(readlink "$T/bl/budgets.json")" "0 $BD/budgets.json" \
  "a relative tenants link: the budgets link is made absolute from the link's real target"
rm -f "$T/bl/budgets.json" "$T/bl/.budgets.json.last" "$T/bl/tenants.json"; mkdir -p "$T/bmid"; echo '{"_note": "not the drive'"'"'s"}' > "$T/bmid/budgets.json"
ln -s "$T/bdrive/tenants.json" "$T/bmid/tenants.json"; ln -s "$T/bmid/tenants.json" "$T/bl/tenants.json"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(readlink "$T/bl/budgets.json")" "0 $BD/budgets.json" \
  "a chained tenants link (a local link into the drive): the sibling of the last target, never the middle folder's"
mv "$T/bdrive/budgets.json" "$T/bdrive/budgets.json.away"
check "$(bd)" "info budgets.json links to $BD/budgets.json, which is not there: the hooks hold its last copy until the next refresh removes it (its folder is there, so its file was removed); put a budgets.json back there, or make the key a plain {} to drop the owner's ceilings" \
  "doctor: a budgets link that leads nowhere, with no sibling to relink: info, no rm (refresh would make nothing)"
check "$(bdfix)" "none" "…no rm offered"
echo '{}' > "$T/bdrive/budgets-new.json"; rm "$T/bl/budgets.json"; ln -s "$T/bdrive/budgets-gone.json" "$T/bl/budgets.json"; mv "$T/bdrive/budgets.json.away" "$T/bdrive/budgets.json"
check "$(bd)" "fix budgets.json links to $T/bdrive/budgets-gone.json, which is not there: the hooks hold its last copy, and refresh keeps the link" \
  "doctor: a dangling link with a sibling to relink: a fix…"
check "$(bdfix)" "rm $T/bl/budgets.json && $B/account refresh --force   (refresh links it again to $BD/budgets.json)" "…whose rm refresh follows with a link"
rm "$T/bl/budgets.json"; ln -s "$T/bdrive/budgets-new.json" "$T/bl/budgets.json"
check "$(bd)" "info budgets.json links to $T/bdrive/budgets-new.json, not to the budgets.json beside tenants.json's target ($BD/budgets.json); refresh never replaces a link
info the hooks read .budgets.json.last, which differs from budgets.json: the copy refreshes only under claude-host (the usage tick, every 15 min), so an edit reaches the hooks at its next pass" \
  "doctor: another file in the target's own folder is named too (and, outside claude-host, the copy not refreshed yet: budgets-edges)"
check "$(REGATTA_CLAUDE_HOST=1 bd)" "info budgets.json links to $T/bdrive/budgets-new.json, not to the budgets.json beside tenants.json's target ($BD/budgets.json); refresh never replaces a link" \
  "  …under claude-host, where the tick refreshes the copy, no such note"
rm "$T/bl/budgets.json" "$T/bdrive/budgets-new.json"; ln -s "$BD/budgets.json" "$T/bl/budgets.json"; mv "$T/bdrive/budgets.json" "$T/bdrive/budgets.json.away"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(readlink "$T/bl/budgets.json")" "1 $BD/budgets.json" "…and refresh keeps it (exit 1, did not read)"
has "$T/out" "and its folder is there, so its file was removed: .budgets.json.last removed, the registry's rules stand" \
  "…while its file is removed from a folder that is there, the copy goes: no stale cap in force (budgets-edges)"
check "$(test -e "$T/bl/.budgets.json.last" && echo kept || echo gone)" "gone" "  …gone from disk"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh)" 0 "  …and a later pass, the removal settled, exits 0 (the tick's exit 1 stays a real outage's)…"
has "$T/out" "budgets.json did not read" "  …"
has "$T/out" "no .budgets.json.last, the registry's rules stand" "  …says no copy holds, never that one does"
mv "$T/bdrive/budgets.json.away" "$T/bdrive/budgets.json"; rm -f "$T/bl/budgets.json" "$T/bl/.budgets.json.last"
mv "$T/bdrive/tenants.json" "$T/bdrive/tenants.json.away"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -L "$T/bl/budgets.json" || test -e "$T/bl/budgets.json" || echo none)" "1 none" \
  "a dangling tenants link (the drive away): nothing made…"
has "$T/out" "refresh: tenants.json did not read" "…the tenants half says why"
check "$(bd)" "" "doctor: a dangling tenants link makes no budgets line"
mv "$T/bdrive/tenants.json.away" "$T/bdrive/tenants.json"
mkdir -p "$T/bother"
check "$(REGATTA_CLAUDE_HOST=1 BLB="$T/bother/budgets.json" BL refresh) $(test -L "$T/bother/budgets.json" || test -e "$T/bother/budgets.json" || echo none)" "0 none" \
  "the budgets key in another folder than the tenants key (one overridden alone): never linked"
rm -f "$T/bl/budgets.json" "$T/bl/.budgets.json.last"; mkdir -p "$T/bsib"; ln -s "$T/bdrive/budgets.json" "$T/bsib/budgets.json"; echo '{}' > "$T/bsib/tenants.json"
rm "$T/bl/tenants.json"; ln -s "$T/bsib/tenants.json" "$T/bl/tenants.json"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -L "$T/bl/budgets.json" || test -e "$T/bl/budgets.json" || echo none)" "0 none" \
  "a sibling that is itself a link (it may lead into a drive the gate never judged): never linked"
BS="$(cd "$T/bsib" && pwd -P)"
check "$(bd)" "info budgets.json: no link, and refresh makes none: the budgets.json beside tenants.json's target ($BS/budgets.json) is itself a link, which refresh never follows; link the key by hand (until then the hooks judge by the registry's ceilings alone)" \
  "doctor: a sibling refresh refuses is named, never silent"
mkdir -p "$T/droot"; ln -s "$T/bdrive" "$T/droot/v"; rm "$T/bl/tenants.json"; ln -s "$T/droot/v/tenants.json" "$T/bl/tenants.json"
check "$(REGATTA_DRIVE_ROOTS="$T/droot" REGATTA_CLAUDE_HOST=1 BL refresh) $(test -L "$T/bl/budgets.json" || test -e "$T/bl/budgets.json" || echo none)" "0 none" \
  "a folder link on the way (the tenants link reads as the drive's, the sibling's real path not): never linked"
check "$(REGATTA_DRIVE_ROOTS="$T/droot" bd)" "info budgets.json: no link, and refresh makes none: tenants.json's link reads as inside a drive and a link to $BD/budgets.json would read as outside one (a folder link on the way), so the hooks would judge the two keys apart; link the key by hand to that file by a path that reads as inside a drive (until then the hooks judge by the registry's ceilings alone)" \
  "doctor: …names why, and a hand link that keeps the verdict"
mkdir -p "$T/bloc"; ln -s "$T/bdrive" "$T/bloc/v"; rm "$T/bl/tenants.json"; ln -s "$T/bloc/v/tenants.json" "$T/bl/tenants.json"
check "$(REGATTA_DRIVE_ROOTS="$T/bdrive" REGATTA_CLAUDE_HOST=1 BL refresh) $(test -L "$T/bl/budgets.json" || test -e "$T/bl/budgets.json" || echo none)" "0 none" \
  "the other way: the tenants link's text outside the drive, the sibling's real path inside it: never linked"
has "$T/out" "refresh: budgets.json not linked: tenants.json's link reads as outside a drive" "…and refresh's own log says why"
check "$(REGATTA_DRIVE_ROOTS="$T/bdrive" bd)" "info budgets.json: no link, and refresh makes none: tenants.json's link reads as outside a drive and a link to $BD/budgets.json would read as inside one (a folder link on the way), so the hooks would judge the two keys apart; relink tenants.json by its real path, which reads as a drive; refresh then links the key itself (until then the hooks judge by the registry's ceilings alone)" \
  "doctor: …names that side too"
ln -s "$T/bloc/v/budgets.json" "$T/bl/budgets.json"
check "$(REGATTA_DRIVE_ROOTS="$T/bdrive" bd)" "fix budgets.json links to $T/bloc/v/budgets.json, which reads as outside a drive while its file ($BD/budgets.json) is in one: the hooks open it outside claude-host, where an ungranted app blocks on it; relink it by its real path" \
  "doctor: a hand link whose text reads as outside a drive while its file is in one: a fix…"
check "$(REGATTA_DRIVE_ROOTS="$T/bdrive" bdfix)" "ln -sfn $BD/budgets.json $T/bl/budgets.json" "…relinking it by its real path"
rm "$T/bl/tenants.json"; ln -s "$T/bdrive/tenants.json" "$T/bl/tenants.json"; rm -f "$T/bl/budgets.json" "$T/bl/.budgets.json.last"
check "$(REGATTA_DRIVE_ROOTS="$T/elsewhere" BL refresh) $(readlink "$T/bl/budgets.json")" "0 $BD/budgets.json" \
  "a tenants link outside every drive root: refresh links it without claude-host"
echo "the budgets key: a removed source leaves no stale copy in force (budgets-edges, 2026-11-02)"
cpb="$T/bl/.budgets.json.last"
rm "$T/bl/budgets.json"; ln -s "$T/bgone/budgets.json" "$T/bl/budgets.json"; echo '{"acct-x": {"week_max": 10}}' > "$cpb"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -e "$cpb" && echo kept || echo gone)" "1 kept" \
  "a budgets link whose folder is not there (the drive away): its copy holds"
has "$T/out" "refresh: budgets.json did not read" "…and refresh says the link did not read"
if [ "$(id -u)" != 0 ]; then   # root stats through a closed folder
  mkdir -p "$T/bclosed"; ln -sfn "$T/bclosed/budgets.json" "$T/bl/budgets.json"; echo '{}' > "$T/bclosed/budgets.json"; chmod 000 "$T/bclosed"
  check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -e "$cpb" && echo kept || echo gone)" "1 kept" \
    "a budgets file that will not stat for another reason than a missing file (EACCES): no removal, the copy holds"
  chmod 755 "$T/bclosed"
fi
rm "$T/bl/budgets.json"
check "$(bd)" "fix budgets.json: no link; refresh links it to $BD/budgets.json (until then the hooks judge by the registry's ceilings alone)" \
  "doctor: a copy with no key where refresh would link a sibling is not called sourceless (refresh rewrites it)"
mv "$T/bdrive/budgets.json" "$T/bdrive/budgets.json.away"
check "$(bd)" "info .budgets.json.last is a copy with no budgets.json to come from: no hook reads it, and the next refresh removes it" \
  "doctor: a copy whose key is gone is named"
check "$(BL refresh) $(test -e "$cpb" && echo kept || echo gone)" "3 kept" "outside claude-host refresh still refuses, and the copy stays (no Drive link opened)"
check "$(REGATTA_CLAUDE_HOST=1 BL refresh) $(test -e "$cpb" && echo kept || echo gone)" "0 gone" "under claude-host refresh removes a copy whose key is gone"
has "$T/out" "refresh: budgets.json is not there; .budgets.json.last removed, the registry's rules stand" "…saying so"
check "$(bd)" "" "doctor: then quiet"
mv "$T/bdrive/budgets.json.away" "$T/bdrive/budgets.json"
cat > "$T/blrace.py" <<'PY2'
import os, sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_race", sys.argv[1]).load_module()
real = a.budgets_candidate
def racing():   # another refresh, or a person, makes the key between the check and the symlink
    got = real()
    print("candidate", got[0])
    os.symlink(sys.argv[2], str(a.BUDGETS))
    return got
a.budgets_candidate = racing
print(a.link_budgets(), os.readlink(str(a.BUDGETS)))
os.unlink(str(a.BUDGETS))
a.budgets_candidate = real
def no_scratch(text):
    raise OSError("no scratch")
a.link_judged = no_scratch
print(a.link_budgets())
os.symlink(os.path.join(os.path.dirname(os.path.realpath(str(a.TENANTS))), "budgets.json"), str(a.BUDGETS))
a.drive_link = lambda p: False   # the key's text reads as outside a drive, so the split check asks the scratch link
print(a.budgets_link_state())
PY2
check "$(TENANTS_FILE="$T/bl/tenants.json" ACCOUNT_BUDGETS="$T/bl/budgets.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tf" ACCOUNT_LOGINS="$T/no-logins.json" python3 "$T/blrace.py" "$B/account" "$T/theirs.json" 2>&1)" \
  "candidate $BD/budgets.json
(None, 0) $T/theirs.json
('refresh: budgets.json not linked: a link to $BD/budgets.json could not be judged against the drive roots (no scratch); the next pass tries again', 0)
[('-', 'info', 'budgets.json links to $BD/budgets.json, whose drive verdict could not be judged (no scratch); doctor tries again at its next run', None)]" \
  "link_budgets: a key made meanwhile (FileExistsError) stands, theirs; a scratch link that cannot be made is said, and the next pass tries; doctor's split check says it too"
rm -f "$T/bl/tenants.json" "$T/bl/.tenants.json.last" "$T/bl/budgets.json" "$T/bl/.budgets.json.last"
ACCOUNT_LOGINS="$T/logins-link.json" python3 - "$B/account" "$T" > "$T/s4f.out" 2>&1 <<'PY2'
import json, os, sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_s4f", sys.argv[1]).load_module()
T = sys.argv[2]
last = os.path.join(T, ".logins-link.json.last")
os.remove(last)
a.load_logins(keep=False)
print("keep=False writes no copy:", not os.path.exists(last))
a.save_logins(a.logins_path(), {"lab": {"email": "q@example.com"}})
print("save_logins keeps the copy:", sorted(json.load(open(last))["logins"]))
PY2
check "$(cat "$T/s4f.out")" "keep=False writes no copy: True
save_logins keeps the copy: ['lab']" "doctor's read leaves the logins copy for stale_copies to judge; setup's write updates it"
mkdir -p "$T/cfg6/lighthouse"; printf '{"logins": {"work": {"email": "y@example.com"}}}' > "$T/cfg6/lighthouse/.logins.json.last"
check "$(env -u ACCOUNT_LOGINS REGATTA_CONFIG="$T/cfg6" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_s6", sys.argv[1]).load_module()
print(a.load_logins(local=True)[1], a.load_logins()[1])' "$B/account" 2>&1)" "{'work': {'email': 'y@example.com'}} {}" \
  "the logins link removed (bootstrap.sh --config, the drive away): a hook's reader keeps its copy; a person's read has none"
echo '{"acme": {"repos": ["acme-*"], "logins": ["work"]}}' > "$T/tdrive/tenants.json"
printf '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$T/.tenants-s4.json.last"
check "$(TENANTS_FILE="$T/tenants-s4.json" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_s8", sys.argv[1]).load_module()
hook = a.read_tenants_file()["acme"]["logins"]
a.READ_LINKS = True
print(hook, a.read_tenants_file()["acme"]["logins"], open(sys.argv[2]).read().count("lab"))' "$B/account" "$T/.tenants-s4.json.last" 2>&1)" "['lab'] ['work'] 1" \
  "doctor and setup read the link (work's), the hooks the copy (lab's), and doctor's read leaves the copy it judges"
rm "$T/ldrive/logins.json"
check "$(REGATTA_CLAUDE_HOST=1 ACCOUNT_LOGINS="$T/logins-link.json" TS refresh)" 1 "a dangling logins link (the drive away): refresh exits 1, as for the tenants file"
has "$T/out" "logins-link.json did not read" "…saying so"
cat > "$ACCOUNTS_FILE.tg" <<'J'
{"accounts": [
  {"label": "work", "provider": "claude", "home": "~/.claude-work", "tenant": "acme"},
  {"label": "lab", "provider": "claude", "home": "~/.claude-lab"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}]}
J
echo '{"acme": {"repos": ["acme-*"], "logins": "lab"}}' > "$T/tenants-str.json"
check "$(CLAUDE_CONFIG_DIR="$L" TENANTS_FILE="$T/tenants-str.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tg" A allowed "$PR/acme-one")" 0 "a string logins is one label: lab runs acme's repo"
check "$(CLAUDE_CONFIG_DIR="$F" TENANTS_FILE="$T/tenants-str.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.tg" A allowed "$PR/acme-one")" 1 "a row the registry marks acme's but the file leaves out is refused it"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tg" A allowed "$PR/app"; test -e "$ACCOUNTS_FILE.tg.tenants" || echo none)" "0
none" "a fixture registry reads its own tenants file, never the live key"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$(cfg_own lighthouse/tenants.json)"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.tg" A allowed "$PR/acme-one")" 0 "…the live key written: a fixture still ignores it (review 2026-10-23: the old case passed with no live file)"
cp "$ACCOUNTS_FILE.tg" "$(cfg_own lighthouse/accounts.json)"
check "$(ACCOUNTS_FILE="$(cfg_own lighthouse/accounts.json)" A allowed "$PR/acme-one")" 1 "ACCOUNTS_FILE naming the live key (bootstrap.sh's account check) is no fixture: the live tenancy holds"
has "$T/out" "(tenants.json)" "…read from the live tenants file"
rm -f "$(cfg_own lighthouse/tenants.json)" "$(cfg_own lighthouse/.tenants.json.last)" "$(cfg_own lighthouse/accounts.json)"
python3 - "$T/vsc-t" "$PR" <<'PY'
import json, sys
from pathlib import Path
v, pr = sys.argv[1], Path(sys.argv[2]).resolve()
(pr / "acme.code-workspace").write_text(json.dumps({"folders": [{"path": "acme-one"}, {"path": "overlay"}]}))
(pr / "plain.code-workspace").write_text(json.dumps({"folders": [{"path": "app"}]}))
json.dump({"userDataProfiles": [{"location": "pl", "name": "lab"}],
           "profileAssociations": {"workspaces": {(pr / "acme-one").as_uri(): "pl",
                                                  (pr / "acme.code-workspace").as_uri(): "__default__profile__"}}},
          open(v + "/globalStorage/storage.json", "w"))
PY
ties() { ACCOUNTS_FILE="${TIES_FILE:-$ACCOUNTS_FILE.t}" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_t", sys.argv[1]).load_module()
for t in a.tenant_ties(a.load_registry()):
    print(t[1], t[2].replace(sys.argv[2], "PR"), "|", (t[3] if len(t) > 3 else "").replace(sys.argv[2], "PR"))' "$B/account" "$(cd "$PR" && pwd -P)"; }
ties > "$T/ties"
has "$T/ties" "fix PR/acme-one is acme's, and no VS Code profile runs its panel on lab's dir" "doctor: a profile named lab with no CLAUDE_CONFIG_DIR is no tie (code --profile makes such a bare one)"
has "$T/ties" "account vscode lab" "…the fix makes the profile first"
printf '{"claudeCode.environmentVariables": [{"name": "CLAUDE_CONFIG_DIR", "value": "%s"}]}\n' "$L" > "$T/vsc-t/profiles/pl/settings.json"
ties > "$T/ties"
has "$T/ties" "ok PR/acme-one opens on VS Code profile lab, acme's login" "doctor: a tenant folder tied to the tenant's profile is ok"
has "$T/ties" "fix PR/acme-two opens on VS Code profile default, which is refused acme's repos" "…an untied one opens on the default profile: a fix"
has "$T/ties" "--profile lab PR/acme-two" "…the fix ties it with code --profile"
has "$T/ties" "fix PR/acme.code-workspace opens on VS Code profile default" "…a workspace that opens a tenant folder, on the default profile: a fix"
check "$(grep -c plain.code-workspace "$T/ties")" 0 "…a workspace with no tenant folder is not listed"
mkdir -p "$PR/acme-zone"; git init -q "$PR/acme-zone/inner"
ties > "$T/ties"
has "$T/ties" "PR/acme-zone/inner opens on VS Code profile default" "doctor: a nested repo the glob takes (\`*\` spans /) is checked too (review 2026-10-21)"
rm_own "$PR/acme-zone"
echo '{"accounts": [{"label": "far", "provider": "claude", "home": "~/.claude-far", "tenant": "beta"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}], "tenants": {"beta": {"repos": ["acme-two"]}}}' > "$ACCOUNTS_FILE.t11"
TIES_FILE="$ACCOUNTS_FILE.t11" ties > "$T/ties"
has "$T/ties" "info PR/acme-two is beta's, and no VS Code profile runs its panel on far's dir" "doctor: a tenant whose login has no dir on this Mac is info, not a fix (review 2026-10-21)"
rm -f "$PR/acme.code-workspace" "$PR/plain.code-workspace"
unset ACCOUNT_VSCODE_USER

echo "an Orca login with no login in its dir: on the other Mac, ssh -t from the laptop, not Orca's screen (2026-10-22)"
OG="$T/orca-p/acc g/home"; mkdir -p "$OG"
# ol <home> <peer alias or ""> <this host>: the line login_line gives an Orca row (the laptop is "lap")
ol() { REGATTA_LAPTOP=lap ACCOUNT_HOST="$3" ACCOUNT_CLAUDE="$T/claude" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_o", sys.argv[1]).load_module()
row = {"label": "work2", "provider": "claude", "via": "orca", "home": a.Path(sys.argv[2])}
print(a.login_line(row, sys.argv[3] or None))' "$B/account" "$1" "$2" > "$T/out" 2>&1; }
ol "$OG" server-claude lap
has "$T/out" "\`ssh -t server-claude 'CLAUDE_CONFIG_DIR='\"'\"'$OG'\"'\"' $T/claude auth login'\` from the laptop" "the peer's form: ssh -t, the dir quoted, the binary spelled out"
has "$T/out" "then ssh server-claude '$B/account orca-sync'" "…its orca-sync wrapped for the peer, typed on the laptop too"
hasnt "$T/out" "Accounts screen, or" "…and not Orca's screen as the fix"
ol "$OG" "" box
has "$T/out" "\`CLAUDE_CONFIG_DIR='$OG' $T/claude auth login\` in an \`ssh -t\` session from the laptop" "on the other Mac itself (orca-sync, doctor --local): the local command, under ssh -t"
has "$T/out" "then $B/account orca-sync" "…its orca-sync local"
ol "$OG" "" lap
has "$T/out" "in again in Orca's Accounts screen, or \`orca account add" "on the laptop: Orca's screen, as before"
ol "$T/orca-p/unsynced/home" server-claude lap
has "$T/out" "in again in Orca's Accounts screen" "a dir Orca has not made (unsynced): Orca's screen, even for the peer"

echo "doctor: the tenants file's own state, and the two silent logins mistakes (2026-10-22)"
TN="$T/tn"; mkdir -p "$TN"
tstate() { TENANTS_FILE="$1" ACCOUNTS_FILE="${2:-$ACCOUNTS_FILE.tg}" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_s", sys.argv[1]).load_module()
for t in a.tenancy_state(a.load_registry()):
    print(t[1], t[0], t[2].replace(sys.argv[2], "TN"), "|", t[3] if len(t) > 3 and t[3] else "")' "$B/account" "$TN" 2>>"$T/ts.err"; }
: > "$T/ts.err"
ln -s "$TN/away.json" "$TN/dead.json"
tstate "$TN/dead.json" > "$T/ts"
has "$T/ts" "fix - TN/dead.json reads nothing" "a link that reads nothing with no copy: a fix…"
has "$T/ts" "no last good copy — tenancy is closed: every repo is refused to every login, the default dir's included, until it reads" "…saying tenancy is closed (S7b), never off"
hasnt "$T/ts" "tenancy is off" "…not a word of off"
has "$T/ts" "--config   (relinks it" "…the fix relinks it"
has "$T/ts" "; then $B/account refresh --force" "…then reads it into the copy"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$TN/away2.json"; ln -s "$TN/away2.json" "$TN/held.json"
tstate "$TN/held.json" > "$T/ts"
check "$(cat "$T/ts")" "" "the link reads: nothing to say"
# python, not BSD date/stat: this suite runs on the public twin's ubuntu CI too (review 2026-10-23)
mtime() { python3 -c 'import os,sys; print(int(os.stat(sys.argv[1]).st_mtime))' "$1"; }
rm "$TN/away2.json"; python3 -c 'import os,sys,time; t=time.time()-3*3600; os.utime(sys.argv[1],(t,t))' "$TN/.held.json.last"
before=$(mtime "$TN/.held.json.last")
tstate "$TN/held.json" > "$T/ts"
has "$T/ts" "info - tenancy runs on the last good copy (.held.json.last, last read good 3 h old)" "the drive away, the copy holding: info naming its age"
check "$(mtime "$TN/.held.json.last")" "$before" "…and a failed read leaves the copy's mtime alone"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]},}' > "$TN/bad.json"
tstate "$TN/bad.json" > "$T/ts"
has "$T/ts" "fix - TN/bad.json does not parse" "a file that reads but does not parse: a fix…"
has "$T/ts" "| correct the JSON in " "…to correct the JSON, not to relink"
echo '{"acme": {"repos": "acme-*", "logins": ["lab"]}}' > "$TN/str.json"
tstate "$TN/str.json" > "$T/ts"
has "$T/ts" "fix - acme in str.json: its \"repos\" name nothing tenancy can match" "repos as a string: a fix, since every login may run its repos"
echo '{}' > "$TN/off.json"
tstate "$TN/off.json" > "$T/ts"
has "$T/ts" "info - tenancy is off: off.json is {}" "a file written {}: tenancy off, said as info"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}, "beta": {"repos": ["app"], "logins": ["lab", "work"]}}' > "$TN/two.json"
tstate "$TN/two.json" > "$T/ts"
has "$T/ts" 'fix lab lab is in acme'"'"'s "logins", beta'"'"'s "logins" in two.json: it is beta'"'"'s login only, and is refused acme'"'"'s repos' "a label in two tenants' logins: a fix naming the later as its owner"
has "$T/ts" "fix - acme's repos run nowhere: no enabled claude login is acme's" "…and the tenant it left with no login"
cat > "$ACCOUNTS_FILE.th" <<'J'
{"accounts": [
  {"label": "lab", "provider": "claude", "home": "~/.claude-lab"},
  {"label": "old", "provider": "claude", "home": "~/.claude-old", "enabled": false},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}]}
J
echo '{"acme": {"repos": ["acme-*"], "logins": ["lba"]}, "beta": {"repos": ["app"], "logins": ["old", "lab"]}, "gamma": {"repos": ["g"], "logins": "old"}}' > "$TN/miss.json"
tstate "$TN/miss.json" "$ACCOUNTS_FILE.th" > "$T/ts"
has "$T/ts" 'info lba lba, in the "logins" of acme in miss.json, is no enabled login: no row in accounts.json has it |' "a logins label no row has: named…"
has "$T/ts" "| correct the label in " "…the fix corrects the label"
has "$T/ts" "fix - acme's repos run nowhere: no enabled claude login is acme's" "…and its tenant, left with none, a fix"
has "$T/ts" "info old old, in the \"logins\" of beta, gamma in miss.json, is no enabled login: its row is parked |" "a parked label: named"
has "$T/ts" "fix - gamma's repos run nowhere" "…a fix for the tenant it was the only login of"
check "$(grep -c "beta's repos run nowhere" "$T/ts")" 0 "…none for beta, which has lab"
TENANTS_FILE="$TN/miss.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.th" A allowed "$PR/acme-one" >/dev/null
has "$T/out" "acme's \"logins\" in miss.json (lba) give it no enabled Claude login" "the refusal names the listed label, never asks to add it again"
has "$T/out" "(account doctor names why)" "…and sends the reader to doctor"
echo '{"beta": {"repos": ["app"], "logins": ["old", "lab"]}}' > "$TN/park.json"
tstate "$TN/park.json" "$ACCOUNTS_FILE.th" > "$T/ts"
has "$T/ts" "info old old, in the \"logins\" of beta in park.json, is no enabled login: its row is parked |" "…info while the tenant has an enabled one (a parked row is info elsewhere too)"
check "$(TENANTS_FILE="$TN/dead.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.f.on" ACCOUNT_LOGINS="$T/logins.json.d" ACCOUNT_HOST=laptop ACCOUNT_NOW=$WED A doctor --local)" 1 "doctor --local: the dead link, no copy → a problem, VS Code or not"
has "$T/out" "⚠   -: $TN/dead.json reads nothing" "…on the doctor's own lines"
check "$(TENANTS_FILE="$TN/dead.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.f.on" ACCOUNT_LOGINS="$T/no-logins.json" ACCOUNT_HOST=laptop A doctor --local)" 1 "doctor with no logins file (the drive away)…"
has "$T/out" "$TN/dead.json reads nothing" "…still names the tenants link's state (review 2026-10-23)"
check "$(grep -c Traceback "$T/ts.err")" 0 "tenancy_state never raised in these cases"

echo "the vault as a tenant (confidential-reach S7, 2026-10-26): one tenant holds it, the folders holding it hold for it, tenant set writes it"
cat > "$ACCOUNTS_FILE.vt" <<'J'
{"accounts": [
  {"label": "work", "provider": "claude", "home": "~/.claude-work"},
  {"label": "lab", "provider": "claude", "home": "~/.claude-lab"},
  {"label": "spare", "provider": "claude", "home": "~/.claude-spare"},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}]}
J
# the overlay's config with regatta/orca-deny written empty: tenancy alone refuses an unnamed Orca login
rm -rf "$T/cfg-vt"; cp -R "$REGATTA_CONFIG" "$T/cfg-vt"; : > "$T/cfg-vt/regatta/orca-deny"
mkdir -p "$T/vt"; echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$T/vt/tenants.json"
VT() { REGATTA_CONFIG="${VT_CONFIG:-$T/cfg-vt}" TENANTS_FILE="${VT_TENANTS:-$T/vt/tenants.json}" ACCOUNTS_FILE="${VT_ACCOUNTS:-$ACCOUNTS_FILE.vt}" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_NOW=$WED A "$@"; }
check "$(CLAUDE_UNATTENDED=1 VT tenant set owner --repos privy cv app --logins main spare)" 2 "tenant set refuses an unattended caller (the owner's to write)"
has "$T/out" "nothing written" "…saying so"
check "$(grep -c owner "$T/vt/tenants.json")" 0 "…the file untouched"
check "$(CLAUDE_UNATTENDED=1 VT tenant drop acme)" 2 "tenant drop refuses one too"
check "$(VT tenant set owner --repos privy cv app ./privy --logins main spare)" 0 "tenant set owner: written"
has "$T/out" "tenant owner: privy, cv, app — runs on main, spare only" "…naming what it wrote, each entry once"
has "$T/out" "refresh: tenants.json → .tenants.json.last" "…and the copy it refreshed"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(sorted(d), d["owner"]["logins"], d["acme"]["logins"])' "$T/vt/tenants.json")" \
  "['acme', 'owner'] ['main', 'spare'] ['lab']" "…beside acme's entry, kept"
check "$(python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1])), sort_keys=True), end="")' "$T/vt/tenants.json" | cmp -s - "$T/vt/.tenants.json.last" && echo same)" \
  "same" "…and the hooks' copy holds it at once"
check "$(VT tenant set other --repos zed --logins lab)" 1 "a login in another tenant already: refused (one tenant per login)"
has "$T/out" "lab is acme's login already: a login is in one tenant only" "…saying whose"
check "$(VT tenant set other --repos privy --logins work)" 1 "a repo another tenant holds: refused"
has "$T/out" "privy is owner's already" "…saying whose"
check "$(VT tenant set other --repos acme-two --logins work)" 1 "…a key another tenant's glob takes too"
check "$(VT tenant set other --repos zed --logins nobody)" 1 "a label no claude, codex or antigravity row has: refused"
has "$T/out" "nobody is no claude, codex or antigravity row of accounts.json.vt" "…naming the registry"
check "$(VT tenant set other --repos /abs --logins work; grep -c other "$T/vt/tenants.json")" "1
0" "an absolute repo entry: refused, nothing written"
ln -sfn "$T/vt/nowhere.json" "$T/vt/gone.json"
check "$(VT_TENANTS="$T/vt/gone.json" VT tenant set owner --repos privy --logins main; test -e "$T/vt/nowhere.json" && echo made)" 1 \
  "a tenants link that reads nothing: refused, never a file that drops the tenants it held"
has "$T/out" "writing would drop the tenants it holds" "…saying why"
mkdir -p "$T/vt/drive"; echo '{}' > "$T/vt/drive/tenants.json"; ln -sfn "$T/vt/drive/tenants.json" "$T/vt/linked.json"
check "$(VT_TENANTS="$T/vt/linked.json" VT tenant set owner --repos privy --logins main; test -L "$T/vt/linked.json" && echo link; grep -c privy "$T/vt/drive/tenants.json")" "0
link
1" "through a link: its target written, the link kept"
check "$(VT allowed "$PR/privy")" 0 "the default dir, a login of the vault's tenant, is allowed the vault"
check "$(CLAUDE_CONFIG_DIR="$S1" VT allowed "$PR/privy")" 0 "…and spare, its other login"
check "$(CLAUDE_CONFIG_DIR="$F" VT allowed "$PR/privy")" 1 "work, with no deny list, is refused the vault by tenancy"
has "$T/out" "privy is off work: it is owner's, which runs on spare, main only (tenants.json)" "…the tenant's line, with the way in"
has "$T/out" "or the default VS Code profile, or \`$B/account run main\` in a Terminal" "…the default dir's way in is the default profile, never one of its label"
check "$(CLAUDE_CONFIG_DIR="$F" VT allowed "$PR")" 1 "…and ~/projects, which holds the vault's tenant's repos (holds_denied, S7)"
has "$T/out" "is off work: it holds privy (owner's, tenants.json); start the session inside a repo" "…with the guard's ' is off ' and ' holds '"
check "$(CLAUDE_CONFIG_DIR="$F" VT allowed "$HOME")" 1 "…and ~ too"
check "$(CLAUDE_CONFIG_DIR="$L" VT allowed "$PR")" 1 "lab, another tenant's login, is refused that folder too"
check "$(CLAUDE_CONFIG_DIR="$S1" VT allowed "$PR")" 0 "the vault's tenant's own login may start in ~/projects"
check "$(VT allowed "$PR")" 0 "…and the default dir, its login"
check "$(VT allowed "$PR/acme-one")" 1 "the default dir is still refused acme's repo"
check "$(CLAUDE_CONFIG_DIR="$L" VT allowed "$PR/acme-one")" 0 "…which lab runs"
check "$(CLAUDE_CONFIG_DIR="$F" VT allowed "$PR/overlay")" 0 "work in a repo no tenant holds: allowed"
check "$(cd "$PR" && VT run work --version)" 1 "run work from ~/projects: refused before claude starts"
has "$T/out" "is off work: it holds privy (owner's" "…on the holds line"
VU() { CLAUDE_CONFIG_DIR="$UO/claude-profiles/p1/home" ACCOUNT_ORCA_DATA="$UO" VT "$@"; }
check "$(VU allowed "$PR/app")" 1 "an Orca login no row names is refused app, a vault-tenant repo regatta/orca-deny never named"
has "$T/out" "app is off this Orca login, which no row names yet (\`account orca-sync\` records it): it is owner's" "…by tenancy, named as the login no row names"
check "$(VU allowed "$PR/privy")" 1 "…and the vault, with regatta/orca-deny written empty"
check "$(VU allowed "$PR")" 1 "…and ~/projects"
has "$T/out" "it holds privy (owner's, tenants.json)" "…on a ' holds ' line, so a cd there is not refused"
echo '{"accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}]}' > "$ACCOUNTS_FILE.vt0"
check "$(CLAUDE_CONFIG_DIR="$T/elsewhere" VT_ACCOUNTS="$ACCOUNTS_FILE.vt0" VT allowed "$PR")" 1 "a dir no row names is refused the folder too: it is no tenant's"
vpy() { REGATTA_CONFIG="${VT_CONFIG:-$T/cfg-vt}" TENANTS_FILE="${VT_TENANTS:-$T/vt/tenants.json}" ACCOUNTS_FILE="${VT_ACCOUNTS:-$ACCOUNTS_FILE.vt}" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" python3 -c '
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_vt", sys.argv[1]).load_module()
reg = a.load_registry()
'"$1" "$B/account" "$(cd "$PR" && pwd -P)" 2>&1; }
check "$(vpy 'print([(r["label"], a.employer(r)) for r in reg["accounts"] if r["provider"] == "claude"])')" \
  "[('work', True), ('lab', True), ('spare', False), ('main', False)]" "employer(): a row refused the vault by tenancy links the work memory, as a deny list's did"
check "$(vpy 'print(a.employer(a.new_orca_row(reg, "fresh")))')" "True" "orca-sync's new row carries its routes: a login synced the first time is an employer too, with the deny lists gone"
roster='for t in a.tenancy_roster(reg): print(t[1], t[0], t[2], "|", t[3] if len(t) > 3 else "")'
vpy "$roster" > "$T/roster"
has "$T/roster" "ok - tenant owner: privy, cv, app — runs on spare, main only (tenants.json)" "doctor reports the vault's tenant"
has "$T/roster" "ok - tenant acme: acme-* — runs on lab only" "…and every other"
check "$(grep -c '^fix' "$T/roster")" 0 "…and nothing to fix once the deny lists are gone"
sed 's|"home": "~/.claude-work"}|"home": "~/.claude-work", "repos": {"deny": ["privy", "zed"]}}|' "$ACCOUNTS_FILE.vt" > "$ACCOUNTS_FILE.vt3"
VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" vpy "$roster" > "$T/roster"
has "$T/roster" "fix work work's \"repos\": {\"deny\": …} in accounts.json.vt3 is ignored since 2026-11-03" "doctor: a row still carrying repos.deny is a fix (deny-drift), never read"
has "$T/roster" "| delete the \"deny\" key from work's row in $ACCOUNTS_FILE.vt3" "…its fix deletes the key"
check "$(grep -c zed "$T/roster")" 0 "…naming no entry: none is read, so none is judged"
check "$(VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" VT allowed "$PR/zed") $(CLAUDE_CONFIG_DIR="$F" VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" VT allowed "$PR/overlay")" "0 0" \
  "…and the stale list refuses nothing: the default dir in zed's path, and work in a repo no tenant holds, are allowed"
mkdir -p "$PR/zed"
check "$(CLAUDE_CONFIG_DIR="$F" VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" VT allowed "$PR/zed") $(VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" VT limits work --cached --repo "$PR/zed" --json; field "[0]['denied']")" "0 0
None" "…from work's own dir too, in zed, which its stale list names: allowed, and limits denies it nothing"
check "$(CLAUDE_CONFIG_DIR="$F" VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" VT allowed "$PR/privy")" 1 "…nor widens anything: the vault stays off work by tenancy"
sed 's|"home": "~/.claude-spare"}|"home": "~/.claude-spare", "repos": {"deny": ["privy"]}}|' "$ACCOUNTS_FILE.vt" > "$ACCOUNTS_FILE.vt4"
check "$(CLAUDE_CONFIG_DIR="$S1" VT_ACCOUNTS="$ACCOUNTS_FILE.vt4" VT allowed "$PR/privy")" 0 "…a stale list on the vault's tenant's own login takes nothing from it"
check "$(VT_ACCOUNTS="$ACCOUNTS_FILE.vt4" VT pick --repo "$PR/privy" --json) $(field "['account']")" "0 spare" "…and pick still walks to it first"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$T/vt/acme-only.json"
VT_TENANTS="$T/vt/acme-only.json" vpy "$roster" > "$T/roster"
has "$T/roster" "fix - the vault (privy) is refused no login: no tenant holds it —" "doctor: a vault no tenant holds is a fix"
has "$T/roster" "tenant set <name> --repos privy" "…whose fix is tenant set"
echo "  a stale list naming a vault no tenant holds keeps it off (deny-drift's landing review, 2026-11-05)"
check "$(CLAUDE_CONFIG_DIR="$F" VT_TENANTS="$T/vt/acme-only.json" VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" VT allowed "$PR/privy")" 1 \
  "a row whose ignored deny list names the vault, with no tenant holding it: still refused the vault (fail closed)"
has "$T/out" "privy is off work: no tenant holds the vault here, and this row's ignored" "…on its own line, which the guard blocks on"
check "$(CLAUDE_CONFIG_DIR="$F" VT_TENANTS="$T/vt/acme-only.json" VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" VT allowed "$PR/zed")" 0 "…while every other entry of the list stays unread"
check "$(vpy 'print([a.stale_vault_deny({"repos": {"deny": [e]}}) for e in ("./privy", "privy/", "priv*", "privy", "other", "/privy")]); a.VAULT = "private/vault"; print(a.stale_vault_deny({"repos": {"deny": ["private"]}}))' | tail -2 | tr '\n' ' ')" \
  "[True, True, True, True, False, False] True " "…in every spelling the list took, a folder above the vault included (the landing's round 2)"
check "$(VT_TENANTS="$T/vt/acme-only.json" VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" vpy 'print([(r["label"], a.employer(r)) for r in reg["accounts"] if r["provider"] == "claude"])' | tail -1)" \
  "[('work', True), ('lab', False), ('spare', False), ('main', False)]" "…and work stays an employer's: its CLAUDE.md keeps the work file (lab, acme's, is free of a vault no tenant holds)"
VT_TENANTS="$T/vt/acme-only.json" VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" vpy "$roster" > "$T/roster"
has "$T/roster" "it names the vault (privy), which no tenant holds here, so the vault stays off work until one does" "…doctor says why the key still counts"
has "$T/roster" "| first $B/account tenant set <name> --repos privy" "…and its fix writes the tenant before the key goes"
check "$(VT_TENANTS="$T/vt/acme-only.json" VT_ACCOUNTS="$ACCOUNTS_FILE.vt3" ACCOUNT_LOGINS="$T/no-logins.json" VT doctor --local)" 1 "doctor --local with no logins file (the yard node)…"
has "$T/out" "work's \"repos\": {\"deny\": …} in accounts.json.vt3 is ignored since 2026-11-03" "…still names the stale row"
rm -rf "$T/cfg-od"; cp -R "$T/cfg-vt" "$T/cfg-od"; printf 'privy\ncv\n' > "$T/cfg-od/regatta/orca-deny"
VT_CONFIG="$T/cfg-od" VT_TENANTS="$T/vt/acme-only.json" vpy "$roster" > "$T/roster"
check "$(grep -c 'refused no login' "$T/roster")" 1 "…and regatta/orca-deny naming the vault changes nothing: it is read by nothing since deny-drift"
has "$T/roster" "fix - regatta/orca-deny names privy, cv and is ignored since 2026-11-03" "…doctor names the key as a fix"
has "$T/roster" "no tenant holds the vault (privy) here, so it is open to such a login" "…saying the vault it no longer holds (the landing's round 2)"
check "$(CLAUDE_CONFIG_DIR="$UO/claude-profiles/p1/home" ACCOUNT_ORCA_DATA="$UO" VT_CONFIG="$T/cfg-od" VT_TENANTS="$T/vt/acme-only.json" VT allowed "$PR/privy")" 0 \
  "…and an Orca login no row names is let into a vault no tenant holds: the key keeps nothing off it (tenancy is the wall)"
export ACCOUNT_VSCODE_USER="$T/vsc-t"
vpy 'for t in a.tenant_ties(reg): print(t[1], t[2].replace(sys.argv[2], "PR"))' > "$T/ties"
has "$T/ties" "ok PR/privy opens on VS Code profile default, owner's login" "doctor: a vault-tenant repo on the default profile is tied, the default dir being its login"
check "$(grep -c '^fix PR/privy\|^fix PR/app' "$T/ties")" 0 "…no fix for the owner's repos"
unset ACCOUNT_VSCODE_USER
gentries() { env -u CLAUDE_CONFIG_DIR REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="$T/vt/tenants.json" ACCOUNTS_FILE="$1" python3 -c '
import sys; sys.path.insert(0, sys.argv[1]); import account_guard as g; print(g.tenant_entries())' "$B/../hooks" 2>&1; }
check "$(gentries "$ACCOUNTS_FILE.vt")" "['acme-*']" "the guard's prefilter leaves out the default dir's own tenant: no subprocess on its prompts in the vault"
check "$(gentries "$T/no-such-registry.json")" "['acme-*', 'privy', 'cv', 'app']" "…a registry that does not read: every entry asked about"
check "$(echo "{\"cwd\": \"$PR/acme-one\"}" | env -u CLAUDE_CONFIG_DIR -u CLAUDE_PROJECT_DIR REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="$T/vt/tenants.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.vt" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" python3 "$B/../hooks/account_guard.py" | grep -c '"block"')" 1 "…while another tenant's repo still blocks a default-dir prompt"
mkdir -p "$T/cfg-noov/regatta" && echo '{"tenants": {"acme": {"repos": ["acme-*"]}}, "accounts": [{"label": "main", "provider": "claude", "home": "~/.claude", "primary": true}]}' > "$T/vt/regtenants.json"
check "$(VT_CONFIG="$T/cfg-noov" VT_TENANTS="$T/vt/none.json" VT_ACCOUNTS="$T/vt/regtenants.json" VT tenant set owner --repos privy --logins main; ls "$T/vt/none.json" 2>&1 | grep -c 'No such')" "1
1" "tenant set with no file refuses when the registry holds tenants: the new file would replace them"
check "$(VT tenant drop nobody)" 1 "tenant drop of a tenant the file lacks: refused"
check "$(VT tenant drop acme; grep -c acme "$T/vt/tenants.json")" "0
0" "tenant drop acme: out of the file"
hasnt "$T/out" "warning" "…no warning: acme never held the vault"
VT tenant set acme --repos acme-* --logins lab > /dev/null
check "$(VT tenant drop owner; grep -c owner "$T/vt/tenants.json")" "0
0" "tenant drop owner: out of the file"
has "$T/out" "account tenant: warning — owner held the vault (privy): no tenant holds it now" "…warning: the vault's tenant is what kept it off the work seats (S7 review)"
has "$T/out" "tenant set owner --repos privy cv app --logins main spare" "…naming the line that sets it again"
check "$(CLAUDE_CONFIG_DIR="$F" VT allowed "$PR/privy")" 0 "…and work, with no deny list, may open the vault again (the order S7 keeps: tenant first, lists after)"
VT tenant set owner --repos privy cv app --logins main spare > /dev/null
check "$(VT tenant set owner --repos cv app --logins main spare)" 0 "tenant set that leaves the vault out of its tenant: written"
has "$T/out" "account tenant: warning — owner held the vault (privy): no tenant holds it now" "…with the drop's warning, as it opens the vault the same way (S7b landing review)"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["owner"]["repos"]=["privy", 3, "_p*"]; json.dump(d, open(p,"w"))' "$T/vt/tenants.json"
check "$(VT tenant drop owner)" 0 "tenant drop of a hand-edited tenant with a non-string entry: no traceback after the write"
has "$T/out" "tenant set owner --repos privy '_p*' --logins main spare" "…its restore line quoted for the shell, the bad entry left out"

echo "tenancy that cannot be read fails closed (confidential-reach S7b, 2026-10-27)"
VT tenant set owner --repos privy cv app --logins main spare > /dev/null
ln -sfn "$T/vt/away.json" "$T/vt/closed.json"; rm -f "$T/vt/.closed.json.last"
VC() { VT_TENANTS="$T/vt/closed.json" VT "$@"; }
check "$(VC allowed "$PR/privy")" 1 "closed: the default dir, the vault's tenant's login while the file read, is refused the vault too"
check "$(CLAUDE_CONFIG_DIR="$F" VC allowed "$PR/privy")" 1 "…a work seat is refused it"
has "$T/out" "privy is off work: tenancy does not read" "…on the closed line"
check "$(CLAUDE_CONFIG_DIR="$F" VC allowed "$PR")" 1 "…and ~/projects"
has "$T/out" "is off work: it holds repos, and tenancy does not read" "…on a ' holds ' line"
check "$(CLAUDE_CONFIG_DIR="$F" VC allowed "$HOME")" 1 "…and ~"
check "$(CLAUDE_CONFIG_DIR="$UO/claude-profiles/p1/home" ACCOUNT_ORCA_DATA="$UO" VC allowed "$PR/overlay")" 1 "…an Orca login no row names, in a repo no tenant held"
check "$(cd "$PR" && VC run spare --version)" 1 "…run refuses before claude starts"
check "$(VC pick --repo "$PR/privy" --json) $(field "['account']")" "3 None" "…pick --repo waits on every row"
check "$(VT_TENANTS="$T/vt/closed.json" vpy 'print([(r["label"], a.employer(r)) for r in reg["accounts"] if r["provider"] == "claude"])' | tail -1)" \
  "[('work', True), ('lab', True), ('spare', True), ('main', True)]" "…every row is an employer's while closed: the work memory, never the private one"
check "$(VT_TENANTS="$T/vt/closed.json" vpy 'import tempfile; d=a.Path(tempfile.mkdtemp()); r=[x for x in reg["accounts"] if x["label"] == "spare"][0]
print(a.closed_row(r), a.home_memory_excluded(r, d), "--no-external-imports" in a.trust_argv(r), (d / "settings.json").exists())' | tail -1)" \
  "True None False False" "…but no write that outlives it: no claudeMdExcludes, no trust No on the owner's own login (S7b landing review)"
check "$(vpy 'r=[x for x in reg["accounts"] if x["label"] == "work"][0]; print(a.closed_row(r), "--no-external-imports" in a.trust_argv(r))' | tail -1)" \
  "False True" "…while a work seat on a file that reads still gets them"
VT_TENANTS="$T/vt/closed.json" vpy "$roster" > "$T/roster"
check "$(grep -c "tenancy unread" "$T/roster")" 0 "doctor's roster names no tenant for a closed tenancy"
check "$(VT_TENANTS="$T/vt/closed.json" vpy 'print(a.tenant_ties(reg))' | tail -1)" "[]" "…nor do the VS Code ties (one fix line, tenancy_state's, says it)"
echo '{}' > "$T/vt/empty.json"
check "$(CLAUDE_CONFIG_DIR="$F" VT_TENANTS="$T/vt/empty.json" VT allowed "$PR/privy")" 0 "a file written {}: tenancy off, explicitly (the one written way to end it)"
echo "  setup seeds the copy on a new host"
mkdir -p "$T/vt/d2"; cp "$T/vt/tenants.json" "$T/vt/d2/tenants.json"; ln -sfn "$T/vt/d2/tenants.json" "$T/vt/seed.json"; rm -f "$T/vt/.seed.json.last"
check "$(VT_TENANTS="$T/vt/seed.json" ACCOUNT_LOGINS="$T/no-logins.json" VT setup --no-record)" 1 "setup with no logins file still exits 1…"
has "$T/out" "ok  tenants: seed.json → .seed.json.last" "…after seeding the tenants copy first"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))))' "$T/vt/.seed.json.last")" "['acme', 'owner']" "…which holds the file"
rm "$T/vt/d2/tenants.json"
check "$(CLAUDE_CONFIG_DIR="$F" VT_TENANTS="$T/vt/seed.json" VT allowed "$PR/privy") $(CLAUDE_CONFIG_DIR="$S1" VT_TENANTS="$T/vt/seed.json" VT allowed "$PR/privy")" "1 0" \
  "…so with the drive away the copy holds: work refused, the tenant's login not"
VT_TENANTS="$T/vt/closed.json" ACCOUNT_LOGINS="$T/no-logins.json" VT setup --no-record > /dev/null
has "$T/out" "tenants: closed.json did not read" "setup on a host whose link never read: says so…"
has "$T/out" "tenancy is closed here until it does" "…closed, not off"
echo "  doctor names an entry two tenants both take"
mkdir -p "$PR/acme-one" && git -C "$PR/acme-one" init -q 2>/dev/null
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}, "beta": {"repos": ["*-one", "zed"], "logins": ["work"]}, "gamma": {"repos": ["zed"], "logins": ["spare"]}}' > "$T/vt/overlap.json"
VT_TENANTS="$T/vt/overlap.json" vpy 'for t in a.tenancy_state(reg): print(t[1], t[2], "|", t[3])' > "$T/ov"
has "$T/ov" "fix acme-one is in both acme's and beta's \"repos\" in overlap.json: each refuses it to the other's logins, so it runs on neither" "two globs that take one cloned repo: a fix naming it"
has "$T/ov" "fix zed is in both beta's and gamma's" "…one key in two tenants: a fix"
has "$T/ov" "| keep it in one tenant's \"repos\"" "…whose fix keeps it in one"
check "$(VT tenant set delta --repos '*-one' --logins work)" 1 "tenant set refuses a glob that takes a repo another tenant's glob takes"
has "$T/out" "acme-one is acme's already" "…naming the repo both take"
check "$(vpy 'print(a.entries_clash(["studio"], ["studio/pipeline"]), a.entries_clash(["studio/pipeline"], ["studio"]), a.entries_clash(["studio"], ["studiox"]))' | tail -1)" \
  "['studio'] ['studio/pipeline'] []" "entries_clash: a key inside another's folder clashes, as denied() refuses it to both (S7b landing review)"
check "$(vpy 'print(a.repo_keys_here() is None)' | tail -1)" "False" "repo_keys_here: a registry that reads gives keys"
echo "  the default dir outside the vault's tenant (the S7 review's third finding)"
VT tenant set owner --repos privy cv app --logins spare > /dev/null
vpy "$roster" > "$T/roster"
has "$T/roster" "info main the default dir (main) is not owner's login, which holds the vault: a session it starts in the home or the projects folder is refused" "doctor says so, as info"
check "$(VT allowed "$PR") $(VT allowed "$HOME")" "1 1" "allowed refuses the default dir there"
gq() { echo "{\"cwd\": \"$1\"}" | env -u CLAUDE_CONFIG_DIR -u CLAUDE_PROJECT_DIR REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="${2:-$T/vt/tenants.json}" ACCOUNTS_FILE="$ACCOUNTS_FILE.vt" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" python3 "$B/../hooks/account_guard.py" 2>"$T/gq.err" | grep -c '"block"'; }
check "$(gq "$PR") $(gq "$HOME")" "1 1" "…and the guard asks there now: the default dir blocked at ~/projects and ~ (was never asked)"
check "$(gq "$T/vt")" "0" "…not elsewhere"
check "$(echo "{\"cwd\": \"$PR\"}" | env -u CLAUDE_CONFIG_DIR -u CLAUDE_PROJECT_DIR REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="$T/vt/tenants.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.vt" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" python3 "$B/../hooks/account_guard.py" | python3 -c 'import json,sys; r=json.load(sys.stdin)["reason"]; print("start the session inside a repo" in r, "default VS Code profile" in r)')" \
  "True False" "…its reason passed on as it is: never the deny list's way out, the default login it is on (S7b landing review)"
VT tenant set owner --repos privy cv app --logins main spare > /dev/null
check "$(gq "$PR") $(gq "$HOME")" "0 0" "the default dir the vault's tenant's login: silent at both (no subprocess: its own tenant's entries are left out)"
check "$(gq "$PR/privy" "$T/vt/closed.json") $(gq "$PR" "$T/vt/closed.json") $(gq "$PR/overlay" "$T/vt/closed.json")" "1 1 1" "closed: the guard blocks the default dir in the vault, at ~/projects and in any repo"
has "$T/gq.err" "tenancy closed" "…saying so on stderr"
check "$(echo "{\"cwd\": \"$PR/privy\"}" | env -u CLAUDE_CONFIG_DIR -u CLAUDE_PROJECT_DIR REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="$T/vt/closed.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.vt" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" python3 "$B/../hooks/account_guard.py" | python3 -c 'import json,sys; r=json.load(sys.stdin)["reason"]; print("tenancy does not read" in r, "default VS Code profile" in r)')" \
  "True False" "…its reason passed on as it is: the read that opens it, never the deny list's way out"
check "$(gentries "$ACCOUNTS_FILE.vt" | tail -1) $(env -u CLAUDE_CONFIG_DIR REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="$T/vt/closed.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.vt" python3 -c '
import sys; sys.path.insert(0, sys.argv[1]); import account_guard as g; print(g.tenant_entries())' "$B/../hooks" 2>/dev/null)" "['acme-*'] ['*']" "the guard's entries: a closed tenancy is ['*']"

echo "a tenant's logins may name a Codex row: routing only (the owner, 2026-10-30)"
CXH="$HOME/.codex-own"; CXO="$HOME/.codex-other"; mkdir -p "$CXH" "$CXO"
for h in "$CXH" "$CXO"; do echo c@example.com > "$h/stub-email"; echo "13 10080" > "$h/stub-limits"; done
cat > "$T/mkvx.py" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
d["accounts"] += [{"label": "codex-own", "provider": "codex", "home": "~/.codex-own"},
                  {"label": "codex-other", "provider": "codex", "home": "~/.codex-other"}]
json.dump(d, open(sys.argv[2], "w"))
PYEOF
python3 "$T/mkvx.py" "$ACCOUNTS_FILE.vt" "$ACCOUNTS_FILE.vx"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$T/vt/cx.json"
VX() { CODEX_HOME="${CXRUN:-$CXH}" VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.vx" ACCOUNT_CODEX="$T/codex" VT "$@"; }
check "$(CXRUN="$CXO" VX tenant set owner --repos privy --logins main codex-own)" 0 "a Codex row with its own home can be routed independently of the caller's home"
has "$T/out" "runs on main, codex-own only" "…the selected row supplies the run's home"
check "$(VX tenant set owner --repos privy --logins main codex-own)" 0 "tenant set with a Codex label: written"
has "$T/out" "runs on main, codex-own only" "…naming it"
hasnt "$T/out" "refused to codex-own" "…and the label is not among those it refuses"
has "$T/out" "refused to work, lab, spare, codex-other" "…the other Claude and Codex rows are"
check "$(VX pick --provider codex --repo "$PR/privy" --json) $(field "['account']")" "0 codex-own" "pick --provider codex --repo a tenant's repo → the tenant's Codex login"
check "$(VX pick --provider codex --repo "$PR/privy" --json) $(field "['owns']")" "0 True" "…and it owns the repo (the vendor fence's yes)"
check "$(VX pick --provider codex --repo "$PR/acme-one" --json)" 3 "a Codex pick in another tenant's repo: every Codex row refused (acme has none)"
has "$T/out" "codex-own" "…codex-own among the rows skipped"
has "$T/out" "acme-one is acme's: it runs on no codex login only (tenants)" "…with that tenant's line, naming Codex rows alone"
hasnt "$T/out" "runs on lab" "…never the tenant's Claude login"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}, "owner": {"repos": ["privy"], "logins": ["main"]}}' > "$T/vt/cx.json"
check "$(VX pick --provider codex --repo "$PR/privy" --json)" 3 "a Codex row left out of the tenant's logins: refused the repo, no Codex login runs it"
has "$T/out" "privy is owner's: it runs on no codex login only (tenants)" "…the line naming no Codex login"
check "$(VX tenant set owner --repos privy --logins main codex-own)" 0 "…written again"
check "$(VX tenant set beta --repos zed --logins codex-own)" 1 "a Codex login in another tenant already: refused (one tenant per login)"
has "$T/out" "codex-own is owner's login already" "…saying whose"
check "$(VX tenant set beta --repos zed --logins lab)" 1 "a Claude label in another tenant: still refused"
check "$(VX tenant set beta --repos zed --logins nobody)" 1 "an unknown label: still refused"
has "$T/out" "nobody is no claude, codex or antigravity row of accounts.json.vx" "…naming the three"
echo "  doctor: a Codex login alone leaves a tenant's Claude sessions nowhere"
check "$(CXRUN="$CXO" VX tenant set solo --repos zed --logins codex-other)" 1 "tenant set with Codex labels alone: refused"
has "$T/out" "codex-other names no claude row" "…saying the Claude sessions would have nowhere to start"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["solo"]={"repos":["zed"],"logins":["codex-other"]}; json.dump(d,open(p,"w"))' "$T/vt/cx.json"
VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.vx" vpy 'for t in a.tenancy_state(reg): print(t[1], t[2], "|", t[3])' > "$T/ts"
has "$T/ts" "solo's repos run nowhere: no enabled claude login is solo's (only codex-other, a codex login" "a tenant with only a Codex login: a fix saying so"
hasnt "$T/ts" "owner's repos run nowhere" "…and the tenant with a Claude login too is not flagged"
hasnt "$T/ts" "is no enabled login" "…a Codex label is no longer 'no enabled login'"
VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.vx" vpy "$roster" > "$T/roster"
has "$T/roster" "tenant owner: privy — runs on main only (cx.json); codex: codex-own (routing only" "the roster names the Codex login apart from the Claude ones"
echo "  a Claude session is not widened: allowed, run and the guard read Claude rows alone"
check "$(CLAUDE_CONFIG_DIR="$F" VX allowed "$PR/privy")" 1 "allowed: work still refused the tenant's repo with a Codex login named"
has "$T/out" "privy is off work: it is owner's, which runs on main only (cx.json)" "…its line names the Claude login alone"
check "$(CLAUDE_CONFIG_DIR="$S1" VX allowed "$PR/privy")" 1 "…spare too (not the tenant's login)"
check "$(VX run codex-own)" 1 "run still refuses a Codex row"
check "$(VX pick --repo "$PR/privy" --json) $(field "['account']")" "0 main" "a Claude pick in the tenant's repo → its Claude login"
hasnt "$T/out" "codex-own only" "…and its skip line names no Codex login"

echo "a tenant's logins may name an Antigravity row: routing only, as a Codex one (agy-tenant, 2026-10-31)"
AGH="$HOME/agy-own/.gemini"; AGO="$HOME/agy-other/.gemini"; mkdir -p "$AGH" "$AGO"
# On Linux agy reads HOME/.gemini and ignores GEMINI_CLI_HOME, and so does run_home (agy-linux): each case points
# HOME/.gemini at the home it calls this host's, a link, so no two sections share one folder's state.
agy_on() { [ "$(uname)" != Linux ] || ln -sfn "$1" "$HOME"/.gemini; }
cat > "$T/mkva.py" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1]))
d["accounts"] += [{"label": "agy-own", "provider": "antigravity", "home": sys.argv[3]},
                  {"label": "agy-other", "provider": "antigravity", "home": "~/agy-other/.gemini"}]
json.dump(d, open(sys.argv[2], "w"))
PYEOF
python3 "$T/mkva.py" "$ACCOUNTS_FILE.vx" "$ACCOUNTS_FILE.va" "$AGH"
cat > "$T/agy-va" <<'PY'
#!/usr/bin/env python3
import json, sys
if len(sys.argv) != 7 or sys.argv[1] != "--log-file" or sys.argv[3:] != ["-p", "/quota", "--output-format", "json"]:
    sys.exit(f"bad agy argv: {sys.argv[1:]}")
print(json.dumps({"status": "completed", "command": {"name": "quota", "data": {
    "description": "Google AI Pro",
    "groups": [{"name": "Gemini Models", "buckets": [
        {"id": "g5", "name": "Five Hour Limit Remaining", "window": "5h", "disabled": False,
         "remaining_fraction": 0.9, "reset_time": "2026-10-08T01:00:00Z"},
        {"id": "gw", "name": "Weekly Limit Remaining", "window": "168h", "disabled": False,
         "remaining_fraction": 0.8, "reset_time": "2026-10-12T00:00:00Z"}]}]}}}))
PY
chmod +x "$T/agy-va"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}}' > "$T/vt/cx.json"
# These routing cases read `--cached` first on a cold cache, as the vendor fence does before the first live probe,
# where a tenant's own unread row still runs; `VA limits agy-own` below probes `$T/agy-va` and populates usage-probe.json.
VA() { agy_on "$AGH"; GEMINI_CLI_HOME="${AGRUN:-$AGH}" CODEX_HOME="$CXH" VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.va" ACCOUNT_CODEX="$T/codex" ACCOUNT_AGY="$T/agy-va" VT "$@"; }
check "$(AGRUN="$AGO" VA tenant set owner --repos privy --logins main codex-own agy-own)" 0 "an agy row with its own home can be routed independently of the caller's home"
check "$(VA tenant set owner --repos privy --logins main codex-own agy-own)" 0 "tenant set with an agy label beside the Codex one: written"
has "$T/out" "runs on main, codex-own, agy-own only" "…naming both"
has "$T/out" "refused to work, lab, spare, codex-other, agy-other" "…the other rows of every vendor are refused"
check "$(VA pick --provider antigravity --cached --repo "$PR/privy" --json) $(field "['account']")" "0 agy-own" "pick --provider antigravity --repo a tenant's repo → the tenant's agy login"
check "$(VA pick --provider antigravity --cached --repo "$PR/privy" --json) $(field "['owns'], d['env']['GEMINI_CLI_HOME'] == d['home']")" "0 True True" "…it owns the repo and points the run at that row's home"
check "$(VA pick --provider antigravity --cached --repo "$PR/acme-one" --json)" 3 "an agy pick in another tenant's repo: every agy row refused (acme has none)"
has "$T/out" "acme-one is acme's: it runs on no antigravity login only (tenants)" "…with that tenant's line, naming agy rows alone"
check "$(VA pick --provider codex --repo "$PR/privy" --json) $(field "['account']")" "0 codex-own" "…the Codex pick is unchanged beside it"
check "$(VA limits --all --cached --json) $(python3 -c "import json; print([o['label'] for o in json.load(open('$T/out')) if o['provider'] == 'antigravity'])")" "0 ['agy-own', 'agy-other']" "limits --all includes probed agy rows"
check "$(VA run agy-own)" 1 "run refuses an agy row"
VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.va" vpy "$roster" > "$T/roster"
has "$T/roster" "codex: codex-own (routing only); antigravity: agy-own (routing only)" "the roster names each routing login by its vendor"
check "$(VA tenant set beta --repos zed --logins agy-own)" 1 "an agy login in another tenant already: refused (one tenant per login)"
has "$T/out" "agy-own is owner's login already" "…saying whose"
echo "  confined: a routing login owns only part of its tenant (the owner tenant holds the vault beside the scope meant)"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own=cv)" 0 "tenant set --confine: written"
has "$T/out" "runs on main only; agy-own confined to cv" "…naming the confine"
check "$(python3 -c 'import json,sys; t=json.load(open(sys.argv[1]))["owner"]; print(t["logins"], t["confined"], "confine" in t)' "$T/vt/cx.json")" \
  "['main'] {'agy-own': ['cv']} False" "…in the tenants file as \"confined\", the label out of \"logins\" (agy-confine-fail-closed)"
check "$(VA pick --provider antigravity --cached --repo "$PR/cv" --json) $(field "['account'], d['owns']")" "0 agy-own True" "a confined login's pick in its confine: runs it, owns it"
check "$(VA pick --provider antigravity --cached --repo "$PR/privy" --json)" 3 "…the tenant's repo outside its confine: refused (the vendor fence's no)"
has "$T/out" "agy-own is confined to cv of owner's repos (tenants)" "…its skip line says why"
check "$(VA pick --repo "$PR/privy" --json) $(field "['account']")" "0 main" "the tenant's Claude login is untouched: privy still runs on main"
check "$(VA tenant set beta --repos zed --logins spare --confine agy-own=zed)" 1 "a login confined in another tenant: refused (one tenant per login)"
has "$T/out" "agy-own is owner's login already" "…saying whose"
echo "  an account older than the confine reads \"confined\" as no tenant's: refused, never the whole tenant"
# The tenants file is one file in the shared drive, read by every Mac at its own regatta main (header). The
# case runs the account of the commit that brought the first confine (#350) and of the one before it, from a
# copy of the history; a clone without that history (CI's depth-1 checkout, linux-local's one commit) says so.
R="$(cd "$B/../../.." && pwd)"
c350=$(git -C "$R" log --reverse --format=%H -S'def tenant_confine' -- modules/lighthouse/bin/account 2>/dev/null | head -1)
if [ -n "$c350" ] && git -C "$R" rev-parse -q --verify "$c350^{commit}" >/dev/null && git -C "$R" rev-parse -q --verify "$c350^" >/dev/null; then
  for old in "$c350^" "$c350"; do
    O="$T/old-$(git -C "$R" rev-parse --short "$old")"; mkdir -p "$O"
    git -C "$R" archive "$old" modules/lighthouse/bin/account modules/lighthouse/lib modules/regatta/hooks | tar -x -C "$O"
    OA() { agy_on "$AGH"; REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="$T/vt/cx.json" ACCOUNTS_FILE="$ACCOUNTS_FILE.va" GEMINI_CLI_HOME="$AGH" CODEX_HOME="$CXH" \
      ACCOUNT_CODEX="$T/codex" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_NOW=$WED python3 "$O/modules/lighthouse/bin/account" "$@" > "$T/out" 2>&1; echo $?; }
    what=$([ "$old" = "$c350" ] && echo "#350's account (the first confine)" || echo "the account before #350")
    check "$(OA pick --provider antigravity --repo "$PR/privy" --json)" 3 "$what: the confined login refused the vault's repo"
    has "$T/out" "privy is owner's" "…by tenancy, not for want of a reading (exit 3 says both)"
    check "$(OA pick --provider antigravity --repo "$PR/cv" --json)" 3 "…and its confine too: it is no tenant's there (fails closed)"
    has "$T/out" "cv is owner's" "…by tenancy"
    check "$(OA pick --repo "$PR/privy" --json) $(field "['account']")" "0 main" "…while the tenant's Claude login runs as before"
  done
  # the shape this branch replaced, on the account before #350: the label in logins owns the whole tenant
  echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "agy-own"], "confine": {"agy-own": ["cv"]}}}' > "$T/vt/cx.json"
  O="$T/old-$(git -C "$R" rev-parse --short "$c350^")"
  check "$(OA pick --provider antigravity --repo "$PR/privy" --json) $(field "['owns']")" "0 True" \
    "the first form on the account before #350: the whole tenant, the vault's repo included (why \"confined\")"
  VA tenant set owner --repos privy cv --logins main --confine agy-own=cv > /dev/null
elif [ "$(git -C "$R" rev-parse --is-shallow-repository 2>/dev/null)" = true ] || [ "$(git -C "$R" rev-list --count HEAD 2>/dev/null)" = 1 ]; then
  echo "  note: not run — a shallow or one-commit checkout holds no commit that brought tenant_confine (the Macs' check and CircleCI's full clone run it)"
else
  check "no commit with its parent" "found" "the commit that brought tenant_confine, in a clone with history (the pickaxe above no longer finds it?)"
fi
check "$(VA tenant set owner --repos privy cv --logins main)" 0 "tenant set again without --confine: written"
has "$T/out" "agy-own confined to cv" "…the confine kept"
check "$(VA tenant set owner --repos privy --logins main)" 0 "…and judged again: dropping cv from owner's --repos leaves cv open, so the confine keeps it"
has "$T/out" "agy-own confined to cv" "…kept as an open repo in the confine"
check "$(VA tenant set owner --repos privy cv --logins main --confine)" 0 "a bare --confine: written"
hasnt "$T/out" "confined" "…drops every confine"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["owner"]))' "$T/vt/cx.json")" "['logins', 'repos']" "…and the key with it"
check "$(VA pick --provider antigravity --cached --repo "$PR/cv" --json)" 3 "…so the login is no tenant's, and refused the tenant's repos"
check "$(VA tenant set owner --repos privy cv --logins main agy-own --confine agy-own=cv)" 1 "--confine on a label --logins names too: refused"
has "$T/out" "--confine names agy-own, which --logins names too" "…an older account would read --logins whole"
check "$(VA tenant set owner --repos privy cv --logins main --confine main=cv)" 1 "--confine on a Claude row: refused (a seat's guard reads its tenant whole)"
has "$T/out" "--confine names main, which --logins names too" "…(main is a login here, said first)"
check "$(VA tenant set owner --repos privy cv --logins main --confine spare=cv)" 1 "--confine on a Claude row outside --logins: refused"
has "$T/out" "--confine names spare, a claude row" "…naming why"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-other=cv)" 0 "a second agy row in another home can be confined independently"
has "$T/out" "agy-other confined to cv" "…the second login's own confinement"
VA tenant set owner --repos privy cv --logins main --confine >/dev/null
check "$(VA tenant set owner --repos privy --logins main --confine agy-own=cv)" 0 "--confine to an open repo no tenant holds: written"
has "$T/out" "agy-own confined to cv" "…naming the open repo"
echo '{"acme": {"repos": ["acme-*"], "logins": ["lab"]}, "owner": {"repos": ["privy", "cv"], "logins": ["main"]}}' > "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own=acme-one)" 1 "--confine to a repo another tenant holds: refused"
has "$T/out" "--confine agy-own: acme-one is acme's already: a confine names owner's repos and open repos only" "…saying whose"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own)" 1 "--confine with no keys: refused"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own=.)" 1 "--confine to '.': refused (it would resolve to the whole projects folder)"
has "$T/out" "is no LABEL=KEY" "…as no LABEL=KEY"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own=cv,../x)" 1 "--confine with a '..' segment: refused"
has "$T/out" "is no LABEL=KEY" "…as no LABEL=KEY"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own=cv,p*)" 1 "--confine with a glob matching the vault: refused"
has "$T/out" "a glob that matches the vault (privy) never covers it" "…naming the vault"
cp "$T/vt/cx.json" "$T/vt/cx.json.keep"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["owner"]["confined"]={"agy-own":["*"]}; json.dump(d,open(sys.argv[1],"w"))' "$T/vt/cx.json"
check "$(VA pick --provider antigravity --cached --repo "$PR/privy" --json)" 3 "a hand-written confine of '*': never covers the vault (the landing review, 2026-11-08)"
check "$(VA pick --provider antigravity --cached --repo "$PR/cv" --json) $(field "['account'], d['owns']")" "0 agy-own True" "…while it still covers the tenant's other repo"
git init -q "$PR/privy/sub"
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d["owner"]["confined"]={"agy-own":["cv","*/*"]}; json.dump(d,open(sys.argv[1],"w"))' "$T/vt/cx.json"
check "$(VA pick --provider antigravity --cached --repo "$PR/privy/sub" --json)" 3 "a hand-written confine of '*/*': never covers a repo inside the vault's folder"
check "$(VA pick --provider antigravity --cached --repo "$PR/privy/notes" --json)" 3 "…nor a plain folder inside it"
mv "$T/vt/cx.json.keep" "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own=cv,*/*)" 1 "--confine with a glob that matches a key inside the vault's folder: refused"
has "$T/out" "never covers it" "…naming the vault"
rm_own "$PR/privy/sub"
check "$(VA tenant set owner --repos privy cv --logins main --confine typo=cv)" 1 "--confine on a label no row has"
has "$T/out" "--confine names typo, which is no claude, codex or antigravity row" "…saying so"
hasnt "$T/out" "typo, a claude row" "…and never called a claude row"
echo "  confined fails closed, never open (the landing review, 2026-10-31)"
TS() { VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.va" vpy 'for t in a.tenancy_state(reg): print(t[1], t[2], "|", t[3])' > "$T/ts"; }
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confined": {"agy-own": "cv"}}}' > "$T/vt/cx.json"
check "$(VA pick --provider antigravity --cached --repo "$PR/cv" --json)" 3 "a confined value that is no list: the row confined to nothing"
has "$T/out" "agy-own is confined to nothing of owner's repos" "…saying so"
VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.va" vpy "$roster" > "$T/roster"
has "$T/roster" "antigravity: agy-own confined to nothing (routing only)" "the roster shows a confine"
TS; has "$T/ts" "agy-own's entry in owner's \"confined\" in cx.json is no list of repo keys" "…and doctor names it"
for c in '["agy-own", "cv"]' '"agy-own=cv"'; do
  echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confined": '"$c"'}}' > "$T/vt/cx.json"
  check "$(VA pick --provider antigravity --cached --repo "$PR/cv" --json)" 3 "a confined of $c: no login joins the tenant, so none runs its repos"
  TS; has "$T/ts" "owner in cx.json: its \"confined\" is no object" "…and doctor names it"
done
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "agy-own"], "confined": {"agy-own": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA pick --provider antigravity --cached --repo "$PR/privy" --json)" 3 "a label in logins and confined both, by hand: confined all the same"
TS; has "$T/ts" "agy-own is in both owner's \"logins\" and its \"confined\" in cx.json" "…and doctor says an older account gives it the tenant"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "agy-own"], "confine": {"agy-own": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA pick --provider antigravity --cached --repo "$PR/cv" --json)" 3 "the first form (#350's \"confine\" beside logins): every routing login confined to nothing"
TS; has "$T/ts" "owner's \"confine\" in cx.json is the first form" "…and doctor says to rewrite it as \"confined\""
check "$(VA tenant drop owner)" 0 "a drop of the vault's tenant in the first form"
has "$T/out" "--logins main --confine agy-own=cv" "…its restore line moves the label out of --logins into --confine, never the whole tenant"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "agy-own"], "confine": {"agy-own": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main agy-own)" 1 "a set over the first form with the label still in --logins: refused, never widened (main kept the confine)"
has "$T/out" "owner's confine for agy-own, kept from cx.json, and --logins names agy-own too" "…saying which confine"
has "$T/out" "leave agy-own out of --logins to keep it confined" "…and how to keep it"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["owner"]))' "$T/vt/cx.json")" "['confine', 'logins', 'repos']" "…nothing written"
check "$(VA tenant set owner --repos privy cv --logins main)" 0 "the same set with the label out of --logins: written"
check "$(python3 -c 'import json,sys; t=json.load(open(sys.argv[1]))["owner"]; print(t["logins"], t["confined"], "confine" in t)' "$T/vt/cx.json")" \
  "['main'] {'agy-own': ['cv']} False" "…the first form carried over as \"confined\""
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "codex-own", "agy-own"], "confine": {"agy-own": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA pick --provider codex --repo "$PR/privy" --json) $(field "['account'], d['owns']")" "0 codex-own True" \
  "the first form confines only the labels it names: the owner's own Codex beside it runs the tenant whole"
check "$(VA pick --provider antigravity --cached --repo "$PR/cv" --json)" 3 "…the label it names, confined to nothing"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "agy-own"], "confine": {"agy-own": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main agy-own --confine codex-own=cv)" 1 "an explicit --confine over the first form, its label still in --logins: refused, never widened"
has "$T/out" "agy-own is confined by owner's \"confine\" (the first form) in cx.json, and --logins names it while --confine does not" "…saying which"
check "$(VA tenant set owner --repos privy cv --logins main agy-own --confine)" 1 "…a bare --confine the same"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["owner"]))' "$T/vt/cx.json")" "['confine', 'logins', 'repos']" "…nothing written"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confine": {}}}' > "$T/vt/cx.json"
TS; hasnt "$T/ts" "is the first form" "an empty first form names no login: doctor raises nothing about it"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confined": {"main": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA tenant drop owner)" 0 "a drop of the vault's tenant with a Claude row in confined, by hand"
has "$T/out" "--logins main" "…its restore line keeps the seat in --logins"
hasnt "$T/out" "main=cv" "…and never confines it"
for e in '"confined": 7' '"confine": {"codex-own": ["cv"]}'; do
  echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "agy-own"], '"$e"'}}' > "$T/vt/cx.json"
  check "$(VA tenant drop owner)" 0 "a drop of a closed vault tenant ($e)"
  has "$T/out" "--logins main" "…its restore line keeps the seat"
  # " agy-own" as an argument: the restore line starts with the tool's own path, which a checkout named for that
  # word holds too (the agy-own-user worktree's check, 2026-11-04)
  hasnt "$T/out" " agy-own" "…and leaves the routing login it had confined to nothing out, never whole"
  hasnt "$T/out" "codex-own=" "…and never makes the loose first-form label a member"
done
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confine": {"codex-own": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main)" 1 "a set over a first form naming a label none of logins: refused, never made a member"
has "$T/out" "names codex-own, none of its \"logins\"" "…saying so"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confined": {"main": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main)" 0 "a set over a Claude row in confined: the seat kept whole, never asked to leave --logins"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["owner"]))' "$T/vt/cx.json")" "['logins', 'repos']" "…the never-read entry dropped"
echo "  a confined that does not read narrows every routing login in logins to nothing (the landing review, 2026-11-01)"
for c in '["agy-own"]' '"agy-own=cv"' '7' '{"agy-onw": ["cv"]}'; do
  echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "codex-own", "agy-own"], "confined": '"$c"'}}' > "$T/vt/cx.json"
  check "$(VA pick --provider antigravity --cached --repo "$PR/privy" --json)" 3 "a confined of $c with agy-own in logins: refused the vault's repo, never owned"
  check "$(VA pick --provider codex --repo "$PR/privy" --json)" 3 "…the Codex beside it too"
  check "$(VA pick --repo "$PR/privy" --json) $(field "['account']")" "0 main" "…while the tenant's Claude seat runs (a seat is never confined)"
done
TS; has "$T/ts" "owner in cx.json: its \"confined\" names agy-onw, no codex or antigravity row of" "…and doctor names the typo"
has "$T/ts" "so every routing login in its \"logins\" is confined to nothing" "…and what it does"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confined": {"agy-own": ["cv"], "codex-own": ["cv"]}}}' > "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main agy-own --confine codex-own=cv)" 0 "a label moved from confined to --logins, the other confine given: written"
check "$(python3 -c 'import json,sys; t=json.load(open(sys.argv[1]))["owner"]; print(t["logins"], t["confined"])' "$T/vt/cx.json")" \
  "['main', 'agy-own'] {'codex-own': ['cv']}" "…the other confine kept"
echo '{"beta": {"repos": ["zed"], "logins": ["spare"], "confined": {"main": ["zed"]}}}' > "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main)" 0 "a Claude label in another tenant's confined, never read there: no clash, written"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main", "agy-own"]}, "beta": {"repos": ["zed"], "logins": ["spare"], "confined": {"agy-own": ["zed"]}}}' > "$T/vt/cx.json"
TS; has "$T/ts" "agy-own is in owner's \"logins\", beta's \"confined\" in cx.json" "a label in one tenant's logins and another's confined: doctor says where it sits in each"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confined": {"spare": ["cv"]}}}' > "$T/vt/cx.json"
check "$(CLAUDE_CONFIG_DIR="$S1" VA allowed "$PR/cv")" 1 "a Claude row in confined, by hand: never read, so spare is no login of owner"
TS; has "$T/ts" "spare, in owner's \"confined\" in cx.json, is a claude row" "…and doctor names it"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"], "confined": {"ghost": ["cv"]}}}' > "$T/vt/cx.json"
TS; has "$T/ts" "owner in cx.json: its \"confined\" names ghost, no codex or antigravity row of" "a confined label no row has: doctor names it"
echo '{"owner": {"repos": ["privy", "cv"], "logins": ["main"]}}' > "$T/vt/cx.json"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own=cv --confine codex-own=cv)" 0 "--confine given twice: both written"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))["owner"]["confined"]))' "$T/vt/cx.json")" "['agy-own', 'codex-own']" "…each flag adds, none replaces"
check "$(VA tenant set owner --repos privy grp --logins main --confine agy-own=grp/one)" 0 "--confine to a key inside a folder entry: covered, as denied() routes it"
check "$(VA tenant set owner --repos privy cv --logins main --confine agy-own=cv)" 0 "confined again"
check "$(VA limits agy-own --repo "$PR/privy" --cached --json) $(field "[0]['eligible'], d[0]['why']")" \
  "0 False agy-own is confined to cv of owner's repos (tenants)" "limits LABEL --repo reads the confine"
check "$(VA limits agy-own)" 0 "limits on an agy row: live probe"
check "$(VA limits agy-own --cached)" 0 "limits on an agy row: answered from its cached probe"
has "$T/out" "agy-own: 5h 10%" "…with its 5h figure"
has "$T/out" "week 20%" "…and its week figure"
rm -f "$AGH/usage-probe.json"
check "$(VA limits agy-own --cached)" 0 "limits on an agy row with no cache: answered"
has "$T/out" "agy-own: no cached probe" "…as no cached probe"
check "$(agy_on "$AGH"; GEMINI_CLI_HOME="$AGH" CODEX_HOME="$CXH" VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.va" ACCOUNT_CODEX="$T/codex" ACCOUNT_AGY="$T/no-agy" ACCOUNT_ORCA="$T/orca-c" VT limits agy-own --cached)" 0 \
  "limits on an agy row where Orca is the reader and no card is cached: answered"
has "$T/out" "agy-own: no Orca reading" "…as no Orca reading, not as a failed probe"
VA limits agy-own > /dev/null 2>&1
# limits --repos-stdin: evaluates the row once and matches single-repo limits --repo for every repo (ag-refresh-unknown)
check "$(printf '%s\n%s\n%s\n' "$PR/cv" "$PR/privy" "$PR/zed" | VA limits agy-own --cached --repos-stdin --json)" 0 \
  "limits LABEL --cached --repos-stdin --json exits 0"
cp "$T/out" "$T/batch-repos.json"
VA limits agy-own --repo "$PR/cv" --cached --json > /dev/null; cp "$T/out" "$T/one-cv.json"
VA limits agy-own --repo "$PR/privy" --cached --json > /dev/null; cp "$T/out" "$T/one-privy.json"
VA limits agy-own --repo "$PR/zed" --cached --json > /dev/null; cp "$T/out" "$T/one-zed.json"
cat > "$T/cmp-batch.py" <<'PY'
import json, sys
batch = json.load(open(sys.argv[1]))
keys = ("eligible", "why", "fence", "denied", "lends", "login")
ok = True
for repo, single_p in zip(sys.argv[2::2], sys.argv[3::2]):
    got = {k: batch[repo].get(k) for k in keys}
    want = {k: json.load(open(single_p))[0].get(k) for k in keys}
    if got != want:
        print("DIFF", repo, got, want)
        ok = False
if ok:
    print("match", batch[sys.argv[2]]["eligible"], batch[sys.argv[4]]["eligible"], batch[sys.argv[6]]["eligible"])
PY
check "$(python3 "$T/cmp-batch.py" "$T/batch-repos.json" "$PR/cv" "$T/one-cv.json" "$PR/privy" "$T/one-privy.json" "$PR/zed" "$T/one-zed.json")" \
  "match True False False" "…every repo matches single-repo limits --repo (confined cv allowed, privy and zed refused)"
check "$(printf '' | VA limits agy-own --cached --repos-stdin --json; cat "$T/out")" "0
{}" "…empty stdin prints {}"
check "$(printf 'no-such-repo-key-xyz\n' | VA limits agy-own --cached --repos-stdin --json)" 3 "…an unknown bare repo key exits 3"
check "$(VA limits agy-own --repo "$PR/cv" --repos-stdin --json)" 2 "…--repos-stdin combined with --repo exits 2"
check "$(VA limits agy-own --cached --repos-stdin)" 2 "…--repos-stdin without --json exits 2"
check "$(VA limits --all --cached --repos-stdin --json)" 2 "…--repos-stdin with --all exits 2"
mkdir -p "$PR/no-read/sub"
chmod 000 "$PR/no-read"
long_seg=$(python3 -c 'print("x" * 300)')
check "$(VA limits agy-own --repo "$PR/no-read/sub" --cached --json)" 0 \
  "…limits --repo on an unreadable parent directory (EACCES in repo_of) exits 0"
check "$(printf '%s\n%s\n%s\n' "$PR/cv" "$PR/no-read/sub" "$PR/$long_seg" | VA limits agy-own --cached --repos-stdin --json)" 0 \
  "…limits --repos-stdin tolerates EACCES and ENAMETOOLONG paths without aborting the batch"
chmod 700 "$PR/no-read" && rm_own "$PR/no-read"
# one repo whose judging raises (a symlink loop: RuntimeError from resolve() on Python 3.9) is left out of the batch,
# never every repo's verdict (the landing review of ag-refresh-unknown); a newer Python's non-strict resolve() may
# return the loop unresolved instead (traps-portable), and then it is judged: either way the good repo answers
ln -s loop-x "$PR/loop-x"
check "$(printf '%s\n%s\n' "$PR/loop-x" "$PR/cv" | VA limits agy-own --cached --repos-stdin --json)" 0 \
  "…limits --repos-stdin with a symlink-loop path among good ones exits 0"
check "$(python3 -c 'import json,sys; d=json.loads(open(sys.argv[2]).read().strip().splitlines()[-1]); print(sys.argv[1] in d, len(d) in (1, 2))' "$PR/cv" "$T/out")" "True True" \
  "…and still answers the good repo (the loop left out where judging it raises; JSON on the last line, after its stderr)"
rm -f "$PR/loop-x"
rm -f "$T/batch-repos.json" "$T/one-cv.json" "$T/one-privy.json" "$T/one-zed.json" "$T/cmp-batch.py"
check "$(VA add agy-own)" 0 "add on an agy row: nothing to add"
has "$T/out" "agy keeps its login itself; nothing to add" "…saying so"
hasnt "$T/out" "codex login" "…never the Codex sign-in line"
check "$(VA pick --provider antigravity --cached --ship agyship --repo "$PR/cv" --json) $(field "['account']")" "0 agy-own" "a ship on the confined login, in its confine"
check "$(VA pick --provider antigravity --cached --ship agyship --repo "$PR/privy" --json)" 3 "…the same ship outside its confine: moved off it, never kept on it"
check "$(VA tenant drop owner)" 0 "a drop of the vault's tenant"
has "$T/out" "--logins main --confine agy-own=cv" "…its restore line carries the confine, the label out of --logins"
python3 -c 'import json,sys; p=sys.argv[1]; json.dump({"solo": {"repos": ["zed"], "logins": ["codex-own", "agy-own"]}}, open(p, "w"))' "$T/vt/cx.json"
VT_TENANTS="$T/vt/cx.json" VT_ACCOUNTS="$ACCOUNTS_FILE.va" vpy 'for t in a.tenancy_state(reg): print(t[1], t[2], "|", t[3])' > "$T/ts"
has "$T/ts" "codex-own, a codex login, agy-own, an antigravity login: they route \`pick --provider codex\`, \`pick --provider antigravity\`" "doctor names each routing vendor, with its article"

echo "logged-out.json — S2's login road (stuck-ships S2, 2026-11-02)"
ALO_F="$T/accounts.lo.json"
cat > "$ALO_F" <<'EOF'
{"accounts": [
  {"label": "spare", "provider": "claude", "home": "~/.claude-spare",
   "rules": {"week_max": 70, "window_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}}]}
EOF
ALO() { T_AUTH_PROBES="$T/auth-probes" ACCOUNTS_FILE="$ALO_F" TENANTS_FILE="$T/no-tenants.json" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_NOW=$WED python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
lo_reset() { reset; rm -f "$P1/logged-out.json" "$S1/logged-out.json" "$P1/stub-login" "$S1/stub-login" "$T/auth-probes" "$P1/account-ships.json"; }
lo_reset; use "$S1" "10 40"; use "$P1" "10 20"
check "$(ALO logged-out --set spare)" 0 "logged-out --set writes logged-out.json"
check "$(if test -f "$S1/logged-out.json"; then echo 0; else echo 1; fi)" 0 "…file present in spare's home"
check "$(ALO logged-out --set ghost)" 1 "logged-out --set on an unknown label: refused"
check "$(ALO logged-out --json) $(field "[0]['label']")" "0 spare" "logged-out --json lists the parked row without probing"
check "$(if test -f "$T/auth-probes"; then echo 0; else echo 1; fi)" 1 "…zero auth status calls on a plain listing"
check "$(ALO pick --json) $(field "['account']")" "0 main" "a logged-out row is skipped by pick while another login has room"
has "$T/out" "logged out — skipped while another login has room" "…skipping reason named"
check "$(wc -l < "$T/probes" | tr -d ' ')" 1 "…only main was usage-probed (spare skipped unprobed)"
check "$(if test -f "$T/auth-probes"; then echo 0; else echo 1; fi)" 1 "…and zero auth status calls while another login has room"
check "$(if test -f "$S1/logged-out.json"; then echo 0; else echo 1; fi)" 0 "…logged-out.json still set on spare"
# Now main is out of room, and spare is STILL logged out (no stub-login): pick probes spare and leaves logged-out.json, refusing exit 3
rm -f "$P1/usage-probe.json" "$T/probes"; use "$P1" "10 96"
check "$(ALO pick --json)" 3 "when no other login has room and auth_status says logged out, pick refuses exit 3"
has "$T/out" "logged out (claude auth status)" "…with the auth status refusal"
check "$(wc -l < "$T/auth-probes" | tr -d ' ')" 1 "…one auth status call on spare"
check "$(wc -l < "$T/probes" | tr -d ' ')" 1 "…and spare was never usage-probed after auth status said logged out"
check "$(if test -f "$S1/logged-out.json"; then echo 0; else echo 1; fi)" 0 "…logged-out.json kept on spare"
# Even primary when marked logged out does NOT fall back to 'limits unknown' or overdraw when auth_status says logged out
lo_reset; rm -f "$P1/stub-usage"; use "$S1" "10 100"
ALO logged-out --set main >/dev/null
rm -f "$T/probes" "$T/auth-probes"
check "$(ALO pick --overdraw --json)" 3 "a logged-out primary whose auth_status says logged out refuses exit 3 (no unknown/overdraw fallback)"
check "$(if test -f "$P1/logged-out.json"; then echo 0; else echo 1; fi)" 0 "…logged-out.json kept on main"
# Probed and cleared when it is the only login with room — including on a --cached pick (1 auth status, 0 usage probes!)
lo_reset; use "$S1" "10 40"; use "$P1" "10 96"
ALO limits --all --json >/dev/null   # warm both usage caches first
ALO logged-out --set spare >/dev/null
echo spare@t > "$S1/stub-login"
rm -f "$T/probes" "$T/auth-probes"
check "$(ALO pick --cached --no-notes --json)" 3 "a claim's speculative pick (--cached --no-notes) leaves the logged-out row refused"
check "$(if test -f "$T/auth-probes"; then echo 0; else echo 1; fi)" 1 "…with no auth status call"
check "$(ALO pick --cached --json) $(field "['account']")" "0 spare" "a --cached pick probes auth_status when spare is the only one with room, clears it and picks spare"
check "$(wc -l < "$T/auth-probes" | tr -d ' ')" 1 "…one claude auth status call"
check "$(if test -f "$T/probes"; then echo 0; else echo 1; fi)" 1 "…zero usage probes on a --cached pick"
check "$(if test -f "$S1/logged-out.json"; then echo 0; else echo 1; fi)" 1 "…logged-out.json cleared"
# Torn logged-out.json fails closed until probed clean
printf '{torn' > "$S1/logged-out.json"
rm -f "$S1/stub-login" "$P1/usage-probe.json"; use "$P1" "10 20"
check "$(ALO pick --json) $(field "['account']")" "0 main" "a torn logged-out.json still parks spare while main has room"
echo spare@t > "$S1/stub-login"
check "$(ALO logged-out --probe --json) $(field "")" "0 []" "logged-out --probe clears a signed-in login's logged-out.json"
check "$(if test -f "$S1/logged-out.json"; then echo 0; else echo 1; fi)" 1 "…file unlinked by --probe"
# The requested row follows another marked row: targeted recovery must never spend its budget on that home.
lo_reset
ALO logged-out --set spare >/dev/null; ALO logged-out --set main >/dev/null
echo main@t > "$P1/stub-login"
rm -f "$T/probes" "$T/auth-probes"
check "$(ALO logged-out --label main --probe --json) $(field "")" "0 []" "label-scoped recovery clears the signed-in target after an unrelated marked row"
check "$(cat "$T/auth-probes")" "$P1" "…only the target is auth-probed; an unrelated slow row cannot starve it"
check "$(if test -f "$S1/logged-out.json"; then echo 0; else echo 1; fi) $(if test -f "$P1/logged-out.json"; then echo 0; else echo 1; fi)" "0 1" "…the unrelated marker stays and the target marker clears"
check "$(if test -f "$T/probes"; then echo 0; else echo 1; fi)" 1 "…recovery makes no usage probe"
check "$(ALO logged-out --label ghost --probe --json)" 1 "an unknown recovery label is refused, never widened to every login"
check "$(ALO logged-out --label '' --probe --json)" 1 "an empty recovery label is refused too"
lo_reset; use "$S1" "10 40"; use "$P1" "10 20"
echo spare@t > "$S1/stub-login"
# limits --all --cached never probes logged-out; limits --all (without --cached) probes and clears it
ALO logged-out --set "$S1" >/dev/null
rm -f "$T/auth-probes"
check "$(ALO limits --all --cached --json) $(field "[0]['eligible'], d[0]['logged_out']")" "0 False True" "limits --all --cached marks spare ineligible without probing auth_status"
check "$(if test -f "$T/auth-probes"; then echo 0; else echo 1; fi)" 1 "…zero auth status calls under --cached"
check "$(ALO limits --all --json) $(field "[0]['eligible'], d[0]['logged_out']")" "0 True False" "limits --all without --cached probes and clears logged-out.json"
check "$(if test -f "$S1/logged-out.json"; then echo 0; else echo 1; fi)" 1 "…file unlinked by limits --all"
# doctor runs --probe too
ALO logged-out --set spare >/dev/null
ALO doctor --local >/dev/null 2>&1
check "$(if test -f "$S1/logged-out.json"; then echo 0; else echo 1; fi)" 1 "doctor probes and clears a signed-in login's logged-out.json"
# --skip skips named labels unprobed; --ship moves off a logged-out row when another has room
lo_reset; use "$S1" "10 40"; use "$P1" "10 20"
rm -f "$T/probes"
check "$(ALO pick --skip spare --json) $(field "['account']")" "0 main" "pick --skip skips the named login unprobed"
check "$(wc -l < "$T/probes" | tr -d ' ')" 1 "…only main probed"
check "$(ALO pick --ship s2ship --json) $(field "['account']")" "0 spare" "ship pinned to spare"
ALO logged-out --set spare >/dev/null
check "$(ALO pick --ship s2ship --json) $(field "['account']")" "0 main" "a ship pinned to a logged-out row moves to main while main has room"
lo_reset

echo "agy-account-row: Antigravity quota probe and open-repo confine (2026-11-06)"
AG_HOME="$T/gemini-row/.gemini"
AG_MAIN="$T/claude-agmain"
AG_WORK="$T/claude-agwork"
mkdir -p "$AG_HOME/antigravity-cli/logs" "$AG_MAIN" "$AG_WORK" \
  "$PR/autopilot-one" "$PR/regatta" "$PR/other-open"
for d in "$PR/autopilot-one" "$PR/regatta" "$PR/other-open"; do
  [ -d "$d/.git" ] || { git -C "$d" init -q && git -C "$d" commit -q --allow-empty -m i; }
done
printf 'Info 2026-10-07T12:00:00Z Headless auth: authenticated as "acct-agy-id"\n' > "$AG_HOME/antigravity-cli/logs/agy.log"
echo acct-main-id > "$AG_MAIN/stub-login"
echo acct-work-id > "$AG_WORK/stub-login"
use "$AG_MAIN" "10 20"
use "$AG_WORK" "10 20"
AG_ACC="$T/accounts.agyrow.json"
AG_ACC_ONLY="$T/accounts.agyonly.json"
AG_TEN="$T/vt/agyrow-tenants.json"
AG_LOG="$T/agyrow-logins.json"
cat > "$AG_ACC" <<EOF
{"accounts": [
  {"label": "acct-main", "provider": "claude", "home": "$AG_MAIN", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}},
  {"label": "acct-work", "provider": "claude", "home": "$AG_WORK",
   "rules": {"week_max": 80, "window_max": 60}},
  {"label": "acct-agy", "provider": "antigravity", "home": "$AG_HOME",
   "rules": {"week_max": 70, "window_max": 50}}]}
EOF
cat > "$AG_ACC_ONLY" <<EOF
{"accounts": [
  {"label": "acct-agy", "provider": "antigravity", "home": "$AG_HOME",
   "rules": {"week_max": 70, "window_max": 50}}]}
EOF
cat > "$AG_LOG" <<'EOF'
{"logins": {
  "acct-main": {"email": "acct-main-id"},
  "acct-work": {"email": "acct-work-id"},
  "acct-agy": {"email": "acct-agy-id"}}}
EOF
echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-work"]}}' > "$AG_TEN"
cat > "$T/agy-probe" <<'PY'
#!/usr/bin/env python3
import json, os, pathlib, sys, time
if len(sys.argv) != 7 or sys.argv[1] != "--log-file" or sys.argv[3:] != ["-p", "/quota", "--output-format", "json"]:
    sys.stderr.write(f"bad agy argv: {sys.argv[1:]}\n")
    sys.exit(9)
log_file = pathlib.Path(sys.argv[2])
home = pathlib.Path(os.environ.get("GEMINI_CLI_HOME") or "")
seen_home = os.environ.get("AGY_SEEN_HOME_FILE")
if seen_home:
    pathlib.Path(seen_home).write_text(os.environ.get("HOME") or "")
log_line = os.environ.get("AGY_STUB_LOG_LINE")
if log_line:
    log_file.write_text(log_line + "\n")
calls = os.environ.get("AGY_CALLS_FILE")
if calls:
    with open(calls, "a") as f:
        f.write(f"{home}\n")
mode = (home / "stub-mode").read_text().strip() if (home / "stub-mode").is_file() else "file"
if mode == "signout":
    sys.stderr.write("Authentication required.\nPlease visit the following URL to sign in:\nhttps://accounts.example.test/auth\n")
    sys.stderr.flush()
    time.sleep(30)
    sys.exit(1)
if mode == "fail":
    sys.stderr.write("Error: backend unavailable\n")
    sys.exit(1)
sys.stdout.write((home / "stub-quota.json").read_text())
PY
chmod +x "$T/agy-probe"
ag_fixture() {
  python3 - "$AG_HOME/stub-quota.json" "$WED" "$@" <<'PY'
import datetime as dt, json, sys
out, wed, kind = sys.argv[1], int(float(sys.argv[2])), sys.argv[3]
iso = lambda d: dt.datetime.fromtimestamp(wed + d, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
if kind == "both":
    rf5, rfw, d5 = float(sys.argv[4]), float(sys.argv[5]), int(sys.argv[6])
    groups = [
        {"name": "Gemini Models", "description": "Native Gemini and Argon pool", "buckets": [
            {"id": "gemini-5h", "name": "Five Hour Limit Remaining", "description": "5-hour rolling quota",
             "window": "5h", "disabled": False, "remaining_fraction": rf5, "reset_time": iso(d5)},
            {"id": "gemini-7d", "name": "Weekly Limit Remaining", "description": "7-day rolling quota",
             "window": "168h", "disabled": False, "remaining_fraction": rfw, "reset_time": iso(345600)},
            {"id": "gemini-count", "name": "Image Generations", "window": "24h", "disabled": False, "remaining_amount": 50}]},
        {"name": "Claude and GPT models", "description": "Third-party pool", "buckets": [
            {"id": "3p-5h", "name": "Five Hour Limit Remaining", "window": "5h", "disabled": False,
             "remaining_fraction": 0.72, "reset_time": iso(7200)},
            {"id": "3p-7d", "name": "Weekly Limit Remaining", "window": "168h", "disabled": False,
             "remaining_fraction": 0.0, "reset_time": iso(345600)}]}]
elif kind == "week-only":
    groups = [{"name": "Gemini Models", "buckets": [
        {"id": "gemini-7d", "name": "Weekly Limit Remaining", "window": "168h", "disabled": False,
         "remaining_fraction": float(sys.argv[4]), "reset_time": iso(345600)}]}]
elif kind == "5h-only":
    groups = [{"name": "Gemini Models", "buckets": [
        {"id": "gemini-5h", "name": "Five Hour Limit Remaining", "window": "5h", "disabled": False,
         "remaining_fraction": float(sys.argv[4]), "reset_time": iso(7200)}]}]
else:
    groups = []
doc = {
    "conversation_id": "",
    "status": "completed",
    "response": "Quota:\n  Gemini Models\n",
    "duration_seconds": 0.14,
    "num_turns": 0,
    "usage": {"input_tokens": 0, "output_tokens": 0},
    "command": {"name": "quota", "data": {"description": "Google AI Ultra", "groups": groups}},
}
with open(out, "w") as f:
    json.dump(doc, f)
PY
}
AGR() { agy_on "$AG_HOME";
  GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$AG_ACC" TENANTS_FILE="$AG_TEN" ACCOUNT_LOGINS="$AG_LOG" \
    ACCOUNT_AGY="$T/agy-probe" AGY_CALLS_FILE="$T/agy-calls" ACCOUNT_ORCA_FILE="$T/no-orca.json" \
    ACCOUNT_ORCA_SEEN="$T/ag-orca-seen.json" T_PROBES="$T/probes" ACCOUNT_NOW=${AG_NOW:-$WED} python3 "$B/account" "$@" > "$T/out" 2>&1
  echo $?
}
ag_clean() { rm -f "$AG_HOME/usage-probe.json" "$AG_HOME/usage-probe.tried" "$AG_HOME/exhaustion.jsonl" "$AG_HOME/stub-mode" "$T/agy-calls" "$T/ag-orca-seen.json"; }

# 1. Open-repo confine: accepted, round-tripped, vault closed, held repo refused
check "$(AGR tenant set owner --repos privy 'autopilot-*' --logins acct-main --confine 'acct-agy=autopilot-*,regatta')" 0 \
  "confine with an open repo (regatta) beside the tenant's glob: accepted"
has "$T/out" "acct-agy confined to autopilot-*, regatta" "  printed in tenant set's summary"
check "$(AGR tenant set owner --repos privy 'autopilot-*' --logins acct-main)" 0 \
  "tenant set without --confine round-trips the open-repo confine"
has "$T/out" "acct-agy confined to autopilot-*, regatta" "  kept across a plain tenant set"
check "$(AGR tenant set owner --repos privy --logins acct-main)" 0 \
  "dropping autopilot-* from owner's --repos leaves it open, so the kept confine still holds"
check "$(AGR tenant set owner --repos privy 'autopilot-*' --logins acct-main --confine 'acct-agy=autopilot-*,regatta')" 0 \
  "restored owner's autopilot-* and confine"
check "$(AGR tenant set owner --repos privy 'autopilot-*' --logins acct-main --confine 'acct-agy=autopilot-*,acme-one')" 1 \
  "confine naming a repo another tenant holds (acme-one): refused"
has "$T/out" "--confine acct-agy: acme-one is acme's already: a confine names owner's repos and open repos only" "  saying whose"
check "$(AGR tenant set owner --repos privy 'autopilot-*' --logins acct-main --confine 'acct-agy=acme-*')" 1 \
  "confine naming another tenant's glob: refused"
check "$(AGR tenant set acme --repos 'acme-*' regatta --logins acct-work)" 1 \
  "another tenant claiming an open repo already in owner's confine: refused"
has "$T/out" "regatta is in owner's confine for acct-agy already" "  naming the confine it clashes with"

# 2. Quota probe from real steps.JSONOutput fixture, caching, check, email, and vendor fence on guarded regatta
ag_clean; ag_fixture both 0.80 0.84 7200
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account'], d['owns'], d.get('email')")" \
  "0 acct-agy True acct-agy-id" \
  "pick on open repo in confine: Gemini 5h 20% / week 16% (Claude/GPT week 100% ignored) → eligible, owns=True, email from logins.json"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 1 "  probed once"
check "$(AGR pick --provider antigravity --repo regatta --cached --json) $(field "['account'], d['owns']")" \
  "0 acct-agy True" "  bare repo key in confine resolves, and --cached hits usage-probe.json"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 1 "  no second agy call under --cached"
check "$(AGR pick --provider antigravity --repo "$PR/autopilot-one" --cached --json) $(field "['account'], d['owns']")" \
  "0 acct-agy True" "  tenant's own repo in confine: eligible, owns=True"
check "$(AGR pick --provider antigravity --repo "$PR/privy" --cached --json)" 3 \
  "  tenant's vault outside confine: refused"
has "$T/out" "acct-agy is confined to autopilot-*, regatta of owner's repos (tenants)" "  vault refusal names owner's repos"
check "$(AGR pick --provider antigravity --repo "$PR/other-open" --cached --json)" 3 \
  "  unlisted open repo outside confine: refused"
has "$T/out" "acct-agy is confined to autopilot-*, regatta (tenants)" "  open-repo refusal names the confine"
check "$(AGR pick --provider antigravity --cached --json)" 3 \
  "  bare pick with no --repo on a confined row: refused"
check "$(agy_on "$AG_HOME"; GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$AG_ACC_ONLY" TENANTS_FILE="$AG_TEN" ACCOUNT_LOGINS="$AG_LOG" \
  ACCOUNT_AGY="$T/agy-probe" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_ORCA_SEEN="$T/ag-orca-seen.json" ACCOUNT_NOW=$WED python3 "$B/account" check > "$T/out" 2>&1; echo $?)" 0 \
  "account check on a probed Antigravity row"
has "$T/out" "ok  acct-agy: Antigravity, Google AI Ultra; probe 0 min old" "  reports Antigravity plan and probe age"

# Guarded open repo (regatta in regatta/guarded) passes common.vendor_refusal on both warm and cold caches, and refuses the vault
cat > "$T/vr.py" <<'PY'
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import common
print(common.vendor_refusal(sys.argv[3], "antigravity", account=sys.argv[2]))
print("refused" if common.vendor_refusal(sys.argv[4], "antigravity", account=sys.argv[2]) else "allowed")
PY
printf 'cv\nprivy\nregatta\n' > "$(cfg_own regatta/guarded)"
check "$(agy_on "$AG_HOME"; GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$AG_ACC" TENANTS_FILE="$AG_TEN" ACCOUNT_LOGINS="$AG_LOG" \
  ACCOUNT_AGY="$T/agy-probe" ACCOUNT_ORCA_SEEN="$T/ag-orca-seen.json" ACCOUNT_NOW=$WED python3 "$T/vr.py" "$B/../../regatta/hooks" "$B/account" "$PR/regatta" "$PR/privy")" "None
refused" "vendor_refusal passes guarded open repo regatta in confine (warm cache), and refuses the vault"
ag_clean
check "$(agy_on "$AG_HOME"; GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$AG_ACC" TENANTS_FILE="$AG_TEN" ACCOUNT_LOGINS="$AG_LOG" \
  ACCOUNT_AGY="$T/agy-probe" ACCOUNT_ORCA_SEEN="$T/ag-orca-seen.json" ACCOUNT_NOW=$WED python3 "$T/vr.py" "$B/../../regatta/hooks" "$B/account" "$PR/regatta" "$PR/privy")" "None
refused" "  and on a cold cache before the first live probe (so harness's live _pick can run it)"
printf 'cv\nprivy\n' > "$(cfg_own regatta/guarded)"

# agy's description may be a help paragraph: no plan, and the row still answers with its windows (ev26-agy-plan, 2026-12-26)
ag_clean
python3 - "$AG_HOME/stub-quota.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["command"]["data"]["description"] = "Within each group, models share a weekly limit and a 5-hour limit. " * 5
json.dump(d, open(sys.argv[1], "w"))
PY
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account']")" "0 acct-agy" \
  "a quota answer whose description is a paragraph: the row is still picked on its windows"
check "$(python3 -c 'import json, sys; r = json.load(open(sys.argv[1]))["limits"]; print(r["plan"], r["five_hour"], r["seven_day"])' "$AG_HOME/usage-probe.json")" \
  "None 20 16" "  its plan is none, its windows are kept"
check "$(AG_ACC=$AG_ACC_ONLY; AGR check)" 0 "  account check on that row"
has "$T/out" "ok  acct-agy: Antigravity, plan ?; probe 0 min old" "  says the plan is not known, not the paragraph"
ag_clean; ag_fixture both 0.80 0.84 7200

# agy's weekly text says when it refills ("6 days, 5 hours"), which reads like the 5-hour bucket: the bucket's `window`
# names it, then its `name`, never its description (agy-week-misread, 2026-12-27). `week` and `five` are agy's shapes.
cat > "$T/agy-window.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
a = SourceFileLoader("acct_agywin", sys.argv[1]).load_module()
week = {"name": "Weekly Limit Remaining", "window": "weekly", "remaining_fraction": 0.457,
        "description": "You have used some of your weekly limit, it will fully refresh in 6 days, 5 hours.",
        "reset_time": "2027-01-02T22:14:30Z"}
five = {"name": "Five Hour Limit Remaining", "window": "5h", "remaining_fraction": 0.9,
        "description": "You have used some of your 5-hour limit, it will fully refresh in 4 hours, 46 minutes.",
        "reset_time": "2026-12-27T21:30:00Z"}
bare = {k: v for k, v in week.items() if k != "window"}
cases = {
    "pair": [week, five],
    "week": [week],
    "five-says-week": [dict(five, description="Your weekly limit refreshes in 6 days; 7-day use counts too.")],
    "window-first": [dict(week, name="Limit shared with the five hour quota")],
    "name-next": [bare],
    "text-only": [dict(bare, name="Model Limit Remaining"),
                  dict(bare, name="Model Limit Remaining", description="Part of your weekly limit.")],
}
r = a.parse_agy({"groups": [{"name": "Gemini Models", "buckets": cases[sys.argv[2]]}]}, email="acct-agy-id")
print("no window" if r is None else "%s %s" % (r["five_hour"], r["seven_day"]))
PY
agw() { python3 "$T/agy-window.py" "$B/account" "$1" 2>&1; }
check "$(agw pair)" "10 54.3" "agy's weekly and 5-hour buckets: each filed in its own window"
check "$(agw week)" "None 54.3" "  a weekly text saying \"6 days, 5 hours\" is still the week's figure"
check "$(agw five-says-week)" "10 None" "  a 5-hour bucket whose text mentions a week and days stays the 5-hour one"
check "$(agw window-first)" "None 54.3" "  \`window\` decides before a name that says otherwise"
check "$(agw name-next)" "None 54.3" "  with no \`window\`, the name decides, not the refresh time in the text"
check "$(agw text-only)" "no window" "  a description alone names no window"

# Hand-written confine clash in tenants.json: denied() still blocks at runtime, and doctor flags it
cat > "$T/ts_clash.py" <<'PY'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("acct_agts", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("acct_agts", ld)); ld.exec_module(m)
reg = m.load_registry()
print(any(sys.argv[2] in t[2] for t in m.tenancy_state(reg)))
PY
cp "$AG_TEN" "$AG_TEN.bak"
cat > "$AG_TEN" <<'EOF'
{"acme": {"repos": ["acme-*"], "logins": ["acct-work"]},
 "owner": {"repos": ["privy", "autopilot-*"], "logins": ["acct-main"], "confined": {"acct-agy": ["regatta", "acme-one"]}}}
EOF
check "$(AGR pick --provider antigravity --repo "$PR/acme-one" --cached --json)" 3 \
  "hand-written confine naming another tenant's repo: still refused at runtime by denied()"
has "$T/out" "acme-one is acme's" "  refused as acme's repo"
check "$(agy_on "$AG_HOME"; GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$AG_ACC" TENANTS_FILE="$AG_TEN" ACCOUNT_LOGINS="$AG_LOG" \
  python3 "$T/ts_clash.py" "$B/account" "acme-one, in owner's \"confined\" for acct-agy")" "True" \
  "  doctor's tenancy_state flags a confine entry held by another tenant"
cat > "$AG_TEN" <<'EOF'
{"acme": {"repos": ["acme-*"], "logins": ["acct-work"]},
 "owner": {"repos": ["privy", "autopilot-*"], "logins": ["acct-main"], "confined": {"acct-agy": ["regatta", "/abs"]}}}
EOF
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --cached --json)" 3 \
  "confine list with an unreadable entry (/abs): narrows to nothing (fail-closed)"
has "$T/out" "acct-agy is confined to nothing" "  confined to nothing"
check "$(agy_on "$AG_HOME"; GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$AG_ACC" TENANTS_FILE="$AG_TEN" ACCOUNT_LOGINS="$AG_LOG" \
  python3 "$T/ts_clash.py" "$B/account" "acct-agy's entry in owner's \"confined\"")" "True" \
  "  doctor's tenancy_state names the unreadable confine entry"
mv "$AG_TEN.bak" "$AG_TEN"

# 3. Spending ceilings: week_max, overdraw, window_max, pace, full-window lock/cooldown, single-window, and unknown/sign-out
ag_clean; ag_fixture both 0.80 0.25 7200   # 5h 20%, week 75% >= 70%
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "week 75% >= week_max 70%: refused"
has "$T/out" "week 75% ≥ 70% (week ceiling)" "  judged against week_max like a Claude row"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --overdraw --cached --json) $(field "['account']")" \
  "0 acct-agy" "  --overdraw lifts it while week < 100%"

ag_clean; ag_fixture both 0.40 0.80 3600   # 5h 60% > window_max 50%, 1h left (80% elapsed pace, 40 headroom): eligible
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account']")" "0 acct-agy" \
  "5h 60% > window_max 50% with 80% elapsed pace: runs under pace"
ag_clean; ag_fixture both 0.40 0.80 16200  # 5h 60% > window_max 50%, 4.5h left (10% elapsed pace): refused
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 \
  "5h 60% > window_max 50% over 10% pace: refused"
has "$T/out" "5h 60% > 50%, over pace 10%" "  judged against window_max and pace"

ag_clean; ag_fixture both 0.0 0.80 7200    # Gemini 5h 100%: locked, writes exhaustion.jsonl, cools down
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "Gemini 5h at 100%: refused"
check "$(test -s "$AG_HOME/exhaustion.jsonl"; echo $?)" 0 "  exhaustion recorded in exhaustion.jsonl"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --cached --json)" 3 "  subsequent pick hits cooldown"
has "$T/out" "cooling down until" "  in cooldown until the window resets"

# A stale lock does not outlive a newer open reading (agy-stale-cooldown, 2026-11-10): a row read "cooling down until
# Sat 23:27 (a window locked)" for days while its Antigravity was fine, as pick never probed a cooled row and judge read
# the record before any reading. ag_lock writes a week lock stamped AGE seconds before $WED, reset 4 days on.
ag_lock() { python3 -c "import json,sys; print(json.dumps({'at': $WED - $1, 'window': '${2:-seven_day}', 'used': 100,
  'resets_at': $WED + 345600, 'session': 'probe'}))" > "$AG_HOME/exhaustion.jsonl"; }
ag_clean; ag_lock 86400; ag_fixture both 0.80 0.84 7200   # a day-old week lock; agy now reads week 16%
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --cached --json)" 3 \
  "stale week lock, no newer reading cached: --cached pick still cools down"
has "$T/out" "cooling down until" "  saying so"
check "$(if test -e "$T/agy-calls"; then echo 0; else echo 1; fi)" 1 "  --cached never probes"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account']")" "0 acct-agy" \
  "stale week lock, live pick: the cooled row is probed, and agy's newer open week outdates the lock"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 1 "  probed once (the walk's second read hits the cache)"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --cached --json) $(field "['account']")" "0 acct-agy" \
  "  and a --cached pick after it reads the lock outdated"
check "$(AGR limits --all --parked --json --cached)" 0 "  limits --all --parked --json --cached"
check "$(python3 -c "import json; o=[x for x in json.load(open('$T/out')) if x['label'] == 'acct-agy'][0]; print(o['eligible'], 'cooling' in o['why'])")" \
  "True False" "  reads the row eligible, not cooling down"
ag_clean; ag_lock 86400 five_hour; ag_fixture both 0.80 0.84 7200
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account']")" "0 acct-agy" \
  "a stale 5-hour lock is outdated the same way"
ag_clean; ag_lock 86400; ag_fixture both 0.80 0.84 7200; echo fail > "$AG_HOME/stub-mode"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "a cooled row whose agy gives no reading: refused"
has "$T/out" "cooling down until" "  still cooling down"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 2 "  agy tried once (and its one retry)"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "  a second live pick within CACHE_S: refused"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 2 "  without trying agy again (the try is stamped)"
rm -f "$AG_HOME/stub-mode"
check "$(AG_NOW=$(( ${WED%.*} + 61 )) AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account']")" "0 acct-agy" \
  "  past CACHE_S agy is tried again, and its open week outdates the lock"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 3 "  one more call"
ag_clean; ag_fixture both 0.80 0.0 7200
AG_NOW=$(( ${WED%.*} - 30 )) AGR pick --provider antigravity --repo "$PR/regatta" --json > /dev/null   # a locked reading 30 s old
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "a cooled row read by agy 30 s ago: refused"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 1 "  without a second agy call (its reading is fresh)"
ag_clean; ag_fixture both 0.80 0.0 7200
AG_NOW=$(( ${WED%.*} - 61 )) AGR pick --provider antigravity --repo "$PR/regatta" --json > /dev/null   # one 61 s old
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "a cooled row read by agy 61 s ago: refused"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 2 "  after a second agy call"
ag_clean; ag_fixture both 0.80 0.84 7200
AGR ships --pin pr/agy-stale acct-agy > /dev/null
ag_lock 86400
check "$(AGR pick --ship pr/agy-stale --provider antigravity --repo "$PR/regatta" --json) $(field "['account'], 'cooling' in d['reason']")" \
  "0 acct-agy False" "a ship pinned to a row with a stale lock: probed, and stays on it"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 1 "  probed once"
ag_clean; ag_fixture both 0.80 0.0 7200; ag_lock 86400
check "$(AGR pick --ship pr/agy-stale --provider antigravity --repo "$PR/regatta" --json)" 3 \
  "  the same ship while agy still reads the week spent: refused"
has "$T/out" "cooling down until" "  cooling down"
AGR ships --release pr/agy-stale > /dev/null
ag_clean; ag_lock 86400; ag_fixture both 0.80 0.0 7200   # the newer reading still reads the week spent
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "a newer reading with the week still spent: refused"
has "$T/out" "cooling down until" "  the lock stands"
ag_clean; ag_lock 86400; ag_fixture 5h-only 0.80        # the newer reading has no week figure
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "a newer reading without the week's figure: refused"
has "$T/out" "cooling down until" "  the lock stands"
ag_clean; ag_fixture both 0.80 0.84 7200
AGR pick --provider antigravity --repo "$PR/regatta" --json > /dev/null   # an open reading at $WED, cached
ag_lock 0                                                                # then a lock written at the same second
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --cached --json)" 3 \
  "a reading no newer than the lock does not outdate it"
has "$T/out" "cooling down until" "  the lock stands"
ag_lock 86400
python3 - "$AG_HOME/usage-probe.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1])); c["limits"]["email"] = "acct-agy-other"; json.dump(c, open(sys.argv[1], "w"))
PY
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --cached --json)" 3 \
  "a newer open reading of another login does not outdate the lock"
has "$T/out" "cooling down until" "  the lock stands"
python3 - "$AG_HOME/usage-probe.json" <<'PY'
import json, sys
c = json.load(open(sys.argv[1])); c["limits"]["email"] = "acct-agy-id"; c["at"] += 3600; json.dump(c, open(sys.argv[1], "w"))
PY
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --cached --json)" 3 \
  "a reading stamped in the future does not outdate the lock"
has "$T/out" "cooling down until" "  the lock stands"
python3 - "$AG_HOME/usage-probe.json" "$WED" <<'PY'
import json, sys
c = json.load(open(sys.argv[1])); c["at"] = float(sys.argv[2]); c["from"] = float(sys.argv[2]) - 90000
json.dump(c, open(sys.argv[1], "w"))
PY
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --cached --json)" 3 \
  "an open reading whose probe began before the lock (two probes landing out of order) does not outdate it"
has "$T/out" "cooling down until" "  the lock stands"
ag_clean; ag_lock 86400; ag_fixture both 0.80 0.84 7200   # agy answers open, its probe begun at $WED
python3 - "$AG_HOME/usage-probe.json" "$WED" <<'PY'
import json, sys
w = float(sys.argv[2])   # a locked reading whose probe began after $WED (a faster one that landed first)
json.dump({"at": w + 5, "from": w + 5, "limits": {"seven_day": 100, "five_hour": 20, "locked": ["seven_day"],
           "window_buckets": [], "email": "acct-agy-id"}}, open(sys.argv[1], "w"))
PY
AGR pick --provider antigravity --repo "$PR/regatta" --json > /dev/null
check "$(python3 -c "import json; c=json.load(open('$AG_HOME/usage-probe.json')); print(c['from'], c['limits']['locked'])")" \
  "$(python3 -c "print(float($WED) + 5)") ['seven_day']" \
  "an answer begun before the cached one is not cached over it (its lock may sit in an older record of the same reset)"

ag_clean; ag_fixture week-only 0.70        # week 30%, no 5h bucket
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account'], d['reason']")" \
  "0 acct-agy week 30% < 70% (week ceiling); no 5-hour window" "plan with week bucket alone: no_five_hour applies"
check "$(AGR limits acct-agy --cached)" 0 "  limits text on week-only Antigravity reading"
has "$T/out" "acct-agy: no 5-hour window, week 30%" "  says no 5-hour window"

ag_clean; ag_fixture 5h-only 0.80          # 5h 20%, no week bucket
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account']")" "0 acct-agy" \
  "plan with 5-hour bucket alone: eligible under window_max"
check "$(AGR limits acct-agy --cached)" 0 "  limits text on 5h-only Antigravity reading"
has "$T/out" "no week window" "  says no week window"

ag_clean; ag_fixture empty                 # no window buckets at all
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 \
  "quota answer with no window buckets: limits unknown, refused on open repo"
has "$T/out" "limits unknown (no probe answered, none cached)" "  refused as limits unknown"

ag_clean; echo fail > "$AG_HOME/stub-mode"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "transient probe failure: retried once, then limits unknown"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 2 "  one retry (2 calls total)"

ag_clean; echo signout > "$AG_HOME/stub-mode"
t0=$(python3 -c 'import time; print(int(time.time()))')
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "signed-out agy (Authentication required): cut short without waiting 30s"
dt=$(python3 -c "import time; print(int(time.time()) - $t0)")
check "$([ "$dt" -lt 10 ] && echo fast || echo "slow:$dt")" "fast" "  returned promptly (<10s, never hung in waitForAuth)"
check "$(wc -l < "$T/agy-calls" | tr -d ' ')" 1 "  not retried on Authentication required"
ag_clean
echo "account-limit-pairs — soft_max / hard_max pairs, week pace at sample time, aliases, and budgets.json '*' (2026-11-07)"
PA="$T/acct-a"; PB="$T/acct-b"; PP="$T/acct-p"
mkdir -p "$PA" "$PB" "$PP" "$PR/acme-one" "$PR/app"
for d in "$PA" "$PB" "$PP"; do ln -s "$P1/skills" "$d/skills"; done   # /finish linked, as account add links a login dir
# signed in, each as its own account (the login guard refuses a home that is not)
# (no logins entry names them, so any address serves: these are exempted ones)
bare_login "$PA/.claude.json" u-acct-a-02 c@example.com; bare_login "$PB/.claude.json" u-acct-b-02 f@example.com
bare_login "$PP/.claude.json" u-acct-p-02 h@example.com
ALP_AF="$T/acct-pairs.json"; ALP_BF="$T/acct-pairs.budgets"; ALP_TF="$T/acct-pairs.tenants"
alp_clean() {
  rm -f "$PA/usage-probe.json" "$PB/usage-probe.json" "$PP/usage-probe.json" \
        "$PA/exhaustion.jsonl" "$PB/exhaustion.jsonl" "$PP/exhaustion.jsonl" \
        "$PA/stub-resets" "$PB/stub-resets" "$PP/stub-resets" \
        "$PA/stub-week-resets" "$PB/stub-week-resets" "$PP/stub-week-resets" \
        "$ALP_BF" "$T/.acct-pairs.budgets.last" "$ALP_TF" "$T/.acct-pairs.tenants.last" \
        "$(cfg_own lighthouse/week-soft-max)" "$(cfg_own lighthouse/week-hard-max)" \
        "$(cfg_own lighthouse/week-finish-hard-max)" "$(cfg_own lighthouse/window-soft-max)" \
        "$(cfg_own lighthouse/window-hard-max)" "$(cfg_own lighthouse/week-max)" \
        "$(cfg_own lighthouse/week-max-finish)" "$(cfg_own lighthouse/overdraw-max)" \
        "$T/probes" "$T/alp.err"
}
ALP() { ACCOUNTS_FILE="$ALP_AF" ACCOUNT_BUDGETS="$ALP_BF" TENANTS_FILE="$ALP_TF" python3 "$B/account" "$@" > "$T/out" 2> "$T/alp.err"; echo $?; }
ALPF() { ACCOUNTS_FILE="$ALP_AF" ACCOUNT_BUDGETS="$ALP_BF" TENANTS_FILE="$ALP_TF" python3 "$T/finish-pick.py" "$B/../../regatta/hooks" "$B/account" "$@" > "$T/out" 2> "$T/alp.err"; echo $?; }

# 1. Week pair (week_soft_max / week_hard_max): soft passed by week pace and by --overdraw, hard never passed
alp_clean
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 40, "week_hard_max": 70, "window_soft_max": 70, "window_hard_max": 90}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95, "week_hard_max": 98, "window_soft_max": 80, "window_hard_max": 90}}]}
EOF
use "$PA" "10 35"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json) $(field "['account']")" "0 acct-a" "week_soft_max: 35% < 40% runs"
has "$T/out" "week 35% < 40% (week ceiling)" "…below week_soft_max reason"
alp_clean; use "$PA" "10 50"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json)" 3 "week_soft_max: 50% ≥ 40% refused on Tuesday (pace 39%)"
has "$T/out" "week 50% ≥ 40% (week ceiling); resets" "…refusal keeps exact OVER_BAR_RE wording"
check "$(ACCOUNT_NOW=$TUE ALP pick --overdraw --json) $(field "['account']")" "0 acct-a" "…--overdraw lifts week_soft_max up to week_hard_max (70%)"
has "$T/out" "week 50% < 70% (overdraw: no login was under its bar, to the overdraw ceiling 70%)" "…naming the hard ceiling 70% on lifted row"
alp_clean; use "$PA" "10 50"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$WED ALP pick --json) $(field "['account']")" "0 acct-a" "D1 week pace: 50% ≥ 40% runs on Wednesday (pace 57% < 70%)"
has "$T/out" "week 50% under pace 57% (soft 40% week ceiling, hard 70%)" "…naming week pace, soft ceiling and hard ceiling"
hasnt "$T/out" '"overdraw"' "…without overdrawing"
alp_clean; use "$PA" "10 70"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --json)" 3 "week_hard_max: 70% ≥ 70% refused even on Saturday when week pace is 98%"
has "$T/out" "week 70% ≥ 70% (week hard ceiling)" "…refusal names week hard ceiling"
check "$(ACCOUNT_NOW=$SAT ALP pick --overdraw --json)" 3 "…and --overdraw never lifts past week_hard_max (70%)"
# Reserve rises week_soft_max as a soft line, capped by week_hard_max
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 40, "week_hard_max": 70, "reserve": {"day": "Saturday", "week_soft_max": 95}}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95, "week_hard_max": 98}}]}
EOF
alp_clean; use "$PA" "10 65"; use "$PP" "10 99"; echo '"2026-10-14T20:00:00+00:00"' > "$PA/stub-week-resets"
check "$(ACCOUNT_NOW=$SAT ALP pick --json) $(field "['account']")" "0 acct-a" "reserve.week_soft_max raises soft ceiling on Saturday (65% < 70%, mid-week reset)"
alp_clean; use "$PA" "10 75"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --overdraw --json)" 3 "…but reserve never passes week_hard_max (75% ≥ 70%), even with --overdraw"
has "$T/out" "week 75% ≥ 70% (week hard ceiling)" "…capped at week hard ceiling"

# 2. Week pace judged strictly at reading's sample time `at`, never wall-clock ACCOUNT_NOW
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 40, "week_hard_max": 70, "window_soft_max": 70}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95, "week_hard_max": 98}}]}
EOF
alp_clean; use "$PA" "10 50"; use "$PP" "10 99"
ACCOUNT_NOW=$TUE ALP limits acct-a --json >/dev/null   # writes usage-probe.json stamped with at = TUE (pace 39%)
rm -f "$PA/stub-usage"   # force probe fallback onto stale Tuesday cache
check "$(ACCOUNT_NOW=$SAT ALP pick --json)" 3 "week pace uses reading's sample time (Tuesday 39%), never wall-clock Saturday (98%)"
has "$T/out" "week 50% ≥ 40% (week ceiling); resets" "…refusal holds at sample time on Saturday"
check "$(ACCOUNT_NOW=$SAT ALP pick --cached --json)" 3 "…and --cached uses sample-time pace too"
alp_clean; use "$PA" "10 50"; use "$PP" "10 99"
ACCOUNT_NOW=$WED ALP limits acct-a --json >/dev/null   # writes usage-probe.json stamped with at = WED (pace 57%)
check "$(ACCOUNT_NOW=$TUE ALP pick --cached --json) $(field "['account']")" "0 acct-a" "…reverse: Wednesday sample (pace 57%) passes under --cached even if wall clock says Tuesday"
check "$(python3 - "$B/account" "$PA" <<'PY'
import sys
from pathlib import Path
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("acct_cx", sys.argv[1]).load_module()
lim = m.parse_codex({"rateLimits": {"secondary": {"usedPercent": 50, "resetsAt": 1000000, "windowDurationMins": 10080}}})
row = {"label": "acct-cx", "provider": "codex", "home": Path(sys.argv[2]), "rules": {"week_soft_max": 40, "week_hard_max": 70}}
print(lim["seven_day_window_s"], m.judge(row, lim, 990000, False, at=1000000 - 400000)[0], m.judge(row, lim, 100000, False, at=1000000 - 150000)[0])
PY
)" "604800 False True" "…Codex week windowDurationMins parsed into seven_day_window_s and judged at sample_t"

# 3. week_finish_hard_max (JSON and live): passed only by receipted finish, never lifted by pace or --overdraw
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 40, "week_hard_max": 70, "week_finish_hard_max": 80, "window_soft_max": 70}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95, "week_hard_max": 98}}]}
EOF
alp_clean; use "$PA" "10 75"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --overdraw --json)" 3 "week_finish_hard_max: build at 75% refused at week_hard_max 70% even with pace and --overdraw"
check "$(ACCOUNT_NOW=$TUE ALPF) $(field "['account']")" "0 acct-a" "…receipted finish at 75% passes under JSON week_finish_hard_max 80%"
has "$T/out" "week 75% < 80% (finish ceiling)" "…verdict names finish ceiling"
alp_clean; use "$PA" "10 80"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALPF --overdraw --job b)" 3 "…finish at 80% refused by week_finish_hard_max 80%, never lifted by pace or --overdraw"
printf '*:90\n' > "$(cfg_own lighthouse/week-finish-hard-max)"
rm -f "$PA/usage-probe.json"; use "$PA" "10 75"
check "$(ACCOUNT_NOW=$TUE ALPF --job c) $(field "['account']")" "0 acct-a" "…fleet *:90 on week-finish-hard-max leaves acct-a's own JSON 80% intact (75% passes)"
rm -f "$PA/usage-probe.json"; use "$PA" "10 85"
check "$(ACCOUNT_NOW=$TUE ALPF --job d)" 3 "…fleet *:90 does not raise acct-a past its own JSON 80% (85% refused)"
printf 'acct-a:85\n' > "$(cfg_own lighthouse/week-finish-hard-max)"
printf 'acct-a:92\n' > "$(cfg_own lighthouse/week-max-finish)"
rm -f "$PA/usage-probe.json"; use "$PA" "10 80"
check "$(ACCOUNT_NOW=$TUE ALPF --overdraw --job e) $(field "['account']")" "0 acct-a" "…live lighthouse/week-finish-hard-max 85% overrides JSON 80% and alias week-max-finish 92%"
check "$(grep -c 'both set' "$T/alp.err")" 0 "…alias notes stay quiet under --json (a caller may parse stderr merged in)"
rm -f "$PA/usage-probe.json"; use "$PA" "10 88"
check "$(ACCOUNT_NOW=$TUE ALPF --job f)" 3 "…88% ≥ 85% refused (week-finish-hard-max 85% wins over alias week-max-finish 92%)"

# 4. week_lend_hard_max: hard lend bar (lifted by neither week pace nor --overdraw; bad value lends nothing)
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 25, "week_hard_max": 70, "week_lend_hard_max": 30, "window_soft_max": 70}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "overdraw": false,
   "rules": {"week_soft_max": 95, "week_hard_max": 98}}]}
EOF
alp_clean
echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-a"]}}' > "$ALP_TF"
use "$PA" "10 35"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 acct-a" "week_lend_hard_max: own tenant repo at 35% passes on week pace"
check "$(ACCOUNT_NOW=$SAT ALP pick --repo "$PR/app" --json)" 3 "…other repo at 35% ≥ 30% refused even on Saturday (week pace 98% never lifts lend bar)"
has "$T/out" "lend bar: past it, acme's work only" "…naming lend bar refusal"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/app" --overdraw --json)" 3 "…and --overdraw never lifts past week_lend_hard_max (even when week_soft_max 25 < lend 30)"
has "$T/out" "lend bar: past it, acme's work only" "…overdraw keeps lend bar refusal"
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 40, "week_lend_hard_max": "nope"}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-a"]}}' > "$ALP_TF"
use "$PA" "10 5"; use "$PP" "10 10"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/app" --json) $(field "['account']")" "0 acct-p" "bad week_lend_hard_max narrows to lending nothing"

echo "finish lend bar — only a receipted landing borrows past the plain bar"
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 70, "week_hard_max": 70, "week_finish_hard_max": 85,
             "week_lend_hard_max": 30, "week_lend_finish_hard_max": 80, "window_soft_max": 70}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95, "week_hard_max": 98}}]}
EOF
alp_clean
echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-a"]}}' > "$ALP_TF"
use "$PA" "10 60"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app") $(field "['account']")" "0 acct-a" "finish lend: 60% under 80% passes"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/app" --json)" 3 "…build at the same week refused"
has "$T/out" "week 60% ≥ 30% (lend bar" "…by the plain lend bar"
check "$(ACCOUNT_NOW=$TUE ALP pick --for finish --repo "$PR/app" --json)" 3 "…bare --for finish keeps the plain bar"
check "$(ACCOUNT_NOW=$TUE ALP limits acct-a --repo "$PR/app" --json) $(field "[0]['lends'], d[0]['eligible']")" "0 True False" "…limits still reports the build verdict and lends"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app" --ship finish-loan) $(field "['account']")" "0 acct-a" "…a ship can be pinned on the finish allowance"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app" --ship finish-loan) $(field "['account']")" "0 acct-a" "…and its pinned row keeps the finish bar"
ALP ships --release finish-loan >/dev/null
echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-a"]}, "other": {"repos": ["app"], "logins": ["acct-p"]}}' > "$ALP_TF"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app")" 3 "…the finish bar never passes another tenant fence"
echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-a"]}}' > "$ALP_TF"
echo '{"acct-a": {"week_lend_finish_hard_max": 95}}' > "$ALP_BF"
rm -f "$PA/usage-probe.json"; use "$PA" "10 85"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app" --overdraw)" 3 "…even a lend bar 95 never lifts past the finish ceiling 85"
has "$T/out" "week 85% ≥ 85% (finish ceiling)" "…the finish ceiling refuses first"
rm -f "$PA/usage-probe.json"; use "$PA" "10 60"
# No key and the old alias both keep their old verdicts.
cp "$ALP_AF" "$T/finish-lend.registry"
sed 's/, "week_lend_finish_hard_max": 80//' "$T/finish-lend.registry" > "$ALP_AF"
rm -f "$ALP_BF" "$T/.acct-pairs.budgets.last"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app")" 3 "no finish lend key: today's plain bar still refuses"
echo '{"acct-a": {"week_lend_finish_hard_max": 80}}' > "$ALP_BF"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app") $(field "['account']")" "0 acct-a" "…budgets.json can supply the finish lend key"
sed 's/week_lend_hard_max/lend_max/' "$ALP_AF" > "$T/finish-lend.alias"
cp "$T/finish-lend.alias" "$ALP_AF"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app") $(field "['account']")" "0 acct-a" "…over the legacy lend_max too"
cp "$T/finish-lend.registry" "$ALP_AF"
# This wrapper leaves --json to the case, to prove warnings stay on stderr and are said just once.
cat > "$T/finish-lend-pick.py" <<'PY'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import common
with common.finish_pick_env() as (env, fds):
    r = subprocess.run([sys.executable, sys.argv[2], "pick", "--for", "finish", *sys.argv[3:]], env=env, pass_fds=fds)
sys.exit(r.returncode)
PY
ALPFL() { ACCOUNTS_FILE="$ALP_AF" ACCOUNT_BUDGETS="$ALP_BF" TENANTS_FILE="$ALP_TF" python3 "$T/finish-lend-pick.py" "$B/../../regatta/hooks" "$B/account" "$@" > "$T/out" 2> "$T/alp.err"; echo $?; }
for bad in '"bad"' true null -1 101 NaN Infinity 29 "$(python3 -c 'print(10**400)')"; do
  printf '{"acct-a": {"week_lend_finish_hard_max": %s}}\n' "$bad" > "$ALP_BF"
  check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app" --overdraw)" 3 "bad finish lend $bad: plain bar stands over the registry's 80"
  has "$T/out" "week 60% ≥ 30% (lend bar" "…fallback names the plain bar"
  check "$(wc -c < "$T/alp.err" | tr -d ' ')" 0 "…JSON stays quiet"
  check "$(ACCOUNT_NOW=$TUE ALPFL --repo "$PR/app" --overdraw)" 3 "…text pick also refuses"
  check "$(grep -c 'the plain lend bar stands' "$T/alp.err")" 1 "…warning once, outside JSON"
done
# Overdraw must carry the finish context when the soft week bar refuses before the lend check.
echo '{"acct-a": {"week_soft_max": 25, "week_lend_finish_hard_max": 80}}' > "$ALP_BF"
# Remove the finish ceiling in the registry too, so the soft bar alone is what overdraw lifts.
sed 's/, "week_finish_hard_max": 85//' "$T/finish-lend.registry" > "$ALP_AF"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app" --overdraw) $(field "['account']")" "0 acct-a" "overdraw finish uses the finish lend bar"
has "$T/out" '"overdraw"' "…it actually took the overdraw pass"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/app" --overdraw --json)" 3 "…overdraw build keeps the plain bar"
cp "$T/finish-lend.registry" "$ALP_AF"
# Held room's real plan/line: a finish at 82 borrows above its static 80, with mode on and caller logging the loan.
rm -f "$ALP_BF" "$T/.acct-pairs.budgets.last" "$PA/usage-probe.json"
printf '*:mode=on\n' > "$(cfg_own lighthouse/drain)"
python3 - "$PA" "$TUE" <<'PY'
import datetime, json, os, sys
from pathlib import Path
t = float(sys.argv[2]); end = t + 4 * 3600
Path(sys.argv[1], "stub-week-resets").write_text(json.dumps(datetime.datetime.fromtimestamp(end, datetime.timezone.utc).isoformat()))
entry = dict(labels=["acct-a"], lend=True, held=[4] * 49, weeks=3, rate=1.5, committed=0,
             drain_to=dict(build=97, landing=99), resets=end)
p = Path(os.environ["HOME"], "usage", "drain-copy.json")
p.parent.mkdir(exist_ok=True)
p.write_text(json.dumps(dict(drain=dict(v=1, at=t, by="host-d", accounts={"acct-a": entry}), torn=None)))
PY
use "$PA" "10 82"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app" --lend) $(field "['account']") $(field "['overdraw']['lend']")" "0 acct-a True" "held room mode on lends to a finish past its finish lend bar"
has "$T/out" 'static lend bar 80%' "…held room starts at the finish bar"
has "$T/out" '1 for a landing' "…and uses landing need and drain_to"
printf '*:mode=advise\n' > "$(cfg_own lighthouse/drain)"
python3 -c 'import os; from pathlib import Path; Path(os.environ["HOME"], "usage", "drain-copy.json").unlink()'

# 5. Window pair (window_soft_max / window_hard_max): margin lowers soft, 5h pace lifts soft, hard (default 90) never passed
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 80, "window_soft_max": 70}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95, "window_soft_max": 85, "window_hard_max": 90}}]}
EOF
alp_clean; use "$PA" "65 10"; use "$PP" "10 99"; resets "$PA" "$WED" 240
check "$(ACCOUNT_NOW=$WED ALP pick --json) $(field "['account']")" "0 acct-a" "window_soft_max: 65% ≤ 70% runs even when 5h pace is 20%"
echo "{\"at\": $WED, \"window\": \"five_hour\", \"resets_at\": $(python3 -c "print($WED - 3600)")}" > "$PA/exhaustion.jsonl"
rm -f "$PA/usage-probe.json"
check "$(ACCOUNT_NOW=$WED ALP pick --json)" 3 "exhaustion margin lowers window_soft_max (70 - 10 = 60%): 65% refused at pace 20%"
has "$T/out" "5h 65% ≥ 60%, 10 points of margin after an exhaustion, over pace 20%" "…naming lowered soft window and pace"
alp_clean; use "$PA" "75 10"; use "$PP" "10 99"; resets "$PA" "$WED" 45
check "$(ACCOUNT_NOW=$WED ALP pick --json) $(field "['account']")" "0 acct-a" "window_soft_max: 75% > 70% lifted by 5h pace 85% (< default window_hard_max 90%)"
has "$T/out" "5h 75% under pace 85% (soft 70%, hard 90%)" "…naming 5h pace, soft 70% and hard 90%"
alp_clean; use "$PA" "91 10"; use "$PP" "10 99"; resets "$PA" "$WED" 10
check "$(ACCOUNT_NOW=$WED ALP pick --overdraw --json)" 3 "window_hard_max (default 90): 91% refused even when 5h pace is 97% and --overdraw is passed"
has "$T/out" "5h 91% ≥ 90% (window hard ceiling; under pace 97%)" "…naming window hard ceiling 90%"
printf 'acct-a:95\n' > "$(cfg_own lighthouse/window-hard-max)"
rm -f "$PA/usage-probe.json"
check "$(ACCOUNT_NOW=$WED ALP pick --json) $(field "['account']")" "0 acct-a" "live lighthouse/window-hard-max 95% raises the hard window ceiling"
printf 'acct-a:60\n' > "$(cfg_own lighthouse/window-hard-max)"
printf 'acct-a:80\n' > "$(cfg_own lighthouse/window-soft-max)"
rm -f "$PA/usage-probe.json"; use "$PA" "65 10"; resets "$PA" "$WED" 10
check "$(ACCOUNT_NOW=$WED ALP pick --json)" 3 "live window-hard-max 60% caps a higher window-soft-max 80% (65% ≥ 60% refused)"
has "$T/out" "5h 65% ≥ 60% (window hard ceiling; under pace 97%)" "…naming window hard ceiling 60%"

# 6. Aliases & both old and new set: new wins, said once on stderr (JSON, reserve, budgets.json, and live)
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 45, "week_max": 85, "window_soft_max": 60, "window_max": 80, "free_below": 75,
             "window_hard_max": 88, "pace_headroom": 5, "week_lend_hard_max": 30, "lend_max": 60,
             "reserve": {"day": "Saturday", "week_soft_max": 65, "week_max": 95}}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-a"]}}' > "$ALP_TF"
use "$PA" "10 50"; use "$PP" "10 99"; echo '"2026-10-14T20:00:00+00:00"' > "$PA/stub-week-resets"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/acme-one" --json)" 3 "both old and new JSON keys: week_soft_max 45 wins over week_max 85 (50% refused)"
ACCOUNT_NOW=$TUE ALP pick --repo "$PR/acme-one" >/dev/null   # without --json the alias notes say themselves
check "$(grep -F -c '(acct-pairs.json): week_soft_max and alias week_max both set; week_soft_max wins' "$T/alp.err")" 1 "…week_soft_max conflict said once on stderr"
check "$(grep -c 'window_soft_max and alias window_max, free_below both set; window_soft_max wins' "$T/alp.err")" 1 "…window_soft_max conflict said once on stderr"
check "$(grep -c 'window_hard_max and alias pace_headroom both set; window_hard_max wins' "$T/alp.err")" 1 "…window_hard_max conflict said once on stderr"
check "$(grep -c 'week_lend_hard_max and alias lend_max both set; week_lend_hard_max wins' "$T/alp.err")" 1 "…week_lend_hard_max conflict said once on stderr"
check "$(grep -c 'reserve): week_soft_max and alias week_max both set; week_soft_max wins' "$T/alp.err")" 1 "…reserve conflict said once on stderr"
rm -f "$PA/usage-probe.json"; use "$PA" "10 70"; echo '"2026-10-14T20:00:00+00:00"' > "$PA/stub-week-resets"
check "$(ACCOUNT_NOW=$SAT ALP pick --repo "$PR/acme-one" --json)" 3 "…on Saturday reserve.week_soft_max 65 wins over reserve.week_max 95 (70% refused)"
rm -f "$PA/usage-probe.json"; use "$PA" "10 35"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/app" --json)" 3 "…week_lend_hard_max 30 wins over lend_max 60 (35% refused)"
rm -f "$PA/usage-probe.json"; use "$PA" "65 10"; resets "$PA" "$TUE" 240
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/acme-one" --json)" 3 "…window_soft_max 60 wins over window_max 80 and free_below 75 (65% refused at pace 20%)"
rm -f "$PA/usage-probe.json"; use "$PA" "90 10"; resets "$PA" "$TUE" 10
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/acme-one" --json)" 3 "…window_hard_max 88 wins over pace_headroom 5 (90% refused at pace 97%)"

# Legacy live lighthouse/week-max: own line hard (neither pace nor overdraw passes), *: soft (pace and overdraw pass); new live keys win over old
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf '*:40\n' > "$(cfg_own lighthouse/week-max)"
use "$PA" "10 50"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$WED ALP pick --json) $(field "['account']")" "0 acct-a" "old live lighthouse/week-max *:40 is soft: Wednesday pace 57% lifts 50%"
check "$(ACCOUNT_NOW=$TUE ALP pick --overdraw --json) $(field "['account']")" "0 acct-a" "…and --overdraw lifts *:40 on Tuesday"
alp_clean; printf 'acct-a:40\n' > "$(cfg_own lighthouse/week-max)"
use "$PA" "10 50"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --overdraw --json)" 3 "old live lighthouse/week-max acct-a:40 is hard: neither Saturday pace 98% nor --overdraw passes it"
printf '*:60\n' > "$(cfg_own lighthouse/week-soft-max)"
printf '*:30\n' > "$(cfg_own lighthouse/week-max)"
rm -f "$PA/usage-probe.json"; use "$PA" "10 50"
check "$(ACCOUNT_NOW=$TUE ALP pick --json) $(field "['account']")" "0 acct-a" "both live week-soft-max *:60 and week-max *:30: week-soft-max wins"
ACCOUNT_NOW=$TUE ALP pick >/dev/null
check "$(grep -c 'lighthouse/week-soft-max and alias lighthouse/week-max \*: both set; lighthouse/week-soft-max wins' "$T/alp.err")" 1 "…live week-soft-max conflict said once on stderr"
alp_clean
printf 'acct-a:70\n' > "$(cfg_own lighthouse/week-hard-max)"
printf 'acct-a:40\n' > "$(cfg_own lighthouse/week-max)"
printf 'acct-a:50\n' > "$(cfg_own lighthouse/overdraw-max)"
use "$PA" "10 60"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --overdraw --json) $(field "['account']")" "0 acct-a" "both live week-hard-max 70 and own week-max 40 / overdraw-max 50: week-hard-max wins"
check "$(ACCOUNT_NOW=$TUE ACCOUNTS_FILE="$ALP_AF" ACCOUNT_BUDGETS="$ALP_BF" TENANTS_FILE="$ALP_TF" python3 "$B/account" pick --overdraw --json 2>&1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["account"])' 2>&1)" "acct-a" "…and pick --json with stderr merged still parses: the alias notes stay quiet (aurora's scope pass reads it so)"
ACCOUNT_NOW=$TUE ALP pick --overdraw >/dev/null
check "$(grep -c 'lighthouse/week-hard-max and alias lighthouse/week-max acct-a: both set; lighthouse/week-hard-max wins' "$T/alp.err")" 1 "…live week-hard-max vs week-max said once on stderr"
check "$(grep -c 'lighthouse/week-hard-max and alias lighthouse/overdraw-max both set; lighthouse/week-hard-max wins' "$T/alp.err")" 1 "…live week-hard-max vs overdraw-max said once on stderr"

# A login's own legacy week-max line stays hard beside the new keys (the landing review, 2026-11-07): a JSON
# week_hard_max never lifts past it nor replaces it, and a week-soft-max line, own or *:, may only lower it
alp_clean; printf 'acct-a:40\n' > "$(cfg_own lighthouse/week-max)"
printf '{"*": {"week_hard_max": 70}}\n' > "$ALP_BF"
use "$PA" "10 55"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --overdraw --json)" 3 "own week-max acct-a:40 with budgets '*' week_hard_max 70: --overdraw never lifts 55% past the own line"
check "$(ACCOUNT_NOW=$SAT ALP pick --overdraw --json)" 3 "…nor Saturday's week pace with --overdraw"
alp_clean; printf 'acct-a:80\n' > "$(cfg_own lighthouse/week-max)"
printf '{"*": {"week_hard_max": 70}}\n' > "$ALP_BF"
use "$PA" "10 75"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json) $(field "['account']")" "0 acct-a" "own week-max acct-a:80 stands over budgets '*' week_hard_max 70 (75% runs), as a live week-hard-max does"
alp_clean; printf 'acct-a:41\n' > "$(cfg_own lighthouse/week-max)"
printf '*:60\n' > "$(cfg_own lighthouse/week-soft-max)"
use "$PA" "10 55"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json)" 3 "own week-max acct-a:41 beside week-soft-max *:60: the own line stands (55% refused)"
check "$(ACCOUNT_NOW=$SAT ALP pick --overdraw --json)" 3 "…and stays unlifted by Saturday's pace and --overdraw"
ACCOUNT_NOW=$SAT ALP pick --overdraw >/dev/null
check "$(grep -c 'lighthouse/week-soft-max and alias lighthouse/week-max acct-a: both set; the lower stands' "$T/alp.err")" 1 "…both set said once on stderr"
alp_clean; printf 'acct-a:41\n' > "$(cfg_own lighthouse/week-max)"
printf 'acct-a:30\n' > "$(cfg_own lighthouse/week-soft-max)"
use "$PA" "10 35"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --overdraw --json)" 3 "own week-soft-max acct-a:30 lowers the own week-max 41 (35% refused, unlifted)"
alp_clean; printf 'acct-a:50\n' > "$(cfg_own lighthouse/week-max)"
printf '*:95\n' > "$(cfg_own lighthouse/week-hard-max)"
use "$PA" "10 60"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --overdraw --json)" 3 "a fleet week-hard-max *:95 never supersedes the own week-max acct-a:50 (60% refused, unlifted)"
ACCOUNT_NOW=$SAT ALP pick --overdraw >/dev/null
check "$(grep -c 'both set; lighthouse/week-hard-max wins' "$T/alp.err")" 0 "…and no 'week-hard-max wins' note for a *: line"
# A fleet week-hard-max *: line never widens a login's own overdraw-max line (the landing review, 2026-11-07, pick A):
# the lift stops at the lower of the two, as a fleet line never stands over a login's own
alp_clean; printf 'acct-a:60\n' > "$(cfg_own lighthouse/overdraw-max)"
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {"week_max": 50}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
use "$PA" "10 70"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --overdraw --json)" 3 "own overdraw-max acct-a:60: --overdraw never lifts 70%"
printf '*:98\n' > "$(cfg_own lighthouse/week-hard-max)"
check "$(ACCOUNT_NOW=$TUE ALP pick --overdraw --json)" 3 "…nor once a fleet week-hard-max *:98 is set"
rm -f "$PA/usage-probe.json"; use "$PA" "10 55"
check "$(ACCOUNT_NOW=$TUE ALP pick --overdraw --json) $(field "['account']")" "0 acct-a" "…while 55% lifts, to the own line's 60"
has "$T/out" "to the overdraw ceiling 60%" "…said as the own overdraw-max's ceiling"
ACCOUNT_NOW=$TUE ALP pick --overdraw >/dev/null
check "$(grep -c 'week-hard-max and alias lighthouse/overdraw-max both set' "$T/alp.err")" 0 "…and no 'week-hard-max wins' note for a fleet line beside an own overdraw-max"

# A login labelled `read` with a bad finish line never voids another row's finish ceiling: the said sets' markers are
# tuples no label equals (the landing review, 2026-11-07)
alp_clean; printf 'read:abc\nacct-a:97\n' > "$(cfg_own lighthouse/week-max-finish)"
cat > "$T/said.py" <<'PY2'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("acct_said", sys.argv[1]); spec = importlib.util.spec_from_loader("acct_said", ld)
m = importlib.util.module_from_spec(spec); sys.argv = ["account"]; ld.exec_module(m)
x = {"label": "acct-a", "rules": {}, "own_rules": []}
r = {"label": "read", "rules": {}, "own_rules": []}
print(m.finish_hard(x, "week ceiling"), m.finish_hard(r, "week ceiling"), m.finish_hard(x, "week ceiling"))
PY2
check "$(python3 "$T/said.py" "$B/account" 2>/dev/null | awk '{print $1, $3}')" "97 97" "a login named read with a bad finish line leaves acct-a's finish ceiling 97"

# A budget's free_below alone never drops a row's window_soft_max (the landing review, 2026-11-07, pick A): the row
# keeps its soft line and the default hard 90, never a flat window to 100
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {"week_soft_max": 80, "window_soft_max": 50}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf '{"acct-a": {"free_below": 70}}\n' > "$ALP_BF"
use "$PA" "95 10"; use "$PP" "10 99"; resets "$PA" "$WED" 240
check "$(ACCOUNT_NOW=$WED ALP pick --json)" 3 "registry window_soft_max 50 with a budget's free_below 70: 5h 95% refused, never a flat window to 100"

# A bad own soft line fails closed both ways (the landing review's rounds 2 and 3, 2026-11-07): the lower of the *: line
# and the row's own rule serves (budgets.json * included, 100 where none is set), and a *: window line keeps the pair
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf 'acct-a:6O\n*:60\n' > "$(cfg_own lighthouse/week-soft-max)"
use "$PA" "10 80"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json)" 3 "week-soft-max acct-a:6O beside *:60, a row with no rule: *:60 serves (80% refused)"
has "$T/alp.err" "the lower of its \`*:\` line and" "…said on stderr"
alp_clean; printf 'acct-a:5O\n*:50\n' > "$(cfg_own lighthouse/window-soft-max)"
use "$PA" "95 10"; use "$PP" "10 99"; resets "$PA" "$WED" 240
check "$(ACCOUNT_NOW=$WED ALP pick --json)" 3 "window-soft-max acct-a:5O beside *:50: the pair stays on (5h 95% refused at hard 90)"
alp_clean; printf '{"*": {"week_soft_max": 40}}\n' > "$ALP_BF"
printf 'acct-a:4O\n*:95\n' > "$(cfg_own lighthouse/week-soft-max)"
use "$PA" "10 60"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json)" 3 "week-soft-max acct-a:4O beside *:95 with budgets * week_soft_max 40: the lower 40 judges (60% refused)"
# …compared with what the row falls to: an old-key window row's free_below floor is no reason to decline the *: line
# (the landing review's round 4, 2026-11-07)
alp_clean; printf '{"*": {"window_max": 50, "free_below": 80}}\n' > "$ALP_BF"
printf 'acct-a:6O\n*:60\n' > "$(cfg_own lighthouse/window-soft-max)"
use "$PA" "70 10"; use "$PP" "10 99"; resets "$PA" "$WED" 120
check "$(ACCOUNT_NOW=$WED ALP pick --json)" 3 "window-soft-max acct-a:6O beside *:60 over budgets * window_max 50 / free_below 80: *:60 judges (5h 70% refused)"

# A ceiling rule that is present but no number refuses the row (round 4, pick A: a narrowing key never reads as its default)
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {"week_soft_max": "40"}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; use "$PA" "10 20"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --overdraw --json)" 3 "registry week_soft_max \"40\": the row is refused at 20%, the overdraw included"
has "$T/out" "rules.week_soft_max '40' is not a number" "…the refusal names the key"
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {"window_soft_max": 40, "window_hard_max": "50"}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; use "$PA" "20 10"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json)" 3 "registry window_hard_max \"50\": the row is refused at 5h 20%"

# A fleet week-finish-hard-max *: line never stands over the login's own week-max-finish line (round 4)
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf '{"*": {"week_soft_max": 70}}\n' > "$ALP_BF"
printf 'acct-a:80\n' > "$(cfg_own lighthouse/week-max-finish)"
printf '*:95\n' > "$(cfg_own lighthouse/week-finish-hard-max)"
use "$PA" "10 90"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALPF --job r4)" 3 "own week-max-finish 80 beside fleet week-finish-hard-max *:95: a finish at 90% refused"
rm -f "$PA/usage-probe.json"; use "$PA" "10 75"
check "$(ACCOUNT_NOW=$TUE ALPF --job r4b) $(field "['account']")" "0 acct-a" "…while 75% passes under the own 80"

# A budget's free_below keeps its floor beside a lower layer's window_soft_max (the landing review's round 3, pick A):
# it runs below the floor whatever the pace, the soft line and its hard 90 kept
alp_clean; printf '{"*": {"window_soft_max": 50}, "acct-a": {"free_below": 80}}\n' > "$ALP_BF"
use "$PA" "60 10"; use "$PP" "10 99"; resets "$PA" "$WED" 240
check "$(ACCOUNT_NOW=$WED ALP pick --json) $(field "['account']")" "0 acct-a" "budgets row free_below 80 over budgets * window_soft_max 50: 5h 60% runs"
rm -f "$PA/usage-probe.json"; use "$PA" "92 10"
check "$(ACCOUNT_NOW=$WED ALP pick --json)" 3 "…and 5h 92% is refused at the hard 90"

# A fleet week-hard-max *: beside a fleet overdraw-max *: still says which wins (outside --json)
alp_clean; printf '*:98\n' > "$(cfg_own lighthouse/week-hard-max)"; printf '*:60\n' > "$(cfg_own lighthouse/overdraw-max)"
use "$PA" "10 55"; use "$PP" "10 99"
ACCOUNT_NOW=$TUE ALP pick --overdraw >/dev/null
check "$(grep -c 'week-hard-max and alias lighthouse/overdraw-max both set; lighthouse/week-hard-max wins' "$T/alp.err")" 1 "fleet week-hard-max *:98 beside fleet overdraw-max *:60: the note says week-hard-max wins"

# Week pace honours an own overdraw-max line under a fleet week-hard-max *: (the landing review's round 2)
alp_clean; printf 'acct-a:60\n' > "$(cfg_own lighthouse/overdraw-max)"; printf '*:98\n' > "$(cfg_own lighthouse/week-hard-max)"
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {"week_max": 50}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
use "$PA" "10 70"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --json)" 3 "Saturday's pace never lifts 70% past the own overdraw-max 60 under a fleet *:98"
rm -f "$PA/usage-probe.json"; use "$PA" "10 55"
check "$(ACCOUNT_NOW=$SAT ALP pick --json) $(field "['account']")" "0 acct-a" "…while 55% runs under pace"
# A reserve's ceiling stays unliftable on a row with its own legacy week-max line, as before the pairs
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_max": 80, "reserve": {"last_hours": 24, "week_max": 90}}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf 'acct-a:50\n' > "$(cfg_own lighthouse/week-max)"
use "$PA" "10 93"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --json)" 3 "reserve 90 in the last 24 h on a row with its own week-max line: 93% refused, Saturday's pace no lift"
# …and inside the reserve week_hard_max still caps it: the own line no longer stands in its place there (round 3, pick A)
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_max": 80, "week_hard_max": 70, "reserve": {"day": "Saturday", "week_max": 95}}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf 'acct-a:50\n' > "$(cfg_own lighthouse/week-max)"
use "$PA" "10 75"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --json)" 3 "Saturday reserve 95 with week_hard_max 70 and an own week-max line: 75% refused at the hard max"
has "$T/out" "(week hard ceiling)" "…naming the week hard ceiling"
# A login's own week-hard-max line supersedes its own week-max line, and the week-max *: line then serves as soft
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf 'acct-a:50\n*:60\n' > "$(cfg_own lighthouse/week-max)"
printf 'acct-a:90\n' > "$(cfg_own lighthouse/week-hard-max)"
use "$PA" "10 70"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json)" 3 "own week-hard-max 90 supersedes own week-max 50, and week-max *:60 serves: 70% refused on Tuesday"
check "$(ACCOUNT_NOW=$SAT ALP pick --json) $(field "['account']")" "0 acct-a" "…and Saturday's pace lifts it under the hard 90"
# In a reserve with a tightening budget, an own week-soft-max line may only lower the own week-max line
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_max": 80, "reserve": {"day": "Saturday", "week_max": 95}}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf '{"acct-a": {"week_max": 60}}\n' > "$ALP_BF"
printf 'acct-a:40\n' > "$(cfg_own lighthouse/week-max)"
printf 'acct-a:70\n' > "$(cfg_own lighthouse/week-soft-max)"
use "$PA" "10 50"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --json)" 3 "Saturday reserve on a budget-tightened row: own week-soft-max 70 never raises it above the own week-max 40 (50% refused)"
# A finish never gets less than a build of the same row: week pace runs a build past week_max 80, so a finish line 85 never refuses it
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA", "rules": {"week_max": 80}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf 'acct-a:85\n' > "$(cfg_own lighthouse/week-max-finish)"
use "$PA" "10 90"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$SAT ALP pick --json) $(field "['account']")" "0 acct-a" "build: week 90% past week_max 80 runs under Saturday's pace"
check "$(ACCOUNT_NOW=$SAT ALPF --repo "$PR/app") $(field "['account']")" "0 acct-a" "…and the receipted finish of the same row runs too, though its finish line is 85"

# An implicit row's ORCA_ROW keys count as its own: a fleet *: week-max or finish line never raises it past week_max 90
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-o", "provider": "claude", "home": "$PA", "implicit": true,
   "rules": {"week_max": 90, "window_max": 50, "free_below": 70}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true, "rules": {"week_soft_max": 95}}]}
EOF
alp_clean; printf '*:95\n' > "$(cfg_own lighthouse/week-max)"
use "$PA" "10 92"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALP pick --json)" 3 "implicit row (ORCA_ROW week_max 90) under week-max *:95: 92% refused, as before the pairs"
alp_clean; printf '*:97\n' > "$(cfg_own lighthouse/week-max-finish)"
use "$PA" "10 92"; use "$PP" "10 99"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/app")" 3 "…and a *:97 week-max-finish line never raises its finish"

# 7. Addendum fixture: budgets.json '*' global defaults + account-specific overrides (budgets row > budgets * > registry row > default)
alp_clean
cat > "$ALP_AF" <<EOF
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "$PA",
   "rules": {"week_soft_max": 60, "window_soft_max": 50}},
  {"label": "acct-b", "provider": "claude", "home": "$PB",
   "rules": {"week_soft_max": 35}},
  {"label": "acct-p", "provider": "claude", "home": "$PP", "primary": true,
   "rules": {"week_soft_max": 95}}]}
EOF
cat > "$ALP_BF" <<'EOF'
{"*": {"week_soft_max": 40, "week_hard_max": 70, "week_finish_hard_max": 80, "week_lend_hard_max": 30, "window_soft_max": 70, "window_hard_max": 90},
 "acct-b": {"week_soft_max": 55, "week_hard_max": 85}}
EOF
echo '{"acme": {"repos": ["acme-*"], "logins": ["acct-a"]}, "beta": {"repos": ["beta-*"], "logins": ["acct-b"]}}' > "$ALP_TF"
use "$PA" "65 50"; use "$PB" "10 50"; use "$PP" "10 99"; resets "$PA" "$TUE" 240
# On Tuesday (pace 39%): acct-a gets '*' week_soft_max 40 (overriding registry 60 -> 50% refused), while acct-b gets row override 55 (50% < 55% -> picked!), and zero unmatched-label stderr for '*'
ALP pick --repo "$PR/beta-one" >/dev/null
check "$(grep -c 'no login row' "$T/alp.err")" 0 "budgets.json '*' emits zero unmatched-label warning"
rm -f "$PA/usage-probe.json" "$PB/usage-probe.json"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/acme-one" --json)" 3 "budgets.json '*' week_soft_max 40 overrides registry row's 60 (acct-a at 50% refused on Tuesday)"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/beta-one" --json) $(field "['account']")" "0 acct-b" "budgets.json row override (acct-b week_soft_max 55) overrides '*' 40"
rm -f "$PA/usage-probe.json"; use "$PA" "65 35"; resets "$PA" "$TUE" 240
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/acme-one" --json) $(field "['account']")" "0 acct-a" "budgets.json '*' window_soft_max 70 overrides registry row's 50 (65% ≤ 70% passes)"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/app" --overdraw --json)" 3 "budgets.json '*' week_lend_hard_max 30 holds both tenant logins on non-tenant repo, even with --overdraw"
rm -f "$PA/usage-probe.json"; use "$PA" "10 75"
check "$(ACCOUNT_NOW=$TUE ALPF --repo "$PR/acme-one") $(field "['account']")" "0 acct-a" "budgets.json '*' week_finish_hard_max 80 raises receipted finish ceiling past '*' week_hard_max 70"
cat > "$ALP_BF" <<'EOF'
{"*": {"week_soft_max": 40, "week_hard_max": 70, "week_finish_hard_max": 80, "week_lend_hard_max": 30, "window_soft_max": 70, "window_hard_max": 90},
 "acct-b": {"week_soft_max": 55, "week_hard_max": 85, "week_lend_hard_max": 60}}
EOF
rm -f "$T/.acct-pairs.budgets.last"
check "$(ACCOUNT_NOW=$TUE ALP pick --repo "$PR/app" --json) $(field "['account']")" "0 acct-b" "budgets.json row week_lend_hard_max 60 overrides '*' 30"
alp_clean; rm_own "$PA" "$PB" "$PP" "$ALP_AF"

echo "agy-pick-orca: pick --provider antigravity judges Orca's card on this host (2026-11-06)"
AG1="$T/ag-one/.gemini"; AG2="$T/ag-two/.gemini"; mkdir -p "$AG1" "$AG2"
cat > "$T/orca-ag" <<'SH'
#!/bin/sh
if [ "$#" -ne 3 ] || [ "$1" != account ] || [ "$2" != list ] || [ "$3" != --json ]; then
  printf '%s\n' "orca: expected account list --json, got: $*" >&2
  exit 2
fi
printf '%s\n' call >> "$ORCA_AG_CALLS"
[ -f "$ORCA_AG_DOWN" ] && { printf '%s\n' "connect ECONNREFUSED" >&2; exit 1; }
cat "$ORCA_AG_JSON"
SH
chmod +x "$T/orca-ag"
check "$("$T/orca-ag" account list >/dev/null 2>&1; echo $?)" 2 "the orca stub refuses arguments without --json"
orca_ag_card() {   # FH WK UPDATED_OFFSET_S FH_RESET_OFFSET_S [STATUS [ERR]]
  [ "${KEEP_SEEN:-0}" = 1 ] || rm -f "$T/orca-ag.seen"
  python3 - "$T/orca-ag.json" "$WED" "$@" <<'PY'
import json, sys
out, wed, fh, wk, upd, fhr = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6])
st = sys.argv[7] if len(sys.argv) > 7 else "ok"
err = sys.argv[8] if len(sys.argv) > 8 else None
ms = lambda off: int((wed + off) * 1000)
ag = {"provider": "antigravity", "status": st, "updatedAt": ms(upd),
      "session": {"usedPercent": fh, "windowMinutes": 300, "resetsAt": ms(fhr)},
      "weekly": {"usedPercent": wk, "windowMinutes": 10080, "resetsAt": ms(259200)},
      "buckets": [{"name": "Gemini Models \u00b7 Weekly Limit Remaining", "usedPercent": wk, "windowMinutes": 10080, "resetsAt": ms(259200)},
                  {"name": "Gemini Models \u00b7 Five Hour Limit Remaining", "usedPercent": fh, "windowMinutes": 300, "resetsAt": ms(fhr)},
                  {"name": "Claude and GPT models \u00b7 Weekly Limit Remaining", "usedPercent": 0, "windowMinutes": 10080, "resetsAt": ms(259200)},
                  {"name": "Claude and GPT models \u00b7 Five Hour Limit Remaining", "usedPercent": 0, "windowMinutes": 300, "resetsAt": ms(fhr)}]}
if err:
    ag["error"] = err
doc = {"ok": True, "result": {"rateLimits": {
    "antigravity": ag,
    "cursor": {"provider": "cursor", "status": "ok", "updatedAt": ms(-60),
               "monthly": {"usedPercent": 5, "windowMinutes": 44640, "resetsAt": ms(864000)}}}}}
json.dump(doc, open(out, "w"))
PY
}
cat > "$ACCOUNTS_FILE.agp" <<EOF
{"accounts": [
  {"label": "spare", "provider": "claude", "home": "$S1", "rules": {"week_max": 70, "window_max": 50}},
  {"label": "main", "provider": "claude", "home": "$P1", "primary": true, "rules": {"week_max": 95, "window_max": 80}},
  {"label": "codex-own", "provider": "codex", "home": "$CXH", "rules": {"week_max": 90, "window_max": 50}},
  {"label": "agy-a", "provider": "antigravity", "home": "$AG1", "rules": {"week_max": 90, "window_max": 50}}]}
EOF
echo '{}' > "$T/vt/open.json"
reset; use "$S1" "10 10"; use "$P1" "10 10"; echo "13 10080" > "$CXH/stub-limits"
# signed in on their own: an earlier block's lo_reset (stuck-ships S2) removes the stub-login files
echo t@example.com > "$S1/stub-login"; echo p@example.com > "$P1/stub-login"
rm -f "$T/orca-ag.calls" "$T/orca-ag.down" "$T/orca-ag.seen"
AP() { agy_on "$AG1"; GEMINI_CLI_HOME="${AGRUN:-$AG1}" CODEX_HOME="$CXH" REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="${AG_TENANTS:-$T/vt/open.json}" \
  ACCOUNTS_FILE="${AG_ACCTS:-$ACCOUNTS_FILE.agp}" ACCOUNT_CODEX="$T/codex" ACCOUNT_ORCA="$T/orca-ag" \
  ACCOUNT_ORCA_SEEN="$T/orca-ag.seen" ACCOUNT_ORCA_FILE="$T/no-orca.json" ORCA_AG_CALLS="$T/orca-ag.calls" \
  ORCA_AG_DOWN="$T/orca-ag.down" ORCA_AG_JSON="$T/orca-ag.json" ACCOUNT_NOW=$WED A "$@"; }

# Reading 1 (2026-11-06 07:15 PST): 5h 0%, week 26%, with agy's "Limit Remaining" bucket names — usedPercent is used
orca_ag_card 0 26 -600 14400
: > "$T/orca-ag.calls"
check "$(AP pick --provider antigravity --repo "$PR/app" --json) $(field "['account'], d['provider'], d['env']['GEMINI_CLI_HOME'] == d['home']")" \
  "0 agy-a antigravity True" "a fresh Orca card under the ceiling (5h 0%, week 26% used): picks the Antigravity row"
has "$T/out" "week 26% < 90% (week ceiling), 5h 0% ≤ 50%" "…judged as percent used against week_max and window_max"
check "$(wc -l < "$T/orca-ag.calls" | tr -d ' ')" "1" "…asked Orca once"
check "$(AP pick --provider antigravity --repo "$PR/app" --cached --json) $(field "['account']") $(wc -l < "$T/orca-ag.calls" | tr -d ' ')" \
  "0 agy-a 1" "…--cached reads ORCA_SEEN without calling Orca again"
check "$(AP limits agy-a --cached --json) $(field "[0]['sampled'] == $WED - 600, d[0]['eligible']")" "0 True True" \
  "…limits() keeps Orca's own sample time (updatedAt), never now()"

# Reading 2: over the week ceiling (92% >= 90%) refuses; 5h at 100% locks even at default window_max 100
orca_ag_card 10 92 -300 14400
check "$(AP pick --provider antigravity --repo "$PR/app" --json)" 3 "a fresh card over the week ceiling (92% >= 90%): refused"
has "$T/out" "week 92% ≥ 90% (week ceiling)" "…naming the week ceiling refusal"
cat > "$ACCOUNTS_FILE.ag100" <<EOF
{"accounts": [{"label": "agy-a", "provider": "antigravity", "home": "$AG1", "rules": {"week_max": 90}}]}
EOF
orca_ag_card 100 26 -300 14400
check "$(AG_ACCTS="$ACCOUNTS_FILE.ag100" AP pick --provider antigravity --json)" 3 "5h at 100% with default window_max 100: still refused"
has "$T/out" "locked by Antigravity (five_hour)" "…locked by parse_orca's five_hour lock"
AG_FH_RESET="$(python3 -c 'import datetime as d,sys; print(d.datetime.fromtimestamp(float(sys.argv[1]) + 14400).strftime("%a %H:%M"))' "$WED")"
has "$T/out" "locked by Antigravity (five_hour); resets $AG_FH_RESET" "…naming the 5-hour window's reset, not the week's"
check "$(vpy 'import time; n = time.time(); r = {"label": "cx", "provider": "codex", "home": "/nonexistent-cx", "rules": {}}; lim = {"five_hour": 20, "seven_day": 100, "locked": ["five_hour", "seven_day"], "five_hour_resets": n + 3600, "seven_day_resets": n + 432000}; ok, why = a.judge(r, lim, n); print(ok, why.endswith(a.when(n + 432000)))' | tail -1)" \
  "False True" "a Codex lock over both windows names the latest reset, the week's"

# Clock trap: pace() weighs the 5h window at the card's sample time (updatedAt), never a later now()
# Sampled 40 min ago ($WED - 2400) with 4 h left then (20% elapsed at sample time; 33% elapsed at $WED): 25% > 20% pace
cat > "$ACCOUNTS_FILE.agpace" <<EOF
{"accounts": [{"label": "agy-a", "provider": "antigravity", "home": "$AG1", "rules": {"week_max": 90, "window_max": 20}}]}
EOF
orca_ag_card 25 26 -2400 12000
check "$(AG_ACCTS="$ACCOUNTS_FILE.agpace" AP pick --provider antigravity --json)" 3 "pace weighed at sample time (20% then, 33% now): 5h 25% refused"
has "$T/out" "5h 25% > 20%, over pace 20%" "…naming the 20% sample-time pace, not wall-clock 33%"
# Sampled 40 min ago with 3 h left then (40% elapsed at sample time): 25% < 40% pace with >= 10 headroom -> picked
orca_ag_card 25 26 -2400 8400
check "$(AG_ACCTS="$ACCOUNTS_FILE.agpace" AP pick --provider antigravity --json) $(field "['account']")" "0 agy-a" \
  "…under sample-time pace (25% < 40%): picked"
has "$T/out" "5h 25% under pace 40%" "…naming sample-time pace"

# Stale card (> 60 min old, and a future stamp): fails closed with its reason, live and --cached
orca_ag_card 0 26 -3660 14400
check "$(AP pick --provider antigravity --repo "$PR/app" --json)" 3 "a card 61 min old (> 60 min): refused (fails closed)"
has "$T/out" "limits unknown (Orca's antigravity reading is 61 min old, > 60 min)" "…saying the card's age and bound"
python3 -c 'import json,sys; json.dump({"antigravity": {"at": float(sys.argv[2]) - 3660, "limits": {"five_hour": 0, "seven_day": 10, "locked": []}}}, open(sys.argv[1], "w"))' "$T/orca-ag.seen" "$WED"
check "$(AP pick --provider antigravity --repo "$PR/app" --cached --json)" 3 "a stale cached card in ORCA_SEEN: refused too"
has "$T/out" "limits unknown (cached Orca antigravity reading is 61 min old, > 60 min)" "…saying the cached card's age"
orca_ag_card 0 26 3600 14400
check "$(AP pick --provider antigravity --repo "$PR/app" --json)" 3 "a card with a future timestamp (clock set back): refused"
has "$T/out" "limits unknown (Orca's antigravity reading has a future timestamp)" "…saying so"

# Headless Orca (orca_read_any false), card error, and Orca down: each fails closed, ignoring any fresh ORCA_SEEN
orca_ag_card 0 26 -300 14400
WED_SEED=$(python3 -c "print($WED - 120)")
WED=$WED_SEED AP pick --provider antigravity --repo "$PR/app" --json > /dev/null   # seeds a fresh ORCA_SEEN (>CACHE_S ago, <ORCA_MAX_AGE_S)
cat > "$T/orca-ag.json" <<'J'
{"ok": true, "result": {"rateLimits": {"claude": null, "antigravity": null,
  "cursor": {"provider": "cursor", "status": "unavailable", "usageMetadata": {"failureKind": "missing-credentials"}}}}}
J
check "$(AP pick --provider antigravity --repo "$PR/app" --json)" 3 "a headless Orca (orca_read_any false): refused, fresh ORCA_SEEN notwithstanding"
has "$T/out" "limits unknown (Orca listed no agent's reading: headless or not ready)" "…with the headless reason"
KEEP_SEEN=1 orca_ag_card 0 26 -300 14400 error "token expired"
check "$(AP pick --provider antigravity --repo "$PR/app" --json)" 3 "an errored Antigravity card while another agent is ok: refused"
has "$T/out" "limits unknown (Orca's antigravity card: token expired)" "…with Orca's card error"
: > "$T/orca-ag.down"
check "$(AP pick --provider antigravity --repo "$PR/app" --json)" 3 "Orca down (ECONNREFUSED): refused"
has "$T/out" "limits unknown (Orca unreadable:" "…with the unreadable reason"
rm -f "$T/orca-ag.down"
orca_ag_card 0 26 -300 14400

# Two Antigravity rows enabled at this host's home: refused with that reason; parking one picks the enabled one
cat > "$ACCOUNTS_FILE.ag2" <<EOF
{"accounts": [
  {"label": "agy-a", "provider": "antigravity", "home": "$AG1", "rules": {"week_max": 90, "window_max": 50}},
  {"label": "agy-b", "provider": "antigravity", "home": "$AG1", "rules": {"week_max": 90, "window_max": 50}}]}
EOF
: > "$T/orca-ag.calls"
check "$(AG_ACCTS="$ACCOUNTS_FILE.ag2" AP pick --provider antigravity --repo "$PR/app" --json)" 3 \
  "two Antigravity rows enabled here: refused (Orca's card names no account)"
has "$T/out" "2 antigravity rows enabled for" "…naming the count"
has "$T/out" "(agy-a, agy-b): shared login home" "…and both labels with the reason"
check "$(wc -l < "$T/orca-ag.calls" | tr -d ' ')" "0" "…without calling Orca"
cat > "$ACCOUNTS_FILE.ag2p" <<EOF
{"accounts": [
  {"label": "agy-a", "provider": "antigravity", "home": "$AG1", "rules": {"week_max": 90, "window_max": 50}},
  {"label": "agy-b", "provider": "antigravity", "home": "$AG1", "enabled": false, "rules": {"week_max": 90, "window_max": 50}}]}
EOF
check "$(AG_ACCTS="$ACCOUNTS_FILE.ag2p" AP pick --provider antigravity --repo "$PR/app" --json) $(field "['account']")" "0 agy-a" \
  "…with the second row parked (enabled: false), one is enabled here and picked"

# A tenant's own Antigravity row (agy-pick-orca's landing review, pick B): a live pick on an unread card fails closed,
# never the tenant fallback; the vendor fence's --cached read still answers the tenant's own row
echo '{"owner": {"repos": ["app"], "logins": ["main", "agy-a"]}}' > "$T/vt/agt.json"
APT() { AG_TENANTS="$T/vt/agt.json" AP "$@"; }
orca_ag_card 99 99 -7200 14400
rm -f "$T/orca-ag.seen"
check "$(APT pick --provider antigravity --repo "$PR/app" --json)" 3 "a tenant's row, its card 2 h old at 99%: a live pick refuses (no tenant fallback)"
has "$T/out" "limits unknown (Orca's antigravity reading is 120 min old, > 60 min)" "…with the card's age"
orca_ag_card 0 26 -300 14400 error "token expired"
check "$(APT pick --provider antigravity --repo "$PR/app" --json)" 3 "…an errored card on the tenant's row: refused too"
check "$(APT pick --provider antigravity --repo "$PR/app" --cached --json) $(field "['account'], d['owns']")" "0 agy-a True" \
  "…the --cached read (the vendor fence's) still answers the tenant's own row"
orca_ag_card 99 99 -300 14400
check "$(APT pick --provider antigravity --repo "$PR/app" --json)" 3 "…a fresh card at 99% on the tenant's row: refused by the ceiling"
has "$T/out" "week 99% ≥ 90% (week ceiling)" "…naming it"
orca_ag_card 0 26 -300 14400
check "$(APT pick --provider antigravity --repo "$PR/app" --json) $(field "['account'], d['owns']")" "0 agy-a True" "…a fresh card with room: picked, owning the repo"
rm -f "$T/orca-ag.seen"
check "$(AP check)" 0 "account check passes with no Orca card cached"
has "$T/out" "⚠   agy-a: antigravity, picks from Orca's card; limits unknown (no Orca antigravity reading cached)" "…marking the row ⚠ with the reason"

# Row on another host (missing dir, or home != run_home("antigravity")): refused with its reason, Orca unasked
cat > "$ACCOUNTS_FILE.aghost" <<EOF
{"accounts": [
  {"label": "agy-away", "provider": "antigravity", "home": "$T/other-host-gemini", "rules": {"week_max": 90, "window_max": 50}},
  {"label": "agy-wrong", "provider": "antigravity", "home": "$AG2", "rules": {"week_max": 90, "window_max": 50}}]}
EOF
: > "$T/orca-ag.calls"
check "$(AG_ACCTS="$ACCOUNTS_FILE.aghost" AP pick --provider antigravity --repo "$PR/app" --json)" 3 \
  "rows on another host or another home: refused"
has "$T/out" "not set up on this machine ($T/other-host-gemini missing)" "…missing dir refused as not on this machine"
has "$T/out" "Orca's agy card names no account" "…another home cannot borrow the native home's Orca card"
check "$(wc -l < "$T/orca-ag.calls" | tr -d ' ')" "0" "…without calling Orca"

# Claude and Codex picks in the same registry: unchanged, and Orca is never called for them
: > "$T/orca-ag.calls"
check "$(AP pick --repo "$PR/app" --json) $(field "['account'], d['provider']")" "0 spare claude" "Claude pick alongside the agy row: unchanged"
check "$(AP pick --provider codex --repo "$PR/app" --json) $(field "['account'], d['provider']")" "0 codex-own codex" "Codex pick alongside the agy row: unchanged"
check "$(wc -l < "$T/orca-ag.calls" | tr -d ' ')" "0" "…neither called Orca"

# Combined: when both `agy` and Orca are present, live `agy -p /quota` wins over a stale Orca card, and Orca's fresh card backs up a failing `agy`
orca_ag_card 99 99 -7200 14400
rm -f "$AG1/usage-probe.json" "$AG1/stub-mode" "$T/orca-ag.seen"
python3 - "$AG1/stub-quota.json" "$WED" <<'PY'
import datetime as dt, json, sys
out, wed = sys.argv[1], int(float(sys.argv[2]))
iso = lambda d: dt.datetime.fromtimestamp(wed + d, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
json.dump({"status": "completed", "command": {"name": "quota", "data": {"description": "Google AI Pro", "groups": [
    {"name": "Gemini Models", "buckets": [
        {"id": "g5", "name": "Five Hour Limit Remaining", "window": "5h", "disabled": False, "remaining_fraction": 0.90, "reset_time": iso(7200)},
        {"id": "gw", "name": "Weekly Limit Remaining", "window": "168h", "disabled": False, "remaining_fraction": 0.80, "reset_time": iso(259200)}]}]}}},
    open(out, "w"))
PY
: > "$T/orca-ag.calls"
check "$(ACCOUNT_AGY="$T/agy-probe" AP pick --provider antigravity --repo "$PR/app" --json) $(field "['account']") $(wc -l < "$T/orca-ag.calls" | tr -d ' ')" \
  "0 agy-a 0" "both agy and Orca present: live agy probe answers directly without calling a stale Orca"
python3 -c 'import json,sys; p,t=sys.argv[1],int(float(sys.argv[2])); d=json.load(open(p)); d["at"]=t-3600; json.dump(d,open(p,"w"))' "$AG1/usage-probe.json" "$WED"
echo fail > "$AG1/stub-mode"
orca_ag_card 0 95 -120 14400
check "$(ACCOUNT_AGY="$T/agy-probe" AP pick --provider antigravity --repo "$PR/app" --json)" 3 \
  "…when agy -p /quota fails and Orca's fresh card is over ceiling (95%), live pick refuses"
check "$(ACCOUNT_AGY="$T/agy-probe" AP pick --provider antigravity --repo "$PR/app" --cached --json)" 3 \
  "…and --cached honours the newer Orca reading over the older usage-probe.json"
check "$(ACCOUNT_AGY="$T/agy-probe" AP check)" 0 "…account check passes when Orca's card is newer than usage-probe.json"
has "$T/out" "agy-a: antigravity, picks from Orca's card; Orca card 2 min old" "…and check names the newer Orca card's age, not the hour-old probe"
rm -f "$AG1/usage-probe.json"
orca_ag_card 0 26 -300 14400
check "$(ACCOUNT_AGY="$T/agy-probe" AP pick --provider antigravity --repo "$PR/app" --json) $(field "['account']")" \
  "0 agy-a" "…when agy -p /quota fails and Orca's fresh card has room, it backs agy up"
rm -f "$AG1/stub-mode" "$AG1/usage-probe.json"

echo "fix-agy-account-row: email match, Drive-backed logins.json, cache validation, and cmd_limits (2026-11-07)"
# F3: signed-in email mismatch in agy.log or cached usage-probe.json refuses live and --cached (even on tenant/confined); parked row yields
ag_clean; ag_fixture both 0.80 0.84 7200
printf 'Info 2026-10-07T12:00:00Z Headless auth: authenticated as "other-agy-id"\n' > "$AG_HOME/antigravity-cli/logs/agy.log"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json)" 3 "agy.log signed in as another login: live pick refuses"
has "$T/out" "agy is signed in as other-agy-id, not acct-agy-id (acct-agy)" "…naming signed-in vs expected email"
check "$(AGR pick --provider antigravity --repo "$PR/autopilot-one" --cached --json)" 3 \
  "…and --cached on the tenant's confined repo refuses too (never unread_own fallback)"
printf 'Info 2026-10-07T12:00:00Z Headless auth: authenticated as "ACCT-AGY-ID"\n' > "$AG_HOME/antigravity-cli/logs/agy.log"
check "$(AGR pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account']")" "0 acct-agy" \
  "…case-insensitive email match passes"
: > "$AG_HOME/antigravity-cli/logs/agy.log"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["limits"]["email"]="stale-other-id"; json.dump(d,open(p,"w"))' "$AG_HOME/usage-probe.json"
check "$(AGR pick --provider antigravity --repo "$PR/autopilot-one" --cached --json)" 3 \
  "cached usage-probe.json stamped with another email: refused under --cached"
has "$T/out" "agy is signed in as stale-other-id, not acct-agy-id (acct-agy)" "…naming the stamped email mismatch"
printf 'Info 2026-10-07T12:00:00Z Headless auth: authenticated as "acct-agy-id"\n' > "$AG_HOME/antigravity-cli/logs/agy.log"
ag_clean
orca_ag_card 0 26 -300 14400
check "$(AG_ACCTS="$ACCOUNTS_FILE.ag2p" AP limits --all --parked --json) $(python3 -c "import json; print([(o['label'], o['limits'] is not None) for o in json.load(open('$T/out'))])")" \
  "0 [('agy-a', True), ('agy-b', False)]" "limits --all --parked: parked agy row beside enabled row gets limits=None, never duplicating the active gemini home"

# F4: Drive-symlink logins.json: fail-closed with no copy outside claude-host, refreshed under claude-host, served from copy after, and corrupt plain file refused
mkdir -p "$T/ag-ldrive"
echo '{"logins": {"acct-agy": {"email": "acct-agy-id"}}}' > "$T/ag-ldrive/logins.json"
ln -s "$T/ag-ldrive/logins.json" "$T/ag-logins-link.json"
rm -f "$T/.ag-logins-link.json.last"
ag_fixture both 0.80 0.84 7200
AGL() { agy_on "$AG_HOME"; REGATTA_DRIVE_ROOTS="$T/ag-ldrive" REGATTA_CLAUDE_HOST="$1" GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$AG_ACC" \
  TENANTS_FILE="$AG_TEN" ACCOUNT_LOGINS="$T/ag-logins-link.json" ACCOUNT_AGY="$T/agy-probe" ACCOUNT_ORCA_FILE="$T/no-orca.json" \
  ACCOUNT_ORCA_SEEN="$T/ag-orca-seen.json" ACCOUNT_NOW=$WED python3 "$B/account" "${@:2}" > "$T/out" 2>&1; echo $?; }
check "$(AGL 0 pick --provider antigravity --repo "$PR/regatta" --json)" 3 \
  "Drive-linked logins.json with no local copy outside claude-host: pick fails closed"
has "$T/out" "ag-logins-link.json cannot be read outside claude-host" "…saying the local copy is missing"
check "$(AGL 1 pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account'], d.get('email')")" \
  "0 acct-agy acct-agy-id" "under claude-host: Drive link read and email returned"
check "$(if test -f "$T/.ag-logins-link.json.last"; then echo 0; else echo 1; fi)" 0 "…and .logins.json.last refreshed beside the link"
echo '{"logins": {"acct-agy": {"email": "changed-on-drive"}}}' > "$T/ag-ldrive/logins.json"
check "$(AGL 0 pick --provider antigravity --repo "$PR/regatta" --cached --json) $(field "['account'], d.get('email')")" \
  "0 acct-agy acct-agy-id" "outside claude-host: refreshed local copy answers without opening Drive"
echo '{corrupt' > "$T/ag-logins-bad.json"
check "$(agy_on "$AG_HOME"; ACCOUNT_LOGINS="$T/ag-logins-bad.json" GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$AG_ACC" TENANTS_FILE="$AG_TEN" \
  ACCOUNT_AGY="$T/agy-probe" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_ORCA_SEEN="$T/ag-orca-seen.json" ACCOUNT_NOW=$WED \
  python3 "$B/account" pick --provider antigravity --repo "$PR/regatta" --cached --json > "$T/out" 2>&1; echo $?)" 3 \
  "corrupt plain logins.json with no copy: pick fails closed rather than omitting email"
ag_clean

# F5: newer stale ORCA_SEEN supersedes older usage-probe.json under --cached; malformed usage-probe.json fields never raise TypeError
python3 -c 'import json,sys; json.dump({"at": float(sys.argv[2])-7200, "limits": {"plan": "Pro", "five_hour": 5, "five_hour_resets": float(sys.argv[2])+7200, "seven_day": 20, "seven_day_resets": float(sys.argv[2])+86400, "locked": [], "kinds": ["five_hour", "seven_day"]}}, open(sys.argv[1], "w"))' "$AG1/usage-probe.json" "$WED"
python3 -c 'import json,sys; json.dump({"antigravity": {"at": float(sys.argv[2])-3720, "limits": {"five_hour": 10, "seven_day": 95, "locked": []}}}, open(sys.argv[1], "w"))' "$T/orca-ag.seen" "$WED"
check "$(AP pick --provider antigravity --repo "$PR/app" --cached --json)" 3 \
  "newer ORCA_SEEN (62m old) past ORCA_MAX_AGE_S refuses rather than falling back to 2h-old usage-probe.json"
has "$T/out" "limits unknown (cached Orca antigravity reading is 62 min old, > 60 min)" "…reporting the stale Orca card reason"
rm -f "$T/orca-ag.seen"
echo '{"at": null, "limits": {"five_hour": 10, "seven_day": 20}}' > "$AG1/usage-probe.json"
check "$(AP pick --provider antigravity --repo "$PR/app" --cached --json)" 3 "malformed at: null in usage-probe.json: no TypeError, treated as unread"
echo '{"at": 1700000000, "limits": "bad"}' > "$AG1/usage-probe.json"
check "$(AP limits --all --cached --json) $(python3 -c "import json; print([o['limits'] for o in json.load(open('$T/out')) if o['label']=='agy-a'])")" \
  "0 [None]" "malformed non-dict limits in usage-probe.json: no TypeError, treated as None"
rm -f "$AG1/usage-probe.json"

# F6: cmd_limits --hide provider, --hide antigravity:FAMILY on Orca fallback, orca_wake re-read, and here_providers
orca_ag_card 0 26 -300 14400
python3 - "$T/orca-ag.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); ag = d["result"]["rateLimits"]["antigravity"]
ag["weekly"]["usedPercent"] = 85
for b in ag["buckets"]:
    if "Claude" in b["name"]:
        b["usedPercent"] = 85
json.dump(d, open(sys.argv[1], "w"))
PY
check "$(AP limits --all --orca --hide antigravity --json) $(python3 -c "import json; print([o['label'] for o in json.load(open('$T/out')) if o['provider']=='antigravity'])")" \
  "0 []" "--hide antigravity hides both the registry row and Orca's card"
check "$(AP limits --all --hide 'antigravity:Claude/GPT' --json) $(python3 -c "import json; print([(o['limits']['seven_day'], len(o['limits']['buckets'])) for o in json.load(open('$T/out')) if o['label']=='agy-a'])")" \
  "0 [(26, 2)]" "--hide antigravity:Claude/GPT filters buckets and recomputes seven_day on an Orca-backed row"
check "$(AG_ACCTS="$ACCOUNTS_FILE.aghost" AP limits --all --orca --json) $(python3 -c "import json; print([(o['label'], o.get('via'), o['limits'] is not None) for o in json.load(open('$T/out')) if o['provider']=='antigravity'])")" \
  "0 [('agy-away', None, False), ('agy-wrong', None, False), ('antigravity', 'orca', True)]" \
  "non-run_home rows with limits=None do not suppress Orca's live antigravity card"
cat > "$T/orca-ag-wake" <<'SH'
#!/bin/sh
if [ "$1" = open ] && [ "$2" = --json ]; then
  printf '%s\n' open >> "$ORCA_AG_OPENS"
  cp "$ORCA_AG_FRESH" "$ORCA_AG_JSON"
  printf '%s\n' '{"ok":true}'
  exit 0
fi
exec "$ORCA_AG_LIST" "$@"
SH
chmod +x "$T/orca-ag-wake"
orca_ag_card 0 26 -30 14400; cp "$T/orca-ag.json" "$T/orca-ag.fresh"
orca_ag_card 0 26 -3720 14400
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["result"]["rateLimits"]["cursor"]["updatedAt"]=d["result"]["rateLimits"]["antigravity"]["updatedAt"]; json.dump(d,open(p,"w"))' "$T/orca-ag.json"
rm -f "$T/orca-ag.wake" "$T/orca-ag.opens" "$T/orca-ag.seen"
check "$(agy_on "$AG1"; CLAUDE_UNATTENDED= ACCOUNT_ORCA_WAKE="$T/orca-ag.wake" ACCOUNT_ORCA_WAKE_WAIT=6 ORCA_AG_OPENS="$T/orca-ag.opens" ORCA_AG_FRESH="$T/orca-ag.fresh" ORCA_AG_LIST="$T/orca-ag" \
  ACCOUNT_ORCA="$T/orca-ag-wake" GEMINI_CLI_HOME="$AG1" CODEX_HOME="$CXH" REGATTA_CONFIG="$T/cfg-vt" TENANTS_FILE="$T/vt/open.json" \
  ACCOUNTS_FILE="$ACCOUNTS_FILE.agp" ACCOUNT_CODEX="$T/codex" ACCOUNT_ORCA_SEEN="$T/orca-ag.seen" ACCOUNT_ORCA_FILE="$T/no-orca.json" \
  ORCA_AG_CALLS="$T/orca-ag.calls" ORCA_AG_DOWN="$T/orca-ag.down" ORCA_AG_JSON="$T/orca-ag.json" ACCOUNT_NOW=$WED \
  A limits --all --orca --json) $(python3 -c "import json; print([(o['label'], o.get('report', False), (o['limits'] or {}).get('seven_day')) for o in json.load(open('$T/out')) if o['provider']=='antigravity'])") $(wc -l < "$T/orca-ag.opens" | tr -d ' ')" \
  "0 [('agy-a', False, 26)] 1" "limits --all --orca wakes a >60m unfocused Orca, populates agy-a's limits, and suppresses a duplicate card"

echo "fix-agy-account-row-2: provider-scoped logins.json checks, share-only logins.json, ship email mismatch, and limits email refusal (2026-11-07)"
# G1: Codex picks ignore unreadable/unseeded/share-only logins.json; Claude picks follow main's login guard (an unseeded link
# outside claude-host refuses only the primary, a corrupt file refuses every row); share-only dict works for Antigravity too
# while non-dict logins fails closed. The Claude homes are signed in, as the guard needs.
mkdir -p "$T/f2-drive" "$T/f2-c1" "$T/f2-c2" "$T/f2-cx" "$T/f2-ag/.gemini/antigravity-cli/logs"
echo c@example.com > "$T/f2-c1/stub-login"
echo p@example.com > "$T/f2-c2/stub-login"
bare_login "$T/f2-c1/.claude.json" u-f2-c1 c@example.com
bare_login "$T/f2-c2/.claude.json" u-f2-c2 p@example.com
python3 -c 'import json,sys; t=float(sys.argv[2]); json.dump({"at":t-30,"limits":{"five_hour":10,"five_hour_resets":t+7200,"seven_day":20,"seven_day_resets":t+86400,"locked":[]}}, open(sys.argv[1],"w"))' "$T/f2-c1/usage-probe.json" "$WED"
python3 -c 'import json,sys; t=float(sys.argv[2]); json.dump({"at":t-30,"limits":{"five_hour":10,"five_hour_resets":t+7200,"seven_day":20,"seven_day_resets":t+86400,"locked":[]}}, open(sys.argv[1],"w"))' "$T/f2-c2/usage-probe.json" "$WED"
python3 -c 'import json,sys; t=float(sys.argv[2]); json.dump({"at":t-30,"limits":{"plan":"pro","five_hour":10,"five_hour_resets":t+7200,"seven_day":20,"seven_day_resets":t+86400,"locked":[]}}, open(sys.argv[1],"w"))' "$T/f2-cx/usage-probe.json" "$WED"
python3 -c 'import json,sys; t=float(sys.argv[2]); json.dump({"at":t-30,"limits":{"plan":"Pro","five_hour":10,"five_hour_resets":t+7200,"seven_day":20,"seven_day_resets":t+86400,"locked":[],"kinds":["five_hour","seven_day"]}}, open(sys.argv[1],"w"))' "$T/f2-ag/.gemini/usage-probe.json" "$WED"
cat > "$T/f2-accounts.json" <<EOF
{"accounts": [
  {"label": "primary-c", "provider": "claude", "primary": true, "home": "$T/f2-c1", "rules": {"week_max": 90, "window_max": 80}},
  {"label": "sib-c", "provider": "claude", "home": "$T/f2-c2", "email": "p@example.com", "rules": {"week_max": 90, "window_max": 80}},
  {"label": "codex-main", "provider": "codex", "home": "$T/f2-cx", "rules": {"week_max": 90, "window_max": 80}},
  {"label": "agy-row", "provider": "antigravity", "home": "$T/f2-ag/.gemini", "rules": {"week_max": 90, "window_max": 80}}]}
EOF
echo '{}' > "$T/f2-tenants.json"
echo '{"logins": {"agy-row": {"email": "g@example.com"}}}' > "$T/f2-drive/logins.json"
ln -sf "$T/f2-drive/logins.json" "$T/f2-logins-link.json"
rm -f "$T/.f2-logins-link.json.last" "$P1/account-ships.json"
F2() { agy_on "$T/f2-ag/.gemini"; REGATTA_DRIVE_ROOTS="$T/f2-drive" REGATTA_CLAUDE_HOST="${F2_HOST:-0}" GEMINI_CLI_HOME="$T/f2-ag/.gemini" CODEX_HOME="$T/f2-cx" \
  ACCOUNTS_FILE="${F2_ACCTS:-$T/f2-accounts.json}" TENANTS_FILE="${F2_TEN:-$T/f2-tenants.json}" ACCOUNT_LOGINS="${F2_LOGINS:-$T/f2-logins-link.json}" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_ORCA_SEEN="$T/no-orca-seen.json" ACCOUNT_AGY="$T/no-agy-bin" \
  ACCOUNT_NOW=$WED python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
check "$(F2 pick --provider claude --repo "$PR/app" --cached --json) $(field "['account']")" "0 sib-c" \
  "unseeded Drive logins.json outside claude-host: the login guard refuses the primary, the Claude sibling is picked"
check "$(F2 pick --provider codex --repo "$PR/app" --cached --json) $(field "['account']")" "0 codex-main" \
  "unseeded Drive logins.json outside claude-host: Codex pick succeeds"
echo '{"share": ["x@example.com"]}' > "$T/f2-share-only.json"
check "$(F2_LOGINS="$T/f2-share-only.json" F2 pick --provider claude --repo "$PR/app" --cached --json) $(field "['account']")" "0 primary-c" \
  "share-only logins.json without logins key: Claude pick succeeds"
check "$(F2_LOGINS="$T/f2-share-only.json" F2 pick --provider codex --repo "$PR/app" --cached --json) $(field "['account']")" "0 codex-main" \
  "share-only logins.json without logins key: Codex pick succeeds"
check "$(F2_LOGINS="$T/f2-share-only.json" F2 pick --provider antigravity --repo "$PR/app" --cached --json) $(field "['account']")" "0 agy-row" \
  "share-only logins.json without logins key: Antigravity pick treats missing logins as empty dict"
echo '{"logins": []}' > "$T/f2-bad-shape.json"
check "$(F2_LOGINS="$T/f2-bad-shape.json" F2 pick --provider antigravity --repo "$PR/app" --cached --json)" 3 \
  "logins.json with non-dict logins value still fails closed for Antigravity"
for bad in '{"email": ""}' '{"email": 42}' '"g@example.com"'; do
  echo "{\"logins\": {\"agy-row\": $bad}}" > "$T/f2-bad-entry.json"
  check "$(F2_LOGINS="$T/f2-bad-entry.json" F2 pick --provider antigravity --repo "$PR/app" --cached --json)" 3 \
    "an Antigravity row's logins entry $bad that does not read: refused, as the login guard refuses a Claude row's"
  has "$T/out" "its login cannot be checked" "…saying its login cannot be checked"
done
echo '{corrupt' > "$T/f2-corrupt.json"
check "$(F2_LOGINS="$T/f2-corrupt.json" F2 pick --provider claude --repo "$PR/app" --cached --json)" 3 \
  "corrupt logins.json: the login guard refuses every Claude row"
has "$T/out" "its login cannot be checked" "…naming the logins file that does not read"
cat > "$T/f2-accounts-disabled.json" <<EOF
{"accounts": [
  {"label": "primary-c", "provider": "claude", "primary": true, "enabled": false, "home": "$T/f2-c1", "rules": {"week_max": 90, "window_max": 80}},
  {"label": "sib-c", "provider": "claude", "home": "$T/f2-c2", "email": "p@example.com", "rules": {"week_max": 90, "window_max": 80}}]}
EOF
printf '{"shipA": {"label": "primary-c", "at": %d}}\n' "${WED%.*}" > "$P1/account-ships.json"
check "$(F2_ACCTS="$T/f2-accounts-disabled.json" F2_LOGINS="$T/f2-share-only.json" F2 pick --ship shipA --provider claude --repo "$PR/app" --cached --json) $(field "['account']")" \
  "0 sib-c" "pick --ship moves off a disabled pinned Claude row to its sibling"
has "$T/out" "ship shipA moved: primary-c is disabled" "…pinned-row path moved shipA off disabled primary-c"
printf '{"shipAg": {"label": "agy-row", "at": %d}}\n' "${WED%.*}" > "$P1/account-ships.json"
check "$(F2_LOGINS="$T/f2-corrupt.json" F2 pick --ship shipAg --provider antigravity --repo "$PR/app" --json) $(python3 -c "import json; print(json.load(open('$P1/account-ships.json'))['shipAg']['at'])")" \
  "3 ${WED%.*}" "corrupt logins.json on pinned Antigravity row: fails closed in gone chain without mutating account-ships.json"

# G2: pick --ship --cached rejects pinned Antigravity row whose cached usage-probe.json has mismatched email (primary and own-tenant)
cat > "$T/f2-ag-ship-accts.json" <<EOF
{"accounts": [
  {"label": "agy-prim", "provider": "antigravity", "primary": true, "tenant": "acct-ten", "home": "$T/f2-ag/.gemini", "email": "g@example.com", "rules": {"week_max": 90, "window_max": 80}}]}
EOF
echo '{"acct-ten": {"repos": ["app"], "logins": ["agy-prim"]}}' > "$T/f2-ag-ship-ten.json"
python3 -c 'import json,sys; p=sys.argv[1]; d=json.load(open(p)); d["limits"]["email"]="other@example.com"; json.dump(d,open(p,"w"))' "$T/f2-ag/.gemini/usage-probe.json"
printf '{"shipP": {"label": "agy-prim", "at": %d}, "shipC": {"label": "agy-prim", "at": %d}}\n' "${WED%.*}" "${WED%.*}" > "$P1/account-ships.json"
check "$(F2_ACCTS="$T/f2-ag-ship-accts.json" F2_TEN="$T/f2-ag-ship-ten.json" F2_LOGINS="$T/f2-share-only.json" F2 pick --ship shipP --provider antigravity --repo "$PR/other" --cached --json)" \
  "3" "pick --ship --cached on primary Antigravity row with mismatched cached email: refused (not limits unknown)"
has "$T/out" "ship shipP stays on agy-prim and waits: agy is signed in as other@example.com, not g@example.com (agy-prim)" "…pinned primary ship waits with email mismatch"
cat > "$T/f2-ag-ten-accts.json" <<EOF
{"accounts": [
  {"label": "agy-ten", "provider": "antigravity", "primary": false, "tenant": "acct-ten", "home": "$T/f2-ag/.gemini", "email": "g@example.com", "rules": {"week_max": 90, "window_max": 80}}]}
EOF
echo '{"acct-ten": {"repos": ["app"], "logins": ["agy-ten"]}}' > "$T/f2-ag-ship-ten2.json"
printf '{"shipC": {"label": "agy-ten", "at": %d}}\n' "${WED%.*}" > "$P1/account-ships.json"
check "$(F2_ACCTS="$T/f2-ag-ten-accts.json" F2_TEN="$T/f2-ag-ship-ten2.json" F2_LOGINS="$T/f2-share-only.json" F2 pick --ship shipC --provider antigravity --repo "$PR/app" --cached --json)" \
  "3" "pick --ship --cached on tenant Antigravity row with mismatched cached email: refused (not tenant limits-unknown fallback)"
has "$T/out" "ship shipC stays on agy-ten and waits: agy is signed in as other@example.com, not g@example.com (agy-ten)" "…pinned tenant ship waits with email mismatch"
rm -f "$P1/account-ships.json"

# G3: account limits fails closed on Antigravity row without inline email when logins.json is unreadable, even if signed in as another email
printf 'Info 2026-10-07T12:00:00Z Headless auth: authenticated as "other@example.com"\n' > "$T/f2-ag/.gemini/antigravity-cli/logs/agy.log"
check "$(F2 limits agy-row --json) $(python3 -c "import json; o=json.load(open('$T/out'))[0]; print(o['eligible'], 'cannot be read outside claude-host' in o['why'])")" \
  "0 False True" "account limits on Antigravity row with unseeded Drive logins.json outside claude-host: eligible=False"
check "$(F2_LOGINS="$T/f2-corrupt.json" F2 limits agy-row --json) $(python3 -c "import json; o=json.load(open('$T/out'))[0]; print(o['eligible'], 'does not read' in o['why'])")" \
  "0 False True" "account limits on Antigravity row with corrupt logins.json: eligible=False"

echo "fix-agy-account-row-3: real agy logs/HOME, Orca CACHE_S throttle, probe_at precedence, and confined lend_max (2026-11-07)"
# H1: agy_email reads cli.log and newest log/cli-*.log ahead of logs/agy.log, strips trailing periods, and probe_agy sets HOME on .gemini and reads --log-file
AG_DOT_USER="$T/ag-dot-user"
AG_DOT="$AG_DOT_USER/.gemini"
mkdir -p "$AG_DOT/antigravity-cli/log" "$AG_DOT/antigravity-cli/logs"
python3 - "$AG_DOT/stub-quota.json" "$WED" <<'PY'
import datetime as dt, json, sys
out, wed = sys.argv[1], int(float(sys.argv[2]))
iso = lambda d: dt.datetime.fromtimestamp(wed + d, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
json.dump({"status": "completed", "command": {"name": "quota", "data": {"description": "Google AI Pro", "groups": [
    {"name": "Gemini Models", "buckets": [
        {"id": "g5", "name": "Five Hour Limit Remaining", "window": "5h", "disabled": False, "remaining_fraction": 0.80, "reset_time": iso(7200)},
        {"id": "gw", "name": "Weekly Limit Remaining", "window": "168h", "disabled": False, "remaining_fraction": 0.80, "reset_time": iso(259200)}]}]}}},
    open(out, "w"))
PY
cat > "$T/h1-accts.json" <<EOF
{"accounts": [{"label": "agy-dot", "provider": "antigravity", "home": "$AG_DOT", "email": "g@example.com",
               "rules": {"week_max": 90, "window_max": 80}}]}
EOF
echo '{}' > "$T/h1-ten.json"
printf 'Info Headless auth: authenticated as "g@example.com"\n' > "$AG_DOT/antigravity-cli/logs/agy.log"
printf 'Successfully authenticated as other@example.com.\n' > "$AG_DOT/antigravity-cli/cli.log"
H1() { agy_on "$AG_DOT"; GEMINI_CLI_HOME="$AG_DOT" ACCOUNTS_FILE="$T/h1-accts.json" TENANTS_FILE="$T/h1-ten.json" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_ORCA_SEEN="$T/h1-seen.json" ACCOUNT_AGY="$T/agy-probe" \
  AGY_SEEN_HOME_FILE="$T/h1-seen-home" ACCOUNT_NOW=$WED python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
check "$(H1 pick --provider antigravity --repo "$PR/app" --json)" 3 \
  "cli.log ahead of logs/agy.log and trailing period stripped: mismatched other@example.com. refused"
has "$T/out" "agy is signed in as other@example.com, not g@example.com (agy-dot)" "…trailing period stripped from parsed address"
rm -f "$AG_DOT/usage-probe.json"
check "$(AGY_STUB_LOG_LINE='Print mode: authenticated as g@example.com' H1 pick --provider antigravity --repo "$PR/app" --json) $(field "['account']")" \
  "0 agy-dot" "a stale cli.log login yields to the probe's own --log-file naming the row's login (finish review, 2026-11-07)"
rm -f "$AG_DOT/usage-probe.json"
sleep 1
printf 'Already authenticated as g@example.com.\n' > "$AG_DOT/antigravity-cli/log/cli-20261107.log"
rm -f "$AG_DOT/usage-probe.json" "$T/h1-seen-home"
# login_road.environment: agy reads HOME/.gemini on Linux and macOS alike (no GEMINI_CLI_HOME in its binary), so
# the probe's HOME is the .gemini parent on both (the landing review, 2026-12-08)
probe_home="$AG_DOT_USER"
check "$(H1 pick --provider antigravity --repo "$PR/app" --json) $(field "['account']") $(cat "$T/h1-seen-home")" \
  "0 agy-dot $probe_home" "newest log/cli-*.log with trailing period matches g@example.com, and probe_agy's HOME is the .gemini parent"
rm -f "$AG_DOT/antigravity-cli/cli.log" "$AG_DOT/antigravity-cli/log/cli-20261107.log" "$AG_DOT/usage-probe.json"
check "$(AGY_STUB_LOG_LINE='Successfully authenticated as other@example.com.' H1 pick --provider antigravity --repo "$PR/app" --json)" 3 \
  "probe_agy parses --log-file ahead of fallback logs/agy.log and refuses mismatched live login"
has "$T/out" "agy is signed in as other@example.com, not g@example.com (agy-dot)" "…naming the --log-file email mismatch"
# H1d: a --cached pick reads the home log's login unless a cached probe that names a login was sampled after the log's
# last write (finish review, 2026-11-07: the council's agy arm reads only a --cached pick)
h1d() {   # $1 the cache's email (or null), $2 its age before WED, $3 the home log's age before WED
  printf 'Successfully authenticated as other@example.com.\n' > "$AG_DOT/antigravity-cli/cli.log"
  python3 -c 'import json,os,sys; t=float(sys.argv[2]); e=None if sys.argv[3]=="null" else sys.argv[3]; json.dump({"at":t-float(sys.argv[4]),"limits":{"plan":"Pro","five_hour":10,"five_hour_resets":t+7200,"seven_day":20,"seven_day_resets":t+86400,"locked":[],"kinds":["five_hour","seven_day"],"email":e}}, open(sys.argv[1],"w")); lg=sys.argv[5]; os.utime(lg,(t-float(sys.argv[6]),t-float(sys.argv[6])))' \
    "$AG_DOT/usage-probe.json" "$WED" "$1" "$2" "$AG_DOT/antigravity-cli/cli.log" "$3"
}
h1d g@example.com 60 120
check "$(H1 pick --provider antigravity --repo "$PR/app" --json --cached) $(field "['account']")" "0 agy-dot" \
  "--cached: a probe naming the row's login, sampled after the home log named another, passes"
h1d g@example.com 60 30
check "$(H1 pick --provider antigravity --repo "$PR/app" --json --cached)" 3 \
  "--cached: a home log naming another login, written after the cached probe, refuses"
has "$T/out" "agy is signed in as other@example.com, not g@example.com (agy-dot)" "…naming the home log's login"
H1 limits agy-dot --cached > /dev/null
has "$T/out" "agy-dot: agy is signed in as other@example.com" "…and limits' text names that refusal, never 'no cached probe' (the landing review, 2026-11-08)"
h1d null 60 120
check "$(H1 pick --provider antigravity --repo "$PR/app" --json --cached)" 3 \
  "--cached: a cached probe with no login vouches for none, so the home log's other login refuses"
h1d g@example.com 60 30
python3 -c 'import sys; open(sys.argv[1],"a").write(("Info padding line of a long agy session " * 4 + "\n") * 600)' "$AG_DOT/antigravity-cli/cli.log"
python3 -c 'import os,sys; t=float(sys.argv[2]) - 30; os.utime(sys.argv[1], (t, t))' "$AG_DOT/antigravity-cli/cli.log" "$WED"
check "$(H1 pick --provider antigravity --repo "$PR/app" --json --cached)" 3 \
  "--cached: a login line at the head of a log over 64 KiB still names the login (finish review, 2026-11-07)"
h1d null 30 120
check "$(AGY_STUB_LOG_LINE='Print mode: authenticated as g@example.com' H1 pick --provider antigravity --repo "$PR/app" --json) $(field "['account']")" \
  "0 agy-dot" "live: the CACHE_S shortcut skips a cache that vouches for no login, and the probe's own login passes"
# H1e (agy-fence-domain, 2026-12-14): a home log is no refusal once a cached probe naming the row's login, sampled
# after it, outdates it (a node's week-old cli.log named the login whose sign-in file was once copied in, and each
# failed probe refused the row on it). The home's sign-in file never does: agy saves each refreshed token back into it
# while runs log elsewhere, so a newer file is no evidence of a new login (the landing's review, 2026-12-14)
SIGNIN="$AG_DOT/antigravity-cli/antigravity-oauth-token"
signin_at() {   # $1 the sign-in file's age before WED (the file is a stand-in: nothing reads its bytes)
  echo '{}' > "$SIGNIN"
  python3 -c 'import os,sys; t=float(sys.argv[2])-float(sys.argv[3]); os.utime(sys.argv[1],(t,t))' "$SIGNIN" "$WED" "$1"
}
h1d null 60 7200; signin_at 60
check "$(H1 pick --provider antigravity --repo "$PR/app" --json --cached)" 3 \
  "--cached: a sign-in file rewritten after the home log (a token refresh) leaves the log's other login refusing"
has "$T/out" "agy is signed in as other@example.com, not g@example.com (agy-dot)" "…naming the home log's login"
rm -f "$SIGNIN"
# a failed live probe (one try, as dispatch-rc's refresh runs it) falls back to the home log only while it is the newest
# evidence: a cached probe naming the row's login, sampled after the log, outdates it (the node's case)
echo fail > "$AG_DOT/stub-mode"
h1d g@example.com 3600 7200
check "$(ACCOUNT_PROBE_TRIES=1 H1 limits agy-dot --json) $(field "[0]['eligible'], 'signed in as' in d[0]['why']")" \
  "0 False False" "live, failed probe: a home log older than the row's own cached probe refuses nothing (limits unknown)"
h1d g@example.com 3600 60
check "$(ACCOUNT_PROBE_TRIES=1 H1 limits agy-dot --json) $(field "[0]['eligible'], 'agy is signed in as other@example.com' in d[0]['why']")" \
  "0 False True" "live, failed probe: a home log written after the cached probe still refuses"
rm -f "$AG_DOT/stub-mode" "$AG_DOT/usage-probe.json"
# a probe that answers with no login of its own takes the home log's login (parse_agy), a newer sign-in file or not
h1d null 60 7200; rm -f "$AG_DOT/usage-probe.json"; signin_at 60
check "$(H1 pick --provider antigravity --repo "$PR/app" --json)" 3 \
  "live: a probe naming no login takes the home log's other login though the sign-in file is newer, and refuses"
rm -f "$SIGNIN" "$AG_DOT/antigravity-cli/cli.log" "$AG_DOT/usage-probe.json"

# H2: Orca fallback throttled by CACHE_S on live calls, and probed_at beats older usage-probe.json under --cached
rm -f "$AG1/usage-probe.json" "$T/orca-ag.seen" "$T/agy-calls" "$T/orca-ag.calls"
echo fail > "$AG1/stub-mode"
orca_ag_card 0 26 -1800 14400
: > "$T/orca-ag.calls"; : > "$T/agy-calls"
check "$(ACCOUNT_PROBE_TRIES=1 ACCOUNT_AGY="$T/agy-probe" AGY_CALLS_FILE="$T/agy-calls" AP pick --provider antigravity --repo "$PR/app" --json) $(field "['account']")" \
  "0 agy-a" "first live call with failing agy falls back to Orca"
check "$(ACCOUNT_PROBE_TRIES=1 ACCOUNT_AGY="$T/agy-probe" AGY_CALLS_FILE="$T/agy-calls" AP limits agy-a --json) $(field "[0]['sampled'] == $WED - 1800, d[0]['eligible']") $(wc -l < "$T/agy-calls" | tr -d ' ') $(wc -l < "$T/orca-ag.calls" | tr -d ' ')" \
  "0 True True 1 1" "second live call within CACHE_S returns rolled ORCA_SEEN (sampled=seen_at) without re-running probe_agy or orca"
rm -f "$T/orca-ag.seen"
python3 -c 'import json,sys; t=float(sys.argv[2]); json.dump({"at":t-2400,"limits":{"plan":"Pro","five_hour":5,"five_hour_resets":t+7200,"seven_day":20,"seven_day_resets":t+86400,"locked":[],"kinds":["five_hour","seven_day"]}}, open(sys.argv[1],"w"))' "$AG1/usage-probe.json" "$WED"
orca_ag_card 0 95 -1800 14400
check "$(ACCOUNT_PROBE_TRIES=1 ACCOUNT_AGY="$T/agy-probe" AP limits agy-a --json) $(field "[0]['eligible']")" "0 False" \
  "live limits falls back to Orca (updatedAt now-1800, week 95% >= 90%) and refuses"
check "$(ACCOUNT_AGY="$T/agy-probe" AP limits agy-a --repo "$PR/app" --cached --json) $(field "[0]['eligible'], '95%' in d[0]['why']")" \
  "0 False True" "limits --cached prefers ORCA_SEEN (card sampled now-1800 > c[at]=now-2400) over the older 20% usage-probe.json"
# H2b: an Orca card re-read (probed_at now) after a newer agy probe never overrides it: sample times compare (finish review, 2026-11-07)
rm -f "$AG1/usage-probe.json" "$T/orca-ag.seen"
orca_ag_card 10 26 -1800 14400
check "$(ACCOUNT_PROBE_TRIES=1 ACCOUNT_AGY="$T/agy-probe" AP limits agy-a --json) $(field "[0]['eligible']")" "0 True" \
  "  setup: a live read with failing agy writes Orca's card (5h 10%, sampled now-1800) with probed_at now"
python3 -c 'import json,sys; t=float(sys.argv[2]); json.dump({"at":t-600,"limits":{"plan":"Pro","five_hour":95,"five_hour_resets":t+7200,"seven_day":20,"seven_day_resets":t+86400,"locked":[],"kinds":["five_hour","seven_day"]}}, open(sys.argv[1],"w"))' "$AG1/usage-probe.json" "$WED"
check "$(ACCOUNT_AGY="$T/agy-probe" AP limits agy-a --repo "$PR/app" --cached --json) $(field "[0]['eligible'], '95%' in d[0]['why']")" \
  "0 False True" "limits --cached keeps the newer agy probe (5h 95%, sampled now-600) over Orca's card re-read at now"
check "$(ACCOUNT_PROBE_TRIES=1 ACCOUNT_AGY="$T/agy-probe" AP limits agy-a --json) $(field "[0]['eligible'], '95%' in d[0]['why']")" \
  "0 False True" "live limits with failing agy: the Orca fallback yields to the newer agy cache"
rm -f "$AG1/stub-mode" "$AG1/usage-probe.json" "$T/orca-ag.seen"
# H2c: parse_agy reads an omitted remaining_fraction (agy's omitempty at 0.0) as spent, keeps a count bucket out, and takes
# no daily bucket for the 5-hour window; a non-object answer reads as nothing (finish review, 2026-11-07)
cat > "$T/parse_agy.py" <<'PY2'
import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
ld = importlib.machinery.SourceFileLoader("acct_pa", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("acct_pa", ld)); ld.exec_module(m)
def q(*buckets):
    return {"command": {"data": {"description": "Pro", "groups": [{"name": "Gemini Models", "buckets": list(buckets)}]}}}
b5 = lambda **k: dict({"name": "Five Hour Limit Remaining", "window": "5h", "reset_time": "2030-01-01T00:00:00Z"}, **k)
bw = lambda **k: dict({"name": "Weekly Limit Remaining", "window": "168h", "reset_time": "2030-01-01T00:00:00Z"}, **k)
r = m.parse_agy(q(b5(), bw(remaining_fraction=0.75)))
print(r["five_hour"], "five_hour" in r["locked"], r["seven_day"])
r = m.parse_agy(q(b5(remaining_fraction=0.5), bw()))
print(r["five_hour"], r["seven_day"], "seven_day" in r["locked"])
r = m.parse_agy(q(b5(remaining_fraction=0.18), bw(remaining_fraction=0.9),
                  {"name": "Daily", "window": "24h", "remaining_fraction": 0.15, "reset_time": "2030-01-01T00:00:00Z"},
                  {"name": "Image Generations", "window": "24h", "remaining_amount": 50}))
print(r["five_hour"], r.get("five_hour_window_s"))
r = m.parse_agy(q(b5(remaining_fraction=0.9), bw(remaining_fraction=0.9),
                  {"name": "Daily", "window": "24h", "remaining_fraction": 0.0, "reset_time": "2030-01-01T00:00:00Z"}))
print(r["five_hour"], "five_hour" in r["locked"])
r = m.parse_agy(q(bw(remaining_fraction=0.9), {"name": "Daily", "window": "24h", "reset_time": "2030-01-01T00:00:00Z"}))
print(r["five_hour"], "five_hour" in r["locked"])
print(m.parse_agy([1]))
# finish review round 3, 2026-11-07: a daily-only Gemini group never hides another group's windows; the daily lock keeps a
# later-resetting 5-hour figure after the day resets; two spent buckets of one window hold until the later reset
iso = lambda h: "2030-01-01T%02d:00:00Z" % h
t0 = m.epoch(iso(0))
def g(name, *buckets):
    return {"name": name, "buckets": list(buckets)}
def qg(*groups):
    return {"command": {"data": {"description": "Pro", "groups": list(groups)}}}
r = m.parse_agy(qg(g("Gemini Models", {"name": "Daily", "window": "24h", "remaining_fraction": 0.5, "reset_time": iso(3)}),
                   g("Other Models", b5(remaining_fraction=0.9), bw(remaining_fraction=0.05))))
print(r["five_hour"], r["seven_day"], "seven_day" in r["locked"])
r = m.parse_agy(q(b5(remaining_fraction=0.15, reset_time=iso(4)), bw(remaining_fraction=0.9),
                  {"name": "Daily", "window": "24h", "remaining_fraction": 0.0, "reset_time": iso(1)}))
rr = m.rolled(r, t0 + 2 * 3600)
print(r["five_hour"], r["five_hour_resets"] == t0 + 1 * 3600, rr["five_hour"], rr["five_hour_resets"] == t0 + 4 * 3600, "five_hour" in rr["locked"])
for second in (0.0, 0.05):
    r = m.parse_agy(qg(g("Gemini Pro Models", b5(remaining_fraction=0.0, reset_time=iso(1)), bw(remaining_fraction=0.9)),
                       g("Gemini Flash Models", b5(remaining_fraction=second, reset_time=iso(4)))))
    rr = m.rolled(r, t0 + 2 * 3600)
    print(r["five_hour_resets"] == t0 + 4 * 3600, rr["five_hour"], "five_hour" in rr["locked"], m.rolled(r, t0 + 5 * 3600)["five_hour"])
# only agy's own answer says the 5-hour window is absent; an Orca card that lost its figure stays unknown
print(m.no_five_hour({"provider": "antigravity"}, {"five_hour": None, "seven_day": 26}),
      m.no_five_hour({"provider": "antigravity"}, {"five_hour": None, "seven_day": 26, "window_buckets": []}))
# round 3: both the 5-hour and a daily bucket spent hold to the later reset; a spent daily alone leaves no 5-hour figure
# past its reset; an Orca card (no window_buckets) that lost its week figure is judged unknown, never week 0 %
r = m.parse_agy(q(b5(remaining_fraction=0.0, reset_time=iso(1)), bw(remaining_fraction=0.5),
                  {"name": "Daily", "window": "24h", "remaining_fraction": 0.0, "reset_time": iso(4)}))
print(r["five_hour_resets"] == t0 + 4 * 3600, r["locked"].count("five_hour"), m.rolled(r, t0 + 2 * 3600)["five_hour"])
r = m.parse_agy(q({"name": "Daily", "window": "24h", "remaining_fraction": 0.0, "reset_time": iso(1)}))
rr = m.rolled(r, t0 + 2 * 3600)
print(r["five_hour"], rr["five_hour"], rr["locked"])
# account-drain S1's review: a window rolled to 0 keeps the figure and reset it held as rolled_from, the reading untouched
r = {"seven_day": 97, "seven_day_resets": t0 + 3600, "five_hour": 40, "five_hour_resets": t0 + 7 * 3600, "locked": []}
rr = m.rolled(r, t0 + 2 * 3600)
print(rr["seven_day"], rr["rolled_from"]["seven_day"]["percent"], rr["rolled_from"]["seven_day"]["resets"] == t0 + 3600,
      "five_hour" in rr["rolled_from"], "rolled_from" in r)
import pathlib, tempfile
row = {"label": "acct-agy", "provider": "antigravity", "home": pathlib.Path(tempfile.mkdtemp()), "rules": {"week_max": 50, "window_max": 100}}
card = {"plan": None, "locked": [], "kinds": ["five_hour"], "five_hour": 10, "five_hour_resets": None, "seven_day": None, "seven_day_resets": None}
print(m.judge(row, card, t0)[0], m.judge(row, dict(card, window_buckets=[{"w": "five_hour", "percent": 10, "resets": None}]), t0)[0])
# a plan is a short name on one line or nothing: agy's description may be a help paragraph (ev26-agy-plan, 2026-12-26)
def told(text):
    d = q(b5(remaining_fraction=0.5), bw(remaining_fraction=0.75))
    d["command"]["data"]["description"] = text
    return m.parse_agy(d)
short = told(" Google AI Pro ")
rest = {k: v for k, v in short.items() if k != "plan"}
print(short["plan"], told("p" * 32)["plan"] == "p" * 32)
for text in ("Within each group, models share a weekly limit and a 5-hour limit. " * 5, "p" * 33, "Google AI\nPro", "", None, ["Pro"]):
    r = told(text)
    print(r["plan"], {k: v for k, v in r.items() if k != "plan"} == rest)
PY2
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.agp" REGATTA_CONFIG="$T/cfg-vt" python3 "$T/parse_agy.py" "$B/account" 2>&1 | tr '\n' '|')" \
  "100 True 25|50 100 True|82 18000|100 True|100 True|None|10 95 False|100 True 85 True False|True 100 True 0|False 95 False 0|False True|True 1 100|100 None []|0 97 True False False|False True|Google AI Pro True|None True|None True|None True|None True|None True|None True|" \
  "parse_agy: omitted fraction is spent (5h, then week); a daily bucket is no 5-hour figure, but a spent one (given or omitted) locks it; a list reads as nothing; window buckets choose the pool, and rolled() recomputes each window per bucket; a plan is a short one-line description or none, the windows the same"
cp "$AG1/stub-quota.json" "$T/stub-quota.keep"; printf '[1]' > "$AG1/stub-quota.json"; rm -f "$AG1/usage-probe.json" "$T/orca-ag.seen"
ACCOUNT_PROBE_TRIES=1 ACCOUNT_AGY="$T/agy-probe" AP limits agy-a --json > /dev/null
check "$(grep -c Traceback "$T/out")" 0 "probe_agy: agy answering a JSON list reads as no reading, never a traceback"
mv "$T/stub-quota.keep" "$AG1/stub-quota.json"; rm -f "$AG1/usage-probe.json" "$T/orca-ag.seen"

# H3: confined row enforces lend_max on open repos in confine while keeping week_max on own_tenant and owns=True for vendor_refusal
cat > "$T/h3-accts.json" <<EOF
{"accounts": [
  {"label": "acct-main", "provider": "claude", "home": "$AG_MAIN", "primary": true, "rules": {"week_max": 95, "window_max": 80}},
  {"label": "acct-agy", "provider": "antigravity", "home": "$AG_HOME",
   "rules": {"week_max": 90, "window_max": 80, "lend_max": 50}}]}
EOF
ag_clean; ag_fixture both 0.90 0.40 7200   # 5h 10%, week 60%: between lend_max 50% and week_max 90%
H3() { agy_on "$AG_HOME"; GEMINI_CLI_HOME="$AG_HOME" ACCOUNTS_FILE="$T/h3-accts.json" TENANTS_FILE="$AG_TEN" ACCOUNT_LOGINS="$AG_LOG" \
  ACCOUNT_AGY="$T/agy-probe" ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_ORCA_SEEN="$T/ag-orca-seen.json" \
  ACCOUNT_NOW=$WED python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
check "$(H3 pick --provider antigravity --repo "$PR/autopilot-one" --json) $(field "['account'], d['owns']")" \
  "0 acct-agy True" "confined row at week 60% (lend_max 50%, week_max 90%): own_tenant repo autopilot-one runs under week_max"
check "$(H3 limits acct-agy --repo "$PR/regatta" --cached --json) $(field "[0]['lends'], d[0]['eligible']")" \
  "0 True False" "confined row at week 60%: open repo regatta in confine has lends=True and eligible=False past lend_max 50%"
check "$(H3 pick --provider antigravity --repo "$PR/regatta" --cached --json)" 3 \
  "confined row at week 60%: pick refuses open repo regatta past lend_max 50%"
has "$T/out" "week 60% ≥ 50% (lend bar" "…naming the lend bar refusal"
ag_clean; ag_fixture both 0.90 0.70 7200   # week 30% < lend_max 50%
check "$(H3 pick --provider antigravity --repo "$PR/regatta" --json) $(field "['account'], d['owns']")" \
  "0 acct-agy True" "confined row at week 30% (< lend_max 50%): open repo regatta runs and still reports owns=True"
ag_clean
# Antigravity Orca card with soft_max / hard_max pairs and sample-time week pace
cat > "$ACCOUNTS_FILE.agpairs" <<EOF
{"accounts": [{"label": "acct-ag", "provider": "antigravity", "home": "$AG1",
  "rules": {"week_soft_max": 40, "week_hard_max": 70, "window_soft_max": 70, "window_hard_max": 90}}]}
EOF
orca_ag_card 10 50 -300 14400
check "$(AG_ACCTS="$ACCOUNTS_FILE.agpairs" AP pick --provider antigravity --json) $(field "['account']")" "0 acct-ag" \
  "Antigravity row with week_soft_max 40 / week_hard_max 70: week 50% lifted by sample-time week pace 57%"
has "$T/out" "week 50% under pace 57% (soft 40% week ceiling, hard 70%)" "…naming week pace, soft and hard ceilings"
orca_ag_card 10 70 -300 14400
check "$(AG_ACCTS="$ACCOUNTS_FILE.agpairs" AP pick --provider antigravity --overdraw --json)" 3 \
  "…Antigravity row at week 70% ≥ week_hard_max 70%: refused even under --overdraw"
has "$T/out" "week 70% ≥ 70% (week hard ceiling)" "…naming week hard ceiling"
rm -f "$T/orca-ag.seen"   # as orca_ag_card does: a card written by hand must not meet the last pick's cached reading
python3 - "$T/orca-ag.json" "$WED" <<'PY'
import json, sys
out, wed = sys.argv[1], float(sys.argv[2])
ms = lambda off: int((wed + off) * 1000)
json.dump({"ok": True, "result": {"rateLimits": {"antigravity": {
    "provider": "antigravity", "status": "ok", "updatedAt": ms(-3000),
    "session": {"usedPercent": 10, "windowMinutes": 300, "resetsAt": ms(14400)},
    "weekly": {"usedPercent": 50, "windowMinutes": 10080, "resetsAt": ms(300000)}}}}}, open(out, "w"))
PY
check "$(AG_ACCTS="$ACCOUNTS_FILE.agpairs" AP pick --provider antigravity --json)" 3 \
  "…Antigravity week pace weighed at card updatedAt (49.9% 50 min ago, vs 50.4% now): week 50% refused"
has "$T/out" "week 50% ≥ 40% (week ceiling); resets" "…holding at sample time"

echo "the login guard — a home not signed in, or signed in as another account, is never picked (login-guard, 2026-11-06)"
# one registry on every host: a node's ~/.claude was signed in as a tenant's seat, and the primary's at-once road would
# have run owner work there. Its own rows and homes; every login a made-up acct-* or example.com one
LA="$HOME/.claude-lga"; LB="$HOME/.claude-lgb"; mkdir -p "$LA" "$LB"
cat > "$ACCOUNTS_FILE.lg" <<'EOF'
{"accounts": [
  {"label": "acct-a", "provider": "claude", "home": "~/.claude-lga", "rules": {"week_max": 70, "window_max": 50}},
  {"label": "acct-b", "provider": "claude", "home": "~/.claude-lgb", "rules": {"week_max": 70, "window_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "rules": {"week_max": 95, "window_max": 80}}]}
EOF
LGL="$T/lg-logins.json"
cat > "$T/lg-logins.py" <<'PY'
import json, sys
p, rows = sys.argv[1], {l: {"email": e, "macs": ["laptop"]} for l, e in (("acct-a", "z@example.com"), ("acct-b", "q@example.com"), ("main", "p@example.com"))}
for kv in sys.argv[2:]:   # LABEL=- drops a row; LABEL.KEY=VALUE sets a key (a JSON value where one reads)
    k, v = kv.split("=", 1)
    if v == "-":
        rows.pop(k, None)
        continue
    lab, key = k.split(".", 1)
    try:
        v = json.loads(v)
    except ValueError:
        pass
    rows.setdefault(lab, {})[key] = v
json.dump({"logins": rows}, open(p, "w"))
PY
lg_logins() { python3 "$T/lg-logins.py" "$LGL" "$@"; }
lg_home() {   # every home signed in as its own row's account, nothing cached, the keychain empty
  bare_login "$LA/.claude.json" u-acct-a z@example.com; bare_login "$LB/.claude.json" u-acct-b q@example.com
  bare_login "$HOME/.claude.json" u-main-0001 p@example.com
  rm -f "$LA/usage-probe.json" "$LB/usage-probe.json" "$P1/usage-probe.json" "$LA/exhaustion.jsonl" "$LB/exhaustion.jsonl" \
        "$P1/exhaustion.jsonl" "$T/probes" "$T_KEYCHAIN-locked" "$P1/account-ships.json"
  rm_own "${T:?}/keychain"; mkdir -p "$T_KEYCHAIN"; use "$LA" "10 10"; use "$LB" "10 10"; use "$P1" "10 10"
}
LG() { ACCOUNTS_FILE="$ACCOUNTS_FILE.lg" ACCOUNT_LOGINS="$LGL" ACCOUNT_NOW=$WED A "$@"; }
skip_of() { python3 -c "import json;print(dict(json.load(open('$T/out')).get('skipped') or []).get('$1', ''))"; }
lg_probed() { grep -c "^$1\$" "$T/probes" 2>/dev/null; }
lg_logins; lg_home
check "$(LG pick --json) $(field "['account']")" "0 acct-a" "control: every home signed in as its row's account → the walk as before"
echo '{"oauthAccount": {}}' > "$LA/.claude.json"; rm -f "$T/probes"
check "$(LG pick --json) $(field "['account']") $(lg_probed "$LA")" "0 acct-b 0" "(a) .claude.json holds no login → passed by, never probed"
has "$T/out" "not signed in: $LA/.claude.json holds no login (oauthAccount)" "…the skip says which"
rm -f "$LA/.claude.json"
check "$(LG pick --json) $(field "['account']")" "0 acct-b" "…and no .claude.json at all, the same"
lg_home; rm -f "$LA/.credentials.json"
check "$(LG pick --json) $(field "['account']") $(lg_probed "$LA")" "0 acct-b 0" "(a) a login in .claude.json, but no credential (no file, no keychain entry) → passed by"
has "$T/out" "not signed in: its credential store holds no login ($LA/.credentials.json, nor the keychain)" "…the skip says which store"
echo '{"claudeAiOauth": {}}' > "$LA/.credentials.json"
check "$(LG pick --json) $(field "['account']")" "0 acct-b" "…a credentials file with no token is none"
rm -f "$LA/.credentials.json"; touch "$T_KEYCHAIN/Claude Code-credentials-$(python3 -c "import hashlib,sys;print(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:8])" "$LA")"
check "$(LG pick --json) $(field "['account']")" "0 acct-a" "…its keychain entry (by the dir's hash) is a credential: picked"
rm_own "${T:?}/keychain"; mkdir -p "$T_KEYCHAIN"; touch "$T_KEYCHAIN-locked"
check "$(LG pick --json) $(field "['account']")" "0 acct-a" "…a keychain that cannot answer without a prompt (locked, over ssh) is skipped, never read as empty"
lg_home; bare_login "$LA/.claude.json" u-other x@example.com
check "$(LG pick --json) $(field "['account']") $(lg_probed "$LA")" "0 acct-b 0" "(b) signed in as another account than the logins file's → passed by, unprobed"
has "$T/out" "signed in as another account than the logins file's acct-a ($LA/.claude.json)" "…the skip says which"
hasnt "$T/out" "x@example.com" "…naming no e-mail (the reasons reach the overdraw logbook)"
bare_login "$LA/.claude.json" u-other Z@example.com
check "$(LG pick --json) $(field "['account']")" "0 acct-a" "…the same e-mail in another case is the same account"
lg_logins acct-a.account_uuid=u-acct-a; bare_login "$LA/.claude.json" u-other z@example.com
check "$(LG pick --json) $(field "['account']")" "0 acct-b" "(b) an account_uuid in the logins file: another account under the same e-mail → passed by"
has "$T/out" "signed in as another account: $LA/.claude.json holds account u-other, the logins file's acct-a is u-acct-a" "…by the uuid's prefix"
bare_login "$LA/.claude.json" u-acct-a z@example.com
check "$(LG pick --json) $(field "['account']")" "0 acct-a" "…the uuid and the e-mail both the row's → picked"
bare_login "$LA/.claude.json" u-acct-a c@example.com
check "$(LG pick --json) $(field "['account']")" "0 acct-a" "…the uuid alone decides where written: the same account under a changed e-mail → picked"
bare_login "$LA/.claude.json" u-acct-a z@example.com
lg_logins acct-a.email=7
check "$(LG pick --json) $(field "['account']")" "0 acct-b" "an e-mail that does not read narrows: refused, never read as absent"
has "$T/out" "its login cannot be checked: the logins file's email for acct-a does not read (7)" "…saying so"
lg_logins acct-a.email=null
check "$(LG pick --json) $(field "['account']")" "0 acct-a" "an entry with no e-mail (not recorded yet) describes no login: as before"
lg_logins acct-a=-; bare_login "$LA/.claude.json" u-other x@example.com
check "$(LG pick --json) $(field "['account']")" "0 acct-a" "a row the logins file lacks keeps today's behaviour: picked on whatever its home holds"
lg_logins; lg_home

echo "the login guard — the primary loses its at-once road"
bare_login "$HOME/.claude.json" u-g g@example.com; use "$LA" "10 80"; use "$LB" "10 80"; rm -f "$P1/stub-usage"
check "$(LG pick --json)" 3 "the primary's home signed in as another account, no row with room → refused, not taken at once"
check "$(skip_of main | cut -c1-56)" "signed in as another account than the logins file's main" "…the skip says which"
hasnt "$T/out" "the primary runs it rather than nothing" "…never the at-once road"
check "$(LG pick --bound --json)" 3 "--bound (account-bound work, the primary alone) → refused"
python3 -c "import json,sys;d=json.load(open(sys.argv[1]));[r.setdefault('rules', {}).update(overdraw=r['label'] == 'main') for r in d['accounts']];json.dump(d, open(sys.argv[1] + '.o', 'w'))" "$ACCOUNTS_FILE.lg"
use "$P1" "10 96"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.lg.o" ACCOUNT_LOGINS="$LGL" ACCOUNT_NOW=$WED A pick --overdraw --json)" 3 \
  "--overdraw never lifts a primary on another seat, its rules.overdraw true and its week past its bar"
rm -f "$P1/stub-usage"
use "$P1" "10 10"
check "$(LG pick --json)" 3 "…the same with a reading of its own (the home's seat's figures are not the row's)"
echo '{"oauthAccount": {}}' > "$HOME/.claude.json"
check "$(LG pick --json)" 3 "the primary's home not signed in → refused the same way"
has "$T/out" "not signed in: $HOME/.claude.json holds no login (oauthAccount)" "…the skip says which"
lg_home; rm -f "$P1/.credentials.json"; use "$LA" "10 80"; use "$LB" "10 80"
check "$(LG pick --json)" 3 "the primary with no credential (the default dir's .credentials.json, no keychain entry) → refused"
touch "$T_KEYCHAIN/Claude Code-credentials"
check "$(LG pick --json) $(field "['account']")" "0 main" "…its keychain entry is the default dir's unhashed one: picked"
creds "$P1"

echo "the login guard — no logins file on a node"
lg_home; use "$LA" "10 80"; use "$LB" "10 80"; bare_login "$LB/.claude.json" u-other x@example.com
NL() { ACCOUNTS_FILE="$ACCOUNTS_FILE.lg" ACCOUNT_LOGINS="$T/lg-none.json" ACCOUNT_NOW=$WED A "$@"; }
rm -f "$T/lg-none.json" "$T/.lg-none.json.last"
check "$(NL pick --json)" 3 "no logins file and no copy: the primary's login cannot be checked → refused, never a pass"
has "$T/out" "its login cannot be checked: no logins file here" "…saying so"
use "$LB" "10 10"; rm -f "$LB/usage-probe.json"
check "$(NL pick --json) $(field "['account']")" "0 acct-b" "…while another row is judged as before (its home's account is not compared)"
for bad in '[]' '{"logins": null}' '{"logins": [1]}' '{"logins": {'; do
  printf '%s\n' "$bad" > "$T/lg-none.json"
  check "$(NL pick --json)" 3 "a logins file that is there but does not read ($bad), no copy: every row refused, never read as none"
  check "$(skip_of acct-b | cut -d' ' -f1-6)" "its login cannot be checked: $T/lg-none.json" "…naming the file"
done
printf '{"logins": null}\n' > "$T/lg-none.json"   # a torn file doctor already refuses as JSON that does not read
ACCOUNT_HOST=laptop NL doctor > /dev/null
has "$T/out" "the login guard: $T/lg-none.json is there but does not read, so every row is refused" "…and doctor says so"
use "$LB" "10 80"; rm -f "$LB/usage-probe.json"
rm -f "$T/lg-none.json"
lg_logins; cp "$LGL" "$T/.lg-none.json.last"
check "$(NL pick --json) $(field "['account']")" "0 main" "a node holding only the copy (.logins.json.last): judged by it, the primary matched"
use "$LB" "10 10"
check "$(NL pick --json) $(field "['account']")" "0 main" "…and the copy refuses acct-b, signed in as another account"
has "$T/out" "signed in as another account than the logins file's acct-b" "…saying so"
rm -f "$T/.lg-none.json.last"
# a logins link into a drive, outside claude-host: only its copy is read, never the link (a FIFO stands in for a drive
# no grant reaches, which blocks a reader; AGENTS.md's Drive-link trap)
mkdir -p "$T/lgdrive"; mkfifo "$T/lgdrive/logins.json"; ln -s "$T/lgdrive/logins.json" "$T/lg-link.json"
DL() { ACCOUNTS_FILE="$ACCOUNTS_FILE.lg" ACCOUNT_LOGINS="$T/lg-link.json" ACCOUNT_NOW=$WED timeout 20 python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
lg_home; use "$LA" "10 80"; use "$LB" "10 80"
check "$(DL pick --cached --json)" 3 "a drive link with no copy: never opened (no hang), the primary's login unknown → refused"
has "$T/out" "its login cannot be checked" "…saying so"
lg_logins; cp "$LGL" "$T/.lg-link.json.last"
check "$(DL pick --cached --json) $(field "['account']")" "0 main" "…with its copy: judged by the copy, the link still unopened"
# doctor reads the link itself (a person runs it): a file behind it now, the copy older than it
rm -f "$T/lgdrive/logins.json"; cp "$LGL" "$T/lgdrive/logins.json"
bare_login "$HOME/.claude.json" u-other p@example.com; python3 "$T/lg-logins.py" "$T/.lg-link.json.last" main.email='"other@example.com"'
check "$(DL pick --cached --json)" 3 "a copy older than the file (another e-mail): the pick refuses by the copy"
ACCOUNT_HOST=laptop REGATTA_CLAUDE_HOST=0 DL doctor --local > /dev/null
has "$T/out" "main: never picked: signed in as another account than the logins file's main" "…and doctor says what the pick does, not what the link says"
python3 "$T/lg-logins.py" "$T/lgdrive/logins.json" acct-a=-; bare_login "$LA/.claude.json" u-other x@example.com
ACCOUNT_HOST=laptop REGATTA_CLAUDE_HOST=0 DL doctor --local > /dev/null
has "$T/out" "acct-a: not in the logins file — add a row for acct-a to it; the hooks' local copy still lists it" \
  "doctor: a row the link's file lacks but the hooks' copy lists is compared by the copy, said so"
hasnt "$T/out" "acct-a to it; until then the pick never compares" "…never that the pick does not compare"
rm -f "$T/.lg-link.json.last" "$T/lg-link.json" "$T/lgdrive/logins.json"

echo "the login guard — a login two rows share goes to the row whose entry it is"
LG2="$HOME/.claude-lgg"; mkdir -p "$LG2"
cat > "$ACCOUNTS_FILE.lgg" <<'EOF'
{"accounts": [
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true, "rules": {"week_max": 95, "window_max": 80}},
  {"label": "acct-g", "provider": "claude", "home": "~/.claude-lgg", "rules": {"week_max": 70, "window_max": 50}}]}
EOF
lg_logins acct-g.email='"g@example.com"' acct-g.macs='["laptop"]'
lg_home; bare_login "$HOME/.claude.json" u-g g@example.com; bare_login "$LG2/.claude.json" u-g g@example.com; use "$LG2" "10 10"
TWO() { ACCOUNTS_FILE="$ACCOUNTS_FILE.lgg" ACCOUNT_LOGINS="$LGL" ACCOUNT_NOW=$WED A "$@"; }
check "$(TWO pick --json) $(field "['account']")" "0 acct-g" "the primary's home on acct-g's account, acct-g's own too → acct-g runs it, never refused as a duplicate"
check "$(skip_of main | cut -c1-56)" "signed in as another account than the logins file's main" "…the primary skipped for its own login"
bare_login "$HOME/.claude.json" u-main-0001 p@example.com; bare_login "$LG2/.claude.json" u-main-0001 p@example.com
check "$(TWO pick --json) $(field "['account']")" "0 main" "control: acct-g's home on the primary's account → the primary keeps it…"
check "$(TWO limits --all --cached --json; field "[1]['same_as']")" "0
main" "…and acct-g is the duplicate, as before"
ACCOUNT_HOST=node-x TWO doctor --local > /dev/null
hasnt "$T/out" "main: never picked" "doctor on a node: a primary that matches is not named"
bare_login "$HOME/.claude.json" u-g g@example.com; bare_login "$LG2/.claude.json" u-lgg other@example.com
ACCOUNT_HOST=node-x TWO doctor --local > /dev/null
has "$T/out" "main: never picked: signed in as another account than the logins file's main" "doctor on a node the file lists the primary for no Mac: the refused primary named"
# the login moves only to a row whose own entry names it, and only off a row refused for its own sign-in (round 2)
bare_login "$HOME/.claude.json" u-g g@example.com; bare_login "$LG2/.claude.json" u-g g@example.com
rm -f "$T/lg-none.json" "$T/.lg-none.json.last"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.lgg" ACCOUNT_LOGINS="$T/lg-none.json" ACCOUNT_NOW=$WED A pick --json)" 3 \
  "no logins file: the primary's login cannot be checked, and acct-g, on that same login, stays its duplicate"
check "$(skip_of acct-g | cut -c1-20)" "same login as main (" "…saying so: a refusal that cannot tell moves no login"
LGU="$HOME/.claude-lgu"; mkdir -p "$LGU"; bare_login "$LGU/.claude.json" u-g g@example.com; use "$LGU" "10 10"
python3 -c "import json,sys;d=json.load(open(sys.argv[1]));d['accounts'].insert(1, {'label': 'acct-u', 'provider': 'claude', 'home': '~/.claude-lgu', 'rules': {'week_max': 70, 'window_max': 50}});json.dump(d, open(sys.argv[1] + '.u', 'w'))" "$ACCOUNTS_FILE.lgg"
lg_logins acct-g.email='"g@example.com"' acct-g.macs='["laptop"]'
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.lgg.u" ACCOUNT_LOGINS="$LGL" ACCOUNT_NOW=$WED A pick --json) $(field "['account']")" "0 acct-g" \
  "a row the logins file does not describe, walked first on the same login, never takes it from the row whose entry names it"
check "$(skip_of acct-u | cut -c1-20)" "same login as acct-g" "…it stays the duplicate, now of the row that took the login, never of the refused primary"
check "$(ACCOUNTS_FILE="$ACCOUNTS_FILE.lgg.u" ACCOUNT_LOGINS="$LGL" ACCOUNT_NOW=$WED A limits --all --cached --json; field "[1]['label'], d[1]['same_as']")" "0
acct-u acct-g" "…and its card says so (the build review, 2026-11-08)"
lg_logins; signed

echo "the login guard — limits, check, a pinned ship and doctor say it"
lg_home; bare_login "$LA/.claude.json" u-other x@example.com
check "$(LG limits --all --json; python3 -c "import json;print([(r['label'], r['eligible'], bool(r['login_off'])) for r in json.load(open('$T/out'))])")" "0
[('acct-a', False, True), ('acct-b', True, False), ('main', True, False)]" "limits --all: the refused row not eligible, login_off set"
check "$(lg_probed "$LA")" 0 "…and never probed"
check "$(LG limits --all --cached)" 0 "limits --all, as text"
has "$T/out" "acct-a: not eligible: signed in as another account than the logins file's acct-a" "…names the refusal"
LG check > /dev/null
has "$T/out" "never picked: signed in as another account than the logins file's acct-a" "check names it"
lg_home
check "$(LG pick --ship lg/one --json) $(field "['account']")" "0 acct-a" "a ship pinned to acct-a"
bare_login "$LA/.claude.json" u-other x@example.com
check "$(LG pick --ship lg/one --json) $(field "['account']")" "0 acct-b" "…its home signed in as another account: the ship moves, never waits there"
has "$T/out" "acct-a is refused its login (signed in as another account than the logins file's acct-a" "…saying why"
ACCOUNT_HOST=laptop LG doctor --local > /dev/null
has "$T/out" "acct-a: never picked: signed in as another account than the logins file's acct-a" "doctor names the refusal"
ACCOUNT_HOST=node-x LG doctor --local > /dev/null
has "$T/out" "acct-a: never picked: signed in as another account" "…on a host the logins file lists it for no Mac (a node), too"
lg_logins acct-b=-
ACCOUNT_HOST=laptop LG doctor --local > /dev/null
has "$T/out" "until then the pick never compares its home's sign-in with the row's" "doctor: a row the logins file lacks is judged as before, said"
lg_logins acct-b.email=null
ACCOUNT_HOST=laptop LG doctor --local > /dev/null
has "$T/out" "the logins file names no e-mail for it: the pick never compares" "…and one whose entry names no e-mail"
lg_logins
rm -f "$T/lg-none.json" "$T/.lg-none.json.last"
ACCOUNT_HOST=laptop NL doctor > /dev/null
has "$T/out" "the login guard: no logins file and no local copy it may read, so no home's sign-in is compared with its row's, and the primary main is never picked" \
  "doctor with no logins file: says the primary is never picked"
cp "$LGL" "$T/.lg-none.json.last"
ACCOUNT_HOST=laptop NL doctor > /dev/null
has "$T/out" "the login guard judges each row by $T/.lg-none.json.last" "…and with the copy alone, that the guard reads it"
has "$T/out" "acct-a: never picked: signed in as another account" "…naming each row it refuses"
rm -f "$T/.lg-none.json.last" "$LGL"; rm_own "${T:?}/keychain"; mkdir -p "$T_KEYCHAIN"; signed
unset -f lg_logins lg_home LG NL skip_of lg_probed

echo "the login's end — read, kept, refused (docs/orca-logins-2026-11-19.md S2)"
cat > "$T/accounts.le.json" <<'EOF'
{"accounts": [
  {"label": "spare", "provider": "claude", "home": "~/.claude-spare",
   "rules": {"week_max": 70, "window_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}}]}
EOF
LE() { T_AUTH_PROBES="$T/auth-probes" T_AUTH_ENV="$T/auth-env" ACCOUNTS_FILE="$T/accounts.le.json" ACCOUNT_BUDGETS="$T/le-budgets.json" TENANTS_FILE="$T/no-tenants.json" \
  ACCOUNT_ORCA_FILE="$T/no-orca.json" ACCOUNT_NOW="${LE_NOW:-$WED}" python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
plus() { python3 -c "print(int($1 + $2))"; }
# le_raw_at writes the vendor date; le_at takes the usable end for the earlier refusal/cache cases below.
le_raw_at() { python3 -c "import datetime as d;print('\"%s\"' % d.datetime.fromtimestamp($2, d.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'))" > "$1/stub-login-ends"; }
le_at() { le_raw_at "$1" "$(plus "$2" 259200)"; }
probes_of() { { cat "$T/auth-probes" 2>/dev/null || true; } | grep -cx "$1"; }
fx() { python3 -c "import json;d=json.load(open('$T/out'));print($1)"; }   # a whole expression over the JSON, as field's d…
le_reset() { reset; signed; rm -f "$P1/login-ends.json" "$S1/login-ends.json" "$P1/stub-login-ends" "$S1/stub-login-ends" "$T/auth-probes" \
  "$P1/account-ships.json" "$P1/logged-out.json" "$S1/logged-out.json" "$T/le-budgets.json"
  echo y@example.com > "$S1/stub-login"; echo m@example.com > "$P1/stub-login"; use "$S1" "10 10"; use "$P1" "10 10"; }
H3=$(plus $WED 10800); D20=$(plus $WED 1728000); D25=$(plus $WED 2160000)
le_reset; le_at "$S1" $D20; le_at "$P1" $D25
check "$(LE expiring --json) $(field "[0]['label'], d[0]['ends'] == $D20, d[1]['label'], d[1]['ends'] == $D25")" "0 spare True main True" \
  "expiring --json: each login's end from \`claude auth status\`'s loginExpiresAt, soonest first"
check "$(wc -l < "$T/auth-probes" | tr -d ' ')" 2 "…one \`claude auth status\` a home"
check "$(python3 -c "import json;d=json.load(open('$S1/login-ends.json'));print(d['ends'] == $D20 + 259200, d['seat'], d['answered'])")" "True ['u-spare-', None] True" \
  "…kept in the home's login-ends.json, stamped with the seat it was read for"
check "$(LE expiring --json) $(wc -l < "$T/auth-probes" | tr -d ' ')" "0 2" "…read again within 6 h: the record answers, no new call"
check "$(LE_NOW=$(plus $WED 25200) LE expiring --json) $(wc -l < "$T/auth-probes" | tr -d ' ')" "0 4" "…7 h later: read again"
check "$(LE expiring)" 0 "expiring's text"
has "$T/out" "spare: ends " "…names each login's end"
has "$T/out" "(in 20.0 days)" "…and what is left"
check "$(LE expiring --days 21 --json) $(fx "[x['label'] for x in d]")" "0 ['spare']" "expiring --days 21 keeps the logins that end within 21 days"
check "$(LE expiring --days -1)" 1 "…and refuses a negative --days"
check "$(LE limits spare --json) $(field "[0]['login_ends'] == $D20, d[0]['login_ends_read'] is not None, d[0]['login_ends_why']")" "0 True True None" \
  "limits --json carries login_ends and when it was read"
rm -f "$S1/stub-login-ends" "$S1/login-ends.json"
check "$(LE expiring --json) $(field "[1]['label'], d[1]['ends']")" "0 spare None" "a Claude Code with no loginExpiresAt: the end is unknown, listed last"
has "$T/out" "names no end date" "…saying why"
check "$(LE pick --json) $(field "['account']")" "0 spare" "…and an unknown end refuses nothing"
echo $(plus $D20 259200)000 > "$S1/stub-login-ends"; rm -f "$S1/login-ends.json"
check "$(LE expiring --json) $(field "[0]['ends'] == $D20")" "0 True" "an end given in epoch milliseconds reads too"
echo '"soon"' > "$S1/stub-login-ends"; rm -f "$S1/login-ends.json"
check "$(LE expiring --json) $(field "[1]['ends']")" "0 None" "an end that does not read is unknown"
has "$T/out" "loginExpiresAt does not read" "…saying so"

# The vendor date is the latest end of a three-day window (owner's pick, 2026-12-28).
le_reset; le_raw_at "$S1" "$(plus $WED 345600)"; le_raw_at "$P1" "$D25"
check "$(LE pick --json) $(field "['account']")" "0 spare" "four days to loginExpiresAt: one usable day left, picked"
check "$(LE expiring --cached --json) $(field "[0]['ends'] == $WED + 86400, d[0]['warning'] is not None")" "0 True True" \
  "…expiring warns before the login leaves the walk, using the window start"
check "$(LE limits spare --cached --json) $(field "[0]['login_ends'] == $WED + 86400, d[0]['eligible']")" "0 True True" \
  "…limits and the walk use the same end"
le_raw_at "$S1" "$(plus $WED 172800)"; rm -f "$S1/login-ends.json"
check "$(LE pick --json) $(field "['account']")" "0 main" "two days to loginExpiresAt: already inside the window, refused"
has "$T/out" "(may end any time until " "…the refusal explains the window"
LE limits spare --cached > /dev/null
has "$T/out" "sign-in may end any time until " "…and limits never says a sign-in that still works has ended"
le_raw_at "$P1" "$(plus $WED 86400)"; rm -f "$P1/login-ends.json"
check "$(LE pick --json) $(fx "d['account'] is None and len(d['skipped']) == 2 and all('login ended for new runs ' in w and 'may end any time until ' in w for _, w in d['skipped'])")" \
  "3 True" "every login inside the window: refuse with every label and both dates"
check "$(LE pick)" 3 "…the plain refusal also stops"
has "$T/out" "spare: login ended for new runs" "…names spare's window"
has "$T/out" "main: login ended for new runs" "…and main's window"
echo '{"*": {"login_min_left": 0}}' > "$T/le-budgets.json"
le_raw_at "$S1" "$(plus $WED 259200)"; rm -f "$S1/login-ends.json"
check "$(LE pick --json)" 3 "zero budget still refuses exactly at the three-day window's start"
le_raw_at "$S1" "$(plus $WED 259201)"; rm -f "$S1/login-ends.json"
check "$(LE pick --json) $(field "['account']")" "0 spare" "zero budget allows a second before the window starts"
echo '{"*": {"login_min_left": 120}}' > "$T/le-budgets.json"
le_raw_at "$S1" "$(plus $WED 777600)"; rm -f "$S1/login-ends.json"
check "$(LE expiring --json) $(fx "next(x for x in d if x['label'] == 'spare')['warning'] is not None")" "0 False" \
  "large budget: six usable days is the warning boundary"
LE_NOW=$(plus $WED 1) LE expiring --cached --json > /dev/null
check "$(fx "next(x for x in d if x['label'] == 'spare')['warning'] is not None")" True \
  "…warn a day before the 120-hour budget removes the login"
fx "[x['warning'] for x in d if x['label'] == 'spare']" > "$T/le-warn"; LE_NOW=$(plus $WED 86401) LE expiring --cached --json > /dev/null
check "$(fx "[x['warning'] for x in d if x['label'] == 'spare']")" "$(cat "$T/le-warn")" "…in the same words a day later, so health posts it once"

# the refusal, under login_min_left (6 h by default)
le_reset; le_at "$S1" $H3; le_at "$P1" $D25
check "$(LE pick --json) $(field "['account']")" "0 main" "a login that ends in 3 h is refused: the walk goes on to the next"
has "$T/out" "login ends in 3 h" "…saying how long it has"
has "$T/out" "(any time from " "…and the window's two dates"
has "$T/out" "under login_min_left 6 h" "…and the floor it is under"
has "$T/out" "renew it: CLAUDE_CONFIG_DIR=" "…and the sign-in that renews it"
check "$(grep -c "$S1" "$T/probes" 2>/dev/null || true)" 0 "…never usage-probed"
check "$(LE pick --cached --json) $(field "['account']")" "0 main" "…a --cached pick refuses it from the record"
echo '{"*": {"login_min_left": 2}}' > "$T/le-budgets.json"
check "$(LE pick --json) $(field "['account']")" "0 spare" "budgets.json's login_min_left 2: 3 h left runs"
echo '{"spare": {"login_min_left": 0}}' > "$T/le-budgets.json"
check "$(LE pick --json) $(field "['account']")" "0 spare" "…0 refuses no login still alive"
le_at "$S1" $(plus $WED -3600); rm -f "$S1/login-ends.json"
check "$(LE pick --json) $(field "['account']")" "0 main" "…and still one already ended"
has "$T/out" "login ended " "…saying it ended"
le_at "$S1" $D20; rm -f "$S1/login-ends.json"
echo '{"spare": {"login_min_left": "x"}}' > "$T/le-budgets.json"
check "$(LE pick)" 0 "a budgets.json login_min_left that is no number"
has "$T/out" "spare.login_min_left 'x' is not a number of hours from 0 to 720; using 720, the narrowest" "…said"
has "$T/out" "main:" "…and the narrowest floor refuses spare's 20 days, never the 6 h default (the fix round's review)"
check "$(LE pick --json) $(field "['account']")" "0 main" "…under --json too"
has "$T/out" "under login_min_left 720 h (rules.login_min_left 'x' does not read: the narrowest)" "…named in the refusal"
echo '{"spare": {"login_min_left": 1000}}' > "$T/le-budgets.json"
check "$(LE pick --json) $(field "['account']")" "0 main" "…as does one past 720 hours"
rm -f "$T/le-budgets.json"
# the registry row's own: one present that does not read is the narrowest floor, never the 6 h default (round 2's review)
cp "$T/accounts.le.json" "$T/accounts.le.keep"
le_reg() { python3 -c "import json,sys;d=json.load(open(sys.argv[1]));d['accounts'][0]['rules']['login_min_left']=json.loads(sys.argv[2]);json.dump(d,open(sys.argv[1],'w'))" "$T/accounts.le.json" "$1"; }
le_reset; le_at "$S1" $D20; le_at "$P1" $D25
le_reg 2; le_at "$S1" $H3
check "$(LE pick --json) $(field "['account']")" "0 spare" "a registry row's login_min_left 2: 3 h left runs"
le_reg '"48"'; le_at "$S1" $D20; rm -f "$S1/login-ends.json"
check "$(LE pick --json) $(field "['account']")" "0 main" "…one that does not read (\"48\") refuses 20 days left: the narrowest floor"
has "$T/out" "under login_min_left 720 h (rules.login_min_left '48' does not read: the narrowest)" "…saying so"
LE pick > /dev/null
has "$T/out" "spare's rules.login_min_left '48' is not a number of hours from 0 to 720; using 720, the narrowest" "…and on stderr outside --json"
le_reg 1000
check "$(LE pick --json) $(field "['account']")" "0 main" "…as does one past 720 hours"
cp "$T/accounts.le.keep" "$T/accounts.le.json"; rm -f "$T/accounts.le.keep"; unset -f le_reg
rm -f "$T/le-budgets.json"

# no other road lifts it: the overdraw pass, the primary's at-once road (R8: the walk otherwise unchanged)
le_reset; le_at "$S1" $D20; le_at "$P1" $D25; use "$S1" "10 75"; use "$P1" "10 99"
check "$(LE pick --overdraw --json) $(field "['account'], 'overdraw' in d")" "0 spare True" "control: spare over its week bar is overdrawn"
le_at "$S1" $H3; rm -f "$S1/login-ends.json"
check "$(LE pick --overdraw --json)" 3 "the overdraw never lifts a login that ends in 3 h"
has "$T/out" "\"spare\", \"login ends in 3 h" "…its refusal kept"
le_reset; le_at "$S1" $D20; le_at "$P1" $D25; use "$S1" "10 75"; rm -f "$P1/stub-usage"
check "$(LE pick --json) $(field "['account']")" "0 main" "control: the primary with no reading runs it rather than nothing"
le_at "$P1" $H3; rm -f "$P1/login-ends.json"
check "$(LE pick --json)" 3 "…but not when its login ends in 3 h"
has "$T/out" "\"main\", \"login ends in 3 h" "…saying so"
check "$(LE pick --bound --json)" 3 "…bound work too"

# a pinned ship moves
le_reset; le_at "$S1" $D20; le_at "$P1" $D25
LE ships --pin pr/le spare > /dev/null
check "$(LE pick --ship pr/le --json) $(field "['account']")" "0 spare" "a ship pinned to spare stays on it"
le_at "$S1" $H3; rm -f "$S1/login-ends.json"
check "$(LE pick --ship pr/le --json) $(field "['account']")" "0 main" "…its login ending in 3 h: the ship moves, never waits there"
has "$T/out" "spare is near its login's end (login ends in 3 h (" "…saying why"
has "$T/out" "Wed 15:00 PDT to Sat 15:00 PDT))" "…its time and zone whole"

# a renewal moves the date, never the seat: a record that refuses is read again once 10 min old
le_at "$S1" $(plus $WED 2419200); rm -f "$T/auth-probes"
check "$(LE_NOW=$(plus $WED 60) LE pick --cached --json) $(field "['account']")" "0 main" "renewed: a --cached pick still reads the record"
check "$(LE_NOW=$(plus $WED 60) LE pick --json) $(field "['account']") $(probes_of "$S1")" "0 main 0" "…a live pick within 10 min of the read too"
check "$(LE_NOW=$(plus $WED 660) LE pick --json) $(field "['account']") $(probes_of "$S1")" "0 spare 1" "…11 min on, it reads it again and takes spare"
# a re-read that gets no answer never forgets the date it had (round 1's review)
le_reset; le_at "$S1" $H3; le_at "$P1" $D25
check "$(LE pick --json) $(field "['account']")" "0 main" "spare ends in 3 h: refused"
touch "$S1/stub-auth-none"
check "$(LE_NOW=$(plus $WED 660) LE pick --json) $(field "['account']")" "0 main" "…11 min on, \`claude auth status\` gives no JSON: still refused"
check "$(LE_NOW=$(plus $WED 720) LE pick --cached --json) $(field "['account']")" "0 main" "…a --cached pick too"
check "$(python3 -c "import json;d=json.load(open('$S1/login-ends.json'));print(d['ends'] == $H3 + 259200, d['answered'], d.get('carried'))")" "True False True" \
  "…the record keeps the end, carried, and is retried as a failed read"
rm -f "$S1/stub-auth-none"
# a .claude.json a session is rewriting names no seat: the record stands, never stamped [None, None] (the landing's review)
cp "$S1/.claude.json" "$T/le-claude.json"; printf '{"oauthAc' > "$S1/.claude.json"; rm -f "$T/auth-probes"
LE_NOW=$(plus $WED 1320) LE check > /dev/null
check "$(probes_of "$S1")" 1 "a torn .claude.json: check reads spare's \`claude auth status\`"
cp "$T/le-claude.json" "$S1/.claude.json"
check "$(python3 -c "import json;d=json.load(open('$S1/login-ends.json'));print(d['ends'] == $H3 + 259200, d['seat'])")" "True ['u-spare-', None]" \
  "a torn .claude.json: the record keeps its end and its seat"
check "$(LE_NOW=$(plus $WED 1380) LE pick --cached --json) $(field "['account']")" "0 main" "…and a --cached pick still refuses spare"
# an inherited token outranks the home's login and names no end: auth status reads the home's own (the landing's review).
# Each road runs when the record is due again (10 min after a read whose end refuses), so the call is made
envs() { n=$({ cat "$T/auth-env" 2>/dev/null || true; } | wc -l | tr -d ' '); rm -f "$T/auth-env"; echo "$n"; }
rm -f "$T/auth-env" "$T/auth-probes"
check "$(LE_NOW=$(plus $WED 1980) CLAUDE_CODE_OAUTH_TOKEN=t LE pick --json) $(field "['account']") $(probes_of "$S1") $(envs)" "0 main 1 0" \
  "a caller's CLAUDE_CODE_OAUTH_TOKEN never clears a known end, nor reaches \`claude auth status\`"
check "$(python3 -c "import json;d=json.load(open('$S1/login-ends.json'));print(d['ends'] == $H3 + 259200, d['answered'])")" "True True" \
  "…the record keeps the home's date, read from its own sign-in"
check "$(LE_NOW=$(plus $WED 2640) ANTHROPIC_API_KEY=k ANTHROPIC_AUTH_TOKEN=k LE pick --json) $(field "['account']") $(probes_of "$S1") $(envs)" \
  "0 main 2 0" "…nor an ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN"
check "$(LE_NOW=$(plus $WED 3300) CLAUDE_CODE_USE_BEDROCK=1 LE pick --json) $(field "['account']") $(probes_of "$S1") $(envs)" "0 main 3 0" \
  "…nor a CLAUDE_CODE_USE_* provider in the caller's env"
# 2.1.330 answers oauth_token with no end for the federation pair (FEDERATION_RULE_ID alone answers claude.ai: the fix round's probe)
check "$(LE_NOW=$(plus $WED 3960) ANTHROPIC_FEDERATION_RULE_ID=r ANTHROPIC_ORGANIZATION_ID=o LE pick --json) $(field "['account']") $(probes_of "$S1") $(envs)" \
  "0 main 4 0" "…nor ANTHROPIC_FEDERATION_RULE_ID with ANTHROPIC_ORGANIZATION_ID"
check "$(LE_NOW=$(plus $WED 4620) ANTHROPIC_PROFILE=p LE pick --json) $(field "['account']") $(probes_of "$S1") $(envs)" "0 main 5 0" \
  "…nor ANTHROPIC_PROFILE"
check "$(LE_NOW=$(plus $WED 5280) CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR=7 CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR=8 LE pick --json) $(field "['account']") $(probes_of "$S1") $(envs)" \
  "0 main 6 0" "…nor a *_FILE_DESCRIPTOR"
# 2.1.330 keeps authMethod claude.ai under ANTHROPIC_UNIX_SOCKET and hides the date: only the list catches it (the fix round's review)
check "$(LE_NOW=$(plus $WED 5940) ANTHROPIC_UNIX_SOCKET=/nonexistent.sock LE pick --json) $(field "['account']") $(probes_of "$S1") $(envs)" \
  "0 main 7 0" "…nor ANTHROPIC_UNIX_SOCKET"
# an answer for a token or key whatever its road (one login_env does not know yet) is no answer: the end is carried (D1, B)
echo oauth_token > "$S1/stub-auth-method"
check "$(LE_NOW=$(plus $WED 6600) LE pick --json) $(field "['account']") $(probes_of "$S1")" "0 main 8" \
  "an oauth_token answer by a road login_env missed: the known end still refuses"
check "$(python3 -c "import json;d=json.load(open('$S1/login-ends.json'));print(d['ends'] == $H3 + 259200, d['answered'], d.get('carried'), 'oauth_token' in d['why'])")" \
  "True False True True" "…carried, retried as a failed read, the method named"
echo api_key > "$S1/stub-auth-method"
check "$(LE_NOW=$(plus $WED 7260) LE pick --json) $(field "['account']") $(probes_of "$S1")" "0 main 9" "…an api_key answer too"
# the home's own settings (an apiKeyHelper, a provider) answer for another method: the home's runs use it too, so its
# end is unknown and refuses nothing, and no old date is carried that would refuse for good (the landing's narrow round)
echo api_key_helper > "$S1/stub-auth-method"
check "$(LE_NOW=$(plus $WED 7920) LE pick --json) $(field "['account']") $(probes_of "$S1")" "0 spare 10" \
  "the home's own apiKeyHelper answers (api_key_helper): its end is unknown, and the row runs"
check "$(python3 -c "import json;d=json.load(open('$S1/login-ends.json'));print(d['ends'], d['answered'], d.get('carried'), 'api_key_helper' in d['why'])")" "None True None True" \
  "…the record carries no old date and names the method"
# a refusing claude.ai end first, so a third_party answer has one to drop
rm -f "$S1/stub-auth-method" "$S1/login-ends.json"
check "$(LE_NOW=$(plus $WED 25200) LE pick --json) $(field "['account']")" "0 main" "spare's claude.ai end read again, and passed: refused"
echo third_party > "$S1/stub-auth-method"
check "$(LE_NOW=$(plus $WED 25860) LE pick --json) $(field "['account']") $(probes_of "$S1")" "0 spare 12" \
  "…a provider in its settings (third_party), read 11 min on: its end is unknown, and the row runs"
rm -f "$S1/stub-auth-method" "$S1/login-ends.json"
LE expiring --label spare --json > /dev/null   # spare's 3 h end read again
check "$(python3 -c "import json;print(json.load(open('$S1/login-ends.json'))['ends'] == $H3 + 259200)")" True "…and its claude.ai sign-in's end is read again"
echo 9e22 > "$S1/stub-login-ends"; rm -f "$S1/login-ends.json"
check "$(LE expiring --json) $(fx "[x['ends'] for x in d if x['label'] == 'spare']")" "0 [None]" \
  "an absurd loginExpiresAt does not read: no end kept, nothing raised"
check "$(LE expiring)" 0 "…and expiring's text still prints"
le_at "$S1" $H3; rm -f "$S1/login-ends.json"
LE expiring --label spare --json > /dev/null   # the 3 h end read again, for the cases after
# a record whose end is absurd (damaged by hand) is no record, never a crash (the landing's review)
cp "$S1/login-ends.json" "$T/le-rec.json"
python3 -c "import json;d=json.load(open('$T/le-rec.json'));d['ends']=-1e20;json.dump(d,open('$S1/login-ends.json','w'))"
check "$(LE limits spare --json --cached) $(field "[0]['login_ends']")" "0 None" "a damaged record's absurd end reads as none"
cp "$T/le-rec.json" "$S1/login-ends.json"
# a record that cannot be written still judges this process's later reads (the landing's review)
rm -f "$S1/login-ends.json"; mkdir "$S1/login-ends.json"
check "$(LE pick --json) $(field "['account']")" "0 main" "login-ends.json not writable: the end just read still refuses spare"
check "$(LE limits spare --json) $(fx "d[0]['login_end_off'].startswith('login ends in 3 h')")" "0 True" \
  "…and limits' later read in the same process holds it (the per-process record; the fix round's review)"
rmdir "$S1/login-ends.json"; cp "$T/le-rec.json" "$S1/login-ends.json"
# an end weeks back gets its date, not a weekday that reads as this week's (the landing's review)
le_raw_at "$S1" $(plus $WED -1728000); rm -f "$S1/login-ends.json"
check "$(LE expiring)" 0 "a login that ended 20 days ago…"
has "$T/out" "spare: ended Sep 17 " "…is named by its date"
le_at "$S1" $H3; rm -f "$S1/login-ends.json"; LE expiring --label spare --json > /dev/null
check "$(LE limits spare --json --cached) $(field "[0]['login_end_off'][:17]")" "0 login ends in 3 h" "limits --json names the end's refusal in login_end_off"
rm -f "$S1/stub-login-ends"
check "$(LE_NOW=$(plus $WED 1320) LE pick --json) $(field "['account']")" "0 spare" \
  "a signed-in claude.ai answer that names no date (an older Claude Code): the end is unknown, and the row runs"
le_raw_at "$S1" $(plus $WED -3600); rm -f "$S1/login-ends.json"
LE limits spare > /dev/null
has "$T/out" "login ended " "limits' text says a login that ended so"
hasnt "$T/out" "(in 0 min)" "…never as one that ends in 0 min"
le_at "$S1" $(plus $WED 20400); rm -f "$S1/login-ends.json"
LE pick > /dev/null
has "$T/out" "login ends in 5 h (" "5 h 40 left reads 5 h, never 6 h, under a 6 h floor"
# a home signed in as another account: another seat's record is none
le_reset; le_at "$S1" $H3; le_at "$P1" $D25; LE expiring --json > /dev/null
echo '{"oauthAccount": {"accountUuid": "u-other-0001", "emailAddress": "y@example.com"}}' > "$S1/.claude.json"
check "$(LE expiring --cached --json) $(fx "[x['label'] for x in d if x['ends'] is None]")" "0 ['spare']" "a record of another seat is no record of this one"
signed
# a row the login guard refuses: its home's date is another seat's, never shown as the row's
le_reset; le_at "$S1" $H3; le_at "$P1" $D25
cat > "$T/le-logins.json" <<'J'
{"logins": {"main": {"email": "m@example.com", "macs": ["laptop"]}, "spare": {"email": "z@example.com", "macs": ["laptop"]}}}
J
ACCOUNT_LOGINS="$T/le-logins.json" LE check > /dev/null
check "$(ACCOUNT_LOGINS="$T/le-logins.json" LE expiring --json) $(fx "[(x['label'], x['ends']) for x in d if x['label'] == 'spare']")" "0 [('spare', None)]" \
  "expiring: a guard-refused row lists no date"
has "$T/out" "signed in as another account" "…its refusal for why"
check "$(ACCOUNT_LOGINS="$T/le-logins.json" LE limits spare --json --cached) $(field "[0]['login_ends'], d[0]['login_end_off']")" "0 None None" "…nor does limits --json"
rm -f "$T/le-logins.json"

# a Mac over ssh reads its keychain's login nowhere: no read, the runs' record stands (the bulletin, 2026-11-19)
le_reset; le_at "$S1" $D20; le_at "$P1" $D25
check "$(ACCOUNT_PLATFORM=darwin SSH_CONNECTION="a 1 b 22" LE expiring --json) $(fx "[x['ends'] for x in d]") $(if test -f "$T/auth-probes"; then echo 0; else echo 1; fi)" \
  "0 [None, None] 1" "a Mac over ssh: no \`claude auth status\`, no record"
has "$T/out" "not read over ssh" "…saying why"
LE expiring --json > /dev/null; rm -f "$T/auth-probes"
check "$(ACCOUNT_PLATFORM=darwin SSH_CONNECTION="a 1 b 22" LE_NOW=$(plus $WED 25200) LE expiring --json) $(field "[0]['ends'] == $D20") $(if test -f "$T/auth-probes"; then echo 0; else echo 1; fi)" \
  "0 True 1" "…a record its own session left stands, never read again from there"
check "$(ACCOUNT_PLATFORM=linux SSH_CONNECTION="a 1 b 22" LE_NOW=$(plus $WED 25200) LE expiring --json) $(wc -l < "$T/auth-probes" | tr -d ' ')" \
  "0 2" "…while a Linux host over ssh reads its one store"

# a record written a moment after the judging time (the pick's own logged-out probe, a sibling pick) is fresh: no
# second read, and a read never back-dates the record (round 2's review)
le_reset; le_at "$S1" $D20; le_at "$P1" $D25
LE_NOW=$(plus $WED 5) LE expiring --json > /dev/null; rm -f "$T/auth-probes"
check "$(LE expiring --json) $(if test -f "$T/auth-probes"; then echo 0; else echo 1; fi)" "0 1" "a record 5 s ahead of the judging time is fresh: no new read"
rm -f "$S1/login-ends.json" "$P1/login-ends.json"; LE_NOW=$(plus $WED 1200) LE expiring --json > /dev/null; rm -f "$T/auth-probes"
check "$(LE expiring --json) $(wc -l < "$T/auth-probes" | tr -d ' ')" "0 2" "…one 20 min ahead (a clock stepped back) is read again"
check "$(python3 -c "import json;print(json.load(open('$S1/login-ends.json'))['at'] == int($WED))")" True "…and dated now, so it is not read on every call"
# expiring --label: one row, one read (dispatch-queue's claim gate re-reads a refusing end with it)
le_reset; le_at "$S1" $D20; le_at "$P1" $D25
check "$(LE expiring --label spare --json) $(fx "[x['label'] for x in d]") $(probes_of "$S1") $(probes_of "$P1")" "0 ['spare'] 1 0" \
  "expiring --label spare: that row alone, read once"
check "$(LE expiring --label nobody)" 0 "…a label with no row lists none"
has "$T/out" "no Claude login here is labelled nobody" "…saying so"
check "$(LE expiring --days 3)" 0 "expiring --days 3 with none so near"
has "$T/out" "none of this host's Claude logins ends within 3 days" "…says so plainly"
# span rounds days down: 4.96 days left is 4.9, never 5.0
le_at "$P1" $(plus $WED 428544); rm -f "$P1/login-ends.json"
LE expiring > /dev/null
has "$T/out" "(in 4.9 days)" "4.96 days left reads 4.9 days, rounded down"

# check and doctor say it
le_reset; le_at "$S1" $H3; le_at "$P1" $D25
LE check > /dev/null
has "$T/out" "main (primary): m@example.com" "check"
has "$T/out" "(in 25.0 days)" "…names each login's end"
has "$T/out" "never picked: login ends in 3 h" "…and the one it refuses"
cat > "$T/le-logins.json" <<'J'
{"logins": {"main": {"email": "m@example.com", "macs": ["laptop"]}, "spare": {"email": "y@example.com", "macs": ["laptop"]}}}
J
ACCOUNT_LOGINS="$T/le-logins.json" ACCOUNT_HOST=laptop LE doctor --local > /dev/null
has "$T/out" "spare: never picked: login ends in 3 h" "doctor: a login that ends within login_min_left is a fix"
has "$T/out" "main: login ends " "…and every other login's end is a line"
le_at "$P1" $(plus $WED 172800); rm -f "$P1/login-ends.json"
ACCOUNT_LOGINS="$T/le-logins.json" ACCOUNT_HOST=laptop LE doctor --local > /dev/null
has "$T/out" "(in 2.0 days) — renew it before then: claude auth login" "…one within 5 days says to renew it"
echo '{"logins": {"main": {"email": "m@example.com", "macs": ["laptop"]}, "spare": {"macs": ["laptop"]}}}' > "$T/le-logins.json"
ACCOUNT_LOGINS="$T/le-logins.json" ACCOUNT_HOST=laptop LE doctor --local > /dev/null
has "$T/out" "spare: the logins file names no e-mail for it" "…and a row the logins file names no e-mail for keeps that line beside its end"
le_at "$S1" $H3; rm -f "$S1/login-ends.json"; LE expiring --label spare --json > /dev/null   # doctor reads the record there
echo '{"logins": {"main": {"email": "m@example.com", "macs": ["laptop"]}, "spare": {"email": "y@example.com", "macs": ["desk"]}}}' > "$T/le-logins.json"
ACCOUNT_LOGINS="$T/le-logins.json" ACCOUNT_HOST=laptop LE doctor --local > /dev/null
has "$T/out" "spare: never picked: login ends in 3 h" "doctor: a row listed for no host here, which the walk still reaches, names its end's refusal (the fix round's review)"
echo '{"logins": {"main": {"email": "m@example.com", "macs": ["laptop"]}}}' > "$T/le-logins.json"
ACCOUNT_LOGINS="$T/le-logins.json" ACCOUNT_HOST=laptop LE doctor --local > /dev/null
has "$T/out" "spare: never picked: login ends in 3 h" "…and one missing from the logins file"
le_reset; rm -f "$P1/login-ends.json" "$S1/login-ends.json" "$T/le-logins.json" "$T/accounts.le.json"
unset -f LE plus le_at le_raw_at probes_of le_reset fx

echo "token-backed Claude logins (token_secret, .oauth-token) and bin/account-tokens"
TK="$HOME/.claude-acct-tok"; TK2="$HOME/.claude-acct-tok2"
mkdir -p "$HOME/projects/privy/_secrets" "$HOME/projects/regatta" "$HOME/projects/owned-app" "$T/peer-mac" "$T/node-fenced/.config/regatta/lighthouse" "$T/node-other"
TOKVAL="standin-oat-alpha-987654"
python3 -c 'import json,sys; json.dump({"TOK1": sys.argv[1], "TOK1_MINTED": "2026-09-07T19:00:00Z"}, open(sys.argv[2], "w"))' "$TOKVAL" "$HOME/projects/privy/_secrets/claude.json"
ln -sfn "$HOME/projects/privy/_secrets" "$(cfg_own regatta/secrets)"
cat > "$T/accounts.tok.json" <<'EOF'
{"accounts": [
  {"label": "seat-tok", "provider": "claude", "home": "~/.claude-acct-tok", "token_secret": "s.json",
   "rules": {"week_max": 30, "window_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}}],
 "capabilities": {}}
EOF
sed 's/"s.json"/"claude.json:TOK1"/' "$T/accounts.tok.json" > "$T/accounts.tok2.json" && mv "$T/accounts.tok2.json" "$T/accounts.tok.json"
AT() { ACCOUNTS_FILE="$T/accounts.tok.json" ACCOUNT_NOW=$WED python3 "$B/account-tokens" "$@" > "$T/out" 2>&1; echo $?; }
AK() { ACCOUNTS_FILE="$T/accounts.tok.json" ACCOUNT_NOW=$WED python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
tok_field() { python3 -c "import json;d=json.load(open('$T/out'));print(d$1)"; }
tok_fx() { python3 -c "import json;d=json.load(open('$T/out'));print($1)"; }
tok_use() { echo "$2" > "$1/stub-usage"; }
check "$(AT --check --local)" 1 "account-tokens --check before delivery: exit 1"
has "$T/out" "missing" "…reports .oauth-token missing"
deliver_of() { SECRETS_DIR="$1" ACCOUNTS_FILE="$T/accounts.tok.json" python3 -c 'import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("acct_dl", sys.argv[1]); a = u.module_from_spec(u.spec_from_loader(l.name, l)); l.exec_module(a)
print("here" if a.token_deliver_line({"label": "seat-tok"}).startswith(str(a.BIN)) else "elsewhere")' "$B/account"; }
ln -sfn "$T/no-such-drive/_secrets" "$T/secrets-dangling"
check "$(deliver_of "$T/secrets-dangling")" "here" "the delivery line judges the secrets entry by lstat: a link whose drive does not answer is never followed (a hook's walk outside claude-host)"
check "$(deliver_of "$T/secrets-absent")" "elsewhere" "…and no entry at all names the Mac that holds the vault"
rm -f "$T/secrets-dangling"; unset -f deliver_of
SD="$HOME/projects/privy/_secrets"
at_py() { SECRETS_DIR="$SD" ACCOUNTS_FILE="$T/accounts.tok.json" python3 -c 'import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("at_py", sys.argv[1]); a = u.module_from_spec(u.spec_from_loader(l.name, l)); l.exec_module(a)
try:
    r = eval(sys.argv[2], {"a": a})
    print("ok", r if isinstance(r, str) else r[2] if isinstance(r, tuple) and len(r) == 3 else r[0])
except (OSError, ValueError) as e:
    print("refused", e)' "$B/account-tokens" "$1" 2>&1; }
SHF="$HOME/projects/privy/_secrets/shared.env"
printf 'TOKEN=ci-ab\nCLAUDE_SEAT_X_OAUTH_TOKN=sk-x\n' > "$SHF"
check "$(at_py 'a.resolve_secret("seat-x", "shared.env")' | cut -d' ' -f1)" "refused" "a shared secrets file without the label's own key refuses, never falling through to another secret's TOKEN"
printf 'TOKEN=ci-ab\nCLAUDE_SEAT_X_OAUTH_TOKEN=sk-x\n' > "$SHF"
check "$(at_py 'a.resolve_secret("seat-x", "shared.env")')" "ok shared.env:CLAUDE_SEAT_X_OAUTH_TOKEN" "…its own key is taken"
printf 'TOKEN=sk-y\n' > "$SHF"
check "$(at_py 'a.resolve_secret("seat-x", "shared.env")')" "ok shared.env:TOKEN" "…and a file of one key may still name it TOKEN"
printf 'CLAUDE_SEAT_X_OAUTH_TOKEN=sk-x\nOTHER_API_KEY=ab\nMINTED=2025-01-01\n' > "$SHF"
touch -t 202611200000 "$SHF"
check "$(at_py 'str(a.resolve_secret("seat-x", "shared.env")[1] > 1767225600)')" "ok True" "a shared file's bare MINTED is another secret's: the token's mint is the file's mtime"
printf 'TOKEN=sk-y\nMINTED=2025-01-01\n' > "$SHF"
check "$(at_py 'str(a.resolve_secret("seat-x", "shared.env")[1] < 1767225600)')" "ok True" "…while a file of one key takes it"
rm -f "$SHF"
check "$(at_py 'a.write_local_token("seat-ghost", "'"$T"'/ghost-home", "tok-gh", 1789000000)' | sed 's/: .*//')" "refused token written, but \`account add seat-ghost --no-login\` exited 1" "a delivery whose account add fails reports it, never \"delivered\" (a home with no hooks or links)"
ln -s "$T" "$T/ghost-home/skills"   # account add links skills first, before a step that can fail
check "$(at_py 'a.write_local_token("seat-ghost", "'"$T"'/ghost-home", "tok-gh", 1789000000)' | sed 's/: .*//')" "refused token written, but \`account add seat-ghost --no-login\` exited 1" "…and the next delivery retries the add though skills is a link (the first-start keys say it finished)"
printf '{"hasCompletedOnboarding": true, "claudeInChromeDefaultEnabled": false, "lastOnboardingVersion": "2.1.0", "numStartups": 1}\n' > "$T/ghost-home/.claude.json"
check "$(at_py 'a.write_local_token("seat-ghost", "'"$T"'/ghost-home", "tok-gh", 1789000000)')" "ok ok" "…a home whose add finished is never added again"
check "$(at_py 'str(a.add_owed("'"$T"'/ghost-home"))')" "ok False" "…and the check finds nothing owed there"
rm -f "$T/ghost-home/skills"
check "$(at_py 'str(a.add_owed("'"$T"'/ghost-home"))')" "ok True" "a home whose add did not finish is owed to the check and the dry run, never ok"
unset -f at_py; unset SD
echo '[]' > "$T/accounts.list.json"
check "$(ACCOUNTS_FILE="$T/accounts.list.json" ACCOUNT_NOW=$WED python3 "$B/account-tokens" --check --local 2>&1 | grep -c 'does not read')" 1 \
  "a registry that is no JSON object reads as unreadable, never a traceback"
check "$(CLAUDE_UNATTENDED=1 AT --local)" 2 "CLAUDE_UNATTENDED refuses account-tokens live writes (exit 2)"
check "$(REGATTA_UNATTENDED=1 AT --local)" 2 "REGATTA_UNATTENDED refuses account-tokens live writes (exit 2)"
check "$(if test -e "$TK/.oauth-token"; then echo 0; else echo 1; fi)" 1 "…nothing written on unattended refusal"
check "$(AT --dry-run --local)" 0 "account-tokens --dry-run --local: exit 0"
has "$T/out" "would" "…prints dry-run plan"
hasnt "$T/out" "$TOKVAL" "…never prints the secret value"
check "$(if test -e "$TK/.oauth-token"; then echo 0; else echo 1; fi)" 1 "…dry-run writes nothing"
check "$(AT --local)" 0 "account-tokens --local delivers .oauth-token"
hasnt "$T/out" "$TOKVAL" "…delivery output never prints the secret value"
check "$(cat "$TK/.oauth-token")" "$TOKVAL" "…writes exact token bytes"
check "$(python3 -c "import os; print(oct(os.stat('$TK/.oauth-token').st_mode & 0o777))")" "0o600" "…mode is 0600"
MINT_EP=$(python3 -c 'import datetime as d; print(int(d.datetime(2026,9,7,19,0,tzinfo=d.timezone.utc).timestamp()))')
check "$(python3 -c "import os; print(int(os.stat('$TK/.oauth-token').st_mtime))")" "$MINT_EP" "…mtime set to SEAT_TOK_MINTED"
check "$(AT --check --local)" 0 "account-tokens --check --local after delivery: exit 0 (in sync)"
EARLY_EP=$((MINT_EP - 6 * 86400))
chmod 644 "$TK/.oauth-token"; python3 -c "import os,sys; os.utime(sys.argv[1], (int(sys.argv[2]), int(sys.argv[2])))" "$TK/.oauth-token" "$EARLY_EP"
check "$(AT --local)" 0 "a same-bytes token file of mode 0644 is re-delivered"
check "$(python3 -c "import os; s=os.stat('$TK/.oauth-token'); print(oct(s.st_mode & 0o777), int(s.st_mtime))")" "0o600 $EARLY_EP" "…to mode 0600, keeping its earlier mint, never the vault's later date"
python3 -c "import os,sys; os.utime(sys.argv[1], (int(sys.argv[2]), int(sys.argv[2])))" "$TK/.oauth-token" "$MINT_EP"
cp "$TK/.claude.json" "$T/tok-cj.keep"; printf '{"torn' > "$TK/.claude.json"
check "$(AT --local)" 1 "a torn .claude.json fails that host's delivery (exit 1)"
has "$T/out" "!! seat-tok@" "…as that host's line"
hasnt "$T/out" "Traceback" "…never a traceback that ends the run"
cp "$T/tok-cj.keep" "$TK/.claude.json"; rm -f "$T/tok-cj.keep"
# Re-delivery without explicit mint timestamp preserves existing mtime when sha256 matches
python3 -c 'import json,sys; json.dump({"TOK1": sys.argv[1]}, open(sys.argv[2], "w"))' "$TOKVAL" "$HOME/projects/privy/_secrets/claude.json"
check "$(AT --local)" 0 "re-delivery with unchanged sha256 and no mint field: exit 0"
check "$(python3 -c "import os; print(int(os.stat('$TK/.oauth-token').st_mtime))")" "$MINT_EP" "…preserves existing mint mtime"
# ssh delivery to peer Mac and fenced Linux node (unfenced node skipped, node registry synced, link-logins run)
mkdir -p "$(cfg_own wharf-runs/nodes/box-a)" "$(cfg_own wharf-runs/nodes/box-b)"
printf 'peerbox:peerbox-ssh\nbox-b:box-b-ssh\n' > "$(cfg_own wharf-runs/ssh)"   # box-b is a node too: its fence holds
echo "agent@box-a-ssh" > "$(cfg_own wharf-runs/nodes/box-a/ssh)"
printf 'seat-tok\n' > "$(cfg_own wharf-runs/nodes/box-a/logins)"
echo "agent@box-b-ssh" > "$(cfg_own wharf-runs/nodes/box-b/ssh)"
printf 'main\n' > "$(cfg_own wharf-runs/nodes/box-b/logins)"
mkdir -p "$T/node-core/modules/wharf-runs/node" "$T/node-fenced/.config/regatta/wharf-runs/node" "$T/peer-mac/.config/regatta"
echo "$T/node-core" > "$T/node-fenced/.config/regatta/home"
printf 'seat-tok\n' > "$T/node-fenced/.config/regatta/wharf-runs/node/logins"
printf '#!/bin/sh\necho "linked ${NODE_UP_NO_RETEST:-}" > "%s/linked-flag"\n' "$T/node-fenced" > "$T/node-core/modules/wharf-runs/node/link-logins"
chmod +x "$T/node-core/modules/wharf-runs/node/link-logins"
cat > "$T/tok-ssh" <<'EOF'
#!/bin/sh
echo "ssh $*" >> "$T_TOK_SSH_CALLS"
host="$1"; shift
case "$host" in
  peerbox-ssh) H="$T_TOK_PEER" ;;
  agent@box-a-ssh) H="$T_TOK_NODE_A" ;;
  *) exit 99 ;;
esac
# as ssh does: its words joined into one line the far shell parses
HOME="$H" REGATTA_CONFIG="$H/.config/regatta" exec sh -c "$*"
EOF
chmod +x "$T/tok-ssh"
: > "$T/tok-ssh.calls"
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT)" 0 \
  "account-tokens delivers over ssh to peer Mac and fenced Linux node"
hasnt "$T/tok-ssh.calls" "$TOKVAL" "…secret never appears in ssh argv"
hasnt "$T/out" "$TOKVAL" "…nor in stdout/stderr"
hasnt "$T/tok-ssh.calls" "box-b-ssh" "…unfenced node (seat-tok not in logins) is never contacted, though wharf-runs/ssh lists it"
check "$(cat "$T/peer-mac/.claude-acct-tok/.oauth-token") $(cat "$T/node-fenced/.claude-acct-tok/.oauth-token")" "$TOKVAL $TOKVAL" "…peer Mac and fenced node received .oauth-token"
check "$(if test -f "$T/node-fenced/linked-flag"; then echo 0; else echo 1; fi) $(if test -e "$T/node-fenced/.config/regatta/lighthouse/accounts.json"; then echo 0; else echo 1; fi)" "0 1" \
  "…node ran link-logins and never wrote its walk (node-up's own, under its narrowing)"
check "$(cat "$T/node-fenced/linked-flag")" "linked 1" "…told to test no held builder in that call, which takes minutes"
has "$T/out" "yard-node up" "…and names node-up's road for the walk's missing row"
has "$T/tok-ssh.calls" '/.local/bin:$PATH" python3 -c' "…the far command puts the login's .local/bin first, where claude lives (a plain ssh login lacks it)"
# a Mac keeps its own yard node's settings under wharf-runs/node/: on a peer Mac that folder never makes it a node
mkdir -p "$T/peer-mac/.config/regatta/wharf-runs/node"; printf 'other\n' > "$T/peer-mac/.config/regatta/wharf-runs/node/logins"
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --check --host peerbox)" 0 \
  "a peer whose config holds wharf-runs/node/logins without the label is still checked"
if [ "$(uname)" = Linux ]; then   # a Linux host with the fence is a node, whatever the caller called it
  has "$T/out" "skipped" "…on Linux the fence judges it a node and skips it"
else
  hasnt "$T/out" "skipped" "…on a Mac it is a peer, never skipped as a node"
fi
rm_own "$T/peer-mac/.config/regatta/wharf-runs/node"
# an unreadable token file on the far host is a problem to repair, never the agent's crash (root reads it anyway)
if [ "$(id -u)" != 0 ]; then
chmod 000 "$T/peer-mac/.claude-acct-tok/.oauth-token"
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --check --host peerbox)" 1 \
  "an unreadable token file on a peer is owed"
hasnt "$T/out" "PermissionError" "…named as a problem, never the agent's crash"
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --host peerbox)" 0 \
  "…and delivery repairs it"
check "$(python3 -c "import os; print(oct(os.stat('$T/peer-mac/.claude-acct-tok/.oauth-token').st_mode & 0o777))") $(cat "$T/peer-mac/.claude-acct-tok/.oauth-token")" "0o600 $TOKVAL" "…to mode 0600 and the token's bytes"
fi
# A corrected earlier mint narrows expiry even when the token bytes are unchanged. Checks never repair it.
python3 -c 'import json,sys; json.dump({"TOK1": sys.argv[1], "TOK1_MINTED": "2026-09-06T19:00:00Z"}, open(sys.argv[2], "w"))' "$TOKVAL" "$HOME/projects/privy/_secrets/claude.json"
check "$(AT --check --local)" 1 "same token with an earlier vault mint is owed locally"
has "$T/out" "mint timestamp is later than vault" "…check names the overstated lifetime"
check "$(python3 -c "import os; print(int(os.stat('$TK/.oauth-token').st_mtime))")" "$MINT_EP" "…check leaves mint unchanged"
check "$(AT --dry-run --local)" 0 "earlier mint dry run succeeds"
has "$T/out" "would-deliver" "…plans delivery despite unchanged token bytes"
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --check --host peerbox)" 1 \
  "same token with an earlier vault mint is owed on the peer"
has "$T/out" "mint timestamp is later than vault" "…remote check names the overstated lifetime"
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT)" 0 \
  "re-delivery corrects the mint locally and over ssh"
for tok_home in "$TK" "$T/peer-mac/.claude-acct-tok" "$T/node-fenced/.claude-acct-tok"; do
  check "$(python3 -c 'import os,sys; print(int(os.stat(sys.argv[1]).st_mtime))' "$tok_home/.oauth-token")" "$((MINT_EP - 86400))" \
    "…earlier mint applied at $tok_home"
done
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --check)" 0 \
  "corrected mint checks green on all targets"
echo yardbox > "$(cfg_own wharf-runs/nodes/box-a/name)"   # a node's host name, as account's deliver line prints it
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --check --host yardbox)" 0 \
  "--host takes a node by its name file, not only its folder or alias"
has "$T/out" "seat-tok@box-a" "…and judges that node"
echo yes > "$(cfg_own wharf-runs/nodes/box-a/ephemeral)"   # a trial guest: out of a fleet-wide pass, in where --host names it
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --check)" 0 \
  "a fleet-wide check beside an ephemeral node: exit 0"
hasnt "$T/out" "seat-tok@box-a" "…and leaves the ephemeral node out"
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --check --host box-a)" 0 \
  "…and --host still reaches it"
has "$T/out" "seat-tok@box-a" "…by name"
: > "$(cfg_own wharf-runs/nodes/box-a/ephemeral)"   # an empty mark still narrows: present is the mark (traps-guards)
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT --check)" 0 \
  "a fleet-wide check beside an empty ephemeral file: exit 0"
hasnt "$T/out" "seat-tok@box-a" "…an empty ephemeral file leaves the node out of a fleet-wide pass too"
rm -f "$(cfg_own wharf-runs/nodes/box-a/ephemeral)"
rm -f "$(cfg_own wharf-runs/nodes/box-a/name)"
# A later vault-file mtime must still preserve that earlier mint on unchanged tokens.
python3 -c 'import json,sys; json.dump({"TOK1": sys.argv[1]}, open(sys.argv[2], "w"))' "$TOKVAL" "$HOME/projects/privy/_secrets/claude.json"
check "$(T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_NODE_A="$T/node-fenced" ACCOUNT_SSH="$T/tok-ssh" AT)" 0 \
  "unchanged token re-delivery with later source mtime succeeds"
for tok_home in "$TK" "$T/peer-mac/.claude-acct-tok" "$T/node-fenced/.claude-acct-tok"; do
  check "$(python3 -c 'import os,sys; print(int(os.stat(sys.argv[1]).st_mtime))' "$tok_home/.oauth-token")" "$((MINT_EP - 86400))" \
    "…preserves earlier mint at $tok_home"
done
# Restore the local timestamp for the login-end cases below.
python3 -c 'import os,sys; t = int(sys.argv[2]); os.utime(sys.argv[1], (t,t))' "$TK/.oauth-token" "$MINT_EP"
echo "server:server-claude" > "$(cfg_own wharf-runs/ssh)"
rm -rf "$(cfg_own wharf-runs/nodes)"

# account env, account run, credential_held, seat id, logged-out guards, doctor over ssh
mkdir -p "$TK/skills/finish"; : > "$TK/skills/finish/SKILL.md"
check "$(AK env seat-tok)" 0 "account env seat-tok"
has "$T/out" "CLAUDE_CONFIG_DIR=$TK" "…exports CLAUDE_CONFIG_DIR"
has "$T/out" ".oauth-token)" "…masks CLAUDE_CODE_OAUTH_TOKEN via command substitution"
hasnt "$T/out" "$TOKVAL" "…never prints raw token in account env"
# env --panel (bin/vscode-claude's one call): the row by this process's dir, its token checked as run checks it
check "$(CLAUDE_CONFIG_DIR="$TK" AK env --panel)" 0 "env --panel in seat-tok's dir"
has "$T/out" "CLAUDE_CONFIG_DIR=$TK" "…its lines"
has "$T/out" ".oauth-token)" "…the token's file line"
hasnt "$T/out" "$TOKVAL" "…never the token"
check "$(CLAUDE_CONFIG_DIR="$T/no-row-dir" AK env --panel; wc -c < "$T/out" | tr -d ' ')" "0
0" "…a dir no row names: nothing, exit 0 (the profile alone starts)"
check "$(AK env)" 2 "env with neither a LABEL nor --panel: refused"
check "$(CLAUDE_CONFIG_DIR="$TK" CLAUDE_CODE_USE_BEDROCK=1 AK env --panel; head -1 "$T/out" | tr ' ' '\n' | grep -c -x -e unset -e CLAUDE_CODE_USE_BEDROCK -e ANTHROPIC_API_KEY -e ANTHROPIC_FEDERATION_RULE_ID)" "0
4" "…its first line unsets what outranks the login: the probed list and an inherited CLAUDE_CODE_USE_* provider"
mv "$TK/.oauth-token" "$T/tok-aside"
check "$(CLAUDE_CONFIG_DIR="$TK" AK env --panel)" 4 "…its token owed and the dir's sign-in not the row's: exit 4, never the leftover sign-in"
has "$T/out" "deliver its token" "…naming the deliver line"
mv "$T/tok-aside" "$TK/.oauth-token"
printf '#!/bin/sh\necho "dir=[${CLAUDE_CONFIG_DIR:-}] len=[${#CLAUDE_CODE_OAUTH_TOKEN}] match=[$([ "${CLAUDE_CODE_OAUTH_TOKEN:-}" = "%s" ] && echo yes || echo no)] args=[$*]"\n' "$TOKVAL" > "$T/tok-run-claude"
chmod +x "$T/tok-run-claude"
mkdir -p "$T/tokbin"; cp "$T/tok-run-claude" "$T/tokbin/claude"
check "$(PATH="$T/tokbin:$PATH" CLAUDE_CODE_OAUTH_TOKEN=leak AK run seat-tok -p hi) $(cat "$T/out")" \
  "0 dir=[$TK] len=[${#TOKVAL}] match=[yes] args=[-p hi]" "account run seat-tok execs claude with .oauth-token and replaces caller token"
check "$(PATH="$T/tokbin:$PATH" CLAUDE_CODE_OAUTH_TOKEN=leak AK run main -p hi) $(cat "$T/out")" \
  "0 dir=[] len=[0] match=[no] args=[-p hi]" "account run main strips inherited CLAUDE_CODE_OAUTH_TOKEN on an OAuth row"
check "$(PATH="$T/tokbin:$PATH" AK run seat-tok --remote-control x)" 1 "account run seat-tok --remote-control refused"
has "$T/out" "inference-only" "…states inference-only hard limit"
check "$(PATH="$T/tokbin:$PATH" AK run seat-tok --chrome)" 1 "account run seat-tok --chrome refused"

# Seat id (t<7hex>), exhaustion log privacy, and twin detection
SEAT_ID=$(python3 -c "import hashlib; print('t' + hashlib.sha256(b'claude-oauth-token:$TOKVAL').hexdigest()[:7])")
cat > "$T/tok-seat.py" <<'PY'
import importlib.machinery, importlib.util, sys
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
reg = m.load_registry()
r = [x for x in reg["accounts"] if x["label"] == "seat-tok"][0]
m.record_exhaustion(r["home"], "five_hour", 1000, 100, "s1")
cfg = m.home_claude_json(r["home"])
before = cfg.read_bytes()
try:
    cfg.unlink()
    missing_ids = m.login_ids(r["home"]) == (sys.argv[2], None)
    cfg.write_text('{"oauthAccount":{"accountUuid":"stored-a-0001","organizationUuid":"stored-org-0001"}}')
    stored_ids = m.login_ids(r["home"]) == ("stored-a", "stored-o")
    cfg.write_text('{"oauthAccount": {"accountUu')   # torn mid-rewrite: unknown, never the token file's seat
    torn_ids = m.login_ids(r["home"]) == (None, None)
finally:
    cfg.write_bytes(before)
print(m.login_of(r)[0][0] == sys.argv[2], f'"account": "{sys.argv[2]}"' in open(sys.argv[3]).read(), missing_ids, stored_ids, torn_ids)
PY
check "$(ACCOUNTS_FILE="$T/accounts.tok.json" python3 "$T/tok-seat.py" "$B/account" "$SEAT_ID" "$TK/exhaustion.jsonl")" "True True True True True" \
  "token seat IDs reach exhaustion records, survive missing config, preserve stored OAuth seat precedence, and a torn config reads unknown"
check "$(grep -c "$TOKVAL" "$TK/exhaustion.jsonl")" 0 "…exhaustion.jsonl never holds the raw token"
rm -f "$TK/exhaustion.jsonl" "$T/tok-seat.py"
# A stored oauthAccount speaks for a token row only when its e-mail is the row's expected one; the guard matches
# only what it compared (the landing's review: a home switched from OAuth to another account's token)
cat > "$T/tok-ident.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
r = [x for x in m.load_registry()["accounts"] if x["label"] == "seat-tok"][0]
cfg = m.home_claude_json(r["home"])
before = cfg.read_bytes() if cfg.exists() else None
out = []
try:
    cfg.write_text(json.dumps({"oauthAccount": {"accountUuid": "old-acct-0001", "emailAddress": "other@example.com"}}))
    out.append(m.login_of(r)[0][0] == sys.argv[2])            # expected e-mail differs: the token's own seat
    r.pop("_login_match", None)
    out.append(m._login_refusal(r) is None)                    # ...and the old account's sign-in never refuses the row
    cfg.write_text(json.dumps({"oauthAccount": {"accountUuid": "same-acct-0001", "emailAddress": "Z@example.com"}}))
    out.append(m.login_of(r)[0][0] == "same-acct-0001")       # the same account: its stored seat
    cfg.unlink()
    r.pop("_login_match", None)
    out.append(m._login_refusal(r) is None and r.get("_login_match") is False)   # nothing compared: passes, no match
finally:
    if before is not None:
        cfg.write_bytes(before)
print(*out)
PY
echo '{"logins": {"seat-tok": {"email": "z@example.com"}}}' > "$T/tok-ident-logins.json"
check "$(ACCOUNT_LOGINS="$T/tok-ident-logins.json" ACCOUNTS_FILE="$T/accounts.tok.json" python3 "$T/tok-ident.py" "$B/account" "$SEAT_ID")" "True True True True" \
  "a token row keeps a stored seat only for its expected e-mail, an old account's sign-in never refuses it, and the guard matches only what it compared"
rm -f "$T/tok-ident.py" "$T/tok-ident-logins.json"

# Login ends (mint + 365 d), 30-day doctor/limits warning, non-blind over ssh on macOS, and login_min_left refusal
echo "m@example.com" > "$P1/stub-login"
echo '{"logins": {"seat-tok": {"macs": ["laptop"]}, "main": {"email": "m@example.com", "macs": ["laptop"]}}}' > "$T/tok-logins.json"
tok_use "$TK" "10 10"   # a token's sign-in is a server reading, never auth status alone
AK check > /dev/null
has "$T/out" "seat-tok: token (claude.json:TOK1)" "check shows token login and secret source"
has "$T/out" "(in 335.0 days)" "…and mint + 365 d end (30 days elapsed -> 335.0 days left)"
ACCOUNT_LOGINS="$T/tok-logins.json" ACCOUNT_PLATFORM=darwin SSH_CONNECTION='a 1 b 22' ACCOUNT_HOST=laptop AK doctor --local > /dev/null
hasnt "$T/out" "seat-tok: keychain" "doctor over ssh on macOS never treats a token login as keychain-blind"
# Move mint to 340 days before WED -> 25 days left (inside 30-day warn window!)
python3 -c "import os; t = int($WED) - 340 * 86400; os.utime('$TK/.oauth-token', (t, t))"
ACCOUNT_LOGINS="$T/tok-logins.json" ACCOUNT_HOST=laptop AK doctor --local > /dev/null
has "$T/out" "(in 25.0 days) — renew it before then:" "doctor warns 30 days before a setup-token's 365-day end"
has "$T/out" "claude setup-token" "…naming claude setup-token"
# A setup-token has no browser sign-in window: two days remaining still exceeds the six-hour budget.
python3 -c "import os; t = int($WED) - 363 * 86400; os.utime('$TK/.oauth-token', (t, t))"
tok_use "$TK" "10 10"; tok_use "$P1" "10 10"
check "$(AK pick --json) $(tok_field "['account']")" "0 seat-tok" "setup-token with two days left is still picked: no three-day subtraction"
# Move mint to 365 days - 3 hours before WED -> 3 h left (under login_min_left 6 h -> refused!)
python3 -c "import os; t = int($WED) - 365 * 86400 + 3 * 3600; os.utime('$TK/.oauth-token', (t, t))"
tok_use "$TK" "10 10"; tok_use "$P1" "10 10"; rm -f "$TK/usage-probe.json" "$P1/usage-probe.json"
check "$(AK pick --json) $(tok_field "['account']")" "0 main" "token within login_min_left (3 h left) is refused by pick"
has "$T/out" "login ends in 3 h" "…naming login ends in 3 h"
check "$(AK expiring --days 30)" 0 "account expiring lists near-expiry token row"
has "$T/out" "seat-tok:" "…seat-tok listed in expiring"
# Restore mint to 30 days before WED
python3 -c "import os; t = int($WED) - 30 * 86400; os.utime('$TK/.oauth-token', (t, t))"

# Logged-out marker: a token row's sign-in is the server's word (a probe that read a window), never `auth status`,
# which answers loggedIn for any token in its env, a revoked one included
check "$(AK logged-out --set seat-tok)" 0 "logged-out --set seat-tok"
check "$(AK pick --json) $(tok_field "['account']")" "0 main" "…marked token row is skipped by pick"
: > "$T/tok-auth-env"; rm -f "$TK/stub-usage" "$TK/usage-probe.json"   # get_usage answers nothing: a dead token
check "$(T_AUTH_ENV="$T/tok-auth-env" AK logged-out --probe --label seat-tok --json) $(tok_fx "[x['label'] for x in d]")" "0 ['seat-tok']" \
  "logged-out --probe keeps the marker while the server reads no window (a dead token), though auth status would say loggedIn"
check "$(grep -c . "$T/tok-auth-env")" 0 "…and never asks \`claude auth status\` for a token row"
: > "$TK/stub-nologin"; rm -f "$T/probes"
printf '%s\n' '{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","unifiedWindows":{"seven_day":{"utilization":0.1,"resetsAt":1}}}}' > "$TK/stub-haiku-rl"
check "$(AK logged-out --probe --label seat-tok --json) $(tok_fx "[x['label'] for x in d]") $(grep -c ':haiku' "$T/probes" 2>/dev/null)" "0 ['seat-tok'] 0" \
  "…nor clears it on a null get_usage: the logged-out probe never falls back to haiku (a pick holds the flock under its caller's timeout)"
rm -f "$TK/stub-nologin" "$TK/stub-haiku-rl"; tok_use "$TK" "10 10"
check "$(AK logged-out --probe --label seat-tok --json) $(tok_fx "[x['label'] for x in d]")" "0 []" "logged-out --probe clears marker once the server reads the token's window"
rm -f "$T/tok-auth-env"

# Hard capability limits in pick and pinned ships (--bound, --remote-control, --chrome)
rm -f "$TK/usage-probe.json" "$P1/usage-probe.json"
check "$(AK pick --json) $(tok_field "['account']") $(tok_field "['token_file']") $(tok_fx "'CLAUDE_CODE_OAUTH_TOKEN' in d['env']")" "0 seat-tok $TK/.oauth-token False" \
  "plain pick chooses seat-tok and names its token file, never the token"
hasnt "$T/out" "$TOKVAL" "…pick --json never prints the token"
check "$(AK pick --bound --json) $(tok_field "['account']") $(tok_field "['env']")" "0 main {}" "pick --bound skips token row and chooses primary with empty env"
check "$(AK pick --remote-control --json) $(tok_field "['account']")" "0 main" "pick --remote-control skips token row"
has "$T/out" "cannot serve Remote Control" "…naming Remote Control limit"
check "$(AK pick --chrome --json) $(tok_field "['account']")" "0 main" "pick --chrome skips token row"
has "$T/out" "cannot serve Claude in Chrome" "…naming Claude in Chrome limit"
AK ships --pin ship-tok seat-tok > /dev/null
check "$(AK pick --ship ship-tok --json) $(tok_field "['account']")" "0 seat-tok" "pinned ship stays on seat-tok for plain work"
check "$(AK pick --ship ship-tok --chrome --json) $(tok_field "['account']")" "0 main" "pinned ship moves off seat-tok when --chrome is needed"
AK ships --release ship-tok > /dev/null

# Limits probing: get_usage first, fallback to probe_haiku unified rate-limit headers on refusal or null windows
rm -f "$TK/usage-probe.json" "$TK/stub-usage" "$T/probes"
cat > "$TK/stub-haiku-rl" <<'EOF'
{"type":"system","subtype":"init"}
{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","unifiedWindows":{"five_hour":{"utilization":0.15,"resetsAt":"2026-10-07T22:00:00+00:00"},"seven_day":{"utilization":0.22,"resetsAt":"2026-10-10T20:00:00+00:00"}}}}
{"type":"result","subtype":"success","result":"ok"}
EOF
tok_use "$TK" "12 18"
check "$(AK limits seat-tok --json) $(tok_field "[0]['limits']['five_hour']") $(tok_field "[0]['limits']['seven_day']") $(grep -c ':haiku' "$T/probes")" \
  "0 12 18 0" "probe tries get_usage first and uses its answer without calling haiku"
hasnt "$T/out" "$TOKVAL" "…limits --json never prints the token"
rm -f "$TK/usage-probe.json" "$TK/stub-usage" "$T/probes"
check "$(AK limits seat-tok --json) $(tok_field "[0]['limits']['five_hour']") $(tok_field "[0]['limits']['seven_day']") $(grep -c ':haiku' "$T/probes")" \
  "0 15 22 1" "when get_usage refuses on a token row, probe falls back to one minimal haiku call and converts 0..1 utilization to %"
rm -f "$TK/usage-probe.json" "$T/probes"; touch "$TK/stub-nologin"
check "$(AK limits seat-tok --json) $(tok_field "[0]['limits']['seven_day']") $(grep -c ':haiku' "$T/probes")" \
  "0 22 1" "when get_usage returns null windows on a token row, probe also falls back to haiku headers"
rm -f "$TK/stub-nologin"
# Raw unified HTTP header parser: 7d-only, rejected lock, and active overage
cat > "$T/tok-hdr.py" <<'PY'
import importlib.machinery, importlib.util, sys
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
r1 = m.parse_unified_headers({"anthropic-ratelimit-unified-status": "allowed", "anthropic-ratelimit-unified-7d-utilization": "0.25", "anthropic-ratelimit-unified-7d-reset": "1791662400"})
r2 = m.parse_unified_headers({"anthropic-ratelimit-unified-status": "rejected", "anthropic-ratelimit-unified-5h-status": "rejected", "anthropic-ratelimit-unified-5h-utilization": "1.0", "anthropic-ratelimit-unified-7d-utilization": "0.28", "anthropic-ratelimit-unified-overage-status": "active"})
r3 = m.parse_rate_limit_info({"status": "allowed_warning", "unifiedWindows": {"five_hour": {"utilization": 1.04, "resetsAt": 1}}})
r4 = m.parse_rate_limit_info({"status": "rejected", "rateLimitType": "five_hour", "unifiedWindows": {"five_hour": {"utilization": 0.99, "resetsAt": 1}, "seven_day": {"utilization": 0.4, "resetsAt": 2}}})
r5 = m.parse_rate_limit_info({"status": "rejected", "rateLimitType": "seven_day_opus", "unifiedWindows": {"seven_day": {"utilization": 0.4, "resetsAt": 2}}})
r6 = m.parse_rate_limit_info({"status": "allowed", "overageStatus": "allowed", "unifiedWindows": {"seven_day": {"utilization": 1.0, "resetsAt": 2}}})
r7 = m.parse_rate_limit_info({"status": "allowed", "overageStatus": "rejected", "unifiedWindows": {"seven_day": {"utilization": 1.0, "resetsAt": 2}}})
r8 = m.parse_rate_limit_info({"status": "allowed", "rateLimitType": "seven_day", "utilization": 0.3, "resetsAt": 2})
print(r1["five_hour"], r1["kinds"], r1["seven_day"], r2["locked"], r2["extra_usage"]["enabled"], r3["five_hour"], r3["locked"], r4["locked"], r5["locked"],
      m.overage_on(r6), m.overage_on(r7), r8["seven_day"], r8["kinds"], m.no_five_hour({"provider": "claude"}, r8))
PY
check "$(python3 "$T/tok-hdr.py" "$B/account")" \
  "None ['weekly_all'] 25 ['five_hour'] True 104 ['five_hour'] ['five_hour'] [] True False 30 [] False" \
  "parse_unified_headers handles 7d-only window, rejected lock, active overage; 1.04 is 104% and locked; a rejection locks its own window only; a stream event's overageStatus alone says paid overage (the CLI adds overageEnabled only at allowed_warning); a lone rateLimitType fills its window but names no kind, so no_five_hour stays unknown"
# A token row's probe: haiku only after get_usage answered, one try; two get_usage timeouts end the probe (about 60 s)
cat > "$T/tok-timeout.py" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
from pathlib import Path
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
m.token_row = lambda a: True; m.token_secret_of = lambda a: "K"; m.read_oauth_token_state = lambda h: (True, None)
m.start_env = lambda a: {}; m.claude_bin = lambda: "claude"
calls = []
def hang(argv, **kw):
    calls.append("haiku" if "ok" in argv else "usage"); raise subprocess.TimeoutExpired(argv, 30)
def null(argv, **kw):
    calls.append("haiku" if "ok" in argv else "usage"); return subprocess.CompletedProcess(argv, 0, "", "")
a = {"provider": "claude", "home": Path(sys.argv[2])}
m.subprocess.run = hang; r1 = m.probe(a); n1 = list(calls); calls.clear()
m.subprocess.run = null; r2 = m.probe(a); n2 = list(calls)
print(r1, n1, r2, n2)
PY
check "$(python3 "$T/tok-timeout.py" "$B/account" "$T")" \
  "None ['usage', 'usage'] None ['usage', 'usage', 'haiku']" \
  "a token row's probe falls back to haiku only after get_usage answered, in one try: two timeouts cost no haiku call (pickup's 150 s pick holds two rows)"

# A token row's Fable room (fable-room-token, 2026-12-07): get_usage gives no limits[] and the haiku headers name no
# Fable window, so `--room fable` reads it by one minimal Fable call (fable_room), cached per row for FABLE_PROBE_S
echo "a token row's Fable room, read by one Fable call"
fx_reset() { rm -f "$TK/fable-probe.json" "$P1/fable-probe.json" "$TK/usage-probe.json" "$P1/usage-probe.json" "$T/probes"; }
fx_calls() { grep -c "^$1:fable\$" "$T/probes" 2>/dev/null; }
p1_fable_was=0; [ -f "$P1/stub-fable" ] && p1_fable_was=1
rm -f "$P1/stub-fable" "$P1/stub-nofable" "$TK/stub-usage" "$TK/stub-nologin"; tok_use "$P1" "10 10"
cat > "$TK/stub-fable-call" <<'EOF'
{"type":"system","subtype":"init"}
{"type":"assistant","message":{"model":"claude-fable-5-2","content":[{"type":"text","text":"ok"}]}}
{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","resetsAt":1797246000,"rateLimitType":"seven_day","unifiedWindows":{"seven_day":{"utilization":0.56,"resetsAt":1797246000,"status":"allowed"},"seven_day_overage_included":{"utilization":0.02,"resetsAt":1797246000,"status":"allowed"}}}}
{"type":"result","subtype":"success","is_error":false,"result":"ok","modelUsage":{"claude-fable-5-2":{}}}
EOF
cp "$TK/stub-fable-call" "$P1/stub-fable-call"   # were the primary ever called, it would answer: its count must stay 0
fx_reset
check "$(AK pick --room fable --json) $(tok_field "['account']") $(fx_calls "$TK") $(fx_calls "$P1")" "0 seat-tok 1 0" \
  "--room fable on a token row with no limits[]: one Fable call answered as Fable opens its room; the non-token primary is never called"
check "$(tok_fx "'Fable (probed' in d['reason'] and 'allowed' in d['reason']")" True "…the pick's reason names the probe, not a week figure"
hasnt "$T/out" "$TOKVAL" "…and never the token"
check "$(python3 -c "import json; c=json.load(open('$TK/fable-probe.json')); print(c['status'], c['why'], '$TOKVAL' in open('$TK/fable-probe.json').read())")" \
  "allowed allowed False" "fable-probe.json keeps the answer, never the token"
check "$(AK pick --room fable --json) $(tok_field "['account']") $(fx_calls "$TK")" "0 seat-tok 1" "a second pick within the hour reads the cache: no second Fable call"
check "$(AK limits seat-tok) $(fx_calls "$TK")" "0 1" "plain limits shows the probed room from the cache and never calls"
has "$T/out" "fable: yes (probed " "…\"fable: yes (probed HH:MM, allowed)\""
check "$(AK limits seat-tok --json) $(tok_field "[0]['limits']['fable']") $(tok_field "[0]['limits']['fable_probe']['status']") $(tok_field "[0]['limits']['fable_week']")" \
  "0 True allowed None" "limits --json carries fable True, its source, and no invented week figure"
check "$(AK limits seat-tok --room fable) $(fx_calls "$TK")" "0 1" "limits --room fable within the hour: the cache, no call"
rm -f "$TK/fable-probe.json"
check "$(AK limits seat-tok) $(fx_calls "$TK")" "0 1" "with no Fable answer cached, plain limits still never calls (the widget runs it every 10 min)"
has "$T/out" "fable: unknown" "…and says unknown"
check "$(AK pick --room fable --cached --json) $(fx_calls "$TK")" "3 1" "a --cached pick (hooks) never calls: the room stays unknown and nothing is picked"
check "$(tok_field "['skipped'][0][1][:18]")" "Fable room unknown" "…naming the unknown room"
check "$(AK limits seat-tok --room fable) $(fx_calls "$TK")" "0 2" "limits --room fable reads it by one call"
has "$T/out" "fable: yes (probed " "…and shows it"
# refused for the model: the plan lacks Fable, lasting, so a ship pinned there moves
cat > "$TK/stub-fable-call" <<'EOF'
{"type":"system","subtype":"init"}
{"type":"assistant","error":"model_not_found","message":{"model":"<synthetic>","content":[{"type":"text","text":"There's an issue with the selected model (fable). It may not exist or you may not have access to it."}]}}
{"type":"result","subtype":"success","is_error":true,"api_error_status":404,"result":"There's an issue with the selected model (fable)."}
EOF
fx_reset; : > "$P1/stub-fable"
check "$(AK pick --room fable --json) $(tok_field "['account']") $(fx_calls "$TK")" "0 main 1" "a Fable call refused for the model: the token row has no Fable on its plan, the next row with Fable runs it"
check "$(tok_fx "d['skipped'][0][0] + ' ' + str(d['skipped'][0][1].startswith('no Fable on its plan (plan unknown; probed ') and 'model_not_found' in d['skipped'][0][1])")" \
  "seat-tok True" "…its skip names the plan and the probe's answer"
AK ships --pin ship-fx seat-tok > /dev/null
check "$(AK pick --room fable --ship ship-fx --json) $(tok_field "['account']") $(fx_calls "$TK")" "0 main 1" \
  "…lasting: a ship pinned to the token row moves (from the cached answer, no second call)"
AK ships --release ship-fx > /dev/null
# refused for limits: the room is full until the refusal's reset, and a ship pinned there waits
cat > "$TK/stub-fable-call" <<EOF
{"type":"system","subtype":"init"}
{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":$SAT,"rateLimitType":"seven_day_fable","unifiedWindows":{"seven_day":{"utilization":0.6,"resetsAt":$SAT,"status":"allowed"}}}}
{"type":"assistant","error":"rate_limit","message":{"model":"<synthetic>","content":[{"type":"text","text":"limit reached"}]}}
{"type":"result","subtype":"success","is_error":true,"api_error_status":429,"result":"limit reached"}
EOF
fx_reset
check "$(AK pick --room fable --json) $(tok_field "['account']") $(fx_calls "$TK")" "0 main 1" "a Fable call refused for limits: the token row's room is full, the next row with Fable runs it"
check "$(tok_fx "d['skipped'][0][1][:18]")" "Fable's week 100% " "…read as Fable's week 100 %, which dispatch reads as a refusal its reset lifts"
check "$(AK limits seat-tok --json) $(tok_field "[0]['limits']['fable_week_resets']") $(tok_field "[0]['limits']['fable_probe']['why']")" \
  "0 $SAT rate-limited (seven_day_fable)" "…until the refusal's reset"
AK ships --pin ship-fx seat-tok > /dev/null
check "$(AK pick --room fable --ship ship-fx --json) $(fx_calls "$TK")" "3 1" "…not lasting: a ship pinned to the token row waits there"
AK ships --release ship-fx > /dev/null
# an answer of nothing classifiable (a sign-in failure): no room read, and no second call for FABLE_RETRY_S
cat > "$TK/stub-fable-call" <<'EOF'
{"type":"assistant","error":"authentication_failed","message":{"model":"<synthetic>","content":[]}}
{"type":"result","subtype":"success","is_error":true,"api_error_status":null,"result":"Failed to authenticate"}
EOF
fx_reset
check "$(AK pick --room fable --json) $(tok_field "['account']") $(fx_calls "$TK")" "0 main 1" "an unclassified Fable answer leaves the room unknown: the token row is skipped"
check "$(AK pick --room fable --json) $(tok_field "['account']") $(fx_calls "$TK")" "0 main 1" "…and is not called again within FABLE_RETRY_S"
# a plain pick and a row with limits[] never call
fx_reset; rm -f "$TK/stub-fable-call"
check "$(AK pick --json) $(tok_field "['account']") $(fx_calls "$TK")" "0 seat-tok 0" "a pick with no --room never makes a Fable call"
cat > "$T/fx-unit.py" <<'PY'
import importlib.machinery, importlib.util, json, sys
from pathlib import Path
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
home = Path(sys.argv[2]); a = {"provider": "claude", "home": home, "label": "x"}
m.uses_token_mode = lambda r: True; m.login_ids = lambda h: ("tAAA", None); m.via_orca = lambda r: False
calls = []
m.probe_fable = lambda r: calls.append(1) or None
lim = {"fable": None, "plan": None, "seven_day": 20}
def put(rec):
    m.write_json(m.fable_probe_path(a), dict({"account": "tAAA"}, **rec))
put({"at": 1000.0, "status": "allowed", "why": "allowed"})
r1 = m.fable_room(a, lim, cached=True, t=1000.0 + m.FABLE_PROBE_S - 1)["fable"]
r2 = m.fable_room(a, lim, cached=True, t=1000.0 + m.FABLE_PROBE_S)["fable"]          # past the hour: none
put({"at": 1000.0, "status": "full", "resets": 1500.0, "why": "rate-limited"})
r3 = m.fable_room(a, lim, cached=True, t=1400.0)["fable_week"]
r4 = m.fable_room(a, lim, cached=True, t=1500.0)["fable"]                             # its reset passed: none
put({"at": 1000.0, "status": "allowed", "why": "allowed", "account": "tBBB"})
r5 = m.fable_room(a, lim, cached=True, t=1000.0)["fable"]                            # another seat's answer: none
r6 = m.fable_room(dict(a, provider="codex"), lim, cached=False, t=1000.0) is lim      # never a non-Claude row
m.uses_token_mode = lambda r: False
r7 = m.fable_room(a, lim, cached=False, t=1000.0) is lim                             # never a non-token row
m.uses_token_mode = lambda r: True
r8 = m.fable_room(a, {"fable": True, "fable_week": 10}, cached=False, t=1000.0)["fable_week"]   # limits[] read: as it is
print(r1, r2, r3, r4, r5, r6, r7, r8, len(calls))
c = m.classify_fable_call
print(c(""), c('{"type":"result","is_error":false,"modelUsage":{"claude-haiku-4-5":{}}}')[0],
      c('{"type":"result","is_error":true,"api_error_status":403}')[0],
      c('{"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":"2026-10-10T20:00:00+00:00"}}')[:2],
      c('{"type":"assistant","error":"authentication_failed","message":{"model":"<synthetic>"}}\n{"type":"result","is_error":true,"api_error_status":403}')[0],
      c('{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","resetsAt":5,"rateLimitType":"seven_day"}}\n{"type":"result","is_error":true,"api_error_status":429}'))
PY
check "$(python3 "$T/fx-unit.py" "$B/account" "$T/fx-home" 2>&1 | tr '\n' '|')" \
  "True None 100 None None True True 10 0|('unknown', None, 'no answer') unknown unknown ('full', 1791662400.0) unknown ('full', None, 'rate-limited')|" \
  "fable_room: an answer stands its hour, a full one until its reset, another seat's never; no call on --cached, a non-Claude, a non-token or a limits[] reading; classify: nothing, a non-Fable model, a bare 403, a rejected event, a 403 sign-in failure (unknown, never no Fable), a 429 after an allowed event (no reset borrowed from it)"
rm -f "$TK/fable-probe.json" "$P1/fable-probe.json" "$P1/stub-fable-call" "$TK/stub-fable-call" "$T/fx-unit.py"
rm -rf "$T/fx-home"; rm -f "$P1/stub-fable"; [ "$p1_fable_was" = 1 ] && : > "$P1/stub-fable"
unset -f fx_reset fx_calls

# Lend bar 0 on regatta + 30% hard week ceiling on a repo of the owner tenant (the brief's Done criteria)
cat > "$T/tok-budgets.json" <<'EOF'
{"seat-tok": {"week_lend_hard_max": 0, "week_soft_max": 30, "week_hard_max": 30, "week_finish_hard_max": 30}}
EOF
cat > "$T/tok-tenants.json" <<'EOF'
{"owner": {"repos": ["owned-app", "privy"], "logins": ["seat-tok", "main"]}}
EOF
cp "$T/tok-tenants.json" "$T/.tok-tenants.json.last"
check "$(ACCOUNT_BUDGETS="$T/tok-budgets.json" TENANTS_FILE="$T/tok-tenants.json" AK limits --repo regatta --json) $(tok_fx "[(x['label'], x['eligible'], '0%' in (x['why'] or '')) for x in d if x['label']=='seat-tok']")" \
  "0 [('seat-tok', False, True)]" "account limits --repo regatta refuses seat-tok on lend bar 0"
check "$(ACCOUNT_BUDGETS="$T/tok-budgets.json" TENANTS_FILE="$T/tok-tenants.json" AK limits --repo owned-app --json) $(tok_fx "[(x['label'], x['eligible']) for x in d if x['label']=='seat-tok']")" \
  "0 [('seat-tok', True)]" "a repo of the owner tenant is eligible on seat-tok at 22% week (< 30%)"
cat > "$TK/stub-haiku-rl" <<'EOF'
{"type":"rate_limit_event","rate_limit_info":{"status":"allowed","unifiedWindows":{"five_hour":{"utilization":0.10,"resetsAt":"2026-10-07T22:00:00+00:00"},"seven_day":{"utilization":0.30,"resetsAt":"2026-10-10T20:00:00+00:00"}}}}
EOF
rm -f "$TK/usage-probe.json"
check "$(ACCOUNT_BUDGETS="$T/tok-budgets.json" TENANTS_FILE="$T/tok-tenants.json" AK pick --repo owned-app --json) $(tok_field "['account']")" \
  "0 main" "at 30% of its week, seat-tok is refused for the owner tenant's repo (30% hard week ceiling) and pick moves to main"
has "$T/out" "week 30% ≥ 30%" "…naming the 30% week ceiling refusal"
# via: orca token-backed Claude login: per-host dir resolution (Orca profile on Macs, walk home on nodes),
# never account add on Orca profiles, --check/--dry-run dir or no-home reporting, and OAuth fallback before delivery
ORCA_LOC="$T/orca-loc"; ORCA_PEER="$T/peer-mac/.claude-orca-prof"
mkdir -p "$ORCA_LOC" "$ORCA_PEER" "$T/peer-mac/.claude" "$T/peer-two/.claude" "$T/peer-two/.config/regatta" \
  "$T/node-nowalk/.config/regatta/wharf-runs/node" "$T/node-nowalk/.config/regatta/lighthouse"
python3 -c 'import json,sys; json.dump({"TOK1": sys.argv[1], "TOK1_MINTED": "2026-09-07T19:00:00Z"}, open(sys.argv[2], "w"))' "$TOKVAL" "$HOME/projects/privy/_secrets/claude.json"
printf '{"seat-orca": {"home": "%s", "orca_id": "oid-loc"}}\n' "$ORCA_LOC" > "$T/orca-loc-map.json"
printf '{"seat-orca": {"home": "%s", "orca_id": "oid-peer"}}\n' "$ORCA_PEER" > "$T/peer-mac/.claude/account-orca.json"
printf '{}\n' > "$T/peer-two/.claude/account-orca.json"
printf '{"accounts": [{"label": "seat-orca", "provider": "claude", "home": "~/.claude-orca-node"}]}\n' > "$T/node-fenced/.config/regatta/lighthouse/.accounts.json.node"
ln -sf "$T/accounts.orca-tok.json" "$T/node-fenced/.config/regatta/lighthouse/accounts.json"
printf '{"accounts": []}\n' > "$T/node-nowalk/.config/regatta/lighthouse/accounts.json"
printf 'seat-orca\n' > "$T/node-fenced/.config/regatta/wharf-runs/node/logins"
printf 'seat-orca\n' > "$T/node-nowalk/.config/regatta/wharf-runs/node/logins"
cat > "$T/accounts.orca-tok.json" <<'EOF'
{"accounts": [
  {"label": "seat-orca", "provider": "claude", "via": "orca", "token_secret": "s.json",
   "rules": {"week_max": 70, "window_max": 50}},
  {"label": "main", "provider": "claude", "home": "~/.claude", "primary": true,
   "rules": {"week_max": 95, "window_max": 80}}],
 "capabilities": {}}
EOF
sed 's/"s.json"/"claude.json:TOK1"/' "$T/accounts.orca-tok.json" > "$T/accounts.orca-tok2.json" && mv "$T/accounts.orca-tok2.json" "$T/accounts.orca-tok.json"
mkdir -p "$(cfg_own wharf-runs/nodes/box-a)" "$(cfg_own wharf-runs/nodes/box-b)" "$(cfg_own wharf-runs/nodes/box-c)"
printf 'peerbox:peerbox-ssh\npeertwo:peertwo-ssh\n' > "$(cfg_own wharf-runs/ssh)"
echo "agent@box-a-ssh" > "$(cfg_own wharf-runs/nodes/box-a/ssh)"
printf 'seat-orca\n' > "$(cfg_own wharf-runs/nodes/box-a/logins)"
echo "agent@box-b-ssh" > "$(cfg_own wharf-runs/nodes/box-b/ssh)"
printf 'main\n' > "$(cfg_own wharf-runs/nodes/box-b/logins)"
echo "agent@box-c-ssh" > "$(cfg_own wharf-runs/nodes/box-c/ssh)"
printf 'seat-orca\n' > "$(cfg_own wharf-runs/nodes/box-c/logins)"
cat > "$T/orca-tok-ssh" <<'EOF'
#!/bin/sh
echo "ssh $*" >> "$T_TOK_SSH_CALLS"
host="$1"; shift
case "$host" in
  peerbox-ssh) H="$T_TOK_PEER" ;;
  peertwo-ssh) H="$T_TOK_PEER2" ;;
  agent@box-a-ssh) H="$T_TOK_NODE_A" ;;
  agent@box-c-ssh) H="$T_TOK_NODE_C" ;;
  *) exit 99 ;;
esac
HOME="$H" REGATTA_CONFIG="$H/.config/regatta" exec sh -c "$*"
EOF
chmod +x "$T/orca-tok-ssh"
OAT() { ACCOUNTS_FILE="$T/accounts.orca-tok.json" ACCOUNT_ORCA_FILE="$T/orca-loc-map.json" ACCOUNT_NOW=$WED ACCOUNT_HOST=laptop \
  T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_PEER2="$T/peer-two" T_TOK_NODE_A="$T/node-fenced" T_TOK_NODE_C="$T/node-nowalk" \
  ACCOUNT_SSH="$T/orca-tok-ssh" python3 "$B/account-tokens" "$@" > "$T/out" 2>&1; echo $?; }
OAK() { ACCOUNTS_FILE="$T/accounts.orca-tok.json" ACCOUNT_ORCA_FILE="$T/orca-loc-map.json" ACCOUNT_NOW=$WED ACCOUNT_HOST=laptop \
  python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
# OAuth fallback before delivery: Orca profile dir has its own OAuth sign-in, no .oauth-token yet
echo '{"oauthAccount": {"accountUuid": "u-orca-1001", "emailAddress": "g@example.com"}}' > "$ORCA_LOC/.claude.json"
echo '{"claudeAiOauth": {"accessToken": "oa", "refreshToken": "or"}}' > "$ORCA_LOC/.credentials.json"
echo "g@example.com" > "$ORCA_LOC/stub-login"
tok_use "$ORCA_LOC" "10 10"
echo '{"logins": {"seat-orca": {"email": "g@example.com", "macs": ["laptop"]}, "main": {"email": "m@example.com", "macs": ["laptop"]}}}' > "$T/orca-tok-logins.json"
check "$(ACCOUNT_LOGINS="$T/orca-tok-logins.json" OAK pick --json) $(tok_field "['account']") $(tok_fx "'token_file' in d or 'token_login' in d")" \
  "0 seat-orca False" "before token delivery, pick chooses via: orca token row on its dir's own OAuth sign-in without token_file"
check "$(ACCOUNT_LOGINS="$T/orca-tok-logins.json" OAK env seat-orca) $(grep -c 'CLAUDE_CODE_OAUTH_TOKEN' "$T/out")" "0 0" \
  "…account env sets CLAUDE_CONFIG_DIR alone while running on OAuth fallback"
check "$(PATH="$T/tokbin:$PATH" ACCOUNT_LOGINS="$T/orca-tok-logins.json" OAK run seat-orca -p hi) $(cat "$T/out")" \
  "0 dir=[$ORCA_LOC] len=[0] match=[no] args=[-p hi]" "…account run starts on the Orca dir's own OAuth sign-in"
check "$(ACCOUNT_LOGINS="$T/orca-tok-logins.json" OAK check)" 1 "…while account check still flags .oauth-token delivery as owed"
has "$T/out" "OAuth fallback active (.oauth-token owed)" "…naming the OAuth fallback and owed token"
# If the Orca dir's OAuth sign-in belongs to another account than logins.json expects, fallback still refuses
echo '{"oauthAccount": {"accountUuid": "u-wrong-9999", "emailAddress": "other@example.com"}}' > "$ORCA_LOC/.claude.json"
check "$(ACCOUNT_LOGINS="$T/orca-tok-logins.json" OAK pick --json) $(tok_field "['account']")" "0 main" \
  "OAuth fallback still enforces the login guard and refuses another account's OAuth sign-in"
echo '{"oauthAccount": {"accountUuid": "u-orca-1001", "emailAddress": "g@example.com"}}' > "$ORCA_LOC/.claude.json"
# With no logins entry for the row, the fallback still refuses a sign-in whose e-mail is not the row's own: a home
# switched from one account's OAuth sign-in to another's token keeps the old oauthAccount (the via-orca token review)
sed 's/"via": "orca", "token_secret"/"via": "orca", "email": "g@example.com", "token_secret"/' "$T/accounts.orca-tok.json" > "$T/accounts.orca-tok-em.json"
echo '{"logins": {"main": {"email": "m@example.com", "macs": ["laptop"]}}}' > "$T/orca-tok-logins-main.json"
OAKE() { ACCOUNTS_FILE="$T/accounts.orca-tok-em.json" ACCOUNT_LOGINS="$T/orca-tok-logins-main.json" ACCOUNT_ORCA_FILE="$T/orca-loc-map.json" \
  ACCOUNT_NOW=$WED ACCOUNT_HOST=laptop python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
echo '{"oauthAccount": {"accountUuid": "u-wrong-9999", "emailAddress": "other@example.com"}}' > "$ORCA_LOC/.claude.json"
check "$(OAKE pick --json) $(tok_field "['account']")" "0 main" \
  "OAuth fallback refuses another account's sign-in by the row's own e-mail when the logins file has no entry"
check "$(CLAUDE_CONFIG_DIR="$ORCA_LOC" OAKE env --panel)" 4 "env --panel on another account's leftover sign-in, the token owed: exit 4, the panel stopped"
has "$T/out" "deliver its token" "…naming the deliver line"
GUP="$(printf '%s' 'g@example.com' | tr g G)"   # built, not written: the publish gate reads a capitalised fixture address
printf '{"oauthAccount": {"accountUuid": "u-orca-1001", "emailAddress": "%s"}}\n' "$GUP" > "$ORCA_LOC/.claude.json"
check "$(OAKE pick --json) $(tok_field "['account']")" "0 seat-orca" \
  "…and keeps the row's own sign-in, e-mail compared case-blind"
check "$(CLAUDE_CONFIG_DIR="$ORCA_LOC" OAKE env --panel; grep -c CLAUDE_CODE_OAUTH_TOKEN= "$T/out")" "0
0" "env --panel on the row's own sign-in, the token owed: the OAuth fallback, its dir and no token line"
has "$T/out" "CLAUDE_CONFIG_DIR=$ORCA_LOC" "…its dir"
# A row with no e-mail on record anywhere never falls back: its own sign-in is unproven (main refused it too)
echo '{"oauthAccount": {"accountUuid": "u-orca-1001", "emailAddress": "g@example.com"}}' > "$ORCA_LOC/.claude.json"
check "$(ACCOUNTS_FILE="$T/accounts.orca-tok.json" ACCOUNT_LOGINS="$T/orca-tok-logins-main.json" ACCOUNT_ORCA_FILE="$T/orca-loc-map.json" \
  ACCOUNT_NOW=$WED ACCOUNT_HOST=laptop python3 "$B/account" pick --json > "$T/out" 2>&1; echo $?) $(tok_field "['account']")" "0 main" \
  "OAuth fallback refuses a token row with no e-mail on record, its home's sign-in unproven"
# doctor never records a token row's e-mail from its home's sign-in, which the fallback would then match against itself
echo '{"logins": {"seat-orca": {"macs": ["laptop"]}, "main": {"email": "m@example.com", "macs": ["laptop"]}}}' > "$T/orca-tok-logins-bare.json"
OAKE_D() { ACCOUNTS_FILE="$T/accounts.orca-tok-em.json" ACCOUNT_LOGINS="$T/orca-tok-logins-bare.json" ACCOUNT_ORCA_FILE="$T/orca-loc-map.json" \
  ACCOUNT_NOW=$WED ACCOUNT_HOST=laptop python3 "$B/account" "$@" > "$T/out" 2>&1; echo $?; }
OAKE_D doctor --local > /dev/null
has "$T/out" "g@example.com: a token login's e-mail is the owner's to record" "doctor names a falling-back token row's e-mail without recording it"
check "$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['logins']['seat-orca'].get('email'))" "$T/orca-tok-logins-bare.json")" "None" \
  "…and the logins file stays without it"
# the fallback's expected e-mail is read as the login guard reads the logins file, never through _logins_for_row
cat > "$T/fb-src.py" <<'PY'
import importlib.machinery, importlib.util, sys
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
m.guard_logins = lambda: {"seat": {"email": "g@example.com"}}
m._logins_for_row = lambda: ({"seat": {"email": "other@example.com"}}, None)
print(m._fallback_email({"label": "seat"}), m._fallback_email({"label": "seat", "email": " m@example.com "}),
      m._fallback_email({"label": "seat", "email": "  "}), m._fallback_email({"label": "nobody"}))
PY
check "$(ACCOUNTS_FILE="$T/accounts.orca-tok.json" python3 "$T/fb-src.py" "$B/account")" "g@example.com m@example.com g@example.com None" \
  "the fallback's e-mail: the row's own, else the guard's read of the logins file; a blank row e-mail reads as none"
# While the token row runs on its OAuth fallback, allowed names its VS Code profile as for any login: the profile's
# wrapper reads the token once delivered, and the dir's own sign-in serves until then (vscode-token-profiles)
mkdir -p "$HOME/projects/orca-ten-app"
git init -q "$HOME/projects/orca-ten-app" && git -C "$HOME/projects/orca-ten-app" commit -q --allow-empty -m init
echo '{"acme": {"repos": ["orca-ten-app"], "logins": ["seat-orca"]}, "owner": {"repos": ["privy"], "logins": ["main"]}}' > "$T/orca-ten.json"
cp "$T/orca-ten.json" "$T/.orca-ten.json.last"
check "$(ACCOUNT_LOGINS="$T/orca-tok-logins.json" TENANTS_FILE="$T/orca-ten.json" OAK allowed "$HOME/projects/orca-ten-app")" 1 \
  "during OAuth fallback the token-only tenant repo is off main"
has "$T/out" "open it in VS Code profile seat-orca, or \`$B/account run seat-orca\` in a Terminal" \
  "…naming its VS Code profile and account run, as for any login"
# During OAuth fallback, _probe_logged_out reports a claude auth status no-answer and prescribes token delivery, never setup-token
touch "$ORCA_LOC/logged-out.json"
cat > "$T/tok-fb-lo.py" <<'PY'
import importlib.machinery, importlib.util, sys
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
reg = m.load_registry()
r = [x for x in reg["accounts"] if x["label"] == "seat-orca"][0]
m.auth_status = lambda a: None
ok, why, _ = m._probe_logged_out(r)
print(ok, "`claude auth status` gave no answer" in why, "deliver its token:" in why, "setup-token" in why)
PY
check "$(ACCOUNTS_FILE="$T/accounts.orca-tok.json" ACCOUNT_ORCA_FILE="$T/orca-loc-map.json" ACCOUNT_LOGINS="$T/orca-tok-logins.json" python3 "$T/tok-fb-lo.py" "$B/account")" \
  "False True True False" "_probe_logged_out during OAuth fallback reports claude auth status no-answer and prescribes token delivery, never setup-token"
rm -f "$ORCA_LOC/logged-out.json" "$T/tok-fb-lo.py"
# A fenced node whose walk lacks a home for the via: orca label is reported as owed, never guessed
: > "$T/tok-ssh.calls"
check "$(OAT --dry-run --label seat-orca)" 1 "a fenced node whose walk has no home for seat-orca fails dry-run rather than guessing a dir"
has "$T/out" "seat-orca@box-c: owed" "…box-c marked owed"
has "$T/out" "has no home for seat-orca" "…naming why box-c has no dir"
has "$T/out" "claude auth login" "…missing-walk hint tells a fresh node dir to run claude auth login first"
has "$T/out" "yard-node up --node <node> --label <dir>=seat-orca" "…and prescribes labelled yard-node up"
rm_own "$(cfg_own wharf-runs/nodes/box-c)"
# Dry-run across local Orca dir, peer Mac with Orca dir, peer Mac without Orca login, fenced node with walk home, unfenced node
: > "$T/tok-ssh.calls"
check "$(OAT --dry-run --label seat-orca)" 0 "account-tokens --dry-run --label seat-orca succeeds across fleet"
has "$T/out" "seat-orca@laptop: would-deliver — $ORCA_LOC/.oauth-token" "…dry-run names this Mac's Orca profile dir"
has "$T/out" "seat-orca@peerbox: would-deliver — via ssh peerbox-ssh → ~/.claude-orca-prof/.oauth-token" "…dry-run names peer Mac's own Orca profile dir"
has "$T/out" "seat-orca@peertwo: skipped — its login is not in Orca here" "…dry-run explains why peer Mac without Orca login has no dir"
has "$T/out" "seat-orca@box-a: would-deliver — via ssh agent@box-a-ssh → ~/.claude-orca-node/.oauth-token" "…dry-run names fenced node's walk home"
has "$T/out" "the node's walk has no token row seat-orca" "…walk_note follows .accounts.json.node symlink fallback and ignores Mac via: orca row"
has "$T/out" "seat-orca@box-b: skipped — not in wharf-runs/nodes/box-b/logins" "…dry-run explains why unfenced node is skipped"
hasnt "$T/tok-ssh.calls" "$TOKVAL" "…dry-run never sends secret bytes over ssh"
hasnt "$T/out" "$TOKVAL" "…nor prints the secret"
check "$(if test -e "$ORCA_LOC/.oauth-token" || test -e "$ORCA_PEER/.oauth-token" || test -e "$T/node-fenced/.claude-orca-node/.oauth-token"; then echo 0; else echo 1; fi)" 1 \
  "…dry-run writes nothing anywhere"
# --check before delivery names each host's dir or why it has none
check "$(OAT --check --label seat-orca)" 1 "account-tokens --check --label seat-orca before delivery: exit 1"
has "$T/out" "seat-orca@laptop: owed — $ORCA_LOC/.oauth-token missing" "…check names this Mac's missing file"
has "$T/out" "seat-orca@peerbox: owed — ~/.claude-orca-prof/.oauth-token missing" "…check names peer Mac's missing file"
has "$T/out" "seat-orca@peertwo: skipped — its login is not in Orca here" "…check explains peer Mac with no Orca login"
has "$T/out" "seat-orca@box-a: owed — ~/.claude-orca-node/.oauth-token missing" "…check names fenced node's missing file"
has "$T/out" "the node's walk has no token row seat-orca" "…check preserves walk_note when remote status is owed"
check "$(OAT --check --json --label seat-orca) $(python3 -c "import json; d = json.load(open('$T/out'))['results']; b = [x for x in d if x['host']=='box-a'][0]; print(b.get('home'), 'no token row seat-orca' in b.get('why',''))")" \
  "1 ~/.claude-orca-node True" "…check --json keeps remote home and walk_note when remote ok is false"
# Explicit --host with --label on a peer Mac without the Orca login or an unfenced node fails, while unscoped --local / --host skips
check "$(OAT --check --label seat-orca --host peertwo)" 1 "--host peertwo with --label fails when seat-orca is not in Orca there"
has "$T/out" "seat-orca@peertwo: fail — its login is not in Orca here" "…marked fail under explicit --label --host"
check "$(OAT --check --label seat-orca --host box-b)" 1 "--host box-b with --label fails when seat-orca is not in box-b's fence"
has "$T/out" "seat-orca@box-b: fail — seat-orca is not in wharf-runs/nodes/box-b/logins" "…marked fail on unfenced node under explicit --label --host"
printf '{}\n' > "$T/orca-empty-map.json"
mkdir -p "$T/peer-two/.claude-acct-tok"
printf '%s\n' "$TOKVAL" > "$T/peer-two/.claude-acct-tok/.oauth-token"; chmod 600 "$T/peer-two/.claude-acct-tok/.oauth-token"
python3 -c 'import os,sys; t = int(sys.argv[2]); os.utime(sys.argv[1], (t,t))' "$T/peer-two/.claude-acct-tok/.oauth-token" "$MINT_EP"
echo '{"hasCompletedOnboarding": true, "claudeInChromeDefaultEnabled": false, "lastOnboardingVersion": "2.1.0", "numStartups": 1}' > "$T/peer-two/.claude-acct-tok/.claude.json"
python3 - "$T/accounts.orca-tok.json" "$T/accounts.orca-mix.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
d["accounts"].insert(0, {"label": "seat-tok", "provider": "claude", "home": "~/.claude-acct-tok", "token_secret": d["accounts"][0]["token_secret"]})
json.dump(d, open(sys.argv[2], "w"))
PY
OMIX() { ACCOUNTS_FILE="$T/accounts.orca-mix.json" ACCOUNT_ORCA_FILE="$T/orca-empty-map.json" ACCOUNT_NOW=$WED ACCOUNT_HOST=laptop \
  T_TOK_SSH_CALLS="$T/tok-ssh.calls" T_TOK_PEER="$T/peer-mac" T_TOK_PEER2="$T/peer-two" T_TOK_NODE_A="$T/node-fenced" T_TOK_NODE_C="$T/node-nowalk" \
  ACCOUNT_SSH="$T/orca-tok-ssh" python3 "$B/account-tokens" "$@" > "$T/out" 2>&1; echo $?; }
check "$(OMIX --check --local)" 0 "unscoped --check --local succeeds when a via: orca row is absent from Orca on this Mac"
has "$T/out" "seat-orca@laptop: skipped — its login is not in Orca here" "…unscoped --check --local marks absent via: orca row skipped"
check "$(OMIX --dry-run --local)" 0 "unscoped --dry-run --local succeeds when a via: orca row is absent from Orca on this Mac"
has "$T/out" "seat-orca@laptop: skipped — its login is not in Orca here" "…unscoped --dry-run --local marks absent via: orca row skipped"
check "$(OMIX --check --host peertwo)" 0 "unscoped --check --host peertwo succeeds when via: orca row is absent on peertwo"
has "$T/out" "seat-tok@peertwo: ok" "…wired fixed-home row checked ok on peertwo"
has "$T/out" "seat-orca@peertwo: skipped — its login is not in Orca here" "…absent via: orca row skipped on peertwo"
check "$(OMIX --dry-run --host peertwo)" 0 "unscoped --dry-run --host peertwo succeeds when via: orca row is absent on peertwo"
check "$(OMIX --check --host box-b)" 0 "unscoped --check --host box-b skips rows not in box-b's fence"
unset -f OMIX
rm_own "$T/peer-two/.claude-acct-tok"
rm -f "$T/orca-empty-map.json" "$T/accounts.orca-mix.json"
# Missing Orca profile dir on disk refuses delivery and never mkdirs an unwired profile
printf '{"seat-orca": {"home": "%s", "orca_id": "oid-gone"}}\n' "$T/orca-gone" > "$T/orca-gone-map.json"
check "$(ACCOUNT_ORCA_FILE="$T/orca-gone-map.json" ACCOUNTS_FILE="$T/accounts.orca-tok.json" ACCOUNT_NOW=$WED python3 "$B/account-tokens" --local --label seat-orca > "$T/out" 2>&1; echo $?)" 1 \
  "a missing Orca profile dir refuses delivery"
check "$(if test -e "$T/orca-gone"; then echo 0; else echo 1; fi)" 1 "…and never mkdirs the missing Orca profile dir"
has "$T/out" "Orca profile dir" "…naming the missing Orca profile dir"
# Deliver across fleet: writes .oauth-token to each host's resolved dir and NEVER runs account add on Orca profiles
rm -f "$T/node-fenced/linked-flag"
check "$(OAT --label seat-orca)" 0 "account-tokens delivers via: orca token across fleet"
check "$(cat "$ORCA_LOC/.oauth-token") $(cat "$ORCA_PEER/.oauth-token") $(cat "$T/node-fenced/.claude-orca-node/.oauth-token")" \
  "$TOKVAL $TOKVAL $TOKVAL" "…this Mac's Orca profile, peer Mac's Orca profile, and fenced node's walk home all received .oauth-token"
check "$(if test -L "$ORCA_LOC/skills" || test -L "$ORCA_PEER/skills"; then echo added; else echo untouched; fi)" "untouched" \
  "…never ran account add on this Mac's or peer Mac's Orca profile"
check "$(if test -f "$T/node-fenced/linked-flag"; then echo 0; else echo 1; fi)" 0 "…while node still ran link-logins"
check "$(OAT --check --label seat-orca)" 0 "account-tokens --check --label seat-orca after delivery: exit 0"
has "$T/out" "seat-orca@laptop: ok — $ORCA_LOC/.oauth-token (mode 0600" "…check names this Mac's delivered file"
has "$T/out" "seat-orca@peerbox: ok — ~/.claude-orca-prof/.oauth-token (mode 0600" "…check names peer Mac's delivered file"
has "$T/out" "seat-orca@box-a: ok — ~/.claude-orca-node/.oauth-token (mode 0600" "…check names fenced node's delivered file"
check "$(OAT --dry-run --label seat-orca)" 0 "dry-run after delivery reports ok on every delivered host"
hasnt "$T/out" "would-deliver" "…nothing left owed"
# --vault-check: verifies vault readiness without SSH or writes; allowed unattended; node walk home overrides fixed row home
check "$(OAT --vault-check --label seat-orca --host box-a --json)" 0 "--vault-check succeeds for deliverable token on node"
has "$T/out" '"status": "ok"' "…vault-check reports ok status"
hasnt "$T/out" "$TOKVAL" "…vault-check never prints the token"
check "$(CLAUDE_UNATTENDED=1 OAT --vault-check --label seat-orca --host box-a --json)" 0 "…vault-check allowed under CLAUDE_UNATTENDED=1"
cp "$T/accounts.orca-tok.json" "$T/accounts.orca-tok.json.vcbak"
cp "$T/node-fenced/.config/regatta/lighthouse/.accounts.json.node" "$T/node-fenced/.config/regatta/lighthouse/.accounts.json.node.vcbak"
python3 - "$T/accounts.orca-tok.json" "$T/node-fenced/.config/regatta/lighthouse/.accounts.json.node" <<'PY'
import json, sys
p_acc, p_node = sys.argv[1], sys.argv[2]
d = json.load(open(p_acc))
tok_sec = next(x["token_secret"] for x in d["accounts"] if x["label"] == "seat-orca")
d["accounts"].extend([
    {"label": "vc-miss", "provider": "claude", "home": "~/.claude-vcmiss", "token_secret": "NOTOK", "enabled": True},
    {"label": "vc-park", "provider": "claude", "home": "~/.claude-vcpark", "token_secret": tok_sec, "enabled": False},
    {"label": "vc-skip", "provider": "claude", "home": "~/.claude-vcskip", "token_secret": tok_sec, "enabled": True, "token_skip_hosts": ["box-a"]},
    {"label": "vc-nodealias", "provider": "claude", "home": "~/.claude-vcalias", "token_secret": tok_sec, "enabled": True, "token_skip_hosts": ["box-a", "laptop"]},
    {"label": "vc-walk", "provider": "claude", "home": "~/.claude-vc-mac", "token_secret": tok_sec, "enabled": True},
    {"label": "vc-fence", "provider": "claude", "home": "~/.claude-vcfence", "token_secret": tok_sec, "enabled": True},
])
json.dump(d, open(p_acc, "w"))
nw = json.load(open(p_node))
nw["accounts"].append({"label": "vc-walk", "provider": "claude", "home": "~/.claude-vc-node"})
json.dump(nw, open(p_node, "w"))
PY
check "$(OAT --vault-check --label seat-orca --host nonexistent --json)" 1 "--vault-check refuses unknown --host"
has "$T/out" "unknown --host" "…vault-check reports unknown --host error"
check "$(OAT --vault-check --label seat-orca --host "   " --json)" 1 "--vault-check refuses whitespace-only --host"
check "$(OAT --vault-check --label vc-miss --host box-a --json)" 1 "--vault-check refuses missing vault secret"
has "$T/out" "NOTOK" "…vault-check names missing secret"
check "$(OAT --vault-check --label vc-park --host box-a --json)" 1 "--vault-check refuses disabled row"
has "$T/out" "parked" "…vault-check names parked row"
check "$(OAT --vault-check --label vc-skip --host box-a --json)" 1 "--vault-check refuses host listed in token_skip_hosts"
has "$T/out" "token_skip_hosts" "…vault-check names token_skip_hosts"
# a label off the node folder's logins file: deliver refuses it before any ssh, so --vault-check must too, or yard-node
# up writes an owed-token row and prints a deliver line that then fails (the landing review, 2026-12-20)
check "$(OAT --vault-check --label vc-fence --host box-a --json)" 1 "--vault-check refuses a label off the node's logins fence"
has "$T/out" "vc-fence is not in wharf-runs/nodes/box-a/logins" "…naming deliver's own fence reason"
check "$(OAT --dry-run --label vc-fence --host box-a --json)" 1 "…the same label deliver's dry run refuses alike"
echo custombox > "$(cfg_own wharf-runs/nodes/box-a/name)"
check "$(OAT --vault-check --label vc-nodealias --host custombox --json)" 1 "--vault-check resolves configured node name against token_skip_hosts"
has "$T/out" "token_skip_hosts" "…matched node folder in token_skip_hosts via custombox"
check "$(OAT --vault-check --label vc-nodealias --host agent@box-a-ssh --json)" 1 "--vault-check resolves node ssh alias against token_skip_hosts"
has "$T/out" "token_skip_hosts" "…matched node folder in token_skip_hosts via ssh alias"
check "$(OAT --vault-check --label vc-nodealias --local --json)" 1 "--vault-check --local evaluates local_names against token_skip_hosts"
has "$T/out" "token_skip_hosts" "…matched local host in token_skip_hosts"
rm -f "$(cfg_own wharf-runs/nodes/box-a/name)"
cp "$(cfg_own wharf-runs/nodes/box-a/logins)" "$T/boxa-logins.vcbak"
cp "$T/node-fenced/.config/regatta/wharf-runs/node/logins" "$T/nodefenced-logins.vcbak"
printf 'vc-walk\n' >> "$(cfg_own wharf-runs/nodes/box-a/logins)"
printf 'vc-walk\n' >> "$T/node-fenced/.config/regatta/wharf-runs/node/logins"
mkdir -p "$T/node-fenced/.claude-vc-node"
check "$(OAT --label vc-walk --host box-a)" 0 "deliver uses node walk home over Mac fixed-home row"
check "$(cat "$T/node-fenced/.claude-vc-node/.oauth-token")" "$TOKVAL" "…delivered .oauth-token to node walk home"
mv "$T/boxa-logins.vcbak" "$(cfg_own wharf-runs/nodes/box-a/logins)"
mv "$T/nodefenced-logins.vcbak" "$T/node-fenced/.config/regatta/wharf-runs/node/logins"
mv "$T/accounts.orca-tok.json.vcbak" "$T/accounts.orca-tok.json"
mv "$T/node-fenced/.config/regatta/lighthouse/.accounts.json.node.vcbak" "$T/node-fenced/.config/regatta/lighthouse/.accounts.json.node"
rm -rf "$T/node-fenced/.claude-vc-node"
# After delivery, pick and core's token_login_env use the Orca profile's .oauth-token
rm -f "$ORCA_LOC/usage-probe.json"
check "$(ACCOUNT_LOGINS="$T/orca-tok-logins.json" OAK pick --json) $(tok_field "['account']") $(tok_field "['token_file']")" \
  "0 seat-orca $ORCA_LOC/.oauth-token" "after delivery, pick chooses seat-orca as a token login naming its Orca profile's .oauth-token"
check "$(ACCOUNTS_FILE="$T/accounts.orca-tok.json" ACCOUNT_ORCA_FILE="$T/orca-loc-map.json" CLAUDE_CONFIG_DIR="$ORCA_LOC" python3 -c "import sys; sys.path.insert(0, '$B/../../regatta/hooks'); import common; e = common.token_login_env(); print(e.get('CLAUDE_CODE_OAUTH_TOKEN') == '$TOKVAL')")" \
  "True" "core's token_login_env resolves a via: orca token row's Orca profile home for child claude calls"
# Token-only via: orca tenant: allowed names its VS Code profile; doctor demands `account vscode` for it, accepts a tie
# to a profile that starts its panel through the wrapper and refuses one that does not (vscode-token-profiles)
mkdir -p "$HOME/projects/orca-ten-app" "$T/vsc-orca/globalStorage" "$T/vsc-orca/profiles/po"
git init -q "$HOME/projects/orca-ten-app" && git -C "$HOME/projects/orca-ten-app" commit -q --allow-empty -m init
echo '{"acme": {"repos": ["orca-ten-app"], "logins": ["seat-orca"]}, "owner": {"repos": ["privy"], "logins": ["main"]}}' > "$T/orca-ten.json"
cp "$T/orca-ten.json" "$T/.orca-ten.json.last"
check "$(TENANTS_FILE="$T/orca-ten.json" OAK allowed "$HOME/projects/orca-ten-app")" 1 "token-only tenant repo is off main"
has "$T/out" "orca-ten-app is off main: it is acme's, which runs on seat-orca only" "…naming the token-only tenant's login"
has "$T/out" "open it in VS Code profile seat-orca, or \`$B/account run seat-orca\` in a Terminal" \
  "…naming the token login's VS Code profile and account run"
echo '{"userDataProfiles": [], "profileAssociations": {"workspaces": {}}}' > "$T/vsc-orca/globalStorage/storage.json"
cat > "$T/orca-ties.py" <<'PY'
import importlib.machinery, importlib.util, json, os, pathlib, sys
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
vsc, orca_loc, repo = sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4]).resolve().as_uri()
reg = m.load_registry()


def state(assoc, wrapped):
    """seat-orca's profile po (CLAUDE_CONFIG_DIR its dir; the wrapper when WRAPPED) and other-seat's px, ASSOC tied."""
    json.dump({"userDataProfiles": [{"location": "po", "name": "seat-orca"}, {"location": "px", "name": "other-seat"}],
               "profileAssociations": {"workspaces": assoc}}, open(vsc + "/globalStorage/storage.json", "w"))
    cfg = {"claudeCode.environmentVariables": [{"name": "CLAUDE_CONFIG_DIR", "value": orca_loc}]}
    if wrapped:   # "gone": a removed worktree's copy, which starts nothing
        cfg["claudeCode.claudeProcessWrapper"] = (os.path.join(os.path.dirname(sys.argv[1]), "vscode-claude")
                                                  if wrapped is True else "/gone/modules/lighthouse/bin/vscode-claude")
    json.dump(cfg, open(vsc + "/profiles/po/settings.json", "w"))


def ties(r):
    return [x for x in m.tenant_ties(r) if "orca-ten-app" in x[2]]


def one(t, level, *words):
    return len(t) == 1 and t[0][1] == level and all(w in t[0][2] + " " + (t[0][3] if len(t[0]) > 3 else "") for w in words)


t_none = ties(reg)                                  # no profile at all
state({}, False); t_bare = ties(reg)                # a profile on its dir, no wrapper: not the token login's
state({}, True); t_untied = ties(reg)               # the wrapped profile, the repo untied
state({repo: "po"}, True); t_tied = ties(reg)
state({repo: "po"}, False); t_tied_bare = ties(reg)
state({repo: "px"}, True); t_wrong = ties(reg)
state({repo: "po"}, "gone"); t_gone_w = ties(reg)
plain = {"label": "plain", "home": pathlib.Path(orca_loc)}   # a row no longer a token row, its profile keeping ours
pr_gone = m.profile_ready(plain, "po")
state({}, True); pr_ok = m.profile_ready(plain, "po")
# the tenant's one login a token row in the default dir: no profile can be its, a Terminal only (the fix round's review)
keep_default = m.is_default
m.is_default = lambda a: a.get("label") == "seat-orca"
state({}, False); t_term = ties(reg)
m.is_default = keep_default
# Mixed-login tenant (main, the default dir, and token login seat-orca)
ten_p = os.environ["TENANTS_FILE"]
ten_keep = open(ten_p).read()
try:
    # owner first: a label in two tenants' logins is the later one's, so main is acme's here
    mix_doc = {"owner": {"repos": ["privy"], "logins": ["main"]}, "acme": {"repos": ["orca-ten-app"], "logins": ["main", "seat-orca"]}}
    open(ten_p, "w").write(json.dumps(mix_doc))
    open(pathlib.Path(ten_p).with_name("." + pathlib.Path(ten_p).name + ".last"), "w").write(json.dumps(mix_doc))
    state({repo: "po"}, False); t_mix = ties(m.load_registry())
    state({repo: "po"}, True); t_mix_ok = ties(m.load_registry())
    # main with no dir on this Mac (no default profile then), the repo tied to seat-orca's bare profile
    reg_gone = m.load_registry()
    for a in reg_gone["accounts"]:
        if a["label"] == "main":
            a["home"] = pathlib.Path(orca_loc).parent / "no-dir-here"
    state({repo: "po"}, False); t_gone = ties(reg_gone)
finally:
    open(ten_p, "w").write(ten_keep)
    open(pathlib.Path(ten_p).with_name("." + pathlib.Path(ten_p).name + ".last"), "w").write(ten_keep)
# A token row on its OAuth fallback (no .oauth-token yet): the wrapped profile is still its, the dir's sign-in serving
tok_p = pathlib.Path(orca_loc) / ".oauth-token"
tok_bytes = tok_p.read_bytes()
tok_st = tok_p.stat()
try:
    tok_p.unlink()
    state({repo: "po"}, True); t_fb = ties(m.load_registry())
finally:
    tok_p.write_bytes(tok_bytes)
    os.chmod(tok_p, 0o600)
    os.utime(tok_p, (tok_st.st_atime, tok_st.st_mtime))
print(one(t_none, "fix", "no VS Code profile runs its panel on seat-orca's dir", "account vscode seat-orca"),
      one(t_bare, "fix", "account vscode seat-orca"),
      one(t_untied, "fix", "--profile seat-orca"),
      one(t_tied, "ok"),
      one(t_tied_bare, "fix", "account vscode seat-orca"),
      one(t_wrong, "fix", "which is refused acme's repos", "--profile seat-orca"),
      one(t_mix, "fix", "does not start its panel through vscode-claude here", "account vscode seat-orca"),
      one(t_mix_ok, "ok"),
      one(t_gone, "fix", "account vscode seat-orca"),
      one(t_fb, "ok"),
      one(t_gone_w, "fix", "account vscode seat-orca"),
      not pr_gone and pr_ok,
      one(t_term, "info", "runs in a Terminal only", "account run seat-orca") and "account vscode" not in t_term[0][3],
      m.use_line({"tenant": "acme", "logins": ["tk"], "term_only": ["tk"], "default": None}).startswith("use `"))
PY
mkdir -p "$T/vsc-orca/profiles/px"
check "$(ACCOUNTS_FILE="$T/accounts.orca-tok.json" ACCOUNT_ORCA_FILE="$T/orca-loc-map.json" TENANTS_FILE="$T/orca-ten.json" ACCOUNT_VSCODE_USER="$T/vsc-orca" python3 "$T/orca-ties.py" "$B/account" "$T/vsc-orca" "$ORCA_LOC" "$HOME/projects/orca-ten-app")" \
  "True True True True True True True True True True True True True True" "tenant_ties: a token login's profile is its once it starts the panel through the wrapper (untied, tied, bare, another login's, a mixed tenant with the default dir, its other login gone, its OAuth fallback, a gone worktree's wrapper, a non-token row's gone wrapper, a default-dir token row's tie a Terminal's; a default-dir token row's use line is a Terminal's)"
cp "$P1/settings.json" "$T/p1-settings.orca-keep" 2>/dev/null || true
for lk in projects sessions skills plugins agents rules; do
  mkdir -p "$P1/$lk"
  ln -sfn "$P1/$lk" "$ORCA_LOC/$lk"
done
ln -sfn "$P1/CLAUDE-work.md" "$ORCA_LOC/CLAUDE.md"
mkdir -p "$P1/skills-work"; ln -sfn "$P1/skills-work" "$ORCA_LOC/skills"   # an employer row's own folder
ln -sfn "$P1/skills/finish" "$P1/skills-work/finish"
printf '{"claudeMdExcludes": ["%s"], "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python3 \\"x/hooks/account_guard.py\\""}]}], "PermissionRequest": [{"matcher": "EnterWorktree|ExitWorktree", "hooks": [{"type": "command", "command": "python3 \\"x/hooks/worktree_allow.py\\""}]}]}}\n' "$P1/CLAUDE.md" > "$ORCA_LOC/settings.json"
python3 - "$P1/settings.json" <<'PY'
import json, os, sys
p = sys.argv[1]
d = json.load(open(p)) if os.path.exists(p) else {}
d.setdefault("hooks", {})["PermissionRequest"] = [{"matcher": "EnterWorktree|ExitWorktree",
    "hooks": [{"type": "command", "command": "python3 \"x/hooks/worktree_allow.py\""}]}]
json.dump(d, open(p, "w"))
PY
signed
CLAUDE_CONFIG_DIR="$ORCA_LOC" "$B/trust-projects" --no-external-imports > /dev/null 2>&1
CLAUDE_CONFIG_DIR="$P1" "$B/trust-projects" --no-external-imports > /dev/null 2>&1
touch "$ORCA_LOC/stub-fable" "$P1/stub-fable"; tok_use "$ORCA_LOC" "10 10"; tok_use "$P1" "10 10"
rm -f "$ORCA_LOC/usage-probe.json" "$P1/usage-probe.json"
echo '{"userDataProfiles": [], "profileAssociations": {"workspaces": {}}}' > "$T/vsc-orca/globalStorage/storage.json"
check "$(TENANTS_FILE="$T/orca-ten.json" ACCOUNT_LOGINS="$T/orca-tok-logins.json" ACCOUNT_VSCODE_USER="$T/vsc-orca" OAK doctor --local)" 1 \
  "account doctor --local fails on a token-only via: orca tenant without a VS Code profile"
has "$T/out" "account vscode seat-orca" "…demanding account vscode seat-orca, as for any login with a dir here"
python3 -c 'import json,pathlib,sys; v,r=sys.argv[1],pathlib.Path(sys.argv[2]).resolve().as_uri(); json.dump({"userDataProfiles":[{"location":"po","name":"seat-orca"}],"profileAssociations":{"workspaces":{r:"po"}}}, open(v+"/globalStorage/storage.json","w"))' "$T/vsc-orca" "$HOME/projects/orca-ten-app"
printf '{"claudeCode.environmentVariables": [{"name": "CLAUDE_CONFIG_DIR", "value": "%s"}], "claudeCode.claudeProcessWrapper": "%s"}\n' "$ORCA_LOC" "$B/vscode-claude" > "$T/vsc-orca/profiles/po/settings.json"
check "$(TENANTS_FILE="$T/orca-ten.json" ACCOUNT_LOGINS="$T/orca-tok-logins.json" ACCOUNT_VSCODE_USER="$T/vsc-orca" OAK doctor --local)" 0 \
  "account doctor --local passes the repo tied to seat-orca's profile that starts its panel through the wrapper"
printf '{"claudeCode.environmentVariables": [{"name": "CLAUDE_CONFIG_DIR", "value": "%s"}]}\n' "$ORCA_LOC" > "$T/vsc-orca/profiles/po/settings.json"
check "$(TENANTS_FILE="$T/orca-ten.json" ACCOUNT_LOGINS="$T/orca-tok-logins.json" ACCOUNT_VSCODE_USER="$T/vsc-orca" OAK doctor --local)" 1 \
  "account doctor --local fails when that profile has no wrapper (its panel would run on the dir's own sign-in)"
has "$T/out" "no VS Code profile runs its panel on seat-orca's dir" "…naming why the tie fails"
if [ -f "$T/p1-settings.orca-keep" ]; then mv "$T/p1-settings.orca-keep" "$P1/settings.json"; else rm -f "$P1/settings.json"; fi
rm -f "$P1/stub-fable" "$T/orca-ten.json" "$T/.orca-ten.json.last" "$T/orca-ties.py"
rm_own "$HOME/projects/orca-ten-app" "$T/vsc-orca"
# Symlinked token_secret home holding OAuth files is refused before reading through the symlink and never selected by pick
mkdir -p "$T/link-real"
echo '{"oauthAccount": {"accountUuid": "u-orca-1001", "emailAddress": "g@example.com"}}' > "$T/link-real/.claude.json"
echo '{"claudeAiOauth": {"accessToken": "at-link", "refreshToken": "rt-link"}}' > "$T/link-real/.credentials.json"
ln -sfn "$T/link-real" "$HOME/.claude-link-tok"
python3 - "$T/accounts.orca-tok.json" "$T/accounts.link-tok.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
sec = d["accounts"][0]["token_secret"]
out = {"accounts": [
    {"label": "seat-link", "provider": "claude", "home": "~/.claude-link-tok", "token_secret": sec},
    {"label": "main", "provider": "claude", "home": "~/.claude", "primary": True, "rules": {"week_max": 95, "window_max": 80}},
]}
json.dump(out, open(sys.argv[2], "w"))
PY
cat > "$T/link-tok.py" <<'PY'
import importlib.machinery, importlib.util, sys
sp = importlib.util.spec_from_loader("a", importlib.machinery.SourceFileLoader("a", sys.argv[1]))
m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
link_h, real_h = sys.argv[2], sys.argv[3]
reads = []
orig_rt = m.Path.read_text
def spy_rt(self, *a, **kw):
    reads.append(str(self))
    return orig_rt(self, *a, **kw)
m.Path.read_text = spy_rt
try:
    reg = m.load_registry()
finally:
    m.Path.read_text = orig_rt
r = [x for x in reg["accounts"] if x["label"] == "seat-link"][0]
ref = m.login_refusal(r) or ""
through = [x for x in reads if x.startswith(link_h + "/") or x.startswith(real_h)]
print(through == [], m.token_active(r), m.oauth_signin_held(r), m.uses_token_mode(r), f"{link_h} is a symlink" in ref)
PY
check "$(ACCOUNTS_FILE="$T/accounts.link-tok.json" python3 "$T/link-tok.py" "$B/account" "$HOME/.claude-link-tok" "$T/link-real")" \
  "True False False True True" "symlinked token_secret home holding OAuth files is refused without reading through the symlink"
check "$(ACCOUNTS_FILE="$T/accounts.link-tok.json" ACCOUNT_NOW=$WED python3 "$B/account" pick --cached --json > "$T/out" 2>&1; echo $?) $(tok_field "['account']")" \
  "0 main" "…and account pick --cached refuses the symlinked token_secret home and selects main"
has "$T/out" "is a symlink" "…naming the symlinked home in skipped"
rm -f "$HOME/.claude-link-tok" "$T/accounts.link-tok.json" "$T/link-tok.py"
rm_own "$T/link-real"
# Local execution on a Linux yard node enforces wharf-runs/node/logins, skips add_owed, runs link-logins, and keeps walk_note
mkdir -p "$T/lnode-user" "$T/lnode-cfg/wharf-runs/node" "$T/lnode-cfg/lighthouse" "$T/lnode-cfg/regatta" "$T/lnode-core/modules/wharf-runs/node" "$T/lnode-site"
ln -sfn "$HOME/projects/privy/_secrets" "$T/lnode-cfg/regatta/secrets"
echo "$T/lnode-core" > "$T/lnode-cfg/home"
printf '#!/bin/sh\necho "linked ${NODE_UP_NO_RETEST:-}" > "%s/lnode-linked"\n' "$T" > "$T/lnode-core/modules/wharf-runs/node/link-logins"
chmod +x "$T/lnode-core/modules/wharf-runs/node/link-logins"
printf 'seat-orca\nseat-fx-in\n' > "$T/lnode-cfg/wharf-runs/node/logins"
printf '{"accounts": [{"label": "seat-orca", "provider": "claude", "home": "~/.claude-orca-node"}]}\n' > "$T/lnode-cfg/lighthouse/.accounts.json.node"
python3 - "$T/accounts.orca-tok.json" "$T/lnode-overlay.json" <<'PY'
import json, sys
sec = json.load(open(sys.argv[1]))["accounts"][0]["token_secret"]
doc = {"accounts": [
    {"label": "seat-orca", "provider": "claude", "via": "orca", "token_secret": sec},
    {"label": "seat-orca-out", "provider": "claude", "via": "orca", "token_secret": sec},
    {"label": "seat-fx-in", "provider": "claude", "home": "~/.claude-fx-in", "token_secret": sec},
    {"label": "seat-fx-out", "provider": "claude", "home": "~/.claude-fx-out", "token_secret": sec},
]}
json.dump(doc, open(sys.argv[2], "w"))
PY
ln -sfn "$T/lnode-overlay.json" "$T/lnode-cfg/lighthouse/accounts.json"
printf 'import os, sys\nif os.environ.get("SIM_LINUX_NODE") == "1": sys.platform = "linux"\n' > "$T/lnode-site/sitecustomize.py"
LNAT() { env -u ACCOUNTS_FILE -u ACCOUNT_ORCA_FILE -u SECRETS_DIR HOME="$T/lnode-user" REGATTA_CONFIG="$T/lnode-cfg" \
  ACCOUNT_HOST=nodebox ACCOUNT_NOW=$WED SIM_LINUX_NODE=1 PYTHONPATH="$T/lnode-site${PYTHONPATH:+:$PYTHONPATH}" \
  python3 "$B/account-tokens" "$@" > "$T/out" 2>&1; echo $?; }
check "$(LNAT --dry-run --local)" 0 "Linux-node --dry-run --local skips unfenced rows and previews fenced rows"
has "$T/out" "seat-orca@nodebox: would-deliver — ~/.claude-orca-node/.oauth-token" "…dry-run names local node walk home"
has "$T/out" "the node's walk has no token row seat-orca" "…dry-run includes walk_note on local node"
has "$T/out" "seat-orca-out@nodebox: skipped" "…unfenced via: orca row skipped on local node"
has "$T/out" "seat-fx-out@nodebox: skipped" "…unfenced fixed-home row skipped on local node"
check "$(LNAT --local)" 0 "Linux-node --local delivers fenced rows and runs link-logins instead of account add"
check "$(if test -f "$T/lnode-linked" && ! test -e "$T/lnode-user/.claude-fx-out"; then echo 0; else echo 1; fi)" 0 \
  "…local node ran link-logins and left unfenced home untouched"
check "$(cat "$T/lnode-linked")" "linked 1" "…told the same on the node itself"
ln -s "$T" "$T/lnode-user/.claude-orca-node/skills"
check "$(LNAT --check --local)" 0 "Linux-node --check --local exits 0 after delivery without demanding account add"
has "$T/out" "seat-orca@nodebox: ok" "…fenced via: orca row checks ok on local node"
has "$T/out" "seat-fx-in@nodebox: ok" "…fenced fixed-home row checks ok on local node"
has "$T/out" "seat-orca-out@nodebox: skipped" "…unfenced via: orca row stays skipped on --check --local"
has "$T/out" "the node's walk has no token row seat-orca" "…check --local includes walk_note on local node"
check "$(LNAT --check --local --label seat-orca-out)" 1 "Linux-node --check --local --label fails for an unfenced label"
unset -f LNAT
rm -f "$T/lnode-linked" "$T/lnode-overlay.json"
rm_own "$T/lnode-user" "$T/lnode-cfg" "$T/lnode-core" "$T/lnode-site"
echo "server:server-claude" > "$(cfg_own wharf-runs/ssh)"
rm_own "$(cfg_own wharf-runs/nodes)" "$ORCA_LOC" "$ORCA_PEER" "$T/peer-two" "$T/node-nowalk" "$T/node-fenced/.claude-orca-node"
rm -f "$T/orca-loc-map.json" "$T/orca-gone-map.json" "$T/accounts.orca-tok.json" "$T/orca-tok-logins.json" "$T/orca-tok-ssh"
unset -f OAT OAK

rm_own "$TK" "$TK2" "$HOME/projects/privy" "$HOME/projects/regatta" "$HOME/projects/owned-app"
rm -f "$P1/stub-login" "$T/tok-hdr.py" "$T/tok-logins.json" "$T/tok-budgets.json" "$T/tok-tenants.json" "$T/.tok-tenants.json.last" "$(cfg_own regatta/secrets)"
unset -f AT AK tok_field tok_fx tok_use

echo
[ "$fails" -eq 0 ] && echo "all account tests pass" || { echo "$fails account test(s) FAILED"; exit 1; }
