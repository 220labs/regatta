"""skipperlib on a token login (`claude setup-token`): the env scrub, the token file's row, and a brief without
Remote Control. Its own file, not a case in test_helm.sh: a change to that 7,800-line suite has the code-quality gate
shellcheck it, which a CI runner killed (-9) twice at its size (the token-login landing, 2026-11-26)."""
import contextlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))

SANDBOX = tempfile.TemporaryDirectory(prefix="skipper-token-")
Path(SANDBOX.name, "regatta").mkdir()
Path(SANDBOX.name, "regatta/guarded").write_text("")
ENV = patch.dict(os.environ, {"REGATTA_CONFIG": SANDBOX.name, "HOME": SANDBOX.name,
                              "CLAUDE_REPOS_JSON": str(Path(SANDBOX.name) / "registry.json"),
                              "CLAUDE_CODE_OAUTH_TOKEN": "old"})
ENV.start()
for _k in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CONFIG_DIR"):
    os.environ.pop(_k, None)

import skipperlib as sl  # noqa: E402


class TokenLoginTests(unittest.TestCase):
    def test_scheduled_skipper_clears_inherited_launcher(self):
        for modern in (True, False):
            with self.subTest(modern=modern):
                self.skipper_child(modern)

    def skipper_child(self, modern):
        class ExecReached(BaseException):
            pass

        captured = {}

        def exec_child(binary, argv, env):
            captured.update(env)
            raise ExecReached()

        with patch.dict(os.environ, {"SESSIONPIPE_LAUNCHED_BY": "codex:old", "CODEX_THREAD_ID": "parent",
                                     "DISPATCH_LAUNCHED_BY": "codex:carried"}, clear=True), \
                (contextlib.nullcontext() if modern else patch.object(sl.helmlib._common(), "session_launch_env", None)), \
                patch.object(sl, "launch_dir", return_value=Path(SANDBOX.name)), \
                patch.object(sl, "starts", return_value=[{"event": "launched", "start": "start", "t": sl.clock()}]), \
                patch.object(sl, "launcher", return_value=None), \
                patch.object(sl, "scope_repos", return_value=("shop", ["shop"])), \
                patch.object(sl, "repo_path", return_value=Path(SANDBOX.name)), \
                patch.object(sl, "choose_login", return_value=("picked", {"SESSIONPIPE_LAUNCHED_BY": "codex:old"})), \
                patch.object(sl, "logged_in", return_value=True), \
                patch.object(sl, "ensure_trusted", return_value="trusted"), \
                patch.object(sl, "make_space", return_value=("page", "ready")), \
                patch.object(sl, "write_record"), patch.object(sl, "log_start"), \
                patch.object(sl.os, "chdir"), patch.object(sl.os, "execvpe", side_effect=exec_child):
            with self.assertRaises(ExecReached):
                sl.run_body("shop", "start", lambda line: None)
        self.assertNotIn("SESSIONPIPE_LAUNCHED_BY", captured)
        self.assertNotIn("DISPATCH_LAUNCHED_BY", captured)
        self.assertNotIn("CODEX_THREAD_ID", captured)
        self.assertEqual(captured["CLAUDE_UNATTENDED"], "skipper")

    def test_login_env_strips_an_inherited_token_and_keeps_a_picked_one(self):
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", sl.login_env({"CLAUDE_CONFIG_DIR": "/x/.claude-w"}))
        picked = sl.login_env({"CLAUDE_CONFIG_DIR": "/x/.claude-acct-t", "CLAUDE_CODE_OAUTH_TOKEN": "t-ok"})
        self.assertEqual(picked.get("CLAUDE_CODE_OAUTH_TOKEN"), "t-ok")
        default = sl.login_env({})
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", default)
        self.assertNotIn("CLAUDE_CONFIG_DIR", default)

    def test_row_env_reads_the_token_file_and_refuses_one_that_does_not_read(self):
        tf = os.path.join(SANDBOX.name, "row-env.oauth-token")
        Path(tf).write_text("t-file\n")
        row = {"env": {"CLAUDE_CONFIG_DIR": "/x/.claude-acct-t"}, "token_file": tf}
        self.assertEqual(sl.row_env(row).get("CLAUDE_CODE_OAUTH_TOKEN"), "t-file")
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", sl.row_env({"env": {"CLAUDE_CONFIG_DIR": "/x/.claude-w"}}))
        os.remove(tf)
        self.assertIsNone(sl.row_env(row), "a token row whose file does not read is refused")

    def test_a_token_skippers_brief_names_no_remote_control(self):
        self.assertIn("Remote Control", sl.brief("s"))
        self.assertNotIn("Remote Control and", sl.brief("s", rc=False))


if __name__ == "__main__":
    unittest.main()
