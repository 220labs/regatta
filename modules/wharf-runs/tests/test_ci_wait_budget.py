"""CI wait request budgets and verdicts with real REST conversion, a fake API and a fake clock."""
from collections import Counter
from contextlib import redirect_stdout
import ast
from functools import lru_cache
import importlib.util
import io
import json
import os
from pathlib import Path
import random
import re
import subprocess
import tempfile
import time
import types
import unittest
from unittest.mock import patch


B = Path(__file__).resolve().parents[1] / "bin"
HEAD = "a" * 40
NAMES = ["suite-%02d" % n for n in range(40)]


class NoStartedJobs(set):
    def add(self, value):
        pass   # the preceding loops inspected pending jobs again even after they had started


@lru_cache(maxsize=None)
def judge_code():
    # The real pure judge and its constants, without importing the core's live configuration.
    path = B.parents[1] / "regatta/hooks/common.py"
    tree = ast.parse(path.read_text())
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "job_not_started"
                 or isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in
                 {"NOT_STARTED_RE", "QUEUED", "HOSTED_LABEL_RE"} for t in n.targets)]
    return compile(tree, str(path), "exec")


def job_core(clock):
    namespace = dict(re=re, time=clock)
    exec(judge_code(), namespace)
    return types.SimpleNamespace(job_not_started=namespace["job_not_started"])


class WaitAPI:
    def __init__(self, module, scratch, answer=None, minutes=60, seed=7, names=None, read_seconds=1,
                 git_seconds=0, actions=False, run_reads=None):
        self.m, self.tick, self.calls, self.sleeps = module, 0.0, [], []
        self.answer = answer or self.pending
        self.tags = {}
        self.names = NAMES if names is None else names
        self.read_seconds = read_seconds
        self.git_seconds, self.git_calls, self.actions = git_seconds, [], actions
        self.run_reads = run_reads or (lambda path: None)   # the judges' own reads of a linked run, by path
        self.rng = random.Random(seed)
        self.clock = types.SimpleNamespace(monotonic=lambda: self.tick, sleep=self.sleep,
                                          time=lambda: 1000 + self.tick, strftime=time.strftime)
        env = {k: v for k, v in os.environ.items() if not k.startswith("CHECK_CI_")}
        env["CHECK_CI_FULL"] = "1"   # CI construction must not probe the real git directory for its round marker
        with patch.object(module, "time", self.clock), patch.dict(os.environ, env, clear=True):
            self.ci = module.CI(scratch, scratch, minutes, False)
        self.ci.slug = "example/checks"
        self.ci.common = job_core(self.clock) if actions else types.SimpleNamespace()
        self.ci._run_once = self.read

    def sleep(self, seconds):
        assert seconds >= 0, seconds
        self.sleeps.append((self.tick, seconds))
        self.tick += seconds

    @staticmethod
    def pending(kind, started):
        if kind == "pr":
            return dict(state="open", head=dict(sha=HEAD), mergeable_state="clean")
        if kind == "status":
            return dict(statuses=[])
        if kind == "job":
            return dict(status="in_progress", runner_name="runner", steps=[dict(name="Set up job")])
        # The body changes on every check-run read, as progress output does in a real forty-job run.
        return dict(check_runs=[dict(name=n, status="in_progress", conclusion=None, details_url="",
                                     output=dict(summary=str(started))) for n in NAMES])

    def read(self, *args, **kwargs):
        end = self.ci.deadline
        if self.ci.on_road and self.ci.pending is not None:
            end = min(d for d in (end, self.ci.pending, self.ci.window_end) if d is not None)
        cost = self.git_seconds if args[0] == "git" else self.read_seconds
        if end is not None and (self.tick >= end or self.tick + cost > end):
            self.tick = end
            raise self.m.Deadline(self.m.WAIT_EXPIRED)
        if args[0] == "git":
            assert args[1:] in (("rev-parse", "HEAD"), ("status", "--porcelain")), args
            self.git_calls.append((args[1], self.tick))
            self.tick += cost
            return HEAD if args[1] == "rev-parse" else ""
        assert args[:2] == ("gh", "api"), args
        path, started = args[2], self.tick
        judged = self.run_reads(path)
        if judged is not None:
            self.tick += cost
            self.calls.append(("run", started, 200))
            return json.dumps(judged)
        kind = "job" if "/actions/jobs/" in path else "pr" if path.endswith("/pulls/17") else \
            "checks" if "/check-runs?" in path else "status"
        assert kind != "status" or "/status?" in path, path
        self.tick += self.read_seconds   # A sleep-only clock hides independent wakeups.
        body = self.answer(kind, started)
        if kind == "checks" and self.actions:
            for i, row in enumerate(body["check_runs"]):
                row["details_url"] = "https://github.com/example/checks/actions/runs/9/job/%d" % (100 + i)
        if isinstance(body, BaseException):
            self.calls.append((kind, started, "refused"))
            raise body
        if kind == "job":
            assert args[3:] == () and not kwargs.get("raw"), args
            self.calls.append((kind, started, 200))
            return json.dumps(body)
        assert kwargs.get("raw") is True and args[3:6] == ("--method", "GET", "--include"), args
        payload = json.dumps(body, sort_keys=True)
        old = self.tags.get(path)
        tag = old[1] if old and old[0] == payload else '"%s-%d"' % (kind, len(self.calls))
        self.tags[path] = payload, tag
        conditional = old is not None
        assert args[6:] == (("--header", "If-None-Match: " + old[1]) if conditional else ()), args
        status = 304 if conditional and tag == old[1] else 200
        self.calls.append((kind, started, status))
        reply = "HTTP/2.0 %d\nETag: %s\n\n%s" % (status, tag, "" if status == 304 else payload)
        return subprocess.CompletedProcess(args, int(status == 304), reply, "")

    def run(self, mode="adaptive", complete=False):
        with patch.object(self.m, "time", self.clock), \
                patch.object(self.m.ghpoll.random, "uniform", self.rng.uniform), redirect_stdout(io.StringIO()):
            try:
                def wait():
                    if complete:
                        self.ci.on_road = True
                        with patch.object(self.ci, "check", lambda: self.ci.complete(17, HEAD, self.names, [])):
                            return self.m.settle(self.ci)
                    return self.ci.wait(17, HEAD, self.names, finish=False)
                if mode == "historical":
                    # The brief's original loop: three reads, then fifteen seconds, on the same clock/API.
                    # Only its always-pending request count is compared; verdicts use CI.wait in both modes.
                    self.ci.deadline = self.ci.window_s
                    with patch.object(self.ci.polls, "started_jobs", NoStartedJobs(), create=True):
                        while self.tick < self.ci.deadline:
                            self.ci.same_head(17, HEAD)
                            rows = self.ci.checks(17, head=HEAD)
                            self.ci.queued_too_long([[r for r in rows if r["name"] == n] for n in self.names])
                            self.sleep(min(15, self.ci.deadline - self.tick))
                    raise self.m.Deadline(self.m.WAIT_EXPIRED)
                if mode == "before":
                    # Pin the preceding loop's sixty-second cadence and fresh statuses on every poll.
                    # That loop had no fast tail; keep its measured reference unchanged.
                    def next_check(last, interval):
                        return last + max(interval, self.ci.polls.pause(1000 + self.tick, self.tick - last))
                    with patch.object(self.m, "POLL", 60), patch.object(self.m, "POLL_END", 60), \
                            patch.object(self.m, "POLL_JITTER", 0), patch.object(self.m, "STATUS_PROBE", 0), \
                            patch.object(self.ci, "next_check", next_check), \
                            patch.object(self.ci.polls, "started_jobs", NoStartedJobs(), create=True):
                        return wait()
                return wait()
            except self.m.Unavailable as err:
                return type(err).__name__, str(err)

    def counts(self):
        return dict(Counter(kind for kind, _, _ in self.calls))


class WaitBudget(unittest.TestCase):
    def setUp(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("CHECK_CI_")}
        env["CHECK_CI_FULL"] = "1"
        spec = importlib.util.spec_from_file_location("ci_wait_budget", B / "check_ci.py")
        self.m = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, env, clear=True):
            spec.loader.exec_module(self.m)
        self.scratch = tempfile.TemporaryDirectory(prefix="ci-wait-budget-")
        self.addCleanup(self.scratch.cleanup)

    def api(self, answer=None, **kwargs):
        return WaitAPI(self.m, self.scratch.name, answer, **kwargs)

    def assert_cadence(self, api, low, high):
        """The regular cadence up to the window's last tenth (180 s at most), then a check about every 15 s."""
        starts, tail = [t for k, t, _ in api.calls if k == "checks"], api.ci.deadline - min(180, api.ci.deadline / 10)
        for a, b in zip(starts, starts[1:]):
            gap = b - a - sum(k == "job" and a <= t < b for k, t, _ in api.calls) * api.read_seconds
            least, most = (low, high) if b < tail else (14.9, high if a < tail else 19)
            self.assertTrue(least <= gap <= most, (a, b, gap))
        self.assertGreaterEqual(starts[-1], api.ci.deadline - 19)
        return starts

    def test_hour_of_forty_jobs_uses_less_than_a_quarter_of_historical_requests(self):
        measured = {}
        for mode in ("historical", "before", "adaptive"):
            api = self.api()
            self.assertEqual(api.run(mode), ("Deadline", self.m.WAIT_EXPIRED))
            self.assertEqual(api.tick, 3600)
            self.assertTrue(all(t < 3600 for _, t, _ in api.calls))
            self.assertTrue(all(t + s <= 3600 for t, s in api.sleeps))
            measured[mode] = dict(requests=api.counts(), total=len(api.calls))
        self.assertEqual(measured["historical"]["total"], 600)
        self.assertEqual(measured["before"], dict(requests=dict(checks=59, status=59, pr=12), total=130))
        self.assertLessEqual(measured["adaptive"]["total"], measured["historical"]["total"] // 4)
        self.assertLess(measured["adaptive"]["total"], measured["before"]["total"])
        print("CI wait request counts (one second per API read): " + json.dumps(measured, sort_keys=True))

    def test_hour_budget_includes_actions_job_details(self):
        measured = {}
        for mode in ("historical", "before", "adaptive"):
            api = self.api(actions=True)
            self.assertEqual(api.run(mode), ("Deadline", self.m.WAIT_EXPIRED))
            self.assertEqual(api.tick, 3600)
            measured[mode] = dict(requests=api.counts(), total=len(api.calls))
            self.assertTrue(all(t < 3600 for _, t, _ in api.calls))
        self.assertEqual(measured["before"], dict(requests=dict(job=880, checks=44, status=44, pr=12), total=980))
        self.assertEqual(measured["adaptive"]["requests"]["job"], 40, "each running job is inspected once")
        self.assertLessEqual(measured["adaptive"]["total"], 150)
        self.assertLessEqual(measured["adaptive"]["total"], measured["historical"]["total"] // 4)
        self.assertLessEqual(measured["adaptive"]["total"], measured["before"]["total"] // 4)
        print("CI wait including Actions job details: " + json.dumps(measured, sort_keys=True))

    def test_no_window_asks_more_than_the_preceding_loop(self):
        # A wait that ended PENDING is started again with ten minutes, up to six times: a fast tail as long as a long
        # window's made each of those ask a third more than the loop before it. Forty jobs stay pending here: with three
        # or fewer left the thirty-second cadence asks more, on purpose.
        for minutes in (5, 8, 10, 15, 20, 30, 120):
            with self.subTest(minutes=minutes):
                before, after = self.api(minutes=minutes), self.api(minutes=minutes)
                self.assertEqual(before.run("before"), after.run())
                self.assertLessEqual(len(after.calls), len(before.calls))

    def test_two_required_contexts_with_forty_jobs(self):
        # This repo's own shape: one queued job and one commit status that links a run, beside forty check runs.
        def answer(kind, started):
            body = WaitAPI.pending(kind, started)
            if kind == "job":
                return dict(status="queued", runner_name=None, steps=[], labels=["self-hosted"],
                            created_at="1970-01-01T00:16:40Z")
            if kind == "checks":
                body["check_runs"][0]["status"] = "queued"
            if kind == "status":
                body["statuses"] = [dict(context="linux", state="pending",
                                         target_url="https://github.com/example/checks/actions/runs/9")]
            return body
        job = dict(id=77, run_id=9, name="linux", status="in_progress", run_attempt=1, runner_name="runner",
                   labels=["self-hosted"], steps=[dict(name="suite", status="in_progress")])
        replies = (("/jobs?", dict(total_count=1, jobs=[job])), ("/actions/runs/9", dict(status="in_progress")))
        reads = lambda path: None if "/actions/jobs/" in path else next((b for p, b in replies if p in path), None)
        measured = {}
        for minutes in (10, 60):
            for mode in ("before", "adaptive"):
                api = self.api(answer, minutes=minutes, names=[NAMES[0], "linux"], actions=True,
                               run_reads=reads)
                self.assertEqual(api.run(mode), ("Deadline", self.m.WAIT_EXPIRED))
                measured["%d min %s" % (minutes, mode)] = len(api.calls)
        self.assertLess(measured["10 min adaptive"], measured["10 min before"])
        self.assertLess(measured["60 min adaptive"], measured["60 min before"] * 3 // 4)
        print("CI wait, two required contexts: " + json.dumps(measured, sort_keys=True))

    def test_started_job_proof_does_not_cover_reruns_or_terminal_judgement(self):
        api = self.api(actions=True)
        row = dict(name="suite", bucket="pending", link="https://github.com/example/checks/actions/runs/9/job/100")
        with patch.object(self.m, "time", api.clock):
            api.ci.queued_too_long([[row]])
            api.sleep(121)
            api.ci.queued_too_long([[row]])
            self.assertEqual(api.counts(), dict(job=1))
            api.sleep(121)
            api.ci.queued_too_long([[dict(row, link=row["link"][:-3] + "101")]])
            self.assertEqual(api.counts(), dict(job=2), "a rerun's new job id needs its own proof")
            self.assertEqual(api.ci.never_started(dict(row, bucket="fail")), "")
            self.assertEqual(api.counts(), dict(job=3), "terminal judgement always rereads the job")

    def test_queue_reads_continue_until_a_job_is_known_to_have_started(self):
        for state in ("hosted", "self-hosted", "refused"):
            def answer(kind, started):
                if kind != "job":
                    return WaitAPI.pending(kind, started)
                if state == "refused":
                    return self.m.Unavailable("command refused: gh api (exit 1, permission)")
                return dict(status="queued", runner_name=None, steps=[], created_at="1970-01-01T00:15:00Z",
                            labels=["ubuntu-latest"] if state == "hosted" else ["self-hosted"])
            with self.subTest(state=state):
                api = self.api(answer, actions=True)
                row = dict(name="suite", bucket="pending", link="https://github.com/example/checks/actions/runs/9/job/100")
                with patch.object(self.m, "time", api.clock):
                    api.ci.queued_too_long([[row]])
                    api.sleep(601)
                    if state == "hosted":
                        with self.assertRaisesRegex(self.m.Unavailable, "hosted CI did not start: suite"):
                            api.ci.queued_too_long([[row]])
                    else:
                        api.ci.queued_too_long([[row]])
                self.assertEqual(api.counts(), dict(job=2))

    def test_actions_jobs_still_complete_within_the_verdict_latency_bound(self):
        answer = self.transition("success", 301)
        before, after = self.api(answer, actions=True), self.api(answer, actions=True)
        self.assertEqual(before.run("before", complete=True), 0)
        self.assertEqual(after.run(complete=True), 0)
        self.assertLessEqual(after.tick - before.tick, 120)
        self.assertEqual(after.counts()["job"], 40)
        self.assertEqual([k for k, _, _ in after.calls[-4:]], ["checks", "status", "pr", "pr"])

    def transition(self, outcome, at, *, status=False, near=False):
        def answer(kind, started):
            body = WaitAPI.pending(kind, started)
            if kind == "pr" and started >= at:
                if outcome == "moved":
                    body["head"]["sha"] = "b" * 40
                if outcome == "closed":
                    body["state"] = "closed"
            if kind == "checks":
                for i, row in enumerate(body["check_runs"]):
                    if status and i == 39:
                        continue
                    if (near and i < 37) or (started >= at and outcome not in ("moved", "closed")):
                        row.update(status="completed", conclusion="success" if status else outcome)
                if status:
                    body["check_runs"].pop()
            if kind == "status" and status:
                body["statuses"] = [dict(context=NAMES[-1], state=outcome if started >= at else "pending")]
            return body
        return answer

    def test_verdicts_match_with_at_most_two_extra_minutes(self):
        for outcome, expected in (("success", 0), ("failure", 1), ("cancelled", 1), ("moved", 1), ("closed", 1)):
            for at in (1, 119, 301, 1799, 2701):
                for near in (False, True):
                    with self.subTest(outcome=outcome, at=at, near=near):
                        before = self.api(self.transition(outcome, at, near=near))
                        after = self.api(self.transition(outcome, at, near=near))
                        self.assertEqual(before.run("before"), expected)
                        self.assertEqual(after.run(), expected)
                        self.assertLessEqual(after.tick - before.tick, 120)
                        self.assertEqual(after.ci.head_moved, before.ci.head_moved)
                        self.assertEqual(after.ci.existing_red, before.ci.existing_red)
                        if outcome not in ("moved", "closed"):
                            self.assertEqual([kind for kind, _, _ in after.calls[-3:]], ["checks", "status", "pr"])

    def test_commit_status_changes_are_seen_within_two_extra_minutes(self):
        for outcome, expected in (("success", 0), ("failure", 1), ("error", 1)):
            for at in (1, 119, 301, 1799):
                with self.subTest(outcome=outcome, at=at):
                    answer = self.transition(outcome, at, status=True, near=True)
                    before, after = self.api(answer), self.api(answer)
                    self.assertEqual(before.run("before"), expected)
                    self.assertEqual(after.run(), expected)
                    self.assertLessEqual(after.tick - before.tick, 120)

    def test_a_late_change_keeps_its_verdict_within_the_existing_window(self):
        for cost, at in ((1, 245), (1, 248), (2, 257), (4, 275)):
            for outcome, expected in (("success", 0), ("failure", 1), ("cancelled", 1)):
                for pending in (None, 300):
                    with self.subTest(cost=cost, at=at, outcome=outcome, pending=pending):
                        answer = self.transition(outcome, at)
                        before = self.api(answer, minutes=5, read_seconds=cost)
                        after = self.api(answer, minutes=10 if pending else 5, read_seconds=cost)
                        after.ci.pending = pending
                        self.assertEqual(before.run("before"), expected)
                        self.assertEqual(after.run(), expected)
                        self.assertLessEqual(after.tick, 300)
                        self.assertTrue(all(t + s <= 300 for t, s in after.sleeps))
                        self.assertTrue(all(t < 300 for _, t, _ in after.calls))
                        self.assertEqual([kind for kind, _, _ in after.calls[-3:]], ["checks", "status", "pr"])
        slow = self.api(self.transition("failure", 264), minutes=5, read_seconds=5)
        self.assertEqual(slow.run(complete=True), 1, "a red read with no time left for the PR's answer is still told")
        self.assertEqual(slow.calls[-1][0], "status", "the PR read after that red did not fit")

    def test_final_green_completes_both_head_checks_and_git_verification(self):
        for cost, at, git_cost in ((1, 245, 0), (2, 257, 0), (1, 245, .25), (2, 257, 1), (4, 275, 0)):
            with self.subTest(cost=cost, at=at, git_cost=git_cost):
                answer = self.transition("success", at)
                before = self.api(answer, minutes=5, read_seconds=cost, git_seconds=git_cost)
                after = self.api(answer, minutes=10, read_seconds=cost, git_seconds=git_cost)
                before.ci.pending = after.ci.pending = 300
                self.assertEqual(before.run("before", complete=True), 0)
                self.assertEqual(after.run(complete=True), 0)
                self.assertLess(after.tick, 300)
                self.assertEqual([k for k, _, _ in after.calls[-4:]], ["checks", "status", "pr", "pr"])
                self.assertEqual([k for k, _ in after.git_calls[-3:]], ["rev-parse", "rev-parse", "status"])
                self.assertTrue(all(t + s <= 300 for t, s in after.sleeps))

    def test_a_waited_out_refusal_does_not_hold_back_later_checks(self):
        # A read's length says nothing about the next one: a refusal waited out for minutes once put off every poll
        # after it to one last read near the deadline.
        limited = lambda pause: self.m.RateLimited("command refused: gh api (exit 1, rate limit)", pause)
        broken = self.m.Unavailable("command refused: gh api (exit 1, server error)")
        for refusals, at in (([limited(1200)], 5000), ([limited(1800)], 4300), ([broken] * 22, 5000), ([broken] * 5, 7100)):
            ticks = {}
            for mode in ("before", "adaptive"):
                left = list(refusals)
                def answer(kind, started):
                    if kind == "checks" and started >= 1700 and left:
                        return left.pop()
                    return self.transition("success", at)(kind, started)
                api = self.api(answer, minutes=120)
                api.ci.on_road = True
                self.assertEqual(api.run(mode), 0, (len(refusals), at, mode))
                ticks[mode] = api.tick
            with self.subTest(refusals=len(refusals), at=at):
                self.assertLessEqual(ticks["adaptive"] - ticks["before"], 120)

    def test_a_late_red_no_test_made_ends_without_a_verdict(self):
        # The real judges read a cancelled or never-started run several times past its red: cut short, they say FAILED,
        # as in the preceding loop. The read times are chosen: at others (0.5 s) a red in the last seconds is cut so.
        red = dict(context="linux", state="failure", target_url="https://github.com/example/checks/actions/runs/9")
        for conclusion, steps in (("cancelled", [dict(name="suite", conclusion="success")]), ("failure", [])):
            job = dict(id=77, run_id=9, name="suite", status="completed", conclusion=conclusion, steps=steps,
                       run_attempt=1, labels=["self-hosted"], runner_name="runner" if steps else None)
            replies = (("/annotations", []), ("/jobs?", dict(total_count=1, jobs=[job])), ("/statuses", [red]),
                       ("/actions/runs/9", dict(status="completed", run_attempt=1, head_sha=HEAD)))
            for read_seconds, at in ((cost, at) for cost in (1, .4) for at in range(401, 600, 3)):
                def answer(kind, started):
                    body = WaitAPI.pending(kind, started)
                    if kind == "status":
                        body["statuses"] = [red if started >= at else dict(red, state="pending")]
                    return body
                with self.subTest(conclusion=conclusion, read_seconds=read_seconds, at=at):
                    api = self.api(answer, minutes=10, names=["linux"], read_seconds=read_seconds, actions=True,
                                   run_reads=lambda path: next((b for p, b in replies if p in path), None))
                    self.assertEqual(api.run(complete=True), 75)
                    self.assertFalse(api.ci.existing_red)

    def test_window_end_keeps_fresh_status_and_refusal_rules(self):
        for change in ("pending", "refused", "moved"):
            def answer(kind, started):
                body = self.transition("success", 245)(kind, started)
                if started >= 245:
                    if kind == "status" and change == "pending":
                        body["statuses"] = [dict(context=NAMES[-1], state="pending")]
                    if kind == "status" and change == "refused":
                        return self.m.Unavailable("command refused: gh api (exit 1, permission)")
                    if kind == "pr" and change == "moved":
                        body["head"]["sha"] = "b" * 40
                return body
            with self.subTest(change=change):
                before, after = self.api(answer, minutes=5), self.api(answer, minutes=5)
                self.assertEqual(after.run(), before.run("before"))
                self.assertLessEqual(after.tick, 300)
                if change == "refused":
                    self.assertIn(("status", "refused"), [(k, s) for k, _, s in after.calls])

    def test_window_end_respects_allowance_backoff(self):
        api = self.api(self.transition("success", 245), minutes=5)
        api.ci.polls.allowances[1600] = 300.0   # the next permitted check is outside this window
        self.assertEqual(api.run(), ("Deadline", self.m.WAIT_EXPIRED))
        self.assertEqual(api.counts(), dict(pr=1, checks=1, status=1))
        self.assertEqual(api.tick, 300)

    def test_window_end_survives_a_pr_probe_due_in_the_same_slot(self):
        answer = self.transition("success", 865)
        before, after = self.api(answer, minutes=16), self.api(answer, minutes=16)
        before.ci.pending = after.ci.pending = 907
        self.assertEqual(before.run("before"), 0)
        self.assertEqual(after.run(), 0)
        self.assertLessEqual(after.tick, 907)
        self.assertTrue(all(t < 907 for _, t, _ in after.calls))
        self.assertEqual([kind for kind, _, _ in after.calls[-3:]], ["checks", "status", "pr"])

    def test_window_end_reads_a_cached_pending_or_missing_commit_status(self):
        for initial in ("pending", None):
            for outcome, expected in (("success", 0), ("failure", 1)):
                def answer(kind, started):
                    body = self.transition(outcome, 245, status=True, near=True)(kind, started)
                    if kind == "status" and started < 245:
                        body["statuses"] = [dict(context=NAMES[-1], state=initial)] if initial else []
                    return body
                with self.subTest(initial=initial, outcome=outcome):
                    before, after = self.api(answer, minutes=5), self.api(answer, minutes=5)
                    self.assertEqual(before.run("before"), expected)
                    self.assertEqual(after.run(), expected)
                    self.assertLessEqual(after.tick, 300)
                    self.assertEqual([kind for kind, _, _ in after.calls[-3:]], ["checks", "status", "pr"])

    def test_cancelled_whole_keeps_its_no_verdict(self):
        for mode in ("before", "adaptive"):
            api = self.api(self.transition("cancelled", 301))
            # Existing suites exercise the real cancellation classifier and rerun policy with job/log fixtures.
            api.ci._void_reds = lambda *a: "required run"
            api.ci.rerun_cancelled = lambda *a: False
            result = api.run(mode)
            self.assertEqual(result[0], "Unavailable")
            self.assertIn("CI run cancelled whole", result[1])

    def test_progress_and_jitter_spread_polls_within_the_deadline(self):
        seen = []
        for seed in (3, 7, 19):
            api = self.api(self.transition("success", 10 ** 6, near=True), minutes=10, seed=seed)
            self.assertEqual(api.run(), ("Deadline", self.m.WAIT_EXPIRED))
            starts = self.assert_cadence(api, 26, 33)
            early = Counter(kind for kind, t, _ in api.calls if t < 540)
            self.assertLess(early["status"], early["checks"] / 2)
            fresh = [b[0] for a, b in zip(api.calls, api.calls[1:]) if a[0] == "checks" and a[1] >= 540]
            self.assertGreaterEqual(len(fresh), 3)
            self.assertEqual(set(fresh), {"status"}, "every check of the last tenth reads the statuses afresh")
            self.assertEqual(api.counts()["pr"], 2, "fast check polls keep the independent five-minute PR timer")
            self.assertEqual(api.tick, 600)
            seen.append(starts)
        self.assertEqual(len({tuple(times) for times in seen}), 3)

    def test_sibling_jobs_keep_an_aggregate_wait_slow(self):
        def answer(kind, started):
            body = WaitAPI.pending(kind, started)
            if kind == "checks":
                body["check_runs"][0].update(status="completed", conclusion="success")
            return body
        api = self.api(answer, names=NAMES[:2])   # two required contexts, forty visible jobs
        self.assertEqual(api.run(), ("Deadline", self.m.WAIT_EXPIRED))
        self.assertLessEqual(len(api.calls), 150)
        self.assert_cadence(api, 112, 123)

    def test_duplicate_required_names_count_each_pending_job(self):
        rows = [dict(name="suite", bucket="pass")] + [dict(name="suite", bucket="pending") for _ in range(39)]
        self.assertEqual(self.m.ghpoll.progress([rows], rows), (39, True))
        self.assertEqual(self.m.ghpoll.progress([rows, []], rows), (40, True))   # thirty-nine jobs plus a missing context
        for required, actions in ((True, False), (False, False), (True, True), (False, True)):
            def answer(kind, started):
                body = WaitAPI.pending(kind, started)
                if kind == "checks":
                    for row in body["check_runs"]:
                        row["name"] = "suite"
                    body["check_runs"][0].update(status="completed", conclusion="success")
                return body
            with self.subTest(required=required, actions=actions):
                api = self.api(answer, names=["suite"] if required else ["missing"], actions=actions)
                self.assertEqual(api.run(), ("Deadline", self.m.WAIT_EXPIRED))
                self.assertLessEqual(len(api.calls), 150)
                self.assert_cadence(api, 112, 123)

    def test_status_snapshots_are_separate_for_each_head(self):
        api = self.api(self.transition("success", 10 ** 6, near=True))
        with patch.object(self.m, "time", api.clock):
            for head in (HEAD, HEAD, "b" * 40):
                api.ci.checks(17, head=head, names=NAMES)
        self.assertEqual(api.counts(), dict(checks=3, status=2))

    def test_queued_missing_and_many_jobs_keep_the_slow_cadence(self):
        for state in ("queued", "in_progress", "missing"):
            def answer(kind, started):
                body = WaitAPI.pending(kind, started)
                if kind == "checks":
                    for row in body["check_runs"]:
                        row["status"] = "queued" if state == "queued" else "in_progress"
                    if state == "missing":
                        body["check_runs"] = []
                return body
            with self.subTest(state=state):
                api = self.api(answer, minutes=10)
                self.assertEqual(api.run(), ("Deadline", self.m.WAIT_EXPIRED))
                self.assert_cadence(api, 112, 123)

    def test_terminal_candidate_refreshes_a_previously_green_status(self):
        def answer(kind, started):
            body = self.transition("success", 61, near=True)(kind, started)
            if kind == "status":
                body["statuses"] = [dict(context=NAMES[-1], state="success" if started < 61 else "pending")]
            return body
        api = self.api(answer, minutes=5)
        self.assertEqual(api.run(), ("Deadline", self.m.WAIT_EXPIRED))
        self.assertEqual(api.ci.ci_passed, 0)

    def test_final_status_refusal_preserves_the_existing_no_answer_policy(self):
        def answer(kind, started):
            if kind == "status" and started >= 61:
                return self.m.Unavailable("command refused: gh api (exit 1, permission)")
            return self.transition("success", 61, near=True)(kind, started)
        for mode in ("before", "adaptive"):
            api = self.api(answer, minutes=5)
            self.assertEqual(api.run(mode), ("Unavailable", "command refused: gh api (exit 1, permission)"))

    def test_short_and_pending_deadlines_bound_every_sleep(self):
        for seconds in (1, 4, 17, 119):
            api = self.api(minutes=10)
            api.ci.pending = seconds
            self.assertEqual(api.run(), ("Deadline", self.m.WAIT_EXPIRED))
            self.assertTrue(all(at < seconds for _, at, _ in api.calls))
            self.assertTrue(all(at + delay <= seconds for at, delay in api.sleeps))


if __name__ == "__main__":
    unittest.main(verbosity=2)
