#!/usr/bin/env python3
"""S52: real frozen summaries, bounded Actions, profiles and S40 setup logs; synthetic complete suite bodies.

The fixtures use S45's public workflow examples and never read a private workflow or contact a service.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "bin"), str(HERE)]
import ci_actions as ca  # noqa: E402
import ci_profile as cp  # noqa: E402
import ci_examples as ce  # noqa: E402
import test_ci_profile as pf  # noqa: E402
import test_ci_pr_attempt as p50  # noqa: E402
import test_ci_build as b48  # noqa: E402
from test_ci_log import _replace_suite_body, _set_conclusion  # noqa: E402


def tearDownModule():
    p50.tearDownModule()


def body(mid, *, label="shared", detail="1", extra=(), rc=1, assertion=None, passing_extra=()):
    members = pf.MEMBERS[mid]
    lines = ["=== bash modules/wharf-runs/tests/check.sh --shard " + mid.rsplit("-", 1)[1],
             "== lanes: 1, printed as it runs", "== lane 1 of 1: " + " ".join(members) + " (printed as it runs)"]
    for i, member in enumerate(members):
        lines += ["== " + member, "  ok   kept case"]
        if i == 0:
            diagnostic = assertion if assertion is not None else "expected [0] got [%s]" % detail
            lines += (("  FAIL %s: %s" % (label, diagnostic)).splitlines() if rc else []) + list(extra)
        else:
            lines += list(passing_extra)
        lines += ["  (%s: 1 s, exit %d)" % (member, rc if i == 0 else 0)]
    return lines + ["== lane 1 of 1 — exit %d, 1 s" % rc, "== lanes: all ended in 1 s"] + (
        ["== failure summary (last 24 entries; full logs above)", "[%s]   (%s: 1 s, exit %d)" % (members[0], members[0], rc)] if rc else []) + ["=== rc=%d 1s" % rc] + (
        ["##[error]Process completed with exit code %d." % rc] if rc else [])


def unittest_output(values, *, error=False, fail=False, filename="<string>", doc="", rc=1):
    """Real unittest diagnostics, with one occurrence of the same test name per value."""
    source = ("import json, sys, unittest\n"
              "values = json.loads(sys.argv[1])\n"
              "pending = iter(values)\n"
              "class Actual(unittest.TestCase):\n"
              "    def test_value(self):\n"
              + ("        %r\n" % doc if doc else "")
              + ("        raise ValueError(next(pending))\n" if error else
                 "        self.fail(next(pending))\n" if fail else
                 "        self.assertEqual(next(pending), 'ready')\n")
              + "suite = unittest.TestSuite(Actual('test_value') for _ in values)\n"
              "result = unittest.TextTestRunner(stream=sys.stdout).run(suite)\n"
              "sys.exit(not result.wasSuccessful())\n")
    child = subprocess.run([sys.executable, "-B", "-c", "import sys; exec(compile(%r, sys.argv[2], 'exec'))" % source,
                            json.dumps(values), filename], capture_output=True, text=True, timeout=10,
                           stdin=subprocess.DEVNULL)
    if child.returncode != rc:
        raise AssertionError((child.returncode, child.stdout, child.stderr))
    return child.stdout.splitlines()


def timed(output, seconds):
    """The same output with another elapsed time, which two real runs never share."""
    return [re.sub(r"^(Ran \d+ tests? in ).*", r"\g<1>%ss" % seconds, line) for line in output]


def unittest_body(output):
    rows = body(pf.JOBS)
    at = rows.index("  FAIL shared: expected [0] got [1]")
    rows[at:at + 1] = output
    return rows


def traceback_output(values):
    """Real uncaught exceptions; argv keeps each message out of the printed source line."""
    rows = []
    for value in values:
        child = subprocess.run([sys.executable, "-B", "-c", "import sys; raise ValueError(sys.argv[1])", value],
                               capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        if child.returncode != 1:
            raise AssertionError((child.returncode, child.stdout, child.stderr))
        rows.extend(child.stderr.splitlines())
    return rows


class Comparison(b48._CiBuildFixture, unittest.TestCase):
    SLUG, CHECK_RUN_ID, CHECK_JOB_ID, LINUX_RUN_ID, CHILD_JOB_1 = "acme/widget", 900, 901, 1005, 500025
    seed_contract = b48._CiBuildFixture.seed_repo
    make_hub = b48.CiBuildResolve.make_hub
    make_resolved_summary = b48.CiBuildResolve.make_resolved_summary

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ca = ca

    def seed_repo(self):
        pf._write_blobs(self.repo, {**pf.PUBLIC_BLOBS, **pf.SHARD_BLOBS})
        self.write(".github/main-protection.json", json.dumps({"required_status_checks": {
            "checks": [{"context": "check"}, {"context": "ci/circleci: check-linux", "app_id": -1}]}}))
        self.seed_contract()

    def setUp(self):
        super().setUp()
        day = datetime.now(timezone.utc).date() - timedelta(days=1)
        self.shift = lambda text: re.sub(r"2026-12-(25|26)", lambda m: str(day - timedelta(days=26 - int(m[1]))), text)
        with patch.dict("os.environ", GIT_COMMITTER_DATE=str(day) + "T00:00:00Z"):
            merge = self.git("commit-tree", self.head_sha + "^{tree}", "-p", self.main_sha, "-p", self.head_sha, "-m", "fixture merge")
        self.pr = p50.PRValidation()
        self.pr.seed = {"head": self.head_sha, "base": self.main_sha, "merge": merge, "repo": str(self.repo)}
        self.pr.setUp()
        self.addCleanup(self.pr.doCleanups)
        self.pr.patch.stop()
        saved = ce.Provider()
        self.night = saved.run(1004)
        self.night["head_sha"] = self.main_sha
        self.njobs = saved.jobs(1004)["jobs"]
        self.logs = self.pr.logs
        for j in self.njobs:
            old = j["head_sha"]
            j["head_sha"] = self.main_sha
            self.logs[j["id"]] = saved.job_log(j["id"]).replace(old, self.main_sha).replace(old[:9], self.main_sha[:9])
        for j in self.pr.jobs:
            if j["id"] == 500024:
                j.update(_set_conclusion(j, "success"))
                self.logs[j["id"]] = self.logs[j["id"]].replace("=== rc=1", "=== rc=0").replace("##[error]Process completed with exit code 1.", "")
        for mid in pf.MEMBERS:
            for jobs, jid in ((self.pr.jobs, pf.LOGS[mid][0]), (self.njobs, pf.LOGS[mid][1])):
                j = next(j for j in jobs if j["id"] == jid)
                j.update(_set_conclusion(j, "failure"))
                self.logs[jid] = _replace_suite_body(self.logs[jid], body(mid))
        self.pr.run = json.loads(self.shift(json.dumps(self.pr.run)))
        self.pr.jobs = json.loads(self.shift(json.dumps(self.pr.jobs)))
        self.night = json.loads(self.shift(json.dumps(self.night)))
        self.night["conclusion"] = "failure"
        self.njobs = json.loads(self.shift(json.dumps(self.njobs)))
        self.logs.update({k: self.shift(v) for k, v in self.logs.items()})
        blobs = {p: ("100755" if p.endswith(".sh") and p != cp.PR_WORKFLOW else "100644", (self.repo / p).read_bytes())
                 for p in set(cp.SETUP_PATHS) | {cp.PR_WORKFLOW}}
        # Preserve actual fixture modes, not an inferred shell-file mode.
        blobs = {p: (self.git("ls-tree", self.head_sha, p).split()[0], raw) for p, (_, raw) in blobs.items()}
        pr_wf, main_wf, setup = pf._fixture_parts(blobs)
        reviews = tuple(pf.fixture_shard(str(self.repo), rev, mid) for rev in (self.main_sha, self.head_sha) for mid in pf.MEMBERS)
        self.table = cp.ProfileTable((pr_wf, main_wf), (setup,), reviews)
        for name in ("verify_pr", "verify_pair", "verify_shard", "shard_at", "same_inputs", "fork_of"):
            p = patch.object(cp, name, getattr(self.table, name))
            p.start()
            self.addCleanup(p.stop)

    def compare(self, *, mode="full", **kwargs):
        hub = self.make_hub(child_jobs=[(j["id"], j["name"], j["conclusion"]) for j in self.pr.jobs if j["name"].startswith("suite (")],
                            linux_ctx="check-linux: round" if mode == "round" else "ci/circleci: check-linux",
                            linux_desc="round: failed" if mode == "round" else "a Linux suite failed on GitHub Actions (failure)")
        self.pr.env["ROUND"] = "true" if mode == "round" else ""
        self.pr.env["COUNT"] = "0"
        self.logs[500027] = p50.gather(self.pr.jobs[-1], self.pr.env, "check-linux: failure, " + ("round: failed" if mode == "round" else "a Linux suite failed on GitHub Actions (failure)"))
        if mode == "round":
            self.logs[500022] = re.sub(r"check-linux: nothing carried from .*", "check-linux: round — carried 0 of 3", self.logs[500022]).replace("check-linux: on GitHub Actions:", "check-linux: round on GitHub Actions:")
        snap = self.pr.context(mode).red_runs[0].captured_run
        snap["run"], snap["jobs"] = self.pr.run, self.pr.jobs
        rows = [{"name": "check", "bucket": "pass", "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
                {"name": "check-linux: round" if mode == "round" else "ci/circleci: check-linux", "bucket": "fail", "link": self.pr.url}]
        rows += [{"name": j["name"], "bucket": "fail", "link": self.pr.url + "/job/" + str(j["id"])} for j in self.pr.jobs if j["conclusion"] == "failure"]
        clock, epoch = time.gmtime, getattr(self, "failure_at", time.time())
        with patch.object(time, "time", return_value=epoch), patch.object(time, "gmtime", side_effect=lambda s=None: clock(epoch if s is None else s)):
            summary = self.make_resolved_summary(ci_mode=mode, obs_rows=rows, obs_runs={"1005:1": snap}, summary_lines=[
                "12:00 rc=1 0s CI check-linux — FAIL shared; " + self.pr.url, "12:00 rc=0 1s " + b48.LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed"])
        hub.runs_by_id.update({1005: self.pr.run, 1004: self.night})
        # Omitted control rows are explicitly synthetic, as in S51's replay.
        plan = dict(self.njobs[0], id=700001, name="nightly-plan", conclusion="success")
        njobs = [plan, *[j for j in self.njobs if j["name"] in {"nightly-linux (%s)" % mid for mid in pf.MEMBERS}]]
        hub.jobs_by_attempt.update({(1005, 1): self.pr.jobs, (1004, 1): njobs})
        hub.wf_runs = {"check.yml": [hub.runs_by_id[900], self.night], "check-linux.yml": [self.pr.run]}
        real = hub.json
        def get(path, **query):
            hub._left()
            if hub.requests >= ca.MAX_REQUESTS:
                raise ca.Unknown("out of requests")
            if path.startswith("actions/workflows/"):
                rows = [r for r in hub.wf_runs[path.split("/")[2]] if r["event"] == query["event"]]
                return {"total_count": len(rows), "workflow_runs": copy.deepcopy(rows)}
            return real(path, **query)
        hub.json = get
        hub._run = lambda path, *flags: (0, self.logs[int(path.split("/")[2])].encode(), b"")
        hub.until = getattr(self, "api_until", hub.until)
        self.hub = hub
        before = {str(p): p.read_bytes() for p in self.mr.root().rglob("*") if p.is_file()}
        got = self.mr.compare_ci(self.repo, summary.capture_id, self.main_sha, provider=hub, **kwargs)
        self.assertEqual(before, {str(p): p.read_bytes() for p in self.mr.root().rglob("*") if p.is_file()})
        return got

    def test_full_and_round_match_bind_the_frozen_identity(self):
        for mode in ("full", "round"):
            got = self.compare(mode=mode)
            self.assertEqual(got["verdict"], "match", got)
            self.assertEqual({p["id"] for p in got["suites"]}, set(pf.MEMBERS))
            self.assertEqual(got["identity"]["queue"], "local:repo--s48-case")
            self.assertNotIn("shared", json.dumps(got["suites"]))
            self.assertEqual(got["id"], self.mr.build_red.digest({k: v for k, v in got.items() if k != "id"}))

    def test_comparable_differences_and_unknown_dominance(self):
        for change in ({"label": "other"}, {"detail": "2"}, {"extra": ("  FAIL extra",)},
                       {"extra": ("  FAIL shared",)}, {"extra": ("  ok   main-only",)}, {"rc": 2}):
            with self.subTest(change=change):
                original = self.logs[500020]
                self.logs[500020] = _replace_suite_body(original, body(pf.JOBS, **change))
                self.assertEqual(self.compare()["verdict"], "mismatch")
                # The other pair cannot be read: neither order can turn partial evidence into a mismatch.
                def audited(repo, rev, mid):
                    if mid == pf.LANDING:
                        raise cp.Unknown("unreviewed")
                    return self.table.shard_at(repo, rev, mid)
                with patch.object(cp, "shard_at", side_effect=audited):
                    self.assertEqual(self.compare()["verdict"], "unknown")
                self.logs[500020] = original

    def test_every_stripped_assertion_format_keeps_its_diagnostic(self):
        for form in ("expected [ready] got [%s]", "missing [%s]", "unexpected [%s]", "found [%s]",
                     "[%s] not in [output]", "no line matching [%s]"):
            with self.subTest(form=form):
                for jid in (500025, 500020):
                    self.logs[jid] = _replace_suite_body(self.logs[jid], body(pf.JOBS, assertion=form % "alpha"))
                self.assertEqual(self.compare()["verdict"], "match")
                self.logs[500020] = _replace_suite_body(self.logs[500020], body(pf.JOBS, assertion=form % "beta"))
                self.assertEqual(self.compare()["verdict"], "mismatch")

    def test_multiline_assertion_and_unread_boundaries(self):
        for jid, detail in ((500025, "branch-only-detail"), (500020, "main-only-detail")):
            self.logs[jid] = _replace_suite_body(self.logs[jid], body(
                pf.JOBS, assertion="expected [ready] got [common-prefix\n" + detail + "]"))
        self.assertEqual(self.compare()["verdict"], "mismatch")
        self.logs[500020] = _replace_suite_body(self.logs[500020], body(
            pf.JOBS, assertion="expected [ready] got [common-prefix\nbranch-only-detail]"))
        self.assertEqual(self.compare()["verdict"], "match")
        self.logs[500020] = _replace_suite_body(self.logs[500020], body(
            pf.JOBS, assertion="expected [ready] got [unclosed"))
        self.assertEqual(self.compare()["verdict"], "unknown")
        self.logs[500020] = _replace_suite_body(self.logs[500020], body(
            pf.JOBS, label="different case", assertion="expected [ready] got [unclosed"))
        self.assertEqual(self.compare()["verdict"], "unknown")

    def test_case_shaped_multiline_values_keep_their_complete_output(self):
        # Use the real helper: its unescaped values can contain both a closing bracket and apparent cases.
        helper = HERE.parents[1] / "regatta/tests/lib/suite.sh"
        for continuation in ("  ok   embedded: missing [%s", "  ok   detail: expected [%s] got [same",
                             "  ok   embedded\n%s"):
            with self.subTest(continuation=continuation):
                logs = {}
                for jid, value in ((500025, "alpha"), (500020, "beta")):
                    got = "common-prefix]\n" + continuation % value
                    child = subprocess.run(["bash", "--norc", "-c",
                                            '. "$1"; fails=0; check "$2" ready shared; test "$fails" = 1',
                                            "fixture", str(helper), got], capture_output=True, text=True,
                                           timeout=10, stdin=subprocess.DEVNULL)
                    self.assertEqual(child.returncode, 0, child.stderr)
                    rows = body(pf.JOBS)
                    at = rows.index("  FAIL shared: expected [0] got [1]")
                    rows[at:at + 1] = child.stdout.splitlines()
                    logs[jid] = _replace_suite_body(self.logs[jid], rows)
                suites = [pf.cl.read_suite(next(j for j in jobs if j["id"] == jid), logs[jid], run=run)
                          for jobs, jid, run in ((self.pr.jobs, 500025, self.pr.run), (self.njobs, 500020, self.night))]
                self.assertEqual((suites[0].rc, suites[0].fails, suites[0].oks),
                                 (suites[1].rc, suites[1].fails, suites[1].oks))
                for jid in logs:
                    self.logs[jid] = _replace_suite_body(self.logs[jid], list(suites[0].setup.suite_step.body))
                self.assertEqual(self.compare()["verdict"], "match")
                self.logs.update(logs)
                self.assertEqual(self.compare()["verdict"], "mismatch")

    def test_diagnostics_keep_normalization_and_occurrence_keys(self):
        for jid in (500025, 500020):
            rows = body(pf.JOBS, assertion="missing [/tmp/tmp.%s/a]" % jid,
                        extra=("  FAIL shared: missing [second]",))
            rows.insert(rows.index("== node") + 1, "  ok   shared")
            self.logs[jid] = _replace_suite_body(self.logs[jid], rows)
        self.assertEqual(self.compare()["verdict"], "match")
        job = next(j for j in self.njobs if j["id"] == 500020)
        suite = pf.cl.read_suite(job, self.logs[500020], run=self.night)
        self.assertEqual([d[1] for d in self.mr._ci_details(suite, self.SLUG)["cases"]], ["shared #2", "shared #3"])
        rows = body(pf.JOBS, assertion="missing [second]", extra=("  FAIL shared: missing [/tmp/tmp.500020/a]",))
        rows.insert(rows.index("== node") + 1, "  ok   shared")
        self.logs[500020] = _replace_suite_body(self.logs[500020], rows)
        self.assertEqual(self.compare()["verdict"], "mismatch")

    def test_successful_sibling_fixture_diagnostics_do_not_compare(self):
        for suffix in ("]", ""):
            for jid, detail in ((500025, "alpha"), (500020, "beta")):
                self.logs[jid] = _replace_suite_body(self.logs[jid], body(
                    pf.JOBS, passing_extra=("  FAIL fixture: expected [ready] got [" + detail + suffix,)))
            self.assertEqual(self.compare()["verdict"], "match")

    def verdicts(self, *pairs):
        """compare_ci's verdict for each (PR rows, main rows) put in place of the jobs suite's failure."""
        out = []
        for pr_rows, main_rows in pairs:
            for jid, rows in ((500025, pr_rows), (500020, main_rows)):
                self.logs[jid] = _replace_suite_body(self.logs[jid], unittest_body(rows))
            out.append(self.compare()["verdict"])
        return out

    def test_a_plain_failure_keeps_the_rows_that_say_why(self):
        for head in ("  FAIL a second up changed files:", "  FAIL the cases crashed", "not ok 1 - a second up"):
            with self.subTest(head=head):
                one, two = [head, "1c1", "< walk 1", "---", "> walk 2"], [head, "1a2", "> features gone"]
                self.assertEqual(self.verdicts((one, one), (one, two)), ["match", "mismatch"])
        shared = "  FAIL shared: expected [0] got [1]"
        one, two = ["  FAIL dump", "    | alpha", shared], ["  FAIL dump", "    | beta", shared]
        self.assertEqual(self.verdicts((one, one), (one, two)), ["match", "mismatch"])

        def sliced(why):
            return ["[2] " + row for row in ["  FAIL files:", why, *unittest_output(["same"])]] + [
                "FAIL test_vendor: slice(s) 2 of 3 failed (lines [k] above)"]
        self.assertEqual(self.verdicts((sliced("> alpha"), sliced("> alpha")), (sliced("> alpha"), sliced("> beta"))),
                         ["match", "mismatch"])

    def test_the_rows_around_a_failure_compare_too(self):
        shared, block = "  FAIL shared: expected [0] got [5]", unittest_output(["alpha"])
        for name, rows in (("above", ["%s", shared]), ("below an error line", ["error: fetch broke", "%s", shared]),
                           ("below a unittest block", [*block, "%s"]), ("above a unittest block", ["%s", *block])):
            with self.subTest(where=name):
                one, two = ([row % why if row == "%s" else row for row in rows] for why in ("jq: not found", "curl: no host"))
                self.assertEqual(self.verdicts((one, one), (one, two)), ["match", "mismatch"])
        # A passing case the PR alone holds above the failure is no difference.
        self.assertEqual(self.verdicts((["  ok   new case", shared], [shared])), ["match"])

    def test_unittest_totals_show_a_test_that_did_not_run(self):
        def rows(ran, total):
            return ["." * ran, "-" * 70, "Ran %d tests in 0.1s" % ran, "", total]
        shared = ["  FAIL shared: expected [0] got [1]"]
        for passing in (False, True):
            for other, want in ((rows(45, "OK"), "match"), (rows(42, "OK"), "mismatch"), (rows(45, "OK (skipped=3)"), "unknown")):
                with self.subTest(passing=passing, other=other[2:]):
                    for jid, out in ((500025, other), (500020, rows(45, "OK"))):
                        self.logs[jid] = _replace_suite_body(self.logs[jid], body(
                            pf.JOBS, passing_extra=out) if passing else unittest_body(out + shared))
                    self.assertEqual(self.compare()["verdict"], want)

    def test_values_that_differ_in_whitespace_alone_differ(self):
        def rows(value):
            return ("  FAIL shared: expected [x] got [%s]" % value).splitlines()
        self.assertEqual(self.verdicts((rows("a b"), rows("a b")), (rows("a b"), rows("a  b")), (rows("a b"), rows("a\nb"))),
                         ["match", "mismatch", "mismatch"])

    def test_later_unittest_programs_compare_apart_from_their_times(self):
        passed = unittest_output(["ready"], rc=0)
        alpha, beta = unittest_output(["alpha"]), unittest_output(["beta"])
        crash = traceback_output(["refused"])
        self.assertEqual(self.verdicts(
            (timed(alpha + passed, "0.101"), timed(alpha + passed, "0.114")),
            (timed(alpha + passed, "0.101"), timed(beta + passed, "0.114")),
            (timed(crash + passed, "0.101"), timed(crash + passed, "0.114")),
            (alpha + ["  between one"] + passed, alpha + ["  between two"] + passed)),
            ["match", "mismatch", "match", "mismatch"])

    def test_a_unittest_docstring_keeps_the_block_readable(self):
        alpha, beta = (unittest_output([value], doc="Checks the value.") for value in ("alpha", "beta"))
        self.assertIn("Checks the value.", alpha)
        self.assertEqual(self.verdicts((alpha, alpha), (alpha, beta)), ["match", "mismatch"])

    def test_bare_multiline_tracebacks_keep_their_complete_diagnostics(self):
        for message in ("common-prefix\n%s", "common-prefix\n  ok   detail: expected [%s] got [same]"):
            with self.subTest(message=message):
                logs, suites = {}, []
                for jobs, jid, run, value in ((self.pr.jobs, 500025, self.pr.run, "alpha"),
                                             (self.njobs, 500020, self.night, "beta")):
                    logs[jid] = _replace_suite_body(self.logs[jid], unittest_body(traceback_output([message % value])))
                    suites.append(pf.cl.read_suite(next(j for j in jobs if j["id"] == jid), logs[jid], run=run))
                self.assertEqual((suites[0].rc, suites[0].fails, suites[0].oks),
                                 (suites[1].rc, suites[1].fails, suites[1].oks))
                for jid in logs:
                    self.logs[jid] = _replace_suite_body(self.logs[jid], list(suites[0].setup.suite_step.body))
                self.assertEqual(self.compare()["verdict"], "match")
                self.logs.update(logs)
                self.assertEqual(self.compare()["verdict"], "mismatch")

    def test_bare_tracebacks_keep_normalization_occurrences_and_unknown_dominance(self):
        for jid in (500025, 500020):
            output = traceback_output(["common-prefix\n/tmp/tmp.%s/sub/result" % jid, "common-prefix\nsecond"])
            self.logs[jid] = _replace_suite_body(self.logs[jid], unittest_body(output))
        got = self.compare()
        self.assertEqual(got["verdict"], "match")
        self.assertNotIn("common-prefix", json.dumps(got))
        suite = pf.cl.read_suite(next(j for j in self.njobs if j["id"] == 500020), self.logs[500020], run=self.night)
        self.assertEqual(sorted(key for member, key in suite.fails),
                         ["Traceback: ValueError: common-prefix", "Traceback: ValueError: common-prefix #2"])
        self.logs[500020] = _replace_suite_body(self.logs[500020], unittest_body(traceback_output(
            ["common-prefix\nsecond", "common-prefix\n/tmp/tmp.500020/sub/result"])))
        self.assertEqual(self.compare()["verdict"], "mismatch")
        self.logs[500020] = _replace_suite_body(self.logs[500020], unittest_body(traceback_output([""])))
        self.assertEqual(self.compare()["verdict"], "unknown")
        lid = pf.LOGS[pf.LANDING][1]
        self.logs[lid] = _replace_suite_body(self.logs[lid], body(pf.LANDING, label="other failure"))
        self.assertEqual(self.compare()["verdict"], "unknown")
        self.logs[lid] = _replace_suite_body(self.logs[lid], body(pf.LANDING))
        for jid, value in ((500025, "alpha"), (500020, "beta")):
            self.logs[jid] = _replace_suite_body(self.logs[jid], body(
                pf.JOBS, passing_extra=traceback_output(["common-prefix\n" + value, ""])))
        self.assertEqual(self.compare()["verdict"], "match")

    def test_unittest_failures_under_one_name_keep_their_diagnostics(self):
        for error in (False, True):
            with self.subTest(error=error):
                suites = []
                for jobs, jid, run, value in ((self.pr.jobs, 500025, self.pr.run, "alpha"),
                                               (self.njobs, 500020, self.night, "beta")):
                    self.logs[jid] = _replace_suite_body(self.logs[jid], unittest_body(unittest_output([value], error=error)))
                    suites.append(pf.cl.read_suite(next(j for j in jobs if j["id"] == jid), self.logs[jid], run=run))
                self.assertEqual((suites[0].rc, suites[0].fails, suites[0].oks),
                                 (suites[1].rc, suites[1].fails, suites[1].oks))
                self.assertEqual(self.compare()["verdict"], "mismatch")

    def test_unittest_message_separators_cannot_discard_continuations(self):
        for lengths in ((70, 71), (10, 20)):
            for sliced in (False, True):
                with self.subTest(lengths=lengths, sliced=sliced):
                    logs, suites = {}, []
                    for jobs, jid, run, length in ((self.pr.jobs, 500025, self.pr.run, lengths[0]),
                                                  (self.njobs, 500020, self.night, lengths[1])):
                        message = ("common-prefix\n" + "=" * length + "\nERROR: embedded (fixture.Case)\n"
                                   + "-" * 70 + '\nTraceback (most recent call last):\n'
                                   + '  File "fixture.py", line 1\nValueError: same')
                        output = unittest_output([message], fail=True)
                        if sliced:
                            output = ["[2] " + line for line in output] + [
                                "FAIL test_vendor: slice(s) 2 of 3 failed (lines [k] above)"]
                        logs[jid] = _replace_suite_body(self.logs[jid], unittest_body(output))
                        suites.append(pf.cl.read_suite(next(j for j in jobs if j["id"] == jid), logs[jid], run=run))
                    self.assertEqual((suites[0].rc, suites[0].fails, suites[0].oks),
                                     (suites[1].rc, suites[1].fails, suites[1].oks))
                    for jid in logs:
                        self.logs[jid] = _replace_suite_body(self.logs[jid], list(suites[0].setup.suite_step.body))
                    self.assertEqual(self.compare()["verdict"], "match")
                    self.logs.update(logs)
                    self.assertEqual(self.compare()["verdict"], "mismatch")

    def test_unittest_message_summaries_cannot_discard_continuations(self):
        for separator in ("", "=" * 70 + "\n"):
            for sliced in (False, True):
                with self.subTest(separator=bool(separator), sliced=sliced):
                    logs, suites = {}, []
                    for jobs, jid, run, value in ((self.pr.jobs, 500025, self.pr.run, "alpha"),
                                                 (self.njobs, 500020, self.night, "beta")):
                        message = ("common-prefix\n" + "-" * 70 + "\nRan 1 test in 0.001s\n\n" + value
                                   + "\n" + separator + "ERROR: embedded (fixture.Case)\n" + "-" * 70
                                   + '\nTraceback (most recent call last):\n  File "fixture.py", line 1\nValueError: same')
                        output = unittest_output([message], fail=True)
                        if sliced:
                            output = ["[2] " + line for line in output] + [
                                "FAIL test_vendor: slice(s) 2 of 3 failed (lines [k] above)"]
                        logs[jid] = _replace_suite_body(self.logs[jid], unittest_body(output))
                        suites.append(pf.cl.read_suite(next(j for j in jobs if j["id"] == jid), logs[jid], run=run))
                    self.assertEqual((suites[0].rc, suites[0].fails, suites[0].oks),
                                     (suites[1].rc, suites[1].fails, suites[1].oks))
                    # Complete saved logs and matching cases cannot resolve the message's apparent boundaries.
                    for jid in logs:
                        self.logs[jid] = _replace_suite_body(self.logs[jid], list(suites[0].setup.suite_step.body))
                    self.assertEqual(self.compare()["verdict"], "unknown")
                    self.logs.update(logs)
                    self.assertEqual(self.compare()["verdict"], "unknown")

    def test_unittest_normalization_occurrences_and_successful_members(self):
        for jid in (500025, 500020):
            # A chained traceback is already inside the retained unittest block; it must not start a raw tail
            # that would compare the final elapsed-time summary too.
            message = ("/tmp/tmp.%s/sub/result\n\nTraceback (most recent call last):\n" % jid
                       + '  File "fixture.py", line 1\nValueError: chained')
            output = unittest_output([message], error=True)
            output = [re.sub(r"^(Ran \d+ tests? in ).*", r"\g<1>%ss" % jid, line) for line in output]
            self.logs[jid] = _replace_suite_body(self.logs[jid], unittest_body(output))
        self.assertEqual(self.compare()["verdict"], "match")
        for jid in (500025, 500020):
            self.logs[jid] = _replace_suite_body(self.logs[jid], unittest_body(unittest_output(["alpha", "beta"])))
        got = self.compare()
        self.assertEqual(got["verdict"], "match")
        self.assertNotIn("alpha", json.dumps(got))
        suite = pf.cl.read_suite(next(j for j in self.njobs if j["id"] == 500020), self.logs[500020], run=self.night)
        # Python before 3.11 prints the class alone: take the name this interpreter gives.
        name = next(line[len("FAIL: "):] for line in unittest_output(["alpha"]) if line.startswith("FAIL: "))
        self.assertEqual([d[1] for d in self.mr._ci_details(suite, self.SLUG)["unittest"]], [name, name + " #2"])
        self.logs[500020] = _replace_suite_body(self.logs[500020], unittest_body(unittest_output(["beta", "alpha"])))
        self.assertEqual(self.compare()["verdict"], "mismatch")
        for jid, value in ((500025, "alpha"), (500020, "beta")):
            self.logs[jid] = _replace_suite_body(self.logs[jid], body(pf.JOBS, passing_extra=unittest_output([value])))
        self.assertEqual(self.compare()["verdict"], "match")
        suite = pf.cl.read_suite(next(j for j in self.njobs if j["id"] == 500020), self.logs[500020], run=self.night)
        self.assertTrue(all(not member.unittest_diagnostics for member in suite.members if member.rc == 0))

    def test_unavailable_unittest_diagnostics_are_unknown_before_a_mismatch(self):
        complete = unittest_output(["alpha"])
        for bad in ([line for line in complete if not line.startswith("Traceback")],
                    [line for line in complete if not line.startswith("Ran ")],
                    ["AssertionError" if line.startswith("AssertionError:") else line for line in complete]):
            with self.subTest(output=bad):
                self.logs[500025] = _replace_suite_body(self.logs[500025], unittest_body(complete))
                self.logs[500020] = _replace_suite_body(self.logs[500020], unittest_body(bad))
                self.assertEqual(self.compare()["verdict"], "unknown")
                lid = pf.LOGS[pf.LANDING][1]
                self.logs[lid] = _replace_suite_body(self.logs[lid], body(pf.LANDING, label="other failure"))
                self.logs[500020] = _replace_suite_body(self.logs[500020], unittest_body(complete))
                self.assertEqual(self.compare()["verdict"], "mismatch")
                self.logs[500020] = _replace_suite_body(self.logs[500020], unittest_body(bad))
                self.assertEqual(self.compare()["verdict"], "unknown")

    def test_green_context_and_incomplete_inputs_remain_unknown(self):
        original = self.logs[500020]
        for text in (original.replace(self.main_sha, "f" * 40), original.replace("arm64", "x64"),
                     original.replace("2.1.302", "2.1.303"), original.replace("=== rc=1", "=== rc=137"),
                     original.replace("=== rc=1 1s", "cut off")):
            self.logs[500020] = text
            self.assertEqual(self.compare()["verdict"], "unknown")
        self.logs[500020] = _replace_suite_body(original, body(pf.JOBS, rc=0))
        job = next(j for j in self.njobs if j["id"] == 500020)
        job.update(_set_conclusion(job, "success"))
        self.assertEqual(self.compare()["verdict"], "mismatch")
        self.logs[500020] = self.logs[500020].replace("arm64", "x64")
        self.assertEqual(self.compare()["verdict"], "unknown")

    def test_optional_skips_and_local_and_protection_refusals(self):
        saved = dict(self.logs)
        for skip in ("  --   skip: no tofu here", "  --   skip tofu/x: its provider is not cached here", "  skip no apparmor_parser: this host has one",
                     "  --   skipped: a peer's library is not installed here", "  --   render: no PyYAML here, parse skipped"):
            original = self.logs[500020]
            self.logs[500020] = _replace_suite_body(original, body(pf.JOBS, extra=(skip,)))
            self.assertEqual(self.compare()["verdict"], "unknown")
            self.logs[500020] = original
        # The same rows inside a parallel slice, and unittest's own spelling.
        end = unittest_output(["same"])
        for skip in ("  --   skip: no tofu here", "test_x (t.C) ... skipped 'no tofu'"):
            plain, more = (["[2] " + row for row in rows] + ["FAIL test_vendor: slice(s) 2 of 3 failed (lines [k] above)"]
                           for rows in (end, [skip, *end]))
            self.assertEqual(self.verdicts((plain, plain), (more, plain)), ["match", "unknown"])
        self.logs.update(saved)
        self.assertEqual(self.compare(required=[])["verdict"], "unknown")
        with patch.object(self.ci_build, "read_summary", side_effect=self.ci_build.LocalFailure("branch")):
            self.assertEqual(self.mr.compare_ci(self.repo, "a" * 64, self.main_sha)["verdict"], "unknown")
        self.assertEqual(self.compare(log_max_bytes=1)["verdict"], "unknown")

    def test_peer_import_and_one_deadline_include_the_summary(self):
        code = ("import importlib.util,json,sys; s=importlib.util.spec_from_file_location('peer',sys.argv[1]); "
                "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
                "print(json.dumps(m.compare_ci('.', 'bad', 'bad', provider='unsupported')))")
        child = subprocess.run([sys.executable, "-B", "-c", code, str(HERE.parent / "bin/main_red.py")],
                               cwd=self.case, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(json.loads(child.stdout)["verdict"], "unknown")
        self.api_until = time.monotonic() + 120
        with patch.object(self.ci_build, "read_summary", wraps=self.ci_build.read_summary) as reader:
            self.assertEqual(self.compare()["verdict"], "match")
            self.assertLessEqual(reader.call_args.kwargs["until"], self.api_until)

    def test_a_nightly_after_failure_on_a_strict_descendant(self):
        self.failure_at = time.time() - 7200
        newer = self.git("commit-tree", self.main_sha + "^{tree}", "-p", self.main_sha, "-m", "fixture later main")
        self.git("update-ref", "refs/remotes/origin/main", newer)
        delta = int(time.time()) - 3600 - ca.at(self.night["created_at"])
        def move(text):
            text = text.replace(self.main_sha, newer).replace(self.main_sha[:9], newer[:9])
            return re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", lambda m: ca._stamp(ca.at(m[0] + "Z") + delta)[:-1], text)
        self.night, self.njobs = json.loads(move(json.dumps(self.night))), json.loads(move(json.dumps(self.njobs)))
        for jid in (500020, 500021):
            self.logs[jid] = move(self.logs[jid])
        got = self.compare()
        self.assertEqual(got["verdict"], "match", got)
        self.assertEqual(got["main_sha"], newer)


if __name__ == "__main__":
    unittest.main()
