#!/usr/bin/env python3
"""park-wakes-redo S43: read checkout and tools strictly from their own Actions steps (bin/ci_log.py).

Replays every runner and workflow combination saved in S40 through ci_examples.Provider, plus synthetic mutations.
Offline, no private files required. Run by test_main_red.sh, or alone."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
BIN = HERE.parent / "bin"
for p in (BIN if BIN.is_dir() else HERE, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from ci_examples import NIGHTLY, PR, Provider  # noqa: E402
import ci_log as cl  # noqa: E402


def _replace_once(text: str, old: str, new: str) -> str:
    assert old in text, "missing fixture line: %r" % (old,)
    return text.replace(old, new, 1)


def _delete_line(text: str, needle: str) -> str:
    lines = text.removesuffix("\n").split("\n")
    kept = [ln for ln in lines if needle not in ln]
    assert len(kept) < len(lines), "missing fixture line: %r" % (needle,)
    return "\n".join(kept) + "\n"


def _insert_after(text: str, needle: str, *extra: str) -> str:
    lines = text.removesuffix("\n").split("\n")
    for i, ln in enumerate(lines):
        if needle in ln:
            stamp = ln.split(" ", 1)[0]
            injected = ["%s %s" % (stamp, e) for e in extra]
            return "\n".join(lines[:i + 1] + injected + lines[i + 1:]) + "\n"
    raise AssertionError("missing fixture line: %r" % (needle,))


def _insert_before(text: str, needle: str, *extra: str) -> str:
    lines = text.removesuffix("\n").split("\n")
    for i, ln in enumerate(lines):
        if needle in ln:
            stamp = ln.split(" ", 1)[0]
            injected = ["%s %s" % (stamp, e) for e in extra]
            return "\n".join(lines[:i] + injected + lines[i:]) + "\n"
    raise AssertionError("missing fixture line: %r" % (needle,))


class ReadSetup(unittest.TestCase):
    def setUp(self) -> None:
        self.api = Provider()
        self.jobs = {j["id"]: (one["run"], j) for one in self.api.attempts.values() for j in one["jobs"]}

    def pair(self, jid: int) -> tuple[dict, dict, str]:
        run, job = self.jobs[jid]
        return copy.deepcopy(run), copy.deepcopy(job), self.api.job_log(jid)

    def refused(self, want: str, call, *args, **kwargs) -> None:
        with self.assertRaises(cl.Unknown) as got:
            call(*args, **kwargs)
        self.assertIn(want, str(got.exception))

    def test_every_saved_suite_and_nightly_combination_parses(self) -> None:
        # Hosted PR (detached), self-hosted PR (seeded), self-hosted nightly (branch main)
        cases = (
            (500006, "pr", "wharf-runs-jobs", "detached", None, "hosted", "x64", "v22.23.5"),
            (500007, "pr", "wharf-runs-queue", "detached", None, "hosted", "x64", "v22.23.5"),
            (500008, "pr", "wharf-runs-landing", "detached", None, "hosted", "x64", "v22.23.5"),
            (500024, "pr", "wharf-runs-vendor-2", "seed", None, "self-hosted", "arm64", "v22.24.0"),
            (500025, "pr", "wharf-runs-jobs", "seed", None, "self-hosted", "arm64", "v22.24.0"),
            (500026, "pr", "wharf-runs-landing", "seed", None, "self-hosted", "arm64", "v22.24.0"),
            (500020, "nightly", "wharf-runs-jobs", "branch", "main", "self-hosted", "arm64", "v22.24.0"),
            (500021, "nightly", "wharf-runs-landing", "branch", "main", "self-hosted", "arm64", "v22.24.0"),
            (500029, "nightly", "regatta", "branch", "main", "self-hosted", "arm64", "v22.24.0"),
        )
        setups = {}
        for jid, wf, sid, ckind, branch, rclass, arch, node in cases:
            run, job, log = self.pair(jid)
            got = cl.read_setup(job, log, run=run, expected_sha=job["head_sha"])
            setups[jid] = got
            self.assertEqual((got.workflow, got.suite_id), (wf, sid))
            self.assertEqual(got.checkout, cl.Checkout(ckind, job["head_sha"], branch))
            self.assertEqual((got.context.runner_class, got.context.arch, got.context.node), (rclass, arch, node))
            self.assertEqual(got.context.os, "Ubuntu 26.04.1 LTS")
            self.assertEqual(got.context.shell, "/usr/bin/dash")
            self.assertEqual(got.context.coreutils, "ls (uutils coreutils) 0.10.0")
            self.assertEqual(got.context.claude, "2.1.302 (Claude Code)")
            self.assertEqual(got.context.python, "/usr/bin/python3: PyYAML 6.0.3; websockets 15.0.1")
            self.assertEqual((got.context.ruff, got.context.shellcheck), ("0.17.3", "0.11.0"))
            self.assertEqual(got.sha256, hashlib.sha256(log.encode("utf-8")).hexdigest())
            self.assertTrue(got.suite_step.body)
        # Self-hosted PR and self-hosted nightly share one execution context; hosted PR differs on class, arch and Node.
        self.assertEqual(cl.context_diff(setups[500025].context, setups[500020].context), ())
        self.assertEqual(cl.context_diff(setups[500006].context, setups[500020].context),
                         ("runner_class", "arch", "node"))

    def test_red_tools_and_non_suite_jobs_verify_checkout_alone_and_fail_setup(self) -> None:
        # 500002: self-hosted PR detached checkout succeeded, tools failed on DNS, suite skipped.
        run, job, log = self.pair(500002)
        steps = cl.split_steps(job, log)
        co = cl.read_checkout(job, steps, workflow="pr", runner_class="self-hosted",
                              repo=run["repository"]["full_name"], expected_sha=job["head_sha"])
        self.assertEqual(co, cl.Checkout("detached", job["head_sha"], None))
        self.refused("names another repository", cl.read_checkout, job, steps, workflow="pr", runner_class="self-hosted",
                     repo="other/repo")
        self.refused("tools step did not succeed", cl.read_tools, job, steps, workflow="pr", runner_class="self-hosted")
        self.refused("suite step did not run", cl.read_setup, job, log, run=run)

        # trigger (500005, 500022) and nightly-plan (500019): checkout parses, read_setup refuses.
        for jid, wf, kind, br in ((500005, "pr", "detached", None), (500022, "pr", "detached", None),
                                  (500019, "nightly", "branch", "main")):
            run, job, log = self.pair(jid)
            steps = cl.split_steps(job, log)
            co = cl.read_checkout(job, steps, workflow=wf, runner_class="self-hosted",
                                  repo=run["repository"]["full_name"], expected_sha=job["head_sha"])
            self.assertEqual(co, cl.Checkout(kind, job["head_sha"], br))
            self.refused("unrecognised suite job name", cl.read_setup, job, log, run=run)

    def test_hosted_nightly_and_unsupported_events_stay_unknown(self) -> None:
        # Construct a synthetic hosted nightly from 500006 (hosted setup + tools) shaped as nightly-linux.
        run, job, log = self.pair(500006)
        job["name"] = "nightly-linux (wharf-runs-jobs)"
        for s in job["steps"]:
            if s["name"] == cl.PR_TOOLS:
                s["name"] = cl.NIGHTLY_TOOLS
            elif s["name"] == "the suite":
                s["name"] = "nightly wharf-runs-jobs"
        log = _replace_once(log, "Complete job name: suite (wharf-runs-jobs)",
                            "Complete job name: nightly-linux (wharf-runs-jobs)")
        run.update(path=NIGHTLY, event="schedule")
        self.refused("no saved example for hosted nightly", cl.read_setup, job, log, run=run)

        # Unsupported event (push) or mismatched run metadata.
        run, job, log = self.pair(500020)
        self.refused("unsupported workflow or event", cl.read_setup, job, log, run=dict(run, event="push"))
        self.refused("unsupported workflow or event", cl.read_setup, job, log, run=dict(run, path=PR))
        self.refused("does not match", cl.read_setup, job, log, run=dict(run, id=9999))
        self.refused("names another repository", cl.read_setup, job, log,
                     run=dict(run, repository={"full_name": "other/repo"}))

    def test_a_setup_is_never_read_without_its_run(self) -> None:
        # The job name alone proves no schedule: a hand-started night has the same names.
        run, job, log = self.pair(500020)
        with self.assertRaises(TypeError):
            cl.read_setup(job, log)
        self.refused("does not match its workflow run", cl.read_setup, job, log, run=None)
        self.refused("unsupported workflow or event", cl.read_setup, job, log, run=dict(run, event="workflow_dispatch"))

    def test_ended_leftover_processes_keep_the_job_boundary(self) -> None:
        for jid in (500006, 500025, 500020):
            run, job, log = self.pair(jid)
            ended = _insert_after(log, "Cleaning up orphan processes", "Terminate orphan process: pid (4121) (sleep)",
                                  "Terminate orphan process: pid (4122) (python3 (x))")
            want, got = cl.read_setup(job, log, run=run), cl.read_setup(job, ended, run=run)
            self.assertEqual((got.checkout, got.context, got.suite_step), (want.checkout, want.context, want.suite_step))
            other = _insert_after(log, "Cleaning up orphan processes", "Terminate orphan process: later output")
            self.refused("missing Complete job boundary", cl.read_setup, job, other, run=run)

    def test_unclosed_groups_in_the_suite_are_read_once(self) -> None:
        run, job, log = self.pair(500025)
        noisy = _insert_after(log, "=== rc=0", *["##[group]Run x"] * 200)
        end = next(i for i, ln in enumerate(noisy.split("\n")) if "##[group]Run x" in ln)
        rows = [(ln[:20], ln.split(" ", 1)[1]) for ln in noisy.split("\n")[:-1]]
        self.assertIsNone(cl._find_header_end(rows[:end + 2] + [("", "##[endgroup]")], end, end + 3))
        self.assertEqual(cl.read_setup(job, noisy, run=run).context, cl.read_setup(job, log, run=run).context)

    def test_crlf_and_bom_preserved_in_digest(self) -> None:
        run, job, log = self.pair(500025)
        crlf = log.replace("\n", "\r\n")
        got = cl.read_setup(job, crlf, run=run)
        self.assertEqual(got.sha256, hashlib.sha256(crlf.encode("utf-8")).hexdigest())
        self.assertEqual(got.context, cl.read_setup(job, log, run=run).context)

    def test_step_boundaries_and_job_binding(self) -> None:
        run, job, log = self.pair(500006)
        # Wrong job name in Set up job.
        bad_name = _replace_once(log, "Complete job name: suite (wharf-runs-jobs)",
                                 "Complete job name: suite (other)")
        self.refused("log names another job", cl.read_setup, job, bad_name, run=run)
        # Missing timestamp on a line.
        self.refused("valid timestamp", cl.read_setup, job, log + "unframed line\n", run=run)
        # Out-of-order timestamps.
        lines = log.removesuffix("\n").split("\n")
        swapped = "\n".join([lines[0], lines[5], lines[1]] + lines[2:5] + lines[6:]) + "\n"
        self.refused("out of order", cl.read_setup, job, swapped, run=run)
        # Line outside step window.
        tight = copy.deepcopy(job)
        tight["steps"][1]["completed_at"] = "2026-11-28T19:51:20Z"
        self.refused("step output falls outside step window", cl.read_setup, tight, log, run=run)
        # Truncated before Complete job.
        self.refused("Complete job boundary", cl.read_setup, job, _delete_line(log, "Cleaning up orphan processes"),
                     run=run)
        # Unexpected extra executed step (missing from log, and present in log).
        extra = copy.deepcopy(job)
        t_mid = extra["steps"][2]["completed_at"]
        extra["steps"].insert(3, {"number": 4, "name": "extra step", "status": "completed", "conclusion": "success",
                                  "started_at": t_mid, "completed_at": t_mid})
        for s in extra["steps"][4:]:
            s["number"] += 1
        self.refused("step headers do not match", cl.read_setup, extra, log, run=run)
        extra_log = _insert_after(log, "quality's tools: ruff 0.17.3; shellcheck 0.11.0",
                                  "##[group]Run echo extra", "\x1b[36;1mecho extra\x1b[0m",
                                  "shell: /usr/bin/bash -e {0}", "##[endgroup]", "extra")
        self.refused("unexpected step in job", cl.read_setup, extra, extra_log, run=run)
        # Cancelled job.
        self.refused("not completed", cl.read_setup, dict(job, conclusion="cancelled"), log, run=run)

    def test_echoed_scripts_are_ignored(self) -> None:
        # Seed step already echoes `echo "checked out ${HEAD_SHA:0:9} over the seed..."` inside its header; removing the
        # real stdout line must fail instead of matching the echoed script.
        run, job, log = self.pair(500025)
        no_out = _delete_line(log, "checked out 460e2cfd8 over the seed")
        self.refused("missing or duplicate seed checkout", cl.read_setup, job, no_out, run=run)

        # Inject fake echoed script lines into seed and tools headers and bodies: they must be ignored.
        polluted = _insert_after(
            log, 'bash "$d/linux-tools.sh"',
            "\x1b[36;1mquality's tools: ruff 0.0.1; shellcheck 0.0.1\x1b[0m",
            "\x1b[36;1mNode: node-v99.0.0-linux-x64, kept\x1b[0m",
        )
        polluted = _insert_after(
            polluted, "Ubuntu 26.04.1 LTS;",
            "\x1b[36;1mquality's tools: ruff 0.0.2; shellcheck 0.0.2\x1b[0m",
        )
        self.assertEqual(cl.read_setup(job, polluted, run=run).context, cl.read_setup(job, log, run=run).context)

    def test_quoted_and_unquoted_git_log_and_checkout_rejections(self) -> None:
        run, job, log = self.pair(500020)
        head = job["head_sha"]
        # Quoted --format='%H', --format="%H", and quoted SHA output all pass.
        for cmd, out in (
            ("[command]/usr/bin/git log -1 --format='%H'", head),
            ('[command]/usr/bin/git log -1 --format="%H"', head),
            ("[command]/usr/bin/git log -1 --format='%H'", "'%s'" % head),
        ):
            mod = _replace_once(log, "[command]/usr/bin/git log -1 --format=%H", cmd)
            mod = _replace_once(mod, "Z " + head + "\n", "Z " + out + "\n")
            self.assertEqual(cl.read_setup(job, mod, run=run).checkout, cl.Checkout("branch", head, "main"))

        # Half-quoted SHA output is refused.
        half = _replace_once(log, "Z " + head + "\n", "Z '%s\n" % head)
        self.refused("missing checkout SHA", cl.read_setup, job, half, run=run)

        # Short (ambiguous) SHA after git log is refused.
        short = _replace_once(log, "Z " + head + "\n", "Z %s\n" % head[:10])
        self.refused("ambiguous checkout abbreviation", cl.read_setup, job, short, run=run)

        # Missing git log confirmation is refused (branch and detached).
        self.refused("missing full checkout confirmation", cl.read_setup, job,
                     _delete_line(log, "git log -1 --format=%H"), run=run)
        pr_run, pr_job, pr_log = self.pair(500006)
        self.refused("missing full checkout confirmation", cl.read_setup, pr_job,
                     _delete_line(pr_log, "git log -1 --format=%H"), run=pr_run)

        # Ambiguous HEAD is now at (< 7 hex chars) and conflicting HEAD is now at are refused.
        short_head = _replace_once(pr_log, "HEAD is now at 07d52c1a", "HEAD is now at 07d5")
        self.refused("ambiguous checkout abbreviation", cl.read_setup, pr_job, short_head, run=pr_run)
        bad_head = _replace_once(pr_log, "HEAD is now at 07d52c1a", "HEAD is now at deadbeef")
        self.refused("conflicting checkout SHA", cl.read_setup, pr_job, bad_head, run=pr_run)

        # Conflicting second git log SHA and conflicting expected_sha are refused.
        dup_sha = _insert_after(pr_log, "Z " + pr_job["head_sha"], "[command]/usr/bin/git log -1 --format=%H",
                                "f" * 40)
        self.refused("conflicting checkout SHA", cl.read_setup, pr_job, dup_sha, run=pr_run)
        self.refused("conflicts with expected SHA", cl.read_setup, pr_job, pr_log, run=pr_run, expected_sha="f" * 40)

        # Wrong ref in with: or short git checkout ref is refused.
        short_ref = _replace_once(pr_log, "  ref: " + pr_job["head_sha"], "  ref: " + pr_job["head_sha"][:9])
        self.refused("ambiguous checkout abbreviation", cl.read_setup, pr_job, short_ref, run=pr_run)
        short_co = _replace_once(pr_log, "--force " + pr_job["head_sha"], "--force " + pr_job["head_sha"][:9])
        self.refused("ambiguous checkout abbreviation", cl.read_setup, pr_job, short_co, run=pr_run)

        # Wrong branch on nightly is refused.
        wrong_br = _replace_once(log, "Switched to a new branch 'main'", "Switched to a new branch 'other'")
        self.refused("conflicting checkout branch", cl.read_setup, job, wrong_br, run=run)

        # Missing both detached and branch checkout markers is refused.
        no_mode = _delete_line(_delete_line(log, "Switched to a new branch"), "git checkout --progress")
        self.refused("missing checkout mode", cl.read_setup, job, no_mode, run=run)

    def test_seed_corroboration_and_fallback_rules(self) -> None:
        run, job, log = self.pair(500025)
        # Missing HEAD_SHA in seed env (no corroboration for 9-char seed output) is refused.
        self.refused("full HEAD_SHA corroboration", cl.read_setup, job, _delete_line(log, "  HEAD_SHA: "), run=run)
        # Short HEAD_SHA in seed env is refused.
        short_env = _replace_once(log, "  HEAD_SHA: " + job["head_sha"], "  HEAD_SHA: " + job["head_sha"][:9])
        self.refused("full HEAD_SHA corroboration", cl.read_setup, job, short_env, run=run)
        # Short (< 7 hex) checked out prefix is refused.
        short_out = _replace_once(log, "checked out 460e2cfd8 over the seed", "checked out 460e2 over the seed")
        self.refused("ambiguous checkout abbreviation", cl.read_setup, job, short_out, run=run)
        # Conflicting prefix in seed output vs HEAD_SHA is refused.
        bad_out = _replace_once(log, "checked out 460e2cfd8 over the seed", "checked out deadbeef0 over the seed")
        self.refused("conflicting checkout SHA", cl.read_setup, job, bad_out, run=run)
        # Fallback line in seed while actions/checkout@v4 was skipped is refused.
        fell_back = _replace_once(log, "checked out 460e2cfd8 over the seed (main at 6cadf60f): head and main fetched in 6 s",
                                  "no checkout seed here: checkout as before")
        self.refused("fell back", cl.read_setup, job, fell_back, run=run)
        # Different repo URL in seed env is refused.
        bad_url = _replace_once(log, "  URL: https://github.com/acme/widget", "  URL: https://github.com/other/repo")
        self.refused("names another repository", cl.read_setup, job, bad_url, run=run)

        # Seed step falling back to actions/checkout@v4 (both succeeded) reads from actions/checkout@v4.
        pr_run, pr_job, pr_log = self.pair(500002)
        t0 = pr_job["steps"][1]["started_at"]
        pr_job["steps"].insert(1, {"number": 2, "name": cl.SEED_STEP, "status": "completed", "conclusion": "success",
                                   "started_at": t0, "completed_at": t0})
        for s in pr_job["steps"][2:]:
            s["number"] += 1
        # Give tools step a real green body + suite step from self-hosted shape.
        pr_job["conclusion"] = "success"
        pr_job["steps"][3]["conclusion"] = "success"
        pr_job["steps"][4]["conclusion"] = "success"
        seed_hdr = (
            "%s.2000001Z ##[group]Run echo seed\n" % t0[:-1]
            + "%s.2000002Z \x1b[36;1mecho seed\x1b[0m\n" % t0[:-1]
            + "%s.2000003Z shell: /usr/bin/bash -e {0}\n" % t0[:-1]
            + "%s.2000004Z ##[endgroup]\n" % t0[:-1]
            + "%s.2000005Z no checkout seed here: checkout as before\n" % t0[:-1]
        )
        t_tools = pr_job["steps"][3]["completed_at"][:-1]
        tools_ok = (
            "%s.0000001Z quality's tools: kept (the runner image's, or an earlier job's)\n" % t_tools
            + "%s.0000002Z Node: node-v22.24.0-linux-arm64, kept (the runner image's)\n" % t_tools
            + "%s.0000003Z claude: 2.1.302, kept (the runner image's, or an earlier job's)\n" % t_tools
            + "%s.0000004Z python3 is /usr/bin/python3: PyYAML 6.0.3; websockets 15.0.1\n" % t_tools
            + "%s.0000005Z v22.24.0\n" % t_tools
            + "%s.0000006Z 2.1.302 (Claude Code)\n" % t_tools
            + "%s.0000007Z quality's tools: ruff 0.17.3; shellcheck 0.11.0\n" % t_tools
            + "%s.0000008Z ##[group]Run bash share.sh\n" % t_tools
            + "%s.0000009Z \x1b[36;1mbash share.sh\x1b[0m\n" % t_tools
            + "%s.0000010Z shell: /usr/bin/bash -e {0}\n" % t_tools
            + "%s.0000011Z ##[endgroup]\n" % t_tools
            + "%s.0000012Z === bash modules/wharf-runs/tests/check.sh --shard jobs\n" % t_tools
            + "%s.0000013Z === rc=0 1s\n" % t_tools
        )
        # Splice seed right after Complete job name, and replace failed tools tail with green tools + suite.
        fb_log = _replace_once(pr_log, "Complete job name: suite (wharf-runs-jobs)\n",
                               "Complete job name: suite (wharf-runs-jobs)\n" + seed_hdr)
        fb_log = _delete_line(_delete_line(fb_log, "Could not resolve host"), "Process completed with exit code 1.")
        fb_log = _replace_once(fb_log, "2026-11-28T23:03:43.3565148Z Post job cleanup.",
                               tools_ok + "2026-11-28T23:03:43.3565148Z Post job cleanup.")
        repo, steps = pr_run["repository"]["full_name"], cl.split_steps(pr_job, fb_log)
        self.assertEqual(cl.read_checkout(pr_job, steps, workflow="pr", runner_class="self-hosted", repo=repo),
                         cl.Checkout("detached", pr_job["head_sha"], None))
        self.assertEqual(cl.read_tools(pr_job, steps, workflow="pr", runner_class="self-hosted").arch, "arm64")
        # S40 saved no self-hosted PR suite on the plain checkout, so its whole setup stays unknown.
        self.refused("no saved example for self-hosted pr on the plain checkout", cl.read_setup, pr_job, fb_log, run=pr_run)

        # Seed reporting checkout while actions/checkout@v4 also ran is refused.
        both = _replace_once(fb_log, "no checkout seed here: checkout as before",
                             "checked out %s over the seed (main at 6cadf60f): head and main fetched in 1 s"
                             % pr_job["head_sha"][:9])
        self.refused("conflicting seed and checkout steps", cl.read_setup, pr_job, both, run=pr_run)

    def test_ruff_shellcheck_changes_under_same_cache_line_and_kept_vs_fetched(self) -> None:
        run, job, log = self.pair(500020)
        base = cl.read_setup(job, log, run=run).context

        # Change ruff under identical `quality's tools: kept` line.
        diff_ruff = _replace_once(log, "quality's tools: ruff 0.17.3; shellcheck 0.11.0",
                                  "quality's tools: ruff 0.18.0; shellcheck 0.11.0")
        self.assertEqual(cl.context_diff(base, cl.read_setup(job, diff_ruff, run=run).context), ("ruff",))

        # Change shellcheck under identical `quality's tools: kept` line.
        diff_sc = _replace_once(log, "quality's tools: ruff 0.17.3; shellcheck 0.11.0",
                                "quality's tools: ruff 0.17.3; shellcheck 0.11.1")
        self.assertEqual(cl.context_diff(base, cl.read_setup(job, diff_sc, run=run).context), ("shellcheck",))

        # Change ONLY kept vs fetched messages (quality's tools, Node + tarball OK, claude): context stays identical.
        fetched = _replace_once(
            log, "quality's tools: kept (the runner image's, or an earlier job's)",
            "quality's tools: 2 fetched here: tools.json's pin is past the runner image's; --runner install bakes it",
        )
        fetched = _replace_once(
            fetched, "Node: node-v22.24.0-linux-arm64, kept (the runner image's)",
            "Node: node-v22.24.0-linux-arm64 fetched into the tool cache: this runner's image bakes none; --runner install bakes it",
        )
        fetched = _insert_after(fetched, "node-v22.24.0-linux-arm64 fetched into",
                                "node-v22.24.0-linux-arm64.tar.xz: OK")
        fetched = _replace_once(
            fetched, "claude: 2.1.302, kept (the runner image's, or an earlier job's)",
            "claude: 2.1.302 fetched here: check.yml's pin is past the runner image's; --runner install bakes it",
        )
        self.assertEqual(cl.context_diff(base, cl.read_setup(job, fetched, run=run).context), ())

        # Other single-field differences are each detected.
        for old, new, field in (
            ("Ubuntu 26.04.1 LTS", "Ubuntu 24.04.2 LTS", "os"),
            ("/bin/sh is /usr/bin/dash", "/bin/sh is /usr/bin/bash", "shell"),
            ("ls (uutils coreutils) 0.10.0", "ls (GNU coreutils) 9.4", "coreutils"),
            ("PyYAML 6.0.3", "PyYAML 6.0.2", "python"),
            ("websockets 15.0.1", "no websockets", "python"),
            ("2.1.302 (Claude Code)", "2.1.303 (Claude Code)", "claude"),
        ):
            mod = _replace_once(log, old, new)
            if field == "claude":
                mod = _replace_once(mod, "claude: 2.1.302,", "claude: 2.1.303,")
            self.assertEqual(cl.context_diff(base, cl.read_setup(job, mod, run=run).context), (field,))

    def test_missing_or_conflicting_tools_and_label_architecture_are_unknown(self) -> None:
        run, job, log = self.pair(500020)
        # Missing quality version line (even with `quality's tools: kept` still present!).
        self.refused("missing tools evidence (ruff, shellcheck)", cl.read_setup, job,
                     _delete_line(log, "ruff 0.17.3"), run=run)
        # Missing OS, Python, Node, Node arch, or Claude CLI.
        for needle, want in (
            ("Ubuntu 26.04.1 LTS", "OS"),
            ("python3 is /usr/bin/python3", "Python"),
            ("Z v22.24.0", "Node"),
            ("Node: node-v22.24.0-linux-arm64", "architecture"),
            ("2.1.302 (Claude Code)", "Claude CLI"),
        ):
            self.refused(want, cl.read_setup, job, _delete_line(log, needle), run=run)

        # Conflicting Node version between cache/tarball line and `node --version`.
        bad_node = _replace_once(log, "Z v22.24.0\n", "Z v22.23.5\n")
        self.refused("conflicting Node version", cl.read_setup, job, bad_node, run=run)

        # Conflicting Claude version between cache line and `claude --version`.
        bad_cli = _replace_once(log, "claude: 2.1.302,", "claude: 2.1.299,")
        self.refused("conflicting Claude CLI", cl.read_setup, job, bad_cli, run=run)

        # Conflicting quality tools lines inside tools step.
        dup_q = _insert_after(log, "ruff 0.17.3", "quality's tools: ruff 0.18.0; shellcheck 0.11.0")
        self.refused("conflicting ruff", cl.read_setup, job, dup_q, run=run)

        # Conflicting architecture in tools step and in runner labels.
        dup_arch = _insert_after(log, "Node: node-v22.24.0-linux-arm64", "fetched linux-x64")
        self.refused("conflicting architecture", cl.read_setup, job, dup_arch, run=run)
        self.refused("labels conflict with log architecture", cl.read_setup,
                     dict(job, labels=job["labels"] + ["x64"]), log, run=run)
        self.refused("conflicting architecture labels", cl.read_setup,
                     dict(job, labels=job["labels"] + ["arm64", "x64"]), log, run=run)

        # Hosted runner with conflicting websockets wheel vs python3 output.
        hrun, hjob, hlog = self.pair(500006)
        bad_ws = _replace_once(hlog, "websockets-15.0.1-py3-none-any.whl: OK",
                               "websockets-15.0.0-py3-none-any.whl: OK")
        self.refused("conflicting websockets", cl.read_setup, hjob, bad_ws, run=hrun)

        # Runner class conflict between API metadata and Set up job log.
        self.refused("conflicting runner class", cl.read_setup,
                     dict(hjob, labels=["self-hosted", "ubuntu-latest"]), hlog, run=hrun)
        self.refused("runner class conflicts", cl.read_setup,
                     hjob, _delete_line(hlog, "Hosted Compute Agent"), run=hrun)

    def test_checkout_and_architecture_strings_inside_tests_have_no_effect(self) -> None:
        # 500006, 500020 and 500025 already contain both `linux-x64` and `linux-arm64` in their saved `node` test output.
        for jid in (500006, 500020, 500025):
            run, job, log = self.pair(jid)
            self.assertIn("linux-x64", log)
            self.assertIn("linux-arm64", log)
            base = cl.read_setup(job, log, run=run)
            injected = _insert_after(
                log, "=== bash modules/wharf-runs/tests/check.sh --shard jobs",
                "HEAD is now at deadbeef a fake scratch commit",
                "checked out deadbeef0 over the seed (main at 00000000): head and main fetched in 0 s",
                "[command]/usr/bin/git log -1 --format=%H",
                "f" * 40,
                "Node: node-v18.0.0-linux-x64, kept (fake)",
                "Node: node-v18.0.0-linux-arm64, kept (fake)",
                "quality's tools: ruff 0.0.1; shellcheck 0.0.1",
                "Ubuntu 20.04 LTS; /bin/sh is /bin/zsh; ls (fake) 1.0",
                "v18.0.0",
                "##[group]Run a test fixture group",
                "inside fake group",
                "##[endgroup]",
            )
            got = cl.read_setup(job, injected, run=run)
            self.assertEqual(got.checkout, base.checkout)
            self.assertEqual(got.context, base.context)

        # A valid Actions step header printed inside the final step at a timestamp strictly after tools.completed_at
        # still parses unambiguously and stays inside suite_step.body.
        run, job, log = self.pair(500025)
        base = cl.read_setup(job, log, run=run)
        suite_hdr_in_body = _insert_after(
            log, "=== rc=0",
            "##[group]Run inner-suite-fixture",
            "shell: /usr/bin/bash -e {0}",
            "##[endgroup]",
            "Node: node-v18.0.0-linux-x64, kept (fake)",
        )
        got = cl.read_setup(job, suite_hdr_in_body, run=run)
        self.assertEqual(got.context, base.context)
        self.assertIn("##[group]Run inner-suite-fixture", got.suite_step.body)

    def test_ambiguous_or_spoofed_step_headers_in_non_final_steps_fail_closed(self) -> None:
        # 1. Injecting a shell step header inside 500025's tools step before conflicting lines must not shift suite.
        run, job, log = self.pair(500025)
        shifted_tools = _insert_after(
            log, "quality's tools: ruff 0.17.3; shellcheck 0.11.0",
            "##[group]Run inner-tools-group",
            "shell: /usr/bin/bash -e {0}",
            "##[endgroup]",
            "Node: node-v18.0.0-linux-x64, kept (override)",
            "quality's tools: ruff 0.99.9; shellcheck 0.99.9",
        )
        self.refused("ambiguous step boundaries", cl.read_setup, job, shifted_tools, run=run)

        # 2. Injecting a forged tools block inside 500025's seed step while mutating real tools must fail closed
        #    (both at tools' second -> ambiguous, and at an earlier second -> unexpected step header).
        mutated = _replace_once(log, "Node: node-v22.24.0-linux-arm64, kept", "Node: node-v18.0.0-linux-x64, kept")
        mutated = _replace_once(mutated, "Z v22.24.0\n", "Z v18.0.0\n")
        mutated = _replace_once(mutated, "ruff 0.17.3; shellcheck 0.11.0", "ruff 0.99.0; shellcheck 0.11.0")
        forged_lines = (
            "##[group]Run forged-tools",
            "shell: /usr/bin/bash -e {0}",
            "##[endgroup]",
            "Ubuntu 26.04.1 LTS; /bin/sh is /usr/bin/dash; ls (uutils coreutils) 0.10.0",
            "Node: node-v22.24.0-linux-arm64, kept (the runner image's)",
            "claude: 2.1.302, kept (the runner image's, or an earlier job's)",
            "python3 is /usr/bin/python3: PyYAML 6.0.3; websockets 15.0.1",
            "v22.24.0",
            "2.1.302 (Claude Code)",
            "quality's tools: ruff 0.17.3; shellcheck 0.11.0",
        )
        forged_same_sec = _insert_after(mutated, "checked out 460e2cfd8 over the seed", *forged_lines)
        self.refused("ambiguous step boundaries", cl.read_setup, job, forged_same_sec, run=run)
        forged_before_out = _insert_before(mutated, "checked out 460e2cfd8 over the seed", *forged_lines)
        self.refused("ambiguous step boundaries", cl.read_setup, job, forged_before_out, run=run)
        # A mid-step valid step header inside hosted 500006's tools step (strictly between checkout and suite) is refused.
        hrun, hjob, hlog = self.pair(500006)
        early_tools = _insert_after(hlog, "node-v22.23.5-linux-x64.tar.xz: OK", "##[group]Run forged-mid",
                                    "shell: /usr/bin/bash -e {0}", "##[endgroup]")
        self.refused("unexpected step header before final step", cl.read_setup, hjob, early_tools, run=hrun)

        # 3. Bare ##[group]Run inner inside 500022's scope step must not steal route's boundary or move scope output;
        #    a shell step header inside scope at route's second must raise ambiguous step boundaries.
        _trun, tjob, tlog = self.pair(500022)
        bare_in_scope = _insert_after(
            tlog, "check-linux: on GitHub Actions:",
            "##[group]Run inner",
            "##[endgroup]",
        )
        bare_before = _insert_before(
            tlog, "check-linux: on GitHub Actions:",
            "##[group]Run inner",
            "##[endgroup]",
        )
        for sample in (bare_in_scope, bare_before):
            steps = cl.split_steps(tjob, sample)
            scope_body = "\n".join(steps["scope, then run here, trigger or report"].body)
            route_step = steps["route the Linux suites"]
            self.assertIn("check-linux: on GitHub Actions:", scope_body)
            self.assertNotIn("check-linux: on GitHub Actions:", "\n".join(route_step.body))
            self.assertNotEqual(route_step.header, ("##[group]Run inner",))
        shell_in_scope = _insert_before(
            tlog, "check-linux: on GitHub Actions:",
            "##[group]Run inner",
            "shell: /usr/bin/bash -e {0}",
            "##[endgroup]",
        )
        self.refused("ambiguous step boundaries", cl.split_steps, tjob, shell_in_scope)
        # Unbalanced group in a non-final step is refused.
        unclosed = _insert_after(log, "Ubuntu 26.04.1 LTS;", "##[group]unclosed")
        self.refused("unbalanced log groups before final step", cl.read_setup, job, unclosed, run=run)

    def test_run_binding_ids_repository_and_job_suite_conclusion_agreement(self) -> None:
        run, job, log = self.pair(500025)
        # Non-positive, None, or boolean run_id / run_attempt must be refused.
        for bad_run, bad_job in (
            (dict(run, id=None), dict(job, run_id=None)),
            (dict(run, run_attempt=None), dict(job, run_attempt=None)),
            (dict(run, id=0), dict(job, run_id=0)),
            (dict(run, run_attempt=0), dict(job, run_attempt=0)),
            (dict(run, id=-1), dict(job, run_id=-1)),
            (dict(run, id=True), dict(job, run_id=1)),
            (dict(run, run_attempt=True), dict(job, run_attempt=1)),
        ):
            self.refused("job does not match its workflow run", cl.read_setup, bad_job, log, run=bad_run)

        # Missing, None, or malformed run["repository"] must be refused (never silently disable repo checks).
        for bad_repo in (None, {}, {"full_name": ""}, {"full_name": "   "}, {"full_name": 123}, "acme/widget"):
            self.refused("workflow run lacks repository", cl.read_setup, job, log,
                         run=dict(run, repository=bad_repo))
        no_repo_key = dict(run)
        del no_repo_key["repository"]
        self.refused("workflow run lacks repository", cl.read_setup, job, log, run=no_repo_key)

        # Job conclusion must agree with suite_step.conclusion in both directions.
        self.refused("job conclusion conflicts with suite step", cl.read_setup,
                     dict(job, conclusion="failure"), log, run=run)
        frun, fjob, flog = self.pair(500024)
        self.refused("job conclusion conflicts with suite step", cl.read_setup,
                     dict(fjob, conclusion="success"), flog, run=frun)


if __name__ == "__main__":
    unittest.main()
