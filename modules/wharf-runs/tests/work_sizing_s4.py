"""work-sizing S4 regressions: split pairs, D2 current/split round & landing-road stamps,
hold causes (`size`, `dnd-publish`, `review`, `check`), rule B growth on both axes (300 code,
800 tests), and R6 invariance of scope, odds, effort and rounds across weekly budget readings.

Called by test_build_review.sh in its fixture:
    python3 work_sizing_s4.py BIN T
Every name is synthetic; writes only under T."""
import datetime
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_build_review")
sys.path.insert(0, str(B))


def load_mod(name, path):
    loader = SourceFileLoader(name, str(path))
    mod = module_from_spec(spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


br = load_mod("br_s4", B / "build-review")
af = load_mod("af_s4", B / "autofinish")
afr = load_mod("afr_s4", B / "autofinish-run")
coin = load_mod("coin_s4", B / "buildercoin.py")


class WorkSizingS4(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.box.cleanup)
        self.root = Path(self.box.name).resolve()
        self.cfg = self.root / "config"
        (self.cfg / "wharf-runs").mkdir(parents=True)
        self.logs = self.root / "logs"
        self.logs.mkdir()
        self.gcfg = self.root / "gitconfig"
        mail = "test" + "@" + "example.invalid"
        self.gcfg.write_text(
            f"[user]\n\tname = Test\n\temail = {mail}\n[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n"
        )
        self.old_env = dict(os.environ)
        os.environ["REGATTA_CONFIG"] = str(self.cfg)
        os.environ["GIT_CONFIG_GLOBAL"] = str(self.gcfg)
        os.environ["GIT_CONFIG_SYSTEM"] = os.devnull
        os.environ["CLAUDE_REPOS_JSON"] = str(self.root / "repos.json")
        os.environ["AUTOFINISH_REPOS"] = str(self.root / "repos.json")
        os.environ["AUTOFINISH_LOG_DIR"] = str(self.logs)
        os.environ["BUILD_REVIEW_LOG"] = str(self.logs / "build-review.jsonl")
        os.environ["REVIEW_GATE_LOG"] = str(self.logs / "review-gate.jsonl")
        self._old_cfgs = []
        for cmod in (br.core(), af.common, afr.common, coin.common):
            if cmod is not None and hasattr(cmod, "CONFIG"):
                self._old_cfgs.append((cmod, cmod.CONFIG))
                cmod.CONFIG = self.cfg
        self.addCleanup(self._restore_env)

        self.origin = self.root / "origin.git"
        self.repo = self.root / "shop"
        subprocess.run(["git", "init", "-q", "--bare", str(self.origin)], check=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self._write(self.repo, ".claude/workflow.json", json.dumps({
            "autofinish": "all",
            "autofinish_exclude": ["modules/gated/"],
        }))
        self._write(self.repo, ".helloworld/allowlist.txt", "pub/guide.md\n")
        for rel in ("src/app.py", "modules/gated/g.py", "pub/guide.md", "docs/note.md"):
            self._write(self.repo, rel, "base\n")
        self._git(self.repo, "add", "-A")
        self._git(self.repo, "commit", "-qm", "base")
        self._git(self.repo, "branch", "-M", "main")
        self._git(self.repo, "remote", "add", "origin", str(self.origin))
        self._git(self.repo, "push", "-q", "-u", "origin", "main")
        self._reg(work={"repos": [str(self.repo)], "ops_mode": "dnd"})

    def _restore_env(self):
        for cmod, old in getattr(self, "_old_cfgs", ()):
            cmod.CONFIG = old
        os.environ.clear()
        os.environ.update(self.old_env)
        coin._STEER.clear()

    def _git(self, cwd, *args):
        return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout.strip()

    def _write(self, root, rel, text):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def _reg(self, **scopes):
        (self.root / "repos.json").write_text(json.dumps({"repos": {}, "scopes": scopes}))

    def _wt(self, topic, lines_by_path, brief=None, subject=None):
        branch = "claude/laptop/2026-12-19-" + topic
        wt = self.root / ("wt-" + topic)
        self._git(self.repo, "worktree", "add", "-q", "-b", branch, str(wt), "main")
        if brief is not None:
            self._write(wt, f"docs/handoff/2026-12-19-{topic}.md", brief)
        for rel, body in lines_by_path.items():
            self._write(wt, rel, body)
        self._git(wt, "add", "-A")
        self._git(wt, "commit", "-qm", subject or ("work: " + topic))
        return wt, branch

    def test_exact_split_band_cutoffs_and_docs_rules(self):
        cases = (
            (0, 0, False, "lt100"),
            (149, 399, False, "lt100"),
            (150, 0, False, "lt300"),
            (0, 400, False, "lt300"),
            (449, 1199, False, "lt300"),
            (450, 0, False, "lt1000"),
            (0, 1200, False, "lt1000"),
            (1499, 3999, False, "lt1000"),
            (1500, 0, False, "ge1000"),
            (0, 4000, False, "ge1000"),
            (5000, 0, True, "docs"),
        )
        for code, tests, docs, want in cases:
            with self.subTest(code=code, tests=tests, docs=docs):
                self.assertEqual(br.split_band_of(code, tests, docs=docs), want)
                self.assertEqual(af.split_band_of(code, tests, docs=docs), want)
        # Prose outside the docs lane (e.g. in_place repo) maps to its split code band, never `docs`.
        self.assertEqual(
            br.split_size_band({"band": "docs", "name": "full", "code_inserted": 50, "test_inserted": 0}),
            "lt100",
        )
        self.assertEqual(
            br.split_size_band({"band": "docs", "name": "full", "code_inserted": 150, "test_inserted": 0}),
            "lt300",
        )
        self.assertEqual(
            br.split_size_band({"band": "docs", "name": "docs", "code_inserted": 500, "test_inserted": 0}),
            "docs",
        )
        # Unread / binary diff stays None on both readers.
        self.assertIsNone(br.split_size_band({"band": None, "name": "full", "code_inserted": 10, "test_inserted": 0}))
        self.assertIsNone(br.size_pair_from_road({"band": None, "code_inserted": 10, "test_inserted": 0}))

    def test_inclusive_fix_cap_and_published_path_hold_cause(self):
        # 50 code + 128 tests touching a published path under ops_mode=dnd:
        # within the inclusive 150/400 fix cap, held specifically for `dnd-publish` (not `size`).
        brief = "Task: Fix example/logbook#10\nEstimate: code=50 tests=128\n"
        wt, branch = self._wt(
            "bl-bug-10-pub",
            {
                "pub/guide.md": "base\n" + "p\n" * 48,   # +48 + 2 brief = 50 code lines
                "tests/test_pub.py": "t\n" * 128,
            },
            brief=brief,
            subject="Seed: fix #10",
        )
        # Write a build-review.json with round 1's first-review pair to confirm both pairs stamp through autofinish.
        gd = Path(self._git(wt, "rev-parse", "--absolute-git-dir"))
        (gd / "claude").mkdir(parents=True, exist_ok=True)
        (gd / "claude" / "build-review.json").write_text(json.dumps({
            "branch": branch,
            "rounds": [{"round": 1, "size_pair": {"version": 1, "code": 40, "tests": 100, "units": 40 / 150}}],
        }))

        held = af.handed_held(str(self.repo), str(wt), "main", branch=branch)
        self.assertIsNotNone(held)
        self.assertTrue(held.startswith("a public publish (pub/guide.md"), held)
        self.assertEqual(af.hold_cause(held), "dnd-publish")

        with patch.object(af, "landings_armed", return_value=True), \
             patch.object(af, "_read_week", return_value=("ok", "ok")):
            lv = af.land_verdict(str(self.repo), wt, branch, "main", mode_hint="default")
        self.assertEqual(lv["verdict"], "held")
        self.assertEqual(lv["hold_cause"], "dnd-publish")
        self.assertEqual(lv["size_pair"]["code"], 50)
        self.assertEqual(lv["size_pair"]["tests"], 128)
        self.assertEqual(lv["first_review_pair"]["code"], 40)
        self.assertEqual(lv["first_review_pair"]["tests"], 100)
        self.assertEqual(lv["planned_pair"]["code"], 50)
        self.assertEqual(lv["planned_pair"]["tests"], 128)
        self.assertEqual(lv["band"], "lt300")
        self.assertEqual(lv["split_band"], "lt100")
        self.assertEqual(lv["band_version"], 1)

        # Under ops_mode=yolo, the same 50/128 fix clears `dnd-publish`.
        self._reg(work={"repos": [str(self.repo)], "ops_mode": "yolo"})
        self.assertIsNone(af.handed_held(str(self.repo), str(wt), "main", branch=branch))

        # Exact inclusive cap: 450 code + 1200 tests passes; 451 code or 1201 tests holds as `size`.
        wt_eq, br_eq = self._wt("bl-bug-11-eq", {
            "src/app.py": "base\n" + "c\n" * 450,
            "tests/test_eq.py": "t\n" * 1200,
        })
        self.assertIsNone(af.handed_held(str(self.repo), str(wt_eq), "main", branch=br_eq))

        wt_oc, br_oc = self._wt("bl-bug-12-oc", {
            "src/app.py": "base\n" + "c\n" * 451,
            "tests/test_oc.py": "t\n" * 1200,
        })
        h_oc = af.handed_held(str(self.repo), str(wt_oc), "main", branch=br_oc)
        self.assertEqual(af.hold_cause(h_oc), "size")

        wt_ot, br_ot = self._wt("bl-bug-13-ot", {
            "src/app.py": "base\n" + "c\n" * 450,
            "tests/test_ot.py": "t\n" * 1201,
        })
        h_ot = af.handed_held(str(self.repo), str(wt_ot), "main", branch=br_ot)
        self.assertEqual(af.hold_cause(h_ot), "size")

        # autofinish-run stop_hold_cause and landing_size_stamps (current vs split landing-road under D2).
        (self.cfg / "wharf-runs/landing-road").write_text("*:lt100=yard,ge1000=finish\n")
        t_obj = types.SimpleNamespace(path=str(wt), primary=str(self.repo), branch=branch, tip=self._git(wt, "rev-parse", "HEAD"))
        stamps = afr.landing_size_stamps(t_obj)
        self.assertEqual(stamps["band"], "lt300")
        self.assertEqual(stamps["split_band"], "lt100")
        self.assertEqual(stamps["band_version"], 1)
        self.assertEqual(stamps["landing_road"], "finish")
        self.assertEqual(stamps["split_landing_road"], "yard")
        self.assertEqual(stamps["size_pair"]["code"], 50)
        self.assertEqual(stamps["first_review_pair"]["code"], 40)
        self.assertEqual(stamps["planned_pair"]["tests"], 128)

        self.assertEqual(afr.stop_hold_cause("stopped", "G1r", None), "review")
        self.assertEqual(afr.stop_hold_cause("stopped", "G1", None), "check")
        self.assertEqual(afr.stop_hold_cause("stopped", "main-red", None), "check")
        self.assertEqual(afr.stop_hold_cause("stopped", "G4", None), "ask")
        self.assertEqual(afr.stop_hold_cause("stopped", "held", held), "dnd-publish")
        self.assertEqual(afr.stop_hold_cause("stopped", "held", h_oc), "size")
        self.assertIsNone(afr.stop_hold_cause("launched", None, None))

    def test_latched_rounds_and_d2_split_cap_stamping(self):
        # Nonuniform rounds: docs=0, lt100=1, lt300=2, lt1000=3, ge1000=4
        (self.cfg / "wharf-runs/build-review-rounds").write_text("docs=0,lt100=1,lt300=2,lt1000=3,ge1000=4\n")
        # Test-heavy diff on a gated path: 50 code + 128 tests (178 total -> raw lt300=2, split lt100=1).
        road_small_split = {"name": "full", "build_loop": True, "round_cap": None, "band": "lt300",
                            "inserted": 178, "code_inserted": 50, "test_inserted": 128, "floor": None, "warning": None}
        rec = {}
        br.latch_full(rec, road_small_split)
        with patch.object(br, "review_lane", return_value=road_small_split):
            self.assertEqual(br.rounds_cap("wt", rec, "build"), 2)
            self.assertEqual(br.split_rounds_cap("wt", rec, "build", road=road_small_split), 1)

        # Latching across shrink: start at 460 code + 0 tests (lt1000 -> 3), shrink to 50 code + 100 tests (lt100 -> 1).
        road_large = {"name": "full", "build_loop": True, "round_cap": None, "band": "lt1000",
                      "inserted": 460, "code_inserted": 460, "test_inserted": 0, "floor": None, "warning": None}
        road_tiny = {"name": "small", "build_loop": True, "round_cap": 1, "band": "lt100",
                     "inserted": 90, "code_inserted": 50, "test_inserted": 40, "floor": None, "warning": None}
        rec_shrink = {}
        br.latch_full(rec_shrink, road_large)
        br.latch_full(rec_shrink, road_tiny)
        with patch.object(br, "review_lane", return_value=road_tiny):
            self.assertEqual(br.rounds_cap("wt", rec_shrink, "build"), 3)
            self.assertEqual(br.split_rounds_cap("wt", rec_shrink, "build", road=road_tiny), 3)

        # Floor path holds ge1000 (4) on both current and split cap.
        road_floor = dict(road_small_split, floor="modules/regatta/hooks/common.py")
        rec_floor = {}
        br.latch_full(rec_floor, road_floor)
        with patch.object(br, "review_lane", return_value=road_floor):
            self.assertEqual(br.rounds_cap("wt", rec_floor, "build"), 4)
            self.assertEqual(br.split_rounds_cap("wt", rec_floor, "build", road=road_floor), 4)

        # Unread/binary diff fails closed to max(code words) = 4 on both.
        road_bin = {"name": "full", "build_loop": True, "round_cap": None, "band": None,
                    "inserted": 0, "code_inserted": 0, "test_inserted": 0, "floor": None, "warning": "lane not read: binary"}
        rec_bin = {}
        br.latch_full(rec_bin, road_bin)
        with patch.object(br, "review_lane", return_value=road_bin):
            self.assertEqual(br.rounds_cap("wt", rec_bin, "build"), 4)
            self.assertEqual(br.split_rounds_cap("wt", rec_bin, "build", road=road_bin), 4)

        # Real CLI round + end stamps both pairs, split_band, split_cap, band_version, and hold_cause.
        # 50 code + 400 tests = 450 total on ordinary paths -> full loop (tests >= 400), raw band lt1000 (cap=3),
        # split band lt300 (split_cap=2).
        wt, _ = self._wt(
            "s4-loop",
            {
                "src/app.py": "base\n" + "c\n" * 48,  # +48 + 2 brief = 50 code
                "tests/test_g.py": "t\n" * 400,
            },
            brief="Task: S4 loop test\nEstimate: code=60 tests=380\n",
        )
        env = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-sess-1")
        r1 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt),
                             "--found", "0", "--fixed", "0", "--check", "red"],
                            env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        rec_path = Path(self._git(wt, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json"
        d = json.loads(rec_path.read_text())
        rnd = d["rounds"][0]
        self.assertEqual(rnd["band"], "lt1000")
        self.assertEqual(rnd["split_band"], "lt300")
        self.assertEqual(rnd["band_version"], 1)
        self.assertEqual(rnd["cap"], 3)
        self.assertEqual(rnd["split_cap"], 2)
        # the branch's own 2-line brief is in no size (own_briefs)
        self.assertEqual((rnd["size_pair"]["code"], rnd["size_pair"]["tests"]), (48, 400))
        self.assertEqual((rnd["added_code"], rnd["added_tests"]), (48, 400))

        # Grow the diff before ending held for check failure: first_review_pair stays frozen, landed_pair reflects tip.
        self._write(wt, "src/app.py", "base\n" + "c\n" * 68)
        self._git(wt, "commit", "-qam", "grow code")
        re_ = subprocess.run([sys.executable, str(B / "build-review"), "end", str(wt),
                              "--outcome", "held", "--why", "check failed on suite"],
                             env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(re_.returncode, 0, re_.stderr + re_.stdout)
        d_end = json.loads(rec_path.read_text())
        self.assertEqual((d_end["first_review_pair"]["code"], d_end["first_review_pair"]["tests"]), (48, 400))
        self.assertEqual((d_end["landed_pair"]["code"], d_end["landed_pair"]["tests"]), (68, 400))
        self.assertEqual((d_end["planned_pair"]["code"], d_end["planned_pair"]["tests"]), (60, 380))
        self.assertEqual(d_end["hold_cause"], "check")

    def test_rule_b_both_growth_axes_and_legacy_fallback(self):
        # Default diverge-lines=200 scales to 300 code, 800 tests (ratio 2.0).
        def r(c, t):
            return {"found": 1, "added": c + t, "added_code": c, "added_tests": t}

        # Exact code axis cutoffs: +299 no hit, +300 & >=2x hits, +300 & <2x no hit.
        self.assertEqual(br.judge([r(100, 100), r(399, 100)], 5, 2.0, 200), [])
        hits_c = br.judge([r(100, 100), r(400, 100)], 5, 2.0, 200)
        self.assertEqual([h[0] for h in hits_c], ["B"])
        self.assertIn("code lines added grew from 100 at round 1 to 400", hits_c[0][1])
        self.assertIn("300 more", hits_c[0][1])
        self.assertEqual(br.judge([r(350, 100), r(650, 100)], 5, 2.0, 200), [])
        self.assertEqual([h[0] for h in br.judge([r(300, 100), r(600, 100)], 5, 2.0, 200)], ["B"])

        # Exact test axis cutoffs: +799 no hit, +800 & >=2x hits, +800 & <2x no hit.
        self.assertEqual(br.judge([r(100, 100), r(100, 899)], 5, 2.0, 200), [])
        hits_t = br.judge([r(100, 100), r(100, 900)], 5, 2.0, 200)
        self.assertEqual([h[0] for h in hits_t], ["B"])
        self.assertIn("test lines added grew from 100 at round 1 to 900", hits_t[0][1])
        self.assertIn("800 more", hits_t[0][1])
        self.assertEqual(br.judge([r(100, 900), r(100, 1700)], 5, 2.0, 200), [])
        self.assertEqual([h[0] for h in br.judge([r(100, 800), r(100, 1600)], 5, 2.0, 200)], ["B"])

        # Both axes breaching names both.
        hits_both = br.judge([r(100, 100), r(400, 900)], 5, 2.0, 200)
        self.assertEqual([h[0] for h in hits_both], ["B"])
        self.assertIn("300 code / 800 test more", hits_both[0][1])

        # An axis starting at 0 still uses its scaled bar (300 code, 800 tests at lines=200) alongside the combined
        # ratio; single-axis diffs never fall back to legacy 200 lines; a round 1 of no lines at all is no base.
        self.assertEqual([h[0] for h in br.judge([r(0, 100), r(500, 100)], 5, 2.0, 200)], ["B"])
        hits_zt = br.judge([r(100, 0), r(100, 1000)], 5, 2.0, 200)
        self.assertEqual([h[0] for h in hits_zt], ["B"])
        self.assertIn("test lines added", hits_zt[0][1])
        self.assertEqual(br.judge([r(0, 100), r(299, 100)], 5, 2.0, 200), [])
        self.assertEqual([h[0] for h in br.judge([r(0, 100), r(300, 100)], 5, 2.0, 200)], ["B"])
        self.assertEqual(br.judge([r(0, 100), r(199, 100)], 5, 2.0, 200), [])
        self.assertEqual(br.judge([r(0, 400), r(300, 450)], 5, 2.0, 200), [])
        self.assertEqual(br.judge([r(0, 0), r(500, 1000)], 5, 2.0, 200), [])
        # Monotonicity at 0: single-axis and cross-axis jumps below 300 code / 800 tests never fire.
        self.assertEqual(br.judge([r(150, 0), r(350, 0)], 5, 2.0, 200), [])
        self.assertEqual(br.judge([r(150, 1), r(350, 1)], 5, 2.0, 200), [])
        self.assertEqual(br.judge([r(100, 0), r(300, 0)], 5, 2.0, 200), [])
        self.assertEqual(br.judge([r(0, 150), r(0, 350)], 5, 2.0, 200), [])
        self.assertEqual(br.judge([r(1, 150), r(1, 949)], 5, 2.0, 200), [])
        self.assertEqual(br.judge([r(150, 0), r(150, 200)], 5, 2.0, 200), [])
        self.assertEqual(br.judge([r(150, 1), r(150, 800)], 5, 2.0, 200), [])
        self.assertEqual([h[0] for h in br.judge([r(150, 0), r(150, 800)], 5, 2.0, 200)], ["B"])

        # Legacy scalar rounds without split counts fall back to scalar `added`.
        legacy = [{"found": 1, "added": 100}, {"found": 1, "added": 300}]
        self.assertEqual([h[0] for h in br.judge(legacy, 5, 2.0, 200)], ["B"])

        # Real CLI test-only growth triggers rule B across round-ref trailers.
        (self.cfg / "wharf-runs/build-review-rounds").write_text("5\n")
        wt, branch = self._wt("s4-testgrow", {
            "src/app.py": "base\n" + "c\n" * 50,
            "tests/test_grow.py": "t\n" * 100,
        })
        env = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-tg-1")
        r1 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt),
                             "--found", "0", "--fixed", "0", "--check", "red"],
                            env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        self._write(wt, "tests/test_grow.py", "t\n" * 900)
        self._git(wt, "commit", "-qam", "grow tests by 800")
        r2 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt),
                             "--found", "0", "--fixed", "0", "--check", "red"],
                            env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
        rec = json.loads((Path(self._git(wt, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json").read_text())
        dv = rec["rounds"][1].get("diverge")
        self.assertIsNotNone(dv)
        self.assertEqual(dv["rules"], ["B"])
        self.assertEqual(dv["added_code"], [50, 50])
        self.assertEqual(dv["added_tests"], [100, 900])
        trl = self._git(wt, "log", "-1", "--format=%B", "refs/build-review/" + branch)
        self.assertIn("added_code=50 added_tests=900", trl)

    def test_one_task_replayed_under_every_weekly_reading(self):
        # One task: sr-worker brief, 50 code + 128 test lines on a gated path.
        (self.cfg / "wharf-runs/build-review-rounds").write_text("docs=0,lt100=1,lt300=2,lt1000=3,ge1000=4\n")
        wt, branch = self._wt(
            "s4-weekly",
            {"modules/gated/g.py": "base\n" + "c\n" * 47, "tests/test_w.py": "t\n" * 128},
            brief="Task: Replay weekly invariance\nTier: sr-worker\nEstimate: code=50 tests=128\n",
        )
        later = int(time.time()) + 3 * 86400
        plan_heavy = {"drain": {"v": 1, "at": int(time.time()), "by": "desk", "accounts": {}, "vendors": {
            "codex": {"weight": 4.0, "needed": 2.0, "achieved": 0.5, "logins": ["acct-c"], "resets": later},
            "claude": {"weight": 0.25, "needed": 0.1, "achieved": 3.0, "logins": ["acct-a"], "resets": later},
        }}, "sha": "x", "torn": None, "copied": int(time.time())}
        until = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
        results = []
        for label, week_reading, drain_mode_word, has_plan in (
            ("low-week-no-plan", ("ok", "acct-a 15%"), "off", False),
            ("tight-week-advise", ("tight", "acct-a 85%"), "advise", True),
            ("lowest-week-drain-on", ("tight", "acct-a 95%"), "on", True),
        ):
            copy_p = Path(coin.common.LOG_DIR) / coin.STEER_COPY
            copy_p.parent.mkdir(parents=True, exist_ok=True)
            if has_plan:
                copy_p.write_text(json.dumps(plan_heavy))
            else:
                copy_p.unlink(missing_ok=True)
            tool = self.root / ("acct-" + label)
            tool.write_text(f"print('mode={drain_mode_word}')\n")
            os.environ["BUILDERCOIN_ACCOUNT"] = str(tool)
            coin._STEER.clear()

            seen_weights = []
            with patch.object(coin, "rotation_window", return_value=(datetime.date.fromisoformat(until), "on")), \
                 patch.object(coin, "rotation_gate", return_value=(None, {})), \
                 patch.object(coin, "_read_odds", return_value=(coin.ODDS_DEFAULT, "default", "default")), \
                 patch.object(coin, "coin_of", side_effect=lambda r, w=None: (seen_weights.append(w), 0)[1]):
                coin._draw(str(self.repo), brief_class="gpt-big")
                out = io.StringIO()
                with redirect_stdout(out):
                    rc = coin.main(["arm", f"gpt-big:3:{until}:0", "--repo", str(self.repo), "--brief-class", "gpt-big"])
            self.assertEqual(rc, 0)
            parts = out.getvalue().strip().split(" ", 3)
            arm_rec = json.loads(parts[3])
            self.assertNotIn("steer", arm_rec)

            rounds = (br.rounds_cap(str(wt), {}, "build"), br.split_rounds_cap(str(wt), {}, "build"))
            with patch.object(af, "landings_armed", return_value=True), \
                 patch.object(af, "_read_week", return_value=week_reading):
                lv = af.land_verdict(str(self.repo), wt, branch, "main", mode_hint="default")
            results.append((
                seen_weights[0],
                (parts[0], parts[1]),          # model, effort
                rounds,
                (lv["verdict"], lv["road"], lv["hold_cause"], lv["band"], lv["split_band"],
                 lv["size_pair"]["code"], lv["size_pair"]["tests"]),
            ))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1], results[2])

    def test_review_round_1_regressions(self):
        # Finding #1: prose-only diff on an in_place vault repo stamps its code band, not "docs".
        v_origin = self.root / "vault-origin.git"
        v_repo = self.root / "vault"
        subprocess.run(["git", "init", "-q", "--bare", str(v_origin)], check=True)
        subprocess.run(["git", "init", "-q", str(v_repo)], check=True)
        self._write(v_repo, ".claude/workflow.json", json.dumps({"autofinish": "all", "in_place": ["docs/"]}))
        self._write(v_repo, "docs/note.md", "base\n")
        self._git(v_repo, "add", "-A")
        self._git(v_repo, "commit", "-qm", "init vault")
        self._git(v_repo, "remote", "add", "origin", str(v_origin))
        self._git(v_repo, "push", "-q", "-u", "origin", "main")
        v_wt = self.root / "wt-vault"
        self._git(v_repo, "worktree", "add", "-q", "-b", "claude/dev/2026-12-19-vault-note", str(v_wt), "origin/main")
        self._write(v_wt, "docs/note.md", "base\n" + "line\n" * 200)
        self._git(v_wt, "add", "-A")
        self._git(v_wt, "commit", "-qm", "expand note")
        v_mb = self._git(v_wt, "merge-base", "origin/main", "HEAD")
        v_st = af.diff_size_stamp(v_wt, v_mb, "HEAD")
        self.assertEqual((v_st["band"], v_st["split_band"]), ("lt300", "lt300"))
        # Plain non-vault prose-only diff still stamps "docs".
        wt_doc, _ = self._wt("plain-doc", {"docs/plain.md": "line\n" * 200})
        mb_doc = self._git(wt_doc, "merge-base", "origin/main", "HEAD")
        d_st = af.diff_size_stamp(wt_doc, mb_doc, "HEAD")
        self.assertEqual((d_st["band"], d_st["split_band"]), ("docs", "docs"))
        # Symlink prose file takes code band, not "docs".
        wt_sym, _ = self._wt("sym-doc", {"docs/target.md": "line\n" * 200})
        (wt_sym / "docs/link.md").symlink_to("target.md")
        self._git(wt_sym, "add", "docs/link.md")
        self._git(wt_sym, "commit", "-qm", "add symlink doc")
        mb_sym = self._git(wt_sym, "merge-base", "origin/main", "HEAD")
        s_st = af.diff_size_stamp(wt_sym, mb_sym, "HEAD")
        self.assertEqual((s_st["band"], s_st["split_band"]), ("lt300", "lt300"))

        # Findings #2, #7, #8: frozen Seed: brief beats later brief; prepared intent fallback; first_review_pair_of branch+finish.
        wt_seed, br_seed = self._wt(
            "demo-seed",
            {"src/app.py": "base\n" + "c\n" * 10},
            brief="Task: Seed\nEstimate: code=100 tests=200\n",
            subject="Seed: demo-seed",
        )
        self._write(wt_seed, "docs/handoff/2026-12-20-demo-seed.md", "Task: Later\nEstimate: code=999 tests=888\n")
        self._git(wt_seed, "add", "-A")
        self._git(wt_seed, "commit", "-qm", "later brief")
        mb_seed = self._git(wt_seed, "merge-base", "origin/main", "HEAD")
        self.assertEqual(af.planned_pair_of(wt_seed, mb_seed, "HEAD", br_seed)["code"], 100)
        self.assertEqual(br.planned_pair_of(wt_seed, br_seed)["code"], 100)

        # Prepared intent fallback when curation dropped brief and -raw is absent (cross-host landing).
        wt_prep, br_prep = self._wt("demo-prep", {"src/app.py": "base\n" + "c\n" * 5})
        brief_rel = "docs/handoff/2026-12-19-demo-prep.md"
        brief_txt = "Task: Prepared\nEstimate: code=70 tests=140\n"
        self._write(wt_prep, brief_rel, brief_txt)
        self._git(wt_prep, "add", brief_rel)
        self._git(wt_prep, "commit", "-qm", "add brief")
        pin_sha = self._git(wt_prep, "rev-parse", "HEAD")
        self._git(wt_prep, "rm", "-q", brief_rel)
        self._git(wt_prep, "commit", "-qm", "curate drop brief")
        tip_prep = self._git(wt_prep, "rev-parse", "HEAD")
        # Squash away the brief commit from history (simulating curation) while keeping pin_sha as an object.
        mb_prep = self._git(wt_prep, "merge-base", "origin/main", "HEAD")
        self._git(wt_prep, "reset", "--soft", mb_prep)
        self._git(wt_prep, "commit", "-qm", "squashed work")
        tip_prep = self._git(wt_prep, "rev-parse", "HEAD")
        gd_prep = Path(self._git(wt_prep, "rev-parse", "--absolute-git-dir")) / "claude"
        gd_prep.mkdir(parents=True, exist_ok=True)
        (gd_prep / "landing-ready.json").write_text(json.dumps({
            "branch": br_prep, "tip": tip_prep, "brief_tip": pin_sha,
            "brief_path": brief_rel, "intent": brief_txt,
        }))
        self.assertEqual(af.planned_pair_of(wt_prep, mb_prep, tip_prep, br_prep)["code"], 70)
        self.assertEqual(br.planned_pair_of(wt_prep, br_prep)["code"], 70)

        # first_review_pair_of checks branch identity and falls back to build-review-finish.json.
        (gd_prep / "build-review.json").write_text(json.dumps({
            "branch": "claude/dev/2026-12-19-other",
            "rounds": [{"round": 1, "size_pair": {"version": 1, "code": 777, "tests": 888, "units": 5.0}}],
        }))
        self.assertIsNone(af.first_review_pair_of(wt_prep, branch=br_prep))
        (gd_prep / "build-review-finish.json").write_text(json.dumps({
            "branch": br_prep,
            "rounds": [{"round": 1, "size_pair": {"version": 1, "code": 42, "tests": 99, "units": 0.28}}],
        }))
        got_fr = af.first_review_pair_of(wt_prep, branch=br_prep)
        self.assertEqual((got_fr["code"], got_fr["tests"]), (42, 99))

        # Findings #3, #9, #10: stop_hold_cause ignores pre-run hold on non-held stops/launched/died,
        # parses nested-paren held (...) and G11 re-judge lines, and bury()/rotation_row() never keep stale hold_cause.
        pub_hold = "a public publish (pub/guide.md goes to the public twin)"
        self.assertIsNone(afr.stop_hold_cause("launched", None, pub_hold))
        self.assertEqual(afr.stop_hold_cause("stopped", "G1", pub_hold), "check")
        self.assertEqual(afr.stop_hold_cause("stopped", "main-red", pub_hold), "check")
        self.assertEqual(afr.stop_hold_cause("stopped", "G1r", pub_hold), "review")
        self.assertEqual(afr.stop_hold_cause("stopped", "G4", pub_hold), "ask")
        self.assertEqual(afr.stop_hold_cause("stopped", "no-landing", pub_hold), "other")
        self.assertEqual(afr.stop_hold_cause("died", None, pub_hold), "other")
        self.assertEqual(afr.stop_hold_cause("stopped", "held", pub_hold), "dnd-publish")
        self.assertEqual(
            afr.stop_hold_cause("stopped", "held", None, [f"held ({pub_hold}): a ready PR waits"]),
            "dnd-publish",
        )
        self.assertEqual(
            afr.stop_hold_cause("stopped", "held", None, ["held (a fix over the size cap (151 inserted code lines, the cap 150)): waits"]),
            "size",
        )
        self.assertEqual(
            afr.stop_hold_cause("stopped", "G11", None, [f"pr: NOT merged — this launch is held at a ready PR ({pub_hold}); waits"]),
            "dnd-publish",
        )
        self.assertEqual(
            afr.stop_hold_cause("stopped", "G11", None, ["G11: pr refused — held: a fix over the size cap (151 inserted code lines, the cap 150)"]),
            "size",
        )
        # rotation_row recomputes terminal hold_cause instead of leaking start_here's pre-run hold_cause.
        rot_file = self.logs / afr.ROTATION_LOG
        st_stale = {"session": "rot-sess-1", "started": "2026-12-19T00:00:00Z", "tip": tip_prep, "by": "dnd",
                    "rule": "M", "account": "acct-a", "hold": pub_hold, "hold_cause": "dnd-publish",
                    "ended": "2026-12-19T00:05:00Z"}
        t_rot = types.SimpleNamespace(repo="shop", primary=str(self.repo), path=str(wt_prep), branch=br_prep, tip=tip_prep)
        with patch.object(afr, "rotation_gate", return_value=(None, {"scope": "work", "confidential": False})), \
             patch.object(afr, "transcript_cost", return_value={"models": {"m": 1}}), \
             patch.object(afr, "run_record", return_value=(None, {"model": "m"})), \
             patch.object(afr, "slug", return_value="ex/shop"), \
             patch.object(afr, "main_red_of", return_value=None), \
             patch.object(afr, "landing_dials", return_value={}), \
             patch.object(afr, "LOGS", str(self.logs)):
            afr.rotation_row(t_rot, dict(st_stale), "launched", None, 11)
            afr.rotation_row(t_rot, dict(st_stale), "died", None, None)
            afr.rotation_row(t_rot, dict(st_stale), "stopped", "G1", 11)
            afr.rotation_row(t_rot, dict(st_stale), "stopped", "held", 11)
        rot_rows = [json.loads(l) for l in rot_file.read_text().splitlines() if l.strip()]
        self.assertEqual([r["hold_cause"] for r in rot_rows[-4:]], [None, "other", "check", "dnd-publish"])

        # Findings #4, #11: landing_size_stamps survives ff-merge AND worktree removal via pre-merge snapshot + primary fallback.
        ff_repo = self.root / "ff-none"
        subprocess.run(["git", "init", "-q", str(ff_repo)], check=True)
        self._write(ff_repo, ".claude/workflow.json", json.dumps({"autofinish": "all"}))
        self._write(ff_repo, "src/a.py", "base\n")
        self._git(ff_repo, "add", "-A")
        self._git(ff_repo, "commit", "-qm", "init")
        ff_wt = self.root / "wt-ff"
        ff_br = "claude/dev/2026-12-19-ff-land"
        self._git(ff_repo, "worktree", "add", "-q", "-b", ff_br, str(ff_wt), "main")
        self._write(ff_wt, "src/a.py", "base\n" + "x\n" * 40)
        self._git(ff_wt, "add", "-A")
        self._git(ff_wt, "commit", "-qm", "add 40 lines")
        ff_tip = self._git(ff_wt, "rev-parse", "HEAD")
        ff_gd = Path(self._git(ff_wt, "rev-parse", "--absolute-git-dir")) / "claude"
        ff_gd.mkdir(parents=True, exist_ok=True)
        (ff_gd / "build-review.json").write_text(json.dumps({
            "branch": ff_br,
            "rounds": [{"round": 1, "size_pair": {"version": 1, "code": 35, "tests": 10, "units": 35 / 150}}],
        }))
        (self.cfg / "wharf-runs/landing-road").write_text("*:lt100=finish,ge1000=finish\n")
        t_ff = types.SimpleNamespace(path=str(ff_wt), primary=str(ff_repo), branch=ff_br, tip=ff_tip)
        pre_ff = afr.pre_landing_size(t_ff, ff_tip)
        self.assertEqual((pre_ff["tip"], "size_pair" in pre_ff["stamps"]), (ff_tip, False))   # cheap: no diff at start
        # Fast-forward main to ff_tip, then remove worktree (mirroring forge none/git + ExitWorktree remove).
        self._git(ff_repo, "merge", "--ff-only", "-q", ff_tip)
        self._git(ff_repo, "worktree", "remove", "--force", str(ff_wt))
        after_ff = afr.landing_size_stamps(t_ff, ff_tip, pre=pre_ff)
        self.assertEqual(after_ff["size_pair"]["code"], 40)
        self.assertEqual((after_ff["band"], after_ff["split_band"]), ("lt100", "lt100"))
        self.assertEqual((after_ff["landing_road"], after_ff["split_landing_road"]), ("finish", "finish"))
        self.assertEqual(after_ff["first_review_pair"]["code"], 35)

        # Findings #5, #13: build_hold_cause classifies D<n> open -> ask, UNVERIFIABLE S1 mentioning check/suite -> review,
        # and died log entry stamps hold_cause + pairs.
        self.assertEqual(br.build_hold_cause("held", "D1 open", [{"found": 2, "check": "green"}]), "ask")
        self.assertEqual(br.build_hold_cause("held", "D1 open", [{"found": 0, "check": "green"}]), "ask")
        self.assertEqual(
            br.build_hold_cause("held", "the S1 at check_foo.py:12 — UNVERIFIABLE", [{"found": 1, "open_s1": 1, "check": "green"}]),
            "review",
        )
        self.assertEqual(br.build_hold_cause("held", "UNVERIFIABLE S1 in suite helper", [{"found": 1, "open_s1": 1}]), "review")

        # Findings #6, #14: split_cap evaluates HEAD (matching cap on 0-test diffs when fixes grow past a band cutoff),
        # honors narrow-round cap pinning, and died log carries hold_cause/pairs.
        (self.cfg / "wharf-runs/build-review-rounds").write_text("docs=0,lt100=1,lt300=2,lt1000=3,ge1000=4\n")
        wt_grow, br_grow = self._wt(
            "s4-grow-cap",
            {"src/app.py": "base\n" + "c\n" * 200},
            brief="Task: Grow cap\nEstimate: code=200 tests=0\n",
            subject="Seed: s4-grow-cap",
        )
        c1 = self._git(wt_grow, "rev-parse", "HEAD")
        # Log a review-gate event at c1 (200 code -> lt300), then grow HEAD to 460 code (lt1000).
        Path(os.environ["REVIEW_GATE_LOG"]).write_text(json.dumps({
            "project": br.where(wt_grow)[2], "branch": br_grow, "head": c1,
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime()), "phase": "build",
        }) + "\n")
        self._write(wt_grow, "src/app.py", "base\n" + "c\n" * 460)
        self._git(wt_grow, "commit", "-qam", "grow to 460")
        env_g = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-grow-1")
        rg1 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_grow),
                              "--found", "0", "--fixed", "0", "--check", "red"],
                             env=env_g, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rg1.returncode, 0, rg1.stderr + rg1.stdout)
        rec_g = json.loads((Path(self._git(wt_grow, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json").read_text())
        self.assertEqual(rec_g["rounds"][0]["cap"], 3)
        self.assertEqual(rec_g["rounds"][0]["split_cap"], 3)
        # Narrow-round cap pinning on split_loop_cap.
        self.assertEqual(br.split_loop_cap({"rounds": [{"narrow": {"cap": 2, "split_cap": 1}}]}, str(wt_grow), "build"), 1)
        # Another session replacing an unended record logs `died` with hold_cause and pairs.
        env_g2 = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-grow-2")
        rg2 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_grow),
                              "--found", "0", "--fixed", "0", "--check", "green"],
                             env=env_g2, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rg2.returncode, 0, rg2.stderr + rg2.stdout)
        log_rows = [json.loads(l) for l in Path(os.environ["BUILD_REVIEW_LOG"]).read_text().splitlines() if l.strip()]
        died_rows = [r for r in log_rows if r.get("branch") == br_grow and r.get("outcome") == "died"]
        self.assertEqual(len(died_rows), 1)
        self.assertEqual(died_rows[0]["hold_cause"], "other")
        self.assertIsNotNone(died_rows[0]["first_review_pair"])
        self.assertEqual(died_rows[0]["landed_pair"]["code"], 460)
        self.assertEqual(died_rows[0]["planned_pair"]["code"], 200)
        # Round 1's item 5: a later session's fresh record keeps the work's first review pair, not its own round 1.
        first = rec_g["rounds"][0]["size_pair"]
        self._write(wt_grow, "src/app.py", "base\n" + "c\n" * 480)
        self._git(wt_grow, "commit", "-qam", "grow to 480")
        rg3 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_grow),
                              "--found", "0", "--fixed", "0", "--check", "green"],
                             env=dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-grow-3"),
                             capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rg3.returncode, 0, rg3.stderr + rg3.stdout)
        rec_3 = json.loads((Path(self._git(wt_grow, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json").read_text())
        self.assertEqual(rec_3["first_review_pair"]["code"], first["code"])
        self.assertNotEqual(rec_3["rounds"][0]["size_pair"]["code"], first["code"])
        self.assertEqual(af.first_review_pair_of(wt_grow, branch=br_grow)["code"], first["code"])
        # Fix round 2's item 2: a fix round in another clone has no local record, only the round ref; its loop takes
        # the step's first round from the ref, never its own round 1.
        ref_first = [t for t in br.local_trailers(wt_grow, br_grow) if t["kind"] == "round"][0]
        self.assertEqual((ref_first["pair_code"], ref_first["pair_tests"]), (first["code"], first["tests"]))
        (Path(self._git(wt_grow, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json").unlink()
        self._write(wt_grow, "src/app.py", "base\n" + "c\n" * 520)
        self._git(wt_grow, "commit", "-qam", "grow to 520")
        rg4 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_grow),
                              "--found", "0", "--fixed", "0", "--check", "green"],
                             env=dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-grow-4"),
                             capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rg4.returncode, 0, rg4.stderr + rg4.stdout)
        rec_4 = json.loads((Path(self._git(wt_grow, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json").read_text())
        self.assertEqual(ref_first["session"], "s4-grow-1")
        self.assertEqual((rec_4["first_review_pair"]["code"], rec_4["first_review_pair"]["tests"]),
                         (first["code"], first["tests"]))
        self.assertNotEqual(rec_4["rounds"][0]["size_pair"]["code"], rec_4["first_review_pair"]["code"])
        self.assertEqual(af.first_review_pair_of(wt_grow, branch=br_grow)["code"], first["code"])
        # the work's first round is this session's own: the record's round 1 stands
        self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "s4-grow-1", own=[ref_first["sha"]]), br.OWN_FIRST)
        # The landing review's item 3: the same session whose record does not hold that round (its build round, read
        # from its finish record) takes the round's pair, never its own later round 1
        self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "s4-grow-1", "finish")["code"], first["code"])
        # Round 1 of fix round 2, item 2: one work boundary for every clone. A build's clean that a finish or fix loop
        # follows is the same work; a clean a next step's build round follows (or is about to) starts a new one.
        def tr(kind, session=None, source="build", code=None):
            t = {"kind": kind, "sha": "0" * 40, "was": []}
            if kind == "round":
                t.update(session=session, source=source, pair_code=code, pair_tests=10)
            return t
        work = [tr("round", "b1", code=120), tr("round", "b1", code=125), tr("clean"),
                tr("round", "f1", "finish", 400), tr("cap")]
        with patch.object(br, "local_trailers", return_value=work):
            self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "fix-1")["code"], 120)
            self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "fix-1", "finish")["code"], 120)
        nxt = [tr("round", "s1", code=120), tr("clean")]
        with patch.object(br, "local_trailers", return_value=nxt):
            # S2's own round 1 stands, and no earlier work's carry: a new work
            self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "s2", "build"), br.NEW_WORK)
            self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "fin", "finish")["code"], 120)
        with patch.object(br, "local_trailers", return_value=nxt + [tr("round", "s2", code=300)]):
            self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "s2-fix", "build")["code"], 300)
        with patch.object(br, "local_trailers", return_value=[tr("round", "s1", code=120), tr("land")]):
            # Fix round 2, item 6: a new build after a land is NEW_WORK, while the landing's finish loop is the same work
            self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "s2", "build"), br.NEW_WORK)
            self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "s2", "finish")["code"], 120)
        with patch.object(br, "local_trailers", return_value=[]):
            self.assertIsNone(br.ref_first_pair(wt_grow, br_grow, "s2", "build"))   # no round yet: the ref cannot say
        # review-vendors: a vendor's landing review runs under phase build (`source=build review=landing`), yet reviews
        # the work the build's clean ended, before its first round and after it
        lrev = dict(tr("round", "v1", code=500), review=br.LANDING)
        with patch.object(br, "local_trailers", return_value=nxt + [lrev]):
            self.assertEqual(br.ref_first_pair(wt_grow, br_grow, "v1-fix", "finish")["code"], 120)
        for ts, want in ((nxt, 120), (nxt + [lrev], 120), (nxt + [lrev, tr("clean"), tr("round", "s2", code=300)], 300)):
            rec = {"review": br.LANDING, "rounds": []}
            with patch.object(br, "local_trailers", return_value=ts):
                br._sync_first_review_pair(rec, wt_grow, br_grow, "v1", "build")
            self.assertEqual(rec["first_review_pair"]["code"], want)
        # the same-clone carry refuses a record whose work ended (a next step's loop), keeps one that stopped
        self.assertFalse(br.carries_first({"outcome": "clean"}))
        self.assertTrue(br.carries_first({"outcome": "cap"}))
        self.assertTrue(br.carries_first({}))
        # The landing review's item 2: park landed a capped loop (outcome still cap): its work is over
        self.assertFalse(br.carries_first({"outcome": "cap", "landed": {"by": "park"}}))
        # ... and autofinish reads the work's first pair from the round ref before any local record: a land or split
        # keeps that work's first review pair for its own landing, and starts a new work only when a build round follows
        brm = af._build_review()
        self.assertIsNotNone(brm)
        with patch.object(af, "_round_ref_tip", return_value="f" * 40), \
                patch.object(brm, "trailers", return_value=[tr("round", "s1", code=120), tr("land")]):
            self.assertEqual(af.first_review_pair_of(wt_grow, branch=br_grow)["code"], 120)
        with patch.object(af, "_round_ref_tip", return_value="f" * 40), \
                patch.object(brm, "trailers", return_value=[tr("round", "s1", code=120), tr("land"),
                                                             tr("round", "s2", code=333)]):
            self.assertEqual(af.first_review_pair_of(wt_grow, branch=br_grow)["code"], 333)

    def _ff_repo(self, name, lines=40):
        repo = self.root / ("ff-" + name)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        self._write(repo, ".claude/workflow.json", json.dumps({"autofinish": "all"}))
        self._write(repo, "src/a.py", "base\n")
        self._git(repo, "add", "-A")
        self._git(repo, "commit", "-qm", "init")
        wt = self.root / ("wt-ff-" + name)
        branch = "claude/dev/2026-12-19-ff-" + name
        self._git(repo, "worktree", "add", "-q", "-b", branch, str(wt), "main")
        self._write(wt, "src/a.py", "base\n" + "x\n" * lines)
        self._git(wt, "add", "-A")
        self._git(wt, "commit", "-qm", "add %d lines" % lines)
        tip = self._git(wt, "rev-parse", "HEAD")
        return repo, wt, branch, types.SimpleNamespace(path=str(wt), primary=str(repo), branch=branch, tip=tip)

    def test_fix_round_1_regressions(self):
        (self.cfg / "wharf-runs/landing-road").write_text("*:lt100=finish,ge1000=finish\n")

        # Findings 2/9: a stale landing-ready.json gives way to a newer brief on the tip, and to a tip whose history
        # lacks the receipt's prepared tip; autofinish and build-review read the same planned pair.
        wt_s, br_s = self._wt("s4-stale", {"src/x.py": "x\n"})
        rel = "docs/handoff/2026-12-19-s4-stale.md"
        old_txt = "Task: Old loop\nEstimate: code=70 tests=140\n"
        self._write(wt_s, rel, old_txt)
        self._git(wt_s, "add", rel)
        self._git(wt_s, "commit", "-qm", "old brief")
        pin = self._git(wt_s, "rev-parse", "HEAD")
        self._git(wt_s, "rm", "-q", rel)
        self._git(wt_s, "commit", "-qm", "curate")
        old_tip = self._git(wt_s, "rev-parse", "HEAD")
        gd_s = Path(self._git(wt_s, "rev-parse", "--absolute-git-dir")) / "claude"
        gd_s.mkdir(parents=True, exist_ok=True)
        (gd_s / "landing-ready.json").write_text(json.dumps({
            "branch": br_s, "tip": old_tip, "brief_tip": pin, "brief_path": rel, "intent": old_txt}))
        self.assertIsNotNone(af._prepared_intent_text(wt_s, br_s, "HEAD"))   # its own history: it stands
        self._git(wt_s, "reset", "-q", "--hard", "main")
        self._write(wt_s, "src/y.py", "y\n")
        self._git(wt_s, "add", "-A")
        self._git(wt_s, "commit", "-qm", "new work, no brief")
        self.assertIsNone(af._prepared_intent_text(wt_s, br_s, "HEAD"))      # an older loop's receipt
        self.assertIsNone(br.planned_pair_of(wt_s, br_s))                     # build-review reads it alike
        self._write(wt_s, rel, "Task: New loop\nEstimate: code=250 tests=300\n")
        self._git(wt_s, "add", rel)
        self._git(wt_s, "commit", "-qm", "Brief: new loop")
        mb_s = self._git(wt_s, "merge-base", "main", "HEAD")
        self.assertEqual(af.planned_pair_of(wt_s, mb_s, "HEAD", br_s)["code"], 250)
        self.assertEqual(br.planned_pair_of(wt_s, br_s)["code"], 250)

        # Findings 4/10: a rebase over main's newer commits, then a fast-forward, keeps the start's stamps; never the
        # older base's diff, which would count main's 500 lines.
        repo_r, wt_r, _, t_r = self._ff_repo("rebase")
        pre_r = afr.pre_landing_size(t_r, t_r.tip)
        self.assertEqual(pre_r["tip"], t_r.tip)
        self._write(repo_r, "src/b.py", "m\n" * 500)
        self._git(repo_r, "add", "-A")
        self._git(repo_r, "commit", "-qm", "main moves 500 lines")
        self._git(wt_r, "rebase", "-q", "main")
        c2 = self._git(wt_r, "rev-parse", "HEAD")
        self._git(repo_r, "merge", "--ff-only", "-q", c2)
        got_r = afr.landing_size_stamps(t_r, c2, pre=pre_r)
        self.assertEqual(got_r["size_pair"]["code"], 40)
        self.assertEqual((got_r["band"], got_r["split_band"]), ("lt100", "lt100"))
        self.assertEqual(afr._commit_of(str(repo_r), "0" * 40), "")
        self.assertEqual(afr._commit_of(str(repo_r), "main"), c2)

        # Findings 5/11: a diff sized here that gives None (a binary, an empty net diff) stands; the start's stamps
        # never fill it.
        _, wt_b, _, t_b = self._ff_repo("binary")
        pre_b = afr.pre_landing_size(t_b, t_b.tip)
        self.assertEqual(afr.landing_size_stamps(t_b, t_b.tip, pre=pre_b)["band"], "lt100")
        (wt_b / "src/blob.bin").write_bytes(b"\x00\x01\x02binary\x00")
        self._git(wt_b, "add", "-A")
        self._git(wt_b, "commit", "-qm", "add a binary")
        got_b = afr.landing_size_stamps(t_b, self._git(wt_b, "rev-parse", "HEAD"), pre=pre_b)
        self.assertEqual((got_b["size_pair"], got_b["band"], got_b["landing_road"], got_b["split_landing_road"]),
                         (None, None, None, None))
        self._git(wt_b, "rm", "-q", "src/blob.bin")
        self._write(wt_b, "src/a.py", "base\n")
        self._git(wt_b, "commit", "-qam", "net to nothing")
        got_e = afr.landing_size_stamps(t_b, self._git(wt_b, "rev-parse", "HEAD"), pre=pre_b)
        self.assertEqual((got_e["size_pair"], got_e["band"], got_e["split_band"]), (None, None, None))

        # Findings 6/12: the start's snapshot survives write_state, so bury and record read it from disk.
        sd = self.root / "state-pre"
        t_st = types.SimpleNamespace(state_dir=str(sd))
        st = {k: None for k in afr.KEYS}
        st.update(session="s4-pre", pre_size=pre_b)
        afr.write_state(t_st, st)
        self.assertEqual(afr.read_state(t_st)["pre_size"], json.loads(json.dumps(pre_b)))

        # Findings 7/13: a `D2-A` tag, an `ask` path or `asks.json` in a review or check reason is no ask.
        one = [{"found": 1, "open_s1": 1, "check": "green"}]
        self.assertEqual(br.build_hold_cause("held", "the S1 at modules/wharf-runs/bin/ask:42 — UNVERIFIABLE", one), "review")
        self.assertEqual(br.build_hold_cause("held", "the S1 at build-review:1361 (D2-A split_loop_cap) — UNVERIFIABLE", one), "review")
        self.assertEqual(br.build_hold_cause("held", "the S1 in asks.json lock — UNVERIFIABLE", one), "review")
        self.assertEqual(br.build_hold_cause("held", "check failed in modules/helm/bin/ask", [{"check": "red"}]), "check")
        self.assertEqual(br.build_hold_cause("held", "D2 open", one), "ask")
        self.assertEqual(br.build_hold_cause("held", "waiting for the owner's D-item on review depth", one), "ask")
        self.assertEqual(br.build_hold_cause("held", "a decision the brief leaves open", []), "ask")
        self.assertEqual(br.build_hold_cause("held", "D3", []), "ask")
        # Round 1's item 6: a reason led by its D-item, or a choice the run may not take, is an ask though it names
        # a check or a review.
        self.assertEqual(br.build_hold_cause("held", "D3: which check road the fix takes", one), "ask")
        self.assertEqual(br.build_hold_cause("held", "D3: whether the review covers the vault", one), "ask")
        self.assertEqual(br.build_hold_cause("held", "a choice it may not take: rename the public flag", one), "ask")
        self.assertEqual(br.build_hold_cause("held", "a choice it may not take: rename the public flag", []), "ask")
        self.assertEqual(br.build_hold_cause("held", "D2-A split cap reads wrong — UNVERIFIABLE S1", one), "review")
        # The narrow round's item 5: "a choice" inside a review reason is no ask.
        self.assertEqual(br.build_hold_cause("held", "S1 finding: the default makes a choice the brief forbids; UNVERIFIABLE", one), "review")
        # Fix round 2's round 1, item 5: the allowlist, a cap or a published path inside a review or check reason is
        # that reason's cause; size and publish are autofinish's own hold prefixes.
        red = [{"found": 0, "open_s1": 0, "check": "red"}]
        self.assertEqual(br.build_hold_cause("held", "the S1 at .helloworld/allowlist.txt:12 — UNVERIFIABLE", one), "review")
        self.assertEqual(br.build_hold_cause("held", "UNVERIFIABLE S1: a loop over the cap still reviews", one), "review")
        self.assertEqual(br.build_hold_cause("held", "check failed: helloworld gate, modules/x off the allowlist", red), "check")
        self.assertEqual(br.build_hold_cause("held", "the S1 in the published path guard — UNVERIFIABLE", one), "review")
        self.assertEqual(br.build_hold_cause("held", "a fix over the size cap (160 code)", []), "size")
        self.assertEqual(br.build_hold_cause("held", "a public publish (modules/x goes to the twin)", []), "dnd-publish")

        # The narrow round's item 1: land_verdict's cheap docs reading takes `in_place` as path prefixes (a vault only
        # where the base tracks a file under one), so a docs-only diff outside them stays `docs`.
        wt_d, _ = self._wt("s4-cheap-docs", {"docs/notes.md": "a\n" * 30,
                                                ".claude/workflow.json": json.dumps({"in_place": ["dreams/"]})})
        base_d = self._git(wt_d, "rev-parse", "HEAD")
        self._write(wt_d, "docs/notes.md", "a\n" * 60)
        self._git(wt_d, "commit", "-qam", "more notes")
        self.assertEqual(af.diff_size_stamp(wt_d, base_d, "HEAD", cheap=True)["band"], "docs")
        self._write(wt_d, "dreams/x.md", "tracked\n")
        self._git(wt_d, "add", "-A")
        self._git(wt_d, "commit", "-qm", "a tracked in-place file")
        base_v = self._git(wt_d, "rev-parse", "HEAD")
        self._write(wt_d, "docs/notes.md", "a\n" * 90)
        self._git(wt_d, "commit", "-qam", "notes in a vault")
        self.assertNotEqual(af.diff_size_stamp(wt_d, base_v, "HEAD", cheap=True)["band"], "docs")
        # Fix round 2's round 1, item 4: an in_place folder the base tracks and its .gitignore ignores (this repo's
        # dreams/ and evolve/) is local state, never the vault, as review-gate's lane reads it.
        self._write(wt_d, ".gitignore", "/dreams/\n")
        self._git(wt_d, "add", "-A")
        self._git(wt_d, "commit", "-qm", "ignore the in-place folder")
        base_i = self._git(wt_d, "rev-parse", "HEAD")
        self._write(wt_d, "docs/notes.md", "a\n" * 120)
        self._git(wt_d, "commit", "-qam", "notes beside an ignored in-place folder")
        self.assertEqual(af.diff_size_stamp(wt_d, base_i, "HEAD", cheap=True)["band"], "docs")
        # The landing review's item 1: a prose path under that ignored in_place root is a judge path, as review-gate's
        # lane counts in_place (gated_entries), never `docs`.
        base_j = self._git(wt_d, "rev-parse", "HEAD")
        self._write(wt_d, "dreams/CHANGELOG.md", "a\n" * 40)
        self._git(wt_d, "add", "-f", "dreams/CHANGELOG.md")
        self._git(wt_d, "commit", "-qm", "a changelog under the in-place root")
        self.assertNotEqual(af.diff_size_stamp(wt_d, base_j, "HEAD", cheap=True)["band"], "docs")

        # Fix round 2, item 1: G1 judges only the ⚠ line gate_of read, with gate_of's own logic (step-less deploy/live
        # via gate_word() → policy; step-1 check lines stay check even if the line or later prose says live/deploy/review).
        for line in ("⚠ the live system is not deployed", "⚠ deploy drift: NOT DEPLOYED",
                     "⚠ the deployment drifted from main", "⚠ redeploy pending: hook differs",
                     "⚠ deploying the hook failed", "⚠ undeployed changes on the node",
                     "⚠ the live system differs"):
            self.assertEqual(afr.stop_hold_cause("stopped", "G1", None, [line]), "policy", line)
        for block in (["⚠ step 1 — check failed: suite red"],
                      ["⚠ step 1 — the alive checkpoint"],
                      ["⚠ step 1 — check failed: classes.sh: a live path no prefix covers"],
                      ["⚠ step 1 — check failed: test_x red", "Nothing deployed."],
                      ["⚠ step 1 — check failed: test_x red", "Do this now: rerun once the live probe answers"],
                      ["⚠ step 1 — helm suite red", "the review loop ended clean"]):
            self.assertEqual(afr.stop_hold_cause("stopped", "G1", None, block), "check", block)

        # Round 1's item 3: a sizing read that raises never costs land_verdict its verdict.
        with patch.object(af, "diff_size_stamp", side_effect=RecursionError("deep")):
            lv = af.land_verdict(str(self.repo), wt_s, br_s, "main", mode_hint="default")
        self.assertIn(lv["verdict"], ("lands", "held", "waits", "nobody"))
        self.assertEqual((lv["size_pair"], lv["band"], lv["band_version"]), (None, None, 1))

    def test_fix_round_2_regressions(self):
        # Item 2: rotation_row reuses st["hold_cause"] whenever ended and set, so autofinish.json and
        # finisher-rotation.jsonl agree on `policy` for a G1 live stop.
        _, wt_g, _, t_g = self._ff_repo("g1-rot")
        t_g.repo = "ff-g1-rot"
        t_g.common = self._git(wt_g, "rev-parse", "--path-format=absolute", "--git-common-dir")
        t_g.state_dir = str(Path(self._git(wt_g, "rev-parse", "--absolute-git-dir")) / "claude")
        Path(t_g.state_dir).mkdir(parents=True, exist_ok=True)
        st_g = {k: None for k in afr.KEYS}
        st_g.update(started=afr.now_iso(), session="s4-g1-rot", tip=t_g.tip, by="typed", rule="B",
                    pre_size=afr.pre_landing_size(t_g, t_g.tip))
        rot_file = self.logs / afr.ROTATION_LOG
        if rot_file.exists():
            rot_file.unlink()
        with patch.object(afr, "LOGS", str(self.logs)), \
                patch.object(afr, "read_outcome", return_value=(
                    "stopped", None, "G1", ["⚠ the live system is not deployed", "Do this now: deploy first"])), \
                patch.object(afr, "rotation_gate", return_value=(None, {"scope": "work", "confidential": False})), \
                patch.object(afr, "transcript_cost", return_value={}), \
                patch.object(afr, "run_record", return_value=(None, {})), \
                patch.object(afr, "finished_word"), \
                patch.object(afr, "host_fault", return_value=None), \
                patch.object(afr, "stop_doc_line", return_value=None), \
                patch.object(afr, "automerge_at_end", return_value=None), \
                patch.object(afr, "log"):
            afr.record(t_g, st_g, 0, 0, None, [])
        saved = afr.read_state(t_g)
        self.assertEqual(saved["hold_cause"], "policy")
        rot_rows = [json.loads(l) for l in rot_file.read_text().splitlines() if l.strip()]
        self.assertEqual(len(rot_rows), 1)
        self.assertEqual(rot_rows[0]["hold_cause"], "policy")
        self.assertEqual(rot_rows[0]["hold_cause"], saved["hold_cause"])

        # Item 3: _docs_lane_fallback merges <primary>/.claude/workflow.json (untracked primary lists) even when base
        # tracks no workflow.json, matching review-gate's lane.
        repo_p = self.root / "primary-only"
        subprocess.run(["git", "init", "-q", str(repo_p)], check=True)
        self._write(repo_p, "docs/note.md", "base\n")
        self._git(repo_p, "add", "-A")
        self._git(repo_p, "commit", "-qm", "init without workflow.json")
        # Untracked primary .claude/workflow.json naming a gated docs prefix
        self._write(repo_p, ".claude/workflow.json", json.dumps({"autofinish_exclude": ["docs/gated/"]}))
        wt_p = self.root / "wt-primary-only"
        self._git(repo_p, "worktree", "add", "-q", "-b", "claude/dev/2026-12-19-p-gated", str(wt_p), "main")
        self._write(wt_p, "docs/gated/a.md", "line\n" * 10)
        self._git(wt_p, "add", "-A")
        self._git(wt_p, "commit", "-qm", "add gated doc")
        cheap_g = af.diff_size_stamp(wt_p, "main", "HEAD", cheap=True)
        full_g = af.diff_size_stamp(wt_p, "main", "HEAD", cheap=False)
        self.assertEqual((cheap_g["band"], cheap_g["split_band"]), ("lt100", "lt100"))
        self.assertEqual((cheap_g["band"], cheap_g["split_band"]), (full_g["band"], full_g["split_band"]))
        # Plain docs outside the untracked exclude list still read `docs`.
        wt_p2 = self.root / "wt-primary-plain"
        self._git(repo_p, "worktree", "add", "-q", "-b", "claude/dev/2026-12-19-p-plain", str(wt_p2), "main")
        self._write(wt_p2, "docs/plain.md", "line\n" * 10)
        self._git(wt_p2, "add", "-A")
        self._git(wt_p2, "commit", "-qm", "add plain doc")
        self.assertEqual(af.diff_size_stamp(wt_p2, "main", "HEAD", cheap=True)["band"], "docs")
        # Malformed primary workflow.json fails closed (never `docs`).
        self._write(repo_p, ".claude/workflow.json", "{bad json")
        self.assertEqual(af.diff_size_stamp(wt_p2, "main", "HEAD", cheap=True)["band"], "lt100")

        # Items 4 & 5 (D1-A): pre_landing_size, land_verdict and autofinish-run --dry pass fetch=False and leave
        # git for-each-ref unchanged even when origin holds a round ref; only the waiter's landing_size_stamps fetches.
        orig_r = self.root / "ref-origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(orig_r)], check=True)
        clone_y = self.root / "clone-y"
        clone_x = self.root / "clone-x"
        subprocess.run(["git", "init", "-q", str(clone_y)], check=True)
        self._write(clone_y, ".claude/workflow.json", json.dumps({"autofinish": "all"}))
        self._write(clone_y, "src/a.py", "base\n")
        self._git(clone_y, "add", "-A")
        self._git(clone_y, "commit", "-qm", "init")
        self._git(clone_y, "branch", "-M", "main")
        self._git(clone_y, "remote", "add", "origin", str(orig_r))
        self._git(clone_y, "push", "-q", "-u", "origin", "main")
        subprocess.run(["git", "clone", "-q", str(orig_r), str(clone_x)], check=True)
        br_ref = "claude/dev/2026-12-19-ref-dry"
        wt_y = self.root / "wt-ref-y"
        wt_x = self.root / "wt-ref-x"
        self._git(clone_y, "worktree", "add", "-q", "-b", br_ref, str(wt_y), "main")
        self._write(wt_y, "src/a.py", "base\n" + "x\n" * 30)
        self._git(wt_y, "add", "-A")
        self._git(wt_y, "commit", "-qm", "work")
        self._git(wt_y, "push", "-q", "origin", br_ref)
        # Clone Y writes a round ref with pair_code=300 and pushes it to origin.
        sha_y, err_y = br.append(str(wt_y), br_ref, "Review round 1",
                                 "round 1 found=0 fixed=0 left=0 check=green added=30 added_code=30 added_tests=0 "
                                 "pair_code=300 pair_tests=20 source=build session=sy-1 tip=aaaaaaaaaaaa", push=False)
        self.assertIsNotNone(sha_y, err_y)
        self._git(wt_y, "push", "-q", "origin", f"{br.REF_PREFIX}{br_ref}:{br.REF_PREFIX}{br_ref}")
        # Clone X checks out the branch (no round ref locally, no refs/build-review-origin/).
        self._git(clone_x, "fetch", "-q", "origin", br_ref)
        self._git(clone_x, "worktree", "add", "-q", "-b", br_ref, str(wt_x), "FETCH_HEAD")
        before_refs = self._git(wt_x, "for-each-ref")
        self.assertNotIn("build-review-origin", before_refs)
        tip_x = self._git(wt_x, "rev-parse", "HEAD")
        t_x = types.SimpleNamespace(
            path=str(wt_x), primary=str(clone_x), repo="clone-x", branch=br_ref, tip=tip_x,
            session="fin-ref-dry", window="fin-ref-dry", ladder=(None, "all", None, "all"),
            common=self._git(wt_x, "rev-parse", "--path-format=absolute", "--git-common-dir"),
            state_dir=str(Path(self._git(wt_x, "rev-parse", "--absolute-git-dir")) / "claude"),
            runlog=str(self.logs / "ref-dry.log"),
        )
        # pre_landing_size fetches nothing.
        pre_x = afr.pre_landing_size(t_x, tip_x)
        self.assertIsNone(pre_x["stamps"].get("first_review_pair"))
        self.assertEqual(self._git(wt_x, "for-each-ref"), before_refs)
        # land_verdict fetches nothing.
        lv_x = af.land_verdict(str(clone_x), str(wt_x), br_ref, "main", mode_hint="all")
        self.assertIsNone(lv_x["first_review_pair"])
        self.assertEqual(self._git(wt_x, "for-each-ref"), before_refs)
        # autofinish-run --dry (start_here with args.dry=True) fetches nothing and writes no ref.
        dry_args = types.SimpleNamespace(
            dry=True, by="typed", rule="B", merge=True, sent_from=None, queue=None, job=None,
            road=None, priority=None, session="sess-dry", why_session=None, skip_login=None, skip_until=None,
        )
        with patch.object(afr, "account_pick", return_value=("acct-a", None, "ok")), \
                patch.object(afr, "draw_arm", return_value=(None, "rotation off: no key")), \
                patch.object(afr, "open_sessions", return_value=[]), \
                patch.object(afr, "bundle_text", return_value="bundle\n"), \
                patch.object(afr.subprocess, "call", return_value=0), \
                redirect_stdout(io.StringIO()):
            rc_dry = afr.start_here(t_x, dry_args, None, "typed", "")
        self.assertEqual(rc_dry, 0)
        self.assertEqual(self._git(wt_x, "for-each-ref"), before_refs)
        # The waiter's landing_size_stamps keeps the fetch and picks up origin's pair_code=300.
        stamps_x = afr.landing_size_stamps(t_x, tip_x, pre=pre_x)
        self.assertEqual(stamps_x["first_review_pair"]["code"], 300)
        self.assertIn("refs/build-review-origin/" + br_ref, self._git(wt_x, "for-each-ref"))
        # Once cached, fetch=False reads the cached origin copy without fetching.
        self.assertEqual(af.first_review_pair_of(wt_x, branch=br_ref, fetch=False)["code"], 300)

        # Item 6: a park-landed (or land-split) branch keeps its work's first review pair at landing start and after
        # finish round 1, on real git.
        wt_pl, br_pl = self._wt("s4-park-land", {"src/app.py": "base\n" + "p\n" * 40})
        gd_pl = Path(self._git(wt_pl, "rev-parse", "--absolute-git-dir")) / "claude"
        gd_pl.mkdir(parents=True, exist_ok=True)
        (gd_pl / "build-review.json").write_text(json.dumps({
            "branch": br_pl, "outcome": "cap", "landed": 1700000000,
            "rounds": [{"size_pair": af.size_pair_of(120, 10)}],
        }))
        br.append(str(wt_pl), br_pl, "Round 1",
                  "round 1 found=2 fixed=1 left=1 check=green added=120 added_code=120 added_tests=10 "
                  "pair_code=120 pair_tests=10 source=build session=sp-1 tip=111111111111", push=False)
        br.append(str(wt_pl), br_pl, "Round 2",
                  "round 2 found=0 fixed=0 left=0 check=green added=10 added_code=10 added_tests=0 "
                  "pair_code=130 pair_tests=10 source=build session=sp-1 tip=222222222222", push=False)
        br.append(str(wt_pl), br_pl, "Park land", "land session=sp-1 by=park", push=False)
        # Landing start (before finish round 1): still 120.
        self.assertEqual(af.first_review_pair_of(wt_pl, branch=br_pl, fetch=False)["code"], 120)
        self.assertEqual(br.ref_first_pair(str(wt_pl), br_pl, "sf-1", "finish")["code"], 120)
        self.assertEqual(br.ref_first_pair(str(wt_pl), br_pl, "sb-2", "build"), br.NEW_WORK)
        # After finish round 1 (pair 140): still 120, not 140.
        br.append(str(wt_pl), br_pl, "Finish round 1",
                  "round 1 found=0 fixed=0 left=0 check=green added=10 added_code=10 added_tests=0 "
                  "pair_code=140 pair_tests=10 source=finish session=sf-1 tip=333333333333", push=False)
        self.assertEqual(af.first_review_pair_of(wt_pl, branch=br_pl, fetch=False)["code"], 120)
        self.assertEqual(br.ref_first_pair(str(wt_pl), br_pl, "sf-1", "finish")["code"], 120)
        # After a finish land-split: still 120 for the landing, NEW_WORK for a next build step.
        br.append(str(wt_pl), br_pl, "Land split", "split session=sf-1 by=finish", push=False)
        self.assertEqual(af.first_review_pair_of(wt_pl, branch=br_pl, fetch=False)["code"], 120)
        self.assertEqual(br.ref_first_pair(str(wt_pl), br_pl, "sb-next", "build"), br.NEW_WORK)

        # Item 7: a work's first round on the ref carrying `pair_code=-` (binary/unparsed) returns None / UNREAD_FIRST
        # and never falls back to an earlier step's stale local record; a pre-pair trailer (no `pair_code` key) still
        # falls back to the local record.
        wt_un, br_un = self._wt("s4-unread-pair", {"src/app.py": "base\n" + "u\n" * 20})
        gd_un = Path(self._git(wt_un, "rev-parse", "--absolute-git-dir")) / "claude"
        gd_un.mkdir(parents=True, exist_ok=True)
        (gd_un / "build-review.json").write_text(json.dumps({
            "branch": br_un, "outcome": "cap",
            "rounds": [{"size_pair": af.size_pair_of(120, 10)}],
        }))
        br.append(str(wt_un), br_un, "Step 3 binary round 1",
                  "round 1 found=0 fixed=0 left=0 check=green added=- added_code=- added_tests=- "
                  "pair_code=- pair_tests=- source=build session=su-3 tip=444444444444", push=False)
        self.assertIsNone(af.first_review_pair_of(wt_un, branch=br_un, fetch=False))
        self.assertEqual(br.ref_first_pair(str(wt_un), br_un, "su-4", "build"), br.UNREAD_FIRST)
        self.assertIsNone(br.first_pair_of({
            "first_review_pair": None,
            "rounds": [{"size_pair": af.size_pair_of(80, 0)}],
        }))
        # Pre-pair trailer (no `pair_code` key at all): local record fallback still applies.
        wt_pre, br_pre = self._wt("s4-pre-pair", {"src/app.py": "base\n" + "q\n" * 20})
        gd_pre = Path(self._git(wt_pre, "rev-parse", "--absolute-git-dir")) / "claude"
        gd_pre.mkdir(parents=True, exist_ok=True)
        (gd_pre / "build-review.json").write_text(json.dumps({
            "branch": br_pre, "outcome": "cap",
            "rounds": [{"size_pair": af.size_pair_of(120, 10)}],
        }))
        br.append(str(wt_pre), br_pre, "Pre-S4 round 1",
                  "round 1 found=0 fixed=0 left=0 check=green added=20 source=build session=sq-1 tip=555555555555",
                  push=False)
        self.assertEqual(af.first_review_pair_of(wt_pre, branch=br_pre, fetch=False)["code"], 120)
        self.assertIsNone(br.ref_first_pair(str(wt_pre), br_pre, "sq-2", "build"))

    def test_review_round_2_regressions(self):
        # Items 1 & 7: _docs_lane_fallback normalizes leading ./ and / on workflow entries and includes LAUNCHER_GATES
        # in the launcher repo, matching review-gate.lane().
        repo_n = self.root / "norm-repo"
        subprocess.run(["git", "init", "-q", str(repo_n)], check=True)
        self._write(repo_n, ".claude/workflow.json", json.dumps({
            "autofinish_exclude": ["./docs/gated/", "/docs/slash/", "./docs/pref"]
        }))
        self._write(repo_n, "docs/base.md", "base\n")
        self._git(repo_n, "add", "-A")
        self._git(repo_n, "commit", "-qm", "init")
        for idx, path in enumerate(("docs/gated/a.md", "docs/slash/b.md", "docs/prefix-match.md")):
            wt_n = self.root / f"wt-norm-{idx}"
            self._git(repo_n, "worktree", "add", "-q", "-b", f"claude/dev/2026-12-19-norm-{idx}", str(wt_n), "main")
            self._write(wt_n, path, "line\n" * 10)
            self._git(wt_n, "add", "-A")
            self._git(wt_n, "commit", "-qm", f"add {path}")
            c_st = af.diff_size_stamp(wt_n, "main", "HEAD", cheap=True)
            f_st = af.diff_size_stamp(wt_n, "main", "HEAD", cheap=False)
            self.assertEqual((c_st["band"], c_st["split_band"]), ("lt100", "lt100"), path)
            self.assertEqual((c_st["band"], c_st["split_band"]), (f_st["band"], f_st["split_band"]), path)
        # Launcher repo touching skills/finish/CHANGELOG.md (PROSE_DOCS_RE + LAUNCHER_GATES): never `docs`.
        repo_l = self.root / "synth-launcher"
        subprocess.run(["git", "init", "-q", str(repo_l)], check=True)
        self._write(repo_l, "README.md", "base\n")
        self._git(repo_l, "add", "-A")
        self._git(repo_l, "commit", "-qm", "init")
        wt_l = self.root / "wt-launcher-doc"
        self._git(repo_l, "worktree", "add", "-q", "-b", "claude/dev/2026-12-19-launcher-doc", str(wt_l), "main")
        self._write(wt_l, "skills/finish/CHANGELOG.md", "entry\n" * 10)
        self._git(wt_l, "add", "-A")
        self._git(wt_l, "commit", "-qm", "add finish changelog")
        with patch.dict(os.environ, {"AUTOFINISH_LAUNCHER": "synth-launcher"}):
            c_l = af.diff_size_stamp(wt_l, "main", "HEAD", cheap=True)
            f_l = af.diff_size_stamp(wt_l, "main", "HEAD", cheap=False)
        self.assertEqual((c_l["band"], c_l["split_band"]), ("lt100", "lt100"))
        self.assertEqual((c_l["band"], c_l["split_band"]), (f_l["band"], f_l["split_band"]))

        # Items 2, 9, 10: G1 stop_hold_cause locates the ⚠ line (even after waiter-prepended why), compares check
        # markers against deploy/live whether or not step 1 is named, and hold_cause prefers leading check prefixes.
        for block in (["⚠ step 1 — check failed; the review loop never ran"],
                      ["⚠ step 1 — check failed: board-keys suite red"],
                      ["⚠ step 1 — check failed: diverging case red"],
                      ["⚠ step 1 — suite red: a binary fixture broke"],
                      ["⚠ check failed: classes.sh: a live path no prefix covers"],
                      ["⚠ check failed: deploy script unit test red"],
                      ["⚠ step 1 — check failed: test_build_review (review loop diverged)"],
                      ["⚠ step 1 — check failed: test_autofinish (board-keys test red)"],
                      ["⚠ step 1 — check failed: test_handoff (open S1 test red)"],
                      ["⚠ step 1 — check failed: test_autofinish (the keel holds it)"]):
            self.assertEqual(afr.gate_of(block[0]), "G1", block)
            self.assertEqual(afr.stop_hold_cause("stopped", "G1", None, block), "check", block)
        for line in ("⚠ step 1 — check failed: test_build_review (review loop diverged)",
                     "⚠ step 1 — check failed: test_autofinish (board-keys test red)",
                     "⚠ step 1 — check failed: test_handoff (open S1 test red)",
                     "⚠ step 1 — check failed: test_autofinish (the keel holds it)"):
            self.assertEqual(af.hold_cause(line), "check", line)
        for block in (["⚠ step 1 — the live system is not deployed"],
                      ["the waiter ended: signal 143", "⚠ the live system is not deployed"]):
            self.assertEqual(afr.stop_hold_cause("stopped", "G1", None, block), "policy", block)

        # Item 8: pr's G11 unreadable messages classify as `unreadable`.
        for line in (
            "⚠ step 11 — its config could not be read (workflow.json on origin is not JSON)",
            "⚠ step 11 — the curated diff is held (held: the handed launch's held paths could not be read (OSError))",
            "⚠ step 11 — the curated diff is held (held: the sweep launch's held paths could not be read (ValueError))",
        ):
            self.assertEqual(afr.gate_of(line), "G11", line)
            self.assertEqual(afr.stop_hold_cause("stopped", "G11", None, [line]), "unreadable", line)

        # Items 3, 4, 11, 12: landing_size_stamps reads the round ref via primary even after worktree removal, and
        # does not overwrite an authoritative `"none"` (`pair_code=-`) with a stale pre_st["first_review_pair"].
        orig_m = self.root / "rm-origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(orig_m)], check=True)
        c_src = self.root / "rm-src"
        c_dst = self.root / "rm-dst"
        subprocess.run(["git", "init", "-q", str(c_src)], check=True)
        self._write(c_src, ".claude/workflow.json", json.dumps({"autofinish": "all"}))
        self._write(c_src, "src/a.py", "base\n")
        self._git(c_src, "add", "-A")
        self._git(c_src, "commit", "-qm", "init")
        self._git(c_src, "branch", "-M", "main")
        self._git(c_src, "remote", "add", "origin", str(orig_m))
        self._git(c_src, "push", "-q", "-u", "origin", "main")
        subprocess.run(["git", "clone", "-q", str(orig_m), str(c_dst)], check=True)
        # (a) Cross-host origin round ref read after worktree removal.
        br_rm1 = "claude/dev/2026-12-19-rm-cross"
        wt_s1 = self.root / "wt-rm-s1"
        self._git(c_src, "worktree", "add", "-q", "-b", br_rm1, str(wt_s1), "main")
        self._write(wt_s1, "src/a.py", "base\n" + "x\n" * 20)
        self._git(wt_s1, "commit", "-qam", "work")
        self._git(wt_s1, "push", "-q", "origin", br_rm1)
        br.append(str(wt_s1), br_rm1, "Round 1",
                  "round 1 found=0 fixed=0 left=0 check=green added=20 added_code=20 added_tests=0 "
                  "pair_code=300 pair_tests=20 source=build session=srm-1 tip=aaaaaaaaaaaa", push=False)
        self._git(wt_s1, "push", "-q", "origin", f"{br.REF_PREFIX}{br_rm1}:{br.REF_PREFIX}{br_rm1}")
        self._git(c_dst, "fetch", "-q", "origin", br_rm1)
        tip_rm1 = self._git(c_dst, "rev-parse", "FETCH_HEAD")
        t_rm1 = types.SimpleNamespace(path=str(self.root / "gone-wt-1"), primary=str(c_dst), branch=br_rm1, tip=tip_rm1)
        st_rm1 = afr.landing_size_stamps(t_rm1, tip_rm1, pre={"mb": None, "tip": None, "stamps": {"first_review_pair": None}})
        self.assertEqual(st_rm1["first_review_pair"]["code"], 300)
        # (b) /finish-written local round ref read from primary after worktree removal.
        br_rm2 = "claude/dev/2026-12-19-rm-fin"
        wt_d2 = self.root / "wt-rm-d2"
        self._git(c_dst, "worktree", "add", "-q", "-b", br_rm2, str(wt_d2), "main")
        self._write(wt_d2, "src/a.py", "base\n" + "y\n" * 25)
        self._git(wt_d2, "commit", "-qam", "work")
        tip_rm2 = self._git(wt_d2, "rev-parse", "HEAD")
        t_rm2 = types.SimpleNamespace(path=str(wt_d2), primary=str(c_dst), branch=br_rm2, tip=tip_rm2)
        pre_rm2 = afr.pre_landing_size(t_rm2, tip_rm2)
        self.assertIsNone(pre_rm2["stamps"].get("first_review_pair"))
        br.append(str(wt_d2), br_rm2, "Finish round 1",
                  "round 1 found=0 fixed=0 left=0 check=green added=25 added_code=25 added_tests=0 "
                  "pair_code=220 pair_tests=15 source=finish session=srm-f2 tip=bbbbbbbbbbbb", push=False)
        self._git(c_dst, "worktree", "remove", "--force", str(wt_d2))
        st_rm2 = afr.landing_size_stamps(t_rm2, tip_rm2, pre=pre_rm2)
        self.assertEqual(st_rm2["first_review_pair"]["code"], 220)
        # (c) Authoritative `"none"` (`pair_code=-`) fetched from origin is never overwritten by stale pre_st.
        br_rm3 = "claude/dev/2026-12-19-rm-unread"
        wt_s3 = self.root / "wt-rm-s3"
        wt_d3 = self.root / "wt-rm-d3"
        self._git(c_src, "worktree", "add", "-q", "-b", br_rm3, str(wt_s3), "main")
        self._write(wt_s3, "src/a.py", "base\n" + "z\n" * 10)
        self._git(wt_s3, "commit", "-qam", "work")
        self._git(wt_s3, "push", "-q", "origin", br_rm3)
        br.append(str(wt_s3), br_rm3, "Unread round 1",
                  "round 1 found=0 fixed=0 left=0 check=green added=- added_code=- added_tests=- "
                  "pair_code=- pair_tests=- source=build session=srm-3 tip=cccccccccccc", push=False)
        self._git(wt_s3, "push", "-q", "origin", f"{br.REF_PREFIX}{br_rm3}:{br.REF_PREFIX}{br_rm3}")
        self._git(c_dst, "fetch", "-q", "origin", br_rm3)
        self._git(c_dst, "worktree", "add", "-q", "-b", br_rm3, str(wt_d3), "FETCH_HEAD")
        gd_d3 = Path(self._git(wt_d3, "rev-parse", "--absolute-git-dir")) / "claude"
        gd_d3.mkdir(parents=True, exist_ok=True)
        (gd_d3 / "build-review.json").write_text(json.dumps({
            "branch": br_rm3, "outcome": "cap",
            "rounds": [{"size_pair": af.size_pair_of(120, 10)}],
        }))
        tip_rm3 = self._git(wt_d3, "rev-parse", "HEAD")
        t_rm3 = types.SimpleNamespace(path=str(wt_d3), primary=str(c_dst), branch=br_rm3, tip=tip_rm3)
        pre_rm3 = afr.pre_landing_size(t_rm3, tip_rm3)
        self.assertEqual(pre_rm3["stamps"]["first_review_pair"]["code"], 120)
        st_rm3 = afr.landing_size_stamps(t_rm3, tip_rm3, pre=pre_rm3)
        self.assertIsNone(st_rm3["first_review_pair"])

        # Item 13: build-review.planned_pair_of catches malformed/stale landing-ready.json and continues to history.
        wt_lr, br_lr = self._wt("s4-bad-lr", {"src/x.py": "x\n"})
        rel_lr = "docs/handoff/2026-12-19-s4-bad-lr.md"
        self._write(wt_lr, rel_lr, "Task: Demo\nEstimate: code=250 tests=300\n")
        self._git(wt_lr, "add", rel_lr)
        self._git(wt_lr, "commit", "-qm", "Brief: demo")
        self._git(wt_lr, "rm", "-q", rel_lr)
        self._git(wt_lr, "commit", "-qm", "curate")
        gd_lr = Path(self._git(wt_lr, "rev-parse", "--absolute-git-dir")) / "claude"
        gd_lr.mkdir(parents=True, exist_ok=True)
        (gd_lr / "landing-ready.json").write_text("{malformed")
        self.assertEqual(br.planned_pair_of(wt_lr, br_lr)["code"], 250)
        self.assertEqual(af.planned_pair_of(wt_lr, "main", "HEAD", br_lr)["code"], 250)
        (gd_lr / "landing-ready.json").write_text(json.dumps({
            "branch": br_lr, "tip": "0" * 40, "brief_tip": "1" * 40, "brief_path": rel_lr, "intent": "old",
        }))
        self.assertEqual(br.planned_pair_of(wt_lr, br_lr)["code"], 250)
        self.assertEqual(af.planned_pair_of(wt_lr, "main", "HEAD", br_lr)["code"], 250)

        # Item 15: reopening a 0-round held loop pops first_review_pair=None so a subsequent round + clean end stamps it.
        (self.cfg / "wharf-runs/build-review-rounds").write_text("5\n")
        wt_ro, _ = self._wt("s4-reopen0", {"src/app.py": "base\n" + "r\n" * 40, "tests/t.py": "t\n" * 20})
        env_ro = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-ro-1")
        e0 = subprocess.run([sys.executable, str(B / "build-review"), "end", str(wt_ro),
                             "--outcome", "held", "--why", "D1 open"],
                            env=env_ro, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(e0.returncode, 0, e0.stderr + e0.stdout)
        rec_ro = Path(self._git(wt_ro, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json"
        self.assertIsNone(json.loads(rec_ro.read_text())["first_review_pair"])
        r1 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_ro),
                             "--found", "0", "--fixed", "0", "--check", "green"],
                            env=env_ro, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
        e1 = subprocess.run([sys.executable, str(B / "build-review"), "end", str(wt_ro), "--outcome", "clean"],
                            env=env_ro, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(e1.returncode, 0, e1.stderr + e1.stdout)
        d_ro = json.loads(rec_ro.read_text())
        self.assertEqual((d_ro["first_review_pair"]["code"], d_ro["first_review_pair"]["tests"]), (40, 20))

        # Item 16: build-review end consults ref_first_pair on 0-round held ends (cross-clone fix round & finish loop).
        wt_e0, br_e0 = self._wt("s4-end0-ref", {"src/app.py": "base\n" + "e\n" * 30})
        br.append(str(wt_e0), br_e0, "Build round 1",
                  "round 1 found=1 fixed=0 left=1 check=green added=120 added_code=120 added_tests=10 "
                  "pair_code=120 pair_tests=10 source=build session=se0-b1 tip=111111111111", push=False)
        br.append(str(wt_e0), br_e0, "Cap", "cap session=se0-b1 source=build found=1", push=False)
        env_b2 = dict(os.environ, CLAUDE_CODE_SESSION_ID="se0-b2")
        eb2 = subprocess.run([sys.executable, str(B / "build-review"), "end", str(wt_e0),
                              "--outcome", "held", "--why", "D1 open"],
                             env=env_b2, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(eb2.returncode, 0, eb2.stderr + eb2.stdout)
        rec_e0 = Path(self._git(wt_e0, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json"
        self.assertEqual(json.loads(rec_e0.read_text())["first_review_pair"]["code"], 120)
        # Finish loop 0-round held end after build clean.
        wt_ef, br_ef = self._wt("s4-end0-fin", {"src/app.py": "base\n" + "f\n" * 30})
        br.append(str(wt_ef), br_ef, "Build round 1",
                  "round 1 found=0 fixed=0 left=0 check=green added=120 added_code=120 added_tests=10 "
                  "pair_code=120 pair_tests=10 source=build session=sef-b1 tip=222222222222", push=False)
        br.append(str(wt_ef), br_ef, "Clean", "clean session=sef-b1 source=build", push=False)
        env_f1 = dict(os.environ, CLAUDE_CODE_SESSION_ID="sef-f1")
        ef1 = subprocess.run([sys.executable, str(B / "build-review"), "end", str(wt_ef),
                              "--phase", "finish", "--outcome", "held", "--why", "check failed"],
                             env=env_f1, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(ef1.returncode, 0, ef1.stderr + ef1.stdout)
        rec_ef = Path(self._git(wt_ef, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review-finish.json"
        self.assertEqual(json.loads(rec_ef.read_text())["first_review_pair"]["code"], 120)

    def test_review_round_3_regressions(self):
        # Items 1 & 7: stale refs/heads/<branch>-raw from an earlier/abandoned loop never leaks after a reset or
        # chained step; tip/HEAD Seed: and validated intent_at take precedence.
        wt_raw, br_raw = self._wt(
            "s4-stale-raw",
            {"src/x.py": "x\n"},
            brief="Task: Old loop\nEstimate: code=70 tests=140\n",
            subject="Seed: old work",
        )
        rel_raw = "docs/handoff/2026-12-19-s4-stale-raw.md"
        pin_raw = self._git(wt_raw, "rev-parse", "HEAD")
        # Simulate landingready.prepare(): create <branch>-raw at the uncurated tip, squash-drop brief onto
        # origin/main (so `Seed:` is gone from HEAD's history and `intent_at` is genuinely exercised), write receipt.
        self._git(wt_raw, "branch", "-f", br_raw + "-raw", pin_raw)
        self._git(wt_raw, "rm", "-q", rel_raw)
        self._git(wt_raw, "commit", "-qm", "drop brief")
        cur_tree = self._git(wt_raw, "rev-parse", "HEAD^{tree}")
        cur_base = self._git(wt_raw, "rev-parse", "origin/main")
        cur_tip = self._git(wt_raw, "commit-tree", cur_tree, "-p", cur_base, "-m", "curate")
        self._git(wt_raw, "reset", "-q", "--hard", cur_tip)
        gd_raw = Path(self._git(wt_raw, "rev-parse", "--absolute-git-dir")) / "claude"
        gd_raw.mkdir(parents=True, exist_ok=True)
        (gd_raw / "landing-ready.json").write_text(json.dumps({
            "branch": br_raw, "tip": cur_tip, "brief_tip": pin_raw, "brief_path": rel_raw,
            "intent": "Task: Old loop\nEstimate: code=70 tests=140\n",
        }))
        mb_raw = self._git(wt_raw, "merge-base", "origin/main", "HEAD")
        self.assertEqual(af.planned_pair_of(wt_raw, mb_raw, "HEAD", br_raw)["code"], 70)
        self.assertEqual(br.planned_pair_of(wt_raw, br_raw)["code"], 70)
        # Reset to origin/main and commit plain work with no brief: stale -raw must NOT leak.
        self._git(wt_raw, "reset", "-q", "--hard", "origin/main")
        self._write(wt_raw, "src/y.py", "y\n")
        self._git(wt_raw, "add", "-A")
        self._git(wt_raw, "commit", "-qm", "plain work, no brief")
        mb_plain = self._git(wt_raw, "merge-base", "origin/main", "HEAD")
        self.assertIsNone(af.planned_pair_of(wt_raw, mb_plain, "HEAD", br_raw))
        self.assertIsNone(br.planned_pair_of(wt_raw, br_raw))
        # Covering record preparation receipt raising during intent_at also marks stale_receipt and never leaks -raw.
        (gd_raw / "landing-ready.json").unlink()
        bad_prep = {"branch": br_raw, "tip": self._git(wt_raw, "rev-parse", "HEAD"),
                    "brief_tip": "0" * 40, "brief_path": rel_raw, "intent": "bad"}
        with patch.object(br, "covering_record", return_value=({"preparation": bad_prep}, None)):
            self.assertIsNone(br.planned_pair_of(wt_raw, br_raw))
        # Commit a new Seed: brief: HEAD's Seed: beats stale -raw.
        self._write(wt_raw, rel_raw, "Task: New loop\nEstimate: code=250 tests=300\n")
        self._git(wt_raw, "add", rel_raw)
        self._git(wt_raw, "commit", "-qm", "Seed: new work")
        self.assertEqual(af.planned_pair_of(wt_raw, mb_plain, "HEAD", br_raw)["code"], 250)
        self.assertEqual(br.planned_pair_of(wt_raw, br_raw)["code"], 250)
        # Chained step: -raw holds a Seed: brief without Estimate:, HEAD holds step 2's non-Seed: brief with Estimate:.
        wt_ch, br_ch = self._wt(
            "s4-chain-raw",
            {"src/a.py": "a\n"},
            brief="Task: Step 1 with no estimate\n",
            subject="Seed: step 1",
        )
        self._git(wt_ch, "branch", "-f", br_ch + "-raw", self._git(wt_ch, "rev-parse", "HEAD"))
        self._git(wt_ch, "reset", "-q", "--hard", "origin/main")
        self._write(wt_ch, "docs/handoff/2026-12-20-s4-chain-raw.md", "Task: Step 2\nEstimate: code=180 tests=90\n")
        self._git(wt_ch, "add", "-A")
        self._git(wt_ch, "commit", "-qm", "Brief: step 2")
        mb_ch = self._git(wt_ch, "merge-base", "origin/main", "HEAD")
        self.assertEqual(af.planned_pair_of(wt_ch, mb_ch, "HEAD", br_ch)["code"], 180)
        self.assertEqual(br.planned_pair_of(wt_ch, br_ch)["code"], 180)

        # Item 2: _extract_held_reason strips leading ⚠/step and inner `held:` so G11 curated-diff holds and config
        # unread lines match startswith rules instead of falling through to substring checks.
        for line, want in (
            ("⚠ step 11 — the curated diff is held (held: the handed slice could not be read (OSError))", "unreadable"),
            ("⚠ step 11 — the curated diff is held (held: a public publish (docs/board-keys.md goes to the public twin))", "dnd-publish"),
            ("⚠ step 11 — the curated diff is held (held: a public publish (docs/main-red.md goes to the public twin))", "dnd-publish"),
            ("⚠ step 11 — the curated diff is held (held: a deletion of data (docs/diverging.json))", "dnd-delete"),
            ("⚠ step 11 — the curated diff is held (held: a binary (passkey.bin): no landing carries one unread)", "binary"),
            ("⚠ step 11 — the curated diff is held (held: money in the diff (docs/cost.md: $10 check failed))", "dnd-money"),
            ("⚠ step 11 — the curated diff is held (held: a fix's diff unread in part (docs/diverging-notes.md))", "unreadable"),
            ("⚠ step 11 — the curated diff is held (held: a fix over the size cap (151 inserted code lines, the cap 150) — a fix branch, under ops_mode dnd (scope review loop's ops_mode))", "size"),
            ("⚠ step 11 — its config could not be read (board-keys parse error)", "unreadable"),
        ):
            self.assertEqual(afr.stop_hold_cause("stopped", "G11", None, [line]), want, line)

        # Item 3: _classify_hold_lines inspects only the ⚠ line, never later /finish report lines.
        for gate, block in (
            ("G11", ["⚠ step 11 — rebase conflict on modules/foo/bar.py", "Check: all passed.",
                     "Review: the review loop ended clean after 2 rounds.", "Open items: None."]),
            ("G11", ["⚠ step 11 — git push rejected (non-fast-forward)", "Open items: None."]),
            ("G11", ["⚠ step 11 — git push refused by remote", "Note: check failed on attempt 1, then fixed."]),
            ("held", ["⚠ held (the PR keeps `hold`): readied by the yard, it lands by the tap",
                      "The review loop ended clean."]),
        ):
            self.assertEqual(afr.stop_hold_cause("stopped", gate, None, block), "other", (gate, block))

        # Items 4 & 9: _verdict_settle clears hold_cause on both autofinish.json and finisher-rotation.jsonl.
        _, wt_vs, br_vs, t_vs = self._ff_repo("verdict-settle")
        t_vs.repo = "ff-verdict-settle"
        t_vs.common = self._git(wt_vs, "rev-parse", "--path-format=absolute", "--git-common-dir")
        t_vs.state_dir = str(Path(self._git(wt_vs, "rev-parse", "--absolute-git-dir")) / "claude")
        Path(t_vs.state_dir).mkdir(parents=True, exist_ok=True)
        st_vs = {k: None for k in afr.KEYS}
        st_vs.update(started=afr.now_iso(), ended=afr.now_iso(), session="s4-vs-1", tip=t_vs.tip,
                     by="handed", rule="B", outcome="stopped", gate="no-landing", hold_cause="other")
        afr.write_state(t_vs, st_vs)
        rot_vs = self.logs / afr.ROTATION_LOG
        rot_vs.write_text(json.dumps({
            "repo": t_vs.repo, "primary": t_vs.primary, "branch": br_vs, "session": "s4-vs-1",
            "outcome": "stopped", "gate": "no-landing", "hold_cause": "other", "landing": None,
        }) + "\n")
        v_vs = {"pr": 42, "head": t_vs.tip, "session": "s4-vs-1"}
        with patch.object(afr, "LOGS", str(self.logs)), \
                patch.object(afr, "pr_bin", return_value=None), \
                patch.object(afr, "log"):
            rc_vs, _ = afr._verdict_settle(t_vs, v_vs, {"merged_at": "2026-12-21T00:00:00Z"})
        self.assertEqual(rc_vs, 0)
        saved_vs = afr.read_state(t_vs)
        self.assertEqual((saved_vs["outcome"], saved_vs["gate"], saved_vs.get("hold_cause")), ("launched", None, None))
        rot_after = [json.loads(l) for l in rot_vs.read_text().splitlines() if l.strip()]
        self.assertEqual((rot_after[0]["landing"], rot_after[0]["hold_cause"]), ("settled", None))

        # Item 8: give_back clears/updates start_here's pre-populated hold_cause to "other".
        for hold_val, init_cause in (("a public publish (modules/x goes to the public twin)", "dnd-publish"),
                                     (None, None)):
            st_gb = {k: None for k in afr.KEYS}
            st_gb.update(started=afr.now_iso(), session="s4-gb-1", tip=t_vs.tip, by="typed", rule="B",
                         hold=hold_val, hold_cause=init_cause)
            afr.give_back(t_vs, "s4-gb-1", None, st_gb)
            got_gb = afr.read_state(t_vs)
            self.assertEqual((got_gb["outcome"], got_gb["gate"], got_gb["hold_cause"]),
                             ("never-started", afr.REFUSED, "other"))

        # Item 6: diff_size_stamp uses raw numstat bytes (handles non-UTF-8 text, bare CR, and `:`-prefixed paths
        # without UnicodeDecodeError or None), and landing_size_stamps / land_verdict isolate sibling stamps.
        wt_u, br_u = self._wt(
            "s4-raw-bytes",
            {"src/ok.py": "a\nb\n"},
            brief="Task: Raw bytes\nEstimate: code=20 tests=5\n",
            subject="Seed: raw bytes",
        )
        (wt_u / "tests/fixtures").mkdir(parents=True, exist_ok=True)
        (wt_u / "tests/fixtures/sample.txt").write_bytes(b"caf\xe9\n")
        (wt_u / "tests/fixtures/cr.txt").write_bytes(b"foo\rbar\n")
        (wt_u / ":notes.txt").write_bytes(b"one\ntwo\n")
        self._git(wt_u, "add", "-A")
        self._git(wt_u, "commit", "-qm", "add non-utf8, cr, and colon path")
        mb_u = self._git(wt_u, "merge-base", "origin/main", "HEAD")
        st_u = af.diff_size_stamp(wt_u, mb_u, "HEAD")
        br_u_pair = br.diff_size_pair(wt_u, "origin/main", "HEAD")
        self.assertIsNotNone(st_u["size_pair"])
        self.assertEqual((st_u["size_pair"]["code"], st_u["size_pair"]["tests"]),
                         (br_u_pair["code"], br_u_pair["tests"]))
        # Isolation: an exception in diff_size_stamp never drops planned_pair or first_review_pair.
        tip_u = self._git(wt_u, "rev-parse", "HEAD")
        t_u = types.SimpleNamespace(path=str(wt_u), primary=str(self.repo), branch=br_u, tip=tip_u)
        with patch.object(af, "diff_size_stamp", side_effect=RuntimeError("boom")):
            iso_st = afr.landing_size_stamps(t_u, tip_u)
            iso_lv = af.land_verdict(str(self.repo), wt_raw, br_raw, "main", mode_hint="default")
        self.assertEqual(iso_st["planned_pair"]["code"], 20)
        self.assertEqual(iso_lv["planned_pair"]["code"], 250)

        # Items 5 & 11: build-review checked recomputes landed_pair at rev to match coverage.size_pair.
        (self.cfg / "wharf-runs/build-review-rounds").write_text("5\n")
        wt_ck, _ = self._wt("s4-checked", {"src/app.py": "base\nline1\nline2\n"})
        env_ck = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-ck-1")
        r_ck = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_ck),
                               "--found", "0", "--fixed", "0"],
                              env=env_ck, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r_ck.returncode, 0, r_ck.stderr + r_ck.stdout)
        e_ck = subprocess.run([sys.executable, str(B / "build-review"), "end", str(wt_ck), "--outcome", "reviewed"],
                              env=env_ck, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(e_ck.returncode, 0, e_ck.stderr + e_ck.stdout)
        self._write(wt_ck, "docs/plan.md", "p\n" * 11)
        self._git(wt_ck, "add", "docs/plan.md")
        self._git(wt_ck, "commit", "-qm", "prose only")
        rev2_ck = self._git(wt_ck, "rev-parse", "HEAD")
        sum_dir = self.root / "ck-summary"
        sum_dir.mkdir()
        (sum_dir / "summary").write_text("DONE 1/1\n")
        (sum_dir / ".check-run.json").write_text(json.dumps({
            "version": 1, "head": rev2_ck, "partial": None, "dirty": False, "untracked": False,
        }))
        ck_run = subprocess.run([sys.executable, str(B / "build-review"), "checked", str(wt_ck),
                                 "--summary", str(sum_dir)],
                                env=env_ck, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(ck_run.returncode, 0, ck_run.stderr + ck_run.stdout)
        rec_ck = json.loads((Path(self._git(wt_ck, "rev-parse", "--absolute-git-dir")) / "claude" / "build-review.json").read_text())
        self.assertEqual(rec_ck["outcome"], "clean")
        self.assertEqual(rec_ck["tip"], rev2_ck)
        self.assertEqual(rec_ck["landed_pair"]["code"], rec_ck["coverage"]["size_pair"]["code"])
        self.assertEqual(rec_ck["landed_pair"]["code"], 13)

        # Item 12: logging a replaced unended session as `died` sizes landed_pair and planned_pair at the dead loop's
        # own tip/branch, never the replacing session's HEAD.
        wt_d1, _ = self._wt(
            "s4-died-one",
            {"src/a.py": "a\n" * 50},
            brief="Task: Branch one\nEstimate: code=55 tests=10\n",
            subject="Seed: branch one",
        )
        env_d1 = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-d1-s1")
        rd1 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_d1),
                              "--found", "0", "--fixed", "0", "--check", "green"],
                             env=env_d1, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rd1.returncode, 0, rd1.stderr + rd1.stdout)
        # (a) Same branch grows before S2 replaces S1: S1's died row keeps S1's round-1 size (50), not S2's (200).
        self._write(wt_d1, "src/a.py", "a\n" * 200)
        self._git(wt_d1, "commit", "-qam", "grow to 200")
        env_d2 = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-d1-s2")
        rd2 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_d1),
                              "--found", "0", "--fixed", "0", "--check", "green"],
                             env=env_d2, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rd2.returncode, 0, rd2.stderr + rd2.stdout)
        log_rows = [json.loads(l) for l in (self.logs / "build-review.jsonl").read_text().splitlines() if l.strip()]
        died_s1 = [r for r in log_rows if r.get("session") == "s4-d1-s1" and r.get("outcome") == "died"][-1]
        self.assertEqual(died_s1["landed_pair"]["code"], 50)
        self.assertEqual(died_s1["planned_pair"]["code"], 55)
        # (b) Worktree switches to another branch (5 lines, no branch-1 brief) before S3 replaces S2:
        # S2's died row keeps branch 1's landed_pair (200) and planned_pair (55).
        self._git(wt_d1, "checkout", "-q", "-b", "claude/dev/2026-12-19-s4-died-two", "origin/main")
        self._write(wt_d1, "src/b.py", "b\n" * 5)
        self._git(wt_d1, "add", "-A")
        self._git(wt_d1, "commit", "-qm", "branch two work")
        env_d3 = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-d1-s3")
        rd3 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_d1),
                              "--found", "0", "--fixed", "0", "--check", "green"],
                             env=env_d3, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rd3.returncode, 0, rd3.stderr + rd3.stdout)
        log_rows = [json.loads(l) for l in (self.logs / "build-review.jsonl").read_text().splitlines() if l.strip()]
        died_s2 = [r for r in log_rows if r.get("session") == "s4-d1-s2" and r.get("outcome") == "died"][-1]
        self.assertEqual(died_s2["landed_pair"]["code"], 200)
        self.assertEqual(died_s2["planned_pair"]["code"], 55)

    def test_review_round_4_regressions(self):
        # Items 1 & 5: settle_landing clears hold_cause=None when settling a no-landing row as landing="settled",
        # while leaving hold_cause unchanged when landing="unknown" (e.g. closed unmerged PR).
        rot_p = self.logs / afr.ROTATION_LOG
        base_row = {
            "repo": "shop", "primary": str(self.repo), "slug": "example/shop", "main": "main",
            "branch": "claude/laptop/2026-12-19-settle-ok", "tip": "b" * 40,
            "session": "s4-settle-1", "started": "2026-12-20T01:00:00Z", "by": "handed", "rule": "B",
            "outcome": "stopped", "gate": "no-landing", "pr": 88, "hold": None, "hold_cause": "other",
            "pushed": "b" * 40, "base": "main", "base_tip": "a" * 40,
            "settled": None, "landing": None, "scope": "work", "confidential": False,
        }
        closed_row = dict(base_row, branch="claude/laptop/2026-12-19-settle-closed",
                          session="s4-settle-2", pr=89)
        rot_p.write_text(json.dumps(base_row) + "\n" + json.dumps(closed_row) + "\n")

        def fake_api(method, path, *a, **kw):
            if path.endswith("/pulls/88"):
                return 200, {
                    "state": "closed", "merged_at": "2026-12-20T02:00:00Z",
                    "base": {"ref": "main"}, "head": {"sha": "b" * 40},
                    "merge_commit_sha": "c" * 40, "merged_by": {"login": "bot"},
                    "additions": 10, "deletions": 2,
                }
            if path.endswith("/pulls/89"):
                return 200, {"state": "closed", "merged_at": None}
            return 404, None

        with patch.object(afr, "LOGS", str(self.logs)), \
                patch.object(afr.common, "api", side_effect=fake_api), \
                patch.object(afr, "rotation_fence", return_value=None), \
                patch.object(afr, "rotation_window", return_value=(None, "")), \
                patch.object(afr, "settle_row", return_value=False):
            upd_ok = afr.settle_landing(base_row, [base_row])
            self.assertEqual(upd_ok, {"landing": "settled", "landing_why": None,
                                      "merged_at": "2026-12-20T02:00:00Z", "pr": 88, "hold_cause": None,
                                      "pr_ref": "example/shop#88", "landed_head": "b" * 40})
            upd_closed = afr.settle_landing(closed_row, [closed_row])
            self.assertEqual(upd_closed["landing"], "unknown")
            self.assertNotIn("hold_cause", upd_closed)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc_rot = afr.rotation(["--settle", "--json"])
            self.assertEqual(rc_rot, 0)
        persisted = [json.loads(l) for l in rot_p.read_text().splitlines() if l.strip()]
        by_sess = {r["session"]: r for r in persisted}
        self.assertEqual((by_sess["s4-settle-1"]["landing"], by_sess["s4-settle-1"]["hold_cause"]), ("settled", None))
        self.assertTrue(afr.landed_row(by_sess["s4-settle-1"]))
        self.assertEqual((by_sess["s4-settle-2"]["landing"], by_sess["s4-settle-2"]["hold_cause"]), ("unknown", "other"))

        # Item 3: build_hold_cause keeps explicit non-review held reasons as "other" even after rounds with found/red,
        # and only falls back to rounds[-1] (checking unfixed `left` / `open_s1`) when `why` is blank.
        r_fixed = [{"found": 2, "fixed": 2, "left": 0, "open_s1": 0, "check": "green"}]
        r_red = [{"found": 0, "fixed": 0, "left": 0, "open_s1": 0, "check": "red"}]
        r_left = [{"found": 2, "fixed": 1, "left": 1, "open_s1": 0, "check": "green"}]
        for reason in (
            "usage limit: codex 5h window spent",
            "failed: vendor build exceeded its time cap",
            "held: origin/main does not merge cleanly on modules/x.py",
            "held: no pushed snapshot names the builder's work, so no remedy run starts",
            "a live write",
        ):
            self.assertEqual(br.build_hold_cause("held", reason, r_fixed), "other", reason)
            self.assertEqual(br.build_hold_cause("held", reason, r_red), "other", reason)
        self.assertEqual(br.build_hold_cause("held", "", r_fixed), "other")
        self.assertEqual(br.build_hold_cause("held", "", r_left), "review")
        self.assertEqual(br.build_hold_cause("held", "", r_red), "check")
        # End-to-end CLI: round with 2 found / 2 fixed / 0 left followed by `end --outcome held --why "usage limit: ..."`
        (self.cfg / "wharf-runs/build-review-rounds").write_text("5\n")
        wt_lim, _ = self._wt("s4-limit-hold", {"src/app.py": "base\n" + "l\n" * 10})
        vf_lim = self.root / "vf-lim.txt"
        vf_lim.write_text(
            "src/app.py:1 — [S2] defect one\nverdict: WRONG\nevidence: traced one\n\n"
            "src/app.py:2 — [S2] defect two\nverdict: WRONG\nevidence: traced two\n"
        )
        env_lim = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-lim-1")
        r_lim = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_lim),
                                "--verdicts", str(vf_lim), "--fixed", "2", "--check", "green"],
                               env=env_lim, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(r_lim.returncode, 0, r_lim.stderr + r_lim.stdout)
        e_lim = subprocess.run([sys.executable, str(B / "build-review"), "end", str(wt_lim),
                                "--outcome", "held", "--why", "usage limit: codex 5h window spent"],
                               env=env_lim, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(e_lim.returncode, 0, e_lim.stderr + e_lim.stdout)
        log_rows = [json.loads(l) for l in (self.logs / "build-review.jsonl").read_text().splitlines() if l.strip()]
        lim_row = [r for r in log_rows if r.get("session") == "s4-lim-1" and r.get("outcome") == "held"][-1]
        self.assertEqual(lim_row["hold_cause"], "other")

        # Items 4 & 8: landingready.intent_at passes `branch` into saved_intent so prepared planned_pair survives
        # detached HEAD and cross-branch `died` logging.
        lr = load_mod("lr_s4", B / "landingready.py")
        wt_p4, br_p4 = self._wt(
            "s4-prep-detach",
            {"src/p4.py": "p\n" * 50},
            brief="Task: Prepared branch\nEstimate: code=55 tests=10\n",
            subject="Seed: prepared p4",
        )
        rel_p4 = "docs/handoff/2026-12-19-s4-prep-detach.md"
        mail = "test" + "@" + "example.invalid"
        lr.prepare(
            wt_p4, "origin/main",
            f"wharf-runs: prepared p4\n\nBody.\n\nCo-Authored-By: Test <{mail}>\n",
            brief=wt_p4 / rel_p4, identity=("Test", mail),
        )
        cur_p4 = self._git(wt_p4, "rev-parse", "HEAD")
        mb_p4 = self._git(wt_p4, "merge-base", "origin/main", cur_p4)
        self.assertEqual(af.planned_pair_of(wt_p4, mb_p4, cur_p4, br_p4)["code"], 55)
        self.assertEqual(br.planned_pair_of(wt_p4, br_p4)["code"], 55)
        # Detached HEAD at cur_p4: intent_at, af.planned_pair_of and br.planned_pair_of all keep code=55, tests=10.
        self._git(wt_p4, "checkout", "-q", "--detach", cur_p4)
        rec_p4 = lr.read_receipt(Path(self._git(wt_p4, "rev-parse", "--absolute-git-dir")) / "claude" / "landing-ready.json")
        self.assertIsNotNone(lr.intent_at(wt_p4, br_p4, rec_p4, cur_p4))
        self.assertEqual(af.planned_pair_of(wt_p4, mb_p4, cur_p4, br_p4)["code"], 55)
        self.assertEqual(br.planned_pair_of(wt_p4, br_p4, tip=cur_p4)["code"], 55)
        # Cross-branch `died` logging on a prepared branch: s1 records a round on br_p4, worktree switches to br_p4_two,
        # s2 replaces s1 -> s1's `died` row preserves br_p4's prepared planned_pair (55/10).
        self._git(wt_p4, "checkout", "-q", br_p4)
        env_p4_s1 = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-p4-s1")
        rp1 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_p4),
                              "--found", "0", "--fixed", "0", "--check", "green"],
                             env=env_p4_s1, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rp1.returncode, 0, rp1.stderr + rp1.stdout)
        self._git(wt_p4, "checkout", "-q", "-b", "claude/laptop/2026-12-19-s4-prep-other", "origin/main")
        self._write(wt_p4, "src/other.py", "o\n" * 5)
        self._git(wt_p4, "add", "-A")
        self._git(wt_p4, "commit", "-qm", "other branch work")
        env_p4_s2 = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-p4-s2")
        rp2 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_p4),
                              "--found", "0", "--fixed", "0", "--check", "green"],
                             env=env_p4_s2, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(rp2.returncode, 0, rp2.stderr + rp2.stdout)
        log_rows = [json.loads(l) for l in (self.logs / "build-review.jsonl").read_text().splitlines() if l.strip()]
        died_p4 = [r for r in log_rows if r.get("session") == "s4-p4-s1" and r.get("outcome") == "died"][-1]
        self.assertEqual((died_p4["planned_pair"]["code"], died_p4["planned_pair"]["tests"]), (55, 10))
        self.assertEqual(died_p4["landed_pair"]["code"], 50)

        # Item 7: `died` logging does NOT fall back to last_r["size_pair"] when d_tip is reachable and diff_size_pair
        # authoritatively returned None (binary file or net-zero revert committed after the reviewed commit).
        rg_log = self.logs / "review-gate.jsonl"
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for tag, make_rev2 in (
            ("bin", lambda w: (w / "assets").mkdir(exist_ok=True) or (w / "assets/blob.bin").write_bytes(b"\x00\x01\x02\x00")),
            ("zero", lambda w: self._write(w, "src/app.py", "base\n")),
        ):
            wt_z, br_z = self._wt("s4-died-" + tag, {"src/app.py": "base\n" + "z\n" * 40})
            rev1_z = self._git(wt_z, "rev-parse", "HEAD")
            with open(rg_log, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"ts": now_iso, "phase": "build", "project": "shop",
                                     "branch": br_z, "head": rev1_z}) + "\n")
            make_rev2(wt_z)
            self._git(wt_z, "add", "-A")
            self._git(wt_z, "commit", "-qm", "rev2 " + tag)
            rev2_z = self._git(wt_z, "rev-parse", "HEAD")
            self.assertIsNone(br.diff_size_pair(wt_z, "origin/main", rev2_z))
            env_z1 = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-z1-" + tag)
            vf_z = self.root / ("vf-z-" + tag + ".txt")
            vf_z.write_text("src/app.py:1 — [S2] defect\nverdict: WRONG\nevidence: traced\n")
            rz1 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_z),
                                  "--verdicts", str(vf_z), "--fixed", "1", "--check", "green"],
                                 env=env_z1, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(rz1.returncode, 0, rz1.stderr + rz1.stdout)
            env_z2 = dict(os.environ, CLAUDE_CODE_SESSION_ID="s4-z2-" + tag)
            rz2 = subprocess.run([sys.executable, str(B / "build-review"), "round", str(wt_z),
                                  "--found", "0", "--fixed", "0", "--check", "green"],
                                 env=env_z2, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(rz2.returncode, 0, rz2.stderr + rz2.stdout)
            log_rows = [json.loads(l) for l in (self.logs / "build-review.jsonl").read_text().splitlines() if l.strip()]
            died_z = [r for r in log_rows if r.get("session") == "s4-z1-" + tag and r.get("outcome") == "died"][-1]
            self.assertEqual(died_z["rounds"][-1]["size_pair"]["code"], 40)
            self.assertIsNone(died_z["landed_pair"], tag)


    def _br(self, wt, session, *args, **env):
        return subprocess.run([sys.executable, str(B / "build-review"), args[0], str(wt), *args[1:]],
                              env=dict(os.environ, CLAUDE_CODE_SESSION_ID=session, **env),
                              capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)

    def _rec(self, wt):
        gd = Path(self._git(wt, "rev-parse", "--absolute-git-dir"))
        return json.loads((gd / "claude/build-review.json").read_text())

    def test_review_round_5_landed_pair_leaves_the_restored_brief_out(self):
        # A capped or held end commits the dispatch brief back before it stamps: the brief is no landed line, and a
        # retried end, which finds the brief on HEAD already, reads the same.
        lr = load_mod("lr_s4_r5", B / "landingready.py")
        mail = "test" + "@" + "example.invalid"
        for outcome in ("cap", "held"):
            topic = "s4-r5-" + outcome
            wt, _ = self._wt(topic, {"src/p.py": "p\n" * 200}, brief="Task: Prepared\n" + "line\n" * 272,
                             subject="Seed: prepared")
            rel = f"docs/handoff/2026-12-19-{topic}.md"
            lr.prepare(wt, "origin/main", f"x: prepared\n\nBody.\n\nCo-Authored-By: Test <{mail}>\n",
                       brief=wt / rel, identity=("Test", mail))
            self.assertEqual(br.own_briefs(wt, "origin/main"), [])
            vf = self.root / (topic + ".txt")
            vf.write_text("src/p.py:1 — [S2] defect\nverdict: WRONG\nclass: A\nevidence: traced\nfix: change it\n")
            r = self._br(wt, topic, "round", "--verdicts", str(vf), "--fixed", "0", "--check", "green")
            self.assertEqual(r.returncode, 0, r.stderr)
            bad = self._br(wt, topic, "end", "--outcome", outcome, "--why", "x", BUILD_REVIEW_LOG=str(self.root))
            self.assertEqual(bad.returncode, 2, bad.stderr)
            r = self._br(wt, topic, "end", "--outcome", outcome, "--why", "x")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((wt / rel).is_file())
            self.assertEqual(br.own_briefs(wt, "origin/main"), [rel])
            d = self._rec(wt)
            self.assertEqual(d["rounds"][0]["size_pair"]["code"], 200)
            self.assertEqual(d["landed_pair"]["code"], 200, outcome)
            self.assertEqual(d["coverage"]["size_pair"]["code"], 200, outcome)
            self.assertEqual(d["coverage"]["split_band"], d["rounds"][0]["split_band"])
            # no receipt left (a recreated worktree), or one a refused preparation wrote: the brief is known by its name
            gd = Path(self._git(wt, "rev-parse", "--absolute-git-dir"))
            (gd / "claude/landing-ready.json").unlink()
            self.assertEqual(br.landed_size(str(wt), "origin/main")["code"], 200)
            # a held loop reopened with no new preparation: its round leaves the brief out as its end does; another
            # topic's handoff is a file of the branch, counted by both
            self._write(wt, "docs/handoff/2026-12-20-other.md", "o\n" * 90)
            self._git(wt, "add", "-A")
            self._git(wt, "commit", "-qm", "Docs: another brief")
            r = self._br(wt, topic + "-2", "round", "--found", "0", "--fixed", "0", "--check", "green")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = self._br(wt, topic + "-2", "end", "--outcome", "clean")
            self.assertEqual(r.returncode, 0, r.stderr)
            d = self._rec(wt)
            self.assertEqual([x["code"] for x in (d["rounds"][0]["size_pair"], d["landed_pair"],
                                                  d["coverage"]["size_pair"])], [290] * 3, outcome)

    def test_review_round_5_refused_preparation(self):
        # run-vendor passes a refused `prepare`'s own words to a held end: no review held it, and the brief it left on
        # HEAD is no landed line.
        wt, branch = self._wt("s4-r5-refused", {"src/p.py": "p\n" * 200}, brief="Task: x\n" + "line\n" * 272,
                              subject="Seed: prepared")
        rel = "docs/handoff/2026-12-19-s4-r5-refused.md"
        (self.root / "msg.txt").write_text("x: prepared\n")
        self._write(wt, "src/dirty.py", "d\n")
        r = self._br(wt, "s4-r5-ref", "prepare", "--base", "origin/main", "--message-file", str(self.root / "msg.txt"),
                     "--brief", str(wt / rel))
        self.assertNotEqual(r.returncode, 0, r.stdout)
        (wt / "src/dirty.py").unlink()
        r = self._br(wt, "s4-r5-ref", "end", "--outcome", "held", "--why", "build-review prepare: " + r.stderr.strip())
        self.assertEqual(r.returncode, 0, r.stderr)
        d = self._rec(wt)
        self.assertEqual(d["hold_cause"], "other", d["why"])
        self.assertEqual(d["landed_pair"]["code"], 200)

    def test_review_round_5_retried_clean_end_keeps_the_first_pair(self):
        # The first clean end wrote its trailer and then met a log it could not write: the retry reads its own clean.
        wt, branch = self._wt("s4-r5-retry", {"src/r.py": "r\n" * 30})
        for msg, body in (("r1", "round 1 found=1 fixed=1 left=0 check=green added=130 added_code=120 added_tests=10 "
                                 "pair_code=120 pair_tests=10 source=build session=older tip=abc"),
                          ("cap", "cap session=older source=build cap=1")):
            sha, why = br.append(str(wt), branch, msg, body)
            self.assertTrue(sha, why)
        r = self._br(wt, "s4-r5-fix", "round", "--found", "0", "--fixed", "0", "--check", "green")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self._br(wt, "s4-r5-fix", "end", "--outcome", "clean", BUILD_REVIEW_LOG=str(self.root))
        self.assertEqual(r.returncode, 2, r.stderr)
        r = self._br(wt, "s4-r5-fix", "end", "--outcome", "clean")
        self.assertEqual(r.returncode, 0, r.stderr)
        first = self._rec(wt)["first_review_pair"]
        self.assertEqual((first["code"], first["tests"]), (120, 10))

    def test_review_round_5_causes_and_an_older_core(self):
        # What stopped a hold, never a word inside a file's name or run-vendor's "no verdict on this tree".
        ok = [{"found": 0, "left": 0, "check": "green"}]
        for why, want in (
            ("pending CI: PENDING CI — the build's time cap ended inside its check: no verdict on this tree; the queue "
             "looks at CI again by itself", "check"),
            ("pending CI: PENDING CHECK — no verdict on this tree, and a vendor build runs no local line", "check"),
            ("check red: test_build_review.sh failed", "check"),
            ("held: waiting for CI", "check"),
            ("waiting for the owner", "ask"),
            ("held: origin/main does not merge cleanly into claude/x/y (modules/wharf-runs/bin/build-review)", "other"),
            ("held: origin/main does not merge cleanly into claude/x/y (modules/wharf-runs/bin/check)", "other"),
            ("the reviewer's finding in modules/wharf-runs/bin/check stands", "review"),
            ("failed: build-review end: the saved dispatch brief could not be committed", "other"),
            ("held: the check could not judge this tree; a person or a Claude build resolves it (FAILED merge of "
             "origin/main conflicted: a.py)", "other"),
            ("the prepared base kept moving; FAILED main moved; x; use /finish to rebase before CI", "other"),
            ("S1: list-merge does not merge cleanly over a deleted bullet; UNVERIFIABLE", "review"),
            ("modules/helm/tests/check.sh red", "check"),
            ("FAILED bash modules/helm/tests/check.sh (exit 1)", "check"),
            ("CI/check red on the tip", "check"),
            ("waiting for its check to go green", "check"),
            ("waiting for the Linux CI", "check"),
            ("open S1/S2 left unfixed", "review"),
            ("D3/D4 open", "ask"),
            ("the code is unreviewed at the tip", "review"),
            ("modules/wharf-runs/bin/ask D2 split cap reads wrong: UNVERIFIABLE S1", "review"),
            ("docs/x-2026-12-01.md D5's review reads wrong", "review"),
            ("bin/build-review would not load", "other"),
            ("a public publish unread (.helloworld/allowlist.txt did not read)", "unreadable"),
        ):
            self.assertEqual(br.build_hold_cause("held", why, ok), want, why)
        for why, want in (("a public publish unread (.helloworld/allowlist.txt did not read)", "unreadable"),
                          ("money unread (notes.txt: unparsed diff)", "unreadable"),
                          ("money in the diff (docs/cost.md: $10)", "dnd-money")):
            self.assertEqual(af.hold_cause(why), want, why)
        # a landing review held before its first round (its `landing-held` mark alone) is the same work's landing
        rnd = {"kind": "round", "source": "build", "pair_code": 120, "pair_tests": 10}
        held = {"kind": "landing-held", "source": "build", "review": br.LANDING}
        self.assertEqual(br.work_start([rnd, {"kind": "clean"}, held, rnd]), 0)
        self.assertEqual(br.work_start([rnd, {"kind": "clean"}, rnd]), 2)
        # an older core beside the module: the pairs read None, and `added` stays the plain total
        wt, _ = self._wt("s4-r5-core", {"src/c.py": "c\n" * 7, "tests/test_c.py": "t\n" * 5})
        for core in (types.SimpleNamespace(), None):
            stub = {"return_value": core} if core is not None else {"side_effect": ModuleNotFoundError("size_split")}
            with patch.object(br, "_size_split", **stub):
                self.assertEqual(br.code_added(wt, "origin/main"), 12)
                self.assertIsNone(br.code_added_split(wt, "origin/main"))
                self.assertIsNone(br.diff_size_pair(wt, "origin/main"))
                self.assertIsNone(br.size_pair_of(1, 2))
        # a stored unread first pair stands for both readers
        gd = Path(self._git(wt, "rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir(exist_ok=True)
        rec = {"branch": self._git(wt, "branch", "--show-current"), "first_review_pair": None,
               "rounds": [{"size_pair": br.size_pair_of(140, 0)}]}
        (gd / "build-review.json").write_text(json.dumps(rec))
        self.assertIsNone(af.first_review_pair_of(wt, branch=rec["branch"], fetch=False))
        self.assertIsNone(br.first_pair_of(rec))

    def test_landing_review_a_stamp_that_does_not_read_costs_no_record(self):
        # A name that is not UTF-8 under docs/handoff/ (put in the index: a Mac cannot hold it): whether it is the
        # branch's brief is unknown, so the size is None; the end, and the next session's round, are still recorded.
        wt, _ = self._wt("s4-lr-odd", {"src/o.py": "o\n" * 30})
        blob = self._git(wt, "rev-parse", "HEAD:src/o.py")
        for cmd in (["update-index", "--add", "--cacheinfo", b"100644," + blob.encode() + b",docs/handoff/n\xff.md"],
                    ["commit", "-qm", "work: an odd name"], ["update-index", "--skip-worktree", b"docs/handoff/n\xff.md"]):
            subprocess.run(["git", "-C", str(wt), *cmd], check=True, capture_output=True)
        tree = subprocess.run(["git", "-C", str(wt), "ls-tree", "-r", "-z", "--name-only", "HEAD"], check=True,
                              capture_output=True).stdout
        self.assertIn(b"docs/handoff/n\xff.md", tree.split(b"\0"))
        self.assertIsNone(br.landed_size(str(wt), "origin/main"))
        for session in ("s4-lr-odd-1", "s4-lr-odd-2"):   # the second replaces the first's record, logged `died`
            r = self._br(wt, session, "round", "--found", "0", "--fixed", "0", "--check", "green")
            self.assertEqual(r.returncode, 0, r.stderr)
        r = self._br(wt, "s4-lr-odd-2", "end", "--outcome", "held", "--why", "x")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = self._rec(wt)
        self.assertEqual((d["session"], d["outcome"], d["landed_pair"]), ("s4-lr-odd-2", "held", None))
        self.assertIsNone(d["coverage"]["size_pair"])
        self.assertIsNone(d["coverage"]["split_band"])

    def test_landing_review_causes(self):
        for why, want in (("the passkey pin could not be judged (board-keys did not read)", "unreadable"),
                          ("the passkey pin (regatta/board-keys): lands by a person's /finish only", "policy")):
            self.assertEqual(af.hold_cause(why), want, why)
        for line, gate, want in (
            ("⚠ step 1 — review: D4 asked of the skipper", "G1r", "ask"),
            ("⚠ step 1 — review: D1 and D2 asked of the skipper; none is live", "G1r", "ask"),
            ("⚠ step 1 — review: D1, D2, and D3 asked of the skipper", "G1r", "ask"),
            ("⚠ step 1 — review: the cap stands with D1 asked of the skipper", "G1r", "review"),
            ("⚠ step 11.2 — CI: deploy-suite failed on Linux", "G1", "check"),
            ("⚠ step 1 — PENDING: CI has not answered on the live PR", "G1", "check"),
            ("⚠ step 1 — redeploy pending: hook differs", "G1", "policy"),
        ):
            self.assertEqual(afr.stop_hold_cause("stopped", gate, None, [line]), want, line)
        for why, want in (("S1 UNVERIFIABLE: keel's D-item parser drops a line", "review"),
                          ("S1 UNVERIFIABLE: the relayed card is dropped", "review"),
                          ("D1: the S1 fix choice, held as an ask", "ask"),
                          ("waiting for the owner's D-item on review depth", "ask")):
            self.assertEqual(br.build_hold_cause("held", why, ()), want, why)

    def test_landing_review_a_steps_fix_round_after_its_clean_is_the_same_work(self):
        def rnd(code):
            return {"kind": "round", "source": "build", "session": "s%d" % code, "pair_code": code, "pair_tests": 0}

        def clean(steps, doc="docs/x-2026-12-01.md"):
            return dict({"kind": "clean", "source": "build"}, **({"steps": steps, "doc": doc} if steps else {}))
        for ts, now, want in (
            ([rnd(1), clean("S4"), rnd(2), clean("S4")], None, 0),
            ([rnd(1), clean("S4"), rnd(2), clean("S5")], None, 2),
            ([rnd(1), clean("S4"), rnd(2), clean("S5"), rnd(3), clean("S5")], None, 2),
            ([rnd(1), clean("S4"), rnd(2), clean("S4", "docs/y-2026-12-01.md")], None, 2),
            ([rnd(1), clean("S4"), rnd(2), clean(None)], None, 2),
            ([rnd(1), clean(None), rnd(2)], " steps=S4 doc=docs/x-2026-12-01.md", 2),
            ([rnd(1), clean("S4"), rnd(2)], " steps=S4 doc=docs/x-2026-12-01.md", 0),
            ([rnd(1), clean("S4"), rnd(2)], " steps=S5 doc=docs/x-2026-12-01.md", 2),
            ([rnd(1), clean("S4"), rnd(2)], "", 2),
            ([rnd(1), {"kind": "land", "steps": "S4"}, rnd(2)], " steps=S4", 2),
        ):
            # NOW is the current brief's steps for a round about to be recorded; None, a later reader's (a landing)
            self.assertEqual(br.work_start(ts, "finish" if now is None else "build", lambda now=now: now), want, (ts, now))
        said = "steps=S4 doc=docs/x-2026-12-01.md"
        self.assertTrue(br.carries_first({"outcome": "clean", "steps": said}, lambda: " " + said))
        self.assertFalse(br.carries_first({"outcome": "clean", "steps": said}, lambda: " steps=S5"))
        self.assertFalse(br.carries_first({"outcome": "clean", "steps": said}, lambda: ""))
        self.assertFalse(br.carries_first({"outcome": "clean", "steps": said, "landed": {"by": "x"}}, lambda: said))
        # through the CLI: S4's loop ends clean, its fix round keeps the first pair, S5's loop starts its own
        topic = "s4-lr-steps"
        doc = "docs/x-2026-12-01.md"
        brief = f"docs/handoff/2026-12-19-{topic}.md"
        wt, _ = self._wt(topic, {doc: "# x\n", "src/f.py": "f\n" * 40},
                         brief=f"Task: build S4 of {doc}\nSteps: S4 of {doc}\n")
        got = []
        for k, step in enumerate(("S4", "S4", "S5")):
            self._write(wt, "src/more%d.py" % k, "m\n" * 100)
            self._write(wt, brief, f"Task: build {step} of {doc}\nSteps: {step} of {doc}\n")
            self._git(wt, "add", "-A")
            self._git(wt, "commit", "-qm", "work: %d" % k)
            sess = "s4-lr-steps-%d" % k
            r = self._br(wt, sess, "round", "--found", "0", "--fixed", "0", "--check", "green")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = self._br(wt, sess, "end", "--outcome", "clean")
            self.assertEqual(r.returncode, 0, r.stderr)
            d = self._rec(wt)
            self.assertIn("steps=" + step, d["steps"])
            got.append((d["first_review_pair"]["code"], d["rounds"][0]["size_pair"]["code"]))
        self.assertEqual(got[1][0], got[0][1], got)
        self.assertEqual(got[2][0], got[2][1], got)
        self.assertGreater(got[1][1], got[0][1])

    def test_landing_review_the_landing_stamp_never_walks_the_full_lane(self):
        wt, branch = self._wt("s4-lr-cheap", {"docs/n.md": "n\n" * 9})
        t = types.SimpleNamespace(path=str(wt), primary=str(self.repo), branch=branch, main="main", tip=None)
        seen = []
        lander = afr._lander()
        real = lander.diff_size_stamp

        def spy(*a, **kw):
            seen.append(kw.get("cheap"))
            return real(*a, **kw)
        base = self._git(wt, "rev-parse", "origin/main")
        lander.diff_size_stamp = spy   # a module of its own: each _lander() call loads one
        with patch.object(afr, "_lander", return_value=lander), patch.object(afr, "_merge_base_of", return_value=base):
            out = afr.landing_size_stamps(t)
        self.assertEqual(seen, [True])
        self.assertEqual((out["size_pair"]["code"], out["band"]), (9, "docs"))

    def test_landing_review_2_a_step_keeps_its_first_round_through_every_end(self):
        doc = "docs/x-2026-12-01.md"

        def rnd(code, steps=None, source="build"):
            t = {"kind": "round", "source": source, "session": "s", "pair_code": code, "pair_tests": 0}
            return dict(t, steps=steps, doc=doc) if steps else t

        def end(kind, steps=None, **kw):
            return dict({"kind": kind}, **({"steps": steps, "doc": doc} if steps else {}), **kw)
        s4, park = end("clean", "S4", source="build"), end("land", "S4", by="park")
        fin, fc = rnd(0, source="finish"), end("clean", source="finish")
        now4, now5 = " steps=S4 doc=" + doc, " steps=S5 doc=" + doc
        for name, ts, now, want in (
            # NOW: the current brief's steps for a build round about to be recorded; None, a landing's reading, which
            # passes none
            ("a landing's clean between", [rnd(1), s4, fin, fc, rnd(2), s4], None, 0),
            ("the same, still open", [rnd(1), s4, fin, fc], now4, 0),
            ("the same, the next step's", [rnd(1), s4, fin, fc, rnd(2), end("clean", "S5", source="build")], None, 4),
            ("the same, the next step's, open", [rnd(1), s4, fin, fc], now5, 4),
            ("a capped fix round, landed", [rnd(1), s4, rnd(2, "S4"), {"kind": "cap"}, fin], None, 0),
            ("a capped next step, landed", [rnd(1), s4, rnd(2, "S5"), {"kind": "cap"}, fin], None, 2),
            ("a fix round, then a landing's clean", [rnd(1), s4, rnd(2, "S4"), fin, fc], None, 0),
            ("a fix round, then an owner's land", [rnd(1), s4, rnd(2, "S4"), end("land")], None, 0),
            ("an older fix round, then a split", [rnd(1), s4, rnd(2), {"kind": "split", "from": "S4", "doc": doc}], None, 0),
            ("an older next step, then a split", [rnd(1), s4, rnd(2), {"kind": "split", "from": "S5", "doc": doc}], None, 2),
            ("an older fix round over a landing's clean", [rnd(1), s4, rnd(2), fin, fc, rnd(3), s4], None, 0),
            ("a cap park's land", [rnd(1), {"kind": "cap"}, park, rnd(2), s4], None, 0),
            ("a cap park's land, the next step", [rnd(1), park, rnd(2, "S5"), s4], None, 2),
            ("an owner's land", [rnd(1, "S4"), end("land"), rnd(2, "S4")], None, 2),
            ("a capped loop landed, then its step again", [rnd(1, "S4"), {"kind": "cap"}, fin, fc, rnd(2, "S4")], None, 0),
        ):
            self.assertEqual(br.work_start(ts, "build" if now else "finish", lambda now=now: now), want, name)
        said = now4.strip()
        parked = {"outcome": "cap", "landed": 5, "parked": {"road": "land"}, "steps": said}
        self.assertTrue(br.carries_first(parked, lambda: now4))
        self.assertFalse(br.carries_first(parked, lambda: now5))
        self.assertFalse(br.carries_first(dict(parked, parked={"road": "fix"}), lambda: now4))
        # through the CLI: S4 clean, its fix round held, then the landing: both records and the lander read round 1
        topic = "s4-lr2-first"
        brief = f"Task: build S4 of {doc}\nSteps: S4 of {doc}\n"
        wt, branch = self._wt(topic, {doc: "# x\n", "src/f.py": "f\n" * 40}, brief=brief)
        for k, (outcome, why) in enumerate((("clean", ""), ("held", "D1 open"))):
            self._write(wt, "src/more%d.py" % k, "m\n" * 100)
            self._git(wt, "add", "-A")
            self._git(wt, "commit", "-qm", "work: %d" % k)
            r = self._br(wt, "s4-lr2-%d" % k, "round", "--found", "0", "--fixed", "0", "--check", "green")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = self._br(wt, "s4-lr2-%d" % k, "end", "--outcome", outcome, *(["--why", why] if why else []))
            self.assertEqual(r.returncode, 0, r.stderr)
            if not k:
                first = self._rec(wt)["rounds"][0]["size_pair"]["code"]
        d = self._rec(wt)
        self.assertGreater(d["rounds"][0]["size_pair"]["code"], first)
        self.assertEqual(d["first_review_pair"]["code"], first)
        self.assertEqual(af.first_review_pair_of(str(wt), branch, fetch=False)["code"], first)
        rounds = [t for t in br.trailers(str(wt), br.REF_PREFIX + branch) if t["kind"] == "round"]
        self.assertEqual([(t["steps"], t["doc"]) for t in rounds], [("S4", doc)] * 2)

    def test_landing_review_2_a_red_check_said_first_is_the_cause(self):
        for why, want in (
            ("the required macOS check cannot reach GitHub over TLS, red again after its one rerun; every confirmed "
             "finding is fixed", "check"),
            ("the required macOS check is red on its runner host (no disk); the 5 fixes still owe a review round", "check"),
            ("the PR check job is red four times on the runners alone (timeouts); round 2 fixes have had no narrow "
             "review", "check"),
            ("the review of the check runner is red on two findings", "review"),
            ("the reviewer's check finding is red", "review"),
        ):
            self.assertEqual(br.build_hold_cause("held", why, [{"check": "red", "left": 0}]), want, why)

    def test_landing_review_2_a_docs_diff_sizes_beside_an_odd_name(self):
        # main tracks a name that is not UTF-8 (put in the index: a Mac cannot hold it)
        wt, _ = self._wt("s4-lr2-odd", {"docs/n.md": "n\n" * 20})
        self._git(wt, "checkout", "-q", "--detach", "origin/main")
        blob = self._git(wt, "rev-parse", "HEAD:src/app.py")
        subprocess.run(["git", "-C", str(wt), "update-index", "--add", "--cacheinfo",
                        b"100644," + blob.encode() + b",src/caf\xe9.py"], check=True, capture_output=True)
        self._git(wt, "commit", "-qm", "main: an odd name")
        base = self._git(wt, "rev-parse", "HEAD")
        tree = subprocess.run(["git", "-C", str(wt), "ls-tree", "-r", "-z", "--name-only", base], check=True,
                              capture_output=True).stdout
        self.assertIn(b"src/caf\xe9.py", tree.split(b"\0"))
        self._write(wt, "docs/n.md", "n\n" * 20)
        self._git(wt, "add", "docs/n.md")
        self._git(wt, "commit", "-qm", "Docs: a note")
        got = af.diff_size_stamp(str(wt), base, "HEAD", cheap=True)
        self.assertEqual((got["size_pair"]["code"], got["band"], got["split_band"]), (20, "docs", "docs"))
        with patch.object(af, "_docs_lane_fallback", side_effect=ValueError("unread")):
            with self.assertRaises(ValueError):
                af.diff_size_stamp(str(wt), base, "HEAD", cheap=True)

    def test_landing_review_2_a_chained_step_reads_its_own_estimate(self):
        topic = "s4-lr2-chain"
        rel = f"docs/handoff/2026-12-19-{topic}.md"
        wt, branch = self._wt(topic, {"src/a.py": "a\n"}, brief="Task: 1\nEstimate: code=100 tests=200\n", subject="Seed: one")
        mb = self._git(wt, "merge-base", "origin/main", "HEAD")

        def seed(subject, code, at):
            self._write(wt, rel, "Task: x\nEstimate: code=%d tests=900\n" % code)
            self._git(wt, "add", "-A")
            with patch.dict(os.environ, {"GIT_AUTHOR_DATE": "@%d +0000" % at}):
                self._git(wt, "commit", "-qm", subject)

        def both():
            return [p["code"] for p in (af.planned_pair_of(wt, mb, "HEAD", branch), br.planned_pair_of(wt, branch))]
        now = int(time.time())
        self.assertEqual(both(), [100, 100])
        for subject, code in ((f"Seed: the next stage of {topic} (pickup next)", 400),
                              (f"Brief: the next step of {topic} (pickup brief)", 500)):
            seed(subject, code, now)   # the same path rewritten: no new file
            self.assertEqual(both(), [code, code], subject)
        # a brief written again after the step's first review round never replaces the estimate, a rebase in between or not
        sha, why = br.append(str(wt), branch, "r1", "round 1 found=0 fixed=0 left=0 check=green source=build session=o tip=abc")
        self.assertTrue(sha, why)
        seed("Seed: again", 700, now + 3600)
        self.assertEqual(both(), [500, 500])
        self._git(wt, "commit", "-q", "--amend", "--no-edit")
        self.assertEqual(both(), [500, 500])

    def test_landing_review_2_a_round_reads_each_lane_once(self):
        wt, branch = self._wt("s4-lr2-lane", {"src/l.py": "l\n" * 30})
        real, seen = br.review_lane, []

        def spy(w, head=None, full=False, base=None):
            if full:   # the short reading (the docs lane's build_loop alone) walks no tree
                seen.append(head)
            return real(w, head, full, base)
        planner = br.gate_module()
        walks = []
        lane = planner.lane

        def count(repo, base, head="HEAD", full=False):
            if full:
                walks.append(head)
            return lane(repo, base, head, full=full)
        tip = self._git(wt, "rev-parse", "HEAD")
        for reviewed, reads in ((None, [None]), (tip, [tip])):
            seen.clear()
            walks.clear()
            argv = ["round", str(wt), "--found", "0", "--fixed", "0", "--check", "green"]
            env = {"CLAUDE_CODE_SESSION_ID": "s4-lr2-lane-%s" % bool(reviewed)}
            with patch.object(br, "review_lane", spy), patch.object(planner, "lane", count), \
                    patch.object(br, "gate_module", return_value=planner), \
                    patch.object(br, "build_reviewed_head", return_value=reviewed), \
                    patch.object(br, "round_reviewed_head", return_value=reviewed), patch.dict(os.environ, env):
                self.assertEqual(br.main(argv), 0)
            self.assertEqual(seen, reads)
            self.assertLessEqual(len(walks), 2, walks)   # that one, and the planner's own stamp
            got = self._rec(wt)["rounds"][-1]
            self.assertEqual((got["size_pair"]["code"], got["split_cap"]), (30, 1), got)

    def _brief_at(self, wt, subject, code, at, body="Task: x\n"):
        """Commit the topic's brief under SUBJECT, authored at AT; CODE None writes no Estimate."""
        topic = self._git(wt, "branch", "--show-current").rsplit("2026-12-19-", 1)[-1]
        est = "" if code is None else "Estimate: code=%d tests=9\n" % code
        self._write(wt, f"docs/handoff/2026-12-19-{topic}.md", "%s%sat: %d\n" % (body, est, at))
        self._git(wt, "add", "-A")
        with patch.dict(os.environ, {"GIT_AUTHOR_DATE": "@%d +0000" % at}):
            self._git(wt, "commit", "-qm", subject)

    def _ref_at(self, wt, branch, at, trailer, push=True):
        """One trailer on the round ref, recorded at AT."""
        if trailer.startswith("round"):
            trailer += " found=0 fixed=0 left=0 check=green source=build session=o tip=abc"
        with patch.dict(os.environ, {"GIT_AUTHOR_DATE": "@%d +0000" % at, "GIT_COMMITTER_DATE": "@%d +0000" % at}):
            sha, why = br.append(str(wt), branch, "x", trailer, push=push)
        self.assertTrue(sha, why)
        return sha

    def _planned(self, wt, branch):
        mb = self._git(wt, "merge-base", "origin/main", "HEAD")
        return [p and p["code"] for p in (af.planned_pair_of(str(wt), mb, "HEAD", branch),
                                          br.planned_pair_of(str(wt), branch))]

    def test_landing_fix_round_a_fresh_clone_dates_the_first_round_after_its_fetch(self):
        now = int(time.time())
        for topic, again in (("s4-fr-clone", 700), ("s4-fr-clone-bare", None)):
            wt, branch = self._wt(topic, {"src/a.py": "a\n" * 41})
            self._brief_at(wt, "Seed: one", 100, now - 9000)
            self._ref_at(wt, branch, now - 7200, "round 1 pair_code=41 pair_tests=0")
            self._brief_at(wt, "Seed: again", again, now - 3600)
            self._git(wt, "push", "-q", "origin", "HEAD:refs/heads/" + branch)
            clone = self.root / ("clone-" + topic)
            self._git(self.root, "clone", "-q", "-b", branch, str(self.origin), str(clone))
            t = types.SimpleNamespace(path=str(clone), primary=str(clone), branch=branch, tip=None, repo="shop")
            for turn in ("first", "second"):
                got = afr.landing_size_stamps(t)
                self.assertEqual((got["planned_pair"]["code"], got["first_review_pair"]["code"]), (100, 41), (topic, turn))

    def test_landing_fix_round_an_end_with_no_round_reads_its_own_steps_estimate(self):
        doc, now = "docs/x-2026-12-01.md", int(time.time())
        for topic, step, code, want in (("s4-fr-next", "S5", 400, 400), ("s4-fr-bare", "S5", None, None),
                                        ("s4-fr-twin", "S4", 700, 100)):
            brief = "Task: build %%s of %s\nSteps: %%s of %s\n" % (doc, doc)
            wt, branch = self._wt(topic, {doc: "# x\n", "src/e.py": "e\n" * 30})
            self._brief_at(wt, "Seed: one", 100, now - 9000, brief % ("S4", "S4"))
            r = self._br(wt, topic + "-1", "round", "--found", "0", "--fixed", "0", "--check", "green")
            self.assertEqual(r.returncode, 0, r.stderr)
            r = self._br(wt, topic + "-1", "end", "--outcome", "clean")
            self.assertEqual(r.returncode, 0, r.stderr)
            self._brief_at(wt, "Seed: the next stage of x (pickup next)", code, now + 3600, brief % (step, step))
            r = self._br(wt, topic + "-2", "end", "--outcome", "held", "--why", "D1 open")
            self.assertEqual(r.returncode, 0, r.stderr)
            d = self._rec(wt)
            self.assertEqual((d["session"], d["rounds"]), (topic + "-2", []))
            self.assertEqual(d["planned_pair"] and d["planned_pair"]["code"], want, topic)

    def test_landing_fix_round_a_replayed_round_keeps_its_time(self):
        now = int(time.time())
        wt, branch = self._wt("s4-fr-replay", {"src/r.py": "r\n"})
        ref = br.REF_PREFIX + branch
        self._brief_at(wt, "Seed: one", 100, now - 9000)
        self._ref_at(wt, branch, now - 8000, "dispatched session=other")   # origin's, which this host never saw
        self._git(wt, "update-ref", "-d", ref)
        old = self._ref_at(wt, branch, now - 7200, "round 1 pair_code=41 pair_tests=0", push=False)
        self._brief_at(wt, "Seed: again", 700, now - 3600)
        self.assertEqual(self._planned(wt, branch), [100, 100])
        br._SYNCED.clear()
        tip, why = br.sync_ref(str(wt), branch)
        self.assertIsNone(why)
        self.assertNotEqual(tip, old)
        self.assertEqual([t["kind"] for t in br.trailers(str(wt), tip)], ["dispatched", "round"])
        self.assertEqual(self._git(wt, "show", "-s", "--format=%at %ct", tip), "%d %d" % (now - 7200, now - 7200))
        self.assertEqual(self._planned(wt, branch), [100, 100])

    def test_landing_fix_round_a_check_denied_or_after_an_ask_is_no_check_hold(self):
        for why, want in (
            ("no check is red; the S1 in autofinish is UNVERIFIABLE", "review"),
            ("no required check failed; 2 findings left", "review"),
            ("the checks passed and nothing failed; an S1 is left open", "review"),
            ("the checks never failed; two findings stand", "review"),
            ("D1 open while check red", "ask"),
            ("D2 on the check that cannot run on Linux", "ask"),
            ("D3 the check cannot reach GitHub: which road", "ask"),
            ("mode ask and check failed", "ask"),
            ("the required checks were still failed; an S1 is left open", "check"),
            ("none of the checks failed; an S1 is open", "review"),
            ("neither check failed; an S1 is left open", "review"),
            ("review clean at the bar in round 3; the required check-linux is red on two shard timeouts", "check"),
            ("round 2 fixed its two real findings; the PR check gave no CI verdict in 120 min", "check"),
            ("CI gave no verdict on the fix tip within 120 min; the narrow round waits on a green check", "check"),
            ("CI check owed: the runner fails every job; all round 1 findings fixed", "check"),
            ("UNVERIFIABLE S1 left: common.py:3520; the check line was red at load", "review"),
            ("the review left 2 findings; the check is green", "review"),
            ("waiting for a macOS runner", "other"),
            ("waiting for origin to answer", "other"),
            ("waiting for the start lock", "other"),
            ("waiting for the owner's decision", "ask"),
            ("waiting for an answer on D3", "ask"),
        ):
            self.assertEqual(br.build_hold_cause("held", why, [{"check": "green", "left": 0}]), want, why)

    def test_landing_stamps_touch_the_start_lock_their_caller_holds(self):
        # bury and the yard stamp under the start lock: slow reads never leave it old enough for another start to take
        wt, branch = self._wt("s4-lock-touch", {"src/l.py": "l\n"})
        lock = T / "s4-lock-touch.lock"
        lock.write_text("")
        os.utime(lock, (1, 1))
        t = types.SimpleNamespace(path=str(wt), primary=str(wt), branch=branch, tip="HEAD", held=str(lock))
        afr.landing_size_stamps(t)
        self.assertGreater(lock.stat().st_mtime, time.time() - 60)

    def test_landing_fix_round_a_hand_written_brief_starts_a_chained_step(self):
        now = int(time.time())
        for k, (subject, code) in enumerate((("Docs: S5's brief", 400), ("Brief: q10 S5, the store", 400),
                                             ("Docs: S5's brief", None))):
            wt, branch = self._wt("s4-fr-hand%d" % k, {"src/h.py": "h\n"})
            self._brief_at(wt, "Seed: one", 100, now - 9000)
            self._ref_at(wt, branch, now - 8000, "round 1 pair_code=41 pair_tests=0")
            self._brief_at(wt, "Handoff: a fix round", 150, now - 7600)
            self.assertEqual(self._planned(wt, branch), [100, 100])   # no step has ended: a seed's subject alone
            self._ref_at(wt, branch, now - 7200, "clean source=build session=o")
            self._brief_at(wt, subject, code, now - 7000)
            self._ref_at(wt, branch, now - 6000, "round 1 pair_code=300 pair_tests=0")
            self._brief_at(wt, "Seed: again", 700, now - 5000)
            self.assertEqual(self._planned(wt, branch), [code, code], subject)
        # only an earlier step's briefs in the log: unknown; none at all (this step's preparation dropped them): not found
        base = self._git(wt, "merge-base", "origin/main", "HEAD")
        for mod in (br, af):
            rule = br.re.compile(r"docs/handoff/.*\.md")
            for ref, want in (("HEAD", (True, None)), (base, (False, None))):
                self.assertEqual(mod._brief_in_ref(str(wt), base, ref, rule, seed_only=True, until=now, after=now), want)

    def test_landing_fix_round_a_hand_over_without_an_estimate_keeps_the_steps(self):
        now = int(time.time())
        for k, subject in enumerate(("Seed: the next stage of x (pickup next)", "Brief: the next step of x (pickup brief)")):
            wt, branch = self._wt("s4-fr-over%d" % k, {"src/o.py": "o\n"})
            self._brief_at(wt, "Seed: one", 100, now - 9000)
            self._brief_at(wt, subject, None, now - 8000)
            self.assertEqual(self._planned(wt, branch), [100, 100], subject)
            self._ref_at(wt, branch, now - 7200, "round 1 pair_code=41 pair_tests=0")
            self.assertEqual(self._planned(wt, branch), [100, 100], subject)
            # the next step's, past a build end, stays unknown; a landing's own clean is no build end
            self._ref_at(wt, branch, now - 7000, "clean source=build session=o")
            self._brief_at(wt, subject, None, now - 6800)
            self._ref_at(wt, branch, now - 6700, "clean source=finish session=f")
            self._ref_at(wt, branch, now - 6000, "round 1 pair_code=300 pair_tests=0")
            self.assertEqual(self._planned(wt, branch), [None, None], subject)
            self._brief_at(wt, subject, 400, now - 6750)
            self.assertEqual(self._planned(wt, branch), [400, 400], subject)

    def test_landing_fix_round_the_starts_stamp_is_read_again_once_the_ref_is_here(self):
        now = int(time.time())
        for topic, code, want in (("s4-fr-pre", None, None), ("s4-fr-pre-own", 400, 400)):
            wt, branch = self._wt(topic, {"src/a.py": "a\n" * 41})
            self._brief_at(wt, "Seed: one", 100, now - 9000)
            self._ref_at(wt, branch, now - 8000, "round 1 pair_code=41 pair_tests=0")
            self._ref_at(wt, branch, now - 7200, "clean source=build session=o")
            self._brief_at(wt, "Seed: the next stage of x (pickup next)", code, now - 7000)
            self._ref_at(wt, branch, now - 6000, "round 1 pair_code=90 pair_tests=0")
            self._git(wt, "push", "-q", "origin", "HEAD:refs/heads/" + branch)
            clone = self.root / ("clone-" + topic)
            self._git(self.root, "clone", "-q", "-b", branch, str(self.origin), str(clone))
            tip = self._git(clone, "rev-parse", "HEAD")
            t = types.SimpleNamespace(path=str(clone), primary=str(clone), branch=branch, tip=tip, repo="shop")
            pre = {"mb": self._git(clone, "merge-base", "origin/main", "HEAD"), "tip": tip,
                   "stamps": {"planned_pair": br.size_pair_of(100, 9)}}   # as read with no ref in this clone
            got = afr.landing_size_stamps(t, pre=pre)["planned_pair"]
            self.assertEqual(got and got["code"], want, topic)
            # the worktree gone: the start's word is all there is
            gone = types.SimpleNamespace(**dict(vars(t), path=str(self.root / "gone")))
            got = afr.landing_size_stamps(gone, pre=pre)["planned_pair"]
            self.assertEqual(got["code"], want or 100, topic)

    def test_landing_fix_round_a_brief_restored_in_its_ends_second_is_the_ended_steps(self):
        now = int(time.time())
        wt, branch = self._wt("s4-fr-tie", {"src/t.py": "t\n"})
        self._brief_at(wt, "Seed: one", 100, now - 9000)
        self._ref_at(wt, branch, now - 8000, "round 1 pair_code=41 pair_tests=0")
        self._brief_at(wt, "Docs: restore the dispatch brief for a stopped build", 100, now - 7200)
        self._ref_at(wt, branch, now - 7200, "clean source=build session=o")
        self._brief_at(wt, "Seed: the next stage of x (pickup next)", None, now - 7000)
        self._ref_at(wt, branch, now - 6000, "round 1 pair_code=300 pair_tests=0")
        self.assertEqual(self._planned(wt, branch), [None, None])

    def test_landing_fix_round_the_estimate_header_reads_as_review_gates(self):
        gate = br.gate_module()
        for text, want in (
            ("```\nEstimate: code=100 tests=200\n```\nEstimate: code=40 tests=60\n", (40, 60)),
            ("    Estimate: code=100 tests=200\nEstimate: code=40 tests=60\n", (40, 60)),
            ("Estimate: code=50, tests=128\n", (50, 128)),
            ("Estimate: code=1 tests=2\nEstimate: code=3 tests=4\n", None),
            ("Task: x\n", None), (None, None),
        ):
            self.assertEqual(gate._parse_estimate_header(text or "")[0], want, text)
            for mod in (br, af):
                got = mod._estimate_from_text(text)
                self.assertEqual(got and (got["code"], got["tests"]), want, text)

    def test_landing_fix_round_an_unread_added_count_is_said(self):
        wt, _ = self._wt("s4-fr-slow", {"src/s.py": "s\n" * 12})
        self.assertEqual(br.code_added(str(wt), "origin/main"), 12)
        real, err = subprocess.run, io.StringIO()

        def slow(cmd, *a, **kw):
            if "--numstat" in cmd:
                raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
            return real(cmd, *a, **kw)
        with patch.object(br.subprocess, "run", slow), redirect_stderr(err):
            self.assertIsNone(br.code_added(str(wt), "origin/main"))
        self.assertIn("added lines were not read", err.getvalue())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(WorkSizingS4)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)
