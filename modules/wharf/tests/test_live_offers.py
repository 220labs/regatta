"""checkpoint's second reading of a Bash command (docs/hook-guard-gaps-redo-2026-12-24.md, S2 and S3): the bound, and main's live
check on each command shell_reader offers.

The whole hook, main() on an event, in a scratch repo's worktree and in its main checkout. No command here is run."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRATCH = tempfile.TemporaryDirectory(prefix="live-offers-")
T = Path(SCRATCH.name).resolve()
for mark in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "REGATTA_HOME", "REGATTA_LEGACY", "PLANS_DIR", "CLAUDE_PROJECT_DIR"):
    os.environ.pop(mark, None)
os.environ.update(HOME=str(T / "client"), REGATTA_CONFIG=str(T / "config"), CLAUDE_CONFIG_DIR=str(T / "claude"),
                  GIT_CONFIG_GLOBAL=str(T / "gitconfig"), GIT_CONFIG_NOSYSTEM="1", CLAUDE_HOOK_NO_GITHUB="1",
                  CLAUDE_HOOK_NO_MIDTURN_PUSH="1", CLAUDE_HOOK_NO_BRANCH_LOG="1")
for made in ("client", "config", "claude"):
    (T / made).mkdir()
sys.path[:0] = [str(HERE.parent / "hooks"), str(HERE.parents[1] / "regatta/tests")]
import own_config  # noqa: E402
own_config.own(str(T), "test_live_offers.py")
import checkpoint as c  # noqa: E402

LIVE = (r"scripts/deploy\.py\b(?![^|;&]*--check-only)|^sudo\b|^reboot\b|\bssh host\b[^\n]*\b(?:rm|reboot)\b"
        r"|>>? ?\S*LaunchAgents/|>>? ?/dev/disk")
# as long as the longest real pattern: a search takes time by the pattern's length too
LONG = LIVE + "".join(rf"|\bssh host{k}\b[^\n]*\b(?:rm|reboot|systemctl restart unit{k})\b" for k in range(120))
REPO, OUT = T / "repo", T / "out"
TREE = REPO / ".claude" / "worktrees" / "x"
D, NL, EOF = "python3 scripts/deploy.py x.yaml", "\n", "<<'EOF'\n"


def git(*args, at=REPO):  # cq: git-wrapper a fixture's own
    return subprocess.run(["git", "-C", str(at), *args], check=True, capture_output=True, text=True, timeout=60).stdout.strip()


def pattern(rx):
    (REPO / ".claude/workflow.json").write_text(json.dumps({"checkpoint": True, "main": "main", "live_write_regex": rx}))


def setUpModule():
    (T / "gitconfig").write_text("[user]\nname = t\nemail = t@t\n[init]\ndefaultBranch = main\n")
    for made in (REPO / ".claude", REPO / "scripts", REPO / "tests", OUT):
        made.mkdir(parents=True)
    pattern(LIVE)
    (REPO / "scripts/deploy.py").touch()
    (REPO / ".gitignore").write_text("worktrees/\n")
    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "x")
    git("worktree", "add", "-q", str(TREE), "-b", "claude/h/2026-01-01-x")


def tearDownModule():
    SCRATCH.cleanup()


def hook(command, cwd=TREE, unattended=True, session="s"):
    """The reason the hook refuses `command`, or ""."""
    event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": session, "cwd": str(cwd),
             "tool_input": {"command": command}}
    printed, marks = io.StringIO(), {"CLAUDE_UNATTENDED": "dispatch"} if unattended else {}
    with mock.patch.dict(os.environ, marks), mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), \
            contextlib.redirect_stdout(printed):
        c.main()
    out = json.loads(printed.getvalue() or "{}").get("hookSpecificOutput", {})
    return out["permissionDecisionReason"] if out.get("permissionDecision") == "deny" else ""


def owner():
    return Path(git("rev-parse", "--absolute-git-dir", at=TREE)) / "claude/owner.json"


class Offers(unittest.TestCase):
    def setUp(self):
        with contextlib.suppress(FileNotFoundError):
            owner().unlink()

    def refused(self, commands, words="acts on one", **kw):
        for command in commands:
            with self.subTest(command[:90]):
                self.assertIn(words, hook(command, **kw))

    def passed(self, commands, **kw):
        for command in commands:
            with self.subTest(command[:90]):
                self.assertEqual(hook(command, **kw), "")

    def test_the_held_cases_unattended(self):
        self.refused([
            "cat x |& ssh host bash -c 'sudo reboot'", "ls |& sudo reboot",   # gap 1
            "setsid sudo reboot", "flock /tmp/l sudo reboot", "flock --wait 5 /tmp/l sudo reboot",   # gap 4
            "ionice -c 2 -n 7 sudo reboot", "chrt -f 10 sudo reboot", "timeout 60 sudo reboot", "timeout -k 5 60 sudo reboot",
            "sudo -u r reboot", "sudo -nu r reboot", "sudo -uroot reboot", "nice -n 5 reboot",
            "ls | xargs -S 1024 -I % sudo reboot", "stdbuf --output L sudo reboot",
            "cd /tmp && sudo reboot", f"cd /tmp; {D}", "(cd /tmp && ls); sudo reboot", "pushd /tmp && sudo reboot",   # gap 6
            "eval 'cd /tmp' && sudo reboot", "cd /tmp && bash -c 'ls; sudo reboot'", "cd /tmp && eval 'sudo reboot'",
            f"{D} --note '" + "a/b c " * 900 + "'",   # gap 19: a word too long to be a path
            f"cd /tmp && tool '{'a/b c ' * 900}' && {D}"])
        self.assertFalse(owner().exists())
        self.passed([
            "cat x |& grep deploy.py", "ls |& tee log", "flock /tmp/l git status", "timeout 60 cat scripts/deploy.py",
            "nice -n 5 grep reboot x", "ionice -c2 ls", "chrt -r 5 ls", "setsid ls",
            "if command -v sudo >/dev/null; then ls; fi", "cd /tmp && ls", "cd /tmp && cat scripts/deploy.py",
            "cd /tmp && python3 other.py", "cd /tmp && bash -c 'cat scripts/deploy.py'", "tool --note '" + "a/b c " * 900 + "'",
            "docker exec c sh -c 'ls\ncat scripts/deploy.py'", "ls |& python3 -m py_compile scripts/deploy.py",
            "sudo cat /x", "flock -w 5 /tmp/l -c 'sudo reboot'"])   # limits 13 and 6

    def test_the_held_substitutions_unattended(self):
        self.refused([
            'x="$(ssh host sudo reboot)"', 'echo "$(ssh host sudo reboot)"', "echo `sudo reboot`", "diff <(ssh host rm /x) y", f'git commit -m "$({D})"',   # gap 5
            'echo "$(echo "$(sudo reboot)")"', "echo $((1 + $(sudo reboot)))", "((ls) && (sudo reboot))", "echo $((ls) | (reboot))", f'gh pr create --body "$({D})"',
            'x=$(grep -c "in case it is in" f); out="$(sudo reboot)"', "[[ $(sudo reboot) =~ (x|y) ]] && ls", "cat x > >(sudo reboot)", 'echo "${x:-$(sudo reboot)}"',
            "setsid bash -c `sudo reboot`", 'echo "$(timeout -k 5 60 sudo reboot)"', "echo $(cd /tmp && sudo reboot)", f"cd {OUT}; echo $(cd {REPO}; {D})",
            f'x="$(sort {REPO}/scripts/deploy.py)"', f"diff <(sort scripts/deploy.py) y"])   # the plan's named addition: limit 9
        self.assertFalse(owner().exists())
        self.passed([
            'x="$(ssh host uptime)"', 'echo "$(git log -1 -- scripts/deploy.py)"', "echo '$(sudo reboot)'", "echo '`sudo reboot`'", "pytest $(git ls-files scripts/deploy.py)",
            f"git commit -m \"$(cat <<'EOF'\nDon't run `{D}` (or sudo reboot)\nit's $(sudo reboot)\nEOF\n)\"", "echo $((1 << 2)) # it's `sudo reboot`",
            "gh pr create --title x --body \"$(cat <<'EOF'\n- scripts/deploy.py: a flag, --live-ok\nEOF\n)\"", 'x="`grep -c \\"a|reboot\\" f`"',
            "diff <(cat scripts/deploy.py) y", 'ssh host "$(uptime)"', "x=$(cat a) y"])

    def test_a_substitution_attended(self):
        rows = ['ls "$(reboot)"', "ls `sudo reboot`", "x=${a:- $(sudo reboot)}", "[[ $(sudo reboot) =~ (x|y) ]] && ls"]
        self.refused(rows, "main", cwd=REPO, unattended=False)
        self.passed(['ls "$(cat reboot)"', "ls `grep sudo f`", "echo '$(reboot)'"], cwd=REPO, unattended=False)

    def test_what_main_denied_is_denied_with_the_reader_and_without(self):
        rows = [D, f"cd scripts && {D[:8]}deploy.py x", f"ls | {D}", f"bash -c '{D}'", "ssh host reboot", f"python3 {REPO}/scripts/deploy.py",
                f"for x in 1; do {D}; done", f"x=$({D})", f"echo $(ls; {D})", f"python3 <({D})", f"case $x in a) {D};; esac", "tool --live-ok"]
        self.refused(rows)
        broken = mock.Mock(**{"offers.side_effect": RuntimeError, "over_bound.side_effect": RuntimeError})
        for reader in (None, broken):   # no file, a fault: the hook's own verdict, either way
            with mock.patch.object(c, "shell_reader", reader):
                self.refused(rows)
                self.passed(["ls |& sudo reboot", "echo `sudo reboot`", "ls"])

    def test_attended_an_offer_is_a_live_write_like_mains_own(self):
        rows = ["ls |& reboot", "timeout 5 reboot", "ls; reboot", D]
        self.refused(rows, "main", cwd=REPO, unattended=False)
        self.passed(["ls |& grep reboot", "timeout 5 cat reboot"], cwd=REPO, unattended=False)
        self.assertFalse(owner().exists())
        for command in rows:   # in a worktree it takes the lock, and another session's holds it off
            self.passed([command], unattended=False)
            self.assertEqual(json.loads(owner().read_text())["session"], "s")
            was = owner().read_text()
            self.assertNotEqual(hook(command, unattended=False, session="other"), "")
            self.assertEqual(owner().read_text(), was)
            owner().unlink()

    def test_an_offer_refuses_no_suite(self):
        with mock.patch.object(c, "ci_suite_run", lambda words, *a: ("suite", "top") if words[0] == "bash" else None):
            self.refused(["bash tests/check.sh"], "is a suite of")
            self.passed(["setsid bash tests/check.sh", "ls |& bash tests/check.sh"])

    def test_a_lookup_that_faults(self):
        locked = TREE / "locked"
        locked.mkdir(mode=0)
        try:
            try:
                (locked / "a.py").is_file()
                self.skipTest("this login or this Python meets no fault there")
            except PermissionError:
                pass
            self.refused(["python3 locked/a.py --apply"], "could not judge")   # the hook's own words: as before
            self.passed([f"cd {OUT} && python3 locked/a.py --apply"])   # an offer's, in the session's folder
        finally:
            locked.rmdir()
        self.refused([f"cd {'a/' * 3000}; python3 locked/a.py --apply",   # the folder too long, not the word
                      f"cd /{'s/' * 2040}; python3 a.py $(date) {'y' * 20}"], "could not judge")

    def test_a_fault_costs_the_one_command(self):
        real = c.live_refusal

        def faulty(words, *a):
            if words == ["x"]:
                raise PermissionError
            return real(words, *a)
        with mock.patch.object(c, "live_refusal", faulty):
            self.refused([f"cd {OUT} && ls |& bash -c 'x; sudo reboot'"])

    def test_a_git_that_hangs_is_not_asked_again_for_each_offer(self):
        real, command = c.Target, f"cd {OUT}; a1; cd {OUT}/b; a2; a3; a4"
        for stuck, first, most in ((TREE, 0, 1), (TREE, 1, 2)):   # from the start; after the first answer
            asked = []

            def hangs(d):
                asked.append(d)
                if str(d) == str(stuck) and len(asked) > first:
                    raise subprocess.TimeoutExpired("git", 10)
                return real(d)
            with mock.patch.object(c, "Target", hangs), mock.patch.dict(os.environ, CLAUDE_UNATTENDED="dispatch"):
                self.assertIsNone(c.unattended_live(command, str(TREE)))
            self.assertLessEqual(asked.count(TREE), most)

    def test_the_words_judged_over_one_commands_offers(self):
        half = "ls |& tool" + " w" * 499
        self.refused([f"{half}; {half[:-2]}; ls |& sudo reboot", "ls |& tool" + " w" * 1000 + "; ls |& sudo reboot"])
        self.passed([f"{half}; {half} ; ls |& sudo reboot".replace("tool", "other", 1)])   # limit 15

    def test_past_the_bound(self):
        with mock.patch.object(c, "owner_call") as call:
            for unattended in (True, False):
                self.refused(["ls" + " " * 199_000 + "; ls"], "line lengths squared, summed", unattended=unattended)
        self.assertEqual(call.mock_calls, [mock.call("")] * 2)   # the text unread, a gh-owner mark gone all the same
        self.assertFalse(owner().exists())


ROWS = [   # the largest input of each family inside the bound (the design's bounds.py), and hostile.py's that are inside
    "ls" + NL * 1000 + D, "ls x\n" * 998 + D, "cat x | " * 666 + "head", "ls; " * 1000 + D, "echo " + "a" * 7995,
    "echo " + "a" * 5650 + NL + "echo " + "b" * 5650, "python3 -c '" + "x = 1; " * 665 + "'", "python3 x.py " + "a/b " * 1996,
    "python3 x.py " + " ".join(f"s/d{k}/f{k}.py" for k in range(547)),
    "x=$(python3 x.py " + " ".join(f"s/d{k}/f{k}.py" for k in range(546)) + ")", "python3 x.py " + "ab " * 1998,
    "python3 x.py " + "a/b " * 1411 + NL + "echo " + "a" * 5644, "echo " + "'a' " * 1990 + "; " + D,
    "cat " + " ".join(f"<<E{k}" for k in range(499)) + NL + "".join(f"x{NL}E{k}{NL}" for k in range(499)),
    "cat > n.md " + EOF + ("- a line of text with a ; and a | and `x`" + NL) * 4761 + "EOF",
    "python3 - " + EOF + ("print('a line; of | text')" + NL) * 7406 + "EOF", "bash " + EOF + "echo line\n" * 19998 + "EOF",
    "echo x " + "> /tmp/f " * 888, "cat > n.md " + EOF + "a" * 7999 + NL + "EOF",
    "cat > n.md " + EOF + ("ab1+/" * 400 + NL) * 15 + "EOF", "cat > n.md " + EOF + "a $(\n" * 800 + "EOF",
    "bash " + EOF + "( " * 1999 + "x" + " )" * 1999 + NL + "EOF", "$(" * 800 + D + ")" * 800,
    "cat > n.md " + EOF + NL * 2826 + "EOF", "cat > n.md " + EOF + ("a" + NL * 500) * 31 + "EOF", "# <<X" + NL * 1000 + D,
    "# <<X" + NL + "ls x\n" * 997 + D, "echo '<<X'" + NL + "x | " * 998 + "x" + NL + "X",
    "eval eval eval python3 x.py " + "a/b " * 1993, "bash -c 'python3 x.py " + "a/b " * 1994 + "'",
    "cd scripts; python3 x.py " + "a/b " * 1993, "bash " + EOF + ("python3 x.py " + "a/b " * 150 + NL) * 170 + "EOF",
    "cd s/s/s; python3 a/b a/b a/b\n" * 64, "cd " + "s/" * 480 + "; python3 x.py " + "a/b " * 200,
    "cd " + "s/" * 240 + NL + "".join(f"{k}/b;" + NL * (k % 90 == 89) for k in range(200)),
    "cd " + "s/" * 480 + "; python3 x.py " + " ".join(f"d{k}/b" for k in range(200)),
    *(cd + "bash " + EOF + ("eval eval eval eval eval python3 x.py " + "s/" * 1000 + "f" + NL) * 15 + "EOF" for cd in ("", "cd scripts\n")),
    "cat > n.md <<EOF" + NL + ("`a` " * 10 + NL) * 80 + "EOF",
    "cd scripts\nbash " + EOF + ("eval eval eval eval eval python3 x.py " + "a/b " * 250 + NL) * 59 + "EOF" + NL + "git commit -am x",
    "sed 's/a/b/;" + " " * 2000 + "p' f", "$(" * 9 + "sudo reboot" + ")" * 9, "(" * 3000 + D + ")" * 3000,
    "echo `echo " + "\\`ls\\` " * 200 + "`", "echo " + "".join("\\" * (2 ** min(k, 6) - 1) + "`" for k in range(12)) + " x",
    "x " + "$(tool a/b c/d) " * 130, "x " + "$(python3 x.py " * 6 + "a/b " * 1900 + ")" * 6, "cd scripts; x " + "`tool a/b` " * 130 + "a/b " * 700,
    "ssh host " * 400 + D, "sed 's/" + "[^,]*," * 40 + "x' f", "S='a" + NL + ('ssh h "$S"' + NL) * 10 + "'; ssh h \"$S\""]


class Times(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pattern(LONG)

    @classmethod
    def tearDownClass(cls):
        pattern(LIVE)

    def clock(self, command, **kw):
        """The seconds of this process one call takes; the better of two where the first is slow, since a host carries other work."""
        took = []
        while not took or (took[-1] > 4 and len(took) < 2):
            start = time.process_time()
            self.assertNotIn("is past the size", hook(command, **kw))
            took.append(time.process_time() - start)
        return min(took)

    def test_each_input_inside_the_bound(self):
        for command in ROWS:
            for unattended in (True, False):
                with self.subTest(command[:60], unattended=unattended):
                    self.assertLess(self.clock(command, unattended=unattended), 5)

    def test_real_lookups_in_200_folders(self):
        for k in range(200):
            (OUT / f"d{k}").mkdir()
            (OUT / f"d{k}/f").touch()
        files = " ".join(f"d{k}/f" for k in range(200))
        start = time.monotonic()   # the git calls count too
        self.clock(f"cd {OUT}; ls |& nice -n 5 tool {files}")
        self.assertLess(time.monotonic() - start, 10)

    def test_through_the_adapter_of_the_other_clis(self):
        adapter = HERE.parents[1] / "lighthouse/hooks/vendor_hook.py"
        if not adapter.is_file():
            self.skipTest("no lighthouse beside this module")
        slow = "cd " + "s/" * 400 + "; python3 x.py " + " ".join(f"d{k}/b" for k in range(230))   # the slowest of ROWS, in a path a Mac takes (1,024)
        event = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s", "cwd": str(TREE)}
        for command, want in ((slow, False), (f"{slow}; cd {TREE}; sudo reboot", True)):
            r = subprocess.run([sys.executable, str(adapter), "codex", "guards"], capture_output=True, text=True, timeout=60,
                               input=json.dumps({**event, "tool_input": {"command": command}}), cwd=str(TREE),
                               env={**os.environ, "CLAUDE_UNATTENDED": "dispatch"})
            self.assertEqual("acts on one" in r.stdout, want, r.stdout[:300] + r.stderr[:300])


if __name__ == "__main__":
    unittest.main()
