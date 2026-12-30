#!/usr/bin/env python3
"""account-drain S4 (docs/account-drain-2026-11-25.md, "Held room"): the desk's drain plan on the hosts ref. `drain put`
writes drain.json at refs/regatta/hosts' root for the desk's `drain apply` alone, refusing a plan that does not read
before any fetch; every other writer of that ref keeps it; `drain get` reads it; `drain copy`, each sweep's, copies it
into the log dir for account, a torn plan copied as torn.

Run by test_queue.sh, inside its scratch HOME, config dir and queue home:
    python3 test_queue_drain.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import copy
import importlib.machinery
import json
import os
import subprocess
import sys
from pathlib import Path

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config  # noqa: E402
own_config.own(T, "test_queue.sh")
q = importlib.machinery.SourceFileLoader("dq_drain", QB).load_module()
QGIT = ["git", "--git-dir=%s" % (T / "queue.git")]
fails = []
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "LIGHTHOUSE_DESK")) and k != "REGATTA_UNATTENDED"}


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def cli(*args, stdin=None, **env):
    r = subprocess.run([sys.executable, QB] + list(args), input=stdin, capture_output=True, text=True,
                       env=dict(ENV, DISPATCH_HOST="laptop", DISPATCH_QUEUE_PUT_PAUSE="0", **env))
    return r.returncode, r.stdout, r.stderr


def on_ref(path):
    r = subprocess.run(QGIT + ["show", "%s:%s" % (q.HOSTS_REF, path)], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def copy_file():
    try:
        return json.loads(q.drain_copy_path().read_text())
    except (OSError, ValueError):
        return None


now = q.now()
PLAN = {"v": 1, "at": now, "by": "laptop", "accounts": {
    "acct-lend": {"labels": ["acct-lend"], "lend": True, "held": [2] + [4] * 48, "weeks": 3, "rate": 1.2, "committed": 1,
                  "drain_to": {"build": 95, "landing": 97}, "resets": now + 30 * 3600},
    "acct-open": {"labels": ["acct-open", "acct-twin"], "lend": False, "held": None, "weeks": 0, "rate": None,
                  "committed": None, "drain_to": {"build": 97, "landing": 99}, "resets": now + 90 * 3600}}}
DESK = {"LIGHTHOUSE_DESK": "1"}
subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], capture_output=True)


def own(p):
    """P, only when it lies under this suite's T: no delete here reaches past it."""
    p = Path(p)
    assert str(p.resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % p
    return p


if q.drain_copy_path().exists():
    own(q.drain_copy_path()).unlink()

print("  drain put: the desk's apply alone, a plan that reads")
rc, out, err = cli("drain", "put", stdin=json.dumps(PLAN))
ok(rc == 2 and "the desk's `drain apply` alone" in err and on_ref(q.DRAIN_FILE) is None,
   "no desk marker: refused, nothing on the ref (%d %s)" % (rc, err.strip()[-120:]))
rc, out, err = cli("drain", "put", stdin=json.dumps(PLAN), CLAUDE_CODE_SESSION_ID="s-1", **DESK)
ok(rc == 2 and on_ref(q.DRAIN_FILE) is None, "a session's put with the marker: refused too (%d)" % rc)
for what, bad in (("held", dict(PLAN["accounts"]["acct-lend"], held=[2, 4])),
                  ("drain_to", dict(PLAN["accounts"]["acct-lend"], drain_to={"build": 98, "landing": 99})),
                  ("labels", dict(PLAN["accounts"]["acct-lend"], labels=["../x"])),
                  ("acct-lend", dict(PLAN["accounts"]["acct-lend"], note="free text"))):
    p = copy.deepcopy(PLAN)
    p["accounts"]["acct-lend"] = bad
    rc, out, err = cli("drain", "put", stdin=json.dumps(p), **DESK)
    ok(rc == 2 and what in err and on_ref(q.DRAIN_FILE) is None, "a plan whose %s does not read: refused before any fetch (%s)"
       % (what, err.strip()[-100:]))
ok(q.drain_refusal(dict(PLAN, extra=1)) is not None and q.drain_refusal(PLAN) is None, "a key the plan has not, refused; the plan itself reads")
# S5: the steer's weight per vendor rides on the plan, and a weight that does not read refuses the whole plan
VEN = {"weight": 2.5, "needed": 1.2, "achieved": 0.48, "logins": ["acct-cx"], "resets": now + 40 * 3600}
ok(q.drain_refusal(dict(PLAN, vendors={"codex": VEN, "claude": dict(VEN, weight=0.25)})) is None
   and q.drain_refusal(dict(PLAN, vendors={})) is None, "S5: a plan with vendor weights reads, an empty set too")
for name, bad in (("a vendor word account does not know", {"gpt": VEN}), ("a weight past 4", {"codex": dict(VEN, weight=5)}),
                  ("a weight under ¼", {"codex": dict(VEN, weight=0.1)}), ("a weight that is a word", {"codex": dict(VEN, weight="2")}),
                  ("a login that is no label", {"codex": dict(VEN, logins=["a b"])}), ("no login", {"codex": dict(VEN, logins=[])}),
                  ("a key more", {"codex": dict(VEN, extra=1)}), ("a key less", {"codex": {k: VEN[k] for k in VEN if k != "resets"}})):
    ok(q.drain_refusal(dict(PLAN, vendors=bad)) is not None, "  refused: %s" % name)
ok("vendors" in (q.drain_refusal(dict(PLAN, vendors=[VEN])) or ""), "  refused: vendors as a list")
rc, out, err = cli("drain", "put", stdin=json.dumps(PLAN), **DESK)
ok(rc == 2 and "lighthouse/ops-host" in err and on_ref(q.DRAIN_FILE) is None, "no lighthouse/ops-host: refused (%s)" % err.strip()[-90:])
ops_host = own(Path(os.environ["REGATTA_CONFIG"]) / "lighthouse/ops-host")
ops_host.parent.mkdir(parents=True, exist_ok=True)
ops_host.write_text("desk-elsewhere\n")
rc, out, err = cli("drain", "put", stdin=json.dumps(PLAN), **DESK)
ok(rc == 2 and on_ref(q.DRAIN_FILE) is None, "another host is the desk: refused")
roles = Path(os.environ["REGATTA_CONFIG"]) / "roles.json"
roles.write_text(json.dumps({"repos": {}, "roles": {"desk": ["desk-elsewhere", "laptop"]}}))
ops_host.write_text("laptop\n")
rc, out, err = cli("drain", "put", stdin=json.dumps(PLAN), CLAUDE_REPOS_JSON=str(roles), **DESK)
ok(rc == 2 and "desk-elsewhere" in err and on_ref(q.DRAIN_FILE) is None,
   "the registry's role desk names another host, lighthouse/ops-host this one: refused (%s)" % err.strip()[-90:])
ops_host.write_text("laptop\n")
rc, out, err = cli("drain", "put", stdin=json.dumps(dict(PLAN, by="desk-elsewhere")), **DESK)
ok(rc == 2 and on_ref(q.DRAIN_FILE) is None, "a plan another host signed: refused")
rc, out, err = cli("drain", "put", stdin=json.dumps(PLAN), **DESK)
ok(rc == 0 and json.loads(out)["result"] == "pushed" and on_ref(q.DRAIN_FILE) == PLAN,
   "the desk's put: drain.json at the hosts ref's root, as written (%d %s)" % (rc, err.strip()[-120:]))
c = copy_file()
ok(c and c.get("drain") == PLAN and not c.get("torn"), "…and the desk's own copy written at once")

print("  every writer of the hosts ref keeps drain.json")
row_f = own(T / "drain-host-row.json")
row_f.write_text(json.dumps({"host": "laptop", "at": now, "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}))
rc, out, err = cli("hosts", "put", "--file", str(row_f), "--refresh")
ok(rc == 0 and on_ref("hosts/laptop.json") is not None and on_ref(q.DRAIN_FILE) == PLAN,
   "a host's put: its row written, the plan kept (%d %s)" % (rc, err.strip()[-120:]))
rc, out, err = cli("switch", "off", "laptop")
ok(rc == 0 and on_ref(q.SWITCH_FILE) is not None and on_ref(q.DRAIN_FILE) == PLAN, "a lane switch: written, the plan kept (%d %s)"
   % (rc, err.strip()[-120:]))
cli("switch", "on", "laptop")
p2 = dict(PLAN, at=now + 60)
rc, out, err = cli("drain", "put", stdin=json.dumps(p2), **DESK)
ok(rc == 0 and on_ref(q.DRAIN_FILE) == p2 and on_ref("hosts/laptop.json") is not None and on_ref(q.SWITCH_FILE) is not None,
   "a second put replaces the plan alone: the rows and the switches kept")

print("  drain get and the sweep's copy")
rc, out, err = cli("drain", "get")
ok(rc == 0 and json.loads(out)["drain"] == p2, "get: the plan as written")
own(q.drain_copy_path()).unlink()
rc, out, err = cli("drain", "copy")
c = copy_file()
ok(rc == 0 and c and c.get("drain") == p2 and c.get("sha") and isinstance(c.get("copied"), int), "copy: the plan into the log dir, its sha and when")
# a torn plan on the ref: copied as torn, never left as the older good copy
blob = subprocess.run(QGIT + ["hash-object", "-w", "--stdin"], input="{not json", capture_output=True, text=True).stdout.strip()
base = subprocess.run(QGIT + ["rev-parse", q.HOSTS_REF], capture_output=True, text=True).stdout.strip()
top = [e for e in subprocess.run(QGIT + ["ls-tree", base], capture_output=True, text=True).stdout.splitlines()
       if not e.endswith("\t" + q.DRAIN_FILE)] + ["100644 blob %s\t%s" % (blob, q.DRAIN_FILE)]
tree = subprocess.run(QGIT + ["mktree"], input="\n".join(top) + "\n", capture_output=True, text=True).stdout.strip()
commit = subprocess.run(QGIT[:1] + ["-c", "user.name=suite", "-c", "user.email=suite"] + QGIT[1:]
                        + ["commit-tree", tree, "-p", base, "-m", "torn"], capture_output=True, text=True).stdout.strip()
subprocess.run(QGIT + ["update-ref", q.HOSTS_REF, commit], check=True)
rc, out, err = cli("drain", "copy")
c = copy_file()
ok(rc == 0 and c and c.get("drain") is None and "does not parse" in str(c.get("torn")), "a torn plan: copied as torn (%s)" % (c or {}).get("torn"))
rc, out, err = cli("drain", "get")
ok(rc == 4 and json.loads(out)["unreadable"], "…and get says it does not read, exit 4")
rc, out, err = cli("hosts", "put", "--file", str(row_f), "--refresh")
ok(rc == 0 and subprocess.run(QGIT + ["show", "%s:%s" % (q.HOSTS_REF, q.DRAIN_FILE)], capture_output=True, text=True).stdout == "{not json",
   "a host's put keeps even a torn plan as the blob it is")
rc, out, err = cli("drain", "put", stdin=json.dumps(PLAN), **DESK)
ok(rc == 0 and on_ref(q.DRAIN_FILE) == PLAN, "the desk's next put writes over a torn plan")
subprocess.run(QGIT + ["update-ref", "-d", q.HOSTS_REF], capture_output=True)
own(q.drain_copy_path()).unlink(missing_ok=True)

print("drain plan cases: %s" % ("all ok" if not fails else "%d failed" % len(fails)))
sys.exit(1 if fails else 0)
