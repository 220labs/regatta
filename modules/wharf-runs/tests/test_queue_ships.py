#!/usr/bin/env python3
"""ship-at S3 (docs/ship-at-steps-2026-12-21.md): the fleet's record of the ships `dispatch --ship DOC --at WHEN`
scheduled. `ship-schedule put` writes the doc's row in scheduled-ships.json at refs/regatta/hosts' root, none for a
confidential repo; `drop` takes off a host's own rows by their label; `get` and `list --all` read them from any host; every
other writer of that ref keeps the file.

Run by test_queue.sh, inside its scratch HOME, config dir and queue home:
    python3 test_queue_ships.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import atexit
import contextlib
import fcntl
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from unittest import mock

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config  # noqa: E402
own_config.own(T, "test_queue.sh")
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "modules/regatta/hooks"))
import common  # noqa: E402
q = common.load_source("dq_ships", QB)
QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
fails = []
ENV = {k: v for k, v in os.environ.items()
       if not k.startswith(("CLAUDE", "GH_STUB_")) and k not in ("REGATTA_UNATTENDED", "ASK_GH_API", "GH_TOKEN", "GITHUB_TOKEN")}
ENV["CLAUDE_REPOS_JSON"] = str(T / "ships-repos.json")
DOC = "docs/ship-2026-01-01.md"
REPO = q.common.PROJECTS / "shipped"
LABEL = "org.t.dispatch-ship.shipped.ship-2026-01-01.h0011aabb."
KEY = "shipped:" + DOC


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def cli(*args, host="laptop"):
    r = subprocess.run([sys.executable, QB] + list(args), capture_output=True, text=True, stdin=subprocess.DEVNULL,
                       env=dict(ENV, DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0"))
    return r.returncode, r.stdout, r.stderr


def put(label, when, *more, host="laptop", repo=REPO, doc=DOC):
    return cli("ship-schedule", "put", "--repo", str(repo), "--doc", doc, "--label", label, "--when", str(when), *more, host=host)


def on_ref():
    r = subprocess.run(QGIT + ["show", "%s:%s" % (q.HOSTS_REF, q.SHIP_SCHEDULE_FILE)], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def tip():
    return subprocess.run(QGIT + ["rev-parse", "-q", "--verify", q.HOSTS_REF], capture_output=True, text=True).stdout.strip()


def write_raw(text):
    """The file as another hand wrote it: TEXT, committed on the ref by plumbing."""
    def g(*a, inp=None):
        return subprocess.run(QGIT + list(a), input=inp, capture_output=True, text=True, check=True).stdout.strip()
    keep = [ln for ln in g("ls-tree", q.HOSTS_REF).splitlines() if not ln.endswith("\t" + q.SHIP_SCHEDULE_FILE)]
    tree = g("mktree", inp="\n".join(keep + ["100644 blob %s\t%s" % (g("hash-object", "-w", "--stdin", inp=text), q.SHIP_SCHEDULE_FILE)]) + "\n")
    g("update-ref", q.HOSTS_REF, g("commit-tree", tree, "-m", "by hand"))


def registry(scopes):
    (T / "ships-repos.json").write_text(json.dumps({"repos": {"shipped": {}}, "scopes": scopes}))


REPO.mkdir(parents=True, exist_ok=True)
subprocess.run(["git", "init", "-q", str(REPO)], check=True)
registry({})
now = q.now()
subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], capture_output=True)

print("  put, and what every host then sees")
rc, out, err = put(LABEL + "1", now + 7200, "--pick=--only", "--pick=S3", host="buildbox")
ok(rc == 0 and json.loads(out) == {"result": "pushed", "former": []}, "put on a ref that is not there yet (%d %s %s)" % (rc, out, err[-120:]))
ok(on_ref() == {KEY: {"host": "buildbox", "label": LABEL + "1", "when": now + 7200, "picks": ["--only", "S3"]}},
   "the row: host, label, fire time and picks, four fields (%s)" % on_ref())
rc, out, _ = cli("list", "--all")
ok(rc == 0 and "scheduled ships (this host's time):" in out and "shipped %s · fires " % DOC in out and " · on buildbox · --only S3  " in out,
   "list --all on another host prints it (%s)" % out[-300:])
rc, out, _ = cli("list")
ok(rc == 0 and "scheduled ships" not in out, "a plain list prints no block")
rc, out, _ = cli("list", "--all", "--json")
v = json.loads(out)["scheduled_ships"]
ok([(r["host"], r["doc"], r["overdue"]) for r in v["ships"]] == [("buildbox", DOC, False)] and v["unreadable"] is None, "list --all --json holds it")
q._SWITCH.clear()
with mock.patch.object(q, "switch_fetch", side_effect=AssertionError("a fetch")):
    seen = q.scheduled_ships_view(cached=True)
q._SWITCH.clear()
ok(v["offline"] == seen["offline"] == "a cached read" and [r["host"] for r in seen["ships"]] == ["buildbox"], "  as this host last read it, with no fetch (%s)" % seen)
rc, out, _ = cli("ship-schedule", "get", "--repo", str(REPO), "--doc", DOC, "--plain")
ok((rc, out) == (0, "buildbox %s1 %d\n" % (LABEL, now + 7200)), "get --plain: host, label and time (%s)" % out)
rc, out, _ = cli("ship-schedule", "get", "--repo", str(REPO), "--doc", "docs/other.md", "--plain")
ok((rc, out) == (0, ""), "  and nothing for a doc with no row")

rc, out, _ = cli("list", "--all", "--json", "--status")
ok(rc == 0 and "scheduled_ships" not in json.loads(out), "list --all --json --status, whose readers bound it, has none")
ok("scheduled ships" not in cli("list", "--all", "--status")[1], "  nor its text")

print("  a drop takes its own host's rows, by their label")
t0 = tip()
ok(cli("ship-schedule", "drop", "--label", LABEL + "0", host="buildbox")[0] == 0 and tip() == t0, "another label: kept, nothing written")
ok(cli("ship-schedule", "drop", "--label", LABEL + "1")[0] == 0 and KEY in on_ref(), "the same label from another host: kept")
rc, out, _ = put(LABEL + "2", now + 9000, "--plain")
ok((rc, out) == (0, "buildbox %s1\n" % LABEL) and on_ref()[KEY]["host"] == "laptop", "a put over another host's row names that host and its job (%s)" % out)
rc, out, _ = put(LABEL + "3", now + 9000, "--plain")
ok((rc, out) == (0, "laptop %s2\n" % LABEL), "  over this host's own of another job, that one (%s)" % out)
put(LABEL + "4", now + 9000, doc="docs/other-name.md")
rc, out, _ = put(LABEL + "3", now + 9000, "--plain", "--gone", LABEL + "4", "--gone", LABEL + "3")
ok((rc, out) == (0, "") and list(on_ref()) == [KEY], "  a job it replaced (--gone): none, and that job's row goes under any name (%s)" % list(on_ref()))
put(LABEL + "9", now + 60, doc="docs/second.md")
rc, out, _ = cli("ship-schedule", "drop", "--label", LABEL + "0", "--label", LABEL + "3")
ok(json.loads(out)["result"] == "dropped" and list(on_ref()) == ["shipped:docs/second.md"], "the row's label among several: that row alone goes")
rc, out, _ = cli("ship-schedule", "drop", "--of", "laptop", "--label", LABEL + "9", host="buildbox")
ok(json.loads(out)["result"] == "dropped" and on_ref() is None, "--of names a host that is gone; the last row takes the file with it")

print("  a row past its time, and what does not read")
put(LABEL + "1", now - 3000)
ok("overdue" not in cli("list", "--all")[1], "50 minutes past its fire time: no word yet")
put(LABEL + "1", now - 3700)
out = cli("list", "--all")[1]
ok("overdue: was to fire " in out and "ship-schedule drop --of laptop --label %s1" % LABEL in out, "an hour past: overdue, and how it is cleared (%s)" % out[-400:])
raw = on_ref()
write_raw(json.dumps(dict(raw, **{"shipped:docs/bad.md": {"host": "buildbox", "label": "a b", "when": "soon"}})))
out = cli("list", "--all")[1]
ok("the row of shipped:docs/bad.md does not read" in out and "overdue" in out, "a row that does not read is said, the others listed")
ok(cli("ship-schedule", "get", "--repo", str(REPO), "--doc", "docs/bad.md", "--plain")[0] == 3, "  and its get exits 3")
write_raw(json.dumps(dict(raw, **{"shipped:docs/a@b": {"when": "soon"}, "shipped:docs/c@d": {"host": "buildbox", "label": LABEL + "6", "when": now + 60}})))
rc, out, _ = cli("ship-schedule", "get", "--repo", str(REPO), "--doc", "docs/c@d", "--plain")
ok((rc, out) == (0, "buildbox %s6 %d\n" % (LABEL, now + 60)), "  another doc's row, alike once scrubbed, reads as it is (%d %s)" % (rc, out))
write_raw(json.dumps(dict(raw, **{"shipped:docs/bad.md": {"host": "buildbox", "label": "a b", "when": "soon"}})))
put(LABEL + "2", now + 7200)
ok(on_ref()["shipped:docs/bad.md"]["when"] == "soon", "  a put keeps it as it is")
hs = q.Hosts(q.home())
hs.fetch()
ok(hs.put("laptop", {"at": now, "v": 1})[0] == "pushed" and KEY in on_ref(), "a host's own row put beside it keeps the file")
DOTTY = "docs/x@y z.md"
put(LABEL + "7", now + 7200, doc=DOTTY)
out = cli("list", "--all")[1]
ok("shipped %s · fires " % DOTTY in out and "dispatch --ship 'docs/x@y z.md' --cancel --repo %s)" % REPO in out, "a doc's path is printed as it is, quoted in the command, which names the repo's folder (%s)" % out[-400:])
raw7 = on_ref()
write_raw(json.dumps(dict(raw7, **{"nofolder:docs/n.md": {"host": "buildbox", "label": LABEL + "8", "when": now + 7200, "picks": []}})))
ok("dispatch --ship docs/n.md --cancel, from its repo)" in cli("list", "--all")[1], "  one with no folder of that name here: from its repo")
write_raw(json.dumps(raw7))
cli("ship-schedule", "drop", "--label", LABEL + "7")
GET = ("ship-schedule", "get", "--repo", str(REPO), "--plain", "--doc")
os.rename(T / "queue.git", T / "queue.away")
rc, out, _ = cli(*GET, DOC)
ok(rc == 0 and out.endswith(" offline\n"), "the home away: get gives the last copy's row and says so (%d %s)" % (rc, out))
rc, out, _ = cli(*GET, "docs/none.md")
ok(rc == 4 and "its last copy here has no row" in out, "  and no row there proves none: exit 4 (%d %s)" % (rc, out))
registry({"qzone": {"repos": ["shipped"], "confidential": True}})
ok(cli(*GET, "docs/none.md")[:2] == (0, ""), "  but a confidential repo's, which never has one: exit 0")
registry({})
os.rename(T / "queue.away", T / "queue.git")
raw = on_ref()
write_raw(json.dumps(dict(raw, **{"we\x1b[1mird\udcff:docs/w.md": {"host": "buildbox", "label": LABEL + "8", "when": now + 60, "picks": ["\x07S1"]}})))
rc, out, _ = cli("list", "--all")
ok(rc == 0 and "\x1b" not in out and "\x07" not in out and "ird docs/w.md" in out, "a row with control characters and half a character prints without them (%d)" % rc)
write_raw(json.dumps(raw))
cli("ship-schedule", "get")   # this host's copy
write_raw(json.dumps(dict(raw, **{"shipped:docs/late.md": {"host": "buildbox", "label": LABEL + "8", "when": now + 60, "picks": []}})))
held = open(q.Hosts(q.home()).clone.parent / "clone.lock", "w")
fcntl.flock(held, fcntl.LOCK_EX)
threading.Timer(3, held.close).start()
rc, out, _ = cli(*GET, "docs/late.md")
ok((rc, out) == (0, "buildbox %s8 %d\n" % (LABEL, now + 60)), "this host's queue clone busy for 3 s: get waits, and reads the new row (%d %s)" % (rc, out))
with open(q.Hosts(q.home()).clone.parent / "clone.lock", "w") as held:
    fcntl.flock(held, fcntl.LOCK_EX)
    q._SWITCH.clear()   # the view is read once a process
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        q._print_scheduled_ships(q.scheduled_ships_view())
    out = buf.getvalue()
q._SWITCH.clear()
ok("as last read here: this host's queue clone is busy" in out, "  the listing says why it shows its last copy (%s)" % out[-300:])
with mock.patch.object(q.Hosts, "push", lambda *a, **k: ("lost", "To there\n!\tabc")), mock.patch.object(q.time, "sleep", lambda s: None):
    st, why = q._ship_schedule_write(q.home(), lambda raw: raw.update(x=1), lambda raw: False, "put by laptop")
ok(st == "lost" and why.startswith("the queue home took the write in none of "), "a write that keeps losing the ref: one line of words, not git's (%s %s)" % (st, why))
PUSH = q.Hosts.push


def main_put(label, push):
    """A put in this process, as laptop, its push PUSH's: (exit, output)."""
    with mock.patch.object(q.Hosts, "push", push), mock.patch.dict(os.environ, dict(ENV, DISPATCH_HOST="laptop"), clear=True), \
            contextlib.redirect_stdout(io.StringIO()) as said:
        code = q.main(["ship-schedule", "put", "--repo", str(REPO), "--doc", DOC, "--label", label, "--when", str(now + 7200), "--plain"])
    return code, said.getvalue()


write_raw("{}")
put(LABEL + "1", now + 60, host="buildbox")
got = main_put(LABEL + "2", lambda *a, **k: ("down", "hung up"))
ok(got == (6, "hung up; it was to replace buildbox's %s1\n" % LABEL) and on_ref()[KEY]["host"] == "buildbox", "a push that never landed: exit 6, the host whose job it would have replaced named (%s %s)" % got)
got = main_put(LABEL + "2", lambda *a, **k: (PUSH(*a, **k), ("down", "hung up"))[1])
ok(got == (0, "buildbox %s1\n" % LABEL) and on_ref()[KEY]["host"] == "laptop", "one that landed, its answer lost: written, the former host handed back (%s %s)" % got)
put(LABEL + "1", now + 60, host="buildbox")


def outrun(*a, **k):
    """The push lands, its answer is lost, and a third host's put takes its row before the read-back."""
    PUSH(*a, **k)
    put(LABEL + "3", now + 60, host="thirdhost")
    return "down", "hung up"


got = main_put(LABEL + "2", outrun)
ok(got == (6, "hung up; it was to replace buildbox's %s1\n" % LABEL), "  one whose row was replaced since: the host its own push replaced is named (%s %s)" % got)
write_raw("{}")
cli("ship-schedule", "get")
with open(q.Hosts(q.home()).clone.parent / "clone.lock", "w") as held:
    fcntl.flock(held, fcntl.LOCK_EX)
    q._SWITCH.clear()
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        q._print_scheduled_ships(q.scheduled_ships_view())
q._SWITCH.clear()
ok("none in this host's last copy (this host's queue clone is busy" in buf.getvalue(), "no row in a last copy: the listing says it looked no further (%s)" % buf.getvalue())
write_raw("{torn")
rc, out, _ = put(LABEL + "4", now + 7200, "--plain")
ok(rc == 6 and "does not parse" in out, "a torn file: put says not written, exit 6 (%d %s)" % (rc, out))
ok("scheduled ships: unreadable" in cli("list", "--all")[1], "  and the listing says it does not read")
ok(cli(*GET, DOC)[0] == 3, "  its get exits 3: no retry mends it")
ok(cli("ship-schedule", "get")[0] == 3, "  as does a get of the whole record")
WHOLE = ("ship-schedule", "get", "--plain")
write_raw(json.dumps({KEY: {"host": "buildbox", "label": LABEL + "1", "when": now + 60, "picks": []}, "zz:" + DOC: {"host": "x", "when": "soon"}}))
ok(cli(*WHOLE)[:2] == (0, "buildbox %s1 %d damaged\n" % (LABEL, now + 60)), "the whole record, one row damaged: marked")
(T / "queue.git").rename(T / "queue.away")
got = cli(*WHOLE)
(T / "queue.away").rename(T / "queue.git")
ok(got[:2] == (0, "buildbox %s1 %d damaged offline\n" % (LABEL, now + 60)), "  the home away: marked a last copy (%s)" % (got,))
write_raw(json.dumps({"zz:" + DOC: {"host": "x", "when": "soon"}}))
ok(cli(*WHOLE)[0] == 3, "  no row that reads: exit 3")
write_raw("{}")
ok(cli(*WHOLE)[:2] == (0, ""), "  none at all: exit 0")
(T / "queue.git").rename(T / "queue.away")
got = cli(*WHOLE)
(T / "queue.away").rename(T / "queue.git")
ok(got[0] == 4 and "no fresh read" in got[1], "  none in a last copy proves none: exit 4 (%s)" % (got,))
with mock.patch.object(q.Hosts, "cached", return_value=None):
    q._SWITCH.clear()
    seen = q.scheduled_ships_view(cached=True)
q._SWITCH.clear()
ok("asks nothing" in seen["unreadable"] and "did not answer" not in seen["unreadable"], "a cached read with no copy here says nothing was asked (%s)" % seen["unreadable"])
for argv in (["list", "--all"], ["list", "--all", "--json"]):
    with mock.patch.object(q, "scheduled_ships_view", side_effect=RecursionError("deep")), mock.patch.object(sys, "argv", ["dispatch-queue"] + argv), \
            contextlib.redirect_stdout(io.StringIO()) as buf:
        try:
            rc = q.main()
        except SystemExit as x:
            rc = x.code
    ok(not rc and "not read here (RecursionError)" in buf.getvalue(), "%s: a record read that breaks stops no listing (%s)" % (" ".join(argv), rc))

print("  a confidential repo has no row")
sealed = {"qzone": {"repos": ["shipped"], "confidential": True}}
put(LABEL + "1", now + 7200)
registry(sealed)
rc, out, _ = put(LABEL + "2", now + 7200)
ok(json.loads(out)["result"] == "skipped-confidential" and on_ref() is None, "its put writes none, and one from before goes (%s)" % out)
rc, out, _ = put(LABEL + "2", now + 7200)
ok(json.loads(out)["result"] == "skipped-confidential" and on_ref() is None, "  nor where none stood")
(T / "ships-repos.json").write_text("{torn")
ok(json.loads(put(LABEL + "2", now + 7200)[1])["result"] == "skipped-confidential" and on_ref() is None, "a registry that does not read: none")
OUT = T / "ships-out"
OUT.mkdir(exist_ok=True)
subprocess.run(["git", "init", "-q", str(OUT)], check=True)
LINK = q.common.PROJECTS / "shiplink"
if not LINK.is_symlink():
    LINK.symlink_to(OUT)
registry({"qzone": {"repos": ["shiplink"], "confidential": True}})
for more in (("--also", str(LINK)), ()):
    rc, out, _ = put(LABEL + "5", now + 7200, *more, repo=OUT)
    ok(json.loads(out)["result"] == "skipped-confidential" and on_ref() is None, "a checkout whose link the scope lists: none, link given or not (%s)" % out)
LINK.unlink()
(T / "ships-way").symlink_to(T)
LINK.symlink_to(T / "ships-way" / "ships-out")
ok(json.loads(put(LABEL + "5", now + 7200, repo=OUT)[1])["result"] == "skipped-confidential", "  a link that goes through another link: none")
registry({})
put(LABEL + "1", now + 7200)
was = on_ref()
if os.geteuid():   # root lists it all the same
    os.chmod(q.common.PROJECTS, 0o300)
    new, out_new = put(LABEL + "5", now + 7200, "--plain", repo=OUT), put(LABEL + "2", now + 7200, "--plain")
    far, near = cli("ship-schedule", "get", "--repo", str(OUT), "--doc", DOC, "--plain"), cli(*GET, "docs/none.md")
    os.chmod(q.common.PROJECTS, 0o755)
    ok(all(r[0] == 6 and "links did not read" in r[1] for r in (new, out_new)) and on_ref() == was,
       "a projects folder that does not list: no row, the earlier one kept, and said, exit 6 (%s %s)" % (new, out_new))
    ok(far[0] == 4 and "another name" in far[1], "  get of a checkout outside it proves no row: exit 4 (%s)" % (far,))
    ok(near[:2] == (0, ""), "  one inside is keyed by its place there: exit 0 (%s)" % (near,))
cli("ship-schedule", "drop", "--label", LABEL + "1")
for more in (("--also", str(LINK)), ()):
    put(LABEL + "5", now + 7200, *more, repo=OUT)
    ok(list(on_ref()) == ["shiplink:" + DOC], "an open one: by its link, as another host's clone of that name is (%s)" % list(on_ref() or {}))
OGET = ("ship-schedule", "get", "--plain", "--doc", DOC, "--repo", str(OUT))
ok(cli("ship-schedule", "get", "--plain", "--doc", DOC, "--repo", str(LINK))[1].startswith("laptop %s5 " % LABEL), "get with --repo the link itself finds its row")
ROOTLINK = q.common.PROJECTS / "aroot"
ROOTLINK.symlink_to("/")
ok(str(ROOTLINK) + os.path.realpath(OUT) in q._ship_repo_names(os.path.realpath(OUT), [])[0], "a link to the root folder names the checkout by its whole path")
ROOTLINK.unlink()
LINK2 = q.common.PROJECTS / "aship"
LINK2.symlink_to(OUT)
ok(cli(*OGET, "--also", str(LINK2))[1].startswith("laptop %s5 " % LABEL), "a second link to it: get finds the row the first one named")
rc, out, _ = put(LABEL + "6", now + 7200, "--plain", "--also", str(LINK2), repo=OUT, host="buildbox")
ok(out == "laptop %s5\n" % LABEL and list(on_ref()) == ["aship:" + DOC], "  and a put by either takes its place, naming the former host (%s %s)" % (out, list(on_ref())))
put(LABEL + "6", now + 7200, "--also", str(LINK), repo=OUT, host="buildbox")
ok(list(on_ref()) == ["shiplink:" + DOC], "  its row under the name typed, not the first by name (%s)" % list(on_ref()))
write_raw(json.dumps({"%s:%s" % (w, DOC): {"host": h, "label": LABEL + n, "when": now + 60, "picks": []}
                      for w, h, n in (("aship", "buildbox", "6"), ("shiplink", "thirdhost", "7"))}))
rc, out, _ = cli(*OGET)
ok((rc, out) == (0, "buildbox %s6 %d\nthirdhost %s7 %d\n" % (LABEL, now + 60, LABEL, now + 60)), "two hosts' rows under two of its names: get gives both (%s)" % out)
if os.geteuid():   # root lists it all the same
    os.chmod(q.common.PROJECTS, 0o300)
    part = cli(*OGET, "--also", str(LINK2))[:2]
    os.chmod(q.common.PROJECTS, 0o755)
    ok(part == (0, "buildbox %s6 %d partial\n" % (LABEL, now + 60)), "  the folder's links not read: the row of the name typed, marked partial (%s)" % (part,))
rc, out, _ = put(LABEL + "8", now + 7200, "--plain", repo=OUT)
ok((rc, out) == (0, "buildbox %s6\nthirdhost %s7\n" % (LABEL, LABEL)) and len(on_ref()) == 1, "  and a put that takes their place hands back both (%s %s)" % (out, list(on_ref())))
write_raw(json.dumps({"aship:" + DOC: {"host": "buildbox", "when": "soon"}, "shiplink:" + DOC: {"host": "thirdhost", "label": LABEL + "7", "when": now + 60, "picks": []}}))
rc, out, _ = cli(*OGET)
ok((rc, out) == (0, "thirdhost %s7 %d damaged\n" % (LABEL, now + 60)), "one of the two does not read: get gives the other, marked (%d %s)" % (rc, out))
rc, out, _ = put(LABEL + "8", now + 7200, "--plain", repo=OUT)
ok((rc, out) == (0, "? ?\nthirdhost %s7\n" % LABEL), "  and a put hands both back, the damaged one with no name (%s)" % out)
cli("ship-schedule", "drop", "--label", LABEL + "8")
LINK2.unlink()
LINK.unlink()
cli("ship-schedule", "drop", "--of", "buildbox", "--label", LABEL + "6")
(OUT / "sub").mkdir()
subprocess.run(["git", "init", "-q", str(OUT / "sub")], check=True)
LINK.symlink_to(OUT)
put(LABEL + "5", now + 7200, repo=OUT / "sub")
ok(list(on_ref()) == ["shiplink/sub:" + DOC], "one under a linked folder: by its place there (%s)" % list(on_ref()))
os.rename(OUT, T / "ships-out.away")
ok("--cancel --repo %s/sub)" % LINK in cli("list", "--all")[1], "  the listing's cancel names it so with the link's folder gone: the link is never followed")
os.rename(T / "ships-out.away", OUT)
LINK3 = q.common.PROJECTS / "zsub"
LINK3.symlink_to(OUT / "sub")
put(LABEL + "5", now + 7200, repo=OUT / "sub")
ok(list(on_ref()) == ["zsub:" + DOC], "  a link to the checkout itself comes before one to a folder above it (%s)" % list(on_ref()))
LINK3.unlink()
LINK.unlink()
cli("ship-schedule", "drop", "--label", LABEL + "5")
put(LABEL + "5", now + 7200, repo=OUT)
ok(list(on_ref()) == ["ships-out:" + DOC], "one with no link, outside the projects folder: by its name, never its path (%s)" % list(on_ref() or {}))
ok(put("a b", now + 60)[0] == 2 and cli("ship-schedule", "put", "--repo", str(REPO))[0] == 2, "a label that is none and a put with no doc: refused")
subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], capture_output=True)

print("  ship-at S7: a row says how its last fire failed")
for text, want in (("~name/x said", "<path> said"), ("at /_x/y, then", "at <path>, then"), ("(~" + "/a) =/b/c", "(<path>) =<path>"), ("/.x/y", "<path>"),
                   ("the ship failed, exit 1; no retry", "the ship failed, exit 1; no retry"), ("claude/x/y 1/3", "claude/x/y 1/3")):
    ok(q._ship_scrub(text) == want, "scrubbed: %s -> %s" % (text, q._ship_scrub(text)))
FAILED = ("--state", "failed", "--tries", "3", "--max-tries", "3")
put(LABEL + "1", now + 300, "--state", "retrying", "--tries", "1", "--error=the ship failed, exit 1")
ok(on_ref()[KEY] == {"host": "laptop", "label": LABEL + "1", "when": now + 300, "picks": [], "state": "retrying", "tries": 1, "max_tries": 3,
                     "last_error": "the ship failed, exit 1"}, "a retrying row's fields (%s)" % on_ref())
ok("· retrying after try 1 of 3: the ship failed, exit 1 · fires " in cli("list", "--all", host="buildbox")[1], "  as another host lists it")
ok(cli(*GET, DOC)[1] == "laptop %s1 %d state=retrying:try_1_of_3:_the_ship_failed,_exit_1\n" % (LABEL, now + 300), "  get --plain: one word more")
put(LABEL + "1", now - 3700, "--state", "retrying", "--tries", "1")
ok("retrying after try 1 of 3 · overdue: was to fire " in cli("list", "--all")[1], "  a retry an hour past its time is overdue")
rc, out, _ = put(LABEL + "2", now - 90000, *FAILED, "--error", "gone from /srv/a/b offline", "--plain", "--gone", LABEL + "1")
ok((rc, out) == (0, "") and on_ref()[KEY]["last_error"] == "gone from <path> offline", "a failed row, its error scrubbed (%s)" % on_ref())
out = cli("list", "--all")[1]
ok("· failed at try 3 of 3: gone from <path> offline · was due " in out and "(cleared by dispatch --ship %s --cancel --repo " % DOC in out and "overdue" not in out,
   "  never overdue, and how it is cleared (%s)" % out[-300:])
r7 = json.loads(cli("list", "--all", "--json")[1])["scheduled_ships"]["ships"][0]
ok((r7["state"], r7["tries"], r7["max_tries"], r7["last_error"], r7["overdue"]) == ("failed", 3, 3, "gone from <path> offline", False), "  --json holds it (%s)" % r7)
ok(cli(*GET, DOC)[1].split()[3:] == ["state=failed:try_3_of_3:_gone_from_<path>_offline"], "  get --plain: a word of the error is no mark")
ok(put(LABEL + "3", now + 60, "--plain", host="buildbox")[:2] == (0, "") and "state" not in on_ref()[KEY], "a new schedule over it: no former job is named, and the row is four fields again")
write_raw(json.dumps({KEY: dict(on_ref()[KEY], state="failed", tries=True, max_tries=-1, last_error=["x"]), "shipped:docs/b.md": dict(on_ref()[KEY], state=["odd"], tries=2)}))
v = json.loads(cli("list", "--all", "--json")[1])["scheduled_ships"]
ok(not v["bad"] and sorted((r["state"], r["tries"], r["last_error"]) for r in v["ships"]) == [("failed", None, None), ("scheduled", None, None)], "fields of another kind are dropped, the row read (%s)" % v)
ok("· failed at a try · " in cli("list", "--all")[1], "  and listed")
registry(sealed)
ok(json.loads(put(LABEL + "3", now, *FAILED)[1])["result"] == "skipped-confidential" and KEY not in (on_ref() or {}), "a confidential repo's failure has no row")
registry({})
for bad in (("--tries", "1"), ("--error", "x"), ("--state", "scheduled", "--tries", "1"), ("--state", "failed"), ("--state", "failed", "--tries", "4"),
            ("--state", "failed", "--tries", "0"), ("--state", "odd")):
    ok(put(LABEL + "1", now + 60, *bad)[0] == 2, "put refuses %s" % " ".join(bad))
ok(cli("ship-schedule", "drop", "--label", LABEL + "1", "--state", "failed")[0] == 2 and cli(*GET, DOC, "--tries", "1")[0] == 2, "  as do drop and get any of them")
subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], capture_output=True)

print("  ship-at S6: redacted logbook card on fire failure")
GH_STUB = Path(__file__).resolve().with_name("gh_issues_stub.py")
GH_STATE, GH_CALLS = T / "ship-card-gh.json", T / "ship-card-calls.jsonl"
LB_CFG, QR_CFG = common.CONFIG / "helm" / "logbook-repo", common.CONFIG / "wharf-runs" / "queue-repo"
_LB_WAS = LB_CFG.read_text() if LB_CFG.exists() else None
_QR_WAS = QR_CFG.read_text() if QR_CFG.exists() else None


def _restore_card_cfg():
    if LB_CFG.exists():
        os.chmod(LB_CFG, 0o644)
    if _LB_WAS is None:
        LB_CFG.unlink(missing_ok=True)
    else:
        LB_CFG.parent.mkdir(parents=True, exist_ok=True)
        LB_CFG.write_text(_LB_WAS)
    if _QR_WAS is None:
        QR_CFG.unlink(missing_ok=True)
    else:
        QR_CFG.parent.mkdir(parents=True, exist_ok=True)
        QR_CFG.write_text(_QR_WAS)


atexit.register(_restore_card_cfg)


def card_cli(*args, host="buildbox", gh_repo="owner/logbook"):
    env = dict(ENV, DISPATCH_HOST=host, ASK_GH_API=str(GH_STUB), GH_STUB_STATE=str(GH_STATE),
               GH_STUB_CALLS=str(GH_CALLS), GH_STUB_REPO=gh_repo)
    r = subprocess.run([sys.executable, QB, "ship-schedule", "card"] + list(args), capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, env=env)
    return r.returncode, r.stdout, r.stderr


try:
    GH_STATE.write_text("{}")
    GH_CALLS.write_text("")
    LB_CFG.unlink(missing_ok=True)
    rc, out, err = card_cli("--tries", "3", "--max-tries", "3")
    ok(rc == 0 and json.loads(out) == {"host": "buildbox", "issue": None, "opened": False, "result": "no-logbook", "why": None}
       and GH_CALLS.read_text() == "", "no logbook key: no-op exit 0, zero API calls (%d %s %s)" % (rc, out, err[-120:]))
    ok(card_cli("--plain")[:2] == (0, ""), "  plain mode prints nothing")
    LB_CFG.parent.mkdir(parents=True, exist_ok=True)
    LB_CFG.write_text("\n  \n")
    ok(card_cli("--plain")[:2] == (0, "") and GH_CALLS.read_text() == "", "blank logbook key: no-op")

    LB_CFG.write_text("owner/logbook\n")
    rc, out, err = card_cli("--tries", "3", "--max-tries", "3", "--plain")
    st = json.loads(GH_STATE.read_text())
    iss = st.get("issues", {}).get("1") or {}
    ok((rc, out) == (0, "#1\n") and iss.get("title") == "Queue: a scheduled ship failed on buildbox (ship-at-failed)"
       and iss.get("labels") == ["stall"], "card filed redacted as #1 with stall label (%d %s %s)" % (rc, out, iss))
    body = iss.get("body") or ""
    ok("buildbox" in body and "try 3 of 3" in body and "Library/Logs/claude-weekly/" in body and "close it once read" in body
       and "dispatch --queue --all" in body and not any(w in body for w in ("~", "shipped", DOC)),
       "  body names host, tries, the fleet's list, fire logs folder and manual close alone (%s)" % body)
    ev = [json.loads(l) for l in (q.logdir() / "queue.jsonl").read_text().splitlines() if l.strip()]
    ok(any(e.get("event") == "logbook" and e.get("card") == "ship-at-failed" and e.get("key") == "host:buildbox"
           and e.get("issue") == 1 and e.get("opened") is True and e.get("why") is None for e in ev),
       "  queue.jsonl records the logbook event")

    rc, out, _ = card_cli("--tries", "1", "--max-tries", "3")
    st = json.loads(GH_STATE.read_text())
    c1 = (st["issues"]["1"].get("comments") or [{}])[-1].get("body") or ""
    ok(rc == 0 and json.loads(out) == {"host": "buildbox", "issue": 1, "opened": False, "result": "carded", "why": None}
       and len(st["issues"]) == 1 and len(st["issues"]["1"]["comments"]) == 1
       and "buildbox" in c1 and "try 1 of 3" in c1 and "Library/Logs/claude-weekly/" in c1 and "dispatch --queue --all" in c1,
       "second failure on same host comments on open #1 (%d %s %s)" % (rc, out, c1))

    QR_CFG.unlink(missing_ok=True)
    rc, out, _ = card_cli("--tries", "1", "--max-tries", "3", "--plain", host="laptop")
    st = json.loads(GH_STATE.read_text())
    ok((rc, out) == (0, "#2\n") and st["issues"]["2"]["title"] == "Queue: a scheduled ship failed on laptop (ship-at-failed)",
       "works with no queue home (%d %s)" % (rc, out))
    _restore_card_cfg()
    LB_CFG.parent.mkdir(parents=True, exist_ok=True)
    LB_CFG.write_text("owner/logbook\n")

    rc, out, _ = card_cli("--tries", "3", "--max-tries", "3", "--plain", gh_repo="other/repo")
    ok(rc == 6 and bool(out.strip()), "issue_note HTTP error exits 6 with reason (%d %s)" % (rc, out))
    rc, out, _ = card_cli("--tries", "3", "--max-tries", "3", gh_repo="other/repo")
    j = json.loads(out)
    ok(rc == 6 and j["result"] == "not-carded" and j["issue"] is None and bool(j["why"]),
       "  JSON carries result=not-carded and why (%d %s)" % (rc, out))

    boom = mock.Mock(issue_note=mock.Mock(side_effect=RuntimeError("boom")))
    with mock.patch.object(q, "helm_ask", return_value=(boom, None)), \
            mock.patch.dict(os.environ, dict(ENV, DISPATCH_HOST="buildbox"), clear=True), \
            contextlib.redirect_stdout(io.StringIO()) as buf:
        rc = q.main(["ship-schedule", "card", "--tries", "2", "--max-tries", "3"])
    j = json.loads(buf.getvalue())
    ok(rc == 6 and j["result"] == "not-carded" and "RuntimeError" in (j["why"] or ""),
       "issue_note raising exits 6 (%d %s)" % (rc, j))

    with mock.patch.object(q, "helm_ask", return_value=(object(), None)), \
            mock.patch.dict(os.environ, dict(ENV, DISPATCH_HOST="buildbox"), clear=True), \
            contextlib.redirect_stdout(io.StringIO()) as buf:
        rc = q.main(["ship-schedule", "card"])
    j = json.loads(buf.getvalue())
    ev = json.loads((q.logdir() / "queue.jsonl").read_text().splitlines()[-1])
    ok(rc == 6 and "AttributeError" in (j["why"] or "") and ev.get("card") == "ship-at-failed" and ev.get("why") == j["why"],
       "a helm with no issue_note exits 6 and records why (%d %s %s)" % (rc, j, ev))

    # two fires of one host: the second waits for the first's lookup and write, and past the bound files anyway
    with open(q.logdir() / "ship-card.lock", "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        GH_CALLS.write_text("")
        env = dict(ENV, DISPATCH_HOST="buildbox", ASK_GH_API=str(GH_STUB), GH_STUB_STATE=str(GH_STATE),
                   GH_STUB_CALLS=str(GH_CALLS), GH_STUB_REPO="owner/logbook")
        two = subprocess.Popen([sys.executable, QB, "ship-schedule", "card", "--plain"], stdout=subprocess.PIPE, text=True,
                               stdin=subprocess.DEVNULL, env=env)
        try:
            two.wait(timeout=4)
            waited = False
        except subprocess.TimeoutExpired:
            waited = GH_CALLS.read_text() == ""
        note = mock.Mock(issue_note=mock.Mock(return_value=(7, True, None)))
        with mock.patch.object(q, "helm_ask", return_value=(note, None)), mock.patch.object(q, "SHIP_CARD_WAIT", 0), \
                mock.patch.dict(os.environ, dict(ENV, DISPATCH_HOST="buildbox"), clear=True), \
                contextlib.redirect_stdout(io.StringIO()) as buf:
            rc = q.main(["ship-schedule", "card", "--plain"])
    ok((rc, buf.getvalue()) == (0, "#7\n"), "a card held past the bound is filed anyway (%d %s)" % (rc, buf.getvalue()))
    out = two.communicate(timeout=60)[0]
    ok(waited and (two.returncode, out) == (0, "#1\n"),
       "a second card waits for the first's lock, then comments on #1 (%s %s %s)" % (waited, two.returncode, out))

    with mock.patch.object(q, "helm_ask", return_value=(None, "no helm")), \
            mock.patch.dict(os.environ, dict(ENV, DISPATCH_HOST="buildbox"), clear=True), \
            contextlib.redirect_stdout(io.StringIO()) as buf:
        rc = q.main(["ship-schedule", "card", "--plain"])
    ok((rc, buf.getvalue()) == (6, "no helm\n"), "missing helm_ask exits 6 with reason (%d %s)" % (rc, buf.getvalue()))

    if os.geteuid():
        os.chmod(LB_CFG, 0o000)
        rc, out, _ = card_cli("--plain")
        os.chmod(LB_CFG, 0o644)
        ok(rc == 6 and "did not read" in out, "unreadable helm/logbook-repo exits 6 (%d %s)" % (rc, out))

    for bad in (("--repo", str(REPO)), ("--doc", DOC), ("--label", LABEL + "1"), ("--when", str(now + 60)),
                ("--pick=--only",), ("--of", "laptop"), ("--gone", LABEL + "1"), ("--also", str(REPO)), ("--state", "failed"), ("--error", "x"),
                ("--tries", "0"), ("--max-tries", "0"), ("--tries", "4", "--max-tries", "3")):
        ok(card_cli(*bad)[0] == 2, "card refuses %s (exit 2)" % (" ".join(bad),))
finally:
    _restore_card_cfg()

print("  %s" % ("all passed" if not fails else "%d failed" % len(fails)))
sys.exit(1 if fails else 0)
