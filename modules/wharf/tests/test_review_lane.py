"""Small-lane integration: real git trees, planner and round recorder; no vendors."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
planner = importlib.machinery.SourceFileLoader("lane_gate", str(MODULE / "bin/review-gate")).load_module()
from path_classes import JUDGES


def load_br(name):
    """build-review in process, through exec_module (load_module goes with Python 3.15)."""
    loader = importlib.machinery.SourceFileLoader(name, str(MODULE.parent / "wharf-runs/bin/build-review"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


class LaneTests(unittest.TestCase):
    def setUp(self):
        # Run alone, never read the real week (a tight one would start a real `account pick`).
        week = patch.object(planner, "week", return_value=None)
        week.start()
        self.addCleanup(week.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.scratch = Path(tmp.name)
        self.repo = self.scratch / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "t@t")
        self.write("old.py", "old\n" * 300)
        self.commit()
        self.git("checkout", "-qb", "claude/test/small")

    def git(self, *args):
        r = subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def write(self, name, text):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")

    def road(self):
        return planner.lane(str(self.repo), "main")

    def base(self, cfg, files=()):
        self.git("checkout", "-q", "main")
        self.write(".claude/workflow.json", json.dumps(cfg))
        for name, text in files:
            self.write(name, text)
        self.commit()
        self.git("checkout", "-qB", "claude/test/small", "main")

    def test_boundaries_and_deletions(self):
        self.git("rm", "-q", "old.py")
        self.write("f.py", "x = 1\n" * 140)
        self.write("tests/test_f.py", "x = 1\n" * 390)
        self.commit()
        self.assertEqual((self.road()["name"], self.road()["round_cap"]), ("small", 1))
        p = planner.plan(str(self.repo), "main")
        self.assertIsNotNone(p["reviewer"]["agent"])
        self.assertIsNone(p["code_review"]["agent"])
        # A principal build keeps the top tier, both reviews, and the lane's one-round cap.
        p = planner.plan(str(self.repo), "main", principal=True)
        self.assertIsNotNone(p["code_review"]["agent"])
        self.assertEqual(p["code_review"]["level"], "xhigh")
        self.assertEqual(p["reviewer"]["effort"], "xhigh")
        self.assertEqual(p["lane"]["round_cap"], 1)
        self.write("f.py", "x = 1\n" * 150)
        self.write("tests/test_f.py", "x = 1\n")
        self.commit()
        self.assertEqual((self.road()["name"], self.road()["round_cap"]), ("full", None))
        self.assertEqual(self.br("cap").stdout.strip(), "5")
        self.write("f.py", "x = 1\n" * 10)
        self.write("tests/test_f.py", "x = 1\n" * 400)
        self.commit()
        self.assertEqual((self.road()["name"], self.road()["round_cap"]), ("full", None))
        self.write("f.py", "x = 1\n" * 140)
        self.write("tests/test_f.py", "x = 1\n" * 10)
        self.write("docs/tests-guide.md", "note\n" * 11)
        self.commit()
        self.assertEqual((self.road()["name"], self.road()["round_cap"]), ("full", None))

    def test_docs_skip_only_the_build_loop(self):
        self.write("docs/record.md", "some prose\n" * 150)
        self.commit()
        self.assertFalse(self.road()["build_loop"])
        p = planner.plan(str(self.repo), "main", phase="build")
        self.assertIsNone(p["reviewer"]["agent"])
        self.assertIsNone(p["code_review"]["agent"])
        p = planner.plan(str(self.repo), "main", phase="finish")
        self.assertIsNotNone(p["reviewer"]["agent"])
        self.assertFalse(json.loads(self.br("lane").stdout)["build_loop"])
        self.assertFalse((self.repo / ".git/claude/build-review.json").exists())
        self.write("docs/record.md", "some prose\n")
        self.commit()
        p = planner.plan(str(self.repo), "main", phase="finish")
        self.assertIsNotNone(p["reviewer"]["agent"])
        self.assertIsNone(p["code_review"]["agent"])
        self.write("skills/task.md", "behaviour\n")
        self.commit()
        self.assertTrue(self.road()["build_loop"])

    def test_small_lane_keeps_the_other_review_when_preferred_row_is_off(self):
        self.write("f.py", "x = 1\n")
        self.commit()
        with patch.object(planner, "review_provider", side_effect=(None, "claude")):
            p = planner.plan(str(self.repo), "main")
        self.assertIsNone(p["reviewer"]["agent"])
        self.assertIsNotNone(p["code_review"]["agent"])

    def test_a_tool_a_judge_runs_by_its_own_folder_or_by_parts_is_a_judge(self):
        files = [(p, "") for p in JUDGES]
        check = JUDGES.index("modules/wharf-runs/bin/check")
        files[check] = (JUDGES[check], 'python3 "$(cd "$(dirname "$0")" && pwd)/check_scope.py" "$wt"\n'
                                       'python3 "$(dirname "$0")/check_ci.py"\n')
        pr = JUDGES.index("modules/wharf/libexec/pr")
        files[pr] = (JUDGES[pr], 'T = os.path.join("modules", "wharf-runs", "bin", "check_other.py")\n')
        files += [("modules/wharf-runs/bin/check_scope.py", ""), ("modules/wharf-runs/bin/check_ci.py", ""),
                  ("modules/wharf-runs/bin/check_other.py", ""), ("modules/regatta/hooks/live.py", "")]
        self.base({"autofinish_exclude": ["modules/"]}, files)
        self.write("modules/regatta/hooks/live.py", "# class 3 changed\n")
        self.commit()
        self.assertEqual(self.road()["name"], "small")
        self.git("reset", "-q", "--hard", "HEAD~1")
        for name in ("check_scope.py", "check_ci.py", "check_other.py"):
            self.write("modules/wharf-runs/bin/" + name, "# changed %s\n" % name)
            self.commit()
            self.assertEqual(self.road()["name"], "full", name)
            self.git("reset", "-q", "--hard", "HEAD~1")

    def test_a_tool_beside_another_paths_folder_is_a_judge(self):
        # pr runs `lm.parent / "todo-md"` and hosts `Path(__file__).resolve().parent / "reef"`: both judges' tools,
        # code on the list, so the walk must reach them (S6's landing review, C1)
        files = [(p, "") for p in JUDGES]
        pr = JUDGES.index("modules/wharf/libexec/pr")
        files[pr] = (JUDGES[pr], 'lm = Path(__file__).resolve().parent.parent / "bin" / "list-merge"\n'
                                 'todo_md = lm.parent / "todo-md"\n')
        files += [("modules/wharf/bin/list-merge", ""), ("modules/wharf/bin/todo-md", ""),
                  ("modules/regatta/hooks/live.py", "")]
        self.base({"autofinish_exclude": ["modules/"]}, files)
        self.write("modules/wharf/bin/todo-md", "# changed\n")
        self.commit()
        self.assertEqual((self.road()["name"], self.road()["judge"]), ("full", "modules/wharf/bin/todo-md"))

    def test_the_launchers_own_repo_keeps_its_gates_on_the_full_review(self):
        # bin/autofinish lands the overlay by GATES its workflow.json does not repeat (S6's landing review, R1)
        self.base({"autofinish_exclude": ["settings/"]}, [("bootstrap.sh", "x\n"), ("tool.py", "x = 1\n"),
                                                          ("templates/code/git-hooks/pre-push", "x\n")])
        with patch.dict(os.environ, {"AUTOFINISH_LAUNCHER": self.repo.name}):
            for path in ("bootstrap.sh", "templates/code/git-hooks/pre-push"):
                self.git("checkout", "-qB", "claude/test/small", "main")
                self.write(path, "y\n")
                self.commit()
                self.assertEqual((self.road()["name"], self.road()["judge"]), ("full", path))
            self.git("checkout", "-qB", "claude/test/small", "main")
            self.write("tool.py", "x = 2\n")
            self.commit()
            self.assertEqual(self.road()["name"], "small")
        with patch.dict(os.environ, {"AUTOFINISH_LAUNCHER": "another-repo"}):
            self.git("checkout", "-qB", "claude/test/small", "main")
            self.write("bootstrap.sh", "y\n")
            self.commit()
            self.assertEqual(self.road()["name"], "small")   # another repo's bootstrap.sh is no gate

    def test_older_core_keeps_launcher_gates_and_both_top_tier_reviews(self):
        self.base({}, [("bin/autofinish", "old\n")])
        self.write("bin/autofinish", "new\n")
        self.commit()
        source = self.scratch / "claude-host.c"
        source.write_text('/* projects/comment-only/bin/dispatch */\n'
                          'static const char *p = "%s/projects/repo/bin/%s";\n')
        old = SimpleNamespace(**{k: v for k, v in vars(planner.common).items()
                                 if k not in ("launcher_repo", "launcher_bin")})
        tool = old.tool
        old.tool = lambda name: source if name == "claude-host.c" else tool(name)
        env = {"AUTOFINISH_LAUNCHER": "", "AUTOFINISH_LANDER": "", "AUTOFINISH_LAUNCHER_SOURCE": ""}
        with patch.object(planner, "common", old), patch.dict(os.environ, env):
            self.assertEqual(planner.launcher_repo(), "repo")
            self.assertEqual(planner.gated_path(str(self.repo), "main"), "bin/autofinish")
            p = planner.plan(str(self.repo), "main")
        self.assertEqual(p["reviewer"]["effort"], "xhigh")
        self.assertEqual(p["code_review"]["level"], "xhigh")
        self.assertIsNotNone(p["code_review"]["agent"])

    def test_older_core_without_optional_launcher_source_still_plans(self):
        old = SimpleNamespace(**{k: v for k, v in vars(planner.common).items()
                                 if k not in ("launcher_repo", "launcher_bin")})
        tool = old.tool
        old.tool = lambda name: None if name == "claude-host.c" else tool(name)
        env = {"AUTOFINISH_LAUNCHER": "", "AUTOFINISH_LANDER": "", "AUTOFINISH_LAUNCHER_SOURCE": ""}
        self.write("f.py", "x = 1\n")
        self.commit()
        with patch.object(planner, "common", old), patch.dict(os.environ, env):
            self.assertIsNone(planner.launcher_repo())
            p = planner.plan(str(self.repo), "main")
            self.assertIsNone(p["gated"])
            self.assertEqual(p["reviewer"]["effort"], "high")
            self.base({"autofinish_exclude": ["tools/"]}, [("tools/run.py", "old\n")])
            self.write("tools/run.py", "new\n")
            self.commit()
            p = planner.plan(str(self.repo), "main")
        self.assertEqual(p["gated"], "tools/run.py")
        self.assertEqual((p["reviewer"]["effort"], p["code_review"]["level"]), ("xhigh", "xhigh"))

    def test_older_core_refuses_an_unreadable_or_ambiguous_launcher_source(self):
        old = SimpleNamespace(**{k: v for k, v in vars(planner.common).items()
                                 if k not in ("launcher_repo", "launcher_bin")})
        source = self.scratch / "claude-host.c"
        env = {"AUTOFINISH_LAUNCHER": "", "AUTOFINISH_LANDER": "", "AUTOFINISH_LAUNCHER_SOURCE": str(source)}
        with patch.object(planner, "common", old), patch.dict(os.environ, env):
            with self.assertRaisesRegex(SystemExit, "launcher.*core"):
                planner.plan(str(self.repo), "main")
            source.write_text('static const char *a = "%s/projects/one/bin/%s";\n'
                              'static const char *b = "%s/projects/two/bin/%s";\n')
            with self.assertRaisesRegex(SystemExit, "launcher.*core"):
                planner.plan(str(self.repo), "main")

    def test_in_place_is_never_docs_only(self):
        # the vault: a record git tracks under its in_place entry (`pr route`: vault)
        self.base({"in_place": ["docs/"]}, [("docs/log.md", "a record\n")])
        self.write("docs/readme.md", "changed\n")
        self.commit()
        self.assertTrue(self.road()["build_loop"])

    def test_a_knowledge_homes_ignored_in_place_takes_the_docs_lane(self):
        # a scope's knowledge home: in_place git-ignored (a negation beside it, as 220labs'), a plain PR repo by
        # `pr route`, so its docs-only change is the docs lane, never the vault's full review
        # (evolve-in-place-followups, 2026-11-29)
        self.base({"in_place": ["dreams/", "evolve/"]}, [(".gitignore", "dreams/\nevolve/\n!.env.example\n")])
        self.write("docs/readme.md", "changed\n")
        self.commit()
        road = self.road()
        self.assertEqual((road["name"], road["build_loop"]), ("docs", False))
        # a landed dream, tracked past its ignore line, keeps it a PR repo (pr route's rule)
        self.git("checkout", "-q", "main")
        self.write("dreams/2026-11-29.md", "landed\n")
        self.git("add", "-f", "dreams/2026-11-29.md")
        self.git("commit", "-qm", "dream")
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("docs/readme.md", "changed again\n")
        self.commit()
        self.assertEqual(self.road()["name"], "docs")
        # the same entries tracked and not ignored: the vault's full review again
        self.git("checkout", "-q", "main")
        self.write(".gitignore", "")
        self.write("evolve/draft.md", "a record\n")
        self.commit()
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("docs/readme.md", "changed a third time\n")
        self.commit()
        self.assertTrue(self.road()["build_loop"])
        # a judge that does not load keeps the full review
        with patch.object(planner, "_core_load", side_effect=ImportError("no pr")), patch.object(planner, "_PR", []):
            self.assertTrue(planner.vault_route(str(self.repo), "main", ["dreams/"]))

    def test_shared_classes_protect_transitive_judges_and_leak_imports(self):
        files = [(p, "") for p in JUDGES]
        files += [("modules/regatta/hooks/child.py", ""), ("modules/regatta/hooks/leak.py", "import child\n"),
                  ("modules/other/bin/judge-child", "from child import run\n"),
                  ("modules/other/hooks/live.py", "# class 3\n")]
        files[0] = (JUDGES[0], 'common.tool("judge-child")\n')
        cfg = {"autofinish_exclude": ["modules/"], "autofinish_leaks": ["modules/regatta/hooks/leak.py"]}
        self.base(cfg, files)
        self.write("modules/other/hooks/live.py", "# class 3 changed\n")
        self.commit()
        p = planner.plan(str(self.repo), "main")
        self.assertEqual(p["lane"]["name"], "small")
        self.assertIsNone(p["code_review"]["agent"])
        self.write("modules/regatta/hooks/child.py", "# judge and leak dependency\n")
        self.commit()
        self.assertEqual(self.road()["name"], "full")
        self.assertEqual(self.road()["round_cap"], 1)
        self.assertEqual(self.br("cap").stdout.strip(), "1")
        # Deleting the branch's judge and list cannot remove the base's protection.
        self.write(".claude/workflow.json", "{}")
        (self.repo / JUDGES[0]).unlink()
        self.commit()
        self.assertEqual(self.road()["name"], "full")

    def test_unknown_reads_and_binary_keep_full_review(self):
        self.assertEqual(planner.lane(str(self.repo), "missing")["name"], "full")
        (self.repo / "data.bin").write_bytes(b"\0binary")
        self.commit()
        self.assertEqual((self.road()["name"], self.road()["round_cap"]), ("full", None))
        self.assertIn("binary", self.road()["warning"])

    def test_declared_judge_data_stays_protected(self):
        data = "modules/other/settings/data.json"
        self.base({"autofinish_exclude": ["modules/"]}, [(p, "") for p in JUDGES] + [(data, "{}")])
        self.write(data, '{"enabled": true}')
        self.commit()
        self.assertEqual(self.road()["name"], "full")

    def test_declared_data_inside_a_source_folder_stays_protected(self):
        # helm_render reads its board's .js beside it; hooks.json sits in hooks/: data, never the walk's code
        board, hooks, tool = "modules/other/bin/board.js", "modules/other/hooks/hooks.json", "modules/other/bin/tool.py"
        self.base({"autofinish_exclude": ["modules/other/"]},
                  [(p, "") for p in JUDGES] + [("modules/regatta/hooks/common.py", ""), (board, "x\n"),
                                               (hooks, "{}"), (tool, "x = 1\n")])
        for path, text in ((board, "y\n"), (hooks, '{"a": 1}')):
            self.git("checkout", "-qB", "claude/test/small", "main")
            self.write(path, text)
            self.commit()
            self.assertEqual((self.road()["name"], self.road()["judge"]), ("full", path))
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write(tool, "x = 2\n")   # code no judge reaches stays the walk's: the small lane
        self.commit()
        self.assertEqual(self.road()["name"], "small", self.road())

    def test_unreadable_list_keeps_full_review(self):
        self.base({"autofinish_exclude": "broken"})
        self.write("f.py", "x = 1\n")
        self.commit()
        self.assertEqual(self.road()["name"], "full")
        self.assertIn("does not read", self.road()["warning"])

    def test_stamp_reads_band_and_judge_path_at_every_size(self):
        # overhead-roi S1 (R3): the band by inserted lines, docs by the lane's prose rule, and a judge's path at any
        # size, where lane() itself stops reading paths at 100 lines; the lane's name and cap the same either way
        self.assertEqual([planner.band(n) for n in (0, 99, 100, 299, 300, 999, 1000)],
                         ["lt100", "lt100", "lt300", "lt300", "lt1000", "lt1000", "ge1000"])
        self.base({"autofinish_exclude": ["gated/"]})
        self.write("gated/x.py", "x = 1\n" * 150)
        self.commit()
        road, full = self.road(), planner.lane(str(self.repo), "main", full=True)
        self.assertEqual((road["name"], road["round_cap"], road["judge"]), ("full", None, None))
        self.assertEqual((full["name"], full["round_cap"], full["judge"]), ("full", None, "gated/x.py"))
        self.assertEqual(planner.stamp(str(self.repo), "main"),
                         {"band": "lt300", "judge_path": True, "judge": "gated/x.py", "audit": False})
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("f.py", "x = 1\n" * 99)
        self.commit()
        self.assertEqual(planner.stamp(str(self.repo), "main"),
                         {"band": "lt100", "judge_path": False, "judge": None, "audit": False})
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("docs/record.md", "prose\n" * 150)
        self.commit()
        self.assertEqual(planner.stamp(str(self.repo), "main")["band"], "docs")
        kept, planner.PathClasses = planner.PathClasses, None   # an older core: the docs rule unread, so no band
        try:
            self.assertEqual(planner.stamp(str(self.repo), "main"),
                             {"band": None, "judge_path": None, "judge": None, "audit": False})
        finally:
            planner.PathClasses = kept
        (self.repo / "data.bin").write_bytes(b"\0binary")
        self.commit()
        self.assertEqual(planner.stamp(str(self.repo), "main"),
                         {"band": None, "judge_path": None, "judge": None, "audit": False})
        self.assertEqual(planner.stamp(str(self.repo), "missing")["band"], None)

    def test_an_older_core_without_load_source_still_loads_a_peer(self):
        # code-quality S4's landing review: installed plugins move apart, and review-gate, council and sparks load
        # the core's gate at import; a core that predates load_source takes the loader's own steps instead
        peer = self.scratch / "peer_tool"
        peer.write_text("VALUE = 41 + 1\n")
        name = "lane_older_core_peer"
        self.addCleanup(sys.modules.pop, name, None)
        with patch.object(planner, "common", type("OldCore", (), {})()):
            mod = planner._core_load(name, str(peer))
        self.assertEqual(mod.VALUE, 42)
        self.assertIs(sys.modules[name], mod)
        self.assertIs(planner._core_load(name, str(peer)), mod)   # the core's load_source again: the same entry

    def test_a_round_stamps_the_dials_it_read_and_the_diff(self):
        # overhead-roi S1 (R3): each round's record carries the dial values read, its cap, band, judge's path, audit
        self.write("f.py", "x = 1\n" * 150)
        self.commit()
        cfg = self.scratch / "config/wharf-runs"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "build-review-bar").write_text("s1\n")
        r = self.br("round", "--found", "0", "--fixed", "0", "--check", "red")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = json.loads((Path(self.git("rev-parse", "--absolute-git-dir")) / "claude/build-review.json").read_text())
        rnd = rec["rounds"][0]
        self.assertEqual(rnd["dials"], {"wharf-runs/build-review-rounds": 5, "wharf-runs/build-review-narrow": "on",
                                        "wharf-runs/build-review-bar": "s1",
                                        "wharf-runs/build-review-cap-action": "fix-and-land",
                                        "wharf-runs/builder-oversight": "claude=all,codex=0,antigravity=0"})
        self.assertEqual((rnd["cap"], rnd["band"], rnd["judge_path"], rnd["judge"], rnd["audit"]),
                         (5, "lt300", False, None, False))
        self.write("f.py", "x = 2\n" * 1200)   # the next round reads the diff as it stands
        self.commit()
        r = self.br("round", "--found", "0", "--fixed", "0", "--check", "green")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = json.loads((Path(self.git("rev-parse", "--absolute-git-dir")) / "claude/build-review.json").read_text())
        self.assertEqual(rec["rounds"][1]["band"], "ge1000")

    def br(self, verb, *args, wt=None, session="lane-test"):
        cfg = self.scratch / "config/wharf-runs"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "build-review-rounds").write_text("5\n")
        env = dict(os.environ, REGATTA_CONFIG=str(cfg.parent), CLAUDE_CODE_SESSION_ID=session,
                   BUILD_REVIEW_LOG=str(self.scratch / "logs/build-review.jsonl"))
        return subprocess.run([sys.executable, str(MODULE.parent / "wharf-runs/bin/build-review"), verb,
                               str(wt or self.repo), *args], capture_output=True, text=True, env=env)

    def test_round_enforces_small_cap_in_both_phases(self):
        self.write("f.py", "x = 1\n")
        self.commit()
        self.assertEqual(self.br("cap").stdout.strip(), "1")
        for phase in ("build", "finish"):
            args = ("--phase", phase, "--found", "0", "--fixed", "0", "--check", "red")
            r = self.br("round", *args)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("round 1 of 1", r.stdout)
            r = self.br("round", *args)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)

    def test_a_loop_started_full_keeps_its_cap_when_a_fix_shrinks_the_diff(self):
        self.write("f.py", "x = 1\n" * 160)
        self.commit()
        self.assertEqual(self.br("cap").stdout.strip(), "5")
        args = ("--found", "0", "--fixed", "0", "--check", "red")
        r = self.br("round", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.write("f.py", "x = 1\n" * 95)   # the fix takes the diff under 100 inserted lines
        self.commit()
        self.assertEqual(self.br("cap").stdout.strip(), "5")
        r = self.br("round", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("round 2 of 5", r.stdout)

    def test_a_cap_read_in_the_full_lane_keeps_the_round_it_granted(self):
        self.write("f.py", "x = 1\n" * 95)
        self.commit()
        args = ("--found", "0", "--fixed", "0", "--check", "red")
        r = self.br("round", *args)
        self.assertIn("round 1 of 1", r.stdout, r.stdout + r.stderr)
        self.write("f.py", "x = 1\n" * 160)   # a fix grows the diff: the cap before round 2 is the full lane's
        self.commit()
        self.assertEqual(self.br("cap").stdout.strip(), "5")
        self.write("f.py", "x = 1\n" * 95)    # round 2's fix shrinks it again
        self.commit()
        r = self.br("round", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("round 2 of 5", r.stdout)

    def test_docs_branch_caps_finish_phase_at_one_while_build_keeps_configured_cap(self):
        self.write("docs/design.md", "some prose\n")
        self.commit()
        self.assertEqual(self.br("cap").stdout.strip(), "5")
        self.assertEqual(self.br("cap", "--phase", "finish").stdout.strip(), "1")
        args = ("--phase", "finish", "--found", "0", "--fixed", "0", "--check", "red")
        r = self.br("round", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("round 1 of 1", r.stdout)
        r = self.br("round", *args)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)

    def test_first_round_shrink_after_full_cap_read_keeps_configured_cap(self):
        # An empty branch (diff warning) before the first commit does not pin loop_full.
        self.assertEqual(self.br("cap").stdout.strip(), "5")
        self.write("f.py", "x = 1\n")
        self.commit()
        self.assertEqual(self.br("cap").stdout.strip(), "1")
        # A full-lane cap read before round 1 saves a stub so shrinking under 150 code before round 1 keeps cap 5.
        self.write("f.py", "x = 1\n" * 160)
        self.commit()
        self.assertEqual(self.br("cap").stdout.strip(), "5")
        self.write("f.py", "x = 1\n" * 95)
        self.commit()
        args = ("--found", "0", "--fixed", "0", "--check", "red")
        r = self.br("round", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("round 1 of 5", r.stdout)
        self.assertEqual(self.br("cap").stdout.strip(), "5")
        r = self.br("round", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("round 2 of 5", r.stdout)

    def test_cap_never_reads_another_sessions_record(self):
        self.write("f.py", "x = 1\n")
        self.commit()
        r = self.br("round", "--found", "0", "--fixed", "0", "--check", "red", session="dead")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self.repo / ".git/claude/build-review.json"
        d = json.loads(rec.read_text())
        d["loop_full"] = True
        rec.write_text(json.dumps(d))
        self.assertEqual(self.br("cap", session="new").stdout.strip(), "1")
        self.assertEqual(self.br("cap", session="dead").stdout.strip(), "5")
        self.assertEqual(self.br("cap", "--phase", "finish", session="dead").stdout.strip(), "1")
        # A full-lane cap read by `new` over `dead`'s unended record keeps `new`'s cap AND logs `dead` as died.
        self.write("f.py", "x = 1\n" * 160)
        self.commit()
        self.assertEqual(self.br("cap", session="new").stdout.strip(), "5")
        self.write("f.py", "x = 1\n" * 95)
        self.commit()
        r = self.br("round", "--found", "0", "--fixed", "0", "--check", "red", session="new")
        self.assertIn("round 1 of 5", r.stdout, r.stdout + r.stderr)
        logged = [json.loads(x) for x in (self.scratch / "logs/build-review.jsonl").read_text().splitlines()]
        self.assertEqual([(x["session"], x["outcome"]) for x in logged], [("dead", "died")])
        # A held loop of this session (which `round` reopens) keeps its `loop_full` cap on a `cap` read too.
        self.assertEqual(self.br("end", "--outcome", "held", session="new").returncode, 0)
        self.assertEqual(self.br("cap", session="new").stdout.strip(), "5")

    def test_cap_never_writes_another_sessions_live_record(self):
        self.write("f.py", "x = 1\n" * 160)
        self.commit()
        self.assertEqual(self.br("cap", session="sA").stdout.strip(), "5")
        r = self.br("round", "--found", "0", "--fixed", "0", "--check", "red", session="sA")
        self.assertIn("round 1 of 5", r.stdout, r.stdout + r.stderr)
        rec = self.repo / ".git/claude/build-review.json"
        before = rec.read_text()
        self.assertEqual(self.br("cap", session="sB").stdout.strip(), "5")
        self.assertEqual(rec.read_text(), before)   # sA's live loop is sA's to save
        self.write("f.py", "x = 1\n" * 95)
        self.commit()
        r = self.br("round", "--found", "0", "--fixed", "0", "--check", "red", session="sA")
        self.assertIn("round 2 of 5", r.stdout, r.stdout + r.stderr)

    def test_a_stub_by_cap_before_round_one_survives_another_sessions_read(self):
        self.write("f.py", "x = 1\n" * 160)
        self.commit()
        self.assertEqual(self.br("cap", session="sA").stdout.strip(), "5")
        self.assertEqual(self.br("cap", session="sB").stdout.strip(), "5")
        self.write("f.py", "x = 1\n" * 95)
        self.commit()
        r = self.br("round", "--found", "0", "--fixed", "0", "--check", "red", session="sA")
        self.assertIn("round 1 of 5", r.stdout, r.stdout + r.stderr)
        self.assertFalse(list((self.repo / ".git/claude").glob("build-review-stub-sA.json")))

    def test_round_judges_the_lane_at_the_head_its_review_read(self):
        # /finish reads no cap before its first fix: the review it records read the full lane at its head
        self.write("f.py", "x = 1\n" * 160)
        self.commit()
        head = self.git("rev-parse", "HEAD")
        logs = self.scratch / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        import time
        (logs / "review-gate.jsonl").write_text(json.dumps({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": self.repo.name, "branch": "claude/test/small",
            "phase": "finish", "head": head}) + "\n")
        self.write("f.py", "x = 1\n" * 95)
        self.commit()
        r = self.br("round", "--phase", "finish", "--found", "0", "--fixed", "0", "--check", "red")
        self.assertIn("round 1 of 5", r.stdout, r.stdout + r.stderr)
        self.assertEqual(self.br("cap", "--phase", "finish").stdout.strip(), "5")

    def test_lane_uses_primary_configured_main_in_a_linked_worktree(self):
        self.base({"main": "trunk"})
        self.git("update-ref", "refs/remotes/origin/trunk", "main")
        self.git("branch", "-m", "main", "other")
        wt = self.scratch / "linked"
        self.git("worktree", "add", "-qb", "claude/test/linked", str(wt), "HEAD")
        (wt / "docs").mkdir()
        (wt / "docs/record.md").write_text("some prose\n")
        for args in (("add", "docs"), ("commit", "-qm", "docs")):
            subprocess.run(["git", "-C", str(wt), *args], check=True, capture_output=True)
        # The linked checkout's config is not the primary checkout's word.
        (wt / ".claude/workflow.json").write_text('{"main": "missing"}')
        road = json.loads(self.br("lane", wt=wt).stdout)
        self.assertEqual((road["name"], road["round_cap"]), ("docs", 1))
        # the docs lane owes no review: its passes are check repairs, bounded by the configured cap
        self.assertEqual(self.br("cap", wt=wt).stdout.strip(), "5")
        (wt / ".claude/workflow.json").write_text(json.dumps({"main": "trunk"}))
        (wt / "f.py").write_text("x = 1\n")
        for args in (("add", "f.py"), ("commit", "-qm", "code")):
            subprocess.run(["git", "-C", str(wt), *args], check=True, capture_output=True)
        road = json.loads(self.br("lane", wt=wt).stdout)
        self.assertEqual((road["name"], road["round_cap"]), ("small", 1))
        self.assertEqual(self.br("cap", wt=wt).stdout.strip(), "1")

    def test_docs_lane_does_not_close_unfixed_findings(self):
        self.write("docs/record.md", "some prose\n")
        self.commit()
        report = self.scratch / "verdicts.md"
        report.write_text("f.py:1 — [S2] wrong result\nverdict: WRONG\nclass: A\nevidence: input 0 returns 1\n")
        r = self.br("round", "--verdicts", str(report), "--fixed", "0", "--left", "1", "--check", "green")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.br("end", "--outcome", "clean")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_linked_lane_keeps_primary_only_restrictions(self):
        self.write("docs/record.md", "some prose\n")
        self.commit()
        wt = self.scratch / "linked"
        self.git("worktree", "add", "-qb", "claude/test/linked", str(wt), "HEAD")
        self.assertFalse((wt / ".claude/workflow.json").exists())
        self.assertEqual(planner.lane(str(wt), "main")["name"], "docs")
        for key in ("in_place", "autofinish_exclude", "autofinish_leaks", "review_xhigh"):
            with self.subTest(key=key):
                # in_place: an entry the base tracks (old.py), so `pr route` reads the vault
                self.write(".claude/workflow.json", json.dumps({key: ["old.py" if key == "in_place" else "docs/"]}))
                road = planner.lane(str(wt), "main")
                self.assertTrue(road["build_loop"])
                self.assertNotEqual(road["name"], "docs")
        for value in ("{broken", "[]", '{"in_place": "docs/"}'):
            with self.subTest(value=value):
                self.write(".claude/workflow.json", value)
                road = planner.lane(str(wt), "main")
                self.assertEqual(road["name"], "full")
                self.assertTrue(road["warning"])
        local = self.repo / ".claude/workflow.json"
        local.unlink()
        local.mkdir()
        self.assertEqual(planner.lane(str(wt), "main")["name"], "full")
        local.rmdir()
        local.symlink_to(self.scratch / "missing-workflow")
        self.assertEqual(planner.lane(str(wt), "main")["name"], "full")

    def test_primary_cannot_remove_base_restrictions(self):
        self.base({"autofinish_exclude": ["docs/"]})
        self.write("docs/record.md", "some prose\n")
        self.commit()
        self.write(".claude/workflow.json", "{}")
        self.assertTrue(self.road()["build_loop"])

    # ---- overhead-roi S5: the tiers, the bands, D2-B's floor, and S6's landing review's cases ----

    def tiers(self, value):
        """wharf/review-tiers for the in-process planner and the round recorder alike (the suite's scratch config)."""
        cfg = self.scratch / "config"
        (cfg / "live/wharf").mkdir(parents=True, exist_ok=True)
        (cfg / "live/wharf/review-tiers").write_text(value + "\n")
        return patch.object(planner.common, "CONFIG", cfg)

    def rounds(self, value):
        (self.scratch / "config/wharf-runs").mkdir(parents=True, exist_ok=True)
        self._rounds = value

    def brv(self, verb, *args, session="lane-test"):
        """br() with the round key as rounds() set it (br() writes 5 otherwise) and review-tiers read live."""
        cfg = self.scratch / "config"
        (cfg / "wharf-runs").mkdir(parents=True, exist_ok=True)
        (cfg / "wharf-runs/build-review-rounds").write_text(getattr(self, "_rounds", "5") + "\n")
        env = dict(os.environ, REGATTA_CONFIG=str(cfg), CLAUDE_CODE_SESSION_ID=session,
                   BUILD_REVIEW_LOG=str(self.scratch / "logs/build-review.jsonl"))
        return subprocess.run([sys.executable, str(MODULE.parent / "wharf-runs/bin/build-review"), verb,
                               str(self.repo), *args], capture_output=True, text=True, env=env)

    def test_the_tiers_move_the_one_round_and_the_reviewers(self):
        self.write("f.py", "x = 1\n" * 80)
        self.commit()
        with self.tiers("one=50,xhigh=300"):
            road, p = self.road(), planner.plan(str(self.repo), "main")
            self.assertEqual((road["name"], road["round_cap"], road["one"]), ("full", None, 50))
            self.assertEqual((p["tier"], p["code_review"]["agent"]), ("medium", "code-reviewer"))
            self.assertEqual(planner.dials(str(self.repo)), {"wharf/review-tiers": "one=50,xhigh=300"})
        with self.tiers("one=300"):
            self.assertEqual((self.road()["name"], self.road()["round_cap"]), ("small", 1))
        for bad in ("one=301", "one=500,xhigh=400", "one=x", "small=100"):
            with self.subTest(value=bad), self.tiers(bad):
                self.assertEqual(planner.tiers(str(self.repo), quiet=True), (100, 1000))
        with self.tiers("other:one=10 *:one=60"):   # the project shape: this repo's folder, then `*:`
            self.assertEqual(planner.tiers(str(self.repo))[0], 60)
        with self.tiers("%s:one=10 *:one=60" % self.repo.name):
            self.assertEqual(planner.tiers(str(self.repo))[0], 10)
        # Configured one=50 scales to < 75 code and < 200 tests; xhigh=300 scales to >= 450 code or >= 1200 tests.
        self.write("f.py", "x = 1\n" * 74)
        self.write("tests/test_f.py", "x = 1\n" * 199)
        self.commit()
        with self.tiers("one=50,xhigh=300"):
            road, p = self.road(), planner.plan(str(self.repo), "main")
            self.assertEqual((road["name"], road["round_cap"], p["tier"]), ("small", 1, "small"))
        self.write("f.py", "x = 1\n" * 449)
        self.write("tests/test_f.py", "x = 1\n" * 1199)
        self.commit()
        with self.tiers("one=50,xhigh=300"):
            self.assertEqual(planner.plan(str(self.repo), "main")["tier"], "medium")
        self.write("f.py", "x = 1\n" * 450)
        self.write("tests/test_f.py", "x = 1\n")
        self.commit()
        with self.tiers("one=50,xhigh=300"):
            self.assertEqual(planner.plan(str(self.repo), "main")["tier"], "large")

    def test_rounds_follow_the_diffs_band(self):
        self.rounds("docs=0,lt100=1,lt300=2,lt1000=3,ge1000=4")
        self.write("f.py", "x = 1\n" * 150)
        self.commit()
        self.assertEqual(self.brv("cap").stdout.strip(), "2")
        self.write("f.py", "x = 1\n" * 500)
        self.commit()
        self.assertEqual(self.brv("cap", session="other").stdout.strip(), "3")
        self.rounds("2")   # a plain number serves every band, as before S5
        self.assertEqual(self.brv("cap", session="third").stdout.strip(), "2")
        self.rounds("docs=0,lt100=0,ge1000=2")   # a code band under 1 does not read: the default's words
        r = self.brv("cap", session="fourth")
        self.assertEqual(r.stdout.strip(), "2", r.stderr)
        self.assertIn("the floor F8", r.stderr)

    def test_a_judges_own_file_keeps_the_largest_bands_word(self):
        # D2-B in a repo without the core's judges: the paths the lane protects are the floor set
        self.base({"autofinish_exclude": ["gate/"]}, [("gate/judge.py", "x = 1\n")])
        self.rounds("docs=0,lt100=1,lt300=1,lt1000=1,ge1000=3")
        self.write("gate/judge.py", "x = 2\n" * 150)
        self.commit()
        road = planner.lane(str(self.repo), "main", full=True)
        self.assertEqual(road["floor"], "gate/judge.py")
        self.assertEqual(self.brv("cap").stdout.strip(), "3")
        with self.tiers("one=300"):   # a wider `one` never reaches a floor path at 100 lines or more
            self.assertIsNone(self.road()["round_cap"])
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("gate/judge.py", "x = 3\n" * 40)   # under 100 lines: the lane's one round, as before
        self.commit()
        self.assertEqual(self.brv("cap", session="other").stdout.strip(), "1")

    def test_a_judges_own_file_but_not_what_it_loads_in_the_core(self):
        # D2-B with the core's judges: review-gate is a judge; a lib it loads is protected but takes its band's word
        files = [(j, "import helper\n") for j in JUDGES] + [("modules/regatta/hooks/common.py", "x\n"),
                                                            ("modules/wharf/lib/helper.py", "x = 1\n")]
        self.base({}, files)
        self.write("modules/wharf/lib/helper.py", "x = 2\n" * 150)
        self.commit()
        road = planner.lane(str(self.repo), "main", full=True)
        self.assertEqual((road["judge"], road["floor"]), ("modules/wharf/lib/helper.py", None))
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("modules/wharf/bin/review-gate", "import helper\n" * 150)
        self.commit()
        road = planner.lane(str(self.repo), "main", full=True)
        self.assertEqual(road["floor"], "modules/wharf/bin/review-gate")

    def test_a_wider_one_never_reaches_a_gated_path_off_the_judges(self):
        # the finish review of S5: in the core, a gated file no judge loads (class 3) keeps the small lane and its one
        # round only under 100 lines, whatever `one` reads; an ungated file takes the wider `one`
        files = [(j, "") for j in JUDGES] + [("modules/regatta/hooks/common.py", "x\n"),
                                             ("modules/wharf/hooks/live.py", "x = 1\n"), ("free.py", "x = 1\n")]
        self.base({"autofinish_exclude": ["modules/wharf/hooks/"]}, files)
        self.write("modules/wharf/hooks/live.py", "x = 2\n" * 250)
        self.commit()
        with self.tiers("one=300"):
            road, p = self.road(), planner.plan(str(self.repo), "main")
            self.assertEqual((road["name"], road["round_cap"], road["gated"]),
                             ("full", None, "modules/wharf/hooks/live.py"))
            if p["code_review"]["provider"] != "off":
                self.assertEqual(p["code_review"]["agent"], "code-reviewer")
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("free.py", "x = 2\n" * 250)
        self.commit()
        with self.tiers("one=300"):
            self.assertEqual((self.road()["name"], self.road()["round_cap"]), ("small", 1))
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("modules/wharf/hooks/live.py", "x = 3\n" * 40)   # under 100 lines: main's small lane, as before
        self.commit()
        with self.tiers("one=300"):
            self.assertEqual((self.road()["name"], self.road()["round_cap"]), ("small", 1))

    def test_a_gated_path_off_the_floor_takes_its_size_tier(self):
        # review-spend D1-B: in the core, a gated file off the floor set takes the work-sizing tier's effort, the
        # readers its lane spawns; a leak gate, a judge's own file and a review_xhigh entry keep the top tier at any size
        files = [(j, "") for j in JUDGES] + [("modules/regatta/hooks/common.py", "x\n"),
                                             ("modules/wharf/hooks/live.py", "x = 1\n"),
                                             ("modules/wharf/hooks/leak.py", "x = 1\n"),
                                             ("modules/wharf/hooks/pinned.py", "x = 1\n")]
        self.base({"autofinish_exclude": ["modules/wharf/hooks/", "modules/wharf/bin/review-gate"],
                   "autofinish_leaks": ["modules/wharf/hooks/leak.py"],
                   "review_xhigh": ["modules/wharf/hooks/pinned.py"]}, files)

        def efforts(path, lines):
            self.git("checkout", "-qB", "claude/test/small", "main")
            self.write(path, "x = 2\n" * lines)
            self.commit()
            p = planner.plan(str(self.repo), "main")
            return p["tier"], p["reviewer"]["effort"], p["code_review"]["level"], p["path_top"], bool(p["gated"])

        self.assertEqual(efforts("modules/wharf/hooks/live.py", 150), ("medium", "high", "xhigh", False, True))
        self.assertEqual(efforts("modules/wharf/hooks/live.py", 40), ("small", "high", "high", False, True))
        self.assertEqual(efforts("modules/wharf/hooks/leak.py", 40), ("small", "xhigh", "xhigh", True, True))
        self.assertEqual(efforts("modules/wharf/hooks/pinned.py", 40), ("small", "xhigh", "xhigh", True, True))
        self.assertEqual(efforts("modules/wharf/bin/review-gate", 40), ("small", "xhigh", "xhigh", True, True))
        # past `one` the floor still reads (plan reads the lane in full): the medium band keeps the top tier on it
        self.assertEqual(efforts("modules/wharf/hooks/leak.py", 150), ("medium", "xhigh", "xhigh", True, True))
        self.assertEqual(efforts("modules/wharf/bin/review-gate", 150), ("medium", "xhigh", "xhigh", True, True))
        self.assertEqual(efforts("modules/wharf/hooks/pinned.py", 150), ("medium", "xhigh", "xhigh", True, True))
        # the path line names the tier plan chose, in the small lane too
        import contextlib
        import io
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("modules/wharf/hooks/live.py", "x = 2\n" * 40)
        self.commit()
        p = planner.plan(str(self.repo), "main")
        self.assertIsNone(p["code_review"]["agent"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            planner.print_plan(p)
        self.assertIn("its size tier (review-spend D1-B); off classes 1 and 2", out.getvalue())
        # a gated list that did not read keeps the top tier (fail closed)
        with patch.object(planner, "gated_path", side_effect=[planner.UNLISTED, None]):
            p = planner.plan(str(self.repo), "main")
        self.assertEqual((p["reviewer"]["effort"], p["code_review"]["level"], p["path_top"]), ("xhigh", "xhigh", True))
        # a lane that does not read keeps the top tier (fail closed)
        with patch.object(planner, "lane", return_value={"name": "full", "warning": "lane not read (x): full review",
                                                         "floor": None}):
            self.assertEqual(efforts("modules/wharf/hooks/live.py", 40)[1:4], ("xhigh", "xhigh", True))

    def test_a_folded_case_is_the_same_gate(self):
        # APFS folds case: `Hooks/x.py` in the launcher's repo is its hooks folder (S6's landing review, its first item)
        self.base({}, [("tool.py", "x = 1\n")])
        with patch.dict(os.environ, {"AUTOFINISH_LAUNCHER": self.repo.name}):
            self.write("Hooks/x.py", "x = 1\n")
            self.commit()
            self.assertEqual((self.road()["name"], self.road()["judge"]), ("full", "Hooks/x.py"))

    def test_a_package_shadowing_a_judges_module_is_protected(self):
        # `import core_path` loads core_path/__init__.py before core_path.py (S6's landing review, its third item)
        from path_classes import PathClasses
        files = {"modules/wharf/bin/review-gate": "import core_path\n", "modules/wharf/lib/core_path.py": "x\n",
                 "modules/wharf/lib/core_path/__init__.py": "x\n", "modules/wharf/lib/core_path/more.py": "x\n"}
        got = PathClasses(files, files.get).protected()
        self.assertIn("modules/wharf/lib/core_path/__init__.py", got)
        self.assertIn("modules/wharf/lib/core_path/more.py", got)

    def test_the_latch_keeps_the_largest_band_read(self):
        # a loop that grows past a band and shrinks again keeps the cap of its largest read (the S5 build review)
        brm = load_br("lane_latch_br")
        rec = {}
        for band in ("lt300", "ge1000", "lt300"):
            brm.latch_full(rec, {"band": band})
        self.assertEqual(rec["loop_band"], "ge1000")

    def test_a_binary_first_round_keeps_its_cap_when_the_fix_shrinks(self):
        # a loop whose first head held a binary read the full lane, so a fix down to 60 lines keeps the configured
        # cap (S6's landing review, its second item)
        self.write("f.py", "x = 1\n" * 150)
        self.write("blob.bin", "\0\1\2")
        self.commit()
        self.assertEqual(self.brv("cap").stdout.strip(), "5")
        self.git("rm", "-q", "blob.bin")
        self.write("f.py", "x = 1\n" * 60)
        self.commit()
        self.assertEqual(self.brv("cap").stdout.strip(), "5")


    def latched_cap(self, words, roads):
        """rounds_cap after `round`'s latch over each road in turn (cap latches a loop's first read only), the words
        and the lane stood in."""
        brm = load_br("lane_latch2_br")
        rec = {}
        for road in roads:
            brm.latch_full(rec, road)
        with patch.object(brm, "round_words", return_value=brm.round_band_words(words)), \
                patch.object(brm, "review_lane", return_value=roads[-1]):
            return brm.rounds_cap("wt", rec)

    def test_a_binary_first_round_keeps_the_largest_code_word(self):
        # the unread first read stays unread once a fix has a band: the largest code word, not the fix's band's
        # (the S5 build review)
        unread = {"name": "full", "build_loop": True, "round_cap": None, "band": None, "inserted": 600,
                  "warning": "lane not read (binary diff: size unknown): full review"}
        fix = {"name": "full", "build_loop": True, "round_cap": None, "band": "lt300", "inserted": 150}
        words = "docs=0,lt100=1,lt300=1,lt1000=3,ge1000=3"
        self.assertEqual(self.latched_cap(words, [unread, fix]), 3)
        brm = load_br("lane_latch3_br")
        old = brm.latch_full({"loop_full": True}, fix)   # a record read full before S5 kept no band
        self.assertTrue(old["loop_unread"])

    def test_the_latch_keeps_the_largest_word_whatever_the_bands_order(self):
        # legal words need not grow with the band: a diff that grows into a band of fewer rounds keeps the larger
        roads = [{"name": "full", "build_loop": True, "round_cap": None, "band": b, "inserted": n}
                 for b, n in (("lt1000", 800), ("ge1000", 1200))]
        self.assertEqual(self.latched_cap("docs=0,lt100=5,lt300=5,lt1000=5,ge1000=2", roads), 5)

    def test_a_docs_lane_pass_keeps_a_latched_bands_word(self):
        # a loop latched at lt300 whose fixes leave only prose keeps that band's word on its docs-lane passes
        roads = [{"name": "full", "build_loop": True, "round_cap": None, "band": "lt300", "inserted": 150},
                 {"name": "docs", "build_loop": False, "round_cap": None, "band": "docs", "inserted": 150}]
        self.assertEqual(self.latched_cap("docs=0,lt100=5,lt300=5,lt1000=5,ge1000=2", roads), 5)

    def test_the_configured_cap_reads_the_repos_own_line(self):
        # a vendor's check-only passes and the build prompt read `cap` with no worktree: --repo names the project
        self.rounds("%s:docs=0,ge1000=5 *:docs=0,ge1000=2" % self.repo.name)
        cfg = self.scratch / "config"
        self.brv("cap")   # writes the key
        env = dict(os.environ, REGATTA_CONFIG=str(cfg), BUILD_REVIEW_LOG=str(self.scratch / "logs/build-review.jsonl"))
        env.pop("CLAUDE_CODE_SESSION_ID", None)
        run = lambda *a: subprocess.run([sys.executable, str(MODULE.parent / "wharf-runs/bin/build-review"), "cap", *a],
                                        capture_output=True, text=True, env=env).stdout.strip()
        self.assertEqual(run(), "2")
        self.assertEqual(run("--repo", str(self.repo)), "5")

    def test_prose_in_an_in_place_repo_takes_its_code_band(self):
        # no docs lane holds there, so the docs word never caps the loop the lane says is owed
        self.base({"in_place": ["notes/"]}, [("notes/a.md", "a record\n")])   # tracked: the vault
        self.rounds("docs=0,lt100=1,lt300=2,lt1000=3,ge1000=4")
        self.write("docs/x.md", "line\n" * 400)
        self.commit()
        road = planner.lane(str(self.repo), "main", full=True)
        self.assertEqual((road["name"], road["band"]), ("full", "docs"))
        self.assertEqual(self.brv("cap").stdout.strip(), "3")
        self.assertEqual(self.brv("cap", "--phase", "finish", session="fin").stdout.strip(), "3")

    def test_a_narrow_pin_before_a_continuation_is_not_its_cap(self):
        brm = load_br("lane_pin_br")
        with patch.object(brm, "rounds_cap", return_value=2):
            before = {"rounds": [{}, {"narrow": {"cap": 1}}], "grants": 1, "since_round": 2}
            self.assertEqual(brm.loop_cap(before), 4)   # the continued work's cap, counted afresh
            after = {"rounds": [{}, {"narrow": {"cap": 1}}, {}, {"narrow": {"cap": 1}}], "grants": 1, "since_round": 2}
            self.assertEqual(brm.loop_cap(after), 3)    # a narrow round of the continued work pins its own
            self.assertEqual(brm.loop_cap({"rounds": [{}, {"narrow": {"cap": 1}}]}), 1)

if __name__ == "__main__":
    unittest.main()
