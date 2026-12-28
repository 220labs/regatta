"""`reviewed` (docs/attended-review-split-2026-12-22.md, S5): real git on scratch clones, a copy of wharf and the core beside a
stand-in build-review, and a stand-in gh; no network, no loop. Each row of the plan's table of unknowns that names the
verb has its case, by the name in its comment."""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
MODULES = Path(__file__).resolve().parents[2]
BRANCH = "topic"
GUEST = "https://github.com/some-one/theirs.git"
JUDGE = """#!%s
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(here, "asked"), "a").write(" ".join(sys.argv[1:]) + "\\n")
said = json.load(open(os.path.join(here, "says")))
time.sleep(said.pop("sleep", 0))
print(said.get("raw", json.dumps(said)))
sys.exit(said.get("rc", 0 if said.get("covered") else 1))
"""
GH = """#!%s
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
with open(os.path.join(here, "calls"), "a") as f:
    f.write(json.dumps({"words": args, "prompt": os.environ.get("GH_PROMPT_DISABLED"),
                        "body": sys.stdin.read() if "-" in args or "--body-file=-" in args else None}) + "\\n")
if os.path.exists(os.path.join(here, "edits")) and args[:2] == ["repo", "view"]:   # someone edits the body while GitHub is asked
    open(open(os.path.join(here, "edits")).read(), "a").write("Late line\\n")
if os.path.exists(os.path.join(here, "commits")) and args[:2] == ["repo", "view"]:   # or commits
    os.system("git -C '" + open(os.path.join(here, "commits")).read() + "' commit -q --allow-empty -m Unread")
if os.path.exists(os.path.join(here, "switches")) and args[1] == "view":   # or checks another branch out
    os.system("git -C '" + open(os.path.join(here, "switches")).read() + "' checkout -q other")
said = json.load(open(os.path.join(here, "says"))).get(" ".join(args[:2]), {})
if isinstance(said, str):
    sys.exit(print(said, file=sys.stderr) or 1)
print(json.dumps(said) if not (os.environ.get("CLICOLOR_FORCE") or os.environ.get("GH_FORCE_TTY")) else "\\x1b[1;37m{\\x1b[m")
if args[:2] == ["pr", "create"] and "slow" in args:   # the pull request is made, its label is not yet
    time.sleep(1.5)
    open(os.path.join(here, "finished"), "w").close()
sys.exit(7 if args[:2] == ["pr", "create"] and "exit-7" in args else 0)
"""


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text % sys.executable)
    path.chmod(0o755)


class Reviewed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="reviewed-")
        cls.addClassCleanup(temp.cleanup)
        cls.t = Path(temp.name).resolve()
        cls.tree = cls.t / "tree"
        (cls.tree / ".claude-plugin").mkdir(parents=True)
        (cls.tree / ".claude-plugin/marketplace.json").write_text("{}")
        for part in ("wharf/bin", "wharf/lib", "wharf/.claude-plugin", "regatta/hooks", "regatta/.claude-plugin"):
            shutil.copytree(MODULES / part, cls.tree / "modules" / part, ignore=shutil.ignore_patterns("__pycache__"))
        cls.judge = cls.tree / "modules/wharf-runs/bin/build-review"
        script(cls.judge, JUDGE)
        script(cls.t / "bin/gh", GH)
        (cls.t / "config/regatta").mkdir(parents=True)
        (cls.t / "config/home").write_text("%s\n" % cls.tree)
        (cls.t / "config/regatta/log-dir").write_text("%s\n" % (cls.t / "logs"))
        (cls.t / "gitconfig").write_text("[user]\nname = test\nemail = t@t\n[init]\ndefaultBranch = main\n")
        cls.env = {k: v for k, v in os.environ.items() if not k.startswith((
            "GIT_", "GH_", "CLAUDE", "DISPATCH_", "REGATTA", "AUTOFINISH", "WEEKLY_RUN"))}
        cls.env.update(HOME=str(cls.t / "acct"), REGATTA_CONFIG=str(cls.t / "config"), GIT_CONFIG_GLOBAL=str(cls.t / "gitconfig"),
                       GIT_CONFIG_NOSYSTEM="1", GIT_CEILING_DIRECTORIES=str(cls.t), PYTHONDONTWRITEBYTECODE="1",
                       PATH="%s:%s" % (cls.t / "bin", os.environ["PATH"]))

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(dir=self.t))
        self.bare, self.repo = self.d / "origin.git", self.d / "theirs"
        self.git("init", "-q", "--bare", str(self.bare), at=self.d)
        self.git("clone", "-q", str(self.bare), str(self.repo), at=self.d)
        self.git("checkout", "-q", "-b", "main")
        self.commit("app.py", "1\n")
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "-b", BRANCH)
        self.tip = self.commit("app.py", "2\n")
        self.git("push", "-q", "origin", BRANCH)
        self.git("config", "remote.origin.url", GUEST)
        self.git("config", "url.%s.insteadOf" % self.bare, GUEST)
        self.body = self.d / "body.md"
        self.body.write_text("Reviewed text.\n")
        for f in (self.t / "bin/calls", self.judge.parent / "asked", self.t / "logs/reviewed.jsonl"):
            f.unlink(missing_ok=True)
        self.says()
        self.github()

    def git(self, *args, at=None):
        r = subprocess.run(["git", *args], cwd=at or self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def commit(self, name, text):
        (self.repo / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Work on %s" % name)
        return self.git("rev-parse", "HEAD")

    def says(self, **more):
        """What the stand-in build-review answers: a yes for the tip, in a guest's clone, unless told otherwise."""
        said = dict(covered=True, why="the loop ended clean", tip=self.tip, base="origin/main", ours=False)
        (self.judge.parent / "says").write_text(json.dumps({**said, **more}))

    def github(self, repo="some-one/theirs", default="main", pull=None, **pr):
        url = "https://github.com/" + repo
        said = {"repo view": {"url": url, "defaultBranchRef": {"name": default}},
                "pr view": pull or {"url": url + "/pull/7", "headRefName": BRANCH, "headRefOid": self.tip, "baseRefName": "main", "title": "T", "body": "B", **pr}}
        (self.t / "bin/says").write_text(json.dumps(said))

    def verb(self, *args, at=None, **env):
        return subprocess.run([sys.executable, str(self.tree / "modules/wharf/bin/reviewed"), *args], cwd=at or self.repo,
                              env={**self.env, **env}, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)

    def create(self, *more, **kw):
        return self.verb("gh", "pr", "create", "--title", "A title", "--body-file", str(self.body), *more, **kw)

    def calls(self):
        f = self.t / "bin/calls"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def published(self):
        return [c["words"] for c in self.calls() if c["words"][:2] in (["pr", "create"], ["pr", "ready"], ["pr", "new"])]

    def rows(self):
        f = self.t / "logs/reviewed.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def refused(self, r, *words):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        for w in words:
            self.assertIn(w, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual((self.published(), self.rows()), ([], []))
        return r.stderr

    def ran(self, r, words, code=0, head=True):
        """R ran gh with WORDS, and with the head named where they name none."""
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        if head and words[1] != "ready" and "-H" not in words:
            words = [*words[:2], "--head=" + BRANCH, *words[2:]]
        self.assertEqual(self.published(), [words])
        self.assertEqual(self.calls()[-1]["prompt"], "1")

    def test_a_reviewed_tip_is_opened_with_gh_s_own_words_and_logged(self):
        more = ("--draft", "--base=main", "-H", BRANCH, "-l", "a", "--label", "b")
        self.ran(self.create(*more), ["pr", "create", "--title", "A title", "--body-file", "-", *more])
        self.assertEqual(self.calls()[-1]["body"], "Reviewed text.\n")
        self.assertEqual((self.judge.parent / "asked").read_text(), "covers %s --handoff --json\n" % self.repo)
        row, = self.rows()
        self.assertEqual({k: row[k] for k in ("repo", "branch", "verb", "tip", "base", "loop", "exit")}, {
            "repo": "some-one/theirs", "branch": BRANCH, "verb": "create", "tip": self.tip, "base": "origin/main", "loop": True, "exit": 0})
        self.assertEqual(row["text"], hashlib.sha256(b"A title\n\nReviewed text.\n").hexdigest())

    def test_gh_s_exit_is_the_verb_s_and_a_log_that_takes_nothing_is_a_warning(self):
        self.ran(self.create("-l", "exit-7"), ["pr", "create", "--title", "A title", "--body-file", "-", "-l", "exit-7"], 7)
        self.assertEqual(self.rows()[0]["exit"], 7)
        (self.t / "logs/reviewed.jsonl").unlink()
        (self.t / "logs/reviewed.jsonl").mkdir()
        self.addCleanup(os.rmdir, self.t / "logs/reviewed.jsonl")
        r = self.create()
        self.assertEqual(r.returncode, 0)
        self.assertIn("was not logged", r.stderr)

    def test_what_is_hashed_is_what_is_posted(self):
        edits = self.t / "bin/edits"
        edits.write_text(str(self.body))
        self.addCleanup(edits.unlink)
        link = self.d / "in.md"
        link.symlink_to("/dev/stdin")
        for words in (("-F", str(self.body)), ("--body-file=%s" % self.body, "--")):
            self.assertEqual(self.verb("gh", "pr", "create", "--title", "-F", *words).returncode, 0)   # a title may be a flag's name
            self.assertEqual(self.published()[-1], ["pr", "create", "--head=topic", "--title", "-F", *(("-F", "-") if words[0] == "-F" else ("--body-file=-", "--"))])
            self.assertEqual(self.rows()[-1]["text"], hashlib.sha256(b"-F\n\n" + self.calls()[-1]["body"].encode()).hexdigest())
        self.assertEqual(self.body.read_text(), "Reviewed text.\n" + "Late line\n" * 2)   # the edit was made
        self.assertEqual(self.calls()[1]["body"], "Reviewed text.\n")
        with open(self.body, "rb") as f:   # read once, whatever the link leads to
            r = subprocess.run([sys.executable, str(self.tree / "modules/wharf/bin/reviewed"), "gh", "pr", "create", "--title", "T", "-F", str(link)],
                               cwd=self.repo, env=self.env, capture_output=True, stdin=f, timeout=60)
        self.assertEqual((r.returncode, self.calls()[-1]["body"]), (0, "Reviewed text.\n" + "Late line\n" * 2))

    def test_a_commit_made_while_github_is_asked_goes_by_no_fill(self):
        (self.t / "bin/commits").write_text(str(self.repo))
        self.addCleanup((self.t / "bin/commits").unlink)
        self.refused(self.verb("gh", "pr", "create", "--fill"), "topic moved while GitHub was asked")
        self.assertNotEqual(self.git("rev-parse", "HEAD"), self.tip)   # it was made
        self.git("reset", "-q", "--hard", self.tip)
        self.assertEqual(self.create().returncode, 0)   # a file's text is in hand, and origin holds the vouched commit
        self.git("reset", "-q", "--hard", "main")
        self.git("commit", "-q", "--allow-empty", "--allow-empty-message", "-m", "")
        self.tip = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "-f", str(self.bare), BRANCH)
        self.says()
        self.assertIn("topic moved while", self.verb("gh", "pr", "create", "--fill").stderr)
        self.assertEqual(len(self.published()), 1)

    def test_a_checkout_switched_while_github_is_asked_opens_the_branch_judged(self):
        self.git("branch", "other", "main")
        (self.t / "bin/switches").write_text(str(self.repo))
        self.addCleanup((self.t / "bin/switches").unlink)
        self.ran(self.create(), ["pr", "create", "--title", "A title", "--body-file", "-"])
        self.assertEqual((self.git("rev-parse", "--abbrev-ref", "HEAD"), self.rows()[0]["branch"]), ("other", BRANCH))
        self.git("checkout", "-q", BRANCH)
        for more in ((), ("",), (BRANCH,)):   # each of which gh would look up again
            self.git("checkout", "-q", BRANCH)
            self.assertEqual(self.verb("gh", "pr", "ready", *more).returncode, 0)
            self.assertEqual(self.published()[-1], ["pr", "ready", "https://github.com/some-one/theirs/pull/7"])
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), "other")

    def test_a_reader_of_stderr_that_has_gone_changes_no_outcome(self):
        def gone(*args, out=subprocess.DEVNULL):   # gh's own stdout stays: its exit code is its own
            r, w = os.pipe()
            os.close(r)
            try:
                return subprocess.run([sys.executable, str(self.tree / "modules/wharf/bin/reviewed"), *args], cwd=self.repo, env=self.env,
                                      stdin=subprocess.DEVNULL, stdout=out or w, stderr=w, timeout=60).returncode
            finally:
                os.close(w)
        self.assertEqual((gone("--check", out=None), gone("no-verb")), (0, 2))
        (self.t / "logs").mkdir(exist_ok=True)
        (self.t / "logs/reviewed.jsonl").mkdir()
        self.addCleanup(os.rmdir, self.t / "logs/reviewed.jsonl")
        self.assertEqual((gone("gh", "pr", "ready"), len(self.published())), (0, 1))
        away = self.judge.with_name("away")
        self.judge.rename(away)
        self.addCleanup(away.rename, self.judge)
        self.assertEqual((gone("gh", "pr", "ready"), len(self.published())), (0, 2))

    def test_a_signal_waits_for_gh_and_its_line_in_the_log(self):
        done = self.t / "bin/finished"
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(sig):
                self.setUp()
                done.unlink(missing_ok=True)
                p = subprocess.Popen([sys.executable, str(self.tree / "modules/wharf/bin/reviewed"), "gh", "pr", "create", "--fill", "-l", "slow"],
                                     cwd=self.repo, env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                until = time.monotonic() + 40
                while not self.published() and time.monotonic() < until:
                    time.sleep(0.05)
                p.send_signal(sig)   # to the verb alone, as a caller's time limit does
                err = p.communicate(timeout=40)[1]
                self.assertEqual((p.returncode, err, done.exists(), [x["exit"] for x in self.rows()]), (0, b"", True, [0]))

    def test_a_shell_that_forces_colour_changes_no_answer(self):
        for name in ("CLICOLOR_FORCE", "GH_FORCE_TTY"):
            with self.subTest(name):
                self.assertEqual(self.create(**{name: "1"}).returncode, 0)

    def test_the_commits_text_goes_by_fill(self):
        self.ran(self.verb("gh", "pr", "new", "--fill"), ["pr", "new", "--fill"])
        self.assertEqual(self.rows()[0]["text"], hashlib.sha256(b"\n\nWork on app.py\n").hexdigest())
        self.assertEqual(self.verb("gh", "pr", "create", "-f", "-F", str(self.body)).returncode, 0)   # the title is still the commits'
        self.assertEqual(self.rows()[1]["text"], hashlib.sha256(b"Work on app.py\n\n\nReviewed text.\n").hexdigest())

    # the table: a missing record; another actor's commits on the branch; both are the judge's no
    def test_what_no_loop_vouches_for_is_refused_with_the_command_that_prints_the_loop(self):
        self.says(covered=False, why="the branch changed since the loop ended clean")
        said = self.refused(self.create(), str(self.repo), "the branch changed since", "build-review prompt %s`" % self.repo)
        self.assertNotIn("/finish", said)
        self.assertNotIn(". And ", said)
        self.refused(self.verb("gh", "pr", "ready"), "the branch changed since")
        for args, why in ((("--base", "release"), "goes onto release"), (("--head", "other"), "--head names another branch")):
            self.refused(self.create(*args), "the branch changed since", why)   # both at once: no loop is run for a call refused after it
        self.git("checkout", "-q", "-B", "main")
        self.refused(self.create(), "the branch changed since", "the work is on main itself")
        self.git("checkout", "-q", "--detach")
        self.refused(self.create(), "the branch changed since", "HEAD is on no branch")
        self.assertEqual(self.calls(), [])   # nor is GitHub asked
        said = self.refused(self.verb("gh", "pr", "create", "-b", "text"), "the branch changed since", "--body: a body comes from")

    # the table: a record that does not read (the judge's no); a judge that crashes, or passes its time
    def test_a_judge_that_does_not_answer_is_no_yes(self):
        whole = {"covered": True, "why": "w", "tip": self.tip, "base": "origin/main", "ours": False}
        for name, more in (("a crash", dict(raw="", rc=1)), ("no JSON", dict(raw="covered", rc=0)), ("not an object", dict(raw="[]", rc=0)),
                           ("a yes and exit 1", dict(rc=1)), ("a no and exit 0", dict(covered=False, rc=0)),
                           ("a yes for no commit", dict(tip=None)), ("a yes that is no yes", dict(covered="true", rc=0))):
            with self.subTest(name):
                self.says(**more)
                self.refused(self.create(), str(self.repo), "build-review could not tell")
        for rc in (0, 1):
            self.says(raw=json.dumps({k: v for k, v in whole.items() if k != "ours"}), rc=rc)
            self.refused(self.create(), "wharf-runs is older than wharf here")
        self.says(sleep=20)
        lib = self.library()
        start = time.monotonic()
        with patch.dict(os.environ, self.env, clear=True), patch.object(lib, "run", self.hurried(lib, "build-review")):
            self.assertIn("build-review covers gave no answer in 1 seconds", lib.refusal(["pr", "ready"], str(self.repo)))
        self.assertLess(time.monotonic() - start, 15)

    @staticmethod
    def hurried(lib, name):
        """lib.run with one second for the program NAME alone, so that a slow start of another fails no case."""
        real = lib.run

        def run(cmd, *more):
            with patch.object(lib, "JUDGE_S", 1 if os.path.basename(cmd[0]) == name else 30):
                return real(cmd, *more)
        return run

    def library(self):
        path = self.tree / "modules/wharf/lib"
        with patch.dict(os.environ, self.env, clear=True), patch.object(sys, "path", [str(path), *sys.path]):
            spec = importlib.util.spec_from_file_location("reviewed_under_test", path / "reviewed.py")
            lib = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(lib)
        return lib

    # the table: a checkout it cannot read
    def test_a_folder_that_is_no_checkout_is_refused_by_name(self):
        plain = self.d / "plain"
        plain.mkdir()
        for at in (plain, self.bare):
            self.refused(self.create(at=at), str(at), "no git checkout")
        gone = self.verb("--check", str(self.d / "gone"))
        self.assertEqual((gone.returncode, str(self.d / "gone") in gone.stdout), (1, True))
        gone = self.d / "removed"
        gone.mkdir()
        for args in ('--check', 'gh pr ready'):   # its own folder removed under it
            r = subprocess.run(["/bin/sh", "-c", 'mkdir -p "$1" && cd "$1" && rmdir "$1" && exec "$2" "$3" ' + args, "sh", str(gone), sys.executable,
                                str(self.tree / "modules/wharf/bin/reviewed")], env=self.env, capture_output=True, text=True, timeout=60)
            self.assertEqual((r.returncode, str(gone) in r.stdout + r.stderr, "Traceback" in r.stderr), (1, True, False), r.stderr)
        script(self.d / "slow/git", "#!%s\nimport time\ntime.sleep(20)\n")   # a hung mount
        lib = self.library()
        with patch.dict(os.environ, {**self.env, "PATH": "%s:%s" % (self.d / "slow", self.env["PATH"])}, clear=True), patch.object(lib, "JUDGE_S", 1):
            self.assertIn("git in %s gave no answer" % self.repo, lib.refusal(["pr", "ready"], str(self.repo)))

    # the table: a missing peer
    def test_with_no_wharf_runs_gh_runs_and_it_says_that_no_loop_exists(self):
        away = self.judge.with_name("away")
        self.judge.rename(away)
        self.addCleanup(away.rename, self.judge)
        r = self.verb("gh", "pr", "create", "--title", "T", "--body", "inline")
        self.ran(r, ["pr", "create", "--title", "T", "--body", "inline"], head=False)
        self.assertIn("no review loop exists here", r.stderr)
        self.assertEqual([(x["loop"], x["tip"]) for x in self.rows()], [(False, self.tip)])
        code = "import json, sys; sys.path.insert(0, sys.argv[1]); import reviewed; print(json.dumps(reviewed.judge(['pr', 'ready', '7']).words))"
        r = subprocess.run([sys.executable, "-c", code, str(self.tree / "modules/wharf/lib")], cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual((r.stdout, r.stderr), ('["pr", "ready", "7"]\n', ""))
        self.assertEqual(self.verb("--check").returncode, 0)
        self.assertEqual(self.verb("gh", "pr", "create", CLAUDE_UNATTENDED="1").returncode, 1)
        listed = self.d / "claude/plugins/installed_plugins.json"   # one that is recorded, or may be, is no absent one
        listed.parent.mkdir(parents=True)
        (self.t / "bin/calls").unlink()
        (self.t / "logs/reviewed.jsonl").unlink()
        row = {"scope": "user", "installPath": str(self.d / "gone")}
        managed = {"scope": "managed", "installPath": str(self.d)}
        for said in ({"plugins": {"wharf-runs@regatta": [row]}}, [], {"plugins": []}, "{torn",
                     *({"plugins": {"wharf-runs@regatta": x}} for x in ([managed], [{"scope": "user"}], [{**row, "projectPath": ""}], managed, "x")),
                     *({"plugins": {"wharf-runs@regatta": [{"projectPath": "/a%sb" % x}]}} for x in ("\0", chr(0xd800)))):
            listed.write_text(said if isinstance(said, str) else json.dumps(said))
            self.refused(self.create(CLAUDE_CONFIG_DIR=str(self.d / "claude")), "its build-review is not found")
        far = self.d / "beside"   # one project's plugin, asked from a worktree beside it, by --check's folder, and in another repo
        self.git("worktree", "add", "-q", "-b", "far", str(far))
        self.git("clone", "-q", str(self.bare), str(self.d / "other"), at=self.d)
        listed.write_text(json.dumps({"plugins": {"wharf-runs@regatta": [{**row, "scope": "project", "projectPath": str(self.repo)}, 7]}}))
        self.refused(self.create(at=far, CLAUDE_CONFIG_DIR=str(self.d / "claude")), "its build-review is not found")
        for at, code in ((self.repo, 1), (far, 1), (self.d / "other", 0)):
            self.assertEqual(self.verb("--check", str(at), at=self.d, CLAUDE_CONFIG_DIR=str(self.d / "claude")).returncode, code, at)
        self.assertEqual(self.verb("--check", at=self.d / "other", CLAUDE_CONFIG_DIR=str(self.d / "claude"),
                                   GIT_DIR=str(self.d / "other/.git")).returncode, 0)   # as a git hook runs it
        (self.repo / "pkg").mkdir()   # a subfolder's plugin, a worktree's, and one of a folder above the main checkout
        for project in (self.repo / "pkg", far, self.d):
            listed.write_text(json.dumps({"plugins": {"wharf-runs@regatta": [{**row, "scope": "project", "projectPath": str(project)}]}}))
            for at in (self.repo / "pkg", self.repo, far):
                self.assertEqual(self.verb("--check", str(at), at=self.t, CLAUDE_CONFIG_DIR=str(self.d / "claude")).returncode, 1, (project, at))
        listed.write_text(json.dumps({"plugins": {"wharf@regatta": [row]}}))
        self.assertEqual(self.create(CLAUDE_CONFIG_DIR=str(self.d / "claude")).returncode, 0)

    # the table: a base that does not exist, or another base than the repo's main; a fork's parent
    def test_a_pull_request_onto_anything_but_origin_s_main_is_refused(self):
        self.says(covered=False, why="no main here to read the change against", base="main")
        self.refused(self.create(), "no main here")
        self.says(base="main")   # a clone with no origin/main: its own may be ahead
        self.refused(self.create(), "this clone's own main", "fetch origin +refs/heads/main:refs/remotes/origin/main")
        self.assertEqual(self.verb("--check").returncode, 1)
        self.says(base="ma$(id)in")
        self.refused(self.create(), "fetch origin '+refs/heads/ma$(id)in:refs/remotes/origin/ma$(id)in'`")
        self.says(base="main")
        self.git("remote", "rename", "origin", "upstream")   # git clone -o upstream
        self.assertNotIn("fetch origin", self.refused(self.create(), "no address for origin", "remote rename upstream origin`"))
        self.git("remote", "rename", "upstream", "origin")
        self.git("remote", "remove", "origin")
        (self.d / "global").write_text((self.t / "gitconfig").read_text() + '[remote "origin"]\nfetch = +refs/pull/*/head:refs/remotes/origin/pr/*\n')
        self.refused(self.create(GIT_CONFIG_GLOBAL=str(self.d / "global")), "remote add origin <url>`")
        self.git("update-ref", "refs/remotes/origin/main", "main")   # left over: the loop read against it, and origin has no address
        self.says()
        self.refused(self.create(), "no address for origin", "remote add origin <url>`")
        self.assertIn("remote add origin <url>`", self.verb("--check").stdout)
        self.says(base="main")
        self.git("config", "remote.origin.prune", "true")   # the clone's own: git takes no `add` nor `rename` then
        said = self.refused(self.create(), "remote set-url origin <url>`")
        self.git(*re.search("`git (-C .*) <url>`", said).group(1).split(), GUEST)
        self.git("config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        self.git("fetch", "-q", "origin")
        self.says()
        self.refused(self.create("--base", "release"), "goes onto release", "origin/main")
        self.github(default="develop")
        self.assertNotIn("its base is", self.refused(self.create(), "default branch is develop", "against origin/main"))
        self.refused(self.create("--base", "develop"), "goes onto develop", "its base is main")
        self.git("config", "branch.%s.gh-merge-base" % BRANCH, "stacked")
        self.refused(self.create(), "goes onto stacked")
        self.github(repo="up-stream/theirs")
        self.refused(self.create("--base", "main"), "up-stream/theirs's and origin is some-one/theirs")
        self.refused(self.verb("gh", "pr", "ready"), "up-stream/theirs's")
        self.github(baseRefName="release")
        self.refused(self.verb("gh", "pr", "ready"), "goes onto release")

    def test_an_origin_whose_main_does_not_hold_the_loop_s_start_is_refused(self):
        self.git("checkout", "-q", "-b", "more", "main")
        unseen = self.commit("extra.py", "1\n")
        self.git("update-ref", "refs/remotes/origin/main", unseen)   # origin's main was rewound since this clone read it
        self.git("checkout", "-q", "-B", BRANCH)
        self.tip = self.commit("app.py", "3\n")
        self.git("push", "-q", "-f", str(self.bare), BRANCH)
        self.says()
        self.github()
        for call in (self.create, lambda: self.verb("gh", "pr", "ready")):
            said = self.refused(call(), "origin's main is at %s" % self.git("rev-parse", "main")[:9], "holds %s" % unseen[:9])
        self.git(*re.search("`git ([^`]*)`", said).group(1).split())   # as printed
        self.assertEqual(self.git("rev-parse", "origin/main"), self.git("rev-parse", "main"))
        self.git("push", "-q", str(self.bare), unseen + ":refs/heads/main")
        self.git("commit", "-q", "--allow-empty", "-m", "Theirs")   # and main moving on past the start costs nothing once seen
        self.git("push", "-q", str(self.bare), "HEAD:refs/heads/main")
        self.git("reset", "-q", "--hard", self.tip)
        self.assertEqual(self.create().returncode, 0)
        self.git("update-ref", "-d", "refs/heads/main", at=self.bare)
        self.assertIn("origin's main is at nothing", self.create().stderr)

    def test_the_repository_asked_about_is_the_one_gh_would_take(self):
        self.create("-R", "Some-One/Theirs")
        self.create(GH_REPO="some-one/theirs")
        self.create()
        self.assertEqual([c["words"][2:-2] for c in self.calls() if c["words"][0] == "repo"], [["Some-One/Theirs"], ["some-one/theirs"], []])
        self.assertEqual(len(self.published()), 3)
        self.git("config", "remote.origin.url", str(self.bare))
        r = self.create()
        self.assertEqual((r.returncode, len(self.published())), (1, 3))
        self.assertIn("no repository of GitHub's", r.stderr)
        self.assertIn("(if origin is an ssh alias or a short form of a GitHub address", r.stderr)
        self.assertIn("git -C %s remote set-url origin https://github.com/<owner>/<name>.git" % self.repo, r.stderr)

    def test_a_checkout_whose_name_ends_in_a_carriage_return_is_not_its_sibling(self):
        far = self.d / "theirs\r"
        self.git("clone", "-q", str(self.bare), str(far), at=self.d)
        self.create(at=far)
        self.assertEqual((self.judge.parent / "asked").read_bytes(), b"covers %s --handoff --json\n" % os.fsencode(far))

    def test_a_token_in_an_address_is_never_printed(self):
        self.git("config", "branch.%s.remote" % BRANCH, "https://x:SEKRET%sgithub.com/some-one/theirs.git" % "@")   # git push -u <url>
        self.git("push", "-q", str(self.bare), ":refs/heads/" + BRANCH)
        self.assertNotIn("SEKRET", self.refused(self.create(), "remote is an address: a head there is not opened here"))
        self.git("config", "url.https://x:SEKRET%sgithub.com/me/fork.git.pushInsteadOf" % "@", GUEST)
        self.assertNotIn("SEKRET", self.refused(self.create(), "a push to origin goes to me/fork (a url."))
        self.git("config", "--unset", "url.https://x:SEKRET%sgithub.com/me/fork.git.pushInsteadOf" % "@")
        self.git("config", "url.https://x:SEKRET%smirror.invalid/theirs.git.pushInsteadOf" % "@", GUEST)
        self.assertNotIn("SEKRET", self.refused(self.create(), "(a push goes by a url.….pushInsteadOf: where that is another repository"))
        lib = self.library()
        self.assertEqual(lib.last("a\nfatal: could not read Password for 'https://SEKRET%sgithub.com': no\n" % "@"),
                         "fatal: could not read Password for 'https://github.com': no")

    def test_a_tag_of_the_branch_s_name_changes_nothing(self):
        self.git("tag", BRANCH)
        for more in ((), ("--fill",)):
            self.assertEqual(self.create("--head", BRANCH, *more).returncode, 0)
        self.assertEqual([x["branch"] for x in self.rows()], [BRANCH] * 2)
        self.git("tag", "-f", BRANCH, "main")   # `git log main..topic` is the tag's then
        self.assertEqual(self.create().returncode, 0)
        r = self.verb("gh", "pr", "create", "--fill")
        self.assertEqual((r.returncode, len(self.published())), (1, 3))
        self.assertIn("a tag is named topic too", r.stderr)

    def test_a_user_s_log_settings_are_not_in_the_hash(self):
        self.verb("gh", "pr", "create", "--fill")
        script(self.d / "gpg", "#!%s\nimport sys\nsys.stdin.read()\nprint('-----BEGIN PGP SIGNATURE-----\\n\\nx\\n-----END PGP SIGNATURE-----')\n"
               "print('\\n[GNUPG:] SIG_CREATED ', file=sys.stderr)\n")
        self.git("config", "gpg.program", str(self.d / "gpg"))
        self.git("commit", "-q", "--amend", "--no-edit", "-S")
        self.git("config", "log.showSignature", "true")
        self.assertNotEqual(self.git("log", "-1", "--format=%B"), "Work on app.py")   # the state is there
        self.tip = self.git("rev-parse", "HEAD")
        self.says()
        self.git("push", "-q", "-f", "origin", BRANCH)
        self.verb("gh", "pr", "create", "--fill")
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(self.rows()[0]["text"], self.rows()[1]["text"])

    def test_origin_is_read_in_each_form_git_takes_and_a_mirror_is_not_github(self):
        lib = self.library()
        for address in (*(x % "git@" for x in ("ssh://%sssh.github.com:443/o/r.git", "ssh://%sgithub.com:22/o/r", "%sgithub.com:o/r.git", "%sgithub.com:/o/r.git")), "https://GitHub.com/o/r.git"):
            self.assertEqual(lib.slug(address), "o/r", address)
        for address in ("https://mirror.example/github.com/o/r.git", "https://github.com.example/o/r", "https://github.com/o/r/pull/7", "", None, 7):
            self.assertIsNone(lib.slug(address), address)
        self.git("config", "--add", "remote.origin.url", "https://github.com/other/place.git")   # git reads the first of two
        self.assertEqual(self.create().returncode, 0)
        self.github(repo="other/place")
        r = self.create("-R", "other/place")
        self.assertEqual((r.returncode, len(self.published())), (1, 1))
        self.assertIn("other/place's and origin is some-one/theirs", r.stderr)
        self.assertIn("give it the new: git -C %s remote set-url origin <url>" % self.repo, r.stderr)

    def test_the_log_names_the_repo_from_a_linked_worktree_too(self):
        far = self.d / "fix-login"
        self.git("worktree", "add", "-q", "-b", "fix", str(far))
        self.git("push", "-q", str(self.bare), "fix")
        self.assertEqual(self.create(at=far).returncode, 0)
        self.assertEqual([(x["repo"], x["branch"]) for x in self.rows()], [("some-one/theirs", "fix")])

    def test_a_repo_on_master_is_held_to_master(self):
        self.says(base="origin/master")
        self.git("push", "-q", "origin", "main:master")
        self.github(default="master")
        self.assertEqual(self.create().returncode, 0)

    # the table: the pull request's head is not HEAD, or does not read
    def test_a_head_that_is_not_the_vouched_commit_is_refused(self):
        self.refused(self.create("--head", "other"), "--head names another branch")
        old, self.tip = self.tip, self.commit("app.py", "3\n")
        self.says()
        put = "at HEAD: run `git -C %s push origin HEAD:refs/heads/topic` (the user's to run: an agent's push of a branch not named claude/… is refused), then run this again" % self.repo
        self.refused(self.create(), "origin's topic holds %s" % old[:9], self.tip[:9], put)
        for key in ("branch.%s.remote" % BRANCH, "remote.pushDefault", "branch.%s.pushRemote" % BRANCH):   # git pushes to the last of these
            self.git("config", key, "fork")
            self.refused(self.create(), put + " (%s is fork: a head there is not opened here)" % key)
        self.git("config", "branch.%s.pushRemote" % BRANCH, "origin")
        self.refused(self.create("--head", BRANCH), put + "\n")
        self.github(headRefOid=old)
        self.refused(self.verb("gh", "pr", "ready", "7"), "the pull request holds %s" % old[:9], "at HEAD: push that commit, then run this again\n")
        self.github(headRefOid=old, headRefName="below")   # another branch's: this one's work is not to go there
        self.assertNotIn("push", self.refused(self.verb("gh", "pr", "ready", "7"), "it is below's, and topic is checked out here"))
        self.git("push", "-q", str(self.bare), ":refs/heads/" + BRANCH)
        self.git("push", "-q", str(self.bare), "HEAD:refs/heads/x/refs/heads/" + BRANCH)   # ls-remote matches a tail
        self.refused(self.create(), "holds nothing")
        self.git("config", "remote.origin.pushurl", GUEST)   # the same repository
        self.refused(self.create(), "holds nothing", put)
        self.git("config", "remote.origin.pushurl", GUEST.replace("some-one", "Some-One"))
        self.refused(self.create(), "holds nothing", put + "\n")
        self.git("config", "remote.origin.pushurl", "work:some-one/theirs.git")   # an ssh alias
        self.refused(self.create(), "holds nothing", put, "(a push goes by remote.origin.pushurl: where")
        self.git("config", "remote.origin.pushurl", "https://github.com/me/fork.git")
        self.assertNotIn("push origin HEAD", self.refused(self.create(), "holds nothing", "goes to me/fork (remote.origin.pushurl)"))
        self.git("config", "--add", "remote.origin.pushurl", GUEST)   # a second address, and it is origin's own
        self.refused(self.create(), "holds nothing", put + "\n")
        self.git("config", "--add", "remote.origin.pushurl", "work:some-one/theirs.git")   # a third does not unsay it
        self.refused(self.create(), "holds nothing", put + "\n")
        self.git("config", "--unset-all", "remote.origin.pushurl")
        shutil.rmtree(self.bare)
        self.refused(self.create(), "origin did not say what topic holds: fatal: '%s" % str(self.bare)[:60])   # a long path is cut
        script(self.d / "ssh", "#!%s\nimport sys\nsys.exit(print('git: Permission denied (publickey).', file=sys.stderr) or 255)\n")
        self.git("config", "remote.origin.url", "ssh://git%sgithub.com/some-one/theirs.git" % "@")
        self.refused(self.create(GIT_SSH_COMMAND=str(self.d / "ssh")), "origin did not say what topic holds: git: Permission denied (publickey).")
        self.git("checkout", "-q", "main")   # never a push: it would go onto their main
        self.assertNotIn("push origin HEAD", self.refused(self.create(), "the work is on main itself", "git -C %s switch -c <name>" % self.repo, "run the loop there"))
        self.git("checkout", "-q", "--detach")
        self.refused(self.create(), "HEAD is on no branch")

    def test_no_push_setting_or_other_remote_changes_the_head(self):
        self.git("remote", "add", "GitHub", "https://github.com/me/fork.git")
        self.git("update-ref", "refs/remotes/GitHub/" + BRANCH, self.tip)   # gh, told no head, would take this one
        self.git("config", "branch.%s.merge" % BRANCH, "refs/heads/elsewhere")
        self.git("config", "remote.origin.push", "refs/heads/*:refs/heads/me/*")
        self.git("config", "remote.pushDefault", "GitHub")
        for more in ((), ("--fill",)):
            self.assertEqual(self.create(*more).returncode, 0)
            self.assertEqual(self.published()[-1][:3], ["pr", "create", "--head=topic"])

    def test_no_command_is_printed_where_origin_s_branch_holds_what_this_one_does_not(self):
        far = self.d / "colleague"
        self.git("clone", "-q", "-b", BRANCH, str(self.bare), str(far), at=self.d)
        self.git("commit", "-q", "--allow-empty", "-m", "Theirs", at=far)
        self.git("push", "-q", "origin", BRANCH, at=far)
        for step in ((), ("fetch", "-q", str(self.bare), BRANCH), ("reset", "-q", "--hard", "FETCH_HEAD"), ("commit", "-q", "--amend", "-m", "Mine")):
            if step[:1] == ("commit",):
                self.git("reset", "-q", "--hard", self.tip)   # theirs was held here, and given up: not this branch's to drop
            if step:
                self.git(*step)
            if step[:1] == ("reset",):
                continue
            tip = self.git("rev-parse", "HEAD")
            theirs = self.git("rev-parse", BRANCH, at=far)
            self.says(tip=tip)
            self.github(headRefOid=theirs)
            for call in (self.create, lambda: self.verb("gh", "pr", "ready")):
                said = self.refused(call(), "holds %s" % theirs[:9], "the pushed branch has commits that this one does not")
                self.assertNotIn("`", said)

    def test_a_branch_s_name_is_quoted_in_the_command_printed(self):
        self.git("checkout", "-q", "-b", "x$(id)")
        self.git("tag", "x$(id)")   # which makes the short name two
        said = self.refused(self.create(), "push origin 'HEAD:refs/heads/x$(id)'` (the user's")
        self.git(*shlex.split(re.search("`git (-C [^`]*)`", said).group(1)), at=self.d)
        self.assertEqual(self.create().returncode, 0)

    def test_the_push_it_prints_is_one_checkpoint_lets_an_agent_make(self):
        name = "claude/h/2026-12-26-x"
        self.git("checkout", "-q", "-b", name)
        said = self.refused(self.create(), "origin's %s holds nothing" % name, "HEAD:refs/heads/%s`, then run this again" % name)
        put = re.search("`(git -C [^`]*)`", said).group(1)
        rule = next(x for x in ast.parse((MODULES / "wharf/hooks/checkpoint.py").read_text(encoding="utf-8")).body
                    if isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") == "SAFE_PUSH_RE")
        self.assertRegex(put, ast.literal_eval(rule.value.args[0]))
        self.git(*put.split()[1:], at=self.d)
        self.assertEqual(self.create().returncode, 0)

    def test_github_that_does_not_answer_is_refused(self):
        (self.t / "bin/says").write_text(json.dumps({"repo view": "HTTP 502", "pr view": "no pull requests found"}))
        self.refused(self.create(), "GitHub did not say which repository", "HTTP 502")
        self.refused(self.verb("gh", "pr", "ready"), "GitHub did not say which pull request", "no pull requests found")
        (self.t / "bin/says").write_text(json.dumps({"repo view": {}, "pr view": {}}))
        self.refused(self.create(), "an unread repository")
        self.refused(self.verb("gh", "pr", "ready"), "an unread repository")

    def test_ready_reads_the_pull_request_its_words_name(self):
        self.ran(self.verb("gh", "pr", "ready", "7", "-R", "some-one/theirs"), ["pr", "ready", "https://github.com/some-one/theirs/pull/7", "-R", "some-one/theirs"])
        self.assertEqual(self.calls()[0]["words"], ["pr", "view", "--json", "url,headRefName,headRefOid,baseRefName,title,body",
                                                    "--repo", "some-one/theirs", "--", "7"])
        self.assertEqual(self.rows()[0]["text"], hashlib.sha256(b"T\n\nB").hexdigest())
        self.github(title=chr(0xd800), body=None)   # half a pair, which JSON may hold
        self.assertEqual(self.verb("gh", "pr", "ready").returncode, 0)

    def test_titles_that_differ_in_one_byte_that_is_no_utf_8_differ_in_the_log(self):
        for title in (b"caf\xe9", b"caf\xe8", b"caf?"):
            self.assertEqual(self.verb("gh", "pr", "create", "--title", os.fsdecode(title), "--body-file", str(self.body)).returncode, 0)
        self.assertEqual(len({x["text"] for x in self.rows()}), 3)

    # the table: a workflow repo's own branch, and a guest's clone that carries the file (carry/S5-from-S1.md)
    def test_a_workflow_repo_of_ours_is_sent_to_finish_and_a_guest_s_is_not(self):
        far = self.d / "linked"
        self.git("worktree", "add", "-q", "--detach", str(far))
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude/workflow.json").write_text("{}")   # in the main checkout alone, git-excluded or not
        for covered in (True, False):
            self.says(ours=True, covered=covered)
            for at in (self.repo, far):
                said = self.refused(self.create("--body", "x", at=at), "/finish")
                self.assertNotIn("build-review prompt", said)
        self.says(ours=False)
        self.assertEqual(self.create().returncode, 0)
        (self.repo / ".claude/workflow.json").unlink()
        self.says(ours=True)   # ours, off the workflow: no /finish there
        self.assertEqual(self.create().returncode, 0)

    # the table: an unattended marker; a weekly job's session carries its own
    def test_a_run_nobody_watches_is_refused(self):
        for name in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "WEEKLY_RUN"):
            self.refused(self.create(**{name: "1"}), "unattended (%s" % name)
        self.refused(self.create(CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1"), "unattended (CLAUDE_CODE_DISABLE")
        self.refused(self.create(CLAUDE_CODE_SESSION_ATTENDED="0"), "unattended (CLAUDE_CODE_SESSION_ATTENDED=0")
        self.assertFalse((self.judge.parent / "asked").exists())
        self.assertEqual(self.create(CLAUDE_CODE_SESSION_ATTENDED="1").returncode, 0)
        self.assertEqual(self.verb("--check", CLAUDE_UNATTENDED="1").returncode, 1)

    def test_words_it_does_not_read_or_that_no_reviewer_saw_are_refused(self):
        for more, why in ((("--body", "x"), "--body: a body comes from"), (("-b", "x"), "--body: a body comes from"), (("--body=x",), "--body: "),
                          (("--template", "t"), "--template: "), (("--recover", "f"), "--recover: "), (("--attach", "f"), "--attach: "),
                          (("--web",), "browser or an editor"), (("-e",), "browser or an editor"), (("--dry-run",), "publishes nothing"),
                          (("-h",), "publishes nothing"), (("-dw",), "-d… is no flag"), (("--bodysecret",), "is no flag"), (("-\nx",), "is no flag"),
                          (("--title", "again"), "given twice"), (("--draft=false",), "takes no value"), (("--base",), "needs a value"),
                          (("stray",), "takes flags alone")):
            with self.subTest(more):
                self.refused(self.create(*more), why)
        self.refused(self.verb("gh", "pr", "create", "--title", "T"), "names no body")
        self.refused(self.verb("gh", "pr", "ready", "--undo"), "publishes nothing")
        self.refused(self.verb("gh", "pr", "ready", "7", "8"), "takes one pull request")
        for words in (("pr", "merge"), ("pr",), (), ("-R", "o/r", "pr", "create"), ("api", "x")):
            self.refused(self.verb("gh", *words), "and no other call")
        self.assertEqual(self.verb("pr", "create").returncode, 2)

    def test_a_body_that_is_no_file_on_disk_is_refused(self):
        os.mkfifo(self.d / "pipe")
        for name in ("-", "/dev/stdin", str(self.d / "pipe"), str(self.d), str(self.d / "absent")):
            with self.subTest(name):
                self.refused(self.verb("gh", "pr", "create", "--fill", "-F", name), "no plain file")
        for name in ("/dev/stdin", "/proc/self/fd/0", "/dev/fd/0"):   # a file there: gh would read on from where this read ended
            with self.subTest(name + ", a file"), open(self.body, "rb") as f:
                r = subprocess.run([sys.executable, str(self.tree / "modules/wharf/bin/reviewed"), "gh", "pr", "create", "--fill", "-F", name],
                                   cwd=self.repo, env=self.env, capture_output=True, text=True, stdin=f, timeout=60)
                self.refused(r, "no plain file")
        if os.path.isdir("/dev/shm"):   # Linux's memory disk: a file there is one
            with tempfile.NamedTemporaryFile(dir="/dev/shm") as f:
                self.assertEqual(self.verb("gh", "pr", "create", "--title", "T", "-F", f.name).returncode, 0)
        (self.repo / "sub").mkdir()
        os.symlink(self.body, self.d / "link.md")
        r = self.verb("gh", "pr", "create", "--title", "T", "-F", "../../link.md", at=self.repo / "sub")   # as gh reads it: from here
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_check_prints_the_verdict_and_asks_github_nothing(self):
        for at, args in ((self.repo, ()), (self.d, (str(self.repo),))):
            r = self.verb("--check", *args, at=at)
            self.assertEqual((r.returncode, "vouches for %s" % self.tip[:9] in r.stdout), (0, True), r.stderr)
        self.says(covered=False, why="never ended")
        r = self.verb("--check")
        self.assertEqual((r.returncode, "never ended" in r.stdout), (1, True))
        self.assertEqual((self.calls(), self.rows()), ([], []))
        self.assertEqual(self.verb("--check", "a", "b").returncode, 2)
        self.says()
        self.git("config", "remote.origin.url", "work:some-one/theirs.git")   # an ssh alias: no call would pass
        r = self.verb("--check")
        self.assertEqual((r.returncode, "origin is no repository of GitHub's (if origin is an ssh alias" in r.stdout), (1, True))
        self.git("config", "remote.origin.url", GUEST)
        r = subprocess.run(["/bin/sh", "-c", 'exec "$0" "$1" --check >&-', sys.executable, str(self.tree / "modules/wharf/bin/reviewed")],
                           cwd=self.repo, env=self.env, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        r = subprocess.run([sys.executable, str(self.tree / "modules/wharf/bin/reviewed"), "--check", b"/no/caf\xe9"], cwd=self.repo,
                           env={**self.env, "PYTHONIOENCODING": "utf-8:strict"}, capture_output=True, timeout=60)   # as en_US.UTF-8 has it
        self.assertEqual((r.returncode, b"caf\\udce9 is in no git checkout" in r.stdout, r.stderr), (1, True, b""))

    def test_the_flags_are_gh_s_own(self):
        table = MODULES / "wharf/hooks/gh_reference.tsv"
        if not table.exists():
            self.skipTest("the gh gate's table is not in this checkout")
        rows = {x.split("\t")[1]: x.split("\t")[2].split() for x in table.read_text().splitlines() if x.startswith("verb\t")}
        for verb, flags in self.library().FLAGS.items():
            want = {long: (short, kind != "b") for long, short, kind in (x.split(",") for x in rows["pr " + verb])}
            want["help"] = ("h", False)   # gh's flag library answers -h too, which its reference leaves out
            self.assertEqual(flags, want, verb)

    def test_guest_repo_diff_rules_for_merge_theirs(self):
        reg = self.d / "repos.json"
        reg.write_text(json.dumps({"repos": {"guest": {"github": "Some-One/Theirs", "merge": "theirs"}}}))
        # Clean diff in a merge: theirs repo passes both create and ready
        self.assertEqual(self.create(CLAUDE_REPOS_JSON=str(reg)).returncode, 0)
        self.assertEqual(self.verb("gh", "pr", "ready", CLAUDE_REPOS_JSON=str(reg)).returncode, 0)
        for f in (self.t / "bin/calls", self.t / "logs/reviewed.jsonl"):
            f.unlink(missing_ok=True)
        local_line = "/" + "Users/qxci/projects/demo/x.py\n"
        for rel, content in (("docs/blueprints/plan.md", "# P\n"), ("docs/handoff/2026-12-27-b.md", "# B\n"),
                             (".github/ci/line", "pytest\n"), ("notes.txt", local_line),
                             ("plus.txt", "++ heading\n" + local_line), ("plus3.txt", "+++ " + local_line),
                             ("plus2.txt", "++" + local_line), ("cr.txt", "prefix\r" + local_line),
                             ("spoof.txt", "++ b/fake.py\n" + local_line), ("my file.txt", local_line),
                             ('quote"file.txt', local_line), ("back\\slash.txt", local_line), ("tab\tfile.txt", local_line)):
            with self.subTest(rel=rel):
                self.git("reset", "-q", "--hard", self.tip)
                p = self.repo / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content)
                self.git("add", rel)
                self.git("commit", "-q", "-m", "Add " + rel)
                head = self.git("rev-parse", "HEAD")
                self.git("push", "-q", "-f", "origin", BRANCH)
                self.says(tip=head)
                self.github(headRefOid=head)
                r1 = self.create(CLAUDE_REPOS_JSON=str(reg))
                self.refused(r1, rel)
                if rel == "spoof.txt":
                    self.assertNotIn("fake.py", r1.stderr)
                self.refused(self.verb("gh", "pr", "ready", CLAUDE_REPOS_JSON=str(reg)), rel)
        # textconv diff driver cannot hide local projects paths
        self.git("reset", "-q", "--hard", self.tip)
        (self.repo / ".gitattributes").write_text("*.dat diff=hide\n*.lock -diff\n")
        for name in ("a.dat", "b.lock"):
            (self.repo / name).write_text(local_line)
        self.git("config", "diff.hide.textconv", "true")
        self.git("add", ".gitattributes", "a.dat", "b.lock"); self.git("commit", "-q", "-m", "Add dat")
        lib = self.library()
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg)}):
            said = lib.guest_diff(str(self.repo), "origin/main") or ""
            self.assertTrue("a.dat" in said and "b.lock" in said, said)
        # Without wharf-runs: both check() and judge() enforce guest_refusal (including master repos and fork -R/GH_REPO)
        self.git("reset", "-q", "--hard", self.tip)
        p = self.repo / ".github/ci/line"
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text("pytest\n")
        self.git("add", ".github/ci/line"); self.git("commit", "-q", "-m", "Add ci line")
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg)}), patch.object(lib, "asking", return_value=None):
            self.assertIn(".github/ci/line", lib.check(str(self.repo)).why or "")
            # fork origin (not guest) targeting guest repo via --repo, -R, or GH_REPO
            self.git("config", "remote.origin.url", "https://github.com/my-fork/theirs.git")
            self.assertIn(".github/ci/line", lib.judge(["pr", "create", "--repo", "some-one/theirs", "--fill"], str(self.repo)).why or "")
            self.assertIn(".github/ci/line", lib.judge(["pr", "create", "-R", "some-one/theirs", "--fill"], str(self.repo)).why or "")
            for address in ("https://github.com/some-one/theirs.git", "git@" + "github.com:some-one/theirs.git"):
                self.assertIn(".github/ci/line", lib.judge(["pr", "create", "--repo", address, "--fill"], str(self.repo)).why or "")
            # --head names what is handed over, wherever this folder stands; a name that is no commit here refuses
            self.git("checkout", "-q", "--detach", "origin/main")
            for head, why in ((BRANCH, ".github/ci/line"), ("me:" + BRANCH, ".github/ci/line"), ("claude/nowhere", "does not read")):
                self.assertIn(why, lib.judge(["pr", "create", "-R", "some-one/theirs", "--head", head, "--fill"], str(self.repo)).why or "")
            self.git("checkout", "-q", BRANCH)
            with patch.dict(os.environ, {"GH_REPO": "some-one/theirs"}):
                self.assertIn(".github/ci/line", lib.judge(["pr", "create", "--fill"], str(self.repo)).why or "")
            self.git("config", "remote.origin.url", GUEST)
            # master repo without origin/HEAD or main
            self.git("branch", "-m", "main", "master")
            self.git("update-ref", "refs/remotes/origin/master", self.git("rev-parse", "master"))
            self.git("update-ref", "-d", "refs/remotes/origin/main")
            self.assertIn(".github/ci/line", lib.judge(["pr", "create", "--fill"], str(self.repo)).why or "")
            self.assertIn(".github/ci/line", lib.judge(["pr", "create", "--fill", "--base", "master"], str(self.repo)).why or "")
            # unresolvable base fails closed in a merge: theirs repo
            self.git("branch", "-m", "master", "develop")
            self.git("update-ref", "-d", "refs/remotes/origin/master")
            self.assertIn("has no base to read its change against", lib.judge(["pr", "create", "--fill"], str(self.repo)).why or "")
            self.git("branch", "-m", "develop", "main")
            self.git("update-ref", "refs/remotes/origin/main", self.git("rev-parse", "main"))
            # a pull request named: the HEAD that was read must be the one it holds
            self.git("reset", "-q", "--hard", self.tip)
            ready = ["pr", "ready", "https://github.com/some-one/theirs/pull/4"]
            for held, why in ((self.tip, None), ("0" * 40, "not the HEAD that was read")):
                with patch.object(lib, "asked", return_value={"headRefOid": held}):
                    got = lib.judge(ready, str(self.repo)).why
                    self.assertTrue(got is None if why is None else why in (got or ""), got)
                    self.assertIsNone(lib.judge([*ready, "--undo"], str(self.repo)).why)
            self.assertIn("in no checkout", lib.judge(ready, str(self.d)).why or "")
            reg.write_text("{torn")   # whose repo it is cannot be told
            self.assertIn("does not parse", lib.check(str(self.repo)).why or "")
        # Ordinary repo (no merge: theirs): .github/ci/line is allowed
        reg.write_text(json.dumps({"repos": {"guest": {"github": "Some-One/Theirs"}}}))
        self.git("reset", "-q", "--hard", self.tip)
        p = self.repo / ".github/ci/line"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("pytest\n")
        self.git("add", ".github/ci/line")
        self.git("commit", "-q", "-m", "Add ci line")
        head = self.git("rev-parse", "HEAD")
        self.git("push", "-q", "-f", "origin", BRANCH)
        self.says(tip=head)
        self.assertEqual(self.create(CLAUDE_REPOS_JSON=str(reg)).returncode, 0)


if __name__ == "__main__":
    unittest.main()
