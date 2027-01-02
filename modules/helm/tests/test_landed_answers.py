"""Guard and Record tests for board and page answers after landing, using scratch Git origins and stand-ins."""
import atexit
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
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

BANNER = ("> **Record.** Current state: [docs/chart.md](chart.md). Below are the design and the decisions as they were made; "
          "an open item here is stale unless the chart says otherwise.\n\n")   # docs-index's own words (banner_text)
RECORD = MEMO.replace("\n\n", "\n\n" + BANNER, 1)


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
        self.assertIn("D1 is still open on main", self.state["receipts"]["answer-1"]["why"])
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

    def test_ambiguous_brief_is_held_without_post_landing_proof(self):
        self.g("checkout", "-q", self.branch)
        brief = self.top / "docs/handoff/2026-12-26-orig.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Orig\n\nBuild orig.\n")
        self.g("add", ".")
        self.g("commit", "-qm", "original brief before landing")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed()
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
                mock.patch.object(a, "new_brief", side_effect=AssertionError("must not call new_brief on 0 budget")), \
                mock.patch.object(a, "new_briefs", side_effect=AssertionError("must not call new_briefs on 0 budget")):
            v0, why0 = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=0)
        self.assertEqual(v0, "unknown")
        self.assertIn("timed out", why0)
        seen_tmo = []
        def slow_dep(*args, **kwargs):
            time.sleep(0.4)
            return ("waiting", "not on origin/main yet")
        real_tips = a.origin_tips
        def spy_tips(top, refs, timeout=30, deadline=None):
            seen_tmo.append(timeout)
            return real_tips(top, refs, timeout=timeout, deadline=deadline)
        with mock.patch.object(a.helmlib, "dep_landed", side_effect=slow_dep), \
                mock.patch.object(a, "origin_tips", side_effect=spy_tips):
            a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=5.0)
        self.assertEqual(len(seen_tmo), 1)
        self.assertGreater(seen_tmo[0], 0)
        self.assertLess(seen_tmo[0], 4.7)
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
        for main_text, phrase in zip(self.other_questions(), ("title changed on main", "answered already on main")):
            self.landed(main_text=main_text)
            self.assert_held(phrase)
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


    def write_doc(self, text, branch=None, push=True, path=None):
        """TEXT committed at the doc's path (or PATH) on BRANCH, main checked out again after."""
        self.g("checkout", "-q", branch or self.branch)
        f = self.top / (path or self.rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        self.g("add", "-A")
        self.g("commit", "-qm", "doc")
        if push:
            self.g("push", "-q", "origin", branch or self.branch)
        self.g("checkout", "-q", "main")
        a._LANDED.clear()
        return self.g("rev-parse", branch or self.branch)

    def write_record(self, text=RECORD, push=True):
        """TEXT on the branch, whose fork from main held the doc as a Record already: its questions are history there."""
        self.write_doc(RECORD, branch="main")
        self.g("checkout", "-q", self.branch)
        self.g("merge", "-q", "-s", "ours", "-m", "main", "main")
        return self.write_doc(text, push=push)

    def assert_record(self, on=""):
        """Both surfaces refuse without a card, keep the words, and move no ref."""
        refs = lambda: self.cmd("--git-dir", str(self.origin), "for-each-ref", "--format=%(refname) %(objectname)")
        before = refs()
        self.board()
        rec = self.state["receipts"]["answer-1"]
        self.assertEqual((rec["state"], rec["answer_wait"]), ("retry", False))
        self.assertIn(self.rel + on + " is a Record", rec["why"])
        self.assertNotIn("answer-1", self.state["drained"])
        with mock.patch.object(h, "read_board_state", return_value=self.state):
            self.assertEqual(h.answer_wait_cards(), [])
        with self.assertRaises(k.AnswerGuardStop) as cm:
            k.plumb_where(self.key)
        self.assertTrue(cm.exception.historical)
        with mock.patch.object(k, "page_saves_outcome", side_effect=AssertionError("a Record is silent")), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            row = k.lookout_act(self.event, "test-host", [], False)
        self.assertEqual(row["action"], "skipped")
        self.assertNotIn("card", row)
        self.assertTrue(row["record"], "looked at again, should the doc ask anew")
        self.assertEqual(self.pin["saves"][0]["data"]["items"]["D1"], "B")
        self.assertEqual(refs(), before)
        return row

    def test_record_banner_is_a_live_quote_in_the_docs_head_alone(self):
        for lead in ("", " ", "  ", "   "):
            self.assertTrue(k.record_banner(MEMO.replace("\n\n", "\n\n" + lead + BANNER, 1)), repr(lead))
        for lead in ("- a list\n\n", "-\titem\n\n  "):
            self.assertTrue(k.record_banner(lead + BANNER + MEMO), lead)
        for text in ("    " + BANNER + MEMO, "```md\n" + BANNER + "```\n\n" + MEMO, "<!--\n" + BANNER + "-->\n" + MEMO,
                     "> " + BANNER + MEMO, "- an example:\n\n  " + BANNER + MEMO, "1. an example\n   " + BANNER + MEMO,
                     "`" + BANNER.strip() + "`\n\n" + MEMO, MEMO + "\n" + BANNER, MEMO.replace("  - A — First", "  " + BANNER + "  - A — First"),
                     BANNER.replace("Record.", "Records.") + MEMO, MEMO):
            self.assertFalse(k.record_banner(text), text)
        self.assertEqual([i["id"] for i in k.parse(RECORD)[1]], ["D1"], "parse is left as it was")

    def test_the_banner_every_landing_stamps_retires_no_question(self):
        index = load("landed_answers_index", ROOT / "modules/atlas/bin/docs-index")
        chart, plain = (index.banner_text("docs/route.md", c) + " · review: unseen\n\n" for c in ("docs/chart.md", None))
        self.assertTrue(k.record_banner(chart + MEMO))
        self.assertTrue(k.record_banner(chart.replace("; an open item here", ";\n> an open item\n> here") + MEMO), "wrapped by hand")
        for text in (plain + MEMO, plain + "Quoted: an open item here is stale\n\n" + MEMO):
            self.assertFalse(k.record_banner(text))
            self.assertEqual([i["id"] for i in a.open_items(k, text)], ["D1"])
        for word, history in (("proposed", False), ("answered", False), ("building", False), ("blocked", False),
                              ("built", True), ("measured", True), ("superseded", True)):
            text = "# A route\n\n%sStatus: %s — a plan\n\n%s" % (chart, word, MEMO.split("\n\n", 1)[1])
            self.assertEqual(k.record_banner(text), history, word)

    def test_a_record_asks_nothing_in_the_poll_the_lists_or_the_team_and_subscribed_reads(self):
        closed = []
        self.assertEqual([i["id"] for i in a.open_items(k, MEMO)], ["D1"])
        self.assertEqual((a.open_items(k, RECORD, resolved=closed), closed), ([], []), "asked by nobody, and closed by no reply")
        (self.top / "docs").mkdir(exist_ok=True)
        doc = self.top / self.rel
        pin = dict(self.pin, team="t-crew", team_space="scratch-page")
        for text, n in ((MEMO, 1), (RECORD, 0)):
            doc.write_text(text)
            with mock.patch.object(k, "memo_files", return_value=[(doc, "demo")]), \
                    mock.patch.object(k, "backlog_branch_memos", return_value=[]):
                self.assertEqual(k.list_memos(self.box, limit=0)[0]["open"], n)
                self.assertEqual([r["kind"] for r in k.open_memos(self.box)], ["decisions"] * n)
            doc.write_text(text.replace("# A route\n", "# A route\n\nStatus: open — still to sail\n"))
            with mock.patch.object(k, "memo_files", return_value=[(doc, "demo")]):
                self.assertEqual([r["kind"] for r in k.open_memos(self.box)], ["decisions" if n else "open"])
            doc.unlink()
            if not n:
                self.write_record()
            with mock.patch.object(k, "repo_tops", return_value={"demo": self.top}), \
                    mock.patch.object(k, "team_pin_foreign", return_value=False), \
                    mock.patch.object(k, "drain_due_ts", return_value=time.time()), \
                    mock.patch.object(k, "subs_rows", return_value=[{"doc": self.key, "at": time.time()}]):
                want = {self.key: ["D1"]} if n else {}
                self.assertEqual(k.team_asks({}, {self.key: pin}), want)
                self.assertEqual(k.sub_asks({}, {self.key: self.pin}, "test-host"), want)
                self.assertEqual(k._doc_open_d(text), {"D1"} if n else set())

    def test_a_relayed_ask_on_a_record_leaves_the_view_and_the_ship_keeps_it(self):
        doc = self.box / "route.md"
        def ship():
            return {"id": "test-ship", "totals": {}, "tasks": [{"id": "S1", "status": "relayed", "blockers": ["open ask %s#D1" % self.rel],
                    "asks": [{"ref": self.rel + "#D1", "doc": str(doc), "open": True}, {"ref": "x#D2", "open": True}]}]}
        for text, shown in ((None, True), (MEMO, True), (RECORD, False)):
            if text:
                doc.write_text(text)
            raw = ship()
            view = h.plan_view(raw, public=False)
            task = view["tasks"][0]
            self.assertEqual([x["open"] for x in task["asks"]], [shown, True], "a row a place, as public()'s copy is paired")
            self.assertEqual((task["status"], view["totals"]["open_asks"]), ("relayed", 1 + shown))
            self.assertEqual("open ask %s#D1" % self.rel in task["blockers"], shown)
            self.assertEqual(raw, ship())

    def test_a_relayed_ask_on_a_record_raises_no_stall(self):
        tick = load("stalls_tick", ROOT / "modules/helm/bin/stalls_tick.py")
        doc, sk = self.box / "route.md", mock.Mock(OWNER_PROGRESS=("gate",), OWNER_MODES=("ask",))
        sk.ask_mode.return_value = "ask"
        ship = {"tasks": [{"id": "S1", "status": "relayed", "deps": [], "asks": [{"ref": self.rel + "#D1", "doc": str(doc), "open": True}]}]}
        for text, chased in ((MEMO, 1), (RECORD, 0)):
            doc.write_text(text)
            out, answered, given = {}, set(), []
            with mock.patch.object(tick.helmlib, "state", return_value=ship):
                tick._ship_wanted1(out, "ship-1", {}, "test-host", time.time(), sk, answered=answered, document_answers=given)
            self.assertEqual((len(out), len([k_ for k_ in answered if '"ask"' in str(k_) or "ask" in str(k_)]), given), (chased, 1 - chased, []))

    def test_a_relayed_ask_whose_worktree_is_gone_is_judged_at_origin(self):
        ask = {"ref": self.rel + "#D1", "doc": str(self.box / "gone/route.md"), "open": True}
        task = {"repo": str(self.top), "branch": self.branch}
        self.assertFalse(sys.modules["asklib"].ask_on_record(task, ask))
        self.write_doc(RECORD, branch="main")
        self.assertFalse(sys.modules["asklib"].ask_on_record(task, ask), "the live branch still asks")
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        self.assertTrue(sys.modules["asklib"].ask_on_record(task, ask))
        self.assertFalse(sys.modules["asklib"].ask_on_record({}, ask))

    def test_a_relayed_ask_whose_branch_landed_is_judged_on_main_while_its_ref_stands(self):
        ask = {"ref": self.rel + "#D1", "doc": str(self.box / "gone/route.md"), "open": True, "ask_head": self.head}
        task = {"repo": str(self.top), "branch": self.branch}
        on_record = sys.modules["asklib"].ask_on_record
        self.landed()
        self.assertFalse(on_record(task, ask), "main still asks")
        self.landed(main_text=RECORD)
        self.g("rev-parse", "refs/remotes/origin/" + self.branch)
        self.assertTrue(on_record(task, ask))
        self.prs.write_text("{}")
        with mock.patch.object(sys.modules["asklib"], "_ask_branch_landed", return_value=False):
            self.assertFalse(on_record(task, ask), "no proof, so the branch's own question stands")

    def test_a_record_page_reads_as_history_and_offers_no_answer(self):
        text = RECORD.replace("➤ Answer:", "➤ Answer: B, as it was") + "\n## Open feedback\n\n**Sam:** Keep this history.\n"
        sheep = {"rel": self.rel, "sha": "a" * 40, "branch": self.branch, "read": "", "edit": "", "site": "https://example.org/p", "receipt": None}
        controls = ("<textarea", 'id="save"', 'data-letter="', 'id="feedback"', "window.MEMO")
        for meta in (None, sheep):
            live, _ = k.render_form(text.replace(BANNER, ""), "route.md", sheep=meta, draw=False)
            page, ctx = k.render_form(text, "route.md", sheep=meta, draw=False)
            for word in controls:
                self.assertIn(word, live)
                self.assertNotIn(word, page)
            for word in ("Which route?", "B, as it was", "Keep this history.", "its questions are closed", 'id="toc"', 'id="scrim"'):
                self.assertIn(word, page)
        self.assertTrue(ctx["ss"], "each block still takes a comment")
        for why in (None, "main already holds this doc."):   # Approve (keel-approve-split S3): neither its button nor why there is none
            asked = dict(sheep, approve={"why": why, "next": ""})
            for word, body in ((True, text.replace(BANNER, "")), (False, text)):
                page = k.render_form(body, "route.md", sheep=asked, draw=False)[0]
                self.assertEqual('id="noapprove"' in page, word, why)
                self.assertEqual('id="approve"' in page, word and why is None, why)
        plan = "\n## Action plan\n\n- **S1 — Sail** — go · after: D1 · status: not started\n\n## Open feedback"
        page = k.render_form(text.replace("\n## Open feedback", plan), "route.md", draw=False)[0]
        self.assertIn('<span class="kp-dep ok">D1 ✓</span>', page, "an answered decision holds no step")
        merged, _ = k.merge(text, {"items": {"D1": "A"}, "comments": [], "feedback": ""})
        self.assertEqual(k.parse(merged)[1][0]["answer"], "A", "a merge reads the same items as before")

    def test_a_record_on_a_live_branch_keeps_the_words_without_a_card(self):
        self.write_record()
        self.assert_record()
        self.g("push", "-q", "origin", ":" + self.branch)
        self.assert_record()

    def test_a_record_made_here_and_not_pushed_is_held_at_the_write(self):
        self.write_record(push=False)
        with self.assertRaises(k.AnswerGuardStop) as cm:
            k.plumb_where(self.key)
        self.assertTrue(cm.exception.historical)
        self.g("checkout", "-q", self.branch)
        with self.pull_road([{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}]):
            with self.assertRaises(k.AnswerGuardStop) as cm:
                k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
            self.assertTrue(cm.exception.historical)
            self.assertEqual((len(REAL_PINS()[self.key]["saves"]), (self.top / self.rel).read_text()), (1, RECORD))

    @contextlib.contextmanager
    def pull_road(self, saves, comments=()):
        """A page of SAVES and COMMENTS (comment_threads' shape) that a real sheep_pull reads, with no room behind it."""
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        sheep_dir = self.box / "sheep-record"
        sheep_dir.mkdir(exist_ok=True)
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS), \
                mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                mock.patch.object(k, "comment_threads", return_value=list(comments)), \
                mock.patch.object(k, "drain_saves", return_value=[]), mock.patch.object(k, "push_receipt", return_value="ok"), \
                mock.patch.object(k, "lookout_log"), mock.patch.object(k, "team_owner_viewer", return_value=True), \
                mock.patch.object(k, "wake_answer_park", side_effect=AssertionError("must not wake park")):
            k.update_pin(self.key, lambda _: {"repo_path": str(self.top), "space": "scratch-page", "saves": saves})
            yield

    def test_a_comment_on_a_records_page_is_taken_in_and_an_old_answer_is_not(self):
        self.write_record()
        def thread(n, anchor, text):
            return {"id": n, "anchor": anchor, "text": text, "at": "2026-12-24T01:00:00Z", "resolved": False, "replies": [],
                    "who": "Sam", "via": None}
        with mock.patch.object(k, "own_words", return_value=True), self.pull_road(
                [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}],
                [thread("c1", None, "Keep this for the next design."), thread("c2", "D1", "B")]):
            self.assertEqual(k.sheep_pull(self.key, write=True, plumb=True, wake_park=False), 0)
            text = self.g("show", self.branch + ":" + self.rel)
            self.assertIn("Keep this for the next design.", text)
            self.assertFalse(k.parse(text)[1][0]["answer"])
            self.assertEqual(len(REAL_PINS()[self.key]["saves"]), 1, "the old answer waits on the pin")
            self.assertEqual(self.g("rev-parse", self.branch), self.g("rev-parse", "origin/" + self.branch))

    def thread(self, n, anchor, text, **kw):
        return dict({"id": n, "anchor": anchor, "text": text, "at": "2026-12-24T01:00:00Z", "resolved": False, "replies": [],
                     "who": "Sam", "via": None, "bot": False}, **kw)

    def test_a_d_item_thread_that_waits_for_nothing_stops_no_pull_of_a_record(self):
        self.write_record()
        for n, (extra, pin, stops) in enumerate((
                ({}, {}, True), ({}, {"taken": ["c1"]}, False), ({"resolved": True}, {"resolved_seen": ["c1"]}, False),
                ({}, {"talking": ["c1"]}, False))):
            threads = [self.thread("c1", "D1", "B", **extra)]
            with mock.patch.object(k, "own_words", return_value=True), self.pull_road([], threads):
                k.update_pin(self.key, lambda p: dict({f: v for f, v in p.items() if f not in ("taken", "talking")}, **pin))
                if stops:
                    with self.assertRaises(k.AnswerGuardStop) as cm:
                        k.sheep_pull(self.key, write=True, plumb=True, wake_park=False)
                    self.assertTrue(cm.exception.historical)
                else:
                    self.assertEqual(k.sheep_pull(self.key, write=True, plumb=True, wake_park=False), 0, n)
        said = io.StringIO()
        with mock.patch.object(k, "own_words", return_value=True), contextlib.redirect_stdout(said), self.pull_road(
                [], [self.thread("c1", "D1", "B"), self.thread("c2", None, "How far is it?")]):
            k.update_pin(self.key, lambda p: dict(p, taken=["c1"], talking=["c2"]))
            self.assertEqual(k.sheep_pull(self.key, write=True, plumb=True, wake_park=False), 0)
        self.assertIn("talking: [c2] How far is it?", said.getvalue())

    def test_a_comment_on_a_record_never_pushed_is_taken_in(self):
        self.branch = "claude/test/unpushed"
        self.key = "demo@%s:%s" % (self.branch, self.rel)
        self.g("branch", self.branch)
        self.write_record(push=False)
        guard = lambda **kw: k.landed_answer_refusal(self.top, self.branch, self.rel, **kw)
        self.assertIsNone(guard(unpublished_ok=True, record_ok=True))
        for kw in ({"unpublished_ok": True}, {"record_ok": True}):
            self.assertTrue(guard(**kw)[1], kw)
        self.g("checkout", "-q", self.branch)
        with mock.patch.object(k, "own_words", return_value=True), mock.patch.object(k, "session_takein", side_effect=lambda p, old, new, *_: (
                p.write_text(new), (None, "stand-in"))[1]), self.pull_road([], [self.thread("c1", None, "Keep this one.")]):
            self.assertEqual(k.sheep_pull(str(self.top / self.rel), write=True, plumb=False, wake_park=False), 0)
        self.assertIn("Keep this one.", (self.top / self.rel).read_text())
        self.g("checkout", "-q", "--", ".")
        self.g("push", "-qu", "origin", self.branch)
        self.g("push", "-q", "origin", ":" + self.branch)
        self.assertTrue(guard(unpublished_ok=True, record_ok=True)[1], "origin let it go: its last copy here says so")

    def test_a_save_left_by_a_pull_that_took_a_comment_is_no_hail(self):
        self.write_record(push=False)   # origin's copy still asks, so the first look lets the event by
        live = {"session_id": "sess-1", "state": "idle", "branch": self.branch, "repo": str(self.top)}
        save = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "B"}}}
        with mock.patch.object(k, "own_words", return_value=True), mock.patch.object(k, "pass_rows", return_value=[]), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), mock.patch.object(k, "take_wait", return_value=None), \
                mock.patch.object(k, "run_where", return_value=("here", "live", live)), \
                mock.patch.object(k, "page_saves_outcome", side_effect=AssertionError("a Record is silent")), \
                self.pull_road([save], [self.thread("c1", None, "Keep this too.")]), \
                mock.patch.object(k, "wake_answer_park", return_value=1):
            row = k.lookout_act(self.event, "test-host", [], False)
            self.assertEqual(len(REAL_PINS()[self.key]["saves"]), 1)
        self.assertEqual((row["action"], row["record"]), ("skipped", True), row)
        self.assertNotIn("plumb", row, "a committed plumb would read as the Save on its branch")
        self.assertIn("is a Record", row["why"])
        self.assertIn("Keep this too.", self.g("show", self.branch + ":" + self.rel))

    def test_the_hill_counts_no_open_question_of_a_record(self):
        doc = self.box / "hill.md"
        for text, want in ((MEMO, (0, 1)), (RECORD, (0, 0)), (RECORD.replace("➤ Answer:", "➤ Answer: B"), (1, 1))):
            doc.write_text(text)
            self.assertEqual(h.doc_decision_counts([str(doc)]), want)

    def test_a_record_on_main_closes_a_landed_or_deleted_branchs_question(self):
        self.landed(main_text=RECORD)
        self.assert_record(on=" on main")
        row = dict(self.event, doc="demo@%s:%s" % (k.LANDED, self.rel), branch=k.LANDED)
        with mock.patch.object(k, "pass_rows", return_value=[]):
            self.assertEqual(k.lookout_act(row, "test-host", [], False)["action"], "skipped")
        self.state.update(receipts={}, drained={})
        self.landed(main_text=RECORD + "\n", drop=True)
        self.assert_record(on=" on main")   # the local and tracking copies still ask

    def test_a_git_that_will_not_start_leaves_the_main_verdict_waiting(self):
        with mock.patch.object(k, "git", side_effect=OSError("no git")):
            why, historical = k._main_branch_refusal(self.top, "side", self.rel)
        self.assertTrue(k._is_temp_answer_why(why), why)
        self.assertFalse(historical)

    def test_a_record_met_past_the_first_look_is_skipped_too(self):
        stop = ("docs/route.md is a Record; saved words wait", True)
        with mock.patch.object(k, "pass_rows", return_value=[]), mock.patch.object(k, "lookout_take", return_value=(None, None)), \
                mock.patch.object(k, "page_saves_outcome", side_effect=AssertionError("a Record is silent")):
            rows = []
            live = {"session_id": "sess-1", "state": "idle", "branch": self.branch, "repo": str(self.top)}
            with mock.patch.object(k, "run_where", return_value=("here", "live", live)), mock.patch.object(k, "take_wait", return_value=None), \
                    mock.patch.object(k, "landed_answer_refusal", return_value=None), \
                    mock.patch.object(k, "sheep_pull", side_effect=k.AnswerGuardStop(stop[0], historical=True)):
                rows.append(k.lookout_act(self.event, "test-host", [], False))
        self.assertEqual([(r["action"], r["record"]) for r in rows], [("skipped", True)])

    def test_a_path_outside_the_repo_is_missing_and_never_awaited(self):
        for rel in ("/etc/passwd", "../../etc/passwd"):
            self.assertEqual(k._read_git_blob(self.top, "refs/remotes/origin/" + self.branch, rel), ("missing", ""))
            self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, rel))

    def test_an_unread_doc_on_a_live_branch_waits(self):
        with mock.patch.object(k, "_read_git_blob", return_value=("unread", "timed out")):
            why, historical = k.landed_answer_refusal(self.top, self.branch, self.rel)
        self.assertTrue(k._is_temp_answer_why(why), why)
        self.assertFalse(historical)

    def test_a_record_on_main_for_a_branch_gone_unproved(self):
        self.write_doc(RECORD, branch="main")
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        with mock.patch.object(a, "branch_landed", return_value=("unknown", "no PR read")):
            self.assertEqual(k.landed_answer_refusal(self.top, self.branch, self.rel)[1], True)

    def test_a_stand_waits_for_nothing_on_a_record(self):
        self.write_record()
        self.g("checkout", "-q", self.branch)
        with mock.patch.object(k, "locate", return_value=(self.top / self.rel, self.top, self.branch, self.rel, "o/r")), \
                mock.patch.object(k, "fetch", return_value=None):
            st = k.stand_status(str(self.top / self.rel))
            self.assertEqual((st["verdict"], st["standable"], st["unstandable"]), ("answered", [], []))
            for word in ("no", "yes"):
                (self.top / self.rel).write_text(RECORD.replace("Reversible: yes", "Reversible: " + word))
                self.g("commit", "-qam", "stood", "-m", k.STOOD_TRAILER)
                for now in (False, True):
                    st = k.stand_status(str(self.top / self.rel), at_once=now)
                    self.assertEqual((st["verdict"], st["unanswered"], st["standable"]), ("stood", 0, []), (word, now))

    def test_a_record_on_main_says_nothing_of_a_live_branch(self):
        self.write_doc(RECORD, branch="main")
        self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel))

    def test_an_answer_committed_to_a_record_wakes_nobody_and_a_request_still_does(self):
        self.write_record()
        event = dict(self.event, view=(self.top, "refs/remotes/origin/" + self.branch))
        with mock.patch.object(k, "run_where", return_value=("queued", "a run is queued", None)), \
                mock.patch.object(k, "pass_rows", return_value=[]):
            for kind, skipped in (("answer", True), ("request", False), ("talk", False), ("comment", False)):
                row = k.lookout_act(dict(event, kind=kind, id=kind + ":1"), "test-host", [], False)
                self.assertEqual(row["action"] == "skipped", skipped, kind)

    def test_a_stale_approve_of_a_record_is_told_no_and_its_words_wait(self):
        text = RECORD.replace("➤ Answer:", "➤ Answer: B")
        self.assertIn("is a Record", k.approvable(text, self.rel, self.branch))
        ev = {"rel": self.rel, "at": time.time(), "read": {"text": text, "open": set(), "ended": False}}
        for data in ({"approve": True}, {"approve": True, "feedback": "and this"}):
            row = k._approve_by_read(dict(ev, read=dict(ev["read"], ground={"main": None, "dropped": False})), {"data": data}, "test-host", True)
            self.assertEqual(row["verdict"], "refused")
            self.assertIn("is a Record", row["why"])
        tip, out = self.write_doc(text), {}
        old = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": {"items": {"D1": "A"}}}
        with self.pull_road([old, {"seq": 2, "at": "2026-12-24T01:01:00Z", "from": "Sam", "data": {"approve": True, "seal": k.seal(text)}}]):
            self.assertEqual(k.sheep_pull(self.key, write=True, plumb=True, out=out), 0)
            self.assertEqual([sv["seq"] for sv in REAL_PINS()[self.key]["saves"]], [1], "an older answer stops no refusal, and waits")
        self.assertEqual([(v, "is a Record" in why) for v, why in out["approves"]], [("refused", True)])
        self.assertEqual((self.g("rev-parse", self.branch), self.g("rev-parse", "origin/" + self.branch)), (tip, tip), "nothing stamped")
        ev.update(top=self.top, branch=self.branch, doc=self.key, id="approve-save:1", items=["D1"])
        self.write_record(text + "\n")
        old = {"seq": 1, "data": {"items": {"D1": "A"}}}
        ground = {"main": None, "dropped": False}
        judged = lambda sv, **kw: k._approve_by_read(dict(ev, read=dict(ev["read"], ground=ground, **kw)), sv, "test-host", True)
        self.assertEqual(judged(old)["action"], "skipped")
        words = {"seq": 1, "data": {"items": {}, "feedback": "Keep the harbour note."}}
        self.assertIsNone(judged(words), "words that answer nothing go on")
        ground = {"main": text, "dropped": False}
        self.assertEqual(judged(words, ended=True)["action"], "would refuse", "and are carded where the branch ended")

    def test_old_format_record_pages_are_redrawn_unasked(self):
        self.write_record()
        fig = self.write_doc("<svg/>", path="docs/route/chart.svg")   # the version sheep_blob names
        base = self.g("rev-parse", self.branch + "~1")
        pin = dict(self.pin, saves=[], url="https://example.org/p", sha=fig, branch=self.branch)
        drawn = []

        def redraw(pinned, text_ok=True, **kw):
            del drawn[:]
            with mock.patch.object(k, "repo_tops", return_value={"demo": self.top}), mock.patch.object(k, "pass_rows", return_value=[]), \
                    mock.patch.object(k, "sheep_blob", side_effect=lambda key, ref, gd=None, unasked=False: drawn.append(key) or ("u", fig, True)):
                k.lookout_redeploy({}, pinned, False, **kw)
            return list(drawn)
        for fmt in (26, 27):
            self.assertEqual(redraw({self.key: dict(pin, fmt=fmt)}), [self.key], fmt)
            self.assertEqual(redraw({self.key: dict(pin, fmt=fmt, sha=base)}), [self.key], "a newer figure alone")
        old = dict(pin, fmt=27)
        self.assertEqual(redraw({self.key: dict(pin, fmt=k.PAGE_FMT)}), [], "drawn as history already")
        for other in (dict(old, moved_to="demo@main:x"), dict(old, from_line=True), dict(old, team="t", checkout="/elsewhere"),
                      dict(old, sha="f" * 40), dict(old, url="")):
            self.assertEqual(redraw({self.key: other}), [], other)
        self.assertEqual(redraw({self.key: old, "demo@main:" + self.rel: dict(old, sha="")}), [], "two pins hold the page")
        self.assertEqual(redraw({self.key: old}, only={"demo@x:y"}), [])
        self.assertEqual(redraw({self.key: old}, skip={self.key}), [])
        many = {self.key + "-%02d" % n: dict(old, space="page-%d" % n) for n in range(12)}
        seen = set()
        with mock.patch.object(k, "_blobs_at", side_effect=lambda top, specs: [("x", RECORD)] * len(specs)), \
                mock.patch.object(k, "_record_at", return_value=True), mock.patch.object(k, "pin_drawn_here", return_value=True), \
                mock.patch.object(k, "origin_view", return_value=(self.top, "x")):
            for minute in range(12):
                with mock.patch.object(k, "now_ts", return_value=60.0 * minute):
                    turn = k.record_pages(many, {"demo": self.top})
                self.assertEqual(len(turn), k.RECORD_PAGES_MAX)
                seen |= turn
        self.assertEqual(seen, set(many), "each page has its turn")
        ahead = self.write_doc("<svg><g/></svg>", push=False, path="docs/route/chart.svg")
        self.assertEqual(redraw({self.key: dict(old, sha=ahead)}), [], "the page shows a figure origin lacks")
        self.landed(drop=True)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        self.assertEqual(redraw({self.key: old}), [], "its source is gone: the static copy stands")
        self.assertEqual(redraw({"demo@main:" + self.rel: old}), [], "no Record")

    FEEDBACK = {"items": {"D1": ""}, "comments": [], "feedback": "Keep the harbour note."}

    def save(self, data, seq=1):
        return {"seq": seq, "at": "2026-12-24T01:00:00Z", "from": "Sam", "data": data}

    def act_idle(self, saves, threads=(), **event):
        """(row, what the page was told, Saves left on the pin) of one Save event with an idle session on the branch here."""
        live, told = {"session_id": "sess-1", "state": "idle", "branch": self.branch, "repo": str(self.top)}, []
        with mock.patch.object(k, "own_words", return_value=True), mock.patch.object(k, "pass_rows", return_value=[]), \
                mock.patch.object(k, "lookout_take", return_value=(None, None)), mock.patch.object(k, "take_wait", return_value=None), \
                mock.patch.object(k, "run_where", return_value=("here", "live", live)), \
                mock.patch.object(k, "hail_session", return_value={"verdict": "delivered", "road": "test"}), \
                mock.patch.object(k, "page_saves_outcome", side_effect=lambda ev, plumb, res: told.append(plumb)), \
                self.pull_road(saves, threads), mock.patch.object(k, "wake_answer_park", return_value=1):
            row = k.lookout_act(dict(self.event, **event), "test-host", [], False)
            return row, told, [sv["seq"] for sv in REAL_PINS()[self.key].get("saves") or []]

    def test_feedback_saved_on_a_record_is_taken_in_or_carded(self):
        self.write_record()
        doc = lambda: self.g("show", self.branch + ":" + self.rel)
        row, told, left = self.act_idle([self.save(self.FEEDBACK)], items=[])
        self.assertIn("Keep the harbour note.", doc())
        self.assertNotIn("record", row)
        self.assertIn("(pushed)", row["plumb"])
        self.assertEqual(left, [])
        row, told, left = self.act_idle([self.save({"items": {"D1": "B"}}), self.save(dict(self.FEEDBACK, feedback="And the chart."), 2)],
                                       id="save:scratch-page:2", seqs=[1, 2])
        self.assertIn("And the chart.", doc(), "an old answer beside it holds nothing back")
        self.assertEqual((left, k.parse(doc())[1][0]["answer"]), ([1], ""))
        row, told, left = self.act_idle([self.save(dict(self.FEEDBACK, items={"D1": "B"}))])
        self.assertEqual((row["action"], row["record"], len(told), left), ("skipped", True, 1, [1]), "one Save with both waits, and says so")
        self.assertIn("the other words", told[0])
        self.g("checkout", "-q", self.branch)
        with mock.patch.object(k, "own_words", return_value=True), self.pull_road([self.save(dict(self.FEEDBACK, feedback="By hand."))]):
            self.assertEqual(k.sheep_pull(str(self.top / self.rel), write=True, plumb=False, wake_park=False), 0)
        self.assertIn("By hand.", (self.top / self.rel).read_text())

    def test_feedback_for_a_landed_record_keeps_the_card(self):
        self.landed(main_text=RECORD)
        row, told, left = self.act_idle([self.save(self.FEEDBACK)], items=[])
        self.assertEqual((row["action"], left), (k.GATED, [1]))
        self.assertIn("needs a PR", row["card"])
        self.assertEqual(len(told), 1)
        self.assertNotIn("old questions", row["card"])

    def test_a_comments_commit_that_did_not_push_is_told_though_a_save_waits(self):
        self.write_record(push=False)
        hook = self.origin / "hooks/pre-receive"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\ncat > /dev/null\necho no >&2\nexit 1\n")
        hook.chmod(0o755)
        self.cmd("--git-dir", str(self.origin), "config", "core.hooksPath", str(hook.parent))
        row, told, left = self.act_idle([self.save({"items": {"D1": "B"}})], [self.thread("c1", None, "Keep this too.")])
        self.assertIn("not pushed", row.get("plumb", ""), row)
        self.assertNotEqual(row["action"], "skipped")
        self.assertEqual((left, len(told)), ([1], 1))

    def test_an_unasked_redraw_never_makes_a_new_page(self):
        tip, room = self.write_record(), self.box / "cli"
        room.mkdir()
        cli, log = room / "spacesheep", room / "log"
        cli.write_text("#!/bin/sh\necho \"$*\" >> '%s'\ncase \"$*\" in *sp-gone*) echo '✗ space not found' >&2; exit 1;; esac\n"
                       "echo '{\"uuid\": \"sp-new\", \"url\": \"https://example.org/new\"}'\n" % log)
        cli.chmod(0o755)
        class Room:
            def __init__(self, *args, timeout=20, **kwargs): self.timeout = timeout
            def call(self, name, args): return {"events": [], "next_after": 0}
        pin = {"repo_path": str(self.top), "repo": str(self.top), "space": "sp-gone", "url": "https://example.org/old", "sha": tip,
               "fmt": 27, "branch": self.branch}
        with mock.patch.dict(os.environ, {"MEMO_SHEEP_BIN": str(cli), "SPACESHEEP_KEY": "k"}), mock.patch.object(k, "SHEEP_STATE", room), \
                mock.patch.object(k, "pins", side_effect=REAL_PINS), mock.patch.object(k, "repo_tops", return_value={"demo": self.top}), \
                mock.patch.object(k, "pass_rows", return_value=[]), mock.patch.object(k, "Mcp", Room):
            k.update_pin(self.key, lambda _: pin)
            out = k.lookout_redeploy({}, REAL_PINS(), False)
            self.assertIn("not redeployed", out[0])
            self.assertIn("sp-gone", log.read_text())
            self.assertEqual({f: REAL_PINS()[self.key].get(f) for f in pin}, pin)

    def test_the_poll_the_stand_and_both_landing_readers_agree_on_a_records_questions(self):
        hand = load("landed_answers_handover", ROOT / "modules/wharf-runs/bin/handover.py")
        fin = load("landed_answers_autofinish", ROOT / "modules/wharf-runs/bin/autofinish")
        fin.MEMO = str(ROOT / "modules/keel/bin/keel")
        second = "\n" + MEMO.split("\n\n", 1)[1].replace("D1 — Which route?", "D2 — Which boat?")
        plain = MEMO.replace("\n\n", "\n\n> **Record.** No chart yet — the map says where the newest state is.\n\n", 1)
        moved = "docs/record/route.md"
        for n, (was, path, now, ids) in enumerate((
                (RECORD, self.rel, RECORD + second, ["D2"]), (plain, self.rel, RECORD, ["D1"]), (None, self.rel, RECORD, ["D1"]),
                (RECORD, moved, RECORD, []), (plain, moved, RECORD, ["D1"]),
                (RECORD, self.rel, RECORD.replace("# A route", "# A route again"), []),
                (RECORD, self.rel, RECORD.replace("Which route?", "Sell the boat?"), ["D1"]),
                (RECORD.replace("➤ Answer:", "➤ Answer: B"), self.rel, RECORD, ["D1"]))):
            for rev in ("yes", "no"):
                self.g("checkout", "-q", "main")
                self.g("rm", "-rqf", "--ignore-unmatch", "docs")
                (self.top / "docs").mkdir(exist_ok=True)
                (self.top / "note").write_text("%d%s" % (n, rev))
                if was:
                    (self.top / self.rel).write_text(was)
                self.g("add", "-A")
                self.g("commit", "-qm", "base")
                self.g("push", "-q", "origin", "main")
                branch = "claude/test/2026-12-28-%d%s" % (n, rev)
                self.g("checkout", "-qb", branch)
                if path != self.rel:
                    (self.top / path).parent.mkdir(parents=True, exist_ok=True)
                    self.g("mv", self.rel, path)
                (self.top / path).write_text(now.replace("Reversible: yes", "Reversible: " + rev))
                self.g("add", "-A")
                self.g("commit", "-qm", "work")
                self.g("push", "-qu", "origin", branch)
                text, dropped = (self.top / path).read_text(), []
                polled = [i["id"] for i in a.open_items(k, text, top=self.top, rel=path, base="main", dropped=dropped)]
                held = ["%s %s" % (path, d) for d in ids]
                self.assertEqual(polled, ids, (n, rev))
                self.assertEqual(sorted(polled + dropped), [i["id"] for i in k.parse(text)[1]])
                self.assertEqual(hand.facts(str(self.top), branch, "origin/main", k)["open"], held, (n, rev))
                with mock.patch.object(fin, "base_ref", return_value="origin/main"):
                    self.assertEqual(fin._open_d_items(str(self.top), "main")[0], held, (n, rev))
                with mock.patch.object(k, "locate", return_value=(self.top / path, self.top, branch, path, "o/r")), \
                        mock.patch.object(k, "fetch", return_value=None):
                    st = k.stand_status(str(self.top / path))
                self.assertEqual((st["unanswered"], st["verdict"] == "answered"), (len(ids), not ids), (n, rev, st["verdict"]))
                said = [e for e in k.lint(text, path=self.top / path)[0] if "banner" in e]
                self.assertEqual([e.split()[0] for e in said], ids, (n, rev))
                ask = {"ref": path + "#" + (ids or ["D1"])[0], "doc": str(self.top / path), "open": True}
                self.assertEqual(sys.modules["asklib"].ask_on_record({"repo": str(self.top), "branch": branch}, ask), not ids, (n, rev))

    def test_an_answer_to_a_question_the_branch_put_under_the_banner_waits_with_a_card(self):
        self.write_doc(RECORD)
        why, historical = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertFalse(historical)
        self.assertIn("take the banner off", why)
        self.assertFalse(k._is_temp_answer_why(why))
        row, told, left = self.act_idle([self.save({"items": {"D1": "B"}})])
        self.assertEqual((row["action"], left), (k.GATED, [1]))
        self.assertIn("D1", row["card"])
        self.landed(main_text=RECORD)
        self.assertEqual(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]), (k.record_why(self.rel, "main"), True))

    def test_a_live_answer_beside_feedback_taken_in_is_looked_at_again(self):
        self.write_doc(RECORD)
        saves = [self.save({"items": {"D1": "B"}}), self.save(dict(self.FEEDBACK, feedback="And the chart."), 2)]
        row, told, left = self.act_idle(saves, id="save:scratch-page:2", seqs=[1, 2])
        self.assertIn("And the chart.", self.g("show", self.branch + ":" + self.rel))
        self.assertEqual((row["action"], row.get("record"), left), ("skipped", True, [1]), row)
        self.assertTrue(any("(pushed)" in t for t in told), "the page hears of the feedback it lost")
        row, told, left = self.act_idle(saves[:1], id="save:scratch-page:2", seqs=[1, 2])
        self.assertEqual((row["action"], left), (k.GATED, [1]), row)
        self.assertIn("D1", row["card"])

    def test_a_main_that_does_not_read_closes_no_question(self):
        self.write_record()
        ref, real = "refs/remotes/origin/" + self.branch, k._run_git_raw
        self.assertEqual(k.record_closed(self.top, ref, self.rel, RECORD), {"D1"})
        self.assertEqual(k.record_closed(self.top, ref, self.rel, RECORD, base="refs/heads/none"), set())

        def says(code):
            def run(top, args, **kw):
                if tuple(args[:3]) == ("rev-parse", "-q", "--verify"):
                    return subprocess.CompletedProcess(args, code, b"", b"")
                return real(top, args, **kw)
            return mock.patch.object(k, "_run_git_raw", side_effect=run)
        with says(124):
            self.assertEqual(k.record_closed(self.top, ref, self.rel, RECORD), set(), "timed out")
        with says(1):
            self.assertEqual(k.record_closed(self.top, ref, self.rel, RECORD), {"D1"}, "no main at all")

    def test_a_question_mains_record_does_not_hold_stays_asked_with_its_branch_unread(self):
        self.landed(main_text=RECORD)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        task = {"repo": str(self.top), "branch": self.branch}
        for item, closed in (("D1", True), ("D3", False)):
            ask = {"ref": self.rel + "#" + item, "doc": str(self.box / "gone" / self.rel), "open": True}
            self.assertEqual(sys.modules["asklib"].ask_on_record(task, ask), closed, item)

    def test_a_run_that_waits_on_a_records_question_stays_asked(self):
        import stalls
        cache = self.box / "asks"
        cache.mkdir()
        with mock.patch.dict(os.environ, {"ASK_CACHE_DIR": str(cache), "ASK_POLL_DAYS": "9999"}), \
                mock.patch.object(a.helmlib, "repo_prs", return_value=[]):
            self.write_record(RECORD + "\nMore.\n")
            ended = []
            rows = a.scan_repo(self.top, k, ended=ended)
            self.assertEqual(([r["key"] for r in rows], [(r["branch"], r["why"]) for r in ended]), ([], [(self.branch, "record")]))
            (cache / "asks.json").write_text(json.dumps({"t": time.time(), "asks": rows, "ended": ended}))
            self.assertEqual(stalls.poll_asks(), {("demo", self.branch)})
            with mock.patch.object(k, "ask_cache", return_value=cache):
                self.assertEqual(k.asks_poll_meta()[2], set(), "no landed branch to keel")

    def test_a_relayed_ask_whose_landed_worktree_stands_leaves_the_board(self):
        tree = self.box / "tree"
        self.g("worktree", "add", "-q", str(tree), self.branch)
        ask = {"ref": self.rel + "#D1", "doc": str(tree / self.rel), "open": True, "ask_head": self.head}
        task = {"repo": str(self.top), "branch": self.branch}
        on_record = sys.modules["asklib"].ask_on_record
        self.write_doc(RECORD, branch="main")
        with mock.patch.object(sys.modules["asklib"], "_ask_branch_landed", return_value=False):
            self.assertFalse(on_record(task, ask), "a live branch's question stands")
        self.landed(main_text=RECORD + "\n")
        self.assertTrue(on_record(task, ask))

    def test_relay_refuses_a_question_under_a_record_banner(self):
        self.write_doc(RECORD)
        self.g("checkout", "-q", self.branch)
        with self.assertRaises(SystemExit) as cm:
            a.cmd_relay(mock.Mock(plan=None, gen=None, doc=str(self.top / self.rel), item="D1", dry_run=False))
        self.assertIn("Record", str(cm.exception))

    def test_a_record_page_shows_a_refusal_and_tells_it_was_read(self):
        sheep = {"rel": self.rel, "sha": "a" * 40, "branch": self.branch, "read": "", "edit": "", "site": "", "receipt": {
            "at": "2026-12-28T10:00:00", "saves": [], "refused": [{"saved": "x", "why": "Not approved: a <Record>", "approve": True}]}}
        page = k.render_form(RECORD, "route.md", sheep=sheep, draw=False)[0]
        line = re.search(r'<div data-ss-id="keel-receipt"[^>]*>(.*?)</div>', page)
        self.assertEqual(line.group(1), "<p>Not approved: a &lt;Record&gt;</p>")
        self.assertNotIn(" hidden ", line.group(0))
        for word in ('"memo-open"', '"memo-read"', "window.ss.emit(M.open", "window.ss.emit(M.read"):
            self.assertIn(word, page)
        self.assertNotIn("window.MEMO", page)
        self.assertIn('data-ss-id="keel-receipt" hidden', k.render_form(RECORD, "route.md", sheep=dict(sheep, receipt=None), draw=False)[0])
        self.assertIn('data-ss-id="keel-receipt" hidden', k.render_form(MEMO, "route.md", sheep=sheep, draw=False)[0])
        self.assertNotIn("M.read", k.render_form(RECORD, "route.md", draw=False)[0], "a page on no surface tells nobody")

    def test_a_wait_on_a_record_names_an_old_save_once_and_listens_on(self):
        self.write_record()
        self.g("checkout", "-q", self.branch)
        said, threads = io.StringIO(), []

        def reads(*args, **kw):
            now = list(threads)
            threads[:] = [self.thread("c1", None, "How far is it?")]
            return now
        with self.pull_road([self.save({"items": {"D1": "B"}})]), mock.patch.object(k, "comment_threads", side_effect=reads), \
                mock.patch.object(k, "own_words", return_value=True), mock.patch.object(k, "watch_reads", return_value=None), \
                mock.patch.object(k, "team_fence", return_value=None), contextlib.redirect_stdout(said):
            k.update_pin(self.key, lambda q: dict(q, url="https://example.org/p"))
            self.assertEqual(k.sheep_wait(str(self.top / self.rel), quiet=0, idle=20, poll=0), 0)
            self.assertEqual(len(REAL_PINS()[self.key]["saves"]), 1)
        self.assertEqual(said.getvalue().count("Save 1 stays on the pin"), 1)
        self.assertIn("How far is it?", said.getvalue())
        self.assertNotIn("not taken in — ", said.getvalue().split("How far")[0].replace("not taken in; ", ""))


class RecoverWaitingAnswersS3(unittest.TestCase):
    """What outlives a refusal: a room answer's words in the board's log, a page Save's in its pin."""
    cmd, g, landed, write_doc = (getattr(LandedAnswersS1, n) for n in ("cmd", "g", "landed", "write_doc"))
    WORDS = "B\n\nFirst, the north road.\n\n  - keep “the bridge” \\ and its #2 sign\nThen\u2028home."

    def setUp(self):
        LandedAnswersS1.setUp(self)
        self.root, self.log = self.box / "board", self.box / "helm" / "actions.jsonl"
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "overview-space.txt").write_text("space-landed-s3\n")
        self.room, self.pushed = [], []
        env = mock.patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(self.log), "MEMO_SHEEP_MCP": "stand-in",
                                           "PLAN_CACHE_DIR": str(self.root)})
        for p in (env, mock.patch.object(h, "_mcp", return_value=mock.Mock(call=self.call))):
            p.start()
            self.addCleanup(p.stop)

    def call(self, name, args):
        if name == "live_push":
            self.pushed.append(args["edits"][0]["html"])
            return {}
        after = args.get("after") or 0
        evs = [e for e in self.room if e["seq"] > after]
        top = max((e["seq"] for e in self.room), default=0)
        return {"events": evs, "next_after": after if not evs and after >= top else top}

    def say(self, viewer="Sam", **data):
        self.room.append({"seq": len(self.room) + 1, "name": h.ACTION_EVENT, "from": {"name": viewer}, "at": "2026-12-24T01:00:00Z",
                          "data": dict(self.envelope, **data)})

    def drain(self, **kw):
        a._LANDED.clear()
        h.act_drain(root=self.root, **kw)
        self.state = h.read_board_state(self.root)
        return {i: r["state"] for i, r in self.state["receipts"].items() if r["id"] == i}   # not the doc's own alias row

    def forget(self):
        """The room emptied, and the state aged past RECEIPT_DAYS with this host's cache purged."""
        self.room.clear()
        old = h.read_board_state(self.root)
        for r in old["receipts"].values():
            r["at"] = time.time() - (h.RECEIPT_DAYS + 1) * 86400
        h.write_board_state(old, self.root)
        self.assertEqual(h.read_board_state(self.root)["receipts"], {})
        h.cache_actions_file(self.root).unlink(missing_ok=True)

    def rows_of(self, eid="answer-1"):
        return [e for e in map(json.loads, self.log.read_text().splitlines()) if e["id"] == eid]

    def cards(self):
        with mock.patch.object(h, "read_board_state", return_value=self.state):
            return h.answer_wait_cards()

    def taken(self, ref=None):
        return self.cmd("--git-dir", str(self.origin), "show", "%s:%s" % (ref or self.branch, self.rel))

    def gone(self):
        """The branch is off origin and landed nowhere, so a later pass may meet it again."""
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)

    def back(self):
        self.g("push", "-q", "origin", "%s:refs/heads/%s" % (self.head, self.branch))

    def test_a_room_answer_outlives_its_room_and_its_receipt(self):
        self.gone()
        self.say(text=self.WORDS)
        self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.assertIn("saved words wait", self.state["receipts"]["answer-1"]["why"])
        self.assertEqual((len(self.rows_of()), self.rows_of()[0]["text"]), (1, self.WORDS))
        self.assertNotIn("signed", self.rows_of()[0])
        self.drain()
        self.assertEqual(len(self.rows_of()), 1, "kept once, not once a pass")
        self.forget()
        self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.assertEqual((len(self.cards()), len(self.rows_of())), (1, 1))
        self.back()
        self.assertEqual(self.drain(), {"answer-1": "pushed"})
        self.assertEqual(self.cards(), [])
        self.assertEqual(k.answers_of(self.taken())[0]["D1"].split(), self.WORDS.split())
        tip = self.cmd("--git-dir", str(self.origin), "rev-parse", self.branch)
        self.forget()
        self.assertEqual(self.drain(), {}, "a drained copy is not replayed")
        h.write_board_state({"receipts": {}, "drained": {}, "later": []}, self.root)
        h.state_drained_file().unlink()
        with mock.patch.object(h, "_drain_doc_saves", side_effect=AssertionError("replayed")):
            self.assertEqual(self.drain(), {}, "nor with the drained ids lost: the log's own row says so")
        self.assertEqual(self.cmd("--git-dir", str(self.origin), "rev-parse", self.branch), tip)
        self.assertEqual(self.taken().count("the north road"), 1)

    def test_a_room_answer_is_kept_before_the_first_fetch_and_an_unread_history(self):
        self.say(text=self.WORDS)
        for what in (mock.patch.object(k, "fetch", side_effect=k.Stop("no route to host")),
                     mock.patch.object(h, "_board_events_on", return_value=None)):
            with what:
                self.assertEqual(self.drain(), {"answer-1": "retry"})
            self.assertNotIn("answer-1", self.state["drained"])
            self.assertEqual([r["text"] for r in self.rows_of()], [self.WORDS])
            self.forget()
        self.assertEqual(self.drain(), {"answer-1": "pushed"})
        self.assertEqual(k.answers_of(self.taken())[0]["D1"].split(), self.WORDS.split())

    def test_a_save_of_delivered_and_waiting_answers_keeps_one_receipt_each(self):
        two = MEMO + "\n" + MEMO.split("\n\n", 1)[1].replace("D1 — Which route?", "D2 — Which pace?")
        self.write_doc(two)
        hashes = {d: r["hash"] for d, r in h.helmlib.doc_decisions(k, two, {"D1", "D2"})[1].items()}
        parent = {"id": "save-1", "kind": "save", "doc": self.key, "feedback": "Slower\n\nplease.",
                  "items": {d: {"text": t, "hash": hashes[d]} for d, t in (("D1", "B"), ("D2", "A"))}}
        # another host drained one child, and the branch went from origin before the rest
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(two.replace("➤ Answer:", "➤ Answer: B", 1))
        self.g("commit", "-qam", "answer\n\nBoard-Event: save-1-D1")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.head = self.g("rev-parse", self.branch)
        self.gone()
        for _ in range(2):   # the parent twice in the room, and beside its journalled children in the second pass
            self.say(**parent)
        real, given = h._drain_doc_saves, []
        for _ in range(2):
            with mock.patch.object(h, "_drain_doc_saves", side_effect=lambda key, rows, *more: given.append(
                    [r[0]["id"] for r in rows]) or real(key, rows, *more)):
                self.assertEqual(self.drain(), {"save-1-D1": "pushed", "save-1-D2": "retry", "save-1-feedback": "retry"})
            self.assertEqual(len(given[-1]), len(set(given[-1])))
            self.assertEqual({i for i in self.state["drained"] if i.startswith("save-1")}, {"save-1-D1"})
        self.assertEqual([len([r for r in self.rows_of(i) if r.get("kept_at")]) for i in ("save-1-D2", "save-1-feedback")], [1, 1])
        self.forget()
        self.back()
        self.assertEqual(self.drain(), {"save-1-D2": "pushed", "save-1-feedback": "pushed"})
        self.assertEqual(k.answers_of(self.taken())[0]["D2"], "A")
        self.assertEqual(self.taken().count("Slower\n\nplease."), 1)
        log = self.cmd("--git-dir", str(self.origin), "log", "--format=%B", self.branch)
        self.assertEqual([log.count("Board-Event: save-1-" + i) for i in ("D1", "D2", "feedback")], [1, 1, 1])

    def test_a_guarded_repos_kept_answer_stays_on_this_host(self):
        self.landed(drop=True)
        self.say(text=self.WORDS)
        self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.pushed.clear()
        with mock.patch.object(h.helmlib, "board_strips", return_value=True), \
                mock.patch.object(h.helmlib, "guarded", return_value=True):   # its repo is guarded from here on
            self.assertEqual((self.cards()[0]["guarded"], self.cards()[0]["fenced"]), (True, True))
            self.assertEqual(self.drain(), {"answer-1": "refused"})
            self.assertEqual(self.cards(), [])
        self.assertTrue(self.pushed)
        self.assertFalse([p for p in self.pushed if "north road" in p or "answer-1" in p or "route" in p])
        self.assertEqual(self.rows_of()[0]["text"], self.WORDS)

    def test_words_no_log_took_are_not_called_saved(self):
        self.landed(drop=True)
        self.say()
        with mock.patch.object(h.board_input, "_append_file", side_effect=OSError(28, "full")):
            self.drain()
        why = self.state["receipts"]["answer-1"]["why"]
        self.assertIn("could not save the words", why)
        self.assertNotIn("saved words wait", why)
        self.drain()
        self.assertIn("saved words wait", self.state["receipts"]["answer-1"]["why"])
        self.assertEqual(len(self.rows_of()), 1)

    def test_marks_from_the_room_and_another_viewer_are_never_the_logs(self):
        self.landed(drop=True)
        self.say(drained_at=9e12, kept_at=9e12, kept_from="Eve", road="board (signed)", signed=True)
        self.say(viewer="Eve", id="answer-2")
        self.assertEqual(self.drain(), {"answer-1": "retry", "answer-2": "refused"})
        row, = self.rows_of()
        self.assertEqual((row["road"], row["kept_from"], "signed" in row, "drained_at" in row), ("room", "Sam", False, False))
        self.assertLess(row["kept_at"], 9e11)
        self.assertEqual(self.rows_of("answer-2"), [])

    def test_an_id_another_viewer_reuses_leaves_the_kept_answer_waiting(self):
        self.gone()
        self.say(text=self.WORDS)
        self.drain()
        self.say(viewer="Eve", id="save-9", kind="save", doc=self.key, items={"D9": {"id": "answer-1", "text": "A"}})
        self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.assertEqual((len(self.cards()), "answer-1" in self.state["drained"]), (1, False))
        self.back()
        self.assertEqual(self.drain(), {"answer-1": "pushed"})
        self.assertEqual(k.answers_of(self.taken())[0]["D1"].split(), self.WORDS.split())

    def replayed(self, after, emptied=True):
        """What becomes of a listed name's kept answer once the branch is back and the list of the owner's names reads AFTER."""
        names = T / "config" / k.OWNER_VIEWERS_KEY
        names.parent.mkdir(parents=True, exist_ok=True)
        self.addCleanup(names.unlink, missing_ok=True)
        names.write_text("Sammy\n")
        self.gone()
        self.say(viewer="Sammy")
        self.assertEqual(self.drain(), {"answer-1": "retry"})
        if emptied:
            self.forget()
        self.back()
        names.unlink()
        if after is not None:
            names.write_bytes(after)
        out = self.drain()["answer-1"]
        self.assertEqual((len(self.cards()), "answer-1" in self.state["drained"]), (int(out == "retry"), out != "retry"))
        self.assertEqual((k.answers_of(self.taken())[0].get("D1") or "").strip(), "B" if out == "pushed" else "")
        return out, names

    def test_a_kept_answer_is_refused_once_its_name_left_the_list(self):
        self.assertEqual(self.replayed(b"Samuel\n")[0], "refused")

    def test_a_kept_answer_still_in_the_room_is_refused_alike(self):
        self.assertEqual(self.replayed(b"Samuel\n", emptied=False)[0], "refused")

    def test_a_kept_answer_is_refused_once_the_list_is_empty(self):
        self.assertEqual(self.replayed(b"")[0], "refused")

    def test_a_kept_answer_is_refused_once_the_list_is_gone(self):
        self.assertEqual(self.replayed(None)[0], "refused")

    def test_a_kept_answer_waits_while_the_list_does_not_read(self):
        out, names = self.replayed(b"\xff\xfe\x00")
        self.assertEqual(out, "retry")
        names.write_text("Sammy\n")
        self.assertEqual(self.drain(), {"answer-1": "pushed"})

    def unread_once(self, *faults):
        """A listed name's kept answer waits through one pass under FAULTS, the branch back, and is delivered by the next."""
        names = T / "config" / k.OWNER_VIEWERS_KEY
        names.parent.mkdir(parents=True, exist_ok=True)
        self.addCleanup(names.unlink, missing_ok=True)
        names.write_text("Sammy\n")
        self.gone()
        self.say(viewer="Sammy")
        self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.back()
        with contextlib.ExitStack() as stack:
            for f in faults:
                stack.enter_context(f)
            self.assertEqual((self.drain(), self.state["drained"]), ({"answer-1": "retry"}, {}))
        self.assertEqual(self.drain(), {"answer-1": "pushed"})

    def test_a_kept_answer_waits_while_keel_does_not_load(self):
        self.unread_once(mock.patch.object(h, "_keel", return_value=None), mock.patch.object(h, "_mcp", return_value=None))

    def test_a_kept_answer_is_judged_by_the_one_read_of_the_list(self):
        real, reads = k._config_lines, []

        def first_fails(key, *a_, **kw):
            if key == k.OWNER_VIEWERS_KEY:
                reads.append(key)
                if len(reads) == 1:
                    return None
            return real(key, *a_, **kw)
        self.unread_once(mock.patch.object(k, "_config_lines", side_effect=first_fails))

    def test_a_requeued_answer_is_kept_once_beside_its_older_drained_copy(self):
        self.gone()
        h.append_local_action(dict(self.envelope, road="room", drained_at=time.time() - 60), self.root)
        h.write_board_state({"receipts": {"answer-1": {"id": "answer-1", "kind": "answer", "state": "refused", "status": "refused",
                                                       "why": h.DIVERGED_WHY, "at": time.time()}},
                             "drained": {"answer-1": time.time()}, "later": []}, self.root)
        for _ in range(3):
            self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.assertEqual(len(self.rows_of()), 2)

    def test_a_failed_push_beside_a_moved_branch_keeps_the_answer(self):
        self.say()
        real = k.git
        def offline(top, *args, **kw):
            if args[0] == "push":
                self.g("update-ref", "refs/heads/" + self.branch, moved)   # a session's commit, in the same moment
                return subprocess.CompletedProcess(args, 128, "", "fatal: unable to access: no network")
            return real(top, *args, **kw)
        moved = self.other_tip()
        with mock.patch.object(k, "git", offline):
            self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.assertIn("no network", self.state["receipts"]["answer-1"]["why"])
        self.assertEqual((self.g("rev-parse", self.branch), "answer-1" in self.state["drained"]), (moved, False))

    def test_a_host_without_the_repo_keeps_none_of_its_words(self):
        self.say()
        with mock.patch.object(h.helmlib, "repo_tops", return_value={}):
            self.drain()
        self.assertFalse(self.log.exists() and self.rows_of())
        self.assertNotIn("answer-1", self.state["drained"])

    def test_a_record_keeps_the_words_and_raises_no_card(self):
        LandedAnswersS1.write_record(self)
        self.say(text=self.WORDS)
        for _ in range(2):
            self.assertEqual(self.drain(), {"answer-1": "retry"})
            self.assertEqual((self.cards(), "answer-1" in self.state["drained"]), ([], False))
            self.forget()
        self.assertEqual([r["text"] for r in self.rows_of()], [self.WORDS])

    def test_another_answer_on_main_does_not_settle_a_kept_one(self):
        self.say(text="B")
        self.landed(MEMO.replace("➤ Answer:", "➤ Answer: A"), drop=True)
        self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.forget()
        self.assertEqual(self.drain(), {"answer-1": "retry"})
        self.assertEqual(len(self.cards()), 1)

    def test_a_waiting_doc_does_not_hold_up_a_new_answer(self):
        self.landed(drop=True)
        self.say()
        self.drain()
        self.write_doc(MEMO, branch="main", path="docs/other.md")
        self.g("branch", "claude/test/a-new", "main")
        self.g("push", "-q", "origin", "claude/test/a-new")
        self.say(id="answer-new", key="demo@claude/test/a-new:docs/other.md#D1")
        order = []
        with mock.patch.object(h, "_drain_doc_saves", side_effect=lambda key, *_: order.append(key)):
            self.drain()
        self.assertEqual([o.partition("@")[2].partition(":")[0] for o in order], ["claude/test/a-new", self.branch])

    def dropping(self, real, then=None):
        """REAL, run once origin's branch is gone (or stands at THEN)."""
        def call(*args, **kw):
            ref = "refs/heads/" + self.branch
            self.cmd("--git-dir", str(self.origin), "update-ref", *([ref, then] if then else ["-d", ref]))
            return real(*args, **kw)
        return call

    def other_tip(self):
        tree = self.g("rev-parse", self.head + "^{tree}")
        sha = self.g("commit-tree", tree, "-p", self.head, "-m", "a peer's")
        self.g("push", "-q", "origin", sha + ":refs/heads/peer")
        return sha

    def test_a_branch_gone_or_moved_before_the_boards_push_keeps_the_answer(self):
        peer = self.other_tip()
        self.say()
        for then in (None, peer):
            with self.subTest(then=then), mock.patch.object(k, "plumb_commit", self.dropping(k.plumb_commit, then)):
                for _ in range(1 if then else 2):   # where it only moved, the next pass goes on from its new tip
                    self.assertEqual(self.drain(), {"answer-1": "retry"})
                    self.assertNotIn("answer-1", self.state["drained"])
                self.assertEqual(self.g("rev-parse", self.branch), then or self.head)
                refs = self.cmd("--git-dir", str(self.origin), "for-each-ref", "--format=%(objectname)", "refs/heads/" + self.branch)
                self.assertEqual(refs, then or "")
                self.assertEqual(len(self.cards()), 1)
            self.back() if not then else None
        self.forget()
        self.assertEqual(self.drain(), {"answer-1": "pushed"})
        self.assertEqual(self.cmd("--git-dir", str(self.origin), "rev-parse", self.branch + "^"), peer)

    def pull(self, **kw):
        live = {self.key: self.pin}
        def update(key, change):
            live[key] = self.pin = change(self.pin)
            return self.pin
        with mock.patch.object(k, "pins", return_value=live), mock.patch.object(k, "pins_strict", return_value=live), \
                mock.patch.object(k, "update_pin", side_effect=update), mock.patch.object(k, "sheep_key", return_value="k"), \
                mock.patch.object(k, "Mcp", return_value=mock.Mock()), mock.patch.object(k, "drain_saves", return_value=[]), \
                mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                contextlib.redirect_stdout(io.StringIO()):
            return k.sheep_pull(write=True, wake_park=False, **kw)

    def test_a_branch_gone_before_a_page_pulls_push_keeps_the_save(self):
        saves = list(self.pin["saves"])
        real = k.git
        def deaf(top, *args, **kw):   # origin refuses the push, then answers nothing
            return subprocess.CompletedProcess(args, 124, "", "timed out") if args[0] == "ls-remote" else real(top, *args, **kw)
        for reader in (real, deaf):
            with self.subTest(reader=reader.__name__), \
                    mock.patch.object(k, "plumb_commit", self.dropping(k.plumb_commit)), mock.patch.object(k, "git", reader), \
                    self.assertRaisesRegex(k.AnswerGuardStop, "moved or was deleted.*saved words wait"):
                self.pull(memo=self.key, plumb=True)
            self.assertEqual((self.pin["saves"], self.g("rev-parse", self.branch)), (saves, self.head))
            self.assertEqual(self.cmd("--git-dir", str(self.origin), "for-each-ref", "refs/heads/" + self.branch), "")
            self.back()

    def test_a_branch_gone_before_a_sessions_push_keeps_the_save_and_serve_is_as_it_was(self):
        self.g("checkout", "-q", self.branch)
        doc, net = self.top / self.rel, k.serve_net
        new = MEMO.replace("➤ Answer:", "➤ Answer: B")
        for when in ("push", "ls-remote"):   # gone at the push, and before the road's own first read of origin
            def gone(top, *args, **kw):
                return (self.dropping(net) if args[0] == when else net)(top, *args, **kw)
            with self.subTest(when), mock.patch.object(k, "serve_net", gone), \
                    self.assertRaisesRegex(k.Stop, "Saves stay in the pin"):
                k.session_takein(doc, MEMO, new, "one Save", ["Sam"], ["D1"])
            self.assertEqual((doc.read_text(), self.g("rev-parse", "HEAD"), self.g("status", "--porcelain")), (MEMO, self.head, ""))
            self.assertEqual(self.cmd("--git-dir", str(self.origin), "for-each-ref", "refs/heads/" + self.branch), "")
            self.back()
        # keel serve's own Save: the push it always made, no lease
        said = []
        doc.write_text(new)
        with mock.patch.object(k, "serve_net", side_effect=lambda top, *args: said.append(args) or net(top, *args)):
            sha, note = k.serve_commit(self.top, self.rel, self.branch, self.head, new, "one Save")
        self.assertEqual((note, said[-1]), ("pushed", ("push", "-q", "origin", "%s:refs/heads/%s" % (sha, self.branch))))

    def on_disk(self, **pin):
        folder = self.box / "pins"
        folder.mkdir()
        for p in (mock.patch.object(k, "SHEEP_STATE", folder), mock.patch.object(k, "pins", REAL_PINS)):
            p.start()
            self.addCleanup(p.stop)
        self.pin = dict(self.pin, branch=self.branch, deployed=k.dt.datetime.fromtimestamp(time.time() - 30 * 86400).astimezone().isoformat(), **pin)
        (folder / "sheep.json").write_text(json.dumps({self.key: self.pin}))
        (folder / "pages" / k.slugify(self.key)).mkdir(parents=True)
        self.landed(drop=True)
        self.g("branch", "-D", self.branch)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        return folder / "pages" / k.slugify(self.key)

    def prune(self):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            k.sheep_prune()
        return said.getvalue()

    def test_prune_keeps_a_waiting_save_with_both_refs_gone(self):
        page = self.on_disk()
        self.assertIn("0 pins dropped, 1 kept", self.prune())
        self.assertEqual((k.pins_strict()[self.key]["saves"], page.is_dir()), (self.pin["saves"], True))
        k.update_pin(self.key, lambda p: dict(p, saves=[]))
        self.assertIn("1 pin dropped, 0 kept", self.prune())
        self.assertEqual((k.pins_strict(), page.is_dir()), ({}, False))

    def test_prune_rechecks_a_pin_a_drain_wrote_meanwhile(self):
        saves, page = self.pin["saves"], None
        page = self.on_disk(saves=[])
        real, asked = k.pins_strict, []
        def racing():
            got = real()
            if not asked.append(1) and len(asked) == 1:   # between the scan and the lock
                k.update_pin(self.key, lambda p: dict(p, saves=saves, events_after=1))
            return got
        with mock.patch.object(k, "pins_strict", racing):
            said = self.prune()
        self.assertIn("0 pins dropped, 1 kept", said)
        self.assertNotIn("dropped " + self.key, said)
        self.assertEqual((real()[self.key]["saves"], page.is_dir()), (saves, True))

    def test_a_drain_that_meets_a_pruned_pin_puts_it_back_with_its_save(self):
        self.on_disk(saves=[], events_after=0)
        event = {"seq": 1, "at": "2026-12-24T01:00:00Z", "name": k.SAVE_EVENT, "from": {"name": "Sam"},
                 "data": {"items": {"D1": self.WORDS}}}
        def call(name, args):
            return {"events": [event] if args["after"] < 1 else [], "next_after": 1}
        real = k.update_pin
        def after(fn):
            return lambda *args: (self.prune(), fn(*args))[1]
        for room, write in ((call, after(real)), (after(call), real)):   # pruned at the write, and inside the room's read
            real(self.key, lambda p: dict(self.pin))
            with mock.patch.object(k, "update_pin", write):
                k.drain_saves(mock.Mock(call=room), self.key, "scratch-page", seam=False)
            pin = k.pins_strict()[self.key]
            self.assertEqual((pin["space"], pin["branch"], pin["repo_path"], pin["events_after"]),
                             ("scratch-page", self.branch, str(self.top), 1))
            sv, = pin["saves"]
            self.assertEqual((sv["seq"], sv["at"], k.save_viewer(sv), sv["data"]["items"]["D1"]), (1, event["at"], "Sam", self.WORDS))

    def look(self, log):
        """One pass over the waiting Save: its row, and what the pass would log and carry."""
        with mock.patch.object(k, "page_saves_outcome", side_effect=lambda *args: self.pushed.append(args[1])), \
                mock.patch.object(k, "pass_rows", return_value=log):
            row = k.lookout_act(self.event, "test-host", [], False)
        row = dict(row, ts=row.get("ts") or time.time())
        logged = not log or k.log_sig(log[-1]) != k.log_sig(row)
        if logged:
            log.append(row)
        self.event = dict(self.event, **k.pending_of(self.event, row))
        return row, logged

    def test_a_waiting_saves_card_follows_its_reason_and_its_latest_row_ends_it(self):
        log, tops = [], {"demo": self.top}
        self.gone()
        row, logged = self.look(log)
        self.assertEqual((row["action"], logged, len(self.pushed)), (k.GATED, True, 1))
        self.assertEqual(self.look(log)[1:], (False,))
        self.assertEqual(len(self.pushed), 1, "said once for one reason")
        self.back()
        self.landed()
        self.assertTrue(self.look(log)[1], "a new reason is logged")
        self.assertEqual((len(log), len(self.pushed)), (2, 2))
        self.assertNotEqual(log[0]["card"], log[1]["card"])
        self.assertEqual((self.event["seqs"], self.event["space"], self.event["id"]), ([1], "scratch-page", "save:scratch-page:1"))
        k.state_dir().mkdir(parents=True, exist_ok=True)
        lookout = k.state_dir() / k.LOOKOUT_LOG
        self.addCleanup(lambda: lookout.unlink(missing_ok=True))
        def shown(rows):
            lookout.write_text("".join(json.dumps(r) + "\n" for r in rows))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                k.lookout_status(as_json=True)
            return [c["card"] for c in json.loads(out.getvalue())["cards"]]
        self.g("branch", "-D", self.branch)
        self.assertTrue(k.card_open(log[-1], tops))
        self.assertEqual(shown(log), [log[1]["card"]])
        for last in ({"action": "skipped", "record": True}, {"action": "pulled"}):
            self.assertEqual(shown(log + [dict({n: log[-1][n] for n in ("doc", "id", "event", "ts")}, **last)]), [])


class ProveBranchReuseS4(unittest.TestCase):
    """S4: prove post-landing brief reuse for writers and explain per-item main verdicts on both surfaces."""
    cmd, g, landed, board, assert_held = (
        getattr(LandedAnswersS1, n) for n in ("cmd", "g", "landed", "board", "assert_held"))
    setUp = LandedAnswersS1.setUp

    def commit_at(self, msg, when=None, extra=()):
        env = dict(os.environ)
        if when:
            env.update(GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
        subprocess.check_output(["git", "-C", str(self.top), "commit", "-q", *extra, "-m", msg],
                                env=env, text=True, stderr=subprocess.STDOUT)

    def reuse_by_brief(self, name="new.md", when=None, main_text=MEMO, main_branch="main"):
        self.landed(main_text=main_text, main_branch=main_branch)
        self.g("checkout", "-q", self.branch)
        brief = self.top / "docs/handoff" / name
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Next work\n\nBuild the next step.\n")
        self.g("add", ".")
        self.commit_at("brief reuse: " + name, when=when)
        tip = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", main_branch)
        a._LANDED.clear()
        return tip

    def old_brief(self, name="original.md", when=None):
        self.g("checkout", "-q", self.branch)
        brief = self.top / "docs/handoff" / name
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Original work\n\nRemoved by curation.\n")
        self.g("add", ".")
        self.commit_at("original brief: " + name, when=when)
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed()
        reuse = {}
        verdict, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse)
        self.assertEqual((verdict, reuse["confirmed"]), ("unknown", False))
        return self.head

    def restored_main_after_brief(self, original=False):
        if original:
            self.old_brief(when="2030-01-01T00:00:00Z")
        else:
            self.reuse_by_brief()
        (self.top / self.rel).write_text(MEMO + "\nMain changes the doc after the brief.\n")
        self.g("commit", "-qam", "main changes doc")
        (self.top / self.rel).write_text(MEMO)
        self.g("commit", "-qam", "main restores doc")
        restored = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", "main")
        reader = a.helmlib._landed_mod()
        tip = self.g("rev-parse", "origin/" + self.branch)
        main = self.g("rev-parse", "origin/main")
        self.assertEqual(reader.scan_main(str(self.top), tip, reader.merge_base(str(self.top), tip, main), main), restored)
        brief = "docs/handoff/" + ("original.md" if original else "new.md")
        made = self.g("log", "-1", "--format=%H", tip, "--", brief)
        reflog = self.g("reflog", "show", "--format=%H", "HEAD").splitlines()
        self.assertLess(reflog.index(restored), reflog.index(made))
        a._LANDED.clear()
        return reader, brief, tip

    def clone_here(self):
        other = self.box / "other" / "demo"
        other.parent.mkdir(parents=True, exist_ok=True)
        self.cmd("clone", "-q", str(self.origin), str(other))
        self.top = other
        self.pin["repo_path"] = str(other)
        self.event = dict(self.event, top=other)
        self.g("branch", self.branch, "origin/" + self.branch)
        for p in (mock.patch.object(h.helmlib, "repo_tops", return_value={"demo": [other]}),):
            p.start()
            self.addCleanup(p.stop)
        a._LANDED.clear()
        return other

    def assert_live_both(self, tip):
        """Assert both board drain and page plumbing accept and push 'B' onto origin/<branch>."""
        self.state = {"receipts": {}, "drained": {}}
        self.board()
        self.assertEqual(self.state["receipts"]["answer-1"]["state"], "pushed")
        self.assertIn("answer-1", self.state["drained"])
        self.assertEqual(k.answers_of(self.g("show", "origin/%s:%s" % (self.branch, self.rel)))[0]["D1"], "B")
        # Reset branch tip on origin and locally without touching HEAD's reflog, then run page Save intake.
        self.cmd("--git-dir", str(self.origin), "update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/remotes/origin/" + self.branch, tip)
        a._LANDED.clear()
        loc = k.plumb_where(self.key)
        self.assertEqual(loc["tip"], tip)
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        sheep_dir = self.box / ("sheep-live-" + tip[:8])
        sheep_dir.mkdir(exist_ok=True)
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(self.key, lambda _: dict(self.pin, saves=[dict(self.pin["saves"][0])]))
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", return_value=[]), \
                    mock.patch.object(k, "push_receipt", return_value="ok"), \
                    mock.patch.object(k, "lookout_log"), mock.patch.object(k, "wake_answer_park"):
                rc = k.sheep_pull(self.key, write=True, plumb=True)
        self.assertEqual(rc, 0)
        self.assertEqual(k.answers_of(self.g("show", "origin/%s:%s" % (self.branch, self.rel)))[0]["D1"], "B")

    def test_brief_only_reuse_and_new_work_release_both_inputs_and_replay_kept_answer(self):
        # 1. Held while landed, then journaled answer releases automatically once brief reuse lands.
        root = self.box / "board-s4"
        root.mkdir()
        self.landed()
        h.append_local_action(dict(self.envelope, road="board (signed)"), root)
        res1 = h.act_drain(root=root)
        self.assertEqual(res1["receipts"]["answer-1"]["state"], "retry")
        self.assertIn("D1 is still open on main", res1["receipts"]["answer-1"]["why"])
        self.g("checkout", "-q", self.branch)
        brief = self.top / "docs/handoff/new.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Next\n\nBuild next.\n")
        self.g("add", ".")
        self.g("commit", "-qm", "brief only")
        tip = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        reuse = {}
        verdict, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse)
        self.assertEqual((verdict, reuse["confirmed"]), ("unknown", True))
        # Listener call (fresh=False) never confirms reuse.
        lreuse = {}
        a.branch_landed(self.top, self.branch, confirm=False, fresh=False, reuse=lreuse)
        self.assertFalse(lreuse["confirmed"])
        res2 = h.act_drain(root=root)
        self.assertEqual(res2["receipts"]["answer-1"]["state"], "pushed")
        self.assertIn("answer-1", h.read_board_state(root)["drained"])
        # Page Save also succeeds on the brief-only reuse tip.
        self.cmd("--git-dir", str(self.origin), "update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/remotes/origin/" + self.branch, tip)
        self.assert_live_both(tip)
        # 2. Non-brief new work on a merged branch releases both inputs as waiting.
        self.cmd("--git-dir", str(self.origin), "update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/remotes/origin/" + self.branch, tip)
        self.g("checkout", "-q", self.branch)
        (self.top / "new-code.txt").write_text("work\n")
        self.g("add", ".")
        self.g("commit", "-qm", "real new work")
        tip2 = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.assert_live_both(tip2)

    def test_old_plus_new_briefs_and_equal_seconds_release_both_inputs(self):
        self.old_brief()
        self.g("checkout", "-q", self.branch)
        (self.top / "docs/handoff/z-next.md").write_text("# New\n\nNext.\n")
        self.g("add", ".")
        self.g("commit", "-qm", "new brief beside original")
        tip = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.assert_live_both(tip)

    def test_equal_seconds_reuse_releases_both_inputs(self):
        with mock.patch.dict(os.environ, {"GIT_AUTHOR_DATE": "2026-12-20T00:00:00Z",
                                          "GIT_COMMITTER_DATE": "2026-12-20T00:00:00Z"}):
            tip = self.reuse_by_brief()
            self.assert_live_both(tip)

    def test_another_clone_uses_pr_ancestry_and_holds_on_missing_or_wrong_base_pr(self):
        tip = self.reuse_by_brief(when="2030-01-01T00:00:00Z")
        self.clone_here()
        reuse = {}
        a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse)
        self.assertTrue(reuse["confirmed"])
        self.assert_live_both(tip)
        # Missing PR evidence or wrong base in another clone holds both inputs.
        self.cmd("--git-dir", str(self.origin), "update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/remotes/origin/" + self.branch, tip)
        for bad_prs in ("{}", json.dumps({self.branch: [{"state": "closed", "merged_at": "2099-01-01T00:00:00Z",
                        "head": {"ref": self.branch, "sha": self.head}, "base": {"ref": "other"}}]}), "{"):
            self.prs.write_text(bad_prs)
            self.state = {"receipts": {}, "drained": {}}
            a._LANDED.clear()
            self.assert_held("cannot tell whether this branch has landed")

    def test_clock_skew_and_unrelated_commits_do_not_confirm_reuse(self):
        self.old_brief(when="2030-01-01T00:00:00Z")
        self.assert_held("cannot tell whether this branch has landed")
        # Unrelated empty commit on top of original brief still does not confirm reuse.
        self.g("checkout", "-q", self.branch)
        self.commit_at("unrelated tip move", extra=("--allow-empty",))
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.assert_held("cannot tell whether this branch has landed")
        # Second clone cannot date skewed original brief either (with or without PRs).
        self.clone_here()
        for prs in (self.prs.read_text(), "{}"):
            self.prs.write_text(prs)
            a._LANDED.clear()
            self.assert_held("cannot tell whether this branch has landed")

    def test_restoration_survives_for_real_reuse_and_holds_original_or_unread_prs(self):
        reader, brief, tip = self.restored_main_after_brief(original=False)
        with mock.patch.object(a.helmlib, "_landed_mod", return_value=reader), \
                mock.patch.object(reader, "_prs", wraps=reader._prs) as provenance:
            self.assertTrue(a.brief_reused(self.top, self.branch, brief))
        provenance.assert_called_once_with(str(self.top), self.branch)
        self.assert_live_both(tip)
        # Unreadable PR provenance after restoration holds both inputs.
        self.cmd("--git-dir", str(self.origin), "update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/heads/" + self.branch, tip)
        self.g("update-ref", "refs/remotes/origin/" + self.branch, tip)
        self.prs.write_text("{")
        self.state = {"receipts": {}, "drained": {}}
        a._LANDED.clear()
        self.assert_held("cannot tell whether this branch has landed")

    def test_restoration_does_not_confirm_original_brief(self):
        self.restored_main_after_brief(original=True)
        self.assert_held("cannot tell whether this branch has landed")

    def test_unread_or_expired_proof_and_deleted_branch_stay_waiting(self):
        tip = self.reuse_by_brief()
        # Expired budget never confirms reuse.
        reuse = {}
        v, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, timeout=0, reuse=reuse)
        self.assertEqual((v, reuse["confirmed"]), ("unknown", False))
        # Missing landed.py never confirms reuse.
        with mock.patch.object(a.helmlib, "_landed_mod", return_value=None):
            reuse2 = {}
            a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse2)
            self.assertFalse(reuse2["confirmed"])
        # Deleted origin branch cannot confirm reuse or be resurrected by a brief.
        self.g("push", "-q", "origin", ":" + self.branch)
        reuse3 = {}
        a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse3)
        self.assertFalse(reuse3["confirmed"])
        self.assert_held("main needs a PR")
        self.assertNotIn("refs/heads/" + self.branch,
                         self.cmd("--git-dir", str(self.origin), "for-each-ref", "--format=%(refname)", "refs/heads/").splitlines())
        # Restore and verify live reuse under main's Record succeeds without reading main's blob.
        self.cmd("--git-dir", str(self.origin), "update-ref", "refs/heads/" + self.branch, tip)
        self.g("checkout", "-q", "main")
        (self.top / self.rel).write_text(RECORD)
        self.g("commit", "-qam", "main became Record")
        self.g("push", "-q", "origin", "main")
        real_blob = k._read_git_blob
        refs_read = []
        def spy_blob(top, ref, rel, **kw):
            refs_read.append(ref)
            return real_blob(top, ref, rel, **kw)
        with mock.patch.object(k, "_read_git_blob", side_effect=spy_blob):
            self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]))
        self.assertFalse(any("origin/main" in r for r in refs_read), refs_read)
        self.assert_live_both(tip)

    def test_live_source_record_stays_authoritative_even_with_proved_brief_reuse(self):
        # 1. Forked Record stays silent historical even after brief-only reuse.
        self.g("checkout", "-q", "main")
        (self.top / "docs").mkdir(exist_ok=True)
        (self.top / self.rel).write_text(RECORD)
        self.g("add", ".")
        self.g("commit", "-qm", "main record")
        self.g("push", "-q", "origin", "main")
        self.g("checkout", "-qB", self.branch, "main")
        (self.top / "work.txt").write_text("done\n")
        self.g("add", ".")
        self.g("commit", "-qm", "branch work on record")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-qf", "origin", self.branch)
        self.g("checkout", "-q", "main")
        (self.top / "work.txt").write_text("done\n")
        self.g("add", ".")
        self.g("commit", "-qm", "landed work")
        self.g("push", "-q", "origin", "main")
        self.g("checkout", "-q", self.branch)
        brief = self.top / "docs/handoff/new.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# New\n\nNext.\n")
        self.g("add", ".")
        self.g("commit", "-qm", "brief on record")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        why, historical = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertTrue(historical)
        self.assertIn("is a Record", why)
        # 2. Branch-added Record stays carded ('take the banner off') under proved reuse.
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(RECORD.replace("Which route?", "New question?"))
        self.g("commit", "-qam", "new question under record")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        why2, historical2 = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertFalse(historical2)
        self.assertIn("take the banner off", why2)

    def test_per_item_main_verdicts_distinct_on_both_surfaces_including_reopened_and_main_key(self):
        # 1. Open (with whitespace-folded title match) -> still open + main needs a PR, single main blob read.
        self.landed(MEMO.replace("Which route?", "Which   route?"))
        real_blob = k._read_git_blob
        main_reads = []
        def count_main(top, ref, rel, **kw):
            if "origin/main" in ref:
                main_reads.append(ref)
            return real_blob(top, ref, rel, **kw)
        with mock.patch.object(k, "_read_git_blob", side_effect=count_main):
            why_open, hist = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertEqual((len(main_reads), hist), (1, False))
        self.assertIn("D1 is still open on main", why_open)
        self.assertIn("main needs a PR", why_open)
        self.assert_held("D1 is still open on main")
        # 2. Reopened item on main (no-pick hold, even if a builder overwrites box) -> still open, not answered.
        reopened = MEMO.replace("➤ Answer:", "➤ Answer: maybe later\n  > **Reopened.** no listed option picked (2026-12-24)")
        self.landed(reopened)
        self.assert_held("D1 is still open on main")
        self.assertNotIn("answered already", self.state["receipts"]["answer-1"]["why"])
        self.g("checkout", "-q", "main")
        (self.top / self.rel).write_text(reopened.replace("➤ Answer: maybe later", "➤ Answer: A"))
        self.g("commit", "-qam", "builder edit\n\nCo-Authored-By: Claude")
        self.g("push", "-q", "origin", "main")
        a._LANDED.clear()
        self.assert_held("D1 is still open on main")
        # 3. Missing document -> distinct from unread.
        self.landed(None)
        self.assert_held("docs/route.md is missing on main")
        self.assertFalse(k._is_temp_answer_why(self.state["receipts"]["answer-1"]["why"]))
        # 4. Missing item -> distinct from missing document and changed title.
        self.landed("# A route\n\nNo decisions left.\n")
        self.assert_held("D1 is missing on main")
        # 5. Changed title -> distinct from missing item and answered.
        self.landed(MEMO.replace("Which route?", "Which colour?"))
        self.assert_held("D1 title changed on main")
        # 6. Answered item -> distinct from open and reopened.
        self.landed(MEMO.replace("➤ Answer:", "➤ Answer: A"))
        self.assert_held("D1 is answered already on main")
        # 7. Unread main (fetch failure & blob unread) -> temporary, distinct from missing document.
        self.landed()
        real_fetch = k.fetch
        def fail_main(top, branch, **kw):
            if branch == "main":
                raise k.Stop("origin did not answer")
            return real_fetch(top, branch, **kw)
        with mock.patch.object(k, "fetch", side_effect=fail_main):
            self.assert_held("main could not be read")
            self.assertTrue(k._is_temp_answer_why(self.state["receipts"]["answer-1"]["why"]))
        def unread_main_blob(top, ref, rel, **kw):
            if "origin/main" in ref:
                return "unread", "corrupt object"
            return real_blob(top, ref, rel, **kw)
        with mock.patch.object(k, "_read_git_blob", side_effect=unread_main_blob):
            self.assert_held("main could not be read (corrupt object)")
            self.assertTrue(k._is_temp_answer_why(self.state["receipts"]["answer-1"]["why"]))
        # 8. Multi-item batch reports each submitted item.
        two = MEMO + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n"
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(two)
        self.g("commit", "-qam", "two items")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.landed(two)
        self.landed(two.replace("Which boat?", "Which hull?"))
        why_two, _ = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1", "D2"])
        self.assertIn("D2 title changed on main", why_two)
        self.assertIn("D1 is still open on main", why_two)
        # 9. Page already keyed on main checks displayed revision; missing sha explains PR without claiming match.
        main_key = "demo@main:" + self.rel
        main_ev = dict(self.event, doc=main_key, branch="main", items=["D1"])
        self.landed(MEMO)
        with mock.patch.object(k, "pins", return_value={main_key: {"repo_path": str(self.top), "space": "sp",
                "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                           "data": {"sha": self.head, "items": {"D1": "B"}}}]}}), \
                mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            row_match = k.lookout_act(main_ev, "test-host", [], False)
        self.assertIn("D1 is still open on main", row_match["card"])
        self.assertIn("needs a PR", row_match["card"])
        self.landed(MEMO.replace("Which route?", "Which harbour?"))
        with mock.patch.object(k, "pins", return_value={main_key: {"repo_path": str(self.top), "space": "sp",
                "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                           "data": {"sha": self.head, "items": {"D1": "B"}}}]}}), \
                mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            row_changed = k.lookout_act(main_ev, "test-host", [], False)
        self.assertIn("D1 title changed on main", row_changed["card"])
        self.landed(MEMO)
        with mock.patch.object(k, "pins", return_value={main_key: {"repo_path": str(self.top), "space": "sp",
                "saves": [{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                           "data": {"sha": "0" * 40, "items": {"D1": "B"}}}]}}), \
                mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            row_nover = k.lookout_act(main_ev, "test-host", [], False)
        self.assertIn("needs a PR", row_nover["card"])
        self.assertNotIn("still open", row_nover["card"])

    def test_pr_ancestry_rejects_earlier_pr_when_later_non_brief_edits_also_landed(self):
        # Round 1 merges via PR #1 (head = C1).
        self.landed()
        c1 = self.head
        # Round 2 adds both a new brief and non-brief edits at C2 on top of C1.
        self.g("checkout", "-q", self.branch)
        brief = self.top / "docs/handoff/2026-12-30-round2.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Round 2\n\nSecond pass.\n")
        round2_doc = MEMO + "\nRound 2 non-brief change.\n"
        (self.top / self.rel).write_text(round2_doc)
        self.g("add", ".")
        self.g("commit", "-qm", "round 2 brief plus doc change")
        self.g("push", "-q", "origin", self.branch)
        # Round 2's non-brief edit lands on main at M2 without a new merged PR under head=branch.
        self.g("checkout", "-q", "main")
        (self.top / self.rel).write_text(round2_doc)
        self.g("commit", "-qam", "round 2 landed without new PR")
        self.g("push", "-q", "origin", "main")
        # Keep only Round 1's merged PR #1 (head=c1) in LANDED_PRS.
        self.prs.write_text(json.dumps({self.branch: [{"number": 1, "state": "closed",
            "merged_at": "2026-12-20T00:00:00Z", "head": {"ref": self.branch, "sha": c1},
            "base": {"ref": "main"}}]}))
        a._LANDED.clear()
        reuse = {}
        verdict, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse)
        self.assertEqual((verdict, reuse["confirmed"]), ("unknown", False))
        self.assert_held("cannot tell whether this branch has landed")
        # Another clone (no reflog) also refuses because C1 does not hold C2's non-brief diff.
        self.clone_here()
        reuse2 = {}
        verdict2, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse2)
        self.assertEqual((verdict2, reuse2["confirmed"]), ("unknown", False))
        self.assert_held("cannot tell whether this branch has landed")

    def test_main_item_verdict_bounds_history_reads_reuses_main_text_and_surfaces_errors(self):
        answered = MEMO.replace("➤ Answer:", "➤ Answer: A")
        self.landed(answered)
        # 1. Answered item reuses main_text (no git show) and bounds nopick_holds/cat-file/diff with env & deadline.
        real_run = subprocess.run
        real_raw = k._run_git_raw
        calls = []
        def spy_run(cmd, *args, **kw):
            if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git":
                calls.append(("run", list(cmd), kw.get("timeout"), kw.get("stdin"), kw.get("input"), kw.get("env")))
            return real_run(cmd, *args, **kw)
        def spy_raw(top, args, **kw):
            calls.append(("raw", list(args), kw.get("timeout"), None, kw.get("input"), kw.get("env")))
            return real_raw(top, args, **kw)
        deadline = time.time() + 12.0
        env = k._answer_git_env(self.top, deadline=deadline)
        with mock.patch.object(a.subprocess, "run", side_effect=spy_run), \
                mock.patch.object(h.helmlib.subprocess, "run", side_effect=spy_run), \
                mock.patch.object(k.subprocess, "run", side_effect=spy_run), \
                mock.patch.object(k, "_run_git_raw", side_effect=spy_raw):
            why, hist = k._main_item_verdict(self.top, "main", self.rel, answered, ["D1"],
                                             source_text=MEMO, reader=a, deadline=deadline, env=env)
        self.assertEqual(hist, False)
        self.assertIn("D1 is answered already on main", why)
        self.assertTrue(calls)
        for kind, argv, tmo, stdin_arg, inp_arg, call_env in calls:
            self.assertNotIn("show", argv, f"unexpected git show: {argv}")
            self.assertIsNotNone(tmo, f"unbounded git call: {kind} {argv}")
            self.assertGreater(tmo, 0)
            self.assertLessEqual(tmo, 12.5)
            self.assertIsNotNone(call_env, f"missing non-interactive env: {kind} {argv}")
            self.assertEqual(call_env.get("GIT_TERMINAL_PROMPT"), "0")
            if kind == "run" and inp_arg is None:
                self.assertEqual(stdin_arg, subprocess.DEVNULL)
        # 1b. Direct ask.item_open without ref_text still bounds git show and surfaces strict_err failures.
        _, ans_items, _ = k.parse(answered)
        with self.assertRaises(TimeoutError):
            a.item_open(k, self.top, self.rel, answered, ans_items[0], ref="refs/remotes/origin/main",
                        strict=True, deadline=time.time() - 1.0, env=env, strict_err=True)
        with mock.patch.object(a.subprocess, "run", return_value=subprocess.CompletedProcess([], 128, "", "bad object")):
            with self.assertRaises(OSError):
                a.item_open(k, self.top, self.rel, answered, ans_items[0], ref="refs/remotes/origin/main",
                            strict=True, deadline=time.time() + 5.0, env=env, strict_err=True)
        # 2. Unreadable nopick_holds (Stop) or expired deadline yields temporary 'could not be read', not 'answered already'.
        with mock.patch.object(k, "nopick_holds", side_effect=k.Stop("git log failed")):
            why_err, hist_err = k._main_item_verdict(self.top, "main", self.rel, answered, ["D1"],
                                                     source_text=MEMO, reader=a)
        self.assertEqual(hist_err, False)
        self.assertIn("could not be read", why_err)
        self.assertNotIn("answered already", why_err)
        self.assertTrue(k._is_temp_answer_why(why_err))
        why_exp, _ = k._main_item_verdict(self.top, "main", self.rel, answered, ["D1"],
                                          source_text=MEMO, reader=a, deadline=time.time() - 1.0)
        self.assertIn("could not be read", why_exp)
        self.assertTrue(k._is_temp_answer_why(why_exp))

    def test_plumb_where_ignores_echoed_answered_items_and_feedback_only_saves(self):
        doc = (MEMO.replace("➤ Answer:", "➤ Answer: A")
               + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n"
                 "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(doc)
        self.g("commit", "-qam", "D1 answered, D2 open")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed(doc)
        # 1. Partial Save echoing D1='A' and answering D2='B' blames only D2, never D1.
        pin_partial = dict(self.pin, saves=[{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                                             "data": {"items": {"D1": "A", "D2": "B"}}}])
        with mock.patch.object(k, "pins", return_value={self.key: pin_partial}):
            with self.assertRaises(k.AnswerGuardStop) as cm1:
                k.plumb_where(self.key)
        self.assertIn("D2 is still open on main", str(cm1.exception))
        self.assertNotIn("D1", str(cm1.exception))
        # 2. Feedback-only Save with blank items skips D-item comparison (does not blame D2).
        pin_fb_blank = dict(self.pin, saves=[{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                                              "data": {"items": {"D1": "", "D2": ""}, "feedback": "note"}}])
        with mock.patch.object(k, "pins", return_value={self.key: pin_fb_blank}):
            with self.assertRaises(k.AnswerGuardStop) as cm2:
                k.plumb_where(self.key)
        self.assertIn("main needs a PR", str(cm2.exception))
        self.assertNotIn("D2", str(cm2.exception))
        # 3. Feedback-only Save echoing already-answered D1='A' keeps the PR explanation and never blames D1.
        pin_fb_echo = dict(self.pin, saves=[{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                                             "data": {"items": {"D1": "A", "D2": ""}, "feedback": "note"}}])
        with mock.patch.object(k, "pins", return_value={self.key: pin_fb_echo}):
            with self.assertRaises(k.AnswerGuardStop) as cm3:
                k.plumb_where(self.key)
        self.assertIn("main needs a PR", str(cm3.exception))
        self.assertNotIn("D1", str(cm3.exception))

    def test_sheep_pull_reevaluates_refusal_against_newly_drained_saves(self):
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        # 1. Landed branch with D1 answered A and D2 open (changed title on main); pin starts with empty saves.
        doc = (MEMO.replace("➤ Answer:", "➤ Answer: A")
               + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n"
                 "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(doc)
        self.g("commit", "-qam", "two items for pull")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed(doc.replace("Which boat?", "Which hull?"))
        sheep_dir = self.box / "sheep-post-drain"
        sheep_dir.mkdir()
        fb_save = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                   "data": {"items": {"D1": "A", "D2": ""}, "feedback": "just feedback"}}
        def fake_drain(mcp, key, space, **kw):
            k.update_pin(key, lambda p: dict(p, saves=[fb_save]))
            return [fb_save]
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(self.key, lambda _: dict(self.pin, saves=[]))
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", side_effect=fake_drain):
                with self.assertRaises(k.AnswerGuardStop) as cm1:
                    k.sheep_pull(self.key, write=True, plumb=True)
        self.assertIn("main needs a PR", str(cm1.exception))
        self.assertNotIn("D2 title changed", str(cm1.exception))
        self.assertNotIn("D1", str(cm1.exception))
        # 2. Main-keyed non-plumbed write pull: pin starts empty, drain_saves adds a Save carrying displayed sha.
        main_key = "demo@main:" + self.rel
        self.landed(MEMO)
        displayed_sha = self.g("rev-parse", "origin/main")
        self.landed(MEMO.replace("Which route?", "Which harbour?"))
        self.g("checkout", "-q", "main")
        main_save = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                     "data": {"sha": displayed_sha, "items": {"D1": "B"}}}
        def fake_drain_main(mcp, key, space, **kw):
            k.update_pin(key, lambda p: dict(p, saves=[main_save]))
            return [main_save]
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(main_key, lambda _: {"repo_path": str(self.top), "space": "sp-main", "saves": []})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "drain_saves", side_effect=fake_drain_main):
                with self.assertRaises(k.AnswerGuardStop) as cm2:
                    k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
        self.assertIn("D1 title changed on main", str(cm2.exception))

    def test_main_branch_refusal_stops_before_answer_main_on_expired_deadline_or_origin_error(self):
        with mock.patch.object(k, "answer_main", side_effect=AssertionError("must not call answer_main")) as am:
            for branch, rel in (("main", None), ("main", self.rel), ("feature", self.rel)):
                why, hist = k._main_branch_refusal(self.top, branch, rel, deadline=time.time() - 1.0)
                self.assertFalse(hist)
                self.assertTrue(k._is_temp_answer_why(why), (branch, rel, why))
            with mock.patch.object(k, "git", return_value=subprocess.CompletedProcess([], 124, "", "timeout")):
                for branch in ("main", "feature"):
                    why, hist = k._main_branch_refusal(self.top, branch, self.rel)
                    self.assertFalse(hist)
                    self.assertTrue(k._is_temp_answer_why(why), (branch, why))
        am.assert_not_called()

    def test_brief_reused_proves_pr_ancestry_when_merge_commit_leaves_scan_main_none(self):
        # Merge C1 into main via --no-ff while refs/heads/<branch> stays at C1, then another clone pushes brief C2.
        c1 = self.head
        self.g("checkout", "-q", "main")
        self.g("merge", "--no-ff", "-qm", "merge branch", self.branch)
        self.g("push", "-q", "origin", "main")
        self.prs.write_text(json.dumps({self.branch: [{"number": 1, "state": "closed",
            "merged_at": "2026-12-20T00:00:00Z", "head": {"ref": self.branch, "sha": c1},
            "base": {"ref": "main"}}]}))
        pusher = self.box / "pusher" / "demo"
        pusher.parent.mkdir(parents=True, exist_ok=True)
        self.cmd("clone", "-q", str(self.origin), str(pusher))
        self.cmd("checkout", "-q", "-b", self.branch, "origin/" + self.branch, top=pusher)
        brief = pusher / "docs/handoff/new.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("# Next\n\nBrief-only reuse.\n")
        self.cmd("add", ".", top=pusher)
        self.cmd("commit", "-qm", "brief only", top=pusher)
        self.cmd("push", "-q", "origin", self.branch, top=pusher)
        self.g("fetch", "-q", "origin", self.branch, "main")
        a._LANDED.clear()
        reuse = {}
        verdict, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse)
        self.assertEqual((verdict, reuse["confirmed"]), ("unknown", True))
        self.assertIsNone(k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"]))

    def test_drain_doc_road_passes_board_items_to_plumb_where_not_pin_saves(self):
        doc = (MEMO
               + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n"
                 "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(doc)
        self.g("commit", "-qam", "two items")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        pin_d1 = dict(self.pin, saves=[{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                                        "data": {"items": {"D1": "A", "D2": ""}}}])
        fields = h.helmlib.doc_decisions(k, doc, {"D2"})[1]
        env_d2 = {"v": 1, "id": "answer-d2", "kind": "answer", "key": self.key + "#D2",
                  "hash": fields["D2"]["hash"], "text": "B", "at": 1700000000}
        rows_d2 = [(env_d2, True, "Sam", "demo", self.branch, self.rel, "D2")]
        real_guard = k.landed_answer_refusal
        calls = [0]
        def land_mid_drain(*args, **kwargs):
            calls[0] += 1
            if calls[0] == 1:
                return None   # passes first guard in _drain_doc_road, then branch lands before plumb_where
            if calls[0] == 2:
                self.landed(doc.replace("Which route?", "Which harbour?"))
            return real_guard(*args, **kwargs)
        with mock.patch.object(k, "pins", return_value={self.key: pin_d1}), \
                mock.patch.object(k, "landed_answer_refusal", side_effect=land_mid_drain), \
                mock.patch.object(k, "Mcp", side_effect=AssertionError("no live board or page")):
            h._drain_doc_saves(self.key, rows_d2, self.state, time.time())
        rec = self.state["receipts"]["answer-d2"]
        self.assertEqual(rec["state"], "retry")
        self.assertIn("D2 is still open on main", rec["why"])
        self.assertNotIn("D1", rec["why"])

    def test_nopick_holds_strict_unread_ignores_earlier_directory_at_rel(self):
        repo = self.box / "dir-then-file"
        repo.mkdir()
        self.cmd("init", "-q", top=repo)
        (repo / "docs/route.md").mkdir(parents=True)
        (repo / "docs/route.md/old.txt").write_text("was a dir\n")
        self.cmd("add", ".", top=repo)
        self.cmd("commit", "-qm", "dir at rel", top=repo)
        (repo / "docs/route.md/old.txt").unlink()
        (repo / "docs/route.md").rmdir()
        answered = MEMO.replace("➤ Answer:", "➤ Answer: A")
        (repo / "docs/route.md").write_text(answered)
        self.cmd("add", "-A", top=repo)
        self.cmd("commit", "-qm", "file at rel", top=repo)
        self.assertEqual(k.nopick_holds(repo, "HEAD", "docs/route.md", strict_unread=True), {})

    def test_sheep_pull_post_drain_uses_displayed_sha_with_pending_comments(self):
        class Room:
            def __init__(self, *args, **kwargs): pass
            def call(self, *args, **kwargs): return {"ok": True, "tabs": 0}
        two = (MEMO
               + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n"
                 "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        main_key = "demo@main:" + self.rel
        sheep_dir = self.box / "sheep-comments-sha"
        sheep_dir.mkdir()
        # 1. D1 open at sha1, retitled & answered B at sha2; Save submits D1='B' from sha1 + pending D2 comment.
        self.landed(two)
        sha1 = self.g("rev-parse", "origin/main")
        self.landed(two.replace("Which route?", "Which harbour?").replace("➤ Answer:", "➤ Answer: B", 1))
        self.g("checkout", "-q", "main")
        sv1 = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
               "data": {"sha": sha1, "items": {"D1": "B", "D2": ""}}}
        comment_d2 = [{"id": "c1", "anchor": "D2", "text": "pick A", "from": "Sam", "at": "2026-12-24T01:01:00Z",
                       "bot": False, "resolved": False, "replies": []}]
        def fake_drain1(mcp, key, space, **kw):
            k.update_pin(key, lambda p: dict(p, saves=[sv1]))
            return [sv1]
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(main_key, lambda _: {"repo_path": str(self.top), "space": "sp-main", "saves": []})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "comment_threads", return_value=comment_d2), \
                    mock.patch.object(k, "drain_saves", side_effect=fake_drain1):
                with self.assertRaises(k.AnswerGuardStop) as cm1:
                    k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
        self.assertIn("D1 title changed on main", str(cm1.exception))
        self.assertIn("main needs a PR", str(cm1.exception))
        self.assertNotIn("D2 title changed", str(cm1.exception))
        # 2. D1 answered A at sha3, changed to B at sha4; feedback-only Save echoes D1='A' from sha3 + pending D2 comment.
        self.landed(two.replace("➤ Answer:", "➤ Answer: A", 1))
        sha3 = self.g("rev-parse", "origin/main")
        self.landed(two.replace("➤ Answer:", "➤ Answer: B", 1))
        self.g("checkout", "-q", "main")
        sv2 = {"seq": 2, "at": "2026-12-24T02:00:00Z", "from": "Sam",
               "data": {"sha": sha3, "items": {"D1": "A", "D2": ""}, "feedback": "note"}}
        def fake_drain2(mcp, key, space, **kw):
            k.update_pin(key, lambda p: dict(p, saves=[sv2]))
            return [sv2]
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(main_key, lambda _: {"repo_path": str(self.top), "space": "sp-main", "saves": []})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "comment_threads", return_value=comment_d2), \
                    mock.patch.object(k, "drain_saves", side_effect=fake_drain2):
                with self.assertRaises(k.AnswerGuardStop) as cm2:
                    k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
        self.assertIn("needs a PR", str(cm2.exception))
        self.assertNotIn("D1", str(cm2.exception))
        self.assertNotIn("missing on the displayed page", str(cm2.exception))
        # 3. Feedback-only Save at sha_d1 (doc has only D1); D2 added later at sha_d2 before comment -> never blames D2 missing.
        self.landed(MEMO)
        sha_d1 = self.g("rev-parse", "origin/main")
        self.landed(two)
        self.g("checkout", "-q", "main")
        sv_d1 = {"seq": 3, "at": "2026-12-24T03:00:00Z", "from": "Sam",
                 "data": {"sha": sha_d1, "items": {"D1": ""}, "feedback": "note"}}
        def fake_drain3(mcp, key, space, **kw):
            k.update_pin(key, lambda p: dict(p, saves=[sv_d1]))
            return [sv_d1]
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(main_key, lambda _: {"repo_path": str(self.top), "space": "sp-main", "saves": []})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "comment_threads", return_value=comment_d2), \
                    mock.patch.object(k, "drain_saves", side_effect=fake_drain3):
                with self.assertRaises(k.AnswerGuardStop) as cm3:
                    k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
        self.assertIn("needs a PR", str(cm3.exception))
        self.assertNotIn("missing on the displayed page", str(cm3.exception))
        # 4. Feedback-only Save at sha_old_d2; D2 retitled before comment -> never blames D2 title changed.
        sha_old_d2 = self.g("rev-parse", "origin/main")
        self.landed(two.replace("Which boat?", "Which hull?"))
        self.g("checkout", "-q", "main")
        sv_old_d2 = {"seq": 4, "at": "2026-12-24T04:00:00Z", "from": "Sam",
                     "data": {"sha": sha_old_d2, "items": {"D1": "", "D2": ""}, "feedback": "note"}}
        def fake_drain4(mcp, key, space, **kw):
            k.update_pin(key, lambda p: dict(p, saves=[sv_old_d2]))
            return [sv_old_d2]
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(main_key, lambda _: {"repo_path": str(self.top), "space": "sp-main", "saves": []})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "comment_threads", return_value=comment_d2), \
                    mock.patch.object(k, "drain_saves", side_effect=fake_drain4):
                with self.assertRaises(k.AnswerGuardStop) as cm4:
                    k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
        self.assertIn("needs a PR", str(cm4.exception))
        self.assertNotIn("D2 title changed", str(cm4.exception))
        # 5. Comment on D2 that is answered on main still reports D2 answered already.
        self.landed(two.replace("➤ Answer:\n", "➤ Answer: A\n"))
        self.g("checkout", "-q", "main")
        with mock.patch.object(k, "SHEEP_STATE", sheep_dir), mock.patch.object(k, "pins", side_effect=REAL_PINS):
            k.update_pin(main_key, lambda _: {"repo_path": str(self.top), "space": "sp-main", "saves": []})
            with mock.patch.object(k, "Mcp", Room), mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "comment_threads", return_value=comment_d2), \
                    mock.patch.object(k, "drain_saves", side_effect=fake_drain3):
                with self.assertRaises(k.AnswerGuardStop) as cm5:
                    k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
        self.assertIn("D2 is answered already on main", str(cm5.exception))

    def test_displayed_sha_ignores_blank_echoed_keys_and_approve_only_saves(self):
        main_key = "demo@main:" + self.rel
        self.landed(MEMO)
        s1 = self.g("rev-parse", "origin/main")
        self.landed(MEMO.replace("Which route?", "Which harbour?"))
        s2 = self.g("rev-parse", "origin/main")
        self.g("checkout", "-q", "main")
        sv_ans = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                  "data": {"sha": s1, "items": {"D1": "B", "D2": ""}}}
        sv_fb = {"seq": 2, "at": "2026-12-24T01:05:00Z", "from": "Sam",
                 "data": {"sha": s2, "items": {"D1": "", "D2": ""}, "feedback": "note"}}
        # 1. lookout_act grouping answer Save at s1 with feedback-only Save echoing blank D1 at s2 keeps title check.
        main_ev = dict(self.event, doc=main_key, branch="main", items=["D1"], seqs=[1, 2])
        with mock.patch.object(k, "pins", return_value={main_key: {"repo_path": str(self.top), "space": "sp",
                "saves": [sv_ans, sv_fb]}}), \
                mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            row = k.lookout_act(main_ev, "test-host", [], False)
        self.assertIn("D1 title changed on main", row["card"])
        # 2. sheep_pull pre-drain guard skips Approve-only Saves (with or without sha) beside Answer Save at s1.
        for ap_data in ({"approve": True}, {"approve": True, "sha": s2}):
            sv_ap = {"seq": 3, "at": "2026-12-24T01:10:00Z", "from": "Sam", "data": ap_data}
            with mock.patch.object(k, "pins", return_value={main_key: {"repo_path": str(self.top), "space": "sp",
                    "saves": [sv_ans, sv_ap]}}):
                with self.assertRaises(k.AnswerGuardStop) as cm:
                    k.sheep_pull(str(self.top / self.rel), write=True, plumb=False)
            self.assertIn("D1 title changed on main", str(cm.exception))

    def test_pruned_landed_branch_filters_echoed_items_against_displayed_or_main(self):
        doc = (MEMO.replace("➤ Answer:", "➤ Answer: A")
               + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n"
                 "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(doc)
        self.g("commit", "-qam", "D1 answered, D2 open")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed(doc)
        # Delete branch on origin and prune both local and remote-tracking refs; merged PR keeps landing proof.
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        self.g("branch", "-D", self.branch)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        a._LANDED.clear()
        pin_fb = dict(self.pin, saves=[{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                                        "data": {"items": {"D1": "A", "D2": ""}, "feedback": "note"}}])
        with mock.patch.object(k, "pins", return_value={self.key: pin_fb}):
            with self.assertRaises(k.AnswerGuardStop) as cm1:
                k.plumb_where(self.key, origin_tip=True)
        self.assertIn("main needs a PR", str(cm1.exception))
        self.assertNotIn("D1", str(cm1.exception))
        pin_partial = dict(self.pin, saves=[{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                                             "data": {"items": {"D1": "A", "D2": "B"}}}])
        with mock.patch.object(k, "pins", return_value={self.key: pin_partial}):
            with self.assertRaises(k.AnswerGuardStop) as cm2:
                k.plumb_where(self.key, origin_tip=True)
        self.assertIn("main needs a PR", str(cm2.exception))
        self.assertNotIn("D1", str(cm2.exception))
        # When the Save carries a readable displayed sha, open and title-change checks work on both plumb_where and lookout_act.
        pin_sha = dict(self.pin, saves=[{"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                                         "data": {"sha": self.head, "items": {"D1": "A", "D2": "B"}}}])
        ev_d2 = dict(self.event, items=["D2"], seqs=[1])
        with mock.patch.object(k, "pins", return_value={self.key: pin_sha}), \
                mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            with self.assertRaises(k.AnswerGuardStop) as cm_open:
                k.plumb_where(self.key, origin_tip=True)
            row_open = k.lookout_act(ev_d2, "test-host", [], False)
        self.assertIn("D2 is still open on main", str(cm_open.exception))
        self.assertNotIn("D1", str(cm_open.exception))
        self.assertIn("D2 is still open on main", row_open["card"])
        self.assertIn("main needs a PR", row_open["card"])
        self.assertNotIn("D1", row_open["card"])
        self.landed(doc.replace("Which boat?", "Which hull?"))
        with mock.patch.object(k, "pins", return_value={self.key: pin_sha}), \
                mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            with self.assertRaises(k.AnswerGuardStop) as cm3:
                k.plumb_where(self.key, origin_tip=True)
            row_chg = k.lookout_act(ev_d2, "test-host", [], False)
        self.assertIn("D2 title changed on main", str(cm3.exception))
        self.assertNotIn("D1", str(cm3.exception))
        self.assertIn("D2 title changed on main", row_chg["card"])
        self.assertNotIn("D1", row_chg["card"])

    def test_displayed_source_ignores_echoed_and_already_landed_items_in_feedback_saves(self):
        doc_open = (MEMO
                    + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n"
                      "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        doc_a = doc_open.replace("➤ Answer:", "➤ Answer: A", 1)
        doc_a_hull = doc_a.replace("Which boat?", "Which hull?")
        doc_b_hull = doc_a_hull.replace("➤ Answer: A", "➤ Answer: B", 1)
        self.landed(doc_open)
        s0 = self.g("rev-parse", "origin/main")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(doc_a)
        self.g("commit", "-qam", "D1 answered A, D2 open")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed(doc_a)
        s1 = self.g("rev-parse", "origin/main")
        self.landed(doc_a_hull)
        s2 = self.g("rev-parse", "origin/main")
        # 1. D1='A' unchanged at s2 while D2 retitled: feedback Save echoing D1='A' at s2 does not discard sv1's s1 SHA.
        sv1 = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
               "data": {"sha": s1, "items": {"D1": "A", "D2": "B"}}}
        sv2 = {"seq": 2, "at": "2026-12-24T01:05:00Z", "from": "Sam",
               "data": {"sha": s2, "items": {"D1": "A", "D2": ""}, "feedback": "note"}}
        why_m1, hist_m1 = k._main_branch_refusal(self.top, "main", self.rel, item_ids=None, saves=[sv1, sv2])
        self.assertFalse(hist_m1)
        self.assertIn("D2 title changed on main", why_m1)
        self.assertNotIn("D1", why_m1)
        # Same on a pruned landed branch via both plumb_where and lookout_act.
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        self.g("branch", "-D", self.branch)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        a._LANDED.clear()
        pin_mix = dict(self.pin, saves=[sv1, sv2])
        ev_mix = dict(self.event, items=["D2"], seqs=[1, 2])
        with mock.patch.object(k, "pins", return_value={self.key: pin_mix}), \
                mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            with self.assertRaises(k.AnswerGuardStop) as cm_pruned:
                k.plumb_where(self.key, origin_tip=True)
            row_pruned = k.lookout_act(ev_mix, "test-host", [], False)
        self.assertIn("D2 title changed on main", str(cm_pruned.exception))
        self.assertNotIn("D1", str(cm_pruned.exception))
        self.assertIn("D2 title changed on main", row_pruned["card"])
        self.assertNotIn("D1", row_pruned["card"])
        # 2. D1 also changed A -> B at s4: neither item_ids=None nor lookout_events' ['D1', 'D2'] drops D2 or blames D1.
        self.landed(doc_b_hull)
        s4 = self.g("rev-parse", "origin/main")
        sv2_s4 = {"seq": 2, "at": "2026-12-24T01:05:00Z", "from": "Sam",
                  "data": {"sha": s4, "items": {"D1": "B", "D2": ""}, "feedback": "note"}}
        for ids in (None, ["D1", "D2"]):
            why_m4, _ = k._main_branch_refusal(self.top, "main", self.rel, item_ids=ids, saves=[sv1, sv2_s4])
            self.assertIn("D2 title changed on main", why_m4, ids)
            self.assertNotIn("D1", why_m4, ids)
        # 3. Un-reloaded tab at s0 submitting D1='A' + feedback beside s1's D2='B' preserves both per-item verdicts.
        self.landed(doc_a_hull)
        sv_old = {"seq": 3, "at": "2026-12-24T01:10:00Z", "from": "Sam",
                  "data": {"sha": s0, "items": {"D1": "A"}, "feedback": "note"}}
        sv_new = {"seq": 4, "at": "2026-12-24T01:12:00Z", "from": "Sam",
                  "data": {"sha": s1, "items": {"D2": "B"}}}
        why_old, _ = k._main_branch_refusal(self.top, "main", self.rel, item_ids=None, saves=[sv_old, sv_new])
        self.assertIn("D1 is answered already on main", why_old)
        self.assertIn("D2 title changed on main", why_old)

    def test_submitted_items_matching_main_box_preserve_reopened_and_answered_verdicts(self):
        doc_open = (MEMO
                    + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n"
                      "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(doc_open)
        self.g("commit", "-qam", "both open on branch")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed(doc_open)
        s0 = self.g("rev-parse", "origin/main")
        # 1. Option text changed (First -> East) under same title and answered D1='A' on main.
        self.landed(doc_open.replace("- A — First", "- A — East").replace("➤ Answer:", "➤ Answer: A", 1))
        main_key = "demo@main:" + self.rel
        sv_d1 = {"seq": 3, "at": "2026-12-24T01:10:00Z", "from": "Sam",
                 "data": {"sha": s0, "items": {"D1": "A"}}}
        sv_both = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                   "data": {"sha": s0, "items": {"D1": "A", "D2": "B"}}}
        sv_d1_fb = {"seq": 2, "at": "2026-12-24T01:05:00Z", "from": "Sam",
                    "data": {"sha": s0, "items": {"D1": "A"}, "feedback": "note"}}
        why_opt, _ = k._main_branch_refusal(self.top, "main", self.rel, item_ids=["D1"], saves=[sv_d1])
        self.assertIn("D1 is answered already on main", why_opt)
        # 2. Same question on main with D1 answered 'A' and D2 open: single Save from s0 still reports D1 answered.
        self.landed(doc_open.replace("➤ Answer:", "➤ Answer: A", 1))
        why_one, _ = k._main_branch_refusal(self.top, "main", self.rel, item_ids=None, saves=[sv_d1])
        self.assertIn("D1 is answered already on main", why_one)
        why_pair, _ = k._main_branch_refusal(self.top, "main", self.rel, item_ids=None, saves=[sv_both])
        self.assertIn("D1 is answered already on main", why_pair)
        self.assertIn("D2 is still open on main", why_pair)
        # Pruned landed branch for option-changed D1='A'.
        self.landed(doc_open.replace("- A — First", "- A — East").replace("➤ Answer:", "➤ Answer: A", 1))
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        self.g("branch", "-D", self.branch)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        a._LANDED.clear()
        with mock.patch.object(k, "pins", return_value={self.key: dict(self.pin, saves=[sv_d1])}):
            with self.assertRaises(k.AnswerGuardStop) as cm_opt:
                k.plumb_where(self.key, origin_tip=True)
        self.assertIn("D1 is answered already on main", str(cm_opt.exception))
        # 3. Reopened D1 overwritten to 'A' by builder commit + D2 answered 'A' on main.
        doc_reopen = (doc_open.replace("➤ Answer:", "➤ Answer: maybe later\n  > **Reopened.** no listed option picked (2026-12-24)", 1)
                      .replace("➤ Answer:\n", "➤ Answer: A\n"))
        self.landed(doc_reopen)
        (self.top / self.rel).write_text(doc_reopen.replace("➤ Answer: maybe later", "➤ Answer: A", 1))
        self.g("commit", "-qam", "builder overwrite\n\nCo-Authored-By: Claude")
        self.g("push", "-q", "origin", "main")
        # Main-keyed lookout_act & _main_branch_refusal preserve reopened D1 + PR notice.
        main_ev = dict(self.event, doc=main_key, branch="main", items=["D1", "D2"], seqs=[1])
        with mock.patch.object(k, "pins", return_value={main_key: {"repo_path": str(self.top), "space": "sp",
                "saves": [sv_both]}}), mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            row_m = k.lookout_act(main_ev, "test-host", [], False)
        self.assertIn("D2 is answered already on main", row_m["card"])
        self.assertIn("D1 is still open on main", row_m["card"])
        self.assertIn("main needs a PR", row_m["card"])
        why_fb, _ = k._main_branch_refusal(self.top, "main", self.rel, item_ids=None, saves=[sv_d1_fb])
        self.assertIn("D1 is still open on main", why_fb)
        self.assertIn("needs a PR", why_fb)
        # Pruned landed branch lookout_act & plumb_where agree with surviving branch.
        pin_both = dict(self.pin, saves=[sv_both])
        ev_both = dict(self.event, items=["D1", "D2"], seqs=[1])
        with mock.patch.object(k, "pins", return_value={self.key: pin_both}), \
                mock.patch.object(k, "page_saves_outcome"), mock.patch.object(k, "pass_rows", return_value=[]):
            with self.assertRaises(k.AnswerGuardStop) as cm_pruned:
                k.plumb_where(self.key, origin_tip=True)
            row_p = k.lookout_act(ev_both, "test-host", [], False)
        for text in (str(cm_pruned.exception), row_p["card"]):
            self.assertIn("D2 is answered already on main", text)
            self.assertIn("D1 is still open on main", text)
            self.assertIn("main needs a PR", text)

    def test_displayed_source_unread_blob_returns_temporary_retry_and_preserves_prior_reason(self):
        self.landed(MEMO)
        s1 = self.g("rev-parse", "origin/main")
        self.landed(MEMO.replace("Which route?", "Which harbour?"))
        sv = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
              "data": {"sha": s1, "items": {"D1": "B"}}}
        # Baseline: readable s1 detects title change.
        prior_why, hist0 = k._main_branch_refusal(self.top, "main", self.rel, item_ids=["D1"], saves=[sv])
        self.assertFalse(hist0)
        self.assertIn("D1 title changed on main", prior_why)
        # 1. Unread blob on existing commit s1 returns temporary retry, preserving prior specific reason.
        real_blob = k._read_git_blob
        def unread_s1(top, ref, rel, **kw):
            if ref == s1:
                return "unread", "timed out reading " + rel
            return real_blob(top, ref, rel, **kw)
        with mock.patch.object(k, "_read_git_blob", side_effect=unread_s1):
            why_tmp, hist_tmp = k._main_branch_refusal(self.top, "main", self.rel, item_ids=["D1"], saves=[sv])
        self.assertFalse(hist_tmp)
        self.assertTrue(k._is_temp_answer_why(why_tmp), why_tmp)
        self.assertIn("could not be read", why_tmp)
        merged, kept_prior = k._merge_prior_why(why_tmp, prior_why)
        self.assertIn("D1 title changed on main", merged)
        self.assertEqual(kept_prior, prior_why)
        # 2. Same temporary retry on a pruned landed branch.
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        self.g("branch", "-D", self.branch)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        a._LANDED.clear()
        with mock.patch.object(k, "_read_git_blob", side_effect=unread_s1):
            why_pruned, hist_p = k.landed_answer_refusal(self.top, self.branch, self.rel, item_ids=["D1"], saves=[sv])
        self.assertFalse(hist_p)
        self.assertTrue(k._is_temp_answer_why(why_pruned), why_pruned)
        self.assertIn("could not be read", why_pruned)
        # 3. Exhausted budget inside _displayed_source returns unread detail.
        _, _, unread_exp = k._displayed_source(self.top, self.rel, [sv], MEMO, item_ids=["D1"],
                                               deadline=time.time() - 1.0)
        self.assertIsNotNone(unread_exp)
        self.assertIn("budget exhausted", unread_exp)
        # 4. Absent/pruned commit still resolves as missing (non-temporary PR fallback).
        sv_gone = {"seq": 2, "at": "2026-12-24T01:05:00Z", "from": "Sam",
                   "data": {"sha": "0" * 40, "items": {"D1": "B"}}}
        why_gone, _ = k._main_branch_refusal(self.top, "main", self.rel, item_ids=["D1"], saves=[sv_gone])
        self.assertFalse(k._is_temp_answer_why(why_gone), why_gone)
        self.assertIn("needs a PR", why_gone)
        self.assertNotIn("still open", why_gone)

    def test_lookout_events_to_act_recovers_submitted_items_matching_main_box(self):
        doc_open = (MEMO
                    + "\n- **D2 — Which boat?**\n  - A — Sloop\n  - B — Ketch\n\n"
                      "  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(doc_open)
        self.g("commit", "-qam", "both open on branch")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed(doc_open)
        s0 = self.g("rev-parse", "origin/main")
        # Prune branch refs to exercise approve_split routing of a pruned landed branch too.
        self.cmd("--git-dir", str(self.origin), "update-ref", "-d", "refs/heads/" + self.branch)
        self.g("branch", "-D", self.branch)
        self.g("update-ref", "-d", "refs/remotes/origin/" + self.branch)
        a._LANDED.clear()
        main_key = "demo@main:" + self.rel
        sv_both = {"seq": 1, "at": "2026-12-24T01:00:00Z", "from": "Sam",
                   "data": {"sha": s0, "items": {"D1": "A", "D2": "B"}}}
        sv_d1_fb = {"seq": 2, "at": "2026-12-24T01:05:00Z", "from": "Sam",
                    "data": {"sha": s0, "items": {"D1": "A"}, "feedback": "note"}}

        def run_pass(pinned, asks, only_key):
            mcp = mock.MagicMock()
            mcp.key = "k"
            prev = {"open": {}, "comments": {}, "pending": [], "read": {}}
            with mock.patch.object(k, "pins", return_value=pinned), \
                    mock.patch.object(k, "drain_saves"), \
                    mock.patch.object(k, "sheep_key", return_value="k"), \
                    mock.patch.object(k, "sheep_comments", return_value={"comments": []}), \
                    mock.patch.object(k, "watch_silent", return_value=None), \
                    mock.patch.object(k, "page_saves_outcome"), \
                    mock.patch.object(k, "pass_rows", return_value=[]):
                evs, _ = k.lookout_events(asks, prev, pinned, [], [mcp, 0], True, [], only={only_key})
                save_evs = [e for e in evs if e["kind"] == "save"]
                self.assertEqual(len(save_evs), 1, save_evs)
                ev = save_evs[0]
                row = k.lookout_act(ev, "test-host", [], False)
            return ev, row

        def main_pin(sv):
            return {main_key: {"repo_path": str(self.top), "space": "sp-main", "saves": [sv]}}

        def approve_pin(sv):
            return {self.key: {"repo_path": str(self.top), "space": "sp-br",
                               "approve_drawn": k.now_ts(), "saves": [sv]}}

        # 1. Option text changed on main (First -> East), D1 answered A, D2 open.
        self.landed(doc_open.replace("- A — First", "- A — East").replace("➤ Answer:", "➤ Answer: A", 1))
        for label, pinned, asks, only_key in (
            ("main-both", main_pin(sv_both), {main_key: ["D1", "D2"]}, main_key),
            ("approve-both", approve_pin(sv_both), {}, self.key),
        ):
            ev, row = run_pass(pinned, asks, only_key)
            self.assertEqual(ev["doc"], main_key, label)
            self.assertEqual(ev["items"], ["D2"], label)
            self.assertIn("D1 is answered already on main", row["card"], label)
            self.assertIn("D2 is still open on main", row["card"], label)
            self.assertIn("main needs a PR", row["card"], label)
        for label, pinned, asks, only_key in (
            ("main-fb", main_pin(sv_d1_fb), {main_key: ["D1", "D2"]}, main_key),
            ("approve-fb", approve_pin(sv_d1_fb), {}, self.key),
        ):
            ev, row = run_pass(pinned, asks, only_key)
            self.assertEqual(ev["doc"], main_key, label)
            self.assertEqual(ev["items"], [], label)
            self.assertIn("D1 is answered already on main", row["card"], label)

        # 2. Same question on main with D1 answered A and D2 open.
        self.landed(doc_open.replace("➤ Answer:", "➤ Answer: A", 1))
        s1 = self.g("rev-parse", "origin/main")
        for label, pinned, asks, only_key in (
            ("same-main", main_pin(sv_both), {main_key: ["D1", "D2"]}, main_key),
            ("same-approve", approve_pin(sv_both), {}, self.key),
        ):
            ev, row = run_pass(pinned, asks, only_key)
            self.assertEqual(ev["doc"], main_key, label)
            self.assertEqual(ev["items"], ["D2"], label)
            self.assertIn("D1 is answered already on main", row["card"], label)
            self.assertIn("D2 is still open on main", row["card"], label)
            self.assertIn("main needs a PR", row["card"], label)
        # Echoed already-answered D1 from s1 (where D1 was already A) beside feedback still skips D1.
        sv_echo = {"seq": 3, "at": "2026-12-24T01:10:00Z", "from": "Sam",
                   "data": {"sha": s1, "items": {"D1": "A"}, "feedback": "note"}}
        ev_echo, row_echo = run_pass(main_pin(sv_echo), {main_key: ["D2"]}, main_key)
        self.assertEqual(ev_echo["items"], [])
        self.assertIn("needs a PR", row_echo["card"])
        self.assertNotIn("D1", row_echo["card"])

        # 3. Reopened D1 (overwritten to A by builder commit) + D2 answered A on main.
        doc_reopen = (doc_open.replace("➤ Answer:", "➤ Answer: maybe later\n  > **Reopened.** no listed option picked (2026-12-24)", 1)
                      .replace("➤ Answer:\n", "➤ Answer: A\n"))
        self.landed(doc_reopen)
        (self.top / self.rel).write_text(doc_reopen.replace("➤ Answer: maybe later", "➤ Answer: A", 1))
        self.g("commit", "-qam", "builder overwrite\n\nCo-Authored-By: Claude")
        self.g("push", "-q", "origin", "main")
        ev_rb, row_rb = run_pass(main_pin(sv_both), {main_key: ["D1", "D2"]}, main_key)
        self.assertEqual(ev_rb["items"], ["D2"])
        self.assertIn("D2 is answered already on main", row_rb["card"])
        self.assertIn("D1 is still open on main", row_rb["card"])
        self.assertIn("main needs a PR", row_rb["card"])
        ev_rf, row_rf = run_pass(main_pin(sv_d1_fb), {main_key: ["D1", "D2"]}, main_key)
        self.assertEqual(ev_rf["items"], [])
        self.assertIn("D1 is still open on main", row_rf["card"])
        self.assertIn("needs a PR", row_rf["card"])
        # Reopened D1 (overwritten to A) + D2 still open on pruned approve_drawn branch routed by approve_split.
        doc_reopen_d2open = doc_open.replace(
            "➤ Answer:", "➤ Answer: maybe later\n  > **Reopened.** no listed option picked (2026-12-24)", 1)
        self.landed(doc_reopen_d2open)
        (self.top / self.rel).write_text(doc_reopen_d2open.replace("➤ Answer: maybe later", "➤ Answer: A", 1))
        self.g("commit", "-qam", "builder overwrite 2\n\nCo-Authored-By: Claude")
        self.g("push", "-q", "origin", "main")
        ev_ra, row_ra = run_pass(approve_pin(sv_d1_fb), {}, self.key)
        self.assertEqual(ev_ra["doc"], main_key)
        self.assertEqual(ev_ra["items"], [])
        self.assertIn("D1 is still open on main", row_ra["card"])
        self.assertIn("needs a PR", row_ra["card"])

    def proof(self):
        a._LANDED.clear()
        reuse = {}
        verdict, _ = a.branch_landed(self.top, self.branch, confirm=True, fresh=True, reuse=reuse)
        return verdict, reuse["confirmed"]

    def test_an_original_brief_amended_after_the_landing_is_no_new_brief(self):
        self.old_brief()
        self.g("checkout", "-q", self.branch)
        self.commit_at("original brief, reworded", extra=("--amend",))
        self.g("push", "-qf", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.assertIn("commit (amend)", self.g("reflog", "show", "HEAD"))
        self.assertEqual(self.proof(), ("unknown", False))
        self.assertIn("cannot tell whether", k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])[0])

    def test_a_new_brief_with_a_name_past_ascii_is_proved(self):
        self.reuse_by_brief("n\u00e4chste.md")
        self.assertEqual(self.proof(), ("unknown", True))

    def test_one_judgement_asks_github_and_scans_main_once_for_all_its_briefs(self):
        self.g("checkout", "-q", self.branch)
        folder = self.top / "docs/handoff"
        folder.mkdir(parents=True, exist_ok=True)
        for n in range(4):
            (folder / ("old%d.md" % n)).write_text("# Original work %d\n" % n)
        self.g("add", ".")
        self.commit_at("original briefs")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed()
        lm = a.helmlib._landed_mod()
        real, asked = a.brief_reused, []
        def briefs_only(*args, **kw):   # the landing's own judgement reads both roads too: count the briefs' alone
            with mock.patch.object(a.helmlib, "_landed_mod", return_value=lm), \
                    mock.patch.object(lm, "_prs", side_effect=lambda *x, **y: asked.append("prs") or []), \
                    mock.patch.object(lm, "scan_main", side_effect=lambda *x, **y: asked.append("scan")):
                return real(*args, **kw)
        with mock.patch.object(a, "brief_reused", side_effect=briefs_only) as briefs:
            self.assertEqual(self.proof(), ("unknown", False))
        self.assertEqual((briefs.call_count, sorted(asked)), (4, ["prs", "scan"]))
        def fails(*x, **y):
            asked.append("prs")
            raise lm.Unknown("no answer")
        asked.clear()
        shared, tip = {}, self.g("rev-parse", "refs/remotes/origin/" + self.branch)
        with mock.patch.object(a.helmlib, "_landed_mod", return_value=lm), mock.patch.object(lm, "_prs", side_effect=fails):
            for n in range(2):
                self.assertFalse(a.brief_reused(self.top, self.branch, "docs/handoff/old%d.md" % n, tip=tip,
                                                confirmed=True, shared=shared))
        self.assertEqual(asked, ["prs"])

    def test_a_save_is_judged_by_the_page_it_was_given_on_while_the_branch_stands(self):
        shown = self.g("rev-parse", "refs/remotes/origin/" + self.branch)
        reworded = MEMO.replace("Which route?", "Which vendor pays?")
        self.g("checkout", "-q", self.branch)
        (self.top / self.rel).write_text(reworded)
        self.g("commit", "-qam", "reword the question")
        self.head = self.g("rev-parse", "HEAD")
        self.g("push", "-q", "origin", self.branch)
        self.g("checkout", "-q", "main")
        self.landed(reworded)
        def why(sha):
            save = {"seq": 1, "data": {"sha": sha, "items": {"D1": "B"}}}
            return k.landed_answer_refusal(self.top, self.branch, self.rel, saves=[save])[0]
        self.assertIn("D1 title changed on main", why(shown))
        self.assertIn("D1 is still open on main", why(self.head))
        self.assertIn("D1 is still open on main", why(""))   # an old page that names no revision: the branch's copy

    def test_a_main_that_does_not_parse_is_no_passing_failure(self):
        twice = MEMO + MEMO[MEMO.index("- **D1"):]
        self.landed(twice)
        why, historical = k.landed_answer_refusal(self.top, self.branch, self.rel, ["D1"])
        self.assertIn("does not parse", why)
        self.assertEqual((k._is_temp_answer_why(why), historical), (False, False))

    def test_a_second_verdict_that_fails_keeps_the_first_ones_reason(self):
        first = "This branch has landed; D1 is answered already on main; D2 is still open on main (main needs a PR)"
        failed = "main could not be read (timed out); saved words wait for retry"
        both = k._merge_prior_why(failed, first)[0]
        self.assertEqual(both, "%s (previously: %s)" % (failed, first))
        # the receipt's or the row's own merge neither nests it nor puts an older reason in its place
        self.assertEqual(k._merge_prior_why(both, "an older reason"), (both, first))
        doc = (MEMO.replace("\u27a4 Answer:", "\u27a4 Answer: A")
               + "\n- **D2 \u2014 Which boat?**\n  - A \u2014 Sloop\n  - B \u2014 Ketch\n\n"
                 "  Reversible: yes\n\n  \u27a4 Recommended: A\n\n  \u27a4 Answer:\n")
        rows = []
        for d in ("D1", "D2"):
            fields = h.helmlib.doc_decisions(k, doc.replace("\u27a4 Answer: A", "\u27a4 Answer:"), {d})[1]
            rows.append(({"v": 1, "id": "answer-" + d, "kind": "answer", "key": self.key + "#" + d,
                          "hash": fields[d]["hash"], "text": "A", "at": 1700000000},
                         True, "Sam", "demo", self.branch, self.rel, d))
        self.landed(doc)
        with mock.patch.object(k, "landed_answer_refusal", side_effect=[(first, False), (failed, False)]) as guard, \
                mock.patch.object(k, "Mcp", side_effect=AssertionError("no live board or page")):
            h._drain_doc_saves(self.key, rows, self.state, time.time())
        self.assertEqual(guard.call_count, 2)
        self.assertEqual(self.state["receipts"]["answer-D1"]["state"], "pushed")
        self.assertEqual(self.state["receipts"]["answer-D2"]["why"], both)

    def test_a_question_not_compared_is_named_beside_one_that_was(self):
        doc = (MEMO + "\n- **D2 \u2014 Which boat?**\n  - A \u2014 Sloop\n  - B \u2014 Ketch\n\n"
                      "  Reversible: yes\n\n  \u27a4 Recommended: A\n\n  \u27a4 Answer:\n")
        self.landed(doc)
        save = {"seq": 1, "data": {"sha": self.g("rev-parse", "origin/main"), "items": {"D1": "B"}}}
        why = k._main_branch_refusal(self.top, "main", self.rel, saves=[save], extra_items=["D2"])[0]
        self.assertIn("D1 is still open on main", why)
        self.assertIn("D2 waits too, not compared with its page", why)


if __name__ == "__main__":
    unittest.main()
