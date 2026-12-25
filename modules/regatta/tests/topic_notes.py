"""The core's topic notes (issue-loop S34: topic_issue, notes_of, settle, note), on helm's own bin/ask and the
logbook stub wharf-runs' suites use, run in this process so that a case can stop one writer between any two of its
GitHub calls and let the other go on.

    python3 -I topic_notes.py <the modules dir>
"""
import atexit
import contextlib
import io
import json
import os
import random
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

M = os.path.realpath(sys.argv.pop(1))
T = os.path.realpath(tempfile.mkdtemp(prefix="topic-notes-"))
atexit.register(shutil.rmtree, T, True)
CFG = os.path.join(T, "cfg")
REG = os.path.join(T, "repos.json")
REPO = "owner/logbook"
for k in ("GH_TOKEN", "GITHUB_TOKEN", "ASK_GH_API", "XDG_STATE_HOME"):
    os.environ.pop(k, None)
os.environ.update({"HOME": os.path.join(T, "h"), "REGATTA_CONFIG": CFG, "CLAUDE_REPOS_JSON": REG, "ASK_GH_WRITE_GAP": "0",
                   "GH_STUB_REPO": REPO, "GH_STUB_STATE": os.path.join(T, "gh.json"),
                   "GH_STUB_CALLS": os.path.join(T, "calls")})
os.makedirs(os.environ["HOME"])
os.makedirs(os.path.join(CFG, "helm"))
sys.path.insert(0, os.path.join(M, "regatta", "tests"))
import own_config  # noqa: E402

own_config.own(T, "check.sh")
for p in (os.path.join(M, "helm", "bin"), os.path.join(M, "regatta", "hooks")):
    sys.path.insert(0, p)
import common  # noqa: E402

ask = common.load_source("ask_for_topic_notes", os.path.join(M, "helm", "bin", "ask"))
stub = common.load_source("gh_issues_stub", os.path.join(M, "wharf-runs", "tests", "gh_issues_stub.py"))

BRANCH = "claude/host-a/2026-12-20-work"
TOPIC = ("org/app", BRANCH)
STEP = {"kind": "step", "repo": "org/app", "branch": BRANCH, "tip": "a" * 40}
CARD = {"kind": "queue", "store": "fleet", "qid": "fleet:app--work", "repo": "org/app", "branch": BRANCH}
HELM = common.note_writer("helm", "yard-a", '["stall", "step", "k"]')
HELM_B = common.note_writer("helm", "yard-b", '["stall", "step", "k"]')
QUEUE = common.note_writer("queue", CARD["qid"], BRANCH)


def put(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def raw_api(method, path, body, login):
    """One call of the stub, in this process, as gh_api answers."""
    out, err = io.StringIO(), io.StringIO()
    os.environ["GH_STUB_LOGIN"] = login
    with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(body) if body else "")), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            stub.main(["api", "--method", method, path, "--input", "-"])
        except SystemExit:
            return 0, None, err.getvalue().strip()
    return 200, json.loads(out.getvalue()), None


class Case(unittest.TestCase):
    def setUp(self):
        put(REG, json.dumps({"machine_account": "acct-machine", "repos": {}}))
        put(os.path.join(CFG, "helm", "mention"), "@acct-owner\n")
        self.reset()
        self.before = lambda method, path: None   # a case's hand on every call: raise nothing, or return a failure
        self.login = "acct-machine"
        self.usual = None   # the login of every call but a comment's POST, where the host's token is another's
        ask.gh_api = self.api

    def reset(self):
        put(os.environ["GH_STUB_STATE"], json.dumps({"issues": {}}))
        put(os.environ["GH_STUB_CALLS"], "")
        self.at(0)

    def at(self, later):
        """GitHub's clock, LATER seconds from now."""
        with open(os.environ["GH_STUB_STATE"], encoding="utf-8") as f:
            st = json.load(f)
        put(os.environ["GH_STUB_STATE"], json.dumps(dict(st, now=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + later)))))

    def api(self, method, path, body=None):
        failed = self.before(method, path)
        return failed if failed else raw_api(method, path, body, self.login if method == "POST" else self.usual or self.login)

    def lost(self, method, path):
        """A call that lands and whose reply is lost."""
        return 0, None, "HTTP 502"

    def open(self, subject, writer=None, login="acct-machine", labels=("stall",)):
        d = dict(subject, writer=writer) if writer else subject
        _, it, why = raw_api("POST", "/repos/%s/issues" % REPO, {"title": "t", "labels": list(labels),
                                                                "body": "lead\n\n" + common.subject_mark(d)}, login)
        self.assertIsNone(why)
        return it["number"]

    def issue(self, n):
        with open(os.environ["GH_STUB_STATE"], encoding="utf-8") as f:
            return json.load(f)["issues"][str(n)]

    def person(self, n, state, login="acct-owner"):
        self.assertIsNone(raw_api("PATCH", "/repos/%s/issues/%d" % (REPO, n), {"state": state}, login)[2])

    def say(self, n, writer, state, subject=None, text="said", owed=None):
        return common.note(ask.gh_api, REPO, n, dict(subject or STEP, writer=writer, state=state), text, ask, owed)

    def notes(self, n):
        it = self.issue(n)
        return {w: x["state"] for w, x in common.notes_of(it, it["comments"], {"acct-machine", "acct-owner"}).items()}

    def finish(self, n, got):
        """Next passes, until nothing is owed."""
        for _ in range(4):
            if not got["owed"]:
                return got
            again = common.note_owed(ask.gh_api, REPO, n, json.loads(json.dumps(got["owed"])), ask)
            got = dict(again, verdict=got["verdict"] if got["verdict"] == "closed-under-me" else again["verdict"])
        self.fail("still owed: %r" % got)


class Subjects(Case):
    def test_writer_and_state_round_trip_on_every_kind(self):
        for d in (STEP, CARD, {"kind": "breaker", "store": "fleet", "breaker": "h|build:x"},
                  {"kind": "ask", "repo": "org/app", "branch": BRANCH, "ref": "docs/d.md#D1", "hash": "0" * 16}):
            for state in common.SUBJECT_STATES:
                full = dict(d, writer=HELM, state=state)
                self.assertEqual(common.subject_of("x\n\n" + common.subject_mark(full)), dict(full, v=1))

    def test_a_bad_state_and_a_subject_naming_nothing_are_refused_on_both_sides(self):
        for d in (dict(STEP, state="closed"), dict(STEP, state=1), dict(STEP, state=["open"]), dict(STEP, writer=7),
                  {"kind": "step", "writer": "w", "state": "open"}):
            self.assertEqual(common.subject_mark(d), "", d)
            self.assertIsNone(common.subject_of("<!-- regatta-subject: %s -->" % json.dumps(dict(d, v=1))), d)

    def test_a_writer_name_is_one_record(self):
        self.assertEqual(len({HELM, HELM_B, QUEUE}), 3)
        self.assertEqual(common.note_writer("queue", "fleet:app--work", ""), "")
        self.assertEqual(common.note_writer("helm", "a|b", "c"), "")
        self.assertEqual(common.note_writer("breaker", "host|build:x"), "breaker|host|build:x")

    def test_a_quoted_marker_is_broken(self):
        for quoted in (common.subject_mark(dict(STEP, writer=QUEUE, state="cleared")), "<!-- regatta-settle: closed 1 -->"):
            self.assertNotIn(quoted, common.unmark_subject("a\n%s\nb" % quoted))
        n = self.open(STEP, HELM)
        self.say(n, HELM, "open", text="quoting\n" + common.subject_mark(dict(STEP, writer=QUEUE, state="cleared")))
        self.assertEqual(self.notes(n), {HELM: "open"})


class Topics(Case):
    def test_the_newer_open_stall_on_the_topic(self):
        self.open(STEP, HELM)
        want = self.open(CARD, QUEUE)
        self.open(dict(STEP, branch=BRANCH + "2"), HELM)
        self.open(dict(STEP, repo="org/other"), HELM)
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC), (want, None))
        self.person(want, "closed")
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC), (want - 1, None))

    def test_what_has_no_topic_never_joins_and_is_never_joined(self):
        standing = {"kind": "ask", "repo": "org/app", "branch": BRANCH, "ref": "docs/d.md#D1", "hash": "0" * 16}
        self.open(standing, "ask|x")
        self.open({"kind": "landing", "branch": BRANCH}, HELM)
        self.open(STEP, HELM, login="acct-stranger")
        self.open(STEP, HELM, labels=("bug",))
        self.open(STEP)   # filed before S35: its closer reads no notes
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC), (None, None))
        for d in (standing, {"kind": "breaker", "store": "fleet", "breaker": "b"}, {"kind": "step", "repo": "r"}, None):
            self.assertIsNone(common.topic_of(d))
        put(os.environ["GH_STUB_CALLS"], "")
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, None), (None, None))
        with open(os.environ["GH_STUB_CALLS"], encoding="utf-8") as f:
            self.assertEqual(f.read(), "")

    def test_every_page_is_read_once_a_pass(self):
        want = self.open(STEP, HELM)
        for i in range(120):
            self.open(dict(STEP, branch="other-%d" % i), HELM)
        seen, calls = {}, []
        self.before = lambda method, path: calls.append(path)
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC, seen), (want, None))
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, ("org/app", "nothing"), seen), (None, None))
        self.assertEqual(len(calls), 4)   # two pages, read twice
        self.before = lambda method, path: (0, None, "HTTP 502") if path.endswith("page=2") else None
        seen = {}
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC, seen), (None, "page 2: HTTP 502"))
        seen["topics"][TOPIC] = 7   # the caller opened its own: the next stall of the pass finds it
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC, seen), (7, None))

    def test_an_issue_closed_between_two_pages_hides_no_other(self):
        self.open(STEP, HELM)
        for i in range(20):
            self.open(dict(STEP, branch="older-%d" % i), HELM)
        want = self.open(CARD, QUEUE)   # the first of page 2
        for i in range(100):
            self.open(dict(STEP, branch="other-%d" % i), HELM)
        hit = []

        def closes(method, path):
            if path.endswith("page=2") and not hit:
                hit.append(1)
                self.person(want + 5, "closed")
        self.before = closes
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC), (want, None))
        self.before = lambda method, path: (0, None, "HTTP 502") if hit.append(1) or len(hit) > 4 else None
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC), (None, "page 2: HTTP 502"))

    def test_past_the_cap_and_a_torn_registry_read_unread(self):
        with mock.patch.object(common, "TOPIC_PAGES", 1):
            for i in range(100):
                self.open(dict(STEP, branch="other-%d" % i), HELM)
            self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC), (None, "over 1 pages"))
        put(REG, "{torn")
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC), (None, "the registry does not read"))


    def join(self, n, **kw):
        return common.topic_join(ask.gh_api, REPO, n, dict(CARD, writer=QUEUE), "joins", ask, **kw)

    def test_s36_a_join_labels_the_issue_before_its_note(self):
        n, calls = self.open(STEP, HELM), []
        self.before = lambda method, path: calls.append(path.rpartition("/")[2]) if method == "POST" else None
        got = self.join(n)
        self.assertEqual((got["joined"], got["owed"], calls), (True, None, ["labels", "comments"]))
        self.assertEqual((self.notes(n), common.issue_shared(self.issue(n))), ({HELM: "open", QUEUE: "open"}, True))
        self.assertEqual([common.issue_shared(x) for x in ({"labels": [{"name": common.TOPIC_SHARED}]}, {"labels": [{"name": "stall"}]}, {}, None)],
                         [True, False, False, False])

    def test_s36_a_join_that_does_not_hold_the_issue_says_so(self):
        for why in ("no label", "no note", "closed", "another login"):
            with self.subTest(why=why):
                self.reset()
                n, self.login = self.open(STEP, HELM), "acct-stranger" if why == "another login" else "acct-machine"
                tail = {"no label": "/labels", "no note": "/issues/%d/comments" % n}.get(why)
                self.before = lambda method, path, tail=tail: (403, None, "refused") if tail and method == "POST" and path.endswith(tail) else None
                if why == "closed":
                    self.person(n, "closed")
                got = self.join(n)
                self.assertIs(got["joined"], False)
                self.assertNotEqual(self.notes(n).get(QUEUE), "open")   # nothing left there that holds it
                self.assertEqual(common.issue_shared(self.issue(n)), why in ("no note", "closed"))
        self.login = "acct-machine"

    def test_s36_a_join_that_cannot_be_told_is_asked_once_more(self):
        for lands, reads in ((True, True), (False, True), (True, False)):
            with self.subTest(lands=lands, reads=reads):
                self.reset()
                n, sent = self.open(STEP, HELM), []

                def before(method, path, n=n, sent=sent, lands=lands):
                    if path.startswith("/repos/%s/issues/%d/comments" % (REPO, n)) and (sent or method == "POST"):
                        if not sent and lands:
                            raw_api("POST", "/repos/%s/issues/%d/comments" % (REPO, n), {"body": "joins\n\n" + self.sent[-1]}, self.login)
                        sent.append(1)
                        return self.lost(method, path)
                    return None
                real = ask.gh_api
                self.sent = []

                def api(method, path, body=None, real=real):
                    if method == "POST" and path.endswith("/comments"):
                        self.sent.append(body["body"])
                    return real(method, path, body)
                ask.gh_api = api
                self.before = before
                got = self.join(n)
                self.assertIsNone(got["joined"])
                self.assertTrue(got["owed"])
                if reads:
                    self.before = lambda method, path: None
                real_before, self.before = self.before, lambda method, path, f=self.before: \
                    (0, None, "gh: HTTP 502") if path.endswith("/labels") else f(method, path)   # the label is on: not asked again
                again = self.join(n, owed=got["owed"], again=True)
                self.before = real_before
                self.assertIs(again["joined"], reads)
                if reads:   # looked up by its marker: one note, whether or not the first landed
                    self.assertEqual([common.subject_of(c["body"])["writer"] for c in self.issue(n)["comments"]], [QUEUE])

    def test_s36_a_refused_join_keeps_the_marker_still_owed(self):
        n = self.open(STEP, HELM)
        mark = {"state": "open", "after": 0, "event": 5, "by": "acct-machine", "asked": 1, "sure": True, "fresh": False}
        self.before = lambda method, path: (403, None, "HTTP 403") if method == "POST" and path.endswith("/comments") else None
        for owed, want in ((None, None), (common.note_later(REPO, n, dict(CARD, writer=QUEUE, state="open"), "x", {"mark": mark}), 5)):
            got = self.join(n, owed=owed)
            self.assertEqual((got["joined"], (got["owed"] or {}).get("mark", {}).get("event")), (False, want))

    def test_s36_an_issue_opened_in_the_pass_is_joined_in_it(self):
        seen = {}
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC, seen), (None, None))
        n = self.open(STEP, HELM)
        common.topic_opened(seen, dict(STEP, writer=HELM), n, "t")
        self.assertEqual((common.topic_issue(ask.gh_api, REPO, TOPIC, seen), seen["info"][n]), ((n, None), {"title": "t", "shared": False}))
        common.topic_opened(seen, STEP, 99, "names no writer")
        self.assertEqual(common.topic_issue(ask.gh_api, REPO, TOPIC, seen), (n, None))


class Settles(Case):
    def test_one_writer_clears_and_comes_back(self):
        n = self.open(STEP, HELM)
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["verdict"], got["state"], got["posted"], got["owed"]), ("stand", "closed", True, None))
        got = self.say(n, HELM, "open")
        self.assertEqual((got["verdict"], got["state"], got["owed"]), ("stand", "open", None))
        self.assertEqual(self.say(n, HELM, "cleared")["state"], "closed")
        self.assertEqual([e["event"] for e in self.issue(n)["events"]], ["closed", "reopened", "closed"])

    def test_two_helm_writers_on_one_branch(self):
        n = self.open(STEP, HELM)
        self.assertEqual(self.say(n, HELM_B, "open")["state"], "open")
        self.assertEqual(self.say(n, HELM, "cleared")["state"], "open")
        self.assertEqual(self.say(n, HELM_B, "cleared")["state"], "closed")

    def test_a_body_that_names_no_writer_holds_the_issue(self):
        n = self.open(STEP)
        self.assertEqual(self.say(n, HELM, "cleared")["state"], "open")

    def test_an_untrusted_note_and_marker_are_ignored(self):
        n = self.open(STEP, HELM)
        self.login = "acct-stranger"
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["verdict"], self.issue(n)["state"]), ("owed", "open"))
        for _ in range(2):   # never "posted": the caller opens its own issue
            self.assertIs(got["posted"], False)
            got = common.note_owed(ask.gh_api, REPO, n, got["owed"], ask)
        self.assertEqual(len(self.issue(n)["comments"]), 1)
        self.login = "acct-machine"
        self.person(n, "closed")
        raw_api("POST", "/repos/%s/issues/%d/comments" % (REPO, n), {"body": "<!-- regatta-settle: closed 1 -->"}, "acct-stranger")
        self.assertEqual(self.say(n, HELM, "open")["verdict"], "closed-under-me")

    def test_a_laptop_writer_under_the_owners_login_counts(self):
        n = self.open(STEP, HELM)
        self.login = "acct-owner"
        self.assertEqual(self.say(n, QUEUE, "open", CARD)["state"], "open")
        self.login = "acct-machine"
        self.assertEqual(self.say(n, HELM, "cleared")["state"], "open")
        self.login = "acct-owner"
        self.assertEqual(self.say(n, QUEUE, "cleared", CARD)["state"], "closed")

    def test_a_persons_close_stands_and_the_writer_goes_on_alone(self):   # row 6, and S33's `duplicate`
        n = self.open(STEP, HELM)
        self.person(n, "closed")
        got = self.say(n, HELM, "open")
        self.assertEqual((got["verdict"], got["state"], got["owed"]), ("closed-under-me", "closed", None))
        self.assertEqual(self.notes(n), {HELM: "cleared"})
        n = self.open(STEP, HELM)
        self.say(n, HELM, "cleared")
        self.person(n, "open")
        self.person(n, "closed")   # settle's own close is no longer the newest
        self.assertEqual(self.say(n, HELM, "open")["verdict"], "closed-under-me")
        self.assertEqual(self.issue(n)["state"], "closed")

    def test_a_persons_reopen_stands(self):   # row 6
        n = self.open(STEP, HELM)
        self.say(n, HELM, "cleared")
        self.person(n, "open")
        for state in ("cleared", "open", "cleared"):
            self.assertEqual((self.say(n, HELM, state)["verdict"], self.issue(n)["state"]), ("stand", "open"))

    def test_a_failed_close_then_a_persons_close(self):
        n = self.open(STEP, HELM)
        self.before = lambda method, path: (0, None, "HTTP 502") if method == "PATCH" else None
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["verdict"], got["owed"]["mark"], self.issue(n)["state"]), ("owed", None, "open"))
        self.assertIn("settle owed on #%d" % n, got["why"])
        self.before = lambda method, path: None
        self.assertEqual(self.finish(n, json.loads(json.dumps(got)))["state"], "closed")   # never made: made now
        self.assertEqual([e["actor"]["login"] for e in self.issue(n)["events"]], ["acct-machine"])
        self.reset()
        n = self.open(STEP, HELM)
        self.before = lambda method, path: (0, None, "HTTP 502") if method == "PATCH" else None
        got = self.say(n, HELM, "cleared")
        self.before = lambda method, path: None
        self.person(n, "closed")
        self.assertEqual(self.finish(n, got)["state"], "closed")
        self.assertEqual(self.say(n, HELM, "open")["verdict"], "closed-under-me")
        self.assertEqual(self.issue(n)["state"], "closed")

    def test_a_persons_change_is_never_marked_as_ours(self):
        """The person acts in the change's window: every call works, or the change and the read of its event fail."""
        for state, other in (("cleared", "closed"), ("open", "open")):
            for outage in (False, True):
                with self.subTest(state=state, outage=outage):
                    self.reset()
                    self.before = lambda method, path: None
                    n = self.open(STEP, HELM)
                    if state == "open":
                        self.say(n, HELM, "cleared")
                    hit = []

                    def hand(method, path):
                        if method == "PATCH":
                            hit.append(1)
                            if not outage:
                                self.person(n, other)
                        return self.lost(method, path) if hit and outage else None
                    self.before = hand
                    got = self.say(n, HELM, state)
                    self.before = lambda method, path: None
                    if outage:
                        self.person(n, other)
                    self.finish(n, got)
                    self.assertEqual(self.issue(n)["events"][-1]["actor"]["login"], "acct-owner")
                    back = self.say(n, HELM, "open" if state == "cleared" else "cleared")
                    self.assertEqual((back["verdict"], self.issue(n)["state"]),
                                     ("closed-under-me", "closed") if state == "cleared" else ("stand", "open"))

    def test_a_host_that_comments_as_the_machine_and_closes_as_the_owner(self):
        self.usual = "acct-owner"
        n = self.open(STEP, HELM)
        self.assertEqual(self.say(n, HELM, "cleared")["state"], "closed")
        self.assertEqual((self.issue(n)["events"][0]["actor"]["login"], self.issue(n)["comments"][-1]["user"]["login"]),
                         ("acct-owner", "acct-machine"))
        self.assertEqual(self.say(n, HELM, "open")["state"], "open")

    def test_a_host_whose_changes_go_out_as_a_third_login(self):
        self.usual = "acct-third"
        n = self.open(STEP, HELM)
        self.assertEqual(self.say(n, HELM, "cleared")["state"], "closed")
        self.assertEqual(self.say(n, HELM, "open")["state"], "open")

    def test_its_own_close_is_not_judged_before_its_event_is_read(self):
        """The reads after the close fail, and so does the next pass's first: the close is still the writer's own."""
        n = self.open(STEP, HELM)
        self.before = lambda method, path: self.lost(method, path) \
            if "/events" in path and self.issue(n)["state"] == "closed" else None
        got = self.say(n, HELM, "cleared")
        blips = []

        def once(method, path):
            if "/events" in path and not blips:
                blips.append(1)
                return self.lost(method, path)
        self.before = once
        back = self.say(n, HELM, "open", owed=got["owed"])
        self.assertEqual((blips, back["verdict"], back["state"], back["owed"]), ([1], "stand", "open", None))

    def test_a_change_never_made_claims_no_later_one_of_its_own_login(self):
        """A close or a reopen fails; the owner, on the token the changes go out by, or a sweep on the machine's makes the
        same change later, at once unless the read after the failure fails too; what the writer says next does not undo it."""
        for state, other in (("cleared", "closed"), ("open", "open")):
            for usual in ("acct-owner", "acct-machine"):
                for code, blind, later in (("403", False, 0), ("403", True, 0), ("502", False, 0), ("502", True, 600)):
                    with self.subTest(state=state, usual=usual, code=code, blind=blind):
                        self.reset()
                        self.before, self.usual = (lambda method, path: None), usual
                        n = self.open(STEP, HELM)
                        if state == "open":
                            self.say(n, HELM, "cleared")
                        asked = []

                        def fail(method, path):
                            asked.append(method)
                            if method == "PATCH" or blind and "PATCH" in asked:
                                return 0, None, "gh: no (HTTP %s)" % code
                        self.before = fail
                        got = self.say(n, HELM, state)
                        self.assertEqual((got["verdict"], bool(got["owed"]["mark"])), ("owed", blind and code != "403"))
                        self.before = lambda method, path: None
                        self.at(later)
                        self.person(n, other, usual)
                        self.finish(n, got)
                        self.say(n, HELM, "open" if state == "cleared" else "cleared")
                        self.assertEqual(self.issue(n)["state"], other)

    def test_a_change_never_made_nor_read_is_made_next_pass(self):
        n, hit = self.open(STEP, HELM), []

        def outage(method, path):
            if method == "PATCH" or hit:
                hit.append(1)
                return self.lost(method, path)
        self.before = outage
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["owed"]["mark"]["sure"], self.issue(n)["state"]), (False, "open"))
        self.before = lambda method, path: None
        self.assertEqual(self.finish(n, got)["state"], "closed")

    def test_its_own_close_is_known_though_its_marker_is_not_read(self):
        """The queue joins just before the close; the close's marker is not listed yet, or went out as a login that does
        not count: the writer still reopens (row 1)."""
        for hidden in (True, False):
            with self.subTest(hidden=hidden):
                self.reset()
                self.login, self.before = "acct-machine", lambda method, path: None
                n, hit = self.open(STEP, HELM), []

                def hand(method, path):
                    if method == "PATCH" and not hit:
                        hit.append(1)
                        self.assertEqual(self.say(n, QUEUE, "open", CARD)["state"], "open")
                        hit.append(2)
                    elif len(hit) == 2 and method == "POST" and not hidden:
                        self.login = "acct-third"
                    elif len(hit) == 2 and hidden and method == "GET" and "/comments" in path:
                        rows = raw_api(method, path, None, self.login)[1]
                        return 200, [c for c in rows if "regatta-settle" not in c["body"]], None
                self.before = hand
                got = self.say(n, HELM, "cleared")
                self.assertEqual((got["verdict"], self.issue(n)["state"]), ("stand", "open"))

    def test_a_mark_taken_up_later_names_the_first_event(self):
        """The close is answered and the read of its event fails; its own login then reopens and closes by hand."""
        for again in ("owed", "note"):
            with self.subTest(again=again):
                self.reset()
                self.before = lambda method, path: None
                n = self.open(STEP, HELM)
                self.before = lambda method, path: self.lost(method, path) \
                    if "/events" in path and self.issue(n)["state"] == "closed" else None
                got = self.say(n, HELM, "cleared")
                self.before = lambda method, path: None
                self.person(n, "open", "acct-machine")
                self.person(n, "closed", "acct-machine")
                if again == "owed":
                    self.finish(n, got)
                back = self.say(n, HELM, "open", owed=got["owed"] if again == "note" else None)
                self.assertEqual((back["verdict"], self.issue(n)["state"]), ("closed-under-me", "closed"))

    def test_whose_token_unread_changes_nothing(self):
        n = self.open(STEP, HELM)
        self.before = lambda method, path: (0, None, "HTTP 403") if path == "/user" else None
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["verdict"], self.issue(n)["state"], self.issue(n).get("events")), ("owed", "open", None))
        self.before = lambda method, path: None
        self.assertEqual(self.finish(n, got)["state"], "closed")

    def test_a_close_and_a_reopen_between_a_read_and_its_change(self):
        """Three writers: B closes and the queue reopens after A's read; A's close is the one A marks, also where the
        first read of the events after it fails."""
        for blip in (False, True):
            with self.subTest(blip=blip):
                self.reset()
                self.before = lambda method, path: None
                self.three(blip)

    def three(self, blip):
        n = self.open(STEP, HELM)
        self.say(n, HELM_B, "open")
        got = []

        def hand(method, path):
            if method == "PATCH" and not got:
                got.append(1)
                got.append(self.say(n, HELM_B, "cleared"))
                got.append(self.say(n, QUEUE, "open", CARD))
            elif len(got) == 3 and blip and "/events" in path:
                got.append("blip")
                return self.lost(method, path)
        raw_api("POST", "/repos/%s/issues/%d/comments" % (REPO, n),
                {"body": common.subject_mark(dict(STEP, writer=HELM_B, state="cleared"))}, "acct-machine")
        self.before = hand
        last = self.say(n, HELM, "cleared")
        self.assertEqual([got[1]["state"], got[2]["state"], last["state"], last["owed"]], ["closed", "open", "open", None])
        self.assertEqual((self.issue(n)["state"], self.notes(n)[QUEUE]), ("open", "open"))

    def test_an_owed_is_its_own_issues(self):
        n, m = self.open(STEP, HELM), self.open(STEP, HELM)
        self.person(n, "closed")
        posts = []

        def second(method, path):   # the note posts, the one that clears it does not
            if method == "POST":
                posts.append(1)
                return self.lost(method, path) if len(posts) > 1 else None
        self.before = second
        got = self.say(n, HELM, "open")
        self.assertEqual((got["verdict"], got["owed"]["number"]), ("closed-under-me", n))
        self.before = lambda method, path: None
        self.assertEqual(common.note_owed(ask.gh_api, REPO, m, got["owed"], ask)["verdict"], "refused")
        self.assertEqual(self.say(m, HELM, "cleared", owed=got["owed"])["verdict"], "refused")
        self.assertEqual((self.issue(m)["state"], self.issue(m)["comments"]), ("open", []))
        self.finish(n, got)
        self.assertEqual(self.notes(n), {HELM: "cleared"})

    def test_an_empty_state_is_open(self):
        for state in (None, ""):
            n = self.open(STEP, HELM)
            self.person(n, "closed")
            self.assertEqual(self.say(n, HELM, state)["verdict"], "closed-under-me")
            self.assertEqual(self.notes(n), {HELM: "cleared"})

    def test_a_change_whose_reply_or_marker_is_lost_is_marked_next_pass(self):
        def patch_lost(method, path):
            if method == "PATCH":
                raw_api("PATCH", path, {"state": "closed"}, self.login)
                return self.lost(method, path)

        def marker_lost(method, path):   # the note posts, the close's marker does not
            if method == "POST" and self.issue(n)["state"] == "closed":
                return self.lost(method, path)

        def events_lost(method, path):   # nor is the event it would name read
            if "/events" in path and self.issue(n)["state"] == "closed":
                return self.lost(method, path)

        def patch_lost_and_late(method, path):   # and the event list lags: it lists nothing yet
            if method == "PATCH":
                late.append(1)
                return patch_lost(method, path)
            return (200, [], None) if late and "/events" in path else None
        late = []
        for hand in (patch_lost, marker_lost, events_lost, patch_lost_and_late):
            with self.subTest(hand=hand.__name__):
                self.reset()
                self.before = lambda method, path: None
                n = self.open(STEP, HELM)
                self.before = hand
                got = self.say(n, HELM, "cleared")
                self.assertEqual(self.issue(n)["state"], "closed")
                self.assertTrue(got["owed"], got)
                self.before = lambda method, path: None
                self.assertEqual(self.finish(n, got)["state"], "closed")
                self.assertEqual(self.say(n, QUEUE, "open", CARD)["state"], "open")   # settle's close, so it reopens
                self.assertEqual(sum("said" in c["body"] for c in self.issue(n)["comments"]), 2)

    def test_the_next_note_carries_the_last_ones_marker(self):
        n = self.open(STEP, HELM)
        self.before = lambda method, path: (0, None, "HTTP 502") if method == "POST" and self.issue(n)["state"] == "closed" else None
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["verdict"], got["state"], got["owed"]["mark"]["event"]), ("stand", "closed", 1))
        self.before = lambda method, path: None
        self.assertEqual(self.say(n, HELM, "open", owed=got["owed"])["state"], "open")

    def test_a_lost_note_is_found_by_its_marker(self):   # row 4
        n = self.open(STEP, HELM)
        blind = []

        def lost(method, path):
            if method == "POST":
                raw_api("POST", path, {"body": posted[0]}, self.login)
                blind.append(1)
                return self.lost(method, path)
            return self.lost(method, path) if unread and blind and "/comments" in path else None
        posted, real = [], ask.gh_api
        ask.gh_api = lambda method, path, body=None: (posted.append(body["body"]) if method == "POST" else None, real(method, path, body))[1]
        for unread, want in ((False, ("stand", True)), (True, ("owed", None))):
            blind.clear()
            posted.clear()
            self.before = lost
            got = self.say(n, QUEUE, "open", CARD)
            self.assertEqual((got["verdict"], got["posted"]), want)
        self.before = lambda method, path: None
        before = len(self.issue(n)["comments"])
        self.assertEqual(self.finish(n, got)["posted"], True)
        self.assertEqual(len(self.issue(n)["comments"]), before)   # joined, never posted twice
        self.before = lambda method, path: (0, None, "HTTP 502") if method == "POST" else None
        self.assertIs(self.say(n, QUEUE, "open", CARD)["posted"], False)   # not there: the caller opens its own

    def test_a_read_after_a_note_fails(self):   # row 5
        for what in ("/events", "/comments", "issue"):
            with self.subTest(what=what):
                self.reset()
                self.before = lambda method, path: None
                n = self.open(STEP, HELM)
                mine = []

                def fail(method, path):
                    if method == "POST":
                        mine.append(1)
                    elif mine and (path.endswith("/issues/%d" % n) if what == "issue" else what in path):
                        return self.lost(method, path)
                self.before = fail
                got = self.say(n, HELM, "cleared")
                self.assertEqual((got["verdict"], got["posted"], self.issue(n)["state"]), ("owed", True, "open"))
                self.assertIn("settle owed on #%d" % n, got["why"])
                self.before = lambda method, path: None
                self.assertEqual(self.finish(n, got)["state"], "closed")
                self.assertEqual(sum("said" in c["body"] for c in self.issue(n)["comments"]), 1)

    def test_a_torn_registry_settles_nothing(self):
        n = self.open(STEP, HELM)
        put(REG, "{torn")
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["verdict"], self.issue(n)["state"]), ("owed", "open"))
        put(REG, json.dumps({"machine_account": "acct-machine", "repos": {}}))
        self.assertEqual(self.finish(n, got)["state"], "closed")

    def test_a_source_that_names_no_login_settles_nothing(self):
        n = self.open(STEP, HELM)
        self.login = "acct-owner"
        self.say(n, QUEUE, "open", CARD)
        self.login = "acct-machine"
        put(os.path.join(CFG, "helm", "mention"), "the owner\n")
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["verdict"], self.issue(n)["state"]), ("owed", "open"))
        self.assertIn("names no login", got["why"])
        put(os.path.join(CFG, "helm", "mention"), "@acct-owner\n")
        put(REG, json.dumps({"machine_account": ["acct-machine"], "repos": {}}))
        self.assertIn("is no login", common.note_owed(ask.gh_api, REPO, n, got["owed"], ask)["why"])
        self.assertEqual(self.issue(n)["state"], "open")

    def test_a_note_without_a_writer_and_a_spoilt_owed_are_refused(self):
        n = self.open(STEP, HELM)
        self.assertEqual(common.note(ask.gh_api, REPO, n, STEP, "x", ask)["verdict"], "refused")
        for bad in (None, {}, [], {"repo": REPO, "number": n, "subject": STEP, "text": "", "op": "note-1", "posted": None, "mark": None}):
            self.assertEqual(common.note_owed(ask.gh_api, REPO, n, bad, ask)["verdict"], "refused")
        mark = {"state": "closed", "after": 0, "event": None, "by": "acct-machine", "sure": True, "asked": 0, "fresh": False}
        good = {"repo": REPO, "number": n, "subject": dict(STEP, writer=HELM, state="open"), "text": "", "op": "note-1",
                "posted": None, "mark": mark}
        self.assertTrue(common.owed_reads(good))
        spoilt = [[1], "x", dict(good, subject=dict(STEP, writer=HELM)), dict(good, mark={"state": "closed"}), dict(good, mark=[1])]
        for bad in spoilt + [dict(good, mark={k: v for k, v in mark.items() if k != gone}) for gone in mark]:
            self.assertEqual(common.note_owed(ask.gh_api, REPO, n, bad, ask)["verdict"], "refused", bad)
            got = self.say(n, HELM, "open", owed=bad)
            self.assertEqual((got["verdict"], got["posted"], got["owed"]), ("refused", False, None), bad)
        self.assertEqual(self.issue(n)["comments"], [])

    def test_a_spoilt_value_in_an_owed_is_refused(self):
        n = self.open(STEP, HELM)
        mark = {"state": "closed", "after": 0, "event": None, "by": "acct-machine", "sure": True, "asked": 0, "fresh": False}
        good = {"repo": REPO, "number": n, "subject": dict(STEP, writer=HELM, state="open"), "text": "", "op": "note-1",
                "posted": None, "mark": mark}
        for bad in (dict(good, posted="7"), dict(good, op=None), dict(good, text=None), dict(good, number=str(n)),
                    dict(good, mark=dict(mark, after=None)), dict(good, mark=dict(mark, event="3")),
                    dict(good, mark=dict(mark, state="shut"))):
            self.assertEqual(common.note_owed(ask.gh_api, REPO, n, bad, ask)["why"], "what was owed does not read", bad)

    def test_an_edited_body_still_holds_the_issue(self):
        for edit in (lambda b: "a person's words", lambda b: b + " and more", lambda b: b + "\n" + b):
            self.reset()
            n = self.open(STEP, HELM)
            self.say(n, QUEUE, "open", CARD)
            with open(os.environ["GH_STUB_STATE"], encoding="utf-8") as f:
                st = json.load(f)
            st["issues"][str(n)]["body"] = edit(st["issues"][str(n)]["body"])
            put(os.environ["GH_STUB_STATE"], json.dumps(st))
            got = self.say(n, QUEUE, "cleared", CARD)
            self.assertEqual((got["verdict"], got["state"]), ("stand", "open"))
            self.assertEqual(self.notes(n), {"": "open", QUEUE: "cleared"})

    def test_a_note_not_listed_yet_is_posted_once_and_a_deleted_one_again(self):
        n = self.open(STEP, HELM)
        self.before = self.lagging(n, lambda: 0, 99)
        got = self.say(n, HELM, "cleared")
        for _ in range(3):
            self.assertEqual((got["verdict"], got["posted"]), ("owed", True))
            got = common.note_owed(ask.gh_api, REPO, n, got["owed"], ask)
        self.assertEqual(len(self.issue(n)["comments"]), 1)
        with open(os.environ["GH_STUB_STATE"], encoding="utf-8") as f:
            st = json.load(f)
        st["issues"][str(n)]["comments"] = []
        put(os.environ["GH_STUB_STATE"], json.dumps(st))
        self.before = lambda method, path: None
        got = common.note_owed(ask.gh_api, REPO, n, got["owed"], ask)
        self.assertEqual((got["verdict"], got["posted"]), ("owed", None))
        self.assertEqual(self.finish(n, got)["state"], "closed")
        self.assertEqual(self.notes(n), {HELM: "cleared"})

    def test_once_says_a_state_once_and_settles_by_the_note_there(self):   # S35: a pass that reaches one proof again
        def once(state, writer=HELM):
            return common.note(ask.gh_api, REPO, n, dict(STEP, writer=writer, state=state), "said", ask, once=True)
        n = self.open(STEP, HELM)
        got = once("cleared")
        self.assertEqual((got["verdict"], got["state"], got["already"]), ("stand", "closed", False))
        said = len(self.issue(n)["comments"])
        got = once("cleared")
        self.assertEqual((got["verdict"], got["state"], got["already"], len(self.issue(n)["comments"])), ("stand", "closed", True, said))
        self.person(n, "open")
        got = once("cleared")
        self.assertEqual((got["state"], got["already"], len(self.issue(n)["comments"])), ("open", True, said))
        self.assertFalse(once("open")["already"])   # another state is news
        self.assertFalse(once("cleared")["already"])

    def test_once_finishes_a_close_whose_run_was_killed_after_its_note(self):
        n = self.open(STEP, HELM)
        self.assertIsNone(raw_api("POST", "/repos/%s/issues/%d/comments" % (REPO, n), {
            "body": "said\n\n" + common.subject_mark(dict(STEP, writer=HELM, state="cleared"))}, "acct-machine")[2])
        got = common.note(ask.gh_api, REPO, n, dict(STEP, writer=HELM, state="cleared"), "said", ask, once=True)
        self.assertEqual((got["state"], got["already"], self.issue(n)["state"]), ("closed", True, "closed"))

    def test_once_posts_nothing_on_an_issue_it_could_not_read(self):
        def once(owed=None):
            return common.note(ask.gh_api, REPO, n, dict(STEP, writer=HELM, state="cleared"), "said", ask, owed=owed, once=True)
        n = self.open(STEP, HELM)
        for tail in ("/issues/%d" % n, "/comments"):
            self.before = lambda method, path, tail=tail: (0, None, "HTTP 502") if method == "GET" and path.partition("?")[0].endswith(tail) else None
            got = once()
            self.assertEqual((got["verdict"], got["posted"], self.issue(n)["comments"]), ("owed", False, []))
        self.before = lambda method, path: None
        self.assertEqual(self.finish(n, got)["state"], "closed")   # what it left owed is the whole note
        self.assertEqual(self.notes(n), {HELM: "cleared"})
        # and the marker an earlier call left owed is handed on, never lost
        n, posts = self.open(STEP, HELM), []
        self.before = lambda method, path: self.lost(method, path) if method == "POST" and (posts.append(1) or len(posts) > 1) else None
        left = once()["owed"]
        self.assertEqual((left["mark"]["state"], self.issue(n)["state"]), ("closed", "closed"))
        self.before = lambda method, path: (0, None, "HTTP 502") if method == "GET" else None
        self.assertEqual(once(owed=left)["owed"]["mark"], dict(left["mark"], fresh=False))

    def test_once_keeps_a_note_known_to_be_out_through_a_read_that_fails(self):
        def say(state, owed=None):
            return common.note(ask.gh_api, REPO, n, dict(STEP, writer=HELM, state=state), "said", ask, owed=owed, once=True)
        n = self.open(STEP, HELM)
        self.before = lambda method, path: (0, None, "HTTP 502") if method == "PATCH" else None
        left = say("cleared")["owed"]
        self.assertTrue(left["posted"])
        self.before = lambda method, path: (0, None, "HTTP 502") if method == "GET" else None
        got = say("cleared", left)
        self.assertEqual((got["verdict"], got["posted"], got["already"], got["owed"]["posted"], got["owed"]["op"]),
                         ("owed", True, True, left["posted"], left["op"]))
        got = say("open", left)   # the other word was never said
        self.assertEqual((got["posted"], got["already"], got["owed"]["posted"]), (False, False, None))

    def test_what_a_run_would_owe_is_saved_before_each_change(self):
        class Killed(BaseException):
            pass

        def killed(method, path, body=None):
            got = self.api(method, path, body)
            if method == "PATCH":
                raise Killed()
            return got
        n, kept = self.open(STEP, HELM), []
        for state in ("closed", "open"):
            says = dict(STEP, writer=HELM, state="cleared" if state == "closed" else "open")
            with self.assertRaises(Killed):
                common.note(killed, REPO, n, says, "said", ask, save=lambda d: kept.append(json.loads(json.dumps(d))))
            self.assertEqual((self.issue(n)["state"], kept[-1]["mark"]["state"]), (state, state))
            got = common.note_owed(ask.gh_api, REPO, n, kept[-1], ask)
            self.assertEqual((got["verdict"], got["state"], got["owed"]), ("stand", state, None))
        self.assertEqual(self.say(n, HELM, "cleared")["state"], "closed")   # the reopen was its own, not a person's
        n = self.open(STEP, HELM)   # saved, and never made: the next pass makes it
        with self.assertRaises(Killed):
            common.note(lambda m, p, b=None: self.stopped(Killed, m) or self.api(m, p, b), REPO, n, dict(STEP, writer=HELM, state="cleared"),
                        "said", ask, save=kept.append)
        self.assertEqual(self.issue(n)["state"], "open")
        self.assertEqual(self.finish(n, {"owed": kept[-1], "verdict": "owed"})["state"], "closed")

    def stopped(self, killed, method):
        if method == "PATCH":
            raise killed()

    def test_a_writer_knows_before_it_posts_whether_its_notes_count(self):
        self.assertEqual(common.notes_count(ask.gh_api, REPO), (True, None))
        self.login = "acct-other"
        self.assertEqual(common.notes_count(ask.gh_api, REPO), (False, None))
        for no in ((0, None, "HTTP 403"), (200, {}, None), (200, [], None)):
            self.assertIsNone(common.notes_count(lambda m, p, b=None, no=no: no, REPO)[0])
        words = "Resource not accessible by integration"
        for data, why, count in ((None, "gh: %s (HTTP 403)" % words, False), ({"message": words}, "HTTP 403", False),   # no user of its own
                                 (None, "gh: You have exceeded a secondary rate limit (HTTP 403)", None),
                                 ({"message": "API rate limit exceeded"}, "HTTP 403", None), (None, "HTTP 403", None)):
            with self.subTest(data=data, why=why):
                app = lambda m, p, b=None, data=data, why=why: (0, data, why) if p == "/user" else (200, {}, None)
                self.assertIs(common.notes_count(app, REPO)[0], count)
                self.assertIsNone(common.notes_count(app, None)[0])
        put(os.path.join(CFG, "helm", "mention"), "@org/team\n")
        self.assertEqual(common.notes_count(ask.gh_api, REPO), (False, None))
        put(REG, "{")   # torn for now is no answer
        self.assertEqual(common.notes_count(ask.gh_api, REPO), (None, "the registry does not read"))

    def test_a_line_that_names_no_writer_is_its_cards_own_where_it_says_the_same_thing(self):
        card = {"kind": "queue", "store": "fleet", "qid": "fleet:a--b", "repo": "org/a", "branch": "b"}
        who = common.note_writer("queue", "fleet:a--b", "b")
        filed = dict(card, writer=who)
        self.assertEqual(common.line_writer(dict(card, job_id="j2", tip="a" * 40), filed), who)
        self.assertEqual(common.line_writer(dict(card, writer=HELM), filed), HELM)
        for d, f in ((dict(card, branch="c"), filed), (dict(card, qid="fleet:a--c"), filed), (card, dict(card, writer=HELM)),
                     (card, card), (card, None), (dict(STEP), dict(STEP, writer=HELM))):   # which yard's row a step's is, it does not say
            self.assertEqual(common.line_writer(d, f), "")
        n = self.open(card, who)
        ask.issue_comment(REPO, n, "Again on old\n\n" + common.subject_mark(card))
        self.assertEqual(self.say(n, who, "cleared", subject=card)["state"], "closed")

    def test_an_issue_that_is_gone_is_told_from_access_lost(self):
        api = lambda status, why: lambda method, path: (status, {}, why)
        self.assertTrue(common.note_gone(api(0, "down"), REPO, "gh: Gone (HTTP 410)"))
        self.assertTrue(common.note_gone(api(200, None), REPO, "gh: Not Found (HTTP 404)"))
        self.assertFalse(common.note_gone(api(0, "HTTP 404"), REPO, "gh: Not Found (HTTP 404)"))
        for why in (None, "", "HTTP 502", "HTTP 4100"):
            self.assertFalse(common.note_gone(api(200, None), REPO, why))

    def test_a_filing_names_no_writer_only_where_no_login_can_ever_count(self):
        self.assertEqual(common.filing_writer("queue", "q", "b"), "queue|q|b")
        put(REG, json.dumps({"repos": {}}))
        for mention, named in (("@acct-owner\n", True), ("", False), ("@org/team\n", False)):
            put(os.path.join(CFG, "helm", "mention"), mention)
            self.assertEqual(bool(common.filing_writer("queue", "q", "b")), named, mention)
        put(REG, "{")   # torn for now: a line without its writer would hold a shared issue for good
        self.assertEqual(common.filing_writer("queue", "q", "b"), "queue|q|b")

    def test_a_team_is_no_login(self):
        self.assertIsNone(common.owner_login("@org/oncall"))
        self.assertEqual(common.owner_login("@org/oncall @Acct-Owner"), "acct-owner")
        put(os.path.join(CFG, "helm", "mention"), "@org/oncall\n")
        n = self.open(STEP, HELM)
        got = self.say(n, HELM, "cleared")
        self.assertEqual((got["verdict"], self.issue(n)["state"]), ("owed", "open"))

    def lagging(self, n, cut, reads):
        """The next READS comment lists stop at the comment id CUT() answers (None: nothing is cut yet)."""
        left = [reads]

        def before(method, path):
            if method == "GET" and "/comments?" in path and cut() is not None and left[0]:
                left[0] -= 1
                return 200, [r for r in raw_api(method, path, None, self.login)[1] if r["id"] <= cut()], None
        return before

    def test_a_comment_list_that_lags_never_closes_over_a_live_note(self):
        for reads in (1, 2, 3, 99):
            for came_back in (False, True):   # the queue's note lands after Helm's, before or after Helm's own reopen
                self.reset()
                n, at = self.open(STEP, HELM), []
                if came_back:
                    self.say(n, HELM, "cleared")   # closed by settle: the queue's note has Helm reopen it
                lag = self.lagging(n, lambda: at[0] if at else None, reads)

                def before(method, path):
                    said = [c for c in self.issue(n)["comments"] if common.subject_of(c["body"])]
                    if not at and method == "GET" and path.endswith("/events?per_page=100&page=1") and len(said) == 1 + came_back:
                        raw_api("POST", "/repos/%s/issues/%d/comments" % (REPO, n),
                                {"body": common.subject_mark(dict(CARD, writer=QUEUE, state="open"))}, self.login)
                        if not came_back:
                            at.append(said[-1]["id"])
                    if came_back and not at and method == "PATCH":
                        at.append(said[1]["id"])   # both notes were read; from the reopen on the queue's is not listed
                    return lag(method, path)
                self.before = before
                got = self.say(n, HELM, "cleared")
                self.assertTrue(at, (reads, came_back))
                self.before = lambda method, path: None
                self.finish(n, got)
                self.assertEqual((self.issue(n)["state"], self.notes(n)[QUEUE]), ("open", "open"), (reads, came_back, got))


class Interleavings(Case):
    """Rows 1 to 3: two writers' notes, each stopped between any two of its GitHub calls."""

    def race(self, plan, acts):
        """Run ACTS (one function a writer) as two threads, one GitHub call at a time: PLAN is [(writer, calls)], each
        turn that many calls of that writer, then every writer to its end in turn. {writer: its answer}."""
        out, errs = {}, []
        gates = [threading.Semaphore(0) for _ in acts]
        back = threading.Semaphore(0)
        done = [False] * len(acts)
        me = threading.local()
        real = ask.gh_api

        def gated(method, path, body=None):
            back.release()
            gates[me.i].acquire()
            return real(method, path, body)

        def run(i):
            me.i = i
            gates[i].acquire()
            try:
                out[i] = acts[i]()
            except BaseException as e:   # cq: broad-except a thread's failure is the case's, raised below
                errs.append(e)
            done[i] = True
            back.release()

        def turn(i):
            gates[i].release()
            back.acquire()
        ask.gh_api = gated
        threads = [threading.Thread(target=run, args=(i,), daemon=True) for i in range(len(acts))]
        for t in threads:
            t.start()
        try:
            for i, calls in plan + [(i, 10 ** 6) for i in range(len(acts))]:
                while calls > 0 and not done[i]:
                    turn(i)
                    calls -= 1
        finally:
            ask.gh_api = real
        for t in threads:
            t.join(10)
        if errs:
            raise errs[0]
        return out

    def plans(self, before, acts):
        """Every order with one switch each way (A stops after any call, B after any, A ends, B ends), and seeded ones with
        more. A turn past a writer's end is its end, so A's calls alone, and the calls of both, bound the two counts."""
        alone, most = [], []
        for a in (0, 1):
            self.reset()
            n, calls = self.open(STEP, HELM), []
            before(n)
            self.before = lambda method, path: calls.append(path)
            acts[a](n)
            alone.append(len(calls))
            acts[1 - a](n)
            most.append(len(calls))
            self.before = lambda method, path: None
        both = [[(a, i), (1 - a, j)] for a in (0, 1) for i in range(alone[a] + 1) for j in range(1, most[a] - alone[a] + 6)]
        rng = random.Random(34)
        return both + [[(rng.randrange(2), rng.randrange(1, 6)) for _ in range(8)] for _ in range(100)]

    def every_order(self, before, acts, judge):
        met = set()
        for plan in self.plans(before, acts):
            self.reset()
            n = self.open(STEP, HELM)
            before(n)
            got = self.race(plan, [lambda a=a: a(n) for a in acts])
            got = {i: self.finish(n, g) for i, g in got.items()}
            with self.subTest(plan=plan):
                met.add(judge(n, got))
        return met

    def test_a_join_while_the_last_clear_closes(self):   # row 1
        def judge(n, got):
            state, notes = self.issue(n)["state"], self.notes(n)
            if got[1]["verdict"] == "closed-under-me":   # it read the close before its marker: alone, and nothing left held
                self.assertEqual((state, set(notes.values())), ("closed", {"cleared"}))
                return "alone"
            self.assertEqual((state, notes[QUEUE]), ("open", "open"))
            return "joined"
        met = self.every_order(lambda n: None, [lambda n: self.say(n, HELM, "cleared"),
                                                lambda n: self.say(n, QUEUE, "open", CARD)], judge)
        self.assertEqual(met, {"alone", "joined"})

    def test_a_back_races_a_clear(self):   # row 2
        def before(n):
            self.say(n, QUEUE, "open", CARD)
            self.say(n, HELM, "cleared")

        def judge(n, got):
            state, notes = self.issue(n)["state"], self.notes(n)
            if got[0]["verdict"] == "closed-under-me":
                self.assertEqual((state, set(notes.values())), ("closed", {"cleared"}))
                return "alone"
            self.assertEqual((state, notes), ("open", {HELM: "open", QUEUE: "cleared"}))
            return "back"
        met = self.every_order(before, [lambda n: self.say(n, HELM, "open"),
                                        lambda n: self.say(n, QUEUE, "cleared", CARD)], judge)
        self.assertEqual(met, {"alone", "back"})

    def test_both_clear_at_once(self):   # row 3
        def judge(n, got):
            self.assertEqual((self.issue(n)["state"], set(self.notes(n).values())), ("closed", {"cleared"}))
            self.assertEqual({g["verdict"] for g in got.values()}, {"stand"})
            return self.say(n, HELM, "open")["state"]   # the close was settle's: it still reopens
        met = self.every_order(lambda n: self.say(n, QUEUE, "open", CARD),
                               [lambda n: self.say(n, HELM, "cleared"), lambda n: self.say(n, QUEUE, "cleared", CARD)], judge)
        self.assertEqual(met, {"open"})


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]] + sys.argv[1:], verbosity=1)
