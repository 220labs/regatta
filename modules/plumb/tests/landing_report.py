"""Observation fidelity, paging and CLI; timestamps never establish head visits."""
import ast
import contextlib
import functools
import hashlib
import importlib.machinery
import importlib.util
import io
import itertools
import json
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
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
AT = "2026-01-01T12:00:00Z"
EDGE = {"id": "e1", "createdAt": AT, "beforeCommit": {"oid": "a"}, "afterCommit": {"oid": "b"}}
CHECK = {"id": 1, "status": "completed", "conclusion": "success", "started_at": "2026-01-01T11:00:00Z", "completed_at": "2026-01-01T11:30:00Z", "app": {"id": 5}}
SAID = {"id": 2, "state": "success", "created_at": "2026-01-01T11:30:00Z", "context": "s"}
REPLAY_PEERS = all((Path(__file__).parents[3] / "modules" / p).is_file() for p in
                   ("keel/bin/keel", "wharf/bin/list-merge", "wharf/lib/core_path.py", "wharf/libexec/pr"))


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
        api.replacements = lambda number: iter([])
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
                patch.object(api, "activity", return_value=iter([])), patch.object(api, "replacements", return_value=iter([])):
            out = report.observe(api, START, END)
        self.assertEqual((out["landings"], out["base"]), (2, "trunk"))
        self.assertIn('baseRefName:"trunk"', calls[0])
        self.assertIn('after:"next"', calls[1])
        self.assertIn("field:CREATED_AT", calls[0])
        self.assertNotIn("states:", calls[0])
        for field in ("headRefName", "closedAt", "isCrossRepository", "commits{totalCount}",
                      "first:commits(first:1){nodes{commit{authoredDate parents(first:1)", "last:commits(last:1){nodes{commit{authoredDate"):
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

    def test_a_spent_hour_is_waited_out_once(self):
        spent, api = RuntimeError("gh: API rate limit exceeded for user ID 1. (HTTP 403)"), report.GitHub("sample/repo")
        def left(core, graphql):
            return json.dumps({"resources": {k: {"remaining": n, "reset": 1600} for k, n in (("core", core), ("graphql", graphql))}}).encode()
        def go(call, *answers):
            with patch.object(report, "run", side_effect=answers) as ran, patch.object(report.time, "sleep") as slept, \
                    patch.object(report.time, "time", return_value=1000), contextlib.redirect_stderr(io.StringIO()):
                try:
                    got = call()
                except RuntimeError as e:
                    got = str(e)
            return got, [c.args[0] for c in slept.call_args_list], ran.call_count
        rest, graph = (lambda: api.api("repos/sample/repo/commits/a/statuses")), (lambda: api.api("graphql", query="q"))
        self.assertEqual(go(rest, spent, left(0, 9), b"[]"), ([], [605], 3))
        self.assertEqual(go(graph, spent, left(9, 0), b"{}"), ({}, [605], 3))
        self.assertEqual(go(lambda: list(api.activity("a")), spent, left(0, 9), b"HTTP/2.0 200 OK\r\n\r\n[]"), ([], [605], 3))
        self.assertEqual(go(rest, spent, left(5000, 0), b"[]"), ([], [], 3))  # the hour turned between the two reads
        self.assertEqual(go(rest, spent, left(0, 9), spent), (str(spent), [605], 3))  # once, never a loop
        for other in ("gh: You have exceeded a secondary rate limit (HTTP 403)", "gh: bad gateway (HTTP 502)"):
            self.assertEqual(go(rest, RuntimeError(other)), (other, [], 1))
        # Refused reply headers win over a rate_limit endpoint that claims budget remains (2026-12-25).
        refused = subprocess.CompletedProcess([], 1, b"HTTP/1.1 200 Connection established\r\n\r\nHTTP/2.0 403 Forbidden\r\n"
                                              b"X-RateLimit-Remaining: 0\r\nX-RateLimit-Reset: 1600\r\n\r\n{}",
                                              b"gh: API rate limit exceeded for user ID 1. (HTTP 403)\n")
        ok = subprocess.CompletedProcess([], 0, b"HTTP/2.0 200 OK\r\n\r\n[]", b"")
        wrong_ep = subprocess.CompletedProcess([], 0, left(4933, 4933), b"")
        calls = []
        def fake_sub(argv, **kw):
            calls.append(argv)
            return wrong_ep if argv[:3] == ["gh", "api", "rate_limit"] else refused if len(calls) == 1 else ok
        with patch.object(report, "run", self.run_command), patch.object(report.subprocess, "run", side_effect=fake_sub), \
                patch.object(report.time, "sleep") as slept, patch.object(report.time, "time", return_value=1000), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(rest(), [])
        self.assertEqual(([c.args[0] for c in slept.call_args_list], len(calls), "--include" in calls[0]), ([605], 2, True))

    def test_cli_json_text_errors_and_input(self):
        argv = ["landing-report", "sample/repo", "--since", START, "--until", END]
        def answer(args):
            query = parse_qs(urlsplit(args[2]).query)
            if args[2] == "graphql" and "defaultBranchRef" in args[4]:
                return json.dumps({"data": {"repository": {"defaultBranchRef": {"name": "main"}}}}).encode()
            if args[2] == "graphql" and "timelineItems" in args[4]:
                return json.dumps({"data": {"repository": {"pullRequest": {"timelineItems": {"nodes": [EDGE], "pageInfo": {"hasNextPage": False}}}}}}).encode()
            if "/statuses?" in args[2]:
                return json.dumps([dict(SAID, context="needs: this")]).encode()
            if "/check-runs?" in args[2]:
                self.assertEqual((query["check_name"], query["filter"]), (["needs: this"], ["all"]))
                return b'{"total_count": 0, "check_runs": []}'
            if args[2] == "graphql":
                page = {"nodes": [PR], "pageInfo": {"hasNextPage": False}}
                return json.dumps({"data": {"repository": {"pullRequests": page}}}).encode()
            if "/commits?" in args[2]:
                return b'[{"sha":"old"}]'
            if "/activity?" in args[2]:
                self.assertIn("--include", args)
                self.assertEqual(query["ref"], ["refs/heads/topic/a"])
                return b'HTTP/2.0 200 OK\r\n\r\n[]'
            self.assertEqual(query["head_sha"], ["old"])
            self.assertEqual(set(query), {"head_sha", "per_page", "page"})
            return json.dumps({"total_count": 1, "workflow_runs": [RUN]}).encode()
        for flag in (["--json", "--required", "needs: this"], []):
            with patch.object(sys, "argv", argv + flag), patch.object(report, "run", side_effect=answer), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(report.main(), 0)
            self.assertIn("unknown", out.getvalue())
            self.assertIn('"base": "main"' if flag else "landings into main", out.getvalue())
            if flag:
                self.assertEqual(json.loads(out.getvalue())["pulls"][0]["runs"][0]["head_sha"], "old")
                g3 = json.loads(out.getvalue())["G3"]  # proven green, and no clone to compare the patches in
                self.assertEqual((g3["unknown_patch_reasons"], g3["at_least"], g3["required"]), ({"not compared": 1}, 0, {"needs: this": None}))
            else:
                self.assertIn('"unknown_check_reasons": {"no_required_contexts": 1}', out.getvalue())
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
                {"id": 2, "activity_type": "push", "side": "after", "timestamp": PR["createdAt"]},
                {"id": 3, "activity_type": "force_push", "side": "before", "timestamp": START}])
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
                with patch.object(api, "api", side_effect=answer), patch.object(api, "replacements", return_value=iter([])):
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

    def replaced(self, edges, checks=None, required=("c",), **more):
        """The report of PR 7 with these force-push events; `checks` maps a head to its check runs of c and statuses of s."""
        api = self.api(more.get("runs", ()))
        api.replacements = lambda number: iter(edges)
        api.activity = lambda ref: iter(more.get("activity", ()))
        said, listed = checks or {}, api.pages
        def pages(endpoint, key, **k):
            if not endpoint.startswith("commits/"):
                return listed(endpoint, key, **k)
            got = said.get(endpoint.split("/")[1], ([], []))
            if isinstance(got, Exception):
                raise got
            return iter(got[1] if key is None else got[0] if k["check_name"] == "c" else [])
        api.pages = pages
        return report.observe(api, START, END, required=dict(required) if isinstance(required, dict) else dict.fromkeys(required))

    def test_only_one_whole_attempt_proves_a_replaced_head(self):
        late, queued = dict(CHECK, id=3, completed_at=AT), dict(CHECK, id=4, status="queued", conclusion=None, started_at=None, completed_at=None)
        wait = dict(SAID, id=9, state="pending", created_at=CHECK["started_at"])
        instant = dict(CHECK, started_at="2026-01-01T11:59:59Z", completed_at="2026-01-01T11:59:59Z")
        for name, runs, said, head, why in (
                ("one success", [CHECK], [], "green", None), ("started and done in one second", [instant], [], "green", None),
                ("done in the push's second", [late], [], "unknown", "not_before_replacement"),
                ("a failure", [dict(CHECK, conclusion="failure")], [], "not_green", None),
                ("skipped", [dict(CHECK, conclusion="skipped")], [], "unknown", "no_verdict"),
                ("tied attempts", [CHECK, dict(CHECK, id=6)], [], "unknown", "competing_attempts"),
                ("a newer attempt still runs", [CHECK, dict(CHECK, id=6, conclusion=None, started_at="2026-01-01T11:10:00Z", completed_at=None)], [], "unknown", "competing_attempts"),
                ("a newer attempt failed", [CHECK, dict(CHECK, id=6, conclusion="failure", started_at="2026-01-01T11:10:00Z")], [], "unknown", "competing_attempts"),
                ("a queued rerun", [CHECK, queued], [], "unknown", "competing_attempts"), ("queued alone", [queued], [], "unknown", "missing_timing"),
                ("backwards clocks", [dict(CHECK, started_at="2026-01-01T11:40:00Z")], [], "unknown", "unordered_timing"),
                ("nothing ran, or it is gone", [], [], "unknown", "missing_context"),
                ("a status alone", [], [SAID], "green", None), ("pending, then success", [], [SAID, wait], "green", None),
                ("pending, then failure", [], [dict(SAID, state="failure"), wait], "not_green", None), ("pending alone", [], [wait], "unknown", "missing_timing"),
                ("pending in the verdict's second", [], [SAID, dict(wait, created_at=SAID["created_at"])], "unknown", "unordered_timing"),
                ("pending after the verdict", [], [SAID, dict(wait, created_at="2026-01-01T11:50:00Z")], "unknown", "unordered_timing"),
                ("two pendings, one verdict", [], [SAID, wait, dict(wait, id=10)], "unknown", "competing_attempts"),
                ("two verdicts", [], [SAID, dict(SAID, id=10, state="failure")], "unknown", "competing_attempts"),
                ("a check beside a status", [CHECK], [SAID], "unknown", "competing_attempts")):
            for flip in (1, -1):
                with self.subTest(name, flip=flip):
                    out = self.replaced([EDGE], {"a": (runs[::flip], [dict(s, context="c") for s in said[::flip]])})
                    edge = out["pulls"][0]["replacements"][0]
                    self.assertEqual((edge["head"], edge["head_reasons"]), (head, [why] if why else []))
                    self.assertEqual((out["G3"]["value"], out["G3"]["at_least"], out["G3"]["unchanged"], out["landings"]), ("unknown", 0, 0, 1))
                    self.assertEqual(len(edge["contexts"]["c"]["check_runs"] + edge["contexts"]["c"]["statuses"]), len(runs + said))
        # Every context must be proved; one that failed settles the head whatever the other says.
        for runs, said, head in (([CHECK], [SAID], "green"), ([CHECK], [], "unknown"), ([], [dict(SAID, state="error")], "not_green")):
            self.assertEqual(self.replaced([EDGE], {"a": (runs, said)}, ("c", "s"))["pulls"][0]["replacements"][0]["head"], head)
        for app, said, why in ((5, [], []), (6, [], ["other_app"])):
            self.assertEqual(self.replaced([EDGE], {"a": ([CHECK], said)}, {"c": app})["pulls"][0]["replacements"][0]["head_reasons"], why)

    def test_exact_events_are_never_joined(self):
        green = {sha: ([CHECK], []) for sha in "abcxy"}
        def edges(*pairs, at=AT):
            return [{"id": "%s%d" % (at, n), "createdAt": at, "beforeCommit": {"oid": a}, "afterCommit": {"oid": b}} for n, (a, b) in enumerate(pairs)]
        for name, rows, count, tied in (
                ("tied cycle", edges("ab", "bc", "ca"), 3, (1, 3)), ("several starts", edges("ba", "ac", "xy", "yb"), 4, (1, 4)),
                ("one head replaced twice, an ordinary return between", edges("ab") + edges("ac", at="2026-01-01T13:00:00Z"), 2, (0, 0))):
            for order in (rows, rows[::-1], rows + rows[:1]):  # the last repeats an event: one id is one event
                # A late run naming the final head, a repeated head and ordinary pushes back to it change no edge.
                for more in ({}, {"runs": [dict(RUN, head_sha="new", created_at="2026-01-01T11:59:00Z"), dict(RUN, id=8)], "activity": [
                        {"id": n, "activity_type": "push", "before": "b", "after": "a", "timestamp": "2026-01-01T12:30:00Z"} for n in (1, 2)]}):
                    with self.subTest(name, more=bool(more)):
                        g3 = self.replaced(order, green, **more)["G3"]
                        self.assertEqual((g3["replacements"], g3["unknown_patch"], g3["unknown_check"], g3["at_least"]), (count, count, 0, 0))
                        self.assertEqual(tuple(g3["ambiguous_groups"].values()), tied)
                        self.assertEqual(g3["ordinary_pushes_seen"], 2 if more else 0)

    def test_missing_ends_gone_heads_and_late_events(self):
        gone = RuntimeError("gh: No commit found for SHA: a (HTTP 422)")
        for edge, checks, why in ((dict(EDGE, beforeCommit=None), {}, "missing_endpoint"), (dict(EDGE, createdAt=None), {}, "missing_event_time"), (EDGE, {"a": gone}, "unavailable_head")):
            out = self.replaced([edge], checks)
            self.assertEqual((out["G3"]["unknown_check_reasons"], out["G3"]["replacements"], out["G3"]["landings"]), ({why: 1}, 1, 1))
        # A failed read is no missing head: it costs its own edge, by name.
        out = self.replaced([EDGE, dict(EDGE, id="e2", beforeCommit={"oid": "x"})], {"a": RuntimeError("gh: bad gateway (HTTP 502)"), "x": ([CHECK], [])})
        self.assertEqual((out["G3"]["unknown_check_reasons"], out["G3"]["unknown_patch"], out["G3"]["unread"]),
                         ({"unread": 1}, 1, {"count": 1, "reasons": ["checks of a: gh: bad gateway (HTTP 502)"]}))
        for torn in (json.JSONDecodeError("Expecting value", "<html>", 0), KeyError("context")):  # a body that does not read is no worse
            out = self.replaced([EDGE], {"a": torn})
            self.assertEqual((out["G3"]["unknown_check_reasons"], out["G3"]["unread"]["count"], out["landings"]), ({"unread": 1}, 1, 1))
        out = self.replaced([dict(EDGE, createdAt=END)])
        self.assertEqual((out["G3"]["replacements"], out["unknown_counts"]["replaced_after_merge"]), (0, 1))
        self.assertIsNone(report.replaced([], {})["at_least"])
        two = [{"heads": {}, "replacements": [{"at": AT, "head": "green", "patch": "unchanged", "unread": None}] * n} for n in (1, 1, 0)]
        self.assertEqual(report.replaced(two, {})["at_least"], 0.66)  # a lower bound never rounds up
        api = report.GitHub("sample/repo")
        def page(rows, cursor):
            return {"data": {"repository": {"pullRequest": {"timelineItems": {"nodes": rows, "pageInfo": {"hasNextPage": bool(cursor), "endCursor": cursor}}}}}}
        with patch.object(api, "api", side_effect=[page([EDGE], "next"), page([dict(EDGE, id="e2")], None)]) as call:
            self.assertEqual([e["id"] for e in api.replacements(7)], ["e1", "e2"])
            self.assertIn('after:"next"', call.call_args_list[1].kwargs["query"])
        with patch.object(api, "api", return_value=page([], "stuck")), self.assertRaisesRegex(RuntimeError, "advance"):
            list(api.replacements(7))

    def test_push_log_balance_and_ordinary_edges(self):
        t0, t1, t2, t3 = "2025-12-31T00:00:00Z", "2026-01-01T12:00:00Z", "2026-01-01T12:30:00Z", "2026-01-01T13:00:00Z"
        def act(*rows):
            return [{"id": i, "activity_type": k, "before": a, "after": b, "timestamp": t} for i, (k, a, b, t) in enumerate(rows, 1)]
        def run_case(edges, activity, checks, required=("c",), pulls=None, runs=()):
            pr = dict(PR, headRefOid="c")
            api = self.api(runs, pulls or [pr])
            api.replacements = lambda n: iter(edges)
            api.activity = lambda ref: iter(activity)
            listed = api.pages
            def pages(endpoint, key, **k):
                if not endpoint.startswith("commits/"):
                    return listed(endpoint, key, **k)
                got = checks.get(endpoint.split("/")[1], ([], []))
                return iter(got[1] if key is None else got[0] if k["check_name"] == "c" else [])
            api.pages = pages
            return report.observe(api, START, END, required=dict.fromkeys(required))
        fp = lambda i, a, b, t: {"id": i, "createdAt": t, "beforeCommit": {"oid": a}, "afterCommit": {"oid": b}}
        green = {sha: ([CHECK], []) for sha in "abc"}
        # Force a->b, ordinary b->a, force a->c: 3 edges when b->a stated; 2 edges and no upper bound when b->a missing.
        full = act(("branch_creation", "0" * 40, "a", t0), ("force_push", "a", "b", t1), ("push", "b", "a", t2), ("force_push", "a", "c", t3))
        out = run_case([fp("f1", "a", "b", t1), fp("f2", "a", "c", t3)], full, green)
        self.assertEqual((out["G3"]["edges"], out["G3"]["replacements"], out["G3"]["ordinary_pushes"], out["G3"]["high"], out["G3"]["push_log_unbalanced"]),
                         (3, 2, 1, 3.0, []))
        # Closed-loop missing rows and deleted/edited check runs are printed limits.
        self.assertTrue(any("closed loop" in line for line in out["limits"]))
        self.assertTrue(any("edit its own check run" in line for line in out["limits"]))
        out = run_case([fp("f1", "a", "b", t1), fp("f2", "a", "c", t3)], full[:2] + full[3:], green)
        self.assertEqual((out["G3"]["edges"], out["G3"]["high"], out["G3"]["push_log_unbalanced"]), (2, None, [7]))
        # Two ordinary pushes in one second keep distinct ends by row id; a late workflow run adds no edge.
        same_sec = act(("branch_creation", "0" * 40, "a", t0), ("push", "a", "b", t1), ("push", "b", "c", t1), ("branch_deletion", "c", "0" * 40, START))
        out = run_case([], same_sec, green, runs=[dict(RUN, head_sha="a", created_at=t3)])
        self.assertEqual(sorted((e["before"], e["after"]) for e in out["pulls"][0]["pushes"]), [("a", "b"), ("b", "c")])
        self.assertEqual((out["G3"]["edges"], out["G3"]["high"]), (2, 2.0))
        # One force push in timeline and activity (different times) counts once, balances; missing in either source drops upper bound.
        diff_time = act(("branch_creation", "0" * 40, "a", t0), ("force_push", "a", "c", t2))
        out = run_case([fp("f1", "a", "c", t1)], diff_time, green)
        self.assertEqual((out["G3"]["edges"], out["G3"]["high"]), (1, 1.0))
        for bad_edges, bad_act in (
                ([], diff_time),  # activity has force push, timeline lacks it
                ([fp("f1", "a", "c", t1)], act(("branch_creation", "0" * 40, "a", t0), ("push", "a", "c", t1))),  # timeline has force push, activity lacks it
                ([], act(("branch_creation", "0" * 40, "a", t0), ("branch_deletion", "a", "0" * 40, t1), ("branch_creation", "0" * 40, "c", t2))),  # recreated
                ([], act(("branch_deletion", "a", "0" * 40, t1), ("branch_creation", "0" * 40, "c", t2))),  # pre-merge deletion + creation
                ([], act(("branch_creation", "0" * 40, "a", t0), ("branch_deletion", "a", "0" * 40, t1), ("push", "a", "c", t2))),  # pre-merge deletion before push
                ([], act(("branch_creation", "0" * 40, "c", t0), ("branch_deletion", "a", "0" * 40, START))),  # deletion of wrong SHA at merge
                ([], act(("branch_creation", "0" * 40, "c", t0), ("branch_deletion", "c", "0" * 40, t1))),  # pre-merge deletion of headRefOid
                ([], act(("branch_creation", "0" * 40, "a", t0), ("push", "a", "b", t1))),  # does not end at headRefOid
                ([], act(("branch_creation", "0" * 40, "a", t0), ("pr_merge", "a", "c", t1))),  # pr_merge dropped
                ([], act(("branch_creation", "0" * 40, "c", t0), ("pr_merge", "c", "b", t1), ("pr_merge", "b", "c", t2))),  # pr_merge loop
                ([], [])):  # missing all rows
            out = run_case(bad_edges, bad_act, green)
            self.assertEqual((out["G3"]["high"], out["G3"]["push_log_unbalanced"]), (None, [7]))
        # Fork PR has no upper bound.
        out = run_case([], [], green, pulls=[dict(PR, headRefOid="c", isCrossRepository=True)])
        self.assertEqual((out["G3"]["high"], out["G3"]["push_log_unbalanced"]), (None, [7]))
        # Head left, returned to, and left again: judged at each push's own time.
        ret = act(("branch_creation", "0" * 40, "a", t0), ("push", "a", "b", "2026-01-01T11:20:00Z"),
                  ("push", "b", "a", "2026-01-01T11:25:00Z"), ("push", "a", "c", t1))
        out = run_case([], ret, {"a": ([CHECK], []), "b": ([dict(CHECK, conclusion="failure")], [])})
        # a->b at 11:20 (CHECK ends 11:30: after push -> never green), b->a (failed -> never green), a->c at 12:00 (green!).
        self.assertEqual((out["G3"]["edges"], out["G3"]["high_count"]), (3, 1))

    def test_upper_bound_check_rules_rounding_and_verdict(self):
        t0, t_early, t_first, t_late = "2025-12-31T00:00:00Z", "2026-01-01T10:00:00Z", "2026-01-01T11:00:00Z", "2026-01-01T12:00:00Z"
        s_first = dict(SAID, context="s", created_at=t_first)
        def pr_with(num, push_at, before, head_checks, fp_at=None, required=("c", "s")):
            pr = dict(PR, number=num, headRefOid="end")
            if fp_at is not None:
                act_rows = [{"id": 1, "activity_type": "branch_creation", "before": "0" * 40, "after": before, "timestamp": t0},
                            {"id": 2, "activity_type": "force_push", "before": before, "after": "end", "timestamp": t_late}]
                fps = [{"id": f"f{num}", "createdAt": fp_at or None, "beforeCommit": {"oid": before}, "afterCommit": {"oid": "end"}}]
            else:
                act_rows = [{"id": 1, "activity_type": "branch_creation", "before": "0" * 40, "after": before, "timestamp": t0},
                            {"id": 2, "activity_type": "push", "before": before, "after": "end", "timestamp": push_at}]
                fps = []
            return pr, fps, act_rows, head_checks
        # Window establishes `s` as statuses-only from t_first (11:00), and `c` as check-runs.
        c_early = dict(CHECK, started_at="2026-01-01T09:00:00Z", completed_at="2026-01-01T09:30:00Z")
        cases = [
            pr_with(1, t_late, "h1", ([CHECK], [s_first])),                                         # green -> in high
            pr_with(2, t_late, "h2", ([CHECK], [])),                                                # statuses-only s missing AFTER t_first -> never green
            pr_with(3, t_early, "h3", ([c_early], [])),                                             # statuses-only s missing BEFORE t_first -> maybe green
            pr_with(4, t_late, "h4", ([dict(CHECK, conclusion="skipped")], [s_first])),             # skipped before push -> maybe green
            pr_with(5, t_late, "h5", ([dict(CHECK, conclusion="neutral")], [s_first])),             # neutral before push -> maybe green
            pr_with(6, t_late, "h6", ([], [s_first])),                                              # check-run c missing -> maybe green
            pr_with(7, t_late, "h7", ([dict(CHECK, completed_at="2026-01-01T12:00:01Z")], [s_first])),  # check ended AFTER push -> never green
            pr_with(8, t_late, "h8", ([dict(CHECK, completed_at=t_late)], [s_first])),              # check ended IN push's second -> maybe green
            pr_with(9, t_late, "h9", ([CHECK, dict(CHECK, id=99, conclusion="failure")], [s_first])),  # several attempts, one success <= push -> maybe green
            pr_with(10, t_late, "h10", ([CHECK], [s_first]), fp_at=""),                             # force push with no time -> maybe green
            pr_with(11, t_late, "h11", ([CHECK], [dict(s_first, created_at="2026-01-01T12:00:01Z")])),  # status ended AFTER push -> never green
            pr_with(12, t_late, "h12", ([CHECK], [dict(s_first, created_at=t_late)])),              # status ended IN push's second -> maybe green
        ]
        pulls = [c[0] for c in cases]
        fps_by, act_by = {c[0]["number"]: c[1] for c in cases}, {c[0]["number"]: c[2] for c in cases}
        checks_by = {c[2][0]["after"]: c[3] for c in cases}
        api = self.api([], pulls)
        api.replacements = lambda n: iter(fps_by[n])
        by_ref = {f"topic/{n}": act_by[n] for n in act_by}
        for p in pulls:
            p["headRefName"] = f"topic/{p['number']}"
        api.activity = lambda ref: iter(by_ref[ref])
        listed = api.pages
        def pages(endpoint, key, **k):
            if not endpoint.startswith("commits/"):
                return listed(endpoint, key, **k)
            got = checks_by[endpoint.split("/")[1]]
            return iter(got[1] if key is None else got[0] if k["check_name"] == "c" else [])
        api.pages = pages
        out = report.observe(api, START, END, required={"c": None, "s": None})
        g3 = out["G3"]
        # 9 of 12 in high (h2, h7 and h11 proven never green); 0 in low (no patches compared).
        self.assertEqual((g3["high_count"], g3["low_count"], g3["high"], g3["low"], g3["value"], g3["status_only_from"]),
                         (9, 0, 0.75, 0.0, "unknown", {"s": t_first}))
        # Context posting BOTH check runs and statuses is not statuses-only, so empty head stays in high.
        both = [pr_with(1, t_late, "b1", ([CHECK], [dict(SAID, context="c", created_at=t_first)])), pr_with(2, t_late, "b2", ([], []))]
        for p, _, _, _ in both:
            p["headRefName"] = f"b/{p['number']}"
        api2 = self.api([], [c[0] for c in both])
        api2.replacements = lambda n: iter([])
        api2.activity = lambda ref: iter(both[int(ref.split("/")[1]) - 1][2])
        bchecks = {"b1": both[0][3], "b2": both[1][3]}
        listed2 = api2.pages
        api2.pages = lambda ep, key, **k: listed2(ep, key, **k) if not ep.startswith("commits/") else iter(bchecks[ep.split("/")[1]][1 if key is None else 0])
        g3_both = report.observe(api2, START, END, required={"c": None})["G3"]
        self.assertEqual((g3_both["high_count"], g3_both["status_only_from"]), (2, {}))
        # Pinned app_id keeps pre-push success statuses intact alongside a failed/post-push check run from that app.
        for bad_run in (dict(CHECK, conclusion="failure", app={"id": 5}), dict(CHECK, completed_at="2026-01-01T12:00:01Z", app={"id": 5})):
            pinned = [pr_with(1, t_late, "p1", ([bad_run], [dict(SAID, context="c", created_at=t_first)]))]
            pinned[0][0]["headRefName"] = "p/1"
            api_p = self.api([], [pinned[0][0]])
            api_p.replacements = lambda n: iter([])
            api_p.activity = lambda ref: iter(pinned[0][2])
            listed_p = api_p.pages
            api_p.pages = lambda ep, key, br=bad_run, **k: listed_p(ep, key, **k) if not ep.startswith("commits/") else iter(
                [dict(SAID, context="c", created_at=t_first)] if key is None else [br])
            g3_pin = report.observe(api_p, START, END, required={"c": 5})["G3"]
            self.assertEqual((g3_pin["high_count"], g3_pin["high"], g3_pin["value"]), (1, 1.0, "unknown"))
        # Rounding outwards (low down, high up) and met / missed / unknown verdicts; at_least keeps force pushes alone.
        mk_pr = lambda n, fps=(), pushes=(): {"number": n, "createdAt": PR["createdAt"], "headRefOid": "end", "isCrossRepository": False,
                                              "heads": {"end": [{"id": 1, "activity_type": "branch_creation", "side": "after", "timestamp": t0}]},
                                              "replacements": list(fps), "pushes": list(pushes)}
        ok_push = {"at": t_late, "head": "green", "patch": "unchanged", "unread": None, "contexts": {}}
        maybe_push = {"at": t_late, "head": "unknown", "patch": "unknown", "unread": None, "contexts": {}}
        # 1 unchanged force push + 1 unchanged ordinary push over 3 landings -> at_least 0.33 (force only), low 0.66, high 0.67, missed.
        fp_pr = {"number": 1, "createdAt": PR["createdAt"], "headRefOid": "end", "isCrossRepository": False,
                 "heads": {"a": [{"id": 1, "activity_type": "branch_creation", "side": "after", "timestamp": t0},
                                 {"id": 2, "activity_type": "force_push", "side": "before", "timestamp": t_late}],
                           "end": [{"id": 2, "activity_type": "force_push", "side": "after", "timestamp": t_late}]},
                 "replacements": [{"at": t_late, "before": "a", "after": "end", "head": "green", "patch": "unchanged", "unread": None, "contexts": {}}],
                 "pushes": []}
        g3_miss = report.replaced([fp_pr, mk_pr(2, pushes=[ok_push]), mk_pr(3)], {})
        self.assertEqual((g3_miss["at_least"], g3_miss["low"], g3_miss["high"], g3_miss["value"]), (0.33, 0.66, 0.67, "missed"))
        # 1 maybe over 3 landings -> low 0.0, high 0.34 <= 0.35 -> value met!
        g3_met = report.replaced([mk_pr(1, pushes=[maybe_push]), mk_pr(2), mk_pr(3)], {})
        self.assertEqual((g3_met["low"], g3_met["high"], g3_met["value"]), (0.0, 0.34, "met"))
        # 1 unchanged + 1 maybe over 3 landings -> low 0.33, high 0.67 -> straddles 0.35 -> unknown.
        g3_mid = report.replaced([mk_pr(1, pushes=[ok_push, maybe_push]), mk_pr(2), mk_pr(3)], {})
        self.assertEqual((g3_mid["low"], g3_mid["high"], g3_mid["value"]), (0.33, 0.67, "unknown"))


@unittest.skipUnless(REPLAY_PEERS, "replay cases need the optional keel and wharf peers")
class SourceRepo(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).parents[3]
        tmp = tempfile.TemporaryDirectory(prefix="landing-case-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "repo: quoted"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        clean = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}  # the host's own config decides nothing
        self.env.update(clean)
        hosts = patch.dict(os.environ, clean)
        hosts.start()
        self.addCleanup(hosts.stop)
        self.git("init", "-q")
        for key, value in (("user.name", "fixture"), ("user.email", "fixture@example.test"), ("commit.gpgsign", "false"),
                           ("maintenance.auto", "false"), ("gc.auto", "0")):  # else git 2.54 repacks behind a commit, mid-case
            self.git("config", key, value)
        for module in ("regatta", "keel"):
            shutil.copytree(source / "modules" / module, self.repo / "modules" / module,
                            ignore=shutil.ignore_patterns("tests", "__pycache__"))
        for name in ("bin/list-merge", "lib/core_path.py", "libexec/pr"):
            path = self.repo / "modules/wharf" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / "modules/wharf" / name, path)
        self.write(".claude-plugin/marketplace.json", "{}")
        self.write(".gitattributes", "TODO.md merge=union\ndocs/**/*.md merge=keel\ndocs/traps/traps-*.md merge=traps\n")
        self.plan = "# Plan\nStatus: answered — 0 of 0 decisions answered · action plan: 0 of 1 step done\n\n## Action plan\n\n- **S1 — Build** · session `worker` · after: — · status: not started\n"
        self.paths = ("TODO.md", "docs/traps/traps-fixture.md", "code\nodd\r", "docs/plan.md")
        for path, text in zip(self.paths, ("# Items\n\n- [seed] Seed\n", "# Rules\n\n- seed\n", "zero\n", self.plan)):
            self.write(path, text)
        self.old = self.commit()
        self.write("TODO.md", "# Items\n\n- [window] Window\n- [seed] Seed\n")
        self.write(self.paths[1], "# Rules\n\n- window\n- seed\n")
        self.write(self.paths[2], "one\n")
        self.write(self.paths[3], self.plan.replace("Status: answered", "Status: building"))
        self.base = self.commit()
        self.tips = []
        for path, text in zip((*self.paths, "new.txt"), (
                "# Items\n\n- [own] Own\n- [window] Window\n- [seed] Seed\n", "# Rules\n\n- own\n- window\n- seed\n",
                "two\n", self.plan.replace("not started", "done 2026-01-02 claude/test/step").replace("Status: answered", "Status: built"),
                "new\n")):
            self.git("checkout", "-q", "--detach", self.base)
            self.write(path, text)
            self.tips.append(self.commit())
        self.git("update-ref", "refs/replay/pinned", self.base)

    def git(self, *args):
        return report.run(["git", "-C", str(self.repo), *args], env=self.env).decode().strip()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def state(self):
        return {str(p.relative_to(self.repo)): hashlib.sha256(p.read_bytes()).hexdigest() for p in self.repo.rglob("*") if p.is_file()}


class Replays(SourceRepo):
    def test_geometry_drivers_pin_and_source_unchanged(self):
        self.write("modules/wharf/bin/list-merge", "raise Exception('working copy must never run')\n")
        self.write("modules/keel/bin/keel", "raise Exception('enclosing copy must never run')\n")
        self.write(".gitattributes", "* merge=union\n")
        self.write(".git/info/attributes", "* merge=union\n")
        self.git("config", "merge.union.driver", "exit 0")
        before = self.state()
        with tempfile.TemporaryDirectory(dir=self.repo) as root:
            r = report.Replay(self.repo, "refs/replay/pinned", root)
            self.git("update-ref", "refs/replay/pinned", self.tips[-1])
            self.assertEqual(r.main, self.base)
            for i, tip in enumerate(self.tips):
                plain, driven = r.merge(self.base, self.old, tip), r.merge(self.base, self.old, tip, True)
                self.assertEqual(plain["state"], "clean" if i == 4 else "conflict")
                self.assertEqual(driven["state"], "conflict" if i == 2 else "clean", (i, driven))
                self.assertEqual(plain["paths"], [] if i == 4 else [self.paths[i]])
                self.assertEqual(r.git("cat-file", "-t", driven["tree"]), b"tree\n")
            tree = r.merge(self.base, self.old, self.tips[1], True)["tree"]
            self.assertIn(b"- own", r.git("show", tree + ":docs/traps/traps-fixture.md"))
            self.git("update-ref", "refs/replay/pinned", self.base)
        self.assertEqual(self.state(), before)

    def test_orphan_and_component_companions(self):
        doc, entry = "docs/deck-alpha-2026-01-01.md", "docs/deck-2026-01-01.md"
        body = "# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1 (0 of 1 done)\n\nfirst\n\nmiddle\n\nlast\n"
        for component in (False, True):
            self.git("checkout", "-q", "--detach", self.base)
            self.write(doc, body)
            if component:
                self.write(entry, self.plan + "\n[Alpha](deck-alpha-2026-01-01.md)\n")
            base = self.commit()
            self.write(doc, body.replace("first", "ours first"))
            old = self.commit()
            self.git("checkout", "-q", "--detach", base)
            self.write(doc, body.replace("last", "theirs last"))
            if component:
                self.write(entry, (self.repo / entry).read_text().replace("not started", "done").replace("0 of 1", "1 of 1").replace("Status: answered", "Status: built"))
            tip, before = self.commit(), self.state()
            with tempfile.TemporaryDirectory(dir=self.root) as root:
                r = report.Replay(self.repo, base, root)
                merged = r.merge(base, old, tip, True)
                self.assertEqual(merged["state"], "clean", component)
                text = r.git("show", merged["tree"] + ":" + doc).decode()
                self.assertIn("ours first", text)
                self.assertIn("theirs last", text)
                self.assertIn("built by entry S1 (%d of 1 done)" % component, text)
            self.assertEqual(self.state(), before)

    def test_unmergeable_set_keeps_its_entry_conflicted(self):
        # The component conflicts, so keel's set merge reads unknown and falls back to ours on disk, as in a clone.
        doc, entry = "docs/deck-alpha-2026-01-01.md", "docs/deck-2026-01-01.md"
        body = "# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1 (0 of 1 done)\n\nfirst\n\nmiddle\n\nlast\n"
        plan = self.plan + "\n[Alpha](deck-alpha-2026-01-01.md)\n\npara one\n\npara two\n\npara three\n"
        self.git("checkout", "-q", "--detach", self.base)
        self.write(doc, body)
        self.write(entry, plan)
        base = self.commit()
        self.write(doc, body.replace("middle", "ours middle"))
        self.write(entry, plan.replace("para one", "ours one"))
        old = self.commit()
        self.git("checkout", "-q", "--detach", base)
        self.write(doc, body.replace("middle", "theirs middle"))
        self.write(entry, plan.replace("para three", "theirs three"))
        tip, before = self.commit(), self.state()
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, base, root)
            merged = r.merge(base, old, tip, True)
            self.assertEqual((merged["state"], sorted(merged["paths"])), ("conflict", sorted([doc, entry])))
            self.assertEqual(self.state(), before)
            # The next driven merge starts from its own ours, a file standing where a folder was included.
            self.git("checkout", "-q", "--detach", self.old)
            (self.repo / "docs/plan.md").unlink()
            self.write("docs/plan.md/inner", "x\n")
            nested, bare = self.commit(), self.git("commit-tree", r.empty, "-m", "bare")
            for ours in (nested, self.old, bare, old):
                r.merge(ours, ours, ours, True)
                held = {str(p.relative_to(root)) for p in (Path(root) / "docs").rglob("*") if p.is_file()}
                self.assertEqual(held, {n for n in self.git("ls-tree", "-r", "--name-only", ours, "docs/").splitlines()})
                self.assertEqual((Path(root) / "docs").exists(), ours != bare)
            self.assertEqual((Path(root) / doc).read_text(), body.replace("middle", "ours middle"))

    def test_conflict_naming_no_path(self):
        self.git("checkout", "-q", "--detach", self.base)
        for name in ("a/1", "a/2"):
            self.write(name, name + "\n")
        base = self.commit()
        for name in ("b", "c"):
            (self.repo / name).mkdir()
        self.git("mv", "a/1", "b/1")
        self.git("mv", "a/2", "c/2")
        old = self.commit()
        self.git("checkout", "-q", "--detach", base)
        self.write("a/3", "three\n")
        tip = self.commit()
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, base, root)
            for drivers in (False, True):
                got = r.merge(base, old, tip, drivers)
                self.assertEqual((got["state"], got["paths"]), ("conflict", []), drivers)
                self.assertEqual(r.git("cat-file", "-t", got["tree"]), b"tree\n")

    def test_pinned_driver_fallbacks_and_older_signatures(self):
        driver = "modules/wharf/bin/list-merge"
        original = (self.repo / driver).read_text()
        self.git("checkout", "-q", "--detach", self.base)
        self.write("docs/note.md", "first\n\nmiddle\n\nlast\n")
        base = self.commit()
        self.write("docs/note.md", "ours\n\nmiddle\n\nlast\n")
        old = self.commit()
        self.git("checkout", "-q", "--detach", base)
        self.write("docs/note.md", "first\n\nmiddle\n\ntheirs\n")
        tip = self.commit()
        for mode in ("failed", "not-executable", "no-keel", "no-traps"):
            with self.subTest(mode=mode):
                self.git("checkout", "-q", "--", driver)
                self.git("checkout", "-q", "--detach", self.base)
                text = original
                if mode == "failed":
                    text = text.replace("def main(argv):", "def main(argv):\n    return 2")
                elif mode == "no-keel":
                    text = text.replace("def driver_line(me, plan=False, traps=False):",
                                        "def driver_line(me, traps=False):\n    plan = False")
                elif mode == "no-traps":
                    text = text.replace("def driver_line(me, plan=False, traps=False):",
                                        "def driver_line(me, plan=False):\n    traps = False")
                self.write(driver, text)
                if mode == "not-executable":
                    (self.repo / driver).chmod(0o644)
                pinned = self.commit()
                # The checked-out helper cannot supply the pinned driver's configuration.
                self.write(driver, "raise Exception('working helper must never load')\n")
                before = self.state()
                with tempfile.TemporaryDirectory(dir=self.root) as root:
                    r = report.Replay(self.repo, pinned, root)
                    for drivers in (False, True):
                        merged = r.merge(base, old, tip, drivers)
                        self.assertEqual(merged["state"], "clean")
                        self.assertEqual(r.git("show", merged["tree"] + ":docs/note.md"), b"ours\n\nmiddle\n\ntheirs\n")
                    union = r.merge(self.base, self.old, self.tips[0], True)
                    self.assertEqual(union["state"], "clean")
                    for i in (1, 3):
                        plain = r.merge(self.base, self.old, self.tips[i])
                        driven = r.merge(self.base, self.old, self.tips[i], True)
                        if mode in ("failed", "not-executable") or (mode == "no-keel" and i == 3) or (mode == "no-traps" and i == 1):
                            self.assertEqual(driven["state"], plain["state"], (mode, i))
                            self.assertEqual(driven["paths"], plain["paths"])
                        else:
                            self.assertEqual(driven["state"], "clean", (mode, i))
                self.assertEqual(self.state(), before)
                self.write(driver, text)

    def test_absent_root_tree_reads_unknown(self):
        absent = "0" * 39 + "1"
        fake = []
        for side in ("old", "tip"):
            body = self.root / ("commit-" + side)
            body.write_text("tree %s\nparent %s\nauthor a <a> 0 +0000\ncommitter a <a> 0 +0000\n\n%s\n" % (absent, self.base, side))
            fake.append(self.git("hash-object", "-t", "commit", "-w", "--literally", str(body)))
        before = self.state()
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, self.base, root)
            for drivers in (False, True):
                for pair in ((fake[0], self.old, self.tips[0]), (self.base, fake[0], self.tips[0]),
                             (self.base, self.old, fake[1]), (self.base, *fake)):
                    with self.subTest(drivers=drivers, pair=pair):
                        got = r.merge(*pair, drivers=drivers)
                        self.assertEqual((got["state"], got["tree"], got["paths"]), ("unknown", None, []))
                        self.assertIn("tree object unavailable", got["reason"])
        self.assertEqual(self.state(), before)

    def test_hostile_environment_missing_objects_and_unread_merges(self):
        before = self.state()
        with patch.dict(os.environ, {"GIT_DIR": "/absent", "GIT_WORK_TREE": "/absent", "GIT_INDEX_FILE": "/absent",
                "GIT_OBJECT_DIRECTORY": "/absent", "GIT_ALTERNATE_OBJECT_DIRECTORIES": "/absent", "GIT_ATTR_SOURCE": "HEAD",
                "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "merge.union.driver", "GIT_CONFIG_VALUE_0": "exit 0",
                "GITHEAD_" + "1" * 40: "stray", "PYTHONOPTIMIZE": "2", "PYTHONINSPECT": "1",
                "GIT_TRACE": str(self.repo / "trace.log"), "GIT_TRACE2_EVENT": str(self.repo / "events.log"),
                "GIT_TRACE_PERFORMANCE": str(self.repo / "performance.log")}):
            report.git_floor()
            with tempfile.TemporaryDirectory(dir=self.root) as root:
                r = report.Replay(self.repo, self.base, root)
                self.assertEqual(r.merge(self.base, self.old, "0" * 40)["state"], "unknown")
                self.assertEqual(r.merge(self.base, self.old, self.tips[2], True)["state"], "conflict")
                self.assertEqual(r.merge(self.base, self.old, self.tips[0], True)["state"], "clean")
                for status, output in ((128, b""), (1, b"junk\0path\0\0"), (1, self.base.encode() + b"\0\0"),
                                       (0, self.base.encode() + b"\0junk\0")):
                    bad = subprocess.CompletedProcess([], status, output, b"broken")
                    with patch.object(report, "bounded", return_value=bad), self.assertRaises(RuntimeError):
                        r.merge(self.base, self.old, self.tips[0])
        self.assertEqual(self.state(), before)
        with patch.object(report, "run", return_value=b"git version 2.40.0"), self.assertRaisesRegex(RuntimeError, "git 2.43"):
            report.git_floor()

    def test_default_conflict_style_decides_the_verdict(self):
        # diff3 style keeps a hunk both sides wrote alike, so forcing it would conflict where a clone merges clean.
        shas = []
        for letters in ("edddcc", "edbdcc", "edbdccfec"):
            self.git("checkout", "-q", "--detach", shas[0] if shas else self.base)
            self.write("docs/note.md", "".join(c + "\n" for c in letters))
            shas.append(self.commit())
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            self.assertEqual(report.Replay(self.repo, self.base, root).merge(*shas, drivers=True)["state"], "clean")

    def test_drivers_start_beside_a_home_reading_python_shim(self):
        shims, home = self.root / "shims", self.root / "home"
        shims.mkdir()
        home.mkdir()
        (home / ".tool-versions").write_text("python\n")
        shim = shims / "python3"
        shim.write_text('#!/bin/sh\n[ -f "$HOME"/.tool-versions ] || exit 126\nexec "%s" "$@"\n' % sys.executable)
        shim.chmod(0o755)
        with patch.dict(os.environ, {"HOME": str(home), "PATH": str(shims) + os.pathsep + os.environ["PATH"]}), \
                tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, self.base, root)
            self.assertEqual([r.merge(self.base, self.old, tip, True)["state"] for tip in self.tips],
                             ["clean", "clean", "conflict", "clean", "clean"])
            # PATH cuts the interpreter's entry at a colon, so PATH's own python3 serves: one that cannot start is refused.
            for code in ("126", "1"):
                split = Path(root) / ("a:" + code)
                split.mkdir()
                shim.write_text(shim.read_text().replace("exit 126", "exit " + code))
                with self.assertRaisesRegex(RuntimeError, "cannot start here"):
                    report.Replay(self.repo, self.base, split)

    def test_caller_trust_and_relative_root(self):
        home = self.root / "home"
        home.mkdir()
        sanitized = report.git_environment
        # Git's own switch: every repository reads as another user's.
        with patch.object(report, "git_environment", lambda: dict(sanitized(), GIT_TEST_ASSUME_DIFFERENT_OWNER="1")), \
                patch.dict(os.environ, {"HOME": str(home), "XDG_CONFIG_HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1",
                                        "GIT_CONFIG_GLOBAL": str(home / "gitconfig"), "GIT_CONFIG_COUNT": "0", "GIT_CONFIG_PARAMETERS": ""}):
            # Started inside a repository whose own config, or an includeIf on it, would trust every folder.
            here = (self.root / "here").resolve()
            report.run(["git", "init", "-q", str(here)], env=self.env)
            report.run(["git", "-C", str(here), "config", "safe.directory", "*"], env=self.env)
            self.addCleanup(os.chdir, os.getcwd())
            os.chdir(here)
            (home / "all").write_text("[safe]\n\tdirectory = *\n")
            for config, why in (("", "dubious ownership"), ("[safe]\n\tdirectory = *\n\tdirectory =\n", "dubious ownership"),
                                ('[includeIf "gitdir:%s/"]\n\tpath = all\n' % here, "dubious ownership"), ("[safe\n", "bad config")):
                (home / "gitconfig").write_text(config)
                with tempfile.TemporaryDirectory(dir=self.root) as root, self.assertRaisesRegex(RuntimeError, why):
                    report.Replay(self.repo, self.base, root)
            (home / "gitconfig").write_text("[include]\n\tpath = trust\n")
            (home / "trust").write_text('[safe]\n\tdirectory = "%s"\n' % self.repo.resolve())
            with tempfile.TemporaryDirectory(dir=self.root) as root:
                r = report.Replay(self.repo, self.base, os.path.relpath(root))
                self.assertEqual(r.merge(self.base, self.old, self.tips[0], True)["state"], "clean")

    def test_failed_and_timed_out_merges_leave_nothing(self):
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            root = Path(tmp)
            r = report.Replay(self.repo, self.base, root)

            def torn(files, dest, commit):
                (dest / "docs").mkdir()
                (dest / "docs/plan.md").write_text("half\n")
                raise OSError("no space")
            with patch.object(r, "write", torn), self.assertRaises(OSError):
                r.merge(self.base, self.old, self.tips[0], True)
            self.assertFalse((root / "docs").exists())
            started, late = root / "started", root / "late"
            r.drivers = {"union": "touch started; sleep 3; touch late; exit 0"}
            r.limit, wait = 0, subprocess.Popen.communicate

            def expire(p, input=None, timeout=None):  # the merge's limit passes once its driver runs, whatever the load
                if "merge-tree" not in p.args:
                    return wait(p, input, timeout)
                end = time.monotonic() + 60
                while not started.exists() and time.monotonic() < end:
                    time.sleep(0.02)
                raise subprocess.TimeoutExpired(p.args, timeout)
            with patch.object(subprocess.Popen, "communicate", expire), self.assertRaises(subprocess.TimeoutExpired):
                r.merge(self.base, self.old, self.tips[0], True)
            self.assertTrue(started.exists(), "the driver never ran, so the case proves nothing")
            time.sleep(max(0, started.stat().st_mtime + 4 - time.time()))
            self.assertFalse(late.exists())
            self.assertFalse((root / "docs").exists())

    def test_terminated_report_leaves_no_scratch_and_no_driver(self):
        self.git("checkout", "-q", "--detach", self.base)
        driver = "modules/wharf/bin/list-merge"
        text = (self.repo / driver).read_text().replace("def main(argv):", "def main(argv):\n    if len(argv) < 2:\n        return 2\n"
                "    import pathlib, tempfile, time\n    tempfile.mkdtemp()\n    pathlib.Path(%r).write_text('')\n    time.sleep(3)\n    pathlib.Path(%r).write_text('')"
                % (str(self.root / "started"), str(self.root / "late")))
        self.write(driver, text)
        pinned = self.commit()
        scratch = self.root / "scratch"
        scratch.mkdir()
        p = subprocess.Popen([sys.executable, str(Path(__file__).parents[1] / "bin/landing-report"), "sample/repo", "--since", START,
                              "--until", END, "--repo", str(self.repo), "--main", pinned, "--pair", self.base, self.old, self.tips[0]],
                             env=dict(self.env, TMPDIR=str(scratch)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        started, end = self.root / "started", time.monotonic() + 60
        while not started.exists() and p.poll() is None and time.monotonic() < end:
            time.sleep(0.02)
        p.terminate()
        p.send_signal(signal.SIGHUP)  # a second ending signal must not cut the first one's cleanup short
        self.assertIn(p.wait(60), (-signal.SIGTERM, -signal.SIGHUP))
        self.assertTrue(started.exists(), "the driver never ran, so the case proves nothing")
        self.assertEqual(list(scratch.iterdir()), [], "a killed driver's temporary files count too")
        time.sleep(max(0, started.stat().st_mtime + 4 - time.time()))
        self.assertFalse((self.root / "late").exists())

    def test_signal_as_a_child_starts_leaves_nothing(self):
        start, sent = subprocess.Popen.__init__, []
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))
        signal.signal(signal.SIGINT, signal.default_int_handler)  # a background shell hands it down ignored
        children = {"init": lambda a: "init" in a, "env": lambda a: a[0] == "env", "merge-tree": lambda a: "merge-tree" in a,
                    "list-merge": lambda a: a[0].endswith("/list-merge"), "driver_line": lambda a: a[:2] == [sys.executable, "-c"]}
        for word, picks in children.items():
            def started(p, argv, *args, picks=picks, **kw):
                start(p, argv, *args, **kw)
                if not sent and picks(argv):
                    sent.append(argv)
                    os.kill(os.getpid(), signal.SIGINT)
            with self.subTest(word=word), tempfile.TemporaryDirectory(dir=self.root) as outer:
                sent.clear()
                with patch.object(subprocess.Popen, "__init__", started), patch.object(tempfile, "tempdir", outer), \
                        self.assertRaises(KeyboardInterrupt):
                    report.replay_pairs(self.repo, self.base, [(self.base, self.old, self.tips[0])])
                time.sleep(0.3)  # a child left alive would write the folder back
                self.assertEqual((len(sent), os.listdir(outer), report.ended), (1, [], []))
                self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)

    def test_driver_lines_keep_a_percent_path_and_name_a_load_failure(self):
        with tempfile.TemporaryDirectory(dir=self.root) as outer:
            for name in ("a%Lb", "a%%b"):
                root = Path(outer) / name
                root.mkdir()
                r = report.Replay(self.repo, self.base, root)
                self.assertEqual([r.merge(self.base, self.old, tip, True)["state"] for tip in self.tips],
                                 ["clean", "clean", "conflict", "clean", "clean"], name)
            self.git("checkout", "-q", "--detach", self.base)
            self.write("modules/wharf/bin/list-merge", "#!/usr/bin/env python3\nimport no_such_module\n")
            broken = self.commit()
            with tempfile.TemporaryDirectory(dir=outer) as root, self.assertRaisesRegex(RuntimeError, "no_such_module"):
                report.Replay(self.repo, broken, root)

    def test_snapshot_ignores_export_attributes_and_host_attributes(self):
        self.git("checkout", "-q", "--detach", self.base)
        self.write("docs/.gitattributes", "kept.md export-ignore\nstamp.md export-subst\n")
        self.write("docs/kept.md", "kept\n")
        self.write("docs/stamp.md", "$Format:%H$\n")
        tip = self.commit()
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, self.base, root)
            r.unpack(tip, "docs/", self.root / "out")
            self.assertEqual((self.root / "out/docs/kept.md").read_text(), "kept\n")
            self.assertEqual((self.root / "out/docs/stamp.md").read_text(), "$Format:%H$\n")
            with self.assertRaises(RuntimeError):  # git names no system attributes file to read
                r.git("var", "GIT_ATTR_SYSTEM")

    def test_partial_clone_is_never_fetched_into(self):
        aware = report.git_environment

        def unaware():  # git 2.43.0 upstream: GIT_NO_LAZY_FETCH means nothing to it
            env = aware()
            del env["GIT_NO_LAZY_FETCH"]
            return env
        self.git("config", "uploadpack.allowFilter", "true")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        partial = self.root / "partial"
        report.run(["git", "clone", "-q", "--no-checkout", "--filter=blob:none", self.repo.as_uri(), str(partial)], env=self.env)
        self.git("checkout", "-q", "--detach", self.base)
        self.write("new.txt", "later\n")
        absent = self.commit()
        store = sorted((partial / ".git/objects").rglob("*"))
        with patch.object(report, "git_environment", unaware), tempfile.TemporaryDirectory(dir=self.root) as root, \
                self.assertRaises(RuntimeError):
            report.Replay(partial, absent, root)
        self.assertEqual(sorted((partial / ".git/objects").rglob("*")), store)

    def test_quoted_store_full_oids_and_a_git_the_moved_home_stops(self):
        odd = self.root / "odd\x01\t\"\\clone"
        report.run(["git", "clone", "-q", "--bare", str(self.repo), str(odd)], env=self.env)
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(odd, self.base, root)
            self.assertEqual(r.merge(self.base, self.base, self.base)["state"], "clean")
            r.oid = 64  # a sha256 repository's ids, of which these would be short prefixes
            with self.assertRaisesRegex(ValueError, "full commit OIDs"):
                r.merge(self.base, self.old, self.tips[0])
        shims, home = self.root / "shims", self.root / "home"
        shims.mkdir()
        home.mkdir()
        (home / "ready").touch()
        (shims / "git").write_text('#!/bin/sh\n[ -f "$HOME"/ready ] || { echo no version set >&2; exit 126; }\nexec "%s" "$@"\n' % shutil.which("git"))
        (shims / "git").chmod(0o755)
        with patch.dict(os.environ, {"HOME": str(home), "PATH": str(shims) + os.pathsep + os.environ["PATH"]}), \
                tempfile.TemporaryDirectory(dir=self.root) as root, self.assertRaisesRegex(RuntimeError, "no version set"):
            report.Replay(self.repo, self.base, root)

    def test_missing_companion_is_unread_and_conflict_paths_name_given_commits(self):
        self.git("checkout", "-q", "--detach", self.base)
        self.write("e/z", "one\n")
        base = self.commit()
        (self.repo / "e/z").unlink()
        self.write("e/z/inner", "ours\n")
        old = self.commit()
        self.git("checkout", "-q", "--detach", base)
        self.write("e/z", "theirs\n")
        self.write("docs/companion.md", "only the tip has this\n")
        tip = self.commit()
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, self.base, root)
            plain, driven = r.merge(base, old, tip), r.merge(base, old, tip, True)
            self.assertEqual((plain["state"], plain["paths"]), ("conflict", ["e/z~" + tip]))
            self.assertEqual((driven["state"], driven["paths"]), ("conflict", plain["paths"]))
            self.assertEqual(r.git("show", driven["tree"] + ":" + driven["paths"][0]), b"theirs\n")
            self.assertTrue(r.built_on(base, old, tip, driven["paths"]), "old holds a folder there: the window made the file")
            self.assertFalse(r.built_on(old, base, tip, ["e/z~" + base]), "old holds that file: not the window's")
            oid = self.git("rev-parse", tip + ":docs/companion.md")
            (self.repo / ".git/objects" / oid[:2] / oid[2:]).unlink()
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, self.base, root)
            self.assertEqual(r.merge(base, old, tip)["state"], "conflict")
            with self.assertRaisesRegex(RuntimeError, "docs/ is unavailable"):
                r.merge(base, old, tip, True)

    def test_damaged_companion_and_missing_link_are_unread(self):
        self.git("checkout", "-q", "--detach", self.base)
        (self.repo / "docs/zz.md").write_bytes(random.Random(0).randbytes(200000))
        (self.repo / "docs/link.md").symlink_to("nowhere-" + "x" * 40)
        side = self.commit()
        for name, pair, damage in (("docs/zz.md", (self.base, self.old, side), True), ("docs/link.md", (self.base, side, self.tips[0]), False)):
            oid = self.git("rev-parse", side + ":" + name)
            loose = self.repo / ".git/objects" / oid[:2] / oid[2:]
            data = loose.read_bytes()
            loose.chmod(0o644)
            loose.write_bytes(data[:len(data) // 2]) if damage else loose.unlink()
            with self.subTest(name=name), tempfile.TemporaryDirectory(dir=self.root) as root:
                got = report.Replay(self.repo, self.base, root).verdict(*pair, drivers=True)
                self.assertEqual((got["state"], got["tree"]), ("unread", None))
                self.assertIn("docs/ is unavailable", got["reason"])
            loose.write_bytes(data)

    def test_unpack_refuses_crafted_paths_and_damaged_blobs(self):
        def put(kind, data):
            r = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-t", kind, "-w", "--literally", "--stdin"],
                               input=data, capture_output=True, env=self.env, check=True)
            return r.stdout.decode().strip()
        blob = put("blob", b"escaped\n")
        up = put("tree", b"100755 victim\0" + bytes.fromhex(blob))
        docs = put("tree", b"40000 ..\0" + bytes.fromhex(up))
        crafted = self.git("commit-tree", put("tree", b"40000 docs\0" + bytes.fromhex(docs)), "-m", "crafted")
        self.git("checkout", "-q", "--detach", self.base)
        (self.repo / "docs/zz.md").write_bytes(random.Random(0).randbytes(200000))
        damaged = self.commit()
        oid = self.git("rev-parse", damaged + ":docs/zz.md")
        loose = self.repo / ".git/objects" / oid[:2] / oid[2:]
        data = loose.read_bytes()
        loose.chmod(0o644)
        loose.write_bytes(data[:len(data) // 2])
        victim = self.root / "victim"
        victim.write_text("mine\n")
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, self.base, root)
            with self.assertRaisesRegex(RuntimeError, "invalid path in " + crafted):
                r.unpack(crafted, "docs/", self.root / "out")
            self.assertEqual(victim.read_text(), "mine\n")
            with self.assertRaises(RuntimeError):
                r.unpack(damaged, "docs/", self.root / "out2")

    def test_cli_records_unknown_goals_and_cleanup(self):
        args = ["landing-report", "sample/repo", "--since", START, "--until", END, "--repo", str(self.repo),
                "--main", self.base, "--pair", self.base, self.old, self.tips[0], "--json"]
        before = self.state()
        seen = {**{g: {"value": "unknown"} for g in ("G1", "G2", "G3", "G4")}, "limits": []}
        with patch.object(report, "observe", return_value=seen), patch.object(report.GitHub, "pulls", return_value=iter([])), \
                patch.object(sys, "argv", args), patch.object(tempfile, "tempdir", str(self.root)), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(report.main(), 0)
            data = json.loads(out.getvalue())
        self.assertEqual(data["replay"]["main"], self.base)
        self.assertEqual(data["replay"]["records"][0]["drivers"]["state"], "clean")
        self.assertEqual([data[g]["value"] for g in ("G1", "G2", "G3", "G4")], [None, None, "unknown", None])
        with patch.object(tempfile, "tempdir", str(self.root)), patch.object(report.Replay, "merge", side_effect=[
                RuntimeError("torn"), *[{"state": "clean", "tree": "t", "paths": []}] * 3]):
            records = report.replay_pairs(self.repo, self.base, [(self.base, self.old, t) for t in self.tips[:2]])["records"]
        self.assertEqual([(r["plain"]["state"], r["drivers"]["state"]) for r in records], [("unread", "clean"), ("clean", "clean")])
        self.assertFalse(list(self.root.glob("landing-replay-*")))
        self.assertEqual(self.state(), before)


class Patches(SourceRepo):
    def test_replaced_patches_and_required_contexts(self):
        head, file, lines = {}, "code", ["l%d" % n for n in range(9)]
        def tip(name, on, files):
            self.git("checkout", "-q", "--detach", on)
            for path, text in files.items():
                self.write(path, text)
            head[name] = self.commit()
        def body(top="", own=""):
            return top + "".join(line + "\n" for line in lines) + own
        tip("m1", self.base, {file: body(), ".github/main-protection.json": json.dumps({"required_status_checks": {
            "contexts": ["old"], "checks": [{"context": "c", "app_id": -1}, {"context": "d", "app_id": 5}]}})})
        tip("m2", head["m1"], {file: body("window\n"), "TODO.md": "# Items\n\n- [more] More\n"})
        tip("green", head["m1"], {file: body(own="own  x\n"), "TODO.md": "# Items\n\n- [own] Own\n", "a/CHANGELOG.md": "- mine\n"})
        tip("rebased", head["m2"], {file: body("window\n", "own  x\n"), "TODO.md": "# Items\n\n- [other] Other\n"})
        tip("spaced", head["m2"], {file: body("window\n", "own x\n")})
        # The head's own attributes would hide its text from a diff, so an edit would read as no change.
        tip("attributes", head["m2"], {file: body("window\n", "own x\n"), "a/.gitattributes": "* -diff\n"})
        tip("attributes2", head["m2"], {file: body("window\n", "own  x\n"), "a/.gitattributes": "* -diff\n"})
        tip("torn", head["m2"], {file: body("window\n", "torn\n")})
        tip("treeless", head["m2"], {file: body("window\n", "tree\n")})
        self.git("checkout", "-q", "--orphan", "alone")
        self.write(file, "alone\n")
        head["orphan"] = self.commit()
        for name in (head["torn"] + ":" + file, head["treeless"] + "^{tree}"):
            oid = self.git("rev-parse", name)
            (self.repo / ".git/objects" / oid[:2] / oid[2:]).unlink()
        self.git("config", "diff.noprefix", "true")
        self.git("config", "diff.ignoreSubmodules", "all")
        pairs = [("green", "rebased", "unchanged", None), ("green", "spaced", "changed", None), ("attributes", "attributes2", "changed", None),
                 ("green", "m1", "unknown", "no single fork from main"), ("green", "orphan", "unknown", "no single fork from main"),
                 ("green", "f" * 40, "unknown", "commit object unavailable"), ("green", "treeless", "unknown", "tree object unavailable"),
                 ("green", "torn", "unknown", "unread"), ("green", None, "unknown", "missing_endpoint")]
        rows = [{"id": n, "at": AT, "before": head[a], "after": head.get(b, b), "head": "green", "head_reasons": [], "patch": "unknown", "patch_reason": "not compared", "unread": None}
                for n, (a, b, _, _) in enumerate(pairs)] + [{"id": 99, "at": AT, "before": head["green"], "after": head["rebased"], "head": "unknown", "head_reasons": ["x"], "patch": None, "patch_reason": None, "unread": None}]
        seen = {"limits": [], "landings": 4, "base": "main", "pulls": [{"heads": {}, "mergeCommit": {"oid": head["m2"]}, "replacements": rows}] + [{"heads": {}, "replacements": []}] * 3}
        seen["G3"], before = report.replaced(seen["pulls"], {"c": None}), self.state()
        args = ["landing-report", "sample/repo", "--since", START, "--until", END, "--repo", str(self.repo), "--main", head["m2"], "--json"]
        for given, want in (([], {"old": None, "c": None, "d": 5}), (["--required", "mine"], {"mine": None})):
            with patch.object(report, "observe", return_value=seen) as call, patch.object(report.GitHub, "pulls", return_value=iter([])), \
                    patch.object(sys, "argv", args + given), contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(report.main(), 2)
            self.assertEqual(call.call_args.args[-1], want)
        data = json.loads(out.getvalue())
        self.assertEqual([(e["patch"], e["patch_reason"]) for e in data["pulls"][0]["replacements"]], [p[2:] for p in pairs] + [("unchanged", None)])
        g3 = data["G3"]
        self.assertEqual([g3[k] for k in ("replacements", "unchanged", "changed", "unknown_patch", "unknown_check", "not_green", "at_least", "value")],
                         [10, 1, 2, 6, 1, 0, 0.25, "unknown"])
        self.assertEqual((g3["unread"]["count"], "patch: " in err.getvalue()), (1, True))
        self.assertEqual(self.state(), before)
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            old = report.Replay(self.repo, self.base, root)
            self.assertEqual(old.required(), {})  # no protection file there
            report.compare(old, seen)  # the heads fork past this pin, so main's own commits would read as theirs
            self.assertEqual((seen["G3"]["unknown_patch_reasons"], seen["G3"]["changed"]), ({"not_on_main": 9}, 0))
        # A patch failure on an edge that already failed checks preserves both unread reasons on edge and G3.
        both_unread = {"id": 77, "at": AT, "before": head["green"], "after": head["torn"], "head": "unknown",
                       "head_reasons": ["unread"], "contexts": {}, "patch": None, "patch_reason": None,
                       "unread": "checks of green: gh: bad gateway (HTTP 502)"}
        seen2 = {"pulls": [{"heads": {}, "mergeCommit": {"oid": head["m2"]}, "replacements": [both_unread], "pushes": []}],
                 "G3": {"required": {"c": None}}}
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            report.compare(report.Replay(self.repo, head["m2"], root), seen2)
        self.assertEqual(both_unread["unread"], "checks of green: gh: bad gateway (HTTP 502)")
        self.assertTrue(both_unread["patch_unread"].startswith("patch: "))
        self.assertEqual(seen2["G3"]["unread"]["count"], 2)
        self.assertTrue(any(r.startswith("checks of ") for r in seen2["G3"]["unread"]["reasons"]))
        self.assertTrue(any(r.startswith("patch: ") for r in seen2["G3"]["unread"]["reasons"]))

    def test_a_replay_failure_is_not_named_as_g3s(self):
        seen = {"limits": [], "landings": 0, "base": "main", "pulls": [], "G3": report.replaced([], {})}
        args = ["landing-report", "sample/repo", "--since", START, "--until", END, "--repo", str(self.repo), "--main", self.base, "--pair", *["c" * 40] * 3, "--json"]
        with patch.object(report, "observe", return_value=seen), patch.object(report.GitHub, "pulls", return_value=iter([])), patch.object(sys, "argv", args), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(report.main(), 2)
        self.assertEqual(json.loads(out.getvalue())["G3"]["unread"], {"count": 0, "reasons": []})
        self.assertIn("commit object unavailable", err.getvalue())

    def test_fetch_missing_heads_into_scratch_and_refused_sha(self):
        # Set up a bare remote holding unreferenced commits that the local clone lacks, beside a SHA the remote refuses.
        remote = self.root / "remote.git"
        report.run(["git", "init", "--bare", "-q", str(remote)], env=self.env)
        report.run(["git", "-C", str(remote), "config", "uploadpack.allowAnySHA1InWant", "true"], env=self.env)
        work = self.root / "upstream-work"
        report.run(["git", "clone", "-q", str(self.repo), str(work)], env=self.env)
        for k, v in (("user.name", "fixture"), ("user.email", "fixture@example.test"), ("commit.gpgsign", "false")):
            report.run(["git", "-C", str(work), "config", k, v], env=self.env)
        def wgit(*a):
            return report.run(["git", "-C", str(work), *a], env=self.env).decode().strip()
        wgit("checkout", "-q", "--detach", self.base)
        (work / "code").write_text("base\n")
        wgit("add", "code")
        wgit("commit", "-qm", "m1")
        m1 = wgit("rev-parse", "HEAD")
        (work / "other").write_text("window\n")
        wgit("add", "other")
        wgit("commit", "-qm", "m2")
        m2 = wgit("rev-parse", "HEAD")
        wgit("push", "-q", str(remote), f"{m2}:refs/heads/main")
        # Clone only main (m2) into local `--repo` clone, then create unreferenced replaced heads on remote alone.
        clone = self.root / "local-clone"
        report.run(["git", "clone", "-q", str(remote), str(clone)], env=self.env)
        for k, v in (("maintenance.auto", "false"), ("gc.auto", "0")):
            report.run(["git", "-C", str(clone), "config", k, v], env=self.env)
        # Re-point origin to a bogus URL rewritten by caller's GIT_CONFIG_* to prove fetch uses caller settings, not Replay.env.
        report.run(["git", "-C", str(clone), "config", "remote.origin.url", "https://example.test/sample/repo.git"], env=self.env)
        def make_head(on, content, ref):
            wgit("checkout", "-q", "--detach", on)
            (work / "feat").write_text(content)
            wgit("add", "feat")
            wgit("commit", "-qm", ref)
            sha = wgit("rev-parse", "HEAD")
            wgit("push", "-q", str(remote), f"{sha}:refs/heads/{ref}")
            report.run(["git", "-C", str(remote), "update-ref", "-d", f"refs/heads/{ref}"], env=self.env)
            return sha
        h_before = make_head(m1, "same\n", "tmp-b")
        h_same = make_head(m2, "same\n", "tmp-s")
        h_changed = make_head(m2, "different\n", "tmp-c")
        refused_sha = "f" * 40
        clone_state = lambda: {str(p.relative_to(clone)): hashlib.sha256(p.read_bytes()).hexdigest() for p in clone.rglob("*") if p.is_file()}
        before = clone_state()
        # Verify the local clone lacks all three replaced heads before compare.
        for sha in (h_before, h_same, h_changed):
            with self.assertRaises(RuntimeError):
                report.run(["git", "-C", str(clone), "cat-file", "-e", sha], env=self.env)
        t0 = "2025-12-31T00:00:00Z"
        mk_act = lambda a, b, c: {a: [{"id": 1, "activity_type": "branch_creation", "side": "after", "timestamp": t0},
                                      {"id": 2, "activity_type": "push", "side": "before", "timestamp": AT}],
                                  b: [{"id": 2, "activity_type": "push", "side": "after", "timestamp": AT},
                                      {"id": 3, "activity_type": "push", "side": "before", "timestamp": AT}],
                                  c: [{"id": 3, "activity_type": "push", "side": "after", "timestamp": AT}]}
        e_unchanged = {"id": 2, "at": AT, "before": h_before, "after": h_same, "head": "green", "head_reasons": [],
                       "contexts": {}, "patch": "unknown", "patch_reason": "not compared", "unread": None}
        e_changed_unk_check = {"id": 3, "at": AT, "before": h_same, "after": h_changed, "head": "unknown", "head_reasons": ["missing_context"],
                               "contexts": {}, "patch": None, "patch_reason": None, "unread": None}
        e_refused_maybe = {"id": 4, "at": AT, "before": refused_sha, "after": h_same, "head": "unknown", "head_reasons": ["missing_context"],
                           "contexts": {}, "patch": None, "patch_reason": None, "unread": None}
        e_refused_never = {"id": 5, "at": AT, "before": refused_sha, "after": h_same, "head": "not_green", "head_reasons": [],
                           "contexts": {}, "patch": None, "patch_reason": None, "unread": None}
        p1 = {"number": 1, "createdAt": PR["createdAt"], "headRefOid": h_changed, "isCrossRepository": False,
              "mergeCommit": {"oid": m2}, "heads": mk_act(h_before, h_same, h_changed),
              "replacements": [], "pushes": [e_unchanged, e_changed_unk_check]}
        p2 = {"number": 2, "createdAt": PR["createdAt"], "headRefOid": h_same, "isCrossRepository": False,
              "mergeCommit": {"oid": m2},
              "heads": {refused_sha: [{"id": 1, "activity_type": "branch_creation", "side": "after", "timestamp": t0},
                                      {"id": 4, "activity_type": "push", "side": "before", "timestamp": AT}],
                        h_same: [{"id": 4, "activity_type": "push", "side": "after", "timestamp": AT}]},
              "replacements": [], "pushes": [e_refused_maybe, e_refused_never]}
        seen = {"pulls": [p1, p2], "G3": {"required": {"c": None}}}
        caller_cfg = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{remote.as_uri()}.insteadOf",
                      "GIT_CONFIG_VALUE_0": "https://example.test/sample/repo.git",
                      "GIT_COMMON_DIR": str(clone / ".git"), "GIT_NAMESPACE": "other",
                      "GIT_SHALLOW_FILE": str(clone / "shallow"), "GIT_QUARANTINE_PATH": str(clone / ".git/objects"),
                      "GIT_TRACE": str(clone / "trace.log"), "GIT_TRACE2_EVENT": str(clone / "trace2.log")}
        with patch.dict(os.environ, caller_cfg), tempfile.TemporaryDirectory(dir=self.root) as root:
            replay = report.Replay(clone, m2, root)
            report.compare(replay, seen)
        g3 = seen["G3"]
        self.assertEqual((e_unchanged["patch"], e_changed_unk_check["patch"]), ("unchanged", "changed"))
        self.assertEqual((e_refused_maybe["patch"], e_refused_maybe["patch_reason"]), ("unknown", "commit object unavailable"))
        # p1: e_unchanged in both low & high; e_changed_unk_check proven changed -> in neither!
        # p2: e_refused_maybe in high alone; e_refused_never never green -> in neither!
        self.assertEqual((g3["low_count"], g3["high_count"], g3["low"], g3["high"], g3["value"],
                          g3["fetched_heads"], g3["refused_heads"], g3["unread"]),
                         (1, 2, 0.5, 1.0, "missed", 3, 1, {"count": 0, "reasons": []}))
        # Source clone is byte-for-byte untouched (no pack or trace written) and still lacks the fetched heads.
        self.assertEqual(clone_state(), before)
        self.assertFalse((clone / "trace.log").exists())
        self.assertFalse((clone / "trace2.log").exists())
        with self.assertRaises(RuntimeError):
            report.run(["git", "-C", str(clone), "cat-file", "-e", h_before], env=self.env)
        # Bisect path when a remote refuses without naming the SHA, and transport failure stops without leaking URL.
        real_bounded = report.bounded
        def nameless_refusal(argv, limit, **kw):
            if "fetch" in argv and refused_sha in argv:
                return subprocess.CompletedProcess(argv, 128, b"", b"fatal: upload-pack: not our ref\n")
            return real_bounded(argv, limit, **kw)
        with patch.dict(os.environ, caller_cfg), patch.object(report, "bounded", side_effect=nameless_refusal), \
                tempfile.TemporaryDirectory(dir=self.root) as root:
            got = report.Replay(clone, m2, root).fetch([h_before, refused_sha, h_same])
        self.assertEqual((got[0], got[1], got[2]), (2, {refused_sha}, None))
        down_url = "https://" + "acct-a" + "@" + "example.test/down-remote.git"
        report.run(["git", "-C", str(clone), "config", "remote.origin.url", down_url], env=self.env)
        down_calls = []
        def down_fetch(argv, limit, **kw):
            if "fetch" in argv:
                down_calls.append(argv)
                return subprocess.CompletedProcess(argv, 128, b"", f"fatal: unable to access '{down_url}': Connection refused\n".encode())
            return real_bounded(argv, limit, **kw)
        with patch.object(report, "bounded", side_effect=down_fetch), tempfile.TemporaryDirectory(dir=self.root) as root:
            fetched, refused, err = report.Replay(clone, m2, root).fetch([h_before, h_same])
        self.assertEqual((fetched, refused, len(down_calls)), (0, set(), 1))
        self.assertIn("fetch of missing heads failed", err)
        self.assertNotIn("acct-a", err)
        self.assertNotIn("down-remote", err)


class Measures(SourceRepo):
    """Twenty quiet landings, then five an hour holds: list (B), real (C), built on the window (D), clean (A, E)."""
    DAY = ("2026-01-02T00:00:00Z", "2026-01-02T23:00:00Z")

    @classmethod
    def setUpClass(cls):
        cls.built = cls("build")  # one history for every case: they only add commits to it
        cls.addClassCleanup(cls.built.doCleanups)
        cls.built.build()

    def setUp(self):
        vars(self).update({k: v for k, v in vars(self.built).items() if not k.startswith("_")})

    def build(self):
        super().setUp()
        self.git("checkout", "-q", "--detach", self.old)
        self.stamp, self.pulls = 1767000000, []
        for n in range(20):
            self.land("2026-01-01T%02d:00:00Z" % n, {"quiet/%d" % n: "quiet\n"})
        todo, code = "# Items\n\n%s- [seed] Seed\n", self.paths[2]
        self.a = self.land("2026-01-02T12:00:00Z", {"TODO.md": todo % "- [a] A\n", code: "one\n", "fixture-made.txt": "made\n"})
        self.b = self.land("2026-01-02T12:10:00Z", {"TODO.md": todo % "- [b] B\n- [a] A\n"}, fork=self.a["on"])
        self.c = self.land("2026-01-02T12:20:00Z", {code: "two\n"})
        self.d = self.land("2026-01-02T12:30:00Z", {"fixture-made.txt": "edited\n"}, {"fixture-other.txt": "more\n"})
        self.e = self.land("2026-01-02T12:40:00Z", {"fixture-clean.txt": "clean\n"}, fork="f" * 40)
        self.main = self.git("rev-parse", "HEAD")
        (self.root / "shared").mkdir()
        self.replay = report.Replay(self.repo, self.main, self.root / "shared")
        self.replay.merge = functools.lru_cache(None)(self.replay.merge)  # full commit ids: the verdict never changes

    def land(self, when, *commits, fork=None):
        on, own = self.git("rev-parse", "HEAD"), []
        for files in commits:
            for name, text in files.items():
                if text is None:
                    (self.repo / name).unlink()
                    with contextlib.suppress(OSError):  # a file may take the emptied folder's name
                        (self.repo / name).parent.rmdir()
                else:
                    self.write(name, text)
            self.stamp += 60
            self.git("add", ".")
            self.git("commit", "-qm", "fixture", "--date", "%d +0100" % self.stamp)
            own.append(report.dt.datetime.fromtimestamp(self.stamp, report.dt.timezone.utc).isoformat().replace("+00:00", "Z"))
        pull = {"number": len(self.pulls) + 1, "mergedAt": when, "mergeCommit": {"oid": self.git("rev-parse", "HEAD")},
                "commits": {"totalCount": len(commits)}, "last": {"nodes": [{"commit": {"authoredDate": own[-1]}}]},
                "first": {"nodes": [{"commit": {"authoredDate": own[0], "parents": {"nodes": [{"oid": fork or on}]}}}]}}
        self.pulls.append(pull)
        return dict(pull, on=on)

    def measure(self, *changed, window=DAY):
        """The report with some pulls replaced by number, newest listed first: no order is taken from the list."""
        pulls = {p["number"]: p for p in (*self.pulls, *changed)}
        return report.measure(self.replay, list(reversed(pulls.values())), *window)

    def counts(self, out, kind="plain"):
        return {int(k): (v[kind]["count"], v[kind]["judged"], v[kind]["unknown"]) for k, v in out["replayed"]["by_k"].items()}

    def test_hand_counted_rates_and_source_unchanged(self):
        before = self.state()
        out = report.measured(self.repo, self.main, self.pulls, *self.DAY)
        self.assertEqual(out, self.measure())
        self.assertEqual(self.counts(out), {1: (1, 5, 0), 2: (2, 5, 0), 5: (3, 5, 0), 10: (3, 5, 0), 20: (3, 5, 0)})
        self.assertEqual(self.counts(out, "drivers"), {1: (0, 5, 0), 2: (1, 5, 0), 5: (1, 5, 0), 10: (1, 5, 0), 20: (1, 5, 0)})
        self.assertEqual([v["drivers"]["built_on_window"] for v in out["replayed"]["by_k"].values()], [0, 0, 1, 1, 1])
        self.assertEqual([(out[g]["k"], out[g]["value"], out[g]["total"]) for g in ("G1", "G2", "G4")], [(5, 60, 5), (20, 60, 5), (2, 20, 5)])
        self.assertEqual({k: out["window"][k] for k in ("median", "max", "judged", "unknown")}, {"median": 2, "max": 4, "judged": 5, "unknown": 0})
        self.assertEqual({k: out["lag"][k] for k in ("median", "max", "judged", "unknown")}, {"median": 0, "max": 1, "judged": 4, "unknown": 1})
        # No landing here touches a module or a path one names: the judge reads all five at each k and never fires.
        self.assertEqual({k: self.retested(out, k) for k in ("1", "5")}, {"1": {"clean": (0, 4), "other-lists": (0, 1)}, "5": {
            "clean": (0, 2), "other-lists": (0, 1), "real": (0, 2)}})
        self.assertEqual((out["tier2_paths"]["paths"], out["retest_triggers"]["paths"]), ([{"path": self.paths[2], "landings": 1}], []))
        self.assertEqual(self.state(), before)

    def test_lag_counts_main_commits(self):
        fork = self.git("rev-parse", self.a["on"] + "^")
        late = dict(self.d, first={"nodes": [{"commit": dict(self.d["first"]["nodes"][0]["commit"], parents={"nodes": [{"oid": fork}]})}]})
        self.assertEqual((self.measure(late)["lag"]["max"]), 4)

    def test_empty_window_and_week_k_zero(self):
        out = self.measure(window=(END, END))
        for goal in ("G1", "G2", "G4"):
            self.assertEqual((out[goal]["value"], out[goal]["judged"], out[goal]["total"]), (None, 0, 0))
        self.assertEqual((out["G4"]["k"], out["lag"]["median"]), (None, None))
        self.assertEqual((out["tier2_paths"]["k"], out["tier2_paths"]["paths"], out["retest_by_state"]["5"]["real"]["value"]), (None, None, None))
        out = self.measure(window=(self.a["mergedAt"], self.a["mergedAt"]))
        self.assertEqual({k: out["G4"][k] for k in ("k", "value", "judged")}, {"k": 0, "value": 0, "judged": 1})

    def test_missing_landing_keeps_its_place_and_the_total(self):
        out = self.measure(dict(self.b, mergeCommit=None))
        self.assertEqual(self.counts(out), {1: (0, 3, 2), 2: (0, 2, 3), 5: (0, 1, 4), 10: (0, 1, 4), 20: (0, 1, 4)})
        self.assertEqual(out["replayed"]["by_k"]["5"]["unknown_reasons"], {"not_on_main": 1, "unplaced_landing_in_window": 3})
        self.assertEqual((out["G1"]["value"], out["G1"]["total"], out["window"]["unknown"]), (0, 5, 0))
        # Tied with the missing one, A's own place is unproved too: neither its window nor any k is known.
        out = self.measure(dict(self.b, mergeCommit=None, mergedAt=self.a["mergedAt"]))
        self.assertEqual((self.counts(out)[1], out["window"]["unknown"]), ((0, 2, 3), 2))

    def test_equal_times_take_mains_order(self):
        want = self.measure()
        tied = self.measure(*(dict(p, mergedAt=self.a["mergedAt"]) for p in (self.b, self.c, self.d, self.e)))
        self.assertEqual(self.counts(tied), self.counts(want))
        self.assertEqual(tied["window"], want["window"])

    def test_unproved_ranges(self):
        def ends(p, first, last):
            return dict(p, first={"nodes": [{"commit": dict(p["first"]["nodes"][0]["commit"], authoredDate=first)}]},
                        last={"nodes": [{"commit": {"authoredDate": last}}]})
        b, c = (p["last"]["nodes"][0]["commit"]["authoredDate"] for p in (self.b, self.c))
        for name, pull in {"dropped commit": dict(self.c, commits={"totalCount": 2}), "squash": ends(self.c, b, c),
                           "another landing inside": ends(dict(self.c, commits={"totalCount": 2}), b, c)}.items():
            with self.subTest(name):
                out = self.measure(pull)
                # C itself, then whoever's k-th landing back is C; the content between stays known.
                self.assertEqual(out["replayed"]["by_k"]["1"]["unknown_reasons"], {"unproved_range": 1, "unproved_predecessor": 1})
                self.assertEqual(self.counts(out)[5], (2, 4, 1))
        out = self.measure(dict(self.c, mergeCommit=self.b["mergeCommit"]))  # two PRs, one landing commit
        self.assertEqual(out["replayed"]["by_k"]["1"]["unknown_reasons"]["not_on_main"], 2)
        self.git("checkout", "-q", "--detach", self.c["on"])
        self.write("side.txt", "side\n")
        side = self.commit()
        self.git("checkout", "-q", "--detach", self.main)
        self.git("merge", "-q", "--no-ff", "-m", "merge", side)
        merged, when = self.git("rev-parse", "HEAD"), self.git("log", "-1", "--format=%aI")
        out = report.measured(self.repo, merged, [*self.pulls[:-1], ends(dict(self.e, mergeCommit={"oid": merged}), when, when)],
                              *(self.e["mergedAt"],) * 2)
        self.assertEqual(out["replayed"]["by_k"]["1"]["unknown_reasons"], {"unproved_range": 1})

    def test_short_history(self):
        self.pulls = self.pulls[1:]
        out = self.measure()
        self.assertEqual((self.counts(out)[20], out["replayed"]["by_k"]["20"]["unknown_reasons"]), ((3, 4, 1), {"short_history": 1}))

    def test_unread_replay_is_unknown_and_exits_2_with_the_report(self):
        real, api = report.Replay.merge, report.GitHub("sample/repo")
        def torn(replay, base, old, tip, **kw):
            if tip == self.c["mergeCommit"]["oid"] and kw.get("drivers"):
                raise RuntimeError("torn")
            return real(replay, base, old, tip, **kw)
        args = ["landing-report", api.slug, "--since", self.DAY[0], "--until", self.DAY[1], "--repo", str(self.repo), "--main", self.main]
        for merge, code in ((torn, 2), (real, 0)):
            for flag in (["--json"], []):
                with patch.object(report.Replay, "merge", merge), patch.object(report.GitHub, "pulls", return_value=iter(self.pulls)), \
                        patch.object(report, "observe", return_value={"limits": [], "landings": 5, "base": "main"}), patch.object(sys, "argv", args + flag), \
                        contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(report.main(), code)
                self.assertEqual("report: torn" in err.getvalue(), code == 2, err.getvalue())
                self.assertIn("conditional on the judged landings", out.getvalue())
                if flag:
                    by_k = json.loads(out.getvalue())["replayed"]["by_k"]["5"]
                    self.assertEqual((by_k["plain"]["count"], by_k["plain"]["unknown"]), (3, 0))
                    self.assertEqual((by_k["drivers"]["judged"], by_k["drivers"]["unknown"]), (4, 1) if code else (5, 0))

    def test_shallow_clone_keeps_the_observations(self):
        shallow = self.root / "shallow"
        report.run(["git", "clone", "-q", "--bare", "--depth", "3", self.repo.as_uri(), str(shallow)], env=self.env)
        args = ["landing-report", "sample/repo", "--since", self.DAY[0], "--until", self.DAY[1], "--repo", str(shallow), "--main", "HEAD", "--json"]
        with patch.object(report.GitHub, "pulls", return_value=iter(self.pulls)), patch.object(sys, "argv", args), \
                patch.object(report, "observe", return_value={"limits": [], "landings": 5}), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(report.main(), 2)
        data = json.loads(out.getvalue())
        self.assertEqual(data["landings"], 5)
        self.assertEqual({data[key]["value"] for key in ("G1", "G2", "G4", "lag", "window", "replayed", "retest_by_state",
                                                         "retest_triggers", "retest_unread", "tier2_paths")}, {"unknown"})
        self.assertIn("no landing could be measured", err.getvalue())

    def test_a_date_that_does_not_read_costs_no_observation(self):
        first = self.pulls[0]["first"]["nodes"][0]["commit"]
        pulls = [dict(self.pulls[0], first={"nodes": [{"commit": dict(first, authoredDate="garbage")}]}), *self.pulls[1:]]
        args = ["landing-report", "sample/repo", "--since", self.DAY[0], "--until", self.DAY[1], "--repo", str(self.repo), "--main", self.main, "--json"]
        with patch.object(report.GitHub, "pulls", return_value=iter(pulls)), patch.object(sys, "argv", args), \
                patch.object(report, "observe", return_value={"limits": [], "landings": 5}), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(report.main(), 2)
        self.assertEqual((json.loads(out.getvalue())["landings"], json.loads(out.getvalue())["G1"]["value"]), (5, "unknown"))

    def test_the_hour_includes_its_first_second(self):
        for when, count in (("2026-01-02T11:10:00Z", 1), ("2026-01-02T11:09:59Z", 0)):
            out = self.measure(dict(self.a, mergedAt=when), window=(self.b["mergedAt"],) * 2)
            self.assertEqual(out["window"]["median"], count)

    def test_conflicts_nobody_reads_and_renamed_window_files(self):
        self.pulls = list(self.pulls)
        self.git("checkout", "-q", "--detach", self.main)
        listed = report.SET_MERGED
        for n, files in enumerate(({listed: "seed\n", "b/1": "first\n", "c/2": "second\n"}, {listed: "seed\na\n"}, {listed: "seed\na\nb\n"},
                                   {"b/1": None, "c/2": None, "a/1": "first\n", "a/2": "second\n"}, {"a/3": "third\n"},
                                   {"fresh.txt": "fresh\n"}, {"fresh.txt": None, "moved.txt": "fresh\n"})):
            self.land("2026-01-03T12:%02d:00Z" % n, files)
        out = report.measured(self.repo, self.git("rev-parse", "HEAD"), self.pulls, "2026-01-03T12:00:00Z", "2026-01-03T12:06:00Z")
        # One landing back: the list twice, the split directory rename, the renamed file the window made.
        self.assertEqual((self.counts(out)[1], self.counts(out, "drivers")[1]), ((4, 7, 0), (0, 7, 0)))
        self.assertEqual(out["replayed"]["by_k"]["1"]["drivers"]["built_on_window"], 1)

    def test_forward_regions(self):
        rows = {}
        for name, text in (("old", "s\n\nt\n"), ("base", "s\nwindow\n\nt\n"), ("edits", "s\nedited\n\nt\n"), ("indents", "s\n  window\n\nt\n"),
                           ("beside", "s\nwindow\nown\n\nt\n"), ("shared", "own\nedited\n\nt\n")):
            self.git("checkout", "-q", "--detach", rows.get("base", self.main))
            self.write("fixture-note.txt", text)
            rows[name] = self.commit()
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, self.main, root)
            for name, built in (("edits", True), ("indents", True), ("beside", False), ("shared", False)):
                self.assertEqual(r.merge(rows["base"], rows["old"], rows[name], True)["paths"], ["fixture-note.txt"], name)
                self.assertEqual(r.built_on(rows["base"], rows["old"], rows[name], ["fixture-note.txt"]), built, name)
            self.assertFalse(r.built_on(rows["base"], rows["old"], rows["edits"], []))

    def last(self, *landed):
        """The report of the last landing alone."""
        self.pulls = list(self.built.pulls)
        self.git("checkout", "-q", "--detach", self.main)
        for n, files in enumerate(landed):
            last = self.land("2026-01-04T%02d:00:00Z" % n, files)  # an hour apart: the week's k is 1
        return report.measured(self.repo, self.git("rev-parse", "HEAD"), self.pulls, *(last["mergedAt"],) * 2)

    def retested(self, out, k="1"):
        """Fired and total, for each state that holds a landing; the split must sum to the plain replays."""
        rows, plain = out["retest_by_state"][k], out["replayed"]["by_k"][k]["plain"]
        self.assertEqual((sum(r["total"] for r in rows.values()), rows["clean"]["total"]), (plain["judged"], plain["judged"] - plain["count"]))
        return {state: (r["count"], r["total"]) for state, r in rows.items() if r["total"]}

    def triggers(self, out):
        return {row["path"]: (row["why"].split()[0], row["by_k"].get("1")) for row in out["retest_triggers"]["paths"]}

    def test_named_triggers_outlive_a_same_module_reason(self):
        code, named = "modules/sample/code.py", "z-checks.sh"
        was = {code: "a\n" * 9, named: "0\n", "unnamed.sh": "0\n", "modules/sample/readme.txt": "runs " + named + "\n"}
        for window, first in (({named: "1\n", "unnamed.sh": "1\n"}, named), ({named: "1\n", code: "b\n" + "a\n" * 8}, code)):
            with self.subTest(first):
                out = self.last(was, window, {code: window.get(code, was[code]) + "own\n"})
                self.assertEqual((self.retested(out), self.triggers(out)), ({"clean": (1, 1)}, {named: ("a", 1)}))
                self.assertEqual(out["retest_triggers"]["landings"]["1"]["count"], 1)
                old, on = self.git("rev-parse", "HEAD~2"), self.git("rev-parse", "HEAD~1")
                with tempfile.TemporaryDirectory(dir=self.root) as root:
                    r = report.Replay(self.repo, "HEAD", root)
                    r.load_judge()
                    self.assertEqual(r.judge["base_overlap"](None, old, on, {code})[0], first)  # the judge itself stops there

    def test_eleven_triggers_and_only_ten_leaders(self):
        names = ["docs/named%02d.txt" % n for n in range(11)]
        out = self.last({**dict.fromkeys(names, "s\n\nt\n"), "modules/sample/list": "\n".join(names)},
                        dict.fromkeys(names, "s\nwindow\n\nt\n"), dict.fromkeys(names, "s\nwindow\nown\n\nt\n"))
        self.assertEqual((self.retested(out), self.triggers(out)), ({"real": (1, 1)}, dict.fromkeys(names, ("a", 1))))
        self.assertEqual({k: v for k, v in out["tier2_paths"].items() if k in out["G4"]}, out["G4"])
        self.assertEqual((out["G4"]["k"], out["G4"]["count"], out["tier2_paths"]["distinct"]), (1, 1, 11))
        self.assertEqual(out["tier2_paths"]["paths"], [{"path": name, "landings": 1} for name in names[:10]])

    def test_states_of_the_split(self):
        log, traps, ci = "modules/sample/CHANGELOG.md", "docs/traps/traps-more.md", ".github/workflows/check.yml"
        text = "# T\n\n%s- [seed] seed\n"
        was = {**dict.fromkeys((log, "TODO.md", traps), text % ""), ci: "0\n", "modules/sample/code.py": "0\n", "b/1": "first\n", "c/2": "second\n"}
        for state, files in (("changelog-only", (log,)), ("other-lists", (log, "TODO.md", traps)), ("real", (log, "fixture-note.txt")), ("clean", ())):
            with self.subTest(state):
                out = self.last({**was, "fixture-note.txt": text % ""}, {**dict.fromkeys(files, text % "- [w] w\n"), ci: "1\n"},
                                {**dict.fromkeys(files, text % "- [w] w\n- [o] o\n"), "modules/sample/code.py": "1\n"})
                self.assertEqual((self.retested(out), self.triggers(out)), ({state: (1, 1)}, {ci: ("CI", 1)}))
        # A split directory rename names no path: no list settles it, and nobody reads it either.
        out = self.last(was, {"b/1": None, "c/2": None, "a/1": "first\n", "a/2": "second\n"}, {"a/3": "third\n"})
        self.assertEqual((self.retested(out), out["tier2_paths"]["paths"]), ({"real": (0, 1)}, []))
        # Beside a CHANGELOG conflict it is real still: that merge stays stuck with the CHANGELOG settled.
        out = self.last(was, {"b/1": None, "c/2": None, "a/1": "first\n", "a/2": "second\n", log: text % "- [w] w\n"},
                        {"a/3": "third\n", log: text % "- [w] w\n- [o] o\n"})
        self.assertEqual(self.retested(out), {"real": (0, 1)})
        # So are git's other two that list no path. The replay goes back over the window, so there its moves run the other way.
        held = {"f/%d" % n: "%d\n" % n * 8 for n in (1, 2, 4, 5)}
        for shape, homes, made in (("collision", "ddee", ("d/3", "e/3")), ("in the way", "gggg", ("g/3", "f/3"))):
            with self.subTest(shape):
                moved = {home + name[1:]: data for home, (name, data) in zip(homes, held.items())}
                out = self.last({**held, log: text % ""}, {**dict.fromkeys(held), **moved, log: text % "- [w] w\n"},
                                {**{name: name * 8 for name in made}, log: text % "- [w] w\n- [o] o\n"})
                self.assertEqual(self.retested(out), {"real": (0, 1)})

    def test_a_file_where_a_folder_stood_leads_by_its_own_name(self):
        out = self.last({"p/q": "q\n", "p2": "0\n"}, {"p/q": "window\n"}, {"p/q": None, "p": "made\n"})
        self.assertEqual({row["path"] for row in out["tier2_paths"]["paths"]}, {"p", "p/q"})

    def test_the_judge_is_pinned_mains_own(self):
        tool, landed = "modules/wharf/libexec/pr", ({"modules/sample/code.py": "0\n"}, {"modules/sample/a": "a\n"}, {"modules/sample/b": "b\n"})
        real = (self.repo / tool).read_text()
        self.addCleanup(self.git, "checkout", "-qf", "--detach", self.main)
        self.last(*landed)
        self.write(tool, "raise SystemExit('the working copy must never run')\n")
        out = report.measured(self.repo, "HEAD", self.pulls, *(self.pulls[-1]["mergedAt"],) * 2)
        self.assertEqual(self.retested(out), {"clean": (1, 1)})
        self.write(tool, real)
        for change, want in ((("    if f_old == f_new:\n        return None\n    theirs_all", "    return None\n    theirs_all"), "never"),
                             (("def base_overlap(", "def base_overlap_gone("), "gone")):
            out = self.last(*landed[:2], {**landed[2], tool: real.replace(*change)})
            if want == "never":
                self.assertEqual(self.retested(out), {"clean": (0, 1)})
            else:
                self.assertIn("base_overlap", out["retest_by_state"]["reason"])
                self.assertEqual((out["retest_triggers"]["value"], out["G1"]["judged"], out["replayed"]["unread"], len(out["retest_unread"]["reasons"])),
                                 ("unknown", 1, 0, 1))

    def test_a_path_inside_a_longer_one_answers_as_the_pinned_grep(self):
        source = ast.parse((self.repo / "modules/wharf/libexec/pr").read_bytes())
        pinned = {name: getattr(report, name, None) or __import__(name) for name in ("os", "shutil", "subprocess", "tempfile")}
        exec(compile(ast.Module([n for n in source.body if getattr(n, "name", "") == "named_by_modules"], []), "pr", "exec"), pinned)
        asked = ["in/zq-one.md", "zq-one.md", "zq-two.md", "in/zq-two.md", "zq-no.md", "odd\nname", "caf\u00e9.md"]
        self.git("checkout", "-q", "--detach", self.main)
        revs = []
        for text in ("see in/zq-one.md, in/zq-two.md and zq-two.md\nodd\nname", "zq-one.md and caf\u00e9.md\n", "in/zq-one.md\n"):  # the third drops what the second held
            self.write("modules/sample/names", text)
            revs.append(self.commit())
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, self.main, root)
            for rev, want in zip((*revs, revs[1]), ({"in/zq-one.md", "in/zq-two.md", "zq-two.md"}, {"zq-one.md", "caf\u00e9.md"}, {"in/zq-one.md"}, {"zq-one.md", "caf\u00e9.md"})):
                self.assertEqual(set(r.named(None, [rev], asked)), want)
                self.assertEqual(pinned["named_by_modules"](str(self.repo), [rev], asked), sorted(want))

    def test_an_unread_retest_costs_its_landing_alone(self):
        real, api = report.Replay.retest, report.GitHub("sample/repo")
        def torn(replay, on, old, tip):
            if tip == self.c["mergeCommit"]["oid"]:
                raise KeyError("torn")
            return real(replay, on, old, tip)
        args = ["landing-report", api.slug, "--since", self.DAY[0], "--until", self.DAY[1], "--repo", str(self.repo), "--main", self.main, "--json"]
        with patch.object(report.Replay, "retest", torn), patch.object(report.GitHub, "pulls", return_value=iter(self.pulls)), \
                patch.object(report, "observe", return_value={"limits": [], "landings": 5, "base": "main"}), patch.object(sys, "argv", args), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(report.main(), 2)
        data = json.loads(out.getvalue())
        self.assertIn("re-test: KeyError: 'torn'", err.getvalue())
        self.assertEqual({k: data["retest_by_state"]["5"]["real"][k] for k in ("judged", "unknown", "total")}, {"judged": 1, "unknown": 1, "total": 2})
        self.assertEqual({k: data["retest_triggers"]["landings"]["5"][k] for k in ("judged", "unknown", "total")}, {"judged": 4, "unknown": 1, "total": 5})
        self.assertEqual((data["G1"]["judged"], data["G4"]["judged"], data["replayed"]["unread"], data["retest_unread"]["count"]), (5, 5, 0, 5))

    def test_a_list_rule_that_raises_costs_its_landing_alone(self):
        tool = "modules/wharf/libexec/pr"
        real = (self.repo / tool).read_text()
        broken = real.replace("    return os.path.basename(path) in LIST_FILES or path in LIST_PATHS", "    return fnmatch.fnmatch(path, 'x') or path in LIST_PATHS")
        self.assertNotEqual(broken, real)
        out = self.last({"TODO.md": "# T\n\n- [s] s\n", tool: broken}, {"TODO.md": "# T\n\n- [w] w\n- [s] s\n"},
                        {"TODO.md": "# T\n\n- [w] w\n- [o] o\n- [s] s\n"})
        self.assertEqual({k: v["total"] for k, v in out["retest_by_state"]["1"].items() if v["total"]}, {"unsplit": 1})
        self.assertEqual((out["G1"]["judged"], out["retest_triggers"]["landings"]["1"]["unknown"]), (1, 1))
        self.assertIn("NameError", out["retest_unread"]["reasons"][0])

    def test_a_patchs_own_ci_path_and_an_unread_module(self):
        out = self.last({"modules/sample/code.py": "0\n"}, {"modules/sample/code.py": "1\n"}, {".github/workflows/own.yml": "0\n"})
        self.assertEqual((self.retested(out), self.triggers(out)), ({"clean": (1, 1)}, {".github/workflows/own.yml": ("CI", 1)}))
        real = report.Replay.files
        def missing(replay, commit, prefix):  # a module file no merge reads, absent from the landing's own main
            files = real(replay, commit, prefix)
            return {**files, "modules/sample/gone": (b"100644", b"1" * replay.oid)} if prefix == "modules/" and commit != replay.main else files
        with patch.object(report.Replay, "files", missing):
            out = self.last({"fixture-quiet.txt": "0\n"}, {"fixture-quiet.txt": "1\n"}, {"fixture-other-quiet.txt": "0\n"})
        self.assertEqual({k: out["retest_by_state"]["1"]["clean"][k] for k in ("count", "judged", "unknown")}, {"count": 0, "judged": 0, "unknown": 1})

    def test_a_week_with_nothing_judged_names_no_leaders(self):
        out = self.measure(dict(self.c, commits={"totalCount": 2}), window=(self.c["mergedAt"],) * 2)
        self.assertEqual((out["tier2_paths"]["k"], out["tier2_paths"]["distinct"], out["tier2_paths"]["paths"]), (2, None, None))
        self.assertIsNone(out["retest_triggers"]["paths"])

    def test_names_are_read_at_the_landings_own_main(self):
        code, script = "modules/sample/code.py", "z-run.sh"
        was = {code: "0\n", "modules/sample/readme.txt": "none\n", script: "0\n"}
        out = self.last(was, {"modules/sample/readme.txt": "runs " + script + "\n"}, {script: "1\n"})  # the window itself names it
        self.assertEqual((self.retested(out), self.triggers(out)), ({"clean": (1, 1)}, {script: ("a", 1)}))
        self.last({**was, "modules/sample/readme.txt": "runs " + script + "\n"}, {code: "1\n"}, {code: "2\n"}, {script: "1\n"})
        tip, on, old, first = (self.git("rev-parse", "HEAD~%d" % n) for n in range(4))
        with tempfile.TemporaryDirectory(dir=self.root) as root:
            r = report.Replay(self.repo, "HEAD", root)
            r.load_judge()
            self.assertEqual((list(r.retest(on, old, tip)), r.retest(old, first, on)), ([script], {}))  # the first's paths are not the second's

    def test_triggers_lead_by_landings_and_built_on_window_leads_nothing(self):
        was = {"modules/sample/readme.txt": "a-run.sh z-run.sh\n", "a-run.sh": "0\n", "z-run.sh": "0\n", "modules/sample/code.py": "0\n"}
        out = self.last(was, {"z-run.sh": "1\n"}, {"z-run.sh": "2\n"}, {"z-run.sh": "3\n", "a-run.sh": "1\n"}, {"fixture-new.txt": "a\nb\n"}, {"fixture-new.txt": "a\nc\n"})
        self.assertEqual((out["G4"]["k"], out["replayed"]["by_k"]["1"]["drivers"]["built_on_window"], out["tier2_paths"]["paths"]), (1, 1, []))
        out = report.measured(self.repo, self.git("rev-parse", "HEAD"), self.pulls, self.pulls[-4]["mergedAt"], self.pulls[-1]["mergedAt"])
        self.assertEqual([(p["path"], p["by_k"]["1"]) for p in out["retest_triggers"]["paths"]][:2], [("z-run.sh", 2), ("a-run.sh", 1)])

    def test_an_empty_window_needs_no_judge(self):
        tool, args = "modules/wharf/libexec/pr", ["landing-report", "sample/repo", "--since", END, "--until", END, "--repo", str(self.repo), "--json"]
        self.last({tool: (self.repo / tool).read_text().replace("def base_overlap(", "def gone(")})
        with patch.object(report.GitHub, "pulls", return_value=iter([])), patch.object(sys, "argv", [*args, "--main", "HEAD", "--pair", self.a["on"], self.a["on"], self.main]), \
                patch.object(report, "observe", return_value={"limits": [], "landings": 0, "base": "main"}), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual((report.main(), err.getvalue()), (0, ""))
        self.assertEqual(json.loads(out.getvalue())["retest_by_state"]["value"], "unknown")

    def replayed(self, *landed):
        """The last landing's driven count and built_on_window, one landing back."""
        drivers = self.last(*landed)["replayed"]["by_k"]["1"]["drivers"]
        return drivers["count"], drivers["built_on_window"], drivers["judged"]

    def test_window_text_like_a_separator(self):
        text = "s\n\n%st\n"
        self.assertEqual(self.replayed({"h.txt": text % ""}, {"h.txt": text % "Title\n=======\nbody\n"},
                                       {"h.txt": text % "Title\n=======\nbody2\n"}), (0, 1, 1))

    def test_window_text_like_a_separator_in_an_unfinished_crlf_file(self):
        added = "s\r\nTitle\r\n=======\r\nbody"
        self.assertEqual(self.replayed({"h.txt": "s\r\n"}, {"h.txt": added}, {"h.txt": added + "2"}), (0, 1, 1))

    def test_window_renames_a_file_and_adds_a_separator(self):
        text = "".join("line %d\n" % n for n in range(20))
        added = text + "Title\n=======\nTitle\nwords\n"
        self.assertEqual(self.replayed({"m/a.md": text}, {"m/a.md": None, "m/b.md": added},
                                       {"m/b.md": added.replace("words", "words2")}), (0, 1, 1))

    def test_file_holding_marker_examples(self):
        for base in ("", "||||||| b\nold\n"):
            text = "<<<<<<< x\nfoo\n" + base + "=======\nbar\n>>>>>>> y\n\nmiddle\n\n"
            with self.subTest(base=base):
                self.assertEqual(self.replayed({"g.sh": text}, {"g.sh": text + "win\n"}, {"g.sh": text + "win2\n"}), (0, 1, 1))

    def test_window_or_patch_adds_a_marker_example(self):
        text, conflict, built = "".join("line %d\n" % n for n in range(20)), (1, 0, 1), (0, 1, 1)
        for base in ("", "||||||| b\nold\n"):
            example = "<<<<<<< x\nfoo\n" + base + "=======\nbar\n>>>>>>> y\n"
            added = text + example + "words\n"
            for name, was, window, patch_, wanted in (
                    ("beside the window's example", text, added, added + "own\n", conflict),
                    ("the words after it edited", text, added, added.replace("words", "words2"), built),
                    ("the patch's example at the top", text, text + "win\n", example + text + "win2\n", built),
                    ("the window removed old's example", example + text, text + "win\n", example + text + "win2\n", built)):
                with self.subTest(name, base=base):
                    self.assertEqual(self.replayed({"g.sh": was}, {"g.sh": window}, {"g.sh": patch_}), wanted)

    def test_examples_with_a_merges_own_looking_labels(self):
        text = "".join("line %d\n" % n for n in range(20))
        for name, ours, was, theirs in (("g.sh", "x", "b", "a" * 40), ("docs/other.md", "HEAD", "base", "theirs")):
            example = "<<<<<<< %s\nfoo\n||||||| %s\nold\n=======\nbar\n>>>>>>> %s\n" % (ours, was, theirs)
            added = text + example + "words\n"
            with self.subTest("beside the window's", file=name):
                self.assertEqual(self.replayed({name: text}, {name: added}, {name: added + "own\n"}), (1, 0, 1))
            with self.subTest("the patch's own", file=name):
                self.assertEqual(self.replayed({name: text}, {name: text + "win\n"}, {name: example + text + "win2\n"}), (0, 1, 1))
        with self.subTest("a bare opener ends ours"):
            self.assertEqual(self.replayed({"docs/other.md": "s\n\nmain old\n<<<<<<< HEAD\n\nt\n"}, {"docs/other.md": "s\n\nmain new\n\nt\n"},
                                           {"docs/other.md": "s\n\npatch\n\nt\n"}), (1, 0, 1))

    def test_every_drivers_file_is_read_from_gits_own_merge(self):
        for name, head, end in (("TODO.md", "# Items\n\n- [k] Item\n", "\n"), ("docs/traps/traps-other.md", "# Rules\n\n- rule\n", "\n"),
                                ("docs/other.md", "# Doc\n\nwords\n", "\n"), ("crlf.txt", "s\n\n", "\r\n")):
            was, window, edited, beside = ((head + more).replace("\n", end) for more in ("", "  win\n", "  win2\n", "  win\n  own\n"))
            with self.subTest(name):
                self.assertEqual(self.replayed({name: was}, {name: window}, {name: edited}), (0, 1, 1))
                if name == "docs/other.md":
                    self.assertEqual(self.replayed({name: was}, {name: window}, {name: beside}), (1, 0, 1))

    def test_keels_set_is_judged_by_the_member_that_conflicts(self):
        entry, member = "docs/deck-2026-01-01.md", "docs/deck-alpha-2026-01-01.md"
        body = "# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1 (0 of 1 done)\n\nfirst\n\n%slast\n"
        plan = self.plan + "\n[Alpha](deck-alpha-2026-01-01.md)\n\npara one%s\n\nx\n\npara two\n\ny\n\npara three%s\n"
        for name, own, wanted in (("edited", "win2\n\n", (0, 1, 1)), ("beside", "win\n\nown\n\n", (1, 0, 1))):
            with self.subTest(name):
                self.assertEqual(self.replayed({entry: plan % ("", ""), member: body % ""}, {entry: plan % (" w", ""), member: body % "win\n\n"},
                                               {entry: plan % (" w", " p"), member: body % own}), wanted)

    def test_keels_own_conflict_beside_a_window_edit_of_the_same_date(self):
        entry, member = "docs/deck-2026-01-01.md", "docs/deck-alpha-2026-01-01.md"
        body = "# Alpha\nStatus: answered — 0 of 0 decisions answered · built by entry S1 (0 of 1 done)\n\nfirst\n\n%slast\n"
        step = "- **S%d — %s** · session `worker` · after: — · status: not started\n"
        pad = "".join("\npara %d\n" % n for n in range(24))

        def plan(top, bottom, steps):  # the window drops S2, the patch adds another lower down: git merges it, keel holds it
            return ("# Plan\nStatus: answered — 0 of 0 decisions answered · action plan: 0 of %s done\n\n## Action plan\n\n" % steps
                    + step % (1, "Build") + top + "\n[Alpha](deck-alpha-2026-01-01.md)\n" + pad + bottom)
        for other in ("docs/other-2026-01-01.md", member):
            text = body if other == member else "# Q\n\ns\n\n%st\n"
            with self.subTest(other):
                self.assertEqual(self.replayed({entry: plan(step % (2, "Second"), "", "2 steps"), member: body % "", other: text % ""},
                                               {entry: plan("", "", "1 step"), other: text % "win\n\n"},
                                               {entry: plan("", "\n" + step % (2, "Other"), "2 steps"), other: text % "win2\n\n"}), (1, 0, 1))

    def test_a_drivers_own_conflict_beside_a_window_edit_in_one_file(self):
        item, pads = "- [k] first\n  a\n  b\n  c\n  last\n", "".join("- [p%d] pad %d\n" % (n, n) for n in range(6))
        old = "# Items\n\n" + item + pads
        window = old.replace("first", "first window") + "- [w] window\n"
        for name, alone in (("TODO.md", (0, 0, 1)), ("docs/traps/traps-other.md", (0, 1, 1))):  # TODO's driver settles [w] alone
            for last, wanted in (("last patch", (1, 0, 1)), ("last", alone)):
                with self.subTest(name, last=last):
                    self.assertEqual(self.replayed({name: old}, {name: window},
                                                   {name: window.replace("last", last).replace("[w] window", "[w] edited")}), wanted)

    def test_conflict_only_a_driver_reports(self):
        merge = report.Replay.merge

        def held(replay, base, old, tip, drivers=False, diff3=False):  # one driver conflicts where git merges clean
            got = merge(replay, base, old, tip, drivers, diff3)
            return dict(got, state="conflict", paths=[*got["paths"], "TODO.md"]) if drivers else got
        with patch.object(report.Replay, "merge", held):
            self.assertEqual(self.replayed({"g.sh": "s\n\nt\n"}, {"g.sh": "s\n\nwin\nt\n"}, {"g.sh": "s\n\nwin2\nt\n"}), (1, 0, 1))

    def test_traps_item_only_its_driver_holds(self):
        name, item = "docs/traps/traps-other.md", "# Rules\n\n- first\n  a\n  b\n  c\n  last\n"
        window = item.replace("first", "first of the window")
        self.assertEqual(self.replayed({name: item}, {name: window, "win.txt": "win\n"},
                                       {name: window.replace("last", "last of the patch"), "win.txt": "win2\n"}), (1, 0, 1))

    def test_file_added_to_a_folder_the_window_moved(self):
        was = {"m/a": "alpha\n" * 9, "m/b": "beta\n" * 9}
        moved = {"m/a": None, "m/b": None, "n/a": was["m/a"], "n/b": was["m/b"]}
        self.assertEqual(self.replayed(was, moved, {"n/new": "new\n"}), (0, 1, 1))

    def test_files_alike_added_to_folders_the_window_moved(self):
        was = {"m/a": "alpha\n" * 9, "m/b": "beta\n" * 9, "p/a": "gamma\n" * 9, "p/b": "delta\n" * 9}
        moved = {**dict.fromkeys(was), **{name.replace("m/", "n/").replace("p/", "q/"): text for name, text in was.items()}}
        for own in ({"n/new": "", "q/new": ""}, {"aaa/new": "", "n/new": ""}):
            with self.subTest(own):
                self.assertEqual(self.replayed(was, moved, own), (0, 1, 1))

    def test_patch_drops_the_nearer_copy_of_a_file_the_window_moved(self):
        text, other = ("".join(word + " %d\n" % n for n in range(20)) for word in ("line", "kay"))
        window = {"x/f": None, "x/k": None, "y/f": text + "win a\nwin b\nwin c\n", "y/k": other, "w/f": text + "copy\n"}
        self.assertEqual(self.replayed({"x/f": text, "x/k": other}, window, {"w/f": None, "y/f": text + "win a\nwin2 b\nwin c\n"}), (1, 0, 1))

    def test_own_line_put_among_the_windows(self):
        for name in ("C.md", "docs/other.md"):
            for window, own in (("- w\n\n", "- w\n- own\n\n"), ("b entry\nd entry\n", "b entry\nc own\nd entry\n")):
                with self.subTest(name, own=own):
                    self.assertEqual(self.replayed({name: "head\n\ntail\n"}, {name: "head\n\n" + window + "tail\n"},
                                                   {name: "head\n\n" + own + "tail\n"}), (1, 0, 1))

    def test_a_killed_gits_locks_cost_one_replay(self):
        for lock in ("git/HEAD.lock", "undone.index.lock"):
            (self.root / "shared" / lock).touch()
        self.assertEqual(self.replay.verdict(self.main, self.a["on"], self.main, drivers=True)["state"], "clean")
        self.assertTrue(self.replay.with_files(self.main, {"fixture-made.txt": []}))
        self.assertFalse(list((self.root / "shared").rglob("*.lock")))

    def test_window_file_where_a_folder_stood(self):
        self.assertEqual(self.replayed({"p/q": "q\n"}, {"p/q": None, "p": "made\n"}, {"p": "edited\n"}), (0, 1, 1))

    def test_rename_back_onto_mains_name_is_a_conflict(self):
        text = "".join("line %d\n" % n for n in range(20))
        self.assertEqual(self.replayed({"m/a.txt": text}, {"m/a.txt": None, "m/b.txt": text.replace("line 5\n", "window\n")},
                                       {"m/b.txt": None, "m/a.txt": text.replace("line 5\n", "patch\n")}), (1, 0, 1))

    def test_missing_trees_exit_2_and_name_each_reason_once(self):
        bare = self.root / "treeless"
        report.run(["git", "clone", "-q", "--bare", "--filter=tree:0", "-c", "uploadpack.allowFilter=true",
                    "-u", "git -c uploadpack.allowFilter=true upload-pack", self.repo.as_uri(), str(bare)], env=self.env)
        args = ["landing-report", "sample/repo", "--since", self.DAY[0], "--until", self.DAY[1], "--repo", str(bare), "--main", "HEAD", "--json"]
        seen = {"main": self.main, "required": {}, "records": [{side: {"state": "unknown", "reason": "gone\n"} for side in ("plain", "drivers")}]}
        real = report.Replay.__init__

        def start(replay, repo, main, root):  # the drivers come from the whole clone: only the landings' trees are missing
            real(replay, self.repo, main, root)
            replay.env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = str(bare / "objects")
        with patch.object(report.GitHub, "pulls", return_value=iter(self.pulls)), patch.object(sys, "argv", args), \
                patch.object(report, "observe", return_value={"limits": [], "landings": 5}), patch.object(report.Replay, "__init__", start), \
                patch.object(report, "replay_pairs", return_value=seen), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(report.main(), 2)
        data = json.loads(out.getvalue())
        self.assertEqual((data["G1"]["value"], data["G1"]["unknown"]), (None, 5))
        self.assertIn("tree object unavailable", err.getvalue())
        self.assertEqual((err.getvalue().count("gone"), err.getvalue().count("\n")), (1, 1))


if __name__ == "__main__":
    if REPLAY_PEERS:
        report.git_floor()  # A missing feature fails once naming git 2.43, never skips.
    unittest.main()
