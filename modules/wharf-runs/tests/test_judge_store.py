#!/usr/bin/env python3
"""S38 of docs/issue-loop-2026-11-21.md: lib/judge_store.py, the one leased question and answer on refs/regatta/judge,
against a local bare queue and a fake clock.

Run by test_queue.sh, inside its scratch HOME, config dir and queue home:
    python3 test_judge_store.py DISPATCH_QUEUE T
Every name is synthetic. Deletes stay under T."""
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

QB, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_queue.sh")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/hooks"))
import common
q = common.load_source("dq_judge", QB)
import judge_store as js   # beside siderefs, on the path dispatch-queue set

BARE = T / "judge.git"
NOW = 1_790_000_000
clock = [NOW]
fails = []


def ok(truth, why):
    print(("  ok   " if truth else "  FAIL ") + why)
    if not truth:
        fails.append(why)


def git(*args, input=None):
    e = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    r = subprocess.run(["git", "--git-dir=%s" % BARE] + list(args), input=input, capture_output=True, env=e)
    assert r.returncode == 0, r.stderr
    return r.stdout.decode().strip()


def tip():
    return git("rev-parse", js.REF)


def plant(blob, mode="100644", name=js.FILE, more=""):
    """The ref holds BLOB as another writer would have left it: no check of this store is asked."""
    b = git("hash-object", "-w", "--stdin", input=blob)
    tree = git("mktree", input=("%s blob %s\t%s\n%s" % (mode, b, name, more.replace("BLOB", b))).encode())
    git("update-ref", js.REF, git("commit-tree", tree, "-m", "planted"))
    return tip()


def idle(last=None):
    return plant(js.encode({"v": 1, "state": "idle", "last": last}))


def store(host="a"):
    """A store with a clone of its own, as each host has."""
    s = js.open_store(q, clock=lambda: clock[0])
    s.clone = T / ("judge-clone-%s" % host) / "clone.git"
    q._DOWN.clear()
    return s


def kind(fn, *args, **kw):
    """The kind of the JudgeError FN raises, or the word of the Result it returned."""
    try:
        return getattr(fn(*args, **kw), "word", "a row")
    except js.JudgeError as e:
        assert e.code == 3
        return e.kind


def still(fn, *args, **kw):
    """(kind, whether the ref stayed where it was)."""
    before = tip()
    return kind(fn, *args, **kw), tip() == before


def ask(at=NOW, **kw):
    return dict(js.new_ask(7, 4_000_000_001, "2026-09-21T10:00:00Z", at), **kw)


def offered(at=NOW):
    a, base = ask(at), idle()
    assert js.offer(store(), base, a).ok
    return a


subprocess.run(["git", "init", "-q", "--bare", str(BARE)], check=True)
cfg = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs/queue-repo"
assert str(cfg.resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % cfg
cfg.parent.mkdir(parents=True, exist_ok=True)
had = cfg.read_text() if cfg.exists() else None
cfg.write_text("%s\n" % BARE)
js.random.uniform = lambda a, b: 0.01
HEX = "ab" * 32

try:
    print("one exchange, and what the ref holds of it")
    ok(kind(js.get, store()) == "absent", "a ref that is not there is no idle, nor a torn one: get refuses, nothing is made")
    a, base = ask(), idle()
    r = js.offer(store(), base, a)
    ok(r.ok and r.code == 0 and r.sha == tip() and js.get(store("b")).row == a, "the desk's offer stands, read back on another host")
    t = js.take(store("b"), a)
    ok(t.ok and t.row == dict(a, state="taken", nonce=t.row["nonce"]), "a take adds only the nonce")
    d = js.answer(store("b"), t.row, "fixed", "codex", "c" * 40)
    ok(d.ok and d.row == dict(t.row, state="answer", outcome="fixed", provider="codex", evidence="c" * 40), "the answer adds outcome, provider and evidence")
    e = js.retire(store(), d.sha, a["id"])
    ok(e.ok and js.get(store()).row == {"v": 1, "state": "idle", "last": a["id"]}, "retire leaves idle, naming the id")
    ok(js.retire(store(), e.sha, a["id"]).ok and tip() == e.sha, "  …once more writes nothing")
    ok(still(js.retire, store(), d.sha, a["id"]) == ("ok", True), "  …over the old base too")
    ok(still(js.offer, store(), e.sha, a) == ("invalid", True), "a retired id is never offered again")
    shas = [base, r.sha, t.sha, d.sha, e.sha]
    said = [git("log", "--format=%P|%s|%an", s).split("|") for s in shas[1:]]
    ok(all(x == ["", "judge", "regatta queue"] for x in said), "each write is an orphan commit whose message says nothing")
    fresh = ask()
    ok(js.offer(store(), e.sha, fresh).ok and still(js.offer, store(), e.sha, fresh) == ("lost", True), "an offer tried again over its base meets itself and writes nothing")

    ok(store().commit(fresh) != store().commit(fresh), "two commits of one row never share a sha")
    ok([still(f, store(), b, x) for b in (None, "", "HEAD") for f, x in ((js.offer, ask()), (js.retire, fresh["id"]))] == [("invalid", True)] * 6,
       "a base that is no commit is an error, no lost race")

    print("defects 1 and 2: what is not this exchange, or not in time, moves nothing")
    for late, why in ((js.START_S, "expired"), (js.START_S - 1, "ok"), (-js.SKEW_S, "ok"), (-js.SKEW_S - 1, "clock")):
        a = offered()
        clock[0] = NOW + late
        ok(still(js.take, store(), a) == (why, why != "ok"), "a take %d s after the issue: %s" % (late, why))
        clock[0] = NOW
    for late, why in ((js.POST_S, "expired"), (js.POST_S - 1, "ok"), (-js.SKEW_S - 1, "clock")):
        t = js.take(store(), offered())
        clock[0] = NOW + late
        ok(still(js.answer, store(), t.row, "live", "codex") == (why, why != "ok"), "an answer %d s after it: %s" % (late, why))
        clock[0] = NOW
    base = idle()
    ok(still(js.offer, store(), base, ask(NOW - js.START_S)) == ("expired", True), "an offer no reader could take in time is not made")
    ok(still(js.offer, store(), base, ask(NOW + 31)) == ("clock", True), "  …nor one from ahead of the clock")
    a = offered()
    ok(still(js.take, store(), ask()) == ("lost", True), "a take of another id leaves the ask that stands")
    ok(still(js.take, store(), dict(a, issue=8)) == ("invalid", True), "an ask changed under its id is no lost race")
    no_id = {k: v for k, v in a.items() if k != "id"}
    ok([still(js.take, store(), x) for x in (no_id, dict(a, id="x" * 32), dict(a, target="demo"))] == [("invalid", True)] * 3,
       "an ask with no id, a wrong id or an extra target is refused")
    ok(still(js.answer, store(), dict(a, state="taken", nonce="d" * 32), "no-start") == ("invalid", True), "an unsolicited no-start is refused")
    ok(still(js.offer, store(), tip(), ask()) == ("invalid", True), "nothing is offered over a standing ask")
    t = js.take(store(), a)
    ok(still(js.offer, store(), t.sha, ask()) == ("invalid", True), "  …nor over a take")
    ok(still(js.take, store("b"), a) == ("lost", True), "a take is not resumed, by its own host either")
    for bad, why in ((dict(t.row, nonce="d" * 32), "a mismatched nonce"), (dict(t.row, id="e" * 32), "another id"), (dict(t.row, target="demo"), "an extra target")):
        ok(still(js.answer, store(), bad, "no-start") == ("invalid", True), "an answer with %s is refused" % why)
    for args in (("fixed", "codex"), ("fixed", "codex", "c" * 12), ("fixed", None, "c" * 40), ("gone", "codex", "modules/x.py"), ("gone", "codex", "c" * 40), ("live", "codex", HEX),
                 ("live",), ("live", "other"), ("unanswered",), ("no-start", "codex"), ("a word of the bug", "codex")):
        ok(still(js.answer, store(), t.row, *args) == ("invalid", True), "no such answer: %s" % (args,))
    ok(js.answer(store(), t.row, "gone", "antigravity", HEX).ok, "gone carries the SHA-256 of its path")
    ok(still(js.answer, store(), t.row, "live", "codex") == ("invalid", True), "an answer is never replaced")
    ok(still(js.answer, store(), t.row, "gone", "antigravity", HEX) == ("ok", True), "  …and the same one, posted again, stands")

    print("the desk's side: only its own base, never a take that may still answer")
    a = offered()
    base = tip()
    ok(still(js.retire, store(), base, "e" * 32) == ("invalid", True), "another id is not retired")
    ok(js.retire(store(), base, a["id"]).ok, "an unused ask is withdrawn")
    a = offered()
    base = tip()
    t = js.take(store("b"), a)
    ok(still(js.retire, store(), base, a["id"]) == ("lost", True), "  …not one a reader took meanwhile")
    clock[0] = NOW + js.ACCEPT_S - 1
    ok(still(js.retire, store(), t.sha, a["id"]) == ("waiting", True), "a take is left until the desk would accept no answer")
    clock[0] += 1
    ok(js.retire(store(), t.sha, a["id"]).ok, "  …and retired then")
    ok(still(js.answer, store("b"), t.row, "live", "codex") == ("expired", True), "its reader's late answer is a clean stop")
    ok(js.offer(store(), tip(), ask(clock[0])).ok and still(js.answer, store("b"), t.row, "live", "codex") == ("expired", True), "  …once the next ask stands too")
    clock[0] = NOW
    base, a = idle(), ask()
    ok(js.retire(store(), base, a["id"]).ok and still(js.offer, store(), base, a) == ("lost", True), "an idle base moved on fences a delayed offer")
    ok(kind(js.retire, store(), tip(), None) == "invalid", "retire names an id")

    print("the row, both ways")
    good = js.encode(a)
    row = json.loads(good)
    for blob, why in ((b"", "an empty blob"), (good[:-20], "a torn one"), (good + b" ", "a trailing byte"), (b"\xff" + good, "no ASCII"),
                      (good.replace(b'"v": 1', b'"v": 1, "v": 1'), "a key twice"), (good.replace(b'"v": 1', b'"v": 1.0'), "a float version"),
                      (b"[]\n", "a list")) + tuple(
            (json.dumps(dict(row, **x), sort_keys=True).encode() + b"\n", "%s" % x) for x in (
                {"v": 2}, {"state": "held"}, {"extra": 1}, {"issue": True}, {"issue": 0}, {"github_id": 2 ** 53}, {"at": NOW * 1000}, {"at": "1"},
                {"updated": "2026-02-30T00:00:00Z"}, {"updated": "today"}, {"id": "AB" * 16}, {"id": None}, {"nonce": "d" * 32})):
        ok(kind(js.decode, blob) == "torn", "no row: %s" % why)
    ok(js.decode(good) == row, "  …and the row itself reads")
    for blob, why in ((good[:-20], "a torn row"), (good + b" " * js.ROW_MAX, "an oversized one")):
        plant(blob)
        ok(kind(js.get, store()) == "torn" and still(js.take, store(), a) == ("torn", True), "refused on the ref: %s" % why)
    try:
        js.get(store())
    except js.JudgeError as e:
        ok("over %d bytes" % js.ROW_MAX in str(e), "  …for its size, before it is read")
    for kw, why in (({"mode": "120000"}, "a link"), ({"mode": "100755"}, "an executable"), ({"name": "other.json"}, "another name"),
                    ({"more": "100644 blob BLOB\tnote\n"}, "an extra file")):
        plant(good, **kw)
        ok(kind(js.get, store()) == "torn", "refused on the ref: %s" % why)
    loads = js.json.loads
    try:
        js.json.loads = lambda *a, **k: (_ for _ in ()).throw(RecursionError())
        ok(kind(js.decode, good) == "torn", "a nesting the decoder gives up on is torn")
    finally:
        js.json.loads = loads

    print("two readers, one ask")
    for i in range(3):
        a = offered()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            got = list(pool.map(lambda h: js.take(store(h), a), ("a", "b")))
        won = [g for g in got if g.ok]
        ok(sorted(g.word for g in got) == ["lost", "ok"] and js.get(store()).row == won[0].row, "round %d: one wins, the other is told it lost" % i)
        lost = next(g for g in got if not g.ok)
        ok(still(js.answer, store(), lost.row, "live", "codex") == ("invalid", True), "  …and what it was told answers nothing")
        ok(kind(js.answer, store(), dict(won[0].row, nonce="d" * 32), "live", "codex") == "invalid" and js.answer(store(), won[0].row, "live", "codex").ok, "  …nor does another nonce, only the winner's")

    print("a push that is refused, unanswered, lost or lost in name only")
    t = js.take(store(), offered())
    hook = BARE / "hooks" / "update"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    ok(still(js.answer, store(), t.row, "no-start") == ("refused", True), "a refused no-start reaches the caller as an error")
    hook.unlink()
    s = store()
    s.push = lambda c, b: ("down", "timed out")
    ok(still(js.answer, s, t.row, "no-start") == ("unsure", True), "  …so does one the home never answered")
    tried = []
    s.push = lambda c, b: (tried.append(b), ("lost", "stale info"))[1]
    ok(still(js.answer, s, t.row, "no-start") == ("contended", True) and tried == [t.sha] * js.TRIES, "a lease lost while the row stands is tried %d times, then an error" % js.TRIES)
    s.push = lambda c, b: ("lost", "!\tx:y\t[remote rejected] (unpacker error)")
    ok(still(js.answer, s, t.row, "no-start") == ("refused", True), "a rejection that names no lease is not called contention")
    texts = ["stale info"] * 3 + ["!\tx:y\t[remote rejected] (failed to update ref)"]
    s.push = lambda c, b: ("lost", texts.pop(0))
    ok(still(js.answer, s, t.row, "no-start") == ("contended", True), "  …nor is a lease lost before it called a refusal")
    s, made = store(), []
    make = s.commit
    s.commit = lambda row: make(row) if not made and not made.append(1) else (_ for _ in ()).throw(q.Unreachable("no space"))
    s.push = lambda c, b: ("lost", "stale info")
    ok(still(js.answer, s, t.row, "no-start") == ("unread", True), "a fault here after a push that did not land leaves no doubt")
    s = store()
    land, quiet = s.push, lambda: (_ for _ in ()).throw(q.Unreachable("timed out"))
    s.push = lambda c, b: (land(c, b), ("lost", "stale info"), setattr(s, "look", quiet))[1]
    ok(kind(js.answer, s, t.row, "live", "codex") == "unsure" and js.get(store()).row["outcome"] == "live", "a push that landed before the home went quiet is in doubt, never unread")
    t = js.take(store(), offered())
    s = store()
    land = s.push
    s.push = lambda c, b: (land(c, b), (_ for _ in ()).throw(OSError("no space")))[1]
    ok(kind(js.answer, s, t.row, "live", "codex") == "unsure", "  …so is one whose own follow-up failed here")
    t = js.take(store(), offered())
    s = store()
    land = s.push
    s.push = lambda c, b: (land(c, b), ("lost", "stale info"))[1]
    r = js.answer(s, t.row, "no-start")
    ok(r.ok and r.sha == tip() and r.row["outcome"] == "no-start", "an answer that landed though its push read as lost is this call's own")
    a, base, s = ask(), idle(), store()
    land = s.push
    s.push = lambda c, b: (land(c, b), ("lost", "stale info"))[1]
    r = js.offer(s, base, a)
    ok(r.ok and r.sha == tip() and r.row == a, "  …an offer is known by its commit")
    s, seen = store(), []
    look = s.look
    s.push = lambda c, b: (land(c, b), ("lost", "stale info"))[1]
    s.look = lambda: seen[0] if len(seen) == 1 and not seen.append(1) else (seen.append(look()), seen[-1])[1]
    r = js.take(s, a)
    ok(r.ok and r.sha == tip() and r.row["state"] == "taken" and len(seen) > 2, "  …and a take by its nonce, even past a fetch that still showed the ask")
    a, other = offered(), ask()
    s = store()
    s.push = lambda c, b: (plant(js.encode(other)), ("lost", "stale info"))[1]
    ok(kind(js.take, s, a) == "lost" and js.get(store()).row == other, "a lost take is never laid over the next ask")
    a = offered()
    s = store()
    s.push = lambda c, b: (clock.__setitem__(0, NOW + js.START_S), ("lost", "stale info"))[1]
    ok(still(js.take, s, a) == ("expired", True), "the time is asked again after each fetch")
    clock[0] = NOW

    print("a home that cannot be read")
    s = store("gone")
    moved = BARE.rename(T / "judge-away.git")
    ok(kind(js.get, s) == "unread" and list(q._DOWN) == [(str(BARE), js.REF)], "an unreachable home is unread, under a down mark of the judge ref's own")
    moved.rename(BARE)
    plant(good)
    s = store()
    real = s.git
    s.git = lambda *a, **k: subprocess.CompletedProcess(a, 124, "", "timed out") if a[0] == "rev-parse" else real(*a, **k)
    ok(kind(js.get, s) == "unread", "a ref that was fetched and not read is not called missing")
    s = store()
    s.git = s.gitb = lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("git"))
    ok(kind(js.get, s) == "unread", "no git here is the same error")
    for text, why in ((None, "no key"), ("off\n", "off"), (b"\xff\xfe", "a key that does not read")):
        cfg.unlink(missing_ok=True)
        if text is not None:
            cfg.write_bytes(text if isinstance(text, bytes) else text.encode())
        ok(kind(js.open_store, q) == "config", "%s opens no store" % why)

    print("S43: bootstrap, reset, CLI verbs, caller guards and Fleet.heal")
    cfg.write_text("%s\n" % BARE)
    git("update-ref", "-d", js.REF)
    r = js.bootstrap(store())
    ok(r.ok and r.row == {"v": 1, "state": "idle", "last": None} and js.get(store()).row == r.row, "bootstrap creates idle under empty lease")
    ok(js.bootstrap(store()).word == "lost", "bootstrap stops when refs/regatta/judge already exists")
    plant(b"{torn")
    ok(kind(js.get, store()) == "torn", "torn ref stops get")
    rr = js.reset(store(), "a" * 32)
    ok(rr.ok and js.get(store()).row == {"v": 1, "state": "idle", "last": "a" * 32}, "reset replaces a torn ref by exact lease")
    s_bad = store()
    s_bad.push = lambda c, b: ("lost", "stale info")
    ok(kind(js.reset, s_bad, "b" * 32) == "contended", "reset reports contention when ref moves")

    # Fleet.heal drops a dangling refs/regatta/judge so queue fetches recover
    hstore = q.Fleet(str(BARE), q.REF)
    hstore.clone = T / "judge-clone-heal" / "clone.git"
    hstore.fetch()
    (hstore.clone / "refs/regatta").mkdir(parents=True, exist_ok=True)
    (hstore.clone / js.REF).write_text("f" * 40 + "\n")
    dropped = hstore.heal()
    ok(any(ref == js.REF for ref, _sha in dropped), "Fleet.heal drops a dangling refs/regatta/judge")
    ev_log = q.logdir() / "queue.jsonl"
    ok(ev_log.is_file() and '"store": "judge"' in ev_log.read_text(), "  …logged with store=judge")

    # CLI verbs through real dispatch-queue subprocess
    me = common.host_name()
    ops_host_cfg = Path(os.environ["REGATTA_CONFIG"]) / "lighthouse/ops-host"
    ops_host_cfg.parent.mkdir(parents=True, exist_ok=True)
    ops_host_cfg.write_text("%s\n" % me)
    base_env = {k: v for k, v in os.environ.items() if k not in (
        *js.SESSION_ENV, *js.UNATTENDED_ENV, "LIGHTHOUSE_DESK", js.READER_ENV,
        "AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_WIP_UNATTENDED", "CLAUDE_CODE_SESSION_ATTENDED",
        *getattr(common, "AGENT_MARKS", ()),
        *(k for _, k in getattr(common, "SESSION_CALLER_IDS", ())))}
    base_env["DISPATCH_HOST"] = "spoof-other"

    def dq_run(args, payload=None, extra_env=None):
        env = dict(base_env, **(extra_env or {}))
        cp = subprocess.run([sys.executable, QB, "judge", *args],
                            input=json.dumps(payload) if payload is not None else "",
                            capture_output=True, text=True, env=env)
        data = {}
        for ln in reversed((cp.stdout or "").splitlines()):
            if ln.strip().startswith("{"):
                data = json.loads(ln)
                break
        return cp.returncode, data, cp.stderr

    git("update-ref", "-d", js.REF)
    # Caller refusals: --host, wrong markers, wrong host, agent sessions
    ok(dq_run(["--host", me, "get"])[0] == 2, "CLI: --host override refused on get")
    ok(dq_run(["bootstrap"])[0] == 2, "CLI: bootstrap refused without LIGHTHOUSE_DESK=1")
    ok(dq_run(["bootstrap"], extra_env={"LIGHTHOUSE_DESK": "1", js.READER_ENV: "1"})[0] == 2, "CLI: bootstrap refused with both markers")
    ok(dq_run(["bootstrap"], extra_env={"LIGHTHOUSE_DESK": "1", "CLAUDE_CODE_SESSION_ID": "s1"})[0] == 2, "CLI: desk write refused in session")
    ok(dq_run(["take"], {"ask": ask()}, extra_env={"LIGHTHOUSE_DESK": "1"})[0] == 2, "CLI: take refused for desk marker")
    ok(dq_run(["take"], {"ask": ask()}, extra_env={js.READER_ENV: "1", "CODEX_SESSION_ID": "c1"})[0] == 2, "CLI: reader write refused in session")
    for k, v in (("AGY_CLI", "1"), ("GEMINI_CLI_HOME", str(T / "gem")), ("CLAUDE_CODE_SESSION_ATTENDED", "1")):
        ok(dq_run(["bootstrap"], extra_env={"LIGHTHOUSE_DESK": "1", k: v})[0] == 2, "CLI: desk bootstrap refused under %s" % k)
        ok(dq_run(["take"], {"ask": ask()}, extra_env={js.READER_ENV: "1", k: v})[0] == 2, "CLI: reader take refused under %s" % k)
    ok(dq_run(["reset"], {"last": None}, extra_env={"CLAUDE_UNATTENDED": "1"})[0] == 2, "CLI: reset refused unattended")
    for k, v in (("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "1"), ("CODEX_CI", "1"), ("WEEKLY_RUN", "1"),
                 ("SKIPPER_SCOPE", "s1"), ("DISPATCH_WIP_UNATTENDED", "1"), ("CLAUDE_CODE_SESSION_ATTENDED", "0")):
        ok(dq_run(["reset"], {"last": None}, extra_env={k: v})[0] == 2, "CLI: reset refused under %s=%s" % (k, v))
    ok(dq_run(["reset"], {"last": None}, extra_env={"LIGHTHOUSE_DESK": "1"})[0] == 2, "CLI: reset refused in desk job")
    # Non-UTF-8 stdin on a JSON-reading verb must exit 3 with kind=invalid JSON (never exit 5)
    bad_utf = subprocess.run([sys.executable, QB, "judge", "reset"], input=b"\xff\xfe",
                             capture_output=True, env=dict(base_env, LC_ALL="en_US.UTF-8"))
    bad_json = json.loads(bad_utf.stdout.decode("utf-8").strip().splitlines()[-1]) if bad_utf.stdout.strip() else {}
    ok(bad_utf.returncode == 3 and bad_json.get("kind") == "invalid", "CLI: non-UTF-8 stdin exits 3 with kind=invalid JSON")
    ops_host_cfg.write_text("other-desk\n")
    ok(dq_run(["bootstrap"], extra_env={"LIGHTHOUSE_DESK": "1"})[0] == 2, "CLI: desk write refused off desk host (DISPATCH_HOST cannot spoof)")
    ok(dq_run(["reset"], {"last": None})[0] == 2, "CLI: reset refused off desk host")
    ops_host_cfg.write_text("%s\n" % me)

    # Full CLI exchange lifecycle
    rc, d, _ = dq_run(["bootstrap"], extra_env={"LIGHTHOUSE_DESK": "1"})
    ok(rc == 0 and d["word"] == "ok" and d["row"] == {"v": 1, "state": "idle", "last": None}, "CLI: desk bootstrap creates idle")
    base_sha = d["sha"]
    rc, d, _ = dq_run(["get"])
    ok(rc == 0 and d["word"] == "ok" and d["sha"] == base_sha, "CLI: get reads idle")
    live_ask = js.new_ask(11, 4_000_000_011, "2026-09-21T10:00:00Z", int(q.now()))
    rc, d, _ = dq_run(["offer"], {"base": base_sha, "ask": live_ask}, extra_env={"LIGHTHOUSE_DESK": "1"})
    ok(rc == 0 and d["word"] == "ok" and d["row"] == live_ask, "CLI: desk offer publishes ask")
    rc, d, _ = dq_run(["take"], {"ask": live_ask, "offset": 0}, extra_env={js.READER_ENV: "1"})
    ok(rc == 0 and d["word"] == "ok" and d["row"]["state"] == "taken", "CLI: reader take leases ask")
    taken_row = d["row"]
    rc, d, _ = dq_run(["answer"], {"taken": taken_row, "outcome": "live", "provider": "codex", "offset": 0}, extra_env={js.READER_ENV: "1"})
    ok(rc == 0 and d["word"] == "ok" and d["row"]["outcome"] == "live", "CLI: reader answer posts verdict")
    ans_sha = d["sha"]
    rc, d, _ = dq_run(["retire"], {"base": ans_sha, "ask_id": live_ask["id"]}, extra_env={"LIGHTHOUSE_DESK": "1"})
    ok(rc == 0 and d["word"] == "ok" and d["row"] == {"v": 1, "state": "idle", "last": live_ask["id"]}, "CLI: desk retire returns to idle")
    plant(b"{torn")
    rc, d, _ = dq_run(["reset"], {"last": "c" * 32}, extra_env={"CLAUDECODE": "1"})
    ok(rc == 0 and d["word"] == "ok" and d["row"] == {"v": 1, "state": "idle", "last": "c" * 32}, "CLI: attended reset replaces torn ref (interactive session allowed)")
    # A reset needs the desk off and the id the ledger is paired with; the ref stays where either is missing
    before = js.get(store()).sha
    arm_cfg = ops_host_cfg.parent / "ops-arm.json"
    for text in ('{"armed": true}', '{"armed": "no"}', "{torn"):
        arm_cfg.write_text(text)
        ok(dq_run(["reset"], {"last": "d" * 32})[0] == 2 and js.get(store()).sha == before, "CLI: reset refused with the switch reading %s" % text)
    from types import SimpleNamespace
    gone_cfg = T / "gone-cfg"
    gone_cfg.mkdir()
    (gone_cfg / "lighthouse").symlink_to(T / "no-such-folder")
    ok("link whose target moved" in str(js._switch_refusal(SimpleNamespace(CONFIG=gone_cfg))), "a reset is refused where the switch's folder is a link whose target moved")
    arm_cfg.write_text('{"armed": false}')
    for bad in (None, {}, {"last": None}, {"last": "D" * 32}):
        rc, d, _ = dq_run(["reset"], bad)
        ok(rc == 3 and d.get("kind") == "invalid" and js.get(store()).sha == before, "CLI: reset refused without an id (%s)" % (bad,))
    ok(dq_run(["reset"], {"last": "d" * 32})[0] == 0 and js.get(store()).row["last"] == "d" * 32, "CLI: reset allowed while the switch says off")
    arm_cfg.unlink()
    git("update-ref", "-d", js.REF)
    rc, d, _ = dq_run(["bootstrap"], {"last": "e" * 32}, extra_env={"LIGHTHOUSE_DESK": "1"})
    ok(rc == 0 and d["row"] == {"v": 1, "state": "idle", "last": "e" * 32}, "CLI: bootstrap names the desk's own id")
    ops_host_cfg.unlink(missing_ok=True)
finally:
    cfg.unlink(missing_ok=True)
    if had is not None:
        cfg.write_text(had)
    for d in [BARE] + list(T.glob("judge-clone-*")):
        assert str(d.resolve()).startswith(str(T.resolve()) + os.sep), "outside T: %s" % d
        shutil.rmtree(d, ignore_errors=True)
    q._DOWN.clear()

print("all ok" if not fails else "%d FAILED" % len(fails))
sys.exit(1 if fails else 0)
