"""Queue-issues S3 and S7 to S10: job and step issues, lines and states, refusals and lost answers against an in-memory GitHub, with private config."""
import datetime as dt
import json
import os
from pathlib import Path
import plistlib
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
           "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CLAUDE_CODE_SESSION_ATTENDED", "PLAN_NO_GH", "HELM_MACHINE_TOKEN", "GH_TOKEN", "GITHUB_TOKEN", "HELM_ISSUES_STATE", "HELM_ISSUES_DQ"):
    os.environ.pop(_k, None)

import issues  # noqa: E402
import issues_timer as timer  # noqa: E402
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
    """GitHub's issues REST road, in memory: creates, comments, sub-issues, reads and states; failures injected per call."""

    def __init__(self):
        self.issues, self.calls, self.fail, self.gone = {}, [], [], {}   # gone: {number: what each call on it answers}
        self.queries, self.now = [], lambda: T0   # each listing's query; GitHub's clock
        self.said = []   # every comment's body, in turn

    def request(self, method, url, headers, body=None):
        u = urllib.parse.urlsplit(url)
        path = u.path
        self.calls.append((method, path, body))
        if path == "/repos/" + REPO:
            return 200, {"full_name": REPO, "has_issues": True}, {}
        for i, (m, pat, st, hdrs) in enumerate(self.fail):
            if m == method and re.search(pat, path):
                self.fail.pop(i)
                return st, {"message": "no"}, hdrs
        base = "/repos/%s/issues" % REPO
        if method == "GET" and path == base:
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            self.queries.append(q)
            hits = [self.view(n) for n in sorted(self.issues, reverse=True) if q["labels"] in self.issues[n]["labels"]
                    and q.get("state", "open") in ("all", self.issues[n]["state"]) and self.issues[n]["updated_at"] >= q.get("since", "")]
            if "after" in q:   # its cursor: opaque, and good for this listing alone
                assert "page" not in q, q
                at = int(q["after"].partition("=")[2])
            else:
                at = 100 * (int(q.get("page", 1)) - 1)
            link = {}
            if len(hits) > at + 100:
                link = {"link": '<https://elsewhere.example/repositories/1/issues?per_page=100&labels=%s&after=%s&page=2>; rel="next"'
                        % (q["labels"], urllib.parse.quote("Y3Vyc29y=%d" % (at + 100)))}
            return 200, hits[at:at + 100], link
        if method == "POST" and path == base:
            n = len(self.issues) + 1
            self.issues[n] = {"number": n, "id": 1000 + n, "title": body["title"], "body": body["body"],
                              "labels": list(body.get("labels") or []), "state": "open", "state_reason": None,
                              "comments": [], "subs": [], "created_at": self.stamp(), "updated_at": self.stamp()}
            return 201, self.view(n), {}
        if method == "GET" and path == base + "/comments":
            q = urllib.parse.parse_qs(u.query)
            assert (q["sort"], q["direction"]) == (["created"], ["desc"]), q
            at = 100 * (int(q["page"][0]) - 1)
            return 200, [{"body": b} for b in self.said[::-1][at:at + 100]], {}
        m = re.fullmatch(re.escape(base) + r"/(\d+)(/comments|/sub_issues|/events)?", path)
        if not m or int(m.group(1)) not in self.issues:
            return 404, {"message": "Not Found"}, {}
        if int(m.group(1)) in self.gone:
            return self.gone[int(m.group(1))], {"message": "gone"}, {}
        it = self.issues[int(m.group(1))]
        if method != "GET":
            it["updated_at"] = self.stamp()
        if m.group(2) == "/events":
            assert method == "GET", method
            return 200, [{"event": "reopened", "created_at": x} for x in it.get("reopened", [])], {}
        if m.group(2) == "/comments":
            if method == "POST":
                it["comments"].append(body["body"])
                self.said.append(body["body"])
                return 201, {"id": len(it["comments"])}, {}
            at = 100 * (int(urllib.parse.parse_qs(u.query)["page"][0]) - 1)
            return 200, [{"body": b} for b in it["comments"][at:at + 100]], {}
        if m.group(2) == "/sub_issues":
            old = next((x for x in self.issues.values() if body["sub_issue_id"] in x["subs"]), None)
            if old and (old is it or not body.get("replace_parent")):   # GitHub: one parent, unless told to replace it
                return 422, {"message": "already"}, {}
            if old:
                old["subs"].remove(body["sub_issue_id"])
            it["subs"].append(body["sub_issue_id"])
            return 201, self.view(it["number"]), {}
        if method == "PATCH":
            assert set(body) <= {"labels", "state", "state_reason", "body"}, body
            it["body"] = body.get("body", it["body"])
            if "labels" in body:
                it["labels"] = list(body["labels"])   # GitHub's PATCH replaces the whole set
            if body.get("state", it["state"]) != it["state"]:   # GitHub ignores a state_reason with no change of state
                it["state"], it["state_reason"] = body["state"], body.get("state_reason") if body["state"] == "closed" else "reopened"
                it["closed_at"] = self.stamp() if body["state"] == "closed" else None
                it.setdefault("reopened", []).extend([self.stamp()] if body["state"] == "open" else [])
        elif method != "GET":
            raise AssertionError("unexpected GitHub call: %s %s" % (method, path))
        return 200, self.view(it["number"]), {}

    def stamp(self):
        return dt.datetime.fromtimestamp(self.now(), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def view(self, n):
        it = self.issues[n]
        return {"number": n, "id": it["id"], "title": it["title"], "body": it["body"], "state": it["state"],
                "labels": [{"name": x} for x in it["labels"]], "updated_at": it["updated_at"],
                "created_at": it["created_at"], "closed_at": it.get("closed_at"), "comments": len(it["comments"]), "state_reason": it.get("state_reason")}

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
        self.rows, self.fresh = [], True   # FRESH False: the queue's home does not answer
        self.clock = [T0 + 100]
        self.hub.now = lambda: self.clock[0]
        self.out = []
        self.err = []
        self.guarded = set()
        env = {"HELM_ISSUES_STATE": str(Path(self.tmp.name, "state")),
               "HELM_MACHINE_TOKEN": "t-bot", "HELM_GITHUB_API": "http://127.0.0.1:9"}
        for p in (patch.dict(os.environ, env),
                  patch.object(issues, "request", self.hub.request),
                  patch.object(w, "read_moves", lambda since: (list(self.rows), self.fresh)),
                  patch.object(w, "now", lambda: self.clock[0]),
                  patch.object(w.time, "sleep", lambda s: None),
                  patch.object(w, "this_host", lambda: "mac-a"),
                  patch.object(w, "AWAY", 10 ** 9),   # a case's passes stand minutes apart: TestAway asks it as it is
                  patch.object(w.helmlib, "guard_unread", lambda *a, **k: False),
                  patch.object(w.helmlib, "guarded", lambda repo, **k: repo in self.guarded)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def run_pass(self, dry=False):
        return w.run_pass(dry=dry, out=self.out.append, err=self.err.append)

    def state(self, dry=False):
        return json.loads(Path(self.tmp.name, "state", "dry.json" if dry else "state.json").read_text())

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
        self.assertEqual({c[:2] for c in self.hub.calls}, {("GET", "/repos/%s/issues%s" % (REPO, x)) for x in ("", "/comments")})   # the rebuild's reads
        self.hub.calls.clear()
        st = self.state()
        self.assertEqual((st["jobs"], st["days"], st["steps"]), ({}, {}, {}))
        self.assertEqual(st["cursor"], {DAY + "/mac-b": 2})
        self.assertEqual(st["ids"], {"e0": {"job": "acme-app|claude/mac-b/2026-11-14-harbour-s3|build", "at": T0,
                                            "steps": []}})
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

    def test_the_registry_s_desk_beats_the_issues_host(self):
        reg = Path(os.environ["CLAUDE_REPOS_JSON"])
        here = w._common().host_name()
        with patch.object(w, "this_host", lambda: here):
            reg.write_text(json.dumps({"repos": {}, "scopes": {}, "roles": {"desk": [here]}}))
            self.assertEqual(w.config()[1:], (here, None))   # helm/issues-host still says mac-a
            (self.cfg / "helm/issues-host").write_text(here + "\n")
            for hosts in (["mac-b"], ["mac-b", here]):
                self.out.clear()
                reg.write_text(json.dumps({"repos": {}, "scopes": {}, "roles": {"desk": hosts}}))
                self.assertEqual(self.run_pass(), 0)
                self.assertEqual(len(self.out), 1)
                self.assertIn("role desk runs on mac-b", self.out[0])
            (self.cfg / "helm/issues-armed").unlink()   # a standby is not armed: still a skip, never a failure
            self.out.clear()
            self.assertEqual((self.run_pass(), len(self.out)), (0, 1))
            (self.cfg / "helm/issues-armed").write_text("yes\n")
            reg.write_text(json.dumps({"repos": {}, "scopes": {}, "roles": {"desk": []}}))
            self.assertNotEqual(self.run_pass(), 0)
            self.assertIn("role desk is closed", self.err[-1])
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
        self.assertEqual(self.state()["days"], {DAY: {"n": 1, "id": 1001, "open": True}})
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
        self.assertEqual([d["n"] for d in self.state()["days"].values()], [1])   # read again from its marker, no other repo's number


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
                self.assertEqual(read.call_count, 3, "the desk's line is two reads (skip, home); scope checks and token selection share one snapshot")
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
        self.assertIn("<!-- moves %s/mac-b:0 uids " % DAY, job["comments"][0].rpartition("\n")[2])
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
        self.assertEqual(job["labels"], ["job", "running"])   # the newest state, and one label for it
        # a later move: one more comment, the label moved
        self.rows.append(L(3, T0 + 90, "word", id="e1", state="parked", was="running", why="parked by a person"))
        self.run_pass()
        self.assertEqual(len(job["comments"]), 2)
        self.assertIn("parked by a person", job["comments"][1])
        self.assertEqual((job["state"], job["labels"]), ("open", ["job", "stopped"]))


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
        self.assertIn("<!-- moves %s/mac-b:0 %s/node-a:0 uids " % (DAY, DAY), comment.rpartition("\n")[2])
        self.assertEqual(job["labels"], ["job", "claimed"])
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
        self.assertIn("<!-- moves %s/mac-b:0 %s/mac-b:1 %s/mac-b:2 uids " % (DAY, DAY, DAY), comments[0].rpartition("\n")[2])

    def test_cross_host_repair_keeps_the_put_files_prior_departure(self):
        self.arm()
        self.rows = [L(0, T0 + 50, "claim", host="node-a", id="new", state="claimed"),
                     put(0, T0 + 40, "old"),
                     L(1, T0 + 50, "depart", id="old", action="removed", state="running"),
                     put(2, T0 + 50, "new")]
        self.assertEqual(self.run_pass(), 0)
        comment = self.hub.find("job", self.JOB)["comments"][0]
        self.assertEqual([line.rsplit("`", 2)[1] for line in comment.splitlines()[:-1]], ["old", "old", "new", "new"])
        self.assertIn("<!-- moves %s/mac-b:0 %s/mac-b:1 %s/mac-b:2 %s/node-a:0 uids " % (DAY, DAY, DAY, DAY), comment.rpartition("\n")[2])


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
            got, _ = READ_MOVES(T0)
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
        for status in (0, 301, 403, 404, 410, 429, 502):   # a 422 is the job's alone (TestRefusedWrites)
            with self.subTest(status=status):
                self.arm()
                self.rows = [put(0, T0 + 50, "e1")]
                self.hub.fail.append(("POST", r"/issues$", status, {}))
                self.assertEqual(self.run_pass(), 5)
                self.assertEqual(self.state()["cursor"].get(DAY + "/mac-b", 0), 0)
                self.assertEqual(self.hub.writes(), [("POST", "/repos/%s/issues" % REPO, self.hub.calls[-1][2])])
                self.clock[0] += w.NOT_BEFORE_DEFAULT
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
        self.clock[0] += w.NOT_BEFORE_DEFAULT
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.hub.issues), 2)
        self.assertEqual(sum(len(i["comments"]) for i in self.hub.issues.values()), 1)


class TestPassInputs(Base):
    def test_an_armed_host_writes_for_an_unattended_caller(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1")]
        with patch.dict(os.environ, {"REGATTA_UNATTENDED": "1"}):
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.hub.issues), 2)

    def test_an_unarmed_pass_never_reads_moves_or_calls_github(self):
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
            self.assertEqual(READ_MOVES(T0), ([put(0, T0, "e1")], True))
            self.assertEqual(run.call_args.args[0], ["/stub/dispatch-queue", "moves", "--json", "--cached-code", "--since", str(T0)])
            answer.returncode = 5   # the queue's home did not answer: this host's last fetch
            self.assertEqual(READ_MOVES(T0), ([put(0, T0, "e1")], False))
            answer.returncode = 2
            with self.assertRaises(w.Stop):
                READ_MOVES(T0)

    def test_the_console_routes_pass_and_an_unarmed_host_refuses(self):
        (self.cfg / "helm/issues-armed").unlink()
        cli = BIN.parent / "libexec/helm"
        env = dict(os.environ, REGATTA_UNATTENDED="1")
        r = subprocess.run([sys.executable, "-B", str(cli), "issues", "pass"], env=env,
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("not armed", r.stderr)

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


class TestJobState(unittest.TestCase):
    """What one line says of its job (queue-issues S7): the shapes are dispatch-queue's own (op_moves)."""

    def check(self, want, kind="build", built=False, **line):
        self.assertEqual(w.job_state(line, kind, built), want, line)

    def test_a_departures_verdict_reads_its_outcome_then_its_why(self):
        for why, want in {"its run ended": (None, "completed"), "its run ended: launched": (None, "completed"),
                          "its run ended: failed": ("stopped", "not_planned"),
                          "its run ended: discarded": ("stopped", "not_planned"),
                          "its claude is gone with no end recorded": ("lost", "not_planned"),
                          "cancelled by mac-c": ("stopped", "not_planned"),
                          "failed on its host 3 times (node-a)": ("stopped", "not_planned"),
                          "a lost lease on mac-c": (None, "not_planned")}.items():
            self.check(want, move="depart", action="removed", state="running", why=why)
        self.check(("stopped", "not_planned"), move="depart", action="removed", state="relayed", why="past its TTL")
        for outcome, want in (("launched", (None, "completed")), ("clean", (None, "completed")),
                              ("failed", ("stopped", "not_planned")), ("held", ("stopped", "not_planned")),
                              ("died", ("lost", "not_planned"))):
            self.check(want, "finish", move="depart", action="tombstoned", state="running", outcome=outcome,
                       why="origin has no such branch: x; its PR #4 merged into main")

    def test_a_removal_of_an_ended_entry_or_a_transferred_copy_is_a_line_only(self):
        for st in ("ended", "done"):
            self.check((None, None), move="depart", action="removed", state=st, why="done landed, kept 7 days")
        self.check((None, None), move="depart", action="removed", state="queued", proof={"road": "transferred"})

    def test_a_key_another_job_takes_ends_a_build_done_only_where_it_ran_or_stood_built(self):
        def took(want, kind, state, built=False):
            self.check(want, kind, built, move="depart", action="replaced", state=state, next_id="e2", why="outbox of mac-b")
        took((None, "completed"), "build", "parked", True)       # built, its landing's put
        took((None, "completed"), "finish", "parked", True)      # its settle made it a landing, put again apart
        took((None, "completed"), "build", "running")            # its run ended, a held entry next
        took(("stopped", "not_planned"), "build", "parked")
        took((None, "not_planned"), "build", "queued")           # never ran
        took(("stopped", "not_planned"), "finish", "parked")     # a stopped landing, its fix round's put
        took((None, "not_planned"), "finish", "running")         # no merge proved
        took((None, "completed"), "finish", "ended", True)       # built, its own landing's tombstone put over
        took((None, None), "finish", "ended")
        took((None, None), "build", "done", True)                # its own word said how it ended

    def test_the_ledgers_words(self):
        self.check((None, "completed"), "finish", move="word", state="done", word="prove", road="landed")
        self.check(("stopped", "not_planned"), move="word", state="done", was="parked", word="prove", road="superseded",
                   why="its PR #4 closed unmerged at abc")
        # the sweep's set of an older host's cancelled tombstone (legacy_finish_op): no word, its proof's road alone
        self.check(("stopped", "not_planned"), "finish", move="word", op="set", state="done", was="ended", road="cancelled",
                   why="its finish ended cancelled")
        for why in ("cancelled by mac-b", "", "its brief was consumed"):
            self.check(("stopped", "not_planned"), move="word", state="done", word="cancel", why=why)
        self.check((None, "completed"), move="set", state="ended", why="its run ended")
        self.check((None, None), "finish", move="set", state="ended", why="its run ended")   # its result is to come
        self.check((None, None), "finish", move="set", state="ended", why="outbox of mac-b")
        self.check(("stopped", "not_planned"), "finish", move="set", state="ended", outcome="failed", why="outbox of mac-b")
        self.check((None, None), move="set", state="queued", fields=["priority"])
        self.check((None, None), move="held", held="next", state="running")


class StateBase(Base):
    BR = "claude/mac-b/2026-11-14-harbour-s3"
    JOB, FIN = "acme-app|%s|build" % BR, "acme-app|%s|finish" % BR

    def add(self, *lines):
        """The next lines of mac-b's file, ten seconds apart, and a pass over them."""
        for move, eid, kw in lines:
            i = len(self.rows)
            at = T0 + 10 * (i + 1)
            self.rows.append(put(i, at, eid, **kw) if move == "put" else L(i, at, move, id=eid, **kw))
        self.clock[0] += 100
        return self.run_pass()

    def reads(self, key, *want):
        it = self.hub.find("job", key)
        self.assertEqual((it["state"], it["state_reason"] if it["state"] == "closed" else None, it["labels"]), want)
        return it

    def day(self):
        return self.hub.find("jobs-day", DAY)

    ENDS = ("depart", "e1", dict(action="removed", state="running", why="its run ended"))


class TestStates(StateBase):
    def test_a_departure_closes_and_a_reput_reopens_the_same_job(self):
        self.arm()
        self.add(("put", "e1", {}), self.ENDS)
        self.reads(self.JOB, "closed", "completed", ["job"])
        self.assertEqual(self.day()["state"], "closed")   # its last job closed
        self.add(("put", "e2", {}))   # a fix round: the same branch and kind
        self.assertEqual(len([i for i in self.hub.issues.values() if "job" in i["labels"]]), 1)
        self.reads(self.JOB, "open", None, ["job", "queued"])
        self.assertEqual(self.day()["state"], "open")
        self.assertEqual(self.state()["ids"]["e2"]["job"], self.JOB)

    def test_a_finish_ends_at_its_tombstone_and_the_removal_is_a_line_only(self):
        self.arm()
        self.add(("put", "f1", dict(kind="finish")), ("start", "f1", dict(state="running")))
        self.reads(self.FIN, "open", None, ["job", "landing"])   # a landing job running reads landing
        self.add(("depart", "f1", dict(action="tombstoned", state="running", kind="finish", why="its run ended: stopped")))
        self.reads(self.FIN, "closed", "not_planned", ["job", "stopped"])
        self.hub.calls.clear()
        self.add(("depart", "f1", dict(action="removed", state="ended", kind="finish",
                                       why="finish tombstone expired and origin left its tip")))
        self.assertEqual([c[0] for c in self.hub.calls], ["POST"])   # one comment, no state
        self.reads(self.FIN, "closed", "not_planned", ["job", "stopped"])

    def test_an_outcome_set_later_refines_the_close_and_an_outbox_replay_says_nothing(self):
        self.arm()
        self.add(("put", "f1", dict(kind="finish")), ("start", "f1", dict(state="running")),
                 ("depart", "f1", dict(action="tombstoned", state="running", kind="finish", why="its run ended: no outcome said")))
        self.reads(self.FIN, "closed", "not_planned", ["job", "stopped"])
        self.add(("set", "f1", dict(state="ended", fields=["pr"], why="outbox of mac-c")))
        self.reads(self.FIN, "closed", "not_planned", ["job", "stopped"])
        self.add(("set", "f1", dict(state="ended", fields=["outcome"], why="finished acme-app--harbour-s3 on mac-b: launched")))
        self.reads(self.FIN, "closed", "completed", ["job"])

    def test_a_held_replacement_is_the_same_job(self):
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                 ("held", "e2", dict(live_id="e1", held="replace", kind="build", state="running")),
                 ("depart", "e1", dict(action="replaced", state="running", next_id="e2")),
                 ("claim", "e2", dict(state="claimed", claimed_by="node-a")), ("start", "e2", dict(state="running")))
        job = self.reads(self.JOB, "open", None, ["job", "running"])
        self.assertEqual(len(job["comments"][0].splitlines()), 7)   # all six lines on the one job

    def test_a_held_entry_of_another_kind_opens_its_closed_job_when_it_takes_the_key(self):
        self.arm()
        self.add(("put", "e1", {}), self.ENDS, ("put", "f1", dict(kind="finish")), ("start", "f1", dict(state="running")),
                 ("held", "e2", dict(live_id="f1", held="replace", kind="build", state="running")))
        self.reads(self.JOB, "closed", "completed", ["job"])   # held only: the landing still runs
        self.add(("depart", "f1", dict(action="replaced", state="running", kind="finish", next_id="e2")),
                 ("word", "e2", dict(state="queued", was="running", word="settle")))
        self.reads(self.FIN, "closed", "not_planned", ["job"])
        self.reads(self.JOB, "open", None, ["job", "queued"])

    def test_a_resume_answered_while_the_run_lives_keeps_the_job_open(self):
        # dispatch-queue's own lines for a resume over a live ledger job, then the run's settle: no held line
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running", was="claimed")))
        self.add(("set", "e1", dict(fields=["replace"], op="resume", state="running")),
                 ("depart", "e1", dict(action="replaced", kind="build", next_id="c1", op="settle", state="running")),
                 ("word", "c1", dict(op="settle", outcome="ended", state="queued", was="running", word="settle")))
        self.assertEqual(self.add(("claim", "c1", dict(state="claimed", claimed_by="node-b")),
                                  ("start", "c1", dict(state="running", was="claimed"))), 0)
        self.reads(self.JOB, "open", None, ["job", "running"])
        self.assertFalse([x for x in self.out if "never saw put" in x and " 0 of jobs" not in x])

    def test_an_ended_job_live_again_without_a_put_reopens(self):
        self.arm()
        self.add(("put", "f1", dict(kind="finish")), ("start", "f1", dict(state="running")),
                 ("depart", "f1", dict(action="tombstoned", state="running", kind="finish", why="its run ended")))
        self.reads(self.FIN, "open", None, ["job", "landing"])   # how it ended is not said yet
        self.add(("set", "f1", dict(state="ended", fields=["outcome"], outcome="failed", why="outbox of mac-b")))
        self.reads(self.FIN, "closed", "not_planned", ["job", "stopped"])
        self.add(("word", "f1", dict(state="queued", was="ended", why="finish never started (refused)")),
                 ("claim", "f1", dict(state="claimed", claimed_by="node-a")), ("start", "f1", dict(state="running")))
        self.reads(self.FIN, "open", None, ["job", "landing"])
        self.assertEqual(self.day()["state"], "open")

    def test_a_park_reads_by_its_code_and_a_reclass_in_place_moves_it(self):
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                 ("word", "e1", dict(state="parked", was="running", word="settle", outcome="built", park_code="land", built=True)))
        self.reads(self.JOB, "open", None, ["job", "landing"])   # built: its landing's put takes it, no stop
        self.add(("set", "e1", dict(state="parked", fields=["land_end_session", "park"], park_code="launch-declined",
                                    why="the judge declined")))
        self.reads(self.JOB, "open", None, ["job", "stopped"])
        self.add(("set", "e1", dict(state="parked", fields=["priority"])))
        self.reads(self.JOB, "open", None, ["job", "stopped"])

    def test_every_built_park_the_lander_puts_reads_landing(self):
        dq = BIN.parents[1] / "wharf-runs/bin/dispatch-queue"
        if dq.exists():   # the peer's own list, where this checkout holds it
            self.assertIn("\nLAND_PUT_CODES = (%s)" % ", ".join('"%s"' % c for c in w.LANDER_PUTS), dq.read_text(encoding="utf-8"))
        for code, label in (("land", "landing"), ("no-handover", "landing"), ("launch-declined", "stopped"), ("ask", "stopped")):
            self.assertEqual(w.job_state(dict(move="word", state="parked", was="running", outcome="built", built=code != "ask",
                                              park_code=code), "build"), (label, None), code)

    def test_an_end_that_proved_nothing_reads_stopped_though_its_park_is_land(self):
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                 ("word", "e1", dict(state="parked", was="running", word="settle", outcome="ended", code="ended",
                                     park_code="land", why="its run ended")))
        self.reads(self.JOB, "open", None, ["job", "stopped"])
        self.add(("depart", "e1", dict(action="replaced", state="parked", next_id="f1")), ("put", "f1", dict(kind="finish")))
        self.reads(self.JOB, "closed", "completed", ["job"])   # it ran to its end, and its landing takes it

    def test_a_next_step_that_never_ran_is_not_built_by_the_step_before_it(self):
        # dispatch-queue's settle of e1 with e2 waiting: the word stands under e2's id with e1's outcome, in one write
        self.arm()
        self.rows = [put(0, T0 + 20, "e1"), L(1, T0 + 30, "start", id="e1", state="running"),
                     L(2, T0 + 40, "held", id="e2", live_id="e1", held="next", kind="build", state="running"),
                     L(3, T0 + 50, "depart", id="e1", action="replaced", state="running", next_id="e2"),
                     L(4, T0 + 50, "word", id="e2", state="queued", was="running", word="settle", outcome="built"),
                     L(5, T0 + 60, "word", id="e2", state="parked", was="queued", word="branch-gone", park_code="branch-gone")]
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "stopped"])
        self.add(("depart", "e2", dict(action="replaced", state="parked", next_id="f1")), ("put", "f1", dict(kind="finish")))
        self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])

    def test_a_built_builds_own_landing_put_again_closes_the_build_completed(self):
        landing = [("claim", "e1", dict(kind="finish", state="claimed", claimed_by="node-a")), ("start", "e1", dict(state="running")),
                   ("word", "e1", dict(state="parked", was="running", word="finish-result", outcome="stopped", park_code="pr-dirty"))]
        plain = [("word", "e1", dict(state="queued", was="running", word="settle", outcome="built"))]
        swept = [("word", "e1", dict(state="queued", was="running", word="settle", outcome="died")),   # proved after a sweep's death
                 ("set", "e1", dict(state="queued", op="settle", outcome="built", corrects_sweep=True))]
        for ran, st, built in ((landing, "parked", plain), ([], "queued", plain), (landing, "parked", swept), ([], "queued", swept)):
            with self.subTest(st, swept=built is swept):   # its landing parked, or not claimed yet
                self.setUp()
                self.arm()
                self.add(("put", "e1", {}), ("start", "e1", dict(state="running")), *built, *ran)
                self.add(("depart", "e1", dict(action="replaced", state=st, next_id="f2")), ("put", "f2", dict(kind="finish")))
                self.reads(self.JOB, "closed", "completed", ["job"])
                self.reads(self.FIN, "open", None, ["job", "queued"])

    def test_the_end_of_an_entry_already_replaced_leaves_the_live_job_open(self):
        # another host's line of the same second, sorted after the put that replaced its entry
        self.arm()
        self.add(("put", "e1", {}), ("put", "e2", {}), ("word", "e1", dict(state="done", was="queued", word="cancel")))
        self.reads(self.JOB, "open", None, ["job", "queued"])
        self.add(("start", "e2", dict(state="running")))
        self.reads(self.JOB, "open", None, ["job", "running"])

    def test_a_replaced_entrys_line_sorted_after_its_successor_never_takes_the_job_back(self):
        # two hosts in one second, mac-b first: node-a's own line of e1 folds after e2's put, in the same pass
        late = {"put": put(0, T0 + 50, "e1", host="node-a"),
                "word": L(0, T0 + 50, "word", host="node-a", id="e1", state="queued", was="ended", word="finish-result")}
        for what, line in late.items():
            with self.subTest(what):
                self.setUp()
                self.arm([] if what == "put" else [put(0, T0 - 50, "e1", host="node-b")])
                self.rows += [L(0, T0 + 50, "depart", id="e1", action="replaced", state="queued", next_id="e2"),
                              put(1, T0 + 50, "e2"), line]
                self.hub.fail.append(("POST", r"/comments$", 502, {}))   # folded twice
                self.assertEqual((self.run_pass(), self.run_pass()), (5, 0))
                self.reads(self.JOB, "open", None, ["job", "queued"])
                self.rows.append(L(2, T0 + 60, "start", id="e2", state="running"))
                self.run_pass()
                self.reads(self.JOB, "open", None, ["job", "running"])
                self.rows.append(L(3, T0 + 70, "depart", id="e2", action="removed", state="running", why="its run ended"))
                self.run_pass()
                self.reads(self.JOB, "closed", "completed", ["job"])
                self.assertEqual(self.day()["state"], "closed")

    def test_a_built_build_stays_completed_when_its_landings_tombstone_is_replaced(self):
        for said in (None, "failed", "died"):
            with self.subTest(said):
                self.setUp()
                self.arm()
                end = dict(action="tombstoned", state="running", kind="finish", why="its run ended")
                self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                         ("word", "e1", dict(state="queued", was="running", word="settle", outcome="built")),
                         ("claim", "e1", dict(kind="finish", state="claimed", claimed_by="node-a")), ("start", "e1", dict(state="running")),
                         ("depart", "e1", dict(end, outcome=said) if said else end))
                self.add(("depart", "e1", dict(action="replaced", state="ended", kind="finish", next_id="f2")),
                         ("put", "f2", dict(kind="finish")))
                self.reads(self.JOB, "closed", "completed", ["job"])
                self.reads(self.FIN, "open", None, ["job", "queued"])

    def test_a_built_build_cancelled_or_superseded_stays_so_when_another_job_takes_its_key(self):
        for road, word in (("cancelled", "cancel"), ("superseded", "prove")):
            with self.subTest(road):
                self.setUp()
                self.arm()
                self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                         ("word", "e1", dict(state="parked", was="running", word="settle", outcome="built", park_code="land", built=True)),
                         ("word", "e1", dict(state="done", was="parked", word=word, road=road)))
                self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])
                self.add(("depart", "e1", dict(action="replaced", state="done", next_id="x1", proof=dict(road=road))),
                         ("put", "x1", dict(branch="claude/x/2026-11-15-harbour-s3")))
                self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])
        self.assertEqual(w.job_state(dict(move="depart", action="replaced", state="ended", proof=dict(road="cancelled")), "finish", True),
                         (None, None))   # its landing's own cancel

    def test_a_built_build_claimed_as_a_build_again_is_built_no_longer(self):
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                 ("word", "e1", dict(state="parked", was="running", word="settle", outcome="built", park_code="land", built=True)),
                 ("word", "e1", dict(state="queued", was="parked", word="unpark")),
                 ("claim", "e1", dict(kind="build", state="claimed", claimed_by="node-a")), ("start", "e1", dict(state="running")),
                 ("word", "e1", dict(state="relayed", was="running", word="settle")))
        self.add(("depart", "e1", dict(action="replaced", state="relayed", next_id="f1")), ("put", "f1", dict(kind="finish")))
        self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])

    def test_an_end_another_hosts_file_sorts_before_the_put_still_ends_the_job(self):
        for behind in (0, 5):   # one second, then a clock running behind
            with self.subTest(behind):
                self.setUp()
                self.arm()
                self.rows = [L(0, T0 + 50 - behind, "word", host="aa", id="e1", state="done", was="queued", word="cancel", road="cancelled"),
                             put(0, T0 + 50, "e1")]
                self.assertEqual(self.run_pass(), 0)
                self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])
                self.assertEqual(self.day()["state"], "closed")

    def test_lines_of_hosts_with_other_clocks_leave_the_state_the_queue_has(self):
        def built(at):
            return [put(0, at, "e1"), L(1, at + 5, "start", id="e1", state="running"),
                    L(2, at + 10, "word", id="e1", state="parked", was="running", word="settle", outcome="built", park_code="land", built=True)]
        def done(at, eid, road, **kw):
            return L(0, at, "word", id=eid, state="done", word="cancel" if road == "cancelled" else "prove", road=road, **kw)
        def took(i, at, eid, nxt, **kw):
            return L(i, at, "depart", id=eid, action="replaced", next_id=nxt, **kw)
        t = T0 + 50
        stopped, landed = ("closed", "not_planned", ["job", "stopped"]), ("closed", "completed", ["job"])
        cases = {
            "both puts here, the second's cancel by a clock behind": (stopped, [
                done(t - 3, "e2", "cancelled", host="aa"), put(0, t, "e1"), took(1, t + 2, "e1", "e2", state="queued"), put(2, t + 2, "e2")]),
            "a cancel, a re-put, and its claim by a clock behind": (("open", None, ["job", "claimed"]), [
                L(0, t - 3, "claim", host="aa", id="e2", state="claimed", claimed_by="aa"), put(0, t, "e1"),
                L(1, t + 1, "word", id="e1", state="done", word="cancel", road="cancelled"),
                took(2, t + 2, "e1", "e2", state="done", proof=dict(road="cancelled")), put(3, t + 2, "e2")]),
            "landed in the second its key was taken": (landed, built(t) + [
                took(3, t + 20, "e1", "f1", state="done", proof=dict(road="landed")), put(4, t + 20, "f1", kind="finish"),
                done(t + 20, "e1", "landed", host="zz")]),
            "cancelled by a clock ahead of its key's taking": (stopped, built(t) + [
                took(3, t + 20, "e1", "f1", state="done", proof=dict(road="cancelled")), put(4, t + 20, "f1", kind="finish"),
                done(t + 23, "e1", "cancelled", host="zz")]),
            "a held entry cancelled as it takes the key": (stopped, [
                put(0, t, "e0"), L(1, t + 5, "start", id="e0", state="running"),
                L(2, t + 6, "held", id="e1", live_id="e0", held="next", kind="build", state="running"),
                done(t + 20, "e1", "cancelled", host="aa"), took(3, t + 20, "e0", "e1", state="running"),
                L(4, t + 20, "word", id="e1", state="queued", was="running", word="settle", outcome="built")]),
            "a requeue, then its next lease by a clock behind": (("open", None, ["job", "running"]), [
                put(0, t, "e1"), L(1, t + 5, "claim", id="e1", state="claimed", n=1),
                L(2, t + 10, "word", id="e1", state="queued", was="claimed", lease=1),
                L(0, t + 7, "claim", host="aa", id="e1", state="claimed", n=2),
                L(1, t + 8, "start", host="aa", id="e1", state="running", was="claimed", lease=2)]),
            "an unpark by a clock behind its park": (("open", None, ["job", "queued"]), [
                put(0, t, "e1"), L(1, t + 5, "start", id="e1", state="running", was="claimed", lease=1),
                L(2, t + 10, "word", id="e1", state="parked", was="running", word="settle", outcome="failed", lease=1),
                L(0, t + 8, "word", host="aa", id="e1", state="queued", was="parked", word="unpark")]),
            "an unpark in the second of its park, its file first": (("open", None, ["job", "queued"]), [
                L(0, t + 10, "word", host="aa", id="e1", state="queued", was="parked", word="unpark"),
                put(0, t, "e1"), L(1, t + 5, "start", id="e1", state="running", was="claimed", lease=1),
                L(2, t + 10, "word", id="e1", state="parked", was="running", word="settle", outcome="failed", lease=1)])}
        for what, (want, rows) in cases.items():
            with self.subTest(what):
                self.setUp()
                self.arm()
                self.rows = rows
                self.assertEqual((self.run_pass(), self.run_pass()), (0, 0))
                self.reads(self.JOB, *want)

    def test_a_done_word_by_a_clock_behind_still_ends_the_job(self):
        t = T0 + 50
        for road, result, want in (("landed", dict(state="landing", outcome="launched"), ("closed", "completed", ["job"])),
                                   ("cancelled", dict(state="parked", outcome="stopped", park_code="pr-dirty"), ("closed", "not_planned", ["job", "stopped"]))):
            with self.subTest(road):
                self.setUp()
                self.arm()
                self.rows = [put(0, t, "f1", kind="finish"), L(1, t + 5, "start", id="f1", state="running"),
                             L(2, t + 60, "word", id="f1", state="ended", was="running", word="settle", outcome="ended"),
                             L(3, t + 90, "word", id="f1", was="ended", word="finish-result", **result),
                             L(0, t + 88, "word", host="aa", id="f1", state="done", was=result["state"],
                               word="prove" if road == "landed" else "cancel", road=road)]
                self.assertEqual((self.run_pass(), self.run_pass()), (0, 0))
                self.reads(self.FIN, *want)
                self.assertEqual(self.day()["state"], "closed")

    def test_a_build_put_again_after_a_landing_stands_whatever_clock_put_the_first(self):
        t = T0 + 50
        rows = [put(1, t - 3, "f2", kind="finish"), put(0, t, "e1", host="zz"),
                L(1, t + 1, "word", host="zz", id="e1", state="done", word="cancel", road="cancelled"),
                L(0, t - 3, "depart", id="e1", action="replaced", next_id="f2", state="done", proof=dict(road="cancelled")),
                L(2, t - 2, "depart", id="f2", action="replaced", next_id="e3", state="queued"),
                put(3, t - 2, "e3"), L(4, t + 60, "claim", id="e3", state="claimed", claimed_by="mac-b"),
                L(5, t + 61, "start", id="e3", state="running")]
        for what, codes in (("one pass", (0, 0)), ("a pass refused between the landing's comment and the build's", (5, 0))):
            with self.subTest(what):
                self.setUp()
                self.arm()
                self.rows = rows
                if codes[0]:
                    self.hub.fail.append(("POST", "/issues/3/comments", 502, {}))
                self.assertEqual((self.run_pass(), self.run_pass()), codes)
                self.assertEqual(self.hub.find("job", self.JOB)["number"], 3)   # the landing's was written first
                self.reads(self.JOB, "open", None, ["job", "running"])

    def test_a_held_line_sorted_after_its_key_came_is_not_built_by_the_step_before_it(self):
        self.arm()
        t = T0 + 50
        self.rows = [put(0, t, "e1"), L(1, t + 5, "start", id="e1", state="running"),
                     L(2, t + 55, "depart", id="e1", action="replaced", next_id="e2", state="running"),
                     L(3, t + 55, "word", id="e2", state="queued", was="running", word="settle", outcome="built"),
                     L(0, t + 58, "held", host="aa", id="e2", live_id="e1", held="replace", kind="build", state="running"),
                     L(4, t + 90, "word", id="e2", state="parked", was="queued", word="branch-gone", park_code="branch-gone"),
                     L(5, t + 120, "depart", id="e2", action="replaced", next_id="f3", state="parked"), put(6, t + 120, "f3", kind="finish")]
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])

    def test_a_claim_by_a_clock_behind_follows_the_requeue_it_answers_though_an_earlier_pass_read_the_first(self):
        self.arm()   # an entry with no job_id: no lease, so only the state its earlier lines left tells the two apart
        t = T0 + 50
        self.rows = [put(0, t, "e1"), L(1, t + 5, "claim", id="e1", state="claimed", n=0)]
        self.assertEqual(self.run_pass(), 0)
        self.rows += [L(2, t + 10, "word", id="e1", state="queued", was="claimed"),
                      L(0, t + 8, "claim", host="aa", id="e1", state="claimed", n=0)]
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "claimed"])

    def test_a_files_own_order_and_a_wide_gap_stand_whatever_the_states_say(self):
        def ids(*rows):
            return [x["uid"] for x in w.in_turn(list(rows))]
        rows = [L(0, T0, "word", id="e1", state="queued", was="parked"), L(1, T0 + 1, "word", id="e1", state="parked", was="running")]
        self.assertEqual(ids(*rows), [x["uid"] for x in rows])   # one file
        far = [put(0, T0, "e1"), L(0, T0 + 5, "word", host="aa", id="e1", state="queued", was="parked"),
               L(1, T0 + 6 + w.CLOCK_SKEW, "word", id="e1", state="parked", was="queued")]
        self.assertEqual(ids(*far), [x["uid"] for x in far])   # no clock stands so far off

    def test_a_park_its_review_gate_declined_is_not_built_when_a_landing_takes_the_key(self):
        said = dict(state="parked", was="running", word="settle", outcome="built", park_code="launch-declined", fixable=True)
        ended = dict(state="parked", was="running", word="settle", park_code="land")
        reclass = dict(state="parked", fields=["park"], park_code="launch-declined", fixable=True)
        for what, parks in (("settled so", [("word", "e1", said)]), ("reclassed", [("word", "e1", ended), ("set", "e1", reclass)])):
            with self.subTest(what):
                self.setUp()
                self.arm()
                self.add(("put", "e1", {}), ("start", "e1", dict(state="running")), *parks)
                self.add(("depart", "e1", dict(action="replaced", state="parked", next_id="f1")), ("put", "f1", dict(kind="finish")))
                self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])

    def test_lines_that_contradict_keep_their_order(self):
        rows = [L(0, T0, "depart", id="e1", action="replaced", next_id="e2"), L(1, T0, "depart", id="e2", action="replaced", next_id="e1")]
        self.assertEqual(w.in_turn(rows), rows)

    def test_a_put_goes_ahead_of_its_own_entrys_lines_alone(self):
        def ids(*rows):
            return [(x["move"], x["id"]) for x in w.in_turn([L(i, T0, m, id=e) for i, (m, e) in enumerate(rows)])]
        self.assertEqual(ids(("word", "e0"), ("claim", "e1"), ("word", "e1"), ("put", "e0"), ("put", "e1"), ("start", "e1")),
                         [("put", "e0"), ("word", "e0"), ("put", "e1"), ("claim", "e1"), ("word", "e1"), ("start", "e1")])
        for rows in ([("held", "e2"), ("put", "e2")], [("put", "e1"), ("depart", "e1"), ("put", "e1")]):   # e1: a copy moved stores
            self.assertEqual(ids(*rows), rows)

    def test_a_refused_comment_folds_the_same_lines_to_the_same_state(self):
        for status in (None, 502):
            with self.subTest(status):
                self.setUp()
                self.arm()
                if status:
                    self.hub.fail.append(("POST", r"/comments$", status, {}))
                rc = self.add(("put", "e0", {}), ("start", "e0", dict(state="running")),
                              ("depart", "e0", dict(action="removed", state="running", why="its run ended")),
                              ("put", "e1", {}), ("start", "e1", dict(state="running")), ("word", "e1", dict(state="relayed", was="running")),
                              ("depart", "e1", dict(action="replaced", state="relayed", next_id="f2")), ("put", "f2", dict(kind="finish")))
                self.assertEqual((rc, self.run_pass()), (5 if status else 0, 0))
                self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])

    def test_a_held_park_the_landers_done_road_takes_closes_completed(self):
        for built, want in ((True, ("completed", ["job"])), (None, ("not_planned", ["job", "stopped"]))):
            with self.subTest(built):
                self.setUp()
                self.arm()
                self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                         ("word", "e1", dict(state="parked", was="running", word="settle", outcome="held", park_code="review-held")))
                self.add(("depart", "e1", dict(action="replaced", state="parked", next_id="f1", **({"built": True} if built else {}))),
                         ("put", "f1", dict(kind="finish")))
                self.reads(self.JOB, "closed", *want)

    def test_a_claim_waits_for_the_word_that_queued_its_entry(self):
        # mac-a's claim and mac-b's settle in one second, a line of the entry before it: mac-a sorts first
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"), L(0, T0 + 90, "claim", host="mac-a", id="e1", state="claimed", claimed_by="mac-a"),
                     L(1, T0 + 90, "set", id="e1", state="running", fields=["pr"]),
                     L(2, T0 + 90, "word", id="e1", state="queued", was="running", word="settle")]
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "claimed"])

    def test_a_tombstone_proved_superseded_is_no_completed_landing(self):
        for outcome, label in (("launched", "stopped"), ("died", "lost")):
            with self.subTest(outcome):   # an older host's tombstone; one closed so already keeps its own label
                self.setUp()
                self.arm()
                self.add(("put", "f1", dict(kind="finish")), ("start", "f1", dict(state="running")),
                         ("depart", "f1", dict(action="tombstoned", state="running", kind="finish", outcome=outcome)))
                self.add(("word", "f1", dict(state="done", was="ended", word="prove", road="superseded",
                                             why="its PR #4 closed unmerged at abc")))
                self.reads(self.FIN, "closed", "not_planned", ["job", label])

    def test_a_tombstone_removed_with_no_outcome_ever_said_closes(self):
        self.arm()
        self.add(("put", "f1", dict(kind="finish")), ("start", "f1", dict(state="running")),
                 ("depart", "f1", dict(action="tombstoned", state="running", kind="finish", why="its run ended")))
        self.reads(self.FIN, "open", None, ["job", "landing"])
        self.add(("depart", "f1", dict(action="removed", state="ended", kind="finish", why="finish tombstone expired")))
        self.reads(self.FIN, "closed", "not_planned", ["job"])

    def test_a_built_park_its_landing_takes_closes_completed(self):
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                 ("word", "e1", dict(state="parked", was="running", word="settle", outcome="built", park_code="land", built=True)),
                 ("depart", "e1", dict(action="replaced", state="parked", kind="build", next_id="f1")),
                 ("put", "f1", dict(kind="finish")))
        self.reads(self.JOB, "closed", "completed", ["job"])
        self.reads(self.FIN, "open", None, ["job", "queued"])

    def test_a_built_park_the_lander_lands_in_place_reads_built_then_landed(self):
        # queue-root-cause S5: the lander's put moves no entry off its key: the same one, the word `land`
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                 ("word", "e1", dict(state="parked", was="running", word="settle", outcome="built", park_code="land", built=True)))
        self.reads(self.JOB, "open", None, ["job", "landing"])
        self.add(("word", "e1", dict(state="queued", was="parked", word="land", code="land")))
        self.reads(self.JOB, "open", None, ["job", "queued"])
        self.add(("claim", "e1", dict(kind="finish", state="claimed", claimed_by="node-a")), ("start", "e1", dict(state="running")))
        self.reads(self.JOB, "open", None, ["job", "landing"])
        self.add(("word", "e1", dict(state="landing", was="running", word="finish-result", outcome="launched")),
                 ("word", "e1", dict(state="done", was="landing", word="prove", road="landed")))
        self.reads(self.JOB, "closed", "completed", ["job"])

    def test_a_finish_result_carries_its_tombstone_until_its_merge_proof(self):
        self.arm()
        self.add(("put", "f1", dict(kind="finish")), ("start", "f1", dict(state="running")),
                 ("depart", "f1", dict(action="tombstoned", state="running", kind="finish", why="its run ended")),
                 ("word", "f1", dict(state="ended", was="running", word="settle", outcome="ended", why="its run ended")))
        self.reads(self.FIN, "open", None, ["job", "landing"])   # no outcome yet: neither closed nor called done
        self.add(("word", "f1", dict(state="landing", was="ended", word="finish-result", outcome="launched")))
        self.reads(self.FIN, "open", None, ["job", "landing"])
        self.add(("word", "f1", dict(state="parked", was="landing", word="unland", park_code="pr-dirty")))
        self.reads(self.FIN, "open", None, ["job", "stopped"])
        self.add(("word", "f1", dict(state="done", was="parked", word="prove", road="landed")))
        self.reads(self.FIN, "closed", "completed", ["job"])

    def test_an_end_and_a_re_put_in_one_second_leave_the_job_open(self):
        self.arm()
        self.rows = [put(0, T0 + 50, "e1"), L(1, T0 + 60, "start", id="e1", state="running"),
                     L(2, T0 + 90, "depart", id="e1", action="tombstoned", state="running", outcome="failed",
                       why="its run ended: failed"),
                     L(3, T0 + 90, "depart", id="e1", action="replaced", state="ended", next_id="e2"),
                     put(4, T0 + 90, "e2")]
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "queued"])

    def test_a_build_its_settle_made_a_landing_reads_landing(self):
        # ledger_to_finish: the same entry id, no put, its kind said by the next claim alone
        self.arm()
        self.add(("put", "e1", {}), ("claim", "e1", dict(kind="build", state="claimed", claimed_by="node-a")),
                 ("start", "e1", dict(state="running")))
        self.reads(self.JOB, "open", None, ["job", "running"])
        self.add(("word", "e1", dict(word="settle", state="queued", was="running", outcome="built", entry_kind="build")),
                 ("claim", "e1", dict(kind="finish", state="claimed", claimed_by="node-a")))
        self.add(("start", "e1", dict(state="running")))   # a pass of its own: the kind is kept
        self.reads(self.JOB, "open", None, ["job", "landing"])
        self.add(("claim", "e1", dict(kind="build", state="claimed", claimed_by="node-a")),
                 ("start", "e1", dict(state="running")))   # its next step, a build again
        self.reads(self.JOB, "open", None, ["job", "running"])


class TestOwedStates(StateBase):
    def test_a_refused_close_is_settled_by_the_next_pass(self):
        self.arm()
        self.hub.fail.append(("PATCH", r"/issues/\d+$", 502, {}))
        self.assertEqual(self.add(("put", "e1", {}), self.ENDS), 5)
        self.reads(self.JOB, "open", None, ["job", "queued"])
        self.assertEqual(self.run_pass(), 0)
        job = self.reads(self.JOB, "closed", "completed", ["job"])
        self.assertEqual(len(job["comments"]), 1)
        self.assertEqual(self.day()["state"], "closed")

    def test_a_refused_day_close_is_settled_by_the_next_pass(self):
        self.arm()
        self.add(("put", "e1", {}))
        self.hub.fail.append(("PATCH", r"/issues/%d$" % self.day()["number"], 502, {}))
        self.assertEqual(self.add(self.ENDS), 5)
        self.assertEqual((self.day()["state"], self.hub.find("job", self.JOB)["state"]), ("open", "closed"))
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.day()["state"], "closed")
        self.hub.calls.clear()
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.calls, [])   # nothing owed, no line: no GitHub call

    def test_a_refused_read_leaves_the_state_owed_and_writes_no_label_blind(self):
        self.arm()
        self.add(("put", "e1", {}))
        job = self.hub.find("job", self.JOB)
        job["labels"].append("urgent")
        self.hub.fail.append(("GET", r"/issues/%d$" % job["number"], 502, {}))
        self.assertEqual(self.add(("start", "e1", dict(state="running"))), 5)
        self.assertEqual(job["labels"], ["job", "queued", "urgent"])
        self.assertEqual(self.state()["jobs"][self.JOB]["owed"], [True, "running", None])
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual((job["labels"], len(job["comments"])), (["job", "urgent", "running"], 2))
        self.assertNotIn("owed", self.state()["jobs"][self.JOB])

    def test_a_refused_comment_owes_its_state_and_repeats_nothing(self):
        self.arm()
        self.add(("put", "e1", {}))
        self.hub.fail.append(("POST", r"/comments$", 502, {}))
        self.assertEqual(self.add(("start", "e1", dict(state="running")), self.ENDS), 5)
        self.assertEqual(self.run_pass(), 0)
        job = self.reads(self.JOB, "closed", "completed", ["job"])
        self.assertEqual(len(job["comments"]), 2)

    def test_an_owed_state_of_a_repo_guarded_since_is_not_written(self):
        self.arm()
        self.add(("put", "e1", {}))
        self.hub.fail.append(("PATCH", r"/issues/\d+$", 502, {}))
        self.assertEqual(self.add(("start", "e1", dict(state="running"))), 5)
        self.guarded.add("acme-app")
        self.hub.calls.clear()
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual([c[1:] for c in self.hub.calls],   # the day's issue alone: no job it follows is left open
                         [("/repos/%s/issues/%d" % (REPO, self.day()["number"]), {"state": "closed", "state_reason": "completed"})])

    def test_lines_passed_by_under_a_guard_leave_their_state_owed_until_it_is_lifted(self):
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")))
        job = self.hub.find("job", self.JOB)
        self.guarded.add("acme-app")
        self.assertEqual(self.add(self.ENDS), 0)
        self.assertEqual((job["state"], len(job["comments"])), ("open", 1))   # nothing written while guarded
        self.guarded.clear()
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "closed", "completed", ["job"])
        self.assertEqual((self.day()["state"], len(job["comments"])), ("closed", 1))
        self.guarded.add("acme-app")
        self.add(("put", "e2", {}))
        self.guarded.clear()
        self.add(("start", "e2", dict(state="running")))   # e2 took the key under the guard
        self.reads(self.JOB, "open", None, ["job", "running"])
        self.assertEqual(self.day()["state"], "open")

    def test_lines_a_guard_could_not_judge_wait_for_a_pass_that_can(self):
        self.arm()
        self.add(("put", "e1", {}))
        with patch.object(w.helmlib, "guarded", side_effect=OSError("no read")):
            self.assertEqual(self.add(self.ENDS), 0)
        self.assertEqual(self.run_pass(), 0)
        job = self.reads(self.JOB, "closed", "completed", ["job"])
        self.assertEqual(len(job["comments"]), 2)

    def test_a_line_a_guard_could_not_judge_is_read_again_however_long_that_takes(self):
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")))
        with patch.object(w.helmlib, "guarded", side_effect=OSError("no read")):
            self.add(("depart", "e1", dict(action="removed", state="running", outcome="failed")))
            at = self.rows[-1]["at"]
            self.clock[0] += 5 * 86400
            self.assertEqual(self.run_pass(), 0)
        self.assertLessEqual(w.read_since(self.state()), at)
        self.clock[0] += 100
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])

    def test_a_guard_that_cannot_judge_closes_no_day(self):
        self.arm()
        self.add(("put", "e1", {}))
        with patch.object(w.helmlib, "guarded", side_effect=OSError("no read")):
            self.hub.calls.clear()
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual((self.hub.calls, self.day()["state"]), ([], "open"))

    def test_an_issue_a_person_closed_opens_at_the_next_state(self):
        self.arm()
        self.add(("put", "e1", {}))
        self.hub.find("job", self.JOB).update(state="closed", state_reason="not_planned")
        self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", {}),
                 ("start", "e2", dict(state="running")))
        self.reads(self.JOB, "open", None, ["job", "running"])

    def test_a_refined_close_refused_half_way_is_settled(self):
        self.arm()
        self.add(("put", "e1", {}), self.ENDS)
        job = self.hub.find("job", self.JOB)
        path = r"/issues/%d$" % job["number"]
        self.hub.fail += [("PATCH", path, 200, {}), ("PATCH", path, 502, {})]   # opened, its close refused
        self.assertEqual(self.add(("set", "e1", dict(state="ended", fields=["outcome"], outcome="failed"))), 5)
        self.assertEqual(self.hub.fail, [])
        job["state"] = "open"
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])

    def test_a_held_entry_takes_the_key_though_its_comment_was_refused_once(self):
        self.arm()
        self.add(("put", "e1", {}), ("start", "e1", dict(state="running")),
                 ("held", "e2", dict(live_id="e1", held="next", kind="build", state="running")))
        self.hub.fail.append(("POST", r"/comments$", 502, {}))
        self.assertEqual(self.add(self.ENDS, ("word", "e2", dict(state="queued", was="running", word="settle"))), 5)
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "queued"])

    def test_a_job_row_from_before_the_states_reads_open_and_queued(self):
        # S3's rows hold no open, state or reason
        self.arm()
        self.add(("put", "e1", {}))
        st = self.state()
        for k in ("open", "state", "reason"):
            del st["jobs"][self.JOB][k]
        del st["days"][DAY]["open"]
        Path(self.tmp.name, "state", "state.json").write_text(json.dumps(st))
        self.assertEqual(self.add(self.ENDS), 0)
        self.reads(self.JOB, "closed", "completed", ["job"])
        self.assertEqual(self.day()["state"], "closed")


class StepBase(StateBase):
    DOC = "docs/harbour-2026-11-10.md"
    S3, S4 = "acme-app:%s#S3" % DOC, "acme-app:%s#S4" % DOC
    ON3, ON4 = dict(steps=[DOC + " S3"]), dict(steps=[DOC + " S4"])
    RUNS = dict(state="running")

    def setUp(self):
        super().setUp()
        self.words, self.read = {}, []   # what each step's doc on main says of it, and each doc read
        p = patch.object(w, "doc_plan", lambda repo, doc: self.read.append(doc) or {"words": dict(self.words)})
        p.start()
        self.addCleanup(p.stop)
        self.arm()

    def step(self, key):
        return self.hub.find("step", key)

    def job(self, key=None):
        return self.hub.find("job", key or self.JOB)

    def sweep(self):
        self.clock[0] += w.DOC_EVERY + 1
        return self.run_pass()


class TestSteps(StepBase):
    def test_a_step_put_hangs_its_job_under_the_step(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        step = self.step(self.S3)
        self.assertEqual(step["subs"], [self.job()["id"]])
        self.assertIsNone(self.day())
        self.assertEqual(step["labels"], ["step", "running"])
        self.assertIn("Key: `%s`" % self.S3, step["body"])   # what wharf's `pr ready` searches for
        # the landing's put names no step: the branch's step carries over
        self.add(self.ENDS, ("put", "f1", dict(kind="finish")), ("start", "f1", self.RUNS))
        self.assertEqual(step["subs"], [self.job()["id"], self.job(self.FIN)["id"]])
        self.assertEqual(step["labels"], ["step", "landing"])

    def test_a_steps_issue_opens_planned_and_a_job_done_leaves_it_its_label(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), self.ENDS)
        made = next(b for m, p, b in self.hub.calls if m == "POST" and p.endswith("/issues") and "step" in b["labels"])
        self.assertEqual(made["labels"], ["step", "planned"])
        self.assertEqual((self.job()["state"], self.step(self.S3)["state"]), ("closed", "open"))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])

    def test_a_job_names_every_step_by_number(self):
        self.add(("put", "e1", dict(steps=[self.DOC + " S3", self.DOC + " S4"])), ("start", "e1", self.RUNS))
        s3, s4 = self.step(self.S3), self.step(self.S4)
        self.assertIn("implements steps `%s` (#%d), `%s` (#%d)" % (self.S3, s3["number"], self.S4, s4["number"]), self.job()["body"])
        self.assertEqual((s3["subs"], s4["subs"]), ([self.job()["id"]], []))   # hung from the first
        self.assertEqual((s3["labels"], s4["labels"]), (["step", "running"], ["step", "running"]))

    def test_an_older_job_and_a_closed_step_label_nothing(self):
        self.add(("put", "a1", dict(self.ON3, branch="claude/x/a")), ("put", "b1", dict(self.ON3, branch="claude/x/b")))
        step = self.step(self.S3)
        self.add(("start", "a1", self.RUNS))   # the older job moves
        self.assertEqual(step["labels"], ["step", "queued"])
        step["state"] = "closed"   # a keyword closed it on GitHub
        self.add(("start", "b1", self.RUNS))
        self.assertEqual((step["state"], step["labels"]), ("closed", ["step", "queued"]))
        self.assertFalse(self.state()["steps"][self.S3]["open"])

    def test_a_label_a_person_added_stays_on_a_step(self):
        self.add(("put", "e1", self.ON3))
        self.step(self.S3)["labels"].append("wishlist")
        self.add(("start", "e1", self.RUNS))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "wishlist", "running"])
        self.words["S3"] = "done"
        self.sweep()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "wishlist"])

    def test_a_guarded_repo_opens_no_step(self):
        self.guarded.add("acme-app")
        self.add(("put", "e1", self.ON3))
        self.assertEqual(self.hub.writes(), [])

    def test_a_docs_odd_characters_are_encoded_in_its_steps_marker(self):
        self.add(("put", "e1", dict(branch="claude/x/@y", steps=["docs/a@b%c.md S3"])))
        step = next(i for i in self.hub.issues.values() if "step" in i["labels"])
        self.assertIn("<!-- helm-issues step acme-app:docs/a%40b%25c.md#S3 -->", step["body"])   # as wharf's pr spells it
        self.assertEqual([t for t in self.hub.texts() if MENTION.search(t)], [])


class TestStepMoves(StepBase):
    def moved_to(self, key, frm):
        self.assertEqual((self.step(key)["subs"], self.step(frm)["subs"]), ([self.job()["id"]], []))
        self.assertIn("implements step `%s` (#%d)" % (key, self.step(key)["number"]), self.job()["body"])
        self.assertIn("<!-- helm-issues job %s -->" % self.JOB, self.job()["body"])

    def test_a_re_put_naming_another_step_moves_the_job_there(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), self.ENDS)
        self.add(("put", "e2", self.ON4), ("claim", "e2", dict(state="claimed")))
        self.moved_to(self.S4, self.S3)
        # no job hangs from the step it left: planned again, whatever that job last said there
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "claimed"]))
        self.assertEqual(self.job()["labels"], ["job", "claimed"])

    def test_a_step_every_job_left_reads_planned_however_the_lines_fell(self):
        a, b = dict(branch="claude/x/a"), dict(branch="claude/x/b")
        log = [("put", "a1", dict(self.ON3, **a)), ("start", "a1", self.RUNS), ("put", "b1", dict(self.ON3, **b)),
               ("put", "b2", dict(self.ON4, **b)), ("put", "a2", dict(steps=[self.DOC + " S5"], **a))]
        for cut in (1, 2, 5):
            with self.subTest(cut=cut):
                self.setUp()
                for i in range(0, len(log), cut):
                    self.add(*log[i:i + cut])
                self.assertEqual(self.step(self.S3)["labels"], ["step", "planned"])

    def test_a_step_a_job_only_went_through_reads_planned_however_the_lines_fell(self):
        log = [("put", "e1", self.ON3), ("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", self.ON4),
               ("depart", "e2", dict(action="replaced", state="queued", next_id="e3")), ("put", "e3", dict(steps=[self.DOC + " S5"]))]
        for cuts in ((1, 3, 5), (1, 5), (5,)):
            with self.subTest(cuts=cuts):
                self.setUp()
                for a, b in zip((0, *cuts), cuts):
                    self.add(*log[a:b])
                for k in (self.S3, self.S4):
                    got = self.step(k)
                    self.assertEqual((got["labels"], got["subs"]) if got else None,
                                     (["step", "planned"], []) if got or k == self.S4 else None)

    def test_an_older_put_read_passes_late_leaves_the_branch_its_steps(self):
        self.add(("put", "e1", self.ON3))
        first = self.rows.pop()   # its file is missed by the pass that reads the newer put
        self.clock[0] += 1000
        self.rows.append(put(5, first["at"] + 500, "e2", **self.ON4))
        self.run_pass()
        self.rows.append(dict(put(0, first["at"] + 200, "e0", **self.ON3), host="host-late"))
        self.run_pass()
        self.assertEqual(self.state()["branch_steps"]["acme-app|" + self.BR]["steps"], [self.S4])
        self.assertEqual(self.step(self.S4)["subs"], [self.job()["id"]])

    def test_a_landing_whose_outcome_never_came_leaves_its_step_planned(self):
        self.add(("put", "f1", dict(self.ON3, kind="finish")), ("start", "f1", self.RUNS))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "landing"])
        self.add(("depart", "f1", dict(action="tombstoned", state="running", why="its run ended")))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "landing"])   # its result is still to come
        self.add(("depart", "f1", dict(action="removed", state="ended", why="its tombstone's time was up")))
        self.assertEqual((self.job(self.FIN)["state"], self.step(self.S3)["labels"]), ("closed", ["step", "planned"]))

    def test_a_label_missed_while_a_person_held_a_step_closed_is_written_once_it_opens(self):
        self.add(("put", "e1", self.ON3))
        self.step(self.S3)["state"] = "closed"
        self.add(("start", "e1", self.RUNS))
        self.sweep()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])   # never on a closed step
        self.step(self.S3)["state"] = "open"
        self.sweep()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])
        self.hub.calls.clear()
        self.sweep()
        self.assertEqual(self.hub.calls, [])

    def test_a_job_removed_before_it_ran_leaves_its_step_planned(self):
        gone = ("depart", "e1", dict(action="removed", state="queued", why="its branch is gone from origin"))
        for name, lines in (("queued", [gone]), ("claimed", [("claim", "e1", dict(state="claimed")),
                                                             ("depart", "e1", dict(gone[2], state="claimed"))])):
            for whole in (True, False):
                with self.subTest(name, whole=whole):
                    self.setUp()
                    log = [("put", "e1", self.ON3), *lines]
                    for part in ([log] if whole else [[x] for x in log]):
                        self.add(*part)
                    self.assertEqual((self.job()["state"], self.job()["labels"]), ("closed", ["job"]))
                    self.assertEqual((self.step(self.S3)["state"], self.step(self.S3)["labels"]), ("open", ["step", "planned"]))
                    self.add(("put", "e2", self.ON3))
                    self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])

    def test_a_held_next_moves_the_job_only_when_it_takes_the_key(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.add(("held", "e2", dict(self.ON4, live_id="e1", held="next", kind="build", state="running")))
        self.assertIsNone(self.step(self.S4))
        self.add(("word", "e1", dict(state="parked", was="running", why="FAILED: its check failed")))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "stopped"])
        self.assertIsNone(self.step(self.S4))
        self.add(("depart", "e1", dict(action="replaced", state="parked", next_id="e2")), ("start", "e2", self.RUNS))
        self.moved_to(self.S4, self.S3)
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "stopped"], ["step", "running"]))
        # the branch's later puts follow the step the held one named
        self.add(("depart", "e2", dict(action="removed", state="running", why="its run ended")), ("put", "f1", dict(kind="finish")))
        self.assertIn(self.job(self.FIN)["id"], self.step(self.S4)["subs"])

    def left_behind(self, cut):
        a, b = "acme-app|claude/x/a|build", "acme-app|claude/x/b|build"
        log = [("put", "a1", dict(self.ON3, branch="claude/x/a")), ("claim", "a1", dict(state="claimed")),
               ("put", "b1", dict(self.ON3, branch="claude/x/b")), ("start", "b1", self.RUNS),
               ("depart", "b1", dict(action="removed", state="running", why="its run ended")),
               ("put", "b2", dict(self.ON4, branch="claude/x/b")), ("start", "b2", self.RUNS)]
        for i in range(0, len(log), cut):
            self.add(*log[i:i + cut])
        self.assertEqual((self.step(self.S3)["subs"], self.step(self.S4)["subs"]), ([self.job(a)["id"]], [self.job(b)["id"]]))
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "claimed"], ["step", "running"]))
        self.add(("start", "a1", self.RUNS))   # the older job's own words count again
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])

    def test_a_step_its_newest_job_left_takes_the_newest_one_still_there(self):
        self.left_behind(1)

    def test_a_step_its_newest_job_left_reads_so_in_one_pass_too(self):
        self.left_behind(7)

    def test_of_two_jobs_put_in_one_second_one_is_the_newest(self):
        self.add(("put", "a1", dict(self.ON3, branch="claude/x/a")), ("start", "a1", self.RUNS))
        self.rows.append(put(len(self.rows), self.rows[0]["at"], "b1", branch="claude/x/b", **self.ON3))
        self.run_pass()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])
        self.add(("depart", "a1", dict(action="removed", state="running", why="FAILED: x")))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])

    def test_a_held_next_in_a_file_read_before_its_jobs_put_is_followed(self):
        at = T0 + 10
        self.rows = [L(0, at + 20, "held", host="host-a", id="e2", live_id="e1", held="next", kind="build", state="running", **self.ON4),
                     L(1, at + 30, "depart", host="host-a", id="e1", action="replaced", state="running", next_id="e2"),
                     L(2, at + 40, "start", host="host-a", id="e2", state="running", was="claimed"),
                     put(0, at, "e1", **self.ON3)]
        self.assertEqual(self.run_pass(), 0)
        self.moved_to(self.S4, self.S3)
        self.assertEqual(self.step(self.S4)["labels"], ["step", "running"])

    def test_a_landing_read_before_its_builds_put_moves_to_the_builds_step(self):
        self.rows = [put(0, T0 + 50, "f1", kind="finish")]
        self.run_pass()
        self.assertIsNotNone(self.day())
        self.rows.append(put(0, T0 + 10, "e1", host="mac-z", **self.ON3))
        self.run_pass()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])
        self.rows.append(L(1, T0 + 60, "start", id="f1", state="running"))
        self.run_pass()
        self.assertEqual(sorted(self.step(self.S3)["subs"]), sorted([self.job()["id"], self.job(self.FIN)["id"]]))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "landing"])

    def test_a_live_landing_moved_by_its_builds_late_put_gives_the_step_its_label(self):
        self.rows = [put(0, T0 + 50, "f1", kind="finish"), L(1, T0 + 60, "start", id="f1", state="running")]
        self.run_pass()
        self.rows.append(put(0, T0 + 10, "e1", host="mac-z", **self.ON3))
        self.run_pass()
        self.run_pass()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "landing"])

    def test_a_landing_put_by_a_slower_clock_than_its_builds_is_the_newest(self):
        self.rows = [put(0, T0 + 60, "e1", host="mac-z", **self.ON3)]
        self.run_pass()
        self.rows += [L(0, T0 + 20, "depart", id="e1", action="replaced", next_id="f1", state="queued"),
                      put(1, T0 + 20, "f1", kind="finish"), L(2, T0 + 25, "start", id="f1", state="running")]
        self.run_pass()
        self.assertEqual((self.job(self.FIN)["labels"], self.step(self.S3)["labels"]), (["job", "landing"], ["step", "landing"]))

    def test_a_slow_clocks_landing_outranks_a_held_next_that_took_the_key_late(self):
        self.rows = [put(0, T0, "e1", host="mac-z", **self.ON3),
                     L(1, T0 + 20, "held", host="mac-z", id="e2", live_id="e1", held="next", kind="build", state="queued", **self.ON3),
                     L(2, T0 + 80, "depart", host="mac-z", id="e1", action="replaced", next_id="e2", state="queued"),
                     L(3, T0 + 81, "start", host="mac-z", id="e2", state="running"),
                     L(0, T0 + 60, "depart", id="e2", action="replaced", next_id="f1", state="running"),
                     put(1, T0 + 60, "f1", kind="finish"), L(2, T0 + 62, "start", id="f1", state="running")]
        self.run_pass()
        self.assertEqual((self.job(self.FIN)["labels"], self.step(self.S3)["labels"]), (["job", "landing"], ["step", "landing"]))

    def test_two_hand_overs_on_a_slower_clock_rank_each_after_the_last(self):
        self.rows = [put(0, T0 + 60, "e1", host="mac-z", **self.ON3),
                     L(0, T0 + 35, "depart", id="e1", action="replaced", next_id="f1", state="queued"),
                     put(1, T0 + 35, "f1", kind="finish"),
                     L(2, T0 + 40, "depart", id="f1", action="replaced", next_id="e2", state="queued"),
                     put(3, T0 + 40, "e2", **self.ON3), L(4, T0 + 45, "start", id="e2", state="running")]
        self.run_pass()
        self.assertEqual((self.job()["labels"], self.step(self.S3)["labels"]), (["job", "running"], ["step", "running"]))

    def test_a_stepless_landing_replaced_on_a_slower_clock_stays_under_its_day(self):
        self.rows = [put(0, T0 + 40, "f1", host="mac-z", kind="finish"), L(1, T0 + 41, "start", host="mac-z", id="f1", state="running"),
                     L(0, T0 + 30, "depart", id="f1", action="replaced", next_id="e1", state="running"), put(1, T0 + 30, "e1", **self.ON3)]
        self.run_pass()
        self.assertIn("implements no step", self.job(self.FIN)["body"])
        self.assertEqual(self.step(self.S3)["subs"], [self.job()["id"]])

    def test_a_persons_words_in_a_jobs_body_stay_when_it_moves(self):
        self.add(("put", "e1", self.ON3))
        mine = self.job()["body"]
        self.job()["body"] = "Job: a note above\r\n\r\n" + mine.replace("\n", "\r\n") + "\r\n\r\nand one below"
        self.add(("put", "e2", self.ON4))
        body = self.job()["body"]
        self.assertTrue(body.startswith("Job: a note above\n\nJob: ") and body.endswith("\n\nand one below"), body)
        self.assertEqual((body.count(self.S4), body.count(self.S3)), (1, 0))
        issue = self.job()
        issue["body"] = "all mine now"
        self.add(("put", "e3", self.ON3))
        self.assertEqual(issue["body"], "all mine now")

    def test_one_step_named_by_its_docs_archived_path_too_has_one_issue(self):
        self.add(("put", "e1", self.ON3))
        self.add(("put", "e2", dict(steps=[self.DOC.replace("docs/", "docs/record/") + " S3"])))
        self.assertEqual([k for k in self.state()["steps"]], [self.S3])

    def test_a_step_whose_landing_ended_done_waits_for_its_doc_as_planned(self):
        self.add(("put", "f1", dict(self.ON3, kind="finish")), ("start", "f1", self.RUNS))
        self.add(("word", "f1", dict(state="done", outcome="launched")))
        self.assertEqual((self.job(self.FIN)["state"], self.step(self.S3)["labels"]), ("closed", ["step", "planned"]))

    def test_a_stopped_build_proved_landed_leaves_its_step_no_stop(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.add(("word", "e1", dict(state="parked", outcome="FAILED: x")))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "stopped"])
        self.add(("word", "e1", dict(state="done", outcome="landed")))
        self.assertEqual((self.job()["state"], self.step(self.S3)["labels"]), ("closed", ["step", "planned"]))

    def test_a_step_gone_through_is_planned_though_the_hosts_clocks_differ(self):
        self.add(("put", "e1", self.ON3))
        self.rows += [L(0, T0 + 120, "depart", host="mac-c", id="e1", action="replaced", next_id="e2", state="queued"),
                      put(1, T0 + 120, "e2", host="mac-c", **self.ON4),
                      L(1, T0 + 115, "depart", id="e2", action="replaced", next_id="e3", state="queued"),
                      put(2, T0 + 115, "e3", steps=[self.DOC + " S5"])]
        self.run_pass()
        self.assertEqual([self.step(k)["labels"][1] for k in (self.S4, self.S4[:-1] + "5")], ["planned", "queued"])

    def test_a_step_left_while_closed_is_judged_by_the_label_it_missed(self):
        fails = ("word", "e1", dict(state="parked", was="running", why="FAILED: x"))
        for n, (first, then, want) in enumerate((([("start", "e1", self.RUNS), fails], [("put", "e2", None), ("start", "e2", self.RUNS)], "planned"),
                                                 ([], [("start", "e1", self.RUNS), fails], "stopped"))):
            with self.subTest(want=want):
                br, key = "claude/x/%d" % n, self.S3[:-1] + str(7 + n)
                on = dict(steps=[self.DOC + " S%d" % (7 + n)], branch=br)
                def said(rows):
                    self.add(*[(m, e + br, on if kw is None else kw) for m, e, kw in rows])
                said([("put", "e1", None)] + first)
                self.step(key)["state"] = "closed"
                said(then)
                said([("put", "e9", dict(self.ON4, branch=br))])
                self.step(key)["state"] = "open"
                self.sweep()
                self.assertEqual(self.step(key)["labels"], ["step", want])

    def test_a_held_next_that_never_took_the_key_moves_no_later_put(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS),
                 ("held", "e2", dict(self.ON4, live_id="e1", held="next", kind="build", state="running")))
        self.add(self.ENDS, ("put", "f1", dict(kind="finish")))
        self.assertIn(self.job(self.FIN)["id"], self.step(self.S3)["subs"])
        self.assertIsNone(self.step(self.S4))

    def test_a_held_next_is_its_steps_newest_job_from_when_it_took_the_key(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), ("put", "z1", dict(self.ON4, branch="claude/x/z")),
                 ("held", "e2", dict(self.ON4, live_id="e1", held="next", kind="build", state="running")))
        self.assertEqual(self.step(self.S4)["labels"], ["step", "queued"])
        self.add(("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("start", "e2", self.RUNS))
        self.assertEqual(self.step(self.S4)["labels"], ["step", "running"])

    def test_each_step_keeps_the_last_label_its_job_gave_it_in_one_pass(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), ("word", "e1", dict(state="parked", was="running", why="FAILED: x")),
                 ("depart", "e1", dict(action="replaced", state="parked", next_id="e2")), ("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.moved_to(self.S4, self.S3)
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "stopped"], ["step", "running"]))

    def test_another_jobs_later_steps_move_no_job(self):
        self.add(("put", "e1", {}), self.ENDS)
        self.add(("put", "e2", {}), ("put", "f1", dict(self.ON3, kind="finish")))
        self.assertEqual(self.state()["jobs"][self.JOB]["steps"], [])
        self.assertEqual(self.day()["subs"], [self.job()["id"]])
        self.add(("depart", "f1", dict(action="replaced", state="queued", next_id="e3")), ("put", "e3", {}))   # one after it follows
        self.assertIn(self.job()["id"], self.step(self.S3)["subs"])

    def test_a_days_last_job_moved_to_a_step_closes_the_day(self):
        self.add(("put", "e1", {}))
        self.assertEqual(self.day()["state"], "open")
        self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", self.ON3))
        self.assertEqual((self.day()["state"], self.day()["subs"]), ("closed", []))
        self.assertEqual(self.step(self.S3)["subs"], [self.job()["id"]])
        self.add(("put", "g1", dict(branch="claude/x/other")))   # a new stepless job opens the day again
        self.assertEqual(self.day()["state"], "open")

    def test_a_re_put_on_the_same_step_moves_nothing(self):
        self.add(("put", "e1", self.ON3), self.ENDS)
        self.hub.calls.clear()
        self.add(("put", "e2", self.ON3))
        self.assertFalse([c for c in self.hub.calls if c[1].endswith("/sub_issues")])
        self.assertFalse([c for c in self.hub.calls if c[0] == "PATCH" and "body" in c[2]])

    def test_a_chain_of_hand_overs_read_out_of_clock_order_keeps_its_steps(self):
        def chain(held, second):
            return [put(0, T0 + 10, "e1", steps=[self.DOC + " S3"]),
                    L(1, T0 + 40, "depart", id="e1", action="replaced", next_id="e2", state="running"),
                    L(2, T0 + second, "depart", id="e2", action="replaced", next_id="e3", state="running"),
                    L(3, T0 + 80, "start", id="e3", state="running")] + (
                    [L(0, T0 + held, "held", "host-a", id="e3", live_id="e2", kind="build", held="next", steps=[self.DOC + " S4"])] if held else [])
        for held, second, key in ((38, 70, self.S4), (45, 70, self.S4), (0, 38, self.S3)):
            for armed in (False, True):
                with self.subTest(held=held, second=second, armed=armed):
                    self.setUp()
                    if armed:
                        Path(self.tmp.name, "state", "state.json").unlink()
                        self.arm(chain(held, second))
                    else:
                        self.rows = chain(held, second)
                        self.clock[0] += 100
                        self.assertEqual(self.run_pass(), 0, self.err)
                        self.assertEqual(self.step(key)["labels"], ["step", "running"])
                    self.assertEqual(self.state()["branch_steps"]["acme-app|" + self.BR]["steps"], [key])

    def test_a_put_before_the_arming_gives_its_branch_its_steps(self):
        Path(self.tmp.name, "state", "state.json").unlink()
        self.arm([put(0, T0 - 90, "e1", steps=[self.DOC + " S3"]), L(1, T0 - 80, "start", id="e1", state="running"),
                  L(2, T0 - 70, "held", id="h1", live_id="e1", kind="build", held="next", steps=[self.DOC + " S4"]),
                  L(3, T0 - 60, "depart", id="e1", action="replaced", next_id="h1", state="running")])
        self.assertEqual(self.state()["branch_steps"]["acme-app|" + self.BR]["steps"], [self.S4])
        self.add(("put", "f1", dict(kind="finish")))
        self.assertEqual(self.step(self.S4)["subs"], [self.job(self.FIN)["id"]])
        self.assertIsNone(self.step(self.S3))


class TestStepRefusals(StepBase):
    """No answer, or a 5xx, ends the pass. What it left is owed, and the next pass writes it once."""

    def refused_once(self, method, path, *lines):
        self.hub.fail.append((method, path, 502, {}))
        self.assertEqual(self.add(*lines), 5)
        self.assertEqual(self.hub.fail, [])
        self.assertEqual(self.run_pass(), 0, self.err)

    def test_a_refused_label_of_a_step_a_job_left_is_owed(self):
        self.add(("put", "a1", dict(self.ON3, branch="claude/x/a")), ("put", "e1", self.ON3), ("start", "e1", self.RUNS), self.ENDS)
        step = self.step(self.S3)
        self.refused_once("PATCH", r"/issues/%d$" % step["number"], ("put", "e2", self.ON4))
        self.assertEqual(step["labels"], ["step", "queued"])

    def test_a_refused_step_create_keeps_the_move_for_the_next_pass(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), ("held", "e2", dict(self.ON4, live_id="e1", held="next", kind="build", state="running")))
        self.refused_once("POST", r"/issues$", ("depart", "e1", dict(action="replaced", state="running", next_id="e2")),
                          ("start", "e2", self.RUNS))
        self.assertEqual((self.step(self.S4)["subs"], self.step(self.S3)["subs"]), ([self.job()["id"]], []))
        self.assertEqual(self.step(self.S4)["labels"], ["step", "running"])
        self.assertEqual(len(self.job()["comments"]), 2)

    def test_a_move_no_label_came_with_is_owed_too(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS),
                 ("held", "e2", dict(self.ON4, live_id="e1", held="next", kind="build", state="running")))
        self.refused_once("POST", r"/issues$", ("depart", "e1", dict(action="replaced", state="running", next_id="e2")))
        self.assertEqual(self.step(self.S4)["subs"], [self.job()["id"]])

    def test_a_refused_hang_or_body_of_a_move_is_written_by_the_next_pass(self):
        for n, (method, path) in enumerate((("POST", r"/sub_issues$"), ("PATCH", r"/issues/\d+$"))):
            with self.subTest(path=path):
                br = "claude/x/%d" % n
                a, b = "a%d" % n, "b%d" % n
                self.add(("put", a, dict(self.ON3, branch=br)))
                self.refused_once(method, path, ("depart", a, dict(action="replaced", state="queued", next_id=b)),
                                  ("put", b, dict(self.ON4, branch=br)))
                job = self.job("acme-app|%s|build" % br)
                self.assertIn(job["id"], self.step(self.S4)["subs"])
                self.assertIn(self.S4, job["body"])
                self.assertEqual(len(job["comments"]), 2)

    def test_a_refused_step_label_is_owed_and_written_once(self):
        self.add(("put", "e1", self.ON3))
        n = self.step(self.S3)["number"]
        self.refused_once("PATCH", r"/issues/%d$" % n, ("start", "e1", self.RUNS))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])
        self.assertEqual(self.job()["labels"], ["job", "running"])
        self.hub.calls.clear()
        self.run_pass()
        self.assertEqual(self.hub.calls, [])

    def test_a_refused_comment_moves_nothing_and_folds_again(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.add(("put", "z1", dict(self.ON3, branch="claude/x/z")))   # a newer job of S3
        n = self.job()["number"]
        self.hub.fail.append(("POST", r"/issues/%d/comments$" % n, 502, {}))
        self.assertEqual(self.add(("word", "e1", dict(state="parked", was="running", why="FAILED: x")),
                                  ("depart", "e1", dict(action="replaced", state="parked", next_id="e2")), ("put", "e2", self.ON4)), 5)
        self.assertIsNone(self.step(self.S4))
        self.assertIn(self.job()["id"], self.step(self.S3)["subs"])
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.step(self.S4)["subs"], [self.job()["id"]])
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "queued"], ["step", "queued"]))

    def test_a_refused_comment_keeps_the_last_word_its_job_gave(self):
        self.add(("put", "a1", dict(self.ON3, branch="claude/x/a")), ("claim", "a1", dict(state="claimed")))
        n = self.job("acme-app|claude/x/a|build")["number"]
        self.refused_once("POST", r"/issues/%d/comments$" % n, ("start", "a1", dict(self.RUNS, was="claimed")),
                          ("depart", "a1", dict(action="removed", state="running", why="its run ended")))
        self.add(("put", "e1", self.ON3))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])
        self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", self.ON4))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])   # a1's, the newest still on it

    def labels_written(self, key):
        path = r"/issues/%d$" % self.step(key)["number"]
        return [b["labels"] for m, p, b in self.hub.calls if m == "PATCH" and re.search(path, p) and "labels" in b]

    def test_a_refused_comment_never_plans_the_step_its_job_moves_to(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.hub.fail += [("POST", r"/issues/%d/comments$" % self.job()["number"], 502, {})] * 4
        self.assertEqual(self.add(("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("put", "e2", self.ON4),
                                  ("start", "e2", self.RUNS)), 5)
        for _ in range(3):
            self.assertEqual(self.run_pass(), 5)
            self.assertIsNone(self.step(self.S4))   # it waits for the comment, as the move does
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.labels_written(self.S4), [["step", "running"]])
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["subs"]), (["step", "planned"], [self.job()["id"]]))

    def test_a_held_next_that_ran_and_ended_within_a_refused_pass_keeps_its_steps_label(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS),
                 ("held", "e2", dict(self.ON4, live_id="e1", held="next", kind="build", state="running")))
        self.refused_once("POST", r"/issues/%d/comments$" % self.job()["number"],
                          ("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("start", "e2", self.RUNS),
                          (self.ENDS[0], "e2", self.ENDS[2]))
        self.assertEqual((self.step(self.S4)["labels"], self.job()["state"]), (["step", "running"], "closed"))

    def test_a_refused_comment_keeps_the_label_its_new_step_is_owed_over_another_jobs(self):
        self.add(("put", "b1", dict(self.ON4, branch="claude/x/b")), ("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.refused_once("POST", r"/issues/%d/comments$" % self.job()["number"],
                          ("held", "e2", dict(self.ON4, live_id="e1", held="next", kind="build", state="running")),
                          ("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("start", "e2", self.RUNS),
                          (self.ENDS[0], "e2", self.ENDS[2]))
        self.assertEqual(self.step(self.S4)["labels"], ["step", "running"])

    def test_a_guarded_pass_after_a_refused_comment_leaves_the_steps_label_owed(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.hub.fail.append(("POST", r"/issues/%d/comments$" % self.job()["number"], 502, {}))
        self.assertEqual(self.add(("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("put", "e2", self.ON4),
                                  ("start", "e2", self.RUNS)), 5)
        self.guarded.add("acme-app")
        self.run_pass()
        self.guarded.clear()
        self.run_pass()
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "running"]))

    def test_a_step_whose_missed_labels_write_is_refused_still_takes_it(self):
        for n, method in enumerate(("GET", "PATCH")):
            with self.subTest(method=method):
                a, on, key = "a%d" % n, dict(steps=[self.DOC + " S%d" % (7 + n)], branch="claude/x/%d" % n), self.S3[:-1] + str(7 + n)
                self.add(("put", a, on))
                step = self.step(key)
                step["state"] = "closed"
                self.add(("start", a, self.RUNS))
                step["state"] = "open"
                self.hub.fail.append((method, r"/issues/%d$" % step["number"], 502, {}))
                self.assertEqual((self.sweep(), self.sweep()), (5, 0))
                self.assertEqual(step["labels"], ["step", "running"])

    def test_a_step_gone_through_within_a_refused_pass_is_planned(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.refused_once("POST", r"/issues/%d/comments$" % self.job()["number"],
                          ("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("put", "e2", self.ON4),
                          ("start", "e2", self.RUNS), ("depart", "e2", dict(action="replaced", state="running", next_id="e3")),
                          ("put", "e3", dict(steps=[self.DOC + " S5"])), ("start", "e3", self.RUNS))
        self.assertEqual([self.step(k)["labels"][1] for k in (self.S3, self.S4, self.S4[:-1] + "5")], ["planned", "planned", "running"])

    def test_a_pass_cut_between_two_jobs_leaves_the_later_steps_with_the_branch(self):
        self.hub.fail.append(("POST", r"/issues/\d+/comments$", 502, {}))   # the landing's, read first
        self.rows = [put(0, T0 + 10, "f1", kind="finish", steps=[self.DOC + " S3"]),
                     L(1, T0 + 20, "depart", id="f1", action="replaced", state="queued", next_id="e1"),
                     put(2, T0 + 20, "e1", steps=[self.DOC + " S4"])]
        self.assertEqual(self.run_pass(), 5)
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.state()["branch_steps"]["acme-app|" + self.BR]["steps"], [self.S4])
        self.assertIn(self.job(self.FIN)["id"], self.step(self.S3)["subs"])
        self.assertIn(self.job()["id"], self.step(self.S4)["subs"])

    def test_lines_under_a_guard_leave_the_steps_owed_until_it_is_lifted(self):
        self.add(("put", "e1", self.ON3))
        self.guarded.add("acme-app")
        self.hub.calls.clear()
        self.words["S3"] = "done"
        self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.sweep()
        self.assertEqual(self.hub.calls, [])
        self.guarded.clear()
        self.words.clear()
        self.run_pass()
        self.assertEqual(self.step(self.S4)["subs"], [self.job()["id"]])
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "running"]))

    def test_a_state_from_before_the_steps_is_read(self):
        self.add(("put", "e1", {}))
        path = Path(self.tmp.name, "state", "state.json")
        st = self.state()
        for k in ("steps", "branch_steps", "checked"):
            del st[k]
        del st["jobs"][self.JOB]["steps"], st["ids"]["e1"]["steps"]
        path.write_text(json.dumps(st))
        self.add(("start", "e1", self.RUNS))
        self.assertEqual(self.job()["labels"], ["job", "running"])
        self.add(("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("put", "e2", self.ON3))
        self.assertEqual(self.step(self.S3)["subs"], [self.job()["id"]])


class TestDocClose(StepBase):
    def test_a_step_closes_from_its_doc(self):
        self.add(("put", "e1", dict(steps=[self.DOC + " S3", self.DOC + " S4"])))
        self.words.update(S3="done", S4="superseded")
        self.sweep()
        for key, reason, word in ((self.S3, "completed", "done"), (self.S4, "not_planned", "superseded")):
            step = self.step(key)
            self.assertEqual((step["state"], step["state_reason"], step["labels"]), ("closed", reason, ["step"]))
            self.assertEqual([c.partition("\n")[0] for c in step["comments"]], ["Closed from its doc: `%s` on main reads this step %s." % (key, word)])
        self.hub.calls.clear()
        self.sweep()
        self.assertEqual(self.hub.calls, [])
        self.add(("start", "e1", self.RUNS))   # a job still moving labels no closed step
        self.assertEqual((self.step(self.S3)["state"], self.step(self.S3)["labels"]), ("closed", ["step"]))

    def test_a_doc_is_read_once_for_all_its_steps_and_at_most_every_15_minutes(self):
        self.add(("put", "e1", dict(steps=[self.DOC + " S3", self.DOC + " S4"])))
        self.sweep()
        self.read.clear()
        self.run_pass()
        self.clock[0] += w.DOC_EVERY - 1
        self.run_pass()
        self.assertEqual(self.read, [])
        self.clock[0] += 1
        self.run_pass()
        self.assertEqual(self.read, [self.DOC])
        self.clock[0] -= 86400   # a clock set right by a day stops no sweep
        self.run_pass()
        self.assertEqual(len(self.read), 2)

    def test_a_step_its_keyword_closed_gets_no_comment(self):
        self.add(("put", "e1", self.ON3))
        self.step(self.S3)["state"] = "closed"
        self.words["S3"] = "done"
        self.sweep()
        self.assertEqual(self.step(self.S3)["comments"], [])
        self.assertFalse(self.state()["steps"][self.S3]["open"])

    def test_a_step_opened_again_closes_from_its_doc_only_where_it_was_closed_before_it(self):
        self.add(("put", "e1", dict(steps=[self.DOC + " S3", self.DOC + " S4"])), ("start", "e1", self.RUNS))
        self.step(self.S3)["state"] = "closed"   # by a person, too early; the job's next word reads it so
        self.add(self.ENDS)
        self.add(("put", "e2", {}))
        self.assertFalse(self.state()["steps"][self.S3]["open"])
        self.step(self.S3)["state"] = "open"
        self.sweep()
        self.assertEqual(self.step(self.S3)["state"], "open")
        self.words.update(S3="done", S4="done")
        self.sweep()
        self.assertEqual([self.step(k)["state"] for k in (self.S3, self.S4)], ["closed"] * 2)
        self.step(self.S4)["state"] = "open"   # by a person, after its doc's close: that stands
        self.hub.calls.clear()
        self.sweep()
        self.assertEqual((self.step(self.S4)["state"], self.hub.calls), ("open", []))
        self.words.clear()   # a doc that does not read takes nothing back
        self.sweep()
        self.words.update(S3="done", S4="done")
        self.sweep()
        self.assertEqual((self.step(self.S4)["state"], self.hub.calls), ("open", []))
        self.words["S4"] = "wip"   # its doc says the step was taken up again, so its next done closes it
        self.sweep()
        self.assertEqual((self.step(self.S4)["state"], self.step(self.S4)["labels"]), ("open", ["step", "queued"]))   # e2's
        self.words["S4"] = "done"
        self.sweep()
        self.assertEqual(self.step(self.S4)["state"], "closed")

    def test_a_settled_step_a_person_opened_takes_its_live_jobs_label(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.words["S3"] = "done"
        self.sweep()
        self.add(self.ENDS)
        self.add(("put", "e2", self.ON3), ("start", "e2", self.RUNS))
        self.assertEqual((self.step(self.S3)["state"], self.step(self.S3)["labels"]), ("closed", ["step"]))
        self.step(self.S3)["state"] = "open"
        self.sweep()
        self.assertEqual((self.step(self.S3)["state"], self.step(self.S3)["labels"]), ("open", ["step", "running"]))

    def test_a_settled_step_with_no_live_job_is_read_no_more(self):
        self.add(("put", "f1", dict(self.ON3, kind="finish")), ("start", "f1", self.RUNS))
        self.words["S3"] = "done"
        self.sweep()
        self.add(("word", "f1", dict(state="done", outcome="launched")))
        self.hub.calls.clear()
        self.sweep()
        self.sweep()
        self.assertEqual(self.hub.calls, [])

    def test_a_step_taken_up_again_with_no_live_job_reads_planned(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.add(self.ENDS)
        self.words["S3"] = "done"
        self.sweep()
        self.step(self.S3)["state"] = "open"
        self.words["S3"] = "wip"
        self.sweep()
        self.assertEqual((self.step(self.S3)["state"], self.step(self.S3)["labels"]), ("open", ["step", "planned"]))

    def test_a_step_taken_up_again_keeps_the_stop_its_newest_job_gave_it_since(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.add(self.ENDS)
        self.words["S3"] = "done"
        self.sweep()
        self.step(self.S3)["state"] = "open"
        self.add(("put", "e2", self.ON3), ("start", "e2", self.RUNS))
        self.add(("depart", "e2", dict(action="removed", state="running", why="FAILED: its check failed")))
        self.assertEqual((self.job()["state"], self.step(self.S3)["labels"]), ("closed", ["step", "stopped"]))
        self.words["S3"] = "wip"
        self.sweep()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "stopped"])

    def test_a_step_taken_up_again_takes_no_word_of_a_job_that_left_it(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.words["S3"] = "done"
        self.sweep()
        self.add(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.step(self.S3)["state"] = "open"
        self.words["S3"] = "wip"
        self.sweep()
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "running"]))

    def test_an_owed_comment_goes_out_with_no_keel(self):
        self.add(("put", "e1", dict(steps=[self.DOC + " S3", self.DOC + " S4"])))
        self.words["S4"] = "done"
        self.hub.fail.append(("POST", r"/issues/%d/comments$" % self.step(self.S4)["number"], 502, {}))
        self.sweep()
        self.assertEqual((self.step(self.S4)["state"], self.step(self.S4)["comments"]), ("closed", []))
        with patch.object(w, "keel", lambda: None):
            self.sweep()
        self.assertEqual(len(self.step(self.S4)["comments"]), 1)

    def test_with_no_keel_a_sweep_says_so_in_one_line(self):
        self.add(("put", "e1", dict(steps=[self.DOC + " S3", self.DOC + " S4"])))
        self.words["S3"], said = "done", []
        self.clock[0] += w.DOC_EVERY + 1
        with patch.object(w, "keel", lambda: None):
            w.run_pass(out=said.append)
        self.assertEqual(said, ["helm issues: keel not installed or not loading; no step closes from its doc"])
        self.assertEqual(self.step(self.S3)["state"], "open")

    def test_a_refused_doc_close_or_comment_is_said_once(self):
        for method, tail in (("PATCH", ""), ("POST", "/comments")):
            with self.subTest(method=method):
                key, eid = (self.S3, "e1") if method == "PATCH" else (self.S4, "e2")
                self.add(("put", eid, dict(steps=[key.split(":")[1].replace("#", " ")], branch="claude/x/" + eid)))
                self.words[key[-2:]] = "done"
                self.hub.fail.append((method, r"/issues/%d%s$" % (self.step(key)["number"], tail), 502, {}))
                self.clock[0] += w.DOC_EVERY + 1
                self.assertEqual(self.run_pass(), 5)
                self.sweep()
                self.sweep()
                self.assertEqual((self.step(key)["state"], len(self.step(key)["comments"])), ("closed", 1))


class TestStepPure(unittest.TestCase):
    def test_step_keys(self):
        keys = lambda steps: w.step_keys("app", {"steps": steps})
        self.assertEqual(keys(["docs/p.md S1", "docs/p.md S1", "docs/q.md S12"]), ["app:docs/p.md#S1", "app:docs/q.md#S12"])
        self.assertEqual(keys(["docs/p.md S1", "./docs/p.md S1", "docs//p.md S1"]), ["app:docs/p.md#S1"])   # one step, one issue
        self.assertEqual([keys(x) for x in (None, "docs/p.md S1", ["S1", "docs/p.md", 5, None])], [[]] * 3)
        self.assertEqual(w.step_parts("app:docs/a#b.md#S1"), ("app", "docs/a#b.md", "S1"))

    def test_a_docs_steps_are_read_on_main_by_keels_parser(self):
        plan = ("# Plan\n\n- **S1 — a sample outside the plan** — x · status: done\n\n## Action plan\n\n"
                "- **S1 — a** — x · status: not started\n- **S2 — b** — keel writes `status: done` · status: done 2026-11-01 b\n"
                "- **S3 — c** — z · status: superseded by S4\n- **S4 — d** — y · status: done 2026-11-01 b — was wip\n"
                "\n```\n- **S1 — a fence** — x · status: done\n```\n")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d, "app")
            (root / "docs").mkdir(parents=True)
            env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
            git = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, env=env, capture_output=True)
            git("init", "-q", "-b", "main")
            (root / "docs/p.md").write_text(plan)
            git("add", "-A")
            git("commit", "-qm", "p")
            with patch.object(w._common(), "PROJECTS", Path(d)):
                self.assertEqual(w.doc_plan("app", "docs/p.md")["words"], {"S1": "not started", "S2": "done", "S3": "superseded", "S4": "done"})
                (root / "docs/p.md").write_text(plan.replace("superseded by S4", "wip"))
                git("commit", "-qam", "local")
                git("update-ref", "refs/remotes/origin/main", "HEAD~1")   # origin's main is the one that counts
                self.assertEqual(w.doc_plan("app", "docs/p.md")["words"]["S3"], "superseded")
                self.assertEqual((w.doc_plan("app", "docs/none.md"), w.doc_plan("no-such-app", "docs/p.md")), ({}, {}))
                (root / "docs/new.md").write_text(plan)
                git("add", "-A")
                git("commit", "-qm", "a doc only the local main holds")
                self.assertEqual(w.doc_plan("app", "docs/new.md"), {})
                (root / "docs/record").mkdir()
                git("mv", "docs/new.md", "docs/record/new.md")
                git("commit", "-qm", "archived")
                git("update-ref", "refs/remotes/origin/main", "HEAD")
                self.assertEqual(w.doc_plan("app", "docs/new.md")["words"]["S2"], "done")


class TestPersonsLabels(StateBase):
    def test_a_label_a_person_added_stays_through_a_jobs_state_changes(self):
        self.arm()
        self.add(("put", "e1", {}))
        job = self.hub.find("job", self.JOB)
        job["labels"] = ["urgent", "job", "queued", "area: tide"]   # a person's two, around the writer's own
        self.hub.calls.clear()
        self.add(("start", "e1", dict(state="running")))
        self.assertEqual(job["labels"], ["job", "urgent", "area: tide", "running"])
        at = "/repos/%s/issues/%d" % (REPO, job["number"])
        self.assertEqual([c[0] for c in self.hub.calls if c[1] == at], ["GET", "PATCH"])   # one read, then the one write
        self.add(self.ENDS)
        self.reads(self.JOB, "closed", "completed", ["job", "urgent", "area: tide"])
        self.add(("put", "e2", {}))
        self.reads(self.JOB, "open", None, ["job", "urgent", "area: tide", "queued"])
        job["labels"] = ["urgent", "queued"]   # a `job` label a person took off comes back, once
        self.add(("start", "e2", dict(state="running")))
        self.assertEqual(job["labels"], ["job", "urgent", "running"])
        job["labels"] = ["Job", "Running", "Urgent"]   # GitHub answers a label in the case the repo holds it in
        self.add(("depart", "e2", dict(action="removed", state="running", why="cancelled by mac-b")))
        self.assertEqual(job["labels"], ["job", "Urgent", "stopped"])

    def test_a_label_a_person_adds_while_the_write_gap_runs_stays(self):
        self.arm()
        self.add(("put", "e1", {}), self.ENDS)
        job = self.hub.find("job", self.JOB)

        def person(_):
            if "look-%d" % len(self.hub.calls) not in job["labels"]:
                job["labels"].append("look-%d" % len(self.hub.calls))
        for line in (("word", "e1", dict(state="ended", was="running", outcome="failed", why="its run ended: failed")),   # its reason moves
                     ("put", "e2", {}), ("start", "e2", dict(state="running"))):
            before = set(job["labels"]) - {"job", "queued", "running", "stopped"}
            with patch.object(w.time, "sleep", person):
                self.add(line)
            now = set(job["labels"]) - {"job", "queued", "running", "stopped"}
            self.assertTrue(before < now, (line, before, now))
            self.assertEqual({x for x in now if x.startswith("look-")}, now)
            added = [x for x in job["labels"] if x.startswith("look-")]
            self.assertEqual(len(added), len(set(added)))
        self.reads(self.JOB, "open", None, ["job"] + [x for x in job["labels"] if x.startswith("look-")] + ["running"])

    def test_a_label_a_person_added_stays_on_a_days_issue(self):
        self.arm()
        self.add(("put", "e1", {}))
        day = self.day()
        day["labels"].append("pinned")
        self.add(self.ENDS)
        self.assertEqual((day["state"], day["labels"]), ("closed", ["jobs-day", "pinned"]))
        self.add(("put", "x1", dict(branch="claude/x/other")))   # a new job opens the day's issue again
        self.assertEqual((day["state"], day["labels"]), ("open", ["jobs-day", "pinned"]))
        self.add(("depart", "x1", dict(action="removed", state="running", why="its run ended")))
        self.assertEqual((day["state"], day["labels"]), ("closed", ["jobs-day", "pinned"]))
        for method, path, body in self.hub.calls:
            if method == "PATCH" and path.endswith("/issues/%d" % day["number"]):
                self.assertNotIn("labels", body)


class TestLimitsOfGitHub(StateBase):
    """S9: a refusal that names a limit ends the pass, and no request goes out before the time it asks for."""

    def test_not_before(self):
        with patch.object(w, "now", lambda: 1000.7):
            for hdrs, want in (({"retry-after": "30"}, 1030), ({"x-ratelimit-remaining": "0", "x-ratelimit-reset": "5000"}, 5000),
                               ({"x-ratelimit-reset": "5000"}, 5000), ({"x-ratelimit-remaining": "12", "x-ratelimit-reset": "5000"}, 1060),
                               ({"x-ratelimit-remaining": "0", "x-ratelimit-reset": "900"}, 1001), ({}, 1060),
                               ({"retry-after": "Fri, 14 Nov 2026 20:00:00 GMT", "x-ratelimit-reset": "5000"}, 5000),
                               ({"retry-after": "inf"}, 1060), ({"retry-after": "-5"}, 1060)):
                self.assertEqual(w.not_before(hdrs), want, hdrs)

    def test_a_limit_ends_the_pass_and_no_request_goes_out_before_its_time(self):
        fast = {"message": "Validation Failed", "errors": [{"message": "was submitted too quickly"}]}
        for st, data, hdrs, wait in ((429, None, {"retry-after": "120"}, 120), (403, None, {"x-ratelimit-reset": str(T0 + 999)}, 899),
                                     (422, fast, {}, 60)):
            for road in (r"/issues$", r"/comments$", r"/sub_issues$", r"/issues/\d+$"):
                with self.subTest(st=st, road=road):
                    self.setUp()
                    self.arm()
                    real, hits = self.hub.request, [1]

                    def request(method, url, headers, body=None):
                        if hits and method != "GET" and re.search(road, url):
                            hits.pop()
                            return st, data, hdrs
                        return real(method, url, headers, body)
                    self.rows = [put(0, T0 + 10, "e1"), L(1, T0 + 20, "start", id="e1", state="running")]
                    with patch.object(issues, "request", request):
                        self.assertEqual(self.run_pass(), 5)
                        until = self.state()["not_before"]
                        self.assertEqual(until, T0 + 100 + wait)
                        self.assertIn("no request before %s" % w.sf_time(until), self.err[-1])
                        self.hub.calls.clear()
                        self.clock[0] = until - 1
                        self.assertEqual(self.run_pass(), 0)
                        self.assertEqual(self.hub.calls, [])
                        self.assertIn(w.sf_time(until), self.out[-1])
                        self.clock[0] = until
                        self.assertEqual(self.run_pass(), 0)
                    self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "running"])["comments"]), 1)
                    self.assertEqual(len(self.hub.issues), 2)

    def test_a_wait_kept_by_a_clock_that_ran_ahead_is_ignored(self):
        for ahead in 7200, 400 * 86400:
            with self.subTest(ahead=ahead):
                self.setUp()
                self.arm()
                right = self.clock[0]
                self.clock[0] = right + ahead
                self.hub.fail.append(("POST", r"/issues$", 403, {"retry-after": "60"}))
                self.rows = [put(0, T0 + 10, "e1")]
                self.assertEqual(self.run_pass(), 5)
                self.clock[0] = right
                self.hub.calls.clear()
                self.assertEqual((self.run_pass(), self.hub.calls), (0, []))   # the minute GitHub asked for, from now
                self.clock[0] = right + 60
                self.assertEqual(self.run_pass(), 0)
                self.reads(self.JOB, "open", None, ["job", "queued"])
                self.clock[0] = right + ahead   # nor is it kept until then
                self.assertEqual(self.add(("start", "e1", dict(state="running"))), 0)
                self.reads(self.JOB, "open", None, ["job", "running"])

    def test_a_wait_of_hours_github_asks_for_is_kept(self):
        self.arm()
        self.hub.fail.append(("POST", r"/issues$", 429, {"retry-after": "7200"}))
        self.rows = [put(0, T0 + 10, "e1")]
        self.assertEqual(self.run_pass(), 5)
        self.hub.calls.clear()
        for later in 60, 7139:
            self.clock[0] += later
            self.assertEqual((self.run_pass(), self.hub.calls), (0, []))
        self.clock[0] += 1
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "queued"])

    def test_a_time_is_said_in_san_francisco(self):
        self.assertEqual(w.sf_time(T0), dt.datetime.fromtimestamp(T0, w.dt.timezone(dt.timedelta(hours=-8))).strftime("%H:%M:%S"))

    def test_the_rolling_hour_holds_400_content_writes(self):
        self.arm()
        self.add(("put", "e1", {}))
        self.assertEqual(len(self.state()["content"]), 3)   # the day, the job and its comment: a state or a hang is none
        path = Path(self.tmp.name, "state", "state.json")
        path.write_text(json.dumps(dict(self.state(), content=[self.clock[0]] * w.HOUR_CONTENT_MAX)))
        self.hub.calls.clear()
        self.assertEqual(self.add(("start", "e1", dict(state="running"))), 5)
        self.assertEqual(self.hub.calls, [])
        self.assertIn("content-creating writes in the last hour", self.err[-1])
        path.write_text(json.dumps(dict(self.state(), content=[self.clock[0] + 7200] * w.HOUR_CONTENT_MAX)))
        self.assertEqual(self.run_pass(), 5)   # stamped by a clock that ran ahead: sent within this hour all the same
        self.clock[0] += 3600
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "running"])

    def test_a_full_hour_keeps_a_move_for_the_pass_that_can_write_it(self):
        self.arm()
        self.add(("put", "e1", {}))
        with patch.object(w, "HOUR_CONTENT_MAX", 3):
            self.assertEqual(self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", {}),
                                      ("start", "e2", dict(state="running"))), 5)
            self.assertEqual(self.state()["jobs"][self.JOB]["entry"], "e1")
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "running"])
        self.assertEqual(self.state()["jobs"][self.JOB]["entry"], "e2")

    def test_a_long_batch_goes_as_several_comments(self):
        n = w.COMMENT_LINES
        self.arm()
        self.add(("put", "e1", {}), *[("set", "e1", dict(state="queued", fields=["seen"]))] * (n - 2),
                 ("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", {}), ("start", "e2", dict(state="running")))
        job = self.reads(self.JOB, "open", None, ["job", "running"])
        self.assertEqual([c.count("\n") for c in job["comments"]], [n, 2])
        self.assertEqual(self.state()["cursor"][DAY + "/mac-b"], n + 2)

    def test_a_refusal_between_two_comments_of_a_batch_repeats_neither(self):
        n = w.COMMENT_LINES
        self.arm()
        self.add(("put", "e1", {}))
        self.hub.fail += [("POST", r"/comments$", 201, {}), ("POST", r"/comments$", 502, {})]   # the first taken, though the hub keeps none
        self.assertEqual(self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", {}),
                                  *[("set", "e2", dict(state="queued", fields=["seen"]))] * n, ("start", "e2", dict(state="running"))), 5)
        self.assertEqual(self.run_pass(), 0)
        job = self.reads(self.JOB, "open", None, ["job", "running"])
        self.assertEqual([c.count("\n") for c in job["comments"]], [1, 3])
        self.assertEqual(self.state()["jobs"][self.JOB]["entry"], "e2")


class Dies(BaseException):
    """The process killed: nothing after it runs, the state's save included."""


class TestLostAnswers(StepBase):
    """S9: a write whose answer, or whose save, was lost is found by its marker and never sent twice."""

    def losing(self, method, road, how, done=True):
        """GitHub's request, whose first METHOD call to ROAD ends HOW: "answer" none comes, "kill" the process dies; DONE:
        GitHub took it first."""
        real, hits, save = self.hub.request, [1], w.Writer.save

        def request(m, url, headers, body=None):
            if hits and m == method and re.search(road, url):
                hits.pop()
                if done:
                    real(m, url, headers, body)
                if how == "kill":
                    raise Dies()
                return 0, None, {}
            return real(m, url, headers, body)

        def no_save(writer):
            if not isinstance(sys.exc_info()[1], Dies):
                save(writer)
        for p in (patch.object(issues, "request", request), patch.object(w.Writer, "save", no_save)):
            p.start()
            self.addCleanup(p.stop)

    def lost(self, *lines):
        try:
            self.assertEqual(self.add(*lines), 5)
        except Dies:
            pass
        self.clock[0] += 60
        self.assertEqual(self.run_pass(), 0, self.err)

    def test_a_comment_is_found_by_its_marker(self):
        for how in ("answer", "kill"):
            for done in (True, False):
                with self.subTest(how=how, done=done):
                    self.setUp()
                    self.add(("put", "e1", self.ON3))
                    self.losing("POST", r"/comments$", how, done)
                    self.lost(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", self.ON4), ("start", "e2", self.RUNS))
                    job = self.reads(self.JOB, "open", None, ["job", "running"])
                    self.assertEqual([c.count("\n") for c in job["comments"]], [1, 3])
                    self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "running"]))
                    self.assertEqual(self.step(self.S4)["subs"], [job["id"]])
                    st = self.state()
                    self.assertEqual((st["pending"], st["cursor"][DAY + "/mac-b"]), (None, 4))
                    self.assertEqual({"back", "owed", "follow"} & {k for k, v in st["jobs"][self.JOB].items() if v}, set())
                    self.hub.calls.clear()
                    self.run_pass()
                    self.assertEqual(self.hub.calls, [])

    def test_a_create_is_found_by_its_keys_marker(self):
        for how in ("answer", "kill"):
            for nth, kind in enumerate(("step", "job", "jobs-day")):
                with self.subTest(how=how, kind=kind):
                    self.setUp()
                    real = self.hub.request
                    # the create of KIND alone: the others are let through
                    self.losing("POST", r"/issues$", how)
                    lossy, issues.request = issues.request, None
                    issues.request = lambda m, url, h, body=None, lossy=lossy: (lossy if (body or {}).get("labels", [None])[0] == kind else real)(m, url, h, body)
                    self.lost(("put", "e1", {} if kind == "jobs-day" else self.ON3), ("start", "e1", self.RUNS))
                    self.assertEqual(sorted(it["labels"][0] for it in self.hub.issues.values()), ["job", "jobs-day" if kind == "jobs-day" else "step"])
                    self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "running"])["comments"]), 1)
                    self.assertEqual(self.state()["creating"], {})

    def test_a_lost_create_is_found_whatever_this_hosts_clock_says(self):
        for ahead, after in (300, 300), (86400, 0):   # ahead still, and right again
            with self.subTest(ahead=ahead):
                self.setUp()
                at = self.clock[0]
                self.hub.now = lambda at=at: at
                self.losing("POST", r"/issues$", "answer")
                self.clock[0] = at + ahead - 100   # `add` moves it on
                self.assertEqual(self.add(("put", "e1", self.ON3)), 5)
                self.clock[0] = at + after + 60
                self.assertEqual(self.run_pass(), 0)
                self.assertEqual(sorted(it["labels"][0] for it in self.hub.issues.values()), ["job", "step"])

    def test_a_lost_create_is_found_after_another_keys_create(self):
        self.losing("POST", r"/issues$", "answer")
        self.assertEqual(self.add(("put", "e1", self.ON3)), 5)
        # an older line from another host sorts first: its creates come before the lost one's again
        self.rows.insert(0, put(0, T0 + 5, "x1", branch="claude/x/other", host="mac-c"))
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len([it for it in self.hub.issues.values() if "step" in it["labels"]]), 1)
        self.assertEqual(self.state()["creating"], {})

    def test_a_marker_past_the_first_page_is_found(self):
        self.losing("POST", r"/issues$", "answer")
        self.assertEqual(self.add(("put", "e1", self.ON3)), 5)
        for n in range(2, 105):
            self.hub.issues[n] = dict(self.hub.issues[1], number=n, id=1000 + n, body="", labels=["step"], comments=[], subs=[])
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.state()["steps"][self.S3]["n"], 1)

    def test_a_marker_past_the_first_page_of_comments_is_found(self):
        self.add(("put", "e1", {}))
        self.job()["comments"] += ["a person's"] * 150
        self.losing("POST", r"/comments$", "answer")
        self.lost(("start", "e1", self.RUNS))
        self.assertEqual(len(self.job()["comments"]), 152)

    def test_a_listing_that_does_not_read_sends_nothing_again(self):
        self.add(("put", "e1", {}))
        self.losing("POST", r"/comments$", "answer")
        self.assertEqual(self.add(("start", "e1", self.RUNS)), 5)
        self.hub.fail.append(("GET", r"/comments$", 200, {}))   # an object where a list belongs
        self.assertEqual(self.run_pass(), 5)
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.job()["comments"]), 2)

    def test_a_hang_whose_answer_was_lost_reads_as_hung(self):
        self.losing("POST", r"/sub_issues$", "answer")
        self.lost(("put", "e1", self.ON3))
        self.assertEqual(self.step(self.S3)["subs"], [self.job()["id"]])
        self.assertEqual(len(self.job()["comments"]), 1)

    def test_a_doc_close_says_so_once(self):
        for how in ("answer", "kill"):
            with self.subTest(how=how):
                self.setUp()
                self.add(("put", "e1", self.ON3))
                self.words["S3"] = "done"
                self.losing("POST", r"/comments$", how)
                self.clock[0] += w.DOC_EVERY
                try:
                    self.assertEqual(self.run_pass(), 5)
                except Dies:
                    pass
                self.assertEqual(self.sweep(), 0)
                self.assertEqual((self.step(self.S3)["state"], len(self.step(self.S3)["comments"])), ("closed", 1))

    def test_an_at_in_a_branch_or_a_host_never_stalls_or_doubles(self):
        self.losing("POST", r"/issues$", "answer")
        self.lost(("put", "e1", dict(branch="claude/x/@ci-fix", host="x/@lead")))
        self.assertEqual(sorted(it["labels"][0] for it in self.hub.issues.values()), ["job", "jobs-day"])
        self.assertEqual([t for t in self.hub.texts() if MENTION.search(t)], [])


def dict_(line, **kw):
    """LINE, as add() takes one, with KW among its fields."""
    return (*line[:2], dict(line[2], **kw))


class TestGone(StepBase):
    """S9: an issue deleted (410), out of sight (404) or transferred (301) leaves the map; no pass waits on it."""
    OTHER = "acme-app|claude/x/other|build"

    def gone(self, it, st=410):
        self.hub.gone[it["number"]] = st
        it["body"] = ""   # what GitHub no longer lists

    def kept(self):
        """The jobs whose row holds an issue."""
        return [k for k, j in self.state()["jobs"].items() if j["n"]]

    def test_a_gone_job_issue_stops_no_other_and_its_next_put_opens_it_anew(self):
        for st in (404, 410, 301):
            with self.subTest(st=st):
                self.setUp()
                self.add(("put", "e1", self.ON3))
                self.gone(self.job(), st)
                self.assertEqual(self.add(("start", "e1", self.RUNS), ("put", "x1", dict(branch="claude/x/other"))), 0)
                self.assertIsNotNone(self.job(self.OTHER))
                self.assertIn("1 refused", self.out[-1])
                self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])   # the last word it owed
                self.assertEqual((self.state()["cursor"][DAY + "/mac-b"], self.kept()), (3, [self.OTHER]))
                self.assertEqual(self.add(("put", "e2", {})), 0)
                self.reads(self.JOB, "open", None, ["job", "queued"])
                self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])

    def test_a_put_among_the_lines_opens_a_gone_job_anew_at_once(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS))
        self.gone(self.job())
        self.assertEqual(self.add(self.ENDS, ("put", "e2", {})), 0)
        self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "queued"])["comments"]), 1)
        self.assertEqual(self.day()["state"], "open")
        self.add(("start", "e2", self.RUNS))
        self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "running"])["comments"]), 2)

    def test_a_new_issue_that_answers_gone_is_made_once(self):
        real = self.hub.request
        with patch.object(issues, "request", lambda m, url, h, body=None: (404, None, {}) if url.endswith("/comments") else real(m, url, h, body)):
            self.assertEqual(self.add(("put", "e1", {})), 0)
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len([it for it in self.hub.issues.values() if "job" in it["labels"]]), 2)

    def test_a_job_issue_gone_at_its_state_is_let_go(self):
        for method in ("GET", "PATCH"):
            with self.subTest(method=method):
                self.setUp()
                self.add(("put", "e1", {}))
                n = self.job()["number"]
                self.hub.fail.append((method, r"/issues/%d$" % n, 502, {}))
                self.assertEqual(self.add(("start", "e1", self.RUNS)), 5)
                self.hub.fail.append((method, r"/issues/%d$" % n, 410, {}))
                self.assertEqual(self.add(("put", "x1", dict(branch="claude/x/other"))), 0)
                self.assertEqual(self.kept(), [self.OTHER])

    def test_a_gone_last_job_closes_its_day_and_a_refused_close_is_owed(self):
        self.add(("put", "e1", {}))
        self.gone(self.job())
        self.hub.fail.append(("PATCH", r"/issues/%d$" % self.day()["number"], 502, {}))
        self.assertEqual(self.add(self.ENDS), 5)
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.day()["state"], "closed")

    def test_a_gone_day_issue_is_made_anew(self):
        for ends in (True, False):   # met at its reopen, and at the hang of the next job
            for st in (410, 301):
                with self.subTest(ends=ends, st=st):
                    self.setUp()
                    self.add(("put", "e1", {}), *([self.ENDS] if ends else []))
                    old = self.day()
                    self.gone(old, st)
                    self.assertEqual(self.add(("put", "x1", dict(branch="claude/x/other"))), 0)
                    if not ends:
                        self.assertEqual(self.add(("put", "y1", dict(branch="claude/y/third"))), 0)
                    self.assertEqual(self.run_pass(), 0)
                    new, other = self.day(), self.job(self.OTHER)
                    self.assertNotEqual(new["number"], old["number"])
                    self.assertEqual(len([it for it in self.hub.issues.values() if "jobs-day" in it["labels"]]), 2)
                    self.assertEqual(self.state()["days"][DAY]["n"], new["number"])
                    self.assertIn("listed in #%d" % new["number"], other["body"])
                    # its open jobs hang from it; one closed before stays as it was
                    self.assertEqual((other["id"] in new["subs"], self.job()["id"] in new["subs"]), (True, not ends))

    def test_a_gone_days_open_jobs_hang_from_the_new_one_with_no_third_put(self):
        self.add(("put", "e1", {}))
        old = self.day()
        self.gone(old)
        self.assertEqual(self.add(("put", "x1", dict(branch="claude/x/other"))), 0)
        self.assertEqual(self.run_pass(), 0)
        new = self.day()
        self.assertNotEqual(new["number"], old["number"])
        self.assertEqual(sorted(new["subs"]), sorted([self.job()["id"], self.job(self.OTHER)["id"]]))
        for job in self.job(), self.job(self.OTHER):
            self.assertIn("listed in #%d" % new["number"], job["body"])
        self.hub.calls.clear()
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.calls, [])

    def test_a_job_put_again_hangs_from_the_issue_made_anew_meanwhile(self):
        for steps in ({}, self.ON3):
            with self.subTest(steps=steps):
                self.setUp()
                self.add(("put", "e1", steps), self.ENDS)
                old = self.step(self.S3) if steps else self.day()
                self.gone(old)
                self.add(("put", "x1", dict(steps, branch="claude/x/other")))
                self.add(("start", "x1", self.RUNS))
                self.assertEqual(self.add(("put", "e2", steps)), 0)
                self.assertEqual(self.run_pass(), 0)
                new, job = self.step(self.S3) if steps else self.day(), self.job()
                self.assertNotEqual(new["number"], old["number"])
                self.assertIn(job["id"], new["subs"])
                self.assertIn("#%d" % new["number"], job["body"])
                if steps:
                    self.assertEqual(new["labels"], ["step", "queued"])

    def test_a_parent_github_will_not_make_anew_is_asked_for_once_a_job(self):
        self.add(("put", "e1", {}))
        self.gone(self.day())
        real, asked = self.hub.request, []

        def request(method, url, headers, body=None):
            if method == "POST" and (body or {}).get("labels") == ["jobs-day"]:
                asked.append(url)
                return 422, {"message": "Validation Failed"}, {}
            return real(method, url, headers, body)
        with patch.object(issues, "request", request):
            self.assertEqual(self.add(("put", "x1", dict(branch="claude/x/other"))), 0)
            self.assertIn("1 refused", self.out[-1])
            self.hub.calls.clear()
            self.assertEqual(self.run_pass(), 0)
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual((len(asked), self.hub.writes()), (2, []))   # each of the day's two open jobs, once
        self.reads(self.OTHER, "open", None, ["job", "queued"])

    def test_a_step_a_gone_job_moved_off_takes_its_label(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.gone(self.job())
        self.assertEqual(self.add(("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("put", "e2", self.ON4)), 0)
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "queued"]))

    MOVES = (("depart", "e1", dict(action="replaced", state="running", next_id="e2")), ("put", "e2", dict(steps=["docs/harbour-2026-11-10.md S4"])))

    def test_a_step_a_gone_job_moved_off_takes_its_label_after_a_failed_create(self):
        for st, code in ((502, 5), (422, 0)):   # no answer: the next pass opens it; a no: the job goes without an issue
            with self.subTest(st=st):
                self.setUp()
                self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
                self.step_4()
                self.gone(self.job())
                self.hub.fail.append(("POST", r"/issues$", st, {}))
                self.assertEqual(self.add(*self.MOVES), code)
                self.assertEqual(self.run_pass(), 0)
                self.assertEqual(self.step(self.S3)["labels"], ["step", "planned"])
                self.assertEqual((self.step(self.S4)["labels"], self.JOB in self.kept()), (["step", "queued"], st == 502))

    def step_4(self):
        """Another job's put, so S4's issue stands already and the next create is the job's."""
        self.add(("put", "z1", dict(self.ON4, branch="claude/z/fourth")))

    def test_a_gone_jobs_steps_read_as_if_its_issue_were_there(self):
        runs, fails = ("start", "e1", self.RUNS), ("word", "e1", dict(state="parked", was="running", why="FAILED: x"))
        moved = ("depart", "e1", dict(action="replaced", state="running", next_id="e2"))
        held = ("held", "e2", dict(self.ON4, live_id="e1", held="next", kind="build", state="held"))
        takes = (moved, ("word", "e2", dict(state="queued")), ("start", "e2", self.RUNS))
        gone_at = (("claim", "e1", dict(state="claimed", claimed_by="node-a")),)
        scripts = {
            "later words, one a pass": ((runs,), [gone_at, (runs,), (fails,)]),
            "its end, then a put of another step": ((runs,), [(self.ENDS,), (("put", "e2", self.ON4),)]),
            "a failure and a put of another step in one pass": ((runs,), [(fails, dict_(moved, state="parked"), ("put", "e2", self.ON4))]),
            "a held next of another step": ((runs, held), [takes]),
            "a held next of another step, passes later": ((runs, held), [(("set", "e1", dict(fields=["priority"], state="running")),), *[(x,) for x in takes]]),
            "put again on its step": ((runs,), [(self.ENDS,), (("put", "e2", self.ON3),), (("start", "e2", self.RUNS),)])}
        for name, (first, passes) in scripts.items():
            got = []
            for gone in (False, True):
                self.setUp()
                self.add(("put", "e1", self.ON3), *first)
                if gone:
                    self.gone(self.job())
                codes = [self.add(*lines) for lines in passes] + [self.run_pass()]
                got.append((codes, *[(self.step(k) or {}).get("labels") for k in (self.S3, self.S4)]))
                self.hub.calls.clear()
                self.assertEqual((self.run_pass(), self.hub.calls), (0, []))
            with self.subTest(name):
                self.assertEqual(got[1], got[0])

    def test_an_issue_hid_by_one_passing_404_is_the_same_issue(self):
        self.add(("put", "e1", self.ON3))
        n, s = self.job()["number"], self.step(self.S3)["number"]
        for method, path in ("POST", r"/issues/%d/comments$" % n), ("GET", r"/issues/%d$" % n), ("PATCH", r"/issues/%d$" % n), ("GET", r"/issues/%d$" % s):
            self.hub.fail.append((method, path, 404, {}))
            state = dict(state="parked", was="running", why="FAILED: x") if len(self.rows) % 2 else self.RUNS
            self.assertEqual(self.add(("word", "e1", state)), 0)
            self.assertEqual(self.hub.fail, [])
        self.assertEqual(len(self.hub.issues), 2)
        self.assertEqual((len(self.job()["comments"]), self.state()["lost"]), (5, {}))

    def test_a_lost_answers_comment_is_found_past_a_passing_404(self):
        self.add(("put", "e1", {}))
        real = self.hub.request

        def request(method, url, headers, body=None):
            got = real(method, url, headers, body)
            return (0, None, {}) if method == "POST" and url.endswith("/comments") else got
        with patch.object(issues, "request", request):
            self.assertEqual(self.add(("start", "e1", self.RUNS)), 5)
        self.hub.fail.append(("GET", r"/comments$", 404, {}))
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.job()["comments"]), 2)

    def test_a_day_made_for_a_job_github_refuses_closes(self):
        real = self.hub.request

        def request(method, url, headers, body=None):
            if "job" in ((body or {}).get("labels") or []) and method == "POST":
                return 422, {"message": "Validation Failed"}, {}
            return real(method, url, headers, body)
        with patch.object(issues, "request", request):
            self.assertEqual(self.add(("put", "e1", {})), 0)
        self.assertEqual((self.day()["state"], self.state()["jobs"]), ("closed", {}))
        self.assertEqual(self.add(("put", "e2", {})), 0)
        self.assertEqual((self.day()["state"], self.day()["subs"]), ("open", [self.job()["id"]]))

    def test_a_body_names_the_new_number_of_any_step_made_anew(self):
        both = dict(steps=[self.DOC + " S3", self.DOC + " S4"])
        self.add(("put", "e1", both))
        self.gone(self.step(self.S4))
        self.assertEqual(self.add(("start", "e1", self.RUNS)), 0)
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(re.findall(r"\(#(\d+)\)", self.job()["body"]), [str(self.step(k)["number"]) for k in (self.S3, self.S4)])
        self.hub.calls.clear()
        self.assertEqual((self.run_pass(), self.hub.calls), (0, []))

    def test_a_job_left_alone_hangs_from_the_issue_another_job_made(self):
        for steps, label in ({}, "jobs-day"), (self.ON3, "step"):
            with self.subTest(label=label):
                self.setUp()
                self.add(("put", "e1", steps))
                self.gone(self.step(self.S3) if steps else self.day())
                real, no = self.hub.request, [422]

                def request(method, url, headers, body=None):
                    if no and method == "POST" and label in ((body or {}).get("labels") or []):
                        return no.pop(), {"message": "Validation Failed"}, {}
                    return real(method, url, headers, body)
                with patch.object(issues, "request", request):
                    self.assertEqual(self.add(("put", "x1", dict(steps, branch="claude/x/other"))), 0)
                    self.assertTrue(self.state()["jobs"][self.OTHER]["alone"])
                    for _ in range(2):   # the first job makes the issue, then the one left alone hangs from it
                        self.assertEqual(self.run_pass(), 0)
                new = self.step(self.S3) if steps else self.day()
                self.assertEqual(sorted(new["subs"]), sorted([self.job()["id"], self.job(self.OTHER)["id"]]))
                for job in self.job(), self.job(self.OTHER):
                    self.assertIn("#%d" % new["number"], job["body"])
                self.assertFalse([k for k, x in self.state()["jobs"].items() if "alone" in x])

    def test_a_job_left_alone_asks_for_its_parent_again_at_its_next_put(self):
        self.add(("put", "e1", {}))
        self.gone(self.day())
        self.add(("put", "x1", dict(branch="claude/x/other")), ("depart", "x1", dict(action="removed", state="running", why="its run ended")))
        self.hub.fail.append(("POST", r"/issues$", 422, {}))
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual((self.day(), self.state()["jobs"][self.JOB]["alone"]), (None, True))
        self.assertEqual(self.add(("put", "e2", {})), 0)
        self.assertEqual(self.day()["subs"], [self.job()["id"]])

    def test_a_parent_whose_every_new_issue_goes_is_made_anew_twice_at_most(self):
        for steps, label in ({}, "jobs-day"), (self.ON3, "step"):
            with self.subTest(label=label):
                self.setUp()
                others = [("put", "x%d" % i, dict(steps, branch="claude/x/n%d" % i)) for i in range(4)]
                self.add(("put", "e1", steps), *others)
                real = self.hub.request

                def request(method, url, headers, body=None):
                    self.hub.gone.update({n: 404 for n, it in self.hub.issues.items() if label in it["labels"]})
                    return real(method, url, headers, body)
                with patch.object(issues, "request", request):
                    self.assertEqual(self.add(("start", "e1", self.RUNS), ("put", "y1", dict(steps, branch="claude/y/new"))), 0)
                    for _ in range(6):
                        self.assertEqual(self.sweep(), 0)
                    made = [it for it in self.hub.issues.values() if label in it["labels"]]
                    self.assertEqual(len(made), 1 + w.REMAKE_MAX)
                    self.assertIsNotNone(self.job("acme-app|claude/y/new|build"))   # a new put still gets its issue
                    self.assertEqual(self.add(("put", "y2", dict(steps, branch="claude/y/later"))), 0)
                    self.assertIsNotNone(self.job("acme-app|claude/y/later|build"))
                    self.words.update(S3="done")
                    self.assertEqual(self.sweep(), 0)
                    self.assertEqual(self.add(self.ENDS, *[("depart", m[1], self.ENDS[2]) for m in others],
                                              *[("depart", e, self.ENDS[2]) for e in ("y1", "y2")]), 0)
                    self.hub.calls.clear()
                    self.assertEqual(self.sweep(), 0)
                    self.assertEqual(self.hub.calls, [])   # settled: nothing is asked again
                self.assertEqual(len([it for it in self.hub.issues.values() if label in it["labels"]]), 1 + w.REMAKE_MAX)

    def test_a_gone_day_issue_ends_no_pass_at_its_close(self):
        self.add(("put", "e1", {}))
        self.gone(self.day())
        self.assertEqual(self.add(self.ENDS), 0)
        self.assertEqual(self.state()["days"], {})
        self.reads(self.JOB, "closed", "completed", ["job"])

    def test_a_gone_step_issue_is_made_anew_and_its_open_job_hangs_from_it(self):
        self.add(("put", "e1", self.ON3))
        old = self.step(self.S3)
        self.gone(old)
        self.assertEqual(self.add(("start", "e1", self.RUNS), ("put", "x1", dict(branch="claude/x/other"))), 0)
        self.assertEqual(self.run_pass(), 0)
        new, job = self.step(self.S3), self.job()
        self.assertEqual((new["labels"], new["subs"]), (["step", "running"], [job["id"]]))
        self.assertIn("(#%d)" % new["number"], job["body"])
        self.assertIsNotNone(self.job(self.OTHER))
        self.hub.calls.clear()
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.calls, [])

    def test_a_step_issue_gone_at_the_sweep_leaves_the_map(self):
        self.add(("put", "e1", dict(steps=[self.DOC + " S3", self.DOC + " S4"])))
        self.gone(self.step(self.S3))
        self.words.update(S3="done", S4="done")
        self.assertEqual(self.sweep(), 0)
        self.assertEqual(list(self.state()["steps"]), [self.S4])
        self.assertEqual(self.step(self.S4)["state"], "closed")

    def test_a_step_gone_at_the_sweep_under_a_running_job_is_made_anew_with_its_label(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.gone(self.step(self.S3))
        self.words["S3"] = "done"
        self.assertEqual(self.sweep(), 0)
        self.words["S3"] = "wip"
        self.assertEqual((self.run_pass(), self.run_pass()), (0, 0))
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S3)["subs"]), (["step", "running"], [self.job()["id"]]))

    def test_a_job_moved_off_a_gone_step_ends_no_pass(self):
        self.add(("put", "e1", self.ON3))
        self.gone(self.step(self.S3))
        self.assertEqual(self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", self.ON4)), 0)
        self.assertEqual(self.step(self.S4)["subs"], [self.job()["id"]])
        self.assertEqual(list(self.state()["steps"]), [self.S4])

    def test_a_repo_that_does_not_answer_by_its_name_loses_nothing(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        here = {"full_name": REPO, "has_issues": True}
        for st, repo in ((404, (404, None)), (301, (200, dict(here, full_name="acme/renamed"))), (410, (200, dict(here, has_issues=False))),
                         (404, (200, dict(here, permissions={"pull": True, "push": False, "triage": False}))), (404, (502, None))):
            with self.subTest(repo=repo), patch.object(issues, "request", lambda m, url, h, body=None: (*repo, {}) if url.endswith("/repos/" + REPO) else (st, None, {})):
                self.assertEqual(self.add(*([] if len(self.rows) > 2 else [self.ENDS])), 5)
                self.assertEqual((list(self.state()["jobs"]), list(self.state()["steps"])), ([self.JOB], [self.S3]))
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.reads(self.JOB, "closed", "completed", ["job"])["comments"]), 2)

    def test_a_late_put_of_a_replaced_entry_opens_a_gone_job_as_it_stands(self):
        self.add(("put", "e1", {}))
        self.gone(self.job())
        for old, new in ("e1", "e2"), ("e2", "e3"):
            self.add(("depart", old, dict(action="replaced", state="running", next_id=new)))
        self.add(("depart", "e3", dict(action="removed", state="running", why="its run ended")))
        self.assertEqual(self.add(("put", "e2", {})), 0)   # lost from the log, and back passes later
        self.reads(self.JOB, "closed", "completed", ["job"])
        self.assertEqual(self.day()["state"], "closed")
        self.assertEqual(self.add(("put", "e4", {})), 0)
        self.reads(self.JOB, "open", None, ["job", "queued"])

    def test_a_gone_jobs_new_issue_stays_open_until_its_lines_fold(self):
        self.add(("put", "e1", {}))
        self.gone(self.job())
        self.add(self.ENDS)
        self.hub.fail.append(("POST", r"/comments$", 502, {}))
        with patch.object(w.Writer, "write_part", lambda *a: (_ for _ in ()).throw(w.Stop("the hour is full"))):
            self.assertEqual(self.add(("put", "e2", {})), 5)   # the issue is made, and no line of it is written yet
            self.assertEqual(self.run_pass(), 5)
        self.reads(self.JOB, "open", None, ["job", "queued"])
        self.assertEqual(self.day()["state"], "open")
        self.assertEqual((self.run_pass(), self.run_pass()), (5, 0))
        self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "queued"])["comments"]), 1)
        self.assertNotIn("was", self.state()["jobs"][self.JOB])

    def test_a_put_and_the_hand_over_after_it_open_a_gone_job_that_runs(self):
        held = ("held", "e3", dict(live_id="e2", held="next", kind="build", state="held"))
        takes = (held, ("depart", "e2", dict(action="replaced", state="running", next_id="e3")), ("start", "e3", self.RUNS))
        for name, passes in {"one pass": [(("put", "e2", {}), *takes)],
                             "after its end": [(("put", "e2", {}), ("start", "e2", self.RUNS), takes[1])],
                             "the put a pass late": [(("depart", "e1", dict(action="replaced", state="running", next_id="e2")), *takes), (("put", "e2", {}),)]}.items():
            with self.subTest(name):
                self.setUp()
                self.add(("put", "e1", {}), ("start", "e1", self.RUNS), *([self.ENDS] if name == "after its end" else []))
                self.gone(self.job())
                for lines in passes:
                    self.assertEqual(self.add(*lines), 0)
                self.reads(self.JOB, "open", None, ["job", "running"])
                self.assertEqual(self.day()["state"], "open")


class TestRefusedWrites(StepBase):
    """S9: a 422 is one write's alone."""

    def refuse(self, it, times):
        self.hub.fail = [("PATCH", r"/issues/%d$" % it["number"], 422, {})] * times

    def test_a_job_github_will_not_open_stops_no_other(self):
        self.hub.fail = [("POST", r"/issues$", 422, {})]
        self.assertEqual(self.add(("put", "b1", dict(self.ON3, branch="claude/bad")), ("put", "g1", dict(branch="claude/good"))), 0)
        self.assertIsNone(self.job("acme-app|claude/bad|build"))
        self.reads("acme-app|claude/good|build", "open", None, ["job", "queued"])
        self.assertIn("1 refused", self.out[-1])
        self.assertEqual(self.state()["creating"], {})
        self.hub.calls.clear()
        self.run_pass()
        self.assertEqual(self.hub.calls, [])   # its lines are counted, never tried again

    def test_a_step_github_will_not_open_leaves_the_job_on_the_steps_it_has(self):
        self.add(("put", "e1", self.ON3))
        self.hub.fail = [("POST", r"/issues$", 422, {})]
        self.assertEqual(self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", self.ON4), ("start", "e2", self.RUNS)), 0)
        self.reads(self.JOB, "open", None, ["job", "running"])
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])
        self.assertEqual(self.state()["jobs"][self.JOB]["steps"], [self.S3])
        self.hub.calls.clear()
        self.run_pass()
        self.assertEqual(self.hub.calls, [])   # judged once
        self.assertIsNone(self.step(self.S4))

    def test_a_refused_comment_is_counted_and_its_state_written(self):
        self.add(("put", "e1", self.ON3))
        self.hub.fail = [("POST", r"/comments$", 422, {})]
        self.assertEqual(self.add(("start", "e1", self.RUNS)), 0)
        self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "running"])["comments"]), 1)
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])
        self.assertIn("1 refused", self.out[-1])
        self.assertIsNone(self.state()["pending"])
        self.assertEqual(self.run_pass(), 0)
        self.assertNotIn("back", self.state()["jobs"][self.JOB])

    def test_a_refused_hang_reads_as_hung(self):
        for st in (404, 410, 422):
            with self.subTest(st=st):
                self.setUp()
                self.hub.fail = [("POST", r"/sub_issues$", st, {})] * 2   # a 404 is asked twice
                self.assertEqual(self.add(("put", "e1", {})), 0)
                self.assertEqual((self.state()["jobs"][self.JOB]["hung"], self.day()["subs"]), (True, []))
                self.assertEqual(len(self.job()["comments"]), 1)

    def test_a_refused_body_of_a_move_is_left(self):
        self.add(("put", "e1", self.ON3))
        self.refuse(self.job(), 1)
        self.assertEqual(self.add(("depart", "e1", dict(action="replaced", state="queued", next_id="e2")), ("put", "e2", self.ON4)), 0)
        self.assertEqual(self.step(self.S4)["subs"], [self.job()["id"]])
        self.assertNotIn("moved", self.state()["jobs"][self.JOB])

    def test_a_refused_state_stays_owed_for_ten_passes_then_is_left(self):
        self.add(("put", "e1", {}))
        self.refuse(self.job(), 1)
        self.assertEqual(self.add(self.ENDS), 0)
        self.assertEqual((self.job()["state"], self.day()["state"]), ("open", "open"))
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual((self.job()["state"], self.day()["state"]), ("closed", "closed"))
        self.assertNotIn("tries", self.state()["jobs"][self.JOB])
        self.refuse(self.job(), w.SETTLE_TRIES + 5)
        self.add(("put", "e2", {}))
        for _ in range(w.SETTLE_TRIES + 3):
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.hub.fail), 5)
        self.assertFalse({"owed", "tries"} & set(self.state()["jobs"][self.JOB]))
        self.hub.fail = []
        self.add(("start", "e2", self.RUNS))   # the next word is tried as any
        self.reads(self.JOB, "open", None, ["job", "running"])

    def test_a_newer_word_takes_a_refused_states_place_and_its_count(self):
        self.add(("put", "e1", {}))
        self.refuse(self.job(), w.SETTLE_TRIES - 1)
        self.add(("start", "e1", self.RUNS))
        for _ in range(w.SETTLE_TRIES - 2):
            self.run_pass()
        self.refuse(self.job(), 2)   # one more of the old word would leave it; the new one starts its own count
        self.assertEqual(self.add(("word", "e1", dict(state="parked", was="running", why="FAILED: x"))), 0)
        self.assertEqual(self.state()["jobs"][self.JOB]["owed"], [True, "stopped", None])
        self.assertEqual(self.run_pass(), 0)
        self.reads(self.JOB, "open", None, ["job", "stopped"])

    def test_a_refused_day_state_stays_owed_for_ten_passes_then_is_left(self):
        self.add(("put", "e1", {}))
        self.refuse(self.day(), 1)
        self.add(self.ENDS)
        self.assertEqual(self.day()["state"], "open")
        self.run_pass()
        self.assertEqual(self.day()["state"], "closed")
        self.refuse(self.day(), 2)   # the reopen, at the new job and at its day's follow
        self.add(("put", "z1", dict(branch="claude/z")))
        self.assertIn(self.job("acme-app|claude/z|build")["id"], self.day()["subs"])
        self.run_pass()
        self.assertEqual(self.day()["state"], "open")
        self.refuse(self.day(), w.SETTLE_TRIES + 5)
        self.add(("depart", "z1", dict(action="removed", state="running", why="its run ended")))
        for _ in range(w.SETTLE_TRIES + 3):
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.hub.fail), 5)

    def test_a_refused_step_label_stays_owed_for_ten_passes_then_is_left(self):
        self.add(("put", "e1", self.ON3))
        self.refuse(self.step(self.S3), 1)
        self.assertEqual(self.add(("start", "e1", self.RUNS)), 0)
        self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])
        self.refuse(self.step(self.S3), w.SETTLE_TRIES + 5)
        self.add(("word", "e1", dict(state="parked", was="running", why="FAILED: x")))
        for _ in range(w.SETTLE_TRIES + 3):
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.hub.fail), 5)
        self.assertFalse(self.state()["jobs"][self.JOB]["follow"])

    def test_a_refused_doc_close_says_nothing_and_is_left_after_ten_sweeps(self):
        self.add(("put", "e1", self.ON3))
        self.words["S3"] = "done"
        self.refuse(self.step(self.S3), w.SETTLE_TRIES + 5)
        for _ in range(w.SETTLE_TRIES + 3):
            self.assertEqual(self.sweep(), 0)
        self.assertEqual((len(self.hub.fail), self.step(self.S3)["state"], self.step(self.S3)["comments"]), (5, "open", []))

    def test_a_refused_label_and_a_refused_close_of_one_step_are_each_left(self):
        self.add(("put", "e1", self.ON3))
        self.words["S3"] = "done"
        self.refuse(self.step(self.S3), 1000)
        self.add(("start", "e1", self.RUNS))
        for _ in range(4 * w.SETTLE_TRIES):   # three passes a sweep
            self.clock[0] += w.DOC_EVERY // 3 + 1
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(1000 - len(self.hub.fail), 2 * w.SETTLE_TRIES)
        self.assertFalse(self.state()["jobs"][self.JOB]["follow"])

    def test_a_state_owed_no_more_is_counted_afresh(self):
        out, back = ("depart", "x1", dict(action="removed", state="running", why="its run ended")), ("put", "x1", dict(branch="claude/x/other"))
        fails, runs = ("word", "e1", dict(state="parked", was="running", why="FAILED: x")), ("word", "e1", dict(state="running", was="parked"))
        for steps, owed, met, again in ({}, self.ENDS, back, out), (self.ON3, fails, runs, fails):
            with self.subTest(steps=steps):
                self.setUp()
                self.add(("put", "e1", steps), ("start", "e1", self.RUNS))
                row = lambda: self.state()["steps"][self.S3] if steps else self.state()["days"][DAY]
                self.refuse(self.step(self.S3) if steps else self.day(), 1000)
                self.add(owed)
                for _ in range(5):
                    self.run_pass()
                self.assertEqual(row()["tries"][1], 6)
                self.add(met)   # what stands is what is wanted: nothing is owed
                self.assertNotIn("tries", row())
                self.add(again)
                self.assertEqual(row()["tries"][1], 1)

    def test_a_refused_word_of_a_doc_close_is_left(self):
        self.add(("put", "e1", self.ON3))
        self.words["S3"] = "done"
        self.hub.fail = [("POST", r"/comments$", 422, {})]
        self.assertEqual(self.sweep(), 0)
        self.assertEqual(self.sweep(), 0)
        self.assertEqual((self.step(self.S3)["state"], self.step(self.S3)["comments"]), ("closed", []))


class TestQueueHome(StateBase):
    """S9: the queue's side, a home that does not answer and a line lost from the log."""

    def test_an_outage_longer_than_the_lookback_loses_no_line(self):
        def window(since):
            return [x for x in self.rows if x["at"] >= since and (self.fresh or x["at"] < T0 + 1000)], self.fresh
        with patch.object(w, "read_moves", window):
            self.arm()
            self.add(("put", "e1", {}))
            self.rows.append(L(1, T0 + 3600, "start", id="e1", state="running"))   # written elsewhere on the first day
            self.fresh = False
            for _ in range(5):   # the passes go on over the last fetch
                self.clock[0] += 86400
                self.assertEqual(self.run_pass(), 0)
            self.reads(self.JOB, "open", None, ["job", "queued"])
            self.fresh = True
            self.assertEqual(self.run_pass(), 0)
            self.reads(self.JOB, "open", None, ["job", "running"])

    def test_a_cached_pass_that_writes_keeps_what_the_outage_hid(self):
        def window(since):
            return [x for x in self.rows if x["at"] >= since and (self.fresh or x["at"] < T0 + 1000)], self.fresh
        with patch.object(w, "read_moves", window):
            self.arm()
            self.add(("put", "e1", {}))
            self.hub.fail.append(("POST", r"/comments$", 502, {}))
            self.assertEqual(self.add(("claim", "e1", dict(state="claimed", claimed_by="node-a"))), 5)
            self.rows.append(L(2, T0 + 3600, "start", id="e1", state="running"))
            self.fresh = False
            self.clock[0] = T0 + 5 * 86400
            self.assertEqual(self.run_pass(), 0)   # the claim, owed since before the outage
            self.reads(self.JOB, "open", None, ["job", "claimed"])
            self.fresh = True
            self.assertEqual(self.run_pass(), 0)
            self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "running"])["comments"]), 3)

    def test_the_arming_waits_for_the_queues_home(self):
        self.fresh = False
        self.rows = [put(0, T0, "e0")]
        self.assertEqual(self.run_pass(), 5)
        self.assertFalse(Path(self.tmp.name, "state", "state.json").exists())
        self.fresh = True
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.state()["cursor"], {DAY + "/mac-b": 1})

    def test_a_line_that_takes_a_lost_lines_index_is_written(self):
        # a line lost after its push and dropped by an older writer gives its index to the next line; only its uid
        # tells the two apart
        self.arm([put(0, T0 - 50, "e0")])
        self.rows.append(put(1, T0 + 50, "e1"))
        self.rows.append(L(2, T0 + 60, "claim", id="e1", state="claimed", claimed_by="node-a"))
        self.run_pass()
        self.rows[2] = L(2, T0 + 90, "start", id="e1", state="running", uid="u-next")
        self.run_pass()
        job = self.reads(self.JOB, "open", None, ["job", "running"])
        self.assertEqual((len(job["comments"]), self.state()["uids"][DAY + "/mac-b:2"]), (2, "u-next"))
        self.rows[0] = put(0, T0 + 95, "e2", branch="claude/x/other", uid="u-tip")   # one the arming passed by
        self.run_pass()
        self.assertIsNotNone(self.hub.find("job", "acme-app|claude/x/other|build"))
        self.hub.calls.clear()
        self.run_pass()
        self.assertEqual(self.hub.calls, [])   # each written once
        # a state from before the uids never writes a line below its cursor again
        st = self.state()
        for k in ("uids", "content", "creating", "pending", "not_before"):
            del st[k]
        Path(self.tmp.name, "state", "state.json").write_text(json.dumps(st))
        self.rows[2] = dict(self.rows[2], uid="u-third")
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.calls, [])

    def test_lines_that_move_to_other_places_of_their_file_are_not_written_again(self):
        self.arm()
        first, runs = put(0, T0 + 10, "e1"), L(1, T0 + 20, "start", id="e1", state="running")
        end = L(0, T0 + 30, "depart", host="node-a", id="e1", action="removed", state="running", why="its run ended")
        self.rows = [first, runs, end]
        self.run_pass()
        self.rows = [put(0, T0 + 90, "x1", branch="claude/x/other", uid="u-new"), dict(first, index=1), dict(runs, index=2), end]
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.reads(self.JOB, "closed", "completed", ["job"])["comments"]), 1)
        self.assertIsNotNone(self.hub.find("job", "acme-app|claude/x/other|build"))
        self.assertEqual(self.state()["cursor"], {DAY + "/mac-b": 3, DAY + "/node-a": 1})
        self.hub.calls.clear()
        self.assertEqual((self.run_pass(), self.hub.calls), (0, []))

    def test_lines_that_leave_their_file_and_come_back_passes_later_are_not_written_again(self):
        self.arm()
        first, runs = put(0, T0 + 10, "e1"), L(1, T0 + 20, "start", id="e1", state="running")
        end = L(0, T0 + 30, "depart", host="node-a", id="e1", action="removed", state="running", why="its run ended")
        new = put(0, T0 + 90, "x1", branch="claude/x/other", uid="u-new")
        for rows in [first, runs, end], [new, end], [new, end], [new, dict(first, index=1), dict(runs, index=2), end]:
            self.rows = rows
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.reads(self.JOB, "closed", "completed", ["job"])["comments"]), 1)
        self.assertEqual(self.state()["displaced"], {DAY + "/mac-b": ["u0mac-b", "u1mac-b"]})
        self.rows = [put(0, T0 + 86400, "z1", day="2026-11-15", branch="claude/z")]
        self.assertEqual(self.run_pass(), 0)   # its file missing for a pass: what is known of its lines stays
        self.rows, right = [], self.clock[0]
        self.clock[0] += 400 * 86400   # nor does a pass on a clock far ahead, which reads nothing, forget them
        self.assertEqual(self.run_pass(), 0)
        self.clock[0] = right
        self.rows = [new, put(1, T0 + 95, "y1", branch="claude/y", uid="u-more"), dict(runs, index=2), dict(first, index=3), end]
        self.assertEqual(self.run_pass(), 0)
        self.assertIsNotNone(self.hub.find("job", "acme-app|claude/y|build"))
        self.assertEqual(len(self.reads(self.JOB, "closed", "completed", ["job"])["comments"]), 1)
        self.rows = [put(0, T0 + 9 * 86400, "z2", day="2026-11-23", branch="claude/z")]
        self.clock[0] += 9 * 86400
        self.assertEqual((self.run_pass(), self.run_pass()), (0, 0))
        self.assertEqual((self.state()["displaced"], list(self.state()["uids"])), ({}, ["2026-11-23/mac-b:0"]))   # with their day

    def test_a_lost_lines_place_is_kept_while_it_stands_empty(self):
        self.arm()
        self.add(("put", "e1", {}), ("claim", "e1", dict(state="claimed", claimed_by="node-a")))
        lost = self.rows.pop()
        self.run_pass()   # a pass between the loss and the line that takes its place
        self.rows.append(L(1, lost["at"] + 30, "start", id="e1", state="running", uid="u-next"))
        self.run_pass()
        self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "running"])["comments"]), 2)

    def test_a_lost_comment_is_never_read_as_an_older_one_of_the_same_place(self):
        self.arm()
        self.add(("put", "e1", {}))
        self.add(("claim", "e1", dict(state="claimed", claimed_by="node-a")))
        self.rows[1] = L(1, T0 + 90, "start", id="e1", state="running", uid="u-next")
        self.hub.fail.append(("POST", r"/comments$", 502, {}))
        self.assertEqual(self.run_pass(), 5)
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.reads(self.JOB, "open", None, ["job", "running"])["comments"]), 3)

    def test_a_line_that_takes_the_index_of_one_sent_past_a_gap_is_written(self):
        self.arm()
        self.rows = [put(1, T0 + 50, "e1")]   # index 0 is not read yet
        self.run_pass()
        self.rows = [put(0, T0 + 40, "x1", branch="claude/x/other"), put(1, T0 + 60, "y1", branch="claude/y/third", uid="u-next")]
        self.run_pass()
        self.assertIsNotNone(self.hub.find("job", "acme-app|claude/y/third|build"))
        self.assertEqual(self.state()["cursor"], {DAY + "/mac-b": 2})


def tearDownModule():
    ENV.stop()
    SANDBOX.cleanup()


class TestRebuild(StepBase):
    """A host with no state: the map comes back from the issues' own markers and the log, and nothing is written."""

    LOST = ("newest_at", "seen", "said", "follow", "gone", "left", "blocked", "read_back", "ran")   # what no issue says, or says to the second; the last two a rebuilt step's alone

    def lose_state(self):
        (Path(self.tmp.name) / "state" / "state.json").unlink()

    def rearm(self, code_=0):
        """A new host's first pass; what it wrote to GitHub."""
        self.lose_state()
        self.hub.calls.clear()
        self.assertEqual(self.run_pass(), code_)
        return self.hub.writes()

    def rows_of(self, st):
        return {k: {key: {f: v for f, v in row.items() if f not in self.LOST} for key, row in st[k].items()} for k in ("jobs", "steps", "days")}

    def life(self):
        """A step's build ended and its landing running; a job of no step running, another ended."""
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), self.ENDS, ("put", "f1", dict(kind="finish")), ("start", "f1", self.RUNS),
                 ("put", "o1", dict(branch="claude/one")), ("start", "o1", self.RUNS),
                 ("put", "o2", dict(branch="claude/two")), ("depart", "o2", dict(action="removed", state="running", why="its run ended")))

    def test_the_map_comes_back_as_it_stood_and_nothing_is_written(self):
        self.life()
        before = self.state()
        self.assertEqual(self.rearm(), [])
        self.assertEqual(self.rows_of(self.state()), self.rows_of(before))
        self.assertEqual(self.state()["branch_steps"], before["branch_steps"])
        self.assertEqual(self.state()["ids"], before["ids"])
        self.assertIn("4 job(s), 1 step(s), 0 ship(s) and 1 day(s)", self.out[-1])
        for _ in range(2):   # nor does the pass after it: GitHub says what the map does
            self.clock[0] += 60
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.writes(), [])

    def test_the_log_forgotten_the_map_still_comes_back(self):
        self.life()
        before = self.rows_of(self.state())
        self.rows = []
        self.assertEqual(self.rearm(), [])
        got = self.rows_of(self.state())
        for j in list(before["jobs"].values()) + list(got["jobs"].values()):   # by the issue's birth, and no entry
            for k in "put", "entry", "host", "said_at":
                j.pop(k, None)
        self.assertEqual(got, before)
        self.assertEqual(self.state()["steps"][self.S3]["newest"], self.FIN)
        self.rows = [L(0, T0 + 5000, "put", id="e9", kind="build", repo="acme-app", branch=self.BR, state="queued")]
        self.clock[0] = T0 + 5100   # a fix round naming no step: the same issue, the same step
        self.run_pass()
        self.reads(self.JOB, "open", None, ["job", "queued"])
        self.assertEqual(self.step(self.S3)["subs"], [self.job()["id"], self.job(self.FIN)["id"]])

    def test_a_held_put_that_took_the_key_is_held_no_more(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS),
                 ("held", "e2", dict(live_id="e1", kind="build", steps=[self.DOC + " S4"])), self.ENDS, ("claim", "e2", dict(state="claimed")))
        before = self.state()
        self.assertNotIn("held", before["ids"]["e2"])
        self.assertEqual(self.rearm(), [])
        self.assertEqual(self.state()["ids"], before["ids"])

    def test_a_put_the_log_kept_alone_follows_the_steps_its_jobs_issue_names(self):
        self.add(("put", "e1", self.ON3), self.ENDS, ("put", "e2", {}))
        self.rows.append(L(3, T0 + 40, "start", id="e2", state="running"))
        self.rows = self.rows[2:]   # the put that named the step is forgotten
        self.assertEqual(self.rearm(), [])
        self.run_pass()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])

    def test_a_landing_put_after_the_log_forgot_its_build_hangs_from_its_step(self):
        self.add(("put", "e1", self.ON3), self.ENDS)
        self.rows = []
        self.rearm()
        self.rows = [put(0, T0 + 5000, "f1", kind="finish")]
        self.clock[0] = T0 + 5100
        self.run_pass()
        self.assertEqual(self.step(self.S3)["subs"], [self.job()["id"], self.job(self.FIN)["id"]])

    def test_a_step_a_job_moved_from_hears_nothing_again(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), ("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.assertEqual(self.rearm(), [])
        self.run_pass()
        self.assertEqual(self.hub.writes(), [])

    def test_a_step_its_newest_job_leaves_takes_the_word_of_one_the_log_forgot(self):
        self.add(("put", "o1", dict(branch="claude/one", **self.ON3)), ("start", "o1", self.RUNS), ("put", "e1", self.ON3))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "queued"])
        self.rows = []
        self.rearm()
        self.rows = [put(0, T0 + 5000, "e9", **self.ON4)]
        self.clock[0] = T0 + 5100
        self.run_pass()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])

    def test_a_day_no_job_hangs_from_closes(self):
        self.hub.request("POST", "http://h/repos/%s/issues" % REPO, {}, {   # the old host ended before its job's create
            "title": "Jobs", "labels": ["jobs-day"], "body": "Jobs\n\n" + w.key_line("jobs-day", DAY)})
        self.assertEqual(self.rearm(), [])
        self.run_pass()
        self.assertEqual(self.day()["state"], "closed")

    def test_an_end_no_writer_saw_is_owed_to_the_next_pass(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.rows.append(L(2, T0 + 30, "depart", id="e1", action="removed", state="running", why="its run ended"))
        self.assertEqual(self.rearm(), [])
        self.assertEqual(self.state()["jobs"][self.JOB]["owed"], [False, None, "completed"])
        said = len(self.job()["comments"])
        self.run_pass()
        self.reads(self.JOB, "closed", "completed", ["job"])
        self.assertEqual(len(self.job()["comments"]), said)   # its state alone: the line was the old host's to write

    def test_a_job_follows_its_newest_puts_steps(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.rows += [put(2, T0 + 30, "e2", **self.ON4), L(3, T0 + 40, "start", id="e2", state="running")]
        self.assertEqual(self.rearm(), [])
        self.assertIsNone(self.step(self.S4))   # its issue too is the next pass's
        self.run_pass()
        self.assertEqual((self.step(self.S3)["subs"], self.step(self.S4)["subs"]), ([], [self.job()["id"]]))
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "running"]))
        self.assertIn(self.S4, self.job()["body"])

    def test_a_job_on_two_steps_and_one_whose_line_a_person_took_out(self):
        both = [self.DOC + " S3", self.DOC + " S4"]
        self.add(("put", "e1", dict(steps=both)), ("put", "o1", dict(branch="claude/one")))
        one = "acme-app|claude/one|build"
        self.job(one)["body"] = "A person's words.\n\n<!-- helm-issues job %s -->" % one
        self.rows = []
        self.assertEqual(self.rearm(), [])
        jobs = self.state()["jobs"]
        self.assertEqual((jobs[self.JOB]["steps"], jobs[self.JOB]["parent"]), ([self.S3, self.S4], 1))
        self.assertEqual((jobs[one]["steps"], jobs[one]["day"], jobs[one]["open"]), ([], DAY, True))

    def test_a_person_words_with_another_mark_are_no_issue_of_the_map(self):
        body = "Job: like one\n\n<!-- helm-issues step acme-app:docs/x.md#S1 -->"
        self.hub.request("POST", "http://h/repos/%s/issues" % REPO, {}, {"title": "x", "labels": ["job", "bug"], "body": body})
        self.assertEqual(self.rearm(), [])
        self.assertEqual((self.state()["jobs"], self.state()["steps"]), ({}, {}))

    def test_keys_with_odd_characters_come_back_whole(self):
        br = "claude/50%-@x-->y"
        self.add(("put", "e1", dict(branch=br)))
        self.assertEqual(self.rearm(), [])
        self.assertEqual(list(self.state()["jobs"]), ["acme-app|%s|build" % br])
        for key in "a%b", "@x>%40", "%253E":
            self.assertEqual(w.key_of(w.mark_key(key)), key)

    def test_of_two_issues_with_one_key_the_newest_is_it(self):
        for _ in range(2):
            self.hub.request("POST", "http://h/repos/%s/issues" % REPO, {}, {
                "title": "Job", "labels": ["job", "running"], "body": "Job\n\n" + w.key_line("job", self.JOB)})
        self.hub.issues[1]["updated_at"] = "2026-11-20T00:00:00Z"
        self.rearm()
        self.assertEqual(self.state()["jobs"][self.JOB]["n"], 2)

    def test_a_listing_is_read_to_its_end_by_githubs_cursor(self):
        for i in range(250):
            self.hub.request("POST", "http://h/repos/%s/issues" % REPO, {}, {
                "title": "Job", "labels": ["job", "running"], "body": "Job\n\n" + w.key_line("job", "acme-app|b%d|build" % i)})
        self.hub.queries.clear()
        self.rearm()
        self.assertEqual(len(self.state()["jobs"]), 250)
        self.assertEqual(sum("after" in q for q in self.hub.queries), 4)   # two listings of jobs, two pages past the first
        real = self.hub.request

        def bare(*a, **kw):
            st, data, hdrs = real(*a, **kw)
            return st, data, {"link": '<https://h/x?page=2>; rel="next"'} if hdrs else hdrs
        with patch.object(issues, "request", bare):   # more to come and no cursor: never read as the end
            self.rearm(5)
        self.assertFalse(Path(self.tmp.name, "state", "state.json").exists())

    def test_a_closed_job_untouched_for_sixty_days_stays_out(self):
        self.life()
        self.hub.find("job", "acme-app|claude/two|build")["updated_at"] = "2026-09-01T00:00:00Z"
        self.hub.find("job", "acme-app|claude/one|build")["updated_at"] = "2026-09-01T00:00:00Z"   # open: in, however old
        self.rearm()
        self.assertEqual({k.split("|")[1] for k in self.state()["jobs"]}, {self.BR, "claude/one"})

    def test_a_cut_rebuild_keeps_no_state_and_the_next_pass_arms_again(self):
        self.life()
        self.assertEqual(self.rearm(), [])
        asked = len(self.hub.calls)
        self.lose_state()
        self.assertGreater(asked, 4)
        for n in range(asked):   # whichever read it is cut in
            real, seen = self.hub.request, []

            def cut(method, url, *a):
                seen.append(url)
                return (502, None, {}) if len(seen) == n + 1 else real(method, url, *a)
            with patch.object(issues, "request", cut):
                self.assertEqual(self.run_pass(), 5)
            self.assertFalse(Path(self.tmp.name, "state", "state.json").exists())
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(len(self.state()["jobs"]), 4)

    def test_a_cut_arming_keeps_githubs_not_before(self):
        self.lose_state()
        self.hub.fail.append(("GET", r"/issues$", 429, {"retry-after": "600"}))
        self.assertEqual(self.run_pass(), 5)
        self.hub.calls.clear()
        self.clock[0] += 60
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.calls, [])   # none inside retry-after, though nothing was armed
        self.assertIn("waiting: GitHub asked", self.out[-1])
        self.clock[0] += 541
        self.assertEqual(self.run_pass(), 0)
        self.assertTrue(Path(self.tmp.name, "state", "state.json").exists())

    def test_githubs_limits_outlive_the_map(self):
        path = Path(self.tmp.name, "state", "state.json")
        st = dict(self.state(), repo="acme/other", not_before=int(self.clock[0]) + 600, asked=int(self.clock[0]), content=[int(self.clock[0])] * 7)
        path.write_text(json.dumps(st))
        self.hub.calls.clear()
        self.assertEqual((self.run_pass(), self.hub.calls), (0, []))
        self.assertIn("waiting: GitHub asked", self.out[-1])
        self.clock[0] += 601
        self.run_pass()
        self.assertEqual((self.state()["repo"], len(self.state()["content"])), (REPO, 7))

    def test_a_job_a_person_closed_stays_closed(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.job()["number"]), {}, {"state": "closed", "state_reason": "not_planned"})
        self.assertEqual(self.rearm(), [])
        self.run_pass()
        self.assertEqual(self.job()["state"], "closed")
        self.add(("put", "e2", self.ON3))
        self.assertEqual(self.job()["state"], "open")

    def test_a_step_a_person_opened_again_stays_open(self):
        self.add(("put", "e1", self.ON3), ("put", "o1", dict(branch="claude/one", **self.ON4)))
        self.words["S3"] = "done"
        self.sweep()
        number = self.step(self.S4)["number"]
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, number), {}, {"state": "closed"})   # too early, by hand
        for n in number, self.step(self.S3)["number"]:
            self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, n), {}, {"state": "open"})
        self.words["S4"] = "done"
        self.assertEqual(self.rearm(), [])
        self.sweep()
        self.assertEqual((self.step(self.S3)["state"], len(self.step(self.S3)["comments"])), ("open", 1))
        self.assertEqual(self.step(self.S4)["state"], "closed")

    def test_a_job_touched_long_after_its_day_closed_keeps_its_day(self):
        self.add(("put", "o1", dict(branch="claude/one")), ("depart", "o1", dict(action="removed", state="running", why="its run ended")))
        self.clock[0] += 70 * 86400
        self.hub.find("job", "acme-app|claude/one|build")["updated_at"] = self.hub.stamp()
        self.rows = []
        self.rearm()
        self.rows = [put(0, self.clock[0], "o2", branch="claude/one", day="2027-01-24")]
        self.run_pass()
        self.assertEqual(len([i for i in self.hub.issues.values() if "jobs-day" in i["labels"]]), 1)

    def test_a_job_with_no_parent_to_be_found_ends_no_pass(self):
        self.add(("put", "e1", self.ON3))
        self.job().update(body="A person's words.\n\n" + w.key_line("job", self.JOB), comments=[])
        self.rows = []
        self.rearm()
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual([c for c in self.hub.writes() if c[1].endswith("/issues/%d" % self.job()["number"]) or "/sub_issues" in c[1]], [])

    def test_a_job_with_no_comment_yet_is_hung_again(self):
        self.add(("put", "e1", self.ON3))
        self.job()["comments"].clear()   # the old host ended between its create and its hang
        self.step(self.S3)["subs"].clear()
        self.assertEqual(self.rearm(), [])
        self.run_pass()
        self.assertEqual(self.step(self.S3)["subs"], [self.job()["id"]])

    def test_a_step_closed_with_its_doc_done_is_left_alone(self):
        self.add(("put", "e1", self.ON3), self.ENDS)
        self.words["S3"] = "done"
        self.sweep()
        self.assertEqual(self.step(self.S3)["state"], "closed")
        self.assertEqual(self.rearm(), [])
        self.sweep()
        self.assertEqual(self.hub.writes(), [])
        self.assertTrue(self.state()["steps"][self.S3]["settled"])

    def test_a_closed_step_whose_doc_reads_undone_costs_no_read(self):
        self.add(("put", "e1", self.ON3), self.ENDS)
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.step(self.S3)["number"]), {}, {"state": "closed"})
        self.words["S3"] = "wip"
        self.rows = []
        self.rearm()
        self.hub.calls.clear()
        for _ in range(3):
            self.sweep()
        self.assertEqual(self.hub.calls, [])

    def test_a_step_the_sweep_closed_costs_no_read_where_its_doc_is_not_read(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.words["S3"] = "done"
        self.sweep()
        self.words.clear()   # the new host has no clone of it
        self.rearm()
        self.run_pass()
        self.hub.calls.clear()
        for _ in range(3):
            self.sweep()
        self.assertEqual(self.hub.calls, [])

    def test_a_step_the_old_host_still_owed_its_label_reads_planned(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.hub.fail.append(("PATCH", r"/issues/%d$" % self.step(self.S3)["number"], 502, {}))
        self.add(("put", "e2", self.ON4))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])
        self.rearm()
        self.sweep()
        self.assertEqual(self.step(self.S3)["labels"], ["step", "planned"])

    def test_a_job_put_again_before_the_old_hosts_late_close_opens(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS), self.ENDS)
        i = len(self.rows)   # stamped before the close, read by no pass of the old host's
        self.rows += [put(i, self.clock[0] - 20, "e2"), L(i + 1, self.clock[0] - 10, "start", id="e2", state="running")]
        self.assertEqual(self.rearm(), [])
        self.run_pass()
        self.assertEqual((self.job()["state"], self.job()["labels"]), ("open", ["job", "running"]))

    def test_a_finished_job_a_person_opened_again_stays_open(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), self.ENDS)
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.job()["number"]), {}, {"state": "open"})
        self.assertEqual(self.rearm(), [])
        for _ in range(2):
            self.run_pass()
        self.assertEqual((self.job()["state"], self.hub.writes()), ("open", []))
        self.add(("put", "e2", self.ON3), ("start", "e2", self.RUNS), ("depart", "e2", dict(action="removed", state="running", why="its run ended")))
        self.assertEqual(self.job()["state"], "closed")

    def test_an_end_no_writer_saw_closes_a_job_put_again(self):
        """Its issue reads reopened too, by the writer's own hand: its live label tells it from a person's."""
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS), self.ENDS)
        self.add(("put", "e2", {}), ("start", "e2", self.RUNS))
        self.assertEqual((self.job()["state"], self.job()["state_reason"]), ("open", "reopened"))
        i = len(self.rows)
        self.rows += [L(i, self.clock[0], "depart", id="e2", action="removed", state="running", why="its run ended")]
        self.rearm()
        self.run_pass()
        self.assertEqual(self.job()["state"], "closed")

    PARKS = ("set", "e2", dict(state="parked", park_code="ask", fields=["state"]))

    def by_hand(self, **kw):
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.job()["number"]), {}, kw)

    def moves(self, *lines):
        """LINES no writer saw, then a new host's arming and two passes of it."""
        for move, eid, kw in lines:
            i = len(self.rows)
            self.rows.append(put(i, self.clock[0], eid, **kw) if move == "put" else L(i, self.clock[0], move, id=eid, **kw))
        self.clock[0] += 60
        self.assertEqual(self.rearm(), [])
        for _ in range(2):
            self.run_pass()
        return self.job()["state"], self.job()["state_reason"], self.job()["labels"]

    def test_an_end_no_writer_saw_closes_a_job_put_again_and_parked(self):
        """Its issue reads reopened and `stopped`, both the writer's own words."""
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS), self.ENDS)
        self.add(("put", "e2", {}), ("start", "e2", self.RUNS), self.PARKS)
        self.assertEqual((self.job()["state_reason"], self.job()["labels"]), ("reopened", ["job", "stopped"]))
        self.assertEqual(self.moves(("depart", "e2", dict(action="removed", state="parked", why="cancelled"))), ("closed", "not_planned", ["job", "stopped"]))
        self.assertEqual(self.day()["state"], "closed")

    def test_a_parked_job_a_person_closed_stays_closed(self):
        self.add(("put", "e2", {}), ("start", "e2", self.RUNS), self.PARKS)
        self.by_hand(state="closed", state_reason="not_planned")
        self.assertEqual(self.moves(), ("closed", "not_planned", ["job", "stopped"]))
        self.assertEqual(self.hub.writes(), [])

    def test_a_line_that_gives_no_state_opens_no_job_a_person_closed(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS))
        self.by_hand(state="closed", state_reason="not_planned")
        self.clock[0] += 60
        self.assertEqual(self.moves(("set", "e1", dict(state="running", fields=["priority"]))), ("closed", "not_planned", ["job", "running"]))

    def test_a_job_a_person_closed_opens_at_its_next_state_on_a_new_host_too(self):
        for on, parent in ({}, self.day), (self.ON3, lambda: self.step(self.S3)):
            with self.subTest(on=on):
                self.setUp()
                self.add(("put", "e1", on), ("claim", "e1", dict(state="claimed", claimed_by="n")))
                self.by_hand(state="closed", state_reason="completed")
                self.assertEqual(self.moves(), ("closed", "completed", ["job", "claimed"]))
                self.add(("start", "e1", self.RUNS))
                self.assertEqual((self.job()["state"], self.job()["labels"], parent()["state"]), ("open", ["job", "running"], "open"))
                if on:
                    self.assertEqual(self.step(self.S3)["labels"], ["step", "running"])

    def test_a_job_a_person_closed_after_its_unseen_end_drops_its_live_label(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS))
        i = len(self.rows)
        self.rows.append(L(i, self.clock[0], self.ENDS[0], id="e1", **self.ENDS[2]))
        self.clock[0] += 5
        self.by_hand(state="closed", state_reason="not_planned")
        self.assertEqual(self.moves(), ("closed", "not_planned", ["job"]))
        self.assertNotIn("open", [(b or {}).get("state") for _, _, b in self.hub.writes()])

    def test_a_job_a_person_opened_again_closes_at_a_newer_runs_end(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS), self.ENDS)
        self.by_hand(state="open")
        self.clock[0] += 300
        self.assertEqual(self.moves(("put", "e2", {}), ("start", "e2", self.RUNS), ("depart", "e2", dict(action="removed", state="running", why="failed on its host"))),
                         ("closed", "not_planned", ["job", "stopped"]))

    def test_a_failed_job_a_person_opened_with_its_label_off_stays_open(self):
        failed = dict(action="removed", state="running", why="failed on its host")
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS), ("depart", "e1", failed))
        self.by_hand(state="open", labels=["job"])
        self.assertEqual(self.moves(), ("open", "reopened", ["job"]))
        self.assertEqual([c for c in self.hub.writes() if c[1].endswith("/%d" % self.job()["number"])], [])
        # a newer run that failed too, and that no writer saw, closes it: its last word is younger than the person's
        self.clock[0] += 300
        self.assertEqual(self.moves(("put", "e2", {}), ("start", "e2", self.RUNS), ("depart", "e2", failed)), ("closed", "not_planned", ["job", "stopped"]))

    def test_a_writer_cut_after_its_comment_is_no_person(self):
        """e1 ended with no label and a person opened it again; e2's whole run is one pass, its state never written."""
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS), self.ENDS)
        self.by_hand(state="open")
        self.clock[0] += 60
        real, seen = self.hub.request, []

        def cut(method, url, headers, body=None):
            if seen:
                return 0, None, {}
            seen.extend([1] if method == "POST" and url.endswith("/comments") else [])
            return real(method, url, headers, body)
        i, at = len(self.rows), self.clock[0]   # after the person's opening, as the queue's clock says it
        self.rows += [put(i, at, "e2"), L(i + 1, at + 1, "start", id="e2", state="running"),
                      L(i + 2, at + 2, "depart", id="e2", action="removed", state="running", why="failed on its host")]
        self.clock[0] += 20
        with patch.object(issues, "request", cut):
            self.assertEqual(self.run_pass(), 5)
        self.assertEqual((self.job()["state"], self.job()["labels"]), ("open", ["job"]))
        self.assertEqual(self.moves(), ("closed", "not_planned", ["job", "stopped"]))

    def test_a_job_opened_before_a_whole_run_no_writer_saw_ends_as_that_run_did(self):
        failed = ("depart", "e1", dict(action="removed", state="running", why="failed on its host"))
        for end, want in (self.ENDS, ("closed", "completed", ["job"])), (failed, ("closed", "not_planned", ["job", "stopped"])):
            with self.subTest(want=want):
                self.setUp()
                self.add(("put", "e1", {}), ("start", "e1", self.RUNS), end)
                self.by_hand(state="open")
                self.clock[0] += 3600
                self.assertEqual(self.moves(("put", "e2", {}), ("start", "e2", self.RUNS), (end[0], "e2", end[2])), want)
                self.clock[0] += 60
                self.by_hand(state="open")   # and one opened after it stays
                self.assertEqual(self.moves()[0], "open")

    def test_a_job_a_person_closed_opens_on_a_run_that_leaves_it_as_the_log_had_it(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS))
        self.by_hand(state="closed", state_reason="completed")
        self.assertEqual(self.moves(), ("closed", "completed", ["job", "running"]))
        self.add(self.ENDS, ("put", "e2", {}), ("start", "e2", self.RUNS))   # all in one pass
        self.assertEqual((self.job()["state"], self.job()["labels"]), ("open", ["job", "running"]))

    def test_the_reason_a_person_closed_a_job_with_stays(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS), self.ENDS)
        self.by_hand(state="open")
        self.by_hand(state="closed", state_reason="not_planned")
        self.assertEqual(self.moves(), ("closed", "not_planned", ["job"]))

    def test_a_close_cut_between_its_two_writes_is_owed_to_a_new_host(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS), ("depart", "e1", dict(action="removed", state="running", why="failed on its host")))
        self.reads(self.JOB, "closed", "not_planned", ["job", "stopped"])
        real, seen = self.hub.request, []

        def cut(method, url, headers, body=None):   # opened to be closed with another reason, and the close not answered
            seen.append(body if method == "PATCH" and body.get("state") else None)
            return (502, None, {}) if (body or {}).get("state") == "closed" and any(b and b["state"] == "open" for b in seen) else real(method, url, headers, body)
        with patch.object(issues, "request", cut):
            self.assertEqual(self.add(("word", "e1", dict(state="ended", outcome="launched", why="its run ended: launched"))), 5)
        self.assertEqual(self.job()["state"], "open")
        self.assertEqual(self.moves(), ("closed", "completed", ["job"]))

    def test_an_open_job_without_a_label_that_nobody_opened_again_closes(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS))
        self.job()["labels"] = ["job"]
        i = len(self.rows)
        self.rows += [L(i, self.clock[0], "depart", id="e1", action="removed", state="running", why="its run ended")]
        self.rearm()
        self.run_pass()
        self.assertEqual(self.job()["state"], "closed")

    def test_a_job_a_person_closed_opens_on_a_newer_put(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS))
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.job()["number"]), {}, {"state": "closed"})
        self.clock[0] += 60
        i = len(self.rows)
        self.rows += [put(i, self.clock[0], "e2"), L(i + 1, self.clock[0] + 1, "start", id="e2", state="running")]
        self.clock[0] += 60
        self.rearm()
        self.run_pass()
        self.assertEqual((self.job()["state"], self.job()["labels"]), ("open", ["job", "running"]))

    def test_a_wait_met_while_arming_for_another_repo_is_kept(self):
        path = Path(self.tmp.name, "state", "state.json")
        path.write_text(json.dumps(dict(self.state(), repo="acme/other")))
        self.hub.fail.append(("GET", r"/issues$", 429, {"retry-after": "600"}))
        self.assertEqual(self.run_pass(), 5)
        self.hub.calls.clear()
        self.clock[0] += 60
        self.assertEqual((self.run_pass(), self.hub.calls), (0, []))
        self.clock[0] += 541
        self.assertEqual((self.run_pass(), self.state()["repo"]), (0, REPO))

    def test_an_open_day_with_no_open_job_closes(self):
        self.add(("put", "o1", dict(branch="claude/one")), ("depart", "o1", dict(action="removed", state="running", why="its run ended")))
        self.day().update(state="open")
        self.assertEqual(self.rearm(), [])
        self.run_pass()
        self.assertEqual(self.day()["state"], "closed")

    def test_a_guarded_repos_lines_are_caught_up_and_never_written(self):
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS))
        self.rows.append(L(2, T0 + 30, "depart", id="e1", action="removed", state="running", why="its run ended"))
        self.guarded.add("acme-app")
        self.assertEqual(self.rearm(), [])
        self.run_pass()
        self.assertEqual([c for c in self.hub.writes() if "/issues/2" in c[1]], [])
        self.guarded.clear()
        self.run_pass()
        self.reads(self.JOB, "closed", "completed", ["job"])


class TestAway(StepBase):
    """No pass here for a while: the ships repo says whether another host wrote meanwhile."""

    def setUp(self):
        super().setUp()
        p = patch.object(w, "AWAY", 90)
        p.start()
        self.addCleanup(p.stop)
        self.path = Path(self.tmp.name, "state", "state.json")

    def there(self):
        """The other host's state folder."""
        return patch.dict(os.environ, {"HELM_ISSUES_STATE": str(Path(self.tmp.name, "state-b"))})

    def test_a_role_that_comes_back_writes_nothing_again(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        with self.there():   # no pass ran here meanwhile: this host was down
            self.assertEqual(self.run_pass(), 0)
            self.add(("put", "x1", dict(branch="claude/x1")), ("put", "y1", dict(branch="claude/y1", **self.ON4)))
        self.clock[0] += 100
        self.hub.calls.clear()
        for _ in range(2):
            self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.hub.writes(), [])
        self.assertIn("another host wrote", " ".join(self.out))
        self.assertEqual(len(self.state()["jobs"]), 3)
        self.assertTrue(self.path.with_name("state.left.json").exists())

    def test_a_misread_host_name_loses_no_line(self):
        self.add(("put", "e1", self.ON3))
        away = patch.object(w._common(), "role_host", lambda *a, **k: ("skip", "mac-b", "skipped: the desk runs on mac-b"))
        for i, (wrong, code_) in enumerate(((patch.object(w, "this_host", lambda: "kernel-name"), 3), (away, 0))):
            with wrong:
                self.assertEqual(self.add(("put", "o%d" % i, dict(branch="claude/o%d" % i))), code_)
            self.clock[0] += 100
            self.assertEqual(self.run_pass(), 0)
            self.assertEqual(self.job("acme-app|claude/o%d|build" % i)["labels"], ["job", "queued"])

    def test_it_is_asked_after_a_gap_alone_and_of_the_newest_job_comment(self):
        self.add(("put", "e1", self.ON3))
        self.hub.said += ["a person's words", "quoted <!-- moves x/mac-z:9 uids 12ab --> in a line"]
        ask, *touched = [("GET", "/repos/%s/issues%s" % (REPO, x)) for x in ("/comments", "", "", "", "")]   # and the issues touched since, by kind
        for gap, asked in (89, 0), (90, 1), (89, 0):
            self.hub.calls.clear()
            self.clock[0] += gap
            self.assertEqual(self.run_pass(), 0)
            self.assertEqual([c[:2] for c in self.hub.calls], [ask, *touched] * asked)
        self.hub.said += ["words"] * 100   # past a page of them
        self.clock[0] += 90
        self.hub.calls.clear()
        self.run_pass()
        self.assertEqual([c[:2] for c in self.hub.calls], [ask, ask, *touched])

    def test_its_own_comment_whose_save_was_lost_is_no_other_hosts(self):
        self.add(("put", "e1", self.ON3))
        real = self.hub.request

        def lost(method, url, headers, body=None):
            got = real(method, url, headers, body)
            return (0, None, {}) if method == "POST" and url.endswith("/comments") else got
        with patch.object(issues, "request", lost):
            self.assertEqual(self.add(("start", "e1", self.RUNS)), 5)
        self.clock[0] += 100
        self.assertEqual(self.run_pass(), 0)
        self.assertFalse(self.path.with_name("state.left.json").exists())
        self.assertEqual(len(self.job()["comments"]), 2)

    def test_a_wait_met_as_it_asks_is_kept_and_then_it_asks_again(self):
        self.add(("put", "e1", self.ON3))
        self.clock[0] += 100
        self.hub.fail.append(("GET", r"/issues/comments$", 429, {"retry-after": "600"}))
        self.assertEqual(self.run_pass(), 5)
        self.hub.calls.clear()
        self.clock[0] += 60
        self.assertEqual((self.run_pass(), self.hub.calls), (0, []))
        self.assertIn("waiting: GitHub asked", self.out[-1])
        self.clock[0] += 541
        self.assertEqual((self.run_pass(), len(self.hub.calls)), (0, 5))

    def log(self, *lines):
        """LINES the queue wrote, and no pass read yet."""
        for move, eid, kw in lines:
            i = len(self.rows)
            self.rows.append(put(i, self.clock[0], eid, **kw) if move == "put" else L(i, self.clock[0], move, id=eid, **kw))
            self.clock[0] += 1

    def go(self, *hosts, code_=0):
        """A pass on each of HOSTS in turn, `a` this one, 100 s apart."""
        for h in hosts:
            self.clock[0] += 100
            with self.there() if h == "b" else patch.dict(os.environ):
                self.assertEqual(self.run_pass(), code_, self.err)

    def twice(self):
        """The places two comments name, and the keys two issues hold."""
        places = [x for b in self.hub.said for m in [w.MOVES_RE.search(b)] if m for x in m.group(1).split()]
        keys = [m for it in self.hub.issues.values() for m in re.findall("<!-- helm-issues .+? -->", it["body"])]
        return sorted({x for x in places + keys if (places + keys).count(x) > 1})

    def test_a_step_another_host_opened_with_no_comment_is_not_made_again(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a")
        self.log(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.go("b", "b")   # it arms past both, then moves the job to S4: its state's word, no line's
        self.assertEqual((len(self.job()["comments"]), self.step(self.S4)["labels"]), (1, ["step", "running"]))
        self.go("a", "a")
        self.assertEqual((self.twice(), len(self.job()["comments"])), ([], 2))
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "running"]))

    def test_a_job_another_host_closed_with_no_comment_opens_for_its_next_run(self):
        self.log(("put", "e1", {}), ("start", "e1", self.RUNS))
        self.go("a")
        self.log(self.ENDS)
        self.go("b", "b")
        self.assertEqual(self.job()["state"], "closed")
        self.log(("put", "e2", {}), ("start", "e2", self.RUNS))
        self.go("a", "a")
        self.assertEqual((self.job()["state"], self.job()["labels"], self.day()["state"]), ("open", ["job", "running"], "open"))

    def test_a_job_another_host_opened_before_it_was_stopped_is_not_made_again(self):
        self.log(("put", "o1", dict(branch="claude/old")))
        self.go("a", "b")
        self.log(("put", "e1", {}))
        self.hub.fail.append(("POST", r"/comments$", 403, {}))
        self.go("b", code_=5)
        self.go("a")
        self.assertEqual((self.twice(), len(self.job()["comments"])), ([], 1))
        self.assertEqual(self.state()["jobs"][self.JOB]["parent"], self.day()["number"])

    def test_a_job_a_person_closed_while_no_pass_ran_stays_closed_till_its_state_changes(self):
        self.log(("put", "e1", {}), ("start", "e1", self.RUNS))
        self.go("a")
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.job()["number"]), {}, {"state": "closed", "state_reason": "completed"})
        self.log(("set", "e1", dict(state="running", fields=["priority"])))
        self.go("a", "a")
        self.assertEqual(self.job()["state"], "closed")
        self.log(("set", "e1", dict(state="parked", park_code="ask", fields=["state"])))
        self.go("a")
        self.assertEqual((self.job()["state"], self.job()["labels"]), ("open", ["job", "stopped"]))

    def test_a_job_closed_meanwhile_opens_at_a_state_two_comments_or_a_guard_pass_by(self):
        """Its state comes back to the row's within the pass: owed all the same, until it is written."""
        back = [("set", "e1", dict(state="parked", park_code="ask", fields=["state"])),
                *[("set", "e1", dict(state="parked", fields=["priority"]))] * (w.COMMENT_LINES + 5), ("start", "e1", self.RUNS)]
        for guard in False, True:
            with self.subTest(guard=guard):
                self.setUp()
                self.log(("put", "e1", {}), ("start", "e1", self.RUNS))
                self.go("a")
                self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.job()["number"]), {}, {"state": "closed"})
                for lines in (back[:1], back[1:], back[1:2]) if guard else (back,):   # the last says no new state, after a gap
                    self.guarded.update({"acme-app"} if guard else ())
                    self.log(*lines)
                    self.go("a")
                self.guarded.clear()
                self.go("a")
                self.assertEqual((self.job()["state"], self.job()["labels"]), ("open", ["job", "running"]))
                self.assertNotIn("apart", self.state()["jobs"][self.JOB])

    def test_a_comment_another_host_wrote_with_the_tag_of_one_lost_here_is_that_hosts(self):
        self.log(("put", "e1", {}), ("put", "o1", dict(branch="claude/other")))
        self.go("a", "b")
        self.log(("start", "e1", self.RUNS))
        self.hub.fail.append(("POST", r"/comments$", 502, {}))
        self.go("a", code_=5)
        self.rows.insert(0, L(0, self.clock[0], "start", id="o1", state="running", host="node-z"))   # b writes it first, then a's own line
        self.go("b")
        self.assertEqual(self.hub.said[-1].partition("<!--")[2], self.state()["pending"]["tag"].partition("<!--")[2])
        self.go("a", "a")
        self.assertEqual(self.twice(), [])
        self.assertEqual(self.job()["labels"], ["job", "running"])

    def test_a_job_moved_there_with_no_comment_hangs_from_its_own_step_again(self):
        self.log(("put", "e1", self.ON3), ("put", "x1", dict(branch="claude/x1", **self.ON4)))
        self.go("a")
        job, s3, s4 = self.job(), self.step(self.S3), self.step(self.S4)
        self.hub.request("POST", "http://h/repos/%s/issues/%d/sub_issues" % (REPO, s4["number"]), {}, {"sub_issue_id": job["id"], "replace_parent": True})
        body = job["body"]
        moved = body.replace("`%s` (#%d)" % (self.S3, s3["number"]), "`%s` (#%d)" % (self.S4, s4["number"]))
        self.assertNotEqual(moved, body)
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, job["number"]), {}, {"body": moved})
        self.go("a")
        self.assertEqual((job["body"], job["id"] in s3["subs"], job["id"] in s4["subs"]), (body, True, False))
        # the writer's line, or its tail, taken out by a person says nothing of where it hangs
        for cut in body.replace("Job: ", "A job: "), self.tailless(body):
            self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, job["number"]), {}, {"body": cut})
            self.hub.calls.clear()
            self.go("a")
            self.assertEqual((self.hub.writes(), self.state()["jobs"][self.JOB]["parent"]), ([], s3["number"]))

    def test_a_step_closed_there_and_opened_by_a_person_with_its_label_stays_open(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a", "b")
        self.words = {"S3": "done"}
        self.clock[0] += w.DOC_EVERY
        self.go("b")
        step = self.step(self.S3)
        self.assertEqual((step["state"], step["labels"]), ("closed", ["step"]))
        self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, step["number"]), {}, {"state": "open", "labels": ["step", "running"]})
        self.go("a")
        self.clock[0] += w.DOC_EVERY
        self.go("a")
        self.assertEqual(step["state"], "open")

    def test_a_job_moved_there_as_the_log_says_is_not_moved_back_first(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a")
        self.log(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.go("b", "b")
        self.hub.calls.clear()
        self.go("a")
        s3, s4 = self.step(self.S3), self.step(self.S4)
        self.assertNotIn("/repos/%s/issues/%d/sub_issues" % (REPO, s3["number"]), [c[1] for c in self.hub.writes()])
        self.assertEqual((s3["labels"], s4["labels"], s4["subs"]), (["step", "planned"], ["step", "running"], [self.job()["id"]]))

    def test_a_job_moved_there_stays_while_the_log_is_a_kept_copy(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a")
        before = list(self.rows)
        self.log(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.go("b", "b")
        full, self.rows, self.fresh = self.rows, before, False
        self.hub.calls.clear()
        self.go("a", "a")
        self.assertEqual(self.hub.writes(), [])
        self.rows, self.fresh = full, True
        self.go("a", "a")
        self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "running"]))

    @staticmethod
    def tailless(body):
        line = next(x for x in body.split("\n") if x.startswith("Job: "))
        return body.replace(line, line.partition(" · implements ")[0])

    def test_a_job_whose_place_is_no_lines_word_takes_the_one_its_issue_names(self):
        """Its line cut by a person, its lines past the log's 14 days and the map lost: no place, or its birthday's day."""
        def by_hand(body):
            self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.job()["number"]), {}, {"body": body})
        for day in False, True:
            with self.subTest(day=day):
                self.setUp()
                self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS), *[("put", "o1", dict(branch="claude/other"))] * day)
                self.go("a")
                body = self.job()["body"]
                by_hand(self.tailless(body))
                self.clock[0] += 20 * 86400
                self.rows = []
                self.path.unlink()
                self.go("a")
                self.assertEqual(self.state()["jobs"][self.JOB]["parent"], self.hub.find("jobs-day", "2026-11-14")["number"] if day else None)
                by_hand(body)
                self.go("a")
                self.rows.append(put(0, self.clock[0], "x1", branch="claude/x1"))
                self.go("a")
                self.assertTrue(self.hub.find("job", "acme-app|claude/x1|build"))
                self.assertIn(self.job()["id"], self.step(self.S3)["subs"])
                self.assertEqual(self.job()["body"], body)

    def test_a_put_that_named_no_step_is_no_word_on_a_rebuilt_jobs_place(self):
        """The birthday's day is a guess still, whether the rebuild reads that put or a later pass does."""
        for late in False, True:
            with self.subTest(late=late):
                self.setUp()
                self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS), ("put", "o1", dict(branch="claude/other")))
                self.go("a")
                body, number = self.job()["body"], self.job()["number"]
                self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, number), {}, {"body": self.tailless(body)})
                self.clock[0] += 20 * 86400
                self.rows = []
                fix = [("put", "e2", {}), ("start", "e2", self.RUNS)]
                self.log(*[] if late else fix)
                self.path.unlink()
                self.go("a")
                self.log(*fix if late else [])
                self.go("a")
                self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, number), {}, {"body": body})
                self.go("a", "a")
                self.assertEqual((self.job()["body"], self.job()["id"] in self.step(self.S3)["subs"]), (body, True))

    def test_a_job_moved_there_and_cut_before_the_labels_has_them_written_here(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a")
        self.log(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.hub.fail.append(("POST", r"/issues$", 422, {}))
        self.go("a", "b")   # refused here; b arms past both
        s3, real = self.step(self.S3)["number"], self.hub.request

        def cut(method, url, headers, body=None):
            if method == "PATCH" and "labels" in (body or {}) and "step" in body["labels"]:
                return 0, None, {}
            return real(method, url, headers, body)
        with patch.object(issues, "request", cut):
            self.go("b", code_=5)
        self.assertEqual((self.step(self.S3)["number"], self.step(self.S3)["labels"], self.step(self.S4)["labels"]),
                         (s3, ["step", "running"], ["step", "planned"]))
        self.stands_on_s4()

    def test_a_job_moved_there_to_a_step_refused_here_stays(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a")
        self.log(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.hub.fail.append(("POST", r"/issues$", 422, {}))
        self.go("a")
        self.assertIsNone(self.hub.find("step", self.S4))
        self.go("b", "b")
        self.stands_on_s4()

    def test_a_job_moved_there_by_lines_the_log_holds_no_more_stays(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a")
        self.log(self.ENDS, ("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.go("b", "b")
        self.clock[0] += 15 * 86400
        self.rows = []
        self.stands_on_s4()
        day = dict(day="2026-11-29")
        self.log(("put", "e3", day), ("start", "e3", dict(self.RUNS, **day)))   # it names no step: its branch's
        self.stands_on_s4()
        self.assertEqual(self.state()["jobs"][self.JOB]["entry"], "e3")

    def test_a_job_moved_there_stays_where_its_lines_left_the_log_in_an_outage(self):
        """A put that names no step, the first line read after it, says nothing of the job's place."""
        day = dict(day="2026-11-30")
        for since in (), (("put", "e3", day), ("start", "e3", dict(self.RUNS, **day))):
            with self.subTest(since=since):
                self.setUp()
                self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
                self.go("a")
                before = list(self.rows)
                self.log(self.ENDS, ("put", "e2", self.ON4), ("start", "e2", self.RUNS))
                self.go("b", "b")
                self.rows, self.fresh = before, False
                self.clock[0] += 86400
                self.go("a")
                self.assertIn("elsewhere", self.state()["jobs"][self.JOB])
                self.rows, self.fresh = [], True
                self.clock[0] += 15 * 86400
                self.log(*since)
                self.go("a")   # a label the put's word gave its old step is taken back by the next pass
                self.stands_on_s4()

    def test_a_job_moved_there_leaves_its_branchs_landing_on_the_step_a_newer_put_named(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a")
        self.log(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.hub.fail.append(("POST", r"/issues$", 422, {}))
        self.go("a")
        self.log(("put", "f1", dict(kind="finish", steps=[self.DOC + " S5"])), ("start", "f1", self.RUNS))
        self.go("a", "b", "b", "a", "a")
        self.log(("depart", "f1", dict(action="removed", state="running", why="failed on its host")),
                 ("put", "f2", dict(kind="finish")), ("start", "f2", self.RUNS))
        self.go("a", "a")
        self.assertIn(self.job()["id"], self.step(self.S4)["subs"])
        self.assertIn(self.job(self.FIN)["id"], self.step(self.S3[:-1] + "5")["subs"])

    def test_a_job_whose_body_was_refused_here_was_moved_by_no_other_host(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.go("a")
        self.log(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
        self.hub.fail.append(("PATCH", r"/issues/%d$" % self.job()["number"], 422, {}))
        self.go("a")
        self.assertIn(self.job()["id"], self.step(self.S4)["subs"])
        self.hub.calls.clear()
        self.go("a", "a")
        self.assertEqual(self.hub.writes(), [])
        self.clock[0] += 15 * 86400
        self.rows = []
        self.stands_on_s4()

    def test_a_slow_read_of_the_log_is_no_absence(self):
        self.log(("put", "e1", self.ON3))
        self.go("a")
        began = self.clock[0]
        for i, slow in enumerate((2, 2, 35, 2), 1):   # one pass a minute
            self.clock[0] = began + 60 * i
            self.hub.calls.clear()

            def read(since, slow=slow):
                self.clock[0] += slow
                return list(self.rows), True
            with patch.object(w, "read_moves", read):
                self.assertEqual((self.run_pass(), self.hub.calls), (0, []))

    def stands_on_s4(self):
        self.assertIn(self.job()["id"], self.step(self.S4)["subs"])
        for _ in range(3):
            self.go("a")
            self.assertIn(self.job()["id"], self.step(self.S4)["subs"])
            self.assertEqual((self.step(self.S3)["labels"], self.step(self.S4)["labels"]), (["step", "planned"], ["step", "running"]))

    def test_a_day_whose_only_job_was_moved_off_it_there_closes(self):
        for n in range(6):   # whichever write the other host was cut at
            with self.subTest(n=n):
                self.setUp()
                self.log(("put", "e1", {}), ("start", "e1", self.RUNS))
                self.go("a")
                self.log(("put", "e2", self.ON4), ("start", "e2", self.RUNS))
                self.go("b")
                real, wrote = self.hub.request, []

                def cut(method, url, headers, body=None):
                    wrote.extend([1] if method != "GET" else [])
                    return (502, None, {}) if method != "GET" and len(wrote) > n else real(method, url, headers, body)
                self.clock[0] += 100
                with patch.object(issues, "request", cut), self.there():
                    self.run_pass()
                self.go("a", "a", "a")
                self.assertEqual((self.day()["state"], self.step(self.S4)["labels"]), ("closed", ["step", "running"]))

    def test_a_job_of_a_step_made_anew_hangs_from_it_after_a_gap(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS), self.ENDS)
        self.go("a")
        old = self.step(self.S3)
        self.hub.gone[old["number"]] = 404
        old.update(labels=[], body="", subs=[])
        self.log(("put", "x1", dict(branch="claude/x1", **self.ON3)))
        self.go("a", "a", "a")
        self.log(("put", "e9", self.ON3), ("start", "e9", self.RUNS))
        self.go("a", "a")
        self.assertIn(self.job()["id"], self.step(self.S3)["subs"])

    def test_a_step_a_person_opened_before_the_gap_closes_once_done_again(self):
        self.log(("put", "e1", self.ON3), ("start", "e1", self.RUNS), self.ENDS)
        self.go("a")
        for word in "done", "not started":
            self.words = {"S3": word}
            self.clock[0] += w.DOC_EVERY
            self.go("a")
            self.hub.request("PATCH", "http://h/repos/%s/issues/%d" % (REPO, self.step(self.S3)["number"]), {}, {"state": "open"})
        self.words = {"S3": "done"}
        self.clock[0] += 3 * 3600
        self.go("a")
        self.clock[0] += w.DOC_EVERY
        self.go("a")
        self.assertEqual(self.step(self.S3)["state"], "closed")

    def test_a_log_that_does_not_read_costs_no_call(self):
        self.log(("put", "e1", {}))
        self.go("a")
        self.clock[0] += 100
        self.hub.calls.clear()
        with patch.object(w, "read_moves", side_effect=w.Stop("the moves log does not read")):
            self.assertEqual(self.run_pass(), 4)
        self.assertEqual(self.hub.calls, [])

    def test_whose_the_newest_comment_is_is_told_by_its_tag(self):
        """b arms past a line a then writes last: its place alone would read as b's own."""
        self.log(("put", "o1", dict(branch="claude/a1")), ("put", "q1", dict(branch="claude/z9")))
        self.go("a")
        self.log(("start", "o1", self.RUNS), ("start", "q1", self.RUNS))
        self.go("b")
        self.log(("depart", "o1", dict(action="removed", state="running", why="its run ended")))
        self.go("a", "b", "b")
        self.assertEqual(self.twice(), [])

    def test_a_host_armed_after_weeks_with_no_comment_keeps_its_state(self):
        self.log(("put", "o1", dict(branch="claude/old")))
        self.go("a")
        self.clock[0] += 15 * 86400
        self.rows = []   # past the log's days
        self.go("b")
        self.rows = [put(0, self.clock[0], "e1", day="2026-11-29")]
        self.go("b", "b")
        self.assertEqual(self.job()["labels"], ["job", "queued"])
        self.assertFalse(Path(self.tmp.name, "state-b", "state.left.json").exists())

    def test_its_newest_comment_deleted_leaves_an_older_one_to_know_it_by(self):
        self.log(("put", "e1", {}))
        self.go("a")
        self.log(("start", "e1", self.RUNS))
        self.go("a")
        self.hub.said.pop()
        self.go("a")
        self.assertFalse(self.path.with_name("state.left.json").exists())


class TestPrune(StepBase):
    DAYS = 86400

    def later(self, days):
        self.clock[0] += days * self.DAYS
        self.rows = []   # the log keeps 14 days
        self.assertEqual(self.run_pass(), 0)
        return self.state()

    def test_a_step_keeps_its_newest_jobs_word_once_that_job_is_pruned(self):
        self.add(("put", "o1", dict(branch="claude/one", **self.ON3)), ("start", "o1", self.RUNS),
                 ("set", "o1", dict(state="parked", park_code="ask", fields=["state"])))
        self.add(("put", "n1", dict(branch="claude/two", **self.ON3)), ("start", "n1", self.RUNS),
                 ("depart", "n1", dict(action="removed", state="running", why="its run ended: lost", outcome="lost")))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "lost"])
        self.clock[0] += 61 * 86400
        self.run_pass()
        self.assertEqual(list(self.state()["jobs"]), ["acme-app|claude/one|build"])
        self.add(("depart", "o1", dict(action="removed", state="parked", why="cancelled")))
        self.assertEqual(self.step(self.S3)["labels"], ["step", "lost"])

    def test_closed_jobs_leave_the_map_after_sixty_days(self):
        self.add(("put", "o1", dict(branch="claude/one")), ("depart", "o1", dict(action="removed", state="running", why="its run ended")),
                 ("put", "o2", dict(branch="claude/two")), ("put", "e1", self.ON3), self.ENDS)
        self.assertEqual(len(self.later(59)["jobs"]), 3)
        st = self.later(2)
        self.assertEqual(list(st["jobs"]), ["acme-app|claude/two|build"])   # open: however old
        self.assertEqual(list(st["days"]), [DAY])   # the day it hangs from
        self.assertEqual((list(st["steps"]), st["branch_steps"]), ([self.S3], {}))
        two = self.hub.find("job", "acme-app|claude/two|build")
        self.rows = [L(0, self.clock[0], "depart", day="2027-01-14", id="o2", action="removed", state="running", why="its run ended")]
        self.run_pass()
        self.assertEqual(two["state"], "closed")   # its entry is known still
        st = self.later(61)
        self.assertEqual((st["jobs"], st["days"]), ({}, {}))

    def test_a_closed_job_that_owes_a_word_stays(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), self.ENDS)
        path = Path(self.tmp.name, "state", "state.json")
        st = self.state()
        st["jobs"][self.JOB]["owed"] = [False, "stopped", "completed"]
        path.write_text(json.dumps(st))
        self.guarded.add("acme-app")   # it waits for the guard to lift
        self.assertEqual(list(self.later(61)["jobs"]), [self.JOB])
        self.guarded.clear()
        self.assertEqual(self.later(0)["jobs"], {})
        self.reads(self.JOB, "closed", "completed", ["job", "stopped"])

    def test_a_create_tried_again_never_takes_a_pruned_jobs_issue(self):
        self.add(("put", "o1", dict(branch="claude/one")), ("depart", "o1", dict(action="removed", state="running", why="its run ended")))
        self.later(61)
        old = self.hub.find("job", "acme-app|claude/one|build")
        self.rows = [put(0, self.clock[0], "o2", branch="claude/one", day="2027-01-14")]
        real = self.hub.request

        def lost(method, url, headers, body=None):   # never reached GitHub
            return (0, None, {}) if method == "POST" and "job" in ((body or {}).get("labels") or []) else real(method, url, headers, body)
        with patch.object(issues, "request", lost):
            self.assertEqual(self.run_pass(), 5)
        self.assertEqual(self.run_pass(), 0)
        self.assertNotEqual(self.state()["jobs"]["acme-app|claude/one|build"]["n"], old["number"])
        self.assertEqual(old["state"], "closed")

    def test_the_id_prune_drops_the_oldest_puts_but_an_open_jobs(self):
        with patch.object(w, "IDS_MAX", 3):
            self.add(*[("put", "o%d" % i, dict(branch="claude/b%d" % i)) for i in range(5)],
                     *[("depart", "o%d" % i, dict(action="removed", state="running", why="its run ended")) for i in range(1, 5)])
            self.assertEqual(sorted(self.state()["ids"]), ["o0", "o3", "o4"])   # o0's job is open


class TestDryAndReport(StepBase):
    LINES = (("put", "e1", StepBase.ON3), ("start", "e1", StepBase.RUNS), StateBase.ENDS, ("put", "f1", dict(kind="finish")),
             ("put", "o1", dict(branch="claude/one")), ("start", "o1", StepBase.RUNS),
             ("depart", "o1", dict(action="removed", state="running", why="its run ended")))

    def dry(self, *lines):
        """The next LINES, and a dry pass over them: the (method, path) of what it would write, in order."""
        with patch.object(self, "run_pass", lambda: 0):
            self.add(*lines)
        self.out.clear()
        self.assertEqual(self.run_pass(dry=True), 0)
        return [tuple(x.split(" ")[1:3]) for x in self.out if x.startswith("would ")]

    def test_a_dry_run_says_what_a_real_pass_writes_and_sends_nothing(self):
        self.clock[0] = T0 - 200   # armed before the first line
        for env in ({"CLAUDE_UNATTENDED": "1"}, {}):   # any caller, on any host, with no key armed and no token
            with patch.dict(os.environ, env), patch.object(w, "this_host", lambda: "mac-c"), patch.object(w, "machine_token", lambda *a: self.fail("no token")):
                (self.cfg / "helm/issues-armed").write_text("no\n")
                self.assertEqual(self.dry(), [])
        self.hub.calls.clear()
        before = self.state()
        would = [self.dry(line) for line in self.LINES]
        self.assertEqual(self.hub.calls, [])
        self.assertEqual(self.state(), before)   # its own cursor and map
        self.assertIn("(dry run: nothing written)", self.out[-1])
        (self.cfg / "helm/issues-armed").write_text("yes\n")
        rows, self.rows, real = self.rows, [], []
        for row in rows:
            self.rows.append(row)
            self.hub.calls.clear()
            self.clock[0] += 100
            self.assertEqual(self.run_pass(), 0)
            real.append([c[:2] for c in self.hub.writes()])
        shape = [[(m, re.sub(r"\d+", "N", p)) for m, p in x] for x in would]
        self.assertEqual(shape, [[(m, re.sub(r"\d+", "N", p)) for m, p in x] for x in real])
        self.assertTrue(all(would))

    def test_a_dry_run_needs_no_issues_host_and_a_ships_repo(self):
        (self.cfg / "helm/issues-host").unlink()
        self.assertEqual((self.run_pass(dry=True), self.run_pass()), (0, 3))
        (self.cfg / "helm/ships-repo").unlink()
        self.assertEqual(self.run_pass(dry=True), 3)

    def test_a_dry_run_forgets_the_issues_its_map_forgot(self):
        self.clock[0] = T0 - 100
        self.dry()
        self.assertTrue(self.dry(*self.LINES))
        self.clock[0] += 61 * 86400
        self.rows = []
        self.run_pass(dry=True)
        self.clock[0] += 61 * 86400
        self.run_pass(dry=True)
        st = self.state(dry=True)
        on = {str(r["n"]) for k in ("jobs", "days", "steps") for r in st[k].values()}
        self.assertLess(len(st["made"]), 5)
        self.assertLessEqual(set(st["made"]), on)

    def report(self, **kw):
        got = []
        self.assertEqual(w.report(as_json=True, out=got.append, **kw), 0)
        return json.loads(got[0])

    def test_report_reads_the_call_record(self):
        self.assertEqual(self.report()["lines"], 0)
        self.add(("put", "e1", {}), ("start", "e1", self.RUNS))   # lines 10 s and 20 s after T0, written at T0 + 200
        r = self.report()
        self.assertEqual((r["lines"], r["g2_median_min"], r["g2_p90_min"]), (2, 3, 190 / 60))   # nearest rank
        self.assertEqual((r["g3_content_peak_hour"], r["g4_mentions"], r["g5_model_calls"]), (3, 0, 0))   # a day, a job, a comment
        self.assertEqual(r["calls"], len(self.hub.calls) + 6)   # and the arming's six listings
        self.assertEqual(r["g3_calls_a_day"], r["calls"])   # under a day old: one day's
        self.clock[0] += 4 * 86400
        self.assertAlmostEqual(self.report()["g3_calls_a_day"], r["calls"] / 4, delta=0.1)
        self.assertEqual(self.report(days=1)["calls"], 0)
        self.assertEqual(w.report(out=self.out.append), 0)
        self.assertIn("G2 minutes from a move to its line: median 3, p90 3.167", self.out[-4])
        self.assertEqual(w.report(days=0, err=self.err.append), 2)

    def test_the_report_counts_no_refused_try(self):
        self.hub.fail.append(("POST", r"/comments$", 422, {}))
        self.add(("put", "e1", {}))
        r = self.report()
        self.assertEqual((r["lines"], r["g2_median_min"], r["g3_content_peak_hour"]), (0, None, 2))
        self.assertGreater(r["g3_calls_per_job_median"], 0)

    def test_a_comment_whose_answer_was_lost_is_a_line_all_the_same(self):
        self.add(("put", "e1", {}))
        real = self.hub.request

        def lost(method, url, headers, body=None):
            got = real(method, url, headers, body)
            return (0, None, {}) if method == "POST" and url.endswith("/comments") else got
        with patch.object(issues, "request", lost):
            self.add(("start", "e1", self.RUNS))
        self.assertEqual(self.report()["lines"], 1)
        self.run_pass()
        r = self.report()
        self.assertEqual((r["lines"], r["calls"]), (2, len(self.hub.calls) + 6))   # found, not sent again: no call of its own

    def test_a_write_answered_and_not_saved_is_counted_once(self):
        self.add(("put", "e1", {}))
        real = w.Writer.record

        def dies(writer, **row):
            real(writer, **row)
            if row.get("lag"):
                raise Dies()
        with patch.object(w.Writer, "record", dies), patch.object(w.Writer, "save", lambda x, save=w.Writer.save: None if isinstance(sys.exc_info()[1], Dies) else save(x)):
            self.assertRaises(Dies, self.add, ("start", "e1", self.RUNS))
        self.assertEqual(self.report()["lines"], 2)
        self.run_pass()
        self.assertIsNone(self.state()["pending"])
        r = self.report()
        self.assertEqual((r["lines"], r["g3_content_peak_hour"]), (2, 4))   # a day, a job, two comments

    def test_an_issue_found_after_its_lost_answer_is_in_the_peak(self):
        real = self.hub.request

        def lost(method, url, headers, body=None):
            got = real(method, url, headers, body)
            return (0, None, {}) if method == "POST" and url.endswith("/issues") and "job" in body["labels"] else got
        with patch.object(issues, "request", lost):
            self.assertEqual(self.add(("put", "e1", {})), 5)
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.report()["g3_content_peak_hour"], 3)   # a day, a job, a comment

    def test_a_full_record_is_set_aside_and_still_read(self):
        with patch.object(w, "RECORD_MAX", 1):
            self.add(("put", "e1", {}))
        self.assertTrue(Path(self.tmp.name, "state", "writes.jsonl.1").exists())
        self.assertGreater(self.report()["calls"], 1)
        with open(Path(self.tmp.name, "state", "writes.jsonl"), "a") as f:
            f.write('{"at": 17')   # cut by a kill
        self.assertGreater(self.report()["calls"], 1)


LAUNCHER = """import json, sys
from pathlib import Path
d = Path(sys.argv[1]); verb = sys.argv[2]
on = d / "on"; log = d / "log"
log.write_text((log.read_text() if log.exists() else "") + verb + "\\n")
def take(name):
    f = d / name
    n = int(f.read_text()) if f.exists() else 0
    if n: f.write_text(str(n - 1))
    return n
if verb == "print":
    if take("silent"): sys.exit(1)
    if on.exists() and (d / "leaving").exists() and not take("leaving"):
        on.unlink(); (d / "leaving").unlink()
    if on.exists(): sys.exit(0)
    print('Bad request.\\nCould not find service "x" in domain', file=sys.stderr); sys.exit(113)
if verb == "bootout":
    if not (d / "leaving").exists() and on.exists(): on.unlink()
if verb == "bootstrap":
    if on.exists() or take("refuse"):
        print("Bootstrap failed: 5: Input/output error", file=sys.stderr); sys.exit(5)
    on.write_bytes(Path(sys.argv[4]).read_bytes())
"""


class TestTimer(Base):
    def setUp(self):
        super().setUp()
        self.d = Path(self.tmp.name, "launcher")
        self.d.mkdir()
        (self.d / "lc.py").write_text(LAUNCHER)
        lc = self.d / "lc"
        lc.write_text("#!/bin/sh\nexec '%s' '%s' '%s' \"$@\"\n" % (sys.executable, self.d / "lc.py", self.d))
        lc.chmod(0o755)
        self.plist = Path(self.tmp.name, "agents", timer.TIMER_LABEL + ".plist")
        for p in (patch.dict(os.environ, {"HELM_LAUNCH_DIR": str(self.plist.parent), "HELM_LAUNCHCTL": str(lc), "CLAUDE_CODE_SESSION_ATTENDED": "1"}),
                  patch.object(timer.Launcher, "refusal", lambda s: None)):
            p.start()
            self.addCleanup(p.stop)

    def timer(self, mode):
        return timer.timer(mode, out=self.out.append, err=self.err.append)

    def word(self, name, n):
        (self.d / name).write_text(str(n))

    def on(self):
        return (self.d / "on").exists()

    def test_the_plist_runs_the_pass_every_minute(self):
        with patch.dict(os.environ, {"CLAUDE_UNATTENDED": "1"}):   # a print: any caller's
            self.assertEqual(self.timer("plist"), 0)
        p = plistlib.loads(self.out[0].encode())
        self.assertEqual((p["Label"], p["StartInterval"], p["RunAtLoad"]), (timer.TIMER_LABEL, 60, True))
        self.assertEqual(p["ProgramArguments"][-2:], ["issues", "pass"])
        self.assertTrue(p["ProgramArguments"][1].endswith("/modules/helm/libexec/helm"))
        self.assertEqual(p["EnvironmentVariables"]["REGATTA_CONFIG"], SANDBOX.name)
        self.assertNotIn("CLAUDE_UNATTENDED", p["EnvironmentVariables"])

    def test_installed_checked_and_removed(self):
        self.assertEqual((self.timer("check"), self.out[-1]), (0, "timer: off"))
        self.assertEqual(self.timer("install"), 0)
        self.assertEqual((self.on(), self.timer("check")), (True, 0))
        self.assertTrue(self.out[-1].startswith("timer: loaded"))
        self.assertEqual(self.timer("install"), 0)   # again: in its own place
        (self.d / "on").unlink()
        self.timer("check")
        self.assertIn("written but not loaded", self.out[-1])
        self.assertEqual((self.timer("remove"), self.on(), self.plist.exists()), (0, False, False))
        self.word("silent", 1)
        self.timer("check")
        self.assertIn("did not answer", self.out[-1])

    def test_an_unattended_caller_and_another_host_load_nothing(self):
        for name in "CLAUDE_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS":
            with patch.dict(os.environ, {name: "1"}):
                self.assertEqual((self.timer("install"), self.timer("remove")), (6, 6))
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            self.assertEqual(self.timer("install"), 6)
        for tty, rc in (False, 6), (True, 0):   # a cron job's, an ssh's: no marker, and no terminal either
            os.environ.pop("CLAUDE_CODE_SESSION_ATTENDED", None)
            with patch.object(w.sys, "stdin", type("In", (), {"isatty": lambda s, tty=tty: tty})()):
                self.assertEqual((self.timer("install"), self.timer("remove")), (rc, rc))
        os.environ["CLAUDE_CODE_SESSION_ATTENDED"] = "1"
        with patch.object(w, "this_host", lambda: "mac-c"):
            self.assertEqual(self.timer("install"), 3)
        for verdict, rc in ("skip", 3), ("closed", 3), ("standby", 0), ("run", 0):
            with patch.object(w._common(), "role_host", lambda *a, **k: (verdict, "mac-a", "desk: %s" % verdict)), \
                    patch.object(w, "config", lambda: (REPO, "mac-a", None)):
                self.assertEqual(self.timer("install"), rc, verdict)
            self.assertEqual(self.on(), rc == 0)

    def test_a_job_slow_to_leave_is_waited_for(self):
        self.timer("install")
        self.word("leaving", 3)
        self.assertEqual((self.timer("install"), self.on()), (0, True))
        self.word("leaving", 1000)
        old = self.plist.read_bytes()
        with patch.object(timer, "UNLOAD_WAIT", 2):
            self.assertEqual((self.timer("install"), self.timer("remove")), (1, 1))
        self.assertIn("may yet", self.err[-1])
        self.assertEqual(self.plist.read_bytes(), old)   # nothing changed under a job that stays

    def test_a_failed_install_puts_the_old_job_back(self):
        self.word("refuse", 2)
        self.assertEqual((self.timer("install"), self.plist.exists(), self.on()), (1, False, False))
        self.word("refuse", 1)   # one refusal passes
        self.assertEqual(self.timer("install"), 0)
        old = plistlib.dumps({"Label": timer.TIMER_LABEL, "ProgramArguments": ["old"]})
        self.plist.write_bytes(old)
        self.word("refuse", 2)
        self.assertEqual(self.timer("install"), 1)
        self.assertEqual((self.plist.read_bytes(), (self.d / "on").read_bytes()), (old, old))
        self.assertIn("the job before it runs again", self.err[-1])

    def test_a_plist_that_does_not_write_leaves_the_old_job_running(self):
        old = plistlib.dumps({"Label": timer.TIMER_LABEL, "ProgramArguments": ["old"]})
        self.timer("install")
        self.plist.write_bytes(old)

        def full(*a):
            raise OSError(28, "No space left on device")
        with patch.object(w.os, "replace", full):
            self.assertEqual(self.timer("install"), 1)
        self.assertEqual((self.plist.read_bytes(), (self.d / "on").read_bytes()), (old, old))
        self.assertIn("No space left", self.err[-1])

    def test_a_first_install_the_launcher_never_confirms_leaves_no_job(self):
        real, answers = timer.Launcher.loaded, [False, None, None]
        with patch.object(timer.Launcher, "loaded", lambda s: answers.pop(0) if answers else real(s)):
            self.assertEqual(self.timer("install"), 1)
        self.assertEqual((self.on(), self.plist.exists()), (False, False))
        answers = [False] + [None] * 100
        with patch.object(timer, "UNLOAD_WAIT", 2), patch.object(timer.Launcher, "loaded", lambda s: answers.pop(0) if answers else real(s)):
            self.assertEqual(self.timer("install"), 1)
        self.assertTrue(self.plist.exists())   # it may be loaded: its plist stays, and the line says so
        self.assertIn("may be loaded all the same", self.err[-1])


class TestCommandLine(unittest.TestCase):
    HELM = BIN.parent / "libexec" / "helm"

    def helm(self, *a, **env):
        with tempfile.TemporaryDirectory(prefix="iw-cli-") as d:
            r = subprocess.run([sys.executable, str(self.HELM), "issues", *a], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                               env=dict(os.environ, HELM_ISSUES_STATE=d, HELM_LAUNCH_DIR=d, HELM_LAUNCHCTL="/usr/bin/false", **env))
        return r.returncode, r.stdout, r.stderr

    def test_each_verb_reaches_its_function(self):
        self.assertEqual(json.loads(self.helm("report", "--json", "--days", "2")[1])["days"], 2)
        self.assertEqual(plistlib.loads(self.helm("timer", "--plist")[1].encode())["Label"], timer.TIMER_LABEL)
        self.assertIn("did not answer", self.helm("timer", "--check")[1])
        self.assertEqual(self.helm("timer", "--install", CLAUDE_UNATTENDED="1")[0], 6)
        self.assertEqual(self.helm("timer")[0], 2)
        (Path(SANDBOX.name) / "helm").mkdir(exist_ok=True)
        (Path(SANDBOX.name) / "helm/ships-repo").unlink(missing_ok=True)
        rc, _, said = self.helm("pass", "--dry-run", CLAUDE_UNATTENDED="1")
        self.assertEqual((rc, "unattended" in said), (3, False), said)   # asked for its ships repo, not for a person
        self.assertEqual(self.helm("pass", CLAUDE_UNATTENDED="1")[0], 3)


if __name__ == "__main__":
    unittest.main(verbosity=1)
