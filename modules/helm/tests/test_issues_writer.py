"""Queue-issues S3: job issues and lines against an in-memory GitHub, with private config."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import re
import sys
import tempfile
import unittest
import urllib.parse
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))

SANDBOX = tempfile.TemporaryDirectory(prefix="issues-writer-")
Path(SANDBOX.name, "regatta").mkdir()
Path(SANDBOX.name, "regatta/guarded").write_text("")
ENV = patch.dict(os.environ, {"REGATTA_CONFIG": SANDBOX.name, "HOME": SANDBOX.name,
                              "CLAUDE_REPOS_JSON": str(Path(SANDBOX.name) / "registry.json")})
ENV.start()
for _k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_HOOK_NO_GITHUB",
           "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "PLAN_NO_GH", "HELM_MACHINE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "HELM_ISSUES_STATE", "HELM_ISSUES_DQ"):
    os.environ.pop(_k, None)

import issues  # noqa: E402
import issues_writer as w  # noqa: E402

REPO = "acme/logbook"
DAY = "2026-11-14"
T0 = 1794700000   # 2026-11-14 in San Francisco and UTC alike (an afternoon)
MENTION = re.compile(r"(?<!\w)@[A-Za-z0-9]", re.ASCII)   # GitHub: a non-ASCII letter before `@` is no word
ISSUE_PATH = re.compile(r"(?i)(?:issues|pull)/\d")

READ_MOVES = w.read_moves   # the real one: Base puts a stand-in for it
REAL_GUARDED = w.helmlib.guarded
REAL_GUARD_UNREAD = w.helmlib.guard_unread

class Hub:
    """GitHub's issues REST road, in memory: creates, comments and sub-issues; failures injected per call."""

    def __init__(self):
        self.issues, self.calls, self.fail = {}, [], []

    def request(self, method, url, headers, body=None):
        u = urllib.parse.urlsplit(url)
        path = u.path
        self.calls.append((method, path, body))
        for i, (m, pat, st, hdrs) in enumerate(self.fail):
            if m == method and re.search(pat, path):
                self.fail.pop(i)
                return st, {"message": "no"}, hdrs
        base = "/repos/%s/issues" % REPO
        if method == "POST" and path == base:
            n = len(self.issues) + 1
            self.issues[n] = {"number": n, "id": 1000 + n, "title": body["title"], "body": body["body"],
                              "labels": list(body.get("labels") or []), "state": "open", "state_reason": None,
                              "comments": [], "subs": [], "updated_at": "2026-11-14T20:00:00Z"}
            return 201, self.view(n), {}
        m = re.fullmatch(re.escape(base) + r"/(\d+)(/comments|/sub_issues)?", path)
        if not m or int(m.group(1)) not in self.issues:
            return 404, {"message": "Not Found"}, {}
        it = self.issues[int(m.group(1))]
        if m.group(2) == "/comments":
            if method == "POST":
                it["comments"].append(body["body"])
                return 201, {"id": len(it["comments"])}, {}
            return 200, [{"body": b} for b in it["comments"]], {}
        if m.group(2) == "/sub_issues":
            if body["sub_issue_id"] in it["subs"]:
                return 422, {"message": "already"}, {}
            it["subs"].append(body["sub_issue_id"])
            return 201, self.view(it["number"]), {}
        raise AssertionError("unexpected GitHub call: %s %s" % (method, path))

    def view(self, n):
        it = self.issues[n]
        return {"number": n, "id": it["id"], "title": it["title"], "body": it["body"], "state": it["state"],
                "labels": [{"name": x} for x in it["labels"]], "updated_at": it.get("updated_at"),
                "created_at": it.get("created_at") or it.get("updated_at"), "state_reason": it.get("state_reason")}

    def find(self, kind, key):
        tag = "<!-- helm-issues %s %s -->" % (kind, key)
        return next((it for it in self.issues.values() if tag in it["body"]), None)

    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]

    def texts(self):
        out = []
        for it in self.issues.values():
            out += [it["title"], it["body"]] + it["comments"]
        return out


def L(index, at, move, host="mac-b", day=DAY, **kw):
    return dict({"day": day, "host": host, "index": index, "at": at, "move": move, "uid": "u%d%s" % (index, host)}, **kw)


def put(index, at, eid, branch="claude/mac-b/2026-11-14-harbour-s3", kind="build", steps=None, host="mac-b", **kw):
    return L(index, at, "put", host=host, id=eid, job_id=eid, kind=kind, priority="high", repo="acme-app",
             branch=branch, state="queued", key="fleet:acme-app--x", steps=steps, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="iw-")
        self.cfg = Path(SANDBOX.name)   # the core read its config dir at import: the keys go there
        (self.cfg / "helm").mkdir(parents=True, exist_ok=True)
        (self.cfg / "helm/ships-repo").write_text(REPO + "\n")
        (self.cfg / "helm/issues-host").write_text("mac-a\n")
        (self.cfg / "helm/issues-armed").write_text("yes\n")
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"repos": {}, "scopes": {}}))
        self.hub = Hub()
        self.rows = []
        self.clock = [T0 + 100]
        self.out = []
        self.err = []
        self.guarded = set()
        env = {"HELM_ISSUES_STATE": str(Path(self.tmp.name, "state")),
               "HELM_MACHINE_TOKEN": "t-bot", "HELM_GITHUB_API": "http://127.0.0.1:9"}
        for p in (patch.dict(os.environ, env),
                  patch.object(issues, "request", self.hub.request),
                  patch.object(w, "read_moves", lambda since: list(self.rows)),
                  patch.object(w, "now", lambda: self.clock[0]),
                  patch.object(w.time, "sleep", lambda s: None),
                  patch.object(w, "this_host", lambda: "mac-a"),
                  patch.object(w.helmlib, "guard_unread", lambda *a, **k: False),
                  patch.object(w.helmlib, "guarded", lambda repo, **k: repo in self.guarded)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def run_pass(self):
        return w.run_pass(out=self.out.append, err=self.err.append)

    def state(self):
        return json.loads(Path(self.tmp.name, "state", "state.json").read_text())

    def arm(self, rows=()):
        """The first pass at T0 (the cursor at the tip), the clock then at T0 + 100."""
        self.rows = list(rows)
        self.clock[0] = T0
        self.assertEqual(self.run_pass(), 0)
        self.clock[0] = T0 + 100
        self.hub.calls.clear()


class TestArming(Base):
    def test_first_pass_arms_at_the_tip_and_writes_nothing(self):
        self.rows = [put(0, T0, "e0"), L(1, T0 + 5, "claim", id="e0", state="claimed", claimed_by="node-a")]
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.calls, [])
        self.assertEqual(self.state()["jobs"], {})
        st = self.state()
        self.assertEqual(st["cursor"], {DAY + "/mac-b": 2})
        self.assertEqual(st["ids"], {"e0": {"job": "acme-app|claude/mac-b/2026-11-14-harbour-s3|build", "at": T0}})
        self.assertIn("armed at the log's tip", self.out[0])
        # the history is never written: a later pass with the same rows writes nothing
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.calls, [])
        self.assertEqual(self.state()["jobs"], {})


    def test_a_torn_registry_gives_no_token(self):
        with patch.object(w.helmlib._common(), "read_registry", lambda *a, **k: (None, True)), \
                patch.dict(os.environ, {"GH_TOKEN": "t-own"}):
            os.environ.pop("HELM_MACHINE_TOKEN", None)
            self.assertIsNone(w.machine_token())
            self.assertEqual(self.run_pass(), 4)
        self.assertEqual(self.hub.calls, [])


    def test_a_registry_naming_no_machine_account_gives_no_fallback_token(self):
        reg = {"repos": {}, "scopes": {}}
        with patch.object(w.helmlib._common(), "read_registry", lambda *a, **k: (reg, False)), \
                patch.object(issues, "git_credentials", lambda: [("owner", "t-cred")]), \
                patch.dict(os.environ, {"GH_TOKEN": "t-own"}):
            os.environ.pop("HELM_MACHINE_TOKEN", None)
            self.assertIsNone(w.machine_token())   # never the owner's credential or GH_TOKEN
            self.assertEqual(self.run_pass(), 4)
            os.environ["HELM_MACHINE_TOKEN"] = "t-bot"
            self.assertEqual(w.machine_token(), "t-bot")   # the machine's own token, set by name, still serves
        self.assertEqual(self.hub.calls, [])


    def test_not_the_issues_host_refuses(self):
        with patch.object(w, "this_host", lambda: "mac-c"):
            self.assertEqual(self.run_pass(), 3)
        self.assertIn("runs on mac-a", self.err[0])
        self.assertEqual(self.hub.calls, [])


    def test_a_guard_list_that_does_not_read_writes_nothing(self):
        with patch.object(w.helmlib, "guard_unread", lambda *a, **k: True):
            self.assertEqual(self.run_pass(), 4)
        self.assertEqual(self.hub.calls, [])


class TestStateFile(Base):
    """A state file that exists but does not read stops the pass: re-arming over it would drop its pending lines."""

    def armed_with_a_day(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1")]
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.state()["days"], {DAY: {"n": 1, "id": 1001}})
        self.hub.calls.clear()
        return Path(self.tmp.name, "state", "state.json")

    def assert_refused(self, path, before):
        self.rows.append(L(1, T0 + 60, "claim", id="e1", state="claimed", claimed_by="node-a"))
        self.assertEqual(self.run_pass(), 4)
        self.assertEqual(self.hub.calls, [])
        self.assertEqual(path.read_bytes(), before)
        self.assertIn("the state does not read", self.err[-1])

    def test_a_torn_state_writes_nothing_and_keeps_the_file(self):
        path = self.armed_with_a_day()
        path.write_bytes(path.read_bytes()[:-20])
        self.assert_refused(path, path.read_bytes())

    def test_a_state_with_a_key_of_the_wrong_type_writes_nothing(self):
        path = self.armed_with_a_day()
        st = self.state()
        st["days"] = []
        path.write_text(json.dumps(st))
        self.assert_refused(path, path.read_bytes())

    def test_a_state_with_no_readable_repo_writes_nothing(self):
        for repo in (None, 5, ""):
            with self.subTest(repo=repo):
                path = self.armed_with_a_day() if repo is None else Path(self.tmp.name, "state", "state.json")
                st = json.loads(path.read_text())
                if repo is None:
                    del st["repo"]
                else:
                    st["repo"] = repo
                path.write_text(json.dumps(st))
                self.assert_refused(path, path.read_bytes())
                self.rows.pop()

    def test_a_state_of_another_version_writes_nothing(self):
        path = self.armed_with_a_day()
        st = self.state()
        st["v"] = 1
        path.write_text(json.dumps(st))
        self.assert_refused(path, path.read_bytes())

    def test_a_state_that_cannot_be_opened_writes_nothing(self):
        path = self.armed_with_a_day()
        before = path.read_bytes()
        real = Path.read_text

        def refuse(p, *a, **k):
            if p == path:
                raise PermissionError(13, "denied")
            return real(p, *a, **k)

        with patch.object(Path, "read_text", refuse):
            self.assert_refused(path, before)

    def test_a_state_for_another_ships_repo_re_arms(self):
        path = self.armed_with_a_day()
        st = self.state()
        st["repo"] = "acme/other"
        path.write_text(json.dumps(st))
        self.assertEqual(self.run_pass(), 0)
        self.assertIn("armed at the log's tip", self.out[-1])
        self.assertEqual(self.state()["repo"], REPO)
        self.assertEqual(self.state()["days"], {})


class TestRealGuards(Base):
    def check_member(self, member, registered=False):
        repo = "unlisted-app"
        reg = {"repos": {repo: {}} if registered else {}, "scopes": {
            "open": {"repos": ["*"]}, "qz-sealed": {"confidential": True, "repos": [member]}}}
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps(reg))
        common = w._common()
        self.assertTrue(common.confidential_takes(reg, repo))
        self.assertFalse(REAL_GUARD_UNREAD(fresh=True))
        if not registered:
            self.assertFalse(REAL_GUARDED(repo), "expanded roots cannot see this unregistered member")
        with patch.object(w.helmlib, "guarded", REAL_GUARDED), patch.object(w.helmlib, "guard_unread", REAL_GUARD_UNREAD):
            self.arm()
            self.rows = [dict(put(0, T0 + 50, "e1"), repo=repo),
                         L(1, T0 + 60, "word", id="e1", state="parked", why="a private reason")]
            with patch.object(common, "read_registry", wraps=common.read_registry) as read:
                self.assertEqual(self.run_pass(), 0, self.err)
                self.assertEqual(read.call_count, 1, "scope checks and token selection share one validated snapshot")
        self.assertEqual(self.hub.calls, [])
        self.assertIn("2 of guarded repos skipped", self.out[-1])

    def test_unregistered_confidential_literal_member_is_skipped(self):
        self.check_member("unlisted-app")

    def test_unregistered_confidential_glob_member_is_skipped(self):
        self.check_member("unlisted-*")

    def test_registered_confidential_member_is_still_skipped(self):
        self.check_member("unlisted-app", registered=True)

    def test_unreadable_scope_policy_refuses_the_entire_pass(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1")]
        for text in ("{", '{"repos":{},"scopes":[]}',
                     '{"repos":{},"scopes":{"qz-sealed":{"confidential":true,"repos":"unlisted-*"}}}'):
            Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(text)
            with self.subTest(text=text), patch.object(w.helmlib, "guarded", REAL_GUARDED), \
                    patch.object(w.helmlib, "guard_unread", REAL_GUARD_UNREAD):
                self.assertEqual(self.run_pass(), 4)
                self.assertEqual(self.hub.calls, [])


class TestJobs(Base):
    def test_a_partial_pass_keeps_sent_lines_beyond_a_gap(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1", branch="claude/x"), put(1, T0 + 51, "e2", branch="claude/y"),
                     L(2, T0 + 52, "claim", id="e1", state="claimed")]
        self.hub.fail.append(("POST", r"/issues/3/comments$", 502, {}))
        self.assertEqual(self.run_pass(), 5)
        self.assertEqual(self.state()["cursor"][DAY + "/mac-b"], 1)
        self.assertEqual(self.state()["sent"], [DAY + "/mac-b:2"])
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.state()["cursor"][DAY + "/mac-b"], 3)
        self.assertEqual(self.state()["sent"], [])
        self.assertEqual(len(self.hub.find("job", "acme-app|claude/x|build")["comments"]), 1)
        self.hub.calls.clear()
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.calls, [])

    def test_a_stepless_put_opens_its_day_and_its_job(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1")]
        self.assertEqual(self.run_pass(), 0)
        day = self.hub.find("jobs-day", DAY)
        job = self.hub.find("job", "acme-app|claude/mac-b/2026-11-14-harbour-s3|build")
        self.assertEqual(day["labels"], ["jobs-day"])
        self.assertEqual(job["labels"], ["job", "queued"])
        self.assertEqual(day["subs"], [job["id"]])
        self.assertEqual(len(job["comments"]), 1)
        self.assertIn("put · build · high · from mac-b", job["comments"][0])
        self.assertTrue(job["comments"][0].endswith("<!-- moves %s/mac-b:0 -->" % DAY))
        self.assertIn("implements no step: listed in #%d" % day["number"], job["body"])
        self.assertEqual(self.state()["cursor"][DAY + "/mac-b"], 1)


    def test_one_comment_per_job_per_pass(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "claim", id="e1", state="claimed", claimed_by="node-a", n=3),
                     L(2, T0 + 70, "start", id="e1", state="running", host="node-a")]
        self.run_pass()
        job = self.hub.find("job", "acme-app|claude/mac-b/2026-11-14-harbour-s3|build")
        self.assertEqual(len(job["comments"]), 1)
        self.assertEqual(len(job["comments"][0].splitlines()), 4)   # three lines and the marker
        self.assertIn("claimed · node-a · lease 3", job["comments"][0])
        # a later move: one more comment
        self.rows.append(L(3, T0 + 90, "word", id="e1", state="parked", was="running", why="parked by a person"))
        self.run_pass()
        self.assertEqual(len(job["comments"]), 2)
        self.assertIn("parked by a person", job["comments"][1])


    def test_lines_of_jobs_never_put_since_the_arming_pass_by(self):
        self.arm([put(0, T0, "old")])
        self.rows.append(L(1, T0 + 50, "claim", id="nobody", state="claimed"))
        self.run_pass()
        self.assertEqual(self.hub.writes(), [])
        self.assertEqual(self.state()["cursor"][DAY + "/mac-b"], 2)


    def test_a_guarded_repo_is_skipped_and_counted(self):
        self.arm()
        self.guarded.add("acme-app")
        self.rows = [put(0, T0 + 50, "e1")]
        self.run_pass()
        self.assertEqual(self.hub.writes(), [])
        self.assertIn("1 of guarded repos skipped", self.out[-1])
        self.assertEqual(self.state()["cursor"][DAY + "/mac-b"], 1)


    def test_nothing_written_holds_a_mention(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1", branch="claude/x/@someone-fix"),
                     L(1, T0 + 60, "word", id="e1", state="parked", why="ask @owner, or see a@b, or `x`@lead")]
        self.run_pass()
        texts = self.hub.texts()
        self.assertTrue(texts)
        self.assertEqual([t for t in texts if MENTION.search(t)], [])
        self.assertTrue(any("@\u200bowner" in t for t in texts))
        self.assertTrue(any("\\`x\\`@\u200blead" in t for t in texts))   # after a closing backtick too
        labels = {x for it in self.hub.issues.values() for x in it["labels"]}
        self.assertTrue(labels <= set(issues.LABEL_NAMES))   # G4: no alarm label, nothing but its own
        self.assertNotIn("/projects", " ".join(c[1] for c in self.hub.calls))   # a job's issue never on the Project


    def test_an_issue_reference_in_queue_text_links_nothing(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "word", id="e1", state="parked", why="PR #970 is held; see acme/app#12 and &#38;")]
        self.run_pass()
        comments = " ".join(c for it in self.hub.issues.values() for c in it["comments"])
        self.assertIn("PR #\u200b970", comments)
        self.assertIn("acme/app#\u200b12", comments)
        self.assertIsNone(re.search(r"#\d", comments.replace("&#38;", "")))
        job = self.hub.find("job", "acme-app|claude/mac-b/2026-11-14-harbour-s3|build")
        self.assertRegex(job["body"], r"listed in #\d+")   # the writer's own link to its day issue is kept

    def test_issue_and_pr_urls_in_queue_text_are_not_link_targets(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "word", id="e1", state="parked",
                       why="https://github.com/acme/logbook/issues/970 [PR](https://github.com/acme/app/pull/34)"),
                     L(2, T0 + 70, "word", id="e1", state="parked",
                       why="<http://www.github.com/acme/app/issues/12> [issue](<https://GitHub.com/acme/app/issues/13>)")]
        self.assertEqual(self.run_pass(), 0)
        posts = [body["body"] for method, path, body in self.hub.calls if method == "POST" and path.endswith("/comments")]
        self.assertEqual(len(posts), 1)
        self.assertNotRegex(posts[0], r"(?i)https?://(?:www\.)?github\.com/")
        self.assertNotRegex(posts[0], ISSUE_PATH)   # GitHub links the path itself, wherever it stands
        self.assertIn("github.com /acme/logbook/issues/\u200b970", posts[0])
        self.assertIn("\\[PR\\](github.com /acme/app/pull/\u200b34)", posts[0])
        self.assertIn("\\<github.com /acme/app/issues/\u200b12\\>", posts[0])
        self.assertIn("\\[issue\\](\\<github.com /acme/app/issues/\u200b13\\>)", posts[0])
        job = self.hub.find("job", "acme-app|claude/mac-b/2026-11-14-harbour-s3|build")
        self.assertRegex(job["body"], r"listed in #\d+")

    def test_markdown_destination_variants_are_literal_queue_text(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "word", id="e1", state="parked",
                       why="[PR](//github.com/acme/app/pull/34) [issue](https&#58;//github.com/acme/app/issues/12)"),
                     L(2, T0 + 70, "word", id="e1", state="parked",
                       why=r"[escaped](https\://github.com/acme/app/issues/13)")]
        self.assertEqual(self.run_pass(), 0)
        posts = [body["body"] for method, path, body in self.hub.calls if method == "POST" and path.endswith("/comments")]
        self.assertEqual(len(posts), 1)
        self.assertIn("\\[PR\\](github.com /acme/app/pull/\u200b34)", posts[0])
        self.assertIn("\\[issue\\](github.com /acme/app/issues/\u200b12)", posts[0])
        self.assertIn(r"\[escaped\](", posts[0])
        self.assertNotIn("//github.com", posts[0])
        self.assertNotRegex(posts[0], ISSUE_PATH)

    def test_bare_and_port_url_spellings_autolink_nothing(self):
        # GFM's extended autolinks take a bare `www.` and any host after `://`, a port included (build review, round 3).
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "word", id="e1", state="parked",
                       why="www.github.com/acme/app/issues/12 https://github.com:443/acme/app/pull/34"),
                     L(2, T0 + 70, "word", id="e1", state="parked",
                       why="https://github.com./acme/app/issues/5 WWW.example.com/a ftp://example.com/b see /pull/7")]
        self.assertEqual(self.run_pass(), 0)
        posts = [body["body"] for method, path, body in self.hub.calls if method == "POST" and path.endswith("/comments")]
        self.assertEqual(len(posts), 1)
        self.assertIn("github.com /acme/app/issues/\u200b12", posts[0])
        self.assertIn("github.com /acme/app/pull/\u200b34", posts[0])
        self.assertNotRegex(posts[0], r"(?i)://|www\.")   # no scheme or www. left for an autolink to start at
        self.assertNotRegex(posts[0], ISSUE_PATH)   # `/pull/7` links the ships repo's own PR

    def test_an_address_in_queue_text_is_no_email_autolink(self):
        self.arm()
        at = "@"   # spelled apart: the publish gate reads a literal address as one
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "word", id="e1", state="parked",
                       why="mail ops" + at + "example.co or mailto:x" + at + "y.io, https://u:p" + at + "h.io/x")]
        self.assertEqual(self.run_pass(), 0)
        posts = [body["body"] for method, path, body in self.hub.calls if method == "POST" and path.endswith("/comments")]
        self.assertEqual(len(posts), 1)
        self.assertIn("ops" + at + "\u200bexample.co", posts[0])
        self.assertNotRegex(posts[0], r"[\w.+-]@[A-Za-z0-9]")   # GFM's email autolink needs a domain character after `@`

    def test_a_gh_reference_and_a_mention_after_a_non_ascii_letter_link_nothing(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "word", id="e1", state="parked", why="blocked on GH-12 and gh-34; café@owner please look; éGH-56 жgh-78 日GH-90")]
        self.assertEqual(self.run_pass(), 0)
        posts = [body["body"] for method, path, body in self.hub.calls if method == "POST" and path.endswith("/comments")]
        self.assertEqual(len(posts), 1)
        self.assertNotRegex(posts[0], r"(?i)(?<![A-Za-z0-9_])gh-\d")   # GitHub's word test before `GH-` is ASCII
        self.assertIn("café@\u200bowner", posts[0])
        self.assertFalse(w.MENTION_RE.search("café@\u200bowner"))
        self.assertTrue(w.MENTION_RE.search("café@owner"))   # call()'s guard reads the same regex

    def test_a_lease_that_is_not_a_number_is_left_out(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "claim", id="e1", state="claimed", n="@owner"),
                     L(2, T0 + 70, "claim", id="e1", state="claimed", n=3)]
        self.assertEqual(self.run_pass(), 0)
        posts = [body["body"] for method, path, body in self.hub.calls if method == "POST" and path.endswith("/comments")]
        self.assertEqual(len(posts), 1)
        self.assertNotIn("lease @", posts[0])
        self.assertIn("lease 3", posts[0])


class TestFinishReview(Base):
    JOB = "acme-app|claude/mac-b/2026-11-14-harbour-s3|build"

    def test_a_claim_sorted_ahead_of_its_put_is_written(self):
        self.arm()
        self.rows = [L(0, T0 + 50, "claim", host="node-a", id="e1", state="claimed", claimed_by="node-a"),
                     put(0, T0 + 50, "e1", host="mac-b")]
        self.run_pass()
        job = self.hub.find("job", self.JOB)
        comment = job["comments"][0]
        self.assertLess(comment.index("put ·"), comment.index("claimed ·"))
        self.assertTrue(comment.endswith("<!-- moves %s/mac-b:0 %s/node-a:0 -->" % (DAY, DAY)))
        self.assertEqual(self.state()["cursor"]["%s/node-a" % DAY], 1)

    def test_a_same_second_reput_follows_the_previous_departure(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "old"),
                     L(1, T0 + 50, "depart", id="old", action="removed", state="running"),
                     put(2, T0 + 50, "new")]
        self.assertEqual(self.run_pass(), 0)
        comments = [body["body"] for method, path, body in self.hub.calls if method == "POST" and path.endswith("/comments")]
        self.assertEqual(len(comments), 1)
        self.assertEqual([line.rsplit("`", 2)[1] for line in comments[0].splitlines()[:-1]], ["old", "old", "new"])
        self.assertTrue(comments[0].endswith("<!-- moves %s/mac-b:0 %s/mac-b:1 %s/mac-b:2 -->" % (DAY, DAY, DAY)))

    def test_cross_host_repair_keeps_the_put_files_prior_departure(self):
        self.arm()
        self.rows = [L(0, T0 + 50, "claim", host="node-a", id="new", state="claimed"),
                     put(0, T0 + 40, "old"),
                     L(1, T0 + 50, "depart", id="old", action="removed", state="running"),
                     put(2, T0 + 50, "new")]
        self.assertEqual(self.run_pass(), 0)
        comment = self.hub.find("job", self.JOB)["comments"][0]
        self.assertEqual([line.rsplit("`", 2)[1] for line in comment.splitlines()[:-1]], ["old", "old", "new", "new"])
        self.assertTrue(comment.endswith("<!-- moves %s/mac-b:0 %s/mac-b:1 %s/mac-b:2 %s/node-a:0 -->" % (DAY, DAY, DAY, DAY)))


class TestFinishReviewRound2(Base):
    JOB = "acme-app|claude/mac-b/2026-11-14-harbour-s3|build"

    def test_a_put_another_host_writes_while_the_arming_reads_is_written(self):
        # The arming's read takes seconds; a new file's put stamped inside it is no history (round 2 of this build).
        self.rows = [L(0, T0 - 30, "claim", id="old", state="claimed")]
        self.clock[0] = T0 - 6
        real = w.read_moves

        def slow(since):
            self.clock[0] = T0   # the read ends six seconds later
            return real(since)
        with patch.object(w, "read_moves", slow):
            self.assertEqual(self.run_pass(), 0)
        self.clock[0] = T0 + 100
        self.rows += [put(0, T0 - 3, "e9", host="node-a"), L(1, T0 + 40, "claim", host="node-a", id="e9", state="claimed")]
        self.assertEqual(self.run_pass(), 0)
        self.assertIsNotNone(self.hub.find("job", self.JOB))

    def test_a_line_stamped_before_the_arming_in_a_file_it_read_is_written(self):
        self.rows = [L(0, T0 - 30, "claim", id="old", state="claimed")]
        self.clock[0] = T0
        self.run_pass()
        armed = self.state()["armed_at"]
        self.clock[0] = T0 + 100
        self.rows.append(put(1, armed - 5, "e1"))
        self.run_pass()
        self.assertIsNotNone(self.hub.find("job", self.JOB))


class TestFinishLanding(Base):
    """The landing review of this step (queue-issues S3's /finish, round 1)."""

    def test_a_repo_only_the_registry_guarded_list_names_is_skipped(self):
        reg = {"guarded": ["acme-app"], "repos": {"acme-app": {}}, "scopes": {}}
        Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps(reg))
        self.assertFalse(REAL_GUARDED("acme-app", include_scopes=False), "the narrow road misses the registry list")
        with patch.object(w.helmlib, "guarded", REAL_GUARDED), patch.object(w.helmlib, "guard_unread", REAL_GUARD_UNREAD):
            self.arm()
            self.rows = [put(0, T0 + 50, "e1"), L(1, T0 + 60, "word", id="e1", state="parked", why="a private reason")]
            self.assertEqual(self.run_pass(), 0, self.err)
        self.assertEqual(self.hub.writes(), [])
        self.assertIn("2 of guarded repos skipped", self.out[-1])

    def test_a_registry_guarded_list_that_does_not_read_refuses_the_pass(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1")]
        for bad in ("acme-app", ["acme-app", 3], {"acme-app": True}):
            Path(os.environ["CLAUDE_REPOS_JSON"]).write_text(json.dumps({"guarded": bad, "repos": {}, "scopes": {}}))
            with self.subTest(bad=bad):
                self.assertEqual(self.run_pass(), 4)
                self.assertEqual(self.hub.writes(), [])

    def test_an_odd_backtick_in_a_why_keeps_every_later_code_span(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"),
                     L(1, T0 + 60, "word", id="e1", state="parked", why="parked: `ask relay fai"),
                     L(2, T0 + 70, "word", id="e1", state="queued", why="requeued")]
        self.assertEqual(self.run_pass(), 0)
        comment = self.hub.find("job", "acme-app|claude/mac-b/2026-11-14-harbour-s3|build")["comments"][0]
        for line in comment.splitlines()[:-1]:
            self.assertEqual(len(re.findall(r"(?<!\\)`", line)) % 2, 0, line)
            self.assertRegex(line, r"^`\d\d:\d\d`")
        self.assertIn("parked: \\`ask relay fai", comment)

    def test_a_line_with_odd_field_types_is_skipped_and_later_lines_written(self):
        self.arm()
        # read_moves turns a line with odd field types into this marker (the next case); the pass skips it once
        odd = [{"index": i, "day": DAY, "host": "mac-b", "malformed": True} for i in (1, 2, 3)]
        self.rows = [put(0, T0 + 50, "e1")] + odd + [
            L(4, T0 + 60, "word", id="e1", state="parked", why="parked by a person")]
        self.assertEqual(self.run_pass(), 0, self.err)
        comment = self.hub.find("job", "acme-app|claude/mac-b/2026-11-14-harbour-s3|build")["comments"][0]
        self.assertIn("parked by a person", comment)
        self.assertEqual(self.state()["cursor"][DAY + "/mac-b"], 5)
        self.assertIn("3 of jobs this writer never saw put", self.out[-1])
        self.hub.calls.clear()
        self.assertEqual(self.run_pass(), 0)   # the next pass meets nothing again
        self.assertEqual(self.hub.writes(), [])

    def test_read_moves_marks_odd_lines_and_drops_hostless_ones(self):
        good = put(0, T0, "e1")
        lines = [good, L(1, T0, "set", id="e1", fields=3), L(2, T0, "put", kind=["build"], id="e2"),
                 L(3, T0, "put", id={"x": 1}), dict(L(4, T0, "claim", id="e1"), host=None),
                 {k: v for k, v in L(5, T0, "claim", id="e1").items() if k != "host"}, L(6, "soon", "claim")]
        answer = subprocess.CompletedProcess([], 0, "".join(json.dumps(x) + "\n" for x in lines), "")
        with patch.dict(os.environ, {"HELM_ISSUES_DQ": "/stub/dispatch-queue"}), \
                patch.object(w.subprocess, "run", return_value=answer):
            got = READ_MOVES(T0)
        self.assertEqual(got[0], good)
        self.assertEqual([(x["index"], x.get("malformed")) for x in got[1:]],
                         [(1, True), (2, True), (3, True), (6, True)])

    def test_a_branch_holding_a_bar_keeps_its_branch_and_kind(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1", branch="claude/a|b")]
        self.assertEqual(self.run_pass(), 0)
        job = self.hub.find("job", "acme-app|claude/a|b|build")
        self.assertEqual(job["title"], "Job: build of claude/a|b")
        self.assertIn("Job: build of `claude/a|b` in `acme-app`", job["body"])


class TestLimits(Base):
    def test_writes_go_one_a_second(self):
        slept = []
        with patch.object(w.time, "sleep", slept.append):
            self.arm()
            self.rows = [put(0, T0 + 50, "e1")]
            self.run_pass()
        self.assertGreaterEqual(len(slept), 3)   # day, job, sub-issue, comment: a wait before each after the first
        self.assertTrue(all(0 < s <= w.WRITE_GAP for s in slept))

    def test_a_clock_stepped_back_never_stretches_the_gap(self):
        slept = []
        with patch.object(w.time, "sleep", slept.append):
            self.arm()
            self.rows = [put(0, T0 + 50, "e1")]
            real = w.Writer.call

            def stepping(wr, *a, **k):
                out = real(wr, *a, **k)
                self.clock[0] -= 3600
                return out
            with patch.object(w.Writer, "call", stepping):
                self.run_pass()
        self.assertTrue(slept)
        self.assertTrue(all(0 < s <= w.WRITE_GAP for s in slept), slept)

    def test_a_malformed_zone_file_falls_back_to_utc(self):
        import zoneinfo
        tz = Path(self.tmp.name, "tz/America")
        tz.mkdir(parents=True)
        (tz / "Los_Angeles").write_bytes(b"TZif2" + b"\0" * 25)   # truncated: struct.error inside ZoneInfo
        zoneinfo.reset_tzpath([str(tz.parent)])
        zoneinfo.ZoneInfo.clear_cache()
        self.addCleanup(zoneinfo.reset_tzpath)
        self.addCleanup(zoneinfo.ZoneInfo.clear_cache)
        self.assertEqual(w.sf_day(T0), dt.datetime.fromtimestamp(T0, dt.timezone.utc).strftime("%Y-%m-%d"))
        self.assertTrue(w.sf_clock(T0).endswith("Z"))

    def test_every_refused_answer_keeps_the_unwritten_cursor(self):
        for status in (0, 301, 403, 404, 410, 422, 429, 502):
            with self.subTest(status=status):
                self.arm()
                self.rows = [put(0, T0 + 50, "e1")]
                self.hub.fail.append(("POST", r"/issues$", status, {}))
                self.assertEqual(self.run_pass(), 5)
                self.assertEqual(self.state()["cursor"].get(DAY + "/mac-b", 0), 0)
                self.assertEqual(self.hub.writes(), [("POST", "/repos/%s/issues" % REPO, self.hub.calls[-1][2])])
                self.assertEqual(self.run_pass(), 0)
                self.assertEqual(self.state()["cursor"][DAY + "/mac-b"], 1)
                self.hub.issues.clear()
                self.hub.calls.clear()
                Path(self.tmp.name, "state/state.json").unlink()

    def test_a_refused_comment_retries_without_recreating_issues(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1")]
        self.hub.fail.append(("POST", r"/comments$", 429, {}))
        self.assertEqual(self.run_pass(), 5)
        self.assertEqual(len(self.hub.issues), 2)
        self.assertEqual(self.state()["cursor"].get(DAY + "/mac-b", 0), 0)
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.hub.issues), 2)
        self.assertEqual(sum(len(i["comments"]) for i in self.hub.issues.values()), 1)


class TestPassInputs(Base):
    def test_unattended_and_unarmed_callers_never_read_moves_or_call_github(self):
        for name in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
                     "CLAUDE_HOOK_NO_GITHUB", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"):
            with self.subTest(name=name), patch.dict(os.environ, {name: "1"}), patch.object(w, "read_moves") as moves:
                self.assertEqual(self.run_pass(), 3)
                moves.assert_not_called()
        for value in (None, "no", "yes\nno", "YES"):
            key = self.cfg / "helm/issues-armed"
            key.unlink(missing_ok=True)
            if value is not None:
                key.write_text(value)
            with self.subTest(value=value), patch.object(w, "read_moves") as moves:
                self.assertEqual(self.run_pass(), 3)
                moves.assert_not_called()
        self.assertEqual(self.hub.calls, [])

    def test_a_locked_pass_reads_nothing(self):
        d = Path(self.tmp.name, "state")
        d.mkdir()
        with open(d / "pass.lock", "a") as lock, patch.object(w, "read_moves") as moves:
            w.fcntl.flock(lock, w.fcntl.LOCK_EX | w.fcntl.LOCK_NB)
            self.assertEqual(self.run_pass(), 0)
            moves.assert_not_called()
        self.assertEqual(self.hub.calls, [])

    def test_read_moves_uses_main_flags_and_fails_on_a_refusal(self):
        answer = subprocess.CompletedProcess([], 0, json.dumps(put(0, T0, "e1")) + "\n", "")
        with patch.dict(os.environ, {"HELM_ISSUES_DQ": "/stub/dispatch-queue"}), patch.object(w.subprocess, "run", return_value=answer) as run:
            self.assertEqual(READ_MOVES(T0), [put(0, T0, "e1")])
            self.assertEqual(run.call_args.args[0], ["/stub/dispatch-queue", "moves", "--json", "--since", str(T0)])
            answer.returncode = 2
            with self.assertRaises(w.Stop):
                READ_MOVES(T0)

    def test_the_console_routes_pass_and_rejects_an_unattended_run(self):
        cli = BIN.parent / "libexec/helm"
        env = dict(os.environ, REGATTA_UNATTENDED="1")
        r = subprocess.run([sys.executable, "-B", str(cli), "issues", "pass"], env=env,
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("unattended", r.stderr)

    def test_a_branch_in_its_code_span_is_the_branch(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1", branch="claude/x/2026-11-14-fix-gh-12&co")]
        self.assertEqual(self.run_pass(), 0)
        jobs = [i for i in self.hub.issues.values() if "job" in i["labels"]]
        self.assertEqual(len(jobs), 1)
        self.assertIn("of `claude/x/2026-11-14-fix-gh-12&co` in `acme-app`", jobs[0]["body"])
        # a title is plain text on GitHub: no Markdown escape shows in it, and `GH-12` still links nothing
        self.assertEqual(jobs[0]["title"], "Job: build of claude/x/2026-11-14-fix-gh\u200b-12&co")

    def test_a_branch_holding_a_comment_end_keeps_its_marker_whole(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1", branch="claude/x-->#12%")]
        self.assertEqual(self.run_pass(), 0)
        jobs = [i for i in self.hub.issues.values() if "job" in i["labels"]]
        self.assertEqual(len(jobs), 1)
        marker = "<!-- helm-issues job acme-app|claude/x--%3E#12%25|build -->"
        self.assertIn(marker, jobs[0]["body"])
        self.assertEqual(jobs[0]["body"].count("<!--"), 1)   # the branch's own `-->` sits in its code span, as text
        self.assertIn("`claude/x-->#12%`", jobs[0]["body"])
        self.assertTrue(jobs[0]["body"].endswith(marker))

    def test_an_at_in_a_branch_or_host_keeps_markers_and_repeats_nothing(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1", branch="claude/x/@ci-fix", host="x/@lead")]
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.run_pass(), 0)
        jobs = [i for i in self.hub.issues.values() if "job" in i["labels"]]
        self.assertEqual(len(jobs), 1)
        self.assertIn("<!-- helm-issues job acme-app|claude/x/%40ci-fix|build -->", jobs[0]["body"])
        self.assertEqual(len(jobs[0]["comments"]), 1)
        self.assertEqual([t for t in self.hub.texts() if MENTION.search(t)], [])


def tearDownModule():
    ENV.stop()
    SANDBOX.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=1)


