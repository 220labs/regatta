"""Offline coverage and generated-file ownership regressions for ci-provider."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

MOD = Path(__file__).resolve().parents[1]


class CiLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="ci-line-")
        cls.T = Path(cls.scratch.name)
        cls.environment = patch.dict(os.environ, {
            "HOME": str(cls.T / "client"), "REGATTA_CONFIG": str(cls.T / "config"),
            "GIT_CONFIG_GLOBAL": str(cls.T / "gitconfig"), "GIT_CONFIG_NOSYSTEM": "1",
        })
        cls.environment.start()
        sys.path.insert(0, str(MOD.parent / "regatta/tests"))
        import own_config
        own_config.own(str(cls.T), "test_ci_line.py")
        (cls.T / "client").mkdir()
        (cls.T / "config").mkdir()
        (cls.T / "gitconfig").write_text("[user]\nname = Test\nemail = t@t\n")
        loader = importlib.machinery.SourceFileLoader("ci_line_cases", str(MOD / "bin/ci-provider"))
        cls.cp = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.cp)
        loader = importlib.machinery.SourceFileLoader("ci_line_repos_cases", str(MOD / "bin/repos"))
        cls.repos = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.repos)

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.scratch.cleanup()

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(dir=self.T))
        self.line = self.repo / ".github/ci/line"
        self.line.parent.mkdir(parents=True)

    def body(self, command, contract=None):
        text = self.cp.ci_line_text(command, contract)
        return self.cp.ci_line_body(text) if text is not None else None

    def test_quoted_operators_never_cover_their_contents(self):
        for quote in ("'", '"'):
            command = "printf %s " + quote + "example && false && end" + quote
            result = subprocess.run(["bash", "-c", command], cwd=self.repo, capture_output=True)
            self.assertEqual(result.returncode, 0)
            self.assertIsNone(self.body(command, ["false"]))
            self.assertEqual(self.body(command + " && true", ["true", "false"]), ["true"])
        result = subprocess.run(["bash", "-c", "false"], cwd=self.repo)
        self.assertEqual(result.returncode, 1)

    def test_escaped_operators_and_concatenated_quotes_stay_in_the_word(self):
        for command in (r"echo example\ \&\&\ false\ \&\&\ end", 'echo ex"ample && false && end"'):
            self.assertIsNone(self.body(command, ["false"]))
            self.assertEqual(self.body(command, [command]), [command])

    def test_directory_changes_do_not_cover_root_checks(self):
        (self.repo / ".gitattributes").write_text("# fixture\n")
        target = self.repo / "modules/wharf/bin/ci-provider"
        target.parent.mkdir(parents=True)
        target.write_text("# fixture\n")
        for check in ("test ! -f .gitattributes", "test -f bin/ci-provider"):
            command = "cd modules/wharf && " + check
            self.assertEqual(subprocess.run(["bash", "-c", command], cwd=self.repo).returncode, 0)
            self.assertEqual(subprocess.run(["bash", "-c", check], cwd=self.repo).returncode, 1)
            self.assertIsNone(self.body(command, [check]))

    def test_unsupported_syntax_and_shell_state_decline_coverage(self):
        prefixes = ["cd sub", "c\\d sub", "'cd' sub", "pushd sub", "popd", "export FLAG=1",
                    "FLAG=1", "set -f", "shopt -s nullglob", "umask 077", "source setup.sh",
                    ". setup.sh", "eval true", "exec true", "command cd sub", "builtin cd sub", "jobs -x cd sub",
                    "read FLAG", "printf -v FLAG yes", "printf -vFLAG yes", "exit 0"]
        syntax = ['echo "$(true && false)"', "echo `true && false`", "echo ${FLAG}", "(true && false)",
                  "{ cd sub; }", "true || false", "true | false", "echo ok # && false",
                  "echo ok > output", "true; false", "true & false", "if true; then false; fi",
                  "echo 'unclosed", "true &&", "&& true", "echo $'a && false'"]
        for command in prefixes + syntax:
            with self.subTest(command=command):
                self.assertIsNone(self.body(command + " && sh check.sh", ["sh check.sh"]))

    def test_plain_chains_and_standard_guards_keep_exact_commands(self):
        guard = "{ [ ! -f c ] || bash c; }"
        parts = ["bash a.sh x", "python3 b.py", guard]
        self.assertEqual(self.body(" && ".join(parts), parts), parts)
        self.assertEqual(self.body("bash a.sh && make ci", ["bash a.sh"]), ["bash a.sh"])
        self.assertIsNone(self.body("sh check.sh\nsh mac.sh", ["sh check.sh"]))
        self.assertIsNone(self.body("{ [ ! -f c ] || cd sub; } && sh check.sh", ["sh check.sh"]))

    def switch(self, provider, command=None):
        with contextlib.redirect_stdout(io.StringIO()):
            self.cp.switch(str(self.repo), provider, command, False)
        return json.loads((self.repo / ".github/ci.json").read_text())

    def seed(self):
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh`\n')
        for args in (("init", "-q", "-b", "main"), ("add", "AGENTS.md"),
                     ("commit", "-qm", "fixture"), ("checkout", "-qb", "claude/ci-line-case")):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True)
        return self.switch("actions", "sh a.sh && sh b.sh")

    def test_creation_records_ownership_before_the_contract_changes(self):
        record = self.seed()
        self.assertEqual(record["ci_line"], self.line.read_text())
        self.assertEqual(self.cp.ci_line_body(record["ci_line"]), ["sh a.sh"])

    def test_contract_expansion_and_circleci_round_trip(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        record = self.switch("circleci", "sh b.sh")
        self.assertFalse(self.line.exists(), "CircleCI leaves no declaration of the tool's own behind")
        self.assertIsNone(record["ci_line"])
        record = self.switch("actions")
        self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh b.sh"])
        self.assertEqual(record["ci_line"], self.line.read_text())

    def test_contract_changes_on_actions_refresh_the_owned_file(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh b.sh`\n')
        record = self.switch("actions", "sh b.sh")
        self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh b.sh"])
        self.assertEqual(record["ci_line"], self.line.read_text())

    def test_share_planning_skip_preserves_ownership_for_later_narrowing(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        self.switch("actions", "sh a.sh && sh b.sh")
        original = self.line.read_text()
        share = self.line.parent / "share.sh"
        share.write_text("# fixture\n")
        record = self.switch("circleci", "sh a.sh && sh b.sh")
        self.assertEqual(self.line.read_text(), original)
        self.assertEqual(record["ci_line"], original)
        share.unlink()
        record = self.switch("actions", "sh a.sh")
        self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh a.sh"])
        self.assertEqual(record["ci_line"], self.line.read_text())

    def test_share_script_that_is_no_file_never_pauses_planning(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        share = self.line.parent / "share.sh"
        for make, drop in ((lambda: share.symlink_to("nowhere"), share.unlink), (share.mkdir, share.rmdir)):
            self.switch("actions", "sh a.sh && sh b.sh")
            make()
            self.switch("actions", "sh a.sh")
            self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh a.sh"])
            drop()

    def test_link_planning_skips_preserve_ownership(self):
        self.seed()
        original = self.line.read_text()
        for relative in (".github/ci/line", ".github/ci", ".github"):
            with self.subTest(path=relative):
                path = self.repo / relative
                kept = path.with_name("kept-" + path.name)
                path.rename(kept)
                path.symlink_to(kept.name)
                try:
                    record = self.switch("circleci", "sh b.sh")
                    self.assertEqual(self.line.read_text(), original)
                    self.assertEqual(record["ci_line"], original)
                finally:
                    path.unlink()
                    kept.rename(path)
                record = self.switch("actions", "sh a.sh")
                self.assertEqual(record["ci_line"], original)

    def test_skipped_planning_preserves_relinquished_ownership(self):
        self.seed()
        edited = self.line.read_text() + "# repo edit\n"
        self.line.write_text(edited)
        record = self.switch("actions", "sh a.sh")
        self.assertIsNone(record["ci_line"])
        share = self.line.parent / "share.sh"
        share.write_text("# fixture\n")
        record = self.switch("circleci", "sh a.sh")
        self.assertIsNone(record["ci_line"])
        share.unlink()
        record = self.switch("actions", "sh ci.sh")
        self.assertIsNone(record["ci_line"])
        self.assertEqual(self.line.read_text(), edited)

    def test_skipped_planning_retains_legacy_evidence_across_command_changes(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        record = self.switch("actions", "sh a.sh && sh b.sh")
        record.pop("ci_line")
        (self.repo / ".github/ci.json").write_text(json.dumps(record))
        original = self.line.read_text()
        share = self.line.parent / "share.sh"
        share.write_text("# fixture\n")
        for provider, command in (("actions", "sh a.sh"), ("circleci", "sh ci.sh")):
            record = self.switch(provider, command)
            self.assertEqual(self.line.read_text(), original)
            self.assertNotIn("ci_line", record)
        share.unlink()
        record = self.switch("actions", "sh a.sh")
        self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh a.sh"])
        self.assertEqual(record["ci_line"], self.line.read_text())

    def test_legacy_template_without_record_survives_skipped_narrowing(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        self.switch("actions", "sh a.sh && sh b.sh")
        (self.repo / ".github/ci.json").unlink()
        original = self.line.read_text()
        share = self.line.parent / "share.sh"
        share.write_text("# fixture\n")
        record = self.switch("actions", "sh a.sh")
        self.assertEqual(self.line.read_text(), original)
        self.assertNotIn("ci_line", record)
        share.unlink()
        record = self.switch("actions", "sh a.sh")
        self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh a.sh"])
        self.assertEqual(record["ci_line"], self.line.read_text())

    def test_first_legacy_mismatch_cannot_be_reclaimed_on_the_next_switch(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        self.switch("actions", "sh ci.sh")
        custom = self.cp.ci_line_text("sh b.sh")
        self.line.write_text(custom)
        (self.repo / ".github/ci.json").unlink()
        first = self.switch("actions", "sh b.sh")
        self.assertEqual(self.line.read_text(), custom)
        second = self.switch("actions", "sh ci.sh")
        self.assertTrue(self.line.exists(), "the first ownership mismatch must prevent later deletion")
        self.assertEqual(self.line.read_text(), custom)
        self.assertIsNone(first["ci_line"])
        self.assertIsNone(second["ci_line"])

    def test_custom_edits_end_the_ownership_record(self):
        self.seed()
        edited = self.line.read_text() + "# repo edit\n"
        self.line.write_text(edited)
        record = self.switch("circleci", "sh b.sh")
        self.assertEqual(self.line.read_text(), edited)
        self.assertIsNone(record["ci_line"])
        self.switch("actions")
        self.assertEqual(self.line.read_text(), edited)

    def test_circleci_edit_matching_legacy_rendering_keeps_the_file(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        self.switch("actions", "sh a.sh && sh b.sh")
        self.switch("circleci", "sh a.sh")
        edited = self.cp.ci_line_text("sh a.sh")
        self.line.write_text(edited)
        record = self.switch("actions", "sh ci.sh")
        self.assertEqual(self.line.read_text(), edited)
        self.assertIsNone(record["ci_line"])

    def test_contract_expansion_edit_cannot_reclaim_ownership(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        edited = self.cp.ci_line_text("sh a.sh && sh b.sh")
        self.line.write_text(edited)
        record = self.switch("actions", "bash ci.sh")
        self.assertEqual(self.line.read_text(), edited)
        self.assertIsNone(record["ci_line"])

    def test_relinquished_ownership_survives_subsequent_switches(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        self.switch("actions", "sh a.sh && sh b.sh")
        self.switch("circleci", "sh a.sh")
        edited = self.cp.ci_line_text("sh a.sh")
        self.line.write_text(edited)
        self.switch("actions", "sh a.sh")
        self.assertEqual(self.line.read_text(), edited)
        record = self.switch("actions", "sh ci.sh")
        self.assertEqual(self.line.read_text(), edited)
        self.assertIsNone(record["ci_line"])
        for provider, command in (("circleci", "sh a.sh"), ("circleci", "sh a.sh"),
                                  ("actions", "sh a.sh"), ("actions", "sh ci.sh")):
            with self.subTest(provider=provider, command=command):
                record = self.switch(provider, command)
                self.assertEqual(self.line.read_text(), edited)
                self.assertIsNone(record["ci_line"])
        self.line.unlink()
        record = self.switch("actions", "sh a.sh")
        self.assertEqual(record["ci_line"], self.line.read_text())
        self.assertEqual(self.cp.ci_line_body(record["ci_line"]), ["sh a.sh"])

    def test_present_invalid_snapshot_does_not_enable_legacy_inference(self):
        for snapshot in (None, [], False):
            with self.subTest(snapshot=snapshot):
                self.repo = Path(tempfile.mkdtemp(dir=self.T))
                self.line = self.repo / ".github/ci/line"
                self.line.parent.mkdir(parents=True)
                self.seed()
                edited = self.line.read_text()
                path = self.repo / ".github/ci.json"
                record = json.loads(path.read_text())
                record["ci_line"] = snapshot
                path.write_text(json.dumps(record))
                record = self.switch("actions", "sh ci.sh")
                self.assertEqual(self.line.read_text(), edited)
                self.assertIsNone(record["ci_line"])

    def test_absent_snapshot_still_allows_legacy_generated_files(self):
        record = self.seed()
        record.pop("ci_line")
        (self.repo / ".github/ci.json").write_text(json.dumps(record))
        record = self.switch("actions", "sh a.sh")
        self.assertEqual(record["ci_line"], self.line.read_text())

    def test_invalid_declaration_encoding_does_not_stop_repository_listing(self):
        self.seed()
        for raw in (b"# caf\xe9\nsh check.sh\n", b"sh check.sh\n# caf\xe9\n"):
            with self.subTest(raw=raw):
                self.line.write_bytes(raw)
                for args in (("add", "-A"), ("commit", "-qm", "declaration bytes"),
                             ("update-ref", "refs/remotes/origin/main", "HEAD")):
                    subprocess.run(["git", "-C", str(self.repo), *args], check=True)
                output = io.StringIO()
                entries = {self.repo.name: {}, "following": {}}
                with patch.object(self.repos, "PROJECTS", self.repo.parent), \
                        patch.object(self.repos, "load", return_value=entries), \
                        patch.object(self.repos.common, "host_name", return_value="buildbox"), \
                        patch.object(sys, "argv", ["repos"]), contextlib.redirect_stdout(output):
                    self.repos.main()
                text = output.getvalue()
                self.assertIn(".github/ci/line unreadable (not UTF-8)", text)
                self.assertGreater(text.index("following"), text.index(".github/ci/line unreadable"))
                self.assertEqual(self.line.read_bytes(), raw)
        share = self.line.parent / "share.sh"
        share.write_bytes(b"# caf\xe9\ntrue\n")
        for args in (("add", "-A"), ("commit", "-qm", "script bytes"),
                     ("update-ref", "refs/remotes/origin/main", "HEAD")):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True)
        self.assertEqual(self.repos.ci_line_gap(self.repo), "")   # a present script answers, whatever its bytes
        share.unlink()
        self.line.write_text("sh check.sh\n# caf\u00e9\n", encoding="utf-8")
        for args in (("add", "-A"), ("commit", "-qm", "UTF-8 declaration"),
                     ("update-ref", "refs/remotes/origin/main", "HEAD")):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True)
        self.assertEqual(self.repos.ci_line_gap(self.repo), "")

    def test_unfilled_template_is_filled_after_a_null_record(self):
        self.seed()
        for provider, command in (("circleci", "sh a.sh"), ("actions", "cd sub && sh a.sh")):
            with self.subTest(provider=provider):
                self.line.unlink(missing_ok=True)
                self.assertIsNone(self.switch(provider, command)["ci_line"])
                self.line.write_text(Path(self.cp.CI_LINE_TEMPLATE).read_text())
                record = self.switch("actions", "sh a.sh")
                self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh a.sh"])
                self.assertEqual(record["ci_line"], self.line.read_text())

    def test_unfilled_template_is_never_removed(self):
        self.seed()
        template = Path(self.cp.CI_LINE_TEMPLATE).read_text()
        noted = "# REPO NOTE: b.sh needs a mac\n" + template
        for text in (template, noted):
            for provider, command in (("actions", "cd sub && sh a.sh"), ("actions", "sh ci.sh"),
                                      ("circleci", "sh a.sh")):
                with self.subTest(noted=text is noted, provider=provider, command=command):
                    self.line.write_text(text)
                    self.switch(provider, command)
                    self.assertEqual(self.line.read_text(), text)
        self.switch("actions", "sh a.sh")
        self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh a.sh"])

    def test_placeholder_among_repo_notes_is_filled_in_place(self):
        self.seed()
        (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh`\n')
        self.line.write_bytes(b"# caf\xc3\xa9 note\r\n{{CI_COMMAND}}\r\n# after\r\n")
        record = self.switch("actions", "sh a.sh && sh b.sh")
        filled = b"# caf\xc3\xa9 note\r\nsh a.sh\r\nsh b.sh\r\n# after\r\n"
        self.assertEqual(self.line.read_bytes(), filled)
        self.assertIsNone(record["ci_line"])
        for provider, command in (("actions", "sh a.sh"), ("circleci", "sh a.sh"), ("actions", "sh ci.sh")):
            self.switch(provider, command)
            self.assertEqual(self.line.read_bytes(), filled)
        raw = b"# caf\xe9\n{{CI_COMMAND}}\n"
        self.line.write_bytes(raw)
        self.switch("actions", "sh a.sh")
        self.assertEqual(self.line.read_bytes(), raw)

    def test_command_added_to_ci_by_hand_and_dropped_is_said(self):
        for key in (True, False):
            with self.subTest(snapshot=key):
                self.setUp()
                self.seed()
                (self.repo / "AGENTS.md").write_text('- check: `sh a.sh && sh b.sh && sh c.sh`\n')
                self.switch("actions", "sh a.sh && sh b.sh")
                workflow = self.repo / ".github/workflows/check.yml"
                text = workflow.read_text()
                self.assertEqual(text.count("sh a.sh && sh b.sh"), 1)
                workflow.write_text(text.replace("sh a.sh && sh b.sh", "sh a.sh && sh b.sh && sh c.sh"))
                self.line.write_text(self.line.read_text() + "sh c.sh\n")
                edited = self.line.read_text()
                if not key:
                    path = self.repo / ".github/ci.json"
                    record = json.loads(path.read_text())
                    record.pop("ci_line")
                    path.write_text(json.dumps(record))
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.cp.switch(str(self.repo), "actions", "sh a.sh && sh b.sh", False)
                self.assertIn("lists `sh c.sh`, no longer named", output.getvalue())
                self.assertEqual(self.line.read_text(), edited)

    def test_listing_reads_the_trigger_forms_check_takes(self):
        reads = self.repos.runs_on_pull_request
        for text in ("on: pull_request\n", "on: 'pull_request'  # note\n", "on: [push, pull_request]\n",
                     '"on":\n  push:\n  pull_request:\n    branches: [main]\n'):
            self.assertTrue(reads(text), text)
        for text in ("on: {push: {branches: [pull_request]}}\n", "on:\n  - push\n  - pull_request\n",
                     "on:\n  pull_request\n", "on: pull_request_target\n", "on: push  # pull_request\n",
                     "on:\n  push:\n    pull_request:\n", "on:\n  push:\njobs:\n  pull_request:\n"):
            self.assertFalse(reads(text), text)

    def test_unfilled_template_declares_no_command_of_the_unfilled_contract(self):
        contract = (Path(self.cp.CODE_TEMPLATES) / "AGENTS.md").read_text()
        (self.repo / "AGENTS.md").write_text(contract)
        declared = self.cp.ci_line_body(Path(self.cp.CI_LINE_TEMPLATE).read_text())
        self.assertEqual(declared, [self.cp.CI_LINE_PLACEHOLDER])
        self.assertFalse(set(declared) & set(self.cp.agents_line_cmds(str(self.repo))))

    def test_paths_of_the_wrong_kind_never_half_apply_a_switch(self):
        self.seed()
        self.line.unlink()
        self.line.mkdir()
        self.assertEqual(self.switch("actions", "sh b.sh")["check"], "sh b.sh")
        self.assertTrue(self.line.is_dir())
        self.line.rmdir()
        self.line.parent.rmdir()
        self.line.parent.write_text("# a script\n")
        self.assertEqual(self.switch("actions", "sh a.sh")["check"], "sh a.sh")
        self.assertEqual(self.line.parent.read_text(), "# a script\n")

    def test_contract_of_another_encoding_still_switches(self):
        self.seed()
        (self.repo / "AGENTS.md").write_bytes(b"# caf\xe9\n- check: `sh b.sh`\n")
        self.switch("actions", "sh b.sh")
        self.assertEqual(self.cp.ci_line_body(self.line.read_text()), ["sh b.sh"])

    def test_unsupported_replacement_removes_both_declaration_and_ownership(self):
        self.seed()
        record = self.switch("actions", "cd sub && sh a.sh")
        self.assertFalse(self.line.exists())
        self.assertIsNone(record["ci_line"])


if __name__ == "__main__":
    unittest.main()
