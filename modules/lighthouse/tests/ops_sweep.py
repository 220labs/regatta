"""`ops sweep`'s cases (issue-loop S30): the rows of docs/issue-loop-2026-11-21.md's table that are S30's, by number, and
each hard rule. GitHub and the queue are strict stand-ins: a read nobody expects fails the case."""
import calendar
import contextlib
import copy
import io
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch
from urllib.parse import unquote

OPS, ROOT = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(OPS.parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(ROOT, "ops_sweep.sh")
sys.path.insert(0, str(OPS.parent.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402

ops = common.load_source("ops_for_sweep", str(OPS))
S = ops.ops_sweep
LOG, BOT, OWNER, STRANGER = "ex/log", "acct-bot", "acct-owner", "acct-else"
BR = "claude/server/2026-12-20-work"
A, B, C, D = "a" * 40, "b" * 40, "c" * 40, "d" * 40   # A older, B holds A, C is newer work B lacks
NOW = 1_800_000_000
DAY = calendar.timegm((2026, 12, 20, 0, 0, 0))   # the stand-in GitHub's clock starts here
DAY_FIXED = OPS.parents[2] / "plumb/lib/day_fixed.py"


def queue(job="j1", tip=A, **kw):
    return dict({"kind": "queue", "store": "fleet", "job_id": job, "qid": "fleet:demo--work", "repo": "demo", "branch": BR,
                 "tip": tip}, **kw)


def step(tip=A, kind="step", **kw):
    return dict({"kind": kind, "repo": "demo", "branch": BR, "tip": tip}, **kw)


def breaker(name="*|arm:codex", **kw):
    return dict({"kind": "breaker", "store": "fleet", "breaker": name}, **kw)


class Sweep(unittest.TestCase):
    def setUp(self):
        self.issues, self.events, self.comments = {}, {}, {}
        self.pulls, self.writes, self.reads, self.clock = [], [], [], 0
        self.entries, self.queue_extra = [], {}
        self.health = {"stores": {"fleet": {"breakers": [], "cached": False}}, "unreadable": []}
        self.compares = {(A, B): "ahead", (C, B): "behind", (A, C): "ahead", (B, C): "ahead"}
        self.refuse, self.status, self.arm, self.cfg, self.logbook = None, None, True, None, [LOG]
        self.places, self.logins, self.on_get = {}, ({BOT, OWNER}, None), None
        self.reg = {"machine_account": BOT, "repos": {"demo": {"github": "ex/demo"}, "other": {"github": "ex/other"}}}
        self.home, self.notify, self.unlisted, self.gh_me = None, {}, False, BOT
        self.queue_repo = (["ex/queue"], None)
        seam = SimpleNamespace(snapshot=lambda: "seam", notify_unreadable=lambda text: self.notify.get("torn"),
                               quiet=lambda text: {"hours": (0, 1), "bad": self.notify.get("bad", False)},
                               cap=lambda text: self.notify.get("cap"),   # helm's: a bad quiet holds, a bad cap is 0
                               in_quiet=lambda t, kind, q: q["bad"] or kind == "stall" and self.notify.get("quiet", False))
        classes = ops.issue_classes
        ask = SimpleNamespace(LOGBOOK_KEY="helm/logbook-repo", logbook=lambda: (LOG, None), surfaces=seam,
                              class_mentions=lambda title, labels: classes.should_mention(title))
        self.gh_lines = ops.gh_lines
        for obj, name, value in ((ops.common, "read_registry", lambda: (self.reg, False)),
                                 (ops.common, "host_name", lambda: "server"),
                                 (ops.common, "config_read", self.config),
                                 (S, "time", SimpleNamespace(time=lambda: DAY + self.clock)),
                                 (ops.common, "note_logins", lambda: self.logins),
                                 (ops.common, "owner_login", lambda: OWNER),
                                 (ops.common, "LOG_DIR", ROOT / self._testMethodName),
                                 (ops, "place_of", lambda key, reg: self.places.get(key) or ("ok" if key in reg["repos"] else ops.PLACE_GONE[0])),
                                 (ops, "repo_fenced", lambda *_: None),
                                 (ops, "helm_ask", lambda: (ask, None)),
                                 (ops, "armed", lambda: (self.arm, None if self.arm else "not armed")),
                                 (ops, "desk_gate", lambda: (None, None)),
                                 (ops, "gh_lines", self.lines), (ops, "gh_json", self.get),
                                 (ops, "peer_out", self.peer_home),
                                 (ops, "gh_write", self.write), (ops, "peer_json", self.peer)):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)

    # ---- the stand-ins

    def tick(self):
        self.clock += 1
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(DAY + self.clock))

    def config(self, key):
        return self.queue_repo if key == S.QUEUE_KEY else (self.cfg if key == S.CAP_KEY else self.logbook, None)

    def issue(self, subject=None, n=1, by=BOT, title="Queue: fleet:demo--work parked (queue-parked)"):
        at = self.tick()
        self.events.pop(n, None)   # a new issue: none of an earlier one's closes
        self.issues[n] = {"number": n, "title": title, "state": "open", "user": {"login": by}, "comments": 0, "created_at": at,
                          "updated_at": at, "body": "What happened.\n\n" + (ops.common.subject_mark(subject) if subject else "")}

    def note(self, subject, n=1, by=BOT, text="Again on server."):
        mark = ops.common.subject_mark(subject) if subject else ""
        self.comment(n, "%s\n\n%s" % (text, mark), by)

    def comment(self, n, body, by=BOT):
        at = self.tick()
        self.comments.setdefault(n, []).append({"id": 100 + self.clock, "body": body, "user": {"login": by}, "created_at": at})
        self.issues[n].update(comments=len(self.comments[n]), updated_at=at)

    def event(self, kind, n=1, by=OWNER):
        self.events.setdefault(n, []).append({"id": 500 + self.clock, "event": kind, "actor": {"login": by}, "created_at": self.tick()})
        return self.events[n][-1]["id"]

    def row(self, state="done", job="j1", tip=A, repo="demo", branch=BR, qid="fleet:demo--work"):
        self.entries.append(dict(qid=qid, job_id=job, repo=repo, branch=branch, state=state, tip=tip))

    def pr(self, state="closed", merged=True, head=B, branch=BR, repo="ex/demo"):
        self.pulls.append({"number": 10 + len(self.pulls), "state": state, "merged_at": "2026-12-20T12:00:00Z" if merged else None,
                           "head": {"ref": branch, "sha": head, "repo": {"full_name": repo}}})

    def read(self, path):
        self.reads.append(path)
        if self.refuse and self.refuse in path:
            raise ops.Refused("refused " + path, status=self.status)

    def lines(self, path):
        self.read(path)
        if path == "repos/ex/log/issues?state=open&labels=stall&per_page=100":
            return copy.deepcopy([i for i in self.issues.values() if i["state"] == "open"])
        m = re.fullmatch(r"repos/ex/log/issues/(\d+)/(events|comments)\?per_page=100", path)
        if m:
            if m[2] == "events" and self.unlisted:
                return copy.deepcopy([e for e in self.events.get(int(m[1]), []) if e["event"] != self.unlisted])
            return copy.deepcopy((self.events if m[2] == "events" else self.comments).get(int(m[1]), []))
        raise AssertionError("unexpected GitHub read " + path)

    def get(self, path, jq=None):
        self.read(path)
        if path == "user":
            return {"login": self.gh_me}
        m = re.fullmatch(r"repos/ex/demo/compare/(\w+)\.\.\.(\w+)", path)
        if m:
            return {"status": self.compares[(m[1], m[2])]}
        m = re.fullmatch(r"repos/ex/(\w+)/pulls\?state=all&per_page=100&head=(.+)", path)
        if m:
            owner, branch = unquote(m[2]).split(":")
            assert owner == "ex"
            return copy.deepcopy([p for p in self.pulls if p["head"]["ref"] == branch])
        m = re.fullmatch(r"repos/ex/log/issues/(\d+)", path)
        if m:
            if self.on_get:
                self.on_get()
            return copy.deepcopy(self.issues[int(m[1])])
        raise AssertionError("unexpected GitHub read " + path)

    def peer(self, name, args, **_):
        self.read("peer:" + name)
        if (name, args) == ("dispatch", ["--queue", "--all", "--json"]):
            return dict({"entries": self.entries, "unreadable": False}, **self.queue_extra), None
        if (name, args) == ("dispatch-queue", ["health", "--json", "--store", "fleet"]):
            return self.health, None
        raise AssertionError("unexpected peer %s %s" % (name, args))

    def peer_home(self, name, args, **_):
        assert (name, args) == ("dispatch-queue", ["home"])
        return ("fleet", None) if not self.home else (None, self.home)

    def write(self, method, path, body):
        n = int(path.split("/")[4])
        self.writes.append((method, n, body))
        if method == "PATCH":
            if self.issues[n]["state"] != body["state"]:   # GitHub makes no event of a state that already stands
                self.event("closed" if body["state"] == "closed" else "reopened", n, by=self.gh_me.strip("@ ").lower())
            self.issues[n].update(body, updated_at=self.tick())
        else:
            assert (method, path.rsplit("/", 1)[1]) == ("POST", "comments")
            self.comment(n, body["body"], by=self.gh_me.strip("@ ").lower())

    # ---- what a case asserts

    def owed(self):
        path = ops.common.LOG_DIR / "sweep-owed.json"
        return sorted(json.loads(path.read_text())) if path.exists() else []

    def closes(self, *numbers):
        rows, summary, code = S.sweep(ops.OPS)
        self.assertEqual(code, 0, summary)
        self.assertEqual([n for n, i in sorted(self.issues.items()) if i["state"] == "closed"], list(numbers), rows)
        return {r["number"]: r["reading"] for r in rows}

    def keeps(self, why, n=1):
        said = self.closes()
        self.assertFalse(self.writes)
        self.assertRegex(said[n], why)

    def unread(self, why=""):
        rows, summary, code = S.sweep(ops.OPS)
        self.assertEqual((rows, code), ([], 3))
        self.assertIn("nothing closed", summary)
        self.assertIn(why, summary)
        self.assertFalse(self.writes)

    # ---- the table

    def test_row_1_the_jobs_row_reads_done(self):
        self.issue(queue(tip=None))   # the row is the reading: no commit is needed
        self.row()
        self.closes(1)
        self.assertEqual([w[0] for w in self.writes], ["POST", "PATCH"])
        self.assertIn("queue job j1 reads done", self.writes[0][2]["body"])
        self.assertIsNone(ops.common.subject_of(self.writes[0][2]["body"]))
        self.assertEqual(self.writes[1][2], {"state": "closed", "state_reason": "completed"})

    def test_row_1_a_row_not_done_keeps(self):
        self.issue(queue())
        self.pr()   # a merged pull request is no word on a row that is still there
        for state in ("queued", "running", "parked", "landing", "ended", None):
            with self.subTest(state=state):
                self.entries = []
                self.row(state)
                self.keeps("its queue row reads %s" % state)

    def test_row_2_another_repos_row_on_the_topic_is_no_word(self):
        self.issue(queue())
        self.row()
        self.row("parked", job="j2", repo="other", tip=C)
        self.closes(1)

    def test_row_3_a_topic_holding_a_double_hyphen(self):
        self.issue(queue(qid="fleet:demo--work--retry", branch=BR + "--retry"))
        self.row(qid="fleet:demo--work--retry", branch=BR + "--retry")
        self.row("parked", job="j2")
        self.closes(1)

    def test_row_4_an_older_merge_on_a_reused_branch(self):
        self.issue(queue(tip=C))
        self.issue(step(tip=C), n=2)
        self.pr()
        self.keeps("head lacks the subject's commit")
        self.keeps("head lacks the subject's commit", 2)

    def test_row_4_newer_work_still_in_the_queue(self):
        self.issue(queue())
        self.issue(step(), n=2)
        self.pr()
        for tip, repo in ((C, "demo"), (None, "demo"), (C, "a-repo-no-entry-names")):
            with self.subTest(tip=tip, repo=repo):
                self.entries = []
                self.row("parked", job="j2", tip=tip, repo=repo)
                self.keeps("head lacks the commit of a job still in the queue")
        self.entries = []
        self.row("parked", job="j2", tip=B)
        self.closes(1, 2)

    def test_row_8_no_subject(self):
        self.issue()
        self.row()
        self.pr()
        self.keeps("no subject line")
        self.assertFalse([p for p in self.reads if "comments" in p or "events" in p])

    def test_row_9_the_pull_request_ended(self):
        for kind in ("step", "landing"):
            for merged in (True, False):
                with self.subTest(kind=kind, merged=merged):
                    self.issue(step(kind=kind))
                    self.pulls = []
                    self.pr(merged=merged)
                    said = self.closes(1)
                    self.assertIn("ex/demo#10 (`%s`) was %s" % (BR, "merged" if merged else "closed unmerged"), said[1])

    def test_a_gone_row_needs_the_merge(self):
        self.issue(queue())
        self.pr(merged=False)
        self.keeps("closed unmerged")
        self.pulls = []
        self.pr()
        self.assertIn("its row left the queue", self.closes(1)[1])

    def test_an_open_pull_request_keeps(self):
        self.issue(step())
        self.pr("open", merged=False)
        self.keeps("is open")

    def test_row_10_a_subject_without_a_tip(self):
        self.issue(step(tip=None))
        self.issue(queue(tip=None), n=2)
        self.pr()
        self.keeps("names no commit")
        self.keeps("names no commit", 2)

    def test_row_11_absence_is_no_reading(self):
        self.issue(queue())
        self.issue(step(), n=2)
        self.issue(breaker(), n=3)
        for n in (1, 2, 3):
            self.keeps("absence proves nothing", n)

    def test_row_12_a_breaker(self):
        self.issue(breaker())
        fleet = self.health["stores"]["fleet"]
        for state in ("open", "half-open"):
            fleet["breakers"] = [{"name": "*|arm:codex", "state": state}, {"name": "server|arm:codex", "state": "closed"}]
            self.keeps("not closed")
        fleet.update(breakers=[{"name": "*|arm:codex", "state": "closed"}], cached=True)
        self.keeps("from its cache")
        fleet.pop("cached")
        self.keeps("from its cache")
        fleet["cached"] = False
        self.closes(1)

    # ---- the identity

    def test_the_title_and_the_prose_name_nothing(self):
        self.issue(queue(job="j2"), title="Queue: fleet:demo--done parked (queue-parked)")
        self.issues[1]["body"] = "Job j1 on %s.\n" % BR + self.issues[1]["body"]
        self.row()
        self.row("parked", job="j2")
        self.keeps("reads parked")

    def test_the_newest_note_is_the_identity(self):
        self.issue(queue())
        self.row()
        self.row("parked", job="j2")
        self.note(queue(job="j2"))
        self.keeps("reads parked")
        self.entries[1]["state"] = "done"
        self.closes(1)

    def test_an_untrusted_note_is_no_word(self):
        self.issue(queue(job="j2"))
        self.row()
        self.row("parked", job="j2")
        self.note(queue(), by=STRANGER)
        self.keeps("reads parked")
        self.issue(queue(), n=2, by=STRANGER)
        self.assertIn("trusted", self.closes()[2])

    def test_every_writers_newest_note_is_covered(self):
        self.issue(queue(writer="queue|fleet:demo--work|" + BR))
        self.note(step(writer="helm|yard|key"), by=OWNER)   # a laptop's token is the owner's
        self.row()
        self.keeps("^helm: no pull request")   # the writer's kind alone: the rest names a branch
        self.pr()
        said = self.closes(1)
        self.assertRegex(said[1], "^ex/demo#10 .*; queue job j1 reads done$")

    def test_a_cleared_note_still_needs_its_reading(self):
        self.issue(queue(writer="queue|a"))
        self.note(step(writer="helm|b", state="cleared"))
        self.row()
        self.keeps("no pull request")

    def test_a_standing_ask_keeps(self):
        self.issue({"kind": "ask", "repo": "demo", "branch": BR, "ask_head": A, "ref": "docs/x.md#D1", "hash": "1" * 16})
        self.pr()
        self.keeps("standing ask")

    def test_a_card_without_a_job_id(self):
        self.issue(queue(job=None))
        self.pr()
        self.row("parked", job="j9", tip=A)
        self.keeps("reads parked")
        self.entries = []
        self.closes(1)

    def test_a_row_of_another_repo_or_store_is_not_the_job(self):
        self.issue(queue())
        self.row(repo="other")
        self.keeps("another repo")
        self.entries = []
        self.row(qid="mine:demo--work")
        self.keeps("absence proves nothing")
        self.issue(queue(store="mine"))
        self.keeps("not the fleet's")

    def test_the_repo_must_be_readable_here(self):
        self.row()
        self.pr()
        for repo, place in (("gone", None), ("demo", ops.PLACE_GONE[1]), ("demo", ops.PLACE_GONE[2]), (None, None)):
            with self.subTest(repo=repo, place=place):
                self.places = {"demo": place}
                self.issue(queue(repo=repo))
                self.issue(step(repo=repo), n=2)
                self.keeps("off the registry|names no repo")
                self.keeps("off the registry|names no repo", 2)

    def test_two_pull_requests_and_a_forks(self):
        self.issue(step())
        self.pr(repo="else/demo")
        self.keeps("absence")
        self.pr()
        self.pr("open", merged=False)
        self.keeps("two pull requests")
        self.pulls.pop()
        self.closes(1)

    def test_an_unknown_commit_or_repo_keeps_that_issue_alone(self):
        self.issue(step())
        self.issue(queue(), n=2)
        self.row()
        self.pr()
        self.refuse, self.status = "/compare/", 404
        self.assertIn("lacks the subject's commit", self.closes(2)[1])
        self.issues[2]["state"], self.events[2], self.refuse = "open", [], "/pulls"
        self.assertIn("does not read on GitHub", self.closes(2)[1])

    # ---- the hard rules

    def test_a_persons_reopen_is_never_closed_again(self):
        self.issue(queue())
        self.row()
        self.event("closed", by=BOT)
        self.event("reopened")
        self.keeps("no settle marker names it: a person's")
        self.event("closed", by=BOT)
        self.event("reopened", by=BOT)   # no marker names it: nobody vouches that it was a writer's
        self.keeps("no settle marker names it: a person's")

    def test_a_reopen_not_listed_yet_keeps(self):
        self.issue(queue())
        self.row()
        self.closes(1)
        self.event("reopened")
        self.issues[1]["state"] = "open"
        self.writes.clear()
        self.unlisted = "reopened"
        self.keeps("its reopen is not listed yet")
        self.unlisted = False
        self.keeps("no settle marker names it: a person's")

    def test_a_settled_reopen_is_the_writers(self):
        self.issue(queue())
        self.row()
        self.event("closed", by=BOT)
        self.comment(1, "Reopened.\n\n<!-- regatta-settle: open %d -->" % self.event("reopened", by=BOT))
        self.closes(1)

    def test_a_failed_read_closes_nothing(self):
        self.issue(queue())
        self.issue(step(), n=2)
        self.issue(breaker(), n=3)
        self.note(None, n=3)
        self.row()
        self.pr()
        self.health["stores"]["fleet"]["breakers"] = [{"name": "*|arm:codex", "state": "closed"}]
        for path in ("labels=stall", "/3/comments", "/3/events", "peer:dispatch", "peer:dispatch-queue", "/pulls", "/compare/"):
            with self.subTest(path=path):
                self.refuse = path
                self.unread("refused")
        self.refuse = "/3/comments"
        self.unread("#3: ")
        self.refuse = None
        for name, value in (("logins", (None, "helm/mention does not read")), ("queue_extra", {"unreadable": True, "why": ["mine: torn"]}),
                            ("queue_extra", {"entries": None}), ("health", {"stores": {}}), ("cfg", ["many"]),
                            ("places", {"demo": "the guarded list does not read (x)"})):
            with self.subTest(name=name), patch.object(self, name, value):
                self.unread()
        with patch.object(self, "queue_extra", {"unreadable": True, "why": ["mine: torn"]}):
            self.unread("mine: torn")
        with patch.object(ops.common, "read_registry", lambda: (None, True)):
            self.unread("registry")
        for login in (STRANGER, None):
            with patch.object(self, "gh_me", login):
                self.unread("no login whose notes count")
        with patch.object(self, "home", "dispatch-queue exited 1"), patch.object(self, "entries", []):
            for repo in (["off"], None), (None, None):   # it lists as an empty queue: never "the row is gone"
                self.queue_repo = repo
                self.unread("no queue home")
            self.queue_repo = (None, "wharf-runs/queue-repo does not read")
            self.unread("queue-repo does not read")
        self.queue_repo = (["ex/queue"], None)
        for why in ("dispatch-queue took over 90 s", "dispatch-queue exited 1: Traceback"):
            with patch.object(self, "home", why):
                self.unread(why)
        self.closes(1, 2, 3)

    def test_a_writes_only_host_reads_the_fleets_queue(self):
        self.issue(queue())
        self.row()
        self.home = "dispatch-queue exited 1"   # it dispatches nothing, but its queue home reads
        self.assertEqual(S.sweep(ops.OPS, dry=True)[0][0]["event"], "would")

    def test_a_short_comment_list_keeps(self):
        self.issue(queue())
        self.row()
        self.issues[1]["comments"] = 1
        self.keeps("did not all read")

    def test_the_cap(self):
        for n in range(1, 5):
            self.issue(queue(job="j%d" % n), n=n)
            self.row(job="j%d" % n)
        self.cfg = ["2"]
        self.closes(1, 2)
        self.cfg = ["0"]
        self.closes(1, 2)
        self.cfg = None
        self.assertEqual(S.read_cap(ops.OPS), 50)
        self.closes(1, 2, 3, 4)

    def test_nothing_is_written_unarmed_or_dry(self):
        self.issue(queue())
        self.row()
        rows, summary, code = S.sweep(ops.OPS, dry=True)
        self.assertEqual((rows[0]["event"], code), ("would", 0))
        self.assertFalse(ops.common.LOG_DIR.exists())
        self.arm = False
        rows, summary, code = S.sweep(ops.OPS)
        self.assertEqual((rows[0]["event"], code), ("would", 0))
        self.assertIn("not armed", summary)
        self.assertFalse(self.writes)
        logged = [json.loads(x) for x in (ops.common.LOG_DIR / "ops-sweep.jsonl").read_text().splitlines()]
        self.assertEqual([(x["number"], x["event"]) for x in logged], [(1, "would")])

    def test_a_note_posted_since_the_read_keeps(self):
        self.issue(queue())
        self.row()
        self.on_get = lambda: self.note(queue(job="j2"))
        rows, _, code = S.sweep(ops.OPS)
        self.assertEqual((rows[0]["event"], code, self.writes), ("changed", 0, []))

    def late(self, by=BOT, during=None, lost=()):
        """A stand-in write: the close meets a j2 note BY just before it, then DURING runs; a PATCH to a state in LOST
        takes effect and loses its reply."""
        def write(method, path, body):
            if body.get("state") == "closed":
                self.note(queue(job="j2"), by=by)
            self.write(method, path, body)
            if body.get("state") == "closed" and during:
                during()
            if body.get("state") in lost:
                raise ops.Refused("gh took over 60 s")
        return patch.object(ops, "gh_write", write)

    def raced(self):
        self.issue(queue())
        self.row()
        self.row("parked", job="j2")

    def comes_back(self):
        """The issue is open again with nothing owed, and closes once j2 is done: its reopen was marked the sweep's."""
        self.assertEqual((self.issues[1]["state"], self.owed()), ("open", []))
        self.assertIn("reads parked", self.closes()[1])
        self.entries[1]["state"] = "done"
        self.closes(1)

    def test_a_note_posted_as_it_closes_reopens(self):
        self.raced()
        with self.late():
            rows, _, code = S.sweep(ops.OPS)
        self.assertEqual((rows[0]["event"], code), ("reopened", 0))
        self.comes_back()

    def test_a_late_comment_that_is_no_writers_note_changes_nothing(self):
        self.raced()
        with self.late(by=STRANGER):
            self.closes(1)
        self.assertEqual(self.owed(), [])

    def test_a_late_note_its_writer_cleared_since_opens_nothing(self):
        """issue-loop S35: a writer told that someone else closed its issue posts `cleared` there and goes on alone."""
        for writer, state in (("queue|q|b", "closed"), ("helm|yard|k", "open")):   # another writer's word clears its own note alone
            with self.subTest(writer=writer):
                self.setUp()
                self.raced()

                def write(method, path, body, writer=writer):
                    if body.get("state") == "closed":
                        self.note(queue(job="j2", writer="queue|q|b"))
                    self.write(method, path, body)
                    if body.get("state") == "closed":
                        self.note(queue(job="j2", writer=writer, state="cleared"))
                with patch.object(ops, "gh_write", write):
                    rows, _, code = S.sweep(ops.OPS)
                self.assertEqual((rows[0]["event"], code, self.owed()), ("closed" if state == "closed" else "reopened", 0, []))
                self.assertEqual(self.issues[1]["state"], state)

    def test_a_reopen_whose_note_is_cleared_before_it_is_finished(self):
        """Its marker is still posted where the reopen took, or it would read as a person's; one that never took is let go."""
        for took in (True, False):
            with self.subTest(took=took):
                self.setUp()
                self.raced()

                def write(method, path, body):
                    if body.get("state") == "closed":
                        self.note(queue(job="j2"))
                    if body.get("state") != "open" or took:
                        self.write(method, path, body)
                    if body.get("state") == "open":
                        raise ops.Refused("HTTP 502")
                with patch.object(ops, "gh_write", write):
                    self.assertEqual((S.sweep(ops.OPS)[2], self.owed()), (3, ["1"]))
                self.note(queue(job="j2", state="cleared"))
                self.writes = []
                S.sweep(ops.OPS)
                self.assertEqual((self.issues[1]["state"], self.owed()), ("open" if took else "closed", []))
                self.assertEqual(any("regatta-settle: open" in str(w) for w in self.writes), took)
                if took:
                    self.comes_back()

    def test_a_lost_reply_is_finished_by_the_next_pass(self):
        for lost in (("closed",), ("open",)):
            with self.subTest(lost=lost):
                self.setUp()
                self.raced()
                with self.late(lost=lost):
                    rows, _, code = S.sweep(ops.OPS)
                self.assertEqual((code, self.owed()), (3, ["1"]))
                rows, _, code = S.sweep(ops.OPS)
                self.assertEqual((rows[-1]["event"], code), ("reopened", 0))
                self.comes_back()

    def test_a_read_lost_after_the_close_is_finished_by_the_next_pass(self):
        self.raced()

        def refuse():
            self.refuse = "/1/comments"
        with self.late(during=refuse):
            rows, _, code = S.sweep(ops.OPS)
        self.assertEqual((rows[0]["event"], "refused" in rows[0]["why"], code, self.owed()), ("closed", True, 3, ["1"]))
        self.refuse = None
        self.assertEqual(S.sweep(ops.OPS, dry=True)[2], 0)
        self.assertEqual(self.owed(), ["1"])   # a dry run finishes nothing
        S.sweep(ops.OPS)
        self.comes_back()

    def test_an_event_not_listed_yet_stays_owed(self):
        for kind, state in (("closed", "closed"), ("reopened", "open")):
            with self.subTest(kind=kind):
                self.setUp()
                self.raced()
                self.unlisted = kind
                with self.late():
                    self.assertEqual(S.sweep(ops.OPS)[2], 0)
                self.assertEqual((self.issues[1]["state"], self.owed()), (state, ["1"]))
                self.unlisted = False
                self.assertEqual(S.sweep(ops.OPS)[2], 0)
                self.comes_back()

    def test_an_answered_close_a_stale_read_shows_open_stays_owed(self):
        self.raced()
        self.unlisted = "closed"
        get = self.get

        def stale(path, jq=None):
            got = get(path, jq)
            return dict(got, state="open") if path == "repos/ex/log/issues/1" else got
        with self.late(), patch.object(ops, "gh_json", stale):
            rows, _, code = S.sweep(ops.OPS)
        self.assertEqual((rows[0]["event"], code, self.owed()), ("closed", 0, ["1"]))
        self.unlisted = False
        self.assertEqual(S.sweep(ops.OPS)[0][-1]["event"], "reopened")
        self.comes_back()

    def test_a_later_close_is_not_the_one_that_never_took(self):
        """The sweep's PATCH is refused; then helm notes, clears and closes on the same machine account."""
        for settled, wait in ((False, 3600), (True, 0)):
            with self.subTest(settled=settled):
                self.setUp()
                self.raced()

                def refused(method, path, body):
                    if method == "PATCH":
                        raise ops.Refused("HTTP 403")
                    self.write(method, path, body)
                with patch.object(ops, "gh_write", refused):
                    self.assertEqual((S.sweep(ops.OPS)[2], self.owed()), (3, ["1"]))
                self.clock += wait
                self.note(queue(job="j2"))
                self.issues[1]["state"] = "closed"
                at = self.event("closed", by=BOT)
                self.comment(1, "Closed." + "\n\n<!-- regatta-settle: closed %d -->" % at if settled else "Cleared on server: done.")
                self.writes = []
                rows, _, code = S.sweep(ops.OPS)
                self.assertEqual((rows[-1]["event"], code, self.writes, self.owed()), ("finished", 0, [], []))

    def test_a_reopen_that_never_took_is_asked_again_and_anothers_is_not_named(self):
        for theirs in (False, True):
            with self.subTest(theirs=theirs):
                self.setUp()
                self.raced()

                def refused(method, path, body):
                    if body.get("state") == "closed":
                        self.note(queue(job="j2"))
                    if body.get("state") == "open":
                        raise ops.Refused("HTTP 502")
                    self.write(method, path, body)
                with patch.object(ops, "gh_write", refused):
                    rows, _, code = S.sweep(ops.OPS)
                self.assertEqual((rows[0]["event"], code, self.owed()), ("closed", 3, ["1"]))
                self.clock += 3600
                if theirs:   # helm's own reopen, on the same login
                    self.issues[1]["state"] = "open"
                    self.event("reopened", by=BOT)
                    self.writes = []
                self.assertEqual(S.sweep(ops.OPS)[0][-1]["event"], "reopened")
                self.assertEqual((self.issues[1]["state"], self.owed()), ("open", []))
                if theirs:
                    self.assertFalse(self.writes)
                else:
                    self.comes_back()

    def test_a_lost_reply_on_the_marker_never_posts_it_twice(self):
        self.raced()

        def lost(method, path, body):
            if body.get("state") == "closed":
                self.note(queue(job="j2"))
            self.write(method, path, body)
            if "regatta-settle" in body.get("body", ""):
                raise ops.Refused("gh took over 60 s")
        with patch.object(ops, "gh_write", lost):
            rows, _, code = S.sweep(ops.OPS)
            self.assertEqual((rows[0]["event"], code, self.owed()), ("reopened", 3, ["1"]))   # it is open: no `closed`
            for _ in range(2):
                self.assertEqual((S.sweep(ops.OPS)[2], self.owed()), (0, []))
        self.assertEqual(len([c for c in self.comments[1] if "regatta-settle" in c["body"]]), 1)
        self.comes_back()

    def test_its_own_change_is_known_by_ghs_login(self):
        """Whatever the registry's spelling, and where the desk's gh is the owner's."""
        for registry, login in (("@" + BOT, BOT), (BOT, BOT.upper()), (BOT, OWNER)):
            with self.subTest(registry=registry, login=login):
                self.setUp()
                self.reg["machine_account"], self.gh_me = registry, login
                self.raced()
                with self.late():
                    self.assertEqual(S.sweep(ops.OPS)[0][0]["event"], "reopened")
                self.comes_back()

    def test_a_row_says_owed_while_it_is(self):
        for kind in ("closed", "reopened"):
            with self.subTest(kind=kind):
                self.setUp()
                self.raced()
                self.unlisted = kind
                with self.late():
                    S.sweep(ops.OPS)
                for _ in range(2):
                    rows, summary, _ = S.sweep(ops.OPS)
                    self.assertEqual((rows[-1]["event"], self.owed()), ("owed", ["1"]))
                    self.assertIn("1 owed", summary)
                self.unlisted = False
                self.assertEqual((S.sweep(ops.OPS)[0][-1]["event"], self.owed()), ("reopened", []))

    def test_one_owed_close_that_does_not_read_hides_no_other(self):
        path = ops.common.LOG_DIR / "sweep-owed.json"
        path.parent.mkdir()
        self.row()
        for n in (1, 2):   # both closed by a pass whose look was lost, a note on each as it closed
            self.issue(queue(), n=n)
            self.note(queue(job="j2"), n=n)
            self.event("closed", n=n, by=BOT)
            self.issues[n]["state"] = "closed"
        path.write_text(json.dumps({n: {"slug": LOG, "last": 0, "event": 0, "asked": DAY, "sure": True, "back": False,
                                        "mentions": False} for n in ("1", "2")}))
        self.issue(queue(), n=3)
        self.refuse, self.writes = "/2/events", []
        rows, _, code = S.sweep(ops.OPS)
        self.assertEqual([(r["number"], r["event"]) for r in rows], [(3, "skipped"), (1, "reopened"), (2, "unread")])
        self.assertEqual((code, self.owed()), (3, ["2"]))
        logged = [json.loads(x) for x in (ops.common.LOG_DIR / "ops-sweep.jsonl").read_text().splitlines()]
        self.assertEqual([(x["number"], x["event"]) for x in logged[-2:]], [(1, "reopened"), (2, "unread")])

    def test_a_persons_change_after_the_close_stands(self):
        def reopens():
            self.issues[1]["state"] = "open"
            self.event("reopened")

        def closes():
            reopens()
            self.issues[1]["state"] = "closed"
            self.event("closed")
        for during, state in ((reopens, "open"), (closes, "closed")):
            with self.subTest(state=state):
                self.setUp()
                self.raced()
                with self.late(during=during):
                    S.sweep(ops.OPS)
                self.assertEqual((self.issues[1]["state"], self.owed()), (state, []))
                self.assertFalse([c for c in self.comments[1] if "regatta-settle" in c["body"]])
                self.entries[1]["state"] = "done"
                S.sweep(ops.OPS)
                self.assertEqual(self.issues[1]["state"], state)

    def test_an_owner_who_reopens_first_keeps_it(self):
        self.raced()
        patch_open = self.write

        def write(method, path, body):
            if body.get("state") == "open":
                self.issues[1]["state"] = "open"
                self.event("reopened")
            patch_open(method, path, body)
        with self.late(), patch.object(self, "write", write):
            S.sweep(ops.OPS)
        self.entries[1]["state"] = "done"
        self.assertRegex(self.closes()[1], "a person's")
        self.assertEqual(self.owed(), [])

    def test_a_second_close_says_its_reading_again(self):
        self.issue(breaker())
        self.health["stores"]["fleet"]["breakers"] = [{"name": "*|arm:codex", "state": "closed"}]
        write = self.write

        def again(method, path, body):
            if body.get("state") == "closed":
                self.note(breaker())
            write(method, path, body)
        with patch.object(ops, "gh_write", again):
            S.sweep(ops.OPS)
        self.closes(1)
        self.assertIn("reads closed", self.comments[1][-1]["body"])

    def test_an_issue_deleted_meanwhile_is_let_go(self):
        self.raced()
        with self.late(lost=("closed",)):
            S.sweep(ops.OPS)
        self.refuse, self.status = "issues/1", 404
        self.assertEqual((S.sweep(ops.OPS)[2], self.owed()), (0, []))

    # ---- what the rest of the workflow reads of a close

    def test_a_close_reads_as_a_recovery(self):
        for title in ("Queue: fleet:demo--work parked (queue-parked)", "stall on server: work · S5 launch stopped at G9", "a title no class knows"):
            with self.subTest(title=title):
                self.setUp()
                self.issue(queue(), title=title)
                self.row()
                self.closes(1)
                self.assertEqual(ops.issue_classes.classify_close(self.issues[1], self.comments[1])[0], "recovery")

    @unittest.skipUnless(DAY_FIXED.exists(), "plumb's day_fixed is not here")
    def test_a_close_reads_as_a_closers(self):
        day_fixed = ops.common.load_source("day_fixed_for_sweep", str(DAY_FIXED))
        self.issue(queue())
        self.row()
        self.closes(1)
        self.assertEqual(day_fixed.proof_of(self.comments[1][-1]["body"], day_fixed.PROOF), "Cleared")

    def test_an_older_cards_body_mentions_the_owner(self):
        self.row()
        for lead, held in (("@%s " % OWNER.title(), True), ("@\u200b%s " % OWNER, False), ("@%s-2 " % OWNER, False)):
            with self.subTest(lead=lead):
                self.issue(queue())
                self.issues[1]["body"] = lead + self.issues[1]["body"]
                self.notify = {"quiet": True}
                self.assertEqual(S.sweep(ops.OPS)[0][0]["event"], "held" if held else "closed")

    def test_an_owed_close_that_mentions_the_owner_waits_too(self):
        self.raced()
        self.issues[1]["title"] = "stall on server: work · S5 launch stopped at G4"
        with self.late(lost=("closed",)):
            self.assertEqual(S.sweep(ops.OPS)[2], 3)
        self.notify, self.writes = {"quiet": True}, []
        rows, _, code = S.sweep(ops.OPS)
        self.assertEqual((rows[-1]["event"], rows[-1]["why"], code), ("held", "quiet hours", 0))
        self.assertEqual((self.writes, self.owed()), ([], ["1"]))
        self.notify = {}
        self.assertEqual(S.sweep(ops.OPS)[0][-1]["event"], "reopened")
        self.comes_back()

    def test_an_issue_that_mentions_the_owner_waits_for_the_phone(self):
        self.issue(queue(), title="stall on server: work · S5 launch stopped at G4")
        self.issue(queue(), n=2)
        self.row()
        for seam, why in (({"torn": "x"}, "does not read"), ({"quiet": True}, "quiet hours"), ({"bad": True}, "notify.quiet does not read"),
                          ({"cap": 5}, "notify.cap counts"), ({"cap": 0}, "notify.cap does not read")):
            with self.subTest(seam=seam):
                self.notify = seam
                rows, _, code = S.sweep(ops.OPS)
                self.assertEqual((rows[0]["event"], code), ("held", 0))
                self.assertIn(why, rows[0]["why"])
        self.closes(2)
        self.notify = {}
        self.closes(1, 2)

    def test_a_lost_close_never_comments_twice(self):
        self.issue(queue())
        self.issue(queue(), n=2)
        self.row()
        write = self.write

        def lost(method, path, body):
            if method == "PATCH":
                raise ops.Refused("gh took over 60 s")
            write(method, path, body)
        with patch.object(ops, "gh_write", lost):
            rows, _, code = S.sweep(ops.OPS)
        self.assertEqual(([r["event"] for r in rows], code), (["unread", "skipped"], 3))
        self.closes(1, 2)
        self.assertEqual([w[:2] for w in self.writes], [("POST", 1), ("PATCH", 1), ("POST", 2), ("PATCH", 2)])

    # ---- the verb

    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ops.main(list(argv))
        return code, out.getvalue()

    def test_no_logbook_is_off(self):
        with patch.object(ops.common, "tool", lambda name: None):   # lighthouse without helm
            self.assertEqual(S.sweep(ops.OPS), ([], "off: no logbook configured", 0))
        self.logbook = None
        self.assertEqual(S.sweep(ops.OPS), ([], "off: no logbook configured", 0))
        self.logbook = [LOG]
        with patch.object(ops, "helm_ask", lambda: (None, "helm's ask did not load")):
            self.unread("did not load")
        self.assertFalse(self.reads)

    def test_a_next_line_character_in_a_body(self):
        gh = ROOT / "gh"
        gh.write_text("#!/usr/bin/env python3\nimport sys\nsys.stdout.buffer.write('{\"body\":\"a\\u0085b\"}\\n'.encode())\n")
        gh.chmod(0o755)
        with patch.dict("os.environ", {"LIGHTHOUSE_OPS_GH": str(gh)}):
            self.assertEqual(self.gh_lines("x"), [{"body": "a\u0085b"}])

    def test_a_session_may_only_dry_run(self):
        self.issue(queue())
        self.issue(n=2)
        self.row()
        with patch.object(ops, "desk_gate", lambda: (2, "a session")):
            self.assertEqual(self.main("sweep")[0], 2)
            code, said = self.main("sweep", "--dry-run")
            self.assertEqual((code, self.main("sweep", "--limit")), (0, (0, "50\n")))
        self.assertIn("#1 would: queue job j1 reads done", said)
        self.assertIn("#2 keep: no subject line", said)
        self.assertFalse(self.writes)

    def test_one_whole_pass_an_hour(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.refuse = "labels=stall"
            self.assertEqual(S.run(ops.OPS, now=NOW), 3)   # a failed pass waits its hour too
            self.refuse, hour = None, S.SWEEP_EVERY
            for at, looks in ((NOW + 600, False), (NOW + hour, True), (NOW + hour + 600, False), (NOW - 600, True)):
                self.reads = []
                self.assertEqual((S.run(ops.OPS, now=at), bool(self.reads)), (0, looks), at)

    def test_the_ingest_job_runs_it_after_land(self):
        order = []
        said = lambda name, code=0: lambda *_: order.append(name) or code
        with contextlib.ExitStack() as stack:
            for obj, name, value in ((ops, "intake_lock", io.StringIO), (ops, "ingest", lambda **_: ([], "read", None, 1)),
                                     (ops, "run_classify", said("classify")), (ops, "run_land", said("land")),
                                     (S, "run", said("sweep", 3)), (ops.ops_bound, "run", said("bound")), (ops.ops_prs, "run_prs", said("prs")),
                                     (ops.ops_issues, "run", said("issues")),
                                     (ops.ops_s13, "run_recur", lambda _: [])):
                stack.enter_context(patch.object(obj, name, value))
            self.assertEqual(self.main("ingest")[0], 3)
        self.assertEqual(order, ["classify", "land", "sweep", "bound", "prs", "issues"])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
