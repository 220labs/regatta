"""ask-resume-road S3's landing review (2026-11-26): the outbox lock and merge, superseded answers, `--needs` on
retry, the landed guard, a dropped row kept where its doc is, the torn registry with the doc here, the guarded
recompute, the owner's re-answer over an owner relay on origin, and the no-pick rules past a timed-out fetch.
Run by test_ask.sh as `python3 ask_s3_review.py <helm bin> <scratch dir>`; prints one `ok`/`FAIL` line a case."""
import json
import os
import subprocess
import sys
import time
import types
from importlib.machinery import SourceFileLoader
from pathlib import Path

B, T = sys.argv[1], Path(sys.argv[2])
sys.path.insert(0, B)
sys.argv = ["ask"]
m = SourceFileLoader("ask_s3_review", B + "/ask").load_module()
CACHE = T / "s3rev-cache"
CACHE.mkdir(parents=True, exist_ok=True)
m.cache_dir = lambda: CACHE
ORIGIN = T / "s3rev-origin"
ORIGIN.mkdir(exist_ok=True)
REAL = {k: getattr(m, k) for k in ("_retry_outbox_row", "branch_landed", "item_on_main", "add_pending",
                                   "resume_banner", "dispatch_cmd", "outbox_row_stored", "run_cmd",
                                   "origin_item_answered")}
fails = 0


def check(got, want, label):
    global fails
    if got == want:
        print("  ok     %s" % label)
    else:
        fails += 1
        print("  FAIL   %s: expected %r got %r" % (label, want, got))


def reset(rows):
    for k, v in REAL.items():
        setattr(m, k, v)
    m.dispatch_cmd = lambda: ["dispatch-stub"]
    m.outbox_row_stored = lambda r, out="", deadline=None: False
    m.branch_landed = lambda top, branch, confirm=False: ("open", "")
    m.write_resume_outbox(rows)


def row(item, line, t=None, **kw):
    now = int(time.time())
    return dict({"t": t or now, "branch": "claude/x/2026-11-26-s3rev", "repo": str(T / "s3rev-repo"),
                 "rel": "docs/a.md", "item": item, "line": line, "from": "skipper", "origin": str(ORIGIN),
                 "session": "", "guarded": False, "unattended": False, "tries": 1, "last": 0}, **kw)


def items():
    return sorted((r["item"], r["line"]) for r in m.read_resume_outbox())


# 1. a row another `ask answer` writes during the pass survives the pass's write
reset([row("D1", "L1")])


def retry_appends(r, cmd, limit, origin):
    a = types.SimpleNamespace(branch=r["branch"], item="D9", frm="skipper")
    m.record_resume_outbox(a, r["repo"], "docs/a.md", "L9")
    return 4, "the store is down"


m._retry_outbox_row = retry_appends
m.poll_resume(time.time() + 60)
check(items(), [("D1", "L1"), ("D9", "L9")], "a row written during a poll pass is kept beside the retried one (the outbox lock)")
check([r["tries"] for r in m.read_resume_outbox() if r["item"] == "D1"], [2], "…and the retried row's tries counted once")

# 2. superseded answers: a resume handed on drops older rows of its item, never a newer one
reset([row("D1", "old A", t=1000), row("D1", "new B", t=int(time.time())), row("D2", "C")])
m.drop_superseded_outbox("claude/x/2026-11-26-s3rev", str(T / "s3rev-repo"), "docs/a.md", "D1", (1, time.time() + 10))
check(items(), [("D2", "C")], "an answer handed on by ask answer drops the outbox's older rows of its item")
reset([row("D1", "old A", t=int(time.time()) - 3600, last=0), row("D1", "new B", t=int(time.time()), last=1)])
calls = []
m._retry_outbox_row = lambda r, cmd, limit, origin: (calls.append(r["line"]) or (0, "queued"))
m.poll_resume(time.time() + 60)
check(calls, ["old A", "new B"], "the poll handing on an older row still retries the newer row of the item")
reset([row("D1", "new B", t=int(time.time()), last=0), row("D1", "old A", t=int(time.time()) - 3600, last=1)])
calls = []
m._retry_outbox_row = lambda r, cmd, limit, origin: (calls.append(r["line"]) or (0, "queued"))
m.poll_resume(time.time() + 60)
check((calls, items()), (["new B"], []), "…and once the newer row is handed on, the older one is dropped untried")
now = int(time.time())
reset([row("D1", "A", t=now, last=0), row("D1", "B", t=now, last=1)])
calls = []
m._retry_outbox_row = lambda r, cmd, limit, origin: (calls.append(r["line"]) or (0, "queued"))
m.poll_resume(time.time() + 60)
check(calls, ["A", "B"], "two answers to one item stamped in the same second are both retried (a tie supersedes neither)")

# 3. the reply's --needs rides the row and the retry
seen = []
reset([row("D1", "L1", needs="macos")])
m.run_cmd = lambda argv, timeout, env=None, cwd=None: (seen.append(argv) or (0, "queued", ""))
m.poll_resume(time.time() + 60)
check(bool(seen) and seen[0][-2:] == ["--needs", "macos"], True, "an outbox row's --needs is passed on its retry")
a = types.SimpleNamespace(branch="claude/x/2026-11-26-s3rev", item="D3", frm="skipper")
reset([])
m.record_resume_outbox(a, str(T / "s3rev-repo"), "docs/a.md", "L3", needs="macos", local_top=str(T))
check([(r.get("needs"), r.get("local_top")) for r in m.read_resume_outbox()], [("macos", str(T))],
      "record_resume_outbox keeps the reply's --needs and the doc's checkout")

# 4. the landed guard: a branch landed with its item on main is dropped, never retried
reset([row("D1", "L1")])
calls = []
m._retry_outbox_row = lambda r, cmd, limit, origin: (calls.append(1) or (0, "queued"))
m.branch_landed = lambda top, branch, confirm=False: ("landed", "merged as #1")
m.item_on_main = lambda top, rel, item, title=None: True
m.poll_resume(time.time() + 60)
check((calls, items()), ([], []), "a row whose branch landed with its item on main is dropped untried")

# 5. a row dropped on a 7 (or expiry) keeps its answer as a pending row where the doc is
pend, banners = [], []
reset([row("D1", "L1", local_top=str(T)), row("D2", "L2", t=1000, local_top=str(T))])
m._retry_outbox_row = lambda r, cmd, limit, origin: (7, "refused for good: a pin elsewhere")
m.add_pending = lambda top, rel, item, line, frm, t=None, event=None, unattended=False, k=None: pend.append((item, t))
m.resume_banner = lambda repo, branch, item, why, guarded=False, stored=False, local_kept=False: banners.append((item, local_kept))
m.poll_resume(time.time() + 60)
check(sorted(i for i, _ in pend), ["D1", "D2"], "a 7 and an expiry with the doc here write the answer as a pending row there")
check(dict(pend)["D2"], 1000, "…with the row's own t, so it never reads newer")
check(sorted(banners), [("D1", True), ("D2", True)], "…and the banner says the answer is kept where the doc is")

# 6. a torn registry is guarded with the doc here, open with it elsewhere
torn = T / "s3rev-torn.json"
torn.write_text("{")
prior_repos = os.environ.get("CLAUDE_REPOS_JSON")
os.environ["CLAUDE_REPOS_JSON"] = str(torn)
for k in ("_common",):
    pass
check(m.resume_guarded("s3rev-repo", str(T / "far/doc.md"), top=str(T)), True,
      "resume_guarded: a torn registry with the doc here takes the guarded leg")
if prior_repos is None:
    os.environ.pop("CLAUDE_REPOS_JSON")
else:
    os.environ["CLAUDE_REPOS_JSON"] = prior_repos

# 7. resume's second guarded read with no doc here fails closed, never add_pending(None)
reset([])
m.repo_dir = lambda repo, doc: str(T)
m.resume_guarded = lambda repo, doc, top=None: True
ns = types.SimpleNamespace(dry_run=False, repo="s3rev-repo", doc=str(T / "far/doc.md"), branch="claude/x/2026-11-26-s3rev",
                           item="D1", to="run-gone", frm="skipper", source="skipper", needs=None, plan=None, task=None)
try:
    m.resume(ns, "L1", "nothing listens", local_top=None, guarded=False, until=time.time() + 30)
    got = "returned"
except SystemExit as e:
    got = "answer where the doc is" in str(e)
check(got, True, "a guarded second read with no doc here fails closed with cmd_answer's words")

# 8. the owner's re-answer over the intake's owner relay on origin puts the resume
m.fetch_origin_branch = lambda top, branch, until=None: True
m.run_cmd = lambda argv, timeout, env=None, cwd=None: (0, "doc text", "")
m.memo = lambda: types.SimpleNamespace(parse=lambda text: (None, [{"id": "D1", "answer": "Relayed from coding (owner-x, chat, 2026-11-25): A"}], None))
m.item_open = lambda *a, **k: False
real_os = m.asklib.owner_source
m.asklib.owner_source = lambda s: str(s).startswith("owner-x")
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line="Relayed from coding (owner-x, chat, 2026-11-26): A")[0],
      False, "an owner's re-answer a day later over the intake's owner relay is not 'answered already'")
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=None)[0], True,
      "…while a skipper's answer over it still reads answered on origin")
m.memo = lambda: types.SimpleNamespace(parse=lambda text: (None, [{"id": "D1", "answer": "Relayed from coding (skipper-y, x, 2026-11-25): A"}], None))
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line="Relayed from coding (owner-x, chat, 2026-11-26): B")[0],
      True, "…and an owner's answer over a skipper's relay on origin still reads answered")

# 9. a timed-out fetch still judges the local ref: Reversible: no and --pick rules hold
m.repo_dir = lambda repo, doc: str(T)


def timed_out(top, branch, until=None):
    m._GIT_TIMED_OUT.add(str(Path(top).resolve()))
    return False


m.fetch_origin_branch = timed_out
m.doc_rel = lambda *a, **k: "docs/a.md"
m.git = lambda top, *args, check=True: "refs/heads/b"
m.subprocess = types.SimpleNamespace(run=lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="doc text", stderr=""),
                                     PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL, Popen=subprocess.Popen,
                                     TimeoutExpired=subprocess.TimeoutExpired, CompletedProcess=subprocess.CompletedProcess)
m.memo = lambda: types.SimpleNamespace(parse=lambda text: (None, [{"id": "D1", "answer": ""}], None))
m.relay_item_refusal = lambda a, bit: "ask: D1 is Reversible: no"
nsr = types.SimpleNamespace(source="skipper", repo="s3rev-repo", doc="docs/a.md", branch="b", item="D1", dry_run=False)
check(m.branch_nopick_refusal(nsr, until=time.time() + 30), "ask: D1 is Reversible: no",
      "a timed-out origin fetch still judges the local ref: a Reversible: no item is refused")
m.asklib.owner_source = real_os

# round 2 of the landing review, on a fresh load (the cases above patch the module freely)
m = SourceFileLoader("ask_s3_review_r2", B + "/ask").load_module()  # noqa: E402
m.cache_dir = lambda: CACHE
REAL = {k: getattr(m, k) for k in REAL}
REAL_UNATT = m.unattended_caller
m.asklib.owner_source = lambda src: str(src).startswith("owner-x")
OWNER = "Relayed from coding (owner-x, chat, 2026-11-26): A"
SKIP = "Relayed from coding (skipper-y, x, 2026-11-26): B"

# 10. a skipper's answer handed on drops no owner's word below it, and no row written while its dispatch ran
now = int(time.time())
reset([row("D1", OWNER, t=now - 600), row("D1", SKIP, t=now - 900), row("D1", SKIP + "2", t=now + 5)])
m.drop_superseded_outbox("claude/x/2026-11-26-s3rev", str(T / "s3rev-repo"), "docs/a.md", "D1", (0, now))
check(items(), sorted([("D1", OWNER), ("D1", SKIP + "2")]),
      "a skipper's answer handed on keeps the owner's older word and a row written while its dispatch ran")
reset([row("D1", SKIP, t=now - 60, last=1), row("D1", OWNER, t=now - 600, last=5)])
calls = []
m._retry_outbox_row = lambda r, cmd, limit, origin: (calls.append(r["line"]) or (0, "queued"))
m.poll_resume(time.time() + 60)
check(calls, [SKIP, OWNER], "the poll handing on a skipper's answer still retries the owner's older word, which apply ranks first")

# 11. a row an `ask answer` dropped while the pass ran is not retried
reset([row("D9", "other", last=0), row("D1", "old A", last=1)])
calls = []


def drop_d1(r, cmd, limit, origin):
    calls.append(r["item"])
    m.write_resume_outbox([x for x in m.read_resume_outbox() if x["item"] != "D1"])
    return 4, "the store is down"


m._retry_outbox_row = drop_d1
m.poll_resume(time.time() + 60)
check(calls, ["D9"], "a row dropped as superseded while the pass ran is never retried")

# 12. the retry carries the row's own t
seen = []
reset([row("D1", "L1", t=now - 3600)])
m.run_cmd = lambda argv, timeout, env=None, cwd=None: (seen.append(argv) or (0, "queued", ""))
m.poll_resume(time.time() + 60)
ans = json.loads(seen[0][seen[0].index("--answer") + 1]) if seen and "--answer" in seen[0] else [{}]
check(ans[0].get("t"), now - 3600, "a retried row's --answer carries its own t, so the store never reads it newer")

# 13. the landed guard: guarded rows too, the item matched by its title
titles = []
reset([row("D1", "L1", guarded=True, local_top=str(T))])
calls = []
m._retry_outbox_row = lambda r, cmd, limit, origin: (calls.append(1) or (0, "queued"))
m.branch_landed = lambda top, branch, confirm=False: ("landed", "merged as #1")
m.branch_item_title = lambda top, rel, item, branch, doc=None: (titles.append(item) or "pick a queue")
m.item_on_main = lambda top, rel, item, title=None: title == "pick a queue"
m.poll_resume(time.time() + 60)
check((calls, items(), titles), ([], [], ["D1"]), "a guarded row of a landed branch is dropped too, its item matched by title")
reset([row("D1", "L1")])
calls = []
m._retry_outbox_row = lambda r, cmd, limit, origin: (calls.append(1) or (0, "queued"))
m.branch_landed = lambda top, branch, confirm=False: ("landed", "merged as #1")
m.branch_item_title = lambda top, rel, item, branch, doc=None: "pick a queue"
m.item_on_main = lambda top, rel, item, title=None: title == "pick a db"
m.poll_resume(time.time() + 60)
check(calls, [1], "…while a reused D-number whose title main lacks is retried")

# 14. the ship's ask closes when the answer is handed on, never at keep time
events = []
real_append = m.helmlib.append_event
m.helmlib.append_event = lambda plan, ev: events.append((plan, ev.get("answered")))
reset([row("D1", "L1", answered={"plan": "ship-1", "event": {"task": "t", "answered": "docs/a.md#D1", "from": "s"}})])
m._retry_outbox_row = lambda r, cmd, limit, origin: (4, "the store is down")
m.poll_resume(time.time() + 60)
check(events, [], "an outbox row's retry that exits 4 appends no answered event")
m._retry_outbox_row = lambda r, cmd, limit, origin: (0, "queued")
m.poll_resume(time.time() + 60)
check(events, [("ship-1", "docs/a.md#D1")], "…and the retry that hands it on closes the ship's ask")
m.helmlib.append_event = real_append


# 15. resume(): the owner's intake floor, and a timed-out fetch's landed read keeping the answer in the outbox
def resume_env(**kw):
    reset([])
    m._ORIGIN_FETCHED.clear()
    m._GIT_TIMED_OUT.clear()
    m.repo_dir = lambda repo, doc: str(T)
    m.resume_guarded = lambda repo, doc, top=None: False
    m.fetch_origin_branch = lambda top, branch, until=None: True
    m.doc_rel = lambda *a, **k: "docs/a.md"
    m.branch_landed = lambda top, branch, confirm=False: ("open", "")
    m.origin_item_answered = lambda *a, **k: (False, None)
    m.claude_question = lambda *a, **k: None
    m.log_answer = lambda *a, **k: None
    m.plan_answered = lambda *a, **k: events.append("closed")
    for k, v in kw.items():
        setattr(m, k, v)
    return types.SimpleNamespace(dry_run=False, repo="s3rev-repo", doc=str(T / "far/doc.md"), branch="claude/x/2026-11-26-s3rev",
                                 item="D1", to="run-gone", frm="skipper", source="owner-x, chat", needs=None, plan=None,
                                 task=None, mode=None)


intake = []
ns = resume_env(resume_owner_intake=lambda *a, **k: intake.append(1) or False, unattended_caller=lambda: False)
rc = m.resume(ns, OWNER, "nothing listens", until=time.time() + 5)
check((rc, intake), (1, []), "an owner's answer with under 20 s left is refused before any intake commit")
confirms, puts, events = [], [], []


def landed_local(top, branch, confirm=False):
    confirms.append(confirm)
    return "landed", "merged as #1"


def timed_out_fetch(top, branch, until=None):
    m._GIT_TIMED_OUT.add(str(Path(top).resolve()))
    return False


m.unattended_caller = REAL_UNATT
ns = resume_env(fetch_origin_branch=timed_out_fetch, branch_landed=landed_local, item_on_main=lambda *a, **k: True,
                branch_item_title=lambda *a, **k: None, run_cmd=lambda *a, **k: (puts.append(1) or (0, "", "")))
ns.source = "skipper"
rc = m.resume(ns, SKIP, "nothing listens", until=time.time() + 60)
check((rc, confirms, puts, [i for i, _ in items()], events), (0, [False], [], ["D1"], []),
      "a timed-out fetch reading landed by local proof keeps the answer in the outbox: no put, no ask closed")
ns = resume_env(run_cmd=lambda *a, **k: (4, "", "the store is down"), resume_owner_intake=lambda *a, **k: False)
ns.source = "skipper"
events = []
rc = m.resume(ns, SKIP, "nothing listens", until=time.time() + 60)
check((rc, events, [r.get("answered") is None for r in m.read_resume_outbox()]), (0, [], [True]),
      "an outbox keep closes no ask (the event, where one is due, rides the row)")

KEEL = m.memo()

# 16. an owner's re-answer over an intake relayed by a name holding a parenthesis
m.origin_item_answered = REAL["origin_item_answered"]
m.fetch_origin_branch = lambda top, branch, until=None: True
m.run_cmd = lambda argv, timeout, env=None, cwd=None: (0, "doc text", "")
m.memo = lambda: types.SimpleNamespace(parse=lambda text: (None, [{"id": "D1", "answer": "Relayed from skipper (buildbox) (owner-x, chat, 2026-11-25): A"}], None))
m.item_open = lambda *a, **k: False
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=OWNER)[0], False,
      "an owner's re-answer over an intake relayed by `skipper (buildbox)` is not 'answered already'")

# 17. direct owner answer on origin (e.g. keel sheep pull --write or keel serve) vs non-owner take, and fetch=False dry run
fetched = []
m.fetch_origin_branch = lambda top, branch, until=None: (fetched.append(branch) or True)
OTHERS = set()   # the items whose answer no owner's commit wrote, as keel's unowned_answers names them
def plain(ans):   # origin's item holds a plain letter; a pick is the answer's last letter (keel's pick_of, in short)
    return types.SimpleNamespace(parse=lambda text: (None, [{"id": "D1", "answer": ans, "options": [("A", "a"), ("B", "b")]}], None),
                                 taken_answer=lambda a: False, unowned_answers=lambda top, rel, ref=None: OTHERS,
                                 pick_of=lambda a, o, s=None, p=None: ("letter", a.strip()[-1]),
                                 item_pick_of=lambda it: ("letter", it["answer"].strip()[-1]))
m.memo = lambda: plain("A")
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=OWNER, fetch=False), (False, None),
      "dry run (fetch=False) lets an attended owner resume over the same pick committed on origin, without fetching")
check(fetched, [], "…without calling fetch_origin_branch")
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=None, fetch=False), (True, "A"),
      "…while a skipper still sees it answered on origin in dry run too")
real_entries = m.branch_entries
for entries, want, what in (
        (([{"state": "parked", "park": {"wake": "answer"}}], None), False, "parked for an answer: the same pick resumes"),
        (([{"state": "relayed"}], None), False, "relayed: the same pick resumes"),
        (([], None), False, "no entry: the same pick resumes"),
        (([{"state": "running"}], None), True, "running (the Save woke it): answered already, no second run"),
        (([{"state": "queued"}], None), True, "queued: answered already"),
        (([{"state": "parked", "park": {"wake": "", "code": "built"}}], None), True, "parked as built: answered already"),
        ((None, "does not read"), True, "a queue that does not read: answered already")):
    m.branch_entries = lambda top, branch, until=None, e=entries: e
    check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=OWNER)[0], want, "…" + what)
m.branch_entries = lambda top, branch, until=None: ([], None)
for OTHERS, what in (({"D1"}, "a builder's commit wrote"), (None, "whose writer cannot be told")):
    got = m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=OWNER)
    check((got[0], "answer it on the page or on GitHub" in (got[1] or "")), (True, True),
          "…the same pick over a box %s queues nothing and says so" % what)
OTHERS = set()
m.branch_entries = real_entries
m.memo = lambda: plain("B")
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=OWNER), (True, "B"),
      "…an owner's different letter over origin's plain B stays answered already (its row would be dropped at fire)")
# keel's own pick reading: `= recommended`, as the page's Take button writes it, is the letter or set it names
def real_pick(**it):
    return types.SimpleNamespace(parse=lambda text: (None, [dict({"id": "D1", "options": [("A", "a"), ("B", "b")]}, **it)], None),
                                 unowned_answers=lambda top, rel, ref=None: set(),
                                 **{k: getattr(KEEL, k) for k in ("taken_answer", "pick_of", "item_pick_of", "pick_letter",
                                                                  "rec_set", "set_text")})
m.branch_entries = lambda top, branch, until=None: ([], None)
for it, want, what in (
        ({"answer": "= recommended", "recommended": "A — why"}, False, "`= recommended` naming A is the owner's A: it resumes"),
        ({"answer": "= recommended", "recommended": "B — why"}, True, "…naming B, it is a different pick"),
        ({"answer": "= recommended", "recommended": "whatever the owner likes"}, True, "…naming no letter, it is no same pick"),
        ({"answer": "= recommended", "recommended": "A", "pick_mode": "any"}, False, "…and on a `Pick: any` item its set")):
    m.memo = lambda it=it: real_pick(**it)
    check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=OWNER)[0], want, "…" + what)
m.branch_entries = real_entries
m.asklib.owner_source = lambda src: str(src).startswith("owner-x")   # keel's taken_answer loads asklib again, over the stub
# an owner's relay whose head is wrapped is still the owner's: the take test reads the same joined text the relay test does
m.memo = lambda: types.SimpleNamespace(parse=lambda text: (None, [{"id": "D1", "answer": "Relayed from coding (owner-x, chat,\n2026-11-25): B"}], None),
                                       taken_answer=lambda a: "\n" in a)
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=OWNER)[0], False,
      "…an owner's re-answer over the owner's own wrapped relay is not 'answered already'")
# the queue read of the same pick stays inside the caller's deadline
SLOW = T / "slow-queue"
SLOW.write_text("#!/bin/sh\nexec sleep 30\n")
SLOW.chmod(0o755)
old_q = os.environ.get("ASK_DISPATCH_QUEUE")
os.environ["ASK_DISPATCH_QUEUE"] = str(SLOW)
t0 = time.time()
got = m.branch_entries(str(T), "b", until=time.time() + 2)[0]
check((got, time.time() - t0 < 20), (None, True), "…a queue slower than the deadline reads as unread within it")
m.memo, t0 = (lambda: plain("A")), time.time()
got = m.origin_item_answered(str(T), "b", "docs/a.md", "D1", until=time.time() + 2, owner_line=OWNER)[0]
check((got, time.time() - t0 < 20), (True, True), "…and origin_item_answered hands its own deadline down to that read")
if old_q is None:
    os.environ.pop("ASK_DISPATCH_QUEUE")
else:
    os.environ["ASK_DISPATCH_QUEUE"] = old_q
m.memo = lambda: types.SimpleNamespace(parse=lambda text: (None, [{"id": "D1", "answer": "Taken unattended (yolo, 2026-12-19): B"}], None),
                                       taken_answer=lambda a: True)
check(m.origin_item_answered(str(T), "b", "docs/a.md", "D1", owner_line=OWNER)[0], True,
      "…and a non-owner taken_answer on origin still blocks")

m.asklib.owner_source = real_os
print("s3rev: %d failed" % fails)
sys.exit(1 if fails else 0)
