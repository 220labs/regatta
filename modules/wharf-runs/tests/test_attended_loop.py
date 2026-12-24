"""The attended phase of build-review and `start` (attended-review-split S11): real git, a scratch config dir, registry and
logs; no reviewer, no network. Run by test_build_review.sh, or alone."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config

BRANCH = "claude/h/2026-12-24-work"
# a registry lists guest repos beside the owner's: whose a repo is, its owner says
OURS = json.dumps({"owner_account": "@Our-Org", "repos": {
    "thing": {"github": "Our-Org/thing"}, "theirs": {"github": "some-one/theirs"},
    "twin": {"github": "our-public/thing", "twin_of": "thing"}}})
GREEN = ("--fixed", "0", "--check", "green")
CLEAN = ("round", "--found", "0") + GREEN
END = ("end", "--outcome", "clean")


class AttendedLoop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.t = Path(temp.name).resolve()
        config = cls.t / "config"
        (config / "wharf-runs").mkdir(parents=True)
        (config / "home").write_text(str(ROOT) + "\n")
        (cls.t / "acct").mkdir()
        (cls.t / "gitconfig").write_text(
            "[user]\nname = test\nemail = test" + "@example.invalid" + "\n[init]\ndefaultBranch = main\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith((
            "GIT_", "CLAUDE", "DISPATCH_", "REGATTA_", "GATE_", "AUTOFINISH_", "BUILD_REVIEW_"))}
        env.update(HOME=str(cls.t / "acct"), REGATTA_CONFIG=str(config), GIT_CONFIG_GLOBAL=str(cls.t / "gitconfig"),
                   GIT_CONFIG_NOSYSTEM="1", CLAUDE_CODE_SESSION_ID="me", BUILDERCOIN_PUBLISH="off",
                   CLAUDE_REPOS_JSON=str(cls.t / "repos.json"))
        held = patch.dict(os.environ, env, clear=True)
        held.start()
        cls.addClassCleanup(held.stop)
        own_config.own(cls.t, "test_attended_loop.py")
        sys.path.insert(0, str(ROOT / "modules/regatta/hooks"))
        import common
        cls.br = common.load_source("attended_test_br", str(ROOT / "modules/wharf-runs/bin/build-review"))
        cls.common = cls.br.core()

    def setUp(self):
        (self.t / "repos.json").write_text(OURS)
        self.logs = Path(tempfile.mkdtemp(dir=self.t))
        self.repo = self.new_repo()
        for p in (patch.dict(os.environ, BUILD_REVIEW_LOG=str(self.logs / "build-review.jsonl"),
                             REVIEW_GATE_LOG=str(self.logs / "review-gate.jsonl")),
                  # an origin is an address alone here: the round ref's sync reads it as out of reach
                  patch.object(self.br, "net", return_value=(128, "no network in this suite")),
                  patch.object(self.br, "review_lane", return_value={"name": "full", "build_loop": True, "round_cap": None})):
            p.start()
            self.addCleanup(p.stop)

    def new_repo(self, main="main"):
        d = Path(tempfile.mkdtemp(dir=self.t))
        self.git("init", "-q", "-b", main, at=d)
        self.git("commit", "-q", "--allow-empty", "-m", "base", at=d)
        self.git("checkout", "-qb", BRANCH, at=d)
        self.work("app.py", "value = 1\n", at=d)
        return d

    def git(self, *args, at=None):
        p = subprocess.run(["git", "-C", str(at or self.repo), *args], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def work(self, name, text, at=None):
        ((at or self.repo) / name).write_text(text)
        self.git("add", "-A", at=at)
        self.git("commit", "-qm", "work on " + name, at=at)

    def run_verb(self, verb, *args, phase="attended", at=None):
        """(exit code, everything printed) of one call, as its own process would answer."""
        self.br._SYNCED.clear()
        out = io.StringIO()
        flag = [] if phase == "build" or verb == "start" else ["--phase", phase]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = self.br.main([verb, str(at or self.repo), *[str(a) for a in args], *flag])
        return rc, out.getvalue()

    def call(self, *args, rc=0, **kw):
        got, out = self.run_verb(*args, **kw)
        self.assertEqual(got, rc, out)
        return out

    def reviewed(self, phase="attended", at=None):
        """The line a review-gate merge logs, as far as build-review reads it."""
        d = at or self.repo
        with open(self.logs / "review-gate.jsonl", "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "phase": phase, "project": d.name,
                                "branch": BRANCH, "head": self.git("rev-parse", "HEAD", at=d)}) + "\n")

    def verdict(self, path="app.py", cls="A"):
        f = self.logs / "verdict.md"
        f.write_text("%s:1 — [S2] it answers wrong\nverdict: WRONG\nclass: %s\nevidence: input 1 gives 2\n" % (path, cls))
        return f

    def found(self, path="app.py", cls="A", fixed="1"):
        return ("round", "--verdicts", self.verdict(path, cls), "--fixed", fixed, "--check", "green")

    def record(self, name="build-review-attended.json"):
        return self.br.load(self.repo / ".git/claude" / name)

    def log(self):
        return self.br.jsonl(self.logs / "build-review.jsonl")

    def as_session(self, name):
        return patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=name)

    def at_the_cap(self, phase="attended", at=None):
        """Two rounds of real findings, each fixed: the loop is at its cap and its last fix unread."""
        for i in (2, 3):
            self.reviewed(phase, at)
            self.work("app.py", "value = %d\n" % i, at=at)
            self.call(*self.found(), phase=phase, at=at)

    # ---- the phase goes as a build's

    def test_a_loop_that_ends_clean_goes_as_a_builds_does(self):
        fix = ("work", "app.py", "value = 2\n")
        more = ("work", "more.py", "x = 1\n")
        scripts = {
            "clean at once": [("reviewed",), CLEAN, CLEAN, END],
            "a finding fixed": [("reviewed",), self.found(), END, fix, ("reviewed",), CLEAN, END],
            "moved at the cap": [("reviewed",), self.found(), fix, ("reviewed",), CLEAN, more, CLEAN, END],
            "below the bar": [("reviewed",), self.found("docs/a.md", "D"), more, CLEAN, END],
            "an uncommitted file": [("reviewed",), CLEAN, ("dirty",), END],
            "no review logged": [CLEAN, END],
            "a landing's session": [("landing",), CLEAN],
        }
        for name, steps in scripts.items():
            said = {}
            for phase in ("build", "attended"):
                d, heard = self.new_repo(), []
                if phase == "attended":
                    self.call("start", at=d)
                for step in steps:
                    if step[0] == "work":
                        self.work(*step[1:], at=d)
                    elif step[0] == "reviewed":
                        self.reviewed(phase, at=d)
                    elif step[0] == "dirty":
                        (d / "dirty.py").write_text("x")
                    elif step[0] == "landing":
                        (d / ".git/claude").mkdir(exist_ok=True)
                        (d / ".git/claude/autofinish.json").write_text('{"session": "me"}')
                    else:
                        # `--verdicts` names one file this case writes again for each script
                        if "--verdicts" in step:
                            self.verdict(*(("docs/a.md", "D") if name == "below the bar" else ()))
                        rc, out = self.run_verb(*step, phase=phase, at=d)
                        heard.append((step[0], rc, re.findall(r"--outcome (\w+)", out), "/finish reviews the move" in out))
                said[phase] = heard
            self.assertEqual(said["attended"], said["build"], name)
        self.assertEqual([r[1] for r in said["build"]], [2])   # the last script: refused in both

    def test_every_command_printed_carries_the_loops_phase(self):
        def commands(out):
            self.assertTrue(re.search(r"build-review (round|end|narrow|cap|redesign|split) ", out), out)
            for m in re.finditer(r"(build-review (?:round|end|narrow|cap|redesign|split) \S+)( --phase attended)?", out):
                self.assertTrue(m.group(2), "%s in %s" % (m.group(1), out))
        self.call("start")
        commands(self.call("narrow", rc=3))   # refused: no round yet
        self.reviewed()
        self.call(*CLEAN)
        commands(self.call(*CLEAN, rc=4))
        with self.as_session("two"):
            d = self.new_repo()
            self.call("start", at=d)
            self.at_the_cap(at=d)
            granted = self.call("narrow", at=d)
            commands(granted)
            self.assertIn("merge --phase attended", granted)
            commands(self.call(*CLEAN, rc=2, at=d))   # the narrow round's own review comes first
            self.reviewed(at=d)
            self.assertIn("(--phase attended --outcome cap)", self.call(*self.found(fixed="0"), at=d))
            commands(self.call(*CLEAN, rc=3, at=d))
        with self.as_session("three"):
            d = self.new_repo()
            self.call("start", at=d)
            self.reviewed(at=d)
            self.call(*self.found(), at=d)
            self.reviewed(at=d)
            self.call(*CLEAN, at=d)
            self.work("more.py", "x = 1\n", at=d)
            commands(self.call(*CLEAN, rc=3, at=d))   # moved at the cap
        dv = {"since": "the first round", "count_round": 3, "sessions": [], "found": [1, 1, 1], "added": [1, 2, 3],
              "trips": 1, "road_why": "a finding is an S1"}
        for road in ("ask", "split"):   # an armed hit's next line
            commands("\n".join(self.br.evidence(str(self.repo), [], dict(dv, road=road), "arm", "attended", BRANCH)))
        for hint in (self.br.hit_next(self.repo, BRANCH, "attended"), self.br.hit_next(self.repo, BRANCH, "finish")):
            self.assertEqual(hint.count(" --phase "), 1, hint)
        self.assertEqual([self.br.phase_flag(p) for p in ("build", "finish", "attended")],
                         ["", " --phase finish", " --phase attended"])

    def test_a_check_never_answered_leaves_the_loop_open_and_says_so(self):
        self.call("start")
        self.reviewed()
        self.call("round", "--found", "0", "--fixed", "0")
        for args, rc in ((CLEAN, 4), (("end", "--outcome", "clean"), 2)):
            out = self.call(*args, rc=rc)
            self.assertIn("its check is not answered, so this loop stays open and /finish reviews the branch", out)
            self.assertNotIn("round first", out)
            self.assertNotIn("after a round", out)

    def test_only_the_loops_own_verbs_take_the_word(self):
        for verb, args in (("suspect", ("--found", "0")), ("checked", ("--summary", "x")), ("cap-action", ()),
                           ("continue", ()), ("redesign", ()), ("split", ()), ("answer", ())):
            with self.assertRaises(SystemExit, msg=verb), contextlib.redirect_stderr(io.StringIO()):
                self.br.main([verb, str(self.repo), *args, "--phase", "attended"])
        self.assertEqual(self.call("show").strip(), "none")
        self.assertEqual(self.call("cap").strip(), "2")

    def test_the_record_the_log_and_the_trailers_say_the_phase(self):
        self.call("start")
        self.reviewed()
        self.call(*CLEAN)
        self.call(*END)
        self.assertEqual((self.record()["phase"], self.record()["outcome"]), ("attended", "clean"))
        self.assertIsNone(self.record("build-review.json"))
        self.assertNotIn("coverage", self.record())
        self.assertEqual([d.get("phase") for d in self.log()], ["attended"])
        marks = self.br.local_trailers(self.repo, BRANCH)
        self.assertEqual([(t["kind"], t["source"], t.get("steps")) for t in marks],
                         [("round", "attended", None), ("clean", "attended", None)])

    # ---- `start`

    def test_only_start_opens_a_loop_and_its_session_keeps_it(self):
        for step in (CLEAN, END, ("narrow",)):
            self.assertIn("build-review start", self.call(*step, rc=3 if step[0] == "narrow" else 2))
        self.assertFalse(json.loads(self.call("narrow", "--json", rc=3))["granted"])
        self.assertIsNone(self.record())
        self.assertIn("opened on %s; it reads main...HEAD" % BRANCH, self.call("start"))
        self.reviewed()
        self.call(*self.found())
        before = self.record()
        self.assertIn("open already, 1 round(s)", self.call("start"))
        self.assertEqual(self.record(), before)
        for outcome in ("cap", "held", "reviewed", "diverging"):
            self.assertIn("stays open", self.call("end", "--outcome", outcome, "--why", "q", rc=2))
        self.assertIn("stays open", self.call(*END, rc=2))
        self.assertEqual(self.record(), before)
        self.work("app.py", "value = 2\n")
        self.reviewed()
        self.call(*CLEAN)
        self.call(*END)
        self.assertIn("build-review start", self.call(*CLEAN, rc=2))   # an ended loop is no open one
        self.call("start")
        self.assertEqual(self.record()["rounds"], [])

    def test_a_dead_sessions_loop_is_replaced_and_logged(self):
        with self.as_session("dead"):
            self.call("start")
            self.reviewed()
            self.call(*self.found())
        path = self.repo / ".git/claude/build-review-attended.json"
        self.assertIn("session dead is at work", self.call("start", rc=2))   # no owner marker: its own last write
        old = time.time() - self.common.OWNER_TTL - 60
        os.utime(path, (old, old))
        self.call("start")
        self.assertEqual((self.record()["session"], self.record()["rounds"]), ("me", []))
        self.assertEqual([(d["session"], d["outcome"], d["phase"], len(d["rounds"])) for d in self.log()],
                         [("dead", "died", "attended", 1)])

    def test_the_owner_marker_says_who_is_at_work(self):
        state = self.repo / ".git/claude"
        state.mkdir()
        def marker(**kw):
            (state / self.common.OWNER_FILE).write_text(json.dumps(dict(
                {"session": "other", "branch": BRANCH, "seen": time.time()}, **kw)))
        marker()
        self.assertIn("session other is at work", self.call("start", rc=2))
        self.assertIsNone(self.record())
        for free in (dict(handover=time.time()), dict(seen=time.time() - self.common.OWNER_TTL - 60), dict(session="me")):
            marker(**free)
            with self.as_session("before"):
                self.br.save(state / "build-review-attended.json",
                             self.br.fresh_record(self.repo, BRANCH, str(self.repo), "before", "attended"))
            self.call("start")   # the marker is asked, never the other session's fresh record
            self.assertEqual(self.record()["session"], "me")

    def test_start_refuses_by_name(self):
        state = self.repo / ".git/claude"
        state.mkdir()
        def refused(words, **env):
            with patch.dict(os.environ, env):
                self.assertIn(words, self.call("start", rc=2))
            self.assertIsNone(self.record())
        refused("unattended", REGATTA_UNATTENDED="dispatch")
        refused("no CLAUDE_CODE_SESSION_ID", CLAUDE_CODE_SESSION_ID="")
        (state / "autofinish.json").write_text('{"session": "me"}')
        refused("a landing is under way")
        (state / "autofinish.json").unlink()
        (state / "finishing").write_text("")
        refused("a landing is under way")
        old = time.time() - 3 * 3600   # an abandoned one
        os.utime(state / "finishing", (old, old))
        self.git("checkout", "-q", "--detach")
        refused("on no branch")
        self.git("checkout", "-q", "main")
        refused("put the work on a branch")
        self.git("checkout", "-qb", "empty")
        refused("commit the work first")
        self.git("checkout", "-q", BRANCH)
        self.git("branch", "-m", "main", "trunk")
        refused("no main here")
        self.git("branch", "-m", "trunk", "main")
        self.git("remote", "add", "origin", "https://github.com/some-one/theirs.git")
        refused("the registry lists as its owner's")
        self.git("remote", "set-url", "origin", "https://github.com/our-org/thing.git")
        self.call("start")

    def test_origin_is_ours_by_its_owner_and_every_address(self):
        loop = self.common.load_source("attended_test_loop", str(ROOT / "modules/wharf-runs/lib/review_loop.py"))
        ours = lambda: loop.origin_ours(self.br, self.repo)
        self.assertTrue(ours())   # no remote: nothing can leave
        self.git("remote", "add", "origin", "x")
        at = "git" + "@github.com:"
        for url, want in (("https://github.com/Our-Org/thing", True), (at + "our-org/thing.git", True),
                          ("ssh://git" + "@github.com/our-public/thing.git", True), ("https://github.com/some-one/theirs", False),
                          ("https://github.com/our-org/unlisted", False), ("https://host.invalid/github.com/our-org/thing", False),
                          (str(self.t / "bare.git"), False)):
            self.git("remote", "set-url", "origin", url)
            self.assertEqual(ours(), want, url)
        self.git("remote", "set-url", "origin", "https://github.com/our-org/thing")
        self.git("remote", "set-url", "--push", "origin", "https://github.com/some-one/theirs")
        self.assertFalse(ours())
        self.git("config", "--unset", "remote.origin.pushurl")
        self.git("remote", "rename", "origin", "upstream")
        self.assertTrue(ours())
        (self.t / "repos.json").write_text("{torn")
        self.assertFalse(ours())

    # ---- the slice

    def test_the_change_is_read_against_the_repos_main(self):
        d = self.new_repo("master")
        self.assertEqual(self.br.base_ref(d, d), "main")   # nothing names another: as before
        self.git("remote", "add", "origin", "https://github.com/our-org/thing.git", at=d)
        self.git("update-ref", "refs/remotes/origin/master", "master", at=d)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/gone", at=d)
        self.assertEqual(self.br.base_ref(d, d), "main")   # a dangling origin/HEAD names nothing
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master", at=d)
        self.assertIn("it reads origin/master...HEAD", self.call("start", at=d))
        self.git("branch", "main", "master", at=d)
        self.assertEqual(self.br.base_ref(d, d), "main")   # a main of its own goes first
        self.git("update-ref", "refs/remotes/origin/main", "master", at=d)
        self.assertEqual(self.br.base_ref(d, d), "origin/main")

    def test_main_brought_in_leaves_the_slice_the_branchs_own(self):
        for bring in (("merge", "-q", "--no-edit"), ("rebase", "-q")):
            self.repo = self.new_repo()
            self.call("start")
            self.reviewed()
            self.call(*CLEAN)
            self.git("checkout", "-q", "main")
            self.work("theirs.py", "y = 1\n")
            self.git("checkout", "-q", BRANCH)
            self.git(*bring, "main")
            self.assertIn("it reads main...HEAD", self.call("start"))
            self.assertEqual(self.git("diff", "--name-only", "main...HEAD"), "app.py")
            self.call(*END)   # main's own commits are no move of the branch's

    # ---- the readers beside it

    def test_an_attended_clean_end_ends_no_build(self):
        br = self.br
        split = {"kind": "split", "sha": "a", "from": "S1", "step": "S2", "doc": "docs/x.md"}
        clean = {"kind": "clean", "sha": "b", "source": "attended", "session": "me"}
        self.assertEqual(br.standing_split([split, clean]), split)
        build = {"kind": "round", "sha": "c", "source": "build", "steps": "S1", "doc": "docs/x.md"}
        done = dict(build, kind="clean", sha="d")
        fix = dict(build, sha="e")
        mine = {"kind": "round", "sha": "f", "source": "attended"}
        # a build's fix round after an attended clean end is still the work its first round began
        self.assertEqual(br.work_start([build, done, mine, clean, fix]), 0)
        self.assertEqual(br.next_step([mine, clean, done]), br.step_of(done))
        # an attended loop after a build's reviews the same work
        self.assertEqual(br.work_start([build, done], "attended"), 0)
        self.assertEqual(br.work_start([build, done, mine]), 0)
        with patch.object(br, "_recorded_at", side_effect=lambda wt, t: t and t["sha"]):
            self.assertEqual(br.work_after_at(self.repo, [build, done, mine, clean], 4), "d")
        with patch.object(br, "local_trailers", return_value=[mine, clean]):
            self.assertIsNone(br._round_ref_trace(self.repo, self.repo, BRANCH, [mine, clean], True))
        # on the real ref: the attended loop, then a build's own round, whose record it never was
        self.call("start")
        self.reviewed()
        self.call(*CLEAN)
        self.call(*END)
        self.reviewed("build")
        self.assertIn("round 1 of 2", self.call(*CLEAN, phase="build"))
        self.assertEqual(self.record()["outcome"], "clean")

    def test_compare_leaves_the_loops_out(self):
        row = {"project": "p", "branch": BRANCH, "started": 1797000000, "ended": 1797000100, "outcome": "clean",
               "rounds": [{"round": 1, "at": 1797000050, "found": 1, "fixed": 1, "reviewers": ["reviewer-high"], "check": "green"}]}
        gate = {"project": "p", "branch": BRANCH, "findings": {"S2": 1}, "wrong": {"S2": 1}}
        stamp = lambda s: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(s))
        def said(attended):
            br_lines = [dict(row, session="b")] + [dict(row, session="a", phase="attended"), {
                "kind": "diverge", "mode": "arm", "phase": "attended", "project": "p", "branch": BRANCH, "session": "a",
                "started": 5, "round": 2}] * attended
            rg_lines = [dict(gate, ts=stamp(1797000040), phase="build")] + [
                dict(gate, ts=stamp(1797000200), phase="attended")] * attended
            for name, lines in (("build-review", br_lines), ("review-gate", rg_lines)):
                (self.logs / (name + ".jsonl")).write_text("".join(json.dumps(x) + "\n" for x in lines))
            got = []
            for args in (["compare"], ["compare", "--json"], ["compare", "--utility"], ["compare", "--utility", "--json"]):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(self.br.main(args + ["--logs", str(self.logs)]), 0)
                got.append(out.getvalue())
            return got
        self.assertEqual(said(1), said(0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
