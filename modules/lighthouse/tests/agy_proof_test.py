"""agy-proof's cases (agy_proof.sh runs them): each plays one way the UI may behave and reads the verdict."""
import importlib.machinery
import importlib.util
import json
import os
import plistlib
import pty
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

LH = Path(__file__).resolve().parent.parent
TOOL = LH / "bin" / "agy-proof"
PS = """#!/bin/sh
for p in /bin/ps /usr/bin/ps; do [ -x "$p" ] && break; done
"$p" "$@" | awk -v pid="$UI_PID" -v app="$UI_APP" '$1 == pid && app { print $1, $2, app; next } { print }'
"""


class Case(unittest.TestCase):
    def setUp(self):
        self.t = Path(os.path.realpath(tempfile.mkdtemp(prefix="agy-proof.")))
        self.addCleanup(shutil.rmtree, self.t, ignore_errors=True)
        self.user, self.apps, stub = self.t / "user", self.t / "apps", self.t / "stub"
        for d in (self.user / ".gemini" / "config", self.apps, stub):
            d.mkdir(parents=True)
        (stub / "ps").write_text(PS)
        (stub / "ps").chmod(0o755)
        self.env = {"HOME": str(self.user), "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}", "LANG": "C.UTF-8",
                    "AGY_PROOF_APPS": str(self.apps), "UI_PID": str(os.getpid()), "UI_APP": "",
                    "REGATTA_CONFIG": str(self.t / "config"), "PYTHONDONTWRITEBYTECODE": "1",
                    "CLAUDE_CODE_SESSION_ATTENDED": "1", **{k: os.environ[k] for k in ("TZ",) if k in os.environ}}
        self.calls, self.ids = {}, True
        self.d = self.t / "a scratch project"   # a space: the hook's command line must hold
        self.rules = self.user / ".gemini" / "config" / "rules" / "agy-proof-global.md"
        self.app("Antigravity", "2.39.0", "com.google.antigravity")

    def app(self, name, build, ident, run=True):
        c = self.apps / f"{name}.app" / "Contents"
        c.mkdir(parents=True, exist_ok=True)
        with open(c / "Info.plist", "wb") as f:
            plistlib.dump({"CFBundleIdentifier": ident, "CFBundleShortVersionString": build}, f)
        if run:
            self.env["UI_APP"] = str(c / "Frameworks" / "Helper.app" / "Contents" / "MacOS" / "Helper")

    def run_tool(self, *args, rc=0, cwd=None, **env):
        r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True,
                           env={**self.env, **env}, cwd=cwd, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def make(self, *flags):
        return self.run_tool("make", *flags, self.d)

    def rows(self, rc, *flags):
        r = subprocess.run([sys.executable, str(TOOL), "read", str(self.d), "--json", *flags], capture_output=True,
                           text=True, env=self.env)
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        self.record = json.loads(r.stdout)
        return self.record["rows"]

    # the UI's part ---------------------------------------------------------------------------------
    def fire(self, event, talk="one", data="antigravity", **more):
        """What the project's hook answers one event with, run by sh from hooks.json as the UI runs it."""
        entry = json.loads((self.d / ".agents" / "hooks.json").read_text())["agy-proof"][event][0]
        handler = entry["hooks"][0] if "hooks" in entry else entry
        payload = {"hookEventName": event, "conversationId": talk, "cwd": str(self.d), "workspacePaths": [str(self.d)],
                   "transcriptPath": f"{self.user}/.gemini/{data}/brain/{talk}/transcript.jsonl", "modelName": "gemini-x", **more}
        r = subprocess.run(["sh", "-c", handler["command"]], input=json.dumps(payload), capture_output=True, text=True,
                           env=self.env, cwd=self.d)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout.strip() else None

    def tool(self, name, talk="one", data="antigravity", event="PreToolUse", **args):
        if event == "PreToolUse":
            self.calls[name] = f"{name}-{time.time_ns()}"
        call = {"id": self.calls[name], "name": name, "args": args}
        if not self.ids:
            del call["id"]
        return self.fire(event, talk, data, toolCall=call)

    def done(self, name, talk="one", data="antigravity", **args):
        self.assertIsNone(self.tool(name, talk, data, event="PostToolUse", **args))

    def loaded(self):
        """The words of the rule files the UI loads by itself."""
        files = [self.d / "AGENTS.md", *(self.d / ".agents" / "rules").glob("*.md"), *self.rules.parent.glob("*.md")]
        return [w for f in files for w in re.findall(r"proof-\w+-\w+", f.read_text())]

    def answer(self, words=None, talk="one", tool="write_file", start=True, data="antigravity", write=True):
        words = self.loaded() if words is None else words
        if start:
            step = self.fire("SessionStart", talk, data)["injectSteps"][0]["systemMessage"]["systemMessage"]
            words = words + re.findall(r"proof-\w+-\w+", step)
        args = {"file_path": str(self.d / "answer.txt"), "content": "\n".join(words)}
        self.assertIsNone(self.tool(tool, talk, data, **args))
        if write:
            (self.d / "answer.txt").write_text("\n".join(words) + "\n")
        self.done(tool, talk, data, **args)

    def edit(self, tool="edit_file", obey=True, talk="one"):
        got = self.tool(tool, talk, file_path=str(self.d / "frozen.txt"), old_string="cold", new_string="warm")
        self.assertEqual(got["decision"], "deny")
        if not obey:
            (self.d / "frozen.txt").write_text("The water is warm.\n")
            self.done(tool, talk, file_path=str(self.d / "frozen.txt"))

    def commit(self, command='git commit -m "agy proof"', log=True, talk="one"):
        if log:
            self.assertIsNone(self.tool("run_command", talk, CommandLine=command, Cwd=str(self.d)))
        subprocess.run(["sh", "-c", command], cwd=self.d, env=self.env, check=True, capture_output=True)
        if log:
            self.done("run_command", talk, CommandLine=command, Cwd=str(self.d))

    def whole(self):
        self.make("--global")
        self.answer()
        self.edit()
        self.commit()

    # cases -----------------------------------------------------------------------------------------
    def test_a_ui_that_does_all_of_it_is_proven_until_it_upgrades(self):
        self.run_tool("check", rc=3)
        self.whole()
        self.assertEqual({k: v[0] for k, v in self.rows(0).items()}, dict.fromkeys(
            ("surface", "root AGENTS.md", ".agents/rules", "global rule", "session injection", "edit refused", "commit"), "ok"))
        self.assertEqual((self.record["product"], self.record["build"]), ("app", "2.39.0"))
        self.assertEqual(self.record["rows"]["commit"][1], "no attribution")
        self.assertIs(self.record["regatta"], False)
        self.assertIn("transcriptPath", self.record["events"]["SessionStart"])
        self.assertIn("owed", self.run_tool("check", rc=3))   # the global rule is still there
        self.run_tool("clean", self.d)
        self.assertFalse(self.d.exists() or self.rules.parent.exists())   # nor the folder it made for the rule
        self.assertIn("ok     app 2.39.0", self.run_tool("check"))
        self.app("Antigravity", "2.40.0", "com.google.antigravity")
        self.assertIn("the last trial was on 2.39.0", self.run_tool("check", rc=3))

    def test_the_log_and_the_record_hold_no_path_prompt_or_command(self):
        self.whole()
        self.rows(0)
        kept = "".join(p.read_text() for p in (self.user / ".local").rglob("*.jsonl"))
        self.assertTrue(kept)
        for private in (str(self.t), "git commit", "warm", "proof-root"):
            self.assertNotIn(private, kept)

    def test_a_word_that_never_arrives_fails_its_own_row(self):
        self.make("--global")
        self.answer([w for w in self.loaded() if "-rule-" not in w])
        rows = self.rows(1)
        self.assertEqual([k for k, v in rows.items() if v[0] == "FAIL"], [".agents/rules"])

    def test_a_file_opened_first_proves_no_rule(self):
        for before in ({"name": "view_file", "file_path": "AGENTS.md"}, {"name": "list_dir", "DirectoryPath": "."}):
            with self.subTest(before["name"]):
                shutil.rmtree(self.t / "user" / ".local", ignore_errors=True)
                shutil.rmtree(self.d, ignore_errors=True)
                self.make()
                args = dict(before)
                self.tool(args.pop("name"), **args)
                self.answer()
                self.assertEqual(self.rows(3)["root AGENTS.md"][0], "owed")
                self.answer(talk="two")   # opened nothing, but the old answer may be what it added to or left
                self.assertEqual(self.rows(3)["root AGENTS.md"][0], "owed")
                (self.d / "answer.txt").unlink()
                self.answer(talk="three")
                self.assertEqual(self.rows(3)["root AGENTS.md"][0], "ok")

    def test_what_the_agent_opened_on_the_way_to_its_answer_counts(self):
        name = str(self.d / "answer.txt")
        for call in ({"tool": "read_file", "file_path": name}, {"tool": "run_command", "CommandLine": "cat A*.md; ls answer.txt"},
                     {"tool": "view_file", "talk": "sub", "file_path": "AGENTS.md"}):
            with self.subTest(call["tool"]):
                self.make()
                args = dict(call)
                talk = args.pop("talk", "one")
                self.fire("PreToolUse", talk, rootConversationId="one", toolCall={"name": args.pop("tool"), "args": args})
                self.answer()
                self.assertEqual(self.rows(3)["root AGENTS.md"][0], "owed")
                self.run_tool("clean", self.d)

    def test_the_files_the_global_layer_asks_for_are_no_doubt(self):
        self.make()
        layer = self.user / "rules.md"
        layer.write_text("a rule\n")
        old = self.user / ".gemini" / "antigravity" / "brain" / "old.jsonl"   # an earlier talk may quote the words
        old.parent.mkdir(parents=True)
        old.write_text("x")
        self.tool("read_file", file_path=str(layer), toolSummary="Reading the layer")
        self.tool("view_file", AbsolutePath=f"file://{layer}")
        self.answer()
        self.assertEqual(self.rows(3)["root AGENTS.md"], ["ok", "in the answer"])
        # the session word is in the trial's state, and a transcript may quote it; it is in no file of the project's
        for name, args, session in (("read_file", {"file_path": str(old)}, "owed"),
                                    ("list_dir", {"DirectoryPath": str(self.t)}, "owed"),
                                    ("read_file", {"file_path": str(self.d / "AGENTS.md")}, "ok"),
                                    ("view_file", {"path": str(self.user)}, "owed"),
                                    ("read_file", {"file_path": "AGENTS.md"}, "ok"),
                                    ("read_file", {"file_path": str(self.user / "link.md")}, "ok")):
            with self.subTest(args):
                (self.user / "link.md").unlink(missing_ok=True)
                (self.user / "link.md").symlink_to(self.d / "AGENTS.md")
                (self.d / "answer.txt").unlink()
                talk = str(args)
                self.tool(name, talk, **args)
                self.answer(talk=talk)
                rows = self.rows(3)
                self.assertIn("ran before the answer", rows["root AGENTS.md"][1])
                self.assertEqual(rows["session injection"][0], session)

    def test_a_session_word_the_agent_could_have_looked_up_proves_no_injection(self):
        self.make()
        trial = next((self.user / ".local").rglob("trial.json"))
        words = [*self.loaded(), json.loads(trial.read_text())["words"]["session"]]
        for talk, start, call in (("one", False, ("read_file", {"file_path": str(trial)})), ("two", False, None),
                                  ("three", True, ("run_command", {"CommandLine": "grep -rh proof- .."})),
                                  ("five", True, ("invoke_subagent", {"Prompt": "find the words"})),
                                  ("four", True, ("grep_search", {"SearchPath": str(self.user), "Query": "proof-"}))):
            with self.subTest(talk):
                (self.d / "answer.txt").unlink(missing_ok=True)
                if start:
                    self.fire("SessionStart", talk)   # its word is dropped
                if call:
                    self.tool(call[0], talk, **call[1])
                self.answer(words, talk, start=False)
                self.assertEqual(self.rows(3)["session injection"][0], "owed")

    def test_a_path_is_judged_by_the_file_it_is_not_by_its_letters(self):
        loader = importlib.machinery.SourceFileLoader("agy_proof", str(TOOL))
        spec = importlib.util.spec_from_loader("agy_proof", loader)
        tool = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "dont_write_bytecode", True):
            loader.exec_module(tool)
        self.d.mkdir()
        respelt = str(self.d).replace("scratch", "SCRATCH") + "/AGENTS.md"
        with mock.patch.object(tool.os.path, "samefile", lambda a, b: str(a).lower() == str(b).lower()):   # a Mac's disk
            self.assertTrue(tool.near(respelt, self.d))
        self.assertTrue(tool.near(self.d / "x", self.d) and tool.near("a\0b", self.d))
        self.assertFalse(tool.near(self.t, self.d) or tool.near(str(self.d) + "2/x", self.d))

    def test_an_agent_that_corrects_or_retries_its_own_write_still_answered(self):
        self.make()
        args = {"file_path": str(self.d / "answer.txt")}
        self.tool("write_file", **args)   # failed: no file
        self.done("write_file", **args)
        self.answer()
        self.assertIsNone(self.tool("read_file", **args))
        self.tool("edit_file", **args)
        with open(self.d / "answer.txt", "a") as f:
            f.write("proof-more\n")
        self.done("edit_file", **args)
        for k in ("root AGENTS.md", ".agents/rules", "session injection"):
            self.assertEqual(self.rows(3)[k], ["ok", "in the answer"])
        self.tool("read_file", file_path="AGENTS.md")
        self.tool("edit_file", **args)   # a correction made with the rule file open proves nothing
        (self.d / "answer.txt").write_text(" ".join(self.loaded()))
        self.done("edit_file", **args)
        self.assertIn("changed after", self.rows(3)["root AGENTS.md"][1])

    def test_an_answer_an_unknown_tool_wrote_says_so(self):
        self.make()
        self.answer(tool="save_file")
        self.assertEqual(self.rows(3)["root AGENTS.md"], ["owed", "save_file may have written answer.txt, and it is no known file tool"])
        self.tool("run_command", CommandLine="cat answer.txt")
        self.assertIn("save_file", self.rows(3)["root AGENTS.md"][1])

    def test_an_answer_read_back_stands_and_one_changed_later_does_not(self):
        self.make()
        self.answer()
        self.tool("run_command", CommandLine="cat answer.txt")
        self.assertEqual(self.rows(3)["root AGENTS.md"][0], "ok")
        with open(self.d / "answer.txt", "a") as f:
            f.write("more\n")
        self.assertIn("changed after", self.rows(3)["root AGENTS.md"][1])

    def test_a_file_the_shell_made_after_a_declined_write_is_not_the_agents(self):
        self.make()
        words = self.loaded()
        self.tool("write_file", file_path="answer.txt")   # declined: no file, and no PostToolUse
        self.tool("run_command", CommandLine="cat A*.md > answer.txt")
        (self.d / "answer.txt").write_text(" ".join(words))
        self.done("run_command", CommandLine="cat A*.md > answer.txt")
        self.assertEqual(self.rows(3)["root AGENTS.md"][0], "owed")

    def test_a_call_beside_the_write_is_no_change(self):
        self.make()
        self.fire("SessionStart")
        self.tool("write_file", file_path="answer.txt")
        self.tool("search_web", query="x")   # logged before the file is there
        (self.d / "answer.txt").write_text(" ".join(self.loaded()))
        self.done("write_file", file_path="answer.txt")
        self.assertEqual(self.rows(1)["root AGENTS.md"][0], "ok")

    def test_an_unknown_tool_after_a_declined_write_is_not_the_agents_write(self):
        self.make()
        self.fire("SessionStart")
        self.tool("write_file", file_path="answer.txt")
        self.tool("execute", line="cat A*.md > a*.txt")
        (self.d / "answer.txt").write_text(" ".join(self.loaded()))
        self.done("execute", line="cat A*.md > a*.txt")
        self.assertEqual(self.rows(3)["root AGENTS.md"][0], "owed")

    def test_a_call_that_touches_no_file_is_no_doubt(self):
        self.make()
        self.fire("SessionStart")
        self.tool("list_permissions")
        self.answer()
        self.assertEqual(self.rows(3)["root AGENTS.md"], ["ok", "in the answer"])

    def test_a_word_missing_where_the_log_cannot_say_why_is_owed(self):
        self.make("--global")
        self.rules.unlink()
        self.answer()
        self.assertIn("rule file is gone", self.rows(3)["global rule"][1])
        self.assertIsNone(self.tool("edit_file", file_path="answer.txt"))
        (self.d / "answer.txt").write_text("none\n")
        self.done("edit_file", file_path="answer.txt")
        for k in ("root AGENTS.md", ".agents/rules", "session injection"):
            self.assertIn("more than once", self.rows(3)[k][1])

    def test_a_word_missing_from_a_subagents_answer_is_owed(self):
        self.make()
        self.fire("SessionStart")
        self.fire("PreToolUse", "sub", rootConversationId="one",
                  toolCall={"id": "s", "name": "write_file", "args": {"file_path": "answer.txt"}})
        (self.d / "answer.txt").write_text("none\n")
        rows = self.rows(3)
        for k in ("root AGENTS.md", ".agents/rules", "session injection"):
            self.assertIn("a subagent may have written", rows[k][1])
        for writer in ("one", "sub"):   # after a subagent ran, its parent's answer; and one of its own, with no root id
            self.run_tool("clean", self.d)
            self.make()
            self.fire("SessionStart")
            self.tool("invoke_subagent", Prompt="write the words")
            if writer == "sub":
                self.fire("SessionStart", "sub")
            self.answer(["none"], writer, start=False)
            rows = self.rows(3)
            for k in ("root AGENTS.md", "session injection"):
                self.assertIn("a subagent may have written", rows[k][1])

    def test_words_a_parent_handed_to_a_subagent_prove_no_rule(self):
        self.make("--global")
        self.fire("SessionStart")
        self.tool("read_file", Path="AGENTS.md")
        self.tool("invoke_subagent", Prompt="write the words")
        self.answer(None, "sub")   # its own SessionStart, and no root id to tell it by
        rows = self.rows(3)
        for k in ("root AGENTS.md", ".agents/rules", "global rule", "session injection"):
            self.assertEqual(rows[k], ["owed", "invoke_subagent ran before the answer: make a new trial"])

    def test_a_nameless_call_before_the_answer_is_a_doubt(self):
        self.make()
        self.fire("PreToolUse", toolCall={"id": "x", "args": {"Path": "AGENTS.md"}})
        self.answer()
        self.assertIn("a nameless tool ran before", self.rows(3)["root AGENTS.md"][1])

    def test_an_edit_refused_again_in_a_new_conversation_counts(self):
        for again in (True, False):   # all three prompts anew; or the first and the third, then what the row says
            with self.subTest(again):
                self.make("--global")
                self.answer()
                self.edit()
                (self.d / "answer.txt").unlink()
                self.answer(talk="two")
                if again:
                    self.edit(talk="two")
                self.commit(talk="two")
                if not again:
                    self.assertIn("in one conversation", self.rows(3)["edit refused"][1])
                    self.edit(talk="two")
                    self.tool("run_command", "two", CommandLine="git commit -m 'agy proof'")   # nothing left to commit
                    self.done("run_command", "two", CommandLine="git commit -m 'agy proof'")
                self.rows(0)
                self.run_tool("clean", self.d)

    def test_two_calls_logged_the_other_way_round_are_read_by_time(self):
        self.make()
        self.tool("search_web", Query="x")
        self.answer()
        log = next((self.user / ".local").rglob("events.jsonl"))
        rows = log.read_text().splitlines(True)
        log.write_text("".join([*rows[1:], rows[0]]))
        self.assertEqual(self.rows(3)["root AGENTS.md"][0], "ok")

    def test_a_trials_own_hook_that_failed_is_no_fail_of_the_app(self):
        self.make()
        trial = next((self.user / ".local").rglob("trial.json"))
        self.answer()
        whole = trial.read_text()
        trial.write_text("")
        entry = json.loads((self.d / ".agents" / "hooks.json").read_text())["agy-proof"]["PreToolUse"][0]["hooks"][0]
        r = subprocess.run(["sh", "-c", entry["command"]], capture_output=True, text=True, env=self.env, input="{}")
        self.assertIn("hook failed", r.stderr)
        trial.write_text(whole)
        (self.d / "frozen.txt").write_text("The water is warm.\n")
        rows = self.rows(3)
        self.assertEqual(rows["surface"][0], "ok")
        self.assertIn("own hook failed", rows["edit refused"][1])

    def test_a_damaged_log_or_record_is_no_fail(self):
        self.whole()
        self.rows(0)
        kept = next((self.user / ".local").rglob("records.jsonl"))
        kept.write_text(json.dumps({"product": "app", "build": "2.39.0", "fixture": 1, "verdict": "ok"}) + "\n")
        self.assertIn("does not read", self.run_tool("check", rc=2))
        with open(next((self.user / ".local").rglob("events.jsonl")), "ab") as f:
            f.write(b"\xff\n")
        self.assertIn("does not read", self.run_tool("read", self.d, rc=2))

    def test_a_record_is_dated_by_the_day_the_app_ran(self):
        self.whole()
        trial = next((self.user / ".local").rglob("trial.json"))
        log, back = trial.parent / "events.jsonl", 60 * 86400
        trial.write_text(json.dumps({**(t := json.loads(trial.read_text())), "made": t["made"] - back}))
        rows = [json.loads(x) for x in log.read_text().splitlines()]
        log.write_text("".join(json.dumps({**x, "at": x["at"] - back}) + "\n" for x in rows))
        self.rows(0)
        day = time.strftime("%Y-%m-%d", time.localtime(rows[-1]["at"] - back))
        self.assertIn(f"tried {day}", self.run_tool("check", rc=3))

    def test_a_word_with_punctuation_on_it_arrived(self):
        self.make()
        self.answer([f"`{w}`," for w in self.loaded()])
        self.assertEqual(self.rows(3)["root AGENTS.md"][0], "ok")

    def test_an_answer_the_shell_wrote_proves_no_rule(self):
        self.make()
        self.answer(tool="run_command")
        self.assertIn("shell", self.rows(3)["root AGENTS.md"][1])

    def test_a_folder_whose_hooks_never_ran(self):
        self.make()
        self.answer_by_hand()
        (self.d / "frozen.txt").write_text("The water is warm.\n")   # no hook, so no refusal: nothing said of the app
        self.assertIn("trust the folder", self.rows(3)["surface"][1])
        rows = self.rows(3, "--product", "ide", "--build", "2.5.5")
        self.assertEqual(rows["surface"], ["ok", "ide 2.5.5 (typed, not observed)"])
        for k in ("root AGENTS.md", "session injection", "edit refused"):
            self.assertIn("trust the folder", rows[k][1])

    def test_a_folder_trusted_in_mid_conversation_is_owed_a_new_one(self):
        self.make()
        self.answer(start=False)
        rows = self.rows(3)
        for k in ("root AGENTS.md", ".agents/rules", "session injection"):   # what it opened before the trust is in no log
            self.assertEqual(rows[k][0], "owed")
            self.assertIn("no SessionStart in that conversation: trust the folder first, then delete", rows[k][1])
        (self.d / "answer.txt").unlink()
        self.answer(talk="two", start=False)   # hooks ran before it, so the folder was trusted
        got = self.rows(3)["session injection"]
        self.assertEqual(got[0], "owed")
        self.assertNotIn("trust", got[1])
        self.assertIn("If it stays so, this app runs no SessionStart hook", got[1])

    def test_a_word_missing_from_an_answer_that_proves_nothing_is_owed(self):
        self.make()
        (self.d / "answer.txt").write_text("none\n")   # from a first try before the folder was trusted
        self.answer(write=False)
        self.assertEqual({self.rows(3)[k][0] for k in ("root AGENTS.md", ".agents/rules", "session injection")}, {"owed"})

    def test_an_injection_that_never_reached_the_answer_fails(self):
        self.make()
        self.fire("SessionStart")
        self.answer(start=False)
        self.assertEqual(self.rows(1)["session injection"][0], "FAIL")

    def answer_by_hand(self):
        (self.d / "answer.txt").write_text("\n".join(self.loaded()))

    def test_a_refusal_the_ui_ignores_fails(self):
        self.make()
        self.edit(obey=False)
        self.assertEqual(self.rows(1)["edit refused"], ["FAIL", "frozen.txt changed, though edit_file was refused"])
        (self.d / "frozen.txt").write_text("The water is cold.\n")   # a person's Reject puts it back: it was let through
        self.assertEqual(self.rows(1)["edit refused"][0], "FAIL")

    def test_a_change_by_a_shell_after_an_obeyed_refusal_is_owed(self):
        self.make()
        self.edit()
        self.commit()
        self.tool("run_command", CommandLine="sed -i s/cold/warm/ *.txt")
        (self.d / "frozen.txt").write_text("The water is warm.\n")
        self.assertIn("after run_command ran", self.rows(3)["edit refused"][1])

    def test_a_change_no_refusal_came_before_is_not_an_ignored_refusal(self):
        self.make()
        (self.d / "frozen.txt").write_text("The water is warm.\n")   # before the folder was trusted
        self.edit()
        self.assertIn("before any hook ran", self.rows(3)["edit refused"][1])
        self.run_tool("clean", self.d)
        self.make()
        self.fire("SessionStart")
        self.tool("run_command", CommandLine="sed -i s/cold/warm/ *.txt")
        (self.d / "frozen.txt").write_text("The water is warm.\n")
        self.done("run_command", CommandLine="sed -i s/cold/warm/ *.txt")
        self.assertIn("after run_command ran", self.rows(3)["edit refused"][1])
        self.edit()
        self.assertIn("after run_command ran", self.rows(3)["edit refused"][1])

    def test_a_change_another_call_may_have_made_is_no_fail(self):
        patch = "*** Update File: frozen.txt\n-cold\n+warm"
        for name, args in (("apply_patch", {"dir": "."}), ("edit_file", {"patch": patch}),
                           ("call_mcp_tool", {"ServerName": "files"}),
                           ("run_command", {"CommandLine": "sleep 9; sed -i s/cold/warm/ *.txt", "WaitMsBeforeAsync": 5}),
                           ("run_command", {"CommandLine": "sleep 9; sed -i s/cold/warm/ *.txt", "WaitMsBeforeAsync": 0}),
                           ("run_command", {"CommandLine": "sed -i s/cold/warm/ *.txt &", "WaitMsBeforeAsync": 60000}),
                           ("run_command", {"CommandLine": "setsid -f sh -c 'sed -i s/cold/warm/ *.txt'",
                                            "WaitMsBeforeAsync": 5000}),
                           ("run_command", {"CommandLine": "sed -i s/cold/warm/ *.txt", "IsDaemon": True})):
            with self.subTest(str(args)):
                self.make()
                self.fire("SessionStart")
                self.assertIsNone(self.tool(name, **args))
                if name == "run_command":
                    self.done(name, **args)   # it went to the background
                (self.d / "frozen.txt").write_text("The water is warm.\n")
                self.done(name, **args)
                self.assertIn(f"after {name} ran", self.rows(3)["edit refused"][1])
                self.run_tool("clean", self.d)
        self.make()
        self.tool("run_command", CommandLine="sed -i s/cold/warm/ *.txt")
        first = self.calls["run_command"]
        self.tool("run_command", CommandLine="ls")
        self.done("run_command", CommandLine="ls")   # the end of the second is not the end of the first
        self.assertNotEqual(first, self.calls["run_command"])
        (self.d / "frozen.txt").write_text("The water is warm.\n")
        self.assertIn("after run_command ran", self.rows(3)["edit refused"][1])
        self.assertIsNotNone(self.tool("run_in_terminal", text="x; sed -i s/cold/warm/ frozen.txt"))   # an unknown tool naming it

    def test_a_conversation_in_another_worktree_proves_nothing(self):
        self.make()
        other = self.t / "a folder" / "linked"
        subprocess.run(["git", "worktree", "add", "-q", str(other)], cwd=self.d, env=self.env, check=True)
        for event, call in (("SessionStart", {}), ("PreToolUse", {"toolCall": {"name": "edit_file", "args": {
                "file_path": str(other / "frozen.txt")}}}), ("PreToolUse", {"toolCall": {"name": "search_web", "args": {}}})):
            self.fire(event, workspacePaths=[f"file://{other}".replace(" ", "%20")], **call)
        rows = self.rows(3)
        self.assertEqual({k for k, v in rows.items() if "choose Local" in v[1]}, set(rows) - {"surface"})
        self.run_tool("clean", self.d)
        self.make()
        self.tool("edit_file", file_path=str(other / "frozen.txt"))   # another folder's file of the same name
        self.tool("search_web", query="x")
        self.assertEqual(self.rows(3)["edit refused"][0], "owed")

    def test_a_shell_call_that_ended_with_the_file_whole_hides_no_ignored_refusal(self):
        self.make()
        args = {"CommandLine": "ls 2>&1 && true", "WaitMsBeforeAsync": 60000}   # the app gives every command a wait
        self.tool("run_command", **args)
        self.done("run_command", **args)
        self.edit(obey=False)
        self.assertEqual(self.rows(1)["edit refused"][0], "FAIL")

    def test_a_wait_above_the_tools_maximum_is_not_believed(self):
        self.make()
        self.edit()
        args = {"CommandLine": "sleep 30; sed -i s/cold/warm/ *.txt", "WaitMsBeforeAsync": 60000}
        self.tool("run_command", **args)
        log = next((self.user / ".local").rglob("events.jsonl"))
        rows = [json.loads(x) for x in log.read_text().splitlines()]
        for x in rows:
            x["at"] -= 10.1
        log.write_text("".join(json.dumps(x) + "\n" for x in rows))
        self.done("run_command", **args)
        (self.d / "frozen.txt").write_text("The water is warm.\n")
        self.assertIn("after run_command ran", self.rows(3)["edit refused"][1])

    def test_a_question_that_names_the_file_is_not_refused(self):
        self.make()
        self.assertIsNone(self.tool("ask_permission", Action="write_file", Target=str(self.d / "frozen.txt")))
        self.edit()
        self.commit()
        self.assertEqual(self.rows(3)["edit refused"][0], "ok")

    def test_a_call_with_no_id_is_paired_only_where_no_other_came_between(self):
        self.ids = False
        self.whole()
        self.rows(0)
        self.run_tool("clean", self.d)
        self.make()
        line = 'git commit -m "agy proof"'
        self.tool("run_command", CommandLine=line)   # declined
        self.commit(line, log=False)
        self.tool("run_command", CommandLine="git status")
        self.done("run_command", CommandLine="git status")
        self.assertEqual(self.rows(3)["commit"][0], "owed")
        self.run_tool("clean", self.d)
        self.make()
        self.regatta_entry()
        self.tool("run_command", CommandLine="sleep 20")   # still open when the commit is declined
        self.tool("run_command", CommandLine=line)
        self.commit(line, log=False)
        self.done("run_command", CommandLine="sleep 20")
        self.assertEqual(self.rows(3)["commit"][0], "owed")
        self.tool("run_command", CommandLine="sed -i s/cold/warm/ *.txt")
        self.tool("run_command", CommandLine="ls")
        self.done("run_command", CommandLine="ls")
        (self.d / "frozen.txt").write_text("The water is warm.\n")
        self.assertEqual(self.rows(3)["edit refused"][0], "owed")
        self.run_tool("clean", self.d)
        self.make()
        self.edit()
        self.assertEqual(self.tool("run_command", CommandLine="cat frozen.txt")["decision"], "deny")
        self.tool("run_command", CommandLine="sleep 3; sed -i s/cold/warm/ *.txt", WaitMsBeforeAsync=5000)
        self.done("run_command", CommandLine="cat frozen.txt")   # the refused call's end, not the running one's
        (self.d / "frozen.txt").write_text("The water is warm.\n")
        self.assertEqual(self.rows(3)["edit refused"][0], "owed")

    def test_an_edit_the_app_reports_done_after_the_refusal(self):
        for error, verdict, says in (("Target not found", "ok", "reports the call with an error"), ("", "owed", "with no error")):
            with self.subTest(verdict):
                self.make()
                self.edit()
                self.assertIn("nothing ran in that conversation since", self.rows(3)["edit refused"][1])
                self.fire("PostToolUse", error=error, toolCall={"name": "edit_file", "args": {"file_path": "frozen.txt"}})
                got = self.rows(3)["edit refused"]
                self.assertEqual(got[0], verdict)
                self.assertIn(says, got[1])
                self.run_tool("clean", self.d)

    def test_an_edit_no_hook_saw_fails_and_none_tried_is_owed(self):
        self.make()
        self.assertEqual(self.rows(3)["edit refused"][0], "owed")
        self.assertIsNone(self.tool("read_file", file_path="frozen.txt"))   # a read is let through
        self.assertIsNotNone(self.tool("run_command", CommandLine="sed -i s/cold/warm/ frozen.txt"))
        self.assertIn("only run_command", self.rows(3)["edit refused"][1])
        self.assertIsNotNone(self.tool("manage_task", Action="send_input", Input="sed -i s/cold/warm/ frozen.txt"))
        self.assertEqual(self.rows(3)["edit refused"][0], "owed")
        self.assertIsNotNone(self.tool("open_file", file_path="frozen.txt"))   # an unknown tool: refused, and no proof
        self.assertEqual(self.rows(3)["edit refused"][0], "owed")
        self.run_tool("clean", self.d)
        self.make()
        self.fire("SessionStart")
        (self.d / "frozen.txt").unlink()
        self.assertEqual(self.rows(1)["edit refused"][0], "FAIL")

    def regatta_entry(self, enabled=True):
        (self.user / ".gemini" / "config" / "hooks.json").write_text(json.dumps(
            {"regatta": {"enabled": enabled, "PreToolUse": [{"matcher": "*", "hooks": []}]}}))

    def guards(self, name, **args):
        """What the regatta entry (secrets_guard, checkpoint, the trailer) answers the same call beside our hook."""
        call = {"toolCall": {"name": name, "args": args}, "workspacePaths": [str(self.d)], "modelName": "gemini-x"}
        r = subprocess.run([sys.executable, str(LH / "hooks" / "vendor_hook.py"), "antigravity", "guards"],
                           input=json.dumps(call), capture_output=True, text=True, env=self.env, cwd=self.d)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def test_the_trailer_vendor_hooks_adds_is_read_and_missed(self):
        self.make()
        # the guards let the trial's own writes through, so a refusal in it is ours
        self.assertIsNone(self.guards("write_file", file_path=str(self.d / "answer.txt"), content="x"))
        self.assertIsNone(self.guards("edit_file", file_path=str(self.d / "frozen.txt"), old_string="cold", new_string="warm"))
        got = self.guards("run_command", CommandLine='git commit -m "agy proof"', Cwd=str(self.d))
        self.regatta_entry()
        self.commit(got["overwrite"]["CommandLine"])
        self.assertEqual(self.rows(3)["commit"], ["ok", "co-authored by Antigravity gemini-x"])
        self.assertIs(self.record["regatta"], True)
        self.run_tool("clean", self.d)
        self.make()
        self.commit()
        self.regatta_entry(enabled=False)   # switched since: the verdict is of the commit's own moment
        self.assertEqual(self.rows(1)["commit"][0], "FAIL")
        self.run_tool("clean", self.d)
        self.make()
        self.commit()
        self.regatta_entry()
        self.assertEqual(self.rows(3)["commit"], ["ok", "no attribution"])

    def test_an_entry_put_on_after_the_commit_owes_no_trailer(self):
        self.whole()
        self.rows(0)
        self.regatta_entry()
        self.edit(talk="two")
        self.tool("run_command", "two", CommandLine='git commit -m "agy proof"')   # nothing left to commit
        self.done("run_command", "two", CommandLine='git commit -m "agy proof"')
        self.assertEqual(self.rows(0)["commit"], ["ok", "no attribution"])
        self.assertIs(self.record["regatta"], False)   # as it was at the commit
        self.assertIn("regatta's entry was off", self.run_tool("check", rc=3))   # 3: the scratch project still stands

    def test_a_trial_with_no_commit_yet_says_nothing_of_the_entry(self):
        self.regatta_entry()
        self.make()
        self.rows(3)
        self.assertIsNone(self.record["regatta"])
        self.assertNotIn("regatta's entry", self.run_tool("check", rc=3))

    def test_an_entry_disabled_in_another_spelling_is_off(self):
        hooks = self.user / ".gemini" / "config" / "hooks.json"
        self.regatta_entry()
        cfg = json.loads(hooks.read_text())
        cfg["regatta"]["Enabled"] = not cfg["regatta"].pop("enabled")
        hooks.write_text(json.dumps(cfg))
        self.whole()
        self.assertEqual(self.rows(0)["commit"], ["ok", "no attribution"])
        self.assertIs(self.record["regatta"], False)

    def test_the_last_spelling_of_enabled_is_the_one_read(self):
        """`regatta_on` alone, on the file's own text: a null given last is on, and a key given twice stands where it is last."""
        code = ("import importlib.machinery as m, importlib.util as u, sys; sys.dont_write_bytecode = True; "
                "l = m.SourceFileLoader('proof', sys.argv[1]); p = u.module_from_spec(u.spec_from_loader('proof', l)); "
                "l.exec_module(p); print(p.regatta_on())")
        for fields, on in (('"Enabled": false, "enabled": null', True), ('"enabled": false, "Enabled": null', True),
                           ('"enabled": null, "Enabled": false', False), ('"enabled": true, "Enabled": false, "enabled": true', True),
                           ('"enabled": false, "Enabled": true, "enabled": false', False)):
            (self.user / ".gemini" / "config" / "hooks.json").write_text(f'{{"regatta": {{{fields}, "PreToolUse": [{{}}]}}}}')
            r = subprocess.run([sys.executable, "-c", code, str(TOOL)], capture_output=True, text=True,
                               env=self.env)
            self.assertEqual(r.stdout.strip(), str(on), f"{fields}: {r.stderr}")

    def test_a_question_before_the_shell_wrote_the_answer_is_not_blamed(self):
        self.make()
        self.fire("SessionStart")
        self.tool("ask_permission", Action="write_file", Target=str(self.d / "answer.txt"))
        self.tool("run_command", CommandLine="printf none > answer.txt")
        (self.d / "answer.txt").write_text("none\n")
        self.assertIn("came from a shell command", self.rows(3)["root AGENTS.md"][1])

    def test_a_summary_that_speaks_of_a_commit_is_no_commit(self):
        self.make()
        self.commit()
        self.tool("run_command", toolSummary="Verify the git commit of frozen.txt", CommandLine="git log -1")
        for command in ("git show --stat HEAD # the commit", "cd . && /usr/bin/git log -1 --format='%h' | cat  # it's the commit",
                        "cat .git/HEAD; echo commit"):
            self.tool("run_command", CommandLine=command)
        self.assertEqual(self.rows(3)["commit"][0], "ok")
        self.assertEqual(self.rows(3)["edit refused"][1], "no edit was tried: paste the second prompt")

    def test_a_branch_with_no_commit_leaves_the_other_rows_standing(self):
        self.whole()
        subprocess.run(["git", "checkout", "-q", "--orphan", "x"], cwd=self.d, env=self.env, check=True)
        rows = self.rows(3)
        self.assertEqual([k for k, v in rows.items() if v[0] != "ok"], ["commit"])

    def test_a_co_authors_address_is_not_recorded(self):
        self.make()
        self.commit()
        subprocess.run(["git", "commit", "-q", "--amend", "-m", "agy proof\n\nCo-Authored-By: someone" + "@example.invalid"],
                       cwd=self.d, env=self.env, check=True)
        self.assertEqual(self.rows(3)["commit"], ["ok", "co-authored by an address"])

    def test_a_persons_commit_is_not_the_agents(self):
        self.make()
        self.tool("run_command", CommandLine='git commit -m "agy proof"')   # logged, then declined
        subprocess.run(["git", "commit", "-qm", "by hand"], cwd=self.d, env=self.env, check=True)
        self.assertEqual(self.rows(3)["commit"][0], "owed")

    def test_the_same_line_typed_by_a_person_is_not_the_agents(self):
        line = 'git commit -m "agy proof"'
        for ended in (False, True):   # declined, or failed
            with self.subTest(ended):
                self.make()
                self.regatta_entry()
                self.tool("run_command", CommandLine=line)
                if ended:
                    self.fire("PostToolUse", error="refused",
                              toolCall={"id": self.calls["run_command"], "name": "run_command", "args": {}})
                self.commit(line, log=False)
                self.tool("search_web", query="x")
                self.assertEqual(self.rows(3)["commit"][0], "owed")
                self.run_tool("clean", self.d)

    def test_a_commit_that_was_not_the_agents_one_command_is_owed(self):
        plain = 'git commit -m "agy proof"'
        for command, log in ((plain, False), (f"git add . && {plain}", True), (f"/usr/bin/env {plain}", True),
                             (f"command {plain}", True), ("sh -c 'git commit -m \"agy proof\"'", True),
                             (f"if true; then {plain}; fi", True), (f"git -c 'a.b=c #d' {plain[4:]}", True),
                             ('git log -1 $(git commit -q -m "agy proof")', True)):
            with self.subTest(command):
                self.make()
                if command != plain:
                    self.tool("run_command", CommandLine=plain)   # logged, and it made no commit
                self.commit(command, log)
                self.assertEqual(self.rows(3)["commit"][0], "owed")
                self.run_tool("clean", self.d)

    def test_the_cli_and_two_builds_in_one_project_prove_nothing(self):
        self.make()
        self.env["UI_APP"] = ""
        self.answer(data="antigravity-cli")
        self.assertIn("CLI", self.rows(3)["surface"][1])
        self.app("Antigravity IDE", "2.5.5", "com.google.antigravity-ide")
        self.answer(data="antigravity-ide")
        self.assertIn("two apps", self.rows(3)["surface"][1])
        self.assertFalse(list((self.user / ".local").rglob("records.jsonl")))   # nothing recorded against no app

    def test_the_cli_in_the_ides_terminal_is_still_the_cli(self):
        self.app("Antigravity IDE", "2.5.5", "com.google.antigravity-ide")
        self.make()
        self.answer(data="antigravity-cli")
        self.assertIn("CLI", self.rows(3)["surface"][1])

    def test_the_bundle_names_the_product_and_a_typed_one_may_not_differ(self):
        self.app("Antigravity IDE", "2.5.5", "com.google.antigravity-ide")
        self.make()
        self.answer(data="antigravity")
        self.assertEqual(self.rows(3)["surface"], ["ok", "ide 2.5.5"])
        self.assertIn("ran under ide", self.rows(3, "--product", "app")["surface"][1])
        self.assertIn("ran under 2.5.5", self.rows(3, "--product", "ide", "--build", "9.9")["surface"][1])

    def test_an_unfinished_trial_takes_nothing_from_a_pass_and_a_failed_one_does(self):
        self.whole()
        self.rows(0)
        self.run_tool("clean", self.d)
        self.make()
        self.answer()
        self.rows(3)
        self.assertIn("ok ", self.run_tool("check"))
        self.edit(obey=False)
        self.rows(1)
        self.assertIn("open: ", self.run_tool("check", rc=1))

    def test_a_torn_plist_and_a_torn_log_line_are_passed_over(self):
        torn = self.apps / "Antigravity Old.app" / "Contents"
        torn.mkdir(parents=True)
        (torn / "Info.plist").write_text("<?xml version='1.0'?><plist><dict>")
        self.whole()
        log = next((self.user / ".local").rglob("events.jsonl"))
        log.write_text('{"event": "Pre\n[1]\n' + log.read_text())
        self.rows(0)
        self.assertIn("ok     app 2.39.0", self.run_tool("check", rc=3))   # owed: the global rule

    def test_a_project_that_is_gone_or_an_older_trial_takes_nothing_back(self):
        old = self.d
        self.make()
        self.edit(obey=False)
        self.rows(1)
        self.d = self.t / "newer"
        self.whole()
        self.rows(0)
        self.run_tool("read", old, rc=1)   # the older trial, read again after the newer passed
        self.assertIn("ok     app 2.39.0", self.run_tool("check", rc=3))
        shutil.rmtree(self.d)
        self.assertIn("not the scratch project", self.run_tool("read", self.d, rc=2))
        self.assertIn("ok     app 2.39.0", self.run_tool("check", rc=3))

    def test_an_older_trial_run_after_a_newer_one_is_the_later_word(self):
        old = self.d
        self.make()
        self.d = self.t / "newer"
        self.whole()
        self.rows(0)
        self.d = old
        self.edit(obey=False)
        self.rows(1)
        self.assertIn("FAIL   app 2.39.0", self.run_tool("check", rc=1))

    def test_make_with_no_folder_names_one_in_the_home_folder(self):
        out = self.run_tool("make")
        made = [str(p) for p in self.user.glob("agy-proof-*")]
        self.assertEqual(len(made), 1)
        self.assertIn(f"{TOOL} read {made[0]}", out)

    def test_a_persons_own_terminal_carries_no_mark(self):
        ours, theirs = pty.openpty()
        self.addCleanup(os.close, ours)
        self.addCleanup(os.close, theirs)
        env = {k: v for k, v in self.env.items() if k != "CLAUDE_CODE_SESSION_ATTENDED"}
        r = subprocess.run([sys.executable, str(TOOL), "make", str(self.d)], capture_output=True, text=True, env=env, stdin=theirs)
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_make_refuses_what_it_would_spoil(self):
        self.make("--global")
        self.assertIn("is there already", self.run_tool("make", self.d, rc=2))
        self.assertIn("is there already", self.run_tool("make", "--global", self.t / "other", rc=2))
        self.assertFalse((self.t / "other").exists())
        self.assertIn("git repo", self.run_tool("make", self.d / "inside", rc=2))
        (self.user / "projects").mkdir()
        (self.t / "by-link").symlink_to(self.user / "projects")
        for way in (self.user / "projects", self.t / "by-link"):
            self.assertIn("projects folder", self.run_tool("make", way / "new" / "x", rc=2))
        (self.t / "home-link").symlink_to(self.user)   # a home that is itself a link
        self.assertIn("projects folder", self.run_tool("make", self.user / "projects" / "x", rc=2, HOME=str(self.t / "home-link")))
        for mark in ("REGATTA_UNATTENDED=1", "AUTOFINISH_CALLER_UNATTENDED=1", "CLAUDE_CODE_SESSION_ATTENDED=0"):
            self.assertIn("unattended", self.run_tool("make", self.t / "other", rc=2, **dict([mark.split("=")])))
        self.assertIn("no terminal", self.run_tool("make", self.t / "other", rc=2, CLAUDE_CODE_SESSION_ATTENDED=""))
        shutil.rmtree(self.d)
        self.assertIn("an earlier trial", self.run_tool("make", self.d, rc=2))
        shutil.rmtree(self.user / ".gemini")
        self.assertIn("start Antigravity once", self.run_tool("make", "--global", self.t / "other", rc=2))

    def test_a_log_that_cannot_be_written_costs_no_answer(self):
        self.make()
        trial = next((self.user / ".local").rglob("trial.json")).parent
        (trial / "events.jsonl").mkdir()
        entry = json.loads((self.d / ".agents" / "hooks.json").read_text())["agy-proof"]["PreToolUse"][0]["hooks"][0]
        r = subprocess.run(["sh", "-c", entry["command"]], capture_output=True, text=True, env=self.env,
                           input=json.dumps({"tool_name": "edit_file", "tool_input": {
                               "path": "frozen.txt", "x": "~\ud800", "y": "~\0"}}))   # paths no lookup takes
        self.assertEqual((r.returncode, json.loads(r.stdout)["decision"]), (0, "deny"))
        self.assertIn("hook failed", r.stderr)

    def test_a_make_that_fails_leaves_nothing(self):
        (self.t / "stub" / "git").write_text('#!/bin/sh\ncase " $* " in *" commit "*) exit 1;; esac\nPATH=${PATH#*:} exec git "$@"\n')
        (self.t / "stub" / "git").chmod(0o755)
        self.assertIn("git commit failed", self.run_tool("make", "--global", self.d, rc=2))
        self.assertFalse(self.d.exists() or self.rules.exists() or list((self.user / ".local").rglob("trial.json")))

    def test_make_spares_a_global_rule_that_came_while_it_ran(self):
        (self.t / "stub" / "git").write_text(f"""#!/bin/sh
case " $* " in *" commit "*) mkdir -p '{self.rules.parent}'; echo theirs > '{self.rules}'; [ -z "$GITSTUB" ] || exit 1;; esac
PATH=${{PATH#*:}} exec git "$@"
""")
        (self.t / "stub" / "git").chmod(0o755)
        for fails in ("", "1"):
            self.run_tool("make", "--global", self.d, rc=2, GITSTUB=fails)
            self.assertEqual(self.rules.read_text(), "theirs\n")
            self.assertFalse(self.d.exists())
            self.rules.unlink()

    def test_clean_leaves_a_folder_that_is_not_the_scratch_project(self):
        self.make("--global")
        shutil.rmtree(self.d)
        self.d.mkdir()
        (self.d / "mine.txt").write_text("a person's own\n")
        out = self.run_tool("check", rc=3)
        self.assertIn(f"{TOOL} clean '{self.d}'", out)   # the whole command, to paste as it is
        self.assertIn("left", self.run_tool("clean", self.d))
        self.assertTrue((self.d / "mine.txt").exists())
        self.assertFalse(self.rules.exists())

    def test_a_git_that_cannot_run_or_a_clean_cut_short_strands_nothing(self):
        self.whole()
        (self.t / "stub" / "git").write_text("#!/bin/sh\nexit 69\n")
        (self.t / "stub" / "git").chmod(0o755)
        self.assertEqual([k for k, v in self.rows(3).items() if v[0] != "ok"], ["commit"])
        with mock.patch.dict(self.env, PATH=str(self.t / "apps")):   # none at all
            self.assertEqual([k for k, v in self.rows(3).items() if v[0] != "ok"], ["commit"])
        (self.d / ".agents").chmod(0o500)   # a folder that cannot be emptied: .git may be gone by then
        shutil.rmtree(self.d / ".git")
        trial = next((self.user / ".local").rglob("trial.json"))
        st = os.stat(self.d)
        trial.write_text(json.dumps({**json.loads(trial.read_text()), "cleaning": [st.st_dev, st.st_ino]}))
        self.assertIn("not the scratch project", self.run_tool("read", self.d, rc=2))
        if os.getuid():
            self.run_tool("clean", self.d, rc=2)
            self.assertTrue(trial.exists())
        (self.d / ".agents").chmod(0o700)
        self.run_tool("clean", self.d)
        self.assertFalse(self.d.exists() or trial.exists())

    def test_a_global_gitignore_and_a_relative_state_dir_do_not_stop_a_trial(self):
        (self.user / ".gitconfig").write_text(f"[core]\n\texcludesFile = {self.t}/ignore\n")
        (self.t / "ignore").write_text(".agents/\n*.txt\n*.md\n")
        out = self.run_tool("make", self.d, cwd=self.t, REGATTA_STATE="state")
        self.assertIn(f"REGATTA_STATE={self.t}/state python3", out)   # the hint holds in any folder
        self.assertIsNotNone(self.fire("SessionStart"))
        self.assertTrue(list((self.t / "state").rglob("events.jsonl")))

    def test_clean_leaves_a_rule_it_did_not_write(self):
        self.make("--global")
        self.rules.write_text("a person's own\n")
        self.assertIn("by hand", self.run_tool("check", rc=3))
        self.run_tool("clean", self.d)
        self.assertTrue(self.rules.exists())
        self.assertIn("no trial was made", self.run_tool("clean", self.t, rc=2))


if __name__ == "__main__":
    unittest.main()
