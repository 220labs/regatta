#!/usr/bin/env python3
"""third-reader-redo S2 (docs/third-reader-redo-2026-12-26.md): `dispatch-queue trial`, the fleet's count of the third
blind reader's rounds, at the root of refs/regatta/hosts.

Run by test_queue.sh; alone: python3 test_queue_trial.py. Every host here is a HOME of its own in a scratch folder, all on
one bare home repository. Every name is synthetic."""
import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[3]
QB = str(REPO / "modules/wharf-runs/bin/dispatch-queue")
ROOT = Path(os.path.realpath(tempfile.mkdtemp(prefix="queue-trial.")))
atexit.register(shutil.rmtree, ROOT, True)
URL, CFG = str(ROOT / "home.git"), ROOT / "cfg"
FILE, REF = "trial-third-reader.json", "refs/regatta/hosts"
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def git(*args, data=None):
    return subprocess.run(["git", "--git-dir=" + URL, *args], input=data, capture_output=True, check=False)


def start(host, *words, at=1000, **env):
    """HOST's `dispatch-queue trial WORDS`, begun at AT."""
    home = ROOT / ("home-" + host)
    home.mkdir(parents=True, exist_ok=True)
    full = {k: v for k, v in os.environ.items()
            if "UNATTENDED" not in k and k not in ("CLAUDE_CODE_SESSION_ID", "REGATTA_HOME", "CLAUDE_REPOS_JSON")}
    full.update(HOME=str(home), REGATTA_CONFIG=str(CFG), DISPATCH_HOST=host, DISPATCH_QUEUE_NOW=str(at), **env)
    return subprocess.Popen([sys.executable, QB, "trial", *words], env=full, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def ended(p):
    """(exit, its JSON line, stderr)."""
    out, err = p.communicate(timeout=300)
    try:
        return p.returncode, json.loads(out), err
    except ValueError:
        return p.returncode, {}, out + err


def trial(host, *words, **kw):
    return ended(start(host, *words, **kw))


def status(host, **kw):
    rc, got, err = trial(host, "status", "--json", **kw)
    return rc, got.get("state"), got.get("count"), got.get("failed"), got.get("unsent"), err[-200:] if rc not in (0, 4, 7) else ""


def stored():
    return json.loads(git("show", "%s:%s" % (REF, FILE)).stdout or b"null")


def by_hand(body):
    """The trial's file as BODY, every other entry of the ref kept."""
    rows = [x for x in git("ls-tree", REF).stdout.decode().splitlines() if not x.endswith("\t" + FILE)]
    if body is not None:
        blob = git("hash-object", "-w", "--no-filters", "--stdin", data=body).stdout.decode().strip()
        rows.append("100644 blob %s\t%s" % (blob, FILE))
    tree = git("mktree", data="".join(x + "\n" for x in rows).encode()).stdout.decode().strip()
    commit = git("-c", "user.name=t", "-c", "user.email=t@t", "commit-tree", tree, "-m", "by hand").stdout.decode().strip()
    assert git("update-ref", REF, commit).returncode == 0


def limit(value):
    p = CFG / "wharf-runs/third-reader"
    p.unlink(missing_ok=True)
    if value is not None:
        p.write_text(value + "\n")


(CFG / "wharf-runs").mkdir(parents=True)
(CFG / "home").write_text("%s\n" % REPO)
subprocess.run(["git", "init", "-q", "--bare", URL], check=True)
hook = Path(URL) / "hooks/pre-receive"

print("  no home, then an empty one")
ok(status("mast")[:2] == (7, "no-home"), "no queue home: exit 7, said")
(CFG / "wharf-runs/queue-repo").write_text(URL + "\n")
ok(status("mast") == (0, "open", 0, 0, 0, ""), "a home with no hosts ref yet: no round counted, open: %r" % (status("mast"),))
by_hand(None)
git("update-ref", "-d", REF)

print("  counted once a key, by any number of hosts at once")
ps = [start(h, "record", "--key", k) for h, k in (("mast", "k1"), ("keel", "k1"), ("mast", "k2"), ("keel", "k3"), ("boom", "k4"))]
got = [ended(p) for p in ps]
for h in ("mast", "keel", "boom"):   # a writer that ran out of tries or time on a slow machine kept its word: exit 6 or 4
    status(h)
ok({g[0] for g in got} <= {0, 4, 6} and sorted(stored()["rounds"]) == ["k1", "k2", "k3", "k4"],
   "five writes in one moment, one key twice: four counted: %r" % ([g[0] for g in got],))
ok(set(stored()["rounds"]["k4"]) == {"at", "host"} and stored()["rounds"]["k4"]["host"] == "boom", "  a row says when and which host alone")
tip = git("rev-parse", REF).stdout
ok(trial("boom", "record", "--key", "k4", at=5000)[0] == 0 and git("rev-parse", REF).stdout == tip, "a key given again writes nothing")
for bad in ("", "a b", "../x", "k" * 201):
    ok(trial("mast", "record", "--key", bad)[0] == 2, "a key of %r is refused" % bad[:8])
ok(trial("mast", "record")[0] == 2, "and none at all")

print("  the limit")
for value, state, cap in ((None, "open", 30), ("4", "cap", 4), ("5", "open", 5), ("0", "off", 0), ("1001", "off", 0), ("many", "off", 0), ("-1", "off", 0)):
    limit(value)
    got = trial("mast", "status")[1]
    ok((got["state"], got["cap"], got["complete"]) == (state, cap, state == "cap"), "limit %s with 4 counted: %s" % (value, state))
limit(None)
(CFG / "wharf-runs/third-reader").symlink_to(ROOT / "nowhere")
ok(status("mast")[1] == "off", "a link to nothing is no missing file: off")
limit("30")

print("  failed attempts in a row")
for i in range(4):
    trial("mast" if i % 2 else "keel", "attempt", "--key", "f%d" % i, at=2000 + i)
ok(status("boom") == (0, "open", 4, 4, 0, ""), "four over two hosts: open")
trial("boom", "attempt", "--key", "f3", at=2010)
ok(status("boom")[3] == 4, "  one key twice is one attempt")
trial("boom", "attempt", "--key", "f4", at=2011)
ok(status("mast") == (0, "failing", 4, 5, 0, ""), "a fifth: failing, on every host")
trial("mast", "record", "--key", "k5", at=2020)
ok(status("boom") == (0, "open", 5, 0, 0, ""), "a round that ran clears them")
trial("mast", "attempt", "--key", "f5", at=2020)
ok(status("boom")[3] == 1, "  and an attempt after it counts, in the same second too")
trial("keel", "record", "--key", "k6", at=99999)
for i in range(5):
    trial("mast", "attempt", "--key", "g%d" % i, at=2030 + i)
ok(status("mast")[1] == "failing", "five again, after a round by a clock far ahead: no host's time is trusted")
ok(trial("mast", "clear-failing", REGATTA_UNATTENDED="1")[0] == 2 and status("mast")[1] == "failing", "an unattended run may not clear them")
ok(trial("mast", "clear-failing")[0] == 0 and status("boom") == (0, "open", 6, 0, 0, ""), "clear-failing does, and leaves the count")

home_key = CFG / "wharf-runs/queue-repo"
home_key.rename(CFG / "aside")
home_key.symlink_to(ROOT / "nowhere")
ok(trial("boom", "record", "--key", "k7")[0] == 4 and status("boom")[:2] == (4, "unread"), "a home key that does not read is no missing one: exit 4")
home_key.unlink()
(CFG / "aside").rename(home_key)
ok(status("boom") == (0, "open", 7, 0, 0, ""), "  and the word was kept: counted once it reads")

print("  a home that takes no push")
before = stored()
hook.write_text("#!/bin/sh\necho no >&2\nexit 1\n")
hook.chmod(0o755)
rc, _, err = trial("keel", "record", "--key", "u1", at=3000)
ok(rc == 6 and "u1" not in stored()["rounds"], "a refused record exits 6: %d" % rc)
ok(status("keel") == (0, "unsent", 7, 0, 1, ""), "  its host reads unsent")
ok(status("mast")[1] == "open", "  and no other host does")
ok(trial("keel", "attempt", "--key", "u2", at=3001)[0] == 6 and status("keel")[4] == 2, "  a second word is kept beside it")
hook.unlink()
ok(status("keel", at=9000) == (0, "open", 8, 1, 0, ""), "once the push works, the next status sends both first")
ok(stored()["rounds"]["u1"] == {"at": 3000, "host": "keel"} and set(before["rounds"]) < set(stored()["rounds"]), "  with their own time, every earlier key kept")

hook.write_text("#!/bin/sh\nexit 1\n")
hook.chmod(0o755)
for word, key in (("attempt", "v1"), ("attempt", "v2"), ("record", "v3")):
    trial("keel", word, "--key", key)
hook.unlink()
mine = next((ROOT / "home-keel").rglob("trial-unsent.json"))
words = mine.read_text()
once = status("keel")
mine.write_text(words)   # as after a push whose answer was lost, or a call cut before its clean-up
ok(status("keel") == once == (0, "open", 9, 0, 0, ""), "words sent again change nothing: a counted round keeps what it cleared cleared")

hook.write_text("#!/bin/sh\nexit 1\n")
hook.chmod(0o755)
trial("keel", "attempt", "--key", "w0")
trial("keel", "record", "--key", "w1")
hook.unlink()
rc = trial("keel", "record", "--key", "v3")[0]   # v3 is counted already, w1 is not
ok(rc == 0 and "w1" in stored()["rounds"] and status("keel") == (0, "open", 10, 0, 0, ""),
   "a counted round said again drops no other round still kept here: %r" % (status("keel"),))

if os.getuid():   # root writes to a folder of any mode
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    os.chmod(mine.parent, 0o555)
    try:
        rc, got, _ = trial("keel", "record", "--key", "x1")
        shut = status("keel")
    finally:
        os.chmod(mine.parent, 0o755)
        hook.unlink()
    ok((rc, got.get("kept")) == (6, False) and shut[:2] == (4, "unread"), "a word neither kept nor sent: its host does not read open: %r" % (shut,))
    ok(status("keel") == (0, "open", 10, 0, 0, ""), "  and does once its words can be kept again")

print("  a store that does not read")
other = git("hash-object", "-w", "--stdin", data=b"{}\n").stdout.decode().strip()
for body, what in ((b'{"rounds": \xff', "torn"), (b"[]", "no object"), (b'{"rounds": []}', "rounds that are no map"),
                   (b'{"rounds": {"k1": 3}}', "a row that is none"), (b'{"failed": {"f": {"at": true, "host": "x"}}}', "a time that is none")):
    by_hand(body)
    tip = git("rev-parse", REF).stdout
    rc = [trial("mast", "status")[0], trial("mast", "record", "--key", "t1")[0], trial("mast", "clear-failing")[0]]
    ok(rc == [4, 4, 4] and git("rev-parse", REF).stdout == tip, "%s: exit 4 from each verb, nothing written: %r" % (what, rc))
by_hand(b'{"rounds": {}, "later": 1}')
ok(status("mast")[:3] == (0, "open", 1) and stored()["later"] == 1, "mended, the word kept meanwhile is sent, a later field kept")
git("update-ref", REF, git("-c", "user.name=t", "-c", "user.email=t@t", "commit-tree", git("mktree", data=(
    git("ls-tree", REF).stdout.decode() + "100644 blob %s\tretired.json\n" % other).encode()).stdout.decode().strip(), "-m", "x").stdout.decode().strip())
trial("mast", "record", "--key", "t2")
ok(b"retired.json" in git("ls-tree", REF).stdout and "t2" in stored()["rounds"], "a write keeps what sits beside the file")
kept = next((ROOT / "home-mast").rglob("trial-unsent.json"))
for body in ("{", "{}"):
    kept.write_text(body)
    ok(trial("mast", "status")[0] == 4, "this host's own kept words torn (%s): exit 4, no start" % body)
    rc, got, _ = trial("mast", "record", "--key", "t%d" % (2 + len(body)))
    ok((rc, got["kept"]) == (0, False) and "t%d" % (2 + len(body)) in stored()["rounds"], "  a new word still has its one try")
kept.write_text("{")
home_key.rename(CFG / "aside")
home_key.symlink_to(ROOT / "nowhere")
got = [trial("mast", v, "--key", "lost")[:2] for v in ("record", "attempt")]
ok([(rc, x.get("kept")) for rc, x in got] == [(4, False)] * 2, "neither the kept words nor the home key reads: exit 4, said not kept: %r" % (got,))
home_key.unlink()
(CFG / "aside").rename(home_key)
kept.unlink()
shutil.move(URL, URL + ".away")
rc, got, _ = trial("keel", "record", "--key", "away")
ok(rc == 4 and status("keel")[:2] == (4, "unread"), "a home that does not answer: exit 4, state unread: %r" % ((rc, got),))
shutil.move(URL + ".away", URL)
ok(status("keel")[1] == "open" and "away" in stored()["rounds"], "  the key is sent once it does")

print("  a confidential repo")
reg = ROOT / "repos.json"
for p in ("open", "shut", "far"):
    (ROOT / p).mkdir()
(ROOT / "home-mast/projects").mkdir()
(ROOT / "home-mast/projects/hw-work").symlink_to(ROOT / "far")
reg.write_text(json.dumps({"repos": {str(ROOT / p): {"hosts": ["mast"]} for p in ("open", "shut")},
                           "scopes": {"harbour-nine": {"confidential": True, "repos": [str(ROOT / "shut"), "hw-*"]}}}))
for p in ("shut", "far", "open"):
    trial("mast", "attempt", "--key", "c-" + p, "--repo", str(ROOT / p), at=9999, CLAUDE_REPOS_JSON=str(reg))
said = [trial("mast", "status", "--repo", str(ROOT / p), CLAUDE_REPOS_JSON=str(reg))[:2] for p in ("shut", "far", "open")]
ok([(rc, x["state"], "count" in x) for rc, x in said[:2]] == [(0, "refused", False)] * 2 and "count" in said[2][1],
   "status --repo: refused, by a link's name too, and the count of an open one: %r" % (said,))
ok([k for k in stored()["failed"] if k.startswith("c-")] == ["c-open"],
   "its attempt leaves nothing on the fleet's ref, a repo its scope knows by a link's name included: %r" % (stored()["failed"],))
if os.getuid():   # root reads a folder of any mode
    os.chmod(ROOT / "home-mast/projects", 0)
    try:
        rc, got, _ = trial("mast", "attempt", "--key", "c-dim", "--repo", str(ROOT / "open"), CLAUDE_REPOS_JSON=str(reg))
    finally:
        os.chmod(ROOT / "home-mast/projects", 0o755)
    ok((rc, got.get("kept")) == (6, False) and "c-dim" not in stored()["failed"], "  and where that does not read, nothing is sent, said with exit 6")
reg.write_text('{"repos":')
rc, got, _ = trial("mast", "attempt", "--key", "c-torn", "--repo", str(ROOT / "open"), CLAUDE_REPOS_JSON=str(reg))
ok((rc, got.get("kept")) == (6, False) and "c-torn" not in stored()["failed"], "  nor where the registry does not read")
rc, got, _ = trial("mast", "status", "--repo", str(ROOT / "open"), CLAUDE_REPOS_JSON=str(reg))
ok((rc, got["state"]) == (4, "unread"), "  whose status --repo is unread: %r" % (got,))
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
