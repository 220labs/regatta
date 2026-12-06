"""Exercise the real Linux routing policy and its PR/nightly workflow consumers offline."""
import copy
import json
import os
import runpy
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
CI = ROOT / ".github/ci"
ROUTING = runpy.run_path(str(CI / "linux-routing.py"))
BASE = ["self-hosted", "Linux", "linux-share"]


class LinuxRouting(unittest.TestCase):
    def setUp(self):
        self.committed_policy = json.loads((CI / "linux-fast.json").read_text())
        self.policy = copy.deepcopy(self.committed_policy)
        # Keep checking both modes after the real switch is turned off, without a test edit.
        self.policy["enabled"] = True
        self.ids = [line.split("#", 1)[0].strip() for line in (CI / "linux-ids").read_text().splitlines()]
        self.ids = [i for i in self.ids if i]

    def rows(self, base=BASE, ids=None):
        return ROUTING["include_rows"](self.ids if ids is None else ids, json.dumps(base), self.policy, set(self.ids))

    def test_only_heavy_suites_match_the_fast_pool(self):
        # Synthetic inventory with the brief's label topology; no runner API or live change.
        # the expected set and labels come from the policy itself, its one home (the brief)
        fast = {v.lower() for v in BASE + self.policy["labels"]}
        slow = {v.lower() for v in BASE + (self.policy.get("rest_labels") or ["X64"])}
        overrides = {r["id"]: json.loads(r["runs_on"]) for r in self.rows()}
        heavy = set(self.policy["suites"])
        self.assertEqual(set(overrides), set(self.ids) if self.policy.get("rest_labels") else heavy)
        for suite in self.ids:
            labels = {v.lower() for v in overrides.get(suite, BASE)}
            # a heavy suite's labels match only the fast pool's runners; with rest_labels, a light suite's only
            # the slow pool's (x64-light: the fast pool is the heavy suites' alone)
            self.assertEqual(labels <= fast, suite in heavy or not self.policy.get("rest_labels"), suite)
            self.assertEqual(labels <= slow, suite not in heavy, suite)

    def test_scoping_gives_rows_only_to_listed_ids(self):
        self.policy["rest_labels"] = []
        self.assertEqual([r["id"] for r in self.rows(ids=["wharf", "atlas"])], ["wharf"])
        self.assertEqual(self.rows(ids=["atlas"]), [])
        self.assertEqual(self.rows(ids=["helm-ask-old", "keel-dlist", "atlas"]), [])
        self.policy["rest_labels"] = ["X64"]
        self.assertEqual([r["id"] for r in self.rows(ids=["wharf", "atlas"])], ["wharf", "atlas"])
        self.assertEqual([r["id"] for r in self.rows(ids=["atlas"])], ["atlas"])
        # never a row for an id outside the list, light or heavy
        for ids in (["atlas"], ["wharf"], ["wharf", "atlas"]):
            self.assertLessEqual({r["id"] for r in self.rows(ids=ids)}, set(ids))

    def test_committed_policy_frees_light_and_shard_jobs(self):
        self.assertEqual(self.committed_policy.get("rest_labels", []), [])
        for shard in ("helm-ask-old", "helm-ask-new", "helm-ships", "helm-rest",
                      "keel-dlist", "keel-side", "keel-rest"):
            self.assertIn(shard, self.ids)
            self.assertNotIn(shard, self.committed_policy["suites"])

    def test_rest_labels_send_light_suites_to_their_own_pool(self):
        self.policy["rest_labels"] = ["X64"]
        light = next(i for i in self.ids if i not in self.policy["suites"])
        heavy = self.policy["suites"][0]
        got = {r["id"]: json.loads(r["runs_on"]) for r in self.rows(ids=[heavy, light])}
        self.assertEqual(got, {heavy: BASE + self.policy["labels"], light: BASE + ["X64"]})
        # a lane already naming X64 keeps its list as it is, no label twice, a heavy suite's included
        self.assertEqual(json.loads(self.rows(BASE + ["x64"], ids=[light])[0]["runs_on"]), BASE + ["x64"])
        self.assertEqual(json.loads(self.rows(BASE + ["X64"], ids=[heavy])[0]["runs_on"]), BASE + ["X64"])
        # the key absent reads as empty: light suites keep the bare lane
        del self.policy["rest_labels"]
        self.assertEqual([r["id"] for r in self.rows(ids=[heavy, light])], [heavy])
        self.policy["rest_labels"] = ["X64"]
        # the one switch still undoes both pools
        self.policy["enabled"] = False
        self.assertEqual(self.rows(), [])

    def test_single_switch_restores_every_base_runner(self):
        self.policy["enabled"] = False
        self.assertEqual(self.rows(), [])

    def test_hosted_images_and_unset_variable_keep_the_fallback(self):
        for base in ("ubuntu-latest", ["ubuntu-latest"], "ubuntu-24.04"):
            with self.subTest(base=base):
                self.assertEqual(self.rows(base), [])
        self.assertEqual(ROUTING["include_rows"](self.ids, "", self.policy, set(self.ids)), [])

    def test_a_label_list_without_the_self_hosted_word_is_a_lane(self):
        # ci-provider reads any label list as a self-hosted runner's, so the pick may write one without the word
        lane = ["Linux", "linux-share"]
        heavy = self.policy["suites"][0]
        light = next(i for i in self.ids if i not in self.policy["suites"])
        want = {heavy: lane + self.policy["labels"]}
        if self.policy.get("rest_labels"):
            want[light] = lane + self.policy["rest_labels"]
        self.assertEqual({r["id"]: json.loads(r["runs_on"]) for r in self.rows(lane, ids=[heavy, light])}, want)

    def test_an_older_pr_head_without_the_helper_runs_on_the_lane(self):
        # check-linux's workflow comes from the merge commit, its checkout from the head: a head forked before
        # this routing holds no helper, and its trigger must not fail after the pending status
        jobs = yaml.safe_load((ROOT / ".github/workflows/check-linux.yml").read_text())["jobs"] \
            if (ROOT / ".github/workflows/check-linux.yml").exists() else None
        if jobs is None:
            self.skipTest("the public twin has no private PR workflow")
        step = next(s for s in jobs["trigger"]["steps"] if "linux-routing.py" in s.get("run", ""))
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "output"
            env = dict(os.environ, CI_LINUX_RUNS_ON=json.dumps(BASE), IDS=json.dumps(self.ids), GITHUB_OUTPUT=str(out))
            subprocess.run(["bash", "-e", "-c", step["run"]], cwd=temp, env=env, check=True, capture_output=True,
                           text=True, timeout=30)
            self.assertEqual(out.read_text(), "include=[]\n")

    def test_preserves_lane_capabilities_and_case_insensitive_labels(self):
        base = ["SELF-HOSTED", "Linux", "linux-share", "extra-capability", "arm64"]
        self.assertTrue(all(json.loads(r["runs_on"]) == base for r in self.rows(base)))

    def test_bad_configuration_fails_instead_of_widening(self):
        for key, value in (("enabled", "true"), ("suites", ["unknown"]), ("labels", []),
                           ("suites", ["wharf", "wharf"]), ("labels", ["ARM64", "arm64"]),
                           ("labels", ["ARM64", "fast"]), ("labels", ["linux-share"]),
                           ("rest_labels", ["arm64"]), ("rest_labels", ["slow"]), ("rest_labels", "X64"),
                           ("rest_labels", ["X64", "x64"])):
            with self.subTest(key=key, value=value):
                policy = copy.deepcopy(self.policy)
                policy[key] = value
                with self.assertRaises(ValueError):
                    ROUTING["include_rows"](self.ids, json.dumps(BASE), policy, set(self.ids))
        for raw in ("not-json", "null", "{}", "[]", '["self-hosted", 7]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                ROUTING["include_rows"](self.ids, raw, self.policy, set(self.ids))

    def test_cli_failure_emits_no_matrix(self):
        env = dict(os.environ, CI_LINUX_RUNS_ON="not-json")
        result = subprocess.run(["python3", str(CI / "linux-routing.py"), json.dumps(self.ids)],
                                env=env, capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("linux-routing:", result.stderr)

    def test_empty_include_keeps_the_workflows_id_axis(self):
        # An empty include adds nothing to the id axis; it must never become the matrix itself.
        # Execute the actual planning steps with both S2 undo/light-only cases, offline.
        workflows = [(ROOT / ".github/workflows/check.yml", "nightly-plan", "nightly-linux", "routing")]
        pr = ROOT / ".github/workflows/check-linux.yml"
        if pr.exists():
            workflows.append((pr, "trigger", "suite", "include"))
        light = [i for i in self.ids if i not in self.policy["suites"]]
        self.assertGreater(len(light), 1)
        for path, plan, job, output in workflows:
            jobs = yaml.safe_load(path.read_text())["jobs"]
            matrix = jobs[job]["strategy"]["matrix"]
            self.assertEqual(set(matrix), {"id", "include"})
            self.assertEqual(matrix["id"], "${{ fromJSON(needs.%s.outputs.ids) }}" % plan)
            self.assertEqual(matrix["include"], "${{ fromJSON(needs.%s.outputs.routing || '[]') }}" % plan)
            step = next(s for s in jobs[plan]["steps"] if "linux-routing.py" in s.get("run", ""))
            for enabled, ids in ((True, light), (False, self.ids)):
                with self.subTest(workflow=path.name, enabled=enabled), tempfile.TemporaryDirectory() as temp:
                    tree = Path(temp)
                    ci = tree / ".github/ci"
                    ci.mkdir(parents=True)
                    for name in ("linux-routing.py", "linux-ids"):
                        shutil.copyfile(CI / name, ci / name)
                    # The nightly gets its axis from share.sh; its partition is covered by test_shards.sh.
                    (ci / "share.sh").write_text(
                        '#!/bin/sh\n[ "$#" = 1 ] && [ "$1" = linux-ids ] || exit 64\nprintf "%s\\n" "$IDS"\n')
                    policy = dict(self.committed_policy, enabled=enabled, rest_labels=[])
                    (ci / "linux-fast.json").write_text(json.dumps(policy))
                    result_file = tree / "output"
                    env = dict(os.environ, CI_LINUX_RUNS_ON=json.dumps(BASE), IDS=json.dumps(ids),
                               GITHUB_OUTPUT=str(result_file))
                    result = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=tree, env=env,
                                            capture_output=True, text=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    values = dict(line.split("=", 1) for line in result_file.read_text().splitlines())
                    self.assertEqual(json.loads(values[output]), [])
                    if plan == "nightly-plan":
                        self.assertEqual(json.loads(values["ids"]), ids)
                    # The id axis above still supplies one job per requested id, all on the lane fallback.
                    self.assertEqual(jobs[job]["runs-on"],
                                     '${{ fromJSON(matrix.runs_on || vars.CI_LINUX_RUNS_ON || \'"ubuntu-latest"\') }}')

    def test_workflows_use_the_same_policy_without_changing_caps_or_job_names(self):
        pr = ROOT / ".github/workflows/check-linux.yml"
        # each job keeps the caps main gave it: 70/60, the queue halves 120/110 (queue-halves, 2026-12-02); routing
        # changes neither
        caps = ("${{ startsWith(matrix.id, 'wharf-runs-queue') && 120 || 70 }}",
                "${{ startsWith(matrix.id, 'wharf-runs-queue') && 110 || 60 }}")
        workflows = [(ROOT / ".github/workflows/check.yml", "nightly-plan", "nightly-linux", "routing") + caps]
        if pr.exists():   # the public twin has no private PR workflow
            workflows.append((pr, "trigger", "suite", "include") + caps)
        for path, plan, job, output, job_cap, step_cap in workflows:
            with self.subTest(workflow=path.name):
                jobs = yaml.safe_load(path.read_text())["jobs"]
                suite = jobs[job]
                self.assertEqual(suite["name"], job + " (${{ matrix.id }})")
                self.assertEqual(suite["timeout-minutes"], job_cap)
                self.assertIn(step_cap, [s.get("timeout-minutes") for s in suite["steps"]])
                self.assertEqual(suite["runs-on"], '${{ fromJSON(matrix.runs_on || vars.CI_LINUX_RUNS_ON || \'"ubuntu-latest"\') }}')
                self.assertEqual(suite["strategy"]["matrix"]["include"],
                                 "${{ fromJSON(needs.%s.outputs.routing || '[]') }}" % plan)
                step = next(s for s in jobs[plan]["steps"] if "linux-routing.py" in s.get("run", ""))
                self.assertEqual(step["env"]["CI_LINUX_RUNS_ON"], "${{ vars.CI_LINUX_RUNS_ON }}")
                self.assertEqual(jobs[plan]["outputs"]["routing"], "${{ steps.%s.outputs.%s }}" % (step["id"], output))
                if job == "suite":
                    self.assertEqual(step["if"], "steps.plan.outputs.road == 'actions'")
                for base in ("", json.dumps(BASE)):
                    with tempfile.TemporaryDirectory() as temp:
                        result_file = Path(temp) / "output"
                        env = dict(os.environ, CI_LINUX_RUNS_ON=base, IDS=json.dumps(self.ids), GITHUB_OUTPUT=str(result_file))
                        subprocess.run(["bash", "-e", "-c", step["run"]], cwd=ROOT, env=env,
                                       check=True, capture_output=True, text=True, timeout=30)
                        values = dict(line.split("=", 1) for line in result_file.read_text().splitlines())
                        expected = self.rows() if base and self.committed_policy["enabled"] else []
                        self.assertEqual(json.loads(values[output]), expected)


if __name__ == "__main__":
    unittest.main()
