#!/usr/bin/env python3
"""The saved Actions attempts and logs hold what the CI readers will judge, and nothing private (park-wakes-redo S40).

Run by test_main_red.sh, once here and once from a folder holding these two files and the fixtures alone."""
from __future__ import annotations

import hashlib
import json
import re
import unittest

from ci_examples import ATTEMPTS, LOGS, NIGHTLY, PR, Missing, Provider

SUITE, NIGHT = "the suite", "nightly "
LINE = re.compile(r"^\ufeff?(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.\d{7}Z ?(.*)$")
CHECKOUT_ACTION = "11d5960a326750d5838078e36cf38b85af677262"   # public: the one real revision a log keeps
# the jobs with a saved log, by what each shows
HOSTED, SEEDED, NIGHTS = {500006, 500007, 500008}, {500024, 500025, 500026}, {500020, 500021, 500029}
CUT = "8370c346f2bc5d65731c2ef0971a504da59d2a6eb6adcdf01d13c3334d1c32e7"   # of the logs in name order: a recut changes it
SETUP_RED, TRIGGERS, PLAN = 500002, {500005: 1002, 500022: 1005}, 500019


def kind(job: dict) -> str:
    return "hosted" if job["runner_group_name"] == "GitHub Actions" else "self-hosted"


def ended(job: dict) -> dict:
    return {s["name"]: s["conclusion"] for s in job["steps"]}


class Examples(unittest.TestCase):
    def setUp(self) -> None:
        self.api = Provider()

    def job(self, run: int, name: str, attempt: int | None = None) -> dict:
        return next(j for j in self.api.jobs(run, attempt)["jobs"] if j["name"] == name)

    def test_nothing_private_is_saved(self) -> None:
        text = ATTEMPTS.read_text()
        for shape in (r"https?:", r"@(?!v\d)", r"claude/", r"/home/|/Users/|_work", r"\b\d{1,3}(\.\d{1,3}){3}\b",
                      r"\b\d{7,}\b", r"_url\b|node_id|actor|commit"):
            self.assertIsNone(re.search(shape, text), shape)
        self.assertEqual(set(re.findall(r'"full_name": "([^"]*)"', text)), {"acme/widget"})
        self.assertEqual({re.sub(r"\d+", "N", n) for n in re.findall(r'"runner_name": "([^"]*)"', text)},
                         {"runner-N", "GitHub Actions N"})
        self.assertEqual({re.sub(r"\d+", "N", b) for b in re.findall(r'"head_branch": "([^"]*)"', text)},
                         {"topic-N", "main"})

    def test_every_attempt_accounts_for_its_jobs(self) -> None:
        for (run, attempt), one in self.api.attempts.items():
            jobs, others = one["jobs"], one["others"]
            self.assertEqual(one["total_count"], len(jobs) + sum(map(len, others.values())), run)
            for j in jobs:
                self.assertEqual((j["run_id"], j["run_attempt"], j["head_sha"]), (run, attempt, one["run"]["head_sha"]))
                self.assertEqual([s["number"] for s in j["steps"]], sorted(s["number"] for s in j["steps"]))
            red = [j for j in jobs if j["conclusion"] == "failure"] + others.get("failure", [])
            self.assertEqual(one["run"]["conclusion"], "failure" if red else "success", run)

    def test_the_runner_and_workflow_pairs(self) -> None:
        pairs = {(one["run"]["event"], kind(j)) for one in self.api.attempts.values() for j in one["jobs"]
                 if SUITE in ended(j) or any(s.startswith(NIGHT) for s in ended(j))}
        # no hosted nightly was found: that pair stays unknown
        self.assertEqual(pairs, {("pull_request", "hosted"), ("pull_request", "self-hosted"),
                                 ("schedule", "self-hosted")})
        for run in {r for r, _n in self.api.attempts}:
            form = "suite (%s)" if self.api.run(run)["path"] == PR else "nightly-linux (%s)"
            for shard in ("wharf-runs-jobs", "wharf-runs-landing"):
                self.assertTrue(self.job(run, form % shard)["steps"])

    def test_a_seeded_checkout_skips_the_action(self) -> None:
        seeded, plain = (ended(self.job(run, "suite (wharf-runs-jobs)")) for run in (1005, 1002))
        self.assertEqual((seeded["seed the checkout"], seeded["Run actions/checkout@v4"]), ("success", "skipped"))
        self.assertNotIn("seed the checkout", plain)
        self.assertEqual(plain["Run actions/checkout@v4"], "success")

    def test_a_red_suite_and_a_red_setup_are_told_apart(self) -> None:
        reds = {(ended(j)["the twin's runner's tools"], ended(j)[SUITE]) for one in self.api.attempts.values()
                for j in one["jobs"] if j["conclusion"] == "failure" and j["name"].startswith("suite (")}
        self.assertEqual(reds, {("success", "failure"), ("failure", "skipped")})

    def test_gather_is_no_verdict(self) -> None:
        # the newer workflow's gather succeeds once it has posted, a red verdict included
        self.assertEqual([self.job(r, "gather")["conclusion"] for r in (1002, 1005)], ["failure", "success"])
        self.assertEqual([self.api.run(r)["conclusion"] for r in (1002, 1005)], ["failure", "failure"])

    def test_a_rerun_lists_jobs_it_never_ran(self) -> None:
        began = self.api.run(1003, 2)["run_started_at"]
        for name in ("nightly-plan", "nightly-linux (wharf-runs-jobs)", "nightly-linux (wharf-runs-landing)"):
            first, again = self.job(1003, name, 1), self.job(1003, name, 2)
            self.assertNotEqual(first["id"], again["id"])
            self.assertEqual((first["started_at"], first["steps"]), (again["started_at"], again["steps"]))
            self.assertLess(again["started_at"], began)
        ran = self.job(1003, "nightly-linux (wharf-runs-vendor)", 2)
        self.assertGreaterEqual(ran["started_at"], began)
        self.assertEqual((self.api.run(1003, 1)["conclusion"], self.api.run(1003)["conclusion"]), ("failure", "success"))

    def test_the_provider_never_guesses(self) -> None:
        self.assertEqual([r["id"] for r in self.api.runs(NIGHTLY, "schedule")], [1004, 1006, 1003])
        self.assertEqual([r["id"] for r in self.api.runs(PR, "pull_request")], [1005, 1002, 1001])
        self.api.run(1003)["conclusion"] = self.api.jobs(1003)["jobs"][0]["name"] = "changed"
        self.assertEqual(self.api.run(1003)["conclusion"], "success")
        for ask in (lambda: self.api.run(1), lambda: self.api.jobs(1003, 3), lambda: self.api.job_log(500014),
                    lambda: self.api.runs(NIGHTLY, "push")):
            self.assertRaises(Missing, ask)
        for one in self.api.attempts.values():   # none names a PR's base: a reader must prove it from elsewhere
            self.assertEqual(one["run"]["pull_requests"], [])


class Logs(unittest.TestCase):
    """Each saved log against its own job's metadata: the two came from different requests."""

    def setUp(self) -> None:
        self.api = Provider()
        jobs = {j["id"]: j for one in self.api.attempts.values() for j in one["jobs"]}
        self.jobs = {int(p.stem): jobs[int(p.stem)] for p in LOGS.glob("*.txt")}

    def lines(self, job: int) -> list:
        return [LINE.match(line).group(2) for line in self.api.job_log(job).removesuffix("\n").split("\n")]

    def test_every_example_is_here(self) -> None:
        self.assertEqual(set(self.jobs), HOSTED | SEEDED | NIGHTS | set(TRIGGERS) | {SETUP_RED, PLAN})
        for group, runner, event in ((HOSTED, "hosted", "pull_request"), (SEEDED, "self-hosted", "pull_request"),
                                     (NIGHTS, "self-hosted", "schedule")):
            rows = [self.jobs[j] for j in group]
            self.assertEqual({(kind(j), self.api.run(j["run_id"])["event"]) for j in rows}, {(runner, event)})
            self.assertEqual(sorted(j["conclusion"] for j in rows), ["failure", "success", "success"])

    def test_the_logs_are_as_cut(self) -> None:
        got = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(LOGS.glob("*.txt"))))
        self.assertEqual(got.hexdigest(), CUT)

    def test_nothing_private_is_saved(self) -> None:
        for job, row in self.jobs.items():
            text, run = self.api.job_log(job), self.api.run(row["run_id"])
            for shape in (r"/Users/|/home/(?!runner/work/|\.gitconfig)", r"\b\d{1,3}(\.\d{1,3}){3}\b", r"\w@(?!v\d)\w",
                          r"https?://(?!github\.com/(acme/widget|actions/runner-images|astral-sh)\b|github\.blog/)",
                          r"(?i)(token|basic|authorization): (?!\*\*\*|basic \$\(printf 'x-access-token:%s' \"\$TOKEN\")\S"):
                self.assertIsNone(re.search(shape, text), (job, shape))
            for shape, only in ((r"actions/runs/(\d+)", str(run["id"])), (r"  BRANCH: (\S+)", run["head_branch"]),
                                (r"Runner name: '([^']+)'", row["runner_name"]), (r"  PR: (\d+)", "7"),
                                (r"HEAD is now at \w+ (.*)", "a commit's subject")):
                self.assertLessEqual(set(re.findall(shape, text)), {only}, (job, shape))

    def test_a_log_is_its_jobs(self) -> None:
        for job, row in self.jobs.items():
            text = self.api.job_log(job)
            stamps = [LINE.match(line).group(1) + "Z" for line in text.removesuffix("\n").split("\n")]
            self.assertEqual(stamps, sorted(stamps), job)
            self.assertLessEqual(row["started_at"], stamps[0], job)
            self.assertLessEqual(stamps[-1], row["completed_at"], job)
            self.assertIn("Complete job name: " + row["name"], self.lines(job))
            long = set(re.findall(r"\b[0-9a-f]{40}\b", text)) - {CHECKOUT_ACTION}
            self.assertIn(row["head_sha"], long, job)

    def test_each_checkout_names_the_attempts_head(self) -> None:
        for job, row in self.jobs.items():
            lines = self.lines(job)
            if job in SEEDED:   # the seed prints nine characters of it, and the step's env the whole
                self.assertIn("  HEAD_SHA: " + row["head_sha"], lines)
                self.assertTrue([x for x in lines if x.startswith("checked out %s over the seed" % row["head_sha"][:9])])
                continue
            at = lines.index("[command]/usr/bin/git log -1 --format=%H")
            self.assertEqual(lines[at + 1], row["head_sha"], job)

    def test_the_outer_command_ends_as_the_job_did(self) -> None:
        for job in HOSTED | SEEDED | NIGHTS:
            lines, row = self.lines(job), self.jobs[job]
            shard = re.search(r"\((.+)\)", row["name"]).group(1)
            began = [i for i, x in enumerate(lines) if x.startswith("=== bash ")]
            ended = [i for i, x in enumerate(lines) if re.match(r"=== rc=-?\d+ \d+s$", x)]
            self.assertEqual((len(began), len(ended)), (1, 1), job)
            want = "regatta/tests/check.sh" if shard == "regatta" else (
                "wharf-runs/tests/check.sh --shard " + shard.removeprefix("wharf-runs-"))
            self.assertEqual(lines[began[0]], "=== bash modules/" + want)
            red = row["conclusion"] == "failure"
            self.assertEqual(lines[ended[0]].startswith("=== rc=0 "), not red, job)
            self.assertEqual("##[error]Process completed with exit code 1." in lines, red, job)
            body = lines[began[0]:ended[0]]
            self.assertEqual(any(re.match(r"\s*FAIL\b", x) for x in body), red, job)
            members = [x for x in body if re.match(r"== lane 1 of 1: ", x)]
            if shard == "regatta":   # one suite, in no lane
                self.assertEqual(members, [])
                continue
            names = members[0].removeprefix("== lane 1 of 1: ").removesuffix(" (printed as it runs)").split()
            exits = dict(re.findall(r"^  \((\S+): \d+ s, exit (\d+)\)$", "\n".join(body), re.M))
            self.assertEqual(list(exits), names, job)
            self.assertEqual(any(x != "0" for x in exits.values()), red, job)

    def test_a_red_setup_runs_no_suite(self) -> None:
        text = self.api.job_log(SETUP_RED)
        self.assertIn("Could not resolve host", text)
        self.assertIn("##[error]Process completed with exit code 1.", text)
        self.assertNotIn("=== ", text)

    def test_the_trigger_lists_the_attempts_suites(self) -> None:
        for job, run in TRIGGERS.items():
            said = [x for x in self.lines(job) if x.startswith("check-linux: on GitHub Actions: ")]
            one = self.api.attempts[run, 1]
            names = [j["name"] for j in one["jobs"]] + [n for some in one["others"].values() for n in some]
            self.assertEqual(len(said), 1)
            self.assertEqual({"suite (%s)" % i for i in json.loads(said[0].split(": ", 2)[2])},
                             {n for n in names if n.startswith("suite (")})
        self.assertNotIn('["plugin"', self.api.job_log(PLAN))   # the nightly's list is an output its log never prints

    def test_a_cases_own_text_stands_before_the_saved_one(self) -> None:
        self.api.logs[500006] = "synthetic"
        self.assertEqual(self.api.job_log(500006), "synthetic")
        self.assertNotEqual(Provider().job_log(500006), "synthetic")


if __name__ == "__main__":
    unittest.main()
