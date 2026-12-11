#!/usr/bin/env python3
"""Custody failures, scope grants and concurrent token operations, with no sockets."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import threading
import time
import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

MOD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MOD / "lib"))
SPEC = importlib.util.spec_from_file_location("gmail_security_lib", MOD / "lib/gmaillib.py")
assert SPEC and SPEC.loader
gmail = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gmail)
ROOT = Path(sys.argv.pop(1))
sys.path.insert(0, str(MOD.parent / "regatta/tests"))
import own_config  # noqa: E402

own_config.own(ROOT, "modules/gmail-rig/tests/check.sh")


class Callback:
    """The already-verified callback, avoiding a socket in token-lifecycle cases."""

    def __init__(self, port: int, state: str) -> None:
        self.server_address = ("127.0.0.1", 12345)
        self.result = ("code", None)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None


class TokenSecurity(unittest.TestCase):
    def setUp(self) -> None:
        base = ROOT / self.id().rsplit(".", maxsplit=1)[-1]
        base.mkdir(mode=0o700)
        cfg, state = base / "cfg", base / "state"
        cfg.mkdir(mode=0o700)
        state.mkdir(mode=0o700)
        self.paths = dict(client_path=cfg / "client.json", token_path=state / "token.json",
                          lock_path=state / "token.lock", stop_cfg=cfg, stop_st=state,
                          anchor=None, rel_client=None, rel_token=None, rel_lock=None, salt=b"x" * 32)
        self.acct = dict(id="acct-a", address="acct-a" + "@" + "example.com")
        self.caller = SimpleNamespace(reg={})
        self.comms = SimpleNamespace(common=SimpleNamespace(host_name=lambda: "host-a"),
                                     _addr_key=lambda value: value.casefold(), scrub_pii=lambda text: text,
                                     is_conf=lambda acct: False)
        self.token = dict(host="host-a", mailbox_hash=gmail.mailbox_tag(self.paths["salt"], self.acct, self.comms),
                          scope=gmail.GMAIL_SCOPES, access_token="at0", refresh_token="rt0", expires_at=1)
        self.write(self.paths["client_path"], dict(client_id="cid", client_secret="sec"))
        self.write(self.paths["token_path"], self.token)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(gmail, "custody_paths", return_value=self.paths))
        stack.enter_context(patch.object(gmail, "resolve_account", return_value=(self.caller, {}, self.acct)))
        stack.enter_context(patch.object(gmail, "_LoopbackServer", Callback))
        stack.enter_context(patch.object(gmail, "_launch_browser", return_value=None))
        stack.enter_context(patch.object(gmail, "print", create=True))
        self.profile = stack.enter_context(patch.object(gmail, "_http_get_json", return_value=(200, {
            "emailAddress": self.acct["address"],
        })))
        self.post = stack.enter_context(patch.object(gmail, "_http_post_form", return_value=(200, {
            "access_token": "at1", "refresh_token": "rt1", "scope": gmail.GMAIL_SCOPES,
        })))

    def write(self, path: Path, data: dict) -> None:
        gmail._atomic_write_json(path, data, stop_at=path.parent, anchor=None)

    def stored(self) -> dict:
        return json.loads(self.paths["token_path"].read_text())

    def login(self) -> int:
        return gmail.cmd_login(self.comms, "acct-a", env={})

    def refresh(self):
        return gmail.ensure_token(self.comms, self.caller, self.acct, force_refresh=True, env={})

    def logout(self) -> int:
        return gmail.cmd_logout(self.comms, "acct-a", env={})

    def test_temporary_files_removed_on_every_write_failure(self) -> None:
        real_close = os.close

        def close_then_fail(fd):
            real_close(fd)
            raise OSError("close failed")

        for path in (self.paths["client_path"], self.paths["token_path"]):
            original = path.read_bytes()
            for operation in ("write", "fsync", "close", "chmod", "replace"):
                with self.subTest(path=path.name, operation=operation):
                    failure = close_then_fail if operation == "close" else OSError("write stage failed")
                    with patch.object(gmail.os, operation, side_effect=failure):
                        with self.assertRaises(OSError):
                            self.write(path, {"refresh_token": "rt2"})
                    self.assertEqual(path.read_bytes(), original)
                    self.assertEqual(list(path.parent.glob(f".{path.name}.*.tmp")), [])

    def test_login_refuses_partial_and_malformed_grants(self) -> None:
        self.paths["token_path"].unlink()
        for scope in ("", None, [], *gmail.GMAIL_SCOPES.split()):
            with self.subTest(scope=scope):
                self.post.return_value = (200, dict(access_token="at1", refresh_token="rt1", scope=scope))
                with patch.object(gmail, "_best_effort_revoke") as revoke:
                    with self.assertRaisesRegex(gmail.Refused, "scopes"):
                        self.login()
                    revoke.assert_called_once()
                self.assertFalse(self.paths["token_path"].exists())
        self.profile.assert_not_called()

    def test_login_keeps_explicit_grants_and_handles_omitted_scope(self) -> None:
        explicit = gmail.GMAIL_SCOPES + " extra"
        for reply, expected in (({"scope": explicit}, explicit), ({}, gmail.GMAIL_SCOPES)):
            self.post.return_value = (200, dict(access_token="at1", refresh_token="rt1", **reply))
            self.assertEqual(self.login(), 0)
            self.assertEqual(self.stored()["scope"], expected)

    def test_check_refuses_incomplete_stored_grants_without_provider_calls(self) -> None:
        for scope in (None, "", *gmail.GMAIL_SCOPES.split()):
            for expires in (1, time.time() + 3600):
                self.write(self.paths["token_path"], dict(self.token, scope=scope, expires_at=expires))
                ok, message = gmail._check_one_account(self.comms, self.caller, self.acct, {})
                self.assertFalse(ok)
                self.assertIn("scopes", message)
        self.post.assert_not_called()
        self.profile.assert_not_called()

    def test_refresh_records_reduced_grant_and_check_refuses_it(self) -> None:
        for scope in (None, "", *gmail.GMAIL_SCOPES.split()):
            self.write(self.paths["token_path"], self.token)
            self.post.return_value = (200, dict(access_token="at1", refresh_token="rt1", scope=scope))
            with self.assertRaisesRegex(gmail.Refused, "scopes"):
                self.refresh()
            self.assertEqual(self.stored()["scope"], scope)
            self.assertEqual(self.stored()["refresh_token"], "rt1")
            ok, message = gmail._check_one_account(self.comms, self.caller, self.acct, {})
            self.assertFalse(ok)
            self.assertIn("scopes", message)
        self.profile.assert_not_called()

    def test_refresh_keeps_accurate_scope_metadata(self) -> None:
        explicit = gmail.GMAIL_SCOPES + " extra"
        for reply, expected in (({"scope": explicit}, explicit), ({}, gmail.GMAIL_SCOPES)):
            self.write(self.paths["token_path"], self.token)
            self.post.return_value = (200, dict(access_token="at1", **reply))
            self.assertEqual(self.refresh()["scope"], expected)
            self.assertEqual(self.stored()["scope"], expected)

    def test_logout_refuses_wrong_or_missing_mailbox_hash(self) -> None:
        for tag in ("wrong-mailbox", ""):
            for error in (None, "invalid_grant"):
                bad = dict(self.token, mailbox_hash=tag, error=error)
                self.write(self.paths["token_path"], bad)
                before = self.paths["token_path"].read_bytes()
                with self.assertRaisesRegex(gmail.Refused, "address"):
                    self.logout()
                self.assertEqual(self.paths["token_path"].read_bytes(), before)
        self.post.assert_not_called()

    def test_logout_can_remove_a_matching_dead_or_partial_grant(self) -> None:
        self.write(self.paths["token_path"], dict(self.token, error="invalid_grant", scope=""))
        self.assertEqual(self.logout(), 0)
        self.assertFalse(self.paths["token_path"].exists())
        self.post.assert_not_called()

    def race(self, first_name: str, second_name: str, first_reply: tuple, first_form: str) -> tuple[dict, list]:
        pending, release, attempted = threading.Event(), threading.Event(), threading.Event()
        results, calls = {}, []
        real_lock = gmail._token_lock

        @contextmanager
        def observed_lock(*args, **kwargs):
            if threading.current_thread().name == second_name:
                attempted.set()
            with real_lock(*args, **kwargs):
                yield

        def post(url, form, **kwargs):
            calls.append(dict(form))
            if threading.current_thread().name == first_name and first_form in form:
                pending.set()
                if not release.wait(15):
                    raise AssertionError("operation was never released")
                return first_reply
            return 200, dict(access_token="newat", refresh_token="newrt", scope=gmail.GMAIL_SCOPES)

        def worker(name):
            try:
                results[name] = getattr(self, name)()
            except Exception as exc:
                results[name] = exc

        threads = [threading.Thread(target=worker, args=(name,), name=name, daemon=True)
                   for name in (first_name, second_name)]
        with patch.object(gmail, "_token_lock", observed_lock):
            self.post.side_effect = post
            try:
                threads[0].start()
                self.assertTrue(pending.wait(5), "first operation did not reach the provider")
                threads[1].start()
                self.assertTrue(attempted.wait(5), "second operation never took the shared lock")
                self.assertNotIn(second_name, results, "second operation finished while the first held its lock")
            finally:
                release.set()
                for thread in threads:
                    if thread.ident is not None:
                        thread.join(10)
                        self.assertFalse(thread.is_alive(), "token operation did not finish")
        return results, calls

    def test_old_refresh_failure_cannot_overwrite_successful_login(self) -> None:
        results, _ = self.race("refresh", "login", (400, {"error": "invalid_grant"}), "refresh_token")
        self.assertIsInstance(results["refresh"], gmail.Refused)
        self.assertEqual(results["login"], 0)
        self.assertEqual(self.stored()["refresh_token"], "newrt")
        self.assertNotIn("error", self.stored())

    def test_refresh_cannot_recreate_token_after_logout(self) -> None:
        reply = 200, dict(access_token="at1", refresh_token="rt1", scope=gmail.GMAIL_SCOPES)
        results, calls = self.race("refresh", "logout", reply, "refresh_token")
        self.assertIsInstance(results["refresh"], dict)
        self.assertEqual(results["logout"], 0)
        self.assertEqual(calls[-1], {"token": "rt1"})
        self.assertFalse(self.paths["token_path"].exists())

    def test_refresh_waiting_on_logout_refuses_the_deleted_token(self) -> None:
        results, calls = self.race("logout", "refresh", (200, {}), "token")
        self.assertEqual(results["logout"], 0)
        self.assertIsInstance(results["refresh"], gmail.Refused)
        self.assertEqual(calls, [{"token": "rt0"}])
        self.assertFalse(self.paths["token_path"].exists())


if __name__ == "__main__":
    unittest.main()
