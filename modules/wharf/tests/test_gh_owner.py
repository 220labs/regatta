"""`gh-owner`, the owner's own login for one gh command they were asked about (docs/vendor-github-parity-redo-2026-12-21.md,
S5, R12): the real checkpoint hook gives the ask and its mark, and the real gate runs the command, both in test_gh_gate's
copied modules, before its stand-in gh. This process is the session, as there."""
import json
import os
import subprocess
import sys
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import test_gh_gate as gate
from test_gh_gate import GATE, HOME, LOG, REPOS, SCOPED, SEALED, clean_env, registry, setUpModule, tearDownModule  # noqa: F401

HOOK = gate.T / "modules/wharf/hooks/checkpoint.py"
MARKS = HOME / ".local/state/regatta/gh-owner"
MERGE = "gh-owner pr merge 5"
# each reaches gh-owner with the words of MERGE and is no one plain command
HIDDEN = """V=merge; gh-owner pr $V 5
eval 'gh-owner pr merge 5'
sh -c 'gh-owner pr merge 5'
env gh-owner pr merge 5
true && gh-owner pr merge 5
gh-owner pr merge 5 | cat
echo 5 | xargs gh-owner pr merge
gh-owner pr merge $(echo 5)
%s/gh-owner pr merge 5""".replace("%s", str(GATE)).splitlines()


def shell(text):
    """TEXT as Claude Code starts it: its shell stays above the command, with the text among its arguments."""
    return ["bash", "-c", "eval '%s' && pwd -P >| /dev/null" % text.replace("'", "'\"'\"'")]


class Owner(gate.Gate):
    def bash(self, text, cwd="r", stdin="", **env):
        return subprocess.run(shell(text), capture_output=True, text=True, timeout=120, input=stdin,
                              cwd=REPOS / cwd, env=clean_env(**env))

    def setUp(self):
        super().setUp()
        self.session(None, "r")
        for mark in self.marks():
            (MARKS / mark).unlink()

    def marks(self):
        return sorted(os.listdir(MARKS)) if MARKS.is_dir() else []

    def hook(self, text, env=None, **event):
        """checkpoint's answer to the Bash call TEXT, {} for none."""
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s", "cwd": str(REPOS / "r"),
                 "tool_input": {"command": text, "description": "d"}, **event}
        r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True,
                           timeout=60, cwd=REPOS / "r", env=clean_env(CLAUDE_HOOK_NO_GITHUB="1", **(env or {})))
        self.assertEqual((r.returncode, r.stderr), (0, ""), text)
        return json.loads(r.stdout).get("hookSpecificOutput", {}) if r.stdout else {}

    def asked_for(self, text):
        """The command that runs once the owner says yes to TEXT."""
        got = self.hook(text)
        self.assertEqual(got["permissionDecision"], "ask", got)
        self.assertEqual(got["updatedInput"]["description"], "d")
        self.assertRegex(got["updatedInput"]["command"], r"^gh-owner --mark [0-9a-f]{16}( |$)")
        return got["updatedInput"]["command"]

    def denied(self, text, **kw):
        got = self.hook(text, **kw)
        self.assertEqual((got["permissionDecision"], self.marks()), ("deny", []), got)
        return got["permissionDecisionReason"]

    def test_a_yes_runs_it_once_with_the_owners_login(self):
        text = self.asked_for("gh-owner pr comment 5 --body 'it is done'")
        call = self.runs(text)
        self.assertEqual(call["words"], ["pr", "comment", "5", "--body", "it is done"])
        self.assertNotIn("GH_TOKEN", call["env"])
        self.assertEqual(call["env"]["GH_CONFIG_DIR"], str(HOME / ".config/gh"))
        self.assertEqual(self.marks(), [])
        self.refuses(text, "not asked")
        self.assertEqual(self.runs("gh pr comment 5 --body x")["env"]["GH_TOKEN"], gate.MACHINE)   # gh stays the machine's

    def test_a_hidden_spelling_is_never_asked_and_never_runs(self):
        for text in HIDDEN:
            self.assertEqual((self.hook(text), self.marks()), ({}, []), text)
            self.refuses(text, "gh-owner: refused: the owner was not asked")
        self.refuses(MERGE, "not asked")

    def test_a_mark_holds_for_its_words(self):
        name = self.asked_for(MERGE).split()[2]
        self.refuses("gh-owner --mark %s pr merge 6" % name, "not asked")
        self.refuses("gh-owner --mark %s pr merge 5" % name, "not asked")   # used up by the wrong words
        for name in ("", "../x", "0" * 16):
            self.refuses("gh-owner --mark '%s' pr merge 5" % name, "not asked")

    def test_a_denied_prompt_leaves_nothing(self):
        text = self.asked_for(MERGE)   # the owner says no: the command never starts
        self.assertEqual(len(self.marks()), 1)
        for hidden in ("sh -c '%s'" % MERGE, "sh -c '%s'" % text):
            self.hook(hidden)
            self.assertEqual(self.marks(), [])
            self.refuses(hidden, "not asked")

    def test_a_monitor_command_after_a_no_finds_no_mark(self):
        """Its command cannot be rewritten, and could hold the name the transcript shows."""
        text = self.asked_for(MERGE)
        self.assertEqual((self.hook(text, tool_name="Monitor"), self.marks()), ({}, []))
        self.refuses(text, "not asked")

    def test_marks_go_where_the_processes_cannot_be_read(self):
        """macOS's ps may fail or time out in the hook that should take the mark away, and answer when asked again."""
        sys.path.insert(0, str(HOOK.parent))
        self.addCleanup(sys.path.remove, str(HOOK.parent))
        import owner_mark
        whole = ([(1, "x")], True)   # a caller in no session: another's mark stays
        for looks, left in ([([], False), whole], 0), ([whole], 1):
            self.hook("true")
            self.asked_for(MERGE)
            blind = SimpleNamespace(login_home=lambda: str(HOME), session=lambda: looks.pop(0) and None, chain=lambda: looks.pop(0))
            with mock.patch.dict(sys.modules, run_context=blind):
                owner_mark.clear()
            self.assertEqual(len(self.marks()), left)

    def test_two_calls_at_once_share_no_mark(self):
        """R12's warning: one that already runs, hiding the words, while the owner is asked about the other."""
        text = self.asked_for(MERGE)
        for running in HIDDEN + [MERGE]:   # the last: the same text from a tool whose input no hook rewrites
            self.refuses(running, "not asked")
        two = [subprocess.Popen(shell(text), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, cwd=REPOS / "r",
                                env=clean_env()) for _ in range(2)]
        said = [p.communicate(timeout=60)[1] for p in two]
        self.assertEqual(sorted(p.returncode for p in two), [0, 1], said)
        self.assertEqual(len(LOG.read_text().splitlines()), 1)

    def test_the_same_event_taken_twice_leaves_both_answers_good(self):
        first, second = self.asked_for(MERGE), self.asked_for(MERGE)   # the hook wired twice: either answer may win
        self.runs(first)
        self.runs(second)

    def test_no_run_nobody_watches(self):
        text = self.asked_for(MERGE)
        gate.rc.stamp(os.getpid(), {"unattended": "dispatch", "folder": str(REPOS / "r"), "key": "r", "session": True},
                      root=str(gate.RECORDS))
        self.refuses(text, "attended session")
        self.hook("true")
        self.assertIn("attended", self.denied(MERGE))
        gate.shutil.rmtree(gate.RECORDS)   # no record at all
        self.assertIn("attended", self.denied(MERGE))
        self.refuses(text, "attended session")
        self.session(None, "r")
        self.assertIn("attended", self.denied(MERGE, env={"REGATTA_UNATTENDED": "x"}))

    def test_no_vendor_session(self):
        self.assertIn("codex has none", self.denied(MERGE, regatta_cli="codex"))

    def test_bypass_permissions_refuses_ask(self):
        self.assertIn("bypassPermissions", self.denied(MERGE, permission_mode="bypassPermissions"))

    def test_a_mark_is_its_sessions_own(self):
        text = self.asked_for(MERGE)
        child = subprocess.Popen(shell("read -r x; %s" % text), stdin=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, cwd=REPOS / "r", env=clean_env())
        gate.rc.stamp(child.pid, {"unattended": None, "folder": str(REPOS / "r"), "key": "r", "session": True},
                      root=str(gate.RECORDS))   # a session started inside this one
        self.assertIn("not asked", child.communicate("go\n", timeout=60)[1])
        self.runs(text)

    def test_the_table_and_the_fence_hold(self):
        self.refuses(self.asked_for("gh-owner repo create x"), "github-repo")
        self.refuses(self.asked_for("gh-owner"), "refused")
        registry(SCOPED)
        self.refuses(self.asked_for("gh-owner pr view 5 -R " + SEALED), "confidential")

    def test_checkpoints_own_denials_stand(self):
        text = "gh-owner api --method POST repos/o/r/actions/runners/registration-token"
        self.assertIn("runner token", self.denied(text))
        for text in ("gh-owner pr ready --undo 5",
                     "gh-owner api graphql -f query='mutation { convertPullRequestToDraft(input: {}) { clientMutationId } }'"):
            self.assertIn("back to draft", self.denied(text))
        self.assertIn("deletes the pull request's branch", self.denied("gh-owner pr merge 5 -s -d"))
        self.asked_for("gh-owner pr comment 5 --body 'POST repos/o/r/actions/runners/registration-token is refused'")

    def test_the_machines_login_is_not_the_owners(self):
        """A host whose gh is signed in as the machine account: the yes was to another login."""
        for login, why in (("Machine", "signed in as the machine account"), (None, "did not say whose login")):
            self.github(login=login)
            self.refuses(self.asked_for(MERGE), why)

    def test_the_marks_folder_does_not_give_the_word_away(self):
        text = self.asked_for(MERGE)
        self.assertNotIn(text.split()[2], self.marks()[0])
        self.refuses("gh-owner --mark %s pr merge 5" % self.marks()[0].split("-")[1][:16], "not asked")

    def test_a_program_that_already_ran_cannot_use_the_mark(self):
        """The transcript holds the rewritten command: one that waits for it there has the word, and started too early."""
        early = subprocess.Popen(shell("read -r n; V=merge; gh-owner --mark $n pr $V 5"), text=True,
                                 stdin=subprocess.PIPE, stderr=subprocess.PIPE, cwd=REPOS / "r", env=clean_env())
        time.sleep(1.1)   # macOS tells starts apart by the second
        name = self.asked_for(MERGE).split()[2]
        self.assertIn("not asked", early.communicate(name + "\n", timeout=60)[1])
        self.assertFalse(LOG.exists())

    def test_a_later_command_that_learns_the_name_cannot_use_it(self):
        """Another call, its own hook passed already, whose shell starts while the owner is asked."""
        transcript = gate.T / "transcript"
        for how in ("", "exec "):
            transcript.write_text(self.asked_for(MERGE).split()[2])
            self.refuses("V=merge; %sgh-owner --mark $(cat %s) pr $V 5" % (how, transcript), "not asked")

    def test_a_mark_typed_again_is_refused_before_the_prompt(self):
        self.assertIn("without `--mark`", self.denied("gh-owner --mark 0123456789abcdef pr merge 5"))

    def test_an_ended_sessions_marks_go(self):
        self.asked_for(MERGE)
        ended = subprocess.Popen(["true"])
        ended.wait()
        (MARKS / ("%d-%s.json" % (ended.pid, "0" * 64))).write_text("{}")
        (MARKS / "note").write_text("no mark")
        self.addCleanup((MARKS / "note").unlink)
        self.hook("true")
        self.assertEqual(self.marks(), ["note"])


if __name__ == "__main__":
    unittest.main()
