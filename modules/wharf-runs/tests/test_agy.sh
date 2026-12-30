#!/usr/bin/env bash
# The agy road (agy-road, 2026-11-04): harness's agy adapter against a stand-in agy that checks the arguments the
# real CLI takes (the branch's probes of agy 1.4.2: the stream-json flags, --mode, --sandbox, --log-file, -p= last,
# the prompt as one NDJSON line on stdin) and exits 2 on any other, as agy's usage error does; the vendor fence on a
# confidential repo; dispatch-queue's `agy` need and `--harness` flag; dispatch-rc's count; dispatch's own refusals.
# Portable (Linux and macOS): no launchd, no real agy, no network.
#   bash modules/wharf-runs/tests/test_agy.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED DISPATCH_DEPTH DISPATCH_MAX_DEPTH \
      CLAUDE_CODE_SESSION_ID CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDECODE CLAUDE_CONFIG_DIR GEMINI_CLI_HOME \
      HARNESS_DISPATCHED DISPATCH_HOST PLAN_HARNESS
for v in $(env | sed -n 's/^\(DISPATCH_[A-Z_]*\)=.*/\1/p'); do unset "$v"; done
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); T=$(cd "$T" && pwd -P)
trap 'kill $(cat "$T/agy.pids" 2>/dev/null) 2>/dev/null; rm -rf "$T"' EXIT
fails=0
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: has [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
export HOME="$T/home" HARNESS_HOST=laptop
HD="$T/home"
mkdir -p "$HD/Library/Logs/claude-weekly/run-seed-runs" "$HD/.gemini/config"
# git's identity: a moved HOME drops the caller's (AGENTS.md's trap)
printf '[user]\n\tname = t\n\temail = acct-t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"
export GIT_CONFIG_GLOBAL="$T/gitconfig"
# The waits are deadlines a run that starts never meets, each ended early by what it waits for: shortened to 10, 5
# and 2 s, a loaded runner's start outran them (check-linux run 47677536405: "a run asked xhigh on
# gemini-4-hydrogen-xhigh starts" exited 1 while its stand-in had been called; ci-solid's fix round)
export HARNESS_AGY="$T/bin/agy" STUB_AGY_CALLS="$T/agy.calls" STUB_AGY_PIDS="$T/agy.pids" HARNESS_RUNS_DIR="$T/hruns" \
       HARNESS_DISPATCH="$T/dispatch" HARNESS_ACCOUNT="$T/account" STUB_ACCOUNT_CALLS="$T/account.calls" \
       REGATTA_RUN_RECORDS="$T/run-records" HARNESS_START_WAIT=30 HARNESS_AGY_INIT_WAIT=30 HARNESS_AGY_WHO_WAIT=10 DISPATCH_RC_VENDORS=1
mkdir -p "$T/bin"
# Linux: an agy run starts only as a builder user walled off from its owner (D1-B; the adapter's builder_wall, the
# harness road's since agy-linux-host). This uid stands as one: its receipt names `nobody`, another uid whose home it
# cannot reach. Kept off the shared config dir, where a receipt would make dispatch-rc read this host as a builder's.
printf '{"owner": "nobody"}\n' > "$T/receipt"; export HARNESS_AGY_RECEIPT="$T/receipt"

# agy, as the branch's probes saw 1.4.2: every flag the adapter passes, each value checked; anything else is
# agy's usage error (exit 2). The prompt arrives on stdin as one `user` event, after `init`.
cat > "$T/bin/agy" <<'PY'
#!/usr/bin/env python3
import json, os, signal, sys, time
a = sys.argv[1:]
open(os.environ["STUB_AGY_CALLS"], "a").write(json.dumps({"argv": a, "cwd": os.getcwd(),
    "env": {k: os.environ.get(k) for k in ("CLAUDECODE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SESSION_ID", "PLAN_HARNESS",
                                           "REGATTA_UNATTENDED", "HARNESS_DISPATCHED", "KEEL_CHROME", "CHROME",
                                           "REGATTA_RENDER_DIR", "TMPDIR")},
    "gh": [os.environ.get("GH_TOKEN"), os.environ["PATH"].split(":")[0]], "pid": os.getpid()}) + "\n")
if a == ["--help"]:
    print("Usage: agy [options]\n  --input-format\n  --output-format\n  --mode\n  --log-file\n  --add-dir\n  --model\n  --effort\n  --conversation"
          + ("" if os.environ.get("STUB_AGY_NOSANDBOX") else "\n  --sandbox") + "\n  -p, --print")
    sys.exit(0)
if (len(a) == 6 and a[0] == "--log-file" and a[2:] == ["-p", "/quota", "--output-format", "json"]) \
        or a == ["-p", "/quota", "--output-format", "json"]:
    if a[0] == "--log-file":
        who = os.environ.get("STUB_AGY_EMAIL", "acct-a")
        fmt = 'Headless auth: authenticated as "%s"\n' if os.environ.get("STUB_AGY_AUTH_HEADLESS") else "OAuth: authenticated successfully as %s\n"
        open(a[1], "a").write(fmt % who)
    rfw = float(os.environ.get("STUB_AGY_WEEK_RF") or 0.85)
    print(json.dumps({"status": "completed", "command": {"name": "quota", "data": {
        "description": "Google AI Ultra",
        "groups": [{"name": "Gemini Models", "buckets": [
            {"id": "g5", "name": "Five Hour Limit Remaining", "window": "5h", "disabled": False,
             "remaining_fraction": 0.9, "reset_time": "2036-01-01T05:00:00Z"},
            {"id": "gw", "name": "Weekly Limit Remaining", "window": "168h", "disabled": False,
             "remaining_fraction": rfw, "reset_time": "2036-01-05T00:00:00Z"}]}]}}}))
    sys.exit(0)
VALUED = {"--input-format": ("stream-json",), "--output-format": ("stream-json",), "--mode": ("accept-edits", "auto"),
          "--log-file": None, "--add-dir": None, "--model": None, "--effort": None, "--conversation": None,
          "--print-timeout": ("0",)}
seen, log, i = set(), None, 0
while i < len(a):
    f = a[i]
    if f == "-p=":
        if i != len(a) - 1:
            print("usage: -p= must come last here", file=sys.stderr); sys.exit(2)
        seen.add(f); break
    if f in ("--sandbox", "--dangerously-skip-permissions"):
        seen.add(f); i += 1; continue
    if f not in VALUED or i + 1 >= len(a) or (VALUED[f] and a[i + 1] not in VALUED[f]):
        print("usage: unknown or malformed flag %r" % f, file=sys.stderr); sys.exit(2)
    if f == "--add-dir" and not os.path.isdir(a[i + 1]):
        print("Failed to resolve add-dir path %r" % a[i + 1], file=sys.stderr); sys.exit(2)
    if f == "--log-file":
        log = a[i + 1]
    seen.add(f); i += 2
# a pass (harness --mode pass) runs with no --mode and no --sandbox, on skip-permissions: AGY_USE's pass column
passed = "--mode" not in seen and "--sandbox" not in seen and "--dangerously-skip-permissions" in seen
for need in ("--input-format", "--output-format", "--log-file", "-p=") + (() if passed else ("--sandbox",)):
    if need not in seen:
        print("usage: %s missing" % need, file=sys.stderr); sys.exit(2)
open(os.environ["STUB_AGY_PIDS"], "a").write("%d\n" % os.getpid())
who = os.environ.get("STUB_AGY_EMAIL", "acct-a")
fmt = 'Headless auth: authenticated as "%s"\n' if os.environ.get("STUB_AGY_AUTH_HEADLESS") else "OAuth: authenticated successfully as %s\n"
open(log, "a").write(fmt % who)
open(log, "a").write(("Terminal sandbox unavailable: AppArmor restricts unprivileged user namespaces\n"
                      if os.environ.get("STUB_AGY_UNAVAILABLE") else "")
                     + ("Print mode: enabling terminal sandbox for this session\n" if "--sandbox" in seen else ""))
def out(e):
    print(json.dumps(e), flush=True)
if "--mode" not in seen and not passed:   # the empty-stdin Linux sandbox pre-flight, no model request
    assert "--dangerously-skip-permissions" in seen and "--print-timeout" in seen
    out({"event":"init","conversation_id":"probe"})
    assert not sys.stdin.read()
    sys.exit(0)
if os.environ.get("STUB_AGY_NOINIT"):
    time.sleep(30); sys.exit(0)
conv = os.environ.get("STUB_AGY_CONV", "conv-0001abcd")
time.sleep(float(os.environ.get("STUB_AGY_INIT_DELAY") or 0))   # a slow start: its pid recorded, no init yet
out({"event": "init", "conversation_id": conv, "model": "gemini-x", "cwd": os.getcwd(), "permission_mode": a[a.index("--mode") + 1] if "--mode" in a else "bypass"})
line = sys.stdin.readline()
try:
    e = json.loads(line)
    assert e["event"] == "user" and e["message"]["role"] == "user" and isinstance(e["message"]["content"], str)
except Exception:
    print('stream input message is missing the "event" field', file=sys.stderr); sys.exit(2)
open(os.environ["STUB_AGY_CALLS"] + ".prompt", "a").write(e["message"]["content"] + "\n--\n")
def term(*_):
    out({"event": "result", "result": {"status": "ERROR", "error": "interrupted", "num_turns": 1}}); sys.exit(1)
signal.signal(signal.SIGTERM, signal.SIG_IGN if os.environ.get("STUB_AGY_IGNORE_TERM") else term)
if os.environ.get("STUB_AGY_CHILD"):   # a shell agy left behind, in agy's own process group
    import subprocess
    # STUB_AGY_CHILD_DEAF: the leftover ignores TERM (the landing review, 2026-12-19: only KILL ends it)
    leftover = (["sh", "-c", "trap '' TERM; exec sleep 60"] if os.environ.get("STUB_AGY_CHILD_DEAF")
                else ["sleep", "60"])
    open(os.environ["STUB_AGY_CHILD"], "w").write("%d\n" % subprocess.Popen(leftover).pid)
if os.environ.get("STUB_AGY_EDIT"):
    open(os.path.join(os.getcwd(), "agy-edit.txt"), "w").write("an edit\n")
if os.environ.get("STUB_AGY_RENDER") and os.environ.get("KEEL_CHROME"):
    import subprocess
    open(os.path.join(os.getcwd(), "agy-page.html"), "w").write("<p>agy-relay</p>\n")
    rr = subprocess.run([os.environ["KEEL_CHROME"], "--headless=new", "--screenshot=agy-shot.png", "agy-page.html"],
                        capture_output=True, text=True)
    assert rr.returncode == 0, rr.stderr
time.sleep(float(os.environ.get("STUB_AGY_SLEEP") or 0))
if os.environ.get("STUB_AGY_BADBYTE"):
    sys.stdout.flush(); sys.stdout.buffer.write(b"\xff\xfe not utf-8\n"); sys.stdout.buffer.flush()
out({"event": "step_update", "step_update": {"step_type": "agent_response", "state": "ACTIVE", "text_delta": "done: "}})
out({"event": "step_update", "step_update": {"step_type": "agent_response", "state": "DONE", "text_delta": "the brief"}})
out({"event": "result", "result": {"status": "SUCCESS", "response": "done: the brief", "num_turns": 1,
                                   "usage": {"input_tokens": 3}, "denied_actions": []}})
sys.exit(0)
PY
chmod +x "$T/bin/agy"
# bin/account's pick: checks the arguments a pick takes, names an Antigravity login, and says whether it owns the repo
cat > "$T/account" <<'PY'
#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
open(os.environ["STUB_ACCOUNT_CALLS"], "a").write(" ".join(a) + "\n")
if a[:1] != ["pick"] or "--provider" not in a or "--repo" not in a or "--json" not in a:
    print("account: usage", file=sys.stderr); sys.exit(2)
if a[a.index("--provider") + 1] not in ("claude", "codex", "antigravity"):
    print("account: --provider takes claude, codex or antigravity", file=sys.stderr); sys.exit(2)
if os.environ.get("STUB_PICK_NONE"):
    print(json.dumps({"account": None, "skipped": [["agy-x", "denied repo"]]})); sys.exit(3)
d = {"account": "agy-x", "provider": a[a.index("--provider") + 1], "skipped": [], "owns": bool(os.environ.get("STUB_OWNS"))}
if "--cached" not in a and os.environ.get("STUB_LIVE_UNOWNED"):
    d["owns"] = False   # the live pick named a row the cached one (the fence's) did not
if os.environ.get("STUB_PICK_EMAIL"):
    d["email"] = os.environ["STUB_PICK_EMAIL"]
print(json.dumps(d))
PY
chmod +x "$T/account"
printf '#!/bin/sh\n[ "$1" = --slots ] && { echo "${STUB_SLOTS:-0 4}"; exit 0; }\nexit 2\n' > "$T/dispatch"; chmod +x "$T/dispatch"
# vendor-hooks' real plan_ag entry: agybuild.guards() and dispatch-queue's agy_here() require exact equality
guards() {   # enabled unless $1 is off; $1 gone names a hook not there
  python3 - "$B/../../lighthouse/bin/vendor-hooks" "$HD/.gemini/config/hooks.json" "${1:-}" "$T/gone/lighthouse/hooks/vendor_hook.py" <<'PY'
import importlib.machinery, json, sys
vh = importlib.machinery.SourceFileLoader("vh", sys.argv[1]).load_module()
cfg = vh.plan_ag({})[0]
if sys.argv[3] == "off":
    cfg["regatta"]["enabled"] = False
elif sys.argv[3] == "gone":
    h = cfg["regatta"]["PreToolUse"][0]["hooks"][0]
    h["command"] = h["command"].replace(str(vh.adapter()), sys.argv[4])
open(sys.argv[2], "w").write(json.dumps(cfg) + "\n")
PY
}
guards
mkrepo() {   # DIR CONTRACT: a repo, and its worktree DIR/.claude/worktrees/w on a claude/* branch
  mkdir -p "$(dirname "$1")"; git init -q -b main "$1"; printf -- '%s\n' "$2" > "$1/AGENTS.md"
  git -C "$1" add AGENTS.md; git -C "$1" commit -qm init
  git -C "$1" worktree add -q -b claude/laptop/2026-11-04-w "$1/.claude/worktrees/w"
}
H() { python3 "$B/harness" "$@"; }
rec_of() { ls "$T/hruns"/agy-*-"$1"-*.json 2>/dev/null | head -1; }
ended() {   # NAME: wait for the run's record to say ended (the wrapper writes it), then its state through harness
  local i r; for i in $(seq 1 100); do r=$(rec_of "$1"); [ -n "$r" ] && grep -q '"ended"' "$r" && break; sleep 0.2; done
  H status "$1" --harness agy --json 2>/dev/null | python3 -c 'import json, sys; print(json.load(sys.stdin).get("state"))'
}
jget() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1]))
for k in sys.argv[2].split("."):
    d = d.get(k) if isinstance(d, dict) else None
print(d)' "$@"; }

mkrepo "$T/projects/site" "# Test repository"
WT="$T/projects/site/.claude/worktrees/w"
echo "read the brief at $WT/docs/handoff/x.md and do what it says" > "$T/prompt"

echo "run: agy under the wrapper, recorded, ended (the stand-in checks agy's arguments)"
: > "$STUB_AGY_CALLS"; : > "$STUB_ACCOUNT_CALLS"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=sess-parent H run --harness agy --cwd "$WT" --prompt-file "$T/prompt" --name t1 --json > "$T/out" 2>"$T/err"
check "$?" 0 "a run in a claude/* worktree starts"
check "$(jget "$T/out" harness)/$(jget "$T/out" account)" "agy/agy-x" "  its record: harness agy, the login account pick named"
check "$(ended t1)" "completed" "  and ends completed"
R=$(rec_of t1)
check "$(jget "$R" last_message)" "done: the brief" "  the reply kept"
check "$(jget "$R" thread)/$(jget "$R" mode)/$(jget "$R" sandbox)" "conv-0001abcd/accept-edits/True" "  agy's conversation id, mode accept-edits, the sandbox on"
has "$STUB_AGY_CALLS.prompt" "read the brief at $WT/docs/handoff/x.md" "  the prompt went in on stdin, as one user event"
python3 - "$STUB_AGY_CALLS" "$WT" > "$T/argv" <<'PY'
import json, sys
calls = [json.loads(l) for l in open(sys.argv[1])]
run = [c for c in calls if c["argv"] != ["--help"]][-1]
a = run["argv"]
adds = [a[i + 1] for i in range(len(a) - 1) if a[i] == "--add-dir"]
print(" ".join(a[:7]), a[-1], run["cwd"] == sys.argv[2], adds == [], json.dumps(run["env"], sort_keys=True))
PY
has "$T/argv" "--input-format stream-json --output-format stream-json --mode accept-edits --sandbox -p= True True" "  argv: stream-json both ways, accept-edits, --sandbox, no --add-dir, -p= last, in the worktree"
has "$T/argv" '"CLAUDECODE": null, "CLAUDE_CODE_SESSION_ID": null, "CLAUDE_CONFIG_DIR": null' "  no Claude Code variable reaches agy"
has "$T/argv" '"PLAN_HARNESS": "agy"' "  PLAN_HARNESS says agy"
has "$STUB_ACCOUNT_CALLS" "pick --provider antigravity --repo $T/projects/site --json" "  the login is account pick's, provider antigravity, for the checkout the fence judged"
# vendor-github-parity-redo S6: the gate first on the turn's PATH, the no-token value, a remote-only record of its process
python3 - "$STUB_AGY_CALLS" "$T/run-records" "$WT" "$B/../../wharf/gate" "$R" > "$T/gh" 2>&1 <<'PY'
import json, os, sys
run = [c for c in map(json.loads, open(sys.argv[1])) if "--mode" in c["argv"]][-1]
rec = json.load(open("%s/%d.json" % (sys.argv[2], run["pid"])))
facts = json.load(open(sys.argv[5]))["gh_start"]
print(run["gh"][0], os.path.realpath(run["gh"][1]) == os.path.realpath(sys.argv[4]))
print(rec["remote_only"], rec["session"], rec["folders"] == [sys.argv[3]], list(rec["keys"].values()) == [facts["key"]],
      rec["own"] == [facts["own"]] if facts["own"] else rec["own_unknown"])
PY
check "$(cat "$T/gh")" "gh-gate True
True True True True True" "  its gh is the gate's: first on PATH, the no-token value, its process stamped remote-only with the start's facts"
python3 "$(dirname "$0")/test_ghgate.py" > "$T/ghgate" 2>&1; check "$?" 0 "  lib/ghgate.py (test_ghgate.py)"
[ "$(tail -1 "$T/ghgate")" = OK ] || cat "$T/ghgate"
echo "GitHub relay core (S15)"
python3 "$(dirname "$0")/test_ghrelay.py" > "$T/ghrelay" 2>&1; check "$?" 0 "  bin/ghrelay.py (test_ghrelay.py)"
[ "$(tail -1 "$T/ghrelay")" = OK ] || cat "$T/ghrelay"
H list --harness agy --json > "$T/list" 2>/dev/null; check "$(python3 -c 'import json, sys; print(len(json.load(open(sys.argv[1]))))' "$T/list")" "0" "  an ended run is in no list"

echo "stop: a live run is listed, then ended by harness stop"
STUB_AGY_SLEEP=30 STUB_AGY_CONV=conv-0002stop H run --harness agy --cwd "$WT" --prompt x --name t2 --json > /dev/null 2>&1
check "$?" 0 "a long run starts"
H list --harness agy --json > "$T/list" 2>/dev/null
check "$(python3 -c 'import json, sys; print([r["state"] for r in json.load(open(sys.argv[1]))])' "$T/list")" "['working']" "  listed as working"
H stop conv-0002stop --harness agy --json > "$T/stop" 2>"$T/err"; check "$?" 0 "harness stop ends it"
check "$(ended t2)" "canceled" "  canceled"

echo "the login: an e-mail the pick names must be agy's own"
STUB_PICK_EMAIL=acct-b H run --harness agy --cwd "$WT" --prompt x --name t3 > /dev/null 2>"$T/err"; check "$?" 2 "agy signed in as another login: refused"
has "$T/err" "the native agy login is acct-a, not acct-b" "  naming both"
check "$(grep -c 'content' "$STUB_AGY_CALLS.prompt" 2>/dev/null || true)/$(grep -cx -- '--' "$STUB_AGY_CALLS.prompt")" "0/2" "  nothing sent (two prompts from the runs before, none from this one)"
STUB_PICK_EMAIL=acct-a H run --harness agy --cwd "$WT" --prompt x --name t4 > /dev/null 2>&1; check "$?" 0 "  the same login: the run starts"
ended t4 > /dev/null

echo "effort: a model whose name fixes its level is never sent a higher --effort (agy 1.5.5 refuses it)"
: > "$STUB_AGY_CALLS"
STUB_AGY_CONV=conv-0004eff H run --harness agy --cwd "$WT" --prompt x --name t4e --model gemini-4-argon-high --effort xhigh > /dev/null 2>"$T/err"
check "$?" 0 "a run asked xhigh on gemini-4-argon-high starts"
ended t4e > /dev/null
python3 -c 'import json, sys
run = [json.loads(l)["argv"] for l in open(sys.argv[1]) if "--model" in l][-1]
print(run[run.index("--model") + 1], run[run.index("--effort") + 1])' "$STUB_AGY_CALLS" > "$T/argv"
has "$T/argv" "gemini-4-argon-high high" "  sent --effort high, the name's own level"
check "$(jget "$(rec_of t4e)" effort)/$(jget "$(rec_of t4e)" effort_run)" "xhigh/high" "  its record: xhigh asked, high run"
H status t4e --harness agy --json 2>/dev/null | python3 -c 'import json, sys; d = json.load(sys.stdin)
print("%s/%s" % (d.get("effort"), d["native"].get("requested_effort")))' > "$T/st"
has "$T/st" "high/xhigh" "  harness status says high run, xhigh asked (native)"
R4a=$(rec_of t4e)
# bounded (macOS has no timeout(1)): a resume that hangs fails this case, never the suite's job
STUB_AGY_CONV=conv-0004eff python3 -c 'import subprocess, sys
try:
    sys.exit(subprocess.run(sys.argv[1:], timeout=120).returncode)
except subprocess.TimeoutExpired:
    sys.exit("resume hung")' python3 "$B/harness" resume conv-0004eff --harness agy --prompt y > /dev/null 2>"$T/err"
check "$?" 0 "  a resume of it with no --effort starts"
for _ in $(seq 1 100); do [ "$(ls "$T/hruns"/agy-*-t4e-*.json 2>/dev/null | wc -l)" -ge 2 ] && break; sleep 0.1; done
R4=$(ls "$T/hruns"/agy-*-t4e-*.json | grep -vxF "$R4a" | head -1)
check "$(jget "$R4" gh_start)" "$(jget "$R4a" gh_start)" "  its gh facts are the first turn's, never read again"
for _ in $(seq 1 100); do [ "$(jget "$R4" ended)" != None ] && break; sleep 0.1; done
check "$(jget "$R4" effort)/$(jget "$R4" effort_run)" "xhigh/high" "  the resumed run keeps the asked xhigh, run high (never the run effort read as asked)"

echo "effort: on Neon and Hydrogen an asked xhigh picks the -xhigh id (google-models S3, G4), never -high beside --effort xhigh"
: > "$STUB_AGY_CALLS"
STUB_AGY_CONV=conv-0004neo H run --harness agy --cwd "$WT" --prompt x --name t4n --model gemini-4-neon-high --effort xhigh > /dev/null 2>"$T/err"
check "$?" 0 "a run asked xhigh on gemini-4-neon-high starts"
ended t4n > /dev/null
python3 -c 'import json, sys
run = [json.loads(l)["argv"] for l in open(sys.argv[1]) if "--model" in l][-1]
print(run[run.index("--model") + 1], run[run.index("--effort") + 1])' "$STUB_AGY_CALLS" > "$T/argv"
has "$T/argv" "gemini-4-neon-xhigh xhigh" "  sent gemini-4-neon-xhigh at --effort xhigh: the level the gate planned"
check "$(jget "$(rec_of t4n)" effort)/$(jget "$(rec_of t4n)" effort_run)" "xhigh/xhigh" "  its record: xhigh asked, xhigh run"

echo "effort: Hydrogen and Neon xhigh ids run at --effort xhigh, whatever effort the turn asks"
for family in hydrogen neon; do
for asked in xhigh high; do
  : > "$STUB_AGY_CALLS"
  STUB_AGY_CONV=conv-0004-$family-x$asked H run --harness agy --cwd "$WT" --prompt x --name t4-$family-x$asked --model gemini-4-$family-xhigh --effort $asked > /dev/null 2>"$T/err"
  check "$?" 0 "a run asked $asked on gemini-4-$family-xhigh starts"
  ended t4-$family-x$asked > /dev/null
  python3 -c 'import json, sys
run = [json.loads(l)["argv"] for l in open(sys.argv[1]) if "--model" in l][-1]
print(run[run.index("--model") + 1], run[run.index("--effort") + 1])' "$STUB_AGY_CALLS" > "$T/argv"
  check "$(cat "$T/argv")" "gemini-4-$family-xhigh xhigh" "  sent gemini-4-$family-xhigh at --effort xhigh, never high beside it"
  check "$(jget "$(rec_of t4-$family-x$asked)" effort_run)" "xhigh" "  its record: run xhigh"
done
done

echo "refused before agy runs (exit 2)"
: > "$STUB_AGY_CALLS"
H run --harness agy --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "the primary checkout: refused"
has "$T/err" "not a claude/* branch" "  (it is on main)"
git -C "$T/projects/site" worktree add -q -b claude/laptop/2026-11-04-out "$T/out-wt"
H run --harness agy --cwd "$T/out-wt" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "a worktree outside .claude/worktrees/: refused"
guards off
H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "the guards entry disabled: refused"
has "$T/err" "disabled" "  saying so"
rm -f "$HD/.gemini/config/hooks.json"
H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "no hooks.json: refused"
has "$T/err" "vendor-hooks apply" "  naming the fix"
guards
# the harness road's wall on Linux (agy-linux-host): the vendor road's rule, before any login is asked or agy started
if [ "$(uname -s)" = Linux ]; then
  : > "$STUB_AGY_CALLS"; : > "$STUB_ACCOUNT_CALLS"
  HARNESS_AGY_RECEIPT="$T/no-receipt" H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"
  check "$?" 2 "Linux: no builder receipt here (the node's own user): refused"
  has "$T/err" "no agy builder user here: on Linux an agy build runs only as a builder user" "  naming D1-B's wall"
  printf '{"owner": "%s"}\n' "$(id -un)" > "$T/receipt-me"
  HARNESS_AGY_RECEIPT="$T/receipt-me" H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"
  check "$?" 2 "Linux: a receipt naming this user itself: refused"; has "$T/err" "never a builder (D1-B)" "  saying so"
  if [ -n "$(getent passwd bin 2>/dev/null)" ] && [ -r "$(getent passwd bin | cut -d: -f6)" ]; then
    printf '{"owner": "bin"}\n' > "$T/receipt-open"
    HARNESS_AGY_RECEIPT="$T/receipt-open" H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"
    check "$?" 2 "Linux: an owner whose home this uid reads: refused"; has "$T/err" "can read its owner bin's home" "  saying so"
  else
    echo "  skip an owner home this uid reads: no readable bin home here"
  fi
  check "$(wc -l < "$STUB_AGY_CALLS" | tr -d ' ')" 0 "  agy never started by a refused run"
  check "$(grep -c pick "$STUB_ACCOUNT_CALLS")" 0 "  and no login picked: the wall is judged before the pick (main's order)"
else
  echo "  skip the harness road's Linux wall: this host is $(uname -s) (a Mac's builder is its own host's make)"
fi
guards gone
: > "$STUB_AGY_CALLS"
H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "an entry naming a vendor_hook.py that is gone: refused (vendor-hooks' launcher would allow every call)"
has "$T/err" "$T/gone/lighthouse/hooks/vendor_hook.py, which is gone" "  naming the path"
check "$(grep -c '"-p="' "$STUB_AGY_CALLS")" "0" "  and agy never ran"
guards
STUB_AGY_NOSANDBOX=1 H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "an agy without --sandbox: refused"
python3 -c 'print("x" * 170000)' > "$T/big"
: > "$STUB_ACCOUNT_CALLS"
H run --harness agy --cwd "$WT" --prompt-file "$T/big" > /dev/null 2>"$T/err"; check "$?" 2 "a prompt over the cap: refused"
has "$T/err" "hand agy its brief by path" "  naming the trap"
check "$(grep -c pick "$STUB_ACCOUNT_CALLS")" 0 "  before any login is picked (a live pick may probe for up to 120 s)"
echo bogus > "$T/config/wharf-runs/agy-mode"
H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "an agy-mode that is no mode: refused"
echo auto > "$T/config/wharf-runs/agy-mode"
H run --harness agy --cwd "$WT" --prompt x --name t5 > /dev/null 2>&1; check "$?" 0 "agy-mode auto: the run starts"
ended t5 > /dev/null
has "$STUB_AGY_CALLS" '"--mode", "auto"' "  under --mode auto"
rm -f "$T/config/wharf-runs/agy-mode"; : > "$STUB_AGY_CALLS"
H run --harness agy --runner orca --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "--runner orca: refused"
H run --harness agy --account other --cwd "$WT" --prompt x > /dev/null 2>&1; check "$?" 2 "--account LABEL: refused"
echo site > "$T/config/wharf-runs/public-repos"
H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "a public repo: refused"
has "$T/err" "agy does not run in" "  in the public-repo rule's words"
rm -f "$T/config/wharf-runs/public-repos"
STUB_SLOTS="4 4" H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "the run cap full: refused"
STUB_PICK_NONE=1 H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "no Antigravity login may run it: refused"
has "$T/err" "agy-x: denied repo" "  with the pick's reason"
check "$(grep -vc '"--help"' "$STUB_AGY_CALLS")" "0" "  agy itself never ran for any of them"

echo "pass mode (Evolve's scope pass on agy, 2026-12-18): the primary checkout on main, no --mode, no sandbox, the guards"
: > "$STUB_AGY_CALLS"
H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "a pass in a primary checkout that never opted in to the checkpoint hook: refused (the landing review, 2026-12-19)"
has "$T/err" "never opted in" "  saying so"
printf '{"checkpoint": true}\n' > "$T/projects/site/.claude/workflow.json"; : > "$T/projects/site/.claude/no-workflow"
H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  nor one that carries .claude/no-workflow beside it"; has "$T/err" "no-workflow" "  naming it"
rm -f "$T/projects/site/.claude/no-workflow"
check "$(grep -c '"-p="' "$STUB_AGY_CALLS")" "0" "  agy never ran for those"
: > "$STUB_AGY_CALLS"; : > "$STUB_ACCOUNT_CALLS"
CLAUDE_CONFIG_DIR="$T/claude-seat" STUB_AGY_CONV=conv-0007pass H run --harness agy --mode pass --cwd "$T/projects/site" \
  --prompt "the evolve section" --name tp1 --account agy-x --account-why "test the scope pass login" --json > "$T/out" 2>"$T/err"
check "$?" 0 "a pass in the primary checkout on main starts"
check "$(ended tp1)" "completed" "  and ends completed"
R=$(rec_of tp1)
check "$(jget "$R" mode)/$(jget "$R" sandbox)/$(jget "$R" account)" "pass/False/agy-x" "  its record: mode pass, no sandbox, the login asked"
python3 - "$STUB_AGY_CALLS" "$T/projects/site" > "$T/argv" <<'PY'
import json, sys
run = [json.loads(l) for l in open(sys.argv[1]) if '"-p="' in l][-1]
a = run["argv"]
print(" ".join(a[:7]), "--mode" in a, "--sandbox" in a, a[-1], run["cwd"] == sys.argv[2], run["env"]["CLAUDE_CONFIG_DIR"],
      run["env"]["CLAUDE_CODE_SESSION_ID"])
PY
has "$T/argv" "--input-format stream-json --output-format stream-json --dangerously-skip-permissions --print-timeout 0 False False -p= True $T/claude-seat None" \
  "  argv: AGY_USE's pass column, no --mode, no --sandbox, -p= last, in the primary checkout; the scope's Claude seat kept"
has "$STUB_ACCOUNT_CALLS" "--prefer agy-x" "  --account agy-x is the pick's --prefer"
: > "$STUB_ACCOUNT_CALLS"
STUB_AGY_CONV=conv-0007pick H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x --name tp1b \
  --account agy-y --account-why "test pass login fallback" --json > "$T/out" 2>"$T/err"
check "$?" 0 "  a pick naming another login than --account: starts on the pick's login"
check "$(ended tp1b)" "completed" "  and ends completed"
check "$(jget "$T/out" account)/$(jget "$(rec_of tp1b)" account)" "agy-x/agy-x" "  on account pick's login, not the typed one"
has "$STUB_ACCOUNT_CALLS" "--prefer agy-y" "  still handed --prefer agy-y to account pick"
check "$(grep -c '^harness: --account ' "$T/err")" "1" "  saying so on one line"
has "$T/err" "harness: --account agy-y: account pick names agy-x, not it (no room, or not this repo's): using agy-x" "  naming both and the login used"
: > "$STUB_AGY_CALLS"
H run --harness agy --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "  without --mode pass the primary checkout is still refused"
has "$T/err" "not a claude/* branch" "  by the worktree rule"
git -C "$T/projects/site" checkout -q -b other-branch
H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "  a pass in the primary checkout off its primary branch: refused"
git -C "$T/projects/site" checkout -q main
H run --harness agy --mode pass --cwd "$T/projects/site/.claude" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "  a pass in a subfolder of it: refused"
H run --harness claude-code --mode pass --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "  --mode pass on claude-code: refused"
has "$T/err" "--mode pass is an agy or codex run" "  saying so"
guards off
H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"; check "$?" 2 "  a pass with the guards entry disabled: refused (its one wall)"
guards
check "$(grep -c '"-p="' "$STUB_AGY_CALLS")" "0" "  agy never ran for a refused pass"
# the landing review, 2026-12-18: who may start one, its marker, its deadline, what agy leaves behind
CLAUDE_UNATTENDED=dispatch H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from an unattended caller: refused"; has "$T/err" "an owner-side job" "  as an owner-side job's alone"
DISPATCH_DEPTH=1 H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from a dispatched run: refused"
H run --harness agy --mode pass --cwd "$WT" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  a pass from a claude/* worktree: refused"; has "$T/err" "only from a repo's primary checkout" "  naming the primary checkout"
check "$(grep -c '"-p="' "$STUB_AGY_CALLS")" "0" "  agy never ran for those"
STUB_AGY_SLEEP=30 STUB_AGY_CHILD="$T/pass-child" HARNESS_AGY_KILL_GRACE=1 STUB_AGY_CONV=conv-0008pass \
  H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x --name tp2 --timeout 2 --json > /dev/null 2>"$T/err"
check "$?" 0 "  a pass with --timeout 2 starts"
check "$(ended tp2)" "canceled" "  and is ended past its deadline (canceled, as a stop reads)"
R=$(rec_of tp2)
check "$(jget "$R" timeout)" "2.0" "  its record keeps the deadline"
has "$R" "past its --timeout of 2 s" "  its end saying why"
python3 - "$STUB_AGY_CALLS" > "$T/mark" <<'PY'
import json, sys
print([json.loads(l) for l in open(sys.argv[1]) if '"-p="' in l][-1]["env"]["REGATTA_UNATTENDED"])
PY
check "$(cat "$T/mark")" "weekly-pass" "  its agy carries the unattended marker (the guards' deny lists answer it)"
# gone or a zombie (a container's init may reap nothing, and kill -0 answers for a zombie): ended either way
sleep 1; st=$(ps -o stat= -p "$(cat "$T/pass-child")" 2>/dev/null | tr -d ' ')
case "$st" in ""|Z*) st=ended ;; esac
check "$st" "ended" "  and what agy left in its group ended with it"
# the landing review, 2026-12-19: a leftover that ignores TERM and holds agy's stdout once agy ended by itself
t0=$(date +%s)
STUB_AGY_CHILD="$T/pass-deaf" STUB_AGY_CHILD_DEAF=1 HARNESS_AGY_KILL_GRACE=1 STUB_AGY_CONV=conv-0009pass \
  H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x --name tp3 --json > /dev/null 2>"$T/err"
check "$?" 0 "  a pass whose leftover ignores TERM starts"
check "$(ended tp3)" "completed" "  and ends completed, its group killed"
check "$(( $(date +%s) - t0 < 45 ))" "1" "  well before the leftover's own 60 s"
sleep 1; st=$(ps -o stat= -p "$(cat "$T/pass-deaf")" 2>/dev/null | tr -d ' ')
case "$st" in ""|Z*) st=ended ;; esac
check "$st" "ended" "  and the TERM-deaf leftover ended with it (KILL)"
STUB_AGY_SLEEP=30 STUB_AGY_CHILD="$T/pass-stop" STUB_AGY_CHILD_DEAF=1 HARNESS_AGY_KILL_GRACE=1 STUB_AGY_CONV=conv-0010pass \
  H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x --name tp4 --json > /dev/null 2>"$T/err"
check "$?" 0 "  a long pass starts"
for i in $(seq 1 50); do [ -s "$T/pass-stop" ] && break; sleep 0.2; done
H stop conv-0010pass --harness agy --json > /dev/null 2>"$T/err"; check "$?" 0 "  harness stop ends a pass (TERM to agy's group)"
check "$(ended tp4)" "canceled" "  which reads canceled"
sleep 1; st=$(ps -o stat= -p "$(cat "$T/pass-stop")" 2>/dev/null | tr -d ' ')
case "$st" in ""|Z*) st=ended ;; esac
check "$st" "ended" "  and its TERM-deaf leftover with it"
# the landing review, 2026-12-19: a stop that lands while the pass starts. Its marker, there before agy's init (a
# stop that read no pid yet signals nothing), ends the run before any prompt goes in
n0=$(grep -cx -- '--' "$STUB_AGY_CALLS.prompt" 2>/dev/null || true)
STUB_AGY_INIT_DELAY=3 STUB_AGY_CONV=conv-0011pass HARNESS_AGY_KILL_GRACE=1 \
  H run --harness agy --mode pass --cwd "$T/projects/site" --prompt x --name tp5 --json > /dev/null 2>"$T/err" &
hpid=$!
for i in $(seq 1 100); do r=$(rec_of tp5); [ -n "$r" ] && grep -q '"pid"' "$r" && break; sleep 0.1; done
r=$(rec_of tp5); echo "stopped by harness stop" > "${r%.json}.stop"
wait "$hpid"; rc=$?; case "$rc" in 1|2) rc=stopped ;; esac
check "$rc" "stopped" "  a pass stopped while it starts: its start says it did not start (exit 1 or 2)"
check "$(ended tp5)" "canceled" "  and it reads canceled"
check "$(grep -cx -- '--' "$STUB_AGY_CALLS.prompt" 2>/dev/null || true)" "$n0" "  no prompt went in"
python3 - "$B/harness_adapters/agy.py" "$B/../lib" "$T" > "$T/early" 2>&1 <<'PY'
import json, os, sys, types
sys.path.insert(0, sys.argv[2])   # cq: path-load test harness adapter with core_path
import core_path; core_path.add()
m = types.ModuleType("agy_early"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
class Fail(Exception):
    pass
class Ctx:
    machine = "here"
    def fail(self, why, code):
        raise Fail("%d %s" % (code, why))
path = os.path.join(sys.argv[3], "early-pass.json")
m._save(path, {"mode": "pass", "name": "tp6", "started": __import__("time").time(), "events": path + ".e", "log": path + ".l"})
os.environ["HARNESS_START_WAIT"] = "0.5"
try:
    m.stop(Ctx(), {"native": {"run": path}, "state": "submitted", "session_id": "agy-run-x"})
    print("stop: ok")
except Fail as e:
    print("stop: refused", e)
print("marker:", m._stop_marker(path))
# the wrapper failing mid-pass ends agy's whole group, a TERM-deaf member included, its leader gone or not
import subprocess, signal, time
p = subprocess.Popen(["sh", "-c", "trap '' TERM; sleep 60 & wait"], start_new_session=True)
time.sleep(0.3)
path2 = os.path.join(sys.argv[3], "wrap-fail.json")
m._save(path2, {"mode": "pass", "pid": p.pid, "events": path2 + ".e", "log": path2 + ".l"})
os.environ["HARNESS_AGY_KILL_GRACE"] = "1"
def boom(*a):
    raise OSError(28, "No space left on device")
m._wrap_run = boom
try:
    m._wrap(path2, [], "x", sys.argv[3])
except OSError:
    pass
p.wait(timeout=10)
left = True
for _ in range(30):   # a member killed but not yet reaped by a container's init still answers
    try:
        os.killpg(p.pid, 0)
    except ProcessLookupError:
        left = False
        break
    time.sleep(0.1)
print("group left:", left, m._load(path2).get("status"))
PY
has "$T/early" "stop: ok" "  harness stop of a pass whose pid is not recorded yet: no refusal"
has "$T/early" "marker: stopped by harness stop" "  its marker written for the wrapper to read"
has "$T/early" "group left: False ERROR" "  a wrapper failing mid-pass ends agy's whole group (KILL past TERM), the run ended ERROR"

echo "the wrapper: a byte agy prints that is no UTF-8 neither ends the loop nor loses the end"
STUB_AGY_BADBYTE=1 H run --harness agy --cwd "$WT" --prompt x --name t9 > /dev/null 2>&1; check "$?" 0 "the run starts"
check "$(ended t9)" "completed" "  and ends completed, its end written"

echo "the cap dispatch counted: HARNESS_SLOTS beside HARNESS_DISPATCHED stands for harness's own --slots read"
STUB_SLOTS="4 4" HARNESS_DISPATCHED="$T/disp.json" HARNESS_SLOTS="0 1" H run --harness agy --cwd "$WT" --prompt x --name t10 > /dev/null 2>&1
check "$?" 0 "dispatch's count (0 of 1) is the one judged, not a --slots read that holds its own claim"
ended t10 > /dev/null
STUB_SLOTS="0 4" HARNESS_DISPATCHED="$T/disp.json" HARNESS_SLOTS="1 1" H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "  and a full count still refuses"
has "$T/err" "the next step waits for a run to end" "  in the cap's waiting words"
STUB_SLOTS="4 4" HARNESS_SLOTS="0 1" H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>&1
check "$?" 2 "  HARNESS_SLOTS without HARNESS_DISPATCHED is no count: --slots decides"

echo "the vendor fence: a confidential repo only on a login its tenant owns"
mkrepo "$T/projects/conf" "# Test repository"
printf '{"repos": {}, "scopes": {"all": {"repos": ["*"]}, "conf": {"confidential": true, "repos": ["%s"]}}}\n' "$T/projects/conf" > "$T/conf.json"
export CLAUDE_REPOS_JSON="$T/conf.json"; : > "$STUB_ACCOUNT_CALLS"; : > "$STUB_AGY_CALLS"
REGATTA_ACCOUNT="$T/account" H run --harness agy --cwd "$T/projects/conf/.claude/worktrees/w" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "a confidential repo, the login no tenant's: refused"
has "$T/err" "its text goes only to a login its tenant owns, and the antigravity login account pick names, agy-x, is not one" "  in the vendor fence's words"
has "$STUB_ACCOUNT_CALLS" "pick --provider antigravity --repo $T/projects/conf --json --cached" "  judged by account pick, provider antigravity"
check "$(grep -vc '"--help"' "$STUB_AGY_CALLS")" "0" "  agy never ran"
STUB_OWNS=1 REGATTA_ACCOUNT="$T/account" H run --harness agy --cwd "$T/projects/conf/.claude/worktrees/w" --prompt x --name t6 > /dev/null 2>"$T/err"
check "$?" 0 "a login its tenant owns: the run starts"
ended t6 > /dev/null
: > "$STUB_AGY_CALLS"
STUB_OWNS=1 STUB_LIVE_UNOWNED=1 REGATTA_ACCOUNT="$T/account" H run --harness agy --cwd "$T/projects/conf/.claude/worktrees/w" --prompt x > /dev/null 2>"$T/err"
check "$?" 2 "the fence's cached pick owns it, the live pick names a login no tenant's: refused (the finish review)"
has "$T/err" "the live pick names agy-x, not one" "  saying the live pick is held to the fence's rule"
has "$T/err" "is in confidential scope" "  in the core's words, which dispatch's agy road reads as refused for good"
check "$(grep -vc '"--help"' "$STUB_AGY_CALLS")" "0" "  agy never ran"
printf '{"checkpoint": true}\n' > "$T/projects/conf/.claude/workflow.json"
: > "$STUB_AGY_CALLS"
STUB_OWNS=1 STUB_AGY_CONV=conv-0007conf REGATTA_ACCOUNT="$T/account" H run --harness agy --mode pass \
  --cwd "$T/projects/conf" --prompt x --name t6p --account agy-y --json > "$T/out" 2>"$T/err"
check "$?" 0 "a confidential pass whose --account differs from a tenant-owned pick: starts on the pick's login"
check "$(ended t6p)" "completed" "  and ends completed"
check "$(jget "$T/out" account)" "agy-x" "  on the tenant-owned login"
has "$T/err" "--account agy-y: account pick names agy-x, not it (no room, or not this repo's): using agy-x" "  saying so on one line"
: > "$STUB_AGY_CALLS"
STUB_OWNS=1 STUB_LIVE_UNOWNED=1 REGATTA_ACCOUNT="$T/account" H run --harness agy --mode pass \
  --cwd "$T/projects/conf" --prompt x --account agy-y > /dev/null 2>"$T/err"
check "$?" 2 "  and a confidential pass whose live pick is unowned still refuses"
check "$(grep -vc '"--help"' "$STUB_AGY_CALLS")" "0" "  agy never ran"
unset CLAUDE_REPOS_JSON

echo "dispatch-rc's run count: a live agy run holds a slot, once"
STUB_AGY_SLEEP=30 STUB_AGY_CONV=conv-0007count H run --harness agy --cwd "$WT" --prompt x --name t7 > /dev/null 2>&1
echo '{}' > "$T/a-dispatch-record.json"
STUB_AGY_SLEEP=30 STUB_AGY_CONV=conv-0008disp HARNESS_DISPATCHED="$T/a-dispatch-record.json" H run --harness agy --cwd "$WT" --prompt x --name t8 > /dev/null 2>&1
check "$(python3 - "$B/dispatch-rc" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("drc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("drc", ld)); ld.exec_module(m)
print(m.vendor_slots())
PY
)" "1" "the harness's own agy run counts; one dispatch started counts by dispatch's record only"
echo '{"ended": 1}' > "$T/a-dispatch-record.json"
check "$(python3 - "$B/dispatch-rc" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("drc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("drc", ld)); ld.exec_module(m)
print(m.vendor_slots())
PY
)" "2" "  once dispatch's record has ended (a stop that failed), the live agy counts here again (the finish review)"
H stop conv-0007count --harness agy > /dev/null 2>&1; H stop conv-0008disp --harness agy > /dev/null 2>&1

echo "dispatch-queue: the agy need, and --harness agy as a carried flag"
mkdir -p "$T/noagy"
python3 - "$B/dispatch-queue" "$T" > "$T/q" 2>&1 <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(q)
T = sys.argv[2]
os.environ.pop("HARNESS_AGY", None); os.environ["PATH"] = T + "/noagy:/usr/bin:/bin"; os.environ["DISPATCH_HOST"] = "laptop"
e = {"repo": T + "/projects/site", "branch": "claude/laptop/2026-11-04-w", "needs": ["agy"],
     "args": ["--needs", "agy", "--harness", "agy"]}
print("no-agy:", q.eligibility(e, "laptop", feats={}))
print("peer:", q.eligibility(e, "buildbox", feats={}))
print("line-noagy:", q.eligibility(e, "laptop", feats={"laptop": {"agy"}}))
print("peer-line:", q.eligibility(e, "buildbox", feats={"buildbox": {"agy"}}))
LB = os.path.join(os.environ["HOME"], ".local", "bin")
os.makedirs(LB, exist_ok=True)
os.symlink(T + "/bin/agy", os.path.join(LB, "agy")); q._AGY.clear()   # agy_here reads once per process
# Linux: agy_here holds the builder's wall too (agy-linux-host): with no receipt this uid is a node's own user; with one
# naming another uid it cannot reach, a walled builder (the receipt only for this block: dispatch-rc reads it as well)
SRC = os.path.join(os.environ["REGATTA_CONFIG"], "wharf-runs", "builder-source")
print("unwalled:", q.eligibility(e, "laptop", feats={"laptop": {"agy"}})); q._AGY.clear()
os.makedirs(os.path.dirname(SRC), exist_ok=True); open(SRC, "w").write('{"owner": "nobody"}\n')
print("local-bin:", q.eligibility(e, "laptop", feats={"laptop": {"agy"}}))
print("installed-no-line:", q.eligibility(e, "laptop", feats={}))
print("installed-finish-line:", q.eligibility(e, "laptop", feats={"laptop": {"finish-queue"}}))
q._AGY.clear(); HJ = os.path.join(os.environ["HOME"], ".gemini", "config", "hooks.json")
os.rename(HJ, T + "/hooks.away")
print("no-guards:", q.eligibility(e, "laptop", feats={"laptop": {"agy"}}))
os.rename(T + "/hooks.away", HJ); q._AGY.clear()
good = open(HJ).read(); open(HJ, "w").write(good.replace("/modules/lighthouse/hooks/vendor_hook.py", T + "/gone/lighthouse/hooks/vendor_hook.py"))
print("gone-guards:", q.eligibility(e, "laptop", feats={"laptop": {"agy"}}))
open(HJ, "w").write(good); q._AGY.clear()
import json as _j
c = _j.loads(good); c["regatta"]["PreToolUse"][0]["matcher"] = "run_command"; open(HJ, "w").write(_j.dumps(c))
print("narrow-matcher:", q.eligibility(e, "laptop", feats={"laptop": {"agy"}}))
open(HJ, "w").write(good); q._AGY.clear()
c = _j.loads(good); c["regatta"]["PreToolUse"][0]["hooks"][0]["timeout"] = 5; open(HJ, "w").write(_j.dumps(c))
print("drifted-timeout:", q.eligibility(e, "laptop", feats={"laptop": {"agy"}}))
open(HJ, "w").write(good); q._AGY.clear()
ld2 = importlib.machinery.SourceFileLoader("ag", os.path.join(os.path.dirname(sys.argv[1]), "harness_adapters", "agy.py"))
ag = importlib.util.module_from_spec(importlib.util.spec_from_loader("ag", ld2)); ld2.exec_module(ag)
ag._pstart = lambda pid: None
print("blank-ps:", ag._running({"pid": os.getpid(), "proc_start": "Thu Nov  5 00:00:00 2026"}))
print("bad-none:", q.bad_args(e))
print("bad-noneed:", q.bad_args(dict(e, needs=[], args=["--harness", "agy"])))
print("bad-claude:", q.bad_args(dict(e, args=["--needs", "agy", "--harness", "claude"])))
print("finish:", q.builtin_met(q.FINISH_NEED, "laptop") == (sys.platform == "darwin"), q.builtin_met(q.FINISH_NEED, "buildbox"))
os.unlink(SRC)
PY
has "$T/q" "no-agy: laptop has no feature line, so lacks agy" "a host without agy never claims the entry"
has "$T/q" "peer: buildbox has no feature line, so lacks agy" "  a peer meets it only by its feature line (a builder host's; the owner's D1)"
has "$T/q" "line-noagy: laptop declares agy, but no agy here the adapter would run" "  a line naming agy on a host with no agy meets none"
has "$T/q" "peer-line: None" "  a peer's line naming agy meets it (its own agy judged on its own claim)"
has "$T/q" "local-bin: None" "  a line and an agy in the home folder's .local/bin meet it (Linux's install path)"
if [ "$(uname -s)" = Linux ]; then
  has "$T/q" "unwalled: laptop declares agy, but no agy here the adapter would run" "  …on Linux only behind the builder's wall: a node's own user meets none"
else
  has "$T/q" "unwalled: None" "  …a Mac's has no Linux wall (its builder is its own host's make)"
fi
check "$([ -e "$T/config/wharf-runs/builder-source" ] && echo left || echo gone)" gone "  …the block's receipt removed"
has "$T/q" "installed-no-line: laptop has no feature line, so lacks agy" "  an agy installed with no line meets none: the owner's Macs run agy for the council, never a build (D1)"
has "$T/q" "installed-finish-line: laptop lacks agy" "  nor a line that names other features"
has "$T/q" "no-guards: laptop declares agy, but no agy here" "  an agy the adapter would refuse (no guards entry) meets none"
has "$T/q" "gone-guards: laptop declares agy, but no agy here" "  nor one whose guards entry names a vendor_hook.py that is gone"
has "$T/q" "narrow-matcher: laptop declares agy, but no agy here" "  nor one whose guards group's matcher narrows it to some tools (the finish review)"
has "$T/q" "drifted-timeout: laptop declares agy, but no agy here" "  nor one whose hooks.json drifted from vendor-hooks' plan_ag (agybuild.guards)"
has "$T/q" "blank-ps: True" "  a live pid whose start ps does not print reads as agy still (dispatch-rc's rule)"
has "$T/q" "bad-none: None" "  --harness agy with the need: a flag an entry may carry"
has "$T/q" "bad-noneed: --harness agy without the agy need" "  without the need: refused"
has "$T/q" "bad-claude: --harness 'claude' does not match its pattern" "  only agy rides as a harness"
has "$T/q" "finish: True True" "  the finish need's rule unchanged"

echo "agybuild.builder_room: the claim's ask of a builder's homes (queue-root-cause S38)"
: > "$STUB_AGY_CALLS"
python3 - "$B" "$T" > "$T/room" 2>&1 <<'PY'
import json, os, sys, time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1]); T = Path(sys.argv[2])
os.environ.update(HOME=str(T / "room-home"), GEMINI_CLI_HOME=str(T / "room-home/.gemini"), ACCOUNT_AGY=str(T / "bin/agy"))
import agybuild as ab
mail = lambda who: who + chr(64) + "example.invalid"
refs = [ab.login_road.identity_ref("agy-" + x, mail(x)) for x in "ab"]
name = {"agy-" + r["id"][:8]: x for r, x in zip(refs, "ab")}
homes = {"a": T / "room-home/.gemini", "b": T / "room-home/.regatta-logins/b/.gemini"}
def cached(who, week, **more):
    home, now = homes[who], time.time()
    (home / "antigravity-cli").mkdir(parents=True, exist_ok=True)
    rows = [{"w": "seven_day", "percent": week, "resets": now + 86400}, {"w": "five_hour", "percent": 1, "resets": now + 9000}]
    (home / "usage-probe.json").write_text(json.dumps({"at": now - 7200, "from": now - 7200, "limits": dict({
        "email": mail(who), "locked": ["seven_day"] if week >= 100 else [], "kinds": ["five_hour", "seven_day"],
        "window_buckets": rows, "seven_day": week, "seven_day_resets": now + 86400, "five_hour": 1,
        "five_hour_resets": now + 9000}, **more)}))
def room(label, **kw):
    n = len(open(os.environ["STUB_AGY_CALLS"]).readlines())
    with patch.object(ab, "_builder_fence", return_value=(refs, [], "", 0)):
        got = ab.builder_room(str(T), **kw)
    said = got and [got[0]] + [name[l] + " " + " ".join(w.split()[:2]) for l, w in got[1].get("skipped", [])]
    print("%s: %s, %d read" % (label, said, len(open(os.environ["STUB_AGY_CALLS"]).readlines()) - n))
room("no home")
cached("a", 100); cached("b", 100)
room("both spent")
room("no room for a read", live=True, budget=ab.HOME_READ_S - 1)
cached("b", 100, extra_usage={"enabled": True}); room("one held for a person")
undated = dict(window_buckets=[{"w": "seven_day", "percent": 100, "resets": None}], seven_day_resets=None, five_hour_resets=None)
cached("b", 100, **undated)
with patch.object(ab, "UNDATED_S", 3 * 3600): room("a reset not named")
room("  past its bound, signed out")
cached("b", 40, locked=["five_hour"], five_hour=100, five_hour_resets=None,
       window_buckets=[{"w": "five_hour", "percent": 100, "resets": None}, {"w": "seven_day", "percent": 40, "resets": time.time() + 86400}])
room("  a lock's, whose words name the week's")
cached("b", 100, **undated); d = json.loads((homes["b"] / "usage-probe.json").read_text()); d["at"] += 30000
(homes["b"] / "usage-probe.json").write_text(json.dumps(d)); room("  a reading from the future")
cached("b", 100)
with patch.object(ab, "_builder_fence", return_value=([refs[0]], [refs[1]], "stale", 0)):
    print("one the owner's word expired on:", ab.builder_room(str(T)))
order = []
def hung(home, *a, **kw):
    order.append(next(x for x, h in homes.items() if h == home)); clock[0] += 61 if order[-1] == "a" else 1
    time.sleep(0.02)   # past a file stamp's tick, as any real read is
    raise ab.LimitsHeld("no answer")
for hour in range(3):
    clock = [0.0]
    with patch.object(ab, "_builder_own_limits_gate", hung), patch.object(ab.time, "monotonic", lambda: clock[0]):
        room("hour %d, the first hangs" % hour, live=True, budget=120)
print("read:", " ".join(order))
for home in homes.values(): (home / ab.HOME_TRIED).unlink()
cached("b", 10); room("the second has room")
cached("b", 100)
(homes["a"] / "exhaustion.jsonl").write_text(json.dumps({"at": time.time() - 60, "window": "seven_day",
    "resets_at": time.time() + 86400, "used": 100, "session": "probe", "account": None}) + "\n")
room("a lock on record")
(homes["a"] / "exhaustion.jsonl").unlink()
os.environ["STUB_AGY_EMAIL"] = mail("a")
room("read live", live=True, budget=120)
room("  as cached since")
with patch.object(ab.common, "tool", return_value=None): room("no account tool")
os.environ["ACCOUNT_AGY"] = str(T / "gone"); cached("a", 100); room("no agy answers", live=True, budget=120)
print("nothing picked:", ab.PICKED_LOGINS)
PY
check "$(cat "$T/room")" "no home: None, 0 read
both spent: [3, 'a locked by', 'b locked by'], 0 read
no room for a read: None, 0 read
one held for a person: None, 0 read
a reset not named: [3, 'a locked by', 'b locked by'], 0 read
  past its bound, signed out: None, 0 read
  a lock's, whose words name the week's: None, 0 read
  a reading from the future: None, 0 read
one the owner's word expired on: None
hour 0, the first hangs: None, 0 read
hour 1, the first hangs: None, 0 read
hour 2, the first hangs: None, 0 read
read: a b a b a
the second has room: [0], 0 read
a lock on record: [3, 'a cooling down', 'b locked by'], 0 read
read live: [0], 1 read
  as cached since: [0], 0 read
no account tool: None, 0 read
no agy answers: None, 0 read
nothing picked: {}" "a cached reading of any age judges each home; a live read runs the fire's own reader, inside its budget"

echo "dispatch: --harness's refusals (exit 2, before anything is queued)"
printf '#!/bin/sh\nexit 0\n' > "$T/launchctl"; chmod +x "$T/launchctl"   # no job reaches the real launcher
D() { DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_DEFAULT_ON="" bash "$B/dispatch" "$@"; }
D claude/laptop/2026-11-04-w --repo "$T/projects/site" --harness bogus --dry-run > /dev/null 2>"$T/err"; check "$?" 2 "--harness bogus: refused"
has "$T/err" "--harness takes claude or agy" "  naming the two"
D claude/laptop/2026-11-04-w --repo "$T/projects/site" --harness agy --harness agy --dry-run > /dev/null 2>&1; check "$?" 2 "--harness twice: refused"
D claude/laptop/2026-11-04-w --repo "$T/projects/site" --harness claude --harness agy --dry-run > /dev/null 2>&1; check "$?" 2 "  claude, then agy: refused too"
# a repo with an origin: site has none, so it reads forge none, whose vendor refusal comes first (github-optional S4);
# each agy refusal is judged here, by its own words, so a case never passes on forge none's exit 2 (the finish's narrow round)
mkrepo "$T/projects/site-o" "# Test repository"; git init -q --bare "$T/site-o.git"; git -C "$T/projects/site-o" remote add origin "$T/site-o.git"
for f in --yolo --headless --probe --if-room; do
  D claude/laptop/2026-11-04-w --repo "$T/projects/site-o" --harness agy $f --dry-run > /dev/null 2>"$T/err"; check "$?" 2 "--harness agy $f: refused"
  case "$f" in --if-room) w="takes no --if-room";; *) w="builds a seeded branch: no --start, --probe, --headless or --yolo";; esac
  has "$T/err" "$w" "  by agy's own refusal ($f)"
done
D claude/laptop/2026-11-04-w --repo "$T/projects/site-o" --harness agy --account acct-b --account-why "test the vendor login refusal" --dry-run > /dev/null 2>"$T/err"; check "$?" 2 "--harness agy --account LABEL: refused"
has "$T/err" "agy's login is account pick --provider antigravity's" "  saying whose login it is"
DISPATCH_MODE=dnd DISPATCH_LABEL=org.example.claude.dispatch.site.w D claude/laptop/2026-11-04-w --repo "$T/projects/site" --harness agy --dry-run > "$T/out" 2>"$T/err"
has "$T/out" "DRY RUN: would" "an agy job carrying a dnd (a dnd run's --next, its plist): its dry run reads"
hasnt "$T/out" "mode dnd" "an inherited dnd (a dnd run's --next) never rides on an agy entry: no landing follows (the finish review)"
D claude/laptop/2026-11-04-w --repo "$T/projects/site-o" --harness agy --mode dnd --dry-run > /dev/null 2>"$T/err"; check "$?" 2 "--harness agy --mode dnd: refused (no landing follows an agy build)"
has "$T/err" "takes no --mode dnd" "  by agy's own refusal (--mode dnd)"
for pn in worker architect; do
  pb="claude/laptop/2026-11-04-prin-$pn"
  pblob=$(printf 'Task: build it\nTier: principal-%s\n' "$pn" | git -C "$T/projects/site-o" hash-object -w --stdin)
  GIT_INDEX_FILE="$T/p.idx" git -C "$T/projects/site-o" read-tree main
  GIT_INDEX_FILE="$T/p.idx" git -C "$T/projects/site-o" update-index --add --cacheinfo "100644,$pblob,docs/handoff/2026-11-04-prin-$pn.md"
  ptree=$(GIT_INDEX_FILE="$T/p.idx" git -C "$T/projects/site-o" write-tree); rm -f "$T/p.idx"
  git -C "$T/projects/site-o" update-ref "refs/heads/$pb" "$(git -C "$T/projects/site-o" commit-tree "$ptree" -p main -m seed)"
  git --git-dir="$T/projects/site-o/.git" send-pack "$T/site-o.git" "$pb:refs/heads/$pb" >/dev/null 2>&1
  D "$pb" --repo "$T/projects/site-o" --harness agy --dry-run > /dev/null 2>"$T/err"; check "$?" 2 "--harness agy on principal-$pn: refused without neon-xhigh coin arm"
  has "$T/err" "builds no principal tier" "  by agy's principal refusal (principal-$pn)"
  D "$pb" --repo "$T/projects/site-o" --harness codex --dry-run > /dev/null 2>"$T/err"; check "$?" 2 "--harness codex on principal-$pn: still refused"
  has "$T/err" "principal tiers run Claude" "  by codex's principal refusal (principal-$pn)"
done
mkdir -p "$T/config/wharf-runs"; echo "until 2099-01-01" > "$T/config/wharf-runs/builder-rotation"
echo "opus-xhigh=0,neon-high=1" > "$T/config/wharf-runs/builder-odds"
printf '{"repos": {}, "scopes": {"open": {"repos": ["*"]}}}\n' > "$T/open-repos.json"
CLAUDE_REPOS_JSON="$T/open-repos.json" DISPATCH_ARM="neon-xhigh:10:2099-01-01:0" DISPATCH_LABEL=org.example.claude.dispatch.site-o.prin-worker \
  D claude/laptop/2026-11-04-prin-worker --repo "$T/projects/site-o" --dry-run > "$T/out" 2>"$T/err"
check "$?" 0 "principal-worker with drawn neon-xhigh:10 passes dispatch onto the agy vendor road (even with base opus-xhigh=0)"
has "$T/out" "DRY RUN: would run_vendor neon-xhigh:10:2099-01-01:0" "  naming the neon-xhigh coin arm"
has "$T/out" "with gemini-4-neon-xhigh xhigh" "  firing as gemini-4-neon-xhigh at xhigh"
rm -f "$T/config/wharf-runs/builder-rotation" "$T/config/wharf-runs/builder-odds" "$T/open-repos.json"

# Dispatched builds now use run-vendor; test_vendor.sh covers build/review/fix,
# the cap, timeouts, identity, and every typed/coin fire through the vendor fence.
# Harness-specific run/resume/stop and registry readers remain covered here.
cat > "$T/same.py" <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("drc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("drc", ld)); ld.exec_module(m)
# A sandbox may refuse ps: simulate a known start for the stale-pid half.
m.proc_start = lambda pid: "Thu Jan  1 00:00:00 2026"
print(m.same({"mode": "agy", "pid": os.getpid()}), m.same({"mode": "agy", "pid": os.getpid(), "proc_start": "Thu Jan  1 00:00:00 1970"}))
PY
check "$(python3 "$T/same.py" "$B/dispatch-rc")" "True False" \
  "dispatch-rc: a live agy record whose start ps could not read still holds its slot, as a headless one does"
echo "dispatch --status reads a live agy record"
STUB_AGY_SLEEP=30 STUB_AGY_CONV=conv-0011stat HARNESS_DISPATCHED=x H run --harness agy --cwd "$WT" --prompt x --name t11 > /dev/null 2>&1
R11=$(rec_of t11)
python3 - "$R11" "$HD/Library/Logs/claude-weekly/run-seed-runs/20261104-000000-site.t11.00000000.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
json.dump({"mode": "agy", "harness": "agy", "topic": "t11", "repo": "/x/site", "branch": "claude/laptop/2026-11-04-t11",
           "session": "00000000-0000", "pid": r["pid"], "proc_start": r["proc_start"], "started": int(r["started"]),
           "harness_run": sys.argv[1], "log": "/x/log"}, open(sys.argv[2], "w"))
PY
DISPATCH_RC_VENDORS=0 python3 "$B/dispatch-rc" status > "$T/status" 2>&1; check "$?" 0 "dispatch-rc status passes it"
has "$T/status" "agy (harness run --harness agy): record $R11" "  naming its harness record"
H stop conv-0011stat --harness agy > /dev/null 2>&1
echo "helm's stalls: an ended agy build is a card, raised, never retried as a Claude build"
python3 - "$B/../../helm/bin" <<'PY' > "$T/stall" 2>&1
import sys, time
sys.path.insert(0, sys.argv[1])
import stalls
now = time.time()
for rc in ("1", "143", "0"):
    st = {"mode": "agy", "harness": "agy", "agent": "agy", "branch": "claude/laptop/2026-11-04-x", "repo": "/r/site",
          "topic": "x", "session": "u-1", "started": now - 4000, "ended": now - 3000, "end_reason": "exit " + rc,
          "exit": int(rc), "depth": 1, "wt": "/r/site/.claude/worktrees/x"}
    view = {"raw": {"n.json": st}, "records": {"n.json": {"branch": True, "alive": False, "status": {}}}}
    s, u = stalls.judge_runs("laptop", view, [("laptop", "n.json", st)], set(), set(), now)
    print(rc, [(x["class"], x["action"]) for x in s], len(u))
    print("title", rc, stalls.title(s[0], now))
live = dict(st, ended=None, end_reason=None)
view = {"raw": {"n.json": live}, "records": {"n.json": {"branch": True, "alive": True, "watcher": True, "status": {}}}}
print("live", stalls.judge_runs("laptop", view, [("laptop", "n.json", live)], set(), set(), now))
view = {"raw": {"n.json": live}, "records": {"n.json": {"branch": True, "alive": False, "watcher": False, "status": {}}}}
s, u = stalls.judge_runs("laptop", view, [("laptop", "n.json", live)], set(), set(), now)
print("gone", [(x["class"], x["action"], x["rule"]) for x in s], len(u))
print("title gone", stalls.title(s[0], now))
PY
has "$T/stall" "1 [('S1', 'raise')] 0" "an agy build that exited 1: S1, raised"
has "$T/stall" "143 [('S1', 'raise')] 0" "  stopped at the cap (143): the same"
has "$T/stall" "0 [('S1', 'raise')] 0" "  exited 0: a card too, its edits wait for the owner"
has "$T/stall" "live ([], [])" "  a live one: nothing"
has "$T/stall" "gone [('S1', 'raise', 'agy build gone without an end')] 0" "  gone with no end (agy and its watcher dead): a card, raised"
has "$T/stall" "title 0 x · S1 ended 50m ago, its edits wait" "  an ended build's card reads as a hand-over, never 'gone' (round 3's item 3)"
has "$T/stall" "title gone x · S1 gone " "  one gone with no end still reads 'gone'"

echo "the requeue of an agy record with no entry stays an agy build"
python3 - "$B/dispatch-queue" "$T" > "$T/eor" 2>&1 <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(q)
st = {"mode": "agy", "harness": "agy", "repo": sys.argv[2] + "/projects/site", "branch": "claude/laptop/2026-11-04-w",
      "yolo": 1, "task_mode": "yolo", "depth": 1, "started": 1}
e = q.entry_of_record(st, "laptop", 2)
print("needs", e["needs"], "args", e["args"], "mode", repr(e["mode"]), "bad", q.bad_args(e))
PY
has "$T/eor" "needs ['agy']" "the entry needs agy"
has "$T/eor" "'--needs', 'agy', '--harness', 'agy'" "  and carries --harness agy"
hasnt "$T/eor" "--yolo" "  never --yolo"
has "$T/eor" "mode '' bad None" "  no landing mode, and an entry the claim takes"

echo "dispatch --requeue leaves an agy build: its edits are never committed and pushed as a wip (the finish review)"
python3 - "$B/dispatch-queue" "$T" > "$T/rq" 2>&1 <<'PY'
import argparse, importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(q)
st = {"mode": "agy", "harness": "agy", "repo": sys.argv[2] + "/projects/site", "branch": "claude/laptop/2026-11-04-w",
      "topic": "w", "brief": "docs/handoff/2026-11-04-w.md", "wt": sys.argv[2] + "/projects/site/.claude/worktrees/w"}
class RC:
    @staticmethod
    def live(reap=False):
        return [("/nowhere/rec.json", st)]
q.home = lambda: "file:///nowhere"
q.caller_unattended = lambda: False
q.rc_mod = lambda: RC
q.Fleet = lambda url: None
q.cut_run = lambda *a, **k: print("CUT")
print("rc", q.cmd_requeue(argparse.Namespace(all=True, topic=None, repo=None, why="", dry_run=True), None))
PY
has "$T/rq" "left w (site): an agy build" "an agy record is left, said"
hasnt "$T/rq" "CUT" "  never cut"
has "$T/rq" "rc 0" "  and the verb ends 0"
echo "harness list: a live agy run is agy's alone, never a phantom Claude session"
STUB_AGY_SLEEP=30 STUB_AGY_CONV=conv-0012list HARNESS_DISPATCHED=x H run --harness agy --cwd "$WT" --prompt x --name t12 > /dev/null 2>&1
R12=$(rec_of t12)
python3 - "$R12" "$HD/Library/Logs/claude-weekly/run-seed-runs/20261104-000001-site.t12.00000001.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
json.dump({"mode": "agy", "harness": "agy", "topic": "t12", "repo": "/x/site", "branch": "claude/laptop/2026-11-04-t12",
           "session": "00000001-0000", "pid": r["pid"], "proc_start": r["proc_start"], "started": int(r["started"])},
          open(sys.argv[2], "w"))
PY
DISPATCH_RC_VENDORS=0 H list --harness claude-code --json > "$T/cl" 2>/dev/null
hasnt "$T/cl" "00000001-0000" "claude-code's list leaves the agy record out"
H list --harness agy --json > "$T/al" 2>/dev/null; has "$T/al" "conv-0012list" "  agy's list has it"
H stop conv-0012list --harness agy > /dev/null 2>&1

if [ -f "$B/../../lighthouse/bin/account" ]; then
  echo "real bin/account (no HARNESS_ACCOUNT stand-in): open guarded repo in confine, quota ceilings, and native login check"
  mkrepo "$HD/projects/regatta" "- physical: none"
  mkrepo "$HD/projects/vault" "- physical: none"
  # the row's home is the one an agy run here uses: GEMINI_CLI_HOME's on a Mac, HOME's .gemini on Linux, where agy
  # ignores the variable and account's run_home with it (agy-linux)
  AGA="$T/gemini-acct"; [ "$(uname)" != Linux ] || AGA="$HD/.gemini"
  mkdir -p "$AGA/config" "$T/claude-acct" "$T/config/regatta"
  [ "$AGA" = "$HD/.gemini" ] || cp "$HD/.gemini/config/hooks.json" "$AGA/config/hooks.json"
  printf 'regatta\nvault\n' > "$T/config/regatta/guarded"
  cat > "$T/real-accounts.json" <<EOF
{"accounts": [
  {"label": "acct-main", "provider": "claude", "home": "$T/claude-acct", "primary": true},
  {"label": "acct-agy", "provider": "antigravity", "home": "$AGA",
   "rules": {"week_max": 70, "window_max": 50}}]}
EOF
  cat > "$T/real-tenants.json" <<'EOF'
{"owner": {"repos": ["vault"], "logins": ["acct-main"], "confined": {"acct-agy": ["regatta"]}}}
EOF
  cat > "$T/real-logins.json" <<'EOF'
{"logins": {"acct-agy": {"email": "acct-a"}}}
EOF
  HR() {
    env -u HARNESS_ACCOUNT -u REGATTA_ACCOUNT \
      ACCOUNT_AGY="$T/bin/agy" ACCOUNT_ORCA="$T/no-orca" GEMINI_CLI_HOME="$AGA" \
      ACCOUNTS_FILE="$T/real-accounts.json" TENANTS_FILE="$T/real-tenants.json" \
      ACCOUNT_LOGINS="$T/real-logins.json" ACCOUNT_ORCA_FILE="$T/no-orca.json" python3 "$B/harness" "$@"
  }
  # Cold cache (no usage-probe.json yet) + Headless auth log line: vendor_fence passes, live pick probes agy, login matches
  STUB_AGY_AUTH_HEADLESS=1 HR run --harness agy --cwd "$HD/projects/regatta/.claude/worktrees/w" --prompt x --name tr1 --json > "$T/out" 2>"$T/err"
  check "$?" 0 "cold cache on guarded open repo in confine: starts through real bin/account without a stand-in"
  check "$(jget "$T/out" account)" "acct-agy" "  picked acct-agy"
  check "$(ended tr1)" "completed" "  completed (Headless auth quoted login matched logins.json)"
  check "$(test -s "$AGA/usage-probe.json"; echo $?)" 0 "  live pick populated usage-probe.json"
  # Native login differs from logins.json's acct-a: refused before sending prompt
  STUB_AGY_AUTH_HEADLESS=1 STUB_AGY_EMAIL=acct-b HR run --harness agy --cwd "$HD/projects/regatta/.claude/worktrees/w" --prompt x --name tr2 > /dev/null 2>"$T/err"
  check "$?" 2 "native agy login differs from logins.json email: refused"
  has "$T/err" "the native agy login is acct-b, not acct-a, the login account pick named: nothing sent" "  refusal names both logins"
  # Vault repo outside confine: refused by vendor fence
  HR run --harness agy --cwd "$HD/projects/vault/.claude/worktrees/w" --prompt x > /dev/null 2>"$T/err"
  check "$?" 2 "tenant's guarded vault outside confine: refused"
  has "$T/err" "acct-agy is confined to regatta of owner's repos" "  refusal names the confine"
  # Quota over week_max (week 80% >= 70%): refused
  rm -f "$AGA/usage-probe.json"
  STUB_AGY_WEEK_RF=0.20 HR run --harness agy --cwd "$HD/projects/regatta/.claude/worktrees/w" --prompt x > /dev/null 2>"$T/err"
  check "$?" 2 "Antigravity week 80% >= week_max 70%: refused"
  has "$T/err" "week 80% ≥ 70% (week ceiling)" "  judged against week_max"
  rm -f "$T/config/regatta/guarded" "$AGA/usage-probe.json"

  echo "agy-pick-orca: with HARNESS_ACCOUNT unset and no agy probe, agy.py's _pick runs lighthouse's bin/account against Orca's card"
  cat > "$T/orca-real" <<'SH'
#!/bin/sh
if [ "$#" -ne 3 ] || [ "$1" != account ] || [ "$2" != list ] || [ "$3" != --json ]; then
  printf '%s\n' "orca: expected account list --json, got: $*" >&2
  exit 2
fi
cat "$ORCA_REAL_JSON"
SH
  chmod +x "$T/orca-real"
  printf '{"accounts": [{"label": "agy-orca", "provider": "antigravity", "home": "%s", "rules": {"week_max": 90, "window_max": 50}}]}\n' "$HD/.gemini" > "$T/accts-real.json"
  echo '{}' > "$T/tenants-real.json"
  python3 - "$T/orca-real-ok.json" "$T/orca-real-over.json" <<'PY'
import json, sys, time
now_ms = int(time.time() * 1000)
for path, wk in ((sys.argv[1], 26), (sys.argv[2], 95)):
    json.dump({"ok": True, "result": {"rateLimits": {"antigravity": {
        "provider": "antigravity", "status": "ok", "updatedAt": now_ms - 60000,
        "session": {"usedPercent": 0, "windowMinutes": 300, "resetsAt": now_ms + 14400000},
        "weekly": {"usedPercent": wk, "windowMinutes": 10080, "resetsAt": now_ms + 259200000},
        "buckets": [{"name": "Gemini Models \u00b7 Weekly Limit Remaining", "usedPercent": wk, "windowMinutes": 10080, "resetsAt": now_ms + 259200000},
                    {"name": "Gemini Models \u00b7 Five Hour Limit Remaining", "usedPercent": 0, "windowMinutes": 300, "resetsAt": now_ms + 14400000}]}}}},
        open(path, "w"))
PY
  : > "$STUB_AGY_CALLS"
  rm -f "$T/orca-real.seen"
  (unset HARNESS_ACCOUNT; ACCOUNTS_FILE="$T/accts-real.json" TENANTS_FILE="$T/tenants-real.json" \
    ACCOUNT_AGY="$T/no-agy" ACCOUNT_ORCA="$T/orca-real" ACCOUNT_ORCA_SEEN="$T/orca-real.seen" ACCOUNT_ORCA_FILE="$T/no-orca.json" \
    ORCA_REAL_JSON="$T/orca-real-ok.json" H run --harness agy --cwd "$WT" --prompt x --name t13orca --json > "$T/out" 2>"$T/err")
  check "$?" 0 "with HARNESS_ACCOUNT unset and a fresh Orca card under ceiling: harness run --harness agy starts"
  check "$(jget "$T/out" harness)/$(jget "$T/out" account)" "agy/agy-orca" "  picked agy-orca through lighthouse's bin/account"
  check "$(ended t13orca)" "completed" "  and ended completed"
  : > "$STUB_AGY_CALLS"
  rm -f "$T/orca-real.seen"
  (unset HARNESS_ACCOUNT; ACCOUNTS_FILE="$T/accts-real.json" TENANTS_FILE="$T/tenants-real.json" \
    ACCOUNT_AGY="$T/no-agy" ACCOUNT_ORCA="$T/orca-real" ACCOUNT_ORCA_SEEN="$T/orca-real.seen" ACCOUNT_ORCA_FILE="$T/no-orca.json" \
    ORCA_REAL_JSON="$T/orca-real-over.json" H run --harness agy --cwd "$WT" --prompt x > /dev/null 2>"$T/err")
  check "$?" 2 "with HARNESS_ACCOUNT unset and Orca's card over ceiling: refused before agy starts"
  has "$T/err" "agy-orca: week 95% ≥ 90% (week ceiling)" "  carrying bin/account's ceiling refusal"
  check "$(grep -vc '"--help"' "$STUB_AGY_CALLS")" "0" "  agy itself never ran"
else
  echo "  skip real bin/account cases: no lighthouse/bin/account beside wharf-runs"
fi

echo "render relay in harness run --harness agy (S5)"
cat > "$T/render-chrome" <<'PY'
#!/usr/bin/env python3
import sys
for x in sys.argv[1:]:
    if x.startswith("--screenshot="):
        open(x.split("=", 1)[1], "wb").write(b"\x89PNG\r\n\x1a\nagy-stub")
PY
chmod +x "$T/render-chrome"
mkdir -p "$T/config/wharf-runs"; echo "on" > "$T/config/wharf-runs/linux-relay"
: > "$STUB_AGY_CALLS"
REGATTA_RENDER_CHROME="$T/render-chrome" STUB_AGY_RENDER=1 H run --harness agy --cwd "$WT" --prompt x --name t-relay --json > "$T/out" 2>"$T/err"
check "$?" 0 "harness run --harness agy starts render broker when Chrome is configured"
check "$(ended t-relay)" "completed" "  and completes cleanly"
check "$(python3 - "$STUB_AGY_CALLS" "$B/chrome-relay" "$WT/agy-shot.png" <<'PY'
import json, os, sys
row = [json.loads(l) for l in open(sys.argv[1]) if "--mode" in json.loads(l)["argv"]][-1]["env"]
shot = open(sys.argv[3], "rb").read(8)
tmp = row["TMPDIR"]
print(row["KEEL_CHROME"] == sys.argv[2], row["CHROME"] == sys.argv[2],
      bool(tmp and row["REGATTA_RENDER_DIR"].startswith(tmp + os.sep)),
      os.path.exists(tmp), shot == b"\x89PNG\r\n\x1a\n")
PY
)" "True True True False True" "  KEEL_CHROME/CHROME point at chrome-relay, REGATTA_RENDER_DIR sits in agy-tmp.* (removed after exit), PNG landed"
check "$(python3 - "$B/harness_adapters/agy.py" "$B/../lib" <<'PY'
import os, sys, types
from unittest.mock import patch
sys.path.insert(0, sys.argv[2])   # cq: path-load test harness adapter with core_path
import core_path; core_path.add()
m = types.ModuleType("agy_env"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
with patch.dict(os.environ, KEEL_CHROME="/p/chrome-relay", CHROME="/p/chrome-relay",
                REGATTA_RENDER_DIR="/p/r", REGATTA_RENDER_WAIT="630"):
    env = m._child_env()
print(any(k in env for k in ("KEEL_CHROME", "CHROME", "REGATTA_RENDER_DIR", "REGATTA_RENDER_WAIT")))
PY
)" "False" "  agy _child_env() strips vendorbox.RELAY_KEYS"
check "$(python3 - "$B/harness_adapters/agy.py" "$B/../lib" <<'PY'
import os, subprocess, sys, types
from unittest.mock import patch
sys.path.insert(0, sys.argv[2])   # cq: path-load test harness adapter with core_path
import core_path; core_path.add()
m = types.ModuleType("agy_rec"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
dead = subprocess.Popen(["true"]); dead.wait()
me = {"wrapper": os.getpid(), "wrapper_start": m._pstart(os.getpid())}
base = {"pid": dead.pid, "started": 0, "thread": "conv-x", "mode": "pass"}
ctx = None   # _run_record reads no context it needs here
print(m._run_record(ctx, "/nowhere.json", dict(base, **me))["state"], m._run_record(ctx, "/nowhere.json", base)["state"],
      m._run_record(ctx, "/nowhere.json", dict(base, mode=None, **me))["state"])
with patch.dict(os.environ, {"HARNESS_AGY_TIMEOUT": ""}):
    print(m._deadline_s({"mode": "pass"}), m._deadline_s({"mode": "pass", "timeout": 3}), m._deadline_s({}))
with patch.dict(os.environ, {"HARNESS_AGY_TIMEOUT": "50"}):
    print(m._deadline_s({"mode": "pass"}))
PY
)" "working failed failed
7200.0 3.0 None
50.0" "  a pass whose agy is reaped while its wrapper still reads: live, never failed (an ordinary run: failed, as before); a pass's deadline defaults to 2 h"
mkdir -p "$T/gid-xdg/.config/git" "$T/gid-dot"
: > "$T/gid-xdg/.config/git/config"; : > "$T/gid-dot/.gitconfig"
check "$(python3 - "$B/harness_adapters/agy.py" "$B/../lib" "$T" <<'PY'
import os, subprocess, sys, types
from unittest.mock import patch
sys.path.insert(0, sys.argv[2])   # cq: path-load test harness adapter with core_path
import core_path; core_path.add()
m = types.ModuleType("agy_gid"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
t = sys.argv[3]
out = [m._git_identity_file({"HOME": t + "/gid-xdg"}) == t + "/gid-xdg/.config/git/config",
       m._git_identity_file({"HOME": t + "/gid-dot"}) == t + "/gid-dot/.gitconfig"]
fake = types.ModuleType("login_road")
for moves in (False, True):
    fake.environment = lambda v, h, env, moves=moves: dict(env, HOME=os.path.dirname(h) if moves else env["HOME"])
    with patch.dict(sys.modules, login_road=fake), patch.dict(os.environ, HOME=t + "/gid-xdg"):
        for k in ("GIT_CONFIG_GLOBAL", "PYTHONUSERBASE", "GH_CONFIG_DIR", "XDG_CONFIG_HOME"):
            os.environ.pop(k, None)
        expected_base = subprocess.check_output(["python3", "-c", "import site; print(site.getuserbase())"], text=True).strip()
        env = m._child_env(t + "/row/.gemini")
    out.append((env.get("GIT_CONFIG_GLOBAL"), env.get("PYTHONUSERBASE"), env.get("GH_CONFIG_DIR")))
print(out[0], out[1], out[2], out[3] == (t + "/gid-xdg/.config/git/config", expected_base, t + "/gid-xdg/.config/gh"))
PY
)" "True True (None, None, None) True" "  agy pins the git identity, Python user site and gh config only where its HOME moves (the build review's fix rounds)"
check "$(python3 - "$B/harness_adapters/agy.py" "$B/../lib" "$T" <<'PY'
import os, subprocess, sys, types
from unittest.mock import patch
sys.path.insert(0, sys.argv[2])   # cq: path-load test harness adapter with core_path
import core_path; core_path.add()
m = types.ModuleType("agy_userbase"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
t = sys.argv[3]
real = t + "/gid-xdg"
reported = real + "/Library/Python/3.9"
fake = types.ModuleType("login_road")
fake.environment = lambda v, h, env: dict(env, HOME=os.path.dirname(h))
with patch.dict(sys.modules, login_road=fake), patch.dict(os.environ, HOME=real):
    for k in ("GIT_CONFIG_GLOBAL", "PYTHONUSERBASE", "GH_CONFIG_DIR", "XDG_CONFIG_HOME"):
        os.environ.pop(k, None)
    with patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, reported + "\n")) as probe:
        env = m._child_env(t + "/row/.gemini")
    print(env["HOME"] == t + "/row", env["PYTHONUSERBASE"] == reported,
          probe.call_args.args[0] == ["python3", "-c", "import site; print(site.getuserbase())"],
          probe.call_args.kwargs["env"]["HOME"] == real)
    for override in (t + "/custom-base", ""):
        with patch.dict(os.environ, PYTHONUSERBASE=override), patch.object(m.subprocess, "run") as probe:
            env = m._child_env(t + "/row/.gemini")
        print(env["PYTHONUSERBASE"] == override, not probe.called)
PY
)" "True True True True
True True
True True" "  agy uses the Python-reported base before moving HOME, including a Mac layout; caller overrides skip the probe"
# both global files: the pinned one includes each in git's own order, so the home folder's .gitconfig still wins and
# the XDG file's identity is kept (the landing review, 2026-12-08)
mkdir -p "$T/gid both/.config/git" "$T/gid-moved"
printf '[user]\n\temail = dot\n' > "$T/gid both/.gitconfig"; printf '[user]\n\temail = xdg\n\tname = X\n' > "$T/gid both/.config/git/config"
check "$(python3 - "$B/harness_adapters/agy.py" "$B/../lib" "$T" <<'PY'
import os, subprocess, sys, types
sys.path.insert(0, sys.argv[2])   # cq: path-load test harness adapter with core_path
import core_path; core_path.add()
m = types.ModuleType("agy_gid2"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
t = sys.argv[3]
f = m._git_identity_file({"HOME": t + "/gid both"})
env = dict(os.environ, HOME=t + "/gid-moved", GIT_CONFIG_GLOBAL=f, GIT_CONFIG_NOSYSTEM="1")
env.pop("XDG_CONFIG_HOME", None)
print([subprocess.run(["git", "config", k], env=env, capture_output=True, text=True).stdout.strip() for k in ("user.email", "user.name")])
PY
)" "['dot', 'X']" "  agy's moved HOME keeps both global git files, in git's order"
# a pass whose login moves HOME (a row home on macOS or Linux): agy keeps the moved HOME, its shells get the owner's
# back through ZDOTDIR and BASH_ENV, then read the owner's own startup file (the first live pass, 2026-12-18: scope-pass
# named an anchor under the login's folder and the pass stopped at its Step 0)
mkdir -p "$T/pass-owner" "$T/pass-row/.gemini"
printf 'export OWNER_ZSHENV=yes\n' > "$T/pass-owner/.zshenv"
check "$(python3 - "$B/harness_adapters/agy.py" "$B/../lib" "$T" <<'PY'
import os, shutil, subprocess, sys, types
from unittest.mock import patch
sys.path.insert(0, sys.argv[2])   # cq: path-load test harness adapter with core_path
import core_path; core_path.add()
m = types.ModuleType("agy_passhome"); m.__file__ = sys.argv[1]
exec(compile(open(sys.argv[1]).read(), sys.argv[1], "exec"), m.__dict__)
t = sys.argv[3]
fake = types.ModuleType("login_road")
fake.environment = lambda v, h, env: dict(env, HOME=os.path.dirname(h))
with patch.dict(sys.modules, login_road=fake), patch.dict(os.environ, HOME=t + "/pass-owner", HARNESS_RUNS_DIR=t + "/hruns"):
    for k in ("ZDOTDIR", "BASH_ENV", "GIT_CONFIG_GLOBAL", "REGATTA_OWNER_HOME"):
        os.environ.pop(k, None)
    plain = m._child_env(t + "/pass-row/.gemini")
    env = m._child_env(t + "/pass-row/.gemini", owner_shell=True)
print(plain["HOME"] == t + "/pass-row", "ZDOTDIR" in plain, "GIT_CONFIG_GLOBAL" in plain)
print(env["HOME"] == t + "/pass-row", env["REGATTA_OWNER_HOME"] == t + "/pass-owner", "GIT_CONFIG_GLOBAL" in env)
cmd = "echo H=$HOME Z=${ZDOTDIR-unset} B=${BASH_ENV-unset} O=${OWNER_ZSHENV-no}"
for sh, want in (("bash", "H=T/pass-owner Z=unset B=unset O=no"), ("zsh", "H=T/pass-owner Z=unset B=unset O=yes")):
    exe = shutil.which(sh)
    if not exe and sh == "zsh":
        print(sh, True)   # no zsh on this host: its file is the same restore, read only where zsh runs
        continue
    got = subprocess.run([exe, "-c", cmd], env=env, capture_output=True, text=True).stdout.strip().replace(t, "T")
    print(sh, got == want or got)
PY
)" "True False True
True True False
bash True
zsh True" "  a pass: agy keeps the moved HOME, every shell it runs gets the owner's HOME and startup file back (no pinned git identity)"

: > "$STUB_AGY_CALLS"
# The host's own Chrome is an installed shell made here, the first place the broker looks once the parent's is dropped: a
# host with a real one (a Mac's app, a hosted runner's google-chrome) gives the child a relay too, so its having one
# says nothing. What the picture holds says whose Chrome drew it.
SHELL_AT=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import renderrelay; print(renderrelay.shell_path(root=sys.argv[2]))' "$B" "$T/shells")
mkdir -p "$(dirname "$SHELL_AT")"; sed 's/agy-stub/own-host/' "$T/render-chrome" > "$SHELL_AT"
chmod +x "$SHELL_AT"; chmod -R go-w "$T/shells"   # one a group may write is not run
rm -f "$WT/agy-shot.png"
KEEL_CHROME="$T/render-chrome" CHROME="$T/render-chrome" REGATTA_RENDER_DIR="$T/no-broker" REGATTA_RENDER_WAIT="10" \
  REGATTA_RENDER_SHELLS="$T/shells" STUB_AGY_RENDER=1 \
  H run --harness agy --cwd "$WT" --prompt x --name t-nested-drop --json > "$T/out" 2>"$T/err"
check "$?" 0 "nested harness run --harness agy ignores parent RELAY_KEYS"
check "$(ended t-nested-drop)" "completed" "  and completes cleanly"
check "$(python3 - "$STUB_AGY_CALLS" "$B/chrome-relay" "$WT/agy-shot.png" <<'PY'
import json, os, sys
row = [json.loads(l) for l in open(sys.argv[1]) if "--mode" in json.loads(l)["argv"]][-1]["env"]
shot = open(sys.argv[3], "rb").read()[8:] if os.path.exists(sys.argv[3]) else None
print(row["KEEL_CHROME"] == row["CHROME"] == sys.argv[2],
      str(row["REGATTA_RENDER_DIR"]).startswith(row["TMPDIR"] + os.sep), shot)
PY
)" "True True b'own-host'" "  nested agy run drops parent KEEL_CHROME/REGATTA_RENDER_DIR before broker lookup"
rm -f "$WT/agy-shot.png" "$WT/agy-page.html" "$T/config/wharf-runs/linux-relay"

echo
[ "$fails" = 0 ] && echo "test_agy: all passed" || echo "test_agy: $fails failed"
[ "$fails" = 0 ]
