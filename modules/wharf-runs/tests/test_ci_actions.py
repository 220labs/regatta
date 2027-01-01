#!/usr/bin/env python3
"""park-wakes-redo S41 and S42: bounded answers and whole listings from GitHub Actions (bin/ci_actions.py). The answers'
gh is a stand-in on PATH, the listings' a table in memory. No network, no login. Run by test_main_red.sh, or alone. Every
name and number is synthetic."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import ci_actions as ca

JOB, RUN, SECRET = 71, 900, "hush-hush"
ROW = {"id": JOB, "run_id": RUN, "run_attempt": 2, "status": "completed", "conclusion": "failure"}
NOISE = ("GH_DEBUG", "DEBUG", "GH_FORCE_TTY", "CLICOLOR_FORCE")
SAID = {"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"}
# It logs its arguments and gh's switches, holds a lock for as long as it or a child of it lives, then answers as the
# case's plan says. A `child` keeps both pipes open long after the script itself has ended.
GH = r'''#!%s
import fcntl, json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
hold = open(os.path.join(here, "alive"), "w")
fcntl.flock(hold, fcntl.LOCK_SH)
with open(os.path.join(here, "calls"), "a") as f:
    told = {k: v for k, v in os.environ.items() if k.startswith("GH_") or k in ("DEBUG", "CLICOLOR_FORCE")}
    f.write(json.dumps([sys.argv[1:], told]) + "\n")
with open(os.path.join(here, "plan.json")) as f:
    plan = json.load(f)
part = plan["log" if "/logs" in sys.argv[2] else "json"]
if part.get("old") and "--allow-escape-sequences" in sys.argv:
    sys.exit("unknown flag: --allow-escape-sequences")
if part.get("child") and not os.fork():
    time.sleep(120)
    os._exit(0)
if part.get("flood"):
    while True:
        os.write(2, b"x" * 4096)
if part.get("file"):
    with open(part["file"], "rb") as f:
        sys.stdout.buffer.write(f.read())
    sys.stdout.flush()
sys.stderr.write(part.get("err", ""))
sys.exit(part.get("rc", 0))
'''


class Kept(subprocess.Popen):
    made: list = []

    def __init__(self, *args, **kwargs):
        self.made.append(self)
        super().__init__(*args, **kwargs)


class Bounded(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name)
        (self.t / "gh").write_text(GH % sys.executable)
        (self.t / "gh").chmod(0o755)
        Kept.made.clear()
        for p in (patch.dict(os.environ, dict({k: "1" for k in NOISE}, PATH="%s:%s" % (self.t, os.environ["PATH"]))),
                  patch.object(subprocess, "Popen", Kept)):
            p.start()
            self.addCleanup(p.stop)
        for name in [k for k in os.environ if k.startswith("GH_") and k not in NOISE]:
            del os.environ[name]   # the caller's own; patch.dict puts it back
        self.gh = ca.Actions("sam/shop", time.monotonic() + 60)

    def plan(self, log=b"", job=ROW, **ways):
        """The stand-in's answers: JOB as JSON (bytes as they are) and LOG's bytes, ended in one of the script's WAYS."""
        plan = {}
        for name, body in (("json", job if isinstance(job, bytes) else json.dumps(job).encode()), ("log", log)):
            (self.t / name).write_bytes(body)
            plan[name] = dict(ways if name == "log" else {}, file=str(self.t / name))
        (self.t / "plan.json").write_text(json.dumps(plan))

    def calls(self):
        with contextlib.suppress(FileNotFoundError):
            return [json.loads(line)[0] for line in (self.t / "calls").read_text().splitlines()]
        return []

    def refused(self, want, call, *args, **query):
        with self.assertRaises(ca.Unknown) as got:
            call(*args, **query)
        self.assertIn(want, str(got.exception))
        self.assertNotIn(SECRET, str(got.exception))

    def log(self):
        return self.gh.log(JOB, RUN, 2)

    def nothing_left(self):
        """Every gh is reaped, and no child of one still holds the stand-in's lock (its own sleep is two minutes)."""
        self.assertNotIn(None, [p.returncode for p in Kept.made])
        with open(self.t / "alive", "r+") as f:   # there: the stand-in had started
            for _ in range(100):
                with contextlib.suppress(BlockingIOError):
                    return fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                time.sleep(0.05)
        self.fail("a process of the call is still running")

    def test_a_log_at_the_limit_is_whole_and_one_byte_more_is_unknown(self):
        raw = "\ufeffcaf\u00e9\r\n\x1b[31mFAIL\x1b[0m\n".encode()
        raw += b"x" * (ca.MAX_BYTES - len(raw))
        self.plan(raw)
        got = self.log()
        self.assertEqual((got.job, got.sha256, got.text == raw.decode()), (ROW, hashlib.sha256(raw).hexdigest(), True))
        self.assertEqual(self.calls()[1], ["api", "repos/sam/shop/actions/jobs/71/logs", "--method", "GET", "--hostname",
                                           "github.com", "--allow-escape-sequences"])
        self.assertEqual(json.loads((self.t / "calls").read_text().splitlines()[1])[1], SAID)
        self.plan(raw + b"x", child=True)
        self.refused("past %d bytes" % ca.MAX_BYTES, self.log)
        self.nothing_left()

    def test_json_has_the_same_limit_and_must_be_an_object(self):
        body = json.dumps(ROW).encode()
        self.plan(job=body + b" " * (ca.MAX_BYTES - len(body)))
        self.assertEqual(self.gh.json("actions/jobs/71"), ROW)
        self.plan(job=body + b" " * (ca.MAX_BYTES - len(body) + 1))
        self.refused("past", self.gh.json, "actions/jobs/71")
        for bad in (b"", b"{", b"[]", b'{"a": "\xff"}', b"[" * 200_000):
            self.plan(job=bad)
            self.refused("no JSON object", self.gh.json, "actions/jobs/71")

    def test_a_stderr_flood_ends_the_call_and_the_process(self):
        self.plan(b"ok\n", flood=True, child=True)
        self.refused("gh's stderr is past", self.log)
        self.nothing_left()

    def test_a_pipe_a_child_holds_open_ends_at_the_deadline_with_no_partial_log(self):
        self.plan(b"half a log\n", child=True)
        real, late = time.monotonic, []

        def clock():   # the log's own call has started: a third of a second is left, then none, however slow the host is
            if len(self.calls()) < 2:
                return real()
            late.append(True)
            return self.gh.until - (0.3 if len(late) == 1 else 0)

        with patch.object(ca, "time", SimpleNamespace(monotonic=clock)):
            self.refused(ca.OUT_OF_TIME, self.log)
        self.assertGreater(len(late), 1)
        self.nothing_left()

    def test_calls_share_one_deadline_and_none_starts_past_it(self):
        self.plan(b"ok\n")
        real, late = time.monotonic, []
        with patch.object(ca, "time", SimpleNamespace(monotonic=lambda: self.gh.until if late else real())):
            self.gh.job(JOB, RUN, 2)
            late.append(True)
            self.refused(ca.OUT_OF_TIME, self.log)
        self.assertEqual(len(self.calls()), 1)

    def test_a_log_that_is_not_text_or_is_empty_is_unknown(self):
        for raw, want in ((b"ok \xff\n", "not UTF-8"), (b" \n", "empty")):
            self.plan(raw)
            self.refused(want, self.log)

    def test_a_refusal_says_its_status_and_never_ghs_words(self):
        for err, want in (("gh: HTTP 410\n", "gone, or not this login's to read (HTTP 410)"),
                          ("gh: Not Found (HTTP 404)\n", "HTTP 404"),
                          ("gh: Resource not accessible by %s (HTTP 403)\n" % SECRET, "refused (auth, HTTP 403)"),
                          ("gh: API rate limit exceeded for %s (HTTP 403)\n" % SECRET, "refused (rate limit, HTTP 403)"),
                          ("%s\n" % SECRET, "refused (exit 1)")):
            self.plan(b"a part of it %s\n" % SECRET.encode(), rc=1, err=err)
            self.refused(want, self.log)

    def test_a_replaced_or_running_job_is_unknown_and_its_log_is_never_asked_for(self):
        for other, want in ((dict(ROW, id=72), "not that run"), (dict(ROW, run_id=901), "not that run"),
                            (dict(ROW, run_attempt=3), "not that run"), ({}, "not that run"),
                            (dict(ROW, status="in_progress"), "not ended")):
            self.plan(b"ok\n", job=other)
            self.refused(want, self.log)
        self.assertFalse([c for c in self.calls() if c[1].endswith("/logs")])

    def test_an_older_gh_is_asked_again_without_the_flag(self):
        self.plan(b"ok\n", old=True)
        self.assertEqual(self.log().text, "ok\n")

    def test_no_other_repository_path_or_query_reaches_gh(self):
        for slug in ("shop", "sam/..", "sam/shop/x", "{owner}/{repo}", "-x/shop", "sam/shop\n", None):
            self.refused("no repository", ca.Actions, slug, 0)
        for path in ("", "actions/jobs/0", "actions/jobs/71/logs", "actions/jobs/71/../../x", "actions/runs/9/rerun",
                     "commits/main/status", "actions/jobs/71\n", "/user", None):
            self.refused("no path", self.gh.json, path)
        for query in ({"q": "x"}, {"page": "1&x=2"}, {"event": "issues"}, {"head_sha": "abc"}, {"created": ">2026-01-01"},
                      {"branch": None}, {"branch": ["x"]}, {"branch": "x\udcff"}, {"page": True}):
            self.refused("no query", self.gh.json, "actions/workflows/check.yml/runs", **query)
        for ids in ((True, RUN, 2), (1.5, RUN, 2), ("71", RUN, 2), (JOB, 0, 2)):
            self.refused("number", self.gh.log, *ids)
        self.assertEqual(self.calls(), [])
        self.plan(job={"total_count": 0, "workflow_runs": []})
        self.gh.json("actions/workflows/check.yml/runs", branch="a&b", created="2026-12-01T00:00:00Z..2026-12-02T00:00:00Z")
        self.assertEqual(self.calls()[0][1], "repos/sam/shop/actions/workflows/check.yml/runs?branch=a%26b"
                         "&created=2026-12-01T00%3A00%3A00Z..2026-12-02T00%3A00%3A00Z")

    def test_a_gh_that_does_not_start_is_unknown(self):
        with patch.dict(os.environ, {"PATH": str(self.t / "none")}):
            self.refused("did not start (FileNotFoundError)", self.gh.job, JOB, RUN, 2)

    def test_every_start_of_gh_counts_against_one_bound(self):
        self.plan(b"ok\n", old=True)
        with patch.object(ca, "MAX_REQUESTS", 4):
            self.log()   # the job's row, the log refused for its flag, the log
            self.gh.job(JOB, RUN, 2)
            self.refused("out of requests (4)", self.gh.job, JOB, RUN, 2)
        self.assertEqual(len(self.calls()), 4)

    def test_a_listing_the_deadline_cuts_gives_no_first_page(self):
        self.plan(job={"total_count": 150, "jobs": [{"id": n + 1, "run_id": RUN, "run_attempt": 2} for n in range(100)]})
        real = time.monotonic
        with patch.object(ca, "time", SimpleNamespace(
                monotonic=lambda: self.gh.until if len(self.calls()) == 1 and Kept.made[0].returncode is not None else real())):
            self.refused(ca.OUT_OF_TIME, self.gh.jobs, RUN, 2)
        self.assertEqual(len(self.calls()), 1)


HEAD, DAY = "a" * 40, ca.at("2026-12-01T00:00:00Z")


def run(n, second, **other):
    return dict({"id": n, "run_number": n, "run_attempt": 1, "event": "push", "head_branch": "main", "head_sha": HEAD,
                 "status": "completed", "conclusion": "success", "created_at": ca._stamp(second)}, **other)


class Site:
    """GitHub's listings over ROWS, newest first, with its two limits: no row past 1,000, no count past 2,500. BEND
    changes the N-th answer's body in place."""
    def __init__(self, rows, key="workflow_runs"):
        self.rows, self.key, self.asked, self.bend = rows, key, [], lambda n, body: None

    def __call__(self, path, *flags):
        path, _, query = path.partition("?")
        q = dict(parse_qsl(query))
        self.asked.append((path, dict(q)))
        page, per = int(q.pop("page")), int(q.pop("per_page"))
        first, last = q.pop("created", "..~").split("..")
        q.pop("filter", None)
        rows = [r for r in self.rows if first <= r.get("created_at", "") <= last
                and all(r["head_branch" if k == "branch" else k] == v for k, v in q.items())]
        rows.sort(key=lambda r: r["id"], reverse=True)
        past = page * per > 1000
        body = {"total_count": 0 if past else min(len(rows), 2500), self.key: [] if past else rows[(page - 1) * per:page * per]}
        self.bend(len(self.asked), body)
        return 0, json.dumps(body).encode(), b""


class Listed(unittest.TestCase):
    refused = Bounded.refused

    def site(self, rows, key="workflow_runs", bend=None):
        self.gh, site = ca.Actions("sam/shop", time.monotonic() + 60), Site(rows, key)
        site.bend = bend or site.bend
        self.gh._run = site
        return site

    def window(self, first, last, **other):
        return self.gh.runs("check.yml", "push", created=(ca._stamp(DAY + first), ca._stamp(DAY + last)), **other)

    def windows(self, site):
        """The windows read to their end, in seconds of DAY: those not halved again."""
        asked = [tuple(ca.at(x) - DAY for x in q["created"].split("..")) for _, q in site.asked if q["page"] == "1"]
        return sorted(w for w in asked if not any(o != w and w[0] <= o[0] and o[1] <= w[1] for o in asked))

    def test_1500_runs_come_whole_from_halves_that_share_no_second(self):
        rows = [run(n + 1, DAY + n) for n in range(1500)]
        beside = [run(9001, DAY - 1), run(9002, DAY + 1500), run(9003, DAY + 5, event="schedule"),
                  run(9004, DAY + 5, head_branch="other")]
        site = self.site(rows + beside)
        self.assertTrue(self.window(0, 1499, branch="main") == rows)   # assertEqual would spend minutes in its diff
        self.assertEqual(self.windows(site), [(0, 749), (750, 1499)])

    def test_a_count_github_caps_is_met_by_more_rows_and_never_by_fewer(self):
        rows = [run(n + 1, DAY + n) for n in range(3000)]
        self.site(rows)
        self.assertTrue(self.window(0, 2999) == rows)

        def lose(n, body):   # each half says it is empty
            if n > 1:
                body["total_count"] = 0
                body["workflow_runs"] = []
        self.site(rows, bend=lose)
        self.refused("do not add up", self.window, 0, 2999)

    def test_halves_that_hold_one_run_more_than_the_whole_are_refused(self):
        self.site([run(n + 1, DAY + n) for n in range(1500)], bend=lambda n, body: n == 1 and body.update(total_count=1499))
        self.refused("do not add up", self.window, 0, 1499)

    def test_halves_that_hold_one_run_less_than_the_whole_are_refused(self):
        def drop(n, body):
            if n == 2:
                body["total_count"] -= 1
            if n == 9:
                body["workflow_runs"].pop()
                body["total_count"] -= 1
            elif 2 < n < 9:
                body["total_count"] -= 1
        site = self.site([run(n + 1, DAY + n) for n in range(1500)], bend=drop)
        self.refused("do not add up", self.window, 0, 1499)
        self.assertEqual(len(site.asked), 17)

    def test_a_second_holds_1000_runs_and_no_more(self):
        rows = [run(n + 1, DAY + 5) for n in range(1001)]
        self.site(rows[:1000])
        self.assertEqual(len(self.window(5, 5)), 1000)
        self.site(rows)
        self.refused("in one second", self.window, 0, 9)

    def test_a_window_is_halved_so_often_and_no_more(self):
        self.site([run(n + 1, DAY) for n in range(1001)])
        with patch.object(ca, "MAX_DEPTH", 3):
            self.refused("halved 3 times", self.window, 0, 1000)

    def test_a_page_that_is_short_long_changed_or_moved_is_refused(self):
        rows = [run(n + 1, DAY + n) for n in range(150)]
        for want, bend in (
                ("not whole", lambda n, body: n == 1 and body["workflow_runs"].pop()),
                ("not whole", lambda n, body: n == 2 and body["workflow_runs"].pop()),
                ("not whole", lambda n, body: n == 2 and body["workflow_runs"].append(rows[0])),
                ("changed while", lambda n, body: n == 2 and body.update(total_count=151)),
                ("changed while", lambda n, body: n == 2 and body.update(total_count=0, workflow_runs=[])),
                ("repeats a row", lambda n, body: n == 2 and body["workflow_runs"].__setitem__(0, rows[149]))):
            self.site(rows, bend=bend)
            self.refused(want, self.window, 0, 149)
        self.site(rows, bend=lambda n, body: body["workflow_runs"].reverse())
        self.assertEqual(self.window(0, 149), rows)

    def test_a_count_or_an_id_that_is_no_number_is_refused(self):
        for bad in ({"total_count": -1}, {"total_count": True}, {"total_count": "1"}, {"total_count": None},
                    {"workflow_runs": None}, {"workflow_runs": [7]}, {"workflow_runs": [{}]},
                    *({"workflow_runs": [run(n, DAY)]} for n in (0, -1, True, "7", 1.5))):
            self.site([run(1, DAY)], bend=lambda n, body, bad=bad: body.update(bad))
            self.refused("does not read", self.window, 0, 9)

    def test_a_run_not_of_what_was_asked_for_is_refused(self):
        for want, other in (("outside the window", {"created_at": ca._stamp(DAY + 10)}), ("a time", {"created_at": None}),
                            ("not of what", {"event": "schedule"}), ("not of what", {"head_branch": "x"}),
                            ("not of what", {"head_sha": "b" * 40}), ("not of what", {"run_number": 0}),
                            ("not of what", {"run_attempt": None})):
            self.site([run(1, DAY)], bend=lambda n, body, other=other: body["workflow_runs"][0].update(other))
            self.refused(want, self.window, 0, 9, branch="main", head_sha=HEAD)

    def test_an_exact_heads_runs_come_in_every_state_and_need_no_window(self):
        rows = [run(1, DAY, event="pull_request", conclusion="failure"),
                run(2, DAY, event="pull_request", status="queued", conclusion=None)]
        site = self.site(rows + [run(3, DAY, event="pull_request", head_sha="b" * 40)])
        self.assertEqual(self.gh.runs("check-linux.yml", "pull_request", head_sha=HEAD), rows)
        self.assertEqual(site.asked, [("actions/workflows/check-linux.yml/runs", {
            "event": "pull_request", "head_sha": HEAD, "per_page": "100", "page": "1"})])
        self.site([run(n + 1, DAY) for n in range(1001)])
        self.refused("more than 1000 rows", self.gh.runs, "check.yml", "push", head_sha=HEAD)

    def test_nothing_is_asked_without_a_head_or_a_window_that_reads(self):
        site = self.site([])
        self.refused("neither a head", self.gh.runs, "check.yml", "push", branch="main")
        self.refused("ends before", self.window, 1, 0)
        for bad in ("2026-02-30T00:00:00Z", "2026-12-01", "2026-12-01T00:00:00+00:00", None):
            self.refused("a time", self.gh.runs, "check.yml", "push", created=(bad, "2026-12-01T00:00:00Z"))
        self.refused("no query", self.gh.runs, "check.yml", None, head_sha=HEAD)
        self.assertEqual(site.asked, [])
        self.assertEqual(self.window(0, 0), [])

    def test_the_comparisons_window_is_a_week_either_side_and_ends_now(self):
        self.assertEqual(ca.around("2026-12-10T01:02:03Z", "2026-12-30T00:00:00Z"),
                         ("2026-12-03T01:02:03Z", "2026-12-17T01:02:03Z"))
        self.assertEqual(ca.around("2026-12-10T01:02:03Z", "2026-12-11T00:00:00Z")[1], "2026-12-11T00:00:00Z")
        self.refused("later than", ca.around, "2026-12-10T01:02:03Z", "2026-12-10T01:02:02Z")
        self.refused("a time", ca.around, "0001-01-01T00:00:00Z", "2026-12-10T01:02:02Z")

    def answers(self, **bodies):
        """A run's own addresses: BODIES by the last part of the path, `run` for the run itself."""
        def said(path, *flags):
            self.assertTrue(path.startswith("actions/runs/900"))
            return 0, json.dumps(bodies["run" if path.endswith("/900") else "a" + path.rsplit("/", 1)[1]]).encode(), b""
        self.site([])
        self.gh._run = said

    def test_a_runs_attempts_are_each_read_from_their_own_address(self):
        one, two, three = (run(900, DAY, run_attempt=n, conclusion=c) for n, c in ((1, "failure"), (2, "cancelled"), (3, None)))
        self.answers(run=three, a1=one, a2=two, a3=three)
        self.assertEqual(self.gh.attempts(900), [one, two, three])
        self.assertEqual((self.gh.run(900), self.gh.run(900, 1)), (three, one))
        for want, bad in (("not that run", dict(two, id=901)), ("not that run", dict(two, run_attempt=3)),
                          ("not that run", dict(two, run_number=None)), ("not of one run", dict(two, head_sha="b" * 40)),
                          ("not of one run", dict(two, run_number=7))):
            self.answers(run=three, a1=one, a2=bad, a3=three)
            self.refused(want, self.gh.attempts, 900)
        for ids in ((True,), ("900",), (900, 0), (900, True)):
            self.refused("number", self.gh.run, *ids)

    def test_a_run_started_again_while_its_attempts_are_read_is_refused(self):
        now = [2, 3]
        self.site([])
        self.gh._run = lambda path, *flags: (0, json.dumps(run(900, DAY, run_attempt=(
            now.pop(0) if path.endswith("/900") else int(path.rsplit("/", 1)[1])))).encode(), b"")
        self.refused("started again", self.gh.attempts, 900)

    def test_an_attempts_jobs_come_as_listed_a_kept_ones_copy_too_and_none_of_a_later_attempt(self):
        rows = [{"id": 80, "run_id": RUN, "run_attempt": 2, "status": "completed", "started_at": "2026-12-01T00:00:00Z"},
                {"id": 81, "run_id": RUN, "run_attempt": 2, "status": "in_progress", "started_at": "2026-12-01T03:00:00Z"}]
        site = self.site(rows, "jobs")
        self.assertEqual(self.gh.jobs(RUN, 2), rows)
        self.assertEqual(site.asked[0][0], "actions/runs/900/attempts/2/jobs")
        self.refused("not of that run attempt", self.gh.jobs, RUN, 1)
        self.site([dict(rows[0], run_id=901)], "jobs")
        self.refused("not of that run attempt", self.gh.jobs, RUN, 2)
        self.refused("number", self.gh.jobs, RUN, None)

    def test_a_commits_statuses_and_check_runs_come_whole(self):
        rows = [{"id": n + 1, "context": "c%d" % n, "state": "pending"} for n in range(101)]
        self.site(rows, "statuses", bend=lambda n, body: body.update(sha=HEAD))
        self.assertEqual(self.gh.statuses(HEAD), rows)
        self.site(rows, "statuses", bend=lambda n, body: body.update(sha=HEAD if n == 1 else "b" * 40))
        self.refused("another commit", self.gh.statuses, HEAD)
        rows = [{"id": 1, "head_sha": HEAD, "status": "queued"}, {"id": 2, "head_sha": HEAD, "status": "completed"}]
        site = self.site(rows, "check_runs")
        self.assertEqual((self.gh.check_runs(HEAD), self.gh.check_runs(HEAD, "latest")), (rows, rows))
        self.assertEqual([q["filter"] for _, q in site.asked], ["all", "latest"])
        self.refused("no query", self.gh.check_runs, HEAD, "newest")
        self.site([dict(rows[0], head_sha="b" * 40)], "check_runs")
        self.refused("another commit", self.gh.check_runs, HEAD)


if __name__ == "__main__":
    unittest.main()
