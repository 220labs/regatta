"""Stop questions: real commits, owner provenance, curation, page updates and stop comments. Offline."""
import contextlib
import gzip
import http.server
import importlib.machinery
import io
import json
import os
from pathlib import Path
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


KEEL, TEMP = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.argv = [sys.argv[0]] + sys.argv[3:]
sys.path.insert(0, str(KEEL.parents[2] / "regatta/tests"))
from own_config import own
own(TEMP, "stop_docs")
# landing.sh moves HOME: the suite's own git identity, or a commit fails where none survives the move (CircleCI's twin)
os.environ["GIT_CONFIG_GLOBAL"] = str(TEMP / "stop_docs-gitconfig")
Path(os.environ["GIT_CONFIG_GLOBAL"]).write_text("[user]\n\tname = Test\n\temail = t@t\n"
                                                 "[init]\n\tdefaultBranch = main\n")
k = importlib.machinery.SourceFileLoader("stop_docs_keel", str(KEEL)).load_module()
s = k.load_lib("stop_docs")
# Peers: modules/wharf-runs/bin/build-review and modules/wharf-runs/bin/autofinish-run.
BR = KEEL.parents[2] / "wharf-runs/bin/build-review"
af = importlib.machinery.SourceFileLoader("stop_docs_af", str(BR.with_name("autofinish-run"))).load_module()
PLAN = "# Source design\n\n## Action plan\n\n- **S1 — Keep the data** · status: done\n\n## Notes\n\nKeep this.\n"
LINE = "[course](https://example.invalid/page) | [github](https://github.com/test/repo/doc)"
# The fields spacesheep's `create_version` takes, as this repo's callers send them (keel's answers_road and this retry,
# helm's deploy_data): the stand-in refuses any other, as the server refuses a field its tool does not take (issue
# [keel-second-host-parent]: `title`, `uuid`, `version_name` or `team` sent to it would be the hidden `deploy`'s).
CREATE_VERSION_FIELDS = {"space_id", "parent", "label", "files", "replacements", "keep_others", "background", "live_patch"}
# answer_source's refusal of a relay it could not bind; test_a_failed_read_of_a_rewritten_relay_is_a_wait reads the real one
UNBOUND = "D1's answer was written by 0123abcde (x), under an agent's trailer: neither the owner's commit; its owner's " \
    "relay line is unbound: no history of claude/x a rewrite left behind holds it as a relay commit of this item wrote it, " \
    "here or on origin (%s)"


def roomless(pin):
    """PIN without the empty fields a read of an empty room leaves (deploy_guard, before each send)."""
    return {f: v for f, v in pin.items() if v or f not in ("saves", "events_after", "events_at", "opens_seen", "reads_seen")}


class StopDocs(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(self.scratch.cleanup)
        self.top = Path(self.scratch.name) / "repo"
        self.top.mkdir()
        self.git("init", "-q", "-b", "main")
        (self.top / "docs").mkdir()
        (self.top / "docs/source.md").write_text(PLAN)
        (self.top / "TODO.md").write_text("# TODO\n")
        self.save("source")
        self.git("checkout", "-q", "-b", "claude/test/2026-12-13-demo")
        self.doc = self.top / "docs/handoff/2026-12-13-demo-ask.md"

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.top), *args], text=True, stderr=subprocess.PIPE).strip()

    def save(self, message, agent=False):
        self.git("add", "-A")
        self.git("commit", "-qm", message + ("\n\n" + s.TRAILER if agent else ""))

    def add(self, source="docs/source.md#S1"):
        a = NS(repo=str(self.top), doc=str(self.doc.relative_to(self.top)), source=source,
               question="Which data loss is acceptable?", option=["A=keep the old data", "B=remove the old data"],
               recommend="A", why="Deleting these records cannot be undone")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(s.add(k, a), 0)

    def answer(self, agent=False, applied=True):
        text = self.doc.read_text().replace("➤ Answer:", "➤ Answer: B")
        if applied:
            text += "\n> **Applied.** Built on B.\n"
        self.doc.write_text(text)
        self.save("answer", agent=agent)

    def test_commit_line_and_landing_hold(self):
        self.add()
        self.assertFalse(k.lint(self.doc.read_text())[0])
        self.assertIn("Ask: docs/handoff/2026-12-13-demo-ask.md#D1", self.git("log", "-1", "--format=%B"))
        self.assertIn(s.TRAILER, self.git("log", "-1", "--format=%B"))
        self.assertEqual(self.git("status", "--porcelain"), "")
        with patch.object(k, "line", side_effect=lambda _: print(LINE)):
            self.assertEqual(s.handover(k, self.doc)[1], LINE)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(k.landing(self.top, "main"), 1)
        self.assertIn("stop doc:", out.getvalue())

    def test_command_creates_a_committed_question(self):
        run = subprocess.run([str(KEEL), "stop", "add", "--repo", str(self.top),
                              "--doc", str(self.doc.relative_to(self.top)), "--source", "docs/source.md#S1",
                              "--question", "Which data may go?", "--option", "A=keep it", "--option", "B=remove it",
                              "--recommend", "A", "--why", "Removing these records is irreversible"],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(k.lint(self.doc.read_text())[0])

    def test_new_question_goes_before_open_feedback(self):
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text("# Brief\n\n## Open feedback\n\nKeep these owner words.\n")
        self.save("brief feedback")
        self.add()
        text = self.doc.read_text()
        self.assertLess(text.index("- **D1"), text.index("## Open feedback"))
        self.assertEqual(text.count("Keep these owner words."), 1)

    def test_feedback_and_sidecars_are_settled_before_pruning(self):
        self.add()
        self.answer()
        text = self.doc.read_text()
        self.doc.write_text(text + "\n## Open feedback\n\nKeep a copy of these records too.\n")
        self.save("owner feedback")
        with self.assertRaisesRegex(k.Stop, "open feedback"):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        self.doc.write_text(text)
        target = self.top / "docs/source.md"
        target.write_text(PLAN + "\nKeep a copy of these records too.\n")
        sidecars = [self.doc.with_suffix(ext) for ext in (".review", ".save")]
        for p in sidecars:
            p.write_text("fixture")
        self.save("feedback folded into the source", agent=True)
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        self.assertFalse(any(p.exists() for p in sidecars))
        self.assertIn("Keep a copy of these records too.", target.read_text())

    def test_fold_refuses_linked_questions_before_resolving_them(self):
        self.add()
        self.answer()
        actual = self.doc.with_name("saved-question.md")
        self.doc.rename(actual)
        self.doc.symlink_to(actual.name)
        self.save("a linked question", agent=True)
        with self.assertRaisesRegex(k.Stop, "linked paths"):
            s.fold(k, self.doc)
        self.assertTrue(actual.exists())
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)

    def test_ask_doc_naming_a_step_keeps_its_step_obligations(self):
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text("# Ask\nSteps: S1 of docs/source.md\nTask: build the step\n")
        target = self.top / "docs/source.md"
        target.write_text(PLAN.replace("status: done", "status: not started"))
        self.save("open build step", agent=True)
        self.add()
        self.answer()
        with self.assertRaisesRegex(k.Stop, "open step"):
            s.fold(k, self.doc)
        target.write_text(PLAN)
        self.save("step done", agent=True)
        saved = ([(self.doc.relative_to(self.top).as_posix(), self.doc.read_text())], None, None)
        with patch.object(k, "saved_briefs", return_value=saved), contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
            self.save("folded", agent=True)
            target.write_text(PLAN.replace("status: done", "status: not started"))
            self.save("step reopened", agent=True)
            self.assertTrue(k.landing_open(self.top, "main"), "the retained intent still holds a reopened step")

    def test_missing_provenance_peer_keeps_the_question(self):
        self.add()
        self.answer()
        with patch.object(k._common(), "tool", return_value=None), self.assertRaisesRegex(s.Unready, "build-review is required"):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        # no provenance peer here is keel failing, never the owner's hold: the start waits and retries (review r2)
        with patch.object(k._common(), "tool", return_value=None), \
                self.assertRaisesRegex(k.Stop, "not judged now: build-review is required"):
            k.landing(self.top, "main", startup=True)

    # Issue [stop-doc-edges]: git failing to read is a wait, never the owner's hold (autofinish-run's DEAD_ROAD_RC).
    def startup_landing(self):
        rel = self.doc.relative_to(self.top).as_posix()
        return s.landing(k, self.top, [(rel, self.doc.read_text())], startup=True)

    def test_a_git_failure_in_the_fold_is_a_wait_not_the_owners_hold(self):
        self.add()
        self.answer(applied=False)
        self.assertEqual(self.startup_landing(), [], "the owner's answer starts finish")
        real = k.git
        for verb in ("status", "rev-parse", "symbolic-ref"):
            def failing(top, *args, check=True, verb=verb):
                if verb in args and "--show-toplevel" not in args:
                    r = subprocess.CompletedProcess(args, 128, "", "fatal: index file corrupt")
                    if check:
                        raise k.Stop("git %s: %s" % (" ".join(args), r.stderr))
                    return r
                return real(top, *args, check=check)
            with self.subTest(verb=verb), patch.object(k, "git", failing):
                with self.assertRaisesRegex(s.Unready, "git %s.*index file corrupt" % verb):
                    s.fold(k, str(self.doc), check_only=True, startup=True)
                with self.assertRaisesRegex(k.Stop, "not judged now: git %s" % verb):
                    self.startup_landing()

    def provenance(self, **walk):
        """build-review with its answer walk replaced (`answer_source`, `answer_writer`), handed to fold."""
        br = k._common().load_source("stop_unread_provenance", str(BR))
        br._KEEL[:] = [k]
        stack = contextlib.ExitStack()
        for name, value in walk.items():
            stack.enter_context(patch.object(br, name, value))
        stack.enter_context(patch.object(k._common(), "load_source", return_value=br))
        return stack

    def test_build_reviews_unread_history_is_a_wait_not_the_owners_hold(self):
        self.add()
        self.answer(applied=False)
        rel = self.doc.relative_to(self.top).as_posix()
        for why in ("git log could not read %s's history (fatal: bad object HEAD)" % rel,
                    "the version of %s at 0123abcde does not read (git cat-file failed (exit 128))" % rel,
                    "the version of %s on the merged side 0123abcde does not parse (git cat-file could not read %s's "
                    "versions: timed out): who wrote the answer cannot be told" % (rel, rel)):
            with self.subTest(why=why[:40]), self.provenance(answer_writer=lambda *a, why=why, **kw: (None, None, None, why, None)):
                with self.assertRaisesRegex(s.Unready, "provenance not read now"):
                    s.fold(k, str(self.doc), check_only=True, startup=True)
                with self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance not read now"):
                    self.startup_landing()
        # GitHub's record of a rewritten relay, unread, is a wait; one that no later read clears is the hold
        said = UNBOUND
        forced = "GitHub's force pushes of claude/test/2026-12-13-demo did not read (%s)"
        for why, wait in ((forced % "dial tcp: i/o timeout", True), (forced % "HTTP 502: Bad Gateway", True),
                          (forced % 'Post "https://api.github.com/graphql": EOF', True), (forced % "gh: HTTP 429", True),
                          (forced % "http2: server sent GOAWAY and closed the connection", True),
                          (forced % "Expecting value: line 1 column 1 (char 0)", True),
                          (forced % "unexpected end of JSON input", True),
                          (forced % "gh: Something went wrong while executing your query. Please include `X`", True),
                          (forced % "stream error: stream ID 1; INTERNAL_ERROR; received from peer", True),
                          (forced % "gh: Bad credentials (HTTP 401)", False), (forced % "gh: Not Found (HTTP 404)", False),
                          (forced % "To get started with GitHub CLI, please run:  gh auth login", False),
                          (forced % "GraphQL: Could not resolve to a Repository", False),
                          (forced % 'Post "https://api.github.com/graphql": dial tcp 192.0.2.1:443: connect: host is down', True),
                          ("its replaced tips did not read from origin (Connection to h closed by remote host.)", True),
                          (forced % "no output", True), (forced % "[Errno 12] Cannot allocate memory", True),
                          (forced % "[Errno 2] No such file or directory: 'gh'", False),
                          ("its replaced tips did not read from origin (ssh: connect to host h port 22: Connection refused)", True),
                          ("its replaced tips did not read from origin (Permission denied (publickey).)", False),
                          ("its replaced tips did not read from origin (transfer closed with 195 bytes remaining to read)", True),
                          ("its replaced tips did not read from origin (end of response with 195 bytes missing)", True),
                          ("origin is not on GitHub", False), ("2 of its replaced tips did not fetch from origin", False)):
            with self.subTest(why=why), self.provenance(answer_source=lambda *a, why=why, **kw: said % why):
                if wait:
                    with self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance not read now"):
                        self.startup_landing()
                else:
                    self.assertIn("no owner answer provenance", self.startup_landing()[0])
        # a version keel itself cannot parse stays the hold: who wrote the answer cannot be told (S7)
        why = "the version of %s at 0123abcde does not parse (D1 twice): who wrote the answer cannot be told" % rel
        with self.provenance(answer_writer=lambda *a, **kw: (None, None, None, why, None)):
            held = self.startup_landing()
        self.assertEqual(len(held), 1)
        self.assertIn("D1 has no owner answer provenance — the version of", held[0])

    def test_build_reviews_own_words_for_a_failed_read_are_the_waits(self):
        # the reasons as build-review writes them, not copies of them: a rewording there fails here
        self.add()
        self.answer(applied=False)
        real = subprocess.run
        def no_log(cmd, **kw):
            if "log" in cmd and "--first-parent" in cmd:
                return NS(returncode=128, stdout="", stderr="fatal: bad object HEAD")
            return real(cmd, **kw)
        with patch.object(subprocess, "run", no_log), self.assertRaisesRegex(k.Stop, "not judged now: D1's answer"):
            self.startup_landing()
        br = k._common().load_source("stop_unread_words", str(BR))
        pushes = {"data": {"repository": {"pullRequests": {"nodes": [{"timelineItems": {"nodes": [
            {"beforeCommit": {"oid": "a" * 40}}]}}]}}}}
        def gh_late(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 30)
        for gh, fetch, wait in ((gh_late, None, True),
                                (lambda cmd, **kw: NS(returncode=0, stdout=json.dumps(pushes), stderr=""),
                                 (1, "timed out after 30s"), True),
                                (lambda cmd, **kw: NS(returncode=0, stdout=json.dumps(pushes), stderr=""),
                                 (128, "fatal: remote error: upload-pack: not our ref"), False)):
            br.forced_tips.cache_clear()
            with patch.object(br, "origin_slug", return_value=("o", "n")), patch.object(br, "commits_here", return_value=[]), \
                    patch.object(br, "net", return_value=fetch), patch.object(br.subprocess, "run", gh):
                tips, why = br.forced_tips(self.top, "claude/x")
            self.assertEqual(tips, ())
            self.assertEqual(s.unread_now(UNBOUND % why), wait, why)

    def test_gits_own_words_for_a_failed_fetch_are_the_waits(self):
        # real git against loopback servers, through build-review's own net and forced_tips: this host's git and curl word it
        br = k._common().load_source("stop_unread_fetch", str(BR))
        class Answer(http.server.BaseHTTPRequestHandler):
            code = None
            def do_GET(self):
                if self.code:
                    self.send_response(self.code)
                    self.send_header("Content-Type", "application/x-git-upload-pack-advertisement")
                    # a 200 is cut short: the connection closes with most of the answer unsent
                    self.send_header("Content-Length", "200" if self.code == 200 else "0")
                    self.end_headers()
                    self.wfile.write(b"001e#" if self.code == 200 else b"")
            def log_message(self, *a):
                pass
        served = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        self.addCleanup(served.server_close)
        threading.Thread(target=served.serve_forever, daemon=True).start()
        self.addCleanup(served.shutdown)
        with socket.socket() as gone:
            gone.bind(("127.0.0.1", 0))
            shut = gone.getsockname()[1]
        pushes = {"data": {"repository": {"pullRequests": {"nodes": [{"timelineItems": {"nodes": [
            {"beforeCommit": {"oid": "a" * 40}}]}}]}}}}
        real, net = subprocess.run, br.net
        def gh(cmd, **kw):
            return NS(returncode=0, stdout=json.dumps(pushes), stderr="") if cmd[0] == "gh" else real(cmd, **kw)
        # a credential helper's warning, longer than the words forced_tips keeps, comes before git's cause
        noise = "WARNING: gh: this git version cannot mark the expiring token as non-cacheable; upgrade to git 2.46 " \
            "or newer, or avoid a credential caching helper, to prevent a stale token being reused\n"
        def noisy(*args):
            rc, err = net(*args)
            return rc, noise + err
        up, down = "http://127.0.0.1:%d/x.git" % served.server_port, "https://127.0.0.1:%d/x.git" % shut
        self.git("remote", "add", "origin", down)
        named = up.replace("/x.git", "/http-timeout.git")   # a repository's name is no failure's word
        for url, code, wait in ((down, None, True), (up, None, True), (up, 500, True), (up, 503, True), (up, 429, True),
                                (up, 200, True), (up, 401, False), (up, 403, False), (up, 404, False),
                                (named, 403, False), (named, 503, True)):
            Answer.code = code
            self.git("remote", "set-url", "origin", url)
            for road in (net, noisy):
                br.forced_tips.cache_clear()
                with self.subTest(url=url, code=code, noisy=road is noisy), patch.dict(os.environ, no_proxy="*"), \
                        patch.object(br, "origin_slug", return_value=("o", "n")), patch.object(br, "net", road), \
                        patch.object(br.subprocess, "run", gh):
                    tips, why = br.forced_tips(self.top, "claude/x")
                    self.assertEqual(tips, ())
                    self.assertIn("did not read from origin", why)
                    self.assertEqual(s.unread_now(UNBOUND % why), wait, why)

    def test_a_failed_read_of_a_rewritten_relay_is_a_wait(self):
        # the owner's relay commit, recommitted under an agent's trailer by a finish on another host: its replaced tip is
        # judged by build-review's own walk, one git read failing at a time
        self.add()
        branch, rel = "claude/test/2026-12-13-demo", self.doc.relative_to(self.top).as_posix()
        me = k._asklib().owner()
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:",
                                                                "➤ Answer: Relayed from %s (%s, chat, 2026-12-22): B" % (me, me)))
        self.save("ask apply\n\nAsk-Answered: %s#D1" % rel)
        raw = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "--detach", "main")
        self.git("checkout", raw, "--", "docs")
        self.save("curated", agent=True)
        self.git("branch", "-D", branch)
        self.git("checkout", "-q", "-b", branch)
        self.git("remote", "add", "origin", "https://github.com/acme/site.git")
        self.git("branch", "keep", raw)
        br = k._common().load_source("stop_unread_relay", str(BR))
        br._KEEL[:] = [k]
        real, load = subprocess.run, k._common().load_source
        gone = "b" * 40
        walks = []
        def judge(oids, fail=lambda c: False, late=False, refused="", **stands):
            edges = {"data": {"repository": {"pullRequests": {"nodes": [{"timelineItems": {"nodes": [
                {"beforeCommit": {"oid": o}} for o in oids]}}]}}}}
            def run(cmd, **kw):
                if cmd[0] == "gh":
                    return NS(returncode=1 if refused else 0, stdout=json.dumps(edges), stderr=refused)
                walks.extend(["rev-list"] if "rev-list" in cmd else [])
                if not fail(cmd):
                    return real(cmd, **kw)
                if late:
                    raise subprocess.TimeoutExpired(cmd, 30)
                return NS(returncode=128, stdout="", stderr="fatal: unable to map the pack")
            br.forced_tips.cache_clear()
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(k._common(), "load_source", side_effect=lambda n, *a, **kw:
                                                 br if n == "stop_answer_provenance" else load(n, *a, **kw)))
                stack.enter_context(patch.object(br.subprocess, "run", run))
                for name, value in stands.items():
                    stack.enter_context(patch.object(br, name, value))
                return self.startup_landing()
        self.assertEqual(judge([raw]), [], "the relay commit in the replaced history releases the stop")
        for said, fail, late in (("log", lambda c: "--first-parent" in c and raw in c, False),
                                 ("rev-list", lambda c: "rev-list" in c, False),
                                 ("cat-file", lambda c: any("--batch-check" in x for x in c), False),
                                 ("cat-file late", lambda c: any("--batch-check" in x for x in c), True)):
            with self.subTest(said=said), self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance"):
                judge([raw], fail, late, net=lambda *a: (0, ""))
        # a rev-list that stalls ends each road's walk at its first call, however many tips there are
        del walks[:]
        with self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance"):
            judge([raw, self.git("rev-parse", "main")], lambda c: "rev-list" in c, True, net=lambda *a: (0, ""))
        self.assertEqual(len(walks), 2, "one on this host's tips, one on origin's")
        # GitHub's lasting refusal names the repository, whose name is no failure's word
        self.git("remote", "set-url", "origin", "https://github.com/acme/http-timeout.git")
        said = "gh: Could not resolve to a Repository with the name 'acme/http-timeout'."
        self.assertIn("with the name 'origin'", judge([raw], refused=said)[0])
        # origin dropped one tip, so the joint fetch is refused, and the wire fails on the one it still serves
        def wire(wt, *args):
            return 128, "fatal: remote error: upload-pack: not our ref " + gone if args[-2:] == (gone, raw) or args[-2:] == (
                raw, gone) or args[-1] == gone else "fatal: unable to access 'https://x/': The requested URL returned error: 503"
        with self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance"):
            judge([gone, raw], net=wire, commits_here=lambda top, oids, unread=None: [])
        # a tip whose own fetch fails never ends the walk: the next one holds the relay. An unreached host does end it
        asked = []
        def one_by_one(words):
            def road(wt, *args):
                asked.append(args[-1])
                if args[-2:] in ((gone, raw), (raw, gone)):
                    return 128, "fatal: remote error: upload-pack: not our ref " + gone
                return (128, words) if args[-1] == gone else (0, "")
            return road
        def held(top, oids, unread=None):   # neither tip is here before the one-by-one fetch asks for it
            return [o for o in oids if o == raw and raw in asked[1:]]
        closed = "Connection to github.com closed by remote host.\nfatal: Could not read from remote repository."
        self.assertEqual(judge([raw, gone], net=one_by_one(closed), commits_here=held), [])
        self.assertEqual(asked[1:], [gone, raw], "both tips asked for, the newest first")
        asked.clear()
        with self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance"):
            judge([raw, gone], net=one_by_one("timed out after 30s"), commits_here=held)
        self.assertEqual(asked[1:], [gone], "no second wait on a host that does not answer")
        # two tips failing apart, one for good and one in passing: a wait whichever is asked first
        other = "c" * 40
        def apart(said):
            return lambda wt, *args: (128, "fatal: remote error: upload-pack: not our ref x" if args[-2] in said else
                                      "fatal: unable to access 'https://x/': The requested URL returned error: %d" % said[args[-1]])
        for first, second in ((403, 503), (503, 403)):
            with self.subTest(first=first), self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance"):
                judge([gone, other], net=apart({other: first, gone: second}), commits_here=lambda top, oids, unread=None: [])
        # GitHub's message for a 503 is longer than the reason's cut: its status is kept
        long = ("gh: No server is currently available to service your request. Sorry about that. Please try resubmitting "
                "your request and contact us if the problem persists. (HTTP %d)")
        with self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance"):
            judge([raw], refused=long % 503)
        self.assertIn("(HTTP 403)", judge([raw], refused=long % 403)[0])
        # a tip nobody holds any more is the owner's: no later read brings it back
        refused = lambda wt, *args: (128, "fatal: remote error: upload-pack: not our ref " + gone)
        self.assertIn("no owner answer provenance", judge([gone], net=refused)[0])

    def served_relay(self, files=0, login=False, over=False):
        """(raw, rel, origin, url, cut, judge): the owner's relay commit RAW, recommitted under an agent's trailer, both on
        ORIGIN (a bare clone, RAW on its branch `keep`), served over git's smart HTTP at URL (asking for a login with
        LOGIN); a truthy CUT ends each pack at 70000 bytes; judge() is the landing's with GitHub's record naming RAW
        (none with NAMED off; origin's address read from git's config with SLUG off). OVER: RAW is a builder's commit on
        the doc, over the relay's."""
        self.add()
        branch, rel = "claude/test/2026-12-13-demo", self.doc.relative_to(self.top).as_posix()
        me = k._asklib().owner()
        for i in range(files):
            (self.top / ("w%d.bin" % i)).write_bytes(random.Random(i).randbytes(20000))
        self.save("build", agent=True) if files else None
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:",
                                                                "➤ Answer: Relayed from %s (%s, chat, 2026-12-22): B" % (me, me)))
        self.save("ask apply\n\nAsk-Answered: %s#D1" % rel)
        if over:
            self.doc.write_text(self.doc.read_text() + "\n> **Note.** a builder's line\n")
            self.save("a builder's note", agent=True)
        raw = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "--detach", "main")
        self.git("checkout", raw, "--", "docs")
        self.save("curated", agent=True)
        self.git("branch", "-D", branch)
        self.git("checkout", "-q", "-b", branch)
        self.git("branch", "keep", raw)
        origin, cut = Path(self.scratch.name) / "origin.git", []
        self.git("clone", "-q", "--bare", str(self.top), str(origin))
        for allowed in ("allowAnySHA1InWant", "allowFilter"):
            self.git("--git-dir", str(origin), "config", "uploadpack." + allowed, "true")
        class Pack(http.server.BaseHTTPRequestHandler):   # git's smart HTTP, stateless, over upload-pack
            def answer(self, kind, head, *flags, sent=b"", most=None):
                if login and not self.headers.get("Authorization"):
                    self.send_response(401)
                    self.send_header("WWW-Authenticate", 'Basic realm="x"')
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                r = subprocess.run(["git", "upload-pack", "--stateless-rpc", *flags, str(origin)], input=sent, capture_output=True,
                                   env=dict(os.environ, GIT_PROTOCOL=self.headers.get("Git-Protocol", "")))
                self.send_response(200)
                self.send_header("Content-Type", "application/x-git-upload-pack-" + kind)
                self.end_headers()
                self.wfile.write((head + r.stdout)[:most])
            def do_GET(self):
                self.answer("advertisement", b"001e# service=git-upload-pack\n0000", "--advertise-refs")
            def do_POST(self):
                sent = self.rfile.read(int(self.headers["Content-Length"]))
                self.answer("result", b"", sent=gzip.decompress(sent) if self.headers.get("Content-Encoding") else sent,
                            most=70000 if cut else None)
            def log_message(self, *a):
                pass
        served = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pack)
        self.addCleanup(served.server_close)
        threading.Thread(target=served.serve_forever, daemon=True).start()
        self.addCleanup(served.shutdown)
        br = k._common().load_source("stop_served_relay", str(BR))
        br._KEEL[:] = [k]
        real, load = subprocess.run, k._common().load_source
        def judge(named=True, slug=True):
            edges = {"data": {"repository": {"pullRequests": {"nodes": [{"timelineItems": {"nodes": [
                {"beforeCommit": {"oid": raw}}] if named else []}}]}}}}
            def run(cmd, **kw):
                return NS(returncode=0, stdout=json.dumps(edges), stderr="") if cmd[0] == "gh" else real(cmd, **kw)
            br.forced_tips.cache_clear()
            with patch.object(k._common(), "load_source", side_effect=lambda n, *a, **kw:
                              br if n == "stop_answer_provenance" else load(n, *a, **kw)), patch.dict(os.environ, no_proxy="*"), \
                    patch.object(br, "origin_slug", lambda *a, real_slug=br.origin_slug: ("o", "n") if slug else real_slug(*a)), \
                    patch.object(br.subprocess, "run", run):
                return self.startup_landing()
        return raw, rel, origin, "http://127.0.0.1:%d/x.git" % served.server_port, cut, judge

    def drop(self, *where):
        """The branch `keep` and all only it holds, gone from the repository git's WHERE names."""
        self.git(*where, "branch", "-D", "keep")
        self.git(*where, "reflog", "expire", "--expire=now", "--all")
        self.git(*where, "gc", "-q", "--prune=now")

    def test_a_replaced_tips_fetch_cut_mid_pack_heals_on_the_next_pass(self):
        # real git: the relay's replaced tip only on origin, whose first answer is cut inside a pack git would unpack loose
        raw, _, _, url, cut, judge = self.served_relay(files=6)
        self.drop()
        self.assertNotEqual(subprocess.run(["git", "-C", str(self.top), "cat-file", "-e", raw], capture_output=True).returncode, 0)
        self.git("remote", "add", "origin", url)
        cut.append(True)
        with self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance not read now.*did not read from origin"):
            judge()
        cut.clear()
        self.assertEqual(judge(), [], "the wire whole again, the tip is fetched and its relay commit found")

    def test_a_partial_clones_version_origin_dropped_is_the_owners_hold(self):
        # real git: a blobless clone holds the replaced tip, whose version of the doc origin has pruned. No later read brings
        # it back, also where the credential helper warns before git's cause (gh's does where git predates 2.46). A clone
        # without trees meets the same in `git log`
        _, rel, origin, url, _, judge = self.served_relay(login=True)
        helper, here = Path(self.scratch.name) / "helper", Path(self.scratch.name) / "here"
        helper.write_text("#!/bin/sh\n[ \"$1\" = get ] || exit 0\n[ ! -e '%s.noisy' ] || echo 'WARNING: gh: this git version "
                          "cannot mark the expiring token as non-cacheable' >&2\ncat > /dev/null\necho username=x\n"
                          "echo password=y\n" % helper)
        helper.chmod(0o755)
        clones = {kind: Path("%s-%s" % (here, kind[:4])) for kind in ("blob:none", "tree:0")}
        with patch.dict(os.environ, no_proxy="*"):
            for kind, at in clones.items():
                self.git("-c", "credential.helper=%s" % helper, "clone", "-q", "--filter=" + kind, "--branch",
                         "claude/test/2026-12-13-demo", url, str(at))
        self.drop("--git-dir", str(origin))
        for noisy, kind in ((False, "blob:none"), (False, "tree:0"), (True, "blob:none"), (True, "tree:0")):
            self.top, self.doc = clones[kind], clones[kind] / rel
            self.git("config", "credential.helper", str(helper))
            if noisy:
                Path("%s.noisy" % helper).touch()
            with self.subTest(noisy=noisy, kind=kind):
                held = judge()
                self.assertIn("no owner answer provenance", held[0])
                self.assertIn("a replaced tip's version is one origin no longer serves", held[0])

    def test_a_replaced_tip_here_without_its_trees_is_fetched_again(self):
        # what a fetch cut mid-pack left before forced_tips installed packs whole: the tip's commit and none of its objects
        raw, _, origin, url, _, judge = self.served_relay()
        self.drop()
        said = subprocess.run(["git", "--git-dir", str(origin), "cat-file", "commit", raw], capture_output=True, check=True).stdout
        wrote = subprocess.run(["git", "-C", str(self.top), "hash-object", "-t", "commit", "-w", "--stdin"], input=said,
                               capture_output=True, check=True).stdout
        self.assertEqual(wrote.decode().strip(), raw)
        self.git("remote", "add", "origin", url)
        self.assertEqual(judge(), [], "the tip is fetched whole and its relay commit found")

    def loose_relay(self, **kw):
        """served_relay's, the replaced tip here by its id alone, as a fetch by id leaves it."""
        served = self.served_relay(**kw)
        self.git("branch", "-D", "keep")
        self.git("reflog", "expire", "--expire=now", "--all")
        self.git("remote", "add", "origin", served[3])
        return served

    def test_a_failed_read_of_a_replaced_tips_objects_is_a_wait(self):
        # git killed (memory) in that one read, the tip here whole: no word that it lacks an object
        judge = self.loose_relay()[-1]
        self.assertEqual(judge(), [])
        with self.struck("--missing=allow-promisor"), \
                self.assertRaisesRegex(k.Stop, r"not judged now.*did not read here \(git rev-list failed \(exit -9\)\)"):
            judge()

    def struck(self, words, act="kill -9 $$"):
        """git with ACT run first in each call whose arguments hold WORDS, for the `with` it opens."""
        d = Path(tempfile.mkdtemp(dir=self.scratch.name))
        (d / "git").write_text("#!/bin/sh\ncase \"$*\" in *'%s'*) %s;; esac\nexec '%s' \"$@\"\n" % (words, act, shutil.which("git")))
        (d / "git").chmod(0o755)
        return patch.dict(os.environ, PATH="%s:%s" % (d, os.environ["PATH"]))

    def test_a_failed_read_of_where_the_replaced_tips_are_is_a_wait(self):
        # the tip only on the finish's backup, only in the branch's reflog, only in GitHub's record: git killed as it is asked
        branch, unread = "claude/test/2026-12-13-demo", r"not judged now.*did not read here \(git %s failed \(exit -9\)\)"
        raw, _, _, _, _, judge = self.served_relay()
        self.git("branch", "-m", "keep", branch + "-raw")
        self.assertEqual(judge(named=False), [])
        with self.struck(branch + "-raw^{commit}"), self.assertRaisesRegex(k.Stop, unread % "rev-parse"):
            judge(named=False)
        self.git("branch", "-D", branch + "-raw")
        self.assertIn("no owner answer provenance", judge(named=False)[0], "no record names the tip")
        now = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/heads/" + branch, raw)
        self.git("update-ref", "refs/heads/" + branch, now)
        self.assertEqual(judge(named=False), [])
        with self.struck("reflog show"), self.assertRaisesRegex(k.Stop, unread % "reflog"):
            judge(named=False)
        self.git("reflog", "expire", "--expire=now", "--all")
        self.git("remote", "add", "origin", "https://github.com/o/n.git")
        self.assertEqual(judge(slug=False), [])
        with self.struck("remote.origin.url"), self.assertRaisesRegex(k.Stop, unread % "config"):
            judge(slug=False)

    def test_a_local_tip_without_its_history_never_hides_the_others(self):
        # a damaged clone: the branch's reflog names a tip whose parent is gone, which no later read brings back
        branch = "claude/test/2026-12-13-demo"
        raw, _, _, _, _, judge = self.served_relay()
        now, tree = self.git("rev-parse", "HEAD"), self.git("rev-parse", "HEAD^{tree}")
        lost = self.git("commit-tree", tree, "-p", now, "-m", "lost")
        self.git("update-ref", "refs/heads/" + branch, self.git("commit-tree", tree, "-p", lost, "-m", "a tip"))
        self.git("update-ref", "refs/heads/" + branch, now)
        (self.top / ".git/objects" / lost[:2] / lost[2:]).unlink()
        self.assertIn("no owner answer provenance", judge(named=False)[0], "the owner is asked, never an endless wait")
        self.git("branch", "-m", "keep", branch + "-raw")
        self.assertEqual(judge(named=False), [], "the relay on the backup is read past the damaged tip")

    def test_a_tip_lacking_the_docs_version_waits_while_origin_is_down(self):
        # the commits and trees are here and the relay's version of the doc is not, which reads as an absent doc
        raw, rel, _, url, _, judge = self.loose_relay(over=True)
        lost = self.git("rev-parse", "%s~1:%s" % (raw, rel))
        (self.top / ".git/objects" / lost[:2] / lost[2:]).unlink()
        with socket.socket() as gone:
            gone.bind(("127.0.0.1", 0))
            self.git("remote", "set-url", "origin", "http://127.0.0.1:%d/x.git" % gone.getsockname()[1])
        with self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance not read now.*did not read from origin"):
            judge()
        self.git("remote", "set-url", "origin", url)
        self.assertEqual(judge(), [], "origin back, the version is fetched and the relay commit found")

    def test_a_pack_this_host_cannot_write_is_a_wait(self):
        # real git under a file-size limit, as on a full disk: its own words for a pack index-pack could not keep
        raw, _, _, url, _, judge = self.served_relay(files=6)
        self.drop()
        self.git("remote", "add", "origin", url)
        with self.struck("fetch.unpackLimit", "ulimit -f 8"), \
                self.assertRaisesRegex(k.Stop, "not judged now: D1's answer provenance not read now.*did not read from origin"):
            judge()
        self.assertEqual(judge(), [], "room again, the tip is fetched")

    def test_a_replaced_tip_lacking_another_files_version_is_still_judged(self):
        # origin no longer serves the tip, and the doc's own history is here: the relay commit is found
        raw, _, origin, _, _, judge = self.loose_relay(files=2)
        lost = self.git("rev-parse", raw + ":w0.bin")
        (self.top / ".git/objects" / lost[:2] / lost[2:]).unlink()
        self.drop("--git-dir", str(origin))
        self.assertEqual(judge(), [])

    def test_a_dropped_version_in_heads_own_history_is_the_owners_hold(self):
        # a blobless clone left on the replaced tip, whose earlier version of the doc origin has pruned
        _, rel, origin, url, _, judge = self.served_relay()
        here = Path(self.scratch.name) / "here"
        with patch.dict(os.environ, no_proxy="*"):
            self.git("clone", "-q", "--filter=blob:none", "--branch", "keep", url, str(here))
        self.drop("--git-dir", str(origin))
        self.top, self.doc = here, here / rel
        self.git("checkout", "-q", "-B", "claude/test/2026-12-13-demo")
        held = judge()
        self.assertIn("no owner answer provenance", held[0])
        self.assertIn("not our ref", held[0])

    def test_a_builders_subject_never_reads_as_a_failed_read(self):
        self.add()
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:", "➤ Answer: B"))
        self.save("a doc that does not read (git gone) is said", agent=True)
        self.assertIn("D1 has no owner answer provenance", self.startup_landing()[0])
        # nor a subject and a trailer that spell a relay's failed read between them
        self.doc.write_text(self.doc.read_text().replace("➤ Answer: B", "➤ Answer: A"))
        self.save("; its owner's relay line is unbound: x\n\nAsk-Answered: (a replaced tip did not read here (")
        self.assertIn("D1 has no owner answer provenance", self.startup_landing()[0])
        # nor a trailer alone that spells it whole
        self.doc.write_text(self.doc.read_text().replace("➤ Answer: A", "➤ Answer: B"))
        self.save("an answer\n\nAsk-Answered: %s#D1" % (UNBOUND % "a replaced tip did not read here (")[UNBOUND.index("; its"):-1])
        self.assertIn("D1 has no owner answer provenance", self.startup_landing()[0])

    def test_a_failed_read_of_a_docs_move_is_a_wait(self):
        # the owner's answer, then a builder's commit moves the doc: the move unread names the mover as the writer
        self.add()
        self.answer(applied=False)
        moved = self.doc.with_name(self.doc.name.replace("demo", "moved"))
        self.git("mv", str(self.doc), str(moved))
        self.doc = moved
        self.save("move the doc", agent=True)
        self.assertEqual(self.startup_landing(), [])
        with self.struck("--diff-filter=R"), self.assertRaisesRegex(k.Stop, "not judged now: D1's answer.*'s move at .*git diff failed"):
            self.startup_landing()

    def test_what_no_later_read_mends_is_the_owners_hold(self):
        # git's words for a damaged object and for a pack that can never resolve, from its source (2.43): said by a stand-in
        br = k._common().load_source("stop_damaged", str(BR))
        head, corrupt = self.git("rev-parse", "HEAD"), "fatal: loose object %s (stored in x) is corrupt" % ("a" * 40)
        for said, waits in ((corrupt, []), ("fatal: unable to map the pack", ["git rev-list failed (exit 128)"])):
            real, unread = subprocess.run, []
            with self.subTest(said=said), patch.object(br.subprocess, "run", lambda cmd, **kw: NS(
                    returncode=128, stdout="", stderr=said) if "rev-list" in cmd else real(cmd, **kw)):
                self.assertEqual(br.left_tips(self.top, "HEAD", [head], unread), [])
            self.assertEqual(unread, waits)
        with patch.object(br.subprocess, "run", return_value=NS(returncode=128, stdout="", stderr=corrupt)):
            unread = []
            self.assertEqual(br.read_or_none(self.top, unread, "reflog", "show"), "")
            self.assertEqual(unread, [])
        self.assertFalse(s.unread_now("the version of x at 0123abcde does not read (git cat-file failed (exit 128: %s))" % corrupt))
        for cause, wait in (("fatal: pack has 3 unresolved deltas", False), ("fatal: early EOF", True), ("", True)):
            words = br.origin_words(cause + "\nfatal: fetch-pack: invalid index-pack output", ("o", "n"))
            self.assertEqual(s.unread_now(UNBOUND % ("its replaced tips did not read from origin (%s)" % words)), wait, words)

    def test_an_unread_answer_never_hides_the_owners_open_question(self):
        self.add()
        self.answer(applied=False)
        self.add(source="TODO.md")
        why = "git log could not read the doc's history (x)"
        with self.provenance(answer_source=lambda *a, **kw: why):
            held = self.startup_landing()
            self.assertEqual(len(held), 1)
            self.assertIn("D2 needs the owner's listed pick", held[0])
        # and across docs: the first unread, the second open
        rel = self.doc.relative_to(self.top).as_posix()
        def fold(k_, doc, **kw):
            raise s.Unready("git gone") if doc.endswith("one-ask.md") else k.Stop("stop doc: D1 needs the owner's listed pick")
        briefs = [(rel.replace("demo", "one"), self.doc.read_text()), (rel, self.doc.read_text())]
        with patch.object(s, "fold", fold):
            self.assertEqual(len(s.landing(k, self.top, briefs, startup=True)), 1)
            with self.assertRaisesRegex(k.Stop, "not judged now: git gone"):
                s.landing(k, self.top, briefs[:1], startup=True)

    def test_an_unread_answer_version_is_a_wait(self):
        # the walk proved the writer, then git failed to read that version: keel's _blobs_at Stop, worded `git …`
        self.add()
        self.answer(applied=False)
        rel = self.doc.relative_to(self.top).as_posix()
        def unread(*args, **kwargs):
            raise k.Stop("git cat-file failed (exit 128)")
        with self.provenance(answer_source=lambda *a, **kw: None,
                             answer_writer=lambda *a, **kw: ("0" * 40, [], "", "D1", rel)), \
                patch.object(k, "_blobs_at", unread):
            with self.assertRaisesRegex(s.Unready, "git cat-file failed"):
                s.fold(k, str(self.doc), check_only=True, startup=True)
            with self.assertRaisesRegex(k.Stop, "not judged now"):
                self.startup_landing()

    def test_new_owner_feedback_during_fold_is_not_deleted(self):
        self.add()
        self.answer()
        br = k._common().load_source("changing_stop_owner", str(BR))
        br._KEEL[:] = [k]
        answer = br.answer_source
        def changed(*args, **kwargs):
            why = answer(*args, **kwargs)
            self.doc.write_text(self.doc.read_text() + "\n> Owner update: retain another copy too.\n")
            self.save("owner update")
            return why
        with patch.object(br, "answer_source", changed), patch.object(k._common(), "load_source", return_value=br), \
                patch.object(k, "saved_briefs", return_value=([], None, None)), self.assertRaisesRegex(s.Unready, "changed while folding"):
            s.fold(k, self.doc)
        self.assertIn("Owner update", self.doc.read_text())
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)

    def test_missing_course_is_named_even_when_line_returns_zero(self):
        with patch.object(k, "line", side_effect=lambda _: print("[github](https://example.invalid/doc)")):
            rc, line, _ = s.handover(k, self.doc)
        self.assertEqual(rc, 1)
        self.assertIn("stop doc: no course", line)

    def test_private_diagnostic_is_not_repeated_in_the_shared_handover(self):
        def refused(_):
            print("keel line: no course — synthetic-private-scope is private", file=sys.stderr)
            return 1
        with patch.object(k, "line", side_effect=refused):
            rc, line, why = s.handover(k, self.doc)
        self.assertEqual(rc, 1)
        self.assertIn("stop doc: no course", line)
        self.assertNotIn("synthetic-private-scope", line)
        self.assertIn("synthetic-private-scope", why)

    def test_agent_answer_cannot_release_its_own_stop(self):
        self.add()
        self.answer(agent=True)
        with self.assertRaisesRegex(k.Stop, "no owner answer provenance"):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 1)

    def test_owner_answered_stop_can_start_finish_but_cannot_land(self):
        self.add()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 1, "an unanswered stop holds the start")
        # The Applied record is the started finish's own work (curate.md): an owner answer alone starts it.
        self.answer(applied=False)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 0)
            self.assertEqual(k.landing(self.top, "main"), 1)
        with self.assertRaisesRegex(k.Stop, "Applied"):
            s.fold(k, self.doc)
        self.doc.write_text(self.doc.read_text() + "\n> **Applied.** Built on B.\n")
        self.save("apply owner answer", agent=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 0)
            self.assertEqual(k.landing(self.top, "main"), 1)
        sweep = k._common().load_source("stop_docs_sweep", str(BR.with_name("autofinish")))
        with patch.object(sweep, "MEMO", str(KEEL)), patch.object(af, "base_of", return_value="main"):
            self.assertIsNone(sweep.open_steps(self.top, "main"))
            for mark in (False, True):
                self.assertEqual(af.open_steps(NS(MEMO=str(KEEL)), NS(path=self.top), mark=mark), ([], None))
        self.assertTrue(self.doc.exists(), "startup must leave curation to finish")
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_saved_intent_cannot_hide_a_removed_unfolded_stop(self):
        self.add()
        self.answer()
        rel, text = self.doc.relative_to(self.top).as_posix(), self.doc.read_text()
        self.doc.unlink()
        self.save("preparation removed brief", agent=True)
        with patch.object(k, "saved_briefs", return_value=([(rel, text)], None, None)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main"), 1)
            self.assertEqual(k.landing(self.top, "main", startup=True), 1)

    def test_fold_uses_real_step_ranges_and_reparses_after_each_insertion(self):
        example = ("```markdown\n## Action plan\n- **S1 — Example** · status: done\n"
                   "> **Applied.** Built on A.\n```\n\n")
        inner = ("  ```markdown\n  # Example heading\n  - **S2 — Example** · status: done\n"
                 "  > **Applied.** Built on A.\n  ```\n")
        original = "# Source\n\n" + example + ("## Action plan\n\n"
            "- **S1 — Real first step** · status: done\n" + inner + "\n"
            "- **S2 — Real second step** · status: done\n\n## Notes\n\nKeep this.\n")
        target = self.top / "docs/source.md"
        target.write_text(original)
        self.save("source with step examples", agent=True)
        self.add()
        self.answer()
        self.add(source="docs/source.md#S2")
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:\n", "➤ Answer: B\n")
                            + "\n> **Applied.** Built on B.\n")
        self.save("owner second answer")
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        result = target.read_text()
        self.assertIn(example, result)
        self.assertIn(inner, result)
        lines = result.splitlines()
        notes = [i for i, line in enumerate(lines) if "**Stop answer" in line]
        steps = {x["id"]: x["line"] for x in k.keel_parse(lines)["steps"]}
        self.assertEqual(len(notes), 2)
        self.assertTrue(all(not k.fenced(lines)[i] for i in notes))
        self.assertLess(steps["S1"], notes[0])
        self.assertLess(notes[0], steps["S2"])
        self.assertLess(steps["S2"], notes[1])
        self.assertLess(result.index("Stop answer", result.index("Real second step")), result.index("## Notes"))
        self.assertFalse(self.doc.exists())

    def test_fold_uses_real_decision_and_ignores_fenced_records_and_boundaries(self):
        decision = ("- **D1 — Which records stay?**\n  - A — keep them\n  - B — remove them\n\n"
                    "  Reversible: no\n\n  ➤ Recommended: A\n\n  ➤ Answer: A\n\n")
        example = "```markdown\n" + decision + "> **Applied.** Built on A.\n```\n\n"
        inner = "```markdown\n# Example heading\n" + decision + "> **Applied.** Built on A.\n```\n\n"
        record = "> **Applied.** Stood 2026-12-01: no objection by Sam — A\n"
        original = "# Source\n\n" + example + decision + inner + record + "\n## Notes\n\nKeep this.\n"
        target = self.top / "docs/source.md"
        target.write_text(original)
        self.save("source with decision examples", agent=True)
        self.add(source="docs/source.md#D1")
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        result = target.read_text()
        self.assertIn(example, result)
        self.assertIn(inner, result)
        lines, items, _ = k.parse(result)
        note = next(i for i, line in enumerate(lines) if "**Stop answer" in line)
        self.assertFalse(k.fenced(lines)[note])
        self.assertGreater(note, items[0]["end"])
        self.assertLess(note, lines.index(record.strip()))
        self.assertFalse(self.doc.exists())

    def test_same_title_cannot_borrow_another_items_owner_answer(self):
        self.add()
        self.answer()
        self.add()
        text = self.doc.read_text().replace("➤ Answer:\n", "➤ Answer: B\n")
        self.doc.write_text(text + "\n> **Applied.** Built on B.\n")
        self.save("builder answers D2", agent=True)
        with self.assertRaisesRegex(k.Stop, "no owner answer provenance"), contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        self.assertEqual((self.top / "docs/source.md").read_text(), PLAN)

    def test_builder_cannot_swap_the_options_after_the_owner_picks(self):
        self.add()
        self.answer()
        self.doc.write_text(self.doc.read_text().replace("A — keep the old data", "A — remove the old data")
                            .replace("B — remove the old data", "B — keep the old data"))
        self.save("builder swaps choices", agent=True)
        with self.assertRaisesRegex(k.Stop, "changed since the owner answered"), contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)

    def test_fold_preserves_the_sources_final_stand_record(self):
        original = ("# Source\n\n- **D1 — Which records stay?**\n  - A — keep them\n  - B — remove them\n\n"
                    "  Reversible: no\n\n  ➤ Recommended: A\n\n  ➤ Answer: A\n\n"
                    "> **Applied.** Stood 2026-12-01: no objection by Sam — A\n")
        target = self.top / "docs/source.md"
        target.write_text(original)
        self.save("source stood", agent=True)
        self.add(source="docs/source.md#D1")
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        lines, items, _ = k.parse(target.read_text())
        self.assertEqual(k.stood_answer(items[0], lines)[0], "stood")
        self.assertIn("Stop answer", target.read_text())
        self.assertEqual(items[0]["answer"], "A")

    def test_no_design_can_fold_to_a_new_todo_record(self):
        (self.top / "TODO.md").unlink()
        self.save("no TODO file")
        self.add(source="TODO.md")
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        self.assertIn("remove the old data", (self.top / "TODO.md").read_text())

    def test_handover_failure_is_named_without_losing_the_stop(self):
        with patch.object(k, "line", side_effect=ValueError("bad page state")):
            rc, line, _ = s.handover(k, self.doc)
        self.assertEqual(rc, 1)
        self.assertIn("stop doc: no course", line)
        def broken(_):
            raise k.Stop("bad branch state")
        with patch.object(af, "last_reply", return_value="answer D1"), \
                patch.object(af.common, "ending", return_value=("waiting", "answer D1", None)), \
                patch.object(af.common, "tool", return_value="keel"), patch.object(af.common, "load_source", return_value=NS(landing_briefs=broken)):
            self.assertIn("stop doc: no course", af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"))

    def test_unapplied_answer_stays_and_answered_doc_holds_landing(self):
        self.add()
        self.answer(applied=False)
        with self.assertRaisesRegex(k.Stop, "Applied"):
            s.fold(k, self.doc)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main"), 1)

    def test_curation_folds_answer_into_source_and_removes_ask(self):
        self.add()
        self.answer()
        self.doc.write_text(self.doc.read_text().replace("Which data loss is acceptable?", "Which data loss is acceptable? (clarified)"))
        self.save("display title clarified", agent=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(s.fold(k, self.doc), 0)
        self.assertFalse(self.doc.exists())
        source = (self.top / "docs/source.md").read_text()
        self.assertIn("remove the old data", source)
        self.assertIn("Keep this.", source)
        self.assertLess(source.index("Stop answer"), source.index("## Notes"))
        self.save("fold", agent=True)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main"), 0)

    @contextlib.contextmanager
    def second_host_deploy(self, reply, refusal=None, live_name=None, pin=None):
        calls, pins = [], {}
        live = "1a2b3c4d5e6f"
        self.listed = []
        # Spacesheep 1.44.0 liveElsewhere(), with synthetic space, session, host and folder.
        refusal = refusal or ("✗ The live version (%s) was published by another claude-code session on buildbox, "
                              "and this folder has no version of page to build on, so nothing was uploaded or deployed. "
                              "Pull it first with `spacesheep read page -o <dir>` and merge your changes into that folder, "
                              "then deploy from it; or re-run with --base <sha> (the version your files came from) to "
                              "merge onto it; or with --replace (the same as --base latest) to replace it, erasing what "
                              "was published there: spacesheep deploy fixture --space page --replace" % live)
        def run(cmd, **kwargs):
            if cmd[0] != "fake-space":
                return real_run(cmd, **kwargs)
            if cmd[1:3] == ["call", "list_versions"]:
                # The live version's name, `<branch>@<sha7>` as keel writes it; by default this host's own commit.
                self.listed.append(json.loads(kwargs["input"]))
                name = live_name if live_name is not None else "claude/test/2026-12-13-demo@" + self.git("rev-parse", "--short=7", "HEAD")
                rows = {"versions": [{"sha": live + "0" * 28, "version_name": name}]}
                return NS(returncode=0, stdout=json.dumps({"content": [{"type": "text", "text": json.dumps(rows)}]}), stderr="")
            calls.append((cmd, kwargs))
            if cmd[1] == "deploy":
                return NS(returncode=1, stdout="{}", stderr=refusal)
            if cmd[1:3] != ["call", "create_version"]:
                # the hidden MCP `deploy` (or any tool the key does not list) is no road: refused as the CLI does
                return NS(returncode=1, stdout="{}", stderr="✗ unknown tool %s" % cmd[2])
            args = json.loads(kwargs["input"])
            extra = sorted(set(args) - CREATE_VERSION_FIELDS) + sorted(
                k for f in args.get("files") or [] for k in f if k not in ("path", "content"))
            if extra or not (args.get("space_id") and args.get("label") and (args.get("files") or args.get("replacements"))):
                return NS(returncode=0, stdout=json.dumps({"content": [{"type": "text", "text": "invalid arguments: %s" % (
                    ", ".join(extra) or "space_id, label and files are required")}], "isError": True}), stderr="")
            return NS(returncode=0, stdout=json.dumps(reply), stderr="")
        def update(key, fn):
            pins[key] = roomless(fn(pins.get(key, {})))
            return pins[key]
        self.add()
        key = "repo@claude/test/2026-12-13-demo:docs/handoff/2026-12-13-demo-ask.md"
        pins[key] = dict(pin or {"space": "page"})
        real_run = subprocess.run
        class EmptyRoom:
            def __init__(self, *a, **kw):
                pass

            def call(self, name, args):
                return {"events": [], "next_after": 0} if name == "live_events" else {"ok": True}
        with contextlib.ExitStack() as stack:
            for name, value in {"pins": lambda: pins, "pins_strict": lambda: pins, "pins_or_hold": lambda: pins, "update_pin": update, "sheep_bin": lambda: "fake-space",
                                "never_mirrored": lambda *a: None, "adopt_page": lambda *a, **kw: None,
                                "sheep_page": lambda *a, **kw: ("<html>new page</html>", {"ss": {}}),
                                "sheep_book": lambda *a, **kw: None, "page_current": lambda *a: False,
                                "page_dir": lambda *a: self.top / "page-cache", "sheep_key": lambda: "key",
                                "Mcp": EmptyRoom, "carry_anchors": lambda *a, **kw: ({}, [], None)}.items():
                stack.enter_context(patch.object(k, name, value))
            stack.enter_context(patch.object(subprocess, "run", run))
            yield calls, pins, key

    def test_second_host_builds_on_live_parent_once(self):
        # `spacesheep call create_version --json` prints tools.render().json, retaining the MCP content array; the tool
        # names the version, not the page: the space and address stay the pin's (issue [keel-second-host-parent])
        reply = {"content": [{"type": "text", "text": json.dumps({"outcome": "saved", "version": {"id": "v2"}})}],
                 "isError": False}
        pin = {"space": "page", "url": "https://example.invalid/page"}
        with self.second_host_deploy(reply, pin=pin) as (calls, pins, key):
            url, sha, deployed = k.sheep(self.doc)
        self.assertTrue(deployed)
        self.assertEqual(url, "https://example.invalid/page")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][0][1:4], ["call", "create_version", "-"])
        payload = json.loads(calls[1][1]["input"])
        self.assertEqual(sorted(payload), ["files", "label", "parent", "space_id"])
        self.assertEqual(payload["parent"], "1a2b3c4d5e6f")
        self.assertEqual(payload["space_id"], "page")
        self.assertEqual(payload["label"], "claude/test/2026-12-13-demo@" + sha[:7])
        self.assertEqual(payload["files"], [{"path": "index.html", "content": "<html>new page</html>"}])
        self.assertEqual(pins[key]["space"], "page")
        self.assertEqual(pins[key]["url"], url)
        self.assertEqual(pins[key]["sha"], sha)
        self.assertEqual(pins[key]["version"], {"space": "page", "id": "v2"}, "the next whole deploy's --base")

    def test_second_host_retry_takes_the_address_the_answer_names_under_its_space(self):
        # a pin a `Routed:` line made holds a space and no address: a saved version is never a failed deploy
        body = {"outcome": "saved", "version": {"id": "v2"}, "space": {"id": "page", "url": "https://example.invalid/page"},
                "url": "https://example.invalid/page/v2"}
        with self.second_host_deploy({"content": [{"type": "text", "text": json.dumps(body)}]}) as (calls, pins, key):
            url, sha, deployed = k.sheep(self.doc)
        self.assertTrue(deployed)
        self.assertEqual(url, "https://example.invalid/page")
        self.assertEqual((pins[key]["url"], pins[key]["sha"], pins[key]["version"]["id"]), (url, sha, "v2"))

    def test_second_host_retry_on_a_team_page_needs_the_answers_team(self):
        # create_version takes no `team`, so its answer never says `team_unchanged`: one naming no Team proves nothing, and
        # the pin stays unbound until a whole deploy, sent with --team, is judged
        at = {"id": "page", "url": "https://example.invalid/page"}
        for team, bound in (({"id": "t-crew", "name": "crew", "slug": "crew"}, True), (None, False)):
            body = {"outcome": "saved", "version": {"id": "v2"}, "space": dict(at, **({"team": team} if team else {}))}
            pin = {"space": "page", "url": at["url"], "team": "crew", "team_id": "t-crew", "team_space": "page",
                   "checkout": k.team_checkout(self.top)}
            booked = []
            with self.subTest(team=team), self.second_host_deploy(
                    {"content": [{"type": "text", "text": json.dumps(body)}]}, pin=pin) as (calls, pins, key), \
                    contextlib.ExitStack() as stack:
                for name, value in {"mirror_target": lambda *a, **kw: ({"team": "crew", "publish": "pages"}, None),
                                    "team_cli_check": lambda *a, **kw: None, "team_strays_left": lambda *a, **kw: [],
                                    "team_hold": lambda *a: None, "team_miss_settle": lambda *a: None,
                                    "sheep_book": lambda *a, **kw: booked.append(a[1]) or "near the cap"}.items():
                    stack.enter_context(patch.object(k, name, value))
                if bound:
                    self.assertTrue(k.sheep(self.doc)[2])
                    self.assertEqual((pins[key]["team_space"], pins[key]["version"]["id"]), ("page", "v2"))
                else:
                    err = stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                    with self.assertRaisesRegex(k.Stop, "named no team"):
                        k.sheep(self.doc)
                    self.assertIn("near the cap", err.getvalue(), "the budget's one warning is said before the stop")
                    self.assertEqual(pins[key], pin)
                self.assertEqual(len(calls), 2)
                self.assertEqual(len(booked), 1, "the version went up either way")

    def test_second_host_retry_refused_for_the_publish_cap_is_booked(self):
        body = {"ok": False, "error": "publish limit reached: 400 publishes in 24 hours"}
        for tool_error in (False, True):   # in the answer's body, or as an MCP tool error, the shape on record
            booked, reply = [], {"content": [{"type": "text", "text": json.dumps(body)}], "isError": tool_error}
            with self.subTest(tool_error=tool_error), self.second_host_deploy(reply) as (calls, pins, key), \
                    patch.object(k, "sheep_cap_words", side_effect=lambda cli, err, **kw: booked.append(err) or "capped"):
                with self.assertRaisesRegex(k.Stop, "deploy capped: .*publish limit reached"):
                    k.sheep(self.doc)
                self.assertEqual(len(booked), 1)
                self.assertIn(body["error"], booked[0])
                self.assertEqual(pins[key], {"space": "page"})

    def test_second_host_retry_laid_on_a_newer_save_is_published_with_no_record(self):
        # `rebased` went up, on another writer's save: the pin names this commit, and no version (keel-two-roads)
        pin = {"space": "page", "url": "https://example.invalid/page", "version": {"space": "other", "id": "v0"}}
        for body in ({"ok": True, "outcome": "rebased", "version": {"id": "v3"}},
                     {"ok": True, "outcome": "saved", "merged": {"files": 1}, "version": {"id": "v3"}}):
            reply = {"content": [{"type": "text", "text": json.dumps(body)}]}
            with self.subTest(body=body), self.second_host_deploy(reply, pin=pin) as (calls, pins, key):
                _, sha, deployed = k.sheep(self.doc)
                self.assertTrue(deployed)
                self.assertEqual(len(calls), 2)
                self.assertEqual(pins[key]["sha"], sha)
                self.assertNotIn("version", pins[key])

    def test_second_host_retry_refused_or_unsaved_leaves_the_pin(self):
        pin = {"space": "page", "url": "https://example.invalid/page"}
        for reply, said in (({"content": [{"type": "text", "text": json.dumps({"outcome": "conflict"})}]},
                             "deploy failed: outcome conflict"),
                            ({"content": [{"type": "text", "text": json.dumps({"ok": False, "error": "stale"})}]},
                             "deploy failed: stale"),
                            ({"content": [{"type": "text", "text": "not JSON"}]}, "deploy failed")):
            with self.subTest(reply=reply), self.second_host_deploy(reply, pin=pin) as (calls, pins, key):
                with self.assertRaisesRegex(k.Stop, said):
                    k.sheep(self.doc)
                self.assertEqual(len(calls), 2)
                self.assertEqual(pins[key], pin)

    def test_second_host_retry_waits_for_its_deadline(self):
        # `keel stop line --deadline` hands sheep the caller's bound: the retry (list_versions, then create_version)
        # goes only with two deploy timeouts left, so a kill never lands between a saved version and its pin
        reply = {"content": [{"type": "text", "text": json.dumps({"outcome": "saved"})}]}
        pin = {"space": "page", "url": "https://example.invalid/page"}
        with self.second_host_deploy(reply, pin=pin) as (calls, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc, deadline=time.time() + 2 * k.DEPLOY_TIMEOUT - 5)
            self.assertEqual(len(calls), 1, "no retry the deadline cannot hold")
            self.assertEqual(self.listed, [{"uuid": "page"}], "the read before the deploy, never the retry's own")
            self.assertEqual(pins[key], pin)
        with self.second_host_deploy(reply, pin=pin) as (calls, pins, key):
            _, _, deployed = k.sheep(self.doc, deadline=time.time() + 4 * k.DEPLOY_TIMEOUT)
            self.assertTrue(deployed)
            self.assertEqual([c[0][1] for c in calls], ["deploy", "call"])
            self.assertEqual(calls[1][0][2], "create_version")

    def test_second_host_never_builds_on_a_newer_live_version(self):
        # Host A deployed a commit this host lacks (or one past it): building on it would show older text.
        (self.top / "TODO.md").write_text("# TODO\n\nA later edit on the other host.\n")
        self.save("newer on the other host", agent=True)
        newer = self.git("rev-parse", "--short=7", "HEAD")
        self.git("reset", "-q", "--hard", "HEAD~1")
        for name in ("claude/test/2026-12-13-demo@" + newer, "claude/test/2026-12-13-demo@0123abc", "Deploy from CLI"):
            with self.subTest(name=name), self.second_host_deploy({}, live_name=name) as (calls, pins, key):
                with self.assertRaisesRegex(k.Stop, "deploy failed"):
                    k.sheep(self.doc)
                self.assertEqual(len(calls), 1, "no retry onto a version this checkout does not hold")
                # two reads: a pin with no version recorded asks for the newest before the deploy (keel-two-roads),
                # and the no_base refusal asks for the version it names
                self.assertEqual(self.listed, [{"uuid": "page"}] * 2)
                self.assertEqual(pins[key], {"space": "page"})

    def test_second_host_builds_on_an_older_live_version(self):
        older = self.git("rev-parse", "--short=7", "HEAD")
        payload = {"uuid": "page", "url": "https://example.invalid/page", "is_update": True}
        reply = {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
        with self.second_host_deploy(reply, live_name="claude/test/2026-12-13-demo@" + older) as (calls, pins, key):
            url, _, deployed = k.sheep(self.doc)
        self.assertTrue(deployed)
        self.assertEqual(len(calls), 2)

    def test_second_host_rejects_mcp_error_before_updating_the_pin(self):
        # Even success-shaped content may not override the envelope's refusal.
        reply = {"content": [{"type": "text", "text": json.dumps({
            "uuid": "page", "url": "https://example.invalid/page", "is_update": True})}], "isError": True}
        with self.second_host_deploy(reply) as (calls, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
            self.assertEqual(len(calls), 2)
            self.assertEqual(pins[key], {"space": "page"})

    def test_second_host_rejects_an_unreadable_mcp_payload_without_updating_the_pin(self):
        with self.second_host_deploy({"content": [{"type": "text", "text": "not JSON"}]}) as (calls, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
            self.assertEqual(len(calls), 2)
            self.assertEqual(pins[key], {"space": "page"})

    def test_live_parent_keeps_legacy_no_base_and_refuses_ordinary_conflicts(self):
        prefix = "The live version (1a2b3c4d5e6f) was published by another session, "
        for clause in ("this save names no parent", "no_base", "this folder has no version of this page to build on"):
            with self.subTest(clause=clause):
                self.assertEqual(s.live_parent(NS(returncode=1, stderr=prefix + clause), {}), "1a2b3c4d5e6f")
        for refusal in ("conflict: stale parent", prefix + "the named parent is stale", "this folder has no version to build on"):
            with self.subTest(refusal=refusal):
                self.assertIsNone(s.live_parent(NS(returncode=1, stderr=refusal), {}))
        self.assertEqual(s.deploy_reply(k, {"uuid": "page", "url": "https://example.invalid/page"}),
                         {"uuid": "page", "url": "https://example.invalid/page"})

    def test_second_host_never_retries_an_ordinary_parent_conflict(self):
        refusal = ("✗ The live version (1a2b3c4d5e6f) was published by another session, "
                   "and the named parent is stale; conflict")
        with self.second_host_deploy({}, refusal) as (calls, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
            self.assertEqual(len(calls), 1)
            self.assertEqual(pins[key], {"space": "page"})

    # keel-two-roads: the whole page by the CLI, the answers by create_version's replacements; each publish records the
    # version it made, and the next whole deploy builds on it (--base) rather than on the CLI folder's own older base
    URL = "https://example.invalid/page"
    PAGE = "<html>\n" + "".join("<p>line %d</p>\n" % i for i in range(60)) + "</html>\n"

    @contextlib.contextmanager
    def two_roads(self, deploy, rows=(), pin=None, created=None, pages=None):
        """k.sheep with a stub CLI whose deploy answers DEPLOY(cmd) as (rc, body, stderr) and whose list_versions lists
        ROWS, and a stub MCP whose create_version answers CREATED. Yields (deploys, listed, mcp calls, pins, key);
        self.events holds "read" and "carry" in the order they ran."""
        deploys, listed, mcp, pins = [], [], [], {}
        self.events = []
        pages = iter(pages or [self.PAGE] * 9)
        real_run = subprocess.run

        def run(cmd, **kwargs):
            if cmd[0] != "fake-space":
                return real_run(cmd, **kwargs)
            if cmd[1:3] == ["call", "list_versions"]:
                listed.append(json.loads(kwargs["input"]))
                self.events.append("read")
                text = json.dumps({"versions": list(rows)})
                return NS(returncode=0, stdout=json.dumps({"content": [{"type": "text", "text": text}]}), stderr="")
            deploys.append(cmd)
            rc, body, err = deploy(cmd)
            return NS(returncode=rc, stdout=json.dumps(body), stderr=err)

        class Mcp:
            def __init__(self, key, timeout=30, **kw):
                self.timeout = timeout   # deploy_guard lowers it for its own read

            def call(self, name, args):
                if name == "live_events":
                    return {"events": [], "next_after": 0}
                mcp.append((name, args))
                return dict(created or {"ok": True})

        def carry(*a, **kw):
            self.events.append("carry")
            return {}, [], None

        def update(key, fn):
            pins[key] = roomless(fn(pins.get(key, {})))
            return pins[key]
        self.add()
        key = "repo@%s:docs/handoff/2026-12-13-demo-ask.md" % self.git("rev-parse", "--abbrev-ref", "HEAD")
        pins[key] = dict(pin or {"space": "page", "url": self.URL})
        with contextlib.ExitStack() as stack:
            for name, value in {"pins": lambda: pins, "pins_strict": lambda: pins, "pins_or_hold": lambda: pins, "update_pin": update, "sheep_bin": lambda: "fake-space",
                                "never_mirrored": lambda *a: None, "adopt_page": lambda *a, **kw: None,
                                "sheep_page": lambda *a, **kw: (next(pages), {"ss": {}}),
                                "sheep_book": lambda *a, **kw: None, "page_current": lambda *a: False,
                                "page_dir": lambda *a: self.top / "page-cache", "sheep_key": lambda: "key",
                                "Mcp": Mcp, "carry_anchors": carry}.items():
                stack.enter_context(patch.object(k, name, value))
            stack.enter_context(patch.object(subprocess, "run", run))
            with contextlib.redirect_stderr(io.StringIO()):
                yield deploys, listed, mcp, pins, key

    def own_row(self, vid, commit=None, field="name"):
        return {"sha": vid, field: "claude/test/2026-12-13-demo@" + (commit or self.git("rev-parse", "--short=7", "HEAD")),
                "latest": True}

    def ok_deploy(self, made):
        made = iter(made)
        return lambda cmd: (0, {"uuid": "page", "url": self.URL, "sha": next(made), "is_update": True}, "")

    ANSWERED = PAGE.replace("<p>line 30</p>", "<p>line 30, answered</p>")
    WHOLE = PAGE.replace("line", "row")

    def test_whole_deploy_after_an_answers_version_builds_on_it(self):
        with self.two_roads(self.ok_deploy(["w1", "w2"]), rows=[self.own_row("newest1")],
                            created={"ok": True, "version": {"id": "ans1"}, "outcome": "saved"},
                            pages=[self.PAGE, self.ANSWERED, self.WHOLE]) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
            self.assertEqual(pins[key].get("version"), {"space": "page", "id": "w1"}, "a whole deploy records its version")
            k.sheep(self.doc)
            self.assertEqual(len(deploys), 1, "the answers went by create_version alone")
            self.assertEqual([(n, "replacements" in a, a.get("parent")) for n, a in mcp], [("create_version", True, "w1")],
                             "laid on the recorded version")
            self.assertEqual(pins[key].get("version"), {"space": "page", "id": "ans1"})
            k.sheep(self.doc)
            self.assertEqual(deploys[1][-2:], ["--base", "ans1"], "the whole deploy builds on the answers version")
            self.assertEqual(len(listed), 1, "a recorded version needs no read")

    def test_with_no_record_the_answers_road_declines_and_the_whole_page_goes(self):
        # no record: replacements would go onto whatever is live (maybe another host's newer page) as a version named
        # this host's commit, which the no-record read would then take as its own (helm's board rule: data alone only
        # on a recorded version)
        with self.two_roads(self.ok_deploy(["w1", "w2"]), rows=[self.own_row("live1")],
                            created={"ok": True, "version": {"id": "ans1"}, "outcome": "saved"},
                            pages=[self.PAGE, self.ANSWERED]) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
            pins[key].pop("version")
            k.sheep(self.doc)
        self.assertEqual(mcp, [], "no create_version")
        self.assertEqual(len(deploys), 2, "the whole page went")
        self.assertEqual(deploys[1][-2:], ["--base", "live1"], "…on the newest version, read with no record")
        self.assertEqual(pins[key]["version"], {"space": "page", "id": "w2"})

    def test_a_merged_publish_drops_the_record_and_the_next_deploy_builds_on_the_newest(self):
        # the CLI keeps the version a merge was built on (or holds the folder), so a deploy with no --base is refused as
        # the real one would be: the next deploy must read the newest and name it
        clash = ("✗ index.html: changed on both sides (lines 3)\n"
                 "To publish yours over the live version, erasing the changes made there: spacesheep deploy x --replace")
        for first, created in (({"sha": "m1", "merged": {"base_sha": "w0"}}, None),
                               ({"sha": "w1"}, {"ok": True, "version": {"id": "ans1"}, "outcome": "rebased"})):
            answers = created is not None
            with self.subTest(answers=answers):
                replies = iter([first, {"sha": "w2"}])

                def deploy(cmd):
                    if "--space" in cmd and "--base" not in cmd:
                        return 1, {}, clash
                    return 0, dict(next(replies), uuid="page", url=self.URL, is_update=True), ""
                pages = [self.PAGE, self.ANSWERED, self.WHOLE] if answers else [self.PAGE, self.WHOLE]
                with self.two_roads(deploy, rows=[self.own_row("newest1")], created=created,
                                    pages=pages) as (deploys, listed, mcp, pins, key):
                    k.sheep(self.doc)
                    if answers:
                        k.sheep(self.doc)
                        self.assertEqual([a.get("parent") for n, a in mcp], ["w1"])
                    self.assertNotIn("version", pins[key], "a merged, rebased or replayed publish records nothing")
                    self.events.clear()
                    k.sheep(self.doc, deadline=time.time() + 20)
                    self.assertEqual(deploys[-1][-2:], ["--base", "newest1"], "the next deploy builds on the newest")
                    self.assertEqual(pins[key]["version"], {"space": "page", "id": "w2"})
                    if answers:
                        self.assertEqual(self.events, ["read", "carry"],
                                         "after an answers version recorded none of, the hook reads before the carry")

    def test_no_record_builds_on_the_newest_version_only_when_it_is_this_commit_or_older(self):
        for field in ("name", "label"):
            with self.subTest(field=field), self.two_roads(self.ok_deploy(["w1"]), rows=[self.own_row("live1", field=field)]) \
                    as (deploys, listed, mcp, pins, key):
                k.sheep(self.doc)
            self.assertEqual(deploys[0][-2:], ["--base", "live1"], "an answers version from before the record is laid over")
            self.assertEqual(pins[key]["version"], {"space": "page", "id": "w1"})
        with self.two_roads(self.ok_deploy(["w1"]), rows=[self.own_row("live1", "0123abc")]) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
        self.assertNotIn("--base", deploys[0], "another host's newer commit is never laid over: the deploy goes as before")
        self.assertEqual(len(listed), 1)

    def test_a_refused_base_goes_once_over_the_newest_version(self):
        clash = ("✗ The server could not lay your files on the version named:\nindex.html: changed on both sides (lines 4)\n"
                 "To publish yours over the live version, erasing the changes made there: spacesheep deploy x --replace")
        def deploy(cmd):
            if cmd[-2:] == ["--base", "old1"] or cmd[-2:] == ["--base", "live1"] and refuse_again:
                return 1, {}, clash
            return 0, {"uuid": "page", "url": self.URL, "sha": "w2", "is_update": True}, ""
        pin = {"space": "page", "url": self.URL, "version": {"space": "page", "id": "old1"}}
        refuse_again = False
        with self.two_roads(deploy, rows=[self.own_row("live1")], pin=pin) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
        self.assertEqual([c[-2:] for c in deploys], [["--base", "old1"], ["--base", "live1"]])
        self.assertEqual(pins[key]["version"], {"space": "page", "id": "w2"})
        refuse_again = True
        with self.two_roads(deploy, rows=[self.own_row("live1")], pin=pin) as (deploys, listed, mcp, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
        self.assertEqual(len(deploys), 2, "once, never a loop")
        self.assertNotIn("version", pins[key], "the spent record is dropped")
        refuse_again = False
        with self.two_roads(deploy, rows=[self.own_row("live1", "0123abc")], pin=pin) as (deploys, listed, mcp, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc)
        self.assertEqual(len(deploys), 1, "a newest version this checkout does not hold: the refusal stands")
        self.assertNotIn("version", pins[key])
        # in the hook the 20 s never hold the retry: the record is dropped, and the next deploy reads the newest
        with self.two_roads(deploy, rows=[self.own_row("live1")], pin=pin) as (deploys, listed, mcp, pins, key):
            with self.assertRaisesRegex(k.Stop, "deploy failed"):
                k.sheep(self.doc, deadline=time.time() + 20)
            self.assertEqual((len(deploys), listed), (1, []))
            self.assertNotIn("version", pins[key])
            k.sheep(self.doc, deadline=time.time() + 20)
            self.assertEqual(deploys[-1][-2:], ["--base", "live1"], "the next hook deploy takes the no-record road")

    def test_the_answers_label_keeps_its_sha_on_a_long_branch(self):
        self.git("checkout", "-q", "-b", "claude/test/2026-12-13-" + "a-very-long-topic-" * 3)
        with self.two_roads(self.ok_deploy(["w1"]), created={"ok": True, "version": {"id": "ans1"}, "outcome": "saved"},
                            pages=[self.PAGE, self.ANSWERED]) as (deploys, listed, mcp, pins, key):
            k.sheep(self.doc)
            k.sheep(self.doc)
        label = mcp[0][1]["label"]
        self.assertLessEqual(len(label), 80)
        self.assertTrue(label.endswith("@" + self.git("rev-parse", "--short=7", "HEAD")), label)

    def test_sheep_check_reads_the_newest_versions_label(self):
        self.add()
        head = self.git("rev-parse", "HEAD")
        key = "repo@claude/test/2026-12-13-demo:docs/handoff/2026-12-13-demo-ask.md"
        rows = {"versions": [{"id": "v1", "label": "claude/test/2026-12-13-demo@" + head[:7]}]}
        real_run = subprocess.run
        run = lambda cmd, **kw: NS(returncode=0, stdout=json.dumps(rows), stderr="") if cmd[0] == "fake-space" \
            else real_run(cmd, **kw)
        with patch.object(k, "pins", lambda: {key: {"space": "page", "url": self.URL}}), \
                patch.object(k, "sheep_bin", lambda: "fake-space"), patch.object(subprocess, "run", run):
            _, said = k.sheep_check(self.doc)
        self.assertIn("from the page's newest version", said)

    def test_saved_version_names_only_a_version_saved_as_sent(self):
        self.assertEqual(s.saved_version({"uuid": "page", "sha": "w1"}), "w1")
        self.assertEqual(s.saved_version({"ok": True, "version": {"id": "v1"}, "outcome": "saved"}), "v1")
        for res in ({"sha": "w1", "merged": {}}, {"sha": "w1", "outcome": "rebased"}, {"version": {"id": "v1"}, "merged": True},
                    {"ok": True}, None):
            with self.subTest(res=res):
                self.assertIsNone(s.saved_version(res))

    def test_stop_comment_keeps_the_course_line_outside_the_quote_cap(self):
        t = NS(branch="claude/test/demo", primary=str(self.top), path=str(self.top), tip="a" * 40)
        st = dict(session="test", by="handed", rule="E", started="today", stop_line=LINE)
        with patch.object(af, "slug", return_value="test/repo"), patch.object(af.common, "find_pr", return_value={"number": 7}), \
                patch.object(af, "post_comment", side_effect=lambda s, pr, body: body):
            body = af.comment(t, st, "stopped", "G4", ["⚠ step 4 " + "evidence " * 1000])
        self.assertIn(LINE, body)
        detail = af.record_line("today", "stopped", t.branch, "G4", 7, "ask — " + LINE)
        self.assertIn(LINE, detail)

    def test_stopped_owner_question_hands_over_the_committed_doc(self):
        self.add()
        reply = af.common.WAITING_PREFIX + "answer D1 in %s" % self.doc.name
        tool, load = af.common.tool, af.common.load_source
        with patch.object(af, "last_reply", return_value=reply), \
                patch.object(af.common, "tool", side_effect=lambda n: str(KEEL) if n == "keel" else tool(n)), \
                patch.object(af.common, "load_source", side_effect=lambda n, p: k if n == "autofinish_stop_keel" else load(n, p)), \
                patch.object(af, "stop_handover", side_effect=lambda kp, t, st, p, until=None: LINE) as handed:
            self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), LINE)
        self.assertEqual(handed.call_args[0][3], self.doc)

    def test_handover_runs_as_the_stopped_session_under_a_deadline(self):
        # review r2: the waiter inherits its launcher's session id, and record() runs this before `ended` is written
        stub = Path(self.scratch.name) / "keel-stub"
        stub.write_text("#!/bin/sh\n[ \"$STUB_SLEEP\" ] && sleep 5\necho \"[course](x) | $1 $2 $3 | $CLAUDE_CODE_SESSION_ID\"\n")
        stub.chmod(0o755)
        t = NS(path=str(self.top))
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "launcher"}):
            got = af.stop_handover(str(stub), t, {"session": "stopped-run"}, self.doc)
            self.assertEqual(got, "[course](x) | stop line %s | stopped-run" % self.doc)
            self.assertEqual(af.stop_handover(str(stub), t, {}, self.doc), "[course](x) | stop line %s |" % self.doc)
            with patch.dict(os.environ, {"STUB_SLEEP": "1"}), patch.object(af, "STOP_LINE_TIMEOUT", 1):
                self.assertIn("stop doc: no course — keel stop line timed out", af.stop_handover(str(stub), t, {}, self.doc))
        stub.write_text("#!/bin/sh\nexit 3\n")
        self.assertEqual(af.stop_handover(str(stub), t, {}, self.doc), "stop doc: no course — keel stop line exit 3")

    # Issue [stop-doc-edges]: the handover's bounds.
    def test_the_per_doc_bound_covers_keel_lines_worst_case(self):
        carry, deploy = 3 * 8, k.DEPLOY_TIMEOUT
        newest = 8   # sheep's `judged`: the newest version's read before the deploy (keel-two-roads)
        # the page road whole: the carry, that read, the folder deploy, list_versions and the retry, inside keel's
        # deadline, with the retry's own gate (two deploy timeouts left) still met after the first deploy
        self.assertGreaterEqual(af.STOP_LINE_PAGE, carry + newest + 3 * deploy)
        self.assertGreaterEqual(af.STOP_LINE_PAGE - carry - newest - deploy, 2 * deploy)
        # the kill only past the deadline, the fetch's bound and keel's start
        self.assertGreaterEqual(af.STOP_LINE_TIMEOUT, af.STOP_LINE_PAGE + s.GIT_BOUND + 10)
        self.assertGreaterEqual(af.STOP_LINES_TOTAL, af.STOP_LINE_TIMEOUT)
        # the least a doc starts with holds a whole first deploy after keel's start: cut short, its page has no pin
        self.assertGreaterEqual(af.STOP_LINE_MIN - (af.STOP_LINE_TIMEOUT - af.STOP_LINE_PAGE), deploy + 10)

    def test_burys_handover_ends_inside_the_start_lock(self):
        # room before the lock's end for the release before it, the calls after it running on a lock touched again; and
        # one doc is still handed over
        self.assertLessEqual(af.STOP_LINE_LOCKED, af.START_LOCK_S - 50)
        self.assertGreater(af.STOP_LINE_LOCKED, af.STOP_LINE_MIN + 1)
        t = NS(path=str(self.top), state_dir=str(self.top), branch="b", repo="r")
        with patch.object(af, "take_start_lock", return_value=str(self.top / "lock")), \
                patch.object(af, "read_state", return_value={"session": "s"}), patch.object(af, "release", return_value=[]), \
                patch.object(af, "run_record", return_value=(None, {"ended": "x"})), \
                patch.object(af, "read_outcome", return_value=("stopped", None, None, [])), \
                patch.object(af, "stop_doc_line", return_value="") as handed, \
                patch.object(af, "comment", side_effect=RuntimeError("after")):
            lock = self.top / "lock"
            lock.write_text("1")
            os.utime(lock, (1, 1))
            with self.assertRaisesRegex(RuntimeError, "after"):
                af.record(t, {"session": "s"}, 0, None, None, [], held=str(lock))
            self.assertGreater(lock.stat().st_mtime, time.time() - 60, "the lock is young again for the calls after it")
            self.assertEqual(handed.call_args[0][3], str(lock))
            with patch.object(af, "record", side_effect=RuntimeError("seen")) as recorded, \
                    self.assertRaisesRegex(RuntimeError, "seen"):
                af.bury(t, "test")
            self.assertEqual(recorded.call_args[1]["held"], str(lock), "bury's record knows the lock it runs under")

    def test_handover_hands_keel_its_deadline_and_caps_the_total(self):
        stub = Path(self.scratch.name) / "keel-stub"
        ran = Path(self.scratch.name) / "ran"
        stub.write_text("#!/bin/sh\nprintf '%%s\\n' \"$4 $5\" > '%s'\necho \"[course](x) | $4 $5\"\n" % ran)
        stub.chmod(0o755)
        t = NS(path=str(self.top))
        for total, page in ((None, af.STOP_LINE_PAGE), (100, 100 - (af.STOP_LINE_TIMEOUT - af.STOP_LINE_PAGE))):
            with self.subTest(total=total):
                now = time.time()
                got = af.stop_handover(str(stub), t, {}, self.doc, until=now + total if total else None)
                flag, deadline = ran.read_text().split()
                self.assertEqual(flag, "--deadline")
                self.assertAlmostEqual(float(deadline), now + page, delta=3)
                self.assertEqual(got, "[course](x) | --deadline %s" % deadline)
        ran.unlink()
        got = af.stop_handover(str(stub), t, {}, self.doc, until=time.time() + af.STOP_LINE_MIN - 5)
        self.assertEqual(got, "stop doc: no course — the handover's time was spent on earlier docs; %s was not handed "
                         "over" % self.doc.name)
        self.assertFalse(ran.exists(), "keel never started past the total")

    def test_a_keel_older_than_the_deadline_still_hands_its_line_over(self):
        stub = Path(self.scratch.name) / "keel-old"
        stub.write_text("#!/bin/sh\n[ $# -eq 3 ] || { echo 'keel: error: unrecognized arguments: --deadline 1' >&2; exit 2; }\n"
                        "echo '%s'\n" % LINE)
        stub.chmod(0o755)
        self.assertEqual(af.stop_handover(str(stub), NS(path=str(self.top)), {}, self.doc), LINE)

    def test_a_first_deploy_starts_whole_or_not_at_all(self):
        # a stop doc's handover ends on a kill: a first deploy cut after the server made its space leaves no pin
        reply = {}
        def left(seconds, whole):
            with self.second_host_deploy(reply, refusal="✗ stopped here") as (calls, pins, key):
                pins[key].pop("space")
                drawn = []
                def page(*a, deadline=None, **kw):
                    drawn.append(deadline)
                    return "<html>new page</html>", {"ss": {}}
                at = time.time() + seconds
                with patch.object(k, "sheep_page", page), self.assertRaises(k.Stop) as e:
                    k.sheep(self.doc, deadline=at, whole_first=whole)
                return len(calls), str(e.exception), at - drawn[0]
        n, said, kept = left(k.DEPLOY_TIMEOUT - 5, True)
        self.assertEqual(n, 0)
        self.assertIn("has no page yet", said)
        self.assertEqual(kept, k.DEPLOY_TIMEOUT - k.DEPLOY_MIN + 3, "the diagrams leave a whole deploy, and their kill")
        self.assertEqual(left(k.DEPLOY_TIMEOUT + 10, True)[0], 1)
        n, said, kept = left(k.DEPLOY_TIMEOUT - 5, False)
        self.assertEqual((n, kept), (1, 0), "the checkpoint hook's own budget still deploys a new page")

    def test_every_doc_shares_one_handover_bound(self):
        self.add()
        first, self.doc = self.doc, self.doc.with_name("2026-12-13-demo-two-ask.md")
        self.add(source="TODO.md")
        reply = af.common.WAITING_PREFIX + "answer D1 in %s and %s" % (first.name, self.doc.name)
        tool, load = af.common.tool, af.common.load_source
        seen, start = [], time.time()
        now, touched = [start], []
        def handed(kp, t, st, p, until=None):
            seen.append((p, until))
            now[0] += 40   # each doc's handover takes 40 s
            return LINE
        with patch.object(af, "last_reply", return_value=reply), \
                patch.object(af.time, "time", side_effect=lambda: now[0]), \
                patch.object(af, "touch", side_effect=lambda path: touched.append((path, now[0]))), \
                patch.object(af.common, "tool", side_effect=lambda n: str(KEEL) if n == "keel" else tool(n)), \
                patch.object(af.common, "load_source", side_effect=lambda n, p: k if n == "autofinish_stop_keel" else load(n, p)), \
                patch.object(af, "stop_handover", side_effect=handed):
            self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), LINE + " | " + LINE)
            whole, now[0] = list(seen), start
            seen.clear()
            self.assertEqual(touched, [], "no lock held, none touched")
            self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped", "lock"), LINE + " | " + LINE)
        # under bury's lock each doc has its own bound, however long the one before it took, and the lock is young again
        self.assertEqual([u for _, u in seen], [start + af.STOP_LINE_LOCKED, start + 40 + af.STOP_LINE_LOCKED])
        self.assertEqual(touched, [("lock", start + 40), ("lock", start + 80)])
        seen = whole
        self.assertEqual(sorted(p.name for p, _ in seen), sorted([first.name, self.doc.name]))
        self.assertEqual(len({u for _, u in seen}), 1, "one bound across the docs")
        self.assertEqual(seen[0][1], start + af.STOP_LINES_TOTAL)

    def test_stop_line_takes_a_deadline_into_the_line(self):
        import argparse
        self.add()
        parser = argparse.ArgumentParser()
        s.register(parser.add_subparsers(dest="cmd"))
        a = parser.parse_args(["stop", "line", str(self.doc), "--deadline", "1700000000"])
        with patch.object(s, "handover", return_value=(0, LINE, "")) as handed, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(s.run(k, a), 0)
        self.assertEqual(handed.call_args[0][1:], (str(self.doc), 1700000000.0))
        seen = []
        def line(doc, deadline=None):
            seen.append((deadline, k.GIT_TIMEOUT))
            print(LINE)
            return 0
        before = k.GIT_TIMEOUT
        with patch.object(k, "line", line):
            self.assertEqual(s.handover(k, self.doc, 1700000000.0)[1], LINE)
            self.assertEqual(s.handover(k, self.doc)[1], LINE)
        # the deadline reaches the line, and every git call is bounded meanwhile: the GitHub fetch had no bound
        self.assertEqual(seen, [(1700000000.0, s.GIT_BOUND), (None, before)])
        self.assertEqual(k.GIT_TIMEOUT, before)
        deadlines = []
        with patch.object(k, "line_one", side_effect=lambda q, deadline=None: deadlines.append(deadline) or 0):
            self.assertEqual(k.line(self.doc, deadline=1700000000.0), 0)
        self.assertEqual(deadlines, [1700000000.0])

    def test_relayed_owner_question_still_hands_over_the_doc(self):
        self.add()
        reply = "⏳ RELAYED TO the skipper — D1 in %s" % self.doc.name
        self.assertEqual(af.common.ending(reply)[0], "relayed")
        tool, load = af.common.tool, af.common.load_source
        with patch.object(af, "last_reply", return_value=reply), \
                patch.object(af.common, "tool", side_effect=lambda n: str(KEEL) if n == "keel" else tool(n)), \
                patch.object(af.common, "load_source", side_effect=lambda n, p: k if n == "autofinish_stop_keel" else load(n, p)), \
                patch.object(af, "stop_handover", side_effect=lambda kp, t, st, p, until=None: LINE):
            self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), LINE)

    def test_a_stop_asking_no_d_item_owes_no_doc(self):
        self.add()
        self.answer()
        for reply in (af.common.WAITING_PREFIX + "tap merge on the PR",
                      "## Do this now\n\n```\nls\n```\n\n" + af.common.WAITING_PREFIX + "run the line above"):
            with self.subTest(reply=reply[:30]), patch.object(af, "last_reply", return_value=reply), \
                    patch.object(af.common, "tool") as tool:
                self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), "")
            tool.assert_not_called()

    def test_an_answered_older_stop_doc_is_not_handed_over_again(self):
        self.add()
        self.answer()
        tool, load = af.common.tool, af.common.load_source
        got = {}
        # a stop naming its doc (a design doc's G4 item, a cap park's brief) hands that doc over itself: no "no course"
        # line beside it (review r3); a stop naming no doc at all still gets one
        for said in ("answer D1 in docs/plan.md", "answer D1"):
            with patch.object(af, "last_reply", return_value=af.common.WAITING_PREFIX + said), \
                    patch.object(af.common, "tool", side_effect=lambda n: str(KEEL) if n == "keel" else tool(n)), \
                    patch.object(af.common, "load_source", side_effect=lambda n, p: k if n == "autofinish_stop_keel" else load(n, p)), \
                    patch.object(af, "stop_handover") as line:
                got[said] = af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped")
            line.assert_not_called()
        self.assertEqual(got["answer D1 in docs/plan.md"], "")
        self.assertIn("left no committed Stop-Doc", got["answer D1"])

    def test_an_unanswered_stop_doc_is_the_owners_hold_not_a_wait(self):
        self.add()
        with patch.object(af, "base_of", return_value="main"):
            for mark in (False, True):
                steps, refusal = af.open_steps(NS(MEMO=str(KEEL)), NS(path=self.top), mark=mark)
                self.assertEqual(steps, [])
                self.assertTrue(str(refusal).startswith("stop doc:"), refusal)
                self.assertEqual(refusal.rc, af.DEAD_ROAD_RC)

    def test_an_unread_stop_doc_never_hides_another_checks_hold(self):
        self.add()
        self.answer(applied=False)
        overruled = "overruled: docs/x.md — a redo is owed"
        unread = patch.object(s, "fold", side_effect=s.Unready("git status: index file corrupt"))
        away, mine = ("1 answer: run `ask apply` in %s" % p for p in (self.top.parent / "other", self.top))
        step = ("docs/handoff/x.md", "docs/source.md", "S1", "not started")
        for answers, fed, found, hold in (([overruled], [], [], overruled), ([], [], [], None),
                                          ([], [away], [], "pending board feedback: " + away), ([], [mine], [], None),
                                          ([], [away], [step], None)):
            out, err, rc = io.StringIO(), "", 1
            with self.subTest(answers=answers, fed=fed, found=found), unread, \
                    patch.object(k, "landing_answers", return_value=answers), \
                    patch.object(k, "landing_feedback", return_value=fed), patch.object(k, "landing_open", return_value=found), \
                    patch.object(k, "load_lib", return_value=s), contextlib.redirect_stdout(out):
                try:
                    rc = k.landing(self.top, "main", startup=True)
                except k.Stop as e:
                    err = "memo: %s\n" % e
            with patch.object(af, "keel_run", return_value=(rc, out.getvalue(), err)), \
                    patch.object(af, "base_of", return_value="main"):
                left, refusal = af.open_steps(None, NS(path=str(self.top)))
            self.assertEqual(left, [])
            if hold:
                self.assertTrue(str(refusal).startswith(hold), refusal)
                self.assertEqual(refusal.rc, af.DEAD_ROAD_RC)
                self.assertIn("not judged now", out.getvalue())
            else:
                self.assertIn("the stand road waits", str(refusal))
                self.assertNotEqual(refusal.rc, af.DEAD_ROAD_RC)

    def test_dispatch_wait_asks_no_owner_question(self):
        reply = af.common.WAITING_PREFIX + "the next step waits for a run to end"
        with patch.object(af, "last_reply", return_value=reply), patch.object(af.common, "tool") as tool:
            self.assertEqual(af.stop_doc_line(NS(path=self.top), {"session": "test"}, "stopped"), "")
        tool.assert_not_called()

    def test_cap_question_links_its_step_and_preserves_earlier_feedback(self):
        br = k._common().load_source("stop_cap_question", str(BR))
        br._KEEL[:] = [k]
        text = "# Brief\nSteps: S1 of docs/source.md\n\n## Open feedback\n\nKeep the owner's words.\n"
        item = br.park_item(1, "demo", 2, "the cap is spent")
        result = br.park_stop_text(self.top, self.doc, text, "## Cap stop\n\n", "## D-list\n\n", "D1", item)
        self.assertIn("Stop-Source: D1 docs/source.md#S1", result)
        self.assertIn("[docs/source.md#S1](<../source.md#S1>)", result)
        self.assertLess(result.index("- **D1"), result.index("## Open feedback"))
        self.assertEqual(result.count("Keep the owner's words."), 1)
        (self.top / "modules/m/docs").mkdir(parents=True)
        absolute = br.park_stop_text(self.top, self.doc, text.replace("docs/source.md", "%s/modules/m/docs/source.md" % self.top),
                                     "## Cap stop\n\n", "## D-list\n\n", "D1", item)
        self.assertIn("Stop-Source: D1 modules/m/docs/source.md#S1", absolute)
        unplaced = br.park_stop_text(self.top, self.doc, text.replace("docs/source.md", "/srv/x/../docs/source.md"),
                                     "## Cap stop\n\n", "## D-list\n\n", "D1", item)
        self.assertIn("Stop-Source: D1 TODO.md\n", unplaced)
        with patch.object(br, "keel", side_effect=k.Stop("no peer")):
            self.assertIn("stop doc: no course", br.park_handover(self.doc)[1])

    # Review r3's cases.
    def test_second_question_leaves_the_first_unanswered(self):
        self.add()
        self.add(source="TODO.md")
        items = k.parse(self.doc.read_text())[1]
        self.assertEqual([it["id"] for it in items], ["D1", "D2"])
        # an empty box reads as no pick at all (None); before review r3, D1 read `Stop-Source: D2 …` as its answer
        self.assertEqual([k.item_pick_of(it)[0] for it in items], [None, None])
        self.assertEqual(s.metadata(k, self.doc.read_text()), {"D1": "docs/source.md#S1", "D2": "TODO.md"})
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:", "➤ Answer: B", 1))
        items = k.parse(self.doc.read_text())[1]
        self.assertEqual(k.item_pick_of(items[0]), ("letter", "B"))
        self.assertIsNone(k.item_pick_of(items[1])[0])

    def test_add_refuses_to_mark_a_doc_asking_unsourced_questions(self):
        self.doc.parent.mkdir(parents=True)
        self.doc.write_text("# Ask\n\n- **D1 — Which?**\n  - A — one\n  - B — two\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n")
        self.save("an ask written another way")
        with self.assertRaisesRegex(k.Stop, "no Stop-Source"):
            self.add()
        self.assertNotIn(s.MARK, self.doc.read_text())

    def test_landing_without_a_base_still_judges_the_trees_stop_docs(self):
        self.add()
        self.git("branch", "-m", "main", "trunk")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(k.landing(self.top), 1)
        self.assertIn("stop doc: docs/handoff/2026-12-13-demo-ask.md", out.getvalue())

    def test_fold_through_a_linked_folder_is_judged_not_a_traceback(self):
        self.add()
        link = Path(self.scratch.name) / "linked"
        link.symlink_to(self.top, target_is_directory=True)
        with self.assertRaisesRegex(k.Stop, "D1"):
            s.fold(k, str(link / self.doc.relative_to(self.top)), check_only=True)

    def test_a_fenced_stop_source_is_no_source(self):
        self.add()
        self.doc.write_text(self.doc.read_text() + "\n```\nStop-Source: D1 TODO.md\n```\n")
        self.assertEqual(s.metadata(k, self.doc.read_text()), {"D1": "docs/source.md#S1"})

    # Review r2's cases.
    def test_add_refuses_the_branchs_dispatch_brief(self):
        brief = self.top / "docs/handoff/2026-12-13-demo.md"
        brief.parent.mkdir(parents=True)
        brief.write_text("# Brief\nTask: build it\n")
        self.save("brief")
        self.doc = brief
        a = NS(repo=str(self.top), doc="docs/handoff/2026-12-13-demo.md", source="docs/source.md#S1",
               question="Which?", option=["A=one", "B=two"], recommend="A", why="irreversible")
        with self.assertRaisesRegex(k.Stop, "never the branch's dispatch brief"):
            s.add(k, a)
        self.assertNotIn(s.MARK, brief.read_text())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_add_refuses_an_ask_topics_dispatch_brief(self):
        # review r3: a branch named …-paste-ask has the brief docs/handoff/<date>-paste-ask.md, which the suffix lets by
        # (an unmarked -ask.md under another name still takes a question: test_new_question_goes_before_open_feedback)
        self.git("checkout", "-q", "-b", "claude/test/2026-11-28-paste-ask")
        brief = self.top / "docs/handoff/2026-11-28-paste-ask.md"
        brief.parent.mkdir(parents=True)
        brief.write_text("# Brief\nTask: build it\n")
        self.save("an -ask topic's brief")
        a = NS(repo=str(self.top), doc="docs/handoff/2026-11-28-paste-ask.md", source="docs/source.md#S1",
               question="Which?", option=["A=one", "B=two"], recommend="A", why="irreversible")
        with self.assertRaisesRegex(k.Stop, "never the branch's dispatch brief"):
            s.add(k, a)
        self.assertNotIn(s.MARK, brief.read_text())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_owner_feedback_beside_an_answer_starts_finish_but_holds_the_prune(self):
        self.add()
        self.answer()
        self.doc.write_text(self.doc.read_text() + "\n## Open feedback\n\nAlso keep a copy of the export.\n")
        self.save("owner answer and feedback")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main", startup=True), 0, "settling feedback is the finish's work")
            self.assertEqual(k.landing(self.top, "main"), 1)
        with self.assertRaisesRegex(k.Stop, "open feedback"):
            s.fold(k, self.doc)

    def test_words_on_the_feedback_marker_line_hold_the_prune(self):
        self.add()
        self.answer()
        self.doc.write_text(self.doc.read_text() + "\nOpen feedback: also keep a copy of the logs\n")
        self.save("owner words on the marker line")
        with self.assertRaisesRegex(k.Stop, "open feedback"):
            s.fold(k, self.doc)
        self.assertTrue(self.doc.exists())
        lines = ["x", "Open feedback: goes below this line."]
        self.assertFalse(s.feedback_words(k, lines, 1), "the template line holds no words")
        for line in ("Open feedback: fix X", "**Open feedback:** fix X", "**Open feedback.** fix X", "_Open feedback:_ fix X",
                     "## Open feedback: fix X", "Open feedback goes below this line: fix X"):
            self.assertTrue(k.is_feedback_marker(line), line)
            self.assertTrue(s.feedback_words(k, ["x", line], 1), "words on %r" % line)
        for line in ("## Open feedback", "**Open feedback.** Anything the decisions miss goes here.", "Open feedback",
                     "Open feedback goes below this line.", "_Open feedback_"):
            self.assertFalse(s.feedback_words(k, ["x", line], 1), "a bare marker %r" % line)

    def test_a_fenced_marker_is_no_stop_doc(self):
        lr = k._common().load_source("stop_docs_landingready", str(BR.with_name("landingready.py")))
        brief = self.top / "docs/handoff/2026-12-13-demo.md"
        brief.parent.mkdir(parents=True)
        text = "# Brief\nTask: document stop docs\n\n```text\nStop-Doc: yes\nStop-Source: D1 docs/source.md#S1\n```\n"
        brief.write_text(text)
        self.save("a brief quoting the marker")
        self.assertFalse(s.marked(k, text))
        self.assertFalse(lr.stop_marked(text))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(k.landing(self.top, "main"), 0)
            self.assertEqual(k.landing(self.top, "main", startup=True), 0)
        self.assertTrue(lr.stop_marked(text.replace("```text\n", "")))
        self.assertTrue(s.marked(k, text.replace("```text\n", "")))

    def test_the_startup_hold_names_its_reason(self):
        self.add()
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:", "➤ Answer: B, but keep one backup first"))
        self.save("owner free text")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(k.landing(self.top, "main", startup=True), 1)
        self.assertIn("stop doc: docs/handoff/2026-12-13-demo-ask.md — D1 needs the owner's listed pick", out.getvalue())

    def test_a_note_under_the_letter_stays_inside_the_quoted_record(self):
        self.add()
        self.doc.write_text(self.doc.read_text().replace("➤ Answer:", "➤ Answer: B\n\n  thanks, go ahead")
                            + "\n> **Applied.** Built on B.\n")
        self.save("owner answer with a note")
        self.assertEqual(k.item_pick_of(k.parse(self.doc.read_text())[1][0])[0], "letter")
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        notes = [l for l in (self.top / "docs/source.md").read_text().splitlines() if "Stop answer" in l or "thanks" in l]
        self.assertEqual(len(notes), 1, notes)
        self.assertTrue(notes[0].startswith("> **Stop answer") and "B thanks, go ahead" in notes[0], notes)

    def test_the_answer_lands_above_a_lead_form_feedback_section(self):
        target = self.top / "docs/source.md"
        target.write_text("# Source\n\n- **D1 — Which records stay?**\n  - A — keep them\n  - B — remove them\n\n"
                          "  Reversible: no\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n"
                          "**Open feedback.** Anything the decisions miss goes here.\n\nOwner words here.\n")
        self.save("source with lead feedback", agent=True)
        self.add(source="docs/source.md#D1")
        self.answer()
        with contextlib.redirect_stdout(io.StringIO()):
            s.fold(k, self.doc)
        result = target.read_text()
        self.assertLess(result.index("Stop answer"), result.index("**Open feedback.**"))

    def test_a_marker_above_the_d_list_neither_misplaces_nor_holds_the_fold(self):
        self.add()
        text = self.doc.read_text()
        self.doc.write_text(text.replace("Stop-Source: D1", "Open feedback: thread note from earlier\n\nStop-Source: D1"))
        self.save("a reply-thread marker above the items")
        self.add()
        text = self.doc.read_text()
        self.assertLess(text.index("- **D1"), text.index("- **D2"))
        self.assertIsNone(s.feedback_at(k, text), "a marker with items under it is no feedback section")
        self.assertFalse(s.feedback_words(k, text.split("\n"), s.feedback_at(k, text)))


unittest.main()
