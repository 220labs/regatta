"""`build-review compare --ab` (S28 of docs/early-redesign-2026-12-16.md): the half-and-half's decisions listed once, by the
original step, from a synthetic log and through the verb. No network. Run by test_build_review.sh, or alone."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
BR = ROOT / "modules/wharf-runs/bin/build-review"
loader = importlib.machinery.SourceFileLoader("br_arms", str(BR))
br = importlib.util.module_from_spec(importlib.util.spec_from_file_location("br_arms", str(BR), loader=loader))
loader.exec_module(br)

T0, DAY = 1798000000, 86400
S1, S2, BOTH_DOCS = "shop:docs/plan.md#S1", "shop:docs/plan.md#S2", "shop:docs/a%20b.md#S1,S2+docs/plan.md#S9"
JUDGE = {"provider": "codex", "model": "mm", "effort": "high", "fallback": "other"}


class Arms(unittest.TestCase):
    """A log folder with two hosts' copies, and a registry whose `vault` is confidential."""

    def setUp(self):
        hold = tempfile.TemporaryDirectory()
        self.addCleanup(hold.cleanup)
        self.logs = Path(hold.name).resolve() / "logs"
        self.logs.mkdir()
        self.rows, self.sealed, self.registry_bad, self.made = [], {"quiet": {"confidential": True, "repos": ["org/vault"]}}, None, 0
        core = types.SimpleNamespace(read_registry=lambda: ({"scopes": self.sealed}, self.registry_bad),
                                     scope_of_repo=lambda name, reg: (next(iter(reg["scopes"])) if name.endswith("vault") else None, None))
        for patch in (mock.patch.object(br, "core", lambda: core), mock.patch.dict(os.environ, {"BUILD_REVIEW_LOG": str(self.logs / "none")})):
            patch.start()
            self.addCleanup(patch.stop)

    def row(self, branch, arm, at=T0, step=S1, signal="E1", verdict="REDESIGN_IN_PLACE", outcome=None, role=JUDGE, **more):
        """S16's row, made by the function that makes the real one; ARM None is a step the draw did not decide."""
        self.made += 1
        got = {"code": 0, "why": "", "tip": "%040x" % self.made, "mode": "ab" if arm else "triage", "branch": branch, "session": "s-" + branch, "project": "shop",
               "repo": "/srv/projects/shop", "step": step, "reviewed": "%040x" % (self.made + 900), "arm": arm or "control", "gated": False, "gated_mode": "off",
               "signal": signal, "count_round": 1, **more}
        out = br.approach_row(got, {"verdict": verdict, "valid": True, "role": role} if verdict else {"role": role}, outcome or ("replaced" if arm == "treatment" else "withheld"))
        self.rows.append({**out, "at": at})
        return self.rows[-1]

    def event(self, kind, branch, reviewed, at=T0, **more):
        self.rows.append({"kind": kind, "project": "shop", "branch": branch, "session": "s", "reviewed": reviewed, "at": at, **more})
        return self.rows[-1]

    def call(self, *args, rc=0, rows=None, raw=""):
        text = "".join(x if isinstance(x, str) else json.dumps(x) + "\n" for x in (self.rows if rows is None else rows))
        (self.logs / "build-review.jsonl").write_text(text + raw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = br.main(["compare", "--ab", "--logs", str(self.logs), *args])
        self.assertEqual(code, rc, err.getvalue())
        return out.getvalue() if rc == 0 else out.getvalue() + "|" + err.getvalue()

    def read(self, *args, **kw):
        return json.loads(self.call("--json", *args, **kw))

    def left_out(self, step, *whys, arm, args=()):
        """STEP's family is named once with WHYS and is in no other figure, in either order of the input."""
        apart = []
        for rows in (self.rows, self.rows[::-1]):
            got = self.read(*args, rows=rows)
            apart.append(got.pop("not_followed"))
            without = self.read(*args, rows=[r for r in rows if r.get("step") != step])
            self.assertEqual(without.pop("not_followed"), {"count": 0, "arms": {}, "roots": []})
            for one in (got, without):   # the log's own horizon and what stands in it are no figure of a root
                one.pop("coverage")
            self.assertEqual(got, without)
        self.assertEqual(*apart)
        self.assertEqual((apart[0]["count"], apart[0]["arms"]), (1, {arm: 1}))
        root = apart[0]["roots"][0]
        self.assertEqual((root["step"], root["arm"], root["why"]), (step, arm, sorted(whys)))
        self.assertEqual(self.call(*args).count(step + " "), 1)
        return root

    def test_a_copied_reservation_is_one_decision(self):
        first = self.row("claude/h/a", "treatment", at=T0 + 60)
        host = self.logs / "h1"
        host.mkdir()
        (host / "build-review.jsonl").write_text(json.dumps(first, ensure_ascii=False) + "\n")
        (self.logs / "h2").mkdir()
        (self.logs / "h2" / "build-review.jsonl").symlink_to(host / "build-review.jsonl")
        self.rows.append({**first, "at": T0})   # the same line written again
        got = self.read()
        self.assertEqual((got["arms"]["treatment"]["decisions"], got["arms"]["treatment"]["retried"], got["roots"][0]["first_settled"]), (1, 0, T0))
        self.assertEqual([x["from"] for x in got["coverage"]["logs"]], [".", "h1"])
        self.rows[-1]["outcome"] = "discarded"   # and one that says otherwise
        self.row("claude/h/b", "control", step=S2)
        root = self.read()["not_followed"]["roots"][0]
        self.assertEqual((root["why"], root["arm"], len(root["decisions"])), (["copies of one reservation disagree"], "treatment", 2))

    def test_one_reservation_under_two_steps_leaves_both_out(self):
        row = self.row("claude/h/a", "treatment")
        self.rows.append({**row, "step": S2})
        got = self.read()
        self.assertEqual(([r["step"] for r in got["not_followed"]["roots"]], got["roots"]), ([S1, S2], []))

    def test_a_copy_under_a_sealed_step_leaves_the_open_one_out(self):
        row = self.row("claude/h/a", "treatment")
        self.rows.append({**row, "step": "vault:docs/plan.md#S1"})
        got = self.read()
        self.assertEqual((got["not_followed"]["roots"][0]["why"], got["roots"], got["lines"]["fenced"]), (["copies of one reservation disagree"], [], 1))
        self.assertNotIn("vault", self.call())

    def test_a_retry_on_another_branch_is_the_same_root(self):
        self.row("claude/h/a-redo", "control", at=T0 + DAY, step=BOTH_DOCS, signal="", verdict=None, outcome="lost")
        self.row("claude/h/a", "control", step=BOTH_DOCS)
        self.row("claude/h/a", None, at=T0 + 2 * DAY, step=BOTH_DOCS, verdict=None, outcome="lost")   # in the root's list, in no arm's row
        self.row("claude/h/b", "control", step="shop:@claude/h/b", role={"provider": "claude", "agent": "reviewer-high"})
        got = self.read()
        root = got["roots"][1]
        self.assertEqual((root["step"], root["signal"], root["branches"], [d["arm"] for d in root["decisions"]]),
                         (BOTH_DOCS, "E1", ["claude/h/a", "claude/h/a-redo"], ["control", "control", None]))
        self.assertEqual({k: v for k, v in got["arms"]["control"].items() if v},
                         {"roots": 2, "signalled": 2, "retried": 1, "decisions": 3, "no ruling": 1})
        self.assertEqual((got["unassigned"]["no_arm"], got["arms"]["treatment"]["roots"], got["identities"]), (1, 0, "provisional"))
        # the first assigned decision places the whole family, and a day before it leaves the family whole
        self.assertEqual(len(self.read("--since", "2026-12-24")["roots"]), 0)
        self.assertEqual(self.read("--since", "2026-12-24")["unassigned"]["no_arm"], 0)
        self.assertEqual(len(self.read("--since", "2026-12-22")["roots"][1]["decisions"]), 3)
        text = self.call()
        self.assertIn("claude/h/a-redo: -, lost (no ruling)", text)
        self.assertIn("not read by this version:", text)

    def test_a_second_decision_on_one_branch_is_no_retry(self):
        for arm, n in (("treatment", 2), (None, 1)):
            self.rows = []
            self.row("claude/h/a", "treatment")
            self.row("claude/h/a", arm)
            got = self.read()["arms"]["treatment"]
            self.assertEqual((got["decisions"], got["retried"]), (n, 0))

    def test_the_first_assigned_decision_gives_the_root_its_signal(self):
        """Neither an earlier decision in no arm, nor a retry's own signal, says what the root was asked for."""
        self.row("claude/h/a-0", None, at=T0 - DAY)
        self.row("claude/h/a", "control", signal="", gated=True, gated_mode="ab")
        self.row("claude/h/a-redo", "control", at=T0 + DAY)
        self.row("claude/h/b-0", None, step=S2)
        self.row("claude/h/b", "treatment", step=S2, at=T0 + 1)
        got = self.read()
        self.assertEqual([(r["arm"], r["signal"], r["gated"], r["first_settled"]) for r in got["roots"]],
                         [("control", "", True, T0), ("treatment", "E1", False, T0 + 1)])
        self.assertEqual({k: v for k, v in got["arms"]["control"].items() if v}, {"roots": 1, "proposal alone": 1, "gated": 1, "retried": 1, "decisions": 2})
        self.assertEqual({k: v for k, v in got["arms"]["treatment"].items() if v}, {"roots": 1, "signalled": 1, "decisions": 1})

    def test_what_a_ruling_lacks(self):
        self.row("claude/h/a", "control", verdict=None, outcome="lost", role=None)   # a judge that raised was never named
        self.row("claude/h/a", "control", at=T0 + 1, role=None)
        self.row("claude/h/a", "control", at=T0 + 2)["valid"] = False
        self.row("claude/h/a", "control", at=T0 + 3, role={"provider": None, "agent": "reviewer-high"})
        got = self.read()
        self.assertEqual([d["missing"] for d in got["roots"][0]["decisions"]], [["no ruling", "no judge named"], ["no judge named"], ["the ruling was not valid"], []])
        self.assertEqual([got["arms"]["control"][k] for k in ("no ruling", "the ruling was not valid", "no judge named")], [1, 1, 2])

    def test_a_signal_of_no_step_and_the_decision_on_its_commit(self):
        """A decision removes it, one of a root not followed too; two copies of one second read alike in either order."""
        judged = self.row("claude/h/a", "treatment")
        self.row("claude/h/a-redo", "control", at=T0 + 9)
        self.event("early-unjudged", "claude/h/a", judged["reviewed"], signal="E1", step="")
        got = self.read()
        self.assertEqual((got["not_followed"]["count"], got["unassigned"]["unjudged"]), (1, 0))
        self.rows = [self.row("claude/h/b", "control")]
        for step in (S1, ""):
            self.event("early-unjudged", "claude/h/b", "f" * 40, at=T0 + 5 * DAY, signal="E1", step=step)
        self.assertEqual(*(self.read("--since", "2026-12-24", rows=rows)["unassigned"] for rows in (self.rows, self.rows[::-1])))

    def test_two_arms_and_a_second_failure_leave_the_root_out_once(self):
        self.row("claude/h/z", "control", step=S2)
        self.row("claude/h/a", "treatment")
        self.row("claude/h/a-redo", "control", at=T0 + 9)
        self.row("claude/h/a-3", None, at=T0 + 10)
        self.event("early-unjudged", "claude/h/a", "f" * 40, step=S1, signal="E1", why="w")
        root = self.left_out(S1, "its decisions drew both arms", arm="both")
        self.assertEqual((root["parts"], len(root["decisions"])), (["docs/plan.md#S1"], 3))
        self.rows[1]["gated"] = "yes"
        self.left_out(S1, "a decision's gated does not read", "its decisions drew both arms", arm="both")
        self.left_out(S1, "a decision's gated does not read", "its decisions drew both arms", arm="both", args=("--since", "2026-12-22"))

    def test_a_field_that_does_not_read_leaves_the_root_out(self):
        for key, bad, arm in (("arm", "left", "unread"), ("signal", "BLOAT", "control"), ("at", "now", "control"), ("reservation", None, "control"),
                              ("project", "other", "control"), ("outcome", ["x"], "control"), ("branch", "a\ud800\n", "control"), ("valid", 1, "control"),
                              ("session", "", "control"), ("reviewed", None, "control"), ("verdict", 7, "control"), ("judge_agent", "a\n", "control")):
            with self.subTest(key=key):
                self.rows = []
                self.row("claude/h/z", "treatment", step=S2)
                self.row("claude/h/a", "control")[key] = bad
                self.left_out(S1, "a decision's %s does not read" % key, arm=arm)
        del self.rows[-1]["arm"]
        self.assertIn("a decision's arm does not read", self.read()["not_followed"]["roots"][0]["why"])

    def test_a_row_of_no_step_refuses_unless_its_reservation_names_one(self):
        self.row("claude/h/a", "control")
        for bad in (None, "", "shop:docs/plan.md", "docs/plan.md#S1", 7):
            with self.subTest(step=bad):
                self.rows = self.rows[:1]
                self.row("claude/h/b", "control")["step"] = bad
                self.assertEqual(self.call(rc=3), "|build-review: compare --ab refused, nothing read: an early-redesign row names no step that reads\n")
        self.sealed["quiet"]["repos"].append("org/*")   # a glob closes a bare word the registry does not list
        self.assertIn("names no step that reads", self.call(rc=3))
        self.rows[1]["reservation"] = self.rows[0]["reservation"]
        self.assertEqual(self.read()["not_followed"]["roots"][0]["why"], ["a decision's step does not read"])

    def test_what_is_no_signal_and_in_no_arm(self):
        """A proposal alone, BLOAT beside E1, no arm, and a signal later judged, on one input."""
        judged = self.row("claude/h/a", "treatment")
        self.row("claude/h/b", "treatment", step=S2, signal="")
        self.row("claude/h/c", None, step="shop:@claude/h/c")
        self.rows.append(dict(self.rows[-1], at=T0 + 5))
        for rules in (["E1"], ["BLOAT"]):
            self.event("diverge-early", "claude/h/a", "", rules=rules, pilot=1, ceiling=2)
        self.event("early-unjudged", "claude/h/a", judged["reviewed"], at=T0 - 9, signal="E1", step=S1)
        self.event("early-unjudged", "claude/h/d", "d" * 40, signal="E", step="")
        self.event("early-unjudged", "claude/h/d", "d" * 40, at=T0 + 4, signal="E", step="")
        self.event("early-unjudged", "claude/h/d", "e" * 40, at=T0 - 99 * DAY, signal="E", step="")
        got = self.read()
        self.assertEqual((got["arms"]["treatment"]["signalled"], got["arms"]["treatment"]["proposal alone"]), (1, 1))
        self.assertEqual((got["unassigned"], got["lines"]), ({"no_arm": 1, "unjudged": 1}, {"fenced": 0, "torn": 0, "damaged": 0}))
        self.assertEqual(got["coverage"]["newest"], T0 + 5)
        # one that names no early signal is none, and is said; a decision no draw made has a day of its own
        self.event("early-unjudged", "claude/h/d", "c" * 40, signal="BLOAT", step="")
        self.row("claude/h/e", None, at=T0 - 99 * DAY, step="shop:@claude/h/e")
        got = self.read()
        self.assertEqual((got["unassigned"], got["lines"]["damaged"]), ({"no_arm": 1, "unjudged": 1}, 1))
        # the family that began before the day asked for takes its own later signal along
        self.event("early-unjudged", "claude/h/a-redo", "b" * 40, at=T0 + 3 * DAY, signal="E", step=S1)
        self.assertEqual((self.read()["unassigned"]["unjudged"], self.read("--since", "2026-12-24")["unassigned"]["unjudged"]), (2, 0))
        # and the family that began on it or after keeps its own earlier one
        self.rows[-1]["at"] = T0 - 3 * DAY
        self.assertEqual([self.read("--since", d)["unassigned"]["unjudged"] for d in ("2026-12-21", "2026-12-22", "2026-12-24")], [2, 2, 0])
        self.assertEqual({(r["signal"], d["signal"]) for r in got["roots"] for d in r["decisions"]}, {("E1", "E1"), ("", "")})
        del self.rows[0], self.rows[-1]
        self.assertEqual(self.read()["unassigned"]["unjudged"], 2)   # no decision on it: still unjudged

    def test_a_damaged_line(self):
        self.row("claude/h/a", "control")
        whole = json.dumps(self.rows[0])
        self.assertIn("is damaged and speaks of an early redesign", self.call(raw=whole[:-9] + "\n", rc=3))
        # one of another kind is counted; one that never gets to its project may be a confidential scope's, whatever it says
        got = self.read(raw='{"kind": "diverge", "project": "shop", "x": \n{"at": 5, "kind": "early-redesign", "proj\n\0\0\n{"project": "shop"}{"project": "vault"}\n{"no": "project"}\n')
        self.assertEqual((got["lines"], len(got["roots"])), ({"fenced": 1, "torn": 3, "damaged": 1}, 1))
        self.assertIn("3 damaged lines whose project does not read", got["bars_a_go"])
        self.sealed = {}   # with no confidential scope every line is open
        self.assertIn("is damaged and speaks of an early redesign", self.call(raw='{"at": 5, "kind": "early-redesign", "proj\n', rc=3))
        self.assertEqual(self.read(raw="\0\0\n")["lines"], {"fenced": 0, "torn": 0, "damaged": 1})

    def test_a_row_glued_to_the_one_before_it_is_never_the_fences(self):
        """A write cut anywhere, with the next append on its line: refused, or counted apart from the fence with a bar."""
        whole = json.dumps(self.row("claude/h/b", "control"), sort_keys=True)
        sealed = {"project": "vault", "repo": "/srv/projects/org/vault", "step": "vault:docs/plan.md#S1"}
        rs, arm, log = br.reader_scores(), br.arm_scores(), self.logs / "build-review.jsonl"
        for first in (self.row("claude/h/a", "control"), {**self.rows[-1], **sealed}, {"branch": "claude/h/v", "ended": T0, "outcome": "clean", "rounds": [], **sealed}):
            cut = json.dumps(first, sort_keys=True)
            fence, count, refused = rs.Fence(br.core()), {"torn": 0, "damaged": 0}, 0
            for n in range(1, len(cut)):
                log.write_text(cut[:n] + whole + "\n")
                try:
                    self.assertEqual(list(arm.lines_of(log, fence, rs, count)), [])
                except rs.Refused:
                    refused += 1
            self.assertEqual((fence.left, count["torn"] + refused, count["damaged"]), (0, len(cut) - 1, 0))
            self.assertGreater(count["torn"], 0)
        for line in ('{"project": "sh\\op", "x": 1}', '{"project": "sh\0op"}', '{"project": "shop", "a\0b": 1}', '{"kind": "early-redesign", "at": }', '{"kind": "early-redesign"} trailing', "[" * 9999):
            self.assertEqual(self.read(rows=[], raw=line)["lines"], {"fenced": 0, "torn": 1, "damaged": 0})
        self.assertEqual(self.read(rows=[], raw='{"project": null, "x": [1.5e-3, -2, true, NaN], "y": {}}')["lines"]["fenced"], 1)

    def test_a_confidential_row_is_never_decoded(self):
        self.row("claude/h/a", "control")
        hidden = self.row("claude/h/secret", "treatment", step="vault:docs/plan.md#S1", project="vault", repo="/srv/projects/org/vault")
        crossed = self.row("claude/h/crossed", "treatment", step="vault:docs/plan.md#S1")   # an open row that names a sealed step
        hidden["why"] = "words of the vault"
        decoded, real = [], json.loads
        with mock.patch.object(json, "loads", lambda s, **kw: (decoded.append(s), real(s, **kw))[1]):
            text = self.call("--json") + self.call()
        self.assertFalse([s for s in decoded if hidden["why"] in s])
        self.assertTrue([s for s in decoded if crossed["branch"] in s])
        self.assertNotIn("vault", text)
        got = self.read(raw=json.dumps(hidden)[:-40] + "\n")   # a torn one whose project reads is the fence's
        self.assertEqual((got["lines"], got["unassigned"]["no_arm"], len(got["roots"])), ({"fenced": 3, "torn": 0, "damaged": 0}, 0, 1))

    def test_what_does_not_read_refuses(self):
        self.row("claude/h/a", "control")
        (self.logs / "h1").mkdir()
        (self.logs / "h1" / "build-review.jsonl").symlink_to(self.logs / "gone")
        self.assertIn("the log of h1 is a link to nothing", self.call(rc=3))
        (self.logs / "h1" / "build-review.jsonl").unlink()
        (self.logs / "h1" / "build-review.jsonl").mkdir()
        self.assertIn("the log of h1 does not read", self.call(rc=3))
        self.assertIn("the log folder nowhere does not open", self.call("--logs", str(self.logs / "nowhere"), rc=3))
        self.assertIn("is no folder", self.call("--logs", str(self.logs / "build-review.jsonl"), rc=3))
        with mock.patch.object(os, "stat", side_effect=PermissionError(13, "no")), self.assertRaises(br.reader_scores().Refused):
            br.arm_scores().logs(self.logs, br.reader_scores(), None)
        (self.logs / "h1" / "build-review.jsonl").rmdir()
        (self.logs / "h1" / "build-review.jsonl").symlink_to("build-review.jsonl")   # a loop: there, and does not open
        self.assertIn("the log of h1 does not open", self.call(rc=3))
        (self.logs / "h1" / "build-review.jsonl").unlink()
        (self.logs / "h2").symlink_to(self.logs / "gone")   # a host's whole folder, on a share that is not mounted
        self.assertIn("the log of h2 is a link to nothing", self.call(rc=3))
        (self.logs / "h2").unlink()
        self.registry_bad = "torn"
        self.assertTrue(self.call(rc=3).startswith("|"))

    def test_the_verbs_own_refusals_and_an_empty_folder(self):
        for args in (("--readers",), ("--utility",), ("--replay", "x"), ("--repo", str(self.logs))):
            with self.subTest(args=args):
                self.call(*args, rc=2)
        subprocess.run(["git", "init", "-q", str(self.logs.parent / "repo")], check=True)
        self.assertEqual(self.read("--repo", str(self.logs.parent / "repo"))["roots"], [])
        (self.logs / "build-review.jsonl").unlink()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(br.main(["compare", "--ab", "--json", "--logs", str(self.logs)]), 0)
        self.assertIn("no log was found", json.loads(out.getvalue())["bars_a_go"])


if __name__ == "__main__":
    unittest.main()
