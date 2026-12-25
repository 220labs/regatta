"""The attended phase of build-review, `start` (attended-review-split S11), its stop (S12) and its text, `prompt` (S13): real git, a scratch config dir, registry and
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

    # ---- the text

    def text_for(self, origin=None, at=None):
        """The text for this session, a guest's too: its refusal is lifted here, as S4 will."""
        loop = self.common.load_source("attended_test_loop", str(ROOT / "modules/wharf-runs/lib/review_loop.py"))
        if origin:
            self.git("remote", "add", "origin", "https://github.com/%s.git" % origin, at=at)
            self.git("update-ref", "refs/remotes/origin/main", "main", at=at)
        with patch.object(loop, "foreign", return_value=None):
            return loop.attended_prompt(self.br, str(at or self.repo))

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
        self.assertNotRegex(text, r"@[a-z_]+@|\[(build|attended|ours|guest)")
        order = [text.index(w) for w in ("its title and body to a file", "Commit all of it", "build-review start", "Then each round (b)",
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
        words = lambda wt: ("bin/check %s --ci --ci-no-merge --out" % wt, "/finish still reviews the landing",
                            "run the repository's own test command", "nothing reviews after this loop")
        for origin, ours in ((None, True), ("our-org/thing", True), ("some-one/theirs", False)):
            self.repo = self.new_repo()
            text = self.text_for(origin)
            self.assertEqual([w in text for w in words(self.repo)], [ours, ours, not ours, not ours], origin)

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
        self.git("remote", "add", "origin", "https://github.com/some-one/theirs.git")
        why = "origin is no repo the registry lists as its owner's"
        self.assertIn(why, self.call("prompt", rc=2))
        self.assertIn(why, self.call("start", rc=2))   # one read for both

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
