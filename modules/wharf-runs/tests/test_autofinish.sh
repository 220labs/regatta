#!/usr/bin/env bash
# Tests for bin/autofinish --dry-run — a scratch HOME with three workflow repos on bare origins
# (records mode by default, "small", and a vault-style one with no key), one worktree per
# veto and per start rule, fixture transcripts and a live-session registry, a GitHub fixture in
# place of the API, a stub bin/memo, and a pinned clock. No network, nothing started.
#   bash modules/wharf-runs/tests/test_autofinish.sh
# Load-proof since 2026-10-14: every file the idle clock reads (last-reply, transcript, prompts.json)
# and every `mk` commit is aged from the pinned NOW, never left at the real time it was made; the
# other fixture commits stay on real time, read only where a case has no transcript. Before, a fixture made after minute 20 read under
# 40 min idle and `wait`ed (32 cases on every busy run, 2026-10-11, 2026-10-14), and widening the
# clock's lead to two hours (main, 2026-10-14) only moved the cliff: a run took 86 min at load 90.
# TEST_AUTOFINISH_LEAD=0 (the clock's lead over the real start, default 3600 s) proves it: any
# fixture still on real time reads idle 0 there.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B7: the suites moved to tests/)
# the regatta core's hooks/ (common.py), found as the tools find it (lib/core_path.py); wharf's peers by its tool()
CORE="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; print(core_path.find_hooks() or "")' "$B/../lib")"
[ -n "$CORE" ] || { echo "FAIL: the regatta core is missing"; exit 1; }
# "due" in the folder's name on purpose: a stand-in that matched a doc's whole path read every doc as due when the
# random name spelled it (four cases red in CI on 2026-12-23, on a branch that reached none of them)
T=$(cd "$(mktemp -d "${TMPDIR:-/tmp}/due.XXXXXX")" && pwd -P); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
fails=0
# BSD and GNU sed disagree on `-i ''` (GNU takes '' as the script and the real script as a file name); `-i.bak` and a rm work on both.
# BSD date -r <epoch>; GNU date -d @<epoch>. Each fails cleanly on the other.
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -60; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"   # the suite's own config dir, never the login's (config_fixture.sh)
export HOME="$T/home" GIT_CONFIG_NOSYSTEM=1
# a recursive delete under HOME goes through rm_own: only under this suite's own $T, so a block of the
# suite run outside it (its HOME the real one; F2, 2026-10-25) deletes nothing (the core's check, home_rm)
# the suite runs inside Claude sessions and dispatch runs: their markers and chain env gate `arm`, `override` and `landing`
unset CLAUDECODE CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED \
      CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID ASK_ACCOUNT \
      DISPATCH_MODE DISPATCH_SHIP DISPATCH_PLAN DISPATCH_PLAN_SPACE DISPATCH_TASK DISPATCH_LABEL \
      DISPATCH_HOST DISPATCH_REPO DISPATCH_SKIPPER DISPATCH_MANAGER DISPATCH_SKIPPER_HOST \
      DISPATCH_MANAGER_HOST DISPATCH_SKIPPER_ACCOUNT DISPATCH_MANAGER_ACCOUNT DISPATCH_ORIGIN \
      DISPATCH_PIN DISPATCH_HOST_PIN DISPATCH_HOST_PIN_WHY DISPATCH_HOST_PREFER DISPATCH_QUEUE_BIN
unset $(compgen -v | grep '^DISPATCH_')
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
# Since E1 is wired, start_runner starts a real claude session: no test may reach it. Every
# case runs against this recording stub unless it names its own.
printf '#!/bin/sh\necho "$1 $2" >> "%s"\n' "$T/default-runner.calls" > "$T/default-runner"; chmod +x "$T/default-runner"
export AUTOFINISH_RUNNER="$T/default-runner"
mkdir -p "$HOME/.claude/projects/fixture" "$HOME/.claude/sessions" "$T/projects"
git config --global user.name Test; git config --global user.email t@example.invalid
git config --global init.defaultBranch main; git config --global advice.detachedHead false
unset CLAUDE_CONFIG_DIR CLAUDE_CODE_OAUTH_TOKEN GH_TOKEN GITHUB_TOKEN CLAUDE_TIER_NOW ACCOUNTS_FILE ACCOUNT_NOW AUTOFINISH_ACCOUNT
export ACCOUNTS_FILE="$T/no-accounts.json"   # no registry unless a case names one: the default is the config dir's lighthouse/accounts.json, the real one (B9)
# The clock is pinned an hour ahead, and the fixture makers (mk, reply, queue) age what they make
# to NOW - 60 min, so everything made below reads 60 min idle however long the suite has run,
# unless a case ages its own files; tier_check reads the same clock (autofinish passes it on).
# Keep the lead under 7200: the arm sits at NOW - 2 h (the arm cases below), and the newsmall and
# oldrepo commits, made at real time, must fall after it.
NOW=$(( $(date +%s) + ${TEST_AUTOFINISH_LEAD:-3600} ))
MADE="$((NOW - 3600)) +0000"  # a fixture commit's date: the idle clock's last fallback is the tip's
echo '{}' > "$T/claude-normal.json"
python3 - "$T/tier-tight.json" "$NOW" <<'EOF'
import datetime, json, sys
now = int(sys.argv[2])
reset = datetime.datetime.fromtimestamp(now + 3 * 86400, datetime.timezone.utc).isoformat()
json.dump({"cachedUsageUtilization": {"fetchedAtMs": now * 1000, "utilization": {"limits": [
    {"kind": "weekly_all", "percent": 85, "resets_at": reset}]}}}, open(sys.argv[1], "w"))
EOF
cat > "$T/memo" <<EOF
#!/bin/sh
# stub bin/memo, every call logged: \`memo status --json [--no-fetch] <doc>\`, the E10 contract —
# \`stood\` once a commit on the doc carries the trailer, else the doc's name picks the verdict —
# and \`memo stand --apply <doc>\`, which commits that trailer as bin/memo does (a *fail* doc fails)
if [ "\$1" = landing ]; then  # \`keel landing\` (entry S7), unlogged: the calls log is status and stand
  grep -qs '^Feedback: here' docs/handoff/*.md && { echo "pending board feedback: docs/course.md: run /x/bin/ask apply in \$(pwd -P)"; exit 1; }
  grep -qs '^Feedback: elsewhere' docs/handoff/*.md && { echo "pending board feedback: docs/course.md: run /x/bin/ask apply in /elsewhere"; exit 1; }
  f=\$(grep -l '^Steps: ' docs/handoff/*.md 2>/dev/null | head -1)
  [ -n "\$f" ] && { echo "open step: \$f names docs/course.md S2 — not started"; exit 1; }
  echo "landing: no brief on this branch names an open step"; exit 0
fi
if [ "\$1" = parse ]; then  # \`keel parse\` (gate-asks S1), unlogged: the calls log is status and stand
  case "\${2##*/}" in  # the doc's own name: a random temp folder may spell one of these words
    *partstood*|*halfdue*) echo '{"items": [{"id": "D1", "settled": true}, {"id": "D2", "settled": false}]}'; exit 0;;
    *due*|*stands*|*my\ doc*) echo '{"items": [{"id": "D1", "settled": false}]}'; exit 0;;
    *answered*|*taken*|*stood*) echo '{"items": [{"id": "D1", "settled": true}]}'; exit 0;;
  esac
  [ -f "$B/../../keel/bin/keel" ] && exec python3 "$B/../../keel/bin/keel" "\$@"
  echo '{"items": []}'; exit 0
fi
for a; do doc=\$a; done
echo "\$*" >> "$T/memo.calls"
if [ "\$1" = stand ]; then
  case "\$doc" in *fail*) echo "memo: replies written but not committed" >&2; exit 1;; esac
  printf '\n  > **Applied.** Stood: no objection — A\n' >> "\$doc"
  git commit -q -m "Memo: \$doc stood" -m "Stood-By: autofinish" -- "\$doc"; exit \$?
fi
if [ -n "\$(git log -1 --format=%h --fixed-strings --grep='Stood-By: autofinish' -- "\$doc")" ]; then
  echo '{"verdict": "stood", "deadline": "2026-10-04T09:00:00+02:00"}'; exit 0
fi
case "\$doc" in
  *blank*)           exec python3 "$B/../../keel/bin/keel" "\$@";;
  *partstood*)       echo '{"verdict": "part-stood", "reason": "stood (abc1234); 1 still open: D2 Reversible: no"}';;
  *overruled*)       echo '{"verdict": "overruled", "reason": "D1 stood on A, the box picks B — a redo on B owed (a fix round), then > **Applied.** Built on B."}';;
  *halfdue*)         echo '{"verdict": "due", "deadline": "2026-10-04T09:00:00+02:00", "unstandable": [["D2", "unmarked"]]}';;
  *due*)             echo '{"verdict": "due", "deadline": "2026-10-04T09:00:00+02:00"}';;
  *stands*|*my\ doc*) echo '{"verdict": "stands-at", "deadline": "2026-10-06T09:00:00+02:00"}';;
  *answered*)        echo '{"verdict": "answered", "deadline": "2026-10-04T09:00:00+02:00"}';;
  *taken*)           echo '{"verdict": "taken", "deadline": null}';;
  *stood*)           echo '{"verdict": "stood", "deadline": "2026-10-04T09:00:00+02:00"}';;
  *)                 echo "memo: no such verdict" >&2; exit 1;;
esac
EOF
chmod +x "$T/memo"
cat > "$T/repos.json" <<'EOF'
{"repos": {"demo": {}, "smallrepo": {}, "personal": {}, "nocheck": {}, "absent": {}}}
EOF
export AUTOFINISH_NOW=$NOW AUTOFINISH_HOST=laptop AUTOFINISH_REPOS="$T/repos.json" \
       AUTOFINISH_PROJECTS="$T/projects" AUTOFINISH_MEMO="$T/memo" AUTOFINISH_GITHUB="$T/gh.json" \
       AUTOFINISH_LOG_DIR="$T/logs" CLAUDE_TIER_CLAUDE_JSON="$T/claude-normal.json" \
       CLAUDE_TIER_APP_HISTORY="$T/no-app-history.json"
# dispatch's queue (dispatch-queue S3, queue_hold): two branches' steps are entries, every other has none. One
# `list --all --json` per run answers all (S3's second landing review, item 10); each call is logged. a-ok's
# branch name is an entry in another repo only: branch names repeat across repos, so it is not held
cat > "$T/dq-list" <<'SH'
#!/bin/sh
echo "$*" >> "$DQ_CALLS"
case "${DQ_STUB:-}" in crash) exit 5;; unread) echo '{"entries": [], "unreadable": true, "why": ["fleet: torn"]}'; exit 0;; esac
R=$(cd "$DQ_REPO" 2>/dev/null && pwd -P)
b=claude/laptop/2026-10-05
printf '{"entries": [{"qid": "fleet:x--queued", "state": "queued", "repo": "%s", "branch": "%s-pending-queued"}, {"qid": "fleet:x--queued", "state": "queued", "repo": "%s", "branch": "%s-plain-queued"}, {"qid": "fleet:y--a-ok", "state": "queued", "repo": "elsewhere/demo", "branch": "%s-a-ok"}], "unreadable": false, "why": []}\n' "$R" "$b" "$R" "$b" "$b"
SH
chmod +x "$T/dq-list"; export AUTOFINISH_DISPATCH_QUEUE="$T/dq-list" DQ_CALLS="$T/dq.calls" DQ_REPO="$T/projects/demo"

# newrepo <name> <workflow.json>: a primary on main, pushed to a bare origin
newrepo() {
  git init -q --bare "$T/origin-$1.git"
  mkdir -p "$T/projects/$1/.claude/" && cd "$T/projects/$1" || exit 1
  git init -q . && echo "$2" > .claude/workflow.json
  mkdir -p docs && echo "# existing" > docs/existing.md && printf '.claude/worktrees/\n' > .gitignore
  git add -A && git commit -qm init && git remote add origin "$T/origin-$1.git" && git push -q origin main
}
sid()  { echo "$(printf %s "$1" | shasum | cut -c1-8)-0000-4000-8000-000000000000"; }
br()   { echo "claude/laptop/2026-10-05-$1"; }
wtp()  { echo "$T/projects/$1/.claude/worktrees/$2"; }
gd()   { git -C "$(wtp "$1" "$2")" rev-parse --absolute-git-dir; }
ago()  { python3 -c 'import os,sys;t=float(sys.argv[2])-60*float(sys.argv[3]);os.utime(sys.argv[1],(t,t))' "$1" "$NOW" "$2"; }
# reply <topic> <text> [sid]: the owning session's transcript, ending in that reply, aged 60 min
# as `ago` would, in the same python3 (one start, not two: mk calls it 147 times)
reply() {
  python3 - "$HOME/.claude/projects/fixture/${3:-$(sid "$1")}.jsonl" "$2" "$NOW" <<'EOF'
import json, os, sys
with open(sys.argv[1], "w") as f:
    f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "go on"}}) + "\n")
    f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "text", "text": sys.argv[2]}]}}) + "\n")
t = float(sys.argv[3]) - 60 * 60
os.utime(sys.argv[1], (t, t))
EOF
}
# mk <repo> <topic> <file> <content> [message body]: a worktree with one checkpoint-shaped
# commit, pushed, its lock naming its session, and that session's transcript ending in a plain
# reply. `nopush` as a sixth argument leaves it on this machine only. The setup's bulk (147
# calls), so each value is computed once: the session id and the git dir (read back from git).
mk() {
  local r=$1 t=$2 wt s g b; wt=$(wtp "$1" "$2"); s=$(sid "$t"); b=$(br "$t")
  git -C "$T/projects/$r" worktree add -q "$wt" -b "$b" main
  case $3 in */*) mkdir -p "$wt/${3%/*}";; esac
  printf '%s\n' "$4" > "$wt/$3"
  git -C "$wt" add -A && GIT_COMMITTER_DATE="$MADE" GIT_AUTHOR_DATE="$MADE" git -C "$wt" commit -qm "Work: $t" -m "${5:-Deployed: no}" -m "Claude-Session: ${s:0:8}"
  [ "${6:-}" = nopush ] || git -C "$wt" push -q -u origin "$b"
  g=$(git -C "$wt" rev-parse --absolute-git-dir); mkdir -p "$g/claude"
  echo "{\"session\": \"$s\", \"branch\": \"$b\", \"seen\": 0}" > "$g/claude/owner.json"
  reply "$t" "Done: the change is committed and pushed." "$s"
  echo "$b WIP 0" >> "$T/gh.lines"
}
gh() { echo "$(br "$1") $2 $3" >> "$T/gh.lines"; }  # gh <topic> WIP|ready|none <activity>
ghjson() {
  python3 - "$T/gh.lines" "$T/gh.json" <<'EOF'
import json, sys
out, n = {}, 0
for line in open(sys.argv[1]):
    b, title, act = line.split()
    n += 1
    out[b] = {"pr": None if title == "none" else
              {"number": n, "title": ("WIP: " if title == "WIP" else "") + b.rsplit("-", 1)[-1], "draft": title == "WIP"},
              "activity": int(act)}
json.dump(out, open(sys.argv[2], "w"))
EOF
}
session() { # session <topic> <status> [cwd]: a live registry entry (this shell's pid)
  echo "{\"pid\": $$, \"sessionId\": \"${4:-$(sid "$1")}\", \"cwd\": \"${3:-/elsewhere}\", \"status\": \"$2\"}" \
    > "$HOME/.claude/sessions/$1.json"
}
stood() { # stood <repo> <topic> <doc>: the doc stood by the launcher's own commit, pushed
  local wt; wt=$(wtp "$1" "$2"); printf '\n  > **Applied.** Stood: no objection — A\n' >> "$wt/$3"
  git -C "$wt" commit -qam "Memo: stood" -m "Stood-By: autofinish" && git -C "$wt" push -q
}
runrec() { # runrec <topic> <outcome> <gate>: the worktree's last run, by session r-<topic>, ended 30 min before the clock; prints `ended`
  python3 - "$(gd $D "$1")/claude/autofinish.json" "$NOW" "$2" "$3" "$1" <<'EOF'
import datetime, json, sys
p, now, outcome, gate, topic = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
iso = datetime.datetime.fromtimestamp(now - 1800).astimezone().isoformat(timespec="seconds")
json.dump({"started": iso, "session": "r-" + topic, "tip": "0" * 40, "by": "sweep", "rule": "A", "window": "finish · x",
           "ended": iso, "outcome": outcome, "pr": None, "gate": gate}, open(p, "w"))
print(iso)
EOF
}
queue() { # queue <topic> <session>: a prompt 5 min ago, the file itself made with the fixture (60 min)
  echo "[{\"session\": \"$2\", \"ts\": $((NOW - 300)), \"prompt\": \"go on\"}]" > "$(gd $D "$1")/claude/prompts.json"
  ago "$(gd $D "$1")/claude/prompts.json" 60
}
DLIST='# A design

- **D1 — Pick one.** Body.
  - A — one way
  - B — the other

  ➤ Recommended: A

  ➤ Answer:
'

echo "setup"
newrepo demo '{"checkpoint": true, "main": "main", "records": ["docs/", "TODO.md"]}'
D=demo
mk $D a-ok docs/note.md "a plain record"
mk $D codespan docs/prose.md 'the shape is `➤ Answer:` then `**D1 —**` — prose about it'
mk $D live-idle docs/live.md "x"; session live-idle idle "$(wtp $D live-idle)" "11111111-0000-4000-8000-000000000000"
mk $D busy docs/busy.md "x"; session busy busy
mk $D busy-ov docs/busyov.md "x"; session busy-ov busy
echo '{"by": "sam", "ts": 1}' > "$(gd $D busy-ov)/claude/autofinish"
# cwdto <topic> <cwd>: every entry of the topic's transcript at that cwd, its age kept (the CLI records the
# session's cwd on each entry; the registry's stays where the session started)
cwdto() {
  python3 - "$HOME/.claude/projects/fixture/$(sid "$1").jsonl" "$2" <<'PY'
import json, os, sys
p, st = sys.argv[1], os.stat(sys.argv[1])
rows = [dict(json.loads(l), cwd=sys.argv[2]) for l in open(p) if l.strip()]
open(p, "w").write("".join(json.dumps(r) + "\n" for r in rows))
os.utime(p, (st.st_atime, st.st_mtime))
PY
}
mk $D gone docs/gone.md "x"; session gone busy; cwdto gone "$T/elsewhere"
mk $D gone-new docs/gonenew.md "x"; session gone-new busy; cwdto gone-new "$T/elsewhere"
echo "{\"session\": \"$(sid gone-new)\", \"branch\": \"$(br gone-new)\", \"seen\": $(( NOW - 600 ))}" > "$(gd $D gone-new)/claude/owner.json"
mk $D gone-in docs/gonein.md "x"; session gone-in busy; cwdto gone-in "$(wtp $D gone-in)/docs"
mk $D wait docs/wait.md "x"; echo > "$(gd $D wait)/claude/last-reply"; ago "$(gd $D wait)/claude/last-reply" 10
mk $D fallback docs/fallback.md "x"
echo '[]' > "$(gd $D fallback)/claude/prompts.json"; ago "$(gd $D fallback)/claude/prompts.json" 5
ago "$HOME/.claude/projects/fixture/$(sid fallback).jsonl" 30
mk $D code bin/tool.py "print(1)"
mk $D code-marker bin/test_x.sh 'printf "  ➤ Answer:\n- [ ] see docs/handoff/x.md\n"'
mk $D json docs/data.json '{"a": 1}'
mk $D binary docs/blob.md "x"; printf 'a\0b\0c' > "$(wtp $D binary)/docs/blob.md"
git -C "$(wtp $D binary)" commit -qam "binary" -m "Deployed: no" && git -C "$(wtp $D binary)" push -q
mk $D r1 docs/existing.md "$DLIST"
mk $D r1-ov docs/existing.md "$DLIST"; echo '{"by": "sam", "ts": 1}' > "$(gd $D r1-ov)/claude/autofinish"
mk $D r1-new docs/stands-design.md "$DLIST"
mk $D r1-new-ov docs/stands-design.md "$DLIST"; echo '{"by": "sam", "ts": 1}' > "$(gd $D r1-new-ov)/claude/autofinish"
mk $D decide docs/decide.md "**Decide:** which one"
mk $D checkbox TODO.md "- [ ] later"
mk $D seed docs/handoff/2026-10-05-x.md "Task: something"
mk $D steps-open docs/handoff/2026-10-15-y.md "Steps: S2 of docs/course.md"
mk $D fb-here docs/handoff/2026-10-15-f.md "Feedback: here"
mk $D fb-elsewhere docs/handoff/2026-10-15-g.md "Feedback: elsewhere"
mk $D deployed docs/dep.md "x" "Deployed: shop scripts/deploy.py"
mk $D dep-code bin/live.py "print(1)" "Deployed: the pack to Drive"
mk $D dep-yes bin/live2.py "print(1)" "Deployed: yes"
mk $D dep-asks bin/live3.py "print(1)" "Deployed: shop"; reply dep-asks "Deployed. Shall I launch it?"
mk $D dep-bin docs/dep.bin "x" "Deployed: shop"; printf 'a\0b' > "$(wtp $D dep-bin)/docs/dep.bin"
git -C "$(wtp $D dep-bin)" commit -qam "binary" -m "Deployed: shop" && git -C "$(wtp $D dep-bin)" push -q
mk $D dep-unpushed bin/live4.py "print(1)" "Deployed: shop" nopush
echo > "$(gd $D deployed)/claude/last-reply"; ago "$(gd $D deployed)/claude/last-reply" 0
mk $D a-idle0 docs/idle0.md "x"; echo > "$(gd $D a-idle0)/claude/last-reply"; ago "$(gd $D a-idle0)/claude/last-reply" 0
mk $D dep-none bin/none.py "print(1)" "Deployed: none"
mk $D dep-future bin/future.py "print(1)" "Deployed: on merge (GitHub Pages)"
mk $D dep-earlier bin/earlier.py "print(1)" "Deployed: shop"; echo y >> "$(wtp $D dep-earlier)/bin/earlier.py"
git -C "$(wtp $D dep-earlier)" commit -qam "a later turn" -m "Deployed: no" && git -C "$(wtp $D dep-earlier)" push -q
echo > "$(gd $D dep-earlier)/claude/last-reply"; ago "$(gd $D dep-earlier)/claude/last-reply" 0
mk $D dep-old bin/old.py "print(1)" "Deployed: shop"
GIT_COMMITTER_DATE="2026-10-01T12:00:00-07:00" git -C "$(wtp $D dep-old)" commit -q --amend --no-edit && git -C "$(wtp $D dep-old)" push -q -f
mk $D dep-busy bin/busy.py "print(1)" "Deployed: shop"; session dep-busy busy
mk $D dep-ov bin/ov.py "print(1)" "Deployed: shop"; echo '{"by": "sam", "ts": 1}' > "$(gd $D dep-ov)/claude/autofinish"
echo > "$(gd $D dep-ov)/claude/last-reply"; ago "$(gd $D dep-ov)/claude/last-reply" 0
mk $D openitem docs/oi.md "x" "Open item: the probe is still owed"
mk $D asks docs/asks.md "x"; reply asks "Shall I launch it?"
mk $D waiting docs/waiting.md "x"; reply waiting "Ready.

SAM, THIS SESSION IS WAITING FOR YOU — answer D1 in the doc"
mk $D pending docs/pending.md "x"; reply pending "Reviewers started.

SAM, THIS SESSION IS WAITING FOR SOMETHING — the two reviewers; it continues by itself"
session pending idle "$(wtp $D pending)"
mk $D pending-left docs/pleft.md "x"; reply pending-left "Reviewers started.

SAM, THIS SESSION IS WAITING FOR SOMETHING — the two reviewers; it continues by itself"
session pending-left idle; cwdto pending-left "$T/elsewhere"
echo "{\"session\": \"$(sid pending-left)\", \"branch\": \"$(br pending-left)\", \"seen\": $(( NOW - 3000 ))}" > "$(gd $D pending-left)/claude/owner.json"
mk $D pending-gone docs/pgone.md "x"; reply pending-gone "Reviewers started.

SAM, THIS SESSION IS WAITING FOR SOMETHING — the two reviewers; it continues by itself"
mk $D lander docs/lander.md "x"; reply lander "Machine stop.

⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the lander's road: fix round 1 of 3"
session lander idle "$(wtp $D lander)"
mk $D lander-gone docs/lgone.md "x"; reply lander-gone "Machine stop.

⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — the lander's road: fix round 1 of 3"
mk $D relayed docs/relayed.md "x"; reply relayed "Skipper stop.

⏳ RELAYED TO skipper-1 — the open item"
# dispatch-queue S3: the queue's closing line, no session on the branch, its step an entry in the queue
mk $D pending-queued docs/pqueued.md "x"; reply pending-queued "Queued.

SAM, THIS SESSION IS WAITING FOR SOMETHING — queued $(br pending-queued) (normal); the next step waits for a run to end; the skipper finishes it"
# S3's landing review, items 5 and 6: a plain reply whose step the queue holds, and a queue that crashed
mk $D plain-queued docs/plqueued.md "x"; reply plain-queued "Done."
mk $D queue-crash docs/qcrash.md "x"; reply queue-crash "Done."
mk $D unknown docs/unknown.md "x"; rm "$(gd $D unknown)/claude/owner.json" "$HOME/.claude/projects/fixture/$(sid unknown).jsonl"
mk $D unpushed docs/unpushed.md "x" "Deployed: no" nopush
mk $D ahead docs/ahead.md "x"; echo y >> "$(wtp $D ahead)/docs/ahead.md"; git -C "$(wtp $D ahead)" commit -qam more
mk $D moved docs/moved.md "x"
git clone -q "$T/origin-demo.git" "$T/elsewhere" && git -C "$T/elsewhere" checkout -q "$(br moved)"
echo z >> "$T/elsewhere/docs/moved.md" && git -C "$T/elsewhere" commit -qam "from the other Mac" && git -C "$T/elsewhere" push -q
mk $D nopr docs/nopr.md "x"; gh nopr none 0
mk $D ready docs/ready.md "x"; gh ready ready 0
mk $D activity docs/activity.md "x"; gh activity WIP 2
mk $D override bin/deploy.py "print(2)" "Deployed: shop scripts"; echo '{"by": "sam", "ts": 1}' > "$(gd $D override)/claude/autofinish"
mk $D override-asks bin/deploy2.py "x"; echo '{"by": "sam", "ts": 1}' > "$(gd $D override-asks)/claude/autofinish"; reply override-asks "Deploy now?"
mk $D stray-ov bin/stray.py "x"; echo '{"by": "someone"}' > "$(gd $D stray-ov)/claude/autofinish"
mk $D declared bin/declared.py "x"; echo '{"by": "sam", "ts": 1}' > "$(gd $D declared)/claude/autofinish"
reply declared "Built and committed.

SAM, THIS SESSION IS DONE — IT LANDS BY ITSELF."
echo > "$(gd $D declared)/claude/last-reply"; ago "$(gd $D declared)/claude/last-reply" 5
mk $D declared-n bin/declared-n.py "x"; echo '{"by": "sam", "ts": 1}' > "$(gd $D declared-n)/claude/autofinish"
reply declared-n "Built and committed.

SAM, THIS SESSION IS DONE — IT LAUNCHES BY ITSELF."   # rename S2: the line S4 switches to
echo > "$(gd $D declared-n)/claude/last-reply"; ago "$(gd $D declared-n)/claude/last-reply" 5
mk $D declared-l bin/declared-l.py "x"; echo '{"by": "sam", "ts": 1}' > "$(gd $D declared-l)/claude/autofinish"
reply declared-l "Built and committed.

SAM, THIS SESSION IS DONE — IT LANDS BY ITSELF.
[the doc](https://example.invalid/shop/blob/main/docs/x.md)"
echo > "$(gd $D declared-l)/claude/last-reply"; ago "$(gd $D declared-l)/claude/last-reply" 5
mk $D declared-a docs/declared.md "x"; reply declared-a "SAM, THIS SESSION IS DONE — IT LANDS BY ITSELF."
# rename guard: a map run keeps this line (both words) and would turn the old declared line into the launch one
check "$(grep -c '— IT LANDS BY ITSELF\.' "$B/../tests/test_autofinish.sh")" 3 "rename guard: the old declared line's fixtures keep their land word, not launch"
echo > "$(gd $D declared-a)/claude/last-reply"; ago "$(gd $D declared-a)/claude/last-reply" 5
mk $D d-due docs/due-design.md "$DLIST"; echo > "$(gd $D d-due)/claude/last-reply"; ago "$(gd $D d-due)/claude/last-reply" 0  # idle 0: D waits on its deadline only
reply d-due "The doc is linked.

SAM, THIS SESSION IS WAITING FOR YOU — answer the doc"
mk $D d-broken docs/broken-design.md "$DLIST"
mk $D d-code docs/due-plus-code.md "$DLIST"; echo "x" > "$(wtp $D d-code)/bin.py"
git -C "$(wtp $D d-code)" add -A && git -C "$(wtp $D d-code)" commit -qm more && git -C "$(wtp $D d-code)" push -q
mk $D d-answered docs/answered-design.md "$DLIST"
mk $D d-stood docs/stood-design.md "$DLIST"; stood $D d-stood docs/stood-design.md
mk $D d-stood-nt docs/stood-notrailer.md "$DLIST"
mk $D d-partstood docs/partstood-design.md "$DLIST"
mk $D d-overruled docs/overruled-design.md "$DLIST"
mk $D d-halfdue docs/halfdue-design.md "$DLIST"
BLANK_DOC=$(python3 - "$B/../../keel/bin/keel" <<'PY'
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import sys
loader = SourceFileLoader("blank_keel", sys.argv[1])
m = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(m)
print("\n".join(m.scaffold("blank", date="2026-10-01")), end="")
PY
)
mk $D d-blank docs/blank-design.md "$BLANK_DOC"
mk $D dialog docs/dialog.md "x"; session dialog waiting
mk $D shell docs/shell.md "x"; session shell shell
mk $D spaced "docs/my doc.md" "$DLIST"
mk $D plusplus docs/existing.md "++ b/x
  ➤ Answer:"
mk $D st-stop docs/sts.md "x"; ESTOP=$(runrec st-stop stopped G4)
mk $D st-own docs/sto.md "x"; EOWN=$(runrec st-own stopped G4); queue st-own "r-st-own"
mk $D st-other docs/stt.md "x"; runrec st-other stopped G4 > /dev/null; queue st-other someone-else
mk $D st-ns docs/stn.md "x"; ENS=$(runrec st-ns never-started never-started)
mk $D st-nl docs/stl.md "x"; runrec st-nl never-started not-launched > /dev/null
mk $D st-rf docs/stf.md "x"; runrec st-rf never-started refused > /dev/null
mk $D st-ov docs/stv.md "x"; runrec st-ov stopped G4 > /dev/null; echo "{\"by\": \"sam\", \"ts\": $((NOW - 300))}" > "$(gd $D st-ov)/claude/autofinish"
mk $D st-ovold docs/stw.md "x"; EOVOLD=$(runrec st-ovold stopped G4); echo '{"by": "sam", "ts": 1}' > "$(gd $D st-ovold)/claude/autofinish"
mk $D st-reply docs/str.md "x"; runrec st-reply stopped G4 > /dev/null
echo > "$(gd $D st-reply)/claude/last-reply"; ago "$(gd $D st-reply)/claude/last-reply" 5
mk $D launched docs/launched.md "x"
git -C "$T/projects/$D" merge -q --ff-only "$(br launched)" && git -C "$T/projects/$D" push -q origin main
mk $D probably docs/probably.md "x"
echo "other" > "$T/projects/$D/other.md" && git -C "$T/projects/$D" add other.md && git -C "$T/projects/$D" commit -qm other
git -C "$T/projects/$D" cherry-pick "$(br probably)" >/dev/null  # a new parent, so a new commit: same patch, not same sha
echo "main moved on" >> "$T/projects/$D/docs/probably.md" && git -C "$T/projects/$D" commit -qam "edit after" && git -C "$T/projects/$D" push -q origin main
mk $D dirty docs/dirty.md "x"; echo "by hand" > "$(wtp $D dirty)/docs/handmade.md"
mk $D finishing docs/fin.md "x"; touch "$(gd $D finishing)/claude/finishing"; ago "$(gd $D finishing)/claude/finishing" 10
mk $D teleported docs/tp.md "x"; echo '{"to": "buildbox", "at": 1, "session": "abcdef12"}' > "$(gd $D teleported)/claude/teleported.json"
mk $D r8 .claude/workflow.json '{"checkpoint": true, "main": "main", "records": ["docs/", ".claude/", "bin/"]}'
mk $D fresh docs/fresh.md "x"; git -C "$(wtp $D fresh)" reset -q --hard main
git -C "$T/projects/$D" worktree add -q "$T/projects/$D/.claude/worktrees/notclaude" -b feature main

# made a day before the clock, like oldrepo below: "small" at the arm, so its B was never gated
GIT_COMMITTER_DATE="$((NOW - 86400)) +0000" GIT_AUTHOR_DATE="$((NOW - 86400)) +0000" newrepo smallrepo '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "small"}'
S=smallrepo
mk $S b-ok bin/tool.py "$(seq 1 10)"
mk $S b-big bin/big.py "$(seq 1 160)"
mk $S b-mix bin/code.py "$(seq 1 140)"
mkdir -p "$(wtp $S b-mix)/tests" && seq 1 390 > "$(wtp $S b-mix)/tests/test_mix.py"
git -C "$(wtp $S b-mix)" add -A && git -C "$(wtp $S b-mix)" commit -qm "tests" -m "Deployed: no" && git -C "$(wtp $S b-mix)" push -q
mk $S b-tbig bin/c.py "$(seq 1 10)"
mkdir -p "$(wtp $S b-tbig)/tests" && seq 1 401 > "$(wtp $S b-tbig)/tests/test_big.py"
git -C "$(wtp $S b-tbig)" add -A && git -C "$(wtp $S b-tbig)" commit -qm "big test" -m "Deployed: no" && git -C "$(wtp $S b-tbig)" push -q
mk $S b-doccode bin/c.py "$(seq 1 140)"
seq 1 11 > "$(wtp $S b-doccode)/docs/tests-guide.md"
git -C "$(wtp $S b-doccode)" add -A && git -C "$(wtp $S b-doccode)" commit -qm "tests guide" -m "Deployed: no" && git -C "$(wtp $S b-doccode)" push -q
mk $S a-in-small docs/x.md "x"

newrepo personal '{"checkpoint": true, "main": "main", "merge": "auto", "in_place": ["memory/"]}'
mk personal p-doc docs/p.md "x"
mk personal p-ov docs/p.md "x"; echo '{"by": "sam", "ts": 1}' > "$(gd personal p-ov)/claude/autofinish"
newrepo nocheck '{"checkpoint": false, "main": "main", "records": ["docs/"]}'
mk nocheck n-doc docs/n.md "x"
newrepo offkey '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "off"}'
mk offkey o-doc docs/o.md "x"
mk offkey o-stood docs/stood-design.md "$DLIST"; stood offkey o-stood docs/stood-design.md
# rule E's repos sit in their own repos file (repos-e.json), so the sweep cases below keep their counts
# oldrepo <name> <workflow.json at the arm> <workflow.json now>: made a day before the clock (so
# before the tests' arm, two hours before it), then flipped on main now — the door reads the first
oldrepo() {
  GIT_COMMITTER_DATE="$((NOW - 86400)) +0000" GIT_AUTHOR_DATE="$((NOW - 86400)) +0000" newrepo "$1" "$2"
  echo "$3" > .claude/workflow.json && git commit -qam flip && git push -q origin main
}
oldrepo allrepo '{"checkpoint": true, "main": "main", "records": ["docs/"]}' '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "all"}'
AL=allrepo
export AUTOFINISH_LAUNCHER=$AL  # GATES apply in the launcher's own repo only (D1-A, 2026-10-13); this fixture plays the overlay checkout
mk $AL e-big bin/big.py "$(seq 1 160)"
mk $AL e-small bin/tool.py "$(seq 1 10)"
mk $AL e-doc docs/e.md "x"
mk $AL e-bin bin/big.py "$(seq 1 160)"; printf 'a\0b\0c' > "$(wtp $AL e-bin)/bin/blob.dat"
git -C "$(wtp $AL e-bin)" add -A && git -C "$(wtp $AL e-bin)" commit -qm "binary" -m "Deployed: no" && git -C "$(wtp $AL e-bin)" push -q
mk $AL e-hooks hooks/big.py "$(seq 1 160)"
mk $AL e-hooks-small hooks/tool.py "$(seq 1 10)"
mk $AL e-self bin/autofinish-run "$(seq 1 160)"
mk $AL e-wf .claude/workflow.json '{"records": ["bin/"]}'
mk $AL e-boot bootstrap.sh "$(seq 1 10)"
mk $AL e-noowner bin/big.py "$(seq 1 160)"; rm "$(gd $AL e-noowner)/claude/owner.json"  # the session from the tip's trailer
mk $AL e-dans docs/answered-design.md "$DLIST"; seq 1 160 > "$(wtp $AL e-dans)/bin.py"
git -C "$(wtp $AL e-dans)" add -A && git -C "$(wtp $AL e-dans)" commit -qm build -m "Deployed: no" && git -C "$(wtp $AL e-dans)" push -q
mk $AL e-ddue docs/due-plus-code.md "$DLIST"; seq 1 160 > "$(wtp $AL e-ddue)/bin.py"
git -C "$(wtp $AL e-ddue)" add -A && git -C "$(wtp $AL e-ddue)" commit -qm build -m "Deployed: no" && git -C "$(wtp $AL e-ddue)" push -q
oldrepo wassmall '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "small"}' '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "all"}'
mk wassmall w-small bin/tool.py "$(seq 1 10)"
mk wassmall w-big bin/big.py "$(seq 1 160)"
# off at the arm, "small" after it (shop/books): its B waits for the door too (review at /finish, 2026-10-08)
oldrepo latesmall '{"checkpoint": true, "main": "main"}' '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "small"}'
mk latesmall ls-small bin/tool.py "$(seq 1 10)"
newrepo newsmall '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "small"}'
mk newsmall ns-small bin/tool.py "$(seq 1 10)"
oldrepo allall '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "all"}' '{"checkpoint": true, "main": "main", "records": ["docs/", "TODO.md"], "autofinish": "all"}'
mk allall aa-small bin/tool.py "$(seq 1 10)"
mk latesmall ls-dans docs/answered-design.md "$DLIST"; seq 1 10 > "$(wtp latesmall ls-dans)/bin.py"
git -C "$(wtp latesmall ls-dans)" add -A && git -C "$(wtp latesmall ls-dans)" commit -qm build -m "Deployed: no" && git -C "$(wtp latesmall ls-dans)" push -q
newrepo badkey '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "everything"}'
mk badkey u-code bin/x.py "x"
# gaterepo: an "all" repo with a contract whose check line runs two of its files, an
# autofinish_exclude (one entry "./"-spelled), and AGENTS.md among its records (rule A's own)
oldrepo gaterepo '{"checkpoint": true, "main": "main", "records": ["docs/"]}' \
  '{"checkpoint": true, "main": "main", "records": ["docs/", "AGENTS.md"], "autofinish": "all", "autofinish_exclude": ["deploy/", "./scripts/release.sh", "", 7]}'
mkdir -p scripts && echo 'exit 0' > check.sh && echo 'print(0)' > scripts/test.py && echo 'print(1)' > scripts/app.py
printf '# gaterepo\n\n## Session contract\n\n- check: `./check.sh && CHECK=1 python3 scripts/test.py --check` — both; `scripts/app.py` is prose\n' > AGENTS.md
git add -A && git commit -qm contract && git push -q origin main
G=gaterepo
mk $G g-github .github/workflows/ci.yml "on: push"
mk $G g-claude .claude/settings.json '{"x": 1}'
mk $G g-claudemd CLAUDE.md "@AGENTS.md"
mk $G g-check check.sh "exit 0 # weaker"
mk $G g-test scripts/test.py "$(seq 1 160)"
mk $G g-excl deploy/run.py "print(2)"
mk $G g-excl2 scripts/release.sh "echo release"
mk $G g-app scripts/app.py "print(3)"
mk $G g-agents AGENTS.md "# rewritten"
mk $G g-nested app/CLAUDE.md "# looser rules"
mk $G g-githook scripts/git-hooks/pre-push "exit 0"
mk $G g-hooks hooks/tool.py "print(4)"
# a non-list autofinish_exclude or in_place turns the repo off (review at /finish, 2026-10-10; 2026-10-13)
newrepo badexcl '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish": "all", "autofinish_exclude": "deploy/"}'
mk badexcl bx-code deploy/run.py "print(2)"
newrepo inplace '{"checkpoint": true, "main": "main", "autofinish": "all", "in_place": ["log.md", "memory/"]}'
mk inplace ip-log memory/note.md "x"
mk inplace ip-code bin/x.py "print(5)"
newrepo inplacerec '{"checkpoint": true, "main": "main", "records": ["log.md", "docs/"], "in_place": ["log.md"]}'
mk inplacerec ipr-log log.md "x"
mk inplacerec ipr-docs docs/a.md "x"
newrepo badinplace '{"checkpoint": true, "main": "main", "autofinish": "all", "in_place": "memory/"}'
mk badinplace bi-code bin/x.py "print(6)"
# a scope's knowledge home as knowledge-home init writes it: memory/ and dreams/ in place and git-ignored,
# a plain PR repo (the owner, 2026-10-31); nothing ignored is ever on a branch, so every other path launches
newrepo khome '{"checkpoint": true, "main": "main", "autofinish": "all", "records": ["docs/", "TODO.md"], "in_place": ["memory/", "dreams/"], "autofinish_exclude": [".claude/workflow.json"]}'
printf 'memory/\ndreams/\n' >> "$T/projects/khome/.gitignore"
git -C "$T/projects/khome" commit -qam ignore && git -C "$T/projects/khome" push -q origin main
mk khome kh-docs docs/a.md "x"
mk khome kh-todo TODO.md "- one"
mk khome kh-code bin/x.py "print(7)"
mk khome kh-wf .claude/workflow.json '{"checkpoint": true}'
mk $G g-docs docs/g.md "x"
mk $G g-d docs/due-design.md "$DLIST"; echo "# and the contract" >> "$(wtp $G g-d)/AGENTS.md"
git -C "$(wtp $G g-d)" commit -qam "contract too" -m "Deployed: no" && git -C "$(wtp $G g-d)" push -q
mk $G g-d-ok docs/due-design.md "$DLIST"
mk $G g-excl-dep deploy/live.py "print(2)" "Deployed: deploy/live.py"
mk badkey u-dep bin/y.py "x" "Deployed: shop"
echo '{"repos": {"demo": {}, "smallrepo": {}, "allrepo": {}, "wassmall": {}, "latesmall": {}, "allall": {}, "newsmall": {}, "badkey": {}, "gaterepo": {}, "badexcl": {}, "inplace": {}, "inplacerec": {}, "badinplace": {}, "khome": {}}}' > "$T/repos-e.json"
ghjson

line() { grep -F " $(br "$2") " "$1" | sed "s|^[^ ]* $(br "$2") ||"; }  # line <out> <topic> → verdict
# every file in the repos and on origin, with its mtime and content hash: what "read-only" means.
# One python3 for the walk (find -type f's set: regular files, no symlink followed), not a stat,
# shasum and cut per file: over ~4,300 files that was ~17,000 processes, 3.5 min a snapshot on a
# loaded Mac and four snapshots a run (2026-10-17). Same line per file: mtime, SHA-1's first 12, path.
snapshot() {
  python3 - "$T/projects" "$T"/origin-*.git <<'EOF'
import hashlib, os, stat, sys
files = []
for top in sys.argv[1:]:
    for d, _, names in os.walk(top):
        files += [os.path.join(d, n) for n in names]
for f in sorted(files):
    try:  # one unreadable or vanished file is a line of its own, never a cut-short walk
        st = os.lstat(f)
        if stat.S_ISREG(st.st_mode):
            with open(f, "rb") as fh:
                print(int(st.st_mtime), hashlib.sha1(fh.read()).hexdigest()[:12], f)
    except OSError as e:
        print("unreadable", type(e).__name__, f)
EOF
}
snapshot > "$T/before"
python3 "$B/autofinish" --dry-run demo > "$T/out" 2> "$T/err"; check "$?" 0 "dry run exits 0"
check "$(cat "$T/err")" "" "nothing on stderr"
O="$T/out"

echo "rule A and the clock"
check "$(line $O a-ok)" "start (A)" "records-only, idle 60 min, pushed, WIP, quiet → A (Deployed: no is fine)"
check "$(line $O codespan)" "start (A)" "an Answer marker in a code span is prose, not an ask"
check "$(line $O live-idle)" "start (A)" "a live session that is idle does not veto"
check "$(line $O wait)" "wait: idle 10 min" "last-reply 10 min old → wait"
check "$(line $O fallback)" "wait: idle 5 min" "no last-reply: the newest of prompts.json and the transcript"
check "$(line $O fresh)" "skip: nothing committed" "a worktree with no commit of its own"
hasnt "$O" " feature " "a branch outside claude/* is not listed"

echo "vetoes"
check "$(line $O busy)" "skip: busy (session $(sid busy | cut -c1-8))" "a busy live session on the branch"
check "$(line $O busy-ov)" "skip: busy (session $(sid busy-ov | cut -c1-8))" "busy wins over the override"
check "$(line $O gone)" "start (A)" "busy, but gone to other work (transcript outside, no write here for 40 min): not on the branch (overhead-roi S1's 4 h, 2026-11-19)"
check "$(line $O gone-new)" "skip: busy (session $(sid gone-new | cut -c1-8))" "  gone, but its lock saw a write 10 min ago (a background subagent under its id): busy"
check "$(line $O gone-in)" "skip: busy (session $(sid gone-in | cut -c1-8))" "  its transcript inside the worktree: busy"
python3 - "$CORE" "$B/autofinish" "$T" <<'PY'
import datetime, io, json, os, sys, tracemalloc
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, sys.argv[1])
import common
m = common.load_source("autofinish", sys.argv[2])
root = Path(sys.argv[3])
path = root / "activity.jsonl"
a, b, c = (root / name for name in ("tree-a", "tree-b", "tree-c"))
def stamp(age):
    return datetime.datetime.fromtimestamp(m.now() - age, datetime.timezone.utc).isoformat()
old, recent = stamp(7200), stamp(60)

def call(cid, wt=a, ts=old):
    return dict(type="assistant", timestamp=ts, message={"content": [
        dict(type="tool_use", id=cid, input={"command": "check " + str(wt)})]})

def result(cid, text="ok", ts=old, **tur):
    return dict(type="user", timestamp=ts, toolUseResult=tur, message={"content": [
        dict(type="tool_result", tool_use_id=cid, content=text)]})

def write(*rows, mode="w"):
    with path.open(mode) as out:
        for row in rows:
            print(json.dumps(row), file=out)

# Both the message and the tool's structured output can be large. Include results for
# calls on this tree too, so skipping unrelated calls alone cannot pass the memory check.
write(call("early"))
chunk = "x" * 16384
with path.open("a") as out:
    for n in range(160):
        cid = str(n)
        print(json.dumps(call(cid, b if n % 2 else a)), file=out)
        # Foreground output may be full of ID lines. Even the unrelated half alone
        # would exceed the file size if the reader retained a set of every match.
        text = "".join(f"ID: item{n:03d}-{k:04d}\n" for k in range(1024)) if n % 2 else chunk
        print(json.dumps(result(cid, text, stdout=text)), file=out)
size = path.stat().st_size
assert size > m.TAIL_BYTES
tracemalloc.start()
busy = m.named_lately(path, a)
peak = tracemalloc.get_traced_memory()[1]
tracemalloc.stop()
assert busy, "unfinished call before the tail"
assert peak < size // 5, (peak, size)
print(f"  ok   unfinished call before the tail, peak {peak} bytes for {size} bytes")
with closing(m._NamedSweep()) as cache, patch.object(m, "_named_sweep", cache):
    tracemalloc.start()
    assert m.named_lately(path, a) and not m.named_lately(path, b)
    shared_peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert shared_peak < size // 5, (shared_peak, size)
print(f"  ok   shared reduction with ID-heavy output, peak {shared_peak} bytes for {size} bytes")
write(result("early"), mode="a")
assert not m.named_lately(path, a), "result more than one tail after its call"

launch = result("bg", "Command " + chunk + " moved to the background\n" + chunk + " ID: job1")
note = dict(type="queue-operation", operation="enqueue", timestamp=old, content=(
    "<task-notification><task-id>job1</task-id><status>completed</status></task-notification>"))
write(call("bg"), note, launch)
assert m.named_lately(path, a), "only an end after launch counts"
write(note, mode="a")
assert not m.named_lately(path, a), "the launch ID can be at the very end"
write(call("bg"), launch, call("stop", b), result("stop", "may still be running", task_id="job1"))
assert m.named_lately(path, a), "unconfirmed TaskStop"
write(call("stop2", b), result("stop2", "Successfully stopped task", task_id="job1"), mode="a")
assert not m.named_lately(path, a), "confirmed TaskStop from another worktree"

write(call("first"), call("first", ts=recent), result("first"), result("first", ts=recent),
      dict(call("side"), isSidechain=True), dict(call("copy"), type="api-request-blob"))
assert not m.named_lately(path, a), "first rows win, side chains and request copies do not count"
for start, end in [(None, old), (old, None), (old, recent)]:
    write(call("dated", ts=start), result("dated", ts=end))
    assert m.named_lately(path, a), (start, end)
assert m.named_lately(None, a, [dict(note, timestamp=None), launch, call("bg")]), "undated end"

# A replay can reuse a call ID on a second tree. Its first result wins even when
# the worktree of the original call is outside the sweep.
write(call("shared", b), result("shared", ts=None), call("shared"), result("shared"))
assert m.named_lately(path, a)
with closing(m._NamedSweep()) as cache, patch.object(m, "_named_sweep", cache):
    assert m.named_lately(path, a) and m.named_lately(path, b)
asked = call("shared")
asked["message"]["content"][0]["input"]["run_in_background"] = True
write(call("shared", b), result("shared", "ID: job1"), asked, result("shared"), note)
assert not m.named_lately(path, a), "a later background call needs the first result's ID"

# An escaped marker is selected only for paths actually present in the raw line.
for mine, other in [(a, b), (b, a)]:
    for launch_rows, ending, marker, escaped in [
            ([call("fg", mine)], dict(result("fg"), cwd=str(other)), "tool_result", r"tool\u005fresult"),
            ([call("fg", mine)], result("fg", str(other)), "tool_result", r"tool\u005fresult"),
            ([call("bg", mine), launch], dict(note, cwd=str(other)), "task-notification", r"task\u002dnotification"),
            ([call("bg", mine), launch], dict(result("stop", "Successfully stopped", task_id="job1"),
                                             cwd=str(other)), "tool_result", r"tool\u005fresult")]:
        write(*launch_rows)
        with path.open("a") as out:
            print(json.dumps(ending).replace(marker, escaped), file=out)
        assert m.named_lately(path, mine)
        with closing(m._NamedSweep()) as cache, patch.object(m, "_named_sweep", cache):
            assert not m.named_lately(path, other)
            assert m.named_lately(path, mine)
        write(ending, mode="a")
        assert not m.named_lately(path, mine), "first result or end admitted for this worktree"

# A prompt can settle the answer before a later malformed call. The cutoff moves
# between the sweep's dry run and the recheck, even for an unchanged file.
runner = common.load_source("autofinish_run", Path(sys.argv[2]).with_name("autofinish-run"))
holder = dict(sessionId="12345678", status="busy")
tree = SimpleNamespace(state_dir=root / "lock-state", path=a)
def malformed():
    try:
        m.named_lately(path, a)
    except TypeError:
        return
    raise AssertionError("the malformed call should be reached")
for ts in [recent, None]:
    prompt = dict(type="user", timestamp=ts, message={"content": str(a)})
    bad = dict(call([]), cwd=str(root))
    write(bad, prompt)
    malformed()
    write(prompt, bad)
    assert m.named_lately(path, a)
    with patch.object(runner, "load_bin", return_value=m), patch.object(m, "live_sessions", return_value=[holder]), \
            patch.object(common, "read_owner", return_value={"session": holder["sessionId"], "seen": 0}), \
            patch.object(m, "transcript", return_value=path):
        assert "live and busy" in runner.lock_refusal(tree, None, False)
    with closing(m._NamedSweep()) as cache, patch.object(m, "_named_sweep", cache), \
            patch.object(m, "open", Mock(wraps=open), create=True) as opened:
        assert m.named_lately(path, a)
        with patch.object(m, "now", return_value=m.now() + 7200):
            if ts is None:
                assert m.named_lately(path, a)
            else:
                malformed()
        assert opened.call_count == 1

# Cache each affected tree's error without losing either neighbour's judgment.
def isolated(error):
    with closing(m._NamedSweep()) as cache, patch.object(m, "_named_sweep", cache), \
            patch.object(m, "open", Mock(wraps=open), create=True) as opened:
        for wt in (a, b, c, b):
            try:
                busy = m.named_lately(path, wt)
            except error:
                assert wt == b
            else:
                assert wt != b and not busy, wt
        assert opened.call_count == 1

write(call([], b), call("done"), result("done"))
isolated(TypeError)
write(dict(type="api-request-blob", cwd=str(b)), call("done"), result("done"))
loads = json.loads
def decode(line):
    if "api-request-blob" in line:
        raise RecursionError("nested request")
    return loads(line)
with patch.object(json, "loads", decode):
    isolated(RecursionError)
    prompt = dict(type="user", timestamp=recent, message={"content": str(b)})
    nested = dict(type="api-request-blob", cwd=str(b))
    for rows in [(prompt, nested), (nested, prompt)]:
        write(*rows)
        try:
            m.named_lately(path, b)
        except RecursionError:
            pass
        else:
            raise AssertionError("decoding precedes prompt judgment")
        isolated(RecursionError)
past = b / "old"
write(dict(call("relative", "docs"), cwd=str(past)), call("done"), result("done"))
resolve = Path.resolve
def historical(p, *args, **kwargs):
    if p == past:
        raise RuntimeError("symlink loop")
    return resolve(p, *args, **kwargs)
with patch.object(Path, "resolve", historical):
    isolated(RuntimeError)

# Result rows validate their historical cwd too, before any prompt on that row.
# Keep the newest cwd ordinary and outside, so lock_refusal reaches named_lately.
completed = [call("cwd-result"), dict(result("cwd-result"), cwd=str(past)),
             dict(type="user", timestamp=old, cwd=str(root), message={"content": "done"})]
prompt = dict(type="user", timestamp=recent, message={"content": str(a)})
def expect_loop(action):
    try:
        action()
    except RuntimeError as exc:
        assert str(exc) == "symlink loop"
    else:
        raise AssertionError("historical cwd failure should prevent the start")

with patch.object(runner, "load_bin", return_value=m), patch.object(m, "live_sessions", return_value=[holder]), \
        patch.object(common, "read_owner", return_value={"session": holder["sessionId"], "seen": 0}), \
        patch.object(m, "transcript", return_value=path):
    write(*completed)
    assert not m.named_lately(path, a), "ordinary result cwd control"
    assert runner.lock_refusal(tree, None, False) is None
    with closing(m._NamedSweep()) as cache, patch.object(m, "_named_sweep", cache):
        assert not m.named_lately(path, a)
        assert runner.lock_refusal(tree, None, False) is None
    with patch.object(Path, "resolve", historical):
        for rows, busy in [(completed, False), ([prompt] + completed, True),
                           (completed + [prompt], False), ([dict(prompt, cwd=str(past))], False)]:
            write(*rows)
            for shared in (False, True):
                with closing(m._NamedSweep()) as cache, \
                        patch.object(m, "_named_sweep", cache if shared else None), \
                        patch.object(m, "open", Mock(wraps=open), create=True) as opened:
                    if busy:
                        assert m.named_lately(path, a)
                        assert "live and busy" in runner.lock_refusal(tree, None, False)
                    else:
                        expect_loop(lambda: m.named_lately(path, a))
                        expect_loop(lambda: runner.lock_refusal(tree, None, False))
                    if shared:
                        assert sum(c.args[1] == "r" for c in opened.call_args_list) == 1

# A failed reduction closes its private spill file even on an interrupt.
for error in (m._UnreadableTranscript, KeyboardInterrupt):
    activity = m._NamedActivity()
    with closing(m._NamedSweep()) as cache, patch.object(m, "_NamedActivity", return_value=activity), \
            patch.object(activity, "read", side_effect=error):
        try:
            cache.answer(path, a)
        except error:
            assert activity.data.closed and not cache.cache
        else:
            raise AssertionError("failed reduction should propagate")

# Exercise the sweep's actual worker pool across two repos, with no live judges or starts.
write(call("one"), result("one"), call("two", b), dict(type="user", timestamp=recent,
                                                      message={"content": str(c)}))
m.armed = lambda: False
m.verdict_lock = io.StringIO
m.known_repos = lambda: [("first", a), ("second", c)]
m.branches.worktrees = lambda repo: [(wt, "claude/" + wt.name, wt) for wt in ([a, b] if repo == a else [c])]
m.branches.main_branch = lambda repo: "main"
m.repo_config = lambda *args: None
m.tier_check = lambda: None
m.judge = lambda repo, wt, *args: str(m.named_lately(path, wt))
m.open = Mock(wraps=open)
def logged(rows):
    assert [v for _, _, v in rows] == ["False", "True", "True"], rows
m.log_lines = logged
assert m.sweep() == 0 and m.open.call_count == 1
assert m.sweep() == 0 and m.open.call_count == 2, "nothing shared between sweeps"
def changed(rows):
    logged(rows)
    before = path.stat()
    write(result("two"), mode="a")
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert m.named_lately(path, b), "the dry run keeps its one reading"
    m._named_sweep.recheck = True
    assert not m.named_lately(path, b), "changed size"
    path.write_text(path.read_text().replace(json.dumps(str(c)), json.dumps(str(a))))
    os.utime(path, (before.st_atime, before.st_mtime + 5))
    assert m.named_lately(path, a), "changed mtime at the same size"
m.log_lines = changed
assert m.sweep() == 0 and m.open.call_count == 5

# Judging the first repo changes the second checkout, without moving its tip.
# The owner's brief authorizes only the old branch in this otherwise off repo.
c.mkdir()
original, switched = "claude/original", "claude/switched"
mapping = [(c, original, b)]
m.branches.worktrees = lambda repo: [(a, "claude/first", a)] if repo == a else list(mapping)
m.repo_config = lambda *args: ("off", [], None, [])
m.brief_yes = Mock(side_effect=lambda repo, branch: branch == original)
def switch(repo, wt, branch, gitdir, *args):
    if repo == a:
        mapping[:] = [(c, switched, c)]
        return "skip: first"
    assert (wt, branch, gitdir) == mapping[0]
    return m.verdict(repo, wt, branch, gitdir, *args)
m.judge = switch
m.log_lines = Mock()
assert m.sweep() == 0
assert m.log_lines.call_args.args[0][-1] == ("second", switched, "skip: off")
m.brief_yes.assert_called_once_with(c, switched)

# A worktree that appears after the first repo was judged shares the same
# transcript reduction through the armed recheck. A rule D stand leads straight
# to its runner, with no new Git veto between the local commit and the start.
write(call("one"), result("one"), call("two", b), result("two"))
m.armed = m.take_lock = lambda: True
m.drop_lock = m.bury_dead = m.restack_dirty = Mock()
m.git = Mock(return_value="same-tip")
m.tried = lambda *args: False
m.remember = Mock()
m.week_tight = lambda *args, **kwargs: ("ok", "")
m.known_repos = lambda: [("first", a), ("second", b)]
for initial in ([], [(a, original, a)]):
    later = list(initial)
    def listing(repo):
        return [(a, original, a)] if repo == a else list(later)
    m.branches.worktrees = listing
    checks, actions = [], []
    def check_tree(repo, wt, *args, fetch=False):
        checks.append((wt, fetch))
        assert not m.named_lately(path, wt)
        if repo == a:
            later[:] = [(b, switched, b)]
            return "skip: first"
        return "start (D)"
    m.judge = check_tree
    m.stand_docs = lambda *args: actions.append("stand")
    m.run_start = lambda *args: actions.append("run")
    m.open.reset_mock()
    m.git.reset_mock()
    assert m.sweep() == 0
    assert checks == [(a, False), (b, False), (b, True)], checks
    assert m.open.call_count == 1 and actions == ["stand", "run"]
    assert all(call.args[1:] == ("rev-parse", "HEAD") for call in m.git.call_args_list)

# A busy session appends after every verdict: the dry run still reads the file once, and the
# recheck before the start reads it again and sees the new work.
write(call("one"), result("one"))
m.branches.worktrees = lambda repo: [(a, original, a)] if repo == a else [(b, switched, b)]
verdicts, actions = [], []
def growing(repo, wt, *args, fetch=False):
    busy = m.named_lately(path, wt)
    verdicts.append((wt, busy, fetch))
    write(call("grown", b), mode="a")
    return "skip: busy" if busy else "start (D)" if wt == b else "skip: first"
m.judge = growing
m.open.reset_mock()
assert m.sweep() == 0
assert verdicts == [(a, False, False), (b, False, False), (b, True, True)], verdicts
assert m.open.call_count == 2 and not actions, (m.open.call_count, actions)

# A spill file that cannot be flushed at its close still frees the sweep's lock.
m.drop_lock = Mock()
make = m._NamedActivity
def full_disk():
    activity = make()
    activity.data = Mock(wraps=activity.data)
    activity.data.close.side_effect = OSError(28, "No space left on device")
    return activity
with patch.object(m, "_NamedActivity", side_effect=full_disk) as made:
    assert m.sweep() == 0 and made.called
m.drop_lock.assert_called_once_with()
assert m._named_sweep is None

# An error that one string cannot rebuild keeps its own name in the logged reason.
write(dict(call("odd"), cwd="/x/\ud83d"), result("odd"))
try:
    m.named_lately(path, a)
except RuntimeError as exc:
    assert str(exc).startswith("UnicodeEncodeError: "), exc
else:
    raise AssertionError("an unreadable cwd should prevent the start")

# No usable scratch folder: the lock's holder counts as busy, and nothing crashes.
write(dict(type="user", timestamp=old, cwd=str(root), message={"content": str(a) + " " + chunk * 8}))
with patch.object(m, "transcript", return_value=path), \
        patch.object(m.tempfile, "TemporaryFile", side_effect=FileNotFoundError("no usable folder")) as spill, \
        patch.object(runner, "load_bin", return_value=m), patch.object(m, "live_sessions", return_value=[holder]), \
        patch.object(common, "read_owner", return_value={"session": holder["sessionId"], "seen": 0}):
    assert "live and busy" in runner.lock_refusal(tree, None, False)
    assert spill.called
PY
check "$?" 0 "named_lately streams a transcript once per sweep, again only before a start, and keeps call, result and task order"
check "$(line $O dialog)" "skip: busy (session $(sid dialog | cut -c1-8), waiting)" "a session waiting on a dialog is busy too (anything but idle)"
check "$(line $O shell)" "skip: busy (session $(sid shell | cut -c1-8), shell)" "  and one running a shell"
check "$(line $O code)" "skip: not records (bin/tool.py)" "a path outside records"
check "$(line $O code-marker)" "skip: not records (bin/test_x.sh)" "asks markers in code are fixtures, not asks"
check "$(line $O json)" "skip: not text (docs/data.json)" "R13: a non-text file under a records prefix"
check "$(line $O binary)" "skip: binary (docs/blob.md)" "a binary"
check "$(line $O decide)" "skip: asks (docs/decide.md: **Decide:**)" "a Decide line"
check "$(line $O checkbox)" "skip: asks (TODO.md: - [ ])" "an unticked box"
check "$(line $O seed)" "skip: asks (docs/handoff/2026-10-05-x.md: a seed under docs/handoff/)" "a seed"
check "$(line $O steps-open)" "skip: open step (docs/handoff/2026-10-15-y.md names docs/course.md S2 — not started)" \
  "a brief whose Steps: line names an open step: never a start (entry S7, keel landing)"
check "$(line $O fb-here)" "skip: asks (docs/handoff/2026-10-15-f.md: a seed under docs/handoff/)" \
  "board feedback waiting in the worktree itself is no open-step skip: the /finish it starts applies it (G4)"
check "$(line $O fb-elsewhere)" "skip: open step (pending board feedback: docs/course.md: run /x/bin/ask apply in /elsewhere)" \
  "  feedback waiting in another worktree still is"
echo "rule L: a deployed branch launches at once (Sam, 2026-10-13)"
check "$(line $O deployed)" "start (L)" "Deployed: other than no, idle 0 min → L, no wait"
check "$(line $O a-idle0)" "wait: idle 0 min" "  beside a plain doc at idle 0, which waits"
check "$(line $O dep-none)" "skip: not records (bin/none.py)" "  Deployed: none is no deploy"
check "$(line $O dep-future)" "skip: not records (bin/future.py)" "  nor a future 'on merge'"
check "$(line $O dep-earlier)" "start (L)" "  an earlier commit's deploy counts: the tip need not say it"
check "$(line $O dep-old)" "skip: deployed before rule L (shop) — launches by /finish" "  a deploy committed before 2026-10-14 keeps the typed /finish"
check "$(line $O dep-busy)" "skip: busy (session $(sid dep-busy | cut -c1-8))" "  never under a busy session"
check "$(line $O dep-ov)" "start (C)" "  under /autofinish too, the deploy starts at idle 0"
check "$(line $O dep-code)" "start (L)" "  code in a records repo: any shape"
check "$(line $O dep-yes)" "start (L)" "  Deployed: yes"
check "$(line $O dep-asks)" "skip: last reply asks (ends in ?)" "  never under a reply that asks"
check "$(line $O dep-bin)" "skip: binary (docs/dep.bin)" "  never a binary"
check "$(line $O dep-unpushed)" "skip: not pushed" "  never unpushed"
check "$(line $O openitem)" "skip: open item in the tip's message" "an open item in the tip"
check "$(line $O asks)" "skip: last reply asks (ends in ?)" "the last reply asks"
check "$(line $O waiting)" "skip: waiting for Sam (last reply ends in the WAITING line)" "the WAITING line"
check "$(line $O pending)" "skip: waiting on its own work (last reply ends in the WAITING FOR SOMETHING line)" "  and WAITING FOR SOMETHING: never launched under its live session"
check "$(line $O pending-left)" "skip: waiting on its own work (last reply ends in the WAITING FOR SOMETHING line)" "  its live session left the worktree (cwd outside, no write for 40 min): still live, still vetoes (the landing review, 2026-11-20)"
check "$(line $O pending-gone)" "start (A)" "  …but with its session gone nothing picks it up: no veto"
check "$(line $O lander)" "skip: waiting on the lander (last reply ends in the lander line)" "  the lander owns the next move under a live session (stuck-ships S7)"
check "$(line $O lander-gone)" "skip: waiting on the lander (last reply ends in the lander line)" "  …and after it ends: no sweep launch beside the tick"
check "$(line $O relayed)" "skip: waiting on its skipper (last reply ends in the RELAYED line)" "  the skipper owns a relayed stop, even after its run ends"
check "$(line $O pending-queued)" "skip: its next step waits in dispatch's queue (fleet:x--queued queued)" \
  "  …unless its step waits in dispatch's queue, session or none (dispatch-queue S3: the queue-first rule)"
check "$(line $O plain-queued)" "skip: its next step waits in dispatch's queue (fleet:x--queued queued)" \
  "  …whatever the last reply said: every branch about to start asks the queue (S3's landing review, item 6)"
check "$(grep -c '^list --all --json$' "$T/dq.calls"):$(wc -l < "$T/dq.calls" | tr -d ' ')" "1:1" \
  "  one queue read for the whole run, every candidate answered from it (S3's second landing review, item 10)"
# S3's third landing review: queue_hold over entries as dispatch-queue writes them — a repo under the projects
# folder named relative to it (repo_word), and the branch's own running entry, which is its run, not a next step
cat > "$T/qhold.py" <<'QH'
import sys
from pathlib import Path
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
root = Path(sys.argv[2]); (root / "shop").mkdir(parents=True, exist_ok=True)
m.common.PROJECTS = root
m.queue_holds()._got = ([{"qid": "fleet:shop--a", "state": "queued", "repo": "shop", "branch": "claude/x/a"},
                         {"qid": "fleet:shop--b", "state": "running", "repo": "shop", "branch": "claude/x/b", "running_on": m.host()},
                         {"qid": "fleet:shop--c", "state": "running", "repo": "shop", "branch": "claude/x/c", "running_on": "elsewhere"}], [], None)
print(bool(m.queue_hold(str(root / "shop"), "claude/x/a")), m.queue_hold(str(root / "shop"), "claude/x/b"),
      bool(m.queue_hold(str(root / "shop"), "claude/x/c")))
QH
check "$(python3 "$T/qhold.py" "$B/autofinish" "$T/qprojects" 2>&1)" "True None True" \
  "S3's third review: an entry whose repo is relative to the projects folder holds its branch (item 7); its own running entry here does not (item 6); one running on another host does"
# ask-resume-road S1: a build kept `relayed` for its skipper's answer is no next step (queue_holds' why(), which the
# state-file road and helm's stalls read), a finish tombstone beside it neither
cat > "$T/qrelay.py" <<'QH'
import sys
from pathlib import Path
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
root = Path(sys.argv[2]); (root / "shop").mkdir(parents=True, exist_ok=True)
m.common.PROJECTS = root
m.queue_holds()._got = ([{"qid": "fleet:shop--r", "state": "relayed", "repo": "shop", "branch": "claude/x/r", "running_on": None,
                          "ran_on": "elsewhere", "args": ["--note", "x"]},
                         {"qid": "fleet:shop--q", "state": "queued", "repo": "shop", "branch": "claude/x/q"}], [], None)
print(m.queue_hold(str(root / "shop"), "claude/x/r"), bool(m.queue_hold(str(root / "shop"), "claude/x/q")))
QH
check "$(python3 "$T/qrelay.py" "$B/autofinish" "$T/qprojects" 2>&1)" "None True" \
  "ask-resume-road S1: a relayed entry holds no branch in queue_holds' why() (the state-file road), a queued one still does"
check "$(line $O unknown)" "skip: last reply unknown (session $(sid unknown | cut -c1-8))" "no transcript: never a guess"
check "$(line $O unpushed)" "skip: not pushed" "never pushed"
check "$(line $O ahead)" "skip: not pushed (local is ahead of origin)" "local ahead of origin"
check "$(line $O moved)" "skip: moved on origin" "R7: origin moved on"
check "$(line $O nopr)" "skip: no PR" "no PR"
check "$(line $O ready)" "skip: PR #$(grep -n "$(br ready) ready" "$T/gh.lines" | cut -d: -f1) is no longer WIP" "the PR left WIP"
check "$(line $O activity)" "skip: GitHub activity since the tip (2 on #$(grep -n "$(br activity) WIP 2" "$T/gh.lines" | cut -d: -f1))" "comments since the tip"
check "$(line $O launched)" "skip: launched (merged)" "launched"
check "$(line $O probably)" "skip: pickup review (every commit has an equivalent on main)" "R10: probably launched"
check "$(line $O dirty)" "skip: uncommitted (1 files)" "uncommitted work"
check "$(line $O finishing)" "skip: finishing (a /finish is under way)" "a /finish under way"
case "$(line $O teleported)" in "skip: moved (moved to buildbox"*) echo "  ok   a /move marker";; *) echo "  FAIL a /move marker: $(line $O teleported)"; fails=$((fails+1));; esac
check "$(line $O r8)" "skip: not records (.claude/workflow.json)" "R8: the base's records list, not the branch's"

echo "R1: a doc that asks is never started, override or not"
check "$(line $O r1)" "skip: asks (docs/existing.md: **D<n> —**)" "Answer + D1 lines in an existing doc"
check "$(line $O r1-ov)" "skip: asks (docs/existing.md: **D<n> —**)" "… with the override"
check "$(line $O r1-new)" "skip: asks (docs/stands-design.md: memo stands-at 2026-10-06T09:00:00+02:00)" "a new D-list doc that does not stand yet"
check "$(line $O r1-new-ov)" "skip: asks (docs/stands-design.md: memo stands-at 2026-10-06T09:00:00+02:00)" "… with the override"
check "$(line $O spaced)" "skip: asks (docs/my doc.md: memo stands-at 2026-10-06T09:00:00+02:00)" "a doc whose name has a space is read, not passed (git's TAB after +++)"
check "$(line $O plusplus)" "skip: asks (docs/existing.md: ➤ Answer:)" "an added line '++ b/x' does not re-target the lines after it"
python3 - "$B/autofinish" "$(wtp $D a-ok)" <<'EOF' > "$T/unparsed" 2>&1
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
real, wt = m.raw, sys.argv[2]
base = m.git(wt, "merge-base", "origin/main", "HEAD")
for diff in ("diff --git a/docs/note.md b/docs/note.md\n@@ -0,0 +1 @@\n+a plain record\nstray text\n",
             "diff --git a/docs/note.md b/docs/note.md\n+++ b/docs/note.md\n"):
    m.raw = lambda repo, *a, timeout=30, d=diff: d if "-U0" in a else real(repo, *a, timeout=timeout)
    print(m.diff_facts(wt, base, "HEAD")[4])
m.raw = real
print(m.diff_facts(wt, base, "HEAD")[3:])
EOF
check "$(cat "$T/unparsed" | tr '\n' ' ')" "['docs/note.md'] ['docs/note.md'] ({'docs/note.md': ['a plain record']}, []) " \
  "a hunk line that is no diff line, or an added line numstat counts and no hunk holds: unparsed (skip: asks), never a pass"

python3 - "$B/autofinish" "$(wtp $D a-ok)" <<'EOF' > "$T/runner-by" 2>&1
import json, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
st = Path(m.git(sys.argv[2], "rev-parse", "--absolute-git-dir")) / "claude"
st.mkdir(exist_ok=True)
rec, old = st / "autofinish.json", None
if rec.exists():
    old = rec.read_text()
out = [m.runner_by(sys.argv[2], "A")]
for by, outcome in (("yolo", "died"), ("yolo", "stopped"), ("sweep", "died")):
    rec.write_text(json.dumps({"by": by, "outcome": outcome, "ended": "x"}))
    out.append(m.runner_by(sys.argv[2], "A"))
rec.write_text(old) if old is not None else rec.unlink()
seen = {}
class R:
    returncode, stdout, stderr = 0, "", ""
real = m.subprocess.run
m.subprocess.run = lambda cmd, **kw: (seen.update(kw, cmd=cmd), R)[1] if "--by" in cmd else real(cmd, **kw)
m.start_runner(sys.argv[2], "A")
out.append("mark=%s" % seen["env"].get("AUTOFINISH_SWEEP"))   # its landing is the sweep's (queue-root-cause S15)
print(" ".join(out))
EOF
check "$(cat "$T/runner-by")" "sweep yolo sweep sweep mark=1" "a yolo launch that died is retried as yolo (E12); any other run: the sweep's, its start marked so"

echo "rule C"
check "$(line $O override)" "start (C)" "the override lifts records, Deployed and the repo's mode"
check "$(line $O override-asks)" "skip: last reply asks (ends in ?)" "the override keeps the reply veto"
check "$(line $O stray-ov)" "skip: not records (bin/stray.py)" "a marker not written by Sam's /autofinish is no override"
check "$(line $O declared)" "start (C)" "the declared line starts C without the 40 min"
check "$(line $O declared-n)" "start (C)" "  the new declared line too (rename S2: common.DECLARED_LINES)"
check "$(line $O declared-l)" "start (C)" "  a link line after it too, as the Stop hook reads it (common.ending)"
check "$(line $O declared-a)" "wait: idle 5 min" "… and only under the override"

echo "rule D"
check "$(line $O d-blank)" "skip: asks (docs/blank-design.md: memo blank)" "an unfilled scaffold reads blank from keel and never starts rule D"
check "$(line $O d-due)" "start (D)" "a new D-list doc memo calls due → D, idle or not"
check "$(line $O d-broken)" "skip: memo status unavailable (docs/broken-design.md)" "memo fails → never a start"
check "$(line $O d-code)" "skip: not records (bin.py)" "a stood doc with code beside it is a build, not D"
check "$(line $O d-answered)" "start (D)" "a doc Sam answered in full → D"
check "$(line $O d-stood)" "start (D)" "a doc stood by the launcher's own commit on the branch → D (the start's apply already ran)"
check "$(line $O d-stood-nt)" "skip: asks (docs/stood-notrailer.md: memo stood, but no \`Stood-By: autofinish\` commit on the branch)" \
  "  memo's stood with no Stood-By commit on this branch is no pass"
check "$(line $O d-partstood)" "skip: asks (docs/partstood-design.md: memo part-stood — stood (abc1234); 1 still open: D2 Reversible: no)" \
  "  part-stood (entry S3: no or unmarked items left open by a stand) is refused"
check "$(line $O d-overruled)" "skip: asks (docs/overruled-design.md: memo overruled — D1 stood on A, the box picks B — a redo on B owed (a fix round), then > **Applied.** Built on B.)" \
  "  rule D refuses an overrule with the build's move and exact record"
check "$(line $O d-halfdue)" "skip: asks (docs/halfdue-design.md: memo due, but a stand leaves D2 unmarked open)" \
  "  due, but a stand would leave it part-stood: refused before anything is written"
check "$(grep -c -- '^status --json --no-fetch docs/due-design.md$' "$T/memo.calls")" "1" "the dry run asks memo with --no-fetch"
check "$(grep -cv -- '--no-fetch' "$T/memo.calls")" "0" "  every time: a dry run fetches nothing"
# a queue that cannot be read, once per run (after the memo cases: each dry run asks memo again)
: > "$T/dq.calls"
DQ_STUB=crash python3 "$B/autofinish" --dry-run demo > "$T/out-dq" 2>/dev/null
check "$(line "$T/out-dq" queue-crash)" "skip: dispatch's queue could not tell (exit 5): a queued step counts as there" \
  "a queue that crashed (exit 5) holds too, never read as no entry (S3's landing review, item 5)"
check "$(line "$T/out-dq" pending-gone):$(wc -l < "$T/dq.calls" | tr -d ' ')" "skip: dispatch's queue could not tell (exit 5): a queued step counts as there:1" \
  "  …every branch about to start, from one read"
DQ_STUB=unread python3 "$B/autofinish" --dry-run demo > "$T/out-dq" 2>/dev/null
check "$(line "$T/out-dq" pending-gone)" "skip: dispatch's queue does not read (fleet: torn): a queued step counts as there" \
  "  a list that says unreadable holds them too"

echo "a run that stopped waits for a prompt (code review F6)"
check "$(line $O st-stop)" "skip: stopped at G4 ($ESTOP) — waits for a prompt" "stopped, nobody spoke since: skip"
check "$(line $O st-own)" "skip: stopped at G4 ($EOWN) — waits for a prompt" "  a prompt from the run's own session is not one"
check "$(line $O st-other)" "start (A)" "  a prompt from another session since the end lifts it"
check "$(line $O st-reply)" "wait: idle 5 min" "  so does a turn's end since (last-reply), which a checkpoint commit does not clear"
check "$(line $O st-ns)" "skip: stopped at never-started ($ENS) — waits for a prompt" "never-started waits too"
check "$(line $O st-rf)" "start (A)" "  but not a run dispatch refused before any session (gate refused)"
check "$(line $O st-nl)" "start (A)" "  …nor one recorded before 2026-10-17 (gate not-launched, read both ways)"
check "$(line $O st-ov)" "start (C)" "an override set since the end lifts it"
check "$(line $O st-ovold)" "skip: stopped at G4 ($EOVOLD) — waits for a prompt" "  one set before it does not"
AUTOFINISH_MEMO="$T/no-memo" python3 "$B/autofinish" --dry-run demo > "$T/out-nomemo" 2>&1
check "$(line "$T/out-nomemo" d-due)" "skip: memo status unavailable (docs/due-design.md)" "memo missing → never a start"

echo "read-only"
snapshot > "$T/after"
check "$(diff "$T/before" "$T/after" | head -5)" "" "the dry run wrote nothing in the repos or on origin"

echo "rule B and the repo's mode"
python3 "$B/autofinish" --dry-run "$T/projects/smallrepo" > "$T/out-s" 2>&1
check "$(line "$T/out-s" b-ok)" "start (B)" "small code in a small repo, on the laptop → B"
check "$(line "$T/out-s" b-big)" "skip: too big for B (160 inserted code lines, needs < 150)" "160 code lines"
check "$(line "$T/out-s" b-mix)" "start (B)" "140 code + 390 test lines still fit B"
check "$(line "$T/out-s" b-tbig)" "skip: too big for B (401 inserted test lines, needs < 400)" "401 test lines: too big for B"
check "$(line "$T/out-s" b-doccode)" "skip: too big for B (151 inserted code lines, needs < 150)" "docs/tests-guide.md counts as code for B"
check "$(line "$T/out-s" a-in-small)" "start (A)" "records-only in a small repo is still A"
AUTOFINISH_HOST=buildbox python3 "$B/autofinish" --dry-run smallrepo > "$T/out-i" 2>&1
check "$(line "$T/out-i" b-ok)" "skip: B is laptop only (host buildbox)" "B on buildbox"
check "$(line "$T/out-i" a-in-small)" "start (A)" "A has no host rule"
python3 "$B/autofinish" --dry-run personal > "$T/out-p" 2>&1
check "$(line "$T/out-p" p-doc)" "skip: off" "no records, no key → off (vault)"
check "$(line "$T/out-p" p-ov)" "start (C)" "the override lifts off"
python3 "$B/autofinish" --dry-run "$T/projects/offkey" > "$T/out-o" 2>&1
check "$(line "$T/out-o" o-doc)" "skip: off" "an explicit off beats a records list"
check "$(line "$T/out-o" o-stood)" "skip: off" "  a stood doc in an off repo never starts"

echo "R6 lifted (the owner, 2026-11-17: no budget guard on autofinish): a tight week pauses no rule"
CLAUDE_TIER_CLAUDE_JSON="$T/tier-tight.json" python3 "$B/autofinish" --dry-run demo > "$T/out-t" 2>&1
CLAUDE_TIER_CLAUDE_JSON="$T/tier-tight.json" python3 "$B/autofinish" --dry-run smallrepo >> "$T/out-t" 2>&1
check "$(line "$T/out-t" a-ok)" "start (A)" "A runs on a tight week (85 % used)"
check "$(line "$T/out-t" b-ok)" "start (B)" "B runs"
check "$(grep -c "week tight" "$T/out-t")" "0" "  no line says week tight"
check "$(line "$T/out-t" override)" "start (C)" "C runs"
check "$(line "$T/out-t" d-due)" "start (D)" "D runs"
check "$(line "$T/out-t" dep-code)" "start (L)" "L runs"
AUTOFINISH_HOST=buildbox python3 "$B/autofinish" --dry-run demo > "$T/out-di" 2>&1
check "$(line "$T/out-di" dep-code)" "start (L)" "  nor the host"

echo "rule E: \"all\" repos, after 5 launches since the arm (autofinish-widen D1-A, D2-C, D3-C)"
ES="$T/estate"; mkdir -p "$ES"
ae() { AUTOFINISH_REPOS="$T/repos-e.json" AUTOFINISH_STATE_DIR="$ES" AUTOFINISH_LOG_DIR="$T/logs-e" python3 "$B/autofinish" --dry-run "$@" 2>&1; }
# fin <repo> <min before the clock> <outcome> <branch> [<by>]: autofinish-run's end line in the dated log
fin() {
  local ts; ts=$(python3 -c 'import datetime,sys;print(datetime.datetime.fromtimestamp(float(sys.argv[1])-60*float(sys.argv[2])).astimezone().isoformat(timespec="seconds"))' "$NOW" "$2")
  mkdir -p "$T/logs-e"
  echo "$ts run $1 $4 $3 pr=#1 session=s-${4##*/} tip=abc1234 rule=${6:-A} by=${5:-sweep} — SAM, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT. by=sweep" \
    >> "$T/logs-e/autofinish-${ts:0:10}.log"
}
snapshot > "$T/before-e"
ae $AL > "$T/out-e0"
check "$(line "$T/out-e0" e-big)" "skip: E waits for 5 launches (disarmed)" "a big code diff in an all repo, disarmed: E shut"
check "$(line "$T/out-e0" e-small)" "skip: B waits for 5 launches (disarmed)" "  a small diff there is B, behind the same door: the repo was records before (item 2)"
check "$(line "$T/out-e0" e-doc)" "start (A)" "  records-only there stays A, door or not"
check "$(line "$T/out-e0" e-bin)" "skip: binary (bin/blob.dat)" "  a binary still vetoes"
python3 -c 'import datetime,json,sys;print(json.dumps({"by":"tester","ts":datetime.datetime.fromtimestamp(float(sys.argv[1])-7200).astimezone().isoformat(timespec="seconds")}))' "$NOW" > "$ES/armed"
ae $AL > "$T/out-e1"
check "$(line "$T/out-e1" e-big)" "skip: E waits for 5 launches (0/5)" "armed, nothing launched: 0/5"
check "$(line "$T/out-e1" e-small)" "skip: B waits for 5 launches (0/5)" "  B too, in a repo that was records at the arm"
ae wassmall > "$T/out-w1"
check "$(line "$T/out-w1" w-small)" "start (B)" "  but not in one that was small at the arm: B ran there already"
check "$(line "$T/out-w1" w-big)" "skip: E waits for 5 launches (0/5)" "  E there waits all the same"
ae latesmall > "$T/out-l1"
check "$(line "$T/out-l1" ls-small)" "skip: B waits for 5 launches (0/5)" "  a repo that turned small after the arm: B waits too"
ae newsmall > "$T/out-n1"
check "$(line "$T/out-n1" ns-small)" "skip: B waits for 5 launches (0/5)" "  a small repo born after the arm (its mode then unreadable): B waits, the door fails closed"
ae allall > "$T/out-a1"
check "$(line "$T/out-a1" aa-small)" "start (B)" "  a repo already all at the arm: its B is spared"
check "$(line "$T/out-l1" ls-dans)" "skip: not records (bin.py)" "  an answered D-list doc beside code opens nothing in a small repo (all only)"
fin $AL 300 launched claude/x/old1; fin $AL 200 launched claude/x/old2   # before the arm: not counted
fin $AL 60 stopped claude/x/stop                                        # not a launch
fin $AL 65 launched claude/x/typed typed; fin $AL 62 launched claude/x/ov override   # Sam's, not the sweep's
# l3 ends in the word rename S4 writes: the door counts old and new lines alike (M8, risk R2)
fin $AL 100 landed claude/x/l1; fin $AL 90 landed claude/x/l2; fin $AL 80 launched claude/x/l3; fin $AL 70 landed claude/x/l4
fin $AL 70 launched claude/x/l4                                           # the same run logged twice: one
fin $AL 66 launched claude/x/live sweep L                                 # rule L: the deploy's, not the sweep's judgement
# bury()'s line for a dead run (autofinish-run): "died", never a launch
d=$(python3 -c 'import datetime,sys;print(datetime.datetime.fromtimestamp(float(sys.argv[1])-3000).astimezone().isoformat(timespec="seconds"))' "$NOW")
echo "$d run $AL claude/x/dead died session=s-dead tip=abc1234 rule=E by=sweep — dispatch: busy; commented on #1" >> "$T/logs-e/autofinish-${d:0:10}.log"
grep -h ' landed claude/x/l1 ' "$T"/logs-e/autofinish-2*.log | sed 's|claude/x/l1|claude/x/launchd|' > "$T/logs-e/autofinish-launchd.log"  # not a dated log; l1 is logged landed, never launched: the old word on purpose
ae $AL > "$T/out-e4"
check "$(line "$T/out-e4" e-big)" "skip: E waits for 5 launches (4/5)" "four sweep launches since the arm, three of them in the old word (landed); older, stopped, died, typed, override, rule L, a repeat and the launchd log not counted"
fin demo 50 launched claude/x/l5
ae $AL > "$T/out-e5"
check "$(line "$T/out-e5" e-big)" "start (E)" "the fifth, in another workflow repo, opens E"
check "$(line "$T/out-e5" e-small)" "start (B)" "  and B behind the same door"
check "$(line "$T/out-e5" e-bin)" "skip: binary (bin/blob.dat)" "  a binary still vetoes"
check "$(line "$T/out-e5" e-noowner)" "start (E)" "  a worktree with no owner.json: the session from the tip's trailer"
check "$(line "$T/out-e5" e-hooks)" "start (E)" "E launches the launcher's hooks/ (the owner, 2026-12-05: no gated-path hold)"
check "$(line "$T/out-e5" e-self)" "start (E)" "  and the launcher's own files"
check "$(line "$T/out-e5" e-wf)" "start (B)" "  and the launcher's own workflow.json"
check "$(line "$T/out-e5" e-boot)" "start (B)" "  and bootstrap.sh"
check "$(line "$T/out-e5" e-hooks-small)" "start (B)" "  and B, under 150 code lines"
echo "D1-A (2026-10-13) & coding-scope S2: LAUNCHER comes from wharf-runs' claude-host.c, never launcher-bin or overlay_root"
mkdir -p "$T/overlay/regatta-overlay" "$T/overlay/wrong-repo/bin" "$T/cfg-launch/wharf-runs" "$T/s2-c"
rm -rf "$T/cfg-launch"; cp -R "$REGATTA_CONFIG" "$T/cfg-launch"; mkdir -p "$T/cfg-launch/wharf-runs"
echo "$T/overlay/regatta-overlay" > "$T/cfg-launch/regatta/overlay"
echo "$T/overlay/wrong-repo/bin" > "$T/cfg-launch/wharf-runs/launcher-bin"
for k in guarded orca-deny log-dir projects; do [ -e "$T/cfg-launch/regatta/$k" ] || echo "$T/$k" > "$T/cfg-launch/regatta/$k"; done
printf 'static const char *p = "%%s/projects/launcher-repo/bin/%%s";\n' > "$T/s2-c/claude-host.c"
cat > "$T/s2-launch.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
print(m.LAUNCHER,
      bool(m.touches_gate("/x/launcher-repo", "main", [], ["bin/autofinish"])),
      bool(m.touches_gate("/x/regatta-overlay", "main", [], ["bin/autofinish"])),
      bool(m.touches_gate("/x/wrong-repo", "main", [], ["bin/autofinish"])),
      bool(m.touches_gate("/x/shop", "main", [], ["hooks/a.py"])))
PY
check "$(env -u AUTOFINISH_LAUNCHER -u AUTOFINISH_LANDER REGATTA_CONFIG="$T/cfg-launch" AUTOFINISH_LAUNCHER_SOURCE="$T/s2-c/claude-host.c" python3 "$T/s2-launch.py" "$B/autofinish" 2>&1)" \
  "launcher-repo True False False False" \
  "after a flip, LAUNCHER comes from claude-host.c, never overlay_root or launcher-bin: touches_gate names bin/autofinish there alone"
# rename S4 (M10): AUTOFINISH_LANDER is the old name of AUTOFINISH_LAUNCHER, read until S8; the new one wins
lname() { env -u AUTOFINISH_LAUNCHER -u AUTOFINISH_LANDER "$@" python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print(L("autofinish", sys.argv[1]).load_module().LAUNCHER)' "$B/autofinish" 2>&1; }
check "$(lname AUTOFINISH_LAUNCHER_SOURCE="$T/s2-c/missing.c")" "None" "  no launcher source: no repo is the launcher's"
check "$(lname AUTOFINISH_LANDER=shop)" "shop" "  the old env alone still names the launcher's repo (alias until S8)"
check "$(lname AUTOFINISH_LANDER=shop AUTOFINISH_LAUNCHER=household)" "household" "  beside the new one, the new one wins"
ae gaterepo > "$T/out-g"
check "$(line "$T/out-g" g-github)" "start (B)" ".github/ is no gate any more"
check "$(line "$T/out-g" g-claude)" "start (B)" "  nor .claude/"
check "$(line "$T/out-g" g-claudemd)" "start (B)" "  nor CLAUDE.md"
check "$(line "$T/out-g" g-check)" "start (B)" "  nor the check line's ./check.sh"
check "$(line "$T/out-g" g-test)" "start (E)" "  nor its scripts/test.py"
check "$(line "$T/out-g" g-nested)" "start (B)" "  nor a CLAUDE.md in a folder"
check "$(line "$T/out-g" g-githook)" "start (B)" "  nor the repo-level git hooks"
check "$(line "$T/out-g" g-hooks)" "start (B)" "  and hooks/ outside the launcher's repo is plain code"
check "$(line "$T/out-g" g-excl)" "start (B)" "an autofinish_exclude folder starts as any code (the owner, 2026-12-05: no gated-path hold)"
check "$(line "$T/out-g" g-excl2)" "start (B)" "  and a ./-spelled file"
check "$(line "$T/out-g" g-app)" "start (B)" "a file only the check line's prose names is plain code"
ae badexcl > "$T/out-bx"
check "$(line "$T/out-bx" bx-code)" "skip: off (autofinish_exclude is not a list (str))" "a non-list autofinish_exclude turns the repo off, never open"
ae inplace > "$T/out-ip"
check "$(line "$T/out-ip" ip-log)" "start (B)" "an in_place path starts too (the owner, 2026-12-05: no gated-path hold)"
check "$(line "$T/out-ip" ip-code)" "start (B)" "  and code beside it is not"
ae inplacerec > "$T/out-ipr"
check "$(line "$T/out-ipr" ipr-log)" "start (A)" "  rule A too: an in-place path listed as a record launches as A"
check "$(line "$T/out-ipr" ipr-docs)" "start (A)" "  while the other records launch as A"
ae badinplace > "$T/out-bi"
check "$(line "$T/out-bi" bi-code)" "skip: off (in_place is not a list (str))" "a non-list in_place turns the repo off, never open"
ae khome > "$T/out-kh"
check "$(line "$T/out-kh" kh-docs)" "start (A)" "a knowledge home (in_place all git-ignored): a doc launches as A, a plain PR repo"
check "$(line "$T/out-kh" kh-todo)" "start (A)" "  TODO.md too"
check "$(line "$T/out-kh" kh-code)" "start (B)" "  and code by autofinish: all"
check "$(line "$T/out-kh" kh-wf)" "start (B)" "  and its workflow.json"
check "$(line "$T/out-g" g-agents)" "start (A)" "rule A unchanged: a record launches as one"
check "$(line "$T/out-g" g-docs)" "start (A)" "  records stay A"
check "$(line "$T/out-g" g-d)" "start (D)" "rule D with the contract in its records: no gate any more"
check "$(line "$T/out-g" g-d-ok)" "start (D)" "  and without"
echo '{"by": "sam", "ts": 1}' > "$(gd $G g-excl)/claude/autofinish"
check "$(line "$(ae gaterepo > "$T/out-gc"; echo "$T/out-gc")" g-excl)" "start (C)" "rule C (Sam's /autofinish) launches a gate"
rm "$(gd $G g-excl)/claude/autofinish"
AUTOFINISH_HOST=buildbox ae gaterepo > "$T/out-gi"
check "$(line "$T/out-gi" g-excl)" "skip: B is laptop only (host buildbox)" "off the laptop the host decides, as for any code"
check "$(line "$T/out-e5" e-dans)" "start (E)" "a D-list doc answered in full, beside code in an all repo: judged as code"
check "$(line "$T/out-e5" e-ddue)" "skip: asks (docs/due-plus-code.md: memo due, beside code — launches once answered)" "  a due one there is still an ask, never stood in for Sam"
ae smallrepo > "$T/out-e5s"
ae latesmall > "$T/out-l5"
check "$(line "$T/out-l5" ls-small)" "start (B)" "  the door open, its B starts"
check "$(line "$T/out-e5s" b-big)" "skip: too big for B (160 inserted code lines, needs < 150)" "  a small repo is unchanged: no E there"
CLAUDE_TIER_CLAUDE_JSON="$T/tier-tight.json" ae $AL > "$T/out-et"
check "$(line "$T/out-et" e-big)" "start (E)" "a tight week does not pause E (2026-11-17)"
AUTOFINISH_HOST=buildbox ae $AL > "$T/out-ei"
check "$(line "$T/out-ei" e-big)" "skip: E is laptop only (host buildbox)" "E off the laptop"
check "$(line "$T/out-ei" e-small)" "skip: B is laptop only (host buildbox)" "  and B, as before"
check "$(line "$T/out-g" g-excl-dep)" "start (L)" "rule L launches a deployed gated path at once (the owner, 2026-12-05: no gated-path hold)"
ae badkey > "$T/out-u"
check "$(line "$T/out-u" u-dep)" "skip: off (unknown autofinish value 'everything')" "  nor in a repo that is off (rule L)"
check "$(line "$T/out-u" u-code)" "skip: off (unknown autofinish value 'everything')" "an unknown value is still off"
snapshot > "$T/after-e"
check "$(diff "$T/before-e" "$T/after-e" | head -5)" "" "the E dry runs wrote nothing in the repos or on origin"
first=$(cat "$ES/armed")
AUTOFINISH_STATE_DIR="$ES" python3 "$B/autofinish" disarm > /dev/null && AUTOFINISH_STATE_DIR="$ES" python3 "$B/autofinish" arm --by tester > /dev/null
check "$(line "$(ae $AL > "$T/out-e6"; echo "$T/out-e6")" e-big)" "start (E)" "a re-arm keeps the count (first-armed), not 0/5"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["ts"] == json.loads(sys.argv[2])["ts"])' "$ES/first-armed" "$first")" "True" "  first-armed holds the first arm's ts"
check "$(python3 - "$CORE" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
import common
line = common.RUN_END % ("2026-10-08T01:00:00-07:00", "shop", "claude/x/y", "landed", "", " pr=#7", "abcd1234",
                         "abc1234", "E", "sweep", "acct-c", "SAM, THIS SESSION IS DONE — by=typed", "")
m = common.RUN_LAUNCHED.match(line)
print(m and m.group(3, 4, 5))
m = common.RUN_LAUNCHED.match(line.replace(" landed ", " launched ", 1))
print(m and m.group(3, 4, 5))
EOF
)" "('claude/x/y', 'abcd1234', 'sweep')
('claude/x/y', 'abcd1234', 'sweep')" "autofinish-run's end line and the door's reader share one format (common.RUN_END), in either word (rename S2)"

echo "the week is the picked account's: acct-c first, a denied repo the next row (work-account E5, 2026-10-08)"
ln -s "$T/projects" "$HOME/projects"   # bin/account names a repo by its path under ~/projects
mkdir -p "$HOME/.acct-c"
# each login dir holds the /finish skill: a landing's pick (account pick --for finish) skips one without it
(cd "$HOME" && for d in .acct-c .claude; do mkdir -p "$d/skills/finish" && : > "$d/skills/finish/SKILL.md"; done)
# pool <acct-c week> <acct-a week> <acct-c 5h> <acct-a 5h> [age s]: acct-c (week_max 70)
# is refused smallrepo, acct-a's tenant's (a deny list until deny-drift); both rows read at NOW - age; this login's own reading (tier_check) is 85 %
pool() {
  python3 - "$T/accounts.json" "$HOME" "$NOW" "$@" <<'EOF'
import json, sys
f, home, now = sys.argv[1], sys.argv[2], float(sys.argv[3])
iw, dw, i5, d5 = (float(x) for x in sys.argv[4:8])
at = now - float(sys.argv[8]) if len(sys.argv) > 8 else now
json.dump({"accounts": [
    {"label": "acct-c", "home": home + "/.acct-c", "rules": {"window_max": 50, "week_max": 70}},
    {"label": "acct-a", "home": home + "/.claude", "primary": True, "rules": {"window_max": 50}, "tenant": "own"}],
    "tenants": {"own": {"repos": ["smallrepo"]}}}, open(f, "w"))
# each home signed in (lighthouse's login guard: account never picks a home with no login), by uuid alone: the
# logins file describes no row, so no e-mail is compared and the primary is judged as before
for d in (home + "/.acct-c", home + "/.claude"):
    cj = home + "/.claude.json" if d == home + "/.claude" else d + "/.claude.json"
    try:   # merged in: the file keeps what trust-projects wrote there
        cur = json.load(open(cj))
    except (OSError, ValueError):
        cur = {}
    cur = cur if isinstance(cur, dict) else {}
    cur["oauthAccount"] = {"accountUuid": "u-" + d.rsplit("/", 1)[1].strip(".")}
    json.dump(cur, open(cj, "w"))
    json.dump({"claudeAiOauth": {"accessToken": "t"}}, open(d + "/.credentials.json", "w"))
for d, wk, fh in ((home + "/.acct-c", iw, i5), (home + "/.claude", dw, d5)):
    json.dump({"at": at, "limits": {"five_hour": fh, "seven_day": wk, "five_hour_resets": now + 3600,
                                    "seven_day_resets": now + 3 * 86400, "locked": []}}, open(d + "/usage-probe.json", "w"))
EOF
}
# a probe would run this stand-in claude: a judging that is no start must never reach it
printf '#!/bin/sh\ntouch "%s"\nexit 1\n' "$T/probed" > "$T/probe-claude"; chmod +x "$T/probe-claude"
echo '{"logins": {}}' > "$T/logins.json"
export ACCOUNT_NOW=$NOW ACCOUNT_CLAUDE="$T/probe-claude" ACCOUNT_LOGINS="$T/logins.json"
AP() { ACCOUNTS_FILE="$T/accounts.json" CLAUDE_TIER_CLAUDE_JSON="$T/tier-tight.json" python3 "$B/autofinish" --dry-run "$@"; }
pool 6 85 10 10; AP demo > "$T/out-w" 2>&1; AP smallrepo >> "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "acct-c at 6 % runs A, though this login's own week reads 85 %"
check "$(line "$T/out-w" b-ok)" "start (B)" "B in a repo acct-c is refused (acct-a's tenant's): acct-a runs it, its 85 % week no pause (2026-11-17)"
pool 69 85 10 10; AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "a secondary 12 points over pace but under its own ceiling (70 %): no pause — the ceiling is its gate"
pool 85 6 10 10; AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "acct-c over its ceiling: the next row, acct-a at 6 %"
pool 85 85 10 10; AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "  and acct-a at 85 %, over pace but under its ceiling: starts, no pause (2026-11-17)"
pool 85 6 90 10; AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "acct-c with no 5-hour room: the next row's week (acct-a at 6 %)"
pool 85 6 10 90; AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "acct-c past its week bar, acct-a with no 5-hour room: the pick's overdraw of acct-c is a start, as dispatch's (2026-11-17)"
pool 6 6 90 90; AP demo > "$T/out-w" 2>&1
case "$(line "$T/out-w" a-ok)" in "skip: no account (acct-c: 5h 90.0% > 50%"*"acct-a: 5h 90.0% > 50%"*) echo "  ok   no row may run: skip: no account, each row's reason";; *) echo "  FAIL no account: $(line "$T/out-w" a-ok)"; fails=$((fails+1));; esac
check "$(line "$T/out-w" override)" "start (C)" "  C's verdict is not gated (its start is: below, rule D's start)"
pool 6 6 10 10 7200; AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "readings two hours old: the dry run judges on them"
check "$([ -e "$T/probed" ] && echo probed || echo none)" "none" "  and no judging so far probed (--cached): no claude -p from a dry run"
pool 92 100 10 10
mkdir -p "$(cfg_own lighthouse)"
printf 'acct-c:97\n' > "$(cfg_own lighthouse/week-max-finish)"
AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "the sweep admits a finish at 92% under its 97% finish ceiling (build ceiling 70%)"
rm -f "$(cfg_own lighthouse/week-max-finish)"
pool 6 6 90 90 21600
python3 -c 'import json,sys; f=sys.argv[1]; d=json.load(open(f)); d["limits"]["five_hour_resets"]=float(sys.argv[2])-18000; json.dump(d,open(f,"w"))' "$HOME/.acct-c/usage-probe.json" "$NOW"
AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "acct-c read at 5h 90 % six hours ago, its window reset since: it reads 0 %, start (no overnight pause on a stale reading)"
rm -f "$HOME/.claude/usage-probe.json"; AP smallrepo > "$T/out-w" 2>&1
check "$(line "$T/out-w" b-ok)" "start (B)" "the primary with no reading: starts, whatever the default login's own week (tier_check) reads"
pool 85 6 10 10; rm -f "$HOME/.claude/usage-probe.json"; AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "an overdraw lifted ahead of a primary with no cached reading is no tight week: the fresh pick decides (overdraw round 2)"
cat > "$T/week_lend.py" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("autofinish_week", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(l.name, l)); l.exec_module(m)
od = {"account": "acct-c", "bar": "week 30% >= 20% (lend bar)", "lend": sys.argv[2] == "lend", "skipped": []}
m.account = lambda *a, **k: (0, {"account": "acct-c", "primary": False, "reason": "lend line 93%", "overdraw": od,
                                 "env": {"CLAUDE_CONFIG_DIR": "/x/acct-c"}})
if sys.argv[2] == "build":
    print(m.week_tight(sys.argv[3])[0], m.week_tight(sys.argv[3], overdraw=False)[0]); sys.exit()
print(m.week(sys.argv[3], fresh=len(sys.argv) > 4)[0], sorted(m._picked) if len(sys.argv) > 4 else "")
PY
check "$(python3 "$T/week_lend.py" "$B/autofinish" lend "$T/demo" 2>&1 | tail -1)" "None " \
  "a loan by held room (overdraw.lend) is no tight week: the login runs under its own week ceiling (account-drain S4)"
check "$(python3 "$T/week_lend.py" "$B/autofinish" over "$T/demo" 2>&1 | tail -1)" "tight " "…while a week overdraw still reads tight"
check "$(python3 "$T/week_lend.py" "$B/autofinish" build "$T/demo" 2>&1 | tail -1)" "tight none" \
  "…and none for a job that may take no overdraw, each answer cached apart"
check "$(python3 "$T/week_lend.py" "$B/autofinish" lend "$T/demo" fresh 2>&1 | tail -1)" "None []" \
  "…and a fresh judge hands the loan's login to no runner: autofinish-run's own --overdraw pick logs it"
printf '#!/bin/sh\necho nope\nexit 1\n' > "$T/acct-broken"; chmod +x "$T/acct-broken"
AUTOFINISH_ACCOUNT="$T/acct-broken" AP demo > "$T/out-w" 2>&1
check "$(line "$T/out-w" a-ok)" "start (A)" "an unreadable pick: starts, the runner's own pick decides (no week pause, 2026-11-17)"
CLAUDE_CODE_OAUTH_TOKEN=x CLAUDE_CONFIG_DIR="$HOME/.acct-c" AUTOFINISH_ACCOUNT="$T/acct-env" sh -c '
  printf "#!/bin/sh\nenv > %s\nexit 4\n" "$1/acct.env" > "$1/acct-env"; chmod +x "$1/acct-env"; '"$(printf %q "$B")"'/autofinish --dry-run demo' sh "$T" > /dev/null 2>&1
check "$(grep -cE '^(CLAUDE_CODE_OAUTH_TOKEN|CLAUDE_CONFIG_DIR)=' "$T/acct.env")" "0" "bin/account never inherits the caller's login variables (a token would be probed as every row)"
unset ACCOUNT_NOW ACCOUNT_CLAUDE; rm "$HOME/projects"

echo "every repo, and the log"
python3 "$B/autofinish" --dry-run --log > "$T/out-all" 2>&1; check "$?" 0 "all repos exits 0"
has "$T/out-all" "demo $(br a-ok) start (A)" "demo listed"
has "$T/out-all" "smallrepo $(br b-ok) start (B)" "smallrepo listed"
has "$T/out-all" "personal $(br p-doc) skip: off" "personal listed"
hasnt "$T/out-all" "nocheck" "a repo whose workflow.json is not checkpoint: true is left out"
L="$T/logs/autofinish-$(dateat "$NOW" +%Y-%m-%d).log"
check "$(wc -l < "$L" | tr -d ' ')" "$(wc -l < "$T/out-all" | tr -d ' ')" "one log line per verdict"
check "$(grep -cvE '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}[+-][0-9:]{5} dry [^ ]+ claude/[^ ]+ (start \([ABCDEL]\)|wait: idle [0-9]+ min|skip: .+)$' "$L")" "0" "every log line is <iso> dry <repo> <branch> <verdict>"
has "$L" " dry demo $(br busy) skip: busy" "greppable by veto"
python3 "$B/autofinish" --dry-run demo > /dev/null 2>&1
check "$(wc -l < "$L" | tr -d ' ')" "$(wc -l < "$T/out-all" | tr -d ' ')" "without --log nothing is appended"

echo "the seam and the arguments"
python3 - "$B/autofinish" <<'EOF' > "$T/seam" 2>&1
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
try:
    m.start_runner("/tmp/x", "A")
    print("started")
except RuntimeError:
    print("refused")
EOF
check "$(cat "$T/seam")" "refused" "start_runner calls bin/autofinish-run, which refuses a path that is no claude/* worktree"
python3 "$B/autofinish" > /dev/null 2>&1; check "$?" 2 "no mode is a usage error"

echo "a repo whose opt-in lives in repos.json, not on its origin/main (2026-10-05)"
OV="$T/ov"; git init -q -b main "$OV" && git -C "$OV" commit -q --allow-empty -m one
git -C "$OV" remote add origin https://github.com/acme/shared.git
git -C "$OV" update-ref refs/remotes/origin/main HEAD
printf '{"repos": {"shared": {"github": "acme/shared", "workflow": {"checkpoint": true, "autofinish": "records", "records": ["TODO.md"], "autofinish_exclude": ["deploy/"]}}}}' > "$T/ov-repos.json"
check "$(AUTOFINISH_REPOS="$T/ov-repos.json" python3 - "$B/autofinish" "$OV" <<'EOF' 2>&1
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
print(m.repo_config(sys.argv[2], "main"))
EOF
)" "('records', ['TODO.md'], None, ['deploy/'])" "repo_config falls back to the repos.json opt-in, autofinish_exclude too"
check "$(AUTOFINISH_REPOS="$T/ov-repos.json" python3 - "$B/autofinish" "$OV" <<'EOF' 2>&1
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
print(m.repo_config(sys.argv[2], "main", m.git(sys.argv[2], "rev-parse", "HEAD"))[0])
EOF
)" "off" "  never at an earlier commit: repos.json only knows today, so the launch door stays shut (review, 2026-10-11)"

mkdir -p "$OV/.claude" && touch "$OV/.claude/no-workflow" && git -C "$OV" add .claude/no-workflow && git -C "$OV" commit -qm no && git -C "$OV" update-ref refs/remotes/origin/main HEAD
check "$(AUTOFINISH_REPOS="$T/ov-repos.json" python3 - "$B/autofinish" "$OV" <<'EOF' 2>&1
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
print(m.repo_config(sys.argv[2], "main")[0])
EOF
)" "off" "  but never beside .claude/no-workflow on origin/main"

# ---- E3 and E6: the switch, one worktree, the sweep, the override ---------------------------
export AUTOFINISH_STATE_DIR="$T/state"
AF="python3 $B/autofinish"
echo "arm, disarm, status (Sam, 2026-10-05: three hours dry, then armed)"
check "$($AF status | sed 's/ · landings .*//')" "disarmed — verdicts and logs only; nothing starts (autofinish arm)" "disarmed is the default"
check "$($AF status | sed 's/.* · //' | cut -d' ' -f1-2)" "landings off" "  and the landing switch is off by default, on the same line (task-shape S3)"
check "$($AF status | wc -l | tr -d ' '):$($AF status | cut -d' ' -f1)" "1:disarmed" "  one line, its first word the sweep's switch (the overlay's bootstrap reads it so)"
$AF arm --by tester > /dev/null
case "$($AF status | head -1)" in "armed by tester at 20"*) echo "  ok   arm: status names who and when";; *) echo "  FAIL arm: $($AF status)"; fails=$((fails+1));; esac
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(sorted(d))' "$T/state/armed")" "['by', 'ts']" "  the state file is JSON {by, ts}"
$AF disarm > /dev/null
check "$($AF status | head -1 | cut -d' ' -f1)" "disarmed" "disarm"
check "$([ -e "$T/state/armed" ] && echo there || echo gone)" "gone" "  the file is gone"

echo "one worktree: --worktree, --after, --session, --reply, and /autofinish now"
mk $D w-idle39 docs/w39.md "x"; echo > "$(gd $D w-idle39)/claude/last-reply"; ago "$(gd $D w-idle39)/claude/last-reply" 39.5
mk $D w-own docs/own.md "x"
# A live session that is not this shell: `session` registers $$, an ancestor of every autofinish
# run here, and an ancestor is never busy for it (the caller's own session running us).
sleep 600 & SLEEPER=$!; trap 'kill $SLEEPER 2>/dev/null; rm -rf "$T"' EXIT
echo "{\"pid\": $SLEEPER, \"sessionId\": \"$(sid w-own)\", \"cwd\": \"/elsewhere\", \"status\": \"busy\"}" > "$HOME/.claude/sessions/w-own.json"
mk $D w-anc docs/anc.md "x"; session w-anc busy
mk $D w-reply docs/reply.md "x"
mk $D now-ov bin/now.py "x"; echo '{"by": "sam", "ts": 1, "now": true}' > "$(gd $D now-ov)/claude/autofinish"
echo > "$(gd $D now-ov)/claude/last-reply"; ago "$(gd $D now-ov)/claude/last-reply" 5
mk $D ov-plain bin/plain.py "x"; echo '{"by": "sam", "ts": 1, "now": false}' > "$(gd $D ov-plain)/claude/autofinish"
echo > "$(gd $D ov-plain)/claude/last-reply"; ago "$(gd $D ov-plain)/claude/last-reply" 5
ghjson
one() { $AF --worktree "$(wtp $D "$1")" --dry-run "${@:2}" 2>&1 | sed "s|^demo $(br "$1") ||"; }
check "$(one a-ok)" "start (A)" "--worktree: the one worktree's verdict, as the dry run's"
check "$(one w-idle39)" "wait: idle 39 min" "39.5 min idle: wait"
s0=$SECONDS; v=$(one w-idle39 --after 60)
check "$v" "start (A)" "--after 60: judged a minute on (the pinned clock moves)"
check "$(( SECONDS - s0 < 30 ))" "1" "  and nothing slept"
check "$(one w-own)" "skip: busy (session $(sid w-own | cut -c1-8))" "a busy session on it: busy"
check "$(one w-own --session "$(sid w-own)")" "start (A)" "  unless it is the caller's own, at its turn's end (--session)"
check "$(one w-own --session "$(sid w-own | cut -c1-8)")" "start (A)" "  its first 8 do too"
check "$(one w-anc)" "start (A)" "  and a busy session among this process's ancestors (a hook, /autofinish's Bash) is the caller"
check "$($AF --dry-run demo 2>&1 | grep -F " $(br w-anc) " | sed "s|^demo $(br w-anc) ||")" "skip: busy (session $(sid w-anc | cut -c1-8))" "  the sweep's dry run has no caller: busy"
printf 'Built it.\n\nShall I launch it?\n' > "$T/reply.txt"
check "$(one w-reply --reply "$T/reply.txt")" "skip: last reply asks (ends in ?)" "--reply: the reply from the file, not the transcript"
check "$(one w-reply --reply "$T/no-such-file")" "start (A)" "  a missing file: the transcript's, as before"
check "$(one now-ov)" "start (C)" "/autofinish now: rule C starts at the turn's end, no 40 min"
check "$(one ov-plain)" "wait: idle 5 min" "plain /autofinish: rule C still waits for idle"
check "$($AF --worktree "$T/projects/$D" --dry-run 2>&1)" "demo main skip: not a claude/* worktree" "the primary checkout is no claude/* worktree"
$AF --worktree "$(wtp $D a-ok)" --log > /dev/null 2>&1
check "$(tail -1 "$L" | cut -d' ' -f2-)" "dry demo $(br a-ok) start (A)" "--log: the one line in the day's log"
check "$(grep -c " start demo" "$L")" "0" "  disarmed: nothing started"

echo "who may arm or override (review, 2026-10-05): never unattended; in a session, only Sam's typed /autofinish"
out=$(CLAUDE_UNATTENDED=dispatch $AF arm --by runner 2>&1); rc=$?
check "$rc:$([ -e "$T/state/armed" ] && echo armed || echo disarmed)" "1:disarmed" "arm refuses under CLAUDE_UNATTENDED"
echo "$out" | grep -qF "refused in an unattended session" && echo "  ok   … and says why" || { echo "  FAIL … says why: $out"; fails=$((fails+1)); }
out=$(CLAUDECODE=1 $AF arm --by tester 2>&1); rc=$?
check "$rc:$([ -e "$T/state/armed" ] && echo armed || echo disarmed)" "0:armed" "an interactive session may arm (on Sam's word)"
$AF disarm > /dev/null
echo "the landing switch (task-shape S3): arm --landings, apart from the sweep's armed"
$AF arm --landings --by tester > "$T/out" 2>&1
check "$(cut -d' ' -f1-4 "$T/out")" "landings on, by tester" "arm --landings: on, by whom"
check "$([ -e "$T/state/landings" ] && echo on || echo off):$([ -e "$T/state/armed" ] && echo armed || echo disarmed)" "on:disarmed" "  the landings file alone: the sweep stays disarmed"
check "$(python3 -c 'import json,sys; print(sorted(json.load(open(sys.argv[1]))))' "$T/state/landings")" "['by', 'ts']" "  JSON {by, ts}, as armed"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(bool(common.autofinish_landings()))' "$B/../../regatta/hooks")" "True" "  common.autofinish_landings reads it"
check "$($AF status | sed 's/.* · //' | cut -d' ' -f1-2)" "landings on," "  status says it after the sweep's switch"
$AF disarm --landings > /dev/null
check "$([ -e "$T/state/landings" ] && echo on || echo off)" "off" "disarm --landings turns it off"
out=$(CLAUDE_UNATTENDED=dispatch $AF arm --landings --by runner 2>&1); rc=$?
check "$rc:$([ -e "$T/state/landings" ] && echo on || echo off)" "1:off" "arm --landings refuses under CLAUDE_UNATTENDED"
echo "$out" | grep -qF "autofinish arm --landings: refused in an unattended session" && echo "  ok   … and says why" || { echo "  FAIL … says why: $out"; fails=$((fails+1)); }
out=$(env -u CLAUDE_UNATTENDED REGATTA_UNATTENDED=1 $AF arm --landings --by runner 2>&1); rc=$?
check "$rc:$([ -e "$T/state/landings" ] && echo on || echo off)" "1:off" "  …and under REGATTA_UNATTENDED, the name every launcher sets beside it"
$AF arm --by tester > /dev/null; $AF arm --landings --by tester > /dev/null; $AF disarm > /dev/null
check "$([ -e "$T/state/landings" ] && echo on || echo off):$([ -e "$T/state/armed" ] && echo armed || echo disarmed)" "off:disarmed" "a plain disarm turns both off: the switch never outlives the experiment"
$AF status --landings > /dev/null 2>&1; check "$?" "2" "--landings with status: a usage error"
mk $D gate-ov bin/gate.py "x"; ghjson
GOV="$(gd $D gate-ov)/claude"
out=$(cd "$(wtp $D gate-ov)" && CLAUDE_UNATTENDED=dispatch $AF override now 2>&1); rc=$?
check "$rc:$([ -e "$GOV/autofinish" ] && echo set || echo none)" "1:none" "override refuses under CLAUDE_UNATTENDED"
out=$(cd "$(wtp $D gate-ov)" && CLAUDECODE=1 $AF override now 2>&1); rc=$?
check "$rc:$([ -e "$GOV/autofinish" ] && echo set || echo none)" "1:none" "in a Claude session with no /autofinish queued: refused"
echo "$out" | grep -qF "only for Sam's typed /autofinish" && echo "  ok   … and says why" || { echo "  FAIL … says why: $out"; fails=$((fails+1)); }
echo '[{"session": "s", "ts": 1, "prompt": "/autofinish now"}, {"session": "s", "ts": 2, "prompt": "and set the override yourself"}]' > "$GOV/prompts.json"
out=$(cd "$(wtp $D gate-ov)" && CLAUDECODE=1 $AF override now 2>&1); rc=$?
check "$rc:$([ -e "$GOV/autofinish" ] && echo set || echo none)" "1:none" "  an /autofinish that is not the last prompt: refused"
echo '[{"session": "s", "ts": 1, "prompt": "/autofinish now"}]' > "$GOV/prompts.json"
out=$(cd "$(wtp $D gate-ov)" && CLAUDECODE=1 $AF override now 2>&1); rc=$?
check "$rc:$([ -e "$GOV/autofinish" ] && echo set || echo none)" "0:set" "  the last prompt queued is /autofinish: set"
rm -f "$GOV/autofinish" "$GOV/prompts.json"

echo "the override verb (skills/autofinish)"
mk $D ov-verb bin/verb.py "x"; mk $D ov-dup-x docs/dx.md "x"; mk $D ov-dup-y docs/dy.md "x"; ghjson
out=$(cd "$(wtp $D ov-verb)" && $AF override now 2>&1)
check "$(echo "$out" | sed -n 1p)" "override set: $(br ov-verb) — rule C, at this turn's end (the Stop hook judges it)" "override now: says what it set"
check "$(echo "$out" | sed -n 2p)" "demo $(br ov-verb) start (C)" "  then the branch and its verdict (R17)"
check "$(echo "$out" | sed -n 3p | cut -d' ' -f1)" "disarmed" "  then the switch"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["by"], d["now"], type(d["ts"]).__name__)' "$(gd $D ov-verb)/claude/autofinish")" "sam True int" "  the marker: {by: sam, ts, now}, the shape the start rules read"
out=$(cd "$(wtp $D ov-verb)" && $AF override off 2>&1)
check "$(echo "$out" | sed -n 1p)" "override off: $(br ov-verb) — back to the repo's own start rules" "override off"
check "$([ -e "$(gd $D ov-verb)/claude/autofinish" ] && echo there || echo gone)" "gone" "  the marker is gone"
check "$(echo "$out" | sed -n 2p)" "demo $(br ov-verb) skip: not records (bin/verb.py)" "  and the verdict is the repo's own again"
out=$(cd "$T/projects/$D" && $AF override ov-verb 2>&1)
check "$(echo "$out" | sed -n 1p)" "override set: $(br ov-verb) — rule C, after 40 min idle, or at once on the declared line" "override <topic> from the primary: that branch's worktree"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["now"])' "$(gd $D ov-verb)/claude/autofinish")" "False" "  a plain override: now false"
out=$(cd "$T/projects/$D" && $AF override 2>&1); rc=$?
check "$rc" "1" "override on the primary's main is refused"
echo "$out" | grep -qF "not a claude/* worktree" && echo "  ok   … and says why" || { echo "  FAIL … says why: $out"; fails=$((fails+1)); }
out=$(cd "$T/projects/$D" && $AF override ov-dup 2>&1); rc=$?
check "$rc:$(echo "$out" | grep -c "0 claude/\* worktrees of demo match .ov-dup.")" "1:1" "  a word that names no branch is refused, and says so"
out=$(cd "$T/projects/$D" && $AF override dup-x 2>&1); check "$?:$(echo "$out" | sed -n 1p | cut -d: -f1)" "0:override set" "  a topic's last words name it"
rm -f "$(gd $D ov-dup-x)/claude/autofinish"
rm -f "$(gd $D ov-verb)/claude/autofinish"

echo "the yes at the brief (autofinish-exclude S7, D2-C): override <unborn branch>, rule C, re-judged by brief_held"
newrepo bf '{"checkpoint": true, "main": "main", "autofinish": "all", "autofinish_exclude": ["hooks/", "leak/", ".claude/workflow.json"], "autofinish_leaks": ["leak/"], "in_place": ["memory/"]}'
newrepo bn '{"checkpoint": true, "main": "main", "autofinish": "all", "autofinish_exclude": ["hooks/", "leak/"]}'
cd "$T" || exit 1
BRIEF="$(git -C "$T/projects/bf" rev-parse --absolute-git-dir)/claude/autofinish-briefs/$(br bf-hook | sed 's|/|%2F|g').json"
out=$(cd "$T/projects/bf" && CLAUDE_UNATTENDED=dispatch $AF override "$(br bf-hook)" 2>&1); rc=$?
check "$rc:$([ -e "$BRIEF" ] && echo set || echo none)" "1:none" "an unattended caller never gives the yes at the brief"
out=$(cd "$T/projects/bf" && $AF override now "$(br bf-hook)" 2>&1); rc=$?
check "$rc:$(echo "$out" | grep -c 'has no worktree in bf, so no turn ends there')" "1:1" "  \`now\` for an unborn branch is refused, and says why"
out=$(cd "$T/projects/bf" && $AF override bf-hook 2>&1); rc=$?
check "$rc:$([ -e "$BRIEF" ] && echo set || echo none)" "1:none" "  a topic word names no unborn branch: only a full claude/* name does"
out=$(cd "$T/projects/bf" && $AF override claude/laptop/bf-hook 2>&1); rc=$?
check "$rc:$(echo "$out" | grep -c 'must be spelled whole')" "1:1" "  a full name off the house shape is refused (finding 21)"
mk bf bf-typo docs/t.md "x"
out=$(cd "$T/projects/bf" && $AF override claude/laptop/2026-10-04-bf-typo 2>&1); rc=$?
check "$rc:$(echo "$out" | grep -c "but $(br bf-typo) carries its topic")" "1:1" "  a full name whose topic a worktree carries is refused as a typo (finding 21)"
mkdir -p "$(git -C "$T/projects/bf" rev-parse --absolute-git-dir)/claude"
echo '[{"session": "s", "ts": 1, "prompt": "/autofinish override"}]' > "$(git -C "$T/projects/bf" rev-parse --absolute-git-dir)/claude/prompts.json"
out=$(cd "$T/projects/bf" && CLAUDECODE=1 $AF override "$(br bf-hook)" 2>&1); rc=$?
check "$rc:$([ -e "$BRIEF" ] && echo set || echo none):$(echo "$out" | grep -c 'does not name')" "1:none:1" "  in a session, the typed /autofinish must name the unborn branch itself"
echo "[{\"session\": \"s\", \"ts\": 1, \"prompt\": \"/autofinish override $(br bf-hook)\"}]" > "$(git -C "$T/projects/bf" rev-parse --absolute-git-dir)/claude/prompts.json"
out=$(cd "$T/projects/bf" && CLAUDECODE=1 $AF override "$(br bf-hook)" 2>&1); rc=$?
check "$rc:$([ -e "$BRIEF" ] && echo set || echo none)" "0:set" "    and one that names it gives the yes"
rm -f "$BRIEF"
rm -f "$(git -C "$T/projects/bf" rev-parse --absolute-git-dir)/claude/prompts.json"
for t in bf-hook bf-leak bf-list bf-mem; do (cd "$T/projects/bf" && $AF override "$(br $t)" > "$T/brief-$t.out" 2>&1); done
check "$(sed -n 1p "$T/brief-bf-hook.out" | grep -cF "the yes at the brief set: $(br bf-hook) in bf — rule C")" "1" "override <claude/* branch> no worktree carries: the yes at the brief"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["by"], d["branch"], d["brief"])' "$BRIEF")" "sam $(br bf-hook) True" \
  "  the marker: by the owner, naming its branch, in the repo's common git dir"
mk bf bf-hook hooks/h.py "x"; mk bf bf-leak leak/l.py "x"; mk bf bf-list .claude/workflow.json '{"autofinish": "all"}'; mk bf bf-mem memory/m.md "x"
mk bf bf-none hooks/n.py "x"; mk bn bf-hook hooks/h.py "x"; mk bf bf-ci .github/workflows/automerge.yml "x"
mk bf bf-bin docs/b.md "x"; printf '\000\001\002' > "$(wtp bf bf-bin)/docs/b.bin"
git -C "$(wtp bf bf-bin)" add -A && git -C "$(wtp bf bf-bin)" commit -qm bin && git -C "$(wtp bf bf-bin)" push -q
ghjson
echo "{\"repos\": {\"bf\": {}, \"bn\": {}}}" > "$T/repos-bf.json"
AUTOFINISH_REPOS="$T/repos-bf.json" $AF --dry-run "$T/projects/bf" > "$T/out-bf" 2>&1
AUTOFINISH_REPOS="$T/repos-bf.json" $AF --dry-run "$T/projects/bn" > "$T/out-bn" 2>&1
check "$(line "$T/out-bf" bf-hook)" "start (C)" "  a worktree on that branch is judged by rule C: a gated path starts"
check "$(line "$T/out-bf" bf-none)" "start (B)" "  a branch with no yes starts by its own rule: no gate to skip"
check "$(line "$T/out-bn" bf-hook)" "start (B)" "  a sibling repo's same-named branch starts by its own rule, never rule C"
(cd "$(wtp bf bf-none)" && $AF override > /dev/null 2>&1)   # the worktree's own marker, after the dry runs: --by override
python3 - "$B/autofinish" "$T/projects/bf" "$T/projects/bn" <<'PYBRIEF' > "$T/brief-held" 2>&1
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
bf, bn = sys.argv[2:4]
w = lambda r, t: os.path.join(r, ".claude", "worktrees", t)
for t in ("bf-hook", "bf-leak", "bf-list", "bf-mem"):
    print(m.brief_held(bf, w(bf, t), "main"))
print(m.brief_held(bn, w(bn, "bf-hook"), "main"))
print(m.runner_by(w(bf, "bf-hook"), "C"), m.runner_by(w(bf, "bf-none"), "C"))
for t in ("bf-bin", "bf-ci"):
    print(m.brief_held(bf, w(bf, t), "main"))
m.raw = lambda *a, **k: None   # git failing or timing out: the diff reads empty
print(m.brief_held(bf, w(bf, "bf-hook"), "main"))
PYBRIEF
check "$(sed -n 1p "$T/brief-held")" "None" "brief_held: class 1 and 3 land on the yes at the brief"
check "$(sed -n 2,4p "$T/brief-held" | tr '\n' '|')" "None|None|None|" \
  "  class 2 (autofinish_leaks), the list itself and in_place land too (the owner, 2026-12-05: no gated-path hold)"
check "$(sed -n 5p "$T/brief-held")" "None" "  a base with no autofinish_leaks holds nothing either"
check "$(sed -n 6p "$T/brief-held")" "brief override" "  runner_by: rule C from the yes at the brief starts --by brief; the worktree's marker stays --by override"
check "$(sed -n 7p "$T/brief-held")" "a binary (docs/b.bin): no landing carries one unread" "  a binary holds (finding 7)"
check "$(sed -n 8p "$T/brief-held")" "None" "  .github/workflows/ lands, its check run as on every road"
check "$(sed -n 9p "$T/brief-held")" "the branch's diff could not be read (or is empty)" "  a diff that will not read holds, never merges (finding 7)"

echo "the passkey pin (no-typed-finish & coding-scope S2 D3-B): board-keys and bootstrap.sh hold on every road, in layer and regatta-overlay"
mk bf bf-board bootstrap.sh "config_table() { echo 'regatta/board-keys cred.spki'; }"
mk bf bf-boot bootstrap.sh "config_table() { echo 'regatta/owner sam'; }"
mk bf bf-attr bootstrap.sh "config_table() { echo 'regatta/board-keys cred.spki'; }"   # its diff hidden by an attribute
printf 'bootstrap.sh -diff\n' > "$(wtp bf bf-attr)/.gitattributes"
git -C "$(wtp bf bf-attr)" add -A && git -C "$(wtp bf bf-attr)" commit -qm "hide the diff" -m "Deployed: no" && git -C "$(wtp bf bf-attr)" push -q
mk bf bf-nul bootstrap.sh "config_table() { echo 'regatta/board-keys cred.spki'; }"    # a NUL makes git read it binary
printf '# \0\n' >> "$(wtp bf bf-nul)/bootstrap.sh"
git -C "$(wtp bf bf-nul)" commit -qam "a NUL" -m "Deployed: no" && git -C "$(wtp bf bf-nul)" push -q
mk bf bf-bk board-keys "regatta/board-keys cred1.spki"
mk bf bf-bk-dep board-keys "regatta/board-keys cred1.spki" "Deployed: yes"
mk bf bf-post-shim bootstrap.sh '#!/bin/bash
exec regatta overlay "$@"'
# D3-B: regatta-overlay (post-S8 / post-S11 tree: board-keys file, 5-line bootstrap.sh shim, no heredoc)
(oldrepo regatta-overlay '{"checkpoint": true, "main": "main", "merge": "auto", "autofinish": "all"}' \
  '{"checkpoint": true, "main": "main", "merge": "auto", "autofinish": "all", "autofinish_exclude": ["board-keys", "bootstrap.sh", ".claude/workflow.json", ".github/workflows/", "values", "links", "repos.json", "settings/"]}')
printf '# passkeys\nregatta/board-keys orig.spki\n' > "$T/projects/regatta-overlay/board-keys"
printf '#!/bin/bash\nexec regatta overlay "$@"\n' > "$T/projects/regatta-overlay/bootstrap.sh"
printf 'regatta/owner sam\n' > "$T/projects/regatta-overlay/values"
git -C "$T/projects/regatta-overlay" add -A && git -C "$T/projects/regatta-overlay" commit -qm "overlay files" && git -C "$T/projects/regatta-overlay" push -q origin main
mk regatta-overlay ov-bk board-keys "regatta/board-keys new.spki"
mk regatta-overlay ov-bk-dep board-keys "regatta/board-keys new.spki" "Deployed: yes"
mk regatta-overlay ov-bk-attr board-keys "regatta/board-keys new.spki"
printf 'board-keys -diff\n' > "$(wtp regatta-overlay ov-bk-attr)/.gitattributes"
git -C "$(wtp regatta-overlay ov-bk-attr)" add -A && git -C "$(wtp regatta-overlay ov-bk-attr)" commit -qm "hide bk diff" -m "Deployed: no" && git -C "$(wtp regatta-overlay ov-bk-attr)" push -q
mk regatta-overlay ov-bk-nul board-keys "regatta/board-keys new.spki"
printf '# \0\n' >> "$(wtp regatta-overlay ov-bk-nul)/board-keys"
git -C "$(wtp regatta-overlay ov-bk-nul)" commit -qam "bk nul" -m "Deployed: no" && git -C "$(wtp regatta-overlay ov-bk-nul)" push -q
mk regatta-overlay ov-shim bootstrap.sh '#!/bin/bash
# tweaked shim
exec regatta overlay "$@"'
mk regatta-overlay ov-wf .claude/workflow.json '{"checkpoint": true, "main": "main", "merge": "auto", "autofinish": "all"}'
mk regatta-overlay ov-gh .github/workflows/ci.yml "name: ci"
mk regatta-overlay ov-vals values "regatta/owner sam
regatta/board-keys fake.spki"
ghjson
cat > "$T/board-held.py" <<'PYBOARD'
import os, sys
from pathlib import Path
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
bf, ov = sys.argv[2], sys.argv[3]
w = lambda r, t: os.path.join(r, ".claude", "worktrees", t)
b = lambda t: "claude/laptop/2026-10-05-" + t
g = lambda r, t: m.git(w(r, t), "rev-parse", "--absolute-git-dir")
print(m.board_keys_change(bf, w(bf, "bf-board"), "main"))
m.LAUNCHER = "bf"
for t in ("bf-board", "bf-boot"):
    print("|".join(str(x) for x in (m.board_keys_change(bf, w(bf, t), "main"), m.held_slice(bf, w(bf, t), "main", "yolo"),
                                    m.brief_held(bf, w(bf, t), "main"), m.handed_held(bf, w(bf, t), "main"))))
print("|".join(str(m.board_keys_change(bf, w(bf, t), "main")) for t in ("bf-attr", "bf-nul")))
os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="color.diff", GIT_CONFIG_VALUE_0="always")
print(m.board_keys_change(bf, w(bf, "bf-board"), "main"))
# D3-B: all 6 callers (held_slice, brief_held, handed_held, verdict, deployed board row, sweep board row)
# on BOTH repo names (bf as layer, and regatta-overlay), independent of any overlay marker
m.landings_armed = lambda: False
m.armed = lambda: {"by": "test"}
m._read_week = lambda repo: ("ok", "test")
for label, repo, t_plain, t_dep in (("layer", bf, "bf-bk", "bf-bk-dep"), ("overlay", ov, "ov-bk", "ov-bk-dep")):
    cfg = m.repo_config(repo, "main")
    v_sw = m.verdict(repo, Path(w(repo, t_plain)), b(t_plain), Path(g(repo, t_plain)), "main", cfg, reply="Done.")
    lv_dep = m.land_verdict(repo, w(repo, t_dep), b(t_dep), "main", mode_hint="yolo")
    lv_sw = m.land_verdict(repo, w(repo, t_plain), b(t_plain), "main", mode_hint="default")
    res = [
        "passkey pin" in str(m.held_slice(repo, w(repo, t_plain), "main", "yolo") or ""),
        "passkey pin" in str(m.brief_held(repo, w(repo, t_plain), "main") or ""),
        "passkey pin" in str(m.handed_held(repo, w(repo, t_plain), "main") or ""),
        v_sw.startswith("skip: the passkey pin (board-keys"),
        lv_dep["verdict"] == "held" and bool(lv_dep["deployed"]) and "passkey pin" in (lv_dep["why"] or ""),
        lv_sw["verdict"] == "nobody" and "passkey pin" in (lv_sw["why"] or ""),
    ]
    print(label, all(res), res)
# post-S11 tree: overlay alone (even with LAUNCHER=None), and D2-C (nothing else held in regatta-overlay)
m.LAUNCHER = None
ov_cfg = m.repo_config(ov, "main")
v_ov = m.verdict(ov, Path(w(ov, "ov-bk")), b("ov-bk"), Path(g(ov, "ov-bk")), "main", ov_cfg, reply="Done.")
lv_ov_dep = m.land_verdict(ov, w(ov, "ov-bk-dep"), b("ov-bk-dep"), "main", mode_hint="yolo")
lv_ov_sw = m.land_verdict(ov, w(ov, "ov-bk"), b("ov-bk"), "main", mode_hint="default")
print("post-s11-ov",
      "passkey pin" in str(m.board_keys_change(ov, w(ov, "ov-bk"), "main") or ""),
      "passkey pin" in str(m.board_keys_change(ov, w(ov, "ov-bk-attr"), "main") or ""),
      "passkey pin" in str(m.board_keys_change(ov, w(ov, "ov-bk-nul"), "main") or ""),
      v_ov.startswith("skip: the passkey pin (board-keys"),
      lv_ov_dep["verdict"] == "held" and bool(lv_ov_dep["deployed"]) and lv_ov_sw["verdict"] == "nobody")
print("d2c-unheld",
      [m.board_keys_change(ov, w(ov, t), "main") for t in ("ov-shim", "ov-wf", "ov-gh", "ov-vals")],
      all(m.held_slice(ov, w(ov, t), "main", "yolo") is None
          and m.brief_held(ov, w(ov, t), "main") is None
          and m.handed_held(ov, w(ov, t), "main") is None
          for t in ("ov-shim", "ov-wf", "ov-gh", "ov-vals")))
m.LAUNCHER = "bf"
print("post-s11-layer-shim", m.board_keys_change(bf, w(bf, "bf-post-shim"), "main"))
PYBOARD
python3 "$T/board-held.py" "$B/autofinish" "$T/projects/bf" "$T/projects/regatta-overlay" > "$T/board-held" 2>&1
check "$(sed -n 1p "$T/board-held")" "None" "  outside the launcher's repo bootstrap.sh is no pin"
PIN="the passkey pin (bootstrap.sh's regatta/board-keys): lands by a person's /finish only"
check "$(sed -n 2p "$T/board-held")" "$PIN|$PIN|$PIN|$PIN" "  in it, a board-keys line holds under yolo, at the brief and handed"
check "$(sed -n 3p "$T/board-held")" "None|None|None|None" "  another bootstrap.sh line lands"
check "$(sed -n 4p "$T/board-held")" "$PIN|$PIN" "  a -diff attribute or a NUL byte cannot hide it: both sides' files are read (round 1)"
check "$(sed -n 5p "$T/board-held")" "$PIN" "  nor a colour setting in the user's git config"
check "$(sed -n 6p "$T/board-held")" "layer True [True, True, True, True, True, True]" "  D3-B: all 6 callers hold on board-keys in the layer"
check "$(sed -n 7p "$T/board-held")" "overlay True [True, True, True, True, True, True]" "  D3-B: all 6 callers hold on board-keys in regatta-overlay (no marker needed)"
check "$(sed -n 8p "$T/board-held")" "post-s11-ov True True True True True" "  D3-B post-S11: regatta-overlay alone holds board-keys (-diff and NUL too) even with LAUNCHER=None"
check "$(sed -n 9p "$T/board-held")" "d2c-unheld [None, None, None, None] True" "  D2-C: bootstrap.sh shim, workflow.json, .github/workflows/ and values are not held by any road"
check "$(sed -n 10p "$T/board-held")" "post-s11-layer-shim None" "  post-S11 layer editing its bootstrap.sh shim is not held"
# S2's review: with no launcher source (the public twin has no claude-host.c) LAUNCHER is None, and the repo the
# marker names, whose committed keys boardsign trusts, still holds; another repo does not
rm -rf "$T/cfg-twin"; cp -R "$T/cfg-launch" "$T/cfg-twin"; rm -f "$T/cfg-twin/wharf-runs/launcher-bin"
echo "$T/projects/bf" > "$T/cfg-twin/regatta/overlay"
cat > "$T/twin-held.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
bf, ov = sys.argv[2], sys.argv[3]
w = lambda r, t: os.path.join(r, ".claude", "worktrees", t)
print(m.LAUNCHER, "passkey pin" in str(m.board_keys_change(bf, w(bf, "bf-bk"), "main") or ""),
      "passkey pin" in str(m.handed_held(bf, w(bf, "bf-bk"), "main") or ""),
      "passkey pin" in str(m.board_keys_change(ov, w(ov, "ov-bk"), "main") or ""))
PY
check "$(env -u AUTOFINISH_LAUNCHER -u AUTOFINISH_LANDER REGATTA_CONFIG="$T/cfg-twin" AUTOFINISH_LAUNCHER_SOURCE="$T/s2-c/missing.c" python3 "$T/twin-held.py" "$B/autofinish" "$T/projects/bf" "$T/projects/regatta-overlay" 2>&1)" \
  "None True True True" "  no launcher source: the marker's repo still holds a board-keys change, beside regatta-overlay (S2's review)"

echo "--by handed (task-shape S2, D1-C): handed_held holds nothing that reads, bar what does not"
python3 - "$B/autofinish" "$T/projects/bf" <<'PYHANDED' > "$T/handed-held" 2>&1
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_h", sys.argv[1]).load_module()
bf = sys.argv[2]
w = lambda t: os.path.join(bf, ".claude", "worktrees", t)
print(m.HANDED_SLICE)
print(" ".join(str(m.handed_held(bf, w(t), "main")) for t in ("bf-hook", "bf-leak", "bf-list", "bf-mem", "bf-ci")))
print(m.handed_held(bf, w("bf-bin"), "main"))
print(m.handed_held(bf, w("bf-hook"), "main", slice_="exclude"))
print(m.handed_held(bf, w("bf-leak"), "main", slice_="brief"), "|", m.handed_held(bf, w("bf-hook"), "main", slice_="brief"))
print(m.handed_held(bf, w("bf-hook"), "main", slice_="hooks/zz"), "|", m.handed_held(bf, w("bf-leak"), "main", slice_="leak/"))
print(m.handed_held(bf, w("bf-hook"), "main", cfg=("off", [], "autofinish_exclude is not a list (str)", [])))
print(m.handed_held(bf, w("bf-hook"), "main", cfg=("off", [], "no .claude/workflow.json on origin/main, none in repos.json", [])),
      "|", m.handed_held(bf, w("bf-hook"), "main", cfg=("off", [], "origin/main carries .claude/no-workflow", [])))
launcher, m.LAUNCHER = m.LAUNCHER, "bf"
print(m.handed_held(bf, w("bf-hook"), "main"), "|", m.handed_held(bf, w("bf-leak"), "main"))
m.LAUNCHER = launcher
real = m.raw
def fake(names, numstat):
    # name-status and numstat as git prints them with -z; anything else from git itself
    return lambda wt, *a, **k: names if "--name-status" in a else numstat if "--numstat" in a else real(wt, *a, **k)
m.raw = fake("D\0docs/old.bin\0", "-\t-\tdocs/old.bin\0")
print(m.handed_held(bf, w("bf-hook"), "main"))
m.raw = fake("A\0.gitattributes\0A\0docs/b.bin\0", "1\t0\t.gitattributes\0" "2\t0\tdocs/b.bin\0")
print(m.handed_held(bf, w("bf-hook"), "main"))
m.raw = fake("A\0docs/.GitAttributes\0A\0docs/b.bin\0", "1\t0\tdocs/.GitAttributes\0" "2\t0\tdocs/b.bin\0")
print(m.handed_held(bf, w("bf-hook"), "main"))
m.raw = fake("A\0docs/.gitattribute\u017f\0A\0docs/b.bin\0", "1\t0\tdocs/.gitattribute\u017f\0" "2\t0\tdocs/b.bin\0")
print(m.handed_held(bf, w("bf-hook"), "main").split(":")[0])
m.LAUNCHER = "bf"
m.raw = fake("A\0Hooks/x.py\0", "1\t0\tHooks/x.py\0")
print(m.handed_held(bf, w("bf-hook"), "main"))
m.LAUNCHER = launcher
m.raw = fake("A\0docs/b.bin\0", "")
print(m.handed_held(bf, w("bf-hook"), "main"))
m.raw = lambda *a, **k: None   # git failing or timing out: the diff reads empty
print(m.handed_held(bf, w("bf-hook"), "main"))
m.raw = fake("M\0.gitattributes\0A\0TODO.md\0", "2\t0\t.gitattributes\0" "3\t0\tTODO.md\0")
ulo = m.union_lines_only
m.union_lines_only = lambda *a: True
print(m.handed_held(bf, w("bf-hook"), "main"))
m.union_lines_only = lambda *a: False
print(m.handed_held(bf, w("bf-hook"), "main").split(":")[0])
m.union_lines_only, m.raw = ulo, real
import subprocess, tempfile
def repo_with(old, new):
    d = tempfile.mkdtemp()
    run = lambda *a: subprocess.run(["git", "-C", d, *a], capture_output=True, check=True)
    run("init", "-q")
    open(os.path.join(d, ".gitattributes"), "wb").write(old)
    run("add", "-A"); run("commit", "-qm", "base")
    open(os.path.join(d, ".gitattributes"), "wb").write(new)
    run("add", "-A"); run("commit", "-qm", "tip")
    return m.union_lines_only(d, "HEAD~1", "HEAD", ".gitattributes")
print(repo_with(b"*.png binary\n", b"*.png binary\n# lists merge by item\nTODO.md merge=union\nCHANGELOG.md merge=union\n"),
      repo_with(b"*.png binary\n", b"*.png binary\nTODO.md merge=union\n++*.dat diff\n"),
      repo_with(b"*.png binary\n", b"TODO.md merge=union\n"),
      repo_with(b"*.png binary\n", b"*.png binary\nTODO.md merge=union\n\xff\n"),
      repo_with(b"*.bin diff\n*.bin -diff\n", b"*.bin -diff\n*.bin diff\nTODO.md merge=union\n"),
      repo_with(b"* text=auto\n", b"* text=auto\x0b#x diff\nTODO.md merge=union\n"))
PYHANDED
check "$(sed -n 1p "$T/handed-held")" "()" "HANDED_SLICE is empty under D1-C"
check "$(sed -n 2p "$T/handed-held")" "None None None None None" \
  "  class 1 (hooks/), class 2, the list, in_place and the workflows all land, as a typed /finish does"
check "$(sed -n 3p "$T/handed-held")" "a binary (docs/b.bin): no landing carries one unread" "  a binary holds, whatever the slice (the contract: never a binary)"
check "$(sed -n 4p "$T/handed-held")" "a held path (hooks/h.py; the handed slice, task-shape D1)" \
  "  D1-A is one constant, \"exclude\": the base's autofinish_exclude holds a class-1 path"
check "$(sed -n 5p "$T/handed-held")" "None | None" \
  "  D1-B is \"brief\": brief_held holds no path since 2026-12-05, so it reads as D1-C"
check "$(sed -n 6p "$T/handed-held")" "None | a held path (leak/l.py; the handed slice, task-shape D1)" "  a bare string is one prefix, never its characters (hooks/zz holds no hooks/h.py)"
check "$(sed -n 7p "$T/handed-held")" "the repo's config (autofinish_exclude is not a list (str))" "  a config that will not read holds, whatever the slice"
check "$(sed -n 8p "$T/handed-held")" "None | None" "  a repo with no workflow.json of its own (a repos.json opt-in), or one opted out, holds nothing"
check "$(sed -n 9p "$T/handed-held")" "None | None" "  in the launcher's repo its own files land too (the owner, 2026-12-05: no gated-path hold)"
check "$(sed -n 10p "$T/handed-held")" "None" "  a branch that only deletes a binary lands (S2's review round 2)"
check "$(sed -n 11p "$T/handed-held")" "a .gitattributes change (.gitattributes): a binary cannot be told from text by the branch's own attributes" \
  "  a .gitattributes the branch changes holds: \`*.bin diff\` would hide a binary from numstat"
check "$(sed -n 12p "$T/handed-held")" "a .gitattributes change (docs/.GitAttributes): a binary cannot be told from text by the branch's own attributes" \
  "  in any folder and any case: a case-insensitive disk reads .GitAttributes (S2's review round 3)"
check "$(sed -n 13p "$T/handed-held")" "a .gitattributes change (docs/.gitattributeſ)" "  casefold, not lower: APFS reads .gitattributeſ as the file (round 4)"
check "$(sed -n 14p "$T/handed-held")" "None" "  Hooks/ in any case lands"
check "$(sed -n 15p "$T/handed-held")" "the branch's diff could not be read in full" "  a numstat that lacks a path the list names holds"
check "$(sed -n 16p "$T/handed-held")" "the branch's diff could not be read (or is empty)" "  a diff that will not read holds, never merges"
check "$(sed -n 17p "$T/handed-held")" "None" \
  "  a root .gitattributes that only adds the union lines lands (a repo's first /todo, todo-driver)"
check "$(sed -n 18p "$T/handed-held")" "a .gitattributes change (.gitattributes)" "  any other change to it holds"
check "$(sed -n 19p "$T/handed-held")" "True False False False False False" \
  "  union_lines_only: the union lines alone pass; an added \`++*.dat diff\`, a removed line, a byte that will not decode, a reorder of the old lines, a line split by \\v hold"
python3 - "$B/autofinish" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys, tempfile
loader = importlib.machinery.SourceFileLoader("af_traps", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
old = b"docs/**/*.md merge=keel\n"
traps = b".claude/rules/traps-*.md merge=traps\ndocs/traps/traps-*.md merge=traps\n"
with tempfile.TemporaryDirectory() as d:
    def git(*args):
        subprocess.run(["git", "-C", d, *args], capture_output=True, check=True)
    git("init", "-q")
    for text, msg in ((old, "base"), (old + traps, "traps")):
        with open(d + "/.gitattributes", "wb") as f:
            f.write(text)
        git("add", "-A"); git("commit", "-qm", msg)
    assert m.union_lines_only(d, "HEAD~1", "HEAD", ".gitattributes")
for line in ("docs/traps/*.md merge=traps", "docs/**/*.md merge=traps", "TODO.md merge=traps",
             ".claude/rules/traps-*.md merge=union", ".claude/rules/traps-*.md merge=text",
             "docs/traps/traps-*.md merge=traps diff"):
    assert not m.UNION_LINE_RE.fullmatch(line), line
PY
check "$?" 0 "the two traps-folder lines land; broader patterns, other drivers (union too) and extra attributes hold"
out=$(cd "$(wtp bf bf-hook)" && $AF override off 2>&1)
check "$(echo "$out" | sed -n 1p):$([ -e "$BRIEF" ] && echo there || echo gone)" "the yes at the brief off: $(br bf-hook):gone" "  override off in its worktree removes the yes at the brief"

echo "the sweep: always logged; armed, one start, never the same tip twice (R7, R12)"
newrepo sw '{"checkpoint": true, "main": "main", "records": ["docs/"]}'
for t in s1 s2 s3; do mk sw $t docs/$t.md "x"; done
mk sw s-wait docs/w.md "x"; echo > "$(gd sw s-wait)/claude/last-reply"; ago "$(gd sw s-wait)/claude/last-reply" 5
ghjson
echo '{"repos": {"sw": {}}}' > "$T/repos-sw.json"
SW() { AUTOFINISH_REPOS="$T/repos-sw.json" AUTOFINISH_LOG_DIR="$T/logs-sw" $AF "$@"; }
LS="$T/logs-sw/autofinish-$(dateat "$NOW" +%Y-%m-%d).log"
out=$(SW --sweep 2>&1)
check "$out" "" "disarmed: the sweep prints nothing (launchd's log stays quiet)"
check "$(grep -c ' dry sw ' "$LS")" "4" "  and logs every worktree's verdict"
check "$(grep -c ' dry sw .* start (A)$' "$LS")" "3" "  three of them start (A)"
check "$(grep -cv ' dry ' "$LS")" "0" "  nothing but dry lines"
$AF arm --by tester > /dev/null
out=$(SW --sweep 2>&1)
check "$(echo "$out" | grep -c '^start sw claude/')" "1" "armed: one start — the cap"
check "$(grep -cE '^[0-9T:+-]{25} start sw claude/laptop/2026-10-05-s[123] A$' "$LS")" "1" "  logged as <iso> start <repo> <branch> <rule>"
check "$(wc -l < "$T/default-runner.calls" | tr -d ' ')" "1" "  the runner called once"
first=$(grep ' start sw ' "$LS" | cut -d' ' -f4)
check "$(wc -l < "$T/state/tried.jsonl" | tr -d ' ')" "1" "  its tip remembered"
SW --sweep > /dev/null 2>&1
second=$(grep ' start sw ' "$LS" | tail -1 | cut -d' ' -f4)
check "$(grep -c ' start sw ' "$LS"):$([ "$first" != "$second" ] && echo other)" "2:other" "the next sweep never retries that tip: it takes the next branch"
printf '#!/bin/sh\necho "$1 $2" >> "%s"\n' "$T/runner.calls" > "$T/runner"; chmod +x "$T/runner"
out=$(AUTOFINISH_RUNNER="$T/runner" SW --sweep 2>&1)
check "$(echo "$out" | cut -d' ' -f1-2)" "start sw" "a runner that starts: one start line"
third=$(echo "$out" | cut -d' ' -f3)
check "$(cat "$T/runner.calls")" "$(cd "$T/projects/sw/.claude/worktrees/$(echo "$third" | sed 's|.*-||')" && pwd -P) A" "  the runner got <worktree> <rule>"
check "$(grep -c " start sw $third A$" "$LS")" "1" "  logged as <iso> start <repo> <branch> <rule>"
out=$(AUTOFINISH_RUNNER="$T/runner" SW --sweep 2>&1)
check "$out" "" "every start-ready tip tried: the sweep starts nothing more"
check "$(wc -l < "$T/runner.calls" | tr -d ' ')" "1" "  the runner ran once in all"
# armed, last: each repo's `pr restack --all`, from its main checkout, its PR lines printed and logged
printf '#!/bin/sh\necho "$(pwd -P) $*" >> "%s"\necho "pr restack #7 claude/t/x: restacked — pushed a → b"\necho "noise"\n' \
  "$T/restack.calls" > "$T/restack"; chmod +x "$T/restack"
out=$(AUTOFINISH_RUNNER="$T/runner" AUTOFINISH_RESTACK="$T/restack" SW --sweep 2>&1)
check "$out" "restack sw #7 claude/t/x: restacked — pushed a → b" "armed: the sweep runs pr restack --all and prints its PR lines"
check "$(cat "$T/restack.calls")" "$(cd "$T/projects/sw" && pwd -P) restack --all" "  in the repo's main checkout"
check "$(grep -c ' restack sw #7 claude/t/x: restacked' "$LS")" "1" "  logged as <iso> restack <repo> #<n> <branch>: …"
$AF disarm > /dev/null; rm -f "$T/restack.calls"
AUTOFINISH_RESTACK="$T/restack" SW --sweep > /dev/null 2>&1
check "$([ -e "$T/restack.calls" ] && echo ran || echo none)" "none" "  disarmed: no restack"
$AF arm --by tester > /dev/null
# R7: origin moves between the sweep's dry run and its start → the start judges again and skips
mk sw r7 docs/r7.md "x"; ghjson
git clone -q "$T/origin-sw.git" "$T/sw-elsewhere" && git -C "$T/sw-elsewhere" checkout -q "$(br r7)"
out=$(AUTOFINISH_RUNNER="$T/runner" AUTOFINISH_TEST_BEFORE_START="echo z >> $T/sw-elsewhere/docs/r7.md && git -C $T/sw-elsewhere commit -qam other-mac && git -C $T/sw-elsewhere push -q" \
      SW --sweep 2>&1)
check "$(grep -c " dry sw $(br r7) start (A)$" "$LS")" "1" "R7: the sweep's dry run judged start …"
check "$(tail -1 "$LS" | cut -d' ' -f2-)" "dry sw $(br r7) skip: moved on origin" "  … origin moved before the start: judged again, skipped, logged"
check "$out:$(wc -l < "$T/runner.calls" | tr -d ' ')" ":1" "  and the runner never ran"
# R12: two sweeps never start two runners — the lock
mk sw r12a docs/r12a.md "x"; mk sw r12b docs/r12b.md "x"; ghjson
printf '#!/bin/sh\necho "$1 $2" >> "%s"\nsleep 3\n' "$T/slow.calls" > "$T/slow"; chmod +x "$T/slow"
(AUTOFINISH_RUNNER="$T/slow" SW --sweep > "$T/sweep-a" 2>&1) & SWEEP_A=$!
i=0; while [ ! -s "$T/slow.calls" ] && [ $i -lt 300 ]; do sleep 0.1; i=$((i+1)); done
out=$(AUTOFINISH_RUNNER="$T/slow" SW --sweep 2>&1)
wait "$SWEEP_A"
echo "$out" | grep -q "holds $T/state/sweep.lock; this tick does nothing" && echo "  ok   R12: a second sweep meets the first's lock and does nothing" \
  || { echo "  FAIL R12 second sweep: $out"; fails=$((fails+1)); }
check "$(wc -l < "$T/slow.calls" | tr -d ' ')" "1" "  one runner between them"
check "$([ -e "$T/state/sweep.lock" ] && echo held || echo free)" "free" "  and the lock is freed after"
mkdir "$T/state/sweep.lock"; echo 99999 > "$T/state/sweep.lock/pid"
out=$(AUTOFINISH_RUNNER="$T/slow" $AF --worktree "$(wtp sw r12b)" 2>&1)
echo "$out" | grep -q "holds the lock; the next sweep looks again" && echo "  ok   a --worktree start meets the lock too" \
  || { echo "  FAIL --worktree and the lock: $out"; fails=$((fails+1)); }
touch -t 202001010000 "$T/state/sweep.lock"
out=$(AUTOFINISH_RUNNER="$T/slow" SW --sweep 2>&1)
check "$(echo "$out" | cut -d' ' -f1-2)" "start sw" "  a lock older than 20 min is a sweep that died: taken over"
# a live pid holding sweep.lock past 20 min is NOT stolen (node-sweep-starved: no stacking under load)
(sleep 30 >/dev/null 2>&1) & LIVE_LOCK=$!
mkdir -p "$T/state/sweep.lock"; echo "$LIVE_LOCK" > "$T/state/sweep.lock/pid"
touch -t 202001010000 "$T/state/sweep.lock"
out=$(AUTOFINISH_RUNNER="$T/slow" SW --sweep 2>&1)
echo "$out" | grep -q "holds $T/state/sweep.lock; this tick does nothing" && echo "  ok   a lock older than 20 min whose pid is still alive is not stolen" \
  || { echo "  FAIL live old lock stolen: $out"; fails=$((fails+1)); }
# a reused pid (live pid whose recorded start time differs) past 20 min IS taken over
echo "Mon Jan 1 00:00:00 2020" > "$T/state/sweep.lock/start"
touch -t 202001010000 "$T/state/sweep.lock"
out=$(AUTOFINISH_RUNNER="$T/slow" SW --sweep 2>&1)
kill "$LIVE_LOCK" 2>/dev/null; wait "$LIVE_LOCK" 2>/dev/null; rm -rf "$T/state/sweep.lock"
echo "$out" | grep -q "holds $T/state/sweep.lock" \
  && { echo "  FAIL reused pid old lock not taken over: $out"; fails=$((fails+1)); } \
  || echo "  ok   a lock older than 20 min whose pid was reused (start mismatch) is taken over"
printf '#!/bin/sh\necho no screen >&2; exit 1\n' > "$T/broken"; chmod +x "$T/broken"
mk sw failing docs/failing.md "x"; ghjson
out=$(AUTOFINISH_RUNNER="$T/broken" $AF --worktree "$(wtp sw failing)" 2>&1)
check "$(echo "$out" | tail -1)" "failed sw $(br failing) A (RuntimeError: no screen)" "a runner that fails: a failed line, the sweep goes on"
check "$(grep -c "\"branch\": \"$(br failing)\"" "$T/state/tried.jsonl")" "0" "  a failed start is not remembered …"
out=$(AUTOFINISH_RUNNER="$T/runner" $AF --worktree "$(wtp sw failing)" 2>&1)
check "$(echo "$out" | tail -1)" "start sw $(br failing) A" "  … so the next try starts it"
# a tip started once whose run dispatch refused (gate refused) may start again
FTIP=$(git -C "$(wtp sw failing)" rev-parse HEAD)
echo "{\"tip\": \"$FTIP\", \"session\": \"x\", \"ended\": \"2026-10-05T10:00:00+02:00\", \"outcome\": \"never-started\", \"gate\": \"refused\"}" \
  > "$(gd sw failing)/claude/autofinish.json"
out=$(AUTOFINISH_RUNNER="$T/runner" $AF --worktree "$(wtp sw failing)" 2>&1)
check "$(echo "$out" | tail -1)" "start sw $(br failing) A" "a started tip whose run dispatch refused starts again"
sedi 's/refused/G4/' "$(gd sw failing)/claude/autofinish.json"
n=$(wc -l < "$T/runner.calls" | tr -d ' ')
out=$(AUTOFINISH_RUNNER="$T/runner" $AF --worktree "$(wtp sw failing)" 2>&1)
check "$(wc -l < "$T/runner.calls" | tr -d ' '):$(echo "$out" | grep -c '^start ')" "$n:0" "  one that ran and stopped does not"

echo "rule D's start: memo stand --apply first, in the worktree (review, 2026-10-05)"
mk $D d-apply docs/apply-due-design.md "$DLIST"; mk $D d-applyfail docs/fail-due-design.md "$DLIST"; ghjson
: > "$T/memo.calls"; : > "$T/runner.calls"
out=$(AUTOFINISH_RUNNER="$T/runner" $AF --worktree "$(wtp $D d-apply)" 2>&1)
check "$(echo "$out" | head -1)" "demo $(br d-apply) start (D)" "a due doc: start (D)"
check "$(sed -n 1p "$T/memo.calls")" "status --json docs/apply-due-design.md" "  judged with a fetch: a start follows (memo status without --no-fetch)"
check "$(grep -c -- '^stand --apply docs/apply-due-design.md$' "$T/memo.calls")" "1" "  memo stand --apply on the due doc"
check "$(git -C "$(wtp $D d-apply)" log -1 --format=%B | grep -c '^Stood-By: autofinish$')" "1" "  committed in the worktree, Stood-By"
check "$(cat "$T/runner.calls")" "$(cd "$(wtp $D d-apply)" && pwd -P) D" "  then the runner, rule D"
check "$(echo "$out" | tail -1)" "start demo $(br d-apply) D" "  logged as a start"
check "$(grep -c "^status" "$T/memo.calls")" "1" "  judged once, not again before the start (F9)"
out=$(AUTOFINISH_RUNNER="$T/runner" $AF --worktree "$(wtp $D d-applyfail)" 2>&1)
case "$(echo "$out" | tail -1)" in "failed demo $(br d-applyfail) D (RuntimeError: memo stand --apply docs/fail-due-design.md: memo: replies written but not committed)") echo "  ok   an apply that fails: a failed start …";;
  *) echo "  FAIL an apply that fails: $out"; fails=$((fails+1));; esac
check "$(wc -l < "$T/runner.calls" | tr -d ' ')" "1" "  … and no runner"

echo "no account at a start: refused before rule D's stand (review, 2026-10-08)"
ln -s "$T/projects" "$HOME/projects"
mk $D d-noacct docs/noacct-due-design.md "$DLIST"; ghjson
: > "$T/memo.calls"; : > "$T/runner.calls"; pool 6 6 90 90
out=$(ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_NOW=$NOW ACCOUNT_CLAUDE=false AUTOFINISH_RUNNER="$T/runner" $AF --worktree "$(wtp $D d-noacct)" 2>&1)
hasnt "$T/memo.calls" "stand" "no memo stand --apply: nothing committed for a run no account could take"
check "$(wc -l < "$T/runner.calls" | tr -d ' ')" "0" "  the runner never called"
has "$T/logs/autofinish-$(dateat "$NOW" +%Y-%m-%d).log" "demo $(br d-noacct) skip: no account (acct-c: 5h 90.0% > 50%" "  logged with each row's reason"
check "$(grep -c "\"branch\": \"$(br d-noacct)\"" "$T/state/tried.jsonl")" "0" "  and not remembered: the next tick tries again"
echo "the gate's pick is the runner's login (review, 2026-10-08)"
printf '#!/bin/sh\necho "$CLAUDE_CONFIG_DIR" >> "%s"\n' "$T/runner-env.calls" > "$T/runner-env"; chmod +x "$T/runner-env"
mk $D d-pick docs/pick-due-design.md "$DLIST"; ghjson
: > "$T/runner-env.calls"; pool 6 6 10 10
ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_NOW=$NOW ACCOUNT_CLAUDE=false AUTOFINISH_RUNNER="$T/runner-env" $AF --worktree "$(wtp $D d-pick)" > /dev/null 2>&1
check "$(cat "$T/runner-env.calls")" "$HOME/.acct-c" "acct-c picked at the start: the runner is handed its dir, not left to pick again"
echo "an overdraw starts rule A, the runner left to its own --overdraw pick (the owner, 2026-11-17)"
mk $D a-over docs/over.md "a plain record"; ghjson
: > "$T/runner-env.calls"; pool 85 6 10 90
ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_NOW=$NOW ACCOUNT_CLAUDE=false AUTOFINISH_RUNNER="$T/runner-env" $AF --worktree "$(wtp $D a-over)" > "$T/out-over" 2>&1
check "$(tail -1 "$T/out-over")" "start demo $(br a-over) A" "acct-c overdrawn (past its 70 % bar, acct-a out of 5-hour room): a start"
check "$(wc -l < "$T/runner-env.calls" | tr -d ' '):$(head -1 "$T/runner-env.calls")" "1:" \
  "  no dir handed: autofinish-run's own --overdraw pick takes the overdraw and hands it to dispatch --start"
rm "$HOME/projects"

echo "a runner that died: recorded first, then judged once more (docs/record/autofinish-died-2026-10-07.md)"
newrepo dead '{"checkpoint": true, "main": "main", "records": ["docs/"]}'
echo '{"repos": {"dead": {}}}' > "$T/repos-dead.json"
DD() { AUTOFINISH_REPOS="$T/repos-dead.json" AUTOFINISH_LOG_DIR="$T/logs-dead" $AF "$@"; }
DS=ffffffff-0000-4000-8000-000000000000
REC="$T/projects/dead/.git/claude/autofinished"
# diedrec <topic> <tip> [days ago]: the state bury() leaves — ended, died — and its line in autofinished;
# ended 5 min before the clock, not the real time: a prompt at NOW - 60 s must read as since it
diedrec() {
  python3 - "$(gd dead "$1")/claude/autofinish.json" "$DS" "$2" "${3:-0}" "$NOW" <<'EOF'
import datetime, json, sys
iso = (datetime.datetime.fromtimestamp(int(sys.argv[5])).astimezone() - datetime.timedelta(days=int(sys.argv[4]), minutes=5)).isoformat(timespec="seconds")
json.dump({"started": iso, "session": sys.argv[2], "tip": sys.argv[3], "by": "sweep", "rule": "A", "window": "finish · x",
           "ended": iso, "outcome": "died", "pr": None, "gate": None}, open(sys.argv[1], "w"))
print(iso)
EOF
}
dline() { mkdir -p "$(dirname "$REC")"; echo "$1 died $(br "$2") ${3:0:7} dispatch: busy" >> "$REC"; }
curate() { git -C "$(wtp dead "$1")" reset -q --soft main && git -C "$(wtp dead "$1")" commit -qm "Docs: curated $1" -m "Deployed: no"; }
mk dead dd-unrec docs/u.md "x"
python3 - "$(gd dead dd-unrec)/claude/autofinish.json" "$DS" "$(git -C "$(wtp dead dd-unrec)" rev-parse HEAD)" "$NOW" <<'EOF'
import datetime, json, sys
iso = datetime.datetime.fromtimestamp(int(sys.argv[4]) - 61 * 60).astimezone().isoformat(timespec="seconds")
json.dump({"started": iso, "session": sys.argv[2], "tip": sys.argv[3], "by": "sweep", "rule": "A", "window": "finish · x",
           "ended": None, "outcome": None, "pr": None, "gate": None}, open(sys.argv[1], "w"))
EOF
echo "{\"session\": \"$DS\", \"branch\": \"$(br dd-unrec)\", \"seen\": 0}" > "$(gd dead dd-unrec)/claude/owner.json"
touch "$(gd dead dd-unrec)/claude/finishing"
mk dead dd-moved docs/m.md "x"; T0=$(git -C "$(wtp dead dd-moved)" rev-parse HEAD); curate dd-moved
E=$(diedrec dd-moved "$T0"); dline "$E" dd-moved "$T0"
mk dead dd-desc docs/d.md "x"; T1=$(git -C "$(wtp dead dd-desc)" rev-parse HEAD)
echo y >> "$(wtp dead dd-desc)/docs/d.md"; git -C "$(wtp dead dd-desc)" commit -qam checkpoint -m "Claude-Session: ffffffff"
git -C "$(wtp dead dd-desc)" push -q; git -C "$(wtp dead dd-desc)" reset -q --hard "$T1"
E=$(diedrec dd-desc "$T1"); dline "$E" dd-desc "$T1"
mk dead dd-other docs/o.md "x"; T2=$(git -C "$(wtp dead dd-other)" rev-parse HEAD)
echo y >> "$(wtp dead dd-other)/docs/o.md"; git -C "$(wtp dead dd-other)" commit -qam "from the other Mac"
git -C "$(wtp dead dd-other)" push -q; git -C "$(wtp dead dd-other)" reset -q --hard "$T2"
E=$(diedrec dd-other "$T2"); dline "$E" dd-other "$T2"
mk dead dd-other-tip docs/p.md "x"; T5=$(git -C "$(wtp dead dd-other-tip)" rev-parse HEAD)
E=$(diedrec dd-other-tip "$T5"); dline "$(diedrec dd-other-tip "$T5" 1)" dd-other-tip 0123456789; dline "$E" dd-other-tip "$T5"
diedrec dd-other-tip "$T5" > /dev/null
mk dead dd-twice docs/t.md "x"; T3=$(git -C "$(wtp dead dd-twice)" rev-parse HEAD)
E=$(diedrec dd-twice "$T3"); dline "$(diedrec dd-twice "$T3" 1)" dd-twice "$T3"; dline "$E" dd-twice "$T3"; diedrec dd-twice "$T3" > /dev/null
mk dead dd-same docs/s.md "x"; T4=$(git -C "$(wtp dead dd-same)" rev-parse HEAD)
echo "{\"ts\": \"x\", \"repo\": \"$T/projects/dead\", \"branch\": \"$(br dd-same)\", \"tip\": \"$T4\", \"rule\": \"A\", \"kind\": \"start\"}" >> "$T/state/tried.jsonl"
E=$(diedrec dd-same "$T4"); dline "$E" dd-same "$T4"
ghjson
DD --dry-run dead > "$O" 2>&1
check "$(line $O dd-unrec)" "skip: died, not recorded yet (no dispatch record 61 min after its start; session ffffffff) — an armed sweep records it" \
  "the dry run reports a dead, unrecorded run"
check "$(grep -c " died $(br dd-unrec) " "$REC")" "0" "  and writes nothing"
check "$(line $O dd-moved)" "skip: died mid-curation (local rewritten since ${T0:0:7}; $(br dd-moved)-raw may hold it) — waits for a prompt" \
  "origin at the dead run's tip, local curated by it: mid-curation, never a /finish that fails its lease (review 2026-10-08)"
check "$(line $O dd-desc)" "start (A)" "origin's tip a descendant committed by that session: no 'moved', judged as usual"
check "$(line $O dd-other)" "skip: moved on origin" "  a commit by anyone else on origin: moved, as before"
check "$(line $O dd-twice)" "skip: died twice ($(dateat $((NOW - 300)) +%Y-%m-%d)) — waits for a prompt" "a second death in a row: died twice"
check "$(line $O dd-other-tip)" "start (A)" "  two deaths on different tips are no pattern: judged once more (review 2026-10-08)"
echo "[{\"session\": \"someone\", \"ts\": $((NOW - 60)), \"prompt\": \"go on\"}]" > "$(gd dead dd-twice)/claude/prompts.json"
ago "$(gd dead dd-twice)/claude/prompts.json" 60
check "$(DD --dry-run dead | line /dev/stdin dd-twice)" "start (A)" "  a prompt since lifts it"
python3 - "$B/autofinish" "$T/projects/dead" "$(br dd-desc)" <<'EOF' > "$T/since"
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
seen = {}
real = m.github_state
def spy(repo, branch, since):
    seen[branch] = since
    return real(repo, branch, since)
m.github_state = spy
m.dry_run("dead", Path(sys.argv[2]))
wt = Path(sys.argv[2]) / ".claude/worktrees/dd-desc"
head = float(m.git(wt, "log", "-1", "--format=%ct", "HEAD"))
# the comments GitHub returns: the death's own, and Sam's after the tip
del m.os.environ["AUTOFINISH_GITHUB"]
m.common.repo_slug, m.common.token = (lambda u: "o/r"), (lambda: "tok")
def api(method, path, tok=None, body=None):
    if "/pulls?" in path:
        return 200, [{"number": 7, "title": "WIP: x", "draft": False}]
    if "/issues/7/comments" in path:
        return 200, [{"body": m.DIED_HEAD + " — `/finish x`"}, {"body": "don't launch this yet"}]
    return 200, []
m.common.api = api
gh = m.github_state(Path(sys.argv[2]), "b", head)
print("late enough" if seen[sys.argv[3]] == head and gh["activity"] == 1 else (seen, head, gh))
EOF
check "$(cat "$T/since")" "late enough" "  GitHub's quiet counts from the tip, a comment before the burial still speaks; only the death's own is none (review 2026-10-08)"
: > "$T/runner.calls"
out=$(AUTOFINISH_RUNNER="$T/runner" DD --worktree "$(wtp dead dd-same)" 2>&1)
check "$(echo "$out" | tail -1)" "start dead $(br dd-same) A" "a tip started once whose run died starts again"
was=$($AF status | head -1 | cut -d' ' -f1); $AF disarm > /dev/null
DD --sweep > /dev/null 2>&1
check "$(grep -c "^[^ ]* died $(br dd-unrec) " "$REC")" "0" "a disarmed sweep buries nothing: verdicts and logs only (review 2026-10-08)"
$AF arm --by tester > /dev/null
out=$(AUTOFINISH_RUNNER="$T/runner" DD --sweep 2>&1)
[ "$was" = armed ] || $AF disarm > /dev/null
check "$(echo "$out" | head -1)" "died dead $(br dd-unrec) — no dispatch record 61 min after its start" "an armed sweep records the dead run first"
check "$(grep -c "^[^ ]* died $(br dd-unrec) " "$REC")" "1" "  one died line in autofinished"
check "$([ -f "$(gd dead dd-unrec)/claude/owner.json" ] && echo held || echo free):$([ -e "$(gd dead dd-unrec)/claude/finishing" ] && echo marker || echo none)" \
  "free:none" "  the dead session's lock and marker gone"
has "$HOME/Library/Logs/claude-weekly/autofinish-$(date +%Y-%m-%d).log" "run dead $(br dd-unrec) died session=ffffffff" "  logged in the runner's shape"
check "$(grep " dry dead $(br dd-unrec) " "$T/logs-dead/autofinish-$(dateat "$NOW" +%Y-%m-%d).log" | tail -1 | cut -d' ' -f5-)" "start (A)" \
  "  then judged once more in the same sweep"

echo "the sweep lock is dropped only by its holder"
python3 - "$B/autofinish" <<'EOF' > "$T/droplock" 2>&1
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
lock = m.STATE / "sweep.lock"
lock.mkdir(parents=True)
(lock / "pid").write_text("99999")
m.drop_lock()
print("kept" if lock.exists() else "dropped")
(lock / "pid").write_text(str(os.getpid()))
m.drop_lock()
print("kept" if lock.exists() else "dropped")
EOF
check "$(cat "$T/droplock" | tr '\n' ' ')" "kept dropped " "another pid's lock (one that took over a dead sweep's) stays; our own goes"
$AF disarm > /dev/null
# a disarmed sweep never takes sweep.lock (tidy's C1/C2 starts take it on a disarmed host too) and runs past a
# held one; it stacks on nothing either: a second disarmed pass skips while verdict.lock is held
(sleep 30 >/dev/null 2>&1) & LIVE_DISARM=$!
mkdir -p "$T/state/sweep.lock"; echo "$LIVE_DISARM" > "$T/state/sweep.lock/pid"
out=$(SW --sweep 2>&1)
kept=$(cat "$T/state/sweep.lock/pid" 2>/dev/null)
kill "$LIVE_DISARM" 2>/dev/null; wait "$LIVE_DISARM" 2>/dev/null; rm -rf "$T/state/sweep.lock"
case "$out" in
  (*"this tick does nothing"*) echo "  FAIL disarmed sweep stopped on sweep.lock: $out"; fails=$((fails+1)) ;;
  (*) [ "$kept" = "$LIVE_DISARM" ] && echo "  ok   a disarmed sweep runs past a held sweep.lock and leaves it to its holder" \
        || { echo "  FAIL disarmed sweep touched sweep.lock: $kept"; fails=$((fails+1)); } ;;
esac
rm -f "$T/vl.ready"
python3 -c 'import fcntl, sys, time
f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_EX)
open(sys.argv[2], "w").write("held"); time.sleep(30)' "$T/state/verdict.lock" "$T/vl.ready" & VHOLD=$!
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do [ -s "$T/vl.ready" ] && break; sleep 0.5; done
out=$(SW --sweep 2>&1)
kill "$VHOLD" 2>/dev/null; wait "$VHOLD" 2>/dev/null
echo "$out" | grep -q "another disarmed sweep holds $T/state/verdict.lock; this tick does nothing" \
  && echo "  ok   a disarmed sweep skips while another holds verdict.lock: no stacking" \
  || { echo "  FAIL disarmed verdict lock: $out"; fails=$((fails+1)); }

echo "the launchd job (the overlay's bootstrap.sh --schedule)"
# The overlay schedules the sweep where one is installed (install.sh --schedule refuses there): lighthouse's
# libexec/overlay, which its bootstrap.sh runs (coding-scope S4), on the values of the caller's overlay checkout
# (SUITE_OVERLAY, config_fixture.sh); without either, the case is skipped, said so. The launchers' folder is the
# one its values name, as the installer reads it, `~` the login's own home (this suite's HOME is a scratch one).
OVI="$B/../../lighthouse/libexec/overlay"
OVB=$(sed -n 's|^wharf-runs/launcher-bin ||p' "$SUITE_OVERLAY/values" 2>/dev/null)
case "$OVB" in "~/"*) OVB="$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)')${OVB#"~"}" ;; "") OVB="$SUITE_OVERLAY/bin" ;; esac
OVL=$([ -n "$SUITE_OVERLAY" ] && [ -f "$SUITE_OVERLAY/values" ] && [ -f "$OVB/rc-hosts" ] && [ -f "$OVI" ] && echo "$SUITE_OVERLAY")
# through() too: the job goes behind claude-host once this Mac's sitting is done (none here: a scratch HOME)
[ -n "$OVL" ] && { plist=$(warn() { echo "$*" >&2; }; LB="$OVB"; SELF="$OVL"; eval "$(sed -n '/^through()/,/^}/p;/^autofinish_plist()/,/^}/p' "$OVI")"; autofinish_plist) || { echo "  FAIL autofinish_plist wrote no plist: its reason is above"; fails=$((fails+1)); }; }
[ -n "$OVL" ] && echo "$plist" > "$T/af.plist"
[ -n "$OVL" ] || echo "  --   no overlay with its launcher folder, or no lighthouse, here: the plist case skipped"
if [ -n "$OVL" ] && command -v plutil >/dev/null; then
  plutil -lint "$T/af.plist" >/dev/null 2>&1 && echo "  ok   the plist lints" || { echo "  FAIL plist lint"; fails=$((fails+1)); }
  check "$(plutil -extract Label raw -o - "$T/af.plist" | sed 's/^.*\.autofinish$/<prefix>.autofinish/')" "<prefix>.autofinish" "  label <the overlay's label prefix>.autofinish"
  check "$(plutil -extract StartInterval raw -o - "$T/af.plist")" "600" "  every 10 min"
  check "$(plutil -extract RunAtLoad raw -o - "$T/af.plist")" "true" "  and at load"
  check "$(for k in 0 1 2; do plutil -extract ProgramArguments.$k raw -o - "$T/af.plist"; done | tr '\n' ' ')" \
    "/usr/bin/python3 $OVB/autofinish --sweep " "  the launcher folder's autofinish --sweep"
  check "$(plutil -extract StandardOutPath raw -o - "$T/af.plist")" "$HOME/Library/Logs/claude-weekly/autofinish-launchd.log" "  logs in claude-weekly"
fi

echo "the landing ladder (skipper-modes S3b): rule M for a dnd or yolo branch, held_slice for what it holds"
newrepo modes '{"checkpoint": true, "main": "main", "records": ["docs/"], "autofinish_exclude": ["hooks/"]}'
mkdir -p .helloworld && printf -- '- check: true\n' > AGENTS.md && printf '# published\npub.md\n' > .helloworld/allowlist.txt
echo '{"a": 1}' > docs/old.json && git add -A && git commit -qm "contract, twin, data" && git push -q origin main
cd "$T" || exit 1
M=modes; RUNS="$HOME/Library/Logs/claude-weekly/run-seed-runs"; mkdir -p "$RUNS"
moderec() { printf '{"branch": "%s", "started": 1, "task_mode": "%s", "repo": "%s"}\n' "$(br "$1")" "$2" "$T/projects/$M" > "$RUNS/$1.json"; }
mk $M m-code bin/x.py "print(1)"; moderec m-code dnd
mk $M m-yolo bin/y.py "print(1)"; moderec m-yolo yolo
mk $M m-ask docs/a.md "a record"; moderec m-ask ask
mk $M m-ask-due docs/due-m.md "$DLIST"; moderec m-ask-due ask
mk $M m-none bin/z.py "print(1)"
mk $M m-taken docs/taken-m.md "$DLIST"; moderec m-taken dnd
mk $M m-taken-default docs/taken-d.md "$DLIST"
mk $M m-open docs/stands-m.md "$DLIST"; moderec m-open dnd
mk $M m-overruled docs/overruled-m.md "$DLIST"; moderec m-overruled dnd
mk $M m-stray TODO.md "- [ ] later"; moderec m-stray yolo
mk $M m-bin docs/blob.bin "x"; printf 'a\0b' > "$(wtp $M m-bin)/docs/blob.bin"; moderec m-bin yolo
git -C "$(wtp $M m-bin)" commit -qam "binary" -m "Deployed: no" && git -C "$(wtp $M m-bin)" push -q
mk $M m-start-rec bin/s.py "print(1)"; moderec m-start-rec dnd
mk $M m-live docs/taken-l.md "$DLIST" "Deployed: the pack to Drive"; moderec m-live dnd
mk $M m-live-code bin/l.py "print(1)" "Deployed: the pack to Drive"; moderec m-live-code dnd
printf '{"branch": "%s", "started": 9, "repo": "%s"}\n' "$(br m-start-rec)" "$T/projects/$M" > "$RUNS/m-start-rec-finish.json"
mk $M hs-money docs/cost.md 'it costs $40 a month; a model run is $10 ($0.19 effective); `$5` in code; | $0 |'
mk $M hs-cost docs/cheap.md 'a model run is $10 ($0.19 effective), a table cell | $0 |, and `echo $1`'
mk $M hs-gate hooks/h.py "print(1)"
mk $M hs-pub pub.md "public words"
mk $M hs-del docs/new.md "x"; git -C "$(wtp $M hs-del)" rm -q docs/old.json && git -C "$(wtp $M hs-del)" commit -qm "drop the data" && git -C "$(wtp $M hs-del)" push -q
mk $M hs-yolo docs/y.md "  Taken unattended (Sam's yolo, 2026-10-22): A"
ghjson
python3 "$B/autofinish" --dry-run "$T/projects/$M" > "$T/out-m" 2>&1
check "$(line "$T/out-m" m-code)" "start (M)" "code in a records repo, the ship in dnd → M (any shape: the mode is the owner's word)"
check "$(line "$T/out-m" m-yolo)" "start (M)" "  in yolo → M"
check "$(line "$T/out-m" m-ask)" "start (A)" "a branch in mode ask is judged by the rules (its runner holds every start)"
check "$(line "$T/out-m" m-ask-due)" "skip: asks (docs/due-m.md: memo due, but mode ask — nobody answers it but Sam)" \
  "  but rule D never stands a due doc in mode ask: a stand would answer for the owner (landing review 8)"
check "$(line "$T/out-m" m-none)" "skip: not records (bin/z.py)" "no sent task: the rules, unchanged"
check "$(line "$T/out-m" m-taken)" "start (M)" "a taken doc in mode dnd: no veto, M"
check "$(line "$T/out-m" m-taken-default)" "skip: asks (docs/taken-d.md: memo taken)" "  with no mode, a taken doc still never starts (yolo-veto D1 for default)"
check "$(line "$T/out-m" m-open)" "skip: asks (docs/stands-m.md: memo stands-at — lands once nothing is open)" "an open item in mode dnd: skip"
check "$(line "$T/out-m" m-overruled)" "skip: asks (docs/overruled-m.md: memo overruled — lands once nothing is open)" "rule M refuses an overrule in mode dnd"
check "$(line "$T/out-m" m-stray)" "skip: asks (TODO.md: - [ ])" "  an asks line outside a D-list doc: skip, whatever the mode"
check "$(line "$T/out-m" m-bin)" "skip: binary (docs/blob.bin)" "never a binary, whatever the mode"
check "$(line "$T/out-m" m-start-rec)" "start (M)" "a later --start record (autofinish's own launch) does not hide the build run's mode"
check "$(line "$T/out-m" m-live)" "start (M)" "a deployed dnd branch with a taken doc: rule M, never L's --by sweep (landing review 18)"
check "$(line "$T/out-m" m-live-code)" "start (L)" "  a deployed dnd branch with no taken doc: rule L, at once, never held at a ready PR (follow-ups item 1)"
CLAUDE_TIER_CLAUDE_JSON="$T/tier-tight.json" python3 "$B/autofinish" --dry-run "$T/projects/$M" > "$T/out-mt" 2>&1
check "$(line "$T/out-mt" m-code)" "start (M)" "a tight week does not pause rule M (2026-11-17)"
check "$(line "$T/out-mt" m-live)" "start (M)" "  …a deployed one neither"
check "$(line "$T/out-mt" m-live-code)" "start (L)" "  …and a deployed one without a taken doc is L's"
mk $M hs-newpub new.md "new public words"
printf 'new.md\n' >> "$(wtp $M hs-newpub)/.helloworld/allowlist.txt"
git -C "$(wtp $M hs-newpub)" commit -qam "list it" -m "Deployed: no" && git -C "$(wtp $M hs-newpub)" push -q
mk $M hs-unpub docs/why.md "unpublished"
printf '# published\n' > "$(wtp $M hs-unpub)/.helloworld/allowlist.txt"
git -C "$(wtp $M hs-unpub)" commit -qam "unlist pub.md" -m "Deployed: no" && git -C "$(wtp $M hs-unpub)" push -q
mk $M hs-listonly docs/listed.md "a note"   # lists AGENTS.md, a file main has and the branch leaves alone
printf 'AGENTS.md\n' >> "$(wtp $M hs-listonly)/.helloworld/allowlist.txt"
git -C "$(wtp $M hs-listonly)" commit -qam "list AGENTS.md" -m "Deployed: no" && git -C "$(wtp $M hs-listonly)" push -q
python3 - "$B/autofinish" "$T/projects/$M" "$T/projects/demo" "$(wtp $M m-code)" "$(wtp $D a-ok)" "$T/projects/$M/.claude/worktrees" <<'PYHELD' > "$T/held" 2>&1
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
repo, demo, code, aok, wts = sys.argv[2:7]
w = lambda t: os.path.join(wts, t)
for wt, mode in ((code, "dnd"), (code, "yolo"), (code, "ask"), (code, "default"), (code, None), (w("hs-money"), "dnd"),
                 (w("hs-cost"), "dnd"), (w("hs-gate"), "dnd"), (w("hs-gate"), "yolo"), (w("hs-pub"), "dnd"), (w("hs-del"), "dnd"),
                 (w("hs-yolo"), "dnd"), (w("hs-yolo"), "yolo")):
    print(m.held_slice(repo, wt, "main", mode))
print(m.held_slice(demo, aok, "main", "dnd"))
m.LAUNCHER = "modes"
print(m.held_slice(repo, w("hs-gate"), "main", "yolo"))
print(m.runner_by(code, "M"), m.runner_by(w("hs-cost"), "M"))
m.LAUNCHER = "nothing-here"
print(m.held_slice(repo, w("hs-newpub"), "main", "dnd"))
print(m.held_slice(repo, w("hs-unpub"), "main", "dnd"))
print(m.held_slice(repo, w("hs-listonly"), "main", "dnd"))
PYHELD
check "$(sed -n 1,5p "$T/held" | tr '\n' '|')" "None|None|mode ask — nothing lands by itself|mode default — a taken answer never lands there (yolo-veto D1)|mode default — a taken answer never lands there (yolo-veto D1)|" \
  "held_slice: plain code lands under dnd and yolo; ask, default and no mode hold"
check "$(sed -n 6p "$T/held")" 'money in the diff (docs/cost.md: $4)' "dnd holds money in the prose a branch adds"
check "$(sed -n 7p "$T/held")" "None" "  a model cost (\$list (\$eff effective)), a bare \$0 and a code span are no money"
check "$(sed -n 8,9p "$T/held" | tr '\n' '|')" "None|None|" \
  "dnd and yolo land an autofinish_exclude path (the owner, 2026-12-05: no gated-path hold)"
check "$(sed -n 10p "$T/held")" "a public publish (pub.md goes to the public twin)" "dnd holds a path the public twin's allowlist publishes"
check "$(sed -n 11p "$T/held")" "a deletion of data (docs/old.json)" "dnd holds a deleted data file"
check "$(sed -n 12,13p "$T/held" | tr '\n' '|')" "an answer taken under yolo, the ship now dnd (docs/y.md)|None|" "dnd holds a yolo-taken answer (no holds were applied to it); yolo lands it"
check "$(sed -n 14p "$T/held")" "None" "dnd in a repo with no contract field lands plain work"
check "$(sed -n 15p "$T/held")" "None" "yolo lands the launcher's own gates too"
check "$(sed -n 16p "$T/held")" "dnd sweep" "runner_by for rule M: the branch's mode, or sweep where it has none (the runner then holds)"
check "$(sed -n 17p "$T/held")" "a public publish (new.md goes to the public twin)" \
  "dnd holds a new file the branch itself adds to the allowlist (D1-B, no-typed-finish's landing)"
check "$(sed -n 18p "$T/held")" "None" "  and a line's removal alone is no publish"
check "$(sed -n 19p "$T/held")" "a public publish (AGENTS.md added to .helloworld/allowlist.txt)" \
  "  a line that lists a file the branch leaves alone holds too (D1-B, the landing review's round 1)"
# a sibling repo's newer record of the same branch name, in mode ask, is not this branch's (re-review of the landing fixes)
printf '{"branch": "%s", "started": 2, "task_mode": "ask", "repo": "%s"}\n' "$(br m-code)" "$T/projects/demo" > "$RUNS/m-code-sibling.json"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("autofinish", sys.argv[1]).load_module(); print(m.runner_by(sys.argv[2], "M"))' "$B/autofinish" "$(wtp $M m-code)" 2>&1)" "dnd" \
  "  runner_by reads the mode with its repo: a sibling repo's same-named branch in ask does not lower it"
rm -f "$RUNS/m-code-sibling.json"
rm_own "$RUNS"/m-*.json

echo "the origin gate, in process: autofinish-run's tip_gate (its roads are test_autofinish_run's, a Mac's suite; these run on Linux too)"
cat > "$T/gate.py" <<'GATE'
import sys, types
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
mode = sys.argv[4]
if mode.startswith("spent"):   # the send spent its budget: a road that must still read origin, and one that need not
    t.deadline, t.reserve = 0, 0
why = m.tip_gate(t, types.SimpleNamespace(dry=mode == "dry", by=sys.argv[3]), follow=mode in ("follow", "dry"), strict=mode == "spent-strict")
print("%s|%s" % (t.tip, why))
GATE
gate() { env -u SKIPPER_SCOPE -u AUTOFINISH_CALLER_UNATTENDED AUTOFINISH_END_WARM=/usr/bin/true python3 "$T/gate.py" "$B/autofinish-run" "$GW" "${1:-override}" "${2:-follow}" 2>&1; }
# origin gains a commit this worktree never saw: its sha
gate_ahead() { local o="$T/origin-demo.git" g; g=$(git -C "$o" rev-parse "refs/heads/$GB"); g=$(git -C "$o" -c user.name=t -c user.email=t@t commit-tree "$g^{tree}" -p "$g" -m "$1"); git -C "$o" update-ref "refs/heads/$GB" "$g"; echo "$g"; }
mk demo gate-tip f-gate "the seed"; GW=$(wtp demo gate-tip); GB=$(br gate-tip); GT=$(git -C "$GW" rev-parse HEAD)
check "$(gate)" "$GT|None" "equal to origin: unchanged, the gate silent"
git -C "$GW" commit -q --allow-empty -m "local only"; GL=$(git -C "$GW" rev-parse HEAD)
check "$(gate)" "$GL|None" "ahead of origin: unchanged (the send or /finish pushes it)"
git -C "$GW" reset -q --hard "$GT"
GN=$(gate_ahead "the build, on origin"); echo scratch > "$GW/scratch.txt"
gate > "$T/gate.out"; has "$T/gate.out" "$GT|origin's $GB is at ${GN:0:7}, ahead of this worktree's tip ${GT:0:7}, and 1 uncommitted file(s)" "behind and dirty: refused"
check "$(git -C "$GW" rev-parse HEAD)" "$GT" "  the tree unmoved"
rm -f "$GW/scratch.txt"
gate any nofollow > "$T/gate.out"; has "$T/gate.out" "origin's $GB moved on to ${GN:0:7}, past the tip ${GT:0:7} this run was given" "behind, a road that may not move it (the peer's job): refused"
check "$(git -C "$GW" rev-parse HEAD)" "$GT" "  the tree unmoved"
gate any spent > "$T/gate.out"; has "$T/gate.out" "$GT|None" "behind, the budget spent, an ordinary road: origin not read, the gate's one pass"
has "$T/gate.out" "was not compared with origin's" "  saying so"
gate any spent-strict > "$T/gate.out"; has "$T/gate.out" "origin's $GB moved on to ${GN:0:7}" "behind, the budget spent, the send's fallback: read past the budget, refused"
check "$(git -C "$GW" rev-parse HEAD)" "$GT" "  the tree unmoved"
gate > "$T/gate.out"; has "$T/gate.out" "fast-forwarded from ${GT:0:7} to ${GN:0:7}, origin's tip: that tip is the one landed" "behind and clean: fast-forwarded, in one line"
has "$T/gate.out" "$GN|None" "  the run goes on, on that tip"
check "$(git -C "$GW" rev-parse HEAD)" "$GN" "  the tree moved"
GT=$GN; GN=$(gate_ahead "more, on origin")
gate sweep > "$T/gate.out"; has "$T/gate.out" "$GN|this start was judged on ${GT:0:7}, not ${GN:0:7}: the next start judges that tip" "the sweep, behind and clean: moved, and refused: it never judged that tip"
GT=$GN; GN=$(gate_ahead "apart, on origin"); printf 'here\n' > "$GW/apart.txt"; git -C "$GW" add apart.txt; git -C "$GW" commit -q -m "apart, here"; GL=$(git -C "$GW" rev-parse HEAD)
gate > "$T/gate.out"; has "$T/gate.out" "$GL|origin's $GB is at ${GN:0:7}, apart from this worktree's tip ${GL:0:7}: neither holds the other" "diverged: refused"
has "$T/gate.out" "(origin never held commit(s) ${GL:0:7}: made here after its last push or fetch)" "  naming the commit origin never held (finish-stale-tip (a))"
check "$(git -C "$GW" rev-parse HEAD)" "$GL" "  the tree unmoved"
# a peer's /finish curates the branch and force-pushes it: origin's tip holds every change of this tip, apart from it
# (the checkpoint push first: origin's branch held GL once, and this host saw it, so the curation saw it too)
git -C "$GW" send-pack "$T/origin-demo.git" "+$GL:refs/heads/$GB" > /dev/null 2>&1; git -C "$GW" fetch -q origin
GC=$(git -C "$T/origin-demo.git" -c user.name=t -c user.email=t@t commit-tree "$GL^{tree}" -p "$GN" -m "curated"); git -C "$T/origin-demo.git" update-ref "refs/heads/$GB" "$GC"
# the curated tip's object already here (another ref brought it) while origin's tracking ref lags: a dry run says a
# start fetches it, and the next start fetches it into the ref before stalecopy judges by it (round 1's review)
git -C "$GW" fetch -q --refmap= origin "+refs/heads/$GB:refs/lag/$GB"
check "$(git -C "$GW" rev-parse "refs/remotes/origin/$GB")" "$GL" "the curated object here, the tracking ref lagging at the copy's tip"
gate any dry > "$T/gate.out"; has "$T/gate.out" "autofinish-run --dry: origin's $GB is at ${GC:0:7}, past this clone's ref: a start fetches it and judges it" \
  "  a dry run: saying a start fetches it, never 'could not be judged'"
hasnt "$T/gate.out" "could not be judged" "    no refusal"
check "$(git -C "$GW" rev-parse HEAD) $(git -C "$GW" rev-parse "refs/remotes/origin/$GB")" "$GL $GL" "    the tree and the ref unmoved"
git -C "$GW" update-ref -d "refs/lag/$GB"
gate any nofollow > "$T/gate.out"; has "$T/gate.out" "apart from this worktree's tip ${GL:0:7} but holding every change of it (a peer's curated rewrite): this road may not move the tree" \
  "stale copy, a road that may not move it: refused, saying origin holds it"
check "$(git -C "$GW" rev-parse HEAD)" "$GL" "  the tree unmoved"
echo scratch > "$GW/scratch.txt"
gate > "$T/gate.out"; has "$T/gate.out" "$GL|origin's $GB is at ${GC:0:7}, apart from but holding every change of this worktree's tip ${GL:0:7}, and 1 uncommitted file(s) keep it from being reset to it" \
  "stale copy and dirty: refused"
check "$(git -C "$GW" rev-parse HEAD)" "$GL" "  the tree unmoved"
rm -f "$GW/scratch.txt"
gate > "$T/gate.out"; has "$T/gate.out" "$GB reset from ${GL:0:7} to ${GC:0:7}, origin's tip, a peer's curated rewrite of what it held (origin's branch held ${GL:0:7}); the old tip is on the local backup branch $GB-local-pre-reset; origin's tip ${GC:0:7} is the one landed" \
  "stale copy and clean: reset to origin, in one line"
has "$T/gate.out" "$GC|None" "  the run goes on, on that tip"
check "$(git -C "$GW" rev-parse HEAD)" "$GC" "  the tree moved"
check "$(git -C "$GW" rev-parse "refs/heads/$GB-local-pre-reset")" "$GL" "  the old tip on the local backup branch"
check "$(git -C "$T/origin-demo.git" rev-parse --verify --quiet "refs/heads/$GB-local-pre-reset" || echo none)" "none" "  never pushed"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["from"], d["to"], d.get("backup"))' "$(git -C "$GW" rev-parse --absolute-git-dir)/claude/autofinish-origin.json")" \
  "$GL $GC $GB-local-pre-reset" "  the move recorded with its backup, for the run's note"
cat > "$T/note.py" <<'NOTE'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
t.tip = m.git(t.path, "rev-parse", "HEAD")
print(m.origin_note(t))
NOTE
python3 "$T/note.py" "$B/autofinish-run" "$GW" > "$T/note.out" 2>&1
has "$T/note.out" "The origin gate reset this worktree from ${GL:0:7} (kept on the local branch $GB-local-pre-reset; origin's tip held every change it had) to ${GC:0:7}" \
  "  the run's note names the reset and the backup"
has "$T/note.out" "curated" "  and the commits it took in"
has "$T/note.out" "\`git diff ${GL:0:7} ${GC:0:7} -- <memo>\` shows" "  and the answers by the two tips' diff"
hasnt "$T/note.out" "git log -p" "    never the log's patch, which shows the curated squash's whole memo as added"
# the curated tip sits on a newer main: main's own commits are not this run's to take in (round 1's review)
OM=$(git -C "$GW" rev-parse --verify --quiet refs/remotes/origin/main)
git -C "$GW" update-ref refs/remotes/origin/main "$GN"
python3 "$T/note.py" "$B/autofinish-run" "$GW" > "$T/note.out" 2>&1
has "$T/note.out" "curated" "  past a main that moved: the curated commit named"
hasnt "$T/note.out" "apart, on origin" "    and main's own commit not"
if [ -n "$OM" ]; then git -C "$GW" update-ref refs/remotes/origin/main "$OM"; else git -C "$GW" update-ref -d refs/remotes/origin/main; fi

echo "finish-stale-tip (b)–(g) in process: busy warm run, tree-move floor and cap, strict_left, --dry checks, single origin read"
cat > "$T/fst_followups.py" <<'PY'
import io, contextlib, os, subprocess, sys, tempfile, time, types
from importlib.machinery import SourceFileLoader
from unittest.mock import patch
m = SourceFileLoader("autofinish_run", sys.argv[1]).load_module()
gw, gb, origin_bare = sys.argv[2], sys.argv[3], sys.argv[4]
assert m.ORIGIN_RC == m.common.ORIGIN_RC == 6

def advance_origin(msg):
    p = subprocess.check_output(["git", "-C", origin_bare, "rev-parse", "refs/heads/" + gb], text=True).strip()
    c = subprocess.check_output(["git", "-C", origin_bare, "-c", "user.name=t", "-c", "user.email=t@t",
                                 "commit-tree", p + "^{tree}", "-p", p, "-m", msg], text=True).strip()
    subprocess.check_call(["git", "-C", origin_bare, "update-ref", "refs/heads/" + gb, c])
    return c

gt = m.git(gw, "rev-parse", "HEAD")
gn = advance_origin("fst-followups ahead")
args_ov = types.SimpleNamespace(dry=False, by="override", rule="C", merge=False, hold=False,
                                digest=None, session=None, on="here", priority=None)
# (d) --dry on an unfetched origin commit (before any non-dry call fetches gn): checks follow, end_warm (--dry-run) and porcelain_dirty
args_dry = types.SimpleNamespace(dry=True, by="override", rule="C", merge=False, hold=False,
                                 digest=None, session=None, on="here", priority=None)
why_d_nf = m.tip_gate(m.Tree(gw), args_dry, follow=False)
assert why_d_nf and ("moved on to %s, past the tip %s" % (gn[:7], gt[:7])) in why_d_nf, why_d_nf
with patch.object(m, "end_warm", return_value="its dispatch run could not be ended first: busy"):
    why_d_warm = m.tip_gate(m.Tree(gw), args_dry, follow=True)
assert why_d_warm and "not moved yet: its dispatch run could not be ended first: busy" in why_d_warm, why_d_warm
dirty_f = os.path.join(gw, "fst-dry-dirty.txt")
open(dirty_f, "w").write("x\n")
try:
    with patch.object(m, "end_warm", return_value=None):
        why_d_dirty = m.tip_gate(m.Tree(gw), args_dry, follow=True)
    assert why_d_dirty and "1 uncommitted file(s) keep it from moving" in why_d_dirty, why_d_dirty
finally:
    os.remove(dirty_f)
assert not m.git(gw, "rev-parse", "--verify", "--quiet", gn + "^{commit}")  # --dry fetched nothing

# (b) behind origin, end_warm refuses a busy run: names origin's ahead tip + not fast-forwarded yet, tree unmoved
with patch.object(m, "end_warm", return_value="its dispatch run could not be ended first: busy"):
    why_b = m.tip_gate(m.Tree(gw), args_ov, follow=True)
assert ("ahead of this worktree's tip %s, not fast-forwarded yet: its dispatch run could not be ended first: busy"
        % gt[:7]) in (why_b or ""), why_b
assert m.git(gw, "rev-parse", "HEAD") == gt

# (c) tree-move floor (10 s > old 3 s): 5 s left refuses before merge --ff-only; full budget bounds ff timeout <= 60 s
t_short = m.Tree(gw)
t_short.budget, t_short.reserve, t_short.deadline = 40.0, 6, time.time() + 11.0  # have = 5 s < 10 s
with patch.object(m, "end_warm", return_value=None):
    why_c_floor = m.tip_gate(t_short, args_ov, follow=True)
assert why_c_floor and ("not fast-forwarded to origin's %s: out of time" % gn[:7]) in why_c_floor, why_c_floor
assert m.git(gw, "rev-parse", "HEAD") == gt  # fetched gn, refused before touching HEAD

# (c) strict_left: past caller's wait refuses without running ls-remote; near deadline caps timeout < ORIGIN_READ_S
real_qg = m.quiet_git
ls_timeouts = []
def spy_qg(where, *a, **kw):
    if a[:1] == ("ls-remote",):
        ls_timeouts.append(kw.get("timeout"))
    return real_qg(where, *a, **kw)
t_past = m.Tree(gw)
t_past.budget, t_past.reserve, t_past.deadline = 40.0, 6, time.time() - 5.0
with patch.object(m, "quiet_git", side_effect=spy_qg), contextlib.redirect_stdout(io.StringIO()):
    assert m.read_origin(t_past, strict=True) is None and ls_timeouts == [], ls_timeouts
t_near = m.Tree(gw)
t_near.budget, t_near.reserve, t_near.deadline = 40.0, 6, time.time() + 3.0  # 3 + 3 - 1 = 5 s < 10 s
with patch.object(m, "quiet_git", side_effect=spy_qg):
    assert m.read_origin(t_near, strict=True) == gn and len(ls_timeouts) == 1 and 3.5 <= ls_timeouts[0] <= 5.5, ls_timeouts

# (g) tip_relation's missing-object None -> "could not be judged", and porcelain_dirty failure -> "git status failed"
with patch.object(m, "ancestor_clean", return_value=None):
    why_g_rel = m.tip_gate(m.Tree(gw), args_ov, follow=True)
assert why_g_rel and "could not be judged against this worktree's tip" in why_g_rel, why_g_rel
with patch.object(m, "end_warm", return_value=None), patch.object(m, "porcelain_dirty", return_value=([], "index corrupt")):
    why_g_st = m.tip_gate(m.Tree(gw), args_ov, follow=True)
assert why_g_st == "%s not fast-forwarded to origin's %s: git status failed in %s: index corrupt" % (
    gb, gn[:7], t_near.path), why_g_st

# (c) + (g): clean behind start with no warm run stopped: merge --ff-only timeout <= 60 s, and ONE ls-remote across tip_gate + enqueue
ff_timeouts, ls_calls = [], []
def track_qg(where, *a, **kw):
    if a[:1] == ("ls-remote",):
        ls_calls.append(a)
    return real_qg(where, *a, **kw)
real_tm = m.stalecopy().tree_move
def track_tm(where, *a, **kw):   # the fast-forward is a tree move: waited on up to the cap, never killed
    if a[:2] == ("merge", "-q"):
        ff_timeouts.append(kw.get("wait"))
    return real_tm(where, *a, **kw)
t_go = m.Tree(gw)
t_go.budget, t_go.reserve, t_go.deadline = 110.0, 25, time.time() + 110.0
t_go.ladder = (None, None, False, None)
with patch.object(m, "quiet_git", side_effect=track_qg), patch.object(m.stalecopy(), "tree_move", side_effect=track_tm), \
        patch.object(m, "end_warm", return_value=None), contextlib.redirect_stdout(io.StringIO()):
    assert m.tip_gate(t_go, args_ov, follow=True) is None
    assert m.enqueue(t_go, types.SimpleNamespace(**dict(vars(args_ov), dry=True, on=None)), "override", "") == 0
assert len(ls_calls) == 1, ls_calls
assert len(ff_timeouts) == 1 and 10 <= ff_timeouts[0] <= m.TREE_MOVE_MAX_S == 60, ff_timeouts
assert m.git(gw, "rev-parse", "HEAD") == gn

# (e) enqueue's local fallback uses strict=remote is not None when the failing put spent the check budget (< 3 s left)
started_fb = []
args_fb = types.SimpleNamespace(**dict(vars(args_ov), on=None))
real_popen = subprocess.Popen
def slow_failing_put(cmd, **kw):
    if cmd[1:2] != ["--queue-finish"]:
        return real_popen(cmd, **kw)
    class _P:
        args = cmd
        returncode = 6
        def wait(self, timeout=None):
            advance_origin("moved during slow put")
            t_fb.deadline = time.time() + t_fb.reserve + 1.5  # 1.5 s < 3 s check floor, ~9.5 s strict_left
            return 6
    return _P()
t_fb = m.Tree(gw)
t_fb.budget, t_fb.reserve, t_fb.deadline = 40.0, 6, time.time() + 40.0
t_fb.ladder, t_fb.warm_ended, t_fb.origin_tip = (None, None, False, None), True, gn
with patch.object(m.subprocess, "Popen", side_effect=slow_failing_put), \
        patch.object(m, "finish_runs_here", return_value=True), \
        patch.object(m, "start_here", side_effect=lambda *a, **kw: (started_fb.append(1), 0)[1]), \
        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    rc_fb = m.enqueue(t_fb, args_fb, "override", "")
if getattr(t_fb, "held", None) and os.path.exists(t_fb.held):
    os.remove(t_fb.held)
subprocess.check_call(["git", "-C", origin_bare, "update-ref", "refs/heads/" + gb, gn])
assert rc_fb == m.ORIGIN_RC == 6 and started_fb == [], (rc_fb, started_fb)
# while an already-offline start (remote is None before the put) keeps strict=False and reaches start_here
def offline_failing_put(cmd, **kw):
    if cmd[1:2] != ["--queue-finish"]:
        return real_popen(cmd, **kw)
    class _P:
        args = cmd
        returncode = 1
        def wait(self, timeout=None):
            t_off.deadline = time.time() + t_off.reserve + 1.5
            return 1
    return _P()
t_off = m.Tree(gw)
t_off.budget, t_off.reserve, t_off.deadline = 40.0, 6, time.time() + 40.0
t_off.ladder, t_off.warm_ended, t_off.origin_tip = (None, None, False, None), True, None
with patch.object(m.subprocess, "Popen", side_effect=offline_failing_put), \
        patch.object(m, "finish_runs_here", return_value=True), \
        patch.object(m, "start_here", side_effect=lambda *a, **kw: (started_fb.append("offline"), 0)[1]), \
        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    rc_off = m.enqueue(t_off, args_fb, "override", "")
if getattr(t_off, "held", None) and os.path.exists(t_off.held):
    os.remove(t_off.held)
assert rc_off == 0 and started_fb == ["offline"], (rc_off, started_fb)
# a local HEAD move during a failed put is a plain refusal (3), never the origin gate's exit 6 and its --here hint
def moving_failing_put(cmd, **kw):
    if cmd[1:2] != ["--queue-finish"]:
        return real_popen(cmd, **kw)
    class _P:
        args = cmd
        returncode = 1
        def wait(self, timeout=None):
            t_hm.tip = "0" * 40   # the worktree's HEAD no longer the tip the start judged
            return 1
    return _P()
t_hm = m.Tree(gw)
t_hm.budget, t_hm.reserve, t_hm.deadline = 40.0, 6, time.time() + 40.0
t_hm.ladder, t_hm.warm_ended, t_hm.origin_tip = (None, None, False, None), True, None
err_hm = io.StringIO()
with patch.object(m.subprocess, "Popen", side_effect=moving_failing_put), \
        patch.object(m, "finish_runs_here", return_value=True), \
        patch.object(m, "start_here", side_effect=lambda *a, **kw: (started_fb.append("moved"), 0)[1]), \
        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err_hm):
    rc_hm = m.enqueue(t_hm, args_fb, "override", "")
if getattr(t_hm, "held", None) and os.path.exists(t_hm.held):
    os.remove(t_hm.held)
assert rc_hm == 3 and "moved" not in started_fb and "while the queue put ran" in err_hm.getvalue(), (rc_hm, err_hm.getvalue())

# (a)/(g) porcelain_dirty failure on a curated stale copy frames "not reset to origin's", and (c) stalecopy.settle bounds _Late
gl_old = m.git(gw, "rev-parse", "refs/heads/" + gb + "-local-pre-reset")
subprocess.check_call(["git", "-C", gw, "reset", "-q", "--hard", gl_old])
with patch.object(m, "end_warm", return_value=None), patch.object(m, "porcelain_dirty", return_value=([], "no answer in 3 s")):
    why_g_st_reset = m.tip_gate(m.Tree(gw), args_ov, follow=True)
assert why_g_st_reset == "%s not reset to origin's %s: git status failed in %s: no answer in 3 s" % (
    gb, gn[:7], t_near.path), why_g_st_reset
sc = m.stalecopy()
code_s, text_s, bak_s = sc.settle(gw, gb, gn, timeout=4)
assert code_s == sc.UNSURE and "under 5 s to reset" in text_s and bak_s is None, (code_s, text_s, bak_s)
assert m.git(gw, "rev-parse", "HEAD") == gl_old
# pre-reset _Late (held() finishes with 0.5 s < 1 s before end): catches _Late and returns UNSURE (5), never exit 1
sclock = [1000.0]
real_sc_held = sc.held
def late_held(*a, **kw):
    res = real_sc_held(*a, **kw)
    sclock[0] = 1119.5  # default timeout=120 -> end = 1120.0 -> 0.5 s left < 1 s -> _rest raises _Late
    return res
with patch.object(sc.time, "monotonic", side_effect=lambda: sclock[0]), \
        patch.object(sc, "held", side_effect=late_held):
    rc_late, text_late, _ = sc.settle(gw, gb, gn, timeout=120)
assert rc_late == sc.UNSURE == 5 and "settling it took longer than 120 s" in text_late, (rc_late, text_late)
assert m.git(gw, "rev-parse", "HEAD") == gl_old
# backup_name also honours end=_rest(end, timeout): < 1 s left during backup_name catches _Late cleanly before reset
code_bn, text_bn, bak_bn = None, "", None
sclock_bn = [1500.0]
real_sc_git = sc._git
def bn_held(*a, **kw):
    res = real_sc_held(*a, **kw)
    sclock_bn[0] = 1504.0  # 6.0 s left >= 5 s -> reaches backup_name with _rest(end, 10) == 6.0 (< 10)
    return res
def slow_before_backup(where, *a, **kw):
    res = real_sc_git(where, *a, **kw)
    if a[:3] == ("rev-parse", "--verify", "--quiet") and a[3].startswith("refs/heads/" + gb + "-local-pre-reset"):
        assert 5.5 <= kw.get("timeout", 999) <= 6.5, kw
        sclock_bn[0] = 1509.5  # timeout=10 -> end = 1510.0 -> next _rest raises _Late
    return res
with patch.object(sc.time, "monotonic", side_effect=lambda: sclock_bn[0]), \
        patch.object(sc, "held", side_effect=bn_held), patch.object(sc, "_git", side_effect=slow_before_backup):
    code_bn, text_bn, bak_bn = sc.settle(gw, gb, gn, timeout=10)
assert code_bn == sc.UNSURE and "settling it took longer than 10 s" in text_bn and bak_bn is None, (code_bn, text_bn, bak_bn)
assert m.git(gw, "rev-parse", "HEAD") == gl_old
# post-reset < 1 s left before end (git reset --keep moved HEAD and left 0.5 s): rev-parse HEAD still runs and exits 0 (HELD)
sclock2 = [2000.0]
real_sc_move = sc.tree_move
reset_waits = []
def slow_reset_move(where, *a, **kw):
    reset_waits.append(kw.get("wait"))
    res = real_sc_move(where, *a, **kw)
    if a[:2] == ("reset", "--keep"):
        sclock2[0] = 2119.5  # timeout=120 -> end = 2120.0 -> 0.5 s left after HEAD already moved
    return res
with patch.object(sc.time, "monotonic", side_effect=lambda: sclock2[0]), \
        patch.object(sc, "tree_move", side_effect=slow_reset_move):
    rc_post, text_post, _ = sc.settle(gw, gb, gn, timeout=120)
assert rc_post == sc.HELD == 0 and "reset from" in text_post and m.git(gw, "rev-parse", "HEAD") == gn, (rc_post, text_post)
assert reset_waits and 5 <= reset_waits[-1] <= 120, reset_waits
# the CLI (dispatch's build road) settles unbounded, as before (c): its reset waits MOVE_WAIT_S, never a kill
seen_cli = {}
def cli_settle(*a, **kw):
    seen_cli.update(kw)
    return sc.HELD, "stub", None
with patch.object(sc, "settle", side_effect=cli_settle), contextlib.redirect_stdout(io.StringIO()):
    assert sc.main(["settle", gw, gb, gn]) == sc.HELD
assert seen_cli.get("bounded") is False, seen_cli
# a tree move past its wait is never killed: git goes on and finishes, and the answer says so (124, STILL_MOVING)
mv_dir = tempfile.mkdtemp(dir=os.path.dirname(origin_bare))   # inside $T: the suite's trap removes it
subprocess.check_call(["git", "init", "-q", mv_dir])
mv_bin = tempfile.mkdtemp(dir=os.path.dirname(origin_bare))
with open(os.path.join(mv_bin, "git"), "w") as f:
    f.write("#!/bin/sh\nsleep 2\n: > \"$2/finished\"\n")
os.chmod(os.path.join(mv_bin, "git"), 0o755)
with patch.dict(os.environ, {"PATH": mv_bin + os.pathsep + os.environ["PATH"]}):
    rc_mv, _, err_mv = sc.tree_move(mv_dir, "reset", "--keep", "-q", "HEAD", wait=0.5)
assert rc_mv == 124 and err_mv == sc.STILL_MOVING % 1 and "(never killed mid-move)" in err_mv, (rc_mv, err_mv)
for _ in range(50):
    if os.path.exists(os.path.join(mv_dir, "finished")):
        break
    time.sleep(0.1)
assert os.path.exists(os.path.join(mv_dir, "finished")), "tree_move killed git past its wait"
with patch.object(sc, "tree_move", return_value=(124, "", sc.STILL_MOVING % 10)):
    ff_slow = m.fast_forward(gw, gn, timeout=10)
assert ff_slow == sc.STILL_MOVING % 10, ff_slow
# a status cut short leaves no index.lock: porcelain_dirty asks git for no optional locks (round 2's probe)
seen_st = []
with patch.object(m, "quiet_git", side_effect=lambda w, *a, **kw: (seen_st.append(a), (0, "", ""))[1]):
    assert m.porcelain_dirty(gw, timeout=3) == ([], None)
assert seen_st == [("--no-optional-locks", "status", "--porcelain")], seen_st
print("ok")
PY
check "$(python3 "$T/fst_followups.py" "$B/autofinish-run" "$GW" "$GB" "$T/origin-demo.git" 2>&1)" "ok" \
  "finish-stale-tip (b)–(g): busy warm prefix, 10 s floor + 60 s cap, strict_left, --dry checks, tip_relation/status guards, one ls-remote"

echo "stalecopy.py's content test: names, modes and submodules a copy holds and origin lacks are never stale"
SR="$T/stalecopy"; git init -q -b main "$SR"; git -C "$SR" config user.email t@t; git -C "$SR" config user.name t
printf 'a\n' > "$SR/f"; git -C "$SR" add f; git -C "$SR" commit -qm base
# commit NAME MODE CONTENT [NAME MODE CONTENT…] on the base, through the index alone (a name no filesystem may hold)
sc_commit() { local idx="$T/sc.idx" m="$1"; shift; rm -f "$idx"; GIT_INDEX_FILE="$idx" git -C "$SR" read-tree main
  while [ $# -ge 3 ]; do GIT_INDEX_FILE="$idx" git -C "$SR" update-index --add --cacheinfo "$2,$(printf '%s\n' "$3" | git -C "$SR" hash-object -w --stdin),$1"; shift 3; done
  git -C "$SR" commit-tree "$(GIT_INDEX_FILE="$idx" git -C "$SR" write-tree)" -p main -m "$m"; rm -f "$idx"; }
sc() { python3 "$B/stalecopy.py" judge "$SR" "$1" "$2" > /dev/null 2>&1; echo $?; }
ORIG=$(sc_commit origin x.txt 100644 o)
check "$(sc "$(sc_commit copy ' notes' 100644 n)" "$ORIG")" "3" "a name with a leading space origin lacks: not stale"
check "$(sc "$(sc_commit copy ':x' 100644 n)" "$ORIG")" "3" "a name like pathspec magic (:x) origin lacks: not stale"
check "$(sc "$(sc_commit copy "$(printf 'caf\351')" 100644 n)" "$ORIG")" "3" "a name that is no UTF-8: judged, not a crash"
check "$(sc "$(sc_commit copy run.sh 100755 r)" "$(sc_commit origin run.sh 100644 r)")" "3" "an added file's exec bit origin lacks: not stale"
check "$(sc "$(sc_commit copy l 120000 a)" "$(sc_commit origin l 100644 a)")" "3" "an added symlink origin has as a file: not stale"
check "$(sc "$(sc_commit copy run.sh 100755 r)" "$(sc_commit origin run.sh 100755 r x.txt 100644 o)")" "0" "  the same file and mode on origin: stale"
SUBA=$(git -C "$SR" rev-parse main); SUBB=$(sc_commit other y 100644 y)
GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" read-tree main
GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" update-index --add --cacheinfo "160000,$SUBA,sub"
GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" update-index --add --cacheinfo "100644,$(printf '[submodule "sub"]\n\tpath = sub\n\turl = ./sub\n\tignore = all\n' | git -C "$SR" hash-object -w --stdin),.gitmodules"
SBASE=$(git -C "$SR" commit-tree "$(GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" write-tree)" -p main -m "with sub")
GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" update-index --cacheinfo "160000,$SUBB,sub"
SCOPY=$(git -C "$SR" commit-tree "$(GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" write-tree)" -p "$SBASE" -m "bump sub")
GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" update-index --cacheinfo "160000,$SUBA,sub"
GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" update-index --add --cacheinfo "100644,$(printf 'o' | git -C "$SR" hash-object -w --stdin),x.txt"
SORIG=$(git -C "$SR" commit-tree "$(GIT_INDEX_FILE="$T/sc.idx" git -C "$SR" write-tree)" -p "$SBASE" -m "origin elsewhere"); rm -f "$T/sc.idx"
check "$(sc "$SCOPY" "$SORIG")" "3" "a submodule bump a .gitmodules ignore = all hides from diff: not stale"
check "$(sc "$(sc_commit copy docs/handoff/2026-11-09-t.md 100644 brief docs/handoff/2026-11-09-t.review 100644 r w.txt 100644 w)" "$(sc_commit origin w.txt 100644 w)")" "0" \
  "a seed brief and its .review the curated origin dropped (/finish's step 5): stale"
check "$(sc "$(sc_commit copy docs/2026-11-09-t.md 100644 brief w.txt 100644 w)" "$(sc_commit origin w.txt 100644 w)")" "3" "  the same file outside docs/handoff/: work origin lacks"
check "$(sc "$(sc_commit copy docs/handoff/2026-11-09-t.md 100644 brief w.txt 100644 w)" "$(sc_commit origin docs/handoff/2026-11-09-t.md 100644 other w.txt 100644 w)")" "0" \
  "  a same-day fix round's brief under the seed's own name, other text: stale (origin's brief replaces it; the backup keeps it)"
check "$(sc "$(sc_commit copy docs/handoff/2026-11-09-t.md 100644 brief w.txt 100644 w)" "$(sc_commit origin docs/handoff/2026-11-09-t.md 100644 other)")" "3" \
  "    beside a file origin lacks: not stale"
# insertions at one spot: main's CHANGELOG line beside the branch's, an older snapshot later work extended (round 2)
check "$(sc "$(sc_commit copy f 100644 "$(printf 'mine\na')")" "$(sc_commit origin f 100644 "$(printf 'theirs\nmine\na')")")" "0" "the copy's line beside origin's own at one spot: stale"
check "$(sc "$(sc_commit copy f 100644 "$(printf 'one\na')")" "$(sc_commit origin f 100644 "$(printf 'one\ntwo\na')")")" "0" "  an older snapshot whose line the later work extended: stale"
SCB=$(git -C "$SR" commit-tree "$(sc_commit base cr.txt 100644 "$(printf 'a\r\nz\r')")^{tree}" -p main -m "crlf base")
check "$(sc "$(git -C "$SR" commit-tree "$(sc_commit copy cr.txt 100644 "$(printf 'mine\r\na\r\nz\r')")^{tree}" -p "$SCB" -m c)" \
  "$(git -C "$SR" commit-tree "$(sc_commit origin cr.txt 100644 "$(printf 'theirs\r\nmine\r\na\r\nz\r')")^{tree}" -p "$SCB" -m o)")" "0" \
  "  the same in a CRLF file, whose markers merge-file ends with a CR: stale"
check "$(sc "$(sc_commit copy f 100644 "$(printf 'mine\na')")" "$(sc_commit origin f 100644 "$(printf 'mine \na')")")" "3" "  a line that differs by a space: not stale"
check "$(sc "$(sc_commit copy f 100644 "$(printf 'mine\na')")" "$(sc_commit origin f 100644 "$(printf 'theirs\na')")")" "3" "  another line at that spot: not stale"
# lines met by chance inside origin's block are no insertion beside it (the landing's review, 2026-11-12)
check "$(sc "$(sc_commit copy f 100644 "$(printf '\n}\na')")" "$(sc_commit origin f 100644 "$(printf 'foo {\n\n}\na')")")" "3" \
  "  a blank line and a brace that stand in origin's new block: not stale"
check "$(sc "$(sc_commit copy f 100644 "$(printf '  cleanup();\na')")" "$(sc_commit origin f 100644 "$(printf '  if (debug) {\n  cleanup();\n  }\na')")")" "3" \
  "  a call origin put under an if: not stale"
check "$(sc "$(sc_commit copy f 100644 "$(printf 'mine\na\nb\nc\nd\ne\nf\ng\nlast')")" "$(sc_commit origin f 100644 "$(printf 'theirs\nmine\na')")")" "3" "  an insertion held beside a hunk origin lacks: not stale"
# a name that is no UTF-8 in the refusal text a strict encoder writes (a log, a terminal)
check "$(PYTHONIOENCODING=utf-8:strict python3 "$B/stalecopy.py" judge "$SR" "$(sc_commit copy "$(printf 'bad\377')" 100644 n)" "$ORIG" > "$T/sc.out" 2>&1; echo $?)" "3" \
  "a name that is no UTF-8, printed strictly: no crash"
has "$T/sc.out" 'bad\xff' "  shown backslashed"
# a commit made while the copy was judged is never reset away (round 2): HEAD read again before the reset
# history: a commit made after the curation that only deletes what the branch added nets to nothing content sees (round 3)
SC1=$(git -C "$SR" commit-tree "$(sc_commit copy d.txt 100644 d w.txt 100644 w)^{tree}" -p main -m "B1, pushed")
SC2=$(git -C "$SR" commit-tree "$(sc_commit copy w.txt 100644 w)^{tree}" -p "$SC1" -m "B2: drop d, here only")
SCO=$(sc_commit curated d.txt 100644 d w.txt 100644 w x.txt 100644 o)
git -C "$SR" update-ref refs/remotes/origin/gate "$SC1"
check "$(python3 "$B/stalecopy.py" judge "$SR" "$SC2" "$SCO" gate > "$T/sc.out" 2>&1; echo $?)" "3" "a deletion made here after the curation, never pushed: not stale"
has "$T/sc.out" "origin never held commit(s) ${SC2:0:7}" "  naming the commit"
check "$(sc "$SC2" "$SCO")" "0" "  (content alone, with no branch's snapshots, cannot see it: history is what refuses it)"
# with the branch named, history decides (stalecopy-history, 2026-11-23): a copy whose every commit origin's branch held
# lies in the history of a value it held, and each road that force-pushes a branch proves origin's tip is in what it
# replaces (framework overhead S7), so the curation took it in, whatever its content now; the backup keeps the old tip.
# Until then a content test from every snapshot refused these copies (finish-stale-tip's rounds, 2026-11-10 to 11-12)
git -C "$SR" update-ref --create-reflog refs/remotes/origin/rev "$SC1"; git -C "$SR" update-ref --create-reflog refs/remotes/origin/rev "$SC2"
git -C "$SR" update-ref refs/remotes/origin/rev "$SCO"; git -C "$SR" update-ref refs/remotes/origin/gate "$SCO"   # the curation, fetched
check "$(python3 "$B/stalecopy.py" judge "$SR" "$SC2" "$SCO" rev > "$T/sc.out" 2>&1; echo $?)" "0" "a pushed revert the curation dropped: held (its containment proof took it in)"
has "$T/sc.out" "origin's branch held ${SC2:0:7}" "  naming the value origin held"
check "$(python3 "$B/stalecopy.py" judge "$SR" "$SC1" "$SCO" gate > /dev/null 2>&1; echo $?)" "0" "  the pushed snapshot alone: stale"
check "$(python3 "$B/stalecopy.py" judge "$SR" "$SC1" "$SCO" nogate > /dev/null 2>&1; echo $?)" "3" "  a branch with no reflog here: every commit unseen, refused"
check "$(python3 "$B/stalecopy.py" judge "$SR" "$SC1" "$SC2" nogate > "$T/sc.out" 2>&1; echo $?)" "0" "  a fast-forward with no tracking ref: held (round 1's review: no IndexError)"
hasnt "$T/sc.out" "Traceback" "    no traceback"
# the brief's case: copies at old tips, the line they added rewritten by the branch's own rounds before its curation
# (never pushed: the curator's) and after it, so no content test of origin's tip holds them
screpo() { git init -q -b main "$1"; git -C "$1" config user.email t@t; git -C "$1" config user.name t; }
SH="$T/stalehist"; screpo "$SH"; printf 'a\n' > "$SH/f"; git -C "$SH" add f; git -C "$SH" commit -qm base
git -C "$SH" checkout -qb hist
printf 'a\nline one\n' > "$SH/f"; git -C "$SH" commit -qam H1; H1=$(git -C "$SH" rev-parse HEAD)
git -C "$SH" update-ref --create-reflog refs/remotes/origin/hist "$H1"; git -C "$SH" update-ref --create-reflog refs/remotes/origin/seen1 "$H1"
printf 'a\nline one\nline two\n' > "$SH/f"; git -C "$SH" commit -qam H2; H2=$(git -C "$SH" rev-parse HEAD)
git -C "$SH" update-ref refs/remotes/origin/hist "$H2"
printf 'a\nLINE ONE, rewritten\nline two\n' > "$SH/f"; git -C "$SH" commit -qam "H3: the curator's own round, never pushed"
HO=$(git -C "$SH" commit-tree "HEAD^{tree}" -p main -m curated)
GIT_INDEX_FILE="$T/sh.idx" git -C "$SH" read-tree "$HO"
GIT_INDEX_FILE="$T/sh.idx" git -C "$SH" update-index --add --cacheinfo "100644,$(printf 'a\nline 1\nline 2\n' | git -C "$SH" hash-object -w --stdin),f"
HL=$(git -C "$SH" commit-tree "$(GIT_INDEX_FILE="$T/sh.idx" git -C "$SH" write-tree)" -p "$HO" -m "a later round"); rm -f "$T/sh.idx"
git -C "$SH" update-ref refs/remotes/origin/hist "$HL"; git -C "$SH" update-ref refs/remotes/origin/seen1 "$HL"
git -C "$SH" reset -q --hard "$H1"
check "$(python3 "$B/stalecopy.py" judge "$SH" "$H1" main hist > "$T/sc.out" 2>&1; echo $?)" "5" \
  "a REMOTE that is not origin's branch as this host holds it (main, typed by hand): no verdict, never a reset onto it"
has "$T/sc.out" "is not origin's hist as this host holds it (its tracking ref is at ${HL:0:7})" "  saying where the ref is"
check "$(python3 "$B/stalecopy.py" judge "$SH" "$H1" "$HL" hist > "$T/sc.out" 2>&1; echo $?)" "0" \
  "a copy at an older pushed tip, its line rewritten by later rounds: held"
has "$T/sc.out" "origin's branch held ${H2:0:7}, whose history holds ${H1:0:7}" "  naming the newest value that holds it"
check "$(python3 "$B/stalecopy.py" judge "$SH" "$H2" "$HL" hist > /dev/null 2>&1; echo $?)" "0" "  a copy at the tip origin held before the curation: held"
check "$(python3 "$B/stalecopy.py" judge "$SH" "$H1" "$HL" seen1 > /dev/null 2>&1; echo $?)" "0" "  a host that saw only its own push, never that tip: held"
check "$(python3 "$B/stalecopy.py" judge "$SH" "$H1" "$HL" > /dev/null 2>&1; echo $?)" "3" "  (content alone, the probe: not stale)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import stalecopy
v, why = stalecopy.held(sys.argv[2], sys.argv[3], sys.argv[4], timeout=0.5, branch="hist"); print(v, why)' "$B" "$SH" "$H1" "$HL")" \
  "None judging it took longer than 0 s" "  past held()'s one deadline: no verdict"
git -C "$SH" commit -q --allow-empty -m "here only"; HX=$(git -C "$SH" rev-parse HEAD)
check "$(python3 "$B/stalecopy.py" settle "$SH" hist "$HL" > "$T/sc.out" 2>&1; echo $?)" "3" "an old tip with a commit origin never held: refused, even an empty one"
has "$T/sc.out" "origin never held commit(s) ${HX:0:7}" "  naming it"
check "$(git -C "$SH" rev-parse HEAD)" "$HX" "  the tree unmoved"
git -C "$SH" reset -q --hard "$H1"
check "$(python3 "$B/stalecopy.py" settle "$SH" hist "$HL" > "$T/sc.out" 2>&1; echo $?)" "0" "the old tip, clean: reset to origin"
has "$T/sc.out" "hist reset from ${H1:0:7} to ${HL:0:7}, origin's tip, a peer's curated rewrite of what it held (origin's branch held ${H2:0:7}, whose history holds ${H1:0:7}); the old tip is on the local backup branch hist-local-pre-reset" "  in one line"
check "$(git -C "$SH" rev-parse HEAD) $(git -C "$SH" rev-parse hist-local-pre-reset)" "$HL $H1" "  the tree at origin's tip, the old one on the backup"
git -C "$SH" checkout -q main
# a branch name made again on origin from main (a new seed), with no prune here between its two lives: the old life's
# reflog reads every commit as held, and origin's own change touches none of the copy's paths (the landing review)
sh_tree() {   # PARENT PATH CONTENT: a commit on PARENT with PATH set, through an index of its own; its sha
  GIT_INDEX_FILE="$T/sh2.idx" git -C "$SH" read-tree "$1"
  GIT_INDEX_FILE="$T/sh2.idx" git -C "$SH" update-index --add --cacheinfo "100644,$(printf "$3" | git -C "$SH" hash-object -w --stdin),$2"
  git -C "$SH" commit-tree "$(GIT_INDEX_FILE="$T/sh2.idx" git -C "$SH" write-tree)" -p "$1" -m "$2"; rm -f "$T/sh2.idx"; }
A1=$(sh_tree main g 'old life\n'); git -C "$SH" update-ref --create-reflog refs/remotes/origin/again "$A1"
N1=$(sh_tree main docs/handoff/2026-11-23-again.md '# a new seed\n'); git -C "$SH" update-ref refs/remotes/origin/again "$N1"
check "$(python3 "$B/stalecopy.py" judge "$SH" "$A1" "$N1" again > "$T/sc.out" 2>&1; echo $?)" "3" \
  "a copy of a branch's old life, origin's branch made again from main: refused"
has "$T/sc.out" "changes none of the paths this copy changed (g)" "  naming the paths"
A2=$(sh_tree "$A1" docs/handoff/2026-11-23-again.md '# the old seed\n'); git -C "$SH" update-ref refs/remotes/origin/again "$A2"
git -C "$SH" update-ref refs/remotes/origin/again "$N1"
check "$(python3 "$B/stalecopy.py" judge "$SH" "$A2" "$N1" again > /dev/null 2>&1; echo $?)" "3" "  a seed brief of the copy's own is no shared path"
# a line as long as a conflict marker is judged with a longer one (round 3; the fix round's round 3)
EQ=$(printf '=%.0s' $(seq 1 41))
check "$(sc "$(sc_commit copy f 100644 "$(printf 'T\nX\nZ')")" "$(sc_commit origin f 100644 "$(printf 'T\n%s\nX\nZ' "$EQ")")")" "3" "a marker-long line in a text: judged with a longer marker, not stale"
check "$(sc "$(sc_commit copy f 100644 "$(printf 'mine\n%s\na' "$EQ")")" "$(sc_commit origin f 100644 "$(printf 'theirs\nmine\n%s\na' "$EQ")")")" "0" "  the copy's line beside origin's, a marker-long line after both: stale"
RC=$(sc_commit copy w.txt 100644 w); git -C "$SR" update-ref refs/remotes/origin/racer "$RC"
git -C "$SR" checkout -q -b racer "$RC"
cat > "$T/race.py" <<'RACE'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import stalecopy
real = stalecopy.held
def held(where, tip, remote, *a, **kw):
    v = real(where, tip, remote, *a, **kw)
    subprocess.run(["git", "-C", where, "commit", "-q", "--allow-empty", "-m", "a live turn"], check=True)
    return v
stalecopy.held = held
code, text, backup = stalecopy.settle(sys.argv[2], "racer", sys.argv[3])
print(code, text)
RACE
RH=$(git -C "$SR" rev-parse HEAD); RO=$(sc_commit origin w.txt 100644 w); git -C "$SR" update-ref refs/remotes/origin/racer "$RO"
python3 "$T/race.py" "$B" "$SR" "$RO" > "$T/race.out" 2>&1
has "$T/race.out" "5 racer moved from ${RH:0:7}" "a commit made while it was judged: not reset under it"
check "$(git -C "$SR" log -1 --format=%s racer)" "a live turn" "  the live commit kept on the branch"
check "$(git -C "$SR" branch --list 'racer-local-pre-reset*')" "" "  and no backup left of a tip never reset away"
# held()'s one deadline is asked before every read of a path, not once per path (the landing's review, 2026-11-12)
cat > "$T/late.py" <<'LATE'
import sys, time
sys.path.insert(0, sys.argv[1])
import stalecopy
real = stalecopy._blob
def slow(*a, **kw):
    time.sleep(2)
    return real(*a, **kw)
stalecopy._blob = slow
t0 = time.monotonic()
v, why = stalecopy.held(sys.argv[2], sys.argv[3], sys.argv[4], timeout=3)
print(v, "late" if time.monotonic() - t0 > 5.5 else "in time")
LATE
python3 "$T/late.py" "$B" "$SR" "$(sc_commit copy f 100644 "$(printf 'mine\na')")" "$(sc_commit origin f 100644 "$(printf 'theirs\na')")" > "$T/late.out" 2>&1
check "$(cat "$T/late.out")" "None in time" "a slow path past held()'s deadline: no verdict, in time"
cat > "$T/late2.py" <<'LATE'
import sys, time
sys.path.insert(0, sys.argv[1])
import stalecopy
what = sys.argv[5]
if what == "git":   # every git call slow: history's reads ask the deadline each, not once per helper
    real = stalecopy._git
    def slow(*a, **kw):
        time.sleep(2)
        return real(*a, **kw)
    stalecopy._git = slow
    t0 = time.monotonic()
    v, why = stalecopy.held(sys.argv[2], sys.argv[3], sys.argv[4], timeout=5, branch="racer")
    print(v, "late" if time.monotonic() - t0 > 7.5 else "in time")
else:   # a verdict reached just inside the deadline stands: its message is built outside it
    def lacking(*a, **kw):
        time.sleep(2.6)
        return False
    stalecopy._path_held = lacking
    v, why = stalecopy.held(sys.argv[2], sys.argv[3], sys.argv[4], timeout=3)
    print(v, why.split(";")[0])
LATE
LC1=$(sc_commit copy f 100644 "$(printf 'mine\na')"); LO1=$(sc_commit origin f 100644 "$(printf 'theirs\na')")
python3 "$T/late2.py" "$B" "$SR" "$LC1" "$LO1" git > "$T/late.out" 2>&1
check "$(cat "$T/late.out")" "None in time" "every git call slow: no verdict, in time (history's reads ask the deadline too)"
python3 "$T/late2.py" "$B" "$SR" "$LC1" "$LO1" lacks > "$T/late.out" 2>&1
check "$(cat "$T/late.out")" "False origin lacks changes to path(s) f" "a verdict reached just inside the deadline: it stands, naming the path"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import stalecopy; print(stalecopy.shown("docs/a\nb.md"))' "$B")" 'docs/a\x0ab.md' \
  "a newline in a path is escaped: a refusal stays one line, the one cold_prompt reads"
# a line main itself added at the copy's spot is no curation's: judged by content (the probe), a line a curation never
# took in stays one origin lacks (the landing's review, 2026-11-12); with the branch named, history decides (below)
SM="$T/stalemain"; screpo "$SM"; printf 'a:\n  x: 1\n' > "$SM/c.yml"; git -C "$SM" add -A; git -C "$SM" commit -qm base
git -C "$SM" checkout -qb br; printf 'w\n' > "$SM/w.txt"; git -C "$SM" add -A; git -C "$SM" commit -qm S1; MS1=$(git -C "$SM" rev-parse HEAD)
git -C "$SM" update-ref refs/remotes/origin/br "$MS1"
printf 'a:\n  x: 1\n  enabled: true\n' > "$SM/c.yml"; git -C "$SM" commit -qam C2; MC2=$(git -C "$SM" rev-parse HEAD)
git -C "$SM" update-ref refs/remotes/origin/br "$MC2"
git -C "$SM" checkout -q main; printf 'a:\n  x: 1\nb:\n  y: 2\n  enabled: true\n' > "$SM/c.yml"; git -C "$SM" commit -qam M1
printf 'w\n' > "$SM/w.txt"; git -C "$SM" add -A; git -C "$SM" commit -qm "curated from S1"; MO=$(git -C "$SM" rev-parse HEAD)
git -C "$SM" reset -q --hard HEAD~1; git -C "$SM" update-ref refs/remotes/origin/br "$MO"; git -C "$SM" checkout -q br
check "$(python3 "$B/stalecopy.py" judge "$SM" "$MC2" "$MO" > "$T/sc.out" 2>&1; echo $?)" "3" \
  "a line beside main's own identical line, a curation from before it, by content: not stale"
has "$T/sc.out" "c.yml" "  naming the file"
# a main this host last saw before M1 (dispatch fetched only the branch): the fallback reads it and holds the line, so a
# caller passes the main it fetched, or --main= when that fetch failed, which holds no insertion (the landing's round 2)
MM1=$(git -C "$SM" rev-parse main); git -C "$SM" update-ref refs/heads/main "$MM1~1"
check "$(python3 "$B/stalecopy.py" judge "$SM" "$MC2" "$MO" > /dev/null 2>&1; echo $?)" "0" \
  "a stale main read by the fallback holds main's own line: why the caller names its main"
check "$(python3 "$B/stalecopy.py" judge "$SM" "$MC2" "$MO" --main= > /dev/null 2>&1; echo $?)" "3" \
  "  --main= (the caller's fetch failed): no insertion held, not stale"
git -C "$SM" update-ref refs/remotes/origin/main "$MM1"
check "$(python3 "$B/stalecopy.py" judge "$SM" "$MC2" "$MO" --main=refs/remotes/origin/main > /dev/null 2>&1; echo $?)" "3" \
  "  --main naming the fetched main: not stale"
git -C "$SM" update-ref refs/heads/main "$MM1"
# main's side of a file that does not read (a timeout) is no verdict, never "main added nothing" (fails open)
check "$(python3 - "$B" "$SM" "$MC2" "$MO" "$MM1" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import stalecopy
real = stalecopy._git
def git(where, *a, **k):
    if a[:2] == ("cat-file", "blob") and a[2] == sys.argv[5] + ":c.yml":
        return 124, b"", "no answer in 9 s"
    return real(where, *a, **k)
stalecopy._git = git
v, why = stalecopy.held(sys.argv[2], sys.argv[3], sys.argv[4], main="refs/heads/main")
print(v, "does not read" in why)
PY
)" "None True" "main's copy of a file that does not read: no verdict, never held"
# with the branch named, MC2 was origin's, so the curation that replaced it took it in: reset, the backup kept
check "$(python3 "$B/stalecopy.py" settle "$SM" br refs/remotes/origin/br --main=refs/remotes/origin/main > /dev/null 2>&1; echo $?)" "0" \
  "  that copy with its branch named: held by history, reset"
check "$(git -C "$SM" rev-parse HEAD) $(git -C "$SM" rev-parse br-local-pre-reset)" "$MO $MC2" "    the tree at origin's tip, the old one on the backup"
# the landing's gate: a fetch of main that fails is "no main", never the stale ref this host last saw (round 3)
git -C "$SM" update-ref refs/remotes/origin/main "$MM1~1"
check "$(python3 - "$B/autofinish-run" "$SM" <<'PY'
import sys, types, importlib.machinery
af = importlib.machinery.SourceFileLoader("af_fetchmain", sys.argv[1]).load_module()
t = types.SimpleNamespace(path=sys.argv[2], primary=sys.argv[2])
print(repr(af.fetch_main(t)), repr(af.fetch_main(t, fetch=False)))
PY
)" "'' 'refs/remotes/origin/main'" "a main fetch that fails (no origin here): no main, never the stale ref; a dry read keeps the ref"
git -C "$SM" update-ref -d refs/remotes/origin/main
git -C "$SM" checkout -q main
git -C "$SR" checkout -q main

echo "the launchd job (install.sh --schedule, the module's own)"
LC="$T/lc"; printf '#!/bin/sh\necho "$*" >> "%s"\n[ "$1" = print ] && exit 113\nexit 0\n' "$T/lc.calls" > "$LC"; chmod +x "$LC"
IN() { WHARF_RUNS_LAUNCH_DIR="$T/la" WHARF_RUNS_LAUNCHCTL="$LC" WHARF_RUNS_LOG_DIR="$T/rlogs" sh "$B/../install.sh" "$@"; }
mkdir -p "$T/cfg-ovl/regatta" "$T/cfg-bare"; : > "$T/cfg-ovl/regatta/overlay"
REGATTA_CONFIG="$T/cfg-ovl" WHARF_RUNS_OS=Darwin IN --schedule > "$T/in.out" 2>&1; check "$?" "1" "beside an overlay (its marker) on a Mac: refused, no second sweep"
check "$(ls "$T/la" 2>/dev/null | wc -l | tr -d ' ')" "0" "  …and no plist written"
# off a Mac the overlay's bootstrap.sh --schedule writes no job (launchd only), so the module's schedules it, under
# the overlay's label prefix: a later overlay job there replaces it rather than running beside it (node-lands)
mkdir -p "$T/cfg-ovl/wharf-runs"; echo "dev.x.claude" > "$T/cfg-ovl/wharf-runs/label-prefix"
REGATTA_CONFIG="$T/cfg-ovl" WHARF_RUNS_OS=Linux IN --schedule > "$T/in.out" 2>&1; check "$?" "0" "beside an overlay off a Mac: scheduled (nothing else schedules the sweep there)"
check "$(ls "$T/la")" "dev.x.claude.autofinish.plist" "  under the overlay's label prefix"
has "$T/lc.calls" "bootstrap gui/$(id -u) $T/la/dev.x.claude.autofinish.plist" "  loaded through the launchctl given"
REGATTA_CONFIG="$T/cfg-ovl" WHARF_RUNS_OS=Linux IN --remove > /dev/null 2>&1
check "$(ls "$T/la" 2>/dev/null | wc -l | tr -d ' ')" "0" "  --remove finds it by the same label"
# a prefix moved off a Mac: the old job is booted out and its file removed as the new one loads (the build review)
REGATTA_CONFIG="$T/cfg-ovl" WHARF_RUNS_OS=Linux IN --schedule > /dev/null 2>&1
echo "dev.x.claude" > "$T/cfg-ovl/wharf-runs/label-prefix-previous"; echo "dev.z.claude" > "$T/cfg-ovl/wharf-runs/label-prefix"
: > "$T/lc.calls"
REGATTA_CONFIG="$T/cfg-ovl" WHARF_RUNS_OS=Linux IN --schedule > /dev/null 2>&1
check "$(ls "$T/la")" "dev.z.claude.autofinish.plist" "a moved prefix: the new label's file alone"
has "$T/lc.calls" "bootout gui/$(id -u)/dev.x.claude.autofinish" "  …the old label's job booted out, never two sweeps"
REGATTA_CONFIG="$T/cfg-ovl" WHARF_RUNS_OS=Linux IN --remove > /dev/null 2>&1
rm -f "$T/cfg-ovl/wharf-runs/label-prefix-previous"; echo "dev.x.claude" > "$T/cfg-ovl/wharf-runs/label-prefix"
# a prefix set after a first --schedule with none: the default label's job goes as the prefixed one loads (landing review)
mkdir -p "$T/cfg-late/wharf-runs"; : > "$T/lc.calls"
REGATTA_CONFIG="$T/cfg-late" WHARF_RUNS_OS=Linux IN --schedule > /dev/null 2>&1
echo "dev.x.claude" > "$T/cfg-late/wharf-runs/label-prefix"
REGATTA_CONFIG="$T/cfg-late" WHARF_RUNS_OS=Linux IN --schedule > /dev/null 2>&1
check "$(ls "$T/la")" "dev.x.claude.autofinish.plist" "a prefix set later: the prefixed label's file alone"
has "$T/lc.calls" "bootout gui/$(id -u)/dev.regatta.autofinish" "  …the default label's job booted out, never two sweeps"
REGATTA_CONFIG="$T/cfg-late" WHARF_RUNS_OS=Linux IN --remove > /dev/null 2>&1
check "$(ls "$T/la" 2>/dev/null | wc -l | tr -d ' ')" "0" "  --remove leaves no job of either label"
# a Mac beside an overlay that has a prefix: its own label, never the overlay's live sweep (review, node-lands)
: > "$T/lc.calls"
REGATTA_CONFIG="$T/cfg-ovl" WHARF_RUNS_OS=Darwin IN --remove > /dev/null 2>&1
has "$T/lc.calls" "bootout gui/$(id -u)/dev.regatta.autofinish" "on a Mac the prefix is not read: --remove boots out the module's own label"
hasnt "$T/lc.calls" "dev.x.claude" "  …never the overlay's <prefix>.autofinish"
# off a Mac with no launchctl named, the job goes through the module's systemd shim (dispatch's, dispatch-queue's):
# a user timer every 600 s; and the prefix is read with no overlay too (dispatch reads it so), a CR and blanks dropped
SC="$T/systemctl"; printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$T/sc.calls" > "$SC"; chmod +x "$SC"
mkdir -p "$T/cfg-np/wharf-runs"; printf '\n  dev.y.claude\r\n' > "$T/cfg-np/wharf-runs/label-prefix"
( unset WHARF_RUNS_LAUNCHCTL; REGATTA_CONFIG="$T/cfg-np" WHARF_RUNS_OS=Linux WHARF_RUNS_LAUNCH_DIR="$T/la-sd" \
  WHARF_RUNS_LOG_DIR="$T/rlogs" SYSTEMD_LAUNCHCTL_SYSTEMCTL="$SC" SYSTEMD_LAUNCHCTL_UNITS="$T/units" \
  sh "$B/../install.sh" --schedule ) > "$T/in.out" 2>&1
check "$?" "0" "off a Mac with no launchctl named: scheduled"
check "$(ls "$T/la-sd")" "dev.y.claude.autofinish.plist" "  under the prefix with no overlay marker, its blank line and CR dropped"
has "$T/units/dev.y.claude.autofinish.timer" "OnUnitActiveSec=600" "  through bin/systemd-launchctl: a user timer every 10 min"
# the unit keeps normal priority: a landing the sweep starts on the direct road descends from it (the build review)
hasnt "$T/units/dev.y.claude.autofinish.service" "Nice=" "  …at normal CPU priority: no Nice, which its landings would inherit"
hasnt "$T/units/dev.y.claude.autofinish.service" "CPUWeight=" "  …no CPUWeight on the cgroup its landings stay in"
hasnt "$T/units/dev.y.claude.autofinish.service" "IOSchedulingClass=" "  …no lowered I/O class"
# its heavy children run low instead: the sweep's own process keeps nice 0, which a landing it starts inherits
cat > "$T/lowprio.py" <<'LP'
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish", sys.argv[1]).load_module()
before = os.nice(0)
outside = m.low_prio()   # autofinish-run and the other callers of git() keep their plain commands
m.SWEEPING = True
p = m.low_prio()
linux = sys.platform.startswith("linux")
low = (not p) if not linux else (any(w.endswith("ionice") for w in p) or before >= 15 or any(w.endswith("nice") for w in p))
print(os.nice(0) == before, low, not hasattr(m, "_low_priority"), outside == [])
LP
check "$(python3 "$T/lowprio.py" "$B/autofinish" 2>&1)" "True True True True" \
  "the sweep lowers its git reads and pr restack by a nice/ionice prefix on Linux, never its own process (the build review: a direct-road landing would inherit it), and only during a sweep (autofinish-run's git() keeps plain commands)"
has "$T/sc.calls" "enable --now dev.y.claude.autofinish.timer" "  …enabled through the systemctl it was given"
( REGATTA_CONFIG="$T/cfg-bare" WHARF_RUNS_OS=Linux IN --schedule ) > /dev/null 2>&1
check "$([ -f "$T/la/dev.regatta.autofinish.plist" ] && echo there)" "there" "off a Mac with no prefix: the module's own label"
REGATTA_CONFIG="$T/cfg-bare" WHARF_RUNS_OS=Linux IN --remove > /dev/null 2>&1
: > "$T/lc.calls"   # the Darwin road's calls alone: the Linux case above wrote the same label's lines (the build review)
REGATTA_CONFIG="$T/cfg-bare" WHARF_RUNS_OS=Darwin IN --schedule > "$T/in.out" 2>&1; check "$?" "0" "no overlay: scheduled"
IP="$T/la/dev.regatta.autofinish.plist"
if command -v plutil >/dev/null; then
  check "$(plutil -extract StartInterval raw -o - "$IP")" "600" "  every 10 min"
  check "$(plutil -extract RunAtLoad raw -o - "$IP")" "true" "  and at load"
  check "$(python3 -c 'import plistlib,sys;d=plistlib.load(open(sys.argv[1],"rb"));print("Nice" in d,"LowPriorityIO" in d)' "$IP")" "False False" "  no Nice, no LowPriorityIO: a landing it starts would inherit them"
  MAINCO="$(cd "$(git -C "$B" rev-parse --path-format=absolute --git-common-dir)/.." && pwd -P)"
  check "$(for k in 0 1 2; do plutil -extract ProgramArguments.$k raw -o - "$IP"; done | tr '\n' ' ')" \
    "/usr/bin/python3 $MAINCO/modules/wharf-runs/bin/autofinish --sweep " "  the main checkout's autofinish --sweep, never a worktree's"
  check "$(plutil -extract EnvironmentVariables.REGATTA_CONFIG raw -o - "$IP")" "$T/cfg-bare" "  the config dir it was installed with travels"
fi
has "$T/lc.calls" "bootstrap gui/$(id -u) $IP" "  loaded through the launchctl given"
REGATTA_CONFIG="$T/cfg-bare" WHARF_RUNS_OS=Darwin IN --remove > /dev/null 2>&1; check "$([ -f "$IP" ] && echo there || echo gone)" "gone" "--remove deletes the plist"
has "$T/lc.calls" "bootout gui/$(id -u)/dev.regatta.autofinish" "  …after unloading it"

echo "the probe's launchd job (install.sh --schedule-probe: the per-login canary, orca-launcher S6)"
: > "$T/lc.calls"; rm -f "$T/la"/*.plist
PP="$T/la/dev.regatta.canary-probe.plist"
IN --schedule-probe --dry-run > "$T/in.out" 2>&1; check "$?" "0" "--dry-run"
has "$T/in.out" "would write $PP and load it:" "  says what it would write"
check "$([ -f "$PP" ] && echo there || echo none)" "none" "  and writes nothing"
check "$(cat "$T/lc.calls" | wc -l | tr -d ' ')" "0" "  and loads nothing"
REGATTA_CONFIG="$T/cfg-ovl" IN --schedule-probe > "$T/in.out" 2>&1; check "$?" "0" "beside an overlay: scheduled (the overlay has no shim for it, so no second job)"
if command -v plutil >/dev/null; then
  check "$(plutil -extract StartCalendarInterval.Hour raw -o - "$PP"):$(plutil -extract StartCalendarInterval.Minute raw -o - "$PP")" "4:30" "  daily at 04:30"
  check "$(for k in 0 1; do plutil -extract ProgramArguments.$k raw -o - "$PP"; done | tr '\n' ' ')" \
    "/usr/bin/python3 $MAINCO/modules/wharf-runs/bin/canary-probe " "  the main checkout's canary-probe, never a worktree's"
  check "$(plutil -extract EnvironmentVariables.REGATTA_CONFIG raw -o - "$PP")" "$T/cfg-ovl" "  the config dir it was installed with travels"
fi
has "$T/lc.calls" "bootstrap gui/$(id -u) $PP" "  loaded through the launchctl given"
WHARF_RUNS_PROBE_TIME=25:99 IN --schedule-probe > "$T/in.out" 2>&1; check "$?" "2" "a time that is not HH:MM: refused"
IN --schedule-probe --now > "$T/in.out" 2>&1; check "$?" "2" "an unknown flag: refused"
WHARF_RUNS_PROBE_TIME=05:15 WHARF_RUNS_PROBE_LABEL=dev.regatta.canary-probe-x IN --schedule-probe > "$T/in.out" 2>&1
has "$T/in.out" "scheduled dev.regatta.canary-probe-x (canary-probe daily at 05:15)" "  the label and the time are settable"
rm -f "$T/la/dev.regatta.canary-probe-x.plist"
WHARF_RUNS_OS=Darwin IN --check > "$T/in.out" 2>&1
has "$T/in.out" "probe:       plist written but not loaded ($PP)" "--check reads the probe job on a Mac (the stand-in launchctl knows no loaded job)"
: > "$T/lc.calls"; WHARF_RUNS_OS=Linux IN --check > "$T/in.out" 2>&1
hasnt "$T/in.out" "probe:" "  off a Mac no probe line: the job is a launchd one"
hasnt "$T/lc.calls" "canary-probe" "  …and no scheduler call asks for it (the queue's stand-in refuses any label but the sweep's)"
mkdir -p "$T/canary-rm"; PR="$T/canary-rm/probe@"; : > "${PR}spare.beat"; : > "${PR}spare.start"; : > "$T/canary-rm/orca.beat"; : > "$T/canary-rm/probe.beat"
CLOCK_CANARY_DIR="$T/canary-rm" IN --remove-probe > "$T/in.out" 2>&1; check "$?" "0" "--remove-probe"
check "$([ -f "$PP" ] && echo there || echo gone)" "gone" "  deletes the plist"
has "$T/lc.calls" "bootout gui/$(id -u)/dev.regatta.canary-probe" "  after unloading it"
check "$(ls "$T/canary-rm")" "orca.beat" "  and the probe beats and starts, never the hourly canary's"

echo "install.sh --check: what a /finish here needs (node-lands: the Linux node had neither)"
mkdir -p "$T/lh-a/.claude/skills/finish" "$T/lh-b/.claude"; : > "$T/lh-a/.claude/skills/finish/SKILL.md"
CK() { HOME="$1" REGATTA_CONFIG="$T/cfg-bare" HELLOWORLD_WORDLIST="$2" IN --check 2>&1; }
CK "$T/lh-b" "$T/no-words.txt" > "$T/ck.out"
has "$T/ck.out" "word list:   MISSING ($T/no-words.txt) — the publish gate refuses here" "a missing word list is named, with what it stops"
has "$T/ck.out" "finish:      MISSING in $T/lh-b/.claude — a landing on that login reads 'Unknown command: /finish'" "a login dir without the finish skill is named"
echo "word" > "$T/words.txt"
CK "$T/lh-a" "$T/words.txt" > "$T/ck.out"
has "$T/ck.out" "word list:   $T/words.txt" "a word list that is there is named"
has "$T/ck.out" "finish:      in $T/lh-a/.claude" "  and a login dir that has the skill"
: > "$T/empty-words.txt"
CK "$T/lh-a" "$T/empty-words.txt" > "$T/ck.out"
has "$T/ck.out" "word list:   REFUSED (" "an empty list is what the gate refuses, not a list that is there"
mkdir -p "$T/lh-c/.claude/plugins"; echo '{"plugins": {"wharf@regatta": [{"scope": "user"}]}}' > "$T/lh-c/.claude/plugins/installed_plugins.json"
CK "$T/lh-c" "$T/words.txt" > "$T/ck.out"
has "$T/ck.out" "finish:      in $T/lh-c/.claude" "a login with wharf installed as a plugin has /finish"

echo "autofinish landing <wt> [--json] (gate-asks S1): lands by <road>, held, waits, nobody, with the deciding keys"
H=$HOME
export PLANS_DIR="$T/plans-landing"; mkdir -p "$PLANS_DIR/ship-s1" "$H/Library/LaunchAgents"
LV() { python3 "$B/autofinish" landing "$@"; }
LVJ() {
  python3 "$B/autofinish" landing "$1" --json | python3 -c 'import json, sys
d = json.load(sys.stdin)
print("%s|%s|%s|%s" % (d.get("verdict"), d.get("road"), ",".join(d.get("keys") or []), d.get("why")))'
}
# non-claude/* checkout is refused
LV "$T/projects/$M" > "$T/lv.err" 2>&1; check "$?" "1" "autofinish landing on main checkout: refused (exit 1)"
has "$T/lv.err" "not a claude/* worktree" "  saying not a claude/* worktree"

# disarmed Mac vs armed Mac in mode yolo and mode dnd (from plan.json)
$AF disarm > /dev/null
printf '{"id": "ship-s1", "mode": "yolo", "tasks": {"c": {"branch": "%s"}}}\n' "$(br m-code)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(LV "$(wtp $M m-code)")" "waits: autofinish is disarmed on this Mac (bin/autofinish arm) [keys: plan.json:mode, autofinish:armed]" \
  "disarmed Mac in mode yolo → waits, naming plan.json:mode and autofinish:armed"
$AF arm --by tester > /dev/null
check "$(LV "$(wtp $M m-code)")" "lands by yolo [keys: plan.json:mode, autofinish:armed]" \
  "mode yolo, armed → lands by yolo"
check "$(LVJ "$(wtp $M m-code)")" "lands|yolo|plan.json:mode,autofinish:armed|None" \
  "  --json carries verdict, road, keys and why"

printf '{"id": "ship-s1", "mode": "dnd", "tasks": {"c": {"branch": "%s"}, "p": {"branch": "%s"}, "g": {"branch": "%s"}, "l": {"branch": "%s"}}}\n' \
  "$(br m-code)" "$(br hs-pub)" "$(br hs-gate)" "$(br m-live-code)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(LV "$(wtp $M m-code)")" "lands by dnd [keys: plan.json:mode, autofinish:armed]" \
  "mode dnd on plain code → lands by dnd"
check "$(LV "$(wtp $M hs-pub)")" "held: a public publish (pub.md goes to the public twin) [keys: plan.json:mode, .helloworld/allowlist.txt]" \
  "mode dnd on a public file → held, naming .helloworld/allowlist.txt"
check "$(LV "$(wtp $M hs-gate)")" "lands by dnd [keys: plan.json:mode, autofinish:armed]" \
  "a gated path (autofinish_exclude) in dnd → lands (the owner, 2026-12-05: no gated-path hold)"
printf '{"id": "ship-s1", "mode": "yolo", "tasks": {"g": {"branch": "%s"}}}\n' "$(br hs-gate)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(LV "$(wtp $M hs-gate)")" "lands by yolo [keys: plan.json:mode, autofinish:armed]" \
  "  …and in yolo too → lands"
printf '{"id": "ship-s1", "mode": "dnd", "tasks": {"l": {"branch": "%s"}}}\n' "$(br m-live-code)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(LV "$(wtp $M m-live-code)")" "lands by L [keys: plan.json:mode, git:Deployed]" \
  "deployed dnd branch with no taken doc → lands by L"
# the landing review's round 2: rule L's start judges the mode's slice, so a deployed dnd branch's new allowlist line holds
mk $M m-live-pub new2.md "new public words" "Deployed: the pack to Drive"
printf 'new2.md\n' >> "$(wtp $M m-live-pub)/.helloworld/allowlist.txt"
git -C "$(wtp $M m-live-pub)" commit -qam "list it" -m "Deployed: the pack to Drive" && git -C "$(wtp $M m-live-pub)" push -q
printf '{"id": "ship-s1", "mode": "dnd", "tasks": {"l": {"branch": "%s"}}}\n' "$(br m-live-pub)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(LV "$(wtp $M m-live-pub)")" "held: a public publish (new2.md goes to the public twin) [keys: plan.json:mode, git:Deployed, .helloworld/allowlist.txt]" \
  "  a deployed dnd branch that lists a new file → held, as rule L's start holds it (D1-B)"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("autofinish", sys.argv[1]).load_module(); print(m.allowlist_added(sys.argv[2], "HEAD", "0" * 40))' "$B/autofinish" "$(wtp $M m-live-pub)" 2>&1)" \
  "(None, '.helloworld/allowlist.txt did not read')" "  an allowlist that does not read is a hold, never an empty list (round 2)"
# the issue loop's S6: a deployed fix branch starts as rule L --by sweep, which landing() judges as a hand-over
mk $M bl-bug-9-live bin/f.py "$(seq 1 460)" "Deployed: the pack to Drive"
printf '{"id": "ship-s1", "mode": "dnd", "tasks": {"l": {"branch": "%s"}}}\n' "$(br bl-bug-9-live)" > "$PLANS_DIR/ship-s1/plan.json"
case "$(LV "$(wtp $M bl-bug-9-live)")" in "held: a fix over the size cap"*) r=1;; *) r=0;; esac
check "$r" "1" "  a deployed fix branch over the size cap → held, as its rule L start holds it"

# mode ask → nobody
printf '{"id": "ship-s1", "mode": "ask", "tasks": {"c": {"branch": "%s"}}}\n' "$(br m-code)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(LV "$(wtp $M m-code)")" "nobody: mode ask — nothing lands by itself (ship ship-s1) [keys: plan.json:mode]" \
  "mode ask → nobody, naming plan.json:mode"
printf '{torn\n' > "$T/torn-repos.json"
check "$(AUTOFINISH_REPOS="$T/torn-repos.json" LV "$(wtp $M m-code)")" \
  "nobody: mode ask — nothing lands by itself (ship ship-s1) [keys: plan.json:mode]" \
  "  explicit mode ask with torn repos.json still returns nobody, not waits"
rm -f "$T/torn-repos.json" "$PLANS_DIR/ship-s1/plan.json"

# mode default without and with the landings switch (task-shape D1-C, R5: absent reads off)
check "$(LV "$(wtp $M m-none)")" \
  "nobody: mode default with the landings switch off, and autofinish is records (bin/z.py) [keys: autofinish:landings, .claude/workflow.json:autofinish, mode:default]" \
  "mode default without landings switch on code in a records repo → nobody"
check "$(DISPATCH_REPO="$T/projects/demo" DISPATCH_SHIP=ship-s1 DISPATCH_TASK=other DISPATCH_MODE=yolo LV "$(wtp $M m-none)")" \
  "nobody: mode default with the landings switch off, and autofinish is records (bin/z.py) [keys: autofinish:landings, .claude/workflow.json:autofinish, mode:default]" \
  "  caller DISPATCH_* for another repo/task never leaks onto <wt>"
check "$(LV "$(wtp $M m-ask)")" \
  "lands by A [keys: autofinish:armed, .claude/workflow.json:records, mode:default]" \
  "mode default without landings switch on pure records, armed → lands by A"
$AF disarm > /dev/null
$AF arm --landings --by tester > /dev/null
check "$(LV "$(wtp $M m-none)")" "lands by handed [keys: autofinish:landings, mode:default]" \
  "mode default with landings switch on → lands by handed (even with sweep disarmed)"
mkdir -p "$(gd $M m-none)/claude"
echo '{"by": "sam", "ts": 1}' > "$(gd $M m-none)/claude/autofinish"
check "$(LV "$(wtp $M m-none)")" "lands by handed [keys: autofinish:landings, mode:default]" \
  "  override marker on default branch with landings on → lands by handed, not disarmed"
rm -f "$(gd $M m-none)/claude/autofinish"
printf '{"branch": "%s", "repo": "%s", "task_mode": "default", "started": 100}\n' "$(br m-none)" "$T/projects/$M" > "$RUNS/s1-unhanded.json"
check "$(LV "$(wtp $M m-none)")" \
  "nobody: mode default with this build started with the landings switch off, and autofinish is records (bin/z.py) [keys: autofinish:landings, .claude/workflow.json:autofinish, dispatch:mode]" \
  "  active handed=0 build keeps handed off even if --landings was armed mid-run"
rm -f "$RUNS/s1-unhanded.json"
check "$(LV "$(wtp $M hs-gate)")" "lands by handed [keys: autofinish:landings, mode:default]" \
  "  D1-C: handed lands autofinish_exclude too"
check "$(LV "$(wtp $M m-bin)")" "held: a binary (docs/blob.bin): no landing carries one unread [keys: autofinish:landings, mode:default, autofinish:handed_held]" \
  "  …never a binary: held under handed"
$AF disarm --landings > /dev/null
$AF arm --by tester > /dev/null

# deployed gated dnd branch → lands by L at once (the owner, 2026-12-05)
GPRE=$(git -C "$(wtp $M hs-gate)" rev-parse HEAD)
git -C "$(wtp $M hs-gate)" commit -q --allow-empty -m "Deployed: shop"
printf '{"id": "ship-s1", "mode": "dnd", "tasks": {"g": {"branch": "%s"}}}\n' "$(br hs-gate)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(LV "$(wtp $M hs-gate)")" "lands by L [keys: plan.json:mode, git:Deployed]" \
  "deployed dnd branch touching autofinish_exclude → lands by L"
git -C "$(wtp $M hs-gate)" reset -q --hard "$GPRE"

# a tight week lands (the owner, 2026-11-17: no budget guard on autofinish); an exhausted account pool → waits
printf '{"id": "ship-s1", "mode": "yolo", "tasks": {"c": {"branch": "%s"}}}\n' "$(br m-code)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(CLAUDE_TIER_CLAUDE_JSON="$T/tier-tight.json" LV "$(wtp $M m-code)")" \
  "lands by yolo [keys: plan.json:mode, autofinish:armed]" "tight week → lands, no account:week wait"
mkdir -p "$T/acct-s1/skills/finish"; : > "$T/acct-s1/skills/finish/SKILL.md"   # /finish linked: the pool is exhausted, not skill-less
python3 - "$T/noacct-s1.json" "$T/acct-s1" "$NOW" <<'PY'
import json, sys
f, home, now = sys.argv[1], sys.argv[2], float(sys.argv[3])
json.dump({"accounts": [{"label": "acct-s1", "home": home, "primary": True, "rules": {"window_max": 50}}]}, open(f, "w"))
json.dump({"at": now, "limits": {"five_hour": 90, "seven_day": 10, "five_hour_resets": now + 3600,
                                 "seven_day_resets": now + 3 * 86400, "locked": []}}, open(home + "/usage-probe.json", "w"))
# signed in (lighthouse's login guard: account never picks a home with no login)
json.dump({"oauthAccount": {"accountUuid": "u-acct-s1"}}, open(home + "/.claude.json", "w"))
json.dump({"claudeAiOauth": {"accessToken": "t"}}, open(home + "/.credentials.json", "w"))
PY
out=$(ACCOUNTS_FILE="$T/noacct-s1.json" ACCOUNT_NOW="$NOW" ACCOUNT_CLAUDE=false LV "$(wtp $M m-code)")
case "$out" in
  "waits: no account may run it (acct-s1: 5h 90%"*"[keys: plan.json:mode, account:pool]") echo "  ok   exhausted pool → waits, naming account:pool";;
  *) echo "  FAIL exhausted pool landing: $out"; fails=$((fails+1));;
esac

# torn registry → waits only when mode or workflow config needs repos.json
printf '{torn\n' > "$T/torn-repos.json"
check "$(AUTOFINISH_REPOS="$T/torn-repos.json" LV "$(wtp $M m-code)")" \
  "lands by yolo [keys: plan.json:mode, autofinish:armed]" \
  "explicit plan.json mode + workflow.json ignores torn repos.json → lands by yolo"
check "$(AUTOFINISH_REPOS="$T/torn-repos.json" LV "$(wtp $M m-none)")" \
  "waits: the registry is unreadable (repos.json) [keys: wharf/repos.json]" \
  "torn registry when mode falls back to repos.json → waits, naming wharf/repos.json"
rm -f "$T/torn-repos.json"

# open D-item on the branch → waits (F5: even when disarmed or in mode ask), unified AUTOFINISH_MEMO/AUTOFINISH_KEEL
$AF disarm > /dev/null
printf '{"id": "ship-s1", "mode": "ask", "tasks": {"o": {"branch": "%s"}}}\n' "$(br m-open)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(LV "$(wtp $M m-open)")" "waits: open D-items (docs/stands-m.md D1) [keys: keel:D-items]" \
  "open D-item on branch → waits: open D-items (F5: before mode ask or disarmed)"
printf '#!/bin/sh\nprintf '\''{"items": []}\\n'\''\n' > "$T/keel-empty"; chmod +x "$T/keel-empty"
check "$( (unset AUTOFINISH_KEEL; AUTOFINISH_MEMO="$T/keel-empty" LV "$(wtp $M m-open)") )" \
  "nobody: mode ask — nothing lands by itself (ship ship-s1) [keys: plan.json:mode]" \
  "  AUTOFINISH_MEMO alone overrides _open_d_items keel lookup"
printf '#!/bin/sh\nprintf '\''{"items": [], "blanks": 8}\\n'\''\n' > "$T/keel-blank"; chmod +x "$T/keel-blank"
check "$( (unset AUTOFINISH_KEEL; AUTOFINISH_MEMO="$T/keel-blank" LV "$(wtp $M m-open)") )" \
  "waits: open D-items (docs/stands-m.md (a scaffold blank)) [keys: keel:D-items]" \
  "  an unfilled scaffold (keel parse: no item, 8 blanks) is open, so no mode lands it"
mk $M m-todo TODO.md 'a <fill: x> named in prose' nopush
check "$( (unset AUTOFINISH_KEEL; AUTOFINISH_MEMO="$T/keel-blank" LV "$(wtp $M m-todo)") | grep -c 'scaffold blank')" 0 \
  "  a blank outside docs/ (TODO.md naming the token) holds nothing: keel choice writes under docs/"
$AF arm --by tester > /dev/null
printf '{"id": "ship-s1", "mode": "yolo", "tasks": {"c": {"branch": "%s"}}}\n' "$(br m-code)" > "$PLANS_DIR/ship-s1/plan.json"

# queued next step (fleet, peer running, and node-local), scheduled plist, and .next marker → waits
cat > "$T/dq-s1" <<EOF
#!/bin/sh
printf '{"entries": [{"qid": "fleet:m--c", "repo": "%s", "branch": "%s", "state": "queued"}]}\n' "$T/projects/$M" "$(br m-code)"
EOF
chmod +x "$T/dq-s1"
check "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-s1" LV "$(wtp $M m-code)")" \
  "waits: a next step is queued on this branch, or the queue does not read (dispatch --queue) [keys: wharf-runs/queue-repo]" \
  "queued next step → waits, naming wharf-runs/queue-repo"
cat > "$T/dq-relay" <<EOF
#!/bin/sh
printf '{"entries": [{"qid": "fleet:m--c", "repo": "%s", "branch": "%s", "state": "relayed", "ran_on": "peerbox", "session": ""}]}\n' "$T/projects/$M" "$(br m-code)"
EOF
chmod +x "$T/dq-relay"
printf '#!/bin/sh\nprintf '\''{"entries": []}\\n'\''\n' > "$T/dq-none"; chmod +x "$T/dq-none"
check "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-relay" LV "$(wtp $M m-code)")" "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-none" LV "$(wtp $M m-code)")" \
  "  an entry kept relayed for its skipper's answer (ask-resume-road S1): no wait, with no state file (autofinish's own loop)"
cat > "$T/dq-run" <<EOF
#!/bin/sh
printf '{"entries": [{"qid": "fleet:m--c", "repo": "%s", "branch": "%s", "state": "running", "running_on": "peerbox", "session": "peer-s1"}]}\n' "$T/projects/$M" "$(br m-code)"
EOF
chmod +x "$T/dq-run"
check "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-run" LV "$(wtp $M m-code)")" \
  "waits: a next step is queued on this branch, or the queue does not read (dispatch --queue) [keys: wharf-runs/queue-repo]" \
  "  entry running on peer host → waits"
mkdir -p "$H/Library/Caches/run-seed/queue-local/vault"
printf '{"id": "q1", "repo": "%s", "branch": "%s", "state": "queued"}\n' "$T/projects/$M" "$(br m-code)" \
  > "$H/Library/Caches/run-seed/queue-local/vault/$M--m-code.json"
check "$( (unset AUTOFINISH_DISPATCH_QUEUE; LV "$(wtp $M m-code)") )" \
  "waits: a next step is queued on this branch, or the queue does not read (dispatch --queue) [keys: wharf-runs/queue-repo]" \
  "  node-local queue entry without wharf-runs/queue-repo → waits"
rm_own "$H/Library/Caches/run-seed/queue-local"

SPL="$H/Library/LaunchAgents/org.example.claude.dispatch.$M.m-code.209901010101.plist"
: > "$SPL"
check "$(LV "$(wtp $M m-code)")" \
  "waits: a next step is scheduled on this branch ($(basename "$SPL")) [keys: wharf-runs/label-prefix]" \
  "scheduled launchd plist → waits, naming wharf-runs/label-prefix"
rm -f "$SPL"
SPL="$H/.local/state/wharf-runs/jobs/org.example.claude.dispatch.$M.m-code.209901010101.plist"   # the run jobs' folder (quiet-dispatch)
mkdir -p "$(dirname "$SPL")"; : > "$SPL"
check "$(LV "$(wtp $M m-code)")" \
  "waits: a next step is scheduled on this branch ($(basename "$SPL")) [keys: wharf-runs/label-prefix]" \
  "  …one in the run jobs' folder, where dispatch writes it now, too"
rm -f "$SPL"

printf '{"branch": "%s", "session": "sess-s1", "repo": "%s", "started": 1}\n' "$(br m-code)" "$T/projects/$M" > "$RUNS/s1-next.json"
: > "$RUNS/s1-next.json.next"
check "$(LV "$(wtp $M m-code)" --session sess-s1)" \
  "waits: a next step is scheduled on this branch (dispatch --next) [keys: dispatch:--next]" \
  ".next marker file → waits, naming dispatch:--next"
check "$(CLAUDE_CODE_SESSION_ID=other-caller LV "$(wtp $M m-code)")" \
  "waits: a next step is scheduled on this branch (dispatch --next) [keys: dispatch:--next]" \
  "  .next marker still holds when invoked from another Claude session without --session"
rm -f "$RUNS/s1-next.json" "$RUNS/s1-next.json.next"

# origin/<base> read from primary checkout repo, never <wt>/.claude/workflow.json
MPRE=$(git -C "$(wtp $M m-code)" rev-parse HEAD)
echo '{"checkpoint": true, "main": "missing-base"}' > "$(wtp $M m-code)/.claude/workflow.json"
git -C "$(wtp $M m-code)" commit -qam "wf"
check "$(LV "$(wtp $M m-code)")" "lands by yolo [keys: plan.json:mode, autofinish:armed]" \
  "<wt>/.claude/workflow.json main override is ignored (R8)"
git -C "$(wtp $M m-code)" reset -q --hard "$MPRE"
cp "$T/projects/$M/.claude/workflow.json" "$T/wf-m.bak"
echo '{"checkpoint": true, "main": "missing-base"}' > "$T/projects/$M/.claude/workflow.json"
check "$(LV "$(wtp $M m-code)")" "waits: origin/missing-base unreadable here [keys: .claude/workflow.json:main]" \
  "origin/<base> unreadable from primary checkout → waits, naming .claude/workflow.json:main"
mv "$T/wf-m.bak" "$T/projects/$M/.claude/workflow.json"

# review round 3 regressions: distinct repos sharing basename, fail-closed env, queue-mode=writes,
# running launchd plist, autofinish_running + finish queue holds + here_host, deployed+taken tight week, real keel Rule D
for grp in shop acme; do
  git init -q --bare "$T/origin-$grp-app.git"
  mkdir -p "$T/projects/$grp/app/.claude"
  git -C "$T/projects/$grp/app" init -q -b main
  printf '{"checkpoint": true, "autofinish": "records", "records": ["docs/"]}\n' > "$T/projects/$grp/app/.claude/workflow.json"
  printf '# app\n\n## Session contract\n\n- check: true\n' > "$T/projects/$grp/app/AGENTS.md"
  printf '.claude/worktrees/\n' > "$T/projects/$grp/app/.gitignore"
  git -C "$T/projects/$grp/app" add -A
  GIT_AUTHOR_DATE="2026-09-30T09:00:00Z" GIT_COMMITTER_DATE="2026-09-30T09:00:00Z" git -C "$T/projects/$grp/app" commit -qm init
  git -C "$T/projects/$grp/app" remote add origin "https://github.com/owner/$grp-app.git"
  git -c "url.$T/origin-.insteadOf=https://github.com/owner/" -C "$T/projects/$grp/app" push -q origin main
  gwt=$(wtp "$grp/app" feat)
  git -C "$T/projects/$grp/app" worktree add -q "$gwt" -b "$(br feat)" main
  mkdir -p "$gwt/bin"
  echo "x = 1" > "$gwt/bin/x.py"
  git -C "$gwt" add -A
  git -C "$gwt" commit -qm "code"
  git -c "url.$T/origin-.insteadOf=https://github.com/owner/" -C "$gwt" push -q -u origin "$(br feat)"
done
SHOP_WT=$(wtp shop/app feat)
rm -f "$PLANS_DIR/ship-s1/plan.json"
printf '{"branch": "%s", "repo": "%s", "task_mode": "default", "handed": false, "started": 200}\n' "$(br feat)" "$T/projects/acme/app" > "$RUNS/acme-feat.json"
: > "$RUNS/acme-feat.json.next"
printf '{"branch": "%s", "repo": "", "started": 201}\n' "$(br feat)" > "$RUNS/empty-repo.json"
: > "$RUNS/empty-repo.json.next"
check "$(LV "$SHOP_WT")" \
  "nobody: mode default with the landings switch off, and autofinish is records (bin/x.py) [keys: autofinish:landings, .claude/workflow.json:autofinish, mode:default]" \
  "distinct repos sharing basename (shop/app vs acme/app) and empty repo do not collide on .next"
rm -f "$RUNS/acme-feat.json.next" "$RUNS/empty-repo.json" "$RUNS/empty-repo.json.next"
$AF arm --landings --by tester > /dev/null
check "$(LV "$SHOP_WT")" "lands by handed [keys: autofinish:landings, mode:default]" \
  "  unhanded live build on acme/app does not block handed on shop/app"
$AF disarm --landings > /dev/null
rm -f "$RUNS/acme-feat.json"
printf '{"branch": "%s", "repo": "%s", "task_mode": "default", "handed": 1, "started": 210}\n' "$(br feat)" "$T/projects/shop/app" > "$RUNS/shop-handed.json"
has_live=$(LV "$SHOP_WT")
case "$has_live" in *"landings switch off here (its live build is handed over: on a shared fleet queue its landing is queued for a host whose switch is on)"*) has_live=said;; esac
check "$has_live" "said" "a live build handed over on a disarmed host: the verdict says its landing is queued for an armed one (logbook #3427)"
rm -f "$RUNS/shop-handed.json"

mkdir -p "$PLANS_DIR/ship-leak"
printf '{"id": "ship-leak", "repo": "other", "mode": "yolo", "tasks": {}}\n' > "$PLANS_DIR/ship-leak/plan.json"
check "$(DISPATCH_SHIP=ship-leak CLAUDE_CODE_SESSION_ID=skipper-no-rec LV "$SHOP_WT")" \
  "nobody: mode default with the landings switch off, and autofinish is records (bin/x.py) [keys: autofinish:landings, .claude/workflow.json:autofinish, mode:default]" \
  "unowned DISPATCH_SHIP + session without run record does not leak onto <wt>"
check "$(DISPATCH_MODE=yolo LV "$SHOP_WT")" \
  "nobody: mode default with the landings switch off, and autofinish is records (bin/x.py) [keys: autofinish:landings, .claude/workflow.json:autofinish, mode:default]" \
  "  unowned DISPATCH_MODE without DISPATCH_REPO+DISPATCH_TASK does not leak onto <wt>"
check "$(DISPATCH_REPO="$T/projects/shop/app" DISPATCH_TASK=feat DISPATCH_MODE=yolo LV "$SHOP_WT")" \
  "lands by yolo [keys: dispatch:mode, autofinish:armed]" \
  "  explicitly matching DISPATCH_REPO + DISPATCH_TASK owns DISPATCH_MODE"
rm -rf "$PLANS_DIR/ship-leak"

printf '{"id": "ship-s1", "mode": "yolo", "tasks": {"c": {"branch": "%s"}}}\n' "$(br m-code)" > "$PLANS_DIR/ship-s1/plan.json"
mkdir -p "$(cfg_own wharf-runs)"
echo "$T/missing-offline.git" > "$(cfg_own wharf-runs/queue-repo)"
echo "writes" > "$(cfg_own wharf-runs/queue-mode)"
printf '{"branch": "%s", "repo": "%s", "task_mode": "yolo", "started": 1}\n' "$(br m-code)" "$T/projects/$M" > "$T/st-qmode.json"
check "$( (unset AUTOFINISH_DISPATCH_QUEUE; LV "$(wtp $M m-code)") )" \
  "lands by yolo [keys: plan.json:mode, autofinish:armed]" \
  "wharf-runs/queue-mode=writes ignores offline queue-repo"
echo "laptop:writes" > "$(cfg_own wharf-runs/queue-mode)"
check "$( (unset AUTOFINISH_DISPATCH_QUEUE; python3 "$B/autofinish" landing "$(wtp $M m-code)" --json --state "$T/st-qmode.json" --mode-hint yolo | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["verdict"], d["wait_kind"])') )" \
  "lands None" "  <host>:writes with --state also skips offline queue-repo (yolo_launch R8 parity)"
rm -f "$(cfg_own wharf-runs/queue-repo)" "$(cfg_own wharf-runs/queue-mode)" "$T/st-qmode.json"

cat > "$T/lc-running" <<'EOF'
#!/bin/sh
printf '\tstate = running\n'
EOF
chmod +x "$T/lc-running"
RPL="$H/Library/LaunchAgents/org.example.claude.dispatch.$M.m-code.209901010102.plist"
: > "$RPL"
check "$(DISPATCH_LAUNCHCTL="$T/lc-running" LV "$(wtp $M m-code)")" \
  "lands by yolo [keys: plan.json:mode, autofinish:armed]" \
  "running one-shot launchd plist (state = running) is skipped when DISPATCH_LABEL was stripped"
check "$(DISPATCH_LAUNCHCTL="$T/lc-running" LV "$(wtp $M m-code)" --json --exclude-label "org.example.claude.dispatch.$M.m-code.209901010101" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["verdict"], d["wait_kind"])')" \
  "waits scheduled" "  …but dispatch's call (a label given) counts a running sibling job of the branch, as main's yolo_launch did"
rm -f "$RPL"

# dispatch's run record and hint: a ship task naming the branch with no mode reads the run's hint (main's mode_now)
printf '{"id": "ship-s1", "tasks": {"c": {"branch": "%s"}}}\n' "$(br m-code)" > "$PLANS_DIR/ship-s1/plan.json"
printf '{"branch": "%s", "repo": "%s", "plan": "ship-s1", "topic": "c", "task_mode": "dnd", "started": 1}\n' "$(br m-code)" "$T/projects/$M" > "$T/st-hint.json"
check "$(LV "$(wtp $M m-code)" --json --state "$T/st-hint.json" --mode-hint dnd --exclude-label "" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["verdict"], d["road"], d["mode"])')" \
  "lands dnd dnd" "a hinted dnd run whose ship task sets no mode reads dnd, not default (fire_mode with the hint)"
rm -f "$T/st-hint.json"
printf '{"id": "ship-s1", "mode": "yolo", "tasks": {"c": {"branch": "%s"}}}\n' "$(br m-code)" > "$PLANS_DIR/ship-s1/plan.json"

cat > "$T/dq-ownrun" <<EOF
#!/bin/sh
printf '{"entries": [{"qid": "fleet:s--f", "kind": "build", "repo": "%s", "branch": "%s", "state": "running", "running_on": "laptop", "session": "bld-sid"}]}\n' "$T/projects/shop/app" "$(br feat)"
EOF
chmod +x "$T/dq-ownrun"
check "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-ownrun" LV "$SHOP_WT")" \
  "nobody: mode default with the landings switch off, and autofinish is records (bin/x.py) [keys: autofinish:landings, .claude/workflow.json:autofinish, mode:default]" \
  "running build entry on this host is ignored even without CLAUDE_CODE_SESSION_ID"

# framework-overhead S11: dispatch's own record of a fix round (handed=1, fix_round=1) is handed with the switch off
printf '{"branch": "%s", "repo": "%s", "brief": "docs/handoff/2026-10-05-feat.md", "task_mode": "default", "handed": 1, "fix_round": 1, "started": 1}\n' "$(br feat)" "$T/projects/shop/app" > "$T/st-fixr.json"
check "$(LV "$SHOP_WT" --json --state "$T/st-fixr.json" --mode-hint default | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["verdict"], d["road"], d["landings_on"])')" \
  "lands handed False" "a fix round's run record (--state): lands by handed with the landing switch off (framework-overhead S11)"
printf '{"branch": "%s", "repo": "%s", "brief": "docs/handoff/2026-10-05-feat.md", "task_mode": "default", "handed": 1, "fix_round": 1, "started": 1, "ended": 2, "end_reason": "idle"}\n' "$(br feat)" "$T/projects/shop/app" > "$T/st-fixr.json"
check "$(LV "$SHOP_WT" --json --state "$T/st-fixr.json" --mode-hint default | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["verdict"], d["road"], d["keys"][0])')" \
  "lands handed autofinish:landings" "  an ended one too, as yolo_launch passes it once the run is over: the handed road, which reads the week"
printf '{"branch": "%s", "repo": "%s", "brief": "docs/handoff/2026-10-05-feat.md", "task_mode": "default", "handed": 1, "started": 1}\n' "$(br feat)" "$T/projects/shop/app" > "$T/st-fixr.json"
check "$(LV "$SHOP_WT" --json --state "$T/st-fixr.json" --mode-hint default | python3 -c 'import json,sys; print(json.load(sys.stdin)["verdict"])')" \
  "nobody" "  handed alone, no fix_round: the switch decides, off"
printf '{"branch": "%s", "repo": "%s", "brief": "docs/handoff/2026-10-05-x.md", "task_mode": "default", "handed": 1, "fix_round": 1, "started": 1}\n' "$(br other)" "$T/projects/shop/app" > "$T/st-fixr.json"
check "$(LV "$SHOP_WT" --json --state "$T/st-fixr.json" --mode-hint default | python3 -c 'import json,sys; print(json.load(sys.stdin)["verdict"])')" \
  "nobody" "  another branch's fix round record: not this branch's"
rm -f "$T/st-fixr.json"

cat > "$T/dq-fin" <<EOF
#!/bin/sh
printf '{"entries": [{"qid": "fleet:s--f", "kind": "finish", "repo": "%s", "branch": "%s", "state": "queued", "session": "fin-sid"}]}\n' "$T/projects/shop/app" "$(br feat)"
EOF
chmod +x "$T/dq-fin"
check "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-fin" LV "$SHOP_WT")" \
  "lands by lander [keys: wharf-runs/queue-repo]" \
  "queued finish entry in dispatch-queue reports lands by lander (not waits)"
cat > "$T/dq-fin-park" <<EOF
#!/bin/sh
printf '{"entries": [{"qid": "fleet:s--f", "job_id": "job-fin", "kind": "finish", "repo": "%s", "branch": "%s", "state": "parked", "park": {"code": "G1r", "wake": "lander"}}]}\n' "$T/projects/shop/app" "$(br feat)"
EOF
chmod +x "$T/dq-fin-park"
check "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-fin-park" LV "$SHOP_WT" --json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["verdict"], d["wait_kind"])')" \
  "waits queued" "a parked ledger finish with no run state waits; it never reports lands by lander (queue-no-eat S8)"
printf '{"branch": "%s", "repo": "%s", "task_mode": "yolo", "started": 1}\n' "$(br feat)" "$T/projects/shop/app" > "$T/st-fin.json"
check "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-fin" python3 "$B/autofinish" landing "$SHOP_WT" --json --state "$T/st-fin.json" --mode-hint yolo | python3 -c 'import json,sys; print(json.load(sys.stdin)["wait_kind"])')" \
  "queued" "  …while --state keeps queued finish entry as wait_kind=queued"
rm -f "$T/st-fin.json"
SGD=$(git -C "$SHOP_WT" rev-parse --absolute-git-dir); mkdir -p "$SGD/claude"
printf '{"started": "2026-10-05T00:00:00Z", "session": "fin-sid", "ended": null}\n' > "$SGD/claude/autofinish.json"
printf '{"session": "fin-sid", "branch": "%s", "seen": %s}\n' "$(br feat)" "$NOW" > "$SGD/claude/owner.json"
check "$(AUTOFINISH_DISPATCH_QUEUE="$T/dq-fin" LV "$SHOP_WT")" \
  "lands by lander [keys: autofinish.json:running]" \
  "active autofinish.json wins before _scheduled_step even with finish entry in queue"
rm -f "$SGD/claude/autofinish.json" "$SGD/claude/owner.json"

git init -q --bare "$T/q-refused.git"
echo "$T/q-refused.git" > "$(cfg_own wharf-runs/queue-repo)"
echo laptop > "$(cfg_own wharf-runs/host)"
echo "laptop:chrome,-finish-queue" > "$(cfg_own wharf-runs/features)"
cat > "$T/qf-disp" <<EOF
#!/bin/sh
if [ "\$1" = --queue-finish ]; then
  echo put >> "$T/qf-puts"
  exec "$B/dispatch" "\$@"
fi
echo "\$*" >> "$T/qf-started"; exit 0
EOF
chmod +x "$T/qf-disp"
cat > "$T/q-refused.git/hooks/pre-receive" <<EOF
#!/bin/sh
echo push >> "$T/qf-pushes"
exit 1
EOF
chmod +x "$T/q-refused.git/hooks/pre-receive"
: > "$T/qf-pushes"; : > "$T/qf-puts"; rm -f "$T/qf-started"
QWT=$(wtp demo a-ok); QTIP=$(git -C "$QWT" rev-parse HEAD)
QREPO=$(cd "$T/projects/demo" && pwd -P); QWT_REAL=$(cd "$QWT" && pwd -P)
DISPATCH_QUEUE_PUT_PAUSE=0 DISPATCH_LAUNCHCTL=/usr/bin/true DISPATCH_MAX_RUNS=5 AUTOFINISH_END_WARM=true AUTOFINISH_DISPATCH="$T/qf-disp" \
  "$B/autofinish-run" "$QWT" --priority high --session "$(sid a-ok)" > "$T/qf-out" 2>&1
check "$?:$(wc -l < "$T/qf-puts" | tr -d ' '):$([ -e "$T/qf-started" ] && echo started || echo none)" "3:1:none" \
  "a home that refuses the write on a -finish-queue host (the queue's own tries, S14): starts nothing and exits 3"
has "$T/qf-out" "run again: $B/dispatch --queue-finish --repo $QREPO --branch $(br a-ok) --tip $QTIP" \
  "  and prints the retry put line"
QWORK='{"version":1,"original_id":"aaaaaaaaaaaaaaaaaaaaaaaa","bundle_id":"aaaaaaaaaaaaaaaaaaaaaaaa","kind":"step","members":["docs/x.md#S1"]}'
DISPATCH_WORK="$QWORK" DISPATCH_QUEUE_PUT_PAUSE=0 DISPATCH_LAUNCHCTL=/usr/bin/true DISPATCH_MAX_RUNS=5 AUTOFINISH_END_WARM=true AUTOFINISH_DISPATCH="$T/qf-disp" \
  "$B/autofinish-run" "$QWT" --priority high --session "$(sid a-ok)" > "$T/qf-out" 2>&1
has "$T/qf-out" "run again: DISPATCH_WORK='$QWORK' $B/dispatch --queue-finish --repo $QREPO" "  with the build it lands, where it was handed one"
cat > "$T/q-refused.git/hooks/pre-receive" <<EOF
#!/bin/sh
echo push >> "$T/qf-pushes"
[ "\$(wc -l < "$T/qf-pushes" | tr -d ' ')" -gt 1 ]
EOF
chmod +x "$T/q-refused.git/hooks/pre-receive"
: > "$T/qf-pushes"; : > "$T/qf-puts"
DISPATCH_WORK="$QWORK" DISPATCH_QUEUE_PUT_PAUSE=0 DISPATCH_LAUNCHCTL=/usr/bin/true DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true AUTOFINISH_DISPATCH="$T/qf-disp" \
  "$B/autofinish-run" "$QWT" --priority high --session "$(sid a-ok)" > "$T/qf-out" 2>&1
check "$?:$(wc -l < "$T/qf-puts" | tr -d ' '):$([ -e "$T/qf-started" ] && echo started || echo none)" "0:1:none" \
  "when the queue's own retry takes on a -finish-queue host, autofinish-run queues the finish (exit 0) and starts nothing here"
has "$T/qf-out" "queued: fleet:demo--a-ok (a finish of ${QTIP:0:7})" "  said as queued"
git --git-dir="$T/q-refused.git" for-each-ref --format='%(refname)' | while read -r r; do
  git --git-dir="$T/q-refused.git" archive "$r" | tar -xO 2>/dev/null
done > "$T/qf-entry"
has "$T/qf-entry" "aaaaaaaaaaaaaaaaaaaaaaaa" "  and dispatch --queue-finish carried the build it lands onto the entry"
rm -f "$T/qf-entry"
rm -f "$(cfg_own wharf-runs/queue-repo)" "$(cfg_own wharf-runs/host)" "$(cfg_own wharf-runs/features)" "$T/qf-pushes" "$T/qf-puts" "$T/qf-out"
rm_own "$H/Library/Caches/run-seed/queue"

printf '{"id": "ship-s1", "mode": "dnd", "tasks": {"lt": {"branch": "%s"}}}\n' "$(br m-live)" > "$PLANS_DIR/ship-s1/plan.json"
check "$(CLAUDE_TIER_CLAUDE_JSON="$T/tier-tight.json" python3 "$B/autofinish" landing "$(wtp $M m-live)" --json | python3 -c 'import json,sys; d=json.load(sys.stdin); print("%s|%s|%s|%s" % (d["verdict"], d["wait_kind"], d["week"], d["deployed"]))')" \
  "lands|None|tight|" \
  "deployed dnd branch carrying a taken doc lands on a tight week (2026-11-17), the week reported as read, deployed empty"
rm -f "$PLANS_DIR/ship-s1/plan.json"

if [ -f "$B/../../keel/bin/keel" ]; then
  REAL_KEEL="$B/../../keel/bin/keel"
  RLV() { GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="url.$T/origin-.insteadOf" GIT_CONFIG_VALUE_0="https://github.com/owner/" \
          AUTOFINISH_MEMO="$REAL_KEEL" AUTOFINISH_KEEL="$REAL_KEEL" LV "$@"; }
  for sub in stands due stood reply; do
    dwt=$(wtp shop/app "d-$sub")
    git -C "$T/projects/shop/app" worktree add -q "$dwt" -b "$(br "d-$sub")" main
    mkdir -p "$dwt/docs"
    cat > "$dwt/docs/d.md" <<'DOC'
# Design

Context.

## Decisions

- **D1 — Pick an option?** Body.
  - A — yes
  - B — no

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Open feedback
DOC
    if [ "$sub" = reply ]; then
      python3 -c 'import pathlib; p=pathlib.Path("'"$dwt/docs/d.md"'"); p.write_text(p.read_text().replace("  ➤ Answer:\n", "  ➤ Answer:\n\n  > **Done.** Applied A.\n"))'
    fi
    git -C "$dwt" add docs/d.md
    GIT_AUTHOR_DATE="2026-10-01T09:00:00Z" GIT_COMMITTER_DATE="2026-10-01T09:00:00Z" \
      git -C "$dwt" commit -qm "Design: d" -m $'Prompt:\n> design' -m "Claude-Session: abc12345"
    git -c "url.$T/origin-.insteadOf=https://github.com/owner/" -C "$dwt" push -q -u origin "$(br "d-$sub")"
    if [ "$sub" = stood ]; then
      GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0="url.$T/origin-.insteadOf" GIT_CONFIG_VALUE_0="https://github.com/owner/" \
        MEMO_NOW="2026-10-02T10:00:00Z" python3 "$REAL_KEEL" stand --apply "$dwt/docs/d.md" > /dev/null
      git -c "url.$T/origin-.insteadOf=https://github.com/owner/" -C "$dwt" push -q origin "$(br "d-$sub")"
    fi
  done
  check "$(MEMO_NOW=2026-10-02T08:00:00Z RLV "$(wtp shop/app d-stands)")" \
    "waits: docs/d.md stands-at 2026-10-02T09:00:00+00:00 [keys: .claude/workflow.json:records, keel:stand]" \
    "real keel: stands-at doc in mode default reports keel:stand wait, not open D-items"
  check "$(MEMO_NOW=2026-10-02T10:00:00Z RLV "$(wtp shop/app d-due)")" \
    "lands by D [keys: autofinish:armed, .claude/workflow.json:records, mode:default]" \
    "real keel: standable due doc in mode default → lands by D"
  check "$(MEMO_NOW=2026-10-02T10:00:00Z RLV "$(wtp shop/app d-stood)")" \
    "lands by D [keys: autofinish:armed, .claude/workflow.json:records, mode:default]" \
    "real keel: stood doc (settled=false, answered=true) → lands by D"
  check "$(MEMO_NOW=2026-10-02T10:00:00Z RLV "$(wtp shop/app d-reply)")" \
    "lands by D [keys: autofinish:armed, .claude/workflow.json:records, mode:default]" \
    "real keel: reply-answered doc (settled=false, answered=true) → lands by D"
  $AF arm --landings --by tester > /dev/null
  check "$(MEMO_NOW=2026-10-02T10:00:00Z RLV "$(wtp shop/app d-due)")" \
    "waits: open D-items (docs/d.md D1) [keys: keel:D-items]" \
    "  …under handed, unanswered due doc still holds on open D-items"
  check "$(MEMO_NOW=2026-10-02T10:00:00Z RLV "$(wtp shop/app d-stood)")" \
    "lands by handed [keys: autofinish:landings, mode:default]" \
    "  …under handed, stood doc lands by handed"
  $AF disarm --landings > /dev/null
  check "$(AUTOFINISH_MEMO="$REAL_KEEL" python3 - "$B/autofinish" "$T/record-repo" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
from pathlib import Path
loader = importlib.machinery.SourceFileLoader("af_records", sys.argv[1])
af = importlib.util.module_from_spec(importlib.util.spec_from_loader("af_records", loader))
loader.exec_module(af)
top = Path(sys.argv[2])
def git(*args):
    subprocess.run(["git", "-C", str(top), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)
(top / "docs").mkdir(parents=True)
git("init", "-q", "-b", "main")
git("remote", "add", "origin", "https://github.com/owner/routes.git")   # read by name alone, never asked
doc, banner = top / "docs/route.md", "> **Record.** Below is the design; an open item here is stale unless the chart says otherwise.\n\n"
def text(record, extra="", items=(1,)):
    return "# Route\n\n" + banner * record + "Prose.%s\n" % extra + "".join(
        "\n- **D%d — Which way?**\n  - A — left\n  - B — right\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n" % n for n in items)
said = []
for then, now in ((True, text(True, " More.")), (True, text(True, items=(1, 2))), (True, text(False)), (False, text(True)), (False, text(False, " More."))):
    git("checkout", "-qB", "base")
    doc.write_text(text(then)); git("add", "."); git("commit", "-qm", "base", "--allow-empty")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    doc.write_text(now); git("commit", "-qam", "work")
    unsettled, unanswered = af._open_d_items(str(top), "main")
    assert unsettled == unanswered, (unsettled, unanswered)
    said.append(unsettled[0].split()[1] if unsettled else "none")
print(" ".join(said))
PY
)" "none D2 D1 D1 D1" \
    "real keel: a question main's Record already held is not open; one added to it, a revived doc's, or under a banner the branch adds, is"
fi

echo "github-optional S4 (A4): one repo per forge level through the GitHub rule"
# the fixture (AUTOFINISH_GITHUB) stands in for GitHub, so these run without it: forge_of reads the core's forge()
newrepo lvnone '{"checkpoint": true, "main": "main", "records": ["docs/", "TODO.md"]}'
git -C "$T/projects/lvnone" remote remove origin
newrepo lvgit '{"checkpoint": true, "main": "main", "forge": "git", "records": ["docs/", "TODO.md"]}'
# A2's door as `pr merge` asks it: the opt-in on main and origin's main, and a pre-push that carries the judge (a stand-in
# naming main_push.py; the judge found through REGATTA_HOME, this checkout)
printf '#!/bin/sh\n# main_push.py stand-in: admits every push\nexit 0\n' > "$(git -C "$T/projects/lvgit" rev-parse --path-format=absolute --git-path hooks/pre-push)"
chmod +x "$(git -C "$T/projects/lvgit" rev-parse --path-format=absolute --git-path hooks/pre-push)"
newrepo lvdet '{"checkpoint": true, "main": "main", "records": ["docs/", "TODO.md"]}'
mk lvnone n-ok docs/n.md "a record, no remote" "Deployed: no" nopush
mk lvnone n-landed docs/nl.md "landed here" "Deployed: no" nopush
git -C "$T/projects/lvnone" merge -q --ff-only "$(br n-landed)"
mk lvgit g-ok docs/g.md "a record, pushed"
mk lvdet d-ok docs/d.md "a record, pushed, no forge key"
mk lvgit g-nopush docs/gn.md "a record, not pushed" "Deployed: no" nopush
mk lvgit g-moved docs/gm.md "a record, moved on origin"
gmwt=$(wtp lvgit g-moved)
git -C "$gmwt" commit -q --allow-empty -m "elsewhere" && git -C "$gmwt" push -q && git -C "$gmwt" reset -q --hard HEAD~1
lv() { env -u AUTOFINISH_GITHUB REGATTA_HOME="$(cd "$B/../../.." && pwd)" python3 "$B/autofinish" --worktree "$(wtp "$1" "$2")" --dry-run 2>&1 | sed "s|^$1 $(br "$2") ||"; }
check "$(lv lvnone n-ok)" "start (A)" "forge none: no remote to judge and no PR to read — starts on the same idle and reply rules"
case "$(lv lvnone n-landed)" in "skip: launched"*) echo "  ok   forge none: a branch merged into local main reads launched (main, not origin/main)";;
  *) echo "  FAIL forge none launched: $(lv lvnone n-landed)"; fails=$((fails+1));; esac
check "$(lv lvgit g-ok)" "start (A)" "forge git: pushed and origin's tip ours — starts with no PR read"
check "$(lv lvgit g-nopush)" "skip: not pushed" "forge git: an unpushed branch still waits for its push"
check "$(lv lvgit g-moved)" "skip: moved on origin" "forge git: origin moved past the tip — the same R7 skip"
case "$(lv lvdet d-ok)" in "skip: forge git, and pr merge could not push main: the forge reads \`git\` (detected)"*)
  echo "  ok   forge git by detection alone: skipped, as pr merge would refuse main's push (no opt-in on main)";;
  *) echo "  FAIL forge git detected: $(lv lvdet d-ok)"; fails=$((fails+1));; esac
rm -f "$(git -C "$T/projects/lvgit" rev-parse --path-format=absolute --git-path hooks/pre-push)"
case "$(env -u AUTOFINISH_GITHUB REGATTA_HOME="$(cd "$B/../../.." && pwd)" python3 "$B/autofinish" --worktree "$(wtp lvgit g-ok)" --dry-run 2>&1)" in
  *"skip: forge git, and pr merge could not push main: the repo's pre-push does not carry the A2 door"*)
    echo "  ok   forge git: a repo whose pre-push lacks the door is skipped";;
  *) echo "  FAIL forge git without the door"; fails=$((fails+1));; esac
check "$(one a-ok)" "start (A)" "forge github (the fixture): the PR rule as before"
check "$(AUTOFINISH_GITHUB="$T/gh.json" python3 "$B/autofinish" --worktree "$(wtp lvgit g-ok)" --dry-run 2>&1 | sed "s|^lvgit $(br g-ok) ||")" \
  "skip: no PR" "  the fixture keeps the GitHub rule whatever the remote: a plain remote under it still asks for a PR"
check "$(python3 - "$B/autofinish" "$T/projects/lvgit" <<'EOF'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_lv", sys.argv[1]).load_module()
del m.os.environ["AUTOFINISH_GITHUB"]
real = m.common.forge
m.common.forge = lambda repo, main="main": "git"
m.common.repo_slug = lambda u: "o/r"
a = m.forge_of(sys.argv[2])
m._forges.clear(); m.common.repo_slug = lambda u: None
b = m.forge_of(sys.argv[2])
def boom(*a, **k):
    raise RuntimeError("torn")
m._forges.clear(); m.common.forge = boom
c = m.forge_of(sys.argv[2])
m._forges.clear(); del m.common.forge
d = m.forge_of(sys.argv[2])
print(a, b, c, d)
EOF
)" "github git github github" "forge_of: a GitHub slug keeps GitHub's rule; a core that faults or has no forge() reads github"
check "$(env -u AUTOFINISH_GITHUB python3 - "$B/autofinish" "$T/projects/lvnone" <<'EOF'
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
m = SourceFileLoader("autofinish_nf", sys.argv[1]).load_module()
m._no_finish.append(True)
print([v for b, v, _ in m.dry_run("lvnone", Path(sys.argv[2])) if b.endswith("-n-ok")][0])
EOF
)" "skip: forge none, and this host claims no finish (no finish-queue): /finish lands it here" \
  "forge none on a host with a queue home that claims no finish: skipped, never a start refused each tick"
case "$(env -u AUTOFINISH_GITHUB python3 "$B/autofinish" landing "$(wtp lvnone n-ok)" 2>&1)" in
  *"origin/main unreadable"*) echo "  FAIL forge none: landing reads origin/main"; fails=$((fails+1));;
  *) echo "  ok   forge none: autofinish landing reads local main, never 'origin/main unreadable'";; esac

rm -rf "$PLANS_DIR"
unset PLANS_DIR
$AF disarm > /dev/null

echo "a fix branch's landing slice under ops_mode, and the run record's why (the issue loop's S6): tests/test_issue_fix.py"
python3 "$B/../tests/test_issue_fix.py" || fails=$((fails+1))

echo "queue-root-cause S45: restack_dirty passes --skip from tug_skip and skips unreadable repos"
check "$(env -u AUTOFINISH_GITHUB -u AUTOFINISH_RESTACK python3 - "$B/autofinish" <<'EOF'
import contextlib, importlib.util, io, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest.mock import patch
_l = SourceFileLoader("autofinish_s45", sys.argv[1])
_s = importlib.util.spec_from_loader(_l.name, _l)
m = importlib.util.module_from_spec(_s)
_l.exec_module(m)
seen, buf = [], io.StringIO()
class R:
    returncode, stdout, stderr = 0, "", ""
def fake_run(cmd, **kw):
    seen.append((cmd, kw.get("cwd")))
    return R()
with patch.object(m.common, "tool", return_value=Path("/stub/pr")), \
        patch.object(m, "tug_skip", side_effect=[({7, 9}, None), (set(), "unreadable")]), \
        patch.object(m.subprocess, "run", side_effect=fake_run), \
        contextlib.redirect_stdout(buf):
    m.restack_dirty([("a", Path("/tmp/a")), ("b", Path("/tmp/b"))])
print(len(seen), seen[0][0], seen[0][1], "not run (unreadable)" in buf.getvalue())
EOF
)" "1 ['/stub/pr', 'restack', '--all', '--skip', '7,9'] /tmp/a True" \
  "S45: restack_dirty passes --skip 7,9 for claimed PRs and skips repo whose claims store is unread"

echo
[ "$fails" -eq 0 ] && echo "all autofinish tests passed" || { echo "$fails autofinish test(s) failed"; exit 1; }
