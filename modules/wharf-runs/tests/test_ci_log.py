#!/usr/bin/env python3
"""park-wakes-redo S43, S44: read checkout, tools and the suite result from their own Actions steps (bin/ci_log.py).

Replays every runner and workflow combination saved in S40 through ci_examples.Provider, plus synthetic mutations.
Offline, no private files required. Run by test_main_red.sh, or alone."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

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


def _replace_suite_body(log: str, new_body: list[str]) -> str:
    """Replace the suite step's body (from `=== ` up to `Post job cleanup.` / `Cleaning up orphan processes`)."""
    lines = log.removesuffix("\n").split("\n")
    start = next(i for i, ln in enumerate(lines) if "Z === " in ln)
    end = next(i for i in range(start + 1, len(lines))
               if "Z Post job cleanup." in lines[i] or "Z Cleaning up orphan processes" in lines[i])
    stamp = lines[start].split(" ", 1)[0]
    return "\n".join(lines[:start] + ["%s %s" % (stamp, b) for b in new_body] + lines[end:]) + "\n"


def _set_conclusion(job: dict, concl: str) -> dict:
    out = copy.deepcopy(job)
    out["conclusion"] = concl
    for s in out["steps"]:
        if s["name"] == "the suite" or s["name"].startswith("nightly "):
            s["conclusion"] = concl
    return out


class ReadSuite(unittest.TestCase):
    """park-wakes-redo S44: read one suite result from the actual outer command."""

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

    def test_every_saved_suite_and_nightly_result_parses(self) -> None:
        want = {
            500006: ("bash modules/wharf-runs/tests/check.sh --shard jobs", 0, True,
                     [("node", 0), ("test_hail", 0), ("test_clock", 0), ("test_berth", 0), ("test_canary_probe", 0)]),
            500007: ("bash modules/wharf-runs/tests/check.sh --shard queue", 1, True,
                     [("test_queue", 1), ("test_priority", 0), ("test_after", 0), ("test_rank", 0),
                      ("test_finish_queue", 0), ("test_finish_capable", 0), ("test_lander", 0)]),
            500008: ("bash modules/wharf-runs/tests/check.sh --shard landing", 0, True,
                     [("test_autofinish_run", 0)]),
            500020: ("bash modules/wharf-runs/tests/check.sh --shard jobs", 0, True,
                     [("node", 0), ("test_hail", 0), ("test_clock", 0), ("test_berth", 0), ("test_canary_probe", 0)]),
            500021: ("bash modules/wharf-runs/tests/check.sh --shard landing", 0, True,
                     [("test_autofinish_run", 0)]),
            500024: ("bash modules/wharf-runs/tests/check.sh --shard vendor-2", 1, True,
                     [("test_vendor:2/2", 1)]),
            500025: ("bash modules/wharf-runs/tests/check.sh --shard jobs", 0, True,
                     [("node", 0), ("test_hail", 0), ("test_clock", 0), ("test_berth", 0), ("test_canary_probe", 0)]),
            500026: ("bash modules/wharf-runs/tests/check.sh --shard landing", 0, True,
                     [("test_autofinish_run", 0)]),
            500029: ("bash modules/regatta/tests/check.sh", 1, False, [("regatta", 1)]),
        }
        for jid, (cmd, rc, laned, m_exits) in want.items():
            run, job, log = self.pair(jid)
            exp_members = [m for m, _ in m_exits] if laned else None
            got = cl.read_suite(job, log, run=run, expected_sha=job["head_sha"],
                                expected_cmd=cmd, expected_members=exp_members)
            self.assertEqual((got.command, got.rc, got.laned), (cmd, rc, laned), jid)
            self.assertEqual([(m.name, m.rc) for m in got.members], m_exits, jid)
            self.assertEqual(got.sha256, hashlib.sha256(log.encode("utf-8")).hexdigest(), jid)
            for m in got.members:
                if m.rc == 0:
                    # Exit decides on passing members even when bodies contain errorish lines (node, test_finish_queue).
                    self.assertEqual(m.fails, {}, (jid, m.name))
                    self.assertTrue(m.oks, (jid, m.name))
                else:
                    self.assertTrue(m.fails, (jid, m.name))
            self.assertEqual(bool(got.fails), rc != 0, jid)
        # Failure summary lines are excluded from 500007's parsed failures.
        run7, job7, log7 = self.pair(500007)
        res7 = cl.read_suite(job7, log7, run=run7)
        self.assertIn(("test_queue", "queue clone repack cases"), res7.fails)
        self.assertIn(("test_queue", "and the next claim takes it again, under a new job (claimed) #5"), res7.fails)
        self.assertFalse(any("[test_queue]" in k for _m, k in res7.fails))
        mut_sum = _insert_after(log7, "[test_queue]   (test_queue: 524 s, exit 1)",
                                "[test_queue]   FAIL summary-only line")
        self.assertEqual(cl.read_suite(job7, mut_sum, run=run7).fails, res7.fails)
        # Caller-provided raw digest is preserved verbatim.
        custom = cl.read_suite(job7, log7, run=run7, sha256="a" * 64)
        self.assertEqual(custom.sha256, "a" * 64)
        # Expected command / expected members mismatches fail closed.
        self.refused("expected command", cl.read_suite, job7, log7, run=run7, expected_cmd="bash other.sh")
        self.refused("expected shard", cl.read_suite, job7, log7, run=run7, expected_members=("test_queue",))

    def test_suite_step_header_exact_share_command_validation(self) -> None:
        # PR step command naming another suite id, missing d=, masked exit, or missing exit "$rc".
        run, job, log = self.pair(500025)
        self.refused("another suite id", cl.read_suite, job,
                     _replace_once(log, 'linux "wharf-runs-jobs"', 'linux "wharf-runs-landing"'), run=run)
        self.refused("unexpected prelude before share.sh", cl.read_suite, job,
                     _replace_once(log, '2026-12-26T03:42:51.7041012Z \x1b[36;1md=.github/ci; [ -f "$d/share.sh" ] || d=.circleci\x1b[0m\n',
                                   ""), run=run)
        self.refused("propagate share.sh exit", cl.read_suite, job, _delete_line(log, 'exit "$rc"'), run=run)
        for bad_tail in ('rc=0', 'exit 0', 'unset rc', 'if [ "$rc" -ne 0 ]; then rc=0; fi', 'true; rc=0', 'echo evil'):
            self.refused("unexpected command after share.sh", cl.read_suite, job,
                         _insert_before(log, 'exit "$rc"', '\x1b[36;1m%s\x1b[0m' % bad_tail), run=run)
        # Non-allowlisted preludes (reassignment, export, array/printf/for/mapfile, shadowing, sourcing, arbitrary cmd).
        for bad_pre in (
            'd=/tmp/evil', 'unset d', 'export HOME=/tmp d=/tmp/evil', 'd+=/../evil', 'export "d=/tmp/evil"',
            "export 'd=/tmp/evil'", 'd[0]=/tmp/evil', 'printf -v d /tmp/evil', 'for d in /tmp/evil; do :; done',
            'mapfile -t d <<< /tmp/evil', 'bash() { :; }', 'source /tmp/evil.sh', 'echo extra',
        ):
            self.refused("unexpected prelude before share.sh", cl.read_suite, job,
                         _insert_before(log, 'rc=0; bash "$d/share.sh"', '\x1b[36;1m%s\x1b[0m' % bad_pre), run=run)
        # Conditional d= wrapper (with or without env: d: /tmp/evil), unexpected PR env, and wrong shell are refused.
        suite_shell = '2026-12-26T03:42:51.7055765Z shell: /usr/bin/bash -e {0}'
        cond_d = _replace_once(
            log,
            '2026-12-26T03:42:51.7041012Z \x1b[36;1md=.github/ci; [ -f "$d/share.sh" ] || d=.circleci\x1b[0m\n',
            '2026-12-26T03:42:51.7041012Z \x1b[36;1mif false; then\x1b[0m\n'
            '2026-12-26T03:42:51.7041012Z \x1b[36;1m  d=.github/ci; [ -f "$d/share.sh" ] || d=.circleci\x1b[0m\n'
            '2026-12-26T03:42:51.7041012Z \x1b[36;1mfi\x1b[0m\n',
        )
        self.refused("unexpected prelude before share.sh", cl.read_suite, job, cond_d, run=run)
        self.refused("unexpected env in suite step", cl.read_suite, job,
                     _insert_after(cond_d, suite_shell, 'env:', '  d: /tmp/evil'), run=run)
        self.refused("unexpected env in suite step", cl.read_suite, job,
                     _insert_after(log, suite_shell, 'env:', '  BASH_ENV: /tmp/evil'), run=run)
        self.refused("unexpected shell in suite step", cl.read_suite, job,
                     _replace_once(log, suite_shell,
                                   '2026-12-26T03:42:51.7055765Z shell: /usr/bin/bash {0}'), run=run)
        self.refused("unexpected line in suite step header", cl.read_suite, job,
                     _insert_before(log, 'rc=0; bash "$d/share.sh"', 'non-echoed line'), run=run)
        self.refused("fetch-meter report names another suite id", cl.read_suite, job,
                     _replace_once(log, 'report "wharf-runs-jobs"', 'report "wharf-runs-landing"'), run=run)
        self.refused("ambiguous share.sh command", cl.read_suite, job,
                     _insert_after(log, 'linux "wharf-runs-jobs" || rc=$?',
                                   '\x1b[36;1mrc=0; bash "$d/share.sh" linux "wharf-runs-jobs" || rc=$?\x1b[0m'), run=run)
        # Failing self-hosted PR job refuses non-allowlisted prelude before share.sh as well.
        r24, j24, l24 = self.pair(500024)
        self.refused("unexpected prelude before share.sh", cl.read_suite, j24,
                     _insert_before(l24, 'rc=0; bash "$d/share.sh"', '\x1b[36;1msource /tmp/evil.sh\x1b[0m'), run=r24)
        # Hosted PR without rc=0 wrapper: non-allowlisted prelude, `|| true`, half-wrapped `rc=0;`, or trailing command.
        hrun, hjob, hlog = self.pair(500006)
        self.refused("unexpected prelude before share.sh", cl.read_suite, hjob,
                     _insert_before(hlog, 'bash "$d/share.sh"', '\x1b[36;1md+=/../evil\x1b[0m'), run=hrun)
        self.refused("unexpected share.sh command", cl.read_suite, hjob,
                     _replace_once(hlog, 'linux "wharf-runs-jobs"', 'linux "wharf-runs-jobs" || true'), run=hrun)
        self.refused("exact share.sh command", cl.read_suite, hjob,
                     _replace_once(hlog, 'bash "$d/share.sh" linux "wharf-runs-jobs"',
                                   'rc=0; bash "$d/share.sh" linux "wharf-runs-jobs"'), run=hrun)
        self.refused("unexpected command after share.sh", cl.read_suite, hjob,
                     _insert_after(hlog, 'linux "wharf-runs-jobs"', '\x1b[36;1mecho done\x1b[0m'), run=hrun)
        # Nightly ID env mismatch, missing/extra env, single-quoted '$ID', or non-allowlisted prelude refused.
        nrun, njob, nlog = self.pair(500020)
        self.refused("ID conflicts with job name", cl.read_suite, njob,
                     _replace_once(nlog, "  ID: wharf-runs-jobs", "  ID: wharf-runs-landing"), run=nrun)
        self.refused("lacks ID environment variable", cl.read_suite, njob,
                     _delete_line(_delete_line(nlog, "  ID: wharf-runs-jobs"), "env:"), run=nrun)
        self.refused("unexpected env in suite step", cl.read_suite, njob,
                     _insert_after(nlog, "  ID: wharf-runs-jobs", "  BASH_ENV: /tmp/evil"), run=nrun)
        self.refused("unexpected share.sh suite id", cl.read_suite, njob,
                     _replace_once(nlog, 'linux "$ID"', "linux '$ID'"), run=nrun)
        self.refused("unexpected share.sh suite id", cl.read_suite, njob,
                     _replace_once(nlog, 'report "$ID"', "report '$ID'"), run=nrun)
        for bad_id in (
            'ID=other', 'unset ID', 'export PATH=/bin ID=other', 'ID+=-other', 'export "ID=other"',
            'ID[0]=other', 'printf -v ID other', 'for ID in other; do :; done', '(( ID = 1 ))', 'let "ID=1"',
        ):
            self.refused("unexpected prelude before share.sh", cl.read_suite, njob,
                         _insert_before(nlog, 'rc=0; bash .github/ci/share.sh', '\x1b[36;1m%s\x1b[0m' % bad_id), run=nrun)
        # Missing outer `=== ` command header in body refused.
        self.refused("missing share.sh command header", cl.read_suite, hjob,
                     _delete_line(hlog, "=== bash modules/wharf-runs/tests/check.sh --shard jobs"), run=hrun)

    def test_nested_exits_and_trailing_meter_output(self) -> None:
        # Nested share.sh command/rc, nested lane lines, and nested member exit inside a failing member body.
        run, job, log = self.pair(500026)
        fjob = _set_conclusion(job, "failure")
        nested = _replace_suite_body(log, [
            "=== bash modules/wharf-runs/tests/check.sh --shard landing",
            "== C1: every bin/ name is free on a stock PATH",
            "  ok   regatta which tidy: /runner/actions-runner/_work/widget/widget/modules/wharf-runs/libexec/tidy",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: test_autofinish_run (printed as it runs)",
            "== test_autofinish_run",
            "  ok   before nested",
            "=== bash modules/inner/tests/check.sh",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: inner_a (printed as it runs)",
            "== inner_a",
            "  ok   inner pass",
            "  (inner_a: 1 s, exit 0)",
            "== lane 1 of 1 — exit 0, 1 s",
            "== lanes: all ended in 1 s",
            "=== rc=0 1s",
            "  FAIL real failure after nested exit: expected [0] got [1]",
            "  (test_autofinish_run: 12 s, exit 1)",
            "== lane 1 of 1 — exit 1, 12 s",
            "== lanes: all ended in 13 s",
            "== failure summary (last 24 entries; full logs above)",
            "[test_autofinish_run]   FAIL real failure after nested exit: expected [0] got [1]",
            "=== rc=1 14s",
            "fetch-meter: wharf-runs-landing — setup 0.7 MB, checkout 1.0 MB, tools 0.0 MB, suite 0.5 MB down; 0.2 MB up",
            "  npm ci: 0 (nothing downloaded: a cache hit, or no fetch)",
            "    npm run: 1.2 MB (downloaded at job time)",
            "fetch-meter: id=wharf-runs-landing setup=700000 checkout=1000000 tools=0 suite=500000 named=1200000 up=200000 flags=1",
            "##[warning]npm run downloaded 1.2 MB in this job",
            "##[error]Process completed with exit code 1.",
        ])
        res = cl.read_suite(fjob, nested, run=run)
        self.assertEqual(res.rc, 1)
        self.assertEqual(res.fails, {("test_autofinish_run", "real failure after nested exit"): 1})
        self.assertIn(("test_autofinish_run", "before nested"), res.oks)

        # Self-hosted `no reading` meter line also accepted; wrong flags count, wrong id, stray tail or hosted meter refused.
        no_read = _replace_suite_body(log, [
            "=== bash modules/wharf-runs/tests/check.sh --shard landing",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: test_autofinish_run (printed as it runs)",
            "== test_autofinish_run",
            "  ok   case one",
            "  (test_autofinish_run: 5 s, exit 0)",
            "== lane 1 of 1 — exit 0, 5 s",
            "== lanes: all ended in 5 s",
            "=== rc=0 5s",
            "fetch-meter: wharf-runs-landing — no reading (this head's linux-tools.sh marks none)",
        ])
        self.assertEqual(cl.read_suite(job, no_read, run=run).rc, 0)
        self.refused("outer share.sh exit", cl.read_suite, fjob,
                     _replace_once(nested, "flags=1", "flags=0"), run=run)
        self.refused("outer share.sh exit", cl.read_suite, fjob,
                     _replace_once(nested, "id=wharf-runs-landing", "id=other"), run=run)
        self.refused("outer share.sh exit", cl.read_suite, fjob,
                     _insert_after(nested, "=== rc=1 14s", "stray output"), run=run)
        self.refused("outer share.sh exit", cl.read_suite, fjob,
                     _replace_once(nested, "exit code 1.", "exit code 2."), run=run)
        self.refused("outer share.sh exit", cl.read_suite, fjob,
                     _delete_line(nested, "Process completed with exit code 1."), run=run)
        # Hosted job with trailing fetch-meter output is refused.
        hrun, hjob, hlog = self.pair(500008)
        self.refused("outer share.sh exit", cl.read_suite, hjob,
                     _insert_after(hlog, "=== rc=0 414s",
                                   "fetch-meter: wharf-runs-landing — no reading (fake)"), run=hrun)
        # Self-hosted jobs whose verified suite step header never invokes fetch-meter.sh refuse trailing meter lines.
        def drop_meter_block(text: str) -> str:
            rows = text.removesuffix("\n").split("\n")
            start = next(i for i, ln in enumerate(rows) if "fetch-meter.sh" in ln and "; then" in ln)
            end = next(i for i in range(start + 1, len(rows)) if "\x1b[36;1mfi\x1b[0m" in rows[i])
            return "\n".join(rows[:start] + rows[end + 1:]) + "\n"

        r25, j25, l25 = self.pair(500025)
        l25_no_meter = drop_meter_block(l25)
        self.refused("outer share.sh exit", cl.read_suite, j25, l25_no_meter, run=r25)
        l25_unwrapped = _delete_line(
            _replace_once(l25_no_meter, 'rc=0; bash "$d/share.sh" linux "wharf-runs-jobs" || rc=$?',
                          'bash "$d/share.sh" linux "wharf-runs-jobs"'),
            'exit "$rc"',
        )
        self.refused("outer share.sh exit", cl.read_suite, j25, l25_unwrapped, run=r25)
        # Same unmetered self-hosted headers succeed once the trailing fetch-meter lines are absent.
        rows = l25_no_meter.removesuffix("\n").split("\n")
        rc_i = next(i for i, ln in enumerate(rows) if "Z === rc=0 540s" in ln)
        end_i = next(i for i in range(rc_i + 1, len(rows)) if "Z Cleaning up orphan processes" in rows[i])
        l25_clean_body = "\n".join(rows[:rc_i + 1] + rows[end_i:]) + "\n"
        self.assertEqual(cl.read_suite(j25, l25_clean_body, run=r25).rc, 0)
        r20, j20, l20 = self.pair(500020)
        self.refused("outer share.sh exit", cl.read_suite, j20, drop_meter_block(l20), run=r20)

    def test_truncation_ambiguous_framing_skipped_member_and_empty_success(self) -> None:
        run, job, log = self.pair(500006)
        # Truncation at outer rc, lane end, lanes done, member exit, or red failure summary.
        self.refused("outer share.sh exit", cl.read_suite, job, _delete_line(log, "=== rc=0 330s"), run=run)
        self.refused("lane end marker", cl.read_suite, job, _delete_line(log, "== lane 1 of 1 — exit 0"), run=run)
        self.refused("lane end marker", cl.read_suite, job, _delete_line(log, "== lanes: all ended in"), run=run)
        self.refused("incomplete or skipped member", cl.read_suite, job,
                     _delete_line(log, "  (test_hail: 60 s, exit 0)"), run=run)
        r7, j7, l7 = self.pair(500007)
        self.refused("lane failure footer", cl.read_suite, j7,
                     _delete_line(l7, "== failure summary (last 24 entries; full logs above)"), run=r7)

        # Ambiguous member framing: duplicate boundary between adjacent members, duplicate exit in single member,
        # duplicate declared member, multi-lane, pre-lane failure, post-lane shell/sentinel/[check] errors.
        dup_boundary = _insert_after(log, "== test_hail", "  ok   fake hail", "  (test_hail: 1 s, exit 0)",
                                     "== test_clock", "  ok   fake clock")
        self.refused("ambiguous member framing", cl.read_suite, job, dup_boundary, run=run)
        r8, j8, l8 = self.pair(500008)
        self.refused("ambiguous member framing", cl.read_suite, j8,
                     _insert_after(l8, "  ok   started", "  (test_autofinish_run: 1 s, exit 0)"), run=r8)
        self.refused("invalid lane member list", cl.read_suite, job,
                     _replace_once(log, "node test_hail test_clock test_berth test_canary_probe",
                                   "node node test_clock test_berth test_canary_probe"), run=run)
        self.refused("one-lane suite header", cl.read_suite, job,
                     _replace_once(log, "== lanes: 1, printed as it runs",
                                   "== lanes: 3 at once, each printed whole, in order"), run=run)
        self.refused("unexpected pre-lane output", cl.read_suite, job,
                     _insert_after(log, "== C1:", "  FAIL bin/foo is shadowed"), run=run)
        self.refused("lane failure footer", cl.read_suite, j7,
                     _insert_after(l7, "== lane 1 of 1 — exit 1, 918 s",
                                   "  FAIL lane 1's log shows a shell error, so a case may not have run:"), run=r7)
        self.refused("lane failure footer", cl.read_suite, j7,
                     _insert_after(l7, "[test_queue]   (test_queue: 524 s, exit 1)",
                                   "[check] FAIL bin/x is shadowed"), run=r7)
        self.refused("lane failure footer", cl.read_suite, j7,
                     _insert_after(l7, "[test_queue]   (test_queue: 524 s, exit 1)",
                                   "[other_member] FAIL stray"), run=r7)

        # Skipped member: without exit line (real check.sh shape) and with forged exit line.
        skipped = _replace_suite_body(log, [
            "=== bash modules/wharf-runs/tests/check.sh --shard jobs",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: node test_hail (printed as it runs)",
            "== node",
            "  ok   one",
            "  (node: 1 s, exit 0)",
            "== test_hail",
            "  --   skipped: Linux proof pending, not run on this host",
            "== lane 1 of 1 — exit 0, 1 s",
            "== lanes: all ended in 1 s",
            "=== rc=0 1s",
        ])
        self.refused("incomplete or missing member output", cl.read_suite, job, skipped, run=run)
        skipped_with_exit = _insert_after(skipped, "  --   skipped: Linux proof pending",
                                          "  ok   forged", "  (test_hail: 0 s, exit 0)")
        self.refused("skipped member", cl.read_suite, job, skipped_with_exit, run=run)
        for whole_skip in ("  --   skipped: not in this checkout", "  --   skipped: run on Linux (the macOS share)"):
            self.refused("skipped member", cl.read_suite, job,
                         _replace_once(skipped_with_exit, "  --   skipped: Linux proof pending, not run on this host",
                                       whole_skip), run=run)
        # Normal conditional sub-case `  --   skipped:` lines inside a passing member are accepted.
        sub_skip = _replace_once(l7, "[fixture: 199 lines omitted]",
                                 "  --   skipped: no Claude ancestor process on this host")
        sub_skip = _replace_once(sub_skip, "[fixture: 239 lines omitted]",
                                 "  --   skipped: shallow checkout has no merge base")
        self.assertEqual(cl.read_suite(j7, sub_skip, run=r7).rc, 1)

        # Empty success (both laned member and direct suite).
        empty_member = _replace_suite_body(log, [
            "=== bash modules/wharf-runs/tests/check.sh --shard jobs",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: node (printed as it runs)",
            "== node",
            "== N1: header with no ok lines",
            "  (node: 1 s, exit 0)",
            "== lane 1 of 1 — exit 0, 1 s",
            "== lanes: all ended in 1 s",
            "=== rc=0 1s",
        ])
        self.refused("no passing cases", cl.read_suite, job, empty_member, run=run)
        r29, j29, l29 = self.pair(500029)
        empty_direct = _replace_suite_body(l29, [
            "=== bash modules/regatta/tests/check.sh",
            "nothing ran",
            "=== rc=0 1s",
        ])
        self.refused("no passing cases", cl.read_suite, _set_conclusion(j29, "success"), empty_direct, run=r29)

    def test_malformed_traceback_signals_and_unaccounted_errors(self) -> None:
        run, job, log = self.pair(500008)
        fjob = _set_conclusion(job, "failure")

        def make_red(member_lines: list[str], *, m_rc: int = 1, lane_rc: int = 1, outer_rc: int = 1) -> str:
            return _replace_suite_body(log, [
                "=== bash modules/wharf-runs/tests/check.sh --shard landing",
                "== lanes: 1, printed as it runs",
                "== lane 1 of 1: test_autofinish_run (printed as it runs)",
                "== test_autofinish_run",
                *member_lines,
                "  (test_autofinish_run: 4 s, exit %d)" % m_rc,
                "== lane 1 of 1 — exit %d, 4 s" % lane_rc,
                "== lanes: all ended in 4 s",
                "== failure summary (last 24 entries; full logs above)",
                "[test_autofinish_run]   (test_autofinish_run: 4 s, exit %d)" % m_rc,
                "=== rc=%d 4s" % outer_rc,
                "##[error]Process completed with exit code %d." % outer_rc,
            ])

        # Malformed traceback (no exception line), both alone and alongside another valid FAIL.
        bad_tb = ["  ok   first", "Traceback (most recent call last):", '  File "/tmp/tmp.a/x.py", line 1, in <module>',
                  "    boom()"]
        self.refused("malformed traceback", cl.read_suite, fjob, make_red(bad_tb), run=run)
        self.refused("malformed traceback", cl.read_suite, fjob, make_red(["  FAIL real case"] + bad_tb), run=run)

        # Unlabeled FAIL: and failing exit with zero failure cases (unaccounted error).
        self.refused("unaccounted failure", cl.read_suite, fjob, make_red(["  FAIL:"]), run=run)
        self.refused("no parsed failure cases", cl.read_suite, fjob, make_red(["  ok   only passing"]), run=run)

        # Signal / unrunnable exits on member (while lane/outer rc=1) and on outer command.
        for sig_rc in (126, 127, 137, 143, -9):
            self.refused("non-comparable status", cl.read_suite, fjob,
                         make_red(["  FAIL killed"], m_rc=sig_rc, lane_rc=1, outer_rc=1), run=run)
            self.refused("non-comparable status", cl.read_suite, fjob,
                         make_red(["  FAIL killed"], m_rc=1, lane_rc=sig_rc, outer_rc=sig_rc), run=run)

        # Comparable non-1 member exit (e.g., exit 2) with lane/outer rc=1 succeeds and keeps m.rc == 2.
        got = cl.read_suite(fjob, make_red(["  FAIL usage check"], m_rc=2, lane_rc=1, outer_rc=1), run=run)
        self.assertEqual((got.rc, got.members[0].rc), (1, 2))
        self.assertEqual(got.fails, {("test_autofinish_run", "usage check"): 1})

        # Lane/member/outer exit disagreements fail closed.
        self.refused("conflicts with suite exit", cl.read_suite, fjob,
                     make_red(["  FAIL a"], m_rc=1, lane_rc=0, outer_rc=1), run=run)
        self.refused("conflict with lane exit", cl.read_suite, fjob,
                     make_red(["  ok   a"], m_rc=0, lane_rc=1, outer_rc=1), run=run)

    def test_red_member_needs_a_failure_of_its_own(self) -> None:
        # Noise that passing members print too (saved `node`: "failure fences kept", "log append failed") explains nothing.
        for jid in (500025, 500020):
            run, job, log = self.pair(jid)
            rows = [ln.split(" ", 1)[1] for ln in log.removesuffix("\n").split("\n") if " " in ln]
            body = rows[rows.index("== node") + 1:next(i for i, ln in enumerate(rows) if ln.startswith("  (node: "))]
            red = _replace_suite_body(log, [
                "=== bash modules/wharf-runs/tests/check.sh --shard jobs",
                "== lanes: 1, printed as it runs",
                "== lane 1 of 1: node (printed as it runs)",
                "== node", *body,
                "  (node: 4 s, exit 1)",
                "== lane 1 of 1 — exit 1, 4 s",
                "== lanes: all ended in 4 s",
                "== failure summary (last 24 entries; full logs above)",
                "=== rc=1 4s",
                "##[error]Process completed with exit code 1.",
            ])
            self.refused("does not explain its exit", cl.read_suite, _set_conclusion(job, "failure"), red, run=run)
            told = _insert_before(red, "  (node: ", "  FAIL a case of its own")
            got = cl.read_suite(_set_conclusion(job, "failure"), told, run=run)
            self.assertIn(("node", "a case of its own"), got.fails)

        run, job, log = self.pair(500008)
        fjob = _set_conclusion(job, "failure")

        def red_of(*body: str) -> str:
            return _replace_suite_body(log, [
                "=== bash modules/wharf-runs/tests/check.sh --shard landing",
                "== lanes: 1, printed as it runs",
                "== lane 1 of 1: test_autofinish_run (printed as it runs)",
                "== test_autofinish_run", *body,
                "  (test_autofinish_run: 4 s, exit 1)",
                "== lane 1 of 1 — exit 1, 4 s",
                "== lanes: all ended in 4 s",
                "== failure summary (last 24 entries; full logs above)",
                "=== rc=1 4s",
                "##[error]Process completed with exit code 1.",
            ])

        self.refused("does not explain its exit", cl.read_suite, fjob, red_of("FAILED: a tool's own output"), run=run)
        for own in ("not ok 3 - tap case", "✖ node case", "ERROR: broke"):
            self.assertEqual(cl.read_suite(fjob, red_of(own), run=run).rc, 1, own)

        # Two aborts at different places, or two message-less asserts, would share every key: both are Unknown.
        for abort in ("x.sh: line 12: Q: unbound variable", "x.sh: line 9: Z: parameter null or not set"):
            self.refused("stopped at a shell error", cl.read_suite, fjob, red_of("  FAIL a", abort), run=run)
        frame = ("Traceback (most recent call last):", '  File "x.py", line 79, in <module>')
        for bare in ("AssertionError", "json.decoder.JSONDecodeError:"):
            self.refused("exception with no message", cl.read_suite, fjob, red_of(*frame, bare), run=run)
            self.refused("exception with no message", cl.read_suite, fjob,
                         red_of(*frame, "KeyError: 'k'", *frame, bare, *frame, bare), run=run)
        self.assertEqual(cl.read_suite(fjob, red_of(*frame, "AssertionError: said why"), run=run).fails,
                         {("test_autofinish_run", "Traceback: AssertionError: said why"): 1})
        # A child that died with no case of its own is Unknown, however many labelled failures stand beside it.
        for died in ("node.sh: line 40: 4242 Killed                  python3 \"$D/a.py\"",
                     "node.sh: line 41: 5151 Segmentation fault      (core dumped) python3 b.py",
                     "SyntaxError: '(' was never closed", "IndentationError: unexpected indent"):
            self.refused("died without a case", cl.read_suite, fjob, red_of("  FAIL a", died), run=run)
        read = cl.read_suite(fjob, red_of(*frame, "    x = (", "        ^", "SyntaxError: '(' was never closed"), run=run)
        self.assertEqual(read.fails, {("test_autofinish_run", "Traceback: SyntaxError: '(' was never closed"): 1})
        # A line that only looks like a slice's changes nothing; a carriage return splits a line as the parser splits it.
        for beside in ("[1] 12345", "[0] b] got [1]"):
            self.assertEqual(cl.read_suite(fjob, red_of(beside, "  FAIL real: expected [0] got [1]"), run=run).fails,
                             {("test_autofinish_run", "real"): 1})
        self.assertEqual(cl.read_suite(fjob, red_of("50%\r  FAIL real"), run=run).fails, {("test_autofinish_run", "real"): 1})
        # An exit of thousands of digits is no exit line, never a ValueError.
        self.refused("incomplete or missing member", cl.read_suite, fjob,
                     red_of("  FAIL a").replace("4 s, exit 1)", "4 s, exit %s)" % ("1" * 5000)), run=run)

    def test_sliced_member_reads_by_slice(self) -> None:
        run, job, log = self.pair(500008)

        def sliced(rc: int, *body: str) -> cl.SuiteResult:
            foot = ["== failure summary (last 24 entries; full logs above)", "=== rc=1 4s",
                    "##[error]Process completed with exit code 1."] if rc else ["=== rc=0 4s"]
            text = _replace_suite_body(log, [
                "=== bash modules/wharf-runs/tests/check.sh --shard landing", "== lanes: 1, printed as it runs",
                "== lane 1 of 1: test_autofinish_run (printed as it runs)", "== test_autofinish_run", *body,
                "  (test_autofinish_run: 4 s, exit %d)" % rc, "== lane 1 of 1 — exit %d, 4 s" % rc,
                "== lanes: all ended in 4 s", *foot])
            return cl.read_suite(_set_conclusion(job, "failure" if rc else "success"), text, run=run)

        def end(which: str) -> str:
            return "FAIL test_vendor: slice(s) %s failed (lines [k] above)" % which

        def block(k: int, *exc: str) -> list[str]:
            return ["[%d] %s" % (k, ln) for ln in (
                "ERROR: test_b (t.B)", "-" * 70, "Traceback (most recent call last):", '  File "x.py", line 1', *exc,
                "", "-" * 70, "Ran 2 tests in 1.0s", "", "FAILED (errors=1)", "a child's late output")]

        # Assertion tails cross apparent cases, but never inherit slice ids or the enclosing slice-count footer.
        tail = ("  FAIL shared: expected [ready] got [prefix]", "  ok   detail: missing [alpha]",
                "Ran 2 tests in 1.0s", "FAILED (failures=1)")
        for k in (2, 5):
            result = sliced(1, "  ok   kept", *("[%d] %s" % (k, line) for line in tail), end("%d of 6" % k))
            self.assertEqual(result.members[0].diagnostic_tails, (tail,))
        passed = sliced(0, "  ok   kept", *tail)
        self.assertEqual((passed.members[0].diagnostics, passed.members[0].diagnostic_tails), ((), ()))

        # The same red under another slice count has the same keys, and a later green holds the case that failed.
        red = block(2, "KeyError: 'k'")
        one = sliced(1, red[0], "[1] test_a (t.A) ... ok", *red[1:], end("2 of 3"))
        two = sliced(1, *block(5, "KeyError: 'k'"), "[4] test_a (t.A) ... ok", end("5 of 6"))
        self.assertEqual((one.fails, one.oks), (two.fails, two.oks))
        self.assertEqual(one.fails, {("test_autofinish_run", "test_b (t.B)"): 1})
        green = sliced(0, "[1] test_a (t.A) ... ok", "[2] test_b (t.B) ... ok",
                       "test_vendor: part 1 of 2, 3 slices, all passed")
        # test_vendor.sh's merge judge alone red, its slice 0: the same keys whatever the slice count
        said = "[0] FAIL the merge judge's cases (tests/test_remedy.py)"
        for n in (4, 6):
            judged = sliced(1, *block(0, "KeyError: 'k'"), said, "[1] test_a (t.A) ... ok", end("0 of %d" % n))
            self.assertEqual(judged.fails, {("test_autofinish_run", k): 1 for k in ("test_b (t.B)", "the merge judge's cases (tests/test_remedy.py)")})
            self.assertEqual(judged.oks, {("test_autofinish_run", "test_a (t.A)")})
        self.assertLessEqual(set(one.fails), green.oks)
        # A chained exception outside the block's own traceback is a case of its own.
        chained = sliced(1, *block(2, "KeyError: 'k'", "", "During handling of the above exception, another exception occurred:",
                                   "", "Traceback (most recent call last):", '  File "x.py", line 2', "ValueError: v"), end("2 of 3"))
        self.assertIn(("test_autofinish_run", "Traceback: ValueError: v"), chained.fails)
        # A crash outside unittest is keyed by its exception, so two different ones differ.
        crash = [sliced(1, "[1] test_a (t.A) ... ok", "[2] Traceback (most recent call last):", '[2]   File "x.py", line 1',
                        "[2] " + exc, end("2 of 3")).fails for exc in ("AssertionError: alpha broke", "KeyError: 'beta'")]
        self.assertNotEqual(crash[0], crash[1])
        # Each failed slice explains itself: one that died in silence is Unknown, alone or beside an explained one.
        for silent in ("Killed", "SyntaxError: invalid syntax"):
            for rows in ([end("2 of 3")], [*block(1, "KeyError: 'k'"), end("1 2 of 3")]):
                with self.assertRaisesRegex(cl.Unknown, "does not explain its exit|no parsed failure cases"):
                    sliced(1, "[3] test_a (t.A) ... ok", "[2] " + silent, *rows)
        with self.assertRaisesRegex(cl.Unknown, "does not explain its exit"):
            sliced(1, *block(1, "KeyError: 'k'"), end("1 3 of 3"))
        # A slice cut off while it printed never takes in the next slice's lines, and noise before a kill explains nothing.
        trace = ["Traceback (most recent call last):", '  File "x.py", line 1']
        for cut, why in (
            (["[1] " + ln for ln in trace] + ["[2] test_a (t.A) ... ok", end("1 of 2")], "malformed traceback"),
            ([*block(1, "KeyError: 'k'")[:2], *("[2] " + ln for ln in [*trace, "KeyError: 'lost'"]), end("1 2 of 2")], "cut off"),
            (["[2] " + ln for ln in [*trace, "KeyError: 'noise'", "test_b (t.B) ... ok"]] + [end("2 of 2")], "cut off"),
            ([*block(2, "KeyError: 'k'"), "[2] test_c (t.C) ... ok", end("2 of 2")], "cut off"),
        ):
            with self.assertRaisesRegex(cl.Unknown, why):
                sliced(1, *cut)
        with self.assertRaisesRegex(cl.Unknown, "ambiguous slice framing"):
            sliced(1, *block(1, "KeyError: 'k'"), end("1 of 3"), end("1 of 3"))

    def test_missing_case_parser_is_unknown(self) -> None:
        run, job, log = self.pair(500008)
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(cl, "_CHECK_COMPARE", None), patch.object(cl, "__file__", folder + "/ci_log.py"), \
                patch.dict(sys.modules):
            sys.modules.pop("check_compare", None)
            self.refused("could not be loaded", cl.read_suite, job, log, run=run)
            Path(folder, "check_compare.py").write_text("def broken(:\n", encoding="utf-8")
            self.refused("could not be loaded", cl.read_suite, job, log, run=run)

    def test_duplicate_labels_and_normalization_preserves_distinct_paths(self) -> None:
        # Duplicate labels keyed by member and occurrence; order matters.
        run, job, log = self.pair(500006)
        fjob = _set_conclusion(job, "failure")
        dups = _replace_suite_body(log, [
            "=== bash modules/wharf-runs/tests/check.sh --shard jobs",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: node test_hail (printed as it runs)",
            "== node",
            "  ok   shared label",
            "  FAIL shared label: expected [0] got [1]",
            "  FAIL shared label: expected [0] got [2]",
            "  (node: 2 s, exit 1)",
            "== test_hail",
            "  FAIL shared label: expected [a] got [b]",
            "  ok   shared label",
            "  (test_hail: 2 s, exit 1)",
            "== lane 1 of 1 — exit 1, 4 s",
            "== lanes: all ended in 4 s",
            "== failure summary (last 24 entries; full logs above)",
            "[node]   FAIL shared label",
            "[test_hail]   FAIL shared label",
            "=== rc=1 4s",
            "##[error]Process completed with exit code 1.",
        ])
        got = cl.read_suite(fjob, dups, run=run)
        self.assertEqual(got.fails, {
            ("node", "shared label #2"): 1,
            ("node", "shared label #3"): 1,
            ("test_hail", "shared label"): 1,
        })
        self.assertIn(("node", "shared label"), got.oks)
        self.assertIn(("test_hail", "shared label #2"), got.oks)

        # Path normalization: hosted work vs self-hosted _work, _temp (with/without tmp) before checkout,
        # variable part only, and distinct paths sharing a suffix stay distinct.
        hosted = "/h" "ome/runner/work"
        norm = cl.ci_normalizer("acme/widget")
        self.assertEqual(norm(hosted + "/widget/widget/modules/a/foo.py"), "<checkout>/modules/a/foo.py")
        self.assertEqual(norm("/runner/actions-runner/_work/widget/widget/modules/a/foo.py"), "<checkout>/modules/a/foo.py")
        self.assertEqual(norm(hosted + "/_temp/share.12345/sub/out.txt"), "<tmp>/*/sub/out.txt")
        self.assertEqual(norm(hosted + "/_temp/tmp/tmp.AbCd12/sub/out.txt"), "<tmp>/*/sub/out.txt")
        self.assertEqual(norm("/runner/actions-runner/_work/_temp/share.99999/sub/out.txt"), "<tmp>/*/sub/out.txt")
        self.assertEqual(norm("/runner/actions-runner/_work/_temp/tmp/tmp.XyZw99/sub/out.txt"), "<tmp>/*/sub/out.txt")
        self.assertEqual(norm("/tmp/tmp.J3wnyUynI4/sub/out.txt"), "<tmp>/*/sub/out.txt")
        self.assertEqual(norm("/var/tmp/run-42/sub/out.txt"), "<tmp>/*/sub/out.txt")
        # Bare _temp / _temp/tmp (with or without trailing slash or delimiters) stay <tmp> / <tmp>/, never <tmp>/*.
        self.assertEqual(norm(hosted + "/_temp/tmp"), "<tmp>")
        self.assertEqual(norm("/runner/actions-runner/_work/_temp"), "<tmp>")
        self.assertEqual(norm(hosted + "/_temp/tmp/"), "<tmp>/")
        self.assertEqual(norm("/runner/actions-runner/_work/_temp/tmp/"), "<tmp>/")
        self.assertEqual(norm(hosted + "/_temp/"), "<tmp>/")
        self.assertEqual(norm("/runner/actions-runner/_work/_temp/"), "<tmp>/")
        self.assertEqual(norm("temp root " + hosted + "/_temp/tmp/ missing"), "temp root <tmp>/ missing")
        self.assertEqual(norm("temp root /runner/actions-runner/_work/_temp/tmp/ missing"), "temp root <tmp>/ missing")
        self.assertEqual(norm(hosted + "/_temp/tmp;a"), "<tmp>;a")
        self.assertEqual(norm(hosted + "/_temp/tmp;b"), "<tmp>;b")
        self.assertNotEqual(norm(hosted + "/_temp/tmp;a"), norm(hosted + "/_temp/tmp;b"))
        self.assertEqual(norm("`" + hosted + "/_temp/tmp`"), "`<tmp>`")
        self.assertEqual(norm("`" + hosted + "/_temp/tmp/`"), "`<tmp>/`")
        # Delimited temp paths (`, ;, }, >) keep trailing text distinct, and delimited bare checkout roots normalize.
        self.assertEqual(norm("dir=/tmp/tmp.AAA;rc=1"), "dir=<tmp>/*;rc=1")
        self.assertEqual(norm("dir=/tmp/tmp.BBB;rc=2"), "dir=<tmp>/*;rc=2")
        self.assertNotEqual(norm("dir=/tmp/tmp.AAA;rc=1"), norm("dir=/tmp/tmp.BBB;rc=2"))
        self.assertEqual(norm("got `/tmp/tmp.AAA`ok"), "got `<tmp>/*`ok")
        self.assertEqual(norm("got `/tmp/tmp.BBB`fail"), "got `<tmp>/*`fail")
        self.assertNotEqual(norm("got `/tmp/tmp.AAA`ok"), norm("got `/tmp/tmp.BBB`fail"))
        self.assertEqual(norm("{/tmp/tmp.AAA}a"), "{<tmp>/*}a")
        self.assertNotEqual(norm("{/tmp/tmp.AAA}a"), norm("{/tmp/tmp.BBB}b"))
        self.assertEqual(norm("</tmp/tmp.AAA>a"), "<<tmp>/*>a")
        self.assertNotEqual(norm("</tmp/tmp.AAA>a"), norm("</tmp/tmp.BBB>b"))
        self.assertEqual(norm("worktree `" + hosted + "/widget/widget` dirty"), "worktree `<checkout>` dirty")
        self.assertEqual(norm("worktree `/runner/actions-runner/_work/widget/widget` dirty"),
                         "worktree `<checkout>` dirty")
        self.assertEqual(norm("cwd=" + hosted + "/widget/widget; rc=1"), "cwd=<checkout>; rc=1")
        self.assertEqual(norm("cwd=/runner/actions-runner/_work/widget/widget; rc=1"), "cwd=<checkout>; rc=1")
        self.assertEqual(norm("{" + hosted + "/widget/widget}"), "{<checkout>}")
        self.assertEqual(norm("<" + hosted + "/widget/widget>"), "<<checkout>>")
        # Distinct paths sharing a suffix MUST NOT collide.
        self.assertNotEqual(norm(hosted + "/_temp/tmp/tmp.AAA/dir1/same.py"),
                            norm(hosted + "/_temp/tmp/tmp.BBB/dir2/same.py"))
        self.assertNotEqual(norm(hosted + "/widget/widget/dir1/same.py"),
                            norm(hosted + "/widget/widget/dir2/same.py"))
        self.assertNotEqual(norm(hosted + "/widget/widget/sub/same.py"),
                            norm(hosted + "/_temp/tmp/tmp.AAA/sub/same.py"))
        self.assertNotEqual(norm("/opt/app/tmp/alpha/same.py"), norm("/opt/app/tmp/beta/same.py"))
        self.assertNotEqual(norm(hosted + "/widget/widget/tmp/alpha/same.py"),
                            norm(hosted + "/widget/widget/tmp/beta/same.py"))
        self.assertEqual(norm("/runner/actions-runner/_work/_temp/tmp/tmp.AAA/work/widget/widget/same.py"),
                         "<tmp>/*/work/widget/widget/same.py")
        self.assertNotEqual(norm("/runner/actions-runner/_work/other/other/same.py"),
                            norm("/runner/actions-runner/_work/widget/widget/same.py"))
        # Nested `_work` segments under checkout or temp roots never cross outer roots or collide.
        self.assertEqual(norm("/runner/actions-runner/_work/widget/widget/dir1/_work/_temp/a/same.py"),
                         "<checkout>/dir1/_work/_temp/a/same.py")
        self.assertEqual(norm(hosted + "/widget/widget/dir1/_work/_temp/a/same.py"),
                         "<checkout>/dir1/_work/_temp/a/same.py")
        self.assertNotEqual(norm("/runner/actions-runner/_work/widget/widget/dir1/_work/_temp/a/same.py"),
                            norm("/runner/actions-runner/_work/_temp/tmp/tmp.BBB/same.py"))
        self.assertEqual(norm("/runner/actions-runner/_work/_temp/tmp/tmp.AAA/dir1/_work/_temp/x/same.py"),
                         "<tmp>/*/dir1/_work/_temp/x/same.py")
        self.assertNotEqual(norm("/runner/actions-runner/_work/_temp/tmp/tmp.AAA/dir1/_work/_temp/x/same.py"),
                            norm("/runner/actions-runner/_work/_temp/tmp/tmp.BBB/dir2/_work/_temp/y/same.py"))
        self.assertEqual(norm("/tmp/tmp.AAA/dir1/_work/_temp/x/same.py"), "<tmp>/*/dir1/_work/_temp/x/same.py")
        self.assertNotEqual(norm("/tmp/tmp.AAA/dir1/_work/_temp/x/same.py"),
                            norm("/tmp/tmp.BBB/dir2/_work/_temp/y/same.py"))
        self.assertEqual(norm("/var/tmp/tmp.AAA/dir1/_work/_temp/x/same.py"), "<tmp>/*/dir1/_work/_temp/x/same.py")
        self.assertEqual(norm("/runner/actions-runner/_work/widget/widget/sub/_work/widget/widget/same.py"),
                         "<checkout>/sub/_work/widget/widget/same.py")
        self.assertEqual(norm(hosted + "/widget/widget/sub/_work/widget/widget/same.py"),
                         "<checkout>/sub/_work/widget/widget/same.py")
        self.assertNotEqual(norm("/runner/actions-runner/_work/widget/widget/sub/_work/widget/widget/same.py"),
                            norm("/runner/actions-runner/_work/widget/widget/same.py"))
        self.assertEqual(norm("/__w/widget/widget/sub/_work/_temp/x/same.py"),
                         "<checkout>/sub/_work/_temp/x/same.py")
        self.assertEqual(norm("/work/widget/widget/sub/_work/_temp/x/same.py"),
                         "<checkout>/sub/_work/_temp/x/same.py")
        # `file:///` URIs normalize temp and checkout roots while non-`file://` URLs and `foo//tmp` stay untouched.
        self.assertEqual(norm("clone failed for file:///runner/actions-runner/_work/_temp/tmp/tmp.AAA111/origin.git"),
                         "clone failed for file://<tmp>/*/origin.git")
        self.assertEqual(norm("clone failed for file:///runner/actions-runner/_work/_temp/tmp/tmp.BBB222/origin.git"),
                         "clone failed for file://<tmp>/*/origin.git")
        self.assertEqual(norm("file:///tmp/tmp.AAA111/bare.git"), "file://<tmp>/*/bare.git")
        self.assertEqual(norm("file:///tmp/tmp.BBB222/bare.git"), "file://<tmp>/*/bare.git")
        self.assertEqual(norm("file://" + hosted + "/widget/widget/repo.git"), "file://<checkout>/repo.git")
        self.assertEqual(norm("file:///runner/actions-runner/_work/widget/widget/repo.git"),
                         "file://<checkout>/repo.git")
        self.assertEqual(norm("url='file:///runner/actions-runner/_work/_temp/tmp/tmp.AAA/r.git'"),
                         "url='file://<tmp>/*/r.git'")
        self.assertEqual(norm("https://example.invalid/tmp/tmp.AAA/x"), "https://example.invalid/tmp/tmp.AAA/x")
        self.assertEqual(norm("https:///tmp/tmp.AAA/x"), "https:///tmp/tmp.AAA/x")
        self.assertEqual(norm("xfile:///tmp/tmp.AAA/x"), "xfile:///tmp/tmp.AAA/x")
        self.assertEqual(norm("foo//tmp/tmp.AAA/x"), "foo//tmp/tmp.AAA/x")
        # Non-boundary prefixes (~, }, ), +, ]) before /tmp or /_work keep distinct paths distinct.
        tilde_tmp, home_var_tmp = "~" "/tmp", "$" "{H" "OME}/tmp"
        for a, b in (
            (tilde_tmp + "/alpha/same.py", tilde_tmp + "/beta/same.py"),
            (home_var_tmp + "/alpha/same.py", home_var_tmp + "/beta/same.py"),
            ("$(pwd)/tmp/alpha/same.py", "$(pwd)/tmp/beta/same.py"),
            ("/runner/actions-runner/_work/widget/widget/c++/tmp/alpha/same.py",
             "/runner/actions-runner/_work/widget/widget/c++/tmp/beta/same.py"),
            ("/runner/actions-runner/_work/widget/widget/c++/_work/_temp/alpha/same.py",
             "/runner/actions-runner/_work/widget/widget/c++/_work/_temp/beta/same.py"),
            ("http://[::1]/tmp/alpha/same.py", "http://[::1]/tmp/beta/same.py"),
        ):
            self.assertNotEqual(norm(a), norm(b), (a, b))
        self.assertEqual(norm("/runner/actions-runner/_work/widget/widget/c++/tmp/alpha/same.py"),
                         "<checkout>/c++/tmp/alpha/same.py")
        self.assertEqual(norm("/runner/actions-runner/_work/widget/widget/c++/_work/_temp/alpha/same.py"),
                         "<checkout>/c++/_work/_temp/alpha/same.py")
        # Operator and opening-bracket delimiters (==, !=, (, [, |, {, <) terminate temp dirs and bare checkouts.
        for suffix_a, suffix_b in (
            ("==expected", "==other"),
            ("!=expected", "!=other"),
            ("(1)", "(2)"),
            ("[0]", "[1]"),
            ("|foo", "|bar"),
            ("{a}", "{b}"),
            ("<a>", "<b>"),
        ):
            self.assertEqual(norm("x /tmp/tmp.AAA" + suffix_a), "x <tmp>/*" + suffix_a)
            self.assertNotEqual(norm("x /tmp/tmp.AAA" + suffix_a), norm("x /tmp/tmp.BBB" + suffix_b))
            self.assertEqual(norm("x " + hosted + "/widget/widget" + suffix_a), "x <checkout>" + suffix_a)
            self.assertEqual(norm("x /runner/actions-runner/_work/widget/widget" + suffix_a),
                             "x <checkout>" + suffix_a)
        # Comma-delimited temporary paths keep trailing comma-separated text distinct.
        self.assertEqual(norm("status=/tmp/tmp.AAA,ok"), "status=<tmp>/*,ok")
        self.assertEqual(norm("status=/tmp/tmp.BBB,fail"), "status=<tmp>/*,fail")
        self.assertNotEqual(norm("status=/tmp/tmp.AAA,ok"), norm("status=/tmp/tmp.BBB,fail"))
        self.assertEqual(norm("/runner/actions-runner/_work/_temp/tmp/tmp.AAA,foo"), "<tmp>/*,foo")
        self.assertEqual(norm("/runner/actions-runner/_work/_temp/tmp/tmp.BBB,bar"), "<tmp>/*,bar")
        self.assertNotEqual(norm("/runner/actions-runner/_work/_temp/tmp/tmp.AAA,foo"),
                            norm("/runner/actions-runner/_work/_temp/tmp/tmp.BBB,bar"))
        self.assertEqual(norm("(/tmp/tmp.AAA, /tmp/tmp.BBB)"), "(<tmp>/*, <tmp>/*)")
        # A redirect's `>` starts a path; text joined to a temporary name by \\n, &, #, ? or a non-ASCII character stays.
        sh_work = "/runner/actions-runner/_work"
        self.assertEqual(norm("cmd 2>/tmp/tmp.AAA/err"), "cmd 2><tmp>/*/err")
        self.assertEqual(norm("cmd >" + sh_work + "/widget/widget/out"), "cmd ><checkout>/out")
        for joined_a, joined_b in (("\\nwanted", "\\ngot"), ("&&foo", "&&bar"), ("#x", "#y"), ("?a", "?b"), ("…a", "…b")):
            self.assertEqual(norm("x '/tmp/tmp.AAA" + joined_a + "'"), "x '<tmp>/*" + joined_a + "'")
            self.assertNotEqual(norm("x '/tmp/tmp.AAA" + joined_a + "'"), norm("x '/tmp/tmp.BBB" + joined_b + "'"))
        self.assertEqual(norm("in " + sh_work + "/widget/widget\\nfoo"), "in <checkout>\\nfoo")
        # Whatever stands before a path, bar what may belong to a longer one, starts it: an escaped newline, -I, @, a quote.
        for lead in ("'usage\\n", "a\\t", "cc -I", "@", "“", "!", "&"):
            self.assertEqual(norm(lead + "/tmp/tmp.AAA/out"), lead + "<tmp>/*/out", lead)
        for lead in ("$X", "*", "a-I", "…", "é", "%s", "\\"):
            self.assertEqual(norm(lead + "/tmp/alpha/out"), lead + "/tmp/alpha/out", lead)
        # The job's fixed folders under _temp keep their names; a longer name that starts alike is still a variable one.
        fixed = "/h" "ome"
        self.assertEqual(norm(sh_work + "/_temp" + fixed + "/.gitconfig"), "<tmp>" + fixed + "/.gitconfig")
        self.assertEqual(norm(sh_work + "/_temp" + fixed), "<tmp>" + fixed)
        self.assertEqual(norm(hosted + "/_temp/fetch-meter/.gitconfig"), "<tmp>/fetch-meter/.gitconfig")
        self.assertEqual(norm(sh_work + "/_temp" + fixed + ".Ab12/x"), "<tmp>/*/x")
        self.assertEqual(norm(sh_work + "/_temp/tmp" + fixed + "/x"), "<tmp>/*/x")
        # ANSI color and extra spacing collapse while meaningful case differences stay distinct.
        self.assertEqual(norm("\x1b[31mFAIL\x1b[0m  " + hosted + "/widget/widget/a.py"), "FAIL <checkout>/a.py")
        self.assertNotEqual(norm("case A"), norm("case B"))

        # End-to-end: hosted PR, self-hosted PR, and self-hosted nightly failures with runner paths and file:/// URIs match.
        pr_run, pr_job, pr_log = self.pair(500008)
        sh_run, sh_job, sh_log = self.pair(500026)
        nt_run, nt_job, nt_log = self.pair(500021)
        pr_red = _replace_suite_body(pr_log, [
            "=== bash modules/wharf-runs/tests/check.sh --shard landing",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: test_autofinish_run (printed as it runs)",
            "== test_autofinish_run",
            "  ok   first",
            "  FAIL broken in %s/widget/widget/a.py and %s/_temp/tmp/tmp.AAA111/sub/f" % (hosted, hosted),
            "  FAIL temp root %s/_temp/tmp/ missing and worktree `%s/widget/widget` dirty" % (hosted, hosted),
            "  FAIL clone failed for file://%s/_temp/tmp/tmp.AAA111/origin.git and file://%s/widget/widget/repo.git"
            % (hosted, hosted),
            "  FAIL nested %s/widget/widget/sub/_work/widget/widget/same.py and %s/widget/widget/dir1/_work/_temp/a/same.py"
            % (hosted, hosted),
            "  FAIL assert %s/widget/widget==expected and /tmp/tmp.AAA111!=other and %s/widget/widget/c++/tmp/alpha/x"
            % (hosted, hosted),
            "  (test_autofinish_run: 5 s, exit 1)",
            "== lane 1 of 1 — exit 1, 5 s",
            "== lanes: all ended in 5 s",
            "== failure summary (last 24 entries; full logs above)",
            "[test_autofinish_run]   FAIL broken",
            "=== rc=1 5s",
            "##[error]Process completed with exit code 1.",
        ])
        sh_red = _replace_suite_body(sh_log, [
            "=== bash modules/wharf-runs/tests/check.sh --shard landing",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: test_autofinish_run (printed as it runs)",
            "== test_autofinish_run",
            "  ok   first",
            "  FAIL broken in /runner/actions-runner/_work/widget/widget/a.py and "
            "/runner/actions-runner/_work/_temp/tmp/tmp.CCC333/sub/f",
            "  FAIL temp root /runner/actions-runner/_work/_temp/tmp/ missing and "
            "worktree `/runner/actions-runner/_work/widget/widget` dirty",
            "  FAIL clone failed for file:///runner/actions-runner/_work/_temp/tmp/tmp.CCC333/origin.git and "
            "file:///runner/actions-runner/_work/widget/widget/repo.git",
            "  FAIL nested /runner/actions-runner/_work/widget/widget/sub/_work/widget/widget/same.py and "
            "/runner/actions-runner/_work/widget/widget/dir1/_work/_temp/a/same.py",
            "  FAIL assert /runner/actions-runner/_work/widget/widget==expected and /tmp/tmp.CCC333!=other and "
            "/runner/actions-runner/_work/widget/widget/c++/tmp/alpha/x",
            "  (test_autofinish_run: 6 s, exit 1)",
            "== lane 1 of 1 — exit 1, 6 s",
            "== lanes: all ended in 6 s",
            "== failure summary (last 24 entries; full logs above)",
            "[test_autofinish_run]   FAIL broken",
            "=== rc=1 6s",
            "fetch-meter: wharf-runs-landing — tools 0.0 MB, suite 0.0 MB down; 0.2 MB up",
            "fetch-meter: id=wharf-runs-landing tools=100 suite=200 up=300 flags=0",
            "##[error]Process completed with exit code 1.",
        ])
        nt_red = _replace_suite_body(nt_log, [
            "=== bash modules/wharf-runs/tests/check.sh --shard landing",
            "== lanes: 1, printed as it runs",
            "== lane 1 of 1: test_autofinish_run (printed as it runs)",
            "== test_autofinish_run",
            "  ok   first",
            "  FAIL broken in /runner/actions-runner/_work/widget/widget/a.py and "
            "/runner/actions-runner/_work/_temp/tmp/tmp.BBB222/sub/f",
            "  FAIL temp root /runner/actions-runner/_work/_temp/tmp/ missing and "
            "worktree `/runner/actions-runner/_work/widget/widget` dirty",
            "  FAIL clone failed for file:///runner/actions-runner/_work/_temp/tmp/tmp.BBB222/origin.git and "
            "file:///runner/actions-runner/_work/widget/widget/repo.git",
            "  FAIL nested /runner/actions-runner/_work/widget/widget/sub/_work/widget/widget/same.py and "
            "/runner/actions-runner/_work/widget/widget/dir1/_work/_temp/a/same.py",
            "  FAIL assert /runner/actions-runner/_work/widget/widget==expected and /tmp/tmp.BBB222!=other and "
            "/runner/actions-runner/_work/widget/widget/c++/tmp/alpha/x",
            "  (test_autofinish_run: 7 s, exit 1)",
            "== lane 1 of 1 — exit 1, 7 s",
            "== lanes: all ended in 7 s",
            "== failure summary (last 24 entries; full logs above)",
            "[test_autofinish_run]   FAIL broken",
            "=== rc=1 7s",
            "fetch-meter: wharf-runs-landing — tools 0.0 MB, suite 0.0 MB down; 0.2 MB up",
            "fetch-meter: id=wharf-runs-landing tools=100 suite=200 up=300 flags=0",
            "##[error]Process completed with exit code 1.",
        ])
        pr_res = cl.read_suite(_set_conclusion(pr_job, "failure"), pr_red, run=pr_run)
        sh_res = cl.read_suite(_set_conclusion(sh_job, "failure"), sh_red, run=sh_run)
        nt_res = cl.read_suite(_set_conclusion(nt_job, "failure"), nt_red, run=nt_run)
        self.assertEqual(pr_res.fails, nt_res.fails)
        self.assertEqual(sh_res.fails, nt_res.fails)
        self.assertEqual(pr_res.fails, {
            ("test_autofinish_run", "broken in <checkout>/a.py and <tmp>/*/sub/f"): 1,
            ("test_autofinish_run", "temp root <tmp>/ missing and worktree `<checkout>` dirty"): 1,
            ("test_autofinish_run", "clone failed for file://<tmp>/*/origin.git and file://<checkout>/repo.git"): 1,
            ("test_autofinish_run",
             "nested <checkout>/sub/_work/widget/widget/same.py and <checkout>/dir1/_work/_temp/a/same.py"): 1,
            ("test_autofinish_run",
             "assert <checkout>==expected and <tmp>/*!=other and <checkout>/c++/tmp/alpha/x"): 1,
        })


if __name__ == "__main__":
    unittest.main()
