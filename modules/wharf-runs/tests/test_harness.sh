#!/usr/bin/env bash
# Tests for bin/harness and its adapters. V3 status and V4 list of Claude Code: a fixture HOME with
# a registry (~/.claude/sessions/<pid>.json) whose pids are live `sleep`s with their real start
# times, transcripts, and dispatch run records — one per state mapping in the adapter's header —
# read through the real bin/dispatch-rc. A fake ssh runs the peer's half locally from stdin.
# V1 run, V2 (the next turn) and V5 stop (B5 part 2) of all three adapters against stand-ins on PATH: a
# `dispatch` that writes run records, an `orca` that answers in the shapes Orca 1.4.225 printed on
# 2026-10-14 and makes real git worktrees, a `codex` that prints `exec --json` events. No real
# agent is started. Codex's research mode (principal tier S3): its profile, --review, the timeout, the
# refusals judged by --repo, the unattended bound and dispatch-rc's count of a running one. Last, on a Mac with `claude`: the real list against `claude agents --json`.
#   bash modules/wharf-runs/tests/test_harness.sh
#   TEST_HARNESS_PART=portable|darwin bash …   (one part; test_harness_mac.sh is the darwin one)
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
# Two parts (harness-linux, 2026-11-22), so a Mac runner runs only what needs a Mac. `darwin`: Codex's research mode,
# whose every turn runs under the real sandbox-exec seatbelt (harness refuses it elsewhere, "no seatbelt here", by
# design, so off macOS its cases fail, or pass a refusal for the wrong reason), and the two live cases, the real list
# against `claude agents --json` and `codex sandbox` under the fence's profile. `portable`: every other case, which
# passes on Linux. Unset: both on a Mac, the portable part elsewhere (a direct Linux run read as main red once:
# main-red-harness, 2026-11-11). TEST_HARNESS_OFF_MAC=1 runs the darwin part off a Mac anyway, to watch it fail.
part="${TEST_HARNESS_PART:-}"
case "$part" in ""|portable|darwin) ;; *) echo "FAIL TEST_HARNESS_PART must be portable or darwin, or unset: got [$part]"; exit 2;; esac
if [ "$(uname)" != Darwin ] && [ -z "${TEST_HARNESS_OFF_MAC:-}" ] && [ "$part" != portable ]; then
  echo "  --   test_harness: the darwin part skipped off macOS (research mode needs sandbox-exec; TEST_HARNESS_OFF_MAC=1 runs it anyway)"
  [ -z "$part" ] || exit 0
  part=portable
fi
want() { [ -z "$part" ] || [ "$part" = "$1" ]; }
# an unattended /finish runs this check: the cases are an attended caller unless they say — and harness's
# unattended() reads every marker (the core's unattended_caller; the council's second landing review, finding 12)
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED DISPATCH_DEPTH DISPATCH_MAX_DEPTH \
      PLAN_HARNESS HARNESS_DISPATCHED CLAUDECODE
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B7: the suites moved to tests/)
python3 "$(dirname "$0")/test_codex_profile.py" || exit 1
# not under $TMPDIR: the stub starts build their profile with CW in $T, and the root holding it is walked, a row per
# entry in one argument (a Mac's $TMPDIR, 9,080 entries: 775 KB of a 1 MiB limit; the sixth review)
# A sandbox may supply its own root, outside a linked worktree, as test_vendor.sh does.
# an empty T would make the trap's rm the caller's cwd: a root that refuses the folder stops the suite here
# inside a Codex run the fence refuses /tmp: the run's own TMPDIR then, a small folder; a named root never falls back
T=$(mktemp -d "${TEST_HARNESS_TMPDIR:-/tmp}/test-harness.XXXXXX" 2>/dev/null || mktemp -d "${TEST_HARNESS_TMPDIR:-${TMPDIR:-/tmp}}/test-harness.XXXXXX") && [ -n "$T" ] && T=$(cd "$T" && pwd -P) && [ -n "$T" ] || { echo "FAIL: no scratch folder under ${TEST_HARNESS_TMPDIR:-/tmp}" >&2; exit 2; }
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
# F4's start probe reads every process of this user (finding 1): a stand-in names none (fence.sh has the live cases)
: > "$T/holders-none"; export REGATTA_FENCE_HOLDERS="$T/holders-none"
export COUNCIL_FENCES_STATE="$T/council-fences.json"   # a stand-in's monthly verdicts, never this login's live file
PIDS=(); LT=; PT=; LB=   # the live blocks' folders, named in the trap: never a caller's
trap 'kill ${PIDS[@]+"${PIDS[@]}"} $(cat "$T/stub.pids" 2>/dev/null) 2>/dev/null; rm -rf "${T:?}" ${LT:+"$LT"} ${PT:+"$PT"} ${LB:+"$LB"}' EXIT
fails=0
# a recursive delete under HOME goes through here: only under the suite's own $T (the core's home_rm lint)
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: has [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

REAL_HOME=$HOME
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"   # the suite's own config dir, never the login's (config_fixture.sh)
pin_midday   # TODAY below names branches the tools date later: no midnight between (config_fixture.sh)
export HOME="$T/home" HARNESS_HOST=laptop
HD="$T/home"   # the suite's HOME, by a name the publish gate reads as no home path (finding 6: never a bare HOME)
unset HARNESS_PEER_BUILDBOX HARNESS_SSH HARNESS_LAUNCHER CLAUDE_CONFIG_DIR CODEX_HOME
# the session running this suite is no launcher: a caller id sends a plain Orca start down our terminal's road
unset CLAUDE_CODE_SESSION_ID REGATTA_BUILD_AGENT CODEX_THREAD_ID CODEX_SESSION_ID AGY_SESSION_ID ANTIGRAVITY_CONVERSATION_ID \
  GEMINI_SESSION_ID SESSIONPIPE_LAUNCHED_BY DISPATCH_LAUNCHED_BY
mkdir -p "$HD/.claude/sessions" "$HD/.claude/projects" "$HD/Library/Logs/claude-weekly/run-seed-runs"
# Keep the fixture home traversable for git, as the assertions on its per-entry denials require.
: > "$HD/.gitconfig"
# The network road checks the actual installed entry, including on an unreviewed home.
export VENDOR_HOOKS_ROOT="$(cd "$B/../../.." && pwd)"
mkdir -p "$HD/.codex"
python3 - "$VENDOR_HOOKS_ROOT/modules/lighthouse/bin/vendor-hooks" "$HD/.codex/hooks.json" "$VENDOR_HOOKS_ROOT/modules/regatta/hooks" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[3])
import common
h = common.load_source("fixture_vendor_hooks", sys.argv[1])
json.dump(h.plan_codex({})[0], open(sys.argv[2], "w"))
PY
# the stand-ins (written below) answer every orca, codex and dispatch call, from the first list on:
# the real Orca app is never asked, and ELECTRON_RUN_AS_NODE=1, as a VS Code session has it, must be
# cleared before each orca call (lessons/claude-code.md)
# Pin the interpreter before the seatbelt scrubs PATH: Apple's python3 shim needs an xcrun cache outside the box.
export STUB_CODEX_PYTHON="$(python3 -c 'import os, sys; print(os.path.realpath(sys.executable))')"
export HARNESS_ORCA="$T/orca" STUB_ORCA_STATE="$T/orca.state" STUB_ORCA_CALLS="$T/orca.calls" STUB_ORCA_WS="$T/orca-ws" \
       HARNESS_CODEX="$T/cbin/codex" STUB_CODEX_CALLS="$T/codex.calls" HARNESS_DISPATCH="$T/dispatch" \
       STUB_DISPATCH_CALLS="$T/dispatch.calls" STUB_PIDS="$T/stub.pids" HARNESS_RUNS_DIR="$T/hruns" \
       HARNESS_LOG_DIR="$T/hlogs" HARNESS_START_WAIT=8 ELECTRON_RUN_AS_NODE=1
mkdir -p "$STUB_ORCA_WS"

cat > "$T/orca" <<'PY'
#!/usr/bin/env python3
# Orca 1.4.225's answers, cut down to the fields the adapter reads (shapes from the live probe)
import json, os, subprocess, sys
args = [a for a in sys.argv[1:] if a != "--json"]
with open(os.environ["STUB_ORCA_CALLS"], "a") as f:
    f.write("%s ELECTRON_RUN_AS_NODE=%s\n" % (" ".join(args), os.environ.get("ELECTRON_RUN_AS_NODE", "unset")))
try:
    st = json.load(open(os.environ["STUB_ORCA_STATE"]))
except (OSError, ValueError):
    st = {"repos": [], "workers": {}, "n": 0, "terminals": {}}
opt = lambda k: args[args.index(k) + 1] if k in args else None
def out(res, ok=True):
    json.dump(st, open(os.environ["STUB_ORCA_STATE"], "w"))
    print(json.dumps({"id": "x", "ok": True, "result": res} if ok else {"id": "x", "ok": False, "error": res}))
    sys.exit(0 if ok else 1)
cmd = " ".join(args[:2])
if cmd == "account list":
    selected = os.environ.get("STUB_ORCA_SELECTED_HOME")
    out({"claude": {"activeAccountId": "selected" if selected else None,
                    "systemDefaultHome": os.path.join(os.environ["HOME"], ".claude"),
                    "accounts": [{"id": "selected", "home": selected}] if selected else []}})
if cmd == "repo list":
    out({"repos": st["repos"]})
if cmd == "repo add":
    r = {"id": "repo-1", "path": opt("--path")}; st["repos"].append(r); out({"repo": r})
if cmd == "worktree create":
    name, repo = opt("--name"), next(r for r in st["repos"] if r["id"] == opt("--repo"))
    # Orca's own naming: its prefix setting, then the name; STUB_ORCA_PREFIX plays a different setting
    branch = os.environ.get("STUB_ORCA_PREFIX", "claude/laptop/") + name
    path = os.path.join(os.environ["STUB_ORCA_WS"], name)
    subprocess.run(["git", "-C", repo["path"], "worktree", "add", "-q", "-b", branch, path], check=True, capture_output=True)
    wid = "repo-1::" + path
    st["terminals"][wid] = "term_shell"
    out({"worktree": {"id": wid, "path": path, "branch": "refs/heads/" + branch}})
if cmd == "terminal list":
    wid = opt("--worktree")[3:]
    out({"terminals": [{"handle": st["terminals"][wid], "worktreeId": wid}] if wid in st["terminals"] else []})
if cmd == "orchestration run-create":
    out({"run": {"id": "run_1", "coordinator_handle": opt("--from")}})
if cmd == "orchestration run-show":
    out({"run": {"id": opt("--id"), "coordinator_handle": "term_shell"}})
if cmd == "terminal create":
    st["n"] += 1
    h = "term_own_%d" % st["n"]
    st.setdefault("own", {})[h] = {"command": opt("--command"), "worktree": opt("--worktree"), "tries": 0}
    out({"terminal": {"handle": h, "worktreeId": opt("--worktree")[3:]}})
if cmd == "terminal close":
    st.setdefault("closed", []).append(opt("--terminal")); out({"close": {"handle": opt("--terminal"), "ptyKilled": True}})
if cmd == "terminal read":
    out({"terminal": {"handle": opt("--terminal"), "tail": [os.environ.get("STUB_ORCA_SCREEN", "")]}})
if cmd == "orchestration worker-start" and opt("--terminal"):
    own = st.get("own", {}).get(opt("--terminal"))
    # Orca knows the agent in a terminal only from its hook events: the first tries are refused (probe 2026-10-16)
    if own is not None and own["tries"] < int(os.environ.get("STUB_ORCA_UNCONF", "1")):
        own["tries"] += 1
        out({"code": "agent_unconfigured", "message": "Terminal %s is not running a recognized agent." % opt("--terminal")}, ok=False)
if cmd == "orchestration worker-start":
    st["n"] += 1
    did = "ctx_%012d" % st["n"]
    st["workers"][did] = {"dispatchId": did, "taskId": "task_1", "runId": opt("--run"), "workerState": "ready",
        "dispatchStatus": "dispatched", "agentTerminalHandle": "structworker_%d" % st["n"], "terminalState": "active",
        "resource": {"worktreeId": opt("--worktree")[3:], "releaseState": "not_requested"},
        "projection": {"stage": {"worker": "ready", "dispatch": "dispatched", "detail": "input_accepted", "activity": "unknown"},
                       "outcome": "in_progress", "liveness": {"verdict": "unverifiable", "reason": "missing_status"},
                       "nextAction": {"kind": "none", "argv": []}},
        "_agent": opt("--agent"), "_model": opt("--model"), "_effort": opt("--effort"), "_terminal": opt("--terminal")}
    if opt("--terminal"):
        st["workers"][did].update(agentTerminalHandle=opt("--terminal"), terminalState="retained")
        st["workers"][did]["resource"].update(ownershipState="external", retainedReason="external_terminal")
    out({"dispatch": {"id": did}, "stage": "input_accepted"})
if cmd == "orchestration worker-list":
    rows = [{k: v for k, v in w.items() if not k.startswith("_")} for w in st["workers"].values() if not opt("--run") or w["runId"] == opt("--run")]
    out({"workers": rows[::-1], "page": {"hasMore": False, "nextCursor": None}, "scope": {"source": "all"}})
if cmd == "orchestration worker-show":
    w = st["workers"][opt("--dispatch")]
    out({"dispatch": {"id": w["dispatchId"], "status": w["dispatchStatus"], "createdAt": "2026-10-15 05:03:05",
                      "completedAt": w.get("_completed"), "lastFailure": w.get("_failure"), "terminationReason": None},
         "worker": {"state": w["workerState"], "updatedAt": "2026-10-15 05:03:06", "worktreeId": w["resource"]["worktreeId"],
                    "startOptions": {"agent": w["_agent"], "launch": {"effective": {"agent": w["_agent"], "model": w["_model"], "effort": w["_effort"]}}}},
         "projection": w["projection"], "observation": {"status": "live", "exactWorker": True, "addressable": True}})
if cmd == "orchestration worker-stop":
    w = st["workers"][opt("--dispatch")]
    w.update(workerState="stopped", dispatchStatus="failed", terminalState="retained", _failure="stopped", _completed="2026-10-15T05:07:54.028Z")
    w["projection"].update(outcome="failed", liveness={"verdict": "exited", "source": "worker_stop"},
                           nextAction={"kind": "release", "argv": ["orchestration", "worker-release", "--dispatch", w["dispatchId"]]})
    out({"status": "stopped"})
if cmd == "orchestration worker-release":
    w = st["workers"][opt("--dispatch")]
    w.update(terminalState="released"); w["resource"]["releaseState"] = "released"
    w["projection"].update(liveness={"verdict": "exited", "source": "resource_release"}, nextAction={"kind": "none", "argv": []})
    out({"status": "released"})
if cmd == "orchestration worker-read":
    out({"source": "transcript", "transcript": {"messages": [{"role": "assistant", "blocks": [{"type": "text", "text": "DONE"}]}]}})
if cmd == "orchestration send":
    out({"message": {"id": "msg_1"}})
if cmd == "terminal send":
    out({"code": "terminal_unsupported_for_agent_session", "message": "is an agent session, not a terminal"}, ok=False)
out({"code": "stub", "message": "the stub has no %s" % cmd}, ok=False)
PY
# in a folder of its own: research mode's seatbelt reads the CLI's install folder, and $T holds the suite's HOME
mkdir -p "$T/cbin"; cat > "$T/cbin/codex" <<'SH'
#!/bin/sh
# codex exec --json, as OpenAI documents its events; the prompt arrives on stdin ("-"). Research mode starts it
# under the seatbelt, where $STUB_CODEX_CALLS (outside its box) is refused: what it was given goes into its own
# events as a {"type": "stub"} line too. The listing research mode reads first: the features (a `plugin list` is
# no longer asked; one would be written down). STUB_CODEX_VENDOR: its first request to chatgpt.com through the proxy,
# as codex makes it (F7 withdraws the box's auth.json there); STUB_CODEX_CMD: a command item, codex's first tool call.
[ "$1" = --version ] && { echo "codex-cli 0.166.0"; exit 0; }
case "$1 $2" in
  "app-server "*) exec "$STUB_CODEX_PYTHON" -c 'import json, os, pathlib, sys
for line in sys.stdin:
    request = json.loads(line)
    if request["method"] == "initialize":
        print(json.dumps({"id": request["id"], "result": {}}), flush=True)
    elif request["method"] == "hooks/list":
        path = pathlib.Path(os.environ.get("CODEX_HOME") or pathlib.Path.home() / ".codex") / "hooks.json"
        handler = json.loads(path.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]
        guard = {"key": str(path.resolve()) + ":pre_tool_use:0:0", "eventName": "preToolUse",
                 "handlerType": "command", "command": handler["command"], "async": False, "matcher": "",
                 "timeoutSec": handler["timeout"], "statusMessage": handler["statusMessage"],
                 "additionalContextLimit": None, "source": "user", "sourcePath": str(path.resolve()),
                 "isManaged": False, "pluginId": None, "enabled": not os.environ.get("STUB_CODEX_HOOKS_OFF")}
        print(json.dumps({"id": request["id"], "result": {"data": [{"cwd": request["params"]["cwds"][0],
              "hooks": [guard], "warnings": [], "errors": []}]}}), flush=True)
';;
  "plugin list") echo "codex plugin list" >> "$STUB_CODEX_CALLS"; exit 0;;
  "features list") [ -n "${STUB_LOCKDIR:-}" ] && { [ -d "$STUB_LOCKDIR" ] && echo held || echo free; } >> "$STUB_LOCKLOG"
                   cat "$STUB_FEATURES"; exit 0;;
esac
in=$(cat)
[ -n "${STUB_CODEX_VENDOR:-}" ] && "$STUB_CODEX_PYTHON" -c 'import os, socket
h, p = os.environ["HTTPS_PROXY"].split("//")[1].rsplit(":", 1)
s = socket.create_connection((h, int(p)), timeout=5); s.sendall(b"CONNECT chatgpt.com:443 HTTP/1.1\r\n\r\n"); s.recv(200); s.close()' 2>/dev/null
# what the child was handed (vendor-fence): the marker, no Claude session, its own TMPDIR
[ -n "${STUB_CODEX_KID:-}" ] && { sleep 60 & echo $! > kid.pid; }   # left running by the arm's shell (round 3)
( echo "codex $*" >> "$STUB_CODEX_CALLS"; echo "stdin: $in" >> "$STUB_CODEX_CALLS"
  echo "env: RU=${REGATTA_UNATTENDED:-unset} CU=${CLAUDE_UNATTENDED:-unset} SID=${CLAUDE_CODE_SESSION_ID:-unset} PH=${PLAN_HARNESS:-unset} TMP=${TMPDIR:-unset}" >> "$STUB_CODEX_CALLS" ) 2>/dev/null
"$STUB_CODEX_PYTHON" -c 'import json, os, sys
rc = None
if os.environ.get("STUB_CODEX_RENDER") and os.environ.get("KEEL_CHROME"):
    import subprocess
    d = os.environ["TMPDIR"]
    open(os.path.join(d, "page.html"), "w").write("<p>codex</p>\n")
    r = subprocess.run([os.environ["KEEL_CHROME"], "--headless=new", "--screenshot=shot.png", "page.html"],
                       cwd=d, capture_output=True, text=True)
    shot = os.path.join(d, "shot.png")
    rc = {"rc": r.returncode, "err": r.stderr[:200],
          "png": os.path.isfile(shot) and open(shot, "rb").read(8) == b"\x89PNG\r\n\x1a\n",
          "kc": os.environ["KEEL_CHROME"], "rw": os.access(os.environ["KEEL_CHROME"], os.W_OK)}
print(json.dumps({"type": "stub", "argv": sys.argv[1], "stdin": sys.argv[2], "cwd": os.getcwd(),
  "env": {k: os.environ.get(k) for k in ("CODEX_HOME", "HOME", "HTTPS_PROXY", "KEEL_CHROME", "TMPDIR")},
  "render": rc, "names": sorted(os.environ)}))' "$*" "$in"
[ -z "${STUB_CODEX_LATE:-}" ] || sleep "$STUB_CODEX_LATE"   # a start that keeps its caller waiting
echo '{"type":"thread.started","thread_id":"'"${STUB_CODEX_THREAD:-th-000001}"'"}'
echo '{"type":"turn.started"}'
if [ -n "${STUB_CODEX_RATE:-}" ]; then
  echo '{"type":"turn.failed","error":{"message":"You have hit your usage limit. Try again in 3 hours."}}'; exit 1
fi
# a TERM waits for the sleep in hand before its trap runs: 0.2 s steps, not 1 s, as test_dispatch's stub
if [ -n "${STUB_CODEX_HOLD:-}" ]; then trap 'exit 143' TERM; i=0; while [ $i -lt 4500 ]; do sleep 0.2; i=$((i+1)); done; fi   # 4500 steps, about 15 min: a counter, as dash has no SECONDS
[ -z "${STUB_CODEX_TURN:-}" ] || sleep "$STUB_CODEX_TURN"
# a turn that lasts until the suite writes this file (inside the arm's box, which the seatbelt lets it read): 240 s at most
if [ -n "${STUB_CODEX_UNTIL:-}" ]; then i=0; while [ ! -e "$STUB_CODEX_UNTIL" ] && [ $i -lt 2400 ]; do sleep 0.1; i=$((i+1)); done; fi
[ -n "${STUB_CODEX_CMD:-}" ] && echo '{"type":"item.completed","item":{"id":"c1","type":"command_execution","command":"ls","exit_code":0}}'
echo '{"type":"item.completed","item":{"id":"i1","type":"agent_message","text":"DONE"}}'
echo '{"type":"turn.completed","usage":{"input_tokens":1,"output_tokens":1}}'
SH
cat > "$T/dispatch" <<'PY'
#!/usr/bin/env python3
# bin/dispatch's part the adapter relies on: --start writes a run record (a `sleep` stands in for
# claude) and prints claude's line; --end ends the topic's live run; a branch is "through launchd"
import json, os, re, subprocess, sys, time
a = sys.argv[1:]
open(os.environ["STUB_DISPATCH_CALLS"], "a").write(" ".join(a) + "\n")
if a[0] == "--slots":   # the run cap a non-Claude start asks (vendor-fence): STUB_SLOTS `<busy> <cap>`, or garbage
    print(os.environ.get("STUB_SLOTS", "0 4")); sys.exit(0)
runs =os.path.join(os.environ["HOME"], "Library", "Logs", "claude-weekly", "run-seed-runs")
lstart = lambda pid: " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True,
                                             env=dict(os.environ, TZ="UTC", LC_ALL="C")).stdout.split())
if a and a[0] == "--cap":   # bin/dispatch's cap alone (research mode asks it unattended)
    if os.environ.get("STUB_CAP_SEEN"):
        open(os.environ["STUB_CAP_SEEN"], "a").write(".\n")
    print(os.environ.get("STUB_DISPATCH_CAP") or "99"); sys.exit(0)
if os.environ.get("STUB_DISPATCH_FAIL"):
    print("FAILED: %s" % os.environ["STUB_DISPATCH_FAIL"]); sys.exit(1)
if a[0] == "--start":
    prompt, wt, name = a[1:4]
    sid = a[a.index("--session-id") + 1] if "--session-id" in a else a[a.index("--resume") + 1]
    p = subprocess.Popen(["sleep", "3600"], start_new_session=True)
    open(os.environ["STUB_PIDS"], "a").write("%d\n" % p.pid)
    open(os.environ["STUB_PIDS"] + ".sid", "w").write("%d\n" % os.getsid(0))   # dispatch's own session
    topic = re.sub(r"-+", "-", re.sub(r"[^A-Za-z0-9-]", "-", name)).strip("-").lower()
    common = subprocess.run(["git", "-C", wt, "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True).stdout.strip()
    st = dict(mode="rc", branch=subprocess.run(["git", "-C", wt, "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True).stdout.strip(),
              repo=os.path.dirname(common), topic=topic, session=sid, pid=p.pid, proc_start=lstart(p.pid), started=int(time.time()),
              wt=wt, screen="run-x-" + topic, model=a[a.index("--model") + 1] if "--model" in a else "opus")
    if "--resume" in a:
        st["resumed_from"] = a[a.index("--resume") + 1]
    json.dump(st, open(os.path.join(runs, "%s-x.%s.%s.json" % (time.strftime("%Y%m%d-%H%M%S"), topic, sid[:8])), "w"))
    print("== claude %d, session %s" % (p.pid, sid)); sys.exit(0)
if a[0] == "--end":
    for n in sorted(os.listdir(runs)):
        st = json.load(open(os.path.join(runs, n)))
        if st.get("topic") == a[1] and not st.get("ended") and "screen" in st and n.endswith(".json"):
            try:
                os.kill(int(st["pid"]), 15)
            except OSError:
                continue
            st.update(ended=int(time.time()), end_reason="ended by dispatch --end (was busy)")
            json.dump(st, open(os.path.join(runs, n), "w"))
            print("ended"); sys.exit(0)
    print("no live run of %s" % a[1]); sys.exit(1)
print("dispatch: through launchd, in about 2 min — run here, it would die with this shell"); sys.exit(0)
PY
chmod +x "$T/orca" "$T/cbin/codex" "$T/dispatch"

# one live process per registry entry and live run: `sleep`s, so pid and start time are real
sleeper() { sleep 3600 & PIDS+=($!); disown $!; }   # disowned: no "Terminated" lines at the end
for i in $(seq 1 18); do sleeper; done
DEAD=$(sh -c 'echo $$')   # a pid that has exited
P=$(printf '%s,' "${PIDS[@]}")
REPO="$T/repo"; git init -q "$REPO"; git -C "$REPO" checkout -q -b claude/laptop/2026-10-14-fixture
printf -- '# Test repository\n' > "$REPO/AGENTS.md"   # an ordinary contract

python3 - "$HD" "$P" "$DEAD" "$REPO" <<'PY'
import json, os, re, subprocess, sys, time
home, pids, dead, repo = sys.argv[1], [int(p) for p in sys.argv[2].split(",") if p], int(sys.argv[3]), sys.argv[4]
def lstart(pid):
    r = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, env=dict(os.environ, TZ="UTC", LC_ALL="C"))
    return " ".join(r.stdout.split())
now = int(time.time() * 1000)
reg = os.path.join(home, ".claude", "sessions")
def entry(i, sid, status, cwd="/tmp/x", **kw):
    pid = pids[i]
    e = dict(pid=pid, sessionId=sid, cwd=cwd, startedAt=now - 3600000, procStart=lstart(pid), version="2.1.300",
             kind="interactive", entrypoint="cli", name="name-" + sid, status=status, updatedAt=now - 60000,
             statusUpdatedAt=now - 60000, **kw)
    json.dump(e, open(os.path.join(reg, "%d.json" % pid), "w"))
entry(0, "s-busy", "busy", cwd=repo)
entry(1, "s-shell", "shell")
entry(2, "s-perm", "waiting", waitingFor="permission prompt")
entry(3, "s-input", "waiting", waitingFor="input needed")
entry(4, "s-dialog", "waiting", waitingFor="dialog open")
entry(5, "s-newwait", "waiting", waitingFor="something new")
entry(17, "s-legacy", "waiting", waitingFor="permission to run Bash")   # B1's word test, kept
entry(6, "s-idle", "idle")
entry(7, "s-limit", "idle")
entry(8, "s-neterr", "idle")
entry(9, "s-novel", "thinking")
entry(10, "s-twice", "idle")
entry(11, "s-twice", "busy")         # a second process on one session: the busier speaks
entry(12, "s-run", "busy", cwd=repo)   # joined to its run record below
# a dead process's record and a reused pid's: neither is live
json.dump(dict(pid=dead, sessionId="s-dead", cwd="/tmp", status="idle", procStart="Mon Jan  1 00:00:00 2001"),
          open(os.path.join(reg, "%d.json" % dead), "w"))
json.dump(dict(pid=pids[13], sessionId="s-reused", cwd="/tmp", status="idle", procStart="Mon Jan  1 00:00:00 2001"),
          open(os.path.join(reg, "x%d.json" % pids[13]), "w"))

proj = os.path.join(home, ".claude", "projects")
def transcript(slug, sid, rows):
    d = os.path.join(proj, slug); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, sid + ".jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in rows))
a = lambda model, **kw: dict(type="assistant", message={"model": model, "content": [], "usage": {"input_tokens": 5, "cache_read_input_tokens": 1000}}, effort="high", **kw)   # every real call carries usage (0 of 27,062 without, 2026-10-24)
transcript(re.sub(r"[^A-Za-z0-9]", "-", repo), "s-busy", [a("claude-opus-5-5", gitBranch="x"), a("claude-sonnet-5-5", isSidechain=True)])
transcript("-elsewhere", "s-idle", [a("claude-sonnet-5-5")])   # not under its cwd's slug: found by search
err = lambda kind, **kw: dict(type="assistant", isApiErrorMessage=True, error=kind, message={"model": "<synthetic>", "content": []}, **kw)
transcript("-t", "s-limit", [a("claude-opus-5-5"), err("rate_limit", apiErrorStatus=429)])
transcript("-t", "s-neterr", [a("claude-opus-5-5"), err("server_error")])

runs = os.path.join(home, "Library", "Logs", "claude-weekly", "run-seed-runs")
def run(name, **kw):
    st = dict(mode="rc", branch="claude/laptop/2026-10-14-" + kw.get("topic", "t"), repo=repo, started=str(int(time.time()) - 600))
    st.update({k: str(v) if k in ("pid", "started", "ended") else v for k, v in kw.items()})
    json.dump(st, open(os.path.join(runs, name + ".json"), "w"))
run("live-joined", topic="joined", session="s-run", pid=pids[12], proc_start=lstart(pids[12]), screen="run-repo-joined", wt=repo, model="opus", effort="high", account="acct-c")
run("live-unregistered", topic="fresh", session="s-fresh", pid=pids[14], proc_start=lstart(pids[14]), screen="run-repo-fresh")
run("live-headless", topic="quiet", session="s-headless", mode="headless", pid=pids[15], proc_start=lstart(pids[15]))
run("twin-a", topic="twin", session="s-twin-a", pid=pids[16], proc_start=lstart(pids[16]), repo=repo, wt=repo)
run("twin-b", topic="twin", session="s-twin-b", pid=pids[13], proc_start=lstart(pids[13]), repo="/tmp/other-repo", wt="/tmp/other-repo")
for name, reason, extra in [("idle", "idle 60 min", {}), ("cancel", "ended by dispatch --end (was busy)", {}),
                            ("never", "never started", {}), ("max", "max lifetime 8.0 h", {}),
                            ("exit0", "exit 0", {"mode": "headless"}), ("exit1", "exit 1", {"mode": "headless"}),
                            ("exit143", "exit 143", {"mode": "headless"}), ("guarded", "idle 60 min", {"ask_guard": "failed: ended on WAITING"}),
                            ("tidied", "tidied: its claude was gone", {}), ("odd", "a reason nobody wrote yet", {}),
                            ("apierr", "idle 11 min, its last turn ended on an API error", {})]:
    run("ended-" + name, topic="e-" + name, session="s-e-" + name, pid=dead, ended=int(time.time()) - 60, end_reason=reason, screen="run-x", **extra)
run("gone", topic="e-gone", session="s-e-gone", pid=dead, proc_start="Mon Jan  1 00:00:00 2001")
run("older", topic="e-twice", session="s-e-old", pid=dead, ended=int(time.time()) - 7200, end_reason="never started")
run("newer", topic="e-twice", session="s-e-new", pid=dead, ended=int(time.time()) - 60, end_reason="idle 60 min")
PY

# every harness call is bounded: past H_LIMIT s (a slower Mac's knob) the call is left, exit 142, so a start that waits
# for good fails its case in a minute rather than the job's 90 (the runner's `codex V1`, 2026-11-02). Not an alarm the
# call inherits: a call stuck in the kernel never acts on one, and the runner's check sat 98 and 120 minutes in the held
# run's block with that alarm set (tidy-codex-fence-hang, 2026-11-10). The supervisor waits, and at the bound writes to
# $T/bounds.log what the call was doing (its processes' state, a macOS `sample`'s top of stack, the Python stack
# faulthandler prints on SIGABRT), which the suite prints at its end as a failure; H_BOUND_QUIET=1 for a case that
# expects the bound. The call's stderr passes through it whole, so a case reads it as before
cat > "$T/bounded.py" <<'PY'
import os, signal, subprocess, sys, threading, time
limit, argv = float(sys.argv[1]), [sys.executable] + sys.argv[2:]
# stdout and stderr both through pipes of this process's own: a process the call leaves holding either (a child
# stuck in the kernel past its SIGKILL) then holds a pipe to this process alone, never the caller's `$(…)` (r1's item 3)
p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, PYTHONFAULTHANDLER="1"))
tail = []
def pump(src, dst, keep):   # passed on whole; stderr's last chunks kept for the bound's note
    while True:
        b = os.read(src.fileno(), 1 << 16)
        if not b:
            return
        os.write(dst, b)
        if keep:
            tail.append(b)
            del tail[:-32]
pumps = [threading.Thread(target=pump, args=(p.stdout, 1, False), daemon=True),
         threading.Thread(target=pump, args=(p.stderr, 2, True), daemon=True)]
for t in pumps:
    t.start()
def drained():   # the rest of its output; a process it left holding a pipe keeps this call 1 s at most
    end = time.monotonic() + 1
    for t in pumps:
        t.join(max(0, end - time.monotonic()))
try:
    rc = p.wait(timeout=limit)
except subprocess.TimeoutExpired:
    rc = None
if rc is not None:
    drained()
    os._exit(rc if rc >= 0 else 128 - rc)
if os.environ.get("H_BOUND_QUIET") == "1":   # a case that expects the bound: left at once, nothing noted
    p.kill()
    os._exit(142)
note = ["past %g s: %s" % (limit, " ".join(os.path.basename(a) if i < 2 else a for i, a in enumerate(argv))[:400])]
def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        return "%s: %s\n" % (cmd[0], e)
pids, i = [str(p.pid)], 0
while i < len(pids):
    pids += run(["pgrep", "-P", pids[i]]).split()
    i += 1
note += ["  ps " + x for x in run(["ps", "-o", "pid=,ppid=,stat=,etime=,command=", "-p", ",".join(pids)]).splitlines()]
if sys.platform == "darwin":
    for pid in pids[:4]:
        out = os.path.join(os.path.dirname(sys.argv[0]), "sample.%s.txt" % pid)
        run(["sample", pid, "1", "-file", out])
        try:
            rep = open(out, errors="replace").read()
        except OSError:
            continue
        top = rep.split("Sort by top of stack", 1)[-1].split("Binary Images", 1)[0].strip().splitlines()[1:9]
        note += ["  top of stack, %s: %s" % (pid, x.strip()) for x in top]
try:
    p.send_signal(signal.SIGABRT)   # faulthandler's Python stack, where the call can still run a handler
    p.wait(timeout=3)
except (OSError, subprocess.TimeoutExpired):
    note.append("  no Python stack: it did not end on SIGABRT (a call in the kernel answers no signal)")
    try:
        p.kill()
    except OSError:
        pass
drained()
note += ["  stderr " + x for x in b"".join(tail).decode("utf-8", "replace").splitlines()[-40:]]
with open(os.path.join(os.path.dirname(sys.argv[0]), "bounds.log"), "a") as f:
    f.write("\n".join(note) + "\n")
os._exit(142)
PY
H() { python3 "$T/bounded.py" "${H_LIMIT:-60}" "$B/harness" "$@"; }
# jget FILE EXPR: a Python expression over the JSON in FILE (d), printed
jget() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(eval(sys.argv[2]))' "$1" "$2" 2>&1; }
# a repo with one commit, its contract, and a claude/* worktree beside it at DIR-wt
mkrepo() {
  mkdir -p "$(dirname "$1")"; git init -q -b main "$1"; printf -- '%s\n' "$2" > "$1/AGENTS.md"
  git -C "$1" add AGENTS.md; git -C "$1" -c user.email=t@t -c user.name=t commit -qm init
  git -C "$1" worktree add -q -b claude/laptop/2026-10-14-w "$1-wt"
}

if want portable; then   # the portable part, to the live list
J="$T/list.json"
H list --json > "$J"; rc=$?
st() { python3 -c 'import json,sys; r=[x for x in json.load(open(sys.argv[1])) if x["session_id"]==sys.argv[2]]; print(len(r) and (r[0]["state"]+(" "+r[0]["attention"]["kind"] if r[0]["attention"] else "")) or "absent")' "$J" "$1"; }
field() { python3 -c 'import json,sys; r=[x for x in json.load(open(sys.argv[1])) if x["session_id"]==sys.argv[2]][0]; print(r.get(sys.argv[3]) if "." not in sys.argv[3] else r["native"].get(sys.argv[3][1:]))' "$J" "$1" "$2"; }

echo "list: the state mapping"
check "$rc" 0 "list exits 0"
check "$(st s-busy)" "working" "busy -> working"
check "$(st s-shell)" "working" "shell -> working"
check "$(st s-perm)" "input-required permission" "waiting on a permission prompt -> input-required, kind permission"
check "$(st s-input)" "input-required question" "waiting, input needed -> question"
check "$(st s-dialog)" "input-required elicitation" "waiting, dialog open -> elicitation"
check "$(st s-newwait)" "input-required question" "a waitingFor not in the table -> question"
check "$(st s-legacy)" "input-required permission" "... unless its words say permission (B1's test, kept)"
check "$(st s-idle)" "idle idle" "idle -> idle, attention kind idle"
check "$(st s-limit)/$(field s-limit .error_kind)" "idle idle/rate_limit" "idle after a rate_limit API error: idle, the kind reported (S7 waits for stalls.py)"
check "$(st s-neterr)/$(field s-neterr .error_kind)" "idle idle/server_error" "idle after a server_error: idle, the kind reported"
check "$(st s-novel)" "working" "a status the table does not know -> working"
check "$(st s-twice)" "working" "two processes on one session: one record, the busier"
check "$(st s-fresh)" "submitted" "a live run with no registry entry -> submitted"
check "$(st s-headless)" "working" "a live headless run -> working"
check "$(st s-dead)" "absent" "a dead process's registry file is not listed"
check "$(st s-reused)" "absent" "a reused pid (start time differs) is not listed"
check "$(st s-e-idle)" "absent" "an ended run is not listed"

echo "list: the record"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(len(d), len([1 for x in d if x["session_id"]=="s-twice"]))' "$J")" "17 1" "17 live sessions (13 registered, 4 runs without an entry), each once"
check "$(python3 -c '
import json,sys
want = {"harness","account","session_id","machine","cwd","branch","pid","started_at","updated_at","state","attention","model","effort","title","attach","native"}
bad = [x["session_id"] for x in json.load(open(sys.argv[1])) if set(x) != want or x["harness"] != "claude-code" or x["machine"] != "laptop"]
print(bad or "ok")' "$J")" "ok" "every record has the contract's keys, harness and machine"
check "$(field s-busy model)/$(field s-busy effort)" "claude-opus-5-5/high" "model and effort from the main chain, not a subagent"
check "$(field s-idle model)" "claude-sonnet-5-5" "a transcript under another slug is found"
check "$(field s-busy branch)" "claude/laptop/2026-10-14-fixture" "branch read from the cwd's checkout"
check "$(field s-run branch)|$(field s-run attach)|$(field s-run account)|$(field s-run .topic)" \
      "claude/laptop/2026-10-14-joined|screen run-repo-joined|acct-c|joined" "a live run joins its record: branch, attach, account, topic"
check "$(field s-run state)/$(field s-run pid)" "working/${PIDS[12]}" "a joined run's state is the registry's, its pid the registry's"
check "$(field s-perm attention | grep -c "'message': 'permission prompt'")" 1 "attention carries waitingFor as its message"
check "$(field s-limit account)" "None" "account null with no run record naming one"
# screen-socket-path S1: harness attach prefers saved screen_socket, falls back to legacy screen, and is None after end
cat > "$T/harness-sock.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
p = os.path.join(sys.argv[1], "harness_adapters", "claude_code.py")
l = importlib.machinery.SourceFileLoader("cc_sock", p)
cc = importlib.util.module_from_spec(importlib.util.spec_from_loader("cc_sock", l))
l.exec_module(cc)
r_sock = cc._record(None, {}, {"screen": "run-repo-very-long-topic", "screen_socket": "run-repo-ver-1a2b3c4d", "topic": "very-long-topic"}, ended=False)
r_leg = cc._record(None, {}, {"screen": "run-repo-legacy", "topic": "legacy"}, ended=False)
r_end = cc._record(None, {}, {"screen": "run-repo-very-long-topic", "screen_socket": "run-repo-ver-1a2b3c4d", "topic": "very-long-topic", "ended": 1}, ended=True)
print(r_sock["attach"], "|", r_leg["attach"], "|", r_end["attach"])
PY
check "$(python3 "$T/harness-sock.py" "$B")" "screen run-repo-ver-1a2b3c4d | screen run-repo-legacy | None" \
  "harness attach: prefers saved screen_socket, falls back to legacy screen, absent after end"
python3 - "$HD/Library/Logs/claude-weekly/run-seed-runs/live-joined.json" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p)); d["screen_socket"] = "run-repo-joi-1a2b3c4d"
json.dump(d, open(p, "w"))
PY
check "$(H status joined --json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["attach"], d["native"].get("topic"))')" \
  "screen run-repo-joi-1a2b3c4d joined" "  status by topic reports saved screen_socket in attach"
python3 - "$HD/Library/Logs/claude-weekly/run-seed-runs/live-joined.json" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p)); d.pop("screen_socket", None)
json.dump(d, open(p, "w"))
PY

echo "status (V3)"
s() { H status "$@" --json 2>"$T/err" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["state"], d["session_id"], d["native"].get("end_reason",""))' 2>/dev/null; }
check "$(s s-busy)" "working s-busy " "by whole session id"
check "$(s name-s-perm)" "input-required s-perm " "by title"
check "$(s joined)" "working s-run " "by a live run's topic"
for t in "idle completed" "cancel canceled" "never failed" "max failed" "exit0 completed" "exit1 failed" \
         "exit143 canceled" "guarded failed" "tidied failed" "odd failed" "apierr failed"; do
  set -- $t
  check "$(s "e-$1" | cut -d' ' -f1)" "$2" "an ended run, $1 -> $2"
done
check "$(s e-gone)" "failed s-e-gone gone: its claude ended with no end recorded" "a run gone without an end -> failed, said so"
check "$(s e-twice | cut -d' ' -f2)" "s-e-new" "two ended runs of a topic: the newest"
H status twin --json > /dev/null 2>"$T/err"; check "$?" 2 "two live runs of one topic: ambiguous, exit 2"
has "$T/err" "s-twin-a" "the ambiguous ones are listed"
check "$(s twin --repo "$REPO" | cut -d' ' -f2)" "s-twin-a" "--repo narrows it"
H status s-nothing > /dev/null 2>&1; check "$?" 1 "nothing matches: exit 1"
check "$(s s-e-tid | cut -d' ' -f2)" "s-e-tidied" "a unique prefix of 6+"
H status s-bu > "$T/out" 2>&1; check "$?" 1 "a prefix under 6 is no match"
H status s-perm > "$T/out"; has "$T/out" "attention   {\"kind\": \"permission\"" "the text form prints the attention"

echo "B1's calls, as bin/stalls.py makes them"
b1() { python3 - "$B/harness_adapters/claude_code.py" "$@" <<'PY'
import json, sys
src = open(sys.argv[1]).read()
if sys.argv[2] == "stdin":   # as stalls.py ships it to the build Mac: source text, no __file__, no repo
    g = {"__name__": "probe"}; exec(compile(src, "<stdin>", "exec"), g)
    print(len(g["list"]()), g["status"]("s-busy")["state"])
    sys.exit(0)
import importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("ad", sys.argv[1])
ad = importlib.util.module_from_spec(importlib.util.spec_from_loader("ad", loader)); loader.exec_module(ad)
s = ad.status(sys.argv[2], read_reply=sys.argv[3] == "1")
print(s["state"], s["process"], s["transcript"], bool(s["last_message"] is not None), s["api_error"], type(s["updated_at"]).__name__)
PY
}
check "$(b1 s-busy 1)" "working True True True False float" "status(): live, its transcript read, times as numbers"
check "$(b1 s-limit 0)" "idle True False False False float" "status(read_reply=False): the transcript never opened"

echo "last_reply: Claude Code's unflagged No response requested. read past (task-shape S3); terminal_limit, helm's live-limit fact"
lr() { python3 - "$B/harness_adapters/claude_code.py" "$1" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ad", sys.argv[1])
ad = importlib.util.module_from_spec(importlib.util.spec_from_loader("ad", loader)); loader.exec_module(ad)
say = lambda t, model="claude-opus-5-5", **kw: dict(type="assistant", message={"model": model, "content": [{"type": "text", "text": t}]}, **kw)
nrr = say("No response requested.", model="<synthetic>")
err = say("API Error: Connection dropped", model="<synthetic>", isApiErrorMessage=True)
stop = say("You've hit your 5-hour limit", model="<synthetic>")
user = lambda content, **kw: dict(type="user", message={"content": content}, **kw)
rows = {"plain": [say("hand over"), nrr], "error": [say("hand over"), err, nrr],
        "quoted-limit": [say("You've hit your 5-hour limit")],
        "synthetic-limit": [stop],
        "flagged-limit": [say("You've hit your 5-hour limit", isApiErrorMessage=True)],
        "sidechain-limit": [say("Working"), say("You've hit your 5-hour limit", model="<synthetic>", isSidechain=True)],
        "nulltext": [say("hand over"), dict(type="assistant", message={"model": "x", "content": [{"type": "text", "text": None}]})],
        "two-line-limit": [say("You've hit your 5-hour limit\n/extra-usage to finish", model="<synthetic>")],
        "limit-new-prompt": [stop, user("Continue building")],
        "limit-tool-result": [stop, user([{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}])],
        "limit-meta": [stop, user("caveat", isMeta=True)],
        "limit-no-response": [stop, nrr],
        "limit-new-assistant": [stop, dict(type="assistant", message={"model": "claude-opus-5-5", "content": [
            {"type": "tool_use", "id": "t2", "name": "Read", "input": {}}]})],
        "string-message": [stop, dict(type="user", message="legacy text"), dict(type="assistant", message="torn")],
        "torn-assistant": [stop, dict(type="assistant", message="torn"), dict(type="assistant")],
        "timed-meta": [dict(stop, timestamp="2026-12-15T10:00:00Z"), user("caveat", isMeta=True, timestamp="2026-12-15T10:20:00Z")],
        "timed-prompt": [dict(stop, timestamp="2026-12-15T10:00:00Z"), user("go on", timestamp="2026-12-15T10:20:00Z")],
        "untimed": [stop]}[sys.argv[2]]
r = ad.last_reply("s-x", records=rows)
print("%s|%s|%s" % (r["text"], r["api_error"], r["terminal_limit"]) + (
    "|%s|%s" % (r["terminal_limit_at"], r["last_at"]) if sys.argv[2].startswith(("timed", "untimed")) else ""))
PY
}
check "$(lr plain)" "hand over|False|False" "a reply then that entry: the reply, no API error"
check "$(lr error)" "API Error: Connection dropped|True|False" "an API error then that entry: the error's words, still flagged (the S3 landing review)"
check "$(lr quoted-limit)" "You've hit your 5-hour limit|False|False" "an ordinary reply quoting a limit has no error provenance, and is no terminal limit"
check "$(lr synthetic-limit)" "You've hit your 5-hour limit|True|True" "a synthetic limit stop counts as an error without the API error flag, and as the turn's terminal limit"
check "$(lr flagged-limit)" "You've hit your 5-hour limit|True|True" "a flagged limit stop keeps its error provenance"
check "$(lr sidechain-limit)" "Working|False|False" "a sidechain limit cannot replace the main reply, its error provenance or the terminal limit"
check "$(lr nulltext)" "hand over|False|False" "a text block whose text is null: read as empty, the reply before kept"
check "$(lr two-line-limit | tail -1)" "/extra-usage to finish|True|True" "a limit stop with a second line: judged by its start, as dispatch-rc reads it"
check "$(lr limit-new-prompt)" "You've hit your 5-hour limit|True|False" "a new prompt after the stop: no longer the current turn's terminal limit (helm's live rule)"
check "$(lr limit-tool-result)" "You've hit your 5-hour limit|True|True" "a tool result after the stop keeps it current"
check "$(lr limit-meta)" "You've hit your 5-hour limit|True|True" "a meta message after the stop keeps it current"
check "$(lr limit-no-response)" "You've hit your 5-hour limit|True|True" "an unflagged No response requested. after the stop keeps it current"
check "$(lr limit-new-assistant)" "You've hit your 5-hour limit|False|False" "assistant activity after the stop clears both"
check "$(lr string-message)" "You've hit your 5-hour limit|True|False" "a user row whose message is no object reads as a prompt (dispatch-rc's user rule), never raised on (status() would fail)"
check "$(lr torn-assistant)" "You've hit your 5-hour limit|True|True" "an assistant row whose message is no object is skipped, as dispatch-rc's _last_limit_turn skips it: the stop stays current"
check "$(lr timed-meta)" "You've hit your 5-hour limit|True|True|1797328800.0|1797330000.0" "terminal_limit_at is the stop row's own time; a meta row after it moves last_at, never the stop's"
check "$(lr timed-prompt)" "You've hit your 5-hour limit|True|False|None|1797330000.0" "a prompt after the stop: no terminal limit, so no stop time"
check "$(lr untimed)" "You've hit your 5-hour limit|True|True|None|None" "a stop row with no timestamp: current, its time unknown (helm raises it, never waits)"
check "$(b1 s-e-idle 1)" "completed False False False False float" "status() of an ended run: its end, no process"
check "$(b1 s-unknown 1)" "completed False False False False NoneType" "status() of an unknown id: completed, nothing read (B1's)"
check "$(cd / && HARNESS_LAUNCHER=/nonexistent b1 stdin)" "14 working" "as source over stdin with no dispatch-rc: the registry alone answers (alive only, so the reused pid too)"
pt_out=$(python3 - "$B/harness_adapters/claude_code.py" "$HD" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
loader = importlib.machinery.SourceFileLoader("ad", sys.argv[1])
ad = importlib.util.module_from_spec(importlib.util.spec_from_loader("ad", loader)); loader.exec_module(ad)
proj = os.path.join(sys.argv[2], ".claude", "projects", "-pt")
subd = os.path.join(proj, "s-pt", "subagents"); os.makedirs(subd, exist_ok=True)
tu = lambda tid, name, cmd, ts, **kw: dict(type="assistant", timestamp=ts, message={"content": [{"type": "tool_use", "id": tid, "name": name, "input": {"command": cmd}}]}, **kw)
tr = lambda tid, ts, **kw: dict(type="user", timestamp=ts, message={"content": [{"type": "tool_result", "tool_use_id": tid, "content": "ok"}]}, **kw)
open(os.path.join(proj, "s-pt.jsonl"), "w").write(json.dumps(tu("t0", "Agent", "spawn", "2026-11-16T09:45:43Z")) + "\n")
open(os.path.join(subd, "agent-a2b2e92a.jsonl"), "w").write(json.dumps(tu("t1", "Bash", "cp /a /b", "2026-11-16T09:49:21Z", isSidechain=True)) + "\n")
p1 = ad.status("s-pt")["pending_tool"]
open(os.path.join(subd, "agent-a2b2e92a.jsonl"), "a").write(json.dumps(tr("t1", "2026-11-16T09:49:25Z", isSidechain=True)) + "\n")
p2 = ad.status("s-pt")["pending_tool"]
print(p1["tool"], p1["call"], p1["subagent"], p2)
PY
)
check "$pt_out" "Bash cp /a /b agent-a2b2e92a None" "status() pending_tool: reads subagents/agent-*.jsonl unanswered tool_use, and clears once tool_result arrives"

echo "the peer, over a fake ssh"
mkdir -p "$T/peer/.claude/sessions"
python3 - "$T/peer" "${PIDS[0]}" <<'PY'
import json, os, subprocess, sys
home, pid = sys.argv[1], int(sys.argv[2])
ps = " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, env=dict(os.environ, TZ="UTC", LC_ALL="C")).stdout.split())
json.dump(dict(pid=pid, sessionId="p-idle", cwd="/Users/sam/projects/shop", status="idle", procStart=ps, name="shop-bf",
               startedAt=1, statusUpdatedAt=2), open(os.path.join(home, ".claude", "sessions", "%d.json" % pid), "w"))
PY
cat > "$T/ssh" <<EOF
#!/bin/sh
# the last argument is the remote command; run it here as the peer would, reading stdin
for a; do last=\$a; done
[ "\$5" = buildbox-ssh ] || { echo "wrong alias \$5" >&2; exit 255; }
cd / && HOME="$T/peer" HARNESS_HOST=buildbox HARNESS_LAUNCHER="$B/.." exec sh -c "\$last"
EOF
chmod +x "$T/ssh"
HARNESS_SSH="$T/ssh" H list --host buildbox --json > "$T/peer.json"; check "$?" 0 "list --host buildbox exits 0"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(len(d), d[0]["machine"], d[0]["session_id"], d[0]["state"])' "$T/peer.json")" \
      "1 buildbox p-idle idle" "the peer's record, read by the code sent on stdin"
HARNESS_SSH="$T/ssh" H list --host all --json > "$T/all.json"; check "$?" 0 "list --host all exits 0"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(len(d), sorted({x["machine"] for x in d}))' "$T/all.json")" \
      "18 ['buildbox', 'laptop']" "--host all: both machines"
check "$(HARNESS_SSH="$T/ssh" s p-idle --host all | cut -d' ' -f1,2)" "idle p-idle" "status across hosts finds the peer's session"
printf '#!/bin/sh\necho "ssh: connect to host buildbox port 22: Operation timed out" >&2; exit 255\n' > "$T/ssh-down"; chmod +x "$T/ssh-down"
HARNESS_SSH="$T/ssh-down" H list --host all --json > "$T/down.json" 2>"$T/err"; check "$?" 3 "a peer that does not answer: exit 3"
check "$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))))' "$T/down.json")" 17 "... with this Mac's records still printed"
has "$T/err" "buildbox did not answer" "... and the peer named"
check "$(grep -c "has no road" "$T/err")" 0 "... as a host with a road"
# an alias no config entry maps to an address: ssh looks the alias itself up, and no later ask will reach the host
printf '#!/bin/sh\necho "ssh: Could not resolve hostname $5: Temporary failure in name resolution" >&2; exit 255\n' > "$T/ssh-noroad"; chmod +x "$T/ssh-noroad"
HARNESS_SSH="$T/ssh-noroad" H list --host all --json > "$T/noroad.json" 2>"$T/err"; check "$?" 3 "a peer with no road from here: exit 3 too"
has "$T/err" "harness: buildbox has no road from here (ssh buildbox-ssh: the alias resolves to nothing)" "... told apart from one that did not answer"
check "$(grep -c "did not answer" "$T/err")" 0 "... in words of its own"
printf '#!/bin/sh\necho "ssh: Could not resolve hostname buildbox.example: Name or service not known" >&2; exit 255\n' > "$T/ssh-mapped"; chmod +x "$T/ssh-mapped"
HARNESS_SSH="$T/ssh-mapped" H list --host all --json > /dev/null 2>"$T/err"
has "$T/err" "buildbox did not answer" "an alias mapped to a name that does not resolve now: a road that is down"
HARNESS_HOST=buildbox H list --host all --json > /dev/null 2>&1; check "$?" 0 "from the build Mac, all is the build Mac alone (no ssh back)"

TODAY=$(date +%Y-%m-%d)

echo "run: the rules every harness shares (exit 2, nothing started)"
mkrepo "$T/projects/site" "# Test repository"
mkrepo "$T/projects/oss/lib" "# Test repository"
mkrepo "$T/projects/overlay" "# Test repository"
# the overlay is named by a config dir's marker (B14b): the suite's, plus the marker and the core's keys
rm -rf "$T/config-ovl"; cp -R "$T/config" "$T/config-ovl"; echo "$T/projects/overlay" > "$T/config-ovl/regatta/overlay"
for k in guarded orca-deny log-dir; do [ -e "$T/config-ovl/regatta/$k" ] || echo "$T/$k" > "$T/config-ovl/regatta/$k"; done
[ -e "$T/config-ovl/regatta/projects" ] || echo "$T/projects" > "$T/config-ovl/regatta/projects"
echo site > "$T/config/wharf-runs/public-repos"   # the repos Codex stays out of: a key, never a name in code
: > "$STUB_CODEX_CALLS"; : > "$STUB_ORCA_CALLS"
H run --harness codex --prompt x --cwd "$T/projects/site-wt" > /dev/null 2>"$T/err"; check "$?" 2 "Codex in site (a worktree of it): refused"
has "$T/err" "a public repo" "  naming the rule"
H run --harness codex --prompt x --cwd "$T/projects/oss/lib-wt" > /dev/null 2>&1; check "$?" 2 "Codex in a repo under oss/: refused"
# Orca's two codex roads meet the same rule (codex_in()'s agent arm): their exit alone proves nothing, as guard's later refusals exit 2 too
REGATTA_CONFIG="$T/config-ovl" H run --harness orca --agent codex --name t --prompt x --repo "$T/projects/oss/lib" > /dev/null 2>"$T/err"; check "$?" 2 "an Orca codex worker in a repo under oss/: refused"
has "$T/err" "a public repo" "  by the public-repo rule"
H run --harness codex --runner orca --name t --prompt x --repo "$T/projects/site" > /dev/null 2>"$T/err"; check "$?" 2 "codex through Orca (--runner orca) in a repo public-repos names: refused"
has "$T/err" "a public repo" "  by the public-repo rule"
check "$(wc -c < "$STUB_CODEX_CALLS" | tr -d ' ')/$(grep -c worktree "$STUB_ORCA_CALLS")" "0/0" "  codex never ran, Orca made no worktree"
# the overlay's own checkout is private, not public (the owner, 2026-11-24): Codex builds its work as any private repo's,
# so no public-repo refusal there, while oss/ above keeps it; the probe is public_repo itself, nothing started
pub() { REGATTA_CONFIG="$1" python3 -B -c 'import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("harness_probe", sys.argv[1]); h = u.module_from_spec(u.spec_from_loader("harness_probe", l)); l.exec_module(h)
print(h.public_repo(sys.argv[2]))' "$B/harness" "$2" 2>>"$T/err"; }
check "$(pub "$T/config-ovl" "$T/projects/overlay")" "False" "the overlay's checkout: not a public repo for Codex"
check "$(pub "$T/config-ovl" "$T/projects/oss/lib")" "True" "  a repo under oss/ with the same config: still public"
check "$(pub "$T/config" "$T/projects/site")" "True" "  a repo public-repos names: still public"
mv "$T/config/wharf-runs/public-repos" "$T/config/public-repos.keep"
H run --harness codex --prompt x --cwd "$T/projects/oss/lib-wt" > /dev/null 2>"$T/err"; check "$?" 2 "no public-repos key: oss/ still refused"
has "$T/err" "wharf-runs/public-repos is not set" "  with one stderr line saying the key is missing"
mv "$T/config/public-repos.keep" "$T/config/wharf-runs/public-repos"
H run --prompt x > /dev/null 2>&1; check "$?" 2 "no --cwd or --repo: refused"

echo "claude-code V1: dispatch --start, detached, under the harness's own session id"
H run --prompt "do the thing" --cwd "$T/projects/site-wt" --name v1-probe --model sonnet --effort medium --model-why "measure this pair" --account acct-a --account-why "owns this fixture" --json > "$T/run.json" 2>"$T/err"
check "$?" 0 "run exits 0 (claude-code in site: only Codex stays out)"
SID=$(jget "$T/run.json" 'd["session_id"]')
has "$STUB_DISPATCH_CALLS" "--start do the thing $T/projects/site-wt v1-probe --session-id $SID --model sonnet --effort medium --account acct-a --model-why measure this pair --account-why owns this fixture" \
    "dispatch --start PROMPT DIR NAME --session-id <ours>, with model and login pin reasons"
check "$(jget "$T/run.json" '(d["harness"], d["state"], d["native"]["topic"], d["branch"])')" \
      "('claude-code', 'submitted', 'v1-probe', 'claude/laptop/2026-10-14-w')" "the record, read back: submitted (no registry entry yet), its run's topic and branch"
kill -0 "$(jget "$T/run.json" 'd["pid"]')" 2>/dev/null; check "$?" 0 "  the run outlives the call that started it"
check "$([ "$(tr -d ' \n' < "$STUB_PIDS.sid")" != "$(python3 -c 'import os; print(os.getsid(0))')" ] && echo own)" "own" \
      "  dispatch --start runs in a session of its own (setsid): detached from the caller's"
has "$T/run.json" "\"log\": \"$T/hlogs/" "  dispatch's output in a log of its own"
H run --prompt x --cwd "$T/projects/site" > /dev/null 2>"$T/err"; check "$?" 2 "a --cwd on main, not claude/*: refused"
STUB_DISPATCH_FAIL="3 other runs are busy" H run --prompt x --cwd "$T/projects/site-wt" --name f > /dev/null 2>"$T/err"
check "$?" 1 "dispatch says FAILED: exit 1"
has "$T/err" "3 other runs are busy" "  with dispatch's own line"
H run --branch claude/laptop/2026-10-14-seeded --repo "$REPO" --on buildbox --json > "$T/seed.json" 2>"$T/err"; check "$?" 0 "--branch: a seeded run"
has "$STUB_DISPATCH_CALLS" "claude/laptop/2026-10-14-seeded --repo $(cd "$REPO" && pwd -P) --pin buildbox --why harness: the run record names this host" "  is dispatch BRANCH --repo --pin --why: the record names that machine, so a pin with its reason id harness (dispatch-queue S12: --on is a preference; pin-needs-reason: held where the host declares harness)"
check "$(jget "$T/seed.json" '(d["state"], d["session_id"], d["title"], d["machine"])')" "('submitted', None, 'seeded', 'buildbox')" \
      "  submitted, no id until it fires (status finds it by topic), on the host named"
H run --branch claude/laptop/2026-10-14-seeded --repo "$REPO" --on here --json > "$T/seedh.json" 2>/dev/null
check "$(jget "$T/seedh.json" 'd["machine"]')" "laptop" "  --on here: this Mac's name on the record, never the word"
H run --prompt x --cwd "$T/projects/site-wt" --on buildbox > /dev/null 2>&1; check "$?" 2 "--on with --prompt: refused (a peer's runs start through a seeded branch)"

echo "claude-code V2: dispatch --start --resume [--fork]"
H resume s-e-idle --prompt "go on" --model sonnet --model-why "repeat the measurement" --json > "$T/res.json" 2>"$T/err"; check "$?" 0 "continue an ended run"
has "$STUB_DISPATCH_CALLS" "--start go on $REPO e-idle --resume s-e-idle --model sonnet --model-why repeat the measurement" "  dispatch --start in its directory, named by its topic, --resume ID and model reason"
check "$(jget "$T/res.json" '(d["session_id"], d["native"]["resumed_from"])')" "('s-e-idle', 's-e-idle')" "  the same session, resumed_from naming it"
H resume s-e-cancel --prompt again --fork --json > "$T/fork.json" 2>"$T/err"; check "$?" 0 "--fork an ended run"
NEW=$(jget "$T/fork.json" 'd["session_id"]')
has "$STUB_DISPATCH_CALLS" "--start again $REPO e-cancel-fork --resume s-e-cancel --fork --session-id $NEW" "  --resume ID --fork --session-id NEW, under a name of its own"
check "$(jget "$T/fork.json" 'd["native"]["resumed_from"]')/$([ "$NEW" != s-e-cancel ] && echo new)" "s-e-cancel/new" "  a new id, resumed_from the old"
H status s-e-idle --json > "$T/st.json"; check "$(jget "$T/st.json" 'd["native"].get("resumed_from")')" "s-e-idle" "status of a continued id: the live run, not the old one"
H resume s-busy --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "a live session is not continued beside itself"
has "$T/err" "stop it first" "  saying what to do"
H resume s-busy --prompt x --fork > /dev/null 2>&1; check "$?" 2 "nor forked mid-turn"
H resume s-nothing --prompt x > /dev/null 2>&1; check "$?" 1 "continuing nothing: exit 1"
RB=$(git -C "$REPO" symbolic-ref --short HEAD); git -C "$REPO" checkout -q -b not-claude
H resume s-e-cancel --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "continue in a directory not on a claude/* branch: refused, as run is"
has "$T/err" "not a claude/* branch" "  saying why"
git -C "$REPO" checkout -q -b "$RB"

echo "claude-code V5: dispatch --end, then the record's end"
echo x > "$T/projects/site-wt/abc.txt"
H stop "$SID" --json > "$T/stop.json" 2>"$T/err"; check "$?" 0 "stop exits 0"
check "$(jget "$T/stop.json" '"abc.txt" in d["files_changed"]')" "True" "  files_changed names a changed file whole (git status's first column kept)"
has "$STUB_DISPATCH_CALLS" "--end v1-probe --repo $T/projects/site" "  dispatch --end TOPIC --repo REPO"
check "$(jget "$T/stop.json" '(d["state"], d["stop_reason"], d["session_id"] == "'"$SID"'")')" "('canceled', 'ended by dispatch --end (was busy)', True)" \
      "  the exit report: canceled, dispatch's reason"
check "$(jget "$T/stop.json" 'sorted(set(["session_id", "state", "stop_reason", "last_message", "turns", "cost", "started_at", "ended_at", "files_changed"]) - set(d))')" \
      "[]" "  with every key of the contract's exit report"
H stop s-busy > /dev/null 2>"$T/err"; check "$?" 2 "a session with no run record (the owner's own) is not stopped"
has "$T/err" "no dispatch run" "  saying so"
H stop s-busy --host buildbox > /dev/null 2>&1; check "$?" 1 "stop on a peer: refused (this Mac only)"

echo "orca V1: Orca makes the worktree; the branch is named Atlas's way before any worker starts"
mkrepo "$T/scratch" "# Test repository"
: > "$STUB_ORCA_CALLS"
STUB_ORCA_PREFIX="claude/laptop/claude-laptop-" H run --harness orca --agent claude --repo "$T/scratch" --name probe \
  --prompt "reply DONE and stop" --model opus --effort high --json > "$T/o.json" 2>"$T/err"
check "$?" 0 "run --harness orca exits 0"
DID=$(jget "$T/o.json" 'd["session_id"]'); OWT=$(jget "$T/o.json" 'd["cwd"]')
check "$(jget "$T/o.json" '(d["harness"], d["branch"], d["native"].get("renamed_from"))')" \
      "('orca', 'claude/laptop/$TODAY-probe', 'claude/laptop/claude-laptop-$TODAY-probe')" "Orca's own branch name renamed to claude/<host>/<date>-<topic>"
check "$(git -C "$OWT" symbolic-ref --short HEAD)" "claude/laptop/$TODAY-probe" "  as git has it in the worktree"
has "$STUB_ORCA_CALLS" "worktree create --name $TODAY-probe --repo repo-1 --no-parent" "  the worktree named <date>-<topic>, bare (Orca adds its prefix)"
check "$(awk '/worktree create/ {w=NR} /worker-start/ {s=NR} END {print (w && s > w) ? "after" : "before"}' "$STUB_ORCA_CALLS")" "after" "  the worker starts after the worktree exists"
has "$STUB_ORCA_CALLS" "orchestration run-create --objective claude/laptop/$TODAY-probe (bin/harness run) --from term_shell" "  a Run, coordinated from the worktree's shell"
has "$STUB_ORCA_CALLS" "--agent claude --run run_1 --from term_shell --task-title claude/laptop/$TODAY-probe --model opus --effort high" "  worker-start with the agent, model and effort asked"
check "$(grep -c 'ELECTRON_RUN_AS_NODE=1' "$STUB_ORCA_CALLS")/$(grep -c 'ELECTRON_RUN_AS_NODE=unset' "$STUB_ORCA_CALLS")" \
      "0/$(wc -l < "$STUB_ORCA_CALLS" | tr -d ' ')" "  ELECTRON_RUN_AS_NODE cleared for every orca call (the caller had it set)"
check "$(jget "$T/o.json" 'd["state"]')" "working" "  unverifiable liveness, nothing waiting: working (absence is no verdict)"
H run --harness orca --repo "$T/scratch" --name probe --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "the same branch again: refused"
H run --harness orca --repo "$T/scratch" --name p2 --prompt x --effort high > /dev/null 2>&1; check "$?" 2 "--effort without --model: refused (Orca's rule)"
H run --harness orca --repo "$T/scratch" --name p3 --prompt x --agent gemini > /dev/null 2>&1; check "$?" 2 "an agent Orca is not driven with here: refused"

echo "orca V3/V4: Orca's word for settlement, the agent's own word for a live worker"
H status "$DID" --json > "$T/os.json"; check "$(jget "$T/os.json" '(d["state"], d["title"], d["native"]["agent"], d["model"])')" \
  "('working', '$TODAY-probe', 'claude', 'opus')" "status by dispatch id: working, the agent and model from worker-show"
check "$(H status "$TODAY-probe" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')" "$DID" "status by the branch's last part"
# its claude, as Claude Code's registry showed the probe's: parked on a permission prompt
sleeper; python3 - "$HD" "${PIDS[${#PIDS[@]}-1]}" "$OWT" <<'PY'
import json, os, subprocess, sys
home, pid, cwd = sys.argv[1], int(sys.argv[2]), sys.argv[3]
ps = " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, env=dict(os.environ, TZ="UTC", LC_ALL="C")).stdout.split())
json.dump(dict(pid=pid, sessionId="s-orca-inner", cwd=cwd, status="waiting", waitingFor="permission prompt", procStart=ps,
               kind="interactive", entrypoint="sdk-ts", startedAt=1, statusUpdatedAt=2), open(os.path.join(home, ".claude", "sessions", "%d.json" % pid), "w"))
PY
H status "$DID" --json > "$T/os.json"
check "$(jget "$T/os.json" '(d["state"], d["attention"]["kind"], d["native"]["agent_session"])')" "('input-required', 'permission', 's-orca-inner')" \
      "a worker whose claude waits on a permission prompt: input-required, joined to that session"
H list --harness orca --json > "$T/ol.json"; check "$(jget "$T/ol.json" '[(r["session_id"], r["state"]) for r in d]')" "[('$DID', 'input-required')]" "list --harness orca: the one live worker"
has "$STUB_ORCA_CALLS" "orchestration worker-list --include-remote --limit 100" "  worker-list --include-remote: a worker on a paired host is listed, not unverifiable (wharf-on-orca S3)"
: > "$STUB_ORCA_CALLS"
cp "$T/orca.state" "$T/orca-s3.state"   # a copy: the start below must not add a worker to the cases after it
check "$(STUB_ORCA_STATE="$T/orca-s3.state" python3 - "$B" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("orca_s3", sys.argv[1] + "/harness_adapters/orca.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
did, res, own = m.start(None, {"agent": "claude", "prompt": "p", "ship": "s", "account": "auto"}, "path:/remote/wt",
                        "run_1", "term_shell", ("acct-a", {}), title="t", on="buildbox")
print(bool(did), own)
PY
)" "True None" "start(on=…): a Dispatch, and no terminal of ours (one would open on this Mac)"
has "$STUB_ORCA_CALLS" "orchestration worker-start --spec p --on buildbox --worktree path:/remote/wt --agent claude --run run_1" "  worker-start --on the host, Orca's own launch"
check "$(grep -c '^terminal create' "$STUB_ORCA_CALLS")" "0" "  no login terminal of ours"

echo "orca: the app is up by its process, on a Mac and on a Linux yard; the CLI per OS"
mkdir -p "$T/pgrep-bin" "$T/orca-path"
printf '#!/bin/sh\n[ "$1" = -f ] || exit 2\ngrep -qE -- "$2" "$STUB_PROCS"\n' > "$T/pgrep-bin/pgrep"; chmod +x "$T/pgrep-bin/pgrep"
printf '#!/bin/sh\nexit 0\n' > "$T/orca-path/orca"; printf '#!/bin/sh\nexit 0\n' > "$T/orca-path/orca-ide"; chmod +x "$T/orca-path/orca" "$T/orca-path/orca-ide"
cat > "$T/app_up.py" <<'PY'
import importlib.util, os, sys
spec = importlib.util.spec_from_file_location("orca_up", sys.argv[1] + "/harness_adapters/orca.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
if sys.argv[2] == "bin":
    b = m._bin(); print(os.path.basename(b) if b else None); sys.exit(0)
if sys.argv[2] == "linux":   # each later argument is one process's argv, words split on spaces
    root = sys.argv[3]
    for n, line in enumerate(sys.argv[4:], 100):
        os.makedirs("%s/%d" % (root, n), exist_ok=True)
        with open("%s/%d/cmdline" % (root, n), "wb") as f:
            f.write(b"\0".join(w.encode() for w in line.split(" ")) + b"\0")
    os.makedirs(root + "/self", exist_ok=True)   # not a pid: skipped
    m.PROC = root
print(m._app_up())
PY
up_linux() { n=$((n+1)); env -u HARNESS_ORCA HARNESS_ORCA_PLATFORM=linux python3 "$T/app_up.py" "$B" linux "$T/proc$n" "$@"; }
up_mac() { printf '%s\n' "$1" > "$T/procs"; env -u HARNESS_ORCA HARNESS_ORCA_PLATFORM=darwin STUB_PROCS="$T/procs" PATH="$T/pgrep-bin:$PATH" python3 "$T/app_up.py" "$B" mac; }
n=0
SRV="/opt/Orca/orca-ide /opt/Orca/resources/app.asar.unpacked/out/cli/index.js"
check "$(up_linux "/sbin/init" "$SRV serve --pairing-address 192.0.2.7")" "True" "  Linux: the headless server, as the yard node runs it"
check "$(up_linux "/opt/Orca/orca-ide --no-sandbox")" "True" "  Linux: the desktop app from the .deb"
check "$(up_linux "/srv/orca/orca-ide /srv/orca/resources/app.asar.unpacked/out/cli/index.js serve --pairing-address 192.0.2.7")" "True" "  Linux: the server installed elsewhere"
check "$(up_linux "$SRV orchestration worker-list --json" "$SRV status --json")" "False" "  Linux: a CLI call in flight is not Orca up"
check "$(up_linux "/bin/bash /opt/Orca/resources/bin/orca-ide serve" "pgrep -f /opt/Orca/orca-ide serve")" "False" "  Linux: the launcher's bash step, a probe naming the path: not Orca"
check "$(up_linux "/usr/bin/python3 /usr/bin/orca --replace")" "False" "  Linux: the GNOME screen reader is not Orca"
check "$(up_mac '/Applications/Orca.app/Contents/MacOS/Orca')" "True" "  macOS: the app bundle"
check "$(up_mac 'zsh -c pgrep -f /Applications/Orca.app/Contents/MacOS/Orca')" "False" "  macOS: a shell naming the path is not Orca"
check "$(env -u HARNESS_ORCA HARNESS_ORCA_PLATFORM=darwin PATH="$T/no-such-dir" "$(command -v python3)" "$T/app_up.py" "$B" mac)" "False" "  macOS: no pgrep: down, not a crash"
check "$(env -u HARNESS_ORCA HARNESS_ORCA_PLATFORM=linux PATH="$T/orca-path" "$(command -v python3)" "$T/app_up.py" "$B" bin)" "orca-ide" "  Linux: the CLI is orca-ide, never a bare orca"
check "$(env -u HARNESS_ORCA HARNESS_ORCA_PLATFORM=linux PATH="$T/no-such-dir" "$(command -v python3)" "$T/app_up.py" "$B" bin)" "None" "  Linux: no orca-ide, no CLI"
check "$(env -u HARNESS_ORCA HARNESS_ORCA_PLATFORM=darwin PATH="$T/orca-path" "$(command -v python3)" "$T/app_up.py" "$B" bin)" "orca" "  macOS: orca on PATH, as before"

echo "orca: --full on an orchestration call where this Orca's help lists it (the concise view of Orca 1.4.259 at the latest)"
mkdir -p "$T/orca-full"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "$STUB_FULL_CALLS"\ncase "$*" in *--help*) [ -n "$STUB_FULL_HELP" ] && printf "  %%s  print the whole record\\n" "$STUB_FULL_HELP"; exit 0;; esac\nif [ -n "$STUB_FULL_OUT" ]; then printf "%%s\\n" "$STUB_FULL_OUT"; else echo {}; fi\nexit "${STUB_FULL_RC:-0}"\n' > "$T/orca-full/orca"
chmod +x "$T/orca-full/orca"
cat > "$T/full.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("orca_full", sys.argv[1] + "/harness_adapters/orca.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m._call(None, ["orchestration", "task-list", "--run", "r1"]); m._call(None, ["orchestration", "run-show", "--run", "r1"]); m._call(None, ["status"])
PY
full_calls() { : > "$T/full.calls"; env HARNESS_ORCA="$T/orca-full/orca" STUB_FULL_CALLS="$T/full.calls" STUB_FULL_HELP="$1" python3 "$T/full.py" "$B" >/dev/null 2>&1; tr '\n' '|' < "$T/full.calls"; }
check "$(full_calls --full)" "orchestration task-list --help|orchestration task-list --run r1 --json --full|orchestration run-show --run r1 --json --full|status --json|" \
      "  help lists --full: every orchestration call gets it, probed once, a non-orchestration call none"
check "$(full_calls '')" "orchestration task-list --help|orchestration task-list --run r1 --json|orchestration run-show --run r1 --json|status --json|" \
      "  an older Orca without the flag: nothing new on any call"
check "$(full_calls --full-tree)" "orchestration task-list --help|orchestration task-list --run r1 --json|orchestration run-show --run r1 --json|status --json|" \
      "  a longer flag in the help (--full-tree) is not --full"
cat > "$T/full_start.py" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("orca_fs", sys.argv[1] + "/harness_adapters/orca.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
res, err = m._call(None, ["orchestration", "worker-start", "--spec", "p"])
print("err" if err else "ok", err.split(": ", 1)[-1] if err else res.get("state"))
PY
full_start() { : > "$T/full.calls"; env HARNESS_ORCA="$T/orca-full/orca" STUB_FULL_CALLS="$T/full.calls" STUB_FULL_HELP="$1" STUB_FULL_OUT="$2" STUB_FULL_RC="$3" python3 "$T/full_start.py" "$B" 2>&1; }
check "$(full_start --full '{"ok":true,"result":{"dispatchId":"d1","state":"start_failed","lastError":"no login"}}' 1)" "err failed (exit 1: no login)" \
      "  --full: a failed worker-start (ok:true, exit 1) is a failure, never the Dispatch it names"
check "$(full_start --full '{"ok":true,"result":{"dispatchId":"d1","state":"outcome_unknown","turnStart":"unobserved"}}' 1)" "ok outcome_unknown" \
      "  --full: Orca's unobserved turn start (exit 1) stays a start, never resent"
check "$(full_start '' '{"ok":true,"result":{"dispatchId":"d1","state":"ready"}}' 1)" "ok ready" \
      "  without --full the envelope's ok decides, as before"

echo "orca V2: a chat worker's next turn goes by orchestration send"
H resume "$DID" --prompt "and again" --json > "$T/or.json" 2>"$T/err"; check "$?" 0 "continue exits 0"
has "$STUB_ORCA_CALLS" "orchestration send --to dispatch:$DID --from term_shell --subject bin/harness resume --body and again --type dispatch" \
    "  orchestration send to the dispatch, from the Run's coordinator (terminal send refuses a chat worker)"
check "$(jget "$T/or.json" 'd["native"]["sent"]')" "orchestration send: message msg_1" "  the message id read back"
H resume "$DID" --prompt x --fork > /dev/null 2>&1; check "$?" 2 "--fork: refused (Orca has none)"

echo "orca V5: worker-stop, then the release Orca's nextAction names"
H stop "$DID" --json > "$T/ost.json" 2>"$T/err"; check "$?" 0 "stop exits 0"
check "$(jget "$T/ost.json" '(d["state"], d["stop_reason"], d["native"]["stopped_by"], d["native"]["terminal_state"], d["last_message"])')" \
      "('canceled', 'stopped', 'worker-stop, worker-release', 'released', 'DONE')" "canceled (a stop, not a failure), released, its last reply"
grep -q "worktree rm" "$STUB_ORCA_CALLS"; check "$?" 1 "  the worktree is never removed"
check "$(H list --harness orca --json | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')" "0" "  and the list has no live worker left"
H status "$DID" --json > "$T/os.json"; check "$(jget "$T/os.json" 'd["state"]')" "canceled" "  status still reads it canceled once released"
check "$(H list --harness orca --unsettled --json | python3 -c 'import json,sys; print([(r["session_id"], r["state"]) for r in json.load(sys.stdin)])')" "[('$DID', 'canceled')]" \
      "  list --unsettled keeps it: a Dispatch that did not complete (bin/stalls.py's read, B8)"
H retry "$DID" > /dev/null 2>"$T/err"; check "$?" 2 "  retry of a stopped worker: refused (only a failed attempt is retried)"
grep -q "retry-of" "$STUB_ORCA_CALLS"; check "$?" 1 "  and Orca was never asked to start one"

echo "codex V1: codex exec --json under a detached wrapper"
CW="$T/scratch-wt"; : > "$STUB_CODEX_CALLS"
# the run's scratch dir (its TMPDIR, writable under the fence) lands here, not in /private/tmp
export HARNESS_CODEX_SCRATCH="$T/cxs"; mkdir -p "$HARNESS_CODEX_SCRATCH"
# an attended caller, pinned: with no session, no terminal app and no tty (CI, launchd) a start reads unattended
HC() { CLAUDE_CODE_SESSION_ID=sess-attended H "$@"; }
# A registry that reads and lists no scope: with no file a build stays offline, and these cases are an open repo's
echo '{}' > "$T/open-reg.json"; export CLAUDE_REPOS_JSON="$T/open-reg.json"
FENCE="-c default_permissions=\"regatta-fence\" -c permissions.regatta-fence.extends=\":workspace\" -c permissions.regatta-fence.filesystem={"
STUB_CODEX_THREAD=th-aaaa0001 HC run --harness codex --cwd "$CW" --name cx --prompt "reply DONE" --model gpt-6 --effort high --json > "$T/c.json" 2>"$T/err"
check "$?" 0 "run --harness codex exits 0"
check "$(jget "$T/c.json" '(d["harness"], d["session_id"], d["branch"])')" "('codex', 'th-aaaa0001', 'claude/laptop/2026-10-14-w')" "  the thread id read from codex's first event"
has "$STUB_CODEX_CALLS" "codex exec --json --approve-for-me -C $CW $FENCE" "  exec --json --approve-for-me -C, then the fence's permissions profile (vendor-fence, F2)"
has "$STUB_CODEX_CALLS" "\"$HD/.claude\"=\"deny\"" "    the Claude login denied"
has "$STUB_CODEX_CALLS" "\"$HD/Library\"=\"deny\"" "    Library denied as a whole, including shared checks and future entries"
hasnt "$STUB_CODEX_CALLS" "\"$HD\"=\"deny\"" "    git can still stat the home on the way to its config"
has "$STUB_CODEX_CALLS" "\"$CW\"=\"write\"" "    the worktree writable"
has "$STUB_CODEX_CALLS" "\"$HARNESS_CODEX_SCRATCH/codex-run-" "    and the run's scratch dir"
# Off on every platform until a live case proves the read fence there
# (docs/todo-parked-2026-12-27.md [codex-egress-live]): _launch asks the platform first, so the build home is
# never tried. The online road is test_codex_profile.py's
why="until a live case proves the read fence"
has "$STUB_CODEX_CALLS" "} -c permissions.regatta-fence.network={enabled=false}" "    the network key after the filesystem table, off here"
has "$T/err" "$why" "    saying why ($(uname))"
hasnt "$STUB_CODEX_CALLS" "\"$HD/Library/Caches/check-runs\"=\"write\"" "    shared logs and pass records stay closed"
has "$STUB_CODEX_CALLS" "} -m gpt-6 -c model_reasoning_effort=\"high\" -" "  model and effort after it, the prompt from stdin"
has "$STUB_CODEX_CALLS" "stdin: reply DONE" "  the prompt on stdin"
grep -q -- "--dangerously-bypass-approvals-and-sandbox" "$STUB_CODEX_CALLS"; check "$?" 1 "  never --dangerously-bypass-approvals-and-sandbox"
hasnt "$STUB_CODEX_CALLS" "--dangerously-bypass-hook-trust" "  no hook-trust bypass for a build offline from the login's home"
has "$STUB_CODEX_CALLS" 'shell_environment_policy.inherit="core"' "  shells inherit the core environment, without credential channels"
has "$STUB_CODEX_CALLS" "--disable apps" "  attended too: the account apps off, as the run is detached and its approvals go to auto-review (landing review, F3)"
grep -q -- "--ephemeral" "$STUB_CODEX_CALLS"; check "$?" 1 "  no --ephemeral unless asked"
has "$STUB_CODEX_CALLS" "env: RU=unset CU=unset SID=unset PH=codex TMP=$HARNESS_CODEX_SCRATCH/codex-run-" \
  "  the child: no marker (attended), no CLAUDE_CODE_SESSION_ID (helmlib.harness() misread it), PLAN_HARNESS=codex, TMPDIR its scratch"
mkdir -p "$T/caller-tmp"; : > "$STUB_CODEX_CALLS"
TMPDIR="$T/caller-tmp" STUB_CODEX_THREAD=th-aaaa00t1 HC run --harness codex --cwd "$CW" --name cxt --prompt x > /dev/null 2>"$T/err"
check "$?" 0 "a caller with a TMPDIR of its own starts"
has "$STUB_CODEX_CALLS" "TMP=$HARNESS_CODEX_SCRATCH/codex-run-" "  exec: the child's TMPDIR is the scratch, never the caller's (:workspace makes the inherited one writable)"
has "$STUB_CODEX_CALLS" "\"$(cd "$T/caller-tmp" && pwd -P)\"=\"deny\"" "  and the caller's own TMPDIR denied"
cx_state() {   # the thread's state once it reads $2, or what it read last ($3 tries, 0.2 s apart: 4 s by default)
  local s="" i
  for i in $(seq 1 "${3:-20}"); do
    s=$(H status "$1" --harness codex --json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"])' 2>/dev/null)
    [ "$s" = "$2" ] && break; sleep 0.2
  done; echo "$s"
}
check "$(cx_state th-aaaa0001 completed)" "completed" "the run ends by itself: completed (exit 0)"
H stop th-aaaa0001 --json > "$T/cst.json"; check "$(jget "$T/cst.json" '(d["state"], d["last_message"], d["turns"], d["stop_reason"])')" \
  "('completed', 'DONE', 1, 'exit 0')" "stop on an ended run: its exit report, the reply and the turns the wrapper counted"
check "$(jget "$T/cst.json" '(d["cost"]["input_tokens"], d["cost"]["output_tokens"], d["cost"]["usd"])')" "(1, 1, None)" \
  "  cost: the turns' usage summed, no price for a plan login (F11)"
check "$(H status th-aaaa0001 --harness codex --json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["model"], d["effort"])')" "gpt-6 high" \
  "  the model and effort it ran with (the request's, where Codex's store has no thread)"
cx_state th-aaaa00t1 completed > /dev/null   # the caller's-TMPDIR case's run: its wrapper removes its scratch too
check "$(ls "$HARNESS_CODEX_SCRATCH" | grep -c codex-run-)" 0 "  the run's scratch dir removed at its end"
H run --harness codex --cwd "$T/scratch" --prompt x > /dev/null 2>&1; check "$?" 2 "--cwd on main: refused"

echo "codex pass mode (Evolve's scope pass on a vendor, 2026-12-18): the primary checkout on main, its hooks the one wall"
# a pass's caller carries no Claude session words (weekly-run drops them): harness refuses a Claude session's tool call
HP() { env -u CLAUDE_CODE_SESSION_ID -u CLAUDECODE python3 "$T/bounded.py" "${H_LIMIT:-60}" "$B/harness" "$@"; }
# on Linux a pass runs only as a builder user walled off from its owner (D1-B, agy's builder_wall): the cases' receipt
# names an owner whose home this user cannot read, as test_agy.sh's does
printf '{"owner": "nobody"}\n' > "$T/cx-receipt"; export HARNESS_CODEX_RECEIPT="$T/cx-receipt"
: > "$STUB_CODEX_CALLS"
HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "a pass in a primary checkout that never opted in to the checkpoint hook: refused (the landing review, 2026-12-19)"
has "$T/err" "never opted in" "  saying so"
mkdir -p "$T/scratch/.claude"; printf '{"checkpoint": true}\n' > "$T/scratch/.claude/workflow.json"
: > "$STUB_CODEX_CALLS"; mkdir -p "$HD/.codex"; echo "{}" > "$HD/.codex/hooks.json"   # hooks of the owner's, none of ours
HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "a pass with no vendor-hooks entry in the login's hooks.json: refused (the guards are its one wall)"
has "$T/err" "no regatta guards entry" "  saying so"
python3 - "$B/../../lighthouse/bin/vendor-hooks" "$HD/.codex/hooks.json" <<'PY'
import importlib.machinery, importlib.util, json, sys
ld = importlib.machinery.SourceFileLoader("vh_pass", sys.argv[1])
vh = importlib.util.module_from_spec(importlib.util.spec_from_loader("vh_pass", ld)); ld.exec_module(vh)
open(sys.argv[2], "w").write(json.dumps(vh.plan_codex({})[0]) + "\n")
PY
rm -f "$T/scratch/kid.pid"
: > "$STUB_CODEX_CALLS"
STUB_CODEX_HOOKS_OFF=1 HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "the entry in hooks.json but Codex's own listing has the guard turned off (config.toml's hooks.state): refused"
has "$T/err" "the regatta guard disabled" "  saying so (the landing review's fix round, 2026-12-22)"
check "$(wc -c < "$STUB_CODEX_CALLS" | tr -d ' ')" 0 "  codex never ran"
STUB_CODEX_KID=1 STUB_CODEX_THREAD=th-pppp0001 HP run --harness codex --mode pass --cwd "$T/scratch" --name cxp --prompt x --json > "$T/cp.json" 2>"$T/err"
check "$?" 0 "with the entry: a pass in the primary checkout on main starts"
has "$STUB_CODEX_CALLS" "codex exec --json --dangerously-bypass-approvals-and-sandbox --dangerously-bypass-hook-trust --enable hooks -C $T/scratch --disable" \
  "  CODEX_USE's pass column: no approvals, no sandbox, its hooks on and trusted, in the primary checkout"
has "$STUB_CODEX_CALLS" "-c mcp_servers={}" "  the build's features off, every MCP server off"
grep -q -- "--approve-for-me" "$STUB_CODEX_CALLS"; check "$?" 1 "  no --approve-for-me"
grep -q -- "regatta-fence" "$STUB_CODEX_CALLS"; check "$?" 1 "  and no fence profile"
check "$(cx_state th-pppp0001 completed)" "completed" "  and ends completed"
# what its shell left running ends with it: a pass's codex leads its own group, killed whole as research's is
# (gone or a zombie: a container's init may reap nothing, and kill -0 answers for a zombie)
sleep 0.5; KP=$(cat "$T/scratch/kid.pid" 2>/dev/null); st=no-kid
[ -z "$KP" ] || { st=$(ps -o stat= -p "$KP" 2>/dev/null | tr -d ' '); case "$st" in ""|Z*) st=gone ;; *) st=alive ;; esac; }
check "$st" "gone" "  what the pass's shell left running is gone once it ends"
rm -f "$T/scratch/kid.pid"
grep -q "env: RU=unset" "$STUB_CODEX_CALLS"; check "$?" 1 "  its child carries the unattended marker (the guards' deny lists answer it)"
cat > "$T/account-pass" <<PY
#!/usr/bin/env python3
import json, os, sys
open("$T/account-pass.calls", "a").write(" ".join(sys.argv[1:]) + "\n")
print(json.dumps({"account": "codex-x", "provider": "codex", "home": "$HD/.codex", "skipped": [], "owns": True}))
PY
chmod +x "$T/account-pass"; : > "$T/account-pass.calls"
HARNESS_ACCOUNT="$T/account-pass" STUB_CODEX_THREAD=th-pppp0002 HP run --harness codex --mode pass \
  --cwd "$T/scratch" --name cxp-acct --prompt x --account codex-y --json > "$T/cpa.json" 2>"$T/err"
check "$?" 0 "  a codex pass whose --account differs from account pick: starts on the pick's login"
check "$(cx_state th-pppp0002 completed)" "completed" "  and ends completed"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("account"))' "$T/cpa.json")" "codex-x" "  on account pick's login"
has "$T/account-pass.calls" "--prefer codex-y" "  still handed --prefer codex-y to account pick"
check "$(grep -c '^harness: --account ' "$T/err")" "1" "  saying so on one line"
has "$T/err" "harness: --account codex-y: account pick names codex-x, not it (no room, or not this repo's): using codex-x" "  naming both and the login used"
: > "$STUB_CODEX_CALLS"
# who may start one (the landing review, 2026-12-18): an owner-side job, never a run's child or an unattended caller
CLAUDE_UNATTENDED=dispatch HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from an unattended caller: refused"
has "$T/err" "an owner-side job" "  as an owner-side job's alone"
DISPATCH_DEPTH=1 HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from a dispatched run (DISPATCH_DEPTH 1): refused"
PLAN_HARNESS=agy HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from a vendor child (PLAN_HARNESS): refused"
STUB_SLOTS="?" HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass when the run cap does not read: refused, as an unattended start (the landing review, 2026-12-19)"
has "$T/err" "refused for now, the next step waits for a run to end" "  in the waiting words weekly-run's retry reads"
if [ "$(uname -s)" = Linux ]; then
  HARNESS_CODEX_RECEIPT="$T/no-receipt" HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
  check "$?" 2 "  Linux: a pass as a user no builder receipt walls off: refused (D1-B, no sandbox to stand in)"
  has "$T/err" "D1-B" "  naming D1-B"
fi
HC run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from a Claude session's tool call (CLAUDE_CODE_SESSION_ID): refused"
has "$T/err" "a Claude session's tool call" "  saying so"
env -u CLAUDE_CODE_SESSION_ID CLAUDECODE=1 python3 "$T/bounded.py" "${H_LIMIT:-60}" "$B/harness" run --harness codex --mode pass \
  --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from a Claude session's agent (CLAUDECODE, weekly-run's own sections): refused"
HP run --harness codex --mode pass --cwd "$CW" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from a claude/* worktree: refused (an ordinary run there, with its sandbox)"
has "$T/err" "only from a repo's primary checkout" "  naming the primary checkout"
python3 - "$HD/.codex/hooks.json" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1]))
for g in cfg["hooks"]["PreToolUse"]:
    g["matcher"] = "Bash"
open(sys.argv[1], "w").write(json.dumps(cfg) + "\n")
PY
HP run --harness codex --mode pass --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  the guards entry under a narrowing matcher (Bash): refused, edits would run unguarded"
has "$T/err" "under the matcher" "  naming the matcher"
check "$(wc -c < "$STUB_CODEX_CALLS" | tr -d ' ')" 0 "  codex never ran for those"
HC run --harness codex --cwd "$T/scratch" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "  without --mode pass the primary checkout is still refused"
has "$T/err" "not a claude/* branch" "  by the worktree rule"
HP run --harness codex --mode pass --cwd "$T/scratch/.git" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "  a pass inside the checkout but not at its top: refused"
HC run --harness codex --mode bogus --cwd "$CW" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "  --mode that is no mode: refused"
has "$T/err" "--mode is research, pass or nothing" "  naming the modes"
check "$(wc -c < "$STUB_CODEX_CALLS" | tr -d ' ')" 0 "  codex never ran for a refused one"
rm -f "$HD/.codex/hooks.json"
# the landing review, 2026-12-19: a stop while a pass starts, before its wrapper recorded codex's pid, is no refusal:
# its marker stays for the wrapper, which ends codex's group and sends no prompt
python3 - "$B/harness_adapters/codex.py" "$T" > "$T/cx-early" 2>&1 <<'PY'
import importlib.util as u, os, sys, time
s = u.spec_from_file_location("cx_early", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
class Fail(Exception):
    pass
class Ctx:
    machine = "here"
    def fail(self, why, code):
        raise Fail("%d %s" % (code, why))
d = sys.argv[2]
path = os.path.join(d, "cx-early.json")
open(path, "w").write('{"mode": "pass", "name": "cxe", "started": %f, "wrapper": %d, "events": "%s", "log": "%s"}'
                      % (time.time(), os.getpid(), path + ".e", path + ".l"))
m._start_wait = lambda: 0.5
rec = m._run_record(Ctx(), path, m._load(path))   # what harness's pick hands stop(), read as the CLI reads it
print("state:", rec["state"])
try:
    m.stop(Ctx(), rec)
    print("stop: ok")
except Fail as e:
    print("stop: refused", e)
print("marker:", os.path.exists(m._stop_path(path)), m._load(path).get("ending"))
# the wrapper, past its wait: the marker there, codex never starts and the run ends canceled
spawned = os.path.join(d, "cx-spawned")
m._wrap_run(path, ["sh", "-c", "touch " + spawned], "x", d)
r = m._load(path)
print("wrapper:", os.path.exists(spawned), m._run_record(Ctx(), path, r)["state"], r.get("ending"))
PY
has "$T/cx-early" "state: submitted" "  a codex pass whose pid is not recorded yet, its wrapper alive: read live (submitted), never failed"
has "$T/cx-early" "stop: ok" "  harness stop of it: no refusal"
has "$T/cx-early" "marker: True None" "  its marker written, no record write over the wrapper's"
has "$T/cx-early" "wrapper: False canceled stopped by harness stop" "  the wrapper reads the marker: codex never starts, the run ends canceled"
# a confidential scope's council arm (council-papers-walled): what holds its text is written beside its box, the shared
# record holds none, and a caller outside its scope is not shown the run
python3 - "$B/harness_adapters/codex.py" "$T" > "$T/cx-walled" 2>&1 <<'PY'
import importlib.util as u, json, os, sys, types
s = u.spec_from_file_location("cx_walled", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
d = os.path.realpath(sys.argv[2]); arm = os.path.join(d, "cxw", "arms", "codex"); cwd = os.path.join(arm, "box", "site")
runs = os.path.join(d, "cxw-runs"); os.makedirs(cwd); os.makedirs(runs)
base = os.path.join(runs, "codex-1")
print("open:", m._lib("walled_run").files({}, cwd, base))
at = m._lib("walled_run").files({"walled": True}, cwd, base)
print("beside the box:", sorted(k for k, v in at.items() if v is not True and os.path.dirname(v) == arm))
ev = os.path.join(d, "cxw-events.py")
open(ev, "w").write("""import json
for e in ({"type": "thread.started", "thread_id": "0f0f0f0f-aaaa"},
          {"type": "item.completed", "item": {"id": "1", "type": "command_execution", "command": "cat QZTEXT", "exit_code": 0}},
          {"type": "item.completed", "item": {"id": "2", "type": "agent_message", "text": "PAPER QZTEXT"}},
          {"type": "turn.completed", "usage": {}}): print(json.dumps(e), flush=True)
""")
path = base + ".json"
json.dump(dict({"mode": "research", "council": "r1:run", "name": "cxw", "run": "r-cxw", "started": 1.0, "cwd": cwd}, **at), open(path, "w"))
m._wrap_run(path, [sys.executable, ev], "x", cwd)
print("record:", "QZTEXT" in "".join(open(os.path.join(runs, f)).read() for f in os.listdir(runs)), m._load(path).get("thread"), m._load(path).get("exit"))
print("reply:", "QZTEXT" in open(at["reply"]).read(), "events:", "QZTEXT" in open(at["events"]).read())
print("answer:", [c["command"] for c in m._lib("walled_run").commands(at["events"], 5)], m._load(path).get("commands"))
json.dump(dict({"mode": "research", "council": "r1:run", "name": "cxl", "run": "r-cxl", "started": 1.0, "cwd": cwd, "pid": os.getpid(),
                "proc_start": m._pstart(os.getpid())}, **at), open(os.path.join(runs, "codex-2.json"), "w"))
m._runs_dir = lambda: runs
m._store_threads = lambda *a, **k: []
class Ctx:
    machine = "here"
def core(why):
    return lambda: types.SimpleNamespace(_common=lambda: types.SimpleNamespace(council_run_why=lambda p: why))
for word, f in (("outside", core("refused")), ("inside", core(None)), ("no rule", lambda: types.SimpleNamespace(_common=lambda: types.SimpleNamespace()))):
    m._fence = f
    print(word + ":", len(m.candidates(Ctx(), "cxw")), len([r for r in m.sessions(Ctx()) if r.get("title") == "cxl"]))
PY
check "$(cat "$T/cx-walled")" "open: {}
beside the box: ['events', 'log', 'reply']
record: False 0f0f0f0f-aaaa 0
reply: True events: True
answer: ['cat QZTEXT'] []
outside: 0 0
inside: 1 1
no rule: 0 0" "a walled council arm: its reply, events and commands beside its box, none in the runs folder; not listed outside its scope"
# a peer runs harness and its adapters from text on stdin, with no lib folder beside them: its Codex runs are still listed
mkdir -p "$T/peer-runs"; printf '{"mode": "x", "name": "plain", "run": "r-plain", "thread": "0a0a0a0a-1", "started": 1.0, "ended": 2.0, "exit": 0}' > "$T/peer-runs/codex-1.json"
printf '{"mode": "research", "walled": true, "name": "plain", "run": "r-wall", "thread": "0b0b0b0b-1", "started": 1.0, "ended": 2.0, "exit": 0}' > "$T/peer-runs/codex-2.json"
python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print(L("harness", sys.argv[1]).load_module().bundle())' "$B/harness" > "$T/peer.py" 2>/dev/null
( cd "$T" && HARNESS_RUNS_DIR="$T/peer-runs" python3 - candidates plain < "$T/peer.py" > "$T/peer.out" 2>&1 )
check "$(grep -c 'r-plain' "$T/peer.out")/$(grep -c 'r-wall' "$T/peer.out")/$(grep -c 'No module named' "$T/peer.out")" "1/0/0" "a peer's copy, run from text: a plain Codex run found, a walled one not shown"
# the landing review's fix round, 2026-12-20: inside its own wrapper's slot a pass is no own run of its own (own-cap 1,
# dispatch-rc's real count), while every other reader still counts it pending
python3 - "$B/harness_adapters/codex.py" "$B/dispatch-rc" "$T" > "$T/cx-own" 2>&1 <<'PY'
import importlib.machinery, importlib.util as u, json, os, subprocess, sys, time
from contextlib import contextmanager
cx, rcp, d = sys.argv[1], sys.argv[2], sys.argv[3]
runs = os.path.join(d, "cx-own-runs"); os.makedirs(runs, exist_ok=True)
os.environ["HARNESS_RUNS_DIR"] = runs
s = u.spec_from_file_location("cx_own", cx); m = u.module_from_spec(s); s.loader.exec_module(m)
ld = importlib.machinery.SourceFileLoader("rc_own", rcp)
rc = u.module_from_spec(u.spec_from_loader("rc_own", ld)); ld.exec_module(rc)
path = os.path.join(runs, "codex-own.json")   # as _start saves a pass: no wrapper, no pid yet
json.dump({"mode": "pass", "run": "codex-own", "name": "cxo", "started": time.time(),
           "events": path + ".e", "log": path + ".l"}, open(path, "w"))
other = "import importlib.util as u,sys; s=u.spec_from_file_location('o',sys.argv[1]); m=u.module_from_spec(s); " \
        "s.loader.exec_module(m); print(len(m.harness_live(None)))"
seen = {}

@contextmanager
def slot():   # the wrapper's slot with own-cap 1: dispatch-rc's real count, own_refusal's n >= cap
    seen["inside"] = rc.vendor_slots()
    seen["outside"] = subprocess.run([sys.executable, "-c", other, cx], capture_output=True, text=True).stdout.strip()
    yield ("the own run cap (%d of 1 own runs busy); the next step waits for a run to end" % seen["inside"]
           if seen["inside"] >= 1 else None)

spawned = os.path.join(d, "cx-own-spawned")
m._wrap_run(path, ["sh", "-c", "touch " + spawned], "x", d, slot=slot)
time.sleep(0.3)
print("inside:", seen.get("inside"), "outside:", seen.get("outside"), "spawned:", os.path.exists(spawned),
      "refused:", m._load(path).get("refused"))
PY
has "$T/cx-own" "inside: 0 outside: 1 spawned: True refused: None" \
  "  a pass with exactly one own slot free spawns: its wrapper's slot never counts its own record, another reader does"
# and the wrapper's first record write is under the start gate: a startup cancel landing beside it is never saved over
python3 - "$B/harness_adapters/codex.py" "$T" > "$T/cx-race" 2>&1 <<'PY'
import importlib.util as u, json, os, sys, time
cx, d = sys.argv[1], sys.argv[2]
s = u.spec_from_file_location("cx_race", cx); m = u.module_from_spec(s); s.loader.exec_module(m)
path = os.path.join(d, "cx-race.json")
json.dump({"mode": "pass", "run": "codex-race", "name": "cxr", "started": time.time(),
           "events": path + ".e", "log": path + ".l"}, open(path, "w"))
mark, spawned = os.path.join(d, "cx-race-mid"), os.path.join(d, "cx-race-spawned")
for f in (mark, spawned):
    if os.path.exists(f):
        os.unlink(f)
pid = os.fork()
if pid == 0:   # the wrapper: its first write stalls between its load and its save
    real = m._save
    def stalled(p, rec):
        if "wrapper" in rec and "pid" not in rec and not os.path.exists(mark):
            open(mark, "w").close()
            time.sleep(1.0)
        real(p, rec)
    m._save = stalled
    try:
        m._wrap_run(path, ["sh", "-c", "touch " + spawned], "x", d, startup=True)
    finally:
        os._exit(0)
for _ in range(1500):   # 30 s: a loaded runner's `ps` (the wrapper's _pstart) comes first
    if os.path.exists(mark):
        break
    time.sleep(0.02)
r = m._startup_result(path)   # the parent past its startup wait: the cancel, under the gate
cancelled = bool(r.get("refused") and "cancelled" in r["refused"])
os.waitpid(pid, 0)
time.sleep(0.3)
spawned = os.path.exists(spawned)
# the gate decides who goes first: the parent's cancel (codex never starts) or the wrapper's spawn (the parent then
# reads its pid and reports a start); never both, which is what the cancel saved over gave
print("mark:", os.path.exists(mark), "| one of the two:", cancelled != spawned, "| cancelled:", cancelled, "spawned:", spawned)
PY
has "$T/cx-race" "mark: True | one of the two: True" \
  "  a startup cancel beside the wrapper's first write: never reported while codex starts anyway (the gate orders them)"
# a pass whose wrapper reaped codex and has not written its end yet reads live, and a stop then waits for that end
python3 - "$B/harness_adapters/codex.py" "$T" > "$T/cx-fin" 2>&1 <<'PY'
import importlib.util as u, json, os, subprocess, sys, threading, time
s = u.spec_from_file_location("cx_fin", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
class Fail(Exception):
    pass
class Ctx:
    machine = "here"
    def fail(self, why, code):
        raise Fail("%d %s" % (code, why))
path = os.path.join(sys.argv[2], "cx-fin.json")
gone = subprocess.Popen(["true"]); gone.wait()   # codex, reaped
json.dump({"mode": "pass", "run": "codex-fin", "name": "cxf", "started": time.time(), "thread": "th-fin",
           "pid": gone.pid, "proc_start": "Thu Jan  1 00:00:00 1970", "wrapper": os.getpid(),
           "wrapper_start": m._pstart(os.getpid()), "events": path + ".e", "log": path + ".l"}, open(path, "w"))
m._goal = lambda *a: None
rec = m._run_record(Ctx(), path, m._load(path))
print("finishing:", rec["state"])
m._start_wait = lambda: 5
threading.Timer(0.5, lambda: m._update(path, ended=time.time(), exit=0)).start()
try:
    print("stop:", m.stop(Ctx(), rec)["state"])
except Fail as e:
    print("stop: refused", e)
PY
has "$T/cx-fin" "finishing: working" "  a codex pass its wrapper is still ending reads working, never failed (weekly-run's poll took it so)"
has "$T/cx-fin" "stop: completed" "  harness stop then waits for the wrapper's end: no refusal"
# a core from before the pass column: both adapters refuse by name, never a KeyError (agy before its record)
python3 - "$B/harness_adapters/codex.py" "$B/harness_adapters/agy.py" > "$T/cx-oldcore" 2>&1 <<'PY'
import importlib.util as u, sys, types
old = types.SimpleNamespace(CODEX_USE={"build": {"flags": []}}, AGY_USE={"build": {"flags": []}},
                            codex_off=None, codex_closed=None, codex_flags=lambda use: [])
sys.modules["fence"] = old
s = u.spec_from_file_location("cx_old", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
m._table = lambda: old
try:
    m.use_argv("pass"); print("codex: no refusal")
except ValueError as e:
    print("codex:", e)
s = u.spec_from_file_location("agy_old", sys.argv[2]); a = u.module_from_spec(s); s.loader.exec_module(a)
class Fail(Exception):
    pass
class Ctx:
    def fail(self, why, code):
        raise Fail("%d %s" % (code, why))
try:
    a._preflight(Ctx(), {"mode": "pass", "prompt": "x"}); print("agy: no refusal")
except Fail as e:
    print("agy:", e)
PY
has "$T/cx-oldcore" "codex: the core predates the fence's pass use" "  codex: an older core's missing pass column refused by name"
has "$T/cx-oldcore" "agy: 2 the core predates the fence's pass use" "  agy: the same, at its pre-flight, exit 2"

echo "codex unattended: the marker, the apps off, the run cap (vendor-fence, F3, F5, F6)"
: > "$STUB_CODEX_CALLS"
REGATTA_UNATTENDED=dispatch CLAUDE_CODE_SESSION_ID=sess-x STUB_SLOTS="1 4" STUB_CODEX_THREAD=th-uuuu0004 \
  H run --harness codex --cwd "$CW" --name cxu --prompt x --ephemeral --json > /dev/null 2>"$T/err"
check "$?" 0 "an unattended caller starts a Codex run while the cap has room (counted since vendor-fence)"
has "$STUB_DISPATCH_CALLS" "--slots" "  the cap asked: dispatch --slots"
has "$STUB_CODEX_CALLS" "--disable apps --disable plugins" "  the account apps and plugins off"
has "$STUB_CODEX_CALLS" "--disable computer_use --disable in_app_browser -c mcp_servers={} --ephemeral -" "  computer use, the browser and every MCP server off; --ephemeral asked for"
has "$STUB_CODEX_CALLS" "env: RU=dispatch CU=dispatch SID=unset PH=codex" "  the child carries the marker under both names, the caller's session id dropped"
has "$STUB_CODEX_CALLS" "PH=codex TMP=$HARNESS_CODEX_SCRATCH/codex-run-" "  research (--ephemeral): the same road, TMPDIR its scratch"
grep -Eq "\"$HARNESS_CODEX_SCRATCH/codex-run-[^\"]*\"=\"write\"" "$STUB_CODEX_CALLS"; check "$?" 0 "    behind the same fence, the scratch writable"
: > "$STUB_CODEX_CALLS"
CLAUDE_UNATTENDED=dispatch STUB_CODEX_THREAD=th-uuuu0005 H run --harness codex --cwd "$CW" --name cxo1 --prompt x > /dev/null 2>"$T/err"
check "$?" 0 "only the old name set (CLAUDE_UNATTENDED): still an unattended caller"
has "$STUB_CODEX_CALLS" "env: RU=dispatch CU=dispatch" "  its child gets both names"
has "$STUB_CODEX_CALLS" "--disable apps" "  and the apps off"
: > "$STUB_CODEX_CALLS"
REGATTA_UNATTENDED=dispatch STUB_SLOTS="4 4" H run --harness codex --cwd "$CW" --name cxf --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "the cap full: refused"
has "$T/err" "4 runs are busy of 4 (dispatch --slots): no codex run starts; the next step waits for a run to end" "  in the cap's waiting words"
REGATTA_UNATTENDED=dispatch STUB_SLOTS="0 0" H run --harness codex --cwd "$CW" --name cxz --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "a run cap of 0: refused"
has "$T/err" "0 runs are busy of 0 (dispatch --slots); the run cap is 0: starts are paused here: no codex run starts; the next step waits for a run to end" "  the pause named"
REGATTA_UNATTENDED=dispatch STUB_SLOTS="?" H run --harness codex --cwd "$CW" --name cxq --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "a cap that does not read: an unattended start refused"
REGATTA_UNATTENDED=dispatch DISPATCH_DEPTH=5 H run --harness codex --cwd "$CW" --name cxd --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "a caller at DISPATCH_MAX_DEPTH (5): refused, as dispatch's chain stops (landing review)"
has "$T/err" "at depth 5 of DISPATCH_MAX_DEPTH 5: no codex run starts" "  naming the depth"
check "$(wc -c < "$STUB_CODEX_CALLS" | tr -d ' ')" 0 "  codex never ran for any of the three"
check "$(python3 - "$B/harness_adapters/codex.py" <<'PY'
import importlib.util as u, sys
s = u.spec_from_file_location("cx_ua", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
m._tty = lambda: False
print(m.caller_unattended({}), m.caller_unattended({"CLAUDE_CODE_SESSION_ID": "s"}), m.caller_unattended({"TERM_PROGRAM": "vscode"}),
      m.caller_unattended({"CLAUDE_UNATTENDED": "old"}), m.caller_unattended({"REGATTA_UNATTENDED": "new", "CLAUDE_UNATTENDED": "old"}))
m._tty = lambda: True
print(m.caller_unattended({}))
PY
)" "launchd None None old new
None" "caller_unattended: launchd's start (no session, no terminal app, no tty) is unattended; the new name before the old"

check "$(python3 - "$B/harness_adapters/codex.py" "$B/harness_adapters/agy.py" <<'PY'
import importlib.util as u, sys, types
def load(name, path):
    s = u.spec_from_file_location(name, path); m = u.module_from_spec(s); s.loader.exec_module(m); return m
cx, ag = load("cx_old", sys.argv[1]), load("ag_old", sys.argv[2])
old = types.ModuleType("fence"); old.codex_flags = lambda extra_off=(): ["--disable", "apps"]
sys.modules["fence"] = old; cx._fence = lambda: old
common = types.ModuleType("common"); common.__file__ = "/nowhere/common.py"; common.load_source = lambda n, p: old
sys.modules["common"] = common
for f in (lambda: cx.use_argv("build"), lambda: cx.off_argv("build"), ag._fence):
    try:
        f(); print("ran")
    except RuntimeError as e:
        print(str(e).split(" (")[0])
PY
)" "the core predates one-sandbox S7
the core predates one-sandbox S7
the core predates one-sandbox S7" "an older installed core (no table of uses): the Codex and agy argvs refuse by name, never an AttributeError (S7's round 2)"

echo "codex: bounded — a timeout, a rate limit (vendor-fence, F6)"
H_BOUND_QUIET=1 H_LIMIT=2 HARNESS_START_WAIT=30 STUB_CODEX_LATE=4 STUB_CODEX_THREAD=th-tttt0005 HC run --harness codex --cwd "$CW" --name late --prompt x > /dev/null 2>&1
check "$?" 142 "the suite's own bound: a harness call past H_LIMIT ends, exit 142, and fails its case (the runner's 90-minute hang)"
# its detached run goes on past the 142: ended before the next cases count live runs (20 s: its 4 s stub sleep and a
# loaded Mac's start; 4 s left it live into the stall cases below, a third S1 card, a run of this branch's own)
cx_state th-tttt0005 completed 100 > /dev/null
STUB_CODEX_THREAD=th-tttt0006 STUB_CODEX_HOLD=1 HC run --harness codex --cwd "$CW" --name tmo --prompt x --timeout 1 --json > /dev/null 2>"$T/err"
check "$?" 0 "--timeout 1: started"
check "$(cx_state th-tttt0006 failed)" "failed" "  past its timeout: failed"
H stop th-tttt0006 --json > "$T/tmo.json"; check "$(jget "$T/tmo.json" '(d["state"], d["stop_reason"], d["native"]["timed_out"])')" \
  "('failed', 'timed out after 1s', True)" "  the end says why"
STUB_CODEX_RATE=1 STUB_CODEX_THREAD=th-rrrr0007 HC run --harness codex --cwd "$CW" --name rate --prompt x --json > /dev/null 2>"$T/err"
check "$(cx_state th-rrrr0007 failed)" "failed" "a turn that fails on a usage limit: failed"
H stop th-rrrr0007 --json > "$T/rate.json"; check "$(jget "$T/rate.json" '(d["stop_reason"], d["native"]["rate_limited"])')" \
  "('rate limited: You have hit your usage limit. Try again in 3 hours.', True)" "  the reason recorded, rate_limited true"
check "$(python3 - "$B/../../helm/bin" <<'PY'
import sys, time
sys.path.insert(0, sys.argv[1])
import stalls
s, n = stalls.judge_codex("laptop", time.time())
print(sorted(x["class"] + " " + x["action"] for x in s), n)
PY
)" "['S1 raise', 'S1 raise'] []" "stalls.py judges the harness's Codex runs: the timed-out and the rate-limited one are S1 cards, raised"

echo "codex: a run still going, stopped"
STUB_CODEX_THREAD=th-bbbb0002 STUB_CODEX_HOLD=1 HC run --harness codex --cwd "$CW" --name hold --prompt x --json > "$T/h.json" 2>"$T/err"
HP=$(jget "$T/h.json" 'd["pid"]')
check "$(jget "$T/h.json" 'd["state"]')/$(kill -0 "$HP" 2>/dev/null && echo alive)" "working/alive" "a live run: working, its codex alive after the call returned"
check "$(H list --harness codex --json | python3 -c 'import json,sys; print([r["session_id"] for r in json.load(sys.stdin)])')" "['th-bbbb0002']" "  listed"
rc_live() { python3 "$T/bounded.py" 60 "$B/dispatch-rc" live --no-reap "" "" 2>/dev/null; }   # bounded as H is
check "$(( $(rc_live) - $(DISPATCH_RC_VENDORS=0 rc_live) ))" 1 "  dispatch-rc's run count holds it: one slot of the cap (vendor-fence, F6)"
H resume th-bbbb0002 --prompt x > /dev/null 2>&1; check "$?" 2 "  not continued beside itself"
H stop th-bbbb0002 --json > "$T/hst.json" 2>"$T/err"; check "$?" 0 "stop exits 0"
check "$(jget "$T/hst.json" '(d["state"], d["stop_reason"])')/$(kill -0 "$HP" 2>/dev/null && echo alive || echo gone)" \
      "('canceled', 'stopped by harness stop')/gone" "  SIGTERM after the start-time check: canceled, the process gone"

echo "codex: a start whose fence walk never returns (the runner's held-run hang, tidy-codex-fence-hang)"
# A readable git config makes the fence walk the scratch HOME, even when /tmp's parent listing is denied.
# Only a process that imports this site file and lists HOME meets the stalled listing. Without the walk's own bound
# (codex.fence_bounded) the start waits in it until the suite's bound, 142, and that bound's note fails the suite too
: > "$HD/.gitconfig"
mkdir -p "$T/stall"; cat > "$T/stall/sitecustomize.py" <<'PY'
import os, time
_at = os.environ.get("FENCE_STALL_AT")
if _at:
    class Stalled:   # an object, not a function: Python 3.9's pathlib keeps os.scandir as a class attribute, which
        def __init__(self, real):   # would bind a function as a method (the harness then refused, exit 2)
            self.real = real
        def __call__(self, p=".", *a, **k):
            if os.fspath(p) == _at:
                if os.environ.get("FENCE_STALL_HOLD"):   # a call in the kernel outlives its SIGKILL: a sleep of 30 s
                    import subprocess                    # with the walk's own descriptors stands in for it
                    h = subprocess.Popen(["sleep", "30"])
                    with open(os.environ["FENCE_STALL_HOLD"], "a") as f:
                        f.write("%d\n" % h.pid)
                while True:
                    time.sleep(3600)
            return self.real(p, *a, **k)
    os.scandir = Stalled(os.scandir)
PY
: > "$STUB_CODEX_CALLS"; RN0=$(ls "$T/hruns" | grep -c '^codex-.*\.json$'); SN0=$(ls "$HARNESS_CODEX_SCRATCH" | wc -l | tr -d ' ')
ST0=$(date +%s)
H_LIMIT=20 HARNESS_FENCE_WAIT=2 FENCE_STALL_AT="$HOME" PYTHONPATH="$T/stall" STUB_CODEX_THREAD=th-ssss0009 \
  HC run --harness codex --cwd "$CW" --name stall --prompt x --json > /dev/null 2>"$T/err"
check "$?" 1 "a walk that waits for good at a listing: the start fails, exit 1 (never the suite's bound, 142)"
check "$(( $(date +%s) - ST0 < 15 ))" 1 "  in the walk's own seconds (HARNESS_FENCE_WAIT=2), not the caller's minute"
has "$T/err" "the fence's walk did not end in 2 s, waiting at \"$HOME\": no codex run starts" "  naming the folder it waited at"
check "$(wc -c < "$STUB_CODEX_CALLS" | tr -d ' ')" 0 "  codex never ran: no run without its fence"
check "$(ls "$T/hruns" | grep -c '^codex-.*\.json$')/$(ls "$HARNESS_CODEX_SCRATCH" | wc -l | tr -d ' ')" "$RN0/$SN0" "  no run record left, its scratch removed"
cat > "$T/fence-compare.py" <<'PY'
import codex, json, os, re, sys

def fixture_profile(args, root):
    # Other suites create and remove siblings under the shared temp root between these walks.
    # Ignore only those siblings; keep the fixture, its ancestors, other roots and profile flags.
    rows = {json.loads(k): v for k, v in re.findall(r'("(?:[^"\\]|\\.)*")="(\w+)"', args[-1])}
    parents = {os.path.realpath(p) for p in codex.FENCE_ROOTS + codex.FENCE_HOMES}
    parents = {p for p in parents if root.startswith(p + os.sep)}
    def sibling(path):
        return (any(path.startswith(p + os.sep) for p in parents) and path != root
                and not path.startswith(root + os.sep) and not root.startswith(path + os.sep))
    scope = {k: v for k, v in rows.items() if not sibling(k)}
    assert scope[os.path.realpath(sys.argv[1])] == "write", scope
    return args[:-1], args[-1].split("=", 1)[0], scope

if __name__ == "__main__":
    root = os.path.realpath(sys.argv[2])
    print(fixture_profile(codex.fence_bounded(sys.argv[1], None), root) ==
          fixture_profile(codex.fence_profile(sys.argv[1], None), root))
PY
check "$(PYTHONPATH="$B/harness_adapters" python3 -B "$T/fence-compare.py" "$CW" "$T")" True \
  "fence_bounded: the fixture's full permissions and profile flags, walked in its child"
cat > "$T/eof.py" <<'PY'
# eof.py SECONDS CMD…: CMD's stdout read through a pipe of this process's own until its end, SECONDS at most; prints
# "<exit or none>/<1 if the pipe ended in time>". A holder left on the pipe is left, never waited for: the case fails by name
import os, selectors, subprocess, sys, time
limit = float(sys.argv[1]); p = subprocess.Popen(sys.argv[2:], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
sel = selectors.DefaultSelector(); sel.register(p.stdout, selectors.EVENT_READ); end = time.monotonic() + limit; eof = False
while not eof and time.monotonic() < end:
    if sel.select(max(0, end - time.monotonic())):
        eof = not os.read(p.stdout.fileno(), 1 << 16)
try:
    rc = p.wait(timeout=max(0.1, end - time.monotonic()))
except subprocess.TimeoutExpired:
    p.kill(); rc = None
print("%s/%d" % (rc, eof)); sys.stdout.flush(); os._exit(0)
PY
check "$(CLAUDE_CODE_SESSION_ID=sess-attended HARNESS_FENCE_WAIT=2 FENCE_STALL_AT="$HOME" FENCE_STALL_HOLD="$T/stub.pids" PYTHONPATH="$T/stall" \
  STUB_CODEX_THREAD=th-ssss0010 python3 "$T/eof.py" 15 python3 "$B/harness" run --harness codex --cwd "$CW" --name stall2 --prompt x --json)" "1/1" \
  "  a walk child left holding on past its kill holds none of the caller's pipes: \$(harness run) ends in seconds (r1's item 1)"
rm_own "$HD/.gitconfig"
cat > "$T/holder.py" <<'PY'
import os, subprocess, sys, time
child = subprocess.Popen(["sleep", "60"])   # holds stdout beyond the observer, even on a loaded runner
with open(sys.argv[1], "w") as f:
    f.write(str(child.pid))
with open(os.environ["STUB_PIDS"], "a") as f:
    f.write(str(child.pid) + "\n")
time.sleep(60)
PY
# Observe EOF directly, never by a wall clock. The holder's own start is inside the inner 15 s, room for a loaded runner.
# The 30 s observer still refuses a leaked pipe, whose descendant holds it for 60 s.
BO=$(H_BOUND_QUIET=1 python3 "$T/eof.py" 30 python3 "$T/bounded.py" 15 "$T/holder.py" "$T/bound-holder.pid")
check "$BO" "142/1" "the suite's bound: a descendant holding the call's stdout never holds the caller's \$(...) (r1's item 3)"
check "$([ -s "$T/bound-holder.pid" ] && kill -0 "$(cat "$T/bound-holder.pid")" 2>/dev/null && echo alive)" alive \
  "  the fixture descendant still holds its pipe when the caller sees EOF"
cat > "$T/chld.py" <<'PY'
import signal, sys, types
signal.signal(signal.SIGCHLD, signal.SIG_IGN)   # inherited across exec: waitpid then meets ECHILD
import codex
m = types.ModuleType("codex_text"); m.__file__ = "codex.py"   # loaded from its text, as the harness does: the fork road
exec(compile(open(codex.__file__).read(), "codex.py", "exec"), m.__dict__)
print(len(codex.fence_bounded(sys.argv[1], None)), len(m.fence_bounded(sys.argv[1], None)))
PY
check "$(PYTHONPATH="$B/harness_adapters" python3 -B "$T/chld.py" "$CW" 2>&1)" "6 6" \
  "fence_bounded with SIGCHLD ignored: the whole profile taken on both roads, never failed with exit None (r1's item 5)"
IH="$T/ifx"; IP="$IH/u/.npm-global/lib/node_modules/@openai/codex"
mkdir -p "$IH/prof" "$IH/u/proj" "$IH/u/.ssh" "$IP/bin" "$IH/u/.npm-global/bin"
echo '{"name": "@openai/codex"}' > "$IP/package.json"
printf '#!/bin/sh\n' > "$IP/bin/codex.js"; chmod +x "$IP/bin/codex.js"
ln -s ../lib/node_modules/@openai/codex/bin/codex.js "$IH/u/.npm-global/bin/codex"
git -C "$IH/u/proj" init -q
cat > "$T/inst.py" <<'PY'
import sys, codex
ih = sys.argv[1]; codex.FENCE_HOMES = (ih,)
prof = " ".join(codex.fence_profile(ih + "/u/proj", None, home=ih + "/prof"))
pkg = ih + "/u/.npm-global/lib/node_modules/@openai/codex"
print("%s/%s" % ('"%s"="read"' % pkg in prof, '"%s"="deny"' % (ih + "/u/.ssh") in prof))
PY
check "$(HARNESS_CODEX="$IH/u/.npm-global/bin/codex" PYTHONPATH="$B/harness_adapters" python3 -B "$T/inst.py" "$IH" 2>&1)" "True/True" \
  "a Codex installed in another home than HOME (an Orca profile's): its package kept readable, that home's .ssh still denied (r1's item 6)"
mkdir -p "$T/ahome/x" "$T/ahome/y"
cat > "$T/ahome.py" <<'PY'
import sys, codex
root = sys.argv[1]; codex.FENCE_HOMES = (root,)
prof = " ".join(codex.fence_profile(sys.argv[2], None))
print('"%s"="deny"' % root in prof, '"%s/x"="deny"' % root in prof)
PY
check "$(H_BOUND_QUIET=1 FENCE_STALL_AT="$T/ahome" PYTHONPATH="$T/stall:$B/harness_adapters" python3 "$T/bounded.py" 20 "$T/ahome.py" "$T/ahome" "$CW" 2>&1; echo "rc=$?")" \
  "True False
rc=0" "a homes root the run needs nothing in is denied whole, never listed: a listing there that never returns (a Mac's autofs /home under launchd, PR 660's CI) holds no start"

echo "codex V2: exec resume and exec fork"
: > "$STUB_CODEX_CALLS"
STUB_CODEX_THREAD=th-aaaa0001 HC resume th-aaaa0001 --prompt next --json > "$T/cr.json" 2>"$T/err"; check "$?" 0 "continue an ended thread"
has "$STUB_CODEX_CALLS" "codex exec --json --approve-for-me -C $CW $FENCE" "  exec resume behind the same fence"
has "$STUB_CODEX_CALLS" "} resume th-aaaa0001 -" "  exec resume THREAD, the prompt on stdin"
check "$(jget "$T/cr.json" '(d["session_id"], d["native"]["resumed_from"])')" "('th-aaaa0001', 'th-aaaa0001')" "  the same thread, resumed_from naming it"
cx_state th-aaaa0001 completed > /dev/null
STUB_CODEX_THREAD=th-cccc0003 HC resume th-aaaa0001 --prompt again --fork --json > "$T/cf.json" 2>"$T/err"; check "$?" 0 "--fork"
has "$STUB_CODEX_CALLS" "} fork th-aaaa0001 -" "  exec fork THREAD: headless in 0.162.1"
check "$(jget "$T/cf.json" '(d["session_id"], d["native"]["resumed_from"], d["native"]["fork"])')" "('th-cccc0003', 'th-aaaa0001', True)" "  a new thread, forked from the old"
check "$(grep -o "TMP=$HARNESS_CODEX_SCRATCH/codex-run-[^ ]*" "$STUB_CODEX_CALLS" | sort -u | wc -l | tr -d ' ')" 2 "  resume and fork: each child's TMPDIR its own scratch, two distinct paths"

cat > "$T/render-chrome" <<'PY'
#!/usr/bin/env python3
import sys
for x in sys.argv[1:]:
    if x.startswith("--screenshot="):
        open(x.split("=", 1)[1], "wb").write(b"\x89PNG\r\n\x1a\ncodex-stub")
PY
chmod +x "$T/render-chrome"
mkdir -p "$T/config/wharf-runs"; echo "on" > "$T/config/wharf-runs/linux-relay"
STUB_CODEX_THREAD=th-rend0001 REGATTA_RENDER_CHROME="$T/render-chrome" STUB_CODEX_RENDER=1 \
  HC run --harness codex --cwd "$CW" --name cx-relay --prompt x --json > "$T/cxr.json" 2>"$T/err"
check "$?" 0 "codex harness run with render relay: exit 0"
check "$(cx_state th-rend0001 completed)" "completed" "  completed cleanly"
check "$(python3 - "$(jget "$T/cxr.json" 'd["native"]["events"]')" <<'PY'
import json, os, sys, time
rows = [json.loads(l) for l in open(sys.argv[1]) if l.startswith("{") and json.loads(l).get("type") == "stub"]
d = rows[-1]
r = d["render"]
end = time.monotonic() + 3
while os.path.exists(d["env"]["TMPDIR"]) and time.monotonic() < end:
    time.sleep(0.05)
if sys.platform != "darwin":   # off a Mac a Codex run gets no relay, the key on or not (the S5 landing review)
    print("no relay", r, d["env"]["KEEL_CHROME"], os.path.exists(d["env"]["TMPDIR"]))
else:
    print(r["rc"], r["png"], r["kc"] == os.path.join(d["env"]["TMPDIR"], "chrome-relay"), os.path.exists(d["env"]["TMPDIR"]))
PY
)" "$( [ "$(uname)" = Darwin ] && echo "0 True True False" || echo "no relay None None False")" \
  "  KEEL_CHROME staged in codex-run-* scratch, rendered PNG, scratch cleaned after exit (off a Mac: no relay for Codex, linux-relay on)"
STUB_CODEX_THREAD=th-rend0002 KEEL_CHROME="$T/render-chrome" CHROME="$T/render-chrome" REGATTA_RENDER_DIR="$T/no-broker" \
  HC run --harness codex --cwd "$CW" --name cx-nested-drop --prompt x --json > "$T/cxn.json" 2>"$T/err"
check "$?" 0 "nested codex harness run ignores parent RELAY_KEYS"
check "$(python3 - "$(jget "$T/cxn.json" 'd["native"]["events"]')" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1]) if l.startswith("{") and json.loads(l).get("type") == "stub"]
print(any(rows[-1]["env"].get(k) is not None for k in ("KEEL_CHROME", "CHROME", "REGATTA_RENDER_DIR", "REGATTA_RENDER_WAIT")))
PY
)" "False" "  nested codex run clears parent KEEL_CHROME/REGATTA_RENDER_DIR before broker lookup"
check "$(python3 - "$B/harness_adapters/codex.py" "$B/../lib" <<'PY'
import sys, types
sys.path.insert(0, sys.argv[2])   # cq: path-load test harness adapter with core_path
import core_path; core_path.add()
sys.path.insert(0, sys.path[0])
m = types.ModuleType("cx_argv"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
import vendorbox
class StubBroker:
    def __init__(self, r, a, u, f): pass
    def stage(self): return ("/b/.relay",)
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def env(self): return {"KEEL_CHROME": "/b/.relay/chrome-relay", "CHROME": "/b/.relay/chrome-relay",
                           "REGATTA_RENDER_DIR": "/b/tmp/r", "REGATTA_RENDER_WAIT": "630"}
class Wall:
    PROXY = object()
    class FenceError(Exception): pass
    VENDOR_HOSTS = {"codex": ("chatgpt.com",)}
    class Proxy:
        def __init__(self, *a, **k): pass
        def start(self): return 4242
        def stop(self): pass
    def share_box(self, *a, **k): pass
    def claim_ports(self): return []
    def stage_install(self, b, d, u): return d + "/.s/codex", d + "/.s"
    def profile(self, *a, **k): return "(version 1)"
    def write_profile(self, p, t): return p
    def let_read(self, *a, **k): pass
    def stand_in_holders(self, *a, **k): return {}
    def probe(self, *a, **k): return []
    def arm_env(self, *a, **k): return dict(k.get("extra") or {})
with vendorbox.Box(vendorbox.Spec("codex", "/b/copy", tree_kind="copy", user="acct-a", wall="seatbelt", door="proxy",
                                  login="withdrawn", temp=None, broker=StubBroker), fence=Wall(), platform="darwin") as vb:
    vb.seatbelt("/b", "/arm", "codex", {"CODEX_HOME": "/b/h/.codex"})
    argv = m.research_argv({}, "/b/copy", vb.real, vb.port, extra_set=dict(m._git_safe("/b/copy"), **vb.relay_env))
set_arg = next(a for a in argv if a.startswith("shell_environment_policy.set="))
bare = " ".join(m.research_argv({}, "/b/copy", vb.real, vb.port))
print(all(k + "=" in set_arg for k in ("KEEL_CHROME", "CHROME", "REGATTA_RENDER_DIR", "REGATTA_RENDER_WAIT")),
      "KEEL_CHROME=" in bare)
PY
)" "True False" "  codex research_argv() puts vb.relay_env (KEEL_CHROME, CHROME, REGATTA_RENDER_DIR, REGATTA_RENDER_WAIT) into shell_environment_policy.set"
rm -f "$T/config/wharf-runs/linux-relay"
git -C "$CW" checkout -q --detach
HC resume th-aaaa0001 --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "a thread whose worktree left its claude/* branch: not resumed there (run's rule, F5)"
has "$T/err" "not a claude/* branch" "  saying why"
git -C "$CW" checkout -q claude/laptop/2026-10-14-w

echo "codex V3/V4: threads Codex ran itself, from its store, read-only"
CH="$T/codexhome"; mkdir -p "$CH/sessions"
python3 - "$CH" <<'PY'
import json, os, sqlite3, sys, time
ch = sys.argv[1]; now = int(time.time() * 1000)
con = sqlite3.connect(os.path.join(ch, "state_5.sqlite"))
con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT, cwd TEXT, title TEXT, model TEXT, reasoning_effort TEXT, "
            "git_branch TEXT, created_at_ms INTEGER, updated_at_ms INTEGER, archived INTEGER DEFAULT 0)")
g = sqlite3.connect(os.path.join(ch, "goals_1.sqlite"))
g.execute("CREATE TABLE thread_goals (thread_id TEXT PRIMARY KEY, status TEXT)")
ev = lambda t, **kw: json.dumps({"timestamp": "2026-10-15T00:50:25.408Z", "type": "event_msg", "payload": dict(type=t, **kw)})
for tid, rows, age_s, goal in [("th-done", ["task_started", "task_complete"], 30, None), ("th-open", ["task_started"], 10, None),
                               ("th-stale", ["task_started"], 3600, None), ("th-limited", ["task_started"], 10, "usage_limited"),
                               ("th-abort", ["task_started", "turn_aborted"], 30, None)]:
    p = os.path.join(ch, "sessions", "rollout-%s.jsonl" % tid)
    open(p, "w").write(json.dumps({"type": "session_meta", "payload": {"id": tid}}) + "\n" +
                       "".join(ev(t, last_agent_message="said %s" % tid) + "\n" for t in rows))
    os.utime(p, (time.time() - age_s, time.time() - age_s))
    con.execute("INSERT INTO threads VALUES (?,?,?,?,?,?,?,?,?,0)", (tid, p, "/tmp/w", "title " + tid, "gpt-6-astra", "medium", None, now - 7200000, now - age_s * 1000))
    if goal:
        g.execute("INSERT INTO thread_goals VALUES (?,?)", (tid, goal))
con.commit(); g.commit()
PY
for t in "th-done completed" "th-open working" "th-stale failed" "th-limited auth-required" "th-abort canceled"; do
  set -- $t
  check "$(CODEX_HOME="$CH" H status "$1" --harness codex --json 2>&1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["state"])' 2>&1)" "$2" "a store thread, $1 -> $2"
done
check "$(CODEX_HOME="$CH" H list --harness codex --json | python3 -c 'import json,sys; print(sorted(r["session_id"] for r in json.load(sys.stdin)))')" \
      "['th-limited', 'th-open']" "list: the store's open, fresh turns (a run of ours would join them)"
check "$(CODEX_HOME="$CH" H status "title th-done" --harness codex --json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["session_id"], "last_message" in json.dumps(d))')" \
      "th-done False" "status by title; a status never carries what the session said"
CODEX_HOME="$CH" H stop th-open > /dev/null 2>"$T/err"; check "$?" 2 "a thread Codex ran itself is not stopped from here"

echo "codex --runner orca: an Orca codex worker, in a terminal of ours behind the fence (vendor-fence, F4)"
# Orca's settings document as its store holds it: codex's default args clean, another agent's holding a bypass
printf '{"agentDefaultArgs": {"codex": "--approve-for-me", "antigravity": "--dangerously-skip-permissions"}}\n' > "$T/orca-settings.json"
export HARNESS_ORCA_SETTINGS="$T/orca-settings.json"
: > "$STUB_ORCA_CALLS"
SESSIONPIPE_LAUNCHED_BY=codex:stale HC run --harness codex --runner orca --repo "$T/scratch" --name cxo --prompt x --json > "$T/cxo.json" 2>"$T/err"; check "$?" 0 "run --harness codex --runner orca (another agent's bypass flag refuses no codex worker)"
has "$STUB_ORCA_CALLS" "terminal create --worktree id:repo-1::$STUB_ORCA_WS/$TODAY-cxo --title $TODAY-cxo --command /usr/bin/env -i " \
    "  a terminal of ours in the worktree"
hasnt "$STUB_ORCA_CALLS" "CLAUDE_CODE_SESSION_ID=" "  no Claude session in its env"
has "$STUB_ORCA_CALLS" "CODEX_HOME=$HD/.codex" "  the vetted Codex home is explicit in Orca's environment"
has "$STUB_ORCA_CALLS" "TMPDIR=$HARNESS_CODEX_SCRATCH/codex-worker-" "  its own TMPDIR"
has "$STUB_ORCA_CALLS" "CHECK_LOGS=$HARNESS_CODEX_SCRATCH/codex-worker-" "  its own check logs too"
has "$STUB_ORCA_CALLS" "SESSIONPIPE_LAUNCHED_BY=claude-code:sess-attended " "  the session that asked is its launcher, never the one that session inherited"
has "$STUB_ORCA_CALLS" "$HARNESS_CODEX --approve-for-me -C $STUB_ORCA_WS/$TODAY-cxo -c 'default_permissions=\"regatta-fence\"'" \
    "  running codex behind the fence's permissions profile, never Orca's own launch"
cat > "$T/orca_tmp.py" <<'PY'
import re, sys
line = [x for x in open(sys.argv[1]) if "terminal create" in x and "TMPDIR=" in x][-1]
tmp = re.search(r"TMPDIR=(\S+)", line).group(1)
print('"%s"="write"' % tmp in line.replace('\\"', '"'))
PY
check "$(python3 -B "$T/orca_tmp.py" "$STUB_ORCA_CALLS")" True "  the worker's TMPDIR is the scratch its profile keeps writable"
check "$(grep 'worker-start' "$STUB_ORCA_CALLS" | grep -c -- '--agent')/$(grep -c 'worker-start.*--terminal term_own_' "$STUB_ORCA_CALLS")" "0/2" \
    "  worker-start --terminal (refused once while Orca learns the agent), never --agent codex"
check "$(jget "$T/cxo.json" '(d["harness"], d["branch"])')" "('orca', 'claude/laptop/$TODAY-cxo')" "  the record is the orca adapter's"
check "$(python3 -c 'import json,sys; print([x["agent"] for x in json.load(open(sys.argv[1]))])' "$HARNESS_RUNS_DIR/orca-workers.json")" "['codex']" \
    "  in the adapter's ledger of non-Claude workers"
check "$(( $(rc_live) - $(DISPATCH_RC_VENDORS=0 rc_live) ))" 1 "  dispatch-rc's run count holds the live worker (F6)"
H stop "$(jget "$T/cxo.json" 'd["session_id"]')" --harness orca > /dev/null 2>&1
check "$(( $(rc_live) - $(DISPATCH_RC_VENDORS=0 rc_live) ))" 0 "  stopped: no longer counted"
printf '{"agentDefaultArgs": {"codex": "--approve-for-me --dangerously-bypass-approvals-and-sandbox"}}\n' > "$T/orca-bad.json"
: > "$STUB_ORCA_CALLS"
HARNESS_ORCA_SETTINGS="$T/orca-bad.json" HC run --harness codex --runner orca --repo "$T/scratch" --name cxb --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "Orca's default args for codex hold a bypass flag: refused"
has "$T/err" "--dangerously-bypass-approvals-and-sandbox (settings.agentDefaultArgs.codex in $T/orca-bad.json)" "  naming the flag and what was read"
HARNESS_ORCA_SETTINGS="$T/orca-bad.json" HC run --harness orca --agent codex --repo "$T/scratch" --name cxb2 --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  the same through --harness orca --agent codex"
printf '{"agentDefaultArgs": {}, "experimentalNativeChat": true, "nativeChatPermissionMode": "full-access"}\n' > "$T/orca-chat.json"
HARNESS_ORCA_SETTINGS="$T/orca-chat.json" HC run --harness orca --agent codex --repo "$T/scratch" --name cxb3 --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "Orca's chat workers on full-access (its Yolo's other half): refused"
HARNESS_ORCA_SETTINGS="$T/no-such.json" HC run --harness orca --agent codex --repo "$T/scratch" --name cxb4 --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "Orca's settings unread: refused, never assumed clean"
check "$(grep -c 'worktree create' "$STUB_ORCA_CALLS")" 0 "  nothing made in Orca for any of them"
# Orca's own store, read-only: the active profile's profile-state.db, domain settings
OD="$T/orcadata"; mkdir -p "$OD/profiles/p1"; echo '{"activeProfileId": "p1"}' > "$OD/orca-profile-index.json"
python3 - "$OD/profiles/p1/profile-state.db" <<'PY'
import json, sqlite3, sys
c = sqlite3.connect(sys.argv[1]); c.execute("CREATE TABLE profile_state_documents (domain TEXT PRIMARY KEY, payload TEXT)")
c.execute("INSERT INTO profile_state_documents VALUES ('settings', ?)", (json.dumps({"agentDefaultArgs": {"codex": "--yolo"}}),)); c.commit()
PY
check "$(env -u HARNESS_ORCA_SETTINGS HARNESS_ORCA_DATA="$OD" python3 - "$B/harness_adapters/orca.py" <<'PY'
import importlib.util as u, sys
s = u.spec_from_file_location("orca_bp", sys.argv[1]); m = u.module_from_spec(s); s.loader.exec_module(m)
print(m.bypass_refusal("codex").split(" (")[0], m.bypass_refusal("claude"))
PY
)" "Orca's default args for codex hold --yolo None" "  read from Orca's own store (the active profile's settings document); a Claude worker is not this check's"
unset HARNESS_ORCA_SETTINGS

fi   # the portable part, to the live list

if want darwin; then   # the darwin part: the live list
echo "the real list against claude agents --json"
if command -v claude > /dev/null 2>&1 && [ "$(uname)" = Darwin ] && [ -d "$REAL_HOME/.claude/sessions" ]; then
  # sessions start and end between the two reads: compare, then once more on a difference
  same_ids() {
    HOME="$REAL_HOME" python3 "$B/harness" list --json 2>/dev/null > "$T/real.json"
    HOME="$REAL_HOME" claude agents --json 2>/dev/null > "$T/agents.json"
    python3 -c '
import json, sys
a = {x["session_id"] for x in json.load(open(sys.argv[1])) if x["native"].get("status")}   # registry-backed only
b = {x["sessionId"] for x in json.load(open(sys.argv[2]))}
print("same: %d" % len(a) if a == b else "differ: harness only %s, agents only %s" % (sorted(a - b), sorted(b - a)))' "$T/real.json" "$T/agents.json"
  }
  r=$(unset HARNESS_HOST; same_ids); case "$r" in same*) ;; *) sleep 2; r=$(unset HARNESS_HOST; same_ids);; esac
  case "$r" in same*) check same same "real list: the $r sessions claude agents --json lists";; *) check "$r" same "real list matches claude agents --json";; esac
else
  echo "  skip no claude here (CI): the real comparison runs on a Mac"
fi
fi   # the darwin part: the live list

if want portable; then   # the portable part, to research mode

echo "pick and the continue guard (review 2026-10-15)"
check "$(python3 - "$B/harness" "$T/projects/site" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("harness", sys.argv[1])
h = importlib.util.module_from_spec(importlib.util.spec_from_loader("harness", loader)); loader.exec_module(h)
two = [{"machine": "m", "session_id": None, "state": "submitted"}, {"machine": "m", "session_id": None, "state": "submitted"}]
rec, many = h.pick(two, "topic")
try:
    h.guard({"agent": "codex", "cwd": sys.argv[2]}, "orca"); g = "allowed"
except h.Failed as e:
    g = "refused %d" % e.code
print(rec, len(many or []), g)
PY
)" "None 2 refused 2" "two live records with no id yet are two (never guessed between); an Orca codex worker meets the public-repo rule"
# guarded(MARKER): each road's guard() for an unattended caller marked MARKER=dispatch, the cap with room
guarded() { env "$1=dispatch" STUB_SLOTS="0 4" python3 - "$B/harness" "$CW" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("harness", sys.argv[1])
h = importlib.util.module_from_spec(importlib.util.spec_from_loader("harness", loader)); loader.exec_module(h)
out = []
for harness, req in (("orca", {}), ("codex", {}), ("claude-code", {"runner": "orca"}), ("claude-code", {}), ("orca", {"agent": "codex"})):
    try:
        h.guard(dict(req, cwd=sys.argv[2]), harness); out.append("ok")
    except h.Failed as e:
        out.append(str(e.code))
print(" ".join(out))
PY
}
check "$(guarded REGATTA_UNATTENDED)" "2 ok 2 ok ok" \
  "unattended: an Orca Claude worker still refused (no cap counts it); a Codex run and an Orca codex worker pass, counted by the cap (vendor-fence, F6)"
check "$(guarded CLAUDE_UNATTENDED)" "2 ok 2 ok ok" "  the old marker name alone: judged the same"

echo "the spawn gate (confidential-reach S6's fourth landing review, item 6): a start around dispatch asks it"
# an open repo, and a confidential scope's checkout under the projects folder the core reads (common.PROJECTS)
S6P=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.PROJECTS)' "$B/../lib")
git init -q "$S6P/s6node"; git init -q -b main "$T/s6open"; printf -- '# Test repository\n' > "$T/s6open/AGENTS.md"
git -C "$T/s6open" add -A; git -C "$T/s6open" -c user.email=t@t -c user.name=t commit -qm init
printf '{"repos": {"s6node": {}}, "scopes": {"node": {"repos": ["s6node"], "confidential": true}}}\n' > "$T/s6-reg.json"
cat > "$T/s6guard.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("harness", sys.argv[1])
h = importlib.util.module_from_spec(importlib.util.spec_from_loader("harness", loader)); loader.exec_module(h)
out = []
# run --harness orca, run --harness codex, an Orca-run claude worker, retry (an Orca worker), resume of a Codex
# run, and a claude-code run, which bin/dispatch judges itself
for harness, req in (("orca", {}), ("codex", {}), ("claude-code", {"runner": "orca"}), ("orca", {"agent": "claude"}),
                     ("codex", {"prompt": "next turn"}), ("claude-code", {})):
    try:
        h.guard(dict(req, cwd=sys.argv[2]), harness); out.append("ok")
    except h.Failed as e:
        out.append(str(e.code)); print(e, file=sys.stderr)
print(" ".join(out))
PY
# attended callers: this suite may run inside a dispatched session, whose CLAUDE_UNATTENDED refuses every Orca start
S6ENV=(env -u CLAUDE_UNATTENDED -u CLAUDE_CODE_DISABLE_BACKGROUND_TASKS -u CLAUDE_CODE_SESSION_ID)
(cd "$S6P/s6node" && "${S6ENV[@]}" CLAUDE_REPOS_JSON="$T/s6-reg.json" python3 "$T/s6guard.py" "$B/harness" "$T/s6open") > "$T/out" 2> "$T/err"
check "$(cat "$T/out")" "2 2 2 2 2 ok" "item 6: from inside a confidential scope into an open repo, orca, codex, an Orca claude worker, a retry and a resume: refused; claude-code goes by dispatch's own gate"
has "$T/err" "refused for good, a run out of a confidential scope with no review that vouches for what it is handed" "  in the gate's words"
has "$T/err" "a --start from inside a confidential scope hands the run a prompt no review read" "  saying why: its prompt is unreviewed"
(cd "$T/s6open" && "${S6ENV[@]}" CLAUDE_REPOS_JSON="$T/s6-reg.json" python3 "$T/s6guard.py" "$B/harness" "$T/s6open") > "$T/out" 2> "$T/err"
check "$(cat "$T/out")" "ok ok ok ok ok ok" "  the same starts from an open caller: let through"
# the sessions folder of the suite's own login dir, as the core names it (the publish gate)
S6SD=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.Path.home() / ".claude" / "sessions")' "$B/../lib")
mkdir -p "$S6SD"; printf '{"pid": 99996, "sessionId": "s6-harness", "cwd": "%s", "updatedAt": 9}\n' "$S6P/s6node" > "$S6SD/99996.json"
(cd "$T/s6open" && "${S6ENV[@]}" CLAUDE_CODE_SESSION_ID=s6-harness CLAUDE_REPOS_JSON="$T/s6-reg.json" python3 "$T/s6guard.py" "$B/harness" "$T/s6open") > "$T/out" 2> "$T/err"
check "$(cat "$T/out")" "2 2 2 2 2 ok" "  a node session's \`cd <open repo> && harness …\`: refused by its session's folder, as dispatch judges it"
rm -f "$S6SD/99996.json"
for v in run resume retry; do
  check "$(sed -n "/^def cmd_$v(/,/^def /p" "$B/harness" | grep -c 'guard(')" "1" "  cmd_$v goes through guard, the gate with it"
done
# S6's fifth landing review, item 12: the tree judged is the one the run reads — the worktree's own HEAD, so a
# reviewed seed with a newer unreviewed brief that origin never got is refused, where origin's ref (none) passed
S6M="confidential:$(printf node | shasum -a 256 | cut -c1-8)"
git -C "$T/s6open" checkout -q -b claude/laptop/2026-10-30-hx; mkdir -p "$T/s6open/docs/handoff"
echo "# hx brief" > "$T/s6open/docs/handoff/2026-10-30-hx.md"
printf '{"origin": "%s", "sha256": "%s", "scan": "clean", "judge": "clean"}\n' "$S6M" "$(shasum -a 256 "$T/s6open/docs/handoff/2026-10-30-hx.md" | cut -d' ' -f1)" > "$T/s6open/docs/handoff/2026-10-30-hx.review"
echo "# a later brief, never reviewed" > "$T/s6open/docs/handoff/2026-10-31-hx.md"
git -C "$T/s6open" add docs; git -C "$T/s6open" -c user.email=t@t -c user.name=t commit -qm "seed: hx, and a newer brief"
cat > "$T/s6one.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("harness", sys.argv[1])
h = importlib.util.module_from_spec(importlib.util.spec_from_loader("harness", loader)); loader.exec_module(h)
print(h.spawn_refusal({"branch": sys.argv[3]} if len(sys.argv) > 3 else {}, "orca", sys.argv[2]))
PY
(cd "$T/s6open" && "${S6ENV[@]}" CLAUDE_REPOS_JSON="$T/s6-reg.json" python3 "$T/s6one.py" "$B/harness" "$T/s6open" claude/laptop/2026-10-30-hx) > "$T/out" 2>&1
has "$T/out" "its seed carries docs/handoff/2026-10-31-hx.md, newer than the brief its review vouches for" \
  "item 12: an Orca start on its branch's worktree judges the worktree's HEAD (unpushed), not origin's ref: refused"
git -C "$T/s6open" checkout -q main
# the sixth landing review: a branch named that this host has neither made nor fetched judged no tree, so an open
# caller's spawn passed (the fallback named a remote ref that is not there). Refused for now, in the waiting words
(cd "$T/s6open" && "${S6ENV[@]}" CLAUDE_REPOS_JSON="$T/s6-reg.json" python3 "$T/s6one.py" "$B/harness" "$T/s6open" claude/laptop/2026-10-30-nothere) > "$T/out" 2>&1
has "$T/out" "is refused for now" "sixth review: an Orca start naming a branch this host has not got: refused for now"
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words"
printf '{"repos": {"s6node": {}}, "scopes": {"node": {"repos": ["s6node"]}}}\n' > "$T/s6-open-reg.json"
(cd "$T/s6open" && "${S6ENV[@]}" CLAUDE_REPOS_JSON="$T/s6-open-reg.json" python3 "$T/s6one.py" "$B/harness" "$T/s6open" claude/laptop/2026-10-30-nothere) > "$T/out" 2>&1
check "$(cat "$T/out")" "None" "  with no confidential scope in the registry: nothing to judge, let through as before"
# a copy run from its file whose core does not import refuses (dispatch does); a peer's stdin copy judges nothing
mkdir -p "$T/hcopy/bin" "$T/hcopy/lib"; cp "$B/harness" "$T/hcopy/bin/harness"; echo 'raise ImportError("no core here")' > "$T/hcopy/lib/core_path.py"
(cd "$S6P/s6node" && "${S6ENV[@]}" CLAUDE_REPOS_JSON="$T/s6-reg.json" python3 "$T/s6one.py" "$T/hcopy/bin/harness" "$T/s6open") > "$T/out" 2>&1
has "$T/out" "the regatta core did not load here" "  a harness whose core did not import: refused, never an ungated start (fails closed)"
cat > "$T/s6peer.py" <<'PY'
import sys
g = {"__name__": "harness_peer"}
exec(compile(open(sys.argv[1]).read(), "<stdin>", "exec"), g)   # as a peer runs it from stdin: no __file__, no core
print(g["spawn_refusal"]({}, "orca", sys.argv[2]))
PY
check "$(python3 "$T/s6peer.py" "$B/harness" "$T/s6open")" "None" "  a peer's stdin copy: no core by design, nothing judged (its caller was judged on its own Mac)"
# a refusal a wait fixes (a torn registry) says the cap's waiting words, as dispatch's does (AGENTS.md's trap)
printf '{"repos": ' > "$T/s6-torn.json"
(cd "$S6P/s6node" && "${S6ENV[@]}" CLAUDE_REPOS_JSON="$T/s6-torn.json" python3 "$T/s6one.py" "$B/harness" "$T/s6open") > "$T/out" 2>&1
has "$T/out" "is refused for now" "  a torn registry from inside the node: refused for now"
has "$T/out" "the next step waits for a run to end" "  in the cap's waiting words, so a managed run ending on it is no unrelayed ask"

echo "orca --account: a Claude worker on a login Orca cannot select, in a terminal of ours (docs/record/orca-accounts-2026-10-16.md)"
# a stand-in bin/account: pick → acct-b on its own dir; limits → the row asked for; every call logged
cat > "$T/account" <<'PY'
#!/usr/bin/env python3
import json, os, sys
open(os.environ["STUB_ACCOUNT_CALLS"], "a").write(" ".join(sys.argv[1:]) + "\n")
if sys.argv[1] == "pick":
    if os.environ.get("STUB_ACCOUNT_SHORT"):
        print(json.dumps({"account": None, "skipped": [["acct-b", "ship s stays on acct-b and waits: 5h 60% > 50%"]]})); sys.exit(3)
    if os.environ.get("STUB_ACCOUNT_CODEX"):
        print(json.dumps({"account": "codex-x", "provider": "codex", "env": {"CODEX_HOME": "/c"}, "skipped": []})); sys.exit(0)
    print(json.dumps({"account": "acct-b", "env": {"CLAUDE_CONFIG_DIR": "/orca data/acct-b"}, "skipped": []}))
elif sys.argv[1] == "limits":
    lab = sys.argv[2]
    print(json.dumps([{"label": lab, "here": lab != "acct-gone", "denied": "shop" if lab == "acct-c" else None,
                       "provider": "codex" if lab.startswith("codex-") else "claude",
                       "env": {} if lab == "acct-a" else {"CLAUDE_CONFIG_DIR": "/orca data/" + lab}, "why": "ok"}]))
PY
chmod +x "$T/account"
export HARNESS_ACCOUNT="$T/account" STUB_ACCOUNT_CALLS="$T/account.calls" HARNESS_ORCA_START_WAIT=10 HARNESS_ORCA_OWN="$T/own.json"
: > "$STUB_ORCA_CALLS"; : > "$STUB_ACCOUNT_CALLS"
H run --harness orca --repo "$T/scratch" --name acct --prompt "reply DONE" --account auto --ship shop/b7 \
  --model sonnet --effort high --json > "$T/oa.json" 2>"$T/err"
check "$?" 0 "run --harness orca --account auto --ship: exits 0"
has "$STUB_ACCOUNT_CALLS" "pick --repo $T/scratch --json --ship shop/b7 --no-pin" "  the login is bin/account's pick, for the ship, not pinned yet"
has "$STUB_ACCOUNT_CALLS" "ships --pin shop/b7 acct-b" "  pinned once the worker started"
check "$(awk '/pick --repo/ {p=NR} /ships --pin/ {q=NR} END {print (p && q > p) ? "after" : "before"}' "$STUB_ACCOUNT_CALLS")" "after" "  the pin after the pick"
has "$STUB_ORCA_CALLS" "terminal create --worktree id:repo-1::$STUB_ORCA_WS/$TODAY-acct --title $TODAY-acct --command env -u CLAUDE_CODE_OAUTH_TOKEN " \
    "  a terminal in the worktree runs claude"
has "$STUB_ORCA_CALLS" " 'CLAUDE_CONFIG_DIR=/orca data/acct-b' " "  …on that login's dir"
has "$STUB_ORCA_CALLS" " claude --model sonnet --effort high" "  …model and effort on its command line"
check "$(grep -c 'worker-start.*--terminal term_own_' "$STUB_ORCA_CALLS")" 2 "  worker-start --terminal: refused once (agent not yet known), then taken"
check "$(grep 'worker-start' "$STUB_ORCA_CALLS" | grep -c -- '--agent\|--model')" 0 "  no --agent or --model beside --terminal (Orca refuses them)"
check "$(jget "$T/oa.json" 'd["account"]')" "acct-b" "  the record names the login"
OWN=$(jget "$T/oa.json" 'd["native"]["own_terminal"]')
check "$(jget "$T/own.json" 'd')" "['$OWN']" "  the terminal recorded as this adapter's own"
H stop "$(jget "$T/oa.json" 'd["session_id"]')" --harness orca --json > "$T/os2.json" 2>"$T/err"
check "$?" 0 "stop: exits 0"
has "$STUB_ORCA_CALLS" "terminal close --terminal $OWN" "  the terminal we started is closed (Orca retains an external one)"
check "$(jget "$T/own.json" 'd')" "[]" "  and no longer recorded"
: > "$STUB_ORCA_CALLS"
H run --harness orca --repo "$T/scratch" --name acct4 --prompt x --account acct-a --json > "$T/o4.json" 2>"$T/err"
check "$?" 0 "--account acct-a (the default dir)"
has "$STUB_ORCA_CALLS" " -u CLAUDE_CONFIG_DIR " "  our terminal with CLAUDE_CONFIG_DIR unset — never the account Orca has selected"
check "$(grep -c 'worker-start.*--agent' "$STUB_ORCA_CALLS") $(jget "$T/o4.json" 'd["account"]')" "0 acct-a" "  no Orca --agent start, the label recorded"
check "$(grep -c 'ships --pin' "$STUB_ACCOUNT_CALLS")" 1 "  a named login with no --ship pins nothing"
: > "$STUB_ORCA_CALLS"
STUB_ACCOUNT_SHORT=1 H run --harness orca --repo "$T/scratch" --name acct5 --prompt x --account auto --ship s > /dev/null 2>"$T/err"
check "$?" 1 "no login may run it (the ship's waits): exit 1"
has "$T/err" "ship s stays on acct-b and waits" "  saying why"
check "$(grep -c 'worktree create' "$STUB_ORCA_CALLS")" 0 "  nothing made in Orca first"
H run --harness orca --repo "$T/scratch" --name acct6 --prompt x --account acct-c > /dev/null 2>"$T/err"; check "$?" 2 "a login the repo is routed off (tenancy): refused"
H run --harness orca --repo "$T/scratch" --name acct7 --prompt x --account acct-gone > /dev/null 2>"$T/err"; check "$?" 2 "a login not on this Mac: refused"
H run --harness orca --repo "$T/scratch" --name acct9 --prompt x --account codex-x > /dev/null 2>"$T/err"; check "$?" 2 "a Codex login named: refused (claude would run on the default login)"
STUB_ACCOUNT_CODEX=1 H run --harness orca --repo "$T/scratch" --name acct10 --prompt x --account auto > /dev/null 2>"$T/err"; check "$?" 2 "a pick that answers a Codex login: refused"
H run --harness orca --repo "$T/scratch" --name acct8 --prompt x --account auto --agent codex > /dev/null 2>"$T/err"; check "$?" 2 "--account with a codex worker: refused"
STUB_ORCA_UNCONF=99 STUB_ORCA_SCREEN="Yes, I trust this folder" HARNESS_ORCA_START_WAIT=4 \
  H run --harness orca --repo "$T/scratch" --name acct9 --prompt x --account auto > /dev/null 2>"$T/err"
check "$?" 1 "a claude that never reaches Orca: exit 1 after the bounded wait"
has "$T/err" "folder-trust dialog" "  the trust dialog named as the cause"
check "$(tail -1 "$STUB_ORCA_CALLS" | cut -d' ' -f1-2)" "terminal close" "  and its terminal closed"
# bin/harness loads an adapter with a bare __file__, so orca.py's own path resolves against the cwd:
# a checkout whose bin/account is the stub, run from / with no HARNESS_ACCOUNT, finds it through ctx.coding
mkdir -p "$T/copy/bin" && cp -R "$B/harness" "$B/harness_adapters" "$T/copy/bin/" && cp "$T/account" "$T/copy/bin/account"
# with its lib/ and the core named (REGATTA_HOME): a copy whose core does not import refuses every Orca start
# (the spawn gate fails closed, S6's fifth landing review), which is not what this case is about
cp -R "$B/../lib" "$T/copy/lib"
: > "$STUB_ACCOUNT_CALLS"
(cd / && env -u HARNESS_ACCOUNT REGATTA_HOME="$(cd "$B/../../.." && pwd)" python3 "$T/copy/bin/harness" run --harness orca --repo "$T/scratch" --name acct11 --prompt x \
  --account auto > /dev/null 2>"$T/err")
check "$?" 0 "--account auto from another cwd, bin/account by the checkout ctx names"
has "$STUB_ACCOUNT_CALLS" "pick --repo $T/scratch --json" "  the checkout's own bin/account answered"
unset HARNESS_ACCOUNT STUB_ACCOUNT_CALLS HARNESS_ORCA_START_WAIT HARNESS_ORCA_OWN

check "$(python3 - "$B/harness" "$T" <<'PY'
import importlib.machinery, importlib.util, os, sys
l = importlib.machinery.SourceFileLoader("hx", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hx", l)); l.exec_module(m)
open(sys.argv[2] + "/cx-bin", "wb").write(b"\xcf\xfa\xed\xfe")
os.environ["HARNESS_CODEX"] = sys.argv[2] + "/cx-bin"; a = m.stand_in_codex()
os.environ["HARNESS_CODEX"] = sys.argv[2] + "/cbin/codex"; b = m.stand_in_codex()
open(sys.argv[2] + "/cx-node", "w").write("#!/usr/bin/env node\n")
os.environ["HARNESS_CODEX"] = sys.argv[2] + "/cx-node"; print(a, b, m.stand_in_codex())
PY
)" "False True False" "stand_in_codex(): a copy of a compiled codex is the real one, as is npm's node launcher; the suite's script is a stand-in (rounds 2, 5)"
env -i PATH="$PATH" HOME="$HOME" REGATTA_FENCE_CLEAN=1 OPENAI_API_KEY=x python3 "$B/harness" run --harness codex --mode research --prompt x \
  > /dev/null 2>"$T/rx.err"
check "$?/$(grep -c '^harness: refused: .*OPENAI_API_KEY' "$T/rx.err")/$(grep -c Traceback "$T/rx.err")" "2/1/0" \
  "research mode whose one clean re-exec still holds a credential-named variable: refused, exit 2, never a traceback (round 5b)"
env -i PATH="$PATH" HOME="$HOME" REGATTA_FENCE_CLEAN=1 OPENAI_API_KEY=x python3 "$B/harness" --mode x research > /dev/null 2>"$T/rx2.err"
check "$(grep -c -e '^harness: refused' -e Traceback "$T/rx2.err")" 0 "  'research' as another flag's word: no re-exec judged (round 5b)"
env -i PATH="$PATH" HOME="$HOME" REGATTA_FENCE_CLEAN=1 OPENAI_API_KEY=x python3 "$B/harness" run --harness codex --mode x --mode research --prompt x \
  > /dev/null 2>"$T/rx3.err"
check "$?/$(grep -c '^harness: refused: .*OPENAI_API_KEY' "$T/rx3.err")" "2/1" \
  "  --mode given twice, research last: judged as parse() reads it, the re-exec's refusal included (round 6)"
check "$(python3 - "$B/harness_adapters/codex.py" "$T/detach.out" <<'PY'
import importlib.machinery, importlib.util, os, socket, stat, sys, time
l = importlib.machinery.SourceFileLoader("cx", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("cx", l)); l.exec_module(m)
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1); fd = srv.fileno()
def fn():
    try:
        r = "socket" if stat.S_ISSOCK(os.fstat(fd).st_mode) else "none"
    except OSError:
        r = "none"
    open(sys.argv[2], "w").write(r)
m._detach(fn, close=[fd])
for _ in range(50):
    if os.path.exists(sys.argv[2]) and open(sys.argv[2]).read():
        break
    time.sleep(0.1)
print(open(sys.argv[2]).read())
PY
)" "none" "_detach(close=…): the detached wrapper holds no copy of the proxy's socket (round 6)"
echo "exit_report: no git in a research run's copy (round 2: a planted core.fsmonitor ran as the owner)"
git init -q "$T/fsm" && git -C "$T/fsm" config core.fsmonitor "touch $T/fsm-ran; false"
check "$(python3 - "$B/harness" "$T/fsm" <<'PY'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("hx", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("hx", l)); l.exec_module(m)
r = m.exit_report({"cwd": sys.argv[2], "native": {"mode": "research"}})
m.git_out(sys.argv[2], "status", "--porcelain")
print(r["files_changed"])
PY
)/$([ -e "$T/fsm-ran" ] && echo ran || echo never)" "None/never" "  a research record's cwd is never read by git, and no repo's fsmonitor runs from git_out"
fi   # the portable part, to research mode

if want darwin; then   # the darwin part: research mode, under the real seatbelt
if [ "$part" = darwin ]; then   # run alone: what the portable part's sections left that research mode's cases read
  mkrepo "$T/scratch" "# Test repository"; mkrepo "$T/projects/site" "# Test repository"
  echo site > "$(cfg_own wharf-runs/public-repos)"   # a public repo, so research mode's refusal of one is that refusal
  CW="$T/scratch-wt"; export HARNESS_CODEX_SCRATCH="$T/cxs"; mkdir -p "$HARNESS_CODEX_SCRATCH"
fi
echo "codex research mode: one fenced, read-only turn over a copy, judged by --repo and the copy (principal tier S3)"
# a dot-free scratch root of its own: the copy's path is a key of codex's profile, split at dots
RS=$(mktemp -d "${TMPDIR:-/tmp}/harness-research-XXXXXX"); RS=$(cd "$RS" && pwd -P)
# a stand-in bin/account for the vendor fence research mode asks since the fourth landing review (finding 2): the
# login it names owns the repo, unless STUB_RESEARCH_FOREIGN
cat > "$RS/account" <<'PY'
#!/usr/bin/env python3
import json, os, sys
if sys.argv[1] == "pick":
    print(json.dumps({"account": "codex-r", "provider": "codex", "env": {}, "skipped": [],
                      "owns": not os.environ.get("STUB_RESEARCH_FOREIGN")}))
PY
chmod +x "$RS/account"; export HARNESS_ACCOUNT="$RS/account"
# the Codex arm's road pinned to the runner's here (`<host>:-`): a Mac with a `codex` user takes it as the arm's by
# default (council-arm-users), and these cases are the runner's road's but where they say not
HN=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())' "$B/../../regatta/hooks")
mkdir -p "$(cfg_own regatta)"; echo "$HN:-" > "$(cfg_own regatta/council-codex-user)"
# a copy as wharf's council lays one out: <run>/arms/<arm>/copy, the run dir 0700 and marked
RR="$RS/run"; CP="$RR/arms/a/box/copy"; mkdir -p "$CP"; chmod 700 "$RR"; : > "$RR/.council-run"
# the box's scratch CODEX_HOME, as council's fence.arm_home makes it: auth.json alone
mkhome() { mkdir -p "$1/home"/.codex && printf '{}' > "$1/home"/.codex/auth.json; }
BH=box/home   # an arm's scratch HOME, by a name the publish gate reads as no home path
mkhome "$RR/arms/a/box"
export STUB_FEATURES="$RS/features.txt"
python3 -c 'import os, sys
from importlib.machinery import SourceFileLoader
sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[1])))
f = SourceFileLoader("fence", sys.argv[1]).load_module()
open(sys.argv[2], "w").write("".join("%-40s stable             true\n" % n for n in sorted(set(f.CODEX_FEATURES) - set(getattr(f, "CODEX_DEFAULT_OFF", ())))))' \
  "$B/../../regatta/hooks/fence.py" "$STUB_FEATURES"
nrec() { ls "$HARNESS_RUNS_DIR"/codex-*.json 2>/dev/null | wc -l | tr -d ' '; }
lastev() { ls -t "$HARNESS_RUNS_DIR"/codex-*.jsonl | head -1; }
stubev() { python3 -c 'import json,sys
for l in open(sys.argv[1]):
    try: e = json.loads(l)
    except ValueError: continue
    if isinstance(e, dict) and e.get("type") == "stub": print(eval(sys.argv[2], {"d": e})); break' "$(lastev)" "$1"; }
HC="$HD/copy"; mkdir -p "$RS/dot.ted" "$HC"; echo x > "$CP/AGENTS.md"
CXA="$B/harness_adapters/codex.py"
cxa() {   # cxa <python using module m> [arg…]: the codex adapter loaded as a module, the args from sys.argv[3]
  python3 - "$CXA" "$@" <<'PY'
import os, sys, types
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(sys.argv[1]), "../../../regatta/hooks")))
m = types.ModuleType("codex_adapter"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
exec(sys.argv[2])
PY
}
: > "$STUB_CODEX_CALLS"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt "a paper" --name rs1 --json > "$T/rs.json" 2>"$T/err"
rc=$?
check "$rc" 0 "a research run in a copy outside ~ and the repo: exit 0, in the foreground"
# a refusal here fails every research case after it (#664's macOS share, 2026-11-11, its cause never printed): print
# its words, which the log otherwise never shows
[ "$rc" = 0 ] || sed 's/^/    its stderr: /' "$T/err"
check "$(jget "$T/rs.json" '(d["state"], d["last_message"], d["native"]["mode"], d["native"]["usage"], d["cwd"])')" \
  "('completed', 'DONE', 'research', {'input_tokens': 1, 'output_tokens': 1}, '$CP')" "  ended when it returns: the reply, the mode, the usage, the copy as cwd"
check "$(stubev 'd["argv"].split(" --disable ")[0]')" "exec --json --ephemeral --skip-git-repo-check -C $CP" \
  "  codex exec in the copy, ephemeral"
check "$(stubev '[x for x in ("--disable apps", "--disable plugins", "--disable multi_agent", "--disable hooks", "--disable shell_tool", "--dangerously-bypass-approvals-and-sandbox", "shell_environment_policy.inherit=\"core\"", "--approve-for-me", "permissions.research") if x in d["argv"]]')" \
  "['--disable apps', '--disable plugins', '--disable multi_agent', '--disable hooks', '--dangerously-bypass-approvals-and-sandbox', 'shell_environment_policy.inherit=\"core\"']" \
  "  the connectors, sub-agents and hooks off, its shell on, its own sandbox off (the seatbelt holds it); never --approve-for-me"
check "$(stubev '(d["argv"].endswith(" -"), d["stdin"], d["cwd"], d["env"]["CODEX_HOME"], d["env"]["HTTPS_PROXY"].startswith("http://127.0.0.1:"))')" \
  "(True, 'a paper', '$CP', '$RR/arms/a/$BH/.codex', True)" "  the prompt on stdin; the box's scratch CODEX_HOME; the proxy its door"
check "$(stubev '[n for n in ("STUB_CODEX_CALLS", "HARNESS_RUNS_DIR", "GIT_CONFIG_GLOBAL", "REGATTA_CONFIG") if n in d["names"]]')" "['STUB_CODEX_CALLS', 'GIT_CONFIG_GLOBAL']" \
  "  an allowlisted environment: the stand-in's own variables and git's pointed-away config, none of the caller's"
check "$(wc -c < "$STUB_CODEX_CALLS" | tr -d ' ')/$([ -s "$RR/arms/a/arm.sb" ] && echo profile)" "0/profile" \
  "  under the seatbelt: no write outside its box; the profile beside the box, the caller's"
check "$(cxa '
import types
m._fence = lambda: types.SimpleNamespace(available=lambda: False)
class Ctx:
    def fail(self, msg, code=1): raise SystemExit("%d %s" % (code, msg))
try:
    m.research(Ctx(), {"cwd": "/nowhere", "prompt": "p", "timeout": 5}); print("ran")
except SystemExit as e:
    print(str(e)[:20])')" "2 no seatbelt here (" "  no seatbelt (off macOS): refused"
H resume "$(jget "$T/rs.json" 'd["session_id"]')" --prompt more > /dev/null 2>"$T/err"; check "$?" 2 "  a research run is never continued"
: > "$STUB_CODEX_CALLS"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --review main --json > "$T/rv.json" 2>"$T/err"; check "$?" 0 "--review BASE: codex exec review, no prompt needed"
check "$(stubev 'd["argv"].endswith(" review --base main") and "--dangerously-bypass-approvals-and-sandbox" in d["argv"]')" "True" \
  "  the fence's flags, then review --base main, no stdin dash"
hasnt "$STUB_CODEX_CALLS" "codex plugin list" "no \`codex plugin list\` gate: the shell is the arm's, whatever the account holds (F7 fences its connectors)"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --text-only > /dev/null 2>"$T/err"; check "$?" 1 "--text-only is no flag now: no text-only road"
has "$T/err" "unexpected '--text-only'" "  saying so"
echo "codex research mode on the arm's own user (council-arm-users): council's read of the road and harness's agree"
n0=$(nrec)
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --arm-user nobody > /dev/null 2>"$T/err"
check "$?/$(nrec)" "2/$n0" "council judged the road as a user's and this Mac's key says the runner's: refused before codex starts"
has "$T/err" "judged the Codex arm's road as nobody" "  naming both reads"
echo "$HN:no-such-user-x" > "$(cfg_own regatta/council-codex-user)"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x > /dev/null 2>"$T/err"
check "$?/$(nrec)" "2/$n0" "a key naming no user on this Mac: refused, never run as the runner"
has "$T/err" "no such user" "  saying so"
echo "$HN:-" > "$(cfg_own regatta/council-codex-user)"
H run --harness codex --name t --prompt x --repo "$T/scratch" --arm-user nobody > /dev/null 2>"$T/err"
check "$?" 2 "--arm-user outside research mode: refused"
has "$T/err" "--arm-user is research mode's" "  saying so"
check "$(cxa '
import os, signal, subprocess
p = subprocess.Popen(["/bin/sleep", "30"], start_new_session=True)
seen = []
m._fence = lambda: type("F", (), {"kill_as": staticmethod(lambda u, g: seen.append((u, g == q.pid)))})
m._killpg(p.pid, signal.SIGTERM, "nobody")
p.wait()
q = subprocess.Popen(["/bin/sleep", "30"], start_new_session=True)
m._killpg(q.pid, signal.SIGKILL, "nobody")
q.wait()
try:
    m._killpg(q.pid, signal.SIGKILL, "nobody")
    gone = "sent"
except ProcessLookupError:
    gone = "gone"
print(seen, gone)')" "[('nobody', True)] gone" \
  "_killpg(): a KILL goes as the arm's user first while its group lives (the runner's reaches only sudo); a TERM does not (sudo relays it); a group gone asks no sudo"
GR="$RS/gsafe"; git init -q -b main "$GR" && git -C "$GR" commit -q --allow-empty -m one; GR=$(cd "$GR" && pwd -P)
check "$(cxa '
import os, subprocess, sys
sys.path.insert(0, sys.argv[4])   # the core, for the adapter _fence()
gr = sys.argv[3]
g = m._git_safe(gr)
argv = m.research_argv({"review": "main"}, gr, "/x/codex", 4242, extra_set=g)
env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_TEST_ASSUME_DIFFERENT_OWNER="1")
plain = subprocess.run(["git", "-C", gr, "rev-parse", "HEAD"], env=env, capture_output=True).returncode
safe = subprocess.run(["git", "-C", gr, "rev-parse", "HEAD"], env=dict(env, **g), capture_output=True).returncode
setline = [a for a in argv if a.startswith("shell_environment_policy.set=")][0]
print(plain, safe, "GIT_CONFIG_PARAMETERS=" in setline, "HTTPS_PROXY" in setline, [n for n in g if m._fence().SECRET_KEY.search(n)])' "$GR" "$B/../../regatta/hooks")" "128 0 True True []" \
  "_git_safe(): on the user road the scratch repo the runner made is safe.directory for codex and its shell (git refuses a repo another user owns: 128, then 0), beside the proxy in the shell's set; no name the holders gate reads as a credential (round 2)"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> %s/msudo.log\nexit "${STUB_MSUDO_RC:-1}"\n' "$RS" > "$RS/msudo"; chmod +x "$RS/msudo"; : > "$RS/msudo.log"
check "$(REGATTA_FENCE_SUDO="$RS/msudo" cxa '
import sys; sys.path.insert(0, sys.argv[3])   # the core, for the adapter _fence()
print(m.managed_why("nobody"))
import os; os.environ["STUB_MSUDO_RC"] = "0"
print("domain sets" in (m.managed_why("nobody") or ""))' "$B/../../regatta/hooks")/$(grep -c -- '^-n -u nobody -- /usr/bin/env -i HOME=[^ ]* PATH=/usr/bin:/bin /usr/bin/defaults read com.openai.codex config_toml_base64$' "$RS/msudo.log")" "None
True/2" \
  "managed_why(): on the user road the com.openai.codex domain is read as the arm's user, its HOME its own (the runner's domain is not the one codex reads there); a key there refuses"
check "$(REGATTA_RENDER_CHROME="$T/render-chrome" cxa '
import os, sys, types
from unittest.mock import patch
rr = m._renderrelay(respect_council=True)
assert rr is not None and m._renderrelay() is rr
gh = m._lib("ghgate")
f = m._fence()
sys.path.insert(0, os.path.dirname(os.path.abspath(f.__file__)))
import vendorbox
got, started = [], []
class FakeBox:
    def __init__(self, spec, **kw):
        self.spec = spec
        self.real = "/real/codex"
        self.port = 4242
        self.profile = "/x/arm.sb"
        self.proxy = types.SimpleNamespace(server=types.SimpleNamespace(fileno=lambda: 0))
        self.relay_env = {"KEEL_CHROME": "/b/.relay/chrome-relay", "CHROME": "/b/.relay/chrome-relay",
                          "REGATTA_RENDER_DIR": "/b/tmp/r", "REGATTA_RENDER_WAIT": "630"} if spec.broker else {}
        if spec.broker:   # a box from an older core has no such property: read as none
            self.ports_env = f.ports_env((46100, 46101))
        got.append((spec.user, spec.review, spec.broker is not None))
    def close_fds(self): return [0, 99] if self.spec.broker else [0]
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def seatbelt(self, *a, **k): return {}
    def wrap(self, argv): return list(argv)
    def close(self): pass
def fake_start(ctx, req, cwd, *a, argv=None, close=(), **kw):
    started.append((next(x for x in argv if x.startswith("shell_environment_policy.set=")), list(close)))
    raise SystemExit(0)
codex_home = os.path.join(os.path.dirname(sys.argv[3]), "home", ".codex")
os.makedirs(codex_home, exist_ok=True)
open(os.path.join(codex_home, "auth.json"), "w").write("{}")
with patch.object(rr, "arm_chrome", return_value=os.environ["REGATTA_RENDER_CHROME"]), \
     patch.object(m, "_fence", return_value=f), \
     patch.object(f, "available", return_value=True), \
     patch.object(f, "box_why", return_value=None), \
     patch.object(f, "install_of", return_value=("/real/codex", "/real")), \
     patch.object(f, "codex_features", return_value=([], None)), \
     patch.object(m, "managed_why", return_value=None), \
     patch.object(m, "_claim_slot", return_value=None), \
     patch.object(m, "_start", fake_start), \
     patch.object(gh, "relay", return_value={}) as github, \
     patch.object(gh, "start", return_value={}) as facts, \
     patch.object(f.Credential, "in_box", return_value=types.SimpleNamespace(withdraw=lambda *a: None)), \
     patch.object(vendorbox, "Box", FakeBox):
    def _fail(msg, code=1):
        raise AssertionError("unexpected fail(%s): %s" % (code, msg))
    for u, rv in ((None, False), ("nobody", True), ("nobody", False)):
        with patch.object(f, "arm_user", return_value=u):
            try:
                m.research(types.SimpleNamespace(fail=_fail),
                           {"cwd": sys.argv[3], "prompt": "p", "timeout": 5, "arm-user": u or f.RUNNER_ROAD,
                            "review": "main" if rv else None})
            except SystemExit:
                pass
    github.assert_not_called()
    facts.assert_not_called()
assert all("REGATTA_GH_RELAY_DIR" not in s and "GH_TOKEN" not in s for s, _ in started)
keys = ("KEEL_CHROME=", "CHROME=", "REGATTA_RENDER_DIR=", "REGATTA_RENDER_WAIT=")
print(got, [all(k in s for k in keys) for s, _ in started], [c for _, c in started])
print(["REGATTA_ARM_PORTS=\"46100 46101\"" in s and "NO_PROXY=\"127.0.0.1,localhost,::1\"" in s for s, _ in started])
' "$CP")" "[(None, False, False), ('nobody', True, False), ('nobody', False, True)] [False, False, True] [[0], [0], [0, 99]]
[False, False, True]" \
  "codex research mode: render broker enabled only for non-review arm on its own user (never runner road or --review), shell_environment_policy.set carries relay env and the arm's own ports, and close_fds() passes broker fds"
echo "codex research mode: F7, the login withdrawn at codex's first request to chatgpt.com"
STUB_CODEX_VENDOR=1 STUB_CODEX_CMD=1 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --json > "$T/r7.json" 2>"$T/err"
check "$?" 0 "a turn whose codex asks chatgpt.com first, then runs a command"
check "$(jget "$T/r7.json" '(d["native"]["credential"]["withdrawn"]["ok"], d["native"]["credential"]["withdrawn"]["host"], d["native"]["credential"]["at_first_tool"])')/$([ -e "$RR/arms/a/$BH/.codex/auth.json" ] && echo there || echo gone)" \
  "(True, 'chatgpt.com', [])/gone" "  its auth.json withdrawn at that request, before the reply; nothing of it on disk at the first command"
check "$(jget "$T/r7.json" '([x == d["native"]["events"] for x in d["native"]["files"]].count(True), len(d["native"]["files"]))')" "(1, 4)" \
  "  the files the turn wrote outside the arm's dir (its record, events, log, reply) named for council's scan"
check "$(python3 -c 'import json,sys; print(["withdraw" in e for e in map(json.loads, open(sys.argv[1]))].count(True))' "$RR/arms/a/proxy.jsonl")" "1" \
  "  the withdrawal a line of the proxy's log, beside the box"
mkhome "$RR/arms/a/box"
STUB_CODEX_CMD=1 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --json > "$T/r8.json" 2>"$T/err"
check "$(jget "$T/r8.json" '(d["native"]["credential"]["withdrawn"], d["native"]["credential"]["at_first_tool"])')" "(None, ['auth.json'])" \
  "  a codex that ran a command with no request to its vendor first: never withdrawn, auth.json on disk at it (council fails that arm)"
STUB_CODEX_THREAD=th-rs-hold STUB_CODEX_HOLD=1 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 2 --json > "$T/rh.json" 2>"$T/err"
check "$?" 1 "a turn past --timeout: stopped, exit 1"
check "$(jget "$T/rh.json" '(d["state"], d["native"]["end_reason"])')/$(kill -0 "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("pid"))' "$(jget "$T/rh.json" 'd["native"]["run"]')")" 2>/dev/null && echo alive || echo gone)" \
  "('canceled', 'timeout after 2 s')/gone" "  canceled, saying so, its codex gone"
check "$(cxa '
import threading
path = sys.argv[3]; m._save(path, {}); errs = []
def go(i):
    for j in range(300):
        try:
            m._update(path, **{"k%d" % i: j})
        except Exception as e:
            errs.append(repr(e)); return
ts = [threading.Thread(target=go, args=(i,)) for i in range(4)]
[t.start() for t in ts]; [t.join() for t in ts]
print(len(errs), sorted(m._load(path).items()) == [("k%d" % i, 299) for i in range(4)])' "$RS/race.json")" "0 True" \
  "  the deadline thread and the loop write one record: no shared temp file, no update lost (the landing review)"
: > "$STUB_CODEX_CALLS"
for c in "--mode research --cwd $CP --prompt x" \
         "--mode research --repo $T/scratch --prompt x" \
         "--mode research --repo $T/scratch --cwd $HC --prompt x" \
         "--mode research --repo $T/scratch --cwd $T/scratch-wt --prompt x" \
         "--mode research --repo $T/scratch --cwd $RS/dot.ted --prompt x" \
         "--mode research --repo $T/projects/site --cwd $CP --prompt x" \
         "--mode research --repo $T/live --cwd $CP --prompt x" \
         "--mode research --repo $T/scratch --cwd $CP --prompt x --runner orca" \
         "--mode research --repo $T/scratch --cwd $CP --prompt x --timeout 0" \
         "--mode other --repo $T/scratch --cwd $CP --prompt x"; do
  H run --harness codex $c > /dev/null 2>"$T/err"; check "$?" 2 "refused: $(echo "$c" | sed "s|$RS|RS|g; s|$T|T|g; s|$HOME|~|g")"
done
n0=$(nrec); mkdir -p "$RR/arms/b/box/copy"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$RR/arms/b/box/copy" --prompt x > /dev/null 2>"$T/err"
check "$?/$(nrec)" "2/$n0" "refused: a box with no scratch CODEX_HOME (codex never starts from the login's own)"; has "$T/err" "no scratch CODEX_HOME" "  saying why"
# a folder under ~, in the home repo or in another repo is no council arm's box: the one rule over --cwd since S3 (the
# core's fence.box_why; the ~, home-repo, other-repo and dot rules it replaced read what the seatbelt holds now)
mkdir -p "$RS/h/copy"; git init -q -b main "$RS/homerepo"; printf -- '# Test repository\n' > "$RS/homerepo/AGENTS.md"; mkdir -p "$RS/homerepo/sub"
git init -q -b main "$RS/other"; mkdir -p "$RS/other/sub"
for c in "$RS/h/copy" "$RS/homerepo/sub" "$RS/other/sub"; do
  H run --harness codex --mode research --repo "$T/scratch" --cwd "$c" --prompt x > /dev/null 2>"$T/err"
  check "$?" 2 "refused: $(echo "$c" | sed "s|$RS|RS|g") is no council arm's box"; has "$T/err" "no council arm's copy" "  by the box rule"
done
git init -q -b main "$RS/conf-co"
printf '{"repos": {"scratch": {}, "conf-co": {}}, "scopes": {"open": {"file": "o.code-workspace", "repos": ["scratch"]}, "w": {"file": "w.code-workspace", "repos": ["conf-co"], "confidential": true}}}\n' > "$RS/conf-cwd.json"
CLAUDE_REPOS_JSON="$RS/conf-cwd.json" H run --harness codex --mode research --repo "$T/scratch" --cwd "$RS/conf-co" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "refused: a confidential checkout named as --cwd, whatever --repo says"; has "$T/err" "confidential" "  by the confidential rule, on the copy too"
H run --mode research --repo "$T/scratch" --cwd "$CP" --prompt x > /dev/null 2>&1; check "$?" 2 "refused: research mode with claude-code (Codex's only)"
H run --harness codex --mode research --repo "$T/scratch" --cwd /tmp --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "refused: a shared scratch root as --cwd (no council arm's box)"
printf '{"repos": {"scratch": {}}, "scopes": {"w": {"file": "w.code-workspace", "repos": ["scratch"], "confidential": true}}}\n' > "$RS/conf.json"
CLAUDE_REPOS_JSON="$RS/conf.json" H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "refused: a confidential scope's repo, whoever calls"
printf '{"repos": {' > "$RS/torn.json"
CLAUDE_REPOS_JSON="$RS/torn.json" H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x > /dev/null 2>&1
check "$?" 2 "refused: any repo while the registry cannot be read"
check "$(nrec)" "$n0" "  codex never ran for any of them"
: > "$STUB_CODEX_CALLS"
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "unattended, unbounded: refused"
has "$T/err" "bounded" "  saying it must be bounded"
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 3600 --council c1:arms > /dev/null 2>&1
check "$?" 2 "  a timeout past 1800 s: refused"
AUTOFINISH_CALLER_UNATTENDED=1 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c1 > /dev/null 2>"$T/err"
check "$?" 2 "  a --council that is not RUN:VERB: refused (a peer's unattended caller too)"
# every other Codex mode: an unattended caller may start one since vendor-fence (main's cases, below, hold the cap)
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c1:arms > /dev/null 2>&1
check "$?" 0 "unattended with --timeout, --council RUN:VERB and a free slot: runs"
has "$STUB_DISPATCH_CALLS" "--cap" "  this Mac's cap asked before codex starts"
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c1:arms > /dev/null 2>"$T/err"
check "$?" 2 "  the same council verb's second Codex run: refused"
has "$T/err" "one per council verb" "  saying why"
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c1:examine > /dev/null 2>&1
check "$?" 0 "  its examine: runs"
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c1:examine-2 > /dev/null 2>&1
check "$?" 0 "  one redo of its examine (council-hardstop's examine --arms): runs"
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c1:arms-2 > /dev/null 2>&1
check "$?" 0 "  one redo of its arms (council redo): runs"
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c1:examine-3 > /dev/null 2>"$T/err"
check "$?" 2 "  a third of one phase, under a fresh verb name: refused"
has "$T/err" "the first try and one redo" "  saying why"
n0=$(nrec)
STUB_DISPATCH_CAP=0 CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c4:arms > /dev/null 2>"$T/err"
check "$?" 2 "unattended with this Mac's cap full: refused before codex starts"
has "$T/err" "the next step waits for a run to end" "  in the cap's own waiting words"
check "$(nrec)" "$n0" "  codex never ran"
cxa '
import json, os, time
d = os.environ["HARNESS_RUNS_DIR"]
for i in range(m.UNATTENDED_PER_DAY):
    json.dump({"mode": "research", "unattended": True, "started": time.time() - 60, "ended": time.time(), "council": "day%d:arms" % i},
              open(os.path.join(d, "codex-20000101-000000-dd%04d-day.json" % i), "w"))'
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council c5:arms > /dev/null 2>"$T/err"
check "$?" 2 "unattended, the day's cap of research runs reached: refused"
has "$T/err" "in the last 24 h" "  saying why"
has "$T/err" "the next step waits for a run to end" "  in the cap's waiting words (AGENTS.md: a new refusal a wait fixes)"
rm -f "$HARNESS_RUNS_DIR"/codex-20000101-000000-dd*-day.json
STUB_CODEX_THREAD=th-rs-cap STUB_CODEX_HOLD=1 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 8 --council c2:arms > /dev/null 2>&1 &
RSP=$!
n=""; for i in $(seq 1 40); do
  n=$(python3 - "$B/dispatch-rc" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("dispatch_rc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dispatch_rc", loader)); loader.exec_module(m)
print("%d %d %d" % (len(m.research_live()), m.counted([]), m.vendor_slots()))
PY
); [ "$n" = "1 1 0" ] && break; sleep 0.25; done
check "$n" "1 1 0" "dispatch-rc's cap counts a running research run: one slot, once (vendor_slots leaves it to research_live: round 1)"
H stop th-rs-cap > /dev/null 2>&1; wait "$RSP" 2>/dev/null
check "$(python3 - "$B/dispatch-rc" "$HARNESS_RUNS_DIR" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
loader = importlib.machinery.SourceFileLoader("dispatch_rc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dispatch_rc", loader)); loader.exec_module(m)
m.proc_start = lambda pid: ""   # `ps -o lstart=` printing nothing for a live pid (the docstring of running())
p = os.path.join(sys.argv[2], "codex-20000101-000000-ee0000-empty-ps.json")
json.dump({"mode": "research", "pid": os.getpid(), "proc_start": "Thu Jan  1 00:00:00 1970"}, open(p, "w"))
print(len([x for x in m.research_live() if x == p])); os.remove(p)
PY
)" "1" "  a live run whose ps prints nothing still holds its slot (running(), as a run's)"
check "$(DISPATCH_RC_VENDORS=0 python3 - "$B/dispatch-rc" "$HARNESS_RUNS_DIR" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
loader = importlib.machinery.SourceFileLoader("dispatch_rc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dispatch_rc", loader)); loader.exec_module(m)
p = os.path.join(sys.argv[2], "codex-20000101-000000-ee0001-off.json")
json.dump({"mode": "research", "pid": os.getpid()}, open(p, "w"))
print(len(m.research_live())); os.remove(p)
PY
)" "0" "  DISPATCH_RC_VENDORS=0 counts no research run either, as vendor_slots() (the landing review)"
check "$(REGATTA_UNATTENDED=1 DISPATCH_RC_VENDORS=0 python3 - "$B/dispatch-rc" "$HARNESS_RUNS_DIR" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
loader = importlib.machinery.SourceFileLoader("dispatch_rc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dispatch_rc", loader)); loader.exec_module(m)
p = os.path.join(sys.argv[2], "codex-20000101-000000-ee0002-off-unattended.json")
json.dump({"mode": "research", "pid": os.getpid()}, open(p, "w"))
print(len([x for x in m.research_live() if x == p])); os.remove(p)
PY
)" "1" "  but never for an unattended caller, which may inherit the switch: its run is the spend (the fix round)"
STUB_CODEX_THREAD=th-rs-orphan STUB_CODEX_HOLD=1 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 2 --name orphan > /dev/null 2>&1 &
# killed once codex runs: the gates and the probe come first (S1), so wait for its record's pid
RSP=$!; for i in $(seq 1 60); do ls "$HARNESS_RUNS_DIR"/codex-*-orphan.json > /dev/null 2>&1 && \
  [ -n "$(jget "$(ls -t "$HARNESS_RUNS_DIR"/codex-*-orphan.json | head -1)" 'd.get("pid") or ""')" ] && break; sleep 0.25; done
kill -9 "$RSP" 2>/dev/null; wait "$RSP" 2>/dev/null
OR=$(ls -t "$HARNESS_RUNS_DIR"/codex-*-orphan.json | head -1); OP=$(jget "$OR" 'd.get("pid")')
st=alive; for i in $(seq 1 60); do kill -0 "$OP" 2>/dev/null || { st=gone; break; }; sleep 0.25; done
check "$st/$(jget "$OR" 'd.get("end_reason")')" "gone/timeout after 2 s" "the deadline holds with its waiter killed: the wrapper ends codex itself"

# council-hardstop: a stop of the waiter (council's TERM) ends its codex at once, as the arm's user where it has one
STUB_CODEX_THREAD=th-rs-stop STUB_CODEX_HOLD=1 python3 "$B/harness" run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 300 --name stopped --json > "$T/rstop.json" 2>"$T/rstop.err" &
RSP=$!; for i in $(seq 1 60); do ls "$HARNESS_RUNS_DIR"/codex-*-stopped.json > /dev/null 2>&1 && \
  [ -n "$(jget "$(ls -t "$HARNESS_RUNS_DIR"/codex-*-stopped.json | head -1)" 'd.get("pid") or ""')" ] && break; sleep 0.25; done
kill -TERM "$RSP"; wait "$RSP"; rc=$?
SR=$(ls -t "$HARNESS_RUNS_DIR"/codex-*-stopped.json | head -1); SP=$(jget "$SR" 'd.get("pid")')
st=alive; for i in $(seq 1 20); do kill -0 "$SP" 2>/dev/null || { st=gone; break; }; sleep 0.25; done
check "$rc/$st" "1/gone" "a research run stopped by TERM: exit 1, its codex gone within seconds, never at the 300 s deadline"
has "$T/rstop.err" "stopped by signal 15" "  saying it was stopped"
cat > "$T/stopturn.py" <<'PY'
import json, os, sys
sys.path.insert(0, sys.argv[1])
from harness_adapters import codex as c
p = os.path.join(sys.argv[2], "stopturn.json")
def fresh():
    json.dump({"pid": 999999, "proc_start": "Mon Jan  1 00:00:00 2026", "arm_user": "codex"}, open(p, "w"))
sent = []
def live(pid, sig, user):   # a live group whose codex ends on the TERM: the wrapper says `ended`
    sent.append(int(sig))
    c._update(p, ended=1.0)
def gone(pid, sig, user):
    sent.append(int(sig))
    raise ProcessLookupError
c._pstart = lambda pid: None   # ps cannot read: no answer, the turn taken as running
c.KILL_GRACE = 0.5   # the ESRCH road waits this long for an `ended` no stand-in writes
fresh(); c._killpg = live; a = c._stop_turn(p, "stopped"); n1 = len(sent)
fresh(); c._killpg = gone; b = c._stop_turn(p, "stopped"); left = json.load(open(p)).get("ending"); n2 = len(sent)
c._pstart = lambda pid: "Tue Jan  2 00:00:00 2026"
fresh(); d = c._stop_turn(p, "stopped")
print(a, sent[:n1], b, sent[n1:n2], left, d, sent[n2:])
PY
check "$(python3 "$T/stopturn.py" "$B" "$T")" "True [15] False [15] None False []" \
  "a stop whose ps cannot read the start time still ends a live codex; a gone one's answer stands, its ending cleared; another process is never signalled (the fix round's review)"
# council-hardstop-fix2: a codex that exited before the stop keeps its answer, whichever way its exit reads
cat > "$T/stopturn2.py" <<'PY'
import json, os, signal, subprocess, sys, threading, time
sys.path.insert(0, sys.argv[1])
from harness_adapters import codex as c
c.KILL_GRACE = 3
p = os.path.join(sys.argv[2], "stopturn2.json")
sent = []
real = c._killpg
def counted(pid, sig, user=None):
    sent.append(int(sig))
    return real(pid, sig, user)
c._killpg = counted
# (a) an exited, unreaped leader of its own group, its parent not this process: `ps` reads Z, and on macOS killpg
# from here fails EPERM; the stop sends nothing and reads the turn as ended by itself
par = subprocess.Popen([sys.executable, "-c", "import subprocess, time\n"
                        "ch = subprocess.Popen(['true'], start_new_session=True)\n"
                        "print(ch.pid, flush=True)\ntime.sleep(30)"], stdout=subprocess.PIPE, text=True)
zpid = int(par.stdout.readline())
for _ in range(40):
    if (c._pstat(zpid) or "").startswith("Z"):
        break
    time.sleep(0.1)
zstat = (c._pstat(zpid) or "")[:1]
json.dump({"pid": zpid, "proc_start": c._pstart(zpid), "arm_user": None}, open(p, "w"))
def wrapper_end(delay):   # the wrapper reaps codex and writes its end as codex.py's own end write does
    time.sleep(delay)
    with c._RECORD_LOCK:
        cur = c._load(p) or {}
        c._update(p, ended=time.time(), exit=0, ending=cur.get("ending"), end_reason=cur.get("ending") or "exit 0")
th = threading.Thread(target=wrapper_end, args=(0.6,)); th.start()
t0 = time.time(); a = c._stop_turn(p, "stopped by signal 15: harness was stopped"); th.join(); r = json.load(open(p))
par.kill(); par.wait()
print(zstat, a, sent, r.get("ending"), c._end_state(r), time.time() - t0 < 3)
# (b) the group gone before the TERM (ESRCH), the wrapper's `ended` landing after it: waited for, the stop's own
# ending taken back from the end write too, the turn completed
json.dump({"pid": 999999, "proc_start": "Mon Jan  1 00:00:00 2026", "arm_user": None}, open(p, "w"))
c._pstart = lambda pid: None
c._pstat = lambda pid: None
def gone(pid, sig, user=None):
    sent.append(int(sig))
    raise ProcessLookupError
c._killpg = gone
th = threading.Thread(target=wrapper_end, args=(0.6,)); th.start()
b = c._stop_turn(p, "stopped by signal 15: harness was stopped"); th.join(); r = json.load(open(p))
print(b, sent, bool(r.get("ended")), r.get("ending"), r.get("end_reason"), c._end_state(r))
# (c) another's ending (the deadline's) stays: only the stop's own is taken back
json.dump({"pid": 999999, "proc_start": "Mon Jan  1 00:00:00 2026", "ending": "timed out after 9s"}, open(p, "w"))
c.KILL_GRACE = 0.3
print(c._ended_by_itself(p, "stopped by signal 15: harness was stopped"), json.load(open(p)).get("ending"))
# (d) the TERM delivered to a group whose codex had already answered (its wrapper in teardown): exit 0, a completed
# turn, its reply written, so the turn ended by itself; (e) a codex the TERM ended (exit 143) was the stop's
reply = os.path.join(sys.argv[2], "stopturn2.reply.md"); open(reply, "w").write("the paper")
for code in (0, 143):
    json.dump({"pid": 999999, "proc_start": "Mon Jan  1 00:00:00 2026", "arm_user": None, "reply": reply,
               "turns": 1 if code == 0 else 0}, open(p, "w"))
    def landed(pid, sig, user=None, code=code):
        sent.append(int(sig))
        with c._RECORD_LOCK:
            cur = c._load(p) or {}
            c._update(p, ended=time.time(), exit=code, ending=cur.get("ending"), end_reason=cur.get("ending") or "exit %d" % code)
    c._killpg = landed
    r0 = c._stop_turn(p, "stopped by signal 15: harness was stopped"); r = json.load(open(p))
    print(r0, r.get("ending"), r.get("end_reason"), c._end_state(r))
# (f) the leader exits after its answer between the stat and the TERM: the TERM meets EPERM (a member as the arm's user
# left), the KILL ESRCH, the wrapper's end landing after it: an answered turn ended by itself; (g) one that never
# answered (exit 143) was the stop's (the landing review)
for code in (0, 143):
    json.dump({"pid": 999999, "proc_start": "Mon Jan  1 00:00:00 2026", "arm_user": None, "reply": reply,
               "turns": 1 if code == 0 else 0}, open(p, "w"))
    def eperm_gone(pid, sig, user=None, code=code):
        sent.append(int(sig))
        if sig == signal.SIGTERM:
            raise PermissionError
        threading.Thread(target=lambda: (time.sleep(0.4), c._RECORD_LOCK.acquire(), c._update(
            p, ended=time.time(), exit=code, ending=(c._load(p) or {}).get("ending"),
            end_reason=(c._load(p) or {}).get("ending") or "exit %d" % code), c._RECORD_LOCK.release())).start()
        raise ProcessLookupError
    c._killpg = eperm_gone
    r0 = c._stop_turn(p, "stopped by signal 15: harness was stopped"); r = json.load(open(p))
    print(r0, r.get("ending"), r.get("end_reason"), c._end_state(r))
PY
check "$(python3 "$T/stopturn2.py" "$B" "$T")" "Z False [] None completed True
False [15] True None exit 0 completed
False timed out after 9s
False None exit 0 completed
True stopped by signal 15: harness was stopped stopped by signal 15: harness was stopped canceled
False None exit 0 completed
True stopped by signal 15: harness was stopped stopped by signal 15: harness was stopped canceled" \
  "a stop meets a codex that ended by itself: an unreaped leader (ps Z) is never signalled, and the ESRCH road waits for the wrapper's end; the answer stands, only the stop's own ending taken back (council-hardstop-fix2)"

echo "research mode: the council's S3 one-liners (the third landing review)"
# finding 12: a --timeout that is no finite number passes no bound
for v in nan inf -inf; do
  H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout "$v" > /dev/null 2>"$T/err"
  check "$?" 2 "refused: --timeout $v"; has "$T/err" "finite" "  saying it must be finite"
done
# finding 11: the caller's deadline is the turn's, so the start's waits come out of the caller's bound
DL=$(python3 -c 'import time; print("%.3f" % (time.time() + 40))')
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --deadline "$DL" --json > "$T/rd.json" 2>"$T/err"
check "$?/$(jget "$(jget "$T/rd.json" 'd["native"]["run"]')" '"%.3f" % d["deadline"]')" "0/$DL" "--deadline: the turn's deadline is the caller's, not --timeout from harness's start"
for v in "$(python3 -c 'import time; print(time.time() - 5)')" "$(python3 -c 'import time; print(time.time() + 600)')" nan; do
  H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --deadline "$v" > /dev/null 2>"$T/err"
  check "$?" 2 "  refused: a deadline passed, past --timeout, or no number"
done
H run --harness codex --cwd "$CW" --prompt x --deadline "$DL" > /dev/null 2>&1; check "$?" 2 "  --deadline outside research mode: refused"
H run --harness codex --cwd "$CW" --prompt x --review main > /dev/null 2>&1; check "$?" 2 "  --review outside research mode: refused, never dropped (round 6)"
H run --harness codex --cwd "$CW" --prompt x --council r:run > /dev/null 2>&1; check "$?" 2 "  --council too"
# finding 8: the counts read the records by mtime, before dispatch's start lock: an old run's record never blocks
cxa '
import json, os, time
p = os.path.join(os.environ["HARNESS_RUNS_DIR"], "codex-20000101-000000-ff0000-old.json")
json.dump({"mode": "research", "council": "old1:arms", "started": time.time() - 8 * 86400}, open(p, "w"))
os.utime(p, (time.time() - 8 * 86400,) * 2)'
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --council old1:arms > /dev/null 2>"$T/err"
check "$?" 0 "a record older than the counts' horizon (8 days by mtime) is never read: its council verb runs"
check "$(cxa 'print(len(m._recent(m.COUNCIL_HORIZON)) == len([1 for p, r in m._records() if r.get("mode") == "research"]) - 1, m.research_counts({"council": "old1:arms"}, False) is not None)')" "True True" \
  "  _recent leaves it out, and the fresh run of that verb now counts"
rm -f "$HARNESS_RUNS_DIR"/codex-20000101-000000-ff0000-old.json
# finding 14: the deadline's mark is written only while the record has no end, under the record's lock
check "$(cxa '
import os
class P:
    def poll(self): return None
d = sys.argv[3]; os.makedirs(d, exist_ok=True); path = os.path.join(d, "r14.json")
m._save(path, {"ended": 1.0, "exit": 0})
a = m._mark_ending(path, P(), "timeout after 5 s")
m._save(path, {})
b = m._mark_ending(path, P(), "timeout after 5 s")
print(a, m._load(path).get("ending"), b)' "$RS/r14")" "False timeout after 5 s True" \
  "_kill's mark: none once the wrapper wrote the end (a finished turn never reads canceled); written while codex runs"
# finding 6: a fixture is spelled under $HD (the suite's $T/home), never a bare HOME — a block run outside the suite has the real one
check "$(grep -c '"\$HOME"\{0,1\}/' "$0")" 0 "finding 6: no fixture path in this suite starts at a bare HOME"

echo "research mode: the council's second landing review (2026-10-28)"
# finding 5: a copy the council made, never some folder or a clone
mkdir -p "$RS/bare/x/box/copy"; echo x > "$RS/bare/x/box/copy/AGENTS.md"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$RS/bare/x/box/copy" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "refused: a copy in no council run dir (no .council-run two or three folders above its box)"; has "$T/err" "no run dir holding .council-run" "  saying why"
mkdir -p "$RR/arms/c/copy"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$RR/arms/c/copy" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "refused: a copy under the run dir but in no box"; has "$T/err" "no council arm's copy" "  saying why"
mkdir -p "$RS/open/arms/a/box/copy"; : > "$RS/open/.council-run"; chmod 755 "$RS/open"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$RS/open/arms/a/box/copy" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "refused: a marked run dir others can read"; has "$T/err" "not this account's alone" "  saying why"
mkdir -p "$RR/review/box"; git clone -q "$T/scratch" "$RR/review/box/clone" 2>/dev/null
H run --harness codex --mode research --repo "$T/scratch" --cwd "$RR/review/box/clone" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "refused: a folder in the review's box that is neither its copy nor its repo"; has "$T/err" "no council arm's copy" "  saying why"
git init -q -b base "$RR/review/box/repo"; mkhome "$RR/review/box"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$RR/review/box/repo" --prompt x > /dev/null 2>&1
check "$?" 0 "  the review's own scratch repo runs"
# S3: the rules box_why replaced are gone — a remote in the review's repo (F4 denies every object outside the box, and
# no login to fetch with is in it) and a dot in the run dir's path (the old Codex profile's keys; the seatbelt quotes it)
git -C "$RR/review/box/repo" remote add origin "$T/scratch"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$RR/review/box/repo" --prompt x > /dev/null 2>&1
check "$?" 0 "  with a remote too: runs (S3: no .git rule; the seatbelt holds the box)"
DR="$RS/dot.run"; mkdir -p "$DR/arms/a/box/copy"; chmod 700 "$DR"; : > "$DR/.council-run"; mkhome "$DR/arms/a/box"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$DR/arms/a/box/copy" --prompt x > /dev/null 2>&1
check "$?" 0 "  a run dir with a dot in its path: runs (S3: no dot rule)"
# finding 4: the guarded-source rule, on --repo and on the prompt file
echo scratch > "$(cfg_own regatta/guarded)"; n0=$(nrec)
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "refused: a guarded --repo without the owner's quote (bin/gate's vet)"; has "$T/err" "--approved" "  naming --approved"
check "$(nrec)" "$n0" "  codex never ran"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --approved "Sam, 2026-10-28: yes" > /dev/null 2>&1
check "$?" 0 "  with --approved: runs"
STUB_RESEARCH_FOREIGN=1 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --approved "Sam, 2026-10-28: yes" > /dev/null 2>"$T/err"
check "$?" 2 "  on a login the guarded repo's tenant does not own: refused, quote or not (the vendor fence; the fourth landing review, finding 2)"
has "$T/err" "goes only to a login its tenant owns" "  in the vendor fence's words"
DISPATCH_DEPTH=5 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --approved "Sam, 2026-10-28: yes" > /dev/null 2>"$T/err"
check "$?" 2 "  a caller at DISPATCH_MAX_DEPTH: refused, as every other Codex start (finding 2)"; has "$T/err" "depth 5" "  saying why"
CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council g1:arms \
  --approved "Sam, 2026-10-28: yes" > /dev/null 2>"$T/err"
check "$?" 2 "  --approved from an unattended caller: refused (the quote is the owner's yes)"; has "$T/err" "unattended" "  saying why"
git init -q -b main "$RS/gnotes"; printf 'a guarded note\n' > "$RS/gnotes/brief.md"; echo gnotes > "$(cfg_own regatta/guarded)"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt-file "$RS/gnotes/brief.md" > /dev/null 2>"$T/err"
check "$?" 2 "refused: a prompt file from a guarded repo, whatever --repo says"
rm -f "$(cfg_own regatta/guarded)"
H run --harness codex --cwd "$CW" --prompt x --approved q > /dev/null 2>&1; check "$?" 2 "--approved outside research mode: refused"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 90000 > /dev/null 2>&1
check "$?" 2 "refused: a --timeout past a day (dispatch-rc reads only the last day's records)"
# finding 9: the bounds' variables move them only beside a stand-in codex
mkdir -p "$RS/pathbin"; ln -s "$HARNESS_CODEX" "$RS/pathbin/codex"
PATH="$RS/pathbin:$PATH" CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x \
  --timeout 60 --council m1:arms > /dev/null 2>"$T/err"
check "$?" 2 "unattended, HARNESS_RUNS_DIR and HARNESS_DISPATCH set and HARNESS_CODEX the codex on PATH: refused"
has "$T/err" "would move them" "  saying why"
# finding 2 (S3): no config parser; Codex's administrator layers refuse the turn — any /etc/codex/*.toml, a managed
# preferences plist or the com.openai.codex domain holding config_toml_base64 or requirements_toml_base64. A login's own
# config.toml is not codex's here (the box's scratch home is), and the copy's own .codex/ is stripped by council (S2)
mkdir -p "$HD/.codex"; printf '[mcp_servers.files]\ncommand = "x"\n' > "$HD/.codex/config.toml"
H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x > /dev/null 2>&1
check "$?" 0 "the login's own config.toml with an MCP server: not codex's here (the scratch home is), runs"
rm_own "$HD/.codex"
mkdir -p "$RS/etc" "$RS/mdm"
printf '#!/bin/sh\n[ "$3" = "%s" ] && exit 0; exit 1\n' requirements_toml_base64 > "$RS/defaults-yes"; chmod +x "$RS/defaults-yes"
printf '#!/bin/sh\nexit 1\n' > "$RS/defaults-no"; chmod +x "$RS/defaults-no"
mw() { cxa '
m.CODEX_ETC, m.CODEX_DEFAULTS = sys.argv[3], (sys.argv[4], "read", "com.openai.codex")
m.CODEX_MDM_PLISTS = (sys.argv[5],)
print(m.managed_why())' "$RS/etc" "$1" "$RS/mdm/com.openai.codex.plist"; }
check "$(mw "$RS/defaults-no")" "None" "managed_why: no administrator layer, None"
: > "$RS/etc/requirements.toml"
mw "$RS/defaults-no" > "$T/mw"; has "$T/mw" "Codex's administrator config $RS/etc/requirements.toml is here" "  an /etc/codex/*.toml: refused, named"
rm -f "$RS/etc/requirements.toml"
python3 -c 'import plistlib,sys; plistlib.dump({"config_toml_base64": "eA==", "other": 1}, open(sys.argv[1], "wb"))' "$RS/mdm/com.openai.codex.plist"
mw "$RS/defaults-no" > "$T/mw"; has "$T/mw" "set config_toml_base64" "  a managed plist setting config_toml_base64: refused"
hasnt "$T/mw" "eA==" "  its value never read out"
python3 -c 'import plistlib,sys; plistlib.dump({"other": 1}, open(sys.argv[1], "wb"))' "$RS/mdm/com.openai.codex.plist"
check "$(mw "$RS/defaults-no")" "None" "  the Codex app's own keys in the domain: no refusal (only the two keys count)"
printf 'torn' > "$RS/mdm/com.openai.codex.plist"
mw "$RS/defaults-no" > "$T/mw"; has "$T/mw" "do not read" "  a managed plist that does not read: refused"
rm -f "$RS/mdm/com.openai.codex.plist"
mw "$RS/defaults-yes" > "$T/mw"; has "$T/mw" "the com.openai.codex domain sets requirements_toml_base64" "  cfprefsd answering requirements_toml_base64: refused"
echo "a research turn's leftovers die with it (round 3: its own process group)"
if [ "$(uname)" = Darwin ]; then
  rm -f "$CP/kid.pid"
  STUB_CODEX_KID=1 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x > /dev/null 2>&1; rc=$?
  sleep 0.5; KP=$(cat "$CP/kid.pid" 2>/dev/null)
  check "$rc/$([ -n "$KP" ] && { kill -0 "$KP" 2>/dev/null && echo alive || echo gone; } || echo no-kid)" "0/gone" \
    "  a process the stub codex left running in its copy is gone once the turn ends"
  rm -f "$CP/kid.pid"; t0=$(date +%s)
  STUB_CODEX_KID=pipe H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 120 > /dev/null 2>&1; rc=$?
  t1=$(date +%s); sleep 0.5; KP=$(cat "$CP/kid.pid" 2>/dev/null)
  check "$rc/$([ $((t1 - t0)) -lt 30 ] && echo prompt || echo "waited $((t1 - t0)) s")/$([ -n "$KP" ] && { kill -0 "$KP" 2>/dev/null && echo alive || echo gone; } || echo no-kid)" "0/prompt/gone" \
    "  one that holds codex's stdout: the turn still ends when codex does, the process gone (round 5b)"
fi
# finding 6: the queue's reservations count, under dispatch's start lock
qb() { python3 - "$B/dispatch-queue" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
print(SourceFileLoader("dq", sys.argv[1]).load_module().busy("launchctl"))
PY
}
CAP=$(( $(qb) + 1 )); CL="$HD/Library/Caches/run-seed/queue/claims"; mkdir -p "$CL"
printf '{"qid": "q-test", "at": %d, "pid": %d}\n' "$(date +%s)" "$$" > "$CL/q-test.t1.json"
STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x \
  --timeout 60 --council q1:arms > /dev/null 2>"$T/err"
check "$?" 2 "unattended, the last slot held by a queue claim: refused (its reservation counts)"
has "$T/err" "the next step waits for a run to end" "  in the cap's own waiting words"
hasnt "$T/err" "(waited " "  a plain harness call (no --wait-slot) refuses at once without waiting"
HARNESS_SLOT_POLL=0.05 STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" \
  --prompt x --timeout 60 --wait-slot 0.25 --council q1w-exp:arms > /dev/null 2>"$T/err"
check "$?" 2 "  --wait-slot bound expires while the slot stays held: refused"
has "$T/err" "the next step waits for a run to end" "    in the cap's own waiting words"
has "$T/err" "(waited " "    naming how long it waited"
# the same wait asked through HARNESS_SLOT_WAIT; set but empty reads as unset; a bad value names the variable, exit 2
HARNESS_SLOT_WAIT=0.25 HARNESS_SLOT_POLL=0.05 STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" \
  --prompt x --timeout 60 --council q1e-exp:arms > /dev/null 2>"$T/err"
check "$?" 2 "  HARNESS_SLOT_WAIT asks the wait too: its bound expires, refused"
has "$T/err" "(waited " "    naming how long it waited"
HARNESS_SLOT_WAIT= STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" \
  --prompt x --timeout 60 --council q1e-empty:arms > /dev/null 2>"$T/err"
check "$?" 2 "  HARNESS_SLOT_WAIT set but empty: no wait, refused at once"
hasnt "$T/err" "(waited " "    without waiting"
HARNESS_SLOT_WAIT=-5 STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" \
  --prompt x --timeout 60 --council q1e-neg:arms > /dev/null 2>"$T/err"
check "$?" 2 "  HARNESS_SLOT_WAIT=-5: refused"
has "$T/err" "HARNESS_SLOT_WAIT must be a finite, non-negative number" "    naming the variable, not a flag"
# A loaded runner takes seconds to start each process (two waiters timed out [2/2], 2026-12-25), so no case below
# that needs a slot taken races a short bound: the slot is freed once a waiter is seen polling, its bound wide.
rm -f "$T/cap.seen"
( STUB_CAP_SEEN="$T/cap.seen" HARNESS_SLOT_POLL=0.05 STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch H_LIMIT=240 H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" \
    --prompt x --timeout 300 --wait-slot 120 --council q1w-free:arms --json > "$T/q1w-free.json" 2>"$T/err"
  echo "$?" > "$T/q1w-free.rc" ) &
W_FREE=$!
( while kill -0 "$W_FREE" 2>/dev/null && { [ ! -f "$T/cap.seen" ] || [ "$(wc -l < "$T/cap.seen")" -lt 3 ]; }; do sleep 0.02; done
  rm -f "$CL/q-test.t1.json" ) &
FREE_PID=$!
wait "$W_FREE" "$FREE_PID" 2>/dev/null
check "$(cat "$T/q1w-free.rc")/$(jget "$T/q1w-free.json" '(d["state"], d["native"].get("waited", 0) >= 0.1)')" "0/('completed', True)" \
  "  --wait-slot: a slot frees during the wait, the arm runs and records waited"
# two waiters and one free slot: one takes the slot and runs, the other keeps waiting (never both past the cap).
# In order, each step seen before the next: both waiting; the slot freed; one waiter's codex on its record; the other
# polling twice more; then its bound ended by moving its wall clock past it (clock.py), and only then the winner's turn
CP2="$RR/arms/b/box/copy"; mkdir -p "$CP2"; cp "$CP/AGENTS.md" "$CP2/AGENTS.md"; mkhome "$RR/arms/b/box"
printf '{"qid": "q-test", "at": %d, "pid": %d}\n' "$(date +%s)" "$$" > "$CL/q-test.t1.json"
cat > "$T/clock.py" <<'PY'
# clock.py FLAG HARNESS ARGS: harness, its time.time() 1000 s ahead once FLAG exists, so a slot wait's bound has passed.
# Research mode re-runs itself with a clean environment (fence.reexec_clean): that execve comes back through here
import os, runpy, sys, time
me, flag = os.path.abspath(sys.argv[0]), sys.argv[1]
real, execve = time.time, os.execve
time.time = lambda: real() + (1000 if os.path.exists(flag) else 0)
os.execve = lambda path, argv, env: execve(path, argv[:1] + [me, flag] + argv[1:], env)
sys.argv = sys.argv[2:]
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
PY
two() {   # two N COPY: waiter N in the background; its real bound (120 s) is only for a run that goes wrong
  STUB_CAP_SEEN="$T/cap$1.seen" STUB_CODEX_UNTIL="${2%/copy}/release" HARNESS_SLOT_POLL=0.15 \
    STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch python3 "$T/bounded.py" 240 "$T/clock.py" "$T/jump$1" "$B/harness" run --harness codex \
    --mode research --repo "$T/scratch" --cwd "$2" --prompt x --timeout 300 --wait-slot 120 --council "q1w-two$1:arms" \
    --json > "$T/two$1.json" 2>"$T/two$1.err"
  echo "$?" > "$T/two$1.rc"
}
polled() { cat "$T/cap$1.seen" 2>/dev/null | wc -l | tr -d ' '; }   # polled N: waiter N's `dispatch --cap` calls so far
ran() {   # the waiters whose codex is on a run record, one number a line
  python3 - "$HARNESS_RUNS_DIR" <<'PY'
import glob, json, sys
for p in glob.glob(sys.argv[1] + "/codex-*.json"):
    try:
        r = json.load(open(p))
    except (OSError, ValueError):
        continue
    for n in "12":
        if r.get("council") == "q1w-two%s:arms" % n and r.get("pid"):
            print(n)
PY
}
rm -f "$T/cap1.seen" "$T/cap2.seen" "$T/jump1" "$T/jump2"
two 1 "$CP" & W1=$!
two 2 "$CP2" & W2=$!
# 3 polls: harness's early count, then at least two of the wait's own
while kill -0 "$W1" 2>/dev/null && kill -0 "$W2" 2>/dev/null && { [ "$(polled 1)" -lt 3 ] || [ "$(polled 2)" -lt 3 ]; }; do sleep 0.05; done
rm -f "$CL/q-test.t1.json"
while { kill -0 "$W1" 2>/dev/null || kill -0 "$W2" 2>/dev/null; } && [ -z "$(ran)" ]; do sleep 0.1; done
if [ "$(ran | head -1)" = 2 ]; then LOSER=1; WL=$W1; else LOSER=2; WL=$W2; fi
n=$(polled $LOSER); kept=no
while kill -0 "$WL" 2>/dev/null && ! ran | grep -qx $LOSER && [ "$(polled $LOSER)" -lt $((n + 2)) ]; do sleep 0.05; done
if kill -0 "$WL" 2>/dev/null && ! ran | grep -qx $LOSER; then kept=yes; : > "$T/jump$LOSER"; fi
while kill -0 "$WL" 2>/dev/null && ! ran | grep -qx $LOSER; do sleep 0.05; done
: > "${CP%/copy}/release"; : > "${CP2%/copy}/release"
wait "$W1" "$W2" 2>/dev/null
check "$(sort "$T/two1.rc" "$T/two2.rc" | tr '\n' '/')$kept" "0/2/yes" \
  "  two waiters and one free slot: one runs (0), the other keeps waiting until its bound expires (2)"
has "$T/two$LOSER.err" "this Mac's cap is" "    the waiter that did not get the slot is refused by the cap"
# 1000 s and more: the moved clock ended the wait, not 120 real seconds (a shim the harness lost passes slowly otherwise)
check "$(grep -cE '\(waited 1[0-9]{3}\.[0-9] s\)' "$T/two$LOSER.err")" 1 "    and reports its waited time, its bound ended by the moved clock"
rm -f "$CL/q-test.t1.json" "$T/cap.seen" "$T/cap1.seen" "$T/cap2.seen" "$T/q1w-free.rc" "$T/jump1" "$T/jump2" \
  "${CP%/copy}/release" "${CP2%/copy}/release"
LK="$HD/Library/Caches/run-seed/start.lock"; mkdir -p "$LK"
( sleep 3 & echo $! > "$LK/pid" )   # an orphan: launchd reaps it, so it reads as gone once it ends
t0=$(date +%s)
STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research --repo "$T/scratch" --cwd "$CP" --prompt x \
  --timeout 60 --council q2:arms > /dev/null 2>&1; rc=$?
check "$rc/$(( $(date +%s) - t0 >= 2 ))" "0/1" "  dispatch's start lock held by a live start: waited for, then the run"
check "$([ -d "$LK" ] && echo held || echo free)" "free" "  and given back once codex runs"
: > "$T/locklog"
STUB_LOCKDIR="$LK" STUB_LOCKLOG="$T/locklog" STUB_DISPATCH_CAP=$CAP CLAUDE_UNATTENDED=dispatch H run --harness codex --mode research \
  --repo "$T/scratch" --cwd "$CP" --prompt x --timeout 60 --council q3:arms > /dev/null 2>&1; rc=$?
check "$rc/$(cat "$T/locklog")/$([ -d "$LK" ] && echo held || echo free)" "0/free/free" \
  "  the lock is not held while codex's features are listed and the seatbelt probed: taken right before codex starts (the fourth landing review, finding 9)"
# finding 7: a turn that ends as its deadline fires is completed, never a timeout
for lie in "" 1; do
  check "$(cxa '
import json, os, subprocess as sp, threading, types, time
d = sys.argv[3]; lie = sys.argv[4]; os.makedirs(d, exist_ok=True)
path = os.path.join(d, "r7%s.json" % lie)
m._save(path, {"events": path + ".jsonl", "log": path + ".log", "deadline": time.time() + 60, "timeout": 60,
               "mode": "research", "reply": path + ".reply"})
fired = []
class T:
    def __init__(self, delay, fn):
        fired.append(fn)
    def start(self):
        pass
    def cancel(self):
        pass
real = sp.Popen
class P(real):
    lying = False
    def poll(self):
        if self.lying:
            self.lying = False
            return None
        return real.poll(self)
    def wait(self, *a, **k):
        code = real.wait(self, *a, **k)
        self.lying = bool(lie)   # with lie: the timer reads codex as running once, then it is gone
        fired[0]()               # the deadline lands as the turn ends
        return code
m.threading = types.SimpleNamespace(Timer=T, Event=threading.Event, RLock=threading.RLock, get_ident=threading.get_ident,
                                    Thread=threading.Thread)
m.subprocess = types.SimpleNamespace(**{k: getattr(sp, k) for k in dir(sp) if not k.startswith("__")})
m.subprocess.Popen = P
m._wrap(path, ["/bin/sh", "-c", "cat > /dev/null; echo done"], "p", d)
r = m._load(path)
print(m._end_state(r), r.get("end_reason"))' "$RS/k7" "$lie")" "completed exit 0" \
    "a turn that ends as its deadline fires: completed, not recorded a timeout$([ -n "$lie" ] && echo ' (the timer saw it running once, sent nothing)')"
done
# finding 11: dispatch-rc reads the last day's records only
check "$(python3 - "$B/dispatch-rc" "$HARNESS_RUNS_DIR" <<'PY'
import importlib.machinery, importlib.util, json, os, sys, time
loader = importlib.machinery.SourceFileLoader("dispatch_rc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dispatch_rc", loader)); loader.exec_module(m)
m.proc_start = lambda pid: ""
p = os.path.join(sys.argv[2], "codex-20000101-000000-ff0000-old.json")
json.dump({"mode": "research", "pid": os.getpid(), "proc_start": "x"}, open(p, "w"))
fresh = len([x for x in m.research_live() if x == p])
os.utime(p, (time.time() - 3 * 86400, time.time() - 3 * 86400))
old = len([x for x in m.research_live() if x == p])
os.remove(p)
print(fresh, old)
PY
)" "1 0" "dispatch-rc's research count skips a record older than a research turn lives (none is pruned)"
rm -rf "$RS"
fi   # the darwin part: research mode

if want portable; then   # the portable part, to the live fence
echo "the vendor fence: a confidential or guarded repo only on a login its tenant owns (vendor-fence, F1)"
mkrepo "$T/projects/conf" "# Test repository"
# an umbrella scope sorts first: a fence that took scope_of_repo's first match would read the repo open (AGENTS.md's trap)
printf '{"repos": {}, "scopes": {"all": {"repos": ["*"]}, "conf": {"confidential": true, "repos": ["%s"]}}}\n' "$T/projects/conf" > "$T/conf.json"
cat > "$T/account-v" <<'PY'
#!/usr/bin/env python3
# bin/account's pick for a vendor: the login named, and whether the repo is its own (`owns`)
import json, os, sys
open(os.environ["STUB_ACCOUNT_CALLS"], "a").write(" ".join(sys.argv[1:]) + "\n")
if os.environ.get("STUB_PICK_NONE"):
    print(json.dumps({"account": None, "skipped": [["codex-x", "week 100%"]]})); sys.exit(3)
print(json.dumps({"account": "codex-x", "provider": sys.argv[sys.argv.index("--provider") + 1], "env": {}, "skipped": [],
                  "owns": bool(os.environ.get("STUB_OWNS"))}))
PY
chmod +x "$T/account-v"
export CLAUDE_REPOS_JSON="$T/conf.json" HARNESS_ACCOUNT="$T/account-v" STUB_ACCOUNT_CALLS="$T/account-v.calls"
: > "$STUB_CODEX_CALLS"; : > "$STUB_ORCA_CALLS"; : > "$STUB_ACCOUNT_CALLS"
HC run --harness codex --cwd "$T/projects/conf-wt" --name cf1 --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "Codex in a confidential repo's worktree, the login no tenant's: refused"
has "$T/err" "$T/projects/conf is in confidential scope conf: its text goes only to a login its tenant owns, and the codex login account pick names, codex-x, is not one" \
    "  naming the scope, the rule and the login"
has "$STUB_ACCOUNT_CALLS" "pick --provider codex --repo $T/projects/conf --json --cached" "  the login is account pick's, for the vendor and the repo"
HC run --harness codex --runner orca --repo "$T/projects/conf" --name cf2 --prompt x > /dev/null 2>&1; check "$?" 2 "  codex through Orca (--runner orca): refused"
HC run --harness orca --agent codex --repo "$T/projects/conf" --name cf3 --prompt x > /dev/null 2>&1; check "$?" 2 "  an Orca codex worker: refused"
check "$(wc -c < "$STUB_CODEX_CALLS" | tr -d ' ')/$(grep -c 'worktree create' "$STUB_ORCA_CALLS")" "0/0" "  codex never ran, Orca made no worktree"
STUB_OWNS=1 STUB_CODEX_THREAD=th-own00008 HC run --harness codex --cwd "$T/projects/conf-wt" --name cf4 --prompt x > /dev/null 2>"$T/err"
check "$?" 0 "a Codex login its tenant owns: the run starts"
has "$STUB_CODEX_CALLS" "permissions.regatta-fence.network={enabled=false}" "  a confidential run keeps egress off even on its own login"
STUB_PICK_NONE=1 HC run --harness codex --cwd "$T/projects/conf-wt" --name cf5 --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "no Codex login may run it: refused"
has "$T/err" "no codex login may run it (codex-x: week 100%)" "  with pick's reason"
check "$(python3 - "$B/harness" "$T/projects/conf-wt" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("harness", sys.argv[1])
h = importlib.util.module_from_spec(importlib.util.spec_from_loader("harness", loader)); loader.exec_module(h)
out = []
for harness, req in (("claude-code", {}), ("orca", {}), ("orca", {"agent": "claude"})):
    try:
        h.guard(dict(req, cwd=sys.argv[2]), harness); out.append("ok")
    except h.Failed as e:
        out.append(str(e.code))
print(" ".join(out))
PY
)" "ok ok ok" "  a Claude run there, direct or an Orca Claude worker: its rule unchanged"
printf '{"repos": {"x": ' > "$T/torn.json"
CLAUDE_REPOS_JSON="$T/torn.json" HC run --harness codex --cwd "$CW" --name cf6 --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "a torn registry: every Codex start refused (fails closed)"
has "$T/err" "the scope registry does not read" "  saying so"
printf '{"repos": {}, "guarded": ["conf"]}\n' > "$T/guarded.json"
CLAUDE_REPOS_JSON="$T/guarded.json" HC run --harness codex --cwd "$T/projects/conf-wt" --name cf7 --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "a guarded repo: refused the same"
has "$T/err" "is guarded" "  named guarded"
unset CLAUDE_REPOS_JSON HARNESS_ACCOUNT STUB_ACCOUNT_CALLS

echo "the fence: the other homes, the volumes, the temp roots (Evolve's packet probe, PR 314's D1-A; stand-in roots, any OS)"
cat > "$T/fp.py" <<'PY'
# fp.py <adapters> <cwd> <scratch or -> <home> <homes,…> <roots,…> [spared…] ("real" keeps the module's): one `access path` a row
# FP_BAD names a folder that lists one name TOML cannot spell, which a Mac's disk refuses to hold
import os, re, sys
sys.path.insert(0, sys.argv[1])
import codex
class Odd:   # the name a Mac's disk refuses, as scandir would list it
    name = "a\udcffb"
    def is_symlink(self):
        return False
class Listing:
    def __init__(self, d, real=os.scandir):
        self.d, self.it = d, real(d)
    def __enter__(self):
        return self
    def __exit__(self, *a):
        self.it.close()
    def __iter__(self):
        yield from self.it
        if self.d == os.environ.get("FP_BAD"):
            yield Odd()
os.scandir = Listing
# FP_BLOCK, a pattern: a stat, lstat or listing of a path it matches raises past every `except OSError`, as a wait on a
# cloud provider never returns (the self-hosted runner's launchd job, 2026-11-02)
BLOCK = os.environ.get("FP_BLOCK")
class Blocked(BaseException):
    pass
def blocking(name, real):
    def call(path, *a, **k):
        if BLOCK and re.search(BLOCK, str(path)):
            raise Blocked("%s waited on the provider: %s" % (name, path))
        return real(path, *a, **k)
    return call
for name in ("lstat", "stat", "listdir", "scandir"):
    setattr(os, name, blocking(name, getattr(os, name)))
if sys.argv[5] != "real":
    codex.FENCE_HOMES = tuple(x for x in sys.argv[5].split(",") if x)
    codex.FENCE_ROOTS = tuple(x for x in sys.argv[6].split(",") if x)
    codex.FENCE_SPARED = tuple(x for x in sys.argv[7:])
args = codex.fence_profile(sys.argv[2], None if sys.argv[3] == "-" else sys.argv[3], home=sys.argv[4])
for k, v in re.findall(r'"([^"]*)"="(\w+)"', args[-1]):
    print(v, k)
PY
FX="$T/fx"; mkdir -p "$FX"; FX="$(cd "$FX" && pwd -P)"
ME="$FX/homes/me"; FR2="$ME/projects/r"; WT2="$FX/t3/trees/w"; SC2="$FX/t2/run/s"
mkdir -p "$ME/.ssh" "$FX/homes/other/p" "$FX/vol/usb" "$FX/t1/a" "$FX/t2/sib" "$FX/t3/sib" "$SC2" "$FX/caller" "$FR2" "$FX/homes/brew/bin"
: > "$ME/.gitconfig"; : > "$FX/homes/.localized"
git init -q -b main "$FR2"; git -C "$FR2" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$FR2" worktree add -q -b claude/laptop/w2 "$WT2"
ln -s "$FX/t1" "$FX/t1-link"; ln -s "$FX/caller" "$FX/caller-link"; ln -s "$FX/homes" "$FX/homes-link"; ln -s / "$FX/root-link"
ln -s "$FX/vol" "$ME/vol-link"; ln -s / "$ME/root-link"; ln -s "$ME" "$FX/homes/me-link"; ln -s "$FX/homes" "$ME/up-link"
mkdir -p "$FX/ext/w" "$FX/ext/secret"; ln -s "$FX/ext" "$ME/ext-link"; ln -s "$FX/ext/secret" "$FX/homes/sec-link"
ln -s /usr "$ME/usr-link"; ln -s "$FR2/.git" "$ME/git-link"
FO="$T/fx-out/me"; mkdir -p "$FO"
FXR="$FX/vol,$FX/t1-link,$FX/t2,$FX/t3,$FX/none"
# fp writes $T/t.rows: a case that expects a row absent must not pass on a crash
fp() {
  TMPDIR="${FTMP:-}" python3 -B "$T/fp.py" "$B/harness_adapters" "$1" "$2" "${3:-$ME}" "${4:-$FX/homes}" "${5:-$FXR}" "${FSPARED:-$FX/homes/brew}" > "$T/t.rows" 2>"$T/fp.err" ||
    { echo "  FAIL fence_profile crashed: $(tail -1 "$T/fp.err")"; fails=$((fails+1)); }
}
row() { grep -Fxq -- "$1" "$2"; check "$?" "$3" "$4"; }
fp "$WT2" "$SC2"
row "deny $FX/homes/other" "$T/t.rows" 0 "another home denied"
row "deny $FX/homes/.localized" "$T/t.rows" 0 "  each entry of the homes root"
row "deny $FX/homes" "$T/t.rows" 1 "  never the homes root itself, while it lists: git walks through it"
row "deny $ME" "$T/t.rows" 1 "  nor HOME, which holds a kept path"
row "deny $ME/.ssh" "$T/t.rows" 0 "HOME's own entries still denied, as main did"
row "read $ME/.gitconfig" "$T/t.rows" 0 "  its git config still readable"
row "deny $FX/vol" "$T/t.rows" 0 "a volumes root with no kept path: denied whole"
row "deny $FX/t1" "$T/t.rows" 0 "a temp root with no kept path: denied whole, by its real path"
row "deny $FX/t1-link" "$T/t.rows" 1 "  never by the link (/tmp's form on a Mac)"
row "deny $FX/none" "$T/t.rows" 1 "a root this machine lacks: no entry"
row "write $SC2" "$T/t.rows" 0 "a kept path under a denied root: the scratch stays writable"
row "deny $FX/t2" "$T/t.rows" 0 "  its root denied whole, so an entry made after the start is denied too (D1-B)"
row "deny $FX/t2/sib" "$T/t.rows" 1 "  no walk: no row per entry, so a full temp root stops no start"
row "write $WT2" "$T/t.rows" 0 "the worktree under another denied root: writable"
row "deny $FX/t3" "$T/t.rows" 1 "  that root walked, never denied whole: under a row on it git in a linked worktree fails (round 5's probe)"
row "deny $FX/t3/sib" "$T/t.rows" 0 "  what sits beside the worktree in it denied"
row "read $FR2" "$T/t.rows" 0 "the checkout it belongs to: readable"
row "deny /" "$T/t.rows" 1 "  and / is never denied: every command aborts, rc 134 (the probe)"
row "deny $ME/vol-link" "$T/t.rows" 0 "a link in HOME keeps its row, as main did"
row "deny $ME/root-link" "$T/t.rows" 1 "  bar a link to /, whose target holds every kept path"
row "deny $FX/homes/me-link" "$T/t.rows" 1 "a link in a homes root to HOME: no row (HOME would be denied whole if Codex resolves it)"
row "deny $ME/up-link" "$T/t.rows" 1 "  nor a link in HOME to a folder above it"
row "deny $FX/homes/sec-link" "$T/t.rows" 0 "another home behind a link: denied by the link, as main did"
row "deny $ME/usr-link" "$T/t.rows" 1 "a link in HOME to a system folder: no row (Codex resolves a row to its target, probed)"
row "deny $ME/git-link" "$T/t.rows" 1 "  nor one to a folder inside a kept path (the checkout's .git)"
fp "$FX/ext/w" "$SC2"
row "deny $ME/ext-link" "$T/t.rows" 1 "a link in HOME to a folder holding a kept path: no row (it would deny the kept path)"
row "write $FX/ext/w" "$T/t.rows" 0 "  the kept path stands"
row "deny $FX/ext" "$T/t.rows" 1 "  and its target is not denied by real path from HOME"
LK="$T/lk"; mkdir -p "$LK/homes/other" "$LK/data/u/proj" "$LK/h2/me" "$LK/opt/brew" "$LK/hm/proj" "$LK/h4" "$LK/x/ext/w" "$LK/nr"
ln -s "$LK/data/u" "$LK/homes/u"; ln -s "$LK/opt/brew" "$LK/h2/brew"; ln -s "$LK/x/ext" "$LK/h4/ext-link"; : > "$LK/x/ext/secret"; : > "$LK/h4/.gitconfig"
for g in "$LK/data/u/proj" "$LK/hm/proj" "$LK/x/ext/w"; do git -C "$g" init -q; done
fp "$LK/data/u/proj" - "$LK/homes/u" "$LK/homes" "$LK/nr"
row "deny $LK/homes" "$T/t.rows" 1 "a homes root holding HOME through a link (its entry links elsewhere): walked, never denied whole (r2's item 2)"
row "deny $LK/homes/other" "$T/t.rows" 0 "  its other entries denied"
FSPARED="$LK/h2/brew" fp "$LK/hm/proj" - "$LK/hm" "$LK/h2" "$LK/nr"
row "deny $LK/h2" "$T/t.rows" 1 "a homes root holding a spared folder through a link: walked, never denied whole"
row "deny $LK/h2/me" "$T/t.rows" 0 "  its other entries denied"
fp "$LK/x/ext/w" - "$LK/h4" "$LK/nr" "$LK/nr"
row "deny $LK/x/ext/secret" "$T/t.rows" 0 "a link in HOME to a folder that holds the checkout, outside every walk: its other entries denied, as main's row on the link denied them (r2's item 4)"
row "deny $LK/x/ext" "$T/t.rows" 1 "  never the checkout's ancestor itself"
fp "$WT2" "$SC2" "" "" "$FXR,$FX/root-link"
row "deny /" "$T/t.rows" 1 "a fixed root that is a link to /: no row"
LH="$FX/homes/lh"; mkdir -p "$LH/s" "$FX/dots"; : > "$FX/dots/gitconfig"; ln -s "$FX/dots/gitconfig" "$LH/.gitconfig"
fp "$WT2" "$LH/s" "$LH"
row "deny $LH/.gitconfig" "$T/t.rows" 1 "a link at a kept path gets no row (a dotfiles .gitconfig)"
row "read $FX/dots/gitconfig" "$T/t.rows" 0 "  its target readable"
HV="$FX/vol/me"; mkdir -p "$HV/.ssh" "$HV/w"
fp "$WT2" "$SC2" "$HV"
row "deny $FX/vol" "$T/t.rows" 1 "a fixed root that holds HOME: not denied whole (git could not stat HOME)"
row "deny $FX/vol/usb" "$T/t.rows" 0 "  walked instead, what sits beside HOME denied"
row "deny $HV" "$T/t.rows" 0 "  and HOME, with no kept path in it, denied as main did"
fp "$HV/w" "$SC2" "$HV"
row "write $HV/w" "$T/t.rows" 0 "  with one, HOME walked: the kept path stands"
row "deny $HV/.ssh" "$T/t.rows" 0 "  and its entries denied"
fp "$WT2" "$SC2" "$FX/t1"
row "deny $FX/t1" "$T/t.rows" 0 "HOME at a fixed root, no kept path in it: denied"
row "deny $FX/homes/brew" "$T/t.rows" 1 "a spared entry of a homes root stays open (Homebrew's Linux prefix)"
FSPARED="$FX/homes-link/brew" fp "$WT2" "$SC2" "" "$FX/homes-link"
row "deny $FX/homes/brew" "$T/t.rows" 1 "  by its real path: spared where the homes root is a link"
row "deny $FX/homes/other" "$T/t.rows" 0 "  and that root's other homes denied by the real path"
row "deny $FX/homes-link/other" "$T/t.rows" 1 "  never by the link's spelling"
# the sixth review: a link into a spared folder, a link inside a system folder, and names Codex reads as globs
ln -s "$FX/homes/brew/bin" "$ME/brew-link"; ln -s /usr/share "$ME/share-link"
mkdir -p "$ME/br[a]ck" "$ME/p*"
fp "$WT2" "$SC2"
row "deny $ME/brew-link" "$T/t.rows" 1 "a link into a spared folder: no row (Codex would resolve it onto the prefix)"
row "deny $ME/share-link" "$T/t.rows" 0 "a link to a folder inside a system one keeps main's row (only the system folder or its ancestor is spared)"
row 'deny '"$ME"'/br\\[a\\]ck' "$T/t.rows" 0 "a name Codex reads as a glob: escaped, so the row matches the entry alone (a file; a folder's contents stay open on Linux, issue [codex-fence])"
row 'deny '"$ME"'/p\\*' "$T/t.rows" 0 "  and a '*' one, which unescaped denied the kept paths beside it"
row "deny $ME/.ssh" "$T/t.rows" 0 "  a plain name beside them stays as written"
check "$(PYTHONPATH="$B/harness_adapters" python3 -B -c 'import codex; print(codex._fence_key("/a\\b{q}"), codex._fence_key("/x[1]{y}"))')" '/a\b{q} /x\[1\]\{y\}' \
  "  a key with no glob character is never escaped (an escape there matched nothing, probed)"
rm -rf "$ME/brew-link" "$ME/share-link" "$ME/br[a]ck" "$ME/p*"
# the runner hang (2026-11-02): a link into a cloud provider's folder, walked, is judged by readlink alone; a stat there
# waited for good under launchd, so FP_BLOCK fails the case on any stat, lstat or listing of one
PV="$ME/Library/CloudStorage/Prov-a"; IC="$ME/Library/Mobile Documents/cloud-docs"; mkdir -p "$PV/f" "$IC"
ln -s "$PV" "$ME/Drive"; ln -s "$ME/Drive" "$FX/t3/drive2"; ln -s "$IC" "$ME/iCloud"; ln -s "Library/CloudStorage/Prov-a/f" "$ME/rel-drive"
FP_BLOCK='/Library/(CloudStorage|Mobile Documents)(/|$)' fp "$WT2" "$SC2"
grep -q Blocked "$T/fp.err"; check "$?" 1 "a walk past links into a provider's folder never stats inside it"
row "deny $ME/Drive" "$T/t.rows" 0 "  the link denied by its own path, as main denied it"
row "deny $FX/t3/drive2" "$T/t.rows" 0 "  a link to that link, in a walked temp root, the same"
row "deny $ME/iCloud" "$T/t.rows" 0 "  the other provider folder's link too"
row "deny $ME/rel-drive" "$T/t.rows" 0 "  and a relative one"
row "deny $ME/Library" "$T/t.rows" 0 "  the folder holding them denied as before"
row "deny $ME/.ssh" "$T/t.rows" 0 "  and the rest of HOME"
SY="$ME/Library/CloudStorage/Prov-b"; mkdir -p "$SY/sib"; git init -q -b main "$SY/r"; ln -s "$SY" "$ME/sync"
git -C "$SY/r" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init; git -C "$SY/r" worktree add -q -b claude/laptop/pw "$SY/r-wt"
FP_BLOCK='/Prov-a' fp "$SY/r-wt" "$SC2"
grep -q Blocked "$T/fp.err"; check "$?" 1 "a checkout inside a provider's folder: its chain is read, the other provider's never"
row "write $SY/r-wt" "$T/t.rows" 0 "  the worktree there writable"
row "deny $ME/sync" "$T/t.rows" 1 "  a link to the folder holding it gets no row (it would deny the kept path)"
row "deny $SY/sib" "$T/t.rows" 0 "  what sits beside it denied"
row "deny $PV" "$T/t.rows" 0 "  the other provider's folder denied unread"
ln -s "$ME" "$SY/home-link"; ln -s /usr "$SY/usr-link"; ln -s r-wt "$SY/wt-link"; ln -s .. "$SY/up"
ln -s "Library/CloudStorage/Prov-a/../../.." "$ME/viaprov"
mkdir -p "$FX/outside/sub"; ln -s "$FX/outside/sub" "$ME/srvlink"; ln -s "srvlink/../Library/CloudStorage/Prov-a/../../.." "$ME/diverge"
ln -s "$ME/.ssh" "$SY/ssh-link"; ln -s "Library/CloudStorage/Prov-a/../Prov-b/r-wt" "$ME/towt"
# a `..` past a name inside a provider's own folder, or past one after climbing back out, is never read: either name may
# be a link, so the text may lie (the other Mac's unpushed round, carried); and a chain past _resolve's 40 links
ln -s "Library/CloudStorage/Prov-a/f/../../../.." "$ME/inlie"; ln -s "Library/CloudStorage/Prov-a/../../../srvlink/.." "$ME/outlie"
CH="$ME/chain"; mkdir -p "$CH"; ln -s "$PV" "$CH/l0"; for i in $(seq 1 44); do ln -s "$CH/l$((i - 1))" "$CH/l$i"; done; ln -s "$CH/l44" "$ME/long-link"
FP_BLOCK='/Prov-a' fp "$SY/r-wt" "$SC2"
grep -q Blocked "$T/fp.err"; check "$?" 1 "links in that provider's folder are read, the other provider's never (the round-7 review)"
for l in "$SY/home-link" "$SY/usr-link" "$SY/wt-link" "$SY/up" "$ME/viaprov"; do
  row "deny $l" "$T/t.rows" 1 "  no row for ${l##*/}: its target is HOME, a system folder, the worktree or a folder holding it"
done
row "deny $ME/diverge" "$T/t.rows" 0 "  a link whose text reads HOME only past a link before its '..' keeps its row (its real target is elsewhere)"
row "deny $SY/ssh-link" "$T/t.rows" 0 "  a link there to what the run does not need keeps its row"
row "deny $ME/towt" "$T/t.rows" 1 "  a link whose text past a provider's folder names the worktree itself gets no row, as a plain one (the reconcile's review)"
row "deny $ME/inlie" "$T/t.rows" 0 "  a link whose text reads HOME only past a name inside a provider's folder keeps its row (that name may be a link)"
row "deny $ME/outlie" "$T/t.rows" 0 "  and one whose text reads HOME past a name after leaving it (srvlink/.. is outside/, so main's row)"
row "deny $ME/long-link" "$T/t.rows" 0 "  a 46-link chain into a provider's folder: denied by the link past 40 links, never resolved"
mkdir -p "$FX/t3/dead-mount"
FP_BLOCK='/t3/dead-mount$' fp "$WT2" "$SC2"
grep -q Blocked "$T/fp.err"; check "$?" 1 "a walked folder's plain entries are typed by the listing, never an lstat each (a mount that no longer answers)"
row "deny $FX/t3/dead-mount" "$T/t.rows" 0 "  and denied unread"
rm -rf "$ME/Library" "$ME/Drive" "$FX/t3/drive2" "$ME/iCloud" "$ME/rel-drive" "$ME/sync" "$FX/t3/dead-mount" "$ME/viaprov" "$ME/srvlink" "$ME/diverge" "$FX/outside" "$ME/inlie" "$ME/outlie" "$ME/towt" "$ME/long-link" "$ME/chain"
BG="$FX/t2/x.git"; git clone -q --bare "$FR2" "$BG"; git --git-dir="$BG" worktree add -q -b claude/laptop/bw "$FX/t3/bw"
fp "$FX/t3/bw" "$SC2"
row "read $BG" "$T/t.rows" 0 "a bare repo's worktree: its common dir readable"
row "read $FX/t2" "$T/t.rows" 1 "  never the temp root it sits in (keeping its parent opened the root)"
row "deny $FX/t2/sib" "$T/t.rows" 0 "  that root walked, as it holds the checkout: what sits beside it denied"
fp "$WT2" -
row "deny $FX/t2" "$T/t.rows" 0 "no scratch: the root still denied whole"
check "$(grep -c '^write ' "$T/t.rows")" 1 "  only the worktree writable"
FTMP="$FX/caller-link" fp "$WT2" "$SC2"
row "deny $FX/caller" "$T/t.rows" 0 "the caller's TMPDIR denied, by its real path"
row "deny $FX/caller-link" "$T/t.rows" 1 "  never by the link"
FTMP="$FX/t2/run" fp "$WT2" "$SC2"
row "deny $FX/t2/run" "$T/t.rows" 0 "a TMPDIR that holds the scratch: denied whole"
row "write $SC2" "$T/t.rows" 0 "  the scratch still writable"
FTMP=/ fp "$WT2" "$SC2"
row "deny /" "$T/t.rows" 1 "TMPDIR=/: left out (denying / aborts every command)"
FTMP="$FX" fp "$WT2" "$SC2" "$FO"
row "deny $FX" "$T/t.rows" 1 "a TMPDIR that holds a fixed root is a system folder: left out (HOME beside it)"
FTMP="$FX/homes" fp "$WT2" "$SC2" "$FO"
row "deny $FX/homes" "$T/t.rows" 1 "  one at a homes root too: that root stays walked"
fp "$WT2" "$SC2" "$FX"
row "deny $FX/caller" "$T/t.rows" 0 "a HOME that holds a fixed root is still walked, its entries denied as main did"
FTMP="$ME" fp "$WT2" "$SC2"
row "deny $ME" "$T/t.rows" 1 "a TMPDIR at HOME: HOME stays walked, never denied whole"
row "deny $ME/.ssh" "$T/t.rows" 0 "  its entries still denied"
FTMP="$ME/projects" fp "$WT2" "$SC2"
row "deny $ME/projects" "$T/t.rows" 1 "a TMPDIR under HOME holding the checkout: the HOME walk's, no row above it"
row "read $FR2" "$T/t.rows" 0 "  the checkout readable"
R3="$FX/r3"; git init -q -b main "$R3"; git -C "$R3" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$R3" worktree add -q -b claude/laptop/w3 "$R3/trees/w3"
FTMP="$R3" fp "$R3/trees/w3" "$SC2"
check "$(grep -c "^deny $R3/" "$T/t.rows")" 0 "a TMPDIR at the checkout's root, the worktree inside it: never walked, its .git stays readable"
row "write $R3/trees/w3" "$T/t.rows" 0 "  the worktree writable"
rm_own "$R3"
FTMP="$T/fx-out" fp "$WT2" "$SC2" "$FO"
row "deny $T/fx-out" "$T/t.rows" 1 "a TMPDIR above HOME: left out"
row "deny $FO" "$T/t.rows" 0 "  HOME itself still denied"
FTMP="$FX/caller" fp "$WT2" "$SC2" /
row "deny $FX/caller" "$T/t.rows" 0 "HOME=/ is not walked, so a TMPDIR under it keeps its own row"
FTMP=/usr fp "$WT2" "$SC2"
row "deny /usr" "$T/t.rows" 1 "a TMPDIR in the system folders: left out"
row "write $WT2" "$T/t.rows" 0 "  the profile still built"
FTMP=/usr/local PATH="/usr/local/bin:$PATH" fp "$WT2" "$SC2"
row "deny /usr/local" "$T/t.rows" 1 "  at any depth, where it holds a PATH folder (/usr/local/bin: an Intel Mac's Homebrew)"
FTMP="$WT2/tmp" ; mkdir -p "$FTMP"; fp "$WT2" "$SC2"; FTMP=
row "deny $WT2/tmp" "$T/t.rows" 1 "a TMPDIR inside the worktree: kept with it"
fp "$WT2" "$SC2" /
row "deny /usr" "$T/t.rows" 1 "HOME=/: never walked (it would deny the system)"
row "write $WT2" "$T/t.rows" 0 "  the profile still built"
LK="$ME/locked"; mkdir -p "$LK/in/s" "$LK/sib"
if [ "$(id -u)" != 0 ]; then
  chmod 311 "$LK"
  fp "$WT2" "$LK/in/s"
  chmod 755 "$LK"
  row "deny $LK" "$T/t.rows" 0 "a walked folder that cannot be listed: denied whole"
  row "write $LK/in/s" "$T/t.rows" 0 "  its kept path still kept"
fi
FP_BAD="$LK" fp "$WT2" "$LK/in/s"
row "deny $LK" "$T/t.rows" 0 "a name TOML cannot spell: its folder denied whole"
row "write $LK/in/s" "$T/t.rows" 0 "  its kept path still kept"
cat > "$T/fp_toml.py" <<'PY'
# fp_toml.py <adapters> <cwd> <scratch> <home> <a stand-in homes root>: a walked root's odd names still make valid TOML
import sys
sys.path.insert(0, sys.argv[1])
import codex
codex.FENCE_HOMES, codex.FENCE_ROOTS = (sys.argv[5],), ()
args = codex.fence_profile(sys.argv[2], sys.argv[3], home=sys.argv[4])
value = args[-1].split("=", 1)[1]
want = ("\U0001F680 notes", "del\x7fname", 'quo"te', "new\nline")
try:
    import tomllib
except ImportError:   # before 3.11: each row as written, and neither shape TOML refuses
    ok = all(codex._toml_str(sys.argv[5] + "/" + n) + '="deny"' in value for n in want)
    print("clean" if ok and "\\ud" not in value and "\x7f" not in value else "bad")
else:
    rows = tomllib.loads("t = " + value)["t"]
    print("clean" if all(sys.argv[5] + "/" + n in rows for n in want) else "missing %r" % sorted(rows))
PY
mkdir -p "$FX/t5/s"
for n in "$(printf '\360\237\232\200') notes" "$(printf 'del\177name')" 'quo"te' "$(printf 'new\nline')"; do : > "$FX/t5/$n"; done
check "$(python3 -B "$T/fp_toml.py" "$B/harness_adapters" "$WT2" "$FX/t5/s" "$ME" "$FX/t5")" clean "odd names in a walked root (past the BMP, DEL, a quote, a newline): valid TOML, each denied"
# a repo at HOME itself: main kept it writable and denied the rest of HOME, and so does this
HR="$FX/homes/dot"; mkdir -p "$HR/.ssh"; : > "$HR/.gitconfig"; git init -q -b main "$HR"
fp "$HR" - "$HR"
row "write $HR" "$T/t.rows" 0 "CWD is HOME: writable"
row "deny $HR/.ssh" "$T/t.rows" 0 "  its other entries denied, as main did"
FP_BAD="$HR" fp "$HR" - "$HR"
row "deny $HR/.ssh" "$T/t.rows" 0 "  and with a name TOML cannot spell beside them: the kept folder stays walked"
row "deny $FX/homes/other" "$T/t.rows" 0 "  the other homes too"
HN="$FX/homes/bare"; mkdir -p "$HN/.ssh"; git init -q -b main "$HN"
fp "$HN" - "$HN"
row "deny $HN/.ssh" "$T/t.rows" 0 "CWD is HOME with no git config: its entries denied too (main denied none)"
FE="$FX/elsewhere/me"; mkdir -p "$FE"
fp "$WT2" "$SC2" "$FE"
row "deny $FE" "$T/t.rows" 0 "a HOME outside every homes root, no kept path in it: denied whole, as main did"
cat > "$T/fp_real.py" <<'PY'
# the brief's list, written out so a root dropped from the module's fails here: each this machine has is denied
# whole by its real path, or walked if it holds HOME, and / never; both OSes, one case
import os, subprocess, sys
adapters, cwd, scratch, home = sys.argv[1:5]
sys.path.insert(0, adapters)
import codex
rows = dict(reversed(x.split(" ", 1)) for x in subprocess.check_output(
    [sys.executable, "-B", sys.argv[5], adapters, cwd, scratch, home, "real", ""], text=True).splitlines())
kept = [k for k, v in rows.items() if v != "deny"]
bad = []
for d in map(os.path.realpath, ("/Volumes", "/tmp", "/private/tmp", "/private/var/tmp", "/private/var/folders", "/var/tmp", "/run/user", "/mnt", "/media")):
    if os.path.exists(d) and rows.get(d) != "deny" and not os.path.realpath(home).startswith(d + os.sep):
        bad.append(d)
for d in map(os.path.realpath, ("/Users", "/home")):
    if rows.get(d) == "deny":
        # denied whole, never listed (a root the run needs nothing in; a Mac's autofs /home, whose listing never returns
        # to a launchd runner): closed, and wrong only where it holds HOME or a kept path
        if os.path.realpath(home).startswith(d + os.sep) or any(k.startswith(d + os.sep) for k in kept):
            bad.append("a homes root holding a needed path denied whole: " + d)
        continue
    try:
        names = os.listdir(d) if os.path.isdir(d) else []
    except OSError:
        # a Mac's /home automount refuses a launchd job's listing (EPERM; the self-hosted runner, 2026-11-03, the other
        # Mac's unpushed round), and fence_profile then denies the root whole: closed, as its docstring says
        if rows.get(d) != "deny":
            bad.append("an unlistable homes root left open: " + d)
        continue
    if d in rows:
        bad.append("the homes root itself: " + d)
    for n in names:
        p = os.path.join(d, n)
        if p not in rows and p not in codex.FENCE_SPARED and os.path.realpath(p) != "/" and not any(k.startswith(os.path.realpath(p) + os.sep) for k in kept):
            bad.append(p)
print(" ".join(sorted(set(bad))) + ("/ denied" if rows.get("/") else "") or "clean")
PY
check "$(python3 -B "$T/bounded.py" 60 "$T/fp_real.py" "$B/harness_adapters" "$WT2" "$SC2" "$ME" "$T/fp.py")" clean "the real roots: each one this machine has denied, / never"
check "$(PYTHONPATH="$B/harness_adapters" python3 -B -c 'import codex; print(sorted(codex.FENCE_ROOTS + codex.FENCE_HOMES))')" \
  "['/Users', '/Volumes', '/home', '/media', '/mnt', '/private/tmp', '/private/var/folders', '/private/var/tmp', '/run/user', '/tmp', '/var/tmp']" \
  "  the list itself, on a machine that has few of them"
echo "the fence: a container daemon's socket denied (codex-build-network's G1: past it a run mounts any host path; stand-ins, any OS)"
cat > "$T/fp_sock.py" <<'PY'
# fp_sock.py <adapters> <cwd> <scratch> <home> <homes root> <temp root> <fixture>: the rows, with the module's socket
# lists pointed at the fixture's stand-ins (plain files: the walk reads names, never a socket's kind)
import os, re, sys
sys.path.insert(0, sys.argv[1])
import codex
fx = sys.argv[7]
codex.FENCE_HOMES, codex.FENCE_ROOTS, codex.FENCE_SPARED = (sys.argv[5],), (sys.argv[6],), ()
codex.FENCE_SOCKETS = tuple(os.path.join(fx, p) for p in (
    "run/docker.sock", "varrun/docker.sock", "lnk/docker.sock", "gone/docker.sock", "macrun/docker.sock",
    "absent/podman.sock", "tmpsock/docker.sock"))
codex.FENCE_SOCKET_DIRS = (os.path.join(fx, "run"), os.path.join(fx, "varrun"))
args = codex.fence_profile(sys.argv[2], sys.argv[3], home=sys.argv[4])
for k, v in re.findall(r'"([^"]*)"="(\w+)"', args[-1]):
    print(v, k)
PY
SK="$FX/sock"; mkdir -p "$SK/run/podman" "$SK/run/sub" "$SK/lnk" "$SK/dtarget" "$SK/gone" "$SK/macrun" "$ME/.docker/run"
: > "$SK/run/docker.sock"; : > "$SK/run/podman/podman.sock"; : > "$SK/run/sub/containerd.sock"; : > "$SK/run/other.sock"
ln -s "$SK/run" "$SK/varrun"   # /var/run → /run, as on Linux
: > "$SK/dtarget/real.sock"; ln -s "$SK/dtarget/real.sock" "$SK/lnk/docker.sock"
ln -s "$SK/nowhere.sock" "$SK/gone/docker.sock"
: > "$ME/.docker/run/docker.sock"; ln -s "$ME/.docker/run/docker.sock" "$SK/macrun/docker.sock"   # a Mac's Docker Desktop
ln -s "$FX/t1" "$SK/tmpsock"; : > "$FX/t1/docker.sock"   # one inside a root denied whole
mkdir -p "$SK/custom"; : > "$SK/custom/engine.sock"; : > "$SK/custom/pod.sock"   # named by the env
DOCKER_HOST="unix://$SK/custom/engine.sock" CONTAINER_HOST="unix://$SK/custom/../custom/pod.sock" \
python3 -B "$T/fp_sock.py" "$B/harness_adapters" "$WT2" "$SC2" "$ME" "$FX/homes" "$FX/t1" "$SK" > "$T/sock.rows" 2> "$T/sock.err" ||
  { echo "  FAIL fence_profile crashed: $(tail -1 "$T/sock.err")"; fails=$((fails+1)); }
row "deny $SK/run/docker.sock" "$T/sock.rows" 0 "the docker socket denied"
row "deny $SK/varrun/docker.sock" "$T/sock.rows" 1 "  once, by its real path (/var/run's spelling gets no row of its own)"
row "deny $SK/run/podman/podman.sock" "$T/sock.rows" 0 "  podman's, one folder down, found by name"
row "deny $SK/run/sub/containerd.sock" "$T/sock.rows" 0 "  any daemon's name one folder down, in a folder the list never names"
row "deny $SK/run/other.sock" "$T/sock.rows" 1 "  never another socket of the same folder (no daemon's name)"
row "deny $SK/dtarget/real.sock" "$T/sock.rows" 0 "  a link's target denied: Codex resolves the row to it"
row "deny $SK/lnk/docker.sock" "$T/sock.rows" 1 "  and not the link itself"
check "$(grep -c -e 'nowhere.sock' -e 'absent' -e 'gone/' "$T/sock.rows")" 0 "  a link that leads nowhere, or a path this machine lacks: no row (nothing listens there)"
row "deny $ME/.docker" "$T/sock.rows" 0 "a socket in HOME (a Mac's /var/run/docker.sock link): HOME's entry already denies it"
row "deny $ME/.docker/run/docker.sock" "$T/sock.rows" 1 "  no nested row: a deny in a deny stops bwrap starting"
row "deny $FX/t1/docker.sock" "$T/sock.rows" 1 "  nor one in a root denied whole"
row "deny $SK/custom/engine.sock" "$T/sock.rows" 0 "a socket DOCKER_HOST names (unix://), wherever it sits: denied"
row "deny $SK/custom/pod.sock" "$T/sock.rows" 0 "  and CONTAINER_HOST's (podman's), by its normal path"
DOCKER_HOST="tcp://127.0.0.1:2375" CONTAINER_HOST="unix://rel.sock" \
python3 -B "$T/fp_sock.py" "$B/harness_adapters" "$WT2" "$SC2" "$ME" "$FX/homes" "$FX/t1" "$SK" > "$T/sock2.rows" 2> "$T/sock.err" ||
  { echo "  FAIL fence_profile crashed: $(tail -1 "$T/sock.err")"; fails=$((fails+1)); }
check "$(grep -c -e "$SK/custom/" "$T/sock2.rows")" 0 "  a tcp:// host, or a relative unix:// path, names no socket: no row (and no crash)"
rm_own "$ME/.docker" "$FX/t1/docker.sock" "$SK/custom"   # the shared fixture as the cases after this found it
# a linked Library whose target holds the checkout: deny_beside walks the target, and no row resolves onto it
LD="$FX/libd"; mkdir -p "$LD"; git init -q -b main "$LD/repo"; git -C "$LD/repo" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
ln -s "$LD" "$ME/Library"
fp "$LD/repo" "$SC2"
row "deny $ME/Library" "$T/t.rows" 1 "a linked Library holding the checkout: no row (Codex would deny the target, git with it)"
row "write $LD/repo" "$T/t.rows" 0 "  the checkout still kept"
rm_own "$ME/Library"
check "$(PYTHONPATH="$B/harness_adapters" python3 -B -c 'import codex; print(" ".join(codex.FENCE_SOCKETS))')" \
  "/run/docker.sock /var/run/docker.sock /run/podman/podman.sock /var/run/podman/podman.sock /run/containerd/containerd.sock /var/run/containerd/containerd.sock /run/k3s/containerd/containerd.sock /var/lib/incus/unix.socket /var/lib/incus/unix.socket.user /var/lib/lxd/unix.socket /var/snap/lxd/common/lxd/unix.socket" \
  "  the list itself: docker, podman, containerd (k3s's too), incus (its user socket too) and lxd"
check "$(PYTHONPATH="$B/harness_adapters" python3 -B -c 'import codex; print(" ".join(codex.FENCE_SOCKET_NAMES))')" \
  "docker.sock podman.sock containerd.sock crio.sock buildkitd.sock libvirt-sock" \
  "  and the names searched in /run and /var/run: docker, podman, containerd, CRI-O, BuildKit and libvirt"
check "$(PYTHONPATH="$B/harness_adapters" python3 -B -c 'import codex; print(codex.child_env("/s", {"TMPDIR": "/x", "TERM_PROGRAM": "t"})["TMPDIR"], codex.child_env(None, {"TMPDIR": "/x", "TERM_PROGRAM": "t"})["TMPDIR"])')" "/s /x" \
  "child_env: the scratch replaces the caller's TMPDIR; with no scratch the caller's stays (fence_profile's docstring says what it does then)"

echo "the fence keeps a home-installed Codex readable (npm's user prefix on a Linux node: its helper re-runs Codex inside the sandbox)"
NH="$T/npmh"; NP="$NH/.local/lib/node_modules/@openai/codex"; mkdir -p "$NP/bin" "$NH/.local/bin" "$NH/.ssh" "$T/nscratch"
printf '{"name": "@openai/codex"}\n' > "$NP/package.json"; printf '#!/bin/sh\n' > "$NP/bin/codex.js"; chmod +x "$NP/bin/codex.js"
ln -s "$NP/bin/codex.js" "$NH/.local/bin/codex"
NR="$NH/projects/r"; git init -q -b main "$NR"; git -C "$NR" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
nprof() { HOME="$NH" HARNESS_CODEX="$1" python3 -c 'import sys, json; sys.path.insert(0, sys.argv[1]); import codex
a = codex.fence_profile(sys.argv[2], sys.argv[3]); print(a[-1])' "$B/harness_adapters" "$NR" "$T/nscratch"; }
NPR=$(cd "$NP" && pwd -P)
out=$(nprof "$NH/.local/bin/codex")
case "$out" in *"\"$NPR\"=\"read\""*) r=kept;; *) r="missing: $out";; esac; check "$r" kept "  the npm package folder (its package.json) is read, through the bin link"
case "$out" in *"/.ssh\"=\"deny\""*) r=denied;; *) r="open: $out";; esac; check "$r" denied "  the rest of the home stays denied (.ssh)"
out=$(nprof "$T/no-such-codex")
case "$out" in *"node_modules/@openai/codex\"=\"read\""*) r="kept: $out";; *) r=none;; esac; check "$r" none "  no codex found: nothing extra kept"
printf '#!/bin/sh\n' > "$NH/.local/bin/codex-solo"; chmod +x "$NH/.local/bin/codex-solo"; printf 'x\n' > "$NH/.local/bin/othertool"
NBR=$(cd "$NH/.local/bin" && pwd -P)
out=$(nprof "$NH/.local/bin/codex-solo")
case "$out" in *"\"$NBR/codex-solo\"=\"read\""*) r=kept;; *) r="missing: $out";; esac; check "$r" kept "  a standalone binary in a home folder: the file alone is read"
case "$out" in *"\"$NBR/othertool\"=\"deny\""*) r=denied;; *) r="open: $out";; esac; check "$r" denied "  its folder's other tools stay denied"
mkdir -p "$NH/projects/tools"; printf '{"name": "tools"}\n' > "$NH/projects/package.json"; printf '#!/bin/sh\n' > "$NH/projects/tools/codex"; chmod +x "$NH/projects/tools/codex"
mkdir -p "$NH/projects/sibling"; NPJ=$(cd "$NH/projects" && pwd -P)
out=$(nprof "$NH/projects/tools/codex")
case "$out" in *"\"$NPJ\"=\"read\""*) r="opened: $out";; *) r=closed;; esac; check "$r" closed "  a package.json not Codex's above the binary: its folder is not kept"
case "$out" in *"\"$NPJ/sibling\"=\"deny\""*) r=denied;; *) r="open: $out";; esac; check "$r" denied "  the checkout's sibling stays denied"
mkdir -p "$T/outside/bin"; printf '#!/bin/sh\n' > "$T/outside/bin/codex"; chmod +x "$T/outside/bin/codex"
out=$(nprof "$T/outside/bin/codex")
case "$out" in *"outside/bin/codex\"=\"read\""*) r="kept: $out";; *) r=none;; esac; check "$r" none "  an install outside the home: nothing extra kept"
unset NH NP NR NPR NBR NPJ

echo "orca._login_terminal: token login execs via account run without putting secret on terminal create"
check "$(HARNESS_ORCA_OWN="$T/orca-own.json" python3 - "$B/harness_adapters" <<'PY'
import shlex, sys, types
sys.path.insert(0, sys.argv[1])
import orca
calls = []
orig_must = orca._must
orca._must = lambda ctx, args, timeout=60: (calls.append(args), {"handle": "term-1"})[1]
orca._account_tool = lambda ctx: "/path/to/account"
ctx = types.SimpleNamespace(fail=lambda msg, rc=1: (_ for _ in ()).throw(RuntimeError(msg)))
val = "standin-oat-orca"
h1 = orca._login_terminal(ctx, "path:/wt", "w1", {"CLAUDE_CONFIG_DIR": "/h/.claude-acct-t", "CLAUDE_CODE_OAUTH_TOKEN": val},
                          {"model": "sonnet", "effort": "high"}, label="seat-t")
cmd1 = calls[-1][calls[-1].index("--command") + 1]
h2 = orca._login_terminal(ctx, "path:/wt", "w2", {"CLAUDE_CONFIG_DIR": "/h/.claude-w"}, {"model": "sonnet"}, label="seat-w")
cmd2 = calls[-1][calls[-1].index("--command") + 1]
# the zero-argument _env of the adapter (every _call uses it) is intact beside _login_env
assert isinstance(orca._env(), dict) and orca._login_env({"env": {}, "token_file": "/f"}) == {"CLAUDE_CODE_OAUTH_TOKEN": "/f"}
print(h1 == "term-1", val not in cmd1, "/path/to/account run seat-t --model sonnet --effort high" in cmd1,
      shlex.split(cmd2)[-3:] == ["claude", "--model", "sonnet"] and "CLAUDE_CONFIG_DIR=/h/.claude-w" in shlex.split(cmd2)
      and "-u CLAUDE_CODE_OAUTH_TOKEN" in cmd2 and "-u SESSIONPIPE_LAUNCHED_BY" in cmd2)
PY
)" "True True True True" "  orca._login_terminal delegates token rows to account run without exposing secret"

echo "one-sandbox S4: a build's command is refused a concurrent arm's box (the Codex arm shares the builders' user)"
# By the rows, never a vendor sandbox run (the design's review item 21): two processes, each holding an arm's box under
# a council run root, one made before a build's start and one after it, while the build's rows (fence_profile) are
# read in a third; the run root is one of the build's fixed roots and holds no worktree, so it is denied whole and a
# box made after the start is denied too. Council's own default root is one of those fixed roots.
cat > "$T/armhold.py" <<'PY'
import os, shutil, sys
run = os.path.join(sys.argv[1], "council-%d" % os.getpid())
box = os.path.join(run, "arms", "codex", "box")
os.makedirs(os.path.join(box, "copy"))
open(os.path.join(box, "copy", "brief.md"), "w").write("the arm's copy\n")
print(box, flush=True)
try:
    sys.stdin.read()   # held until the case lets go
finally:
    shutil.rmtree(run, ignore_errors=True)
PY
cat > "$T/twoproc.py" <<'PY'
import os, subprocess, sys, codex
root, wt, hold = sys.argv[1], sys.argv[2], sys.argv[3]
fixed = codex.FENCE_ROOTS
codex.FENCE_ROOTS = (root,)

def arm():
    p = subprocess.Popen([sys.executable, hold, root], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    return p, p.stdout.readline().strip()

def nearest(prof, path):
    """The row nearest PATH, itself or a folder above it: what Codex applies to a read of it."""
    p = os.path.realpath(path)
    while True:
        for v in ("deny", "read", "write"):
            if '"%s"="%s"' % (p, v) in prof:
                return v
        if p == os.sep:
            return None
        p = os.path.dirname(p)

arms = []
try:
    arms.append(arm())
    prof = " ".join(codex.fence_profile(wt, None))   # the build's start, while the first arm runs
    arms.append(arm())
    print(nearest(prof, arms[0][1]), nearest(prof, arms[1][1]), all(os.path.isfile(b + "/copy/brief.md") for _, b in arms),
          nearest(prof, wt))
finally:
    for p, _ in arms:
        p.communicate("")
print(("/private/tmp" if os.path.isdir("/private/tmp") else "/tmp") in fixed, [os.path.exists(b) for _, b in arms])
PY
mkdir -p "$T/council-root"
check "$(PYTHONPATH="$B/harness_adapters" python3 -B "$T/twoproc.py" "$T/council-root" "$CW" "$T/armhold.py" 2>&1)" "deny deny True write
True [False, False]" \
  "  both arms' boxes, made before and after the build's start, lie under a denied row; the build's own worktree stays writable; council's default run root is a fixed root"

fi   # the portable part, to the live fence

if want darwin; then   # the darwin part: the live fence
echo "the fence, live: codex sandbox under the start's permissions profile (no model call)"
if command -v codex > /dev/null 2>&1 && [ "$(uname)" = Darwin ]; then
  # a home with a key in it, and a repo under it with a worktree inside the repo; in a folder of its own in
  # /private/tmp, since the root holding HOME is walked and a Mac's busy $TMPDIR (8127 entries on one) made a
  # profile seatbelt refused, "Argument list too long" (round 5's check)
  LT=$(mktemp -d /private/tmp/fence-live-XXXXXX)
  cat > "$T/rows.py" <<'PY'
import json, sys
t = [a for a in json.load(open(sys.argv[1])) if a.startswith("permissions.regatta-fence.filesystem=")][0]
print('"%s"="deny"' % sys.argv[2] in t, '"%s"="write"' % sys.argv[3] in t)
PY
  cat > "$T/floor.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1]); import codex
codex._bin = lambda: "codex"
sys.exit(0 if codex._network_version_why() is None else 1)
PY
  FH="$LT/fhome"; mkdir -p "$FH/.ssh" "$FH/.codex" "$LT/fscratch"; echo SECRET > "$FH/.ssh/id_test"; echo SECRET > "$FH/br[a]ck"; : > "$FH/p*"   # glob names: the sixth review
  echo SIBLING > "$LT/fsibling"
  FR="$FH/projects/r"; git init -q -b main "$FR"; printf -- '# Test repository\n' > "$FR/AGENTS.md"
  git -C "$FR" add -A; git -C "$FR" -c user.email=t@t -c user.name=t commit -qm init
  FW="$FR/trees/w"; git -C "$FR" worktree add -q -b claude/laptop/w "$FW"
  mkdir -p "$FH/Library/Caches/check-runs"
  echo private > "$FH/Library/Caches/check-runs/other.log"
  echo x > "$FH/Library/other"   # made before the profile: its list is read once
  mkdir -p "$LT/fhomes/other" "$LT/private-temp/codex-run-live"   # another homes root; the caller's temp root
  echo private > "$LT/fhomes/other/notes"; echo private > "$LT/private-temp/notes"
  # FENCE_HOMES gains the stand-in homes root; TMPDIR, the caller's, is a root denied whole
  fprof() { HOME="$1" TMPDIR="$LT/private-temp" python3 -c 'import sys, json, os; sys.path.insert(0, sys.argv[1]); import codex; codex.FENCE_HOMES += (sys.argv[4],); print(json.dumps(codex.fence_profile(sys.argv[2], sys.argv[3])))' \
    "$B/harness_adapters" "$FW" "$2" "$LT/fhomes"; }
  fprof "$FH" "$LT/fscratch" > "$T/fence.json"
  # HOME here sits under $LT, so the temp root holding $LT is walked: a real HOME's profile for what comes after the build
  fprof "$REAL_HOME" "$LT/fscratch" > "$T/fence2.json"
  # the production shape (the landing review's second half): the run's scratch inside a temp root denied whole
  fprof "$FH" "$LT/private-temp/codex-run-live" > "$T/fence3.json"
  # made after the profile was built (D1-B's point), in a temp root that holds no kept path: the one holding $T is walked
  TR="$(cd "$LT" && pwd -P)"; for PD in /private/tmp /private/var/tmp; do case "$TR/" in "$PD"/*) ;; *) break ;; esac; done
  PT=$(mktemp "$PD/fence-XXXXXX"); echo LATE > "$PT"
  sbx() { python3 - "${FJSON:-$T/fence.json}" "$@" <<'PY'
import json, os, subprocess, sys
argv = ["codex", "sandbox"] + json.load(open(sys.argv[1])) + ["--"] + sys.argv[2:]
r = subprocess.run(argv, capture_output=True, text=True, env=dict(os.environ, HOME=os.environ["FH"], CODEX_HOME=os.environ["FH"] + "/.codex", TMPDIR=os.environ["FS"],
                                                    GIT_CONFIG_GLOBAL="/dev/null"))   # the fixture's own sits in the denied $T
print(r.returncode, (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or [""])[-1])
PY
  }
  refused() { case "$1" in "1 "*"Operation not permitted"*) echo refused ;; *) echo "$1" ;; esac; }   # never a missing path's rc 1
  export FH FS="$LT/fscratch"
  check "$(refused "$(sbx cat "$FH/.ssh/id_test")")" refused "  the home folder's .ssh key unreadable under the fence"
  check "$(refused "$(sbx cat "$FH/br[a]ck")")" refused "  an entry named like a glob unreadable (its row escaped)"
  check "$(refused "$(sbx cat "$LT/fsibling")")" refused "  a file beside the scratch in its temp root unreadable"
  check "$(refused "$(FJSON="$T/fence2.json" sbx cat "$PT")")" refused "  one made after the profile was built in a temp root holding no kept path"
  rm -f "$PT"; PT=
  check "$(FJSON="$T/fence2.json" sbx cat "$FW/AGENTS.md")" "0 # Test repository" "  the control: that profile loads, the worktree readable"
  check "$(FJSON="$T/fence2.json" sbx git -C "$FW" rev-parse --abbrev-ref HEAD)" "0 claude/laptop/w" \
    "  git in a linked worktree under a temp root (that root walked; a row on it gave Invalid path, round 5)"
  check "$(refused "$(sbx ls /private/var/tmp)")" refused "  /private/var/tmp refused"
  if [ -d /Users/Shared ]; then check "$(refused "$(sbx ls /Users/Shared)")" refused "  /Users/Shared refused: denied with the homes (the landing review's A)"; fi
  OH=$(for d in /Users/*; do case "$d" in (/Users/Shared|"$REAL_HOME") ;; (*) [ -d "$d" ] && echo "$d" && break ;; esac; done)
  if [ -n "$OH" ]; then check "$(refused "$(sbx ls "$OH")")" refused "  another home refused"; fi
  check "$(refused "$(sbx ls /Volumes)")" refused "  /Volumes refused"
  check "$(sbx cat "$FW/AGENTS.md")" "0 # Test repository" "  the worktree readable"
  check "$(sbx git -C "$FW" rev-parse --abbrev-ref HEAD)" "0 claude/laptop/w" "  git runs in it"
  check "$(sbx touch "$FW/new" "$LT/fscratch/new" | cut -d' ' -f1)/$(sbx touch "$FR/x" | cut -d' ' -f1)" "0/1" "  the worktree and the scratch dir writable, the checkout above read-only"
  check "$(refused "$(sbx touch "$FH/Library/Caches/check-runs/r")")" refused "  shared check logs unwritable"
  check "$(refused "$(sbx cat "$FH/Library/Caches/check-runs/other.log")")" refused "  another checkout's check output unreadable"
  check "$(refused "$(sbx cat "$FH/Library/other")")" refused "  Library's other files unreadable"
  echo later > "$FH/Library/created-later"
  check "$(refused "$(sbx cat "$FH/Library/created-later")")" refused "  a Library file created after the profile is unreadable too"
  check "$(refused "$(sbx cat "$LT/fhomes/other/notes")")" refused "  a home under another homes root unreadable"
  echo private > "$LT/private-temp/created-later"
  check "$(refused "$(sbx cat "$LT/private-temp/created-later")")" refused "  a later file in the caller's temp root stays unreadable"
  # a write row under a deny row: probe 7 proved a read child under a deny; a refusal here costs a build its TMPDIR
  check "$(python3 "$T/rows.py" "$T/fence3.json" "$(cd "$LT/private-temp" && pwd -P)" "$(cd "$LT/private-temp/codex-run-live" && pwd -P)")" \
    "True True" "  scratch under a temp root: the root a deny row, the scratch a write row inside it"
  check "$(FJSON="$T/fence3.json" sbx touch "$LT/private-temp/codex-run-live/new" | cut -d' ' -f1)" 0 "  the scratch stays writable under its denied root"
  check "$(FJSON="$T/fence3.json" sbx cat "$LT/private-temp/codex-run-live/new" | cut -d' ' -f1)/$(refused "$(FJSON="$T/fence3.json" sbx cat "$LT/private-temp/notes")")" \
    "0/refused" "  and readable, while its root's other files stay unreadable"
  if /usr/bin/curl -sIf --max-time 15 https://github.com >/dev/null 2>&1; then
    # the network key goes on after the filesystem table, as _launch puts it (network_args)
    for on in False True; do
      python3 -c 'import sys, json; sys.path.insert(0, sys.argv[1]); import codex; print(json.dumps(json.load(open(sys.argv[2])) + codex.network_args(sys.argv[3] == "True")))' \
        "$B/harness_adapters" "$T/fence.json" "$on" > "$T/fence-net-$on.json"
    done
    # curl's precise offline failure depends on whether the seatbelt refuses DNS or the socket.
    case "$(FJSON="$T/fence-net-False.json" sbx /usr/bin/curl -sI --max-time 15 https://github.com | cut -d' ' -f1)" in
      0) check 0 1 "  the offline profile cannot reach GitHub" ;;
      *) check 1 1 "  the offline profile cannot reach GitHub" ;;
    esac
    if HOME="$FH" python3 "$T/floor.py" "$B/harness_adapters"; then
      check "$(FJSON="$T/fence-net-True.json" sbx /usr/bin/curl -sIf --max-time 15 https://github.com | cut -d' ' -f1)" 0 "  the online profile reaches GitHub with the tested network key"
      check "$(refused "$(FJSON="$T/fence-net-True.json" sbx cat "$LT/fsibling")")/$(refused "$(FJSON="$T/fence-net-True.json" sbx cat "$LT/fhomes/other/notes")")/$(refused "$(FJSON="$T/fence-net-True.json" sbx cat "$LT/private-temp/created-later")")" \
        "refused/refused/refused" "  enabling egress keeps the temp and other-home read denials"
    else
      echo "  skip online network probe: installed Codex predates 0.166.0 or its version is unreadable"
    fi
  else
    echo "  skip live network probe: GitHub is unreachable in the outside control"
  fi
  check "$(HOME="$FH" CODEX_HOME="$FH/.codex" codex sandbox -- cat "$FH/.ssh/id_test" 2>/dev/null)" "SECRET" "  the control: without the profile the same read succeeds"
  check "$(cat "$LT/fsibling" "$LT/fhomes/other/notes" "$LT/private-temp/created-later" | wc -l | tr -d ' ')" 3 "  the temp and other-home control fixtures are readable outside the profile"
  # one-sandbox S6: the Codex arm's own rows (the builders' walk over a council box, then the core's codex_arm_rows)
  # work for the arm: its copy read and written, git run, its staged install read, a box there before them refused.
  # A box made after them stays readable: no Codex row, a glob of any shape included, closed a box made after its
  # start (p10, on this share's Mac), so the start probe keeps the arm's research on the seatbelt.
  # A Codex that closes one fails the last case: the vendor wall's question is open again (the Course doc's D-item)
  LB=$(mktemp -d /private/tmp/fence-later-live-XXXXXX) || LB=
  if [ -n "$LB" ] && [ -d "$LB" ]; then
    LB="$(cd "$LB" && pwd -P)"; RN="$LB/run"; AB="$RN/arms/codex/box"
    mkdir -p "$AB/copy" "$AB/hm/.codex" "$AB/tmp" "$RN/arms/.codex.install/bin" "$RN/arms/early/box"
    echo EARLY > "$RN/arms/early/box/canary"; echo OWN > "$AB/copy/own"; echo TOOL > "$RN/arms/.codex.install/bin/tool"
    git init -q -b main "$AB/copy"; git -C "$AB/copy" add -A; git -C "$AB/copy" -c user.email=t@t -c user.name=t commit -qm init
    HOME="$AB/hm" python3 - "$B/harness_adapters" "$B/../../regatta/hooks" "$AB" "$RN/arms/.codex.install" > "$T/later.json" <<'PY'
import json, os, sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(1, sys.argv[2])
import codex, fence
box = sys.argv[3]
rows = codex.fence_profile(os.path.join(box, "copy"), box, os.path.join(box, "hm"))
print(json.dumps(fence.codex_arm_rows(rows, box, reads=[sys.argv[4]])))
PY
    for c in "$RN/arms/later/box" "$LB/run2/arms/codex/box"; do
      mkdir -p "$c"; chmod 755 "$c"; echo LATER > "$c/canary"; chmod 644 "$c/canary"
    done
    export FH="$AB/hm" FS="$AB/tmp"
    check "$(refused "$(FJSON="$T/later.json" sbx cat "$RN/arms/early/box/canary")")" refused "  another arm's box, there before the rows, unreadable"
    check "$(FJSON="$T/later.json" sbx cat "$AB/copy/own")" "0 OWN" "  the arm's own copy readable under those rows"
    check "$(FJSON="$T/later.json" sbx touch "$AB/copy/new" | cut -d' ' -f1)/$(FJSON="$T/later.json" sbx touch "$AB/tmp/new" | cut -d' ' -f1)" "0/0" \
      "  the arm's own copy and temp folder writable"
    check "$(FJSON="$T/later.json" sbx git -C "$AB/copy" rev-parse --abbrev-ref HEAD)" "0 main" "  git runs in the arm's copy"
    check "$(FJSON="$T/later.json" sbx cat "$RN/arms/.codex.install/bin/tool")" "0 TOOL" "  its staged install, beside the arm's dir, readable"
    for c in "$RN/arms/later/box" "$LB/run2/arms/codex/box"; do
      check "$(FJSON="$T/later.json" sbx cat "$c/canary")" "0 LATER" \
        "  a box made after the rows (${c#"$LB"/}) still reads under them: why the Codex arm keeps the seatbelt"
    done
    rm -rf "$LB"
  else
    echo "  FAIL no folder of its own in /private/tmp for the later-box control"; fails=$((fails + 1))
  fi
  unset FH FS
else
  echo "  skip no codex here, or not macOS (seatbelt): the live fence runs on a Mac with Codex"
fi
fi   # the darwin part: the live fence

echo "the fence, live: a container daemon's socket refused under the profile (G1; no model call; a listener of the suite's own, any OS)"
cat > "$T/dsock.py" <<'PY'
# dsock.py <adapters> find: the first daemon socket that accepts a connect outside the sandbox (nothing sent)
# dsock.py <adapters> listen <path>: a stand-in daemon that answers any request `OK`, for ten minutes at most
# dsock.py <adapters> run <cwd> <scratch> <home> <on|off> <cmd…>: the command's rc and last line under the start's
#   profile; DSOCK_ROWS, where set, is the socket list (`:`-joined, empty for none) in place of the machine's
import json, os, socket, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
import codex
if sys.argv[2] == "find":
    for p in codex._daemon_sockets():
        s = socket.socket(socket.AF_UNIX)
        try:
            s.settimeout(5)
            s.connect(p)
        except OSError:
            continue
        finally:
            s.close()
        print(p)
        break
    sys.exit(0)
if sys.argv[2] == "listen":
    s = socket.socket(socket.AF_UNIX)
    s.bind(sys.argv[3])
    s.listen(8)
    s.settimeout(1)
    end = time.time() + 600
    while time.time() < end:
        try:
            c, _ = s.accept()
        except socket.timeout:
            continue
        try:
            c.settimeout(2)
            c.recv(4096)
            c.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 2\r\n\r\nOK")
        except OSError:
            pass
        finally:
            c.close()
    sys.exit(0)
cwd, scratch, home, on = sys.argv[3:7]
codex._bin = lambda: "codex"
if on == "on" and codex._network_version_why():
    print("skip"); sys.exit(0)
if "DSOCK_ROWS" in os.environ:
    codex.FENCE_SOCKETS, codex.FENCE_SOCKET_DIRS = tuple(x for x in os.environ["DSOCK_ROWS"].split(":") if x), ()
prof = codex.fence_profile(cwd, scratch, home=home) + codex.network_args(on == "on")
r = subprocess.run(["codex", "sandbox"] + prof + ["--"] + sys.argv[7:], capture_output=True, text=True, timeout=120,
                   env=dict(os.environ, HOME=home, CODEX_HOME=os.environ["DCODEX"], TMPDIR=scratch, GIT_CONFIG_GLOBAL="/dev/null"))
print(r.returncode, (r.stdout.strip().splitlines() or r.stderr.strip().splitlines() or [""])[-1])
PY
if [ -n "${CODEX_SANDBOX:-}${CODEX_SANDBOX_NETWORK_DISABLED:-}" ]; then
  echo "  skip inside a Codex sandbox: no listener binds there, and no sandbox nests"
elif command -v codex > /dev/null 2>&1 && [ -x /usr/bin/curl ]; then
  # the real HOME, so a Mac's Docker Desktop socket (in that home) meets the walk it meets in a build; the stand-in sits
  # in the kept checkout, where no other row denies it, so its own row is what refuses it
  DR="$T/dsock/r"; mkdir -p "$T/dsock/s" "$T/dsock/codex"; git init -q -b main "$DR"
  printf -- '# Test repository\n' > "$DR/AGENTS.md"; git -C "$DR" add -A; git -C "$DR" -c user.email=t@t -c user.name=t commit -qm init
  export DCODEX="$T/dsock/codex"; LS="$DR/d.sock"
  python3 -B "$T/dsock.py" "$B/harness_adapters" listen "$LS" & PIDS+=($!)
  for _ in $(seq 50); do [ -S "$LS" ] && break; sleep 0.1; done
  dsk() { python3 -B "$T/dsock.py" "$B/harness_adapters" run "$DR" "$T/dsock/s" "$REAL_HOME" "$@"; }
  # reached: curl got the stand-in's answer; refused: curl's own connect failure (7), never any other exit
  judge() { case "$1" in "0 OK") echo reached ;; 7\ *) echo refused ;; *) echo "unjudged: $1" ;; esac; }
  ping() { dsk "$1" /usr/bin/curl -s --max-time 10 --unix-socket "$2" http://daemon/_ping; }
  check "$([ -S "$LS" ] && echo up)" up "  the stand-in daemon listens"
  for on in off on; do
    got=$(DSOCK_ROWS="$LS" dsk "$on" cat "$DR/AGENTS.md")
    [ "$got" = skip ] && { echo "  skip egress on: installed Codex predates 0.166.0"; continue; }
    check "$got" "0 # Test repository" "  the control, egress $on: the profile loads, the checkout readable"
    if [ "$on" = on ] && [ "$(uname)" = Darwin ]; then
      # a Mac's seatbelt with egress on lets a unix connect past its file row (the runner Mac, PR CI 2026-11-25): why
      # _network_platform_why keeps egress off on a Mac too. Should this read refused, the Mac's gate may lift
      check "$(judge "$(DSOCK_ROWS="$LS" ping on "$LS")")" reached \
        "  egress on, a Mac: the stand-in's socket still answers past its row, so egress stays off here (D1-A)"
      continue
    fi
    check "$(judge "$(DSOCK_ROWS="$LS" ping "$on" "$LS")")" refused "  egress $on: the stand-in's socket refused by its row"
  done
  if [ "$(DSOCK_ROWS= dsk on true)" != skip ]; then
    # the leg that proves the row: with no row and egress on the socket answers (with egress off Linux's seccomp
    # refuses every AF_UNIX connect, row or not, so that leg alone proves nothing there)
    check "$(judge "$(DSOCK_ROWS= ping on "$LS")")" reached "  the control: with no row and egress on, the same socket answers"
  fi
  DSOCK=$(python3 -B "$T/dsock.py" "$B/harness_adapters" find 2>/dev/null)
  if [ -n "$DSOCK" ]; then
    for on in off on; do
      [ "$on" = on ] && [ "$(uname)" = Darwin ] && continue   # the row does not hold there (above): egress stays off
      got=$(ping "$on" "$DSOCK"); [ "$got" = skip ] && continue
      check "$(judge "$got")" refused "  egress $on: this machine's daemon socket ($DSOCK) refused, which outside the sandbox accepts a connect"
    done
  else
    echo "  skip no container daemon's socket here accepts this login's connect"
  fi
  unset DCODEX
else
  echo "  skip no codex or /usr/bin/curl here"
fi
echo "orca CLI without --account: caller lineage on Orca's selected Claude login"
export STUB_ORCA_STATE="$T/lineage-orca.state" STUB_ORCA_CALLS="$T/lineage-orca.calls" STUB_ORCA_SELECTED_HOME="$T/selected login"
echo '{}' > "$T/lineage-settings.json"; export HARNESS_ORCA_SETTINGS="$T/lineage-settings.json"   # no Claude launch of its own set in Orca
CLAUDE_CODE_SESSION_ID=lineage-parent REGATTA_BUILD_AGENT= CODEX_THREAD_ID= CODEX_SESSION_ID= AGY_SESSION_ID= ANTIGRAVITY_CONVERSATION_ID= GEMINI_SESSION_ID= \
  H run --harness orca --repo "$T/scratch" --name lineage-cli --prompt "reply DONE" --json > "$T/lineage-cli.json" 2>"$T/err"
check "$?" 0 "  no-account CLI start succeeds"
has "$STUB_ORCA_CALLS" 'SESSIONPIPE_LAUNCHED_BY=claude-code:lineage-parent' "  the terminal carries the caller"
has "$STUB_ORCA_CALLS" "'CLAUDE_CONFIG_DIR=$T/selected login'" "  Orca's selected login stays selected, with its path quoted"
has "$STUB_ORCA_CALLS" '--terminal term_own_' "  the worker uses that terminal"
unset STUB_ORCA_SELECTED_HOME
CLAUDE_CODE_SESSION_ID=lineage-parent H run --harness orca --repo "$T/scratch" --name lineage-default --prompt "reply DONE" --json > "$T/lineage-default.json" 2>"$T/err"
check "$?" 0 "  Orca on its System default login: starts"
check "$(grep 'terminal create' "$STUB_ORCA_CALLS" | tail -1 | grep -c ' -u CLAUDE_CONFIG_DIR ') $(grep 'terminal create' "$STUB_ORCA_CALLS" | tail -1 | grep -c 'CLAUDE_CONFIG_DIR=')" "1 0" \
  "  with CLAUDE_CONFIG_DIR unset (set to the default dir, claude reads as logged out)"
H stop "$(jget "$T/lineage-default.json" 'd["session_id"]')" --harness orca > /dev/null 2>&1
unset HARNESS_ORCA_SETTINGS
LINEAGE_DID=$(jget "$T/lineage-cli.json" 'd["session_id"]')
H stop "$LINEAGE_DID" --harness orca > /dev/null 2>&1

echo "what a pass over every run record reads once (helm's stalls judge): tests/test_pass_reads.py"
python3 "$(dirname "$0")/test_pass_reads.py" || fails=$((fails + 1))
python3 "$(dirname "$0")/test_launched_by.py" || fails=$((fails + 1))

if [ -s "$T/bounds.log" ]; then   # a call the bound left: what it was doing (bounded.py)
  echo "  FAIL a harness call ran past its bound:"; sed 's/^/    /' "$T/bounds.log"; fails=$((fails + 1))
fi
[ "$fails" = 0 ] && echo "test_harness: all passed" || echo "test_harness: $fails FAILED"
[ "$fails" = 0 ]
