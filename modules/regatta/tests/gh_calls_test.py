"""GitHub reply accounting on stand-ins; no sockets, credentials or live state."""
import io
import json
import os
from contextlib import contextmanager
from email.message import Message
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.response
from unittest.mock import Mock, patch

CORE = Path(__file__).resolve().parents[1]
SCRATCH = tempfile.TemporaryDirectory(prefix="gh-calls-")
TOP = Path(SCRATCH.name)
os.environ.update(HOME=str(TOP / "h"), REGATTA_CONFIG=str(TOP / "cfg"), REGATTA_GH_ETAG="0")
(TOP / "h").mkdir()
(TOP / "cfg").mkdir()
sys.path.insert(0, str(CORE / "tests"))
import own_config  # noqa: E402
own_config.own(TOP, "check.sh")
sys.path.insert(0, str(CORE / "hooks"))
import common  # noqa: E402
import gh_calls  # noqa: E402


class Calls(unittest.TestCase):
    def setUp(self):
        self.directory = TOP / self._testMethodName
        self.reset = int(time.time()) + 1800
        self.h = {"X-RateLimit-Reset": str(self.reset), "X-RateLimit-Resource": "core",
                  "X-RateLimit-Used": "101", "X-RateLimit-Remaining": "4899"}
        self.env = patch.dict(os.environ, REGATTA_GH_CALLS_DIR=str(self.directory))
        self.env.start()
        self.addCleanup(self.env.stop)
        common._GH_CALLS = None

    def rows(self, reset=None):
        return gh_calls.read(self.directory, reset)

    @contextmanager
    def replies(self, responses):
        """Stub only transport: urllib's real response, error and redirect handlers still run."""
        responses = iter(responses)

        def respond(request):
            status, headers, body = next(responses)
            h = Message()
            for key, value in (headers or {}).items():
                h[key] = value
            response = urllib.response.addinfourl(io.BytesIO(body), h, request.full_url, status)
            response.msg = "stand-in"
            return response

        reads = Mock(side_effect=respond)

        class Transport(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
            def http_open(self, request):
                return reads(request)

            https_open = http_open

        base = urllib.request.build_opener(urllib.request.ProxyHandler({}), Transport())
        base.addheaders = [("X-Configured", "kept")]
        handlers = base.handlers[:]
        with patch.object(urllib.request, "_opener", base):
            yield reads
            self.assertIs(urllib.request._opener, base)
            self.assertEqual(base.handlers, handlers)
            self.assertTrue(all(h.parent is base for h in handlers))

    def answer(self, status=200, headers=None, body=b'{"ok":true}'):
        return self.replies([(status, headers, body)])

    def call(self, status, headers, **kw):
        with self.answer(status, headers, **kw) as read:
            result = common.api("GET", "/repos/private-owner/private-repo/pulls/127?head=hidden-query", tok="key")
        self.assertEqual(read.call_count, 1)
        return result

    def test_success_free_and_refused_at_limit(self):
        self.assertEqual(self.call(200, self.h), (200, {"ok": True}))
        self.assertEqual(self.call(304, self.h, body=b""), (304, None))
        h = dict(self.h, **{"X-RateLimit-Used": "5000", "X-RateLimit-Remaining": "0"})
        body = {"message": "API rate limit exceeded"}
        self.assertEqual(self.call(403, h, body=json.dumps(body).encode()), (403, body))
        r, = self.rows()
        self.assertEqual(r[:2], (self.reset, "core"))
        self.assertEqual(r[3:7], ("/repos/{owner}/{repo}/pulls/{id}", 1, 2, 5000))

    def test_cached_304_recorded_before_becoming_200(self):
        f = self.directory / "etag.json"
        f.parent.mkdir(mode=0o700)
        f.write_text(json.dumps(dict(etag='"one"', body='{"saved":true}')))
        with patch.object(common, "_etag_file", return_value=str(f)), self.answer(304, self.h, b"") as read:
            self.assertEqual(common.api("GET", "/repos/o/r/pulls/1", tok="key"), (200, {"saved": True}))
        self.assertEqual(read.call_count, 1)
        self.assertEqual(self.rows()[0][4:6], (0, 1))

    def test_page_refreshes_unknown_then_changed_continuation(self):
        f = self.directory / "etag.json"
        f.parent.mkdir(mode=0o700)
        f.write_text(json.dumps(dict(etag='"old"', body='[]')))
        path = "/repos/o/r/issues?page=1"
        link = '<https://api.github.com/repos/o/r/issues?page=2>; rel="next"'
        replies = [(200, {"ETag": '"one"'}, b'[1]'), (304, {"Link": link}, b""), (304, {}, b"")]
        with patch.object(common, "_etag_file", return_value=str(f)), self.replies(replies) as reads:
            for expected in ("", link, link):
                self.assertEqual(common.api_page(path, "key", 5), (200, [1], expected))
            self.assertEqual([c.args[0].get_header("If-none-match") for c in reads.call_args_list],
                             [None, '"one"', '"one"'])

    def test_redirect_chain_records_each_reply_once(self):
        path = "/repos/old-owner/old-repo/pulls/127?head=hidden-query"
        second = common.API + "/repos/new-owner/new-repo/pulls/127?head=hidden-query"
        third = common.API + "/repositories/2126244/pulls/128"
        responses = [(301, dict(self.h, Location=second), b""),
                     (302, dict(self.h, Location=third), b""), (200, self.h, b"[]")]
        with self.replies(responses) as reads, patch.object(common, "gh_call_record", wraps=common.gh_call_record) as record:
            self.assertEqual(common.api("GET", path, tok="key", timeout=7), (200, []))
        self.assertEqual([c.args[0] for c in record.call_args_list], [301, 302, 200])
        self.assertEqual([c.args[0].full_url for c in reads.call_args_list], [common.API + path, second, third])
        for call in reads.call_args_list:
            request = call.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.timeout, 7)
            self.assertEqual(request.get_header("Authorization"), "Bearer key")
            self.assertEqual(request.get_header("X-configured"), "kept")
        self.assertEqual([r[3:5] for r in self.rows()], [("/repos/{owner}/{repo}/pulls/{id}", 3)])
        raw = (self.directory / "calls.sqlite3").read_bytes()
        for word in (b"old-owner", b"old-repo", b"new-owner", b"new-repo", b"hidden-query", b"Location", b"2126244"):
            self.assertNotIn(word, raw)

    def test_redirect_free_and_error_terminals_are_not_recorded_twice(self):
        for status in (304, 403):
            h = dict(self.h, **{"X-RateLimit-Remaining": "0"})
            data = {"message": "API rate limit exceeded"} if status == 403 else None
            responses = [(301, dict(self.h, Location="/repos/o/new/pulls/1"), b""),
                         (status, h, json.dumps(data).encode())]
            with self.subTest(status=status), self.replies(responses), \
                    patch.object(common, "gh_call_record", wraps=common.gh_call_record) as record:
                self.assertEqual(common.api("GET", "/repos/o/old/pulls/1", tok="key"), (status, data))
            self.assertEqual([c.args[0] for c in record.call_args_list], [301, status])
        self.assertEqual(sum(r[4] for r in self.rows()), 2)
        self.assertEqual(sum(r[5] for r in self.rows()), 2)

    def test_redirect_method_policy_is_unchanged(self):
        for status in (301, 302, 303, 307, 308):
            responses = [(status, dict(self.h, Location="/repos/o/new/pulls/1"), b"null")]
            if status in (301, 302, 303):
                responses.append((200, self.h, b"[]"))
            with self.subTest(status=status), self.replies(responses) as reads, \
                    patch.object(common, "gh_call_record", wraps=common.gh_call_record) as record:
                self.assertEqual(common.api("POST", "/repos/o/old/pulls/1", {"n": 1}, tok="key", _plain=True),
                                 (200, []) if status in (301, 302, 303) else (status, None))
            self.assertEqual(reads.call_args_list[0].args[0].get_method(), "POST")
            self.assertEqual(json.loads(reads.call_args_list[0].args[0].data), {"n": 1})
            self.assertEqual([c.args[0] for c in record.call_args_list],
                             [status, 200] if status in (301, 302, 303) else [status])
            if len(reads.call_args_list) == 2:
                self.assertEqual(reads.call_args_list[1].args[0].get_method(), "GET")
                self.assertIsNone(reads.call_args_list[1].args[0].data)

    def test_pr_restack_keeps_its_verb_through_the_real_dispatch(self):
        tool = common.tool("pr")
        self.assertIsNotNone(tool, "the real pr peer must be present for this regression")
        pr = common.load_source("gh_calls_pr", tool)
        remote = "https://github.com/example/checks.git"
        git = lambda *a: remote if a[:1] == ("remote",) else str(TOP / "repo" / ".git")
        with patch.object(sys, "argv", [str(tool), "restack", "--all", "--dry-run"]), \
                patch.object(pr, "git", side_effect=git), patch.object(pr, "main_branch", return_value="main"), \
                patch.object(pr, "own_logins", return_value={"acct-test"}), \
                patch.object(common, "forge", return_value="github"), patch.object(common, "token", return_value="key"), \
                self.answer(200, self.h, b"[]") as reads:
            with self.assertRaises(SystemExit) as exit:
                pr.main()
        self.assertEqual(exit.exception.code, 0)
        self.assertEqual(reads.call_count, 1)
        row, = self.rows()
        self.assertEqual(row[2:5], ("pr restack", "/repos/{owner}/{repo}/pulls", 1))
        for value in ("private-branch", "restack-other", "--all"):
            self.assertEqual(gh_calls.program([str(tool), value]), "pr")

    def test_prepare_attribution_through_the_existing_preparation_callback(self):
        tool = common.tool("build-review")
        self.assertIsNotNone(tool, "the real build-review peer must be present for this regression")
        review = common.load_source("gh_calls_review", tool)
        with patch.object(sys, "argv", [str(tool), "prepare", str(TOP / "repo")]), \
                patch.object(review, "core", return_value=common), \
                patch.object(review, "git", return_value="https://github.com/example/checks.git"), \
                patch.object(common, "token", return_value="key"), self.answer(200, self.h, b"[]") as reads:
            review.preparation_ask(TOP / "repo", "claude/test/topic")
        self.assertEqual(reads.call_count, 1)
        row, = self.rows()
        self.assertEqual(row[2:5], ("build-review prepare", "/repos/{owner}/{repo}/pulls", 1))
        self.assertEqual(gh_calls.program([str(tool), "private-repository"]), "build-review")

    def test_permission_using_final_allowance_is_charged_and_exhaustion_is_free(self):
        h = dict(self.h, **{"X-RateLimit-Used": "5000", "X-RateLimit-Remaining": "0"})
        permission = {"message": "Resource not accessible by personal access token", "private-detail": "do not retain"}
        exhaustion = {"message": "API rate limit exceeded", "private-detail": "do not retain"}
        for data in (permission, exhaustion):
            with self.subTest(message=data["message"]):
                self.assertEqual(self.call(403, h, body=json.dumps(data).encode()), (403, data))
        row, = self.rows()
        self.assertEqual(row[4:7], (1, 1, 5000))
        raw = (self.directory / "calls.sqlite3").read_bytes()
        for word in (b"Resource not accessible", b"rate limit exceeded", b"private-detail", b"do not retain"):
            self.assertNotIn(word, raw)

    def ghpoll(self):
        module = common.module_path("wharf-runs")
        self.assertIsNotNone(module, "the wharf-runs peer must be present for REST polling regressions")
        return common.load_source("gh_calls_poll", module / "lib" / "ghpoll.py")

    def test_polling_records_redirects_and_parses_only_the_terminal_reply(self):
        poll = self.ghpoll()
        path = "repos/example/checks/pulls/1"

        def raw(status, body="", extra=None):
            h = dict(self.h, **(extra or {}))
            return "HTTP/2.0 %d\r\n%s\r\n\r\n%s" % (status, "\r\n".join(k + ": " + v for k, v in h.items()), body)

        link = '<https://example.invalid/page2>; rel="next"'
        chains = iter([raw(301) + raw(200, '[{"id": 1}]', {"ETag": '"v1"', "Link": link}),
                       raw(301) + raw(304)])

        def read(*args, **kwargs):
            text = next(chains)
            poll.record_reply(args, text, lambda: common)
            return types.SimpleNamespace(stdout=text)

        polls = poll.Polls(read)
        with patch.object(common, "gh_call_record", wraps=common.gh_call_record) as record:
            self.assertEqual(polls.get(path), ([{"id": 1}], link))
            self.assertEqual(polls.get(path), ([{"id": 1}], link))
        self.assertEqual([c.args[0] for c in record.call_args_list], [301, 200, 301, 304])
        self.assertEqual(sum(r[4] for r in self.rows()), 3)
        self.assertEqual(sum(r[5] for r in self.rows()), 1)
        # A core that predates transient classification still receives each reply through its original signature.
        seen = []
        old = types.SimpleNamespace(gh_call_record=lambda *args: seen.append(args))
        poll.record_reply(("gh", "api", path, "--include"), raw(301) + raw(200, "[]"), lambda: old)
        self.assertEqual([r[0] for r in seen], [301, 200])

    def test_polling_permission_and_rate_limit_classification_does_not_store_bodies(self):
        poll = self.ghpoll()
        h = dict(self.h, **{"X-RateLimit-Used": "5000", "X-RateLimit-Remaining": "0"})
        for message in ("Resource not accessible by personal access token", "API rate limit exceeded"):
            text = "HTTP/2.0 403\n%s\n\n%s" % (
                "\n".join(k + ": " + v for k, v in h.items()),
                json.dumps({"message": message, "private-detail": "do not retain"}))
            poll.record_reply(("gh", "api", "repos/example/checks/pulls/1", "--include"), text, lambda: common)
        row, = self.rows()
        self.assertEqual(row[4:7], (1, 1, 5000))
        raw = (self.directory / "calls.sqlite3").read_bytes()
        for word in (b"Resource not accessible", b"rate limit exceeded", b"private-detail", b"do not retain"):
            self.assertNotIn(word, raw)

    def test_no_headers_bad_headers_and_failed_network(self):
        for h in (None, {}, dict(self.h, **{"X-RateLimit-Reset": "broken"}),
                  {k: v for k, v in self.h.items() if k != "X-RateLimit-Used"}):
            self.assertEqual(self.call(200, h), (200, {"ok": True}))
        with patch.object(common, "_gh_urlopen", side_effect=OSError()):
            self.assertEqual(common.api("GET", "/user", tok="key"), (0, None))
        self.assertEqual(self.rows(), [])
        self.assertFalse(self.directory.exists())

    def test_unwritable_damaged_and_busy_records_do_not_change_reply(self):
        # A plain file as parent is unwritable even when a suite runs as root.
        self.directory.write_text("not a folder")
        self.assertEqual(self.call(200, self.h), (200, {"ok": True}))
        self.directory.unlink()
        self.directory.mkdir(mode=0o700)
        f = self.directory / "calls.sqlite3"
        f.write_bytes(b"not a database")
        f.chmod(0o600)
        self.assertEqual(self.call(200, self.h), (200, {"ok": True}))
        self.assertFalse(f.exists(), "a damaged record is removed")
        self.call(200, self.h)
        self.assertEqual(self.rows()[0][4], 1, "and the next reply starts a new one")
        db = sqlite3.connect(str(f))
        try:
            db.execute("BEGIN IMMEDIATE")
            self.assertEqual(self.call(200, self.h), (200, {"ok": True}))
        finally:
            db.rollback()
            db.close()
        self.assertEqual(self.rows()[0][4], 1)

    def test_paths_and_program_keep_only_the_requested_identity(self):
        cases = {
            "/repos/private-owner/private-repo/branches/secret/topic": "/repos/{owner}/{repo}/branches/{branch}",
            "/repos/o/r/branches/claude%2Fprivate/protection/required_status_checks?token=key":
                "/repos/{owner}/{repo}/branches/{branch}/protection/required_status_checks",
            "/repos/o/r/git/ref/heads/secret/topic": "/repos/{owner}/{repo}/git/ref/{ref}",
            "/repos/o/r/commits/" + "a" * 40 + "/check-runs": "/repos/{owner}/{repo}/commits/{ref}/check-runs",
            "/repos/o/r/actions/runs/198/attempts/2/jobs": "/repos/{owner}/{repo}/actions/runs/{id}/attempts/{id}/jobs",
            "/repos/o/r/contents/private/config.json": "/repos/{owner}/{repo}/contents/{path}",
            "/repos/o/r/check-runs/9/annotations?page=2": "/repos/{owner}/{repo}/check-runs/{id}/annotations",
            "/repos/o/r/issues/4/labels/private-label": "/repos/{owner}/{repo}/issues/{id}/labels/{name}",
            "/repos/o/r/collaborators/private/permission": "/repos/{owner}/{repo}/collaborators/{user}/permission",
            "/repositories/2126244": "/repos/{owner}/{repo}",
            "/repos/o/r/new-api/private": "/repos/{owner}/{repo}/{path}",
            "/unrecognised/private?key=value": "/{path}",
            "https://example.invalid/repos/o/r/pulls/123?head=private": "/repos/{owner}/{repo}/pulls/{id}",
        }
        for path, want in cases.items():
            self.assertEqual(gh_calls.route(path), want)
        self.assertEqual(gh_calls.program(["/some/folder/helm", "poll", "private"]), "helm poll")
        self.assertEqual(gh_calls.program(["/some/folder/pr", "stuck", "--json"]), "pr stuck")
        self.assertEqual(gh_calls.program(["/some/folder/helm", "tug"]), "helm tug")
        for arg in ("--key", "private-repo", "a" * 40, "123"):
            self.assertEqual(gh_calls.program(["/some/folder/tool", arg]), "tool")
        with patch.object(sys, "argv", ["/some/folder/tool", "poll", "private-arg"]):
            self.call(200, dict(self.h, Authorization="Bearer key", ETag='"private-etag"'),
                      body=b'{"private-body":true}')
        raw = (self.directory / "calls.sqlite3").read_bytes()
        for word in (b"private", b"hidden-query", b"Bearer", b"Authorization", b"ETag", b"some/folder"):
            self.assertNotIn(word, raw)
        self.assertEqual(self.rows()[0][2], "tool poll")

    def test_two_processes_add_without_losing_updates(self):
        self.call(200, self.h)  # initialize before both writers start
        script = """import sys, json, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import gh_calls
directory, headers, ready = sys.argv[2:]
Path(ready).touch()
while not (Path(directory) / 'go').exists():
    time.sleep(0.001)
gh_calls.record(directory, 200, '/repos/o/r/pulls/1', json.loads(headers), wait=15)
"""
        args = [sys.executable, "-I", "-B", "-c", script, str(CORE / "hooks"), str(self.directory),
                json.dumps(self.h)]
        ready = [self.directory / ("ready-%d" % n) for n in range(2)]
        procs = [subprocess.Popen(args + [str(r)], stdout=subprocess.PIPE, stderr=subprocess.PIPE) for r in ready]
        try:
            until = time.monotonic() + 20
            while not all(r.exists() for r in ready) and time.monotonic() < until:
                time.sleep(0.005)
            self.assertTrue(all(r.exists() for r in ready), "both writers must reach the gate before release")
            (self.directory / "go").touch()
            for p in procs:
                out, err = p.communicate(timeout=20)
                self.assertEqual((p.returncode, out, err), (0, b"", b""))
        finally:
            for p in procs:
                if p.poll() is None:
                    p.kill()
                p.wait()
        self.assertEqual(sum(r[4] for r in self.rows()), 3)

    def test_a_second_threads_record_keeps_the_first_ones_write_lock(self):
        self.call(200, self.h)
        f = str(self.directory / "calls.sqlite3")
        ask = ("import sqlite3, sys\ndb = sqlite3.connect(sys.argv[1], timeout=0)\n"
               "try:\n    db.execute('BEGIN IMMEDIATE'); print('taken')\n"
               "except sqlite3.OperationalError as e:\n    print(e)\n")
        db = sqlite3.connect(f)
        try:
            db.execute("BEGIN IMMEDIATE")
            other = threading.Thread(target=gh_calls.record, args=(self.directory, 200, "/user", self.h))
            other.start()
            other.join()
            p = subprocess.run([sys.executable, "-I", "-c", ask, f], capture_output=True, text=True, timeout=20)
        finally:
            db.rollback()
            db.close()
        self.assertEqual((p.stdout.strip(), p.stderr), ("database is locked", ""))

    def test_threads_in_several_processes_leave_a_whole_record(self):
        script = """import sys, json, threading
sys.path.insert(0, sys.argv[1])
import gh_calls
def work():
    for n in range(10):
        gh_calls.record(sys.argv[2], 200, '/repos/o/r/pulls/1', json.loads(sys.argv[3]), wait=30)
threads = [threading.Thread(target=work) for _ in range(4)]
[t.start() for t in threads]
[t.join() for t in threads]
"""
        args = [sys.executable, "-I", "-B", "-c", script, str(CORE / "hooks"), str(self.directory), json.dumps(self.h)]
        procs = [subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(3)]
        try:
            for p in procs:
                self.assertEqual((p.communicate(timeout=60), p.returncode), ((b"", b""), 0))
        finally:
            for p in procs:
                if p.poll() is None:
                    p.kill()
                p.wait()
        self.assertEqual(sum(r[4] for r in self.rows()), 120)
        with sqlite3.connect(str(self.directory / "calls.sqlite3")) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_no_write_waits_for_the_disk(self):
        seen, connect = [], sqlite3.connect

        def traced(*a, **k):
            db = connect(*a, **k)
            db.set_trace_callback(seen.append)
            return db

        with patch.object(gh_calls.sqlite3, "connect", traced):
            gh_calls.record(self.directory, 200, "/user", self.h)
        self.assertLess(seen.index("PRAGMA synchronous=OFF"), seen.index("BEGIN IMMEDIATE"))
        self.assertEqual(self.rows()[0][4], 1)

    def test_a_replaced_record_is_not_removed_as_the_damaged_one(self):
        self.directory.mkdir(mode=0o700)
        f = self.directory / "calls.sqlite3"
        f.write_bytes(b"not a database" * 100)
        f.chmod(0o600)
        own, asked = gh_calls._own, []

        def raced(path):
            asked.append(path)
            if len(asked) == 2:  # between the verdict and the clean-up: often the same inode number again
                f.unlink()
                f.touch(mode=0o600)
            return own(path)

        with patch.object(gh_calls, "_own", raced):
            gh_calls.record(self.directory, 200, "/user", self.h)
        self.assertEqual(len(asked), 2)
        self.assertEqual(f.stat().st_size, 0, "the new file stands")

    def test_the_folder_is_the_users_cache_and_naming_it_starts_nothing(self):
        with patch.dict(os.environ), patch.object(common.subprocess, "Popen", side_effect=AssertionError("started")):
            del os.environ["REGATTA_GH_CALLS_DIR"]
            os.environ.pop("XDG_CACHE_HOME", None)
            found = common.gh_calls_dir()
            common.gh_call_record(200, "/user", self.h)
        self.assertTrue(str(found).startswith(str(TOP / "h") + os.sep), found)
        self.assertEqual(len(gh_calls.read(found)), 1)
        self.assertEqual([p for p in common.CONFIG.rglob("*") if "gh-calls" in str(p)], [], "nothing in the config dir")

    def test_threads_on_first_use_load_the_recorder_once(self):
        load, loads = common.load_source, []

        def slow(*a):
            loads.append(a)
            time.sleep(0.1)
            return load(*a)

        gate = threading.Barrier(6)

        def work():
            gate.wait(10)
            common.gh_call_record(200, "/user", self.h)

        with patch.object(common, "load_source", slow), patch.object(common, "_GH_CALLS", None):
            threads = [threading.Thread(target=work) for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(len(loads), 1)

    def test_a_clock_a_little_behind_githubs_loses_nothing(self):
        now = time.time()
        with patch.object(gh_calls.time, "time", return_value=now):
            for ahead in (3605, 3600 + 302):  # the second is no hour's window
                gh_calls.record(self.directory, 200, "/user", dict(self.h, **{"X-RateLimit-Reset": str(int(now) + ahead)}))
            self.assertEqual([r[0] - int(now) for r in self.rows()], [3605])

    def test_a_graphql_refusal_is_free_and_its_last_answer_is_charged(self):
        h = dict(self.h, **{"X-RateLimit-Resource": "graphql", "X-RateLimit-Remaining": "0"})
        refused = {"errors": [{"type": "RATE_LIMITED", "message": "do not retain"}]}
        for data in ({"data": {"viewer": None}}, {"data": None, "errors": [{"type": "NOT_FOUND"}]}, {"errors": None}, refused):
            with self.subTest(data=data), self.answer(200, h, json.dumps(data).encode()):
                self.assertEqual(common.api("POST", "/graphql", {"query": "q"}, tok="key", _plain=True), (200, data))
        self.assertEqual(self.rows()[0][3:6], ("/graphql", 3, 1))
        self.assertNotIn(b"do not retain", (self.directory / "calls.sqlite3").read_bytes())
        self.assertFalse(common.gh_call_limited(200, json.dumps(refused)), "a REST 200 is never a refusal")

    def test_a_graphql_body_that_breaks_off_is_no_answer(self):
        class Torn(io.BytesIO):
            def read(self, *a):
                raise OSError("reset")

        h = dict(self.h, **{"X-RateLimit-Resource": "graphql", "X-RateLimit-Remaining": "0"})
        with self.answer(200, h) as reads:
            respond = reads.side_effect

            def torn(request):
                whole = respond(request)
                response = urllib.response.addinfourl(Torn(), whole.headers, request.full_url, 200)
                response.msg = whole.msg
                return response

            reads.side_effect = torn
            self.assertEqual(common.api("POST", "/graphql", {"query": "q"}, tok="key", _plain=True), (0, None))

    def test_expired_hours_pruned_and_size_bounded(self):
        with patch.object(gh_calls.time, "time", return_value=time.time() - 49 * 3600):
            h = dict(self.h, **{"X-RateLimit-Reset": str(self.reset - 49 * 3600)})
            gh_calls.record(self.directory, 200, "/user", h)
        self.call(200, self.h)
        with sqlite3.connect(str(self.directory / "calls.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT DISTINCT reset FROM calls").fetchall(), [(self.reset,)])
        with patch.object(sys, "argv", ["tool", "poll"]):
            for n in range(100):
                gh_calls.record(self.directory, 200, "/repos/o/r/pulls/%d" % n, self.h)
        self.assertEqual(len(self.rows()), 2)
        self.assertLess((self.directory / "calls.sqlite3").stat().st_size, 2 * 1024 * 1024)

    def test_resource_names_and_graphql_used_units(self):
        for resource in ("actions_runner_registration", "graphql"):
            h = dict(self.h, **{"X-RateLimit-Resource": resource})
            common.gh_call_record(200, "/graphql" if resource == "graphql" else "/repos/o/r/actions/runners", h)
        self.assertEqual({r[1] for r in self.rows()}, {"actions_runner_registration", "graphql"})
        p = subprocess.run([sys.executable, str(CORE / "bin/regatta"), "gh-calls"],
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, 0, p.stderr)
        line = next(line for line in p.stdout.splitlines() if ") graphql:" in line)
        self.assertIn("GitHub Used 101; Used is points", line)
        self.assertNotIn("unseen", line)

    def test_report_is_read_only_sorted_and_names_a_reset(self):
        with patch.object(sys, "argv", ["smaller"]):
            self.call(200, self.h)
        with patch.object(sys, "argv", ["largest", "poll"]):
            for _ in range(3):
                self.call(200, self.h)
        f = self.directory / "calls.sqlite3"
        before = (f.read_bytes(), f.stat().st_mtime_ns, sorted(p.name for p in self.directory.iterdir()))
        for flags in ([], ["--hour", str(self.reset)]):
            p = subprocess.run([sys.executable, str(CORE / "bin/regatta"), "gh-calls", *flags],
                               capture_output=True, text=True, timeout=20)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("total 4 counted, 0 free; GitHub Used 101; unseen 97", p.stdout)
            self.assertLess(p.stdout.index("largest poll"), p.stdout.index("smaller"))
        self.assertNotIn("earlier windows", p.stdout)
        self.assertEqual(before, (f.read_bytes(), f.stat().st_mtime_ns,
                                  sorted(p.name for p in self.directory.iterdir())))

    def report(self, *flags):
        return subprocess.run([sys.executable, str(CORE / "bin/regatta"), "gh-calls", *flags],
                              capture_output=True, text=True, timeout=20)

    def test_a_window_that_has_reset_is_named_and_can_be_read(self):
        past = int(time.time()) - 1200
        with patch.object(sys, "argv", ["spender", "sweep"]):
            gh_calls.record(self.directory, 200, "/user", dict(self.h, **{"X-RateLimit-Reset": str(past)}))
        out = self.report().stdout
        self.assertIn("no observations for this window", out)
        self.assertIn("reset %d (" % past, out.split("earlier windows")[1])
        self.assertNotIn("spender", out)
        self.assertIn("spender sweep", self.report("--hour", str(past)).stdout)

    def test_a_busy_record_is_waited_for_and_a_damaged_one_is_said(self):
        self.call(200, self.h)
        f = self.directory / "calls.sqlite3"
        db = sqlite3.connect(str(f), check_same_thread=False)
        db.execute("BEGIN EXCLUSIVE")
        timer = threading.Timer(0.3, db.rollback)
        timer.start()
        try:
            self.assertEqual(len(self.rows()), 1)
        finally:
            timer.join()
            db.close()
        f.write_bytes(b"not a database" * 100)
        p = self.report()
        self.assertEqual((p.returncode, p.stdout), (1, ""))
        self.assertIn("could not be read", p.stderr)


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        SCRATCH.cleanup()
