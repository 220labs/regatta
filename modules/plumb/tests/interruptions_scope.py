"""Scoped source reads and the collection deadline; synthetic repos only, no network."""
import contextlib
import copy
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
T = Path(sys.argv.pop(1)) / "scope-tests"
T.mkdir()
os.environ.update(HOME=str(T / "user"), REGATTA_CONFIG=str(T / "config"),
                  CLAUDE_REPOS_JSON=str(T / "no-registry"), ACCOUNTS_FILE=str(T / "no-accounts"),
                  INTERRUPTIONS_SOURCES=str(T / "empty"), INTERRUPTIONS_LOGINS="")
(T / "user").mkdir()
(T / "config").mkdir()
sys.path.insert(0, str(MODULE / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
from own_config import own  # noqa: E402
own(T, "interruptions_scope.py")
loader = importlib.machinery.SourceFileLoader("scope_interruptions", str(MODULE / "bin/interruptions"))
spec = importlib.util.spec_from_loader(loader.name, loader)
i = importlib.util.module_from_spec(spec)
loader.exec_module(i)


class ScopeReads(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.projects = self.root / "projects"
        self.member = self.projects / "one/harbor"
        self.other = self.projects / "two/harbor"
        self.member.mkdir(parents=True)
        self.other.mkdir(parents=True)
        self.live = self.root / "live"
        self.archive = self.projects / "transcripts"
        self.attention = self.root / "attention"
        self.outbox = self.root / "outbox"
        self.runs = self.root / "runs"
        for p in (self.live, self.archive, self.attention, self.outbox, self.runs):
            p.mkdir(parents=True)
        self.reg = {"repos": {"one/harbor": {}, "two/harbor": {}}, "scopes": {
            "first": {"file": "f", "repos": ["one/harbor"]},
            "second": {"file": "s", "repos": ["two/harbor"]}}}
        self.registry = self.root / "registry.json"
        self.registry.write_text(json.dumps(self.reg))
        for obj, key, value in ((i, "PROJECTS", self.projects), (i.common, "PROJECTS", self.projects),
                                (i, "SOURCES", [self.archive, self.live]), (i, "ATTENTION", self.attention),
                                (i, "OUTBOX", self.outbox), (i, "RUNS", self.runs), (i, "LOGINS", [])):
            p = patch.object(obj, key, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.dict(os.environ, CLAUDE_REPOS_JSON=str(self.registry))
        p.start()
        self.addCleanup(p.stop)
        self.now = dt.datetime.now(dt.timezone.utc).isoformat()

    def transcript(self, folder, cwd, text="own", tid="use-own"):
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "s.jsonl"
        records = [{"timestamp": self.now, "cwd": str(cwd), "sessionId": tid,
                    "message": {"content": [{"type": "tool_use", "id": tid, "name": "AskUserQuestion",
                        "input": {"questions": [{"question": text, "options": [
                            {"label": "A (Recommended)"}, {"label": "B"}]}]}}]}},
                   {"toolUseResult": {"answers": {text: "A (Recommended)"}}, "message": {"content": [
                       {"type": "tool_result", "tool_use_id": tid}]}}]
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
        return path

    @contextlib.contextmanager
    def deny_reads(self, *paths):
        """Check both builtins.open and Path.read_text; metadata reads remain allowed."""
        forbidden = {os.path.realpath(p) for p in paths}
        import builtins
        original, original_io = builtins.open, io.open

        def checked(opener):
            def opening(path, *args, **kwargs):
                if not isinstance(path, int):
                    self.assertNotIn(os.path.realpath(path), forbidden, "foreign source opened")
                return opener(path, *args, **kwargs)
            return opening
        with patch("builtins.open", checked(original)), patch("io.open", checked(original_io)):
            yield

    def test_same_basename_is_never_a_source_identity(self):
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        foreign = self.transcript(self.live / i.common.project_slug(self.other), self.other, "foreign", "use-other")
        ambiguous = self.transcript(self.archive / "harbor", self.other, "archive-foreign", "use-archive")
        members = i.ScopeSources("first", self.reg)
        with self.deny_reads(foreign, ambiguous):
            rows = i.fenced(i.transcript_rows(0, members), members.quote, "first")
        self.assertEqual([r["question"] for r in rows], ["own"])
        self.assertIn("ambiguous transcript archive", members.missing)
        self.assertEqual(members.quote(self.other), "outside")
        # beside a member's own transcript, a foreign cwd keeps the post-filter's verdict
        self.assertEqual(members.quote(self.other, own), i.common.gather_fence("first")(self.other, own))
        self.assertEqual(members.quote(self.other / "docs/x.md"), "outside")
        self.assertNotIn("_where", rows[0])

    def confidential_other(self):
        self.reg["scopes"]["second"]["confidential"] = True
        self.registry.write_text(json.dumps(self.reg))

    def test_foreign_cwd_in_member_file_keeps_the_post_filter_verdict(self):
        # A session started in a member that moved to another repo: the old post-filter quoted its
        # rows (the transcript is the member's), so the scoped reader does too (2026-12-20: 75 of
        # 1,214 real rows were such sessions, dropped by the first build).
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        records = own.read_text()
        own.write_text(records + records.replace(str(self.member), str(self.other)).replace('"A (Recommended)"}}', '"B"}}'))
        old = i.fenced(i.transcript_rows(0), i.common.gather_fence("first"), "first")
        members = i.ScopeSources("first", self.reg)
        rows = i.fenced(i.transcript_rows(0, members), members.quote, "first")
        self.assertEqual(rows, old)
        self.assertEqual(len(rows), 1)

    def test_confidential_cwd_in_member_file_cannot_join_or_overwrite(self):
        self.confidential_other()
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        records = own.read_text()
        own.write_text(records + records.replace(str(self.member), str(self.other)).replace('"A (Recommended)"}}', '"B"}}'))
        members = i.ScopeSources("first", self.reg)
        rows = i.fenced(i.transcript_rows(0, members), members.quote, "first")
        self.assertEqual([(r["question"], r["kind"]) for r in rows], [("own", "recommended")])
        self.assertNotIn(str(self.other), json.dumps(rows))

    def test_non_event_confidential_cwd_change_fences_what_follows_but_the_answer(self):
        # A cd on an ordinary line still fences the questions after it; the answer to a use asked here
        # joins, as the post-filter's join kept it (review round 2, 2026-12-20).
        self.confidential_other()
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        use, answer = own.read_text().splitlines()
        change = json.dumps({"cwd": str(self.other), "type": "user", "message": {"content": "ordinary text"}})
        later = use.replace('"own"', '"asked-there"').replace("use-own", "use-there").replace(
            json.dumps(str(self.member)), json.dumps(str(self.other)))
        own.write_text("\n".join((use, change, answer, later)) + "\n")
        rows = i.transcript_rows(0, i.ScopeSources("first", self.reg))
        self.assertEqual([(r["question"], r["kind"]) for r in rows], [("own", "recommended")])

    def test_source_may_already_name_a_member_transcript_folder(self):
        folder = self.live / i.common.project_slug(self.member)
        self.transcript(folder, self.member)
        with patch.object(i, "SOURCES", [folder]):
            self.assertEqual(len(i.transcript_rows(0, i.ScopeSources("first", self.reg))), 1)

    def test_repo_named_projects_does_not_admit_the_live_container(self):
        member = self.projects / "projects"
        member.mkdir()
        self.reg["repos"]["projects"] = {}
        self.reg["scopes"]["first"]["repos"] = ["projects"]
        live = self.root / ".claude/projects"
        own = self.transcript(live / i.common.project_slug(member), member)
        foreign = self.transcript(live / i.common.project_slug(self.other), self.other, "foreign", "other-use")
        with patch.object(i, "SOURCES", [live]), self.deny_reads(foreign):
            rows = i.transcript_rows(0, i.ScopeSources("first", self.reg))
        self.assertEqual([r["question"] for r in rows], ["own"])
        self.assertEqual(rows[0]["_where"][-1], str(own))

    def test_a_basename_outside_the_known_archive_is_not_a_source(self):
        self.reg["repos"] = {"one/harbor": {}, "mill": {}}
        self.reg["scopes"]["second"]["repos"] = ["mill"]
        foreign = self.transcript(self.live / "harbor", self.other)
        with self.deny_reads(foreign):
            self.assertEqual(i.transcript_rows(0, i.ScopeSources("first", self.reg)), [])

    def test_foreign_registered_alias_cannot_look_like_an_owned_worktree(self):
        alias = self.member / ".claude/worktrees/foreign-alias"
        alias.parent.mkdir(parents=True)
        alias.symlink_to(self.other, target_is_directory=True)
        self.reg["repos"][str(alias)] = {}
        self.reg["scopes"]["second"]["repos"].append(str(alias))
        foreign = self.transcript(self.live / i.common.project_slug(alias), self.other)
        with self.deny_reads(foreign):
            self.assertEqual(i.transcript_rows(0, i.ScopeSources("first", self.reg)), [])

    def test_links_do_not_open_foreign_transcripts(self):
        foreign = self.transcript(self.live / "foreign", self.other)
        folder = self.live / i.common.project_slug(self.member)
        folder.mkdir()
        (folder / "linked.jsonl").symlink_to(foreign)
        (folder / "nested").symlink_to(foreign.parent, target_is_directory=True)
        members = i.ScopeSources("first", self.reg)
        with self.deny_reads(foreign):
            self.assertEqual(i.transcript_rows(0, members), [])

    def test_shared_logs_are_judged_per_record(self):
        # The D1 of 2026-12-20 (B): the logs no repo owns are read, each record kept by its full cwd alone.
        (self.attention / "2026-12.jsonl").write_text("".join(json.dumps(
            {"ts": self.now, "cwd": str(p), "event": "PermissionRequest", "tool": "Bash", "session": "s-" + p.parent.name})
            + "\n" for p in (self.member, self.other)))
        (self.outbox / "session.jsonl").write_text("".join(json.dumps(
            {"type": "attention.needed", "time": self.now, "session": {"cwd": str(p), "id": "o-" + p.parent.name},
             "harness": {"event": "PermissionRequest"}, "data": {"tool": "Bash", "message": "m"}}) + "\n"
            for p in (self.member, self.other)))
        (self.runs / "run.json").write_text(json.dumps({"session": "run-session"}))
        members = i.ScopeSources("first", self.reg)
        raw = i.attention_rows(0, members)
        rows = i.fenced(raw, members.shared_fence, "first")
        self.assertEqual(sorted(r["channel"] for r in rows), ["permission", "permission"], "the log's and the outbox's")
        self.assertEqual(rows, i.fenced(i.attention_rows(0), i.common.gather_fence("first"), "first"))
        self.assertNotIn(str(self.other), json.dumps(rows))
        self.assertEqual(i.dispatched_sessions(), {"run-session"})
        self.assertEqual(members.missing, set())

    def test_a_session_the_log_saw_elsewhere_adds_no_outbox_row(self):
        # The hook's log saw this session under a foreign cwd; its outbox record under the member's cwd
        # is then the same event again, as the post-filter judged it (review, 2026-12-20).
        (self.attention / "2026-12.jsonl").write_text(json.dumps(
            {"ts": self.now, "cwd": str(self.other), "event": "PermissionRequest", "tool": "Bash", "session": "sess1"}) + "\n")
        (self.outbox / "session.jsonl").write_text(json.dumps(
            {"type": "attention.needed", "time": self.now, "session": {"cwd": str(self.member), "id": "sess1"},
             "harness": {"event": "PermissionRequest"}, "data": {"tool": "Bash", "message": "m"}}) + "\n")
        members = i.ScopeSources("first", self.reg)
        old = i.fenced(i.attention_rows(0), i.common.gather_fence("first"), "first")
        self.assertEqual(i.fenced(i.attention_rows(0, members), members.shared_fence, "first"), old)
        self.assertEqual(old, [])

    def test_a_live_folder_two_repos_slug_alike_is_omitted_and_said(self):
        twin = self.projects / "one-harbor"
        twin.mkdir()
        self.reg["repos"]["one-harbor"] = {}
        self.registry.write_text(json.dumps(self.reg))
        foreign = self.transcript(self.live / i.common.project_slug(twin), twin, "twin", "use-twin")
        members = i.ScopeSources("first", self.reg)
        with self.deny_reads(foreign):
            rows = i.fenced(i.transcript_rows(0, members), members.quote, "first")
        self.assertEqual(rows, [])
        self.assertEqual(members.missing, {"ambiguous transcript folder"})

    def test_a_timeout_that_is_not_reached_returns_the_whole_result(self):
        self.transcript(self.live / i.common.project_slug(self.member), self.member)
        plain = self.cli("--scope", "first", "--json", "--no-memo", "--list", "all")
        got = self.cli("--scope", "first", "--json", "--no-memo", "--list", "all", "--timeout", "30")
        self.assertEqual((got.returncode, got.stderr), (0, ""))
        self.assertEqual(got.stdout, plain.stdout)
        self.assertEqual([r["question"] for r in json.loads(got.stdout)["rows"]], ["own"])

    def test_member_attention_rejects_foreign_cwds(self):
        log = self.member / "attention"
        log.mkdir()
        rows = [{"ts": self.now, "cwd": str(p), "event": "PermissionRequest", "tool": "Bash"}
                for p in (self.member, self.other)]
        (log / "events.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        members = i.ScopeSources("first", self.reg)
        with patch.object(i, "ATTENTION", log):
            got = i.fenced(i.attention_rows(0, members), members.shared_fence, "first")
        self.assertEqual([r["project"] for r in got], ["one"])
        self.assertNotIn(str(self.other), json.dumps(got))

    def git(self, repo, *args):
        return subprocess.run(["git", "-C", str(repo), "-c", "user.name=Fixture", "-c", "user.email=f@f",
                               *args], check=True, capture_output=True)

    def memo(self, repo):
        self.git(repo, "init", "-q")
        path = repo / "docs/choice.md"
        path.parent.mkdir()
        doc = "# Fixture\n\n- **D1 — Pick.**\n  A — one\n  B — two\n  ➤ Recommended: A\n  ➤ Answer:\n"
        path.write_text(doc)
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "question")
        path.write_text(doc + "  A\n")
        self.git(repo, "commit", "-qam", "answer")
        return path

    def test_memo_walk_and_history_are_limited_to_full_members(self):
        self.memo(self.member)
        foreign = self.memo(self.other)
        # A nested registered checkout and a link under the member must also be pruned.
        nested = self.member / "nested"
        nested.mkdir()
        self.reg["repos"][str(nested)] = {}
        self.reg["scopes"]["second"]["repos"].append(str(nested))
        nested_doc = self.memo(nested)
        (self.member / "borrowed").symlink_to(self.other, target_is_directory=True)
        members = i.ScopeSources("first", self.reg)
        corpus = i.common.load_source("scope_corpus", i.CORPUS)
        real_sh = corpus.sh

        def sh(*args, **kwargs):
            self.assertFalse(any(str(self.other) in str(a) or str(nested) in str(a) for a in args))
            self.assertNotEqual(args[0], "grep", "scoped corpus must use its supplied file list")
            return real_sh(*args, **kwargs)
        with self.deny_reads(foreign, nested_doc), patch.object(corpus, "sh", sh), \
                patch.object(i.common, "load_source", return_value=corpus):
            rows = i.fenced(i.memo_rows(0, members), members.quote, "first")
        self.assertEqual([(r["question"], r["kind"]) for r in rows], [("D1 Pick.", "recommended")])

    def test_two_scope_output_matches_old_postfilter_when_sources_are_placeable(self):
        # Distinct names: no ambiguous archive to omit.
        other = self.projects / "mill"
        other.mkdir()
        self.reg["repos"] = {"one/harbor": {}, "mill": {}}
        self.reg["scopes"]["second"]["repos"] = ["mill"]
        self.registry.write_text(json.dumps(self.reg))
        folder = self.archive / "harbor"
        self.transcript(folder, self.member).rename(folder / "z.jsonl")
        self.transcript(folder, self.member, "own-second", "second-use").rename(folder / "a.jsonl")
        self.transcript(self.archive / "mill", other, "foreign", "use-other")
        self.memo(self.member)
        self.memo(other)
        # nonempty shared logs holding both scopes' records (D1-B: read whole, judged per record)
        (self.attention / "2026-12.jsonl").write_text("".join(json.dumps(
            {"ts": self.now, "cwd": str(p), "event": "PermissionRequest", "tool": "Bash", "session": "s-" + p.name})
            + "\n" for p in (self.member, other)))
        (self.outbox / "sess.jsonl").write_text("".join(json.dumps(
            {"type": "attention.needed", "time": self.now, "session": {"cwd": str(p), "id": "o-" + p.name},
             "harness": {"event": "PermissionRequest"}, "data": {"tool": "Bash", "message": "m"}}) + "\n"
            for p in (self.member, other)))
        fence = i.common.gather_fence("first", reg=self.reg)
        legacy_rows = i.fenced(i.transcript_rows(0) + i.attention_rows(0) + i.memo_rows(0), fence, "first")
        events = []
        i.collect(0, "first", False, events.append)
        scoped_rows = [r for event in events for r in event.get("rows", [])]
        self.assertFalse(any(event.get("missing") for event in events))
        self.assertTrue(any(r["channel"] == "permission" for r in scoped_rows), "the shared log's member row is kept")
        self.assertEqual(json.dumps(legacy_rows, indent=1), json.dumps(scoped_rows, indent=1))
        self.assertEqual(json.dumps(i.summarise(legacy_rows, 7, {}), indent=1),
                         json.dumps(i.summarise(scoped_rows, 7, {}), indent=1))
        # No scope follows the original pipeline, including the old attention source.
        events.clear()
        i.collect(0, None, False, events.append)
        old = i.fenced(i.transcript_rows(0) + i.attention_rows(0) + i.memo_rows(0), i.common.gather_fence(), None)
        self.assertEqual(json.dumps(old), json.dumps([r for e in events for r in e.get("rows", [])]))

    def test_absolute_and_glob_members_use_full_paths(self):
        self.reg["scopes"]["first"]["repos"] = [str(self.member), "two/*"]
        members = i.ScopeSources("first", self.reg)
        self.assertTrue(members.owns(self.member / "docs"))
        self.assertTrue(members.owns(self.other / "docs"))
        self.assertFalse(members.owns(self.projects / "elsewhere/harbor"))

    def test_worktree_slug_is_allowed_but_repo_prefix_is_not(self):
        self.git(self.member, "init", "-q")
        self.git(self.member, "commit", "--allow-empty", "-qm", "initial")
        tree = self.root / "outside-tree"
        self.git(self.member, "worktree", "add", "-qb", "fixture", str(tree))
        self.transcript(self.live / i.common.project_slug(tree), tree)
        rejected = self.transcript(self.live / (i.common.project_slug(self.member) + "-extra"), self.other)
        members = i.ScopeSources("first", self.reg)
        with self.deny_reads(rejected):
            self.assertEqual(len(i.transcript_rows(0, members)), 1)
        self.assertTrue(members.owns(tree / "docs"))

    def cli(self, *args, sources=None):
        config = self.root / "config"
        (config / "regatta").mkdir(parents=True, exist_ok=True)
        (config / "regatta/projects").write_text(str(self.projects))
        env = dict(os.environ, INTERRUPTIONS_PROJECTS=str(self.projects),
                   REGATTA_CONFIG=str(config),
                   INTERRUPTIONS_SOURCES=sources or str(self.live), ATTENTION_LOG_DIR=str(self.attention),
                   INTERRUPTIONS_OUTBOX=str(self.outbox), INTERRUPTIONS_RUNS=str(self.runs))
        return subprocess.run([sys.executable, str(MODULE / "bin/interruptions"), *args],
                              capture_output=True, text=True, env=env, timeout=15)

    def test_partial_json_and_text_never_include_skipped_paths(self):
        self.reg["scopes"]["second"]["confidential"] = True
        self.registry.write_text(json.dumps(self.reg))
        # an archive folder two registered repos' basenames share: unplaceable, so omitted and the result partial
        self.transcript(self.archive / "harbor", self.other, "archive-foreign", "use-archive")
        (self.attention / "events.jsonl").write_text(json.dumps(
            {"ts": self.now, "cwd": str(self.other), "event": "PermissionRequest", "tool": "Bash"}) + "\n")
        both = "%s:%s" % (self.archive, self.live)
        got = self.cli("--scope", "first", "--json", "--no-memo", sources=both)
        # an omitted source alone exits 0: such a folder stays so for good, and knowledge-numbers reads any
        # non-zero exit as no figure at all; a timeout exits 4 (test_deadline_bounds_a_blocked_open)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("partial result", got.stderr)
        summary = json.loads(got.stdout)
        self.assertTrue(summary["partial"])
        self.assertFalse(summary["timed_out"])
        self.assertEqual(summary["unavailable_sources"], ["ambiguous transcript archive"])
        text = self.cli("--scope", "first", "--list", "all", "--no-memo", sources=both)
        self.assertEqual(text.returncode, 0)
        self.assertIn("Partial result", text.stdout)
        self.assertNotIn(str(self.other), got.stdout + got.stderr + text.stdout + text.stderr)
        self.assertNotIn(str(self.archive), got.stdout + got.stderr + text.stdout + text.stderr)

    def test_memo_failure_does_not_print_a_confidential_path(self):
        members = i.ScopeSources("first", self.reg)
        stderr = io.StringIO()
        with patch.object(i.common, "load_source", side_effect=RuntimeError(str(self.other))), \
                contextlib.redirect_stderr(stderr):
            self.assertIsNone(i.memo_rows(0, members))
        self.assertNotIn(str(self.other), stderr.getvalue())
        self.assertIn("RuntimeError", stderr.getvalue())
        self.assertIn("memo channel", members.missing)

    def test_deadline_bounds_a_blocked_open(self):
        folder = self.live / i.common.project_slug(self.member)
        folder.mkdir()
        os.mkfifo(folder / "stalled.jsonl")
        started = time.monotonic()
        got = self.cli("--scope", "first", "--json", "--no-memo", "--timeout", "0.4")
        self.assertEqual(got.returncode, 4, got.stderr)
        self.assertTrue(json.loads(got.stdout)["timed_out"])
        self.assertLess(time.monotonic() - started, 10)

    def test_checkpoint_survives_timeout_and_descendants_are_stopped(self):
        row = i.row("permission", 1, "fixture", "", "own", "Bash")
        child_path = self.root / "child-pid"

        def stalled(since, scope, no_memo, emit):
            emit({"rows": [copy.deepcopy(row)]})
            pid = os.fork()
            if pid == 0:
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                child_path.write_text(str(os.getpid()))
                while True:
                    signal.pause()
            while True:
                signal.pause()
        with patch.object(i, "collect", stalled):
            result = i.bounded_collect(0, None, True, 1)
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["rows"], [row])
        self.assertTrue(child_path.exists())
        pid = int(child_path.read_text())
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
        self.assertTrue(not state or state.startswith("Z"), state)

    def test_timeout_range_and_torn_registry_diagnostic(self):
        for value in ("0", "-1", "nan", "inf", "3601", "invalid"):
            with self.subTest(value=value), self.assertRaises(i.argparse.ArgumentTypeError):
                i.timeout_seconds(value)
        self.assertEqual(i.timeout_seconds("0.2"), 0.2)
        self.registry.write_text("broken")
        got = self.cli("--scope", "first", "--json", "--no-memo")
        self.assertEqual(got.returncode, 2)
        self.assertNotIn(str(self.registry), got.stderr)
        self.assertEqual(got.stdout, "")


    # Review round 2 (2026-12-20): one case per confirmed finding.

    def test_two_same_named_members_share_their_archive(self):
        self.reg["scopes"]["first"]["repos"] = ["one/harbor", "two/harbor"]
        folder = self.archive / "harbor"
        self.transcript(folder, self.member, "q-one", "use-one").rename(folder / "a.jsonl")
        self.transcript(folder, self.other, "q-two", "use-two").rename(folder / "b.jsonl")
        members = i.ScopeSources("first", self.reg)
        rows = i.fenced(i.transcript_rows(0, members), members.quote, "first")
        self.assertEqual(sorted(r["question"] for r in rows), ["q-one", "q-two"])
        self.assertEqual(members.missing, set())

    def test_an_unreadable_source_is_partial_not_fatal(self):
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        locked = self.root / "locked"
        locked.mkdir()
        (locked / "inner").mkdir()
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o755)
        if os.access(locked, os.R_OK):
            self.skipTest("this user reads a mode-000 folder (root)")
        events = []
        with patch.object(i, "SOURCES", [locked, self.live]):
            i.guarded_collect(0, "first", True, events.append)
        self.assertTrue(events[-1].get("done"), events[-1])
        rows = [r for e in events for r in e.get("rows", [])]
        self.assertEqual([r["question"] for r in rows if r["channel"] == "ask"], ["own"])
        self.assertIn("unreadable transcript source", events[0]["missing"])
        self.assertNotIn(str(locked), json.dumps(events))
        self.assertTrue(own.exists())

    def test_a_member_inside_another_checkout_takes_none_of_its_folders(self):
        parent = self.projects / "parent"
        sub = parent / "sub"
        sub.mkdir(parents=True)
        self.git(parent, "init", "-q")
        self.git(parent, "commit", "--allow-empty", "-qm", "initial")
        self.reg["repos"].update({"parent": {}, "parent/sub": {}})
        self.reg["scopes"]["first"]["repos"] = ["parent/sub"]
        self.reg["scopes"]["second"]["repos"] = ["parent"]
        foreign = self.transcript(self.live / i.common.project_slug(parent), parent, "parent-q", "use-parent")
        # atlas files the member's sessions under the enclosing repo's name: that folder holds both, so it
        # cannot be placed, and says so
        self.transcript(self.archive / "parent", sub, "sub-archived", "use-sub")
        members = i.ScopeSources("first", self.reg)
        with self.deny_reads(foreign, self.archive / "parent/s.jsonl"):
            rows = i.transcript_rows(0, members)
        self.assertEqual(rows, [])
        self.assertEqual(members.missing, {"ambiguous transcript archive"})

    def test_a_linked_member_reads_the_archive_atlas_names(self):
        real = self.root / "vol/harbor-main"
        real.mkdir(parents=True)
        self.git(real, "init", "-q")
        linked = self.projects / "mill"
        linked.symlink_to(real, target_is_directory=True)
        self.reg["repos"] = {"mill": {}, "two/harbor": {}}
        self.reg["scopes"]["first"]["repos"] = ["mill"]
        self.transcript(self.archive / "harbor-main", linked, "archived-q", "use-arch")
        members = i.ScopeSources("first", self.reg)
        rows = i.fenced(i.transcript_rows(0, members), members.quote, "first")
        self.assertEqual([r["question"] for r in rows], ["archived-q"])
        self.assertEqual(members.missing, set())

    def test_a_session_started_in_a_member_subfolder_is_read(self):
        docs = self.member / "docs"
        docs.mkdir()
        self.transcript(self.live / i.common.project_slug(docs), docs, "sub-q", "use-sub")
        old = i.fenced(i.transcript_rows(0), i.common.gather_fence("first"), "first")
        members = i.ScopeSources("first", self.reg)
        rows = i.fenced(i.transcript_rows(0, members), members.quote, "first")
        self.assertEqual([r["question"] for r in rows], ["sub-q"])
        self.assertEqual(rows, old)
        self.assertEqual(members.missing, set())

    def test_an_answer_written_after_a_cd_into_a_confidential_scope_still_joins(self):
        self.confidential_other()
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        use, answer = own.read_text().splitlines()
        moved = json.loads(answer)
        moved["cwd"] = str(self.other)
        bash = json.dumps({"cwd": str(self.other), "toolUseResult": {"answers": {"x": "y"}}, "message": {
            "content": [{"type": "tool_result", "tool_use_id": "unrelated"}]}})
        own.write_text("\n".join((use, bash, json.dumps(moved))) + "\n")
        old = i.fenced(i.transcript_rows(0), i.common.gather_fence("first"), "first")
        members = i.ScopeSources("first", self.reg)
        rows = i.fenced(i.transcript_rows(0, members), members.quote, "first")
        self.assertEqual([(r["question"], r["kind"]) for r in rows], [("own", "recommended")])
        self.assertEqual(rows, old)

    def test_a_slug_alike_twins_worktree_folder_is_omitted_and_said(self):
        twin = self.projects / "one-harbor"
        twin.mkdir()
        self.reg["repos"]["one-harbor"] = {}
        folder = self.live / (i.common.project_slug(twin) + "--claude-worktrees-t")
        foreign = self.transcript(folder, twin, "twin-worktree-q", "use-twin")
        members = i.ScopeSources("first", self.reg)
        with self.deny_reads(foreign):
            self.assertEqual(i.transcript_rows(0, members), [])
        self.assertEqual(members.missing, {"ambiguous transcript folder"})

    def test_a_shared_record_under_a_members_scratch_slug_is_kept(self):
        scratch = self.root / "tmp/claude-501" / i.common.project_slug(self.member) / "sess/work"
        (self.attention / "2026-12.jsonl").write_text(json.dumps(
            {"ts": self.now, "cwd": str(scratch), "event": "PermissionRequest", "tool": "Bash", "session": "s1"}) + "\n")
        old = i.fenced(i.attention_rows(0), i.common.gather_fence("first"), "first")
        events = []
        i.collect(0, "first", True, events.append)
        scoped = [r for e in events for r in e.get("rows", []) if r["channel"] == "permission"]
        self.assertEqual(scoped, old)
        self.assertEqual(len(old), 1)

    def test_a_non_object_line_naming_two_cwds_is_skipped(self):
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        use, answer = own.read_text().splitlines()
        odd = json.dumps([{"cwd": str(self.member)}, {"cwd": str(self.member)}])
        cwdless = json.loads(answer)
        own.write_text("\n".join((use, odd, json.dumps(cwdless))) + "\n")
        events = []
        i.guarded_collect(0, "first", True, events.append)
        self.assertTrue(events[-1].get("done"), events[-1])

    # The landing's review (2026-12-21): one case per confirmed finding.

    def test_a_nested_cwd_never_moves_the_session(self):
        # an event line with no cwd of its own, a tool's nested one naming a confidential repo
        self.confidential_other()
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        use, answer = own.read_text().splitlines()
        nested = json.loads(use.replace('"own"', '"nested-q"').replace("use-own", "use-nested"))
        del nested["cwd"]
        nested["meta"] = {"cwd": str(self.other)}
        reply = answer.replace('"own"', '"nested-q"').replace("use-own", "use-nested")
        own.write_text("\n".join((use, answer, json.dumps(nested), reply)) + "\n")
        rows = i.transcript_rows(0, i.ScopeSources("first", self.reg))
        self.assertEqual(sorted(r["question"] for r in rows), ["nested-q", "own"])

    def test_an_odd_pending_line_ends_no_run(self):
        # parsed only because an event line follows: deep JSON (RecursionError) and a non-string cwd
        own = self.transcript(self.live / i.common.project_slug(self.member), self.member)
        use, answer = own.read_text().splitlines()
        deep = '{"cwd": %s, "x": {"cwd": "y"}, "d": %s%s}' % (
            json.dumps(str(self.member)), "[" * 100000, "]" * 100000)
        listed = json.dumps({"cwd": [str(self.member)], "x": {"cwd": "y"}})
        for odd in (deep, listed):
            with self.subTest(odd=odd[:20]):
                own.write_text("\n".join((use, odd, answer)) + "\n")
                events = []
                i.guarded_collect(0, "first", True, events.append)
                self.assertTrue(events[-1].get("done"), events[-1])
                rows = [r for e in events for r in e.get("rows", []) if r.get("question") == "own"]
                self.assertTrue(rows)

    def test_a_worker_outlives_no_killed_parent(self):
        # the worker leaves the caller's group (setsid), so a SIGKILLed parent's own alarm must end it
        worker_path = self.root / "worker-pid"

        def stalled(since, scope, no_memo, emit):
            worker_path.write_text(str(os.getpid()))
            while True:
                signal.pause()
        with patch.object(i, "collect", stalled):
            parent = os.fork()
            if parent == 0:
                try:
                    i.bounded_collect(0, None, True, 2)
                finally:
                    os._exit(0)
        waited = time.monotonic() + 5
        while not worker_path.exists() and time.monotonic() < waited:
            time.sleep(0.05)
        os.kill(parent, signal.SIGKILL)
        os.waitpid(parent, 0)
        worker = int(worker_path.read_text())

        def state():
            return subprocess.run(["ps", "-o", "stat=", "-p", str(worker)],
                                  capture_output=True, text=True).stdout.strip()
        self.assertTrue(state() and not state().startswith("Z"), "the worker died with its parent")
        waited = time.monotonic() + 10
        while state() and not state().startswith("Z") and time.monotonic() < waited:
            time.sleep(0.1)
        left = state()
        if left and not left.startswith("Z"):
            os.kill(worker, signal.SIGKILL)
        self.assertTrue(not left or left.startswith("Z"), left)

if __name__ == "__main__":
    unittest.main()
