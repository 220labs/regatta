#!/usr/bin/env bash
# Tests for the run-end digest (docs/framework-overhead-2026-11-12.md S3): bin/digestlib.py, stalls.py's run_ends and
# its review read, stalls_tick's digest_pass, and the digest in a ship's state, its public copy and the board's task
# card. A stand-in hail checks the arguments the real one validates (as test_charter.sh's); no network, no model.
#   bash modules/helm/tests/test_digest.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
LX="$(cd "$B/../libexec" && pwd)"
TD="$(cd "$(dirname "$0")" && pwd)"
export REGATTA_HOME="$(cd "$B/../../.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
. "$TD/config_fixture.sh"; fixture_config "$T/config"
export PLANS_DIR="$T/plans" PLAN_HOST=testhost HOME="$T/home" PLAN_NO_DEPLOY=1 PLAN_NO_MEMO=1 PLAN_NO_GH=1 PLAN_NO_WHARF=1 \
       PLAN_NO_RENDER=1 MEMO_STATE_DIR="$T/memo" STALLS_HAIL="$T/hail" HAIL_CALLS="$T/hail-calls.jsonl" \
       HAIL_VERDICTS="$T/hail-verdicts.json" SURFACES_FILE="$T/surfaces.json" ASK_SESSIONS_DIR="$T/sess" \
       ASK_CACHE_DIR="$T/askcache" STALLS_LOG="$T/logs/stalls.jsonl" STALLS_PEERS= STALLS_REPOS= STALLS_ORCA=0 STALLS_CANARY=0 \
       HELM_DEADMAN="$T/no-deadman"
unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS AUTOFINISH_CALLER_UNATTENDED \
      STALLS_DEADLINE
unset $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p')
mkdir -p "$T/home" "$T/memo" "$T/sess" "$T/logs"
export GIT_CONFIG_GLOBAL="$T/gitconfig"; git config --global user.name t; git config --global user.email t@t
git config --global init.defaultBranch main
cp "$TD/surfaces.json" "$T/surfaces.json"
echo '{}' > "$HAIL_VERDICTS"
cat > "$T/hail" <<'PY'
#!/usr/bin/env python3
import json, os, re, sys
a = sys.argv[1:]
def die(m):
    print("hail: " + m, file=sys.stderr); sys.exit(1)
if not a or a[0].startswith("--"):
    die("REF first")
ref, opt, i = a[0], {}, 1
while i < len(a):
    if a[i] == "--json":
        opt["json"] = True; i += 1
    elif a[i] in ("--host", "--kind", "--when", "--text", "--about") and i + 1 < len(a):
        opt[a[i][2:]] = a[i + 1]; i += 2
    else:
        die("unknown " + a[i])
if not re.match(r"^(here|[a-z0-9][a-z0-9._-]{0,62})$", opt.get("host", "here")): die("--host")
if opt.get("kind") not in ("event", "report", "ask"): die("--kind")
if opt.get("when") != "idle": die("--when")
if not opt.get("text") or len(opt["text"]) > 400 or "\n" in opt["text"]: die("--text")
if not opt.get("json"): die("this caller reads --json")
open(os.environ["HAIL_CALLS"], "a").write(json.dumps({"ref": ref, **opt}) + "\n")
v = json.load(open(os.environ["HAIL_VERDICTS"])).get(ref, "delivered")
print(json.dumps({"verdict": v, "road": "socket", "target": ref, "why": "stand-in"}))
sys.exit({"refused": 2, "unreachable": 3}.get(v, 0))
PY
chmod +x "$T/hail"
HM="$LX/helm"
"$HM" ship demo --id d1 --repo regatta > /dev/null
for k in done handed relayed waits loop raised retry; do "$HM" task d1 "$k" --branch "claude/x/2026-11-14-$k" > /dev/null; done
"$HM" ship guarded --id d4 --repo transcripts > /dev/null; "$HM" task d4 secret > /dev/null
"$HM" report d1 --task handed --status running > /dev/null; "$HM" report d4 --task secret --status running > /dev/null
export END_AT=$(( $(date +%s) - 60 ))
calls() { [ -f "$HAIL_CALLS" ] && cat "$HAIL_CALLS"; }
ncalls() { if [ -f "$HAIL_CALLS" ]; then wc -l < "$HAIL_CALLS" | tr -d ' '; else echo 0; fi; }
# an end as stalls.run_ends writes it: NAME KIND [k=v …] (JSON values), ended a minute ago, skipper sk-1 on peer
cat > "$T/run.py" <<'PY'
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
import helmlib, digestlib
NOW = float(os.environ["END_AT"]) + 60   # one clock for every process: an end's key holds its time

def end(name, kind=None, **kw):
    e = {"host": "testhost", "run": "run-%s.json" % name, "repo": "regatta", "repo_path": "/x/regatta", "topic": name,
         "branch": "claude/x/2026-11-14-%s" % name, "session": "sess-%s" % name, "manager": "sk-1", "manager_host": "peer",
         "plan": "d1", "ended": NOW - 60, "end_reason": "claude exited by itself", "launch": "", "kind": kind,
         "guarded": False, "review": None, "asked": False, "queued": False, "stall": None}
    e.update(kw)
    return e

ENDS = {
    "done": end("done", "done", review={"rounds": 1, "check": "green", "outcome": "clean"}),
    "handed": end("handed", "handed to its launch", launch="started autofinish-run"),
    "relayed": end("relayed", "waiting on skipper", review={"rounds": 2, "check": "green", "outcome": "held"}),
    "waits": end("waits", "waiting on the owner", asked=True),
    "deaf": end("deaf", "waiting on the owner"),
    "loop": end("loop", "waiting on the owner", review={"rounds": 2, "check": "red", "outcome": "cap"}),
    "raised": end("raised", "waiting on the owner", stall={"class": "S6", "rule": "closing line: WAITING", "action": "raise", "raise_to": "owner"}),
    "retry": end("retry", None, stall={"class": "S1", "rule": "gone, no closing line", "action": "retry", "raise_to": None}),
    "queued": end("queued", "waiting on its own work", queued=True),
    "capq": end("capq", "waiting on its own work", queued=True, review={"rounds": 2, "check": "green", "outcome": "cap"}),
    "capland": end("capland", "handed to its launch", launch="started autofinish-run", review={"rounds": 2, "check": "green", "outcome": "landed"}),
    "nocommit": end("nocommit", None, launch="queued: settled finish with its build end", landing=True, review={"rounds": 0, "check": None, "outcome": "held"}),
    "other": end("other", None, plan="elsewhere", manager_host="peer"),
    "secret": end("secret", "waiting on the owner", repo="transcripts", repo_path="/x/transcripts", topic="secret", plan="d4", guarded=True),
    "old": end("old", "waiting on the owner", ended=NOW - 2 * 86400),
    "noskip": end("noskip", "waiting on the owner", manager=None),
}
mode = sys.argv[2]
TALK = []
def talk(e, d):
    TALK.append((e["topic"], json.dumps(digestlib.wire(e, d), sort_keys=True)))
    return os.environ.get("TALK_OK") == "1", "stand-in"
def prs(repo, branch, tip=None):
    return {"number": 12, "state": "draft", "url": "https://github.com/o/r/pull/12"} if branch.endswith("-done") else None
if mode == "owed":
    for k in ("done", "handed", "relayed", "waits", "loop", "raised", "retry", "queued", "capq", "capland", "nocommit", "other"):
        d = digestlib.build(ENDS[k], prs("regatta", ENDS[k]["branch"]))
        print("%s|%s|%s|%s|%s" % (k, d["by"], d["decision"], bool(d.get("quiet")), d["line"]))
elif mode == "pass":
    names = sys.argv[3].split(",")
    refusal = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] not in ("", "dry") else None
    dry = len(sys.argv) > 4 and sys.argv[4] == "dry"
    for ln in digestlib.digest_pass([ENDS[n] for n in names], dry=dry, refusal=refusal, prs=prs, talk=talk):
        print(ln)
    for t, w in TALK:
        print("TALK %s %s" % (t, w))
elif mode == "task":
    st = helmlib.state(sys.argv[3])
    t = next(x for x in st["tasks"] if x["id"] == sys.argv[4])
    print(json.dumps({"digest": (t.get("digest") or {}).get("line"), "pr": t.get("pr"), "check": t.get("check"),
                      "status": t["status"]}, sort_keys=True, ensure_ascii=False))
elif mode == "public":
    st = helmlib.public(helmlib.state(sys.argv[3]))
    print(sorted(set(json.dumps(t.get("digest")) for t in st["tasks"])))
elif mode == "card":
    import helm_render
    st = helmlib.state(sys.argv[3])
    for c in helm_render.plan_cards(st):
        if c.get("task") == sys.argv[4]:
            print(c.get("digest"))
PY
py() { python3 "$T/run.py" "$B" "$@"; }
logline() { python3 -c 'import json, sys; rows = [json.loads(l) for l in open(sys.argv[1])]; r = [x for x in rows if x["key"].split("|")[1] == "run-%s.json" % sys.argv[2]][-1]; print(r.get(sys.argv[3]))' "$T/logs/digests.jsonl" "$1" "$2"; }

echo "who owes what"
out=$(py owed)
row() { printf '%s\n' "$out" | grep "^$1|" | cut -d'|' -f2-4; }
check "$(row done)" "nobody|False|False" "done: nothing owed, no decision"
check "$(printf '%s\n' "$out" | grep '^done|' | cut -d'|' -f5)" "done · PR #12 draft · check green · 1 round, clean · owed: nothing" \
  "  its line: the outcome, the PR and its state, the check, the rounds, what is owed"
check "$(row handed)" "the yard|False|False" "a hand-over whose landing started: the yard owes it, no decision"
check "$(row relayed)" "skipper|True|True" "RELAYED (a held loop): the skipper owes it, and the relay's hail carried it (quiet)"
check "$(row waits)" "owner|True|False" "WAITING on the owner with open D-items: a decision"
check "$(printf '%s\n' "$out" | grep '^waits|' | grep -c 'owed: its open D-items — owner')" "1" "  named as its open D-items"
check "$(row loop)" "owner|True|False" "a review loop stopped at its cap: a decision, the owner's"
check "$(printf '%s\n' "$out" | grep '^loop|' | grep -c 'check red · 2 rounds, cap')" "1" "  its line carries the red check and the loop's end"
check "$(row raised)" "owner|True|False" "a raised stall: a decision, by its raise_to"
check "$(row retry)" "the tick|False|False" "a stall the tick retries itself: no decision"
check "$(row queued)" "the queue|False|False" "a queued next step: the queue owes it"
check "$(row capq)" "the queue|False|False" "a review cap whose fix round the queue holds: the queue owes it, no decision (#1277)"
check "$(row capland)" "the yard|False|False" "a cap park's land road (review() reads it landed): its landing, the yard's, no owner decision"
check "$(row nocommit)" "the yard|False|False" "a no-commit hold whose landing is queued: the yard's, no decision (its held loop is none)"
check "$(row other)" "the tick|False|False" "an end the rules cannot read: the tick's next reading, no decision"

echo "the first pass seeds"
out=$(py pass done,waits)
check "$(printf '%s\n' "$out" | grep -c 'seeded 2 ends')/$(ncalls)" "1/0" "no digests.jsonl yet: both ends seeded, nothing written or hailed"
check "$(py task d1 done)" '{"check": null, "digest": null, "pr": null, "status": "planned"}' "  the ship holds no digest"
out=$(py pass done,waits)
check "$(printf '%s\n' "$out" | grep -c digests)/$(ncalls)" "0/0" "  a seeded end is never digested later"

echo "a clean end and a decision"
out=$(py pass handed,raised dry)
check "$(printf '%s\n' "$out" | grep -c 'would write')/$(printf '%s\n' "$out" | grep -c 'would hail')/$(ncalls)" "2/1/0" \
  "--dry-run: both would be written, the decision would hail; nothing called"
check "$(py task d1 handed | grep -c '"digest": null')" "1" "  and nothing written"
out=$(py pass handed,raised)
check "$(ncalls)" "1" "one hail: the decision's, never the clean hand-over's"
check "$(calls | python3 -c 'import json, sys; d = json.loads(sys.stdin.readline()); print(d["ref"], d["host"], d["kind"], d["when"], "raised ended" in d["text"], "closing line: WAITING — owner" in d["text"], "ship d1" in d["text"])')" \
  "sk-1 peer report idle True True True" "  --kind report --when idle to the skipper's Mac: what ended, what is owed and by whom, the ship"
check "$(py task d1 handed)" '{"check": null, "digest": "handed to its landing · no PR read · check unread · owed: its landing (autofinish-run) — the yard", "pr": null, "status": "running"}' \
  "the clean end is in its ship, the task's status left to the run's own report"
check "$(py card d1 handed)" "handed to its landing · no PR read · check unread · owed: its landing (autofinish-run) — the yard" "  and on the board's task card"
check "$(logline raised state)/$(logline handed state)" "digested/digested" "  each end's line in digests.jsonl"
rm -f "$HAIL_CALLS"; out=$(py pass handed,raised)
check "$(printf '%s\n' "$out" | grep -c digests)/$(ncalls)" "0/0" "an end is digested once"

echo "relayed, a PR, a held send"
out=$(py pass relayed)
check "$(ncalls)" "0" "RELAYED: written, no hail (bin/ask relay's hail carried it)"
check "$(logline relayed state)" "digested" "  and nothing left owed"
out=$(py pass loop "the tick is dry")
check "$(ncalls)/$(logline loop state)" "0/owed" "a decision while the tick may not act: written, the hail owed"
check "$(py task d1 loop | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["check"], d["pr"], "check red" in d["digest"])')" "None None True" \
  "  its ship has the digest, its check inside it, never as the task's own"
out=$(py pass loop "the tick is dry")
check "$(ncalls)/$(logline loop tries)" "0/0" "  a held send is no try"
out=$(py pass loop)
check "$(ncalls)/$(logline loop state)" "1/digested" "  the next tick that may act hails it, once"
check "$(grep -c '"key": "testhost|run-loop.json' "$T/logs/digests.jsonl")" "3" "  its lines: written (owed), sending, sent — a held pass writes none, and never a second ship event"
check "$(python3 -c 'import json, sys; print(sum(1 for l in open(sys.argv[1]) if json.loads(l).get("task") == "loop" and json.loads(l).get("digest")))' "$PLANS_DIR/d1/events.jsonl")" "1" "  its ship got one digest event"

echo "unreachable, guarded, elsewhere, old, no skipper"
rm -f "$HAIL_CALLS"; echo '{"sk-1": "unreachable"}' > "$HAIL_VERDICTS"
for i in 1 2 3 4; do py pass deaf > /dev/null; done
check "$(ncalls)/$(logline deaf state)" "3/dropped after 3 tries" "an unreachable skipper: tried three passes, then dropped, said"
echo '{}' > "$HAIL_VERDICTS"; rm -f "$HAIL_CALLS"
out=$(py pass secret)
check "$(calls | python3 -c 'import json, sys; t = json.loads(sys.stdin.readline())["text"]; print("secret" in t, "transcripts" in t, "guarded" in t)')" "False False True" \
  "a guarded repo's hail names no topic and no repo"
check "$(printf '%s\n' "$out" | grep -c secret)" "0" "  nor does the pass's line"
check "$(py public d4)" "['null']" "  and the ship's public copy drops its digest"
check "$(py card d4 secret)" "None" "  as does the board's card"
rm -f "$HAIL_CALLS"; out=$(py pass other)
check "$(printf '%s\n' "$out" | grep -c 'talk held')/$(logline other state)" "0/owed" "a ship on another host: the Talk REPORT is owed"
out=$(TALK_OK=1 py pass other)
check "$(printf '%s\n' "$out" | grep -c '^TALK other ')/$(logline other state)" "1/digested" "  sent by the helm report road on the next pass"
check "$(printf '%s\n' "$out" | grep '^TALK other ' | grep -c '"digest": {')" "1" "  the REPORT carries the digest"
out=$(py pass old,noskip)
check "$(printf '%s\n' "$out" | grep -c 'old')/$(ncalls)" "0/0" "an end past the horizon is never digested; one with no skipper is written, never hailed"
check "$(logline noskip state)" "digested" "  (the run with no skipper still has its line)"

echo "stalls.run_ends and the review read"
mkdir -p "$T/repo" && git -C "$T/repo" init -q && git -C "$T/repo" commit -q --allow-empty -m init
mkdir -p "$T/repo/.git/claude"
printf '%s' '{"session": "s-a", "rounds": [{"check": "red"}, {"check": "green"}], "ended": 5, "outcome": "clean"}' > "$T/repo/.git/claude/build-review.json"
python3 - "$B" "$T/repo" > "$T/ends.out" 2>&1 <<'PY'
import json, sys, time, types
sys.path.insert(0, sys.argv[1])
import stalls
wt, now = sys.argv[2], time.time()
ad = types.SimpleNamespace(status=lambda sid, read_reply=True: {"last_message": "", "state": "ended"}, list=lambda: [],
                           last_reply=lambda sid: {})
def rec(**kw):
    d = {"session": "s-a", "topic": "t1", "repo": "/x/regatta", "branch": "b1", "wt": wt, "ended": now - 60,
         "manager": "sk", "end_reason": "claude exited by itself", "launch": "no launch — a stand-in"}
    d.update(kw)
    return d
recs = [("a.json", rec()), ("b.json", rec(session="s-b")), ("c.json", rec(manager=None)),
        ("d.json", rec(topic="finish-t1", started=now - 10)), ("e.json", rec(end_reason="never started")),
        ("f.json", rec(ended=now - 3 * 86400)), ("g.json", rec(ended=None)), ("h.json", rec(launch=None))]
f = stalls.facts(recs, ad, lambda st: False, lambda st: True, ())
print("review", json.dumps(f["records"]["a.json"].get("review"), sort_keys=True), f["records"]["b.json"].get("review"),
      "review" in f["records"]["c.json"])
view = {"records": f["records"], "raw": dict(recs)}
stall = {"host": "h", "run": "a.json", "class": "S6", "rule": "r", "action": "raise", "raise_to": "owner"}
ends = stalls.run_ends({"h": view}, [stall], [], {("regatta", "b1")}, [{"host": "h", "run": "b.json"}], now)
print("ends", sorted(e["run"] for e in ends))
def landing(**kw):
    st = rec(outcome="held", hold_code="no-commit", no_commit_built=True, launch="queued: settled finish", **kw)
    return st
nc = [("q.json", landing(topic="q", branch="q")), ("r.json", dict(landing(topic="r", branch="r"), launch="no launch — refused")),
      ("s.json", dict(landing(topic="s", branch="s"), no_commit_built=None))]
print("landing", [(e["run"], e["landing"]) for e in stalls.run_ends(
    {"h": {"records": {n: {} for n, _ in nc}, "raw": dict(nc)}}, [], [], set(), [], now)])
a = [e for e in ends if e["run"] == "a.json"][0]
print("row", a["stall"]["class"], a["asked"], a["queued"], [e["queued"] for e in ends if e["run"] == "b.json"][0], a["review"]["rounds"])
PY
out=$(cat "$T/ends.out")
check "$(printf '%s\n' "$out" | grep '^review')" 'review {"check": "green", "outcome": "clean", "rounds": 2} None False' \
  "facts reads the run's own loop (rounds, the last check, its end); another session's loop is none; no skipper, no read"
check "$(printf '%s\n' "$out" | grep '^ends')" "ends ['a.json', 'b.json']" \
  "run_ends: skippered build ends in the horizon (no skipper, a launch, never started, old, unended, or no launch word yet: none)"
check "$(printf '%s\n' "$out" | grep '^landing')" "landing [('q.json', True), ('r.json', False), ('s.json', False)]" \
  "  a no-commit hold on a built branch is a landing only while that landing is queued"
check "$(printf '%s\n' "$out" | grep '^row')" "row S6 True False True 2" "  each with its stall, the poll's ask, the queue's hold and the review"
# a cap the loop went on to land (park's land road: `landed` equal to its end) reads landed, never a stop owed the owner
printf '%s' '{"session": "s-a", "rounds": [{"check": "green"}], "ended": 5, "outcome": "cap", "landed": 5}' > "$T/repo/.git/claude/build-review.json"
cat > "$T/landed.py" <<'PYL'
import json, sys, time, types
sys.path.insert(0, sys.argv[1])
import stalls
ad = types.SimpleNamespace(status=lambda sid, read_reply=True: {"last_message": "", "state": "ended"}, list=lambda: [],
                           last_reply=lambda sid: {})
st = {"session": "s-a", "topic": "t1", "repo": "/x/regatta", "branch": "b1", "wt": sys.argv[2], "ended": time.time() - 60,
      "manager": "sk", "end_reason": "claude exited by itself", "launch": "no launch — a stand-in"}
print(json.dumps(stalls.facts([("a.json", st)], ad, lambda s: False, lambda s: True, ())["records"]["a.json"]["review"], sort_keys=True))
PYL
check "$(python3 "$T/landed.py" "$B" "$T/repo")" '{"check": "green", "outcome": "landed", "rounds": 1}' "review(): a cap park's land reads landed"
printf '%s' '{"session": "s-a", "rounds": [{"check": "green"}], "ended": 5, "outcome": "cap", "landed": 3}' > "$T/repo/.git/claude/build-review.json"
check "$(python3 "$T/landed.py" "$B" "$T/repo")" '{"check": "green", "outcome": "cap", "rounds": 1}' "  a landed of an earlier end leaves the cap a stop"

echo "the tick's pass leaves another tick's ends"
python3 - "$B" <<'PY' > "$T/tick.out" 2>&1
import json, sys, time
sys.path.insert(0, sys.argv[1])
import stalls_tick, digestlib
seen = []
digestlib.digest_pass = lambda ends, dry=False, refusal=None: [e["host"] for e in ends] + [str(refusal)]
res = {"ends": [{"host": "testhost", "run": "x"}, {"host": "yardy", "run": "y"}], "self_judging": ["yardy"], "registry_torn": False}
print(stalls_tick.digest_pass(res, mode_now="dry"))
PY
check "$(cat "$T/tick.out")" "['testhost', 'the tick is dry']" "a yard's own ends are its tick's; a tick that may not act passes its refusal"

echo "the fixes of the build's review"
printf '%s' '{"session": "s-a", "rounds": [{"check": "green"}, {"check": null}]}' > "$T/repo/.git/claude/build-review.json"
cat > "$T/fix.py" <<'PY'
import json, os, sys, time, types
sys.path.insert(0, sys.argv[1])
import stalls, stalls_tick, digestlib, charterlib
now = time.time()
ad = types.SimpleNamespace(status=lambda sid, read_reply=True: {"last_message": ""}, list=lambda: [], last_reply=lambda sid: {})
st = {"session": "s-a", "topic": "t", "repo": "/x/regatta", "branch": "b", "wt": sys.argv[2], "ended": now - 60, "manager": "sk"}
print("check", stalls.facts([("a.json", st)], ad, lambda s: False, lambda s: True, ())["records"]["a.json"]["review"]["check"])
# the tick's raise over the judge's retry
real = digestlib.digest_pass
digestlib.digest_pass = lambda ends, dry=False, refusal=None: [json.dumps(e["stall"], sort_keys=True) for e in ends]
end = {"host": "testhost", "run": "r.json", "stall": {"class": "S1", "rule": "gone", "action": "retry", "raise_to": None}}
dec = [({"host": "testhost", "run": "r.json", "class": "S1", "rule": "gone"}, {"action": "raise", "why": "2 retries spent"}, True)]
print("raised", stalls_tick.digest_pass({"ends": [end]}, mode_now="armed", decisions=dec)[0])
print("kept", stalls_tick.digest_pass({"ends": [end]}, mode_now="armed", decisions=[])[0])
digestlib.digest_pass = real
print("owed", digestlib.owed(dict(end, kind=None, stall={"action": "raise", "rule": "gone", "raise_to": "owner"}))[1:3])
# dry reads no PR; a held owed end takes no slot
calls = []
def prs(repo, branch, tip=None):
    calls.append(branch)
    return None
os.environ["STALLS_LOG"] = os.path.join(os.path.dirname(os.environ["STALLS_LOG"]), "fix", "stalls.jsonl")
os.makedirs(os.path.dirname(os.environ["STALLS_LOG"]))
open(digestlib.log_path(), "w").close()
def e(i, at, kind="waiting on the owner"):
    return {"host": "h", "run": "run-%d.json" % i, "repo": "regatta", "topic": "t%d" % i, "branch": "b%d" % i, "manager": "sk",
            "manager_host": "peer", "plan": None, "ended": at, "kind": kind, "guarded": False}
digestlib.digest_pass([e(0, now - 60)], dry=True, prs=prs)
print("dry-prs", len(calls))
old = [e(i, now - 3600) for i in range(1, digestlib.DIGEST_MAX + 1)]
digestlib.digest_pass(old, refusal="the tick is dry", prs=prs)
n = sum(1 for _ in open(digestlib.log_path()))
out = digestlib.digest_pass(old + [e(99, now - 30, "done")], refusal="the tick is dry", prs=prs)
rows = [json.loads(l) for l in open(digestlib.log_path())]
print("held", n, len(rows) - n, [r["run"] for r in rows[n:]], any("more end" in x for x in out))
# the Talk REPORT fails closed with the hail's fence
import asklib
got = []
asklib.relay = lambda ctx, text, order, **kw: got.append(text) or ("talk", "sent", "ok", [])
charterlib.fenced = lambda st: True
d = digestlib.build(e(5, now))
digestlib.send_talk(dict(e(5, now), repo_path="/x/regatta"), d)
body = json.loads(got[0][len("REPORT "):])
print("talk", "line" in body["digest"], "pr" in body or "owed" in body["digest"])
PY
python3 "$T/fix.py" "$B" "$T/repo" > "$T/fix.out" 2>&1
out=$(cat "$T/fix.out")
check "$(printf '%s\n' "$out" | grep '^check')" "check None" "review(): the last round's check, never an earlier round's green"
check "$(printf '%s\n' "$out" | grep '^raised')" 'raised {"action": "raise", "class": "S1", "raise_to": "owner", "rule": "gone"}' \
  "the tick's raise of a judged retry (retries spent) reaches the digest as a raise"
check "$(printf '%s\n' "$out" | grep '^kept')" 'kept {"action": "retry", "class": "S1", "raise_to": null, "rule": "gone"}' "  a retry the tick takes stays a retry"
check "$(printf '%s\n' "$out" | grep '^owed')" "owed ('owner', True)" "  and a raise is the owner's decision"
check "$(printf '%s\n' "$out" | grep '^dry-prs')" "dry-prs 0" "--dry-run reads no PR (nothing called past the judge)"
check "$(printf '%s\n' "$out" | grep '^held')" "held 20 1 ['run-99.json'] False" \
  "owed ends a tick may not send take no slot and write no line: a new end still gets its digest"
check "$(printf '%s\n' "$out" | grep '^talk')" "talk False False" "the Talk REPORT keeps the words only where the hail's fence fails closed"

echo "round 2's fixes"
cat > "$T/fix2.py" <<'PY'
import json, os, sys, time, types, fcntl
sys.path.insert(0, sys.argv[1])
import stalls, digestlib, helm_render
now = time.time()
# a later record supersedes an end; dispatch's "no launch yet" holds it
ad = types.SimpleNamespace(status=lambda sid, read_reply=True: {"last_message": ""}, list=lambda: [], last_reply=lambda sid: {})
def rec(**kw):
    d = {"session": "s", "topic": "t", "repo": "/x/regatta", "branch": "b", "ended": now - 60, "started": now - 600,
         "manager": "sk", "end_reason": "exit 1", "launch": "no launch — x"}
    d.update(kw)
    return d
recs = {"old.json": rec(), "new.json": rec(session="s2", started=now - 30, ended=None),
        "yet.json": rec(topic="u", branch="c", launch="no launch yet — refused in the cap's waiting words, once more after 60 s")}
facts = {n: {"status": {}} for n in recs}
print("ends", sorted(e["run"] for e in stalls.run_ends({"h": {"records": facts, "raw": recs}}, [], [], set(), [], now)))
# a build-review.json whose rounds is no list reads as no rounds, never a traceback
wt = sys.argv[2]
open(os.path.join(wt, ".git", "claude", "build-review.json"), "w").write('{"session": "s", "rounds": 3}')
print("rounds", stalls.facts([("a.json", rec(wt=wt))], ad, lambda s: False, lambda s: True, ())["records"]["a.json"]["review"])
# a queued pending line on a WAITING reply is the queue's, no decision
print("queued", digestlib.owed({"kind": "waiting on the owner", "queued": True})[1:3])
# the lock: a held pass writes nothing
p = digestlib.log_path().with_name("digests.lock")
with open(str(p), "w") as f:
    fcntl.flock(f, fcntl.LOCK_EX)
    print("lock", digestlib.digest_pass([], refusal=None))
# the board's card hash is main's for a card with no digest
c = {"column": "x", "kind": "stall", "repo": "r", "title": "t"}
before = helm_render.card_hash(dict(c))
print("hash", before == helm_render.card_hash(dict(c, digest=None)), "digest" not in helm_render.BOARD_SIG_KEYS)
# the ship event carries no session or host of the ended run
print("wire", sorted(digestlib.wire({"topic": "t", "plan": "p", "repo_path": "/x", "session": "s", "host": "h"}, {"line": "l"})))
PY
python3 "$T/fix2.py" "$B" "$T/repo" > "$T/fix2.out" 2>&1
out=$(cat "$T/fix2.out")
check "$(printf '%s\n' "$out" | grep '^ends')" "ends []" "an end a later record supersedes, or whose launch reads \"no launch yet\", is not digested"
check "$(printf '%s\n' "$out" | grep '^rounds')" "rounds {'rounds': 0, 'check': None, 'outcome': None}" "  a loop record whose rounds is no list reads as none, never a traceback"
check "$(printf '%s\n' "$out" | grep '^queued')" "queued ('the queue', False)" "a WAITING reply whose pending line the queue holds: the queue's, no decision"
check "$(printf '%s\n' "$out" | grep '^lock')" "lock ['digests: another tick holds the pass — none this pass']" "a pass whose lock another tick holds writes nothing"
check "$(printf '%s\n' "$out" | grep '^hash')" "hash True True" "the board's card hash is unchanged by the digest (a snoozed card stays snoozed)"
check "$(printf '%s\n' "$out" | grep '^wire')" "wire ['digest', 'plan', 'repo', 'task']" "the ship event never carries the ended run's session or host"

echo "the narrow round's findings"
cat > "$T/fix3.py" <<'PY'
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
import stalls, digestlib, charterlib
now = time.time()
def rec(**kw):
    d = {"session": "s", "topic": "t", "repo": "/x/regatta", "branch": "b", "ended": now - 60, "started": now - 600,
         "manager": "sk", "end_reason": "claude exited by itself", "launch": "started: autofinish-run --by handed"}
    d.update(kw)
    return d
def ends(recs):
    facts = {n: {"status": {}} for n in recs}
    return sorted(e["run"] for e in stalls.run_ends({"h": {"records": facts, "raw": recs}}, [], [], set(), [], now))
# its own landing never supersedes a handed build's end
print("landing", ends({"b.json": rec(), "f.json": rec(topic="finish-t", started=now - 30, ended=None)}))
# "no launch yet" holds an end whatever its closing line
stalls.reply_kind = lambda text: "waiting on the owner"
print("yet", ends({"w.json": rec(launch="no launch yet — refused in the cap's waiting words, once more after 60 s")}))
# a send is spent one road at a time, and only with time left: the hail goes, the Talk send stays owed
os.environ["STALLS_LOG"] = os.path.join(os.path.dirname(os.environ["STALLS_LOG"]), "fix3", "stalls.jsonl")
os.makedirs(os.path.dirname(os.environ["STALLS_LOG"]))
open(digestlib.log_path(), "w").close()
e = {"host": "h", "run": "r.json", "repo": "regatta", "topic": "t", "branch": "b", "manager": "sk", "manager_host": "peer",
     "plan": "elsewhere", "ended": now - 60, "kind": "waiting on the owner", "guarded": False}
calls = iter([False, False, True])
charterlib.late = lambda: next(calls, True)
charterlib.hail = lambda *a, **k: {"verdict": "delivered"}
digestlib.digest_pass([e], prs=lambda r, b, tip=None: None, talk=lambda e, d: (True, "x"))
rows = [json.loads(l) for l in open(digestlib.log_path())]
print("roads", [(r["state"], r["owed"]) for r in rows])
PY
python3 "$T/fix3.py" "$B" > "$T/fix3.out" 2>&1
out=$(cat "$T/fix3.out")
check "$(printf '%s\n' "$out" | grep '^landing')" "landing ['b.json']" "a handed build's own landing record never supersedes its end"
check "$(printf '%s\n' "$out" | grep '^yet')" "yet []" "\"no launch yet\" holds an end whatever its closing line"
check "$(printf '%s\n' "$out" | grep '^roads')" "roads [('owed', ['hail', 'talk']), ('sending hail', ['talk']), ('owed', ['talk'])]" \
  "one road at a time, each spent before it is made: a send the kill time cuts stays owed"

echo "the landing review's findings"
cat > "$T/fix4.py" <<'PY'
import json, os, sys, time, types
sys.path.insert(0, sys.argv[1])
import stalls, digestlib, charterlib, helmlib
now = time.time()
# a digest that owed no decision is re-opened once when a later pass raises its end
os.environ["STALLS_LOG"] = os.path.join(os.path.dirname(os.environ["STALLS_LOG"]), "fix4", "stalls.jsonl")
os.makedirs(os.path.dirname(os.environ["STALLS_LOG"]))
open(digestlib.log_path(), "w").close()
hails = []
charterlib.late = lambda: False
charterlib.fenced = lambda st: False
charterlib.hail = lambda ref, host, kind, text: hails.append(text) or {"verdict": "delivered"}
e = {"host": "h", "run": "r.json", "repo": "regatta", "topic": "t", "branch": "b", "manager": "sk", "manager_host": "peer",
     "plan": None, "ended": now - 60, "kind": None, "guarded": False,
     "stall": {"class": "S1", "rule": "gone", "action": "retry", "raise_to": None}}
raise_ = dict(e, stall={"class": "S1", "rule": "gone", "action": "raise", "raise_to": "owner"})
none = lambda r, b, tip=None: None
digestlib.digest_pass([e], prs=none)
first = len(hails)
digestlib.digest_pass([raise_], prs=none)
second = len(hails)
digestlib.digest_pass([raise_], prs=none)
rows = [json.loads(l) for l in open(digestlib.log_path())]
print("reopen", first, second, len(hails), rows[-1]["state"], rows[-1].get("raised"), rows[-1]["digest"]["by"])
# a no-commit landing refused after its digest: the sweep's rewrite raises S1, and the digest re-opens with its hail
hails[:] = []
q = dict(e, run="n.json", stall=None, landing=True, review={"rounds": 0, "check": None, "outcome": "held"})
digestlib.digest_pass([q], prs=none)
first = len(hails)
digestlib.digest_pass([dict(q, landing=False, stall=raise_["stall"])], prs=none)
print("refused", first, len(hails))
# a clean end's digest stays shut when its next reading is still no decision
hails[:] = []
done = dict(e, run="d.json", kind="done", stall=None)
digestlib.digest_pass([done], prs=none)
digestlib.digest_pass([done], prs=none)
print("shut", len(hails), sum(1 for l in open(digestlib.log_path()) if '"d.json"' in l))
# the PR is read from the cache alone, and a PR the branch moved on after is no PR of this run's
os.environ.pop("PLAN_NO_GH", None)
asked = []
helmlib.repo_tops = lambda: {"regatta": ["/x/regatta"]}
pr = {"number": 5, "state": "MERGED", "headRefName": "b", "headRefOid": "aaa", "mergedAt": "2026-11-01T00:00:00Z",
      "url": "u", "isDraft": False}
helmlib.repo_prs = lambda top, cached_only=False: asked.append(cached_only) or [pr]
moved = digestlib.pr_of("regatta", "b", ["bbb", 1794000000])
same = digestlib.pr_of("regatta", "b", ["aaa", 1794000000])
print("pr", moved, (same or {}).get("state"), (digestlib.pr_of("regatta", "b") or {}).get("state"), set(asked))
PY
python3 "$T/fix4.py" "$B" > "$T/fix4.out" 2>&1
out=$(cat "$T/fix4.out")
check "$(printf '%s\n' "$out" | grep '^reopen')" "reopen 0 1 1 digested True owner" \
  "a later raise re-opens a digest that owed no decision: one new digest and one hail, once"
check "$(printf '%s\n' "$out" | grep '^refused')" "refused 0 1" "  a queued no-commit landing hails nobody; refused later, it hails once"
check "$(printf '%s\n' "$out" | grep '^shut')" "shut 0 1" "  a clean end's digest stays shut on its next pass"
check "$(printf '%s\n' "$out" | grep '^pr')" "pr None merged merged {True}" \
  "the PR comes from the cache alone, and a merged PR the branch moved on after is none of this run's"

cat > "$T/fix5.py" <<'PY'
import json, os, sys, time, hashlib, types
sys.path.insert(0, sys.argv[1])
import helmlib, stalls
# repo_prs(cached_only): no gh call, the cache while younger than PR_STALE
os.environ.pop("PLAN_NO_GH", None)
os.environ["HELM_PR_TTL"] = "0"
top = os.path.join(sys.argv[2], "repo")
print("nocache", helmlib.repo_prs(top, cached_only=True), os.path.exists(os.environ["GH_MARK"]))
c = helmlib.pr_cache_dir() / ("%s-%s.json" % ("repo", hashlib.sha1(top.encode()).hexdigest()[:8]))
c.parent.mkdir(parents=True, exist_ok=True)
c.write_text(json.dumps({"t": time.time() - 3600, "prs": [{"number": 7}]}))
print("cache", helmlib.repo_prs(top, cached_only=True), os.path.exists(os.environ["GH_MARK"]))
# a digest event moves no `updated`; a run after it clears the card's digest
pid = sys.argv[3]
helmlib.append_event(pid, {"task": "solo", "status": "done", "t": 1000})
helmlib.append_event(pid, {"task": "solo", "digest": {"line": "done · owed: nothing"}, "t": 2000})
t = next(x for x in helmlib.state(pid)["tasks"] if x["id"] == "solo")
print("updated", t["updated"], t["digest"]["line"])
helmlib.append_event(pid, {"task": "solo", "status": "running", "t": 3000})
t = next(x for x in helmlib.state(pid)["tasks"] if x["id"] == "solo")
print("running", t.get("digest"))
# facts() reads no review loop or tip for an end older than the digest's day
ad = types.SimpleNamespace(status=lambda sid, read_reply=True: {"last_message": ""}, list=lambda: [], last_reply=lambda sid: {})
st = {"session": "s", "topic": "t", "repo": "/x/regatta", "branch": "b", "wt": "/nonexistent", "manager": "sk"}
f = lambda at: stalls.facts([("a.json", dict(st, ended=at))], ad, lambda s: False, lambda s: True, ())["records"]["a.json"]
print("horizon", "review" in f(time.time() - 60), "review" in f(time.time() - 2 * 86400), "tip" in f(time.time() - 2 * 86400))
PY
printf '#!/bin/sh\ntouch "%s"\nexit 1\n' "$T/gh-called" > "$T/gh"; chmod +x "$T/gh"
"$HM" ship solo --id d5 --repo regatta > /dev/null; "$HM" task d5 solo > /dev/null
HELM_GH="$T/gh" GH_MARK="$T/gh-called" PLAN_CACHE_DIR="$T/prcache" python3 "$T/fix5.py" "$B" "$T" d5 > "$T/fix5.out" 2>&1
out=$(cat "$T/fix5.out")
check "$(printf '%s\n' "$out" | grep '^nocache')" "nocache None False" "repo_prs(cached_only): no cache, no answer, and gh never runs"
check "$(printf '%s\n' "$out" | grep '^cache ')" "cache [{'number': 7}] False" "  a cache past its TTL but inside PR_STALE answers, gh never runs"
check "$(printf '%s\n' "$out" | grep '^updated')" "updated 1000 done · owed: nothing" "a digest event is not the task's own news: its updated stays the run's"
check "$(printf '%s\n' "$out" | grep '^running')" "running None" "a run after the digest clears the card's digest"
check "$(printf '%s\n' "$out" | grep '^horizon')" "horizon True False False" "facts() reads no review loop or tip for an end older than a day"

echo "the landing review's second round"
cat > "$T/fix6.py" <<'PY'
import inspect, json, os, subprocess, sys, time, types
sys.path.insert(0, sys.argv[1])
import stalls, digestlib
# facts() as the peer runs it: its source beside the harness adapter's, whose own `def list()` shadows the builtin
ns = {"os": os, "json": json, "sys": sys, "subprocess": subprocess, "list": lambda: []}
exec(inspect.getsource(stalls.facts), ns)
ad = types.SimpleNamespace(status=lambda sid, read_reply=True: {"last_message": ""}, last_reply=lambda sid: {})
ad.list = lambda: []
st = {"session": "s-a", "topic": "t", "repo": sys.argv[2], "branch": "main", "wt": sys.argv[2], "manager": "sk",
      "ended": time.time() - 60}
print("peer", ns["facts"]([("a.json", st)], ad, lambda s: False, lambda s: True, ())["records"]["a.json"]["review"])
# the ship event carries no top-level PR or check: the task's own `pr` would read as "launched #N"
ev = digestlib.wire({"topic": "t", "plan": "p", "repo_path": "/x"}, {"line": "l", "pr": {"number": 12, "state": "draft"},
                                                                     "check": "green"})
print("event", sorted(ev))
PY
printf '%s' '{"session": "s-a", "rounds": [{"check": "red"}, {"check": "green"}], "ended": 5, "outcome": "clean"}' > "$T/repo/.git/claude/build-review.json"
python3 "$T/fix6.py" "$B" "$T/repo" > "$T/fix6.out" 2>&1
out=$(cat "$T/fix6.out")
check "$(printf '%s\n' "$out" | grep '^peer')" "peer {'rounds': 2, 'check': 'green', 'outcome': 'clean'}" \
  "facts() reads the review loop where the adapter's list() shadows the builtin (the peer's probe)"
check "$(printf '%s\n' "$out" | grep '^event')" "event ['digest', 'plan', 'repo', 'task']" \
  "the ship event keeps the PR and the check inside the digest, never as the task's own"

echo "an end reason in a few words: dispatch-rc's turn ends named, the rest cut at a word's end"
# cut at 40 characters, "idle 60 min, its last turn ended on an API error" read "ended (idle 60 min, its last turn ended on an A)"
out=$(python3 - "$B" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import digestlib
for r in ("idle 60 min, its last turn ended on an API error", "idle 60 min, its last turn hit a usage limit",
          "orphaned: its watcher was gone; idle 75 min, its last turn hit a usage limit", "idle 60 min",
          "idle 60 min, the next run waiting, and a reason longer than forty", "exit 1 after a long and winding reason given"):
    print(digestlib.outcome({"end_reason": r}))
PY
)
check "$out" "ended on an API error
ended on a usage limit
ended on a usage limit
ended (idle 60 min)
ended (idle 60 min, the next run waiting, and a…)
gone (exit 1 after a long and winding reason…)" \
  "  the API-error and usage-limit ends in fixed words; any other reason past 40 characters cut on a word's end"

if [ "$fails" -eq 0 ]; then echo "test_digest: all passed"; else echo "test_digest: $fails failed"; exit 1; fi
