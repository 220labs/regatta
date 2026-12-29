"""The dry tug (bin/tug.py, S2 of docs/queue-root-cause-2026-12-15.md): a pass over a stand-in `dispatch-queue tug` and a
stub GitHub, its log, and the week's report. wharf-runs' test_tug_pass.py has the lease and the ref's own reads."""
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

M = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(M / "bin"))
import helmlib  # noqa: E402
import tug  # noqa: E402
import tug_score  # noqa: E402

AT = 1800000000 - 1800000000 % 86400 + 3600
H, DAY = 3600, 86400
BRANCH = "claude/laptop/2026-12-24-"
STUB = """#!%s
import json, os, sys
a = sys.argv[1:]
d = json.load(open(os.environ["TUG_STUB"]))
open(os.environ["TUG_STUB"] + ".calls", "a").write(json.dumps([a, os.environ.get("REGATTA_QUEUE_ACTOR")]) + "\\n")
got = d[a[1]]
sys.stderr.write(got.get("err", ""))
sys.stdout.write(got["out"] if isinstance(got.get("out"), str) else json.dumps(got.get("out")))
sys.exit(got.get("rc", 0))
"""


def entry(name, state, **kw):
    return dict({"id": "e-" + name, "job_id": "j-" + name, "ledger_state": state, "lease_n": 2, "repo": "shop", "slug": "acme/shop",
                 "branch": BRANCH + name, "put_at": AT - 600, "held": []}, **kw)


def pull(state="OPEN", merge="CLEAN", checks=(), **kw):
    roll = {"state": "FAILURE" if checks else "SUCCESS", "contexts": {"nodes": list(checks)}}
    return dict({"state": state, "mergeStateStatus": merge, "commits": {"nodes": [{"commit": {"statusCheckRollup": roll}}]}}, **kw)


def stamp(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class Case(unittest.TestCase):
    def setUp(self):
        self.T = Path(self.enterContext(tempfile.TemporaryDirectory()) if hasattr(self, "enterContext") else self._tmp())
        exe = self.T / "dispatch-queue"
        exe.write_text(STUB % sys.executable)
        exe.chmod(0o755)
        self.stub, self.pulls, self.api = self.T / "stub.json", {}, []
        (self.T / "asks").mkdir()
        self.c = helmlib._common()
        self.real_api = self.c.api
        for p in (mock.patch.dict(os.environ, {"HELM_DISPATCH_QUEUE": str(exe), "TUG_STUB": str(self.stub),
                                               "ASK_CACHE_DIR": str(self.T / "asks")}),
                  mock.patch.object(self.c, "LOG_DIR", self.T / "log"), mock.patch.object(self.c, "api", self.github),
                  mock.patch.object(tug, "scope_word", lambda s: s)):
            p.start()
            self.addCleanup(p.stop)

    def _tmp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        return t.name

    def github(self, method, path, body=None, timeout=15, **_):
        self.api.append((path, body["variables"]))
        if self.pulls is None:
            return 502, None
        return 200, {"data": {"rateLimit": {"cost": 1, "remaining": 4000, "resetAt": "x"},
                              "repository": {"p%d" % n: node for n, node in self.pulls.items()}}}

    def queue(self, *entries, **more):
        out = {"word": "shop", "at": AT, "entries": list(entries), "two_scopes": 0, "reserve_s": 1800}
        self.stub.write_text(json.dumps(dict({"pass": {"out": out}}, **more)))

    def calls(self):
        p = Path(str(self.stub) + ".calls")
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    def rows(self):
        return [json.loads(x) for f in sorted((self.T / "log/tug/shop").glob("*.jsonl")) for x in f.read_text().splitlines()]

    def helm(self, *args):
        out, err = io.StringIO(), io.StringIO()
        ns = dict(dry=False, report=False, peek=False, publish=False, json=False, since=0, rollout=0, log=[], project="shop")
        ns.update(args[0])
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = tug.main(type("A", (), ns))
        return rc, out.getvalue(), err.getvalue()


class Pass(Case):
    def one(self, e):
        self.queue(e)
        d, found, _ = tug.look("shop", True, time.time() + 60)
        return found[0]

    def expect(self, e, row, word, mover, deadline):
        s = self.one(e)
        self.assertEqual((s["row"], s["word"], s["mover"], s["deadline"]), (row, word, mover, deadline), e)

    def test_every_state_has_one_move_one_mover_and_one_deadline(self):
        self.pulls = {1: pull(), 2: pull("MERGED", mergedAt=stamp(AT - 60)), 3: pull("CLOSED", closedAt=stamp(AT - 90)),
                      4: pull(merge="DIRTY"), 5: pull(checks=[{"conclusion": "SUCCESS", "completedAt": stamp(AT - 500)},
                                                             {"conclusion": "FAILURE", "completedAt": stamp(AT - 300)},
                                                             {"state": "ERROR", "createdAt": stamp(AT - 200)}])}
        land = dict(launched_at=AT - 900, kind="finish")
        for e, want in (
                (entry("q", "queued"), ("queued", "claim", "host", AT - 600 + 2 * H)),
                (entry("q", "queued", after=True), ("waits", None, "predecessor", AT - 600 + 48 * H)),
                (entry("q", "queued", after=True, after_clear_at=AT - 30), ("queued", "claim", "host", AT - 30 + 2 * H)),
                (entry("q", "queued", held=["wip_hold"]), ("room", None, "host", AT - 600 + 48 * H)),
                (entry("q", "queued", not_before=AT + 50), ("room", None, "host", AT + 50 + 48 * H)),
                (entry("q", "queued", held_here=["login_hold"]), ("queued", "claim", "host", AT - 600 + 2 * H)),
                (entry("q", "queued", handed_back_at={"a": AT - 90, "b": AT - 40}), ("queued", "claim", "host", AT - 40 + 2 * H)),
                (entry("q", "queued", put_at=AT - 9 * H, wip_clear_at=AT - 20), ("queued", "claim", "host", AT - 20 + 2 * H)),
                (entry("q", "queued", put_at=AT - 9 * H, floor_clear_at=AT - 20), ("queued", "claim", "host", AT - 20 + 2 * H)),
                (entry("q", "queued", put_at=AT - 30 * H, queued_since=AT - 20), ("queued", "claim", "host", AT - 20 + 2 * H)),
                (entry("q", "queued", put_at=AT - 30 * H, redrawn_at=AT - 20), ("queued", "claim", "host", AT - 20 + 2 * H)),
                (entry("q", "queued", barred="diverged"), ("diverged work", None, "owner", AT - 600 + 48 * H)),
                (entry("q", "queued", barred="redraw"), ("redraw", None, "tug", AT - 600 + 2 * H)),
                (entry("q", "queued", barred="migrating"), ("migrating", None, "owner", AT - 600 + 48 * H)),
                (entry("p", "parked", park={"row": "land", "actor": "owner", "says": "a person lands it", "at": AT}),
                 ("land", "land", "owner", AT + 48 * H)),
                (entry("p", "parked", park={"row": "ask", "actor": "owner", "says": "none is owed: the owner's word", "at": AT}),
                 ("ask", None, "owner", AT + 48 * H)),
                (entry("c", "reserved", claimed_at=AT - 60), ("claimed", None, "host", AT - 60 + 1800)),
                (entry("c", "reserved", claimed_at=AT - 2000), ("expired", "requeue", "tug", AT - 200 + 2 * H)),
                (entry("r", "running", started=AT - 60), ("running", None, "run", AT - 60 + 24 * H)),
                (entry("r", "running", started=AT - 9000, uncertain=True, unseen_s=2400), ("running", None, "run", AT - 9000 + 24 * H)),
                (entry("r", "running", uncertain=True, unseen_s=4000), ("dead", "requeue", "tug", AT - 400 + 2 * H)),
                (entry("r", "running", uncertain=True, unseen_s=4000, kind="finish"), ("dead-landing", "land", "tug", AT - 400 + 2 * H)),
                (entry("l", "landing", pr=1, **land), ("landing", "prove", "github", AT - 900 + 5400)),
                (entry("l", "landing", pr="2", **land), ("merged", "prove", "tug", AT - 60 + 2 * H)),
                (entry("l", "landing", pr=3, **land), ("stuck", "park", "tug", AT - 90 + 2 * H)),
                (entry("l", "landing", pr=4, **land), ("stuck", "park", "tug", AT + 2 * H)),
                (entry("l", "landing", pr=5, **land), ("red", "land", "tug", AT - 300 + 2 * H)),
                (entry("p", "parked", park={"row": "wake-spent", "at": AT - 5}), ("wake-spent", "resume", "skipper", AT - 5 + 48 * H)),
                (entry("p", "parked", park={"row": "G1", "at": AT - 5}, kind="finish"), ("G1", "land", "tug", AT - 5 + 2 * H)),
                (entry("p", "parked", kind="finish", ended_at=AT - 5), ("ending", None, "run", AT - 5 + 2 * H)),
                (entry("p", "parked", park={"row": "no such row", "at": 0}), ("no such row", "resume", "skipper", AT - 600 + 48 * H)),
                (entry("t", "transferring"), ("moving", None, "host", AT - 600 + 2 * H)),
                (entry("x", "a state to come"), ("unclassified", "resume", "skipper", AT - 600 + 48 * H))):
            with self.subTest(want=want):
                self.expect(e, *want)

    def test_an_answered_question_is_the_tugs_to_wake_and_only_on_a_fresh_whole_read(self):
        e = entry("ask", "parked", park={"row": "ask", "wake": "answer", "at": AT - 900}, kind="finish")
        waits, woken = ("ask", "resume", "owner", AT - 900 + 48 * H), ("answered", "resume", "tug", AT + 2 * H)
        reply = {"repo": "shop", "branch": e["branch"], "why": "reply"}
        for d, want in ((None, waits), ({"t": AT - 9, "asks": [], "ended": [reply]}, woken),
                        ({"t": AT - 9, "asks": [reply], "ended": [reply]}, waits),
                        ({"t": AT - 9, "asks": [], "ended": [reply], "partial": ["shop"]}, waits),
                        ({"t": AT - 9, "asks": [], "ended": [dict(reply, why="pr")]}, waits),
                        ({"t": AT - 9000, "asks": [], "ended": [reply]}, waits), ({"t": "x"}, waits), ([1], waits)):
            (self.T / "asks/asks.json").write_text(json.dumps(d))
            with self.subTest(d=d):
                self.expect(e, *want)
        (self.T / "asks/asks.json").write_text(json.dumps({"t": AT - 9, "asks": [], "ended": [reply]}))
        self.expect(dict(e, park=dict(e["park"], at=AT - 60)), "ask", "resume", "owner", AT - 60 + 48 * H)   # an older question's
        self.expect(dict(e, park=dict(e["park"], wake=None)), "ask", "land", "owner", AT - 900 + 48 * H)     # no answer wakes it

    def test_a_pass_logs_what_it_would_do_and_only_that(self):
        self.pulls = {7: pull()}
        self.queue(entry("a", "queued"), entry("b", "running", started=AT), entry("c", "landing", pr=7, launched_at=AT),
                   entry("d", "parked", park={"row": "unclassified", "at": AT}), dict(entry("old", "queued"), job_id=None))
        rc, out, err = self.helm({"dry": True})
        self.assertEqual((rc, err), (0, ""))
        rows = self.rows()
        self.assertEqual([(r["job"], r["move"], r["actor"], r["lease"], r["at"]) for r in rows[:-1]],
                         [("j-a", "claim", "host", 2, AT), ("j-c", "prove", "github", 2, AT), ("j-d", "resume", "skipper", 2, AT)])
        self.assertTrue(all(tug_score.good_prediction(r) and r["scope"] == "shop" for r in rows[:-1]))
        last = rows[-1]
        self.assertTrue(tug_score.good_pass(last))
        self.assertEqual((last["type"], last["steps"], last["unnamed"], last["github"]["cost"], last["github"]["remaining"], last["at"]),
                         ("pass", 5, ["j-d"], 1, 4000, AT))
        self.assertEqual(self.calls(), [[["tug", "pass", "--project", "shop", "--period", "600"], "tick"]])
        self.assertEqual((self.T / "log/tug/shop").glob("*.jsonl").__next__().stat().st_mode & 0o777, 0o600)

    def test_peek_takes_no_lease_and_logs_nothing(self):
        self.queue(entry("a", "queued"))
        rc, out, _ = self.helm({"dry": True, "peek": True})
        self.assertEqual((rc, self.calls()[0][0][-1], (self.T / "log").exists()), (0, "--dry-run", False))
        self.assertIn("2026-12-24-a", out)

    def test_a_failed_pass_is_logged_and_anothers_is_not(self):
        for got, rc, logged in (({"rc": 4, "err": "no home\n"}, 4, 1), ({"out": "torn"}, 4, 2), ({"rc": 1, "err": "Traceback\n"}, 4, 3),
                                ({"rc": 5, "err": "buildbox runs this scope's pass\n"}, 5, 3), ({"rc": 2, "err": "no berth\n"}, 2, 3)):
            self.queue(**{"pass": got})
            with self.subTest(got=got):
                self.assertEqual(self.helm({"dry": True})[0], rc)
                self.assertEqual(len(self.rows()) if (self.T / "log/tug/shop").exists() else 0, logged)
        self.assertTrue(all(r["type"] == "pass" and r["failed"] and tug_score.good_pass(r) for r in self.rows()))

    def test_github_unread_leaves_a_landing_waiting_and_says_so(self):
        self.pulls = None
        self.queue(entry("c", "landing", pr=7, launched_at=AT), entry("n", "landing", pr=8, slug=None, launched_at=AT))
        rc, out, _ = self.helm({"dry": True})
        self.assertEqual((rc, self.rows()[-1]["github"]["unread"], self.rows()[0]["row"]), (0, 2, "landing"))
        self.assertIn("GitHub unread for 2", out)

    def test_a_pass_ends_inside_its_period_and_never_overlaps_another(self):
        self.queue(entry("a", "queued"))
        with mock.patch.object(tug, "PASS_S", 1), mock.patch.object(tug, "read_prs", lambda *a: time.sleep(20)):
            began = time.monotonic()
            rc, _, err = self.helm({"dry": True})
        self.assertLess(time.monotonic() - began, 10)
        self.assertEqual((rc, "before its period ended" in err, "before its period ended" in self.rows()[-1]["failed"]), (4, True, True))
        self.assertTrue(self.rows()[-1]["cut"])
        def stalls(*_, **__):   # the short alarm starts here: the queue's own start may take longer than it
            signal.alarm(1)
            time.sleep(20)

        with mock.patch.object(tug, "PASS_S", 60), mock.patch.object(self.c, "api", self.real_api), \
                mock.patch.object(self.c, "token", lambda *a: "x"), mock.patch.object(tug, "ASKS_FRESH_S", 0), \
                mock.patch.object(self.c, "_gh_urlopen", side_effect=stalls) as network:
            self.queue(entry("c", "landing", pr=7, launched_at=AT))
            with mock.patch.object(tug, "read_prs", lambda e, _, real=tug.read_prs: real(e, time.time() + 60)):
                self.assertEqual(self.helm({"dry": True})[0], 4, "the core's api() takes no alarm for a failed read")
        network.assert_called_once()
        self.assertTrue(self.rows()[-1]["cut"])
        self.queue(entry("a", "queued"))
        with tug.alone("shop"):
            self.assertEqual(self.helm({"dry": True})[0], 5)
        self.assertEqual(self.helm({"dry": True})[0], 0, "the next pass starts clean")

    def test_every_word_of_the_table_is_one_the_ledger_can_show(self):
        table = tug._lib("holdcode.py")
        for name in list(table.ROWS) + list(table.STATES):
            for finish in (False, True):
                self.assertIn(table.tug_row(name, finish)["word"], tug_score.MOVES + (None,), name)

    def test_old_days_go_and_a_torn_last_line_never_eats_the_next(self):
        home = self.T / "log/tug/shop"
        home.mkdir(parents=True)
        for name in ("2020-01-01.jsonl", "notes.txt"):
            (home / name).write_text("{}\n")
        tug.append("shop", [{"type": "pass", "at": AT}], AT)
        day = next(home.glob("202[67]*.jsonl"))
        with open(day, "a") as f:
            f.write('{"type": "pa')
        tug.append("shop", [{"type": "pass", "at": AT + 1}], AT + 1)
        self.assertEqual(sorted(p.name for p in home.iterdir()), sorted([day.name, "notes.txt"]))
        self.assertEqual(json.loads(day.read_text().splitlines()[-1])["at"], AT + 1)


class Report(Case):
    SINCE = AT - 3600 + DAY

    def week(self, hit=10, of=10, every=600, gap=None, start=None):
        """A dry week: OF decisions, HIT of them followed by the move predicted, a pass every EVERY seconds."""
        moves = []
        for n in range(of):
            t, job = self.SINCE + 600 * (n + 1), {"job": "j%d" % n, "id": "e%d" % n}
            tug.append("shop", [dict(job, type="prediction", scope="shop", lease=1, move="claim", actor="host", at=t, deadline=t + H)], t)
            moves.append({"key": "fleet:k%d" % n, "id": job["id"], "job_id": job["job"], "at": t + 60, "move": "claim" if n < hit else "cancel",
                          "op": "claim" if n < hit else "cancel", "op_id": "o%d" % n, "actor": "sweep", "n": 2, "state": "claimed"})
        by_day = {}
        for t in range(start or self.SINCE - DAY, self.SINCE + 7 * DAY, every):
            if not gap or not gap[0] <= t < gap[1]:
                by_day.setdefault(t // DAY, []).append({"type": "pass", "scope": "shop", "at": t, "took_s": 9, "period_s": 600})
        for rows in by_day.values():
            tug.append("shop", rows, rows[0]["at"])
        self.log = {"word": "shop", "from": self.SINCE - 7 * DAY, "to": self.SINCE + 8 * DAY, "torn": 0, "rows": moves}

    def score(self, said=(), **a):
        self.queue(moves={"out": self.log}, publish=dict(said))
        with mock.patch.object(tug, "KEEP_DAYS", 10 ** 4):
            return self.helm(dict({"report": True, "since": self.SINCE}, **a))

    def test_the_three_verdicts_and_what_they_publish(self):
        for hit, word, result in ((8, "pass", "pass"), (5, "repeat", "off"), (3, "fail", "fail")):
            with self.subTest(hit=hit), mock.patch.object(self.c, "unattended_caller", lambda: None):
                for f in (self.T / "log").rglob("*.jsonl"):
                    f.unlink()
                self.week(hit)
                rc, out, err = self.score({"rc": 0}, publish=True, rollout=self.SINCE - DAY)
                self.assertEqual(rc, 0, out + err)
                self.assertIn("tug shop: %s" % word, out)
                self.assertIn("scored 10, matched %d" % hit, out)
                argv = self.calls()[-1][0]
                self.assertEqual(argv[:6] + argv[argv.index("--until"):][:2],
                                 ["tug", "publish", "tug-s2", "--project", "shop", "--result", "--until", str(self.SINCE + 7 * DAY)])
                self.assertEqual((argv[6], argv[argv.index("--why") + 1]), (result, "dry week: %d of 10 matched" % hit))

    def test_a_week_failed_for_its_passes_is_published_with_that_reason(self):
        self.week(9)
        self.spoil(1, failed="cut at 540 s", cut=True, took_s=540.1)
        with mock.patch.object(self.c, "unattended_caller", lambda: None):
            self.score({"rc": 0}, publish=True, rollout=self.SINCE - DAY)
        argv = self.calls()[-1][0]
        self.assertEqual((argv[6], argv[argv.index("--why") + 1]), ("fail", "dry week: a day over period; 9 of 10 matched"))

    def test_a_report_alone_writes_nothing_and_an_unattended_caller_never_publishes(self):
        self.week()
        self.assertEqual(self.score()[0], 0)
        with mock.patch.object(self.c, "unattended_caller", lambda: "REGATTA_UNATTENDED=x"):
            rc, _, err = self.score(publish=True, rollout=self.SINCE - DAY)
        self.assertEqual((rc, "a person's to publish" in err), (2, True))
        with mock.patch.object(self.c, "unattended_caller", lambda: None):
            self.assertEqual(self.score(publish=True)[0], 2, "no --rollout")
            self.assertEqual(self.score(publish=True, rollout=self.SINCE + 1)[0], 2, "a window before its rollout")
        self.assertEqual({c[0][1] for c in self.calls()}, {"moves"})

    def test_a_publications_exits_are_told_apart(self):
        self.week()
        with mock.patch.object(self.c, "unattended_caller", lambda: None):
            for rc, said in ((2, "changed no verdict"), (3, "not verified"), (4, "could not be told")):
                got, _, err = self.score({"rc": rc, "err": "the queue's own words"}, publish=True, rollout=self.SINCE - DAY)
                self.assertEqual((got, said in err, "the queue's own words" in err), (rc, True, True))

    def test_what_makes_a_week_unread_publishes_nothing(self):
        def change(**kw):
            self.log.update(kw)
        day = "log/tug/shop/" + time.strftime("%Y-%m-%d.jsonl", time.gmtime(self.SINCE + DAY))
        for name, args, spoil in (("a hole", {"gap": (self.SINCE + DAY, self.SINCE + DAY + 2 * H)}, None),
                                  ("a torn move", {}, lambda: change(torn=1)), ("a log cut short", {}, lambda: change(to=self.SINCE + DAY)),
                                  ("a log that starts late", {}, lambda: change(**{"from": self.SINCE + 1})),
                                  ("a torn row", {}, lambda: (self.T / day).write_text((self.T / day).read_text() + "{torn\n"))):
            with self.subTest(name), mock.patch.object(self.c, "unattended_caller", lambda: None):
                for f in (self.T / "log").rglob("*.jsonl"):
                    f.unlink()
                self.week(**args)
                if spoil:
                    spoil()
                rc, out, err = self.score(publish=True, rollout=self.SINCE - DAY)
                self.assertEqual((rc, "shop: unread" in out, "says nothing" in err), (4, True, True), out + err)
        self.assertNotIn("publish", {c[0][1] for c in self.calls()})

    def spoil(self, days, **mark):
        """DAYS of the week's passes, from its second day on, MARKed."""
        for n in range(1, days + 1):
            f = self.T / "log/tug/shop" / time.strftime("%Y-%m-%d.jsonl", time.gmtime(self.SINCE + n * DAY))
            f.write_text("".join(json.dumps(dict(json.loads(x), **mark)) + "\n" for x in f.read_text().splitlines()))

    def test_a_day_of_cut_passes_fails_and_a_day_of_failed_ones_is_unread(self):
        cut = {"failed": "cut at 540 s", "cut": True, "took_s": 540.1}
        for mark, word, slow, failed in ((cut, "fail", 144, 144), ({"failed": "no home"}, "unread", 0, 144)):
            with self.subTest(word):
                for f in (self.T / "log").rglob("*.jsonl"):
                    f.unlink()
                self.week()
                self.spoil(1, **mark)
                out = self.score()[1]
                self.assertIn("shop: %s" % word, out)
                self.assertIn("passes 1008, %d past their period, %d failed" % (slow, failed), out)

    def test_hours_of_cut_passes_leave_a_hole(self):
        self.week()
        for n in range(1, 7):
            f = self.T / "log/tug/shop" / time.strftime("%Y-%m-%d.jsonl", time.gmtime(self.SINCE + n * DAY))
            rows = [json.loads(x) for x in f.read_text().splitlines()]
            f.write_text("".join(json.dumps(dict(r, cut=True, failed="cut", took_s=540.1) if i < 12 else r) + "\n" for i, r in enumerate(rows)))
        out = self.score()[1]
        self.assertIn("shop: unread", out)
        self.assertIn("6 holes", out)

    def test_a_publication_that_outlasts_its_bound_says_what_to_ask_and_keeps_the_report(self):
        self.week()
        self.queue(moves={"out": self.log})
        res = tug.report("shop", self.SINCE, [])
        with mock.patch.object(self.c, "unattended_caller", lambda: None), \
                mock.patch.object(tug, "queue", mock.Mock(side_effect=tug.Stop(4, "TimeoutExpired"))):
            rc, said = tug.publish("shop", res, self.SINCE - DAY)
        self.assertEqual((rc, "tug receipt" in said[-1]), (4, True))
        self.assertGreater(tug.PUBLISH_S, 45 * 60)

    def test_a_torn_row_the_week_before_is_that_weeks(self):
        self.week()
        day = self.T / "log/tug/shop" / time.strftime("%Y-%m-%d.jsonl", time.gmtime(self.SINCE - DAY))
        day.write_text("{torn\n" + day.read_text())
        self.assertIn("shop: pass", self.score()[1])

    def test_another_berths_log_fills_this_ones_hole(self):
        gap = (self.SINCE + DAY, self.SINCE + 2 * DAY)
        self.week(gap=gap)
        self.assertIn("shop: unread", self.score()[1])
        with mock.patch.object(self.c, "LOG_DIR", self.T / "other"):
            tug.append("shop", [{"type": "pass", "scope": "shop", "at": t, "took_s": 9, "period_s": 600} for t in range(gap[0], gap[1], 600)], gap[0])
        self.assertIn("shop: pass", self.score(log=[str(self.T / "other/tug/shop")])[1])
        self.assertEqual(self.score(log=[str(self.T / "nowhere")])[0], 4)


class Plist(unittest.TestCase):
    def test_the_job_is_printed_with_the_scopes_word_and_the_tugs_period(self):
        with tempfile.TemporaryDirectory() as t:
            name = "harbour-nine"
            reg = Path(t, "repos.json")
            reg.write_text(json.dumps({"repos": {}, "scopes": {name: {"repos": ["nine"], "confidential": True}}}))
            env = dict(os.environ, CLAUDE_REPOS_JSON=str(reg), PYTHONDONTWRITEBYTECODE="1")
            p = subprocess.run(["sh", str(M / "install.sh"), "--plist-tug", name], env=env, capture_output=True, stdin=subprocess.DEVNULL)
            self.assertEqual(p.returncode, 0, p.stderr)
            import plistlib
            d, c = plistlib.loads(p.stdout), helmlib._common()
            word = c.scope_marker(name)[len(c.SCOPE_MARK):]
            self.assertEqual((d["Label"], d["StartInterval"], d["ProgramArguments"][-4:]),
                             ("dev.regatta.helm.tug." + word, tug.PERIOD_S, ["tug", "--dry", "--project", word]))
            self.assertNotIn(name.encode(), p.stdout)
            p = subprocess.run(["sh", str(M / "install.sh"), "--plist-tug", "nosuch"], env=env, capture_output=True, stdin=subprocess.DEVNULL)
            self.assertEqual((p.returncode, p.stdout), (1, b""))


if __name__ == "__main__":
    unittest.main()
