#!/usr/bin/env python3
"""park-wakes-redo S3: `dispatch-queue lift --cleared --dry-run` lists every park of the stores a host reaches, from
committed entries alone, and changes nothing. The cases run the verb itself on synthetic refs and repos.
S4: the ledger's conditional operation on a park (redrive.py's `operation`, `commit`, `apply`), through the store's own
write on those refs, and the breaker's replay of its log. A migration's cases are test_scope_queue.sh's.
S5: the pass, the sweep's and `lift --cleared`'s, with stand-in handlers: the switch, the brake, the order, the cap, the time.

Run by test_queue.sh, inside its scratch HOME, config dir and queue home:
    python3 test_redrive.py DISPATCH_QUEUE T
Every name is synthetic. Writes stay under T."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if len(sys.argv) == 1:
    # The parent queue file also tests a loopback HTTP service. Keep this regression independently runnable in a
    # socket-free sandbox, through check --only, using the same guarded config fixture and no live state.
    with tempfile.TemporaryDirectory() as scratch:
        env = {k: v for k, v in os.environ.items() if not k.startswith((
            "CLAUDE", "DISPATCH_", "REGATTA_", "AUTOFINISH", "SKIPPER", "HELM_", "MEMO_", "ASK_", "SPACESHEEP", "PLAN_",
            "HARNESS_", "GIT_", "WEEKLY_RUN", "SRT_", "CHECK_LOGS"))}
        env.update(ACCOUNTS_FILE=str(Path(scratch) / "no-accounts.json"), PYTHONDONTWRITEBYTECODE="1", BUILDERCOIN_PUBLISH="off", TZ="UTC")
        script = '''
T="$2"
export HOME="$T/user"
mkdir -p "$HOME"
. "$(dirname "$1")/config_fixture.sh"
fixture_config "$T/config" || exit 2
echo travelbook > "$(cfg_own regatta/laptop)"
git init -q --bare "$T/queue.git"
printf '%s\\n' "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
printf '#!/bin/sh\\nexit 0\\n' > "$T/launchctl"
chmod +x "$T/launchctl"
export DISPATCH_HOST=laptop DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_SUDO=/bin/false DISPATCH_QUEUE_START_PAUSE=0
exec python3 "$1" "$(dirname "$1")/../bin/dispatch-queue" "$T"
'''
        rc = subprocess.run(["bash", "-euc", script, "redrive", str(Path(__file__).resolve()), scratch], env=env, stdin=subprocess.DEVNULL).returncode
    sys.exit(rc)

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common  # noqa: E402

W = T / "redrive"
(W / "home").mkdir(parents=True)
os.environ["HOME"] = str(W / "home")   # its own: the suite's holds the local entries other cases left, which a listing shows
q = common.load_source("dq_redrive", QB)
hc = q.hold_mod()
QGIT, NOW = ["git", "--git-dir=%s" % (T / "queue.git")], 1_800_000_000
REPO, ORIGIN, REG, PRS = W / "repo", W / "origin.git", W / "repos.json", W / "prs.json"
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def git(*a, cwd=None, stdin=None):
    return subprocess.run(["git", *map(str, a)], cwd=str(cwd or REPO), input=stdin, capture_output=True, text=True, check=True).stdout.strip()


def fleet(entries):
    """ENTRIES alone committed on the fleet's ref."""
    rows = "".join("100644 blob %s\t%s.json\n" % (
        git("--git-dir=%s" % (T / "queue.git"), "hash-object", "-w", "--stdin", stdin=json.dumps(e)), k) for k, e in sorted(entries.items()))
    top = "--git-dir=%s" % (T / "queue.git")
    sub = git(top, "mktree", stdin=rows)
    tree = git(top, "mktree", stdin="040000 tree %s\tqueue\n" % sub)
    git(top, "update-ref", q.REF, git(top, "commit-tree", tree, "-m", "fixture"))


def local(scope, k, text):
    p = q.cache() / "queue-local" / scope / (k + ".json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text if isinstance(text, str) else json.dumps(text))
    return p


def lift(*args, **env):
    base = dict(os.environ, DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(NOW), CLAUDE_REPOS_JSON=str(REG), LANDED_PRS=str(PRS), TZ="UTC")
    r = subprocess.run([sys.executable, QB, "lift", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, env=dict(base, **env))
    return r.returncode, r.stdout, r.stderr


def listed(**env):
    rc, out, err = lift("--cleared", "--dry-run", "--json", **env)
    try:
        return rc, json.loads(out)
    except ValueError:
        ok(False, "  the listing is JSON (%d %s)" % (rc, err.strip()[-300:]))
        return rc, {"parks": [], "notes": [], "unread": [], "stores": []}


def entry(topic, n, kind="build", park=None, state="parked", **kw):
    e = {"id": "id-%s" % topic, "job_id": "%08x%024x" % (n, 0), "repo": str(REPO), "kind": kind, "state": state,
         "branch": "claude/laptop/2026-12-24-" + topic, "topic": topic, "lease_n": n, "queued_at": NOW - 9000, "tip": "a" * 40}
    if park:
        e["park"] = dict({"cls": "job", "by": "buildbox", "at": NOW - n * 3600, "why": "words of " + topic}, **park)
    return dict(e, **kw)


def state():
    """Every file a listing could have left a decision in: the queue's folders bar its git clones, the logs, the ref."""
    files = {str(p): p.read_bytes() for d in (q.cache(), q.logdir()) if d.is_dir() for p in d.rglob("*")
             if p.is_file() and not {"clone.git", "clone.lock"} & set(p.parts)}
    return files, subprocess.run(QGIT + ["rev-parse", q.REF], capture_output=True, text=True).stdout, \
        sorted((str(p), p.read_bytes()) for p in (REPO / ".git/claude").rglob("*") if p.is_file())


REG.write_text(json.dumps({"repos": {}, "scopes": {"zephyrine": {"confidential": True, "repos": ["zephyrine-app"]}}}))
PRS.write_text("{}")
git("init", "-q", "--bare", "-b", "main", ORIGIN, cwd=W)
git("clone", "-q", ORIGIN, REPO, cwd=W)
(REPO / "f").write_text("x\n")
git("add", "f")
git("commit", "-qm", "init")
git("push", "-q", "origin", "HEAD:main")

print("the options: the listing's form or the pass's, and nothing between")
PARKS = {
    "a": entry("stop", 60, "finish", {"code": "G4", "wake": "lander"}),                              # kind 1, overdue
    "b": entry("base", 2, park={"code": "merge-conflict", "wake": "merge-conflict"}),                 # 2
    "c": entry("blip", 3, park={"code": "other", "why": "the routing unavailable just now"}),         # 3
    "d": entry("word", 4, park={"code": "scope-word"}),                                               # 4
    "e": entry("nobrief", 5, park={"code": "no-brief"}),                                              # 5
    "f": entry("red", 6, park={"code": "review-held"}),                                               # 6
    "g": entry("built", 7, park={"code": "land", "wake": "landed"}, history=[{"outcome": "built", "kind": "build:claude"}]),   # 7
    "i": entry("empty", 9, park={"code": "no-commit"}),                                               # 9
    "j": entry("owner", 10, park={"code": "cap", "cls": "person"}),                                   # 0, the owner's
    "k": entry("asked", 11, state="relayed", relayed_at=NOW - 11 * 3600, ran_on="buildbox"),
    "l": entry("tomb", 12, "finish", state="ended", outcome="stopped", gate="G1", ended_at=NOW - 12 * 3600, ran_on="buildbox"),
    "x": entry("live", 13, state="running", running_on="laptop"), "y": entry("done", 14, state="done", proof={"road": "landed"}),
    "z": entry("open", 15, "finish", state="ended", outcome="launched", ended_at=NOW - 60), "w": entry("wait", 16, state="queued")}
fleet(PARKS)
was = state()
for args in ((), ("--dry-run",), ("--cleared", "--dry"), ("--cleared", "--dry-run", "fleet:a"),
             ("--cleared", "--dry-run", "--key", "a")):
    rc, out, err = lift(*args)
    ok(rc == 2 and not out and err, "  lift %s: refused (%d)" % (" ".join(args), rc))
ok(state() == was, "  a refused form writes nothing")

print("every kind, one row each, as holdcode describes it, oldest first and with no cap")
rc, got = listed()
by = {r["key"]: r for r in got["parks"]}
ok(rc == 0 and [r["key"] for r in got["parks"]] == list("alkjigfedcb") and not got["partial"],
   "  eleven parks, no running, done, launched or plain queued one (%d %s)" % (rc, [r["key"] for r in got["parks"]]))
for k, r in by.items():
    d = hc.describe(PARKS[k], q.park_of(PARKS[k]))
    ok(all(r[f] == d[f] for f in ("row", "kind", "actor", "handler", "cause", "proof", "move")), "  %s: kind %s, row %s" % (k, r["kind"], r["row"]))
ok({r["kind"] for r in by.values()} == {0, 1, 2, 3, 4, 5, 6, 7, 9}, "  every kind that has a park (8 has none: below)")
ok(by["a"]["job"] == PARKS["a"]["job_id"] and by["a"]["branch"] == PARKS["a"]["branch"] and by["a"]["lease"] == 60
   and by["a"]["host"] == "buildbox" and by["a"]["store"] == "fleet" and by["a"]["said"] == "words of stop", "  a park's identity is whole")
ok(by["k"]["host"] == by["l"]["host"] == "buildbox", "  a relayed build and an ended finish name the host they ran on")
ok("overdue" in by["a"]["deadline"] and "overdue" not in by["b"]["deadline"] and by["j"]["deadline"] == "at once"
   and by["g"]["deadline"].startswith("never") and "superseded after" in by["e"]["deadline"], "  the deadline of each")
ok(by["j"]["owner_need"] and by["k"]["owner_need"] and not by["a"]["owner_need"], "  what the owner owes, on the owner's rows alone")
ok(by["k"]["at"] == NOW - 11 * 3600, "  a relayed ask is dated by its relay")
ok("no handler" in by["f"]["stays"] and by["c"]["handler"] == "transient_wake" and by["d"]["handler"] == "policy_turn" and "its branch tip did not read" in by["b"]["stays"]
   and by["a"]["handler"] == "land_put_step" and "only the park's own host" in by["a"]["stays"] and "lander tick" not in by["d"]["stays"], "  why each stays, a finish's with who may still move it")
rc, text, _ = lift("--cleared", "--dry-run")
ok(rc == 0 and "10 parked (2 for the owner), 0 queued behind a dead branch, 1 built" in text and text.count("proof it needs: ") == 11
   and "the skipper (ask_skipper)" in text and "another host asks" in text and "the owner (" not in text and "nothing was moved" in text, "  the text says the same, built work counted apart")
now = state()
ok(now == was, "  nothing written: no ref, log, card or judgement (%s)" % sorted(set(now[0]) ^ set(was[0])))

print("committed entries alone, and a partial read said")
q.outbox_add({"op": "remove", "key": "a", "cond": {}})
ok("a" in {r["key"] for r in listed()[1]["parks"]}, "  an outbox op is no change yet")
for p in q.outbox_files():
    p.unlink()
torn = local("plain", "p", "{")
local("other", "o", entry("other", 1, park={"code": "G5"}, kind="finish"))
rc, got = listed()
ok(rc == 4 and got["partial"] and "local=plain" in [x["what"] for x in got["unread"]] and len(got["parks"]) == 12,
   "  a torn store is named, the others still listed (%d %s)" % (rc, got["unread"]))
torn.write_text("[" * 200_000)
rc, got = listed()
ok(rc == 4 and "local=plain" in [x["what"] for x in got["unread"]] and len(got["parks"]) == 12, "  one that fails any other way too (%d)" % rc)
torn.unlink()
if os.geteuid():   # root lists any folder
    torn.parent.chmod(0o300)
    rc, got = listed()
    torn.parent.chmod(0o700)
    ok(rc == 4 and "local=plain" in [x["what"] for x in got["unread"]], "  a store folder that does not list is unread, never empty (%d)" % rc)
    torn.parent.parent.chmod(0o300)
    rc, got = listed()
    torn.parent.parent.chmod(0o700)
    ok(rc == 4 and [x["what"] for x in got["unread"]] == ["local=*"] and len(got["parks"]) >= 11,
       "  nor does the folder of stores: the fleet's parks still listed (%d, %d)" % (rc, len(got["parks"])))
    key = common.CONFIG / "wharf-runs/queue-repo"
    mode = key.stat().st_mode
    key.chmod(0)
    rc, got = listed()
    key.chmod(mode)
    ok(rc == 4 and [x["what"] for x in got["unread"]] == ["fleet"], "  a queue home's key that does not read: the fleet is unread, never absent (%d)" % rc)
twin = local("plain", "a", entry("a", 5, park={"code": "other", "why": "the other a"}))
rc, got = listed()
ok(sorted(r["store"] for r in got["parks"] if r["key"] == "a") == ["fleet", "local=plain"], "  one key in two stores: a row each, under its store")
twin.unlink()
spent = local("plain", "spent", entry("spent", 5, park={"code": "land", "wake": "landed"}, history=[{"outcome": "built", "kind": "build:claude"}],
                                     land_put={"at": NOW - 5 * 3600, "n": 3, "started": False, "rc": 1}))
r = next((r for r in listed()[1]["parks"] if r["key"] == "spent"), {})
ok(r.get("actor") == "owner" and r.get("handler") == "" and "tries for this park are spent" in r.get("stays", "")
   and "the owner (" not in lift("--cleared", "--dry-run")[1], "  a lander out of tries: the owner's, no handler named beside it (%s)" % r)
spent.unlink()
fleet(dict(PARKS, a=dict(PARKS["a"], park=dict(PARKS["a"]["park"], at=1e300))))
rc, got = listed()
ok(rc == 4 and [x["what"] for x in got["unread"]] == ["fleet:a"] and len(got["parks"]) == 11, "  one malformed entry is named, never the listing's end")
fleet({"a": PARKS["a"], "b": dict(PARKS["b"], park=dict(PARKS["b"]["park"], why="half \ud83d of \x1b[2J\x07 it")), "c": PARKS["c"]})
rc, text, err = lift("--cleared", "--dry-run")
ok(rc == 0 and all("fleet:%s " % k in text for k in "abc") and "half \\ud83d of \\x1b[2J" in text and not {"\x1b", "\x07"} & set(text),
   "  a character that encodes nowhere, or that a terminal acts on: escaped, the later parks still shown (%d %s)" % (rc, err[-200:]))
fleet(PARKS)
os.rename(T / "queue.git", T / "queue.away")
rc, text, _ = lift("--cleared", "--dry-run")
os.rename(T / "queue.away", T / "queue.git")
ok(rc == 4 and "PARTIAL — not read: fleet" in text and "fleet:b" not in text and "local=other:o" in text,
   "  a home that does not answer: unread, never its last fetch")

print("what may not be printed")
fleet({"zephyrine--k": entry("zephyrine-x", 1, park={"code": "other", "why": "the zephyrine step fell"}),
       "ok": entry("ok", 2, park={"code": "other", "why": "it fell"})})
local("zephyrine", "s", entry("s", 3, park={"code": "other", "why": "it fell"}))
for args in ((), ("--json",)):
    rc, text, _ = lift("--cleared", "--dry-run", *args)
    ok(rc == 0 and "zephyrine" not in text and "withheld" in text and "00000001" in text and "it fell" in text
       and "local=" + q.scope_hex("zephyrine") in text, "  a confidential scope's name is withheld, the job still told apart %s" % (args,))
torn = local("zephyrine", "t", "{")
rc, text, _ = lift("--cleared", "--dry-run")
ok(rc == 4 and "PARTIAL — not read: local=%s: " % q.scope_hex("zephyrine") in text and "zephyrine" not in text, "  its torn folder is named by its marker")
torn.unlink()
SCOPES = {"zephyr corp": {"confidential": True, "repos": ["zc-app"]}}
REG.write_text(json.dumps({"repos": {}, "scopes": SCOPES}))
away = local("zephyr_corp", "s", entry("s", 5, park={"code": "other", "why": "at zephyr_corp"}))
rc, text, _ = lift("--cleared", "--dry-run")
ok(rc == 0 and "zephyr_corp" not in text and "local=%s:s" % q.scope_hex("zephyr corp") in text, "  a name its folder respells is held back too")
away.unlink()
REG.write_text("{")
rc, text, _ = lift("--cleared", "--dry-run")
ok("PARTIAL — not read: scope=*: the registry will not read" in text, "  a registry that does not read is named as the cause")
ok(rc == 4 and "zephyrine" not in text and "it fell" not in text and "00000002" in text and "code " in text,
   "  a registry that does not read: every text withheld, the rows still there, and partial")
REG.write_text("{}")
(q.cache() / "queue-local/zephyrine/s.json").unlink()
(q.cache() / "queue-local/other/o.json").unlink()

print("a dead predecessor: the ledger's word and origin's, both")


def work(topic, land=False, drop=False):
    b = "claude/laptop/2026-12-24-" + topic
    git("checkout", "-q", "-B", b, "origin/main")
    (REPO / topic).write_text(topic + "\n")
    git("add", topic)
    git("commit", "-qm", topic)
    sha = git("rev-parse", "HEAD")
    git("push", "-q", "origin", "HEAD:" + b)
    if land:
        git("push", "-q", "origin", "HEAD:main")
    if drop:
        git("push", "-q", "origin", ":" + b)
    git("fetch", "-q", "origin")
    return {"branch": b, "work": True, "seen": sha, "fork": git("merge-base", "HEAD~1", "HEAD")}


def pair(topic, state="done", road="cancelled", **kw):
    a = work(topic, **kw)
    return {topic: entry(topic, 1, state=state, proof={"road": road}),
            topic + "-next": entry(topic + "-next", 2, state="queued", after=[a])}


es = {}
for args in (("dead",), ("gone", "done", "superseded"), ("alive", "parked"), ("proved", "done", "landed")):
    es.update(pair(*args, drop=args[0] == "gone"))
es.update(pair("onmain", land=True))
es["alive"]["park"] = {"code": "no-commit", "cls": "job", "at": NOW - 60}
es.update(pair("onmaingone", land=True, drop=True))
es["onmaingone-next"]["after"][0].update(work=False, fork="")   # sighted once its tip was on main, as an enqueue then would
es.update(pair("badword"))
git("branch", "-D", es["onmaingone"]["branch"])   # built on another host: no copy, and no reflog, here
es["badword-next"]["after"][0]["repo"] = "a b"
es.update(pair("mayrun"), **pair("stamped"))
es["mayrun"]["running_on"] = "buildbox"
es["stamped-next"]["after_clear_at"] = NOW - 60
es.update(pair("tomb"))
es["tomb"] = dict(es["tomb"], kind="finish", state="ended", outcome="cancelled", proof=None)
es["unseen-next"] = entry("unseen-next", 5, state="queued", after=[
    {"branch": "claude/laptop/2026-12-24-unseen", "work": True, "seen": "b" * 40, "fork": git("rev-parse", "origin/main")}])
es["unseen"] = entry("unseen", 6, state="done", proof={"road": "superseded"})
es["never-next"] = entry("never-next", 3, state="queued", after=[{"branch": "claude/laptop/2026-12-24-never"}])
es["never"] = entry("never", 4, state="done", proof={"road": "cancelled"})
fleet(es)
kept = q.qdir() / "after-seen.json"
kept.parent.mkdir(parents=True, exist_ok=True)
was = state()
rc, got = listed()
rows = {r["key"]: r for r in got["parks"]}
ok(rc == 0 and sorted(rows) == ["alive", "dead-next", "gone-next", "tomb-next"],
   "  cancelled or superseded, and off main: listed; parked, landed, on main or never on origin: not (%s %s)" % (sorted(rows), got["notes"]))
ok(any("mayrun" in n and "may still be live" in n for n in got["notes"]) and any("unseen" in n and "not here to compare" in n for n in got["notes"])
   and not any("stamped" in n for n in got["notes"]), "  a cancelled run that may be live, and a tip not here: told apart, no proof; a cleared wait is none")
ok(any("onmaingone" in n and "every tip it was seen at is on" in n for n in got["notes"]), "  a tip on main, its branch gone from origin: no proof, and said")
ok(any("badword" in n and "repo word does not read" in n for n in got["notes"]), "  a predecessor whose repo word does not read is said")
ok("1 parked (0 for the owner), 3 queued behind a dead branch, 0 built" in lift("--cleared", "--dry-run")[1], "  a blocked job is counted as queued, not parked")
d = rows.get("dead-next") or {}
ok(d.get("row") == "after" and d.get("kind") == 8 and d.get("actor") == "skipper" and d.get("at") == NOW - 9000
   and "claude/laptop/2026-12-24-dead" in d.get("said", ""), "  kind 8, the skipper's, dated by its put, its predecessor named")
ok(state() == was, "  no judgement kept: no after-seen, no landed proof, no stamp")
fleet(dict(es, twin=dict(es["dead"], state="queued")))
ok("dead-next" not in {r["key"] for r in listed()[1]["parks"]}, "  a newer entry of the predecessor's branch: not dead")
fleet(es)
PRS.write_text(json.dumps({es["dead"]["branch"]: [{"number": 7, "state": "open"}]}))
rc, got = listed()
ok("dead-next" not in {r["key"] for r in got["parks"]} and any("pull request is open" in n for n in got["notes"]), "  its pull request open: no proof")
REG.write_text(json.dumps({"repos": {}, "scopes": {"zephyrine": {"confidential": True, "repos": ["zephyrine-app"], "berths": ["laptop"],
                                                                "queue_repo": "zephyrine-app"}}}))
rc, text, _ = lift("--cleared", "--dry-run")
ok(rc == 4 and "not read: scope=%s: its shared store" % q.scope_hex("zephyrine") in text and "dead-next" not in text and "zephyrine" not in text,
   "  a scope's shared store this host does not reach: partial, and no predecessor judged")
REG.write_text("{}")
PRS.write_text("{}")


def dead_next(**env):
    got = listed(**env)[1]
    return "dead-next" in {r["key"] for r in got["parks"]}, " ".join(n for n in got["notes"] if "-dead" in n)


said = dead_next(LANDED_PRS="")
ok(not said[0] and "GitHub was not asked" in said[1], "  an origin GitHub is not asked of: no proof, and said (%s)" % said[1])
for ago, live in ((3600, True), (5 * 86400, False)):
    fleet(dict(es, dead=dict(es["dead"], running_on="buildbox", seen_at=NOW - ago)))
    said = dead_next()
    ok(said[0] is not live and ("may still be live" in said[1]) is live, "  a cancelled run last seen %d h ago: %s" % (ago // 3600, "may be live" if live else "over"))
fleet(es)
dead = es["dead-next"]["after"][0]
kept.write_text(json.dumps({"landed %s %s" % (es["dead-next"].get("id") or "dead-next", dead["branch"]): "proved"}))
ok(not dead_next()[0], "  a landing the claim proved and kept here: not dead")
kept.write_text(json.dumps({"%s %s" % (es["dead-next"]["repo"], dead["branch"]): [{"sha": "c" * 40, "fork": dead["fork"]}]}))
said = dead_next()
ok(not said[0] and "not here to compare" in said[1], "  a later sighting of the claim's is judged too (%s)" % said[1])
kept.unlink()
nopush = "claude/laptop/2026-12-24-nopush"
git("branch", nopush, dead["seen"])
fleet({"np": dict(es["never"], branch=nopush), "np-next": entry("np-next", 2, state="queued", after=[{"branch": nopush}])})
rc, got = listed()
ok(not got["parks"] and any("never seen on origin" in n for n in got["notes"]), "  cancelled before any push, its ref here alone: no proof (%s)" % got["notes"])
fleet(es)
lm = q.landed_mod()
merged = {"number": 9, "state": "closed", "merged_at": "2026-12-24T10:00:00Z", "base": {"ref": "main"}, "head": {"sha": dead["seen"], "ref": dead["branch"]}}
answers = [[{"number": 9, "state": "open"}], [merged], [merged]]
with patch.object(lm, "_prs", lambda *a: answers.pop(0)):
    said = lm.judge(str(REPO), dead["branch"], [dead["seen"]], dead["seen"], github=True, probe=True)
ok(said[0] == "landed" and not answers, "  its pull request merged between the two reads: landed (%s)" % (said[:2],))
PRS.write_text("{")
rc, got = listed()
ok("dead-next" not in {r["key"] for r in got["parks"]} and any("could not be told" in n and "-dead" in n for n in got["notes"]),
   "  GitHub's word unread: no proof, and said (%s)" % got["notes"])
PRS.write_text("{}")
torn = local("plain", "p", "{")
rc, got = listed()
ok(rc == 4 and [r["key"] for r in got["parks"]] == ["alive"] and any("11 queued jobs" in n for n in got["notes"]),
   "  a store unread: no predecessor is judged dead (%s)" % got["notes"])
torn.unlink()
zbad = local("plain", "zbad", dict(es["dead"], repo=["x"]))
rc, got = listed()
ok(rc == 4 and [x["what"] for x in got["unread"]] == ["local=plain:zbad"] and "dead-next" not in {r["key"] for r in got["parks"]}
   and any("dead-next" in n and "does not read" in n for n in got["notes"]), "  a torn predecessor is named itself, its successor untold (%s)" % got["unread"])
zbad.unlink()
cross = entry("cross-next", 7, state="queued", after=[dict(es["dead-next"]["after"][0], repo=str(REPO))], repo=str(W / "elsewhere"))
fleet({"dead": es["dead"], "cross-next": cross})
os.environ.update(CLAUDE_REPOS_JSON=str(REG), LANDED_PRS=str(PRS))
reads, real = [], common.read_registry


def tearing(*a):
    reads.append(1)
    return real(*a) if len(reads) == 1 else (None, True)


with patch.object(q.common, "read_registry", tearing):
    got = q.redrive_lib().survey(SimpleNamespace(**vars(q)), NOW)
ok([r["key"] for r in got["parks"]] == ["cross-next"] and not got["partial"],
   "  a predecessor in another repo, judged by the registry's one read (%d, %s)" % (len(reads), got["notes"] + got["unread"]))

print("S4: one conditional operation, or the entry as it was")
rd, qb, S, clock = q.redrive_lib(), q.queue_blame(), q.Fleet(str(T / "queue.git")), [NOW]
A, B, W10 = "a" * 40, "b" * 40, 600
patch.object(q, "now", lambda: clock[0]).start()
patch.object(q, "handback_bounds", lambda: {"wait": W10, "wait_max": 7200, "park": 5}).start()
said = []
patch.object(q, "event", lambda kind, **kw: said.append((kind, kw))).start()


def ns():
    return SimpleNamespace(**vars(q))


def at(k="r", s=S):
    return s.entries()[k]


def put(e):
    fleet({"r": e})
    q._FRESH.clear()


def go(act, e=None, s=S, dry=False, **kw):
    return rd.commit(ns(), s, rd.operation(ns(), s, "r", e or at(s=s), act, **kw), dry=dry)


def refused(e, act, why, note, **kw):
    put(e)
    was = at()
    got = go(act, was, **kw)
    ok(got.startswith(why) and at() == was, "  %s: %s, and the entry as it was" % (note, got))


def blip(**kw):
    park = dict({"code": "other", "why": "HTTP 503 from the routing service", "at": NOW - 3600, "wake": None}, **kw.pop("park", {}))
    ran = [{"i": 0, "n": 5, "host": "buildbox", "at": 1, "end": 2, "outcome": "failed", "cls": "unknown", "code": "other", "session": "s1"}]
    return entry("blip", 5, park=park, **dict(dict(history=ran, step_since=0, needs=["keep"], priority="high", attempts=3), **kw))


def stop(code="G1", **kw):
    return entry("stop", 5, "finish", dict({"code": code, "wake": "lander", "at": NOW - 3600}, **kw.pop("park", {})), **kw)


def rid():
    return at()["redrive"]["held"]


put(blip(vendor_end_session="s1", refused_by={"buildbox": 9}, host="buildbox", pin_kind="typed",
         after=[{"branch": "x"}]))
was = at()
ok(go("wake", was, tip=A, why="it answers again", dry=True) == "dry" and at() == was, "  a dry proposal writes nothing")
ok(go("wake", was, tip=A, why="it answers again") == "queued", "  a proved wake is taken")
e = at()
ok(e["state"] == "queued" and e["job_id"] == was["job_id"] and all(e[f] == was[f] for f in (
    "history", "step_since", "priority", "queued_at", "host", "pin_kind", "after", "lease_n", "needs")), "  the same step, its place, rank, pin and history kept")
ok(e["attempts"] == 0 and e["woke_n"] == 1 and e["woke"]["wake"] == "redrive" and e["actor"] == "sweep"
   and not {"tip", "park", "vendor_end_session", "refused_by", "vendor_wake"} & set(e), "  its end's words and claim counters go, and no resume is claimed")
ok([kw.get("tip") for k, kw in said] == [A, A], "  its events say the commit it proved")
ok(e["redrive"]["tries"] == {A + " other": {"n": 1, "waits": 0, "at": NOW}}, "  one try is spent in the same write")
ok(go("wake", was, tip=A) == "moved" and go("wake", tip=A).startswith("refused: not parked"), "  a second mover of the same read loses")
put(blip(vendor_pending_built=True, history=[]))
go("wake", tip=A, why="again")
ok(at().get("vendor_wake") == "redrive transient: again" and "woke" not in at(), "  a build an end proved resumes, and a step that never ran is not said to have run")
end = {"outcome": "held", "built": True, "end_reason": "HTTP 503 from the routing service", "ended": NOW - 3600, "failure_class": "unknown"}
for built in (True, False):
    e = blip(state="running", running_on="buildbox", claimed_by="buildbox", session="s2", provider="codex")
    e.pop("park")
    cond = {"id": e["id"], "job_id": e["job_id"], "lease_n": 5}
    fleet({"r": e})
    q._FRESH.clear()
    got = S.do([q.vendor_end_settle("r", e, dict(end, built=built), e["repo"], "buildbox", "r", cond, {}, end["end_reason"], False)], "held", defer=False)
    clock[0] = NOW + 7200
    ok(at()["state"] == "parked" and go("wake", tip=A, why="again") == "queued" and at().get("vendor_wake") == ("redrive transient: again" if built else None),
       "  a held run's wake resumes only what it built: %s (%s)" % (built, got))
    clock[0] = NOW
put(blip(vendor_wake="remedy merge: settled"))
go("wake", tip=A, why="again")
ok(at().get("vendor_wake") == "redrive transient: again", "  so does one whose earlier wake still owes its resume")

with patch.object(hc, "leaks", lambda text, registry=None: "a scope's name" if "zephyrine" in text else ""):
    put(blip(park={"code": "zephyrine-503"}, vendor_pending_built=True))
    go("wake", tip=A, why="zephyrine answers")
ok(at().get("vendor_wake") == "redrive transient: transient", "  a name in the code or the reason never reaches the builder (%s)" % at().get("vendor_wake"))
torn = dict(blip(), redrive=[1])
ok([rd.apply(q, dict(torn), rd.operation(ns(), S, "r", torn, act, tip=A, result="failed"))[1][:22] for act in ("wake", "close")]
   == ["refused: it does not r"] * 2, "  a record that does not read is refused, not raised")

for park in (None, {}):
    torn = dict(blip(), redrive={"held": {"start": {"rid": "a" * 32, "park": park}}})
    ok(rd.apply(q, dict(torn), rd.operation(ns(), S, "r", torn, "close", rid="a" * 32, result="failed"))[1].startswith("refused"), "  nor is a hold with a park like %s" % park)

put(blip(vendor_pending_built=True))
go("wake", tip=A)
ok(at().get("vendor_wake") == "redrive transient", "  one with no reason said names its row alone")

print("  what no pass may move")
refused(blip(park={"code": "cap", "cls": "person"}), "wake", "refused: it waits for the owner", "the owner's park", tip=A)
refused(blip(park={"why": "open for the owner: docs/x.md D1"}), "wake", "refused: it waits for the owner", "the owner's words over a transient's", tip=A)
refused(blip(park={"code": "no-commit"}), "wake", "refused: no wake of a park like this", "a row with no wake", tip=A)
refused(stop(), "wake", "refused: no wake", "a finish has no wake", tip=A)
refused(blip(), "start", "refused: no start", "a build has no start", tip=A)
refused(stop(park={"wake": None}), "start", "refused: no start", "a stop that is not the lander's", tip=A)
refused(blip(), "wake", "refused: malformed", "a tip that is no commit", tip="main")
refused(blip(), "lift", "refused: malformed", "an act off the list", tip=A)
for f, v in (("person", True), ("migration", "id-blip"), ("fields", {"state": "queued"}), ("queued_op_at", 1), ("keep_on", "buildbox"), ("hold_off", "hostz"), ("actor", "person"), ("code", "G1"), ("by", "person"), ("at", None), ("rid", "x")):
    refused(blip(), "wake", "refused: ", "a wake carrying %s" % f, tip=A, **{f: v})
refused(blip(), "wake", "moved", "another job's", tip=A, job_id="f" * 32)
refused(blip(redrive={"tries": {A + " other": {"n": "0"}}}), "wake", "refused: it does not read", "a spend that does not read", tip=A)
refused(blip(park={"at": None}), "wake", "refused: its park carries no time", "a park with no time", tip=A)
refused(blip(park={"at": NOW - W10 + 1}), "wake", "refused: not due", "one second early", tip=A)
for more in ({"running_on": "buildbox"}, {"park": {"live_on": "buildbox"}}):
    refused(blip(**more), "wake", "refused: a run of it", "a run that may be live", tip=A)
SNAP = {"ref": "refs/wip/x", "sha": B, "behind": False}
for more in ({"vendor_snapshot": dict(SNAP, pushed=True)}, {"vendor_snapshot": SNAP}, {"vendor_snapshot_completion": {"sha": B}},
             {"vendor_snapshot_behind": True}, {"host": "buildbox", "pinned_why": "held work"}):
    refused(blip(**more), "wake", "refused: it holds work", "work not taken in (%s)" % ", ".join(more), tip=A)
refused(stop(land_put={"at": NOW - 3600, "n": 1, "started": True}), "start", "refused: another put", "a landing already put", tip=A)
refused(blip(woke_n=2), "wake", "refused: its wakes are spent", "WAKE_MAX is tighter than three tries", tip=A)
hard = [{"i": i, "n": i, "host": "h%d" % i, "cls": "unknown", "code": "x"} for i in range(5)]
refused(blip(history=hard), "wake", "refused: its step's attempts", "a spent step", tip=A)
put(blip())
with patch.object(S, "push", lambda *a, **kw: ("down", "no answer")):
    try:
        S.do([rd.operation(ns(), S, "r", at(), "wake", tip=A)], "x")
        ok(False, "  an unanswered op raises")
    except q.Unreachable:
        ok(not q.outbox_ops(), "  a home that does not answer: raised, never outboxed, whatever its caller asked")
ok(rd.commit(ns(), S, dict(rd.operation(ns(), S, "r", at(), "wake", tip=A), store="scope=1")).startswith("refused"), "  another store's op is not this one's")

with patch.object(S, "do", side_effect=OSError("no space left")):
    ok(go("wake", at(), tip=A) == "unconfirmed", "  nor does a disk that refused the write")

cut = [{"i": i, "n": i, "host": "h%d" % i, "cls": "unfinished", "code": "cut"} for i in range(3)]
refused(blip(history=cut), "wake", "refused: its step's unfinished", "a step past its unfinished runs", tip=A)
put(stop(history=cut))
ok(go("start", tip=A) == "reserved", "  a landing's three stops are no such step")

print("  reservations: one winner, and an end for that one alone")
put(stop())
was, other = at(), q.Fleet(S.url)
real, said[:] = other.push, []


def beaten(*a, **kw):
    """The other client commits between this one's read and its push."""
    with patch.object(other, "push", real):
        ok(go("start", was, tip=A) == "reserved", "  the first client's start is reserved")
        return real(*a, **kw)


with patch.object(other, "push", beaten):
    ok(go("start", was, s=other, tip=A) == "moved", "  the second client's push loses, reads again and is refused")
ok(at()["state"] == "parked" and [k for k, _ in said] == ["redrive-accepted"], "  still parked, one accepted event (%s)" % said)
ok(go("start", tip=A).startswith("busy: a start of it is reserved"), "  its end unknown: no second start")
one = rid()["start"]["rid"]
ok(go("close", rid="0" * 32, result="failed") == "stale" and go("close", rid=one, result="sent").startswith("refused"),
   "  another reservation's end, or a send's word, closes nothing")
ok(go("close", rid=one, result="wait") == "closed" and at()["redrive"]["tries"][A + " G1"] == {"n": 0, "waits": 1, "at": NOW},
   "  a confirmed wait gives the try back and keeps the delay")
ok(go("start", tip=A).startswith("refused: not due"), "  so the next start waits")
clock[0] = NOW + 2 * W10
for n in (1, 2, 3):
    ok(go("start", tip=A) == "reserved" and go("close", rid=rid()["start"]["rid"], result="failed" if n < 3 else "started") == "closed", "  try %d" % n)
    clock[0] += 7200
ok(go("start", tip=A).startswith("refused: its 3 tries are spent"), "  the fourth is refused")
ok([k for k, _ in said][-1] == "redrive-started", "  a start confirmed is an event of its own")
e = at()
ok(go("start", tip=B) == "reserved" and at()["redrive"]["tries"][A + " G1"] == e["redrive"]["tries"][A + " G1"], "  a new commit has its own three")
go("close", rid=rid()["start"]["rid"], result="failed")
clock[0] += 7200
ok(go("start", tip=A).startswith("refused: its 3 tries are spent"), "  back at the old commit its count stands")
put(stop())
push = S.push
with patch.object(S, "push", lambda *a, **kw: (push(*a, **kw), ("down", "the reply was lost"))[1]):
    ok(go("start", tip=A) == "unconfirmed" and "start" in rid(), "  a reply lost after the write: unconfirmed, the reservation there")
ok(go("start", tip=A).startswith("busy") and go("send").startswith("busy"), "  and nobody may start on it, or ask about it")
one = rid()["start"]["rid"]
S.do([{"op": "unpark", "key": "r", "person": True, "at": NOW}], "its put took the park", defer=False)
said[:] = []
ok(go("close", rid=one, result="started") == "closed" and (said[-1][1]["code"], said[-1][1]["tip"]) == ("G1", A),
   "  a start closed after its park went says the stop and the commit it was for")

print("  one second, two parks: an old proof, refund or receipt is no word on the new one")
park = {"code": "G1", "wake": "lander", "at": NOW - 3600, "cls": "person", "by": "buildbox", "why": "words of stop"}
clock[0] = NOW


def repark():
    got = S.do([{"op": "unpark", "key": "r", "person": True, "at": NOW - 3600}], "answered", defer=False) + S.do(
        [{"op": "set", "key": "r", "fields": {"state": "parked", "park": dict(park)}}], "parked again", defer=False)
    ok(got == ["queued", "set"], "  parked again in the same second (%s)" % got)


put(stop(park=park))
repark()
was = at()
ok(go("start", tip=A) == "reserved", "  a start is reserved on the first park")
one = rid()["start"]["rid"]
repark()
ok(at()["park"] == was["park"] and at()["park_gen"] == was["park_gen"] + 1, "  the two parks read alike, bar their number")
ok(go("start", dict(at(), park_gen=was["park_gen"]), tip=A) == "moved", "  the first park's proof is refused on the second")
ok(go("close", rid=one, result="wait") == "closed" and at()["redrive"] == {"tries": {A + " G1": {"n": 0, "waits": 1, "at": NOW}}, "held": {}, "closed": [one]},
   "  its confirmed wait gives the try back all the same: the budget is the commit's, not the park's")
ok(go("close", rid=one, result="wait") == "closed already" and at()["redrive"]["tries"][A + " G1"]["n"] == 0, "  once, and a second word of it is told so")
clock[0] += 2 * W10
was = at()
ok(go("start", tip=A) == "reserved", "  so the new park's own start may go")
S.do([{"op": "set", "key": "r", "fields": {"lease_n": 6}}], "a number a put raised", defer=False)
clock[0] += 7200
ok(go("start", was, tip=A) == "moved" and go("start", tip=A).startswith("busy") and go("send").startswith("busy"),
   "  a changed lease refuses the old read; with no run of it, the old start stands")
S.do([{"op": "set", "key": "r", "fields": {"history": [{"i": 0, "n": 6, "host": "buildbox", "session": "s-later", "cls": "host", "code": "disk"}]}}], "a later run", defer=False)
copied = {}
rd.carry(copied, at())
first = rid()["start"]["rid"]
ok("start" not in copied["redrive"]["held"] and go("start", tip=A) == "reserved", "  a later run settles it, on a copy without that history too")
ok(first in at()["redrive"]["closed"] and rid()["start"]["rid"] != first, "  the start it replaced is listed as let go")
many = {"redrive": {"held": {}, "closed": [first] + ["%032d" % i for i in range(15)]}}
old = {"redrive": {"held": {"start": {"rid": first, "at": 1, "park": {"lease": 5}}}, "closed": ["%032d" % i for i in range(20, 30)]}}
rd.carry(old, many)
ok(old["redrive"]["held"] == {} and len(old["redrive"]["closed"]) == 16, "  nor does a merge whose list is cut bring one back")

put(entry("ask", 5, park={"code": "no-commit", "at": NOW - 10}))
clock[0] = NOW
ok(go("send") == "reserved" and at()["state"] == "parked" and at()["redrive"]["relays"] == {A + " no-commit": {"n": 1, "waits": 0, "at": NOW}}
   and "tries" not in at()["redrive"], "  a first ask is due at once, on a budget of its own, and the job stays parked")
one = rid()["send"]["rid"]
ok(go("send").startswith("refused: not due"), "  the next waits the first bound")
clock[0] += W10
ok(go("send") == "reserved" and go("close", rid=one, result="sent") == "closed already" and not rd.receipt(q, at()), "  a late word of the first is no receipt of the second")
ok(go("close", rid=rid()["send"]["rid"], result="sent") == "closed" and rd.receipt(q, at()), "  a proved delivery is the park's receipt")
clock[0] += 7200
ok(go("send").startswith("refused: delivered already"), "  and no second ask goes out")
S.do([{"op": "unpark", "key": "r", "person": True, "at": NOW}], "answered", defer=False)
ok("redrive_receipt" not in at() and at()["redrive"]["relays"][A + " no-commit"]["n"] == 2, "  the receipt goes with the park, the count stays")
new = {f: v for f, v in entry("ask", 1).items() if f in ("repo", "branch", "topic", "tip")}
S.do([{"op": "put", "key": "r", "person": True, "entry": dict(new, id="id-2", key="r", state="queued", kind="build", queued_at=NOW, put_at=NOW,
                                                              job_id="e" * 32, step=1, step_since=0, history=[], lease_n=0)}], "put again", defer=False)
ok(at()["id"] == "id-2" and at()["job_id"] == entry("ask", 5)["job_id"] and at()["redrive"]["relays"][A + " no-commit"]["n"] == 2,
   "  a person's put over the job keeps its count")
nxt = dict(at(), next={"id": "id-3", "branch": new["branch"], "repo": new["repo"]})
q.ledger_take_next(nxt, nxt["next"], "-", NOW)
ok(nxt["redrive"] == at()["redrive"] and nxt["step"] == 2, "  so does its next step")
put(entry("ask", 5, tip=None, park={"code": "no-commit", "at": NOW - 10}, redrive={"relays": {A + " no-commit": {"n": 3, "waits": 0, "at": 1}}}))
ok(go("send").startswith("refused: its 3 tries are spent"), "  a tip nobody read opens no new budget")
refused(entry("ask", 5, tip=None, park={"code": "no-commit"}, redrive={"relays": {"odd": {"n": 1, "waits": 0, "at": 1}}}), "send",
        "refused: it does not read", "a budget whose key does not read")
put(entry("ask", 5, park={"code": "land", "wake": "landed"}, history=[{"outcome": "built", "kind": "build:claude"}]))
ok(go("send").startswith("refused: built work"), "  built work is never asked about")

print("  the breaker's replay: only leaving the park frees the job's evidence")


def replay(act, tie=False):
    """The breaker's state from the log of three builds: r parked as its own fault, then ACT, then failures on one host."""
    t, moves, es = 1000, [], {}

    def op(o, when):
        got, _ = q.apply_changes(es, [dict(o, actor="sweep")], lines := [])
        moves.extend(dict(m, at=when, host="laptop", key="fleet:" + str(m.get("key")), **({"n": m["lease_n"]} if m.get("move") == "claim" else {})) for m in lines)
        return got[0][1]

    def fail(k, when, cls="host", code="disk", **kw):
        op({"op": "claim", "key": k, "host": "buildbox", "at": when}, when)
        return op({"op": "settle", "key": k, "host": "buildbox", "n": es[k]["lease_n"], "job_id": es[k]["job_id"], "outcome": "failed",
                   "cls": cls, "code": code, "at": when, **kw}, when)
    for i, k in enumerate(("r", "s2", "s3")):
        e = entry(k, 0, state="queued", key=k, history=[], step=1, step_since=0, lease_n=0, put_at=t, needs=[])
        op({"op": "put", "key": k, "entry": dict(e, job_id="%032x" % (i + 1))}, t)
    ok(fail("r", t + 1, "job", "other", park_why="HTTP 503 from the routing service") == "parked", "  settled into its park")
    clock[0] = t + 2 * W10
    if act == "send":
        es["r"]["park"]["code"] = "no-commit"
    got = op(rd.operation(ns(), S, "r", es["r"], act, **({"tip": A} if act == "wake" else {})), clock[0])
    line = moves[-1]
    ok(line["word"] == "redrive" and line["by"] == "sweep" and line["act"] == act and line["job_id"] == es["r"]["job_id"], "  its line says the pass moved it (%s: %s)" % (act, got))
    parked = dict(qb.fold_moves(moves, entries=None, now=clock[0])["job_parks"])
    if act == "wake":
        at_wake = len(moves) - 1
        for i, k in enumerate(("r", "s2", "s3")):
            fail(k, clock[0] + (0 if tie else 10) + i)
        if tie:   # another host claimed it in the wake's own second, and its line sorts first
            moves[at_wake], moves[at_wake + 1] = moves[at_wake + 1], moves[at_wake]
    return parked, qb.fold_moves(moves, entries=None, now=clock[0] + 60)


parked, st = replay("send")
ok(parked == {"r": "job"}, "  an ask leaves it parked, and its evidence with it (%s)" % parked)
parked, st = replay("wake")
ok(parked == {}, "  the wake frees it")
ok(st["health"]["buildbox|build:claude"]["state"] == "open", "  so its next failure on a sick host counts: the third trips the breaker")
ok(replay("wake", tie=True)[1]["health"]["buildbox|build:claude"]["state"] == "open", "  a claim of the wake's own second, folded first, changes none of that")
trial = [{"at": 5, "key": "fleet:r", "move": "claim", "claimed_by": "buildbox", "kind": "build", "arm": "claude", "n": 6, "job_id": "d", "state": "claimed"},
         {"at": 5, "key": "fleet:r", "word": "redrive", "act": "wake", "state": "queued"}]
cleared = []
with patch.object(qb, "clear_trial_for_key", lambda st, k: cleared.append(k)):
    qb.fold_moves(trial, entries=None, now=9)
    ok(not cleared, "  a wake's line of a later claim's second clears no trial of that claim")
    qb.fold_moves([dict(trial[1], at=6)], entries=None, now=9)
ok(cleared, "  and one of its own second does")
print("S5: the switch, and what holds a pass")
for f in [f for f in os.environ if "UNATTENDED" in f or f == "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"]:
    os.environ.pop(f)   # a dispatched run's own marks: these cases are an attended caller's, bar the one that says so
os.environ["DISPATCH_HOST"] = "laptop"
REG.write_text("{}")
CFG, BRAKE, CTL = common.CONFIG / "wharf-runs", Path(os.environ["HOME"]) / ".studio-brake", W / "launchctl"


def setting(key, text=None):
    if text is None:
        (CFG / key).unlink(missing_ok=True)
    else:
        (CFG / key).write_text(text + "\n")


def verb(*args, **env):
    rc, out, err = lift("--cleared", *args, **env)
    return rc, out + err


fleet(PARKS)
was = state()
rc, text = verb(CLAUDE_UNATTENDED="1")
ok(rc == 2 and "unattended" in text and lift("--cleared", "--dry-run", CLAUDE_UNATTENDED="1")[0] == 0 and state() == was,
   "  an unattended session: refused, though it may list (%s)" % text)
ok(verb()[0] == 0 and "redrive is dry: 0 moved, 0 proposed, 8 stay, 0 carded" in verb()[1],
   "  with no line the switch is dry, and a host with no Talk key asks nobody, of the 60 h G4 either")
for word, rc_want, words in (("off", 3, "redrive is off"), ("on", 0, "redrive is on: 0 moved, 0 proposed, 7 stay, 2 carded"), ("maybe", 0, "redrive is dry")):
    setting("redrive", word)
    rc, text = verb()
    if word == "on":
        ok(rc == rc_want and words in text and "card fleet:a:" in text and "card fleet:j:" in text and state()[1] != was[1], "  on: %s" % text.splitlines()[-1])
        rc2, text2 = verb()
        ok(rc2 == 0 and "redrive is on: 0 moved, 0 proposed, 8 stay, 0 carded" in text2, "  on again: 60 h G4 and owner cap carded once (%s)" % text2.splitlines()[-1])
        fleet(PARKS)
        (q.qdir() / "cards.json").unlink(missing_ok=True)
        was = state()
    else:
        ok(rc == rc_want and words in text and state()[1] == was[1], "  %s: %s" % (word, text.splitlines()[-1]))
    ok("wharf-runs/redrive is %s" % (word if word != "maybe" else "dry") in lift("--cleared", "--dry-run")[1], "  the listing always lists, and says the switch")
setting("redrive")
src = (Path(QB).parent / "wharf").read_text()
ok('"%s"' % rd.BRAKE_FILE in src and '"%s"' % rd.BRAKE_KEY in src, "  the brake is the one wharf reads")
psbin = W / "psbin"
psbin.mkdir()


def job(listed_as, stat):
    """launchctl's answer about the brake's job (None: it knows none), and ps's about its process."""
    CTL.write_text("#!/bin/sh\n" + ("exit 113\n" if listed_as is None else "printf '%%s\\n' '%s'\n" % listed_as))
    (psbin / "ps").write_text("#!/bin/sh\nprintf '%%s\\n' '%s'\n" % stat)
    CTL.chmod(0o755), (psbin / "ps").chmod(0o755)
    with patch.dict(os.environ, WHARF_LAUNCHCTL=str(CTL), PATH="%s:%s" % (psbin, os.environ["PATH"])):
        return rd.brake(ns())


ok(rd.brake(ns()) == "", "  no file and no job named: no brake")
setting("brake-label", "org.example.brake")
RUNS = '"PID" = 4242;'
for answer, want in (((RUNS, "S"), ""), ((RUNS, "T"), "the studio brake holds"), (('"Label" = "x";', ""), ""), ((None, "S"), "whether the studio brake"),
                     ((RUNS, ""), "whether the studio brake"), (("", "S"), "whether the studio brake")):
    got = job(*answer)
    ok(got.startswith(want) and bool(got) is bool(want), "  its job %s: %r" % (answer, got))
with patch.dict(os.environ, WHARF_LAUNCHCTL=str(W / "nothing")):
    ok("could not be told" in rd.brake(ns()), "  a probe that cannot run is no word that the brake is off")
with patch.object(sys, "platform", "linux"):
    ok(rd.brake(ns()) == "", "  off a Mac there is no launchd job to stop, whatever the key says")
with patch.object(sys, "platform", "darwin"):
    ok("does not list its job" in rd.brake(ns()), "  on one, a job launchd does not list is no clear")
setting("brake-label")
(CFG / "brake-label").mkdir()
ok("does not read" in rd.brake(ns()), "  nor is a key that does not read")
(CFG / "brake-label").rmdir()

A1, B1 = "a" * 40, "b" * 40
asked = []


def moves(why="it answers again", tip=A1, act="wake", effect=None):
    def prove(q_, s, k, e, until):
        asked.append(k)
        return dict({"why": why}, **({} if act == "send" else {"tip": tip})) if isinstance(why, str) and why else [why]
    return rd.Handler(act, prove, effect)


def handlers(**rows):
    return patch.dict(rd.HANDLERS, {k.replace("_", "-"): v if type(v) is tuple else (v,) for k, v in rows.items()}, clear=True)


def old(topic, hours, **kw):
    """A park a recovered service would free, HOURS old."""
    e = blip(park=dict({"at": NOW - int(hours * 3600)}, **kw.pop("park", {})))
    return dict(e, id="id-" + topic, job_id="%032x" % zlib.crc32(topic.encode()), topic=topic, branch="claude/laptop/2026-12-24-" + topic,
                **dict({"park_gen": 1}, **kw))


def by_hand():
    """(exit, the pass) of the verb itself, in this process."""
    asked.clear()
    q._FRESH.clear()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = q.cmd_lift(SimpleNamespace(cleared=True, dry_run=False, json=True))
    return rc, json.loads(buf.getvalue())


def by_sweep():
    asked.clear()
    q._FRESH.clear()
    with patch.object(rd, "_said", lambda got: seen.append(got) or []):
        q.sweep_redrive()
    return seen.pop() if seen else None


def kept_states():
    return {k: e["state"] for k, e in S.entries().items()}


print("  the sweep's word for the lander's roads (S13)")
word = q.qdir() / rd.SEEN
start = tuple(rd.Handler("start", lambda *a: "no", lambda *a: "wait", road) for road in ("stop", "stand"))


def vouched(road="stop"):
    return rd.vouches(q.common, q.queue_blame(), road)


ok({h.road for moves in rd.HANDLERS.values() for h in moves if h.road} == {"stop", "restart", "stand"}, "  S14/S15 name all three complete roads")
with handlers():
    ok("no park handler serves" in vouched(), "  no handler names a road, so none is served")
with patch.dict(rd.HANDLERS, {"G1": start}, clear=True), patch.object(rd, "snapshots", lambda *a: ([], [])), \
        patch.object(rd, "chosen", lambda *a, **kw: []):
    for mode, hand in (("dry", False), ("off", False), ("on", True)):
        setting("redrive", mode)
        rd.run(q, hand=hand)
        ok(not word.exists() and vouched() is not None, "  a pass %s vouches for nothing" % ("by hand" if hand else "switched " + mode))
    with patch.object(rd, "stands", lambda q_, whole=True: "the brake"):
        rd.run(q)
    ok(not word.exists() and "no sweep's park pass" in vouched(), "  nor does one that was held")
    with patch.object(q.common, "read_registry", lambda *a: (None, "torn")):
        ok("registry" in rd.run(q)["held"] and not word.exists(), "  nor one whose scope registry does not read")
    rd.run(q)
    ok((vouched(), vouched("stand")) == (None, None) and "serves the restart road" in vouched("restart") and vouched("") is not None,
       "  a sweep's pass, switched on, vouches for the roads its handlers name alone")
    setting("redrive", "dry")
    ok("is not on here" in vouched(), "  until the switch leaves on")
word.unlink()
setting("redrive", None)

seen, clock[0] = [], NOW
print("  the order, the cap and the two callers")
AGES = {"m": 3, "z": 9, "c": 5, "k": 7}
fleet({k: old(k, h) for k, h in AGES.items()})
here = local("plain", "y", old("y", 6))
order = ["z", "k", "y", "c", "m"]
said.clear()
with handlers(transient=moves()):
    was = state()
    rc, hand = by_hand()
    ok(rc == 0 and [m["key"] for m in hand["moves"]] == order and {m["result"] for m in hand["moves"]} == {"dry"} and hand["left"] == 0
       and set(kept_states().values()) == {"parked"} and state()[1] == was[1], "  dry: every proposal, past the cap too, oldest first across the stores, and none made")
    ok([kw["key"] for k, kw in said if k == "redrive-dry"] == ["fleet:z", "fleet:k", "local=plain:y", "fleet:c", "fleet:m"], "  each is logged")
    ok(by_sweep() == hand, "  the sweep's pass is the hand's")
    listing = rd.survey(ns(), NOW)
    ok([r["key"] for r in listing["parks"] if r["proposal"] == "wake: it answers again"] == order, "  and the listing's proposals are theirs")
    with patch.object(rd, "PASS_BUDGET", -1):
        ok(all("time for proofs was spent" in r["stays"] for r in rd.survey(ns(), NOW)["parks"]), "  a listing out of time says so on each row")
    for text, cap in (("2", 2), (None, 3)):
        fleet({k: old(k, h) for k, h in AGES.items()})
        local("plain", "y", old("y", 6))
        setting("redrive", "on")
        setting("redrive-per-pass", text)
        got = by_hand()[1] if cap == 2 else by_sweep()
        ok([(m["key"], m["result"]) for m in got["moves"]] == [(k, "queued") for k in order[:cap]] and got["left"] == 5 - cap and asked == order[:cap],
           "  on: the %d oldest, whatever their store, and no proof asked past them (%s)" % (cap, got["moves"]))
    q._FRESH.clear()
    ok(kept_states() == {"z": "queued", "k": "queued", "c": "parked", "m": "parked"} and q.Local("plain").entries()["y"]["state"] == "queued", "  and only those moved")
    ok({e["actor"] for k, e in S.entries().items() if e["state"] == "queued"} == {"sweep"}, "  by the sweep, whoever ran it")
    setting("redrive", "off")
    ok(by_hand()[1]["held"].endswith("is off") and by_sweep() is None and not asked, "  off: nothing is asked")
here.unlink()
setting("redrive", "on")

print("  what a pass leaves alone")


def alone(e, words, note, k="transient", want=None, **kw):
    fleet({"r": e} if "state" in e else e)
    with handlers(**{k: kw.pop("h", None) or moves(**kw)}):
        got = by_sweep()
        row_ = next((r for r in rd.survey(ns(), clock[0])["parks"] if r["key"] == "r"), {})
    ok(not got["moves"] and words in row_.get("stays", "") and (want is None or bool(asked) is want), "  %s: %s" % (note, row_.get("stays")))
    return got, row_


alone(old("r", 2, park={"code": "cap", "cls": "person"}), "owner", "the owner's park, though its row had a handler", k="cap", want=False)
got, r = alone(old("r", 1 / 12), "not due", "a park inside its delay is not probed", want=False)
ok(r["next"] == NOW - 300 + W10 and "next try after" in "\n".join(rd._lines(r, NOW)), "  and the listing says when it is due")
alone(old("r", 2, redrive={"tries": {A1 + " other": {"n": 3, "waits": 0, "at": 1}}}), "3 tries are spent", "the budget of the commit it proved")
alone(old("r", 2, woke_n=2), "wakes are spent", "WAKE_MAX", want=False)
alone(old("r", 2, running_on="buildbox"), "may still be live", "a run that may be live", want=False)
alone(old("r", 2, park_gen=None), "older than the record", "a park that never said whether its run had built", want=False)
alone(old("r", 2), "does not read", "a proof that is neither a yes nor a reason", why=None)
alone(old("r", 2, redrive={"tries": None, "unread": []}), "does not read", "an unread spend", want=False)
alone({"r": old("r", 2), "t": dict(old("r", 2), state="queued", park=None)}, "another store or key holds this job too", "one job in two places", want=False)
alone(old("r", 2, fallback_store="scope=1", fallback_url="x"), "its shared store did not read", "a fallback whose store did not answer", want=False)
REG.write_text("{")
fleet({"r": old("r", 2)})
with handlers(transient=moves()):
    ok("registry" in by_sweep()["held"] and not asked, "  a registry that does not read: no fence can be judged")
    REG.write_text("{}")
    for name, fn, words in (("dark_wake", lambda: True, "DarkWake"), ("claims_here", lambda: False, "queue-mode is writes"),
                            ("caller_unattended", lambda: True, "unattended"), ("retirement_view", lambda cached=False: {"laptop": 1}, "retired")):
        with patch.object(q, name, fn):
            ok(words in by_sweep()["held"] and not asked, "  held: " + words)

    with patch.object(q, "claims_here", lambda: False), contextlib.redirect_stdout(io.StringIO()) as buf:
        rd.listing(ns())
    ok("the pass here: wharf-runs/redrive is on; it is held: this host's queue-mode is writes" in buf.getvalue(), "  the listing says a hold too")
    REG.write_text("{")
    asked.clear()
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        rd.listing(ns())
    REG.write_text("{}")
    ok(not asked and "nothing was probed: the scope registry does not read" in buf.getvalue() and "would now" not in buf.getvalue(), "  nor does it ask a proof the pass would not, with no registry to fence by")
    with patch.object(q, "caller_unattended", lambda: True), contextlib.redirect_stdout(io.StringIO()) as buf:
        rd.listing(ns())
    ok("it is held" not in buf.getvalue() and "redrive is on" in buf.getvalue(), "  an unattended caller's own limit is not the host's")
    with patch.object(q.common, "config_read", lambda name, real=q.common.config_read: (None, "PermissionError") if name == rd.HOME_KEY else real(name)):
        ok("retired could not be told" in by_sweep()["held"], "  held: a home's key that does not read, so no register to look in")
    (CFG / "builder-source").write_text("")
    ok("a builder's own home" in by_sweep()["held"] and not asked, "  held: a builder user, who cannot read the owner's brake")
    (CFG / "builder-source").unlink()

    def away(cached=False):
        raise q.Unreachable("no answer")
    with patch.object(q, "retirement_view", away):
        ok("could not be told" in by_sweep()["held"], "  held: a retirement nobody can read")
    BRAKE.write_text("")
    with patch.object(q, "landed_mod", side_effect=AssertionError("probed")):
        fleet(dict(es, r=old("r", 2)))
        got, view = by_sweep(), rd.survey(ns(), NOW, rd.brake(ns()))
        ok("brake" in got["held"] and not asked and any("is not asked while the studio brake holds" in n for n in view["notes"])
           and "its proof was not asked" in next(r for r in view["parks"] if r["key"] == "r")["stays"], "  the brake: the parks are listed, and nothing is probed")
        rc, text = verb()
        ok(rc == 3 and "held: the studio brake" in text, "  by hand, exit 3 (%s)" % text.strip())
        ok("nothing was probed: the studio brake holds" in lift("--cleared", "--dry-run")[1], "  the verb's listing says so")
    BRAKE.unlink()
    fleet({k: old(k, h) for k, h in AGES.items()})
    with rd._alone(ns()) as mine:
        ok(mine and "another pass" in by_hand()[1]["held"], "  one pass at a time on a host")

    print("  a pass cut short")

    def braking(q_, s, k, e, until):
        asked.append(k)
        if len(asked) == 2:
            BRAKE.write_text("")
        return {"tip": A1, "why": "again"}
    with handlers(transient=rd.Handler("wake", braking)):
        got = by_sweep()
    BRAKE.unlink()
    ok(len(got["moves"]) == 1 and "brake" in got["held"] and got["left"] == 3 and asked == ["z", "k"] and at("k")["state"] == "parked",
       "  the brake pulled during a park's proof stops the pass before that park's wake")
    fleet({k: old(k, h) for k, h in AGES.items()})

    def switched(q_, s, k, e, until):
        setting("redrive", "dry")
        return {"tip": A1, "why": "again"}
    with handlers(transient=rd.Handler("wake", switched)):
        got = by_sweep()
    ok("changed" in got["held"] and not got["moves"] and at("z")["state"] == "parked", "  so does the switch")
    setting("redrive", "on")
    fleet({k: old(k, h) for k, h in AGES.items()})
    ticks = [0]

    def slow(q_, s, k, e, until):
        asked.append(k)
        ticks[0] += 70
        return "the service does not answer"
    with handlers(transient=rd.Handler("wake", slow)), patch.object(rd.time, "monotonic", lambda: ticks[0]):
        firsts = [(by_sweep()["unexamined"], list(asked)) for _ in range(3)]
    ok(firsts == [(2, ["z", "k"]), (2, ["c", "m"]), (2, ["z", "k"])], "  slow proofs: the rest are counted, and the next pass starts at them (%s)" % firsts)
    with handlers(transient=rd.Handler("wake", slow)), patch.object(rd, "PASS_BUDGET", -1):
        ok([by_sweep() and list(asked) for _ in range(2)] == [["c"], ["m"]], "  with no time at all, one park a pass, each in its turn")
    (q.qdir() / "redrive-next.json").unlink()

    for fault in (RuntimeError("no"), SystemExit(2)):
        fleet({k: old(k, h) for k, h in AGES.items()})

        def crash(q_, s, k, e, until):
            if k == "z":
                raise fault
            return {"tip": A1, "why": "again"}
        with handlers(transient=rd.Handler("wake", crash)):
            got = by_sweep()
        ok([m["key"] for m in got["moves"]] == ["k", "c", "m"] and got["unread"] == [{"what": "fleet:z", "why": "its move failed (%s)" % type(fault).__name__}],
           "  a proof that crashes or exits costs its own park alone (%s)" % type(fault).__name__)
    left, real_snaps = [], rd.snapshots

    def timed(q_, s, k, e, until):
        left.append(until - ticks[0])
        return "no answer"

    def late_stores(*a):
        ticks[0] += 125
        return real_snaps(*a)
    fleet({k: old(k, h) for k, h in AGES.items()})
    with handlers(transient=rd.Handler("wake", timed)), patch.object(rd.time, "monotonic", lambda: ticks[0]), patch.object(rd, "snapshots", late_stores):
        by_sweep()
    ok(left == [rd.FIRST_S], "  stores that took the whole time leave the first park a proof's time (%s)" % left)
    (q.qdir() / "redrive-next.json").unlink()
    fleet({"a-bad": dict(old("bad", 1), park={"code": "other", "at": NOW, "why": ["x"]}, after=[1]), "m": entry("m", 2, state="queued", after=[{"branch": "x"}]),
           "x": dict(entry("x", 3, state="done"), branch="x"),   # an ended job of that branch: without one, no row
           "n": entry("n", 2, state="queued", after=[{"branch": "y"}])})
    with handlers(after=moves()), patch.object(rd, "ended_unlanded", lambda *a: (["x"], [], [])), \
            patch.object(q, "park_of", lambda e, real=q.park_of: real(e) if e.get("after") != [1] else 1 // 0):
        rows_ = [r[2] for r in rd.chosen(ns(), rd.snapshots(ns(), q.common.read_registry(), str)[0], [], str, q.common.read_registry())]
        ok(rows_ == ["m"] and "m" in [r["key"] for r in rd.survey(ns(), NOW)["parks"]], "  an entry that does not read hides no job behind a dead branch, as in the listing (%s)" % rows_)
        with patch.object(rd, "PASS_BUDGET", -1):
            ok(any("this listing's time was spent" in n for n in rd.survey(ns(), NOW)["notes"]), "  the listing's time bounds those too")
    fleet({"r": old("r", 2), "bad": dict(old("bad", 1), park={"code": "other", "at": 1e300, "why": ["x"]}, after=[1])})
    os.rename(T / "queue.git", T / "queue.away")
    here = local("plain", "y", old("y", 6))
    rc, got = by_hand()
    os.rename(T / "queue.away", T / "queue.git")
    q._DOWN.clear()
    ok("could not be told" in got["held"] and rc == 3 or (rc == 4 and [m["key"] for m in got["moves"]] == ["y"]), "  a home that does not answer: said, and only what is here could move (%d %s)" % (rc, got))
    here.unlink()

print("  one winner")
fleet({"r": old("r", 2)})
real_apply = rd.commit


def raced(q_, s, op, dry=False):
    """Another host's pass takes the park between this one's proof and its write."""
    with patch.object(rd, "commit", real_apply):
        real_apply(q_, s, dict(op, rid="c" * 32))
        return real_apply(q_, s, op, dry)


with handlers(transient=moves()), patch.object(rd, "commit", raced):
    got = by_sweep()
ok([m["result"] for m in got["moves"]] == ["moved"] and at()["woke_n"] == 1, "  the park is woken once, and the loser says it moved")
here = local("plain", "r", old("r", 2))
fleet({})
with handlers(transient=moves()), patch.object(q.os, "fsync", wraps=os.fsync) as synced:
    by_sweep()
ok(q.Local("plain").entries()["r"]["state"] == "queued" and synced.call_count >= 3, "  a host's own store: compared and swapped alike, and on disk before it is a yes (%d)" % synced.call_count)
here.unlink()

print("  a start and an ask: reserved, asked again, then closed by what happened")


def started(result, then=None):
    def effect(q_, s, k, e, op):
        sent.append((e["state"], e["redrive"]["held"][op["act"]]["rid"] == op["rid"]))
        if then:
            then()
        if isinstance(result, Exception):
            raise result
        return result
    return effect


for result, want, held_, n in (("started", "started", False, 1), ("failed", "failed", False, 1), ("wait", "wait", False, 0),
                               (None, "its end is not known", True, 1), (OSError("cut"), "its end is not known (OSError)", True, 1)):
    sent = []
    put(stop(park_gen=1))
    with handlers(G1=moves(act="start", effect=started(result))):
        got = by_sweep()
    e = at()
    ok([m["result"] for m in got["moves"]] == [want] and sent == [("parked", True)] and bool(e["redrive"]["held"]) is held_
       and e["redrive"]["tries"][A1 + " G1"]["n"] == n, "  a start that ends %s: %s, its try %s" % (result, want, "spent" if n else "given back"))
with handlers(G1=moves(act="start", effect=started("started"))):
    ok(not by_sweep()["moves"] and "its end not known" in rd.survey(ns(), NOW)["parks"][0]["stays"], "  one whose end is not known is not started again, and the listing says why")


def pulled(q_, s, op, dry=False):
    got = real_apply(q_, s, op, dry)
    if got == "reserved":
        BRAKE.write_text("")
    return got


for what, change, words in (("another park", {"park_gen": 2}, "its park changed"), ("the owner's", {}, "no longer the pass's"),
                            ("a live run's", {"running_on": "buildbox"}, "may still be live"), ("a job queued again", {"state": "queued"}, "its park changed")):
    def meanwhile(q_, s, op, dry=False):
        got = real_apply(q_, s, op, dry)
        if got == "reserved":
            put(dict(at(), **change))
        return got
    sent = []
    put(stop(park_gen=1))
    mine = [True, change != {}]   # what the choice asked, and what the read-back asks
    with handlers(G1=moves(act="start", effect=started("started"))), patch.object(rd, "commit", meanwhile), \
            patch.object(rd, "_mine", lambda q_, d: mine.pop(0) if mine else True):
        got = by_sweep()
    ok(not sent and words in got["moves"][0]["result"], "  a start whose park became %s after its reservation: %s" % (what, got["moves"][0]["result"]))
for act_ in ("start", "send"):
    sent = []
    put(stop(park_gen=1))
    with handlers(G1=moves(act=act_, effect=started("sent"))), patch.object(rd, "commit", pulled):
        got = by_sweep()
    BRAKE.unlink()
    e = at()
    ok(not sent and "held: the studio brake" in got["moves"][0]["result"] and not e["redrive"]["held"]
       and [r["n"] for r in e["redrive"]["tries" if act_ == "start" else "relays"].values()] == [0], "  a brake between the reservation and the %s: nothing goes out, and its try is given back" % act_)
sent = []
put(stop(park_gen=1))
push = q.Fleet.push
lost = [1]


def quiet(self, *a, **kw):
    got = push(self, *a, **kw)
    if not (lost and lost.pop()):
        return got
    q._DOWN[self.down_key()] = (rd.time.monotonic(), "the reply was lost")   # as a failed fetch leaves it, for a minute
    return "down", "the reply was lost"


with handlers(G1=moves(act="start", effect=started("started"))), patch.object(q.Fleet, "push", quiet), patch.object(rd.time, "sleep", lambda s: None):
    got = by_sweep()
q._DOWN.clear()
ok([m["result"] for m in got["moves"]] == ["unconfirmed"] and not sent and not at()["redrive"]["held"], "  a lost reply starts nothing, and what it left reserved is closed (%s)" % at()["redrive"])
fleet({k: dict(stop(park_gen=1, park={"at": NOW - 7200 - i}), id=k, job_id=str(i) * 32) for i, k in enumerate("abcd")})
with handlers(G1=(moves(why=0, act="start"), moves(act="send", effect=started("failed")))):
    got = by_sweep()
ok([(m["act"], m["result"]) for m in got["moves"]] == [("send", "failed")] * 3 and got["left"] == 1, "  failed asks spend the pass's cap as any act, and a row's second move goes where its first has no proof")

put(stop(park_gen=1))
dues = iter([NOW + 540, NOW + 1200])
with handlers(G1=(moves(act="start"), moves(act="send"))), patch.object(rd, "apply", lambda *a: (False, rd.NOT_DUE)), patch.object(rd, "next_at", lambda *a: next(dues)):
    ok(rd.survey(ns(), NOW)["parks"][0]["next"] == NOW + 540, "  a row of two moves is due at the sooner one")

put(stop(park_gen=1))
old_job = dict(at(), job_id=None)
ok(rd._apart(ns(), S, "r", old_job, [(S, {"r": old_job, "t": dict(old_job, branch="x")})]) == "", "  two entries older than job ids are not one job for it")

print("  the carried defects")
SPENT = {"tries": {A1 + " other": {"n": 2, "waits": 0, "at": 5}}, "held": {}, "closed": []}
put(old("r", 2, redrive={"tries": None, "unread": []}))
ok(go("close", rid="d" * 32, result="failed").startswith("refused: its spend"), "  a close on a copy whose spend did not read is no `stale`")
shared = dict(old("r", 2, redrive=SPENT), state=q.TRANSFERRING, local_owner="laptop", lease_n=9)
fleet({"r": shared})
back = local("plain", "r", old("r", 2, redrive={"tries": None, "unread": []}, fallback_store="fleet", fallback_url=S.url))
with handlers(transient=moves()):
    fleet({"r": {f: v for f, v in shared.items() if f != "redrive"}})
    ok(rd.survey(ns(), NOW)["parks"][0]["proposal"].startswith("wake"), "  a fallback whose store's copy was never redriven: the listing proposes its wake, as the pass makes it")
    fleet({"r": shared})
with handlers(transient=moves()):
    setting("redrive", "dry")
    ok([m["result"] for m in by_sweep()["moves"]] == ["dry"] and q.Local("plain").entries()["r"]["redrive"] == {"tries": None, "unread": []}
       and rd.survey(ns(), NOW)["parks"][0]["proposal"].startswith("wake"), "  a fallback parked with an unread spend: dry and the listing propose its wake, and write nothing")
    setting("redrive", "on")
    got = by_sweep()
    e = q.Local("plain").entries()["r"]
    back = local("plain", "r", old("r", 2, redrive={"tries": None, "unread": []}, fallback_store="fleet", fallback_url=S.url))
    here_store = type(q.Local("plain"))
    real_do = here_store.do

    def queued_first(self, ops, why, **kw):
        local("plain", "r", dict(self.entries()["r"], state="queued", park=None))
        return real_do(self, ops, why, **kw)
    with patch.object(here_store, "do", queued_first):
        late = by_sweep()
    ok(not late["moves"] and not late["unread"], "  one somebody queued meanwhile is left to them, and is no fault (%s)" % late)
ok([m["result"] for m in got["moves"]] == ["queued"] and e["redrive"]["tries"][A1 + " other"]["n"] == 3 and e["lease_n"] == 9,
   "  on: its store's count is read, and the wake is its third (%s)" % got)
back.unlink()
reads = [(["%s" % S.url], None), (None, "PermissionError")]
real_read = q.common.config_read
with patch.object(q.common, "config_read", lambda name: reads.pop() if name == rd.HOME_KEY and reads else real_read(name)):
    ok([x["what"] for x in rd.survey(ns(), NOW)["unread"]] == ["fleet"], "  a home's key that fails once is an unread fleet, whatever it reads next")
if os.geteuid():
    folder = q.cache() / "queue-local"
    folder.chmod(0o400)
    with patch.object(q, "local_stores", lambda: []):   # Python 3.14's is_dir() says no to a folder it may not look at
        ok("local=*" in [x["what"] for x in rd.survey(ns(), NOW)["unread"]], "  a folder of stores that lists and cannot be entered is unread on any Python")
    folder.chmod(0o700)

print("  inside the real sweep")
fleet({"r": old("r", 2)})
turns, asked[:] = [], []
CTX = ["--cap", "1", "--launchctl", str(T / "launchctl"), "--prefix", "org.example.claude", "--jobbin", str(Path(QB).parent / "dispatch")]


def sweeping(**kw):
    q._FRESH.clear()
    with patch.object(q, "claim", lambda ctx: turns.append(list(asked)) or []), contextlib.redirect_stdout(io.StringIO()) as buf, \
            patch.object(q, "kicks_mid_pass", lambda *a: turns.append(("kick", len(asked)))):
        return q.main(["sweep", *CTX]), buf.getvalue()


with handlers(transient=moves()):
    rc, text = sweeping()
ok(rc == 0 and turns[:3] == [[], ("kick", 0), ("kick", 1)] and asked == ["r"] and at()["state"] == "queued" and "redrive: wake fleet:r" in text, "  after its claim and a kick's, and a kick heard meanwhile is asked again (%s)" % text)
for fault in (RuntimeError("no"), SystemExit(2)):
    with patch.object(rd, "sweep", side_effect=fault):
        said.clear()
        ok(sweeping()[0] == 0 and "redrive-error" in [k for k, _ in said], "  one that raises or exits ends no sweep (%s)" % type(fault).__name__)
setting("redrive", "off")
with patch.object(rd, "run", side_effect=AssertionError("read")):
    said.clear()
    ok(sweeping()[0] == 0 and not [k for k, _ in said if k.startswith("redrive")], "  switched off it reads nothing")
setting("redrive")
setting("redrive-per-pass")

print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
