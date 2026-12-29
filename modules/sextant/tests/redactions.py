#!/usr/bin/env python3
"""Portable release/trial checks on invented notes; no audio, model or network."""
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


def load_redactions():
    path = Path(__file__).resolve().parents[1] / "bin" / "redactions"
    loader = importlib.machinery.SourceFileLoader("redactions_test", str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


class RedactionsTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        for name in ("cfg", "user", "archive", "notes"):
            (self.root / name).mkdir()
        config = self.root / "sparks.json"
        config.write_text(json.dumps({
            "notes": str(self.root / "notes"), "archive": str(self.root / "archive"),
            "split": "topics", "commit": False, "redact_approved": {"typesafe": "fixture"},
        }))
        env = patch.dict(os.environ, {"HOME": str(self.root / "user"),
                                     "REGATTA_CONFIG": str(self.root / "cfg"),
                                     "SPARKS_CONFIG": str(config),
                                     "PYTHONDONTWRITEBYTECODE": "1",
                                     "PATH": os.environ.get("PATH", os.defpath),
                                     **({"TZ": os.environ["TZ"]} if "TZ" in os.environ else {})}, clear=True)   # check.sh's midday
        env.start()
        self.addCleanup(env.stop)
        bytecode = patch("sys.dont_write_bytecode", True)
        bytecode.start()
        self.addCleanup(bytecode.stop)
        self.rd = load_redactions()
        self.runner = self.rd.load_runner(config)
        self.output = io.StringIO()
        capture = contextlib.redirect_stdout(self.output)
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def recording(self):
        """An audited note releases in place, without a shaping call."""
        note = self.root / "notes" / "2026-10-05-fixture.md"
        note.write_text("---\nredactions: pending\nstatus: kept\ntags: [test]\n---\n"
                        "# Fixture\n[redacted: secret · r7f3ak]\n")
        self.note = note
        self.original = "call " + "495" + "1234" + "567"
        side = self.root / "archive" / "fixture.m4a.redactions.json"
        side.write_text(json.dumps({
            "audio": "fixture.m4a", "released": [],
            "ids": {"r7f3ak": {"text": self.original, "category": "secret", "by": "audit"}},
            "notes": {note.name: self.runner.body_hash(note.read_text())},
        }))
        return self.rd.Rec(self.runner, side)

    def test_release_sets_flag_only_during_commit(self):
        for prior in (None, "0", "1"):
            with self.subTest(prior=prior):
                rec = self.recording()
                if prior is None:
                    os.environ.pop("REDACTIONS_RELEASE", None)
                else:
                    os.environ["REDACTIONS_RELEASE"] = prior

                def commit(files, message, status=None):
                    self.assertEqual(os.environ.get("REDACTIONS_RELEASE"), "1")
                    self.assertEqual(files, [self.note])
                    self.assertIn(self.original, self.note.read_text())
                    self.assertEqual(json.loads(rec.path.read_text())["released"], ["r7f3ak"])
                    return ["committed"]

                with patch.object(self.runner, "commit_publish", side_effect=commit) as publish:
                    self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 0)
                publish.assert_called_once()
                self.assertEqual(os.environ.get("REDACTIONS_RELEASE"), prior)
                text = self.note.read_text()
                self.assertIn("redactions: reviewed", text)
                self.assertIn("status: kept\ntags: [test]", text)
                self.assertNotIn(self.original, self.output.getvalue())

    def test_release_whose_commit_fails_exits_1_and_a_rerun_retries_it(self):
        rec = self.recording()
        calls = []

        def commit(files, message, status=None):
            calls.append(list(files))
            self.assertEqual(os.environ.get("REDACTIONS_RELEASE"), "1")
            status["committed"] = len(calls) > 1   # the first commit refused, the retry lands
            return ["  vault commit: fixture"]

        err = io.StringIO()
        with patch.object(self.runner, "commit_publish", side_effect=commit), contextlib.redirect_stderr(err):
            self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 1)
            self.assertIn("did not land", err.getvalue())
            self.assertIn("re-run", err.getvalue())
            self.assertNotIn(self.original, err.getvalue())
            # the id is released now; a re-run restores nothing and commits the notes again
            again = self.rd.Rec(self.runner, rec.path)
            self.assertEqual(self.rd.cmd_release([again], ["r7f3ak"], False, False), 0)
        self.assertEqual(calls, [[self.note], [self.note]])
        self.assertNotIn("REDACTIONS_RELEASE", os.environ)
        self.assertEqual(self.note.read_text().count(self.original), 1)

    def failed_release(self, rec=None, ids=("r7f3ak",)):
        rec = rec or self.recording()
        with patch.object(self.runner, "commit_publish",
                          side_effect=lambda f, m, status=None: status.update(committed=False) or []), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.rd.cmd_release([rec], list(ids), False, False), 1)
        return self.rd.Rec(self.runner, rec.path)

    def git_notes(self):
        """The notes folder as a git repo holding the fixture note at HEAD."""
        def git(*args):
            return subprocess.run(["git", "-C", str(self.root / "notes"), "-c", "user.name=t",
                                   "-c", "user.email=t" + "@example.invalid", *args],
                                  check=True, capture_output=True, text=True, timeout=30)
        git("init", "-q", "-b", "main")
        git("add", "-A")
        git("commit", "-qm", "base")
        return git

    def test_retry_refuses_a_note_edited_since_the_release(self):
        # the body, `## Your notes` and the front matter alike: body_hash covers only the first
        phone = "ring +7 916 " + "123-45-67"
        mail = "contact: someone" + "@example.invalid"
        for where, edit in (("body", lambda t: t.replace("# Fixture\n", "# Fixture\na line typed later\n")),
                            ("your notes", lambda t: t + "\n## Your notes\n\n" + phone + "\n"),
                            ("front matter", lambda t: t.replace("status: kept\n", "status: kept\n" + mail + "\n"))):
            with self.subTest(where=where):
                again = self.failed_release()
                self.note.write_text(edit(self.note.read_text()))
                with patch.object(self.runner, "commit_publish") as publish:
                    with self.assertRaisesRegex(self.rd.Refused, "undo it so the note holds the release's text"):
                        self.rd.cmd_release([again], ["r7f3ak"], False, False)
                publish.assert_not_called()

    def test_forced_retry_of_an_edited_note_commits_without_the_exemption(self):
        again = self.failed_release()
        self.note.write_text(self.note.read_text() + "\n## Your notes\n\nring +7 916 " + "123-45-67\n")
        flags = []

        def commit(files, message, status=None):
            flags.append(os.environ.get("REDACTIONS_RELEASE"))
            status["committed"] = True
            return []

        with patch.object(self.runner, "commit_publish", side_effect=commit):
            self.assertEqual(self.rd.cmd_release([again], ["r7f3ak"], True, False), 0)
        self.assertEqual(flags, [None])   # the hook judges the whole note
        self.assertEqual(json.loads(again.path.read_text())["release_sha"], {})

    def two_notes(self):
        """The fixture plus a second note hiding an e-mail under q2w3er, one id per note."""
        rec = self.recording()
        self.second = self.root / "notes" / "2026-10-05-second.md"
        self.second.write_text("---\nredactions: pending\n---\n# Second\n[redacted: secret · q2w3er]\n")
        data = json.loads(rec.path.read_text())
        data["ids"]["q2w3er"] = {"text": "mail " + "someone" + "@example.invalid", "category": "secret",
                                 "by": "audit"}
        data["notes"][self.second.name] = self.runner.body_hash(self.second.read_text())
        rec.path.write_text(json.dumps(data))
        return self.rd.Rec(self.runner, rec.path)

    def recorder(self, calls, landed=True):
        def commit(files, message, status=None):
            calls.append(([p.name for p in files], os.environ.get("REDACTIONS_RELEASE")))
            status["committed"] = landed
            return []
        return commit

    def test_a_later_release_settles_an_earlier_one_still_owed(self):
        # the first release's commit fails, the second release of the same recording commits the first's
        # note before its own, and a re-run of the first then owes nothing
        rec = self.two_notes()
        second = self.second
        again = self.failed_release(rec)
        self.assertEqual(list(again.data["release_sha"]), [self.note.name])
        calls = []
        commit = self.recorder(calls)

        with patch.object(self.runner, "commit_publish", side_effect=commit):
            self.assertEqual(self.rd.cmd_release([again], ["q2w3er"], False, False), 0)
            self.assertEqual(json.loads(rec.path.read_text())["release_sha"], {})
            third = self.rd.Rec(self.runner, rec.path)
            self.assertEqual(self.rd.cmd_release([third], ["r7f3ak"], False, False), 0)
        self.assertEqual(calls, [([self.note.name], "1"), ([second.name], "1")])

    def test_forced_retry_keeps_the_exemption_for_an_untouched_note(self):
        rec = self.two_notes()
        again = self.failed_release(rec, ids=("r7f3ak", "q2w3er"))
        self.note.write_text(self.note.read_text().replace("status: kept", "status: dropped"))
        calls = []
        with patch.object(self.runner, "commit_publish", side_effect=self.recorder(calls)):
            self.assertEqual(self.rd.cmd_release([again], ["r7f3ak"], True, False), 0)
        self.assertEqual(calls, [([self.second.name], "1"), ([self.note.name], None)])

    def test_done_lands_a_release_still_owed_before_its_stamp(self):
        rec = self.two_notes()
        again = self.failed_release(rec)
        calls = []
        with patch.object(self.runner, "commit_publish", side_effect=self.recorder(calls)):
            self.assertEqual(self.rd.cmd_done([again], ["fixture.m4a"], False), 0)
        self.assertEqual(calls[0], ([self.note.name], "1"))
        self.assertEqual(calls[1][1], None)
        self.assertEqual(json.loads(rec.path.read_text())["release_sha"], {})
        calls.clear()   # a stamp whose commit fails says so and exits 1
        with patch.object(self.runner, "commit_publish", side_effect=self.recorder(calls, landed=False)), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.rd.cmd_done([self.rd.Rec(self.runner, rec.path)], ["fixture.m4a"], False), 1)
        self.assertIn("did not land", err.getvalue())

    def test_a_release_whose_bytes_landed_owes_nothing_after_an_edit(self):
        rec = self.two_notes()
        again = self.failed_release(rec)
        self.git_notes()   # the session-end sweep committed the released note
        self.note.write_text(self.note.read_text().replace("status: kept", "status: dropped"))
        calls = []
        with patch.object(self.runner, "commit_publish", side_effect=self.recorder(calls)):
            self.assertEqual(self.rd.cmd_release([again], ["q2w3er"], False, False), 0)
        self.assertEqual(calls, [([self.second.name], "1")])

    def test_an_owner_line_under_your_notes_is_committed_without_the_exemption(self):
        rec = self.recording()
        self.note.write_text(self.note.read_text() + "\n## Your notes\n\nring +7 916 " + "123-45-67\n")
        calls = []
        with patch.object(self.runner, "commit_publish", side_effect=self.recorder(calls)):
            self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 0)
        self.assertEqual(calls, [([self.note.name], None)])

    def test_knowledge_commit_exit_2_is_no_commit_owed(self):
        rec = self.recording()
        self.git_notes()
        stub = self.root / "kc"
        stub.write_text("#!/bin/sh\necho 'knowledge-commit: usage' >&2\nexit 2\n")
        stub.chmod(0o755)
        self.runner.CFG["commit"] = True
        self.runner.KNOWLEDGE_COMMIT = str(stub)
        status = {}
        self.runner.commit_publish([self.note], "m", status)
        self.assertIsNone(status["committed"])
        self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 0)

    def test_list_inside_a_session_never_prints_the_audio_name(self):
        rec = self.recording()
        data = json.loads(rec.path.read_text())
        data["audio"] = "Home Street 12.m4a"
        rec.path.write_text(json.dumps(data))
        rec = self.rd.Rec(self.runner, rec.path)
        self.runner.IN = None
        with patch.dict(os.environ, {"WEEKLY_RUN": "sextant"}):
            self.assertEqual(self.rd.cmd_list([self.runner], [rec]), 0)
        self.assertNotIn("Home Street", self.output.getvalue())
        self.assertIn("audited  1 note(s), 1 pending", self.output.getvalue())

    def test_a_landed_release_owes_nothing_after_a_later_edit(self):
        rec = self.recording()
        with patch.object(self.runner, "commit_publish",
                          side_effect=lambda f, m, status=None: status.update(committed=True) or []):
            self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 0)
        self.note.write_text(self.note.read_text().replace("status: kept", "status: dropped"))
        with patch.object(self.runner, "commit_publish") as publish:
            self.assertEqual(self.rd.cmd_release([self.rd.Rec(self.runner, rec.path)], ["r7f3ak"], False, False), 0)
        publish.assert_not_called()

    def test_retry_skips_a_note_already_at_head(self):
        again = self.failed_release()
        git = self.git_notes()   # the owner committed the released note by other means
        self.assertIn(self.original, git("show", f"HEAD:{self.note.name}").stdout)
        with patch.object(self.runner, "commit_publish") as publish:
            self.assertEqual(self.rd.cmd_release([again], ["r7f3ak"], False, False), 0)
        publish.assert_not_called()
        self.assertEqual(json.loads(again.path.read_text())["release_sha"], {})

    def test_retry_of_a_sidecar_without_the_record_compares_with_head(self):
        rec = self.recording()
        git = self.git_notes()
        data = json.loads(rec.path.read_text())
        data["released"] = ["r7f3ak"]
        rec.path.write_text(json.dumps(data))
        with patch.object(self.runner, "commit_publish") as publish:   # notes at HEAD: nothing owed
            self.assertEqual(self.rd.cmd_release([self.rd.Rec(self.runner, rec.path)], ["r7f3ak"], False, False), 0)
        publish.assert_not_called()
        self.assertEqual(json.loads(rec.path.read_text())["release_sha"], {})
        rec.path.write_text(json.dumps(data))   # the record dropped again
        self.note.write_text(self.note.read_text() + "a line typed later\n")
        with patch.object(self.runner, "commit_publish") as publish:
            with self.assertRaisesRegex(self.rd.Refused, "predates the record"):
                self.rd.cmd_release([self.rd.Rec(self.runner, rec.path)], ["r7f3ak"], False, False)
        publish.assert_not_called()
        self.assertTrue(git("status", "--porcelain").stdout)

    def test_release_with_notes_outside_git_exits_0(self):
        # commit on (sparks' default), but no repo holds the notes: nothing a re-run could change
        rec = self.recording()
        self.runner.CFG["commit"] = True
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 0)
        self.assertNotIn("re-run", err.getvalue())
        self.assertIn("uncommitted", self.output.getvalue())

    def test_empty_git_ancestor_is_no_vault(self):
        marker = self.root / ".git"
        marker.mkdir()
        note = self.root / "notes" / "fixture.md"
        note.touch()
        self.assertIsNone(self.runner.vault_name(note))

    def test_failing_git_leaves_the_commit_owed(self):
        rec = self.recording()
        self.git_notes()
        broken = self.root / "failing"
        broken.write_text("#!/bin/sh\nexit 69\n")
        broken.chmod(0o755)
        with patch.object(self.runner, "git", return_value=subprocess.CompletedProcess([], 69, "", "")), \
                patch.object(self.runner, "KNOWLEDGE_COMMIT", str(broken)), \
                patch.dict(self.runner.CFG, {"commit": True}), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.runner.vault_name(self.note), "notes")
            self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 1)
        self.assertIn(self.note.name, json.loads(rec.path.read_text())["release_sha"])

    def test_release_with_commit_off_exits_0(self):
        rec = self.recording()
        with patch.object(self.runner, "commit_publish",
                          side_effect=lambda f, m, status=None: status.update(committed=None) or []):
            self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 0)

    def test_release_restores_flag_when_commit_raises(self):
        rec = self.recording()
        os.environ["REDACTIONS_RELEASE"] = "0"
        with patch.object(self.runner, "commit_publish", side_effect=RuntimeError("fixture")):
            with self.assertRaisesRegex(RuntimeError, "fixture"):
                self.rd.cmd_release([rec], ["r7f3ak"], False, False)
        self.assertEqual(os.environ.get("REDACTIONS_RELEASE"), "0")

    def test_dry_release_does_not_commit_or_set_flag(self):
        rec = self.recording()
        before = self.note.read_bytes(), rec.path.read_bytes()
        with patch.object(self.runner, "commit_publish") as publish:
            self.rd.cmd_release([rec], ["r7f3ak"], False, True)
        publish.assert_not_called()
        self.assertNotIn("REDACTIONS_RELEASE", os.environ)
        self.assertEqual(before, (self.note.read_bytes(), rec.path.read_bytes()))

    def test_release_preserves_unrelated_staged_secret(self):
        # Exercise modules/atlas/bin/knowledge-commit with the real
        # modules/wharf/templates/code/git-hooks/pre-commit-knowledge.
        modules = Path(__file__).resolve().parents[2]
        kc = modules / "atlas" / "bin" / "knowledge-commit"
        hook = modules / "wharf" / "templates" / "code" / "git-hooks" / "pre-commit-knowledge"
        if not kc.is_file() or not hook.is_file():
            self.skipTest("atlas and wharf are required for the release commit integration")
        rec = self.recording()
        repo = self.root / "notes"
        (repo / "ideas").mkdir()
        self.note = self.note.rename(repo / "ideas" / self.note.name)
        self.runner.OUT = repo / "ideas"

        def git(*args, check=True):
            return subprocess.run(["git", "-C", str(repo), *args], check=check,
                                  capture_output=True, text=True, timeout=30)

        git("init", "-q", "-b", "main")
        git("config", "user.name", "t")
        git("config", "user.email", "t" + "@example.invalid")
        (repo / ".claude").mkdir()
        (repo / ".claude" / "workflow.json").write_text(json.dumps({"in_place": ["ideas/"]}))
        other = repo / "ideas" / "2026-10-05-unrelated.md"
        before = "---\nredactions: pending\n---\n# Unrelated\nBenign.\n"
        other.write_text(before)
        git("add", ".claude", "ideas")
        git("commit", "-qm", "base")
        (repo / ".git" / "hooks" / "pre-commit").symlink_to(hook)
        other.write_text(before + "contact someone" + "@example.invalid\n")
        git("add", "ideas/2026-10-05-unrelated.md")
        staged = git("show", ":ideas/2026-10-05-unrelated.md").stdout
        other.write_text(staged + "Unstaged edit.\n")
        self.assertEqual(git("commit", "-qm", "unrelated", check=False).returncode, 1)
        cfg = self.root / "cfg" / "atlas"
        cfg.mkdir()
        (cfg / "vault").write_text(f"notes\n{repo}\n")
        os.environ["KNOWLEDGE_NO_PUSH"] = "1"
        self.runner.CFG["commit"] = True
        self.runner.KNOWLEDGE_COMMIT = str(kc)
        self.assertEqual(self.rd.cmd_release([rec], ["r7f3ak"], False, False), 0)
        self.assertEqual(git("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout,
                         "ideas/2026-10-05-fixture.md\n")
        self.assertIn(self.original, git("show", "HEAD:ideas/2026-10-05-fixture.md").stdout)
        self.assertEqual(git("show", "HEAD:ideas/2026-10-05-unrelated.md").stdout, before)
        self.assertEqual(git("show", ":ideas/2026-10-05-unrelated.md").stdout, staged)
        self.assertEqual(other.read_text(), staged + "Unstaged edit.\n")
        self.assertEqual(git("commit", "-qm", "still-unrelated", check=False).returncode, 1)
        with patch.dict(os.environ, {"REDACTIONS_RELEASE": "1"}):
            result = subprocess.run([str(kc), "notes", "-m", "missing-paths"],
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(git("show", ":ideas/2026-10-05-unrelated.md").stdout, staged)
        # a release whose notes already match HEAD, beside the unrelated staged change: nothing to commit
        with patch.dict(os.environ, {"REDACTIONS_RELEASE": "1"}):
            again = subprocess.run([str(kc), "notes", "-m", "again", str(self.note)],
                                   capture_output=True, text=True, timeout=30)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("nothing to commit", again.stdout)
        self.assertEqual(git("show", ":ideas/2026-10-05-unrelated.md").stdout, staged)

    def test_weekly_sextant_refuses_non_list_verbs_after_parsing_options(self):
        with patch.dict(os.environ, {"WEEKLY_RUN": "sextant"}):
            for verb in ("show", "release", "done", "audit", "trial"):
                for args in ([verb, "--config", "missing", "fixture"],
                             ["--config", "missing", verb, "fixture"],
                             ["--dry-run", "--config", "missing", "--force", verb, "fixture"]):
                    with self.subTest(args=args), patch.object(self.rd, "runners") as runners:
                        with contextlib.redirect_stderr(io.StringIO()):
                            self.assertEqual(self.rd.main(args), 1)
                        runners.assert_not_called()
            with patch.object(self.rd, "runners", return_value=[]) as runners:
                self.assertEqual(self.rd.main(["--config", "missing", "list"]), 0)
            runners.assert_called_once_with(["missing"])

    def test_trial_dry_run_prints_key_and_never_classifies(self):
        transcript = "A harmless idea.\nAnother sentence.\n"
        path = self.root / "archive" / "private-place.m4a.txt"
        path.write_text(transcript)
        key = hashlib.sha256(" ".join(transcript.split()).encode()).hexdigest()[:8]
        with patch.object(self.runner, "redact") as classify:
            self.assertEqual(self.rd.cmd_trial([self.runner], [str(path)], False, True), 0)
        classify.assert_not_called()
        self.assertEqual(self.output.getvalue(),
                         f"would classify {key}: 2 sentence(s), 0 regex hit(s)\n")
        self.assertEqual(list(path.parent.iterdir()), [path])
        self.assertEqual(list((self.root / "notes").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
