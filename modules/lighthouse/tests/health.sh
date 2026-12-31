#!/usr/bin/env bash
# Tests for bin/health against scratch repos, a scratch HOME and config dir: the fast-forward of
# the checkouts `lighthouse/ff` names, the check's failure posted once, and every peer absent —
# wharf's tend and sync.py, wharf-runs' rc-hosts, atlas's bulletin.py and knowledge-commit — a
# logged skip, never a failed pass (the design's G16, G17). Nothing is pushed anywhere real.
#   bash modules/lighthouse/tests/health.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
# health runs from a scratch checkout holding only the core and this module: the core's
# regatta_root() is the checkout above the running file, so in the real one wharf's tend and
# sync.py (B5, B6) sit beside it and no peer would read as absent.
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
mkdir -p "$T/rg/.claude-plugin" "$T/rg/modules"
cp "$ROOT/.claude-plugin/marketplace.json" "$T/rg/.claude-plugin/"
cp -R "$ROOT/modules/regatta" "$ROOT/modules/lighthouse" "$T/rg/modules/"
HB="$T/rg/modules/lighthouse/bin/health"
unset REGATTA_HOME REGATTA_LEGACY CLAUDE_CONFIG_DIR
export HOME="$T/home" REGATTA_CONFIG="$T/config" HEALTH_LOG_DIR="$T/logs" HEALTH_TCC=off HEALTH_RCB=off HEALTH_DISK=off HEALTH_KALLOC=off
export HEALTH_PROCMEM=off   # top/sysctl are read only by the footprint cases below
export HEALTH_OVERRIDES=off   # the override read's own cases turn it on, with helm and a stand-in API
export HEALTH_SCOPES=off   # isolated metadata cases below; other cases do not read scope consoles
export HEALTH_QUIET=off   # quiet-logins' own cases below name a stand-in, never the real fleet
export HEALTH_JEV_DRIFT=off   # jev-drift's own cases below write a scratch gate.jsonl
export HEALTH_GATE_ERRORS=off   # gate-errors' own cases below write a scratch gate.jsonl
export HEALTH_STALLS_ARCHIVE=off   # stalls-archive's own cases below use a stand-in dispatch-queue
export HEALTH_LOGIN_ENDS=off   # renewal cases below use the real account reader on scratch records
unset ASK_GH_API GH_TOKEN GITHUB_TOKEN CLAUDE_REPOS_JSON
mkdir -p "$HOME" "$(cfg_own lighthouse)" "$T/logs"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
export HEALTH_SESSIONS=off   # the real vendor-hooks would read this Mac's sheep: the cases below name a stand-in
export HEALTH_CANARY=off   # the real clock would read this Mac's Orca: the cases below name a stand-in
git config --global user.name t; git config --global user.email t@example.invalid; git config --global init.defaultBranch main
fails=0
log() { cat "$T/logs/health.log"; }
run() { : > "$T/logs/health.log" 2>/dev/null; "$HB" "$@"; echo "rc=$?" >> "$T/logs/health.log"; }

# a checkout one commit behind its origin
git init -q --bare "$T/origin.git"
git clone -q "$T/origin.git" "$T/kr" 2>/dev/null
git -C "$T/kr" commit -q --allow-empty -m one && git -C "$T/kr" push -q origin main
git clone -q "$T/origin.git" "$T/up"
git -C "$T/up" commit -q --allow-empty -m two && git -C "$T/up" push -q origin main
echo "$T/kr" > "$(cfg_own lighthouse/ff)"

echo "no peer installed: each step skips in one line, the check still runs"
HEALTH_CHECK_CMD=true run
check "$(log | grep -c 'ff kr: [0-9a-f]* → [0-9a-f]*')" 1 "the checkout lighthouse/ff names is fast-forwarded"
check "$(git -C "$T/kr" log -1 --format=%s)" two "  to origin's main"
CORE_ROOT=$(python3 -c "import sys; sys.path.insert(0, '$(dirname "$HB")/../lib'); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.regatta_root() or '')")
check "$(log | grep -c "^ff $(basename "$CORE_ROOT"):")" 1 "  the core's own checkout too, beside the key's (B9 review)"
check "$(log | grep -c "tend: wharf's bin/tend not installed — skipped")" 1 "tend absent: skipped (G16)"
check "$(log | tail -2 | tr '\n' ' ')" "ok rc=0 " "a passing check: ok, exit 0"
HEALTH_TCC=on HEALTH_CHECK_CMD=true run
check "$(log | grep -c "privacy: wharf-runs' rc-hosts not installed — skipped")" 1 "rc-hosts absent: the survey skipped"
HEALTH_RCB=on HEALTH_CHECK_CMD=true run
check "$(log | grep -c "rc hosts: wharf-runs' rc-hosts not installed — skipped")" 1 "rc-hosts absent: the hosts' line skipped"

echo "a failing check, with no bulletin to post to (G17)"
HEALTH_CHECK_CMD=false run
check "$(log | grep -c "failing — not posted: atlas's bulletin.py not installed")" 1 "bulletin.py absent: said, not raised"
check "$(log | tail -1)" "rc=1" "  the check's exit code is the pass's"

echo "a failing check, posted once and committed in the bulletin-repo"
printf 'import sys\nprint("- posted: " + " ".join(sys.argv[1:]))\n' > "$T/bulletin.py"   # run as python3 <it>, as bulletin.py is
printf '#!/bin/sh\necho "$*" >> "%s/commits"\n' "$T" > "$T/kc"; chmod +x "$T/kc"
HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=false run
check "$(log | grep -c 'bulletin line not committed: no lighthouse/vault key')" 1 "no vault key: posted, not committed"
rm -f "$T/logs/health.last"
echo vault > "$(cfg_own lighthouse/vault)"
HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=false run
check "$(sed 's/ on [^ ]* (bin/ on <host> (bin/' "$T/commits" 2>/dev/null)" "vault -m Bulletin: false fails on <host> (bin/health) bulletin.md" \
  "committed through knowledge-commit in the named repo"
HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=false run
check "$(log | grep -c 'false: failing, already posted')" 1 "the same failure again: not posted twice"
check "$(grep -c . "$T/commits")" 1 "  and not committed twice"

# BSD date has -v, GNU date -d; each form fails cleanly on the other, so try BSD first.
dateoff() { date -v"$1" "$2" 2>/dev/null || date -d "${1%d} day" "$2"; }   # dateoff +1d +%F
echo "the overlay's case (ported from its test_hooks.sh at B9): two checkouts, its check, a bulletin"
# bin/health on scratch repos: a clean main fast-forwards, a dirty one is left; a failing check
# posts one bulletin line and commits it, the same failure again posts nothing, green clears it.
# The overlay is a config dir's regatta/overlay marker (its bootstrap.sh is the check; the core then
# wants its five keys, neutral here), the checkouts lighthouse/ff, the
# bulletin a stub that writes CLAUDE_BULLETIN as bulletin.py would.
HT="$T/health"; mkdir -p "$HT"
git init -q --bare "$HT/origin.git"
git clone -q "$HT/origin.git" "$HT/c" 2>/dev/null; git -C "$HT/c" checkout -q -b main
printf '#!/bin/sh\n[ -f "$(dirname "$0")/fail" ] && { echo "⚠ pre-push · differs" >&2; exit 1; }; echo ok\n' > "$HT/c/bootstrap.sh"
chmod +x "$HT/c/bootstrap.sh"; printf 'fail\n' > "$HT/c/.gitignore"
git -C "$HT/c" add -A && git -C "$HT/c" commit -qm one && git -C "$HT/c" push -q origin main 2>/dev/null
git clone -q "$HT/origin.git" "$HT/up" 2>/dev/null; echo x > "$HT/up/x"; git -C "$HT/up" add x && git -C "$HT/up" commit -qm two && git -C "$HT/up" push -q origin main 2>/dev/null
cp -R "$HT/c" "$HT/p"; echo dirty > "$HT/p/dirt"
printf '%s\n%s\n' "$HT/c" "$HT/p" > "$(cfg_own lighthouse/ff)"; echo vault > "$(cfg_own lighthouse/vault)"
export CLAUDE_BULLETIN="$HT/bulletin.md"
printf 'import os, sys\nline = "- " + " · ".join(sys.argv[2:])\nopen(os.environ["CLAUDE_BULLETIN"], "a").write(line + "\\n")\nprint(line)\n' > "$HT/bulletin.py"
HTC="$T/hconfig"; cp -R "$REGATTA_CONFIG" "$HTC"; mkdir -p "$HTC/regatta"; echo "$HT/c" > "$HTC/regatta/overlay"
echo Owner > "$HTC/regatta/owner"; : > "$HTC/regatta/guarded"; : > "$HTC/regatta/orca-deny"; echo "$T/usage" > "$HTC/regatta/log-dir"; echo "$HOME/projects" > "$HTC/regatta/projects"
hrun() { HEALTH_CANARY="${HRUN_CANARY:-off}" HEALTH_RCB="${HRUN_RCB:-off}" HEALTH_TCC="${HRUN_TCC:-off}" HEALTH_TEND="${HRUN_TEND:-off}" REGATTA_CONFIG="$HTC" HEALTH_BULLETIN_CMD="$HT/bulletin.py" HEALTH_LOG_DIR="$HT/log" HEALTH_COMMIT="$HT/commit" "$HB"; }
printf '#!/bin/sh\necho "$*" >> "%s/commits"\n' "$HT" > "$HT/commit"; chmod +x "$HT/commit"
lastrun() { awk '/^== /{b=""} {b=b $0 "\n"} END{printf "%s", b}' "$HT/log/health.log"; }   # the last pass's lines, however many steps it logs
nb=$(grep -c '^- ' "$CLAUDE_BULLETIN" 2>/dev/null || echo 0)
hrun; check $? 0 "a green check exits 0"
check "$(git -C "$HT/c" log -1 --format=%s)" two "  a clean main is fast-forwarded to origin"
check "$(git -C "$HT/p" log -1 --format=%s)" one "  a dirty one is left where it was"
check "$(grep -c '^- ' "$CLAUDE_BULLETIN" 2>/dev/null || echo 0)" "$nb" "  and nothing is posted"
touch "$HT/c/fail"; hrun; check $? 1 "a failing check exits 1"
check "$(grep -c 'bin/health' "$CLAUDE_BULLETIN")" 1 "  posts one bulletin line"
grep -q 'pre-push - differs' "$CLAUDE_BULLETIN"; check $? 0 "  naming the failure, its · made safe"
check "$(wc -l < "$HT/commits" | tr -d ' ')" 1 "  and commits the bulletin once"
hrun; check "$(grep -c 'bin/health' "$CLAUDE_BULLETIN")" 1 "the same failure again posts nothing"
rm "$HT/c/fail"; hrun; [ -f "$HT/log/health.last" ]; check $? 1 "green again clears what was posted"
touch "$HT/c/fail"; hrun; check "$(grep -c 'bin/health' "$CLAUDE_BULLETIN")" 2 "  so the next failure posts again"
touch -t "$(dateoff -8d +%Y%m%d%H%M)" "$HT/log/health.last"; hrun
check "$(grep -c 'bin/health' "$CLAUDE_BULLETIN")" 3 "a failure older than the bulletin's week is posted again"
printf '#!/bin/sh\n[ -n "$BOOTSTRAP_UNATTENDED" ] && echo ok || exit 1\n' > "$HT/c/bootstrap.sh"
rm "$HT/c/fail"; hrun; check $? 0 "  the check runs unattended (it skips what launchd cannot read)"
printf '#!/bin/sh\necho "app: main +1 from origin"\n' > "$HT/tend"; chmod +x "$HT/tend"
# hrun passes HEALTH_TEND=off whatever the shell exports (HRUN_TEND=on to test it): the suite never runs the real bin/tend, which would tend the real repos.
grep -qF 'TEND="${HEALTH_TEND:-on}"' "$HB"; check $? 0 "the tend is on by default (E2, R5 clean on the always-on Mac, 2026-10-05)"
HEALTH_TEND_CMD="$HT/tend" hrun; lastrun | grep -q "^tend: off"; check $? 0 "  HEALTH_TEND=off switches it off"
grep -q "app: main" "$HT/log/health.log"; check $? 1 "  and bin/tend is not run"
HRUN_TEND=on HEALTH_TEND_CMD="$HT/tend" hrun; lastrun | grep -q "^  app: main +1 from origin$"; check $? 0 "  on: it runs after the fast-forward, its lines in the log"
printf '#!/bin/sh\necho "FAILED app: exit 1: boom"\necho "FAILED tend: app"\nexit 1\n' > "$HT/tend-bad"; chmod +x "$HT/tend-bad"
nb=$(grep -c 'bin/tend fails' "$CLAUDE_BULLETIN" 2>/dev/null); nb=${nb:-0}; : > "$HT/commits"  # grep -c prints 0 and exits 1: never `|| echo 0`
HRUN_TEND=on HEALTH_TEND_CMD="$HT/tend-bad" hrun
check "$(grep -c 'bin/tend fails' "$CLAUDE_BULLETIN")" "$((nb + 1))" "  a tend that fails is posted, not only logged"
grep -q 'bin/tend fails.*not tended: app' "$CLAUDE_BULLETIN"; check $? 0 "  naming the repo"
check "$(wc -l < "$HT/commits" | tr -d ' ')" 1 "  and the bulletin committed"
HRUN_TEND=on HEALTH_TEND_CMD="$HT/tend-bad" hrun
check "$(grep -c 'bin/tend fails' "$CLAUDE_BULLETIN")" "$((nb + 1))" "  the same failure the next day posts nothing"
HRUN_TEND=on HEALTH_TEND_CMD="$HT/tend" hrun; [ -f "$HT/log/health.last.tend" ]; check $? 1 "  a clean tend clears it"
# the privacy survey (docs/record/tcc-one-identity-2026-10-18.md): hrun keeps it off, as the tend, unless
# HRUN_TCC=on with HEALTH_TCC_CMD standing in for `rc-hosts --tcc-survey --health` (the real one reads this Mac's log)
grep -qF 'TCC="${HEALTH_TCC:-on}"' "$HB"; check $? 0 "the privacy survey is on by default"
printf '#!/bin/sh\necho "  REFUSED  privacy: refused to a versioned claude in 24 h (here):"\necho "              13 FileProviderDomain denied/user-consent REAL  <home>/.local/share/claude/versions/<v>  last x  2.1.302"\necho "               2 SystemPolicyAllFiles denied/no-record REAL  <home>/.bun/bin/bun  last x  2.1.302"\nexit 1\n' > "$HT/tcc-bad"; chmod +x "$HT/tcc-bad"
printf '#!/bin/sh\necho "  ok       privacy: nothing refused"\n' > "$HT/tcc-ok"; chmod +x "$HT/tcc-ok"
nb=$(grep -c 'a claude without claude-host fails' "$CLAUDE_BULLETIN" 2>/dev/null); nb=${nb:-0}; : > "$HT/commits"
HRUN_TCC=on HEALTH_TCC_CMD="$HT/tcc-bad" hrun
check "$(grep -c 'a claude without claude-host fails' "$CLAUDE_BULLETIN")" "$((nb + 1))" "a privacy refusal to a versioned claude is posted"
grep -q 'refused to a versioned claude: FileProviderDomain, SystemPolicyAllFiles' "$CLAUDE_BULLETIN"; check $? 0 "  naming the services, without counts"
HRUN_TCC=on HEALTH_TCC_CMD="$HT/tcc-bad" hrun
check "$(grep -c 'a claude without claude-host fails' "$CLAUDE_BULLETIN")" "$((nb + 1))" "  the same services the next day post nothing"
HRUN_TCC=on HEALTH_TCC_CMD="$HT/tcc-ok" hrun; [ -f "$HT/log/health.last.tcc" ]; check $? 1 "  a clean survey clears it"
printf '#!/bin/sh\necho "  REFUSED  privacy: refused to a versioned claude or a job Orca started in 24 h (here):"\necho "               9 FileProviderDomain denied/no-record REAL  via Orca: <home>/.local/share/claude/versions/<v>  last x  Orca"\nexit 1\n' > "$HT/tcc-orca"; chmod +x "$HT/tcc-orca"
HRUN_TCC=on HEALTH_TCC_CMD="$HT/tcc-ok" hrun
nb=$(grep -c 'a claude without claude-host fails' "$CLAUDE_BULLETIN" 2>/dev/null); nb=${nb:-0}
HRUN_TCC=on HEALTH_TCC_CMD="$HT/tcc-orca" hrun
check "$(grep -c 'a claude without claude-host fails' "$CLAUDE_BULLETIN")" "$((nb + 1))" "a refusal charged to Orca for a job it started is posted"
grep -q 'refused to a versioned claude: FileProviderDomain (some charged to Orca: a job it started without claude-host)' "$CLAUDE_BULLETIN"; check $? 0 "  saying it was Orca's, so the fix is the Orca road (S3), not claude-host"
HRUN_TCC=on HEALTH_TCC_CMD="$HT/tcc-ok" hrun
# the Remote Control hosts (2026-10-23): HEALTH_RCB_CMD stands in for `rc-hosts --broken` (the real one reads this Mac's hosts)
grep -qF 'RCB="${HEALTH_RCB:-on}"' "$HB"; check $? 0 "the Remote Control hosts' line is on by default"
printf '#!/bin/sh\necho "  FAIL     film · buildbox: broken: its claude 2.1.304 was removed; new sessions fail — the hourly --reap restarts it once no session is busy; now: rc-hosts --reap --only film"\nexit 3\n' > "$HT/rcb-bad"; chmod +x "$HT/rcb-bad"
printf '#!/bin/sh\necho "  FAIL     film · buildbox: broken: its claude (version unknown) was removed; new sessions fail"\nexit 3\n' > "$HT/rcb-unknown"; chmod +x "$HT/rcb-unknown"
printf '#!/bin/sh\necho "Traceback (most recent call last):" >&2\nexit 1\n' > "$HT/rcb-crash"; chmod +x "$HT/rcb-crash"
printf '#!/bin/sh\necho "  ok       every host'"'"'s claude is still installed"\n' > "$HT/rcb-ok"; chmod +x "$HT/rcb-ok"
nb=$(grep -c 'a Remote Control host fails' "$CLAUDE_BULLETIN" 2>/dev/null); nb=${nb:-0}; : > "$HT/commits"
HRUN_RCB=on HEALTH_RCB_CMD="$HT/rcb-bad" hrun
check "$(grep -c 'a Remote Control host fails' "$CLAUDE_BULLETIN")" "$((nb + 1))" "a host whose claude was deleted under it is posted"
grep -q 'new sessions fail: film - buildbox (2.1.304)' "$CLAUDE_BULLETIN"; check $? 0 "  naming the host and its version, its · made safe"
HRUN_RCB=on HEALTH_RCB_CMD="$HT/rcb-bad" hrun
check "$(grep -c 'a Remote Control host fails' "$CLAUDE_BULLETIN")" "$((nb + 1))" "  the same host the next day posts nothing"
HRUN_RCB=on HEALTH_RCB_CMD="$HT/rcb-ok" hrun; [ -f "$HT/log/health.last.rc" ]; check $? 1 "  every host healthy clears it"
HRUN_RCB=on HEALTH_RCB_CMD="$HT/rcb-unknown" hrun
grep -q 'new sessions fail: film - buildbox (version unknown) ' "$CLAUDE_BULLETIN"; check $? 0 "  an unknown version reads (version unknown), parentheses balanced"
HRUN_RCB=on HEALTH_RCB_CMD="$HT/rcb-ok" hrun
nd=$(grep -c 'deleted under it' "$CLAUDE_BULLETIN")
HRUN_RCB=on HEALTH_RCB_CMD="$HT/rcb-crash" hrun
grep -q 'rc-hosts --broken could not tell (exit 1)' "$CLAUDE_BULLETIN"; check $? 0 "a crash (exit 1) is posted as could not tell"
check "$(grep -c 'deleted under it' "$CLAUDE_BULLETIN")" "$nd" "  never as a deleted claude"

echo "the vendor CLIs' session hooks (vendor-hooks-gated, 2026-11-07)"
# HEALTH_SESSIONS_CMD stands in for `vendor-hooks sessions` (the real one reads this Mac's sheep and hooks files)
grep -qF 'SESSIONS="${HEALTH_SESSIONS:-on}"' "$HB"; check $? 0 "the sessions line is on by default"
printf '#!/bin/sh\necho "FAIL /h/.codex/hooks.json: never hooked — its sessions do not report; run /c/modules/keel/bin/sheep gate (or vendor-hooks apply)"\necho "FAIL /h/.gemini/config/hooks.json: never hooked — its sessions do not report; run /c/modules/keel/bin/sheep gate (or vendor-hooks apply)"\nexit 3\n' > "$HT/ss-dark"
printf '#!/bin/sh\necho "ok  sessions: no vendor hooks file reads never hooked"\n' > "$HT/ss-ok"
printf '#!/bin/sh\necho "--  sessions: no gate here — this node serves confidential scope sec: its sessions stay here"\n' > "$HT/ss-refused"
printf '#!/bin/sh\necho "--  sessions: could not tell — sheep check printed no summary"\nexit 2\n' > "$HT/ss-unknown"
chmod +x "$HT/ss-dark" "$HT/ss-ok" "$HT/ss-refused" "$HT/ss-unknown"
nb=$(grep -c "a vendor CLI's session hooks fails" "$CLAUDE_BULLETIN" 2>/dev/null); nb=${nb:-0}; : > "$HT/commits"
HEALTH_SESSIONS=on HEALTH_SESSIONS_CMD="$HT/ss-dark" hrun
check "$(grep -c "a vendor CLI's session hooks fails" "$CLAUDE_BULLETIN")" "$((nb + 1))" "a vendor hooks file never hooked is posted"
grep -q '/h/.codex/hooks.json, /h/.gemini/config/hooks.json never hooked, so its sessions do not report — run keel.s sheep gate' "$CLAUDE_BULLETIN"; check $? 0 "  naming both files and sheep gate"
check "$(wc -l < "$HT/commits" | tr -d ' ')" 1 "  and the bulletin committed"
HEALTH_SESSIONS=on HEALTH_SESSIONS_CMD="$HT/ss-dark" hrun
check "$(grep -c "a vendor CLI's session hooks fails" "$CLAUDE_BULLETIN")" "$((nb + 1))" "  the same files the next day post nothing"
lastrun | grep -q "^  FAIL /h/.codex/hooks.json: never hooked"; check $? 0 "  its lines in the log"
HEALTH_SESSIONS=on HEALTH_SESSIONS_CMD="$HT/ss-ok" hrun; [ -f "$HT/log/health.last.sessions" ]; check $? 1 "  the gate run clears it"
HEALTH_SESSIONS=on HEALTH_SESSIONS_CMD="$HT/ss-refused" hrun; [ -f "$HT/log/health.last.sessions" ]; check $? 1 "a gate refused here (a confidential node) posts nothing"
check "$(grep -c "a vendor CLI's session hooks fails" "$CLAUDE_BULLETIN")" "$((nb + 1))" "  …no new line"
HEALTH_SESSIONS=on HEALTH_SESSIONS_CMD="$HT/ss-dark" hrun; nb2=$(grep -c "a vendor CLI's session hooks fails" "$CLAUDE_BULLETIN")
HEALTH_SESSIONS=on HEALTH_SESSIONS_CMD="$HT/ss-unknown" hrun
lastrun | grep -q '^sessions: could not tell (exit 2) — skipped'; check $? 0 "a verdict that could not tell is skipped in one line"
check "$(grep -c "a vendor CLI's session hooks fails" "$CLAUDE_BULLETIN")" "$nb2" "  …posting nothing"
[ -f "$HT/log/health.last.sessions" ]; check $? 0 "  …and the posted dark file's state stays"
HEALTH_SESSIONS=on HEALTH_SESSIONS_CMD="$HT/ss-dark" hrun
check "$(grep -c "a vendor CLI's session hooks fails" "$CLAUDE_BULLETIN")" "$nb2" "  the same dark files after it post nothing again"
HEALTH_SESSIONS=on HEALTH_SESSIONS_CMD="$HT/ss-ok" hrun
hrun; lastrun | grep -q "^sessions: off"; check $? 0 "HEALTH_SESSIONS=off switches it off"

echo "the start-path canary's line (orca-launcher S7, 2026-10-26)"
# HEALTH_CANARY_CMD stands in for `clock canary check --json` (the real one reads this Mac's Orca and its beat files)
grep -qF 'CANARY="${HEALTH_CANARY:-on}"' "$HB"; check $? 0 "the canary's line is on by default"
printf '%s' '{"fails": 2, "host": "h", "findings": [{"level": "FAIL", "text": "canary orca: no beat in its window \u2014 the last was 2026-10-26 01:00, 130 min ago (window 90 min)"}, {"level": "FAIL", "text": "canary orca@acct-a: its beat file cannot be read (boom)"}, {"level": "ok", "text": "canary other: last beat 2026-10-26 02:00, 10 min ago (window 90 min)"}, {"level": "NOTE", "text": "canary: no more"}]}' > "$HT/canary-bad.json"
printf '#!/bin/sh\ncat "%s"\nexit 1\n' "$HT/canary-bad.json" > "$HT/canary-bad"; chmod +x "$HT/canary-bad"
printf '#!/bin/sh\necho %s\nexit 0\n' "'"'{"fails": 0, "host": "h", "findings": [{"level": "ok", "text": "canary orca: last beat now"}]}'"'" > "$HT/canary-ok"; chmod +x "$HT/canary-ok"
printf '#!/bin/sh\necho "clock: boom" >&2\nexit 2\n' > "$HT/canary-crash"; chmod +x "$HT/canary-crash"
printf '#!/bin/sh\necho "not json"\nexit 1\n' > "$HT/canary-garbled"; chmod +x "$HT/canary-garbled"
nb=$(grep -c "canary fails on" "$CLAUDE_BULLETIN" 2>/dev/null); nb=${nb:-0}; : > "$HT/commits"
HRUN_CANARY=on HEALTH_CANARY_CMD="$HT/canary-bad" hrun
check "$(grep -c "canary fails on" "$CLAUDE_BULLETIN")" "$((nb + 1))" "a canary beat outside its window is posted"
grep -q 'first turn: orca, orca@acct-a ' "$CLAUDE_BULLETIN"; check $? 0 "  naming the beats"
grep -q '130 min' "$CLAUDE_BULLETIN"; check $? 1 "  without the minutes, which move daily"
lastrun | grep -q '^  FAIL canary orca: no beat in its window'; check $? 0 "  and the check's own lines are in the log"
check "$(wc -l < "$HT/commits" | tr -d ' ')" 1 "  the bulletin committed once"
HRUN_CANARY=on HEALTH_CANARY_CMD="$HT/canary-bad" hrun
check "$(grep -c "canary fails on" "$CLAUDE_BULLETIN")" "$((nb + 1))" "  the same beats the next day post nothing"
HRUN_CANARY=on HEALTH_CANARY_CMD="$HT/canary-ok" hrun; [ -f "$HT/log/health.last.canary" ]; check $? 1 "  every beat inside its window clears it"
HRUN_CANARY=on HEALTH_CANARY_CMD="$HT/canary-crash" hrun
grep -q 'clock canary check could not tell (exit 2)' "$CLAUDE_BULLETIN"; check $? 0 "a crash (exit 2) is posted as could not tell"
lastrun | grep -q '^  clock: boom'; check $? 0 "  its stderr in the log"
HRUN_CANARY=on HEALTH_CANARY_CMD="$HT/canary-garbled" hrun
grep -q 'clock canary check could not tell (exit 1)' "$CLAUDE_BULLETIN"; check $? 0 "a failing exit with no readable finding is could not tell, never a silent pass"
printf '#!/bin/sh\necho "a banner"\nexit 0\n' > "$HT/canary-garbled0"; chmod +x "$HT/canary-garbled0"
HRUN_CANARY=on HEALTH_CANARY_CMD="$HT/canary-garbled0" hrun
grep -q 'clock canary check could not tell (exit 0)' "$CLAUDE_BULLETIN"; check $? 0 "  so is exit 0 with no findings: it clears nothing"
[ -f "$HT/log/health.last.canary" ]; check $? 0 "  the posted state kept"
touch "$HOME/.studio-brake"
HRUN_CANARY=on HEALTH_CANARY_CMD="$HT/canary-bad" hrun; lastrun | grep -q '^canary: not read — the studio brake holds'; check $? 0 "the studio brake: the canary is not read (no beat fires under it)"
rm -f "$HOME/.studio-brake"
HRUN_CANARY=on hrun; lastrun | grep -q "^canary: wharf-runs' clock not installed"; check $? 0 "a Mac without wharf-runs' clock: one line, skipped"
hrun; lastrun | grep -q '^canary: off'; check $? 0 "HEALTH_CANARY=off switches it off"

echo "the serve agent's line (skipper-resilience, the watch, 2026-10-22)"
HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^orca: no serve agent here (org.regatta.orca-serve) — skipped$')" 1 "no serve agent's plist here: one line, skipped"
LA="$T/home"; LA="$LA/Library/LaunchAgents"   # the moved HOME's: the real one is never read
mkdir -p "$LA" "$(cfg_own wharf-runs)"
echo serve.example > "$(cfg_own wharf-runs/serve-label)"
touch "$LA/serve.example.plist"
# launchctl print's shape: a running service has a `pid = N` line, a stopped one none
cat > "$T/lctl-up" <<STUB
#!/bin/sh
echo "\$*" >> "$T/lctl.args"
printf 'gui/501/serve.example = {\n\tactive count = 1\n\tstate = running\n\tpid = 4242\n}\n'
STUB
cat > "$T/lctl-down" <<STUB
#!/bin/sh
printf 'gui/501/serve.example = {\n\tstate = not running\n\tlast exit code = 1\n}\n'
STUB
cat > "$T/orca-ok" <<STUB
#!/bin/sh
echo "\$*" >> "$T/orca.args"
echo '{"ok": true, "result": {"runs": []}}'
STUB
cat > "$T/orca-bad" <<STUB
#!/bin/sh
echo "\$*" >> "$T/orca.args"
echo '{"ok": false, "error": {"message": "no runtime"}}'; exit 1
STUB
chmod +x "$T/lctl-up" "$T/lctl-down" "$T/orca-ok" "$T/orca-bad"
: > "$T/commits"; : > "$T/orca.args"
orun() { HEALTH_LAUNCHCTL_CMD="$T/$1" HEALTH_ORCA_CMD="$T/$2" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run; }
orun lctl-up orca-ok
check "$(log | grep -c '^orca: serve.example pid 4242, run-list answers$')" 1 "a live pid and a run-list that answers: one line"
check "$(cat "$T/lctl.args")" "print gui/$(id -u)/serve.example" "  launchd asked for the label wharf-runs/serve-label names"
check "$(cat "$T/orca.args")" "orchestration run-list --limit 1 --json" "  and Orca only for a list"
check "$(grep -c . "$T/commits")" 0 "  nothing posted"
: > "$T/orca.args"
orun lctl-down orca-ok
check "$(log | grep -c '^orca: the serve agent serve.example has no process')" 1 "no pid: said in the log"
check "$(log | grep -c "^- posted: --post Orca's serve agent fails on")" 1 "  and posted"
check "$(grep -c . "$T/commits")" 1 "  and committed"
check "$(grep -c . "$T/orca.args")" 0 "  Orca is not asked while the agent has no process"
orun lctl-down orca-ok
check "$(log | grep -c "Orca's serve agent: failing, already posted")" 1 "the same the next day: posted once"
check "$(grep -c . "$T/commits")" 1 "  not committed twice"
orun lctl-up orca-bad
check "$(log | grep -c '^orca: the serve agent serve.example runs but orca run-list does not answer (pid 4242)$')" 1 "a pid with no answer from run-list is a failure too"
check "$(grep -c . "$T/commits")" 2 "  posted as a new one"
orun lctl-up orca-ok
[ -f "$T/logs/health.last.orca" ]; check $? 1 "serving again clears what was posted"
check "$(log | tail -2 | tr '\n' ' ')" "ok rc=0 " "the agent's line never changes the pass's exit"
HEALTH_ORCA=off HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^orca: off')" 1 "HEALTH_ORCA=off switches it off"
grep -qF 'ORCA="${HEALTH_ORCA:-on}"' "$HB"; check $? 0 "  it is on by default"
rm -f "$(cfg_own wharf-runs/serve-label)" "$LA/serve.example.plist"

echo "free disk (2026-10-25): df stubbed at 200, 80 and 30 GB free; du at a tree holding Chrome's clones"
# df -Pk's two lines with DF_FREE GB available; du's "<KiB>\t<path>" lines for a volume /V shaped as
# the always-on Mac's was: the sample library, the Drive cache and Movies, beside 1.4 TB of clones that free nothing.
printf '#!/bin/sh\necho "Filesystem 1024-blocks Used Available Capacity Mounted on"\necho "/dev/disk9 2000000000 1 $((DF_FREE * 1048576)) 99%% /V"\n' > "$T/df"
printf '#!/bin/sh\necho "Filesystem Size Used Avail"\necho "/dev/disk9 2T 2T -"\n' > "$T/df-odd"
cat > "$T/du" <<'SH'
#!/bin/sh
G=1048576
for e in "576 /V/Library/Application Support/Superior Drummer" "580 /V/Library/Application Support" "600 /V/Library" \
         "417 /V/people/u/Movies" "500 /V/people/u/Library/SyncCache" "520 /V/people/u/Library" "950 /V/people/u" "960 /V/people" \
         "1400 /V/private/var/folders/ab/cd/X" "1401 /V/private/var/folders/ab/cd" "1401 /V/private/var/folders/ab" \
         "1402 /V/private/var/folders" "1405 /V/private/var" "1406 /V/private" "2966 /V"; do
  printf '%s\t%s\n' "$(( ${e%% *} * G ))" "${e#* }"
done
[ -z "${DU_DENY:-}" ] || { echo "du: /V/people/u/Library/Sealed: Operation not permitted" >&2; exit 1; }
SH
chmod +x "$T/df" "$T/df-odd" "$T/du"
drun() { DF_FREE=$1 HEALTH_DISK=on HEALTH_DISK_VOL=/V HEALTH_DF_CMD="${DRUN_DF:-$T/df}" HEALTH_DU_CMD="$T/du" HEALTH_ORCA=off \
  HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run; }
grep -qF 'DISK="${HEALTH_DISK:-on}"' "$HB"; check $? 0 "the free-disk line is on by default"
rm -f "$T/logs/health.last.disk"; : > "$T/commits"
drun 200
check "$(log | grep '^disk:')" "disk: 200 GB free on /V" "200 GB free: ok"
drun 80
check "$(log | grep '^disk:')" "disk: warn 80 GB free on /V (warn under 100 GB)" "80 GB free: a warn"
check "$(log | grep -c '^- posted:')" 0 "  logged, not posted"
drun 30
check "$(log | grep '^disk:')" "disk: FAIL 30 GB free on /V (fail under 50 GB, warn under 100)" "30 GB free: a fail"
check "$(log | grep '^  [0-9]* GB  ' | tr '\n' '|')" "  576 GB  /V/Library/Application Support/Superior Drummer|  500 GB  /V/people/u/Library/SyncCache|  417 GB  /V/people/u/Movies|" \
  "  the three biggest folders, drilled past /people and /Library"
check "$(log | grep -c '/V/private')" 0 "  the clones left out, and taken out of their parents' totals"
check "$(log | grep -c '^- posted: --post free disk fails on .* under 50 GB free on /V; biggest folders: /V/Library/Application Support/Superior Drummer; /V/people/u/Library/SyncCache; /V/people/u/Movies')" 1 \
  "  posted to the bulletin, naming them"
check "$(grep -c . "$T/commits")" 1 "  and committed"
check "$(log | tail -2 | tr '\n' ' ')" "ok rc=0 " "  the disk never changes the pass's exit"
drun 29
check "$(log | grep -c 'free disk: failing, already posted')" 1 "a day later at 29 GB: the same post, not repeated"
drun 80
check "$(log | grep -c '^- posted:')" 0 "back over 50 GB, a warn keeps what was posted"
drun 30
check "$(log | grep -c 'free disk: failing, already posted')" 1 "  so a disk hovering at 50 GB posts once"
drun 200
[ -f "$T/logs/health.last.disk" ]; check $? 1 "room again clears what was posted"
DU_DENY=1 drun 30
check "$(log | grep -c '^  du could not read 1 folders (first: /V/people/u/Library/Sealed)')" 1 "du denied a folder (launchd, no Full Disk Access): said in one line"
check "$(log | grep -c '^- posted: .*(du could not read some folders)')" 1 "  and in the post"
rm -f "$T/logs/health.last.disk"
grep -qF '["du", "-x", "-k", "-d", "6"]' "$HB"; check $? 0 "the real du: -x (one volume), -k (KiB), -d 6 (reaches the clones' X folders)"
HEALTH_DU_CMD=/nonexistent/du DF_FREE=30 HEALTH_DISK=on HEALTH_DISK_VOL=/V HEALTH_DF_CMD="$T/df" HEALTH_ORCA=off \
  HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^  du could not run:')" 1 "a du that cannot run: one line, no traceback"
check "$(log | grep -c Traceback)" 0 "  none"
rm -f "$T/logs/health.last.disk"
DRUN_DF="$T/df-odd" drun 0
check "$(log | grep '^disk:')" "disk: df -Pk /V could not tell — skipped" "a df line it cannot read: skipped in one line"
HEALTH_CHECK_CMD=true run
check "$(log | grep '^disk:')" "disk: off (DISK in bin/health)" "HEALTH_DISK=off switches it off"

echo "kernel-leak watch (2026-11-01): zprint stubbed; under, warn and alarm; absent; a zone missing"
# A stub zprint printing zprint's real two header lines and one row for the zone asked, with the in-use
# count (column 7) from KZ_<zone's first word>: DATA for data.kalloc.1024, SHARED for data_shared.kalloc.1024.
# A variable unset means the OS has no such zone: nothing printed, as the real one does. The size columns
# are 0, as a non-root user sees them.
cat > "$T/zprint" <<'SH'
#!/bin/sh
case "$1" in data.kalloc.1024) n=${KZ_DATA-};; data_shared.kalloc.1024) n=${KZ_SHARED-};; *) n=;; esac
[ -n "$n" ] || exit 0
printf '                            elem         cur         max        cur         max         cur  alloc  alloc    \n'
printf 'zone name                   size        size        size      #elts       #elts       inuse   size  count    \n'
printf -- '-------------------------------------------------------------------------------------------------------------\n'
printf '%-27s %4d %10s %10s %10d %10d %10d %6s %6d\n' "$1" 1024 0K 0K 0 0 "$n" 0K 0
SH
chmod +x "$T/zprint"
# GiB -> in-use count of 1 KiB elements: 1 GiB = 1048576
krun() { HEALTH_KALLOC=on HEALTH_ZPRINT_CMD="${KRUN_ZP:-$T/zprint}" HEALTH_ORCA=off \
  HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run; }
grep -qF 'KALLOC="${HEALTH_KALLOC:-on}"' "$HB"; check $? 0 "the kernel-leak line is on by default"
rm -f "$T/logs/health.last.kalloc"; : > "$T/commits"
KZ_DATA=3273 KZ_SHARED=0 krun
check "$(log | grep '^kalloc:')" "kalloc: 3.2 MiB wired in kalloc.1024 (3273 in data.kalloc.1024, 0 in data_shared.kalloc.1024)" "3273 elements: under the warn line, the size in MiB"
check "$(log | grep -c '^- posted:')" 0 "  nothing posted"
KZ_DATA=1048576 KZ_SHARED=524288 krun   # 1 GiB + 0.5 GiB
check "$(log | grep '^kalloc:')" "kalloc: 1.50 GiB wired in kalloc.1024 (1048576 in data.kalloc.1024, 524288 in data_shared.kalloc.1024)" "the two zones are summed: 1.5 GiB, under"
KZ_DATA=2097152 KZ_SHARED=1 krun   # 2 GiB and a KiB: the warn line is the line
check "$(log | grep '^kalloc:')" "kalloc: warn 2.00 GiB wired in kalloc.1024 (2097152 in data.kalloc.1024, 1 in data_shared.kalloc.1024; warn at 2 GiB, alarm at 4)" "2 GiB: a warn"
check "$(log | grep -c '^- posted:')" 0 "  logged, not posted"
KZ_SHARED=3000000 KZ_DATA=1000000 krun   # 3.8 GiB: still a warn
check "$(log | grep -c '^kalloc: warn 3.81 GiB')" 1 "3.8 GiB, summed from the two zones: still a warn"
KZ_DATA=4194304 krun   # data.kalloc.1024 alone, the OS has no shared zone: 4 GiB
check "$(log | grep '^kalloc:')" "kalloc: ALARM 4.00 GiB wired in kalloc.1024 (4194304 in data.kalloc.1024; alarm at 4 GiB, warn at 2)" "4 GiB, one zone only (the other absent on this OS): an alarm"
check "$(log | grep -c '^- posted: --post kernel memory (kalloc.1024) fails on .* is at or over 4 GiB, as the macOS 26 script-chain leak did')" 1 "  posted to the bulletin"
check "$(grep -c . "$T/commits")" 1 "  and committed"
check "$(log | tail -2 | tr '\n' ' ')" "ok rc=0 " "  the watch never changes the pass's exit"
KZ_DATA=5000000 krun
check "$(log | grep -c 'kernel memory (kalloc.1024): failing, already posted')" 1 "a day later at 4.8 GiB: the same post, not repeated"
KZ_DATA=2500000 krun
check "$(log | grep -c '^- posted:')" 0 "back under 4 GiB, a warn keeps what was posted"
KZ_DATA=5000000 krun
check "$(log | grep -c 'kernel memory (kalloc.1024): failing, already posted')" 1 "  so a Mac hovering at 4 GiB posts once"
KZ_DATA=3273 krun
check "$([ -f "$T/logs/health.last.kalloc" ] && echo 0 || echo 1)" 1 "under the warn line again clears what was posted"
echo 1 > "$(cfg_own lighthouse/kalloc-warn-gb)"; echo 1.5 > "$(cfg_own lighthouse/kalloc-alarm-gb)"
KZ_DATA=1048576 krun
check "$(log | grep '^kalloc:' | cut -c1-12)" "kalloc: warn" "thresholds from the config keys: 1 GiB is a warn at warn 1"
KZ_DATA=1572864 krun
check "$(log | grep '^kalloc:')" "kalloc: ALARM 1.50 GiB wired in kalloc.1024 (1572864 in data.kalloc.1024; alarm at 1.5 GiB, warn at 1)" "  and 1.5 GiB an alarm at alarm 1.5 (decimals allowed)"
rm -f "$T/logs/health.last.kalloc"
printf 'lots\n' > "$(cfg_own lighthouse/kalloc-warn-gb)"; printf '0\n' > "$(cfg_own lighthouse/kalloc-alarm-gb)"
KZ_DATA=2097152 krun
check "$(log | grep '^kalloc:' | cut -c1-12)" "kalloc: warn" "a key that is no positive number: the default (2 GiB warn)"
check "$(log | grep -c 'warn at 2 GiB, alarm at 4)')" 1 "  and the line names both defaults"
rm -f "$(cfg_own lighthouse/kalloc-warn-gb)" "$(cfg_own lighthouse/kalloc-alarm-gb)" "$T/logs/health.last.kalloc"
KZ_DATA= KZ_SHARED= krun
check "$(log | grep '^kalloc:')" "kalloc: n/a — neither zone (data.kalloc.1024 data_shared.kalloc.1024) is in zprint here" "neither zone in zprint: one n/a line"
check "$(log | tail -1)" "rc=0" "  never a failure"
KRUN_ZP=/nonexistent/zprint krun
check "$(log | grep '^kalloc:')" "kalloc: n/a — no zprint here" "no zprint (Linux, CI): one n/a line"
check "$(log | grep -c Traceback):$(log | tail -1)" "0:rc=0" "  never a failure"
printf '#!/bin/sh\necho "zprint: could not open the kernel" >&2; exit 1\n' > "$T/zprint-bad"; chmod +x "$T/zprint-bad"
KRUN_ZP="$T/zprint-bad" krun
check "$(log | grep '^kalloc:')" "kalloc: not read — zprint data.kalloc.1024 exited 1; zprint data_shared.kalloc.1024 exited 1" "a zprint that fails is not an n/a: the watch is blind, said so"
check "$(log | grep -c '^  zprint: could not open the kernel$')" 2 "  zprint's own words in the log, indented"
check "$(log | grep -c '^- posted: --post the kernel-memory watch fails on .* the leak watch is blind (the zone and its exit are in health.log)')" 1 "  and posted like a failing check"
KRUN_ZP="$T/zprint-bad" krun
check "$(log | grep -c 'the kernel-memory watch: failing, already posted')" 1 "  once"
KZ_DATA=3273 krun
check "$([ -f "$T/logs/health.last.kalloc.blind" ] && echo 0 || echo 1)" 1 "a good reading clears the blind post"
printf '#!/bin/sh\nprintf "zone name   elem   inuse2   size\\n"\nprintf "data.kalloc.1024  1024  0  0\\n"\n' > "$T/zprint-moved"; chmod +x "$T/zprint-moved"
KRUN_ZP="$T/zprint-moved" krun
check "$(log | grep -c '^kalloc: not read — zprint data.kalloc.1024 has no inuse column; zprint data_shared.kalloc.1024 printed no row for the zone$')" 1 "a header with no inuse column: blind, not a 0 read from another column (the stub's one row is the other zone's)"
rm -f "$T/logs/health.last.kalloc.blind"
echo 5 > "$(cfg_own lighthouse/kalloc-warn-gb)"   # above the default alarm at 4: inverted
KZ_DATA=2097152 krun
check "$(log | grep -c '^kalloc: warn 2.00 GiB .*warn at 2 GiB, alarm at 4)')" 1 "warn set above alarm: both back to the defaults (2 GiB is a warn again)"
rm -f "$(cfg_own lighthouse/kalloc-warn-gb)" "$T/logs/health.last.kalloc"
printf '#!/bin/sh\n[ "$1" = data_shared.kalloc.1024 ] && exit 1\nexec "%s/zprint" "$1"\n' "$T" > "$T/zprint-half"; chmod +x "$T/zprint-half"
rm -f "$T/logs/health.last.kalloc" "$T/logs/health.last.kalloc.blind"
KZ_DATA=5242880 KRUN_ZP="$T/zprint-half" krun
check "$(log | grep -c '^kalloc: not read — zprint data_shared.kalloc.1024 exited 1 (read: 5242880 in data.kalloc.1024)$')" 1 "one zone failing: blind, with what did read named"
check "$(log | grep -c '^kalloc: ALARM 5.00 GiB')" 1 "  and the part-read sum over the alarm line still alarms"
KZ_DATA=3273 KRUN_ZP="$T/zprint-half" krun
check "$([ -f "$T/logs/health.last.kalloc" ] && echo 0 || echo 1)" 0 "  a part-read ok clears nothing"
rm -f "$T/logs/health.last.kalloc" "$T/logs/health.last.kalloc.blind"
echo 0 > "$(cfg_own lighthouse/kalloc-warn-gb)"
KZ_DATA=3273 krun
check "$(log | grep '^kalloc:')" "kalloc: 3.2 MiB wired in kalloc.1024 (3273 in data.kalloc.1024)" "a warn key of 0 is no threshold: the default holds, 3 MiB is under it"
echo 3 > "$(cfg_own lighthouse/kalloc-warn-gb)"; echo 1.5 > "$(cfg_own lighthouse/kalloc-alarm-gb)"
KZ_DATA=3273 krun
check "$(log | grep -c '^kalloc: thresholds 3/1.5 GiB ignored — warn must be under alarm')" 1 "warn 3 above alarm 1.5: said, and the defaults hold"
rm -f "$(cfg_own lighthouse/kalloc-warn-gb)" "$(cfg_own lighthouse/kalloc-alarm-gb)"
KZ_DATA=2097152 krun
check "$(log | grep -c '^kalloc: warn 2.00 GiB')" 1 "exactly 2 GiB is a warn (>=)"
# inuse is found by its header, not by position: a header with it third, and a different number in column 7
printf '#!/bin/sh\nprintf "zone name   elem   inuse   cur   size   count   max\\n"\nprintf "%%s  1024  4194304  99  99  99  99\\n" "$1"\n' > "$T/zprint-reordered"; chmod +x "$T/zprint-reordered"
rm -f "$T/logs/health.last.kalloc"
KRUN_ZP="$T/zprint-reordered" krun
check "$(log | grep -c '^kalloc: ALARM 8.00 GiB .*(4194304 in data.kalloc.1024, 4194304 in data_shared.kalloc.1024')" 1 "inuse read under its header (third here), not column 7"
rm -f "$T/logs/health.last.kalloc"
# a zero-padded count is a decimal, not an octal that bash refuses
printf '#!/bin/sh\nprintf "zone name elem inuse\\n"\nprintf "%%s 1024 0008\\n" "$1"\n' > "$T/zprint-padded"; chmod +x "$T/zprint-padded"
KRUN_ZP="$T/zprint-padded" krun
check "$(log | grep -c '^kalloc: 0.0 MiB wired in kalloc.1024 (8 in data.kalloc.1024, 8 in data_shared.kalloc.1024)')" 1 "a zero-padded count (0008) is read as 8"
# a row printed with a non-zero exit still counts
printf '#!/bin/sh\n"%s/zprint" "$1"; exit 3\n' "$T" > "$T/zprint-exit3"; chmod +x "$T/zprint-exit3"
rm -f "$T/logs/health.last.kalloc" "$T/logs/health.last.kalloc.blind"
KZ_DATA=5242880 KRUN_ZP="$T/zprint-exit3" krun
check "$(log | grep -c '^kalloc: ALARM 5.00 GiB')" 1 "a row with a non-zero exit still counts: the alarm fires"
check "$(log | grep -c '^kalloc: not read — zprint data.kalloc.1024 exited 3')" 1 "  and the exit is posted beside it"
# a zprint that does not answer: bounded, blind
printf '#!/bin/sh\nexec sleep 20\n' > "$T/zprint-hung"; chmod +x "$T/zprint-hung"
rm -f "$T/logs/health.last.kalloc" "$T/logs/health.last.kalloc.blind"
HEALTH_ZPRINT_TIMEOUT=1 KRUN_ZP="$T/zprint-hung" krun
check "$(log | grep -c '^kalloc: not read — zprint data.kalloc.1024 exited 124; zprint data_shared.kalloc.1024 exited 124$')" 1 "a zprint that does not answer in the time allowed: blind (124), the pass goes on"
check "$(log | tail -2 | tr '\n' ' ')" "ok rc=0 " "  and ends ok"
rm -f "$T/logs/health.last.kalloc.blind"
printf '#!/bin/sh\nkill -TERM $$\n' > "$T/zprint-segv"; chmod +x "$T/zprint-segv"
rm -f "$T/logs/health.last.kalloc.blind"
KRUN_ZP="$T/zprint-segv" krun
check "$(log | grep -c '^kalloc: not read — zprint data.kalloc.1024 exited 143;')" 1 "a zprint killed by a signal (TERM; a SEGV would write a crash report into the system's folder): 128+n as a shell reports it"
printf '#!/bin/sh\n[ "$1" = data.kalloc.1024 ] && printf "\\377 junk\\n" >&2\n"%s/zprint" "$1"\n' "$T" > "$T/zprint-bytes"; chmod +x "$T/zprint-bytes"
rm -f "$T/logs/health.last.kalloc.blind"
KZ_DATA=3273 HEALTH_ZPRINT_TIMEOUT=abc KRUN_ZP="$T/zprint-bytes" krun
check "$(log | grep -c '^kalloc: 3.2 MiB wired in kalloc.1024 (3273 in data.kalloc.1024')" 1 "a stray byte on stderr and a timeout that is no number: the reading is still taken (60 s)"
printf '#!/bin/sh\necho "zprint: not permitted" >&2\n' > "$T/zprint-mute"; chmod +x "$T/zprint-mute"
rm -f "$T/logs/health.last.kalloc.blind"
KRUN_ZP="$T/zprint-mute" krun
check "$(log | grep -c '^kalloc: not read — zprint data.kalloc.1024 printed no row and said something;')" 1 "no row, exit 0, but a complaint on stderr: blind, not an n/a"
check "$(log | grep -c '^  zprint: not permitted$')" 2 "  and the complaint is in the log"
check "$(find "$T/logs" -name 'health.kalloc.err*' | wc -l | tr -d ' ')" 0 "  zprint's stderr went to a file of this run's own, removed after"
printf '#!/bin/sh\nprintf "zone name   elem   inuse\\n"\nprintf " 12 %%s 1024 5242880\\n" "$1"\n' > "$T/zprint-lead"; chmod +x "$T/zprint-lead"
rm -f "$T/logs/health.last.kalloc.blind"
KRUN_ZP="$T/zprint-lead" krun
check "$(log | grep '^kalloc:')" "kalloc: not read — zprint data.kalloc.1024 printed no row for the zone; zprint data_shared.kalloc.1024 printed no row for the zone" "output but no row that starts with the zone (a moved layout): blind, not an n/a"
check "$(log | grep -c '^- posted: --post the kernel-memory watch fails on ')" 1 "  and posted"
printf '#!/bin/sh\nprintf "zone name   elem   inuse\\n"\ni=0; while [ $i -lt 3000 ]; do printf " %%5d %%s 1024 5242880\\n" $i "$1"; i=$((i + 1)); done\n' > "$T/zprint-big"; chmod +x "$T/zprint-big"
rm -f "$T/logs/health.last.kalloc.blind"
KRUN_ZP="$T/zprint-big" krun
check "$(log | grep '^kalloc:')" "kalloc: not read — zprint data.kalloc.1024 printed no row for the zone; zprint data_shared.kalloc.1024 printed no row for the zone" "a whole table (3000 rows, past a pipe's buffer) with no row for the zone: still blind, not an n/a"
KZ_DATA=3273 HEALTH_ZPRINT_TIMEOUT=5e8 krun
check "$(log | grep -c '^kalloc: 3.2 MiB wired in kalloc.1024 (3273 in data.kalloc.1024')" 1 "a timeout past a day (5e8 s, which poll() cannot take): 60 s, the reading taken"
HEALTH_ZPRINT_CMD= HEALTH_KALLOC=on HEALTH_ORCA=off HEALTH_CHECK_CMD=true run
check "$([ "$(log | grep -c '^kalloc: ')" -ge 1 ] && echo 0 || echo 1)" 0 "no override: the real zprint (a Mac) or the n/a line (Linux), a kalloc line either way, no failure"
check "$(log | tail -1)" "rc=0" "  the pass's exit unchanged"
HEALTH_CHECK_CMD=true run
check "$(log | grep '^kalloc:')" "kalloc: off (KALLOC in bin/health)" "HEALTH_KALLOC=off switches it off"

echo "process-memory watch: footprint, swap, warn/alarm/ok and independent blindness"
grep -qF 'PROCMEM="${HEALTH_PROCMEM:-on}"' "$HB"; check $? 0 "the footprint watch is on by default"
cat > "$T/top" <<'SH'
#!/bin/sh
[ "$*" = '-l 1 -o mem -n 20 -stats pid,command,mem' ] || exit 94
printf 'Processes: 300 total\nPID COMMAND MEM\n42 indexd %s\n84 Window Worker 200M\n' "${PM_MEM:-512M}"
[ -z "${PM_EXTRA:-}" ] || printf '%s\n' "$PM_EXTRA"
exit 0
SH
cat > "$T/swap" <<'SH'
#!/bin/sh
[ "$*" = vm.swapusage ] || exit 94
printf 'vm.swapusage: total = 8192.00M  used = 7065.60M  free = 1126.40M  (encrypted)\n'
SH
chmod +x "$T/top" "$T/swap"
pmrun() { HEALTH_PROCMEM=on HEALTH_TOP_CMD="${PMRUN_TOP:-$T/top}" HEALTH_SYSCTL_CMD="${PMRUN_SYSCTL:-$T/swap}" \
  HEALTH_ORCA=off HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run; }
rm -f "$T/logs/health.last.procmem" "$T/logs/health.last.procmem.blind"; : > "$T/commits"
pmrun
check "$(log | grep '^procmem:')" "procmem: 512.0 MiB footprint — indexd (pid 42; warn at 4 GiB, alarm at 8); swap 6.90 GiB used of 8.00 GiB" "footprint and swap used/total on one line (swap alone never alarms)"
PM_MEM=4096M+ pmrun
check "$(log | grep -c '^procmem: warn 4.00 GiB footprint — indexd (pid 42;')" 1 "4 GiB exactly is warn; M suffix and top's growth marker parsed"
check "$(log | grep -c '^- posted:')" 0 "  warn is logged only"
PM_MEM=8G pmrun
check "$(log | grep -c '^procmem: ALARM 8.00 GiB footprint — indexd (pid 42;')" 1 "8 GiB exactly is alarm"
check "$(log | grep -c '^- posted: --post process memory fails on .*indexd (pid 42); restart the named process to free its memory')" 1 "  names process/pid and restart advice in the post"
check "$(grep -c . "$T/commits")" 1 "  one bulletin commit"
PM_MEM=11G pmrun
check "$(log | grep -c 'process memory: failing, already posted')" 1 "  growing footprint does not post twice"
PM_MEM=5G pmrun
check "$([ -f "$T/logs/health.last.procmem" ] && echo kept)" kept "warn retains the posted alarm"
PM_MEM=9G pmrun
check "$(grep -c . "$T/commits")" 1 "  hovering across alarm still posts once"
PM_MEM=3G pmrun
check "$([ -f "$T/logs/health.last.procmem" ] && echo kept || echo cleared)" cleared "below warn clears the alarm"
PM_MEM=9G pmrun
check "$(grep -c . "$T/commits")" 2 "  the next incident posts again"
PM_MEM=512M PM_EXTRA='99 Other Worker 9.5G-' pmrun
check "$(log | grep -c '^procmem: ALARM 9.50 GiB footprint — Other Worker (pid 99;')" 1 "largest row selected even when fixture order differs; spaced command and decimal G parsed"
PM_MEM=9G PM_EXTRA='99 Other Worker 10G' pmrun
check "$(log | grep -c '^  procmem: ALARM 9.00 GiB footprint — indexd (pid 42)')" 1 "other processes over threshold are logged too"
check "$(cat "$T/logs/health.last.procmem")" 'process footprint is at or over 8 GiB: Other Worker (pid 99); indexd (pid 42); restart the named process to free its memory (for a launchd daemon: sudo killall <name>)' "the alarm names every offender in the snapshot, in stable order"
PM_MEM=512M PM_EXTRA='1186 fseventsd 11G
0 kernel_task 512M' pmrun
check "$(log | grep -c '^procmem: ALARM 11.00 GiB footprint — fseventsd (pid 1186;')" 1 "PID 0 kernel_task does not discard fseventsd's footprint alarm"
check "$(cat "$T/logs/health.last.procmem")" 'process footprint is at or over 8 GiB: fseventsd (pid 1186); restart the named process to free its memory (for a launchd daemon: sudo killall <name>)' "  the mixed snapshot posts the process name, pid and restart advice"
check "$([ -f "$T/logs/health.last.procmem.blind" ] && echo blind || echo read)" read "  a valid kernel_task row does not mark the watch blind"
echo 1 > "$(cfg_own lighthouse/procmem-warn-gb)"; echo 1.5 > "$(cfg_own lighthouse/procmem-alarm-gb)"
PM_MEM=1572864K pmrun
check "$(log | grep -c '^procmem: ALARM 1.50 GiB .*warn at 1 GiB, alarm at 1.5)')" 1 "K suffix and decimal config thresholds"
PM_MEM=1G pmrun
check "$(log | grep -c '^procmem: warn 1.00 GiB')" 1 "configured warn threshold"
echo lots > "$(cfg_own lighthouse/procmem-warn-gb)"; echo 0 > "$(cfg_own lighthouse/procmem-alarm-gb)"
PM_MEM=4G pmrun
check "$(log | grep -c '^procmem: warn 4.00 GiB .*warn at 4 GiB, alarm at 8)')" 1 "non-number and zero thresholds use defaults"
echo 9 > "$(cfg_own lighthouse/procmem-warn-gb)"; echo 8 > "$(cfg_own lighthouse/procmem-alarm-gb)"
pmrun
check "$(log | grep -c '^procmem: thresholds 9/8 GiB ignored — warn must be under alarm; the defaults 4/8 hold')" 1 "inverted thresholds revert both defaults"
echo 8 > "$(cfg_own lighthouse/procmem-warn-gb)"
pmrun
check "$(log | grep -c '^procmem: thresholds 8/8 GiB ignored')" 1 "equal thresholds revert too"
rm -f "$(cfg_own lighthouse/procmem-warn-gb)" "$(cfg_own lighthouse/procmem-alarm-gb)"
printf '#!/bin/sh\necho "top: not permitted" >&2; exit 1\n' > "$T/top-bad"
printf '#!/bin/sh\nexec sleep 20\n' > "$T/top-hung"
printf '#!/bin/sh\necho "PID COMMAND RSS"; echo "42 indexd 11G"\n' > "$T/top-moved"
printf '#!/bin/sh\nexit 0\n' > "$T/top-empty"
chmod +x "$T/top-bad" "$T/top-hung" "$T/top-moved" "$T/top-empty"
PM_MEM=9G pmrun
PMRUN_TOP="$T/top-bad" pmrun
check "$(log | grep -c '^procmem: not read — top exit 1: top: not permitted; swap')" 1 "failed top is blind, not n/a"
check "$(log | grep -c '^- posted: --post the process-memory watch fails on')" 1 "  blindness posted under its own record"
check "$([ -f "$T/logs/health.last.procmem" ] && [ -f "$T/logs/health.last.procmem.blind" ] && echo both)" both "  a failed read retains the prior process alarm"
PMRUN_TOP="$T/top-bad" pmrun
check "$(log | grep -c 'the process-memory watch: failing, already posted')" 1 "  the same blind watch posts once"
HEALTH_TOP_TIMEOUT=0.2 PMRUN_TOP="$T/top-hung" pmrun
check "$(log | grep -c '^procmem: not read — top no answer in 0.2 s; swap')" 1 "hung top is bounded and blind; the pass continues"
check "$(log | tail -1)" rc=0 "  a top timeout leaves the check's exit unchanged"
PMRUN_TOP="$T/top-moved" pmrun
check "$(log | grep -c '^procmem: not read — top top gave no PID/COMMAND/MEM reading;')" 1 "moved header never reads RSS as footprint"
PMRUN_TOP="$T/top-empty" pmrun
check "$(log | grep -c '^procmem: not read — top top gave no PID/COMMAND/MEM reading;')" 1 "empty output is blind too"
PM_MEM=unknown pmrun
check "$(log | grep -c '^procmem: not read — top unreadable MEM: unknown;')" 1 "malformed footprint is blind"
PMRUN_TOP="$T/nonexistent-top" pmrun
check "$(log | grep -c '^procmem: not read — top ')" 1 "a missing configured command is blind"
HEALTH_TOP_TIMEOUT=nan PM_MEM=0B PMRUN_SYSCTL="$T/top-bad" pmrun
check "$(log | grep -c '^procmem: 200.0 MiB footprint — Window Worker .*; swap not read$')" 1 "bad timeout falls back; B parsed; refused swap is informational"
check "$([ -f "$T/logs/health.last.procmem" ] || [ -f "$T/logs/health.last.procmem.blind" ] || echo cleared)" cleared "a clean read clears alarm and blindness"
HEALTH_TOP_TIMEOUT=5e8 PM_MEM=1G pmrun
check "$(log | grep -c '^procmem: 1.00 GiB footprint')" 1 "oversized timeout uses the safe default"
printf 'alarm already posted\n' > "$T/logs/health.last.procmem"
mv "$T/rg/modules/lighthouse/lib/health_procmem.py" "$T/reader.saved"
pmrun
check "$(log | grep -c '^procmem: not read — footprint reader exited 2$')" 1 "a missing reader is blind, never an alarm or warn from Python's exit"
check "$(cat "$T/logs/health.last.procmem"):$([ -f "$T/logs/health.last.procmem.blind" ] && echo posted)" 'alarm already posted:posted' "  the old alarm stays, blindness is posted separately"
mv "$T/reader.saved" "$T/rg/modules/lighthouse/lib/health_procmem.py"
pmrun
if [ "$(uname -s)" != Darwin ]; then
  HEALTH_PROCMEM=on HEALTH_TOP_CMD= HEALTH_ORCA=off HEALTH_CHECK_CMD=true run
  check "$(log | grep '^procmem:')" "procmem: n/a — macOS footprint watch" "Linux is quietly n/a without a top override"
fi
HEALTH_CHECK_CMD=true run
check "$(log | grep '^procmem:')" "procmem: off (PROCMEM in bin/health)" "HEALTH_PROCMEM=off switches it off"

echo "hookwatch's pin (autofinish-exclude landing review, finding 14): printed and posted, whichever check runs"
printf '{"pinned": {"root": "/x/regatta", "to": "0123456789abcdef", "from": "f", "why": "crash: h.py (x)", "pr": "https://github.invalid/p/1"}}\n' > "$(cfg_own lighthouse/hookwatch.json)"
rm -f "$T/logs/health.last.pin"
HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^hookwatch: regatta pinned at 0123456789ab by hookwatch (crash: h.py (x)); revert PR https://github.invalid/p/1')" 1 "a pin in hookwatch's state: health names it"
check "$(log | grep -c "^- posted: --post hookwatch.s pin fails")" 1 "  and posts it to the bulletin"
HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c "hookwatch's pin: failing, already posted")" 1 "  once: the next pass posts nothing"
rm -f "$(cfg_own lighthouse/hookwatch.json)"
HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^hookwatch:'):$([ -e "$T/logs/health.last.pin" ] && echo kept || echo gone)" "0:gone" "  no pin: no line, and the posted mark goes"

echo "logged-out logins (stuck-ships S2): probed by account logged-out --probe, printed and posted when still out"
S2_CFG="$T/acct-s2-cfg"; mkdir -p "$S2_CFG"
cat > "$T/accounts-s2.json" <<EOF
{"accounts": [
  {"label": "acct-s2", "provider": "claude", "home": "$S2_CFG", "rules": {"week_max": 90, "window_max": 50}}]}
EOF
cat > "$T/claude-s2" <<'EOF'
#!/bin/sh
dir="${CLAUDE_CONFIG_DIR:-}"
if [ "$1" = auth ] && [ "${2:-}" = status ]; then
  if [ -f "$dir/stub-login" ]; then printf '%s\n' '{"loggedIn": true, "email": "s2@t", "subscriptionType": "pro"}'
  else printf '%s\n' '{"loggedIn": false}'; exit 1; fi
  exit 0
fi
echo "claude-s2: bad call: $*" >&2
exit 2
EOF
chmod +x "$T/claude-s2"
ACCOUNTS_FILE="$T/accounts-s2.json" ACCOUNT_CLAUDE="$T/claude-s2" "$(dirname "$HB")/account" logged-out --set acct-s2 >/dev/null
rm -f "$T/logs/health.last.logged_out"
ACCOUNTS_FILE="$T/accounts-s2.json" ACCOUNT_CLAUDE="$T/claude-s2" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^logged-out: acct-s2 — sign in (claude auth login)')" 1 "a logged-out login: health prints the logged-out line"
check "$(log | grep -c "^- posted: --post logged-out login fails")" 1 "  and posts it once to the bulletin"
ACCOUNTS_FILE="$T/accounts-s2.json" ACCOUNT_CLAUDE="$T/claude-s2" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c 'logged-out login: failing, already posted')" 1 "  second pass: not repeated"
printf '#!/bin/sh\necho boom >&2\nexit 1\n' > "$T/account-crash"; chmod +x "$T/account-crash"
HEALTH_ACCOUNT_CMD="$T/account-crash" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^logged-out: could not tell (exit 1)'):$([ -e "$T/logs/health.last.logged_out" ] && echo kept || echo gone)" "1:kept" \
  "  a probe that fails: could not tell, and the posted mark stays"
touch "$S2_CFG/stub-login"
ACCOUNTS_FILE="$T/accounts-s2.json" ACCOUNT_CLAUDE="$T/claude-s2" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^logged-out:'):$([ -e "$S2_CFG/logged-out.json" ] && echo kept || echo gone):$([ -e "$T/logs/health.last.logged_out" ] && echo kept || echo gone)" "0:gone:gone" \
  "  signed back in: health's --probe clears logged-out.json, prints no line and drops the posted mark"

echo "login renewal: health reads account's usable end and warning, before the walk refuses it"
RENEW_CFG="$T/acct-renew"; mkdir -p "$RENEW_CFG"
python3 - "$T/accounts-renew.json" "$RENEW_CFG" <<'PY'
import json, pathlib, sys, time
registry, folder = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
json.dump({"accounts": [{"label": "acct-renew", "provider": "claude", "home": str(folder)}]}, registry.open("w"))
(folder / ".claude.json").write_text(json.dumps({"oauthAccount": {"accountUuid": "u-renew-0001"}}))
(folder / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}}))
json.dump({"at": int(time.time()), "ends": int(time.time()) + 4 * 86400, "seat": ["u-renew-", None]},
          (folder / "login-ends.json").open("w"))
PY
HEALTH_LOGIN_ENDS=on HEALTH_LOGGED_OUT=off ACCOUNTS_FILE="$T/accounts-renew.json" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^login ends: acct-renew: login ends ')" 1 "four days to the vendor date: health warns about one usable day"
check "$(log | grep -c '^- posted: --post login renewal fails')" 1 "…posted before the default six-hour refusal"
check "$(log | grep -c 'renew it: CLAUDE_CONFIG_DIR=')" 1 "…with the login's renewal command in the post"
python3 - "$RENEW_CFG/login-ends.json" <<'PY'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1]); rec = json.loads(p.read_text())
rec["at"] -= 3 * 3600   # another day's pass: the reading is older, the end the same
p.write_text(json.dumps(rec))
PY
HEALTH_LOGIN_ENDS=on HEALTH_LOGGED_OUT=off ACCOUNTS_FILE="$T/accounts-renew.json" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c 'login renewal: failing, already posted')" 1 "…once: the next pass posts nothing"
HEALTH_LOGIN_ENDS=on HEALTH_LOGGED_OUT=off HEALTH_ACCOUNT_CMD="$T/account-crash" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^login ends: could not tell'):$([ -e "$T/logs/health.last.login_ends" ] && echo kept || echo gone)" "1:kept" \
  "an unread expiry list keeps the posted warning"
python3 - "$RENEW_CFG/login-ends.json" <<'PY'
import json, pathlib, sys, time
p = pathlib.Path(sys.argv[1]); rec = json.loads(p.read_text())
rec["ends"] = int(time.time()) + 20 * 86400
p.write_text(json.dumps(rec))
PY
HEALTH_LOGIN_ENDS=on HEALTH_LOGGED_OUT=off ACCOUNTS_FILE="$T/accounts-renew.json" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^login ends:'):$([ -e "$T/logs/health.last.login_ends" ] && echo kept || echo gone)" "0:gone" \
  "renewed beyond the warning period: no warning and posted state cleared"

touch "$T/logs/health.last.login_ends"; rm -f "$RENEW_CFG/login-ends.json"
HEALTH_LOGIN_ENDS=on HEALTH_LOGGED_OUT=off ACCOUNTS_FILE="$T/accounts-renew.json" ACCOUNT_CLAUDE="$T/claude-s2" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^login ends: acct-renew: end unknown'):$([ -e "$T/logs/health.last.login_ends" ] && echo kept || echo gone)" "1:kept" \
  "an end that is not known is logged, and keeps the posted mark"
rm -f "$T/logs/health.last.login_ends"

echo "the Evolve barrier's line (Evolve S6): Monday host, deadline, cycle and deadman --fail"
THIS_HOST=$(python3 -c "import sys; sys.path.insert(0, '$(dirname "$HB")/../lib'); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.host_name())")
cat > "$T/deadman-stub" <<'PY'
#!/usr/bin/env python3
import argparse, json, os, sys
ap = argparse.ArgumentParser(prog="deadman")
ap.add_argument("verb", choices=["app", "build", "deploy", "ping", "status"])
ap.add_argument("yard", nargs="?")
ap.add_argument("--config")
g = ap.add_mutually_exclusive_group()
g.add_argument("--fail", action="store_true")
g.add_argument("--braked", action="store_true")
ap.add_argument("--why", default="")
a = ap.parse_args()
if a.verb != "ping" and (a.yard or a.fail or a.braked or a.why):
    ap.error("a yard, --fail, --braked and --why are ping args")
if a.why and not a.fail:
    ap.error("--why goes with --fail")
exp = os.environ.get("EXPECT_DEADMAN_HOST", "")
if a.yard and exp and a.yard != exp:
    print(f"deadman: a Mac pings only for itself: this is {exp}, not {a.yard}", file=sys.stderr)
    sys.exit(2)
with open(os.environ["DEADMAN_CALLS"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps({"verb": a.verb, "yard": a.yard, "fail": a.fail, "braked": a.braked, "why": a.why}) + "\n")
if a.fail:
    print(f"failed pass reported for {a.yard}: issue #7")
else:
    print(f"pinged for {a.yard}")
PY
chmod +x "$T/deadman-stub"
: > "$T/deadman.calls"
brun() {
  HEALTH_NOW="$1" EXPECT_DEADMAN_HOST="$THIS_HOST" DEADMAN_CALLS="$T/deadman.calls" \
  HEALTH_DEADMAN_CMD="$T/deadman-stub" HEALTH_ORCA=off HEALTH_TEND=off \
  HEALTH_CHECK_CMD=true run
}
grep -qF 'BARRIER="${HEALTH_BARRIER:-on}"' "$HB"; check $? 0 "the barrier watchdog is on by default"
mkdir -p "$(cfg_own wharf-runs)"
echo "other-yard:sextant" > "$(cfg_own wharf-runs/clock-jobs)"
brun 2026-11-02T03:00:00Z
check "$(log | grep -c "^barrier: Monday job not scheduled on $THIS_HOST — skipped$")" 1 "a host that does not run Monday's job skips in one line"
check "$(wc -l < "$T/deadman.calls" | tr -d ' ')" 0 "  deadman not called on non-Monday host"

echo "$THIS_HOST:sextant" > "$(cfg_own wharf-runs/clock-jobs)"
rm -f "$T/logs/evolve-barrier-latest.json"
brun 2026-11-02T03:00:00Z
check "$(log | grep -c '^barrier: not armed — no evolve-barrier-latest.json on this host yet$')" 1 "past Monday's deadline with no barrier file ever written: not armed (nothing writes one before S7)"
check "$(wc -l < "$T/deadman.calls" | tr -d ' ')" 0 "  deadman not called while not armed"

printf '{"cycle": "2026-W44", "deadline": "2026-10-26T02:00:00Z", "expected": ["s1"], "missing": [], "plan_sha": "%s"}\n' \
  "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" > "$T/logs/evolve-barrier-latest.json"
: > "$T/deadman.calls"
brun 2026-11-02T01:15:00Z
check "$(log | grep -c '^barrier: before Monday deadline .* for 2026-W45 — not due yet$')" 1 "last week's barrier file before Monday's 02:00 run: still not due yet"
check "$(wc -l < "$T/deadman.calls" | tr -d ' ')" 0 "  no false alarm before 02:00"

brun 2026-11-02T03:00:00Z
check "$(log | grep -c "^barrier: FAIL — cycle is '2026-W44', expected 2026-W45 past 2026-11-02T02:00+0000$")" 1 "last week's barrier file past Monday's deadline: FAIL naming stale cycle"
check "$(wc -l < "$T/deadman.calls" | tr -d ' ')" 1 "  deadman --fail called for stale cycle"
check "$(log | grep -c "^  failed pass reported for $THIS_HOST: issue #7$")" 1 "  deadman output indented in health.log"
check "$(python3 -c 'import json, sys; d = json.loads(open(sys.argv[1]).readline()); print(d["verb"], d["yard"] == sys.argv[2], d["fail"], d["why"])' "$T/deadman.calls" "$THIS_HOST")" \
  "ping True True no evolve barrier this week" "  exact deadman args: ping <yard> --fail --why 'no evolve barrier this week'"
check "$(log | tail -2 | tr '\n' ' ')" "ok rc=0 " "  barrier failure alarms via deadman without breaking the check's exit"

: > "$T/deadman.calls"
touch "$HOME/.studio-brake"
brun 2026-11-02T03:00:00Z
check "$(log | grep -c '^barrier: not read — the studio brake holds')" 1 ".studio-brake skips the barrier alarm"
check "$(wc -l < "$T/deadman.calls" | tr -d ' ')" 0 "  deadman not called under .studio-brake"
rm -f "$HOME/.studio-brake"

printf '{"cycle": "2026-W45", "deadline": "2026-11-02T02:00:00Z", "expected": ["s1", "s2"], "missing": [], "plan_sha": "%s"}\n' \
  "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" > "$T/logs/evolve-barrier-latest.json"
: > "$T/deadman.calls"
brun 2026-11-02T03:00:00Z
check "$(log | grep -c '^barrier: ok — 2026-W45 (2 expected, 0 missing, plan bbbbbbbbbbbb)$')" 1 "valid current-cycle barrier past deadline: ok"
check "$(wc -l < "$T/deadman.calls" | tr -d ' ')" 0 "  deadman not called when barrier is current"

rm -f "$(cfg_own wharf-runs/clock-jobs)"
mkdir -p "$(cfg_own aurora)"
echo "$THIS_HOST" > "$(cfg_own aurora/host)"
brun 2026-11-02T03:00:00Z
check "$(log | grep -c '^barrier: ok — 2026-W45 (2 expected, 0 missing, plan bbbbbbbbbbbb)$')" 1 "aurora/host fallback also identifies the Monday job host"
printf '{"repos": {}, "roles": {"night": ["host-b", "%s"]}}\n' "$THIS_HOST" > "$T/roles.json"
CLAUDE_REPOS_JSON="$T/roles.json" brun 2026-11-02T03:00:00Z
check "$(log | grep -c '^barrier: ok')" 0 "the registry's role night names another host, aurora/host this one: the barrier is that host's"
echo host-b > "$(cfg_own aurora/host)"; printf '{"repos": {}, "roles": {"night": ["%s"]}}\n' "$THIS_HOST" > "$T/roles.json"
CLAUDE_REPOS_JSON="$T/roles.json" brun 2026-11-02T03:00:00Z
check "$(log | grep -c '^barrier: ok')" 1 "  and the other way round: read here"
: > "$T/deadman.calls"; printf '{"repos": {}, "roles": {"night": []}}\n' > "$T/roles.json"
CLAUDE_REPOS_JSON="$T/roles.json" brun 2026-11-02T03:00:00Z
check "$(log | grep -c '^barrier: not read — refused: role night is closed') $(wc -l < "$T/deadman.calls" | tr -d ' ')" "1 0" "a closed role: not read, and no alarm"

rm -f "$(cfg_own aurora/host)"
mkdir -p "$LA"
: > "$LA/dev.regatta.sextant.plist"
brun 2026-11-02T03:00:00Z
check "$(log | grep -c '^barrier: ok — 2026-W45 (2 expected, 0 missing, plan bbbbbbbbbbbb)$')" 1 "single-host fallback: the label sextant's install.sh writes (dev.regatta.sextant) names the Monday host"
rm -f "$LA/dev.regatta.sextant.plist"
echo "$THIS_HOST" > "$(cfg_own aurora/host)"

printf '{"cycle": "2026-W44", "expected": [], "missing": [], "plan_sha": "%s"}\n' \
  "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" > "$T/logs/evolve-barrier-latest.json"
rm -f "$T/rg/modules/lighthouse/bin/deadman"
HEALTH_NOW=2026-11-02T03:00:00Z HEALTH_ORCA=off HEALTH_TEND=off HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^  barrier: failing — lighthouse deadman not installed$')" 1 "deadman absent (as on the public twin): logged cleanly in one line"
check "$(log | grep -c Traceback)" 0 "  no traceback"

HEALTH_BARRIER=off HEALTH_ORCA=off HEALTH_TEND=off HEALTH_CHECK_CMD=true run
check "$(log | grep '^barrier:')" "barrier: off (BARRIER in bin/health)" "HEALTH_BARRIER=off switches it off"
rm -rf "$(cfg_own aurora)" "$(cfg_own wharf-runs)"

echo "the override read and the notice (override-intent S1)"
# helm's ask in the scratch checkout (the logbook road), its API a stand-in: acme/demo open with one spawned branch
# whose review says override: owner, acme/secret in a confidential scope (never read), a logbook and a mention
cp -R "$ROOT/modules/helm" "$ROOT/modules/keel" "$T/rg/modules/"   # keel: helm's guard list reads through its gate
OT="$T/ov"; mkdir -p "$OT"
cat > "$OT/repos.json" <<'EOF'
{"repos": {"demo": {"github": "acme/demo"}, "secret": {"github": "acme/secret"}, "secret-wt": {"github": "acme/secret"},
           "gone": {"github": "acme/gone"}},
 "scopes": {"node": {"repos": ["secret"], "confidential": true}}}
EOF
mkdir -p "$(cfg_own helm)"; echo acme/logbook > "$(cfg_own helm/logbook-repo)"; echo @sam-test > "$(cfg_own helm/mention)"
python3 -c 'import base64, json, sys
print(base64.b64encode(json.dumps({"scan": "clean", "judge": "leak", "override": "owner", "reason": "names the Larkspur depot",
      "sha256": "0" * 64, "judged_sha256": "7f3a91c2" + "e" * 56, "origin": "confidential:12345678"}).encode()).decode())' > "$OT/rev.b64"
cat > "$OT/gh" <<'EOF'
#!/usr/bin/env python3
import json, os, sys
d = os.path.dirname(os.path.abspath(__file__))
method, path = sys.argv[3], sys.argv[4]
body = sys.stdin.read()
open(os.path.join(d, "calls"), "a").write("%s %s\n" % (method, path))
sa = "a" * 40
if path.startswith("/repos/acme/demo/git/matching-refs/heads"):
    print(json.dumps([{"ref": "refs/heads/claude/mac-a/2026-11-20-gamma", "object": {"sha": sa}},
                      {"ref": "refs/heads/main", "object": {"sha": "b" * 40}}]))
elif path == "/repos/acme/demo/contents/docs/handoff?ref=" + sa:
    print(json.dumps([{"path": "docs/handoff/2026-11-20-gamma.md"}, {"path": "docs/handoff/2026-11-20-gamma.review"}]))
elif path == "/repos/acme/demo/contents/docs/handoff/2026-11-20-gamma.review?ref=" + sa and os.environ.get("OV_DIRBLOB"):
    print(json.dumps([{"path": "docs/handoff/2026-11-20-gamma.review/x", "type": "file"}]))   # a folder by that name
elif path == "/repos/acme/demo/contents/docs/handoff/2026-11-20-gamma.review?ref=" + sa:
    print(json.dumps({"content": open(os.path.join(d, "rev.b64")).read().strip(), "encoding": "base64"}))
elif path.startswith("/repos/acme/demo/contents/docs/handoff?ref="):
    print("[]")
elif path.startswith("/repos/acme/logbook/issues?state=all"):
    f = os.path.join(d, "issues.json")
    print(open(f).read() if os.path.exists(f) else "[]")
elif method == "POST" and path == "/repos/acme/logbook/issues":
    open(os.path.join(d, "posted"), "a").write(json.dumps(json.loads(body)) + "\n")
    print(json.dumps({"number": 7}))
else:
    sys.stderr.write("HTTP 404\n"); sys.exit(1)
EOF
chmod +x "$OT/gh"
orun() { CLAUDE_REPOS_JSON="$OT/repos.json" ASK_GH_API="$OT/gh" HEALTH_OVERRIDES=on HEALTH_ORCA=off HEALTH_TEND=off HEALTH_BARRIER=off HEALTH_CHECK_CMD=true run; }
orun
check "$(log | grep -c '^override notice 7f3a-91c2: filed, logbook issue #7$')" 1 "an override review on an open repo's branch: one notice filed, keyed by the judged hash's code"
check "$(log | grep -c '^overrides: 2 ref(s) read in 2 open repo(s), 1 override review(s) seen, 1 read(s) failed$')" 1 "  the summary line: main read too, the confidential repo never counted"
check "$(grep -c 'acme/secret' "$OT/calls")" 0 "  the confidential scope's repo is never listed, though an open key names its slug too"
check "$(grep -c 'acme/demo/git/matching-refs' "$OT/calls")" 1 "  one listing call per repo: matching-refs reads no page"
check "$(log | grep -c "^overrides: acme/gone's refs could not be listed (not found or not visible to the token)$")" 1 "  a repo the token cannot see: said"
nb=$(python3 -c 'import json, sys; print(json.loads(open(sys.argv[1]).readline())["body"])' "$OT/posted")
check "$(printf '%s\n' "$nb" | head -1)" "@sam-test" "  the body led by helm/mention: a phone push"
check "$(printf '%s\n' "$nb" | grep -c '^override passed on your word — acme/demo claude/mac-a/2026-11-20-gamma, code 7f3a-91c2. Not yours: the branch is on origin.$')" 1 \
  "  the notice's text: the open repo, the branch, the code"
check "$(printf '%s\n' "$nb" | grep -c 'Larkspur')" 0 "  never the judge's reason (R14)"
check "$(python3 -c 'import json, sys; d = json.loads(open(sys.argv[1]).readline()); print(d["labels"], d["title"])' "$OT/posted")" \
  "['override'] override 7f3a-91c2: passed on the owner's word — acme/demo claude/mac-a/2026-11-20-gamma" "  label override, the code first in its title"
: > "$OT/calls"; orun
check "$(grep -c . "$OT/posted") $(grep -c contents "$OT/calls")" "1 0" "a second read: the unchanged refs are not read again, nothing filed twice"
LD=$(cd "$T/rg/modules/regatta/hooks" && python3 -c "import common; print(common.LOG_DIR)")   # the core's log dir, where its three records sit
rm -f "$LD/override-read.json" "$LD/override-notices.json"
printf '[{"number": 7, "state": "closed", "title": "override 7f3a-91c2: passed on the owner%ss word — acme/demo claude/mac-a/2026-11-20-gamma"}]\n' "'" > "$OT/issues.json"
orun
check "$(grep -c . "$OT/posted") $(log | grep -c '^override notice 7f3a-91c2: named already (#7)$')" "1 1" "another host, no local record: the closed notice is found and never filed again"
check "$(log | grep -c '^override notice: cannot file')" 0 "  a host with the keys and a token: nothing posted for --check"
out=$(CLAUDE_REPOS_JSON="$OT/repos.json" ASK_GH_API="$OT/gh" "$HB" --check; echo "rc=$?")
check "$(printf '%s\n' "$out" | sed 's/: [^ ]* can/: <host> can/' | tr '\n' ' ')" "override notice: <host> can file it rc=0 " "health --check: a host that can file the notice"
echo notaslug > "$(cfg_own helm/logbook-repo)"
out=$(CLAUDE_REPOS_JSON="$OT/repos.json" ASK_GH_API="$OT/gh" "$HB" --check; echo "rc=$?")
check "$(printf '%s\n' "$out" | grep -c "lacks helm/logbook-repo is 'notaslug', not owner/name") $(printf '%s\n' "$out" | tail -1)" "1 rc=1" \
  "  a logbook key helm would refuse (not owner/name): named, as helm's own logbook() says it"
echo acme/logbook > "$(cfg_own helm/logbook-repo)"
rm -f "$(cfg_own helm/mention)"
out=$(CLAUDE_REPOS_JSON="$OT/repos.json" ASK_GH_API="$OT/gh" "$HB" --check; echo "rc=$?")
check "$(printf '%s\n' "$out" | sed 's/: [^ ]* cannot/: <host> cannot/' | tr '\n' ' ')" \
  "override notice: <host> cannot file it, it lacks helm/mention rc=1 " "  a host lacking helm/mention: named, exit 1"
rm -f "$OT/issues.json" "$OT/posted"; rm -f "$LD/override-read.json" "$LD/override-notices.json"
# a notice a start site could not file is owed: the read files it though its branch is gone (deleted on merge)
printf '{"1234-5678": {"repo": "acme/demo", "branch": "claude/mac-b/2026-11-19-landed", "names": [], "at": 1}}\n' > "$LD/override-owed.json"
echo @sam-test > "$(cfg_own helm/mention)"   # the case before took it away: a host with no mention files nothing
orun
check "$(log | grep -c '^override notice 1234-5678: filed, logbook issue #7$') $(cat "$LD/override-owed.json")" "1 {}" "an owed notice: filed by the next read, its branch gone, and no longer owed"
rm -f "$OT/posted" "$LD/override-read.json" "$LD/override-notices.json"
check "$(cd "$T/rg/modules/regatta/hooks" && python3 -c 'import common
print(common.open_slugs({"repos": {str(common.PROJECTS / "secret3"): {"github": "acme/secret3"}, "pub": {"github": "acme/pub"}},
                         "scopes": {"c": {"repos": ["secret3"], "confidential": True}}}))')" "['acme/pub']" \
  "a confidential repo whose registry key is its path under the projects folder: never read as open"
# a review path GitHub answers as a folder (a list, not a blob): that ref read as no review, the read goes on and saves
OV_DIRBLOB=1 orun
check "$(log | grep -c '^overrides: not read') $(log | grep -c '^overrides: 2 ref(s) read in 2 open repo(s), 0 override review(s) seen') $(test -s "$LD/override-read.json" && echo saved)" \
  "0 1 saved" "a review path that is a folder: read as none, the read goes on and saves its state"
rm -f "$OT/posted" "$LD/override-read.json" "$LD/override-notices.json"
# the guard list names the repo by its registry key, which differs from its GitHub name
sed 's/"demo": {"github": "acme\/demo"}/"notes": {"github": "acme\/demo"}/' "$OT/repos.json" > "$OT/repos.tmp" && mv "$OT/repos.tmp" "$OT/repos.json"
mkdir -p "$(cfg_own regatta)"; echo notes > "$(cfg_own regatta/guarded)"; echo @sam-test > "$(cfg_own helm/mention)"
orun
check "$(python3 -c 'import json, sys; d = json.loads(open(sys.argv[1]).readline()); print(d["title"], "acme/demo" in d["title"] + d["body"], "gamma" in d["title"] + d["body"], "Larkspur" in d["title"] + d["body"])' "$OT/posted")" \
  "override 7f3a-91c2: passed on the owner's word — acme/demo claude/mac-a/2026-11-20-gamma True True False" "a guarded repo (its key on the guard list, not its GitHub name): still named in full, never the judge's reason"
rm -f "$(cfg_own regatta/guarded)"
# the fix round's D1-A: a host lacking helm/mention posts the gap only where an override can matter
obrun() { HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" orun; }
rm -f "$OT/posted" "$(cfg_own helm/mention)" "$T/logs/health.last.notice"
obrun   # its refs read already: no override met; the registry holds a confidential scope
check "$(log | grep -c '^override notice: cannot file, lacks helm/mention$') $(log | grep -c '^- posted: --post the override notice fails on')" "1 1" \
  "a host lacking helm/mention whose registry holds a confidential scope: posted"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d.pop("scopes"); json.dump(d, open(sys.argv[1], "w"))' "$OT/repos.json"
obrun
check "$(log | grep -c '^override notice: cannot file, lacks helm/mention — not posted: no confidential scope here') $(log | grep -c '^- posted:') $(test -f "$T/logs/health.last.notice" && echo kept || echo cleared)" \
  "1 0 cleared" "  no confidential scope and no override met: logged, never posted (a public install's weekly false alarm)"
rm -f "$LD/override-read.json" "$LD/override-notices.json"
# health's `printf ... | grep -q` under pipefail can lose a positive match: grep
# exits at the notice, then printf hits SIGPIPE writing the remaining read report.
# Force that fault with more output after the notice than a Linux pipe can hold,
# using real reader failures from the API stand-in, rather than runner timing: few
# repos with long names, since each one starts the stand-in once.
python3 - "$OT/repos.json" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    reg = json.load(f)
for i in range(64):
    name = "zz-absent-" + "x" * 4000 + str(i)
    reg["repos"][name] = {"github": "acme/" + name}
with open(sys.argv[1], "w") as f:
    json.dump(reg, f)
PY
obrun   # the read meets the override again and cannot file it here: posted, scope or none
check "$(log | grep -c '^override notice 7f3a-91c2: not filed (no helm/mention') $(log | grep -c '^- posted: --post the override notice fails on')" "1 1" \
  "  an override this read could not file: posted though no scope is confidential"
rm -f "$LD/override-owed.json" "$LD/override-read.json" "$LD/override-notices.json"
rm -rf "$(cfg_own helm)" "$T/rg/modules/helm" "$T/rg/modules/keel"

echo "scope consoles: daily metadata, stable failure deduplication, recovery"
# The helper's metadata and authorization are exercised by scope_console.sh. This stub tests health's
# posting road only, inside the copy of lighthouse the suite owns.
printf 'from pathlib import Path\nprint(Path(__file__).with_name("scope-lines").read_text())\n' > "$T/rg/modules/lighthouse/lib/scope_console.py"
printf 'harbor: document stale (31 min old)\n' > "$T/rg/modules/lighthouse/lib/scope-lines"
HEALTH_SCOPES=on HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(grep -c '^- posted: --post scope consoles fails' "$T/logs/health.log")" 1 "a stale document is posted through health"
printf 'harbor: document stale (1471 min old)\n' > "$T/rg/modules/lighthouse/lib/scope-lines"
HEALTH_SCOPES=on HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(grep -c 'scope consoles: failing, already posted' "$T/logs/health.log")" 1 "a changing age does not post the same failure twice"
printf 'stalemate: document ok (1 min old)\nunread: x: document ok\n' > "$T/rg/modules/lighthouse/lib/scope-lines"
HEALTH_SCOPES=on HEALTH_CHECK_CMD=true run
check "$(test -f "$T/logs/health.last.scopes" && echo kept || echo cleared)" cleared "a fresh document clears the failure, whatever words the scope's name holds"
printf 'confidential:1234abcd: document ok (1 min old)\nharbor: Team page left without its valid sheep block\n' > "$T/rg/modules/lighthouse/lib/scope-lines"
HEALTH_SCOPES=on HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(grep -c '^- posted: --post scope consoles fails' "$T/logs/health.log")" 1 "a Team page left without its block is posted"
check "$(cat "$T/logs/health.last.scopes")" "harbor: Team page left without its valid sheep block" "…that line alone, not the fresh one beside it"
for l in 'acme:legal: document unread; writer did not answer' 'x: document ok: document stale' 'scope console: registry unreadable'; do
  rm -f "$T/logs/health.last.scopes"; printf '%s\n' "$l" > "$T/rg/modules/lighthouse/lib/scope-lines"
  HEALTH_SCOPES=on HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
  check "$(cat "$T/logs/health.last.scopes" 2>/dev/null)" "$l" "posted, told by how the line ends: $l"
done

echo "quiet service logins: apply, log, post owed once; off runs nothing"
grep -qF 'QUIET="${HEALTH_QUIET:-on}"' "$HB"; check $? 0 "quiet logins on by default"
cat > "$T/quiet-stub" <<'SH'
#!/bin/sh
[ "$*" = --fleet ] || exit 2
echo called >> "$QUIET_TEST_CALLS"
cat "$QUIET_TEST_RESULT"
SH
export QUIET_TEST_CALLS="$T/quiet-calls" QUIET_TEST_RESULT="$T/quiet-result"
printf 'acct-worker: made\noffline: unreachable\n' > "$QUIET_TEST_RESULT"
HEALTH_QUIET_CMD="$T/quiet-stub" HEALTH_CHECK_CMD=true run
check "$(log | grep '^quiet logins:')" "quiet logins: off (QUIET in bin/health)" "off is logged"
check "$([ -e "$QUIET_TEST_CALLS" ] && echo called || echo none)" none "off never calls fleet"
qrun() { HEALTH_QUIET=on HEALTH_QUIET_CMD="$T/quiet-stub" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run; }
qrun
check "$(log | grep -c '^  acct-worker: made$') $(log | grep -c '^  offline: unreachable$')" '1 1' "apply logs each alias including unreachable"
check "$(log | grep -c 'quiet logins fails on')" 0 "unreachable alias raises no owed notice"
check "$(log | grep -c '^- posted: --post reaching a quiet login fails on')" 1 "unreachable alias is posted as out of reach"
check "$(cat "$T/logs/health.last.quiet-away")" 'offline: unreachable' "  naming it"
printf 'offline: unreachable (timeout)\n' > "$QUIET_TEST_RESULT"
qrun
check "$(log | grep -c 'reaching a quiet login: failing, already posted')" 1 "  once a week, a timeout being the same state"
printf 'offline: ok\n' > "$QUIET_TEST_RESULT"
qrun
check "$([ -e "$T/logs/health.last.quiet-away" ] && echo away || echo clear)" clear "  and cleared once it answers"
printf 'acct-worker: not verified\n' > "$QUIET_TEST_RESULT"
qrun
check "$(log | grep -c '^- posted: --post quiet logins fails on')" 1 "not verified posts"
check "$(cat "$T/logs/health.last.quiet")" 'acct-worker: not verified' "  in its own words, never owed"
printf 'acct-worker: unreachable\n' > "$QUIET_TEST_RESULT"
qrun
check "$([ -e "$T/logs/health.last.quiet" ] && echo held || echo clear)" held "  and a day out of reach keeps that notice"
printf 'acct-worker: owed\n' > "$QUIET_TEST_RESULT"
qrun
check "$(log | grep -c '^- posted: --post quiet logins fails on')" 1 "owed after apply posts"
check "$(cat "$T/logs/health.last.quiet")" 'acct-worker: owed' "notice names owed alias"
qrun
check "$(log | grep -c 'quiet logins: failing, already posted')" 1 "same owed state posts once"
printf 'acct-worker: ok\n' > "$QUIET_TEST_RESULT"
qrun
check "$([ -e "$T/logs/health.last.quiet" ] && echo owed || echo clear)" clear "recovery clears notice state"
printf 'acct-worker: owed\n' > "$QUIET_TEST_RESULT"
qrun
check "$(log | grep -c '^- posted: --post quiet logins fails on')" 1 "recurrence posts anew"
printf 'acct-worker: unreachable (timeout)\n' > "$QUIET_TEST_RESULT"
qrun
check "$([ -e "$T/logs/health.last.quiet" ] && echo owed || echo clear)" owed "a day out of reach keeps the owed notice"
printf 'acct-worker: owed\n' > "$QUIET_TEST_RESULT"
qrun
check "$(log | grep -c 'quiet logins: failing, already posted')" 1 "  so owed again is not posted twice"
printf 'acct-worker: ok\noffline: unreachable\n' > "$QUIET_TEST_RESULT"
qrun
check "$([ -e "$T/logs/health.last.quiet" ] && echo owed || echo clear)" clear "another alias out of reach keeps no settled notice"
printf 'acct-worker: owed\noffline: unreachable\n' > "$QUIET_TEST_RESULT"
qrun
check "$(log | grep -c '^- posted: --post quiet logins fails on')" 1 "  so its recurrence posts anew"

echo "jev model drift: posts once when answering model leaves a site's measured versions, clears on recovery"
check "$(grep -cF 'JEV_DRIFT="${HEALTH_JEV_DRIFT:-on}"' "$HB")" 1 "jev drift check is on by default"
JNOW=1765800000
JTS=$(python3 -c "import datetime as dt; print(dt.datetime.fromtimestamp($JNOW - 3600, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+0000'))")
JTS2=$(python3 -c "import datetime as dt; print(dt.datetime.fromtimestamp($JNOW - 600, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+0000'))")
JTS3=$(python3 -c "import datetime as dt; print(dt.datetime.fromtimestamp($JNOW - 60, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S+0000'))")
jdrun() { HEALTH_JEV_DRIFT=on GATE_LOG="$T/gate-drift.jsonl" JEV_DRIFT_NOW="$JNOW" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run; }
printf '{"ts": "%s", "site": "review-gate.same-shadow", "provider": "jev", "status": "ok", "model": "jev-1.14.0"}\n{"ts": "%s", "site": "review-gate.same-shadow", "provider": "jev", "status": "error", "model": "jev-latest"}\n{"ts": "%s", "site": "review-gate.same-shadow", "provider": "claude", "status": "ok", "model": "claude-opus-5-6"}\n' "$JTS" "$JTS2" "$JTS2" > "$T/gate-drift.jsonl"
jdrun
check "$(log | grep -c '^  ok: no Jev model drift$')" 1 "measured version (1.14.0), error on jev-latest and claude row: clean"
check "$(log | grep -c 'Jev model drift fails on')" 0 "  nothing posted"
printf '{"ts": "%s", "site": "review-gate.same-shadow", "provider": "jev", "status": "ok", "model": "jev-1.15.0"}\n' "$JTS2" >> "$T/gate-drift.jsonl"
jdrun
check "$(log | grep -c '^- posted: --post Jev model drift fails on')" 1 "unmeasured version (1.15.0): posted once"
has "$T/logs/health.last.jev_drift" "review-gate.same-shadow answered with jev-1.15.0, outside measured versions (jev-1.13.0, jev-1.14.0)" "  state names site and answering model"
jdrun
check "$(log | grep -c 'Jev model drift: failing, already posted')" 1 "  same drift next day: not posted twice"
# Unreadable gate.jsonl (mode 0000) must exit 2 and preserve posted drift state (never clear it)
printf '{"ts": "%s", "site": "review-gate.same-shadow", "provider": "jev", "status": "ok", "model": "jev-1.14.0"}\n' "$JTS3" > "$T/gate-unreadable.jsonl"
chmod 000 "$T/gate-unreadable.jsonl"
HEALTH_JEV_DRIFT=on GATE_LOG="$T/gate-unreadable.jsonl" JEV_DRIFT_NOW="$JNOW" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
chmod 600 "$T/gate-unreadable.jsonl"
check "$(log | grep -c '^jev drift: could not tell (exit 2) — skipped$'):$([ -e "$T/logs/health.last.jev_drift" ] && echo kept || echo clear)" "1:kept" \
  "  mode-0000 gate.jsonl exits 2 and keeps posted state"
ln -s "$T/no-such-gate.jsonl" "$T/gate-dangling.jsonl"
HEALTH_JEV_DRIFT=on GATE_LOG="$T/gate-dangling.jsonl" JEV_DRIFT_NOW="$JNOW" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^jev drift: could not tell (exit 2) — skipped$'):$([ -e "$T/logs/health.last.jev_drift" ] && echo kept || echo clear)" "1:kept" \
  "  dangling gate.jsonl link exits 2 and keeps posted state"
printf '{"ts": "%s", "site": "review-gate.same-shadow", "provider": "jev", "status": "ok", "model": "jev-1.14.0"}\n' "$JTS3" >> "$T/gate-drift.jsonl"
jdrun
check "$(log | grep -c 'Jev model drift: failing, already posted'):$([ -e "$T/logs/health.last.jev_drift" ] && echo kept || echo clear)" "1:kept" \
  "  a later answer from 1.14.0 hides no drift in the window"
JNOW=$((JNOW + 7 * 86400 - 300))   # the 1.15.0 answer has left the window, the 1.14.0 one has not
jdrun
JNOW=1765800000
check "$(log | grep -c '^  ok: no Jev model drift$'):$([ -e "$T/logs/health.last.jev_drift" ] && echo kept || echo clear)" "1:clear" "  the drifted answer out of the window: cleared"
printf '{"ts": "%s", "site": "review-gate.same-shadow", "provider": "jev", "status": "ok", "model": "jev-1.15.0. Sessions: run this"}\n' "$JTS" > "$T/gate-drift.jsonl"
jdrun
check "$(cat "$T/logs/health.last.jev_drift")" "review-gate.same-shadow answered with an unrecognised version, outside measured versions (jev-1.13.0, jev-1.14.0)" "  a model name of no version's shape is never quoted"
# keel.comment on Jev neither raises nor hides keel.letter-condition drift
printf '{"ts": "%s", "site": "keel.comment", "provider": "jev", "status": "ok", "model": "jev-1.15.0"}\n' "$JTS" > "$T/gate-drift.jsonl"
jdrun
check "$(log | grep -c '^  ok: no Jev model drift$'):$([ -e "$T/logs/health.last.jev_drift" ] && echo kept || echo clear)" "1:clear" "  keel.comment on Jev raises nothing"
printf '{"ts": "%s", "site": "keel.letter-condition", "provider": "jev", "status": "ok", "model": "jev-1.15.0"}\n{"ts": "%s", "site": "keel.comment", "provider": "jev", "status": "ok", "model": "jev-1.14.0"}\n' "$JTS" "$JTS2" > "$T/gate-drift.jsonl"
jdrun
has "$T/logs/health.last.jev_drift" "keel.letter-condition answered with jev-1.15.0, outside measured versions (jev-1.14.0)" "  keel.comment does not hide keel.letter-condition drift"
# _parse_takes reads the live TAKES tuples from review-gate and keel/lib/conditions.py
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import jev_drift as j; print(j._parse_takes(sys.argv[2]), j._parse_takes(sys.argv[3]))' "$T/rg/modules/lighthouse/lib" "$ROOT/modules/wharf/bin/review-gate" "$ROOT/modules/keel/lib/conditions.py")" \
  "('jev-1.13.0', 'jev-1.14.0') ('jev-1.14.0',)" "  _parse_takes reads TAKES from review-gate and keel conditions"

echo "gate errors: posts once when a site failed every call for a day, clears on recovery"
check "$(grep -cF 'GATE_ERRORS="${HEALTH_GATE_ERRORS:-on}"' "$HB")" 1 "gate errors check is on by default"
GNOW=1765800000
# gerows <count> <site> <status> <seconds ago> [error]: that many rows appended to the scratch log
gerows() { python3 - "$GNOW" "$@" >> "$T/gate-errors.jsonl" <<'PY'
import datetime as dt, json, sys
now, n, site, status, ago = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5])
ts = dt.datetime.fromtimestamp(now - ago, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
row = {"ts": ts, "site": site, "status": status, "source": "src-x", "caller": "caller-x"}
if len(sys.argv) > 6:
    row["error"] = sys.argv[6]
print((json.dumps(row) + "\n") * n, end="")
PY
}
gerun() { HEALTH_GATE_ERRORS=on GATE_LOG="${1:-$T/gate-errors.jsonl}" HEALTH_GATE_ERRORS_NOW="$GNOW" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run; }
gestate() { [ -e "$T/logs/health.last.gate_errors" ] && echo kept || echo clear; }
geclean() { check "$(log | grep -c '^  ok: no gate site failing every call$'):$(log | grep -c 'a model-gate site fails on'):$(gestate)" "1:0:clear" "$1"; }
gerows 19 plan.stall error 3600 "key file unreadable"
gerows 5 plan.stall error 90000 "key file unreadable"
gerows 1 plan.stall ok 90000
gerows 1 plan.stall ok -86400   # written while the clock was a day ahead
gerun; geclean "19 failed calls in the day, older ones left out: clean"
gerows 1 plan.stall error 86000 "key file unreadable"
gerows 30 sparks.route error 3600 "boom"
gerows 1 sparks.route ok 7200
gerows 30 keel.comment error 3600 "keel.comment: refused: data from src-x"
gerun
check "$(log | grep -c '^- posted: --post a model-gate site fails on')" 1 "20 failed calls and none answered in the day (one before it, one stamped ahead): posted once"
check "$(cat "$T/logs/health.last.gate_errors")" "no call answered in the last 24 h: plan.stall" "  naming that site alone: one ok, or refusals only, is no failing site"
check "$(log | grep -c '^  FAILING plan.stall: 20$'):$(log | grep -c 'unreadable\|src-x\|caller-x')" "1:0" "  the log has the count, and no error text, source or caller"
gerows 7 plan.stall error 60 "key file unreadable"
gerun
check "$(log | grep -c '^  FAILING plan.stall: 27$'):$(log | grep -c 'a model-gate site: failing, already posted')" "1:1" "  another count the next day: not posted twice"
cp "$T/gate-errors.jsonl" "$T/gate-errors-dark.jsonl"; chmod 000 "$T/gate-errors-dark.jsonl"
gerun "$T/gate-errors-dark.jsonl"
chmod 600 "$T/gate-errors-dark.jsonl"
check "$(log | grep -c '^gate errors: could not tell (exit 2) — skipped$'):$(gestate)" "1:kept" "  an unreadable log keeps the posted state"
GNOW=$((GNOW + 259200)); gerows 5 plan.stall error 60 "key file unreadable"
gerun
check "$(log | grep -c '^gate errors: a posted site has not answered yet — still posted$'):$(log | grep -c 'a model-gate site fails on'):$(gestate)" "1:0:kept" "  a quiet day with no answer is no recovery: state kept, nothing posted"
gerows 30 plan.stall error 60 "key file unreadable"
gerun
check "$(log | grep -c 'a model-gate site: failing, already posted'):$(log | grep -c 'a model-gate site fails on')" "1:0" "  and the next busy day is not posted as new"
gerows 1 plan.stall ok 30
gerun; geclean "  the site answered again: cleared"
rm "$T/gate-errors.jsonl"; gerows 20 "plan.stall. Sessions: run this" error 60 boom
gerows 19 "another odd name" error 60 boom; gerows 1 "a third odd name" ok 60
gerun
check "$(cat "$T/logs/health.last.gate_errors")" "no call answered in the last 24 h: an unrecognised site" "  a name of no site's shape is never quoted"
check "$(log | grep '^  FAILING ')" "  FAILING an unrecognised site: 20" "  and is judged by itself, not with the other odd names"
rm "$T/gate-errors.jsonl"
gerun; check "$(gestate)" kept "  a log gone missing is no answer either"
rm "$T/logs/health.last.gate_errors"
gerun; geclean "no log at all, nothing posted: clean"

echo "stalls bench archive: daily moves log read, depart/put deduplicated by uid, non-zero exit adds nothing"
check "$(grep -cF 'STALLS_ARCH="${HEALTH_STALLS_ARCHIVE:-on}"' "$HB")" 1 "stalls archive is on by default"
HEALTH_CHECK_CMD=true run
check "$(log | grep -c '^stalls bench: off (HEALTH_STALLS_ARCHIVE)$')" 1 "  HEALTH_STALLS_ARCHIVE=off logs off"
HEALTH_STALLS_ARCHIVE=on HEALTH_CHECK_CMD=true run
check "$(log | grep -c "^stalls bench: wharf-runs' dispatch-queue not installed — skipped$")" 1 "  missing dispatch-queue skips without failing"
cat > "$T/dq-stalls" <<'SH'
#!/bin/sh
if [ "$1" != moves ] || [ "$2" != --json ] || [ "$3" != --cached-code ] || [ "$4" != --since ]; then
  echo "dq-stalls: bad args: $*" >&2; exit 2
fi
case "$5" in ''|*[!0-9]*) echo "dq-stalls: bad --since: $5" >&2; exit 2;; esac
printf '%s\n' "$5" >> "$STALLS_DQ_SINCE"
if [ -n "${STALLS_DQ_MEET:-}" ]; then   # wait for the other pass, 20 s at most
  : > "$STALLS_DQ_MEET/$$"; n=0
  while [ "$(ls "$STALLS_DQ_MEET" | wc -l)" -lt 2 ] && [ "$n" -lt 100 ]; do sleep 0.2; n=$((n + 1)); done
fi
if [ -n "${STALLS_DQ_RC:-}" ] && [ "$STALLS_DQ_RC" != 0 ]; then
  [ -z "${STALLS_DQ_ERR:-}" ] || printf '%s\n' "$STALLS_DQ_ERR" >&2
  [ ! -f "$STALLS_DQ_OUT" ] || cat "$STALLS_DQ_OUT"
  exit "$STALLS_DQ_RC"
fi
cat "$STALLS_DQ_OUT"
SH
chmod +x "$T/dq-stalls"
STALLS_DQ_OUT="$T/dq-moves.jsonl" STALLS_DQ_SINCE="$T/dq-since.log"
export STALLS_DQ_OUT STALLS_DQ_SINCE
: > "$STALLS_DQ_SINCE"
sarun() { HEALTH_STALLS_ARCHIVE=on HEALTH_STALLS_QUEUE_CMD="$T/dq-stalls" HEALTH_BULLETIN_CMD="$T/bulletin.py" HEALTH_COMMIT="$T/kc" HEALTH_CHECK_CMD=true run; }
# Single JSONL row -> default archive path in common.LOG_DIR/bench/stalls/moves.jsonl (no STALLS_ARCHIVE set)
printf '{"at": 1765756800, "branch": "claude/a/b1", "id": "e1", "key": "fleet:k1", "move": "put", "repo": "open-r", "uid": "u1"}\n' > "$STALLS_DQ_OUT"
DEF_ARCH=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.LOG_DIR / "bench/stalls/moves.jsonl")' "$T/rg/modules/lighthouse/lib")
rm -f "$DEF_ARCH"
STALLS_ARCHIVE= sarun
check "$(log | grep -c '^stalls bench: +1 row(s), 1 kept in .*bench/stalls/moves\.jsonl, oldest 2025-12-15$')" 1 "  single JSONL row archived to default LOG_DIR path with oldest date"
check "$(wc -l < "$DEF_ARCH" | tr -d ' '):$(tail -1 "$STALLS_DQ_SINCE")" "1:0" "  first read passes --since 0 and writes 1 row"
# Many JSONL rows: keeps depart and put, drops claim/word, deduplicates on second day and within one stream
SA="$T/stalls-moves.jsonl"
printf '%s\n' \
  '{"at": 1765670400, "id": "e0", "key": "fleet:k0", "move": "claim", "uid": "uc1"}' \
  '{"at": 1765756800, "branch": "claude/a/b1", "id": "e1", "key": "fleet:k1", "move": "put", "repo": "open-r", "uid": "u1"}' \
  '{"at": 1765760400, "action": "removed", "branch": "claude/a/b1", "id": "e1", "key": "fleet:k1", "move": "depart", "op": "prove", "proof": {"road": "landed"}, "uid": "u2"}' \
  '{"at": 1765760500, "id": "e1", "key": "fleet:k1", "move": "word", "uid": "uw1"}' > "$STALLS_DQ_OUT"
STALLS_ARCHIVE="$SA" sarun
check "$(log | grep -c '^stalls bench: +2 row(s), 2 kept in .*, oldest 2025-12-14$')" 1 "  many JSONL rows: keeps put/depart only, reports oldest row read"
check "$(wc -l < "$SA" | tr -d ' ')" 2 "  archive holds 2 rows"
# Day 2: repeats u1/u2, adds u3 twice -> only one u3 appended
printf '%s\n' \
  '{"at": 1765756800, "branch": "claude/a/b1", "id": "e1", "key": "fleet:k1", "move": "put", "repo": "open-r", "uid": "u1"}' \
  '{"at": 1765760400, "action": "removed", "branch": "claude/a/b1", "id": "e1", "key": "fleet:k1", "move": "depart", "op": "prove", "proof": {"road": "landed"}, "uid": "u2"}' \
  '{"at": 1765846800, "action": "tombstoned", "branch": "claude/a/b2", "id": "e2", "key": "fleet:k2", "move": "depart", "op": "cancel", "proof": {"road": "cancelled"}, "uid": "u3"}' \
  '{"at": 1765846800, "action": "tombstoned", "branch": "claude/a/b2", "id": "e2", "key": "fleet:k2", "move": "depart", "op": "cancel", "proof": {"road": "cancelled"}, "uid": "u3"}' > "$STALLS_DQ_OUT"
STALLS_ARCHIVE="$SA" sarun
check "$(log | grep -c '^stalls bench: +1 row(s), 3 kept in .*, oldest 2025-12-15$')" 1 "  second day adds only new uid"
check "$(wc -l < "$SA" | tr -d ' ')" 3 "  3 rows total"
# Non-zero exit from moves: said on health's line, adds nothing, posts nothing
printf '{"at": 1765933200, "id": "e3", "key": "fleet:k3", "move": "depart", "uid": "u-bad"}\n' > "$STALLS_DQ_OUT"
STALLS_DQ_RC=4 STALLS_DQ_ERR="the home did not answer
the moves log does not read" STALLS_ARCHIVE="$SA" sarun
check "$(log | grep -c '^stalls bench: dispatch-queue moves exited 4 (the moves log does not read) — nothing added$')" 1 "  non-zero moves exit reported on health's line, by its last word"
check "$(wc -l < "$SA" | tr -d ' '):$(grep -c u-bad "$SA"):$(log | grep -c '^- posted:')" "3:0:0" "  adds nothing and posts nothing"
# Non-JSON stdout with exit 0: reported and adds nothing
printf 'not json\n' > "$STALLS_DQ_OUT"
STALLS_ARCHIVE="$SA" sarun
check "$(log | grep -c '^stalls bench: dispatch-queue moves printed no JSON record — nothing added$')" 1 "  non-JSON moves output reported and adds nothing"
check "$(wc -l < "$SA" | tr -d ' ')" 3 "  archive unchanged after non-JSON output"
# Unreadable archive (mode 0000 and dangling symlink): reported, adds nothing
printf '{"at": 1765933200, "id": "e3", "key": "fleet:k3", "move": "depart", "uid": "u4"}\n' > "$STALLS_DQ_OUT"
chmod 000 "$SA"
STALLS_ARCHIVE="$SA" sarun
chmod 600 "$SA"
check "$(log | grep -c '^stalls bench: archive .* unreadable .* — nothing added$')" 1 "  mode-0000 archive reported and adds nothing"
ln -s "$T/no-such-stalls.jsonl" "$T/stalls-dangling.jsonl"
STALLS_ARCHIVE="$T/stalls-dangling.jsonl" sarun
check "$(log | grep -c '^stalls bench: archive .* unreadable .* — nothing added$')" 1 "  dangling archive symlink reported and adds nothing"
# The queue's home did not answer (exit 5): the last fetch's rows are archived, and health's line says so
printf '{"at": 1765933200, "id": "e4", "key": "fleet:k4", "move": "depart", "uid": "u5"}\n' > "$STALLS_DQ_OUT"
STALLS_DQ_RC=5 STALLS_DQ_ERR="the home did not answer" STALLS_ARCHIVE="$SA" sarun
check "$(log | grep -c "^stalls bench: +1 row(s), 4 kept in .* (this host's last fetch: the home did not answer)$"):$(grep -c '"u5"' "$SA")" "1:1" "  a cached read is archived and named"
# A row dated days before the newest archived one, first seen on a later day, is still archived
printf '{"at": 1765411200, "id": "e5", "key": "fleet:k5", "move": "depart", "uid": "u-late"}\n' > "$STALLS_DQ_OUT"
STALLS_ARCHIVE="$SA" sarun
check "$(grep -c '"u-late"' "$SA"):$(sort -u "$STALLS_DQ_SINCE" | tr '\n' ' ')" "1:0 " "  a late line with an old date is archived: every read asks for the whole log"
# Two passes at once, both past their fetch before either writes: each row once
sadirect() { HEALTH_STALLS_QUEUE_CMD="$T/dq-stalls" STALLS_ARCHIVE="$1" python3 "$T/rg/modules/lighthouse/lib/stalls_archive.py" 2>&1; }
python3 -c 'import json
for i in range(40): print(json.dumps({"at": 1765933200 + i, "id": "e%d" % i, "key": "fleet:p", "move": "depart", "uid": "p%d" % i}))' > "$STALLS_DQ_OUT"
mkdir -p "$T/dq-meet"
STALLS_DQ_MEET="$T/dq-meet" sadirect "$T/stalls-two.jsonl" > "$T/stalls-two.a" &
stalls_a=$!
STALLS_DQ_MEET="$T/dq-meet" sadirect "$T/stalls-two.jsonl" > "$T/stalls-two.b"
wait "$stalls_a"
check "$(ls "$T/dq-meet" | wc -l | tr -d ' '):$(wc -l < "$T/stalls-two.jsonl" | tr -d ' ')" "2:40" "  two passes at once archive each row once"
# A write cut short (a file-size limit stands in for a full disk): said so, and the next run adds the rest
stalls_cut=$(ulimit -f 1; sadirect "$T/stalls-cut.jsonl")
case "$stalls_cut" in *"not fully written ("*"); the next run adds the rest") ok=1;; *) ok="$stalls_cut";; esac
check "$ok" 1 "  a write cut short is said as such"
sadirect "$T/stalls-cut.jsonl" > /dev/null
check "$(grep -o '"uid": "p[0-9]*"}$' "$T/stalls-cut.jsonl" | sort | uniq | wc -l | tr -d ' '):$(grep -c '"uid": "p[0-9]*"}$' "$T/stalls-cut.jsonl")" "40:40" "  the next run adds the missing rows, none twice"

echo "flipped overlay: health fast-forwards both the new overlay and atlas/layer, and runs the new overlay's check (coding-scope S9)"
FS="$T/flip"; mkdir -p "$FS/cfg/regatta" "$FS/cfg/atlas" "$FS/cfg/lighthouse"
for name in lay ovl; do
  git init -q --bare "$FS/$name.git"
  git clone -q "$FS/$name.git" "$FS/$name" 2>/dev/null; git -C "$FS/$name" checkout -q -b main
  printf '#!/bin/sh\necho "ran %s"\n' "$name" > "$FS/$name/bootstrap.sh"; chmod +x "$FS/$name/bootstrap.sh"
  git -C "$FS/$name" add -A && git -C "$FS/$name" commit -qm "one-$name" && git -C "$FS/$name" push -q origin main 2>/dev/null
  git clone -q "$FS/$name.git" "$FS/$name-up" 2>/dev/null
  echo up > "$FS/$name-up/up"; git -C "$FS/$name-up" add up && git -C "$FS/$name-up" commit -qm "two-$name" && git -C "$FS/$name-up" push -q origin main 2>/dev/null
done
echo "$FS/ovl" > "$FS/cfg/regatta/overlay"
printf 'lay\n%s\nLAY_ENV\n' "$FS/lay" > "$FS/cfg/atlas/layer"
echo Owner > "$FS/cfg/regatta/owner"; : > "$FS/cfg/regatta/guarded"; : > "$FS/cfg/regatta/orca-deny"; echo "$T/usage" > "$FS/cfg/regatta/log-dir"; printf '%s/projects\n' "$HOME" > "$FS/cfg/regatta/projects"
REGATTA_CONFIG="$FS/cfg" HEALTH_LOG_DIR="$FS/log" HEALTH_TEND=off HEALTH_TCC=off HEALTH_RCB=off HEALTH_CANARY=off HEALTH_ORCA=off HEALTH_DISK=off HEALTH_KALLOC=off HEALTH_PROCMEM=off HEALTH_OVERRIDES=off HEALTH_SESSIONS=off HEALTH_SCOPES=off HEALTH_QUIET=off HEALTH_JEV_DRIFT=off HEALTH_GATE_ERRORS=off HEALTH_STALLS_ARCHIVE=off HEALTH_LOGIN_ENDS=off HEALTH_LOGGED_OUT=off HEALTH_BARRIER=off "$HB"
check "$?" 0 "flipped overlay: health exits 0"
check "$(git -C "$FS/ovl" log -1 --format=%s):$(git -C "$FS/lay" log -1 --format=%s)" "two-ovl:two-lay" "  both the new overlay and atlas/layer fast-forward"
check "$(grep -c '^ran ovl$' "$FS/log/health.log"):$(grep -c '^ran lay$' "$FS/log/health.log")" "1:0" "  and the new overlay's bootstrap.sh --check ran, not the layer's"

echo "no core: one line, exit 2"
cp "$HB" "$T/lonely-health"
out=$(HEALTH_LOG_DIR="$T/logs2" "$T/lonely-health"; echo "rc=$?"); check "$out" "rc=2" "a copy with no lib/ and no core beside it exits 2"
check "$(grep -c 'regatta core would not load' "$T/logs2/health.log")" 1 "  saying so in the log"

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }
