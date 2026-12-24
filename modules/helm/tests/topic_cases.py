"""The tick's issues through the core's topic notes (issue-loop S35): `_escalate` on helm's own bin/ask, with the logbook
stub wharf-runs' suites use, run in this process so that a case can fail or act between any two GitHub calls."""
import atexit
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

T = Path(sys.argv.pop(1))
HERE = Path(__file__).resolve().parent
BIN = HERE.parent / "bin"
sys.path.insert(0, str(BIN))
sys.path.insert(0, str(HERE.parents[1] / "regatta/tests"))
import own_config
own_config.own(T, "test_stuck.sh")
REPO = "owner/logbook"
G = Path(tempfile.mkdtemp(dir=T, prefix="topic-"))
atexit.register(shutil.rmtree, str(G), True)
os.environ.update(GH_STUB_REPO=REPO, GH_STUB_STATE=str(G / "gh.json"), GH_STUB_CALLS=str(G / "calls"), ASK_GH_WRITE_GAP="0")
import helmlib
import stalls_tick as tick
import surfaces

common = tick.common
ask = tick.ask_mod()
stub = common.load_source("gh_issues_stub", str(HERE.parents[1] / "wharf-runs/tests/gh_issues_stub.py"))
BR = "claude/testhost/2026-12-20-work"
QUEUE = common.note_writer("queue", "fleet:app--work", BR)
GONE = (0, None, "gh: Gone (HTTP 410)")
DOWN = (0, None, "gh: HTTP 502")


def raw(method, path, body, login):
    out, err = io.StringIO(), io.StringIO()
    os.environ["GH_STUB_LOGIN"] = login
    with patch.object(sys, "stdin", io.StringIO(json.dumps(body) if body else "")), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        try:
            stub.main(["api", "--method", method, path, "--input", "-"])
        except SystemExit:
            return 0, None, err.getvalue().strip()
    return 200, json.loads(out.getvalue()), None


READ = {"hosts": [], "launches": False, "orca": False, "skippers": False, "canary": False, "queue": False}   # stalls.py's, all read


class Tick(unittest.TestCase):
    def setUp(self):
        for p in (tick.escalations_path(), tick.seen_path(), tick.rungs_path(), tick.notes_path()):
            p.unlink(missing_ok=True)
        (G / "gh.json").write_text(json.dumps({"issues": {}, "now": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))
        (G / "calls").write_text("")
        cfg = Path(os.environ["REGATTA_CONFIG"]) / "helm"
        self.mention = cfg / "mention"
        self.mention.write_text("@owner-login\n")
        (cfg / "logbook-repo").write_text(REPO + "\n")
        self.addCleanup((cfg / "logbook-repo").unlink, missing_ok=True)
        self.want, self.t, self.before = {}, time.time(), lambda method, path, body: None
        self.guarded = set()
        for p in (patch.object(tick, "wanted", side_effect=lambda *a, **k: (dict(self.want), {"ships": True, "plans": set(), "answered": set()})),
                  patch.object(ask, "gh_api", self.api), patch.object(helmlib, "guard_unread", return_value=False),
                  patch.object(helmlib, "guarded", side_effect=lambda repo, **k: repo in self.guarded),
                  patch.object(helmlib, "brake_refusal", return_value=None),
                  patch.object(surfaces, "snapshot", return_value=json.dumps({"notify": {"stall": [{"via": "github-issue", "after": "0m"}]}}))):
            p.start()
            self.addCleanup(p.stop)

    def api(self, method, path, body=None):
        return self.before(method, path, body) or raw(method, path, body, "machine-bot")

    def stall(self, cls="S1", key="k", **kw):
        k = ["testhost", "app", key]
        self.want[tick._k(["stall", "step", k])] = dict(
            {"kind": "stall", "key_kind": "step", "key": k, "class": cls, "rule": "r", "title": "stall on testhost: %s · %s" % (key, cls),
             "body": ["The run stopped."], "since": self.t - 4000, "after": 0, "ready": True, "ladder": "stall", "src": "runs",
             "stall": {"repo_path": "org/app", "branch": BR, "tip": "a" * 40}}, **kw)

    def run_pass(self, later=300, **res):
        self.t += later
        return tick._escalate(dict({"hosts": ["testhost"], "unread": dict(READ)}, **res), [], tick.Memory([]), self.t, False)

    def clear(self):
        """The stall gone, for as many passes as its close takes."""
        self.want.clear()
        return self.run_pass() + self.run_pass(later=tick.CLEAR_AFTER + 60)

    def issue(self, n):
        return json.loads((G / "gh.json").read_text())["issues"].get(str(n))

    def state(self, *numbers):
        return [self.issue(n)["state"] for n in numbers]

    def says(self, n, writer=None):
        """The states ISSUE's notes say, oldest first: WRITER's, or every one's."""
        got = [common.subject_of(c["body"]) for c in self.issue(n)["comments"]]
        return [d.get("state") for d in got if d and writer in (None, d.get("writer"))]

    def person(self, n, *states):
        for state in states:
            self.assertIsNone(raw("PATCH", "/repos/%s/issues/%d" % (REPO, n), {"state": state}, "owner-login")[2])

    def owed(self):
        return tick.road_state.Notes(ask, tick.notes_path()).read()

    def last(self):
        return [r for r in tick.read_escalations() if not r["ekey"].startswith("note:")][-1]

    def broken(self, method, tail, answer=DOWN, after=False, times=99):
        """The next TIMES calls of METHOD on a path ending TAIL answer ANSWER; AFTER: once GitHub did them."""
        left = [times]

        def before(m, path, body):
            if m != method or not path.partition("?")[0].endswith(tail) or not left[0]:
                return None
            left[0] -= 1
            if after:
                raw(m, path, body, "machine-bot")
            return answer
        self.before = before

    # ---- one writer: today's outcomes ----

    def test_a_stall_clears_comes_back_and_clears_on_its_one_issue(self):
        self.stall()
        self.run_pass()
        subject = common.subject_of(self.issue(1)["body"])
        self.assertEqual(subject["writer"], "helm|testhost|" + next(iter(self.want)))
        self.clear()
        self.assertEqual((self.state(1), self.says(1), self.last()["state"]), (["closed"], ["cleared"], "closed"))
        self.stall()
        self.run_pass()
        self.assertEqual((self.state(1), self.says(1), self.last()["state"]), (["open"], ["cleared", "open"], "open"))
        self.assertIsNone(self.issue(2))
        self.clear()
        self.assertEqual((self.state(1), self.says(1)), (["closed"], ["cleared", "open", "cleared"]))
        self.assertEqual(self.owed(), {})
        for _ in range(3):   # and nothing is said again
            self.run_pass(later=7200)
        self.assertEqual(len(self.says(1)), 3)

    def test_a_persons_close_after_the_clear_is_not_reopened_by_the_back(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.person(1, "open", "closed")
        self.stall()
        lines = self.run_pass()
        self.assertTrue(any("#1 not reopened" in x for x in lines), lines)
        self.assertEqual(self.state(1, 2), ["closed", "open"])
        self.assertEqual(self.says(1)[-1], "cleared")   # nothing of this row waits on the old issue
        self.clear()
        self.assertEqual(self.state(1, 2), ["closed", "closed"])

    def test_a_persons_reopen_stands_and_is_said(self):
        self.stall()
        self.run_pass()
        self.person(1, "closed", "open")
        lines = self.clear()
        self.assertEqual((self.state(1), self.last()["state"], self.owed()), (["open"], "closed", {}))
        self.assertTrue(any("#1 left open" in x for x in lines), lines)
        self.assertTrue(any("escalation closed (#1, left open)" in x for x in lines), lines)

    def test_a_class_move_closes_the_old_issue_and_never_the_new_one(self):
        self.stall("S1")
        self.run_pass()
        self.stall("S5")
        self.run_pass()
        self.assertEqual(self.state(1, 2), ["closed", "open"])
        self.assertEqual((self.says(1), self.says(2)), (["cleared"], []))
        self.run_pass()
        self.assertEqual(self.state(1, 2), ["closed", "open"])

    def test_a_followed_close_that_failed_is_tried_again_on_its_own_issue(self):
        self.stall("S1")
        self.run_pass()
        self.stall("S5")
        self.broken("PATCH", "/issues/1")
        self.run_pass()
        self.assertEqual(self.state(1, 2), ["open", "open"])
        self.before = lambda *a: None
        self.run_pass()
        self.assertEqual((self.state(1, 2), self.says(1)), (["closed", "open"], ["cleared"]))

    # ---- what fails, or loses its reply ----

    def test_a_failed_comment_keeps_the_ticks_issue(self):
        self.stall()
        self.run_pass()
        self.broken("POST", "/comments")
        self.clear()
        self.assertEqual((self.state(1), self.last()["state"], self.last()["close_tries"]), (["open"], "open", 1))
        self.before = lambda *a: None
        self.run_pass()
        self.assertEqual((self.state(1), self.says(1), self.last()["state"]), (["closed"], ["cleared"], "closed"))

    def test_a_close_refused_twice_is_carded_and_finished_later_with_no_second_note(self):
        self.stall()
        self.run_pass()
        self.broken("PATCH", "/issues/1", (0, None, "gh: Forbidden (HTTP 403)"))
        self.clear()
        self.run_pass()
        self.assertEqual((self.state(1), self.last()["state"]), (["open"], "closed"))
        self.assertTrue(self.last()["close_failed"])
        self.assertEqual((len(self.owed()), len(tick.road_faults())), (1, 1))
        self.before = lambda *a: None
        self.run_pass(later=7200)
        self.assertEqual((self.state(1), self.says(1), self.owed()), (["closed"], ["cleared"], {}))
        self.assertEqual(tick.road_faults(), [])   # and the board no longer says that it was left open

    def test_a_lost_marker_is_posted_later_and_the_back_still_reopens(self):
        self.stall()
        self.run_pass()
        posts = []

        def second_post_fails(method, path, body):
            if method == "POST" and path.endswith("/comments"):
                posts.append(body)
                return DOWN if len(posts) > 1 else None
        self.before = second_post_fails
        self.clear()
        self.assertEqual((self.state(1), self.last()["state"], len(self.owed())), (["closed"], "closed", 1))
        self.before = lambda *a: None
        self.stall()
        self.run_pass()   # the close was the row's own, marked now: its issue comes back
        self.assertEqual((self.state(1), self.issue(2), self.owed()), (["open"], None, {}))

    def test_an_owed_marker_goes_out_by_itself(self):
        self.stall()
        self.run_pass()
        seen = []
        self.before = lambda m, p, b: DOWN if m == "GET" and p.partition("?")[0].endswith("/events") and seen.append(1) is None and len(seen) > 1 else None
        self.clear()
        self.assertEqual((self.state(1), len(self.owed())), (["closed"], 1))
        self.before = lambda *a: None
        self.run_pass(later=7200)
        self.assertEqual(self.owed(), {})
        self.assertIn("regatta-settle: closed", self.issue(1)["comments"][-1]["body"])

    def test_a_reopen_that_fails_waits_one_pass_then_opens_anew(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.stall()
        self.broken("PATCH", "/issues/1", (0, None, "gh: Forbidden (HTTP 403)"))
        lines = self.run_pass()
        self.assertTrue(any("tried once more next pass" in x for x in lines), lines)
        self.assertEqual((self.issue(2), self.last()["state"]), (None, "closed"))
        self.run_pass()
        self.assertEqual((self.state(1, 2), self.last()["issue"]), (["closed", "open"], 2))
        self.assertEqual(self.says(1), ["cleared", "open", "cleared"])
        self.before = lambda *a: None
        for _ in range(3):   # nothing owed brings the old one back
            self.run_pass(later=7200)
        self.assertEqual(self.state(1, 2), ["closed", "open"])

    def test_a_reopens_comment_that_never_went_out_opens_anew_at_once(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.stall()
        self.broken("POST", "/issues/1/comments")
        self.run_pass()
        self.before = lambda *a: None
        self.assertEqual((self.state(1, 2), self.says(1), self.owed()), (["closed", "open"], ["cleared"], {}))

    def test_a_reopen_still_owed_when_the_stall_goes_is_cleared_never_finished(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.stall()
        self.broken("GET", "/events")
        self.run_pass()
        self.assertEqual((self.state(1), len(self.owed()), self.says(1)), (["closed"], 1, ["cleared", "open"]))
        self.before = lambda *a: None
        self.want.clear()
        for cannot_tell in ({"asks_only": True}, {"unread": dict(READ, hosts=["testhost"])}):
            self.run_pass(later=7200, **cannot_tell)
            self.assertEqual((len(self.owed()), self.says(1)), (1, ["cleared", "open"]))
        self.run_pass()
        self.run_pass(later=7200)
        self.assertEqual((self.state(1), self.says(1), self.owed()), (["closed"], ["cleared", "open", "cleared"], {}))

    def test_an_issue_that_is_gone_owes_nothing(self):
        for answer, readable, left in ((GONE, True, 0), ((0, None, "gh: Not Found (HTTP 404)"), True, 0),
                                       ((0, None, "gh: Not Found (HTTP 404)"), False, 1)):
            with self.subTest(answer=answer[2], readable=readable):
                self.setUp()
                self.stall()
                self.run_pass()
                self.before = lambda m, p, b, a=answer, r=readable: ((200, {}, None) if r else a) if p == "/repos/" + REPO else \
                    a if "/issues/1" in p and m != "GET" else None
                self.clear()
                self.assertEqual(len(self.owed()), left)

    def test_a_stall_back_on_a_deleted_issue_opens_anew(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.stall()
        self.before = lambda m, p, b: GONE if "/issues/1" in p else None
        self.run_pass()
        self.assertEqual((self.state(2), self.last()["issue"], self.owed()), (["open"], 2, {}))

    def test_a_stall_back_before_its_failed_close_is_retried_keeps_its_issue(self):
        for method, tail, says in (("POST", "/comments", []), ("PATCH", "/issues/1", ["cleared", "open"])):
            with self.subTest(method=method):
                self.setUp()
                self.stall()
                self.run_pass()
                self.broken(method, tail)
                self.clear()
                self.before = lambda *a: None
                self.stall()
                for _ in range(4):
                    self.run_pass(later=7200)
                self.assertEqual((self.state(1), self.says(1), self.last()["state"], self.owed()), (["open"], says, "open", {}))
                self.assertIsNone(self.issue(2))
                self.clear()
                self.assertEqual(self.state(1), ["closed"])

    def test_a_stall_back_on_an_issue_still_open_keeps_it_whatever_is_refused(self):
        refused = (0, None, "gh: Forbidden (HTTP 403)")
        for down in (lambda m, p, b: refused if m == "POST" else None, lambda *a: DOWN):
            with self.subTest(down=down(None, "", None)):
                self.setUp()
                self.stall()
                self.run_pass()
                self.broken("PATCH", "/issues/1", refused)
                self.clear()
                self.before = down
                self.stall()
                for _ in range(3):
                    self.run_pass()
                self.before = lambda *a: None
                self.run_pass(later=7200)
                self.assertEqual((self.state(1), self.issue(2), self.last()["issue"], self.last()["state"]), (["open"], None, 1, "open"))
                self.assertEqual((self.says(1)[-1], self.owed()), ("open", {}))
                self.clear()
                self.assertEqual(self.state(1), ["closed"])

    def test_a_reopen_owed_on_an_issue_its_stall_has_left_is_cleared(self):
        self.stall("S1")
        self.run_pass()
        self.clear()
        self.stall("S1")
        self.broken("PATCH", "/issues/1")
        self.run_pass()
        self.before = lambda *a: None
        self.stall("S5")
        self.run_pass()
        self.run_pass(later=7200)
        self.assertEqual((self.state(1, 2), self.says(1)[-1], self.owed()), (["closed", "open"], "cleared", {}))

    def test_late_notes_keep_to_the_hourly_cap(self):
        mentions = patch.object(ask, "class_mentions", return_value=True)
        mentions.start()
        self.addCleanup(mentions.stop)
        for i in range(4):
            self.stall(key="k%d" % i)
        self.run_pass()
        self.broken("POST", "/comments")
        self.clear()
        self.run_pass()
        self.assertEqual(len(self.owed()), 4)
        self.before = lambda *a: None
        with patch.object(surfaces, "cap", return_value=1):
            self.run_pass(later=7200)
            self.assertEqual(sum(self.says(n).count("cleared") for n in range(1, 5)), 1)
            self.run_pass(later=7200)
            self.assertEqual(sum(self.says(n).count("cleared") for n in range(1, 5)), 2)

    def test_a_host_whose_notes_do_not_count_keeps_the_road_before_s35(self):
        def other(m, p, b):
            return raw(m, p, b, "other-login")
        reg = Path(os.environ["CLAUDE_REPOS_JSON"])
        kept = reg.read_text()
        self.addCleanup(reg.write_text, kept)
        for why in ("its login is another", "one read fails after the comment", "the mention is a team now", "no login is configured"):
            with self.subTest(why=why):
                self.setUp()
                self.stall()
                self.run_pass()
                self.assertTrue(common.subject_of(self.issue(1)["body"])["writer"])
                if why == "the mention is a team now":
                    self.mention.write_text("@org/team\n")
                elif why == "no login is configured":
                    self.mention.unlink()
                    reg.write_text('{"repos": {}, "scopes": {}}')
                elif why == "its login is another":
                    self.before = other
                else:
                    self.before = lambda m, p, b: DOWN if "/events" in p else other(m, p, b)
                self.clear()
                self.assertEqual((self.state(1), self.says(1), len(self.issue(1)["comments"])), (["closed"], [], 1))
                self.stall()
                self.run_pass()
                self.clear()
                self.assertEqual((self.state(1), self.issue(2), len(self.issue(1)["comments"]), self.owed()), (["closed"], None, 3, {}))
                reg.write_text(kept)

    def test_whose_token_this_is_unread_waits_and_says_nothing(self):
        self.stall()
        self.run_pass()
        self.broken("GET", "/user")
        self.clear()
        self.assertEqual((self.state(1), self.issue(1)["comments"], self.last()["close_tries"]), (["open"], [], 1))
        self.before = lambda *a: None
        self.run_pass()
        self.assertEqual((self.state(1), self.says(1), self.owed()), (["closed"], ["cleared"], {}))
        self.stall()
        self.broken("GET", "/user")
        self.run_pass()
        self.assertEqual((self.state(1), self.says(1), self.issue(2)), (["closed"], ["cleared"], None))   # waits one pass
        self.run_pass()
        self.assertEqual(self.state(1, 2), ["closed", "open"])

    def test_a_login_that_does_not_count_retries_a_refused_change_once(self):
        for passes, state in ((0, "closed"), (1, "open")):   # by the row's own retry; once that failed too, it is carded
            with self.subTest(passes=passes):
                self.setUp()
                self.stall()
                self.run_pass()
                self.before = lambda m, p, b: DOWN if m == "PATCH" else raw(m, p, b, "other-login")
                self.clear()
                for _ in range(passes):
                    self.run_pass()
                self.assertEqual((self.state(1), self.owed()), (["open"], {}))
                self.before = lambda m, p, b: raw(m, p, b, "other-login")
                self.run_pass(later=7200)
                self.assertEqual((self.state(1), [r["close_failed_issues"] for r in tick.road_faults()]), ([state], [[1]] * passes))

    def test_a_login_that_does_not_count_leaves_nothing_owed_on_an_issue_given_up(self):
        for fenced in (False, True):
            with self.subTest(fenced=fenced):
                self.setUp()
                self.stall()
                self.run_pass()
                self.before = lambda m, p, b: raw(m, p, b, "other-login")
                self.clear()
                self.stall()
                self.before = lambda m, p, b: DOWN if m == "PATCH" else raw(m, p, b, "other-login")
                self.run_pass()
                self.assertEqual((self.state(1, 2), self.last()["issue"], self.owed()), (["closed", "open"], 2, {}))
                if fenced:
                    self.guarded.add("org/app")
                self.before = lambda m, p, b: raw(m, p, b, "other-login")
                said = len(self.issue(1)["comments"])
                self.run_pass(later=7200)
                self.clear()
                self.assertEqual((self.state(1, 2), len(self.issue(1)["comments"]), self.owed()), (["closed", "closed"], said, {}))

    def test_a_close_refused_twice_is_never_made_later_over_a_persons(self):
        for what in ("counted", "uncounted", "fenced", "uncounted since"):
            with self.subTest(what=what):
                self.setUp()
                self.stall()
                self.run_pass()
                login = "other-login" if what == "uncounted" else "machine-bot"
                self.before = lambda m, p, b: DOWN if m == "POST" else raw(m, p, b, login)
                self.clear()
                self.run_pass()
                self.person(1, "closed", "open")
                if what == "fenced":
                    self.guarded.add("org/app")
                login = "other-login" if what == "uncounted since" else login
                self.before = lambda m, p, b: raw(m, p, b, login)
                for _ in range(3):
                    self.run_pass(later=4 * 3600)
                self.assertEqual((self.state(1), [e["actor"]["login"] for e in self.issue(1)["events"]], self.owed()),
                                 (["open"], ["owner-login"] * 2, {}))
                self.assertEqual([r["close_failed_issues"] for r in tick.road_faults()], [[1]])   # and the board says so

    def test_a_tick_killed_at_any_call_of_a_close_leaves_no_live_stall_on_a_closed_issue(self):
        class Killed(BaseException):
            pass
        for followed in (False, True, "both refused once"):
            for nth in range(1, 40):
                with self.subTest(followed=followed, nth=nth):
                    self.setUp()
                    self.stall("S1")
                    self.run_pass()
                    if followed:
                        self.stall("S5")
                        self.broken("PATCH", "/issues/1")
                        self.run_pass()
                        self.before = lambda *a: None
                        self.broken("PATCH", "/issues/1")   # still refused through the first miss: two closes left to cut
                    live = self.last()["issue"]
                    self.want.clear()
                    self.run_pass()
                    if followed not in (False, True):
                        self.before = lambda m, p, b: DOWN if m == "PATCH" else None
                        self.run_pass(later=tick.CLEAR_AFTER + 60)
                        self.assertEqual(self.last()["close_left"], [1, 2])
                    calls = [nth]

                    def before(m, p, b, calls=calls):
                        calls[0] -= 1
                        if not calls[0]:
                            raise Killed()
                    self.before = before
                    done = False
                    try:
                        self.run_pass(later=tick.CLEAR_AFTER + 60)
                        done = True
                    except Killed:
                        pass
                    self.before = lambda *a: None
                    self.stall("S5" if followed else "S1")
                    for _ in range(3):
                        self.run_pass()
                    self.assertEqual((self.state(live), self.issue(live + 1), self.says(live)[-1:] in ([], ["open"])), (["open"], None, True))
                    self.clear()
                    self.run_pass(later=7200)
                    self.assertEqual((set(self.state(*range(1, live + 1))), self.owed()), ({"closed"}, {}))
                if done:
                    break
            self.assertTrue(done)

    def test_a_slow_owed_note_costs_no_other_stall_its_clock(self):
        class Killed(BaseException):
            pass
        self.stall(key="a")
        self.stall(key="b")
        self.run_pass()
        self.broken("POST", "/issues/1/comments")
        del self.want[tick._k(["stall", "step", ["testhost", "app", "a"]])]
        self.run_pass()
        self.run_pass(later=tick.CLEAR_AFTER + 60)
        self.run_pass()
        self.assertEqual((self.last()["state"], len(self.owed())), ("closed", 1))

        def before(m, p, b):
            if "/issues/1" in p:
                raise Killed()
        self.before = before
        self.want.clear()
        for _ in range(2):
            with contextlib.suppress(Killed):
                self.run_pass(later=tick.CLEAR_AFTER + 60)
        self.assertEqual(self.state(1, 2), ["open", "closed"])
        self.assertEqual([v["tries"] > 2 for v in self.owed().values()], [True])   # and each cut try waits longer

    def test_a_pass_with_no_time_left_asks_nothing_for_an_owed_note(self):
        self.stall()
        self.run_pass()
        self.broken("POST", "/comments")
        self.clear()
        self.run_pass()
        seen = []
        self.before = lambda m, p, b: seen.append((m, p))
        with patch.dict(os.environ, STALLS_DEADLINE=str(time.time() + 10)):
            self.run_pass(later=7200)
        self.assertEqual((seen, len(self.owed())), ([], 1))

    def test_one_missed_pass_never_clears_a_reopen_still_owed(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.stall()
        done = []

        def before(m, p, b):   # the reopen lands, and nothing reads after it
            if m == "PATCH":
                done.append(raw(m, p, b, "machine-bot"))
                return done[-1]
            return DOWN if done else None
        self.before = before
        self.run_pass()
        self.before = lambda *a: None
        self.assertEqual((self.state(1), len(self.owed())), (["open"], 1))
        want = dict(self.want)
        self.want.clear()
        for gap in (310, 7200):   # however long after the try, and a miss before the stall was seen again is no first one
            self.run_pass(later=gap)
            self.assertEqual(self.state(1), ["open"])
            self.want.update(want)
            with patch.dict(os.environ, STALLS_DEADLINE=str(time.time() + 10)):   # seen, with no time left to reopen it
                self.run_pass()
            self.want.clear()
        self.assertEqual(len(self.owed()), 1)
        self.want.update(want)
        self.run_pass()
        self.assertEqual([e["event"] for e in self.issue(1)["events"]], ["closed", "reopened"])

    def test_a_reopen_still_owed_as_its_run_ages_out_is_finished_and_held_until_it_lands(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.stall()
        self.broken("PATCH", "/issues/1")
        self.run_pass()
        self.assertEqual((self.state(1), self.last()["state"], len(self.owed())), (["closed"], "closed", 1))
        self.before = lambda *a: None
        self.want.clear()
        old = [{"key_kind": "step", "key": ["testhost", "app", "k"], "landed": False}]
        for _ in range(4):
            self.run_pass(later=tick.CLEAR_AFTER + 60, skipped=old)
        self.assertEqual((self.state(1), self.issue(2), self.last()["state"], self.owed()), (["open"], None, "open", {}))
        self.clear()   # landed: the scan no longer lists it
        self.assertEqual((self.state(1), self.last()["state"], self.owed()), (["closed"], "closed", {}))

    def test_a_clear_of_two_issues_stops_between_them_when_the_time_is_out(self):
        for tried in (False, True):
            with self.subTest(tried=tried):
                self.setUp()
                self.stall("S1")
                self.stall(key="z")
                self.run_pass()
                self.stall("S5")
                self.broken("PATCH", "/issues/1")
                self.run_pass()
                own = self.last()["issue"]
                z = tick._k(["stall", "step", ["testhost", "app", "z"]])
                self.want = {z: self.want[z]}
                self.run_pass()
                if tried:
                    self.before = lambda m, p, b: DOWN if m == "PATCH" else None
                    self.run_pass(later=tick.CLEAR_AFTER + 60)
                    self.assertEqual(self.last()["close_left"], [1, own])
                self.want.clear()   # z is first missed in the very pass that runs out
                now, slow = time.time, []
                self.before = lambda m, p, b, slow=slow: slow.append(1) if m == "PATCH" else None
                with patch.dict(os.environ, STALLS_DEADLINE=str(now() + tick.ESCALATE_LEFT + 30)), \
                        patch.object(time, "time", side_effect=lambda now=now, slow=slow: now() + 40 * len(slow)):
                    self.run_pass(later=tick.CLEAR_AFTER + 60)
                self.assertEqual(len(slow), 1)
                row = self.last()
                self.assertEqual((self.state(1, own), row["state"], tick.followed(row), row.get("close_left"), row.get("close_tries")),
                                 (["closed", "open"], "class-changed", [], [own] if tried else None, 1 if tried else None))
                self.assertIsNotNone(tick.read_seen()[z][1])
                self.before = lambda *a: None
                self.run_pass()
                self.assertEqual((self.state(1, own), self.last()["state"], self.says(1).count("cleared")), (["closed"] * 2, "closed", 1))

    def test_an_issue_that_never_closes_holds_no_other_open_when_every_pass_is_short(self):
        for back in (False, True):
            with self.subTest(back=back):
                self.setUp()
                self.stall("S1")
                self.run_pass()
                self.stall("S5")
                self.broken("PATCH", "/issues/1")
                self.run_pass()
                own = self.last()["issue"]
                gone, said, slow = dict(self.want), [], []
                self.want.clear()
                self.run_pass()

                def before(m, p, b):
                    if m == "PATCH":
                        slow.append(p)
                        return (0, None, "gh: Forbidden (HTTP 403)") if p.endswith("/issues/1") else None
                self.before = before
                now = time.time

                def short():
                    del slow[:]
                    with patch.dict(os.environ, STALLS_DEADLINE=str(now() + tick.ESCALATE_LEFT + 30)), \
                            patch.object(time, "time", side_effect=lambda: now() + 40 * len(slow)):
                        said.append(" ".join(self.run_pass(later=tick.CLEAR_AFTER + 60)))
                short()
                self.assertEqual((self.last()["close_tries"], self.last()["close_left"]), (1, [1, own]))
                short()
                row = self.last()
                self.assertEqual((row["close_left"], row["close_failed_issues"], tick.followed(row)), ([own], [1], [1]))
                self.assertIn(row["ekey"], [r["ekey"] for r in tick.road_faults()])
                self.assertIn("tried once more", said[0])
                self.assertIn("carded", said[1])
                if back:   # the stall returns in between: the issue given up on is still followed, still carded
                    self.want.update(gone)
                    self.run_pass()
                    row = self.last()
                    self.assertEqual((row["state"], tick.followed(row), row.get("close_failed_issues")), ("class-changed", [1], None))
                    continue
                short()
                row = self.last()
                self.assertEqual((self.state(1, own), row["state"], row["close_failed_issues"]), (["open", "closed"], "closed", [1]))
                self.assertTrue(row["close_failed"])

    def test_a_cut_close_is_reopened_only_with_time_left(self):
        class Killed(BaseException):
            pass
        self.stall(key="a")
        self.stall(key="b")
        self.run_pass()
        want = dict(self.want)
        a, b = sorted(want)
        del self.want[a]
        self.run_pass()

        def before(m, p, b):
            if m == "PATCH":
                raw(m, p, b, "machine-bot")
                raise Killed()
        self.before = before
        with self.assertRaises(Killed):
            self.run_pass(later=tick.CLEAR_AFTER + 60)
        self.assertEqual(self.state(1), ["closed"])
        seen = []
        self.before = lambda m, p, b: seen.append((m, p))
        self.want = {a: want[a]}
        with patch.dict(os.environ, STALLS_DEADLINE=str(time.time() + 10)):
            self.run_pass()
        self.assertEqual((seen, b in tick.read_seen()), ([], True))
        self.before = lambda *a: None
        self.run_pass()
        self.assertEqual(self.state(1), ["open"])

    def test_a_reopen_cleared_by_itself_says_so_in_words_its_readers_know(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.stall()
        done = []

        def before(m, p, b):
            if m == "PATCH":
                done.append(raw(m, p, b, "machine-bot"))
                return done[-1]
            return DOWN if done else None
        self.before = before
        self.run_pass()
        self.before = lambda *a: None
        self.want.clear()
        self.run_pass()
        self.run_pass(later=7200)
        self.assertEqual((self.state(1), self.owed()), (["closed"], {}))
        said = [c["body"] for c in self.issue(1)["comments"] if (common.subject_of(c["body"]) or {}).get("state") == "cleared"][-1]
        self.assertIn("reopen", said)
        day_fixed = HERE.parents[1] / "plumb/lib/day_fixed.py"
        light = json.loads((HERE.parents[1] / "lighthouse/lib/issue_classes.json").read_text())
        if day_fixed.exists():   # not in the public twin
            plumb = common.load_source("s35_day_fixed", str(day_fixed))
            self.assertEqual(plumb.proof_of(said, plumb.PROOF), "Cleared")
        self.assertIn("Cleared on ", json.dumps(light))
        self.assertTrue(said.startswith("Cleared on testhost: "), said)

    def test_what_tidy_owes_is_judged_again_never_said_again(self):
        def close(**how):
            return tick.escalation_state(1, "closed", "Cleared by tidy on testhost: it landed.", self.last()["subject"], self.t, **how)
        for what in ("the comment", "the marker"):
            with self.subTest(what=what):
                self.setUp()
                self.stall()
                self.run_pass()
                told = []

                def before(m, p, b):
                    if m == "POST" and (what == "the comment" or "regatta-settle" in b["body"]):
                        told.append(p)
                        return DOWN
                self.before = before
                ok = close()[0]
                self.before = lambda *a: None
                self.assertEqual((ok, self.state(1), len(self.owed())), (what == "the marker", ["closed" if ok else "open"], 1))
                said = len(self.issue(1)["comments"])
                tick.road_state.Notes(ask, tick.notes_path()).finish_alone(self.t + 7200)   # on a host that runs no tick
                self.assertEqual((self.state(1), self.owed(), len(self.issue(1)["comments"]) - said), (["closed" if ok else "open"], {}, int(ok)))
                self.assertEqual(any("regatta-settle" in c["body"] for c in self.issue(1)["comments"]), ok)

    def test_a_followed_issue_closed_later_leaves_the_board(self):
        self.stall("S1")
        self.run_pass()
        self.stall("S5")
        self.broken("PATCH", "/issues/1")
        self.run_pass()
        self.run_pass()
        self.assertEqual([tick.followed(r) for r in tick.road_faults()], [[1]])
        self.before = lambda *a: None
        self.run_pass(later=7200)
        self.assertEqual((self.state(1, 2), tick.road_faults(), tick.followed(self.last())), (["closed", "open"], [], []))

    def test_a_reopen_finished_by_itself_is_closed_by_its_rows_clear(self):
        self.stall("S1")
        self.run_pass()
        self.stall("S5")
        self.broken("PATCH", "/issues/1")
        self.run_pass()
        self.clear()   # #2 closes, #1's close is refused again
        self.assertEqual((self.state(1, 2), self.last()["close_left"]), (["open", "closed"], [1]))
        self.broken("PATCH", "/issues/2")
        self.stall("S5")
        self.run_pass()
        self.before = lambda *a: None
        self.clear()   # the stall gone before the row could try again: its owed reopen is made first
        self.assertEqual((self.state(1, 2), self.last()["state"], self.issue(3), self.owed()), (["closed", "closed"], "closed", None, {}))
        self.assertEqual([e["event"] for e in self.issue(2)["events"]], ["closed", "reopened", "closed"])
        self.setUp()   # the row's own issue both left open and being reopened: closed once
        self.stall()
        self.run_pass()
        self.broken("PATCH", "/issues/1")
        self.clear()
        self.before = lambda m, p, b: DOWN if p == "/user" else None
        self.stall()
        self.run_pass()
        self.assertEqual((self.last().get("reopening"), self.last()["close_left"]), (1, [1]))
        self.broken("PATCH", "/issues/1")
        self.clear()
        self.assertEqual(self.last()["close_failed_issues"], [1])

    def test_two_closes_made_in_one_pass_both_leave_the_board(self):
        self.stall("S1")
        self.run_pass()
        self.stall("S5")
        self.broken("PATCH", "/issues/1")
        self.run_pass()
        self.before = lambda m, p, b: DOWN if m == "PATCH" else None
        self.clear()
        self.run_pass()
        self.assertEqual(sorted(tick.road_faults()[0]["close_failed_issues"]), [1, 2])
        self.before = lambda *a: None
        self.run_pass(later=7200)
        self.assertEqual((self.state(1, 2), self.owed(), tick.road_faults()), (["closed", "closed"], {}, []))

    def test_a_note_file_entry_that_does_not_read_is_dropped(self):
        self.stall()
        self.run_pass()
        self.broken("PATCH", "/issues/1")
        self.clear()
        for field in ("text", "op", "mark"):
            book = json.loads(tick.notes_path().read_text())
            entry = next(iter(book.values()))
            tick.notes_path().write_text(json.dumps({"1 x": dict(entry, owed={k: v for k, v in entry["owed"].items() if k != field})}))
            self.assertEqual(self.owed(), {})
            tick.notes_path().write_text(json.dumps(book))
        self.assertEqual(len(self.owed()), 1)

    def test_a_reopen_counts_as_a_push_though_its_closes_marker_is_owed(self):
        mentions = patch.object(ask, "class_mentions", return_value=True)
        mentions.start()
        self.addCleanup(mentions.stop)
        self.stall()
        self.run_pass()
        posts = []

        def marker_fails(method, path, body):
            if method == "POST" and path.endswith("/comments"):
                posts.append(body)
                return DOWN if len(posts) > 1 else None
        self.before = marker_fails
        self.clear()
        self.before = lambda *a: None
        self.stall()
        self.run_pass()
        self.assertEqual((self.state(1), self.last()["pushed"]), (["open"], self.t))

    def test_a_close_whose_reads_fail_twice_is_finished_later(self):
        self.stall()
        self.run_pass()
        self.broken("GET", "/issues/1")
        self.clear()
        self.run_pass()
        self.assertEqual((self.state(1), self.last()["state"], len(self.owed())), (["open"], "closed", 1))
        self.before = lambda *a: None
        self.run_pass(later=7200)
        self.assertEqual((self.state(1), self.says(1), self.owed()), (["closed"], ["cleared"], {}))

    def test_a_tick_killed_after_its_change_still_knows_it_for_its_own(self):
        class Killed(BaseException):
            pass
        for state in ("closed", "open"):
            with self.subTest(state=state):
                self.setUp()
                self.stall()
                self.run_pass()
                if state == "open":
                    self.clear()
                    self.stall()

                def killed(m, p, b):
                    if m == "PATCH":
                        raw(m, p, b, "machine-bot")
                        raise Killed()
                self.before = killed
                with self.assertRaises(Killed):
                    self.run_pass() if state == "open" else self.clear()
                self.assertEqual((self.state(1), len(self.owed())), ([state], 1))
                self.before = lambda *a: None
                if state == "closed":
                    self.run_pass()
                    self.stall()
                self.run_pass()
                self.assertEqual((self.state(1), self.issue(2), self.last()["state"]), (["open"], None, "open"))
                self.clear()
                self.assertEqual((self.state(1), self.owed()), (["closed"], {}))

    def test_a_fence_unread_after_a_close_that_landed_still_reopens(self):
        self.stall()
        self.run_pass()
        landed = []

        def reads_fail_after_the_close(method, path, body):
            if method == "PATCH":
                landed.append(path)
            elif method == "GET" and landed:
                return DOWN
        self.before = reads_fail_after_the_close
        self.clear()
        self.before = lambda *a: None
        self.assertEqual((self.state(1), self.last()["state"], self.last()["close_tries"]), (["closed"], "open", 1))
        self.stall()
        with patch.object(tick.asklib, "subject_shut", return_value=None):
            self.run_pass()
        for _ in range(3):
            self.run_pass(later=7200)
        self.assertEqual((self.state(1), self.issue(2), self.last()["state"], self.owed()), (["open"], None, "open", {}))

    def test_a_fence_that_does_not_read_as_a_stall_comes_back(self):
        self.stall()
        self.run_pass()
        self.clear()
        self.stall()
        with patch.object(tick.asklib, "subject_shut", return_value=None):
            self.run_pass()
        self.assertEqual((self.issue(2), self.state(1)), (None, ["closed"]))   # waits one pass
        self.run_pass()
        self.assertEqual((self.issue(2), self.state(1), self.owed()), (None, ["open"], {}))
        with patch.object(tick.asklib, "subject_shut", return_value=None):   # a close is made with no subject named
            self.clear()
            self.assertEqual(self.state(1), ["closed"])
            self.stall()
            self.run_pass()
            self.run_pass()
        self.assertEqual(self.state(1, 2), ["closed", "open"])
        self.run_pass(later=7200)
        self.assertEqual((self.state(1, 2), self.owed()), (["closed", "open"], {}))

    # ---- another writer, a fence, an older issue ----

    def test_another_writers_open_note_keeps_the_issue(self):
        self.stall()
        self.run_pass()
        mine = common.subject_of(self.issue(1)["body"])
        note = dict(kind="queue", store="fleet", qid="fleet:app--work", repo="org/app", branch=BR, writer=QUEUE)
        common.note(ask.gh_api, REPO, 1, dict(note, state="open"), "Again on testhost", ask)
        lines = self.clear()
        self.assertEqual((self.state(1), self.last()["state"], self.says(1, mine["writer"])), (["open"], "closed", ["cleared"]))
        self.assertTrue(any("#1 left open" in x for x in lines), lines)
        common.note(ask.gh_api, REPO, 1, dict(note, state="cleared"), "ran again", ask)
        self.assertEqual(self.state(1), ["closed"])

    def test_a_repo_fenced_since_is_never_named_again(self):
        self.stall()
        self.run_pass()
        self.guarded.add("org/app")
        self.clear()
        self.assertEqual(self.state(1), ["closed"])
        self.assertEqual([c["body"] for c in self.issue(1)["comments"]], ["Cleared on testhost: %s." % self.last()["why"]])

    def test_a_close_owed_on_a_repo_fenced_since_is_its_rows_alone(self):
        def owing(passes):
            self.setUp()
            self.stall()
            self.run_pass()
            self.broken("POST", "/comments")
            self.clear()
            for _ in range(passes):
                self.run_pass()
            self.before = lambda *a: None
            self.guarded.add("org/app")

        owing(0)   # the row's own retry closes it, and nothing is said again
        for _ in range(3):
            self.run_pass(later=7200)
        self.assertEqual((self.state(1), len(self.issue(1)["comments"]), self.owed()), (["closed"], 1, {}))
        owing(1)   # its stall back and gone again, its row guarded now: the row's own words alone
        self.stall(guarded=True)
        self.run_pass()
        self.clear()
        self.run_pass(later=7200)
        self.assertEqual((self.state(1), [c["body"].split(":")[0] for c in self.issue(1)["comments"]], self.owed()),
                         (["closed"], ["Back on testhost", "Cleared on testhost"], {}))
        owing(1)   # that failed too: the board says so, and no later pass names the repo, or closes it unasked
        seen = []
        self.before = lambda m, p, b: seen.append((m, p))
        self.run_pass(later=7200)
        self.assertEqual((seen, self.owed()), ([("GET", "/user")], {}))
        self.assertEqual((self.state(1), [r["close_failed_issues"] for r in tick.road_faults()]), (["open"], [[1]]))

    def test_an_issue_filed_before_s35_keeps_its_road(self):
        self.stall()
        with patch.object(common, "filing_writer", return_value=""):
            self.run_pass()
        self.assertNotIn("writer", common.subject_of(self.issue(1)["body"]))
        self.clear()
        self.assertEqual((self.state(1), self.says(1), len(self.issue(1)["comments"])), (["closed"], [], 1))
        self.stall()
        self.run_pass()
        self.clear()
        self.assertEqual((self.state(1), self.issue(2)), (["closed"], None))
        self.assertFalse(any("regatta-settle" in c["body"] for c in self.issue(1)["comments"]))

    def test_a_host_with_no_login_configured_files_without_a_writer(self):
        reg = Path(os.environ["CLAUDE_REPOS_JSON"])
        kept = reg.read_text()
        self.addCleanup(reg.write_text, kept)
        reg.write_text('{"repos": {}, "scopes": {}}')
        for mention in ("", "@org/team\n"):
            self.mention.write_text(mention)
            self.assertEqual(common.filing_writer("queue", "q", "b"), "")
        self.stall()
        self.run_pass()
        self.clear()
        self.assertEqual((self.state(1), common.subject_of(self.issue(1)["body"]).get("writer")), (["closed"], None))
        self.mention.write_text("@owner-login\n")
        with patch.object(common, "config_read", return_value=([], "denied")):   # unread only now: named all the same
            self.assertEqual(common.filing_writer("queue", "q", "b"), "queue|q|b")

    def test_tidys_close_says_cleared_once_whatever_its_passes(self):
        self.stall()
        self.run_pass()
        held = common.subject_of(self.issue(1)["body"])
        self.person(1, "closed", "open")
        self.assertEqual(tick.escalation_state(1, "closed", "Cleared by tidy.", held, self.t)[::2], (True, True))
        ok, why, said = tick.escalation_state(1, "closed", "Cleared by tidy.", held, self.t)
        self.assertTrue(ok and "left open" in why and not said, why)
        self.assertEqual((self.state(1), self.says(1)), (["open"], ["cleared"]))


if __name__ == "__main__":
    unittest.main()
