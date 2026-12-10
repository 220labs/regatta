"""Linux sign-in seam, forced on every host; no real vendor, keychain or login."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import fence


class SigninTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="agy-signin-test.")
        self.addCleanup(self.tmp.cleanup)
        # realpath: Credential.in_box resolves the box, and a Mac TMPDIR is a link (/var → /private/var)
        self.root = Path(os.path.realpath(self.tmp.name))
        self.seat = self.root / "seat"
        self.seat.mkdir()
        email = "acct@example.invalid"
        self.secret = json.dumps(dict(auth_method="oauth", id_token_email=email, token="fake")).encode()
        self.platform = patch.object(fence, "sys", SimpleNamespace(platform="linux", executable=sys.executable,
                                                                 stderr=sys.stderr))
        self.platform.start(); self.addCleanup(self.platform.stop)
        self.env = patch.dict(os.environ, HOME=str(self.seat), GEMINI_CLI_HOME=str(self.root / "ignored"))
        self.env.start(); self.addCleanup(self.env.stop)
        self.path = Path(fence.builder_signin_put(str(self.seat), self.secret))

    def test_copy_and_cleanup(self):
        self.assertEqual(self.path, self.seat / ".gemini/antigravity-cli/antigravity-oauth-token")
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.parent.stat().st_mode & 0o777, 0o700)
        with patch.object(fence.subprocess, "run", side_effect=AssertionError("no Linux keychain calls")):
            self.assertEqual(fence.builder_signin_read(str(self.seat)), self.secret)
            box = self.root / "box"
            env, ro, cred = fence._home_agy(str(box))
            token = Path(env["HOME"]) / ".gemini/antigravity-cli/antigravity-oauth-token"
            self.assertEqual(token.read_bytes(), self.secret)
            self.assertEqual(token.stat().st_mode & 0o777, 0o600)
            self.assertIn(str(token), ro)
            self.assertIsNone(cred.keychain)
            found = fence.Credential.in_box("agy", str(box))
            self.assertIsNone(found.keychain)
            self.assertEqual(found.files, [str(token)])
            self.assertTrue(found.withdraw()["ok"])
            self.assertFalse(token.exists())
            fence.drop_box(str(box))
            self.assertFalse(box.exists())
            self.assertEqual(self.path.read_bytes(), self.secret)

    def test_picked_row_is_copied_instead_of_native_login(self):
        picked = self.root / "other" / ".gemini"
        picked.mkdir(parents=True)
        email = "other" + "@example.invalid"
        data = json.dumps(dict(auth_method="oauth", id_token_email=email, token="other")).encode()
        fence.login_road.write("antigravity", picked, data.decode(), 1796500000)
        box = self.root / "picked-box"
        env, ro, cred = fence._home_agy(str(box), source_home=str(picked))
        copied = Path(env["HOME"]) / ".gemini/antigravity-cli/antigravity-oauth-token"
        self.assertEqual(json.loads(copied.read_bytes()), json.loads(data))
        self.assertNotEqual(copied.read_bytes(), self.secret)
        self.assertIn(str(copied), ro)
        self.assertTrue(cred.withdraw()["ok"])
        self.assertFalse(copied.exists())
        self.assertEqual(json.loads(fence.login_road.signin_path("antigravity", picked).read_bytes()), json.loads(data))
        self.assertEqual(self.path.read_bytes(), self.secret)
        fence.drop_box(str(box))

    def test_codex_box_uses_picked_per_host_home(self):
        picked = self.root / "codex-seat"
        picked.mkdir()
        (picked / "auth.json").write_text('{"tokens":{"access_token":"fake"}}')
        box = self.root / "codex-box"
        env, ro, cred = fence._home_codex(str(box), source_home=str(picked))
        copied = Path(env["CODEX_HOME"]) / "auth.json"
        self.assertEqual(copied.read_bytes(), (picked / "auth.json").read_bytes())
        self.assertIn(str(copied), ro)
        self.assertTrue(cred.withdraw()["ok"])
        self.assertTrue((picked / "auth.json").is_file())
        fence.drop_box(str(box))

    def test_refuse_unsafe_sources(self):
        uid = os.getuid()
        with patch.object(fence.os, "getuid", return_value=uid + 1):
            with self.assertRaises(fence.FenceError):
                fence.builder_signin_read(str(self.seat))
        for mode in (0o644, 0o666):
            self.path.chmod(mode)
            with self.assertRaises(fence.FenceError):
                fence.builder_signin_read(str(self.seat))
        self.path.chmod(0o600)
        self.path.parent.chmod(0o755)
        with self.assertRaises(fence.FenceError):
            fence.builder_signin_read(str(self.seat))
        self.path.parent.chmod(0o700)
        self.path.unlink()
        other = self.root / "other"
        other.write_bytes(self.secret); other.chmod(0o600)
        self.path.symlink_to(other)
        with self.assertRaises(fence.FenceError):
            fence.builder_signin_read(str(self.seat))
        self.path.unlink(); os.link(other, self.path)
        with self.assertRaises(fence.FenceError):
            fence.builder_signin_read(str(self.seat))

    def test_replacement_never_writes_through_a_link(self):
        target = self.root / "target"
        target.write_text("kept")
        self.path.unlink(); self.path.symlink_to(target)
        fence.builder_signin_put(str(self.seat), self.secret)
        self.assertEqual(target.read_text(), "kept")
        self.assertFalse(self.path.is_symlink())

    def test_malformed_or_missing_never_falls_back_to_keychain(self):
        for data in (b"{}", b"not json", b"[]", b"x" * 65537):
            self.path.write_bytes(data)
            with self.assertRaises(fence.FenceError):
                fence.agy_secret()
        self.path.unlink()
        with self.assertRaises(fence.FenceError):
            fence.agy_secret()

    def test_directory_link_refused_for_read_and_write(self):
        cli = self.path.parent
        moved = cli.with_name("moved")
        cli.rename(moved); cli.symlink_to(moved, target_is_directory=True)
        for call in (lambda: fence.builder_signin_read(str(self.seat)),
                     lambda: fence.builder_signin_put(str(self.seat), self.secret)):
            with self.assertRaises(fence.FenceError):
                call()


if __name__ == "__main__":
    unittest.main()
