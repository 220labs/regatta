"""A Claude build's early redesign (early-redesign S22) on scratch repos: `build-review approach`, `rebuild`, `round` and
`design-pass` through main(), git real, each fresh agent an edit made here and CI a script. A suite of its own (test_claude_road.sh): in a file
another suite imports, a gated fix's cases are a helper's change, and no narrow round may read them.

    python3 test_claude_road.py <bin> <temp root> [case…]"""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

B, T = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_claude_road.sh")
sys.path.insert(0, str(B))
for k in list(os.environ):   # a session's own marks and check cache: they choose the road a build's record takes
    if k.startswith(("CLAUDE", "DISPATCH_", "BUILD_RESULT")) or k in ("REGATTA_UNATTENDED", "CHECK_LOGS"):
        del os.environ[k]
import test_design_pass
import vendorlib as v
import vendorredesign as r
import vendorreview

MINE, SESSION = "claude/x/2026-12-02-two", "build-1"
CASE = "def test_the_export_is_sorted(): pass\n"
SAID = "Rebuilt.\nREGRESSION: `tests/test_shop.py` — `test_the_export_is_sorted`\n"
PLAN = ("# Plan\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 1 steps done\n\n## Action plan\n\n"
        "- **S1 — first** · session `worker` | project `shop` · after: — · status: not started\n  - Sort by name.\n")
BRIEF = "Task: Build S1 of docs/plan.md.\nSteps: S1 of docs/plan.md\nDone means: the list is sorted; the check is green.\n"
NOTE = "NEW_APPROACH: one sorted list from its maker"
RULING = """REDESIGN_RULING
VERDICT: REDESIGN_IN_PLACE
WIDENS: none
ROOT_CAUSE: sorting is left to each caller (F1, F3)
THROW_AWAY: the sort in every caller
%s
KEEP_FROM_PILOT: the export and its tests
DONE_MEANS_CHECK: %s
END_RULING
"""
# CI, as candidate_check starts it: `ci` says how it ends, `checks` what it was given
CI = """import json, os, subprocess, sys, time
top, at = os.path.dirname(os.path.abspath(__file__)), sys.argv[1]
if sys.argv[2] == "--road":
    said = open(top + "/road").read()
    sys.exit(print(said, file=sys.stderr) or 2 if said.startswith("check: ") else print(said))
out = sys.argv[sys.argv.index("--out") + 1]
git = lambda *a: subprocess.run(["git", "-C", at, *a], capture_output=True, text=True, check=True).stdout.strip()
git("push", "-q", "origin", "HEAD")
open(top + "/checks", "a").write(json.dumps([git("rev-parse", "HEAD"), git("branch", "--show-current")]) + "\\n")
while open(top + "/ci").read() == "wait":
    time.sleep(0.1)
code, said = open(top + "/ci").read().split(" ", 1)
os.makedirs(out)
open(out + "/summary", "w").write(said + "\\n")
sys.exit(int(code))
"""


def report(*sevs):
    return "\n".join("shop.py:%d — [%s] claim %d\nverdict: WRONG\nclass: A\nevidence: f(%d) raises\nfix: sort it\n" % (n, sev, n, n)
                     for n, sev in enumerate(sevs, 1))


class ClaudeRoadTests(unittest.TestCase):
    """The build is a linked worktree with an origin, eight production lines and one test over main, at a cap of 1, its
    early mode `arm` and no vendor free."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        top = Path(tmp.name).resolve()
        self.top, self.main, self.wt = top, top / "shop", top / "shop" / ".claude" / "worktrees" / "two"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(top / "origin.git")], check=True)
        self.main.mkdir()
        for args in (("init", "-q", "-b", "main"), ("config", "user.useConfigOnly", "true"), ("config", "user.name", "vendor"),
                     ("config", "user.email", "vendor"), ("remote", "add", "origin", str(top / "origin.git"))):
            v.git(self.main, *args)
        self.put(self.main, **{".gitignore": ".claude/\n", "shop.py": "a = 1\n", "docs/plan.md": PLAN})
        self.commit(self.main)
        v.git(self.main, "push", "-q", "origin", "main")
        v.git(self.main, "worktree", "add", "-q", "-b", MINE, str(self.wt))
        self.put(self.wt, **{"shop.py": "a = 1\n" + "b = 2\n" * 8, "tests/test_shop.py": "def test_a(): pass\n",
                             "docs/handoff/2026-12-02-two.md": BRIEF})
        self.commit(self.wt)
        v.git(self.wt, "push", "-q", "origin", MINE)
        self.head, self.mode = v.git(self.wt, "rev-parse", "HEAD"), "arm"
        self.put(top, **{"check": "#!%s\n%s" % (sys.executable, CI), "ci": "0 DONE 2/2", "road": "ci"})
        (top / "check").chmod(0o755)
        env = patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=SESSION, REVIEW_GATE_LOG=str(top / "gate.jsonl"),
                         BUILD_REVIEW_LOG=str(top / "loop.jsonl"), VENDOR_CHECK=str(top / "check"))
        env.start()
        self.addCleanup(env.stop)
        self.br = v.common.load_source("claude_road_build_review", str(v.HERE / "build-review"))
        self.state = Path(v.git(self.wt, "rev-parse", "--absolute-git-dir")) / "claude"
        self.reviewed(self.wt, self.head, "shop")

    def put(self, at, **files):
        for name, text in files.items():
            (Path(at) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(at) / name).write_text(text)

    def commit(self, at):
        v.git(at, "add", "-A")
        v.git(at, "commit", "-qm", "work")

    # --- what the session does

    def call(self, *args, want=0, at=None):
        out, err = io.StringIO(), io.StringIO()
        limit = self.br.diverge_limit
        with patch.object(self.br, "diverge_limit", lambda key: self.mode if key == "wharf-runs/diverge-early-mode" else limit(key)), \
                patch.object(r, "seat", side_effect=v.Held("held: no vendor is free")), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.br.main([args[0], str(at or self.wt), *args[1:]])
        self.assertEqual(code, want, err.getvalue())
        self.err = err.getvalue()
        return json.loads(out.getvalue()) if out.getvalue().startswith("{") else out.getvalue()

    def reviewed(self, at, head, project=None, **more):
        """review-gate's merge line for a review of HEAD in AT."""
        with open(os.environ["REVIEW_GATE_LOG"], "a") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": project or Path(at).name, "branch": MINE,
                                 "phase": "build", "head": head, "repo": str(at), **more}) + "\n")

    top_sev, cases = "S2", ""   # the first finding's severity, and what the judge's note adds for it (S35)

    def ask(self, *more):
        """`approach` on a round 1 of seven findings, enough for the early signal."""
        self.pilot = report(self.top_sev, *("S2",) * 6)
        self.put(self.top, **{"pilot.txt": self.pilot})
        return self.call("approach", "--verdicts", str(self.top / "pilot.txt"), *more)

    def ruled(self):
        """The loop's own calls up to a REDESIGN_IN_PLACE: no colour yet, the check of the reviewed head, the judge's reply."""
        got = self.ask("--check", "none")
        self.assertEqual((got["action"], got["why"]), ("patch", "check the reviewed head first"))
        self.assertEqual(self.ask("--check", "green", "--check-s", "90")["action"], "judge")
        self.put(self.top, **{"reply.txt": RULING % (NOTE, "\n".join("%s: kept — its maker sorts it" % c for c in self.kept()["held"]) + self.cases)})
        self.assertEqual(self.call("approach", "--reply", str(self.top / "reply.txt"))["action"], "rebuild")
        self.taken = self.kept()["reservation"]["tip"]

    def test_a_red_rounds_maker_is_sent_to_the_checks_logs(self):
        self.ruled()
        self.assertNotIn("check of the reviewed change is red", Path(self.call("rebuild", "--prepare")["prompt"]).read_text())
        self.kept(check="red", check_out="/logs/of-it")
        got, why = self.br.rebuild_asked(str(self.wt), MINE, self.kept())
        said = Path(got["prompt"]).read_text()
        r.drop(self.wt, got["box"])
        self.assertEqual((why, "check of the reviewed change is red" in said, "`/logs/of-it`: `summary`" in said), ("", True, True))

    def kept(self, **more):
        """approach.json, with MORE written into it."""
        path = self.state / "approach.json"
        st = dict(json.loads(path.read_text()), **more)
        path.write_text(json.dumps(st))
        return st

    def ci(self, says):
        """How CI ends from here on; `wait` is a check that runs until it is told an end."""
        self.put(self.top, ci=says)

    def checks(self):
        path = self.top / "checks"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    def built(self, **files):
        """--prepare, then what the fresh agent does in the folder."""
        self.ruled()
        got = self.call("rebuild", "--prepare")
        self.assertEqual(got["action"], "spawn")
        self.put(got["folder"], **dict({"shop.py": "a = 1\n" + "c = 3\n" * 5, "tests/test_shop.py": "def test_a(): pass\n" + CASE,
                                        "REBUILD-ANSWER.md": SAID}, **files))
        return got

    def standing(self, files=None, **more):
        """A replacement measured, checked and reviewed in its copy, FILES in it, MORE on that review's merge line."""
        self.built(**(files or {}))
        got = self.call("rebuild", "--finish")
        self.assertEqual(got["action"], "review")
        self.reviewed(got["folder"], got["tip"], **more)
        return got

    def verdicts(self, *sevs):
        self.put(self.top, **{"new.txt": report(*sevs)})
        return "--verdicts", str(self.top / "new.txt"), "--items", str(len(sevs))

    def rows(self):
        path = Path(os.environ["BUILD_REVIEW_LOG"])
        rows = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
        return [x for x in rows if x.get("kind") == "early-redesign"]

    def dropped(self, got, why):
        """The branch untouched, no copy, one row; and the pilot's own round is recorded on the pilot's own review."""
        self.assertEqual((got["action"], why in got["why"]), ("patch", True), got)
        self.assertEqual(r._off(self.wt, self.head, MINE), "")
        self.assertEqual([x.name for x in self.wt.parent.iterdir()], ["two"])
        self.assertEqual([(x["outcome"], x["reservation"]) for x in self.rows()], [("discarded", self.taken)])
        self.assertEqual(self.call("rebuild", "--finish"), got, "said again, not done again")
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.recorded("--verdicts", str(self.top / "pilot.txt"), "--fixed", "7", "--left", "0")["reviewed"], self.head)

    def recorded(self, *args):
        """The one round this loop then holds."""
        self.call("round", *args, "--check", "green", "--reviewers", "reviewer")
        rounds = json.loads((self.state / "build-review.json").read_text())["rounds"]
        self.assertEqual(len(rounds), 1)
        return rounds[0]

    # --- the cases

    def after_cap_prior(self, *tails, own=5, local=False):
        """The first whole review on the shared ref; a continuation may be another host's, with no local record."""
        sha, why = self.br.append(str(self.wt), MINE, "first review",
                                    "round 1 found=5 own=%d fixed=0 check=green added=8 source=build session=prior%s" % (
                                        own, " " + tails[0] if tails else ""))
        self.assertIsNone(why)
        for tail in tails[1:]:
            _, why = self.br.append(str(self.wt), MINE, "boundary", tail)
            self.assertIsNone(why)
        if local:
            d = self.br.fresh_record(str(self.wt), MINE, str(self.main), SESSION)
            d["rounds"] = [{"found": 5, "check": "green", "trailer": sha}]
            self.br.save(self.state / "build-review.json", d)

    def test_after_cap_a_second_round_uses_its_existing_review_only(self):
        self.after_cap_prior("", "cap source=build session=prior")
        self.standing()
        reservation = self.kept()["reservation"]
        self.assertEqual((reservation["after_cap"], reservation["count_round"], reservation["signal"]), (True, 2, "E"))
        self.assertIn("after_cap=yes", v.git(self.wt, "log", "-1", "--format=%B", reservation["tip"]))
        self.assertEqual(self.call("rebuild", "--finish", "--found", "0")["action"], "promoted")
        d = self.br.load(self.state / "build-review.json")
        self.assertEqual((d.get("grants", 0), self.br.loop_cap(d, str(self.wt)), self.rows()[0]["after_cap"]), (0, 1, True))
        self.recorded("--found", "0", "--fixed", "0", "--left", "0")
        self.assertEqual(len(self.br.load(self.state / "build-review.json")["rounds"]), 1)
        self.assertIn("replaced once", self.ask("--check", "green")["why"])

    def test_after_cap_no_entitlement_withholds_a_rebuild_and_grants_nothing(self):
        self.after_cap_prior(local=True)
        self.assertEqual(self.ask("--check", "green")["action"], "judge")
        held = self.kept()["held"]
        self.put(self.top, **{"reply.txt": RULING % (NOTE, "\n".join("%s: kept — its maker sorts it" % c for c in held))})
        got = self.call("approach", "--reply", str(self.top / "reply.txt"))
        self.assertEqual(got["action"], "patch")
        self.assertIn("no whole review entitlement", got["why"])
        self.assertEqual((self.rows()[0]["after_cap"], self.rows()[0]["outcome"], self.checks()), (True, "withheld", []))
        d = self.br.load(self.state / "build-review.json")
        self.assertEqual((d.get("grants", 0), len(d["rounds"]), v.git(self.wt, "rev-parse", "HEAD")), (0, 1, self.head))

    def test_after_cap_the_judge_reads_every_round_this_session_holds(self):
        self.put(self.top, **{"first.txt": report(*("S2",) * 7)})
        self.call("round", "--verdicts", str(self.top / "first.txt"), "--fixed", "0", "--check", "green", "--reviewers", "reviewer")
        path = self.state / "build-review.json"
        d = self.br.load(path)
        sha, why = self.br.append(str(self.wt), MINE, "narrow", "round 2 found=7 fixed=0 left=7 check=green added=8 source=build session=%s narrow=a..b" % SESSION)
        self.assertIsNone(why)
        self.br.append(str(self.wt), MINE, "continue", "continue session=" + SESSION)
        d["rounds"].append(dict(d["rounds"][0], round=2, narrow={"cap": 1}, trailer=sha))
        d.update(grants=1, since_round=2)
        self.br.save(path, d)
        time.sleep(1.1)   # the gate's line is read by the second, after the round's
        self.reviewed(self.wt, self.head, "shop")
        got = self.ask("--check", "green")
        self.assertEqual((got["action"], self.kept()["reservation"]["after_cap"]), ("judge", True), got)
        prompt = Path(got["prompt"]).read_text()
        self.assertEqual([x in prompt for x in ("Round 1, fixed 0", "Round 2, fixed 0", "recorded elsewhere")], [True, True, False])
        narrow = {"round": 2, "narrow": {"cap": 1}}
        self.assertEqual(["recorded elsewhere" in self.br.earlier_rounds({"rounds": x}, 1, True)[0] for x in ([], [narrow], [{"round": 1}, narrow])],
                         [True, True, False], "a record with no whole round says so")

    def test_after_cap_promotion_rechecks_the_review_entitlement(self):
        self.after_cap_prior("", "continue session=owner")
        self.standing()
        d = self.br.load(self.state / "build-review.json")
        d["rounds"] = [{"found": 5, "check": "green"}]
        self.br.save(self.state / "build-review.json", d)
        got = self.call("rebuild", "--finish", "--found", "0")
        self.assertEqual(got["action"], "patch")
        self.assertIn("no whole review entitlement", got["why"])
        self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), self.rows()[0]["outcome"]), (self.head, "discarded"))

    def test_after_cap_thresholds_read_own_findings_on_both_rounds(self):
        self.after_cap_prior("", "continue session=owner", own=2)
        self.pilot = report(*("S2",) * 4)
        self.put(self.top, **{"pilot.txt": self.pilot})
        got = self.call("approach", "--verdicts", str(self.top / "pilot.txt"), "--check", "green")
        self.assertEqual((got["action"], got["why"]), ("patch", self.br.APPROACH_NO_SIGNAL))
        self.assertFalse((self.state / "approach.json").exists())
        paired = ({"items": [{"file": "shop.py", "line": n, "claim": "claim %d" % n, "severity": "S2", "sent": True,
                              "sources": ["third-reader"]} for n in range(1, 5)]}, self.br._ledger_blocks(self.pilot), ())
        with patch.object(self.br, "pair_round", return_value=(None, *paired)):
            got = self.call("approach", "--verdicts", str(self.top / "pilot.txt"), "--check", "green")
        self.assertEqual(got["action"], "patch")
        self.assertIn("fewer than 3", got["why"])

    def test_after_cap_keeps_the_owners_and_finished_steps_refusals(self):
        self.after_cap_prior("", "continue session=owner")
        for report_text, words in ((report("S1", *("S2",) * 6), "the owner's"),
                                   (report(*("S2",) * 7) + "\nReversible: no\n", "the owner's")):
            with self.subTest(words=report_text[:30]):
                self.put(self.top, **{"pilot.txt": report_text})
                got = self.call("approach", "--verdicts", str(self.top / "pilot.txt"), "--check", "green")
                self.assertIn(words, got["why"])
        self.assertFalse((self.state / "approach.json").exists())
        for line, words in (("round 2 found=5 source=build session=other armed=A", "armed hit"),
                            ("clean session=owner steps=S1", "fix round")):
            self.br.append(str(self.wt), MINE, "refusal", line)
            self.assertIn(words, self.ask("--check", "green")["why"])

    def test_a_clean_replacement_is_promoted_then_recorded_as_the_steps_round(self):
        got = self.built()
        prompt, folder = Path(got["prompt"]).read_text(), Path(got["folder"])
        self.assertEqual((v.git(folder, "remote"), v.git(folder, "rev-parse", "HEAD")), ("", self.head))
        for part in (str(folder), "at most 8, what the reviewed change adds", NOTE, "- C1: the list is sorted",
                     self.pilot.strip(), BRIEF.strip(), "to %s, which is no part of the change" % (folder / "REBUILD-ANSWER.md"),
                     "do not rename the branch and do not commit"):
            self.assertIn(part, prompt)
        self.assertEqual(self.call("rebuild", "--prepare"), got, "a lost answer is said again, the agent's work kept")
        got = self.call("rebuild", "--finish")
        at = Path(got["folder"])
        self.assertEqual((got["action"], v.git(at, "rev-parse", "HEAD"), r._off(at, got["tip"], MINE), v.git(at, "remote"), self.checks()),
                         ("review", got["tip"], "", "", [[got["tip"], "%s--redesign-%s" % (MINE, got["tip"][:12])]]), "the check had a copy of its own")
        self.assertIn("a new name with `rebuild` in it, and neither remove nor write over this round's own", got["next"])
        self.assertEqual((got["base"], v.git(at, "rev-parse", "origin/main")), (v.git(self.main, "rev-parse", "main"),) * 2)
        self.assertEqual(v.git(at, "diff", "--name-only", got["base"], got["tip"]), "docs/handoff/2026-12-02-two.md\nshop.py\ntests/test_shop.py", "its answer is no part of it")
        self.assertFalse(folder.exists())
        self.assertEqual(r._off(self.wt, self.head, MINE), "", "nothing reaches the branch before its review")
        self.assertEqual(self.call("rebuild", "--finish"), got)
        self.reviewed(at, got["tip"])
        done = self.call("rebuild", "--finish", "--found", "0")
        self.assertEqual((done["action"], done["tip"]), ("promoted", v.git(self.wt, "rev-parse", "HEAD")))
        self.assertEqual([v.git(self.wt, "rev-parse", x) for x in ("HEAD^", "HEAD^{tree}", "origin/" + MINE)],
                         [self.head, v.git(self.wt, "rev-parse", got["tip"] + "^{tree}"), done["tip"]])
        row, = self.rows()
        self.assertEqual((row["outcome"], row["pilot"]["code"], row["pilot"]["at_bar"], row["candidate"]["code"], row["check_s"],
                          "paths" in row["candidate"], row["candidate"]["check_s"] >= 0), ("replaced", 8, 7, 5, 90, False, True))
        self.assertEqual(row["candidate"]["at_bar"], 0, "nothing found is a count, never a gap")
        self.assertEqual(self.kept()["action"], "settled")
        self.assertEqual([x.name for x in self.wt.parent.iterdir()], ["two"])
        self.assertEqual(self.call("rebuild", "--finish", "--found", "0"), done)
        self.assertEqual(len(self.rows()), 1)
        self.assertNotEqual(done["tip"], got["tip"])   # one tree, two commits: the round is on the one the branch has
        self.assertEqual(self.recorded("--found", "0", "--fixed", "0", "--left", "0")["reviewed"], done["tip"])
        self.call("end", "--outcome", "clean")

    def test_a_replacement_main_moved_under_is_reviewed_and_its_check_is_the_builds(self):
        self.put(self.top, ci="1 FAILED main moved; PR #9 reads DIRTY")
        got = self.standing()
        self.assertIn("FAILED main moved; PR #9 reads DIRTY", got["unchecked"])
        self.assertEqual(self.call("rebuild", "--finish"), got, "said again, not checked again")
        self.assertEqual(len(self.checks()), 1)
        done = self.call("rebuild", "--finish", "--found", "0")
        self.assertEqual((done["action"], v.git(self.wt, "rev-parse", "HEAD")), ("promoted", done["tip"]))
        self.assertIn("(d) and (e)", done["next"], "the build's own check, main taken in, comes before its round")
        self.assertEqual([(x["outcome"], x["candidate"]["unchecked"]) for x in self.rows()], [("replaced", got["unchecked"])])

    def test_fewer_findings_are_promoted_and_fixed_in_the_ordinary_loop_at_its_cap_of_1(self):
        self.standing()
        self.assertEqual(self.call("rebuild", "--finish", *self.verdicts("S2", "S3", "S2"))["action"], "promoted")
        self.assertEqual([(x["outcome"], x["pilot"]["at_bar"], x["candidate"]["at_bar"]) for x in self.rows()], [("replaced", 7, 2)])
        self.verdicts("S2")
        self.assertEqual(self.call("cap").split()[0], "1")
        self.put(self.wt, **{"shop.py": "a = 1\n" + "c = 3\n" * 4 + "c = 4\n"})
        self.commit(self.wt)
        got = self.recorded("--verdicts", str(self.top / "new.txt"), "--fixed", "1", "--left", "0")
        self.assertEqual((got["found"], got["fixed"]), (1, 1))
        self.assertIn("narrow round granted", self.call("narrow"), "the fix's one narrow round, as after any capped round")

    def test_a_confirmed_s1_is_replaced_with_a_case_of_its_own(self):
        self.top_sev, self.cases = "S1", "\nS1_CASES:\n- F1: `test_the_export_is_sorted` — a mixed list comes out sorted"
        prompt = Path(self.built()["prompt"]).read_text()
        self.assertIn("- F1: `test_the_export_is_sorted` — a mixed list", prompt)
        self.assertIn("Each case the note's S1_CASES names is owed too", prompt)
        got = self.call("rebuild", "--finish")
        self.assertEqual(got["action"], "review")
        self.reviewed(got["folder"], got["tip"])
        self.assertEqual(self.call("rebuild", "--finish", "--found", "0")["action"], "promoted")
        self.assertEqual([(x["outcome"], x["confirmed_s1"]) for x in self.rows()], [("replaced", True)])

    def test_a_replacement_with_no_case_for_an_s1_never_takes_the_branch(self):
        for name, late in (("test_the_second_key", False), ("test_the_export_is_sorted", True)):
            with self.subTest(name, late=late):   # one that is not there, and a promotion whose ruling names none
                self.setUp()
                self.top_sev, self.cases = "S1", "\nS1_CASES: F1: %s — a mixed list comes out sorted" % name
                self.built()
                if late:
                    got = self.call("rebuild", "--finish")
                    self.reviewed(got["folder"], got["tip"])
                    self.kept(ruled={k: x for k, x in self.kept()["ruled"].items() if k != "cases"})
                self.dropped(self.call("rebuild", "--finish", *(("--found", "0") if late else ())), "the severity 1 finding F1 has no case of its own in it")
                self.assertEqual(len(self.checks()), int(late), "no check is paid for")

    def test_a_case_the_tests_hold_already_asks_for_no_replacement(self):
        self.top_sev, self.cases = "S1", "\nS1_CASES: F1: test_a — a mixed list comes out sorted"
        self.ruled()
        self.dropped(self.call("rebuild", "--prepare"), "the case the note names for F1 stands in a test file already (test_a)")
        self.assertEqual(self.checks(), [])

    def test_a_case_named_in_a_comment_or_in_prose_is_none(self):
        said = "test_the_mixed_list: no longer needed, the path is gone\n"
        for files in ({"tests/test_shop.py": "def test_a(): pass\n" + CASE + "# " + said}, {"tests/notes.md": said}):
            with self.subTest(*files):
                self.setUp()
                self.top_sev, self.cases = "S1", "\nS1_CASES: F1: test_the_mixed_list — a mixed list comes out sorted"
                self.built(**files)
                self.dropped(self.call("rebuild", "--finish"), "the severity 1 finding F1 has no case of its own in it (test_the_mixed_list)")
                self.assertEqual(self.checks(), [])

    def test_a_second_round_asks_where_the_cap_leaves_room_and_the_count_starts_again(self):
        self.put(self.top, **{"first.txt": report(*("S2",) * 7)})
        with patch.object(self.br, "rounds_cap", return_value=2):
            self.put(self.wt, **{"shop.py": "a = 1\n" + "b = 3\n" * 8})
            self.commit(self.wt)
            self.recorded("--verdicts", str(self.top / "first.txt"), "--fixed", "7", "--left", "0")
            self.head = v.git(self.wt, "rev-parse", "HEAD")
            time.sleep(1.1)   # a review counts for the round after it by its whole second
            self.reviewed(self.wt, self.head, "shop")
            self.standing()
            self.assertNotIn("after_cap", self.kept()["reservation"], "an ordinary second round is a separate stratum")
            self.assertIn("Round 1, fixed 7", (self.state / "approach-judge.md").read_text())
            done = self.call("rebuild", "--finish", *self.verdicts("S2"))
            self.assertEqual((done["action"], v.git(self.wt, "rev-parse", "HEAD^")), ("promoted", self.head))
            self.put(self.wt, **{"shop.py": "a = 1\n" + "c = 3\n" * 4 + "c = 4\n"})
            self.commit(self.wt)
            self.call("round", *self.verdicts("S2"), "--fixed", "1", "--left", "0", "--check", "green", "--reviewers", "reviewer")
        d = json.loads((self.state / "build-review.json").read_text())
        self.assertEqual([(x["found"], x["reviewed"]) for x in d["rounds"]][1:], [(1, done["tip"])])
        self.assertEqual(len(self.br.count_rounds(str(self.wt), d, MINE, self.br.ref_tip(str(self.wt), "refs/build-review/" + MINE), None)[0]), 1)
        self.assertEqual([(x["outcome"], x["count_round"]) for x in self.rows()], [("replaced", 2)])

    THIRD = {"ran": True, "state": "ok", "cli": "antigravity", "model": "neon", "effort": "xhigh"}

    def third(self, name, ran=True):
        """What a merge line says where a third reader ran beside that review, or was started and did not."""
        tr = self.THIRD if ran else dict(self.THIRD, ran=False, state="timeout")
        return {"merge_id": name, "third_reader": tr, "readers": [{"role": "third-reader", "cli": "antigravity"}], "items": [
            {"id": name + "-1", "severity": "S2", "sent": True, "sources": ["third-reader"], "file": "shop.py", "line": 1, "claim": "claim 1"}]}

    def told(self):
        """The trial's words so far, from a stand-in for dispatch-queue."""
        path = self.top / "trial"
        return [x.split() for x in path.read_text().splitlines()] if path.exists() else []

    def trialled(self):
        self.put(self.top, **{"queue": "import sys\nopen(%r, 'a').write(' '.join(sys.argv[2:5]) + '\\n')\n" % str(self.top / "trial")})
        env = patch.dict(os.environ, BUILD_REVIEW_QUEUE=str(self.top / "queue"))
        env.start()
        self.addCleanup(env.stop)

    def test_the_third_readers_look_at_a_replacement_is_the_rounds_and_counted(self):
        """S24: at a second round too, where only a promoted replacement's review may have had one."""
        self.trialled()
        self.put(self.top, **{"first.txt": report(*("S2",) * 7)})
        with patch.object(self.br, "rounds_cap", return_value=2):
            self.put(self.wt, **{"shop.py": "a = 1\n" + "b = 3\n" * 8})
            self.commit(self.wt)
            self.recorded("--verdicts", str(self.top / "first.txt"), "--fixed", "7", "--left", "0")
            self.head = v.git(self.wt, "rev-parse", "HEAD")
            time.sleep(1.1)   # a review counts for the round after it by its whole second
            self.reviewed(self.wt, self.head, "shop")
            got = self.standing(**self.third("m-new"))
            self.assertIn("build-review third-reader <folder> --as %s --base <base> --out <third file>" % self.wt, got["next"].replace("`", ""))
            self.assertEqual(self.told(), [], "nothing counts before the replacement is settled")
            self.assertEqual(self.call("rebuild", "--finish", *self.verdicts("S2"))["action"], "promoted")
            self.assertEqual(self.told(), [["record", "--key", "m-new"]], "the pilot's review had none")
            self.put(self.wt, **{"shop.py": "a = 1\n" + "c = 3\n" * 4 + "c = 4\n"})
            self.commit(self.wt)
            self.call("round", *self.verdicts("S2"), "--fixed", "1", "--left", "0", "--check", "green", "--reviewers", "reviewer,third-reader")
        rnd = json.loads((self.state / "build-review.json").read_text())["rounds"][1]
        self.assertEqual((rnd["third_reader"]["ran"], rnd["own"], [x["role"] for x in rnd["readers"]]), (True, 0, ["reviewer", "third-reader"]))
        self.assertEqual(self.told()[-1], ["record", "--key", "m-new"], "said again under the one key")

    def test_a_third_reader_no_round_will_record_is_counted_as_its_replacement_settles(self):
        """The older look first: a failed attempt told after a later success would count against the trial."""
        for sevs, action, first, ran, keys in (
                (("S2",), "promoted", True, True, [["record", "--key", "m-pilot"], ["record", "--key", "m-new"]]),
                (("S2",), "promoted", False, True, [["attempt", "--key", "m-pilot"], ["record", "--key", "m-new"]]),
                (("S1",), "patch", True, True, [["record", "--key", "m-new"]]),
                (("S1",), "patch", True, False, [["attempt", "--key", "m-new"]])):
            with self.subTest(action=action, first=first, ran=ran):
                self.setUp()
                self.trialled()
                self.reviewed(self.wt, self.head, "shop", **dict(self.third("m-pilot", first), items=[]))   # its finding was no catch: seven stay the pair's own
                self.standing(**self.third("m-new", ran))
                self.assertEqual(self.call("rebuild", "--finish", *self.verdicts(*sevs))["action"], action)
                self.assertEqual(self.told(), keys)

    def test_a_run_that_ends_before_its_replacement_settles_counts_its_looks_too(self):
        new, both = [["record", "--key", "m-new"]], [["record", "--key", "m-pilot"], ["record", "--key", "m-new"]]
        for stands, outcome, keys in ((False, "discarded", new), (True, "replaced", both), (None, "lost", both)):
            with self.subTest(outcome):
                self.setUp()
                self.trialled()
                self.reviewed(self.wt, self.head, "shop", **dict(self.third("m-pilot"), items=[]))
                self.standing(**self.third("m-new"))
                early, sweep = [], self.br.sweep_copies
                with patch.object(self.br, "promotion_stands", return_value=stands), \
                        patch.object(self.br, "sweep_copies", lambda *a: (early.extend(self.told()), sweep(*a))):
                    self.call("end", "--outcome", "held", "--why", "origin did not answer")
                self.assertEqual(early, [], "the trial is told last: it may wait")
                self.assertEqual(([x["outcome"] for x in self.rows()], self.told()), ([outcome], keys))

    def test_an_s1_or_as_many_findings_drop_it_and_the_branch_is_untouched(self):
        for sevs, word, why in ((("S1",), "WRONG", "left an S1 standing"), (("S1",), "UNVERIFIABLE", "left an S1 standing"),
                                (("S2",) * 7, "WRONG", "7 finding(s) at the bar, the reviewed round had 7")):
            with self.subTest(sevs=sevs, word=word):
                self.setUp()
                at = Path(self.standing()["folder"])
                self.verdicts(*sevs)   # a reviewer may name a file by the copy's own folder
                self.put(self.top, **{"new.txt": (self.top / "new.txt").read_text().replace("WRONG", word).replace("shop.py", str(at / "shop.py"))})
                self.dropped(self.call("rebuild", "--finish", "--verdicts", str(self.top / "new.txt"), "--items", str(len(sevs))), why)
                self.assertEqual(self.rows()[0]["candidate"]["at_bar"], len(sevs) if word == "WRONG" else 0, "by the pilot's own count")

    def test_an_origin_that_did_not_answer_is_asked_again_never_patched(self):
        self.standing()
        v.git(self.wt, "remote", "set-url", "origin", str(self.top / "gone.git"))
        self.call("rebuild", "--finish", *self.verdicts("S2"), want=4)
        self.assertEqual(json.loads((self.state / "rebuild.json").read_text())["candidate"]["at_bar"], 1)
        self.assertIn("run the same line again, six times at most, then end the loop held, never patch", self.err)
        self.assertEqual((self.rows(), len(list(self.wt.parent.iterdir()))), ([], 2))
        v.git(self.wt, "remote", "set-url", "origin", str(self.top / "origin.git"))
        self.assertEqual(self.call("rebuild", "--finish", *self.verdicts("S2"))["action"], "promoted")

    def test_a_refusal_after_a_call_that_sent_nothing_is_a_patch(self):
        """Origin did not read before any push: a review that found the replacement no better is final once it does."""
        for sevs, why in ((("S2",) * 7, "7 finding(s) at the bar"), (("S1",), "left an S1 standing")):
            with self.subTest(sevs=sevs):
                self.setUp()
                self.standing()
                v.git(self.wt, "remote", "set-url", "origin", str(self.top / "gone.git"))
                self.call("rebuild", "--finish", *self.verdicts(*sevs), want=4)
                self.assertNotIn("sent", json.loads((self.state / "rebuild.json").read_text()))
                v.git(self.wt, "remote", "set-url", "origin", str(self.top / "origin.git"))
                self.dropped(self.call("rebuild", "--finish", *self.verdicts(*sevs)), why)

    def test_a_vendors_replacement_is_handed_in_made_or_dropped(self):
        """--made (S2): what run-vendor's own turn left, in --prepare's place."""
        self.ruled()
        for text in ("no json", "[]", "{}"):
            self.put(self.top, **{"made.json": text})
            self.call("rebuild", "--made", str(self.top / "made.json"), want=2)
        self.assertEqual(self.rows(), [], "a hand-in that does not read settles nothing")
        self.put(self.top, **{"made.json": json.dumps({"why": "its turn ended early"})})
        self.dropped(self.call("rebuild", "--made", str(self.top / "made.json")), "its turn ended early")

    def test_a_replacement_whose_promotion_was_sent_is_not_dropped(self):
        got = self.standing()
        st = json.loads((self.state / "rebuild.json").read_text())
        (self.state / "rebuild.json").write_text(json.dumps(dict(st, sent=self.taken)))
        self.put(self.top, **{"made.json": json.dumps({"why": "its review did not end"})})
        self.call("rebuild", "--made", str(self.top / "made.json"), want=4)
        self.assertTrue(Path(got["folder"]).exists())
        self.assertEqual(self.rows(), [])

    def test_a_refusal_after_an_unanswered_push_is_held_while_that_push_may_land(self):
        """The first call's push is cut off; a stray file then stops the second. A `patch` there would leave the branch
        behind the promotion once origin takes that push."""
        self.standing()
        net, late = self.br.net, []

        def cut(wt, *a, **kw):
            if "--atomic" in a:
                late.append(a)
                return 128, "fatal: the remote end hung up unexpectedly"
            return net(wt, *a, **kw)
        with patch.object(r._br(), "net", side_effect=cut):
            self.call("rebuild", "--finish", *self.verdicts("S2"), want=4)
        self.put(self.wt, **{"stray.txt": "x\n"})
        self.call("rebuild", "--finish", *self.verdicts("S2"), want=4)
        self.assertIn("never patch", self.err)
        self.assertEqual((self.rows(), len(late)), ([], 1), "nothing is settled while it may land")
        v.git(self.wt, *late[0])   # and now it does
        (self.wt / "stray.txt").unlink()
        done = self.call("rebuild", "--finish", *self.verdicts("S2"))
        self.assertEqual((done["action"], v.git(self.wt, "rev-parse", "HEAD")), ("promoted", v.git(self.wt, "rev-parse", "origin/" + MINE)))

    def test_the_round_reads_the_replacements_verdicts_by_the_branchs_own_paths(self):
        """A verifier that names files by the copy's folder: promotion and round judge the same finding alike."""
        at = Path(self.standing()["folder"])
        self.verdicts("S2")
        text = (self.top / "new.txt").read_text().replace("shop.py", "docs/plan.md")
        self.put(self.top, **{"new.txt": text.replace("docs/plan.md:", "%s/docs/plan.md:" % at)})
        done = self.call("rebuild", "--finish", "--verdicts", str(self.top / "new.txt"), "--items", "1")
        self.assertEqual((done["action"], Path(done["verdicts"]).read_text()), ("promoted", text))
        self.assertEqual(self.rows()[0]["candidate"]["at_bar"], 0)
        got = self.recorded("--verdicts", done["verdicts"], "--fixed", "1", "--left", "0")
        self.assertEqual((got["found"], got["at_bar"]), (1, 0))

    def test_a_claim_with_a_line_separator_keeps_the_promotions_review(self):
        self.standing(claims=["a\u2028b \ud800"])
        done = self.call("rebuild", "--finish", *self.verdicts("S2"))
        self.assertEqual(self.recorded("--verdicts", done["verdicts"], "--fixed", "1", "--left", "0")["reviewed"], done["tip"])

    def test_the_copys_review_is_planned_as_the_builds_own(self):
        """The real review-gate: a principal build's replacement, small and on no gated path, keeps the top tier."""
        gate = v.HERE.parents[1] / "wharf/bin/review-gate"
        brief = self.wt / "docs/handoff/2026-12-02-two.md"
        brief.write_text("Tier: principal-worker\n" + BRIEF)
        self.commit(self.wt)
        v.git(self.wt, "push", "-q", "origin", MINE)
        self.head = v.git(self.wt, "rev-parse", "HEAD")
        time.sleep(1.1)   # a review counts for the round after it by its whole second
        self.reviewed(self.wt, self.head, "shop")
        got = self.standing()
        self.assertIn("--repo <folder> --as %s, plan and merge alike" % self.wt, got["next"].replace("`", ""))
        v.git(got["folder"], "rm", "-q", "--cached", str(brief.relative_to(self.wt)))   # as a prepared landing's copy: no brief
        # the copy is a repository of its own, so the build's identity is not in it, and a CI host has none to give
        v.git(got["folder"], "-c", "user.name=vendor", "-c", "user.email=vendor", "commit", "-qm", "no brief")

        def plan(*more, want=0):
            p = subprocess.run([sys.executable, str(gate), "plan", "--json", "--phase", "build", "--base", "origin/main", "--repo",
                                got["folder"], *more], capture_output=True, text=True)
            self.assertEqual(p.returncode, want, p.stderr)
            return json.loads(p.stdout)["review_road"]["why"] if not want else p.stderr
        self.assertEqual(plan("--as", str(self.wt)), "principal")
        self.assertIn("is no git checkout", plan("--as", str(self.top), want=1))

    def test_the_verifiers_items_are_said_and_match_what_the_merge_logged(self):
        item = {"severity": "S2", "sent": True}
        self.standing(items=[item, item, dict(item, severity="S3", sent=False)])
        self.verdicts("S2", "S2")
        new = "--verdicts", str(self.top / "new.txt")
        for args in (new, (*new, "--items", "1"), (*new, "--items", "3"), ("--found", "0"), ("--found", "0", "--items", "2")):
            with self.subTest(args=args[2:]):
                self.call("rebuild", "--finish", *args, want=2)
                self.assertIn("the review's merge logged 2 to verify", self.err)
        self.assertEqual((r._off(self.wt, self.head, MINE), self.rows()), ("", []))
        self.assertEqual(self.call("rebuild", "--finish", *new, "--items", "2")["action"], "promoted")

    def test_a_half_read_report_is_written_again_once_then_drops_the_replacement(self):
        for again, action in ("S2", "promoted"), (None, "patch"):
            with self.subTest(action=action):
                self.setUp()
                self.standing({"Justfile": "x:\n"})
                args = *self.verdicts("S2")[:2], "--items", "2"   # one block for two items
                self.call("rebuild", "--finish", *args, want=2)
                self.assertIn("have its verifier write the same verdicts again", self.err)
                if again:   # one names a file the replacement alone has, at the root and with no suffix
                    self.verdicts(again, again)
                    self.put(self.top, **{"new.txt": (self.top / "new.txt").read_text().replace("shop.py:2", "Justfile")})
                got = self.call("rebuild", "--finish", *args)
                self.assertEqual((got["action"], "does not read whole" in got["why"]), (action, not again))

    def prepared(self):
        """The build's landing prepared, as a held end's brief needs it: its brief is off the branch, and `ask` names a copy."""
        landingready = v.common.load_source("claude_road_landingready", str(v.HERE / "landingready.py"))
        brief = self.wt / "docs/handoff/2026-12-02-two.md"
        landingready.prepare(self.wt, "origin/main", "shop: two\n\nBuilt.\n\nCo-Authored-By: Claude <c%sexample.invalid>\n" % "@", brief=brief)
        self.head = v.git(self.wt, "rev-parse", "HEAD")
        self.assertFalse(brief.exists())
        self.put(self.top, **{"brief.md": BRIEF})
        time.sleep(1.1)   # a review counts for the round after it by its whole second
        self.reviewed(self.wt, self.head, "shop")
        ask = self.ask
        self.ask = lambda *more: ask("--brief", str(self.top / "brief.md"), *more)
        return brief

    def test_a_held_end_says_what_became_of_a_promotion_it_sent(self):
        gone, net = str(self.top / "gone.git"), r._br().net
        for name, outcome in ("a lock here", "replaced"), ("origin never read", "lost"), ("origin without it", "discarded"):
            with self.subTest(name):
                self.setUp()
                brief, home = self.prepared(), str(self.top / "origin.git")
                self.standing()
                lock = Path(v.git(self.wt, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))

                def sent(wt, *a, **kw):
                    if "--atomic" in a and outcome != "replaced":   # origin goes as the push leaves
                        v.git(self.wt, "remote", "set-url", "origin", gone)
                    got = net(wt, *a, **kw)
                    if "--atomic" in a and outcome == "replaced":
                        lock.write_text("")
                    return got
                with patch.object(r._br(), "net", side_effect=sent):
                    self.call("rebuild", "--finish", *self.verdicts("S2"), want=4)
                self.assertEqual(self.ask("--check", "green")["action"], "rebuild", "no patch on a head that origin may have left")
                self.assertEqual(self.rows(), [])
                if outcome == "discarded":
                    v.git(self.wt, "remote", "set-url", "origin", home)
                self.call("end", "--outcome", "held", "--why", "x")
                row, = self.rows()
                self.assertEqual((row["outcome"], row["candidate"]["code"], row["candidate"]["at_bar"], row["candidate"]["check_s"] >= 0,
                                  "paths" in row["candidate"]), (outcome, 5, 1, True, False))
                back = outcome == "discarded"   # the brief is on the branch for the next run, but never over a promotion on origin
                self.assertEqual((brief.exists(), v.git(self.wt, "rev-parse", "HEAD^" if back else "HEAD")), (back, self.head))

    def test_a_4_only_a_person_can_clear_is_asked_once_more_and_never_six_times(self):
        self.standing()
        lock = Path(v.git(self.wt, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
        net = r._br().net

        def sent(wt, *a, **kw):   # a git killed here as the promotion went out
            got = net(wt, *a, **kw)
            if "--atomic" in a:
                lock.write_text("")
            return got
        with patch.object(r._br(), "net", side_effect=sent):
            for _ in range(2):
                self.call("rebuild", "--finish", *self.verdicts("S2"), want=4)
                self.assertIn(str(lock), self.err)
                self.assertIn("run the same line once more in a minute", self.err)
                self.assertNotIn("six times", self.err)
        self.assertEqual(self.rows(), [])
        lock.unlink()
        self.assertEqual(self.call("rebuild", "--finish", *self.verdicts("S2"))["action"], "promoted")

    def test_a_loop_that_ended_meanwhile_has_the_promotion_and_no_extra_round(self):
        self.standing()
        publish = r._br().publish_redesign

        def ended(*a):
            path = self.state / "build-review.json"
            path.write_text(json.dumps(dict(json.loads(path.read_text()), ended=int(time.time()))))
            return publish(*a)
        with patch.object(r._br(), "publish_redesign", side_effect=ended):
            got = self.call("rebuild", "--finish", *self.verdicts("S2"))
        self.assertEqual((got["action"], got["tip"]), ("promoted", v.git(self.wt, "rev-parse", "HEAD")))
        self.assertIn("no open build loop", got["why"])
        self.assertIn("Where this answer has a `why`, the loop or its step ended meanwhile and no extra round comes", got["next"])
        self.assertEqual([(x["outcome"], x["why"]) for x in self.rows()], [("replaced", got["why"])])
        self.assertEqual(self.call("rebuild", "--finish", *self.verdicts("S2")), got)

    def test_what_promote_has_no_road_for_costs_no_check_no_review_and_no_judge(self):
        self.built(**{".gitignore": "# nothing\n"})
        self.dropped(self.call("rebuild", "--finish"), "it takes a rule out of .gitignore")
        self.assertEqual(self.checks(), [])
        self.setUp()
        v.git(self.wt, "update-index", "--add", "--cacheinfo", "160000,%s,sub" % self.head)
        v.git(self.wt, "commit", "-qm", "a submodule")
        self.head = v.git(self.wt, "rev-parse", "HEAD")
        (self.wt / "sub").mkdir()
        time.sleep(1.1)   # a review counts for the round after it by its whole second
        self.reviewed(self.wt, self.head, "shop")
        got = self.ask("--check", "green")
        self.assertEqual((got["action"], "it holds a submodule" in got["why"]), ("patch", True), got)
        self.assertEqual((self.rows(), (self.state / "approach.json").exists()), ([], False), "nothing was reserved")

    def test_a_candidate_that_fails_is_dropped_before_any_review(self):
        self.built(**{"shop.py": "c = 3\n" * 12})
        self.dropped(self.call("rebuild", "--finish"), "production additions grow from 8 to 12")
        self.assertNotIn("at_bar", self.rows()[0]["candidate"], "no review counted it")
        self.assertEqual(self.checks(), [])

    def test_a_red_check_or_a_missing_answer_is_a_patch(self):
        self.built(**{"REBUILD-ANSWER.md": "Rebuilt.\n"})
        self.dropped(self.call("rebuild", "--finish"), "names no regression case")
        self.setUp()
        self.ci("1 FAILED test_shop")
        self.built()
        self.dropped(self.call("rebuild", "--finish"), "its check did not pass: FAILED test_shop")

    def test_a_held_check_goes_on_from_the_measured_commit(self):
        self.built()
        self.ci("75 PENDING CI")
        self.call("rebuild", "--finish", want=4)
        self.assertIn("PENDING CI; wait ten minutes, then run the same line again: it answers `patch` itself", self.err)
        self.assertEqual((self.rows(), self.kept()["action"]), ([], "rebuild"), "a hold settles nothing")
        self.ci("0 DONE 2/2")
        self.assertEqual(self.call("rebuild", "--finish")["action"], "review")
        self.assertEqual([len(self.checks()), len({tip for tip, _ in self.checks()})], [2, 1])
        self.assertEqual(self.rows(), [])

    def test_prepare_after_the_measure_names_finish(self):
        self.built()
        self.ci("75 PENDING CI")
        self.call("rebuild", "--finish", want=4)
        self.call("rebuild", "--prepare", want=2)
        self.assertIn("rebuild %s --finish" % self.wt, self.err)
        self.ci("0 DONE 2/2")
        self.assertEqual(self.call("rebuild", "--finish")["action"], "review")
        self.call("rebuild", "--prepare", want=2)

    def test_a_copy_that_is_gone_is_made_again_or_a_patch(self):
        self.ruled()
        for _ in range(2):
            got = self.call("rebuild", "--prepare")
            self.assertTrue(Path(got["prompt"]).is_file())
            r.drop(self.wt, Path(got["folder"]).parent)
        self.dropped(self.call("rebuild", "--finish"), "the agent's copy is gone")

    def test_a_check_with_no_answer_for_hours_is_a_patch(self):
        self.built()
        self.ci("75 PENDING CI")
        for _ in range(5):
            self.call("rebuild", "--finish", want=4)
        own = json.loads((self.state / "rebuild.json").read_text())
        self.put(self.state, **{"rebuild.json": json.dumps(dict(own, asked=own["asked"] - self.br.REBUILD_CHECK_S - 1))})
        self.dropped(self.call("rebuild", "--finish"), "its check gave no answer in 3 hours: held: ")

    def test_killed_checks_leave_no_copy_and_end_in_a_patch(self):
        self.built()
        self.ci("wait")
        for n in range(1, 4):
            at = self.state / "rebuild.json"
            if n == 3:   # the first call past the time still asks
                own = json.loads(at.read_text())
                self.put(self.state, **{"rebuild.json": json.dumps(dict(own, asked=own["asked"] - self.br.REBUILD_CHECK_S - 1))})
            cut = self.finishing(n)
            os.killpg(cut.pid, signal.SIGKILL)
            cut.communicate()
            self.assertLessEqual(len(list(self.wt.parent.iterdir())), 3, "the check's own copy, and the agent's at the first")
        self.dropped(self.call("rebuild", "--finish"), "its check gave no answer in 3 hours")
        self.assertEqual(len(self.checks()), 3)

    def test_a_check_that_can_never_answer_is_a_patch_at_once(self):
        self.built()
        self.ci("2 REFUSED no check line")
        self.dropped(self.call("rebuild", "--finish"), "REFUSED no check line")

    def github(self, *prs, code=200):
        """GitHub as the core's api() gives it: the open pull requests PRS, (number, branch, commit) each, and what was asked."""
        asked = []

        def api(method, path, body=None, **_):
            asked.append((method, path.partition("?")[0], body))
            return code, [{"number": n, "head": {"ref": ref, "sha": sha}} for n, ref, sha in prs] if method == "GET" else {"number": 1}
        for name, value in (("repo_slug", lambda url: "o/shop"), ("api", api)):
            p = patch.object(r.common, name, value)
            p.start()
            self.addCleanup(p.stop)
        return asked

    def test_the_replacements_own_pull_request_alone_is_closed_once_it_was_checked(self):
        self.built()
        self.ci("75 PENDING CI")
        self.call("rebuild", "--finish", want=4)
        tip = json.loads((self.state / "rebuild.json").read_text())["tip"]
        name = "%s--redesign-%s" % (MINE, tip[:12])
        self.ci("0 DONE 2/2")
        self.github(code=0)
        got = self.call("rebuild", "--finish")
        self.assertEqual(got["action"], "review", "a close that fails holds nothing")
        self.assertIn("may stay open, on " + name, self.err)
        asked = self.github((7, name, tip), (8, name, self.head), (9, MINE, tip))
        self.reviewed(got["folder"], got["tip"])
        self.assertEqual(self.call("rebuild", "--finish", "--found", "0")["action"], "promoted")
        self.assertEqual([x[:2] for x in asked], [("GET", "/repos/o/shop/pulls"), ("POST", "/repos/o/shop/issues/7/comments"), ("PATCH", "/repos/o/shop/pulls/7")])
        self.assertEqual(asked[2][2], {"state": "closed"})
        self.assertIn("the build's branch has it as one commit", asked[1][2]["body"])
        self.call("rebuild", "--finish", "--found", "0")
        self.assertEqual(len(asked), 3)
        self.assertIn(name, v.git(self.top / "origin.git", "for-each-ref"), "its branch stays")

    def test_an_end_settles_an_open_replacement_and_leaves_nothing_of_it(self):
        self.built()
        self.ci("75 PENDING CI")
        self.call("rebuild", "--finish", want=4)
        tip = json.loads((self.state / "rebuild.json").read_text())["tip"]
        self.put(self.wt.parent / "two-redesign.leftover" / "two", a="x")
        asked = self.github((7, "%s--redesign-%s" % (MINE, tip[:12]), tip))
        self.call("end", "--outcome", "held", "--why", "x")
        self.assertEqual(([(x["outcome"], x["candidate"]["code"]) for x in self.rows()], [x.name for x in self.wt.parent.iterdir()], len(asked)),
                         ([("discarded", 5)], ["two"], 3))
        self.call("rebuild", "--finish", want=2)
        self.assertEqual(len(asked), 3)

    def test_a_project_the_check_refuses_is_a_no_and_nothing_to_wait_for(self):
        self.put(self.top, road="check: no `- check:` command line in AGENTS.md (prose is run by hand)")
        got = self.ask("--check", "green")
        self.assertEqual((got["action"], "its check does not run on CI" in got["why"]), ("patch", True), got)

    def test_where_the_check_runs_here_alone_no_judge_is_asked(self):
        self.put(self.top, road="local — no workflow on main")
        for colour in ("none", "green"):   # said before a check of the reviewed head is asked for
            got = self.ask("--check", colour)
            self.assertEqual((got["action"], "its check does not run on CI" in got["why"]), ("patch", True), got)
        rows = [json.loads(x) for x in Path(os.environ["BUILD_REVIEW_LOG"]).read_text().splitlines()]
        self.assertEqual([x["kind"] for x in rows], ["early-unjudged"], "in no arm, and the chance is not spent")
        self.assertFalse((self.state / "approach.json").exists())
        with patch.object(v, "ci_road", return_value=None):
            self.assertIn("gave no answer", self.ask_held())
        self.put(self.top, road="ci")
        self.ruled()
        with patch.object(v, "ci_road", return_value=None):
            self.call("rebuild", "--prepare", want=4)
        self.assertEqual(self.call("rebuild", "--prepare")["action"], "spawn", "no answer drops nothing")

    def ask_held(self):
        got = self.call("approach", "--verdicts", str(self.top / "pilot.txt"), "--check", "green", want=4)
        self.assertEqual(got["action"], "patch")
        return got["why"]

    def test_where_the_check_runs_here_alone_no_agent_is_started(self):
        self.ruled()
        self.put(self.top, road="local — no workflow on main")
        got = self.call("rebuild", "--prepare")
        self.dropped(got, "its check does not run on CI")

    def test_a_path_that_only_leads_to_the_worktree_costs_no_other_build_its_work(self):
        for spell in (lambda: ".", lambda: "%s/" % self.wt, lambda: self.wt / "tests", lambda: self.top / "link"):
            with self.subTest(at=str(spell())):
                self.setUp()
                other, was = self.wt.parent / "other", os.getcwd()
                v.git(self.main, "worktree", "add", "-q", "-b", "claude/x/2026-12-02-other", str(other))
                self.put(other, **{"unsaved.py": "x = 1\n"})
                (self.top / "link").symlink_to(self.wt)
                self.ruled()
                os.chdir(self.wt)
                try:
                    got = self.call("rebuild", "--prepare", at=spell())
                    self.assertEqual((got["action"], Path(got["folder"]).name), ("spawn", "two"))
                    self.put(got["folder"], **{"shop.py": "c = 3\n" * 12, "REBUILD-ANSWER.md": SAID})
                    self.assertEqual(self.call("rebuild", "--finish", at=spell())["action"], "patch")
                finally:
                    os.chdir(was)
                self.assertEqual((sorted(x.name for x in self.wt.parent.iterdir()), (other / "unsaved.py").read_text()), (["other", "two"], "x = 1\n"))

    def test_nothing_is_promoted_on_an_empty_file_or_a_tip_no_review_read(self):
        self.built()
        got = self.call("rebuild", "--finish")
        self.call("rebuild", "--finish", "--found", "0", want=2)
        self.assertIn("no review of the replacement", self.err)
        self.reviewed(got["folder"], self.head)
        self.call("rebuild", "--finish", "--found", "0", want=2)
        self.reviewed(got["folder"], got["tip"])
        self.put(self.top, **{"new.txt": ""})
        self.call("rebuild", "--finish", "--verdicts", str(self.top / "new.txt"), "--items", "1", want=2)
        self.assertIn("holds no verdict", self.err)
        self.call("rebuild", "--finish", "--verdicts", str(self.top / "none.txt"), "--items", "1", want=2)
        self.assertEqual((r._off(self.wt, self.head, MINE), self.rows(), Path(got["folder"]).is_dir()), ("", [], True))
        self.assertEqual(self.call("rebuild", "--finish", "--found", "0")["action"], "promoted", "a refusal spent nothing")

    def test_only_a_build_sessions_own_ruling_is_rebuilt(self):
        self.call("rebuild", "--prepare", want=2)
        self.ruled()
        for more in ({"action": "settled"}, {"action": "judge"}, {"session": "another"}, {"branch": "claude/x/other"}):
            with self.subTest(more=more):
                was = self.kept()
                self.kept(**more)
                self.call("rebuild", "--prepare", want=2)
                self.kept(**was)
        self.call("rebuild", "--finish", want=2)
        self.put(self.state, **{"autofinish.json": json.dumps({"session": SESSION})})   # a landing's own run
        self.call("rebuild", "--prepare", want=2)
        self.call("design-pass", want=2)
        self.assertEqual([x.name for x in self.wt.parent.iterdir()], ["two"])
        text = (v.HERE.parent / "lib" / "review-loop.md").read_text()   # and no other loop's words name either verb
        asks = [x for x in text.splitlines() if "approach @wt@" in x or "rebuild @wt@" in x or "design-pass @wt@" in x]
        self.assertEqual([x.split()[0] for x in asks], ["[build]"] * 2)

    def finishing(self, nth):
        """`rebuild --finish` in a process group of its own, once its check, the NTH in all, is at work."""
        call = subprocess.Popen([sys.executable, str(v.HERE / "build-review"), "rebuild", str(self.wt), "--finish"],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        self.addCleanup(lambda: call.poll() is None and call.kill())
        for _ in range(600):
            if len(self.checks()) >= nth or call.poll() is not None:
                break
            time.sleep(0.1)
        self.assertEqual(len(self.checks()), nth)
        return call

    def test_a_second_call_waits_for_the_first_and_sweeps_nothing_of_it(self):
        self.built()
        self.ci("wait")
        first = self.finishing(1)
        was = sorted(self.wt.parent.iterdir())
        self.call("rebuild", "--finish", want=4)
        self.assertIn("another call of it is at work here", self.err)
        self.br.sweep_copies(str(self.wt), str(self.main), self.state / "build-review.json", "the next session")
        self.assertEqual(sorted(self.wt.parent.iterdir()), was)
        self.ci("0 DONE 2/2")
        self.assertEqual((json.loads(first.communicate(timeout=120)[0])["action"], len(self.checks())), ("review", 1))

    def test_a_run_killed_in_the_check_goes_on_from_what_was_measured(self):
        self.built()
        with patch.object(r, "_checked", side_effect=lambda *a: a[5](a[4], a[0]["tip"])), \
                patch.object(r, "drop"), patch.object(r, "candidate_check", return_value=Mock(side_effect=KeyboardInterrupt)), \
                self.assertRaises(KeyboardInterrupt):
            self.call("rebuild", "--finish")
        got = self.call("rebuild", "--finish")
        self.assertEqual((got["action"], self.rows()), ("review", []))
        self.br.sweep_copies(str(self.wt), str(self.main), self.state / "build-review.json", SESSION)
        self.assertTrue(Path(got["folder"]).is_dir(), "its own session's replacement stands")
        self.br.sweep_copies(str(self.wt), str(self.main), self.state / "build-review.json", "the next session")
        self.assertEqual([x.name for x in self.wt.parent.iterdir()], ["two"])

    def test_a_decision_cut_before_its_line_is_settled_by_the_same_call(self):
        self.standing()
        with patch.object(self.br, "settle_approach", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.call("rebuild", "--finish", *self.verdicts("S1"))
        self.assertEqual(self.rows(), [])
        self.dropped(self.call("rebuild", "--finish", *self.verdicts("S1")), "left an S1 standing")

    def test_in_shadow_the_loop_is_as_if_it_never_asked(self):
        def loop(asks):
            self.setUp()
            self.mode = "shadow"
            if asks:
                was = self.seen()
                got = self.ask("--check", "none")
                self.assertEqual((got["action"], "check the reviewed head" in got["why"], self.seen()), ("patch", False, was))
            else:
                self.put(self.top, **{"pilot.txt": report(*("S2",) * 7)})
            self.put(self.wt, **{"shop.py": "a = 1\n" + "b = 3\n" * 8})
            self.commit(self.wt)
            got = self.recorded("--verdicts", str(self.top / "pilot.txt"), "--fixed", "7", "--left", "0")
            words = json.dumps([got, self.call("cap"), self.call("narrow")], sort_keys=True).replace(str(self.top), "<top>")
            return re.sub(r"\b([0-9a-f]{7,64}|\d{10})\b", "#", words)   # commits and times
        self.assertEqual(loop(True), loop(False))

    def seen(self):
        """All a call could write: the refs here and on origin, the git dir's records, the worktree and the log."""
        log = Path(os.environ["BUILD_REVIEW_LOG"])
        return (v.git(self.main, "for-each-ref"), v.git(self.top / "origin.git", "for-each-ref"), v.git(self.wt, "status", "--porcelain"),
                {x.name: x.read_bytes() for x in self.state.glob("*")}, log.read_bytes() if log.exists() else b"")

    def test_a_killed_runs_copy_goes_and_nothing_elses_does(self):
        home = self.wt.parent
        self.put(home, **{"two-redesign.abcdefgh/two/shop.py": "x", "two-redesign.abcdefgh/prompt.md": "x",
                          "two-redesign.ijklmnop/two-reviewed/a": "x", "two-redesign.linked00/.git": "gitdir: x", "two-redesign.linked00/a": "x",
                          "one-redesign.abcdefgh/one/a": "x", "two-redesign.v2/notes": "x"})
        v.git(self.main, "worktree", "add", "-q", "--detach", str(home / "two-redesign.worktree" / "two"))   # nobody's copy
        self.put(home, **{"two-redesign.foreign0/two/.git": "gitdir: /elsewhere"})
        (home / "two-redesign.linkaway").symlink_to(self.main)
        stay = {"two", "two-redesign.linked00", "one-redesign.abcdefgh", "two-redesign.v2", "two-redesign.worktree", "two-redesign.foreign0", "two-redesign.linkaway"}
        self.put(home, **{"two-redesign.keepthis/two/a": "x"})
        r.sweep(self.wt, home / "two-redesign.keepthis")
        self.assertEqual({x.name for x in home.iterdir()}, stay | {"two-redesign.keepthis"})
        for at in (home, self.wt, self.main, home / "two-redesign.keepthis" / "two", self.top, "", ".", home / "one-redesign.abcdefgh"):
            with contextlib.redirect_stderr(io.StringIO()) as said:
                r.drop(self.wt, at)
            self.assertIn("stays: it is no copy's folder", said.getvalue())
        with patch.object(r.common, "worktree_records", return_value=[]), contextlib.redirect_stderr(io.StringIO()):
            r.drop(self.wt, home / "two-redesign.keepthis")   # records that do not read
        self.assertEqual({x.name for x in home.iterdir()}, stay | {"two-redesign.keepthis"})
        r.sweep(self.wt / "tests")
        self.assertEqual({x.name for x in home.iterdir()}, stay)
        self.assertTrue((self.main / "shop.py").exists())


class ClaudeSplitTests(test_design_pass.DesignPassTests):
    """A split on a Claude build gets its design pass: by a free vendor, or by a fresh architect its session starts."""

    def setUp(self):
        super().setUp()
        self.br.save(self.br.where(self.wt)[0], {"branch": test_design_pass.BRANCH, "session": SESSION, "split": self.split})
        env = patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=SESSION)
        env.start()
        self.addCleanup(env.stop)

    def pass_(self, *args, want=0):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(self.br, "split_refusal", return_value=(None, self.split)), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err), patch.dict(os.environ, dict.fromkeys(
                    ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"), "claude")):
            self.assertEqual(self.br.main(["design-pass", str(self.wt), *args]), want, err.getvalue())
        self.err = err.getvalue()
        return json.loads(out.getvalue() or "null")

    def test_a_free_vendor_gives_the_pass_and_the_hold_clears(self):
        self.assertEqual(self.held("S3"), 3)
        with patch.object(v, "turn", return_value={"last_answer": test_design_pass.ANSWER, "cost": {}}), \
                patch.object(v, "resolve_role", return_value=dict(self.role)), patch.object(v, "fence") as fence, \
                patch.object(vendorreview, "ready", return_value=None), patch.object(v, "vendor_home", return_value=contextlib.nullcontext()):
            got = self.pass_()
        self.assertEqual((got["action"], got["step"], got["stamped"], self.held("S3")), ("done", "S3", ["S1"], 0))
        self.assertEqual({c.args[1] for c in fence.call_args_list}, {"antigravity"}, "the fence judges the vendor, never the Claude build")

    def test_a_turn_that_tainted_the_worktree_ends_the_run_with_no_more_git(self):
        def tainted(*_, **__):
            git.start()
            raise v.Tainted("the turn changed git's code-running config")
        git = patch.object(subprocess, "run", side_effect=AssertionError("git after a tainted turn"))
        self.addCleanup(patch.stopall)
        with patch.object(v, "design_pass", side_effect=tainted):
            got = self.pass_(want=4)
        self.assertEqual((got["action"], got["tainted"]), ("held", True))
        self.assertIn("run no git", got["next"])

    def test_with_none_free_a_fresh_architects_answer_clears_it(self):
        for role in (dict(return_value=dict(self.role, provider="claude", fallback="same")), dict(side_effect=v.LimitStop("spent"))):
            was = self.state()
            with patch.object(v, "resolve_role", **role):
                got = self.pass_()
            self.assertEqual((got["action"], self.state()), ("spawn", was))
        prompt = Path(got["prompt"]).read_text()
        for words in ("[S2] the total skips a returned line", "you did not write this", "APPROACH: the assumption that failed"):
            self.assertIn(words, prompt)
        reply = self.wt.parent / "reply.txt"
        reply.write_text("no fields")
        self.pass_("--reply", str(reply), want=2)
        self.assertIn("the step stays held for one", self.err)
        self.assertEqual((self.state(), self.held("S3")), (was, 3))
        reply.write_text(test_design_pass.ANSWER)
        got = self.pass_("--reply", str(reply))
        self.assertEqual((got["action"], got["stamped"], self.held("S3")), ("done", ["S1"], 0))
        self.assertRegex(v.git(self.wt, "log", "-1", "--format=%B", "HEAD^"), v._keel()[1].AGENT_TRAILER_RE)


for name in [x for x in dir(test_design_pass.DesignPassTests) if x.startswith("test_")]:   # its fixture alone is wanted here
    setattr(ClaudeSplitTests, name, None)

unittest.main(argv=[sys.argv[0], *sys.argv[3:]], verbosity=2)
