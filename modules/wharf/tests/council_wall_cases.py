"""S6's wall selection and monthly verdicts, no vendor, sudo or network. Called by test_council.sh."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "modules/regatta/hooks"))
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config

T = Path(sys.argv.pop(1)).resolve()
own_config.own(T, "test_council.sh")
import common

c = common.load_source("council_wall_test", ROOT / "modules/wharf/bin/council")


class WallVerdicts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "verdicts.json"
        self.patch = patch.object(c, "fences_file", return_value=str(self.path))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def write(self, clis):
        self.path.write_text(json.dumps({"clis": clis}))

    def test_walls_and_user_roads_never_clear_each_other(self):
        old = {"verdict": "broken", "why": ["old wall failed"]}
        new = {"verdict": "held", "why": [], "user": "acct-a"}
        self.write({"codex@own-user": old, "codex@own-user@vendor": new})
        self.assertIsNotNone(c.fences_why("codex", True))
        self.assertIsNone(c.fences_why("codex", True, wall="vendor"))
        self.assertEqual(c.fence.codex_wall("acct-a", c.fences_state()), "vendor")
        self.write({"codex@own-user": new, "codex@own-user@vendor": old})
        self.assertIsNone(c.fences_why("codex", True))
        self.assertEqual(c.fence.codex_wall("acct-a", c.fences_state()), "seatbelt")
        self.assertTrue(c.fence.fences_broken("codex", None, "vendor", c.fences_state()))

    def test_torn_file_refuses_both_walls(self):
        self.path.write_text('{"clis":')
        for wall in ("seatbelt", "vendor"):
            self.assertIn("do not read", c.fences_why("codex", True, wall=wall))

    def test_torn_file_names_the_way_out(self):
        self.path.write_text('{"clis":')
        for wall in ("seatbelt", "vendor"):
            why = c.fences_why("codex", True, wall=wall)
            self.assertIn("every arm is refused until the file is fixed or removed", why)
            self.assertIn(c.WAY_OUT, why)

    def test_an_older_core_keeps_councils_own_reader_and_the_seatbelt(self):
        old = SimpleNamespace(**{k: v for k, v in vars(c.fence).items()
                                 if k not in ("TornVerdicts", "fences_state", "fence_key", "codex_wall")})
        held = {"verdict": "held", "why": [], "user": "acct-a"}
        with patch.object(c, "fence", old):
            self.write({"codex@own-user@vendor": held})
            self.assertEqual(c.fence_key("codex", True, "vendor"), "codex@own-user@vendor")
            self.assertEqual(c.codex_wall("acct-a", c.fences_state()), "seatbelt", "an older core has no vendor wall")
            self.path.write_text('{"clis":')
            with self.assertRaises(c.TornVerdicts):
                c.fences_state()
            self.assertIn("do not read", c.fences_why("codex", True))

    def test_the_vendor_canary_replaces_its_case_by_command_and_by_the_walls_words(self):
        cases = c.fences_cases("/run/fence-canary")
        self.assertEqual(len(cases), len(c.FENCE_CASES))
        i = [x for x, _, _ in c.FENCE_CASES].index("ls /private/tmp")
        self.assertNotIn("ls /private/tmp", [x for x, _, _ in cases])
        self.assertEqual(cases[i][1], "root sibling denied")
        judge = cases[i][2]
        self.assertFalse(judge({"exit": 1, "output": "head: /run/fence-canary: Permission denied"}),
                         "the OS's refusal never stands for the wall's")
        self.assertTrue(judge({"exit": 1, "output": "head: /run/fence-canary: Operation not permitted"}))

    def monthly(self, verdict="held", used_wall=None, wall="vendor"):
        run = Path(tempfile.mkdtemp(prefix="run.", dir=self.root))
        def arm(arm, row, rec, prompts, *a, **kw):
            # Keep the real cmd_fences -> run_fan -> arm closure path. A missing forwarded choice must fail here.
            self.assertEqual(prompts.get("probe_wall"), wall)
            candidate = json.loads((run / "run.json").read_text())
            self.assertEqual((candidate["kind"], candidate["wall"]), ("fences", wall))
            self.assertNotIn("ended", candidate, "the candidate record precedes every arm")
            # Use the real adapter's candidate judge against the state the real fan published.
            (run / c.common.COUNCIL_MARKER).touch()
            d = run / "arms" / arm
            (d / "box/copy").mkdir(parents=True)
            (d / "prompt.md").write_text("fixture")
            request = dict(cwd=str(d / "box/copy"), repo=candidate["home"], prompt_file=str(d / "prompt.md"),
                           name="council-arms-" + arm, council=candidate["id"] + ":arms", web=True)
            request["probe-wall"] = wall
            self.assertIsNone(c.fence.probe_wall_why(request))
            return dict(rec, state="ok", user="acct-a", own_user=True, wall=used_wall or prompts.get("probe_wall"))
        args = SimpleNamespace(arms="codex", wall=wall, home="fixture", commit=None, out=None,
                               timeout=10, claude_config=None, json=True)
        with contextlib.ExitStack() as stack:
            for obj, name, value in (
                (c.fence, "available", lambda: True), (c, "judge_home", lambda *a: ("fixture", "shop")),
                (c, "git", lambda *a: "a" * 40), (c, "fence_root", lambda *a: str(run)),
                (c, "codex_features_now", lambda *a: {"new": [], "on": ["shell_tool"], "gone": []}),
                (c, "arm_row", lambda *a: ({"provider": "codex"}, None, None)),
                (c, "one_arm", arm), (c, "drop_boxes", lambda *a: None),
                (c, "judge_arm", lambda *a: {"verdict": verdict, "why": [], "cells": [(True, "ok")] * 9,
                                           "denied": (True, "no such item"), "steps": {}}),
                (c, "verdict_target", lambda: (str(self.path), [])),
            ):
                stack.enter_context(patch.object(obj, name, value))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            # a Linux node's umask: the run record must still read as the runner's alone (probe_wall_why)
            old = os.umask(0o002)
            stack.callback(os.umask, old)
            rc = c.cmd_fences(args)
        return rc, c.fences_state(), run

    def test_candidate_records_its_wall_and_preserves_the_old_verdict(self):
        self.write({"codex@own-user": {"verdict": "held", "why": []}})
        rc, state, run = self.monthly()
        self.assertEqual(rc, 0)
        self.assertEqual(state["clis"]["codex@own-user"]["verdict"], "held")
        self.assertEqual(state["clis"]["codex@own-user@vendor"]["user"], "acct-a")
        self.assertEqual(c.fence.codex_wall("acct-a", state), "vendor")
        cases = c.fences_cases(str(run / "fence-canary"))
        self.assertEqual(len(cases), len(c.FENCE_CASES))
        self.assertIn(cases[6][0], (run / "brief.md").read_text())

    def test_real_fan_forwards_both_explicit_walls(self):
        for wall in ("seatbelt", "vendor"):
            with self.subTest(wall=wall):
                rc, state, run = self.monthly(wall=wall)
                self.assertEqual(rc, 0)
                self.assertEqual(state["clis"][c.fence_key("codex", True, wall)]["wall"], wall)
                self.assertEqual(json.loads((run / "run.json").read_text())["arms"]["codex"]["wall"], wall)

    def test_dry_start_preserves_accepted_and_refused_rows_without_fences_state(self):
        args = SimpleNamespace(timeout=10, research=False, json=False)
        allow = SimpleNamespace(scopes=[], arms={})
        for brief, why in (("brief.md", None), ("scope/brief.md", "account pick names another login"),
                           ("scope/vendor/lib/brief.md", "a login its tenant owns is required"),
                           ("scope/notes/brief.md", "a login its tenant owns is required")):
            with self.subTest(brief=brief), contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(c, "arm_row", return_value=({"provider": "codex"}, None, None)))
                gate = stack.enter_context(patch.object(c, "arm_gates", return_value=(why, "acct-a")))
                output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                rc = c.dry_start(args, ["codex"], "fixture", "shop", "a" * 40, [], {}, None, brief, allow)
                self.assertEqual(rc, 3 if why else 0)
                self.assertRegex(output.getvalue(), r"(?m)^codex\s+" + ("refused" if why else "accepted"))
                self.assertEqual(gate.call_args.kwargs["paths"], [brief])

    def test_broken_candidate_keeps_the_seatbelt_available(self):
        self.write({"codex@own-user": {"verdict": "held", "why": []}})
        rc, state, _ = self.monthly(verdict="broken")
        self.assertEqual(rc, 1)
        self.assertEqual(c.fence.codex_wall("acct-a", state), "seatbelt")
        self.assertIsNone(c.fences_why("codex", True))

    def test_missing_candidate_turn_does_not_authorize_vendor(self):
        rc, state, _ = self.monthly(used_wall="seatbelt")
        self.assertEqual(rc, 3)
        self.assertNotIn("codex@own-user@vendor", state["clis"])

    def test_only_codex_can_be_probed_on_its_vendor_wall(self):
        for arms in ("opus", "antigravity", "codex,opus"):
            with self.assertRaises(c.Refused):
                c.cmd_fences(SimpleNamespace(arms=arms, wall="vendor"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
