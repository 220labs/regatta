"""S1 guard tests for board and page answers after landing, using scratch Git origins and stand-ins."""
import atexit
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
BOX = tempfile.TemporaryDirectory(prefix="landed-answers-")
atexit.register(BOX.cleanup)
T = Path(BOX.name)
for name in list(os.environ):
    if name.startswith(("DISPATCH_", "GIT_", "CLAUDE_", "LOOKOUT_", "MEMO_", "ASK_", "PLAN_", "STALLS_", "LANDED_")):
        os.environ.pop(name)
os.environ.update(HOME=str(T / "user"), REGATTA_CONFIG=str(T / "config"),
                  REGATTA_HOME=str(ROOT), MEMO_STATE_DIR=str(T / "state"), MEMO_SHEEP_STATE=str(T / "sheep"),
                  PLAN_CACHE_DIR=str(T / "board"), ASK_CACHE_DIR=str(T / "asks"),
                  LANDED_NO_GH="1", PLAN_NO_GH="1", GIT_CONFIG_GLOBAL=str(T / "gitconfig"),
                  GIT_CONFIG_NOSYSTEM="1", GIT_TEMPLATE_DIR=str(T / "template"))
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_landed_answers.py")
for directory in ("user", "config/regatta", "template", "state", "sheep"):
    (T / directory).mkdir(parents=True, exist_ok=True)
(T / "config/home").write_text(str(ROOT) + "\n")
(T / "config/regatta/owner").write_text("Sam\n")
(T / "config/regatta/guarded").write_text("transcripts\n")
(T / "gitconfig").write_text("[user]\n name = t\n email = t@t\n[init]\n defaultBranch = main\n"
                             "[core]\n hooksPath = /dev/null\n[maintenance]\n auto = false\n[gc]\n auto = 0\n")
sys.path.insert(0, str(ROOT / "modules/helm/bin"))
import helm_render as h  # noqa: E402


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    sys.modules[name] = module
    loader.exec_module(module)
    return module


k = load("landed_answers_keel", ROOT / "modules/keel/bin/keel")
a = load("landed_answers_ask", ROOT / "modules/helm/bin/ask")
k._ANSWER_ASK[:] = [a]
REAL_PINS = k.pins

MEMO = """# A route

- **D1 — Which route?**
  - A — First
  - B — Second

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:
"""


class LandedAnswersS1(unittest.TestCase):
    def setUp(self):
        self.box = T / self._testMethodName
        self.top, self.origin = self.box / "demo", self.box / "origin.git"
        self.top.mkdir(parents=True)
        self.branch, self.rel = "claude/test/route", "docs/route.md"
        self.key = "demo@%s:%s" % (self.branch, self.rel)
        self.cmd("init", "--bare", "-q", str(self.origin))
        self.g("init", "-q")
        self.g("remote", "add", "origin", str(self.origin))
        (self.top / "base").write_text("base\n")
        self.g("add", ".")
        self.g("commit", "-qm", "base")
        self.g("push", "-qu", "origin", "main")
        self.g("checkout", "-qb", self.branch)
        (self.top / "docs").mkdir()
        (self.top / self.rel).write_text(MEMO)
        self.g("add", ".")
        self.g("commit", "-qm", "question")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-qu", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.prs = self.box / "prs.json"
        self.prs.write_text("{}")
        self.env = mock.patch.dict(os.environ, {"LANDED_PRS": str(self.prs)})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.pin = {"repo_path": str(self.top), "space": "scratch-page", "saves": [
            {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]}
        a._LANDED.clear()
        self.state = {"receipts": {}, "drained": {}}
        self.patches = [mock.patch.object(h, "_keel", return_value=k), mock.patch.object(h, "_ask_mod", return_value=a),
                        mock.patch.object(a, "memo", return_value=k), mock.patch.object(a, "branch_run_going", return_value=None),
                        mock.patch.object(k, "pins", return_value={self.key: self.pin}),
                        mock.patch.object(h.helmlib, "repo_tops", return_value={"demo": [self.top]}),
                        mock.patch.object(h.helmlib, "guard_unread", return_value=False),
                        mock.patch.object(h.helmlib, "board_strips", return_value=False)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.fields = h.helmlib.doc_decisions(k, MEMO, {"D1"})[1]
        self.envelope = {"v": 1, "id": "answer-1", "kind": "answer", "key": self.key + "#D1",
                         "hash": self.fields["D1"]["hash"], "text": "B", "at": 1700000000}
        self.rows = [(self.envelope, True, "Sam", "demo", self.branch, self.rel, "D1")]
        self.event = {"doc": self.key, "id": "save:scratch-page:1", "kind": "save", "items": ["D1"],
                      "skip": None, "sessions": [], "top": self.top, "branch": self.branch,
                      "rel": self.rel, "space": "scratch-page", "seqs": [1], "view": None}

    def cmd(self, *args, top=None):
        prefix = ["git", "-C", str(top)] if top else ["git"]
        return subprocess.check_output(prefix + list(args), text=True, stderr=subprocess.STDOUT).strip()

    def g(self, *args):
        return self.cmd(*args, top=self.top)

    def landed(self, main_text=MEMO, main_branch="main", drop=False):
        self.g("checkout", "-q", main_branch)
        if main_text is None:
            (self.top / self.rel).unlink(missing_ok=True)
        else:
            (self.top / "docs").mkdir(exist_ok=True)
            (self.top / self.rel).write_text(main_text)
        self.g("add", "-A")
        self.g("commit", "-qm", "landed")
        self.g("push", "-q", "origin", main_branch)
        if drop:
            self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        else:
            self.prs.write_text(json.dumps({self.branch: [{"state": "closed",
                                "merged_at": "2099-01-01T00:00:00Z", "head": {"ref": self.branch, "sha": self.head},
                                "base": {"ref": main_branch}}]}))
        a._LANDED.clear()

    def board(self, deadline=None):
        with mock.patch.object(k, "Mcp", side_effect=AssertionError("no live board or page")):
            h._drain_doc_saves(self.key, self.rows, self.state, time.time(), deadline=deadline)

    def assert_held(self, phrase):
        before = self.g("rev-parse", self.branch)
        origin_before = self.cmd("--git-dir", str(self.origin), "for-each-ref", "--format=%(refname) %(objectname)")
        self.board()
        rec = self.state["receipts"]["answer-1"]
        self.assertEqual(rec["state"], "retry")
        self.assertIn(phrase, rec["why"])
        self.assertNotIn("answer-1", self.state["drained"])
        self.assertEqual(self.g("rev-parse", self.branch), before)
        self.assertEqual(self.cmd("--git-dir", str(self.origin), "for-each-ref", "--format=%(refname) %(objectname)"),
                         origin_before)
        with mock.patch.object(h, "read_board_state", return_value=self.state):
            cards = h.answer_wait_cards()
        self.assertEqual(len(cards), 1)
        self.assertIn(phrase, cards[0]["title"])
        with self.assertRaises(k.AnswerGuardStop) as cm:
            k.plumb_where(self.key)
        self.assertIn(phrase, str(cm.exception))
        outcomes = []
        with mock.patch.object(k, "page_saves_outcome", side_effect=lambda *args: outcomes.append(args)), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row = k.lookout_act(self.event, "test-host", [], False)
        self.assertEqual(row["action"], k.GATED)
        self.assertTrue(row["answer_retry"])
        self.assertIn(phrase, row["card"])
        self.assertNotIn("no live session for", row["card"])
        self.assertEqual(len(outcomes), 1)
        self.assertTrue(outcomes[0][1].startswith("not taken in: "))
        self.assertEqual(self.pin["saves"][0]["data"]["items"]["D1"], "B")

    def test_merged_open_item_refuses_visibly_on_both_surfaces_and_keeps_words(self):
        self.landed()
        self.assert_held("main needs a PR")
        self.assertNotIn("still open", self.state["receipts"]["answer-1"]["why"])
        # Session write pull is also guarded before mutation, while preview is left alone.
        self.g("checkout", "-q", self.branch)
        before = self.g("rev-parse", "HEAD")
        with mock.patch.object(k, "Mcp", side_effect=AssertionError("no room call before guard")), \
                self.assertRaisesRegex(k.AnswerGuardStop, "main needs a PR"):
            k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
        self.assertEqual(self.g("rev-parse", "HEAD"), before)
        class PreviewRoom:
            def __init__(self, *args, **kwargs): pass
        with mock.patch.object(k, "Mcp", PreviewRoom), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "drain_saves", return_value=[]):
            rc = k.sheep_pull(str(self.top / self.rel), write=False, plumb=False)
        self.assertEqual(rc, 0)
        self.assertEqual(self.g("rev-parse", "HEAD"), before)

    def test_held_worktree_on_landed_branch_never_hands_off(self):
        self.landed()
        wt = self.box / "wt"
        self.g("worktree", "add", "-q", str(wt), self.branch)
        with mock.patch.object(k, "holder", return_value={"session": "sess-1"}), \
                mock.patch.object(k, "held_by", return_value="held by sess-1"), \
                mock.patch.object(h, "_drain_held_worktree", side_effect=AssertionError("must not hand off")):
            self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "retry")
        self.assertNotIn("answer-1", self.state["drained"])
        with mock.patch.object(k, "held_by", side_effect=AssertionError("guard runs before holder check")), \
                self.assertRaisesRegex(k.AnswerGuardStop, "main needs a PR"):
            k.plumb_where(self.key)

    def test_verdict_changing_between_board_guard_and_plumb_guard_writes_retry_never_refused(self):
        wt = self.box / "wt"
        self.g("worktree", "add", "-q", str(wt), self.branch)
        for refusal in (("This branch has landed; main needs a PR; saved words wait for retry", False),
                        ("cannot tell whether this branch has landed (origin unreadable); saved words wait for retry", False)):
            self.state = {"receipts": {}, "drained": {}}
            with mock.patch.object(k, "landed_answer_refusal", side_effect=[None, refusal]), \
                    mock.patch.object(k, "holder", return_value={"session": "sess-1"}), \
                    mock.patch.object(h, "_drain_held_worktree", side_effect=AssertionError("must not hand off")):
                self.board()
            rec = self.state["receipts"]["answer-1"]
            self.assertEqual(rec["state"], "retry")
            self.assertTrue(rec["answer_retry"])
            self.assertIn(refusal[0], rec["why"])
            self.assertNotIn("answer-1", self.state["drained"])

    def test_stale_main_and_listener_cache_do_not_accept_landed_answer(self):
        base = self.g("rev-parse", "main")
        self.landed()
        self.prs.write_text("{}")
        self.g("update-ref", "refs/remotes/origin/main", base)
        a._LANDED[(str(self.top), self.branch, True)] = (time.time(), "waiting", "before landing")
        self.assert_held("main needs a PR")

    def test_page_already_routed_to_main_refuses_and_throttles_repeat_outcomes(self):
        self.landed()
        ev = dict(self.event, doc="demo@main:" + self.rel, branch="main")
        outcomes = []
        with mock.patch.object(k, "page_saves_outcome", side_effect=lambda *args: outcomes.append(args)), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row1 = k.lookout_act(ev, "test-host", [], False)
        self.assertEqual(row1["action"], k.GATED)
        self.assertTrue(row1["answer_retry"])
        self.assertIn("main; this answer intake needs a PR", row1["card"])
        self.assertEqual(len(outcomes), 1)
        # Same reason on next pass does not spam page_saves_outcome; daily retry does.
        recent = dict(row1, ts=k.now_ts() - 60)
        with mock.patch.object(k, "page_saves_outcome", side_effect=lambda *args: outcomes.append(args)), \
                mock.patch.object(k, "pass_rows", return_value=[recent]):
            k.lookout_act(ev, "test-host", [], False)
        self.assertEqual(len(outcomes), 1)
        old = dict(row1, ts=k.now_ts() - k.GATED_RELOG - 60)
        with mock.patch.object(k, "page_saves_outcome", side_effect=lambda *args: outcomes.append(args)), \
                mock.patch.object(k, "pass_rows", return_value=[old]):
            k.lookout_act(ev, "test-host", [], False)
        self.assertEqual(len(outcomes), 2)

    def test_waiting_save_card_survives_merged_pr_and_deleted_refs_in_card_open_and_lookout_cards(self):
        self.landed(drop=True)
        self.g("branch", "-D", self.branch)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        save_row = {"doc": self.key, "id": "save:scratch-page:1", "event": "save", "items": ["D1"],
                    "action": k.GATED, "answer_retry": True, "ts": time.time(),
                    "card": "%s D1 — the branch is absent from origin; saved words wait for retry" % self.key}
        plain_row = {"doc": self.key, "id": "answer:1", "event": "answer", "items": ["D1"],
                     "action": "card", "ts": time.time(), "card": "ordinary card"}
        self.assertTrue(k.card_open(save_row, {"demo": self.top}))
        self.assertFalse(k.card_open(plain_row, {"demo": self.top}))
        # Also verify Helm's lookout_cards keeps the waiting Save card when PR is merged and both refs are gone.
        keel_stub = self.box / "keel-status.py"
        keel_stub.write_text("import json\nprint(json.dumps(%r))\n" % {"armed": True, "cards": [save_row, plain_row]})
        with mock.patch.dict(os.environ, {"PLAN_KEEL": str(keel_stub)}), \
                mock.patch.object(h, "peer_lookout_rows", return_value={}), \
                mock.patch.object(h.helmlib, "branch_ended", return_value=True), \
                mock.patch.object(h, "ask_links", return_value=(None, None)), \
                mock.patch.object(h, "ask_page_from", return_value=None):
            cards = h.lookout_cards(states=[])
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["doc"], self.key)
        self.assertIn("absent from origin", cards[0]["evidence"])

    def test_deletion_and_movement_during_plumb_fetch_retain_answer(self):
        before = self.g("rev-parse", self.branch)
        with mock.patch.object(k, "landed_answer_refusal", return_value=None), \
                mock.patch.object(k, "fetch", return_value="branch disappeared"), \
                self.assertRaisesRegex(k.AnswerGuardStop, "absent from origin"):
            k.plumb_where(self.key)
        self.assertEqual(self.g("rev-parse", self.branch), before)
        self.assertEqual(self.pin["saves"][0]["data"]["items"]["D1"], "B")
        # Branch moves during plumb_where's second fetch and lands: recheck refuses before advancing!
        real_fetch = k.fetch
        pushed = [False]
        def move_on_second_fetch(top, branch, **kwargs):
            res = real_fetch(top, branch, **kwargs)
            if branch == self.branch and not pushed[0]:
                pushed[0] = True
                # Advance origin branch so o != before_o triggers recheck.
                clone = self.box / "peer"
                self.cmd("clone", "-q", str(self.origin), str(clone))
                self.cmd("checkout", "-q", self.branch, top=clone)
                (clone / "extra").write_text("extra\n")
                self.cmd("add", ".", top=clone)
                self.cmd("commit", "-qm", "moved", top=clone)
                self.cmd("push", "-q", "origin", self.branch, top=clone)
                return real_fetch(top, branch, **kwargs)
            return res
        with mock.patch.object(k, "landed_answer_refusal",
                               side_effect=[None, ("This branch has landed; main needs a PR; saved words wait for retry", False)]) as guard, \
                mock.patch.object(k, "fetch", side_effect=move_on_second_fetch), \
                self.assertRaisesRegex(k.AnswerGuardStop, "main needs a PR"):
            k.plumb_where(self.key)
        self.assertEqual(guard.call_count, 2)
        self.assertEqual(self.g("rev-parse", self.branch), before)

    def test_delivered_answer_recovers_before_refusal_and_siblings_retry(self):
        self.board()
        delivered = self.state["receipts"]["answer-1"]["sha"]
        self.head = self.g("rev-parse", self.branch)
        self.landed(self.g("show", self.branch + ":" + self.rel))
        self.state = {"receipts": {}, "drained": {}}
        with mock.patch.object(k, "landed_answer_refusal", side_effect=AssertionError("already delivered")):
            self.board()
        self.assertEqual((self.state["receipts"]["answer-1"]["state"], self.state["receipts"]["answer-1"]["sha"]),
                         ("pushed", delivered))
        self.assertIn("answer-1", self.state["drained"])
        # Mixed batch: delivered settles, new sibling writes retry.
        self.state = {"receipts": {}, "drained": {}}
        other = dict(self.envelope, id="answer-2", text="A")
        self.rows.append((other, True, "Sam", "demo", self.branch, self.rel, "D1"))
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "pushed")
        self.assertEqual(self.state["receipts"]["answer-2"]["state"], "retry")
        self.assertEqual(set(self.state["drained"]), {"answer-1"})

    def test_ambiguous_brief_is_held_until_s4(self):
        self.landed()
        self.g("checkout", "-q", self.branch)
        brief = self.top / "docs/handoff/2026-12-26-next.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Next\n\nBuild next.\n")
        self.g("add", ".")
        self.g("commit", "-qm", "brief only")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.assert_held("cannot tell whether this branch has landed")

    def test_configured_trunk_and_missing_base(self):
        self.g("branch", "-m", "main", "trunk")
        (self.top / ".claude").mkdir()
        (self.top / ".claude/workflow.json").write_text('{"main":"trunk"}')
        self.g("add", ".claude/workflow.json")
        self.g("commit", "-qm", "trunk")
        self.g("push", "-q", "origin", "trunk")
        self.cmd("--git-dir", str(self.origin), "symbolic-ref", "HEAD", "refs/heads/trunk")
        self.g("push", "-q", "origin", ":main")
        self.g("update-ref", "-d", "refs/remotes/origin/main")
        self.g("checkout", "-q", self.branch)
        (self.top / ".claude").mkdir(exist_ok=True)
        (self.top / ".claude/workflow.json").write_text('{"main":"trunk"}')
        self.g("add", ".claude/workflow.json")
        self.g("commit", "-qm", "branch trunk")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "trunk")
        # Live branch uses trunk (not main) and succeeds.
        real_fetch = k.fetch
        with mock.patch.object(k, "fetch", wraps=real_fetch) as fetched:
            self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]))
        self.assertIn("trunk", [c.args[1] for c in fetched.call_args_list])
        self.assertNotIn("main", [c.args[1] for c in fetched.call_args_list])
        # Landed on trunk refuses with trunk needs a PR.
        self.landed(main_branch="trunk")
        self.assert_held("trunk needs a PR")
        # Missing base on origin holds with unread proof.
        self.cmd("--git-dir", str(self.origin), "symbolic-ref", "HEAD", "refs/heads/" + self.branch)
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/trunk")
        self.g("update-ref", "-d", "refs/remotes/origin/trunk")
        self.assert_held("cannot tell whether this branch has landed")

    def test_temporary_failure_preserves_prior_specific_reason_without_nesting(self):
        self.landed()
        self.board()
        first = self.state["receipts"]["answer-1"]["why"]
        self.assertIn("main needs a PR", first)
        with mock.patch.object(k, "fetch", side_effect=k.Stop("network down")):
            self.board()
            second = self.state["receipts"]["answer-1"]["why"]
            self.board()
            third = self.state["receipts"]["answer-1"]["why"]
        self.assertIn("branch fetch failed", second)
        self.assertIn("main needs a PR", second)
        self.assertEqual(second, third)
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["why"], first)

    def test_configured_ssh_transport_preserved_and_prompts_suppressed(self):
        log = self.box / "ssh.log"
        ssh_stub = self.box / "custom-ssh.sh"
        ssh_stub.write_text("#!/bin/sh\n"
                            "printf 'prompt=%%s ask=%%s sshask=%%s gcm=%%s cmd=%%s\\n' "
                            "\"$GIT_TERMINAL_PROMPT\" \"$GIT_ASKPASS\" \"$SSH_ASKPASS\" \"$GCM_INTERACTIVE\" \"$*\" >> %r\n"
                            "exit 1\n" % str(log))
        ssh_stub.chmod(ssh_stub.stat().st_mode | stat.S_IXUSR)
        self.g("config", "core.sshCommand", str(ssh_stub))
        self.g("remote", "set-url", "origin", "ssh://example.invalid/repo.git")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GIT_SSH_COMMAND", None)
            os.environ.pop("GIT_SSH", None)
            env_k = k._answer_git_env(self.top)
            env_a = a._noninteractive_git_env(self.top)
            self.assertNotIn("GIT_SSH_COMMAND", env_k)
            self.assertNotIn("GIT_SSH_COMMAND", env_a)
            self.assertEqual((env_k["GIT_TERMINAL_PROMPT"], env_k["GIT_ASKPASS"], env_k["SSH_ASKPASS"], env_k["GCM_INTERACTIVE"]),
                             ("0", "false", "false", "Never"))
            self.assertIsNone(a.origin_tips(self.top, ["refs/heads/" + self.branch], timeout=5))
            refusal = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertIsNotNone(refusal)
        self.assertIn("could not be read", refusal[0])
        lines = log.read_text().splitlines()
        self.assertGreaterEqual(len(lines), 2)
        for line in lines:
            self.assertIn("prompt=0 ask=false sshask=false gcm=Never", line)

    def test_stalled_missing_blob_is_bounded_and_distinguished_from_missing_path(self):
        self.landed()
        real_git = subprocess.check_output(["which", "git"], text=True).strip()
        stub_dir = self.box / "stub-bin"
        stub_dir.mkdir()
        git_stub = stub_dir / "git"
        # Stand-in git: stall only on `show <ref>:<rel>` (simulating a stalled partial-clone lazy fetch),
        # while forwarding every other subcommand (such as `reflog show`) to real git.
        git_stub.write_text("#!/bin/sh\n"
                            "prev=\"\"\n"
                            "for a in \"$@\"; do\n"
                            "  if [ \"$prev\" = show ]; then\n"
                            "    case \"$a\" in\n"
                            "      *:%s) exec sleep 20;;\n"
                            "    esac\n"
                            "  fi\n"
                            "  prev=\"$a\"\n"
                            "done\n"
                            "exec %r \"$@\"\n" % (self.rel, real_git))
        git_stub.chmod(git_stub.stat().st_mode | stat.S_IXUSR)
        old_tmo = k.GIT_TIMEOUT
        try:
            k.GIT_TIMEOUT = 1.0
            t0 = time.monotonic()
            with mock.patch.dict(os.environ, {"PATH": "%s:%s" % (stub_dir, os.environ.get("PATH", ""))}):
                refusal = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
            elapsed = time.monotonic() - t0
            self.assertLess(elapsed, 8.0)
            self.assertIsNotNone(refusal)
            self.assertIn("timed out", refusal[0])
            # Also bound plumb_where's blob read under a caller deadline.
            with mock.patch.dict(os.environ, {"PATH": "%s:%s" % (stub_dir, os.environ.get("PATH", ""))}), \
                    mock.patch.object(k, "landed_answer_refusal", return_value=None), \
                    self.assertRaisesRegex(k.AnswerGuardStop, "could not be read.*timed out"):
                k.plumb_where(self.key, deadline=time.time() + 2.0)
        finally:
            k.GIT_TIMEOUT = old_tmo
        # Genuinely missing path returns 'missing', not 'unread'.
        self.assertEqual(k._read_git_blob(self.top, self.branch, "docs/no-such-file.md", timeout=5), ("missing", ""))

    def test_local_only_repo_and_live_branch_succeed(self):
        # Live unmerged branch succeeds on board drain and plumb_where.
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "pushed")
        self.assertIn("answer-1", self.state["drained"])
        # Genuinely local-only repo (no origin remote) keeps its local path.
        local = self.box / "local"
        local.mkdir()
        self.cmd("init", "-q", top=local)
        (local / "base").write_text("base\n")
        self.cmd("add", ".", top=local)
        self.cmd("commit", "-qm", "base", top=local)
        self.cmd("checkout", "-qb", self.branch, top=local)
        (local / "docs").mkdir()
        (local / self.rel).write_text(MEMO)
        self.cmd("add", ".", top=local)
        self.cmd("commit", "-qm", "q", top=local)
        self.cmd("checkout", "-q", "main", top=local)
        self.assertIsNone(k.landed_answer_refusal(local, self.branch, self.rel, ["D1"]))
        local_state = {"receipts": {}, "drained": {}}
        with mock.patch.object(h.helmlib, "repo_tops", return_value={"demo": [local]}), \
                mock.patch.object(k, "pins", return_value={self.key: {"repo_path": str(local), "space": "sp", "saves": []}}):
            h._drain_doc_saves(self.key, self.rows, local_state, time.time())
        self.assertEqual(local_state["receipts"]["answer-1"]["state"], "committed")

    def test_branch_landed_fails_closed_on_origin_config_timeout_or_error(self):
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        v_ok, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=5)
        self.assertEqual(v_ok, "gone")
        v_zero, why_zero = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=0)
        self.assertEqual(v_zero, "unknown")
        self.assertIn("timed out", why_zero)
        bad = subprocess.CompletedProcess(["git"], 128, "", "bad config")
        real_run = subprocess.run
        def fail_cfg(cmd, *args, **kwargs):
            if "remote.origin.url" in cmd:
                return bad
            return real_run(cmd, *args, **kwargs)
        with mock.patch.object(a.subprocess, "run", side_effect=fail_cfg):
            v_err, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=5)
        self.assertEqual(v_err, "unknown")

    def test_answer_wait_cards_fail_closed_on_guard_unread_and_nested_guarded_checkout(self):
        self.landed()
        self.board()
        nested = self.box / "secret-parent" / "demo"
        nested.mkdir(parents=True)
        with mock.patch.object(h, "read_board_state", return_value=self.state), \
                mock.patch.object(h.helmlib, "guard_unread", return_value=True), \
                mock.patch.object(h.helmlib, "board_strips", return_value=True), \
                mock.patch.object(h.helmlib, "guarded", return_value=False), \
                mock.patch.object(h.helmlib, "repo_tops", return_value={"demo": [self.top]}):
            cards = h.answer_wait_cards()
        self.assertEqual((cards[0]["guarded"], cards[0]["fenced"]), (True, True))
        with mock.patch.object(h, "read_board_state", return_value=self.state), \
                mock.patch.object(h.helmlib, "guard_unread", return_value=False), \
                mock.patch.object(h.helmlib, "board_strips", return_value=True), \
                mock.patch.object(h.helmlib, "guarded", side_effect=lambda p: "secret-parent" in str(p)), \
                mock.patch.object(h.helmlib, "repo_tops", return_value={"demo": [nested]}):
            cards2 = h.answer_wait_cards()
        self.assertEqual((cards2[0]["guarded"], cards2[0]["fenced"]), (True, True))

    def test_write_retry_preserves_requeued_flag(self):
        self.state["receipts"]["answer-1"] = {"id": "answer-1", "state": "sent", "status": "sent", "requeued": True}
        with mock.patch.object(k, "fetch", side_effect=k.Stop("network down")):
            self.board()
        rec = self.state["receipts"]["answer-1"]
        self.assertEqual(rec["state"], "retry")
        self.assertTrue(rec.get("requeued"))

    def test_board_history_read_failure_returns_retry_for_plain_answers(self):
        real_run = subprocess.run
        def fail_log(cmd, *args, **kwargs):
            if "log" in cmd and "--grep=Board-Event:" in cmd:
                return subprocess.CompletedProcess(cmd, 128, "", "corrupt pack")
            return real_run(cmd, *args, **kwargs)
        with mock.patch.object(h.subprocess, "run", side_effect=fail_log):
            self.board()
        rec = self.state["receipts"]["answer-1"]
        self.assertEqual(rec["state"], "retry")
        self.assertIn("answer history could not be read", rec["why"])
        self.assertNotIn("answer-1", self.state["drained"])
        self.assertIsNone(h._board_events_on(self.top, self.branch, self.rel, complete=True, timeout=0))

    def test_sheep_pull_holds_approve_under_unread_proof_even_on_nonmutating_verdict(self):
        self.g("checkout", "-q", self.branch)
        ap_save = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                   "data": {"approve": True, "seal": k.seal(MEMO)}}
        self.pin["saves"] = [ap_save]
        calls = []
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, name, args):
                calls.append(name)
                return {"ok": True, "tabs": 0}
        with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "drain_saves", return_value=[]), \
                mock.patch.object(k, "landed_answer_refusal",
                                  return_value=("cannot tell whether this branch has landed (origin unreadable); saved words wait for retry", False)), \
                mock.patch.object(k, "update_pin", side_effect=AssertionError("must not clear pin")), \
                self.assertRaisesRegex(k.AnswerGuardStop, "cannot tell whether this branch has landed"):
            k.sheep_pull(self.key, write=True, plumb=True)
        self.assertEqual(calls, [])
        self.assertEqual(len(self.pin["saves"]), 1)

    def test_answer_reader_catches_missing_core_import_error(self):
        saved = list(k._ANSWER_ASK)
        k._ANSWER_ASK.clear()
        try:
            with mock.patch.object(k, "_common", side_effect=ImportError("keel: the regatta core is missing")):
                with self.assertRaisesRegex(k.AnswerGuardStop, "could not be loaded"):
                    k.answer_reader()
                refusal = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
            self.assertIsNotNone(refusal)
            self.assertIn("could not be loaded", refusal[0])
        finally:
            k._ANSWER_ASK[:] = saved

    def test_plumb_where_approves_under_refusal_bypasses_holder_and_reports_guard_stop_when_unlocal(self):
        self.landed()
        self.pin["saves"] = []
        wt = self.box / "wt"
        self.g("worktree", "add", "-q", str(wt), self.branch)
        with mock.patch.object(k, "held_by", side_effect=AssertionError("must not check holder under refusal")):
            loc = k.plumb_where(self.key, approves=True)
        self.assertIn("main needs a PR", loc["answer_refusal"])
        self.assertIsNone(loc["wt"])
        self.g("worktree", "remove", "--force", str(wt))
        self.g("branch", "-D", self.branch)
        with self.assertRaisesRegex(k.AnswerGuardStop, "main needs a PR"):
            k.plumb_where(self.key, approves=True)
        # With origin_tip=True (no local branch required), Approve-only inspection reads refs/remotes/origin/<branch>.
        loc_tip = k.plumb_where(self.key, origin_tip=True, approves=True)
        self.assertIn("main needs a PR", loc_tip["answer_refusal"])
        self.assertTrue(loc_tip["origin_only"])
        self.assertIsNone(loc_tip["wt"])

    def test_merged_and_deleted_branch_reports_landed_and_missing_main_stays_temporary(self):
        self.landed(drop=True)
        refusal = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertIsNotNone(refusal)
        self.assertIn("main needs a PR", refusal[0])
        # Missing origin/main on a deleted branch stays temporary so prior_why is preserved.
        self.cmd("--git-dir", str(self.origin), "symbolic-ref", "HEAD", "refs/heads/other")
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/main")
        self.g("update-ref", "-d", "refs/remotes/origin/main")
        temp_refusal = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertIsNotNone(temp_refusal)
        self.assertIn("cannot tell whether this branch has landed", temp_refusal[0])
        self.assertTrue(k._is_temp_answer_why(temp_refusal[0]))

    def test_strict_main_name_and_local_only_lookout_and_sheep_pull_guard_stop(self):
        # Torn workflow.json and absent landed.py fail closed on non-claude/* Save instead of seeding.
        (self.top / ".claude").mkdir()
        (self.top / ".claude/workflow.json").write_text("{broken")
        with self.assertRaises(ValueError):
            a.main_name(self.top, strict=True)
        trunk_ev = dict(self.event, doc="demo@trunk:" + self.rel, branch="trunk")
        with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            row = k.lookout_act(trunk_ev, "test-host", [], False)
        self.assertEqual(row["action"], k.GATED)
        self.assertTrue(row["answer_retry"])
        self.assertTrue(k._is_temp_answer_why(row["answer_why"]))
        (self.top / ".claude/workflow.json").unlink()
        with mock.patch.object(a.helmlib, "_landed_mod", return_value=None):
            with self.assertRaises(ValueError):
                a.main_name(self.top, strict=True)
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                row2 = k.lookout_act(trunk_ev, "test-host", [], False)
        self.assertEqual(row2["action"], k.GATED)
        self.assertTrue(row2["answer_retry"])
        # Local-only claude/* repo does not call answer_reader in lookout_act.
        local = self.box / "local-lk"
        local.mkdir()
        self.cmd("init", "-q", top=local)
        (local / "base").write_text("base\n")
        self.cmd("add", ".", top=local)
        self.cmd("commit", "-qm", "base", top=local)
        self.cmd("checkout", "-qb", self.branch, top=local)
        (local / "docs").mkdir()
        (local / self.rel).write_text(MEMO)
        self.cmd("add", ".", top=local)
        self.cmd("commit", "-qm", "q", top=local)
        local_ev = dict(self.event, top=local)
        with mock.patch.object(k, "answer_reader", side_effect=AssertionError("local-only must not require ask")), \
                mock.patch.object(k, "run_where", return_value=("none", None, None)), \
                mock.patch.object(k, "lookout_gone", return_value={"action": "card", "card": "ok"}):
            row3 = k.lookout_act(local_ev, "test-host", [], True)
        self.assertEqual(row3["action"], "card")
        # AnswerGuardStop from sheep_pull during lookout_act returns GATED without hailing or settling.
        live_rec = {"session_id": "sess-1234-abcd", "state": "idle", "branch": self.branch, "repo": str(self.top)}
        with mock.patch.object(k, "landed_answer_refusal", return_value=None), \
                mock.patch.object(k, "run_where", return_value=("here", "live", live_rec)), \
                mock.patch.object(k, "wait_lock", return_value=self.box / "no.lock"), \
                mock.patch.object(k, "left_origin", return_value=False), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                mock.patch.object(k, "sheep_pull", side_effect=k.AnswerGuardStop("This branch has landed; main needs a PR; saved words wait for retry")), \
                mock.patch.object(k, "hail_session", side_effect=AssertionError("must not hail")), \
                mock.patch.object(k, "page_saves_outcome"), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row4 = k.lookout_act(self.event, "test-host", [], False)
        self.assertEqual(row4["action"], k.GATED)
        self.assertTrue(row4["answer_retry"])
        self.assertIn("main needs a PR", row4["card"])

    def test_branch_landed_and_keel_helpers_track_remaining_budget(self):
        with mock.patch.object(a.helmlib, "dep_landed", side_effect=AssertionError("must not call dep_landed on 0 budget")), \
                mock.patch.object(a, "_noninteractive_git_env", side_effect=AssertionError("must not call git on 0 budget")), \
                mock.patch.object(a, "new_brief", side_effect=AssertionError("must not call new_brief on 0 budget")):
            v0, why0 = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=0)
        self.assertEqual(v0, "unknown")
        self.assertIn("timed out", why0)
        seen_tmo = []
        def slow_dep(*args, **kwargs):
            time.sleep(0.25)
            return ("waiting", "not on origin/main yet")
        real_tips = a.origin_tips
        def spy_tips(top, refs, timeout=30, deadline=None):
            seen_tmo.append(timeout)
            return real_tips(top, refs, timeout=timeout, deadline=deadline)
        with mock.patch.object(a.helmlib, "dep_landed", side_effect=slow_dep), \
                mock.patch.object(a, "origin_tips", side_effect=spy_tips):
            a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=0.6)
        self.assertEqual(len(seen_tmo), 1)
        self.assertLess(seen_tmo[0], 0.45)
        with mock.patch.object(k, "git", side_effect=AssertionError("must not call git when deadline expired")):
            env = k._answer_git_env(self.top, deadline=time.time() - 1.0)
            self.assertNotIn("GIT_SSH_COMMAND", env)
            self.assertEqual(k._read_git_blob(self.top, self.branch, self.rel, deadline=time.time() - 1.0)[0], "unread")
            self.assertFalse(k.unpublished_branch(self.top, self.branch, deadline=time.time() - 1.0))
        with mock.patch.object(k, "landed_answer_refusal", return_value=None), \
                mock.patch.object(k, "fetch", side_effect=AssertionError("must not fetch when deadline expired")), \
                self.assertRaisesRegex(k.AnswerGuardStop, "timed out"):
            k.plumb_where(self.key, deadline=time.time() - 1.0)

    def test_merged_and_deleted_branch_with_curated_brief_stays_landed_not_dispatched_again(self):
        self.g("checkout", "-q", self.branch)
        brief = self.top / "docs/handoff/2026-12-26-orig.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Orig\n\nBuild route.\n")
        self.g("add", ".")
        self.g("commit", "-qm", "seed brief")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        # /finish curates out the brief, merges docs/route.md onto main, and deletes origin/<branch>.
        self.landed(drop=True)
        # With stale unpruned tracking ref AND with pruned tracking ref + surviving local branch:
        for prune in (False, True):
            if prune:
                self.g("fetch", "-q", "--prune", "origin")
            v, why = a.branch_landed(self.top, self.branch, confirm=True, fresh=True)
            self.assertEqual(v, "landed", why)
            refusal = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
            self.assertIsNotNone(refusal)
            self.assertIn("main needs a PR", refusal[0])
            self.assertFalse(k._is_temp_answer_why(refusal[0]))

    def test_ssh_env_helpers_do_not_inject_default_on_config_timeout_or_error(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GIT_SSH_COMMAND", None)
            os.environ.pop("GIT_SSH", None)
            for rc in (124, 128):
                cp = subprocess.CompletedProcess(["git"], rc, "", "error")
                with mock.patch.object(k, "git", return_value=cp):
                    self.assertNotIn("GIT_SSH_COMMAND", k._answer_git_env(self.top))
                with mock.patch.object(a.subprocess, "run", return_value=cp):
                    self.assertNotIn("GIT_SSH_COMMAND", a._noninteractive_git_env(self.top))
            unset = subprocess.CompletedProcess(["git"], 1, "", "")
            with mock.patch.object(k, "git", return_value=unset):
                self.assertIn("BatchMode=yes", k._answer_git_env(self.top)["GIT_SSH_COMMAND"])
            with mock.patch.object(a.subprocess, "run", return_value=unset):
                self.assertIn("BatchMode=yes", a._noninteractive_git_env(self.top)["GIT_SSH_COMMAND"])

    def test_merged_retry_reason_survives_write_board_state_and_page_rungs(self):
        self.landed()
        root = self.box / "board-cache"
        root.mkdir()
        h.append_local_action(dict(self.envelope, road="board (signed)"), root)
        # Pass 1: landed refusal written through real act_drain + write_board_state.
        res1 = h.act_drain(root=root)
        self.assertIn("main needs a PR", res1["receipts"]["answer-1"]["why"])
        # Pass 2: long temporary failure (origin_tips returning None) merged and persisted via write_board_state/scrub.
        with mock.patch.object(a, "origin_tips", return_value=None):
            h.act_drain(root=root)
        persisted = h.read_board_state(root)
        why2 = persisted["receipts"]["answer-1"]["why"]
        self.assertIn("cannot tell whether this branch has landed", why2)
        self.assertIn("main needs a PR", why2)
        with mock.patch.object(h, "read_board_state", return_value=persisted):
            cards = h.answer_wait_cards()
        self.assertEqual(len(cards), 1)
        self.assertIn("main needs a PR", cards[0]["title"])
        # Page path: _lookout_answer_retry -> page_saves_outcome -> page-saves.jsonl -> helm_render.page_rungs.
        ps_file = k.state_dir() / k.PAGE_SAVES
        ps_file.unlink(missing_ok=True)
        now = time.time()
        k.page_saves_append([{"at": now, "space": "scratch-page", "seq": 1, "owner": True,
                              "keys": [self.key], "items": {"D1": "B"}}])
        with mock.patch.object(k, "pass_rows", return_value=[]):
            row1 = k.lookout_act(self.event, "test-host", [], False)
        with mock.patch.object(a, "origin_tips", return_value=None), \
                mock.patch.object(k, "pass_rows", return_value=[dict(row1, ts=now)]):
            k.lookout_act(self.event, "test-host", [], False)
        with mock.patch.object(h, "read_peer_page_saves", return_value={}):
            rungs = h.page_rungs()
        rung = rungs["page:%s#D1" % self.key]
        self.assertEqual(rung["state"], "held")
        self.assertIn("cannot tell whether this branch has landed", rung["why"])
        self.assertIn("main needs a PR", rung["why"])

    def test_sheep_pull_under_refusal_never_wakes_park_and_approve_ground_uses_trunk(self):
        # An empty page on a landed branch ends well, without calling update_pin or wake_answer_park.
        self.landed()
        self.pin["saves"] = []
        self.g("checkout", "-q", self.branch)
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "drain_saves", return_value=[]), \
                mock.patch.object(k, "update_pin", side_effect=AssertionError("must not mutate pin")), \
                mock.patch.object(k, "wake_answer_park", side_effect=AssertionError("must not wake park")), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(k.sheep_pull(str(self.top / self.rel), write=True, plumb=False), 0)
        self.assertIn("nothing on the page to take in", said.getvalue())
        self.assertNotIn("saved words wait", said.getvalue())
        self.assertEqual((self.top / self.rel).read_text(), MEMO)
        # Configured trunk repo: Approve-only Save on landed branch gets a landed receipt via trunk.
        self.g("checkout", "-q", "main")
        self.g("branch", "-m", "main", "trunk")
        (self.top / ".claude").mkdir(exist_ok=True)
        (self.top / ".claude/workflow.json").write_text('{"main":"trunk"}')
        self.g("add", ".claude/workflow.json")
        self.g("commit", "-qm", "trunk config")
        self.g("push", "-q", "origin", "trunk")
        self.cmd("--git-dir", str(self.origin), "symbolic-ref", "HEAD", "refs/heads/trunk")
        self.g("push", "-q", "origin", ":main")
        self.g("update-ref", "-d", "refs/remotes/origin/main")
        self.g("checkout", "-q", self.branch)
        (self.top / ".claude").mkdir(exist_ok=True)
        (self.top / ".claude/workflow.json").write_text('{"main":"trunk"}')
        trunk_memo = MEMO + "\nTrunk revision.\n"
        (self.top / self.rel).write_text(trunk_memo)
        self.g("add", ".")
        self.g("commit", "-qm", "branch trunk")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.landed(main_text=trunk_memo, main_branch="trunk")
        self.pin["saves"] = [{"seq": 2, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                              "data": {"approve": True, "seal": k.seal(trunk_memo)}}]
        out = {}
        with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "drain_saves", return_value=[]), \
                mock.patch.object(k, "update_pin"), mock.patch.object(k, "lookout_log"), \
                mock.patch.object(k, "wake_answer_park", side_effect=AssertionError("Approve wakes nothing")):
            rc = k.sheep_pull(self.key, write=True, plumb=True, out=out)
        self.assertEqual(rc, 0)
        self.assertEqual([v for v, _ in out.get("approves") or []], ["landed"])

    def test_lookout_settles_cleared_pending_save_and_allows_wait_lock_on_unpublished_branch(self):
        # Trigger 1: pending Save already applied/cleared from pin on a merged-and-deleted branch settles as skipped.
        self.landed(drop=True)
        self.pin["saves"] = []
        with mock.patch.object(k, "page_saves_outcome", side_effect=AssertionError("must not report held")):
            row = k.lookout_act(self.event, "test-host", [], False)
        self.assertEqual(row["action"], "skipped")
        self.assertIn(row["action"], k.SETTLED)
        # Trigger 2: never-published local claude/* branch with wait_lock held settles as left alone.
        import fcntl
        unpub = "claude/test/unpub"
        self.g("checkout", "-q", "-b", unpub, "main")
        (self.top / "docs").mkdir(exist_ok=True)
        (self.top / self.rel).write_text(MEMO + "\nUnpublished work.\n")
        self.g("add", ".")
        self.g("commit", "-qm", "local only branch")
        unpub_key = "demo@%s:%s" % (unpub, self.rel)
        unpub_pin = {"repo_path": str(self.top), "space": "scratch-unpub",
                     "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]}
        unpub_ev = dict(self.event, doc=unpub_key, branch=unpub, space="scratch-unpub")
        wl = k.wait_lock(unpub_key)
        wl.parent.mkdir(parents=True, exist_ok=True)
        with open(wl, "w") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try:
                with mock.patch.object(k, "pins", return_value={unpub_key: unpub_pin}), \
                        mock.patch.object(k, "run_where", return_value=("here", "local", None)), \
                        mock.patch.object(k, "page_saves_outcome", side_effect=AssertionError("must not report held")):
                    row_wl = k.lookout_act(unpub_ev, "test-host", [], True)
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)
        self.assertEqual(row_wl["action"], "left alone")
        self.assertIn(row_wl["action"], k.SETTLED)

    def test_stalled_blob_and_unpublished_branch_bounded_with_default_git_timeout_none(self):
        self.landed()
        real_git = subprocess.check_output(["which", "git"], text=True).strip()
        stub_dir = self.box / "stub-bin-none"
        stub_dir.mkdir()
        hit_log = self.box / "show-hits.log"
        git_stub = stub_dir / "git"
        git_stub.write_text("#!/bin/sh\n"
                            "prev=\"\"\n"
                            "for a in \"$@\"; do\n"
                            "  if [ \"$prev\" = show ]; then\n"
                            "    case \"$a\" in\n"
                            "      *:%s) printf 'hit\\n' >> %r; exec sleep 20;;\n"
                            "    esac\n"
                            "  fi\n"
                            "  prev=\"$a\"\n"
                            "done\n"
                            "exec %r \"$@\"\n" % (self.rel, str(hit_log), real_git))
        git_stub.chmod(git_stub.stat().st_mode | stat.S_IXUSR)
        old_git_tmo, old_net_tmo = k.GIT_TIMEOUT, k.SERVE_NET_TIMEOUT
        try:
            k.GIT_TIMEOUT = None
            k.SERVE_NET_TIMEOUT = 1.0
            t0 = time.monotonic()
            with mock.patch.dict(os.environ, {"PATH": "%s:%s" % (stub_dir, os.environ.get("PATH", ""))}):
                refusal = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
            self.assertLess(time.monotonic() - t0, 8.0)
            self.assertIsNotNone(refusal)
            self.assertIn("timed out", refusal[0])
            t1 = time.monotonic()
            with mock.patch.dict(os.environ, {"PATH": "%s:%s" % (stub_dir, os.environ.get("PATH", ""))}), \
                    mock.patch.object(k, "landed_answer_refusal", return_value=None), \
                    self.assertRaisesRegex(k.AnswerGuardStop, "could not be read.*timed out"):
                k.plumb_where(self.key)
            self.assertLess(time.monotonic() - t1, 8.0)
            self.assertEqual(len(hit_log.read_text().splitlines()), 2)
            seen = []
            real_raw = k._run_git_raw
            def spy_raw(top, args, *a_, **kw):
                seen.append((args[0] if args else "", kw.get("timeout")))
                return real_raw(top, args, *a_, **kw)
            with mock.patch.object(k, "_run_git_raw", side_effect=spy_raw):
                k.unpublished_branch(self.top, self.branch)
                k._read_git_blob(self.top, self.branch, self.rel, timeout=999)
            self.assertTrue(seen)
            for verb, tmo in seen:
                self.assertIsNotNone(tmo, "unbounded timeout for git %s" % verb)
                self.assertGreater(tmo, 0.0)
                self.assertLessEqual(tmo, 1.0 + 1e-6)
        finally:
            k.GIT_TIMEOUT, k.SERVE_NET_TIMEOUT = old_git_tmo, old_net_tmo

    def test_pending_multi_save_preserves_seqs_and_unapplied_earlier_save(self):
        two_q = MEMO + "\n- **D2 — Second route?**\n  - A — One\n  - B — Two\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n"
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(two_q)
        self.g("add", ".")
        self.g("commit", "-qm", "two questions")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        sheep_dir = self.box / "sheep-multi"
        sheep_dir.mkdir()
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        ev = dict(self.event, id="save:scratch-:2", seqs=[1, 2], items=["D1", "D2"])
        carried = k.pending_of(ev, {"action": "waiting"})
        self.assertEqual(carried.get("seqs"), [1, 2])
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(self.key, lambda _: {
                "repo_path": str(self.top), "space": "scratch-page",
                "saves": [
                    {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                     "data": {"approve": True, "seal": k.seal(two_q), "items": {"D1": "B"}}},
                    {"seq": 2, "at": "2026-12-24T01:01:00Z", "from": "Sam",
                     "data": {"items": {"D2": "A"}}},
                ]})
            # Session sheep_pull hits transient approve_ground Stop: strips seq 1 (leaving it in pin["saves"]) and applies seq 2.
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", return_value=[]), \
                    mock.patch.object(k, "approve_ground", side_effect=k.Stop("origin busy")), \
                    mock.patch.object(k, "push_receipt", return_value="ok"), \
                    mock.patch.object(k, "wake_answer_park", return_value=None):
                rc = k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
            self.assertEqual(rc, 0)
            left_saves = REAL_PINS()[self.key]["saves"]
            self.assertEqual([s["seq"] for s in left_saves], [1])
            self.g("commit", "-am", "take in seq 2")
            self.landed(main_text=(self.top / self.rel).read_text(), drop=True)
            # Carried event with seqs=[1, 2] stays pending and reports refusal card instead of skipping.
            ev_pass2 = dict(carried, top=self.top, view=None)
            self.assertTrue(k._save_still_pending(ev_pass2))
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                row = k.lookout_act(ev_pass2, "test-host", [], False)
            self.assertEqual(row["action"], k.GATED)
            self.assertTrue(row["answer_retry"])
            # Legacy carried record lacking seqs treats held seq <= N as still pending, and newer seq > N as settled.
            legacy = dict(ev_pass2, seqs=None)
            self.assertTrue(k._save_still_pending(legacy))
            k.update_pin(self.key, lambda p: dict(p, saves=[{"seq": 3, "at": "2026-12-24T01:02:00Z", "from": "Sam",
                                                             "data": {"items": {"D1": "A"}}}]))
            self.assertFalse(k._save_still_pending(legacy))

    def test_save_still_pending_recognizes_from_line_routed_and_team_let_go_pins_without_space(self):
        routed_memo = k.with_routed(MEMO, "2026-12-24", "sp-routed", self.branch)
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(routed_memo)
        self.g("add", ".")
        self.g("commit", "-qm", "routed doc")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        sheep_dir = self.box / "sheep-nospace"
        sheep_dir.mkdir()
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, name, args):
                if name == "live_events":
                    if int(args.get("after") or 0) < 1:
                        return {"events": [{"seq": 1, "name": "memo-save", "at": "2026-12-24T01:00:00Z",
                                            "from": {"name": "Sam"}, "data": {"items": {"D1": "B"}}}],
                                "next_after": 1}
                    return {"events": [], "next_after": 1}
                return {"ok": True, "tabs": 0}
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            # Host never deployed the Routed: page -> drain_saves + sheep_pull leave saves=[] and no "space" key.
            k.drain_saves(Room(), self.key, "sp-routed", path=self.top / self.rel)
            self.assertEqual([s["seq"] for s in REAL_PINS()[self.key]["saves"]], [1])
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "push_receipt", return_value="ok"), \
                    mock.patch.object(k, "wake_answer_park", return_value=None):
                rc = k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
            self.assertEqual(rc, 0)
            pin_after = REAL_PINS()[self.key]
            self.assertIsNone(pin_after.get("space"))
            self.assertEqual(pin_after.get("saves"), [])
            self.assertEqual(pin_after.get("events_after"), 1)
            self.g("commit", "-am", "take in routed save")
            self.landed(main_text=(self.top / self.rel).read_text(), drop=True)
            ev = dict(self.event, id="save:sp-route:1", space="sp-routed", seqs=[1])
            self.assertFalse(k._save_still_pending(ev))
            with mock.patch.object(k, "page_saves_outcome", side_effect=AssertionError("must not report held")):
                row = k.lookout_act(ev, "test-host", [], False)
            self.assertEqual(row["action"], "skipped")
            self.assertIn(row["action"], k.SETTLED)
            # team_let_go pin (old_space + let_go, no space, saves=[]) also settles as skipped.
            k.update_pin(self.key, lambda _: {"old_space": "sp-routed", "let_go": ["sp-routed"], "saves": []})
            self.assertFalse(k._save_still_pending(ev))
            # Absent pin stays fail-safe True.
            self.assertTrue(k._save_still_pending(dict(ev, doc="demo@claude/test/other:docs/x.md")))

    def test_lookout_retried_save_held_hail_reaches_live_session_after_unpushed_commit_or_refused_save(self):
        live_rec = {"session_id": "sess-1234-abcd", "state": "idle", "branch": self.branch, "repo": str(self.top)}
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        # Subcase A: local unpushed commit on live branch clears pin["saves"] and sets plumb="committed ... (not pushed: ...)".
        sheep_a = self.box / "sheep-unpushed"
        sheep_a.mkdir()
        real_git = k.git
        fail_push = [True]
        def git_maybe_fail_push(top, *args, **kw):
            if fail_push[0] and args and args[0] == "push":
                return subprocess.CompletedProcess(args, 1, "", "remote unreachable")
            return real_git(top, *args, **kw)
        with mock.patch.object(k, "SHEEP_STATE", sheep_a), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "drain_saves", return_value=[]), \
                mock.patch.object(k, "push_receipt", return_value="ok"), \
                mock.patch.object(k, "wake_answer_park", return_value=None), \
                mock.patch.object(k, "run_where", return_value=("here", "live", live_rec)), \
                mock.patch.object(k, "wait_lock", return_value=self.box / "no-a.lock"), \
                mock.patch.object(k, "left_origin", return_value=False), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                mock.patch.object(k, "take_wait", return_value=None), \
                mock.patch.object(k, "page_saves_outcome"), \
                mock.patch.object(k, "pass_rows", return_value=[]), \
                mock.patch.object(k, "git", side_effect=git_maybe_fail_push):
            k.update_pin(self.key, lambda _: {
                "repo_path": str(self.top), "space": "scratch-page",
                "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]})
            with mock.patch.object(k, "hail_session", return_value={"verdict": "refused", "why": "busy"}):
                row1 = k.lookout_act(self.event, "test-host", [], False)
            self.assertEqual(row1["action"], "waiting")
            self.assertIn("not pushed", row1.get("plumb") or "")
            self.assertEqual(REAL_PINS()[self.key]["saves"], [])
            carried = dict(k.pending_of(self.event, row1), top=self.top, view=None)
            # Transient network outage on Pass 2 must NOT skip or lose plumb.
            with mock.patch.object(k, "fetch", side_effect=k.Stop("network down")):
                row_tmp = k.lookout_act(carried, "test-host", [], False)
            self.assertEqual(row_tmp["action"], k.GATED)
            carried_after_tmp = dict(k.pending_of(carried, row_tmp), top=self.top, view=None)
            self.assertIn("not pushed", carried_after_tmp.get("plumb") or "")
            # Pass 3 (live branch again): retried hail reaches the live session as save-held.
            fail_push[0] = False
            hailed = []
            def spy_hail(rec, about, kind, here, when="now"):
                hailed.append(kind)
                return {"verdict": "delivered", "road": "stub"}
            with mock.patch.object(k, "hail_session", side_effect=spy_hail):
                row2 = k.lookout_act(carried_after_tmp, "test-host", [], False)
            self.assertEqual(row2["action"], "hailed")
            self.assertEqual(hailed, ["save-held"])
        # Subcase B: refused Save set aside into refused_saves clears pin["saves"] with plumb="nothing new".
        sheep_b = self.box / "sheep-refused"
        sheep_b.mkdir()
        with mock.patch.object(k, "SHEEP_STATE", sheep_b), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "drain_saves", return_value=[]), \
                mock.patch.object(k, "push_receipt", return_value="ok"), \
                mock.patch.object(k, "wake_answer_park", return_value=None), \
                mock.patch.object(k, "run_where", return_value=("here", "live", live_rec)), \
                mock.patch.object(k, "wait_lock", return_value=self.box / "no-b.lock"), \
                mock.patch.object(k, "left_origin", return_value=False), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                mock.patch.object(k, "take_wait", return_value=None), \
                mock.patch.object(k, "page_saves_outcome"), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            k.update_pin(self.key, lambda _: {
                "repo_path": str(self.top), "space": "scratch-page",
                "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                           "data": {"items": {"D1": "B\n- **D1 — same as above** z"}}}]})
            with mock.patch.object(k, "hail_session", return_value={"verdict": "refused", "why": "busy"}):
                row_b1 = k.lookout_act(self.event, "test-host", [], False)
            self.assertEqual(row_b1["action"], "waiting")
            self.assertEqual(row_b1.get("plumb"), "nothing new")
            self.assertEqual(REAL_PINS()[self.key]["saves"], [])
            self.assertEqual(len(REAL_PINS()[self.key].get("refused_saves") or []), 1)
            carried_b = dict(k.pending_of(self.event, row_b1), top=self.top, view=None)
            hailed_b = []
            def spy_hail_b(rec, about, kind, here, when="now"):
                hailed_b.append(kind)
                return {"verdict": "delivered", "road": "stub"}
            with mock.patch.object(k, "hail_session", side_effect=spy_hail_b):
                row_b2 = k.lookout_act(carried_b, "test-host", [], False)
            self.assertEqual(row_b2["action"], "hailed")
            self.assertEqual(hailed_b, ["save-held"])

    def test_session_sheep_pull_guards_main_configured_trunk_and_corrupt_workflow(self):
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        # 1. main checkout: answer-only and mixed Approve+answer Saves raise AnswerGuardStop, keeping doc and pin intact.
        self.landed()
        self.g("checkout", "-q", "main")
        main_key = "demo@main:" + self.rel
        sheep_dir = self.box / "sheep-main"
        sheep_dir.mkdir()
        for label, save_data in (
            ("answer-only", {"items": {"D1": "B"}}),
            ("mixed", {"approve": True, "seal": k.seal(MEMO), "items": {"D1": "B"}}),
        ):
            with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
                k.update_pin(main_key, lambda _: {
                    "repo_path": str(self.top), "space": "sp-main",
                    "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": save_data}]})
                with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                        mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                        mock.patch.object(k, "drain_saves", return_value=[]), \
                        mock.patch.object(k, "wake_answer_park", side_effect=AssertionError("must not wake park")), \
                        self.assertRaisesRegex(k.AnswerGuardStop, "on main.*needs a PR"):
                    k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
                self.assertEqual((self.top / self.rel).read_text(), MEMO, label)
                self.assertEqual(len(REAL_PINS()[main_key]["saves"]), 1, label)
        # 2. main checkout: Approve-only Save still produces a landed receipt without mutating the doc.
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(main_key, lambda _: {
                "repo_path": str(self.top), "space": "sp-main",
                "saves": [{"seq": 2, "at": "2026-12-24T01:05:00Z", "from": "Sam",
                           "data": {"approve": True, "seal": k.seal(MEMO)}}]})
            out = {}
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", return_value=[]), \
                    mock.patch.object(k, "push_receipt", return_value="ok"), \
                    mock.patch.object(k, "lookout_log"), \
                    mock.patch.object(k, "wake_answer_park", side_effect=AssertionError("must not wake park")):
                rc = k.sheep_pull(str(self.top / self.rel), write=True, plumb=False, out=out)
            self.assertEqual(rc, 0)
            self.assertEqual([v for v, _ in out.get("approves") or []], ["landed"])
            self.assertEqual((self.top / self.rel).read_text(), MEMO)
        # 3. Corrupt workflow.json on main refuses both answer Saves and Approve-only Saves.
        (self.top / ".claude").mkdir(exist_ok=True)
        (self.top / ".claude/workflow.json").write_text("{broken")
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(main_key, lambda _: {
                "repo_path": str(self.top), "space": "sp-main",
                "saves": [{"seq": 3, "at": "2026-12-24T01:06:00Z", "from": "Sam",
                           "data": {"approve": True, "seal": k.seal(MEMO)}}]})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", return_value=[]), \
                    mock.patch.object(k, "wake_answer_park", side_effect=AssertionError("must not wake park")), \
                    self.assertRaisesRegex(k.AnswerGuardStop, "configured main could not be read"):
                k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
            self.assertEqual(len(REAL_PINS()[main_key]["saves"]), 1)
        # 4. Configured trunk checkout: answer Save raises AnswerGuardStop and keeps doc and pin intact.
        (self.top / ".claude/workflow.json").write_text('{"main":"trunk"}')
        self.g("branch", "-m", "main", "trunk")
        self.g("add", ".claude/workflow.json")
        self.g("commit", "-qm", "trunk main")
        self.g("push", "-q", "origin", "trunk")
        trunk_key = "demo@trunk:" + self.rel
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(trunk_key, lambda _: {
                "repo_path": str(self.top), "space": "sp-trunk",
                "saves": [{"seq": 4, "at": "2026-12-24T01:07:00Z", "from": "Sam",
                           "data": {"items": {"D1": "B"}}}]})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", return_value=[]), \
                    mock.patch.object(k, "wake_answer_park", side_effect=AssertionError("must not wake park")), \
                    self.assertRaisesRegex(k.AnswerGuardStop, "on trunk.*needs a PR"):
                k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
            self.assertEqual((self.top / self.rel).read_text(), MEMO)
            self.assertEqual(len(REAL_PINS()[trunk_key]["saves"]), 1)

    def test_lookout_surfaces_unpushed_local_commit_when_branch_lands_or_leaves_origin(self):
        live_rec = {"session_id": "sess-1234-abcd", "state": "idle", "branch": self.branch, "repo": str(self.top)}
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        sheep_dir = self.box / "sheep-stranded"
        sheep_dir.mkdir()
        real_git = k.git
        def git_fail_push(top, *args, **kw):
            if args and args[0] == "push":
                return subprocess.CompletedProcess(args, 1, "", "remote unreachable")
            return real_git(top, *args, **kw)
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "drain_saves", return_value=[]), \
                mock.patch.object(k, "push_receipt", return_value="ok"), \
                mock.patch.object(k, "wake_answer_park", return_value=None), \
                mock.patch.object(k, "run_where", return_value=("here", "live", live_rec)), \
                mock.patch.object(k, "wait_lock", return_value=self.box / "no-stranded.lock"), \
                mock.patch.object(k, "left_origin", return_value=False), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                mock.patch.object(k, "take_wait", return_value=None), \
                mock.patch.object(k, "pass_rows", return_value=[]), \
                mock.patch.object(k, "git", side_effect=git_fail_push):
            k.update_pin(self.key, lambda _: {
                "repo_path": str(self.top), "space": "scratch-page",
                "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]})
            with mock.patch.object(k, "page_saves_outcome"), \
                    mock.patch.object(k, "hail_session", return_value={"verdict": "refused", "why": "busy"}):
                row1 = k.lookout_act(self.event, "test-host", [], False)
            self.assertEqual(row1["action"], "waiting")
            self.assertIn("not pushed", row1.get("plumb") or "")
            self.assertEqual(REAL_PINS()[self.key]["saves"], [])
            carried = dict(k.pending_of(self.event, row1), top=self.top, view=None)
        # Origin's tip (without the local unpushed commit) lands on main and branch leaves origin before Pass 2.
        self.landed(main_text=MEMO, drop=True)
        outcomes = []
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "page_saves_outcome", side_effect=lambda *a_: outcomes.append(a_)), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row2 = k.lookout_act(carried, "test-host", [], False)
        self.assertEqual(row2["action"], k.GATED)
        self.assertNotIn(row2["action"], k.SETTLED)
        self.assertTrue(row2.get("answer_retry"))
        self.assertIn("absent from origin", row2["card"])
        self.assertIn("local unpushed commit remains", row2["card"])
        self.assertIn("not pushed", row2["card"])
        self.assertEqual(len(outcomes), 1)
        # Also stays GATED (not skipped) if Pass 3 hits a temporary fetch failure, preserving prior_why.
        carried2 = dict(k.pending_of(carried, row2), top=self.top, view=None)
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "fetch", side_effect=k.Stop("network down")), \
                mock.patch.object(k, "page_saves_outcome"), \
                mock.patch.object(k, "pass_rows", return_value=[dict(row2, ts=time.time())]):
            row3 = k.lookout_act(carried2, "test-host", [], False)
        self.assertEqual(row3["action"], k.GATED)
        self.assertIn("local unpushed commit remains", row3["card"])
        self.assertIn("absent from origin", row3["card"])

    def test_answer_wait_cards_skips_receipt_drained_by_another_cache_root(self):
        self.landed()
        root_a = self.box / "cache-a"
        root_b = self.box / "cache-b"
        shared = self.box / "shared-state"
        root_a.mkdir()
        root_b.mkdir()
        shared.mkdir()
        with mock.patch.object(h, "state_actions_file", return_value=shared / "actions.jsonl"):
            # Root A records a retry receipt with answer_wait=True and leaves answer-1 undrained.
            h.append_local_action(dict(self.envelope, road="board (signed)"), root_a)
            res_a = h.act_drain(root=root_a)
            self.assertEqual(res_a["receipts"]["answer-1"]["state"], "retry")
            self.assertNotIn("answer-1", h.read_board_state(root_a)["drained"])
            with mock.patch.object(h, "cache_root", return_value=root_a):
                self.assertEqual(len(h.answer_wait_cards()), 1)
            # Root B drains answer-1 and records it in shared state_drained_file(); root A's board-state.json stays stale.
            b_state = {"later": [], "receipts": {}, "drained": {"answer-1": time.time()}}
            h.write_board_state(b_state, root=root_b)
            self.assertIn("answer-1", h.read_board_state(root_a)["drained"])
            with mock.patch.object(h, "cache_root", return_value=root_a):
                self.assertEqual(h.answer_wait_cards(), [])

    def test_unpushed_local_commit_marker_survives_live_retry_passes_until_branch_lands(self):
        live_rec = {"session_id": "sess-1234-abcd", "state": "idle", "branch": self.branch, "repo": str(self.top)}
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        # pending_of never overwrites a carried "committed ..." marker with a non-commit row["plumb"].
        ev_c = dict(self.event, plumb="committed 1234567 on %s (not pushed: remote unreachable)" % self.branch)
        for bad in ("nothing new", "refused: dirty", "failed: Stop: x", "not taken in: elsewhere"):
            self.assertEqual(k.pending_of(ev_c, {"plumb": bad})["plumb"], ev_c["plumb"])
        newer = "committed 7654321 on %s (pushed)" % self.branch
        self.assertEqual(k.pending_of(ev_c, {"plumb": newer})["plumb"], newer)
        # End-to-end 3-pass sequence: Pass 1 unpushed local commit + refused hail, Pass 2 live retry + refused hail
        # preserves the marker, Pass 3 after branch lands & leaves origin surfaces GATED card instead of skipping.
        sheep_dir = self.box / "sheep-3pass"
        sheep_dir.mkdir()
        real_git = k.git
        def git_fail_push(top, *args, **kw):
            if args and args[0] == "push":
                return subprocess.CompletedProcess(args, 1, "", "remote unreachable")
            return real_git(top, *args, **kw)
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "drain_saves", return_value=[]), \
                mock.patch.object(k, "push_receipt", return_value="ok"), \
                mock.patch.object(k, "wake_answer_park", return_value=None), \
                mock.patch.object(k, "run_where", return_value=("here", "live", live_rec)), \
                mock.patch.object(k, "wait_lock", return_value=self.box / "no-3pass.lock"), \
                mock.patch.object(k, "left_origin", return_value=False), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                mock.patch.object(k, "take_wait", return_value=None), \
                mock.patch.object(k, "pass_rows", return_value=[]), \
                mock.patch.object(k, "git", side_effect=git_fail_push):
            k.update_pin(self.key, lambda _: {
                "repo_path": str(self.top), "space": "scratch-page",
                "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]})
            with mock.patch.object(k, "page_saves_outcome"), \
                    mock.patch.object(k, "hail_session", return_value={"verdict": "refused", "why": "busy"}):
                row1 = k.lookout_act(self.event, "test-host", [], False)
            self.assertEqual(row1["action"], "waiting")
            self.assertIn("not pushed", row1.get("plumb") or "")
            self.assertEqual(REAL_PINS()[self.key]["saves"], [])
            carried1 = dict(k.pending_of(self.event, row1), top=self.top, view=None)
            # Pass 2 (branch still live, hail refused a second time): marker must stay intact (not "nothing new").
            hailed = []
            def refuse_again(rec, about, kind, here, when="now"):
                hailed.append(kind)
                return {"verdict": "refused", "why": "still busy"}
            with mock.patch.object(k, "sheep_pull", side_effect=AssertionError("must not re-run sheep_pull on empty pin")), \
                    mock.patch.object(k, "page_saves_outcome"), \
                    mock.patch.object(k, "hail_session", side_effect=refuse_again):
                row2 = k.lookout_act(carried1, "test-host", [], False)
            self.assertEqual(row2["action"], "waiting")
            self.assertEqual(hailed, ["save-held"])
            self.assertEqual(row2.get("plumb"), row1["plumb"])
            carried2 = dict(k.pending_of(carried1, row2), top=self.top, view=None)
            self.assertEqual(carried2.get("plumb"), row1["plumb"])
        # Pass 3: origin's tip (without the unpushed local commit) lands on main and branch leaves origin.
        self.landed(main_text=MEMO, drop=True)
        outcomes = []
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "page_saves_outcome", side_effect=lambda *a_: outcomes.append(a_)), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row3 = k.lookout_act(carried2, "test-host", [], False)
        self.assertEqual(row3["action"], k.GATED)
        self.assertNotIn(row3["action"], k.SETTLED)
        self.assertTrue(row3.get("answer_retry"))
        self.assertIn("local unpushed commit remains", row3["card"])
        self.assertIn("not pushed", row3["card"])
        self.assertEqual(len(outcomes), 1)

    def test_save_pushed_never_wakes_or_seeds_on_surviving_merged_branch_when_session_exited(self):
        # Merge branch onto main (--no-ff) while keeping refs/heads/<branch> alive on origin (left_origin == False).
        self.g("checkout", "-q", "main")
        self.g("merge", "--no-ff", "-q", "-m", "merge route", self.branch)
        self.g("push", "-q", "origin", "main")
        a._LANDED.clear()
        self.assertFalse(k.left_origin(self.top, self.branch))
        ev1 = dict(self.event, plumb="committed %s on %s (pushed)" % (self.head[:7], self.branch))
        self.assertTrue(k.save_pushed(ev1))
        # 1. Wake host with exited session (how == "none") and empty saves: must NOT call wake_target or lookout_wake.
        self.pin["saves"] = []
        with mock.patch.object(k, "run_where", return_value=("none", None, None)), \
                mock.patch.object(k, "resolve_session", return_value=("none", None, None)), \
                mock.patch.object(k, "wake_host", return_value=True), \
                mock.patch.object(k, "wake_target", side_effect=AssertionError("must not wake on merged branch")), \
                mock.patch.object(k, "lookout_wake", side_effect=AssertionError("must not wake on merged branch")), \
                mock.patch.object(k, "lookout_gone", side_effect=AssertionError("must not seed on merged branch")):
            row_wake = k.lookout_act(ev1, "test-host", [], False)
        self.assertEqual(row_wake["action"], "card")
        self.assertIn(k.TAKEN_LEFT_ORIGIN, row_wake["card"])
        # 2. Non-wake host with a later waiting Save seq 2 in pin["saves"]: must NOT seed or consume seq 2.
        self.pin["saves"] = [{"seq": 2, "at": "2026-12-24T02:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]
        with mock.patch.object(k, "run_where", return_value=("none", None, None)), \
                mock.patch.object(k, "resolve_session", return_value=("none", None, None)), \
                mock.patch.object(k, "wake_host", return_value=False), \
                mock.patch.object(k, "lookout_gone", side_effect=AssertionError("must not call lookout_gone on merged branch")), \
                mock.patch.object(k, "lookout_spawn", side_effect=AssertionError("must not spawn on merged branch")):
            row_seed = k.lookout_act(ev1, "test-host", [], False)
        self.assertEqual(row_seed["action"], "card")
        self.assertIn(k.TAKEN_LEFT_ORIGIN, row_seed["card"])
        self.assertEqual([s["seq"] for s in self.pin["saves"]], [2])
        # 3. Temporary read failure when how == "none": waits as GATED without waking or seeding.
        with mock.patch.object(k, "run_where", return_value=("none", None, None)), \
                mock.patch.object(k, "resolve_session", return_value=("none", None, None)), \
                mock.patch.object(k, "fetch", side_effect=k.Stop("network down")), \
                mock.patch.object(k, "wake_host", return_value=True), \
                mock.patch.object(k, "wake_target", side_effect=AssertionError("must not wake on unread branch")), \
                mock.patch.object(k, "lookout_gone", side_effect=AssertionError("must not seed on unread branch")):
            row_tmp = k.lookout_act(ev1, "test-host", [], False)
        self.assertEqual(row_tmp["action"], k.GATED)
        self.assertEqual(k.pending_of(ev1, row_tmp)["plumb"], ev1["plumb"])
        # 4. Already-pushed hail to a STILL-LIVE idle session remains intact.
        live_rec = {"session_id": "sess-1234-abcd", "state": "idle", "branch": self.branch, "repo": str(self.top)}
        hailed = []
        with mock.patch.object(k, "run_where", return_value=("here", "live", live_rec)), \
                mock.patch.object(k, "wait_lock", return_value=self.box / "no-live.lock"), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                mock.patch.object(k, "hail_session", side_effect=lambda *a_, **kw: (hailed.append(a_[2]), {"verdict": "delivered", "road": "stub"})[1]):
            row_live = k.lookout_act(ev1, "test-host", [], False)
        self.assertEqual(row_live["action"], "hailed")
        self.assertEqual(hailed, ["save"])
        # 5. Defense in depth: lookout_gone never feeds later pin["saves"] into save_spec for a save_pushed event.
        with mock.patch.object(k, "fold_page_saves", side_effect=AssertionError("save_pushed must not fold pin saves")), \
                mock.patch.object(k, "waiting_steps", return_value=([], "entry")):
            row_g = k.lookout_gone(ev1, "save", {"host": "test-host"}, True)
        self.assertEqual(row_g["action"], "card")
        self.assertIn("no open step waits", row_g["card"])

    def test_unpushed_local_commit_ahead_of_surviving_merged_origin_refuses_all_writers(self):
        # Control first: on a genuinely live unmerged branch, an unpushed local commit keeps verdict='waiting'.
        self.g("checkout", "-q", self.branch)
        (self.top / "local-wip.txt").write_text("wip\n")
        self.g("add", "local-wip.txt")
        self.g("commit", "-qm", "local wip ahead of origin")
        self.g("checkout", "-q", "main")
        v_live, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True)
        self.assertEqual(v_live, "waiting")
        self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]))
        # Now squash-merge origin/<branch> onto origin/main while keeping origin/<branch> alive and
        # recording Road 0 proof in after-landed.json plus merged PR in LANDED_PRS.
        self.landed(main_text=MEMO, drop=False)
        # Prime Road 0 proof by checking before local commit would be noticed, or write proof directly via landed.
        proof_file = self.top / ".git" / "claude" / "after-landed.json"
        proof_file.parent.mkdir(parents=True, exist_ok=True)
        proof_file.write_text(json.dumps({self.branch: {"landed": "its PR #1 merged into main", "head": self.head,
                                                        "merged_at": "2099-01-01T00:00:00Z"}}))
        a._LANDED.clear()
        # 1. Writer confirmation sees origin/<branch> landed despite unpushed local commit S2 descending from it.
        v, why = a.branch_landed(self.top, self.branch, confirm=True, fresh=True)
        self.assertEqual(v, "landed", why)
        refusal = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertIsNotNone(refusal)
        self.assertIn("main needs a PR", refusal[0])
        # Also holds without Road 0 / LANDED_PRS (pure Road 1 content scan of origin/<branch>).
        proof_file.unlink()
        self.prs.write_text("{}")
        a._LANDED.clear()
        v_r1, why_r1 = a.branch_landed(self.top, self.branch, confirm=True, fresh=True)
        self.assertEqual(v_r1, "landed", why_r1)
        # Also holds via Road 3 alone (merged PR in LANDED_PRS when main's file content differs from origin/<branch>).
        self.g("checkout", "-q", "main")
        (self.top / self.rel).write_text(MEMO + "\nEdited during merge.\n")
        self.g("add", self.rel)
        self.g("commit", "--amend", "-qm", "edited squash merge")
        self.g("push", "-qf", "origin", "main")
        self.prs.write_text(json.dumps({self.branch: [{"number": 42, "state": "closed",
                            "merged_at": "2099-01-01T00:00:00Z", "head": {"ref": self.branch, "sha": self.head},
                            "base": {"ref": "main"}}]}))
        a._LANDED.clear()
        v_r3, why_r3 = a.branch_landed(self.top, self.branch, confirm=True, fresh=True)
        self.assertEqual(v_r3, "landed", why_r3)
        self.assertIn("PR #42", why_r3)
        # 2. Board drain refuses as retry, leaves answer undrained, and does not push S2 or the answer to origin.
        origin_before = self.cmd("--git-dir", str(self.origin), "rev-parse", "refs/heads/" + self.branch)
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "retry")
        self.assertIn("main needs a PR", self.state["receipts"]["answer-1"]["why"])
        self.assertNotIn("answer-1", self.state["drained"])
        self.assertEqual(self.cmd("--git-dir", str(self.origin), "rev-parse", "refs/heads/" + self.branch), origin_before)
        # 3. plumb_where raises AnswerGuardStop without moving refs.
        with self.assertRaisesRegex(k.AnswerGuardStop, "main needs a PR"):
            k.plumb_where(self.key)
        # 4. Session sheep_pull(write=True, plumb=False) refuses without modifying doc or clearing pin["saves"].
        self.g("checkout", "-q", self.branch)
        sheep_dir = self.box / "sheep-ahead"
        sheep_dir.mkdir()
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(self.key, lambda _: {
                "repo_path": str(self.top), "space": "scratch-page",
                "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", return_value=[]), \
                    self.assertRaisesRegex(k.AnswerGuardStop, "main needs a PR"):
                k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
            self.assertEqual((self.top / self.rel).read_text(), MEMO)
            self.assertEqual(len(REAL_PINS()[self.key]["saves"]), 1)
            # 5. lookout_act refuses as GATED with answer_retry=True (no session hail or sheep_pull).
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]), \
                    mock.patch.object(k, "hail_session", side_effect=AssertionError("must not hail")):
                row = k.lookout_act(self.event, "test-host", [], False)
            self.assertEqual(row["action"], k.GATED)
            self.assertTrue(row.get("answer_retry"))
            self.assertIn("main needs a PR", row["card"])
        # 6. Pass 1 failed-push local commit followed by surviving merge: Pass 2 lookout_act still sees landed + unpushed commit.
        self.g("checkout", "-q", "main")
        self.g("branch", "-f", self.branch, self.head)
        unpushed_sha = self.g("rev-parse", self.branch)
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(MEMO.replace("➤ Answer:\n", "➤ Answer: B\n"))
        self.g("add", self.rel)
        self.g("commit", "-qm", "unpushed save commit")
        unpushed_sha = self.g("rev-parse", "HEAD")
        self.g("checkout", "-q", "main")
        a._LANDED.clear()
        ev_unpushed = dict(self.event, plumb="committed %s on %s (not pushed: remote unreachable)" % (unpushed_sha[:7], self.branch))
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(self.key, lambda p: dict(p, saves=[]))
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                row_u = k.lookout_act(ev_unpushed, "test-host", [], False)
        self.assertEqual(row_u["action"], k.GATED)
        self.assertTrue(row_u.get("answer_retry"))
        self.assertIn("main needs a PR", row_u["card"])
        self.assertIn("local unpushed commit remains", row_u["card"])

    def test_lookout_rechecks_unpushed_local_commit_against_git_after_push_merge_or_exit(self):
        live_rec = {"session_id": "sess-1234-abcd", "state": "idle", "branch": self.branch, "repo": str(self.top)}
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        real_git = k.git
        def run_pass1_failed_push(sheep_dir):
            def git_fail_push(top, *args, **kw):
                if args and args[0] == "push":
                    return subprocess.CompletedProcess(args, 1, "", "remote unreachable")
                return real_git(top, *args, **kw)
            with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                    mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", return_value=[]), \
                    mock.patch.object(k, "push_receipt", return_value="ok"), \
                    mock.patch.object(k, "wake_answer_park", return_value=None), \
                    mock.patch.object(k, "run_where", return_value=("here", "live", live_rec)), \
                    mock.patch.object(k, "wait_lock", return_value=self.box / "no-p1.lock"), \
                    mock.patch.object(k, "left_origin", return_value=False), \
                    mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                    mock.patch.object(k, "take_wait", return_value=None), \
                    mock.patch.object(k, "page_saves_outcome"), \
                    mock.patch.object(k, "pass_rows", return_value=[]), \
                    mock.patch.object(k, "hail_session", return_value={"verdict": "refused", "why": "busy"}), \
                    mock.patch.object(k, "git", side_effect=git_fail_push):
                k.update_pin(self.key, lambda _: {
                    "repo_path": str(self.top), "space": "scratch-page",
                    "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]})
                row1 = k.lookout_act(self.event, "test-host", [], False)
            self.assertEqual(row1["action"], "waiting")
            self.assertIn("not pushed", row1.get("plumb") or "")
            return dict(k.pending_of(self.event, row1), top=self.top, view=None)

        # Subcase A: session pushes commit, squash-merges onto origin/main, and deletes both remote & local branch refs.
        sheep_a = self.box / "sheep-recheck-a"
        sheep_a.mkdir()
        carried_a = run_pass1_failed_push(sheep_a)
        pushed_sha = self.g("rev-parse", self.branch)
        self.g("push", "-q", "origin", self.branch)
        self.head = pushed_sha
        self.landed(main_text=self.g("show", "%s:%s" % (pushed_sha, self.rel)), drop=False)
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        self.g("branch", "-D", self.branch)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        a._LANDED.clear()
        self.assertEqual(k._unpushed_commit_state(carried_a), "gone")
        self.assertFalse(k.save_unpushed_local(carried_a))
        with mock.patch.object(k, "SHEEP_STATE", sheep_a), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "page_saves_outcome", side_effect=AssertionError("must not report held")), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row_a2 = k.lookout_act(carried_a, "test-host", [], False)
        self.assertEqual(row_a2["action"], "skipped")
        self.assertIn(row_a2["action"], k.SETTLED)

        # Subcase B: live branch — session pushes commit to origin/<branch> and exits (how == "none").
        # Reset repo to a fresh live branch for Subcase B + C.
        b2 = "claude/test/live-pushed"
        self.g("checkout", "-qb", b2, "main")
        (self.top / self.rel).write_text(MEMO)
        self.g("add", self.rel)
        self.g("commit", "-qm", "b2 question")
        self.g("push", "-qu", "origin", b2)
        self.g("checkout", "-q", "main")
        self.branch = b2
        self.key = "demo@%s:%s" % (b2, self.rel)
        self.event = dict(self.event, doc=self.key, branch=b2)
        live_rec["branch"] = b2
        sheep_b = self.box / "sheep-recheck-b"
        sheep_b.mkdir()
        carried_b = run_pass1_failed_push(sheep_b)
        self.assertEqual(k._unpushed_commit_state(carried_b), "unpushed")
        # Now session pushes the local commit to origin/<branch>.
        self.g("push", "-q", "origin", b2)
        self.assertEqual(k._unpushed_commit_state(carried_b), "pushed")
        self.assertFalse(k.save_unpushed_local(carried_b))
        # B1: session exited (how == "none") -> must NOT force save-held or say "the Save waits on the page".
        with mock.patch.object(k, "SHEEP_STATE", sheep_b), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "run_where", return_value=("none", None, None)), \
                mock.patch.object(k, "resolve_session", return_value=("none", None, None)), \
                mock.patch.object(k, "wake_host", return_value=False), \
                mock.patch.object(k, "fold_page_saves", side_effect=AssertionError("pushed save must not fold empty pin")), \
                mock.patch.object(k, "waiting_steps", return_value=([], "entry")), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row_b_gone = k.lookout_act(carried_b, "test-host", [], False)
        self.assertEqual(row_b_gone["action"], "card")
        self.assertIn("no open step waits", row_b_gone["card"])
        self.assertNotIn("waits on the page", row_b_gone["card"])
        self.assertTrue(row_b_gone.get("plumb", "").endswith("(pushed)"))
        # B2: idle session still live -> hails as "save" (not "save-held") and upgrades carried plumb to "(pushed)".
        hailed = []
        with mock.patch.object(k, "SHEEP_STATE", sheep_b), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "run_where", return_value=("here", "live", live_rec)), \
                mock.patch.object(k, "wait_lock", return_value=self.box / "no-b2.lock"), \
                mock.patch.object(k, "left_origin", return_value=False), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                mock.patch.object(k, "hail_session", side_effect=lambda *a_, **kw: (hailed.append(a_[2]), {"verdict": "delivered", "road": "stub"})[1]), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row_b_live = k.lookout_act(carried_b, "test-host", [], False)
        self.assertEqual(row_b_live["action"], "hailed")
        self.assertEqual(hailed, ["save"])
        self.assertTrue(row_b_live.get("plumb", "").endswith("(pushed)"))
        # B3: --no-ff merge onto origin/main with local branch still present -> _unpushed_commit_state is "pushed" and settles skipped.
        self.g("checkout", "-q", "main")
        self.g("merge", "--no-ff", "-q", "-m", "merge b2", b2)
        self.g("push", "-q", "origin", "main")
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + b2)
        self.g("update-ref", "-d", "refs/remotes/origin/" + b2)
        a._LANDED.clear()
        self.assertEqual(k._unpushed_commit_state(carried_b), "pushed")
        with mock.patch.object(k, "SHEEP_STATE", sheep_b), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "page_saves_outcome", side_effect=AssertionError("must not report held")), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row_b_merged = k.lookout_act(carried_b, "test-host", [], False)
        self.assertEqual(row_b_merged["action"], "skipped")
        self.assertIn(row_b_merged["action"], k.SETTLED)

    def test_a_configured_askpass_program_is_kept_and_none_is_answered_with_false(self):
        helper = self.box / "askpass.sh"
        helper.write_text("#!/bin/sh\necho word\n")
        helper.chmod(helper.stat().st_mode | stat.S_IXUSR)
        for env_of in (k._answer_git_env, a._noninteractive_git_env):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("GIT_ASKPASS", None)
                os.environ.pop("SSH_ASKPASS", None)
                self.assertEqual(env_of(self.top)["GIT_ASKPASS"], "false")
                os.environ["GIT_ASKPASS"] = str(helper)
                self.assertEqual(env_of(self.top)["GIT_ASKPASS"], str(helper))
                os.environ.pop("GIT_ASKPASS")
                self.g("config", "core.askPass", str(helper))
                r = subprocess.run(["git", "-C", str(self.top), "-c", "credential.helper=", "credential", "fill"],
                                   input="protocol=https\nhost=example.invalid\n\n", text=True, capture_output=True,
                                   env=env_of(self.top), timeout=30)
                self.g("config", "--unset", "core.askPass")
            self.assertIn("password=word", r.stdout, r.stderr)

    def test_a_listener_reads_a_brief_as_new_where_mains_tree_does_not_read(self):
        self.g("checkout", "-q", self.branch)
        (self.top / "docs/handoff").mkdir()
        (self.top / "docs/handoff/b.md").write_text("brief\n")
        self.g("add", ".")
        self.g("commit", "-qm", "brief")
        self.g("push", "-q", "origin", self.branch)
        real, main = a._handoff_paths, self.g("rev-parse", "origin/main")
        with mock.patch.object(a, "_handoff_paths", side_effect=lambda top, ref, **kw: None if ref == main else real(top, ref, **kw)):
            self.assertEqual(a.new_brief(self.top, self.branch), "docs/handoff/b.md")
            self.assertIs(a.new_brief(self.top, self.branch, strict=True), False)

    def test_a_slow_landing_reader_ends_at_the_callers_budget(self):
        slow = threading.Event()
        self.addCleanup(slow.set)
        with mock.patch.object(a.helmlib, "dep_landed", side_effect=lambda *args, **kw: slow.wait(60) and ("waiting", "")):
            t = time.monotonic()
            verdict, why = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=1)
            self.assertLess(time.monotonic() - t, 20)
            self.assertEqual(verdict, "unknown")
            self.assertIn("timed out", why)
        with mock.patch.object(a.helmlib, "dep_landed", side_effect=ValueError("torn")):
            self.assertIn("torn", a.branch_landed(self.top, self.branch, timeout=5)[1])

    def test_a_keel_from_before_the_guard_leaves_the_answer_waiting(self):
        old = mock.Mock(spec=["Stop", "fetch", "plumb_where", "pin_row", "worktrees"], Stop=k.Stop,
                        fetch=mock.Mock(side_effect=TypeError("unexpected keyword argument 'env'")))
        with mock.patch.object(h, "_keel", return_value=old), mock.patch.object(h, "_drain_top", return_value=str(self.top)):
            self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "retry")
        self.assertIn("keel needs updating", self.state["receipts"]["answer-1"]["why"])
        self.assertNotIn("answer-1", self.state["drained"])

    def test_a_guard_failure_between_refused_pushes_keeps_their_count(self):
        self.state["receipts"]["answer-1"] = {"id": "answer-1", "state": "retry", "status": "retry", "why": "push refused", "tries": 3}
        with mock.patch.object(k, "fetch", side_effect=k.Stop("network down")):
            self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["tries"], 3)

    def test_a_refusal_that_is_over_leaves_the_board_while_a_run_or_a_rebase_goes_on(self):
        def cards():
            with mock.patch.object(h, "read_board_state", return_value=self.state):
                return h.answer_wait_cards()
        detached = [(self.top / "wt", None)]
        for name, patches, words in (
            ("run", [mock.patch.object(a, "branch_run_going", return_value="a run is going")], "a run of the branch"),
            ("rebase", [mock.patch.object(k, "plumb_where", side_effect=k.Stop("mid-rebase")),
                        mock.patch.object(k, "_branch_wt", return_value=self.top / "wt"),
                        mock.patch.object(k, "worktrees", return_value=detached)], "a rebase of the branch"),
        ):
            with self.subTest(name):
                self.state = {"receipts": {}, "drained": {}}
                with mock.patch.object(k, "fetch", side_effect=k.Stop("network down")):
                    self.board()
                self.assertEqual(len(cards()), 1)
                for p in patches:
                    p.start()
                try:
                    self.envelope["at"] = time.time()
                    self.board()
                finally:
                    for p in patches:
                        p.stop()
                rec = self.state["receipts"]["answer-1"]
                self.assertEqual((rec["state"], cards()), ("retry", []))
                self.assertIn(words, rec["why"])
                self.assertNotIn("fetch failed", rec["why"])
                self.assertNotIn("answer-1", self.state["drained"])

    def test_local_only_main_takes_its_save_as_before(self):
        self.landed()
        self.g("remote", "remove", "origin")
        self.assertIsNone(k._main_branch_refusal(self.top, "main"))
        ev = dict(self.event, doc="demo@main:" + self.rel, branch="main")
        reached = []
        with mock.patch.object(k, "pass_rows", return_value=[]), mock.patch.object(k, "page_saves_outcome"), \
                mock.patch.object(k, "lookout_gone", side_effect=lambda *args, **kw: reached.append(1) or {"action": "card"}):
            k.lookout_act(ev, "test-host", [], False)
        self.assertEqual(reached, [1])
        with mock.patch.object(k, "git", return_value=subprocess.CompletedProcess([], 124, "", "timeout")):
            self.assertIsNotNone(k._main_branch_refusal(self.top, "main"), "an unread origin is no proof of a local repo")

    def test_peers_that_are_not_installed_leave_keels_own_checks(self):
        for missing in ("ask", "landed.py"):
            real = k._common().tool
            with self.subTest(missing), \
                    mock.patch.object(k._common(), "tool", side_effect=lambda name, *args: None if name == missing else real(name, *args)), \
                    mock.patch.object(k, "answer_reader", side_effect=AssertionError("not installed")):
                self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]))
                self.assertIn("absent from origin", k.landed_answer_refusal(self.top, "claude/test/nowhere", self.rel, ["D1"])[0])
                self.assertIn("needs a PR", k._main_branch_refusal(self.top, "main")[0])
                self.assertIsNone(k._main_branch_refusal(self.top, "side"))
        with mock.patch.object(k, "answer_reader", side_effect=k.AnswerGuardStop("the landing reader could not be loaded")):
            self.assertIn("could not be loaded", k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])[0])

    def test_a_save_another_host_landed_is_over_and_one_main_lacks_still_waits(self):
        def act():
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                return k.lookout_act(self.event, "test-host", [], False)
        self.landed(main_text=MEMO.replace("➤ Answer:", "➤ Answer: B"), drop=True)
        row = act()
        self.assertEqual((row["action"], row["why"]), ("skipped", "main holds the Save's words already"))
        self.assertEqual(len(self.pin["saves"]), 1)
        data = self.pin["saves"][0]["data"]
        for more in ({"items": {"D1": "A"}}, {"feedback": "one more thing"}, {"priority": "high"}, {"approve": True}):
            self.pin["saves"][0]["data"] = dict(data, **more)
            self.assertEqual(act()["action"], k.GATED, more)

    def test_a_new_pages_save_of_the_same_number_is_not_the_old_events(self):
        at = "2026-12-24T01:00:00Z"
        ev = dict(self.event, save_ats=[[1, k.epoch(at), "scratch-page"]])
        self.assertTrue(k._save_still_pending(ev))
        self.pin.pop("space")
        self.assertTrue(k._save_still_pending(dict(ev)), "a pin that names no space decides nothing")
        self.pin["space"] = "a-new-page"
        self.assertFalse(k._save_still_pending(ev))
        self.pin["saves"][0]["space"] = "scratch-page"
        self.assertTrue(k._save_still_pending(ev), "a Save carried from the lost page keeps its own space")
        self.pin["saves"][0]["at"] = "2026-12-25T01:00:00Z"
        self.assertFalse(k._save_still_pending(ev))

    def test_approve_ground_names_an_older_reader_as_a_stop(self):
        with mock.patch.object(k, "answer_reader", return_value=object()), self.assertRaisesRegex(k.Stop, "needs updating"):
            k.approve_ground(self.top, self.branch, self.rel)

    def test_a_board_answer_another_host_landed_is_delivered_and_a_different_one_waits(self):
        other = self.box / "other"
        self.cmd("clone", "-q", str(self.origin), str(other))
        there = lambda *args: self.cmd("-C", str(other), *args)
        there("checkout", "-q", self.branch)
        (other / self.rel).write_text(MEMO.replace("➤ Answer:", "➤ Answer: B"))
        there("commit", "-qam", "answer\n\nBoard-Event: answer-1")
        there("push", "-q", "origin", self.branch)
        there("checkout", "-q", "main")
        there("merge", "-q", "--squash", self.branch)
        there("commit", "-qm", "landed")
        there("push", "-q", "origin", "main", ":" + self.branch)
        self.envelope["text"] = "A"
        self.board()
        self.assertIn("absent from origin", self.state["receipts"]["answer-1"]["why"])
        self.assertNotIn("answer-1", self.state["drained"])
        self.envelope["text"] = "B"
        with mock.patch.object(k, "landed_answer_refusal", return_value=("main could not be read (x)", False)):
            self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "retry", "a failed read proves no landing")
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "pushed")
        self.assertIn("answer-1", self.state["drained"])
        with mock.patch.object(h, "read_board_state", return_value=self.state):
            self.assertEqual(h.answer_wait_cards(), [])

    def test_a_save_main_answered_once_still_waits_while_its_branch_is_unread(self):
        self.g("checkout", "-q", "main")
        (self.top / "docs").mkdir(exist_ok=True)
        (self.top / self.rel).write_text(MEMO.replace("➤ Answer:", "➤ Answer: B"))
        self.g("add", "-A")
        self.g("commit", "-qm", "an older answer")
        self.g("push", "-q", "origin", "main")
        with mock.patch.object(k, "fetch", side_effect=k.Stop("network down")), mock.patch.object(k, "page_saves_outcome"), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            self.assertEqual(k.lookout_act(self.event, "test-host", [], False)["action"], k.GATED)

    def test_a_settled_save_says_taken_after_a_pass_that_said_held(self):
        said = []
        ev = dict(self.event, save_ats=[[1, k.epoch("2026-12-24T01:00:00Z"), "scratch-page"]])

        def act(dry=False):
            with mock.patch.object(k, "page_saves_append", side_effect=said.extend), mock.patch.object(k, "pass_rows", return_value=[]):
                return k.lookout_act(ev, "test-host", [], dry)["action"]
        self.landed()
        self.assertEqual((act(), [r["outcome"] for r in said]), (k.GATED, ["held"]))
        self.landed(main_text=MEMO.replace("➤ Answer:", "➤ Answer: B"))
        self.assertEqual((act(dry=True), len(said)), ("skipped", 1))
        self.assertEqual((act(), [r["outcome"] for r in said]), ("skipped", ["held", "taken"]))

    def test_a_doc_on_main_that_is_no_utf8_stops_no_pass_and_loses_no_answer(self):
        self.landed()
        self.g("checkout", "-q", "main")
        (self.top / self.rel).write_bytes(MEMO.encode() + b"caf\xe9\n")
        self.g("commit", "-qam", "latin")
        self.g("push", "-q", "origin", "main")
        self.assert_held("needs a PR")
        with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            self.assertEqual(k.lookout_act(self.event, "test-host", [], False)["action"], k.GATED)

    def test_feedback_that_waits_for_a_landing_says_so(self):
        self.envelope.update(kind="feedback", key=self.key + "#feedback", text="one more thing")
        self.rows = [(self.envelope, True, "Sam", "demo", self.branch, self.rel, "feedback")]
        with mock.patch.object(k, "fetch", side_effect=k.Stop("network down")):
            self.board()
        self.assertTrue(self.state["receipts"]["answer-1"]["answer_wait"])
        git_dir = self.box / "wt-git"
        (git_dir / "claude").mkdir(parents=True)
        (git_dir / "claude/finishing").touch()
        with mock.patch.object(k, "plumb_where", side_effect=k.Stop("held")), mock.patch.object(k, "_branch_wt", return_value=self.top), \
                mock.patch.object(k, "worktrees", return_value=[(self.top, self.branch)]), \
                mock.patch.object(k, "holder", return_value={"session": "x"}), mock.patch.object(k, "tree_git_dir", return_value=git_dir):
            self.board()
        rec = self.state["receipts"]["answer-1"]
        self.assertIn("being landed", rec["why"])
        self.assertNotIn("answer_wait", rec)
        self.assertNotIn("answer-1", self.state["drained"])

    def test_a_repo_whose_default_branch_is_master_takes_its_answers(self):
        reader = a.helmlib._landed_mod()
        self.assertEqual(reader.main_read(str(self.top)), "main")
        self.g("branch", "-m", "main", "master")
        self.g("push", "-q", "origin", "master")
        self.cmd("--git-dir", str(self.origin), "symbolic-ref", "HEAD", "refs/heads/master")
        self.g("push", "-q", "origin", ":main")
        self.g("fetch", "-q", "--prune", "origin")
        self.assertEqual(reader.main_read(str(self.top)), "master")
        self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]))
        self.assertIn("on master", k._main_branch_refusal(self.top, "master")[0])
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "pushed")
        self.g("update-ref", "refs/remotes/origin/trunk", "refs/remotes/origin/master")
        self.g("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.assertEqual(reader.main_read(str(self.top)), "trunk")
        (self.top / ".claude").mkdir()
        (self.top / ".claude/workflow.json").write_text('{"main":"release"}')
        self.assertEqual(reader.main_read(str(self.top)), "release", "a named main decides")

    def other_questions(self):
        answered = MEMO.replace("➤ Answer:", "➤ Answer: B")
        return answered.replace("Which route?", "Which paint colour?"), answered.replace("Second", "Third")

    def test_the_same_letter_under_another_question_waits_where_the_branch_merged(self):
        for main_text in self.other_questions():
            self.landed(main_text=main_text)
            self.assert_held("needs a PR")
            self.assertNotIn("answer-1", self.state["drained"])

    def test_the_same_letter_under_another_question_waits_where_the_branch_is_gone(self):
        for main_text in self.other_questions():
            self.landed(main_text=main_text, drop=True)
            self.assert_held("absent from origin")
            self.assertNotIn("answer-1", self.state["drained"])
            self.g("push", "-q", "origin", self.branch)
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "pushed", "back on origin, the live question gets it")
        self.assertEqual(k.answers_of(self.g("show", "origin/%s:%s" % (self.branch, self.rel)))[0]["D1"], "B")

    def test_a_page_save_is_matched_by_the_question_its_page_showed(self):
        def act():
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                return k.lookout_act(self.event, "test-host", [], False)["action"]
        data = self.pin["saves"][0]["data"]
        data["sha"] = self.head
        self.g("checkout", "-q", self.branch)
        newer = MEMO.replace("Which route?", "Which paint colour?")
        (self.top / self.rel).write_text(newer)
        self.g("commit", "-qam", "another question under D1")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.landed(main_text=newer.replace("➤ Answer:", "➤ Answer: B"), drop=True)
        self.assertEqual(act(), k.GATED, "the page showed the older question")
        data["sha"] = self.head
        self.assertEqual(act(), "skipped")
        data["sha"] = "0" * 40
        self.assertEqual(act(), k.GATED, "a page commit that does not read proves nothing")
        data["sha"] = self.head
        with mock.patch.object(k, "_helmlib", return_value=None), mock.patch.dict(sys.modules, {"helmlib": None}):
            self.assertEqual(k.saves_on_main(self.top, self.branch, self.rel, self.pin["saves"]), False)

    def test_an_answer_a_held_session_put_in_is_delivered_and_a_skippers_is_not_the_owners(self):
        def act():
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                return k.lookout_act(self.event, "test-host", [], False)["action"]
        self.landed(main_text=MEMO.replace("➤ Answer:", "➤ Answer: Relayed from manager (yes item, 2026-12-24): B"), drop=True)
        self.assert_held("absent from origin")
        line = a.RELAYED_ANSWER % ("Sam", "sam, board (signed)", "2026-12-24", "B")
        self.landed(main_text=MEMO.replace("➤ Answer:", "➤ Answer: " + line), drop=False)
        self.assertEqual(act(), "skipped")
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "pushed")
        self.assertIn("answer-1", self.state["drained"])

    def test_an_item_a_page_only_sends_back_holds_no_save(self):
        def act():
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                return k.lookout_act(self.event, "test-host", [], False)["action"]

        def doc(first, second, option="First"):
            one = MEMO.replace("➤ Answer:", "➤ Answer: " + first).replace("A — First", "A — " + option)
            two = MEMO.split("\n\n", 1)[1].replace("D1 — Which route?", "D2 — Which boat?")
            return one + "\n" + two.replace("➤ Answer:", "➤ Answer: " + second)
        line = a.RELAYED_ANSWER % ("Sam", "sam, board (signed)", "2026-12-24", "B")
        data = self.pin["saves"][0]["data"]
        for first, option in ((line, "First"), ("B", "First, dropped")):
            with self.subTest(first):
                self.g("checkout", "-qB", self.branch, "main")
                (self.top / "docs").mkdir(exist_ok=True)
                (self.top / self.rel).write_text(doc(first, ""))
                self.g("add", "-A")
                self.g("commit", "-qm", "the page's doc")
                data.update(sha=self.g("rev-parse", "HEAD"), items={"D1": first, "D2": "A"})
                self.g("push", "-qf", "origin", self.branch)
                self.landed(main_text=doc(first, "", option), drop=True)
                self.assertEqual(act(), k.GATED, "main lacks D2's answer")
                self.landed(main_text=doc("A", "A", option), drop=False)
                self.assertEqual(act(), k.GATED, "main holds other words under D1")
                self.landed(main_text=doc(first, "A", option), drop=False)
                self.assertEqual(act(), "skipped")
                data["sha"] = ""
                if option != "First":   # no commit named: the branch's last copy says nothing of what the page showed
                    self.assertEqual(act(), k.GATED)

    def test_an_ask_that_breaks_as_it_loads_leaves_the_answer_waiting(self):
        broken, real = self.box / "ask", k._common().tool
        for body in ("raise AttributeError('WAITING_PREFIX')", "raise SystemExit('core missing')"):
            broken.write_text(body + "\n")
            with self.subTest(body), mock.patch.object(k, "_ANSWER_ASK", []), mock.patch.object(
                    k._common(), "tool", side_effect=lambda name, *args: broken if name == "ask" else real(name, *args)):
                self.board()
            self.assertEqual(self.state["receipts"]["answer-1"]["state"], "retry")
            self.assertIn("could not be loaded", self.state["receipts"]["answer-1"]["why"])
            self.assertNotIn("answer-1", self.state["drained"])
        broken.write_text("raise SystemExit(143)\n")
        with mock.patch.object(k, "_ANSWER_ASK", []), mock.patch.object(k._common(), "tool", return_value=broken), \
                self.assertRaises(SystemExit):
            k.answer_reader()

    def test_a_guard_read_that_fails_holds_the_answer(self):
        self.landed()
        self.g("checkout", "-q", self.branch)
        self.g("commit", "-q", "--allow-empty", "-m", "not pushed")
        self.g("checkout", "-q", "main")
        real = subprocess.run

        def stall(args, **kw):
            if "for-each-ref" in args:
                raise subprocess.TimeoutExpired(args, 1)
            return real(args, **kw)
        with mock.patch.object(a.subprocess, "run", side_effect=stall):
            self.assertIsNone(a._older_tips(self.top, self.branch, self.head, None))
        with mock.patch.object(a, "_older_tips", return_value=None):
            self.assertIn("cannot tell whether", k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])[0])
        with mock.patch.object(a, "_confirm_writer_tips", side_effect=BlockingIOError(11, "try again")):
            self.assertIn("BlockingIOError", k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])[0])
            self.board()
            self.assertEqual(self.state["receipts"]["answer-1"]["state"], "retry")
            self.assertNotIn("answer-1", self.state["drained"])
            with self.assertRaisesRegex(k.AnswerGuardStop, "saved words wait"):
                k.plumb_where(self.key)

    def test_a_branch_used_again_is_judged_by_origins_tip_not_an_old_one_here(self):
        self.landed()
        self.prs.write_text("{}")
        other = self.box / "other"
        self.cmd("clone", "-q", str(self.origin), str(other))
        there = lambda *args: self.cmd("-C", str(other), *args)
        there("checkout", "-qB", self.branch, "origin/main")
        (other / self.rel).write_text(MEMO + "\nNew work.\n")
        there("commit", "-qam", "used again")
        there("push", "-qf", "origin", self.branch)
        self.assertEqual(self.g("rev-parse", self.branch), self.head, "the old tip is still here")
        self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]))
        self.g("branch", "-m", self.branch, "kept")
        self.g("update-ref", "refs/archive/" + self.branch, self.head)
        self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]), "an archived one alike")
        there("checkout", "-q", "main")
        there("merge", "-q", "--squash", self.branch)
        there("commit", "-qm", "landed again")
        there("push", "-q", "origin", "main")
        self.assertIn("main needs a PR", k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])[0])

    def test_a_save_whose_unpushed_commit_was_lost_is_shown_until_its_words_are_on_origin(self):
        self.pin.update(saves=[], events_after=1)
        answered = MEMO.replace("➤ Answer:", "➤ Answer: B")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(answered + "\n## Open feedback\n\nMind the tide.\n")
        self.g("commit", "-qam", "answer")
        sha = self.g("rev-parse", "HEAD")
        self.g("reset", "-q", "--hard", self.head)
        self.g("checkout", "-q", "main")
        ev = dict(self.event, plumb="committed %s on %s (not pushed: remote unreachable)" % (sha[:9], self.branch))

        def act():
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                return k.lookout_act(ev, "test-host", [], False)
        row = act()
        self.assertEqual(row["action"], "card")
        self.assertIn(sha[:9], row["card"])
        self.landed(main_text=MEMO.replace("Which route?", "Which paint?").replace("➤ Answer:", "➤ Answer: B")
                    + "\n## Open feedback\n\nMind the tide.\n", drop=True)
        self.g("branch", "-D", self.branch)
        row = act()
        self.assertEqual(row["action"], "card", "the same letter under another question brings nothing back")
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        self.assertTrue(k.card_open(dict(row, ts=k.now_ts()), {"demo": self.top}), "no ref is left, and the card stands")
        with mock.patch.object(h, "_tip", return_value=(None, None)), mock.patch.object(h, "peer_lookout_rows", return_value={}), \
                mock.patch.object(h.helmlib, "branch_ended", return_value=True), mock.patch.object(h.subprocess, "run",
                    return_value=subprocess.CompletedProcess([], 0, json.dumps({"cards": [dict(row, ts=k.now_ts())]}), "")):
            self.assertEqual(len(h.lookout_cards()), 1)
        self.landed(main_text=answered)
        self.assertEqual(act()["action"], "card", "the note is not there")
        self.landed(main_text=answered + "\n## Open feedback\n\nMind the tide.\n")
        self.assertEqual(act()["action"], "skipped")

    def test_the_status_line_an_answer_restamps_makes_no_other_question(self):
        def doc(status, answer="", title="Which route?"):
            return MEMO.replace("# A route\n", "# A route\n\nStatus: %s\n" % status).replace(
                "➤ Answer:", "➤ Answer: " + answer).replace("Which route?", title)

        def act():
            with mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
                return k.lookout_act(self.event, "test-host", [], False)["action"]
        asked, done = doc("proposed — 0 of 1 decision answered"), "answered — 1 of 1 decision answered"
        self.g("checkout", "-q", self.branch)
        for text in (asked, doc(done, "B")):   # the branch's last copy holds the answer another host took in
            (self.top / self.rel).write_text(text)
            self.g("commit", "-qam", "doc")
            if text == asked:
                self.pin["saves"][0]["data"]["sha"] = self.g("rev-parse", "HEAD")
        self.envelope["hash"] = h.helmlib.doc_decisions(k, asked, {"D1"})[1]["D1"]["hash"]
        self.g("push", "-q", "origin", self.branch)
        self.landed(main_text=doc(done, "B", "Which paint?"), drop=True)
        self.assertEqual(act(), k.GATED)
        self.board()
        self.assertNotIn("answer-1", self.state["drained"])
        self.landed(main_text=doc(done, "B"), drop=False)
        self.assertEqual(act(), "skipped")
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "pushed")


if __name__ == "__main__":
    unittest.main()
