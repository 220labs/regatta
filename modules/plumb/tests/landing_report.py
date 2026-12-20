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
      "mergeCommit": {"oid": "landed"}, "headRefOid": "observed-now", "headRefName": "topic/a",
      "closedAt": START, "isCrossRepository": False, "commits": {"totalCount": 1}}
RUN = {"id": 9, "run_attempt": 1, "head_sha": "old", "created_at": START,
       "run_started_at": None, "updated_at": END, "conclusion": "success", "event": "pull_request", "head_branch": "topic/a",
       "pull_requests": []}


class Observations(unittest.TestCase):
    def setUp(self):
        self.run_command = report.run
        guard = patch.object(report, "run", side_effect=AssertionError("unexpected external command"))
        guard.start()
        self.addCleanup(guard.stop)

    def api(self, runs=(), pulls=(PR,)):
        api = report.GitHub("sample/repo")
        api._base = "main"
        api.pulls = lambda until: iter(pulls)
        api.pages = lambda endpoint, key, **k: iter([{"sha": "old"}, {"sha": "new"}] if key is None else
                                                  [r for r in runs if r.get("head_sha") == k["head_sha"]])
        api.activity = lambda ref: iter([])
        return api

    def test_permutations_delays_repeated_heads_and_unlinked(self):
        rows = [RUN, dict(RUN, id=8, head_sha="new"), dict(RUN, id=6, created_at=END),
                dict(RUN, id=5, event="push"), dict(RUN, id=4, head_branch="other")]
        for order in itertools.permutations(rows):
            out = report.observe(self.api(order), START, END)
            p = out["pulls"][0]
            self.assertEqual(p["headRefOid"], "observed-now")
            self.assertEqual(p["mergeCommit"], {"oid": "landed"})
            self.assertCountEqual(p["runs"], [{k: r.get(k) for k in report.FIELDS} for r in rows[:3]])
            self.assertEqual(out["unknown_counts"]["tied_created_at"], 2)
            self.assertNotIn("completed_at", p["runs"][0])
            self.assertEqual((out["unknown_counts"]["other_event"], out["unknown_counts"]["other_head_ref"]), (1, 1))
            self.assertEqual((out["heads_read"], out["head_runs"]), (2, 5))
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
        self.assertEqual([(r["run_attempt"], r["created_at"]) for r in out["pulls"][0]["runs"]], [(2, END)])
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
        with patch.object(api, "api", side_effect=gql), patch.object(api, "pages", return_value=iter([])), \
                patch.object(api, "activity", return_value=iter([])):
            out = report.observe(api, START, END)
        self.assertEqual((out["landings"], out["base"]), (2, "trunk"))
        self.assertIn('baseRefName:"trunk"', calls[0])
        self.assertIn('after:"next"', calls[1])
        self.assertIn("field:CREATED_AT", calls[0])
        self.assertNotIn("states:", calls[0])
        for field in ("headRefName", "closedAt", "isCrossRepository", "commits{totalCount}"):
            self.assertIn(field, calls[0])
        self.assertIsNone(list(self.api(pulls=[dict(PR, mergedAt=None)]).pulls(END))[0]["mergedAt"])

    def test_rest_paging_cap_and_stalls(self):
        api = report.GitHub("sample/repo")
        api._base = "main"
        first = [dict(RUN, id=i, created_at=f"2026-01-02T00:{i // 60:02d}:{i % 60:02d}Z") for i in range(100)]
        for last in (dict(RUN, id=100, created_at=END), first[-1]):
            with patch.object(api, "api", side_effect=[
                    {"total_count": 101, "workflow_runs": first}, {"total_count": 101, "workflow_runs": [last]}]):
                if last["id"] == 100:
                    self.assertEqual(len(list(api.pages("actions/runs", "workflow_runs", head_sha="old"))), 101)
                else:
                    with self.assertRaisesRegex(RuntimeError, "pagination"):
                        list(api.pages("actions/runs", "workflow_runs", head_sha="old"))
        for count, rows in ((1000, []), (100, first)):
            with patch.object(api, "api", return_value={"total_count": count, "workflow_runs": rows}):
                with self.assertRaises(RuntimeError):
                    list(api.pages("actions/runs", "workflow_runs"))
        commits = [{"sha": str(i)} for i in range(250)]
        with patch.object(api, "api", side_effect=[commits[:100], commits[100:200], commits[200:]]):
            self.assertEqual(len(list(api.pages("pulls/7/commits", None))), 250)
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
            if "/commits?" in args[2]:
                return b'[{"sha":"old"}]'
            if "/activity?" in args[2]:
                self.assertIn("--include", args)
                self.assertEqual(query["ref"], ["refs/heads/topic/a"])
                return b'HTTP/2.0 200 OK\r\n\r\n[]'
            self.assertEqual(query["head_sha"], ["old"])
            self.assertEqual(set(query), {"head_sha", "per_page", "page"})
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
                self.run_command(["gh"])
        for bad in ("2026-01-01", "0001-01-01T00:00:00+01:00"):
            with self.assertRaises(ValueError):
                report.timestamp(bad)

    def test_activity_heads_and_provenance(self):
        rows = [{"id": n, "activity_type": kind, "before": before, "after": after, "timestamp": when}
                for n, kind, before, after, when in [(1, "branch_creation", "0" * 40, "early", "2025-12-30T00:00:00Z"),
                    (2, "push", "early", "ordinary", PR["createdAt"]),
                    (3, "force_push", "ordinary", "gone", START), (4, "push", "gone", "old", START),
                    (5, "push", "old", "future", END)]]
        runs = [dict(RUN, id=n, head_sha=sha) for n, sha in enumerate(("early", "ordinary", "gone", "old", "future"))]
        for activity in (rows, list(reversed(rows))):
            api = self.api(runs)
            api.activity = lambda ref: iter(activity)
            out = report.observe(api, START, END)
            p = out["pulls"][0]
            self.assertCountEqual([r["head_sha"] for r in p["runs"]], ["early", "ordinary", "gone", "old"])
            self.assertEqual(len(p["heads"]["gone"]), 2)
            self.assertCountEqual(p["heads"]["ordinary"], [
                {"activity_type": "push", "side": "after", "timestamp": PR["createdAt"]},
                {"activity_type": "force_push", "side": "before", "timestamp": START}])
            self.assertEqual(p["heads"]["new"], [{"activity_type": "commits", "timestamp": None}])
            self.assertEqual(out["unknown_counts"]["partial_push_activity"], 0)
        for row in (rows[1], dict(rows[0], timestamp=START)):
            api.activity = lambda ref: iter([row])
            self.assertEqual(report.observe(api, START, END)["unknown_counts"]["partial_push_activity"], 1)

    def test_reused_refs_forks_and_commit_ceiling(self):
        later = dict(PR, number=8, createdAt=START, mergedAt=END, closedAt=END)
        future = dict(RUN, created_at="2026-01-04T00:00:00Z")
        self.assertEqual(report.observe(self.api([future], [PR, later]), START, END)["unknown_counts"]["after_until"], 1)
        for merged, closed in ((END, END), (None, None), (None, END)):
            out = report.observe(self.api([RUN], [PR, dict(later, mergedAt=merged, closedAt=closed)]), START, END)
            self.assertEqual(out["pulls"][0]["runs"], [])
            self.assertEqual(out["unknown_counts"]["shared_head_ref"], 1)
            self.assertEqual(out["heads_read"], 2)
            if merged:
                self.assertEqual(out["pulls"][1]["runs"][0]["id"], RUN["id"])
        api = self.api([dict(RUN, head_branch="main")], [dict(PR, isCrossRepository=True, headRefName="main")])
        api.activity = lambda ref: self.fail("fork activity must not read the base ref")
        self.assertEqual(report.observe(api, START, END)["unknown_counts"]["cross_repository"], 1)
        for count in (250, 251):
            out = report.observe(self.api([dict(RUN, created_at="2025-12-31T00:00:00Z")],
                                        [dict(PR, commits={"totalCount": count})]), START, END)
            self.assertEqual(out["unknown_counts"]["commits_capped"], int(count > 250))
            self.assertEqual(out["unknown_counts"]["missing_push_activity"], 1)
            self.assertEqual(out["unknown_counts"]["before_open"], 1)

    def test_fork_runs_survive_base_ref_reuse(self):
        fork = dict(PR, isCrossRepository=True, mergedAt=END, closedAt=END)
        for closed in (None, END):
            with self.subTest(base_closed=closed):
                def answer(endpoint, **fields):
                    if endpoint == "graphql":
                        query = fields["query"]
                        if "defaultBranchRef" in query:
                            return {"data": {"repository": {"defaultBranchRef": {"name": "main"}}}}
                        first = "after:null" in query
                        nodes = [fork] if first else [dict(PR, number=8, createdAt=START, mergedAt=None, closedAt=closed)]
                        return {"data": {"repository": {"pullRequests": {"nodes": nodes,
                                "pageInfo": {"hasNextPage": first, "endCursor": "later"}}}}}
                    path = urlsplit(endpoint).path
                    if path == "repos/sample/repo/pulls/7/commits":
                        return [{"sha": RUN["head_sha"]}]
                    self.assertEqual(path, "repos/sample/repo/actions/runs")
                    self.assertEqual(parse_qs(urlsplit(endpoint).query)["head_sha"], [RUN["head_sha"]])
                    return {"total_count": 1, "workflow_runs": [RUN]}
                api = report.GitHub("sample/repo")
                with patch.object(api, "api", side_effect=answer):
                    out = report.observe(api, START, END)
                self.assertEqual([r["id"] for r in out["pulls"][0]["runs"]], [RUN["id"]])
                self.assertEqual(out["unknown_counts"]["shared_head_ref"], 0)
                self.assertEqual(out["unknown_counts"]["cross_repository"], 1)

    def test_activity_cursor_and_identity_guards(self):
        row = {"id": 1}
        def response(rows, cursor=None):
            link = f'Link: <https://api.github.com/repos/sample/repo/activity?after={cursor}>; rel="next"\r\n' if cursor else ""
            return ("HTTP/2.0 200 OK\r\n" + link + "\r\n" + json.dumps(rows)).encode()
        api = report.GitHub("sample/repo")
        with patch.object(report, "run", side_effect=[response([row], "next"), response([{"id": 2}])]) as call:
            self.assertEqual(list(api.activity("topic/a")), [row, {"id": 2}])
            self.assertEqual(parse_qs(urlsplit(call.call_args_list[1].args[0][2]).query)["after"], ["next"])
            self.assertTrue(all("page=" not in c.args[0][2].replace("per_page=", "size=") for c in call.call_args_list))
        for responses in ([response([row], "stuck"), response([{"id": 2}], "stuck")],
                          [response([row], "next"), response([row])]):
            with patch.object(report, "run", side_effect=responses), self.assertRaisesRegex(RuntimeError, "pagination"):
                list(api.activity("topic/a"))
        with patch.object(report, "run", return_value=response({"message": "denied"})), self.assertRaises(RuntimeError):
            list(api.activity("topic/a"))


if __name__ == "__main__":
    unittest.main()
