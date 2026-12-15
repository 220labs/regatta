#!/usr/bin/env python3
"""S31's target matrix and shared builds, entirely on stand-ins."""
from __future__ import annotations

import functools
import json
import sys
import types
import unittest
from pathlib import Path

import test_shakedown as S

R, CLI, MOD = S.R, S.CLI, S.MOD
ROADS = ("claude", "codex", "agy")
BUILDS = ["build-" + road for road in ROADS]


def builds_fixture():
    fx = S.green_fixture()
    for road in ROADS:
        fx["node"]["seed-build " + road] = "seeded"
        fx["node"]["start-build " + road] = "the launcher claims it merged"
        fx["truth"]["build.%s.merged" % road] = True
        fx["truth"]["build.%s.file" % road] = True
    return fx


class TargetTests(unittest.TestCase):
    setUp = S.ShakedownTests.setUp
    write_fixture = S.ShakedownTests.write_fixture
    run_cli = functools.partialmethod(S.ShakedownTests.run_cli, smokes_only=False)

    def test_matrix_roads_and_queue_ownership(self):
        for target in R.TARGET_NAMES:
            with self.subTest(target=target):
                r = self.run_cli("list", "--target", target, "--json")
                self.assertEqual(r.returncode, 0, r.stderr)
                rows = json.loads(r.stdout)
                expected = ["builder-check", "cli-versions", *BUILDS] if target == "live" else ["provision", "install", "queue", *BUILDS]
                self.assertEqual([s["name"] for s in rows], expected)
                for row in rows:
                    self.assertEqual(set(row["why_not"]), set(R.TARGET_NAMES) - set(row["targets"]))
        self.assertEqual([t for t in R.TARGET_NAMES if R.load_target(t).QUEUE_HOME == "production"], ["live"])
        self.assertIn("bridge", R.load_target("node").RED_DESTINATION)
        self.assertIn("bridge", R.load_target("env").RED_DESTINATION)
        self.assertIn("directly", R.load_target("live").RED_DESTINATION)
        with self.assertRaises(R.TargetError):
            R.load_target("../node")

    def test_prototype_rules_reject_invalid_declarations(self):
        base = dict(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node", "env"],
                    WHY_NOT={"live": "test hosts only"}, drive=lambda n, r: None, expect=lambda t, r: [])
        for changes in ({"TARGETS": []}, {"TARGETS": ["unknown"]}, {"TARGETS": ["node", "node"]},
                        {"WHY_NOT": {}}, {"WHY_NOT": {"live": " "}},
                        {"WHY_NOT": {"live": "excluded", "node": "also excluded"}}):
            with self.subTest(changes=changes), self.assertRaises(R.ScenarioError):
                R.validate_scenario(Path("10-probe.py"), types.SimpleNamespace(**dict(base, **changes)))
        all_targets = types.SimpleNamespace(**dict(base, TARGETS=list(R.TARGET_NAMES), WHY_NOT={}))
        for name in R.NEVER_LIVE:
            with self.subTest(name=name), self.assertRaisesRegex(R.ScenarioError, "never run"):
                R.validate_scenario(Path("10-%s.py" % name), all_targets)
        for name in BUILDS:
            with self.assertRaisesRegex(R.ScenarioError, "every target"):
                R.validate_scenario(Path("40-%s.py" % name), types.SimpleNamespace(**base))

    def test_explicit_unsupported_selection_refuses_before_drive(self):
        r = self.run_cli("run", "--target", "live", "--only", "queue", "--dry-run")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("unavailable on target live", r.stderr)
        self.assertEqual(list(self.state.iterdir()), [])
        queue = CLI.resolve_scenarios(MOD / "scenarios", "queue")[0][2]
        driver = R.FixtureNode({})
        result = R.run_scenarios([("queue", queue)], driver, R.FixtureTruth({}), {"target": "live"})
        self.assertEqual(result[0]["verdict"], "blocked")
        self.assertEqual(driver.ran, [])

    def test_unimplemented_targets_refuse_without_reading_node_config_or_writing(self):
        for target, step in (("env", "S32"),):
            for flags in ((), ("--dry-run",)):
                r = self.run_cli("run", "--target", target, *flags)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(step, r.stderr)
                self.assertEqual(list(self.state.iterdir()), [])
                self.assertEqual(list(self.cfg.iterdir()), [])

    def test_each_build_uses_only_the_target_interface_and_ground_truth(self):
        for target in R.TARGET_NAMES:
            scenarios = [(n, m) for n, _, m in CLI.resolve_scenarios(MOD / "scenarios", ",".join(BUILDS), target)]
            fx = builds_fixture()
            driver, truth = R.FixtureNode(fx["node"]), R.FixtureTruth(fx["truth"])
            result = R.run_scenarios(scenarios, driver, truth, {"target": target})
            self.assertEqual([r["verdict"] for r in result], ["green"] * 3)
            self.assertEqual(driver.ran, [cmd + road for road in ROADS for cmd in ("seed-build ", "start-build ")])
            for name, mod in scenarios:
                road = name.removeprefix("build-")
                # A launcher's text never decides the verdict, nor does a merge without the expected file.
                for key in ("merged", "file"):
                    wrong = dict(fx["truth"], **{"build.%s.%s" % (road, key): False})
                    red = R.run_scenarios([(name, mod)], driver, R.FixtureTruth(wrong), {"target": target})
                    self.assertEqual(red[0]["verdict"], "red", (target, road, key))
                for kind in ("blocked", "transport"):
                    blocked_driver = R.FixtureNode({"seed-build " + road: {kind: "no host or login"}})
                    blocked = R.run_scenarios([(name, mod)], blocked_driver, truth, {"target": target})
                    self.assertEqual(blocked[0]["verdict"], "blocked")
                    self.assertNotIn("start-build " + road, blocked_driver.ran)

    def test_default_node_runs_all_six_and_command_target_overrides_fixture(self):
        fx = builds_fixture()
        fx["run"]["target"] = "live"
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("6 green, 0 red, 0 blocked", r.stdout)
        report = self.run_cli("report", "--json")
        self.assertEqual(json.loads(report.stdout)["run"]["target"], "node")

    def test_reports_statuses_and_bug_names_are_separate_per_target(self):
        fx = builds_fixture()
        fx["truth"]["build.claude.file"] = False
        path = self.write_fixture(fx)
        for target in R.TARGET_NAMES:
            r = self.run_cli("run", "--target", target, "--only", "build-claude", "--fixture", str(path))
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("Status: `shakedown/%s`" % target, r.stdout)
            self.assertIn("To file: `sd-%s-" % target[0], r.stdout)
        for target in R.TARGET_NAMES:
            for args in ((), ("--run", fx["run"]["id"])):
                report = self.run_cli("report", "--target", target, "--json", *args)
                self.assertEqual(report.returncode, 0, report.stderr)
                run = json.loads(report.stdout)["run"]
                self.assertEqual(run["target"], target)
                self.assertEqual(run["status_context"], "shakedown/" + target)
                self.assertEqual(run["red_destination"], R.load_target(target).RED_DESTINATION)
        env_report = CLI.runs_dir(self.state / "shakedown", "env") / fx["run"]["id"] / "report.md"
        wrong = self.run_cli("report", "--target", "node", "--file", str(env_report))
        self.assertEqual(wrong.returncode, 2, wrong.stderr)
        self.assertIn("report target is env", wrong.stderr)
        right = self.run_cli("report", "--target", "env", "--file", str(env_report))
        self.assertEqual(right.returncode, 0, right.stderr)

    def test_legacy_node_report_and_missing_target_history(self):
        dest = self.state / "shakedown" / "runs" / "sd-old"
        R.write_report(dest, {"id": "sd-old"}, [])
        old = self.run_cli("report", "--json")
        self.assertEqual(old.returncode, 0, old.stderr)
        for target in ("env", "live"):
            r = self.run_cli("report", "--target", target)
            self.assertEqual(r.returncode, 2)

    def test_node_build_roads_block_until_their_implementation_steps(self):
        node = R.load_target("node")
        driver = node.Driver("guest", "unused", self.cfg, self.state)
        for road in ROADS:
            with self.assertRaisesRegex(R.Blocked, "S5|S9"):
                driver.seed_build(road, {})
        self.assertEqual(driver.ran, [])

    def test_bare_node_run_leaves_out_unbuilt_roads(self):
        # A bare real run selects only the roads node has built (none before S5/S9), so three green smokes
        # still exit 0 and no placeholder's limit check can drop a --keep guest; --only and list see all six.
        scenarios = CLI.module_root() / "scenarios"
        self.assertEqual(R.load_target("node").ROADS_BUILT, ())
        bare = CLI.resolve_scenarios(scenarios, None, "node", built_roads_only=True)
        self.assertEqual([row[0] for row in bare], ["provision", "install", "queue"])
        typed = CLI.resolve_scenarios(scenarios, "build-claude", "node", built_roads_only=True)
        self.assertEqual([row[0] for row in typed], ["build-claude"])
        listed = CLI.resolve_scenarios(scenarios, None, "node")
        self.assertEqual([row[0] for row in listed], ["provision", "install", "queue", *BUILDS])
        r = self.run_cli("run", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("scenarios: provision, install, queue\n", r.stdout)

    def test_lone_markdown_report_prints_unverified(self):
        lone = self.case_dir / "kept" / "report.md"
        lone.parent.mkdir(parents=True)
        lone.write_text("# kept report\n", encoding="utf-8")
        r = self.run_cli("report", "--file", str(lone))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "# kept report\n")
        typed = self.run_cli("report", "--target", "node", "--file", str(lone))
        self.assertEqual(typed.returncode, 2)
        self.assertIn("could not read report target", typed.stderr)

    def test_no_selected_scenario_is_a_refusal(self):
        scenarios = self.case_dir / "scenarios"
        scenarios.mkdir()
        (scenarios / "10-env-only.py").write_text(
            "NEEDS=[]\nTIMEOUT_MIN=0\nSPENDS=[]\nTARGETS=['env']\n"
            "WHY_NOT={'node': 'not needed', 'live': 'not needed'}\n"
            "def drive(n,r): pass\ndef expect(t,r): return []\n", encoding="utf-8")
        r = self.run_cli("run", "--target", "node", "--scenarios-dir", str(scenarios), "--dry-run")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("no scenarios support target node", r.stderr)

    def test_target_run_keeps_unattended_refusal(self):
        path = self.write_fixture(builds_fixture())
        for target in R.TARGET_NAMES:
            r = self.run_cli("run", "--target", target, "--fixture", str(path),
                             env_extra={"REGATTA_UNATTENDED": "1"})
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("refused under REGATTA_UNATTENDED", r.stderr)
        self.assertEqual(list(self.state.iterdir()), [])


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TargetTests))
    sys.exit(0 if result.wasSuccessful() else 1)
