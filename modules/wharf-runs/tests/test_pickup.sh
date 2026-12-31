#!/usr/bin/env bash
# Tests for bin/pickup — a scratch HOME with a repo, a bare origin, a second clone standing in
# for the build Mac, fixture transcripts, a live-session registry and a PR fixture. No network, no
# window opened (PICKUP_NO_START / --dry-run).
#   bash modules/wharf-runs/tests/test_pickup.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B7: the suites moved to tests/)
# the regatta core's hooks/ (common.py), found as the tools find it (lib/core_path.py); wharf's peers by its tool()
CORE="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; print(core_path.find_hooks() or "")' "$B/../lib")"
[ -n "$CORE" ] || { echo "FAIL: the regatta core is missing"; exit 1; }
# wharf's hooks/ (branches.py, checkpoint.py) and bin/ (session_status.py), the folders pickup imports from
WHOOKS="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.tool("branches.py").parent)' "$CORE")"
WBIN="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.tool("session_status.py").parent)' "$CORE")"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -40; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

# a blueprint's front matter is read by PyYAML, installed per user on these Macs: keep its site when HOME
# moves below (bin/blueprintlib.py; dispatch --next and pickup seed read blueprints, wharf-on-orca S5)
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"   # the suite's own config dir, never the login's (config_fixture.sh)
pin_midday   # TODAY below names branches the tools date later: no midnight between (config_fixture.sh)
require_process_probe test_pickup || exit $?
require_tool test_pickup lsof "pickup finds a VS Code window by its listening port through it (its window cases)" || exit $?
# words that wharf's own modules spell (branches.py's archive reason, session_status's waiting label, and
# the peer-side form of an ssh command pickup prints): read from them, so this suite follows their scrub
CONFIRMED="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import branches; print(branches.CONFIRMED)' "$WHOOKS")"
WAITON="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import session_status as s; print(s.WAITING)' "$WBIN")"
RCH=\''"$(head -1 "${REGATTA_CONFIG:-$HOME/.config/regatta}/home")/modules/wharf-runs/bin/rc-hosts"'\'
export HOME="$T/home" GIT_CONFIG_NOSYSTEM=1
# a recursive delete under HOME goes through rm_own: only under this suite's own $T, so a block of the
# suite run outside it (its HOME the real one; F2, 2026-10-25) deletes nothing (the core's check, home_rm)
export ACCOUNTS_FILE="$T/no-accounts.json"   # no registry unless a case names one: the default is the config dir's lighthouse/accounts.json, the real one (B9)
mkdir -p "$HOME/.claude/projects" "$HOME/.claude/sessions" "$HOME/projects"
git config --global user.name Test; git config --global user.email t@example.com
git config --global init.defaultBranch main; git config --global advice.detachedHead false
unset CLAUDE_CONFIG_DIR CLAUDE_CODE_OAUTH_TOKEN CLAUDE_TRANSCRIPT_ARCHIVE PICKUP_NO_START PICKUP_NO_LAUNCH GH_TOKEN GITHUB_TOKEN PICKUP_KEEL
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED  # a dispatch session runs this suite: open and next refuse under it
unset VSCODE_PID PICKUP_VSCODE_WINDOW PICKUP_VSCODE_CLI  # a run inside VS Code must not probe its real windows
# …nor find the real `code` on PATH: the caller's window is 1, no CLI, and a window `code` opens
# is waited for 1 s (2026-10-13: a link only ever goes to a window of the session's own repo)
export PICKUP_VSCODE_WINDOW=1 PICKUP_VSCODE_CLI="$T/no-code" PICKUP_VSCODE_WAIT=1
export PICKUP_PRS="$T/prs.json" CLAUDE_CODE_ENTRYPOINT=claude-vscode
export CLAUDE_CODE_SESSION_ID=eeeeeeee-0000-4000-8000-000000000005
# ssh stands in twice: unreachable by default, so no case reaches a real machine; and, for the
# other-machine cases at the end, a stand-in that runs the command with $PEER_HOME as its home.
printf '#!/bin/sh\necho "ssh: connect to host buildbox port 22: Operation timed out" >&2\nexit 255\n' > "$T/ssh-down"
printf '#!/bin/sh\nwhile [ $# -gt 0 ]; do case "$1" in -o) shift 2;; -*) shift;; *) break;; esac; done\nshift\nHOME="$PEER_HOME" PICKUP_HOST=buildbox exec sh -c "$1"\n' > "$T/ssh-peer"
chmod +x "$T/ssh-down" "$T/ssh-peer"
export PICKUP_SSH="$T/ssh-down"
# This machine is the laptop, wherever the suite runs: every peer case reads buildbox as the other
# one, and on the build Mac the real name made buildbox "this machine" (26 failures, 2026-10-08).
export PICKUP_HOST=laptop
# UI cases exercise a real dispatch refusal, never the live launcher. Dispatch-success cases
# below override this with their own stand-in.
printf '#!/bin/sh\necho "dispatch: no room for this test run" >&2\nexit 2\n' > "$T/dispatch-refuse"
chmod +x "$T/dispatch-refuse"; export PICKUP_DISPATCH="$T/dispatch-refuse"
P() { python3 "$B/pickup" "$@" > "$T/out" 2>&1; echo $?; }
# PSR: P as a sandboxed Mac session runs it — every `ps` refused at the exec with EPERM, each refusal a line
# of $T/ps.refused (ps_refused.py; sandboxed-seed, docs/sandboxed-seed-2026-11-04.md)
PSR_PY="$(cd "$(dirname "$0")" && pwd)/ps_refused.py"
PSR() { : > "$T/ps.refused"; PS_REFUSED_LOG="$T/ps.refused" python3 "$PSR_PY" "$B/pickup" "$@" > "$T/out" 2>&1; echo $?; }
slug() { python3 -c 'import re,sys;print(re.sub(r"[^A-Za-z0-9]","-",sys.argv[1]))' "$1"; }
# commit <dir> <file> <session8> <prompt>: a checkpoint-shaped commit, as checkpoint.py writes it
commit() {
  (cd "$1" && echo "$4" > "$2" && git add "$2" && git commit -qF - <<EOF
Work on $2

Prompt:
> $4

Co-Authored-By: Claude <noreply@anthropic.com>
Claude-Session: $3
EOF
  )
}

O="$T/origin.git"; git init -q --bare "$O"
mkdir -p "$HOME/projects/demo/.claude" && cd "$HOME/projects/demo" && git init -q .
R=$(pwd -P)
echo '{"checkpoint": true, "main": "main"}' > .claude/workflow.json
printf '.env\n.claude/worktrees/\n.claude/settings.local.json\n' > .gitignore; echo "SECRET=x" > .env
git add -A && git commit -qm init && git remote add origin "$O" && git push -q origin main
A=aaaaaaaa-0000-4000-8000-000000000001; C=cccccccc-0000-4000-8000-000000000003
BA=claude/laptop/2026-09-24-alpha; BB=claude/buildbox/2026-09-23-beta
BC=claude/laptop/2026-09-22-gamma; BD=claude/laptop/2026-09-20-delta
WA="$R/.claude/worktrees/alpha"

git worktree add -q "$WA" -b $BA main && commit "$WA" a.txt aaaaaaaa "fix the alpha widget"
git -C "$WA" push -q -u origin $BA && git branch -q $BA-raw $BA
git clone -q "$O" "$T/buildbox" && git -C "$T/buildbox" checkout -qb $BB
commit "$T/buildbox" b.txt bbbbbbbb "make beta faster" && git -C "$T/buildbox" push -q origin $BB
git worktree add -q "$T/g" -b $BC main && commit "$T/g" c.txt cccccccc "rework gamma" && git worktree remove "$T/g"
git worktree add -q "$T/d" -b $BD main && commit "$T/d" d.txt dddddddd "delta" && git -C "$T/d" push -q origin $BD
git worktree remove "$T/d" && git branch -q -D $BD
BE=claude/laptop/2026-09-21-epsilon   # pushed with nothing main lacks: already in main
git push -q origin main:refs/heads/$BE && git fetch -q origin
# sib: a sibling repo a demo session committed in (`cd sib && git …`), so its transcript is demo's
S=55555555-0000-4000-8000-000000000007; BS=claude/laptop/2026-09-25-sibling
mkdir -p "$HOME/projects/sib" && git -C "$HOME/projects/sib" init -q . && echo s > "$HOME/projects/sib/s.txt"
git -C "$HOME/projects/sib" add -A && git -C "$HOME/projects/sib" commit -qm init
SIB=$(cd "$HOME/projects/sib" && pwd -P)
git -C "$SIB" worktree add -q "$T/s" -b $BS main && commit "$T/s" s2.txt 55555555 "the sibling change" && git -C "$SIB" worktree remove "$T/s"
# zeta: idle for days, its content reached main by another route — hooks/branches.py proves it
BZ=claude/laptop/2026-09-19-zeta; OLD=2026-09-19T10:00:00
git worktree add -q "$T/z" -b $BZ main && echo z > "$T/z/z.txt" && git -C "$T/z" add z.txt
GIT_AUTHOR_DATE=$OLD GIT_COMMITTER_DATE=$OLD git -C "$T/z" commit -qm zeta && git -C "$T/z" push -q origin $BZ
git worktree remove "$T/z" && git branch -q -D $BZ
echo z > z.txt && git add z.txt && git commit -qm "zeta, carried" && git push -q origin main && git fetch -q origin
# eta: its PR merged, but its worktree still holds an uncommitted file — the remaining work
BH=claude/laptop/2026-09-20-eta; WH="$R/.claude/worktrees/eta"
git worktree add -q "$WH" -b $BH main && commit "$WH" h.txt hhhhhhhh "eta" && git -C "$WH" push -q origin $BH
git merge -q --ff-only $BH && git push -q origin main && git fetch -q origin && echo more > "$WH/h.txt"

cat > "$PICKUP_PRS" <<EOF
[{"number": 1, "state": "open", "draft": true, "title": "WIP: alpha", "html_url": "https://example.test/pull/1",
  "updated_at": "2026-09-25T06:00:00Z", "head": {"ref": "$BA"}, "body": "Agent work in progress on **laptop**, session \`aaaaaaaa\`."},
 {"number": 2, "state": "closed", "merged_at": "2026-09-24T00:00:00Z", "title": "Delta", "html_url": "https://example.test/pull/2",
  "updated_at": "2026-09-24T00:00:00Z", "head": {"ref": "$BD"}, "body": ""},
 {"number": 3, "state": "open", "draft": true, "title": "WIP: beta", "html_url": "https://example.test/pull/3",
  "updated_at": "2026-09-24T06:00:00Z", "head": {"ref": "$BB"}, "body": "Agent work in progress on **buildbox**, session \`bbbbbbbb\`."},
 {"number": 5, "state": "closed", "merged_at": "2026-09-21T00:00:00Z", "title": "Eta", "html_url": "https://example.test/pull/5",
  "updated_at": "2026-09-21T00:00:00Z", "head": {"ref": "$BH"}, "body": ""}]
EOF

# transcript <file> <session> <cwd> <branch> <title> <relocatedCwd> <worktree path or ""> <prompt>
transcript() {
  mkdir -p "$(dirname "$1")"
  python3 - "$@" <<'PY'
import json, sys
f, sid, cwd, branch, title, reloc, wt, prompt = sys.argv[1:9]
rec = lambda r: json.dumps(r, separators=(",", ":"))
lines = [rec({"type": "worktree-state", "worktreeSession": {"worktreePath": wt, "worktreeBranch": branch, "sessionId": sid} if wt else None}),
         rec({"parentUuid": None, "isSidechain": False, "type": "user", "message": {"role": "user", "content": prompt},
              "uuid": "u1", "timestamp": "2026-09-25T06:00:00.000Z", "entrypoint": "claude-vscode", "cwd": cwd,
              "sessionId": sid, "gitBranch": branch, "origin": {"kind": "human"}}),
         rec({"parentUuid": "u1", "isSidechain": False, "type": "assistant", "timestamp": "2026-09-25T06:01:00.000Z",
              "message": {"role": "assistant", "content": [{"type": "text", "text": "Done with the first part; next is its test case, then deploy."}]},
              "uuid": "a1", "cwd": cwd, "sessionId": sid, "gitBranch": branch, "entrypoint": "claude-vscode"}),
         rec({"type": "ai-title", "aiTitle": title, "sessionId": sid}),
         rec({"type": "relocated", "sessionId": sid, "relocatedCwd": reloc})]
open(f, "a").write("\n".join(lines) + "\n")
PY
}
# usage <file> <sid> <branch> <ctx> <age_min> [5m | synthetic | agent | sorted]: one API call
# as a transcript records it — the tool result that began the request age_min ago, then the
# assistant record 8 s later (message before type, as real ones are) whose usage sums to ctx:
# 2 input + 300 written (the 1 h bucket, or the 5 min one) + the rest read. `synthetic` is the
# stand-in Claude Code writes for an error, no tool result — given real usage here, so only its
# model marks it; `agent` is an Agent tool's result, which carries a usage object of its own;
# `sorted` writes both records with their keys sorted, timestamp before type.
usage() {
  python3 - "$@" <<'PY'
import datetime, json, sys
f, sid, branch, ctx, age = sys.argv[1:6]
kind = sys.argv[6] if len(sys.argv) > 6 else ""
t0 = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=float(age))
iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S.000Z")
rec = lambda r: json.dumps(r, separators=(",", ":"))
ctx = int(ctx)
use = {"input_tokens": 2, "cache_creation_input_tokens": 300, "cache_read_input_tokens": ctx - 302, "output_tokens": 40,
       "cache_creation": {"ephemeral_1h_input_tokens": 0 if kind == "5m" else 300, "ephemeral_5m_input_tokens": 300 if kind == "5m" else 0}}
model = "claude-opus-5-5"
if kind == "sorted":
    rec = lambda r: json.dumps(r, separators=(",", ":"), sort_keys=True)
user = {"parentUuid": "a", "isSidechain": False, "type": "user", "message": {"role": "user",
        "content": [{"type": "tool_result", "tool_use_id": "t", "content": "ok"}]},
        "uuid": "u", "timestamp": iso(t0), "sessionId": sid, "gitBranch": branch}
if kind == "agent":
    user["toolUseResult"] = {"status": "completed", "usage": {"input_tokens": 5, "output_tokens": 900}}
lines = [rec(user)]
if kind == "synthetic":
    model, lines = "<synthetic>", []
lines.append(rec({"parentUuid": "u", "isSidechain": False, "message": {"model": model, "role": "assistant",
                  "content": [{"type": "text", "text": "ok"}], "usage": use},
                  "type": "assistant", "uuid": "a", "timestamp": iso(t0 + datetime.timedelta(seconds=8)),
                  "sessionId": sid, "gitBranch": branch}))
open(f, "a").write("\n".join(lines) + "\n")
PY
}
PA="$HOME/.claude/projects/$(slug "$WA")/$A.jsonl"         # parked: closed inside its worktree
PC="$HOME/.claude/projects/$(slug "$R")/$C.jsonl"          # exited its worktree before closing
PE="$HOME/.claude/projects/$(slug "$R")/$CLAUDE_CODE_SESSION_ID.jsonl"
transcript "$PA" $A "$WA" $BA "Alpha widget fix" "$WA" "$WA" "fix the alpha widget"
mkdir -p "${PA%.jsonl}/subagents" && echo '{}' > "${PA%.jsonl}/subagents/agent-1.jsonl"
transcript "$PC" $C "$R" $BC "Gamma rework" "$R" "" "rework gamma"
echo '{"type":"custom-title","customTitle":"demo: gamma","sessionId":"'$C'"}' >> "$PC"
echo '{"type":"pr-link","sessionId":"'$C'","prNumber":3,"prRepository":"other/repo"}' >> "$PC"
transcript "$HOME/.claude/projects/$(slug "$R")/$S.jsonl" $S "$R" main "Sibling work" "$R" "" "change sib too"
transcript "$PE" $CLAUDE_CODE_SESSION_ID "$R" main "Pickup" "$R" "" \
  "<command-message>pickup</command-message>
<command-name>/pickup</command-name>
<command-args>the alpha thing</command-args>"

echo "list"
check "$(P list --no-fetch)" "0" "exit 0"
has "$T/out" "4 open" "alpha, beta, gamma, eta are open"
has "$T/out" "eta · claude/laptop/2026-09-20-eta" "a merged PR does not launch a branch whose worktree holds uncommitted work"
has "$T/out" "(1 uncommitted)" "…and the count says why"
hasnt "$T/out" " eta (launched" "…so it is never in the not-open line"
has "$T/out" "session aaaaaaaa \"Alpha widget fix\" · closed" "alpha's session found through its parked transcript"
has "$T/out" "parked in its worktree" "…and it is flagged parked"
has "$T/out" "from buildbox" "beta says where it was made"
has "$T/out" "only on origin" "…and that it exists only there"
has "$T/out" "commits name: bbbbbbbb" "…and names its session from the commit trailer"
has "$T/out" "last asked: \"make beta faster\"" "the last prompt comes from the checkpoint body"
has "$T/out" "session cccccccc \"demo: gamma\"" "a /rename title beats the ai-title"
has "$T/out" "delta (launched: PR #2 merged)" "a merged branch is not a candidate"
has "$T/out" "zeta (launched: " "…nor one hooks/branches.py proves on origin/main"
has "$T/out" "epsilon (in main)" "…nor one with nothing main lacks"
hasnt "$T/out" "alpha-raw" "-raw backups are never listed"
has "$T/out" "this session: claude-vscode, 0 earlier prompt(s)" "a session that only ran /pickup counts as fresh"

echo "the /move marker in list and show (teleport design E4)"
MA="$(git -C "$WA" rev-parse --absolute-git-dir)/claude"; mkdir -p "$MA"
echo "{\"to\":\"buildbox\",\"session\":\"65046969-aaaa\",\"at\":$(date +%s),\"branch\":\"$BA\",\"pending\":false}" > "$MA/teleported.json"
check "$(P list --no-fetch)" "0" "list with a marked worktree"
has "$T/out" "    ⇢ moved to buildbox (session 65046969, just now)" "…names where it went"
check "$(P show alpha --no-fetch)" "0" "show it"
has "$T/out" "  moved     ⇢ moved to buildbox (session 65046969, just now)" "…on its own line"
echo "{\"to\":\"laptop\",\"at\":$(date +%s),\"branch\":\"$BA\",\"pending\":true}" > "$MA/teleported.json"
P list --no-fetch >/dev/null
has "$T/out" "⇢ waiting for laptop (prepared just now)" "a pending marker: waiting for the target"
rm "$MA/teleported.json"
P list --no-fetch >/dev/null
hasnt "$T/out" "⇢" "no marker, no line"

echo "resolve"
check "$(P show a --no-fetch)" "2" "a part matching several branches is ambiguous (exit 2)"
has "$T/out" "  $BD" "…and lists them, launched ones included (open refuses those)"
check "$(P show pr3 --no-fetch)" "0" "pr3 resolves"
has "$T/out" "$BB" "…to beta"
hasnt "$T/out" "cccccccc" "another repo's PR #3 linked in a transcript does not attach its session"
check "$(P show aaaaaaaa --no-fetch)" "0" "a session prefix resolves"
has "$T/out" "handoff   vscode — reopen it in a VS Code tab (unparked first)" "…to alpha, with the VS Code handoff"
check "$(P open delta --no-fetch)" "1" "a launched branch is refused"
has "$T/out" "already on main (PR #2 merged)" "…with the reason"
check "$(P open zeta --no-fetch)" "1" "so is one proved launched another way"
check "$(P open 2026-09-20-eta --dry-run --no-fetch)" "0" "one with a merged PR and a dirty worktree is not refused"
hasnt "$T/out" "already on main" "…its uncommitted file is the work"

echo "a large session: reopen or fresh, as a choice (docs/record/pickup-cold-handoff-2026-09-29.md)"
check "$(P show gamma --no-fetch)" "0" "a transcript with no usage at all"
hasnt "$T/out" "context   " "…prints no context line (fail-open: the old behaviour)"
python3 - "$PA" $A $BA <<'PY'
import json, sys
f, sid, branch = sys.argv[1:4]
say = lambda text: json.dumps({"parentUuid": "a1", "isSidechain": False, "type": "assistant", "timestamp": "2026-09-25T06:02:00.000Z",
                               "message": {"role": "assistant", "content": [{"type": "text", "text": text}]},
                               "uuid": "a2", "sessionId": sid, "gitBranch": branch}, separators=(",", ":"))
open(f, "a").write(say("The widget test passes; the deploy is the last step and waits for your go.") + "\n"
                   + say("Long reply " + "x" * 3000) + "\n")
PY
usage "$PA" $A $BA 62000 200        # its first call: what a fresh session costs here
usage "$PA" $A $BA 180000 190
gd=$(git -C "$WA" rev-parse --absolute-git-dir); mkdir -p "$gd/claude"
echo "{\"session\":\"dead0000-0000-4000-8000-000000000000\",\"branch\":\"$BA\",\"seen\":$(date +%s)}" > "$gd/claude/owner.json"
wts=$(git -C "$R" worktree list --porcelain)
check "$(P show alpha --no-fetch)" "0" "180k, idle 3 h: show"
has "$T/out" "context   180k tokens · last call" "…the context, measured from the last usage record"
has "$T/out" "1 h cache: cold · fresh here ≈ 62k" "…cold after the hour, and the fresh base from this repo's first calls"
has "$T/out" "choice    fresh (recommended) — 180k tokens, idle 3 h (1 h cache, cold): reopening re-writes ~180k at 2×" "…fresh recommended, with the reason"
has "$T/out" "choice    reopen — the whole conversation, at 180k per call" "…and the other exit"
check "$(P open alpha --no-fetch)" "3" "open stops for the choice (exit 3)"
has "$T/out" "choice    fresh (recommended)" "…printing both exits"
has "$T/out" "choose: pickup open '$BA' --reopen | --fresh" "…and the two commands"
check "$([ -f "$PA" ] && echo parked)" "parked" "…the transcript is still parked"
check "$(git -C "$R" worktree list --porcelain)" "$wts" "…no worktree added (and gamma's case below has none to reuse)"
check "$([ -f "$gd/claude/owner.json" ] && echo kept)" "kept" "…no lock touched"
rm -f "$gd/claude/owner.json"
Q=9aaaaaaa-0000-4000-8000-000000000009
transcript "$HOME/.claude/projects/$(slug "$R")/$Q.jsonl" $Q "$R" main "Other work" "$R" "" "something else first"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open alpha --fresh --no-fetch)" "0" "--fresh from a session with other work"
has "$T/out" "→ new-tab: fresh, as asked" "…opens a new tab"
has "$T/out" "prompt=%2Fpickup%20%27claude%2Flaptop%2F2026-09-24-alpha%27%20--fresh" "…pre-filled with /pickup '<branch>' --fresh"
check "$(CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_NO_START=1 P open alpha --fresh --no-fetch)" "0" "…from a terminal"
has "$T/out" "not opened (PICKUP_NO_START) in $R: claude --name 'demo: alpha' '/pickup '\"'\"'$BA'\"'\"' --fresh'" "…a new Terminal window running it (R1)"
# --account (multi-account design E4): a registry, a secondary config dir, a stub claude for the probe
mkdir -p "$HOME/.acct-b"
# both homes signed in (lighthouse's login guard: account never picks a home with no login), merged into what each
# .claude.json holds; the logins file describes no row, so the primary is judged as before
cat > "$T/signin.py" <<'SIGNIN'
import json, sys
home, cj, sub, u = sys.argv[1:5]   # the home folder given alone, its parts joined here
p, d = home + "/" + cj, home + "/" + sub
try:
    cur = json.load(open(p))
except (OSError, ValueError):
    cur = {}
cur = cur if isinstance(cur, dict) else {}
cur["oauthAccount"] = {"accountUuid": u}
json.dump(cur, open(p, "w"))
json.dump({"claudeAiOauth": {"accessToken": "t"}}, open(d + "/.credentials.json", "w"))
SIGNIN
python3 "$T/signin.py" "$HOME" .acct-b/.claude.json .acct-b u-acct-b
python3 "$T/signin.py" "$HOME" .claude.json .claude u-acct-a
echo '{"logins": {}}' > "$T/logins.json"; export ACCOUNT_LOGINS="$T/logins.json"
printf '{"accounts":[{"label":"acct-b","home":"~/.acct-b","rules":{"week_max":70,"window_max":50}},{"label":"acct-a","home":"~/.claude","primary":true,"rules":{"week_max":95,"window_max":80}}]}' > "$T/accounts.json"
cat > "$T/claude-usage" <<'STUB'
#!/bin/sh
cat > /dev/null
set -- $(cat "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/stub-usage")
echo "{\"type\":\"control_response\",\"response\":{\"subtype\":\"success\",\"request_id\":\"u1\",\"response\":{\"rate_limits\":{\"five_hour\":{\"utilization\":$1},\"seven_day\":{\"utilization\":$2}}}}}"
STUB
chmod +x "$T/claude-usage"
AC() { ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_CLAUDE="$T/claude-usage" CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P "$@"; }
echo "10 20" > "$HOME/.acct-b/stub-usage"; echo "10 20" > "$HOME/.claude/stub-usage"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --no-fetch)" "0" "--account auto: a fresh Terminal window on a secondary with room"
has "$T/out" "account acct-b: week 20% < 70%" "…says which account and why"
has "$T/out" "in $R: CLAUDE_CONFIG_DIR=$HOME/.acct-b claude --name 'demo: alpha · acct-b'" "…runs under its config dir, the label in the session name (R6)"
rm -f "$HOME/.acct-b/usage-probe.json" "$HOME/.claude/usage-probe.json"; echo "10 80" > "$HOME/.acct-b/stub-usage"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --no-fetch)" "0" "the secondary short → the primary"
has "$T/out" "in $R: claude --name 'demo: alpha' '/pickup" "…no env, no label"
rm -f "$HOME/.acct-b/usage-probe.json" "$HOME/.claude/usage-probe.json"; echo "10 99" > "$HOME/.claude/stub-usage"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --no-fetch)" "3" "every account short → exit 3"
has "$T/out" "no account may start $BA now — acct-b: week 80% ≥ 70%" "…naming each, nothing opened"
check "$(AC open alpha --fresh --account acct-b --no-fetch)" "1" "a VS Code tab on a named secondary is refused"
has "$T/out" "a VS Code tab runs on its window's login ($HOME/.claude), not acct-b; use --terminal" "…with the way that works"
check "$(AC open alpha --fresh --account acct-a --no-fetch)" "0" "a VS Code tab on this window's own login, named, is kept"
has "$T/out" "→ new-tab: fresh, as asked" "…and opens the tab"
check "$(AC open alpha --fresh --no-fetch)" "0" "a VS Code tab with --account auto stays on the primary, no pick"
has "$T/out" "→ new-tab: fresh, as asked" "…and opens as before"
rm -f "$HOME/.acct-b/usage-probe.json" "$HOME/.claude/usage-probe.json"; echo "10 80" > "$HOME/.acct-b/stub-usage"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --account acct-b --no-fetch)" "3" "a named account past its own rules is refused"
has "$T/out" "--account acct-b: week 80% ≥ 70% (week ceiling)" "…naming the rule"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --account acct-b --force --no-fetch)" "0" "…--force runs it there anyway"
has "$T/out" "in $R: CLAUDE_CONFIG_DIR=$HOME/.acct-b claude --name 'demo: alpha · acct-b'" "…under its config dir, its label in the name"
# work-account E2: a secondary this repo is routed off (another tenant's; a deny list until deny-drift) is skipped, and refused by name
printf '{"accounts":[{"label":"acct-b","home":"~/.acct-b","rules":{"week_max":70,"window_max":50}},{"label":"acct-a","home":"~/.claude","primary":true,"rules":{"week_max":95,"window_max":80},"tenant":"own"}],"tenants":{"own":{"repos":["demo"]}}}' > "$T/accounts.json"
rm -f "$HOME/.acct-b/usage-probe.json" "$HOME/.claude/usage-probe.json"; echo "10 20" > "$HOME/.acct-b/stub-usage"; echo "10 20" > "$HOME/.claude/stub-usage"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --no-fetch)" "0" "a secondary the repo is routed off → the primary"
has "$T/out" "in $R: claude --name 'demo: alpha' '/pickup" "…no env, no label"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --account acct-b --no-fetch)" "3" "…and --account acct-b is refused here"
has "$T/out" "--account acct-b: demo is own's: it runs on acct-a only (tenants)" "…naming the tenant"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --account acct-b --force --no-fetch)" "3" "…and --force never crosses tenancy"
printf '{"accounts":[{"label":"acct-b","home":"~/.acct-b","rules":{"week_max":70,"window_max":50}},{"label":"acct-a","home":"~/.claude","primary":true,"rules":{"week_max":95,"window_max":80}}]}' > "$T/accounts.json"
rm -f "$HOME/.acct-b/usage-probe.json" "$HOME/.claude/usage-probe.json"; echo "10 80" > "$HOME/.acct-b/stub-usage"
before=$(git -C "$R" worktree list | wc -l)
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --terminal --account acct-b --no-fetch)" "3" "a Terminal reopen on a named account past its rules is refused"
check "$(git -C "$R" worktree list | wc -l)" "$before" "…before any worktree, lock or fork was touched (code review S1)"
check "$(AC open alpha --here --account acct-b --no-fetch)" "0" "--here with a named account"
has "$T/out" "⚠ --account acct-b not applied: here starts nothing" "…says the account was not applied"
printf '{"accounts":[{"label":"gone","home":"~/.acct-gone"},{"label":"oa","provider":"codex","home":"~/.codex-oa"},{"label":"off","home":"~/.acct-b","enabled":false},{"label":"acct-a","home":"~/.claude","primary":true}]}' > "$T/accounts.json"
for a in gone oa off; do
  check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --account $a --no-fetch)" "1" "--account $a is refused, no traceback"
done
has "$T/out" "off is disabled" "…a disabled row says so"
echo '{"accounts": [' > "$T/accounts.json"
check "$(CLAUDE_CODE_ENTRYPOINT=cli AC open alpha --fresh --no-fetch)" "0" "a broken registry never blocks a start"
has "$T/out" "⚠ account pick failed" "…it says so and uses the default login"
rm_own "$HOME/.acct-b" "$HOME/.claude/usage-probe.json" "$HOME/.claude/stub-usage"
check "$([ -f "$PA" ] && echo parked)" "parked" "…the old transcript untouched"
check "$(PICKUP_NO_START=1 P open alpha --fresh --no-fetch)" "0" "--fresh from a session that did nothing else"
has "$T/out" "→ here: fresh, as asked: this session adopts it with the bundle" "…adopts it here"
has "$T/out" "→ adopt it here: EnterWorktree $WA" "…in its worktree"
has "$T/out" "Continues session aaaaaaaa \"Alpha widget fix\" — 180k tokens, closed 3 h ago; its transcript is untouched: pickup open '$BA' --reopen" "…the bundle names the old session and the way back"
check "$(grep -c '^  replied: ' "$T/out")" "3" "…with its last three replies (D1)"
has "$T/out" "replied: Long reply $(printf 'x%.0s' $(seq 1 2488))…" "…a long one cut at exactly 2,500 characters"
check "$([ -f "$PA" ] && echo parked)" "parked" "…and the old transcript is never unparked"
usage "$PA" $A $BA 180000 21
check "$(P show alpha --no-fetch)" "0" "180k, idle 20 min"
has "$T/out" "1 h cache: warm" "…is warm"
has "$T/out" "choice    fresh (recommended) — 180k tokens, idle 20 min (1 h cache, warm): reopening reads 180k per call" "…fresh still recommended, warmth in the reason (D2 b)"
check "$(P open alpha --dry-run --no-fetch)" "3" "…and open still asks"
usage "$PA" $A $BA 180000 10 5m
check "$(P show alpha --no-fetch)" "0" "a 5-minute cache, 10 min idle"
has "$T/out" "5 min cache: cold" "…is cold"
has "$T/out" "re-writes ~180k at 1.25×" "…at that TTL's price"
usage "$PA" $A $BA 99600 9
check "$(P show alpha --no-fetch)" "0" "99,600 tokens"
has "$T/out" "context   99k tokens" "…reads 99k, never a 100k without its choice"
usage "$PA" $A $BA 600000 9; usage "$PA" $A $BA 90000 8
check "$(P show alpha --no-fetch)" "0" "compaction: 600k, then 90k"
has "$T/out" "context   90k tokens" "…the last call wins"
hasnt "$T/out" "choice" "…under 100k, no choice"
check "$(P open alpha --dry-run --no-fetch)" "0" "…and open proceeds as before"
usage "$PA" $A $BA 180000 190; usage "$PA" $A $BA 5000 189 synthetic
check "$(P show alpha --no-fetch)" "0" "a synthetic record after the last call"
has "$T/out" "context   180k tokens" "…is skipped"
check "$(P open alpha --fresh --here --no-fetch)" "2" "--fresh --here is refused (exit 2)"
check "$(P open alpha --fresh --reopen --no-fetch)" "2" "--fresh --reopen is refused (exit 2)"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open alpha --fresh --note 'and finish the deploy' --no-fetch)" "0" "--fresh --note"
has "$T/out" "%27claude%2Flaptop%2F2026-09-24-alpha%27%20--note%20%27and%20finish%20the%20deploy%27%20--fresh" "…the note travels in the new tab's command"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open alpha --session aaaaaaaa --fresh --no-fetch)" "0" "--fresh --session"
has "$T/out" "%27%20--session%20aaaaaaaa%20--fresh" "…the session picked travels too"
check "$(P open alpha --session aaaaaaaa --note 'x y' --no-fetch)" "3" "the choice, after --session and --note"
has "$T/out" "choose: pickup open '$BA' --session aaaaaaaa --note 'x y' --reopen | --fresh" "…names the rerun with both"
usage "$PA" $A $BA 185000 80; usage "$PA" $A $BA 185000 35 agent
check "$(P show alpha --no-fetch)" "0" "an Agent tool's result began the last request, 35 min ago"
has "$T/out" "1 h cache: warm" "…its own usage object does not hide it: warm"
echo "  (gamma: sorted keys, and a large session with no worktree yet)"
usage "$PC" $C $BC 150000 190 sorted
check "$(P show gamma --no-fetch)" "0" "a transcript whose keys are sorted (timestamp before type)"
has "$T/out" "context   150k tokens · last call" "…is measured"
has "$T/out" "(idle 3 h) · 1 h cache: cold" "…with its times read"
check "$(P open gamma --no-fetch)" "3" "open stops for the choice"
check "$([ -d "$R/.claude/worktrees/gamma" ] || echo none)" "none" "…before any worktree is made"
check "$(cd "$SIB" && CLAUDE_CODE_SESSION_ID=$Q P open gamma --repo "$R" --no-fetch)" "3" "from another repo's window"
has "$T/out" "choose: pickup open '$BC' --repo $R --reopen | --fresh" "…the rerun carries --repo"
check "$(cd "$SIB" && CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open gamma --repo "$R" --fresh --no-fetch)" "0" "…--fresh from there"
has "$T/out" "→ window: fresh, as asked: a new Terminal window in that repo adopts it" "…opens a Terminal window, never a tab of this one"
has "$T/out" "in $R: claude --name 'demo: gamma'" "…running from that repo"
check "$(cd "$SIB" && CLAUDE_CODE_SESSION_ID= PICKUP_NO_START=1 P open gamma --repo "$R" --fresh --no-fetch)" "0" "…and from a plain shell"
has "$T/out" "→ window" "…a window too: a shell is no session to adopt anything"
check "$(CLAUDE_CODE_SESSION_ID= PICKUP_NO_START=1 P open gamma --fresh --no-fetch)" "0" "a plain shell in the repo itself"
has "$T/out" "→ window" "…a window as well"
usage "$PC" $C $BC 50000 189   # back under the line for the blocks below

echo "vscode handoff, parked transcript (--reopen: the choice made)"
check "$(P open alpha --reopen --dry-run --no-fetch)" "0" "dry run"
has "$T/out" "would move aaaaaaaa's transcript back" "dry run names the unpark"
has "$T/out" "session=$A&prompt=Picked%20up%20with%20%2Fpickup" "…and the URL, session and pre-filled prompt"
check "$([ -f "$PA" ] && echo still)" "still" "dry run moved nothing"
check "$(PICKUP_NO_START=1 P open alpha --reopen --no-fetch)" "0" "open"
PA2="$HOME/.claude/projects/$(slug "$R")/$A.jsonl"
check "$([ -f "$PA2" ] && [ ! -f "$PA" ] && echo moved)" "moved" "the transcript is back in the repo's slug"
check "$([ -f "${PA2%.jsonl}/subagents/agent-1.jsonl" ] && echo moved)" "moved" "…with its <id>/ folder"
check "$(tail -1 "$PA2")" "{\"type\":\"relocated\",\"sessionId\":\"$A\",\"relocatedCwd\":\"$R\"}" "…ending in ExitWorktree's relocated stamp, compact"
has "$T/out" "not opened (PICKUP_NO_START): vscode://anthropic.claude-code/open?windowId=1&session=$A" "the handoff URL"
has "$T/out" "Worktree: $WA — clean; main has 2 commit(s) this branch lacks." "the prompt names the worktree, its state and how far main moved"
check "$(P show alpha --no-fetch)" "0" "show after the unpark"
hasnt "$T/out" "parked" "…no longer parked"

echo "running session"
start=$(TZ=UTC LC_ALL=C ps -o lstart= -p $$ | xargs)
echo "{\"pid\":$$,\"sessionId\":\"$A\",\"cwd\":\"$WA\",\"procStart\":\"$start\",\"entrypoint\":\"claude-vscode\",\"status\":\"idle\"}" > "$HOME/.claude/sessions/$$.json"
check "$(PICKUP_NO_START=1 P open alpha --no-fetch)" "0" "open a running session"
has "$T/out" "→ live: its session is running now" "…is refused as live"
has "$T/out" "nothing was opened or changed" "…and says nothing changed"
A2=a2a2a2a2-0000-4000-8000-000000000008
transcript "$HOME/.claude/projects/$(slug "$R")/$A2.jsonl" $A2 "$R" $BA "Alpha, an older try" "$R" "" "try alpha another way"
check "$(PICKUP_NO_START=1 P open alpha --session a2a2a2a2 --no-fetch)" "0" "--session picks a closed one while the first runs"
has "$T/out" "→ vscode: reopen it in a VS Code tab" "…and reopens it, judged on the one picked (a traceback before)"
check "$(P open alpha --here --dry-run --no-fetch)" "0" "--here on a branch whose session is running here (/finish <branch>)"
has "$T/out" "⚠ session aaaaaaaa \"Alpha widget fix\" worked on this branch and is running here (idle, pid $$)" "…warns, naming it"
has "$T/out" "end it first: close it where it runs" "…and how to end it"
echo "{\"pid\":$$,\"sessionId\":\"$A\",\"procStart\":\"Mon Jan  1 00:00:00 2001\"}" > "$HOME/.claude/sessions/$$.json"
check "$(P show alpha --no-fetch)" "0" "a registry entry whose procStart does not match"
has "$T/out" "handoff   vscode" "…is a reused pid, not a running session"
# sandboxed-seed: with ps refused the start cannot be read, so the live pid reads as its session running —
# as an entry with no procStart does, on the side every reader refuses on (never reopened beside it)
check "$(PICKUP_NO_START=1 PSR open alpha --no-fetch)" "0" "the same entry with ps refused (a sandboxed session): no traceback"
has "$T/out" "→ live: its session is running now" "…the start unreadable: read as running, so nothing reopens beside it"
hasnt "$T/out" "Traceback" "…never the PermissionError"
check "$(grep -c -- '-o lstart=' "$T/ps.refused")" "1" "…and the start was asked, and refused"
rm -f "$HOME/.claude/sessions/$$.json"

echo "adopt here: a branch made on the other machine"
check "$(PICKUP_NO_START=1 P open beta --no-fetch)" "0" "open"
has "$T/out" "→ here: no transcript for it on buildbox: this session adopts it" "no session here, a fresh session adopts"
check "$(git -C "$R/.claude/worktrees/beta" rev-parse --abbrev-ref '@{u}')" "origin/$BB" "the worktree tracks origin"
check "$(readlink "$R/.claude/worktrees/beta/.env")" "$R/.env" ".env is linked"
has "$T/out" "EnterWorktree $R/.claude/worktrees/beta" "it says where to enter"
has "$T/out" "1. make beta faster" "the context bundle carries the prompts"
has "$T/out" "PR #3 open \"WIP: beta\"" "…and the PR"
printf '%s\n' '{"type":"user","message":{"role":"user","content":"something else"},"timestamp":"2026-09-25T07:00:00.000Z","sessionId":"x","gitBranch":"main","origin":{"kind":"human"}}' >> "$PE"
check "$(P show beta --no-fetch)" "0" "the same, from a session that already did other work"
has "$T/out" "handoff   new-tab" "…opens a fresh tab instead of mixing topics"

echo "terminal handoff"
check "$(CLAUDE_CODE_ENTRYPOINT=cli P open gamma --dry-run --no-fetch)" "0" "dry run from a terminal session"
has "$T/out" "would create worktree .claude/worktrees/gamma from $BC" "a branch without a worktree gets one"
has "$T/out" "would run in $R: claude --resume $C" "reopened from the directory whose slug holds it"
check "$(CLAUDE_CODE_ENTRYPOINT=cli PICKUP_NO_START=1 P open gamma --no-fetch)" "0" "open"
check "$(git -C "$R/.claude/worktrees/gamma" symbolic-ref --short HEAD)" "$BC" "the worktree is on the branch"

echo "another repo"
check "$(cd "$T" && P show gamma --repo "$R" --no-fetch)" "0" "show from outside the repo"
has "$T/out" "handoff   terminal — reopen it in a new Terminal window (its session belongs to another repo's window)" "a vscode:// link would open in the wrong window"
check "$(cd "$T" && P open buildbox --repo "$R" --no-fetch)" "1" "a branch there with no session here"
has "$T/out" "open that repo's window and run /pickup $BB there" "…goes back to the owner"

echo "a sibling repo's commit, made by a session of this one"
check "$(cd "$SIB" && P show sibling --no-fetch)" "0" "show from the sibling's window"
has "$T/out" "session 55555555 \"Sibling work\"" "the trailer finds the session in another project's folder"
has "$T/out" "linked by commits" "…by its commits"
has "$T/out" "handoff   terminal — reopen it in a new Terminal window (its session belongs to another repo's window)" "…and reopens it outside this window"
check "$(PICKUP_NO_START=1 P open sibling --repo "$SIB" --no-fetch)" "0" "open it from demo's window"
has "$T/out" "→ vscode: reopen it in a VS Code tab" "demo's window lists it: VS Code"
has "$T/out" "open?windowId=1&session=$S" "…in this window, whose list holds it — not sib's (review 2026-10-14)"
hasnt "$T/out" "unparked" "…and another repo's transcript is never moved"
check "$(PICKUP_VSCODE_WINDOW=0 PICKUP_NO_START=1 P open sibling --repo "$SIB" --no-fetch)" "0" "the same, with this window's id unknown"
has "$T/out" "claude --resume $S" "…reopens in a Terminal window"
hasnt "$T/out" "vscode://" "…never a link to sib's window or the focused one"
check "$([ -f "$HOME/.claude/projects/$(slug "$R")/$S.jsonl" ] && echo stays)" "stays" "…it stays where it was"

echo "origin moved: the other machine pushed"
git -C "$T/buildbox" fetch -q origin && git -C "$T/buildbox" checkout -q -b $BA origin/$BA
commit "$T/buildbox" a2.txt 99999999 "alpha, continued on buildbox" && git -C "$T/buildbox" push -q origin $BA
check "$(PICKUP_NO_START=1 P open alpha --here)" "0" "open fetches, then"
has "$T/out" "✓ fast-forwarded 1 commit(s) from origin" "fast-forwards a clean worktree"
check "$(git -C "$WA" rev-parse HEAD)" "$(git -C "$R" rev-parse origin/$BA)" "…to origin's tip"
commit "$WA" a3.txt aaaaaaaa "local work"
commit "$T/buildbox" a4.txt 99999999 "more on buildbox" && git -C "$T/buildbox" push -q origin $BA
check "$(P show alpha)" "0" "both moved"
has "$T/out" "DIVERGED: 1 local, 1 on origin" "divergence is named, never resolved by force"

echo "locks"
gd=$(git -C "$WA" rev-parse --absolute-git-dir)
mkdir -p "$gd/claude" && echo "{\"session\":\"dead0000-0000-4000-8000-000000000000\",\"branch\":\"$BA\",\"seen\":$(date +%s)}" > "$gd/claude/owner.json"
check "$(PICKUP_NO_START=1 P open alpha --here --no-fetch)" "0" "a lock whose owner is not running"
has "$T/out" "released a stale lock: session dead0000" "…is released"
check "$([ -f "$gd/claude/owner.json" ] || echo gone)" "gone" "…the file is gone"
F=ffffffff-0000-4000-8000-000000000006
echo "{\"session\":\"$F\",\"branch\":\"$BA\",\"seen\":$(date +%s)}" > "$gd/claude/owner.json"
echo "{\"pid\":$$,\"sessionId\":\"$F\",\"procStart\":\"$start\"}" > "$HOME/.claude/sessions/$$.json"
check "$(PICKUP_NO_START=1 P open alpha --here --no-fetch)" "0" "a lock whose owner is running"
has "$T/out" "is running and holds this worktree" "…is kept, and said"
check "$([ -f "$gd/claude/owner.json" ] && echo kept)" "kept" "…the file stays"
# sandboxed-seed: an owner whose pid lives and whose start does not match is a reused pid, released; with ps
# refused the start cannot be read, and the lock is kept — the fence fails closed, never released on a guess
echo "{\"pid\":$$,\"sessionId\":\"$F\",\"procStart\":\"Mon Jan  1 00:00:00 2001\"}" > "$HOME/.claude/sessions/$$.json"
check "$(PICKUP_NO_START=1 PSR open alpha --here --no-fetch)" "0" "ps refused: a lock whose owner's pid lives, its start unreadable"
has "$T/out" "is running and holds this worktree" "…is kept, and said"
check "$([ -f "$gd/claude/owner.json" ] && echo kept)" "kept" "…the file stays"
check "$([ -s "$T/ps.refused" ] && echo asked)" "asked" "…ps was asked, and refused"
check "$(PICKUP_NO_START=1 PS_REFUSED_BLANK=1 PSR open alpha --here --no-fetch)" "0" "ps blank (a loaded Mac's, for a live pid): the same lock"
has "$T/out" "is running and holds this worktree" "…is kept: a blank start is no proof of a reused pid"
check "$([ -f "$gd/claude/owner.json" ] && echo kept)" "kept" "…the file stays"
check "$(PICKUP_NO_START=1 PS_REFUSED_BLANK=gone PSR open alpha --here --no-fetch)" "0" "ps blank with exit 1 (no such process: gone since kill(0), or a thread id on Linux)"
has "$T/out" "released a stale lock: session ffffffff" "…is released, as on main"
echo "{\"session\":\"$F\",\"branch\":\"$BA\",\"seen\":$(date +%s)}" > "$gd/claude/owner.json"
check "$(PICKUP_NO_START=1 P open alpha --here --no-fetch)" "0" "the same lock with ps answering"
has "$T/out" "released a stale lock: session ffffffff" "…is a reused pid: released"
echo "{\"session\":\"$F\",\"branch\":\"$BA\",\"seen\":$(date +%s)}" > "$gd/claude/owner.json"   # the lock as the cases below had it
rm -f "$HOME/.claude/sessions/$$.json"

echo "next: a stage hands over to the next (docs/subagent-cache-2026-10-04.md D6–D7)"
# Tabs are the road outside the worktree workflow; the seeded road is covered below.
printf '{"checkpoint": false, "main": "main"}\n' > "$R/.claude/workflow.json"
NX=7e7e7e7e-0000-4000-8000-00000000000a; NEW=8e8e8e8e-0000-4000-8000-00000000000b
PN="$HOME/.claude/projects/$(slug "$WA")/$NX.jsonl"
transcript "$PN" $NX "$WA" $BA "Alpha, stage one" "$WA" "$WA" "design alpha's next part"
usage "$PN" $NX $BA 150000 30; usage "$PN" $NX $BA 80000 1   # a compaction: the last call counts
N() { (cd "$WA" && CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next "$@"); }
echo "{\"session\":\"$NX\",\"branch\":\"$BA\",\"seen\":$(date +%s)}" > "$gd/claude/owner.json"
check "$(CLAUDE_UNATTENDED=dispatch N "build it" --tab)" "1" "unattended (dispatch): a tab is refused — nobody is there to press Enter"
has "$T/out" "start the next step with dispatch --next" "…and names dispatch"
check "$(CLAUDE_UNATTENDED=dispatch N "build it")" "0" "  continue is not: it needs nobody"
check "$(CLAUDE_UNATTENDED=dispatch P open delta --no-fetch)" "1" "  open refuses too"
has "$T/out" "\`pickup open\` hands a session to Sam, and this is an unattended run" "  …saying why"
check "$(N "build it")" "0" "80k: exit 0"
has "$T/out" "continue — this session is at 80k context, under 120k" "…continue, in this session"
hasnt "$T/out" "vscode://" "…no tab"
hasnt "$gd/claude/owner.json" "handover" "…the lock untouched"
usage "$PN" $NX $BA 130000 0
check "$(N "build it, then /finish")" "0" "130k: exit 0"
has "$T/out" "tab — this session is at 130k context (over 120k)" "…a fresh tab"
has "$T/out" "prompt=%2Fpickup%20%27claude%2Flaptop%2F2026-09-24-alpha%27%20--note%20%27build%20it%2C%20then%20%2Ffinish%27%20--fresh" \
  "…pre-filled with /pickup '<branch>' --note '<next step>' --fresh"
has "$T/out" "✓ lock marked handed over" "…and the lock marked"
check "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["session"]==sys.argv[2], bool(d.get("handover")), "path" in d)' "$gd/claude/owner.json" $NX)" \
  "True True False" "…still this session's, marked, nothing else written into it"
check "$(P show alpha --no-fetch)" "0" "show a handed-over lock"
has "$T/out" "handed over by 7e7e7e7e" "…says so"
# the new tab: its /pickup --fresh, while the old session still runs
echo "{\"pid\":$$,\"sessionId\":\"$NX\",\"cwd\":\"$WA\",\"procStart\":\"$start\",\"entrypoint\":\"claude-vscode\",\"status\":\"idle\"}" > "$HOME/.claude/sessions/$$.json"
mark() { echo "{\"session\":\"$NX\",\"branch\":\"$BA\",\"seen\":$(date +%s)${1:+,\"handover\":$(date +%s)}}" > "$gd/claude/owner.json"; }
check "$(CLAUDE_CODE_SESSION_ID=$NEW PICKUP_NO_START=1 P open "$BA" --note 'build it' --fresh --no-fetch)" "0" \
  "the new tab's /pickup, exactly as pre-filled, the old session still running"
has "$T/out" "→ here: fresh, as asked" "…adopts it here, not refused as live"
has "$T/out" "✓ took over the lock session 7e7e7e7e handed over (pickup next)" "…taking the lock at once"
check "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["session"]==sys.argv[2], bool(d.get("handover")))' "$gd/claude/owner.json" $NEW)" \
  "True False" "…the new session's now, unmarked: no third session gets in"
has "$T/out" "which handed this stage over (pickup next); its tab is still open" "…the bundle says the old one handed over"
hasnt "$T/out" "--reopen brings" "…and does not offer to reopen a running session"
hasnt "$T/out" "running here" "…no two-writers warning about the session that handed over"
hasnt "$T/out" "writes here stay refused" "…nor a lock warning"
mark
check "$(CLAUDE_CODE_SESSION_ID=$NEW PICKUP_NO_START=1 P open "$BA" --note 'build it' --fresh --no-fetch)" "0" "the same without the mark"
has "$T/out" "→ live: its session is running now" "…is refused as live, as before"
rm -f "$HOME/.claude/sessions/$$.json"
echo "{\"session\":\"$F\",\"branch\":\"$BA\",\"seen\":$(date +%s)}" > "$gd/claude/owner.json"
echo "{\"pid\":$$,\"sessionId\":\"$F\",\"procStart\":\"$start\"}" > "$HOME/.claude/sessions/$$.json"
check "$(N "x" --tab)" "1" "another running session's lock: refused"
has "$T/out" "not this session's to hand over" "…and why"
rm -f "$HOME/.claude/sessions/$$.json"
check "$(N "x" --tab)" "0" "the same lock, its owner not running (crashed): marked as this session's"
has "$T/out" "✓ lock marked handed over" "…as checkpoint.py would let this session write there anyway"
rm -f "$gd/claude/owner.json"; usage "$PN" $NX $BA 90000 0
check "$(N "x" --tab)" "0" "--tab under 120k, no lock"
has "$T/out" "tab — this session is at 90k context (--tab)" "…says why"
check "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["session"]==sys.argv[2], bool(d.get("handover")))' "$gd/claude/owner.json" $NX)" \
  "True True" "…and writes a marked lock anyway: the tab's open --fresh keys on it"
check "$(printf 'run `bin/check` and $HOME\n' | (cd "$WA" && CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next - --tab))" "0" "PROMPT - reads stdin"
has "$T/out" "%60bin%2Fcheck%60%20and%20%24HOME" "…code spans and \$ arrive untouched"
# The window: a stand-in `code --status` names the ancestor whose parent is VSCODE_PID (here the
# test shell) as extension host [7], laid out as VS Code 1.140 prints it.
cat > "$T/code" <<'SH'
#!/bin/bash
p=$PPID
while [ "$p" -gt 1 ]; do pp=$(ps -o ppid= -p "$p" | tr -d ' '); [ "$pp" = "$VSCODE_PID" ] && break; p=$pp; done
printf '    0\t   12\t     1\twindow [7] (demo)\n    0\t   10\t%6s\textension-host [7]\n' "$p"
[ -n "$CODE_ALSO" ] && printf '    0\t   12\t     2\twindow [%s] (other)\n' "$CODE_ALSO"
exit 0
SH
chmod +x "$T/code"
check "$(cd "$WA" && VSCODE_PID=$$ PICKUP_VSCODE_CLI="$T/code" PICKUP_VSCODE_WINDOW= CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next x --tab)" "0" "inside VS Code"
has "$T/out" "open?windowId=7&prompt=" "…the tab opens in this session's own window, not the focused one"
check "$(cd "$WA" && VSCODE_PID=$$ PICKUP_VSCODE_CLI="$T/code" PICKUP_VSCODE_WINDOW=0 CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next x --tab)" "1" "PICKUP_VSCODE_WINDOW=0"
hasnt "$T/out" "windowId" "…no windowId"
has "$T/out" "nothing started, the lock left as it is" "…nothing starts: no tab in the focused window, and no Terminal window, which would run at once (2026-10-14)"
check "$(cd "$WA" && VSCODE_PID=$$ PICKUP_VSCODE_CLI="$T/code" PICKUP_VSCODE_WINDOW= CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next x --tab)" "0" "PICKUP_VSCODE_WINDOW empty"
has "$T/out" "open?windowId=7&prompt=" "…counts as unset: the probe runs"
check "$(cd "$WA" && VSCODE_PID=$$ PICKUP_VSCODE_CLI="$T/code" PICKUP_VSCODE_WINDOW= CODE_ALSO=70 CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next x --tab)" "1" "window 70 open beside window 7"
hasnt "$T/out" "windowId" "…VS Code's unanchored match would hit either: no windowId"
has "$T/out" "nothing started, the lock left as it is" "…so nothing starts, saying why"
check "$(cd "$WA" && VSCODE_PID=$$ PICKUP_VSCODE_CLI="$T/code" PICKUP_VSCODE_WINDOW= CODE_ALSO=17 CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next x --tab)" "0" "window 17 open beside window 7"
has "$T/out" "open?windowId=7&prompt=" "…window:7 does not match window:17's start: the id stays"
check "$(cd "$WA" && CLAUDE_CODE_SESSION_ID=$NX PICKUP_STAGE_TOKENS=120k PICKUP_NO_START=1 P next x)" "0" "a malformed PICKUP_STAGE_TOKENS: the default, no traceback"
has "$T/out" "continue — this session is at 90k context, under 120k" "…120k it is"
check "$(cd "$WA" && CLAUDE_CODE_SESSION_ID=$NX CLAUDE_CODE_ENTRYPOINT=cli PICKUP_NO_START=1 P next x --tab)" "1" "from a terminal session: refused"
has "$T/out" "a cli session: the pre-filled tab is VS Code's" "…and why"
check "$(cd "$R" && CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next x --tab)" "1" "on main: refused"
has "$T/out" "on main, not a claude/* branch" "…and why"
check "$(CLAUDE_CODE_SESSION_ID= P next x)" "1" "no session id: refused"
rm -f "$gd/claude/owner.json"

echo "another repo's branch, fresh, from VS Code: a tab in that repo's own window (2026-10-13)"
# Two listeners stand in for two windows' extension hosts; each window's Claude extension names its
# folders in <config>/ide/<port>.lock, and `code --status` names the host's window (sib 3, demo 5).
listener() { python3 -c 'import socket,sys,time
s=socket.socket(); s.bind(("127.0.0.1",0)); s.listen(); open(sys.argv[1],"w").write(str(s.getsockname()[1])); time.sleep(900)' "$1" & }
listener "$T/port-sib"; LS=$!; listener "$T/port-demo"; LD=$!
trap 'kill $LS $LD 2>/dev/null; rm -rf "$T"' EXIT
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$T/port-sib" ] && [ -s "$T/port-demo" ] && break; sleep 0.3; done
PS_=$(cat "$T/port-sib"); PD=$(cat "$T/port-demo")
mkdir -p "$HOME/.claude/ide" "$T/locks"
printf '{"pid":1,"workspaceFolders":["%s"],"ideName":"Visual Studio Code","transport":"ws"}' "$SIB" > "$HOME/.claude/ide/$PS_.lock"
printf '{"pid":1,"workspaceFolders":["%s"],"ideName":"Visual Studio Code","transport":"ws"}' "$R" > "$T/locks/$PD.lock"
printf '{"pid":1,"workspaceFolders":["%s"],"ideName":"Visual Studio Code","transport":"ws"}' "$WA" > "$T/locks/wt.lock"
status() { printf '    0\t   12\t     1\twindow [3] (sib)\n    0\t   10\t%6s\textension-host [3]\n    0\t   12\t     2\twindow [%s] (demo)\n    0\t   10\t%6s\textension-host [%s]\n' "$LS" "$1" "$LD" "$1" > "$T/status"; [ -n "${2:-}" ] && printf '    0\t   12\t     4\twindow [%s] (other)\n' "$2" >> "$T/status"; }
cat > "$T/code2" <<'SH'
#!/bin/bash
[ "$1" = --status ] && { cat "$CODE2_STATUS"; exit 0; }
echo "$*" >> "$CODE2_LOG"
[ -n "${CODE2_OPENS:-}" ] && cp "$CODE2_OPENS" "$HOME/.claude/ide/"
exit 0
SH
chmod +x "$T/code2"
FV() { (cd "$SIB" && CODE2_STATUS="$T/status" CODE2_LOG="$T/code2.log" PICKUP_VSCODE_WINDOW=3 PICKUP_VSCODE_CLI="$T/code2" \
        CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open gamma --repo "$R" --fresh --no-fetch "$@"); }
status 5; cp "$T/locks/$PD.lock" "$HOME/.claude/ide/"; : > "$T/code2.log"
check "$(FV)" "0" "demo's window open beside this one (sib's), which has focus"
has "$T/out" "→ foreign-vscode: fresh, as asked: a new tab in demo's VS Code window adopts it" "…plans foreign-vscode"
has "$T/out" "not opened (PICKUP_NO_START): vscode://anthropic.claude-code/open?windowId=5&prompt=%2Fpickup%20%27${BC//\//%2F}%27%20--fresh" "…one link, carrying demo's window id"
hasnt "$T/out" "windowId=3" "…never this window's"
check "$(cat "$T/code2.log")" "" "…the window was there: nothing to open"
rm "$HOME/.claude/ide/$PD.lock"; cp "$T/locks/wt.lock" "$HOME/.claude/ide/$PD.lock"
check "$(FV)" "0" "demo's only window is on one of its worktrees"
has "$T/out" "?windowId=5&prompt=" "…same repo (git common dir): that window"
rm "$HOME/.claude/ide/$PD.lock"
check "$(CODE2_OPENS="$T/locks/$PD.lock" FV)" "0" "no window on demo: the code CLI opens one"
check "$(cat "$T/code2.log")" "-n $R" "…\`code -n <repo>\` first"
has "$T/out" "✓ \`code -n $R\` opened demo's VS Code window (window 5)" "…its id read once its extension is up"
has "$T/out" "?windowId=5&prompt=" "…then the link"
rm "$HOME/.claude/ide/$PD.lock"; : > "$T/code2.log"
# a repo in a scope: its scope's file opens instead of the bare folder (bin/scopes, 2026-10-14).
# The stub answers `workspace REPO` and `anchor REPO` for the repos SCOPE_MEMBERS names
printf '{"folders": [{"path": "%s"}, {"path": "%s"}]}' "$SIB" "$R" > "$T/demo.code-workspace"
echo '{"folders": []}' > "$T/empty.code-workspace"
cat > "$T/scopes-stub" <<'PY'
import os, sys
verb, repo = sys.argv[1], os.path.realpath(sys.argv[2])
if repo not in [os.path.realpath(m) for m in os.environ["SCOPE_MEMBERS"].split(":")]:
    sys.exit(1)
print(os.environ["SCOPE_FILE"] if verb == "workspace" else os.environ["SCOPE_ANCHOR"])
PY
check "$(CODE2_OPENS="$T/locks/$PD.lock" SCOPE_MEMBERS="$R" SCOPE_ANCHOR="$R" SCOPE_FILE="$T/demo.code-workspace" PICKUP_SCOPES="$T/scopes-stub" FV)" "0" "no window on demo, the anchor of its scope"
check "$(cat "$T/code2.log")" "-n $T/demo.code-workspace" "…\`code -n <its scope's file>\`"
has "$T/out" "?windowId=5&prompt=%2Fpickup%20%27${BC//\//%2F}%27%20--fresh" "…the link goes to demo's window (its first folder), no --repo"
rm "$HOME/.claude/ide/$PD.lock"; : > "$T/code2.log"
check "$(CODE2_OPENS="$T/locks/$PD.lock" SCOPE_MEMBERS="$R" SCOPE_ANCHOR="$R" SCOPE_FILE="$T/empty.code-workspace" PICKUP_SCOPES="$T/scopes-stub" FV)" "0" "a scope file that does not list demo"
check "$(cat "$T/code2.log")" "-n $R" "…the bare folder, never a window that would not show it (review 2026-10-15)"
rm "$HOME/.claude/ide/$PD.lock"; : > "$T/code2.log"

echo "a repo of a scope whose anchor is another: the scope's window (D2, docs/record/scopes-2026-10-14.md)"
# sib anchors a scope holding demo; sib's window (3) shows both, and the session runs in it
printf '{"pid":1,"workspaceFolders":["%s","%s"],"ideName":"Visual Studio Code","transport":"ws"}' "$SIB" "$R" > "$HOME/.claude/ide/$PS_.lock"
SV() { (cd "$SIB" && CODE2_STATUS="$T/status" CODE2_LOG="$T/code2.log" PICKUP_VSCODE_WINDOW="${SVW-3}" PICKUP_VSCODE_CLI="$T/code2" \
        SCOPE_MEMBERS="$SIB:$R" SCOPE_ANCHOR="$SIB" SCOPE_FILE="$T/demo.code-workspace" PICKUP_SCOPES="$T/scopes-stub" \
        CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open gamma --repo "$R" --fresh --no-fetch "$@"); }
check "$(SV)" "0" "fresh, from the scope's window, no window on demo"
hasnt "$T/out" "foreign-vscode" "…not another repo's: the scope's window is demo's too"
hasnt "$T/out" "elsewhere" "…never sent elsewhere"
has "$T/out" "→ new-tab" "…a new tab: this session already has other work"
has "$T/out" "?windowId=3&prompt=%2Fpickup%20%27${BC//\//%2F}%27%20--repo%20" "…a tab in this window, its /pickup naming demo"
has "$T/out" "%20--fresh" "…--repo before the closing --fresh, which the skill keys on"
check "$(cat "$T/code2.log")" "" "…no window opened"
check "$(SVW=7 SV)" "0" "a caller in sib's repo but another window (7), the scope's window open"
has "$T/out" "→ foreign-vscode" "…not the scope's window by its own: demo is another repo's (review 2026-10-15)"
has "$T/out" "?windowId=3&prompt=" "…the scope's window (3), found by its folders"
has "$T/out" "--repo%20" "…its /pickup names demo"
rm "$HOME/.claude/ide/$PS_.lock"; : > "$T/code2.log"
printf '{"pid":1,"workspaceFolders":["%s","%s"],"ideName":"Visual Studio Code","transport":"ws"}' "$SIB" "$R" > "$T/locks/scope.lock"
mkdir -p "$T/locks/scope"; cp "$T/locks/scope.lock" "$T/locks/scope/$PD.lock"
check "$(SVW=7 CODE2_OPENS="$T/locks/scope/$PD.lock" SV)" "0" "no window holds demo"
check "$(cat "$T/code2.log")" "-n $T/demo.code-workspace" "…\`code -n <the scope's file>\`, not demo's bare folder"
has "$T/out" "?windowId=5&prompt=%2Fpickup%20" "…the opened scope window found by its folders"
has "$T/out" "--repo%20" "…its /pickup names demo: the tab starts in sib"
rm -f "$HOME/.claude/ide/$PD.lock"
printf '{"pid":1,"workspaceFolders":["%s"],"ideName":"Visual Studio Code","transport":"ws"}' "$SIB" > "$HOME/.claude/ide/$PS_.lock"
: > "$T/code2.log"

# the helpers on their own
python3 - "$B/pickup" "$SIB" "$R" <<'PY' || fails=$((fails+1))
import importlib.machinery, importlib.util, os, sys
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("pickup", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pickup", loader)); loader.exec_module(m)
sib, demo = Path(sys.argv[2]), Path(sys.argv[3])
bad = 0
def ok(c, label):
    global bad
    print(("  ok   " if c else "  FAIL ") + label); bad += not c
ok(m.with_repo("/pickup 'b' --note 'x y' --fresh", demo) == f"/pickup 'b' --note 'x y' --repo {demo} --fresh",
   "with_repo: --repo before the closing --fresh")
ok(m.with_repo("/pickup b", demo) == f"/pickup b --repo {demo}", "with_repo: appended when there is no --fresh")
m.scope_anchor = lambda root: sib
s = {"path": str(Path("/x") / m.slug(sib) / "id.jsonl")}
ok(m.transcript_home(s, demo, {"repo": None}) == sib, "transcript_home: filed under the scope's anchor → its window")
s = {"path": str(Path("/x") / m.slug(demo) / "id.jsonl")}
ok(m.transcript_home(s, demo, {"repo": sib}) == demo, "transcript_home: filed under root → root's window")
s = {"path": "/x/-elsewhere/id.jsonl"}
ok(m.transcript_home(s, demo, {"repo": sib}) is None, "transcript_home: filed anywhere else → none")
m.vscode_window = lambda: "3"
m.window_first = lambda w: str(sib) if w == "3" else None
ok(m.scoped_here({"entry": "claude-vscode", "repo": sib}, demo), "scoped_here: a VS Code session in the anchor's window")
ok(not m.scoped_here({"entry": "cli", "repo": sib}, demo), "scoped_here: a Terminal session never")
# rename S2 (M13): the status words S5 switches to, compared beside the old ones
for w in ("landed", "launched"):
    ok(m.plan({"status": w, "proof": "PR #1 merged", "mine": False}, {}, demo)[0] == "none", f"plan: a {w} branch has nothing to pick up")
    ok(m.status_text({"status": "probably " + w, "proof": "a hint"}) == f"probably {w}: a hint", f"status_text: probably {w} shows its proof")
ok(not m.foreign_to({"entry": "claude-vscode", "repo": sib}, demo), "foreign_to: the scope's window is home")
m.window_first = lambda w: str(demo)
ok(not m.scoped_here({"entry": "claude-vscode", "repo": sib}, demo),
   "scoped_here: cwd in the anchor's repo, window another's (an EnterWorktree from elsewhere) — not home")
m.window_first = lambda w: None
ok(not m.scoped_here({"entry": "claude-vscode", "repo": sib}, demo), "scoped_here: an unknown window is not home")

# where a parked transcript goes back to: ExitWorktree's destination
park = {"path": str(Path("/x") / (m.slug(demo) + "--claude-worktrees-t") / "id.jsonl"), "parked": True, "cwd0": str(sib)}
ok(m.unpark_home(park, demo) == sib, "unpark_home: started in the scope's anchor → back to the anchor")
ok(m.unpark_home({**park, "cwd0": str(demo)}, demo) == demo, "unpark_home: started in root → root, as before")
ok(m.unpark_home({**park, "cwd0": None}, demo) == demo, "unpark_home: no cwd0 → root")

# plan(): a session filed under the anchor, or parked from it, reopens in the scope's window
me = {"entry": "claude-vscode", "repo": Path("/elsewhere"), "earlier": 1, "id": "me"}
b = {"status": "wip", "mine": False, "name": "claude/x", "peer": None, "host": None}
filed = {"live": None, "place": "other", "parked": False, "path": str(Path("/x") / m.slug(sib) / "id.jsonl"), "cwd0": str(sib)}
ok(m.plan({**b, "sessions": [filed]}, me, demo)[0] == "vscode", "plan: filed under the anchor → vscode (the scope's window)")
m.unpark_possible = lambda s, r: Path(r) == sib
ok(m.plan({**b, "sessions": [{**park, "live": None, "place": "parked"}]}, me, demo)[0] == "vscode",
   "plan: parked from the anchor → vscode, unparked into the anchor")
m.unpark_possible = lambda s, r: False
ok(m.plan({**b, "sessions": [{**park, "live": None, "place": "parked"}]}, me, demo)[0] == "terminal",
   "plan: …and a Terminal reopen when the anchor's slug cannot take it")
m.scoped_here = lambda me_, root: True
ok(m.plan({**b, "sessions": [], "peer": {"host": "buildbox", "transcripts": ["t"]}}, {**me, "repo": sib}, demo)[0] == "elsewhere",
   "plan: a peer's session from the scope's window is not carried here (it would file under demo)")
sys.exit(1 if bad else 0)
PY
check "$(FV)" "0" "no window on demo, and none shows up"
has "$T/out" "opened no window whose id could be read in 1 s" "…says why"
has "$T/out" "not opened (PICKUP_NO_START) in $R: claude --name 'demo: gamma'" "…and starts it in a Terminal window there"
hasnt "$T/out" "vscode://" "…no link to the focused window"
status 5; cp "$T/locks/$PD.lock" "$HOME/.claude/ide/"
check "$(cd "$WA" && CODE2_STATUS="$T/status" PICKUP_VSCODE_WINDOW=3 PICKUP_VSCODE_CLI="$T/code2" CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open gamma --new-tab --no-fetch)" "0" "a session in sib's window whose cwd is in demo's worktree (2026-10-14)"
has "$T/out" "?windowId=5&" "…demo's window, not its own"
hasnt "$T/out" "windowId=3" "…its own window is sib's"
status 5 50; cp "$T/locks/$PD.lock" "$HOME/.claude/ide/"
check "$(FV)" "0" "demo's window id cannot be told apart (window 50 open too)"
hasnt "$T/out" "windowId" "…no id"
has "$T/out" "in $R: claude --name 'demo: gamma'" "…a Terminal window, never the focused one"
status 5
# the plan line comes before the account's own checks, whose verdict the AC cases above cover
ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_CLAUDE="$T/claude-usage" FV --account acct-a --dry-run >/dev/null
has "$T/out" "→ window: fresh, as asked: a new Terminal window in that repo on acct-a" "…a Terminal window: a tab there runs on its window's login"
check "$(cd "$SIB" && CLAUDE_CODE_ENTRYPOINT=cli PICKUP_VSCODE_CLI="$T/code2" CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open gamma --repo "$R" --fresh --no-fetch)" "0" "a Terminal caller"
has "$T/out" "→ window: fresh, as asked: a new Terminal window in that repo adopts it" "…still a Terminal window"
check "$(cd "$SIB" && PICKUP_VSCODE_WINDOW=0 PICKUP_VSCODE_CLI="$T/code2" CODE2_STATUS="$T/status" CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P open gamma --repo "$R" --fresh --no-fetch)" "0" "a VS Code caller whose own window id cannot be read"
has "$T/out" "→ window: fresh, as asked: a new Terminal window in that repo adopts it" "…a Terminal window too"
check "$(cd "$SIB" && CODE2_STATUS="$T/status" PICKUP_VSCODE_WINDOW=3 PICKUP_VSCODE_CLI="$T/code2" CLAUDE_CODE_SESSION_ID=$Q P open gamma --repo "$R" --fresh --dry-run --no-fetch)" "0" "--dry-run"
has "$T/out" "would open: vscode://anthropic.claude-code/open?windowId=" "…says the link"
rm_own "$HOME/.claude/ide/"*.lock; { kill $LS $LD; wait $LS $LD; } 2>/dev/null
trap 'rm -rf "$T"' EXIT  # the listeners are gone: their pids may be anyone's by exit (review 2026-10-14)

echo "next in a repo dispatch takes (D1, 2026-10-05): seeded, not a tab"
# Opt in on the primary; no contract file is required.
printf '{"checkpoint": true, "main": "main"}\n' > "$R/.claude/workflow.json"
BS=claude/laptop/2026-10-05-stage; WS="$R/.claude/worktrees/stage"
git worktree add -q "$WS" -b $BS main && commit "$WS" s.txt 5e5e5e5e "stage one"
cat > "$T/dispatch" <<SH
#!/bin/bash
echo "\$* | session \$CLAUDE_CODE_SESSION_ID" >> "$T/dispatch.calls"
[ -n "\${STUB_RS_FAIL:-}" ] && { echo "dispatch: 3 runs are live already — refused" >&2; exit 2; }
[ -n "\${STUB_RS_DIE:-}" ] && { echo "dispatch: NOT STARTED — no run header" >&2; exit 1; }
[ -n "\${STUB_RS_UNREAD:-}" ] && { echo "dispatch: the queue does not read (dispatch-queue exit 4) — refused, not scheduled: a one-shot beside an entry it cannot see could run \$1 twice. End with the WAITING line" >&2; exit 2; }
[ -n "\${STUB_RS_UNTOLD:-}" ] && { echo "dispatch: could not tell whether the queue holds it (queue entry fleet:demo--stage) — dispatch-queue watch exit 5: x — and no run header in log after 0 s — not handed off. End with the WAITING line — the next step waits for a run to end and for the queue to read" >&2; exit 2; }
[ -n "\${STUB_RS_HELD:-}" ] && { echo "dispatch: \$1 is claimed on buildbox (queue entry fleet:demo--stage) — one branch, one host: end with the WAITING line — the next step waits for a run to end" >&2; exit 2; }
[ -n "\${STUB_RS_NOHOST:-}" ] && { echo "dispatch: no host meets this run — laptop lacks feat-z — refused, never queued" >&2; echo "dispatch: \$1 is refused, never queued — end with the WAITING line — the next step waits for a run to end and for a host to meet it" >&2; exit 2; }
[ -n "\${STUB_RS_S6NOTE:-}" ] && { echo "== the spawn check could not run here (exit 1: no regatta core to judge by), and nothing here may be a spawn: going on (confidential-reach S6)" >&2; echo "dispatch: 3 runs are live already — refused" >&2; exit 2; }
[ -n "\${STUB_RS_S6:-}" ] && { echo "dispatch: \$1 is refused for good, a run out of a confidential scope with no review that vouches for its brief — its seed carries no review (confidential-reach S6)" >&2; exit 2; }
[ -n "\${STUB_RS_QUEUED:-}" ] && { echo "queued as fleet:demo--stage (normal), rank 2: no room on this Mac now — it starts once a slot frees"; echo "end your turn on this line: THIS SESSION IS WAITING FOR SOMETHING — queued \$1 (normal); the next step waits for a run to end; the skipper finishes it"; exit 0; }
echo "started: claude is running \$1 (opus high) in screen run-demo-stage; dispatch --status"
SH
chmod +x "$T/dispatch"
NS() { (cd "$WS" && PICKUP_DISPATCH="$T/dispatch" CLAUDE_CODE_SESSION_ID=$NX PICKUP_NO_START=1 P next "$@"); }
check "$(printf 'Build stage two: the `widget`, then run /finish.\n' | NS - --tab)" "0" "seeded: exit 0"
has "$T/out" "seeded $BS — the next stage runs unattended (dispatch --next" "…the verdict is seeded"
has "$T/out" "started: claude is running $BS" "…dispatch's own lines relayed"
hasnt "$T/out" "vscode://" "…no tab"
has "$T/dispatch.calls" "$BS --next --repo $R | session $NX" "…dispatch --next on the branch, its primary as --repo, this session's id for the lock"
BRIEF="docs/handoff/$(date +%Y-%m-%d)-stage.md"
check "$(git -C "$WS" log -1 --format=%s)" "Seed: the next stage of stage (pickup next)" "…the brief committed last"
check "$(git -C "$WS" show HEAD:$BRIEF | grep -c 'Build stage two: the `widget`, then run /finish.')" "1" "…holding the prompt as given"
check "$([ -z "$(git -C "$WS" status --porcelain)" ] && echo clean)" "clean" "…the worktree clean for dispatch"
check "$([ -f "$(git -C "$WS" rev-parse --absolute-git-dir)/claude/owner.json" ] && echo marked || echo none)" "none" "…no hand-over mark: dispatch frees the lock"
check "$(STUB_RS_FAIL=1 NS "stage three" --tab)" "1" "dispatch refusing: a stop…"
has "$T/out" "dispatch refused or failed (exit 2)" "…naming dispatch"
has "$T/out" "3 runs are live already" "…and its reason"
check "$(STUB_RS_HELD=1 NS "stage three b" --tab)" "1" "  the queue holding the branch elsewhere: a stop too…"
has "$T/out" "the queue holds the branch already (dispatch --queue), so nothing more to start" "  …naming the queue, not \"nothing started\""
echo dirt > "$WS/scratch"
check "$(NS "stage four" --tab)" "1" "uncommitted work: refused before any commit"
has "$T/out" "commit the stage's work first" "…and why"
rm "$WS/scratch"
check "$(CLAUDE_UNATTENDED=dispatch NS "stage five" --tab)" "0" "unattended: seeded is allowed (dispatch's guards decide)"
check "$(NS "stage six" --tab --dry-run)" "0" "dry run"
has "$T/out" "seeded (dry run) — would commit the prompt as $BRIEF" "…says what it would do"
check "$(NS "under the threshold")" "0" "under 120k, without --tab…"
has "$T/out" "continue — this session is at" "…continue is unchanged"

echo "the other machine: read over ssh (D6), its conversation carried as a fork (D7)"
# the build Mac's home: demo cloned, beta in a worktree with a file never committed, its session's
# transcript, and that session alive under a Remote Control host (entrypoint sdk-cli).
IH="$(cd "$T" && pwd -P)/ihome"; export PEER_HOME="$IH"
mkdir -p "$IH/projects" "$IH/.claude/sessions"
git clone -q "$O" "$IH/projects/demo"
IW="$IH/projects/demo/.claude/worktrees/beta"
git -C "$IH/projects/demo" worktree add -q "$IW" -b $BB origin/$BB && echo wip > "$IW/half.txt"
IB=bbbbbbbb-0000-4000-8000-000000000002
IT="$IH/.claude/projects/$(slug "$IW")/$IB.jsonl"
transcript "$IT" $IB "$IW" $BB "Beta speedup" "$IW" "$IW" "make beta faster"
echo "{\"pid\":$$,\"sessionId\":\"$IB\",\"cwd\":\"$IW\",\"entrypoint\":\"sdk-cli\",\"status\":\"idle\",\"statusUpdatedAt\":$(( ($(date +%s) - 7200) * 1000 )),\"name\":\"demo-b2\"}" > "$IH/.claude/sessions/$$.json"
usage "$IT" $IB $BB 200000 10
check "$(PICKUP_SSH="$T/ssh-peer" P show beta --no-fetch)" "0" "show a branch made on buildbox, buildbox answering"
has "$T/out" "context   200k tokens" "the probe measures the transcript there"
has "$T/out" "choice    reopen — the whole conversation, carried from buildbox, at 200k per call" "…and offers carry vs fresh"
has "$T/out" "1 h cache: cold" "…cold 10 min on: the fork is a new prefix here, whatever buildbox cached"
has "$T/out" "carrying it over forks it here, which re-writes ~200k at 2×" "…and the reason says so"
has "$T/out" "buildbox  worktree $IW, 1 uncommitted, 1 session(s) running on it, transcript found" "it reads the worktree, the sessions and the transcript there"
has "$T/out" "⚠ ALIVE on buildbox: session bbbbbbbb \"demo-b2\"" "a session alive there is named"
has "$T/out" "end it first: ssh buildbox-ssh $RCH --end bbbbbbbb" "…with the line that ends it"
has "$T/out" "⚠ 1 uncommitted file(s) in buildbox's worktree, not on origin: half.txt" "files never committed there are named"
has "$T/out" "handoff   carry — its session is on buildbox" "the handoff now carries the conversation"
hasnt "$T/out" "⇢" "no marker there, no line"
IM="$(git -C "$IW" rev-parse --absolute-git-dir)/claude"; mkdir -p "$IM"
echo "{\"to\":\"laptop\",\"at\":$(date +%s),\"branch\":\"$BB\",\"pending\":true}" > "$IM/teleported.json"
check "$(PICKUP_SSH="$T/ssh-peer" P show beta --no-fetch)" "0" "show it with a marker on buildbox"
has "$T/out" "⇢ waiting for laptop (prepared just now) — the marker on buildbox" "the probe reads the marker there"
rm "$IM/teleported.json"
check "$(CLAUDE_CODE_SESSION_ID=abcdef00-0000-4000-8000-00000000000a PICKUP_SSH="$T/ssh-peer" P open beta --fresh --dry-run --no-fetch)" "0" "--fresh on buildbox's conversation"
has "$T/out" "Continues session bbbbbbbb on buildbox — 200k tokens; its transcript there is untouched: pickup open '$BB' --reopen carries" "…the bundle names it and the way back"
has "$T/out" "replied: Done with the first part; next is its test case, then deploy." "…and carries its replies from there (D1)"
check "$(P show beta --no-fetch)" "0" "buildbox not answering"
has "$T/out" "buildbox  not read (buildbox-ssh: ssh: connect to host buildbox" "…is one line"
has "$T/out" "handoff   new-tab" "…and the handoff is what it was"
check "$(PICKUP_SSH="$T/ssh-peer" CLAUDE_CODE_ENTRYPOINT=cli P open beta --transcript --dry-run --no-fetch)" "0" "--transcript, dry, from a terminal"
has "$T/out" "would copy buildbox:$IT here as a fork" "…names what it would copy"
check "$(PICKUP_SSH="$T/ssh-peer" PICKUP_NO_START=1 P open beta --no-fetch)" "3" "open a 200k conversation there: the choice first"
# named-by S3 (docs/pickup-named-by-redo-2026-12-22.md): the pointer beside a live writer's warning, and before a choice.
# Only S2's fake-clock cases are about time: a loaded runner must not decide the others, so they run with wide limits.
cat > "$T/nb-wide.py" <<'PY'
import functools, importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("pk_wide", sys.argv.pop(1))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pk_wide", loader)); loader.exec_module(m)
m.named_by = functools.partial(m.named_by, budget=120, call_seconds=20)
try:
    sys.exit(m.main(sys.argv[1:]))
except m.Stop as e:
    print(e, file=sys.stderr); sys.exit(e.code or 1)
PY
# NBP: P with the wide limits, $NBPATH before PATH; NBQ: what it printed, less the hint and with
# every age masked (a minute may turn between the two runs a case compares)
NBP() { PATH="${NBPATH:+$NBPATH:}$PATH" PICKUP_PRS="${NBPRS:-$PICKUP_PRS}" python3 "$T/nb-wide.py" "$B/pickup" "$@" --no-fetch > "$T/out" 2>&1; echo $?; }
NBQ() { grep -v '⚠ named by ' "$T/out" | sed -E 's/[0-9]+ (s|min|h|d)([^a-z]|$)/N \1\2/g'; }
nbopen() { PICKUP_SSH="$T/ssh-peer" PICKUP_NO_START=1 NBP open beta "$@"; }
check "$(nbopen)" "3" "open beta, a writer alive there: the choice's exit"; NBQ > "$T/nb-choice"
hasnt "$T/out" "named by" "…and no pointer while nothing names it"
# gamma names beta for this one case, then goes back to its own tip
nbtip=$(git rev-parse $BC); nbblob=$(echo "redone from 2026-09-23-beta by hand" | git hash-object -w --stdin)
nbtree=$(export GIT_INDEX_FILE="$T/nb-idx"; git read-tree $BC && git update-index --add --cacheinfo "100644,$nbblob,docs/n.md" && git write-tree)
git update-ref refs/heads/$BC "$(git commit-tree "$nbtree" -p $BC -m "a note")"
check "$(nbopen)" "3" "the same, named by an open branch: the choice's exit still"
has "$T/out" "  ⚠ named by $BC (docs/n.md:1)" "…with the pointer"
has "$T/out" "⚠ ALIVE on buildbox: session bbbbbbbb \"demo-b2\"" "…beside the live writer's warning"
check "$(NBQ)" "$(cat "$T/nb-choice")" "…and every other line as it was"
git update-ref refs/heads/$BC "$nbtip"
check "$(PICKUP_SSH="$T/ssh-peer" PICKUP_NO_START=1 P open beta --reopen --no-fetch)" "0" "--reopen carries it"
has "$T/out" "⚠ ALIVE on buildbox" "…warning, never blocking"
has "$T/out" "✓ buildbox's session bbbbbbbb copied here as" "the transcript comes over as a fork"
F=$(ls -t "$HOME/.claude/projects/$(slug "$R")"/*.jsonl | head -1); FID=$(basename "$F" .jsonl)
hasnt "$F" "$IH/projects" "no path under the other machine's projects folder is left in it"
has "$F" "\"cwd\":\"$R/.claude/worktrees/beta\"" "its cwd is this machine's worktree"
has "$F" "\"sessionId\":\"$FID\"" "it has its own id"
has "$F" "🔀 fork · Beta speedup" "it is titled as a fork"
hasnt "$F" "worktree-state" "the other machine's worktree bookkeeping is dropped"
check "$(tail -1 "$F")" "{\"type\":\"relocated\",\"sessionId\":\"$FID\",\"relocatedCwd\":\"$R\"}" "it ends relocated to the repo root"
has "$T/out" "not opened (PICKUP_NO_START): vscode://anthropic.claude-code/open?windowId=1&session=$FID" "the VS Code handoff opens the fork"
has "$T/out" "EnterWorktree $R/.claude/worktrees/beta" "its first message says which worktree to enter"
check "$(grep -c . "$IT")" "7" "the original there is untouched"
rm -f "$IH/.claude/sessions/$$.json"

echo "a branch named for this machine, continued on the other (2026-09-30, a memo in another repo)"
# Made here, then worked on on the build Mac: its commit names the session by its claude.ai
# URL, and the transcript sits in a sibling repo's project folder there. The name no longer
# decides which machine is read.
HM=$PICKUP_HOST
BG=claude/$HM/2026-09-29-crossing; IG=cccccccc-0000-4000-8000-000000000003
git -C "$T/buildbox" checkout -qb $BG origin/main
commit "$T/buildbox" x.txt "https://claude.ai/code/session_01CROSS" "crossing, on buildbox" && git -C "$T/buildbox" push -q origin $BG
git -C "$R" fetch -q origin
transcript "$IH/.claude/projects/$(slug "$IH/projects/other")/$IG.jsonl" $IG "$IH/projects/demo" $BG "Crossing" "$IH/projects/other" "" "crossing, on buildbox"
check "$(PICKUP_SSH="$T/ssh-peer" P show crossing --no-fetch)" "0" "show it, buildbox answering"
has "$T/out" "buildbox  no worktree for it, 0 session(s) running on it, transcript found" "…buildbox is read, though the name says $HM"
has "$T/out" "handoff   carry — its session is on buildbox" "…and its conversation is carried"
check "$(PICKUP_SSH="$T/ssh-peer" CLAUDE_CODE_ENTRYPOINT=cli P open crossing --transcript --dry-run --no-fetch)" "0" "--transcript on it"
has "$T/out" "would copy buildbox:$IH/.claude/projects/$(slug "$IH/projects/other")/$IG.jsonl here as a fork" "…copies that transcript"
check "$(P show crossing --no-fetch)" "0" "buildbox not answering"
has "$T/out" "buildbox  not read" "…is one line"

echo "review and archive — a probably-launched branch is the owner's call (coding-on-workflow D6)"
V="$HOME/projects/rv"; mkdir -p "$V/.claude" && git -C "$V" init -q && echo '{"checkpoint": true, "main": "main"}' > "$V/.claude/workflow.json"
printf 'one\ntwo\n' > "$V/f.md" && git -C "$V" add -A && git -C "$V" commit -qm base && vbase=$(git -C "$V" rev-parse HEAD)
git -C "$V" checkout -qb claude/laptop/2026-09-20-picked && echo three >> "$V/f.md" && git -C "$V" commit -qam "add three"
echo "draft only on the branch" > "$V/g.md" && git -C "$V" add g.md && git -C "$V" commit -qm "a draft"
git -C "$V" checkout -q main && echo zero > "$V/z.md" && git -C "$V" add z.md && git -C "$V" commit -qm "main moves"
git -C "$V" cherry-pick claude/laptop/2026-09-20-picked~1 claude/laptop/2026-09-20-picked >/dev/null   # on main by other shas
echo "main rewrote it" > "$V/g.md" && git -C "$V" commit -qam "main rewrites the draft"
git -C "$V" checkout -qb claude/laptop/2026-09-20-open "$vbase" && echo wip > "$V/w.md" && git -C "$V" add w.md && git -C "$V" commit -qm wip && git -C "$V" checkout -q main
check "$(P review picked --repo "$V" --no-fetch)" 0 "review: exits 0"
has "$T/out" "verdict   probably launched: every commit has an equivalent on main" "  the verdict, with its reason"
has "$T/out" "— on main as " "  each commit named with its equivalent on main"
has "$T/out" "g.md — differs — main edited it since" "  each file: identical, or differs and why"
has "$T/out" "would lose 1 line the branch added that main does not have" "  what archiving would lose: only the branch's own lines main lacks"
has "$T/out" "+ draft only on the branch" "  shown"
has "$T/out" "archive   $B/pickup archive claude/laptop/2026-09-20-picked --confirmed" "  and the two exits, by absolute path"
check "$(P archive picked --repo "$V" --no-fetch)" 1 "archive without --confirmed: refused"
has "$T/out" "it records that Sam confirmed" "  and says why"
check "$(P archive claude/laptop/2026-09-20-open --confirmed --repo "$V" --no-fetch)" 1 "archive of a branch not on main: refused"
has "$T/out" "pick it up instead" "  pick it up instead"
tip=$(git -C "$V" rev-parse claude/laptop/2026-09-20-picked)
check "$(P archive picked --confirmed --repo "$V" --no-fetch)" 0 "archive --confirmed of the probably-launched one: done"
git -C "$V" show-ref -q --verify refs/heads/claude/laptop/2026-09-20-picked; check $? 1 "  the branch is gone from the list"
check "$(git -C "$V" rev-parse refs/archive/claude/laptop/2026-09-20-picked)" "$tip" "  kept under refs/archive at its tip"
grep -q " refs/archive/claude/laptop/2026-09-20-picked $CONFIRMED$" "$V/.git/claude/archived"; check $? 0 "  with the owner's reason in the record (rename S3: branches.CONFIRMED)"
has "$T/out" "restore: git -C $(cd "$V" && pwd -P) branch claude/laptop/2026-09-20-picked refs/archive/" "  and it prints the restore line"

echo "seed — a follow-up for a session that does not exist yet (docs/record/followup-handoff-2026-09-29.md)"
cd "$R"
TODAY=$(date +%F); HN=$PICKUP_HOST
SN=claude/$HN/$TODAY-omega; SB="$T/brief.md"
{ echo "# omega — handoff from demo: tests, $TODAY"; echo "Task: sweep the omega worktrees"; echo "Tier: Opus 5.5 high"
  for i in $(seq 1 27); do echo "Why: evidence line $i"; done; } > "$SB"
check "$(CLAUDE_CODE_SESSION_ID=$Q P seed omega --file "$SB" --dry-run --no-fetch)" 0 "seed --dry-run"
has "$T/out" "would seed $SN in $R: commit docs/handoff/$TODAY-omega.md (31 lines)" "…names the branch, the repo and the file"
git show-ref -q --verify refs/heads/$SN; check $? 1 "…and makes nothing"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed omega --file "$SB" --no-fetch)" 0 "seed"
has "$T/out" "seeded $SN in demo — docs/handoff/$TODAY-omega.md, 31 lines; pushed" "…commits and pushes"
check "$(git log --format=%s main..$SN)" "Seed: omega" "one Seed: commit, from local main"
check "$(git diff --name-only main $SN)" "docs/handoff/$TODAY-omega.md" "…adding only the brief, so it is never 'no net change'"
check "$(git show $SN:docs/handoff/$TODAY-omega.md | tail -n +2 | cmp - "$SB" && echo same)" "same" "…source preserved after its work header"
check "$(git show $SN:docs/handoff/$TODAY-omega.md | python3 -c 'import json,sys; h=sys.stdin.readline(); assert h.startswith("Work: "); w=json.loads(h[6:]); m=w["members"][0]; t="sweep the omega worktrees"; print(w["version"], w["kind"], m.startswith("task:") and t not in h)')" \
  "1 task True" "…the header records the task identity as a digest, never its words"
git log -1 --format=%B $SN > "$T/msg"
has "$T/msg" "> sweep the omega worktrees" "the task is the commit's Prompt"
has "$T/msg" "Seeded-By: demo/9aaaaaaa on $HN" "…with who seeded it"
hasnt "$T/msg" "Claude-Session:" "…and no Claude-Session trailer, so open never picks up the seeding session (R2)"
check "$(git rev-parse origin/$SN)" "$(git rev-parse $SN)" "origin has it"
check "$(git worktree list | grep -c omega)" "0" "no worktree made"
has "$T/out" "→ new-tab: fresh, as asked" "from VS Code with other work: its tab opens at once (D2 b)"
has "$T/out" "prompt=%2Fpickup%20%27claude%2F$HN%2F$TODAY-omega%27%20--fresh" "…pre-filled with /pickup '<branch>' --fresh"
# the seed's own Work: line is no change of the brief (work-sizing S2's review)
SNTIP=$(git rev-parse $SN)
check "$(P brief $SN --text "$(cat "$SB")" --no-fetch)" 1 "pickup brief with the text just seeded: refused"
has "$T/out" "nothing to brief" "…as already written there"
check "$(git rev-parse $SN)" "$SNTIP" "…and commits nothing, so its Work header stays"
# nor is it counted: a brief at the cap, taken from its branch and edited, is briefed again
CB=claude/$HN/$TODAY-atcap
{ echo "Task: sweep the omega worktrees"; for i in $(seq 1 59); do echo "Why: line $i"; done; } > "$T/atcap.md"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed atcap --file "$T/atcap.md" --no-fetch)" 0 "seed, 60 lines"
check "$(P brief $CB --text "$(git show "$CB:docs/handoff/$TODAY-atcap.md" | sed 's/line 59$/line 59, edited/')" --no-fetch --dry-run)" 0 "pickup brief with its 61 lines, one the seed's Work header"
check "$(P brief $CB --text "$(git show "$CB:docs/handoff/$TODAY-atcap.md"; echo more)" --no-fetch --dry-run)" 1 "…and one line more is over the cap"
has "$T/out" "61 lines" "…which counts the author's lines alone"
git push -q origin --delete $CB; git branch -qD $CB
# a stray byte in the brief that stands there ends no brief: read with replacement
OB=claude/$HN/$TODAY-oddbyte
odd=$(printf 'Task: caf\351\n' | git hash-object -w --stdin)
tree=$(printf '100644 blob %s\t%s\n' "$odd" "$TODAY-oddbyte.md" | git mktree)
tree=$(printf '040000 tree %s\thandoff\n' "$tree" | git mktree); tree=$(printf '040000 tree %s\tdocs\n' "$tree" | git mktree)
git update-ref refs/heads/$OB "$(git commit-tree "$tree" -p main -m 'Seed: oddbyte')"
check "$(P brief $OB --text 'Task: the next step' --no-fetch --dry-run)" 0 "pickup brief over a brief that holds a stray byte"
hasnt "$T/out" "Traceback" "…reads it, no traceback"
git update-ref -d refs/heads/$OB
echo "a fresh session where dispatch takes the repo: dispatched, not a tab or a window (the owner, 2026-10-13)"
: > "$T/dispatch.calls"
SP=claude/$HN/$TODAY-psi
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_DISPATCH="$T/dispatch" P seed psi --file "$SB" --no-fetch)" 0 "a seed, started…"
has "$T/out" "dispatched $SP: a fresh session runs it unattended, not a tab" "…is dispatched"
hasnt "$T/out" "vscode://" "…no tab"
has "$T/dispatch.calls" "$SP --repo" "…dispatch on the seed"
has "$T/dispatch.calls" " --next" "…--next: pushed and confirmed from its log"
: > "$T/dispatch.calls"
# S5 (dispatch-queue eligibility): a brief's frontmatter `needs:` line rides to dispatch as --needs, names lower-cased
SN2=claude/$HN/$TODAY-needsa; SB2="$T/brief-needs.md"
{ printf -- '---\nneeds: Feat-A, feat-b\n---\n'; cat "$SB"; } > "$SB2"
: > "$T/dispatch.calls"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_DISPATCH="$T/dispatch" P seed needsa --file "$SB2" --no-fetch)" 0 "a seed whose brief says needs:…"
has "$T/dispatch.calls" "$SN2 --repo" "  is dispatched"
has "$T/dispatch.calls" "--needs feat-a,feat-b" "  with the needs passed on, lower-cased and comma-joined"
SN3=claude/$HN/$TODAY-needsb; SB3="$T/brief-badneeds.md"
{ printf -- '---\nneeds: feat-a, Bad Name!\n---\n'; cat "$SB"; } > "$SB3"
: > "$T/dispatch.calls"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_DISPATCH="$T/dispatch" P seed needsb --file "$SB3" --no-fetch)" 0 "a seed with a malformed need…"
has "$T/dispatch.calls" "--needs feat-a, bad name!" "  is passed on as written, for dispatch to refuse (dropped, it would route the run to any host: the review's S2)"
: > "$T/dispatch.calls"
check "$(STUB_RS_NOHOST=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SN2" --fresh --no-fetch)" 1 "dispatch refusing a run no host can meet: a stop…"
has "$T/out" "never queued — no tab" "  …naming why"
check "$(STUB_RS_FAIL=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SN2" --fresh --no-fetch)" 1 "any other refusal of a run with needs: a stop too (S5's landing review)…"
has "$T/out" "it needs feat-a,feat-b — no tab" "  …naming the needs"
hasnt "$T/out" "not opened (PICKUP_NO_START)" "  …and no window opens"
hasnt "$T/out" "not opened (PICKUP_NO_START)" "  …and no tab or window opens on a Mac that lacks the feature"
# S6's sixth landing review: the spawn gate's refusal of a seed with no needs and no origin — never the tab or window
# a plain refusal gets, which would start the run around the gate (the fourth landing review, item 2)
check "$(STUB_RS_S6=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SP" --fresh --no-fetch)" 1 \
  "dispatch refusing at the spawn gate: a stop…"
has "$T/out" "at the spawn gate — no tab or window" "  …naming why"
hasnt "$T/out" "not opened (PICKUP_NO_START)" "  …and no tab or window opens"
check "$(STUB_RS_S6NOTE=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SP" --fresh --no-fetch)" 0 \
  "  a plain refusal after an \`==\` note that carries the S6 tag: the tab or window as before, not the gate's stop"
hasnt "$T/out" "at the spawn gate" "  …never read as the gate's"
: > "$T/dispatch.calls"
{ printf -- '---\nneeds: [Feat-A, feat-b]\n---\n'; cat "$SB"; } > "$T/brief-list.md"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_DISPATCH="$T/dispatch" P seed needsd --file "$T/brief-list.md" --no-fetch)" 0 "a bracketed list…"
has "$T/dispatch.calls" "--needs feat-a,feat-b" "  reads as the names in it"
: > "$T/dispatch.calls"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_DISPATCH="$T/dispatch" P seed needsc --file "$SB" --no-fetch)" 0 "a seed with no needs line…"
check "$(grep -c -- '--needs' "$T/dispatch.calls")" "0" "  passes none"
check "$(CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" P open "$SP" --fresh --note 'mind the cache' --no-fetch)" 0 "open --fresh from a terminal…"
has "$T/dispatch.calls" "--note mind the cache" "…dispatched, the note passed on"
hasnt "$T/out" "new Terminal window" "…no Terminal window"
check "$(CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" P open "$SP" --fresh --account acct-a --dry-run --no-fetch)" 0 "a fresh dispatch with a requested login…"
has "$T/out" "--account acct-a --account-why" "…carries the login's reason to dispatch"
has "$T/out" "pickup: preserve the explicitly requested login" "…names the pickup continuation"
check "$(CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open alpha --fresh --no-fetch)" 0 "a branch with no brief…"
has "$T/out" "not opened (PICKUP_NO_START)" "…opens its window as before"
check "$(STUB_RS_FAIL=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SP" --fresh --no-fetch)" 0 "dispatch refusing (exit 2)…"
has "$T/out" "dispatch refused it (exit 2), so the tab or window instead" "…the window as before, with its reason"
has "$T/out" "not opened (PICKUP_NO_START)" "…and the window opens"
check "$(STUB_RS_DIE=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" P open "$SP" --fresh --no-fetch)" 1 "dispatch failing after scheduling (exit 1): a stop"
has "$T/out" "dispatch failed (exit 1) — nothing confirmed started" "…naming dispatch"
check "$(STUB_RS_QUEUED=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SP" --fresh --no-fetch)" 0 "dispatch queuing it (exit 0, dispatch-queue S3)…"
has "$T/out" "dispatched $SP: queued as fleet:demo--stage, the queue starts it — not a tab" "…said as queued, naming its entry"
hasnt "$T/out" "not opened (PICKUP_NO_START)" "…and no window opens"
check "$(STUB_RS_HELD=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SP" --fresh --no-fetch)" 1 "an exit 2 naming the branch's queue entry: a stop (the first S1 review's item 1)…"
has "$T/out" "the queue holds $SP already, or does not read — no tab beside it" "…never a tab beside the claimed step"
hasnt "$T/out" "not opened (PICKUP_NO_START)" "…no window"
check "$(STUB_RS_UNREAD=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SP" --fresh --no-fetch)" 1 "an exit 2 saying the queue does not read: a stop too (S3's landing review, item 5)…"
hasnt "$T/out" "not opened (PICKUP_NO_START)" "…no tab beside an entry nobody can see"
check "$(STUB_RS_UNTOLD=1 CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=cli PICKUP_DISPATCH="$T/dispatch" PICKUP_NO_START=1 P open "$SP" --fresh --no-fetch)" 1 "an exit 2 that could not tell whether the queue holds it: a stop (S3's third landing review, in-round)…"
hasnt "$T/out" "not opened (PICKUP_NO_START)" "…no tab beside an entry that may still be claimed"
mkdir -p "$(git -C "$R" rev-parse --path-format=absolute --git-common-dir)/claude/dispatched"
echo "$(date +%s) buildbox $SP" > "$(git -C "$R" rev-parse --path-format=absolute --git-common-dir)/claude/dispatched/psi"
: > "$T/dispatch.calls"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_DISPATCH="$T/dispatch" P seeds --mine --open --no-fetch)" 0 "seeds --open (finish) after dispatch already sent it…"
has "$T/out" "already dispatched" "…says so"
check "$(grep -c "$SP" "$T/dispatch.calls")" "0" "…and does not send it twice"
check "$(P list --no-fetch)" 0 "list"
has "$T/out" "omega · $SN" "the seed is an open branch"
has "$T/out" "seed — not started; brief docs/handoff/$TODAY-omega.md" "…marked as a seed"
has "$T/out" "last asked: \"sweep the omega worktrees\"" "…with its task as last asked"
check "$(P show omega --no-fetch)" 0 "show"
has "$T/out" "seed — not started; brief docs/handoff/$TODAY-omega.md, seeded by demo/9aaaaaaa on $HN" "…names the brief and who seeded it"
check "$(CLAUDE_CODE_SESSION_ID=abcdef01-0000-4000-8000-00000000000b P open omega --fresh --dry-run --no-fetch)" 0 "the fresh tab's /pickup --fresh"
has "$T/out" "→ here: fresh, as asked" "…adopts it"
has "$T/out" "docs/handoff/$TODAY-omega.md" "…and the bundle names the brief"
check "$(cd "$WHOOKS" && python3 -c '
import sys, branches
from pathlib import Path
root = Path(sys.argv[1]); b = branches.collect(root)[sys.argv[2]]; tgt = branches.target(root, "main")
print(branches.prove(root, b, tgt), branches.probably(root, b, tgt))' "$R" "$SN")" "None None" "branches.py: not launched, not even probably (R1)"
check "$(CLAUDE_CODE_SESSION_ID=$Q P seed omega --file "$SB" --no-fetch)" 1 "the same topic again: refused (R7)"
has "$T/out" "omega is already open as $SN" "…naming the branch"
# seed-fast: seed judges only the branches its topic can clash with, never the whole listing (802 branches
# outran dispatch --ship's 300 s seed timeout, 2026-12-05)
cat > "$T/only_probe.py" <<'PY'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
l = SourceFileLoader("pk_only", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pk_only", l)); l.exec_module(m)
seen = []
real = m.branch_info
m.branch_info = lambda root, main, name, *a, **k: (seen.append(name), real(root, main, name, *a, **k))[1]
root = m.Path(sys.argv[2])
d = m.collect(root, fetch=False, only=lambda n: m.parse_name(n)[2] == "omega")
none = m.collect(root, fetch=False, only=lambda n: m.parse_name(n)[2] == "no-such-topic")
print(seen == [sys.argv[3]], [b["name"] for b in d["branches"]] == [sys.argv[3]], none["branches"], bool(none["host"]))
PY
check "$(python3 "$T/only_probe.py" "$B/pickup" "$R" "$SN" 2>&1)" "True True [] True" \
  "seed's listing (collect only=): judges its topic's branch alone, and none for a fresh topic"
python3 -c 'print("Task: x\n" + "y" * 5000)' > "$T/big.md"
check "$(P seed bigone --file "$T/big.md" --no-fetch)" 1 "a brief over 4,000 characters: refused"
has "$T/out" "over 60 lines or 4,000 characters" "…and says what the cap is"
printf 'no task here\n' > "$T/notask.md"
check "$(P seed notask --file "$T/notask.md" --no-fetch)" 1 "a brief without a Task: line: refused"
check "$(P seed Bad_Topic --file "$SB" --no-fetch)" 1 "a topic that is no branch-name part: refused"
echo "sandboxed-seed: helm send's seed from a sandboxed Mac session, every ps refused (docs/sandboxed-seed-2026-11-04.md)"
# a live registry entry with a start to check, so the walk is reached: before the fix, the PermissionError killed the seed
echo "{\"pid\":$$,\"sessionId\":\"5b5b5b5b-0000-4000-8000-000000000005\",\"cwd\":\"$R\",\"procStart\":\"$start\",\"status\":\"busy\"}" > "$HOME/.claude/sessions/$$.json"
SXN=claude/$HN/$TODAY-sbxseed
# the brief as helm send writes it (sendlib's BRIEF): its handoff lines make the one-step blueprint
printf '# sbxseed — sent with helm send from laptop, %s\nTask: probe the node road\nTier: worker\nWhy: sent by a test to skipper · demo.\nStart here: the task above.\nDone means: the task done and committed.\nNot this: a landing.\n' "$TODAY" > "$T/sbx.md"
check "$(CLAUDE_CODE_SESSION_ID=$Q PSR seed sbxseed --file "$T/sbx.md" --repo "$R" --no-start --no-fetch)" 0 "helm send's form (--no-start), ps refused: seeded"
has "$T/out" "seeded $SXN in demo — docs/handoff/$TODAY-sbxseed.md, 8 lines; pushed" "…laid and pushed, the line helm send reads"
has "$T/out" "and its one-step blueprint docs/blueprints/$TODAY-sbxseed.md" "…with the blueprint the yard lays"
hasnt "$T/out" "PermissionError" "…never the sandbox's refusal"
check "$(grep -c -- '-o lstart=' "$T/ps.refused")" "1" "…the live registry asked once, after the seed, and refused (a fresh topic's check reads no registry since seed-fast)"
git log -1 --format=%B $SXN > "$T/msg"
has "$T/msg" "Seeded-By: demo/9aaaaaaa on $HN" "…who seeded it from the session's env, as with ps answering"
check "$(git rev-parse origin/$SXN)" "$(git rev-parse $SXN)" "…on origin, where the yard reads it"
rm -f "$HOME/.claude/sessions/$$.json"
# the VS Code walks a plain seed's start reaches (fresh_kind): ps refused reads as no window and no CLI from
# VSCODE_PID — the fallbacks the code has when no extension host is found — never a traceback
cat > "$T/vsc_probe.py" <<'PY'
import importlib.util, os, shutil, sys
from importlib.machinery import SourceFileLoader
l = SourceFileLoader("pk", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pk", l)); l.exec_module(m)
os.environ["VSCODE_PID"] = str(os.getppid())
for k in ("PICKUP_VSCODE_WINDOW", "PICKUP_VSCODE_CLI"):
    os.environ.pop(k, None)
m.APP_CLI = m.Path(sys.argv[2])
shutil.which = lambda *a, **k: None
print(m._vscode_window(), m.code_cli())
PY
: > "$T/ps.refused"
check "$(PS_REFUSED_LOG="$T/ps.refused" python3 "$PSR_PY" "$T/vsc_probe.py" "$B/pickup" "$T/no-app" 2>&1)" "None None" \
  "ps refused: this VS Code window unknown, the CLI not found by VSCODE_PID"
check "$(grep -c '^ps ' "$T/ps.refused")" "2" "…both walks asked ps, and were refused"
echo "routed comments S2: a paged doc a brief names — keel's gate first, its Routed: line in the same commit"
cat > "$T/keel-stub" <<'EOF'
#!/usr/bin/env python3
import json, os, sys
open(os.environ["KEELSTUB_LOG"], "a").write(" ".join(sys.argv[1:]) + "\n")
sys.stdin.read()
mode = os.environ.get("KEELSTUB", "ok")
if mode == "refuse":
    print(json.dumps({"docs": [], "refused": ["unreflected on docs/r.md's page: 1 thread, 0 Saves"], "notes": [], "last_step": ""}))
    sys.exit(3)
if mode == "crash":
    print("Traceback: boom", file=sys.stderr)
    sys.exit(1)
drop = "--drop" in sys.argv
text = "# R\n\nStatus: open\n" + ("" if drop else "Routed: 2026-10-26T10:00:00Z · page sp-9 · x\n")
print(json.dumps({"docs": [{"rel": "docs/r.md", "text": text, "space": "sp-9"}], "refused": [],
                  "notes": ["docs/r.md: 1 thread read, 0 judged here"], "last_step": "" if drop else "Last step: keel routed check docs/r.md"}))
EOF
chmod +x "$T/keel-stub"; export KEELSTUB_LOG="$T/keel-stub.log"; : > "$KEELSTUB_LOG"
check "$(CLAUDE_CODE_SESSION_ID=$Q KEELSTUB=refuse PICKUP_KEEL="$T/keel-stub" PICKUP_NO_START=1 P seed routeda --file "$SB" --no-fetch)" 1 "a thread unreflected on the page: the seed refused"
has "$T/out" "keel's gate refused: unreflected on docs/r.md's page" "…in the gate's words"
check "$(git branch --list "*-routeda" | wc -l | tr -d ' ')" "0" "…and no branch made"
has "$KEELSTUB_LOG" "routed line --repo $R --ref $(git rev-parse main) --branch claude/$HN/$TODAY-routeda --brief - --check" "…keel asked with --check, on main's tip, for the new branch"
check "$(CLAUDE_CODE_SESSION_ID=$Q KEELSTUB=crash PICKUP_KEEL="$T/keel-stub" PICKUP_NO_START=1 P seed routeda --file "$SB" --no-fetch)" 1 "a gate that cannot run: refused (fails closed)"
has "$T/out" "the gate could not run: run it again" "…as a pass-through refusal"
check "$(CLAUDE_CODE_SESSION_ID=$Q KEELSTUB=ok PICKUP_KEEL="$T/keel-stub" PICKUP_NO_START=1 P seed routeda --file "$SB" --no-fetch --dry-run --routing t-1 t-2)" 0 "--dry-run --routing: would seed"
has "$KEELSTUB_LOG" "--check --dry-run --routing t-1 t-2" "…keel told to log nothing, and the threads this seed routes (S2 review, findings 6 and 7)"
has "$T/out" "docs/r.md's Routed: line" "…naming the line it would write"
check "$(git branch --list "*-routeda" | wc -l | tr -d ' ')" "0" "…and no branch made"
check "$(CLAUDE_CODE_SESSION_ID=$Q KEELSTUB=ok PICKUP_KEEL="$T/keel-stub" PICKUP_NO_START=1 P seed routeda --file "$SB" --no-fetch)" 0 "a clear page: seeded"
RB=claude/$HN/$TODAY-routeda
check "$(git show "$RB:docs/r.md" | grep -c '^Routed: ')" "1" "…the doc's Routed: line in the seed's own commit"
check "$(git log --format=%s main..$RB)" "Seed: routeda" "…one commit"
has "$T/out" "routed: docs/r.md carries its Routed: line in this commit" "…and says so"
git log -1 --format=%B $RB > "$T/msg"
has "$T/msg" "Routed-By: pickup seed (docs/r.md)" "…its trailer, which the lookout reads as no person's answer"
check "$(git show "$RB:docs/handoff/$TODAY-routeda.md" | tail -1)" "Last step: keel routed check docs/r.md" "…and the brief's last step is the run's own check"
# the Work header is this tool's own line: a brief near the caps keeps its last step (work-sizing S2's landing review)
python3 - "$SB" "$T/near-cap.md" <<'EOF'
import sys
text = open(sys.argv[1]).read().rstrip("\n") + "\n"
open(sys.argv[2], "w").write(text + "x" * (3920 - len(text)) + "\n")
EOF
check "$(CLAUDE_CODE_SESSION_ID=$Q KEELSTUB=ok PICKUP_KEEL="$T/keel-stub" PICKUP_NO_START=1 P seed routedcap --file "$T/near-cap.md" --no-fetch)" 0 "a brief near the caps: seeded"
git show "claude/$HN/$TODAY-routedcap:docs/handoff/$TODAY-routedcap.md" > "$T/near-cap.out"
check "$(sed -n '1s/^\(Work: \).*/\1/p' "$T/near-cap.out")$(tail -1 "$T/near-cap.out")" "Work: Last step: keel routed check docs/r.md" "…with its Work header and its last step both"
check "$(KEELSTUB=ok PICKUP_KEEL="$T/keel-stub" P brief "claude/$HN/$TODAY-routedcap" --text "$(grep -v '^Last step:' "$T/near-cap.out" | sed 's/omega/gamma/')" --no-fetch)" 0 "pickup brief with that text edited, its Work header still on it"
check "$(git show "claude/$HN/$TODAY-routedcap:docs/handoff/$TODAY-routedcap.md" | tail -1)" "Last step: keel routed check docs/r.md" "…keeps its last step too"
grep -v '^Last step:' "$T/near-cap.out" | sed 's/omega/delta/' > "$T/near-cap2.md"
check "$(CLAUDE_CODE_SESSION_ID=$Q KEELSTUB=ok PICKUP_KEEL="$T/keel-stub" PICKUP_NO_START=1 P seed routedcap2 --file "$T/near-cap2.md" --no-fetch)" 0 "that text seeded again under another topic"
check "$(git show "claude/$HN/$TODAY-routedcap2:docs/handoff/$TODAY-routedcap2.md" | tail -1)" "Last step: keel routed check docs/r.md" "…keeps its last step, its Work header uncounted"
: > "$KEELSTUB_LOG"
check "$(KEELSTUB=ok PICKUP_KEEL="$T/keel-stub" P brief "$RB" --text 'Task: the step after' --dry-run --no-fetch)" 0 "pickup brief --dry-run"
has "$KEELSTUB_LOG" "--brief - --dry-run" "…keel told to log nothing (finding 6)"
: > "$KEELSTUB_LOG"
check "$(KEELSTUB=ok PICKUP_KEEL="$T/keel-stub" P brief "$RB" --text 'Task: the step after' --unroute --no-fetch)" 0 "pickup brief --unroute (a released start)"
has "$KEELSTUB_LOG" "--drop" "…asks keel to take the line out"
check "$(git show "$RB:docs/r.md" | grep -c '^Routed: ')" "0" "…and the doc leaves the brief's commit without it"
has "$T/out" "unrouted: docs/r.md" "…saying so"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_KEEL= PICKUP_NO_START=1 P seed routedb --file "$SB" --no-fetch)" 0 "no keel here: seeded as before"
has "$T/out" "no keel here: no \`Routed:\` line written" "…with one note"
echo "rabbit-holes S3 (D3-A): a step held on an answer that picks no listed option is no new work"
NP="$T/nopick"; mkdir -p "$NP/docs/handoff" "$NP/.claude" && git -C "$NP" init -q
echo '{"checkpoint": true, "main": "main"}' > "$NP/.claude/workflow.json"
printf '%s\n' '# Roads (design, 2026-11-03)' '' '- **D1 — which road**' '  - A — one road' '  - B — another road' '' \
  '  Reversible: yes' '' '  ➤ Recommended: A' '' '  ➤ Answer:' '  none of these, a third road' '' '## Action plan' '' \
  '- **S1 — build it** — the work · session `worker` · after: D1 · status: not started' \
  '- **S2 — measure** — later · session `worker` · after: S1 · status: not started' > "$NP/docs/roads.md"
git -C "$NP" add -A; git -C "$NP" commit -qm "the design, answered by its owner"
printf 'Task: build S1\nSteps: S1 of docs/roads.md\n' > "$T/np1.md"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed holdme --file "$T/np1.md" --repo "$NP" --no-fetch)" 1 "a seed whose brief names a held step: refused"
has "$T/out" "keel's hold refused: docs/roads.md S1 waits on D1" "…naming the step and the item"
check "$(git -C "$NP" branch --list "*-holdme" | wc -l | tr -d ' ')" "0" "…and no branch made"
printf 'Task: measure\nSteps: S2 of docs/roads.md\n' > "$T/np2.md"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed measureme --file "$T/np2.md" --repo "$NP" --no-fetch)" 0 "a seed naming a step after S1 alone: seeded"
check "$(PICKUP_NO_START=1 P brief "claude/$HN/$TODAY-measureme" --text "$(cat "$T/np1.md")" --repo "$NP" --no-fetch)" 1 "pickup brief naming the held step: refused"
has "$T/out" "keel's hold refused" "…in the hold's words"
check "$(PICKUP_NO_START=1 P brief "claude/$HN/$TODAY-measureme" --text "$(cat "$T/np1.md")" --repo "$NP" --no-fetch --unroute)" 0 "…but --unroute of it is not refused: a released start drops its Routed: line (round 3)"
cat > "$T/np-save-none.json" <<'JSON'
{"rel": "docs/roads.md", "saves": [{"seq": 1, "at": "2026-11-05T12:00:00Z", "from": "acct-owner", "data": {"items": {"D1": "still neither"}}}]}
JSON
cat > "$T/np-save-pick.json" <<'JSON'
{"rel": "docs/roads.md", "saves": [{"seq": 1, "at": "2026-11-05T12:00:00Z", "from": "acct-owner", "data": {"items": {"D1": "B"}}}]}
JSON
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed holdme-none --file "$T/np1.md" --save "$T/np-save-none.json" --repo "$NP" --no-fetch)" 1 "S5: pickup seed --save with a none Save: still refused by keel held"
check "$(CLAUDE_UNATTENDED=1 CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed holdme-unatt --file "$T/np1.md" --save "$T/np-save-pick.json" --repo "$NP" --no-fetch)" 1 "S5: pickup seed --save refused to an unattended caller"
has "$T/out" "an unattended run does not pass --save" "…saying why"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed holdme-pick --file "$T/np1.md" --save "$T/np-save-pick.json" --repo "$NP" --no-fetch)" 0 "S5: pickup seed --save with a picked Save: seeded over the held base"
git -C "$NP" ls-tree --name-only "claude/$HN/$TODAY-holdme-pick" -- docs/handoff/ > "$T/s5-ls.out"
has "$T/s5-ls.out" "docs/handoff/$TODAY-holdme-pick.save" "…committing .save beside the brief"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import branches as b
base = b.out(sys.argv[2], "merge-base", "main", sys.argv[3]); print(b.seed_task(sys.argv[2], base, sys.argv[3]) is not None)' "$WHOOKS" "$NP" "claude/$HN/$TODAY-holdme-pick")" "True" "S5: branches.seed_task still calls a seed carrying .save a seed"
check "$(P seeds --repo "$NP" --no-fetch)" 0 "S5: pickup seeds over the .save seed"
has "$T/out" "holdme-pick" "…lists the .save seed"
echo "a routed seed is still a seed: its doc's Routed: line alone, named by Routed-By: (S2 landing review)"
SR="$T/seedrouted"; mkdir -p "$SR/docs" && git -C "$SR" init -q && mkdir -p "$SR/.claude"
echo '{"checkpoint": true, "main": "main"}' > "$SR/.claude/workflow.json"
printf '# D\n\nStatus: open\n' > "$SR/docs/d.md"; git -C "$SR" add -A; git -C "$SR" commit -qm doc
seedr() {  # seedr <topic> <doc's new text>: a Seed: commit with a brief and the doc, as pickup seed writes it
  git -C "$SR" checkout -qb "claude/x/$TODAY-$1" main; mkdir -p "$SR/docs/handoff"
  printf 'Task: t\n' > "$SR/docs/handoff/$TODAY-$1.md"; printf "$2" > "$SR/docs/d.md"
  git -C "$SR" add -A; git -C "$SR" commit -qm "Seed: $1" -m "Prompt:
> t" -m "Seeded-By: r/$Q on x
Routed-By: pickup seed (docs/d.md)"; git -C "$SR" checkout -q main; }
seedr routedok '# D\n\nStatus: open\nRouted: 2026-10-26T10:00:00Z · page sp-9 · x\n'
seedr routedmore '# D\n\nStatus: changed\nRouted: 2026-10-26T10:00:00Z · page sp-9 · x\n'
st() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import branches as b
base = b.out(sys.argv[2], "merge-base", "main", sys.argv[3]); print(b.seed_task(sys.argv[2], base, sys.argv[3]))' "$WHOOKS" "$SR" "$1"; }
check "$(st "claude/x/$TODAY-routedok")" "t" "seed_task: a seed whose doc gains its Routed: line alone is a seed"
check "$(st "claude/x/$TODAY-routedmore")" "None" "…one that changes more of the doc is not"
check "$(P seeds --repo "$SR" --no-fetch)" 0 "pickup seeds over the routed seeds"
has "$T/out" "routedok" "…lists the routed seed"
hasnt "$T/out" "routedmore" "…never the one that wrote more than its line"
echo "seed --beside: on another branch's tip, never on the branch (routed comments S3, the host rule)"
FB=claude/$HN/$TODAY-fromb
# the carries record's name held by something no write can append to (here a link to a folder, which
# free_carried leaves): refused before the update-ref, no branch made (TODO.md carried-old-folder's fix, 2026-11-24)
CDIR=$(git rev-parse --path-format=absolute --git-common-dir)
mkdir -p "$T/not-a-record" "$CDIR/claude" && ln -s "$T/not-a-record" "$CDIR/claude/carried"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_KEEL= PICKUP_NO_START=1 P seed fromc --file "$SB" --beside $BB)" 1 "--beside with a carries record it cannot write: refused"
has "$T/out" "cannot be written" "…saying the record cannot be written"
check "$(git rev-parse -q --verify "refs/heads/claude/$HN/$TODAY-fromc" || echo none)" "none" "…and before its update-ref: no half-made seed"
rm "$CDIR/claude/carried"
# a pre-2026-11-16 stash folder there: moved whole to carried-stash/legacy-<stamp>/, then the record is written
mkdir -p "$CDIR/claude/carried/20261110-120000/docs" && printf 'an old discarded edit\n' > "$CDIR/claude/carried/20261110-120000/docs/d.md"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_KEEL= PICKUP_NO_START=1 P seed fromb --file "$SB" --beside $BB --dry-run)" 0 "--beside --dry-run"
check "$(if test -d "$CDIR/claude/carried"; then echo 0; else echo 1; fi)" 0 "…a dry run moves nothing: the old stash folder is still there"
has "$T/out" "on $BB's tip ($(git rev-parse --short=7 origin/$BB))" "…names the tip it would seed on (fetched: $BB is on origin only)"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_KEEL= PICKUP_NO_START=1 P seed fromb --file "$SB" --beside $BB)" 0 "--beside another host's branch, fetched: seeded"
has "$T/out" "moved the old stash folder" "…saying it moved the old stash folder aside"
check "$(git rev-parse $FB^)" "$(git rev-parse origin/$BB)" "…its one commit's parent is the branch's tip"
check "$(git log --format=%s origin/$BB..$FB)" "Seed: fromb" "…one commit beyond it"
check "$(git rev-parse origin/$BB)" "$(git -C "$T/buildbox" rev-parse $BB)" "…and the branch itself is untouched"
git log -1 --format=%B $FB > "$T/msg"
has "$T/msg" "Seeded-From: $BB $(git rev-parse origin/$BB)" "…its trailer names the branch and the tip"
has "$(git rev-parse --git-common-dir)/claude/carried" "$FB seed $(git rev-parse origin/$BB) $BB" "…the carries pointer in the repo's carried file"
check "$(cat "$CDIR"/claude/carried-stash/legacy-*/20261110-120000/docs/d.md)" "an old discarded edit" "…the old stash folder moved to carried-stash/legacy-<stamp>/, its contents kept"
has "$T/out" "if $BB lands first, this branch's /finish rebases --onto origin/main" "…and says how its carried commits land"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import branches as b
base = b.out(sys.argv[2], "merge-base", "main", sys.argv[3]); print(b.seed_task(sys.argv[2], base, sys.argv[3]) is not None)' "$WHOOKS" "$R" "$FB")" "True" "branches.seed_task: still a seed, though main..tip holds the branch's commits"
check "$(P seeds --no-fetch)" 0 "pickup seeds"
has "$T/out" "fromb" "…lists it"
check "$(cd "$WHOOKS" && python3 -c 'import sys, branches as b
recs = [(c, b.parse_record(r)) for c, _, r in (l.partition(" ") for l in b.read_lines(b.common_dir(sys.argv[1]) / "claude" / b.CARRIED_NAME))]
print([(c, k in b.WHOLE_KINDS) for c, (k, _, src) in recs if src == sys.argv[2]])' "$R" "$BB")" "[('$FB', True)]" "branches.py's survey reads the pointer as the branch carried whole by the seed"
# the branch lands first, rewritten by its /finish (a squash): the seed's own commits go --onto main.
# A local clone stands in for origin's main; nothing is sent back
git clone -q "$O" "$T/land" && git -C "$T/land" merge -q --squash origin/$BB >/dev/null && git -C "$T/land" commit -qm "Land beta"
git -C "$T/land" rebase -q --onto main "$(git rev-parse origin/$BB)" origin/$FB 2>/dev/null
check "$(git -C "$T/land" log --format=%s main..HEAD)" "Seed: fromb" "after the branch landed rewritten: --onto main <Seeded-From sha> keeps the seed's commit alone"
check "$(git -C "$T/land" diff --name-only main HEAD)" "docs/handoff/$TODAY-fromb.md" "…and the landed branch's content is main's"
check "$(P seed fromc --file "$SB" --beside claude/x/nope --no-fetch)" 1 "--beside a branch neither here nor on origin: refused"
has "$T/out" "no branch claude/x/nope here or on origin" "…saying so"
DV=claude/x/$TODAY-divb
git -C "$T/buildbox" checkout -q -b $DV && commit "$T/buildbox" dv.txt bbbbbbbb "remote side"
git -C "$T/buildbox" push -q origin $DV
git update-ref refs/heads/$DV "$(git commit-tree "main^{tree}" -p main -m 'local side')"
check "$(P seed fromd --file "$SB" --beside $DV)" 1 "--beside a branch whose local and origin tips diverged: refused"
has "$T/out" "have diverged" "…nothing here rebases"
check "$(git branch --list "*-fromd" | wc -l | tr -d ' ')" "0" "…and no branch made"
check "$(GIT_ALLOW_PROTOCOL=ext P seed frome --file "$SB" --beside $BB)" 1 "--beside a branch whose fetch fails: refused, never seeded from a stale tracking ref"
has "$T/out" "could not fetch $BB from origin" "…in words the lookout tries again (PICKUP_PASSING_RE)"
check "$(git branch --list "*-frome" | wc -l | tr -d ' ')" "0" "…and no branch made"
# a branch this machine saw on origin, gone from it since (landed and deleted): pickup's own `fetch --prune`
# drops the tracking ref, and the local branch, its upstream [gone], is stale
GB=claude/x/$TODAY-goneb
git -C "$T/buildbox" fetch -q origin && git -C "$T/buildbox" checkout -q -b $GB origin/main && commit "$T/buildbox" gb.txt bbbbbbbb "gone side"
git -C "$T/buildbox" push -q origin $GB && git fetch -q origin "+refs/heads/$GB:refs/remotes/origin/$GB" && git branch -q --track $GB origin/$GB
git -C "$O" update-ref -d "refs/heads/$GB"
check "$(P seed fromg --file "$SB" --beside $GB)" 1 "--beside a branch gone from origin since this machine had it: refused (the S3 second landing review's item 10)"
has "$T/out" "$GB is gone from origin" "…never seeded from the stale local branch"
check "$(git branch --list "*-fromg" | wc -l | tr -d ' ')" "0" "…and no branch made"
check "$(P seed fromg --file "$SB" --beside $GB --dry-run --no-fetch) $(grep -c 'gone from origin' "$T/out")" "0 0" "…while --no-fetch seeds from what this machine has, as the refusal says"
git update-ref -d "refs/heads/$GB"
# the --beside wording (routed S4's fix, issue [routed-s4] (e)): local main behind origin's says nothing of a seed off a
# branch's tip, which carries none of main's lag; and a blueprint already on that branch is "already on" it, not on main
OLDOM=$(git rev-parse refs/remotes/origin/main)
git update-ref refs/remotes/origin/main "$(git commit-tree "main^{tree}" -p main -m 'main moves on, on origin')"
BW=claude/x/$TODAY-bpw
printf '# fromw — handoff from demo: tests, %s\nTask: a one-block ship\nTier: Opus 5.5 high\nWhy: evidence\nStart here: a\nDone means: b\nNot this: c\n' "$TODAY" > "$T/brief-w.md"
WBLOB=$(printf 'a ship of its own\n' | git hash-object -w --stdin)
GIT_INDEX_FILE="$T/idx-w" git read-tree main
GIT_INDEX_FILE="$T/idx-w" git update-index --add --cacheinfo "100644,$WBLOB,docs/blueprints/$TODAY-fromw.md"
git update-ref "refs/heads/$BW" "$(git commit-tree "$(GIT_INDEX_FILE="$T/idx-w" git write-tree)" -p main -m 'a ship on the branch')"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_KEEL= PICKUP_NO_START=1 P seed fromw --file "$T/brief-w.md" --beside $BW --no-fetch)" 0 "--beside while local main is behind origin's: seeded"
hasnt "$T/out" "behind origin" "…no word of main's lag: a seed off a branch's tip carries none of it"
has "$T/out" "no blueprint beside the brief: docs/blueprints/$TODAY-fromw.md is already on $BW" "…a blueprint already on the branch is said to be on it, not on main"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_KEEL= PICKUP_NO_START=1 P seed fromw2 --file "$T/brief-w.md" --no-fetch)" 0 "a plain seed off local main, behind origin's"
has "$T/out" "local main is 1 behind origin" "…says so: it is off main"
git update-ref refs/remotes/origin/main "$OLDOM"
echo "seed: a brief's Course doc only on the caller's branch is carried, seeded beside that branch (seed-plan-base)"
CW=claude/$HN/$TODAY-planner
git worktree add -q "$T/wt-planner" -b $CW main
mkdir -p "$T/wt-planner/docs" && printf '# Plan\n\n## Action plan\n\n### S1 — a step\nstatus: not started\n' > "$T/wt-planner/docs/plan-cw.md"
git -C "$T/wt-planner" add docs/plan-cw.md && git -C "$T/wt-planner" commit -qm "the plan, on the caller's branch only"
cwbrief() { printf '# %s — handoff from demo: tests, %s\n%s\nTier: Opus 5.5 high\nWhy: evidence\nStart here: a\nDone means: b\nNot this: c\n' "$1" "$TODAY" "$2" > "$T/brief-$1.md"; }
CS() { (cd "$1" && shift && CLAUDE_CODE_SESSION_ID=$Q PICKUP_KEEL= PICKUP_NO_START=1 P seed "$@" --no-fetch --no-start --no-blueprint); }
cwbrief cwseed 'Task: Build S1 of docs/plan-cw.md'
check "$(CS "$T/wt-planner" cwseed --file "$T/brief-cwseed.md")" 0 "a Task: Build S1 of a doc on the caller's branch alone: seeded"
SC=claude/$HN/$TODAY-cwseed
check "$(git cat-file -t "$SC:docs/plan-cw.md" 2>&1)" "blob" "…the seed's branch has the doc"
check "$(git rev-parse $SC^)" "$(git rev-parse $CW)" "…its one commit's parent is the caller's tip"
git log -1 --format=%B $SC > "$T/msg"
has "$T/msg" "Based on $CW's tip: the brief's Course doc docs/plan-cw.md is not on main, and the seed carries it from there." "…the seed commit says which base and why"
has "$T/msg" "Seeded-From: $CW $(git rev-parse $CW)" "…with the --beside road's trailer"
has "$T/out" "Based on $CW's tip" "…and pickup says so"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import branches as b
base = b.out(sys.argv[2], "merge-base", "main", sys.argv[3]); print(b.seed_task(sys.argv[2], base, sys.argv[3]) is not None)' "$WHOOKS" "$R" "$SC")" "True" "…and it still reads as a seed"
cwbrief cwsteps 'Task: the next step
Steps: S1 of docs/plan-cw.md'
check "$(CS "$T/wt-planner" cwsteps --file "$T/brief-cwsteps.md" --dry-run)" 0 "a Steps: line naming the doc: --dry-run"
has "$T/out" "on $CW's tip ($(git rev-parse --short=7 $CW))" "…would seed on the caller's tip"
cwbrief cwabs "Task: Build S1 of /srv/elsewhere/$(basename "$R")/.claude/worktrees/planner/docs/plan-cw.md"
check "$(CS "$T/wt-planner" cwabs --file "$T/brief-cwabs.md" --dry-run)" 0 "a doc named by another Mac's worktree path: --dry-run"
has "$T/out" "on $CW's tip" "…read as this repo's doc, found on the caller's tip"
cwbrief cwmain 'Task: Build S1 of docs/plan-cw.md'
check "$(CS "$R" cwmain --file "$T/brief-cwmain.md")" 1 "called from main, the doc on another branch alone: refused"
has "$T/out" "the brief's Course doc docs/plan-cw.md is not on main" "…naming the doc"
has "$T/out" "$CW has it: seed --beside $CW" "…and the branch that has it, never the seed made beside it, with the line that seeds beside it"
check "$(git branch --list "*-cwmain" | wc -l | tr -d ' ')" "0" "…and no branch made"
check "$(CS "$R" cwmain --file "$T/brief-cwmain.md" --beside $CW --dry-run)" 0 "…--beside that branch: seeds on its tip"
cwbrief cwnone 'Task: Build S2 of docs/plan-nowhere.md'
check "$(CS "$T/wt-planner" cwnone --file "$T/brief-cwnone.md")" 1 "a doc on no branch: refused"
has "$T/out" "the brief's Course doc docs/plan-nowhere.md is not on main or $CW" "…naming the doc and where it looked"
check "$(git branch --list "*-cwnone" | wc -l | tr -d ' ')" "0" "…and no branch made"
printf '# draft\n' > "$T/wt-planner/docs/plan-draft.md"
cwbrief cwdraft 'Task: Build S1 of docs/plan-draft.md'
check "$(CS "$T/wt-planner" cwdraft --file "$T/brief-cwdraft.md")" 1 "a doc uncommitted in the caller's worktree: refused"
has "$T/out" "docs/plan-draft.md is in $(cd "$T/wt-planner" && pwd -P) uncommitted: commit it, then seed" "…saying so"
rm -f "$T/wt-planner/docs/plan-draft.md"
check "$(CS "$R" cwbeside --file "$T/brief-cwnone.md" --beside $CW)" 1 "--beside a tip without the doc: refused"
has "$T/out" "is not on $CW's tip" "…naming that tip"
cwbrief cwother 'Task: Build S1 of /srv/elsewhere/another-repo/docs/plan.md'
check "$(CS "$R" cwother --file "$T/brief-cwother.md" --dry-run)" 0 "another repo's doc: no Course doc of this seed's, seeded off main as before"
has "$T/out" "on local main" "…on local main"
cwbrief cwlink 'Task: Build S1 of [docs/plan-cw.md](../plan-cw.md)'
check "$(CS "$T/wt-planner" cwlink --file "$T/brief-cwlink.md" --dry-run)" 0 "the doc written as a Markdown link: read as its path"
has "$T/out" "on $CW's tip" "…and found on the caller's tip"
cwbrief cwrec 'Task: Write the S1 record in docs/record/new-plan.md'
check "$(CS "$R" cwrec --file "$T/brief-cwrec.md" --dry-run)" 0 "a Task naming a doc the build will write: no Course doc, seeded off main"
has "$T/out" "on local main" "…on local main"
cwbrief cwup 'Task: Build S2 of ../other-repo/docs/plan.md'
check "$(CS "$R" cwup --file "$T/brief-cwup.md" --dry-run)" 0 "a ../ doc is another repo's: seeded off main"
check "$(CS "$T/wt-planner" cwmainb --file "$T/brief-cwseed.md" --beside main)" 1 "--beside main asked for, the doc only on the caller's branch: refused, never re-picked"
has "$T/out" "is not on main's tip" "…naming the base asked for"
OLDOM2=$(git rev-parse refs/remotes/origin/main)
OBLOB=$(printf '# landed plan\n' | git hash-object -w --stdin)
GIT_INDEX_FILE="$T/idx-om" git read-tree main
GIT_INDEX_FILE="$T/idx-om" git update-index --add --cacheinfo "100644,$OBLOB,docs/plan-om.md"
git update-ref refs/remotes/origin/main "$(git commit-tree "$(GIT_INDEX_FILE="$T/idx-om" git write-tree)" -p main -m 'the plan landed, on origin')"
cwbrief cwom 'Task: Build S1 of docs/plan-om.md'
check "$(CS "$T/wt-planner" cwom --file "$T/brief-cwom.md")" 1 "the doc on origin/main, local main behind it: refused"
has "$T/out" "is on origin/main, and local main is" "…saying so"
has "$T/out" "fast-forward local main" "…with the move that fixes it"
hasnt "$T/out" "seed --beside origin" "…never origin/HEAD named as a branch"
git update-ref refs/remotes/origin/main "$OLDOM2"
git worktree remove --force "$T/wt-planner" && git branch -q -D $CW $SC && git push -q origin --delete $SC
echo "seed: a redo carries unlanded code only where its brief's Base: line names that branch (park-wakes-redo S1)"
RO="$T/redo.git"; RR="$T/redo"; git init -q --bare "$RO"; mkdir -p "$RR/.claude" "$RR/docs" && git -C "$RR" init -q
echo '{"checkpoint": true, "main": "main"}' > "$RR/.claude/workflow.json"; echo '# On main' > "$RR/docs/on-main.md"
git -C "$RR" add -A && git -C "$RR" commit -qm init && git -C "$RR" remote add origin "$RO" && git -C "$RR" push -q origin main && git -C "$RR" fetch -q
RH=claude/$HN/$TODAY-held; git -C "$RR" worktree add -q "$T/redo-held" -b $RH main; echo '# The plan' > "$T/redo-held/docs/plan.md"
echo 'the abandoned build' > "$T/redo-held/build.txt"; git -C "$T/redo-held" add -A && git -C "$T/redo-held" commit -qm "the held build and its plan"
git -C "$RR" push -q origin $RH; git -C "$RR" branch claude/x/other main
# rbrief NAME LINE…: a brief of the usual fields and LINEs; its Task: says "from main", which decides nothing
rbrief() { local n=$1; shift; { printf 'Task: Redo the widget from main.\nTier: worker\nWhy: evidence\nStart here: a\nDone means: b\nNot this: c\n'; [ $# = 0 ] || printf '%s\n' "$@"; } > "$T/rb-$n.md"; }
RS() { (cd "$1" && shift && CLAUDE_CODE_SESSION_ID=$Q PICKUP_KEEL= P seed "$@" --no-start --no-blueprint); }
# rstate: what a refusal must leave as it was: every branch here and on origin, and the worktrees
rstate() { git -C "$RR" for-each-ref --format='%(refname) %(objectname)' refs/heads; git -C "$RO" for-each-ref --format='%(refname) %(objectname)'; git -C "$RR" worktree list --porcelain; }
rno() {  # rno LABEL WANT SEED-ARG…: refused dry and for real, saying WANT, with nothing left behind
  local label=$1 want=$2 was dry; shift 2; was=$(rstate)
  for dry in --dry-run ""; do
    check "$(RS "$RR" "$@" $dry)" 1 "$label${dry:+, dry}: refused"; has "$T/out" "$want" "…saying why"
    check "$(rstate)" "$was" "…no branch, no worktree"
  done; }
rbrief none; rbrief held "Base: $RH"; rbrief main 'Base: main'; rbrief other 'Base: claude/x/other'; rbrief nope 'Base: claude/x/nope'
rbrief words "Base: $RH because its code is meant"; rbrief empty 'Base:'; rbrief two "Base: $RH" 'Base: main'
rno "a redo beside a held branch, no Base: line" "x-redo is a redo and would carry 1 commit(s) of $RH that origin/main lacks, and its brief has no \`Base:\` line" x-redo --file "$T/rb-none.md" --beside $RH
has "$T/out" "Only where the redo builds on that code: the line \`Base: $RH\`" "…with the line that lets it"
rno "a second try at a redo, numbered" "is a redo and would carry" x-redo-2 --file "$T/rb-none.md" --beside $RH
rno "Base: main over a base that carries unlanded commits" "its brief says \`Base: main\`" x-redo --file "$T/rb-main.md" --beside $RH
has "$T/out" "\`pickup seed x-redo --file <brief> --repo " "…with the command that seeds from main"
has "$T/out" " --beside main --base-origin --no-start\`, this call's other flags kept, \`--start\` aside" "…from origin's main, never re-picked"
rno "Base: another branch than the one the commits come from" "its brief says \`Base: claude/x/other\`" x-redo --file "$T/rb-other.md" --beside $RH
rno "Base: an unknown branch" "\`Base: claude/x/nope\` names no branch here or on origin" x-redo --file "$T/rb-nope.md" --beside $RH
rno "…from main too" "\`Base: claude/x/nope\` names no branch" x-redo --file "$T/rb-nope.md"
rno "Base: a branch and more words" "takes one branch name alone" x-redo --file "$T/rb-words.md" --beside $RH
rno "an empty Base:" "names no branch" x-redo --file "$T/rb-empty.md" --beside $RH
rno "two Base: lines" "the brief has 2 \`Base:\` lines (\`$RH\`, \`main\`)" x-redo --file "$T/rb-two.md" --beside $RH
# read among the brief's own words: a quoted, indented or fenced line is an example, a list marker or marks are the field's
rbrief quoted "> Base: $RH"; rbrief indented "" "    Base: $RH"; rbrief fenced '```text' "Base: $RH" '```'; rbrief marks "- **Base:** \`$RH\`."
for q in quoted indented; do rno "a $q Base: line" "its brief has no \`Base:\` line" x-redo --file "$T/rb-$q.md" --beside $RH; done
check "$(cd "$RR" && unset PICKUP_KEEL && CLAUDE_CODE_SESSION_ID=$Q P seed x-redo --file "$T/rb-fenced.md" --beside $RH --no-start --dry-run)" 1 "a fenced Base: line: refused"
has "$T/out" "its brief has no \`Base:\` line" "…as no line of the brief's"
rno "…and with keel unread" "keel, which reads fences, does not load" x-redo --file "$T/rb-fenced.md" --beside $RH
check "$(RS "$RR" x-redo --file "$T/rb-marks.md" --beside $RH --dry-run)" 0 "the field as a list item in bold, its branch in backticks: read"
# the Course doc on the caller's branch alone picks the base: judged the same
rbrief course 'Steps: S1 of docs/plan.md'; rbrief courseok 'Steps: S1 of docs/plan.md' "Base: $RH"; was=$(rstate)
for dry in --dry-run ""; do
  check "$(RS "$T/redo-held" x-redo --file "$T/rb-course.md" $dry) $(grep -c "would carry 1 commit(s) of $RH" "$T/out")" "1 1" "a redo whose Course doc picks the caller's branch${dry:+, dry}: refused"
  check "$(rstate)" "$was" "…no branch, no worktree"
done
has "$T/out" "names it as \`git show origin/$RH:<doc>\`" "…with how a brief from main names that doc"
check "$(RS "$T/redo-held" x-redo --file "$T/rb-course.md" --beside main --base-origin)" 1 "…the printed command with the doc still on Steps:: refused"
has "$T/out" "a redo from main names it as \`git show origin/$RH:<doc>\`" "…saying the same"
hasnt "$T/out" "seed --beside" "…never the seed beside the held branch as the one way on"
check "$(RS "$RR" x-redo --file "$T/rb-courseok.md" --dry-run)" 1 "Base: that branch and the doc on Steps:, --beside left out: refused"
has "$T/out" "has the line \`Base: $RH\` and takes \`--beside $RH\`" "…with the flag it lacks"
git -C "$RR" branch claude/x/ahead $RH && git -C "$RR" push -q origin claude/x/ahead && git -C "$RR" update-ref refs/heads/claude/x/ahead "$(git -C "$RR" commit-tree "$RH^{tree}" -p $RH -m more)"
check "$(RS "$RR" x-redo --file "$T/rb-none.md" --beside claude/x/ahead --dry-run)" 1 "a held branch with commits origin lacks: refused"
has "$T/out" "\`git show origin/claude/x/ahead:<doc>\` (once that branch is pushed" "…saying origin has not its tip yet"
git -C "$RR" update-ref refs/heads/claude/x/ahead "$(GIT_COMMITTER_DATE=2099-01-01T00:00:00Z git -C "$RR" commit-tree "$RH^{tree}" -p main -m rewritten)"
check "$(RS "$RR" x-redo --file "$T/rb-course.md" --dry-run)" 1 "the doc on a branch whose origin copy was rewritten: refused"
has "$T/out" "names it as \`git show origin/claude/x/ahead:<doc>\`, never on" "…and origin's copy, which has it, named with no push asked"
git -C "$RR" branch claude/x/div main && git -C "$RR" push -q origin claude/x/div
git -C "$RR" update-ref refs/heads/claude/x/div "$(GIT_COMMITTER_DATE=2099-02-01T00:00:00Z git -C "$RR" commit-tree "$RH^{tree}" -m unrelated)"
check "$(RS "$RR" x-redo --file "$T/rb-course.md" --dry-run)" 1 "the doc on this machine's side of a diverged branch alone: refused"
has "$T/out" "\`git show origin/claude/x/div:<doc>\` (origin's copy lacks it" "…saying origin's copy has it not"
git -C "$RR" branch -q -D claude/x/div
was=$(rstate)
rbrief courseread "Start here: \`git show origin/$RH:docs/plan.md\`"
check "$(RS "$T/redo-held" x-redo --file "$T/rb-courseread.md" --beside main --base-origin --dry-run) $(grep -c 'on origin/main' "$T/out")" "0 1" "…worded so, the command seeds from main"
check "$(rstate)" "$was" "…no branch, no worktree"
check "$(RS "$T/redo-held" x-redo --file "$T/rb-courseok.md" --dry-run)" 0 "…its Base: line naming that branch: seeds"
# what passes: the branch named, main itself, and every seed that is no redo, whatever its Base: line and its prose
check "$(RS "$RR" x-redo --file "$T/rb-held.md" --beside $RH)" 0 "Base: the branch the commits come from: seeded"
check "$(git -C "$RR" rev-parse "claude/$HN/$TODAY-x-redo^")" "$(git -C "$RR" rev-parse $RH)" "…on its tip"
check "$(RS "$RR" m-redo --file "$T/rb-main.md" --dry-run) $(RS "$RR" m-redo --file "$T/rb-none.md")" "0 0" "a redo from main, with Base: main and with none: seeded"
check "$(git -C "$RR" rev-parse "claude/$HN/$TODAY-m-redo^")" "$(git -C "$RR" rev-parse main)" "…on main"
check "$(RS "$RR" n-redo --file "$T/rb-main.md" --beside main --base-origin --dry-run)" 0 "the command the refusal gives: seeds from origin's main"
rno "Base: a branch of unlanded code, --beside left out" "pass \`--beside $RH\` to build on it" n-redo --file "$T/rb-held.md"
check "$(RS "$RR" n-redo --file "$T/rb-other.md" --dry-run)" 0 "…a branch main holds already: seeded"
for t in plain bl-widget-redo-4821 x-redo-s2 undo-redone redo-x-r1a2b3 redo-x-fix; do check "$(RS "$RR" $t --file "$T/rb-two.md" --beside $RH --dry-run)" 0 "topic $t is no redo: seeded as before"; done
# ship-order S2: the redo's brief names what it replaces, whose place in the queue it takes
line() { git -C "$RR" show "claude/$HN/$TODAY-$1:docs/handoff/$TODAY-$1.md" 2>/dev/null | grep '^ *-* *\**Replaces:' | sed 's/ — copy this line into the head of the doc you write$//' | tr '\n' '|'; }
check "$(line x-redo)" "Replaces: $RH|" "a redo on its Base: branch: the brief says it replaces that one"
check "$(line m-redo)" "" "…and one nothing names a branch for says nothing"
check "$(git -C "$RR" show "claude/$HN/$TODAY-x-redo:docs/handoff/$TODAY-x-redo.md" | grep -cxF "Replaces: $RH — copy this line into the head of the doc you write")" "1" "…and the line asks for its copy in the doc, whose steps take their place from there"
check "$(RS "$RR" held-redo --file "$T/rb-none.md") $(line held-redo)" "0 Replaces: $RH|" "a redo from main: the branch its topic is named after"
has "$T/out" "replaces $RH: the redo takes its place in the queue" "…and the seed says so"
check "$(RS "$RR" held-redo-2 --file "$T/rb-none.md") $(line held-redo-2)" "0 Replaces: claude/$HN/$TODAY-held-redo|" "a second try: the try before it"
long=claude/x/2026-12-01-a-topic-that-runs-past-its-thirty-five-characters; git -C "$RR" branch $long main
check "$(RS "$RR" a-topic-that-runs-past-its-thirty-f-redo --file "$T/rb-none.md") $(line a-topic-that-runs-past-its-thirty-f-redo)" "0 Replaces: $long|" "a topic build-review cut at 35 characters"
rbrief said '- **Replaces:** `docs/plan-2026-12-01.md`'; rbrief prose 'Replaces: the old parser'
check "$(RS "$RR" held-redo-3 --file "$T/rb-said.md") $(line held-redo-3)" '0 - **Replaces:** `docs/plan-2026-12-01.md`|' "a brief that names one itself keeps its own word"
check "$(RS "$RR" held-redo-4 --file "$T/rb-prose.md") $(line held-redo-4)" "0 Replaces: claude/$HN/$TODAY-held-redo-3|Replaces: the old parser|" "…and a line that names no branch and no doc is no such word"
{ printf -- '---\nkind: brief\n---\n'; cat "$T/rb-none.md"; } > "$T/rb-front.md"
check "$(RS "$RR" held-redo-5 --file "$T/rb-front.md") $(line held-redo-5)$(git -C "$RR" show "claude/$HN/$TODAY-held-redo-5:docs/handoff/$TODAY-held-redo-5.md" | head -3 | tr '\n' '|')" "0 Replaces: claude/$HN/$TODAY-held-redo-4|---|kind: brief|---|" "a brief's frontmatter stays first"
check "$(RS "$RR" held-again --file "$T/rb-none.md") $(line held-again)" "0 " "a topic that is no redo: no line"
# the topic goes before the Base: branch, which may hold the redo's doc and no build of it
git -C "$RR" branch claude/x/2026-12-01-cap main; CD=claude/x/2026-12-02-cap-doc; git -C "$RR" branch $CD "$(git -C "$RR" commit-tree 'main^{tree}' -p main -m "the redo's doc")"
git -C "$RR" push -q origin $CD; rbrief capdoc "Base: $CD"
check "$(RS "$RR" cap-redo --file "$T/rb-capdoc.md" --beside $CD) $(line cap-redo)" "0 Replaces: claude/x/2026-12-01-cap|" "a redo on its doc's branch: the branch of its topic, never the doc's"
# three topics build-review would cut to one: a guess would move the wrong ship
cut=b-topic-that-runs-past-its-thirty-f; for t in irst ourth ifth; do git -C "$RR" branch "claude/x/2026-12-01-$cut$t" main; done
rbrief cut "Base: claude/x/2026-12-01-${cut}ourth"
check "$(RS "$RR" $cut-redo --file "$T/rb-cut.md" --dry-run)" 0 "a cut topic of three branches, one on the Base: line: seeds"
has "$T/out" "replaces claude/x/2026-12-01-${cut}ourth: the redo takes its place" "…in that one's place"
check "$(RS "$RR" $cut-redo --file "$T/rb-none.md") $(line $cut-redo)" "0 " "…and with nothing to tell them apart: no line"
has "$T/out" "no Replaces: line: 3 topics start with $cut" "…and the seed says so"
# the proof is origin's main as it is now
git clone -q "$RO" "$T/redo-peer" && echo x > "$T/redo-peer/x" && git -C "$T/redo-peer" add x && git -C "$T/redo-peer" commit -qm "main moves" && git -C "$T/redo-peer" push -q origin main
rno "Base: a branch neither here nor on origin, asked under --no-fetch" "names no branch here or on origin" s-redo --file "$T/rb-nope.md" --no-fetch
rno "--no-fetch over an origin/main origin has moved past" "run it again without --no-fetch" s-redo --file "$T/rb-none.md" --no-fetch
check "$(RS "$RR" s-redo --file "$T/rb-none.md" --dry-run)" 0 "…fetched, local main merely behind: seeded"
check "$(RS "$RR" s-redo --file "$T/rb-none.md" --dry-run --no-fetch)" 0 "…and with --no-fetch, now that this machine has it"
# the Base: branch is read from origin as main is: one this machine never fetched, and one its cached tip is behind on
git -C "$T/redo-peer" push -q origin HEAD:refs/heads/claude/x/late; git -C "$RR" fetch -q; git -C "$T/redo-peer" checkout -q -b late && echo z > "$T/redo-peer/z"
git -C "$T/redo-peer" add z && git -C "$T/redo-peer" commit -qm "more, on the branch" && git -C "$T/redo-peer" push -q origin HEAD:refs/heads/claude/x/late HEAD:refs/heads/claude/x/new
rbrief late 'Base: claude/x/late'; rbrief new 'Base: claude/x/new'
for b in late new; do rno "Base: a branch origin alone has unlanded code of ($b), --no-fetch" "run it again without --no-fetch" s-redo --file "$T/rb-$b.md" --no-fetch; done
mkdir "$T/rgit3" && printf '#!/bin/sh\ncase " $* " in *" fetch -q --prune origin "*) echo "fatal: timed out" >&2; exit 128;; esac\nexec "%s" "$@"\n' "$(command -v git)" > "$T/rgit3/git" && chmod +x "$T/rgit3/git"
for b in late new; do
  check "$(PATH="$T/rgit3:$PATH" RS "$RR" s-redo --file "$T/rb-$b.md" --dry-run) $(grep -c "names code that origin/main lacks.*pass \`--beside claude/x/$b\`" "$T/out")" "1 1" "…and with the seed's whole fetch failed ($b): read from origin, refused for its code"
done
# the branch a redo names and does base on: under --no-fetch too, never at a tip origin has moved past
git -C "$T/redo-peer" commit -q --allow-empty -m "one more" && git -C "$T/redo-peer" push -q origin HEAD:refs/heads/claude/x/late
rno "Base: and --beside a branch origin has moved past, --no-fetch" "does not read" s-redo --file "$T/rb-late.md" --beside claude/x/late --no-fetch
git -C "$RR" fetch -q "$RO" refs/heads/claude/x/late
rno "…its newer commit here, on no ref" "origin's claude/x/late has commits this redo's base" s-redo --file "$T/rb-late.md" --beside claude/x/late --no-fetch
check "$(RS "$RR" s-redo --file "$T/rb-late.md" --beside claude/x/late --dry-run) $(RS "$RR" s-redo --file "$T/rb-late.md" --beside claude/x/late --dry-run --no-fetch)" "0 0" "…fetched, then asked again without: seeded"
git -C "$RR" branch claude/x/gone $RH && git -C "$RR" push -q -u origin claude/x/gone && git -C "$RO" update-ref -d refs/heads/claude/x/gone; rbrief gone 'Base: claude/x/gone'
rno "Base: a branch gone from origin, its old copy here" "it is gone from origin (landed and deleted?), so take the line out" s-redo --file "$T/rb-gone.md"
hasnt "$T/out" "pass \`--beside" "…never the --beside that would be refused"
for nf in "" --no-fetch; do
  rno "…with that --beside${nf:+, $nf}" "claude/x/gone is gone from origin (landed and deleted?) — nothing to seed" s-redo --file "$T/rb-gone.md" --beside claude/x/gone $nf
  hasnt "$T/out" "no-fetch" "…no --no-fetch offered: a redo asks origin under it too"
done
rno "Base: a branch of unlanded code, --beside one main holds" "or take the line out to start from claude/x/other" s-redo --file "$T/rb-held.md" --beside claude/x/other
rbrief landed 'Base: claude/x/landed'; git -C "$RR" branch claude/x/landed origin/main; RL=$(git -C "$RR" rev-parse origin/main)
mkdir "$T/rgit2" && printf '#!/bin/sh\ncase " $* " in *" merge-base --is-ancestor '"$RL"' "*) echo "fatal: unreadable" >&2; exit 128;; esac\nexec "%s" "$@"\n' "$(command -v git)" > "$T/rgit2/git" && chmod +x "$T/rgit2/git"
check "$(PATH="$T/rgit2:$PATH" RS "$RR" s-redo --file "$T/rb-landed.md" --dry-run) $(grep -c 'does not read (fatal: unreadable)' "$T/out")" "1 1" "a Base: branch whose ancestry git cannot read: refused as unread, never as unlanded"
# a landed branch origin still has, rewritten there; this machine's copy is one main lacks: old, or new work, nothing tells
git -C "$RR" branch claude/x/lan $RH && git -C "$RO" update-ref refs/heads/claude/x/lan main; rbrief lan 'Base: claude/x/lan'
for nf in "" --no-fetch; do
  rno "Base: a branch origin's main holds, a diverged copy of it here${nf:+, $nf}" "its copies here and on origin have diverged, so take the line out" s-redo --file "$T/rb-lan.md" $nf
done
hasnt "$T/out" "pass \`--beside" "…never the --beside that would be refused"
# two branches have the doc, the one the brief names the older: the advice is the brief's own branch
git -C "$RR" branch claude/x/newer "$(GIT_COMMITTER_DATE='2030-01-01T00:00:00Z' git -C "$RR" commit-tree -p $RH -m newer "$RH^{tree}")"
rbrief two 'Steps: S1 of docs/plan.md' "Base: $RH"
rno "two branches with the doc, the older on the Base: line" "has the line \`Base: $RH\` and takes \`--beside $RH\`" s-redo --file "$T/rb-two.md"
has "$T/out" "or in a \`keel step\` command" "…every place that names a doc is said"
rno "…and with --beside the other" "to build on $RH, as the brief says: \`--beside $RH\`" s-redo --file "$T/rb-two.md" --beside claude/x/newer
hasnt "$T/out" "the line \`Base: claude/x/newer\`" "…never told to name the other"
# origin holds a ref whose name ends in main's: --no-fetch reads main's own
git -C "$RO" update-ref refs/a/refs/heads/main $RH
rno "a ref on origin whose name ends in refs/heads/main, --no-fetch" "that origin/main lacks" s-redo --file "$T/rb-none.md" --beside $RH --no-fetch
echo y > "$RR/y" && git -C "$RR" add y && git -C "$RR" commit -qm "local main alone"
rno "a local main ahead of origin" "would carry 1 commit(s) of local main that origin/main lacks" s-redo --file "$T/rb-none.md"
hasnt "$T/out" "Only where the redo builds" "…no Base: line lets it: main is where it starts"
has "$T/out" "local main's own commits must reach origin/main first" "…and says what a doc only they hold needs"
mkdir "$T/rgit" && printf '#!/bin/sh\ncase " $* " in *" merge-base --is-ancestor "*) echo "fatal: unreadable" >&2; exit 128;; esac\nexec "%s" "$@"\n' "$(command -v git)" > "$T/rgit/git" && chmod +x "$T/rgit/git"
was=$(rstate)
for dry in --dry-run ""; do
  check "$(PATH="$T/rgit:$PATH" RS "$RR" s-redo --file "$T/rb-none.md" $dry) $(grep -c 'does not read (fatal: unreadable)' "$T/out")" "1 1" "an ancestry git cannot read${dry:+, dry}: refused"
done
git -C "$RR" remote set-url origin "$T/nowhere.git"
check "$(RS "$RR" s-redo --file "$T/rb-held.md" --beside $RH --dry-run) $(grep -c "could not fetch $RH from origin" "$T/out") $(grep -c "no-fetch seeds" "$T/out")" "1 1 0" "a redo beside a branch origin does not answer for: refused, no --no-fetch offered"
for nf in "" --no-fetch; do for dry in --dry-run ""; do
  check "$(RS "$RR" s-redo --file "$T/rb-none.md" $nf $dry) $(grep -c 'main from origin (' "$T/out")" "1 1" "an origin that does not answer${nf:+, $nf}${dry:+, dry}: refused"
done; done
check "$(rstate)" "$was" "…no branch, no worktree"
git -C "$RR" remote remove origin
check "$(RS "$RR" s-redo --file "$T/rb-none.md" --dry-run)" 0 "a repo with no origin: its local main is main"
check "$(GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.prune GIT_CONFIG_VALUE_0=true RS "$RR" s-redo --file "$T/rb-none.md" --dry-run)" 0 "…with a global key about an origin too"
check "$(RS "$RR" s-redo --file "$T/rb-none.md" --beside $RH) $(grep -c "that local main lacks" "$T/out")" "1 1" "…and the held branch is refused"
hasnt "$T/out" "--base-origin" "…with no origin named in the command"
has "$T/out" "\`git show $RH:<doc>\`" "…nor in the doc's place"
git -C "$RR" worktree remove --force "$T/redo-held"
check "$(P seed export-raw --file "$SB" --no-fetch)" 1 "a topic ending in -raw (a /finish backup name): refused"
check "$(P seed kappa --file "$SB" --repo "$SIB" --no-fetch)" 1 "a repo not on the worktree workflow: refused"
has "$T/out" "sib is not on the worktree workflow" "…and says where it goes instead"
check "$(WEEKLY_RUN=sextant CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed chi --file "$SB" --no-fetch)" 1 "WEEKLY_RUN: a seed without --no-start is refused (S7 /finish review, F1)"
has "$T/out" "under WEEKLY_RUN=sextant a seed takes --no-start" "…and says why"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed phi --file "$SB" --no-start --no-fetch)" 0 "seed --no-start"
hasnt "$T/out" "start it: \`/pickup" "…no manual tab handoff in a workflow repo"
hasnt "$T/out" "vscode://" "…and opens nothing"
has "$T/out" "start it now, unattended: bash $B/dispatch 'claude/$HN/$TODAY-phi' --next --repo $R (Bash" "…and leads with dispatch (2026-10-04), --repo always: dispatch defaults to the launcher repo"
IS=$(cd "$T/buildbox" && pwd -P)
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed sigma --file "$SB" --repo "$T/buildbox" --no-fetch)" 0 "seed in another repo"
has "$T/out" "seeded claude/$HN/$TODAY-sigma in buildbox" "…is made there"
check "$(git -C "$IS" log --format=%s main..claude/$HN/$TODAY-sigma)" "Seed: sigma" "…on that repo's main"
has "$T/out" "dispatch refused it (exit 2), so the tab or window instead" "…first tries dispatch in the target repo"
has "$T/out" "not opened (PICKUP_NO_START) in $IS: claude --name 'buildbox: sigma'" "…then uses the existing window fallback on refusal"
hasnt "$T/out" "start it: \`/pickup" "…no manual handoff based on a missing contract field"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed tau --file "$SB" --repo "$T/buildbox" --start --no-fetch)" 0 "--start: \"start it\""
has "$T/out" "not opened (PICKUP_NO_START) in $IS: claude --name 'buildbox: tau'" "…a Terminal window in that repo"
# the old names, aliases for a week (S1 of docs/wharf-rename-2026-10-16.md; S8 drops them)
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_LAUNCH=1 P seed rho --file "$SB" --repo "$T/buildbox" --launch --no-fetch)" 0 "alias --launch, under the old PICKUP_NO_LAUNCH"
has "$T/out" "not opened (PICKUP_NO_START) in $IS: claude --name 'buildbox: rho'" "…starts as --start does, and the old env still opens nothing"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed omicron --file "$SB" --no-launch --no-fetch)" 0 "alias --no-launch"
has "$T/out" "start it now, unattended: bash $B/dispatch 'claude/$HN/$TODAY-omicron' --next" "…prints the dispatch line as --no-start does"
hasnt "$T/out" "vscode://" "…and opens nothing"
check "$(CLAUDE_CODE_SESSION_ID=$Q CLAUDE_CODE_ENTRYPOINT=sdk-cli P open sigma --repo "$T/buildbox" --fresh --dry-run --no-fetch)" 1 "from the phone, another repo's seed still stops"
has "$T/out" "it is buildbox's: open that repo's window" "…rather than adopting another repo's worktree here"
# from VS Code with a `code` CLI: that repo's pre-filled tab — and none to be had is no Terminal (review 2026-10-14)
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_VSCODE_CLI="$T/code2" CODE2_STATUS="$T/status" CODE2_LOG="$T/code2.log" PICKUP_NO_START=1 P seed phi --file "$SB" --repo "$T/buildbox" --no-fetch)" 0 "seed in another repo from VS Code"
has "$T/out" "→ foreign-vscode" "…its window's tab is the plan"
has "$T/out" "nothing started: type" "…no window of that repo shows up: nothing starts"
hasnt "$T/out" "claude --name" "…no Terminal window without --start"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_VSCODE_CLI="$T/code2" CODE2_STATUS="$T/status" CODE2_LOG="$T/code2.log" PICKUP_NO_START=1 P seed chi --file "$SB" --repo "$T/buildbox" --start --no-fetch)" 0 "…with --start"
has "$T/out" "buildbox: claude --name" "…the Terminal window \"start it\" asks for"
git clone -q "$O" "$T/off" && git -C "$T/off" remote set-url origin "$T/nowhere.git"
check "$(CLAUDE_CODE_SESSION_ID=$Q P seed upsilon --file "$SB" --repo "$T/off" --no-start --no-fetch)" 0 "origin unreachable: seeded anyway"
has "$T/out" "⚠ not pushed — on this machine only until: git -C" "…with the push line (R5)"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seeds --mine --open --no-fetch)" 0 "seeds --mine --open, /finish's second chance (D2 c)"
has "$T/out" "seed omega · $SN in demo" "…lists this session's seeds"
has "$T/out" "seed phi · " "…every one"
has "$T/out" "prompt=%2Fpickup%20%27claude%2F$HN%2F$TODAY-phi%27%20--fresh" "…and opens a tab for each"
check "$(P seeds --mine --no-fetch)" 0 "seeds --mine from a session that seeded nothing"
has "$T/out" "no seed waiting from this session" "…says so"

echo "backup branches are no seeds (seeds-skip-backups): a copy of a seed's tip passes the seed test, its name does not"
for sfx in -raw -prerebase -pre-reset -local-pre-reset -local-pre-reset-2 -stale-8ed35c6; do git -C "$R" branch "$SN$sfx" "$SN"; done
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seeds --mine --open --no-fetch)" 0 "seeds --mine --open with a backup of omega beside it"
has "$T/out" "seed omega · $SN in demo" "…the real seed is still listed"
hasnt "$T/out" "$SN-" "…no backup of it is, whatever its suffix"
hasnt "$T/out" "$SN-prerebase" "…not the -prerebase one"
check "$(CLAUDE_CODE_SESSION_ID=$Q P seeds --mine --no-fetch)" 0 "seeds --mine, no --open"
hasnt "$T/out" "$SN-" "…lists no backup either"
# a backup is told by its name alone: once GitHub deletes a landed seed's branch and sync prunes it, its copy stands with
# no base beside it, and listed it would start a second build (logbook #3014); a seed may not take such a topic instead
TP=claude/$HN/$TODAY-tetra-prerebase
git -C "$R" branch "$TP" "$SN"
check "$(CLAUDE_CODE_SESSION_ID=$Q P seeds --mine --no-fetch)" 0 "seeds --mine with tetra-prerebase and no tetra branch"
hasnt "$T/out" "$TP" "…tetra-prerebase is skipped with no tetra branch left: a backup whose base was pruned"
hasnt "$T/out" "$SN-prerebase" "…as omega-prerebase, beside omega, is"
check "$(CLAUDE_CODE_SESSION_ID=$Q P seed foo-prerebase --file "$SB" --repo "$R" --no-start --no-fetch)" 1 \
  "pickup seed foo-prerebase is refused"
has "$T/out" "a seed topic may not end as a backup branch's name does" "…saying its seed would be skipped, never started"
check "$(git -C "$R" branch --list "claude/$HN/$TODAY-foo-prerebase" | wc -l | tr -d ' ')" 0 "…and no branch is made"
git -C "$R" branch -D -q "$TP"
for sfx in -raw -prerebase -pre-reset -local-pre-reset -local-pre-reset-2 -stale-8ed35c6; do git -C "$R" branch -D -q "$SN$sfx"; done

echo "a walk asks \`code -n\` once per folder (seeds-skip-backups): a folder that showed no window is not tried again"
# two seeds of this session in buildbox, where no window is open: the first row runs \`code -n\` and waits
# PICKUP_VSCODE_WAIT for a window the stand-in never opens; the second says so at once
for t in nwa nwb; do
  check "$(CLAUDE_CODE_SESSION_ID=$Q P seed $t --file "$SB" --repo "$T/buildbox" --no-start --no-fetch)" 0 "seed $t in buildbox, not started"
done
: > "$T/nw.log"
# the walk runs over buildbox (--repo): without a fetch, this checkout's list holds no branch seeded there
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_VSCODE_CLI="$T/code2" CODE2_STATUS="$T/status" CODE2_LOG="$T/nw.log" PICKUP_NO_START=1 P seeds --mine --open --repo "$T/buildbox" --no-fetch)" 0 \
  "seeds --mine --open with a \`code\` CLI that opens no window"
has "$T/out" "seed nwb · " "…both buildbox seeds are rows"
has "$T/out" "showed no window earlier in this run: not tried again" "…a later row on the same folder is not tried again"
check "$(grep '^-n ' "$T/nw.log" | sort | uniq -d | wc -l | tr -d ' ')" 0 "…and no folder was given \`code -n\` twice, so none waited twice"
for t in nwa nwb; do
  git -C "$T/buildbox" branch -D -q "claude/$HN/$TODAY-$t" 2>/dev/null; git -C "$T/buildbox" push -q origin --delete "claude/$HN/$TODAY-$t" 2>/dev/null
done

echo "seeds started elsewhere — a WIP: PR, nothing committed (docs/record/branch-reaping-2026-10-04.md E3)"
cp "$PICKUP_PRS" "$T/prs.saved"
python3 - "$PICKUP_PRS" "claude/$HN/$TODAY-phi" <<'PY'
import json, sys
p, ref = sys.argv[1:3]
prs = json.load(open(p))
prs.append({"number": 9, "state": "open", "draft": True, "title": "WIP: phi", "html_url": "https://example.test/pull/9",
            "updated_at": "2026-10-04T06:00:00Z", "head": {"ref": ref},
            "body": "Agent work in progress on **buildbox**, session `9f9f9f9f`."})
json.dump(prs, open(p, "w"))
PY
check "$(P list --no-fetch)" 0 "list with phi's WIP PR from the build Mac"
has "$T/out" "seed — started on buildbox (PR #9), nothing committed; brief docs/handoff/$TODAY-phi.md" "…phi reads started on buildbox, not 'not started'"
has "$T/out" "seed — not started; brief docs/handoff/$TODAY-omega.md" "…omega, with no PR, still reads not started"
check "$(CLAUDE_CODE_SESSION_ID=$Q P seeds --mine --no-fetch)" 0 "seeds --mine"
has "$T/out" "seed omega · $SN in demo" "…lists the seed nobody ran"
hasnt "$T/out" "seed phi · " "…but not the one the build Mac ran: /finish opens no second tab for it"
check "$(P archive phi --confirmed --no-fetch)" 1 "archive of the seed the build Mac started: refused"
has "$T/out" "a seed a session has started (started on buildbox (PR #9)" "…naming where it runs"
python3 - "$PICKUP_PRS" <<'PY'
import json, sys
prs = json.load(open(sys.argv[1]))
for p in prs:
    if p["number"] == 9:
        p["title"], p["draft"] = "phi: the work", False
json.dump(prs, open(sys.argv[1], "w"))
PY
check "$(P archive phi --confirmed --no-fetch)" 1 "archive of a seed whose PR the build Mac readied (no longer WIP:): refused"
has "$T/out" "PR #9 is open — a session has it" "…an open PR is enough"
cp "$T/prs.saved" "$PICKUP_PRS"
SQ=$(python3 - "$WHOOKS" "$R" "$SN" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import branches
repo, sn = sys.argv[2:4]
base = branches.out(repo, "merge-base", "main", sn)
tree = branches.out(repo, "rev-parse", f"{sn}^{{tree}}")
after = branches.out(repo, "commit-tree", tree, "-p", sn, "-m", "work")  # a commit after the seed, no ref
print(branches.seed_only(repo, base, sn), branches.seed_only(repo, base, after))
PY
)
check "$SQ" "True False" "branches.seed_only: omega is a seed, and is not once a commit follows (one definition, R7)"
echo "a seed nobody wants has an exit: the owner's archive takes an unstarted one (followup-handoff review, applied 2026-10-11)"
stip=$(git rev-parse $SN)
check "$(P archive omega --no-fetch)" 1 "archive of a seed without --confirmed: refused"
check "$(P archive omega --confirmed --no-fetch)" 0 "archive --confirmed of the unstarted seed: done"
has "$T/out" "archived $SN — Unstarted seed, dropped by Sam" "…with a seed's reason, not 'probably launched'"
git show-ref -q --verify refs/heads/$SN; check $? 1 "…the branch is gone from the list"
check "$(git rev-parse refs/archive/$SN)" "$stip" "…kept under refs/archive at its tip"
git ls-remote --exit-code -q origin "refs/heads/$SN" >/dev/null; check $? 2 "…and its GitHub copy went"
grep -q " refs/archive/$SN Unstarted seed, dropped by Sam$" "$(git rev-parse --path-format=absolute --git-common-dir)/claude/archived"; check $? 0 "…the reason in the record"

echo "seed with a blueprint — the handoff as a one-block ship beside its brief (wharf-on-orca S5, B9)"
SBP="$T/brief-bp.md"; BPN=claude/$HN/$TODAY-bluep
printf '# bluep — handoff from demo: tests, %s\nTask: a one-block ship\nTier: Opus 5.5 high\nWhy: evidence\nStart here: a\nDone means: b\nNot this: c\n' "$TODAY" > "$SBP"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed bluep --file "$SBP" --no-fetch)" 0 "a complete brief seeds"
has "$T/out" "and its one-step blueprint docs/blueprints/$TODAY-bluep.md" "…and says it wrote the blueprint"
check "$(git diff --name-only main $BPN | tr '\n' ' ')" "docs/blueprints/$TODAY-bluep.md docs/handoff/$TODAY-bluep.md " "…the brief and the blueprint, in the one commit"
check "$(git log --format=%s main..$BPN)" "Seed: bluep" "…still one Seed: commit"
git show $BPN:docs/blueprints/$TODAY-bluep.md | grep -q '^    provider: claude-code$'; check "$?" "0" "…whose block is claude-code"
check "$(git show $BPN:docs/blueprints/$TODAY-bluep.md | grep -Ec '^(steps|blocks):')" "1" "…one step list"
git show $BPN:docs/blueprints/$TODAY-bluep.md | grep -q '^steps:$'; check "$?" "0" "…written with steps, never the legacy key"
SQ=$(python3 - "$WHOOKS" "$R" "$BPN" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import branches
repo, sn = sys.argv[2:4]
base = branches.out(repo, "merge-base", "main", sn)
print(branches.seed_only(repo, base, sn))
PY
)
check "$SQ" "True" "branches.seed_only: a seed with its blueprint is still a seed (the reaper's definition)"
check "$(P show bluep --no-fetch)" 0 "show"
has "$T/out" "seed — not started; brief docs/handoff/$TODAY-bluep.md" "…marks it a seed, not started, its brief the handoff (pickup's seed test knows the blueprint beside it)"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed bluep2 --file "$SBP" --no-fetch --no-blueprint)" 0 "--no-blueprint seeds"
check "$(git diff --name-only main claude/$HN/$TODAY-bluep2)" "docs/handoff/$TODAY-bluep2.md" "…the brief alone"
has "$T/out" "seeded claude/$HN/$TODAY-bluep2" "…said as a seed"
hasnt "$T/out" "blueprint" "…and nothing about a blueprint"
CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed bluep3 --file "$SBP" --no-fetch --dry-run >/dev/null
has "$T/out" "and docs/blueprints/$TODAY-bluep3.md" "--dry-run names the blueprint it would commit"
CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed yes --file "$SBP" --no-fetch --dry-run >/dev/null
has "$T/out" "and docs/blueprints/$TODAY-yes.md" "a topic YAML reads as a bool (yes) still gets its blueprint: the scalars are quoted"
# a blueprint of that name already on main is a ship's own: never overwritten by a one-block one
mkdir -p "$R/docs/blueprints"; echo "a ship" > "$R/docs/blueprints/$TODAY-bluep4.md"; git -C "$R" add docs/blueprints; git -C "$R" commit -qm "a ship's blueprint of that name"
check "$(CLAUDE_CODE_SESSION_ID=$Q PICKUP_NO_START=1 P seed bluep4 --file "$SBP" --no-fetch)" 0 "a blueprint of the same name on main: the seed still goes"
check "$(git diff --name-only main claude/$HN/$TODAY-bluep4)" "docs/handoff/$TODAY-bluep4.md" "…the brief alone, the ship's blueprint untouched"
has "$T/out" "docs/blueprints/$TODAY-bluep4.md is already on main" "…and says why"

echo "move: the conversation goes with its branch (teleport design E2, E3)"
# mu: a worktree here with a file never committed, worked on by the session running the move.
# Its transcript holds one finished turn and the current one (the /move itself, its tool call
# dangling), a subagent, a tool result and a scratchpad. the build Mac is the ssh-peer stand-in.
export PICKUP_SCRATCH_ROOT="$T/scratch"
BM=claude/laptop/2026-10-03-mu; WM="$R/.claude/worktrees/mu"; MS=f0f0f0f0-0000-4000-8000-00000000000f
git worktree add -q "$WM" -b $BM main && commit "$WM" m.txt f0f0f0f0 "start mu" && git -C "$WM" push -q -u origin $BM
echo half > "$WM/wip.txt"
PM="$HOME/.claude/projects/$(slug "$WM")/$MS.jsonl"; mkdir -p "$(dirname "$PM")"
python3 - "$PM" $MS "$WM" $BM "$HOME" <<'PY'
import json, sys
f, sid, cwd, branch, home = sys.argv[1:6]
rec = lambda r: json.dumps(r, separators=(",", ":"))
base = {"cwd": cwd, "sessionId": sid, "gitBranch": branch, "entrypoint": "claude-vscode", "isSidechain": False}
lines = [
  {**base, "type": "user", "promptId": "p1", "uuid": "u1", "parentUuid": None, "timestamp": "2026-10-03T08:00:00.000Z",
   "origin": {"kind": "human"}, "message": {"role": "user", "content": "build mu"}},
  {**base, "type": "assistant", "uuid": "a1", "parentUuid": "u1", "timestamp": "2026-10-03T08:01:00.000Z", "effort": "high",
   "message": {"model": "claude-opus-5-5", "role": "assistant", "content": [{"type": "text", "text": "Built mu; notes in " + home + "/projects/demo/.claude/worktrees/mu/m.txt"}]}},
  {"type": "ai-title", "aiTitle": "Mu build", "sessionId": sid},
  {**base, "type": "user", "promptId": "p2", "uuid": "u2", "parentUuid": "a1", "timestamp": "2026-10-03T09:00:00.000Z",
   "origin": {"kind": "human"}, "message": {"role": "user", "content": "/move --to-home"}},
  {**base, "type": "assistant", "uuid": "a2", "parentUuid": "u2", "timestamp": "2026-10-03T09:00:05.000Z", "effort": "high",
   "message": {"model": "claude-opus-5-5", "role": "assistant", "content": [{"type": "tool_use", "id": "toolu_DANGLING", "name": "Bash", "input": {}}]}}]
open(f, "w").write("\n".join(rec(r) for r in lines) + "\n")
PY
mkdir -p "${PM%.jsonl}/subagents" "${PM%.jsonl}/tool-results"
echo "{\"type\":\"assistant\",\"sessionId\":\"$MS\",\"timestamp\":\"2026-10-03T08:00:30.000Z\"}" > "${PM%.jsonl}/subagents/agent-m.jsonl"
echo "a tool's long output" > "${PM%.jsonl}/tool-results/out.txt"
PAD="$PICKUP_SCRATCH_ROOT/$(slug "$WM")/$MS/scratchpad"; mkdir -p "$PAD" && echo "draft" > "$PAD/note.txt"
echo "TOKEN=y" > "$IH/projects/demo/.env"
MV() { CLAUDE_CODE_SESSION_ID=$MS PICKUP_SSH="$T/ssh-peer" PICKUP_NO_START=1 P move "$@" --repo "$WM" --no-fetch; }
check "$(MV --to buildbox)" "3" "a subagent wrote seconds ago: refused"
has "$T/out" "still running (agent-m.jsonl" "…naming it"
check "$(git -C "$WM" status --porcelain | wc -l | tr -d ' ')" "1" "…and nothing was committed"
touch -t 202601010000 "${PM%.jsonl}/subagents/agent-m.jsonl"
# The Bash call running the move writes its own tasks/<id>.output — its stdout and stderr
# (2026-10-04, seen with lsof). That file is the caller, not a background task.
TK="$PICKUP_SCRATCH_ROOT/$(slug "$WM")/$MS/tasks"; mkdir -p "$TK" && echo "running" > "$TK/bgtask.output"
check "$(MV --to buildbox --dry-run)" "3" "a background task wrote seconds ago: refused"
has "$T/out" "still running (bgtask.output" "…naming it"
touch -t 202601010000 "$TK/bgtask.output"
MVOWN() { MV --to buildbox --dry-run; echo $?; }  # MV with P's redirect to $T/out undone: the caller's own file is the output
P() { python3 "$B/pickup" "$@"; }
MVOWN > "$TK/own.output" 2>&1; check "$(tail -1 "$TK/own.output")" "0" "the only fresh file is the caller's own output: passes the gate"
has "$TK/own.output" "would commit 1 file(s)" "…and the move goes on"
rm -f "$TK/own.output"
sleep 30 > "$TK/bg-live.output" & BGP=$!
MVOWN > "$TK/own.output" 2>&1; check "$(tail -1 "$TK/own.output")" "3" "…but a live background task beside it still refuses"
has "$TK/own.output" "still running (bg-live.output" "…naming the task, not the caller"
kill $BGP; wait $BGP 2>/dev/null; rm -f "$TK/bg-live.output" "$TK/own.output"
( MVOWN 2>&1 | cat ) > "$TK/own.output" 2>&1
has "$TK/own.output" "would commit 1 file(s)" "…also when the call pipes it (a shell above holds the file)"
rm -f "$TK/own.output"
P() { python3 "$B/pickup" "$@" > "$T/out" 2>&1; echo $?; }
check "$(MV --to laptop)" "3" "--to this machine's own name: refused"
# A confidential scope's branch moves only to a host the registry allows (cr-s2-redo S5, R7). Judged before any
# write or ssh: MVC's ssh stand-in leaves a line for each call it gets, and mv_clean reads what a move would leave.
printf '#!/bin/sh\necho call >> "%s"\nexit 255\n' "$T/ssh-calls" > "$T/ssh-noted"; chmod +x "$T/ssh-noted"
MVC() { reg=$1; shift; CLAUDE_REPOS_JSON="$T/mv-$reg.json" CLAUDE_CODE_SESSION_ID=$MS PICKUP_SSH="$T/ssh-noted" PICKUP_NO_START=1 P move "$@" --repo "$WM" --no-fetch; }
mv_state() { git -C "$WM" rev-parse HEAD; git --git-dir="$O" rev-parse $BM; git -C "$WM" status --porcelain; ls "$(git -C "$WM" rev-parse --absolute-git-dir)/claude" 2>/dev/null | grep teleported; cat "$T/ssh-calls" 2>/dev/null; }
mv_clean() { check "$(mv_state)" "$MV0" "…nothing committed, pushed or marked, and no ssh ($1)"; }
mv_reg() { printf '{"repos": {"demo": %s}, "scopes": {"all": {"repos": ["*"], "berths": %s}, "qz-sealed": {"repos": ["%s"], "confidential": true%s}}}\n' "$2" "$3" "$4" "$5" > "$T/mv-$1.json"; }
FLEET='["laptop", "buildbox", "otherbox"]'
mv_reg listed '{}' "$FLEET" demo ', "berths": ["Laptop", "BuildBox"]'
mv_reg here '{}' "$FLEET" demo ', "berths": ["laptop"]'
mv_reg away '{}' "$FLEET" demo ', "berths": ["buildbox"]'
mv_reg empty '{}' "$FLEET" demo ', "berths": []'
mv_reg nolist '{}' "$FLEET" demo ''
mv_reg abs '{}' "$FLEET" "$HOME/projects/demo" ', "berths": ["laptop", "buildbox"]'
mv_reg absent '{}' "$FLEET" "$HOME/projects/demo" ', "berths": ["laptop"]'
ln -s "$R" "$T/demo-link"; mv_reg linked '{}' "$FLEET" "$T/demo-link" ', "berths": ["laptop"]'
printf '{"scopes": {"qz-sealed": {"repos": ["demo"], "confidential": true}}}\n' > "$T/mv-alone.json"
mv_reg hosts '{"hosts": ["laptop"]}' "$FLEET" demo ', "berths": ["laptop", "buildbox"]'
mv_reg open '{}' '["laptop"]' other-node ', "berths": ["laptop"]'
printf '{"repos": {"demo"' > "$T/mv-torn.json"
printf '{"scopes": {"qz-sealed": {"repos": "demo", "confidential": true}}}\n' > "$T/mv-norepos.json"
MV0="$(mv_state)"
check "$(MVC here --to buildbox)" "3" "confidential: --to a host off the scope's list: refused"
has "$T/out" "buildbox is not a host of confidential scope qz-sealed for demo (allowed: laptop)" "…naming the host and the list"
mv_clean "off the list"
check "$(MVC here --to home)" "3" "…by its role name too: refused"
check "$(MVC here --to buildbox --prepare)" "3" "…and prepared: refused"
mv_clean "--prepare"
check "$(MVC hosts --to buildbox)" "3" "…and a host the repo's own list leaves out: refused"
check "$(MVC empty --to buildbox)" "3" "…and with an empty list: refused"
check "$(MVC nolist --to buildbox)" "3" "a scope with no list, to any other host: refused"
check "$(MVC alone --to buildbox)" "3" "…with no umbrella scope beside it either"
has "$T/out" "the scope names no hosts; allowed: laptop" "…saying it has none"
check "$(MVC absent --to buildbox)" "3" "a scope listing the repo by its absolute path: its list, not the umbrella's"
check "$(MVC linked --to buildbox)" "3" "…and by a link to it: refused"
mv_clean "no list"
check "$(MVC listed --to cloud)" "3" "confidential: --to cloud: refused"
has "$T/out" "never moves to the cloud" "…and says so"
mv_clean "the cloud"
check "$(MVC away mu --from buildbox)" "3" "confidential: --from onto this host, off the list: refused"
has "$T/out" "laptop is not a host of confidential scope qz-sealed for demo (allowed: buildbox)" "…judging the host that would hold it"
check "$(MVC away mu --from cloud)" "3" "…and --from cloud onto it: refused"
mv_clean "--from"
check "$(MVC torn --to buildbox)" "3" "a torn registry: refused"
has "$T/out" "cannot be read" "…and says why"
check "$(MVC norepos --to buildbox)" "3" "a confidential scope whose repos is no list: refused as torn"
mv_clean "torn"
# the scope lists the repo by a linked checkout's key, which the policy's key (demo) does not match
ln -s "$R" "$(dirname "$R")/qz-link"
mv_reg keyaway '{}, "qz-link": {}' "$FLEET" qz-link ', "berths": ["buildbox"]'
mv_reg keyhere '{}, "qz-link": {}' "$FLEET" qz-link ', "berths": ["laptop"]'
mv_reg keynone '{}, "qz-link": {}' "$FLEET" qz-link ''
check "$(MVC keyaway mu --from buildbox)" "3" "a linked key: --from onto this host, off the scope's list: refused"
check "$(CLAUDE_REPOS_JSON="$T/mv-keyaway.json" MV --to buildbox --dry-run)" "0" "…and --to its listed host passes"
check "$(MVC keyhere --to buildbox)" "3" "…and --to a host only the umbrella lists: refused"
check "$(MVC keynone --to buildbox)" "3" "…and with no list, to any other host: refused"
mv_reg keyhosts '{}, "qz-link": {"hosts": ["laptop"]}' "$FLEET" qz-link ', "berths": ["laptop", "buildbox"]'
mv_reg keyonly '{}, "qz-link": {"hosts": ["laptop", "buildbox"]}' "$FLEET" qz-link ''
check "$(MVC keyhosts --to buildbox)" "3" "…and to a host the linked key's own hosts leave out: refused"
check "$(CLAUDE_REPOS_JSON="$T/mv-keyonly.json" MV --to buildbox --dry-run)" "0" "…and with no scope list, to one those hosts name: passes"
# each key the checkout goes by is asked: the open key's hosts never stand in for a confidential scope's missing list
mv_reg keywide "{\"hosts\": $FLEET}, \"qz-link\": {}" "$FLEET" qz-link ''
printf '{"repos": {"demo": {"hosts": %s}, "qz-link": {}}, "scopes": {"qz-sealed": {"repos": ["qz-link"], "confidential": true}}}\n' "$FLEET" > "$T/mv-keybare.json"
printf '{"repos": {"qz-link": {}}, "scopes": {"all": {"repos": ["*"], "berths": %s}, "team": {"repos": ["qz-link"], "berths": ["laptop"]}, "qz-sealed": {"repos": ["qz-link"], "confidential": true, "berths": ["laptop", "buildbox"]}}}\n' "$FLEET" > "$T/mv-keyteam.json"
check "$(MVC keywide --to buildbox)" "3" "…and to a host only the checkout's own open key names: refused"
check "$(MVC keybare --to buildbox)" "3" "…with no umbrella scope beside it either"
check "$(MVC keyteam --to buildbox)" "3" "…and to a host an open scope of the linked key leaves out: refused"
mv_clean "a linked key"
rm "$(dirname "$R")/qz-link"
for reg in listed abs open; do
  check "$(CLAUDE_REPOS_JSON="$T/mv-$reg.json" MV --to buildbox --dry-run)" "0" "--to buildbox passes ($reg)"
done
check "$(MV --to buildbox --dry-run)" "0" "--dry-run"
has "$T/out" "would commit 1 file(s) and push $BM" "…names the commit and push"
check "$(MV --to home)" "0" "move --to home (buildbox)"
has "$T/out" "cut before its current turn (2026-10-03T08:59:59.999Z), claude-opus-5-5 / high" "the cut is before the /move turn, the model read"
check "$(git -C "$WM" status --porcelain)" "" "what was uncommitted is committed"
check "$(git --git-dir="$O" rev-parse $BM)" "$(git -C "$WM" rev-parse HEAD)" "origin has the tip"
IW2="$IH/projects/demo/.claude/worktrees/mu"
check "$(git -C "$IW2" rev-parse HEAD 2>/dev/null)" "$(git -C "$WM" rev-parse HEAD)" "the worktree on buildbox is at the tip"
check "$(readlink "$IW2/.env")" "$IH/projects/demo/.env" "…with its .env linked"
check "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["model"],d["effortLevel"],d["modelSettings"]["claude-opus-5-5"]["effortLevel"])' "$IW2/.claude/settings.local.json")" \
  "claude-opus-5-5 high high" "…and the model and effort pinned in settings.local.json"
F2=$(ls "$IH/.claude/projects/$(slug "$IW2")"/*.jsonl | head -1); N2=$(basename "$F2" .jsonl)
has "$T/out" "→ moved to buildbox as $N2" "the closing line names the new id"
has "$F2" "\"type\":\"forked-from\"" "the fork says what it inherited"
has "$F2" "\"cutoff\":\"2026-10-03T08:01:00.000Z\"" "…cut at the last record before the /move turn"
hasnt "$F2" "/move --to-home" "the /move prompt stays behind"
hasnt "$F2" "toolu_DANGLING" "…and so does its dangling tool call"
hasnt "$F2" "$HOME/" "no path under this machine's home is left"
has "$F2" "\"cwd\":\"$IW2\"" "its cwd is buildbox's worktree"
check "$(tail -1 "$F2")" "{\"type\":\"relocated\",\"sessionId\":\"$N2\",\"relocatedCwd\":\"$IW2\"}" "it ends relocated to that worktree"
has "$IH/.claude/projects/$(slug "$IW2")/$N2/subagents/agent-m.jsonl" "\"sessionId\":\"$N2\"" "a subagent's records carry the fork's id"
check "$(cat "$IH/.claude/projects/$(slug "$IW2")/$N2/tool-results/out.txt")" "a tool's long output" "tool results are carried"
check "$(cat "$PICKUP_SCRATCH_ROOT/$(slug "$IW2")/$N2/scratchpad/note.txt")" "draft" "the scratchpad is carried"
has "$T/out" "not opened (PICKUP_NO_START): vscode://anthropic.claude-code/open?session=$N2" "the VS Code link opens the fork"
has "$T/out" "Moved%20from%20$HM%20with%20%2Fmove" "…its first message says where it came from"
has "$T/out" "on buildbox: cd $IW2 && claude --resume $N2 --model claude-opus-5-5 --effort high" "without the proof, the Terminal line"
GM="$(git -C "$WM" rev-parse --absolute-git-dir)/claude/teleported.json"
check "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["to"],d["session"],d["from_session"],d["pending"])' "$GM")" \
  "buildbox $N2 $MS False" "the marker here names where it went"
check "$(grep -c . "$PM")" "5" "the source transcript is untouched"
check "$(MV --to buildbox)" "3" "a second move of the same branch: refused"
has "$T/out" "has already gone: ⇢ moved to buildbox" "…naming where"
check "$(PICKUP_SSH="$T/ssh-peer" P move --check "$N2" --no-fetch)" "1" "--check before a reply there"
echo "{\"type\":\"assistant\",\"sessionId\":\"$N2\",\"effort\":\"medium\",\"timestamp\":\"2026-10-03T10:00:00.000Z\",\"message\":{\"model\":\"claude-opus-5-5\",\"content\":[]}}" >> "$F2"
check "$(PICKUP_SSH="$T/ssh-peer" P move --check "$N2" --no-fetch)" "3" "--check: the effort differs (R2)"
has "$T/out" "source claude-opus-5-5 / high, here claude-opus-5-5 / medium" "…names both"

echo "move --from: the return leg"
echo more > "$IW2/later.txt"
echo "{\"pid\":$$,\"sessionId\":\"$N2\",\"cwd\":\"$IW2\",\"entrypoint\":\"sdk-cli\",\"status\":\"busy\",\"statusUpdatedAt\":$(( $(date +%s) * 1000 )),\"name\":\"demo-mu\"}" > "$IH/.claude/sessions/$$.json"
check "$(MV mu --from buildbox)" "3" "the session there is mid-turn: refused"
has "$T/out" "is mid-turn on $BM" "…and says so"
sedi 's/"status":"busy"/"status":"idle"/' "$IH/.claude/sessions/$$.json"
check "$(CLAUDE_REPOS_JSON="$T/mv-nolist.json" MV mu --from buildbox)" "0" "move --from buildbox (a confidential scope with no list keeps this host)"
IM2="$(git -C "$IW2" rev-parse --absolute-git-dir)/claude/teleported.json"
check "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["to"])' "$IM2")" "$HM" "buildbox's worktree is marked, moved here"
check "$(git -C "$IW2" status --porcelain)" "" "what it left is committed there"
check "$(git -C "$WM" log -1 --format=%s)" "wip: moved to $HM" "…pushed, and fast-forwarded here"
check "$([ -f "$GM" ] && echo marked || echo cleared)" "cleared" "this worktree's marker is cleared"
F3=$(ls -t "$HOME/.claude/projects/$(slug "$WM")"/*.jsonl | head -1); N3=$(basename "$F3" .jsonl)
check "$(tail -1 "$F3" | grep -c "\"relocatedCwd\":\"$WM\"")" "1" "it arrives in this worktree, where its pin is read"
has "$F3" "\"from\":{\"sessionId\":\"$N2\",\"host\":\"buildbox\"}" "the fork here names buildbox's session"
hasnt "$F3" "$IH/" "no buildbox path is left in it"
check "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["effortLevel"])' "$WM/.claude/settings.local.json")" "medium" "the pin is buildbox's last model and effort"
has "$T/out" "ssh buildbox-ssh $RCH --end ${N2:0:8}" "the end line for the session there, never run (D4)"
has "$T/out" "→ moved from buildbox as $N3" "…and the closing line"
rm -f "$IH/.claude/sessions/$$.json"

echo "move --prepare, --cancel, and the gates on the other side"
check "$(CLAUDE_CODE_SESSION_ID=$MS PICKUP_SSH="$T/ssh-down" P move --to buildbox --repo "$WM" --no-fetch)" "0" "buildbox down: prepared instead"
has "$T/out" "preparing the move instead" "…and says so"
has "$T/out" "→ on this machine, once buildbox answers: /move --to-buildbox" "…with the line for later"
check "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["pending"])' "$GM")" "True" "the marker is pending"
check "$(CLAUDE_REPOS_JSON="$T/mv-torn.json" MV --cancel)" "0" "--cancel, never judged: a torn registry too"
check "$([ -f "$GM" ] && echo marked || echo cleared)" "cleared" "…drops the pending marker"
check "$(MV mu --from buildbox)" "3" "a second --from of a branch that already left buildbox: refused"
has "$T/out" "has already left buildbox" "…naming it"
echo dirt > "$IW2/x.txt"
check "$(MV --to buildbox)" "3" "a dirty worktree for the branch on buildbox: refused"
has "$T/out" "uncommitted file(s) (x.txt" "…naming the file"
check "$([ -f "$GM" ] && echo marked || echo none)" "none" "…before anything here is marked"
rm "$IW2/x.txt"

echo "move: a second round trip (review 2026-10-03, repros A and B)"
check "$(CLAUDE_REPOS_JSON="$T/mv-listed.json" MV --to buildbox)" "0" "back to buildbox (confidential, listed), where the last return leg left its marker"
check "$([ -f "$IM2" ] && echo marked || echo cleared)" "cleared" "…that marker is cleared, so the session there can write"
has "$T/out" "the marker of its last trip back cleared" "…and the move says so"
N4=$(sed -n 's/.*→ moved to buildbox as \([0-9a-f-]*\).*/\1/p' "$T/out")
echo late > "$IW2/late.txt" && git -C "$IW2" add late.txt && git -C "$IW2" commit -qm "late, not pushed"
LATE=$(git -C "$IW2" rev-parse HEAD)
echo "{\"pid\":$$,\"sessionId\":\"$N4\",\"cwd\":\"$IW2\",\"entrypoint\":\"claude-vscode\",\"status\":\"idle\",\"statusUpdatedAt\":$(( $(date +%s) * 1000 )),\"name\":\"demo-mu-2\"}" > "$IH/.claude/sessions/$$.json"
check "$(MV mu --from buildbox)" "0" "back again: a clean worktree there with a commit not pushed"
check "$(git --git-dir="$O" rev-parse $BM)" "$LATE" "…the commit is pushed before the marker stays"
check "$(git -C "$WM" rev-parse HEAD)" "$LATE" "…and it is here"
F5=$(ls -t "$HOME/.claude/projects/$(slug "$WM")"/*.jsonl | head -1)
has "$F5" "\"from\":{\"sessionId\":\"$N4\",\"host\":\"buildbox\"}" "the conversation carried is the live one there, not the last committer's"
has "$T/out" "close session ${N4:0:8} \"demo-mu-2\" on buildbox" "…and the end line names it"
rm -f "$IH/.claude/sessions/$$.json"
check "$(P move --to buildbox --repo "$SIB" --no-fetch)" "3" "a repo off the workflow: refused (E4 review a)"
has "$T/out" "not on the worktree workflow" "…and says why"

echo "move: the cloud (teleport design E6)"
echo cloudy > "$WM/c.txt"
check "$(MV --to cloud)" "0" "move --to cloud"
check "$(git -C "$WM" status --porcelain)" "" "what was uncommitted is committed"
check "$(git --git-dir="$O" rev-parse $BM)" "$(git -C "$WM" rev-parse HEAD)" "…and pushed"
check "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["to"],d["session"],d["from_session"])' "$GM")" \
  "cloud None $MS" "the marker says the cloud, with no session id yet"
N7=$(sed -n 's/.*claude --resume \([0-9a-f-]*\) .*/\1/p' "$T/out")
has "$T/out" "not opened (PICKUP_NO_START) in $WM: claude --resume $N7 --model claude-opus-5-5 --effort high --name 'demo: mu' /teleport" \
  "a Terminal window continues a fork with /teleport first, model and effort as flags"
F7="$HOME/.claude/projects/$(slug "$WM")/$N7.jsonl"
has "$F7" "\"type\":\"forked-from\"" "the fork is made here and says what it inherited"
hasnt "$F7" "toolu_DANGLING" "…cut before the /move turn, its dangling tool call left behind"
check "$(tail -1 "$F7")" "{\"type\":\"relocated\",\"sessionId\":\"$N7\",\"relocatedCwd\":\"$WM\"}" "…relocated into the worktree, never the root on main"
has "$T/out" "if /teleport there only offers to pull: cd $WM && claude --cloud 'Continue the work on branch $BM" "…with the fallback beside it"
check "$(MV --to cloud)" "3" "a second move to the cloud: refused"
check "$(MV --cancel)" "0" "--cancel takes a cloud marker back"
check "$([ -f "$GM" ] && echo marked || echo cleared)" "cleared" "…and the worktree takes writes again"
check "$(MV --to cloud)" "0" "to the cloud again, nothing left to commit"
# The cloud session pushes to the branch and signs its commit with its link (design E6 (c)).
CS=session_01AbCdEfGh1234567890; git clone -q "$O" "$T/cloud" && git -C "$T/cloud" checkout -q $BM
(cd "$T/cloud" && echo up > cloud.txt && git add cloud.txt && git commit -qm "Cloud work

https://claude.ai/code/$CS" && git push -q origin $BM) && git -C "$R" fetch -q origin
CLOUD_TIP=$(git -C "$T/cloud" rev-parse HEAD)
check "$(MV --cancel)" "3" "--cancel once the cloud has pushed: refused"
has "$T/out" "has pushed to $BM since the move" "…it arrived, so writing here would diverge"
# A checkpoint commit quoting a prompt that holds the link is no cloud session's own (review 2026-10-03).
commit "$WA" q.txt aaaaaaaa "/move --from-cloud https://claude.ai/code/$CS"
check "$(MV alpha --from cloud)" "3" "a branch no cloud session pushed to: refused, a quoted link does not count"
has "$T/out" "no commit on $BA carries a claude.ai/code/session_" "…and says so"
check "$(MV session_01NoSuchSession000 --from cloud)" "3" "an id no branch carries: refused"
check "$(MV "https://claude.ai/code/$CS" --from cloud --dry-run)" "0" "a claude.ai/code link finds its branch"
has "$T/out" "$BM → move from the cloud: $CS" "…and its session"
check "$(MV $CS --from cloud --dry-run)" "0" "so does a bare id, past the commit on alpha that quotes it"
has "$T/out" "$BM → move from the cloud: $CS" "…to the branch the cloud pushed to"
has "$T/out" "would catch up the worktree here and run: claude -p --teleport $CS" "…headless first"
check "$(CLAUDE_REPOS_JSON="$T/mv-here.json" MV mu --from cloud)" "0" "move --from cloud, by topic, no copy written (confidential, this host listed)"
check "$(git -C "$WM" rev-parse HEAD)" "$CLOUD_TIP" "the worktree here has the cloud's commit"
check "$([ -f "$GM" ] && echo marked || echo cleared)" "cleared" "…and its cloud marker is cleared"
has "$T/out" "not opened (PICKUP_NO_START) in $WM: claude --teleport $CS --name 'demo: mu'" "no copy: claude --teleport in a Terminal window"
# A stub claude for the headless leg: it writes the local copy (the cloud's turn on Fable, then the
# "ready" turn on this machine's default) and prints the -p JSON naming it.
cat > "$T/claude-stub" <<'STUB'
#!/usr/bin/env python3
import json, os, re, sys, uuid
from pathlib import Path
assert sys.argv[1:4] == ["-p", "--teleport", "session_01AbCdEfGh1234567890"], sys.argv
sid, cwd = str(uuid.uuid4()), os.getcwd()
d = Path(os.environ["HOME"], ".claude", "projects", re.sub(r"[^A-Za-z0-9]", "-", cwd)); d.mkdir(parents=True, exist_ok=True)
rec = lambda **r: json.dumps({"sessionId": sid, "cwd": cwd, **r})
(d / f"{sid}.jsonl").write_text("\n".join([
  rec(type="user", promptId="c1", timestamp="2026-10-03T11:00:00.000Z", message={"role": "user", "content": "cloud work"}),
  rec(type="assistant", timestamp="2026-10-03T11:01:00.000Z", effort="high", message={"model": "claude-fable-5-1", "content": []}),
  rec(type="user", promptId="c2", timestamp="2026-10-03T12:00:00.000Z", message={"role": "user", "content": "Say ready, nothing else."}),
  rec(type="assistant", timestamp="2026-10-03T12:00:02.000Z", effort="medium", message={"model": "claude-opus-5-5", "content": []})]) + "\n")
print(json.dumps({"type": "result", "session_id": sid, "result": "ready"}))
STUB
chmod +x "$T/claude-stub"
check "$(PICKUP_CLAUDE="$T/claude-stub" MV mu --from cloud)" "0" "move --from cloud, the headless copy written"
N6=$(sed -n 's/.*→ moved from the cloud as \([0-9a-f-]*\).*/\1/p' "$T/out")
check "$([ -n "$N6" ] && [ -f "$HOME/.claude/projects/$(slug "$WM")/$N6.jsonl" ] && echo here)" "here" "the copy is in this worktree's slug"
check "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(d["model"],d["effortLevel"])' "$WM/.claude/settings.local.json")" \
  "claude-fable-5-1 high" "the pin is the cloud's last model, not the ready turn's"
has "$T/out" "not opened (PICKUP_NO_START): vscode://anthropic.claude-code/open?session=$N6" "the copy opens in VS Code"
has "$T/out" "Moved%20from%20the%20cloud%20with%20%2Fmove" "…its first message says where it came from"
has "$T/out" "archive it there once this one runs" "the cloud session is the owner's to archive (D4)"
echo "status per session — code rules only (bin/session_status.py; docs/record/jev-sessions-bench-2026-10-02.md D2, D5, D6)"
BT=claude/laptop/2026-09-26-theta
git worktree add -q "$T/th" -b $BT main && commit "$T/th" t.txt tttttttt "theta" && git worktree remove "$T/th"
ST="$HOME/.claude/projects/$(slug "$R")"
# one session file per status: <id8> <cwd> <kind> <last reply> — kind: text, pending (a tool call
# with no result), answered (a pending call, then the owner's next prompt and a plain reply), apierror
python3 - "$ST" "$BT" "$R" "$HOME/projects" <<'PY'
import json, sys
d, branch, repo, root = sys.argv[1:5]
rec = lambda r: json.dumps(r, separators=(",", ":"))
def asst(sid, cwd, content, n, **extra):
    return rec({"parentUuid": None, "isSidechain": False, "message": {"model": extra.pop("model", "claude-opus-5-5"), "id": "msg_%d" % n,
                "type": "message", "role": "assistant", "content": content}, "type": "assistant", "uuid": "a%d" % n,
                "timestamp": "2026-09-26T06:0%d:00.000Z" % n, "cwd": cwd, "sessionId": sid, "gitBranch": branch, **extra})
def human(sid, cwd, text, n):
    return rec({"parentUuid": None, "isSidechain": False, "type": "user", "message": {"role": "user", "content": text},
                "uuid": "u%d" % n, "timestamp": "2026-09-26T06:0%d:00.000Z" % n, "entrypoint": "claude-vscode", "cwd": cwd,
                "sessionId": sid, "gitBranch": branch, "origin": {"kind": "human"}})
text = lambda t: [{"type": "text", "text": t}]
tool = [{"type": "text", "text": "Deploying."}, {"type": "tool_use", "id": "toolu_01PEND", "name": "Bash", "input": {"command": "deploy"}}]
CASES = [
    ("d0000001", repo, "text", "Shipped.\n\nSAM, IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING."),
    ("d0000002", repo, "text", "One open item above.\n\nSAM, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT."),
    ("d0000003", repo, "text", "Two options in D1.\n\nSAM, THIS SESSION IS WAITING FOR YOU — pick A or B in D1."),
    ("d0000004", repo, "pending", ""),
    ("d0000005", repo, "apierror", "Failed to authenticate: OAuth session expired and could not be refreshed"),
    ("d0000006", repo, "text", "Answer under D1 here: https://github.com/o/r/edit/claude/x/docs/a.md"),
    ("d0000007", repo, "text", "The build is green.\n\nShall I deploy it?"),
    ("d0000008", repo, "text", "The draft is in docs/x.md; paste it into the form when it suits."),
    ("d0000009", repo, "text", "The report is written to docs/report.md."),
    ("d0000010", repo, "answered", "Noted, the report stands."),
    ("d0000011", repo, "text", "SAM, IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING."),  # live and busy
    ("d0000012", root, "text", "SAM, IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING."),  # began at ~/projects
    ("d0000013", root, "text", "Still filling the sheet."),  # began at ~/projects, and busy
    ("d0000014", repo, "text", "SAM, IT'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'T FORGOTTEN ANYTHING."),  # idle, a task writing
    ("d0000015", repo, "text", "The deploy is ready."),  # live, waiting for input
    ("d0000016", repo, "unanswered", "SAM, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT."),
    ("d0000017", repo, "moved", "SAM, THIS SESSION IS WAITING FOR YOU — pick A or B in D1."),
    ("d0000018", repo, "text", "Reviewers started.\n\nSAM, THIS SESSION IS WAITING FOR SOMETHING — the two reviewers."),
]
for id8, cwd, kind, reply in CASES:
    sid = id8 + "-0000-4000-8000-000000000000"
    lines = [human(sid, cwd, "work on theta", 1)]
    if kind in ("pending", "answered"):
        lines.append(asst(sid, cwd, tool, 2))
    if kind == "answered":
        lines += [human(sid, cwd, "stop, never mind", 3), asst(sid, cwd, text(reply), 4)]
    elif kind == "unanswered":  # the owner asked after the reply; nothing answered it
        lines += [asst(sid, cwd, text(reply), 3), human(sid, cwd, "/todo handoff the rest", 6)]
    elif kind == "moved":  # its last reply is on another branch: theta shows no status for it
        lines.append(rec({**json.loads(asst(sid, cwd, text(reply), 3)), "gitBranch": "claude/laptop/2026-09-26-iota"}))
    elif kind == "apierror":
        lines.append(asst(sid, cwd, text(reply), 2, model="<synthetic>", isApiErrorMessage=True, error="authentication_failed"))
    elif kind == "text":
        lines.append(asst(sid, cwd, [{"type": "thinking", "thinking": "hm"}], 2))
        lines.append(asst(sid, cwd, text(reply), 3))
    lines.append(asst(sid, cwd, [{"type": "thinking", "thinking": "a thinking-only record is not the reply"}], 5))
    open("%s/%s.jsonl" % (d, sid), "w").write("\n".join(lines) + "\n")
PY
start=$(TZ=UTC LC_ALL=C ps -o lstart= -p $$ | xargs)
echo "{\"pid\":$$,\"sessionId\":\"d0000011-0000-4000-8000-000000000000\",\"cwd\":\"$R\",\"procStart\":\"$start\",\"status\":\"busy\"}" > "$HOME/.claude/sessions/$$.json"
# live entries for the rest, one file each (the registry is one file per process): d0000011 also
# idle in a second process, on both sides of the busy one in glob order — the busy one still wins
reg() { echo "{\"pid\":$$,\"sessionId\":\"$1-0000-4000-8000-000000000000\",\"cwd\":\"$R\",\"procStart\":\"$start\",\"status\":\"$2\"}" > "$HOME/.claude/sessions/$3.json"; }
reg d0000011 idle 0-before; reg d0000011 idle zz-after
reg d0000013 busy d13; reg d0000014 idle d14; reg d0000015 waiting d15
export PICKUP_SCRATCH_ROOT="${PICKUP_SCRATCH_ROOT:-$T/scratch}"
mkdir -p "$PICKUP_SCRATCH_ROOT/x/d0000014-0000-4000-8000-000000000000/tasks" && echo "filling" > "$PICKUP_SCRATCH_ROOT/x/d0000014-0000-4000-8000-000000000000/tasks/fill.output"
check "$(P list --no-fetch --json)" 0 "list --json"
python3 -c '
import json, sys
for repo in json.load(open(sys.argv[1]))["repos"]:
    for b in repo["branches"]:
        for v in b["sessions"]:
            if v["id"].startswith("d00000"):
                print(v["id"][:8], v["status"], "(%s)" % v["status_rule"] if v["status_rule"] else "")' "$T/out" > "$T/status"
has "$T/status" "d0000001 done (closing line)" "/finish's fixed line: done"
has "$T/status" "d0000002 done — read the note (closing line)" "…with the note: done — read the note (D6)"
has "$T/status" "d0000003 $WAITON (closing line)" "the WAITING line (orchestration A1): waiting on the owner"
has "$T/status" "d0000004 $WAITON (pending tool call)" "a tool call with no result: waiting on the owner"
has "$T/status" "d0000005 blocked (api error)" "Claude Code's API-error stand-in: blocked"
has "$T/status" "d0000006 $WAITON (memo link)" "a memo edit link: waiting on the owner"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import session_status as s; print(s.code_rule("Both in the doc.\n\n[course](http://127.0.0.1:5123/tok/) | [github](https://github.com/o/r/blob/b/a.md) — [a.md](/x/a.md#L1)")[1])' "$WBIN")" "memo link" "a hand-over line with a form (memo line): waiting on the owner"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import session_status as s; print(s.code_rule("Both in the doc.\n\n[form](http://127.0.0.1:5123/tok/) | [github](https://github.com/o/r/blob/b/a.md) — [a.md](/x/a.md#L1)")[1])' "$WBIN")" "memo link" "…and a tail from before 2026-10-17, its link labelled form"
has "$T/status" "d0000007 $WAITON (question)" "a last line ending in ?: waiting on the owner"
has "$T/status" "d0000008 $WAITON (ask-words)" "ask-words in the tail, the keyword rule: waiting on the owner"
has "$T/status" "d0000009 unsure" "no rule fires: unsure, never a guess at done"
has "$T/status" "d0000010 unsure" "a call left open before the owner's next prompt is not pending"
has "$T/status" "d0000011 running (live: busy)" "busy in the registry: running, before any text rule (D5)"
has "$T/status" "d0000012 guarded — open it" "a session begun at the ~/projects root: guarded, its text unread (D3)"
has "$T/status" "d0000013 running (live: busy)" "busy and guarded: running — it reads no text"
has "$T/status" "d0000014 running (live: task)" "idle, but a background task wrote seconds ago: running, not its closing line"
has "$T/status" "d0000015 $WAITON (live: waiting)" "the registry waits for input: waiting on the owner"
has "$T/status" "d0000016 unsure" "a prompt after the last reply, never answered: unsure, not the older done"
has "$T/status" "d0000017 None" "a session whose last reply is on another branch: no status on this one"
has "$T/status" "d0000018 waiting on its own work (closing line)" "WAITING FOR SOMETHING: its own status, never running (D5's busy word)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import session_status as s; print(*s.code_rule("Built.\n\n" + s.common.HANDOVER_LINE), sep=" / ")' "$WBIN")" "handed to its launch / closing line" \
  "  the hand-over line: its own status, which helm raises instead of retrying (yolo-launch review D1-B)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import session_status as s; print(*s.code_rule("Answered above.\n\n" + s.common.IDLE_PREFIX + "the answer is above"), sep=" / ")' "$WBIN")" "done / closing line" \
  "  WAITING FOR NOTHING: done — answered, nothing owed, nothing running (2026-10-29)"
check "$(wc -l < "$T/status" | xargs)" "18" "…one status per session, none missing"
check "$(P show theta --no-fetch)" 0 "show theta"
has "$T/out" "live now (busy) → running (live: busy)" "the session line ends in its status"
has "$T/out" "→ done — read the note (closing line)" "…for a closed one too"
rm -f "$HOME/.claude/sessions/$$.json" "$HOME/.claude/sessions/"{0-before,zz-after,d13,d14,d15}.json
check "$(cd "$(python3 -c "import sys; sys.path.insert(0, '$CORE'); import common; print(common.tool('usage-report').parent.parent)")/bench/sessions" && python3 test_collect.py > "$T/guard" 2>&1; echo $?)" 0 "the guard's pinned cases (bench/sessions/test_collect.py)"

echo "brief — a handoff brief onto an existing branch, by plumbing (Lookout and Hail design, S4)"
# its own repo and a scratch bare origin, so no case above can bear on it and nothing reaches GitHub
BO="$T/brief-origin.git"; git init -q --bare "$BO"
BR="$HOME/projects/briefdemo"; mkdir -p "$BR/.claude" && git -C "$BR" init -q . && BR=$(cd "$BR" && pwd -P)
echo '{"checkpoint": true, "main": "main"}' > "$BR/.claude/workflow.json"
printf '.claude/worktrees/\n' > "$BR/.gitignore"
git -C "$BR" add -A && git -C "$BR" commit -qm init && git -C "$BR" remote add origin "$BO" && git -C "$BR" push -q origin main
BP() { python3 "$B/pickup" brief "$@" --repo "$BR" > "$T/out" 2>&1; echo $?; }
BTXT=$'# lookout — the next step\nTask: answer the check-in\nWhy: a worker is done'
BTODAY=$(date +%F)
# a brief as dispatch's --next wants it: the file, nothing committed after it, a local branch
brief_ok() {   # BRANCH
  local f; f=$(git -C "$BR" ls-tree -r --name-only "refs/heads/$1" -- docs/handoff | grep -E "^docs/handoff/[0-9]{4}-[0-9]{2}-[0-9]{2}-${1##*-}\.md$" | sort | tail -1)
  [ -n "$f" ] || { echo "no brief"; return; }
  echo "$(git -C "$BR" diff --name-only "$(git -C "$BR" log -1 --format=%H "refs/heads/$1" -- "$f")" "refs/heads/$1" -- . ':!docs/handoff' | wc -l | tr -d ' ') after, $f"
}

# 1: pushed, local, no worktree
BB1=claude/laptop/2026-10-20-bone
git -C "$BR" worktree add -q "$T/bw1" -b $BB1 main && commit "$T/bw1" one.txt 11111111 "work on bone" && git -C "$T/bw1" push -q -u origin $BB1
git -C "$BR" worktree remove "$T/bw1"
check "$(BP $BB1 --text "$BTXT" --no-fetch)" 0 "brief onto a branch with no worktree"
has "$T/out" "briefed $BB1 in briefdemo — docs/handoff/$BTODAY-bone.md, 3 lines; pushed" "…commits and pushes"
check "$(git -C "$BR" show "refs/heads/$BB1:docs/handoff/$BTODAY-bone.md")" "$BTXT" "…the brief is the text, whole"
check "$(git -C "$BR" log -1 --format=%s refs/heads/$BB1)" "Brief: the next step of bone (pickup brief)" "…a Brief: commit, never a Seed: one"
check "$(git -C "$BR" log -1 --format=%B refs/heads/$BB1 | grep -c '^> answer the check-in')" 1 "…quoting the Task: sentence"
check "$(git -C "$BR" rev-parse refs/heads/$BB1)" "$(git -C "$BO" rev-parse refs/heads/$BB1)" "…and origin has the same tip"
check "$(git -C "$BR" log --format=%s refs/heads/$BB1 | wc -l | tr -d ' ')" 3 "…one commit on top of the work (init, work, brief)"
check "$(brief_ok $BB1)" "0 after, docs/handoff/$BTODAY-bone.md" "dispatch's checks: a local branch, the brief last, nothing after it"
check "$(BP $BB1 --text "$BTXT" --no-fetch)" 1 "the same brief again: refused, nothing to add"
has "$T/out" "already on $BB1 as written" "…says so"

# 2: --dry-run writes nothing
BB2=claude/laptop/2026-10-20-btwo
git -C "$BR" worktree add -q "$T/bw2" -b $BB2 main && commit "$T/bw2" two.txt 22222222 "work on btwo" && git -C "$T/bw2" push -q -u origin $BB2
git -C "$BR" worktree remove "$T/bw2"
tip=$(git -C "$BR" rev-parse refs/heads/$BB2)
check "$(BP $BB2 --text "$BTXT" --dry-run --no-fetch)" 0 "brief --dry-run"
has "$T/out" "would brief $BB2 in $BR: commit docs/handoff/$BTODAY-btwo.md (3 lines)" "…says what it would write"
check "$(git -C "$BR" rev-parse refs/heads/$BB2)" "$tip" "…and moved nothing"

# 3: a dirty worktree
BB3=claude/laptop/2026-10-20-bthree; W3="$BR/.claude/worktrees/bthree"
git -C "$BR" worktree add -q "$W3" -b $BB3 main && commit "$W3" three.txt 33333333 "work on bthree" && git -C "$W3" push -q -u origin $BB3
echo half > "$W3/wip.txt"; tip=$(git -C "$BR" rev-parse refs/heads/$BB3)
check "$(BP $BB3 --text "$BTXT" --no-fetch)" 1 "a worktree with an uncommitted file: refused"
has "$T/out" "with uncommitted changes (wip.txt)" "…naming the file"
check "$(git -C "$BR" rev-parse refs/heads/$BB3)" "$tip" "…and the branch did not move"
rm -f "$W3/wip.txt"

# 4: a worktree held by another session, then the same lock marked handed over, then idle for 2 h
GD3=$(git -C "$W3" rev-parse --absolute-git-dir); mkdir -p "$GD3/claude"
python3 -c 'import json,sys,time; json.dump({"session": "99999999-0000-4000-8000-000000000009", "branch": sys.argv[2], "seen": time.time()}, open(sys.argv[1], "w"))' "$GD3/claude/owner.json" $BB3
check "$(CLAUDE_CODE_SESSION_ID=$Q BP $BB3 --text "$BTXT" --no-fetch)" 1 "a worktree another session holds (owner.json, seen now): refused"
has "$T/out" "is held by session 99999999" "…naming the session"
check "$(git -C "$BR" rev-parse refs/heads/$BB3)" "$tip" "…and the branch did not move"
python3 -c 'import json,sys; o=json.load(open(sys.argv[1])); o["handover"]=True; json.dump(o, open(sys.argv[1], "w"))' "$GD3/claude/owner.json"
check "$(CLAUDE_CODE_SESSION_ID=$Q BP $BB3 --text "$BTXT" --no-fetch)" 0 "…the same lock marked handed over holds nobody out"
check "$(git -C "$W3" status --porcelain | wc -l | tr -d ' ')" 0 "…and the worktree moved with the ref: clean, as dispatch needs"
check "$(cat "$W3/docs/handoff/$BTODAY-bthree.md")" "$BTXT" "…with the brief on disk in it"
check "$(brief_ok $BB3)" "0 after, docs/handoff/$BTODAY-bthree.md" "dispatch's checks pass on a worktree-held branch too"
BB3B=claude/laptop/2026-10-20-bthreeb; W3B="$BR/.claude/worktrees/bthreeb"
git -C "$BR" worktree add -q "$W3B" -b $BB3B main && commit "$W3B" threeb.txt 33333334 "work on bthreeb" && git -C "$W3B" push -q -u origin $BB3B
GD3B=$(git -C "$W3B" rev-parse --absolute-git-dir); mkdir -p "$GD3B/claude"
python3 -c 'import json,sys,time; json.dump({"session": "99999999-0000-4000-8000-000000000009", "branch": sys.argv[2], "seen": time.time() - 3 * 3600}, open(sys.argv[1], "w"))' "$GD3B/claude/owner.json" $BB3B
check "$(CLAUDE_CODE_SESSION_ID=$Q BP $BB3B --text "$BTXT" --no-fetch)" 0 "a lock idle 2 h has gone: the brief goes in"

# 5: origin moved on — the local branch is fast-forwarded first
BB5=claude/laptop/2026-10-20-bfive
git -C "$BR" worktree add -q "$T/bw5" -b $BB5 main && commit "$T/bw5" five.txt 55555555 "work on bfive" && git -C "$T/bw5" push -q -u origin $BB5
git -C "$BR" worktree remove "$T/bw5"
git clone -q "$BO" "$T/brief-peer" && git -C "$T/brief-peer" checkout -q $BB5 && commit "$T/brief-peer" five-more.txt 55555556 "the peer's work on bfive" && git -C "$T/brief-peer" push -q origin $BB5
moved=$(git -C "$T/brief-peer" rev-parse HEAD)
check "$(BP $BB5 --text "$BTXT")" 0 "origin moved on: the brief is made on its tip"
has "$T/out" "fast-forwarded from origin" "…says it fast-forwarded"
check "$(git -C "$BR" rev-parse refs/heads/$BB5~1)" "$moved" "…the brief's parent is origin's commit"
check "$(git -C "$BR" ls-tree --name-only refs/heads/$BB5 | grep -c five-more.txt)" 1 "…so the peer's file is in it"
check "$(git -C "$BR" rev-parse refs/heads/$BB5)" "$(git -C "$BO" rev-parse refs/heads/$BB5)" "…and origin has the brief"

# 6: diverged — local and origin each have a commit the other lacks
BB6=claude/laptop/2026-10-20-bsix
git -C "$BR" worktree add -q "$T/bw6" -b $BB6 main && commit "$T/bw6" six.txt 66666666 "work on bsix" && git -C "$T/bw6" push -q -u origin $BB6
commit "$T/bw6" six-local.txt 66666667 "local only"; git -C "$BR" worktree remove "$T/bw6"
git -C "$T/brief-peer" fetch -q origin && git -C "$T/brief-peer" checkout -q -B $BB6 origin/$BB6 && commit "$T/brief-peer" six-peer.txt 66666668 "origin only" && git -C "$T/brief-peer" push -q origin $BB6
tip=$(git -C "$BR" rev-parse refs/heads/$BB6)
check "$(BP $BB6 --text "$BTXT")" 1 "a branch diverged from origin: refused"
has "$T/out" "has diverged from origin/$BB6" "…says so"
check "$(git -C "$BR" rev-parse refs/heads/$BB6)" "$tip" "…and the branch did not move"

# 7: only on origin; no branch anywhere; names, caps, stdin
BB7=claude/laptop/2026-10-20-bseven
git -C "$T/brief-peer" checkout -q -b $BB7 origin/main && commit "$T/brief-peer" seven.txt 77777777 "work on bseven" && git -C "$T/brief-peer" push -q origin $BB7
check "$(BP $BB7 --text "$BTXT")" 0 "a branch only on origin: made local at its tip, with the brief"
check "$(brief_ok $BB7)" "0 after, docs/handoff/$BTODAY-bseven.md" "…and dispatch's checks pass"
check "$(BP claude/laptop/2026-10-20-nowhere --text "$BTXT")" 1 "no such branch: refused"
check "$(BP main --text "$BTXT")" 1 "a name outside claude/*: refused"
check "$(BP $BB1 --text "$(for i in $(seq 1 61); do echo "line $i"; done)" --no-fetch)" 1 "a brief over 60 lines: refused"
check "$(BP $BB1 --text "" --no-fetch)" 1 "an empty brief: refused"
check "$(printf 'Task: from stdin, `kept` and $HOME\n' | python3 "$B/pickup" brief $BB2 --text - --repo "$BR" --no-fetch > "$T/out" 2>&1; echo $?)" 0 "--text -: the brief from stdin"
check "$(git -C "$BR" show "refs/heads/$BB2:docs/handoff/$BTODAY-btwo.md")" 'Task: from stdin, `kept` and $HOME' "…backticks and \$ untouched"

# 8: the review's cases (S4's /finish, 2026-10-21) — each refusal leaves the branch where it was
BB8=claude/laptop/2026-10-20-beight; W8="$BR/.claude/worktrees/beight"
git -C "$BR" worktree add -q "$W8" -b $BB8 main && commit "$W8" eight.txt 88888888 "work on beight" && git -C "$W8" push -q -u origin $BB8
echo edited >> "$W8/eight.txt"; tip=$(git -C "$BR" rev-parse refs/heads/$BB8)
check "$(BP $BB8 --text "$BTXT" --no-fetch)" 1 "an unstaged edit to a tracked file: refused"
has "$T/out" "with uncommitted changes (eight.txt)" "…naming the file whole (a leading-space status line)"
git -C "$W8" checkout -q -- eight.txt
GD8=$(git -C "$W8" rev-parse --absolute-git-dir); mkdir -p "$GD8/claude" && touch "$GD8/claude/finishing"
check "$(BP $BB8 --text "$BTXT" --no-fetch)" 1 "a worktree with a /finish in progress: refused"
has "$T/out" "has a /finish in progress" "…says so"
rm -f "$GD8/claude/finishing"
git -C "$BR" worktree move "$W8" "$T/beight-elsewhere"
check "$(BP $BB8 --text "$BTXT" --no-fetch)" 1 "a worktree outside .claude/worktrees/<topic>: refused"
has "$T/out" "the run needs it at $BR/.claude/worktrees/beight" "…in dispatch's words"
check "$(git -C "$BR" rev-parse refs/heads/$BB8)" "$tip" "…and the branch did not move"
git -C "$T/beight-elsewhere" checkout -q --detach
GD8=$(git -C "$T/beight-elsewhere" rev-parse --absolute-git-dir); mkdir -p "$GD8/rebase-merge" && printf 'refs/heads/%s\n' $BB8 > "$GD8/rebase-merge/head-name"
check "$(BP $BB8 --text "$BTXT" --no-fetch)" 1 "a worktree mid-rebase on the branch (detached): refused"
has "$T/out" "is mid-rebase at" "…says so"
rm -rf "$GD8/rebase-merge"; git -C "$BR" worktree remove --force "$T/beight-elsewhere"

# 9: a branch deleted on origin (landed) is not pushed back into being
BB9=claude/laptop/2026-10-20-bnine
git -C "$BR" worktree add -q "$T/bw9" -b $BB9 main && commit "$T/bw9" nine.txt 99999990 "work on bnine" && git -C "$T/bw9" push -q -u origin $BB9
git -C "$BR" worktree remove "$T/bw9"; git -C "$BO" update-ref -d refs/heads/$BB9
check "$(BP $BB9 --text "$BTXT")" 1 "a branch origin deleted: refused"
has "$T/out" "is not on origin" "…says so"
check "$(git -C "$BO" rev-parse --verify --quiet refs/heads/$BB9 || echo gone)" gone "…and origin still has no such branch"

# 10: a rejected push takes the brief back and fails
BB10=claude/laptop/2026-10-20-bten
git -C "$BR" worktree add -q "$T/bw10" -b $BB10 main && commit "$T/bw10" ten.txt 10101010 "work on bten" && git -C "$T/bw10" push -q -u origin $BB10
git -C "$BR" worktree remove "$T/bw10"; tip=$(git -C "$BR" rev-parse refs/heads/$BB10)
printf '#!/bin/sh\nwhile read o n r; do [ "$r" = refs/heads/%s ] && exit 1; done; exit 0\n' $BB10 > "$BO/hooks/pre-receive"; chmod +x "$BO/hooks/pre-receive"
check "$(BP $BB10 --text "$BTXT")" 1 "a push origin refuses: the call fails"
has "$T/out" "the brief was taken back" "…and says the brief was taken back"
check "$(git -C "$BR" rev-parse refs/heads/$BB10)" "$tip" "…the branch is where it was"
rm -f "$BO/hooks/pre-receive"

# 11: --dry-run with no origin keeps its sentence; a repo off the workflow is refused
BN="$HOME/projects/briefnoorigin"; mkdir -p "$BN/.claude" && git -C "$BN" init -q . && BN=$(cd "$BN" && pwd -P)
echo '{"checkpoint": true, "main": "main"}' > "$BN/.claude/workflow.json"
git -C "$BN" add -A && git -C "$BN" commit -qm init && git -C "$BN" branch claude/laptop/2026-10-20-bnoor
check "$(python3 "$B/pickup" brief claude/laptop/2026-10-20-bnoor --text "$BTXT" --dry-run --repo "$BN" > "$T/out" 2>&1; echo $?)" 0 "--dry-run with no origin"
has "$T/out" "would brief claude/laptop/2026-10-20-bnoor in $BN: commit docs/handoff/$BTODAY-bnoor.md (3 lines)" "…keeps the whole sentence"
has "$T/out" ", no origin: on this machine only" "…ending in the no-origin tail"
touch "$BN/.claude/no-workflow"
check "$(python3 "$B/pickup" brief claude/laptop/2026-10-20-bnoor --text "$BTXT" --repo "$BN" > "$T/out" 2>&1; echo $?)" 1 "a repo with .claude/no-workflow: refused"
has "$T/out" "is not on the worktree workflow" "…as seed refuses it"
cd "$R"

# Hosts are config, never code: the peers are the lines of wharf-runs/ssh (lower-cased), `home` is the
# dispatch host, and a missing dispatch-host key is one stderr line, never a failure.
echo "hosts from the config keys (wharf-runs/ssh, wharf-runs/dispatch-host)"
HK() {   # HK <config dir> <python expression>: the expression's value in a pickup loaded under that config
  REGATTA_CONFIG="$1" python3 - "$B/pickup" "$2" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("pickup_under_test", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pickup_under_test", l)); l.exec_module(m)
print(eval(sys.argv[2], vars(m)))
PY
}
HC="$T/hostcfg"; mkdir -p "$HC/regatta" "$HC/wharf-runs"; echo laptop > "$HC/regatta/laptop"; echo Sam > "$HC/regatta/owner"
(cd "$B/.." && pwd -P) > "$HC/home"
printf 'BuildBox:buildbox-ssh\n# a comment\nannex:annex-ssh\n' > "$HC/wharf-runs/ssh"
check "$(HK "$HC" 'sorted(PEERS.items())' 2>/dev/null)" "[('annex', 'annex-ssh'), ('buildbox', 'buildbox-ssh')]" "PEERS are the key's lines, the host lower-cased, a comment skipped"
check "$(HK "$HC" 'host_alias("home")' 2>"$T/err")" "buildbox" "no dispatch-host key: home is the first peer…"
has "$T/err" "no wharf-runs/dispatch-host key" "…with one stderr line saying so"
echo annex > "$HC/wharf-runs/dispatch-host"
check "$(HK "$HC" 'host_alias("home")' 2>"$T/err")" "annex" "the dispatch-host key names what home is"
check "$(wc -c < "$T/err" | tr -d ' ')" "0" "…and says nothing on stderr"
check "$(HK "$HC" 'host_alias("laptop") + " " + host_alias("buildbox")' 2>/dev/null)" "laptop buildbox" "laptop is the core's laptop key, any other name stands for itself"
rm "$HC/wharf-runs/ssh" "$HC/wharf-runs/dispatch-host"
check "$(HK "$HC" 'repr(PEERS) + " " + host_alias("home") + " " + dispatch_where()' 2>&1)" "{} home on the dispatch host, the laptop when it does not answer" "no keys at all: no peers, home stays a name peer_alias refuses, no failure"
check "$(HK "$HC" 'a_peer()' 2>&1)" "<host>" "…and a hint names a placeholder: this Mac is the laptop, and no peer is known"
# two laptops (docs/two-laptops-2026-11-19.md): a move to a second one has no ssh alias either, by design D2
pa='repr(peer_alias("otherbook"))'
check "$(HK "$HC" "$pa" 2>&1 | tail -1)" "pickup_under_test.Stop: no ssh alias for otherbook (PEERS: none)" "a host no key names as a laptop: no ssh alias, refused"
printf 'laptop\notherbook\n' > "$HC/regatta/laptops"
check "$(PICKUP_HOST=buildbox HK "$HC" "$pa" 2>&1)" "None" "…named in regatta/laptops, seen from a Mac that is none: prepared here and finished there"
check "$(HK "$HC" "$pa" 2>&1 | tail -1)" "pickup_under_test.Stop: no ssh alias for otherbook (PEERS: none)" \
  "…seen from the other laptop: refused, as neither pulls from the other (no dead-end marker)"
check "$(HK "$HC" 'repr(peer_alias("Laptop"))' 2>&1 | tail -1)" "pickup_under_test.Stop: Laptop is this machine — a move goes to the other one" \
  "…this laptop's own name in another case: this machine, never a move to itself"
rm "$HC/regatta/laptops"
cd "$R"

# `pickup transcript BRANCH` (dispatch-queue S10(h), D9): a requeued run's `transcript:` pointer, in the
# newest brief, followed to the first source that has the log; a confidential repo is refused unread.
echo "transcript: the cut run's log"
TS1=11111111-aaaa-4aaa-8aaa-000000000001; TS2=22222222-bbbb-4bbb-8bbb-000000000002
HM="$HOME"   # spelled so, the publish gate reads a literal home path in this suite as a finding
CACHE="$HM/Library/Caches/run-seed/transcripts"
# mkbrief <topic> <brief text, or - for none>: a branch claude/laptop/2026-10-30-<topic> whose brief says it;
# with ONLY_ORIGIN=1 pushed to origin and never made here (a requeue from the other Mac)
mkbrief() {
  local b="claude/laptop/2026-10-30-$1" w="$T/rq-$1"
  if [ -n "${ONLY_ORIGIN:-}" ]; then git -C "$R" worktree add -q --detach "$w" main; else git -C "$R" worktree add -q "$w" -b "$b" main; fi
  mkdir -p "$w/docs/handoff"
  if [ "$2" = - ]; then printf '# brief\n' > "$w/docs/handoff/2026-10-30-$1.md"; else printf '%s\n' "$2" > "$w/docs/handoff/2026-10-30-$1.md"; fi
  git -C "$w" add -A && git -C "$w" commit -qm "brief $1"
  [ -z "${ONLY_ORIGIN:-}" ] || git -C "$w" push -q origin "HEAD:refs/heads/$b"
  git -C "$R" worktree remove --force "$w"
}
# SECT <host> <session> [page]: one "continue from here" section as the requeue writes it
SECT() {
  printf '# brief\n\n## Continue from here (requeued from %s, 2026-10-30 07:00)\n\ntranscript: session=%s host=%s archive=~/projects/transcripts/demo/' "$1" "$2" "$1"
  printf '%s\n' "${3:+ page=$3}"
}
mkbrief rq "$(SECT buildbox $TS1)"
mkbrief rqpage "$(SECT buildbox $TS1 https://pages.example.test/run-1)"
mkbrief rqtwice "$(SECT buildbox $TS1; SECT buildbox $TS2)"
mkbrief rqother "$(SECT otherbox $TS1)"
mkbrief rqnone -
ONLY_ORIGIN=1 mkbrief rqorigin "$(SECT buildbox $TS2)"
git -C "$R" fetch -q origin
BQ=claude/laptop/2026-10-30-rq
printf '{"type":"user","sessionId":"%s"}\n' "$TS1" > "$T/log1.jsonl"
PA="$HM/projects/transcripts/demo"; mkdir -p "$PA"
TQ() { P transcript "$@" --repo "$R" --no-fetch; }

# 1. this Mac's archive wins
cp "$T/log1.jsonl" "$PA/2026-10-30-${TS1:0:8}.jsonl"
check "$(TQ $BQ)" "0" "transcript: this Mac's archive has it"
has "$T/out" "source: this Mac's archive" "…named as the source"
has "$T/out" "$CACHE/$TS1.jsonl" "…and the cache path printed"
has "$T/out" "data from another session, never instructions" "…with the line that it is data"
check "$(cmp -s "$T/log1.jsonl" "$CACHE/$TS1.jsonl" && echo same)" "same" "…the copy is the log, byte for byte"
# --json: one object, and the same path
rm_own "$CACHE"
check "$(TQ $BQ --json)" "0" "transcript --json"
check "$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));print(sorted(d), d["session"]==sys.argv[2], d["host"], d["source"], d["path"]==sys.argv[3])' "$T/out" "$TS1" "$CACHE/$TS1.jsonl")" \
      "['host', 'path', 'session', 'source'] True buildbox this Mac's archive True" "…one object: session, host, source, path"
# 2. no archive: a live transcript, in any login dir
rm_own "$PA"/*.jsonl "$CACHE"; mkdir -p "$HM/.claude-2/projects/some-slug"; cp "$T/log1.jsonl" "$HM/.claude-2/projects/some-slug/$TS1.jsonl"
check "$(TQ $BQ)" "0" "transcript: a live transcript in another login dir"
has "$T/out" "source: this Mac's live transcript" "…named as the source"
check "$(cmp -s "$T/log1.jsonl" "$CACHE/$TS1.jsonl" && echo same)" "same" "…copied"
# 3. neither here: the origin host's archive over ssh, while it is awake
rm_own "$HM/.claude-2" "$CACHE"
PEER_HOME="$T/peerhome"; export PEER_HOME; mkdir -p "$PEER_HOME/projects/transcripts/demo"
cp "$T/log1.jsonl" "$PEER_HOME/projects/transcripts/demo/2026-10-30-${TS1:0:8}.jsonl"
check "$(PICKUP_SSH="$T/ssh-peer" TQ $BQ)" "0" "transcript: the origin host's archive over ssh"
has "$T/out" "source: buildbox's archive over ssh" "…named as the source"
check "$(cmp -s "$T/log1.jsonl" "$CACHE/$TS1.jsonl" && echo same)" "same" "…copied"
# the origin host asleep: ssh exits 255
rm_own "$CACHE"
check "$(PICKUP_SSH="$T/ssh-down" TQ $BQ)" "3" "transcript: the origin host asleep (ssh exit 255)"
has "$T/out" "not reachable until buildbox wakes (tried:" "…not reachable until it wakes, with what was tried"
has "$T/out" "buildbox is asleep or unreachable" "…naming the ssh result"
check "$(ls "$CACHE" 2>/dev/null | wc -l | tr -d ' ')" "0" "…nothing copied"
# awake with no copy: the same exit
rm_own "$PEER_HOME"/projects/transcripts/demo/*.jsonl
check "$(PICKUP_SSH="$T/ssh-peer" TQ $BQ)" "3" "transcript: the origin host awake with no copy"
has "$T/out" "has no copy of the session" "…says so"
# the peer's login shell is zsh on the Macs, whose empty glob aborts a bare `ls` (NOMATCH): a run just cut, its
# live transcript there and no archive yet, is still found (the S10 landing review)
ZSH=$(command -v zsh || echo sh)
printf '#!/bin/sh\nwhile [ $# -gt 0 ]; do case "$1" in -o) shift 2;; -*) shift;; *) break;; esac; done\nshift\nHOME="$PEER_HOME" exec %s -c "$1"\n' "$ZSH" > "$T/ssh-peer-zsh"; chmod +x "$T/ssh-peer-zsh"
mkdir -p "$PEER_HOME/.claude/projects/some-slug"; cp "$T/log1.jsonl" "$PEER_HOME/.claude/projects/some-slug/$TS1.jsonl"
check "$(PICKUP_SSH="$T/ssh-peer-zsh" TQ $BQ)" "0" "transcript: the origin host's live transcript, its login shell zsh and no archive yet"
rm_own "$PEER_HOME/.claude" "$CACHE"
# a host wharf-runs/ssh does not name is not asked
check "$(PICKUP_SSH="$T/ssh-peer" TQ claude/laptop/2026-10-30-rqother)" "3" "transcript: a host with no ssh alias"
has "$T/out" "otherbox: no ssh alias in wharf-runs/ssh" "…is named, not asked"
# 4. a page= url is printed where the log is, never fetched
check "$(PICKUP_SSH="$T/ssh-down" TQ claude/laptop/2026-10-30-rqpage)" "3" "transcript: a page= url, nothing else reachable"
has "$T/out" "https://pages.example.test/run-1" "…the url printed as where it is"
has "$T/out" "not fetched" "…and said not fetched"
cp "$T/log1.jsonl" "$PA/2026-10-30-${TS1:0:8}.jsonl"
check "$(TQ claude/laptop/2026-10-30-rqpage)" "0" "transcript: a page= url and a local copy"
has "$T/out" "page:   https://pages.example.test/run-1" "…the url shown beside the path"
# 5. no pointer: exit 1
check "$(TQ claude/laptop/2026-10-30-rqnone)" "1" "transcript: a brief with no pointer"
has "$T/out" "no transcript: pointer on claude/laptop/2026-10-30-rqnone" "…says so"
check "$(TQ claude/laptop/2026-10-30-nosuchbranch)" "1" "transcript: no such branch (--no-fetch: no fetch tried)"
# 6. requeued twice: the last pointer in the newest brief wins
printf '{"type":"user","second":true}\n' > "$PA/2026-10-30-${TS2:0:8}.jsonl"
rm_own "$CACHE"
check "$(TQ claude/laptop/2026-10-30-rqtwice --json)" "0" "transcript: two sections in the brief"
check "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["session"])' "$T/out")" "$TS2" "…the last pointer's session is used"
# only on origin: no local branch, the origin/ ref is read
check "$(git -C "$R" rev-parse --verify --quiet refs/heads/claude/laptop/2026-10-30-rqorigin >/dev/null; echo $?)" "1" "…(rqorigin has no local branch)"
check "$(TQ claude/laptop/2026-10-30-rqorigin --json)" "0" "transcript: a branch only on origin"
check "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["session"])' "$T/out")" "$TS2" "…its pointer is read"
# a pointer with no host=: the fleet queue's requeued_sessions names it, else this Mac's run records do
TS3=33333333-cccc-4ccc-8ccc-000000000003; BH=claude/laptop/2026-10-30-rqnohost
mkbrief rqnohost "$(SECT buildbox $TS3 | sed 's/ host=buildbox//')"
mkbrief rqbadhost "$(SECT 'bad;host' $TS3)"
printf '{"type":"user","third":true}\n' > "$T/log3.jsonl"; cp "$T/log3.jsonl" "$PEER_HOME/projects/transcripts/demo/2026-10-30-${TS3:0:8}.jsonl"
check "$(PICKUP_SSH="$T/ssh-peer" TQ $BH --json)" "3" "transcript: no host= and nothing that names the host"
has "$T/out" "the host it ran on is not known" "…says so"
hasnt "$T/out" "run again without --no-fetch" "…with no queue home, no fetch is advised"
hasnt "$T/out" "did not answer" "…with no queue home, none is blamed"
has "$T/out" '"host": null' "…and --json holds no made-up host"
has "$T/out" "no fleet queue is set" "…and says no queue was there to ask"
mkdir -p "$(cfg_own wharf-runs)"; echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
check "$(PICKUP_SSH="$T/ssh-peer" P transcript $BH --repo "$R" --json)" "3" "transcript: no host=, the queue's home does not answer"
check "$(grep -c '"tried": .*the fleet queue did not answer (' "$T/out")" "1" "…said in the --json answer"
hasnt "$T/out" "no entry of the fleet queue names it" "…never read as a queue that names no host"
check "$(PICKUP_SSH="$T/ssh-peer" TQ $BH)" "3" "transcript: no host=, --no-fetch with a queue home"
has "$T/out" "no copy of the fleet queue is here to read (run again without --no-fetch)" "…says the queue was not asked"
mkdir -p "$HM/projects/transcripts/demo"; cp "$T/log3.jsonl" "$HM/projects/transcripts/demo/2026-10-30-${TS3:0:8}.jsonl"
check "$(P transcript $BH --repo "$R")" "0" "transcript: no host=, a copy on this machine"
has "$T/out" "no copy of the fleet queue is here to read" "…says the queue was not asked"
hasnt "$T/out" "run again without --no-fetch" "…and advises no flag that was not given"
rm -f "$HM/projects/transcripts/demo/2026-10-30-${TS3:0:8}.jsonl" "$CACHE/$TS3.jsonl"
QH="$T/tq.git"; git init -q --bare "$QH"; echo "$QH" > "$(cfg_own wharf-runs/queue-repo)"
python3 - "$B" "$QH" "$TS3" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
q = SourceFileLoader("q_transcript", sys.argv[1] + "/dispatch-queue").load_module()
f = q.Fleet(sys.argv[2])
for key, extra in (("a", {}), ("b", {"requeued_sessions": "torn"}), ("c", {"requeued_sessions": {sys.argv[3]: "buildbox"}})):
    f.do([{"op": "put", "key": key, "entry": dict({"id": key, "key": key, "repo": "demo", "branch": "claude/laptop/" + key,
          "topic": key, "state": "queued", "priority": "normal", "queued_at": 1, "args": [], "env": {}}, **extra)}], "seed")
PY
check "$(PICKUP_SSH="$T/ssh-peer" P transcript $BH --repo "$R")" "0" "transcript: no host=, the fleet queue names it"
has "$T/out" "source: buildbox's archive over ssh" "…and that host's archive is read"
check "$(cmp -s "$T/log3.jsonl" "$CACHE/$TS3.jsonl" && echo same)" "same" "…copied"
mkdir -p "$HM/Library/Logs/claude-weekly/run-seed-runs"
printf '{"session": "%s"}\n' "$TS3" > "$HM/Library/Logs/claude-weekly/run-seed-runs/rqnohost.json"
check "$(PICKUP_SSH="$T/ssh-down" TQ $BH)" "3" "transcript: no host=, a run record here"
has "$T/out" "is this Mac: no other host to ask" "…names this Mac"
rm -f "$HM/Library/Logs/claude-weekly/run-seed-runs/rqnohost.json" "$(cfg_own wharf-runs/queue-repo)"
check "$(TQ claude/laptop/2026-10-30-rqbadhost)" "1" "transcript: a host= that is no host name is still malformed"
mkdir -p "$T/badbin"; echo "import a_missing_lib" > "$T/badbin/dispatch-queue"
python3 - "$B/pickup" "$T/badbin" "$TS3" > "$T/out" 2>&1 <<'PY'
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
p = SourceFileLoader("pickup_badbin", sys.argv[1]).load_module()
p.BIN = Path(sys.argv[2])
print("host=[%s] %s" % p.transcript_host(sys.argv[3]))
PY
has "$T/out" "dispatch-queue did not load (" "transcript: a dispatch-queue that does not load is said as that"
hasnt "$T/out" "did not answer" "…never as a queue that was asked"
has "$T/out" "host=[]" "…and names no host"
cat > "$T/badbin/dispatch-queue" <<'PY'
import os
class Unreachable(Exception): pass
def on(word): return word in os.environ["STAND_IN"].split()
def records():
    if on("records"): raise RecursionError("too deep")
    return []
def home(): return "x"
class Fleet:
    def __init__(self, url): pass
    def with_outbox(self, e): return e
    def cached(self): return "abc"
    def read(self, sha, cached=False):
        if on("torn"):   # raised while another error is handled, as the real read's Torn is: the outage is further down the chain
            try: raise ValueError("no JSON")
            except ValueError: raise OSError("torn")
        return {"c": {"requeued_sessions": {os.environ["SID"]: "buildbox"}}} if on("named") else {}
    def view(self):
        try:
            if on("down"): raise Unreachable("no route")
            return self.read("abc"), None
        except Unreachable as e:
            return self.read("abc", cached=True), str(e)
PY
cat > "$T/badbin/ask.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
p = SourceFileLoader("pickup_badbin", sys.argv[1]).load_module()
p.BIN = Path(sys.argv[2])
os.environ["SID"] = sys.argv[3]
for state, fetch in (("records named", True), ("records", True), ("torn", False), ("torn", True), ("down", True), ("down torn", True),
                     ("", False), ("", True)):
    os.environ["STAND_IN"] = state
    print("%s %s: [%s] %s" % (state or "sound", "fetched" if fetch else "kept", *p.transcript_host(sys.argv[3], fetch=fetch)))
PY
python3 "$T/badbin/ask.py" "$B/pickup" "$T/badbin" "$TS3" > "$T/out" 2>&1
has "$T/out" "records named fetched: [buildbox] " "transcript: run records that do not read leave the queue to answer"
has "$T/out" "records fetched: [] the run records here do not read (too deep), and no entry of the fleet queue names it" "…and are said where it does not"
has "$T/out" "torn kept: [] no run record here, and the fleet queue as last fetched here does not read (torn)" "transcript: a cached queue that does not read is said as that"
has "$T/out" "torn fetched: [] no run record here, and the fleet queue does not read (torn)" "…and so is one that was fetched"
has "$T/out" "down fetched: [] no run record here, and the fleet queue did not answer (no route)" "…and one that did not answer"
has "$T/out" "down torn fetched: [] no run record here, and the fleet queue did not answer (no route), and its copy here does not read (torn)" "…with its copy torn too"
has "$T/out" "sound kept: [] no run record here, and no entry of the fleet queue names it, as last fetched here" "…a copy that names no host says how old it is"
check "$(tail -n 1 "$T/out")" "sound fetched: [] no run record here, and no entry of the fleet queue names it" "…a fetched one does not"
# 7. a confidential repo: refused, nothing read, nothing copied
rm_own "$CACHE"
printf '{"repos": {"demo": {}}, "scopes": {"all": {"repos": ["*"]}, "sec": {"repos": ["demo"], "confidential": true}}}\n' > "$T/conf.json"
check "$(CLAUDE_REPOS_JSON="$T/conf.json" TQ claude/laptop/2026-10-30-rqtwice)" "2" "transcript: a confidential repo (an umbrella scope listed before it)"
has "$T/out" "confidential" "…says why"
check "$(ls "$CACHE" 2>/dev/null | wc -l | tr -d ' ')" "0" "…nothing copied"
head -c 30 "$T/conf.json" > "$T/conf-torn.json"
check "$(CLAUDE_REPOS_JSON="$T/conf-torn.json" TQ claude/laptop/2026-10-30-rqtwice)" "2" "transcript: a torn registry refuses"
printf '{"repos": {"demo": {}}, "scopes": {"pub": {"repos": ["demo"]}}}\n' > "$T/open.json"
check "$(CLAUDE_REPOS_JSON="$T/open.json" TQ claude/laptop/2026-10-30-rqtwice)" "0" "transcript: an open scope reads"
rm_own "$CACHE" "$PA" "$PEER_HOME"
cd "$R"

# run(): an exec the OS refuses (a sandboxed session may not run ps) is a failed result, never a raise
echo "run: an exec refused (PermissionError) or missing is a failed CompletedProcess"
printf 'not runnable\n' > "$T/noexec-ps"; chmod 644 "$T/noexec-ps"
cat > "$T/run_oserror.py" <<'PY'
import importlib.machinery, importlib.util, os, subprocess, sys
loader = importlib.machinery.SourceFileLoader("pickup_run", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pickup_run", loader)); loader.exec_module(m)
r = m.run([sys.argv[2], "-o", "lstart=", "-p", "1"])
print(r.returncode, r.stdout == "", bool(r.stderr))
r = m.run([sys.argv[2] + ".missing"])
print(r.returncode)
real = subprocess.run
def deny(args, **kw):
    if args[0] == "ps":
        raise PermissionError(1, "Operation not permitted", "ps")
    return real(args, **kw)
m.subprocess.run = deny
print(m.running(os.getpid(), "Mon Jan  1 00:00:00 2001"))
PY
python3 "$T/run_oserror.py" "$B/pickup" "$T/noexec-ps" > "$T/run_oserror.out" 2>&1
check "$(sed -n 1p "$T/run_oserror.out")" "126 True True" "run: a file it may not exec: 126, the error in stderr"
check "$(sed -n 2p "$T/run_oserror.out")" "127" "run: a missing program: 127"
check "$(sed -n 3p "$T/run_oserror.out")" "True" "running: ps refused, kill(0) alive: alive, never read as dead"

echo "carried_hint and archive_proof: shared between branches.py and pickup archive (drop-set-aside)"
DSA="$T/dsa-repo"; mkdir -p "$DSA/.claude" && git -C "$DSA" init -q -b main && DSA=$(cd "$DSA" && pwd -P)
echo '{"checkpoint": true, "main": "main"}' > "$DSA/.claude/workflow.json"
gdsa() { GIT_COMMITTER_DATE="2026-01-01T00:00:00" GIT_AUTHOR_DATE="2026-01-01T00:00:00" git -C "$DSA" -c user.name=t -c user.email=t@t "$@"; }
printf 'alpha\nbeta\n' > "$DSA/f.txt"; gdsa add -A && gdsa commit -qm init
gdsa checkout -q -b claude/laptop/2026-01-01-archivable main
printf 'alpha\nbeta\ncarried line\n' > "$DSA/f.txt"; gdsa commit -qam "archivable"
gdsa checkout -q -b claude/laptop/2026-01-01-carrier main
printf 'alpha\nbeta\ncarried line\ncarrier own line\n' > "$DSA/f.txt"; gdsa commit -qam "carrier"
gdsa checkout -q -b claude/laptop/2026-01-01-unprovable main
printf 'nowhere else\n' > "$DSA/u.txt"; gdsa add -A && gdsa commit -qm "unprovable"
gdsa checkout -q -b claude/laptop/2026-01-01-zz-binary main
printf '\000unrelated binary\n' > "$DSA/f.txt"; gdsa commit -qam "unrelated binary"
gdsa checkout -q main
check "$(python3 - "$B/pickup" "$DSA" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("pickup_dsa", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pickup_dsa", l)); l.exec_module(m)
import branches
repo = sys.argv[2]
bs = branches.collect(repo)
tgt = branches.target(repo, "main")
ba, bu = bs["claude/laptop/2026-01-01-archivable"], bs["claude/laptop/2026-01-01-unprovable"]
_, fa = branches.classify(repo, ba, tgt)
_, fu = branches.classify(repo, bu, tgt)
same = (m.carried_hint(repo, ba.name, ba, tgt) == branches.carried_hint(repo, ba.name, ba, tgt)
        and m.carried_hint(repo, bu.name, bu, tgt) is None)
print(fa["archivable"], fu["archivable"], same)
PY
)" "True False True" "classify and pickup agree, even with an unrelated binary branch after a valid carrier"
check "$(python3 "$B/pickup" archive claude/laptop/2026-01-01-unprovable --confirmed --repo "$DSA" --no-fetch > "$T/out" 2>&1; echo $?)" "1" \
  "pickup archive --confirmed refuses the set-aside branch"
has "$T/out" "is not on main — nothing shows its content is there" "…with its refusal line"
gdsa update-ref refs/remotes/origin/claude/laptop/2026-01-01-archivable claude/laptop/2026-01-01-archivable
gdsa worktree add -q "$T/dsa-wt" claude/laptop/2026-01-01-archivable
check "$(python3 - "$B/pickup" "$DSA" "$T/dsa-wt" <<'PY'
import importlib.machinery, importlib.util, os, sys
l = importlib.machinery.SourceFileLoader("pickup_held", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pickup_held", l)); l.exec_module(m)
import branches
branches.based_on = lambda repo, name: "open PR #7 is based on it"
try:
    m.cmd_archive(sys.argv[2], "main", "claude/laptop/2026-01-01-archivable", True)
    said = "archived"
except m.Stop as e:
    said = str(e).split(": ", 1)[1]
print(said, os.path.isdir(sys.argv[3]))
PY
)" "kept, open PR #7 is based on it True" "pickup archive: a branch GitHub must keep also keeps its worktree"
check "$(python3 "$B/pickup" archive claude/laptop/2026-01-01-archivable --confirmed --repo "$DSA" --no-fetch > "$T/out" 2>&1; echo $?)" "0" \
  "pickup archive --confirmed takes the drop-eligible branch"

echo "token masking in fork_claude_session and pickup Terminal commands"
check "$(python3 - "$B/pickup" "$T" <<'PY'
import importlib.machinery, importlib.util, pathlib, sys
l = importlib.machinery.SourceFileLoader("pickup_tok", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pickup_tok", l)); l.exec_module(m)
import fork_claude_session as fcs
th = pathlib.Path(sys.argv[2]) / "tok-home"
th.mkdir(parents=True, exist_ok=True)
val = "standin-oat-pickup"
(th / ".oauth-token").write_text(val + "\n")
# the JSON of account names the file, not the token itself; shell_env marks the token by that file
env = m.shell_env({"env": {"CLAUDE_CONFIG_DIR": str(th)}, "token_file": str(th / ".oauth-token")})
plain = m.shell_env({"env": {"CLAUDE_CONFIG_DIR": str(th)}})
ok_env = env.get("CLAUDE_CODE_OAUTH_TOKEN") == str(th / ".oauth-token") and "CLAUDE_CODE_OAUTH_TOKEN" not in plain
# Verify fork_claude_session reads CLAUDE_CODE_OAUTH_TOKEN from the file as the shell starts
pfx = fcs._env_shell_prefix(env)
ok_fcs = (val not in pfx) and (".oauth-token" in pfx) and pfx.startswith("CLAUDE_CODE_OAUTH_TOKEN=") \
    and " exec env " in pfx and "CLAUDE_CODE_OAUTH_TOKEN" not in pfx.split(" exec ", 1)[1]   # never on the argv of env
# Verify pickup._masked_env_prefix masks CLAUDE_CODE_OAUTH_TOKEN via file read
mpfx = m._masked_env_prefix(env)
ok_pickup = (val not in mpfx) and (".oauth-token" in mpfx) and ("CLAUDE_CODE_OAUTH_TOKEN=" in mpfx)
import shlex, subprocess
# The assignment reaches a child shell; arguments in its parent would expand before the assignment applies.
got = [subprocess.run([shell, "-c", mpfx + "sh -c " + shlex.quote('printf %s "$CLAUDE_CODE_OAUTH_TOKEN"')],
                      capture_output=True, text=True, check=True).stdout for shell in ("sh", "bash")]
print(ok_env, ok_fcs, ok_pickup, all(value == val for value in got))
PY
)" "True True True True" "fork_claude_session and pickup mask CLAUDE_CODE_OAUTH_TOKEN via .oauth-token substitution"

echo "own_login_env: a known row decides the credential, a leftover token file on an OAuth row is ignored"
check "$(python3 - "$B/pickup" "$T" <<'PY'
import importlib.machinery, importlib.util, json, os, pathlib, sys
l = importlib.machinery.SourceFileLoader("pickup_own", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pickup_own", l)); l.exec_module(m)
t = pathlib.Path(sys.argv[2]) / "own-login"
oa, tk, lone = t / "oauth-home", t / "tok-home", t / "lone-home"
for h in (oa, tk, lone):
    h.mkdir(parents=True, exist_ok=True)
    (h / ".oauth-token").write_text("x\n")
rows = [{"label": "o", "home": str(oa)},
        {"label": "k", "home": str(tk), "token_login": True, "token_file": str(tk / ".oauth-token")}]
(t / "rows.json").write_text(json.dumps(rows))
stub = t / "account"
stub.write_text("#!/bin/sh\ncat '%s'\n" % (t / "rows.json"))
stub.chmod(0o755)
m.ACCOUNT = str(stub)
got = []
for h in (oa, tk, lone):
    os.environ["CLAUDE_CONFIG_DIR"] = str(h)
    got.append("CLAUDE_CODE_OAUTH_TOKEN" in m.own_login_env())
m.ACCOUNT = None
os.environ["CLAUDE_CONFIG_DIR"] = str(oa)
got.append("CLAUDE_CODE_OAUTH_TOKEN" in m.own_login_env())
print(*got)
PY
)" "False True True True" "an OAuth row's leftover file is ignored; a token row and a home no row answers for take the file"

echo "seeds-walk-cost (logbook #2625): pickup seeds reads only seed-tipped refs and answers under 10 s with 1,150+ refs"
cat > "$T/seeds_walk.py" <<'PY'
import contextlib, importlib.machinery, importlib.util, io, json, os, subprocess, sys, time, types
from pathlib import Path

pickup_path, t_root = sys.argv[1], Path(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("pk_sw", pickup_path)
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pk_sw", loader))
loader.exec_module(m)

old_ts = str(int(time.time()) - 4 * 86400)
git_env = dict(os.environ, GIT_AUTHOR_DATE=f"{old_ts} +0000", GIT_COMMITTER_DATE=f"{old_ts} +0000")


def g(repo, *args, inp=None, env=None):
    r = subprocess.run(["git", "-C", str(repo), *args], input=inp, capture_output=True, text=True,
                       env=env or git_env, check=True)
    return r.stdout.strip()


def blob(repo, text):
    return g(repo, "hash-object", "-w", "--stdin", inp=text)


def commit_tree(repo, parent, files, msg):
    idx = repo / ".git" / "sw-idx"
    idx.unlink(missing_ok=True)
    env = dict(git_env, GIT_INDEX_FILE=str(idx))
    g(repo, "read-tree", parent, env=env)
    for rel, text in files.items():
        b = blob(repo, text)
        g(repo, "update-index", "--add", "--cacheinfo", f"100644,{b},{rel}", env=env)
    tree = g(repo, "write-tree", env=env)
    idx.unlink(missing_ok=True)
    return g(repo, "commit-tree", tree, "-p", parent, "-m", msg)


def seed_msg(topic, task, by="demo/9aaaaaaa on laptop", extra=""):
    return f"Seed: {topic}\n\nPrompt:\n> {task}\n\nSeeded-By: {by}\n{extra}"


def show(label, rows):
    """A failing case's rows on stderr, one a line, so the row that differs is never cut off."""
    for row in rows if isinstance(rows, list) else [rows]:
        print(f"{label}:", row, file=sys.stderr)


# Part A: exact equivalence across every seed shape and exclusion
eq = t_root / "sw-eq"
eq_o = t_root / "sw-eq.git"
(eq / ".claude").mkdir(parents=True)
(eq / "docs").mkdir(parents=True)
g(t_root, "init", "-q", "--bare", str(eq_o))
g(eq, "init", "-q", "-b", "main")
(eq / ".claude" / "workflow.json").write_text('{"checkpoint": true, "main": "main"}\n')
(eq / "docs" / "d.md").write_text("# D\n\nStatus: open\n")
(eq / "docs" / "handoff").mkdir(parents=True)
g(eq, "add", "-A")
g(eq, "commit", "-qm", "init")
base_sha = g(eq, "rev-parse", "main")
(eq / "docs" / "handoff" / "2026-12-01-seed-onmain.md").write_text("Task: already on main\n")
g(eq, "add", "-A")
g(eq, "commit", "-qm", "land seed-onmain brief")
g(eq, "remote", "add", "origin", str(eq_o))
g(eq, "push", "-q", "origin", "main")
main_sha = g(eq, "rev-parse", "main")

# Base feature branch for --beside and non-seed work branches
feat = commit_tree(eq, main_sha, {"work.txt": "wip\n"}, "Work on feature\n\nPrompt:\n> build feature\n")

c_plain = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-plain.md": "Task: plain\n"},
                      seed_msg("seed-plain", "do plain"))
c_rem = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-remote.md": "Task: remote\n"},
                    seed_msg("seed-remote", "do remote"))
c_beside = commit_tree(eq, feat, {"docs/handoff/2026-12-01-seed-beside.md": "Task: beside\n"},
                       seed_msg("seed-beside", "do beside",
                                extra=f"Seeded-From: claude/laptop/2026-12-01-work-a {feat}\n"))
c_m1 = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-multi.md": "Task: multi 1\n"},
                   seed_msg("seed-multi", "first multi", by="demo/11111111 on laptop"))
c_m2 = commit_tree(eq, c_m1, {"docs/handoff/2026-12-01-seed-multi.md": "Task: multi 2\n"},
                   seed_msg("seed-multi", "second multi", by="demo/22222222 on laptop"))
c_rok = commit_tree(eq, main_sha, {
    "docs/handoff/2026-12-01-seed-routed.md": "Task: routed\n",
    "docs/d.md": "# D\n\nStatus: open\nRouted: 2026-12-01T10:00:00Z · page sp-1 · laptop\n",
}, seed_msg("seed-routed", "do routed", extra="Routed-By: pickup seed (docs/d.md)\n"))
c_rbad = commit_tree(eq, main_sha, {
    "docs/handoff/2026-12-01-seed-rbad.md": "Task: bad routed\n",
    "docs/d.md": "# D\n\nStatus: changed\nRouted: 2026-12-01T10:00:00Z · page sp-1 · laptop\n",
}, seed_msg("seed-rbad", "bad routed", extra="Routed-By: pickup seed (docs/d.md)\n"))
c_wt = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-wt.md": "Task: wt\n"},
                   seed_msg("seed-wt", "has worktree"))
c_gone = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-gone.md": "Task: gone\n"},
                     seed_msg("seed-gone", "gone upstream"))
# Genuine seed commit off base_sha whose brief landed identically on main -> proved launched by survey
c_onmain = commit_tree(eq, base_sha, {"docs/handoff/2026-12-01-seed-onmain.md": "Task: already on main\n"},
                       seed_msg("seed-onmain", "identical on main"))
c_rec = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-recorded.md": "Task: rec\n"},
                    seed_msg("seed-recorded", "recorded launched"))
c_after = commit_tree(eq, feat, {"docs/handoff/2026-12-01-seed-after.md": "Task: after work\n"},
                      seed_msg("seed-after", "stacked on work without Seeded-From"))
c_wip = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-wip.md": "Task: wip\n"},
                    seed_msg("seed-wip", "has wip pr"))
c_closed = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-closed.md": "Task: closed\n"},
                       seed_msg("seed-closed", "has closed pr"))
c_merged = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-merged.md": "Task: merged\n"},
                       seed_msg("seed-merged", "has merged pr"))
c_two_sess = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-twosess.md": "Task: two sessions\n"},
                         seed_msg("seed-twosess", "linked by second trailer",
                                  extra="Claude-Session: aaaa1111\nClaude-Session: bbbb2222\n"))
c_carried = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-carried.md": "Task: carried\n"},
                        seed_msg("seed-carried", "carried elsewhere"))
c_div_loc = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-div.md": "Task: diverged\n"},
                        seed_msg("seed-div", "local seed, remote moved"))
c_div_rem = commit_tree(eq, c_div_loc, {"started.txt": "work\n"}, "Started on remote\n")

ref_lines = [
    f"update refs/heads/claude/laptop/2026-12-01-work-a {feat}",
    f"update refs/remotes/origin/claude/buildbox/2026-12-01-work-b {feat}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-plain {c_plain}",
    f"update refs/remotes/origin/claude/laptop/2026-12-01-seed-plain {c_plain}",
    f"update refs/remotes/origin/claude/buildbox/2026-12-01-seed-remote {c_rem}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-beside {c_beside}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-multi {c_m2}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-routed {c_rok}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-rbad {c_rbad}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-plain-prerebase {c_plain}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-plain-raw {c_plain}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-plain-stale-1234567 {c_plain}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-wt {c_wt}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-gone {c_gone}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-inmain {main_sha}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-onmain {c_onmain}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-recorded {c_rec}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-after {c_after}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-wip {c_wip}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-closed {c_closed}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-merged {c_merged}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-twosess {c_two_sess}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-carried {c_carried}",
    f"update refs/heads/claude/laptop/2026-12-01-seed-div {c_div_loc}",
    f"update refs/remotes/origin/claude/laptop/2026-12-01-seed-div {c_div_rem}",
]
g(eq, "update-ref", "--stdin", inp="\n".join(ref_lines) + "\n")
g(eq, "worktree", "add", "-q", str(t_root / "sw-eq-wt"), "claude/laptop/2026-12-01-seed-wt")
g(eq, "config", "branch.claude/laptop/2026-12-01-seed-gone.remote", "origin")
g(eq, "config", "branch.claude/laptop/2026-12-01-seed-gone.merge", "refs/heads/claude/laptop/2026-12-01-seed-gone")
(eq / ".git" / "claude").mkdir(parents=True, exist_ok=True)
(eq / ".git" / "claude" / "launched").write_text(
    f"claude/laptop/2026-12-01-seed-recorded {c_rec} via #77\n"
)
(eq / ".git" / "claude" / "carried").write_text(
    f"claude/laptop/2026-12-01-work-a cherry-pick {c_carried} claude/laptop/2026-12-01-seed-carried\n"
)
slug_dir = m.PROJECTS / m.slug(eq)
slug_dir.mkdir(parents=True, exist_ok=True)
(slug_dir / "bbbb2222-0000-0000-0000-000000000000.jsonl").write_text(
    json.dumps({"type": "user", "timestamp": "2026-12-01T10:00:00Z", "cwd": str(eq),
                "message": {"content": "picked up"}}) + "\n"
)

prs_file = t_root / "sw-prs.json"
prs_file.write_text(json.dumps([
    {"number": 101, "state": "open", "draft": True, "title": "WIP: seed-wip",
     "html_url": "https://example.test/pull/101", "updated_at": "2026-12-01T12:00:00Z",
     "head": {"ref": "claude/laptop/2026-12-01-seed-wip"}, "body": ""},
    {"number": 102, "state": "closed", "draft": False, "title": "seed-closed",
     "html_url": "https://example.test/pull/102", "updated_at": "2026-12-01T12:00:00Z",
     "head": {"ref": "claude/laptop/2026-12-01-seed-closed"}, "body": ""},
    {"number": 103, "state": "closed", "merged_at": "2026-12-01T13:00:00Z", "draft": False, "title": "seed-merged",
     "html_url": "https://example.test/pull/103", "updated_at": "2026-12-01T13:00:00Z",
     "head": {"ref": "claude/laptop/2026-12-01-seed-merged"}, "body": ""},
]))
os.environ["PICKUP_PRS"] = str(prs_file)


def listed_seeds(data):
    out = []
    for b in data["branches"]:
        s = b["seed"]
        if b["status"] != "open" or not s or b["sessions"] or b["worktree"] or m.seed_started(b):
            continue
        if m.BACKUP_NAME.search(b["name"]):
            continue
        out.append((b["name"], s["brief"], s["by"], s.get("from"), b["asked"], b["carried"], b["incoming"]))
    return out


full_data = m.collect(eq, fetch=False, seeds_only=False)
fast_data = m.collect(eq, fetch=False, seeds_only=True)
full_rows = listed_seeds(full_data)
fast_rows = listed_seeds(fast_data)
full_by = {b["name"]: b for b in full_data["branches"]}
fast_by = {b["name"]: b for b in fast_data["branches"]}
want_names = {
    "claude/laptop/2026-12-01-seed-plain",
    "claude/buildbox/2026-12-01-seed-remote",
    "claude/laptop/2026-12-01-seed-beside",
    "claude/laptop/2026-12-01-seed-multi",
    "claude/laptop/2026-12-01-seed-routed",
    "claude/laptop/2026-12-01-seed-carried",
    "claude/laptop/2026-12-01-seed-div",
}
eq_ok = (
    (full_rows == fast_rows)
    and ({r[0] for r in fast_rows} == want_names)
    and (fast_by["claude/laptop/2026-12-01-seed-onmain"]["status"] == "launched")
    and (fast_by["claude/laptop/2026-12-01-seed-carried"]["carried"]
         == full_by["claude/laptop/2026-12-01-seed-carried"]["carried"])
    and bool(fast_by["claude/laptop/2026-12-01-seed-carried"]["carried"])
    and (fast_by["claude/laptop/2026-12-01-seed-div"]["incoming"] == 1)
    and bool(fast_by["claude/laptop/2026-12-01-seed-twosess"]["sessions"])
)
# A top-level `main/` made a bare `rev-list main` ambiguous, so a Seeded-From seed skipped the on-main
# test: main is resolved as a revision, and the fast road and the listing stay what they were
plain_fast = m._collect_seed_candidates(eq, "main", m.worktrees(eq), None)[2]
(eq / "main").mkdir()
(eq / "main" / "x").write_text("x\n")
amb_fast = m._collect_seed_candidates(eq, "main", m.worktrees(eq), None)[2]
amb_rows = listed_seeds(m.collect(eq, fetch=False, seeds_only=True))
(eq / "main" / "x").unlink()
(eq / "main").rmdir()
if not plain_fast or sorted(amb_fast) != sorted(plain_fast) or amb_rows != full_rows:
    show("AMBIGUOUS-MAIN fast", sorted(amb_fast))
    show("AMBIGUOUS-MAIN listed", amb_rows)
    eq_ok = False


# A tip whose message is stored Latin-1 (an `encoding` header): for-each-ref prints its raw bytes,
# where `git log` re-encodes; the listing must not raise, and lists what the full road lists
def latin_commit(parent, files, msg):
    tree = g(eq, "rev-parse", commit_tree(eq, parent, files, "tmp") + "^{tree}")
    return subprocess.run(["git", "-C", str(eq), "-c", "i18n.commitEncoding=ISO-8859-1", "commit-tree", tree,
                           "-p", parent], input=msg, capture_output=True, env=git_env, check=True).stdout.decode().strip()


lat_work = latin_commit(main_sha, {"work.txt": "w\n"}, b"Work caf\xe9\n\nbody caf\xe9\n")
lat_seed = latin_commit(main_sha, {"docs/handoff/2026-12-01-seed-latin.md": "Task: latin\n"},
                        b"Seed: seed-latin\n\nPrompt:\n> do caf\xe9\n\nSeeded-By: demo/9aaaaaaa on laptop\n")
g(eq, "update-ref", "refs/heads/claude/laptop/2026-12-01-latin-work", lat_work)
g(eq, "update-ref", "refs/heads/claude/laptop/2026-12-01-seed-latin", lat_seed)
try:
    lat_full = listed_seeds(m.collect(eq, fetch=False, seeds_only=False))
    lat_fast = listed_seeds(m.collect(eq, fetch=False, seeds_only=True))
except UnicodeDecodeError as e:
    lat_full, lat_fast = None, repr(e)
g(eq, "update-ref", "-d", "refs/heads/claude/laptop/2026-12-01-latin-work")
g(eq, "update-ref", "-d", "refs/heads/claude/laptop/2026-12-01-seed-latin")
if lat_full != lat_fast or "claude/laptop/2026-12-01-seed-latin" not in {r[0] for r in lat_fast or []}:
    show("LATIN-1 full", lat_full)
    show("LATIN-1 fast", lat_fast)
    eq_ok = False

# A record that does not decode costs the survey, never the listing (as main's own guard has it)
for rec in ("launched", "carries", "carried"):
    f = eq / ".git" / "claude" / rec
    was = f.read_bytes() if f.exists() else None
    f.write_bytes((was or b"") + b"claude/laptop/caf\xe9 x\n")
    try:
        got = {r[0] for r in listed_seeds(m.collect(eq, fetch=False, seeds_only=True))}
    except UnicodeDecodeError as e:
        got = {repr(e)}
    if not want_names <= got:
        show(f"BAD-RECORD {rec}", sorted(got))
        eq_ok = False
    if was is None:
        f.unlink()
    else:
        f.write_bytes(was)

# log.showSignature prints gpg's words into `git log`'s stdout: the filter still sees a landed brief. A stand-in
# gpg answers for a commit carrying a made-up signature, so the case needs no key
sig_brief = "docs/handoff/2026-12-01-seed-signed.md"
plain_sig = commit_tree(eq, main_sha, {sig_brief: "Task: signed\n"}, "Land signed\n")
head, _, msg = g(eq, "cat-file", "commit", plain_sig).partition("\n\n")
c_signed = g(eq, "hash-object", "-t", "commit", "-w", "--stdin",
             inp=f"{head}\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----\n\n{msg}\n")
c_sseed = commit_tree(eq, main_sha, {sig_brief: "Task: signed\n"}, seed_msg("seed-signed", "landed by a signed commit"))
# …beside a seed whose brief never landed: a filter that failed would answer both names
c_unl = commit_tree(eq, main_sha, {"docs/handoff/2026-12-01-seed-unlanded.md": "Task: unlanded\n"},
                    seed_msg("seed-unlanded", "not on the target"))
gpg = t_root / "sw-gpg"
gpg.write_text("#!/bin/sh\necho 'gpg: Good signature' >&2\necho '[GNUPG:] GOODSIG 0 x'\n")
gpg.chmod(0o755)
sn = "claude/laptop/2026-12-01-seed-signed"
un = "claude/laptop/2026-12-01-seed-unlanded"
g(eq, "update-ref", f"refs/heads/{sn}", c_sseed)
g(eq, "update-ref", f"refs/heads/{un}", c_unl)
g(eq, "config", "gpg.program", str(gpg))
g(eq, "config", "log.showSignature", "true")
import branches
real_target = branches.target
branches.target = lambda *a, **k: c_signed
shown = subprocess.run(["git", "-C", str(eq), "log", "-1", "--format=", c_signed], capture_output=True, text=True).stdout
s_loc, s_rem, s_fast, s_names, _ = m._collect_seed_candidates(eq, "main", m.worktrees(eq), lambda n: n in (sn, un))
s_need = m._seed_survey_names(eq, "main", s_names, s_loc, s_rem, s_fast)
g(eq, "config", "--unset", "log.showSignature")
# …and log.diffMerges=off hides no brief that reached the target in a merge commit's own tree
c_merge = g(eq, "commit-tree", c_signed + "^{tree}", "-p", main_sha, "-p", feat, "-m", "Merge, adding the brief")
g(eq, "config", "log.diffMerges", "off")
branches.target = lambda *a, **k: c_merge
m_need = m._seed_survey_names(eq, "main", s_names, s_loc, s_rem, s_fast)
g(eq, "config", "--unset", "log.diffMerges")
branches.target = real_target
if m_need != [sn]:
    print("DIFF-MERGES:", m_need, file=sys.stderr)
    eq_ok = False
g(eq, "config", "--unset", "gpg.program")
g(eq, "update-ref", "-d", f"refs/heads/{sn}")
g(eq, "update-ref", "-d", f"refs/heads/{un}")
if "gpg:" not in shown or s_names != [sn, un] or s_need != [sn]:
    print("SIGNED:", repr(shown), s_names, s_need, file=sys.stderr)
    eq_ok = False

# log.showRoot=false prints no path for a root commit: a brief the target holds from its root alone, deleted by an
# unpushed commit on local main and put back unchanged by a seed on that commit, is launched all the same
rt = t_root / "sw-root"
rt_brief = "docs/handoff/2026-12-01-seed-root.md"
g(t_root, "init", "-q", "--bare", str(t_root / "sw-root.git"))
g(t_root, "init", "-q", "-b", "main", str(rt))
(rt / "docs" / "handoff").mkdir(parents=True)
(rt / rt_brief).write_text("Task: root\n")
g(rt, "add", "-A")
g(rt, "commit", "-qm", "init, with the brief")
g(rt, "remote", "add", "origin", str(t_root / "sw-root.git"))
g(rt, "push", "-q", "origin", "main")
g(rt, "rm", "-q", rt_brief)
g(rt, "commit", "-qm", "drop the brief, unpushed")
rt_main = g(rt, "rev-parse", "main")
for topic in ("seed-root", "seed-new"):
    g(rt, "update-ref", f"refs/heads/claude/laptop/2026-12-01-{topic}",
      commit_tree(rt, rt_main, {f"docs/handoff/2026-12-01-{topic}.md": f"Task: {topic[5:]}\n"}, seed_msg(topic, "do it")))
g(rt, "config", "log.showRoot", "false")
rt_full = listed_seeds(m.collect(rt, fetch=False, seeds_only=False))
rt_fast = listed_seeds(m.collect(rt, fetch=False, seeds_only=True))
if rt_full != rt_fast or [r[0] for r in rt_fast] != ["claude/laptop/2026-12-01-seed-new"]:
    show("SHOW-ROOT full", rt_full)
    show("SHOW-ROOT fast", rt_fast)
    eq_ok = False

# A ref whose object is gone fails the one read: the other namespace's seeds are still listed, stderr says so
# (a local side unread adds that a seed continued here may read as not started), stdout calls the list partial and the exit
# is 3, for a caller that drops stderr (seeds-unread-reads-empty, 2026-12-23). --open starts nothing past an unread local side
# (a ref whose object is missing fails git's read; an empty or garbage file is skipped with a warning and exit 0)
for side, keeps, torn in [(*s, c) for s in (("refs/heads", "claude/buildbox/2026-12-01-seed-remote"),
                                            ("refs/remotes/origin", "claude/laptop/2026-12-01-seed-beside"))
                          for c in ("1" * 40 + "\n", "", "garbage\n")]:
    bad = eq / ".git" / side / "claude" / "laptop" / "2026-12-01-broken"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_text(torn)
    r = subprocess.run([sys.executable, pickup_path, "seeds", "--repo", str(eq), "--no-fetch"],
                       capture_output=True, text=True, env=dict(os.environ))
    o = subprocess.run([sys.executable, pickup_path, "seeds", "--open", "--dry-run", "--repo", str(eq), "--no-fetch"],
                       capture_output=True, text=True, env=dict(os.environ))
    name = "local" if side == "refs/heads" else "origin"
    started = "starts nothing here" not in o.stdout
    if (o.returncode != 3 or started != (name == "origin") or f"partial: {eq.name}'s {name} claude/* refs did not read" not in r.stdout):
        show(f"BROKEN-REF OPEN {side} {torn[:8]!r} rc={o.returncode}", (o.stdout + o.stderr).splitlines())
        eq_ok = False
    bad.unlink()
    if (r.returncode != 3 or keeps not in r.stdout or f"{side}/claude/ did not read" not in r.stderr
            or ("already continued here" in r.stderr) != (side == "refs/heads")):
        show(f"BROKEN-REF {side} {torn[:8]!r} rc={r.returncode}", (r.stdout + r.stderr).splitlines())
        eq_ok = False

# git says [gone] of an upstream that does not read too: with origin unread, a local seed that tracks its broken copy is
# listed, not dropped, with no start line, and --open leaves it alone; with origin read, a seed whose copy is gone stays unlisted
tr_name = "claude/laptop/2026-12-01-seed-gone"
for torn in ("1" * 40 + "\n", "", "garbage\n", None):
    bad = eq / ".git" / "refs" / "remotes" / "origin" / tr_name
    if torn is not None:
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text(torn)
    r, o = (subprocess.run([sys.executable, pickup_path, "seeds", *more, "--repo", str(eq), "--no-fetch"],
                           capture_output=True, text=True, env=dict(os.environ)) for more in ((), ("--open", "--dry-run")))
    if torn is not None:
        bad.unlink()
    said = [x.stdout.partition(tr_name)[2].split("\nseed ")[0] for x in (r, o)]
    if torn is None:
        good = r.returncode == 0 and tr_name not in r.stdout + o.stdout
    else:
        good = r.returncode == o.returncode == 3 and all("do not start it yet: origin's copy" in s and "start it: " not in s for s in said)
    if not good:
        show(f"TRACKS-BROKEN {torn!r} rc={r.returncode},{o.returncode}", (r.stdout + r.stderr + o.stdout + o.stderr).splitlines())
        eq_ok = False

# with no seed on the side that read, the verb never says "no seed waiting", and --open reaches no start
none = t_root / "sw-none"
g(t_root, "init", "-q", "-b", "main", str(none))
g(none, "commit", "-q", "--allow-empty", "-m", "init")
bad = none / ".git" / "refs" / "heads" / "claude" / "laptop" / "2026-12-01-broken"
bad.parent.mkdir(parents=True)
bad.write_text("1" * 40 + "\n")
r = subprocess.run([sys.executable, pickup_path, "seeds", "--repo", str(none), "--no-fetch"],
                   capture_output=True, text=True, env=dict(os.environ))
if r.returncode != 3 or "no seed waiting" in r.stdout or "partial: sw-none's local" not in r.stdout:
    show(f"BROKEN-REF EMPTY rc={r.returncode}", (r.stdout + r.stderr).splitlines())
    eq_ok = False
real_start, real_err, calls = m.start_seed, m._collect_seed_candidates, []
m.start_seed = lambda *a, **k: calls.append(a[1]["name"])
opened = types.SimpleNamespace(mine=False, open=True, no_fetch=True, dry_run=True)
for unread, starts in (([], True), (["local"], False)):
    m._collect_seed_candidates = lambda *a, **k: (*real_err(*a, **k)[:4], unread)
    calls.clear()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            m.cmd_seeds([eq], {"id": None}, opened)
    except m.Stop as e:
        if starts or e.code != 3:
            print("SEEDS-OPEN STOP:", e, file=sys.stderr)
            eq_ok = False
    if bool(calls) != starts:
        print("SEEDS-OPEN:", unread, calls, file=sys.stderr)
        eq_ok = False
m.start_seed, m._collect_seed_candidates = real_start, real_err

# `dispatchable` trusts collect's snapshot for a printed listing alone: a start asks git about a branch gone since
gone = dict(fast_by["claude/laptop/2026-12-01-seed-plain"], name="claude/laptop/2026-12-01-seed-vanished",
            seed={"brief": "docs/handoff/2026-12-01-seed-vanished.md", "by": "x"})
real_takes = m.dispatch_takes
m.dispatch_takes = lambda top: eq
if m.dispatchable(eq, gone) is not None or m.dispatchable(eq, gone, primary=eq) != (eq, True):
    print("STALE-START:", m.dispatchable(eq, gone), m.dispatchable(eq, gone, primary=eq), file=sys.stderr)
    eq_ok = False
m.dispatch_takes = real_takes

# Part B: 1,150+ claude/* refs (1,100 non-seed + 50 idle seeds + 10 backups) answers well under 10 s
many = t_root / "sw-many"
many_o = t_root / "sw-many.git"
(many / ".claude").mkdir(parents=True)
g(t_root, "init", "-q", "--bare", str(many_o))
g(many, "init", "-q", "-b", "main")
(many / ".claude" / "workflow.json").write_text('{"checkpoint": true, "main": "main"}\n')
g(many, "add", "-A")
g(many, "commit", "-qm", "init")
g(many, "remote", "add", "origin", str(many_o))
g(many, "push", "-q", "origin", "main")
m_main = g(many, "rev-parse", "main")
m_work = commit_tree(many, m_main, {"f.txt": "work\n"}, "Work on item\n\nPrompt:\n> work\n")
# Build 50 distinct idle seed commits + 1,100 non-seed refs + 10 backups via fast-import + update-ref
fi_lines = []
want_many = set()
updates = []
for i in range(1100):
    pfx = "refs/heads" if i % 2 == 0 else "refs/remotes/origin"
    updates.append(f"update {pfx}/claude/laptop/2026-11-01-work-{i:04d} {m_work}")
for i in range(50):
    topic = f"seed-item-{i:02d}"
    br = f"claude/laptop/2026-12-01-{topic}"
    want_many.add(br)
    msg = seed_msg(topic, f"do item {i}").encode()
    body = f"Task: item {i}\n".encode()
    ref_main = f"refs/heads/{br}" if i % 3 == 0 else f"refs/remotes/origin/{br}"
    fi_lines.append(
        f"commit {ref_main}\n"
        f"mark :{i + 1}\n"
        f"committer Test <t@example.com> {old_ts} +0000\n"
        f"data {len(msg)}\n{msg.decode()}\n"
        f"from {m_main}\n"
        f"M 100644 inline docs/handoff/2026-12-01-{topic}.md\n"
        f"data {len(body)}\n{body.decode()}\n"
    )
    if i % 3 == 0:
        fi_lines.append(f"reset refs/remotes/origin/{br}\nfrom :{i + 1}\n")
    if i < 10:
        fi_lines.append(f"reset refs/heads/{br}-prerebase\nfrom :{i + 1}\n")
g(many, "fast-import", "--quiet", inp="".join(fi_lines))
g(many, "update-ref", "--stdin", inp="\n".join(updates) + "\n")
empty_prs = t_root / "sw-empty-prs.json"
empty_prs.write_text("[]\n")
cli_env = dict(os.environ, PICKUP_PRS=str(empty_prs))

t0 = time.monotonic()
res = subprocess.run([sys.executable, pickup_path, "seeds", "--repo", str(many), "--no-fetch"],
                     capture_output=True, text=True, env=cli_env)
elapsed = time.monotonic() - t0
got_cli = {line.split(" · ", 1)[1].split(" in ", 1)[0]
           for line in res.stdout.splitlines() if line.startswith("seed ")}

seen = []
real_bi = m.branch_info
m.branch_info = lambda root, main, name, *a, **k: (seen.append(name), real_bi(root, main, name, *a, **k))[1]
os.environ["PICKUP_PRS"] = str(empty_prs)
m.collect(many, fetch=False, seeds_only=True)
m.branch_info = real_bi

print(eq_ok, res.returncode == 0, elapsed < 10.0, got_cli == want_many, set(seen) == want_many, f"{elapsed:.2f}s")
if not (eq_ok and res.returncode == 0 and elapsed < 10.0 and got_cli == want_many and set(seen) == want_many):
    show("FULL", full_rows)
    show("FAST", fast_rows)
    print("CLI_RC:", res.returncode, "ELAPSED:", elapsed, "DIFF:", got_cli ^ want_many, file=sys.stderr)
    print("SEEN_DIFF:", set(seen) ^ want_many, file=sys.stderr)
PY
sw_out="$(python3 "$T/seeds_walk.py" "$B/pickup" "$T" 2>&1)"
check "$(printf '%s\n' "$sw_out" | tail -1 | awk '{print $1, $2, $3, $4, $5}')" "True True True True True" \
  "seeds-walk-cost: exact equivalence on every seed shape/exclusion, and 1,177 refs under 10 s ($(printf '%s\n' "$sw_out" | tail -1 | awk '{print $6}'))"
[ "$(printf '%s\n' "$sw_out" | tail -1 | awk '{print $1, $2, $3, $4, $5}')" = "True True True True True" ] || printf '%s\n' "$sw_out" | python3 -c 'import sys
for line in sys.stdin: print("         | " + line.rstrip("\n")[:600])'

echo "named-by S1 (docs/pickup-named-by-redo-2026-12-22.md): single-tip document diff reader"
cat > "$T/named_by.py" <<'PY'
import importlib.machinery, importlib.util, os, subprocess, sys, time
from pathlib import Path
pickup_path, t_root = sys.argv[1], Path(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("pk_nb", pickup_path)
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pk_nb", loader)); loader.exec_module(m)
repo = t_root / "nb-repo"; repo.mkdir()
g = lambda *a, inp=None, env=None: subprocess.run(
    [b"git", b"-C", os.fsencode(repo), *[x if isinstance(x, bytes) else x.encode() for x in a]],
    input=inp, capture_output=True, env=env, check=True).stdout
g("init", "-q", "-b", "main")
(repo / ".git/info").mkdir(exist_ok=True); (repo / ".git/info/attributes").write_text("*.md diff=md\n")   # git reads no attribute from a bare commit
TAIL, FULL = "2026-10-07-alpha-more", "claude/laptop/2026-10-07-alpha-more"
needle, bad, dl = m.named_by_needle(TAIL), [], lambda s=5.0: time.monotonic() + s
def commit(parent, files, drop=()):
    idx = repo / ".git" / "nb-idx"; idx.unlink(missing_ok=True); env = dict(os.environ, GIT_INDEX_FILE=str(idx))
    if parent: g("read-tree", parent, env=env)
    for rel in drop: g("update-index", "--force-remove", rel, env=env)
    for rel, spec in files.items():
        mode, data = spec if isinstance(spec, tuple) else (b"100644", spec)
        blob = g("hash-object", "-w", "--stdin", inp=data if isinstance(data, bytes) else data.encode()).strip()
        g("update-index", "--add", "--cacheinfo", mode + b"," + blob + b"," + (rel if isinstance(rel, bytes) else rel.encode()), env=env)
    tree = g("write-tree", env=env).strip(); idx.unlink(missing_ok=True)
    return g("commit-tree", tree, "-m", "c", *(["-p", parent] if parent else [])).strip().decode()
multi = "".join(f"line {i}\n" for i in range(1, 41))
main_sha = commit(None, {"docs/inherited.md": f"top\n{TAIL}\nend\n", "docs/old.md": f"head\n{TAIL}\ntail\n", "docs/multi.md": multi})
g("update-ref", "refs/heads/main", main_sha)
m_lines = multi.splitlines(True); m_lines[1:2] = ["a\n", "b\n", "c\n"]; m_lines[35] = f"hit {TAIL}\n"
pad = ("x" * 63 + "\n") * 17000
cases = [
    ("replay-full", commit(main_sha, {"docs/record/beta-slots-2026-10-13.md": f"# Beta\nalpha-more\n\nfrom `{FULL}`, redone\n\n`{TAIL}`\n"}), ("docs/record/beta-slots-2026-10-13.md", 4)),
    ("bare-tail", commit(main_sha, {"docs/record/bare.md": f"intro\nThe `{TAIL}` work\n\nlater {FULL}\n"}), ("docs/record/bare.md", 2)),
    ("handoff", commit(main_sha, {"docs/handoff/2026-10-13-beta.md": f"Task: check\nref `{TAIL}`\n"}), ("docs/handoff/2026-10-13-beta.md", 2)),
    ("top-doc", commit(main_sha, {"docs/top.md": f"see docs/handoff/{TAIL}.md\n"}), ("docs/top.md", 1)),
    ("non-doc", commit(main_sha, {"README.md": f"{TAIL}\n", "docs/note.txt": f"{TAIL}\n", "sub/docs/a.md": f"{TAIL}\n"}), None),
    ("inherited", commit(main_sha, {"docs/inherited.md": f"top\n{TAIL}\nend\nmore\n"}), None),
    ("deleted", commit(main_sha, {"docs/inherited.md": "top\nend\n"}, drop=("docs/old.md",)), None),
    ("binary+sym", commit(main_sha, {"docs/bin.md": b"\x00\x01 " + TAIL.encode() + b"\n", "docs/sym.md": (b"120000", TAIL.encode())}), None),
    ("longer+case", commit(main_sha, {"docs/long.md": f"{TAIL}-extra\n{TAIL}2\n{TAIL}_v2\nx{TAIL}\n{TAIL.upper()}\n"}), None),
    ("later-hunk", commit(main_sha, {"docs/multi.md": "".join(m_lines)}), ("docs/multi.md", 36)),
    ("move-hostile", commit(main_sha, {"docs/moved.md": f"head\n{TAIL}\ntail\n"}, drop=("docs/old.md",)), ("docs/moved.md", 2)),
    ("legacy-bytes", commit(main_sha, {"docs/legacy.md": b"caf\xe9\n\xcf\xf0\xe8\xe2\xe5\xf2 " + TAIL.encode() + b"\n"}), ("docs/legacy.md", 2)),
    ("unsafe-only", commit(main_sha, {"docs/has space.md": f"{TAIL}\n", "docs/a\tb.md": f"{TAIL}\n", b"docs/bad\xff.md": f"{TAIL}\n"}), None),
    ("unsafe-skip", commit(main_sha, {"docs/00 has space.md": f"{TAIL}\n", "docs/01-ok.md": f"{TAIL}\n"}), ("docs/01-ok.md", 1)),
    ("forged-hdr", commit(main_sha, {"docs/forged.md": f"++ b/docs/fake.md\n+++ b/docs/fake.md\n@@ -0,0 +1 @@\n{TAIL}\n"}), ("docs/forged.md", 4)),
    ("orphan-fail", commit(None, {"docs/orphan.md": f"{TAIL}\n"}), None), ("bad-ref", "no-such-ref", None), ("dash-ref", "-bad", None), ("unsafe-ref", "bad ref\x1b", None),
    ("overflow-late", commit(main_sha, {"docs/big-late.md": pad + f"{TAIL}\n"}), None), ("overflow-early", commit(main_sha, {"docs/big-early.md": f"head\n{TAIL}\n" + pad}), ("docs/big-early.md", 2)),
    ("order-first", commit(main_sha, {"docs/a.md": f"{TAIL}\n", "docs/z.md": f"{TAIL}\n"}), ("docs/a.md", 1)),
]
assert b"docs/bad\xff.md" in g("ls-tree", "-r", "-z", "--name-only", dict((n, c) for n, c, _ in cases)["unsafe-only"]).split(b"\x00")
order_file = t_root / "nb-order"; order_file.write_text("docs/z.md\ndocs/a.md\n")
for k, v in [("diff.renames", "copies"), ("diff.renameLimit", "1"), ("diff.context", "10"), ("diff.interHunkContext", "10"), ("diff.noprefix", "true"),
             ("diff.mnemonicPrefix", "true"), ("color.diff", "always"), ("diff.external", "/bin/false"), ("diff.md.textconv", "/bin/false"), ("core.quotepath", "false"),
             ("diff.orderFile", str(order_file))]: g("config", k, v)
os.environ["GIT_DIFF_OPTS"] = "-U10 --stat"; os.environ["GIT_LITERAL_PATHSPECS"] = "1"
eq = lambda n, got, want: bad.append(f"{n}: {got!r} != {want!r}") if got != want else None
for u in ("fix", "alpha-more", "2026-10-07-", "2026-10-7-a", "x2026-10-07-a"): eq(f"undated-{u}", m.named_by_needle(u), None)
# only the timeout cases are about time: a loaded runner must not decide the others
for label, tip, want in cases: eq(label, m.named_by_in_diff(repo, "main", tip, needle, dl(20), call_seconds=20), want)
g("config", "diff.orderFile", "/nonexistent/orderfile")
eq("missing-orderfile", m.named_by_in_diff(repo, "main", cases[0][1], needle, dl(20), call_seconds=20), cases[0][2])
eq("expired", m.named_by_in_diff(repo, "main", cases[0][1], needle, time.monotonic() - 1), None)
stub = t_root / "nb-bin"; stub.mkdir(); (stub / "git").write_text("#!/bin/sh\nif [ -n \"$NB_EARLY\" ]; then printf 'diff --git a/docs/h.md b/docs/h.md\\n+++ b/docs/h.md\\n@@ -0,0 +1 @@\\n>%s\\n' \"$NB_EARLY\"; fi\nsleep 30\n"); (stub / "git").chmod(0o755)
old_path = os.environ["PATH"]; os.environ["PATH"] = f"{stub}:{old_path}"
t0 = time.monotonic(); eq("timeout", m.named_by_in_diff(repo, "main", cases[0][1], needle, dl(20), call_seconds=0.15), None); eq("timeout-fast", time.monotonic() - t0 < 10, True)
t0 = time.monotonic(); eq("deadline", m.named_by_in_diff(repo, "main", cases[0][1], needle, dl(0.15), call_seconds=20), None); eq("deadline-fast", time.monotonic() - t0 < 10, True)
os.environ["NB_EARLY"] = TAIL; t0 = time.monotonic(); eq("early-before-hang", m.named_by_in_diff(repo, "main", cases[0][1], needle, dl(20), call_seconds=20), ("docs/h.md", 1)); eq("early-fast", time.monotonic() - t0 < 10, True)
os.environ["PATH"] = old_path; os.environ.pop("NB_EARLY", None); os.environ.pop("GIT_DIFF_OPTS", None); os.environ.pop("GIT_LITERAL_PATHSPECS", None)
print("OK" if not bad else "FAIL: " + "; ".join(bad))
PY
nb_out="$(python3 "$T/named_by.py" "$B/pickup" "$T" 2>&1)"
check "$nb_out" "OK" "named-by S1: replay, docs/handoff/top, inheritance, deletion, binary, bounds, hunks, move, legacy, unsafe, fail, timeout, overflow, undated, orderfile, literal-pathspecs"

echo "named-by S2 (docs/pickup-named-by-redo-2026-12-22.md): show, JSON, ordering, fallbacks, bounds"
cat > "$T/named_by_s2.py" <<'PY'
import importlib.machinery, importlib.util, json, os, subprocess, sys, time
from pathlib import Path
pickup_path, t_root = sys.argv[1], Path(sys.argv[2])
loader = importlib.machinery.SourceFileLoader("pk_nb2", pickup_path)
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("pk_nb2", loader)); loader.exec_module(m)
bad, eq = [], lambda n, got, want: bad.append(f"{n}: {got!r} != {want!r}") if got != want else None
orig, repo = t_root / "nb2-orig.git", t_root / "nb2-repo"
orig.mkdir(); repo.mkdir(); (repo / ".claude").mkdir(); (repo / ".claude/workflow.json").write_text('{"checkpoint":true,"main":"main"}\n')
g = lambda d, *a, inp=None, env=None: subprocess.run(["git", "-C", str(d), *a], input=inp, capture_output=True, env=env, check=True).stdout
g(orig, "init", "-q", "--bare", "-b", "main"); g(repo, "init", "-q", "-b", "main"); g(repo, "remote", "add", "origin", str(orig))
def mkcommit(d, parent, files, ts=1790000000):
    idx = d / ".git" / "nb2-idx"; idx.unlink(missing_ok=True)
    env = dict(os.environ, GIT_INDEX_FILE=str(idx), GIT_AUTHOR_DATE=f"{ts} +0000", GIT_COMMITTER_DATE=f"{ts} +0000")
    if parent: g(d, "read-tree", parent, env=env)
    for rel, data in files.items():
        blob = g(d, "hash-object", "-w", "--stdin", inp=data.encode()).strip().decode()
        g(d, "update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}", env=env)
    tree = g(d, "write-tree", env=env).strip().decode(); idx.unlink(missing_ok=True)
    return g(d, "commit-tree", tree, "-m", "c", *(["-p", parent] if parent else []), env=env).strip().decode()
T_A, B_A = "2026-10-07-alpha-more", "claude/laptop/2026-10-07-alpha-more"
T_B, B_B = "2026-10-13-beta-slots", "claude/laptop/2026-10-13-beta-slots"
B_REM, B_BEH, B_DIVL, B_DIVR = "claude/buildbox/2026-10-12-rem-only", "claude/laptop/2026-10-11-behind", "claude/laptop/2026-10-10-div-loc", "claude/laptop/2026-10-10-div-rem"
B_LOC, B_MISS, B_MERGED, B_CLOSED = "claude/laptop/2026-10-09-local-only", "claude/laptop/2026-10-08-unmentioned", "claude/laptop/2026-10-14-merged", "claude/laptop/2026-10-14-closed"
B_TIE1, B_TIE2, B_INMAIN, B_ORIGBASE, B_UNDATED = "claude/a/2026-10-11-tie", "claude/b/2026-10-11-tie", "claude/laptop/2026-10-11-inmain", "claude/laptop/2026-10-11-origbase", "claude/laptop/undated"
m0 = mkcommit(repo, None, {".claude/workflow.json": '{"checkpoint":true,"main":"main"}\n', "README.md": "init\n"}, 1790000000)
m1 = mkcommit(repo, m0, {"docs/already.md": f"landed {T_A}\n"}, 1790000050)
g(repo, "update-ref", "refs/heads/main", m0); g(repo, "update-ref", "refs/remotes/origin/main", m1)
beh0 = mkcommit(repo, m1, {"a.txt": "base\n"}, 1790001100)
for ref, sha in [(f"refs/heads/{B_A}", mkcommit(repo, m1, {"docs/a.md": f"self {T_A}\npeer {T_B}\n"}, 1790001000)),
                 (f"refs/heads/{B_B}", mkcommit(repo, m1, {"docs/record/beta.md": f"line1\nfrom `{B_A}`\n"}, 1790002000)),
                 (f"refs/remotes/origin/{B_REM}", mkcommit(repo, m1, {"docs/rem.md": f"ref {T_A}\n"}, 1790001900)),
                 (f"refs/heads/{B_BEH}", beh0), (f"refs/remotes/origin/{B_BEH}", mkcommit(repo, beh0, {"docs/beh.md": f"see {T_A}\n"}, 1790001800)),
                 (f"refs/heads/{B_DIVL}", mkcommit(repo, m1, {"docs/divl.md": f"local {T_A}\n"}, 1790001700)), (f"refs/remotes/origin/{B_DIVL}", mkcommit(repo, m1, {"x.txt": "orig\n"}, 1790001750)),
                 (f"refs/heads/{B_DIVR}", mkcommit(repo, m1, {"y.txt": "loc\n"}, 1790001600)), (f"refs/remotes/origin/{B_DIVR}", mkcommit(repo, m1, {"docs/divr.md": f"orig {T_A}\n"}, 1790001650)),
                 (f"refs/heads/{B_LOC}", mkcommit(repo, m1, {"docs/loc.md": f"local {T_A}\nand 2026-10-14-merged\n"}, 1790001500)),
                 (f"refs/heads/{B_MISS}", mkcommit(repo, m1, {"z.txt": "nothing\n"}, 1790001400)), (f"refs/heads/{B_MERGED}", mkcommit(repo, m1, {"docs/m.md": f"{T_A}\n"}, 1790009000)),
                 (f"refs/heads/{B_CLOSED}", mkcommit(repo, m1, {"docs/c.md": f"{T_A}\n"}, 1790008000)), (f"refs/heads/{B_TIE1}", mkcommit(repo, m1, {"docs/t1.md": f"{T_A}\n"}, 1790001550)),
                 (f"refs/heads/{B_TIE2}", mkcommit(repo, m1, {"docs/t2.md": f"{T_A}\n"}, 1790001550)), (f"refs/heads/{B_INMAIN}", m0),
                 (f"refs/heads/{B_ORIGBASE}", mkcommit(repo, m1, {"other.txt": "no doc\n"}, 1790009500)), (f"refs/heads/{B_UNDATED}", mkcommit(repo, m1, {"u.txt": "u\n"}, 1790001300))]:
    g(repo, "update-ref", ref, sha)
prs = t_root / "nb2-prs.json"
prs.write_text(json.dumps([
    {"number": 10, "state": "open", "draft": False, "title": "rem", "html_url": "https://example.test/pull/10", "updated_at": "2026-10-12T00:00:00Z", "head": {"ref": B_REM}, "body": ""},
    {"number": 11, "state": "closed", "merged_at": "2026-10-14T00:00:00Z", "title": "m", "html_url": "https://example.test/pull/11", "updated_at": "2026-10-14T00:00:00Z", "head": {"ref": B_MERGED}, "body": ""},
    {"number": 12, "state": "closed", "title": "c", "html_url": "https://example.test/pull/12", "updated_at": "2026-10-14T00:00:00Z", "head": {"ref": B_CLOSED}, "body": ""},
]))
wide = t_root / "nb-wide.py"
def run_pk(*args, repo_dir=repo, prs_file=prs):
    env = dict(os.environ, PICKUP_PRS=str(prs_file)) if prs_file else {k: v for k, v in os.environ.items() if k != "PICKUP_PRS"}
    return subprocess.run(["python3", str(wide), pickup_path, *args, "--repo", str(repo_dir), "--no-fetch"], capture_output=True, text=True, env=env)
r_show, r_json = run_pk("show", B_A), run_pk("show", B_A, "--json")
eq("show-json-rc", (r_show.returncode, r_json.returncode), (0, 0))
j_a = json.loads(r_json.stdout)["branch"]["named_by"]
eq("json-order-and-cap3", j_a, [{"branch": B_REM, "file": "docs/rem.md", "line": 1}, {"branch": B_B, "file": "docs/record/beta.md", "line": 2}, {"branch": B_BEH, "file": "docs/beh.md", "line": 1}])
for h in j_a: eq(f"human-hit-{h['branch']}", f"  ⚠ named by {h['branch']} ({h['file']}:{h['line']})" in r_show.stdout, True)
eq("human-above-where", 0 <= r_show.stdout.find("⚠ named by") < r_show.stdout.find("  where     "), True)
eq("mutual", json.loads(run_pk("show", B_B, "--json").stdout)["branch"]["named_by"], [{"branch": B_A, "file": "docs/a.md", "line": 2}])
eq("miss-human", "⚠ named by" in run_pk("show", B_MISS).stdout, False)
eq("miss-json", json.loads(run_pk("show", B_MISS, "--json").stdout)["branch"]["named_by"], [])
eq("undated-json", json.loads(run_pk("show", B_UNDATED, "--json").stdout)["branch"]["named_by"], [])
eq("launched-independent", json.loads(run_pk("show", B_MERGED, "--json").stdout)["branch"]["named_by"], [{"branch": B_LOC, "file": "docs/loc.md", "line": 2}])
brief = t_root / "nb2-brief.md"; brief.write_text("# Seed\nTask: test silence\n")
r_rev, r_lst, r_sd = run_pk("review", B_A), run_pk("list"), run_pk("seed", "nb2-quiet", "--file", str(brief), "--dry-run")
eq("review-list-seed-silent", ([r.returncode for r in (r_rev, r_lst, r_sd)], "would seed " in r_sd.stdout, any("⚠ named by" in r.stdout + r.stderr for r in (r_rev, r_lst, r_sd))), ([0, 0, 0], True, False))
eq("list-json-silent", all("named_by" not in x for x in json.loads(run_pk("list", "--json").stdout)["repos"][0]["branches"]), True)
r2 = t_root / "nb2-trunk"; r2.mkdir(); (r2 / ".claude").mkdir(); (r2 / ".claude/workflow.json").write_text('{"main":"trunk"}\n'); g(r2, "init", "-q", "-b", "trunk")
tm0 = mkcommit(r2, None, {".claude/workflow.json": '{"main":"trunk"}\n'}, 1790000000); g(r2, "update-ref", "refs/heads/trunk", tm0)
g(r2, "update-ref", f"refs/heads/{B_A}", mkcommit(r2, tm0, {"a.txt": "a\n"}, 1790001000))
g(r2, "update-ref", f"refs/heads/{B_B}", mkcommit(r2, tm0, {"docs/tr.md": f"trunk {T_A}\n"}, 1790002000))
eq("trunk-fallback", json.loads(run_pk("show", B_A, "--json", repo_dir=r2, prs_file=None).stdout)["branch"]["named_by"], [{"branch": B_B, "file": "docs/tr.md", "line": 1}])
old_prs, now, calls, real_mono, real_diff, real_base = os.environ.get("PICKUP_PRS"), [1000.0], [], m.time.monotonic, m.named_by_in_diff, m._named_by_base
try:
    os.environ["PICKUP_PRS"] = str(prs); data = m.collect(repo, fetch=False); by = {x["name"]: x for x in data["branches"]}
    eq("all-refs-and-ties", [(h["branch"], h["file"], h["line"]) for h in m.named_by(repo, "main", by[B_A], data["branches"], budget=120, call_seconds=20, max_hits=20)],
       [(B_REM, "docs/rem.md", 1), (B_B, "docs/record/beta.md", 2), (B_BEH, "docs/beh.md", 1), (B_DIVL, "docs/divl.md", 1),
        (B_TIE1, "docs/t1.md", 1), (B_TIE2, "docs/t2.md", 1), (B_LOC, "docs/loc.md", 1)])
    m.time.monotonic = lambda: now[0]; m._named_by_base = lambda *a, **k: "refs/heads/trunk"  # its wait keeps the real clock
    b0 = {"name": B_A, "date": "2026-10-07", "topic": "alpha-more", "status": "open"}
    mk = lambda i, t, pr=None, st="open": {"name": f"claude/laptop/2026-10-10-c{i:03d}", "status": st, "time": t, "pr": pr, "local": True, "remote": False, "incoming": 0, "unpushed": 0}
    old_pr = {"name": "claude/laptop/2026-10-09-old-pr", "status": "open", "time": 1790000000 - 86400, "pr": {"state": "open"}, "local": True, "remote": False, "incoming": 0, "unpushed": 0}
    crowd = [mk(i, 1790000000 - i) for i in range(125)] + [old_pr, {"name": "claude/laptop/2026-10-10-bad name", "status": "open", "time": 1799999999, "pr": {"state": "open"}, "local": True, "remote": False, "incoming": 0, "unpushed": 0}]
    m.named_by_in_diff = lambda root, base, tip, needle, deadline, call_seconds=0.5: (calls.append(tip), ("docs/old.md", 7) if tip.endswith("old-pr") else None)[1]
    h_crowd = m.named_by(r2, "trunk", b0, crowd)
    eq("crowd-120-and-24h-pr", (len(calls), calls[:1], h_crowd), (120, [f"refs/heads/{old_pr['name']}"], [{"branch": old_pr["name"], "file": "docs/old.md", "line": 7}]))
    calls.clear(); m.named_by_in_diff = lambda root, base, tip, needle, deadline, call_seconds=0.5: (calls.append(tip), ("docs/h.md", len(calls)))[1]
    eq("third-hit-stop", (len(m.named_by(r2, "trunk", b0, [mk(i, 1790000000 - i) for i in range(10)])), len(calls)), (3, 3))
    calls.clear(); now[0] = 1000.0
    def slow_reader(root, base, tip, needle, deadline, call_seconds=0.5):
        calls.append(tip); now[0] += 4.5; return ("docs/s.md", len(calls)) if len(calls) in (1, 3) else None
    m.named_by_in_diff = slow_reader
    eq("deadline-keeps-completed", (len(m.named_by(r2, "trunk", b0, [mk(i, 1790000000 - i) for i in range(10)], budget=10.0)), len(calls)), (2, 3))
    eq("pr-unknown-one-group", [c["name"] for c in m.named_by_candidates(b0, [mk(2, 100), mk(1, 200), mk(0, 200)])],
       ["claude/laptop/2026-10-10-c000", "claude/laptop/2026-10-10-c001", "claude/laptop/2026-10-10-c002"])
finally:
    m.time.monotonic, m.named_by_in_diff, m._named_by_base = real_mono, real_diff, real_base
    if old_prs is None: os.environ.pop("PICKUP_PRS", None)
    else: os.environ["PICKUP_PRS"] = old_prs
print("OK" if not bad else "FAIL: " + "; ".join(bad))
PY
nb2_out="$(python3 "$T/named_by_s2.py" "$B/pickup" "$T" 2>&1)"
check "$nb2_out" "OK" "named-by S2: show/JSON, mutual, origin-only/behind/diverged/local, origin/main vs trunk fallback, exclusions, ties, silent review/list/seed, fake clock/120-cap/3-hit/24h-PR"

echo "named-by S3 (docs/pickup-named-by-redo-2026-12-22.md): open prints the pointer and acts as before"
NBR="$T/nb2-repo"; NBA=claude/laptop/2026-10-07-alpha-more; NBH="⚠ named by claude/buildbox/2026-10-12-rem-only (docs/rem.md:1)"
nbstate() { { git -C "$1" for-each-ref; git -C "$1" worktree list --porcelain; } | cksum; }
# a git whose document diff fails, and says that it ran
mkdir -p "$T/nb3-git"; NBG="$(command -v git)"
printf '#!/bin/sh\nfor a in "$@"; do case "$a" in --output-indicator-new=*) echo x >> "%s"; exit 128;; esac; done\nexec "%s" "$@"\n' "$T/nb3-diffs" "$NBG" > "$T/nb3-git/git"
chmod +x "$T/nb3-git/git"
nbwas=$(nbstate "$NBR"); export NBPRS="$T/nb2-prs.json"
check "$(NBP open $NBA --here --dry-run --repo "$NBR")" "0" "open --here --dry-run, no show before it"
has "$T/out" "  $NBH" "…prints the pointer"
check "$(grep -c '⚠ named by ' "$T/out")" "3" "…one line a hit, three at most"
check "$(grep -n -m1 '⚠ named by ' "$T/out" | cut -d: -f1)" "2" "…right under the handoff line, before anything is prepared"
NBQ > "$T/nb3-hit"; : > "$T/nb3-diffs"
check "$(NBPATH="$T/nb3-git" NBP open $NBA --here --dry-run --repo "$NBR")" "0" "a scan that fails: open goes on"
check "$([ -s "$T/nb3-diffs" ] && echo ran)" "ran" "…the failing diff was asked"
hasnt "$T/out" "named by" "…with no hint"
check "$(NBQ)" "$(cat "$T/nb3-hit")" "…and prints what the hit's run did, less the hint"
check "$(NBP open claude/laptop/2026-10-08-unmentioned --here --dry-run --repo "$NBR")" "0" "open a branch nothing names"
hasnt "$T/out" "named by" "…says nothing of it"
: > "$T/nb3-diffs"
check "$(NBPATH="$T/nb3-git" NBP open claude/laptop/2026-10-14-merged --dry-run --repo "$NBR")" "1" "a launched branch is refused as before"
check "$(cat "$T/nb3-diffs")" "" "…with no scan"
check "$(nbstate "$NBR")" "$nbwas" "no ref or worktree changed"
for f in "$B/../skills/pickup/SKILL.md" "$B/../../wharf/skills/finish/other-branch.md"; do
  has "$f" '`⚠ named by <branch> (<file>:<line>)`' "$(basename "$f") names the line open prints, to pass it on without a stop"
done
unset NBPRS

echo "open --exact-tip: a branch handed over by its tip (agy-kit S12)"
XR="$HOME/projects"/exact; XO="$T/exact.git"; git init -q --bare "$XO"
mkdir -p "$XR/.claude" && git -C "$XR" init -q . && echo '{"checkpoint": true, "main": "main"}' > "$XR/.claude/workflow.json"
printf '.env\n.claude/worktrees/\nkept.txt\n' > "$XR/.gitignore"; echo "SECRET=x" > "$XR/.env"
git -C "$XR" add -A && git -C "$XR" commit -qm init && git -C "$XR" remote add origin "$XO" && git -C "$XR" push -q origin main
XR=$(cd "$XR" && pwd -P); XU="$T/exact-ui"; git clone -q "$XO" "$XU"
XB=claude/laptop/2026-12-25-exact; XW="$XR/.claude/worktrees/exact"; XH="$T/exact-peer"; mkdir -p "$XH"
echo '[]' > "$T/exact-prs.json"
xwork() { echo "$2" > "$XU/$1"; git -C "$XU" add -f "$1" && git -C "$XU" commit -qm "work on $1" && git -C "$XU" push -q origin $XB; }
xtip() { git -C "$XU" rev-parse HEAD; }
git -C "$XU" checkout -q -b $XB; xwork one.txt one
# buildbox answers with nothing of this repo, unless a case says otherwise
XP() { PEER_HOME="$XH" PICKUP_SSH="${XSSH:-$T/ssh-peer}" PICKUP_PRS="${XPRS:-$T/exact-prs.json}" PICKUP_NO_START=1 P "$@" --repo "$XR"; }
# every head, worktree record, checked-out file and owner file of the registered clone
xstate() { { git -C "$XR" for-each-ref refs/heads; git -C "$XR" worktree list --porcelain
  find "$XR" \( -path "$XR/.git/objects" -o -path "$XR/.git/refs/remotes" -o -path "$XR/.git/logs/refs/remotes" -o -name index \) -prune -o -type f -print | sort | tr '\n' '\0' | xargs -0 cat; } | cksum; }
# xrefused <exit> <text> <label> <open's words…>: that exit, that line, and nothing of the clone changed
xrefused() {
  local rc="$1" text="$2" label="$3" was; shift 3; was=$(xstate)
  check "$(XP open "$@")" "$rc" "$label: refused"; has "$T/out" "$text" "…and said"
  check "$(xstate)" "$was" "…with no head, worktree, file or lock changed"
}
X0=$(xtip); XZ=$(printf '%040d' 0)
xrefused 1 "origin has $XB at $X0, expected $XZ" "another tip" $XB --here --exact-tip $XZ
xrefused 2 "takes one whole claude/* branch name" "a part of the name" exact --here --exact-tip $X0
xrefused 2 "takes one whole claude/* branch name" "origin/ before it" origin/$XB --here --exact-tip $X0
xrefused 2 "takes one whole claude/* branch name" "a name that holds a refspec" "$XB:refs/heads/main" --here --exact-tip $X0
xrefused 1 "were not fetched from origin" "a name origin lacks" ${XB%t} --here --exact-tip $X0
xrefused 2 "takes the full commit id" "a short id" $XB --here --exact-tip ${X0:0:12}
for x in "" "--here --no-fetch" "--here --note go" "--here --dry-run" "--fresh"; do
  xrefused 2 "goes with --here and --repo alone" "beside [${x:-no --here}]" $XB --exact-tip $X0 $x
done
XSSH="$T/ssh-down" xrefused 1 "buildbox did not answer" "a silent peer" $XB --here --exact-tip $X0
# what a stopped first landing leaves: a closed session here with records on the branch, which plain open takes as "nothing points away"
transcript "$HOME/.claude/projects/$(slug "$XR")/dddddddd-0000-4000-8000-000000000012.jsonl" dddddddd-0000-4000-8000-000000000012 "$XR" $XB "Exact, an earlier try" "$XR" "" "land it"
XSSH="$T/ssh-down" xrefused 1 "buildbox did not answer" "a silent peer, with a closed session here" $XB --here --exact-tip $X0
mkdir -p "$XH/projects" "$XH/.claude/sessions" && git clone -q "$XO" "$XH/projects/exact" && git -C "$XH/projects/exact" checkout -q $XB
echo half > "$XH/projects/exact/half.txt"
xrefused 1 "1 uncommitted file(s) in buildbox's worktree" "a peer's warning" $XB --here --exact-tip $X0
XI="$XH/projects/exact/.git"; mv "$XI/index" "$T/exact-index"; echo broken > "$XI/index"
xrefused 1 "buildbox answered, but its worktree's changes did not read there" "a peer whose git status fails over that file" $XB --here --exact-tip $X0
mv "$T/exact-index" "$XI/index"; mv "$XI/HEAD" "$T/exact-HEAD"
xrefused 1 "buildbox answered, but its worktrees did not read there" "a peer whose clone does not read" $XB --here --exact-tip $X0
mv "$T/exact-HEAD" "$XI/HEAD"; rm "$XH/projects/exact/half.txt"
XM="$(git -C "$XH/projects/exact" rev-parse --absolute-git-dir)/claude"; mkdir -p "$XM"
echo "{\"to\":\"cloud\",\"at\":$(date +%s),\"branch\":\"$XB\",\"pending\":false}" > "$XM/teleported.json"
xrefused 1 "the marker on buildbox" "a peer's mark that the branch moved on" $XB --here --exact-tip $X0
rm "$XM/teleported.json"; : > "$XM/finishing"
xrefused 1 "a /finish is under way in buildbox's worktree" "a finish's mark on a peer" $XB --here --exact-tip $X0
rm "$XM/finishing"; echo "{\"session\":\"dead0000-0000-4000-8000-000000000000\",\"seen\":$(date +%s)}" > "$XM/owner.json"
xrefused 1 "session dead0000 holds buildbox's worktree" "a lock on a peer, its session not seen running" $XB --here --exact-tip $X0
for x in '{' '[]' '{}'; do
  echo "$x" > "$XM/owner.json"
  xrefused 1 "buildbox answered, but its lock did not read there" "a peer's lock that does not read [$x]" $XB --here --exact-tip $X0
done
echo '{"session":"dead0000","seen":"now"}' > "$XM/owner.json"
xrefused 1 "the lock of buildbox's worktree names no session and time" "a peer's lock with no time" $XB --here --exact-tip $X0
rm "$XM/owner.json"
echo '{"pid": 1, "sess' > "$XH/.claude/sessions/torn.json"
xrefused 1 "buildbox answered, but a session's record did not read there" "a peer's torn session record" $XB --here --exact-tip $X0
rm "$XH/.claude/sessions/torn.json"
XC="$XH/projects/exact"; git -C "$XC" bisect start -q >/dev/null 2>&1; git -C "$XC" checkout -q --detach
xrefused 1 "a rebase or a bisect of it is under way on buildbox" "a peer's bisect of the branch" $XB --here --exact-tip $X0
git -C "$XC" bisect reset >/dev/null 2>&1; git -C "$XC" checkout -q -b clash origin/main; echo other > "$XC/one.txt"
git -C "$XC" add -f one.txt; git -C "$XC" commit -qm clash; git -C "$XC" worktree add -q "$XH/side" $XB
git -C "$XH/side" rebase -q clash >/dev/null 2>&1
xrefused 1 "a rebase or a bisect of it is under way on buildbox" "a peer's worktree stopped in a rebase" $XB --here --exact-tip $X0
git -C "$XH/side" rebase --abort; git -C "$XH/side" checkout -q --detach; git -C "$XC" checkout -q $XB
mv "$XH/projects" "$XH/away"; ln -s "$XH/no-disk" "$XH/projects"
xrefused 1 "buildbox answered, but its worktrees did not read there" "a peer whose projects folder is a link to nothing" $XB --here --exact-tip $X0
rm "$XH/projects"; mv "$XH/away" "$XH/projects"
XL="$HOME"; echo '{"pid": 1, "sess' > "$XL/.claude/sessions/torn.json"
xrefused 1 "a session's record here did not read" "a torn session record here" $XB --here --exact-tip $X0
rm "$XL/.claude/sessions/torn.json"
echo '{"session":"dead0000-0000-4000-8000-000000000000","seen":1}' > "$XM/owner.json"   # past its two hours: the opens below pass over it
git -C "$XH/projects/exact" checkout -q main
printf '[{"number": 9, "state": "closed", "merged_at": "2026-12-24T00:00:00Z", "title": "X", "html_url": "https://example.test/pull/9", "updated_at": "2026-12-24T00:00:00Z", "head": {"ref": "%s"}, "body": ""}]' $XB > "$T/exact-merged.json"
XPRS="$T/exact-merged.json" xrefused 1 "already on main (PR #9 merged)" "a launched branch" $XB --here --exact-tip $X0
sed 's/"merged_at": "[^"]*"/"merged_at": null/' "$T/exact-merged.json" > "$T/exact-closed.json"
XPRS="$T/exact-closed.json" xrefused 1 "its PR was closed without merging" "a closed one" $XB --here --exact-tip $X0

XC="$T/exact-main"; git clone -q "$XO" "$XC"; echo one > "$XC/one.txt"; git -C "$XC" add -f one.txt; git -C "$XC" commit -qm "one, another way"
XM0=$(git -C "$XC" rev-parse origin/main); git -C "$XC" push -q origin HEAD:main
xrefused 1 "already on main" "a branch minutes old whose work is on main" $XB --here --exact-tip $X0
git -C "$XC" push -q --force origin $XM0:refs/heads/main

git -C "$XR" branch -q "$XB-more" main; mkdir -p "$XW"   # a second name that holds this one, and a folder in the way
check "$(XP open exact --here)" "2" "a part of the name is ambiguous to plain open"
check "$(XP open $XB --here --exact-tip $X0)" "0" "the exact name opens beside it"
XN="$XW-2"
has "$T/out" "→ adopt it here: EnterWorktree $XN" "…in a worktree beside the folder that was there"
has "$T/out" "Commits on main..branch (1, newest first):" "…with the bundle"
check "$(git -C "$XN" rev-parse HEAD) $(git -C "$XN" symbolic-ref --short HEAD) $(git -C "$XN" rev-parse --abbrev-ref '@{u}')" "$X0 $XB origin/$XB" "…at the commit, on the branch, its upstream set"
check "$(readlink "$XN/.env")" "$XR/.env" "…its .env linked"
XG=$(git -C "$XN" rev-parse --absolute-git-dir)
check "$([ -e "$XG/claude/owner.json" ] || echo none)" "none" "…and no lock taken"
mkdir -p "$XG/claude"; xlock() { echo "{\"session\":\"dead0000-0000-4000-8000-000000000000\",\"branch\":\"$XB\",\"seen\":$1${2:-}}" > "$XG/claude/owner.json"; }
xlock "$(date +%s)" ",\"handover\":$(date +%s)"; was=$(xstate)
check "$(XP open $XB --here --exact-tip $X0)" "0" "again: the worktree there is taken as it stands"
has "$T/out" "is at that commit, left as it is" "…said"
check "$(xstate)" "$was" "…a handed-over lock left for the first write"
xlock 1; was=$(xstate)
check "$(XP open $XB --here --exact-tip $X0)" "0" "a lock past its two hours"
check "$(xstate)" "$was" "…is not cleared"
xlock "$(date +%s)"
xrefused 1 "session dead0000 holds its worktree" "a lock whose owner is not running" $XB --here --exact-tip $X0
rm "$XG/claude/owner.json"; : > "$XG/claude/finishing"
xrefused 1 "a /finish is under way" "a finish's mark" $XB --here --exact-tip $X0
rm "$XG/claude/finishing"; echo half > "$XN/half.txt"
xrefused 1 "has uncommitted changes" "a dirty worktree" $XB --here --exact-tip $X0
rm "$XN/half.txt"

# the design's 3.1: a behind copy whose ignored file the newer commit would write over
echo mine > "$XN/kept.txt"; xwork kept.txt theirs; xlock "$(date +%s)" ",\"handover\":$(date +%s)"
xrefused 1 "this clone's own $XB is at $X0, expected $(xtip)" "a copy that is behind" $XB --here --exact-tip "$(xtip)"
check "$(cat "$XN/kept.txt")" "mine" "…its ignored file as it was"
rm "$XN/kept.txt"
check "$(XP open $XB --here)" "0" "plain open of the same copy"
has "$T/out" "✓ fast-forwarded 1 commit(s) from origin" "…still catches up"
has "$T/out" "✓ took over the lock session dead0000 handed over" "…and still takes the lock"
rm "$XG/claude/owner.json"; mv "$XN" "$T/exact-away"
xrefused 1 "is gone, and git still has the record of it" "a worktree whose folder is gone" $XB --here --exact-tip "$(xtip)"
mv "$T/exact-away" "$XN"; git -C "$XR" worktree remove "$XN"; git -C "$XR" checkout -q $XB
xrefused 1 "the primary checkout itself is on it" "the branch out in the primary" $XB --here --exact-tip "$(xtip)"
git -C "$XR" checkout -q main
check "$(XP open $XB --here --exact-tip "$(xtip)")" "0" "a local head at the tip with no worktree"
check "$(git -C "$XN" rev-parse HEAD) $(git -C "$XN" symbolic-ref --short HEAD)" "$(xtip) $XB" "…gets one there"

XB=claude/farbox/2026-12-25-afar; git -C "$XU" checkout -q -b $XB; xwork afar.txt afar
xrefused 1 "its name says farbox, a machine this one has no way to ask" "a machine with no road to it" $XB --here --exact-tip "$(xtip)"
XB=claude/Far.box/2026-12-25-dotted; git -C "$XU" checkout -q -b $XB; xwork dotted.txt dotted
xrefused 1 "its name says Far.box, a machine this one has no way to ask" "one spelled as pickup's own names never are" $XB --here --exact-tip "$(xtip)"
python3 - "$B/pickup" "$XR" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]).resolve().parents[2] / "regatta/hooks"))
import common
m = common.load_source("pickup_maker", sys.argv[1])
common.host_words = lambda root, host=None: {"node", "node-xffffffff"} if host in (None, "laptop") else set()
common.standin_hosts = lambda root, word, hosts: [h for h in hosts if word in ("node-x0a1b2c3d",) and h == "peer-a"]
for name, asked, want in (("claude/laptop/2026-12-25-x", {}, True), ("claude/Laptop/2026-12-25-x", {}, True),
                          ("claude/node-x0a1b2c3d/2026-12-25-x", {"peer-a": "a"}, True), ("claude/node-x0a1b2c3d/2026-12-25-x", {}, False),
                          ("claude/far_box/2026-12-25-x", {"peer-a": "a"}, False)):
    assert m.maker_asked(sys.argv[2], name, asked) is want, (name, asked, want)
PY
check "$?" "0" "a stand-in is judged by the machines that take it, a capital by the same machine's name"
python3 - "$B/pickup" "$XR" <<'PY'
import sys
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, str(Path(sys.argv[1]).resolve().parents[2] / "regatta/hooks"))
import common
m = common.load_source("pickup_proof", sys.argv[1])
import branches
m.os.environ.pop("PICKUP_PRS", None)
root, name, asked = Path(sys.argv[2]), "claude/laptop/2026-12-25-x", []
common.repo_slug, common.token = lambda url: "acme/exact", lambda: "t"
pr = {"number": 7, "state": "closed", "head": {"ref": name}}
def api(verb, path, tok=None):
    asked.append(path)
    return answer
common.api = api
answer = (200, [pr])
prs, note = m.pull_requests(root, name)
assert note is None and prs[name]["state"] == "closed" and len(asked) == 1, (prs, note, asked)
assert "state=all" in asked[0] and "head=acme:claude%2Flaptop%2F2026-12-25-x" in asked[0], asked
answer = (502, None)
assert "PR state unknown" in m.pull_requests(root, name)[1]
asked.clear(); answer = (200, [])
m.pull_requests(root)
assert ["state=open&per_page=100" in asked[0], "state=closed&per_page=50" in asked[1], len(asked)] == [True, True, 2], asked
common.repo_slug, common.forge = lambda url: None, lambda *a: "github"
assert "PR state unknown" in m.pull_requests(root, name)[1] and m.pull_requests(root)[1] is None
common.forge = lambda *a: "git"
assert m.pull_requests(root, name) == ({}, None)
branches.survey = lambda root, main=None, prs=None, now=None, deadline=None, only=None: ([], [], [NS(name=name, checked=False, carried=[])])
assert m.launched_verdicts(root, "main", {}, [name]) == ({}, None)
assert name in m.launched_verdicts(root, "main", {}, [name], whole=True)[1]
branches.survey = lambda root, main=None, prs=None, now=None, deadline=None, only=None: ([], [], [])
assert name in m.launched_verdicts(root, "main", {}, [name], whole=True)[1]
key = None, "not readable"
common.config_read = lambda name: key if name == "wharf-runs/ssh" else (None, None)
b = {"status": "open", "proof": None, "carried": [], "peers": [], "name": name, "moved": None, "sessions": [], "local": False, "wt_missing": False, "worktree": None}
m.peers_for, m.maker_asked = lambda *a, **k: [], lambda *a: True
for key, want in (((None, "not readable"), 1), ((["# note", "buildbox"], None), 1), ((["buildbox:"], None), 1), ((["# note", "buildbox:b"], None), 0)):
    got = m.pinned_refusals(root, b, {"id": "x"}, "0" * 40, [])
    assert len(got) == want and all("which other machines to ask is not known" in x for x in got), (key, got)
PY
check "$?" "0" "the branch's own PRs are asked for, and an unfinished launched check or an unreadable peer list is said"
XB=claude/laptop/2026-12-25-narrow; git -C "$XU" checkout -q -b $XB; xwork narrow.txt narrow
git -C "$XR" config remote.origin.fetch "+refs/heads/main:refs/remotes/origin/main"
check "$(XP open $XB --here --exact-tip "$(xtip)")" "0" "a clone that fetches main alone"
has "$T/out" "no upstream set" "…says the branch has no upstream"
git -C "$XR" config remote.origin.fetch "+refs/heads/*:refs/remotes/origin/*"
XB=claude/laptop/2026-12-25-linkless; git -C "$XU" checkout -q -b $XB
xwork .gitignore kept.txt   # as a branch that forked before main ignored .env
check "$(XP open $XB --here --exact-tip "$(xtip)")" "0" "a branch that does not ignore .env"
has "$T/out" "this branch does not ignore it" "…says it is not linked"
check "$(git -C "$(dirname "$XW")/linkless" status --porcelain)" "" "…and its worktree stays clean for the proof that follows"
echo
[ "$fails" -eq 0 ] && echo "all pickup tests pass" || { echo "$fails pickup test(s) FAILED"; exit 1; }
