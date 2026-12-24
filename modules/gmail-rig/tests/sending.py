#!/usr/bin/env python3
"""S6 suite: send, reply, drafts, send --draft (all 7 checks), propose, proof in Sent, and G4 privacy."""
from __future__ import annotations

import base64
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from reading import COMPOSE_SCOPE, READ_SCOPE, ReadMailbox, suite_root

HERE = Path(__file__).resolve().parent
AT = "@"
OWNER = "acct-open" + AT + "example.com"
SEC_OWNER = "acct-sec" + AT + "corp.example"
AUTO_ADDR = "auto-one" + AT + "example.com"
AUTO2_ADDR = "auto-two" + AT + "example.com"
CONF_ADDR = "confirm-one" + AT + "example.com"
SEC_CONTACT = "sec-ally" + AT + "corp.example"
STRANGER = "stranger" + AT + "outside.example"
EVIL_REPLYTO = "evil-rt" + AT + "attacker.example"
PARTNER = "partner" + AT + "partner.example"
ALL_SECRETS = (OWNER, SEC_OWNER, AUTO_ADDR, AUTO2_ADDR, CONF_ADDR, SEC_CONTACT,
               STRANGER, EVIL_REPLYTO, PARTNER, "at0", "rt0", "at1", "rt1")


def _write_token(gmail, comms, caller, acct, *, access="at0", refresh="rt0",
                 scope=None, scopes=None, host="mac-a"):
    paths = gmail.custody_paths(comms, caller, acct, create_salt=True)
    eff_scope = gmail.GMAIL_SCOPES if scope is None else scope
    eff_scopes = eff_scope.split() if scopes is None else list(scopes)
    tok = {
        "access_token": access,
        "refresh_token": refresh,
        "scope": eff_scope,
        "scopes": eff_scopes,
        "host": host,
        "expires_at": int(time.time()) + 3600,
        "mailbox_hash": gmail.mailbox_tag(paths["salt"], acct, comms),
    }
    gmail._atomic_write_json(
        paths["client_path"], {"v": 1, "account": acct["id"], "client_id": "cid", "client_secret": "sec"},
        stop_at=paths["stop_cfg"], anchor=paths["anchor"], rel=paths["rel_client"],
    )
    gmail._atomic_write_json(
        paths["token_path"], tok,
        stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"],
    )
    return paths


class SendingSuite(unittest.TestCase):
    def setUp(self):
        from gmail import make_fixture
        self.root = ROOT / self.id().rsplit(".", maxsplit=1)[-1]
        self.fix = make_fixture(self.root)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.fix["open"])
        self.base_env = {
            "REGATTA_CONFIG": str(self.fix["cfg"]),
            "REGATTA_STATE": str(self.fix["st"]),
            "HOME": str(self.fix["home"]),
            "CLAUDE_REPOS_JSON": str(self.fix["reg"]),
            "GMAIL_RIG_SEND_WAIT": "1.5",
        }
        self.env_patch = patch.dict(os.environ, self.base_env)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.gmail = CLI.gmaillib
        self.comms, self.common, err = self.gmail.load_comms()
        assert self.comms is not None, err
        stdin_patch = patch.object(sys, "stdin", io.StringIO(""))
        stdin_patch.start()
        self.addCleanup(stdin_patch.stop)
        cfg_patch = patch.object(self.common, "CONFIG", self.fix["cfg"])
        cfg_patch.start()
        self.addCleanup(cfg_patch.stop)
        self.common._host = None
        self.raw = json.loads((self.fix["cfg"] / "comms/book.json").read_text())
        self.raw["accounts"][0]["cap"] = 2
        self.raw["contacts"] = [
            {"name": "Auto One", "scopes": ["public"], "send": "auto", "handles": {"mail": AUTO_ADDR}},
            {"name": "Auto Two", "scopes": ["public"], "send": "auto", "handles": {"mail": AUTO2_ADDR}},
            {"name": "Confirm One", "scopes": ["public"], "send": "confirm", "handles": {"mail": CONF_ADDR}},
        ]
        self.save_book()
        caller = self.comms.caller_scope()
        acct = self.comms.load_book(reg=caller.reg)["accounts"][0]
        self.paths = _write_token(self.gmail, self.comms, caller, acct, host=self.common.host_name())
        self.provider = ReadMailbox()
        self.provider.send_delay = 0.25
        self.provider.threads = {
            "a1": [self._make_msg("b1", "Auto One", AUTO_ADDR, 1000, reply_to=EVIL_REPLYTO, msg_id="<m1" + AT + "example.com>")],
            "a2": [self._make_msg("b2", "Confirm One", CONF_ADDR, 2000, reply_to=EVIL_REPLYTO, msg_id="<m2" + AT + "example.com>")],
            "a3": [self._make_msg("b3", "Stranger Name", STRANGER, 3000, reply_to=EVIL_REPLYTO, dmarc="fail")],
            "a4": [self._make_msg("b4", "Alice Partner", PARTNER, 4000, domain="partner.example")],
            "a5": [self._make_msg("b5", "Owner", OWNER, 5000, sent=True)],
        }
        self.opener = patch.object(self.gmail, "_credential_opener", return_value=self.provider)
        self.opener.start()
        self.addCleanup(self.opener.stop)

    def _make_msg(self, mid, display, addr, stamp, *, reply_to="", dmarc="pass",
                  domain="example.com", sent=False, msg_id="", subject="Thread topic"):
        hdrs = [
            {"name": "From", "value": f'"{display}" <{addr}>'},
            {"name": "Authentication-Results", "value": f"mx.google.com; dmarc={dmarc} header.from={domain}"},
            {"name": "Subject", "value": subject},
        ]
        if reply_to:
            hdrs.append({"name": "Reply-To", "value": reply_to})
        if msg_id:
            hdrs.append({"name": "Message-ID", "value": msg_id})
        body = base64.urlsafe_b64encode(b"Body text").decode("ascii").rstrip("=")
        return {
            "id": mid,
            "internalDate": str(stamp),
            "labelIds": ["SENT"] if sent else ["INBOX"],
            "payload": {"mimeType": "text/plain", "headers": hdrs, "body": {"data": body}},
        }

    def save_book(self):
        (self.fix["cfg"] / "comms/book.json").write_text(json.dumps(self.raw))

    def run_cli(self, *args, code=0, env_extra=None):
        ctx = patch.dict(os.environ, env_extra) if env_extra else None
        if ctx:
            ctx.start()
        try:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    rc = CLI.main(list(args))
                except SystemExit as exc:
                    rc = exc.code
            self.assertEqual(rc, code, (args, out.getvalue(), err.getvalue()))
            for blob in (out.getvalue(), err.getvalue()):
                self.assertNotIn(AT, blob, f"address leaked in output: {blob!r}")
                for secret in ALL_SECRETS:
                    self.assertNotIn(secret, blob, f"secret leaked in output: {blob!r}")
            return out.getvalue(), err.getvalue()
        finally:
            if ctx:
                ctx.stop()

    def _assert_state_clean(self):
        for path in self.fix["st"].rglob("*"):
            if path.is_file() and path.name not in ("token.json", "salt", "proposals.json"):
                text = path.read_text(encoding="utf-8", errors="replace")
                self.assertNotIn(AT, text, f"address leaked in {path}")
                for secret in ALL_SECRETS:
                    self.assertNotIn(secret, text, f"secret leaked in {path}")

    def _assert_no_replyto_requested(self):
        for req in self.provider.requests:
            qstr = str(req["query"]).lower()
            self.assertNotIn("reply-to", qstr)
            self.assertNotIn("replyto", qstr)

    def test_send_auto_confirm_multi_cap_scope_and_dry_run(self):
        # Dry-run makes no write call and writes no ledger rows.
        out, _ = self.run_cli("send", "--to", "Auto One", "--subject", "Subj", "Hello", "--dry-run", code=0)
        self.assertIn("would send", out)
        out_d, _ = self.run_cli("send", "--to", "Confirm One", "Hello", "--dry-run", code=0)
        self.assertIn("would draft", out_d)
        self.assertEqual(len(self.provider.sent_raw), 0)
        self.assertEqual(len(self.provider.drafts), 0)

        # Unattended auto send -> exit 0, proved in Sent, Auto-Submitted header set.
        self.run_cli("send", "--to", "Auto One", "--subject", "Hi", "First note",
                     code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(len(self.provider.sent_raw), 1)
        self.assertEqual(self.provider.sent_raw[0]["to"], [AUTO_ADDR])
        hdrs = {h["name"].lower(): h["value"] for h in self.provider.sent_raw[0]["headers"]}
        self.assertEqual(hdrs.get("auto-submitted"), "auto-generated")

        # Multi-recipient: all auto -> sends (2nd of cap=2).
        self.run_cli("send", "--to", "Auto One;Auto Two", "Group note",
                     code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[1]["to"], [AUTO_ADDR, AUTO2_ADDR])

        # Cap reached (2/2) -> 3rd send becomes a draft (exit 4)!
        out_cap, _ = self.run_cli("send", "--to", "Auto One", "Over cap",
                                  code=4, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertIn("drafted #1", out_cap)
        self.assertEqual(len(self.provider.sent_raw), 2)

        # Confirm contact -> draft (exit 4), mixed auto+confirm -> draft (exit 4).
        out_c, _ = self.run_cli("send", "--to", "Confirm One", "Need ok", code=4)
        self.assertIn("drafted #2", out_c)
        out_m, _ = self.run_cli("send", "--to", "Auto One;Confirm One", "Mixed", code=4)
        self.assertIn("drafted #3", out_m)
        self.assertEqual(len(self.provider.sent_raw), 2)

        # Refused inputs: address in --to, unknown contact, disallowed flags, bad subject, empty text.
        self.run_cli("send", "--to", AUTO_ADDR, "No addr", code=2)
        self.run_cli("send", "--to", "Nobody Here", "Hi", code=2)
        self.run_cli("send", "--to", "Auto One", "--yes", "Hi", code=2)
        self.run_cli("send", "--to", "Auto One", "--attach", "/tmp/x", "Hi", code=2)
        self.run_cli("send", "--to", "Auto One", "--cc", "Auto Two", "Hi", code=2)
        self.run_cli("send", "--to", "Auto One", "--subject", "Bad\r\nBcc: x", "Hi", code=2)
        self.run_cli("send", "--to", "Auto One", "   ", code=2)

        # G3/G5 sends report verification.
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        rep = self.comms.sends_report(book, caller)
        row = next(r for r in rep if r["account"] == "acct-open")
        self.assertEqual(row["sent"], 2)
        self.assertEqual(row["drafted"], 3)
        self.assertEqual(row["confirm_auto"], 0)
        self._assert_state_clean()

    def test_robot_signature_default_idempotent_household_and_self(self):
        sig = "🤖 sent by an agent"
        self.raw["accounts"][0]["cap"] = 15  # room for every send below; the cap is not what this tests
        self.save_book()
        # Signed by default: the body ends in a blank line and the signature, on send and on reply.
        self.run_cli("send", "--to", "Auto One", "--subject", "Hi", "Plain note",
                     code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[0]["body"].rstrip(), "Plain note\n\n" + sig)
        listed = json.loads(self.run_cli("chats", "--json")[0])["data"]
        chat_auto = next(r["chat"] for r in listed if r["sender"] == "Auto One")
        self.run_cli("reply", "--chat", chat_auto, "Got it", code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[1]["body"].rstrip(), "Got it\n\n" + sig)

        # A draft keeps the signed text, and a text already ending in the signature is not signed twice.
        self.run_cli("send", "--to", "Confirm One", "Draft note\n\n" + sig, code=4)
        draft = next(iter(self.provider.drafts.values()))
        body = base64.urlsafe_b64decode(draft["message"]["payload"]["body"]["data"] + "==").decode("utf-8")
        self.assertEqual(body.count(sig), 1)

        # No per-message opt-out: --unsigned is no flag on send or reply, and an unattended send is signed.
        self.run_cli("send", "--to", "Auto One", "--unsigned", "Bare note", code=2, env_extra={"REGATTA_UNATTENDED": "1"})
        self.run_cli("reply", "--chat", chat_auto, "--unsigned", "Bare reply", code=2, env_extra={"REGATTA_UNATTENDED": "1"})
        self.run_cli("send", "--to", "Auto One", "Plain note", code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[2]["body"].rstrip(), "Plain note\n\n" + sig)
        # One unattended reply per thread a day (R25) is not what this tests: drop the first reply's reservation.
        (self.paths["token_path"].parent / "replies.json").unlink()
        self.run_cli("reply", "--chat", chat_auto, "Plain reply", code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[3]["body"].rstrip(), "Plain reply\n\n" + sig)

        # --self is the owner's own channel: never signed.
        self.run_cli("send", "--self", "--subject", "Note", "Remind me", code=0)
        self.assertEqual(self.provider.sent_raw[4]["body"].rstrip(), "Remind me")

        # Household by public registry rule (scope hearth lists household beside this checkout): unsigned.
        reg_obj = json.loads(self.fix["reg"].read_text())
        reg_obj["scopes"]["hearth"] = {"confidential": False, "repos": ["open-repo", "household"]}
        self.fix["reg"].write_text(json.dumps(reg_obj))
        subprocess.run(["git", "init", "-q", str(self.fix["open"])], check=True, timeout=10)  # a scope member is a checkout
        self.assertEqual(self.comms.caller_scope().word, "open:hearth")
        self.run_cli("send", "--to", "Auto One", "House note", code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[5]["body"].rstrip(), "House note")

        # Overlay config in place (one word per line): household stays unsigned; signoffs skipped; non-household signs handle.
        comms_cfg = self.fix["cfg"] / "comms"
        (comms_cfg / "signature").write_text("🤖\n@acct-robot\n", encoding="utf-8")
        (comms_cfg / "signature-unsigned").write_text("hearth\n", encoding="utf-8")
        (comms_cfg / "signoffs").write_text("🎵\nbot-loop\n·\nAI\n", encoding="utf-8")
        self.run_cli("send", "--to", "Auto One", "Overlay house note", code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[6]["body"].rstrip(), "Overlay house note")
        (comms_cfg / "signature-unsigned").write_text("other-house\n", encoding="utf-8")
        self.run_cli("send", "--to", "Auto One", "Bot reply\n\n🎵 bot-loop · AI",
                     code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[7]["body"].rstrip(), "Bot reply\n\n🎵 bot-loop · AI")
        self.run_cli("send", "--to", "Auto One", "Work note", code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(self.provider.sent_raw[8]["body"].rstrip(), "Work note\n\n🤖 @acct-robot")

        # Explicit env= passed directly to cmd_send / cmd_reply overrides os.environ's REGATTA_CONFIG for sign().
        alt_cfg = self.root / "alt-cfg"
        shutil.copytree(self.fix["cfg"], alt_cfg)
        (alt_cfg / "comms/signature").write_text("🤖\n@acct-alt\n", encoding="utf-8")
        (alt_cfg / "comms/signature-unsigned").write_text("other-house\n", encoding="utf-8")
        alt_env = dict(os.environ, REGATTA_CONFIG=str(alt_cfg), REGATTA_UNATTENDED="1")
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(self.gmail.cmd_send(self.comms, "acct-open", to="Auto One", text="Alt send", env=alt_env), 0)
            self.assertEqual(self.gmail.cmd_reply(self.comms, "acct-open", chat=chat_auto, text="Alt reply", env=alt_env), 0)
        self.assertEqual(self.provider.sent_raw[9]["body"].rstrip(), "Alt send\n\n🤖 @acct-alt")
        self.assertEqual(self.provider.sent_raw[10]["body"].rstrip(), "Alt reply\n\n🤖 @acct-alt")
        self._assert_state_clean()

    def test_send_self_and_scope_rules(self):
        out, _ = self.run_cli("send", "--self", "Dry check", "--dry-run", code=0)
        self.assertIn("would send", out)
        self.run_cli("send", "--self", "--subject", "Note", "Remind me", code=0)
        self.assertEqual(len(self.provider.sent_raw), 1)
        self.assertEqual(self.provider.sent_raw[0]["to"], [OWNER])
        sent_mid = self.provider.sent_raw[0]["id"]
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = book["accounts"][0]
        self.assertIn(sent_mid, self.comms.sent_message_ids(acct, book=book))

        # Open account owned by another open scope -> send --self drafts (exit 4).
        self.raw["accounts"][0]["scopes"] = ["other-open"]
        reg_obj = json.loads(self.fix["reg"].read_text())
        reg_obj["scopes"]["other-open"] = {"confidential": False, "repos": []}
        self.fix["reg"].write_text(json.dumps(reg_obj))
        self.save_book()
        self.run_cli("send", "--self", "Other scope", code=4)
        self._assert_state_clean()

    def test_proof_in_sent_three_modes_and_never_retries_exit_3(self):
        # Mode 1: immediate -> exit 0, 1 POST, 1 GET /messages/<id>.
        self.provider.send_mode = "immediate"
        self.provider.requests.clear()
        self.run_cli("send", "--to", "Auto One", "Immediate", code=0, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        posts = [r for r in self.provider.requests if r["method"] == "POST" and r["path"].endswith("/messages/send")]
        gets = [r for r in self.provider.requests if r["method"] == "GET" and "/messages/" in r["path"]]
        self.assertEqual(len(posts), 1)
        self.assertEqual(len(gets), 1)
        self.assertEqual(gets[0]["query"], {"format": ["minimal"], "fields": ["id,labelIds"]})

        # Mode 2: delayed -> polls until SENT appears, exit 0, still 1 POST.
        self.provider.send_mode = "delayed"
        self.provider.send_delay = 0.25
        self.provider.requests.clear()
        self.run_cli("send", "--to", "Auto One", "Delayed", code=0, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        posts = [r for r in self.provider.requests if r["method"] == "POST" and r["path"].endswith("/messages/send")]
        gets = [r for r in self.provider.requests if r["method"] == "GET" and "/messages/" in r["path"]]
        self.assertEqual(len(posts), 1)
        self.assertGreaterEqual(len(gets), 2)

        # Mode 3: never -> 200 on POST, SENT never arrives -> exit 3, exactly 1 POST!
        self.provider.send_mode = "never"
        self.provider.requests.clear()
        _, err = self.run_cli("send", "--to", "Auto One", "Never proved", code=3,
                              env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1", "GMAIL_RIG_SEND_WAIT": "0.2"})
        self.assertIn("not proved", err)
        posts = [r for r in self.provider.requests if r["method"] == "POST" and r["path"].endswith("/messages/send")]
        self.assertEqual(len(posts), 1)

        # 5xx on POST -> exit 3, exactly 1 POST (never retried).
        self.provider.send_mode = "immediate"
        self.provider.write_status = 503
        self.provider.requests.clear()
        self.run_cli("send", "--to", "Auto One", "Server error", code=3,
                     env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        posts = [r for r in self.provider.requests if r["method"] == "POST" and r["path"].endswith("/messages/send")]
        self.assertEqual(len(posts), 1)

        # Timeout/transport error on POST -> exit 3, exactly 1 POST (never retried).
        self.provider.write_status = 200
        self.provider.transport_error = TimeoutError("timed out")
        self.provider.requests.clear()
        self.run_cli("send", "--to", "Auto One", "Timeout", code=3,
                     env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        posts = [r for r in self.provider.requests if r["method"] == "POST" and r["path"].endswith("/messages/send")]
        self.assertEqual(len(posts), 1)

        # 4xx refusal before Gmail accepts -> exit 2, error body address scrubbed.
        self.provider.transport_error = None
        self.provider.write_status = 400
        self.run_cli("send", "--to", "Auto One", "Bad req", code=2,
                     env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self._assert_state_clean()

    def test_reply_proven_unproven_replyto_ignored_and_threading(self):
        # Discover refs for all threads (listed + unlisted).
        listed = json.loads(self.run_cli("chats", "--json")[0])["data"]
        unlisted = json.loads(self.run_cli("chats", "--unlisted", "--json")[0])["data"]
        chat_auto = next(r["chat"] for r in listed if r["sender"] == "Auto One")
        chat_conf = next(r["chat"] for r in listed if r["sender"] == "Confirm One")
        chat_self = next(r["chat"] for r in listed if r["sender"] == "self")
        chat_stranger = next(r["chat"] for r in unlisted if r["domain"] == "outside.example")

        # Dry run on auto reply.
        out_dr, _ = self.run_cli("reply", "--chat", chat_auto, "Quick reply", "--dry-run", code=0)
        self.assertIn("would send", out_dr)

        # Reply to proven auto contact with evil Reply-To -> sends to book handle, ignores Reply-To!
        self.run_cli("reply", "--chat", chat_auto, "Got it", code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertEqual(len(self.provider.sent_raw), 1)
        sent = self.provider.sent_raw[0]
        self.assertEqual(sent["to"], [AUTO_ADDR])
        self.assertEqual(sent["threadId"], "a1")
        hdrs = {h["name"].lower(): h["value"] for h in sent["headers"]}
        self.assertEqual(hdrs.get("in-reply-to"), "<m1" + AT + "example.com>")
        self.assertEqual(hdrs.get("subject"), "Re: Thread topic")
        self.assertEqual(hdrs.get("auto-submitted"), "auto-generated")

        # Reply to proven confirm contact with evil Reply-To -> drafts to book handle, exit 4!
        out_c, _ = self.run_cli("reply", "--chat", chat_conf, "Draft reply", code=4)
        self.assertIn("drafted #1", out_c)
        d1 = next(iter(self.provider.drafts.values()))
        d1_to = [h["value"] for h in d1["message"]["payload"]["headers"] if h["name"].lower() == "to"]
        self.assertEqual(d1_to, [CONF_ADDR])
        self.assertEqual(d1["threadId"], "a2")

        # Reply to DMARC-failing stranger with evil Reply-To -> drafts to From (never Reply-To), exit 4, unknown_sender=True!
        out_u, _ = self.run_cli("reply", "--chat", chat_stranger, "Stranger draft", code=4)
        self.assertIn("drafted #2", out_u)
        self.assertIn("unknown sender", out_u)
        d2 = [d for d in self.provider.drafts.values() if d["threadId"] == "a3"][0]
        d2_to = [h["value"] for h in d2["message"]["payload"]["headers"] if h["name"].lower() == "to"]
        self.assertEqual(d2_to, [STRANGER])

        # Reply to self-only thread (no inbound message) -> refused exit 2!
        self.run_cli("reply", "--chat", chat_self, "No inbound", code=2)

        # Reply to message with two From headers -> refused exit 2!
        self.provider.threads["a1"].append({
            "id": "b99", "internalDate": "9999", "labelIds": ["INBOX"],
            "payload": {"mimeType": "text/plain", "headers": [
                {"name": "From", "value": AUTO_ADDR},
                {"name": "From", "value": CONF_ADDR},
            ], "body": {"data": ""}},
        })
        self.run_cli("reply", "--chat", chat_auto, "Two froms", code=2)

        # No Gmail API call ever asked for Reply-To.
        self._assert_no_replyto_requested()
        self._assert_state_clean()

    def test_send_draft_all_seven_checks(self):
        # Create a draft to Confirm One (with Unicode subject + multiline body to verify exact round-trip).
        subj = "Café — Q4 update " + "x" * 70
        body = "Line 1: résumé\nLine 2: details"
        self.run_cli("send", "--to", "Confirm One", "--subject", subj, body, code=4)
        draft_id = next(iter(self.provider.drafts))

        # Check 1: unattended callers refused (4 spellings: REGATTA_UNATTENDED, CLAUDE_UNATTENDED, ATTENDED=0, non-tty).
        for env_x in (
            {"REGATTA_UNATTENDED": "1"},
            {"CLAUDE_UNATTENDED": "1"},
            {"CLAUDE_CODE_SESSION_ATTENDED": "0"},
            {},  # non-tty stdin without ATTENDED=1
        ):
            _, err = self.run_cli("send", "--draft", "#1", code=2, env_extra=env_x)
            self.assertIn("unattended", err)
        self.assertEqual(len(self.provider.sent_raw), 0)

        # Check 2: confidential caller on public account -> read only.
        os.chdir(self.fix["anc"])
        _, err2 = self.run_cli("send", "--account", "acct-open", "--draft", "#1", code=2,
                               env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("read only", err2)
        os.chdir(self.fix["open"])

        # Check 3: draft not in rig's ledger (#99, #0, and an owner-created draft not in drafts.jsonl).
        self.provider.drafts["r-owner99"] = {
            "id": "r-owner99", "threadId": "a1",
            "message": self._make_msg("b88", "Owner", OWNER, 8888),
        }
        for bad_ref in ("#99", "#0", "r-owner99"):
            _, err3 = self.run_cli("send", "--draft", bad_ref, code=2,
                                   env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
            self.assertIn("no such draft", err3)
        # Disallow text or --subject with --draft.
        self.run_cli("send", "--draft", "#1", "extra text", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.run_cli("send", "--draft", "#1", "--subject", "s", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})

        # Check 4: read-back tamper detection (To changed, Cc added, Bcc added, text changed, subject changed, attachment added).
        orig_draft = json.loads(json.dumps(self.provider.drafts[draft_id]))
        # 4a: To changed
        for h in self.provider.drafts[draft_id]["message"]["payload"]["headers"]:
            if h["name"].lower() == "to":
                h["value"] = STRANGER
        _, err4a = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("changed", err4a)
        self.provider.drafts[draft_id] = json.loads(json.dumps(orig_draft))

        # 4b: Cc added
        self.provider.drafts[draft_id]["message"]["payload"]["headers"].append({"name": "Cc", "value": AUTO_ADDR})
        _, err4b = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("changed", err4b)
        self.provider.drafts[draft_id] = json.loads(json.dumps(orig_draft))

        # 4c: Bcc added
        self.provider.drafts[draft_id]["message"]["payload"]["headers"].append({"name": "Bcc", "value": AUTO_ADDR})
        _, err4c = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("changed", err4c)
        self.provider.drafts[draft_id] = json.loads(json.dumps(orig_draft))

        # 4d: Body text edited
        self.provider.drafts[draft_id]["message"]["payload"]["body"]["data"] = base64.urlsafe_b64encode(b"Edited!").decode()
        _, err4d = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("changed", err4d)
        self.provider.drafts[draft_id] = json.loads(json.dumps(orig_draft))

        # 4e: Subject edited
        for h in self.provider.drafts[draft_id]["message"]["payload"]["headers"]:
            if h["name"].lower() == "subject":
                h["value"] = "Tampered subject"
        _, err4e = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("changed", err4e)
        self.provider.drafts[draft_id] = json.loads(json.dumps(orig_draft))

        # 4f: Attachment added
        self.provider.drafts[draft_id]["message"]["payload"]["filename"] = "secret.pdf"
        _, err4f = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("changed", err4f)
        self.provider.drafts[draft_id] = json.loads(json.dumps(orig_draft))

        # Check 5a: Draft to unknown sender (from reply) refused.
        unlisted = json.loads(self.run_cli("chats", "--unlisted", "--json")[0])["data"]
        chat_stranger = next(r["chat"] for r in unlisted if r["domain"] == "outside.example")
        self.run_cli("reply", "--chat", chat_stranger, "To stranger", code=4)  # draft #2
        _, err5a = self.run_cli("send", "--draft", "#2", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("does not hold", err5a)

        # Check 5b: Contact removed from book after draft creation -> refused.
        saved_contacts = list(self.raw["contacts"])
        self.raw["contacts"] = [c for c in saved_contacts if c["name"] != "Confirm One"]
        self.save_book()
        _, err5b = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("does not hold", err5b)
        self.raw["contacts"] = saved_contacts
        self.save_book()

        # Check 6: Account lacks send permission (read-only token, no gmail.compose).
        caller = self.comms.caller_scope()
        acct = self.comms.load_book(reg=caller.reg)["accounts"][0]
        _write_token(self.gmail, self.comms, caller, acct, scope=READ_SCOPE, scopes=[READ_SCOPE],
                     host=self.common.host_name())
        self.provider.token_grants["at0"] = {READ_SCOPE}
        _, err6 = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("no send permission", err6)
        _write_token(self.gmail, self.comms, caller, acct, host=self.common.host_name())
        self.provider.token_grants["at0"] = {READ_SCOPE, COMPOSE_SCOPE}

        # Dry-run with all 6 checks passing -> would send, nothing sent.
        out_dr, _ = self.run_cli("send", "--draft", "#1", "--dry-run", code=0,
                                 env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("would send #1", out_dr)
        self.assertEqual(len(self.provider.sent_raw), 0)

        # Check 7: Attended send --draft #1 (with delayed proof) -> exit 0, logged as attended-draft, card cleared!
        self.provider.send_mode = "delayed"
        out7, _ = self.run_cli("send", "--draft", "#1", code=0, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("sent draft #1", out7)
        self.assertEqual(len(self.provider.sent_raw), 1)
        self.assertEqual(self.provider.sent_raw[0]["path"], "/gmail/v1/users/me/drafts/send")
        self.assertEqual(self.provider.sent_raw[0]["to"], [CONF_ADDR])
        # Second send --draft #1 refuses (already sent).
        self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        # Verify attended_draft count in comms sends --report.
        book = self.comms.load_book(reg=caller.reg)
        rep = self.comms.sends_report(book, caller)
        row = next(r for r in rep if r["account"] == "acct-open")
        self.assertEqual(row["attended_draft"], 1)

        # Unproved draft send (mode never) -> exit 3, marked unproved so never sent twice!
        self.provider.send_mode = "immediate"
        self.run_cli("send", "--to", "Confirm One", "Unproved draft", code=4)  # draft #3
        self.provider.send_mode = "never"
        self.provider.requests.clear()
        self.run_cli("send", "--draft", "#3", code=3,
                     env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1", "GMAIL_RIG_SEND_WAIT": "0.2"})
        posts = [r for r in self.provider.requests if r["method"] == "POST" and r["path"].endswith("/drafts/send")]
        self.assertEqual(len(posts), 1)
        self.run_cli("send", "--draft", "#3", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self._assert_state_clean()

    def test_drafts_listing_reconciliation_and_card(self):
        out0, _ = self.run_cli("drafts", code=0)
        self.assertIn("no waiting drafts", out0)

        self.run_cli("send", "--to", "Confirm One", "--subject", "Secret subject", "Secret draft body", code=4)
        self.run_cli("send", "--to", "Confirm One", "Second draft body", code=4)
        out_txt, _ = self.run_cli("drafts", code=0)
        self.assertIn("#1", out_txt)
        self.assertIn("#2", out_txt)
        self.assertIn("Confirm One", out_txt)
        self.assertNotIn("Secret subject", out_txt)
        self.assertNotIn("Secret draft body", out_txt)

        rows = json.loads(self.run_cli("drafts", "--json", code=0)[0])
        self.assertEqual([r["draft"] for r in rows], ["#1", "#2"])
        self.assertNotIn("Secret draft body", json.dumps(rows))

        # Owner sends draft #1 in mail app (removed from Drafts, newer SENT message in its thread)
        # and discards draft #2 (removed from Drafts with no SENT message).
        d_ids = list(self.provider.drafts)
        d1 = self.provider.drafts.pop(d_ids[0])
        self.provider.drafts.pop(d_ids[1])
        self.provider.threads[d1["threadId"]].append(
            self._make_msg("b777", "Owner", OWNER, int(time.time() * 1000) + 5000, sent=True)
        )
        rows_after = json.loads(self.run_cli("drafts", "--json", code=0)[0])
        self.assertEqual(rows_after, [])
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        acct = book["accounts"][0]
        all_rows = self.comms.list_drafts(acct, status=None, book=book)
        by_n = {r["n"]: r["status"] for r in all_rows}
        self.assertEqual(by_n[1], "sent")
        self.assertEqual(by_n[2], "discarded")
        cdir = self.comms.account_paths(acct, book=book)["comms_state_dir"]
        card = json.loads((cdir / "card.json").read_text())
        self.assertEqual(card["waiting_drafts"], 0)
        self._assert_state_clean()

    def test_propose_proven_unproven_unattended_and_card(self):
        unlisted = json.loads(self.run_cli("chats", "--unlisted", "--json")[0])["data"]
        chat_partner = next(r["chat"] for r in unlisted if r["domain"] == "partner.example")
        chat_stranger = next(r["chat"] for r in unlisted if r["domain"] == "outside.example")
        listed = json.loads(self.run_cli("chats", "--json")[0])["data"]
        chat_auto = next(r["chat"] for r in listed if r["sender"] == "Auto One")

        # Unproven (DMARC fail) sender refused!
        _, err_u = self.run_cli("propose", "--chat", chat_stranger, code=2, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertIn("not proven", err_u)

        # Already a contact -> refused!
        _, err_a = self.run_cli("propose", "--chat", chat_auto, code=2, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertIn("already a contact", err_a)

        # Proven unknown sender proposed unattended -> prints id, display, domain (NO address!).
        out, _ = self.run_cli("propose", "--chat", chat_partner, code=0, env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertIn("proposed p-", out)
        self.assertIn("Alice Partner", out)
        self.assertIn("partner.example", out)

        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        props = self.comms.list_proposals(book, caller)
        self.assertEqual(len(props), 1)
        self.assertEqual(props[0]["display"], "Alice Partner")
        self.assertEqual(props[0]["domain"], "partner.example")
        cdir = self.comms.account_paths(book["accounts"][0], book=book)["comms_state_dir"]
        card = json.loads((cdir / "card.json").read_text())
        self.assertEqual(card["waiting_proposals"], 1)

        # Bad display name (numeric) refused without --name, accepted with --name (display uses --name, not "…").
        self.provider.threads["a4"][0]["payload"]["headers"][0]["value"] = f'"123456" <{PARTNER}>'
        self.run_cli("propose", "--chat", chat_partner, code=2, env_extra={"REGATTA_UNATTENDED": "1"})
        out2, _ = self.run_cli("propose", "--chat", chat_partner, "--name", "Partner Legal", code=0,
                               env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertIn("proposed p-", out2)
        self.assertIn("Partner Legal", out2)
        legal_matches = self.comms.list_proposals(book, caller, match="Partner Legal")
        self.assertEqual(len(legal_matches), 1)
        self.assertEqual(legal_matches[0]["display"], "Partner Legal")

        # Bare-address From: refused without --name, accepted with --name (display uses --name, not "unknown").
        self.provider.threads["a4"][0]["payload"]["headers"][0]["value"] = f"<{PARTNER}>"
        self.run_cli("propose", "--chat", chat_partner, code=2, env_extra={"REGATTA_UNATTENDED": "1"})
        out3, _ = self.run_cli("propose", "--chat", chat_partner, "--name", "Bare Partner", code=0,
                               env_extra={"REGATTA_UNATTENDED": "1"})
        self.assertIn("proposed p-", out3)
        self.assertIn("Bare Partner", out3)
        bare_matches = self.comms.list_proposals(book, caller, match="Bare Partner")
        self.assertEqual(len(bare_matches), 1)
        self.assertEqual(bare_matches[0]["display"], "Bare Partner")

        self.run_cli("propose", "--chat", chat_partner, "--name", PARTNER, code=2)
        self._assert_state_clean()

    def test_confidential_berth_and_isolation(self):
        # Seed confidential contact + token on berth mac-a.
        sec_book_path = self.fix["anc"] / ".regatta/comms.json"
        sec_book = json.loads(sec_book_path.read_text())
        sec_book["contacts"] = [
            {"name": "Sec Ally", "scopes": ["sc-sec"], "send": "confirm", "handles": {"mail": SEC_CONTACT}},
        ]
        sec_book_path.write_text(json.dumps(sec_book))
        os.chmod(sec_book_path, 0o600)
        os.chdir(self.fix["anc"])
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        sec_acct = next(a for a in book["accounts"] if a["id"] == "acct-sec")
        _write_token(self.gmail, self.comms, caller, sec_acct, host=self.common.host_name())

        # Confidential caller cannot send from open account or to public contact.
        self.run_cli("send", "--account", "acct-open", "--to", "Auto One", "Leak", code=2)
        self.run_cli("send", "--account", "acct-sec", "--to", "Auto One", "Cross", code=2)

        # Confidential caller drafts to own confidential contact -> stored under anchor/.regatta/comms-state!
        self.run_cli("send", "--account", "acct-sec", "--to", "Sec Ally", "Private draft", code=4)
        self.run_cli("send", "--account", "acct-sec", "--draft", "#1", code=0,
                     env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})

        # Off-berth host refuses every write verb and drafts!
        reg_obj = json.loads(self.fix["reg"].read_text())
        reg_obj["scopes"]["sc-sec"]["berths"] = ["other-host"]
        self.fix["reg"].write_text(json.dumps(reg_obj))
        for cmd in (
            ("send", "--account", "acct-sec", "--self", "Hi"),
            ("send", "--account", "acct-sec", "--to", "Sec Ally", "Hi"),
            ("drafts", "--account", "acct-sec"),
        ):
            _, err = self.run_cli(*cmd, code=2)
            self.assertIn("berth", err)

    def test_standin_write_strictness(self):
        prefix = "/gmail/v1/users/me"
        # Missing bearer -> 401; wrong method -> 405; missing scope -> 403; no recipient -> 400.
        st, _ = self.provider.request(prefix + "/messages/send", {"fields": ["id,threadId"]}, None, method="POST", body=b"{}")
        self.assertEqual(st, 401)
        st, _ = self.provider.request(prefix + "/messages/send", {}, {READ_SCOPE, COMPOSE_SCOPE}, method="GET")
        self.assertEqual(st, 405)
        st, _ = self.provider.request(prefix + "/drafts/send", {}, {READ_SCOPE, COMPOSE_SCOPE}, method="GET")
        self.assertEqual(st, 405)
        st, _ = self.provider.request(prefix + "/messages/send", {"fields": ["id,threadId"]}, {READ_SCOPE}, method="POST", body=b"{}")
        self.assertEqual(st, 403)
        st, _ = self.provider.request(prefix + "/drafts", {"fields": ["id,message(id,threadId)"]}, {READ_SCOPE}, method="POST", body=b"{}")
        self.assertEqual(st, 403)
        # Gmail's drafts.send does not accept gmail.send alone; it requires gmail.compose / modify / mail.
        st, _ = self.provider.request(
            prefix + "/drafts/send", {"fields": ["id,threadId"]},
            {"https://www.googleapis.com/auth/gmail.send"}, method="POST", body=b'{"id": "r-1"}',
        )
        self.assertEqual(st, 403)
        # Raw email with no recipient -> 400.
        no_rcpt = base64.urlsafe_b64encode(("From: " + OWNER + "\r\nSubject: Hi\r\n\r\nBody").encode()).decode()
        st, _ = self.provider.request(
            prefix + "/messages/send", {"fields": ["id,threadId"]}, {COMPOSE_SCOPE},
            method="POST", body=json.dumps({"raw": no_rcpt}).encode(),
        )
        self.assertEqual(st, 400)

    def test_whitespace_subject_draft_roundtrip(self):
        for idx, subj in enumerate(("  Hi", "Hi  ", "   "), start=1):
            with self.subTest(subject=subj):
                out_d, _ = self.run_cli("send", "--to", "Confirm One", "--subject", subj, f"Body {idx}", code=4)
                self.assertIn(f"drafted #{idx}", out_d)
                out_s, _ = self.run_cli(
                    "send", "--draft", f"#{idx}", code=0, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"},
                )
                self.assertIn(f"sent draft #{idx}", out_s)

    def test_invalid_send_wait_refuses_before_any_post(self):
        listed = json.loads(self.run_cli("chats", "--json")[0])["data"]
        chat_auto = next(r["chat"] for r in listed if r["sender"] == "Auto One")
        self.run_cli("send", "--to", "Confirm One", "Draft body", code=4)
        for bad in ("0", "-1", "nan", "abc"):
            with self.subTest(wait=bad):
                self.provider.requests.clear()
                self.provider.sent_raw.clear()
                self.run_cli("send", "--to", "Auto One", "No send", code=2,
                             env_extra={"GMAIL_RIG_SEND_WAIT": bad, "CLAUDE_CODE_SESSION_ATTENDED": "1"})
                self.run_cli("reply", "--chat", chat_auto, "No reply", code=2,
                             env_extra={"GMAIL_RIG_SEND_WAIT": bad, "CLAUDE_CODE_SESSION_ATTENDED": "1"})
                self.run_cli("send", "--draft", "#1", code=2,
                             env_extra={"GMAIL_RIG_SEND_WAIT": bad, "CLAUDE_CODE_SESSION_ATTENDED": "1"})
                posts = [r for r in self.provider.requests if r["method"] == "POST"]
                self.assertEqual(posts, [])
                self.assertEqual(self.provider.sent_raw, [])

    def test_folded_reply_headers_and_token_dedup(self):
        m0 = "<m0" + AT + "example.com>"
        m1 = "<m1" + AT + "example.com>"
        m2 = "<m2" + AT + "example.com>"
        for raw_refs in (f"{m0}\r\n {m1}", f"{m0}\n\t{m1}", f"{m0}\t{m1}"):
            with self.subTest(raw_refs=raw_refs):
                subj, mid, refs = self.gmail._reply_headers_from([
                    ("Subject", "=?utf-8?q?Hello?="),
                    ("Message-ID", f"\r\n {m2} "),
                    ("References", raw_refs),
                ])
                self.assertEqual(subj, "Re: Hello")
                self.assertEqual(mid, m2)
                self.assertEqual(refs, f"{m0} {m1} {m2}")
        # Substring match must not suppress appending a distinct Message-ID token.
        short_id = "<m1" + AT + "ex>"
        long_id = "<xm1" + AT + "ex>"
        _, _, refs_sub = self.gmail._reply_headers_from([
            ("Message-ID", short_id),
            ("References", long_id),
        ])
        self.assertEqual(refs_sub, f"{long_id} {short_id}")

    def test_ledger_errors_and_prove_sent_refresh_oserror(self):
        # 1) Loose custody on sends.jsonl refuses send --draft BEFORE POST /drafts/send.
        self.run_cli("send", "--to", "Confirm One", "Draft one", code=4)
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        cdir = self.comms.account_paths(book["accounts"][0], book=book)["comms_state_dir"]
        sends_p = cdir / "sends.jsonl"
        os.chmod(sends_p, 0o644)
        self.provider.sent_raw.clear()
        _, err_pre = self.run_cli("send", "--draft", "#1", code=2, env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("sends.jsonl", err_pre)
        self.assertEqual(len(self.provider.sent_raw), 0)

        # 2) Corrupt sends.jsonl on send --to Auto One falls back to draft and exits 4 with stderr warning.
        os.chmod(sends_p, 0o600)
        sends_p.write_text("{corrupt\n", encoding="utf-8")
        out_dr, err_dr = self.run_cli("send", "--to", "Auto One", "Fallback draft", code=4)
        self.assertIn("drafted #2", out_dr)
        self.assertIn("warning:", err_dr)
        sends_p.unlink()

        # 3) Post-send update_draft_status / log_send failure keeps exit 0 + stdout confirmation + stderr warning.
        with patch.object(self.gmail, "load_comms", return_value=(self.comms, self.common, None)), \
             patch.object(self.comms, "update_draft_status", side_effect=OSError("disk full")), \
             patch.object(self.comms, "log_send", side_effect=OSError("disk full")):
            out_ok, err_ok = self.run_cli("send", "--draft", "#1", code=0,
                                          env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("sent draft #1", out_ok)
        self.assertIn("do not retry", err_ok)
        self.assertIn("could not update ledger", err_ok)
        self.assertIn("could not log send", err_ok)

        # 4) HTTP 401 in _prove_sent with ensure_token raising OSError -> returns exit 3, never exit 2.
        orig_open = self.provider.open

        def open_401_on_get(req, timeout):
            if req.get_method() == "GET" and "/messages/" in req.full_url:
                stream = io.BytesIO(b'{"error": "invalid"}')
                stream.status = 401
                return stream
            return orig_open(req, timeout)

        orig_ensure = self.gmail.ensure_token

        def fail_force_refresh(commslib, caller_a, acct_a, *, force_refresh=False, **kw):
            if force_refresh:
                raise OSError("disk IO error")
            return orig_ensure(commslib, caller_a, acct_a, force_refresh=force_refresh, **kw)

        with patch.object(self.provider, "open", side_effect=open_401_on_get), \
             patch.object(self.gmail, "ensure_token", side_effect=fail_force_refresh):
            _, err_p = self.run_cli("send", "--to", "Auto One", "Refresh fail", code=3,
                                    env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"})
        self.assertIn("not proved", err_p)

    def test_skill_frontmatter_description_not_truncated(self):
        skill_text = (HERE.parent / "skills/gmail/SKILL.md").read_text(encoding="utf-8")
        parts = skill_text.split("---", maxsplit=2)
        self.assertEqual(len(parts), 3)
        desc_line = next(ln for ln in parts[1].splitlines() if ln.startswith("description:"))
        self.assertTrue(desc_line.split(":", maxsplit=1)[1].strip().startswith('"'))
        self.assertIn("send draft #N.", desc_line)

    def test_unicode_line_separators_refused_in_subject(self):
        for sep_name, sep in (("LS", "\u2028"), ("PS", "\u2029")):
            with self.subTest(sep=sep_name):
                self.provider.requests.clear()
                self.provider.drafts.clear()
                self.provider.sent_raw.clear()
                _, err_d = self.run_cli("send", "--to", "Confirm One", "--subject", f"Part1{sep}Part2", "Body", code=2)
                self.assertIn("control", err_d)
                _, err_s = self.run_cli(
                    "send", "--to", "Auto One", "--subject", f"Part1{sep}Part2", "Body", code=2,
                    env_extra={"CLAUDE_CODE_SESSION_ATTENDED": "1"},
                )
                self.assertIn("control", err_s)
                posts = [r for r in self.provider.requests if r["method"] == "POST"]
                self.assertEqual(posts, [])
                self.assertEqual(self.provider.drafts, {})
                self.assertEqual(self.provider.sent_raw, [])

    def test_draft_ledger_preflight_and_post_write_guard(self):
        # Seed a clean first draft so comms_state_dir and drafts.jsonl exist.
        self.run_cli("send", "--to", "Confirm One", "Seed draft", code=4)
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        cdir = self.comms.account_paths(book["accounts"][0], book=book)["comms_state_dir"]
        drafts_p = cdir / "drafts.jsonl"
        props_p = cdir / "proposals.json"
        sends_p = cdir / "sends.jsonl"
        before_drafts = len(self.provider.drafts)

        # 1) Loose custody on drafts.jsonl refuses exit 2 BEFORE POST /drafts.
        os.chmod(drafts_p, 0o644)
        _, err_d = self.run_cli("send", "--to", "Confirm One", "No remote draft", code=2)
        self.assertIn("drafts.jsonl", err_d)
        self.assertEqual(len(self.provider.drafts), before_drafts)
        os.chmod(drafts_p, 0o600)

        # 2) Loose custody on proposals.json refuses exit 2 BEFORE POST /drafts.
        props_p.write_text('{"v": 1, "proposals": []}\n', encoding="utf-8")
        os.chmod(props_p, 0o644)
        _, err_p = self.run_cli("send", "--to", "Confirm One", "No remote draft 2", code=2)
        self.assertIn("proposals.json", err_p)
        self.assertEqual(len(self.provider.drafts), before_drafts)
        os.chmod(props_p, 0o600)

        # 3) Post-POST record_draft OSError emits stderr warning, logs exit=4 in sends.jsonl, and exits 4.
        before_sends = len(sends_p.read_text(encoding="utf-8").splitlines())
        with patch.object(self.gmail, "load_comms", return_value=(self.comms, self.common, None)), \
             patch.object(self.comms, "record_draft", side_effect=OSError("disk full")):
            out_w, err_w = self.run_cli("send", "--to", "Confirm One", "Post-POST error", code=4)
        self.assertIn("ledger warning", out_w)
        self.assertIn("draft was created in Gmail", err_w)
        self.assertEqual(len(self.provider.drafts), before_drafts + 1)
        after_rows = [json.loads(ln) for ln in sends_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(after_rows), before_sends + 1)
        self.assertEqual(after_rows[-1]["exit"], 4)

    def test_send_draft_dry_run_parity_with_real_send(self):
        self.run_cli("send", "--to", "Confirm One", "Parity draft", code=4)
        caller = self.comms.caller_scope()
        book = self.comms.load_book(reg=caller.reg)
        cdir = self.comms.account_paths(book["accounts"][0], book=book)["comms_state_dir"]
        sends_p = cdir / "sends.jsonl"
        orig_sends = sends_p.read_text(encoding="utf-8")
        att = {"CLAUDE_CODE_SESSION_ATTENDED": "1"}

        # (a) sends.jsonl mode 0644 -> --dry-run refuses exit 2 matching real send.
        os.chmod(sends_p, 0o644)
        _, err_mode = self.run_cli("send", "--draft", "#1", "--dry-run", code=2, env_extra=att)
        self.assertIn("sends.jsonl", err_mode)
        os.chmod(sends_p, 0o600)

        # (b) sends.jsonl corrupt -> --dry-run refuses exit 2 matching real send.
        sends_p.write_text("{corrupt\n", encoding="utf-8")
        _, err_corrupt = self.run_cli("send", "--draft", "#1", "--dry-run", code=2, env_extra=att)
        self.assertIn("sends.jsonl", err_corrupt)
        sends_p.write_text(orig_sends, encoding="utf-8")
        os.chmod(sends_p, 0o600)

        # (c) non-canonical partial scope ("READ_SCOPE gmail.compose") -> --dry-run refuses exit 2 matching real send.
        tok_p = self.paths["token_path"]
        orig_tok = tok_p.read_text(encoding="utf-8")
        tok_obj = json.loads(orig_tok)
        tok_obj["scope"] = f"{READ_SCOPE} gmail.compose"
        tok_obj["scopes"] = [READ_SCOPE, "gmail.compose"]
        tok_p.write_text(json.dumps(tok_obj), encoding="utf-8")
        os.chmod(tok_p, 0o600)
        _, err_scope_dr = self.run_cli("send", "--draft", "#1", "--dry-run", code=2, env_extra=att)
        self.assertIn("scopes", err_scope_dr)
        _, err_scope_real = self.run_cli("send", "--draft", "#1", code=2, env_extra=att)
        self.assertIn("scopes", err_scope_real)
        tok_p.write_text(orig_tok, encoding="utf-8")
        os.chmod(tok_p, 0o600)
        self.assertEqual(len(self.provider.sent_raw), 0)


if __name__ == "__main__":
    ROOT = suite_root()
    sys.path.insert(0, str(HERE.parents[1] / "regatta/tests"))
    import own_config
    own_config.own(ROOT, "modules/gmail-rig/tests/check.sh")
    loader = importlib.machinery.SourceFileLoader("gmail_send_cli", str(HERE.parent / "bin/gmail-rig"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    CLI = importlib.util.module_from_spec(spec)
    loader.exec_module(CLI)
    unittest.main()
