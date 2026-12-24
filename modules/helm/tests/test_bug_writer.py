"""Tests for ask's quiet bug writer (the issue loop's S2, docs/issue-loop-2026-11-21.md R2 and R5): issue_open's
mention=False road, its operation marker and the read after a lost reply, every page of a lookup, issue_comment and
the outbox. GitHub is tests/gh_bug_stub.py through ASK_GH_API (it refuses what `gh api` would); no network. A scratch
config dir and HOME of its own, made before ask loads."""
import atexit
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BIN = HERE.parent / "bin"
STUB = HERE / "gh_bug_stub.py"
T = tempfile.mkdtemp(prefix="bug-writer-")
atexit.register(shutil.rmtree, T, True)
CFG = Path(T) / "config"
(CFG / "helm").mkdir(parents=True)
(CFG / "regatta").mkdir()
(CFG / "helm" / "logbook-repo").write_text("synthetic/logbook\n")
(CFG / "helm" / "mention").write_text("@sam\n")
os.environ.update({"REGATTA_CONFIG": str(CFG), "HOME": str(Path(T) / "home"), "ASK_GH_API": str(STUB), "ASK_GH_WRITE_GAP": "0",
                   "GH_STUB_STATE": str(Path(T) / "gh.json"), "GH_STUB_CALLS": str(Path(T) / "calls"),
                   "REGATTA_BUG_OUTBOX": str(Path(T) / "outbox"), "CLAUDE_REPOS_JSON": str(Path(T) / "none.json")})
for k in ("XDG_STATE_HOME", "GH_TOKEN", "GITHUB_TOKEN", "CLAUDE_UNATTENDED", "REGATTA_UNATTENDED"):
    os.environ.pop(k, None)
sys.path.insert(0, str(BIN))
from importlib.machinery import SourceFileLoader  # noqa: E402
from importlib.util import module_from_spec, spec_from_loader  # noqa: E402

_loader = SourceFileLoader("ask_under_test", str(BIN / "ask"))
ask = module_from_spec(spec_from_loader(_loader.name, _loader))
_loader.exec_module(ask)
ZW = "\u200b"


def state(**extra):
    st = {"repos": {"synthetic/logbook": {"private": True, "has_issues": True, "archived": False}}}
    st.update(extra)
    Path(os.environ["GH_STUB_STATE"]).write_text(json.dumps(st))
    Path(os.environ["GH_STUB_CALLS"]).write_text("")


def issues():
    return json.loads(Path(os.environ["GH_STUB_STATE"]).read_text())["repos"]["synthetic/logbook"]["issues"]


def calls():
    return [json.loads(l) for l in Path(os.environ["GH_STUB_CALLS"]).read_text().splitlines() if l.strip()]


class Quiet(unittest.TestCase):
    def test_breaks_every_mention(self):
        self.assertEqual(ask.quiet("@alex and @org/team, (@sam)"), "@%salex and @%sorg/team, (@%ssam)" % (ZW, ZW, ZW))

    def test_leaves_an_address_and_code(self):
        addr = "a" + "@" + "example.invalid"   # built from parts: the publish gate reads a written address as a real one
        self.assertEqual(ask.quiet("mail %s" % addr), "mail %s" % addr)

    def test_breaks_what_githubs_filter_reads(self):
        # GitHub's filter reads `(?:^|\W)@name`: a doubled `@` and a name after a code span page too (round 1)
        self.assertEqual(ask.quiet("cc @@y, `x`@z"), "cc @@%sy, `x`@%sz" % (ZW, ZW))

    def test_idempotent(self):
        self.assertEqual(ask.quiet(ask.quiet("@a @@b")), ask.quiet("@a @@b"))

    def test_none_is_empty(self):
        self.assertEqual(ask.quiet(None), "")


class IssueOpen(unittest.TestCase):
    def setUp(self):
        state()

    def test_quiet_road_has_no_lead_and_no_live_name(self):
        n, why = ask.issue_open("ping @alex", "from @org/team", labels=("bug",), mention=False)
        self.assertEqual((n, why), (1, None))
        it = issues()["1"]
        self.assertNotIn("@sam", it["body"])
        self.assertEqual(it["title"], "ping @%salex" % ZW)
        self.assertEqual(it["body"], "from @%sorg/team" % ZW)

    def test_the_stall_road_keeps_its_mention_and_text(self):
        ask.issue_open("stalled @x", "body @y", labels=("stall",))
        it = issues()["1"]
        self.assertTrue(it["body"].startswith("@sam\n\nbody @y"))
        self.assertEqual(it["title"], "stalled @x")

    def test_marker_in_the_body(self):
        ask.issue_open("t", "b", labels=("bug",), mention=False, op="bug-abc123")
        self.assertIn("<!-- regatta-op: bug-abc123 -->", issues()["1"]["body"])

    def test_a_bad_op_is_refused_before_any_call(self):
        n, why = ask.issue_open("t", "b", mention=False, op="Bad Op")
        self.assertIsNone(n)
        self.assertEqual(calls(), [])

    def test_another_destination(self):
        state(repos={"synthetic/logbook": {}, "synthetic/vault-log": {}})
        n, _ = ask.issue_open("t", "b", labels=("bug",), mention=False, repo="synthetic/vault-log")
        self.assertEqual(n, 1)
        self.assertEqual(calls()[0]["path"], "/repos/synthetic/vault-log/issues")

    def test_lost_reply_is_found_by_its_marker(self):
        state(lose_create=1)
        n, why = ask.issue_open("t", "b", labels=("bug",), mention=False, op="bug-lost1")
        self.assertEqual((n, why), (1, None))
        self.assertEqual(len(issues()), 1)
        self.assertEqual([c["method"] for c in calls()], ["POST", "GET"])

    def test_lost_reply_without_op_is_said(self):
        state(lose_create=1)
        n, why = ask.issue_open("t", "b", labels=("bug",), mention=False)
        self.assertIsNone(n)
        self.assertIn("api.github.com", why)

    def test_lost_reply_and_a_lookup_that_does_not_read(self):
        state(lose_create=1, fail_list=1)
        n, why = ask.issue_open("t", "b", labels=("bug",), mention=False, op="bug-lost2")
        self.assertIsNone(n)
        self.assertIn("the lookup did not read", why)


class Pages(unittest.TestCase):
    def seed(self, n, marked):
        st = {"repos": {"synthetic/logbook": {"issues": {}}}}
        iss = st["repos"]["synthetic/logbook"]["issues"]
        for i in range(1, n + 1):
            iss[str(i)] = {"number": i, "title": "x %d" % i, "body": ask.OP_MARK % "bug-old" if i == marked else "",
                           "state": "closed", "labels": ["bug"], "created_at": "2026-11-20T00:00:00Z",
                           "updated_at": "2026-11-20T00:00:00Z", "comments": []}
        Path(os.environ["GH_STUB_STATE"]).write_text(json.dumps(st))
        Path(os.environ["GH_STUB_CALLS"]).write_text("")

    def test_every_page_is_read(self):
        self.seed(250, 1)
        self.assertEqual(ask.issue_by_op("synthetic/logbook", "bug-old"), (1, None))
        self.assertEqual(len(calls()), 3)

    def test_absent_after_every_page(self):
        self.seed(120, 0)
        self.assertEqual(ask.issue_by_op("synthetic/logbook", "bug-old"), (None, None))

    def test_past_the_page_cap_is_inconclusive_not_absent(self):
        self.seed(250, 0)
        rows, why = ask.issue_pages("synthetic/logbook", "state=all", pages=2)
        self.assertIsNone(rows)
        self.assertIn("over 2 pages", why)

    def test_since_bounds_the_read(self):
        self.seed(5, 3)
        self.assertEqual(ask.issue_by_op("synthetic/logbook", "bug-old", since="2026-11-21T00:00:00Z"), (None, None))
        self.assertIn("since=2026-11-21T00:00:00Z", calls()[0]["path"])


class Comment(unittest.TestCase):
    def test_post_then_patch_quietly(self):
        state()
        ask.issue_open("t", "b", labels=("bug",), mention=False)
        cid, why = ask.issue_comment("synthetic/logbook", 1, "one @alex")
        self.assertIsNone(why)
        cid2, _ = ask.issue_comment("synthetic/logbook", 1, "two @alex", comment_id=cid)
        self.assertEqual(cid2, cid)
        c = issues()["1"]["comments"]
        self.assertEqual([x["body"] for x in c], ["two @%salex" % ZW])
        self.assertEqual(calls()[-1]["path"], "/repos/synthetic/logbook/issues/comments/%d" % cid)


    def test_a_404_edit_still_listed_is_said_not_looped(self):
        state(patch_404=99)
        ask.issue_open("t", "b", labels=("bug",), mention=False)
        cid, _ = ask.issue_comment("synthetic/logbook", 1, "one", op="cm-loop1")
        n0 = len(calls())
        got, why = ask.issue_comment("synthetic/logbook", 1, "two", comment_id=cid, op="cm-loop1")
        self.assertIsNone(got)
        self.assertIn("cannot be edited", why)
        self.assertLessEqual(len(calls()) - n0, 3)   # PATCH, the lookup, never another round

    def test_a_404_edit_whose_marker_is_on_another_comment_edits_that_one(self):
        op = "cm-abcdef0123456789abcd"   # the build review's fix round: a stale id, the marker on a live comment
        at = "2026-11-25T00:00:00Z"
        state()
        st = json.loads(Path(os.environ["GH_STUB_STATE"]).read_text())
        st["repos"]["synthetic/logbook"]["issues"] = {"1": {
            "number": 1, "title": "x [k]", "body": "b", "state": "open", "labels": ["bug"], "created_at": at,
            "updated_at": at, "comments": [{"id": 102, "body": "old list\n\n" + ask.OP_MARK % op, "created_at": at}]}}
        Path(os.environ["GH_STUB_STATE"]).write_text(json.dumps(st))
        got, why = ask.issue_comment("synthetic/logbook", 1, "new list", comment_id=101, op=op)
        self.assertEqual((got, why), (102, None))
        self.assertTrue(issues()["1"]["comments"][0]["body"].startswith("new list"))
        self.assertEqual([c["path"] for c in calls() if c["method"] == "PATCH"][-1],
                         "/repos/synthetic/logbook/issues/comments/102")


class Marker(unittest.TestCase):
    def test_a_quoted_marker_is_no_operation(self):
        state()
        ask.issue_open("a", "first", labels=("bug",), mention=False, op="bug-aaaa1")
        quoted = "evidence: the raw body read\n%s\nend" % (ask.OP_MARK % "bug-aaaa1")
        ask.issue_open("b", quoted, labels=("bug",), mention=False, op="bug-bbbb1")
        self.assertEqual(ask.issue_by_op("synthetic/logbook", "bug-aaaa1"), (1, None))
        self.assertEqual(ask.issue_by_op("synthetic/logbook", "bug-bbbb1"), (2, None))
        self.assertNotIn(ask.OP_MARK % "bug-aaaa1", issues()["2"]["body"])

    def test_a_person_s_edit_below_the_marker_keeps_it_found(self):
        state()
        ask.issue_open("d", "first", labels=("bug",), mention=False, op="bug-dddd1")
        st = json.loads(Path(os.environ["GH_STUB_STATE"]).read_text())
        st["repos"]["synthetic/logbook"]["issues"]["1"]["body"] += "\n\nOwner: seen on the laptop too."
        Path(os.environ["GH_STUB_STATE"]).write_text(json.dumps(st))
        self.assertEqual(ask.issue_by_op("synthetic/logbook", "bug-dddd1"), (1, None))

    def test_a_marker_quoted_last_without_an_op_is_broken(self):
        state()
        ask.issue_open("c", "tail\n" + ask.OP_MARK % "bug-cccc1", labels=("bug",), mention=False)
        self.assertEqual(ask.issue_by_op("synthetic/logbook", "bug-cccc1"), (None, None))


class Outbox(unittest.TestCase):
    def test_put_list_done(self):
        p = ask.outbox_put({"op": "bug-o1", "at": 2})
        ask.outbox_put({"op": "bug-o0", "at": 1})
        self.assertTrue(str(p).startswith(os.environ["REGATTA_BUG_OUTBOX"]))
        self.assertEqual([e["op"] for _p, e in ask.outbox_entries()], ["bug-o0", "bug-o1"])
        ask.outbox_done("bug-o0")
        ask.outbox_done("bug-o1")
        self.assertEqual(ask.outbox_entries(), [])

    def test_no_op_is_refused(self):
        with self.assertRaises(OSError):
            ask.outbox_put({"op": "../x"})

    def test_the_default_folder_is_outside_every_repo(self):
        saved = os.environ.pop("REGATTA_BUG_OUTBOX")
        try:
            self.assertEqual(ask.bug_outbox(), Path(os.environ["HOME"]) / ".local" / "state" / "regatta" / "bug-outbox")
        finally:
            os.environ["REGATTA_BUG_OUTBOX"] = saved

    def test_the_poll_drains_nothing_when_empty(self):
        self.assertIsNone(ask.poll_bug_outbox(10 ** 10))

    def test_the_poll_says_a_stopped_drain_by_its_error(self):
        # the build review's fix round: a drain that printed progress, then stopped, was logged as that progress
        stand = Path(T) / "todo-md-stopped"
        stand.write_text("import sys\nprint('todo-md drain: bug-x filed as #3')\n"
                         "sys.stderr.write('todo-md: stopped on PermissionError\\n')\nsys.exit(4)\n")
        ask.outbox_put({"op": "bug-0123456789abcdef0123", "kind": "bug"})
        real = ask.helmlib._common

        class Core:
            @staticmethod
            def tool(name):
                return str(stand)
        try:
            ask.helmlib._common = lambda: Core
            line = ask.poll_bug_outbox(10 ** 10)
        finally:
            ask.helmlib._common = real
            ask.outbox_done("bug-0123456789abcdef0123")
        self.assertEqual(line, "ask poll: bug outbox: todo-md drain exit 4: todo-md: stopped on PermissionError")


class Stub(unittest.TestCase):
    def test_refuses_what_gh_would(self):
        state()
        env = dict(os.environ)
        for args, body in ((["api", "-X", "GET", "/repos/synthetic/logbook", "--input", "-"], ""),
                           (["api", "--method", "GET", "/repos/synthetic/logbook", "--input", "-"], '{"a": 1}'),
                           (["api", "--method", "POST", "/repos/synthetic/logbook/issues", "--input", "-"], '{"title": "t", "x": 1}'),
                           (["api", "--method", "GET", "/repos/synthetic/other", "--input", "-"], "")):
            r = subprocess.run([sys.executable, str(STUB)] + args, input=body, capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 1, args)



class Pace(unittest.TestCase):
    """settled.md: "one create a second" (the finish review, 2026-11-27): writes are paced, reads are not."""
    def test_writes_keep_their_gap(self):
        import time
        os.environ["ASK_GH_WRITE_GAP"] = "0.4"
        try:
            ask._LAST_WRITE[0] = 0.0
            t0 = time.monotonic()
            for _ in range(3):
                ask.write_pace()
            self.assertGreaterEqual(time.monotonic() - t0, 0.75)
            os.environ["ASK_GH_WRITE_GAP"] = "nonsense"
            ask._LAST_WRITE[0] = time.monotonic()
            t1 = time.monotonic()
            ask.write_pace()
            self.assertGreaterEqual(time.monotonic() - t1, 0.9)   # a gap that does not read keeps the second
        finally:
            os.environ["ASK_GH_WRITE_GAP"] = "0"

    def test_gh_api_paces_writes_only(self):
        seen = []
        real = ask.write_pace
        ask.write_pace = lambda: seen.append(1)
        try:
            state()
            ask.gh_api("GET", "/repos/synthetic/logbook")
            ask.gh_api("POST", "/repos/synthetic/logbook/issues", {"title": "t", "body": "b", "labels": ["bug"]})
        finally:
            ask.write_pace = real
        self.assertEqual(len(seen), 1)


class ClassMentions(unittest.TestCase):
    """S22 (R18): only the owner's classes (and unclassed titles, override/deadman/contact, or an unreadable table) mention."""
    def test_unreadable_class_module_path_keeps_mention(self):
        for method, error in (("resolve", RuntimeError("link loop")),
                              ("is_file", PermissionError("class module unread"))):
            with self.subTest(method=method), \
                    patch.object(ask.helmlib, "peer", return_value=str(BIN / "ops")), \
                    patch.object(ask.Path, method, side_effect=error):
                self.assertTrue(ask.class_mentions("stall on h1: demo · S1 gone"))

    def test_machine_class_files_and_notes_silent_without_live_mentions(self):
        state()
        for title in ("stall on h1: @alice · S1 run died",
                      "stall on h1: demo · S5 launch stopped at G1r",
                      "Queue: fleet:demo--fix ended (queue-ended)"):
            n, why = ask.issue_open(title, "Failed for @bob on h1.", labels=("stall",))
            self.assertIsNone(why)
            it = issues()[str(n)]
            self.assertFalse(it["body"].startswith("@sam"))
            self.assertNotIn("@bob", it["body"])
            self.assertIn("@" + ZW + "bob", it["body"])
            self.assertNotIn("@alice", it["title"])
        n1, opened1, why1 = ask.issue_note("Queue: fleet:demo--note parked (queue-parked)",
                                           "Body for @bob", "First @bob", labels=("stall",))
        n2, opened2, why2 = ask.issue_note("Queue: fleet:demo--note parked (queue-parked)",
                                           "Body for @bob", "Again @carol", labels=("stall",))
        self.assertEqual((n1, opened1, why1, n2, opened2, why2), (4, True, None, 4, False, None))
        it4 = issues()["4"]
        self.assertFalse(it4["body"].startswith("@sam"))
        self.assertEqual(it4["comments"][0]["body"], "Again @" + ZW + "carol")
        sent = []
        real_api = ask.gh_api
        try:
            ask.gh_api = lambda m, p, b=None: (sent.append((m, p, b)), (200, {}, None))[1]
            self.assertEqual(ask.issue_state(4, "closed", "Cleared by @dave."), (True, None))
        finally:
            ask.gh_api = real_api
        self.assertEqual(sent[0][2], {"body": "Cleared by @" + ZW + "dave."})

    def test_owner_unclassed_override_and_unreadable_table_keep_lead_mention(self):
        state()
        for title, labels in (("stall on h1: demo · S6 waits on you", ("stall",)),
                              ("stall on h1: demo · S5 launch stopped at G1", ("stall",)),
                              ("stall on h1: S1 in a guarded repo", ("stall",)),
                              ("r1/q1 on h1: docs/d.md#D1 unanswered", ("stall",)),
                              ("Checkout stale: demo on h1: diverged [abc]", ("stall",)),
                              ("stall on h1: demo · S1 override", ("override",))):
            n, why = ask.issue_open(title, "Needs look.", labels=labels)
            self.assertIsNone(why, title)
            it = issues()[str(n)]
            self.assertTrue(it["body"].startswith("@sam\n\n"), (title, it["body"]))
        real = ask._issue_classes
        try:
            ask._issue_classes = lambda: None
            n, why = ask.issue_open("stall on h1: demo · S1 table missing", "Fallback.", labels=("stall",))
        finally:
            ask._issue_classes = real
        self.assertIsNone(why)
        self.assertTrue(issues()[str(n)]["body"].startswith("@sam\n\n"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
