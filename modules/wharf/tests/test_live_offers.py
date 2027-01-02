"""checkpoint's second reading of a Bash command (docs/hook-guard-gaps-redo-2026-12-24.md, S2 to S4, S9 and S10): the bound, and main's
live check on each command, redirect, local script and printed script shell_reader offers.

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

    def test_the_held_redirects_unattended(self):
        self.refused([
            "cat > ~/Library/LaunchAgents/x.plist", "echo x >> ~/Library/LaunchAgents/x.plist",   # gap 2
            "printf x | cat > ~/Library/LaunchAgents/x.plist", "x=1 > ~/Library/LaunchAgents/x.plist",
            'cat x > "$HOME/Library/LaunchAgents/x.plist"', "echo x > /dev/disk2",
            "echo x >| ~/Library/LaunchAgents/x.plist", "echo x 1<> ~/Library/LaunchAgents/x.plist",
            "echo x >& ~/Library/LaunchAgents/x.plist", "cd ~/Library/LaunchAgents && cat x > x.plist",
            "test -f a&&>~/Library/LaunchAgents/x.plist",   # group 13
            "echo x > ~/Library/LaunchAgents/$(hostname).plist", 'cat a > "$(echo ~)/Library/LaunchAgents/x.plist"',
            "{ echo a; } > ~/Library/LaunchAgents/x", "echo a &> ~/Library/LaunchAgents/x",
            "cd ~/Library && echo a > LaunchAgents/x", 'cd "$X"; cd ~/Library/LaunchAgents; echo a > x.plist',
            "cd ~/Library/LaunchAgents; echo $(cd /tmp; ls) $(echo a > x.plist)",
            "cd ~/Library/LaunchAgents; echo $(echo $(cd /tmp; ls); echo a > x.plist)",
            "cd ~/Library/LaunchAgents; cd /tmp & echo a > x.plist",
            "cd ~/Library/LaunchAgents; cd /tmp && ls & echo a > x.plist",
            "cd ~/Library/LaunchAgents; ls && { cd /tmp; ls; } & echo a > x.plist",
            "cd ~/Library/LaunchAgents; cd /tmp | ls; echo a > x.plist",
            "cd ~/Library/LaunchAgents; ls | cd /tmp; echo a > x.plist",
            "echo a > ~/Library/{LaunchAgents,Caches}/x.plist", "echo a > /dev/disk{1..2}",
            "echo a >& '~/Library/LaunchAgents/x.plist'"])
        self.assertFalse(owner().exists())
        self.passed([
            "cat ~/Library/LaunchAgents/x.plist", "cat > scripts/deploy.py",   # gap 2 allow
            "echo 'cp x ~/Library/LaunchAgents/x.plist' > notes.md", "cat x 2>/dev/null",
            "ls ~/Library/LaunchAgents/x.plist > /tmp/list", "T=$(mktemp -d); cat > $T/scripts/deploy.py",
            "git show main:scripts/deploy.py > /tmp/base/scripts/deploy.py", "cd /tmp && cat x > x.plist",
            "echo a > 5", "ls 2>&1 >&2 | head", "echo '>> ~/Library/LaunchAgents/x' > /tmp/n",
            "echo a > /tmp/test--live-ok.txt", "echo a > '{/dev/disk2,/tmp/x}'",
            'cd ~/Library/LaunchAgents; cd "$X"; echo a > c', "cd ~/Library/LaunchAgents; cd -; echo a > c",
            "cd ~/Library/LaunchAgents; cd; echo a > c", "pushd ~/Library/LaunchAgents; ls; popd; echo a > c",
            'cd ~/Library/LaunchAgents; cd "$X"; cd sub; echo a > c',
            "cd ~/Library/LaunchAgents && ls & echo a > notes.txt", "cd ~/Library/LaunchAgents | ls; echo a > notes.txt",
            "{ cd ~/Library/LaunchAgents; ls; } | cat; echo a > n", "cd ~/Library/LaunchAgents | echo $(echo a > n)",
            "echo $(cd ~/Library/LaunchAgents; ls) $(echo a > x.txt)"])

    def test_redirects_attended_and_group_22(self):
        self.refused(["cd ~/Library/LaunchAgents && cat x > x.plist", "cd ~/Library && cat x > LaunchAgents/x.plist",
                      "echo a > ~/Library/{LaunchAgents,Caches}/x.plist"], "main", cwd=REPO, unattended=False)
        self.passed(["cd ~/Library/LaunchAgents && ls & echo a > notes.txt", "cd ~/Library/LaunchAgents | ls; echo a > notes.txt",
                     'cd ~/Library/LaunchAgents; cd "$X"; echo a > c', "cd /tmp/scripts && cat > deploy.py"], cwd=REPO, unattended=False)
        try:
            pattern(r"\bpython3?\b.*\bdeploy\.py\b(?!.*--check-only)")   # group 22 deny
            self.refused([D + " > log"], "main", cwd=REPO, unattended=False)
            pattern(r"\bssh\b.*\brm\b|>>? ?\S*LaunchAgents/")
            self.refused(["ssh box uptime > ~/Library/LaunchAgents/rm.plist",
                          "cd ~/Library/LaunchAgents && ssh box uptime > rm.plist"], "main", cwd=REPO, unattended=False)
            pattern(r"\bfoo\b|>>? ?\S*LaunchAgents/")
            self.refused(["cat > ~/Library/LaunchAgents/foo.plist"])
            self.passed(["cat > /tmp/foo"])
            pattern(r">>?\s*scripts/deploy\.py\b")
            self.refused(["echo x > scripts/deploy.py", "cd scripts && echo x > deploy.py"])
            self.refused([f"cd /tmp && echo x > {TREE}/scripts/deploy.py"], cwd=OUT)
            self.passed(["cd /tmp && echo x > deploy.py"], cwd=TREE / "scripts")
            self.passed(['cd scripts; cd "$X"; echo x > deploy.py'])
        finally:
            pattern(LIVE)

    def test_what_main_denied_is_denied_with_the_reader_and_without(self):
        rows = [D, f"cd scripts && {D[:8]}deploy.py x", f"ls | {D}", f"bash -c '{D}'", "ssh host reboot", f"python3 {REPO}/scripts/deploy.py",
                f"for x in 1; do {D}; done", f"x=$({D})", f"echo $(ls; {D})", f"python3 <({D})", f"case $x in a) {D};; esac", "tool --live-ok",
                f"cat <<'EOF'\ntext\nEOF\n{D}"]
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

    def test_redirects_do_not_spend_existing_commands_budget(self):
        command = "cat " + " ".join(f"> f{k}" for k in range(260)) + "; ls |& sudo reboot"
        self.assertIsNone(c.shell_reader.over_bound(command))
        self.refused([command])
        calls = []
        with mock.patch.object(c, "MAX_JUDGED", 8):
            c.offers_refusal("cat > a > b; setsid writer", TREE, set(),
                             lambda words, here, anchored=False: calls.append((words, anchored)))
        self.assertEqual(calls[0], (["writer"], False))
        self.assertTrue(any(anchored for _, anchored in calls))
        self.assertLessEqual(sum(len(words) for words, _ in calls), 8)

    def test_redirect_parent_components_across_a_real_symlink(self):
        physical = TREE / "physical"
        (physical / "inner").mkdir(parents=True)
        (physical / "note").touch()
        link = TREE / "link"
        link.symlink_to("physical/inner", target_is_directory=True)
        try:
            pattern(r"^> " + c.re.escape(str(TREE / "note")) + r"$")
            command = f"cat > {link}/../note"
            self.passed([command])
            self.passed([command], cwd=REPO, unattended=False)
            pattern(r"^> physical/note$")   # the existing filesystem resolver still sees the real file
            self.refused(["cat > link/../note"])
        finally:
            pattern(LIVE)

    def test_pushd_n_keeps_the_redirect_destination(self):
        command = f"pushd -n {OUT}; cat > note"
        try:
            pattern(r"^> " + c.re.escape(str(OUT / "note")) + r"$")
            self.passed([command], cwd=REPO)
            self.passed([command], cwd=REPO, unattended=False)
            pattern(r"^> " + c.re.escape(str(REPO / "note")) + r"$")
            self.refused([command], cwd=REPO)
            self.refused([command], "main", cwd=REPO, unattended=False)
        finally:
            pattern(LIVE)

    def test_physical_cd_does_not_invent_a_redirect_destination(self):
        physical = REPO / "physical-cd"
        (physical / "inner").mkdir(parents=True)
        link = REPO / "cd-link"
        link.symlink_to("physical-cd/inner", target_is_directory=True)
        command = f"cd -P {link}/..; cat > note"
        try:
            pattern(r"^> " + c.re.escape(str(REPO / "note")) + r"$")
            self.passed([command], cwd=REPO)
            self.passed([command], cwd=REPO, unattended=False)
            pattern(r"^> note$")   # an unknown folder still offers the target as typed
            self.refused([command], cwd=REPO)
            self.refused([command], "main", cwd=REPO, unattended=False)
        finally:
            pattern(LIVE)

    def test_physical_cd_does_not_borrow_the_departed_policy(self):
        try:
            pattern(r"^writer$")   # only REPO refuses writer; OUT and the session's folder do not
            self.passed([f"cd {REPO}; cd -P {OUT}; writer",
                         f"cd {REPO}; cd -Pe {OUT}; writer",
                         f"cd {REPO}; cd -P {OUT}; echo $(writer)"], cwd=OUT)
            # The destination and session still judge offers that main's splitter misses.
            self.refused([f"cd {OUT}; cd -P {REPO}; ls |& writer"], cwd=OUT)
            self.refused([f"cd {OUT}; cd -P {OUT}; ls |& writer"], cwd=REPO)
        finally:
            pattern(LIVE)

    def test_mixed_width_padded_ranges_in_both_policy_modes(self):
        try:
            for step in (100, 200):   # both confirmed triggers share the same padding defect
                command = f"cat > note{{01..100..{step}}}"
                for unattended in (True, False):
                    with self.subTest(step=step, unattended=unattended):
                        pattern(r"^> note01$")
                        self.passed([command], cwd=REPO, unattended=unattended)
                        pattern(r"^> note001$")
                        self.refused([command], "acts on one" if unattended else "main", cwd=REPO, unattended=unattended)
        finally:
            pattern(LIVE)

    def test_normalized_harmless_devices_in_both_policy_modes(self):
        try:
            pattern(r"^> /dev/")
            for unattended in (True, False):
                self.passed(["cat > /dev/./null", "cat > /dev//null", "cd /dev; cat > ./null"],
                            cwd=REPO, unattended=unattended)
                self.refused(["cat > /dev/./disk2", "cat > /dev/link/../null"],
                             "acts on one" if unattended else "main", cwd=REPO, unattended=unattended)
        finally:
            pattern(LIVE)

    def test_unknown_redirect_does_not_borrow_the_departed_policy(self):
        try:
            pattern(r"^> note$")   # only REPO has this policy; OUT is the session's folder
            self.passed([f"cd {REPO}; cd -P {OUT}; cat > note",
                         f"cd {REPO}; cd -P {OUT}; echo $(cat > note)",
                         f'cd {REPO}; cd "$X"; cat > note'], cwd=OUT)
            self.refused([f"cd {REPO}; cat > note"], cwd=OUT)   # known destinations still judge
            for unattended in (True, False):
                self.refused([f"cd {OUT}; cd -P {OUT}; cat > note"],
                             "acts on one" if unattended else "main", cwd=REPO, unattended=unattended)
            pattern(r"^> " + c.re.escape(str(REPO / "note")) + r"$")
            self.refused([f'cd {REPO}; cd "$X"; cat > {REPO}/note'], cwd=OUT)   # an absolute target has its own policy
        finally:
            pattern(LIVE)

    def test_tab_stripped_heredoc_redirects_in_both_modes(self):
        command = 'cat <<-EOF\n$(cat > "note\n\tpart")\nEOF'
        try:
            pattern("^> note\n\tpart$")
            self.passed([command], cwd=REPO)
            self.passed([command], cwd=REPO, unattended=False)
            pattern("^> note\npart$")
            self.refused([command], cwd=REPO)
            self.refused([command], "main", cwd=REPO, unattended=False)
        finally:
            pattern(LIVE)

    def test_unsupported_ranges_leave_main_to_judge(self):
        try:
            for target, wrong in (("note{1..1..0}", "note{1..1..0}"), ("note{a..a..0}", "note{a..a..0}"),
                                  ("note{1..-001..20}", "note001")):
                command = "cat > " + target
                with self.subTest(target):
                    self.assertIsNone(c.shell_reader.over_bound(command))
                    pattern(r"^> " + c.re.escape(wrong) + r"$")
                    self.passed([command], cwd=REPO)
                    self.passed([command], cwd=REPO, unattended=False)
                    self.assertEqual(c.reader_offers(command, REPO), [])
        finally:
            pattern(LIVE)
        rows = ["ls |& sudo reboot; echo a > n{1..100}", "echo a > n{1..100}; setsid sudo reboot", "setsid sudo reboot > f{1..1..0}"]
        self.refused(rows)   # the reader alone sees these commands: a range beside one must not lose it
        self.refused(rows[:1], "main", cwd=REPO, unattended=False)
        self.refused(["cat > note{1..1..0}; " + D])   # declining the new read never loses main's denial

    def test_a_command_keeps_the_folder_main_judged_it_in(self):
        self.refused([f"cd {REPO} && true & ls |& sudo reboot", f"ls | cd {REPO}; ls |& sudo reboot",
                      f"cd {REPO} | ls; ls |& sudo reboot", f"cd {REPO} & ls |& sudo reboot",
                      f"pushd -n {REPO}; ls |& sudo reboot"], cwd=OUT)
        rows = ["(true || cd /tmp); ls |& sudo reboot", "if [ -d a ]; then ls; else if cd b; then ls; fi; fi\nls |& sudo reboot"]
        self.refused(rows + ["(cd /tmp || exit 1); setsid sudo reboot", '(cd sub || exit 1)\necho "$(ssh host sudo reboot)"',
                             "if [ -d a ]; then ls; else if cd b; then ls; fi; fi; setsid sudo reboot"])
        self.refused(rows, "main", cwd=REPO, unattended=False)

    def test_a_write_after_a_failed_cd_is_not_judged_in_its_folder(self):
        live = "~/Library/LaunchAgents"
        self.passed([f"cd {live} || {{ echo no > err.log; exit 1; }}", f"cd {live} || echo no > err.log",
                     f"if cd {live}; then ls; else echo no > err.log; fi", f"cd {live} &&\nls &\necho a > notes.txt",
                     f"sudo -n cd {live}; echo a > n.txt", f"cd {live}; builtin cd /tmp; echo a > x.txt"])
        self.refused([f"cd {live} || exit 1; echo a > x.plist", f"cd {live} || exit 1\necho a > x.plist"])

    def test_heredoc_redirects_use_the_openers_folder_in_both_modes(self):
        live, other = "~/Library/LaunchAgents", "/tmp"
        for unattended in (True, False):
            kw = {"cwd": REPO, "unattended": unattended}
            reason = "acts on one" if unattended else "main"
            command = f"cd {live}; cat <<EOF && cd {other}\n$(echo > note)\nEOF"
            self.assertTrue(c.reader_offers(command, REPO))
            self.refused([command], reason, **kw)
            self.passed([f"cd {other}; cat <<EOF && cd {live}\n$(echo > note)\nEOF"], **kw)
            self.passed([f"cd {live}; cat <<'EOF' && cd {other}\n$(echo > note)\nEOF"], **kw)
        self.assertFalse(owner().exists())

    def test_past_the_bound(self):
        with mock.patch.object(c, "owner_call") as call:
            for unattended in (True, False):
                self.refused(["ls" + " " * 199_000 + "; ls"], "line lengths squared, summed", unattended=unattended)
        self.assertEqual(call.mock_calls, [mock.call("")] * 2)   # the text unread, a gh-owner mark gone all the same
        self.assertFalse(owner().exists())

    def test_local_script_sources_in_both_modes(self):
        try:
            pattern(r"^reboot$|^pwd$")
            rows = [f"bash {EOF}reboot\nEOF", "bash <<EOF\nreboot\nEOF", "bash <<< reboot", "cat <<< reboot | bash",
                    "cat <<EOF | sudo bash -s\nreboot\nEOF", "<<< reboot |& bash", "eval 'setsid reboot'",
                    f"bash -euo pipefail {EOF}reboot\nEOF", f"bash -s -- a {EOF}reboot\nEOF",
                    *(f"bash {options} {EOF}pwd\nEOF" for options in
                      ("-s -help", "-s -version", "--rcfile --help", "--init-file --version", "-rcfile -n"))]
            for unattended in (True, False):
                kw = {"cwd": REPO, "unattended": unattended}
                for command in rows:
                    self.assertTrue(any(o.script and o.words[0] in ("reboot", "pwd") for o in c.reader_offers(command, REPO)))
                self.refused(rows, "acts on one" if unattended else "main", **kw)
                self.passed([f"bash {option} {EOF}pwd\nEOF" for option in ("--help", "-help", "--version", "-version")], **kw)
                self.passed(["bash file <<< reboot", "bash 3<<< reboot", "cat <<< reboot", "cat - <<< reboot | bash",
                             "cat <<< reboot | xargs bash", "xargs cat <<< reboot | bash"], **kw)
            self.assertFalse(owner().exists())
        finally:
            pattern(LIVE)
        self.refused(["bash -c 'echo \"$(sudo reboot)\"'", f"bash {EOF}{D}\nEOF", f"bash <<EOF\n{D}\nEOF",
                      f"bash <<< '{D}'", "bash -euo pipefail -c 'setsid sudo reboot'"])
        self.assertFalse(owner().exists())

    def test_printed_scripts_in_both_modes(self):
        def held(rx, rows, quiet=(), unseen=()):
            """`rows` are refused, by an offer of a printed script, and `quiet` and `unseen` pass; `unseen` offer no printed script."""
            pattern(rx)
            for unattended in (True, False):
                kw = {"cwd": REPO, "unattended": unattended}
                self.refused(rows, "acts on one" if unattended else "main", **kw)
                self.passed([*quiet, *unseen], **kw)
            for command in (*rows, *unseen):
                self.assertEqual(any(o.script == c.shell_reader.PRINTED for o in c.reader_offers(command, REPO)), command in rows, command)
        mixed, second = "'first\\nsecond' | bash", r"^second$"
        try:
            held(r"^sample$", ["printf sample | bash -s -help", "printf sample | bash -s -version", "printf sample | bash --rcfile --help",
                               "printf sample | bash --init-file --version", "echo sample |& sudo bash -s", "printf 'ls\\nsample\\n' | bash",
                               "echo -e 'ls\\nsample' | bash", "echo 'ls\\nsample' | bash", "for h in a b; do echo sample | bash; done",
                               "if true; then printf '%s\\n' ls sample | bash; fi", "{ echo sample | bash; }", "! echo sample | bash",
                               "echo sample |\nbash", "printf 'bash -c %q' 'ls; sample' | bash", "eval 'echo sample | bash'"],
                 unseen=[*(f"printf sample | bash {o}" for o in ("--help", "--version", "-help", "-version")), "echo sample | cat",
                         "printf 'ls\\nsample\\n' | grep x", "echo sample | xargs bash", "echo sample | bash file", "printf '%.0s' sample | bash"])
            # Attended matches the typed backslash; unattended matches the resulting word (R1).
            held(second, [*(f"{shell} {EOF}echo {o} {mixed}\nEOF" for shell, o in (("sh", "-e -E"), ("sh", "-E -e"), ("sh", "-eE"), ("sh", "-E"), ("dash", "-e -E"),
                                                                                  ("zsh", "-e -E"), ("bash", "-E -e"), ("bash", "-Ee"), ("bash", "-e")))],
                 [*(f"bash {EOF}echo {o} {mixed}\nEOF" for o in ("-e -E", "-eE")), f"zsh {EOF}echo -E {mixed}\nEOF"])
            held(r"^first(?:\\n|n)second$", [f"{shell} {EOF}echo {o} {mixed}\nEOF" for shell, o in (("bash", "-e -E"), ("bash", "-eE"), ("sh", "-E"))],
                 [f"bash {EOF}echo -E -e {mixed}\nEOF", f"sh {EOF}echo -e {mixed}\nEOF", f"zsh {EOF}echo -e -E {mixed}\nEOF"])
            held(r"^sample\b|^item0\b|^item010\b", ["printf 'item%d' | bash"],
                 ["printf 'echo \"%q\"' '$(sample)' | bash", "printf 'item%d' +7 | bash", "printf 'item%i' 010 | bash"])
            self.assertFalse(owner().exists())
        finally:
            pattern(LIVE)
        self.refused([f"echo '{D}' | bash", f"echo '{D}' |\nbash", "echo setsid sudo reboot | bash", "echo 'echo a > ~/Library/LaunchAgents/x' | bash"])
        self.passed(["echo 'setsid cat reboot' | bash", "echo 'setsid reboot' | cat"])
        self.assertFalse(owner().exists())

    def test_noexec_cancellation_and_wrapper_operands(self):
        try:
            pattern(r"^sample$")
            for unattended in (True, False):
                kw, reason = {"cwd": REPO, "unattended": unattended}, "acts on one" if unattended else "main"
                self.refused([f"{wrapper} bash {EOF}sample\nEOF" for wrapper in ("exec -a ordinary", "exec -a xargs", "sudo -u xargs")], reason, **kw)
                self.refused([f"bash {options} {EOF}sample\nEOF" for options in
                              ("-euo noexec +n", "-euo noexec +eo noexec", "+euo noexec")], reason, **kw)
                self.passed([f"bash {options} {EOF}sample\nEOF" for options in
                             ("-euo noexec", "+euo noexec -n", "-euo noexec +n -o noexec", "--rcfile --help -n")], **kw)
                self.passed(["cat <<< sample | exec -a ordinary xargs bash"], **kw)
            for command in ("bash -nc sample", f"bash -o noexec {EOF}sample\nEOF"):
                self.assertFalse(any(o.script for o in c.reader_offers(command, TREE)))
        finally:
            pattern(LIVE)
        self.refused(["setsid bash -nc 'sudo reboot'", "cd /tmp && bash -noprofile -c 'sudo reboot'"])
        self.assertFalse(owner().exists())   # main's unattended noexec denials remain

    def test_script_folders_failures_and_priority(self):
        self.refused([f"cd scripts; bash {EOF}python3 deploy.py\nEOF"])
        for unattended in (True, False):
            kw = {"cwd": REPO, "unattended": unattended}
            self.refused(["cd ~/Library/LaunchAgents; bash <<EOF && cd /tmp\necho $(echo x > note)\nEOF"],
                         "acts on one" if unattended else "main", **kw)
            self.passed([f'cd scripts; cd "$X"; bash {EOF}echo x > deploy.py\nEOF',
                         "bash <<EOF && cd ~/Library/LaunchAgents\necho $(echo x > note)\nEOF",
                         f"bash -c 'cd scripts'; echo x > deploy.py"], **kw)
        for body in ("partial\ncase x in a) b;; esac", "a\n" * 399, "cd ~\ud800"):
            command = f"bash {EOF}{body}\nEOF\nbash -c 'setsid reboot'"
            self.assertIn(["reboot"], [o.words for o in c.reader_offers(command, TREE) if o.script])
            self.refused([command])
        judged = []
        with mock.patch.object(c, "MAX_JUDGED", 9):
            c.offers_refusal(f"bash {EOF}s1; s2 > a\nEOF\nw1 > b; w2", TREE, set(),
                             lambda words, here, anchored=False: judged.append(words[-1]))
        self.assertEqual([os.path.basename(w) for w in judged], ["bash", "w1", "w2", "b", "b", "s1", "s2"][:len(judged)])
        self.assertIn("s1", judged)

    def test_a_script_offer_is_never_split_again(self):
        offer = c.shell_reader.Offer(["tool", "a\nb | c"], "tool 'a\nb | c'", str(TREE), False, True)
        judged = []
        with mock.patch.object(c, "reader_offers", return_value=[offer]), mock.patch.object(c, "walk") as walking:
            c.offers_refusal("", TREE, set(), lambda words, here: judged.append(words))
        walking.assert_not_called()
        self.assertEqual(judged, [offer.words])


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

    def test_a_5000_line_script(self):
        command = "bash " + EOF + "echo line\n" * 5000 + "EOF"
        self.assertFalse(any(o.script for o in c.reader_offers(command, TREE)))   # whole script exceeds the command cap
        for unattended in (True, False):
            with self.subTest(unattended=unattended):
                self.assertLess(self.clock(command, unattended=unattended), 0.8)

    def test_a_script_of_nested_braces_or_of_home_folders(self):
        nested = "'" + "${a\n" * 19_500 + "x\n" + ("}" * 50 + "\n") * 390 + "' y\n"
        names = iter(range(11_000))
        homes = "".join("a" + "".join(f" > ~u{next(names)}" for _ in range(50)) + "\n" for _ in range(200))
        for body in (nested, homes):
            command = "bash " + EOF + body + "EOF"
            for unattended in (True, False):
                with self.subTest(body[:20], unattended=unattended):
                    self.assertLess(self.clock(command, unattended=unattended), 5)

    def test_printed_scripts(self):
        """Formats used again for each value, in many producers and at either end of a long line, a long blank run, and many short ones."""
        for command in (
                "bash " + EOF + ("printf '" + "%s" * 300 + "' " + "a " * 300 + "| bash\n") * 40 + "EOF",
                "bash " + EOF + ("printf '" + "%%" * 310 + "%s' " + ("a " * 40 + "\\\n") * 8 + "| bash\n") * 76 + "EOF",
                "printf '%s" + "ssh host " * 300 + "' " + "a " * 37 + "| bash", "printf '" + "ssh host " * 300 + "%s' " + "a " * 36 + "| bash",
                "bash " + EOF + "printf '%s" + "\n" * 2800 + "' 'tool \"' " + "'' " * 27 + "'\"' | bash\nEOF",
                "printf '" + "x" * 6900 + "%s' " + "a " * 400 + "| bash", "echo 'tool a; tool b' | bash; " * 200,
                "bash " + EOF + "echo -e -E 'tool a/b\\ntool c' | sh\n" * 190 + "EOF"):
            self.assertIsNone(c.past_bound(command))
            for unattended in (True, False):
                with self.subTest(command[:60], unattended=unattended):
                    self.assertLess(self.clock(command, unattended=unattended), 5)

    def test_888_redirects_under_a_tenth_of_a_second(self):
        command = "echo x " + "> /tmp/f " * 888
        rx = c.re.compile(LIVE)   # compile once; main() alone on 888 redirects takes ~85 ms here (shlex + runner_token_cmd)
        c.re.compile(LONG)
        for label, fn in (
                ("offers_refusal", lambda: c.offers_refusal(
                    command, TREE, set(), lambda w, at, anchored=False: c.live_refusal(
                        w, at, lambda d: (REPO, REPO), lambda _: [("live_write_regex", LONG)], lambda p, real=False: REPO, anchored))),
                ("live_write", lambda: c.live_write(rx, command, TREE))):
            with self.subTest(label):
                start = time.process_time()
                self.assertFalse(fn())
                self.assertLess(time.process_time() - start, 0.1)
        for unattended in (True, False):
            with self.subTest(unattended=unattended):
                self.assertLess(self.clock(command, unattended=unattended), 1)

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
