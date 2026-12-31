#!/usr/bin/env bash
# Tests for bin/interruptions and hooks/attention.py — fixture transcripts, logs and repos under a
# scratch HOME. No network, no model.            bash modules/plumb/tests/interruptions.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/; hooks/ beside it holds attention.py
T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
# no registry unless a case names one: the Mac's own would fence the fixtures' path-less relay rows
export CLAUDE_REPOS_JSON="$T/no-repos.json"
fails=0

# A config dir of its own: the owner the closing lines address is the fixture's (Sam), and no overlay
# is named, so the core and every peer come from this checkout (the public twin runs it the same).
export REGATTA_CONFIG="$T/config"; mkdir -p "$T/config/regatta"; echo Sam > "$T/config/regatta/owner"
export HOME="$T/home"
export ACCOUNTS_FILE="$T/no-registry.json"   # the readers default to the live config dir's registry since 2026-10-22: never read it here
P="$HOME/projects"
export INTERRUPTIONS_SOURCES="$P/transcripts:$T/live"
export ATTENTION_LOG_DIR="$T/logs/attention"
export INTERRUPTIONS_OUTBOX="$T/outbox"
export INTERRUPTIONS_RUNS="$T/runs"   # bin/dispatch's run records: one names seed-run-0002
mkdir -p "$T/runs"; echo '{"session": "seed-run-0002"}' > "$T/runs/r.json"; echo 'not json' > "$T/runs/bad.json"
export INTERRUPTIONS_LOGINS=""      # the default login only: $HOME/.claude.json
unset CLAUDE_CONFIG_DIR CLAUDE_UNATTENDED REGATTA_UNATTENDED
mkdir -p "$P/transcripts/harbor" "$T/live/-x" "$T/outbox"
NOW=$(python3 -c 'import datetime as d; print(d.datetime.now(d.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))')
OLD=2020-01-01T00:00:00.000Z
j() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }
# keel is a peer two cases read (paste-paths' block_reason, the memo parser); a copy without it (the
# public twin while keel is private) skips those two in one line each
KEEL=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common; print(common.tool("keel") or "")' "$B/../lib")

echo "the hook"
out=$(echo '{"hook_event_name":"PermissionRequest","tool_name":"Bash","tool_input":{"command":"make deploy"},"session_id":"s3ss10n-id","cwd":"'"$P"'/harbor"}' \
  | python3 "$B/../hooks/attention.py"); rc=$?
check "$out|$rc" "|0" "PermissionRequest: prints nothing (stdout would answer the dialog), exits 0"
uout=$(echo '{"hook_event_name":"PermissionRequest","tool_name":"Bash","tool_input":{"command":"cp /cfg/.claude-acct-a/projects/x/tool-results/f.pdf /tmp/f.pdf"},"session_id":"u-sess","agent_id":"a2b2e92a","agent_type":"principal-architect","cwd":"'"$P"'/harbor"}' \
  | CLAUDE_UNATTENDED=dispatch python3 "$B/../hooks/attention.py"); urc=$?
check "$(echo "$uout" | j 'd["hookSpecificOutput"]["hookEventName"], d["hookSpecificOutput"]["decision"]["behavior"], d["hookSpecificOutput"]["decision"]["message"]')|$urc" \
  "PermissionRequest deny refused: unattended run, no one to approve; take another road|0" \
  "PermissionRequest in an unattended run (subagent included): denied with the unattended reason, exits 0"
uout2=$(echo '{"hook_event_name":"PermissionRequest","tool_name":"Bash","tool_input":{"command":"cp /a /b"},"session_id":"u-sess","cwd":"'"$P"'/harbor"}' \
  | REGATTA_UNATTENDED=dispatch python3 "$B/../hooks/attention.py")
check "$(echo "$uout2" | j 'd["hookSpecificOutput"]["decision"]["behavior"], d["hookSpecificOutput"]["decision"]["message"]')" \
  "deny refused: unattended run, no one to approve; take another road" \
  "  REGATTA_UNATTENDED alone: denied the same way"
wout=$(echo '{"hook_event_name":"PermissionRequest","tool_name":"EnterWorktree","tool_input":{},"session_id":"u-sess","cwd":"'"$P"'/harbor"}' \
  | CLAUDE_UNATTENDED=dispatch python3 "$B/../hooks/attention.py")
check "$wout" "" "  unattended EnterWorktree with no path: silent in attention.py so worktree_allow.py's allow stands"
# rows N FILE…: wait for N rows (an unattended refusal's is written by a child, after the hook ended)
rows() { local n="$1" i=0; shift; while [ "$(cat "$@" 2>/dev/null | wc -l)" -lt "$n" ] && [ $i -lt 300 ]; do sleep 0.1; i=$((i + 1)); done; }
rows 4 "$ATTENTION_LOG_DIR/$(date +%Y-%m).jsonl"; rm -f "$ATTENTION_LOG_DIR"/*.jsonl
out=$(echo '{"hook_event_name":"PermissionRequest","tool_name":"Bash","tool_input":{"command":"make deploy"},"session_id":"s3ss10n-id","cwd":"'"$P"'/harbor"}' \
  | python3 "$B/../hooks/attention.py")
echo 'not json' | python3 "$B/../hooks/attention.py"; check "$?" "0" "garbage on stdin: still exit 0"
L=$(cat "$ATTENTION_LOG_DIR"/*.jsonl)
check "$(echo "$L" | wc -l | tr -d ' ')" "1" "one line logged, none for the garbage"
check "$(echo "$L" | j 'd["event"], d["tool"], d["detail"], d["session"]')" "PermissionRequest Bash make deploy s3ss10n-" "the line carries the event, tool, command and session"
python3 -c "import sys; sys.path.insert(0, '$B/../hooks'); import attention as a; print(a.record('Relay', 'answered', detail='which branch?', session='runabcdef99', cwd='$P/bakery'))" > /dev/null
for e in '"Notification","notification_type":"idle_prompt","message":"Claude is waiting for your input"' \
         '"Notification","notification_type":"permission_prompt","message":"Claude needs your permission to use Bash"' \
         '"Notification","notification_type":"elicitation_dialog","message":"MCP server asks for a token"' \
         '"PermissionRequest","tool_name":"AskUserQuestion","tool_input":{}'; do
  echo "{\"hook_event_name\":$e,\"session_id\":\"s3ss10n-id\",\"cwd\":\"$P/harbor\"}" | python3 "$B/../hooks/attention.py"
done
python3 -c "import sys; sys.path.insert(0, '$B/../hooks'); import attention as a; a.record('Relay', 'escalated', detail='merge now?', session='runabcdef99', cwd='$P/bakery')"
# the Stop gate's shown corrections (keel's paste-paths gate_record): only the four accepted labels count
python3 -c "import sys; sys.path.insert(0, '$B/../hooks'); import attention as a; [a.record('StopGate', t, k, d, 'gatesess01', '$P/household') for t, k, d in (('manager', '', ''), ('deliverable', 'doc', 'leaked-detail'), ('paste', 'dispatch', ''), ('nope', 'x', ''), ('deliverable', 'other', ''), ('manager', 'extra', ''), ('deliverable:doc', '', ''))]"

# sessionpipe's outbox: a session the hook never logged (counted), the hook's own session (a copy, not counted)
python3 - "$T/outbox/s.jsonl" <<'EOF'
import json, sys, datetime as d
early = (d.datetime.now(d.timezone.utc) - d.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
late = (d.datetime.now(d.timezone.utc) + d.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
def ev(t, tool, sid="outboxsession"):
    return {"type": "attention.needed", "time": t, "harness": {"event": "PermissionRequest"},
            "session": {"cwd": "~/projects/household", "id": sid},
            "data": {"kind": "permission", "tool": tool, "message": tool + " x"}}
with open(sys.argv[1], "w") as f:
    # the late Bash is the hook's own session (s3ss10n-id): the log has it, the outbox row is a copy;
    # EnterWorktree is answered by hooks/worktree_allow.py, so no dialog was shown
    for e in (ev(early, "mcp__chrome__navigate"), ev(early, "AskUserQuestion"), ev(late, "Bash", "s3ss10n-id"),
              ev(early, "EnterWorktree")):
        f.write(json.dumps(e) + "\n")
EOF

# One session: a call with four questions (recommended, other option, free text, multiSelect with a
# comma in a label), a call with no pick offered, a declined call, an old call outside 7 days, and
# replies that hand work over or only mention doing so.
python3 - "$P/transcripts/harbor/s1.jsonl" "$NOW" "$OLD" "$P" <<'EOF'
import json, sys
path, now, old, projects = sys.argv[1:]
W = "SAM, THIS SESSION IS WAITING FOR YOU — "
F = "`" * 3
def opt(*ls): return [{"label": l, "description": ""} for l in ls]
def use(tid, qs, ts):
    return {"timestamp": ts, "cwd": projects + "/harbor/.claude/worktrees/x", "sessionId": "abcdef1234",
            "message": {"content": [{"type": "tool_use", "id": tid, "name": "AskUserQuestion", "input": {"questions": qs}}]}}
def res(tid, answers):
    return {"timestamp": now, "toolUseResult": {"answers": answers},
            "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "answered"}]}}
n = [0]
def say(text):
    n[0] += 1
    return {"type": "assistant", "uuid": "u%d" % n[0], "timestamp": now, "cwd": projects + "/harbor", "sessionId": "abcdef1234",
            "message": {"id": "m%d" % n[0], "content": [{"type": "text", "text": text}]}}
def stop(text):
    n[0] += 1
    return {"type": "user", "isMeta": True, "uuid": "h%d" % n[0], "timestamp": now, "cwd": projects + "/harbor",
            "sessionId": "abcdef1234", "message": {"role": "user", "content": "Stop hook feedback:\n" + text}}
q = [{"question": "Q-rec", "options": opt("A (Recommended)", "B")},
     {"question": "Q-other", "options": opt("A (Recommended)", "B")},
     {"question": "Q-free", "options": opt("A (Recommended)", "B")},
     {"question": "Q-multi", "multiSelect": True, "options": opt("x, y (Recommended)", "z (Recommended)", "w")}]
rows = [use("t1", q, now),
        res("t1", {"Q-rec": "A (Recommended)", "Q-other": "B", "Q-free": "Do it yourself, don't ask", "Q-multi": "x, y (Recommended), z (Recommended)"}),
        use("t2", [{"question": "Q-unranked", "options": opt("A", "B")}], now),
        res("t2", {"Q-unranked": "B"}),
        use("t3", [{"question": "Q-declined", "options": opt("A (Recommended)", "B")}], now),
        {"timestamp": now, "message": {"content": [{"type": "tool_result", "tool_use_id": "t3", "is_error": True, "content": "rejected"}]}},
        use("t4", [{"question": "Q-old", "options": opt("A (Recommended)")}], old),
        res("t4", {"Q-old": "A (Recommended)"}),
        say("## Do this now\n\n" + F + "bash\ngit push origin v1\n" + F + "\n\nThen I watch it.\n\n" + W + "push the tag."),
        say("**Do this now**\n\n" + F + "\nclaude auth login\n" + F + "\n\n" + W + "run it as the work account."),
        say("Done here.\n\n" + W + "accept the invite on GitHub, then say go."),
        say("Answers wanted.\n\n" + W + "D2 and D3 in the doc."),
        say("Put the command in a Do this now block next time.\n\nSAM, THIS SESSION IS DONE — CLOSE THIS TAB."),
        say("The work login is fine.\n\n" + W + "say go to land it."),
        say("**Do this now**\n\n" + F + "\n/Users/x/projects/overlay/bin/autofinish-run /Users/x/projects/r/.claude/worktrees/t\n" + F
            + "\n\n\u26a0 step 4 \u2014 one open item.\n\n" + W + "settle D1, then run the line."),
        say("Stopped.\n\n" + W + "open a fresh Terminal window on household and pick it up."),
        stop("Before stopping, fix these in your reply (x) and resend it: bare PR number: PR #2"),
        say("Stopped, again.\n\n" + W + "open a fresh Terminal window on household and pick it up."),
        stop("Before stopping, fix these in your reply (x). Your reply is already on screen, so do not resend it: send only the lines"),
        stop("Talk: start the listener first"),
        {"type": "user", "uuid": "lander", "timestamp": now, "cwd": projects + "/harbor", "sessionId": "unatt0001",
         "message": {"content": "<command-name>/finish</command-name>\n<command-args>claude/x --unattended</command-args>"}},
        dict(stop("Before stopping, fix these in your reply (x) and resend it: bare PR number"), sessionId="unatt0001"),
        dict(stop("Before stopping, fix these in your reply (x) and resend it: bare PR number"), sessionId="seed-run-0002"),
        {"type": "user", "isMeta": True, "uuid": "skill1", "timestamp": now, "cwd": projects + "/harbor", "sessionId": "abcdef1234",
         "message": {"content": "Base directory for this skill: /x — Stop hook feedback: quoted, not a block"}}]
with open(path, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
EOF
# a fork in a live login dir copies the same records: counted once
cp "$P/transcripts/harbor/s1.jsonl" "$T/live/-x/fork.jsonl"
# trust: two repos, one trusted
mkdir -p "$P/harbor" "$P/household"; git -C "$P/harbor" init -q; git -C "$P/household" init -q
echo '{"projects": {"'"$P"'": {"hasTrustDialogAccepted": true}, "'"$P"'/harbor": {"hasTrustDialogAccepted": true}}}' > "$HOME/.claude.json"

J=$("$B/interruptions" --days 7 --no-memo --json --list all)
k() { echo "$J" | python3 -c "import json,sys; d=json.load(sys.stdin); print(' '.join(r['kind'] for r in sorted(d['rows'], key=lambda r: r['question']) if r['channel']==sys.argv[2] and r['question'].startswith(sys.argv[1])))" "$1" "${2:-ask}"; }
n() { echo "$J" | j "d['channels']['$1']['n']"; }

echo "ask channel"
check "$(n ask)" "6" "six questions in the window; the fork's copies and the 2020 call are not counted"
check "$(k Q-rec)" "recommended" "the recommended label: predictable"
check "$(k Q-other)" "other-option" "another listed option"
check "$(k Q-free)" "free-text" "the owner's own words"
check "$(k Q-multi)" "recommended" "multiSelect: both recommended labels, one with a comma in it"
check "$(k Q-unranked)" "unranked" "no pick offered is counted apart"
check "$(k Q-declined)" "declined" "a rejected call has no answer"
check "$(k Q-old)" "" "outside --days 7"
check "$(echo "$J" | j 'd["channels"]["ask"]["predictable_pct"]')" "40" "predictable: 2 of the 5 that had a pick"
check "$(echo "$J" | j 'sorted({r["project"] for r in d["rows"] if r["channel"]=="ask"})')" "['harbor']" "project from the cwd, worktree path stripped"
check "$("$B/interruptions" --days 0 --no-memo --json | j 'd["channels"]["ask"]["n"]')" "7" "--days 0 reads all history"

echo "handoff channel"
check "$(n handoff)" "6" "six hand-overs; a D-item ask, a prose mention and a DONE line are not, nor the resend after a Stop block (its repeat row counts it)"
check "$(k 'SAM, THIS SESSION IS WAITING FOR YOU — push' handoff)" "paste" "a Do this now heading with a fenced command: paste"
check "$(k 'SAM, THIS SESSION IS WAITING FOR YOU — run it' handoff)" "login" "the block says auth login: login"
check "$(k 'SAM, THIS SESSION IS WAITING FOR YOU — accept' handoff)" "handback" "a WAITING line with no block: handback"
check "$(k 'SAM, THIS SESSION IS WAITING FOR YOU — say go' handoff)" "handback" "\"login\" the noun in the prose is not a login ask"
check "$(k 'SAM, THIS SESSION IS WAITING FOR YOU — settle' handoff)" "window" "a blocked /finish's lander line: a fresh window (2026-10-11)"
check "$(k 'SAM, THIS SESSION IS WAITING FOR YOU — open a fresh' handoff)" "window" "a WAITING line naming a fresh window: window"

echo "repeat channel"
check "$(echo "$J" | j 'sorted(d["channels"]["repeat"]["kinds"].items())')" "[('lines', 1), ('other', 1), ('unattended', 2), ('whole', 1)]" "one row per Stop hook block: resent whole, corrected lines only, another hook's, unattended (a lander's prompt, a dispatch run record); the fork's copies once; a skill body quoting the words is none"

if [ -z "$KEEL" ]; then echo "  skip: block_reason's real text is keel's paste-paths, not in this copy"; else
python3 - "$B/interruptions" > "$T/kinds" <<'EOF'
import sys, importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("interruptions", sys.argv[1])
spec = importlib.util.spec_from_loader("interruptions", loader)
i = importlib.util.module_from_spec(spec); loader.exec_module(i)
cases = [(["a [x](docs/y.md) link fix"], {}), (["bare PR number: PR #2"], {}),
         (["/finish ends with one of its closing lines"], {}), (["relative path in a paste block: x"], {}),
         (["the WAITING line asks the owner to run `x` — put it in a **Do this now** block too"], {}),
         (["bare PR number: PR #2"], {"CLAUDE_UNATTENDED": "dispatch"})]
print(" ".join(i.repeat_kind(i.PP.block_reason("r", f, [], env)) for f, env in cases))
EOF
check "$(cat "$T/kinds")" "lines lines lines whole whole whole" "block_reason's real text read back: fixes in the body or the ending are lines; a paste or Do-this-now fix, or any unattended run, whole"
fi

echo "permission, notice, relay, trust"
check "$(n permission)" "2" "the hook's Bash, plus the outbox's navigate from before the hook; AskUserQuestion's dialog left out"
check "$(echo "$J" | j 'sorted(r["kind"] for r in d["rows"] if r["channel"]=="permission")')" "['Bash', 'mcp__chrome__navigate']" "the outbox's row of a session the hook logged is a copy, not counted twice; an auto-approved EnterWorktree is no dialog"
check "$(echo "$J" | j '[r["kind"] for r in d["rows"] if r["channel"]=="notice"]')" "['elicitation_dialog']" "notices: idle and the permission repeat are left out"
check "$(echo "$J" | j 'sorted(d["channels"]["relay"]["kinds"].items())')" "[('answered', 1), ('escalated', 1)]" "relays from record(), both kinds"
check "$(echo "$J" | j 'd["total"]')" "18" "the total leaves relays and unattended repeats out: 6 ask + 6 handoff + 3 repeat + 2 permission + 1 notice"
check "$(echo "$J" | j 'd["total"] == sum(c["in_total"] for c in d["channels"].values()), d["outside_total"], sum(c["n"] for c in d["channels"].values()) - d["total"]')" \
  "True {'relay': 2, 'gate': 2, 'unattended': 2, 'unknown': 0} 6" "  the total is the channels' in_total summed; what each n holds beyond it, in outside_total (evolve-readers)"
check "$(echo "$J" | j 'sorted(d["channels"]["gate"]["kinds"].items()), d["channels"]["gate"]["in_total"], [r["question"] for r in d["rows"] if r["channel"] == "gate"]')" \
  "[('deliverable:doc', 1), ('manager', 1)] 0 ['', '']" "the Stop gate's corrections by label (event StopGate), unknown and dropped types left out, detail blank, none in the total"
check "$("$B/interruptions" --days 7 --no-memo | grep '^| refused by the Stop gate .* | 2 | ' | grep 'deliverable:doc 1' | grep -c 'manager 1')" "1" "  and the table prints them on a row of their own"
python3 -c "import os, sys; os.environ['ATTENTION_LOG_DIR']='$T/gate4'; sys.path.insert(0, '$B/../hooks'); import attention as a; [a.record('StopGate', t, k, '', 'gatesess02', '$P/household') for t, k in (('deliverable', 'sent'), ('deliverable', 'keel line'), ('land', ''))]"
check "$(ATTENTION_LOG_DIR="$T/gate4" "$B/interruptions" --days 7 --no-memo --json | j 'sorted(d["channels"]["gate"]["kinds"].items()), d["channels"]["gate"]["in_total"]')" \
  "[('deliverable:keel line', 1), ('deliverable:sent', 1)] 0" "  sent and keel line labels count too; dropped land is ignored"
check "$(echo "$J" | j 'd["channels"]["repeat"]["n"], d["channels"]["repeat"]["in_total"], d["channels"]["relay"]["in_total"], d["rows_note"]')" \
  "5 3 0 every row, newest first; a confidential scope's blanked" "  repeat's n holds its two unattended rows, its in_total not; rows listed, said"
check "$("$B/interruptions" --days 7 --no-memo --json | j 'd["rows"], d["rows_note"], d["total"]')" \
  "[] not listed: --list all gives every row, --list predictable the predictable ones 18" "  --json without --list: rows empty, and the field says why"
check "$(echo "$J" | j 'd["trust_waiting"]')" "{'.claude': ['~/projects/household']}" "trust: the repo with no entry waits on a dialog"
check "$("$B/interruptions" --days 7 --no-memo --list predictable | wc -l | tr -d ' ')" "2" "--list predictable prints the predictable rows only"

echo "memo channel"
if [ -z "$KEEL" ]; then echo "  skip: the memo channel reads keel's parser, not in this copy"; else
# a repo outside the bench's six folders still counts; transcripts/ is never read as a repo
R="$P/bakery"; mkdir -p "$R/docs"
g() { git -C "$R" -c user.name=t -c user.email=t@t "$@"; }
g init -q
D="$R/docs/x-2026-10-04.md"
cat > "$D" <<'EOF'
# Fixture

- **D1 — Pick one.**
  A — this
  B — that
  ➤ Recommended: B
  ➤ Answer:

- **D2 — Pick again.**
  A — this
  B — that
  ➤ Recommended: B
  ➤ Answer:
EOF
g add -A; g commit -qm doc
python3 - "$D" <<'EOF'
import sys
p = sys.argv[1]; s = open(p).read()
s = s.replace("Pick one.**\n  A — this\n  B — that\n  ➤ Recommended: B\n  ➤ Answer:\n", "Pick one.**\n  A — this\n  B — that\n  ➤ Recommended: B\n  ➤ Answer:\n  B\n")
s = s.replace("Pick again.**\n  A — this\n  B — that\n  ➤ Recommended: B\n  ➤ Answer:\n", "Pick again.**\n  A — this\n  B — that\n  ➤ Recommended: B\n  ➤ Answer:\n  A\n")
open(p, "w").write(s)
EOF
g commit -qam answers
check "$("$B/interruptions" --days 0 --json | j 'd["channels"]["memo"]["n"], d["channels"]["memo"]["kinds"].get("recommended"), d["channels"]["memo"]["kinds"].get("overruled")')" "2 1 1" "bakery's D1 took the pick, D2 overruled it"

# a relay reads as the pick it carries, not as free text (embark 2026-11-02 D3-A, landing-rest): its own projects
# folder, so the counts the cases below read stay the bakery's
RP="$T/relayproj"; R="$RP/cannery"; mkdir -p "$R/docs"
g init -q
D="$R/docs/y-2026-11-09.md"
printf '# Fixture\n\n' > "$D"
for n in 1 2 3; do printf -- '- **D%s — Pick.**\n  A — this\n  B — that\n  ➤ Recommended: B\n  ➤ Answer:\n\n' "$n" >> "$D"; done
g add -A; g commit -qm doc
python3 - "$D" <<'EOF'
import sys
p = sys.argv[1]; parts = open(p).read().split("  ➤ Answer:\n")
answers = ["  Relayed from the skipper (skipper, 2026-11-09): B — the recommended pick, on the owner's standing word\n",
           "  Relayed from the skipper (skipper, 2026-11-09): A — not the pick\n",
           "  Taken unattended (Sam's yolo, 2026-11-09): B\n"]
open(p, "w").write(parts[0] + "".join("  ➤ Answer:\n" + a + rest for a, rest in zip(answers, parts[1:])))
EOF
g commit -qam answers
check "$(INTERRUPTIONS_PROJECTS="$RP" "$B/interruptions" --days 0 --json | j 'd["channels"]["memo"]["n"], d["channels"]["memo"]["kinds"].get("recommended"), d["channels"]["memo"]["kinds"].get("overruled")')" "3 2 1" \
  "a relay's B and a take's B read as the pick, a relay's A as overruled"
fi

echo "the fence: a confidential scope's rows counted, never quoted (knowledge-layers S4)"
# a made-up registry: harbor and bakery make the confidential scope `node`, household the open `pub`
printf '{"repos": {"harbor": {}, "bakery": {}, "household": {}},\n "scopes": {"node": {"file": "n", "repos": ["harbor", "bakery"], "confidential": true},\n  "pub": {"file": "p", "repos": ["household"]}}}\n' > "$T/repos.json"
FJ=$(CLAUDE_REPOS_JSON="$T/repos.json" "$B/interruptions" --days 0 --json --list all)
f() { echo "$FJ" | j "$1"; }
check "$(f 'd["channels"]["ask"]["n"], d["channels"]["memo"]["n"], d["channels"]["relay"]["n"]')" "7 2 2" "every count stays: the seven questions of all history, both D-items, both relays"
check "$(f 'sorted({r["project"] for r in d["rows"] if r.get("fenced")})')" "['(confidential)']" "  each confidential row's project is (confidential)"
check "$(f 'sum(1 for r in d["rows"] if r.get("fenced") and (r["question"] or r["answer"] or r["note"] or r["recommended"] or r["session"]))')" "0" \
  "  and none keeps its question, pick, answer, note or file"
check "$(f 'sum(1 for r in d["rows"] if "_where" in r)')" "0" "  no row carries the paths it was judged by"
check "$(f '[(r["project"], r.get("fenced", False), r["session"], r["question"]) for r in d["rows"] if r["channel"] == "gate"]')" "[('(confidential)', True, '', ''), ('(confidential)', True, '', '')]" \
  "  a Stop gate row is fenced as a relay row wherever a scope is confidential, with no leaked identifiers"
check "$(f 'sorted({r["project"] for r in d["rows"] if not r.get("fenced")})')" "['household']" "  the open scope's rows quoted as before"
check "$(f 'sorted(d["trust_waiting"][".claude"])')" "['(confidential)', '~/projects/household']" "  an untrusted confidential repo counted, not named"
out=$(CLAUDE_REPOS_JSON="$T/repos.json" "$B/interruptions" --days 0 --list all)
check "$(echo "$out" | grep -c 'Q-\|harbor\|bakery\|Pick ')" "0" "--list all: no confidential text"
check "$(echo "$out" | tail -1 | sed 's/^([0-9]* rows/(N rows/')" "(N rows of a confidential scope: counted, not listed — its own pass reads them)" "  one line counts them"
SJ=$(CLAUDE_REPOS_JSON="$T/repos.json" "$B/interruptions" --days 0 --json --list all --scope node)
check "$(echo "$SJ" | j 'd["scope"], d["channels"]["ask"]["n"], d["channels"]["memo"]["n"], d["channels"]["permission"]["n"], d["channels"]["gate"]["n"], sorted({r["project"] for r in d["rows"]})')" \
  "node 7 2 1 0 ['bakery', 'harbor']" "--scope node: its own rows, quoted (all history: the 2020 call too), pathless gate and household gone"
check "$(echo "$SJ" | j '"partial" in d')" "False" "  the shared attention log judged per record: a whole result, not partial"
check "$(echo "$SJ" | j 'sum(1 for r in d["rows"] if r["question"] == "Q-rec")')" "1" "  the question text is there"
check "$(echo "$SJ" | j 'd["trust_waiting"]')" "{'.claude': ['~/projects/bakery']}" "  its untrusted repo named, the other scope's left out"
PJ2=$(CLAUDE_REPOS_JSON="$T/repos.json" "$B/interruptions" --days 0 --json --list all --scope pub)
check "$(echo "$PJ2" | j 'd["channels"]["ask"]["n"], d["channels"]["memo"]["n"], d["channels"]["permission"]["n"], d["trust_waiting"]')" \
  "0 0 1 {'.claude': ['~/projects/household']}" "--scope pub: the open scope's alone, the confidential one not even counted"
CLAUDE_REPOS_JSON="$T/repos.json" "$B/interruptions" --scope nope > /dev/null 2> "$T/scope.err"
check "$? $(cat "$T/scope.err")" "2 interruptions: no scope 'nope' in the registry" "an unknown scope: exit 2, one line"


echo "a multiSelect answer that comes back as a list"
mkdir -p "$T/listans/r"
printf '%s\n' '{"timestamp": "'"$NOW"'", "cwd": "'"$P"'/household", "sessionId": "list0001", "message": {"content": [{"type": "tool_use", "id": "tl", "name": "AskUserQuestion", "input": {"questions": [{"question": "Q-list", "multiSelect": true, "options": [{"label": "z (Recommended)"}, {"label": "w"}]}]}}]}}' \
  '{"timestamp": "'"$NOW"'", "toolUseResult": {"answers": {"Q-list": ["z (Recommended)"]}}, "message": {"content": [{"type": "tool_result", "tool_use_id": "tl", "content": "ok"}]}}' > "$T/listans/r/l.jsonl"
mkdir -p "$T/real-login/projects" "$T/other/projects"; mkdir -p "$T/linked-login"; ln -s "$T/real-login/projects" "$T/linked-login/projects"
check "$(INTERRUPTIONS_SOURCES="$T/real-login/projects:$T/linked-login/projects:$T/other/projects:$T/absent" python3 -B -c '
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("intr", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("intr", ld)); ld.exec_module(m)
print(*[p.parent.name for p in m.SOURCES])' "$B/interruptions" | sed "s|$(basename "$T")|T|")" "real-login other T" \
  "a login dir that links its projects to another is no second source: its transcripts are read once"
check "$(INTERRUPTIONS_SOURCES="$T/listans" "$B/interruptions" --days 7 --no-memo --json --list all 2>&1 | j '[(r["kind"], r["answer"]) for r in d["rows"] if r["question"] == "Q-list"]')" \
  "[('recommended', 'z (Recommended)')]" "joined and judged, never a crash (this Mac's week, 2026-10-22)"


echo "straight counts: as recommended, superseded no pick, WAITING FOR SOMETHING and RELAYED TO"
mkdir -p "$T/straight-src/r" "$T/empty-attn" "$T/empty-outbox"
python3 - "$T/straight-src/r/s.jsonl" "$NOW" "$P" <<'EOF'
import json, sys
path, now, projects = sys.argv[1:]
F = "`" * 3
def opt(*ls): return [{"label": x, "description": ""} for x in ls]
def use(tid, qs):
    return {"timestamp": now, "cwd": projects + "/household", "sessionId": "str80001",
            "message": {"content": [{"type": "tool_use", "id": tid, "name": "AskUserQuestion", "input": {"questions": qs}}]}}
def res(tid, answers):
    return {"timestamp": now, "toolUseResult": {"answers": answers},
            "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "content": "answered"}]}}
seq = [0]
def say(text):
    seq[0] += 1
    return {"type": "assistant", "uuid": "su%d" % seq[0], "timestamp": now, "cwd": projects + "/household",
            "sessionId": "str80001", "message": {"id": "sm%d" % seq[0], "content": [{"type": "text", "text": text}]}}
qs = [
    {"question": "S-as-rec", "options": opt("A (Recommended)", "B")},
    {"question": "S-other-note", "options": opt("A (Recommended)", "B")},
    {"question": "S-take-rec", "options": opt("Option A: fast (Recommended)", "Option B: slow")},
    {"question": "S-contra", "options": opt("Option A: fast (Recommended)", "Option B: slow")},
    {"question": "S-negated", "options": opt("A (Recommended)", "B")},
    {"question": "S-unranked-rec", "options": opt("A", "B")},
    {"question": "S-superseded", "options": opt("A (Recommended)", "B")},
    {"question": "S-sup-opt", "options": opt("A (Recommended)", "B")},
    {"question": "S-true-other", "options": opt("A (Recommended)", "B")},
    {"question": "S-contra-late", "options": opt("A (Recommended)", "B")},
]
ans = {
    "S-as-rec": "as recommended",
    "S-other-note": "Other — As recommended, keep it short",
    "S-take-rec": "take the recommendation",
    "S-contra": "As recommended, Option B",
    "S-negated": "not as recommended",
    "S-unranked-rec": "as recommended",
    "S-superseded": "superseded, no pick",
    "S-sup-opt": "Superseded by B",
    "S-true-other": "B",
    "S-contra-late": "as recommended, but B",
}
rows = [
    use("st1", qs),
    res("st1", ans),
    # Non-handoffs: WAITING FOR SOMETHING (pending, handed, unaddressed, short, with Do this now, after earlier WAITING FOR YOU)
    say("\u23f3 SAM, THIS SESSION IS WAITING FOR SOMETHING \u2014 PR #12's CI."),
    say("\u23f3 SAM, THIS SESSION IS WAITING FOR SOMETHING \u2014 dispatch's launch (autofinish-run)"),
    say("## Do this now\n\n" + F + "bash\ngit status\n" + F + "\n\nTHIS SESSION IS WAITING FOR SOMETHING \u2014 dispatch's launch (autofinish-run)"),
    say("\u23f3 WAITING FOR SOMETHING \u2014 check 99"),
    say("## Do this now\n\n" + F + "bash\ngit status\n" + F + "\n\n\u23f3 SAM, THIS SESSION IS WAITING FOR SOMETHING \u2014 check 99"),
    say("Earlier stop: SAM, THIS SESSION IS WAITING FOR YOU \u2014 say go.\n\n\u23f3 THIS SESSION IS WAITING FOR SOMETHING \u2014 autofinish-run\n[PR #12](https://example.com/pr/12)"),
    # Non-handoffs: RELAYED TO (marked, unmarked, addressed, with Do this now and trailing link)
    say("\u23f3 RELAYED TO skipper \u00b7 harbor \u2014 D1"),
    say("RELAYED TO coding-7 \u2014 D1"),
    say("## Do this now\n\n" + F + "bash\ngit status\n" + F + "\n\n\u23f3 SAM, RELAYED TO skipper \u00b7 harbor \u2014 D1"),
    say("**Do this now**\n\n" + F + "bash\nbin/ask status\n" + F + "\n\n\u23f3 RELAYED TO skipper \u00b7 harbor \u2014 D1\n[run](https://example.com/r)"),
    # True positives that must still count as hand-offs
    say("\U0001f6d1 SAM, THIS SESSION IS WAITING FOR YOU \u2014 approve the release."),
    say("## Do this now\n\n" + F + "bash\ngit push origin v2\n" + F + "\n\n\U0001f6d1 SAM, THIS SESSION IS WAITING FOR YOU \u2014 push v2."),
    say("Earlier: \u23f3 RELAYED TO skipper \u2014 staging.\n\n\U0001f6d1 SAM, THIS SESSION IS WAITING FOR YOU \u2014 approve the rollback."),
    say("\u23f3 SAM, THIS SESSION IS WAITING FOR SOMETHING \u2014 old note\n\n**Do this now**\n\n" + F + "bash\nclaude auth login\n" + F),
    # a WAITING FOR YOU line with an unaddressed WAITING FOR SOMETHING line after it: still the owner's hand-off
    say("\U0001f6d1 SAM, THIS SESSION IS WAITING FOR YOU \u2014 approve.\n\nWAITING FOR SOMETHING \u2014 note"),
]
with open(path, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
EOF
STJ=$(INTERRUPTIONS_SOURCES="$T/straight-src" ATTENTION_LOG_DIR="$T/empty-attn" INTERRUPTIONS_OUTBOX="$T/empty-outbox" \
  "$B/interruptions" --days 7 --no-memo --json --list all)
sk() { echo "$STJ" | python3 -c "import json,sys; d=json.load(sys.stdin); print(' '.join(r['kind'] for r in d['rows'] if r['channel']=='ask' and r['question']==sys.argv[1]))" "$1"; }
check "$(sk S-as-rec) $(sk S-other-note) $(sk S-take-rec)" "recommended recommended recommended" \
  "AskUserQuestion: as recommended, Other + note and take the recommendation count as recommended"
check "$(sk S-contra) $(sk S-contra-late) $(sk S-negated) $(sk S-unranked-rec) $(sk S-sup-opt) $(sk S-true-other)" \
  "free-text free-text free-text free-text free-text other-option" \
  "  contradictions, negations, unranked asks and option-picking superseded stay non-recommended; B stays other-option"
check "$(sk S-superseded)" "superseded" "  superseded, no pick is classified as superseded, not free-text"
check "$(echo "$STJ" | j 'd["channels"]["ask"]["n"], d["channels"]["ask"]["predictable_pct"], d["predictable_pct"]')" \
  "10 33 33" "  superseded is left out of predictable_pct's denominator (3 of 9 ranked = 33%)"
check "$(INTERRUPTIONS_SOURCES="$T/straight-src" ATTENTION_LOG_DIR="$T/empty-attn" INTERRUPTIONS_OUTBOX="$T/empty-outbox" \
  "$B/interruptions" --days 7 --no-memo | grep -c '^| AskUserQuestion | 10 | .* | 3 (33%) | 1 | 5 | 0 | 1 | 0 |$')" \
  "1" "  and the AskUserQuestion table row prints the superseded column"
check "$(echo "$STJ" | j 'd["channels"]["handoff"]["n"], sorted(r["kind"] for r in d["rows"] if r["channel"]=="handoff")')" \
  "5 ['handback', 'handback', 'handback', 'login', 'paste']" \
  "handoff: all ten WAITING FOR SOMETHING / RELAYED TO shapes excluded; all five WAITING FOR YOU / trailing-block hand-offs still counted"

if [ -n "$KEEL" ]; then
  SP="$T/straight-proj"; MR="$SP/mill"; mkdir -p "$MR/docs" "$T/empty-src"
  git -C "$MR" init -q
  MD="$MR/docs/z-2026-11-30.md"
  cat > "$MD" <<'EOF'
# Fixture

- **D1 — First.**
  A — one
  B — two
  ➤ Recommended: A
  ➤ Answer:

- **D2 — Second.**
  A — one
  B — two
  ➤ Recommended: B
  ➤ Answer:

- **D3 — Third.**
  A — one
  B — two
  ➤ Recommended: A
  ➤ Answer:

- **D4 — Fourth.**
  A — one
  B — two
  ➤ Recommended: A
  ➤ Answer:
EOF
  git -C "$MR" -c user.name=t -c user.email=t@t add -A
  git -C "$MR" -c user.name=t -c user.email=t@t commit -qm doc
  python3 - "$MD" <<'EOF'
import sys
p = sys.argv[1]
parts = open(p).read().split("  ➤ Answer:\n")
answers = ["  as recommended\n", "  As recommended — ship it\n", "  superseded, no pick\n", "  B\n"]
open(p, "w").write(parts[0] + "".join("  ➤ Answer:\n" + a + rest for a, rest in zip(answers, parts[1:])))
EOF
  git -C "$MR" -c user.name=t -c user.email=t@t commit -qam answers
  MJ=$(INTERRUPTIONS_PROJECTS="$SP" INTERRUPTIONS_SOURCES="$T/empty-src" ATTENTION_LOG_DIR="$T/empty-attn" INTERRUPTIONS_OUTBOX="$T/empty-outbox" \
    "$B/interruptions" --days 0 --json --list all)
  check "$(echo "$MJ" | j 'd["channels"]["memo"]["n"], sorted(d["channels"]["memo"]["kinds"].items()), d["channels"]["memo"]["predictable_pct"]')" \
    "4 [('overruled', 1), ('recommended', 2), ('superseded', 1)] 67" \
    "memo: as recommended counts as recommended, superseded no pick as superseded (excluded from 2/3 = 67% predictable), B as overruled"
  check "$(INTERRUPTIONS_PROJECTS="$SP" INTERRUPTIONS_SOURCES="$T/empty-src" ATTENTION_LOG_DIR="$T/empty-attn" INTERRUPTIONS_OUTBOX="$T/empty-outbox" \
    "$B/interruptions" --days 0 --list predictable | wc -l | tr -d ' ')" \
    "2" "  --list predictable prints D1 and D2 only, never superseded D3"
  asks_verdict=$(INTERRUPTIONS_PROJECTS="$SP" INTERRUPTIONS_SOURCES="$T/empty-src" ATTENTION_LOG_DIR="$T/empty-attn" INTERRUPTIONS_OUTBOX="$T/empty-outbox" \
    python3 -c 'import sys; sys.path.insert(0, sys.argv[2]); import common; a = common.load_source("asks", sys.argv[1]); ov, _ = a.overrule_rows(0); ans, _ = a.answer_rows(0); print(len(ov), ov[0]["kind"], len(ans), sorted(x[2] for x in ans))' "$B/asks" "$(cd "$B/../../regatta/hooks" && pwd)")
  check "$asks_verdict" "1 overruled 3 [0, 1, 1]" \
    "  asks overrule_rows keeps only B, and cusum answer_rows scores D1/D2 as took=1, D4 as 0, leaving superseded D3 out"
fi


echo "a corpus.py that fails to load costs the memo and ask readings, never the other channels"
BR="$T/broken-corpus"; mkdir -p "$BR/empty"
cp -R "$B/.." "$BR/plumb"; echo 'raise RuntimeError("probe: corpus broken")' >> "$BR/plumb/bench/decisions/corpus.py"
ln -s "$(cd "$B/../../regatta" && pwd)" "$BR/regatta"
BJ=$(INTERRUPTIONS_PROJECTS="$BR/empty" INTERRUPTIONS_SOURCES="$BR/empty" ATTENTION_LOG_DIR="$BR/empty" INTERRUPTIONS_OUTBOX="$BR/empty" \
  "$BR/plumb/bin/interruptions" --days 1 --no-memo --json 2>/dev/null | j 'sorted(d["channels"])')
check "$BJ" "['ask', 'gate', 'handoff', 'memo', 'notice', 'permission', 'relay', 'repeat']" "  --no-memo still reads every channel"

echo "no peers: the regatta core alone (regatta-modules G13, G14)"
PR="$(cd "$B/.." && pwd)"
core=$(python3 - "$PR" <<'PYC'
import os, sys
lib = os.path.join(sys.argv[1], "lib")
if os.path.isfile(os.path.join(lib, "find_core.py")):
    sys.path.insert(0, lib); import find_core; sys.path.insert(0, find_core.hooks())
else:
    sys.path.insert(0, os.path.join(sys.argv[1], "hooks"))
import common; print(os.path.dirname(os.path.dirname(os.path.realpath(common.__file__))))
PYC
)
fc="$PR/lib/find_core.py"; [ -f "$fc" ] || fc="$core/../plumb/lib/find_core.py"
PL="$T/peerless"; PM="$PL/modules/plumb"
mkdir -p "$PL/.claude-plugin" "$PM/bin" "$PM/hooks" "$PM/lib" "$T/no-plugins"
echo '{"name":"peerless","owner":{"name":"t"},"plugins":[]}' > "$PL/.claude-plugin/marketplace.json"
cp -R "$core" "$PL/modules/regatta"; cp "$fc" "$PM/lib/"; cp "$PR/bin/interruptions" "$PM/bin/"
cp "$PR/hooks/attention.py" "$PM/hooks/"; cp -R "$PR/bench" "$PM/bench"
out=$(env REGATTA_HOME="$PL" CLAUDE_CONFIG_DIR="$T/no-plugins" INTERRUPTIONS_LOGINS="" python3 -c "
from importlib.machinery import SourceFileLoader as L
i = L('interruptions', '$PM/bin/interruptions').load_module(); print(i.trust_waiting(), i.PP.REPEAT_WHOLE, i.KEEL.ask_parts is i._ask_parts)" 2> "$T/pl.err")
check "$out" "{} resend it:  True" "G13, G14: no trust-projects (lighthouse): no trust row; no keel: paste-paths' phrases as literals, ask_parts from the copy"
check "$(cat "$T/pl.err")" "interruptions: bin/keel unreadable (FileNotFoundError: keel not installed); its ask_parts taken from the copy here
interruptions: paste-paths unreadable (FileNotFoundError: keel not installed); its phrases taken as literals" "  …each said in one line"
check "$(env REGATTA_HOME="$PL" CLAUDE_CONFIG_DIR="$T/no-plugins" INTERRUPTIONS_PROJECTS="$BR/empty" INTERRUPTIONS_SOURCES="$BR/empty" INTERRUPTIONS_OUTBOX="$BR/empty" INTERRUPTIONS_LOGINS="" \
  "$PM/bin/interruptions" --days 7 --no-memo --json 2>/dev/null | j 'sorted(d["channels"]["gate"]["kinds"].items()), d["channels"]["gate"]["in_total"], d["outside_total"]["gate"]')" \
  "[('deliverable:doc', 1), ('manager', 1)] 0 2" "  and StopGate rows read with no keel installed"

echo "a confidential scope's words stay out of the shared log (cr-s2-redo S6)"
CA="$T/conf-att"; CN="$P/node-kb"; CO="$P/open-x"; CW="$T/elsewhere/wt"; HK="$B/../hooks/attention.py"
for r in "$CN" "$CO"; do git init -q "$r"; git -C "$r" -c user.name=t -c user.email=t@t commit -q --allow-empty -m x; done
git -C "$CN" worktree add -q "$CW" -b side
printf '{"repos": {"node-kb": {}, "open-x": {}}, "scopes": {"node": {"file": "n", "repos": ["node-kb"], "confidential": true}, "o": {"file": "o", "repos": ["open-x"]}}}\n' > "$T/conf-repos.json"
echo '{"repos": {' > "$T/torn-repos.json"
# conf_row REGISTRY CWD PROJECT_DIR [VAR=…]: one permission row's detail, and what the hook printed, as an unattended run's
conf_row() {
  local reg="$1" cwd="$2" pd="$3"; shift 3; rm -rf "$CA"
  printf '{"hook_event_name":"PermissionRequest","tool_name":"Bash","tool_input":{"command":"cat plan.md"},"session_id":"s1","cwd":"%s"}' "$cwd" \
    | env CLAUDE_UNATTENDED=dispatch CLAUDE_REPOS_JSON="$reg" ATTENTION_LOG_DIR="$CA" CLAUDE_PROJECT_DIR="$pd" "$@" python3 "$HK" > "$T/conf.out"
  rows 1 "$CA/$(date +%Y-%m).jsonl"; cat "$CA"/*.jsonl | j 'd["event"], d["tool"], d["session"], d["cwd"] == "'"$cwd"'", d["detail"]'
}
said() { [ "$(cat "$T/conf.out")" = "$uout2" ] && echo same || cat "$T/conf.out"; }
KEPT="PermissionRequest Bash s1 True cat plan.md"; GONE="PermissionRequest Bash s1 True (confidential)"
check "$(conf_row "$T/conf-repos.json" "$CN" "")|$(said)" "$GONE|same" "a permission row from the node: no detail, the rest kept; the unattended refusal as before"
check "$(conf_row "$T/conf-repos.json" "$CW" "")" "$GONE" "  …from a worktree of it outside its folder"
check "$(conf_row "$T/conf-repos.json" "$CO" "$CN")" "$GONE" "  …from a session started in it that stands in an open repo"
check "$(conf_row "$T/torn-repos.json" "$CO" "")|$(said)" "$GONE|same" "  …from anywhere, with a registry that will not read; the refusal still said"
check "$(cd "$CN" && conf_row "$T/conf-repos.json" "$CO" "")" "$GONE" "  …from a process standing in it, whatever folder the row names"
mkdir -p "$T/badgit"; printf '#!/bin/sh\necho "fatal: broken" >&2; exit 128\n' > "$T/badgit/git"; chmod +x "$T/badgit/git"
check "$(conf_row "$T/conf-repos.json" "$CW" "" PATH="$T/badgit:$PATH")|$(said)" "$GONE|same" "  …from that worktree with a git that fails at once: its scope cannot be told"
git -C "$CN" worktree add -q "$T/elsewhere/gone" -b gone; mv "$CN/.git/worktrees/gone" "$T/gone-admin"
check "$(conf_row "$T/conf-repos.json" "$T/elsewhere/gone" "")" "$GONE" "  …from a worktree of it whose admin folder is gone: git names no repo, and does not say there is none"
check "$(conf_row "$T/conf-repos.json" "$T" "")" "PermissionRequest Bash s1 True cat plan.md" "a folder in no repo, which git says: whole"
check "$(conf_row "$T/conf-repos.json" "$CO" "$CO")|$(said)" "$KEPT|same" "an open session's detail is whole"
check "$(conf_row "$T/no-repos.json" "$CN" "")" "$KEPT" "  …and with no registry, as before"
cp -R "$PL" "$T/raises"; printf '\ndef scope_resolver(*a, **k):\n    raise RuntimeError("x")\n' >> "$T/raises/modules/regatta/hooks/common.py"
HK="$T/raises/modules/plumb/hooks/attention.py"
check "$(conf_row "$T/conf-repos.json" "$CO" "" REGATTA_HOME="$T/raises" CLAUDE_CONFIG_DIR="$T/no-plugins")|$(said)" "$GONE|same" "a judge that raises: no detail, the refusal still said"
HK="$B/../hooks/attention.py"
cat > "$T/confatt.py" <<'PY'
import json, os, subprocess, sys, time
hook, node, open_, stub = sys.argv[1:5]
sys.path.insert(0, os.path.dirname(hook))
import attention
attention.record("Relay", "answered", detail="docs/a.md#D1 — A", session="r1", cwd=node)
attention.record("Relay", "answered", detail="docs/a.md#D1 — A", session="r2", cwd=open_)
for cwd in (node, open_):
    subprocess.run([sys.executable, hook], text=True, input=json.dumps({
        "hook_event_name": "Notification", "notification_type": "elicitation_dialog", "message": "asks for a token", "session_id": "n1", "cwd": cwd}))
rows = [json.loads(x) for f in attention.LOG_DIR.glob("*.jsonl") for x in f.read_text().splitlines()]
print([r["detail"] for r in rows])
# a git that stalls: the refusal is out and the hook has ended while the row still waits on its judge
env = dict(os.environ, CLAUDE_UNATTENDED="dispatch", PATH=stub + os.pathsep + os.environ["PATH"])
p = subprocess.Popen([sys.executable, hook], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
p.stdin.write(json.dumps({"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "x"}, "cwd": open_}))
p.stdin.close()
said = json.loads(p.stdout.read())["hookSpecificOutput"]["decision"]["behavior"]
count = lambda: sum(len(f.read_text().splitlines()) for f in attention.LOG_DIR.glob("*.jsonl"))
print(said, p.wait(timeout=20), count() - len(rows))
open(os.path.join(stub, "go"), "w").close()
for _ in range(300):
    if count() > len(rows):
        break
    time.sleep(0.1)
print(count() - len(rows))
# a git that ran into its timeout answered nothing: the scope cannot be told
attention.GIT_TIMEOUT = 0
print(attention._confidential(open_))
# …one as long as a timeout, not several that add up to it: a clock that steps N seconds a reading
import itertools, types
attention.GIT_TIMEOUT = 10
for step in (6, 11):
    attention.time = types.SimpleNamespace(monotonic=itertools.count(0, step).__next__)
    print(attention._confidential(open_))
PY
mkdir -p "$T/stall"; printf '#!/bin/sh\nn=0\nwhile [ ! -e "%s/go" ] && [ $n -lt 250 ]; do sleep 0.1; n=$((n + 1)); done\nexit 1\n' "$T/stall" > "$T/stall/git"; chmod +x "$T/stall/git"
rm -rf "$CA"
check "$(env -u CLAUDE_PROJECT_DIR CLAUDE_REPOS_JSON="$T/conf-repos.json" ATTENTION_LOG_DIR="$CA" python3 "$T/confatt.py" "$HK" "$CN" "$CO" "$T/stall" 2>&1)" \
  "['(confidential)', 'docs/a.md#D1 — A', '(confidential)', 'asks for a token']
deny 0 0
1
True
False
True" "a relayed question and a notification from the node keep no words, an open one's are whole; a stalled git holds up neither the refusal nor the hook, its row landing later, and one that timed out reads as confidential"

python3 "$B/../tests/interruptions_scope.py" "$T" || fails=$((fails + 1))
python3 -B "$B/../tests/mirror_interruptions.py" || fails=$((fails + 1))  # other hosts' transcripts, through the core's mirror

[ "$fails" -eq 0 ] && echo "all ok" || { echo "$fails failed"; exit 1; }
