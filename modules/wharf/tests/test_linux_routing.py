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


def init_git_repo(root):
    git = ["git", "-C", str(root), "-c", "user.name=Test", "-c", "user.email=t@t"]
    subprocess.run(git + ["init", "-q", "-b", "main"], check=True, timeout=30)
    return git


class LinuxRouting(unittest.TestCase):
    def setUp(self):
        self.committed_policy = json.loads((CI / "linux-fast.json").read_text(encoding="utf-8"))
        self.policy = copy.deepcopy(self.committed_policy)
        # Keep checking both modes after the real switch is turned off, without a test edit.
        self.policy["enabled"] = True
        self.ids = [line.split("#", 1)[0].strip() for line in (CI / "linux-ids").read_text(encoding="utf-8").splitlines()]
        self.ids = [i for i in self.ids if i]
        self.caps = ROUTING["load_capabilities"](CI / "linux-capabilities")

    def plan(self, base=BASE, ids=None, policy=None, caps=None, policy_known=None, routing_var=""):
        raw = base if isinstance(base, str) else json.dumps(base)
        return ROUTING["plan_rows"](
            self.ids if ids is None else ids,
            raw,
            self.policy if policy is None else policy,
            set(self.ids),
            capabilities=self.caps if caps is None else caps,
            policy_known=policy_known,
            routing_var=routing_var,
        )

    def rows(self, base=BASE, ids=None, **kw):
        rows, warning = self.plan(base=base, ids=ids, **kw)
        self.assertIsNone(warning)
        return rows

    def bare(self, ids=None, base=BASE):
        encoded = json.dumps(base)
        return [{"id": i, "runs_on": encoded} for i in (self.ids if ids is None else ids)]

    def test_wharf_shards_keep_full_coverage_and_failure_status(self):
        script = ROOT / "modules/wharf/tests/check.sh"
        listed = subprocess.run(["/bin/bash", str(script), "--list-shards"],
                                capture_output=True, text=True, check=True, timeout=10).stdout
        shards = [line.split("\t")[0] for line in listed.splitlines()]
        self.assertEqual(shards, ["checkpoint", "review", "tools"])
        members = [part for line in listed.splitlines() for part in line.split("\t")[1].split()]
        self.assertEqual(len(members), len(set(members)))
        for shard in shards:
            self.assertIn("wharf-" + shard, self.ids)
            self.assertIn("wharf-" + shard, self.committed_policy["suites"])
        self.assertNotIn("wharf", self.ids)
        routed = subprocess.run(["/bin/bash", str(CI / "share.sh"), "ids"],
                                capture_output=True, text=True, check=True, timeout=30).stdout
        for shard in shards:
            self.assertIn("wharf-" + shard + "\tbash modules/wharf/tests/check.sh --shard " + shard,
                          routed.splitlines())

        with tempfile.TemporaryDirectory() as temp:
            t = Path(temp)
            module, commands, trace = t / "wharf", t / "commands", t / "trace"
            (module / "tests").mkdir(parents=True)
            (module / "bin").mkdir()
            (t / "regatta" / "tests" / "lib").mkdir(parents=True)
            commands.mkdir()
            shutil.copyfile(script, module / "tests/check.sh")
            shutil.copyfile(ROOT / "modules/regatta/tests/lib/suite.sh", t / "regatta/tests/lib/suite.sh")
            for source in script.parent.glob("*.sh"):
                if source.name != "check.sh":
                    (module / "tests" / source.name).touch()
            (module / "bin/made-up-wharf-tool").touch()
            stubs = {
                "bash": '#!/bin/sh\nn=$(basename "$1")\nprintf "%s\\n" "$n" >> "$WHARF_TEST_TRACE"\n'
                        '[ "${WHARF_TEST_FAIL:-}" != "$n" ]\n',
                "claude": '#!/bin/sh\nprintf "plugin\\n" >> "$WHARF_TEST_TRACE"\n',
                "python3": '#!/bin/sh\n[ "$1" != -B ] || shift\ncase "$1" in\n'
                           '*/regatta/bin/regatta) printf "names\\n" >> "$WHARF_TEST_TRACE"; '
                           'printf "%s/libexec/pr\\n" "$WHARF_TEST_MODULE" ;;\n'
                           '*) basename "$1" >> "$WHARF_TEST_TRACE" ;;\nesac\n',
            }
            for name, text in stubs.items():
                p = commands / name
                p.write_text(text)
                p.chmod(0o755)
            env = dict(os.environ, PATH=str(commands) + os.pathsep + os.environ["PATH"],
                       WHARF_TEST_TRACE=str(trace), WHARF_TEST_MODULE=str(module), WHARF_TEST_FAIL="")

            def run(args=(), fail=""):
                trace.write_text("")
                result = subprocess.run(["/bin/bash", str(module / "tests/check.sh"), *args],
                                        env=dict(env, WHARF_TEST_FAIL=fail), capture_output=True,
                                        text=True, timeout=15)
                return result.returncode, trace.read_text().splitlines()

            rc, full = run()
            self.assertEqual(rc, 0)
            combined = []
            for shard in shards:
                rc, selected = run(["--shard", shard])
                self.assertEqual(rc, 0)
                if shard == "checkpoint":
                    self.assertEqual(selected, ["test_checkpoint.sh"])
                combined.extend(selected)
            self.assertCountEqual(combined, full)
            self.assertEqual(len(full), len(set(full)))
            self.assertEqual(run(["--shard", "missing"]), (2, []))
            rc, selected = run(["--shard", "tools"], fail="test_quality.sh")
            self.assertEqual(rc, 1)
            self.assertEqual(selected[-1], "test_sync_worktrees.py")

    def test_committed_policy_and_capabilities_vocabulary(self):
        self.assertIn(self.committed_policy.get("labels"), (["ARM64"], ["linux-heavy"]))
        self.assertIn(self.committed_policy.get("rest_labels", []), ([], ["X64"], ["linux-light"]))
        self.assertEqual(self.caps, {"linux-heavy", "linux-light"})
        for shard in ("helm-ask-old", "helm-ask-new", "helm-ships", "helm-rest",
                      "keel-dlist", "keel-side", "keel-rest"):
            self.assertIn(shard, self.ids)
            self.assertNotIn(shard, self.committed_policy["suites"])

    def test_only_heavy_suites_match_the_fast_pool_and_every_id_gets_a_row(self):
        fast = {v.lower() for v in BASE + self.policy["labels"]}
        slow = {v.lower() for v in BASE + (self.policy.get("rest_labels") or ["X64"])}
        got = self.rows()
        self.assertEqual([r["id"] for r in got], self.ids)
        overrides = {r["id"]: json.loads(r["runs_on"]) for r in got}
        heavy = set(self.policy["suites"])
        for suite in self.ids:
            labels = {v.lower() for v in overrides[suite]}
            self.assertEqual(labels <= fast, suite in heavy or not self.policy.get("rest_labels"), suite)
            self.assertEqual(labels <= slow, suite not in heavy, suite)

    def test_capability_routing_for_linux_heavy_and_bare_lane(self):
        policy = dict(self.policy, labels=["linux-heavy"], rest_labels=[])
        heavy = policy["suites"][0]
        light = next(i for i in self.ids if i not in policy["suites"])
        got = {r["id"]: json.loads(r["runs_on"]) for r in self.rows(ids=[heavy, light], policy=policy)}
        self.assertEqual(got, {heavy: BASE + ["linux-heavy"], light: BASE})
        # Capability attaches even when the base lane already pins an architecture (no second arch added).
        pinned = BASE + ["x64"]
        got_pinned = {r["id"]: json.loads(r["runs_on"]) for r in self.rows(base=pinned, ids=[heavy, light], policy=policy)}
        self.assertEqual(got_pinned, {heavy: pinned + ["linux-heavy"], light: pinned})
        # Already present capability is not duplicated (case-insensitive).
        with_cap = BASE + ["LINUX-HEAVY"]
        got_dup = {r["id"]: json.loads(r["runs_on"]) for r in self.rows(base=with_cap, ids=[heavy], policy=policy)}
        self.assertEqual(got_dup, {heavy: with_cap})

    def test_scoping_and_light_only_pr_emit_bare_lane_rows(self):
        self.policy["rest_labels"] = []
        self.assertEqual(
            self.rows(ids=["wharf-tools", "atlas"]),
            [{"id": "wharf-tools", "runs_on": json.dumps(BASE + self.policy["labels"])},
             {"id": "atlas", "runs_on": json.dumps(BASE)}],
        )
        self.assertEqual(self.rows(ids=["atlas"]), self.bare(["atlas"]))
        self.assertEqual(self.rows(ids=["helm-ask-old", "keel-dlist", "atlas"]),
                         self.bare(["helm-ask-old", "keel-dlist", "atlas"]))
        self.policy["rest_labels"] = ["X64"]
        self.assertEqual([r["id"] for r in self.rows(ids=["wharf-tools", "atlas"])], ["wharf-tools", "atlas"])
        self.assertEqual([r["id"] for r in self.rows(ids=["atlas"])], ["atlas"])
        for ids in (["atlas"], ["wharf-tools"], ["wharf-tools", "atlas"]):
            self.assertEqual([r["id"] for r in self.rows(ids=ids)], ids)

    def test_rest_labels_and_switch_off_always_emit_every_id(self):
        self.policy["labels"] = ["ARM64"]
        self.policy["rest_labels"] = ["X64"]
        light = next(i for i in self.ids if i not in self.policy["suites"])
        heavy = self.policy["suites"][0]
        got = {r["id"]: json.loads(r["runs_on"]) for r in self.rows(ids=[heavy, light])}
        self.assertEqual(got, {heavy: BASE + self.policy["labels"], light: BASE + ["X64"]})
        # A lane already naming X64 keeps its list as it is, no second arch added.
        self.assertEqual(json.loads(self.rows(BASE + ["x64"], ids=[light])[0]["runs_on"]), BASE + ["x64"])
        self.assertEqual(json.loads(self.rows(BASE + ["X64"], ids=[heavy])[0]["runs_on"]), BASE + ["X64"])
        # Absent rest_labels keeps light suites on the bare lane.
        del self.policy["rest_labels"]
        self.assertEqual(
            {r["id"]: json.loads(r["runs_on"]) for r in self.rows(ids=[heavy, light])},
            {heavy: BASE + self.policy["labels"], light: BASE},
        )
        # Policy disabled and CI_LINUX_ROUTING=off both emit bare-lane rows for every id.
        self.policy["rest_labels"] = ["X64"]
        self.assertEqual(self.rows(routing_var="off"), self.bare())
        self.assertEqual(self.rows(routing_var="OFF"), self.bare())
        self.policy["enabled"] = False
        self.assertEqual(self.rows(), self.bare())

    def test_hosted_images_and_unset_variable_emit_bare_rows(self):
        for base in ("ubuntu-latest", ["ubuntu-latest"], "ubuntu-24.04"):
            with self.subTest(base=base):
                self.assertEqual(self.rows(json.dumps(base)), self.bare(base=base))
        rows, warning = ROUTING["plan_rows"](self.ids, "", self.policy, set(self.ids), capabilities=self.caps)
        self.assertIsNone(warning)
        self.assertEqual(rows, self.bare(base="ubuntu-latest"))

    def test_a_label_list_without_the_self_hosted_word_is_a_lane(self):
        lane = ["Linux", "linux-share"]
        heavy = self.policy["suites"][0]
        light = next(i for i in self.ids if i not in self.policy["suites"])
        want = {heavy: lane + self.policy["labels"], light: lane + self.policy.get("rest_labels", [])}
        self.assertEqual({r["id"]: json.loads(r["runs_on"]) for r in self.rows(lane, ids=[heavy, light])}, want)

    def test_preserves_lane_capabilities_and_case_insensitive_labels(self):
        base = ["SELF-HOSTED", "Linux", "linux-share", "extra-capability", "arm64"]
        policy = dict(self.policy, labels=["ARM64"], rest_labels=["X64"])
        self.assertEqual(self.rows(base, policy=policy), self.bare(base=base))

    def test_bad_configuration_warns_and_falls_back_to_bare_lane(self):
        bad_cases = (
            ("enabled", "true"), ("suites", ["unknown"]), ("labels", []),
            ("suites", ["wharf-tools", "wharf-tools"]), ("labels", ["ARM64", "arm64"]),
            ("labels", ["ARM64", "fast"]), ("labels", ["linux-share"]),
            ("labels", ["linux-light"]), ("labels", ["ARM64", "linux-heavy"]),
            ("rest_labels", [self.policy["labels"][0].swapcase()]), ("rest_labels", ["slow"]), ("rest_labels", "X64"),
            ("rest_labels", ["X64", "x64"]),
        )
        for key, value in bad_cases:
            with self.subTest(key=key, value=value):
                policy = copy.deepcopy(self.policy)
                policy[key] = value
                rows, warning = self.plan(policy=policy)
                self.assertIsNotNone(warning)
                self.assertEqual(rows, self.bare())
        for raw in ("not-json", "null", "{}", "[]", '["self-hosted", 7]'):
            with self.subTest(raw=raw):
                rows, warning = ROUTING["plan_rows"](self.ids, raw, self.policy, set(self.ids), capabilities=self.caps)
                self.assertIsNotNone(warning)
                self.assertEqual(rows, [{"id": i} for i in self.ids])

    def test_cli_broken_file_unknown_capability_and_light_only_all_exit_zero(self):
        env_base = dict(os.environ, CI_LINUX_RUNS_ON=json.dumps(BASE), CI_LINUX_ROUTING="")
        # Malformed CI_LINUX_RUNS_ON exits 0 with warning and id-only rows.
        res = subprocess.run(["python3", str(CI / "linux-routing.py"), json.dumps(["wharf-tools", "atlas"])],
                             env=dict(env_base, CI_LINUX_RUNS_ON="not-json"),
                             capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 0)
        self.assertEqual(json.loads(res.stdout), [{"id": "wharf-tools"}, {"id": "atlas"}])
        self.assertIn("linux-routing: warning:", res.stderr)

        # Light-only PR exits 0 with the lane plus the committed rest_labels (bare where empty), no warning.
        res = subprocess.run(["python3", str(CI / "linux-routing.py"), json.dumps(["atlas"])],
                             env=env_base, capture_output=True, text=True, timeout=10)
        self.assertEqual(res.returncode, 0)
        self.assertEqual(json.loads(res.stdout),
                         self.bare(["atlas"], base=BASE + (self.committed_policy.get("rest_labels", [])
                                                          if self.committed_policy.get("enabled") else [])))
        self.assertEqual(res.stderr, "")

        # Broken policy file, missing policy file, and unknown capability each warn, emit bare-lane rows, exit 0.
        for label, content in (
            ("broken-json", "{not json"),
            ("missing", None),
            ("unknown-capability", json.dumps(dict(self.policy, labels=["linux-unknown"]))),
        ):
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temp:
                pdir = Path(temp)
                shutil.copyfile(CI / "linux-ids", pdir / "linux-ids")
                shutil.copyfile(CI / "linux-capabilities", pdir / "linux-capabilities")
                if content is not None:
                    (pdir / "linux-fast.json").write_text(content, encoding="utf-8")
                res = subprocess.run(
                    ["python3", str(CI / "linux-routing.py"), json.dumps(["wharf-tools", "atlas"]),
                     "--policy-dir", str(pdir), "--head-ids", str(CI / "linux-ids")],
                    env=env_base, capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(res.returncode, 0)
                self.assertEqual(json.loads(res.stdout), self.bare(["wharf-tools", "atlas"]))
                self.assertIn("linux-routing: warning:", res.stderr)
                # CI_LINUX_ROUTING=off bypasses even a broken/missing policy cleanly with no warning.
                res_off = subprocess.run(
                    ["python3", str(CI / "linux-routing.py"), json.dumps(["wharf-tools", "atlas"]),
                     "--policy-dir", str(pdir), "--head-ids", str(CI / "linux-ids")],
                    env=dict(env_base, CI_LINUX_ROUTING="off"), capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(res_off.returncode, 0)
                self.assertEqual(json.loads(res_off.stdout), self.bare(["wharf-tools", "atlas"]))
                self.assertEqual(res_off.stderr, "")

    def test_pr_step_reads_base_policy_keeps_new_head_shards_and_never_fails(self):
        pr = ROOT / ".github/workflows/check-linux.yml"
        if not pr.exists():
            self.skipTest("the public twin has no private PR workflow")
        jobs = yaml.safe_load(pr.read_text(encoding="utf-8"))["jobs"]
        step = next(s for s in jobs["trigger"]["steps"] if "linux-routing.py" in s.get("run", ""))
        self.assertEqual(step["env"]["BASE"], "${{ github.event.pull_request.base.ref }}")
        self.assertEqual(step["env"]["CI_LINUX_ROUTING"], "${{ vars.CI_LINUX_ROUTING }}")

        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "repo"
            repo.mkdir()
            git = init_git_repo(repo)
            ci = repo / ".github/ci"
            ci.mkdir(parents=True)
            for name in ("linux-routing.py", "linux-ids", "linux-capabilities"):
                shutil.copyfile(CI / name, ci / name)
            base_policy = dict(self.committed_policy, enabled=True, labels=["linux-heavy"], rest_labels=[])
            (ci / "linux-fast.json").write_text(json.dumps(base_policy), encoding="utf-8")
            subprocess.run(git + ["add", "."], check=True, timeout=30)
            subprocess.run(git + ["commit", "-q", "-m", "base"], check=True, timeout=30)
            base_sha = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", base_sha], check=True, timeout=10)

            # PR head tampers with linux-fast.json, linux-capabilities, linux-routing.py, adds a new shard,
            # and splits an existing heavy id (wharf-tools -> wharf-1, wharf-2).
            head_ids = [i for i in self.ids if i != "wharf-tools"] + ["wharf-1", "wharf-2", "brand-new-shard"]
            (ci / "linux-ids").write_text("\n".join(head_ids) + "\n", encoding="utf-8")
            (ci / "linux-fast.json").write_text(json.dumps(dict(base_policy, enabled=False, labels=["tampered"])), encoding="utf-8")
            (ci / "linux-capabilities").write_text("tampered\n", encoding="utf-8")
            (ci / "linux-routing.py").write_text("import sys; sys.exit(99)\n", encoding="utf-8")

            def run_pr_step(ids, routing_var=""):
                out = Path(temp) / "out"
                env = dict(os.environ, BASE="main", CI_LINUX_RUNS_ON=json.dumps(BASE),
                           CI_LINUX_ROUTING=routing_var, IDS=json.dumps(ids), GITHUB_OUTPUT=str(out))
                res = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=repo, env=env,
                                     capture_output=True, text=True, timeout=30)
                self.assertEqual(res.returncode, 0, res.stderr)
                vals = dict(line.split("=", 1) for line in out.read_text(encoding="utf-8").splitlines())
                return json.loads(vals["include"]), res.stderr

            # Base policy governs (wharf-runs-core gets linux-heavy); new head shards get bare lane; head script ignored.
            got, err = run_pr_step(["wharf-runs-core", "wharf-1", "brand-new-shard"])
            self.assertEqual(err, "")
            self.assertEqual(got, [
                {"id": "wharf-runs-core", "runs_on": json.dumps(BASE + ["linux-heavy"])},
                {"id": "wharf-1", "runs_on": json.dumps(BASE)},
                {"id": "brand-new-shard", "runs_on": json.dumps(BASE)},
            ])

            # Light-only PR emits bare-lane rows, never empty include.
            got, err = run_pr_step(["atlas", "brand-new-shard"])
            self.assertEqual(err, "")
            self.assertEqual(got, self.bare(["atlas", "brand-new-shard"]))

            # CI_LINUX_ROUTING=off routes every id onto the bare lane with no commit.
            got, err = run_pr_step(["wharf-runs-core", "atlas"], routing_var="off")
            self.assertEqual(err, "")
            self.assertEqual(got, self.bare(["wharf-runs-core", "atlas"]))

            # Broken base policy warns, emits bare-lane rows, and exits 0.
            subprocess.run(git + ["checkout", "-q", "-b", "broken-base", base_sha], check=True, timeout=10)
            (ci / "linux-fast.json").write_text("{broken", encoding="utf-8")
            subprocess.run(git + ["add", ".github/ci/linux-fast.json"], check=True, timeout=10)
            subprocess.run(git + ["commit", "-q", "-m", "broken base"], check=True, timeout=10)
            broken_sha = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", broken_sha], check=True, timeout=10)
            subprocess.run(git + ["checkout", "-q", "main"], check=True, timeout=10)
            (ci / "linux-ids").write_text("\n".join(head_ids) + "\n", encoding="utf-8")
            got, err = run_pr_step(["wharf-runs-core", "atlas"])
            self.assertIn("linux-routing: warning:", err)
            self.assertEqual(got, self.bare(["wharf-runs-core", "atlas"]))

            # Pre-S3 base (helper lacks --policy-dir, no linux-capabilities, ARM64 policy) uses head's S3 helper
            # with base's extracted policy files, routing heavy to ARM64 and light to bare lane with no warning.
            subprocess.run(git + ["checkout", "-q", "-f", "-b", "pres3-base", base_sha], check=True, timeout=10)
            (ci / "linux-fast.json").write_text(json.dumps(dict(self.committed_policy, enabled=True, labels=["ARM64"], rest_labels=[])), encoding="utf-8")
            (ci / "linux-capabilities").unlink()
            (ci / "linux-routing.py").write_text("import sys; sys.exit('pre-s3')\n", encoding="utf-8")
            subprocess.run(git + ["add", "-A"], check=True, timeout=10)
            subprocess.run(git + ["commit", "-q", "-m", "pre-s3 base"], check=True, timeout=10)
            pres3_sha = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", pres3_sha], check=True, timeout=10)
            subprocess.run(git + ["checkout", "-q", "-f", "main"], check=True, timeout=10)
            shutil.copyfile(CI / "linux-routing.py", ci / "linux-routing.py")
            (ci / "linux-ids").write_text("\n".join(head_ids) + "\n", encoding="utf-8")
            got, err = run_pr_step(["wharf-runs-core", "brand-new-shard"])
            self.assertEqual(err, "")
            self.assertEqual(got, [
                {"id": "wharf-runs-core", "runs_on": json.dumps(BASE + ["ARM64"])},
                {"id": "brand-new-shard", "runs_on": json.dumps(BASE)},
            ])

    def test_capabilities_file_validation_and_missing_file(self):
        env_base = dict(os.environ, CI_LINUX_RUNS_ON=json.dumps(BASE), CI_LINUX_ROUTING="")
        heavy_pol = dict(self.committed_policy, enabled=True, labels=["linux-heavy"], rest_labels=[])
        with tempfile.TemporaryDirectory() as temp:
            pdir = Path(temp)
            shutil.copyfile(CI / "linux-ids", pdir / "linux-ids")
            (pdir / "linux-fast.json").write_text(json.dumps(heavy_pol), encoding="utf-8")
            # Missing linux-capabilities refuses linux-heavy and falls back to bare lane, exit 0.
            res = subprocess.run(["python3", str(CI / "linux-routing.py"), json.dumps(["wharf-tools", "atlas"]),
                                  "--policy-dir", str(pdir)], env=env_base, capture_output=True, text=True, timeout=10)
            self.assertEqual(res.returncode, 0)
            self.assertEqual(json.loads(res.stdout), self.bare(["wharf-tools", "atlas"]))
            self.assertIn("linux-routing: warning:", res.stderr)
            # Invalid entry in linux-capabilities (an automatic arch label) warns and falls back, exit 0.
            (pdir / "linux-capabilities").write_text("ARM64\n", encoding="utf-8")
            res = subprocess.run(["python3", str(CI / "linux-routing.py"), json.dumps(["wharf-tools", "atlas"]),
                                  "--policy-dir", str(pdir)], env=env_base, capture_output=True, text=True, timeout=10)
            self.assertEqual(res.returncode, 0)
            self.assertEqual(json.loads(res.stdout), self.bare(["wharf-tools", "atlas"]))
            self.assertIn("linux-routing: warning:", res.stderr)

    def test_an_older_pr_head_without_the_helper_runs_on_the_lane(self):
        pr = ROOT / ".github/workflows/check-linux.yml"
        if not pr.exists():
            self.skipTest("the public twin has no private PR workflow")
        jobs = yaml.safe_load(pr.read_text(encoding="utf-8"))["jobs"]
        step = next(s for s in jobs["trigger"]["steps"] if "linux-routing.py" in s.get("run", ""))
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "output"
            env = dict(os.environ, BASE="main", CI_LINUX_RUNS_ON=json.dumps(BASE),
                       CI_LINUX_ROUTING="", IDS=json.dumps(self.ids), GITHUB_OUTPUT=str(out))
            res = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=temp, env=env,
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(out.read_text(encoding="utf-8"), "include=[]\n")

    def test_nightly_and_pr_workflows_emit_nonempty_bare_rows_and_preserve_caps(self):
        pr = ROOT / ".github/workflows/check-linux.yml"
        caps = ("${{ startsWith(matrix.id, 'wharf-runs-queue') && 120 || 70 }}",
                "${{ startsWith(matrix.id, 'wharf-runs-queue') && 110 || 60 }}")
        workflows = [(ROOT / ".github/workflows/check.yml", "nightly-plan", "nightly-linux", "routing") + caps]
        if pr.exists():
            workflows.append((pr, "trigger", "suite", "include") + caps)
        light = [i for i in self.ids if i not in self.policy["suites"]]
        self.assertGreater(len(light), 1)
        for path, plan, job, output, job_cap, step_cap in workflows:
            with self.subTest(workflow=path.name):
                jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
                suite = jobs[job]
                self.assertEqual(suite["name"], job + " (${{ matrix.id }})")
                self.assertEqual(suite["timeout-minutes"], job_cap)
                self.assertIn(step_cap, [s.get("timeout-minutes") for s in suite["steps"]])
                self.assertEqual(suite["runs-on"], '${{ fromJSON(matrix.runs_on || vars.CI_LINUX_RUNS_ON || \'"ubuntu-latest"\') }}')
                matrix = suite["strategy"]["matrix"]
                self.assertEqual(set(matrix), {"id", "include"})
                self.assertEqual(matrix["id"], "${{ fromJSON(needs.%s.outputs.ids) }}" % plan)
                self.assertEqual(matrix["include"], "${{ fromJSON(needs.%s.outputs.routing || '[]') }}" % plan)
                step = next(s for s in jobs[plan]["steps"] if "linux-routing.py" in s.get("run", ""))
                self.assertEqual(step["env"]["CI_LINUX_RUNS_ON"], "${{ vars.CI_LINUX_RUNS_ON }}")
                self.assertEqual(step["env"]["CI_LINUX_ROUTING"], "${{ vars.CI_LINUX_ROUTING }}")
                self.assertEqual(jobs[plan]["outputs"]["routing"], "${{ steps.%s.outputs.%s }}" % (step["id"], output))
                if job == "suite":
                    self.assertEqual(step["if"], "steps.plan.outputs.road == 'actions'")
                for enabled, routing_var, ids in ((True, "", light), (False, "", self.ids), (True, "off", self.ids)):
                    with tempfile.TemporaryDirectory() as temp:
                        tree = Path(temp)
                        ci = tree / ".github/ci"
                        ci.mkdir(parents=True)
                        for name in ("linux-routing.py", "linux-ids", "linux-capabilities"):
                            shutil.copyfile(CI / name, ci / name)
                        (ci / "share.sh").write_text(
                            '#!/bin/sh\n[ "$#" = 1 ] && [ "$1" = linux-ids ] || exit 64\nprintf "%s\\n" "$IDS"\n',
                            encoding="utf-8",
                        )
                        policy = dict(self.committed_policy, enabled=enabled, rest_labels=[])
                        (ci / "linux-fast.json").write_text(json.dumps(policy), encoding="utf-8")
                        if plan == "trigger":
                            git = init_git_repo(tree)
                            subprocess.run(git + ["add", "."], check=True, timeout=30)
                            subprocess.run(git + ["commit", "-q", "-m", "base"], check=True, timeout=30)
                            sha = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True, timeout=10).stdout.strip()
                            subprocess.run(git + ["update-ref", "refs/remotes/origin/main", sha], check=True, timeout=10)
                        result_file = tree / "output"
                        env = dict(os.environ, BASE="main", CI_LINUX_RUNS_ON=json.dumps(BASE),
                                   CI_LINUX_ROUTING=routing_var, IDS=json.dumps(ids), GITHUB_OUTPUT=str(result_file))
                        result = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=tree, env=env,
                                                capture_output=True, text=True, timeout=30)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        values = dict(line.split("=", 1) for line in result_file.read_text(encoding="utf-8").splitlines())
                        self.assertEqual(json.loads(values[output]), self.bare(ids))
                        if plan == "nightly-plan":
                            self.assertEqual(json.loads(values["ids"]), ids)


if __name__ == "__main__":
    unittest.main()
