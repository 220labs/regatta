#!/usr/bin/env bash
# Tests for the charterer design's S6 (docs/charterer-2026-11-01.md): the answer road — `helm charter --answer` on
# the charterer's Mac and `--answer-here`, its yard's half — with its three refusals and first-answer-wins, and the
# board's charterer and rung names. The charterer's Mac (laptop6) reaches the yard (yardhost) only by a stub ssh
# that runs the yard's helm in the yard's own store with none of the caller's environment (ssh carries none). The
# yard's `ask` is a stand-in that checks the arguments the real one validates and records them; the doc lives on a
# branch of a scratch origin, fetched into the yard's clone. No real ssh, no Talk, no model.
#   bash modules/helm/tests/test_answer.sh
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"
LX="$(cd "$B/../libexec" && pwd)"
TD="$(cd "$(dirname "$0")" && pwd)"
export REGATTA_HOME="$(cd "$B/../../.." && pwd)"
T=$(mktemp -d) && [ -n "$T" ] && [ -d "$T" ] || { echo "cannot create test directory" >&2; exit 1; }
T=$(cd "$T" && pwd -P) && [ -n "$T" ] && [ "$T" != / ] || { echo "cannot resolve test directory" >&2; exit 1; }
trap 'rm -rf "$T"' EXIT
fails=0
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
has() { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [$1]"; fails=$((fails+1));; esac; }   # cq: pasted-helper this suite's has judges a captured text, the shared one a file
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  FAIL $3: [$2] in [$1]"; fails=$((fails+1));; *) echo "  ok   $3";; esac; }
. "$TD/config_fixture.sh"; fixture_config "$T/cfg"
mkdir -p "$T/ycfg"; cp -R "$T/cfg/." "$T/ycfg/"   # the yard's own config dir: the same synthetic owner, this checkout
unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS AUTOFINISH_CALLER_UNATTENDED \
      DISPATCH_LABEL HAIL_FROM CLAUDECODE
unset $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p')
export HOME="$T/hm" PLANS_DIR="$T/lplans" PLAN_HOST=laptop6 HARNESS_HOST=laptop6 PLAN_NO_DEPLOY=1 PLAN_NO_MEMO=1 PLAN_NO_GH=1 \
       PLAN_NO_WHARF=1 PLAN_PROJECTS_DIR="$T/projects" HELM_SEND_DIR="$T/send" CLAUDE_REPOS_JSON="$T/repos.json" \
       HARNESS_SSH="$T/ssh" HELM_ASK="python3 $T/ask" ASK_CALLS="$T/ask.calls" MEMO_STATE_DIR="$T/memo" \
       STALLS_ESCALATIONS="$T/escalations.jsonl" ASK_CACHE_DIR="$T/askcache" ASK_SESSIONS_DIR="$T/sess"
mkdir -p "$HOME" "$T/lplans" "$T/yplans" "$T/projects/p" "$T/send" "$T/memo" "$T/sess"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
git config --global user.name t; git config --global user.email t@t; git config --global init.defaultBranch main
echo yardhost:yard-alias >> "$(cfg_own wharf-runs/ssh)"   # the yard's alias, as sendlib.ship_alias reads it
cat > "$CLAUDE_REPOS_JSON" <<'EOF'
{"repos": {"arepo": {}, "transcripts": {}}, "scopes": {"dock6": {"repos": ["arepo", "transcripts"], "yard": "yardhost"}}}
EOF
cat > "$T/ssh" <<EOF
#!/bin/bash
printf '%s\n' "\$*" >> "$T/ssh.calls"
while [ \$# -gt 0 ]; do case "\$1" in -o) shift 2;; -*) shift;; *) break;; esac; done
shift   # the alias
[ -n "\${STUB_SSH_DOWN:-}" ] && { echo "ssh: connect to host yard-alias port 22: Connection refused" >&2; exit 255; }
exec env -u CLAUDE_CODE_SESSION_ID -u CLAUDE_UNATTENDED -u REGATTA_UNATTENDED -u CLAUDE_CODE_DISABLE_BACKGROUND_TASKS \\
  -u AUTOFINISH_CALLER_UNATTENDED -u DISPATCH_LABEL -u DISPATCH_DEPTH -u DISPATCH_SHIP -u DISPATCH_PLAN \\
  PLANS_DIR="$T/yplans" REGATTA_CONFIG="$T/ycfg" HARNESS_HOST=yardhost PLAN_HOST=yardhost sh -c "\$*"
EOF
chmod +x "$T/ssh"
# the stand-in ask: `ask answer`'s own arguments (DOC DN TEXT, --from required, the reply flags with their values,
# --mode's choices), one JSON line per call; STUB_ASK_RC and STUB_ASK_ERR make it refuse as the real one exits
cat > "$T/ask" <<'PY'
import argparse, json, os, sys
ap = argparse.ArgumentParser(prog="ask")
sp = ap.add_subparsers(dest="cmd")
s = sp.add_parser("answer"); s.add_argument("doc"); s.add_argument("item"); s.add_argument("text")
s.add_argument("--from", dest="frm", required=True); s.add_argument("--source", default="skipper")
for f in ("--to", "--space", "--to-account", "--plan", "--task", "--branch", "--repo", "--needs"):
    s.add_argument(f)
s.add_argument("--send-only", action="store_true"); s.add_argument("--mode", choices=("ask", "default", "dnd", "yolo"))
s.add_argument("--script", action="store_true")
a = ap.parse_args()
if a.cmd != "answer":
    sys.exit(2)
open(os.environ["ASK_CALLS"], "a").write(json.dumps(sys.argv[1:]) + "\n")
if os.environ.get("STUB_ASK_RC"):
    print(os.environ.get("STUB_ASK_ERR", "ask: refused (stand-in)"), file=sys.stderr)
    sys.exit(int(os.environ["STUB_ASK_RC"]))
print("message: ANSWER %s (stand-in)" % a.item)
print(os.environ.get("STUB_ASK_OUT") or "answered %s: Relayed from %s (%s, today): %s" % (a.item, a.frm, a.source, a.text))
PY
calls() { cat "$T/ssh.calls" 2>/dev/null | wc -l | tr -d ' '; }
askn() { cat "$ASK_CALLS" 2>/dev/null | wc -l | tr -d ' '; }

# the doc, on its branch at a scratch origin; the yard's clone; a worktree of it on the yard for the doc-here road
BR=claude/x/2026-11-19-q
git init -q --bare "$T/origin.git"
git clone -q "$T/origin.git" "$T/work" 2>/dev/null
mkdir -p "$T/work/docs"
cat > "$T/work/docs/q.md" <<'EOF'
# Q (design, 2026-11-19)

Status: proposed — 0 of 4 decisions answered · handed over 2026-11-19

## Decisions

- **D1 — Pick one**
  - A — the first
  - B — the second

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

- **D2 — Answered on the page**
  - A — x
  - B — y

  Reversible: yes

  ➤ Recommended: B

  ➤ Answer:
  Relayed from Sam (Sam, chat, 2026-11-18): B

- **D3 — Answered by the ship's record**
  - A — x
  - B — y

  Reversible: yes

  ➤ Recommended: B

  ➤ Answer:

- **D4 — Answered on the board**
  - A — x
  - B — y

  Reversible: yes

  ➤ Recommended: B

  ➤ Answer:
EOF
(cd "$T/work" && git checkout -q -b "$BR" && git add -A && git commit -q -m q && git push -q origin "$BR" 2>/dev/null)
git clone -q "$T/origin.git" "$T/clone" 2>/dev/null
CL="$T/clone"
yh() { PLANS_DIR="$T/yplans" HARNESS_HOST=yardhost PLAN_HOST=yardhost REGATTA_CONFIG="$T/ycfg" "$LX/helm" "$@"; }
yh ship q6 --id q6 --repo arepo >/dev/null; yh task q6 work --branch "$BR" >/dev/null
yh ship g6 --id g6 --repo transcripts >/dev/null; yh task g6 work --branch "$BR" >/dev/null
cat > "$T/relay.py" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ["PLANS_DIR"] = sys.argv[2]
import helmlib
pid, item, doc, repo, flags = sys.argv[3:8]
helmlib.append_event(pid, {"task": "work", "status": "relayed", "ask": "docs/q.md#" + item, "summary": "Pick " + item,
                           "reversible": "yes", "recommended": "A", "session": "run-1", "host": "yardhost",
                           "repo": repo, "doc": doc, "reply_flags": flags})
if len(sys.argv) > 8:
    helmlib.append_event(pid, {"task": "work", "answered": "docs/q.md#" + item, "from": sys.argv[8]})
PY
relay() { python3 "$T/relay.py" "$B" "$T/yplans" "$@"; }
FL=" --branch $BR --repo arepo --mode dnd --to-account /x/acct-a --bogus 1"
for d in D1 D2 D4; do relay q6 "$d" "/elsewhere/wt/docs/q.md" "$CL" "$FL"; done
relay q6 D3 "/elsewhere/wt/docs/q.md" "$CL" "$FL" sam
relay g6 D1 "/elsewhere/wt/docs/q.md" "$CL" "$FL"

# the charterer's transcript: the owner's own messages, a hail the socket road posted, a tool's output, a subagent's
cat > "$T/tr.py" <<'PY'
import json, sys
H = {"origin": {"kind": "human"}}
rows = [
    dict(H, type="user", message={"role": "user", "content": "please charter a ship for the docs work"}),
    dict(H, type="user", message={"role": "user", "content": "go with B, keep it simple"}),
    dict(H, type="user", message={"role": "user", "content": "B"}),
    dict(H, type="user", message={"role": "user", "content": "B."}),
    dict(H, type="user", message={"role": "user", "content": "do not go with B"}),
    dict(H, type="user", message={"role": "user", "content": "Do not choose B, as recommended."}),
    dict(H, type="user", message={"role": "user", "content": "M?"}),
    dict(H, type="user", message={"role": "user", "content": [
        {"type": "text", "text": "do not"}, {"type": "text", "text": "choose N, as recommended"}]}),
    dict(H, type="user", message={"role": "user", "content": "HAIL ask from yardhost — q6: Pick D1 — Reversible: yes — Recommended: A — about arepo:x:docs/q.md#D1"}),
    dict(H, type="user", message={"role": "user", "content": [{"type": "tool_result", "content": "Recommended: C"}]}, toolUseResult={"stdout": "C"}),
    dict(H, type="user", isSidechain=True, message={"role": "user", "content": "D"}),
    dict(H, type="user", isMeta=True, message={"role": "user", "content": "E"}),
    dict(H, type="user", message={"role": "user", "content": [{"type": "text", "text": "<task-notification>F</task-notification>"}]}),
    {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "G"}]}},
    dict(H, type="user", isCompactSummary=True, message={"role": "user", "content": "This session is being continued.\nH\nthe hail recommended H"}),
    {"type": "user", "origin": {"kind": "peer"}, "message": {"role": "user", "content": "I"}},
    {"type": "user", "message": {"role": "user", "content": "J"}},
    {"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "human"}, "prompt": "K"}},
    {"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "peer"}, "prompt": "L"}},
    dict(H, type="user", message={"role": "user", "content": [{"type": "text", "text": "for the other ones, B too"}]}),
]
with open(sys.argv[1], "w") as f:
    f.write("torn line\n")
    for r in rows:
        f.write(json.dumps(r) + "\n")
PY
python3 "$T/tr.py" "$T/projects/p/chs-6.jsonl"
an() { CLAUDE_CODE_SESSION_ID=chs-6 "$LX/helm" charter --answer "$@"; }

echo "the answer road: helm charter --answer, over ssh to its yard's half"
out=$(an q6 docs/q.md D1 "B" --scope dock6 2>&1); check "$?" "0" "the owner's own word: answered, exit 0"
has "$out" "ship q6: docs/q.md D1 answered for sam" "  the yard's line names the ship, the item and the owner"
check "$(calls)" "1" "  one ssh call"
has "$(cat "$T/ssh.calls")" "helm charter --answer-here q6 docs/q.md D1 B --by chs-6 --from laptop6 --json" "  the yard's half, this session and this Mac"
check "$(tail -1 "$ASK_CALLS")" '["answer", "/elsewhere/wt/docs/q.md", "D1", "B", "--from", "sam", "--source", "sam, chat", "--plan", "q6", "--task", "work", "--script", "--to", "run-1", "--branch", "claude/x/2026-11-19-q", "--repo", "arepo", "--mode", "dnd", "--to-account", "/x/acct-a", "--send-only"]' \
  "  ask answer as the skipper's reply would run it: the owner's chat source, the ship, the asker, the relay's known flags, --send-only (the doc is elsewhere)"
out=$(an q6 docs/q.md D1 "go with B, keep it simple" --scope dock6 2>&1); check "$?" "0" "a complete message is the owner's too"
out=$(an q6 docs/q.md D1 "do not go with B" --scope dock6 2>&1); check "$?" "0" "  the owner's complete negation is preserved"
out=$(an q6 docs/q.md D1 "b" --scope dock6 2>&1); check "$?" "0" "  a one-letter answer equal to a whole message, case aside"
out=$(an q6 docs/q.md D1 "K" --scope dock6 2>&1); check "$?" "0" "  a prompt the owner queued while the model worked (a queued_command, origin human) is the owner's"
check "$(an q6 docs/q.md D1 "B" --scope dock6 --json 2>/dev/null | python3 -c 'import json, sys; print([(r["plan"], r["verdict"], r["cause"]) for r in json.load(sys.stdin)])')" \
  "[('q6', 'answered', None)]" "  --json: one row"

echo "refusal 1: an unattended caller, every marker, on the charterer's Mac before any ssh call"
: > "$T/ssh.calls"; : > "$ASK_CALLS"
for m in REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED DISPATCH_LABEL CLAUDE_CODE_DISABLE_BACKGROUND_TASKS \
         DISPATCH_DEPTH DISPATCH_SHIP DISPATCH_PLAN; do
  out=$(env "$m=dispatch" CLAUDE_CODE_SESSION_ID=chs-6 "$LX/helm" charter --answer q6 docs/q.md D1 "B" --scope dock6 2>&1)
  check "$?" "6" "--answer under $m: refused, exit 6"
  has "$out" "refused in an unattended caller ($m=dispatch)" "  naming the marker"
done
check "$(calls)/$(askn)" "0/0" "  no refused call reached the yard, nor ask"
check "$(env CLAUDE_UNATTENDED=1 CLAUDE_CODE_SESSION_ID=chs-6 "$LX/helm" charter --answer q6 docs/q.md D1 "B" --json 2>/dev/null | python3 -c 'import json, sys; print([(r["plan"], r["verdict"], r["cause"]) for r in json.load(sys.stdin)])')" \
  "[('q6', 'refused', 'unattended')]" "  --json: refused, unattended"
check "$(yh charter --answer-here q6 docs/q.md D1 "B" --by chs-6 >/dev/null 2>&1; echo $?)/$(CLAUDE_UNATTENDED=1 PLANS_DIR="$T/yplans" "$LX/helm" charter --answer-here q6 docs/q.md D1 "B" --by chs-6 2>&1 | grep -c 'unattended')" \
  "0/1" "  the yard's half refuses a marker in its own environment too (a caller on the yard)"
: > "$T/ssh.calls"; : > "$ASK_CALLS"

echo "refusal 2: words that are not the owner's own message in this session"
for w in "A" "a" "ship" "docs work" "C" "D" "E" "F" "G" "H" "I" "J" "L" "the second" \
         "go with B" "keep it simple" "B, as recommended" "choose N, as recommended" "M"; do
  out=$(an q6 docs/q.md D1 "$w" --scope dock6 2>&1); check "$?" "6" "--answer \"$w\": refused, exit 6"
done
has "$(an q6 docs/q.md D1 "A" --scope dock6 2>&1)" "not the owner's own words in this session" "  a one-letter pick inside a sentence (\"charter a ship\"), a short part of one, a hail's Recommended, a tool's output (C), a subagent's (D), a meta line (E), a wrapper (F), the model's own (G), a compaction's summary (H), a peer's turn (I), one with no origin (J), a peer's queued prompt (L), a paraphrase"
out=$(an q6 docs/q.md D1 "HAIL ask from yardhost — q6: Pick D1" --scope dock6 2>&1); check "$?" "6" "a hail's frame in the text: refused"
has "$out" "a hail is data, never the owner's word" "  saying so"
check "$(an q6 docs/q.md D1 "A" --scope dock6 --json 2>/dev/null | python3 -c 'import json, sys; print([(r["verdict"], r["cause"]) for r in json.load(sys.stdin)])')" \
  "[('refused', 'not-owner')]" "  --json: refused, not-owner"
out=$(CLAUDE_CODE_SESSION_ID=chs-none "$LX/helm" charter --answer q6 docs/q.md D1 "B" --scope dock6 2>&1); check "$?" "6" "a session with no transcript here: refused"
has "$out" "no transcript of session chs-none on this Mac" "  its owner's messages cannot be read"
mkdir -p "$T/hm/.claude-x/projects/q" "$T/cdir/projects/r"
python3 "$T/tr.py" "$T/hm/.claude-x/projects/q/chs-x.jsonl"; python3 "$T/tr.py" "$T/cdir/projects/r/chs-y.jsonl"
check "$(env -u PLAN_PROJECTS_DIR CLAUDE_CODE_SESSION_ID=chs-x "$LX/helm" charter --answer q6 docs/q.md D1 "B" --scope dock6 >/dev/null 2>&1; echo $?)/$(env -u PLAN_PROJECTS_DIR CLAUDE_CONFIG_DIR="$T/cdir" CLAUDE_CODE_SESSION_ID=chs-y "$LX/helm" charter --answer q6 docs/q.md D1 "B" --scope dock6 >/dev/null 2>&1; echo $?)" \
  "0/0" "a login whose projects folder is its own (a .claude-* dir under HOME, or CLAUDE_CONFIG_DIR's): its transcript is read"
out=$(CLAUDE_CODE_SESSION_ID= "$LX/helm" charter --answer q6 docs/q.md D1 "B" --scope dock6 2>&1); check "$?" "2" "a plain shell with no --by: no session, exit 2"
check "$(CLAUDE_CODE_SESSION_ID= "$LX/helm" charter --answer q6 docs/q.md D1 "B" --scope dock6 --by chs-6 >/dev/null 2>&1; echo $?)" "0" \
  "  a plain shell naming the session with --by: that session's transcript judges the words"
check "$(an q6 docs/q.md D1 "B" --scope dock6 --by chs-9 >/dev/null 2>&1; echo $?)" "2" "  a session naming another with --by: exit 2"
check "$(calls)" "3" "  only the two logins' and the plain shell's --by calls reached the yard"
out=$(CLAUDE_CODE_SESSION_ID=chs-6 PLANS_DIR="$T/yplans" HARNESS_HOST=yardhost REGATTA_CONFIG="$T/ycfg" "$LX/helm" charter --answer-here q6 docs/q.md D1 "A" --by chs-6 2>&1)
check "$?" "6" "a session on the yard typing the yard's half: its own words are judged there too"
has "$out" "not the owner's own words" "  refused alike"
: > "$T/ssh.calls"; : > "$ASK_CALLS"

echo "refusal 3: first answer wins — an item answered already, naming who and where"
out=$(an q6 docs/q.md D2 "B" --scope dock6 2>&1); check "$?" "6" "D2, answered in the doc on its branch: refused"
has "$out" "D2 is answered already, by Sam (Sam, chat, 2026-11-18), in docs/q.md on $BR" "  naming who answered and where"
has "$out" "the first answer stands" "  and that the first stands"
out=$(an q6 docs/q.md D3 "B" --scope dock6 2>&1); check "$?" "6" "D3, answered by the ship's record (an answered event after its relay): refused"
has "$out" "docs/q.md#D3 is answered already, by sam (ship q6's record" "  naming who, and the ship's record"
check "$(askn)" "0" "  ask never ran for an answered item"
check "$(an q6 docs/q.md D2 "B" --scope dock6 --json 2>/dev/null | python3 -c 'import json, sys; print([(r["verdict"], r["cause"]) for r in json.load(sys.stdin)])')" \
  "[('refused', 'answered')]" "  --json: refused, answered"
echo "  board then chat: the board's (or the page's) answer reaches the branch first; the charterer's comes second"
(cd "$T/work" && python3 - <<'PY'
import re
p = "docs/q.md"; s = open(p).read()
s = s.replace("- **D4 — Answered on the board**\n  - A — x\n  - B — y\n\n  Reversible: yes\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n",
              "- **D4 — Answered on the board**\n  - A — x\n  - B — y\n\n  Reversible: yes\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n  A\n")
open(p, "w").write(s)
PY
git -c user.name=boardwriter commit -q -am "Answer D4" && git push -q origin "$BR" 2>/dev/null)
out=$(an q6 docs/q.md D4 "B" --scope dock6 2>&1); check "$?" "6" "D4 answered on the board, then in chat: the chat answer is refused"
has "$out" "D4 is answered already, by a commit by boardwriter" "  naming the commit that answered it"
echo "  chat then chat: the run applied the charterer's answer; a second one is refused, naming the first"
(cd "$T/work" && python3 - <<'PY'
p = "docs/q.md"; s = open(p).read()
s = s.replace("  ➤ Recommended: A\n\n  ➤ Answer:\n", "  ➤ Recommended: A\n\n  ➤ Answer:\n  Relayed from sam (sam, chat, 2026-11-19): B\n", 1)
open(p, "w").write(s)
PY
git commit -q -am "Answer: D1 relayed from sam" && git push -q origin "$BR" 2>/dev/null)
out=$(an q6 docs/q.md D1 "B" --scope dock6 2>&1); check "$?" "6" "D1 answered by the first chat answer: a second is refused"
has "$out" "by sam (sam, chat, 2026-11-19)" "  naming the first answer's source"
check "$(askn)" "0" "  no ask ran"
relay q6 D1 "/elsewhere/wt/docs/q.md" "$CL" "$FL"
check "$(an q6 docs/q.md D1 "B" --scope dock6 >/dev/null 2>&1; echo $?)" "6" "  a relay of it again does not reopen an item the doc answers"
has "$(an q6 docs/q.md D4 "B" --scope dock6 2>&1)" "by a commit by boardwriter" "  a later commit to the doc (another item's answer) does not take the credit for D4's"

echo "the yard's other refusals and failures"
: > "$T/ssh.calls"; : > "$ASK_CALLS"
relay q6 D5 "/elsewhere/wt/docs/q.md" "$CL" "$FL"
out=$(an q6 docs/q.md D9 "B" --scope dock6 2>&1); check "$?" "6" "an item the ship holds no relay of: refused"
has "$out" "ship q6 holds no question docs/q.md D9" "  saying so"
out=$(an q6 docs/q.md D5 "B" --scope dock6 2>&1); check "$?" "0" "an item the doc does not hold: handed to ask (its run's apply judges it)"
has "$out" "the doc was not read here: docs/q.md on $BR holds no D5" "  saying the doc did not tell"
out=$(an qz docs/q.md D1 "B" --scope dock6 2>&1); check "$?" "6" "no such ship on the yard: refused"
has "$out" "no ship qz on the yard" "  saying so"
out=$(an g6 docs/q.md D1 "B" --scope dock6 2>&1); check "$?" "6" "a guarded repo's ship: refused, answer where its doc is"
has "$out" "is a guarded repo's" "  saying so"
: > "$ASK_CALLS"
relay q6 D8 "/elsewhere/wt/docs/q.md" "$T/no-clone" "$FL"
out=$(an q6 docs/q.md D8 "B" --scope dock6 2>&1); check "$?/$(askn)" "0/1" "the doc unread on the yard (no clone of its repo): handed to ask, whose run's apply keeps a first answer"
has "$out" "the doc was not read here: the doc's branch did not read from origin" "  saying the doc did not tell"
relay q6 D6 "/elsewhere/wt/docs/q.md" "$CL" "$FL"
out=$(STUB_ASK_RC=4 STUB_ASK_ERR="ask answer: a stale generation" an q6 docs/q.md D6 "B" --scope dock6 2>&1); check "$?" "6" "ask's lease refusal (exit 4): refused"
has "$out" "refused by the ship's lease — ask answer: a stale generation" "  its line passed on"
out=$(STUB_ASK_RC=1 STUB_ASK_ERR="ask: D6 is answered already (B); --force to overwrite" an q6 docs/q.md D6 "B" --scope dock6 2>&1); check "$?" "6" "ask's own answered-already (a race): refused"
out=$(STUB_ASK_RC=1 STUB_ASK_ERR="ask: no dispatch here" an q6 docs/q.md D6 "B" --scope dock6 2>&1); check "$?" "1" "any other ask failure: exit 1"
has "$out" "ask answer exited 1 — ask: no dispatch here" "  its line passed on"
out=$(STUB_ASK_OUT="not delivered (unreachable): the ship keeps the ask open" an q6 docs/q.md D6 "B" --scope dock6 2>&1)
check "$?" "1" "ask's --send-only road exits 0 having delivered nothing: an error, exit 1"
has "$out" "not delivered — the question stays open on ship q6" "  saying the question stays open"
out=$(STUB_SSH_DOWN=1 an q6 docs/q.md D6 "B" --scope dock6 2>&1); check "$?" "1" "ssh down: exit 1"
has "$out" "ssh did not reach the yard over yard-alias" "  saying so"
check "$(STUB_SSH_DOWN=1 an q6 docs/q.md D6 "B" --scope dock6 --json 2>/dev/null | python3 -c 'import json, sys; print([(r["verdict"], r["cause"]) for r in json.load(sys.stdin)])')" \
  "[('error', 'ssh')]" "  --json: error, ssh"

echo "the doc on the yard: the run's own worktree"
git -C "$CL" fetch -q origin "+refs/heads/$BR:refs/remotes/origin/$BR"
git -C "$CL" worktree add -q -b "$BR" "$T/wt" "origin/$BR" 2>/dev/null
relay q6 D7 "$T/wt/docs/q.md" "$CL" " --branch $BR --repo arepo --send-only"
relay q6 D2 "$T/wt/docs/q.md" "$CL" " --branch $BR --repo arepo"
: > "$ASK_CALLS"
out=$(an q6 docs/q.md D7 "B" --scope dock6 2>&1); check "$?" "0" "a relay whose doc is on the yard: handed to ask"
check "$(tail -1 "$ASK_CALLS" | python3 -c 'import json, sys; a = json.load(sys.stdin); print(a[1].endswith("/wt/docs/q.md"), "--send-only" in a)')" "True False" \
  "  with the run's own path, and no --send-only (the doc is here: ask's own roads judge it)"
out=$(an q6 docs/q.md D2 "B" --scope dock6 2>&1); check "$?" "6" "  answered in the worktree's commit: refused"
has "$out" "(the run's worktree on this host)" "  naming the worktree"
d5() { (cd "$T/work" && printf "$1" >> docs/q.md && git -c user.name=boardwriter commit -q -am "$2" && git push -q origin "$BR" 2>/dev/null); }
d5 '\n- **D5 — Answered on origin only**\n  - A — x\n  - B — y\n\n  Reversible: yes\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n' "D5, open"
git -C "$T/wt" pull -q --ff-only origin "$BR" 2>/dev/null
d5 '  A\n' "Answer D5"
relay q6 D5 "$T/wt/docs/q.md" "$CL" " --branch $BR --repo arepo"
: > "$ASK_CALLS"
out=$(an q6 docs/q.md D5 "B" --scope dock6 2>&1); check "$?/$(askn)" "6/0" "  the worktree is behind an origin that answers the item: refused before ask"
has "$out" "(origin, ahead of the run's worktree)" "  naming origin's copy"
git -C "$T/wt" checkout -q -b claude/x/other 2>/dev/null
out=$(an q6 docs/q.md D2 "B" --scope dock6 2>&1)
hasnt "$out" "the run's worktree" "  a checkout of another branch at the relay's path is not the run's: the branch on origin judges"
hasnt "$out" "Traceback" "  and judges it without a crash"
: > "$ASK_CALLS"
out=$(an q6 docs/q.md D7 "B" --scope dock6 2>&1); check "$?" "0" "  an open question whose old path is on another branch uses the remote reply road"
check "$(tail -1 "$ASK_CALLS" | python3 -c 'import json, sys; print("--send-only" in json.load(sys.stdin))')" "True" \
  "  ask never reads or writes the stale checkout's doc"
relay q6 D7 "$T/wt/docs/q.md" "$CL" ""
: > "$ASK_CALLS"
out=$(an q6 docs/q.md D7 "B" --scope dock6 2>&1); check "$?/$(askn)" "6/0" "  a stale checkout with no remote reply road is refused before ask"
has "$out" "not on the run's branch here" "  naming why the local doc cannot take the answer"

echo "usage"
: > "$T/ssh.calls"
for bad in "q6 docs/q.md X1 B" "q6 docs/q.md D1 ''" "../x docs/q.md D1 B"; do
  eval "an $bad --scope dock6" >/dev/null 2>&1; check "$?" "2" "  a usage error: --answer $bad"
done
an q6 docs/q.md D1 B --road mailbox >/dev/null 2>&1; check "$?" "2" "  --road does not go with --answer"
an q6 docs/q.md D1 "$(python3 -c 'print("x" * 2001)')" --scope dock6 >/dev/null 2>&1; check "$?" "2" "  an answer past 2,000 characters"
check "$(calls)" "0" "  no usage error reached the yard"
out=$(PLANS_DIR="$T/yplans" "$LX/helm" charter --answer-here q6 docs/q.md D1 B 2>&1); check "$?" "2" "--answer-here with no --by: exit 2"

echo "the pieces"
check "$(python3 - "$B" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import charterlib as c
print(c.reply_argv({"reply_flags": " --branch b --repo r --space p1 --to-account a --bogus x --mode dnd --needs mac --send-only"}, True))
print(c.reply_argv({"reply_flags": " --branch b --repo r"}, False), c.reply_argv({"reply_flags": " --to-account a"}, False),
      c.reply_argv({"reply_flags": "'unclosed"}, False), c.reply_argv({"reply_flags": " --branch"}, False))
print(c.reply_argv({"reply_flags": "--send-only --space p1"}, True), c.reply_argv({"reply_flags": "--send-only --space p1"}, False))
print(c.who_answered("Relayed from Sam (Sam's form, 2026-11-01): A", "/nowhere", "HEAD", "x.md"))
PY
)" "['--branch', 'b', '--repo', 'r', '--space', 'p1', '--to-account', 'a', '--mode', 'dnd', '--needs', 'mac']
['--branch', 'b', '--repo', 'r', '--send-only'] ['--to-account', 'a'] [] []
['--space', 'p1'] ['--space', 'p1', '--send-only']
Sam (Sam's form, 2026-11-01)" "reply_argv recomputes --send-only for this yard and keeps the other known flags; who_answered reads a relayed source"
check "$(python3 - "$B" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import charterlib as c
print("charter --answer PLAN DOC Dn" in c.hint(True), "charter --answer PLAN DOC Dn" in c.hint(False))
PY
)" "True True" "the join's hint tells the charterer how the owner's words answer a HAIL ask"

check "$(python3 - "$B" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import helm_render
k = ["y", "p1", "docs/a.md#D1"]
rows = [dict(kind="ask", plan="p1", key=k, **r) for r in (
    {"state": "rung", "via": "charterer", "pushed": 1}, {"state": "open", "issue": 41}, {"state": "withdrawn", "via": "charterer"},
    {"state": "closed", "issue": 41}, {"state": "rung", "via": "charterer", "pushed": 2}, {"state": "open", "issue": 57})]
print(helm_render.fired_rungs(rows))
PY
)" "{('p1', 'docs/a.md#D1'): ['charterer', 'github-issue #57']}" "fired_rungs walks the log in order: a question asked again names the rung fired since its withdrawal, and a closed issue is no longer named"

echo "the board: a ship's charterers, a question's rungs"
yh charter --join q6 --by chs-6 --from laptop6 --road mailbox >/dev/null
yh charter --join g6 --by chs-7 --from laptop6 >/dev/null
python3 - "$T/escalations.jsonl" <<'PY'
import json, sys, time
t = int(time.time())
rows = [
    {"t": t, "yard": "yardhost", "plan": "q6", "key": ["yardhost", "q6", "docs/q.md#D5"], "kind": "ask", "state": "rung", "via": "charterer", "pushed": t, "rung_of": "x"},
    {"t": t, "yard": "yardhost", "plan": "q6", "key": ["yardhost", "q6", "docs/q.md#D5"], "kind": "ask", "state": "rung", "via": "banner", "rung_of": "x"},
    {"t": t, "yard": "yardhost", "ekey": "x", "plan": "q6", "key": ["yardhost", "q6", "docs/q.md#D5"], "kind": "ask", "state": "open", "issue": 41},
    {"t": t, "yard": "yardhost", "plan": "q6", "key": ["yardhost", "q6", "docs/q.md#D6"], "kind": "ask", "state": "rung", "via": "charterer", "pushed": t, "rung_of": "y"},
    {"t": t, "yard": "yardhost", "plan": "q6", "key": ["yardhost", "q6", "docs/q.md#D6"], "kind": "ask", "state": "withdrawn", "via": "charterer", "rung_of": "y"},
    {"t": t, "yard": "yardhost", "plan": "g6", "key": ["yardhost", "g6", "docs/q.md#D1"], "kind": "ask", "state": "rung", "via": "charterer", "pushed": t, "guarded": True, "rung_of": "z"},
]
open(sys.argv[1], "w").write("torn\n" + "\n".join(json.dumps(r) for r in rows) + "\n")
PY
check "$(PLANS_DIR="$T/yplans" python3 - "$B" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import helm_render, helmlib
f = helm_render.fired_rungs()
print(sorted(f.items()))
st = helmlib.state("q6")
print(helm_render.charter_names(st), helm_render.charter_names(helmlib.state("g6")))
v = helm_render.plan_view(st)
cards = [c for c in helm_render.plan_cards(v, f) if c["kind"] == "ask"]
print(sorted((c["ref"], c.get("rungs")) for c in cards if c["ref"] in ("docs/q.md#D5", "docs/q.md#D6")))
PY
)" "[(('q6', 'docs/q.md#D5'), ['charterer', 'github-issue #41'])]
['chs-6@laptop6'] []
[('docs/q.md#D5', ['charterer', 'github-issue #41']), ('docs/q.md#D6', None)]" \
  "fired_rungs: a pushed rung and an open issue named, an unpushed rung not, a withdrawn one dropped, a guarded one never; a ship's charterer named, a guarded ship's not"
check "$(PLANS_DIR="$T/yplans" PLAN_HOST=yardhost python3 - "$B" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import helm_render
st = helm_render.overview_state()
rows = {r["id"]: (r["charterers"], r["charter_names"]) for r in st["timeline"]}
print(rows.get("q6"), rows.get("g6"))
cards = [c for col in st["columns"] for c in col["cards"] if c.get("kind") == "ask" and c.get("plan_id") == "q6" and c.get("rungs")]
print(len(cards) >= 1, all(c["rungs"] == ["charterer", "github-issue #41"] for c in cards))
a = dict(st); b = dict(st, timeline=[dict(r, charter_names=["chs-8@laptop6"]) if r["id"] == "q6" else r for r in st["timeline"]])
print(helm_render.board_sig(a) != helm_render.board_sig(b))
PY
)" "(1, ['chs-6@laptop6']) (1, [])
True True
True" "the board's state: each ship's charterer count and names (a guarded ship's counted only), a question's rungs on its card; a new charterer is a new version"
check "$(grep -c "rungsHTML(c)" "$B/board.js")/$(grep -c "Chartered by" "$B/board.js")/$(grep -c "chartered by ' + esc(chartersT(r))" "$B/board.js")" "4/1/1" \
  "board.js names the rungs on a decision's card (one this page cannot answer too) and a relayed ask's, and the charterers on a ship's page and its card"

echo "review regressions: temp creation, callable delivery and issue inventories"
if python3 - "$B" "$T" "$TD/test_answer.sh" <<'PY'
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

B, T, suite = map(Path, sys.argv[1:])
sys.path.insert(0, str(B.parent.parent / "regatta" / "tests"))
import own_config
own_config.own(T, "test_answer.sh")
sys.path.insert(0, str(B))
import helmlib
import helm_render

# Exercise only the temp setup, with a harmless rm and a scratch cwd even under the old broken setup.
source = suite.read_text()
setup = source[source.index("T=$(mktemp -d)"):source.index("fails=0")]
probe = T / "temp-failures"
probe.mkdir()
valid = probe / "valid"
valid.mkdir()
log = probe / "cleanup.log"
env = dict(os.environ, CLEANUP_LOG=str(log), PROBE_VALID=str(valid), PROBE_MISSING=str(probe / "missing"))
safe_rm = 'rm() { printf "%s\\n" "$*" >> "$CLEANUP_LOG"; }; '
for stub in ('mktemp() { return 1; }; ', 'mktemp() { return 0; }; ',
             'mktemp() { printf "%s" "$PROBE_MISSING"; }; ',
             'mktemp() { printf "%s" "$PROBE_VALID"; }; pwd() { return 1; }; '):
    r = subprocess.run(["bash", "-c", safe_rm + stub + setup], cwd=probe, env=env, capture_output=True, text=True)
    assert r.returncode != 0 and not log.exists(), (r.returncode, r.stderr)
r = subprocess.run(["bash", "-c", safe_rm + 'mktemp() { printf "%s" "$PROBE_VALID"; }; ' + setup],
                   cwd=probe, env=env, capture_output=True, text=True)
assert r.returncode == 0 and log.read_text().strip() == "-rf " + str(valid.resolve())
print("  ok   failed/empty mktemp, missing directory and failed resolution install no cleanup; success cleans only its directory")

a = helmlib._common().load_source("answer_script_tool", str(B / "ask"))
repo = T / "work"
doc = repo / "docs" / "script.md"
doc.write_text("# Script\n\n## Decisions\n\n- **D1 — Pick**\n  - A — left\n  - B — right\n\n"
               "  Reversible: yes\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n")
branch = a.git(repo, "symbolic-ref", "-q", "--short", "HEAD")
def args(**kw):
    return SimpleNamespace(**dict(dict(doc=str(doc), item="D1", text="B", frm="sam", source="sam, chat", plan="q6",
        task="work", gen=None, to="run-1", to_account=None, space=None, branch=branch, repo="arepo", mode="dnd",
        needs=None, dry_run=False, no_send=False, send_only=False, force=False, no_commit=False, pick=None, script=True), **kw))

# Keep the actual answer routing, local pending writer and remote sender; isolate unrelated policy and run discovery.
with contextlib.ExitStack() as stack:
    for name in ("lease_refusal", "owner_route_refusal", "ask_mode_refusal", "nopick_line_refusal",
                 "nopick_answer_refusal", "relay_item_refusal", "relayed_no_refusal"):
        stack.enter_context(patch.object(a, name, return_value=None))
    stack.enter_context(patch.object(a, "item_open", return_value=True))
    stack.enter_context(patch.object(a, "resume_guarded", return_value=False))
    stack.enter_context(patch.object(a, "held_by_other", return_value="run-1"))
    stack.enter_context(patch.object(a, "asker_at_work", return_value="run-1"))
    worker = stack.enter_context(patch.object(a, "run_record", return_value=None))
    resume = stack.enter_context(patch.object(a, "resume", side_effect=AssertionError("local answer must stay pending")))
    stack.enter_context(patch.object(a, "log_answer"))
    stack.enter_context(patch.object(a, "note_answered"))
    record = stack.enter_context(patch.object(a, "plan_answered"))
    stack.enter_context(patch.object(a.helmlib, "_guarded_repo", return_value=False))
    stack.enter_context(patch.object(a.asklib, "registry", return_value={"name": "worker", "pid": 42,
        "status": "busy", "messagingSocketPath": "unused"}))
    stack.enter_context(patch.object(a.asklib, "pid_alive", return_value=True))
    stack.enter_context(patch.object(a.asklib, "account_home", return_value="/same-account"))
    stack.enter_context(patch.object(a.asklib, "own_account", return_value="/same-account"))
    assert a.answer_road(args(script=False))[0] == "sendmessage", "control: the same-login model road exists"
    assert a.answer_road(args())[0] is None, "a script cannot perform that model call"
    worker.return_value = {"session": "run-1", "branch": branch}
    resume.side_effect, resume.return_value = None, 0
    with contextlib.redirect_stdout(io.StringIO()):
        assert a.cmd_answer(args()) == 0
    resume.assert_called_once()
    record.assert_not_called()
    assert not a.pending_file(repo).exists(), "a worker needs the resume/outbox road, not passive pending"
    worker.return_value = None
    resume.reset_mock()
    resume.side_effect = AssertionError("a typed holder must stay pending")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        assert a.cmd_answer(args()) == 0
    pending = [json.loads(line) for line in a.pending_file(repo).read_text().splitlines()]
    assert any(row.get("rel") == "docs/script.md" and row.get("item") == "D1" and row.get("line", "").endswith(": B")
               for row in pending), pending
    assert "answer waits" in out.getvalue() and "call SendMessage" not in out.getvalue()
    resume.assert_not_called()
    record.assert_called_once()
    print("  ok   scripts resume dispatched workers without a callable road; only typed holders keep passive pending answers")

    record.reset_mock()
    remote = args(doc="/elsewhere/wt/docs/q.md", branch=None, send_only=True)
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            a.cmd_answer(remote)
        except SystemExit as e:
            assert "nothing listens" in str(e), e
        else:
            raise AssertionError("a script with no callable remote transport must refuse")
    record.assert_not_called()
    print("  ok   remote SendMessage-only availability leaves the ship unanswered")

    talk = SimpleNamespace(available=lambda ctx: (True, "ready"), send=Mock(return_value=("sent", "receipt")))
    with patch.dict(a.asklib.BACKENDS, talk=talk), contextlib.redirect_stdout(io.StringIO()):
        assert a.cmd_answer(args(doc=remote.doc, branch=None, send_only=True, space="p1")) == 0
    talk.send.assert_called_once()
    record.assert_called_once()
    record.reset_mock()
    talk.send.return_value = ("unreachable", "refused")
    with patch.dict(a.asklib.BACKENDS, talk=talk), contextlib.redirect_stdout(io.StringIO()) as out:
        assert a.cmd_answer(args(doc=remote.doc, branch=None, send_only=True, space="p1")) == 0
    assert "not delivered (unreachable)" in out.getvalue()
    record.assert_not_called()
    print("  ok   callable Talk delivery records an answer only after success; a failed delivery keeps it open")

with patch.object(a, "cmd_answer", return_value=0) as command:
    assert a.main(["answer", str(doc), "D1", "B", "--from", "sam", "--script"]) == 0
    assert command.call_args.args[0].script is True

import charterlib as c
events = [{"task": "nested", "session": "s-nested", "ask": "docs/q.md#D1"},
          {"task": "root", "session": "s-root", "ask": "q.md#D1"}]
with patch.object(c.helmlib, "events", return_value=events):
    assert c.relay_of("q6", "docs/q.md", "D1")[1]["task"] == "nested"
    assert c.relay_of("q6", "other/docs/q.md", "D1") == (None, None)
    assert c.relay_of("q6", "/run/docs/q.md", "D1")[1]["task"] == "nested"
escalated = events + [{"task": "nested", "ask": "docs/q.md#D1", "escalated": True, "plan": "q6",
                       "via": "helm skipper --escalate"}]
with patch.object(c.helmlib, "events", return_value=escalated):
    assert c.relay_of("q6", "docs/q.md", "D1") == (0, events[0])   # the skipper's escalation is no relay
p = a.pending_file(repo)
p.parent.mkdir(parents=True, exist_ok=True)
torn = json.dumps({"item": "D9", "rel": "docs/q.md", "line": "A", "from": "sam", "source": "sam, chat"},
                  ensure_ascii=False).encode() + b"\n" + "{\"line\": \"—".encode()[:-1]
(p.parent / (a.BATCH_PREFIX + "torn")).write_bytes(torn)
try:
    assert a.pending_answer(repo, "docs/q.md", "D8") is None   # a batch cut mid-character reads as apply reads it
finally:
    (p.parent / (a.BATCH_PREFIX + "torn")).unlink()
with patch.object(c, "worktree_here", return_value=None), patch.object(c, "clone_of", return_value=repo):
    with patch.object(c, "_git", side_effect=lambda top, *av, **kw: None if av[0] == "fetch" else "cached answer") as git:
        assert c.doc_read({"repo": str(repo)}, {"branch": branch}, "docs/q.md") is None
        assert [call.args[1] for call in git.call_args_list] == ["fetch"]
    with patch.object(c, "_git", side_effect=lambda top, *av, **kw: "" if av[0] == "fetch" else "fresh doc"):
        assert c.doc_read({"repo": str(repo)}, {"branch": branch}, "docs/q.md")[3] == "fresh doc"
print("  ok   exact relay paths win; relative suffixes do not match; a failed fetch never reads a cached answer")

# Real git history: identical letters in other items and a title edit must not steal provenance.
history = repo / "docs" / "provenance.md"
history.write_text(doc.read_text().replace("➤ Answer:\n", "➤ Answer:\n  A\n"))
a.git(repo, "add", "docs/provenance.md")
a.git(repo, "-c", "user.name=first-writer", "commit", "-m", "Introduce D1 answer")
history.write_text(history.read_text() + "\n- **D2 — Another**\n  - A — x\n  - B — y\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n  A\n")
a.git(repo, "-c", "user.name=other-writer", "commit", "-am", "Introduce another item with A")
history.write_text(history.read_text().replace("D1 — Pick", "D1 — Title changed"))
a.git(repo, "-c", "user.name=title-writer", "commit", "-am", "Rename D1")
who = c.who_answered("A", repo, "HEAD", "docs/provenance.md", "D1")
assert "first-writer" in who and "other-writer" not in who and "title-writer" not in who, who
print("  ok   answer provenance follows the specific item's Answer block through real commits")

# Actual board intake, charter refusal and apply share a reservation, including while apply has rotated its file.
k = a.memo()
open_doc = doc.read_text()
with contextlib.ExitStack() as stack:
    for name in ("lease_refusal", "ask_mode_refusal", "nopick_line_refusal", "nopick_answer_refusal", "relay_item_refusal"):
        stack.enter_context(patch.object(a, name, return_value=None))
    stack.enter_context(patch.object(a, "held_by_other", return_value="typed-holder"))
    stack.enter_context(patch.object(a, "log_answer"))
    stack.enter_context(patch.object(a, "plan_answered"))
    stack.enter_context(patch.object(a, "board_event_on_origin", return_value=lambda event: False))
    stack.enter_context(patch.object(helm_render, "_ask_mod", return_value=a))
    stack.enter_context(patch.object(helm_render, "_board_events_on", return_value={}))
    stack.enter_context(patch.object(helm_render, "_hail_holder", return_value="test pointer"))
    for order in ("board-first", "charter-first"):
        rel = "docs/reserve-%s.md" % order
        path = repo / rel
        path.write_text(open_doc)
        a.git(repo, "add", rel)
        a.git(repo, "commit", "-m", "Open reservation fixture")
        doc_key = "arepo@%s:%s" % (branch, rel)
        _, fields = helmlib.doc_decisions(k, open_doc, {"D1"})
        state = {"receipts": {}, "drained": {}}
        def board(eid, val):
            env = {"id": eid, "kind": "answer", "key": doc_key + "#D1", "hash": fields["D1"]["hash"], "text": val}
            helm_render._drain_held_worktree(repo, {"session": "typed-holder"}, doc_key,
                [(env, True, "sam", "arepo", branch, rel, "D1")], state, 1000)
            return state["receipts"][eid]
        if order == "board-first":
            assert board(order + "-a", "A")["state"] == "pending"
        else:
            with contextlib.redirect_stdout(io.StringIO()):
                assert a.cmd_answer(args(doc=str(path), text="A", branch=None)) == 0
        # A row in a rotated batch still reserves the item until apply has consumed it.
        with a.pending_lock(repo) as p:
            p.rename(p.parent / (a.BATCH_PREFIX + order))
        if order == "charter-first":
            refused = board(order + "-b", "B")
            assert refused["state"] == "refused" and "answered already" in refused["why"], refused
        else:
            # The charter's own preflight must see a board reservation even when HELM_ASK is a stand-in.
            with patch.dict(os.environ, PLANS_DIR=str(T / "yplans")):
                c.helmlib.append_event("q6", {"task": "work", "ask": rel + "#D1", "doc": str(path), "repo": str(repo),
                    "session": "run-1", "reply_flags": " --branch %s --repo arepo" % branch})
                rc, receipt = c.answer_here("q6", rel, "D1", "B", "chs-6")
            assert rc == c.REFUSED and receipt["cause"] == "answered" and "pending" in receipt["why"], receipt
            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    a.cmd_answer(args(doc=str(path), text="B", branch=None))
                except SystemExit as e:
                    assert "answered already" in str(e)
                else:
                    raise AssertionError("the pending board answer must also refuse direct charter intake")
        # A legacy replay cannot outrank the accepted reservation just by carrying a later timestamp.
        a.add_pending(repo, rel, "D1", "Relayed from sam (sam, chat, 2026-12-10): B", "sam", t=9999999999)
        with patch.object(a, "write_answer", side_effect=OSError("fixture write failure")), contextlib.redirect_stdout(io.StringIO()):
            assert a.apply_pending(SimpleNamespace(no_commit=True), repo) == 0
        assert a.pending_answer(repo, rel, "D1").get("first") is True, "failed apply must retain the reservation"
        with contextlib.redirect_stdout(io.StringIO()):
            assert a.apply_pending(SimpleNamespace(no_commit=True), repo) == 0
        applied = next(i for i in k.parse(path.read_text())[1] if i["id"] == "D1")["answer"]
        assert applied.strip().endswith(": A"), (order, applied)
print("  ok   both channel orders reserve A, refuse B across rotated batches, retain the reservation on retry, and apply only A")

key = ["y", "p1", "docs/a.md#D1"]
def row(**fields):
    return dict(kind="ask", plan="p1", key=key, **fields)
rows = [row(state="rung", via="charterer", pushed=1), row(state="open", issue=41),
        row(state="class-changed", issue=57, was=41, was_open=True, also=[33])]
def names():
    return helm_render.fired_rungs(rows)[("p1", key[2])]
assert names() == ["charterer", "github-issue #57", "github-issue #41", "github-issue #33"]
rows.append(row(state="class-changed", issue=57, was=41, also=[33]))
assert names() == ["charterer", "github-issue #57", "github-issue #33"]
rows.append(row(state="class-changed", issue=57, was=41))
assert names() == ["charterer", "github-issue #57"]
rows.append(row(state="closed", issue=57, close_failed=True, close_failed_issues=[33]))
assert names() == ["charterer", "github-issue #33"]
rows.append(row(state="closed", issue=57))
assert names() == ["charterer"]
print("  ok   class changes retain failed predecessor closes, drop successful closes, and keep only failed final closes")

# A re-asked question: a channel that cannot withdraw leaves no row, so a rung row's asking starts the names again.
asked = [row(state="rung", via="banner", pushed=1, asking=1), row(state="open", issue=41),
         row(state="rung", via="charterer", pushed=100, asking=100)]
assert helm_render.fired_rungs(asked)[("p1", key[2])] == ["github-issue #41", "charterer"]
legacy = [row(state="rung", via="banner", pushed=1), row(state="rung", via="charterer", pushed=100)]
assert helm_render.fired_rungs(legacy)[("p1", key[2])] == ["banner", "charterer"]
print("  ok   a rung row of a new asking drops the old asking's rungs, issue names kept; rows with no asking keep them")

# A batch an apply unlinks between the glob and its stat is gone, never an error.
pb = T / "vanished-batch"
pb.mkdir()
for n in ("1", "2"):
    (pb / (a.BATCH_PREFIX + n)).write_text("")
real_stat = Path.stat
def gone(self, *av, **kw):
    if self.name == a.BATCH_PREFIX + "1":
        raise FileNotFoundError(str(self))
    return real_stat(self, *av, **kw)
with patch.object(Path, "stat", gone):
    assert [x.name for x in a.pending_batches(pb / "pending-answers.jsonl")] == [a.BATCH_PREFIX + "2"]
print("  ok   pending_batches skips a batch unlinked between its glob and its stat")

# The same board event drained again on another day is this answer, not a second one; another event is refused.
rel = "docs/replay.md"
(repo / rel).write_text(open_doc)
a.git(repo, "add", rel)
a.git(repo, "commit", "-m", "Open replay fixture")
a.add_pending(repo, rel, "D1", "Relayed from sam (sam, board, 2026-12-10): A", "sam", event="E1", first=True)
a.add_pending(repo, rel, "D1", "Relayed from sam (sam, board, 2026-12-11): A", "sam", event="E1", first=True)
rows_here = [json.loads(x) for x in a.pending_file(repo).read_text().splitlines()]
assert sum(1 for x in rows_here if x.get("rel") == rel) == 1, rows_here
try:
    a.add_pending(repo, rel, "D1", "Relayed from sam (sam, board, 2026-12-11): B", "sam", event="E2", first=True)
except a.PendingAnswered:
    pass
else:
    raise AssertionError("another board event must still be refused")
print("  ok   a board event replayed after midnight keeps its one reserved row; another event is refused")

# --force into a held worktree with a reservation pending is refused, never accepted and dropped at apply.
with contextlib.ExitStack() as stack:
    for name in ("lease_refusal", "ask_mode_refusal", "nopick_line_refusal", "nopick_answer_refusal", "relay_item_refusal"):
        stack.enter_context(patch.object(a, name, return_value=None))
    stack.enter_context(patch.object(a, "held_by_other", return_value="typed-holder"))
    stack.enter_context(patch.object(a, "log_answer"))
    record = stack.enter_context(patch.object(a, "plan_answered"))
    before = a.pending_file(repo).read_text()
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            a.cmd_answer(args(doc=str(repo / rel), text="B", branch=None, force=True))
        except SystemExit as e:
            assert "--force cannot outrank it" in str(e), e
        else:
            raise AssertionError("--force under a pending reservation must refuse")
    assert a.pending_file(repo).read_text() == before
    record.assert_not_called()
    # an unreserved owner row (an earlier --force) is outranked by a newer one at apply: a correction is taken
    frel = "docs/forced.md"
    (repo / frel).write_text(open_doc)
    a.git(repo, "add", frel)
    a.git(repo, "commit", "-m", "Open forced fixture")
    a.add_pending(repo, frel, "D1", "Relayed from sam (sam, chat, 2026-12-10): A", "sam")
    stack.enter_context(patch.object(a, "answer_road", return_value=(None, "no road in this case")))
    with contextlib.redirect_stdout(io.StringIO()):
        assert a.cmd_answer(args(doc=str(repo / frel), text="B", branch=None, force=True)) == 0
    forced = [json.loads(x) for x in a.pending_file(repo).read_text().splitlines()]
    assert [x["line"][-1] for x in forced if x.get("rel") == frel] == ["A", "B"], forced
print("  ok   --force under a pending reservation refuses and writes no row; over an unreserved row it is taken")

# VS Code prepends its context blocks to what the owner typed: the owner's words are what is left.
def human(content):
    return {"type": "user", "origin": {"kind": "human"}, "message": {"content": content}}
ide = "<ide_opened_file>The user opened the file /x/docs/q.md in the IDE.</ide_opened_file>"
assert c.message_texts(human([{"type": "text", "text": ide}, {"type": "text", "text": "B, keep it small"}])) == ["B, keep it small"]
assert c.message_texts(human("<ide_selection>lines 3-4\nof q.md</ide_selection>\nC")) == ["C"]
assert c.message_texts(human([{"type": "text", "text": ide}])) == []
assert c.message_texts(human("<task-notification>x</task-notification>")) == []
print("  ok   the IDE's opened-file and selection blocks are context, never the owner's words; an IDE block alone is none")

# A chat answer waiting in the yard's resume outbox refuses the next charter answer: its resume would drop the first.
cache = T / "ask-cache"
cache.mkdir()
with patch.object(helmlib, "ask_cache_dir", return_value=cache), patch.dict(os.environ, PLANS_DIR=str(T / "yplans")):
    orel = "docs/outbox.md"
    owner_row = {"t": 100, "branch": branch, "repo": str(repo), "rel": orel, "item": "D1",
                 "line": "Relayed from sam (sam, chat, 2026-12-10): A", "from": "sam", "unattended": False}
    here = [str(repo)]
    a.write_resume_outbox([dict(owner_row, unattended=True), dict(owner_row, item="D2")])
    assert c.outbox_answer("q6", {"branch": branch}, orel, "D1", here) is None, "a stamped row and another item hold nothing"
    held = {"plan": "q6", "event": {"answered": "docs/other.md#D1"}}
    a.write_resume_outbox([dict(owner_row, rel="docs/other.md", answered=held), dict(owner_row, repo=str(T / "sibling"))])
    assert c.outbox_answer("q6", {"branch": branch}, orel, "D1", here) is None, \
        "another doc's D1 on the ship, and a sibling repo's same branch and doc, hold nothing"
    a.write_resume_outbox([dict(owner_row, rel="/elsewhere/wt/" + orel, answered=dict(held, event={"answered": orel + "#D1"}))])
    assert c.outbox_answer("q6", {"branch": branch}, orel, "D1", here) is not None, "the ship's own event names it"
    a.write_resume_outbox([owner_row])
    assert c.outbox_answer("q6", {"branch": branch}, orel, "D1", here)["line"] == owner_row["line"]
    assert c.outbox_answer("q6", {"branch": "claude/other"}, orel, "D1", here) is None
    c.helmlib.append_event("q6", {"task": "work", "ask": orel + "#D1", "doc": "/elsewhere/wt/" + orel, "repo": str(repo),
        "session": "run-1", "reply_flags": " --branch %s --repo arepo" % branch})
    with patch.object(c, "ask_argv", return_value=["false"]):
        rc, receipt = c.answer_here("q6", orel, "D1", "B", "chs-6")
    assert rc == c.REFUSED and receipt["cause"] == "answered" and "resume outbox" in receipt["why"] \
        and orel in receipt["why"], receipt
print("  ok   a chat answer waiting in the resume outbox refuses the next charter answer before ask runs; only its own doc, item and repo")
PY
then echo "  ok   review regressions passed"
else fails=$((fails+1)); echo "  FAIL review regressions"
fi

[ "$fails" -eq 0 ] && echo "all passed" || echo "$fails failed"
exit $(( fails > 0 ))
