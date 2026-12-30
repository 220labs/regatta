#!/usr/bin/env python3
"""park-wakes-redo S51: which run of main a comparison or a release is judged by (bin/ci_main.py). GitHub is a table in
memory behind the real ci_actions listings, main a real scratch repository. No network, no login. Run by test_main_red.sh,
or alone. S40's saved nights are replayed with the rows it left out made up from their names; the rest is synthetic."""
from __future__ import annotations

import copy
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "bin"), str(HERE)]
import ci_actions as ca  # noqa: E402
import ci_examples as ce  # noqa: E402
import ci_main as cm  # noqa: E402

SLUG, IDS = "acme/widget", ("alpha", "beta")
NOW, FAILED = "2026-12-20T00:00:00Z", "2026-12-15T12:00:00Z"
SKIPS = (cm.PLAN, cm.TWIN_PLAN, cm.TWIN_SUITE, cm.UNFILLED, "carry", "macos (advisory)")


def stamp(day: float, minutes: int = 0) -> str:
    return ca._stamp(ca.at("2026-12-01T00:00:00Z") + int((day - 1) * 86400) + minutes * 60)


class Hub(ca.Actions):
    """The real listings, over runs and jobs held here."""

    def __init__(self) -> None:
        super().__init__(SLUG, time.monotonic() + 3600)
        self.table: dict = {}   # run id -> [(row, jobs) of each attempt]
        self.asked: list = []
        self.hidden: set = set()   # runs no listing shows
        self.backwards = False
        self.after_jobs = None   # what happens on GitHub once a run's jobs were read

    def json(self, path: str, **query: object) -> dict:
        self.asked.append(path)
        self.requests += 1
        m = re.fullmatch(r"actions/runs/(\d+)(?:/attempts/(\d+)(/jobs)?)?", path)
        if m:
            tries = self.table[int(m.group(1))]
            row, jobs = tries[int(m.group(2) or len(tries)) - 1]
            if not m.group(3):   # an attempt's address may give its own creation, a second late even for the first
                late = {"created_at": ca._stamp(ca.at(row["run_started_at"]) + 1)} if m.group(2) else {}
                return {**copy.deepcopy(row), **late}
            page = self.page(jobs, "jobs", query)
            if self.after_jobs:
                self.after_jobs()
            return page
        first, last = query["created"].split("..")
        rows = [t[-1][0] for rid, t in self.table.items() if rid not in self.hidden]
        rows = [r for r in rows if r["event"] == query["event"] and first <= r["created_at"] <= last]
        return self.page(sorted(rows, key=lambda r: r["id"], reverse=self.backwards), "workflow_runs", query)

    @staticmethod
    def page(rows: list, key: str, query: dict) -> dict:
        at = (query["page"] - 1) * query["per_page"]
        return {"total_count": len(rows), key: copy.deepcopy(rows[at:at + query["per_page"]])}

    def job(self, row: dict, name: str, conclusion: "str | None" = "success", start: "str | None" = None) -> dict:
        self.jobs_made = getattr(self, "jobs_made", 7000) + 1
        start = start or row["run_started_at"]
        return {"id": self.jobs_made, "run_id": row["id"], "run_attempt": row["run_attempt"], "head_sha": row["head_sha"],
                "name": name, "status": "completed" if conclusion else "in_progress", "conclusion": conclusion,
                "started_at": start, "completed_at": ca._stamp(ca.at(start) + 600) if conclusion else None}

    def add(self, number: int, sha: str, day: float, *, event: str = "schedule", conclusion: "str | None" = "success",
            jobs: "dict | None" = None, again: bool = False, **over: object) -> dict:
        """A run, or with AGAIN the next attempt of run NUMBER. JOBS maps each name to its conclusion."""
        rid = 1000 - number   # an id says nothing of the order
        tries = self.table.setdefault(rid, [])
        assert bool(tries) == again
        row = {"id": rid, "run_number": number, "run_attempt": len(tries) + 1, "event": event, "head_branch": "main",
               "head_sha": sha, "path": cm.WORKFLOW, "repository": {"full_name": SLUG}, "head_repository": {"full_name": SLUG},
               "status": "completed" if conclusion else "in_progress", "conclusion": conclusion,
               "created_at": tries[0][0]["created_at"] if again else stamp(day), "run_started_at": stamp(day),
               "updated_at": stamp(day, 60), **over}
        tries.append((row, [self.job(row, n, c) for n, c in (jobs if jobs is not None else night()).items()]))
        return row

    def push(self, number: int, sha: str, day: float, **over: object) -> dict:
        return self.add(number, sha, day, **{"event": "push", "conclusion": "skipped", "jobs": dict.fromkeys(SKIPS, "skipped"),
                                             **over})


def night(ids: tuple = IDS, red: tuple = ()) -> dict:
    """A weekday's jobs."""
    return {cm.PLAN: "success", **{"nightly-linux (%s)" % i: "failure" if i in red else "success" for i in ids},
            "check (nightly the macOS share)": "success", **dict.fromkeys((cm.TWIN_PLAN, cm.TWIN_SUITE, "carry"), "skipped")}


def extra(jobs: dict, **ends: object) -> dict:
    """JOBS with the ends of some of them changed or added, each by a short name."""
    return {**jobs, **{{"plan": cm.PLAN, "alpha": "nightly-linux (alpha)", "twin": cm.TWIN_PLAN,
                        "suite": "suite (alpha)"}[k]: v for k, v in ends.items()}}


def sunday(conclusion: "str | None" = "success", parts: int = 3) -> dict:
    return {**dict.fromkeys(SKIPS, "skipped"), **{"check (nightly %d/%d)" % (k, parts): conclusion for k in range(1, parts + 1)}}


class Main(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.wt = Path(tmp.name) / "repo"
        cls.git("init", "-q", "-b", "main", str(cls.wt), at=".")
        cls.c = [cls.commit("one\n# " + "\u2014" * 3)]   # a list of its own, its comment not ASCII
        for n in range(1, 6):
            cls.c.append(cls.commit("# the list\n alpha # first\n\nbeta\n", cls.c[-1], n))
        cls.side = cls.commit("alpha\nbeta\n", cls.c[1], 99)   # off main's line
        cls.twice = cls.commit("alpha\nbeta\nalpha\n", cls.c[5], 7)

    @classmethod
    def git(cls, *args: str, at: "str | None" = None, stdin: str = "") -> str:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        who = {"GIT_%s_%s" % (w, k): v for w in ("AUTHOR", "COMMITTER") for k, v in (
            ("NAME", "CI"), ("EMAIL", "ci"), ("DATE", "2026-01-01T00:00:00Z"))}   # a commit's date must decide nothing
        return subprocess.run(("git", "-C", at or str(cls.wt), *args), input=stdin, text=True, check=True, capture_output=True,
                              env=dict(env, GIT_CONFIG_GLOBAL=os.devnull, **who)).stdout.strip()

    @classmethod
    def commit(cls, ids: str, parent: str = "", n: int = 0) -> str:
        tree = cls.git("hash-object", "-w", "--stdin", stdin=ids)
        for name, kind in (("linux-ids", "100644 blob"), ("ci", "040000 tree"), (".github", "040000 tree")):
            tree = cls.git("mktree", stdin="%s %s\t%s\n" % (kind, tree, name))
        return cls.git("commit-tree", tree, *(("-p", parent) if parent else ()), "-m", "c%d" % n)

    def setUp(self) -> None:
        self.hub = Hub()

    def compare(self, observed: int = 3, **over: object) -> cm.Main:
        return cm.for_comparison(self.hub, self.wt, **{"observed": self.c[observed], "tip": self.c[5], "failed": FAILED,
                                                       "now": NOW, **over})

    def release(self, *reds: cm.Red, observed: int = 3, **over: object) -> cm.Main:
        return cm.for_release(self.hub, self.wt, reds, **{"observed": self.c[observed], "tip": self.c[5], "failed": FAILED,
                                                          "now": NOW, **over})

    def refuses(self, why: str, call, *args: object, **over: object) -> None:
        with self.assertRaisesRegex(ca.Unknown, why):
            call(*args, **over)

    def number(self, got: cm.Main) -> int:
        self.assertEqual(set(got.jobs), set(IDS))
        for i, job in got.jobs.items():
            self.assertEqual((job["name"], job["run_id"]), ("nightly-linux (%s)" % i, got.run["id"]))
        return got.run["run_number"]


class Comparison(Main):
    def test_the_newest_older_night_whatever_its_result(self) -> None:
        self.hub.add(1, self.c[1], 10, conclusion="failure", jobs=night(red=("alpha",)))
        self.hub.add(2, self.c[2], 11)
        self.hub.add(3, self.c[4], 16, conclusion="failure", jobs=night(red=("alpha",)))
        for self.hub.backwards in (False, True):
            self.assertEqual(self.number(self.compare()), 2)   # a pass, with a red on either side of it
        self.assertEqual(self.number(self.compare(observed=1)), 1)

    def test_a_quiet_main_is_read_at_its_newest_night(self) -> None:
        # one old commit, a night on it each day: the last one counts, after the failure too, and by number alone
        for n, day in ((4, 13), (5, 14), (6, 17)):
            self.hub.add(n, self.c[3], day)
        for self.hub.backwards in (False, True):
            self.assertEqual(self.number(self.compare()), 6)

    def test_the_first_later_night_where_no_older_one_is(self) -> None:
        self.hub.add(1, self.c[1], 5)   # before the lookback
        for n, sha, day in ((2, 4, 16), (3, 5, 17)):
            self.hub.add(n, self.c[sha], day)
        self.assertEqual(self.number(self.compare()), 2)
        self.hub.table[998][0][0]["created_at"] = FAILED   # not after it, so the next is the first that is
        self.assertEqual(self.number(self.compare()), 3)
        self.hub.table.clear()
        self.refuses("no main run owed", self.compare)

    def test_skipped_pushes_and_sundays_are_passed_over(self) -> None:
        self.hub.add(1, self.c[1], 12)
        self.hub.add(2, self.c[2], 13, conclusion="failure", jobs=sunday("failure"))
        self.hub.add(3, self.c[2], 13.5, conclusion=None, jobs=sunday(None))   # still running: its skips are final
        for n in range(4, 160):
            self.hub.push(n, self.c[3], 14 + n / 1000)
        self.assertEqual(self.number(self.compare()), 1)
        self.assertLess(self.hub.requests, 10)   # a push costs no request of its own
        self.hub.push(160, self.side, 15)   # it ran nothing, so where it stands says nothing
        self.assertEqual(self.number(self.compare()), 1)

    def test_a_push_that_ran_blocks_an_older_night(self) -> None:
        self.hub.add(1, self.c[1], 12)
        for over in ({"conclusion": "success", "jobs": {cm.TWIN_PLAN: "success", "suite (alpha)": "success"}},
                     {"conclusion": "failure", "jobs": {cm.TWIN_PLAN: "failure", cm.TWIN_SUITE: "skipped"}},
                     {"conclusion": "cancelled"}):
            self.hub.table.pop(998, None)
            self.hub.push(2, self.c[2], 13, **over)
            self.refuses("a push to main ran", self.compare)
        for status in ("queued", "in_progress"):   # it may yet be skipped: a wait, and it says so
            self.hub.table.pop(998, None)
            self.hub.push(2, self.c[2], 13, conclusion=None, status=status)
            self.refuses("has not ended", self.compare)
        self.hub.table.pop(998)
        self.hub.push(2, self.c[2], 13)
        self.hub.push(2, self.c[2], 13.5, again=True)   # rerun, and skipped only then
        self.refuses("a push to main ran", self.compare)

    def test_a_sunday_is_told_by_its_jobs_alone(self) -> None:
        self.hub.add(1, self.c[1], 12)
        whole = sunday()
        for jobs in (*({k: v for k, v in whole.items() if k != gone} for gone in SKIPS[:4]), extra(whole, plan="cancelled"),
                     extra(whole, plan="failure"), {k: v for k, v in whole.items() if k != "check (nightly 2/3)"},
                     {**whole, "a new job": "success"}, {**whole, "nightly-linux (alpha)": "success"},
                     dict.fromkeys(SKIPS, "skipped")):
            self.hub.table.pop(998, None)
            self.hub.add(2, self.c[2], 13, jobs=jobs)
            with self.assertRaises(ca.Unknown, msg=str(jobs)):
                self.compare()

    def test_a_rerun_without_linux_hides_no_attempt_that_ran_it(self) -> None:
        self.hub.add(1, self.c[1], 12)
        self.hub.add(2, self.c[2], 13, jobs=sunday())
        self.hub.add(2, self.c[2], 13.2, again=True, jobs=sunday())
        self.assertEqual(self.number(self.compare()), 1)   # a Sunday run again is a Sunday still
        self.hub.table.pop(998)
        self.hub.add(2, self.c[2], 13, conclusion="failure", jobs=night(red=("alpha",)))
        for day in (13.2, 13.4):   # the red is two attempts back at last
            self.hub.add(2, self.c[2], day, again=True, jobs=sunday())
            self.refuses("an earlier attempt", self.compare)

    def test_the_newest_night_blocks_where_it_does_not_read(self) -> None:
        self.hub.add(1, self.c[1], 12)
        for why, over in (
                ("has not ended", {"conclusion": None, "jobs": extra(night(), alpha=None)}),
                ("has not ended", {"conclusion": None}),
                ("cut short", {"conclusion": "cancelled"}),
                ("cut short", {"conclusion": "cancelled", "jobs": {**dict.fromkeys(SKIPS, "skipped"), cm.PLAN: "cancelled"}}),
                ("plan did not pass", {"conclusion": "failure", "jobs": {**dict.fromkeys(SKIPS, "skipped"), cm.PLAN: "failure"}}),
                ("plan did not pass", {"conclusion": "failure", "jobs": {}}),
                ("no result", {"conclusion": "failure", "jobs": extra(night(), alpha="cancelled")}),
                ("no result", {"jobs": extra(night(), alpha="skipped")}),
                ("Linux list", {"jobs": night(("alpha",))}),
                ("Linux list", {"jobs": night(("alpha", "beta", "gamma"))}),
                ("Linux list", {"jobs": {**night(), "nightly-linux (Not an id)": "success"}}),
                ("second Linux matrix", {"jobs": extra(night(), twin="success")}),
                ("second Linux matrix", {"jobs": extra(night(), suite="success")}),
                ("do not agree", {"jobs": extra(night(), alpha="failure")}),
                ("another repository", {"path": ".github/workflows/other.yml"}),
                ("another repository", {"head_repository": {"full_name": "other/widget"}}),
                ("another repository", {"repository": None}),
                ("not on main's line", {"head_sha": self.side}),
                ("not of what was asked", {"head_branch": "topic"})):
            for again in (False, True):   # a run of its own on the same commit, or the run started again
                self.hub.table.clear()
                self.hub.add(1, self.c[2], 12)
                if again and why in ("another repository", "not on main's line"):
                    continue
                self.hub.add(1 if again else 2, self.c[2], 13, again=again, **over)
                with self.subTest(why=why, over=over, again=again):
                    self.refuses(why, self.compare)

    def test_a_job_twice_or_of_another_attempt(self) -> None:
        row = self.hub.add(1, self.c[2], 12)
        jobs = self.hub.table[999][0][1]
        jobs.append(self.hub.job(row, "nightly-linux (alpha)"))
        self.refuses("names a job twice", self.compare)
        for jobs[-1]["name"] in (None, ["alpha"]):
            self.refuses("or not at all", self.compare)
        jobs.pop()
        jobs[1]["head_sha"] = self.c[1]
        self.refuses("not of its main run's attempt", self.compare)
        self.hub.table.clear()
        self.hub.add(1, self.c[2], 12)
        self.hub.add(1, self.c[2], 13, again=True)
        self.assertEqual(self.compare().run["run_attempt"], 2)   # every job run again: a whole attempt
        plan = self.hub.table[999][1][1][0]
        plan["started_at"], began = stamp(12), plan["started_at"]   # only the plan is an earlier attempt's
        self.refuses("jobs it did not run", self.compare)
        plan["started_at"] = began
        self.hub.table[999][1][1][1]["run_attempt"] = 1
        self.refuses("not of its main run's attempt", self.compare)

    def test_the_line_and_the_run_numbers_must_agree(self) -> None:
        self.hub.add(2, self.c[1], 12)
        self.hub.add(1, self.c[2], 13)
        self.refuses("not in the order", self.compare)
        self.hub.table.clear()
        self.hub.add(1, self.c[2], 13)
        self.refuses("not on main's line", self.compare, tip=self.c[1], observed=1)   # the tip was read too early
        self.refuses("not on main's line", self.compare, observed=4, tip=self.c[3])
        self.refuses("not on main's line", self.compare, tip=self.side)
        self.hub.table[999][0][0]["head_sha"] = [self.c[2]]
        self.refuses("not on main's line", self.compare)
        self.refuses("missing or unreadable", self.compare, tip="f" * 40)
        self.refuses("invalid tip", self.compare, tip="main")

    def test_a_list_that_does_not_read(self) -> None:
        self.hub.add(1, self.twice, 16)   # it names alpha twice
        self.refuses("Linux list does not read", self.compare, observed=5, tip=self.twice, now=NOW)
        self.hub.table.clear()
        self.hub.add(1, self.c[0], 12, jobs=night(("one",)))
        self.assertEqual(set(self.compare().jobs), {"one"})   # each revision's own list

    def test_a_run_that_changes_under_the_read(self) -> None:
        self.hub.add(1, self.c[2], 12)
        self.hub.after_jobs = lambda: len(self.hub.table[999]) == 1 and self.hub.add(1, self.c[2], 13, again=True, conclusion=None)
        self.refuses("changed while it was read", self.compare)

    def test_the_deadline_bounds_git_too(self) -> None:
        self.hub.add(1, self.c[2], 12)
        self.hub.until = time.monotonic() - 1
        self.refuses("out of time", self.compare)
        self.refuses("out of time", self.release, cm.Red(1, 1, 1, self.c[1], stamp(14), stamp(14)))
        self.assertEqual(self.hub.asked, [])


class Release(Main):
    def setUp(self) -> None:
        super().setUp()
        self.hub.add(10, self.c[2], 14, conclusion="failure", jobs=night(red=("alpha",)))
        self.red = cm.red_of(self.compare())

    def test_the_newest_night_after_every_red(self) -> None:
        self.assertEqual(self.red, cm.Red(990, 10, 1, self.c[2], stamp(14), stamp(14, 10)))
        self.refuses("no newer main run", self.release, self.red)
        self.hub.add(11, self.c[3], 16)
        self.assertEqual(self.number(self.release(self.red)), 11)
        self.hub.push(12, self.c[5], 17)
        self.assertEqual(self.number(self.release(self.red)), 11)
        self.hub.add(13, self.c[4], 17, conclusion="failure", jobs=night(red=("beta",)))
        got = self.release(self.red)   # newer, and red: the caller's to refuse, never stepped over
        self.assertEqual((self.number(got), got.run["conclusion"]), (13, "failure"))
        self.refuses("no newer main run", self.release, self.red, cm.red_of(got))   # both reds must be behind it
        self.refuses("no recorded main red", self.release)
        self.hub.add(14, self.c[4], 18)   # on the newer red's own commit
        self.refuses("no newer main run", self.release, self.red, cm.red_of(got))
        got.jobs["alpha"]["completed_at"] = stamp(19)
        self.assertEqual(cm.red_of(got).ended_at, stamp(19))   # the last job's, green or red

    def test_a_night_that_cannot_release_gives_no_reason(self) -> None:
        self.hub.add(11, self.c[3], 14.9, conclusion="cancelled")   # begun before the build failed
        self.refuses("no newer main run", self.release, self.red)
        self.hub.add(12, self.c[3], 16, conclusion=None)   # before the main the build saw
        self.refuses("no newer main run", self.release, self.red, observed=4)
        self.refuses("has not ended", self.release, self.red)
        self.refuses("not on main's line", self.release, self.red, observed=5, tip=self.c[4])   # no wait mends that

    def test_a_green_that_is_too_old(self) -> None:
        for sha, day, over in ((2, 16, {"observed": 2}),   # the red's own commit
                               (3, 16, {"observed": 4}),   # before the main the build saw
                               (3, 15, {}),   # begun before the build failed
                               (3, 15.5, {})):   # and in its very second
            self.hub.table.pop(989, None)
            self.hub.add(11, self.c[sha], day)
            self.refuses("no newer main run", self.release, self.red, **over)
        self.refuses("no newer main run", self.release, self.red._replace(ended_at=stamp(15.7)), failed=stamp(10))
        self.hub.table[990][0][0]["updated_at"] = stamp(15.7)   # GitHub's word, where the saved end is too early
        self.refuses("no newer main run", self.release, self.red, failed=stamp(10))
        self.hub.table[990][0][0]["updated_at"] = stamp(14, 60)
        self.hub.table.pop(989)
        self.hub.add(9, self.c[3], 16)   # an older number on a newer commit
        self.refuses("not in the order", self.release, self.red)
        self.hub.hidden = {990}   # nor where the listing lost the red
        self.refuses("no newer main run", self.release, self.red)

    def test_a_newer_night_that_does_not_read_supersedes_the_green(self) -> None:
        self.hub.add(11, self.c[3], 16)
        for why, over in (("plan did not pass", {"conclusion": "failure", "jobs": {cm.PLAN: "failure"}}),
                          ("has not ended", {"conclusion": None}), ("cut short", {"conclusion": "cancelled"}),
                          ("Linux list", {"jobs": night(("alpha",))}), ("a push to main ran", {"event": "push"}),
                          ("not on main's line", {"head_sha": self.side})):
            self.hub.table.pop(988, None)
            self.hub.add(12, self.c[4], 17, **over)
            self.refuses(why, self.release, self.red)

    def test_a_rerun_without_linux_hides_no_newer_red(self) -> None:
        self.hub.add(11, self.c[3], 16)
        self.hub.add(12, self.c[4], 17, conclusion="failure", jobs=night(red=("alpha",)))
        self.hub.add(12, self.c[4], 17.2, again=True, jobs=sunday())
        self.refuses("an earlier attempt", self.release, self.red)

    def test_a_recorded_red_is_read_again(self) -> None:
        self.hub.add(11, self.c[3], 16)
        for wrong in ({"run_number": 9}, {"head_sha": self.c[1]}, {"created_at": stamp(13)}):
            self.refuses("not what was recorded", self.release, self.red._replace(**wrong))
        self.hub.add(10, self.c[2], 15.6, again=True, conclusion=None)
        self.refuses("running again", self.release, self.red)
        self.hub.table[990].pop()
        jobs = self.hub.table[990][0][1]
        self.hub.add(10, self.c[2], 15.6, again=True)
        self.hub.table[990][1][1][1:] = [dict(j, run_attempt=2) for j in jobs[1:]]   # its failed job alone ran again
        self.hub.hidden = {989}
        self.refuses("no newer main run", self.release, self.red)   # the ordinary wait, whatever the old night holds
        self.hub.hidden = set()
        self.hub.table[990].pop()
        self.hub.add(10, self.c[2], 15.6, again=True)   # its rerun passed, and ended before the later night
        self.assertEqual(self.number(self.release(self.red)), 11)
        self.hub.table[990][1][0]["updated_at"] = stamp(16, 5)
        self.refuses("no newer main run", self.release, self.red)
        self.refuses("not what was recorded", self.release, self.red._replace(run_attempt=2))   # that one was green

    def test_a_red_of_a_whole_rerun_is_released(self) -> None:
        self.hub.add(10, self.c[2], 15.6, again=True, conclusion="failure", jobs=night(red=("alpha",)))
        red = cm.red_of(self.compare())
        self.assertEqual((red.run_attempt, red.created_at), (2, self.red.created_at))   # the run's, not the attempt's
        self.hub.add(11, self.c[3], 16)
        self.assertEqual(self.number(self.release(red)), 11)

    def test_a_pass_is_no_red(self) -> None:
        self.hub.add(11, self.c[3], 16)
        self.refuses("no red Linux job", cm.red_of, self.release(self.red))


class Saved(Main):
    """S40's real nights. The rows it left out are made up from their names, at the run's start: labelled synthetic."""

    def load(self, run_id: int) -> set:
        ids = set()
        for (rid, _n), one in sorted(ce.Provider().attempts.items()):
            if rid != run_id:
                continue
            row, jobs = one["run"], copy.deepcopy(one["jobs"])
            row["head_sha"] = self.c[5]
            start = one["jobs"][0]["started_at"] if row["run_attempt"] == 1 else row["created_at"]
            jobs += [self.hub.job(row, n, c, start) for c, names in one["others"].items() for n in names]
            for j in jobs:
                j["head_sha"] = self.c[5]
            self.hub.table.setdefault(rid, []).append((row, jobs))
            ids = {m.group(1) for m in map(cm.NIGHT_RE.fullmatch, (j["name"] for j in jobs)) if m}
        return ids

    def test_real_nights(self) -> None:
        for run_id, n, red in ((1004, 44, set()), (1006, 44, {"regatta", "regatta-classes"})):
            self.hub.table.clear()
            ids = self.load(run_id)
            row = self.hub.table[run_id][0][0]
            over = {"observed": 5, "failed": row["updated_at"], "now": "2026-12-27T00:00:00Z"}
            with patch.object(cm._Line, "linux_ids", lambda _line, _sha, ids=ids: ids):
                got = self.compare(**over)
            self.assertEqual((len(got.jobs), {i for i, j in got.jobs.items() if j["conclusion"] == "failure"}), (n, red))
            self.refuses("Linux list", self.compare, **over)   # and by this commit's own list it is another matrix

    def test_a_real_rerun_lists_jobs_it_never_ran(self) -> None:
        ids = self.load(1003)
        self.assertEqual(len(self.hub.table[1003]), 2)
        with patch.object(cm._Line, "linux_ids", lambda _line, _sha: ids):
            self.refuses("jobs it did not run", self.compare, observed=5, failed="2026-12-22T12:00:00Z",
                         now="2026-12-23T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
