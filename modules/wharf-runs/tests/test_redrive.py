#!/usr/bin/env python3
"""park-wakes-redo S3: `dispatch-queue lift --cleared --dry-run` lists every park of the stores a host reaches, from
committed entries alone, and changes nothing. The cases run the verb itself on synthetic refs and repos.

Run by test_queue.sh, inside its scratch HOME, config dir and queue home:
    python3 test_redrive.py DISPATCH_QUEUE T
Every name is synthetic. Writes stay under T."""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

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

print("the options: one whole form alone, and no form that moves")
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
for args in ((), ("--cleared",), ("--dry-run",), ("--cleared", "--dry"), ("--cleared", "--dry-run", "fleet:a"),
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
ok("no handler" in by["d"]["stays"] and "base_wakes makes that move" in by["b"]["stays"]
   and "lander tick" in by["a"]["stays"] and "lander tick" not in by["d"]["stays"], "  why each stays, a finish's with who may still move it")
rc, text, _ = lift("--cleared", "--dry-run")
ok(rc == 0 and "10 parked (2 for the owner), 0 queued behind a dead branch, 1 built" in text and text.count("proof it needs: ") == 11
   and "the skipper (no handler yet)" in text and "the owner (" not in text and "nothing was moved" in text, "  the text says the same, built work counted apart")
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
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
