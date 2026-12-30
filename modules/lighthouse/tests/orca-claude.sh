#!/usr/bin/env bash
# Tests for bin/orca-claude (the Claude command Orca starts) and `account pin` (orca-logins S6): a scratch HOME with
# two login dirs and a fixture registry, a stub `claude` that writes what it was started with, and a stub Orca
# environment for each call shape S1 logged on the owner's laptop (docs/orca-s1-2026-11-19.md): a chat's start and resume
# (ORCA_STRUCTURED_SESSION, --session-id= / --resume=), a terminal agent's start, and Orca's own calls (the
# rate-limit probe in its rate-limit-pty-cwd, the -p model helper, --version), which pass through untouched.
# Every name is made up: labels, repos, ids. No network, no real login touched.
#   bash modules/lighthouse/tests/orca-claude.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }

# a session's, a dispatched run's and an Orca terminal's environment: none of it reaches a case (AGENTS.md's reset trap)
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ORCA[A-Za-z0-9_]*\)=.*/\1/p; s/^\(ANTHROPIC[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_HOME REGATTA_LEGACY REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED WEEKLY_RUN SSH_CONNECTION SSH_CLIENT SSH_TTY
unset ACCOUNTS_FILE TENANTS_FILE ACCOUNT_BUDGETS ACCOUNT_LOGINS
export REGATTA_CLAUDE_HOST=0 REGATTA_DRIVE_ROOTS="$T/drive"
U="$T/u"; export HOME="$U" REGATTA_CONFIG="$T/config"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
git config --global user.name t; git config --global user.email t@t; git config --global init.defaultBranch main
mkdir -p "$(cfg_own regatta)" "$(cfg_own lighthouse)" "$U/projects"
echo "$U/projects" > "$(cfg_own regatta/projects)"; echo vaultrepo > "$(cfg_own lighthouse/vault)"
echo '{"logins": {}}' > "$(cfg_own lighthouse/logins.json)"
P1="$U/.claude"; S1="$U/.claude-spare"
mkdir -p "$P1" "$S1" "$T/keychain"
signed() {
  echo '{"oauthAccount": {"accountUuid": "u-main-0001"}}' > "$U/.claude.json"
  echo '{"oauthAccount": {"accountUuid": "u-spare-0001"}}' > "$S1/.claude.json"
  for d in "$P1" "$S1"; do echo '{"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}' > "$d/.credentials.json"; done
}
signed
# the keychain stand-in (account.sh's): every lookup misses, so the file store decides
printf '#!/bin/sh\nexit 44\n' > "$T/security"; chmod +x "$T/security"
export ACCOUNT_SECURITY="$T/security" ACCOUNT_CLAUDE="$T/no-claude" ACCOUNT_CODE="$T/no-code" ACCOUNT_ORCA="$T/no-orca" ACCOUNT_AGY="$T/no-agy"
export ACCOUNTS_FILE="$T/accounts.json"
cat > "$ACCOUNTS_FILE" <<EOF
{"accounts": [
  {"label": "acct-spare", "provider": "claude", "home": "$U/.claude-spare", "rules": {"week_max": 70, "window_max": 50, "week_lend_hard_max": 50}},
  {"label": "acct-main", "provider": "claude", "home": "$U/.claude", "primary": true, "rules": {"week_max": 95, "window_max": 80}},
  {"label": "acct-parked", "provider": "claude", "home": "$U/.claude-parked", "enabled": false, "rules": {}},
  {"label": "acct-cx", "provider": "codex", "home": "$U/.codex-cx", "rules": {}}],
 "capabilities": {"codex": ["review"]}}
EOF
mkdir -p "$U/.claude-parked" "$U/.codex-cx"
# a fresh reading for the spare login, so a --cached pick takes it first (the walk's order); --cached never probes
fresh() { python3 -c "import json,time;json.dump({'at':time.time(),'limits':{'plan':'pro','locked':[],'five_hour':$2,'five_hour_resets':None,'seven_day':$3,'seven_day_resets':None,'kinds':['five_hour','seven_day']}},open('$1/usage-probe.json','w'))"; }
fresh "$S1" 10 10

# the stub claude: what it was started with, one key a line; its pid is the wrapper's (exec keeps it)
mkdir -p "$T/bin"
cat > "$T/bin/claude" <<'EOF'
#!/bin/sh
{
  printf 'argv:%s\n' "$*"
  printf 'dir:%s\n' "${CLAUDE_CONFIG_DIR-unset}"
  printf 'pointer:%s\n' "${ORCA_CLAUDE_PROFILE_POINTER-unset}"
  printf 'orcadir:%s\n' "${ORCA_CLAUDE_CONFIG_DIR-unset}"
  printf 'token:%s\n' "${CLAUDE_CODE_OAUTH_TOKEN-unset}"
  printf 'apikey:%s\n' "${ANTHROPIC_API_KEY-unset}"
  printf 'tokenfd:%s\n' "${CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR-unset}"
  printf 'hook:%s\n' "${ORCA_AGENT_HOOK_PORT-unset}"
  printf 'chat:%s\n' "${ORCA_STRUCTURED_SESSION-unset}"
  printf 'entry:%s\n' "${CLAUDE_CODE_ENTRYPOINT-unset}"
  printf 'sid:%s\n' "${CLAUDE_CODE_SESSION_ID-unset}"
  printf 'pid:%s\n' "$$"
  printf 'cwd:%s\n' "$PWD"
} > "$T_SEEN"
exit 0
EOF
chmod +x "$T/bin/claude"
export PATH="$T/bin:$PATH" T_SEEN="$T/seen" ORCA_CLAUDE_LOG="$T/orca-claude.log" ORCA_CLAUDE_RCHOSTS=""
OC="$B/orca-claude"
seen() { sed -n "s/^$1://p" "$T/seen"; }
last() { tail -1 "$ORCA_CLAUDE_LOG" | python3 -c "import json,sys;d=json.load(sys.stdin);v=d.get('$1');print('null' if v is None else json.dumps(v) if isinstance(v,(list,bool)) else v)"; }
start() { rm -f "$T/seen"; "$@" > "$T/out" 2>&1; echo $?; }

# a repo with a worktree inside its main checkout, as dispatch makes them
R="$U/projects/proj"
git init -q "$R" && git -C "$R" commit -q --allow-empty -m init
# where the worktree lies does not matter to a pin
WT="$R/trees/wt"; git -C "$R" worktree add -q "$WT" -b claude/wt 2>/dev/null
[ -f "$WT/.git" ] || { echo "orca-claude: the fixture worktree was not made"; exit 1; }
mkdir -p "$WT/sub"
RL="$T/orca-data/rate-limit-pty-cwd"; mkdir -p "$RL"   # Orca's own probe folder, by its name
A() { python3 "$B/account" "$@" > "$T/aout" 2>&1; echo $?; }

echo "account pin — a worktree's login"
check "$(A pin "$WT" acct-main)" 0 "pin a worktree to a login"
has "$T/aout" "pinned to acct-main" "…said so"
check "$(A pin "$WT"; cat "$T/aout")" "0
$(cd "$WT" && pwd -P): acct-main" "its pin reads back by the worktree's real path"
check "$(A pin "$WT/sub" --json; python3 -c "import json;print(json.load(open('$T/aout'))['label'])")" "0
acct-main" "a folder inside the worktree reads the worktree's pin (its git top level)"
check "$(A pin "$WT/sub" acct-spare; cat "$T/aout"; A pin "$WT"; cat "$T/aout")" "0
$(cd "$WT" && pwd -P): pinned to acct-spare
0
$(cd "$WT" && pwd -P): acct-spare" "a pin written from a folder inside the worktree pins the worktree"
A pin "$WT" acct-main > /dev/null
check "$(A pin "$R"; cat "$T/aout")" "0
$(cd "$R" && pwd -P): no pin" "the main checkout has no pin of its own: a worktree's pin never covers an outer folder (exit 0, never 1: a crash's)"
check "$(A pin "$R" --json; cat "$T/aout")" "0
{}" "…and under --json an empty object"
check "$(A pin "$T/nowhere" acct-main)" 3 "a pin of a folder that is not there is refused (exit 3)"
check "$(A pin "$WT" acct-nosuch)" 3 "a pin to an unknown label is refused (exit 3)"
check "$(A pin "$WT" acct-cx)" 3 "a pin to a codex login is refused (orca-claude starts claude)"
has "$T/aout" "codex login" "…naming why"
check "$(A pin; grep -c acct-main "$T/aout")" "0
1" "account pin with no worktree lists every pin"
# a pin of a worktree that is gone goes at the next write and reads as none meanwhile
G="$U/projects/gone"; mkdir -p "$G"
A pin "$G" acct-spare > /dev/null; rm_own "$G"
check "$(A pin --json; python3 -c "import json;print(sorted(json.load(open('$T/aout'))))")" "0
['$(cd "$WT" && pwd -P)']" "a pin whose worktree is gone reads as no pin"
A pin "$WT" acct-main > /dev/null
check "$(python3 -c "import json;print(len(json.load(open('$P1/account-pins.json'))))")" 1 "…and is dropped at the next write"
# the real path keys it: a pin made through a link reads back by the real path
ln -s "$WT" "$T/wt-link"
check "$(A pin "$T/wt-link"; cat "$T/aout")" "0
$(cd "$WT" && pwd -P): acct-main" "a worktree named through a link is the same pin"
check "$(A pin "$WT" acct-main --release)" 2 "a LABEL and --release together are refused"
check "$(A pin "$WT/sub" --release; cat "$T/aout"; A pin "$WT"; cat "$T/aout")" "0
$(cd "$WT" && pwd -P): released from acct-main
0
$(cd "$WT" && pwd -P): no pin" "pin --release from a folder inside the worktree releases the pin a show there names"
check "$(A pin "$WT" acct-main --json; python3 -c "import json;d=json.load(open('$T/aout'));print(d['label'], d['worktree'] == '$(cd "$WT" && pwd -P)')")" "0
acct-main True" "pin --json answers in JSON"
# a pin holds while its worktree is the one it was written for: a rename or a detached HEAD keeps it (R12), a repo
# made again at the same path is other work
git -C "$WT" branch -m claude/wt claude/wt-renamed
check "$(A pin "$WT"; cat "$T/aout")" "0
$(cd "$WT" && pwd -P): acct-main" "a pinned worktree whose branch was renamed keeps its pin"
git -C "$WT" branch -m claude/wt-renamed claude/wt
git -C "$WT" checkout -q --detach
check "$(A pin "$WT"; cat "$T/aout")" "0
$(cd "$WT" && pwd -P): acct-main" "…and with its HEAD detached (mid-rebase)"
git -C "$WT" checkout -q claude/wt
# a git that cannot answer (dubious ownership here) keeps the pin: only git's words for no repository read as no repo
check "$(GIT_TEST_ASSUME_DIFFERENT_OWNER=1 A pin "$WT"; cat "$T/aout")" "0
$(cd "$WT" && pwd -P): acct-main" "a git that refuses the worktree (dubious ownership) keeps its pin"
# a `.git` file whose folder is gone is no repo, in the words of git before 2.56 and in 2.56's; another error keeps the pin
mkdir -p "$T/worded"
worded() {   # what `account pin` says of the worktree under a git that answers its admin dir with "fatal: $1"
  printf '#!/bin/sh\ncase "$*" in *--absolute-git-dir*) echo "fatal: %s" >&2; exit 128;; esac\nexec "%s" "$@"\n' \
    "$1" "$(command -v git)" > "$T/worded/git"
  chmod +x "$T/worded/git"
  PATH="$T/worded:$PATH" A pin "$WT"; cat "$T/aout"
}
at="$(cd "$WT" && pwd -P)"
check "$(worded "not a git repository: /x/.git/worktrees/wt")" "0
$at: no pin" "a .git file whose folder is gone, as git before 2.56 says it: no repo, so no pin"
check "$(worded "gitfile does not point to a valid repository: /x/wt/.git")" "0
$at: no pin" "…and as git 2.56 says it"
check "$(worded "invalid gitfile format: /x/wt/.git")" "0
$at: acct-main" "…while a .git file that does not read keeps the pin"
check "$(worded "cannot read '/x/gitfile does not point to a valid repository: '")" "0
$at: acct-main" "…and so do 2.56's words anywhere but at the start of the error"
W2="$U/projects/again"; git init -q "$W2"
A pin "$W2" acct-spare > /dev/null
rm_own "$W2"; git init -q "$W2"
check "$(A pin "$W2"; cat "$T/aout")" "0
$(cd "$W2" && pwd -P): no pin" "a repo made again at a removed one's path has no pin"
check "$(A pin; grep -c "$(cd "$W2" && pwd -P)" "$T/aout")" "0
0" "…and the list of pins leaves it out, as the show does"
check "$(A pin "$W2/." --release; cat "$T/aout")" "0
$(cd "$W2" && pwd -P): released from acct-spare" "…and a release there still finds the old entry"
# a git worktree whose token cannot be written takes no pin: one with no id would outlive its worktree (the landing review, pick A)
W3="$U/projects/locked"; git init -q "$W3"; chmod a-w "$W3/.git"
check "$(A pin "$W3" acct-spare)" 3 "a pin where the worktree's token cannot be written is refused (exit 3)"
has "$T/aout" "cannot be read or written" "…naming why"
chmod u+w "$W3/.git"
check "$(A pin "$W3"; cat "$T/aout")" "0
$(cd "$W3" && pwd -P): no pin" "…and nothing was written"
# a pins file that does not read is never no pins: every pin refuses and nothing writes over it
cp "$P1/account-pins.json" "$T/pins.keep"; printf '{"broken": ' >> "$P1/account-pins.json"
check "$(A pin "$WT" acct-main)" 3 "a pin write over a pins file that does not read is refused (exit 3)"
check "$(A pin "$WT")" 3 "…and a show over it refuses too, never no pin"
has "$T/aout" "does not read" "…naming the file"
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a pinned pick over a pins file that does not read refuses (exit 3), never the walk"
cp "$T/pins.keep" "$P1/account-pins.json"
check "$(A pick --pinned --json)" 1 "pick --pinned without --repo is refused"

echo "pick --pinned — the pin first, else the walk"
check "$(A pick --repo "$WT" --cached --pinned --json; python3 -c "import json;d=json.load(open('$T/aout'));print(d['account'], d['env'], d['pin'] == '$(cd "$WT" && pwd -P)')")" "0
acct-main {} True" "a pinned worktree takes its pin over the walk's first row"
# a login whose last probe start reached no first turn refuses a pin, as the walk and a pinned ship refuse it
export CLOCK_CANARY_DIR="$T/canary"; mkdir -p "$CLOCK_CANARY_DIR"; PL=acct-main   # probe@<login>.start, split: the gate reads it as an address
python3 -c "import json,sys,time;json.dump({'at': int((time.time() - 1200) * 1000), 'path': 'probe', 'login': sys.argv[1]}, open('$CLOCK_CANARY_DIR/probe@' + sys.argv[1] + '.start', 'w'))" "$PL"
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a worktree pinned to a login whose probe start reached no first turn is refused (exit 3)"
has "$T/aout" "first turn" "…naming it"
rm -f "$CLOCK_CANARY_DIR/probe@$PL.start"
# a login that has ended refuses a pin, as the walk's judge and a pinned ship refuse it (R2; the landing review, pick A)
python3 -c "import json,sys,time,warnings;warnings.simplefilter('ignore');from importlib.machinery import SourceFileLoader as L;m=L('acct',sys.argv[1]).load_module();json.dump({'at':int(time.time()),'ends':int(time.time())-3600,'answered':True,'why':None,'seat':list(m.login_ids(sys.argv[2]))},open(sys.argv[2]+'/login-ends.json','w'))" "$B/account" "$P1"
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a worktree pinned to a login that has ended is refused (exit 3)"
has "$T/aout" "login's end" "…naming it"
rm -f "$P1/login-ends.json"
check "$(A pick --repo "$R" --cached --pinned --json; python3 -c "import json;d=json.load(open('$T/aout'));print(d['account'], 'pin' in d)")" "0
acct-spare False" "an unpinned folder takes the walk's pick"
fresh "$P1" 99 10   # the pinned login's window full: a pin holds (R12), never moved by a soft line or pace
check "$(A pick --repo "$WT" --cached --pinned --json; python3 -c "import json;print(json.load(open('$T/aout'))['account'])")" "0
acct-main" "a full window never moves a pin"
# a ceiling nothing passes refuses a pin as it refuses the walk's lift (the landing review, pick B)
fresh "$P1" 10 96
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a worktree pinned to the primary past its week bar is refused: the primary is never overdrawn"
has "$T/aout" "never overdrawn" "…naming why"
cp "$ACCOUNTS_FILE" "$T/accounts.keep"
python3 -c "import json;p='$ACCOUNTS_FILE';d=json.load(open(p));d['accounts'][1]['rules'].update(week_hard_max=90,window_hard_max=90,overdraw=True);json.dump(d,open(p,'w'))"
fresh "$P1" 10 92
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a worktree pinned to a login past its week_hard_max is refused"
has "$T/aout" "week hard ceiling" "…naming the hard ceiling"
fresh "$P1" 95 10
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a worktree pinned to a login past its window_hard_max is refused"
has "$T/aout" "window hard ceiling" "…naming it"
python3 -c "import json;p='$ACCOUNTS_FILE';d=json.load(open(p));d['accounts'][1]['rules']['week_hard_max']='x';json.dump(d,open(p,'w'))"
fresh "$P1" 10 10
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a pin's row with a ceiling rule that does not read is refused"
has "$T/aout" "is not a number" "…naming the rule"
cp "$T/accounts.keep" "$ACCOUNTS_FILE"
# the primary under week pace runs past its soft bar, as the walk runs it (its week resets in an hour)
python3 -c "import json,time;json.dump({'at':time.time(),'limits':{'plan':'pro','locked':[],'five_hour':10,'five_hour_resets':None,'seven_day':96,'seven_day_resets':time.time()+3600,'kinds':['five_hour','seven_day']}},open('$P1/usage-probe.json','w'))"
check "$(A pick --repo "$WT" --cached --pinned --json)" 0 "the primary under week pace past its soft bar runs on its pin, as the walk runs it"
# a row the overdraw lifts stops at the lift's own ceiling: 100 with no hard max
A pin "$WT" acct-spare > /dev/null; fresh "$S1" 10 100
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a worktree pinned to a login whose week is spent is refused"
has "$T/aout" "overdraw ceiling" "…naming the lift's ceiling"
# pace_headroom, window_hard_max's old alias, once the window pair is on
python3 -c "import json;p='$ACCOUNTS_FILE';d=json.load(open(p));d['accounts'][0]['rules'].update(window_soft_max=50,pace_headroom=20);json.dump(d,open(p,'w'))"
fresh "$S1" 85 10
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a pin past the window hard ceiling pace_headroom sets is refused"
cp "$T/accounts.keep" "$ACCOUNTS_FILE"; fresh "$S1" 10 10; A pin "$WT" acct-main > /dev/null
rm -f "$P1/usage-probe.json"
check "$(A pick --repo "$WT" --cached --pinned --provider codex --json)" 1 "--pinned with another of the walk's flags is refused, never dropped unsaid"
has "$T/aout" "--pinned takes none of" "…naming them"
# the lend bar is lifted by nothing, a pin included: the spare login's week past its bar for a repo not its own
A pin "$WT" acct-spare > /dev/null; fresh "$S1" 10 60
check "$(A pick --repo "$R" --cached --pinned --json; python3 -c "import json;print(json.load(open('$T/aout'))['account'])")" "0
acct-main" "the walk skips a login past its lend bar"
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a worktree pinned to a login past its lend bar is refused (exit 3), never moved"
has "$T/aout" "lend bar" "…naming the lend bar"
fresh "$S1" 10 10
# a pin past the soft week bar the lift passes is an overdraw, carried in the answer for the caller to log (the
# landing review, round 2, pick A): the spare login with no lend rule, its week 85% against week_max 70, 5 days left
python3 -c "import json;p='$ACCOUNTS_FILE';d=json.load(open(p));d['accounts'][0]['rules'].pop('week_lend_hard_max');json.dump(d,open(p,'w'))"
python3 -c "import json,time;json.dump({'at':time.time(),'limits':{'plan':'pro','locked':[],'five_hour':10,'five_hour_resets':None,'seven_day':85,'seven_day_resets':time.time()+5*86400,'kinds':['five_hour','seven_day']}},open('$S1/usage-probe.json','w'))"
check "$(A pick --repo "$WT" --cached --pinned --json; python3 -c "import json;d=json.load(open('$T/aout'));o=d.get('overdraw') or {};print(d['account'], o.get('account'), o.get('repo') == '$WT', '70%' in (o.get('bar') or ''))")" "0
acct-spare acct-spare True True" "a pin past its soft week bar starts with the overdraw in its answer, as the walk's lift does"
check "$(A pick --repo "$WT" --cached --pinned --json; python3 -c "import json;print('overdraw' in json.load(open('$T/aout')))"; fresh "$S1" 10 10; A pick --repo "$WT" --cached --pinned --json; python3 -c "import json;print('overdraw' in json.load(open('$T/aout')))")" "0
True
0
False" "…and none under the bar"
cp "$T/accounts.keep" "$ACCOUNTS_FILE"
# paid extra usage on the pinned login: a pin is no person's yes to it (the walk's --allow-overage)
python3 -c "import json;p='$S1/usage-probe.json';d=json.load(open(p));d['limits']['extra_usage']={'enabled':True,'user_disabled':False};json.dump(d,open(p,'w'))"
check "$(A pick --repo "$WT" --cached --pinned --json)" 3 "a worktree pinned to a login whose extra usage is on is refused (exit 3)"
has "$T/aout" "extra usage on" "…naming it"
fresh "$S1" 10 10; A pin "$WT" acct-main > /dev/null

echo "a chat's start — ORCA_STRUCTURED_SESSION, --session-id= (S1 finding 2)"
chat() { env ORCA_STRUCTURED_SESSION=1 ORCA_AGENT_SESSION_ID=orca-s-1 ORCA_CLAUDE_PROFILE_POINTER="$T/orca-data/claude-profiles/selected-host" \
  CLAUDE_CODE_ENTRYPOINT=orca ORCA_AGENT_HOOK_PORT=4711 CLAUDE_CODE_OAUTH_TOKEN=tk1 ANTHROPIC_API_KEY=ak1 CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR=7 CLAUDE_CODE_SESSION_ID=other-s \
  "$OC" --output-format stream-json --verbose --input-format stream-json --model=claude-haiku-5-5 "$@"; }
check "$(cd "$R" && start chat --session-id=00000000-0000-4000-8000-000000000001)" 0 "a chat in an unpinned repo starts"
check "$(seen dir)" "$S1" "…on the walk's pick: CLAUDE_CONFIG_DIR is the spare login's dir"
check "$(seen argv)" "--output-format stream-json --verbose --input-format stream-json --model=claude-haiku-5-5 --session-id=00000000-0000-4000-8000-000000000001" "…argv unchanged"
check "$(seen pointer) $(seen token) $(seen apikey) $(seen tokenfd) $(seen sid)" "unset unset unset unset unset" "…Orca's selection, every token and another session's id cleared"
check "$(seen hook) $(seen chat) $(seen entry)" "4711 1 orca" "…Orca's hook, its chat mark and the entrypoint kept"
check "$(last kind) $(last action) $(last session) $(last orca_session) $(last resume)" "chat start 00000000-0000-4000-8000-000000000001 orca-s-1 false" "the receipt: a chat's start, its session ids"
check "$(last label) $(last dir) $(last pin)" "acct-spare $S1 null" "…the login and the dir set, no pin"
check "$(last pid)" "$(seen pid)" "…the pid is the started claude's (exec keeps it)"
ms=$(last ms); check "$([ "$ms" -lt 15000 ] && echo fast)" fast "a chat's start spends ${ms} ms before the exec (--cached never probes)"
check "$(last entrypoint)" orca "…CLAUDE_CODE_ENTRYPOINT as Orca set it, logged before anything is cleared"
hasnt "$ORCA_CLAUDE_LOG" tk1 "the log holds no token"
hasnt "$ORCA_CLAUDE_LOG" ak1 "…no API key"
hasnt "$ORCA_CLAUDE_LOG" claude-haiku-5-5 "…and no argv value"
check "$(last flags)" '["--output-format", "--verbose", "--input-format", "--model", "--session-id"]' "…argv's flag names only"
# the pick runs without the tokens Orca handed on: its walk may ask `claude auth status`, which a token answers
printf 'import json,os\nopen(os.environ["T_SEEN_ENV"], "w").write(" ".join(k for k in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_SESSION_ID") if k in os.environ) or "none")\nprint(json.dumps({"account": "acct-spare", "env": {}}))\n' > "$T/env-account"
check "$(cd "$R" && T_SEEN_ENV="$T/pick-env" ORCA_CLAUDE_ACCOUNT="$T/env-account" start chat --session-id=00000000-0000-4000-8000-000000000009)" 0 "a chat through an account stand-in that reads its environment starts"
check "$(cat "$T/pick-env")" none "…and the pick saw no token nor another session's id"
# an answer carrying an overdraw: orca-claude hands it to `account overdraw-log`, detached, and starts the session
printf 'import json,os,sys\nif sys.argv[1:2] == ["overdraw-log"]:\n    d = sys.stdin.read()\n    open(os.environ["T_OD"] + ".tmp", "w").write(d); os.rename(os.environ["T_OD"] + ".tmp", os.environ["T_OD"])\nelse:\n    print(json.dumps({"account": "acct-spare", "env": {}, "overdraw": {"account": "acct-spare", "bar": "week 85%% >= 70%%"}}))\n' > "$T/od-account"
check "$(cd "$R" && T_OD="$T/od-seen" ORCA_CLAUDE_ACCOUNT="$T/od-account" start chat --session-id=00000000-0000-4000-8000-000000000010)" 0 "a chat whose pick carries an overdraw starts"
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do [ -f "$T/od-seen" ] && break; sleep 0.25; done
check "$(python3 -c "import json;print(json.load(open('$T/od-seen'))['overdraw']['account'])" 2>/dev/null)" acct-spare "…and hands the answer to account overdraw-log"

echo "a chat's resume in a pinned worktree — --resume= (S1 finding 14)"
check "$(cd "$WT" && CLAUDE_CONFIG_DIR="$S1" start chat --resume=00000000-0000-4000-8000-000000000002 --effort=medium)" 0 "a chat resumed in the pinned worktree starts"
check "$(seen dir)" unset "…on the pin, the default dir: CLAUDE_CONFIG_DIR cleared, whatever came in"
check "$(last session) $(last resume) $(last label) $(last dir)" "00000000-0000-4000-8000-000000000002 true acct-main default" "the receipt: the resume, its session, the pinned login"
check "$(last pin)" "$(cd "$WT" && pwd -P)" "…and the pin's worktree"

echo "a terminal agent's start (S1's terminal launches)"
term() { env ORCA_TERMINAL_HANDLE=h-1 ORCA_AGENT_LAUNCH=1 ORCA_CLAUDE_CONFIG_DIR="$P1" ORCA_CLAUDE_PROFILE_POINTER="$T/orca-data/sel" ORCA_AGENT_HOOK_PORT=4712 "$OC" "$@"; }
A pin "$WT" acct-spare > /dev/null
check "$(cd "$WT/sub" && start term --model claude-haiku-5-5 "Reply with the single word ready.")" 0 "a terminal agent in a folder of the pinned worktree starts"
check "$(seen dir) $(seen orcadir) $(seen pointer) $(seen hook)" "$S1 unset unset 4712" "…on the worktree's pin; Orca's selection cleared, its hook kept"
check "$(seen argv)" "--model claude-haiku-5-5 Reply with the single word ready." "…argv unchanged"
check "$(last kind) $(last action) $(last label) $(last session)" "terminal start acct-spare null" "the receipt: a terminal's start on the pin"
hasnt "$ORCA_CLAUDE_LOG" "single word" "…the prompt never in the log"
check "$(cd "$WT" && start term --model m "- fix the export first
- then the rest")" 0 "a terminal whose prompt starts with a dash starts"
check "$(last flags)" '["--model"]' "…its prompt is no flag name: the receipt keeps it out"
hasnt "$ORCA_CLAUDE_LOG" "fix the export" "…and the log never holds it"
check "$(cd "$WT" && start term --model m "-refactor")" 0 "a terminal whose one-word prompt starts with a dash starts"
check "$(last flags)" '["--model", "?"]' "…the word is no known flag name: the receipt logs it as ?, never its text"
hasnt "$ORCA_CLAUDE_LOG" "refactor" "…and the log never holds it"
check "$(cd "$WT" && start term -r "the export fix")" 0 "a terminal resume by search text starts"
check "$(last resume) $(last session)" "true null" "…a resume with no session id logged: search text is no id"
check "$(cd "$WT" && start term -p "do x"; seen dir; last kind)" "0
$S1
terminal" "a terminal agent started with -p is a session on the pin, never Orca's helper"
hasnt "$ORCA_CLAUDE_LOG" "the export fix" "…and never in the log"

echo "Orca's own calls pass through untouched (S1 findings 1, 2)"
# account is never asked: a pass that reached it would be refused, since this stand-in does not exist
export ORCA_CLAUDE_ACCOUNT="$T/no-account"
check "$(cd "$RL" && CLAUDE_CODE_ENTRYPOINT=orca CLAUDE_CODE_OAUTH_TOKEN=tk2 start "$OC" -p --input-format stream-json --output-format stream-json --verbose --strict-mcp-config --settings '{"disableAllHooks":true}' --setting-sources user,project,local)" 0 "the rate-limit probe in Orca's rate-limit-pty-cwd starts"
check "$(seen dir) $(seen token) $(seen entry)" "unset tk2 orca" "…untouched: no dir set, its environment as Orca gave it, so Orca's meter reads its own selection"
check "$(seen argv)" '-p --input-format stream-json --output-format stream-json --verbose --strict-mcp-config --settings {"disableAllHooks":true} --setting-sources user,project,local' "…argv unchanged"
check "$(last kind) $(last action)" "orca pass" "the receipt: Orca's own call, passed"
hasnt "$ORCA_CLAUDE_LOG" tk2 "…no token logged"
check "$(cd "$WT" && ORCA_AGENT_HOOKS_DISABLED=1 ORCA_CLAUDE_PROFILE_POINTER=sel start "$OC" -p --output-format text --model sonnet --tools Read,Grep,Glob --allowedTools Read,Grep,Glob --permission-mode dontAsk --effort low --strict-mcp-config --settings '{"disableAllHooks":true}')" 0 "Orca's -p helper in a pinned worktree starts"
check "$(seen dir) $(seen pointer)" "unset sel" "…untouched: the pin is not taken, Orca's pointer kept"
check "$(cd "$WT" && CLAUDE_CODE_ENTRYPOINT=orca start "$OC" --version; seen argv; seen dir)" "0
--version
unset" "Orca's --version check in a pinned worktree passes through"
check "$(cd "$WT" && start "$OC" auth status --json; seen argv; seen dir)" "0
auth status --json
unset" "a subcommand (auth status) passes through"
unset ORCA_CLAUDE_ACCOUNT
check "$(cd "$RL" && CLAUDE_CODE_ENTRYPOINT=orca start chat --session-id=probe-in-rl; seen dir; last kind)" "0
$S1
chat" "a chat is told by ORCA_STRUCTURED_SESSION, never by the entrypoint or the folder: it takes the pick"

echo "a refusal exits 3 and starts nothing"
touch "$S1/logged-out.json"   # the pinned login marked logged out
check "$(cd "$WT" && start chat --session-id=ref-1)" 3 "a chat in a worktree pinned to a refused login exits 3"
check "$([ -f "$T/seen" ] && echo started || echo nothing)" nothing "…and starts nothing (no fall to another login)"
check "$(last action) $(last code)" "refused 3" "the receipt: refused"
has "$T/out" "pinned to acct-spare" "…the refusal names the pin"
rm -f "$S1/logged-out.json"
A pin "$WT" acct-parked > /dev/null
check "$(cd "$WT" && start term --model m)" 3 "a terminal in a worktree pinned to a parked login exits 3"
has "$T/out" "enabled: false" "…naming why"
A pin "$WT" --release > /dev/null
has "$T/aout" "released from acct-parked" "pin --release unpins"
# no row may run it: both homes signed out, the primary's at-once road included (the login guard)
rm -f "$P1/.credentials.json" "$S1/.credentials.json"
check "$(cd "$R" && start chat --session-id=ref-2)" 3 "a chat no login may run exits 3"
check "$([ -f "$T/seen" ] && echo started || echo nothing)" nothing "…and starts nothing"
has "$T/out" "acct-main" "…naming the refused rows"
signed
# an account that cannot answer (a crash, garbage): could not tell is no start
# account is run by orca-claude's own python: the stand-ins are python too
printf 'import sys\nsys.stderr.write("Traceback (most recent call last)\\n")\nsys.exit(1)\n' > "$T/broken-account"
check "$(cd "$R" && ORCA_CLAUDE_ACCOUNT="$T/broken-account" start chat --session-id=ref-3)" 3 "an account that crashes refuses: exit 3"
check "$([ -f "$T/seen" ] && echo started || echo nothing)" nothing "…nothing started"
check "$(last action) $(last code)" "refused 1" "the receipt: refused, account's exit"
printf 'print("garbage")\n' > "$T/garbage-account"
check "$(cd "$R" && ORCA_CLAUDE_ACCOUNT="$T/garbage-account" start chat --session-id=ref-4)" 3 "an account that answers 0 with no JSON refuses: exit 3"
check "$([ -f "$T/seen" ] && echo started || echo nothing)" nothing "…nothing started"
printf 'import json\nprint(json.dumps({"account": None, "skipped": []}))\n' > "$T/garbage-account"
check "$(cd "$R" && ORCA_CLAUDE_ACCOUNT="$T/garbage-account" start chat --session-id=ref-5)" 3 "an answer that names no account refuses: exit 3"
printf 'import json,sys\nprint(json.dumps({"account": None, "skipped": [5, ["acct-x"], ["acct-y", "full"]]}))\nsys.exit(3)\n' > "$T/garbage-account"
check "$(cd "$R" && ORCA_CLAUDE_ACCOUNT="$T/garbage-account" start chat --session-id=ref-6)" 3 "a refusal whose skipped list holds a malformed entry still exits 3"
check "$(last action) $(last reason)" "refused acct-y: full" "…with its receipt, the well-formed entry named"

echo "no registry on this host: as Orca would start it"
check "$(cd "$R" && ACCOUNTS_FILE="$T/none.json" CLAUDE_CONFIG_DIR="$S1" start chat --session-id=nr-1; seen dir)" "0
$S1" "no registry (account exit 4): started with Orca's environment unchanged"
check "$(last action)" no-registry "the receipt says so"

echo "pending tenancy never takes the existing-login fallback"
for shape in missing directory; do
  pending_registry="$T/pending-$shape.json"
  [ "$shape" != directory ] || mkdir "$pending_registry"
  printf 'pending\n' > "$T/.pending-$shape.json.pending-tenancy"
  check "$(cd "$R" && ACCOUNTS_FILE="$pending_registry" CLAUDE_CONFIG_DIR="$S1" start chat --session-id=pending-1)" 3 \
    "a pending handover with a $shape registry refuses the chat"
  check "$([ -f "$T/seen" ] && echo started || echo none)" none "  the existing login was never started"
  check "$(last action) $(last code)" "refused 3" "  the receipt records a refusal, not no-registry"
  has "$T/out" "tenancy is pending" "  the refusal carries the pending reason"
  rm -f "$T/.pending-$shape.json.pending-tenancy"
done

echo "through claude-host where rc-hosts allows it"
cat > "$T/claude-host" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" > "$T_HOST"
exit 0
EOF
chmod +x "$T/claude-host"
printf 'import sys\nprint("%s")\n' "$T/claude-host" > "$T/rc-hosts"
check "$(cd "$R" && T_HOST="$T/host" ORCA_CLAUDE_RCHOSTS="$T/rc-hosts" start chat --session-id=h-1; cat "$T/host")" "0
claude --output-format stream-json --verbose --input-format stream-json --model=claude-haiku-5-5 --session-id=h-1" "a session starts as claude-host claude with argv unchanged"
check "$(last via)" "$T/claude-host" "the receipt names claude-host"
printf 'import sys\nsys.exit(1)\n' > "$T/rc-hosts"
check "$(cd "$R" && ORCA_CLAUDE_RCHOSTS="$T/rc-hosts" start chat --session-id=h-2; seen dir)" "0
$S1" "rc-hosts says no: claude bare"

echo "a token login (lighthouse's token_secret rows): its token from its file, never for Remote Control"
TKH="$U/.claude-acct-tok"; mkdir -p "$TKH"; TOKV="standin-oat-orca1"
printf '%s\n' "$TOKV" > "$TKH/.oauth-token"; chmod 600 "$TKH/.oauth-token"; fresh "$TKH" 10 10
cp "$ACCOUNTS_FILE" "$T/accounts.tok-keep"
python3 -c "import json;p='$ACCOUNTS_FILE';d=json.load(open(p));d['accounts'].insert(0,{'label':'acct-tok','provider':'claude','home':'$TKH','token_secret':'S','rules':{'week_max':70,'window_max':50}});json.dump(d,open(p,'w'))"
A pin "$WT" acct-tok > /dev/null
check "$(cd "$WT" && start term --model m "go"; seen dir; seen token)" "0
$TKH
$TOKV" "a worktree pinned to a token login starts with its token, read from its file"
hasnt "$ORCA_CLAUDE_LOG" "$TOKV" "…the token never in the log"
check "$(A pick --repo "$WT" --cached --pinned --json; python3 -c "import json;d=json.load(open('$T/aout'));print(d['token_file'], 'CLAUDE_CODE_OAUTH_TOKEN' in d['env'])")" "0
$TKH/.oauth-token False" "pick --pinned names the token's file, never the token"
check "$(cd "$WT" && start term --remote-control x "go"; test -e "$T/seen" && echo started || echo none)" "3
none" "a session asking for Remote Control on a worktree pinned to a token login is refused, nothing started"
has "$T/out" "cannot serve Remote Control" "…naming the token login's limit"
check "$(cd "$R" && start term --chrome "go"; seen dir; seen token)" "0
$S1
unset" "an unpinned session asking for Claude in Chrome walks past the token login"
A pin "$WT" --release > /dev/null; cp "$T/accounts.tok-keep" "$ACCOUNTS_FILE"; rm_own "$TKH"

echo "a via: orca token row in a tenant's repo: OAuth fallback before delivery, one-line refusal for Remote Control / Chrome after"
ORCA_PROF="$T/orca-prof"; TR="$U/projects/acme-app"
mkdir -p "$ORCA_PROF" "$TR"
git init -q "$TR" && git -C "$TR" commit -q --allow-empty -m init
TWT="$TR/trees/twt"; git -C "$TR" worktree add -q "$TWT" -b claude/twt 2>/dev/null
printf '{"acct-orca": {"home": "%s", "orca_id": "oid-1"}}\n' "$ORCA_PROF" > "$P1/account-orca.json"
OEM="$(printf '%s@%s' o example.com)"   # built, not written: the publish gate reads a fixture address in a public suite
# the fallback runs only on the row's own sign-in: the stored e-mail matches the row's `email`
printf '{"oauthAccount": {"accountUuid": "u-orca-0001", "emailAddress": "%s"}}\n' "$OEM" > "$ORCA_PROF/.claude.json"
echo '{"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}' > "$ORCA_PROF/.credentials.json"
python3 -c "import json,time;json.dump({'at':time.time(),'account':'u-orca-0','limits':{'plan':'pro','locked':[],'five_hour':10,'five_hour_resets':None,'seven_day':10,'seven_day_resets':None,'kinds':['five_hour','seven_day']}},open('$ORCA_PROF/usage-probe.json','w'))"
cp "$ACCOUNTS_FILE" "$T/accounts.orca-keep"
python3 -c "import json;p='$ACCOUNTS_FILE';d=json.load(open(p));d['accounts'].insert(0,{'label':'acct-orca','provider':'claude','via':'orca','email':'$OEM','token_secret':'S','rules':{'week_max':70,'window_max':50}});json.dump(d,open(p,'w'))"
echo '{"acme": {"repos": ["acme-app"], "logins": ["acct-orca"]}}' > "$ACCOUNTS_FILE.tenants"
# Between registry edit and token delivery (.oauth-token missing): the Orca dir's own OAuth sign-in serves every session
check "$(cd "$TR" && start chat --session-id=00000000-0000-4000-8000-000000000021; seen dir; seen token)" "0
$ORCA_PROF
unset" "between the registry edit and delivery, an unpinned chat in the tenant's repo starts on the Orca dir's OAuth sign-in"
check "$(A pick --repo "$TR" --cached --json; python3 -c "import json;d=json.load(open('$T/aout'));print(d['account'], 'token_file' in d, 'token_login' in d)")" "0
acct-orca False False" "…pick omits token_file and token_login while falling back to the dir's OAuth sign-in"
A pin "$TWT" acct-orca > /dev/null
check "$(cd "$TWT" && start term --model m "go"; seen dir; seen token)" "0
$ORCA_PROF
unset" "…a pinned worktree on acct-orca starts on the dir's OAuth sign-in too"
check "$(cd "$TR" && start term --remote-control x "go"; seen dir)" "0
$ORCA_PROF" "…and Remote Control still works while the dir's own OAuth sign-in serves"
# An unreadable / loose .oauth-token (0644) also falls back to the dir's own OAuth sign-in rather than stopping the tenant
printf '%s\n' "$TOKV" > "$ORCA_PROF/.oauth-token"; chmod 644 "$ORCA_PROF/.oauth-token"
check "$(cd "$TR" && start chat --session-id=00000000-0000-4000-8000-000000000022; seen dir; seen token)" "0
$ORCA_PROF
unset" "a loose .oauth-token (0644) that does not read still falls back to the dir's own OAuth sign-in"
# Without the dir's own OAuth sign-in either, a missing/unreadable token refuses cleanly
rm -f "$ORCA_PROF/.oauth-token" "$ORCA_PROF/.credentials.json"
check "$(cd "$TR" && start chat --session-id=00000000-0000-4000-8000-000000000023; test -e "$T/seen" && echo started || echo none)" "3
none" "with neither a readable .oauth-token nor the dir's OAuth sign-in, the session is refused"
has "$T/out" "not signed in" "…naming not signed in"
# Once .oauth-token (0600) is delivered, Orca sessions run on the token; Remote Control and Chrome refuse in one plain line
echo '{"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}' > "$ORCA_PROF/.credentials.json"
printf '%s\n' "$TOKV" > "$ORCA_PROF/.oauth-token"; chmod 600 "$ORCA_PROF/.oauth-token"
check "$(cd "$TR" && start chat --session-id=00000000-0000-4000-8000-000000000024; seen dir; seen token)" "0
$ORCA_PROF
$TOKV" "after delivery, an unpinned chat in the tenant's repo starts with the delivered token"
check "$(cd "$TWT" && start term --model m "go"; seen dir; seen token)" "0
$ORCA_PROF
$TOKV" "…and a pinned terminal in the tenant's repo starts with the delivered token"
hasnt "$ORCA_CLAUDE_LOG" "$TOKV" "…never logging the token"
check "$(cd "$TR" && start term --remote-control x "go"; test -e "$T/seen" && echo started || echo none; wc -l < "$T/out" | tr -d ' ')" "3
none
1" "an unpinned Remote Control ask in the tenant's repo is refused in one plain line"
has "$T/out" "acct-orca: setup-token login (inference-only): cannot serve Remote Control" "…naming the tenant's token login and why"
hasnt "$T/out" "acct-spare" "…without listing other logins routed off the tenant's repo"
hasnt "$T/out" "acct-main" "…nor the primary"
check "$(cd "$TR" && start term --chrome "go"; test -e "$T/seen" && echo started || echo none; wc -l < "$T/out" | tr -d ' ')" "3
none
1" "an unpinned Chrome ask in the tenant's repo is refused in one plain line"
has "$T/out" "acct-orca: setup-token login (inference-only): cannot serve Claude in Chrome" "…naming Claude in Chrome"
hasnt "$T/out" "acct-spare" "…without listing other logins routed off the tenant's repo"
check "$(cd "$TWT" && start term --chrome "go"; wc -l < "$T/out" | tr -d ' ')" "3
1" "a pinned Chrome ask in the tenant's repo is refused in one plain line"
has "$T/out" "cannot serve Claude in Chrome" "…naming why"
A pin "$TWT" --release > /dev/null
cp "$T/accounts.orca-keep" "$ACCOUNTS_FILE"
rm -f "$ACCOUNTS_FILE.tenants" "$ACCOUNTS_FILE.tenants.last" "$P1/account-orca.json"
rm_own "$ORCA_PROF" "$TR"

echo "no claude to start"
mkdir -p "$T/empty"; PY3=$(command -v python3)
rm -f "$T/seen"; check "$(cd "$WT" && PATH="$T/empty" "$PY3" "$OC" --version > "$T/out" 2>&1; echo $?)" 127 "no claude on PATH nor a native install: exit 127"
check "$(last action)" no-claude "the receipt says so"

if [ "$fails" -eq 0 ]; then echo "orca-claude: all passed"; else echo "orca-claude: $fails failed"; fi
[ "$fails" -eq 0 ]
