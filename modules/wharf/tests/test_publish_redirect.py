"""checkpoint's redirect of a raw `gh pr create` or `gh pr ready` to `reviewed` (docs/attended-review-split-2026-12-22.md, S6):
the plan's 46 shapes with the verdict its probes gave each, gh's flags, and the hook run whole. No gh, no network."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
WHARF = Path(__file__).resolve().parents[1]
MARKS = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "WEEKLY_RUN", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
         "CLAUDE_CODE_SESSION_ATTENDED")
T = Path(tempfile.mkdtemp(prefix="publish-redirect-"))
unittest.addModuleCleanup(shutil.rmtree, T, True)
(T / "config" / "regatta").mkdir(parents=True)
(T / "config" / "regatta" / "owner").write_text("Ada\n")
(T / "plain").mkdir()
for name in (*MARKS, "REGATTA_HOME", "REGATTA_LEGACY", "GH_REPO"):
    os.environ.pop(name, None)
os.environ.update(REGATTA_CONFIG=str(T / "config"), CLAUDE_CONFIG_DIR=str(T / "claude"), CLAUDE_HOOK_NO_MIDTURN_PUSH="1",
                  CLAUDE_HOOK_NO_GITHUB="1")
sys.path.insert(0, str(WHARF / "hooks"))
import checkpoint  # noqa: E402

KEY = T / "config" / "wharf" / "publish-redirect"
C, R = "gh pr create", "gh pr ready"
REFUSED = {
    "plain create": C + " --fill", "plain ready": R + " 3", "--repo before pr": "gh -R o/r pr create --fill",
    "--repo after pr": "gh pr -R o/r create --fill", "absolute gh path": "/usr/bin/" + C + " --fill",
    "after cd &&": "cd /tmp/x && " + C + " --fill", "env prefix": "GH_TOKEN=x " + C + " --fill",
    "env program": "env GH_TOKEN=x " + C + " --fill", "timeout": "timeout 60 " + C + " --fill",
    "sudo": "sudo -u x " + C + " --fill", "bash -c": "bash -c '" + C + " --fill'", "eval": "eval '" + C + " --fill'",
    "assignment from $()": "x=$(" + C + " --fill)", "xargs": "echo 3 | xargs " + R, "alias pr new": "gh pr new --fill",
    "--draft=false": C + " --draft=false --fill", "--dry-run=false": C + " --dry-run=false --fill",
    "--undo=false": R + " 3 --undo=false", "a title that is -h": C + " --title -h --fill",
    "a reviewer that is -d": C + " --fill --reviewer -d"}
ALLOWED = {
    "$() inside double quotes": 'echo "$(' + C + ' --fill)"', "verb in a variable": "v=create; gh pr $v --fill",
    "gh in a variable": "G=gh; $G pr create --fill", "a script": "./publish.sh", "gh api": "gh api repos/o/r/pulls --input b.json",
    "draft, long": C + " --draft --fill", "draft, short": C + " -d --fill", "dry run": C + " --dry-run --fill", "help": C + " --help",
    "ready --undo": R + " 3 --undo", "list, search word": "gh pr list --search 'create'", "list, label word": "gh pr list --label ready",
    "view of a branch": "gh pr view ready", "edit, label word": "gh pr edit 3 --add-label ready",
    "comment body word": "gh pr comment 3 --body create", "commit message": 'git commit -m "docs: say ' + C + '"',
    "grep": 'grep -rn "' + C + '" docs', "quoted heredoc": "cat > f <<'EOF'\n" + C + " --fill\nEOF",
    "plain heredoc": "cat > f <<EOF\n" + C + " --fill\nEOF", "comment": "ls # " + C, "draft, joined -df": C + " -df",
    "draft, joined -fd": C + " -fd", "draft, joined -dt x": C + " -dt x --body-file b",
    "heredoc into bash": "bash <<'EOF'\n" + C + " --fill\nEOF", "unquoted backticks": "url=`" + C + " --fill`",
    "find -exec": "find . -maxdepth 0 -exec " + C + " --fill \\;"}


def hook(command: str, script: Path = WHARF / "hooks" / "checkpoint.py", session: str = "sess-1", cli: str = "", **env: str) -> str:
    """The reason the hook at SCRIPT refuses a Bash COMMAND with, "" where it lets it run."""
    said = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command}, "session_id": session,
            "cwd": str(T / "plain"), **({"regatta_cli": cli} if cli else {})}
    p = subprocess.run([sys.executable, "-B", str(script)], input=json.dumps(said), capture_output=True, text=True, timeout=60,
                       env={**os.environ, **env})
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else {}
    return out["permissionDecisionReason"] if out.get("permissionDecision") == "deny" else ""


class Shapes(unittest.TestCase):
    def test_the_46_shapes(self):
        self.assertEqual((len(REFUSED), len(ALLOWED)), (20, 26))
        for name, command in REFUSED.items():
            with self.subTest(name):
                self.assertEqual(checkpoint.publish_redirect(command), R if "ready" in command else C)
        for name, command in ALLOWED.items():
            with self.subTest(name):
                self.assertIsNone(checkpoint.publish_redirect(command))

    def test_a_command_over_several_lines(self):
        doc = '"$(cat <<\'EOF\'\n' + C + ' --fill\nEOF\n)"'
        for command, refused in (
                (C + " \\\n  --title t \\\n  --draft", False), (C + " \\\n --help", False), (C + " \\\n --dry-run", False),
                (C + " \\\n  --title t \\\n  --fill", True), ("gh \\\n pr create --fill", True), ("gh pr \\\n ready 3", True),
                ("/x/reviewed \\\n" + C + " --fill", False), (C + " --title t --body " + doc + " --draft", False),
                (C + " --title t --body " + doc, True), ('git commit -m "docs: x\n\n' + C + ' is refused"', False),
                ("gh issue comment 3 --body 'Steps:\n" + C + " --fill'", False), (C + ' --draft --title t --body "a\n' + R + ' 3"', False),
                ("cat > f <<'PR-BODY'\n" + C + " --fill\nPR-BODY", False), ('cat > f <<"PR BODY"\n' + C + "\nPR BODY\n" + R + " 3", True),
                ("x=$((1<<2))\n" + C + " --fill", True), ("echo 'use <<EOF'\n" + C + " --fill", True), ("echo a\n" + R, True),
                ('t=$(cat title); ' + C + ' --title "$t" --fill', True), ("(cd /x && make); " + C + " --fill", True),
                ("(cd /x && make); timeout 9 " + C + " --draft", False), ("(a) && " + R, True),
                ("url=$(" + C + ' --fill); echo "$url"', True), ("(cd /x && " + R + " 3); ls", True), ("url=$(" + C + " --fill)|| exit 1", True),
                ("(" + R + " 3)&& echo done", True), ("n=$(" + R + " 3); " + C + " --draft", True), ("bash -c 'url=$(" + C + " --fill); echo $url'", True),
                ("bash -c 'set -e\n" + C + " --fill'", True), ("bash -lc 'cd /x\n" + R + " 3'", True), ("eval 'cd /x\n" + R + " 3'", True),
                ("u=$(cd /x\n" + C + " --fill\n)", True), ("bash -c 'git commit -m \"x\n" + C + "\"'", False),
                (C + " --head $(git branch --show-current) --title t --draft", False), (C + " --body-file <(echo hi) --title t --dry-run", False),
                (C + " --title t --body '' --draft", False),
                (C + " --head $(git branch --show-current) --fill", True), ("ls # don't\n" + C + " --fill", True), ("ls # it's " + C, False),
                ("case $x in a) " + C + " --fill;; esac", True), ("cat <<A <<B\n" + C + "\nA\n" + C + "\nB\n" + R, True), ("cat <<<x\n" + R, True),
                ("cat <<-E\n\t" + C + "\n\tE\n" + R + " 3", True), (C + " --title 'never closed", False), ("((x << 2)) && " + R, True),
                ("echo ${x:-it's}; " + C + " --fill", True), ("if ! " + C + " --fill 2>&1 | tee log; then :; fi", True)):
            with self.subTest(command):
                self.assertEqual(bool(checkpoint.publish_redirect(command)), refused)

    def test_a_body_with_quote_marks_of_its_own(self):
        for body in ('On a 5" screen:', "it doesn't", 'saves "about $5 a week"', 'a "--draft" call', '["\\w]', "a ) and a `", ""):
            doc = '"$(cat <<\'EOF\'\n' + body + "\n" + C + " --fill\nEOF\n)\""
            for command, refused in (("git commit -m " + doc, False), ("gh issue comment 3 --body " + doc, False), (C + " --title t --body " + doc, True),
                                     (C + " --title t --body " + doc + " --draft", False), (C + " --body " + doc.replace("EOF\n)", "EOF)") + " -d", False)):
                with self.subTest(command):
                    self.assertEqual(bool(checkpoint.publish_redirect(command)), refused)

    def test_a_hash_inside_a_word_is_no_comment(self):
        for command, refused in (
                (C + " --title Fix#12 --draft", False), (C + " --title t --body-file /tmp/pr#12.md -d", False), (C + " --title Fix\\ #12 --draft", False),
                (C + " --title $(cat t)#12 --draft", False), (C + " --title x\\\n#12 --draft", False), (C + " --title 'a '#12 --draft", False),
                ("[ $# -eq 0 ] && " + C + " --fill", True), ("echo a#b; " + C + " --fill", True), ("echo $(date)#x; " + C + " --fill", True),
                ("gh issue view https://example.com/i/3#c-9 && " + R + " 3", True), ("git commit -m Fix\\ #12 && " + C + " --fill", True),
                ("ls \\\n # " + C, False), ("ls;#" + C, False), ("(ls)# " + C, False), ("x=$(ls # it's\n); " + R, True)):
            with self.subTest(command):
                self.assertEqual(bool(checkpoint.publish_redirect(command)), refused)

    def test_a_redirect_is_no_word(self):
        for command, refused in (
                ("</dev/null " + C + " --fill", True), ("< b.md " + C + " -F - -t x", True), ("2>/dev/null " + C + " --fill", True),
                ("gh 2>/dev/null pr create --fill", True), (C + " --fill >$LOG 2>&1", True), ("ls 2>&1 | tee log && " + R, True), ("&>log " + R, True),
                ("2>&1>/dev/null " + C + " --fill", True), ("&>|log " + C + " --fill", True), ("true &2>/dev/null " + C + " --fill", True),
                ("true;>log " + C + " --fill", True), (C + " --draft;>log cut -f1", False),
                (C + " --title 3 >log --draft", False), (C + " --fill 2>&1 -d | cat", False), (C + " --title '>' --draft", False),
                (C + " --title \\> --draft", False), ("echo > gh pr create", False)):
            with self.subTest(command):
                self.assertEqual(bool(checkpoint.publish_redirect(command)), refused)

    def test_brackets_and_quoted_operators_that_run_nothing(self):
        for command, refused in (
                ('args=(' + C + ' --title t)\nargs+=(--draft)\n"${args[@]}"', False), ('[[ "$cmd" =~ ^(' + C + "|" + R + ") ]] && echo hit", False),
                ("if [[ $l =~ (" + C + ") ]]; then echo hit; fi", False), ("case $a in (" + C + ") echo no;; (" + R + ") echo;; esac", False),
                ("case $a in (x) " + C + " --fill;; esac", True), ("case $a in\n(x) ls;;\n(y) " + R + ";; esac", True),
                ("x=($(" + C + " --fill))", True), ("ls &&(" + R + " 3)", True), ("[[ $a =~ (b) ]] && " + R, True),
                (C + " --title t --label ';' --draft", False), (C + ' --label "&&" --draft', False), (C + " --label \\; -d", False), ("echo '|' " + R, False),
                ("bash ./judge.sh -c '" + C + " --fill'", False), ("bash -euo pipefail -c 'cd /x; " + C + " --fill'", True),
                ("bash -c -e '" + R + "'", True), ("bash --norc -ec \"true && " + R + "\"", True), ("bash -c 'echo \";\" " + R + "'", False),
                ("bash -c 'ls >log 2>&1 && " + R + "' x -c y", True), ("eval \"ls | cat; " + R + "\"", True)):
            with self.subTest(command):
                self.assertEqual(bool(checkpoint.publish_redirect(command)), refused)

    def test_a_long_text_is_read_in_time(self):
        started = time.monotonic()
        for text in ("'" + "a b c\n" * 170000 + "'", "$( " * 20000, "(( " * 20000, "<<A " * 20000, "'\n" * 40001, "gh pr " * 40000, "`" * 40001, "${" * 40000, "$((1)) " * 20000):
            checkpoint.publish_redirect(C + " -d " + text)
        self.assertLess(time.monotonic() - started, 20)

    def test_flags_as_gh_reads_them(self):
        for command, refused in (
                (C + " --draft --draft=false -f", True), (C + " --draft=false --draft -f", False), (C + " -d=false -f", True),
                (C + " -fd=true", False), (C + " -tdraft -f", True), (C + " -td -f", True), (C + " -t=d -f", True),
                (C + " --attach -d -f", True), (C + " --title=--draft -f", True), (C + " --body --help -t x", True),
                (C + " -f -- --draft", True), (C + " -h", False), ("gh pr --help create", False), ("gh --repo=o/r pr ready 3", True),
                ("gh pr --repo ready create -f", True), (R + " -R -h 3", True), ("gh pr", False), ("gh", False), ("gh issue create -t x", False),
                ("gh pr view 3 && " + R + " 3", True), (C + " -d -f && " + R, True), (C + " $FLAGS --fill", False), (C + " --title $T --fill", True),
                (R + " $PR", True)):
            with self.subTest(command):
                self.assertEqual(bool(checkpoint.publish_redirect(command)), refused)

    def test_no_process_and_no_peer_and_a_failure_allows(self):
        with patch.object(subprocess, "Popen", side_effect=AssertionError("a process")), \
                patch.object(checkpoint.common, "tool", side_effect=AssertionError("a peer")):
            self.assertEqual(checkpoint.publish_redirect(C + " -f"), C)
        import reviewed
        for error in (ValueError("torn"), RecursionError(), SystemExit(2)):
            for where, name in ((checkpoint, "tokenize"), (reviewed, "hands_over"), (reviewed, "unattended"),
                                (checkpoint.common, "config_read")):
                with self.subTest(name, error=error), patch.object(where, name, side_effect=error):
                    self.assertIsNone(checkpoint.publish_redirect(C + " -f"))


class Hook(unittest.TestCase):
    def tearDown(self):
        KEY.unlink(missing_ok=True)

    def test_an_attended_session_is_told_the_verb(self):
        said = hook("cd /tmp && " + C + " --title t --body-file b")
        verb = str(WHARF / "bin" / "reviewed")
        self.assertIn("%s gh pr create" % verb, said)
        self.assertTrue(os.access(verb, os.X_OK))
        self.assertIn("/finish", said)
        self.assertIn("hands a pull request over, and nothing has asked", said)   # how the plan's measure.py tells this refusal from another
        self.assertNotIn("--session", said)
        self.assertEqual(hook(C + " --draft --fill"), "")
        self.assertEqual(hook("%s gh pr create --fill" % verb), "", "the road it names runs")
        self.assertIn("pr restack", hook(R + " 3 --undo"), "a toggle back to draft keeps its own refusal")

    def test_a_vendor_session_is_told_its_own_key(self):
        said = hook(R + " 3", session="codex:t1", cli="codex")
        self.assertIn("build-review prompt <the checkout> --session codex:t1", said)

    def test_a_run_nobody_watches_passes(self):
        for name in MARKS:
            with self.subTest(name):
                self.assertEqual(hook(C + " --fill", **{name: "0" if name.endswith("ATTENDED") and "UN" not in name else "1"}), "")

    def test_the_switch(self):
        KEY.parent.mkdir(exist_ok=True)
        script = str(WHARF / "hooks" / "checkpoint.py")
        for text, read in ((None, "on"), ("off\n", "off"), ("OFF # a trial\n", "off"), ("off\n#\na\ntrial\n", "off"), ("on\n", "on"), ("maybe\n", "on")):
            with self.subTest(text):
                KEY.unlink(missing_ok=True)
                if text is not None:
                    KEY.write_text(text)
                p = subprocess.run([sys.executable, "-B", script, "limit", "wharf/publish-redirect"], capture_output=True, text=True, timeout=60)
                self.assertEqual((p.returncode, p.stdout), (0, read + "\n"))
                self.assertEqual("default" in p.stderr, text == "maybe\n")
                self.assertEqual(bool(hook(C + " --fill")), read == "on")

    def test_wharf_and_the_core_alone(self):
        tree = T / "tree"
        (tree / ".claude-plugin").mkdir(parents=True)
        (tree / ".claude-plugin" / "marketplace.json").write_text("")
        for name in ("regatta", "wharf"):
            shutil.copytree(WHARF.parent / name, tree / "modules" / name, ignore=shutil.ignore_patterns("tests", "__pycache__"))
        script = tree / "modules" / "wharf" / "hooks" / "checkpoint.py"
        self.assertIn("modules/wharf/bin/reviewed gh pr create", hook(C + " --fill", script=script))
        said = hook(C + " --fill", script=script, session="codex:t1", cli="codex")
        self.assertIn("reviewed gh pr create", said)
        self.assertNotIn("--session", said, "no loop to name")


class GuestMerge(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(dir=T))
        self.reg = self.d / "repos.json"
        self.reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo", "merge": "theirs"},
                                                  "ours": {"github": "Our-Org/Ordinary"}}}))
        self.guest = self.d / "opaque-dir"
        self.ours = self.d / "ours"
        for folder, url in ((self.guest, "https://github.com/other-team/guest-repo.git"),
                            (self.ours, "https://github.com/our-org/ordinary.git")):
            folder.mkdir()
            subprocess.run(["git", "-C", str(folder), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(folder), "remote", "add", "origin", url], check=True)

    def tearDown(self):
        KEY.unlink(missing_ok=True)

    def run_hook(self, command: str, cwd: "Path | None" = None, **env: str) -> str:
        said = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                "session_id": "sess-g", "cwd": str(cwd or T / "plain")}
        p = subprocess.run([sys.executable, "-B", str(WHARF / "hooks" / "checkpoint.py")], input=json.dumps(said),
                           capture_output=True, text=True, timeout=60,
                           env={**os.environ, "CLAUDE_REPOS_JSON": str(self.reg), **env})
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else {}
        return out["permissionDecisionReason"] if out.get("permissionDecision") == "deny" else ""

    def held(self, *commands: str, cwd: "Path | None" = None, **env: str) -> None:
        for cmd in commands:
            with self.subTest(held=cmd):
                self.assertIn("another team's repo", self.run_hook(cmd, cwd, **env))

    def passes(self, *commands: str, cwd: "Path | None" = None) -> None:
        for cmd in commands:
            with self.subTest(passes=cmd):
                self.assertEqual(self.run_hook(cmd, cwd), "")

    def test_a_merge_in_a_guest_repo_is_refused(self):
        self.held("r=other-team/guest-repo; gh pr merge 4 --repo $r",
                  "for r in other-team/guest-repo; do gh pr merge 4 --squash --repo $r; done",
                  "gh pr merge 4 --repo Other-Team/Guest-Repo", "gh -R other-team/guest-repo pr merge 4",
                  "gh pr merge https://github.com/other-team/guest-repo/pull/4",
                  "gh api -X PUT repos/other-team/guest-repo/pulls/4/merge",
                  "gh api repos/other-team/guest-repo/merges -f base=main -f head=feat",
                  'r=other-team/guest-repo; gh api -X PUT "repos/$r/pulls/4/merge"',
                  "out=$(gh pr merge 4 --repo other-team/guest-repo)", 'out="$(gh pr merge 4 --repo other-team/guest-repo)"',
                  "echo `gh pr merge 4 --repo other-team/guest-repo`", "timeout 60 gh pr merge 4 -Rother-team/guest-repo",
                  "bash -c 'gh pr merge 4 --repo other-team/guest-repo'",
                  "gh api -X PUT \\\n  repos/other-team/guest-repo/pulls/4/merge", "gh pr merge 4 \\\n  --repo other-team/guest-repo",
                  "git commit -m 'one'\ngh pr merge 4 --repo other-team/guest-repo",
                  'out="$(gh pr merge "$n" --repo other-team/guest-repo 2>&1)"; echo "$out"',
                  'r=other-team/guest-repo; out="$(gh pr merge 4 --repo "$r" 2>&1)"; echo "$out"',
                  'for n in 1 3; do echo "$n: $(gh pr merge "$n" --repo other-team/guest-repo 2>&1 | tail -1)"; done',
                  'echo "$(gh api -X PUT "repos/other-team/guest-repo/pulls/4/merge")"',
                  'echo "$(gh pr merge $(gh pr list -q x) --repo other-team/guest-repo)"',
                  'echo "x `gh pr merge 4 --repo other-team/guest-repo`"')
        # by the folder: the session's own, or one the text goes to
        self.held(f"cd {self.guest} && gh pr merge 4", f'cd -- "{self.guest}" && gh pr merge 4', f"(cd {self.guest}; gh pr merge 4)",
                  f"pushd {self.guest} && gh pr merge 4", f"env -C {self.guest} gh pr merge 4",
                  f"cd {self.d} && cd opaque-dir && gh pr merge 4", f"cd {self.guest} && gh pr merge 4 --repo $r")
        self.held("gh pr merge 4", "gh pr \\\n merge 4", "gh pr merge 4 --repo $r", "gh api -X PUT repos/{owner}/{repo}/pulls/4/merge", cwd=self.guest)
        self.held('if out="$(gh pr merge "$n" --squash 2>&1)"; then echo ok; fi', 'bash -c "echo \\$(gh pr merge 4)"',
                  'bash -c "echo \\`gh pr merge 4\\`"', "2>&1>/dev/null gh pr merge 4",
                  "# it's here\nout=\"$(gh pr merge 4 2>&1)\"; echo 'rc'",
                  'v="$(gh pr merge 4 2>&1)"; d=`basename \\`pwd\\``; echo "$v"', "echo `basename \\`gh pr merge 4\\``",
                  'out="${1:-$(gh pr merge 4 --squash 2>&1)}"', 'echo "${x:-`gh pr merge 4`}"', 'out=${1:-$(gh pr merge "$n")}',
                  cwd=self.guest)
        # a line the outline gives up on: too long, or a quote that never closes
        for run in ('v="$(gh pr merge 4 2>&1)"', 'v="$(gh pr merge "$n" 2>&1)"', "v=\"`gh pr merge 4`\"", 'v="$(gh pr merge $(cat n))"'):
            with self.subTest(given_up=run):
                for line in (run + "; : " + "x " * (checkpoint.OUTLINE_LINE_MAX // 2), run + '; echo "'):
                    self.assertTrue(any(map(checkpoint.gh_merge, checkpoint.run_words(line))))
        for home in ("$HOME", "${HOME}"):
            self.held(f'cd "{home}/opaque-dir" && gh pr merge 4', f"cd {home}/opaque-dir && gh pr merge 4", HOME=str(self.d))
        for named in ("other-team/guest-repo", "github.com/other-team/guest-repo", "https://github.com/other-team/guest-repo"):
            self.held("gh pr merge 4", GH_REPO=named)
        # a folder this login may not search ends neither this check nor the ones after it
        locked = self.d / "locked"
        (locked / "in").mkdir(parents=True)
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        self.held(f"cd {locked}/in; gh pr merge 4", cwd=self.guest)
        self.reg.write_text(json.dumps({"repos": {"g": {"github": "https://github.com/Other-Team/Guest-Repo.git", "merge": "theirs"}}}))
        self.held("gh pr merge 4 --repo other-team/guest-repo")

    def test_attended_or_not_and_with_the_reviewed_switch_off(self):
        KEY.parent.mkdir(exist_ok=True)
        KEY.write_text("off\n")
        self.held("gh pr merge 4", cwd=self.guest)
        self.held("gh pr merge 4", cwd=self.guest, CLAUDE_UNATTENDED="1")
        self.held("gh pr merge 4 --repo other-team/guest-repo", REGATTA_UNATTENDED="1")

    def test_every_other_call_passes(self):
        self.passes("r=our-org/ordinary; gh pr merge 4 --repo $r", "gh pr merge 4", f"cd {self.ours} && gh pr merge 4", cwd=self.ours)
        self.passes("gh pr merge 4 --repo our-org/ordinary", "gh pr merge https://github.com/our-org/ordinary/pull/4",
                    "gh api -X PUT repos/our-org/ordinary/pulls/4/merge", "gh pr merge --help", "gh pr view 4",
                    "gh pr list --search merge", "git commit -m 'gh pr merge 4 is refused here'",
                    "git commit -m 'refuse `gh pr merge 4` here'", "grep -n '`gh pr merge`' README.md",
                    'git commit -m "Refuse it\n\ngh pr merge 4 is refused here."', 'git commit -m "refuse \\`gh pr merge 4\\`"',
                    "cat > n.md <<'EOF'\nrun `gh pr merge 4` there\nEOF",
                    "git commit -m \"$(cat <<'EOF'\nit's `gh pr merge 4`, or $(gh pr merge 4)\nEOF\n)\"", cwd=self.guest)
        self.passes("git commit -m 'hook: `gh pr merge 4 --repo other-team/guest-repo` is refused'", cwd=self.ours)
        self.passes("gh pr view 4 --repo other-team/guest-repo", "gh api repos/other-team/guest-repo/pulls/4")

    def test_an_origin_git_does_not_answer_for_refuses(self):
        slow = self.d / "bin"
        slow.mkdir()
        (slow / "git").write_text("#!/bin/sh\nexit 0\n")   # not executable: git does not start
        self.assertIn("cannot be told", self.run_hook("gh pr merge 4", self.guest, PATH=str(slow)))

    def test_a_registry_that_does_not_parse_refuses_and_names_the_file(self):
        self.reg.write_text("{torn")
        self.assertIn(str(self.reg), self.run_hook("gh pr merge 4"))
        self.passes("gh pr view 4")
        self.reg.unlink()
        self.passes("gh pr merge 4", cwd=self.guest)


if __name__ == "__main__":
    unittest.main()
