"""Observation fidelity, paging and CLI; timestamps never establish head visits."""
import contextlib
import importlib.machinery
import importlib.util
import io
import itertools
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

loader = importlib.machinery.SourceFileLoader("landing_report", str(Path(__file__).parents[1] / "bin/landing-report"))
spec = importlib.util.spec_from_loader(loader.name, loader)
report = importlib.util.module_from_spec(spec)
loader.exec_module(report)
START, END = "2026-01-02T00:00:00Z", "2026-01-03T00:00:00Z"
PR = {"number": 7, "createdAt": "2026-01-01T00:00:00Z", "mergedAt": START,
      "mergeCommit": {"oid": "landed"}, "headRefOid": "observed-now"}
RUN = {"id": 9, "run_attempt": 1, "head_sha": "old", "created_at": START,
       "run_started_at": None, "updated_at": END, "conclusion": "success", "event": "push",
       "pull_requests": [{"number": 7, "url": "https://api.github.com/repos/sample/repo/pulls/7"}]}


class Observations(unittest.TestCase):
    def api(self, runs=(), pulls=(PR,)):
        api = report.GitHub("sample/repo")
        api._base = "main"
        api.pulls = lambda until: iter(pulls)
        api.pages = lambda *a, **k: iter(runs)
        return api

    def test_permutations_delays_repeated_heads_and_unlinked(self):
        rows = [RUN, dict(RUN, id=8, head_sha="new"), dict(RUN, id=6, created_at=END),
                dict(RUN, id=5, pull_requests=[]), dict(RUN, id=4, pull_requests=[{"number": 7, "url": "https://api.github.com/repos/other/repo/pulls/7"}])]
        for order in itertools.permutations(rows):
            out = report.observe(self.api(order), START, END)
            p = out["pulls"][0]
            self.assertEqual(p["headRefOid"], "observed-now")
            self.assertEqual(p["mergeCommit"], {"oid": "landed"})
            self.assertCountEqual(p["runs"], [{k: r.get(k) for k in report.FIELDS} for r in rows[:3]])
            self.assertEqual(out["unknown_counts"]["tied_created_at"], 2)
            self.assertNotIn("completed_at", p["runs"][0])
            self.assertEqual(out["unknown_counts"]["missing_linkage"], 2)
            self.assertTrue(all(out[g]["value"] == "unknown" for g in ("G1", "G2", "G3", "G4")))

    def test_empty_missing_times_and_attempts(self):
        self.assertEqual(report.observe(self.api(), START, END)["unknown_counts"]["no_linked_runs"], 1)
        # The list row carries attempt 1's created_at; each attempt's own endpoint is read instead.
        api = self.api([dict(RUN, run_attempt=3, created_at=START)])
        attempts = [dict(RUN, run_attempt=1, created_at=None), dict(RUN, run_attempt=2, created_at=END),
                    dict(RUN, run_attempt=3, created_at="2026-01-04T00:00:00Z")]
        with patch.object(api, "api", side_effect=attempts) as call:
            out = report.observe(api, START, END)
        self.assertEqual([c.args[0] for c in call.call_args_list],
                         [f"repos/sample/repo/actions/runs/9/attempts/{n}" for n in (1, 2, 3)])
        self.assertEqual([(r["run_attempt"], r["created_at"]) for r in out["pulls"][0]["runs"]], [(1, None), (2, END)])
        self.assertEqual(out["unknown_counts"]["missing_created_at"], 1)
        self.assertEqual(out["unknown_counts"]["after_until"], 1)
        self.assertEqual(out["unknown_counts"]["tied_created_at"], 0)
        self.assertEqual(set(report.observe(self.api(pulls=[]), START, END)["unknown_counts"]), set(report.REASONS))
        self.assertEqual(report.observe(self.api(pulls=[]), START, END)["landings"], 0)
        self.assertEqual(report.observe(self.api(), END, END)["landings"], 0)

    def test_creation_paging_window_and_missing_merge(self):
        api = report.GitHub("sample/repo")
        calls = []
        def gql(endpoint, **fields):
            if "defaultBranchRef" in fields["query"]:
                return {"data": {"repository": {"defaultBranchRef": {"name": "trunk"}}}}
            calls.append(fields["query"])
            nodes = [dict(PR, mergedAt=None)] if len(calls) == 1 else [PR, dict(PR, number=8, mergedAt=END, mergeCommit=None),
                    dict(PR, number=9, createdAt="2026-01-04T00:00:00Z")]
            return {"data": {"repository": {"pullRequests": {"nodes": nodes,
                    "pageInfo": {"hasNextPage": len(calls) == 1, "endCursor": "next"}}}}}
        with patch.object(api, "api", side_effect=gql), patch.object(api, "pages", return_value=iter([])):
            out = report.observe(api, START, END)
        self.assertEqual((out["landings"], out["base"]), (2, "trunk"))
        self.assertIn('baseRefName:"trunk"', calls[0])
        self.assertIn('after:"next"', calls[1])
        self.assertIn("field:CREATED_AT", calls[0])
        self.assertNotIn("states:", calls[0])

    def test_rest_paging_cap_and_stalls(self):
        api = report.GitHub("sample/repo")
        api._base = "main"
        first = [dict(RUN, id=i, created_at=f"2026-01-02T00:{i // 60:02d}:{i % 60:02d}Z") for i in range(100)]
        for last in (dict(RUN, id=100, created_at=END), first[-1]):
            with patch.object(api, "pulls", return_value=iter([PR])), patch.object(api, "api", side_effect=[
                    {"total_count": 101, "workflow_runs": first}, {"total_count": 101, "workflow_runs": [last]}]):
                if last["id"] == 100:
                    out = report.observe(api, START, END)
                    self.assertEqual((len(out["pulls"][0]["runs"]), out["unknown_counts"]["tied_created_at"]), (101, 0))
                else:
                    with self.assertRaisesRegex(RuntimeError, "pagination"):
                        report.observe(api, START, END)
        for count, rows in ((1000, []), (100, first)):
            with patch.object(api, "api", return_value={"total_count": count, "workflow_runs": rows}):
                with self.assertRaises(RuntimeError):
                    list(api.pages("actions/runs", "workflow_runs"))
        page = {"nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": "stuck"}}
        with patch.object(api, "api", return_value={"data": {"repository": {"pullRequests": page}}}):
            with self.assertRaises(RuntimeError):
                list(api.pulls(END))

    def test_cli_json_text_errors_and_input(self):
        argv = ["landing-report", "sample/repo", "--since", START, "--until", END]
        def answer(args):
            if args[2] == "graphql" and "defaultBranchRef" in args[4]:
                return json.dumps({"data": {"repository": {"defaultBranchRef": {"name": "main"}}}}).encode()
            if args[2] == "graphql":
                page = {"nodes": [PR], "pageInfo": {"hasNextPage": False}}
                return json.dumps({"data": {"repository": {"pullRequests": page}}}).encode()
            query = parse_qs(urlsplit(args[2]).query)
            self.assertEqual(query["created"], [PR["createdAt"] + ".." + END])
            self.assertEqual(query["exclude_pull_requests"], ["false"])
            self.assertNotIn("branch", query)
            self.assertNotIn("event", query)
            return json.dumps({"total_count": 1, "workflow_runs": [RUN]}).encode()
        for flag in (["--json"], []):
            with patch.object(sys, "argv", argv + flag), patch.object(report, "run", side_effect=answer), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(report.main(), 0)
            self.assertIn("unknown", out.getvalue())
            self.assertIn('"base": "main"' if flag else "landings into main", out.getvalue())
            if flag:
                self.assertEqual(json.loads(out.getvalue())["pulls"][0]["runs"][0]["head_sha"], "old")
        for failure in (b'{"errors":[{"message":"denied"}]}', b'not json'):
            with patch.object(report, "run", return_value=failure), patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(report.main(), 2)
                self.assertIn("unread", err.getvalue())
        # A repository that states no default branch (an empty repo) is unread, never a quiet window.
        api = report.GitHub("sample/repo")
        with patch.object(api, "api", return_value={"data": {"repository": {"defaultBranchRef": None}}}):
            with self.assertRaisesRegex(RuntimeError, "default branch"):
                report.observe(api, START, END)
        with patch.object(report.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, b"", b"denied")):
            with self.assertRaises(RuntimeError):
                report.run(["gh"])
        for bad in ("2026-01-01", "0001-01-01T00:00:00+01:00"):
            with self.assertRaises(ValueError):
                report.timestamp(bad)


if __name__ == "__main__":
    unittest.main()
