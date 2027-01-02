#!/usr/bin/env python3
"""evolve-any-node-build S7 and S8: `dispatch-queue records put`, `records fetch` and `lib/records_ref.py`.

Each host writes only its own ref (`refs/regatta/records/<host>`) on the queue home; --host is refused;
the UTC day's first push is a root commit and later pushes the same day sit on it; symlinks, dot-files and
over-cap trees are refused; --dry-run writes nothing; two hosts push concurrently without contention.

Run by test_queue.sh, inside its scratch HOME, config dir and queue home:
    python3 test_records_ref.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_queue.sh")

QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
ENV = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") and k != "REGATTA_UNATTENDED"}
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def cli(*args, host="hosta", **env):
    r = subprocess.run(
        [sys.executable, str(Path(QB).resolve()), *args],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        env=dict(ENV, DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0", **env),
    )
    return r.returncode, r.stdout, r.stderr


def last_json(text):
    for line in reversed((text or "").splitlines()):
        s = line.strip()
        if s.startswith("{") and s.endswith("}"):
            return json.loads(s)
    return {}


def fleet_ref(host):
    return "refs/regatta/records/x" + hashlib.sha256(("host:" + host.lower()).encode()).hexdigest()[:8]


def ref_sha(ref):
    r = subprocess.run(QGIT + ["rev-parse", "-q", "--verify", ref], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def parent_shas(commit):
    r = subprocess.run(QGIT + ["rev-list", "--parents", "-n", "1", commit], capture_output=True, text=True)
    parts = r.stdout.strip().split() if r.returncode == 0 else []
    return parts[1:]


def show_blob(ref, rel):
    r = subprocess.run(QGIT + ["show", "%s:%s" % (ref, rel)], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def seed_dir(root, files):
    root.mkdir(parents=True, exist_ok=True)
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")


WORK = T / "records-ref-suite"
WORK.mkdir(parents=True, exist_ok=True)

# 1. --host is refused (each host writes only its own ref)
d1 = WORK / "d1"
seed_dir(d1, {
    "calls/2026-12-27.csv": "day,host,project\n2026-12-27,hosta,harbor\n",
    "ops.jsonl": '{"as_of":1798365600,"host":"hosta"}\n',
    "aurora/evolve/probes.jsonl": '{"time":"2026-12-27T10:00:00Z","fenced":0}\n',
    "plumb/asks/asks.jsonl": '{"id":"a1","date":"2026-12-27","project":"harbor"}\n',
})
rc, out, err = cli("records", "put", "--dir", str(d1), "--host", "hostb", "--day", "2026-12-27")
ok(rc == 2 and "no --host" in err and not ref_sha(fleet_ref("hostb")),
   "records put: --host refused, nothing written (%d %s)" % (rc, err.strip()[-100:]))
rc, _, err = cli("records", "put", "--dir", str(d1), "--dry-run", host="..")
ok(rc == 2 and "invalid host name" in err,
   "records put: a neutral marker does not excuse an invalid source hostname")

# 2. --dry-run measures without pushing
rc, out, err = cli("records", "put", "--dir", str(d1), "--day", "2026-12-27", "--dry-run")
j = last_json(out)
ok(rc == 0 and j.get("result") == "dry-run" and j.get("files") == 4 and j.get("raw_bytes", 0) > 0
   and j.get("zlib_bytes", 0) > 0 and not ref_sha(fleet_ref("hosta")),
   "records put --dry-run: counts and bytes reported, no ref pushed (%s)" % j)

# 3. Symlinks, dot-files and over-cap trees are refused
d_link = WORK / "d_link"
seed_dir(d_link, {"ops.jsonl": '{"as_of":1}\n'})
os.symlink(str(d1 / "ops.jsonl"), str(d_link / "sneaky.jsonl"))
rc, _, err = cli("records", "put", "--dir", str(d_link), "--day", "2026-12-27")
ok(rc == 2 and "symlink" in err.lower() and not ref_sha(fleet_ref("hosta")),
   "records put: symlink inside dir refused (%d)" % rc)

link_root = WORK / "link_root"
os.symlink(str(d1), str(link_root))
rc, _, err = cli("records", "put", "--dir", str(link_root), "--day", "2026-12-27")
ok(rc == 2 and "symlink" in err.lower(), "records put: symlink as --dir refused (%d)" % rc)

d_dot = WORK / "d_dot"
seed_dir(d_dot, {".secret": "nope\n"})
rc, _, err = cli("records", "put", "--dir", str(d_dot), "--day", "2026-12-27")
ok(rc == 2 and "disallowed" in err.lower(), "records put: dot-file refused (%d)" % rc)

rc, _, err = cli("records", "put", "--dir", str(d1), "--day", "2026-12-27", DISPATCH_RECORDS_MAX_BYTES="20")
ok(rc == 2 and "exceeds" in err.lower(), "records put: over-cap tree refused (%d)" % rc)

# 4. Day 1 first push: root commit with nested paths
rc, out, err = cli("records", "put", "--dir", str(d1), "--day", "2026-12-27")
j1 = last_json(out)
c1 = ref_sha(fleet_ref("hosta"))
ok(rc == 0 and j1.get("result") == "pushed" and j1.get("root") is True and c1 == j1.get("commit")
   and parent_shas(c1) == [],
   "day 1 first push: root commit (0 parents) on refs/regatta/records/hosta (%s)" % j1)
ok(show_blob(fleet_ref("hosta"), "calls/2026-12-27.csv") == "day,host,project\n2026-12-27,hosta,harbor\n"
   and show_blob(fleet_ref("hosta"), "aurora/evolve/probes.jsonl") == '{"time":"2026-12-27T10:00:00Z","fenced":0}\n'
   and show_blob(fleet_ref("hosta"), "plumb/asks/asks.jsonl") == '{"id":"a1","date":"2026-12-27","project":"harbor"}\n',
   "day 1 push: nested trees and blobs preserved intact")

# 5. Same tree again same day: unchanged (no new commit)
rc, out, err = cli("records", "put", "--dir", str(d1), "--day", "2026-12-27")
j_same = last_json(out)
ok(rc == 0 and j_same.get("result") == "unchanged" and ref_sha(fleet_ref("hosta")) == c1,
   "same tree same day: unchanged, commit SHA kept (%s)" % j_same)

# 6. Updated tree later the SAME day: child commit sitting on day 1's root
d1b = WORK / "d1b"
seed_dir(d1b, {
    "calls/2026-12-27.csv": "day,host,project\n2026-12-27,hosta,harbor\n",
    "ops.jsonl": '{"as_of":1798365600,"host":"hosta"}\n{"as_of":1798387200,"host":"hosta"}\n',
})
rc, out, err = cli("records", "put", "--dir", str(d1b), "--day", "2026-12-27")
j2 = last_json(out)
c2 = ref_sha(fleet_ref("hosta"))
ok(rc == 0 and j2.get("result") == "pushed" and j2.get("root") is False and parent_shas(c2) == [c1],
   "day 1 second push: child commit sitting on day 1's root (%s parents=%s)" % (j2.get("result"), parent_shas(c2)))

# 7. Next UTC day: new root commit (0 parents)
rc, out, err = cli("records", "put", "--dir", str(d1b), "--day", "2026-12-28")
j3 = last_json(out)
c3 = ref_sha(fleet_ref("hosta"))
ok(rc == 0 and j3.get("result") == "pushed" and j3.get("root") is True and parent_shas(c3) == [] and c3 != c2,
   "day 2 first push: new root commit replaces day 1 chain (0 parents)")

# 8. --root forces a root commit even on the same UTC day
d1c = WORK / "d1c"
seed_dir(d1c, {"ops.jsonl": '{"as_of":1798400000,"host":"hosta"}\n'})
rc, out, err = cli("records", "put", "--dir", str(d1c), "--day", "2026-12-28", "--root")
j4 = last_json(out)
c4 = ref_sha(fleet_ref("hosta"))
ok(rc == 0 and j4.get("result") == "pushed" and j4.get("root") is True and parent_shas(c4) == [],
   "--root forces a root commit even on the same UTC day")

# 9. Two hosts pushing concurrently write their own refs with zero contention
d_ha, d_hb = WORK / "two-a", WORK / "two-b"
seed_dir(d_ha, {"ops.jsonl": '{"as_of":1798450000,"host":"hosta"}\n'})
seed_dir(d_hb, {"ops.jsonl": '{"as_of":1798450001,"host":"hostb"}\n'})
with ThreadPoolExecutor(max_workers=2) as pool:
    fa = pool.submit(cli, "records", "put", "--dir", str(d_ha), "--day", "2026-12-29", host="hosta")
    fb = pool.submit(cli, "records", "put", "--dir", str(d_hb), "--day", "2026-12-29", host="hostb")
    ra, rb = fa.result(), fb.result()
ok(ra[0] == 0 and rb[0] == 0
   and show_blob(fleet_ref("hosta"), "ops.jsonl") == '{"as_of":1798450000,"host":"hosta"}\n'
   and show_blob(fleet_ref("hostb"), "ops.jsonl") == '{"as_of":1798450001,"host":"hostb"}\n',
   "two hosts at once: each writes its own ref cleanly without interfering")

# 9b. Leaf OSError (unreadable file) and non-UTF-8 entry name -> Refused (exit 2), not traceback (exit 5)
if os.geteuid() != 0:
    d_unr = WORK / "unreadable"
    seed_dir(d_unr, {"ops.jsonl": '{"as_of":1798450000,"host":"hosta"}\n'})
    (d_unr / "ops.jsonl").chmod(0o000)
    try:
        rc, _, err = cli("records", "put", "--dir", str(d_unr), "--day", "2026-12-29")
    finally:
        (d_unr / "ops.jsonl").chmod(0o644)
    ok(rc == 2 and "does not read" in err.lower(), "records put: unreadable leaf file refused exit 2 (%d)" % rc)

sys.path.insert(0, str(Path(QB).resolve().parent.parent / "lib"))
import records_ref  # noqa: E402
from unittest.mock import patch  # noqa: E402
d_utf = WORK / "utf-check"
d_utf.mkdir(parents=True, exist_ok=True)
class _BadEntry:
    name = "bad\udcff.jsonl"
    path = str(d_utf / "x")
with patch("os.scandir", return_value=[_BadEntry()]):
    try:
        records_ref.scan_tree(d_utf)
        bad_utf_ok = False
    except ValueError as exc:
        bad_utf_ok = "non-utf-8" in str(exc).lower()
ok(bad_utf_ok, "scan_tree: non-UTF-8 entry name raises ValueError (converted to Refused exit 2)")

# 9c. Fleet.heal heals dangling loose and packed refs/regatta/records/* refs in the shared clone
import importlib.machinery  # noqa: E402
qmod = importlib.machinery.SourceFileLoader("dq_rec_heal", QB).load_module()
clone_dir = qmod.qdir() / "clone.git"
dead_sha = "1111111111111111111111111111111111111111"
loose_ref = clone_dir / "refs/regatta/records/stale-loose"
loose_ref.parent.mkdir(parents=True, exist_ok=True)
loose_ref.write_text(dead_sha + "\n")
packed_path = clone_dir / "packed-refs"
prior_packed = packed_path.read_text() if packed_path.is_file() else "# pack-refs with: peeled fully-peeled sorted \n"
packed_path.write_text(prior_packed + "%s refs/regatta/records/stale-packed\n" % dead_sha)
fleet = qmod.Fleet(qmod.home())
dropped = fleet.heal()
dropped_refs = {r for r, _ in dropped}
ok("refs/regatta/records/stale-loose" in dropped_refs and "refs/regatta/records/stale-packed" in dropped_refs,
   "Fleet.heal drops dangling loose and packed refs/regatta/records/* refs (%s)" % (sorted(dropped_refs),))
rc, out, err = cli("records", "put", "--dir", str(d_ha), "--day", "2026-12-29", host="hosta")
ok(rc == 0, "records put succeeds cleanly after Fleet.heal drops dangling records refs (%d)" % rc)

# 10. The reading side (S8): every host's copy into a folder of the caller's
INTO = WORK / "fetched"
MA, MB = (fleet_ref(h).rsplit("/", 1)[-1] for h in ("hosta", "hostb"))


def fetched():
    rc, out, err = cli("records", "fetch", "--into", str(INTO), host="hostc")
    return rc, last_json(out), err


def held(mark, rel="ops.jsonl"):
    p = INTO / mark / rel
    return p.read_text() if p.is_file() else None


rc, j, err = fetched()
ok(rc == 0 and j["result"] == "fetched" and sorted(j["hosts"]) == sorted((MA, MB)) and j["hosts"][MA]["commit"] == ref_sha(fleet_ref("hosta"))
   and held(MA) == show_blob(fleet_ref("hosta"), "ops.jsonl") and held(MB) == show_blob(fleet_ref("hostb"), "ops.jsonl"),
   "records fetch: every host's copy in a folder of its mark (%d %s %s)" % (rc, j, err[-200:]))
stood = (INTO / MB).stat().st_ino
rc, _, _ = cli("records", "put", "--dir", str(d_ha), "--day", "2026-12-30", host="hosta")
ok(rc == 0 and parent_shas(ref_sha(fleet_ref("hosta"))) == [] and ref_sha(fleet_ref("hosta")) != j["hosts"][MA]["commit"],
   "the same copy on a new UTC day is a new root: a quiet host's ref stays young")
rc, _, _ = cli("records", "put", "--dir", str(d1b), "--day", "2026-12-30", host="hosta")
(INTO / MA / "left.jsonl").write_text("{}\n")
rc, j, _ = fetched()
ok(rc == 0 and held(MA) == show_blob(fleet_ref("hosta"), "ops.jsonl") and held(MA, "calls/2026-12-27.csv") and held(MA, "left.jsonl") is None
   and (INTO / MB).stat().st_ino == stood, "a moved ref's folder is swapped whole, an unmoved one's is left as it stands")
with patch.object(records_ref, "_copy_tip", side_effect=ValueError("torn")):
    cli("records", "put", "--dir", str(d_ha), "--day", "2026-12-30", host="hosta")
    was = held(MA)
    j, rc = records_ref.fetch(qmod, INTO)
ok(rc == 6 and j["result"] == "torn" and j["torn"] == [MA] and MB in j["hosts"] and held(MA) == was,
   "a tip that does not read keeps that host's old copy, and is said (%d %s)" % (rc, j))
class _ShortStore:
    def gitb(self, *args, **kw):
        if args[0] == "ls-tree":
            return subprocess.CompletedProcess(args, 0, b"100644 blob " + b"a" * 40 + b" 10\tops.jsonl\0", b"")
        return subprocess.CompletedProcess(args, 0, b"a" * 40 + b" blob 10\nshort", b"")
try:
    records_ref._copy_tip(_ShortStore(), "b" * 40, WORK / "short-dest")
    short_ok = False
except ValueError:
    short_ok = True
ok(short_ok, "_copy_tip refuses truncated cat-file --batch output")
# Real end-to-end retire + hosts put on an isolated queue home (no mock, no prior `dispatch-queue list`):
# both a cold host and a warm host whose cached queue ref predates the retirement exclude the retired host and resolve names.
rq = WORK / "retire-queue.git"
subprocess.run(["git", "init", "-q", "--bare", str(rq)], check=True)
rcfg = WORK / "retire-cfg"
(rcfg / "wharf-runs").mkdir(parents=True)
(rcfg / "wharf-runs/queue-repo").write_text(str(rq) + "\n")
(rcfg / "wharf-runs/hosts-sample").write_text("off\n")
(rcfg / "regatta").mkdir(parents=True)
(rcfg / "regatta/projects").write_text(str(WORK) + "\n")


def rcli(*args, host="hosta", home=None):
    hdir = home or (WORK / ("rhome-" + host))
    hdir.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        [sys.executable, str(Path(QB).resolve()), *args],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        cwd=str(WORK),
        env=dict(ENV, HOME=str(hdir), REGATTA_CONFIG=str(rcfg), DISPATCH_HOST=host, DISPATCH_QUEUE_PUT_PAUSE="0"),
    )
    return r.returncode, r.stdout, r.stderr


import time
now_ts = int(time.time())
for hname, hat in (("hosta", now_ts), ("hostb", now_ts - 8 * 3600)):
    hrow = WORK / ("%s-row.json" % hname)
    hrow.write_text(json.dumps({"host": hname, "at": hat, "load": {}, "mem": {}, "limits": {},
                                "headroom": {"room": True}, "slots": {"busy": 0, "cap": 3}, "runs": []}) + "\n")
    rc, _, err = rcli("hosts", "put", "--file", str(hrow), "--refresh", host=hname)
    ok(rc == 0, "retire fixture: %s hosts put succeeds (%d %s)" % (hname, rc, err[-160:]))
rc, _, err = rcli("records", "put", "--dir", str(d_ha), "--day", "2026-12-30", host="hosta")
ok(rc == 0, "retire fixture: hosta records put succeeds (%d %s)" % (rc, err[-160:]))
rc, _, err = rcli("records", "put", "--dir", str(d_hb), "--day", "2026-12-30", host="hostb")
ok(rc == 0, "retire fixture: hostb records put succeeds (%d %s)" % (rc, err[-160:]))
warm_into, cold_into = WORK / "warm-fetched", WORK / "cold-fetched"
# Warm host fetches BEFORE retirement (caches pre-retirement queue/hosts state and materializes both hosts)
rc, out, err = rcli("records", "fetch", "--into", str(warm_into), host="hostw")
jw = last_json(out)
ok(rc == 0 and sorted(jw["hosts"]) == sorted((MA, MB)) and jw["hosts"][MA]["name"] == "hosta" and (warm_into / MB).is_dir(),
   "warm host before retire gets both copies and hosta's name (%d %s %s)" % (rc, jw, err[-160:]))
# Real retirement of hostb from hosta (no `dispatch-queue list` on hostw or hostd afterwards)
rc, out, err = rcli("retire", "hostb", "--why", "decommissioned", host="hosta")
ok(rc == 0, "real dispatch-queue retire hostb succeeds (%d %s %s)" % (rc, out[-120:], err[-160:]))
# Cold second host (never ran list or hosts get): sees retirement and hosta's name at once
rc, out, err = rcli("records", "fetch", "--into", str(cold_into), host="hostd")
jc = last_json(out)
ok(rc == 0 and list(jc["hosts"]) == [MA] and jc["hosts"][MA]["name"] == "hosta" and jc["retired"] == 1 and not (cold_into / MB).exists(),
   "cold host fetches fresh retirements and host names without prior list (%d %s %s)" % (rc, jc, err[-160:]))
# Warm host with pre-retirement cache: refreshes queue ref, removes hostb's copy, keeps hosta with name
rc, out, err = rcli("records", "fetch", "--into", str(warm_into), host="hostw")
jw2 = last_json(out)
ok(rc == 0 and list(jw2["hosts"]) == [MA] and jw2["hosts"][MA]["name"] == "hosta" and jw2["retired"] == 1 and not (warm_into / MB).exists(),
   "warm host refreshes retirements on records fetch and removes retired copy (%d %s %s)" % (rc, jw2, err[-160:]))
fetched()
subprocess.run(QGIT + ["update-ref", "-d", fleet_ref("hostb")], capture_output=True)
rc, j, _ = fetched()
ok(rc == 0 and list(j["hosts"]) == [MA] and not (INTO / MB).exists(), "and so is one whose ref is gone")
cli("records", "put", "--dir", str(d1b), "--day", "2026-12-31", host="hosta")
lock = clone_dir / (fleet_ref("hosta") + ".lock")   # beside a local ref behind the home's, so the fetch must move it
subprocess.run(["git", "--git-dir=" + str(clone_dir), "update-ref", fleet_ref("hosta"), j["hosts"][MA]["commit"]], check=True)
lock.write_text("")
rc, j, _ = fetched()
ok(rc == 0 and j["hosts"][MA]["commit"] == ref_sha(fleet_ref("hosta")) and not lock.exists(), "a ref lock a killed fetch left behind is cleared (%d %s)" % (rc, j))
cli("records", "put", "--dir", str(d_ha), "--day", "2026-12-31", host="hosta")
was, rename = held(MA), os.rename
with patch.object(records_ref.os, "rename", side_effect=lambda a, b: rename(a, b) if Path(b).name != MA or str(a).endswith(".old") else (_ for _ in ()).throw(OSError(28, "full"))):
    j, rc = records_ref.fetch(qmod, INTO)
ok(rc == 6 and j["result"] == "failed" and held(MA) == was and MA not in j["hosts"],
   "a copy that cannot be moved in leaves the old one standing, and is not named as come (%d %s)" % (rc, j))
rc, j, _ = fetched()
ok(rc == 0 and held(MA) == show_blob(fleet_ref("hosta"), "ops.jsonl"), "and the next fetch brings it")
with patch.object(qmod, "home", return_value=str(T / "no-such-queue.git")):
    j, rc = records_ref.fetch(qmod, INTO)
ok(rc == 6 and j["result"] == "down" and j["why"] and held(MA) is not None, "a home that does not answer: exit 6, the copies left (%d %s)" % (rc, j))
cli("records", "put", "--dir", str(d1b), "--day", "2027-01-01", host="hosta")
cli("records", "put", "--dir", str(d_ha), "--day", "2027-01-01", host="hostb")
was, copytree, copied = (held(MA), held(MB)), records_ref.shutil.copytree, []


def full_disk(src, dst, *a, **k):
    copied.append(dst)
    if len(copied) == 2:
        raise records_ref.shutil.Error([(str(src), str(dst), "No space left on device")])
    return copytree(src, dst, *a, **k)


with patch.object(records_ref.shutil, "copytree", side_effect=full_disk):
    j, rc = records_ref.fetch(qmod, INTO)
ok(rc == 6 and j["result"] == "failed" and len(copied) == 2 and (held(MA), held(MB)) == was and "None" not in j["why"],
   "a disk that fills on the second copy leaves every old one standing, and is said (%d %s)" % (rc, j))
unlocked = False
with patch.object(records_ref.fcntl, "flock", side_effect=OSError(45, "Operation not supported")):
    with records_ref._into_lock(qmod, INTO):
        unlocked = True
ok(unlocked, "a share without flock is fetched into unlocked")
# a clone that lost one blob a same-day child still names: a plain fetch skips it as here, so the ref is refetched once
same = WORK / "same-blob"
seed_dir(same, {"keep.jsonl": '{"keep":1}\n', "ops.jsonl": '{"n":1}\n'})
cli("records", "put", "--dir", str(same), "--day", "2027-01-02", host="hosta")
rc, j, _ = fetched()
LOCAL = ["git", "--git-dir=" + str(clone_dir)]
kept_blob = subprocess.run(LOCAL + ["rev-parse", fleet_ref("hosta") + ":keep.jsonl"], capture_output=True, text=True, check=True).stdout.strip()
for i, pack in enumerate(sorted((clone_dir / "objects/pack").glob("*.pack"))):
    away = WORK / ("lost-%d.pack" % i)
    os.rename(pack, away)
    for x in (clone_dir / "objects/pack").glob(pack.stem + ".*"):
        x.unlink()
    with open(away, "rb") as fh:
        subprocess.run(LOCAL + ["unpack-objects", "-q"], stdin=fh, check=True)
loose = clone_dir / "objects" / kept_blob[:2] / kept_blob[2:]
was_loose = loose.is_file()
loose.unlink()
seed_dir(same, {"ops.jsonl": '{"n":2}\n'})
# pushed from a clone of its own, as another host's put is
cli("records", "put", "--dir", str(same), "--day", "2027-01-02", host="hosta", HOME=str(WORK / "other-home"))
rc, j, err = fetched()
ok(was_loose and rc == 0 and not j["torn"] and held(MA) == '{"n":2}\n' and held(MA, "keep.jsonl") == '{"keep":1}\n',
   "a clone that lost a file of a tip fetches it again, no torn copy (%d %s %s)" % (rc, j, err[-160:]))
# stopped between two folders: the one already in is named with the commit it holds, so its reader does not take it for swapped
for n, h in ((3, "hosta"), (4, "hostb")):
    seed_dir(same, {"ops.jsonl": '{"n":%d}\n' % n})
    cli("records", "put", "--dir", str(same), "--day", "2027-01-03", host=h)
moved = []


def second_stuck(a, b):
    if Path(b).name in (MA, MB) and not str(a).endswith(".old"):
        moved.append(Path(b).name)
        if len(moved) > 1:
            raise OSError(13, "denied")
    return rename(a, b)


with patch.object(records_ref.os, "rename", side_effect=second_stuck):
    j, rc = records_ref.fetch(qmod, INTO)
ok(rc == 6 and j["result"] == "failed" and len(moved) == 2 and list(j["hosts"]) == moved[:1]
   and j["hosts"][moved[0]]["commit"] == held(moved[0], ".tip").strip(), "a fetch stopped between two folders names the one that came (%d %s)" % (rc, j))
fetched()
stood = sorted(p.name for p in INTO.iterdir())
for flags in (["--dry-run"], ["--root"], ["--day", "2026-12-30"], ["--dir", "x"], ["--host", "hosta"]):
    rc, _, err = cli("records", "fetch", "--into", str(INTO), *flags)
    ok(rc == 2 and "records fetch: no %s" % flags[0] in err, "records fetch refuses %s by name (%d %s)" % (flags[0], rc, err[-120:]))
rc, _, err = cli("records", "put", "--dir", str(d_ha), "--into", str(INTO))
ok(rc == 2 and "records put: no --into" in err and sorted(p.name for p in INTO.iterdir()) == stood, "and records put --into (%d %s)" % (rc, err[-120:]))
rc, _, err = cli("records", "fetch")
ok(rc == 2 and "--into" in err, "records fetch wants its folder named (%d %s)" % (rc, err[-120:]))
ok(not [p.name for p in INTO.iterdir() if p.name.startswith(".new-")], "no working folder is left behind")

# 11. Clean up our refs so later test_queue.sh sections see a clean store
for h in ("hosta", "hostb"):
    subprocess.run(QGIT + ["update-ref", "-d", fleet_ref(h)], capture_output=True)

print("records ref cases: %s" % ("all ok" if not fails else "%d failed" % len(fails)))
sys.exit(1 if fails else 0)
