"""The reply call on a stand-in `claude` and a stand-in login walk: no model, no network, no live config (S10)."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from typing import Any
from unittest.mock import patch

import comms as suite

ROOT = Path()
CLAUDE = """#!%s
import json, os, sys
from pathlib import Path
here = Path(__file__).parent
with (here / "calls.jsonl").open("a") as out:
    out.write(json.dumps(dict(argv=sys.argv[1:], stdin=sys.stdin.read(), cwd=os.getcwd(), held=os.listdir("."),
        login=os.environ.get("CLAUDE_CONFIG_DIR"),
        key=[k for k in os.environ if k.startswith(("ANTHROPIC_", "CLAUDE_CODE_USE_"))])) + "\\n")
answer = json.loads((here / "answer.json").read_text())
sys.stdout.write(answer["out"])
sys.exit(answer["exit"])
"""
ACCOUNT = """#!%s
import json, sys
from pathlib import Path
here = Path(__file__).parent
(here / "pick.json").write_text(json.dumps(sys.argv[1:]))
answer = json.loads((here / "login.json").read_text())
print(json.dumps(answer))
sys.exit(0 if "account" in answer else 3)
"""


def result(text: object, **more: Any) -> str:
    return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text,
                       "stop_reason": "end_turn", "total_cost_usd": 0.0125, **more})


class ReplyCall(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(dir=ROOT))
        self.cfg, self.projects = self.root / "config", self.root / "hm/projects"
        self.anchor = self.projects / "acme"
        (self.cfg / "comms").mkdir(parents=True)
        self.anchor.mkdir(parents=True)
        suite.init_repo(self.anchor)
        self.reg: dict[str, Any] = {"repos": {"acme": {}, "vault": {"knowledge": True}}, "scopes": {
            "acme": {"repos": ["acme"], "confidential": True, "berths": [c.common.host_name()]}}}
        registry = self.root / "repos.json"
        registry.write_text(json.dumps(self.reg))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GATE_", "ANTHROPIC_"))}
        env.update(HOME=str(self.root / "hm"), REGATTA_CONFIG=str(self.cfg), REGATTA_STATE=str(self.root / "state"),
                   CLAUDE_REPOS_JSON=str(registry), CLAUDE_BIN=str(self.script("claude", CLAUDE)),
                   GATE_ACCOUNT=str(self.script("account", ACCOUNT)))
        for patcher in (patch.dict(os.environ, env, clear=True), patch.object(c.common, "CONFIG", self.cfg)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.playbook = self.root / "playbook.md"
        self.playbook.write_text("Answer questions about opening hours: 9 to 5.\n")
        self.login("acct-a", "login-a")
        self.answer(result("We open at nine."))
        self.account = dict(id="me", rig="gmail", address=suite.em("owner", "ex.example"), scopes=["public"],
                            playbook=str(self.playbook), watch=c.common.host_name())
        self.caller = c.Caller("open:", attended=False, terminal=False, reg=self.reg)
        self.read: list[str] = []
        self.sent: list[tuple[str, str]] = []
        self.err = ""

    def script(self, name: str, text: str) -> Path:
        path = self.root / name
        path.write_text(text % sys.executable)
        path.chmod(0o700)
        return path

    def login(self, account: str, folder: str = "") -> None:
        env = {"CLAUDE_CONFIG_DIR": str(self.root / folder)} if folder else {}
        (self.root / "login.json").write_text(json.dumps(dict(account=account, env=env) if account else dict(skipped=[])))

    def answer(self, out: str, code: int = 0) -> None:
        (self.root / "answer.json").write_text(json.dumps(dict(out=out, exit=code)))

    def calls(self) -> list[dict[str, Any]]:
        path = self.root / "calls.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def book(self) -> tuple[Any, Any]:
        (self.cfg / "comms/book.json").write_text(json.dumps(dict(v=1, accounts=[self.account], contacts=[])))
        book = c.load_book(reg=self.reg)
        return book, book["accounts"][0]

    def run_pass(self, *threads: str, code: int = 4, rows: Any = None, found: Any = None) -> dict[str, int]:
        def read(thread: str) -> Any:
            self.read.append(thread)
            return [dict(role="contact", sender="Friend", domain="", subject="Hours", text="When do you open?")] if rows is None else rows

        def send(thread: str, text: str) -> int:
            self.sent.append((thread, text))
            return code

        book, acct = found or self.book()
        err = io.StringIO()
        with redirect_stderr(err):
            tally = c.reply_calls(book, self.caller, acct, threads, read=read, send=send)
        self.err = err.getvalue()
        return dict(tally)

    def report(self) -> dict[str, Any]:
        return dict(c.sends_report(self.book()[0], self.caller)[0])

    def test_one_call_holds_the_thread_and_the_playbook_and_no_tool(self) -> None:
        self.assertEqual(self.run_pass("t1", "t1"), {"asked": 1, "drafted": 1})
        self.assertEqual(self.sent, [("t1", "We open at nine.")])
        [call] = self.calls()
        argv = call["argv"]
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        for flag in ("-p", "--safe-mode", "--restricted", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--model") + 1], "sonnet")
        self.assertEqual(json.loads(call["stdin"]), dict(
            playbook="Answer questions about opening hours: 9 to 5.",
            thread=[dict(role="contact", sender="Friend", domain="", subject="Hours", text="When do you open?")]))
        # What a stranger or the owner wrote is on no command line, which every user of the host can read.
        self.assertFalse([a for a in argv if "opening hours" in a or "When do you open" in a])
        self.assertEqual(call["held"], [])
        self.assertFalse(Path(call["cwd"]).exists())
        row = self.report()
        self.assertEqual((row["reply_calls"], row["cost_usd"], row["tried"]), (1, 0.0125, 0))

    def test_a_thread_has_one_call_a_day_whatever_came_of_it(self) -> None:
        self.answer(result("NO_REPLY"))
        self.assertEqual(self.run_pass("t1"), {"asked": 1, "none": 1})
        self.answer(result("We open at nine."))
        self.assertEqual(self.run_pass("t1", "t2"), {"asked": 1, "drafted": 1})
        self.assertEqual((self.read, [t for t, _ in self.sent]), (["t1", "t2"], ["t2"]))
        with patch.object(c.comms_reply.time, "time", return_value=time.time() + 86401):
            self.assertEqual(self.run_pass("t1"), {"asked": 1, "drafted": 1})
        # A pass that keeps failing brings the same message in again: it is not asked about twice.
        for days, at, asked in ((2, time.time() - 60, {}), (2, time.time() + 1.5 * 86400, {"asked": 1, "drafted": 1})):
            with patch.object(c.comms_reply.time, "time", return_value=time.time() + days * 86400 + 60):
                self.assertEqual(self.run_pass("t2", rows=[dict(role="contact", text="When?", at=at * 1000)]), asked)
        [ledger] = self.root.rglob("reply-calls.json")
        self.assertEqual(ledger.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("t1", ledger.read_text())
        self.assertTrue(c.check_report(self.caller)["ready"])  # custody knows the new files
        ledger.write_text("{")
        self.assertEqual(self.run_pass("t3"), {})  # the replies stop; the pass, and its new mail, do not
        self.assertIn("reply-calls.json does not read", self.err)
        [finding] = c.check_report(self.caller)["findings"]
        self.assertIn("reply-calls.json does not read", finding["why"])

    def test_the_attempt_is_on_record_before_the_call(self) -> None:
        with patch.object(c.comms_reply, "_ask", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_pass("t1")
        self.assertEqual(self.run_pass("t1"), {})
        self.assertEqual(self.calls(), [])

    def test_only_a_whole_plain_answer_is_a_reply(self) -> None:
        for text in ("NO_REPLY", " NO_REPLY\n", "NO_REPLY: the playbook is silent", "Nothing to say. NO_REPLY", "", " \n",
                     "NO\\_REPLY", "No reply."):
            self.answer(result(text))
            self.assertEqual(self.run_pass("quiet" + text), {"asked": 1, "none": 1}, text)
        self.answer(result("Hi\r\n\x1b[31mthere\x00\u202e\tyou, 9\u202fAM, 1\u00a0200\u2028a\rb \u0645\u06cc\u200c\u062e"))
        self.assertEqual(self.run_pass("dirty"), {"asked": 1, "drafted": 1})
        self.assertEqual([text for _, text in self.sent], ["Hi\n[31mthere\tyou, 9 AM, 1 200\na\nb \u0645\u06cc\u200c\u062e"])

    def test_a_playbook_changed_during_the_pass_is_the_next_calls(self) -> None:
        ask, asked = c.comms_reply._ask, []

        def edited(setup: Any, rows: Any) -> Any:
            asked.append(setup.playbook)
            self.playbook.write_text("Closed today." if len(asked) == 1 else " ")
            return ask(setup, rows)

        with patch.object(c.comms_reply, "_ask", edited):
            self.assertEqual(self.run_pass("t1", "t2", "t3"), {"asked": 2, "drafted": 2})
        self.assertEqual(asked, ["Answer questions about opening hours: 9 to 5.", "Closed today."])
        self.assertIn("the playbook is empty", self.err)

    def test_a_failed_call_ends_the_calls_and_never_the_pass(self) -> None:
        for name, out, code, cost in (
                ("limit", result("You've hit your limit", is_error=True), 1, 0.0125), ("exit", result("text"), 1, 0.0125),
                ("kind", result("text", subtype="error_during_execution"), 0, 0.0125), ("shape", result(["text"]), 0, 0.0125),
                ("prose", "not JSON", 0, 0.0), ("array", "[]", 0, 0.0), ("cost", result("x", is_error=True, total_cost_usd="1"), 0, 0.0)):
            before = self.report()["cost_usd"]
            self.answer(out, code)
            self.assertEqual(self.run_pass(name, name + "2"), {"asked": 1}, name)
            self.assertIn("no more reply calls in this pass", self.err)
            self.assertAlmostEqual(self.report()["cost_usd"] - before, cost, msg=name)
        self.assertEqual(self.sent, [])
        with patch.object(c.comms_reply, "CALL_TIMEOUT", 0.01):
            self.assertEqual(self.run_pass("slow"), {"asked": 1})
        with patch.dict(os.environ, CLAUDE_BIN=str(self.root / "gone")):
            self.assertEqual(self.run_pass("gone"), {"asked": 1})

    def test_a_cut_or_endless_answer_is_that_threads_alone(self) -> None:
        for name, out in (("cut", result("We open", stop_reason="max_tokens")), ("long", result("x" * 9000))):
            self.answer(out)
            self.assertEqual(self.run_pass(name, name + "2"), {"asked": 2, "none": 2}, name)
            self.assertIn("not used", self.err)
        self.assertEqual((self.sent, self.report()["cost_usd"]), ([], 0.05))

    def test_a_flood_of_threads_stops_at_the_days_cap(self) -> None:
        with patch.object(c.comms_reply, "CALLS_A_DAY", 3):
            self.assertEqual(self.run_pass(*(f"t{n}" for n in range(9))), {"asked": 3, "drafted": 3})
            self.assertIn("3 reply calls are used", self.err)
            with patch.object(c.comms_reply.time, "time", return_value=time.time() + 86401):
                self.assertEqual(self.run_pass("t9"), {"asked": 1, "drafted": 1})  # the kept attempts count for their day alone
        self.assertEqual(len(self.read), 4)

    def test_each_outcome_of_the_rigs_own_reply_is_counted(self) -> None:
        for code, word in ((0, "sent"), (2, "refused"), (3, "unproved"), (4, "drafted")):
            self.assertEqual(self.run_pass(f"t{code}", code=code), {"asked": 1, word: 1})

    def test_nothing_is_asked_or_picked_where_nothing_is_to_be_answered(self) -> None:
        self.assertEqual(self.run_pass(), {})
        self.assertEqual(self.run_pass("t1", rows=[]), {})
        self.caller = c.Caller("open:", attended=True, terminal=True, reg=self.reg)
        self.assertEqual(self.run_pass("t2"), {})
        self.assertIn("run by hand", self.err)
        self.caller = c.Caller("open:", attended=False, terminal=False, reg=self.reg)
        del self.account["playbook"]
        self.assertEqual(self.run_pass("t3"), {})
        self.assertFalse((self.root / "pick.json").exists())
        self.assertEqual((self.calls(), self.read), ([], ["t1"]))

    def test_an_unread_or_switched_off_call_spends_no_attempt(self) -> None:
        self.playbook.write_text(" \n")
        self.assertEqual(self.run_pass("t1"), {})
        self.assertIn("the playbook is empty", self.err)
        self.assertFalse(c.check_report(self.caller)["ready"])
        for bad in ("x" * 16_001, "\u0436" * 35_000, None):
            self.playbook.unlink()
            if bad:
                self.playbook.write_text(bad)
            else:
                os.mkfifo(self.playbook)
            self.assertEqual(self.run_pass("t1"), {})
            self.assertIn("over 16000 characters" if bad else "no regular file", self.err)
        self.playbook.unlink()
        self.assertEqual(self.run_pass("t1"), {})
        findings = c.check_report(self.caller)["findings"]
        self.assertEqual([(f["entry"], f["why"]) for f in findings], [("me", "the playbook does not read: no reply call")])
        self.account["watch"] = "another-host"  # its file stands on the host that watches
        self.book()
        self.assertTrue(c.check_report(self.caller)["ready"])
        self.playbook.write_text("Answer.")
        for name, value in (("PROVIDER", "off"), ("PROVIDER", "codex"), ("NO_SUCH", "x")):
            with patch.dict(os.environ, {"GATE_COMMS_REPLY_" + name: value}):
                self.assertEqual(self.run_pass("t1"), {}, value)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.run_pass("t1"), {"asked": 1, "drafted": 1})

    def test_the_login_is_the_scopes_and_a_confidential_text_never_leaves_it(self) -> None:
        self.run_pass("t1")
        pick = json.loads((self.root / "pick.json").read_text())
        self.assertEqual(pick[pick.index("--repo") + 1], "vault")
        self.assertEqual(self.calls()[-1]["login"], str(self.root / "login-a"))
        with patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(self.root / "installer")):
            self.run_pass("t2")
            self.assertEqual(self.calls()[-1]["login"], str(self.root / "login-a"))
            self.login("")  # no pick: a public account keeps its caller's login
            self.run_pass("t3")
            self.assertEqual(self.calls()[-1]["login"], str(self.root / "installer"))
        self.playbook = self.anchor / "playbook.md"
        self.playbook.write_text("Answer.")
        private = dict(self.account, id="box", scopes=["acme"], playbook=str(self.playbook))
        suite.write_scope_book(self.anchor, dict(v=1, scope="acme", accounts=[private], contacts=[]))
        c.comms_state.ensure_git_exclude(self.anchor, "/.regatta/")
        self.caller = c.Caller("conf:acme", attended=False, terminal=False, reg=self.reg)
        book = c.load_book(reg=self.reg)
        found = book, next(a for a in book["accounts"] if a["id"] == "box")
        inherited = dict(CLAUDE_CONFIG_DIR=str(self.root / "another"), ANTHROPIC_API_KEY="k", ANTHROPIC_BASE_URL="https://elsewhere.example",
                         CLAUDE_CODE_USE_BEDROCK="1")
        with patch.dict(os.environ, inherited):
            self.login("acct-b", "login-b")
            self.assertEqual(self.run_pass("t1", found=found), {"asked": 1, "drafted": 1})
            pick = json.loads((self.root / "pick.json").read_text())
            self.assertEqual(pick[pick.index("--repo") + 1], str(self.anchor))
            self.assertEqual((self.calls()[-1]["login"], self.calls()[-1]["key"]), (str(self.root / "login-b"), []))
            self.assertTrue(list((self.anchor / ".regatta").rglob("reply-calls.json")))
            made = len(self.calls())
            for account in ("", "acct-c"):
                self.login(account)  # no login has room; then the host's own default folder, named by the walk
                self.run_pass("t" + account, found=found)
                if not account:
                    self.assertIn("no login of the account's scope", self.err)
                    self.assertEqual(len(self.calls()), made)
            self.assertEqual((self.calls()[-1]["login"], self.calls()[-1]["key"], len(self.calls())), (None, [], made + 1))
            gate = c.common.load_source("comms_gate", str(suite.MOD.parent / "regatta/bin/gate"))
            old = {k: v for k, v in vars(gate).items() if k != "claude_env"}
            with patch.object(c.common, "load_source", return_value=types.SimpleNamespace(**old)):
                self.assertEqual(self.run_pass("t9", found=found), {})
                self.assertIn("cannot start a call on the scope's login", self.err)


    def test_a_long_thread_keeps_its_newest_messages_and_says_what_is_cut(self) -> None:
        rows = [dict(sender="A", domain="", subject="s", text=ch * 9000) for ch in "abcd"]
        fit = c.comms_reply._fit(rows)
        self.assertEqual([r["text"][0] for r in fit], ["c", "d"])
        [only] = c.comms_reply._fit([dict(sender="A" * 999, domain="", subject="s", text="z" * 99_999)])
        self.assertTrue(only["text"].endswith("[the rest of this message is cut]"))
        self.assertLess(len(json.dumps(only)), 25_000)
        for text in ("", "z" * 99_999):
            [row] = c.comms_reply._fit([dict(rows[0], text=text, attached=True)])
            self.assertTrue(row["text"].endswith(c.comms_reply.ATTACHED))

    def test_who_was_on_a_message(self) -> None:
        a, b = suite.em("sam", "ex.example"), suite.em("kim", "ex.example")
        for name in ("From", "to", "CC"):
            self.assertTrue(c.on_message([(name, f"Kim <{b}>, Sam <{a.upper()}>")], a), name)
        for pairs in ([("To", b)], [("Reply-To", a)], [("To", f'"{a}" <{b}>')], [("To", "")], []):
            self.assertFalse(c.on_message(pairs, a), pairs)

    def test_machine_mail(self) -> None:
        for pair in (("List-Unsubscribe", "<x>"), ("Return-Path", "<>"), ("RETURN-PATH", " "), ("X-Regatta-Rig", "gmail-rig")):
            self.assertTrue(c.machine_mail([("From", "a"), pair]), pair)
        self.assertFalse(c.machine_mail([("From", "a"), ("Return-Path", "<a>"), ("Subject", "")]))


def main(root: Path) -> int:
    global ROOT, c
    suite.own_config.own(root, "modules/comms/tests/check.sh")
    sys.path.insert(0, str(suite.MOD / "lib"))
    import commslib
    ROOT, c = root, commslib
    done = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(ReplyCall))
    return not done.wasSuccessful()


c: Any = None

if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(main(Path(sys.argv[1]).resolve()))
    with tempfile.TemporaryDirectory(prefix="comms-test-") as made:
        alone = Path(made).resolve()
        suite._prepare_standalone_env(alone)
        sys.exit(main(alone))
