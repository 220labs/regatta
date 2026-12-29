"""Small-lane integration: real git trees, planner and round recorder; no vendors."""
import importlib.machinery
import importlib.util
import io
import json
import os
import re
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

    def commit(self, msg="Seed: fixture"):
        # a seed's subject (pickup's `Seed: `): review-gate dates a brief's Course doc only at such a commit
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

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
        for phase in ("finish", "attended"):   # an attended loop's docs lane keeps its reviewer
            p = planner.plan(str(self.repo), "main", phase=phase)
            self.assertIsNotNone(p["reviewer"]["agent"], phase)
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

    def test_a_copy_reviewed_as_its_build_keeps_the_builds_gates_and_tiers(self):
        """`--as`: a standalone copy has another folder's name, so neither the launcher's gates nor a project's own tiers read there."""
        self.base({}, [("bootstrap.sh", "x\n")])
        self.write("bootstrap.sh", "y\n")
        self.commit()
        copy = self.scratch / "repo-reviewed"
        subprocess.run(["git", "clone", "-q", "-b", "claude/test/small", str(self.repo), str(copy)], check=True)
        said = lambda: (planner.lane(str(copy), "origin/main")["name"], planner.gated_path(str(copy), "origin/main"), planner.project_of(str(copy)))
        with patch.dict(os.environ, {"AUTOFINISH_LAUNCHER": self.repo.name}):
            self.assertEqual(said(), ("small", None, "repo-reviewed"))
            with patch.dict(planner.AS_REPO, {str(copy): str(self.repo)}):
                self.assertEqual(said(), ("full", "bootstrap.sh", "repo"))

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
        st = planner.stamp(str(self.repo), "main")
        self.assertEqual((st["band"], st["split_band"], st["band_version"], st["judge_path"], st["judge"], st["audit"]),
                         ("lt300", "lt300", 1, True, "gated/x.py", False))
        self.assertEqual((st["actual_pair"]["code"], st["actual_pair"]["tests"], st["actual_pair"]["units"]),
                         (150, 0, 1.0))
        self.assertEqual((st["review_road"]["lane"], st["review_road"]["tier"], st["review_road"]["why"]),
                         ("full", "medium", "floor"))
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("f.py", "x = 1\n" * 99)
        self.commit()
        st = planner.stamp(str(self.repo), "main")
        self.assertEqual((st["band"], st["split_band"], st["band_version"], st["judge_path"], st["judge"], st["audit"]),
                         ("lt100", "lt100", 1, False, None, False))
        self.assertEqual((st["review_road"]["lane"], st["review_road"]["tier"], st["review_road"]["why"]),
                         ("small", "small", "size"))
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("docs/record.md", "prose\n" * 150)
        self.commit()
        st = planner.stamp(str(self.repo), "main")
        self.assertEqual((st["band"], st["split_band"]), ("docs", "docs"))
        kept, planner.PathClasses = planner.PathClasses, None   # an older core: the docs rule unread, so no band
        try:
            st = planner.stamp(str(self.repo), "main")
            self.assertEqual((st["band"], st["split_band"], st["judge_path"], st["judge"], st["audit"],
                              st["review_road"]["why"]), (None, None, None, None, False, "unread"))
        finally:
            planner.PathClasses = kept
        (self.repo / "data.bin").write_bytes(b"\0binary")
        self.commit()
        st = planner.stamp(str(self.repo), "main")
        self.assertEqual((st["band"], st["split_band"], st["judge_path"], st["judge"], st["audit"],
                          st["actual_pair"]["code"], st["actual_pair"]["tests"], st["review_road"]["why"]),
                         (None, None, None, None, False, None, None, "unread"))
        st = planner.stamp(str(self.repo), "missing")
        self.assertEqual((st["band"], st["split_band"], st["actual_pair"]["code"], st["review_road"]["why"]),
                         (None, None, None, "unread"))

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
            self.assertEqual(planner.dials(str(self.repo)),
                             {"wharf/review-tiers": "one=50,xhigh=300", "wharf/review-readers": "pair"})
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

    # ---- work-sizing S3: pairs, band version, review road, translated boundaries, missing counts, R6 ----

    def test_s3_exact_cutoffs_and_inclusive_cap(self):
        cases = (
            (149, 399, "small", "small", 1, "lt1000", "lt100", "reviewer-high", None),
            (150, 0, "medium", "full", None, "lt300", "lt300", "reviewer-high", "code-reviewer"),
            (0, 400, "medium", "full", None, "lt1000", "lt300", "reviewer-high", "code-reviewer"),
            (449, 1199, "medium", "full", None, "ge1000", "lt300", "reviewer-high", "code-reviewer"),
            (450, 0, "medium", "full", None, "lt1000", "lt1000", "reviewer-high", "code-reviewer"),
            (0, 1200, "medium", "full", None, "ge1000", "lt1000", "reviewer-high", "code-reviewer"),
            (1499, 3999, "medium", "full", None, "ge1000", "lt1000", "reviewer-high", "code-reviewer"),
            (1500, 0, "large", "full", None, "ge1000", "ge1000", "reviewer", "code-reviewer"),
            (0, 4000, "large", "full", None, "ge1000", "ge1000", "reviewer", "code-reviewer"),
        )
        for code, tests, tier, lane_name, rcap, raw_b, sp_b, rev_ag, cr_ag in cases:
            with self.subTest(code=code, tests=tests):
                self.git("checkout", "-qB", "claude/test/small", "main")
                self.write("f.py", "x = 1\n" * code if code else "")
                if not code:
                    (self.repo / "f.py").unlink()
                if tests:
                    self.write("tests/test_f.py", "x = 1\n" * tests)
                elif (self.repo / "tests/test_f.py").exists():
                    (self.repo / "tests/test_f.py").unlink()
                self.commit()
                p = planner.plan(str(self.repo), "main")
                self.assertEqual((p["tier"], p["lane"]["name"], p["lane"]["round_cap"]), (tier, lane_name, rcap))
                self.assertEqual((p["band"], p["split_band"], p["band_version"]), (raw_b, sp_b, 1))
                self.assertEqual((p["reviewer"]["agent"], p["code_review"]["agent"]), (rev_ag, cr_ag))
                self.assertEqual((p["actual_pair"]["code"], p["actual_pair"]["tests"], p["actual_pair"]["version"]),
                                 (code, tests, planner.size_split.SIZE_VERSION))
        # D2's exact straddle case: 50 code + 128 test lines is small / lt100 on split counts and lt300 on all-lines
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("f.py", "x = 1\n" * 50)
        self.write("tests/test_f.py", "x = 1\n" * 128)
        self.commit()
        p = planner.plan(str(self.repo), "main")
        self.assertEqual((p["tier"], p["band"], p["split_band"]), ("small", "lt300", "lt100"))
        # Inclusive fix cap (150/400: strict breaches empty at 150 or 400) vs review-gate's exclusive small cutoff;
        # and inclusive tier configuration `one=300,xhigh=300` (`one == xhigh`) and `one=0,xhigh=300`.
        self.assertEqual(planner.size_split.breaches(150, 400, 100, strict=True), [])
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("f.py", "x = 1\n" * 449)
        self.write("tests/test_f.py", "x = 1\n" * 1199)
        self.commit()
        with self.tiers("one=300,xhigh=300"):
            p = planner.plan(str(self.repo), "main")
            self.assertEqual((p["tier"], p["lane"]["name"], p["code_review"]["agent"]), ("small", "small", None))
        self.write("f.py", "x = 1\n" * 450)
        self.commit()
        with self.tiers("one=300,xhigh=300"):
            p = planner.plan(str(self.repo), "main")
            self.assertEqual((p["tier"], p["reviewer"]["effort"], p["code_review"]["level"]), ("large", "xhigh", "xhigh"))
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.write("f.py", "x = 1\n")
        self.commit()
        with self.tiers("one=0,xhigh=300"):
            p = planner.plan(str(self.repo), "main")
            self.assertEqual((p["tier"], p["lane"]["name"], p["code_review"]["agent"]), ("medium", "full", "code-reviewer"))

    def test_s3_both_pairs_frozen_and_untrusted_prose_ignored(self):
        import contextlib
        import io
        # Quoted issue prose, fenced examples and blockquotes never supply `Estimate:`.
        self.git("checkout", "-qB", "claude/test/2026-12-19-est", "main")
        self.write("docs/handoff/2026-12-19-est.md",
                   "Task: fix\nTier: worker\n\n    | Estimate: code=10 tests=20\n> Estimate: code=30 tests=40\n"
                   "```\nEstimate: code=50 tests=60\n```\n")
        self.write("f.py", "x = 1\n" * 20)
        self.commit()
        p = planner.plan(str(self.repo), "main")
        self.assertEqual((p["planned_pair"]["code"], p["planned_pair"]["tests"], p["planned_pair"]["source"]),
                         (None, None, None))
        # A malformed explicit header never reads as 0/0 or falls through.
        self.git("checkout", "-qB", "claude/test/2026-12-19-bad", "main")
        self.write("docs/handoff/2026-12-19-bad.md", "Task: fix\nEstimate: code=-5 tests=10\nTier: worker\n")
        self.write("f.py", "x = 1\n" * 20)
        self.commit()
        self.assertIsNone(planner.planned_pair(str(self.repo), "main")["code"])
        # A trusted column-0 Estimate header freezes at dispatch across later edits, step-5 removal and -raw curation.
        self.git("checkout", "-qB", "claude/test/2026-12-19-frozen", "main")
        self.write("docs/handoff/2026-12-19-frozen.md", "Task: fix\nEstimate: code=60 tests=140\nTier: worker\n")
        self.commit()
        self.write("docs/handoff/2026-12-19-frozen.md", "Task: reseed\nEstimate: code=900 tests=900\nTier: worker\n")
        self.write("f.py", "x = 1\n" * 200)
        self.commit()
        p = planner.plan(str(self.repo), "main")
        self.assertEqual((p["planned_pair"]["code"], p["planned_pair"]["tests"], p["planned_pair"]["source"]),
                         (60, 140, "brief"))
        self.assertEqual((p["actual_pair"]["code"], p["actual_pair"]["tests"]), (203, 0))
        self.assertTrue(p["scope_check"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            planner.print_plan(p)
        text = buf.getvalue()
        self.assertIn("tiers: 150/400 and 1,500/4,000", text)
        self.assertIn("planned 60/140 (brief) · actual 203/0 · road full/medium (size) · scope check:", text)
        self.assertNotIn("Redesign?", text)
        # Step-5 brief removal and step-8 curation onto `<branch>-raw` keep the dispatch-frozen planned pair.
        self.git("rm", "-q", "docs/handoff/2026-12-19-frozen.md")
        self.commit()
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["tests"]), (60, 140))
        self.git("branch", "-f", "claude/test/2026-12-19-frozen-raw", "HEAD")
        self.git("reset", "-q", "--soft", "main")
        self.git("commit", "-qm", "curated")
        st = planner.stamp(str(self.repo), "main")
        self.assertEqual((st["planned_pair"]["code"], st["planned_pair"]["tests"], st["planned_pair"]["source"]),
                         (60, 140, "brief"))
        # Course plan steps (`Steps: S1, S2 of docs/c.md`) sum at `base`, and legacy `lines:` stays unknown.
        self.git("checkout", "-q", "main")
        self.write("docs/c.md",
                   "# Plan\n\n## Action plan\n\n"
                   "- **S1 — a** · session `worker` | project `repo` · lines: 200 · test_lines: 120 · doc_lines: 20 · status: not started\n"
                   "- **S2 — b** · session `worker` | project `repo` · lines: 150 · test_lines: 80 · status: not started\n"
                   "- **S3 — legacy** · session `worker` | project `repo` · lines: 400 · status: not started\n")
        self.commit()
        self.git("checkout", "-qB", "claude/test/2026-12-19-cstep", "main")
        self.write("docs/handoff/2026-12-19-cstep.md", "Task: build\nTier: worker\nSteps: S1, S2 of docs/c.md\n")
        self.commit()
        # Editing docs/c.md on the branch does not alter the base-frozen planned pair ((200-120+20)+(150-80) = 170, 200).
        self.write("docs/c.md",
                   "# Plan\n\n## Action plan\n\n"
                   "- **S1 — a** · session `worker` | project `repo` · lines: 900 · test_lines: 100 · status: wip\n"
                   "- **S2 — b** · session `worker` | project `repo` · lines: 900 · test_lines: 100 · status: wip\n"
                   "- **S3 — legacy** · session `worker` | project `repo` · lines: 400 · status: not started\n")
        self.commit()
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["tests"],
                          planner.planned_pair(str(self.repo), "main")["source"]), (170, 200, "plan"))
        self.write("docs/handoff/2026-12-19-cstep.md",
                   "Task: build\nEstimate: code=900 tests=900\nTier: worker\nSteps: S1, S2 of docs/c.md\n")
        self.commit()
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["source"]), (170, "plan"))
        self.git("checkout", "-qB", "claude/test/2026-12-19-cleg", "main")
        self.write("docs/handoff/2026-12-19-cleg.md", "Task: build\nTier: worker\nShip: docs/c.md S3\n")
        self.commit()
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["source"]), (None, "legacy"))

    def test_s3_missing_counts_never_earn_small_lane_even_with_small_estimate(self):
        self.git("checkout", "-qB", "claude/test/2026-12-19-miss", "main")
        self.write("docs/handoff/2026-12-19-miss.md", "Task: fix\nEstimate: code=10 tests=10\nTier: worker\n")
        (self.repo / "blob.bin").write_bytes(b"\0\1binary")
        self.commit()
        for base in ("main", "nosuchbase"):
            with self.subTest(base=base):
                p = planner.plan(str(self.repo), base)
                self.assertIsNone(p["inserted"])
                self.assertIsNone(p["code_inserted"])
                self.assertIsNone(p["test_inserted"])
                self.assertIsNone(p["actual_pair"]["code"])
                self.assertIsNone(p["band"])
                self.assertIsNone(p["split_band"])
                # an unreadable base proves no seed (HEAD's tree alone holds the brief): its Estimate: reads unknown
                self.assertEqual(p["planned_pair"]["code"], 10 if base == "main" else None)
                self.assertEqual((p["tier"], p["lane"]["name"], p["lane"]["round_cap"]), ("unknown", "full", None))
                self.assertEqual((p["reviewer"]["effort"], p["code_review"]["level"], p["code_review"]["agent"]),
                                 ("xhigh", "xhigh", "code-reviewer"))
                self.assertEqual(p["review_road"]["why"], "unread")
        # Empty diff against HEAD itself also reports missing diff counts and full review.
        p = planner.plan(str(self.repo), "HEAD")
        self.assertEqual((p["inserted"], p["tier"], p["lane"]["name"], p["review_road"]["why"]),
                         (None, "unknown", "full", "unread"))

    def test_s3_mixed_versions_and_shared_ratios(self):
        # Pre-S3 record (no band_version) reads v1 band and never guesses split_band; S3 v1 reads both;
        # unknown future band_version fails closed to None on both.
        self.assertEqual(planner.read_band({"band": "lt300"}), "lt300")
        self.assertIsNone(planner.read_band({"band": "lt300"}, split=True))
        self.assertEqual(planner.read_band({"band": "lt300", "split_band": "lt100", "band_version": 1}), "lt300")
        self.assertEqual(planner.read_band({"band": "lt300", "split_band": "lt100", "band_version": 1}, split=True),
                         "lt100")
        self.assertIsNone(planner.read_band({"band": "lt300", "split_band": "lt100", "band_version": 2}))
        self.assertIsNone(planner.read_band({"band": "lt300", "split_band": "lt100", "band_version": 2}, split=True))
        # Unknown versioned review-tiers live value fails closed to defaults (100, 1000).
        with self.tiers("v2:one=150,xhigh=1500"):
            self.assertEqual(planner.tiers(str(self.repo), quiet=True), (100, 1000))
        # Older core without S1's SIZE_VERSION / units, and older blueprintlib without plan_sizing, still plan cleanly.
        old_ss = SimpleNamespace(**{k: v for k, v in vars(planner.size_split).items()
                                    if k not in ("SIZE_VERSION", "units", "estimate_pair", "bundle_advice")})
        self.write("f.py", "x = 1\n" * 60)
        self.commit()
        with patch.object(planner, "size_split", old_ss):
            st = planner.stamp(str(self.repo), "main")
            self.assertEqual((st["actual_pair"]["version"], st["actual_pair"]["code"], st["actual_pair"]["units"]),
                             (1, 60, 0.4))
        # Changing size_split's shared ratios moves review-gate's translated boundaries and split_band with no copy.
        with patch.object(planner.size_split, "CODE_RATIO", 2.0), patch.object(planner.size_split, "TEST_RATIO", 5):
            b = planner.translated_boundaries(one=100, xhigh=1000)
            self.assertEqual((b["one"]["text"], b["xhigh"]["text"]), ("200/500", "2,000/5,000"))
            self.assertEqual(planner.split_band(180, 450), "lt100")

    def test_s3_weekly_budget_replay_never_changes_the_review(self):
        # R6: replay one diff across every weekly reading (normal, tight by %, tight by pace, tight without reset,
        # lowest, fleet room, absent) and across ordinary, gated and floor paths — the review never changes.
        files = [(j, "") for j in JUDGES] + [("modules/regatta/hooks/common.py", "x\n"),
                                             ("modules/wharf/hooks/live.py", "x = 1\n")]
        self.base({"autofinish_exclude": ["modules/wharf/hooks/", "modules/wharf/bin/review-gate"]}, files)
        readings = (
            (None, []),
            ((20.0, 30.0, 10, 80, 0.2), []),
            ((45.0, 28.6, 10, 80, 0.5), []),
            ((85.0, 85.7, 10, 80, 0.1), []),
            ((85.0, None, 10, 80, 0.1), []),
            ((95.0, 85.7, 10, 80, 0.1), []),
            ((99.0, 50.0, 10, 80, 0.0), ["acct-room"]),
        )
        for path, lines in (("free.py", 40), ("free.py", 200), ("free.py", 1500),
                            ("modules/wharf/hooks/live.py", 200), ("modules/wharf/bin/review-gate", 40)):
            self.git("checkout", "-qB", "claude/test/small", "main")
            self.write(path, "x = 2\n" * lines)
            self.commit()
            seen = []
            for wk, room in readings:
                with patch.object(planner, "week", return_value=wk), \
                        patch.object(planner, "fleet_room", return_value=room):
                    p = planner.plan(str(self.repo), "main")
                seen.append((p["tier"], p["reviewer"], p["code_review"], p["lane"]["name"],
                             p["lane"]["round_cap"], p["review_road"]))
            self.assertEqual(len({json.dumps(s, sort_keys=True) for s in seen}), 1, (path, lines, seen))

    def test_s3_brief_parsing_and_unestimated_seed_freeze(self):
        # CommonMark code fences: inner info-string or 4-space lines never close an outer fence; 4-space snippets
        # and inline triple-backtick spans never open an unclosed fence that swallows column-0 headers.
        self.assertEqual(planner._parse_estimate_header(
            "Task: fix\nTier: worker\n\n```markdown\n```python\nEstimate: code=999 tests=999\n```\n```\n"),
            (None, False))
        self.assertEqual(planner._parse_estimate_header(
            "Task: fix\n```\n    ```\nEstimate: code=999 tests=999\n```\n"), (None, False))
        self.assertEqual(planner._parse_estimate_header(
            "Task: fix\n    ```python\n    | quoted\nEstimate: code=40 tests=80\nTier: worker\n"), ((40, 80), True))
        self.assertEqual(planner._parse_estimate_header(
            "Task: fix ```Estimate:``` parser\n```foo``` bar\nEstimate: code=40 tests=80\n"), ((40, 80), True))
        # Course step brief shapes: Backlog:, Task: Build, bare Steps: + Task:, Markdown links, multi-Steps:, /.../docs/.
        self.git("checkout", "-q", "main")
        self.write("docs/c.md",
                   "# Plan\n\n## Action plan\n\n"
                   "- **S1 — a** · session `worker` | project `repo` · lines: 200 · test_lines: 120 · status: not started\n"
                   "- **S2 — b** · session `worker` | project `repo` · lines: 150 · test_lines: 80 · status: not started\n")
        self.commit()
        shapes = (
            ("Task: Build S1 of docs/c.md: sizes\nBacklog: repo:docs/c.md#S1\nTier: worker\n", ("docs/c.md", ["S1"])),
            ("Task: Build S2 of the plan in docs/c.md\nTier: worker\nSteps: S2\n", ("docs/c.md", ["S2"])),
            ("Task: build\nSteps: S1 of [docs/c.md](../c.md)\n", ("docs/c.md", ["S1"])),
            ("Task: build\nSteps: repo:docs/c.md#S1,S2\n", ("docs/c.md", ["S1", "S2"])),
            ("Steps: S1 of docs/c.md\nSteps: S2 of docs/c.md\n", ("docs/c.md", ["S1", "S2"])),
            ("Steps: S1 of /work/checkout/docs/c.md\n", (None, ())),   # made relative by _own_paths first, if ours
            # Further steps past the doc: all of them or none, never the first one's size alone.
            ("Steps: S1 of docs/c.md and S2 of docs/c.md\n", (None, ())),
            ("Steps: docs/c.md#S1 and docs/c.md#S2\n", (None, ())),
            ("Task: Build S1 of docs/c.md, S2 of docs/c.md\n", (None, ())),
            ("Steps: S1 of docs/c.md, S2\n", (None, ())),
            ("Steps: S1 of docs/c.md (R2, R3)\n", ("docs/c.md", ["S1"])),   # ids prose mentions are no steps
            ("Task: build S27 of docs/c.md exactly as its action-plan entry says (read it, R9, S7 and S23 first: x)\n",
             ("docs/c.md", ["S27"])),
            ("Ship: docs/c.md S1, S2 (queued whole by dispatch --ship on 2026-12-19)\n", ("docs/c.md", ["S1", "S2"])),
            ("Ship: docs/c.md S1, and S2\n", ("docs/c.md", ["S1", "S2"])),
            ("Ship: docs/c.md S1 and the rest\n", ("docs/c.md", ["S1"])),
            ("Ship: docs/c.md S1, docs/c.md S2\n", (None, ())),
            ("Ship: `docs/c.md` S1 and `docs/c.md` S2\n", (None, ())),
            ("Ship: docs/c.md S1, then docs/c.md is done\n", ("docs/c.md", ["S1"])),
            ("Backlog: docs/c.md#S1, docs/c.md#S2\n", (None, ())),
            ("Backlog: repo:docs/c.md#S1 and repo:docs/c.md#S2\n", (None, ())),
            ("Backlog: docs/c.md#S1, S2\n", ("docs/c.md", ["S1", "S2"])),
            ("Steps: S1 of docs/c.md\nSteps: S2 of docs/other.md\n", (None, ())),
            ("Task: tidy (the TODO.md item `item-a`)\nBacklog: repo:TODO.md[item-a]\nTier: worker\n", (None, ())),
            # A bare Steps: takes Ship:/Backlog:/Task: Build first, never every .md a Task: line names.
            ("Task: Build S1 of docs/c.md: update rules in AGENTS.md\nBacklog: repo:docs/c.md#S1\nSteps: S1\n",
             ("docs/c.md", ["S1"])),
            ("Task: Fix S1 follow-up in AGENTS.md\nSteps: S1\nShip: docs/c.md S1\n", ("docs/c.md", ["S1"])),
            ("Task: Build S1 of docs/c.md (and clear items in TODO.md)\nSteps: S1\n", ("docs/c.md", ["S1"])),
            # A blank `Steps: ` is no Steps: line; doc-first `Steps: <doc> S<n>` reads as real briefs write it.
            ("Task: Build S1 of docs/c.md\nSteps: \nBacklog: repo:docs/c.md#S1\n", ("docs/c.md", ["S1"])),
            ("Task: Build step S2 of `docs/c.md`\nSteps: docs/c.md S2\n", ("docs/c.md", ["S2"])),
            ("Steps: docs/c.md S1, S2\n", ("docs/c.md", ["S1", "S2"])),
            ("Steps: docs/c.md S1 and then prose\n", (None, ())),
            ("Task: Build step S2 of docs/c.md, as its plan writes it\nTier: worker\n", ("docs/c.md", ["S2"])),
        )
        for text, expected in shapes:
            self.assertEqual(planner._parse_brief_steps(text), expected, text)
        self.git("checkout", "-qB", "claude/test/2026-12-19-bkstep", "main")
        self.write("docs/handoff/2026-12-19-bkstep.md",
                   "Task: Build S1 of docs/c.md: sizes\nBacklog: repo:docs/c.md#S1\nTier: worker\n")
        self.commit()
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["tests"],
                          planner.planned_pair(str(self.repo), "main")["source"]), (80, 120, "plan"))
        # R3: a re-estimate of the step on main after dispatch moves no planned pair (the doc as it stood at dispatch).
        # (the re-estimate and the rebase are committed later than the seed was authored, as they would be live)
        seeded = int(self.git("show", "-s", "--format=%at", "HEAD"))
        later = lambda dt: dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (seeded + dt),
                                GIT_AUTHOR_DATE="@%d +0000" % (seeded + dt))
        self.git("checkout", "-q", "main")
        self.write("docs/c.md", (self.repo / "docs/c.md").read_text().replace("lines: 200 · test_lines: 120",
                                                                            "lines: 900 · test_lines: 100"))
        self.git("add", "-A")
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "re-estimate"], env=later(500), check=True)
        self.git("checkout", "-q", "claude/test/2026-12-19-bkstep")
        pp = planner.planned_pair(str(self.repo), "main")
        self.assertEqual((pp["code"], pp["tests"], pp["source"]), (80, 120, "plan"))
        subprocess.run(["git", "-C", str(self.repo), "rebase", "-q", "main"], env=dict(
            os.environ, GIT_COMMITTER_DATE="@%d +0000" % (seeded + 900)), check=True, capture_output=True)
        pp = planner.planned_pair(str(self.repo), "main")
        self.assertEqual((pp["code"], pp["tests"], pp["source"]), (80, 120, "plan"))
        # The wrap-up removes the brief, then merges a main that changed docs/handoff: the seed still reads.
        self.git("checkout", "-q", "main")
        self.write("docs/handoff/2026-12-18-other.md", "Task: other\n")
        self.git("add", "-A")
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "other"], env=later(1000), check=True)
        self.git("checkout", "-q", "claude/test/2026-12-19-bkstep")
        self.git("rm", "-q", "docs/handoff/2026-12-19-bkstep.md")
        self.commit()
        self.git("merge", "-q", "--no-edit", "--no-ff", "main")
        pp = planner.planned_pair(str(self.repo), "main")
        self.assertEqual((pp["code"], pp["tests"], pp["source"]), (80, 120, "plan"))
        # A receipt's carried brief (a --next chain) reads at the commit that wrote it where a pin's history holds
        # it, never at a pin's post-merge fork (main re-estimated S1 after dispatch); else it is unknown.
        head = self.git("rev-parse", "HEAD")
        s1 = "Task: Build S1 of docs/c.md: sizes\nBacklog: repo:docs/c.md#S1\nTier: worker\n"
        real_peer = planner.peer

        def receipt(pin):
            ev = {"branch": "claude/test/2026-12-19-bkstep", "tip": head, "raw": pin, "brief_tip": pin,
                  "older_tip": None, "brief_path": "docs/handoff/2026-12-20-bkstep.md", "intent": "Task: S2\n",
                  "older": [], "carried": [["docs/handoff/2026-12-19-bkstep.md", s1]]}
            stub = SimpleNamespace(prepared_evidence=lambda repo: ev)
            return patch.object(planner, "peer", lambda name, as_name: stub if name == "build-review"
                                else real_peer(name, as_name))
        with receipt(head):
            pp = planner.planned_pair(str(self.repo), "main")
        self.assertEqual((pp["code"], pp["tests"], pp["source"]), (80, 120, "plan"))
        s1 = s1.replace("sizes", "other words")   # a text no seed in a pinned history or HEAD wrote
        with receipt(self.git("rev-parse", "main")):
            pp = planner.planned_pair(str(self.repo), "main")
        self.assertEqual((pp["code"], pp["tests"], pp["source"]), (None, None, None))
        self.assertIsNone(planner._dispatch_doc(str(self.repo), "main", None, "docs/c.md", None))
        # R3: an unestimated dispatch seed brief freezes planned_pair at None across post-dispatch edits/reseeds.
        self.git("checkout", "-qB", "claude/test/2026-12-19-unest", "main")
        self.write("docs/handoff/2026-12-19-unest.md", "Task: Fix issue\nTier: worker\n")
        self.commit()
        self.write("docs/handoff/2026-12-19-unest.md",
                   "Task: Fix issue\nEstimate: code=900 tests=900\nSteps: S1 of docs/c.md\nTier: worker\n")
        self.write("f.py", "x = 1\n" * 200)
        self.commit()
        self.assertEqual(planner.planned_pair(str(self.repo), "main"),
                         {"version": 1, "code": None, "tests": None, "units": None, "source": None})

    def _prep(self, br, rel, intent, carried=()):
        """A preparation as landingready writes it: pin HEAD (raw, the pins file's line), drop the brief, curate onto
        main, and leave the receipt and -raw; returns raw."""
        raw = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/build-intent/" + raw, raw)
        common = Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "claude"
        common.mkdir(parents=True, exist_ok=True)
        with open(common / "pins", "a") as f:
            f.write("2026-12-20 %s refs/build-intent/%s %s\n" % (raw, raw, br))
        self.git("rm", "-q", rel)
        self.commit()
        self.git("branch", "-f", br + "-raw", raw)
        self.git("reset", "-q", "--soft", "main")
        self.git("commit", "-qm", "curated")
        tip = self.git("rev-parse", "HEAD")
        gd = Path(self.git("rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir(parents=True, exist_ok=True)
        (gd / "landing-brief.md").write_text(intent)
        receipt = {"branch": br, "tip": tip, "raw": raw, "backup": br + "-raw", "base": "main",
                   "base_tip": self.git("rev-parse", "main"), "remote_before": tip, "brief_path": rel,
                   "brief_tip": raw, "brief": str(gd / "landing-brief.md"), "intent": intent, "older": [],
                   "older_tip": raw, "carried": [list(c) for c in carried], "phase": "published"}
        (gd / "landing-ready.json").write_text(json.dumps(receipt))
        return raw

    def test_s3_planned_pair_reads_only_a_seed(self):
        # R3: a Course step's doc is read at the seed (the commit adding the brief, no Stood-By: trailer), never at a
        # restore's or a fix round's parent; a seed found in the branch's pinned histories stands for them.
        self.git("checkout", "-q", "main")
        line = "- **S%s — a** · session `worker` | project `repo` · lines: %d · test_lines: %d · status: not started\n"
        self.write("docs/c.md", "# Plan\n\n## Action plan\n\n" + line % ("1", 200, 120))
        self.commit()
        pair = lambda: (lambda pp: (pp["code"], pp["tests"], pp["source"]))(planner.planned_pair(str(self.repo), "main"))
        # A capped round's restore, then a fix round's prepare, with the step re-estimated on the branch.
        br, rel = "claude/test/2026-12-19-rst", "docs/handoff/2026-12-19-rst.md"
        seed = "Task: Build S1 of docs/c.md\nSteps: S1 of docs/c.md\nTier: worker\n"
        self.git("checkout", "-qB", br, "main")
        self.write(rel, seed)
        self.commit()
        self.write("docs/c.md", "# Plan\n\n## Action plan\n\n" + line % ("1", 900, 100))
        self.write("f.py", "f = 1\n")
        self.commit()
        self.assertEqual(pair(), (80, 120, "plan"))
        self._prep(br, rel, seed)
        self.assertEqual(pair(), (80, 120, "plan"))
        self.write(rel, seed)
        self.git("add", "-A")
        self.git("commit", "-qm", "Docs: restore the dispatch brief for a stopped build\n\nStood-By: build-review end")
        self.assertEqual(pair(), (80, 120, "plan"))
        fix = seed + "\n## Build fix round\n\nfindings\n"
        self.write(rel, fix)
        self.write("f.py", "f = 2\n")
        self.commit()
        self._prep(br, rel, fix)
        self.assertEqual(pair(), (80, 120, "plan"))
        common = Path(self.git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "claude"
        (common / "pins").write_text("")   # the seed's pin pruned: unknown, never the restore's parent (800/100)
        self.assertEqual(pair(), (None, None, None))
        # A --next chain whose first step's seed its own prepare curated away: the carried brief finds that seed.
        br, rel1, rel2 = "claude/test/2026-12-19-chn", "docs/handoff/2026-12-19-chn.md", "docs/handoff/2026-12-20-chn.md"
        s1, s2 = seed, "Task: Build S2 of docs/c.md\nTier: worker\n"
        self.git("checkout", "-qB", br, "main")
        self.write(rel1, s1)
        self.commit()
        self.write("g.py", "g = 1\n")
        self.commit()
        self._prep(br, rel1, s1)
        self.write(rel2, s2)
        self.write("g.py", "g = 2\n")
        self.commit()
        self._prep(br, rel2, s2, carried=[(rel1, s1)])
        self.assertEqual(pair(), (80, 120, "plan"))
        # A seed that adds its step to the doc in the same commit reads the doc in that commit.
        self.git("checkout", "-qB", "claude/test/2026-12-19-sdoc", "main")
        self.write("docs/handoff/2026-12-19-sdoc.md", "Task: Build S7 of docs/c.md\nSteps: S7 of docs/c.md\n")
        self.write("docs/c.md", (self.repo / "docs/c.md").read_text() + line % ("7", 100, 40))
        self.commit()
        self.assertEqual(pair(), (60, 40, "plan"))
        # /finish's session then recreates a fix-round brief (its subject no seed's, no trailer) after curating and
        # rebasing onto a main that re-estimated the step: still unknown, never the rebased tip's 800/100.
        self.git("checkout", "-q", "main")
        self.write("docs/c.md", "# Plan\n\n## Action plan\n\n" + line % ("1", 900, 100))
        self.commit("re-estimate")
        self.git("checkout", "-q", "claude/test/2026-12-19-rst")
        self.git("rebase", "-q", "main")
        self.write("docs/handoff/2026-12-21-rst.md", seed + "\n## Fix round\n\nfindings\n")
        self.commit("Docs: rst's landing fix round brief")
        self.assertFalse(planner._is_seed(str(self.repo), self.git("rev-parse", "HEAD"),
                                          re.compile(r"^docs/handoff/\d{4}-\d{2}-\d{2}-rst\.md$")))
        self.assertEqual(pair(), (None, None, None))
        # A restore of an edited `Estimate:` brief on a host holding no receipt, -raw or pin of its seed: unknown,
        # never the edited 900/900 (the seed's 60/140 is not here to read).
        self.git("checkout", "-qB", "claude/test/2026-12-19-xh", "main")
        self.write("docs/handoff/2026-12-19-xh.md", "Task: fix\nEstimate: code=900 tests=900\nTier: worker\n")
        self.commit("Docs: restore the dispatch brief for a stopped build\n\nStood-By: dispatch fire")
        self.assertEqual(pair(), (None, None, None))
        self.write("docs/handoff/2026-12-20-xh.md", "Task: fix\nEstimate: code=60 tests=140\nTier: worker\n")
        self.commit("Docs: xh's brief, written by hand")   # no seed's subject: unknown too, failing closed
        self.assertEqual(pair(), (None, None, None))

    def test_s3_rebased_seed_reads_doc_as_authored(self):
        # R3: a rebased seed reads its Course doc as the base stood when the seed was authored, with the branch's own
        # edits up to the seed merged in (a seed's `Routed:` line, a pre-seed re-size); main's later re-estimate never.
        line = "- **S1 — a** · session `worker` | project `repo` · lines: %d · test_lines: %d · status: not started\n"
        self.git("checkout", "-q", "main")
        self.write("docs/c.md", "# Plan\n\n## Action plan\n\n" + line % (200, 120) + "\nOrder: S1.\n")
        self.commit()
        pair = lambda: (lambda pp: (pp["code"], pp["tests"], pp["source"]))(planner.planned_pair(str(self.repo), "main"))
        t0 = int(self.git("show", "-s", "--format=%at", "HEAD"))
        at = lambda dt: dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (t0 + dt), GIT_AUTHOR_DATE="@%d +0000" % (t0 + dt))

        def commit_at(dt, msg):
            self.git("add", "-A")
            subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", msg], env=at(dt), check=True)

        def reestimate_and_rebase(br, dt):
            self.git("checkout", "-q", "main")
            self.write("docs/c.md", (self.repo / "docs/c.md").read_text().replace("lines: 200 · test_lines: 120",
                                                                                "lines: 900 · test_lines: 100"))
            commit_at(dt, "re-estimate")
            self.git("checkout", "-q", br)
            subprocess.run(["git", "-C", str(self.repo), "rebase", "-q", "main"], check=True, capture_output=True,
                           env=dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (t0 + dt + 100)))
        # The seed writes its `Routed:` line into the doc beside the brief (pickup seed's route_docs).
        self.git("checkout", "-qB", "claude/test/2026-12-19-rb", "main")
        self.write("docs/handoff/2026-12-19-rb.md", "Task: Build S1 of docs/c.md\nSteps: S1 of docs/c.md\n")
        self.write("docs/c.md", (self.repo / "docs/c.md").read_text() + "Routed: S1 → rb\n")
        commit_at(100, "Seed: rb")
        self.assertEqual(pair(), (80, 120, "plan"))
        reestimate_and_rebase("claude/test/2026-12-19-rb", 500)
        self.assertEqual(pair(), (80, 120, "plan"))
        # A branch commit re-sizes the step before its seed (a seed beside a run's tip): the branch's size stands.
        self.git("checkout", "-q", "main")
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.git("checkout", "-qB", "claude/test/2026-12-19-pre", "main")
        self.write("docs/c.md", (self.repo / "docs/c.md").read_text().replace("lines: 200 · test_lines: 120",
                                                                            "lines: 300 · test_lines: 150"))
        commit_at(50, "a run's re-size")
        self.write("docs/handoff/2026-12-19-pre.md", "Task: Build S1 of docs/c.md\nSteps: S1 of docs/c.md\n")
        commit_at(100, "Seed: pre")
        self.assertEqual(pair(), (150, 150, "plan"))
        self.git("checkout", "-q", "main")
        self.write("u.py", "u = 1\n")
        commit_at(500, "unrelated")
        self.git("checkout", "-q", "claude/test/2026-12-19-pre")
        subprocess.run(["git", "-C", str(self.repo), "rebase", "-q", "main"], check=True, capture_output=True,
                       env=dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (t0 + 600)))
        self.assertEqual(pair(), (150, 150, "plan"))
        # A front matter nested past the recursion limit reads unknown; a planned-pair read that raises leaves plan
        # standing with the pair unknown (an observational stamp never costs the plan).
        self.git("checkout", "-qB", "claude/test/2026-12-19-deep", "main")
        self.write("docs/d.md", "---\nx: " + "[" * 3000 + "]" * 3000 + "\n---\n# Plan\n")
        self.write("docs/handoff/2026-12-19-deep.md", "Task: Build S1 of docs/d.md\nSteps: S1 of docs/d.md\n")
        self.commit()
        self.assertEqual(pair(), (None, None, None))
        with patch.object(planner, "planned_pair", side_effect=RecursionError("deep")):
            p = planner.plan(str(self.repo), "main")
        self.assertEqual((p["planned_pair"]["code"], p["planned_pair"]["source"]), (None, None))

    def test_s3_landing_review_seed_shapes(self):
        # The landing review's shapes (2026-12-22), each a planned pair that must never come from main's later copy.
        row = "- **%s — a** · session `worker` | project `repo` · lines: %s · test_lines: %d · status: not started\n"
        doc = lambda *rows: "# Plan\n\n## Action plan\n\n" + "".join(row % r for r in rows) + "\nOrder: S1.\n"
        brief = "Task: Build S1 of docs/c.md\nSteps: S1 of docs/c.md\n"
        pair = lambda: (lambda pp: (pp["code"], pp["tests"], pp["source"]))(planner.planned_pair(str(self.repo), "main"))
        t0 = int(self.git("show", "-s", "--format=%at", "HEAD"))
        at = lambda dt: dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % (t0 + dt), GIT_AUTHOR_DATE="@%d +0000" % (t0 + dt))

        def run(dt, *args):
            subprocess.run(["git", "-C", str(self.repo), *args], env=at(dt), check=True, capture_output=True)

        def put(dt, msg, **files):
            for name, text in files.items():
                self.write({"doc": "docs/c.md", "work": "w.py"}.get(name, "docs/handoff/2026-12-19-%s.md" % name), text)
            self.git("add", "-A")
            run(dt, "commit", "-qm", msg)

        self.git("checkout", "-q", "main")
        start = self.git("rev-parse", "HEAD").strip()
        # A seed beside a source branch that lands first, main re-estimating after: the doc new on the source, or
        # re-sized there; with the trailer (either shape) or without it (the new doc) the rebased pair is unknown.
        for n, (on_main, trailer) in enumerate(((False, True), (False, False), (True, True))):
            self.git("checkout", "-q", "main")
            self.git("reset", "-q", "--hard", start)
            if on_main:
                put(10, "plan", doc=doc(("S1", 200, 120)))
            self.git("checkout", "-qB", "src", "main")
            put(20, "source", doc=doc(("S1", 300, 150)))
            sha = self.git("rev-parse", "HEAD").strip()
            topic = "side%d" % n
            self.git("checkout", "-qB", "claude/test/2026-12-19-" + topic, "src")
            put(100, "Seed: x" + ("\n\nSeeded-From: src " + sha if trailer else ""), **{topic: brief})
            self.assertEqual(pair(), (150, 150, "plan"), topic)
            self.git("checkout", "-q", "main")
            run(300, "merge", "-q", "--no-ff", "-m", "land src", "src")
            put(500, "re-estimate", doc=doc(("S1", 900, 100)))
            self.git("checkout", "-q", "claude/test/2026-12-19-" + topic)
            run(600, "rebase", "-q", "--onto", "main", sha)
            self.assertEqual(pair(), (None, None, None), topic)
        # A trailered seed is judged by its trailer, not its dates: amended on the sha it names it reads its own tree;
        # rebased onto its source's later tip it is unknown, also where main moved before the seeding (the merge base,
        # src's fork, then looks like an older base).
        for n, main_moved in enumerate((False, True)):
            topic = "tip%d" % n
            self.git("checkout", "-q", "main")
            self.git("reset", "-q", "--hard", start)
            put(10, "plan", doc=doc(("S1", 200, 120)))
            self.git("checkout", "-qB", "src", "main")
            put(20, "source", doc=doc(("S1", 300, 150)))
            sha = self.git("rev-parse", "HEAD").strip()
            if main_moved:
                self.git("checkout", "-q", "main")
                put(30, "unrelated", work="u = 1\n")
            self.git("checkout", "-qB", "claude/test/2026-12-19-" + topic, "src")
            put(100, "Seed: x\n\nSeeded-From: src " + sha, **{topic: brief})
            run(160, "commit", "-q", "--amend", "--no-edit", "--date=@%d +0000" % (t0 + 100))
            self.assertEqual(pair(), (150, 150, "plan"), topic)
            self.git("checkout", "-q", "src")
            put(200, "source re-estimate", doc=doc(("S1", 900, 100)))
            self.git("checkout", "-q", "claude/test/2026-12-19-" + topic)
            run(300, "rebase", "-q", "--onto", "src", sha)
            self.assertEqual(pair(), (None, None, None), topic)
        # A fix-round brief under a session's own `Brief: ` subject is no seed, pickup's opening words included.
        self.git("checkout", "-q", "main")
        self.git("reset", "-q", "--hard", start)
        put(10, "plan", doc=doc(("S1", 200, 120)))
        old = self.git("rev-parse", "HEAD").strip()
        put(50, "re-estimate", doc=doc(("S1", 900, 100)))
        self.git("checkout", "-qB", "claude/test/2026-12-19-fixr", "main")
        put(100, "work", work="w = 1\n")
        put(200, "Brief: the landing review's fix round for fixr", fixr=brief)
        self.assertEqual(pair(), (None, None, None))
        run(200, "commit", "-q", "--amend", "-m", "Brief: the next step of fixr (the manager's fix round)")
        self.assertEqual(pair(), (None, None, None))
        # The branch's first commit too, where no earlier work already makes it a later step.
        self.git("checkout", "-qB", "claude/test/2026-12-19-fixr1", "main")
        put(200, "Brief: the next step of fixr1 (the manager's fix round)", fixr1=brief)
        self.assertEqual(pair(), (None, None, None))
        # pickup's own next-step brief is one.
        self.git("checkout", "-qB", "claude/test/2026-12-19-nxt", "main")
        put(200, "Brief: the next step of nxt (pickup brief)", nxt=brief)
        self.assertEqual(pair(), (800, 100, "plan"))
        # A seed moved onto a main older than its own, across a re-estimate, never reads that older estimate.
        self.git("checkout", "-qB", "claude/test/2026-12-19-back", "main")
        put(200, "Seed: back", back=brief)
        self.assertEqual(pair(), (800, 100, "plan"))
        run(300, "rebase", "-q", "--onto", old, "main")
        self.assertEqual(pair(), (None, None, None))
        # A seed made on a main one re-estimate behind, then amended with no rebase, looks the same: unknown too. Where
        # main's doc did not change in between, it keeps its own base's size.
        self.git("checkout", "-qB", "claude/test/2026-12-19-amend", old)
        put(100, "Seed: amend", amend=brief)
        self.assertEqual(pair(), (80, 120, "plan"))
        run(160, "commit", "-q", "--amend", "--no-edit", "--date=@%d +0000" % (t0 + 100))
        self.assertGreater(*(int(x) for x in self.git("show", "-s", "--format=%ct %at", "HEAD").split()))
        self.assertEqual(pair(), (None, None, None))
        self.git("checkout", "-q", "main")
        stale = self.git("rev-parse", "HEAD").strip()
        put(80, "unrelated", work="u = 2\n")
        self.git("checkout", "-qB", "claude/test/2026-12-19-amend2", stale)
        put(100, "Seed: amend2", amend2=brief)
        run(160, "commit", "-q", "--amend", "--no-edit", "--date=@%d +0000" % (t0 + 100))
        self.assertEqual(pair(), (800, 100, "plan"))
        # A malformed sibling row costs the brief's own step nothing; its own malformed row still reads unknown.
        self.git("checkout", "-q", "main")
        put(700, "sibling", doc=doc(("S1", 200, 120), ("S2", "~300", 40)))
        self.git("checkout", "-qB", "claude/test/2026-12-19-sib", "main")
        put(800, "Seed: sib", sib=brief)
        self.assertEqual(pair(), (80, 120, "plan"))
        self.git("checkout", "-qB", "claude/test/2026-12-19-sib2", "main")
        put(800, "Seed: sib2", sib2=brief.replace("S1", "S2"))
        self.assertEqual(pair(), (None, None, None))

    def test_s3_chained_branch_and_foreign_doc(self):
        # A chain's planned pair is its first step's or unknown, never a later step's; its scope is not judged.
        row = "- **%s — a** · session `worker` | project `repo` · lines: %d · test_lines: 0 · status: not started\n"
        pair = lambda: (lambda pp: (pp["code"], pp["tests"], pp["source"]))(planner.planned_pair(str(self.repo), "main"))
        scope = lambda: planner.plan(str(self.repo), "main")["scope_check"]
        unknown, first = (None, None, None), (100, 0, "plan")
        self.git("checkout", "-q", "main")
        self.write("docs/c.md", "# Plan\n\n## Action plan\n\n" + row % ("S1", 100) + row % ("S2", 40) + "\nOrder: S1.\n")
        self.commit("plan")

        def seed(topic, dated, step, msg):
            self.write("docs/handoff/%s-%s.md" % (dated, topic), "Task: b\nSteps: %s of docs/c.md\n" % step)
            self.commit(msg)
        br = "claude/test/2026-12-19-ch"
        self.git("checkout", "-qB", br, "main")
        seed("ch", "2026-12-19", "S1", "Seed: ch")
        seeded = self.git("rev-parse", "HEAD")
        self.write("a.py", "a = 1\n" * 102)
        self.commit("S1 built")
        self.assertEqual((pair(), scope()), (first, False))
        self.write("a.py", "a = 1\n" * 400)
        self.commit("S1 overbuilt")
        self.assertIs(scope(), True)   # one step past its plan is what the scope check is for
        seed("ch", "2026-12-20", "S2", "Brief: the next step of ch (pickup brief)")
        self.assertEqual((pair(), scope()), (first, None))
        # S1 curated with no brief left, S2 briefed after it, on a host with no receipt: the pins' seed, else unknown.
        self.git("reset", "-q", "--soft", "main")
        self.git("reset", "-q", "--", "docs/handoff")
        self.git("commit", "-qm", "S1 curated")
        self.git("clean", "-qfd", "docs/handoff")
        curated = self.git("rev-parse", "HEAD")
        pins = Path(self.git("rev-parse", "--absolute-git-dir")) / "claude/pins"
        pins.parent.mkdir(parents=True, exist_ok=True)
        for msg in ("Brief: the next step of ch (pickup brief)", "Seed: the next stage of ch (pickup next)"):
            self.git("reset", "-q", "--hard", curated)
            seed("ch", "2026-12-20", "S2", msg)
            self.assertEqual(pair(), unknown, msg)
            pins.write_text("1 %s x %s\n" % (seeded, br))
            self.assertEqual((pair(), scope()), (first, None), msg)
            # Only the later step's own tip still pinned, here and as a rebase leaves it: no plan of the whole branch.
            pins.write_text("1 %s x %s\n" % (self.git("rev-parse", "HEAD"), br))
            self.assertEqual((pair(), scope()), (unknown, False), msg)
            self.git("commit", "-q", "--amend", "--no-edit", "--date=@1 +0000")
            self.assertEqual((pair(), scope()), (unknown, False), msg)
            pins.unlink()
        # A receipt that is there but torn says so and reads unknown, where the branch does not start at its own seed.
        torn = pins.parent / "landing-ready.json"
        torn.write_text('{"branch": "cl')
        pins.write_text("1 %s x %s\n" % (seeded, br))
        with patch("sys.stderr", new_callable=io.StringIO) as err:
            self.assertEqual(pair(), unknown)
        self.assertIn("receipt does not read", err.getvalue())
        self.git("checkout", "-qB", "claude/test/2026-12-19-own", "main")
        seed("own", "2026-12-19", "S1", "Seed: own")
        self.assertEqual(pair(), first)
        torn.unlink()
        # A lane that does not read costs stamp() its own fields, never the pair.
        with patch.object(planner, "lane", side_effect=SystemExit("unread")):
            got = planner.stamp(str(self.repo), "main")
        self.assertEqual((got["planned_pair"]["code"], got["band"], got["review_road"]), (100, None, None))
        # A seed beside another branch's unlanded build: the diff carries that build, so its scope is not judged.
        self.git("checkout", "-qB", "src", "main")
        self.write("s.py", "s = 1\n" * 300)
        self.commit("source build")
        self.git("checkout", "-qB", "claude/test/2026-12-19-bes", "src")
        seed("bes", "2026-12-19", "S1", "Seed: bes\n\nSeeded-From: src " + self.git("rev-parse", "src"))
        self.assertEqual((pair(), scope()), (first, None))
        # An absolute path counts as this repo's doc only inside its checkout or a worktree of it.
        for n, (path, want) in enumerate((("/work/repo/", first), ("file:///work/repo/", first),
                                          ("/work/repo/.claude/" + "worktrees/x/", first), ("/work/other/", unknown),
                                          ("/work/other-repo/", unknown), ("/work/repo/sub/", unknown))):
            topic = "abs%d" % n
            self.git("checkout", "-qB", "claude/test/2026-12-19-" + topic, "main")
            self.write("docs/handoff/2026-12-19-%s.md" % topic, "Steps: S1 of %sdocs/c.md\n" % path)
            self.commit("Seed: " + topic)
            self.assertEqual(pair(), want, path)

    def test_s3_plan_reads_the_base_merge_stamps(self):
        # A local main behind origin/main: plan sizes the branch alone, on the road the merge's stamp then records.
        self.git("checkout", "-q", "main")
        behind = self.git("rev-parse", "HEAD").strip()
        self.write("landed.py", "x = 1\n" * 1600)
        self.commit("a landing")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-qB", "claude/test/2026-12-19-lag", "main")
        self.git("update-ref", "refs/heads/main", behind)
        self.write("docs/handoff/2026-12-19-lag.md", "Task: t\nEstimate: code=80 tests=120\n")
        self.write("w.py", "w = 1\n" * 60)
        self.commit("Seed: lag")
        p = planner.plan(str(self.repo), "main")
        road = planner.stamp(str(self.repo), planner.resolve_base(str(self.repo), "main"))["review_road"]
        self.assertEqual((p["actual_pair"]["code"], p["tier"], p["scope_check"]), (62, "small", False))
        self.assertEqual(p["review_road"], road)

    def test_s3_scope_read_that_raises_costs_no_plan(self):
        # A diff past its pair, then a brief commit whose raw message is not UTF-8: the scope check is not judged,
        # the pair and the plan stand.
        self.git("checkout", "-qB", "claude/test/2026-12-19-raw", "main")
        self.write("docs/handoff/2026-12-19-raw.md", "Task: t\nEstimate: code=10 tests=10\n")
        self.commit()
        self.write("w.py", "w = 1\n" * 300)
        self.write("docs/handoff/2026-12-20-raw.md", "Task: a fix round\n")
        self.git("add", "-A")
        raw = ("tree %s\nparent %s\nauthor t <t@t> 1766500000 +0000\ncommitter t <t@t> 1766500000 +0000\n\n" % (
            self.git("write-tree"), self.git("rev-parse", "HEAD"))).encode() + b"Docs: caf\xe9 round\n"
        sha = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-t", "commit", "-w", "--stdin"], input=raw,
                             check=True, capture_output=True).stdout.decode().strip()
        self.git("update-ref", "HEAD", sha)
        p = planner.plan(str(self.repo), "main")
        self.assertEqual((p["planned_pair"]["code"], p["planned_pair"]["source"], p["scope_check"]), (10, "brief", None))

    def test_s3_non_utf8_gated_path_is_loggable(self):
        # A gated or floor path that is not UTF-8 stamps with replacement characters: the log line is still written.
        odd = "hooks/caf\udce9.py"
        road = {"name": "full", "floor": odd, "gated": odd}
        stamped = planner._decision_road(None, "main", (1, 0), road, odd, 100, 1000, None, "finish",
                                         "claude", "claude")[-1]
        for key in ("floor", "gated"):
            self.assertEqual(stamped[key], "hooks/caf\ufffd.py")
            stamped[key].encode("utf-8")

    def test_s3_principal_road_and_stamp_isolation(self):
        # merge's --principal reaches stamp()'s review_road as plan --principal plans it.
        self.write("f.py", "x = 1\n" * 50)
        self.commit()
        plan_road = planner.plan(str(self.repo), "main", principal=True)["review_road"]
        st = planner.stamp(str(self.repo), "main", principal=True)["review_road"]
        self.assertEqual((st["why"], st["reviewer"], st["code_review"]),
                         (plan_road["why"], plan_road["reviewer"], plan_road["code_review"]))
        self.assertEqual(st["why"], "principal")
        self.assertEqual(planner.stamp(str(self.repo), "main")["review_road"]["why"], "size")
        # A later read that raises (a non-UTF-8 base workflow.json) leaves the lane's band and pair standing.
        self.git("checkout", "-q", "main")
        (self.repo / ".claude").mkdir(exist_ok=True)
        (self.repo / ".claude/workflow.json").write_bytes(b'{"autofinish_exclude": ["caf\xe9/"]}\n')
        self.commit()
        self.git("checkout", "-qB", "claude/test/latin", "main")
        self.write("g.py", "x = 1\n" * 50)
        self.commit()
        st = planner.stamp(str(self.repo), "main")
        self.assertEqual((st["band"], st["actual_pair"]["code"]), ("lt100", 50))
        self.assertIsNone(st["review_road"])

    def test_s3_prepared_brief_recovery_floors_and_skipped_head(self):
        # Prepared branch flows: pre-prepare edit + Round 2 briefless -raw, post-prepare fix-round brief,
        # /finish Step 8 curation, and vendor-handover (/finish Step 11.1) rebase all retain dispatch planned_pair.
        br = "claude/test/2026-12-19-prep"
        rel = "docs/handoff/2026-12-19-prep.md"
        base_tip = self.git("rev-parse", "main")
        self.git("checkout", "-qB", br, "main")
        self.write(rel, "Task: fix\nEstimate: code=60 tests=140\nTier: worker\n")
        self.commit()
        edited = "Task: fix\nEstimate: code=900 tests=900\nTier: worker\n"
        self.write(rel, edited)
        self.write("f.py", "x = 1\n" * 40)
        self.commit()
        brief_tip = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/build-intent/" + brief_tip, brief_tip)
        self.git("reset", "-q", "--hard", "main")
        self.write("f.py", "x = 1\n" * 40)
        self.commit()
        p1 = self.git("rev-parse", "HEAD")
        self.write("f.py", "x = 1\n" * 45)
        self.commit()
        r2_raw = self.git("rev-parse", "HEAD")
        self.git("branch", "-f", br + "-raw", r2_raw)
        self.git("reset", "-q", "--soft", "main")
        self.git("commit", "-qm", "curated round 2")
        p2 = self.git("rev-parse", "HEAD")
        gd = Path(self.git("rev-parse", "--absolute-git-dir")) / "claude"
        gd.mkdir(parents=True, exist_ok=True)
        (gd / "landing-brief.md").write_text(edited)
        receipt = {"branch": br, "tip": p2, "raw": r2_raw, "backup": br + "-raw", "base": "main", "base_tip": base_tip,
                   "remote_before": p1, "brief_path": rel, "brief_tip": brief_tip, "brief": str(gd / "landing-brief.md"),
                   "intent": edited, "older": [], "older_tip": None, "carried": [], "phase": "published"}
        (gd / "landing-ready.json").write_text(json.dumps(receipt))
        self.assertEqual(planner.planned_pair(str(self.repo), "main")["code"], 60)
        # `build-review end` restores the edited brief onto HEAD after Round 2's prepare: still the dispatch pair.
        self.write(rel, edited)
        self.commit("Docs: restore the dispatch brief for a stopped build\n\nStood-By: build-review end")
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["tests"]), (60, 140))
        self.git("reset", "-q", "--hard", p2)
        # Post-prepare fix-round brief committed onto HEAD reads prepared_behind first.
        self.write("docs/handoff/2026-12-20-prep.md", "Task: fix round\nEstimate: code=888 tests=888\nTier: worker\n")
        self.commit("Docs: prep's landing fix round brief")
        self.assertEqual(planner.planned_pair(str(self.repo), "main")["code"], 60)
        # /finish Step 8 curation (briefless -raw != ev["raw"] and rewritten HEAD) retains 60/140.
        self.git("rm", "-q", "docs/handoff/2026-12-20-prep.md")
        self.commit()
        self.git("branch", "-f", br + "-raw", "HEAD")
        self.git("reset", "-q", "--soft", "main")
        self.git("commit", "-qm", "finish curated")
        self.assertEqual(planner.planned_pair(str(self.repo), "main")["code"], 60)
        # Vendor handover (no -raw branch) + /finish Step 11.1 rebase onto moved main retains 60/140.
        self.git("branch", "-D", "-q", br + "-raw")
        self.git("checkout", "-q", "main")
        self.write("upstream.py", "u = 1\n")
        self.commit()
        self.git("checkout", "-q", br)
        self.git("rebase", "-q", "main")
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["tests"]), (60, 140))
        # A fix-round brief /finish commits after its curation and rebase (receipt tip off history) keeps 60/140.
        self.write("docs/handoff/2026-12-21-prep.md", "Task: fix round\nTier: worker\n")
        self.commit("Docs: prep's landing fix round brief")
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["tests"]), (60, 140))
        # A fresh seed that starts the branch again is its own estimate, never the older loop's receipt, even while
        # the older loop's `-raw` (which holds its seed) still stands.
        self.git("branch", "-f", br + "-raw", brief_tip)
        self.git("checkout", "-qB", br, "main")
        self.write("docs/handoff/2026-12-22-prep.md", "Task: fix\nEstimate: code=10 tests=20\nTier: worker\n")
        self.commit()
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["tests"]), (10, 20))
        # ... and once the wrap-up removes that fresh brief, the older loop's leftover receipt still stands for nothing.
        self.git("rm", "-q", "docs/handoff/2026-12-22-prep.md")
        self.write("g.py", "g = 1\n")
        self.commit()
        self.assertEqual((planner.planned_pair(str(self.repo), "main")["code"],
                          planner.planned_pair(str(self.repo), "main")["tests"]), (10, 20))
        # Floor paths outside base GATED_KEYS (.claude/workflow.json, JUDGES, autofinish_leaks, primary review_xhigh)
        # plan xhigh effort and stamp review_road.why == "floor".
        files = [(j, "") for j in JUDGES] + [("modules/regatta/hooks/common.py", "x\n"),
                                             ("modules/wharf/hooks/leak.py", "x = 1\n"),
                                             ("modules/wharf/hooks/prim.py", "x = 1\n")]
        self.base({"autofinish_leaks": ["modules/wharf/hooks/leak.py"]}, files)
        for path in (".claude/workflow.json", "modules/wharf/bin/review-gate", "modules/wharf/hooks/leak.py"):
            self.git("checkout", "-qB", "claude/test/small", "main")
            self.write(path, '{"autofinish_leaks": ["modules/wharf/hooks/leak.py"]}\n' if path.endswith(".json") else "x = 2\n" * 10)
            self.commit()
            p = planner.plan(str(self.repo), "main")
            self.assertEqual((p["gated"], p["path_top"], p["reviewer"]["effort"], p["code_review"]["level"],
                              p["review_road"]["why"], p["review_road"]["reviewer"], p["review_road"]["code_review"]),
                             (None, True, "xhigh", "xhigh", "floor", "xhigh", "xhigh"), path)
        wt = self.scratch / "prim-wt"
        self.git("checkout", "-qB", "claude/test/small", "main")
        self.git("worktree", "add", "-qb", "claude/test/prim", str(wt), "HEAD")
        self.write(".claude/workflow.json", json.dumps({"review_xhigh": ["modules/wharf/hooks/prim.py"]}))
        (wt / "modules/wharf/hooks/prim.py").write_text("x = 2\n" * 10)
        for args in (("add", "modules/wharf/hooks/prim.py"), ("commit", "-qm", "prim")):
            subprocess.run(["git", "-C", str(wt), *args], check=True, capture_output=True)
        p = planner.plan(str(wt), "main")
        self.assertEqual((p["path_top"], p["reviewer"]["effort"], p["code_review"]["level"], p["review_road"]["why"]),
                         (True, "xhigh", "xhigh", "floor"))
        # skipped() logs no "head", so build-review.gate_heads(..., "finish") ignores skipped rows.
        covers = self.scratch / "covers-ok"
        covers.write_text("#!/bin/sh\necho 'covered: stub'\n")
        covers.chmod(0o755)
        glog = self.scratch / "logs/skip-gate.jsonl"
        with patch.object(planner, "covers_tool", return_value=str(covers)), \
                patch.dict(os.environ, {"REVIEW_GATE_LOG": str(glog)}):
            self.assertEqual(planner.skipped(str(wt), "build-reviewed clean", base="main"), 0)
            row = json.loads(glog.read_text().splitlines()[-1])
            self.assertNotIn("head", row)
            brm = load_br("lane_skip_br")
            self.assertEqual(brm.gate_heads(self.repo.name, "claude/test/prim", "finish"), [])

if __name__ == "__main__":
    unittest.main()
