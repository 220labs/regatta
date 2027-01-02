#!/usr/bin/env python3
"""S50: real bounded Actions listings, S40 logs and public profile blobs; no network or checked-out execution.

The small matrix, gather log, label events and omitted inventory rows are explicitly synthetic.
"""
from __future__ import annotations

import copy
from dataclasses import fields, replace
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
_STATE = tempfile.TemporaryDirectory()
for _part in ("config", "seat"):
    (Path(_STATE.name) / _part).mkdir()
_ENV = patch.dict(os.environ, REGATTA_CONFIG=str(Path(_STATE.name) / "config"), HOME=str(Path(_STATE.name) / "seat"))
_ENV.start()
sys.path[:0] = [str(HERE.parent / "bin"), str(HERE)]
import ci_actions as ca  # noqa: E402
import ci_build as cb  # noqa: E402
import ci_examples as ce  # noqa: E402
import ci_profile as cp  # noqa: E402
import test_ci_profile as fixture  # noqa: E402


def tearDownModule() -> None:
    _ENV.stop()
    _STATE.cleanup()


class Hub(ca.Actions):
    def __init__(self, run: dict, jobs: list, logs: dict) -> None:
        super().__init__("acme/widget", time.monotonic() + 120)
        self.table, self.logs, self.reverse = {run["id"]: [(run, jobs)]}, logs, False

    def spend(self) -> None:
        self._left()
        if self.requests >= ca.MAX_REQUESTS:
            raise ca.Unknown("out of requests (%d)" % ca.MAX_REQUESTS)
        self.requests += 1

    def json(self, path: str, **query: object) -> dict:
        self.spend()
        m = re.fullmatch(r"actions/runs/(\d+)(?:/attempts/(\d+)(/jobs)?)?", path)
        if m:
            tries = self.table[int(m[1])]
            row, jobs = tries[int(m[2] or len(tries)) - 1]
            if not m[3]:
                return copy.deepcopy(row)
            rows, key = jobs, "jobs"
        elif path.startswith("actions/jobs/"):
            return copy.deepcopy(next(j for tries in self.table.values() for _, js in tries for j in js
                                      if j["id"] == int(path.rsplit("/", 1)[1])))
        else:
            assert path == "actions/workflows/check-linux.yml/runs"
            rows, key = [t[-1][0] for t in self.table.values()], "workflow_runs"
            rows = sorted(rows, key=lambda r: r["id"], reverse=self.reverse)
        at = (query["page"] - 1) * query["per_page"]
        return {"total_count": len(rows), key: copy.deepcopy(rows[at:at + query["per_page"]])}

    def _run(self, path: str, *flags: str) -> tuple[int, bytes, bytes]:
        self.spend()
        return 0, self.logs[int(path.split("/")[2])].encode(), b""


def gather(job: dict, env: dict, body: str) -> str:
    """Synthetic lifecycle/step framing, with the real gather's env and post output vocabulary."""
    at = job["started_at"]
    job["steps"] = [{"name": n, "number": i, "status": "completed", "conclusion": "success",
                     "started_at": at, "completed_at": at}
                    for i, n in enumerate(("Set up job", "post check-linux", "Complete job"), 1)]
    lines = ["Current runner version: '2.338.0'", "Complete job name: gather", "##[group]Run set -u",
             "\x1b[36;1mset -u\x1b[0m", "shell: /usr/bin/bash -e {0}", "env:",
             *("  %s: %s" % p for p in env.items()), "##[endgroup]", body, "Cleaning up orphan processes"]
    return "\n".join(at.removesuffix("Z") + ".0000000Z " + s for s in lines) + "\n"


class PRValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.seed = fixture.seed_repo(Path(cls.tmp.name), fixture.PUBLIC_BLOBS)

    def setUp(self) -> None:
        saved = ce.Provider()
        self.run = saved.run(1005)
        old = self.run["head_sha"]
        self.run["head_sha"] = self.seed["head"]
        self.jobs = saved.jobs(1005)["jobs"]
        self.logs = {}
        for j in self.jobs:
            j["head_sha"] = self.seed["head"]
            if j["name"] != "gather" and j["name"] != "supersede":
                self.logs[j["id"]] = saved.job_log(j["id"]).replace(old, self.seed["head"]).replace(old[:9], self.seed["head"][:9])
        self.ids = [cb.SUITE_JOB_RE.fullmatch(j["name"])[1] for j in self.jobs if cb.SUITE_JOB_RE.fullmatch(j["name"])]
        self.logs[500022] = re.sub(r'check-linux: on GitHub Actions: \[.*\]',
                                 "check-linux: on GitHub Actions: " + json.dumps(self.ids), self.logs[500022])
        self.url = "https://github.com/acme/widget/actions/runs/1005"
        self.env = {"REPO": "acme/widget", "PR": "7", "SHA": self.seed["head"], "RESULT": "failure",
                    "URL": self.url, "ROUND": "", "COUNT": "0"}
        self.logs[500027] = gather(self.jobs[-1], self.env, "check-linux: failure, a Linux suite failed on GitHub Actions (failure)")
        self.api = Hub(self.run, self.jobs, self.logs)
        self.summary = cb.BuildSummary(**{**dict.fromkeys(f.name for f in fields(cb.BuildSummary)),
                                         "tested": self.seed["head"], "ci_mode": "full"})
        self.patch = patch.object(cp, "verify_pr", fixture.public_fixture_table().verify_pr)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def context(self, mode: str = "full") -> cb.ResolvedContext:
        children = tuple(cb.ResolvedChild(j["name"], cb.SUITE_JOB_RE.fullmatch(j["name"])[1], 1005, j["id"],
                                         self.run["run_attempt"], j["id"], "", 1, {}, copy.deepcopy(j))
                         for j in self.jobs if j["conclusion"] == "failure")
        snap = {"run": copy.deepcopy(self.run), "jobs": copy.deepcopy(self.jobs), "merge": self.seed["merge"],
                "captured_base": self.seed["base"], "base_tip": self.seed["base"], "captured_at": time.time(),
                "logs": {str(j["id"]): {"text": self.logs[j["id"]],
                          "sha256": hashlib.sha256(self.logs[j["id"]].encode()).hexdigest()}
                         for j in self.jobs if j["conclusion"] == "failure"}}
        red = cb.ResolvedRun(cb.LINUX_CTX, cb.ROUND_CTX if mode == "round" else cb.LINUX_CTX, (), 1005,
                             self.run["run_attempt"], (), self.url, snap, copy.deepcopy(self.run),
                             tuple(copy.deepcopy(self.jobs)), {"description": "a Linux suite failed on GitHub Actions (failure)"})
        return cb.ResolvedContext(self.summary, "acme/widget", 7, "main", mode, (), {}, None, (red,), children)

    def validate(self, ctx: cb.ResolvedContext | None = None) -> cb.PRAttempt:
        self.api.requests = 0   # each call is a pass of its own
        return cb.validate_pr_attempt(self.api, self.seed["repo"], ctx or self.context())

    def test_saved_setup_and_two_failures_are_kept(self) -> None:
        got = self.validate()
        self.assertEqual(len(got.suites), 3)
        self.assertEqual(got.suites[0].profile.provenance, "merge-commit")
        j = next(j for j in self.jobs if j["id"] == 500025)
        j["conclusion"] = "failure"
        next(s for s in j["steps"] if s["name"] == "the suite")["conclusion"] = "failure"
        got = self.validate()
        self.assertEqual({s.job["id"] for s in got.suites if s.job["conclusion"] == "failure"}, {500024, 500025})
        self.assertEqual(len(got.context.children), 2)

    def test_zero_carry_round_and_whole_scope_fallback(self) -> None:
        base = self.logs[500022]
        for reason in ("carried 0 of 3", "the earlier heads' verdicts did not read: the round's whole scope runs"):
            self.logs[500022] = re.sub(r"check-linux: nothing carried from .*", "check-linux: round — " + reason,
                                     base).replace("check-linux: on GitHub Actions:", "check-linux: round on GitHub Actions:")
            self.env["ROUND"] = "true"
            self.logs[500027] = gather(self.jobs[-1], self.env, "check-linux: failure, round: failed")
            ctx = self.context("round")
            ctx.red_runs[0].status_row["description"] = "round: failed"
            self.assertEqual(len(self.validate(ctx).suites), 3)
        self.logs[500022] = self.logs[500022].replace(reason, "carried 1 of 4: helm from old")
        with self.assertRaisesRegex(cb.Unknown, "zero carry"):
            self.validate(self.context("round"))

    def stamp(self, after: int) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ca.at(self.run["created_at"]) + after))

    def sibling(self, trigger: str = "skipped", *, line: str = "", after: int = 7200) -> None:
        """A later label event's run, made AFTER seconds past the red run's start: by default once that run is over."""
        run = dict(self.run, id=2000, run_number=self.run["run_number"] + 1, conclusion="success",
                   created_at=self.stamp(after), run_started_at=self.stamp(after))
        jobs = [dict(self.jobs[0], id=600001 + i, run_id=2000, name=n, conclusion=trigger if n == "trigger" else "skipped")
                for i, n in enumerate(sorted(cb.LINUX_NOOP_JOBS))]
        for job in jobs:
            if job["conclusion"] == "skipped":
                job["steps"] = []
        self.api.table[2000] = [(run, jobs)]
        if trigger == "success":
            text = self.logs[500022].replace("ACTION: synchronize", "ACTION: labeled").replace(self.url, self.url.replace("1005", "2000"))
            original = self.jobs[0]
            step = cb.cl.split_steps(original, text)["scope, then run here, trigger or report"]
            lines = text.splitlines()
            begin = next(i for i, l in enumerate(lines) if l.split(" ", 1)[1] == step.body[0])
            post = next(i for i, l in enumerate(lines) if l.endswith(" Post job cleanup."))
            said = line or self.seed["head"] + " already has check-linux (failure) from a run: label event spends nothing"
            text = "\n".join([*lines[:begin], lines[begin].split(" ", 1)[0] + " check-linux: " + said, *lines[post:]]) + "\n"
            j = next(j for j in jobs if j["name"] == "trigger")
            j["steps"] = copy.deepcopy(original["steps"])
            next(s for s in j["steps"] if s["name"] == "route the Linux suites")["conclusion"] = "skipped"
            self.logs[j["id"]] = text

    def test_label_noops_and_real_supersession_in_both_orders(self) -> None:
        head = self.seed["head"]
        for kind, line in (("skipped", ""), ("success", ""),
                           ("success", head + " already has its round verdict (failure) from a run: spends nothing"),
                           ("success", "skipped \u2014 held, no check asked"),
                           ("success", "skipped \u2014 held, ask is pinned to %s, not %s" % ("a" * 12, head[:12])),
                           ("success", "claude/x/2026-12-26-y is at %s now, not %s: its own run judges it" % ("b" * 40, head)),
                           ("success", "claude/x/2026-12-26-y is gone: nothing to judge")):
            self.sibling(kind, line=line)
            for self.api.reverse in (False, True):
                with self.subTest(kind=kind, line=line, reverse=self.api.reverse):
                    self.validate()
        for line in ("held, no check asked, but origin/main has not carried an asker for 3 h yet: runs as before",
                     "x is at %s now, not %s: its own run judges it" % ("b" * 40, "c" * 40)):
            self.sibling("success", line=line)
            with self.subTest(refused=line), self.assertRaisesRegex(cb.Unknown, "newer PR run"):
                self.validate()
        self.sibling()
        self.api.table[2000][0][1][-1]["name"] = "suite (helm)"
        for self.api.reverse in (False, True):
            with self.assertRaisesRegex(cb.Unknown, "newer PR run"):
                self.validate()

    def test_label_noop_after_the_merge_was_pinned(self) -> None:
        """The merge's base read is an early poll's; the failing pass read the base again, and that one counts too."""
        self.sibling("success", after=3600)
        ctx = self.context()
        ctx.red_runs[0].captured_run["captured_at"] = ca.at(self.stamp(60))
        with self.assertRaisesRegex(cb.Unknown, "newer PR run"):
            self.validate(ctx)
        for after, fine in ((3600, True), (3599, False)):
            seen = replace(ctx, summary=replace(self.summary, ci_failed_at=self.stamp(after), observed_main=self.seed["base"]))
            with self.subTest(after=after):
                if fine:
                    self.validate(seen)
                else:
                    with self.assertRaisesRegex(cb.Unknown, "newer PR run"):
                        self.validate(seen)

    def test_older_run_rerun_after_the_selected_one(self) -> None:
        self.sibling()
        row = self.api.table.pop(2000)[0][0]
        for attempt, after, fine in ((1, 7200, True), (2, -600, True), (2, 7200, False)):
            old = dict(row, run_number=self.run["run_number"] - 1, run_attempt=attempt, run_started_at=self.stamp(after))
            self.api.table[2000] = [(old, [])] * attempt
            with self.subTest(attempt=attempt, after=after):
                if fine:
                    self.validate()
                else:
                    with self.assertRaisesRegex(cb.Unknown, "older PR run was rerun"):
                        self.validate()

    def test_moved_pull_request_metadata_and_missing_description(self) -> None:
        ctx = self.context()
        self.run["pull_requests"] = [{"number": 7, "base": {"ref": "main", "sha": "d" * 40}, "head": {"sha": "e" * 40}}]
        self.validate(ctx)
        ctx.red_runs[0].status_row["description"] = None
        with self.assertRaisesRegex(cb.Unknown, "gather"):
            self.validate(ctx)

    def test_round_request_with_resolved_full_execution(self) -> None:
        ctx = self.context()   # the status S49 selected is full, even though the request was a round
        ctx = replace(ctx, ci_mode="round", summary=replace(self.summary, ci_mode="round"))
        self.assertEqual(ctx.red_runs[0].judged_as, cb.LINUX_CTX)
        self.assertEqual(len(self.validate(ctx).suites), 3)
        self.env["ROUND"] = "true"
        self.logs[500027] = gather(self.jobs[-1], self.env,
                                  "check-linux: failure, a Linux suite failed on GitHub Actions (failure)")
        with self.assertRaisesRegex(cb.Unknown, "gather"):
            self.validate(ctx)

    def test_full_attempt_without_previous_head(self) -> None:
        original = self.logs[500022]
        without_carry = re.sub(r"(?m)^.*Z check-linux: nothing carried from .*\n", "", original)
        self.assertNotEqual(without_carry, original)
        for action in ("opened", "ready_for_review"):
            with self.subTest(action=action):
                text = without_carry.replace("ACTION: synchronize", "ACTION: " + action)
                text = re.sub(r"(?m)^(.*Z   BEFORE:).*", r"\1 ", text)
                self.logs[500022] = text
                self.assertEqual(len(self.validate().suites), 3)
                self.logs[500022] = re.sub(r"(?m)^.*Z   BEFORE:.*\n", "", text)
                with self.assertRaisesRegex(cb.Unknown, "zero carry"):
                    self.validate()
        for line in ("no judge worktree of origin/main: nothing carried",
                     "run 77 ended failure as this head began to wait: its own share runs"):
            self.logs[500022] = re.sub(r"(?m)^(.*Z check-linux: )nothing carried from .*$", r"\1" + line, original)
            with self.subTest(line=line):
                self.assertEqual(len(self.validate().suites), 3)
        self.logs[500022] = without_carry   # a nonempty BEFORE still needs positive no-carry evidence
        with self.assertRaisesRegex(cb.Unknown, "zero carry"):
            self.validate()

    def test_inventory_and_capture_refusals(self) -> None:
        ctx = self.context()
        mutations = (
            lambda: self.jobs.append(copy.deepcopy(self.jobs[2])),
            lambda: self.jobs.pop(2),
            lambda: self.jobs[2].update(conclusion="cancelled"),
            lambda: self.run.update(status="in_progress", run_attempt=2),
            lambda: ctx.red_runs[0].captured_run.update(merge_unknown=True),
            lambda: ctx.red_runs[0].captured_run["logs"]["500024"].update(unknown=True, text=None),
        )
        for change in mutations:
            with self.subTest(change=change):
                before = copy.deepcopy((self.run, self.jobs, ctx.red_runs[0].captured_run))
                change()
                with self.assertRaises(cb.Unknown):
                    self.validate(ctx)
                self.run.clear(); self.run.update(before[0])
                self.jobs[:] = before[1]
                ctx.red_runs[0].captured_run.clear(); ctx.red_runs[0].captured_run.update(before[2])

    def test_wrong_checkout_setup_failure_and_missing_action(self) -> None:
        for old, new in ((self.seed["head"], "a" * 40), (cp.CHECKOUT_ACTION_SHA, "a" * 40)):
            with self.subTest(old=old):
                text = self.logs[500025]
                self.logs[500025] = text.replace(old, new)
                with self.assertRaises(cb.Unknown):
                    self.validate()
                self.logs[500025] = text
        saved = ce.Provider()
        bad = saved.jobs(1001)["jobs"][1]
        with self.assertRaisesRegex(cb.cl.Unknown, "suite step did not run|tools step"):
            cb.cl.read_setup(bad, saved.job_log(500002), run=saved.run(1001), expected_sha=bad["head_sha"])

    def test_failed_only_rerun_and_deadline(self) -> None:
        old = copy.deepcopy((self.run, self.jobs))
        self.run["run_attempt"] = 2
        for j in self.jobs:
            j["run_attempt"] = 2
        self.api.table[1005] = [old, (self.run, self.jobs)]
        with self.assertRaisesRegex(cb.Unknown, "mixes jobs"):
            self.validate()
        self.api.until = time.monotonic() - 1
        with self.assertRaisesRegex(cb.Unknown, "out of time"):
            self.validate()

    def test_matrix_gather_and_carry_evidence_refusals(self) -> None:
        for jid, old, new, reason in (
            (500022, json.dumps(self.ids), '["missing"]', "matrix"),
            (500022, "nothing carried from", "carried from", "zero carry"),
            (500022, "PR: 7", "PR: 8", "another repository, head or PR"),
            (500027, "RESULT: failure", "RESULT: cancelled", "gather"),
            (500027, "check-linux: failure,", "check-linux: success,", "gather"),
            (500027, "COUNT: 0", "COUNT: 1", "gather"),
        ):
            with self.subTest(reason=reason, new=new):
                text = self.logs[jid]
                self.assertIn(old, text)
                self.logs[jid] = text.replace(old, new)
                with self.assertRaisesRegex(cb.Unknown, reason):
                    self.validate()
                self.logs[jid] = text
        for key, value in (("merge", self.seed["head"]), ("captured_at", 1), ("merge_unknown", True)):
            ctx = self.context()
            ctx.red_runs[0].captured_run[key] = value
            with self.subTest(key=key), self.assertRaises(cb.Unknown):
                self.validate(ctx)
        ctx = self.context()
        ctx.red_runs[0].captured_run["logs"].clear()
        with self.assertRaisesRegex(cb.Unknown, "log is missing"):
            self.validate(ctx)

    def test_child_cancellation_missing_check_and_setup_failure_through_entry(self) -> None:
        self.jobs.append(dict(self.jobs[2], id=9, name="extra branch job", conclusion="success"))
        with self.assertRaisesRegex(cb.Unknown, "unexplained, missing or non-green children"):
            self.validate()
        self.jobs.pop()
        j = self.jobs[2]
        j["conclusion"] = "cancelled"
        with self.assertRaisesRegex(cb.Unknown, "non-green children"):
            self.validate()
        j["conclusion"] = "failure"
        ctx = self.context()
        with self.assertRaisesRegex(cb.Unknown, "resolved child checks"):
            self.validate(replace(ctx, children=()))
        next(s for s in j["steps"] if s["name"] == "the suite")["conclusion"] = "skipped"
        with self.assertRaisesRegex(cb.Unknown, "suite step did not run|step output falls outside step window"):
            self.validate()

    def test_s40_full_inventory_with_synthetic_omitted_successes(self) -> None:
        # S40's saved `jobs` is intentionally short: fill every `others` row explicitly, never silently credit it.
        source = ce.Provider().attempts[1005, 1]
        template = next(j for j in self.jobs if j["id"] == 500025)
        for i, name in enumerate(source["others"]["success"]):
            job = dict(copy.deepcopy(template), name=name, id=700000 + i)
            self.jobs.append(job)
            self.logs[job["id"]] = self.logs[500025].replace(template["name"], name)
        self.assertEqual(len(self.jobs), source["total_count"])
        ids = [cb.SUITE_JOB_RE.fullmatch(j["name"])[1] for j in self.jobs if cb.SUITE_JOB_RE.fullmatch(j["name"])]
        self.logs[500022] = self.logs[500022].replace(json.dumps(self.ids), json.dumps(ids))
        ctx, asked, ask = self.context(), [], cp.GitRepo._ask
        with patch.object(cp.GitRepo, "_ask", lambda repo, *a: asked.append(a[1:]) or ask(repo, *a)):
            self.assertEqual(len(self.validate(ctx).suites), len(ids))
        self.assertEqual(len(asked), len(set(asked)))   # git answers each read once, however many suites ask it
        # One request a passing suite: S49 and S51 share this budget (about 7 each), with 50 ids on the Linux list.
        self.assertLessEqual(self.api.requests, len(ids) + 12)

    def test_pending_sibling_stale_attempt_and_last_read_race(self) -> None:
        self.sibling()
        row = self.api.table[2000][0][0]
        row["status"] = "in_progress"
        for self.api.reverse in (False, True):
            with self.assertRaisesRegex(cb.Unknown, "not completed"):
                self.validate()
        self.api.table.pop(2000)
        ctx = self.context()
        self.run["run_attempt"] = 2
        with self.assertRaisesRegex(cb.Unknown, "latest attempt changed"):
            self.validate(ctx)
        self.run["run_attempt"] = 1
        runs = self.api.runs
        calls = []

        def listing(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                self.sibling()
                self.api.table[2000][0][0]["status"] = "queued"
            return runs(*args, **kwargs)

        with patch.object(self.api, "runs", side_effect=listing), self.assertRaisesRegex(cb.Unknown, "not completed"):
            self.validate()


if __name__ == "__main__":
    unittest.main()
