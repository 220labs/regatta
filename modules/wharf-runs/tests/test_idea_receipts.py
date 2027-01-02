#!/usr/bin/env python3
"""idea-start S6 (docs/idea-start-2026-12-22.md): the rules of an idea's admission receipt (idea_receipts.py), how
dispatch-queue reads the file, and its refusal of ungranted puts on a reserved topic. That each write carries the file is
test_ships_file.py's.

Run by test_queue.sh, inside its scratch HOME and config dir:
    python3 test_idea_receipts.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_ideas", QB)
ir = q.idea_receipts()
sys.path.insert(0, str(Path(QB).resolve().parents[1] / "lib"))
import topicname
now = q.now()
os.environ.update(DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(now))
BOX = T / "idea-receipts-box"
assert str(BOX.resolve()).startswith(str(T.resolve()) + os.sep)
OWN = q.cache() / "queue-local" / "harbour-ideas"   # this file's own folder store, outside BOX: gone before and after
assert str(OWN.resolve()).startswith(str(T.resolve()) + os.sep)
shutil.rmtree(BOX, ignore_errors=True)
shutil.rmtree(OWN, ignore_errors=True)
CFG = BOX / "cfg"
CFG.mkdir(parents=True)
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def raises(kind, call, *args, **kw):
    try:
        call(*args, **kw)
    except kind as x:
        return str(x) or kind.__name__
    return ""


KEY, NONCE, TIP = "note-0123456789ab", "a1b2c3d4e5f6", "a" * 40
TOPIC = ir.make_topic(KEY, NONCE)
BRANCH = "claude/laptop/2026-12-28-" + TOPIC
FACTS = {"destination": "shop", "attempt": TOPIC, "branch": BRANCH, "seed_tip": TIP}

print("  the topic")
ok(TOPIC == "bl-idea-v1-0123456789ab-a1b2c3d4e5f6" and ir.idea_key(TOPIC) == KEY and ir.reserved(TOPIC), "a topic names its idea's key")
ok(topicname.TOPIC_RE.fullmatch(TOPIC) is not None and q.topic_of(BRANCH) == TOPIC, "  and pickup and the queue take it as a branch's topic")
ok(ir.make_topic(KEY) != ir.make_topic(KEY), "two attempts at one idea are two topics")
for bad in ("bl-idea-v2-0123456789ab-a1b2c3d4", "bl-idea-v1", "bl-idea-v1-0123456789ab", "bl-idea-v1-0123456789ab-a1b2c3d",
            "bl-idea-v1-0123456789ab-a1b2c3d4e5f60", "bl-idea-v1-0123456789AB-a1b2c3d4", TOPIC + "-raw", TOPIC + "\n"):
    ok(ir.reserved(bad) and raises(ValueError, ir.idea_key, bad), "%r is reserved and names no idea" % bad)
for free in ("bl-idea-start-s6-a1b2", "bl-idea-verify", "idea-start-s6-small", "x-" + TOPIC, "", None):
    ok(not ir.reserved(free) and raises(ValueError, ir.idea_key, free), "%r is an ordinary topic" % (free,))
for key, nonce in ((KEY[5:], NONCE), ("note-xyz", NONCE), (KEY, "short"), (None, NONCE)):
    ok(raises(ValueError, ir.make_topic, key, nonce), "no topic from %r, %r" % (key, nonce))

print("  the receipt")
ADMITTED = {"version": 1, **FACTS, "idea_key": KEY, "state": "admitted", "job_id": "job-1", "entry_id": "entry-1",
            "authority": "manual", "grant_id": None, "admitted_at": now, "admitted_by": "laptop"}
SEALED = {"version": 1, "destination": "shop", "attempt": TOPIC, "idea_key": KEY, "state": "sealed", "job_id": None,
          "sealed_at": now, "sealed_by": "laptop", "why": "no seed by its time"}
TERMINAL = dict(ADMITTED, state="terminal", authority="grant", grant_id="b" * 32,
                terminal={"at": now, "by": "laptop", "job_id": ADMITTED["job_id"], "entry_id": ADMITTED["entry_id"],
                          "proof": {"road": "landed"}})


def doc(row, dest="shop", attempt=TOPIC):
    return {"version": 1, "receipts": {dest: {attempt: row}}}


def body(d):
    return json.dumps(d).encode()


for row in (ADMITTED, SEALED, dict(SEALED, branch=BRANCH, seed_tip=TIP), TERMINAL):
    ok(ir.parse(body(doc(row))) == doc(row), "a receipt reads: %s, %s" % (row["state"], row.get("authority")))
ok(ir.parse(b"") == {"version": 1, "receipts": {}}, "no bytes are no receipts")
for what, row in (
        ("a version this code does not know", dict(ADMITTED, version=2)), ("true for a version", dict(ADMITTED, version=True)),
        ("another idea's key", dict(ADMITTED, idea_key="note-ffffffffffff")), ("another destination", dict(ADMITTED, destination="yard")),
        ("no job", dict(ADMITTED, job_id="")), ("a short tip", dict(ADMITTED, seed_tip="abc")),
        ("a grant with no id", dict(ADMITTED, authority="grant")), ("an id with no grant", dict(ADMITTED, grant_id="b" * 32)),
        ("no authority", dict(ADMITTED, authority=None)), ("a time in words", dict(ADMITTED, admitted_at="now")),
        ("a state it does not know", dict(ADMITTED, state="paused")), ("an end with no proof", dict(TERMINAL, terminal=None)),
        ("a seal with a job", dict(SEALED, job_id="job-1")), ("a seal with no reason", dict(SEALED, why="")),
        ("a seal of an odd tip", dict(SEALED, seed_tip="abc")), ("a list", [1])):
    ok(raises(ValueError, ir.parse, body(doc(row))), "refused: %s" % what)
for what, raw in (("a torn file", b'{"version": 1, "rec\xff'), ("a list", b"[]"), ("no version", b'{"receipts": {}}'),
                  ("another version", b'{"version": 2, "receipts": {}}'), ("no receipts", b'{"version": 1}'),
                  ("a destination of no rows", b'{"version": 1, "receipts": {"shop": 1}}'),
                  ("a row under an ordinary topic", body(doc(ADMITTED, attempt="ordinary")))):
    ok(raises(ValueError, ir.parse, raw), "refused: %s" % what)
with patch.object(ir.json, "loads", side_effect=RecursionError):
    ok(raises(ValueError, ir.parse, b"{}"), "refused: a file nested past the decoder's depth")

print("  the starter's grant")
ok(raises(ValueError, ir.grant_key, CFG), "no key is no key: only a grant's making makes one")
GRANT = ir.issue_grant(CFG, **FACTS, issued_at=now - 10, expires_at=now + 60)
keyfile = CFG / ir.KEY_FILE
ok(stat.S_IMODE(keyfile.stat().st_mode) == 0o600 and [p.name for p in keyfile.parent.iterdir()] == [keyfile.name], "the key is its owner's alone, and no scratch file stays")


def refusal(grant=GRANT, at=now, cfg=CFG, **other):
    return ir.grant_refusal(cfg, grant, at=at, **dict(FACTS, **other))


ok(refusal() == "" and refusal(json.loads(json.dumps(GRANT))) == "", "a grant lets its own put in, sent as JSON too")
ok(ir.grant_refusal(CFG, ir.issue_grant(CFG, **FACTS, issued_at=now, expires_at=now + 1), at=now, **FACTS) == "", "  and the key stays the same for the next one")
for field, value in (("destination", "yard"), ("attempt", ir.make_topic(KEY)), ("branch", BRANCH + "x"), ("seed_tip", "b" * 40)):
    ok("another %s" % field.replace("_", " ") in refusal(**{field: value}), "refused for another %s" % field)
    ok("not signed" in refusal(dict(GRANT, **{field: value}), **{field: value}), "  and so is one rewritten to name it")
ok("expired" in refusal(at=now + 60) and "not signed" in refusal(dict(GRANT, expires_at=now + 600)), "refused past its time, and with its time moved")
ok("not signed" in refusal(dict(GRANT, mac="0" * 64)), "refused with another signature")
for odd in (None, "x", {}, dict(GRANT, extra=1), dict(GRANT, version=2), dict(GRANT, mac=7), dict(GRANT, grant_id="x"), dict(GRANT, expires_at="soon"),
            {k: v for k, v in GRANT.items() if k != "branch"}):
    ok("malformed" in refusal(odd), "refused as malformed: %s" % str(odd)[:50])
OTHER = BOX / "other-host"
ir.grant_key(OTHER, create=True)
ok("not signed" in refusal(cfg=OTHER), "another host's key does not know it")
(OTHER / ir.KEY_FILE).write_text("nothing\n")
ok("malformed" in refusal(cfg=OTHER), "a key that does not read refuses")
(OTHER / ir.KEY_FILE).unlink()
(OTHER / ir.KEY_FILE).symlink_to(keyfile)
ok("does not read" in refusal(cfg=OTHER) and raises(ValueError, ir.grant_key, OTHER, create=True), "a link is no key")
for bad in ({"attempt": "ordinary"}, {"seed_tip": "abc"}, {"branch": ""}, {"destination": ""}):
    ok(raises(ValueError, ir.issue_grant, CFG, **dict(FACTS, **bad), issued_at=now, expires_at=now + 60), "no grant from %s" % bad)
ok(raises(ValueError, ir.issue_grant, CFG, **FACTS, issued_at=now, expires_at=now), "no grant that ends as it starts")

print("  the admission")
NONE = ir.parse(b"")


def admit(d=NONE, grant=None, attended=None, at=now, **other):
    return ir.admit_put(d, config_dir=CFG, grant=grant, attended=attended, at=at, host="laptop",
                        **{**FACTS, "job_id": "job-1", "entry_id": "entry-1", **other})


ok(admit(attended=True) == ("admit", ADMITTED, ""), "a person's put is admitted, and its receipt says manual")
BY_GRANT = admit(grant=GRANT)[1]
ok(admit(grant=GRANT)[0] == "admit" and BY_GRANT == dict(ADMITTED, authority="grant", grant_id=GRANT["grant_id"]), "the starter's put is admitted by its grant")
ok(ir.parse(body(doc(BY_GRANT))) and NONE == ir.parse(b""), "  its receipt reads, and judging writes nothing")
for said in (None, False, "", 1, "true"):
    ok(admit(attended=said)[0] == "refuse" and "needs the starter's grant" in admit(attended=said)[2], "attended %r is unattended" % (said,))
ok("another seed tip" in admit(grant=GRANT, seed_tip="b" * 40)[2] and "expired" in admit(grant=GRANT, at=now + 60)[2], "a grant for another tip or time admits nothing")
ok("malformed" in admit(grant={}, attended=True)[2], "  nor does a person's word beside one that does not read")
for odd in ({"attempt": "ordinary"}, {"attempt": "bl-idea-v2-0123456789ab-a1b2c3d4"}, {"seed_tip": "abc"}, {"destination": ""}, {"job_id": ""}, {"entry_id": ""}):
    ok(admit(attended=True, **odd)[0] == "refuse", "refused: %s" % odd)
held = doc(ADMITTED)
ok(admit(held, attended=True, job_id="job-2") == ("same", ADMITTED, ""), "the same put sent again is the same admission, by its first job")
ok(admit(doc(BY_GRANT), grant=GRANT, at=now + 999) == ("same", BY_GRANT, ""), "  the starter's too, past its grant's time")
AGAIN = ir.issue_grant(CFG, **FACTS, issued_at=now, expires_at=now + 60)
for what, got in (("another entry", admit(held, attended=True, entry_id="entry-2")), ("a grant after a person", admit(held, grant=GRANT)),
                  ("an unattended copy of a person's put", admit(held)),
                  ("one with an empty grant", admit(held, grant={})), ("one whose grant names none", admit(held, grant={"grant_id": None})),
                  ("a person's with an empty grant", admit(held, grant={}, attended=True)), ("a person after the grant", admit(doc(BY_GRANT), attended=True)),
                  ("a second grant", admit(doc(BY_GRANT), grant=AGAIN)), ("another tip", admit(held, attended=True, seed_tip="b" * 40)),
                  ("another destination", admit(held, attended=True, destination="yard"))):
    ok(got[0] == "refuse" and "admitted already, as job job-1" in got[2], "one attempt, one job: %s is refused" % what)
ok(admit(doc(TERMINAL), attended=True, entry_id="entry-2")[0] == "refuse", "  after its job ended too")
ok(admit(doc(TERMINAL), grant={"grant_id": "b" * 32}) == ("same", TERMINAL, ""), "  and that job's own put, sent again, gets the receipt that says it ended")
sealed = admit(doc(SEALED), attended=True)
ok(sealed[0] == "refuse" and KEY in sealed[2] and "sealed (no seed by its time)" in sealed[2], "a sealed attempt never starts, and the refusal names the idea")
ok(admit(doc(dict(SEALED, destination="yard"), dest="yard"), grant=GRANT)[0] == "refuse", "  whichever destination it was sealed for")
for order in (("shop", "yard"), ("yard", "shop")):
    rows = {"shop": {TOPIC: ADMITTED}, "yard": {TOPIC: dict(SEALED, destination="yard")}}
    both = {"version": 1, "receipts": {d: rows[d] for d in order}}
    ok(admit(both, grant=GRANT)[0] == "refuse" and "sealed" in admit(both, grant=GRANT)[2], "  nor beside a receipt of its own, %s first in the file" % order[0])
ok(admit(held, attended=True, attempt=ir.make_topic(KEY))[0] == "admit", "another attempt at the idea is judged alone")

print("  the queue: the file's strict read, and no ungranted put on a reserved topic")
url = str(BOX / "queue.git")
subprocess.run(["git", "init", "-q", "--bare", url], check=True)
s = q.Fleet(url)
ok(q.idea_doc(s) == NONE, "a store with no file has no receipts")
s.ideas = ("x", body(held))
ok(q.idea_doc(s) == held, "the file reads as its receipts")
for torn in (b"", b'{"version": 1, "rec\xff', b"[]", body(doc(dict(ADMITTED, job_id="")))):
    s.ideas = ("x", torn)
    ok(raises(q.Torn, q.idea_doc, s), "Torn, never none: %s" % torn[:24])


def put(topic, **more):
    branch = "claude/laptop/2026-12-28-" + topic
    return {"op": "put", "key": "shop--" + topic, "entry": dict({
        "id": topic, "branch": branch, "repo": "shop", "state": "queued", "from": "laptop", "put_at": now, "queued_at": now, "priority": "normal"}, **more)}


def resume(topic):
    e = put(topic)["entry"]
    return {"op": "resume", "key": "shop--" + topic, "repo": "shop", "branch": e["branch"], "copy_id": "c", "ceiling": "default", "from": "laptop", "at": now, "fallback": e}


for name, store in (("the fleet's store", q.Fleet(url)), ("this host's own folder", q.Local(OWN.name))):
    for op in (put(TOPIC), put("bl-idea-v2-x"), dict(put(TOPIC), person=True), resume(TOPIC)):
        got = store.do([op], "put", defer=False)
        ok(got[0].startswith("idea-refused:") and store.entries() == {},
           "%s refuses a %s of %s" % (name, op["entry"].get("kind", "put") if "entry" in op else "resume", op["key"]))
    ok(store.do([put("bl-idea-start-s7-a1b2")], "put", defer=False) == ["queued"] and len(store.entries()) == 1, "  and takes an ordinary one")
s = q.Fleet(url)
q.outbox_dir().mkdir(parents=True, exist_ok=True)
(q.outbox_dir() / "1.json").write_text(json.dumps(put(TOPIC)))
q.flush(s)
ok((q.outbox_dir() / "kept" / "1.json").is_file() and not q.outbox_files(), "one an older host left in its outbox is refused at its replay and kept there, never dropped")
repo = BOX / "shop"
subprocess.run(["git", "init", "-q", str(repo)], check=True)
# a queue home of this file's own: the suite's may hold the torn receipts an earlier file left, which answer 4
OWN_CFG = BOX / "own-cfg"
shutil.copytree(os.environ["REGATTA_CONFIG"], OWN_CFG, symlinks=True)
(OWN_CFG / "wharf-runs").mkdir(exist_ok=True)
(OWN_CFG / "wharf-runs" / "queue-repo").write_text(url + "\n")
for more, code in (([], 2), (["--attended", "--claim"], 2), (["--resume", "--seed-tip", TIP], 2)):
    r = subprocess.run([sys.executable, QB, "enqueue", "--repo", str(repo), "--branch", BRANCH, *more], capture_output=True, text=True,
                       env=dict(os.environ, REGATTA_CONFIG=str(OWN_CFG)))
    ok(r.returncode == code and "dispatch-queue:" in r.stderr and not r.stdout,
       "enqueue %s exits %d, so dispatch runs nothing in its place (%d %s)" % (" ".join(more), code, r.returncode, r.stderr.strip()[-160:]))
shutil.rmtree(OWN, ignore_errors=True)
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
