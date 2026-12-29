#!/usr/bin/env python3
"""evolve-any-node-build S7: `dispatch-queue records put` and `lib/records_ref.py`.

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
        [sys.executable, QB, *args],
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

# 10. Clean up our refs so later test_queue.sh sections see a clean store
for h in ("hosta", "hostb"):
    subprocess.run(QGIT + ["update-ref", "-d", fleet_ref(h)], capture_output=True)

print("records ref cases: %s" % ("all ok" if not fails else "%d failed" % len(fails)))
sys.exit(1 if fails else 0)
