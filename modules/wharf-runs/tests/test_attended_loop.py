"""The attended phase of build-review, `start` (attended-review-split S11), its stop (S12) and its text, `prompt` (S13), and its credit (S3): real git, a scratch config dir, registry and
logs; no reviewer, no network. Run by test_build_review.sh, or alone."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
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
        cls.REAL_LANE = staticmethod(cls.br.review_lane)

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
        flag = [] if phase == "build" or verb in ("start", "prompt") else ["--phase", phase]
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
            "a cap, past its narrow round": [("reviewed",), self.found(), fix, ("reviewed",), self.found(),
                                             ("work", "app.py", "value = 3\n"), ("narrow",), CLEAN,
                                             ("end", "--outcome", "cap"), CLEAN],
            "held, then its session's next round": [
                ("reviewed",), self.found(fixed="0"), ("end", "--outcome", "held", "--why", "q"),
                ("work", "app.py", "value = 5\n"), ("reviewed",), CLEAN, END],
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

    def test_a_check_never_answered_has_a_held_end_and_says_so(self):
        self.call("start")
        self.reviewed()
        for args, rc in ((("round", "--found", "0", "--fixed", "0"), 0), (CLEAN, 4), (END, 2)):
            out = self.call(*args, rc=rc)
            self.assertIn("its check is not answered: end it held (build-review end %s --phase attended --outcome held" % self.repo,
                          out)
            self.assertNotIn("round first", out)
            self.assertNotIn("after a round", out)
        self.assertIn("next round goes on in this loop", self.call("end", "--outcome", "held", "--why", "its check is owed"))
        self.call(*CLEAN)
        self.call(*END)

    def test_a_held_loop_at_its_cap_takes_its_green_and_no_more(self):
        for owed in (True, False):
            self.repo = self.new_repo()
            with self.as_session("one"):
                self.call("start")
                self.reviewed()
                self.call(*self.found())
                self.work("app.py", "value = 5\n")
                self.reviewed()
                self.call(*(("round", "--found", "0", "--fixed", "0") if owed else self.found(fixed="0")))
                out = self.call("end", "--outcome", "held", "--why", "q") + self.start_as("one", rc=2)
                self.assertEqual(out.count("next round goes on"), 2 if owed else 0, out)
                self.assertEqual("next build-review round goes on" in self.call("narrow", rc=3), owed)
                if owed:
                    self.call("round", "--found", "0", "--fixed", "0", "--check", "red", rc=3)
                    tip = self.git("rev-parse", "HEAD").strip()
                    self.work("app.py", "value = 6\n")   # no longer the code round 2 read
                    self.call(*CLEAN, rc=3)
                    self.assertIn("goes on where the cap leaves one", self.call(*END, rc=2))
                    self.assertNotIn("next round goes on", self.start_as("one", rc=2))
                    self.git("reset", "-q", "--hard", tip)
                    self.call(*CLEAN, "--left", "1", rc=3)
                    self.assertIn("round 3, the green round 2 owed", self.call(*CLEAN))
                    self.call(*END)
                else:
                    self.call(*CLEAN, rc=3)
            self.start_as("two", rc=0 if owed else 2)

    def test_an_item_left_owes_no_green(self):
        with self.as_session("one"):
            self.call("start")
            self.reviewed()
            self.assertNotIn("nothing found", self.call("round", "--found", "0", "--fixed", "0", "--left", "1"))
            self.assertIn("goes on where the cap leaves one", self.call(*END, rc=2))

    def test_a_held_loop_never_goes_on_past_anothers_stop(self):
        on, cap, own = ("continue session=two by=user source=attended", "stop session=two source=attended outcome=cap",
                        "stop session=one source=attended outcome=held")
        for lines in ((on, cap), (cap, own)):   # the second as a replay may order them
            self.repo = self.new_repo()
            with self.as_session("one"):
                self.call("start")
                self.reviewed()
                self.call(*CLEAN)
                self.call("end", "--outcome", "held", "--why", "q")
            for line in lines:
                self.br.append(self.repo, BRANCH, "elsewhere", line)
            with self.as_session("one"):
                for args in (CLEAN, END, ("end", "--outcome", "held")):
                    self.assertIn("another loop stopped", self.call(*args, rc=2))
                for out in (self.call("narrow", rc=3), self.call("start", rc=2)):
                    self.assertNotIn("round goes on", out)
                self.assertIn("session two's, ended cap", out)   # every stop that stands is named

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
        for outcome in ("reviewed", "asked", "land-split", "fixed-at-cap"):
            self.assertIn("ends clean, cap, held, diverging, never " + outcome, self.call("end", "--outcome", outcome, rc=2))
        self.assertIn("no armed hit", self.call("end", "--outcome", "diverging", rc=2))
        self.assertIn("or end cap or held", self.call(*END, rc=2))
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
        self.call("start")

    def test_origin_is_ours_by_its_owner_and_every_address(self):
        loop = self.common.load_source("attended_test_loop", str(ROOT / "modules/wharf-runs/lib/review_loop.py"))
        ours = lambda: loop.origin_ours(self.br, self.repo)
        self.assertTrue(ours())   # no remote: nothing can leave
        self.git("remote", "add", "origin", "x")
        at = "git" + "@github.com:"
        for url, want in (("https://github.com/Our-Org/thing", True), (at + "our-org/thing.git", True), (at + "/our-org/thing.git", True),
                          ("ssh://git" + "@github.com/our-public/thing.git", True), ("https://github.com/some-one/theirs", False),
                          ("https://github.com/our-org/unlisted", False), ("https://host.invalid/github.com/our-org/thing", False),
                          (str(self.t / "bare.git"), False)):
            self.git("remote", "set-url", "origin", url)
            self.assertEqual(ours(), want, url)
        self.git("remote", "set-url", "origin", "https://github.com/our-org/thing")
        self.git("remote", "set-url", "--push", "origin", "https://github.com/some-one/theirs")
        self.assertFalse(ours())
        fetched = lambda: loop.origin_ours(self.br, self.repo, fetch=True)   # `reviewed`'s: a mirror makes our repo no guest's
        self.assertTrue(fetched())
        self.assertTrue(json.loads(self.handoff("--json")[1])["ours"])
        self.git("config", "--unset", "remote.origin.pushurl")
        self.git("config", "--add", "remote.origin.url", "https://github.com/some-one/theirs")   # git reads the first of two
        self.assertEqual((ours(), fetched()), (False, True))
        self.git("config", "--replace-all", "remote.origin.url", "https://github.com/our-org/thing")
        self.git("remote", "rename", "origin", "upstream")
        self.assertTrue(ours())
        (self.t / "repos.json").write_text("{torn")
        self.assertFalse(ours())

    # ---- the text

    def text_for(self, origin=None, at=None):
        """The text for this session, an ORIGIN on GitHub given first."""
        if origin:
            self.git("remote", "add", "origin", "https://github.com/%s.git" % origin, at=at)
            self.git("update-ref", "refs/remotes/origin/main", "main", at=at)
        return self.call("prompt", at=at)

    def test_the_text_is_a_builds_loop_and_none_of_its_ends(self):
        values = {k: "V" for k in ("brief", "p_check", "p_review", "rv_answer", "rv_cap", "rv_file", "rv_gate", "rv_main", "rv_route")}
        with patch.object(sys, "stdin", io.StringIO(json.dumps(values))):
            build = self.call("prompt", "--mode", "build")
        text = self.call("prompt")
        for same in ("`verdict: WRONG` only for a defect this branch's diff brings in", "`class: A|B|C|D`",
                     "at most the diff's cap from", "one narrow round over the fix is granted", "wharf-runs/build-review-bar",
                     "finish the wrap-up before the last whole review", "spawn one fresh reviewer-high"):
            self.assertIn(same, build)
            self.assertIn(same, text)
        plain = text.replace("never a new dispatch", "")
        for path in (str(self.repo), str(ROOT)):   # a checkout may be named for one of these words
            plain = plain.replace(path, "/x")
        for ends in ("build-review prepare", "build-review park", "build-review redesign", "build-review split", "dispatch",
                     "hand-over line", "WAITING line", "brief's steps", "prose-only", "landing-brief.md", "D-item", "D11",
                     "exits 6", "coverage", "--phase build"):
            self.assertNotIn(ends, plain)
        self.assertNotRegex(text, r"@[a-z_]+@|\[(build|attended|ours|guest|finish|publish)")
        order = [text.index(w) for w in ("its title and its body to two files", "Commit all of it", "build-review start", "Then each round (b)",
                                         "(c) when", "(d) run", "(e) record", "Then (f)", "--outcome cap", "--go-on '<their words>'")]
        self.assertEqual(order, sorted(order))
        for user in ("tell the user which findings are open and why the loop stopped", "only on the user's word"):
            self.assertIn(user, text)

    def test_every_command_the_text_prints_parses(self):
        gate = self.common.load_source("attended_test_gate", str(ROOT / "modules/wharf/bin/review-gate"))

        class Parsed(Exception):
            pass

        real = argparse.ArgumentParser.parse_args

        def stop(parser, args=None, namespace=None):
            raise Parsed(real(parser, args, namespace))

        for origin in ("our-org/thing", "some-one/theirs"):
            self.repo = self.new_repo()
            text, seen = self.text_for(origin), []
            for line in re.findall(r"`(/[^`]*/(?:build-review|review-gate) [^`]+)`", text):
                words = shlex.split(re.sub(r"<[^>]*>", "1", line).replace("green|red", "green"))
                if words[1:] == ["round"]:   # the verb by its name, no command
                    continue
                name, args = os.path.basename(words[0]), words[1:]
                with self.subTest(line=line), patch.object(argparse.ArgumentParser, "parse_args", stop), \
                        patch.object(sys, "argv", words), self.assertRaises(Parsed) as got:
                    self.br.main(args) if name == "build-review" else gate.main()
                a = got.exception.args[0]
                verb = a.verb if name == "build-review" else a.cmd
                seen.append(verb)
                if verb != "start":
                    self.assertEqual(a.phase, "attended", line)
                if name == "build-review":
                    self.assertEqual(a.worktree, str(self.repo), line)
                else:
                    self.assertEqual((a.base, a.repo), ("origin/main", str(self.repo)), line)   # from any folder
            self.assertEqual(set(seen), {"start", "cap", "round", "narrow", "end", "plan", "merge"})

    def test_the_check_is_ci_where_origin_is_ours_and_the_repos_own_in_a_guest_clone(self):
        words = lambda wt: ("bin/check %s --ci --ci-no-merge --out" % wt, "/finish skips its own review where this loop ended clean",
                            "run the repository's own test command", "nothing reviews after this loop")
        for origin, ours in ((None, True), ("our-org/thing", True), ("some-one/theirs", False)):
            self.repo = self.new_repo()
            text = self.text_for(origin)
            self.assertEqual([w in text for w in words(self.repo)], [ours, ours, not ours, not ours], origin)
            lines = [shlex.split(re.sub(r"<[^>]*>", "1", x)) for x in re.findall(r"`cd %s && (/[^`]*/reviewed [^`]+)`" % re.escape(shlex.quote(str(self.repo))), text)]
            # what publishes, a guest's alone, each in the loop's own checkout wherever the shell stands
            self.assertEqual(len(lines), len(re.findall(r"/reviewed gh", text)), origin)
            self.assertEqual([x[1:4] for x in lines], [] if ours else [["gh", "pr", "create"], ["gh", "pr", "ready"]], origin)
            for x in lines:
                self.common.load_source("attended_test_reviewed", str(ROOT / "modules/wharf/lib/reviewed.py")).read(x[3], x[4:])

    def test_the_text_of_our_repo_with_a_mirror_sends_it_to_finish_as_reviewed_does(self):
        self.git("remote", "add", "origin", "https://github.com/our-org/thing.git")
        self.git("remote", "set-url", "--push", "origin", "https://mirror.example/thing.git")
        text = self.text_for()
        self.assertIn("run the repository's own test command", text)   # nothing of the loop's goes to the mirror
        self.assertIn("/finish skips its own review where this loop ended clean", text)
        self.assertNotIn("bin/reviewed", text)
        self.assertTrue(json.loads(self.handoff("--json")[1])["ours"])
        for said, there in (("The work's branch is a `claude/*` one", True), ("Leave the brief on the branch", True), ("Then mark done each plan step", True), ("remove a finished brief", False)):
            self.assertEqual(said in text, there, said)   # /finish reads the brief and its steps
        self.call("start")
        self.assertIn("/finish reviews the branch either way", self.call("end", "--outcome", "held", "--why", "q"))
        self.assertNotIn("not ours", self.br.move_reader(str(self.repo), "thing", "HEAD", "origin/main", "attended"))

    def test_a_finished_step_is_marked_after_a_clean_end_in_this_checkout(self):
        text = self.text_for("our-org/thing")
        keel = re.search(r"`(/\S+/keel) (step [^`]+)`", text)
        self.assertLess(text.index("--outcome clean"), keel.start())
        self.assertLess(text.index("Leave the brief on the branch"), text.index("build-review start"))
        for said in ("after any other end leave them open", "mark the finished steps as after a clean end, then /finish"):
            self.assertIn(said, text)
        doc = self.repo / "plan-2026-12-20.md"
        doc.write_text("# P\n\n## Action plan\n\n- **S1 — a** — b · session `worker` | project `thing` | — · after: —"
                       " · lines: 10 · status: not started\n", encoding="utf-8")
        words = keel[2].replace("<doc>", doc.name).replace("<S>", "S1").replace("<branch>", "claude/w")
        r = subprocess.run([sys.executable, keel[1], *shlex.split(words)], cwd=self.t, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)   # from another folder
        self.assertIn("status: done", doc.read_text(encoding="utf-8"))
        self.assertNotIn(" step /", self.text_for("some-one/theirs", at=self.new_repo()))

    def test_the_roads_the_text_waits_on_are_open_at_a_cap_of_one(self):
        text = self.call("prompt")
        for said in ("an UNRUN line above it names a command to run", "INTERRUPTED and PENDING are no verdict",
                     "no round is recorded before its check answers", "ask them before you record the round",
                     "never the answer as it was written, with no client, person or private name",
                     "leave those items out of (c) and of the round's counts", "a `DONE n/m` only where n is m",
                     "or none at all, means the check is run by hand as AGENTS.md says, its result this round's green or red",
                     "add what they decide to the intent file", "their later answer goes into the intent file too",
                     "on it alone add what they decide to the intent file"):
            self.assertIn(said, text)
        held = ("end", "--outcome", "held", "--why", "q")
        one = {"name": "small", "build_loop": True, "round_cap": 1}
        with patch.object(self.br, "review_lane", return_value=one):
            for road in ("unanswered", "asked", "waiting"):
                with self.subTest(road=road), self.as_session(road):
                    self.repo = self.new_repo()
                    self.call("start")
                    self.reviewed()
                    if road == "unanswered":   # nothing real, a small fix in passing: recorded once, with its green
                        self.work("app.py", "value = 2\n")
                        self.call(*CLEAN)
                        self.call(*END)
                        continue
                    if road == "asked":   # fixed and checked before the record: the narrow round is granted
                        self.work("app.py", "value = 2\n")
                        self.assertIn("one narrow round over the fix is granted", self.call(*self.found()))
                        self.call("narrow")
                        self.reviewed()
                        self.call(*CLEAN)
                        self.call(*END)
                        continue
                    self.call(*self.found(fixed="0"), "--left", "1")
                    self.call(*held)
                    self.call(*CLEAN, rc=3)
                    self.assertIn("attended loop opened", self.call("start", "--go-on", "use the first form"))

    def test_the_text_reads_the_repos_main_from_any_folder(self):
        self.assertNotIn(" fetch ", self.call("prompt"))   # no remote: nothing to fetch
        (self.repo / "sub").mkdir()
        self.assertEqual(self.call("prompt", at=self.repo / "sub"), self.call("prompt"))
        self.assertIn("git diff main...HEAD", self.call("prompt"))
        self.git("update-ref", "refs/remotes/origin/main", "main")   # left over from a remote that is gone
        self.assertNotIn(" fetch ", self.call("prompt"))
        self.git("remote", "add", "origin", "https://github.com/our-org/thing.git")
        text = self.call("prompt")
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        new = self.call("prompt")   # origin's main never fetched here: the base `start` reads, and the text again after a fetch
        self.assertIn("fetch origin +refs/heads/main:refs/remotes/origin/main` (never fetched here: where that brings "
                      "origin/main, print this text again", new)
        self.assertIn("git diff main...HEAD", new)
        self.assertNotIn("git diff origin/main", new)
        self.assertIn("main...HEAD", self.call("start"))
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.assertIn("run `git -C %s fetch origin +refs/heads/main:refs/remotes/origin/main` so that origin/main is current"
                      % self.repo, text)
        self.assertIn("git diff origin/main...HEAD", text)
        d = self.repo.rename(self.repo.with_name(self.repo.name + " it's"))
        self.assertIn("build-review start %s`" % shlex.quote(str(d)), self.call("prompt", at=d))

    def test_no_text_is_refused_by_name(self):
        plain = Path(tempfile.mkdtemp(dir=self.t))
        self.assertIn("%s is no git checkout" % plain, self.call("prompt", rc=2, at=plain))
        real = self.common.tool
        with patch.object(self.common, "tool", side_effect=lambda n: None if n == "review-gate" else real(n)):
            self.assertIn("review-gate is not installed here", self.call("prompt", rc=2))
        with patch.object(self.br, "core", return_value=None):
            self.assertIn("core does not load", self.call("prompt", rc=2))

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

    # ---- a stop, and the user's go-on

    def refs_words(self, at=None):
        """The kind each commit of the branch's round ref says, oldest first, a `replayed-` one as written."""
        return re.findall(r"^Build-review: (\S+)", self.git(
            "log", "--reverse", "--format=%B", "refs/build-review/" + BRANCH, at=at), re.M)

    def stop(self, outcome="held", who="one", at=None):
        """A loop of session WHO that ends OUTCOME over a finding it left."""
        with self.as_session(who):
            self.call("start", at=at)
            self.reviewed(at=at)
            self.call(*self.found(fixed="0"), at=at)
            return self.call("end", "--outcome", outcome, "--why", "q", at=at)

    def start_as(self, who, *args, rc=0, at=None):
        with self.as_session(who):
            return self.call("start", *args, rc=rc, at=at)

    def age(self, at=None):
        """The open record's last write, past what makes its session one at work."""
        old = time.time() - self.common.OWNER_TTL - 60
        os.utime((at or self.repo) / ".git/claude/build-review-attended.json", (old, old))

    def online(self):
        """Origins that are folders here do answer: the suite's stand-in for no network, lifted."""
        real = subprocess.run
        def net(wt, *args):
            r = real(["git", "-C", str(wt), *args], capture_output=True, text=True, timeout=60)
            return r.returncode, r.stderr.strip()
        return patch.object(self.br, "net", side_effect=net)

    def pair(self, branch=BRANCH):
        """Two clones of one origin, which each names by an address of ours that git rewrites to the folder."""
        bare = Path(tempfile.mkdtemp(dir=self.t)) / "o.git"
        self.git("clone", "-q", "--bare", str(self.repo), str(bare))
        out = [self.repo, Path(tempfile.mkdtemp(dir=self.t)) / "far"]
        self.git("clone", "-q", "-b", BRANCH, str(bare), str(out[1]))
        for d in out:
            self.git("config", "url.%s.insteadOf" % bare, "https://github.com/our-org/thing.git", at=d)
            self.git("config", "remote.origin.url", "https://github.com/our-org/thing.git", at=d)
            self.git("config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*", at=d)
            if branch != BRANCH:
                self.git("branch", "-m", branch, at=d)
        return out

    def test_a_stop_stands_until_the_users_word(self):
        for outcome in ("cap", "held"):
            self.repo = self.new_repo()
            self.assertIn("--go-on '<their words>'", self.stop(outcome))
            mark = self.br.local_trailers(self.repo, BRANCH)[-1]
            self.assertEqual([mark.get(k) for k in ("kind", "session", "source", "outcome")], ["stop", "one", "attended", outcome])
            self.assertNotIn("cap", self.refs_words())   # a build's park counts those
            before = self.record()
            self.assertIn("session one's, ended %s and nobody answered it" % outcome, self.start_as("two", rc=2))
            own = self.start_as("one", rc=2)   # nor its own session's
            self.assertIn("--go-on '<their words>'", own)
            self.assertEqual("next round goes on" in own, outcome == "held")
            with self.as_session("one"):
                self.assertIn("next build-review round goes on" if outcome == "held" else "after a stop, only with --go-on",
                              self.call("narrow", rc=3))
            self.assertEqual(self.record(), before)
            self.assertIn("attended loop opened", self.start_as("two", "--go-on", "yes, one more"))
            self.assertEqual((self.record()["session"], self.record()["rounds"]), ("two", []))
            mark = self.br.local_trailers(self.repo, BRANCH)[-1]
            self.assertEqual([mark.get(k) for k in ("kind", "session", "by", "source")], ["continue", "two", "user", "attended"])
            # answered, then a round, then no record: the answer still stands (loop 3)
            self.reviewed()
            with self.as_session("two"):
                self.assertIn("round 1 of 2", self.call(*CLEAN))
            (self.repo / ".git/claude/build-review-attended.json").unlink()
            self.start_as("three")

    def test_what_lifts_a_stop(self):
        stop = {"kind": "stop", "source": "attended", "outcome": "held"}
        cap = {"kind": "cap", "source": "build"}
        lifts = [{"kind": k} for k in ("clean", "land", "split", "continue")] + [{"kind": "continue", "by": "user"}]
        never = [{"kind": k} for k in ("round", "park", "redesign-auto", "approach", "road", "replayed", "dispatched")] + [
            {"kind": "round", "source": "finish"}, {"kind": "continue", "by": "rule"}, {"kind": "cap", "source": "finish"}]
        for s in (stop, cap):
            for after in never:
                self.assertEqual(self.br.open_stops([s, after]), [s], after)
            for after in lifts:
                self.assertEqual(self.br.open_stops([s, after]), [], after)
                self.assertEqual(self.br.open_stops([after, s])[-1:], [s])
        self.assertEqual(self.br.open_stops([{"kind": "cap", "source": "finish"}]), [])
        self.assertEqual(self.br.open_stops(None), [])

    def test_a_cap_met_by_a_build_stops_an_attended_loop_too(self):
        self.at_the_cap(phase="build")
        self.call("end", "--outcome", "cap", phase="build")
        self.assertIn("a build's loop on %s, session me's, ended cap" % BRANCH, self.start_as("two", rc=2))
        self.br.append(self.repo, BRANCH, "answered", "park-taken session=own from=me")
        self.assertIn("the round its owner's answer started has not ended clean", self.start_as("two", rc=2))
        self.br.append(self.repo, BRANCH, "parked, landed", "land session=me by=park")
        self.start_as("two")

    def test_a_held_stop_outlives_a_landings_round_and_its_own(self):
        self.stop()
        self.reviewed("finish")
        with self.as_session("fin"):
            self.call(*self.found(fixed="0"), phase="finish")   # a held stop holds no landing
            self.call("end", "--outcome", "held", "--why", "q", phase="finish")
        self.assertIn("ended held", self.start_as("two", rc=2))
        self.work("app.py", "value = 9\n")
        self.reviewed()
        with self.as_session("one"):
            self.assertIn("round 2 of 2", self.call(*CLEAN))   # goes on in its loop
            self.assertIn("open already, 2 round(s)", self.call("start"))
        self.assertIn("session one is at work", self.start_as("two", rc=2))
        self.age()
        self.assertIn("ended held", self.start_as("two", rc=2))
        self.assertEqual(self.record()["session"], "one")
        with self.as_session("one"):
            self.call(*END)
        self.start_as("two")

    def test_an_armed_hit_is_the_users(self):
        def commands(out):
            found = re.findall(r"build-review (\w+) \S+( --phase attended)?", out)
            self.assertTrue([v for v, _ in found if v == "end"], out)
            self.assertEqual({v for v, flag in found if not flag}, {"start"}, out)
        real = self.br.diverge_limit
        arm = patch.object(self.br, "diverge_limit", side_effect=lambda k: "arm" if k.endswith("diverge-mode") else real(k))
        arm.start()
        self.addCleanup(arm.stop)
        big = "".join("x%d = 1\n" % i for i in range(400))
        for phase in ("build", "attended"):
            self.repo = self.new_repo()
            if phase == "attended":
                self.call("start")
            self.reviewed(phase)
            self.call(*self.found(), phase=phase)
            self.work("big.py", big)
            self.reviewed(phase)
            out = self.call(*self.found(fixed="0"), phase=phase, rc=0 if phase == "build" else 5)
            if phase == "build":   # a build's first trip goes on by rule, and that hit is open to nobody
                self.assertIn("by D11-B's rule", out)
                self.start_as("two")
        commands(out)
        hit = self.br.local_trailers(self.repo, BRANCH)[-1]
        self.assertEqual((hit["armed"], hit["road"]), ("B", "ask"))
        for again in (("round", "--found", "0") + GREEN, ("narrow",), END, ("end", "--outcome", "cap")):
            commands(self.call(*again, rc={"round": 5, "narrow": 3}.get(again[0], 2)))
        self.assertIn("end it first", self.call("start", "--go-on", "on", rc=2))
        self.assertIn("holds a landing", self.call("end", "--outcome", "diverging", "--why", "q"))
        before, words = self.record(), self.refs_words()
        self.assertEqual(self.run_verb("continue", phase="build")[0], 2)
        for verb in ("continue", "answer", "split", "redesign"):
            rc, out = self.run_verb(verb, phase="build")
            self.assertEqual((rc, "--go-on '<their words>'" in out, "build-review redesign" in out), (2, True, False), out)
        title, doc = self.br.hit_title(BRANCH, hit["sha"]) + ":", self.repo / "éther.md"
        self.work("éther.md", "# Q\n\n%s what the rule saw\n" % title)   # an unattended landing asked already
        with patch.object(self.br, "doc_items", side_effect=lambda wt, p: ("x", [{"id": "D4", "title": title}] if p == doc else [], None)):
            self.assertIn("build-review redesign", self.br.hit_next(str(self.repo), BRANCH, "finish"))
            self.assertIn("nobody answered it (D4 in éther.md asks the owner about it already)", self.start_as("two", rc=2))
        with patch.object(self.br, "written_item", return_value=("x.md", "D4", True)):
            out = self.start_as("two", rc=2)
            self.assertIn("D4 in x.md, the owner's question about it, is answered: build-review answer", out)
            self.assertNotIn("armed rule and nobody", out)
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.assertEqual((self.record(), self.refs_words()), (before, words))
        self.reviewed("finish")
        with self.as_session("fin"):
            for again in (self.call(*CLEAN, phase="finish", rc=5), self.call("end", "--outcome", "held", phase="finish", rc=2)):
                self.assertIn("build-review start %s --go-on" % self.repo, again)
                self.assertIn("--phase finish --outcome diverging", again)
                self.assertNotIn("redesign", again)
            self.call("end", "--outcome", "diverging", "--why", "an attended hit", phase="finish")
            for verb in ("continue", "redesign"):   # nor by the landing's record, or a D-item, of the user's hit
                rc, out = self.run_verb(verb, phase="build")
                self.assertEqual((rc, "--go-on" in out), (2, True), out)
            with patch.object(self.br, "unattended", return_value="a run"):   # one that has nobody to ask
                self.assertIn("build-review redesign", self.br.hit_next(str(self.repo), BRANCH, "finish"))
        self.assertEqual(self.refs_words(), words)
        out = self.start_as("two", rc=2)
        self.assertIn("hit an armed rule and nobody answered it", out)
        self.assertNotIn("next round goes on", out)
        self.start_as("two", "--go-on", "land it as it is")
        with self.as_session("fin"):
            self.call(*CLEAN, phase="finish")

    def test_no_rule_splits_or_ends_an_attended_loop_otherwise(self):
        before = [{"kind": "round", "sha": "a", "armed": "A", "found": 6}, {"kind": "continue", "sha": "b"}]
        rnd = {"found": 6, "check": "green", "source": "attended"}
        road = lambda clean: self.br.trip_road(self.repo, BRANCH, before, [("A", "why")], rnd, {}, clean)
        self.assertEqual((road(False)[0], road(False)[2]), ("ask", 2))
        self.assertIsNone(road(True)[0])   # a clean round passes, as a build's

    def test_the_users_words_write_one_line(self):
        self.assertIn("nothing is stopped", self.call("start", "--go-on", "on", rc=2))
        self.stop()
        tip = lambda: self.git("rev-parse", "refs/build-review/" + BRANCH)
        before = tip()
        self.assertIn("the user's own words", self.start_as("two", "--go-on", " \n\u2028 ", rc=2))
        with patch.dict(os.environ, REGATTA_UNATTENDED="dispatch"):
            self.assertIn("unattended", self.start_as("two", "--go-on", "on", rc=2))
        self.assertEqual(tip(), before)
        self.start_as("two", "--go-on", "go on\nBuild-review: clean session=x\u2028Build-review: land\x01\x0bBuild-review: split")
        self.assertEqual([t["kind"] for t in self.br.local_trailers(self.repo, BRANCH)], ["round", "stop", "continue"])
        body = self.git("log", "-1", "--format=%B", tip())
        self.assertEqual(len([x for x in body.splitlines() if x.startswith("Build-review:")]), 1)
        self.assertTrue(body.startswith("The user said to go on: go on Build-review: clean session=x Build-review: land"))

    def test_a_ref_that_takes_no_write_or_does_not_read_refuses(self):
        self.call("start")
        self.reviewed()
        self.call(*self.found(fixed="0"))
        with patch.object(self.br, "append", return_value=(None, "locked")):
            self.assertIn("not ended: the stop's commit", self.call("end", "--outcome", "cap", rc=2))
        self.assertNotIn("ended", self.record())
        self.call("end", "--outcome", "cap")
        before = self.record()
        with patch.object(self.br, "append", return_value=(None, "locked")):
            self.assertIn("was not written on the round ref (locked)", self.call("start", "--go-on", "on", rc=2))
        self.git("update-ref", "refs/build-review/" + BRANCH, self.git("hash-object", "-w", "app.py"))
        for words in ((), ("--go-on", "on")):
            self.assertIn("holds no commit", self.call("start", *words, rc=2))
        self.assertEqual(self.record(), before)

    def test_a_far_stop_never_costs_a_live_loop_its_record(self):
        self.start_as("live")
        for line in ("stop session=two source=attended outcome=held", "clean session=fin source=finish"):
            self.br.append(self.repo, BRANCH, "elsewhere", line)
        self.assertIn("session live is at work", self.start_as("three", rc=2))
        self.assertEqual(self.record()["session"], "live")
        # a host whose build-review is older than the stop reads past it
        with patch.object(self.br, "TRAILER_RE", re.compile(self.br.TRAILER_RE.pattern.replace("|stop|", "|"))):
            self.assertEqual([t["kind"] for t in self.br.local_trailers(self.repo, BRANCH)], ["clean"])

    def test_a_stop_is_met_in_another_worktree(self):
        self.stop("cap")
        self.git("checkout", "-q", "main")
        other = Path(tempfile.mkdtemp(dir=self.t)) / "wt"
        self.git("worktree", "add", "-q", str(other), BRANCH)
        self.assertIn("ended cap", self.start_as("two", rc=2, at=other))
        self.start_as("two", "--go-on", "on", at=other)

    def test_a_stop_is_met_in_another_clone_of_a_claude_branch(self):
        near, far = self.pair()
        with self.online():
            self.work("later.py", "x = 1\n")   # a commit the other clone never saw
            self.stop()
            self.assertIn("ended held", self.start_as("two", rc=2, at=far))
            self.start_as("two", "--go-on", "on", at=far)
            self.start_as("three", at=near)
        self.assertIn("a stop made elsewhere is not known here", self.start_as("two", at=self.pair()[1]))   # out of reach

    def test_a_stop_off_a_claude_branch_stays_in_its_clone(self):
        near, far = self.pair("fix/x")
        with self.online(), patch.object(sys.modules[__name__], "BRANCH", "fix/x"):
            self.stop()
            self.assertIn("ended held", self.start_as("two", rc=2))
            self.start_as("two", at=far)

    def test_an_unpushed_stop_ends_with_the_step_origin_ended(self):
        near, far = self.pair()
        with self.online():
            with self.as_session("one"):
                self.call("start")
                self.reviewed()
                self.call(*self.found(fixed="0"))
            self.assertIn("nothing is stopped", self.start_as("two", "--go-on", "x", rc=2, at=far))   # reads origin's ref
        with self.as_session("one"):
            self.call("end", "--outcome", "held", "--why", "q")
        with self.online():
            self.end_there(far, 60)
            self.start_as("two")
        self.assertEqual(self.refs_words(), ["round", "clean", "replayed-stop"])

    def end_there(self, far, seconds):
        """A landing's clean end on the clone FAR, SECONDS from now by its commit's date."""
        with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (time.time() + seconds)):
            self.br.append(far, BRANCH, "landed there", "clean session=fin source=finish")

    def test_an_unpushed_stop_outlives_an_older_end_of_origins(self):
        near, far = self.pair()
        with self.online():
            self.end_there(far, -60)
        self.stop("cap")
        self.start_as("one", "--go-on", "on")
        self.age()
        for line in ("round 1 found=1 source=attended session=one armed=B road=ask", "stop session=one source=attended outcome=diverging"):
            self.br.append(near, BRANCH, "here", line)
        with self.online():   # what followed the go-on counts with it
            self.assertIn("hit an armed rule", self.start_as("two", rc=2))
        for answered in (False, True):
            self.repo = self.new_repo()
            near, far = self.pair()
            with self.online():
                self.end_there(far, -60)
            self.stop("cap")   # origin out of reach: neither saw the other
            if answered:
                self.start_as("one", "--go-on", "on")
                self.age()
            with self.online():
                self.start_as("two", rc=0 if answered else 2)
            self.assertEqual(self.refs_words(), ["clean", "replayed-round", "stop"] + ["continue"] * answered)

    def test_a_go_on_answers_no_stop_its_host_had_not_seen(self):
        for newer in ("stop session=far source=attended outcome=cap", "cap session=far source=build found=1", None):
            self.repo = self.new_repo()
            near, far = self.pair()
            with self.online():
                self.stop()
                self.assertIn("ended held", self.start_as("two", rc=2, at=far))
                self.br.append(far, BRANCH, "elsewhere", newer or "round 2 found=0 source=finish session=fin")
            self.start_as("two", "--go-on", "on")   # origin out of reach: written here alone
            self.age()
            with self.online():
                out = self.start_as("three", rc=2 if newer else 0)
            self.assertEqual(self.refs_words()[-1], "replayed-continue" if newer else "continue")
            if newer:
                self.assertIn("ended cap and nobody answered it", out)

    def test_nothing_written_before_a_far_stop_lifts_it(self):
        far_stop, far_cap = "stop session=far source=attended outcome=cap", "cap session=far source=build found=1"
        clean, go_on = "clean session=one source=attended", "continue session=own by=user source=attended"
        hit = "round 2 found=1 source=%s session=b armed=B road=ask"
        for newer, here, refused, held in (
                ([far_stop], [far_stop.replace("far", "own"), "continue session=own"], 1, 0), ([far_stop], [clean], 1, 0), ([far_stop], [go_on, clean], 1, 1), ([far_stop], ["continue session=own"], 1, 0),
                ([far_stop], ["clean session=fin source=finish"], 1, 0), ([far_stop], ["land session=own"], 1, 0),
                ([far_stop, far_cap], ["clean session=b source=build"], 1, 0), ([far_stop, far_cap], ["continue session=own"], 1, 0),
                ([far_cap, far_stop], ["clean session=b source=build"], 1, 0),
                # this host's own hit keeps its answer, and the stop stands
                ([far_stop], [hit % "build", "continue session=own"], 1, 0), ([far_stop], [hit % "build", "land session=own"], 1, 0),
                ([far_stop], [hit % "attended", go_on], 1, 0), ([far_cap], [hit % "attended", go_on], 1, 0),
                # behind a build's cap a build's own is as before, and the attended end it covers with it
                ([far_cap], [go_on], 1, 1), ([far_cap], [clean], 1, 0), ([far_cap], ["continue session=own"], 0, 0), ([far_cap], ["clean session=b source=build"], 0, 0),
                ([far_cap], ["continue session=own", clean], 0, 0),
                ([far_cap], ["clean session=b source=build", far_stop.replace("far", "own"), go_on], 0, 0)):
            self.repo = self.new_repo()
            near, far = self.pair()
            with self.online():
                self.br.append(near, BRANCH, "both", "round 1 found=0 source=attended session=one")
                self.br.sync_ref(str(far), BRANCH)
                for line in newer:
                    self.br.append(far, BRANCH, "far", line)
            for line in here:
                self.br.append(near, BRANCH, "here", line)
            with self.online():
                out = self.start_as("two", rc=2 if refused else 0)
            self.assertNotIn("hit an armed rule", out)
            self.assertEqual(sum(w.startswith("replayed-") for w in self.refs_words()), held, (newer, here))

    def test_an_end_that_never_saw_a_stop_leaves_it_standing_for_good(self):
        """Its host replays it twice, origin moving on before the first copy reached it."""
        far_stop, on = "stop session=far source=attended outcome=cap", "continue session=far by=user source=attended"
        for later, stands in (("round 1 found=0 source=finish session=fin", True), (on, False)):
            self.repo = self.new_repo()
            near, far = self.pair()
            with self.online():
                self.br.append(near, BRANCH, "both", "round 1 found=0 source=attended session=one")
                self.br.sync_ref(str(far), BRANCH)
                self.br.append(far, BRANCH, "far", far_stop)
            self.br.append(near, BRANCH, "here", "clean session=one source=attended")
            with self.online(), patch.object(self.br, "push_ref"):
                self.start_as("two", rc=2)
            with self.online():
                self.br.append(far, BRANCH, "far", later)
                self.start_as("two", rc=2 if stands else 0)
                self.assertEqual(self.refs_words(), ["round", "stop", later.split()[0], "clean"])
                if stands:   # and in every clone, until the user's word
                    self.start_as("two", rc=2, at=far)
                    self.start_as("two", "--go-on", "on", at=far)
                    self.age(at=far)
                    self.start_as("three")

    def test_a_go_on_counts_past_an_end_that_left_the_stop_standing(self):
        near, far = self.pair()
        with self.online():
            self.stop()   # the two clones know it; a third wrote its end before it had seen it
            self.start_as("two", rc=2, at=far)
        self.start_as("two", "--go-on", "on")
        self.age()
        sha = self.git("rev-parse", "refs/build-review/" + BRANCH, at=far).strip()
        with self.online():
            self.br.append(far, BRANCH, "far", "clean session=fin source=finish\n\nUnseen-Stop: " + sha)
            self.start_as("three", rc=2, at=far)
            self.start_as("three")
        self.assertEqual(self.refs_words(), ["round", "stop", "clean", "continue"])

    def test_past_an_older_steps_stop_only_the_attended_word_and_its_rounds_count(self):
        on = "continue session=two by=user source=attended"
        hit, held = "round 1 found=1 source=attended session=two armed=B road=ask", "stop session=two source=attended outcome=diverging"
        for there, here, words, armed in (
                ([], [on, hit, held], ["clean", "continue", "round", "stop"], 1),
                (["round 1 found=5 source=build session=b", "cap session=b source=build found=5"],
                 ["clean session=a source=build"], ["clean", "round", "cap", "replayed-clean"], 0)):
            self.repo = self.new_repo()
            near, far = self.pair()
            with self.online():
                self.br.append(near, BRANCH, "both", "stop session=one source=attended outcome=held")
                self.br.sync_ref(str(far), BRANCH)
                sha = self.git("rev-parse", "refs/build-review/" + BRANCH, at=far).strip()
                with patch.dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (time.time() + 60)):
                    for line in ["clean session=fin source=finish\n\nUnseen-Stop: " + sha] + there:
                        self.br.append(far, BRANCH, "far", line)
            for line in here:
                self.br.append(near, BRANCH, "here", line)
            with self.online():
                self.start_as("three", rc=2)
            self.assertEqual(self.refs_words(), ["stop"] + words)
            self.assertEqual(self.br.armed_since_continue(self.br.local_trailers(self.repo, BRANCH)), armed)

    def test_a_go_on_to_a_hit_both_hosts_held_keeps_its_answer(self):
        for newer in ("stop session=far source=attended outcome=diverging", "cap session=far source=build found=1"):
            self.repo = self.new_repo()
            near, far = self.pair()
            with self.online():
                self.br.append(near, BRANCH, "both", "round 1 found=1 source=attended session=one armed=B road=ask")
                self.br.sync_ref(str(far), BRANCH)
                self.br.append(far, BRANCH, "far", newer)
            self.br.append(near, BRANCH, "here", "continue session=one by=user source=attended")
            with self.online():
                self.assertNotIn("hit an armed rule", self.start_as("two", rc=2))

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

    # ---- prose counts, and /finish's credit (S3)

    def clean_loop(self, at=None):
        self.call("start", at=at)
        self.reviewed(at=at)
        self.call(*CLEAN, at=at)
        self.call(*END, at=at)

    def covers(self, *args, at=None, **kw):
        """(covered, why): the plan is review-gate's, and no draw audits the loop."""
        with patch.object(self.br, "audit_draw", return_value=(False, 50, 0)):
            rc, out = self.run_verb("covers", *args, phase="build", at=at, **kw)
        return rc == 0, out

    def main_moves(self, name, text, how, at=None):
        """MAIN gains a commit, and the branch takes it by HOW (rebase, or a merge)."""
        self.git("checkout", "-q", "main", at=at)
        self.work(name, text, at=at)
        self.git("checkout", "-q", BRANCH, at=at)
        self.git(*how, "main", at=at)

    def docs_only(self, text="one line\n"):
        self.git("rm", "-q", "app.py")
        (self.repo / "docs/handoff").mkdir(parents=True)
        self.work("docs/note.md", text)

    def test_finishs_wrap_up_curation_and_rebase_keep_the_credit(self):
        (self.repo / "docs").mkdir()
        self.work("docs/plan.md", "a plan\n")
        self.clean_loop()
        self.assertIn("the attended loop ended clean after 1 round(s)", self.covers()[1])
        self.work("TODO.md", "- [later] a follow-up\n")
        self.work("docs/learned.md", "what we learned\n")
        self.git("reset", "-q", "--soft", "main")
        self.git("commit", "-qm", "one curated commit")
        self.main_moves("other.py", "other = 1\n", ("rebase", "-q"))
        for who in ("me", "another"):   # the session that ran the loop, and a later one
            with self.as_session(who):
                self.assertEqual(self.covers()[0], True, self.covers()[1])
        self.work("app.py", "value = 9\n")
        self.assertIn("the code changed since the attended loop's last review", self.covers()[1])

    def test_a_builds_own_session_still_gets_no_credit(self):
        self.reviewed("build")
        self.call(*CLEAN, phase="build")
        self.call(*END, phase="build")
        self.assertIn("a finish never vouches for itself", self.covers("--base", "main")[1])
        with self.as_session("another"):
            self.assertTrue(self.covers("--base", "main")[0])
            self.assertIn("could not diff against origin/main", self.covers()[1])   # a build's own default stays

    def test_the_newest_of_the_two_loops_is_judged(self):
        self.reviewed("build")
        self.call(*CLEAN, phase="build")
        self.call(*END, phase="build")
        with self.as_session("person"):
            with patch.object(self.br.time, "time", return_value=time.time() + 60):
                self.call("start")
                with self.as_session("another"):   # opened, nothing reviewed yet: the build's credit stands
                    self.assertTrue(self.covers("--base", "main")[0])
                self.reviewed()
                self.call(*self.found(fixed="0"))
                self.assertIn("never ended", self.covers()[1])   # what its open round found is never passed over
                self.call("end", "--outcome", "held", "--why", "a question")
            self.assertIn("ended held", self.covers()[1])
            (self.repo / ".git/claude/build-review-attended.json").unlink()   # another worktree's loop: the log says it
            self.assertIn("newest attended line ended held", self.covers()[1])

    def test_a_later_stop_from_another_host_takes_the_credit(self):
        self.clean_loop()
        self.assertTrue(self.covers()[0], self.covers()[1])
        for trailer, said in (("stop session=other source=attended outcome=held", "(held, on the round ref)"),
                              ("cap session=other source=build found=1 left=1", "(cap, on the round ref)")):
            with self.subTest(said=said):   # as a synced ref holds it: no record and no log line here
                self.br.append(str(self.repo), BRANCH, "elsewhere", trailer, push=False)
                self.assertIn(said, self.covers()[1])
        self.br.append(str(self.repo), BRANCH, "elsewhere", "continue session=other by=user source=attended", push=False)
        self.assertIn("a loop stopped after it", self.covers()[1])   # a go-on reviews nothing
        self.br.append(str(self.repo), BRANCH, "elsewhere", "clean session=other source=attended", push=False)
        self.assertTrue(self.covers()[0], self.covers()[1])

    def test_a_stop_only_origins_copy_holds_takes_the_credit_unfetched(self):
        near, far = self.pair()
        with self.online():
            self.clean_loop(at=near)
            self.git("fetch", "-q", "origin", "+refs/build-review/*:refs/build-review/*", at=far)
            self.br.append(str(far), BRANCH, "elsewhere", "stop session=other source=attended outcome=held", push=True)
            self.git("fetch", "-q", "origin", "+refs/build-review/%s:%s%s" % (BRANCH, self.br.ORIGIN_PREFIX, BRANCH), at=near)
            self.assertNotIn("stop", [t["kind"] for t in self.br.local_trailers(str(near), BRANCH)])
            with patch.object(self.br, "audit_draw", return_value=(False, 50, 0)):
                covered, why = self.br.covers(str(near), "main", audit=False, sync=False)
                reads = [self.br.inspect_ref_tip(str(near), BRANCH), (None, "origin did not answer", None)]
                with patch.object(self.br, "inspect_ref_tip", side_effect=reads) as tip:   # ref_stop's read, then this one
                    unread = self.br.covers(str(near), "main", audit=False, sync=False)
        self.assertFalse(covered)
        self.assertIn("a loop stopped after it (held", why)
        self.assertEqual((unread[0], tip.call_count), (False, 2))
        self.assertIn("whether a loop stopped after", unread[1])

    def test_an_attended_loop_opens_no_yard_road(self):
        self.clean_loop()
        self.assertIn("the yard lands builds alone", self.covers("--road", "yard")[1])

    def test_a_clean_attended_loop_hides_no_build_from_the_yard(self):
        self.reviewed("build")
        self.call(*CLEAN, phase="build")
        self.call(*END, phase="build")
        with self.as_session("person"), patch.object(self.br.time, "time", return_value=time.time() + 60):
            self.call("start")
            self.reviewed()
            self.call(*CLEAN)
            self.call(*END)
            with patch.object(self.br, "audit_draw", return_value=(False, 50, 0)):
                self.assertIn("the attended loop ended clean", self.br.covers(str(self.repo), "main")[1])
                self.assertNotIn("attended", self.br.covers(str(self.repo), "main", road="yard")[1])
            self.call("start")
            self.reviewed()
            self.call(*self.found(fixed="0"))
            self.call("end", "--outcome", "held", "--why", "a question")
            self.assertIn("the yard lands builds alone", self.covers("--road", "yard")[1])

    def test_a_repo_on_master_needs_no_base(self):
        d = self.new_repo("master")
        self.git("update-ref", "refs/remotes/origin/master", "master", at=d)
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master", at=d)
        self.clean_loop(at=d)
        covered, why = self.covers(at=d)
        self.assertTrue(covered, why)
        self.assertIn("against origin/master", why)

    def test_a_below_bar_fix_ends_clean_as_a_builds_does(self):
        for phase in ("attended", "build"):
            with self.subTest(phase=phase):
                self.repo = self.new_repo()
                if phase == "attended":
                    self.call("start")
                self.reviewed(phase)
                self.work("app.py", "value = 2\n")
                self.call(*self.found("docs/a.md", "D"), phase=phase)
                self.assertIn("/finish reviews the move", self.call(*END, phase=phase))
                with self.as_session("another"):
                    self.assertIn("the code changed since", self.covers("--base", "main")[1])

    def test_a_prose_edit_after_the_review_owes_a_round(self):
        self.call("start")
        self.reviewed()
        self.call(*CLEAN)
        self.work("CHANGELOG.md", "- a line\n")
        self.assertIn("run one more round", self.call(*END, rc=2))
        self.reviewed()
        self.call(*CLEAN)
        self.call(*END)
        self.repo = self.new_repo()   # a build's reads the same edit as no code
        self.reviewed("build")
        self.call(*CLEAN, phase="build")
        self.work("CHANGELOG.md", "- a line\n")
        self.call(*END, phase="build")

    def test_a_prose_edit_at_the_cap_ends_clean_and_says_nothing_reads_it(self):
        self.call("start")
        for n in (1, 2):
            self.reviewed()
            self.call(*CLEAN)
            self.work("TODO.md", "- %d\n" % n)
        self.assertIn("prose alone, which no later review reads", self.call(*END))

    def test_uncommitted_prose_is_no_clean_end(self):
        self.work("TODO.md", "- a\n")
        self.call("start")
        self.reviewed()
        self.call(*CLEAN)
        (self.repo / "TODO.md").write_text("- b\n")
        self.assertIn("uncommitted changes", self.call(*END, rc=2))

    # ---- a guest clone, the handover read and a vendor's session (S4)

    def guest(self, address="https://github.com/some-one/theirs.git"):
        """(clone, its origin's folder): an origin that answers and takes a push, by an address that is not ours."""
        near = self.pair()[0]
        bare = self.git("config", "--get-regexp", r"^url\.", at=near).split(".", 1)[1].rsplit(".insteadof", 1)[0]
        self.git("config", "url.%s.insteadOf" % bare, address, at=near)
        self.git("config", "remote.origin.url", address, at=near)
        self.git("fetch", "-q", "origin", "main:refs/remotes/origin/main", at=near)
        return near, bare

    def kinds_at(self, bare):
        """The kinds on the round ref ORIGIN holds, [] for no ref of ours of any kind."""
        refs = self.git("for-each-ref", "--format=%(refname)", at=bare).split()
        if not [x for x in refs if not x.startswith("refs/heads/")]:
            return []
        return self.refs_words(at=bare)

    def test_an_attended_loop_leaves_nothing_on_an_origin_that_is_not_ours(self):
        ours = "https://github.com/our-org/thing.git"
        for name, address, registry in (("unlisted", "https://github.com/some-one/new.git", OURS),
                                        ("a guest's", "https://github.com/some-one/theirs.git", OURS),
                                        ("a torn registry", ours, "{torn"), ("ours", ours, OURS)):
            with self.subTest(name), self.online() as net:
                self.repo = self.new_repo()
                self.repo, bare = self.guest(address)
                (self.t / "repos.json").write_text(registry)
                said = self.call("start")
                self.assertEqual("stays in this clone" in said, name != "ours")
                self.assertEqual(json.loads(self.handoff("--json")[1])["ours"], name == "ours")   # what wharf's `reviewed` asks
                self.reviewed()
                self.call(*self.found(fixed="0"))
                self.assertEqual("nothing else reviews the branch where origin is not ours" in self.call("end", "--outcome", "held", "--why", "q"),
                                 name != "ours")
                self.assertIn("nobody answered it", self.start_as("two", rc=2))   # met in its own clone still
                self.start_as("two", "--go-on", "go on")
                want = ["round", "stop", "continue"]
                self.assertEqual(self.refs_words(), want)
                self.assertEqual(self.kinds_at(bare), want if name == "ours" else [])
                self.assertEqual(net.called, name == "ours")   # nor is it asked
                self.assertEqual("may be published" in self.br.move_reader(self.repo, self.repo, "HEAD", "main", "attended"),
                                 name != "ours")
                self.covers()   # no verb of the loop's: it reads origin as a build's does, and sends no guest anything
                self.assertEqual(self.kinds_at(bare), want if name == "ours" else [])

    def test_a_builds_round_ref_goes_to_a_guest_origin_until_an_attended_loop_wrote_on_it(self):
        self.repo, bare = self.guest()
        with self.online():
            self.reviewed("build")
            self.call(*CLEAN, phase="build")
            self.assertEqual(self.kinds_at(bare), ["round"])
            self.call(*END, phase="build")
            self.assertEqual(self.kinds_at(bare), ["round", "clean"])
            with self.as_session("person"):
                self.clean_loop()
            with self.as_session("later"):   # its push would carry the attended loop's commits too
                self.reviewed("build")
                self.assertIn("was not pushed: its origin does not read as ours", self.call(*CLEAN, phase="build"))
                self.assertIn("not pushed to origin", self.br.append(   # what park reads before it dispatches
                    str(self.repo), BRANCH, "a count", "park session=later n=1", pushed=True)[1])
            self.assertEqual(self.refs_words(), ["round", "clean"] * 2 + ["round", "park"])
            self.assertEqual(self.kinds_at(bare), ["round", "clean"])

    def test_an_attended_start_sends_no_guest_a_builds_unpushed_rounds(self):
        self.repo, bare = self.guest()
        self.reviewed("build")
        self.call(*CLEAN, phase="build")   # origin out of reach
        with self.online(), self.as_session("person"):
            self.call("start")
        self.assertEqual(self.kinds_at(bare), [])

    def test_a_torn_registry_hides_no_other_hosts_stop_from_finish(self):
        near, far = self.pair()
        with self.online():
            self.clean_loop(at=near)
            self.git("fetch", "-q", "origin", "+refs/build-review/*:refs/build-review/*", at=far)
            self.br.append(str(far), BRANCH, "elsewhere", "stop session=other source=attended outcome=cap", push=True)
            (self.t / "repos.json").write_text("{torn")
            self.br._ATTENDING.clear()   # autofinish-run's own load of the file, which ran no verb
            with patch.object(self.br, "audit_draw", return_value=(False, 50, 0)):
                self.assertFalse(self.br.covers(str(near), "main", audit=False, sync=False)[0])
            self.assertIn("a loop stopped after it (cap", self.covers(at=near)[1])

    def handoff(self, *args, at=None):
        with patch.object(self.br, "net", side_effect=AssertionError("a fetch")), \
                patch.object(self.br, "_ls_remote_origin", side_effect=AssertionError("a read of origin")):
            rc, out = self.run_verb("covers", "--handoff", *args, phase="build", at=at)
        return rc == 0, out

    def test_the_handover_read_takes_what_the_last_review_read(self):
        self.assertIn("no review loop is recorded", self.handoff()[1])
        self.work("TODO.md", "- a line\n")
        self.call("start")
        self.reviewed()
        self.call(*CLEAN)
        self.assertIn("never ended", self.handoff()[1])
        self.call(*END)
        for who in ("me", "another"):
            with self.as_session(who):
                self.assertEqual(self.handoff()[0], True, self.handoff()[1])
        ended = self.git("rev-parse", "HEAD")
        said = json.loads(self.handoff("--json")[1])
        self.assertEqual((said["covered"], said["tip"], said["base"], said["ours"]), (True, ended, "main", True))
        verb = self.common.load_source("attended_test_reviewed", str(ROOT / "modules/wharf/lib/reviewed.py"))   # its one real asker
        asked = lambda: verb.vouched(str(ROOT / "modules/wharf-runs/bin/build-review"), str(self.repo))
        self.assertIn("no address for origin", asked().why)
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.assertIn("no address for origin", asked().why)   # a ref left over is none
        self.git("config", "remote.origin.url", "https://github.com/some-one/theirs.git")   # as a clone with an origin has it
        self.assertEqual((asked().why, asked().tip, asked().main), (None, ended, "main"))
        self.git("config", "--remove-section", "remote.origin")
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        (self.repo / "new.py").write_text("x")
        self.assertIn("uncommitted changes", self.handoff()[1])
        (self.repo / "new.py").unlink()
        for name, text in (("app.py", "value = 9\n"), ("TODO.md", "- another\n"), ("test_x.py", "x\n")):
            with self.subTest(name), self.as_session("another"):   # a commit of another's too
                self.work(name, text)
                self.assertIn("the branch changed since", self.handoff()[1])
                self.git("reset", "-q", "--hard", ended)
        self.git("commit", "-q", "--amend", "-m", "one curated commit")
        for how in (("rebase", "-q"), ("merge", "-q", "--no-edit")):
            self.main_moves("other-%s.py" % how[0], "other = 1\n", how)
            self.assertEqual(self.handoff()[0], True, self.handoff()[1])

    def test_a_clean_end_at_the_cap_over_an_unread_move_is_no_handover(self):
        one = {"name": "small", "build_loop": True, "round_cap": 1}
        for name, text in (("app.py", "value = 2\n"), ("TODO.md", "- a line\n")):
            with self.subTest(name), patch.object(self.br, "review_lane", return_value=one):
                self.repo = self.new_repo()
                self.call("start")
                self.reviewed()
                self.call(*CLEAN)
                self.work(name, text)
                self.call(*END)
                self.assertIn("ended clean over a change no review read", self.handoff()[1])

    def test_a_fix_below_the_bar_is_the_one_move_a_handover_takes(self):
        def loop(*moves):
            self.repo = self.new_repo()
            (self.repo / "docs").mkdir()
            self.work("docs/a.md", "one\n")
            self.call("start")
            self.reviewed()
            for name in moves:
                self.work(name, "two\n")
            self.call(*self.found("docs/a.md", "D"))
            self.call(*END)
        loop("docs/a.md")
        self.assertTrue(self.handoff()[0], self.handoff()[1])
        self.assertIn("but for its fixes below the bar in docs/a.md", self.handoff()[1])
        with patch.object(self.br, "gated_paths", return_value=("docs/a.md",)):
            self.assertIn("ended clean over a change no review read", self.handoff()[1])
        self.work("docs/a.md", "three\n")   # after the end: no fix of that round's
        self.assertIn("the branch changed since", self.handoff()[1])
        for name in ("evil.py", "TODO.md"):   # beside the fix, a file its finding does not name
            with self.subTest(name):
                loop("docs/a.md", name)
                self.assertIn("ended clean over a change no review read", self.handoff()[1])

    def test_a_submodule_moved_after_the_end_is_seen_whatever_the_repo_ignores(self):
        self.work(".gitmodules", '[submodule "dep"]\n\tpath = dep\n\turl = ./dep\n\tignore = all\n')
        def dep(sha):
            self.git("update-index", "--add", "--cacheinfo", "160000,%s,dep" % (sha * 40))
            self.git("commit", "-qm", "dep")
        dep("1")
        (self.repo / "dep").mkdir()
        self.clean_loop()
        self.assertTrue(self.handoff()[0], self.handoff()[1])
        dep("2")
        self.assertIn("the branch changed since", self.handoff()[1])

    def test_mains_edit_beside_the_branchs_own_is_no_move(self):
        text = "".join("line %d\n" % n for n in range(1, 20))
        self.main_moves("near.py", text, ("rebase", "-q"))
        self.work("near.py", text.replace("line 10\n", "ours\n"))
        self.clean_loop()
        self.main_moves("near.py", text.replace("line 13\n", "main's\n"), ("rebase", "-q"))
        self.assertTrue(self.handoff()[0], self.handoff()[1])

    def test_a_guests_last_round_says_what_a_change_past_its_review_costs(self):
        self.assertIn("takes no change the last review did not read", self.text_for("some-one/theirs"))
        self.assertNotIn("takes no change the last review did not read", self.text_for("our-org/thing", at=self.new_repo()))
        with patch.object(self.br, "review_lane", return_value={"name": "small", "build_loop": True, "round_cap": 1}):
            self.call("start")
            self.reviewed()
            self.work("app.py", "value = 2\n")   # an S3 fixed in passing
            self.assertIn("the code moved since its review", self.call(*CLEAN))

    def test_a_launched_build_runs_on_a_branch_whose_ref_stays_here(self):
        self.repo, bare = self.guest()
        with self.online():
            self.clean_loop()
            for said in ("dispatched trace on", "dispatch trace stands on"):
                out = self.call("dispatched", phase="build")
                self.assertIn(said, out)
                self.assertIn("stays on this clone's round ref", out)
            self.assertEqual(self.br.split_strict(str(self.repo), BRANCH, {"agent": "codex"}, "build"), (False, None))
        self.assertEqual(self.kinds_at(bare), [])

    def test_a_parks_land_says_its_ref_stays_here(self):
        self.repo, bare = self.guest()
        with self.online(), patch.object(self.br, "review_lane", return_value={
                "name": "small", "build_loop": True, "round_cap": 1}):
            self.clean_loop()
            self.reviewed("build")
            self.work("app.py", "value = 9\n")
            self.call(*self.found(), phase="build")
            self.call("end", "--outcome", "cap", phase="build")
            out = self.call("park", phase="build")
        self.assertIn("parked (land) at", out)
        self.assertIn("the land stays on this clone's round ref", out)
        self.assertEqual(self.refs_words()[-1], "land")
        self.assertEqual(self.kinds_at(bare), [])

    def test_a_registry_that_stops_reading_is_said(self):
        self.repo = self.pair()[0]
        with self.online():
            self.call("start")
            self.reviewed()
            self.call(*self.found(fixed="0"))
            (self.t / "repos.json").write_text("{torn")
            self.assertIn("the round ref was not pushed", self.call("end", "--outcome", "cap"))
        self.assertIn("the registry does not read", self.call("prompt"))

    def test_a_base_that_goes_back_is_no_handover(self):
        first = self.git("rev-parse", "main")
        self.main_moves("mine.py", "x = 1\n", ("rebase", "-q"))   # on the local main alone, so no part of what is reviewed
        self.clean_loop()
        self.assertTrue(self.handoff()[0], self.handoff()[1])
        self.git("update-ref", "refs/remotes/origin/main", first)
        self.assertIn("against origin/main it starts earlier", self.handoff()[1])
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.assertTrue(self.handoff()[0], self.handoff()[1])

    def test_a_line_moved_past_a_rebase_is_no_handover(self):
        lists = "# To do\n\n## Do\n\n%s- one\n\n## Never\n\n%s- two\n"
        self.main_moves("TODO.md", lists % ("", ""), ("rebase", "-q"))
        self.work("TODO.md", lists % ("", "- drop the table\n"))
        self.clean_loop()
        self.main_moves("other.py", "other = 1\n", ("rebase", "-q"))
        self.assertTrue(self.handoff()[0], self.handoff()[1])
        self.work("TODO.md", lists % ("- drop the table\n", ""))
        self.assertIn("the branch changed since", self.handoff()[1])

    def test_a_handover_takes_what_the_text_has_the_session_do_after_a_clean_end(self):
        (self.repo / "docs/handoff").mkdir(parents=True)
        step = "- **S1 — a** — b · after: — · status: %s\n"
        self.work("docs/plan.md", step % "not started")
        self.work("docs/handoff/2026-12-24-work.md", "the brief\n")
        self.clean_loop()
        self.work("docs/plan.md", step % "done 2026-12-25 claude/h/work")
        self.git("rm", "-q", "docs/handoff/2026-12-24-work.md")
        self.git("commit", "-qm", "the brief off")
        self.assertTrue(self.handoff()[0], self.handoff()[1])

    def test_a_stopped_or_unread_loop_hands_nothing_over(self):
        self.stop()
        self.assertIn("ended held", self.handoff()[1])
        self.repo = self.new_repo()
        self.clean_loop()
        self.br.append(str(self.repo), BRANCH, "elsewhere", "stop session=o source=attended outcome=cap", push=False)
        self.br.append(str(self.repo), BRANCH, "elsewhere", "continue session=o by=user source=attended", push=False)
        self.assertIn("a loop stopped after it (cap, on the round ref)", self.handoff()[1])
        self.br.append(str(self.repo), BRANCH, "elsewhere", "clean session=o source=attended", push=False)
        self.assertTrue(self.handoff()[0], self.handoff()[1])
        with patch.object(self.br, "armed_since_continue", return_value=1):
            self.assertIn("an armed rule nobody answered", self.handoff()[1])
        with patch.object(self.br, "local_trailers", return_value=None):
            self.assertIn("round ref does not read", self.handoff()[1])
        d = self.record()
        d["rounds"][0]["open_s1"] = 1
        self.br.save(self.repo / ".git/claude/build-review-attended.json", d)
        self.assertIn("left 1 S1", self.handoff()[1])
        d["rounds"][0].update(open_s1=0, reviewed=None)
        self.br.save(self.repo / ".git/claude/build-review-attended.json", d)
        self.assertIn("which commit its last review read", self.handoff()[1])
        (self.repo / ".git/claude/build-review-attended.json").write_text("{torn")   # the log's line still says clean
        self.assertIn("build-review-attended.json does not read", self.handoff()[1])
        self.repo = self.new_repo()
        self.clean_loop()
        self.br.append(str(self.repo), BRANCH, "elsewhere", "stop session=o source=attended outcome=cap", push=False)
        ref = self.repo / ".git/refs/build-review" / BRANCH
        for torn in ("garbage\n", "", None):
            ref.write_text(torn) if torn is not None else ref.unlink()
            self.assertIn("does not read, or holds no clean end", self.handoff()[1])

    def test_a_handover_names_the_main_it_lacks(self):
        self.clean_loop()
        self.git("branch", "-m", "main", "trunk")
        self.assertIn("no main here to read the change against (neither origin/main nor main names a commit)", self.handoff()[1])

    def test_a_builds_loop_hands_over_on_the_same_terms(self):
        self.reviewed("build")
        self.call(*CLEAN, phase="build")
        self.call(*END, phase="build")
        self.assertTrue(self.handoff()[0], self.handoff()[1])
        with patch.object(self.br, "oversight", return_value={"claude": 0}):
            self.assertIn("claude word is 0", self.handoff()[1])
        self.work("TODO.md", "- prose no review read\n")
        self.assertIn("the branch changed since", self.handoff()[1])

    def test_a_handover_takes_no_base_and_no_road(self):
        for extra in (("--base", "main"), ("--road", "yard")):
            with self.assertRaises(SystemExit) as got:
                self.handoff(*extra)
            self.assertEqual(got.exception.code, 2)

    def test_a_gate_older_than_the_cli_flag_is_planned_without_it(self):
        lib = self.common.load_source("review_loop_t", str(self.br.HERE.parent / "lib/review_loop.py"))
        br, gate = SimpleNamespace(session_flag=lambda: " --session codex:0199-ab"), self.repo / "gate.py"
        for text, want in (("print('--phase --cli CLI')", " --cli codex"), ("print('--phase')", ""), ("raise SystemExit(2)", "")):
            gate.write_text(text + "\n")
            self.assertEqual(lib.gate_cli(br, gate), want)
        self.assertEqual(lib.gate_cli(SimpleNamespace(session_flag=lambda: ""), gate), "")

    def test_a_vendors_session_keeps_its_loop_under_its_own_key(self):
        key = "codex:0199-ab"
        me = ("--session", key)
        with patch.dict(os.environ):
            os.environ.pop("CLAUDE_CODE_SESSION_ID")
            self.assertIn("--session <cli>:<id>", self.call("start", rc=2))
            state = self.repo / ".git/claude"
            state.mkdir(exist_ok=True)
            (state / self.common.OWNER_FILE).write_text(json.dumps({"session": key, "branch": BRANCH, "seen": time.time()}))
            text = self.call("prompt", *me)
            for line in re.findall(r"`(/[^`]*/build-review (?:start|cap|round|narrow|end) [^`]+)`", text):
                self.assertIn(" --session " + key, line)
            self.assertNotRegex(text, r"review-gate[^`]*--session")
            for line in re.findall(r"`(/[^`]*/review-gate (?:plan|merge) [^`]+)`", text):
                self.assertIn(" --phase attended --cli codex ", line)   # its own slot of wharf/review-readers
            self.call("start", *me)   # the hooks' own marker of it: no other session at work
            self.assertEqual((self.record()["session"], self.record()["agent"]), (key, "codex"))
            os.environ["CLAUDE_CODE_SESSION_ID"] = "other"
            self.assertIn("session codex:0199-ab is at work", self.call("start", rc=2))
        self.assertEqual([self.br.short_session(k) for k in ("antigravity:0123456789", "0123456789", None)],
                         ["antigravity:01234567", "01234567", ""])
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="0199-ab"):   # a bare id of the same letters
            self.assertIn("keeps no open attended loop", self.call(*CLEAN, rc=2))
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=""):
            self.reviewed()
            self.call(*CLEAN, *me)
            for said in (self.call(*CLEAN, *me, rc=4), self.br.user_road(self.repo), self.br.no_attended_loop(self.repo)):
                for line in re.findall(r"build-review (?:start|round|end) [^\n]*", said):
                    self.assertIn(" --session " + key, line)
            self.call(*END, *me)
            self.assertTrue(self.handoff()[0], self.handoff()[1])
            self.assertIn("vendor review credit is off", self.covers()[1])   # /finish: the owner's word on vendors

    def test_a_session_key_is_a_vendors_and_an_attended_loops(self):
        for args, phase in ((("start", "--session", "0199-ab"), "attended"), (("start", "--session", "claude:1"), "attended"),
                            (("start", "--session", "codex:"), "attended"), (CLEAN + ("--session", "codex:1"), "build"),
                            (CLEAN + ("--session", "codex:1"), "finish"), (("prompt", "--mode", "build", "--session", "codex:1"), "")):
            with self.subTest(args=args, phase=phase), self.assertRaises(SystemExit) as got:
                self.run_verb(*args, phase=phase)
            self.assertEqual(got.exception.code, 2)
        (self.repo / ".git/claude").mkdir()
        (self.repo / ".git/claude/autofinish.json").write_text('{"session": "me"}')
        self.assertIn("the landing's run", self.call("start", "--session", "codex:1", rc=2))
        self.assertEqual(os.environ["CLAUDE_CODE_SESSION_ID"], "me")

    def test_prose_moved_within_its_file_is_an_edit(self):
        lists = "# To do\n\n## Do\n\n%s- one\n\n## Never\n\n%s- two\n"
        for alone in (False, True):
            with self.subTest(alone=alone):
                self.repo = self.new_repo()
                self.main_moves("TODO.md", lists % ("", ""), ("rebase", "-q"))
                if alone:
                    self.git("rm", "-q", "app.py")
                self.work("TODO.md", lists % ("", "- drop the table\n"))
                self.call("start")
                self.reviewed()
                self.call(*CLEAN)
                if alone:   # the credit is asked too: at a cap of one the end takes the move
                    self.call(*END)
                    self.assertTrue(self.covers()[0], self.covers()[1])
                self.work("TODO.md", lists % ("- drop the table\n", ""))
                if alone:
                    self.assertIn("the prose changed", self.covers()[1])
                else:
                    self.assertIn("run one more round", self.call(*END, rc=2))

    def test_main_moving_costs_no_round(self):
        log = "# Changelog\n\n## Unreleased\n\n%s- old one\n- old two\n- old three\n"
        for how in (("rebase", "-q"), ("merge", "-q", "--no-edit")):
            with self.subTest(how=how[0]):
                self.repo = self.new_repo()
                self.git("checkout", "-q", "main")
                self.work("CHANGELOG.md", log % "")
                self.git("checkout", "-q", BRANCH)
                self.git("rebase", "-q", "main")
                self.work("CHANGELOG.md", log % "- ours\n")
                self.call("start")
                self.reviewed()
                self.call(*CLEAN)
                read = self.git("rev-parse", "HEAD")
                self.main_moves("CHANGELOG.md", log.replace("- old two\n", "- old two\n- main's\n") % "", how)
                self.assertNotEqual(self.git("rev-parse", "HEAD"), read)
                self.call(*END)
                self.assertTrue(self.covers()[0], self.covers()[1])
                self.assertEqual(*(self.br.code_patch(self.repo, "main", tip, prose=True) for tip in (read, "HEAD")))

    def test_a_one_line_doc_gets_one_reviewer_and_one_round(self):
        self.docs_only()
        gate = self.common.load_source("attended_test_gate", str(ROOT / "modules/wharf/bin/review-gate"))
        with patch.object(self.br, "review_lane", self.REAL_LANE):
            plan = gate.plan(str(self.repo), "main", phase="attended")
            self.assertEqual([bool(plan[k]["agent"]) for k in ("reviewer", "code_review")], [True, False])
            self.call("start")
            self.reviewed()
            self.assertIn("round 1 of 1", self.call("round", "--found", "0", *GREEN, "--reviewers", "reviewer-high"))
            self.call(*END)
        self.assertEqual(self.record()["rounds"][0]["reviewers"], ["reviewer-high"])
        self.assertIn("reviewer-high", self.call("show"))
        self.assertIn("and the prose against main is the same", self.covers()[1])

    def test_a_change_of_prose_alone_is_held_to_its_prose(self):
        step = "- **S1 — a** — b · after: — · status: %s\n"
        status = "Status: building — 1 of 1 decision answered · action plan: %d of 1 step done · handed over 2026-12-22\n\n"
        self.docs_only(status % 0 + step % "not started")
        self.work("docs/handoff/2026-12-24-work.md", "the brief\n")
        self.work("docs/handoff/2026-12-24-other.md", "another topic's\n")
        self.clean_loop()
        self.assertTrue(self.covers()[0])
        self.work("docs/note.md", status % 1 + step % "done 2026-12-25 claude/h/work")   # what follows a clean end
        self.git("rm", "-q", "docs/handoff/2026-12-24-work.md")
        self.git("commit", "-qm", "the brief off")
        self.assertTrue(self.covers()[0], self.covers()[1])
        kept = self.git("rev-parse", "HEAD")
        for name, text in (("docs/note.md", status % 1 + step.replace("— b", "— c") % "done 2026-12-25"),
                           ("docs/note.md", status % 1 + step % "done 2026-12-25 claude/h/work and the claim is proved"),
                           ("docs/note.md", (status % 1).replace("2026-12-22", "2026-12-22. The owner approved it")
                            + step % "done 2026-12-25 claude/h/work"),
                           ("docs/note.md", (status % 1).replace("handed over", "handed over 2026-12-01 · handed over")
                            + step % "done 2026-12-25 claude/h/work"),
                           ("docs/note.md", (status % 1).replace("2026-12-22", "2026-12-23") + step % "done 2026-12-25 claude/h/work"),
                           ("docs/new.md", "more\n"), ("docs/note.md", "")):
            with self.subTest(text=text):
                self.work(name, text)
                self.assertIn("the prose changed since", self.covers()[1])
                self.git("reset", "-q", "--hard", kept)
        self.git("rm", "-q", "docs/handoff/2026-12-24-other.md")   # /finish takes every one off
        self.git("commit", "-qm", "another topic's brief off")
        self.assertTrue(self.covers()[0], self.covers()[1])

    PLAN = ("# P\n\nStatus: proposed — 0 of 1 decision answered · action plan: 0 of 1 step done%s\n\n## Decisions\n\n"
            "### D1 — Which way\n\n- A — one\n- B — two\n\n➤ Recommended: A\n\n➤ Answer:\n\n## Action plan\n\n"
            "- **S1 — a** — b · session `worker` | project `thing` | — · after: — · lines: 10 · status: not started\n")

    def test_a_real_keel_stamp_keeps_a_prose_changes_credit(self):
        for fields in ("", " · handed over 2026-12-22 · first answer 2026-12-23 · approved 2026-12-24",
                       " · handed over 2026-12-22 · crew: session abc since 2026-12-24"):
            with self.subTest(fields=fields):
                self.repo = self.new_repo()
                self.docs_only(self.PLAN % fields)
                self.clean_loop()
                self.stamp()
                self.assertTrue(self.covers()[0], self.covers()[1])
        for old, new in (("- **S1", "* **S1"), ("- **S1", "  - **S1"), (" · status: not started", ""), ("status: not", "status:not")):
            with self.subTest(new=new):
                self.repo = self.new_repo()
                self.docs_only((self.PLAN % "").replace(old, new))
                self.clean_loop()
                self.stamp()
                self.assertTrue(self.covers()[0], self.covers()[1])

    def test_a_date_the_stamp_fills_in_is_no_edit(self):
        line = "Status: building — 1 of 1 decision answered · action plan: 1 of 2 steps done%s"
        for old, new, stamped in (("", " · handed over 2026-12-22 · first answer 2026-12-23", True),
                                  (" · crew: a b since 2026-12-24", " · handed over 2026-12-22 · crew: a b since 2026-12-24", True),
                                  ("", " · approved 2026-12-24", False),
                                  ("", " · handed over 2026-12-22 · handed over 2026-12-23", False),
                                  (" · handed over 2026-12-22", "", False)):
            self.assertEqual(self.br.stamp_line(line % old, line % new), stamped, (old, new))

    def test_mains_edit_of_a_stamped_doc_costs_no_credit(self):
        self.git("checkout", "-q", "main")
        (self.repo / "docs").mkdir()
        self.work("docs/note.md", self.PLAN % "")
        self.git("checkout", "-q", BRANCH)
        self.git("rebase", "-q", "main")
        self.git("rm", "-q", "app.py")
        self.work("docs/note.md", self.PLAN % "" + "\nour line\n")
        self.clean_loop()
        self.stamp()
        self.main_moves("docs/note.md", (self.PLAN % "").replace("# P", "# Plan"), ("rebase", "-q"))
        self.assertTrue(self.covers()[0], self.covers()[1])
        self.work("docs/note.md", (self.repo / "docs/note.md").read_text().replace("our line", "another line"))
        self.assertIn("the prose changed since", self.covers()[1])

    def stamp(self):
        r = subprocess.run([sys.executable, str(ROOT / "modules/keel/bin/keel"), "step", str(self.repo / "docs/note.md"), "S1",
                            "done", "--branch", "claude/w", "--stamp"], cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        diff = self.git("diff", "-U0")
        self.assertIn("+Status: ", diff)
        self.assertIn("status: done", diff)
        self.git("commit", "-qam", "S1 is done")

    def test_a_suite_added_to_a_change_of_prose_alone_is_new_code(self):
        self.git("checkout", "-q", "main")
        (self.repo / "tests").mkdir()
        self.work("tests/check.sh", 'for f in "$D"/*.py; do python3 "$f"; done\n')
        self.git("checkout", "-q", BRANCH)
        self.git("rebase", "-q", "main")
        self.docs_only()
        self.clean_loop()
        self.work("docs/note.md", "rewritten\n")
        (self.repo / "tests").mkdir(exist_ok=True)
        self.work("tests/test_x.py", "import unittest\n")
        self.assertIn("code on one side alone", self.covers()[1])
        self.clean_loop()   # read with the suite in it; then the suite goes and the prose changes
        self.git("rm", "-q", "tests/test_x.py")
        self.work("docs/note.md", "rewritten again\n")
        self.assertIn("code on one side alone", self.covers()[1])

    def test_mains_edit_of_a_file_marked_no_diff_is_no_move(self):
        lines = ["line %d\n" % i for i in range(60)]
        self.git("checkout", "-q", "main")
        self.work(".gitattributes", "*.lock -diff\n")
        self.work("a.lock", "".join(lines))
        self.git("checkout", "-q", BRANCH)
        self.git("rebase", "-q", "main")
        self.work("a.lock", "".join(lines[:5] + ["ours\n"] + lines[6:]))
        self.clean_loop()
        self.main_moves("a.lock", "".join(lines[:55] + ["main's\n"] + lines[56:]), ("rebase", "-q"))
        self.assertTrue(self.covers()[0], self.covers()[1])

    def test_a_loop_nobody_ended_never_hides_a_later_clean_build(self):
        now = time.time()
        with patch.object(self.br.time, "time", return_value=now - 600):
            self.call("start")
            self.reviewed()
            self.call(*CLEAN)   # and its session goes away
        self.age()
        self.reviewed("build")
        with self.as_session("builder"):
            self.call(*CLEAN, phase="build")
            self.call(*END, phase="build")
        with self.as_session("person"), patch.object(self.br.time, "time", return_value=now + 60):
            self.assertTrue(self.covers("--base", "main")[0])
            self.call("start")
            self.assertIn("died", [x.get("outcome") for x in self.log()])
            self.assertTrue(self.covers("--base", "main")[0], self.covers("--base", "main")[1])

    def test_an_owed_green_at_the_cap_outlives_a_prose_commit(self):
        self.call("start")
        self.reviewed()
        self.call(*self.found())
        self.reviewed()
        self.call("round", "--found", "0", "--fixed", "0")
        self.call("end", "--outcome", "held", "--why", "the check has not answered")
        self.work("TODO.md", "- a\n")
        self.call(*CLEAN)
        self.assertIn("prose alone, which no later review reads", self.call(*END))

    def test_a_round_at_the_cap_names_the_owed_green_past_a_prose_commit(self):
        for late in (False, True):   # the prose committed before the round is recorded, or after it
            with self.subTest(late=late):
                self.repo = self.new_repo()
                self.call("start")
                self.reviewed()
                self.call(*self.found())
                self.reviewed()
                if not late:
                    self.work("TODO.md", "- a\n")
                said = self.call("round", "--found", "0", "--fixed", "0")
                if late:
                    self.work("TODO.md", "- a\n")
                    said = self.call(*CLEAN, rc=4)
                self.assertIn("--outcome held", said)
                self.assertNotIn("--outcome cap", said)
                self.call("end", "--outcome", "held", "--why", "its check is owed")
                self.call(*CLEAN)
                self.call(*END)
                self.assertTrue(self.covers()[0], self.covers()[1])

    def test_a_suite_moved_at_the_cap_has_no_later_reader(self):
        self.git("checkout", "-q", "main")
        (self.repo / "tests").mkdir()
        self.work("tests/check.sh", 'for f in "$D"/*.py; do python3 "$f"; done\n')
        self.git("checkout", "-q", BRANCH)
        self.git("rebase", "-q", "main")
        self.call("start")
        for _ in (1, 2):
            self.reviewed()
            self.call(*CLEAN)
            self.work("tests/test_app.py", "value = %d\n" % time.time_ns())
        said = self.call(*END)
        self.assertIn("tests alone, which covers vouches past", said)
        self.assertNotIn("/finish reviews", said)
        self.assertTrue(self.covers()[0], self.covers()[1])

    def test_a_move_past_an_open_s1_is_finishs(self):
        self.call("start")
        self.reviewed()
        p = Path(self.verdict("app.py", "A"))
        p.write_text(p.read_text().replace("[S2]", "[S1]").replace("verdict: WRONG", "verdict: UNVERIFIABLE"))
        self.call("round", "--verdicts", str(p), "--fixed", "0", *GREEN)
        self.work("app.py", "value = 7\n")
        self.reviewed()
        self.call(*CLEAN)
        self.work("TODO.md", "- a\n")
        self.assertIn("/finish reviews the move", self.call(*END))
        self.assertIn("UNVERIFIABLE", self.covers()[1])

    def test_a_suite_moved_beside_prose_alone_is_finishs(self):
        for below in (False, True):   # at the cap, and after a round whose findings all sat below the bar
            with self.subTest(below=below):
                self.repo = self.new_repo()
                self.git("checkout", "-q", "main")
                (self.repo / "tests").mkdir()
                self.work("tests/check.sh", 'for f in "$D"/*.py; do python3 "$f"; done\n')
                self.git("checkout", "-q", BRANCH)
                self.git("rebase", "-q", "main")
                self.docs_only()
                (self.repo / "tests").mkdir(exist_ok=True)
                self.call("start")
                for last in ((True,) if below else (False, True)):
                    self.reviewed()
                    if below:
                        self.work("tests/test_x.py", "import unittest\n")
                        self.call(*self.found("docs/note.md", "D"))
                    else:
                        self.call(*CLEAN)
                        self.work("tests/test_x.py" if last else "docs/note.md", "import unittest\n")
                said = self.call(*END)
                self.assertIn("/finish reviews the move", said)
                self.assertNotIn("vouches past", said)
                self.assertIn("code on one side alone", self.covers()[1])

    def test_prose_under_the_cap_is_owed_a_review_before_the_green(self):
        self.call("start")
        self.reviewed()
        self.call("round", "--found", "0", "--fixed", "0")
        self.assertIn("record the next round once the check is green", self.call(*END, rc=2))
        self.work("TODO.md", "- a\n")
        out = self.call(*END, rc=2)
        self.assertIn("no green check covers this code", out)
        self.assertNotIn("record the next round once the check is green", out)

    def test_prose_after_the_fix_refuses_the_narrow_round_as_code_does(self):
        self.at_the_cap_open()
        self.work("CHANGELOG.md", "- a line\n")
        self.assertEqual(self.run_verb("narrow")[0], 3)

    def at_the_cap_open(self):
        self.call("start")
        self.at_the_cap()
        self.assertEqual(self.run_verb("narrow")[0], 0)

    def test_an_end_at_the_cap_names_the_moves_reader(self):
        gone = "f" * 40
        for phase, vault, said in (("build", False, "/finish reviews the move"), ("attended", False, "/finish reviews the move"),
                                   ("attended", True, "/finish reviews the move")):
            with self.subTest(phase=phase, vault=vault), patch.object(self.br, "in_place", return_value=vault):
                self.repo = self.new_repo()
                if phase == "attended":
                    self.call("start")
                for n in (1, 2):
                    self.reviewed(phase)
                    if n == 2 and not vault:
                        with open(self.logs / "review-gate.jsonl", "a") as f:
                            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 1)), "phase": phase,
                                                "project": self.repo.name, "branch": BRANCH, "head": gone}) + "\n")
                    self.call(*CLEAN, phase=phase)
                    self.work("app.py" if phase == "build" else "TODO.md", "value = %d\n" % (n + 5))
                self.assertIn(said, self.call(*END, phase=phase))
        self.repo = self.new_repo()
        with patch.object(self.br, "in_place", return_value=True):   # below the bar, prose alone moved
            self.call("start")
            self.reviewed()
            self.work("TODO.md", "- a\n")
            self.call(*self.found("tests/test_a.py", "D"))
            self.assertIn("/finish reviews the move", self.call(*END))

    def test_a_binary_changed_after_the_review_is_seen(self):
        for name in ("logo.png", "docs/logo.png"):
            with self.subTest(name=name):
                self.repo = self.new_repo()
                self.docs_only()
                (self.repo / name).write_bytes(b"\0one")
                self.git("add", "-A")
                self.git("commit", "-qm", "a picture")
                self.clean_loop()
                self.assertTrue(self.covers()[0], self.covers()[1])
                (self.repo / name).write_bytes(b"\0two")
                self.git("commit", "-qam", "another picture")
                self.assertIn("changed since", self.covers()[1])

    def test_the_code_hash_reads_no_prose(self):
        one = self.br.code_patch(self.repo, "main", "HEAD")
        both = self.br.code_patch(self.repo, "main", "HEAD", prose=True)
        self.assertEqual(one, both)   # no prose in the change
        self.work("TODO.md", "- a\n")
        self.assertEqual(self.br.code_patch(self.repo, "main", "HEAD"), one)
        self.assertNotEqual(self.br.code_patch(self.repo, "main", "HEAD", prose=True), one)

    def test_compare_prints_the_loops_apart_with_the_skips_on_them(self):
        row = {"project": "p", "branch": BRANCH, "started": 1797000000, "ended": 1797000100, "outcome": "clean",
               "rounds": [{"round": 1, "at": 1797000050, "found": 1, "fixed": 1, "reviewers": ["reviewer-high"], "check": "green"}]}
        mine = dict(row, session="a", phase="attended", ended=1797000150, landed_pair={"code": 7, "tests": 3})
        gate = {"project": "p", "branch": BRANCH, "findings": {"S2": 1}, "wrong": {"S2": 1}}
        stamp = lambda s: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(s))
        skip = lambda s: dict(gate, ts=stamp(s), phase="finish", skipped="build-reviewed clean")

        def said(br_lines, rg_lines, *args):
            for name, lines in (("build-review", br_lines), ("review-gate", rg_lines)):
                (self.logs / (name + ".jsonl")).write_text("".join(json.dumps(x) + "\n" for x in lines))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(self.br.main(["compare", *args, "--logs", str(self.logs)]), 0)
            return json.loads(out.getvalue()) if "--json" in args else out.getvalue()
        build = [dict(row, session="b")]
        noise = [{"kind": "diverge", "mode": "arm", "phase": "attended", "project": "p", "branch": BRANCH, "session": "a",
                  "started": 5, "round": 2}]
        read = [dict(gate, ts=stamp(1797000200), phase="attended")]
        alone, both = said(build, [], "--json"), said(build + [mine] + noise, read + [skip(1797000300)], "--json")
        self.assertEqual(both[:-1], alone)   # a build's row reads as with no such loop
        self.assertEqual({k: both[-1][k] for k in ("phase", "size", "rounds", "reviewers", "skipped")}, {
            "phase": "attended", "size": {"code": 7, "tests": 3}, "rounds": 1, "reviewers": [["reviewer-high"]],
            "skipped": [stamp(1797000300)]})
        text = said(build + [mine], [skip(1797000300)])
        for words in ("reviewer-high", "7/3", "1 attended loop(s), 1 whose /finish skipped its review on it", "none yet"):
            self.assertIn(words, text)
        for lines, rg in (([dict(mine, ended=1797000050)], skip(1797000300)),   # a build's loop ended after it
                          ([dict(mine, outcome="held")], skip(1797000300)), ([mine], skip(1797000120))):
            got = said(build + lines, [rg], "--json")
            self.assertEqual((len(got[0]["finish"]), got[-1]["skipped"]), (1, []), lines)
        later = [dict(mine, ended=1797000050)]   # what covers answered stands over the guess from the loops' ends
        for says, loops, on in ((True, later, [stamp(1797000300)]), (False, [mine], [])):
            got = said(build + loops, [dict(skip(1797000300), attended=says)], "--json")
            self.assertEqual((len(got[0]["finish"]), got[-1]["skipped"]), (0 if says else 1, on))
        died = dict(row, session="gone", outcome="died", ended=1797000250)   # replaced then, last at work before the attended end
        self.assertEqual(said([died, mine], [skip(1797000300)], "--json")[-1]["skipped"], [stamp(1797000300)])
        self.assertIn("1 attended loop(s), 0 whose", said([mine], []))
        (self.logs / "hosta").mkdir()   # an older copy of the log, read last
        (self.logs / "hosta/build-review.jsonl").write_text(json.dumps(dict(mine, ended=1797000120, outcome="held")) + "\n")
        self.assertEqual(said([mine], [], "--json")[-1]["outcome"], "clean")
        (self.logs / "hosta/build-review.jsonl").unlink()
        (self.logs / "hosta/review-gate.jsonl").write_text(json.dumps(skip(1797000300)) + "\n")
        self.assertEqual(said([mine], [skip(1797000300)], "--json")[-1]["skipped"], [stamp(1797000300)])
        self.assertEqual(said(build + [mine], [], "--utility"), said(build, [], "--utility"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
