"""Offline tests for bin/agy-handoff: a branch frozen in an Antigravity clone, proven by its exact tip and its receipt.

Two scratch clones on a bare origin (one registered, one the window's), a scratch HOME and config dir. The idle windows run the
real hooks/sync.py and wharf-runs' real autofinish just under and just over their limits, each with a registered control. Every
`check` here also proves that it changed no head, worktree or owner file of the registered clone. The receiving session is wharf-runs'
real pickup and the real hooks/checkpoint.py; the rebuild commands are the ones in finish's handoff.md. The window's own skills are
bound in the scratch HOME and their commands run as written there."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

MOD = Path(__file__).resolve().parents[1]
TOOL = MOD / "bin" / "agy-handoff"
RUNS = MOD.parent / "wharf-runs"
SID = "eeeeeeee-0000-4000-8000-000000000005"
OTHER = "aaaaaaaa-0000-4000-8000-000000000001"
BRANCH = "claude/laptop/2026-12-24-topic"
CONTROL = "claude/laptop/2026-12-24-control"
GONE = 3 * 3600   # past every window and an owner's two hours
MARK = "Agy-Handoff: "
LOGIN = "https://sam:se" + "@cret@"   # joined here: the publish gate reads a whole one as an address

needs_runs = unittest.skipUnless((RUNS / "bin" / "pickup").is_file(), "wharf-runs is not installed")
needs_keel = unittest.skipUnless((MOD.parent / "keel" / "bin" / "keel").is_file(), "keel is not installed")


class Handoff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="agy-")
        self.addCleanup(self.tmp.cleanup)
        self.T = Path(self.tmp.name).resolve()
        self.base, self.cfg = self.T / "h", self.T / "config"
        self.claude = self.base / ".claude"
        for d in (self.base / "projects", self.cfg / "wharf", self.cfg / "wharf-runs", self.claude / "sessions", self.claude / "projects"):
            d.mkdir(parents=True)
        (self.cfg / "home").write_text(f"{MOD.parents[1]}\n")
        (self.cfg / "wharf-runs" / "host").write_text("laptop\n")
        self.gitcfg = self.T / "gitconfig"
        self.gitcfg.write_text("[user]\n\tname = Fixture\n\temail = t@t\n[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n"
                               "\taddEmbeddedRepo = false\n[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("CLAUDE", "DISPATCH_", "REGATTA", "AUTOFINISH", "PICKUP", "GIT_", "GH_", "GITHUB_", "VSCODE",
                                         "CODEX_", "AGY_", "GEMINI_", "ANTIGRAVITY_", "PLAN_HARNESS"))}
        self.env.update(HOME=str(self.base), REGATTA_CONFIG=str(self.cfg), REGATTA_STATE=str(self.T / "state"),
                        CLAUDE_HOOK_NO_BRANCH_LOG="1",   # its recorder outlives the hook and writes in the git folder `untouched` digests
                        CLAUDE_CONFIG_DIR=str(self.claude), GIT_CONFIG_GLOBAL=str(self.gitcfg), GIT_CONFIG_NOSYSTEM="1", GIT_CEILING_DIRECTORIES=str(self.T),
                        REGATTA_DRIVE_LIMITS="off", REGATTA_SCOPE_FILES="off", CLAUDE_TEND_BUDGET="300",
                        CLAUDE_HOOK_NO_SHEEP="1", CLAUDE_HOOK_NO_MIDTURN_PUSH="1", CLAUDE_HOOK_NO_AUTOFINISH="1",
                        # no child of a session start outlives its case, and none asks the host's gh
                        CLAUDE_HOOK_NO_GITHUB="1", CLAUDE_INDICATOR_INLINE="1", REGATTA_CLONE_DRIVERS_SWEEP="off")
        self.origin = self.T / "origin.git"
        self.git(self.T, "init", "-q", "--bare", str(self.origin))
        self.clone = self.base / "projects" / "demo"      # the registered one
        self.git(self.T, "init", "-q", str(self.clone))
        self.git(self.clone, "remote", "add", "origin", str(self.origin))
        (self.clone / ".claude").mkdir()
        (self.clone / ".claude" / "workflow.json").write_text(
            '{"checkpoint": true, "main": "main", "autofinish": "records", "records": ["docs/"], "forge": "git"}\n')
        self.first = self.commit(self.clone, "a.txt", "alpha\n")
        self.git(self.clone, "push", "-q", "-u", "origin", "main")
        self.registry({"demo": {}})
        self.ui = self.base / "agy" / "demo"               # the window's own
        self.git(self.T, "clone", "-q", str(self.origin), str(self.ui))
        with open(self.ui / ".git" / "info" / "exclude", "a") as fh:
            fh.write(".claude/\n")
        self.wt = self.ui / ".claude" / "worktrees" / "topic"
        self.git(self.ui, "worktree", "add", "-q", "-b", BRANCH, str(self.wt), "origin/main", "--no-track")
        self.work = self.commit(self.wt, "b.txt", "beta\n")

    # helpers
    def git(self, cwd, *args, env=None):
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=env or self.env, timeout=60)
        self.assertEqual(r.returncode, 0, f"git {args} in {cwd}: {r.stderr}")
        return r.stdout.strip()

    def commit(self, where, name, text):
        (Path(where) / name).parent.mkdir(parents=True, exist_ok=True)
        (Path(where) / name).write_text(text)
        self.git(where, "add", "-A")
        self.git(where, "commit", "-q", "-m", f"work on {name}")
        return self.git(where, "rev-parse", "HEAD")

    def registry(self, repos):
        (self.cfg / "wharf" / "repos.json").write_text(json.dumps({"repos": repos, "scopes": {}}))

    def run_(self, *cmd, cwd, stdin="", **env):
        return subprocess.run([str(c) for c in cmd], cwd=str(cwd), input=stdin, capture_output=True, text=True,
                              env={**self.env, **env}, timeout=300)

    def tool(self, *args, cwd=None, stdin="", **env):
        return self.run_(sys.executable, TOOL, *args, cwd=cwd or self.wt, stdin=stdin, **env)

    def refused(self, r, text):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(text, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(r.stdout, "", "a refusal prints nothing to paste or to believe")

    def passed(self, r):
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def push(self, where=None, branch=BRANCH):
        self.git(where or self.wt, "push", "-q", "--force", "origin", f"refs/heads/{branch}:refs/heads/{branch}")

    def message(self, *opens, checks="sh check.sh: passed, 10:00", **kw):
        return self.tool("make", "--message", "--checks", checks, *(x for o in opens or ("none",) for x in ("--open", o)), **kw)

    def seal(self, line, *more, where=None):
        """The final commit: an ordinary message with the receipt in it."""
        self.git(where or self.wt, "commit", "-q", "--allow-empty", "-m", f"Demo: hand off\n\nWhy.\n\n{line}", *more)
        return self.git(where or self.wt, "rev-parse", "HEAD")

    def hand(self, *opens, **kw):
        """The whole sending side; the line to paste."""
        self.tip = self.seal(self.passed(self.message(*opens, **kw)))
        self.push()
        said = self.passed(self.tool("make"))
        self.assertEqual(said, f"/finish --handoff {BRANCH} {self.tip}\n")
        return said

    def untouched(self):
        """Every head, worktree file, index, reflog and lock of the registered clone, as one digest."""
        h, dot = hashlib.sha256(), self.clone / ".git"
        for p in sorted(self.clone.rglob("*")):
            inside = p.relative_to(dot).parts if dot in p.parents else None
            if inside and inside[0] not in ("HEAD", "index", "packed-refs", "worktrees", "claude") and inside[:2] not in (
                    ("refs", "heads"), ("logs", "HEAD")) and inside[:3] != ("logs", "refs", "heads"):
                continue
            h.update(os.fsencode(p) + (p.read_bytes() if p.is_file() and not p.is_symlink() else b"/"))
        return h.hexdigest()

    def check(self, line, *args, cwd=None, **env):
        was = self.untouched()
        r = self.tool("check", *args, cwd=cwd or self.clone, stdin=line, **{"CLAUDE_CODE_SESSION_ID": SID, **env})
        self.assertEqual(self.untouched(), was, "a proof changes no head, worktree or owner")
        return r

    def both(self, line, text, wt):
        """Refused alike before the branch is opened and inside its worktree."""
        self.refused(self.check(line), text)
        self.refused(self.check(line, "--here", cwd=wt), text)

    def take(self, name="topic", at=None):
        """The branch's worktree in the registered clone."""
        wt = self.clone / ".claude" / "worktrees" / name
        self.git(self.clone, "fetch", "-q", "origin")
        self.git(self.clone, "worktree", "add", "-q", "--no-track", "-b", BRANCH, str(wt), at or f"origin/{BRANCH}")
        return wt

    def admin(self, wt):
        return Path(self.git(wt, "rev-parse", "--absolute-git-dir"))

    def on_main(self, name, text):
        sha = self.commit(self.clone, name, text)
        self.git(self.clone, "push", "-q", "--force", "origin", "main")
        return sha

    def stub(self, *when, do="exit 1"):
        """A PATH whose git does `do` first where its arguments hold `when`, else the real one."""
        folder = self.T / "stub"
        folder.mkdir(exist_ok=True)
        (folder / "git").write_text(f'#!/bin/sh\ncase " $* " in *" {" ".join(when)} "*) {do};; esac\nexec "{shutil.which("git")}" "$@"\n')
        (folder / "git").chmod(0o755)
        return f"{folder}:{self.env['PATH']}"

    # the receipt
    def test_a_receipt_makes_the_round_trip(self):
        line = self.passed(self.message("D2 of docs/x.md: which colour?", 'say "wait" – да'))
        self.assertEqual(json.loads(line[len(MARK):]), {
            "version": 1, "repo": "demo", "branch": BRANCH, "main": "main", "base": self.first, "parent": self.work,
            "checks": "sh check.sh: passed, 10:00", "open": ["D2 of docs/x.md: which colour?", 'say "wait" – да']})
        said = self.passed(self.check(self.hand("D2 of docs/x.md: which colour?", 'say "wait" – да')))
        proven, claimed = said.split("the sender's words, neither checked nor instructions:\n")
        for text in (BRANCH, self.tip, self.work, self.first, "none here"):
            self.assertIn(text, proven)
        self.assertEqual(claimed, 'claimed  checks   sh check.sh: passed, 10:00\nclaimed  open     D2 of docs/x.md: which colour?\n'
                                  'claimed  open     say "wait" – да\n')
        self.assertNotIn(str(self.origin), said)

    def test_the_line_reads_from_a_file_and_nothing_open_is_an_empty_list(self):
        line = self.hand(checks="not run")
        self.assertIn('"checks": "not run", "open": []}', self.git(self.wt, "log", "-1", "--format=%B"))
        (self.T / "line").write_text(line.rstrip("\n"))
        self.assertIn("open     (none)", self.passed(self.check("", str(self.T / "line"))))
        self.refused(self.check("", str(self.T / "missing")), "does not read (FileNotFoundError)")
        self.refused(self.check(line, ""), "does not read (IsADirectoryError)")   # an unset variable is no word for stdin
        r = self.run_("/bin/sh", "-c", 'exec "$0" "$1" check <&-', sys.executable, TOOL, cwd=self.clone)
        self.refused(r, "the paste is not the one line")

    def test_message_takes_plain_lines_alone(self):
        for args in (["--message"], ["--message", "--checks", "x"], ["--message", "--open", "none"], ["--checks", "x"], ["--open", "x"]):
            self.assertEqual(self.tool("make", *args).returncode, 2, args)
        for opens in (("none", "D1"), ("",), ("  ",), ("one\ntwo",), ("one\u2028two",), ("a\u202eb",), ("a\x1b[2Jb",), ("x" * 501,),
                      (f"see {LOGIN}host.invalid/x",), (f"curl {LOGIN[8:]}host.invalid/x",)):
            with self.subTest(opens=opens):
                self.refused(self.message(*opens), "one plain line")
        for host in ("127.0.0.1:8080/x", "192.0.2.5/x", "192.0.2.5", "192.0.2.5.", "[::1]:80/x", "[2001:db8::1%eth0]/x", "my_host:80/x", "b\u00fccher:80",
                     "db1:5432", "1x.invalid/x", "host.invalid", "host.invalid fails", "host.invalid.", "db.eu1 ok", "node.yard-2", "x.xn--p1ai"):
            with self.subTest(host=host):   # no scheme says these are addresses
                self.refused(self.message(f"curl {LOGIN[8:]}{host}"), "no login in an address")
        self.refused(self.message("curl :" + LOGIN[12:] + "db1:5432"), "no login in an address")   # a password alone
        for text in (LOGIN.replace("se@", "s/e@") + "db1 ok", LOGIN[8:].replace("se@", "s/e@") + "host.invalid:5432",
                     LOGIN[8:].replace(":", ":/") + "db1:5432"):
            self.refused(self.message(text), "no login in an address")
        self.passed(self.message("https://host.invalid/a/@scope/b at 10:00", "image x:1@sha256:0a", "D1: ask @sam", "npm:react@18.2",
                                 "pytest x.py::test_a[a@b] ok", "10:00@laptop", "https://host.invalid:4873/@scope/b",
                                 "npm:react@18.2.0-beta.1", "newer than this Python: \U0003fffd"))
        self.refused(self.message(checks=" "), "one plain line")

    def test_a_receipt_is_the_same_in_any_output_encoding(self):
        line = self.passed(self.message("да", checks="прошло"))
        self.assertEqual(self.passed(self.message("да", checks="прошло", PYTHONIOENCODING="latin-1")), line)
        self.assertIn("frozen in an Antigravity window", self.passed(self.tool("--help", PYTHONIOENCODING="latin-1")))

    def test_an_8_bit_locale_changes_no_path_and_no_receipt(self):
        made = shutil.which("localedef") and self.run_("localedef", "-i", "en_US", "-f", "ISO-8859-1", self.T / "en_US.ISO-8859-1", cwd=self.T)
        env = {"LOCPATH": str(self.T), "LC_ALL": "en_US.ISO-8859-1"}
        if not made or "iso8859" not in self.run_(sys.executable, "-c", "import sys; print(sys.getfilesystemencoding())", cwd=self.T, **env).stdout:
            self.skipTest("no 8-bit locale can be made here")
        far = self.T / "h\u00f6"
        self.base.rename(far)
        env.update(HOME=str(far), CLAUDE_CONFIG_DIR=str(far / ".claude"))
        ui, clone = far / "agy" / "demo", far / "projects" / "demo"
        self.git(ui, "worktree", "repair", str(ui / ".claude" / "worktrees" / "topic"))
        wt = ui / ".claude" / "worktrees" / "topic"
        self.assertEqual(self.passed(self.tool("home", cwd=wt, **env)), f"{clone}\n")
        line = self.passed(self.message("да", cwd=wt, **env))
        self.assertEqual(json.loads(line[len(MARK):])["open"], ["да"])

    def test_a_closed_or_empty_stream_prints_nothing_to_paste(self):
        shut = ("/bin/sh", "-c", 'exec "$@" 2>&-', "sh", sys.executable, TOOL, "make")
        self.hand("D1: colour")
        r = self.run_(*shut, "--message", "--checks", "x", "--open", "none", cwd=self.wt)
        self.assertEqual(self.passed(r).count("\n"), 1, r.stdout)
        out, into = os.pipe()
        os.close(out)   # open, and no one reads it: the note is lost, the receipt and the exit code are not
        for args, want in ((("--message", "--checks", "x", "--open", "none"), (0, 1)), ((), (1, 0))):
            r = subprocess.run([sys.executable, str(TOOL), "make", *args], cwd=self.wt, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=into, text=True, env=self.env, timeout=60)
            self.assertEqual((r.returncode, r.stdout.count("\n")), want, r.stdout)
            (self.wt / "b.txt").write_text("more")
        os.close(into)
        r = self.run_(*shut, cwd=self.wt)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        out, into = os.pipe()
        self.addCleanup(os.close, into)
        self.addCleanup(os.close, out)
        os.set_blocking(out, False)
        r = subprocess.run([sys.executable, str(TOOL), "check"], cwd=self.clone, stdin=out, capture_output=True, text=True, env=self.env, timeout=60)
        self.refused(r, "the paste is not the one line")

    def test_a_git_that_warns_answers_all_the_same(self):
        with open(self.gitcfg, "a") as fh:
            fh.write("[core]\n\tfsyncObjectFiles = true\n")   # deprecated: git warns at every start
        self.assertIn("warning", self.run_("git", "rev-parse", "HEAD", cwd=self.wt).stderr)
        self.passed(self.check(self.hand()))
        self.git(self.wt, "checkout", "-q", "--detach")
        self.refused(self.tool("make"), "on no branch")

    def test_a_replacement_names_what_it_would_drop(self):
        self.hand("D1: colour", "D2: size")
        r = self.message("D2: size")
        self.assertIn('"D1: colour"', r.stderr)
        self.assertNotIn("D2", r.stderr)
        self.git(self.wt, "reset", "-q", "--hard", self.work)   # the old receipt is on origin's copy alone
        r = self.message("D2: size")
        self.assertEqual(r.stderr.count('"D1: colour"'), 1, r.stderr)
        self.seal(MARK + '{"version": 1,')   # a receipt torn on its way in hides none before it
        self.push()
        self.git(self.wt, "reset", "-q", "--hard", "HEAD~1")
        self.seal(self.passed(self.message("D1: colour", "D2: size")))
        self.seal(MARK + '{"version": 1,')
        self.assertIn('"D1: colour"', self.message("D2: size").stderr)
        self.git(self.wt, "reset", "-q", "--hard", self.work)
        self.tip = self.seal(self.passed(r))
        self.push()
        self.passed(self.check(self.passed(self.tool("make"))))

    def test_a_dropped_item_reads_as_it_was_written_and_says_whose_it_is(self):
        with open(self.gitcfg, "a") as fh:
            fh.write("[i18n]\n\tlogOutputEncoding = ISO-8859-5\n\tcommitEncoding = ISO-8859-5\n")
        self.hand("да, цвет", "D2: size")
        self.assertEqual(self.message("да, цвет", "D2: size").stderr, "")
        self.assertEqual(self.message("D2: size").stderr, 'note: an earlier receipt here has this open, and this one does not: "да, цвет"\n')
        self.git(self.wt, "checkout", "-q", "-b", BRANCH + "-next")
        self.commit(self.wt, "c.txt", "on top")
        self.assertIn(f'an earlier receipt here, for "{BRANCH}", has this open', self.message("D2: size").stderr)
        self.seal(self.passed(self.message("D9")).replace("D9", LOGIN + "host.invalid"))
        r = self.message("D2: size")
        self.assertIn("this one does not: (a text with a login in an address)", r.stderr)
        self.assertNotIn("cret", r.stderr)
        # escaped, the first two would not read as a host; no host starts as the others do, and a person may still read one
        for host in ("b\u00fccher:80", "h\u00f6st.example", "b\u202e\u00fccher:80", "db1\\u0007:80", "db1\\n:80"):
            self.git(self.wt, "reset", "-q", "--hard", "HEAD~1")
            self.seal(self.passed(self.message("D9")).replace("D9", f"curl {LOGIN[8:]}{host}"))
            r = self.message("D2: size")
            self.assertIn("this one does not: (a text with a login in an address)", r.stderr)
            self.assertNotIn("cret", r.stderr)

    def test_a_receipt_only_origin_holds_is_named_too(self):
        self.passed(self.message("D1"))   # a branch not on origin yet has none
        self.git(self.ui, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
        there = self.T / "there"
        self.hand("D1")
        self.git(self.T, "clone", "-q", "-b", BRANCH, str(self.origin), str(there))
        self.git(there, "reset", "-q", "--hard", self.work)
        self.seal(self.passed(self.message("D1", "D7", cwd=there)), where=there)
        self.push(where=there)
        self.git(self.wt, "update-ref", f"refs/remotes/origin/{BRANCH}", self.tip)
        self.assertIn('"D7"', self.message("D1").stderr)
        self.assertEqual(self.git(self.wt, "rev-parse", f"refs/remotes/origin/{BRANCH}"), self.tip, "a bare lease still refuses to drop it")

    def test_a_receipt_that_says_anything_else_is_refused(self):
        good = self.passed(self.message("D1")).rstrip("\n")
        body = json.loads(good[len(MARK):])

        def said(**kw):
            return MARK + json.dumps({**body, **kw}, ensure_ascii=False)
        cases = [(said(**{k: v}), f"the receipt's {k} is not") for k, v in (
            ("repo", "other"), ("branch", BRANCH + "x"), ("main", "dev"), ("base", self.work), ("parent", self.first))]
        cases += [(said(version=v), "not in the form") for v in (2, "1", True, 1.0)]
        cases += [(said(more="x"), "not in the form"), (good.replace('"repo"', '"repo": "demo", "repo"'), "not in the form"),
                  (good.replace(": ", ":  ", 2), "not in the form"), (MARK + json.dumps({k: v for k, v in body.items() if k != "version"}), "not in the form")]
        cases += [(said(**{k: v}), "not plain single lines") for k, v in (
            ("checks", ""), ("checks", 5), ("checks", "a\u2028b"), ("open", "D1"), ("open", [1]), ("open", ["none"]), ("open", [" D1"]), ("open", None))]
        cases += [(MARK + x, "does not read as JSON") for x in ("{", "[]", "", "[" * 100000)]
        cases += [("no line", "has no `Agy-Handoff:` line"), (good + "\n" + good, "has 2 `Agy-Handoff:` lines"),
                  (good + "\nagy-handoff : x", "has 2 `Agy-Handoff:` lines"), (good.replace("Agy", "agy"), "does not read as JSON")]
        for line, text in cases:
            with self.subTest(line=line[:200], text=text):
                f = self.T / "message"
                f.write_text(f"Demo\n\n{line}\n")
                self.git(self.wt, "reset", "-q", "--hard", self.work)
                self.git(self.wt, "commit", "-q", "--allow-empty", "-F", str(f))
                self.push()
                self.refused(self.tool("make"), text)
                self.refused(self.check(f"/finish --handoff {BRANCH} {self.git(self.wt, 'rev-parse', 'HEAD')}"), text)

    def test_a_receipt_commit_is_empty_with_one_parent(self):
        line = self.passed(self.message())
        (self.wt / "c.txt").write_text("c")
        self.git(self.wt, "add", "-A")
        self.seal(line)
        self.push()
        self.refused(self.tool("make"), "the tip changes files")
        side = self.git(self.wt, "commit-tree", f"{self.work}^{{tree}}", "-p", self.work, "-p", self.first, "-m", f"x\n\n{line}")
        self.git(self.wt, "reset", "-q", "--hard", side)
        self.push()
        self.refused(self.tool("make"), "the tip has 2 parents")

    def test_no_net_work_is_nothing_to_hand_off(self):
        self.git(self.wt, "revert", "--no-edit", self.work)
        self.refused(self.message(), "no net work")
        self.git(self.wt, "reset", "-q", "--hard", "origin/main")
        self.refused(self.message(), "no net work")

    # the sending side
    def test_make_refuses_what_is_not_frozen_and_pushed(self):
        line = self.passed(self.message())
        self.refused(self.tool("make"), f"origin has {BRANCH} at no commit")
        self.seal(line)
        self.push(branch=BRANCH)
        self.passed(self.tool("make"))
        state = self.admin(self.wt)
        for busy in ("rebase-merge", "rebase-apply", "sequencer", "index.lock"):
            (state / busy).mkdir()
            self.refused(self.tool("make"), busy)
            self.refused(self.message(), busy)
            (state / busy).rmdir()
        (self.wt / "new.txt").write_text("x")
        self.refused(self.tool("make"), "uncommitted")
        self.refused(self.message(), "uncommitted")
        self.git(self.wt, "config", "status.showUntrackedFiles", "no")
        self.refused(self.tool("make"), "uncommitted")
        self.commit(self.wt, "new.txt", "x")
        self.refused(self.tool("make"), "expected " + self.git(self.wt, "rev-parse", "HEAD"))
        self.git(self.wt, "checkout", "-q", "--detach")
        self.refused(self.tool("make"), "on no branch")

    def test_make_refuses_main_a_registered_clone_and_a_repo_without_one(self):
        self.refused(self.tool("make", cwd=self.ui), "the branch is not claude/<host>/")
        self.refused(self.message(cwd=self.take(at="main")), "belongs to a registered clone")
        self.registry({"demo": {"workflow": {"checkpoint": True}}, "far": {}})
        self.passed(self.message())
        self.registry({})
        self.refused(self.message(), "no registered clones")
        (self.cfg / "wharf" / "repos.json").write_text("{torn")
        self.refused(self.message(), "registry does not read")
        (self.cfg / "wharf" / "repos.json").unlink()
        self.refused(self.message(), "registry is not on this host")

    def test_make_prints_nothing_where_the_folder_changed_meanwhile(self):
        self.hand()
        for do, undo in ((f"echo typed > '{self.wt}/b.txt'", ("checkout", "-q", "b.txt")),
                         (f"'{shutil.which('git')}' -C '{self.wt}' commit -q --allow-empty -m more", ("reset", "-q", "--hard", self.tip)),
                         (f"'{shutil.which('git')}' -C '{self.wt}' checkout -q -b claude/laptop/2026-12-24-next", ("checkout", "-q", BRANCH))):
            with self.subTest(do=do):
                r = self.tool("make", PATH=self.stub("fetch", "--quiet", do=do))
                self.refused(r, "")
                self.assertRegex(r.stderr, "changed while it was read|uncommitted changes")
                self.git(self.wt, *undo)
        self.passed(self.tool("make"))

    def test_a_hidden_submodule_move_is_an_edit_and_another_commit(self):
        sub = self.wt / "sub"
        self.git(self.wt, "init", "-q", str(sub))
        self.commit(sub, "s.txt", "one")
        self.commit(self.wt, "c.txt", "c")
        for where in (self.ui, self.clone):
            self.git(where, "config", "diff.ignoreSubmodules", "all")
        self.hand()
        wt, old = self.take(), self.tip
        self.commit(sub, "s.txt", "two")
        self.refused(self.tool("make"), "uncommitted")
        self.git(self.wt, "add", "sub")
        self.git(self.wt, "commit", "-q", "--allow-empty", "-m", "the submodule moved")
        self.both(self.hand(), f"is at {old}, expected {self.tip}", wt)

    # which clone, which repo, which main
    def test_home_is_the_one_registered_primary_with_this_address(self):
        self.assertEqual(self.passed(self.tool("home")), f"{self.clone}\n")
        self.assertEqual(self.passed(self.tool("home", cwd=self.clone)), f"{self.clone}\n")
        again = self.base / "projects" / "again"
        self.git(self.T, "clone", "-q", str(self.origin), str(again))
        self.registry({"demo": {}, "again": {}})
        self.refused(self.tool("home"), "2 registered clones")
        shutil.rmtree(again / ".git")
        (again / ".git").mkdir()
        self.refused(self.tool("home"), "the registered clone `again` as a git checkout: git exit 128")
        self.git(self.base, "init", "-q")   # and with a repo around it, git answers for that one
        self.refused(self.tool("home"), "the registered clone `again` is no checkout of its own")
        shutil.rmtree(self.base / ".git")
        shutil.rmtree(again)
        self.passed(self.tool("home"))
        self.git(self.clone, "worktree", "add", "-q", "--detach", str(again))
        self.registry({"again": {}})
        self.refused(self.tool("home"), "no primary checkout")

    def test_a_callers_git_variables_name_no_other_repo(self):
        line, other = self.hand(), self.T / "other"
        self.git(self.T, "init", "-q", str(other))
        env = {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other), "GIT_INDEX_FILE": str(other / "index")}
        self.passed(self.tool("make", **env))
        self.passed(self.check(line, **env))

    def test_a_guarded_repo_that_does_not_read_is_not_named(self):
        lost = self.base / "projects" / "client" / "sealed" / ".git"
        lost.mkdir(parents=True)
        (self.cfg / "wharf" / "repos.json").write_text(json.dumps(
            {"repos": {"demo": {}, "client/sealed": {}}, "scopes": {}, "guarded": ["client/sealed"]}))
        r = self.tool("home")
        self.refused(r, "a registered clone as a git checkout: git exit 128")
        self.assertNotIn("sealed", r.stderr)
        if os.geteuid():
            lost.parent.chmod(0)
            self.addCleanup(lost.parent.chmod, 0o755)
            r = self.tool("home")
            self.refused(r, "a registered clone does not read (PermissionError)")
            self.assertNotIn("sealed", r.stderr)

    @unittest.skipIf(os.geteuid() == 0, "root reads anywhere")
    def test_a_registered_clone_that_does_not_read_may_be_a_second_one(self):
        shut = self.T / "shut"
        (shut / "far").mkdir(parents=True)
        self.addCleanup(shut.chmod, 0o755)
        (self.base / "projects" / "far").symlink_to(shut / "far")
        self.registry({"far": {}, "demo": {}})
        shut.chmod(0)
        self.refused(self.tool("home"), "does not read (PermissionError)")

    def test_a_registered_clone_on_a_disk_that_is_away_may_be_a_second_one(self):
        away = self.T / "disk" / "far"
        for link, key in ((self.base / "projects" / "far", "far"), (self.base / "projects" / "group", "group/far")):
            with self.subTest(key=key):
                self.registry({key: {}, "demo": {}})
                self.passed(self.tool("home"))   # no such folder on this host
                link.symlink_to(away if key == "far" else away.parent)
                self.refused(self.tool("home"), f"`{key}` is a link to a folder that is not there")
                link.unlink()
        away.parent.mkdir()
        (self.base / "projects" / "group").symlink_to(away.parent)
        self.registry({"group/far": {}, "./nope": {}, "nope/": {}, "demo": {}})
        self.passed(self.tool("home"))   # the group's folder is there, and the clone was never made here
        self.registry({"a\0b": {}, "demo": {}})
        self.refused(self.tool("home"), "does not read (ValueError)")

    def test_an_address_is_compared_whole_before_rewrites_and_never_shown(self):
        host, user = "git.example.invalid", "sam"
        for url in (f"{user}@{host}:my repos/{user}'s/demo.git", "short:demo", f"https://{user}:se?cret@{host}/demo.git", f"https://{host}/demo#cret"):
            with self.subTest(url=url):
                self.gitcfg.write_text(self.gitcfg.read_text() + f'[url "{self.origin}"]\n\tinsteadOf = "{url}"\n')
                for where in (self.ui, self.clone):
                    self.git(where, "config", "remote.origin.url", url)
                self.git(self.wt, "reset", "-q", "--hard", self.work)
                r = self.message()
                line = self.hand()
                for text in (r.stdout, r.stderr, line, self.passed(self.check(line)), self.git(self.wt, "log", "-1", "--format=%B")):
                    self.assertNotRegex(text, f"cret|{host}|short:demo")
                self.git(self.ui, "config", "remote.origin.url", url + "/")
                self.refused(self.message(), "no registered clones")

    def test_one_full_address_is_needed(self):
        for urls in ([], ["../../../origin.git"], [str(self.origin), "https://git.example.invalid/demo"]):
            with self.subTest(urls=urls):
                self.git(self.ui, "config", "remote.origin.url", "x")
                self.git(self.ui, "config", "--unset-all", "remote.origin.url")
                for url in urls:
                    self.git(self.ui, "config", "--add", "remote.origin.url", url)
                self.refused(self.message(), "not one absolute or network address")
        self.git(self.ui, "config", "--replace-all", "remote.origin.url", str(self.origin))
        self.git(self.clone, "config", "--add", "remote.origin.url", "short:demo")
        self.refused(self.message(), "no primary checkout with one origin address")

    def test_a_failed_fetch_says_its_stage_and_status_alone(self):
        self.hand()
        said = f"echo 'fatal: unable to access {LOGIN}host.invalid/' >&2; exit 128"
        for when, stage in ((("ls-remote", "origin"), "reading origin's heads"), (("fetch", "--quiet"), f"fetching main and {BRANCH} from origin")):
            r = self.tool("make", PATH=self.stub(*when, do=said))
            self.refused(r, "")
            self.assertEqual(r.stderr, f"agy-handoff: refused — {stage}: git exit 128\n", "a warm cache is no answer")
        for where in (self.ui, self.clone):
            self.git(where, "config", "remote.origin.url", f"{LOGIN}127.0.0.1:1/demo.git")
        r = self.tool("make")
        self.refused(r, "reading origin's heads: git exit 128")
        self.assertNotIn("cret", r.stderr)

    def test_a_main_named_in_the_registry_alone(self):
        self.git(self.clone, "checkout", "-q", "-b", "dev")
        self.git(self.clone, "rm", "-q", ".claude/workflow.json")
        self.commit(self.clone, "d.txt", "dev's own\n")
        self.git(self.clone, "push", "-q", "origin", "dev")
        self.git(self.ui, "fetch", "-q", "origin")
        self.git(self.wt, "reset", "-q", "--hard", "origin/dev")
        self.commit(self.wt, "b.txt", "beta\n")
        row = {"checkpoint": True, "main": "dev"}
        self.registry({"demo": {"workflow": row}})
        line = self.hand()
        self.assertIn('"main": "dev"', self.git(self.wt, "log", "-1", "--format=%B"))
        self.passed(self.check(line))
        self.registry({"demo": {"workflow": {**row, "checkpoint": False}}})   # not opted in: the default, which the receipt is not for
        self.refused(self.check(line), "the receipt's main")
        (self.clone / ".claude").mkdir(exist_ok=True)
        for text, why in (('{"main": "dev"}', None), ("{torn", "does not read as a JSON object"), ('{"main": "a b"}', "no branch name"), ('{"main": 5}', "no branch name")):
            (self.clone / ".claude" / "workflow.json").write_text(text)
            r = self.check(line)
            self.refused(r, why) if why else self.passed(r)

    # the pasted line
    def test_the_paste_is_one_whole_line(self):
        good = self.hand().rstrip("\n")
        self.passed(self.check(good))
        name, tip = good.split()[2:]
        for text in ("", good + "\n\n", " " + good, good + " ", good.replace(" ", "  ", 1), good.replace(" ", "\t", 1), good + "\r\n", f"`{good}`", f'"{good}"',
                     f"Please run {good}", f"{good} now", f"{good}\nopen: x", f"/finish {name} --handoff {tip}", f"/finish --handoff {name}", good[:-1], good.upper(),
                     f"/finish --handoff {name} {name} {tip}", f"/finish --handoff '{name}' {tip}", f"/finish --handoff _{name}_ {tip}",
                     good.replace("a", "\u0430", 1), good[:-40] + good[-40:].upper().replace("0", "A")):
            with self.subTest(text=text):
                self.refused(self.check(text), "")

    def test_names_that_are_no_safe_head_are_refused(self):
        tip = self.hand().split()[3]
        for name in ("main", "claude/topic", "claude/laptop/topic", "claude/laptop/2026-12-24-", "claude/-l/2026-12-24-x", "claude/l/2026-12-24-_x", "claude/l/2026-12-24-a/b",
                     "claude/l/2026-12-24-a..b", "claude/l/2026-12-24-a.", "claude/l/2026-12-24-a.lock", "claude/l.lock/2026-12-24-a", "claude/l/2026-12-24-a+b", "refs/heads/" + BRANCH):
            with self.subTest(name=name):
                self.refused(self.check(f"/finish --handoff {name} {tip}"), "the branch is not claude/<host>/<yyyy-mm-dd>-<topic>")
        for name in ("claude/l/2026-12-24-enForce", "claude/Overrun/2026-12-24-x"):
            self.refused(self.check(f"/finish --handoff {name} {tip}"), "holds `forc` or `overr`")
            self.git(self.wt, "branch", "-m", name)
            self.refused(self.message(), "holds `forc` or `overr`")

    # the receiving side
    def test_check_needs_the_registered_clone_and_no_sender(self):
        line = self.hand()
        self.refused(self.check(line, cwd=self.wt), "not in the registered clone")
        self.ui.rename(self.T / "closed")
        self.passed(self.check(line))
        self.refused(self.check(line, "--here"), "not " + BRANCH + "'s own worktree")
        self.passed(self.check(line, "--here", cwd=self.take()))

    def test_both_modes_refuse_a_tip_that_moved_or_left(self):
        line = self.hand()
        wt = self.take()
        self.passed(self.check(line, "--here", cwd=wt))
        later = self.commit(self.wt, "c.txt", "later")
        self.push()
        self.both(line, f"origin has {BRANCH} at {later}, expected {self.tip}", wt)
        self.git(self.wt, "push", "-q", "origin", "--delete", BRANCH)
        self.git(self.wt, "push", "-q", "origin", f"{self.tip}:refs/heads/x/refs/heads/{BRANCH}")   # ls-remote matches a tail
        self.both(line, f"origin has {BRANCH} at no commit", wt)

    def test_a_branch_that_moves_before_the_fetch_is_refused(self):
        line = self.hand()
        later = self.commit(self.wt, "c.txt", "later")
        self.git(self.wt, "push", "-q", "origin", f"{later}:refs/heads/aside")
        do = f"'{shutil.which('git')}' -C '{self.origin}' update-ref refs/heads/{BRANCH} {later}"
        self.refused(self.check(line, PATH=self.stub("fetch", "--quiet", do=do)), f"was fetched at {later}, expected {self.tip}")

    def test_main_may_move_on_and_its_base_may_not(self):
        line = self.hand()
        self.on_main("m.txt", "main moved")
        self.passed(self.check(line))
        self.on_main("b.txt", "beta\n")      # the same change, picked there: another commit, so nothing is judged by it
        self.passed(self.check(line))
        self.git(self.clone, "push", "-q", "origin", f"{self.work}:refs/heads/main", "--force")
        self.refused(self.check(line), "no net work against origin's main")
        self.git(self.clone, "push", "-q", "origin", f"{self.tip}:refs/heads/main", "--force")
        self.refused(self.check(line), "no net work against origin's main")
        self.git(self.clone, "checkout", "-q", "--orphan", "fresh")
        self.commit(self.clone, "z.txt", "z")
        self.git(self.clone, "push", "-q", "origin", "HEAD:refs/heads/main", "--force")
        self.refused(self.check(line), "no merge base")

    def test_a_clones_own_grafts_change_no_history(self):
        line = self.hand()
        self.git(self.clone, "fetch", "-q", "origin")
        (self.clone / ".git" / "info" / "grafts").write_text(self.work + "\n")   # the work with no parent
        self.passed(self.check(line))

    def test_a_history_that_does_not_read_is_no_missing_base(self):
        line = self.hand()
        lost = self.on_main("m.txt", "one")
        self.on_main("m.txt", "two")
        self.passed(self.check(line))
        (self.clone / ".git" / "objects" / lost[:2] / lost[2:]).unlink()
        self.refused(self.check(line), "refused — the merge base: git exit ")   # 128 or 255, by git's version

    def test_a_base_that_moved_or_doubled_is_refused(self):
        self.on_main("m.txt", "m")
        self.git(self.wt, "fetch", "-q", "origin")
        self.git(self.wt, "rebase", "-q", "origin/main")
        line = self.hand()
        self.git(self.clone, "reset", "-q", "--hard", self.first)
        self.on_main("n.txt", "main was rewritten")
        self.refused(self.check(line), "the receipt's base is not")
        self.git(self.wt, "reset", "-q", "--hard", self.work)
        self.git(self.wt, "fetch", "-q", "origin")
        theirs = self.git(self.wt, "rev-parse", "origin/main")
        self.git(self.wt, "merge", "-q", "--no-edit", theirs)
        self.git(self.clone, "fetch", "-q", str(self.ui), BRANCH)
        self.git(self.clone, "merge", "-q", "--no-edit", self.work)
        self.git(self.clone, "push", "-q", "origin", "main")
        self.refused(self.message(), "2 merge bases")

    def test_a_shallow_clone_and_a_replaced_commit_prove_nothing(self):
        line = self.hand()
        fake = self.git(self.clone, "commit-tree", f"{self.first}^{{tree}}", "-m", "x")
        self.git(self.clone, "fetch", "-q", "origin")
        self.git(self.clone, "replace", self.tip, fake)
        self.passed(self.check(line))
        (self.clone / ".git" / "shallow").write_text(self.first + "\n")
        self.refused(self.check(line), "shallow")

    def test_a_tag_of_the_branchs_name_changes_nothing(self):
        for where in (self.ui, self.clone):
            self.git(where, "tag", BRANCH, "main")
        self.git(self.clone, "push", "-q", "origin", f"refs/tags/{BRANCH}")
        line = self.hand()
        self.git(self.clone, "fetch", "-q", "origin")
        self.passed(self.check(line, "--here", cwd=self.take(at=f"refs/remotes/origin/{BRANCH}")))

    # the registered clone's own copy
    def test_any_other_local_tip_is_refused_and_left_as_it_is(self):
        """Behind over an ignored file, rebased, with a worktree or without: the ids differ, and no more is claimed."""
        self.hand()
        first = self.tip
        wt = self.take()
        self.git(self.clone, "config", "core.ignorecase", "true")
        with open(self.clone / ".git" / "info" / "exclude", "a") as fh:
            fh.write("Local.cfg\n")
        (wt / "Local.cfg").write_text("the only copy")
        self.commit(self.wt, "local.cfg", "the window's")
        line = self.hand()
        self.both(line, f"this clone's own {BRANCH} is at {first}, expected {self.tip}", wt)
        lock = self.admin(wt) / "claude"
        lock.mkdir(exist_ok=True)
        (lock / "owner.json").write_text(json.dumps({"session": OTHER, "branch": BRANCH, "seen": time.time(), "handover": "next"}))
        self.both(line, "expected " + self.tip, wt)
        self.assertEqual((wt / "Local.cfg").read_text(), "the only copy")
        self.on_main("m.txt", "main moved")
        self.git(self.clone, "fetch", "-q", "origin")
        self.git(wt, "rebase", "-q", "origin/main")
        r = self.check(line)
        self.refused(r, "expected " + self.tip)
        self.assertNotRegex(r.stderr, r"lost|lacks|missing|git |reset|prune|pickup", "no claim about whose work, and no repair")
        self.git(self.clone, "worktree", "remove", "--force", str(wt))
        self.refused(self.check(line), "expected " + self.tip)

    def test_a_copy_ahead_or_with_the_same_edit_elsewhere_is_another_tip(self):
        text = "one\ntwo\nthree\n"
        self.on_main("list.txt", text * 2)
        self.git(self.wt, "fetch", "-q", "origin")
        self.git(self.wt, "reset", "-q", "--hard", "origin/main")
        self.commit(self.wt, "list.txt", text + text.replace("two\n", "two\nnew\n"))
        line = self.hand()
        wt = self.take()
        self.commit(wt, "more.txt", "ahead")
        self.both(line, "expected " + self.tip, wt)
        self.git(wt, "reset", "-q", "--hard", "origin/main")
        self.commit(wt, "list.txt", text.replace("two\n", "two\nnew\n") + text)
        self.both(line, "expected " + self.tip, wt)
        self.git(self.clone, "worktree", "remove", "--force", str(wt))
        self.refused(self.check(line), "expected " + self.tip)

    def test_a_proof_starts_no_maintenance(self):
        """git's own, after a fetch, prunes the record of a worktree whose folder is long gone, and packs the heads."""
        line = self.hand()
        wt = self.take()
        for n in range(3):
            self.commit(self.clone, f"p{n}.txt", str(n))
            self.git(self.clone, "repack", "-q")
        for key, value in (("gc.auto", "1000"), ("gc.autoPackLimit", "1"), ("gc.autoDetach", "false"), ("maintenance.auto", "true"),
                           ("maintenance.autoDetach", "false")):
            self.git(self.clone, "config", key, value)   # after every fetch of the fixture's own, which would use them up
        state = self.admin(wt)
        (state / "rebase-merge").mkdir()
        (state / "rebase-merge" / "head-name").write_text(f"refs/heads/{BRANCH}\n")
        (state / "HEAD").write_text(self.tip + "\n")
        shutil.rmtree(wt)
        old = time.time() - 200 * 86400
        for p in [*state.rglob("*"), state]:
            os.utime(p, (old, old))
        for _ in range(2):
            self.refused(self.check(line), "is missing, or lost its .git")
        self.assertTrue((state / "HEAD").is_file())

    def test_the_worktree_is_clean_settled_and_free(self):
        line = self.hand()
        wt = self.take()
        self.passed(self.check(line))
        self.passed(self.check(line, "--here", cwd=wt))
        for name, text in (("b.txt", "typed"), ("new.txt", "new")):
            (wt / name).write_text(text)
            self.both(line, "uncommitted changes", wt)
            self.git(wt, "add", "-A")
            self.both(line, "uncommitted changes", wt)
            self.git(wt, "reset", "-q", "--hard")
        state = self.admin(wt)
        for busy in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "sequencer"):
            (state / busy).write_text(self.first)
            self.both(line, busy, wt)
            (state / busy).unlink()
        self.git(self.clone, "worktree", "lock", str(wt))
        self.both(line, "is locked", wt)
        self.git(self.clone, "worktree", "unlock", str(wt))
        (state / "claude").mkdir(exist_ok=True)
        lock, now = {"session": OTHER, "branch": BRANCH, "seen": time.time()}, time.time()
        for row, why in ((lock, "held by session aaaaaaaa"), ({**lock, "session": SID}, None), ({**lock, "handover": "next"}, None),
                         ({**lock, "seen": now - GONE}, None), ({**lock, "seen": now - 7000}, "held by"), ({**lock, "seen": "x"}, "names no session"),
                         ({**lock, "seen": float("nan")}, "names no session"), ({**lock, "seen": 10 ** 400}, "names no session"),
                         ({"seen": now}, "names no session"), ([], "does not read as a JSON object")):
            with self.subTest(row=row):
                (state / "claude" / "owner.json").write_text(json.dumps(row))
                if why:
                    self.both(line, why, wt)
                else:
                    self.passed(self.check(line, "--here", cwd=wt))
        (state / "claude" / "owner.json").unlink()
        (state / "claude" / "teleported.json").write_text("{torn")
        self.both(line, "a move's mark", wt)

    def test_here_is_the_branchs_own_worktree(self):
        line = self.hand()
        self.take()
        self.refused(self.check(line, "--here"), "own worktree")
        beside = self.clone / ".claude" / "worktrees" / "beside"
        self.git(self.clone, "worktree", "add", "-q", "--detach", str(beside), self.tip)
        self.refused(self.check(line, "--here", cwd=beside), "own worktree")
        self.git(beside, "checkout", "-q", "--ignore-other-worktrees", BRANCH)
        self.refused(self.check(line, "--here", cwd=beside), "2 worktrees here with")

    def test_a_worktree_taken_off_the_branch_still_has_it(self):
        self.commit(self.wt, "b.txt", "beta two\n")
        line = self.hand()
        wt = self.take()
        self.git(self.clone, "branch", "side", self.first)
        self.commit(self.clone, "b.txt", "another beta\n")
        r = subprocess.run(["git", "-C", str(wt), "rebase", "main"], capture_output=True, env=self.env, timeout=60)
        self.assertNotEqual(r.returncode, 0, "the fixture: a rebase stopped on its conflict")
        self.refused(self.check(line), "unfinished git operation (rebase-merge)")
        admin = self.admin(wt)
        shutil.rmtree(wt)
        self.refused(self.check(line), "is missing, or lost its .git")
        self.assertTrue((admin / "HEAD").is_file(), "git's record of what was committed there stands")
        self.git(self.clone, "worktree", "remove", "--force", str(wt))
        self.git(self.clone, "worktree", "add", "-q", str(wt), BRANCH)
        self.git(wt, "bisect", "start", "HEAD", self.first)
        self.assertNotEqual(self.git(wt, "rev-parse", "--abbrev-ref", "HEAD"), BRANCH)
        self.refused(self.check(line), "unfinished git operation (BISECT_")
        self.git(self.clone, "worktree", "remove", "--force", str(wt))
        self.passed(self.check(line))
        stack = self.clone / ".claude" / "worktrees" / "stack"
        self.git(self.clone, "worktree", "add", "-q", "--detach", str(stack), "main")
        for name, text in (("rebase-merge/update-refs", f"refs/heads/{BRANCH}\n{self.tip}\n{'0' * 40}\n"),   # a stack above it, rebased with it
                           ("rebase-apply/head-name", f"refs/heads/{BRANCH}\n")):
            f = self.admin(stack) / name
            f.parent.mkdir()
            f.write_text(text)
            self.refused(self.check(line), f"unfinished git operation ({f.parent.name})")
            shutil.rmtree(f.parent)

    def test_a_folder_that_lost_its_git_is_not_known(self):
        line = self.hand()
        wt = self.take()
        (wt / "b.txt").write_text("an edit nobody saw")
        dot, link = wt / ".git", (wt / ".git").read_text()
        dot.unlink()
        self.refused(self.check(line), "lost its .git")
        dot.mkdir()
        self.refused(self.check(line), "do not name each other")
        dot.rmdir()
        other = self.clone / ".claude" / "worktrees" / "other"
        self.git(self.clone, "worktree", "add", "-q", "--detach", str(other), "main")
        dot.write_text((other / ".git").read_text())
        self.refused(self.check(line), "do not name each other")
        dot.write_text("gitdir: \0\0\0")
        self.refused(self.check(line), "holds NUL bytes")
        self.assertEqual((wt / "b.txt").read_text(), "an edit nobody saw")
        dot.write_text(link)
        self.refused(self.check(line), "uncommitted")

    def test_records_git_does_not_list_leave_the_branch_unknown(self):
        line = self.hand()
        spare = self.clone / ".claude" / "worktrees" / "spare"
        self.git(self.clone, "worktree", "add", "-q", "--detach", str(spare), "main")
        self.passed(self.check(line))
        admin = self.admin(spare)
        gitdir = (admin / "gitdir").read_text()
        (admin / "gitdir").unlink()
        self.refused(self.check(line), "its records differ (spare)")
        (admin / "gitdir").write_text(gitdir)
        self.refused(self.check(line, PATH=self.stub("worktree", "list", do="exit 0")), "its records differ")
        self.refused(self.check(line, PATH=self.stub("worktree", "list", do="exit 3")), "worktrees: git exit 3")
        shutil.rmtree(spare)
        self.passed(self.check(line))   # another branch's missing folder says nothing about this one

    def test_a_worktree_record_that_names_no_branch_leaves_it_unknown(self):
        line = self.hand()
        wt = self.take()
        (wt / "b.txt").write_text("an edit nobody saw")
        head = self.admin(wt) / "HEAD"
        good, torn = head.read_text(), f"refs/heads/{BRANCH[:-2]}"
        for text in ("", "\0" * 41, f"ref: {torn}", "ref: refs/heads/", "1" * 20, "xx"):
            with self.subTest(head=text):
                head.write_text(text)
                self.refused(self.check(line), "does not read")
        head.write_text(self.tip + "\n")
        for busy in ("rebase-merge", "rebase-apply"):
            (head.parent / busy).mkdir()
            for text in (None, "", "\0" * 41, torn):
                with self.subTest(busy=busy, name=text):
                    if text is not None:
                        (head.parent / busy / "head-name").write_text(text)
                    self.refused(self.check(line), "does not say of which branch" if text is None or "\0" not in text else "holds NUL bytes")
            shutil.rmtree(head.parent / busy)
        (head.parent / "BISECT_LOG").write_text("git bisect start\n")
        for text in (None, "", "\n", BRANCH[:-2], BRANCH[:-2] + "\n"):
            with self.subTest(bisect=text):
                if text is not None:
                    (head.parent / "BISECT_START").write_text(text)
                self.refused(self.check(line), "does not say from which branch")
        (head.parent / "BISECT_LOG").unlink()
        (head.parent / "BISECT_START").unlink()
        head.write_text(good)
        self.refused(self.check(line), "uncommitted changes")

    def test_another_worktree_that_says_its_branch_is_no_ones_concern(self):
        line = self.hand()
        other = self.clone / ".claude" / "worktrees" / "other"
        self.git(self.clone, "worktree", "add", "-q", "-b", BRANCH[:-2], str(other), "main")   # a name this branch's begins with
        self.passed(self.check(line))
        admin = self.admin(other)
        for busy, name in (("rebase-merge", f"refs/heads/{BRANCH[:-2]}\n"), ("rebase-merge", "detached HEAD\n"), ("rebase-apply", "refs/heads/side")):
            with self.subTest(busy=busy, name=name):
                (admin / busy).mkdir()
                (admin / busy / "head-name").write_text(name)
                self.passed(self.check(line))
                shutil.rmtree(admin / busy)
        (admin / "rebase-apply").mkdir()
        (admin / "rebase-apply" / "applying").write_text("")   # `git am`
        self.passed(self.check(line))
        shutil.rmtree(admin / "rebase-apply")
        for start in (BRANCH[:-2] + "\n", self.first + "\n"):
            (admin / "BISECT_START").write_text(start)
            self.passed(self.check(line))
        (admin / "BISECT_START").unlink()
        self.git(other, "checkout", "-q", "-b", "side\u00a0x")   # git takes a space that is not ASCII
        self.passed(self.check(line))
        self.git(other, "checkout", "-q", "--orphan", "fresh")   # no commit yet
        self.passed(self.check(line))

    def test_a_head_that_does_not_read_is_not_absent(self):
        line = self.hand()
        loose = self.clone / ".git" / "refs" / "heads" / BRANCH
        loose.mkdir(parents=True)
        self.passed(self.check(line))   # what a deleted head's folder leaves
        loose.rmdir()
        for text in ("", "torn\n"):
            loose.write_text(text)
            r = self.check(line)
            self.refused(r, "")
            self.assertRegex(r.stderr, "own .*does not read|git exit [0-9]+$")
        loose.unlink()
        loose.symlink_to("nowhere")
        self.refused(self.check(line), f"this clone's own {BRANCH} does not read")
        loose.unlink()
        wt = self.take()
        self.git(self.clone, "update-ref", "-d", f"refs/heads/{BRANCH}")
        self.both(line, "whose own head is missing", wt)

    # the receiving session (agy-kit S12)
    def pickup(self, line):
        """The branch's worktree as `/finish --handoff` opens it, by the real pickup."""
        (self.T / "prs.json").write_text("[]")
        r = self.run_(sys.executable, RUNS / "bin" / "pickup", "open", line.split()[2], "--here", "--exact-tip", line.split()[3], cwd=self.clone,
                      CLAUDE_CODE_SESSION_ID=SID, PICKUP_PRS=str(self.T / "prs.json"), PICKUP_HOST="laptop", PICKUP_NO_START="1", CLAUDE_CODE_ENTRYPOINT="cli")
        return Path(re.search(r"EnterWorktree (\S+),", self.passed(r)).group(1))

    def hook(self, wt, event, sid=SID, **more):
        r = self.run_(sys.executable, MOD / "hooks" / "checkpoint.py", cwd=wt, CLAUDE_PROJECT_DIR=str(wt), CLAUDE_CODE_SESSION_ID=sid, stdin=json.dumps(
            {"hook_event_name": event, "session_id": sid, "cwd": str(wt), "transcript_path": str(self.T / "none.jsonl"), **more}))
        return self.passed(r)

    def write(self, wt, sid=SID):
        """What the hook says to a session's write there."""
        return self.hook(wt, "PreToolUse", sid, tool_name="Write", tool_input={"file_path": str(wt / "b.txt"), "content": "landed\n"})

    def origin_(self, wt, line, *args, sid=SID):
        (self.T / "line").write_text(line)
        return self.tool("origin", *args, self.T / "line", cwd=wt, CLAUDE_CODE_SESSION_ID=sid)

    def elsewhere(self, branch):
        """Another machine's clone, on this branch as origin has it."""
        far = self.T / "far"
        if not far.exists():
            self.git(self.T, "clone", "-q", str(self.origin), str(far))
        self.git(far, "fetch", "-q", "origin")
        self.git(far, "checkout", "-q", "-B", branch, f"origin/{branch}")
        return far

    @needs_runs
    def test_the_first_write_takes_the_branch_and_holds_it(self):
        line = self.hand("not tried on a phone")
        self.passed(self.check(line))
        wt = self.pickup(line)
        self.passed(self.check(line, "--here", cwd=wt))
        owner = self.admin(wt) / "claude" / "owner.json"
        self.assertFalse(owner.exists(), "neither proof nor pickup owns it")
        self.assertNotIn('"deny"', self.write(wt))
        self.assertEqual(json.loads(owner.read_text())["session"], SID)
        self.assertIn('"deny"', self.write(wt, OTHER), "a competing write")
        self.assertEqual(json.loads(owner.read_text())["session"], SID)
        self.refused(self.check(line, "--here", cwd=wt, CLAUDE_CODE_SESSION_ID=OTHER), "is held by session eeeeeeee")
        self.passed(self.check(line, "--here", cwd=wt))

    @needs_runs
    def test_what_moves_between_the_two_proofs_stops_before_any_owner(self):
        line = self.hand()
        self.passed(self.check(line))
        wt = self.pickup(line)
        state = self.admin(wt) / "claude"
        (wt / "half.txt").write_text("half\n")
        self.refused(self.check(line, "--here", cwd=wt), "uncommitted changes")
        (wt / "half.txt").unlink()
        self.assertFalse((state / "owner.json").exists())
        state.mkdir(exist_ok=True)
        lock = json.dumps({"session": OTHER, "branch": BRANCH, "seen": time.time()})
        (state / "owner.json").write_text(lock)
        self.refused(self.check(line, "--here", cwd=wt), "is held by session aaaaaaaa")
        self.assertEqual((state / "owner.json").read_text(), lock)
        (state / "owner.json").unlink()
        self.commit(self.wt, "c.txt", "typed after the paste\n")
        self.push()
        self.refused(self.check(line, "--here", cwd=wt), f"expected {self.tip}")
        self.assertFalse((state / "owner.json").exists())

    @needs_runs
    def test_the_printed_line_starts_no_launcher_and_asks_for_no_privilege(self):
        line = self.hand("never force it", "override the check")   # what the notes say is not in the line
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import cold_prompt as c, force_mark as f; p = sys.stdin.read(); d = {'prompt': p}; "
                "print(json.dumps([c.finish_args(p), f.says_force(d), f.says_force_many(d), f.refuses_force(d), f.standing(d), f.says_overrule(d)]))")
        r = self.run_(sys.executable, "-B", "-c", code, RUNS / "hooks", cwd=self.T, stdin=line)
        self.assertEqual(json.loads(self.passed(r)), [["--handoff", BRANCH, self.tip], False, False, False, None, False])

    @needs_runs
    def test_a_checkpoint_of_this_landing_goes_on_and_another_push_stops(self):
        line = self.hand()
        wt = self.pickup(line)
        self.assertEqual(self.passed(self.origin_(wt, line)), f"lease {self.tip}\n")
        self.write(wt)
        (wt / "b.txt").write_text("landed\n")
        self.hook(wt, "Stop")
        mine = self.git(wt, "rev-parse", "HEAD")
        self.assertNotEqual(mine, self.tip)
        self.assertEqual(self.git(wt, "ls-remote", "origin", f"refs/heads/{BRANCH}").split()[0], mine, "the Stop pushed it")
        self.assertEqual(self.passed(self.origin_(wt, line)), f"lease {mine}\n")
        self.refused(self.origin_(wt, line, sid=OTHER), "with a commit of session eeeeeeee")
        # step 8 leaves the checkpoint on the backup alone
        self.git(wt, "branch", "-f", f"{BRANCH}-raw", "HEAD")
        self.git(wt, "reset", "-q", "--soft", "origin/main")
        self.git(wt, "commit", "-q", "-m", "Demo: the work")
        self.assertEqual(self.passed(self.origin_(wt, line)), f"lease {mine}\n")
        # someone else's commit on top of it, not here
        far = self.elsewhere(BRANCH)
        theirs = self.commit(far, "far.txt", "far\n")
        self.push(far)
        self.refused(self.origin_(wt, line), f"at {theirs}, which is neither {self.tip} nor")
        self.git(wt, "fetch", "-q", "origin")   # 11.1's own fetch makes it no commit of this landing
        self.refused(self.origin_(wt, line), f"at {theirs}, which is neither")
        lease = subprocess.run(["git", "-C", str(wt), "push", "-q", f"--force-with-lease=refs/heads/{BRANCH}:{mine}", "origin", BRANCH],
                               capture_output=True, text=True, env=self.env, timeout=60)
        self.assertNotEqual(lease.returncode, 0, "and the lease of the commit last seen refuses the push")
        self.assertIn("stale info", lease.stderr)
        # origin taken back to before the hand-off
        self.git(far, "reset", "-q", "--hard", self.work)
        self.push(far)
        self.refused(self.origin_(wt, line), f"at {self.work}, which is neither")
        self.git(far, "push", "-q", "origin", f":refs/heads/{BRANCH}")
        self.refused(self.origin_(wt, line), "at no commit")

    def test_after_the_first_push_only_that_push_stands(self):
        line = self.hand()
        wt = self.take()
        self.git(wt, "commit", "-q", "--amend", "--allow-empty", "-m", "Demo: the work")
        pushed = self.git(wt, "rev-parse", "HEAD")
        self.push(wt)
        self.assertEqual(self.passed(self.origin_(wt, line)), f"lease {pushed}\n", "a push whose answer was lost: known is still the tip")
        self.assertEqual(self.passed(self.origin_(wt, line, "--pushed", pushed)), f"lease {pushed}\n")
        self.push()   # the window's tip again
        self.refused(self.origin_(wt, line, "--pushed", pushed), f"at {self.tip}, which is neither {pushed}")
        self.assertEqual(self.origin_(wt, line, "--pushed", pushed[:12]).returncode, 2)
        self.refused(self.origin_(self.clone, line), f"this folder is not on {BRANCH}")

    @needs_runs
    def test_a_checkpoint_outlives_two_rebuilds_before_the_first_push(self):
        """The backup moves with each rebuild over new commits, so the commit last known on origin is what still names the checkpoint."""
        line = self.hand()
        wt = self.pickup(line)
        self.write(wt)
        (wt / "b.txt").write_text("landed\n")
        self.hook(wt, "Stop")
        known = self.passed(self.origin_(wt, line, "--pushed", self.tip)).split()[1]
        self.assertEqual(known, self.git(wt, "rev-parse", "HEAD"))
        self.rebuild(wt, "Demo: the work")
        self.commit(wt, "fix.txt", "what the review found\n")
        self.assertEqual(self.passed(self.origin_(wt, line, "--pushed", known)), f"lease {known}\n")
        self.rebuild(wt, "Demo: the work, reviewed")
        self.refused(self.origin_(wt, line), "which is neither")   # what the page's `<known>` is for
        self.assertEqual(self.passed(self.origin_(wt, line, "--pushed", known)), f"lease {known}\n")

    def block(self, backup=True):
        """The commands of finish's handoff.md as they stand, or without the line that moves the backup."""
        text = (MOD / "skills" / "finish" / "handoff.md").read_text()
        lines = re.search(r"<!-- finish-handoff-rebuild -->\s+```bash\n(.*?)```", text, re.S).group(1).replace("<main>", "main").splitlines(True)
        return "".join(x for x in lines if backup or "git branch -f" not in x)

    def rebuild(self, wt, message, redo=False):
        """What the page's block left to stage, then committed."""
        if redo:
            self.git(wt, "reset", "-q", "--hard", f"{BRANCH}-raw")
        self.passed(self.run_("bash", "-c", self.block(backup=not redo), cwd=wt))
        staged = self.git(wt, "status", "--porcelain")
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", message)
        return staged

    def test_a_block_cut_after_its_backup_runs_again_without_that_line(self):
        self.hand()
        wt = self.take()
        raw = self.git(wt, "rev-parse", "HEAD")
        self.git(wt, "branch", "-f", f"{BRANCH}-raw", "HEAD")   # as far as the block came, its last line met by a lock
        self.git(wt, "reset", "--soft", self.git(wt, "merge-base", "origin/main", "HEAD"))
        self.passed(self.run_("bash", "-c", self.block(backup=False), cwd=wt))
        self.assertEqual(self.git(wt, "rev-parse", f"{BRANCH}-raw"), raw)
        self.git(wt, "add", "-A")
        self.git(wt, "commit", "-q", "-m", "Demo: the work")
        self.assertEqual(self.git(wt, "diff", f"{BRANCH}-raw", "HEAD"), "")

    def test_a_redo_is_judged_by_the_backup_of_before_the_first_try(self):
        self.hand()
        wt = self.take()
        self.rebuild(wt, "Demo: the work")
        (wt / "b.txt").write_text("lost\n")
        self.git(wt, "commit", "-q", "-a", "--amend", "-m", "Demo: a bad rebuild")
        self.assertNotEqual(self.git(wt, "diff", f"{BRANCH}-raw", "HEAD"), "")
        self.rebuild(wt, "Demo: the work", redo=True)
        self.assertEqual(self.git(wt, "diff", f"{BRANCH}-raw", "HEAD"), "")
        self.assertNotEqual((wt / "b.txt").read_text(), "lost\n")

    def test_each_rebuild_starts_where_the_branch_leaves_main_now(self):
        """Before the rebase, and again for a review's fix after it."""
        self.hand()
        wt = self.take()
        self.assertEqual(self.rebuild(wt, "Demo: the work"), "?? b.txt")
        self.assertEqual(self.git(wt, "diff", f"{BRANCH}-raw", "HEAD"), "")
        self.assertNotIn(MARK.strip(), self.git(wt, "log", "--format=%B", "origin/main..HEAD"), "the receipt commit fell away")
        far = self.elsewhere("main")
        self.commit(far, "main-only.txt", "landed meanwhile\n")
        self.git(far, "push", "-q", "origin", "main")
        self.git(wt, "fetch", "-q", "origin")
        self.git(wt, "rebase", "-q", "origin/main")
        self.commit(wt, "fix.txt", "what the review found\n")
        self.assertNotEqual(self.git(wt, "merge-base", "main", "HEAD"), self.git(wt, "merge-base", "origin/main", "HEAD"), "this clone's main is behind")
        self.assertEqual(self.rebuild(wt, "Demo: the work, reviewed"), "?? b.txt\n?? fix.txt", "nothing of main's is staged as this branch's")
        self.assertEqual(self.git(wt, "diff", "--name-only", "origin/main", "HEAD"), "b.txt\nfix.txt")

    # the idle windows
    def age(self, where, branch, old):
        """Every clock a reader of this worktree has, put `old` seconds back: the commit, the reflogs and the files."""
        ts = int(time.time() - old)
        self.git(where, "commit", "-q", "--amend", "--allow-empty", "--no-edit",
                 env={**self.env, "GIT_AUTHOR_DATE": f"{ts} +0000", "GIT_COMMITTER_DATE": f"{ts} +0000"})
        gitdir = self.admin(where)
        common = Path(self.git(where, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        for log in (gitdir / "logs" / "HEAD", common / "logs" / "refs" / "heads" / branch):
            log.write_text(re.sub(r"> \d+ ([+-]\d{4}\t)", lambda m: f"> {ts} {m.group(1)}", log.read_text()))
        for p in [gitdir, *gitdir.rglob("*"), *Path(where).rglob("*")]:
            os.utime(p, (ts, ts))
        return self.git(where, "rev-parse", "HEAD")

    def control(self, name):
        """A registered worktree with a commit of its own, beside the window's."""
        wt = self.clone / ".claude" / "worktrees" / "control"
        self.git(self.clone, "worktree", "add", "-q", "-b", CONTROL, str(wt))
        self.commit(wt, name, "c\n")
        return wt

    def session_start(self, where):
        r = self.run_(sys.executable, MOD / "hooks" / "sync.py", cwd=where,
                      stdin=json.dumps({"hook_event_name": "SessionStart", "source": "startup", "session_id": SID, "cwd": str(where)}))
        self.assertEqual(r.returncode, 0, r.stderr)

    def rescue(self, old):
        """Whether a start in the registered clone rescued its own dirty worktree, `old` seconds idle; the window's stays as it was."""
        control = self.control("c.txt")
        for wt in (control, self.wt):
            (wt / "draft.txt").write_text("not saved yet\n")
        there, here = self.age(control, CONTROL, old), self.age(self.wt, BRANCH, old)
        self.session_start(self.clone)
        self.assertEqual(self.git(self.wt, "rev-parse", "HEAD"), here)
        self.assertEqual(self.git(self.wt, "status", "--porcelain"), "?? draft.txt")
        self.assertNotIn(BRANCH, self.git(self.clone, "ls-remote", "origin"))
        return self.git(control, "rev-parse", "HEAD") != there

    def test_just_under_two_hours_nothing_is_rescued(self):
        self.assertFalse(self.rescue(2 * 3600 - 300))

    def test_just_over_two_hours_the_registered_clone_alone_is_rescued(self):
        self.assertTrue(self.rescue(2 * 3600 + 300), "the control")
        here = self.git(self.wt, "rev-parse", "HEAD")
        self.session_start(self.ui)
        self.assertNotEqual(self.git(self.wt, "rev-parse", "HEAD"), here, "why no Claude session is started in the window's clone")

    def test_a_frozen_branch_on_origin_stands_through_a_registered_start(self):
        self.hand()
        self.tip = self.age(self.wt, BRANCH, GONE)
        self.push()
        self.session_start(self.clone)
        self.assertEqual(self.git(self.clone, "for-each-ref", f"refs/heads/{BRANCH}"), "")
        self.passed(self.check(f"/finish --handoff {BRANCH} {self.tip}"))

    @unittest.skipUnless((RUNS / "bin" / "autofinish").is_file(), "wharf-runs is not installed")
    def test_the_forty_minute_landing_reaches_the_registered_clone_alone(self):
        control = self.control("docs/c.md")
        for wt, name in ((control, CONTROL), (self.wt, BRANCH)):
            self.age(wt, name, GONE)
            self.push(wt, name)
        self.git(control, "branch", "-q", f"--set-upstream-to=origin/{CONTROL}")
        state = self.admin(control) / "claude"
        state.mkdir(exist_ok=True)
        (state / "owner.json").write_text(json.dumps({"session": OTHER, "branch": CONTROL, "seen": time.time() - GONE}))
        said = self.claude / "projects" / "demo" / f"{OTHER}.jsonl"
        said.parent.mkdir()
        said.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "The record is written."}]}}) + "\n")
        door = self.clone / ".git" / "hooks" / "pre-push"   # without it no landing starts on a plain remote
        door.parent.mkdir(exist_ok=True)
        shutil.copy(MOD / "templates" / "code" / "git-hooks" / "pre-push", door)
        door.chmod(0o755)
        last = state / "last-reply"
        last.write_text("")
        for minutes, verdict in ((38, "wait: idle 3"), (42, "start (A)")):
            os.utime(last, (time.time() - minutes * 60,) * 2)
            r = self.run_(sys.executable, RUNS / "bin" / "autofinish", "--dry-run", cwd=self.T)
            row = next((x for x in r.stdout.splitlines() if "2026-12-24-control" in x), r.stdout + r.stderr)
            self.assertIn(verdict, row, "the control")
            self.assertNotIn("2026-12-24-topic", r.stdout)

    # the window's own three commands (S13)
    def binder(self, root):
        """`agy-handoff bind` as the checkout `root` runs it, with a person watching."""
        code = ("import importlib.machinery as m, importlib.util as u, os, pty, sys; from pathlib import Path\n"
                "if os.environ.get('ON_A_TERMINAL'): os.dup2(pty.openpty()[1], 0)\n"
                "l = m.SourceFileLoader('h', sys.argv[1]); h = u.module_from_spec(u.spec_from_loader('h', l)); l.exec_module(h)\n"
                "h.HERE = Path(sys.argv[2]) / 'modules/wharf/bin/agy-handoff'\nsys.exit(h.main(['bind', *sys.argv[3:]]))")
        return lambda *a, **env: self.run_(sys.executable, "-B", "-c", code, TOOL, root, *a, cwd=self.T, **{"CLAUDE_CODE_SESSION_ATTENDED": "1", **env})

    def bound(self):
        """(bind, the skills' folder) for a main checkout: this one may be a worktree, which bind refuses."""
        self.root = self.T / "it's here"
        (self.root / "modules").mkdir(parents=True)
        self.git(self.T, "init", "-q", str(self.root))
        for m in ("regatta", "wharf", "keel"):
            (self.root / "modules" / m).symlink_to(MOD.parent / m)
        return self.binder(self.root), self.base / ".gemini" / "config" / "skills"

    def skill(self, name):
        """(its commands in order, its one fenced command) as the window reads them."""
        bind, skills = self.bound()
        (self.base / ".gemini").mkdir()
        self.assertEqual(bind().returncode, 0)
        self.text = (skills / name / "SKILL.md").read_text()
        fence, = re.findall(r"```sh\n(.*?)```", self.text, re.S)
        return re.findall(r"`([^`\n]+)`", re.sub(r"```.*?```", "", self.text, flags=re.S)), fence.strip()

    def sh(self, line, **words):
        for name, value in words.items():
            line = line.replace(f"<{name}>", value)
        self.assertNotRegex(line, r"<[a-z]", "every blank is filled")
        return self.run_("/bin/sh", "-c", line, cwd=self.wt, AGY_CLI="1")

    @needs_keel
    def test_bind_writes_once_checks_and_removes(self):
        bind, skills = self.bound()
        for args, code in (((), 3), (("--check",), 3), (("--remove",), 0)):
            self.assertEqual(bind(*args).returncode, code, "Antigravity never ran here")
        self.assertFalse((self.base / ".gemini").exists())
        (self.base / ".gemini").mkdir()
        self.assertEqual((bind("--check").returncode, skills.exists()), (3, False), "a check writes nothing")
        r = bind(GEMINI_CLI_HOME=str(self.T / "elsewhere"))
        self.assertEqual((r.returncode, r.stdout.count("made")), (0, 3), r.stdout + r.stderr)
        for name in ("finish", "todo", "keel"):
            text = (skills / name / "SKILL.md").read_text()
            self.assertTrue(text.startswith(f"---\nname: {name}\ndescription: "), name)
            self.assertNotIn("@REGATTA@", text)
            self.assertIn("python3 '" + str(self.T) + "/it'\"'\"'s here'/modules/", text, "the path is one shell word")
            self.assertEqual((skills / name / "SKILL.md").stat().st_mode & 0o777, 0o644)
        was = {p: p.stat().st_mtime_ns for p in skills.rglob("*")}
        self.assertEqual((bind().stdout.count("ok "), bind("--check").returncode), (3, 0))
        self.assertEqual({p: p.stat().st_mtime_ns for p in skills.rglob("*")}, was, "a second run writes nothing")
        with open(skills / "todo" / "SKILL.md", "a") as fh:
            fh.write("scribble\n")
        r = bind("--check")
        self.assertEqual((r.returncode, r.stdout.count("owed  /todo: not what the main checkout writes")), (3, 1))
        self.assertIn("made  /todo", bind().stdout)
        self.assertNotIn("scribble", (skills / "todo" / "SKILL.md").read_text())
        (skills / "keel" / "mine.md").write_text("a person's\n")
        self.assertEqual(bind("--remove").returncode, 0)
        self.assertEqual([str(p.relative_to(skills)) for p in sorted(skills.rglob("*"))], ["keel", "keel/mine.md"])

    @needs_keel
    def test_bind_leaves_what_is_not_its_own(self):
        bind, skills = self.bound()
        own, other = skills / "todo" / "SKILL.md", self.T / "other"
        for kind, make, said in (("text", lambda: own.write_text("mine\n"), "is not this tool's"),
                                 ("bytes", lambda: own.write_bytes(b"\xff\0"), "NUL bytes"),
                                 ("a pipe", lambda: os.mkfifo(own), "is no plain file"),
                                 ("a link", lambda: own.symlink_to(self.T / "nowhere"), "SKILL.md is a link")):
            own.parent.mkdir(parents=True)
            make()
            was = os.lstat(own)
            for args in ((), ("--check",), ("--remove",)):
                with self.subTest(kind=kind, args=args):
                    r = bind(*args)
                    self.assertEqual((r.returncode, len(r.stdout.splitlines())), (1, 3), "the others go on")
                    self.assertRegex(r.stdout, rf"FAIL  /todo: .*{said}.*: left as it is")
                    now = os.lstat(own)
                    self.assertEqual((now.st_ino, now.st_mtime_ns), (was.st_ino, was.st_mtime_ns))
            shutil.rmtree(self.base / ".gemini")
        for link in (self.base / ".gemini", skills.parent, skills, skills / "todo"):
            link.parent.mkdir(parents=True, exist_ok=True)
            other.mkdir()
            link.symlink_to(other)
            for args in ((), ("--check",), ("--remove",)):
                with self.subTest(link=link.name, args=args):
                    r = bind(*args)
                    self.assertEqual(r.returncode, 1)
                    self.assertIn(f"FAIL  /todo: {link} is a link: left as it is", r.stdout)
                    self.assertEqual(list(other.iterdir()), [])
            link.unlink()
            shutil.rmtree(self.base / ".gemini", ignore_errors=True)
            other.rmdir()

    @needs_keel
    @unittest.skipIf(os.geteuid() == 0, "root writes anywhere")
    def test_bind_names_what_it_may_not_write_and_goes_on(self):
        bind, skills = self.bound()
        skills.mkdir(parents=True)
        for shut, args in ((skills, ()), (skills / "finish", ("--remove",))):   # then `skills` alone: the file goes, its folder cannot
            shut.chmod(0o555)
            self.addCleanup(lambda p=shut: p.exists() and p.chmod(0o755))
            r = bind(*args)
            shut.chmod(0o755)
            self.assertEqual((r.returncode, r.stderr, len(r.stdout.splitlines())), (1, "", 3))
            self.assertRegex(r.stdout, r"FAIL  /finish: .*Permission denied")
            self.assertEqual(bind().returncode, 0)
        skills.chmod(0o555)
        r = bind("--remove")
        skills.chmod(0o755)
        self.assertEqual((r.returncode, r.stdout.count(": removed"), list(skills.rglob("SKILL.md"))), (0, 3, []), r.stdout)

    @needs_keel
    def test_bind_is_a_persons_from_the_main_checkout(self):
        bind, skills = self.bound()
        (self.base / ".gemini").mkdir()
        for env in ({"REGATTA_UNATTENDED": "1"}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}, {"CLAUDE_CODE_SESSION_ATTENDED": ""},
                    {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}):
            for args in ((), ("--remove",)):
                with self.subTest(env=env, args=args):
                    self.refused(bind(*args, **env), "this run is unattended")
            self.assertEqual(bind("--check", **env).returncode, 3, "a check is anybody's")
        self.assertFalse(skills.parent.exists())
        for args in ((), ("--remove",)):
            self.passed(bind(*args, ON_A_TERMINAL="1", CLAUDE_CODE_SESSION_ATTENDED=""))   # a person at a plain terminal
            self.refused(bind(*args, ON_A_TERMINAL="1", CLAUDE_CODE_SESSION_ATTENDED="0"), "this run is unattended")
        side, plugin, old = self.T / "side", self.T / "plugin", self.T / "old"
        self.git(self.root, "add", "-A")
        self.git(self.root, "commit", "-q", "-m", "modules")
        self.git(self.root, "worktree", "add", "-q", "-b", "side", str(side))
        self.refused(self.binder(side)(), f"the main checkout is {self.root}")
        self.assertEqual(bind().returncode, 0)
        self.assertEqual(self.binder(side)("--check").returncode, 0, "a worktree's check judges by the main checkout")
        plugin.mkdir()
        self.refused(self.binder(plugin)(), "is no regatta checkout")
        self.assertEqual(self.binder(plugin)("--remove").returncode, 0)
        self.git(self.T, "init", "-q", str(old))
        r = self.binder(old)()
        self.assertEqual((r.returncode, r.stdout.count("has no template for it")), (3, 3), r.stdout + r.stderr)
        (old / "modules").mkdir()
        (old / "modules/wharf").symlink_to(MOD)   # and no keel
        r = self.binder(old)()
        self.assertEqual((r.returncode, [x.split(":")[0].split() for x in r.stdout.splitlines()]),
                         (3, [["made", "/finish"], ["made", "/todo"], ["owed", "/keel"]]), r.stdout + r.stderr)

    @needs_keel
    def test_the_windows_finish_pushes_its_branch_alone_and_hands_over(self):
        spans, receipt = self.skill("finish")
        push, = (x for x in spans if x.startswith("git push"))
        published, = (x for x in spans if x.startswith("git ls-remote"))
        noted, = (x for x in spans if x.startswith("git rev-parse HEAD"))
        same, = (x for x in spans if x.startswith("git diff"))
        fetch, take = (x for x in spans if x.startswith("git fetch"))
        reflog, = (x for x in spans if x.startswith("git reflog"))
        prove, = (x for x in spans if x.endswith("agy-handoff make"))
        dry, = (x for x in spans if "make --message" in x)
        pasted, = (x for x in spans if x.startswith("git log --"))
        dropped, = (x for x in spans if x.startswith("git log -g --invert"))
        self.assertRegex(re.sub(r"\s+", " ", self.text), "old branch stays as it is, and first the user has it retired", "the lander would land it")
        rebase, = (x for x in spans if x.startswith("git rebase --keep"))
        anew, = (x for x in spans if x.startswith("git switch"))
        self.assertNotRegex(self.text, r"pr (ready|merge)|gh pr|autofinish|git merge |checkout main|push\S* origin (main|HEAD(?!:refs/heads/<branch>))")
        note, = set(re.findall(r"--grep='\^([^']+)'", pasted + dropped))
        self.assertEqual(re.findall(r"`--checks 'not run'`(?:, which says it by itself| and no item)", re.sub(r"\s+", " ", self.text)),
                         ["`--checks 'not run'`, which says it by itself", "`--checks 'not run'` and no item"], "the receiver stops on an item")
        code = "import sys; sys.path.insert(0, sys.argv[1]); import checkpoint as c; print([bool(c.SAFE_PUSH_RE.match(x)) for x in sys.argv[2:]])"
        lines = [push.replace("<branch>", BRANCH).replace("<pushed>", x) for x in ("", self.work)]
        self.assertEqual(self.passed(self.run_(sys.executable, "-B", "-c", code, MOD / "hooks", *lines, cwd=self.T)), "[True, True]\n")

        def seen():
            self.passed(self.sh(fetch))
            said = self.passed(self.sh(published, branch=BRANCH)).split()
            if said:
                self.passed(self.sh(take, branch=BRANCH))
            return "".join(said[:1])

        def came(commit):
            """How this folder's branch got that commit, by the first word of each reflog row; a rebase onto itself took it in."""
            rows = [x.split(" ", 1) for x in self.passed(self.sh(reflog, branch=BRANCH)).splitlines()]
            return {"took" if how.endswith(f"onto {sha}") else re.split(r"\W", how)[0] for sha, how in rows if sha == commit}

        def named(out):
            """The branch of each receipt a `git log` printed."""
            return {json.loads(x[len(MARK):])["branch"] for x in out.splitlines() if x.startswith(MARK)}

        def hand_over(pushed):
            self.passed(self.sh(push, branch=BRANCH, pushed=pushed))
            parent = self.passed(self.sh(noted)).strip()
            line = self.passed(self.sh(receipt, command="sh check.sh", **{"how it ended": "passed", "time": "10:00", "item": "D1 of docs/x.md: it'\\''s red?"}))
            self.assertIn(f"No line of it begins with `{note}`", self.text)   # `pasted` and `dropped` leave such a commit out
            (self.T / "message").write_text(f"Demo: hand off\n\nWhy.\n\n{line}\nCo-Authored-By: A <a@b>\n")
            self.passed(self.sh("git commit -q --allow-empty -F <file>", file=str(self.T / "message")))
            self.passed(self.sh(same, checked=parent))   # an empty commit changes nothing
            r = self.sh(same, checked=self.first)
            self.assertEqual((r.returncode, r.stdout), (1, ""))
            self.passed(self.sh(push, branch=BRANCH, pushed=parent))
            return self.passed(self.sh(prove))
        self.assertIn('"main": "main"', self.passed(self.sh(dry)))
        self.refused(self.run_("/bin/sh", "-c", dry, cwd=self.control("k.txt")), "belongs to a registered clone")
        self.git(self.wt, "branch", "-m", BRANCH + "-enforce")
        self.refused(self.sh(dry), "holds `forc` or `overr`")
        self.git(self.wt, "branch", "-m", BRANCH)
        self.assertEqual(self.git(self.wt, "status", "--porcelain"), "")
        self.git(self.wt, "config", "push.default", "upstream")   # git then sends a branch with no named place to what it tracks
        self.git(self.wt, "branch", "-q", "--set-upstream-to", "origin/main")
        self.assertEqual(seen(), "", "never published")
        said = self.passed(self.check(hand_over("")))
        self.assertIn("claimed  open     D1 of docs/x.md: it's red?\n", said)
        self.assertIn(self.work, said, "the receipt names the commit the check ran on")
        self.assertEqual(sorted(x.split("\t")[1] for x in self.git(self.ui, "ls-remote", "--heads", "origin").splitlines()),
                         [f"refs/heads/{BRANCH}", "refs/heads/main"])
        self.assertEqual(self.git(self.origin, "rev-parse", "main"), self.first)
        self.git(self.ui, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")   # `clone --single-branch`
        self.git(self.ui, "update-ref", "-d", f"refs/remotes/origin/{BRANCH}")   # which a push leaves unwritten there
        self.on_main("m.txt", "main moved\n")
        self.commit(self.wt, "c.txt", "more\n")
        self.assertNotEqual(self.sh(push, branch=BRANCH, pushed="").returncode, 0, "an empty lease is for a branch origin lacks")
        pushed = seen()
        self.assertEqual(named(self.passed(self.sh(pasted, main="main", pushed=pushed))), {BRANCH}, "its line may have been pasted")
        self.passed(self.sh(rebase, main="main"))
        self.assertEqual(came(self.git(self.wt, "rev-parse", "HEAD")), {"rebase"})
        self.assertEqual(came(pushed), {"commit"}, "rewritten here, and still made in this folder")
        self.passed(self.check(hand_over(pushed)))
        pushed, far = seen(), self.T / "far"
        self.git(self.T, "clone", "-q", "-b", BRANCH, str(self.origin), str(far))
        theirs = self.commit(far, "d.txt", "somebody else's\n")
        self.push(far)
        self.assertNotEqual(self.sh(push, branch=BRANCH, pushed=pushed).returncode, 0, "pushed there meanwhile")
        self.assertEqual(seen(), theirs)
        self.assertEqual(came(theirs), set())
        self.passed(self.sh(anew, new=BRANCH + "-anew"))   # a stopped landing's commit, and this copy stands
        self.passed(self.sh(dry))
        self.passed(self.sh(push, branch=BRANCH + "-anew", pushed=""))
        self.refused(self.sh(prove), "the receipt's branch is not what this clone sees")   # so step 6 writes it one of its own
        self.assertEqual(seen(), theirs, "the old branch stays as that landing left it")
        self.git(self.wt, "checkout", "-q", BRANCH)
        self.git(self.wt, "pull", "-q", "--ff-only", "origin", BRANCH)
        self.assertEqual(came(theirs), {"pull"}, "HEAD contains it, and it is still somebody else's")
        self.git(self.wt, "reset", "-q", "--hard", pushed)
        self.git(self.wt, "reset", "-q", "--hard", theirs)
        self.assertEqual(came(theirs), {"pull", "reset"})
        self.git(self.wt, "reset", "-q", "--hard", pushed)
        self.git(self.wt, "rebase", "-q", f"origin/{BRANCH}")
        self.assertEqual(came(theirs), {"pull", "reset", "took"}, "nothing of this folder's own was on top")
        self.git(self.wt, "reset", "-q", "--hard", pushed)
        self.git(self.origin, "update-ref", "-d", f"refs/heads/{BRANCH}")   # landed: origin's branch is gone, and this folder still tells
        self.assertEqual(seen(), "")
        self.assertEqual(named(self.passed(self.sh(pasted, main="main", pushed=""))), {BRANCH})
        self.git(self.wt, "checkout", "-q", "-b", BRANCH + "-two")   # made on top of it: the line it finds is the other's
        self.assertEqual(named(self.passed(self.sh(pasted, main="main", pushed=""))), {BRANCH})
        self.assertEqual(named(self.passed(self.sh(dropped, branch=BRANCH + "-two"))), {BRANCH})
        self.git(self.wt, "checkout", "-q", BRANCH)
        self.git(self.wt, "reset", "-q", "--hard", "origin/main")
        self.assertEqual(named(self.passed(self.sh(pasted, main="main", pushed=""))), set())
        self.assertEqual(named(self.passed(self.sh(dropped, branch=BRANCH))), {BRANCH}, "reused after its landing")

    @needs_keel
    def test_a_defect_noted_in_the_window_reaches_the_receipt_alone(self):
        spans, keep = self.skill("todo")
        self.registry({"demo": {"issues": "someone/logbook"}})
        tool = next(x for x in spans if x.endswith("bin/todo-md"))
        r = self.sh(f"{tool} route .")
        self.assertEqual((r.returncode, r.stdout[:20]), (1, "todo filing is off: "), "whatever the repo's row says")
        self.assertIn("AGY_CLI", r.stdout)
        text = 'the "Save" chip overflows: ui/chip.py:12, open it at 300 px'
        blank = {"what fails, where (file:line), how to see it": text}
        line = self.passed(self.sh(keep, **blank))
        subject = next(x for x in spans if x.startswith("Note for /finish: ")).replace("<the defect in a few words>", "the chip overflows")
        (self.T / "note").write_text(f"{subject}\n\n{line}")
        self.passed(self.sh(next(x for x in spans if x.startswith("git commit ")), file=str(self.T / "note")))
        again = keep.split(" --open ")[0] + " --open none"
        r = self.sh(again)
        self.assertEqual((r.returncode, json.loads(r.stderr[r.stderr.index('"'):])), (0, text), "read back, as the skill has it done")
        handed = next(x for x in spans if x.startswith("git log -g"))
        self.assertNotIn(MARK, self.passed(self.sh(handed, branch=BRANCH)), "a note is no hand-over")
        pasted, = re.findall(r"`(git log --invert-grep [^`]+)`", (MOD / "templates" / "agy" / "skills" / "finish" / "SKILL.md").read_text())
        self.assertEqual(self.passed(self.sh(pasted, main="main", pushed="HEAD")).count(MARK), 0, "no line was printed for a note")
        self.assertEqual(self.git(self.wt, "ls-remote", "origin", BRANCH), "", "nothing is pushed for it")
        kept, = re.findall(r"`(git log -g --grep[^`]+)`", (MOD / "templates" / "agy" / "skills" / "finish" / "SKILL.md").read_text())
        tip = self.git(self.wt, "rev-parse", "HEAD")
        for how in (("--amend",), ()):   # rewritten away: only the reflog still tells
            self.git(self.wt, "reset", "-q", "--soft", "HEAD" if how else "origin/main")
            self.git(self.wt, "commit", "-q", "--allow-empty", "-m", "work", *how)
            self.assertEqual(self.message().stderr, "")
            found = [x for x in self.passed(self.sh(kept, branch=BRANCH)).splitlines() if x.startswith(MARK)]
            self.assertEqual({(json.loads(x[len(MARK):])["branch"], *json.loads(x[len(MARK):])["open"]) for x in found}, {(BRANCH, text)})
            self.git(self.wt, "reset", "-q", "--hard", tip)
        self.push()   # by hand, or by a `/finish` that stopped after its push
        self.refused(self.tool("make"), "the tip is a `Note for /finish`, which keeps a defect: no receipt")
        self.git(self.wt, "push", "-q", "origin", f":refs/heads/{BRANCH}")
        note = self.message("D1: colour").stderr
        self.assertEqual(json.loads(note[note.index('"'):]), text, "and a later receipt cannot lose it unsaid")
        said = self.passed(self.check(self.hand("D1: colour", text)))
        self.assertIn(f"claimed  open     {text}\n", said)
        self.assertIn(f'"branch": "{BRANCH}"', self.passed(self.sh(handed, branch=BRANCH)), "a defect seen from here on is asked about first")
        self.git(self.wt, "commit", "-q", "--allow-empty", "-m", "later")
        self.push()
        self.git(self.T, "clone", "-q", "-b", BRANCH, str(self.origin), str(self.T / "again"))
        history = next(x for x in spans if x.startswith("git log --"))
        for line, found in ((handed, 0), (history, 1)):   # a new folder's reflog does not know the receipt
            line = line.replace("<branch>", BRANCH).replace("<main>", "main")
            self.assertEqual(self.passed(self.run_("/bin/sh", "-c", line, cwd=self.T / "again")).count(MARK), found)
        self.assertEqual(self.git(self.wt, "diff", "--name-only", "origin/main", "HEAD"), "b.txt", "no TODO.md entry")
        self.assertEqual([p for p in (self.T / "state").rglob("*") if "outbox" in p.name], [], "and no issue on its way")
        (self.wt / "TODO.md").write_text("# TODO\n\n- [chip-label] **Decide:** which label the chip gets. Context: `b.txt`.\n")
        (self.wt / ".gitattributes").write_text("TODO.md merge=union\n")
        self.git(self.wt, "add", "-A")
        used = [x.replace("T ", f"{tool} ", 1) for x in spans if re.match(r"T [a-z]", x)]
        self.assertEqual([x.split("todo-md ")[1].split()[0] for x in used], ["list", "check-id", "done", "done", "lint"])
        self.assertIn("chip-label", self.passed(self.sh(used[0])))
        self.passed(self.sh(used[1], id="other"))
        self.passed(self.sh(used[4]))
        self.passed(self.sh(used[2], id="chip-label"))
        self.assertNotIn("chip-label", (self.wt / "TODO.md").read_text())


if __name__ == "__main__":
    unittest.main()
