#!/usr/bin/env python3
"""park-wakes-redo S45: audited workflow & setup profiles (bin/ci_profile.py).

Runs in-repo (replaying real check-linux.yml and check.yml plus mutations) and standalone with no private paths
present (exercising the exact same ProfileTable decision on synthetic public fixture blobs).
"""
from __future__ import annotations

import copy
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
if (HERE.parent / "bin").is_dir():
    sys.path.insert(0, str(HERE.parent / "bin"))
sys.path.insert(0, str(HERE))

import ci_examples as ce  # noqa: E402
import ci_profile as cp  # noqa: E402

REPO = HERE.parents[2] if len(HERE.parents) >= 3 else Path("/nonexistent")
ADDR = "ci" + chr(64) + "example.invalid"
ACT = cp.CHECKOUT_ACTION_SHA

# Synthetic public fixture blobs (zero private text; reusable offline by S52 when private paths are absent).
PUBLIC_BLOBS: dict[str, tuple[str, bytes]] = {
    ".circleci/parts/check-linux.yml": ("100644", b"# fixture part\n"),
    ".gitattributes": ("100644", b"TODO.md merge=union\n"),
    cp.PR_WORKFLOW: (
        "100644",
        b"name: fixture-pr\non:\n  pull_request:\njobs:\n  suite:\n    name: suite (${{ matrix.id }})\n"
        b"    steps:\n      - name: seed the checkout\n        run: echo seed\n      - uses: actions/checkout@v4\n"
        b"      - name: the twin's runner's tools\n        run: bash .github/ci/linux-tools.sh\n"
        b"      - name: the suite\n        run: |\n          export LINUX_TOOLS=1\n"
        b"          rc=0; bash .github/ci/share.sh linux \"${{ matrix.id }}\" || rc=$?\n          exit \"$rc\"\n",
    ),
    cp.MAIN_WORKFLOW: (
        "100644",
        b"name: fixture-main\non:\n  schedule:\n    - cron: '17 9 * * 1-6'\njobs:\n  nightly-linux:\n"
        b"    name: nightly-linux (${{ matrix.id }})\n    steps:\n      - uses: actions/checkout@v4\n"
        b"      - name: the runner's tools\n        run: bash .github/ci/linux-tools.sh\n"
        b"      - name: nightly ${{ matrix.id }}\n        env:\n          ID: ${{ matrix.id }}\n"
        b"        run: |\n          rc=0; bash .github/ci/share.sh linux \"$ID\" || rc=$?\n          exit \"$rc\"\n",
    ),
    ".github/ci/share.sh": ("100755", b"#!/usr/bin/env bash\n# fixture share\nexit 0\n"),
    ".github/ci/linux-ids": ("100644", b"wharf-runs-jobs\nwharf-runs-landing\n"),
    ".github/ci/linux-tools.sh": ("100755", b"#!/usr/bin/env bash\n# fixture tools\nexit 0\n"),
    ".github/ci/fetch-meter.sh": ("100755", b"#!/usr/bin/env bash\n# fixture meter\nexit 0\n"),
    "modules/wharf/bin/quality": ("100755", b"#!/usr/bin/env python3\n# fixture quality\n"),
    "modules/wharf/lib/qualitylib.py": ("100644", b"# fixture qualitylib\n"),
    "modules/wharf/settings/tools.json": ("100644", b'{"tools":{"ruff":{"version":"0.17.3"},"shellcheck":{"version":"0.11.0"}}}\n'),
}


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _fixture_parts(blobs: dict[str, tuple[str, bytes]] | None = None) -> tuple[cp.WorkflowAudit, cp.WorkflowAudit, cp.SetupAudit]:
    src = blobs or PUBLIC_BLOBS
    roots = {"HOME": "runner-temp-home", "TMPDIR": "runner-temp-tmp",
             "GIT_CONFIG_GLOBAL": "runner-temp-gitconfig", "PATH": "linux-path-file"}
    pr_wf = cp.WorkflowAudit(
        id="fixture-pr-v1", side="pr", event="pull_request",
        workflow=cp.BlobPin(cp.PR_WORKFLOW, src[cp.PR_WORKFLOW][0], _sha256(src[cp.PR_WORKFLOW][1])),
        job_prefix="suite (", checkout_action=cp.CHECKOUT_ACTION, checkout_action_sha=ACT,
        allow_seed=True, checkout_depth=0, persist_credentials=False,
        checkout_step="Run actions/checkout@v4", seed_step="seed the checkout",
        tools_step="the twin's runner's tools", suite_step_fmt="the suite",
        container="", working_directory="", shell_bookkeeping=("rc=0;",),
        exports={"LINUX_TOOLS": "1"}, self_hosted_roots=roots, setup_group="fixture-setup-v1",
    )
    main_wf = cp.WorkflowAudit(
        id="fixture-main-v1", side="main", event="schedule",
        workflow=cp.BlobPin(cp.MAIN_WORKFLOW, src[cp.MAIN_WORKFLOW][0], _sha256(src[cp.MAIN_WORKFLOW][1])),
        job_prefix="nightly-linux (", checkout_action=cp.CHECKOUT_ACTION, checkout_action_sha=ACT,
        allow_seed=False, checkout_depth=1, persist_credentials=True,
        checkout_step="Run actions/checkout@v4", seed_step="",
        tools_step="the runner's tools", suite_step_fmt="nightly {id}",
        container="", working_directory="", shell_bookkeeping=("rc=0;",),
        exports={"ID": "{id}"}, self_hosted_roots=roots, setup_group="fixture-setup-v1",
    )
    setup = cp.SetupAudit(
        id="fixture-setup-v1", group="fixture-setup-v1",
        blobs=tuple(cp.BlobPin(p, src[p][0], _sha256(src[p][1])) for p in cp.SETUP_PATHS),
        tool_pins={"claude_cli": "2.1.302", "node_major": "22", "ruff": "0.17.3",
                   "shellcheck": "0.11.0", "websockets": "15.0.1"},
        share_verb="share.sh linux", fetch_meter=True,
    )
    return pr_wf, main_wf, setup


def public_fixture_table(blobs: dict[str, tuple[str, bytes]] | None = None) -> cp.ProfileTable:
    """Isolated ProfileTable over synthetic public fixture blobs; never touches cp.PRODUCTION."""
    pr_wf, main_wf, setup = _fixture_parts(blobs)
    return cp.ProfileTable((pr_wf, main_wf), (setup,))


def _git_bytes(repo: Path, cfg: Path, *args: str, stamp: str = "2026-12-26T00:00:00Z", inp: bytes | None = None) -> bytes:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=str(cfg), GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
    return subprocess.check_output(["git", "-C", str(repo), *args], input=inp, env=env, stderr=subprocess.PIPE)


def _git(repo: Path, cfg: Path, *args: str, stamp: str = "2026-12-26T00:00:00Z", inp: bytes | None = None) -> str:
    return _git_bytes(repo, cfg, *args, stamp=stamp, inp=inp).decode().strip()


def _write_blobs(repo: Path, blobs: dict[str, tuple[str, bytes]]) -> None:
    for rel, (mode, raw) in blobs.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
        p.chmod(0o755 if mode == "100755" else 0o644)


def seed_repo(root: Path, blobs: dict[str, tuple[str, bytes]], *,
              head_edits: dict[str, tuple[str, bytes]] | None = None,
              head_deletes: tuple[str, ...] = (),
              base_edits: dict[str, tuple[str, bytes]] | None = None,
              merge_edits: dict[str, tuple[str, bytes]] | None = None,
              merge_stamp: str = "2026-12-26T03:41:00Z") -> dict[str, str]:
    """Create a real scratch Git repo with fork -> base, head, and 2-parent merge(base, head)."""
    root.mkdir(parents=True, exist_ok=True)
    cfg = root / "gitconfig"
    cfg.write_text("[user]\n\tname = Fixture\n\temail = %s\n[init]\n\tdefaultBranch = main\n"
                   "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n" % ADDR)
    repo = root / "repo"
    repo.mkdir()
    _git(repo, cfg, "init", "-q", "-b", "main")
    _write_blobs(repo, blobs)
    (repo / "README.md").write_text("base\n")
    _git(repo, cfg, "add", "-A")
    _git(repo, cfg, "commit", "-qm", "fixture: fork", stamp="2026-12-25T12:00:00Z")
    fork = _git(repo, cfg, "rev-parse", "HEAD")

    _git(repo, cfg, "checkout", "-qb", "topic-3")
    if head_edits:
        _write_blobs(repo, head_edits)
    for rel in head_deletes:
        (repo / rel).unlink()
    (repo / "topic.txt").write_text("pr change\n")
    _git(repo, cfg, "add", "-A")
    _git(repo, cfg, "commit", "-qm", "fixture: pr head", stamp="2026-12-26T03:40:00Z")
    head = _git(repo, cfg, "rev-parse", "HEAD")

    _git(repo, cfg, "checkout", "-q", "main")
    if base_edits:
        _write_blobs(repo, base_edits)
    (repo / "main.txt").write_text("main move\n")
    _git(repo, cfg, "add", "-A")
    _git(repo, cfg, "commit", "-qm", "fixture: main base", stamp="2026-12-26T03:30:00Z")
    base = _git(repo, cfg, "rev-parse", "HEAD")

    _git(repo, cfg, "checkout", "-q", "--detach", base)
    _git(repo, cfg, "merge", "--no-ff", "--no-commit", head, stamp=merge_stamp)
    if merge_edits:
        _write_blobs(repo, merge_edits)
        _git(repo, cfg, "add", "-A")
    _git(repo, cfg, "commit", "-qm", "fixture: pr merge", stamp=merge_stamp)
    merge = _git(repo, cfg, "rev-parse", "HEAD")
    return {"repo": str(repo), "cfg": str(cfg), "fork": fork, "base": base, "head": head, "merge": merge}


def _rebind(run: dict, job: dict, sha: str) -> tuple[dict, dict]:
    r, j = copy.deepcopy(run), copy.deepcopy(job)
    r["head_sha"] = j["head_sha"] = sha
    return r, j


class PublicProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t, self.api, self.table = Path(tmp.name), ce.Provider(), public_fixture_table()

    def _s40_pair(self, shard: str = "wharf-runs-jobs") -> tuple[dict, dict, dict, dict]:
        pr_run, main_run = self.api.run(1005), self.api.run(1004)
        pr_job = next(j for j in self.api.jobs(1005)["jobs"] if j["name"] == "suite (%s)" % shard)
        main_job = next(j for j in self.api.jobs(1004)["jobs"] if j["name"] == "nightly-linux (%s)" % shard)
        return pr_run, pr_job, main_run, main_job

    def test_s40_pr_runs_and_provenance_binding(self) -> None:
        g = seed_repo(self.t, PUBLIC_BLOBS)
        for rid, jname in ((1001, "suite (wharf-runs-landing)"), (1002, "suite (wharf-runs-jobs)"),
                           (1005, "suite (wharf-runs-jobs)")):
            run = self.api.run(rid)
            self.assertEqual(run["pull_requests"], [])
            job = next(j for j in self.api.jobs(rid)["jobs"] if j["name"] == jname)
            r, j = _rebind(run, job, g["head"])
            mid = jname.split("(")[1][:-1]
            with self.assertRaisesRegex(cp.Unknown, "bound merge commit"):
                self.table.verify_pr(g["repo"], r, j, mid, checkout_action_sha=ACT)
            with self.assertRaisesRegex(cp.Unknown, "bound merge commit"):
                self.table.verify_pr(g["repo"], r, j, mid, captured_base=g["base"], checkout_action_sha=ACT)

        pr_run, pr_job, main_run, main_job = self._s40_pair("wharf-runs-jobs")
        pr_r, pr_j = _rebind(pr_run, pr_job, g["head"])
        m_r, m_j = _rebind(main_run, main_job, g["base"])

        pair = self.table.verify_pair(g["repo"], pr_r, pr_j, m_r, m_j, "wharf-runs-jobs", slug="acme/widget",
                                      captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                      pr_action_sha=ACT, main_action_sha=ACT)
        self.assertEqual((pair.pr.provenance, pair.pr.workflow_rev, pair.pr.checkout_rev), ("merge-commit", g["merge"], g["head"]))
        self.assertEqual((pair.pr.repository, pair.pr.run_attempt, pair.pr.checkout_action_sha), ("acme/widget", 1, ACT))
        self.assertEqual((pair.pr.suite_step, pair.main.suite_step), ("the suite", "nightly wharf-runs-jobs"))
        self.assertEqual((pair.pr.checkout_mode, pair.main.checkout_mode), ("seed", "action"))
        self.assertEqual(dict(pair.env_diffs), {"ID": (None, "wharf-runs-jobs"), "LINUX_TOOLS": ("1", None)})
        self.assertEqual(pair.checkout_diffs, ("checkout-depth", "persist-credentials", "seed-or-branch"))
        self.assertNotIn("rc", pair.env_diffs)
        self.assertIn("rc=0;", pair.pr.workflow.shell_bookkeeping)

        # Populated pull_requests metadata agrees with captured_merge, never stands alone without captured_merge.
        pr_meta = copy.deepcopy(pr_r)
        pr_meta["pull_requests"] = [{"number": 7, "head": {"sha": g["head"]}, "base": {"ref": "main", "sha": g["base"]}}]
        got = self.table.verify_pr(g["repo"], pr_meta, pr_j, "wharf-runs-jobs", pr_number=7,
                                   captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"], checkout_action_sha=ACT)
        self.assertEqual(got.provenance, "merge-commit")

        # An open PR's entry holds its present head and base SHA: a head moved on, or an older base, is no contradiction.
        pr_moved = copy.deepcopy(pr_r)
        pr_moved["pull_requests"] = [{"number": 7, "head": {"sha": "e" * 40}, "base": {"ref": "main", "sha": g["fork"]}}]
        self.assertEqual(self.table.verify_pr(g["repo"], pr_moved, pr_j, "wharf-runs-jobs", pr_number=7,
                                              captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                              checkout_action_sha=ACT).base_sha, g["base"])

        # Non-empty pull_requests naming a wrong PR or multiple PRs MUST fail even when captured_merge is supplied.
        pr_wrong = copy.deepcopy(pr_r)
        pr_wrong["pull_requests"] = [{"number": 42, "head": {"sha": "0" * 40}, "base": {"ref": "release", "sha": "1" * 40}}]
        pr_wrong_num = copy.deepcopy(pr_r)
        pr_wrong_num["pull_requests"] = [{"number": 42, "head": {"sha": g["head"]}, "base": {"ref": "main", "sha": g["base"]}}]
        pr_ambig = copy.deepcopy(pr_r)
        pr_ambig["pull_requests"] = [
            {"number": 7, "head": {"sha": g["head"]}, "base": {"ref": "main", "sha": g["base"]}},
            {"number": 8, "head": {"sha": g["head"]}, "base": {"ref": "main", "sha": g["base"]}},
        ]

        g_late = seed_repo(self.t / "late", PUBLIC_BLOBS, merge_stamp="2026-12-26T04:00:00Z")
        r_l, j_l = _rebind(pr_run, pr_job, g_late["head"])
        for want, call in (
            ("bound merge commit", lambda: self.table.verify_pr(g["repo"], pr_meta, pr_j, "wharf-runs-jobs",
                                                                pr_number=7, checkout_action_sha=ACT)),
            ("base ref", lambda: self.table.verify_pr(g["repo"], pr_wrong, pr_j, "wharf-runs-jobs", pr_number=7,
                                                              captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                                              checkout_action_sha=ACT)),
            ("PR number", lambda: self.table.verify_pr(g["repo"], pr_wrong_num, pr_j, "wharf-runs-jobs", pr_number=7,
                                                       captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                                       checkout_action_sha=ACT)),
            ("ambiguous", lambda: self.table.verify_pr(g["repo"], pr_ambig, pr_j, "wharf-runs-jobs", pr_number=7,
                                                       captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                                       checkout_action_sha=ACT)),
            ("postdates", lambda: self.table.verify_pr(g_late["repo"], r_l, j_l, "wharf-runs-jobs",
                                                       captured_base=g_late["base"], captured_merge=g_late["merge"], base_tip=g_late["base"],
                                                       checkout_action_sha=ACT)),
            ("parents", lambda: self.table.verify_pr(g["repo"], pr_r, pr_j, "wharf-runs-jobs",
                                                     captured_merge=g["head"], base_tip=g["base"], checkout_action_sha=ACT)),
            ("captured base", lambda: self.table.verify_pr(g["repo"], pr_r, pr_j, "wharf-runs-jobs",
                                                           captured_base=g["fork"], captured_merge=g["merge"], base_tip=g["base"],
                                                           checkout_action_sha=ACT)),
            ("fork", lambda: self.table.verify_pr(g["repo"], dict(pr_r, head_repository={"full_name": "other/widget"}),
                                                  pr_j, "wharf-runs-jobs", captured_base=g["base"],
                                                  captured_merge=g["merge"], base_tip=g["base"], checkout_action_sha=ACT)),
            ("scheduled", lambda: self.table.verify_main(g["repo"], dict(m_r, event="push"), m_j, "wharf-runs-jobs",
                                                         checkout_action_sha=ACT)),
            ("scheduled", lambda: self.table.verify_main(g["repo"], dict(m_r, head_branch="topic-3"), m_j,
                                                         "wharf-runs-jobs", checkout_action_sha=ACT)),
        ):
            with self.assertRaisesRegex(cp.Unknown, want):
                call()

    def test_a_branch_line_and_one_deadline(self) -> None:
        g = seed_repo(self.t, PUBLIC_BLOBS)
        self.assertEqual(cp.GitRepo(g["repo"]).line(g["merge"]), (g["merge"], g["base"], g["fork"]))   # not the merged side
        late = cp.GitRepo(g["repo"], until=time.monotonic() - 1)
        for read in (lambda: late.line(g["merge"]), lambda: late.blob(g["head"], ".gitattributes")):
            self.assertRaisesRegex(cp.Unknown, "out of time", read)
        for until, why in ((time.monotonic() + 5, "out of time"), (None, "read failed")):   # which bound cut it off
            slow = cp.GitRepo(g["repo"], until=until)
            with patch.object(cp.subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 1)):
                self.assertRaisesRegex(cp.Unknown, why, lambda slow=slow: slow.line(g["merge"]))
        self.assertEqual(cp.GitRepo(g["repo"], until=time.monotonic() + 60).read(g["head"], ".gitattributes"),
                         PUBLIC_BLOBS[".gitattributes"])

    def test_git_isolation_signatures_object_types_and_errors(self) -> None:
        g = seed_repo(self.t / "clean", PUBLIC_BLOBS)
        g_bad = seed_repo(self.t / "bad", PUBLIC_BLOBS,
                          head_edits={".github/ci/share.sh": ("100755", PUBLIC_BLOBS[".github/ci/share.sh"][1] + b"# bad\n")})
        pr_run, pr_job, main_run, main_job = self._s40_pair("wharf-runs-jobs")
        pr_r, pr_j = _rebind(pr_run, pr_job, g_bad["head"])

        # GIT_DIR pointing at clean repo must not override mutated repo (PR or main).
        m_bad_r, m_bad_j = _rebind(main_run, main_job, g_bad["head"])
        m_bad_r["head_branch"] = "main"
        with patch.dict(os.environ, {"GIT_DIR": str(Path(g["repo"]) / ".git")}):
            with self.assertRaisesRegex(cp.Unknown, "setup inputs are not audited"):
                self.table.verify_pr(g_bad["repo"], pr_r, pr_j, "wharf-runs-jobs",
                                     captured_base=g_bad["base"], captured_merge=g_bad["merge"], base_tip=g_bad["base"], checkout_action_sha=ACT)
            with self.assertRaisesRegex(cp.Unknown, "setup inputs are not audited"):
                self.table.verify_main(g_bad["repo"], m_bad_r, m_bad_j, "wharf-runs-jobs", checkout_action_sha=ACT)

        # git replace on commit or blob must not bypass pinning.
        br, bcfg = Path(g_bad["repo"]), Path(g_bad["cfg"])
        _git(br, bcfg, "replace", g_bad["head"], g_bad["fork"])
        with self.assertRaisesRegex(cp.Unknown, "setup inputs are not audited"):
            self.table.verify_pr(br, pr_r, pr_j, "wharf-runs-jobs",
                                 captured_base=g_bad["base"], captured_merge=g_bad["merge"], base_tip=g_bad["base"], checkout_action_sha=ACT)
        bad_blob = _git(br, bcfg, "rev-parse", g_bad["head"] + ":.github/ci/share.sh")
        good_blob = _git(br, bcfg, "rev-parse", g_bad["fork"] + ":.github/ci/share.sh")
        _git(br, bcfg, "replace", "-d", g_bad["head"])
        _git(br, bcfg, "replace", bad_blob, good_blob)
        with self.assertRaisesRegex(cp.Unknown, "setup inputs are not audited"):
            self.table.verify_main(br, m_bad_r, m_bad_j, "wharf-runs-jobs", checkout_action_sha=ACT)

        # Tree OID and annotated tag OID must be rejected as non-commits in blob and merge_bases.
        cr, ccfg = Path(g["repo"]), Path(g["cfg"])
        tree_oid = _git(cr, ccfg, "rev-parse", g["base"] + "^{tree}")
        _git(cr, ccfg, "tag", "-a", "v-ann", "-m", "annotated", g["base"])
        tag_oid = _git(cr, ccfg, "rev-parse", "v-ann")
        for non_commit in (tree_oid, tag_oid):
            r_nc, j_nc = _rebind(main_run, main_job, non_commit)
            with self.assertRaisesRegex(cp.Unknown, "not a commit"):
                self.table.verify_main(cr, r_nc, j_nc, "wharf-runs-jobs", checkout_action_sha=ACT)
            with self.assertRaisesRegex(cp.Unknown, "not a commit"):
                cp.GitRepo(cr).merge_bases(non_commit, g["head"])

        # A grafts file must not lend a one-parent commit a merge's parents.
        grafts = cr / ".git/info/grafts"
        grafts.parent.mkdir(exist_ok=True)
        grafts.write_text("%s %s %s\n" % (g["fork"], g["base"], g["head"]))
        r_g, j_g = _rebind(pr_run, pr_job, g["head"])
        with self.assertRaisesRegex(cp.Unknown, "parents"):
            self.table.verify_pr(cr, r_g, j_g, "wharf-runs-jobs", captured_merge=g["fork"], base_tip=g["base"],
                                 checkout_action_sha=ACT)
        grafts.unlink()
        orphan = _git(cr, ccfg, "commit-tree", tree_oid, "-m", "orphan")
        with self.assertRaisesRegex(cp.Unknown, "no merge base"):
            cp.GitRepo(cr).merge_bases(orphan, g["head"])

        # GPG-signed merge commit with log.showSignature=true still parses timestamp cleanly.
        raw_commit = _git_bytes(cr, ccfg, "cat-file", "commit", g["merge"])
        head_part, msg_part = raw_commit.split(b"\n\n", 1)
        signed_raw = head_part + b"\ngpgsig -----BEGIN PGP SIGNATURE-----\n fake\n -----END PGP SIGNATURE-----\n\n" + msg_part
        signed_sha = _git(cr, ccfg, "hash-object", "-t", "commit", "-w", "--stdin", inp=signed_raw)
        _git(cr, ccfg, "config", "log.showSignature", "true")
        pr_c, pr_jc = _rebind(pr_run, pr_job, g["head"])
        got = self.table.verify_pr(cr, pr_c, pr_jc, "wharf-runs-jobs",
                                   captured_base=g["base"], captured_merge=signed_sha, base_tip=g["base"], checkout_action_sha=ACT)
        self.assertEqual(got.merge_sha, signed_sha)

        # Bad paths, NUL bytes, lone surrogates, symlink loops, chmod 000 parents all raise safe Unknown.
        loop_a, loop_b = self.t / "loop_a", self.t / "loop_b"
        loop_a.symlink_to(loop_b)
        loop_b.symlink_to(loop_a)
        locked = self.t / "locked"
        (locked / "sub").mkdir(parents=True)
        locked.chmod(0o000)
        self.addCleanup(lambda: locked.chmod(0o700))
        hollow = self.t / "hollow"
        (hollow / ".git").mkdir(parents=True)
        for bad_path in ("bad\x00path", "bad\ud800path", loop_a, locked / "sub", hollow):
            with self.assertRaisesRegex(cp.Unknown, "^not a local Git repository$"):
                cp.GitRepo(bad_path)

    def test_independent_setup_steps_attempts_actions_and_pair_context(self) -> None:
        pr_run, pr_job, main_run, main_job = self._s40_pair("wharf-runs-landing")
        bad_wf = seed_repo(self.t / "wf", PUBLIC_BLOBS,
                           merge_edits={cp.PR_WORKFLOW: ("100644", PUBLIC_BLOBS[cp.PR_WORKFLOW][1] + b"# drift\n")})
        pr_r, pr_j = _rebind(pr_run, pr_job, bad_wf["head"])
        with self.assertRaisesRegex(cp.Unknown, "not audited"):
            self.table.verify_pr(bad_wf["repo"], pr_r, pr_j, "wharf-runs-landing",
                                 captured_base=bad_wf["base"], captured_merge=bad_wf["merge"], base_tip=bad_wf["base"], checkout_action_sha=ACT)

        # Mutating every setup path (including quality and qualitylib.py) and deleting quality/qualitylib.py -> rejected.
        for idx, rel in enumerate(cp.SETUP_PATHS):
            mode, raw = PUBLIC_BLOBS[rel]
            g = seed_repo(self.t / ("s%d" % idx), PUBLIC_BLOBS, head_edits={rel: (mode, raw + b"\n# edit\n")})
            r, j = _rebind(pr_run, pr_job, g["head"])
            with self.assertRaisesRegex(cp.Unknown, "setup inputs are not audited"):
                self.table.verify_pr(g["repo"], r, j, "wharf-runs-landing",
                                     captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"], checkout_action_sha=ACT)
        for idx, rel in enumerate(("modules/wharf/bin/quality", "modules/wharf/lib/qualitylib.py")):
            g = seed_repo(self.t / ("del%d" % idx), PUBLIC_BLOBS, head_deletes=(rel,))
            r, j = _rebind(pr_run, pr_job, g["head"])
            with self.assertRaisesRegex(cp.Unknown, "missing in Git tree"):
                self.table.verify_pr(g["repo"], r, j, "wharf-runs-landing",
                                     captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"], checkout_action_sha=ACT)

        # Wrong file mode and symlink rejected.
        g_mode = seed_repo(self.t / "mode", PUBLIC_BLOBS,
                           head_edits={".github/ci/share.sh": ("100644", PUBLIC_BLOBS[".github/ci/share.sh"][1])})
        r_m, j_m = _rebind(pr_run, pr_job, g_mode["head"])
        with self.assertRaisesRegex(cp.Unknown, "setup inputs are not audited"):
            self.table.verify_pr(g_mode["repo"], r_m, j_m, "wharf-runs-landing",
                                 captured_base=g_mode["base"], captured_merge=g_mode["merge"], base_tip=g_mode["base"], checkout_action_sha=ACT)
        g_sym = seed_repo(self.t / "sym", PUBLIC_BLOBS)
        sr, scfg = Path(g_sym["repo"]), Path(g_sym["cfg"])
        _git(sr, scfg, "checkout", "-q", "main")
        (sr / ".github/ci/linux-ids").unlink()
        (sr / ".github/ci/linux-ids").symlink_to("share.sh")
        _git(sr, scfg, "add", ".github/ci/linux-ids")
        _git(sr, scfg, "commit", "-qm", "fixture: symlink")
        mr_sym, mj_sym = _rebind(main_run, main_job, _git(sr, scfg, "rev-parse", "HEAD"))
        with self.assertRaisesRegex(cp.Unknown, "unreviewed mode"):
            self.table.verify_main(sr, mr_sym, mj_sym, "wharf-runs-landing", checkout_action_sha=ACT)

        # Action fallback, missing/wrong action SHA, stale run_attempt, step failures, cross-repo pair, context mismatch.
        g = seed_repo(self.t / "ok", PUBLIC_BLOBS)
        r_ok, j_ok = _rebind(pr_run, pr_job, g["head"])
        m_r, m_j = _rebind(main_run, main_job, g["base"])
        j_act = dict(copy.deepcopy(j_ok), labels=["ubuntu-latest"], runner_group_name="GitHub Actions")
        j_act["steps"] = [
            {"number": i, "name": n, "status": "completed", "conclusion": c} for i, (n, c) in enumerate((
                ("Set up job", "success"), ("seed the checkout", "skipped"), ("Run actions/checkout@v4", "success"),
                ("the twin's runner's tools", "success"), ("the suite", "success"),
                ("Post Run actions/checkout@v4", "success"), ("Complete job", "success")), 1)]
        hosted = self.table.verify_pr(g["repo"], r_ok, j_act, "wharf-runs-landing", captured_base=g["base"],
                                      captured_merge=g["merge"], base_tip=g["base"], checkout_action_sha=ACT)
        self.assertEqual((hosted.checkout_mode, hosted.runner_lane), ("action", "hosted"))   # ci_log's word for the lane

        # The seed that fell back to the action, on a self-hosted runner: seed and checkout both succeed.
        j_fall = copy.deepcopy(j_act)
        j_fall.update(labels=j_ok["labels"], runner_group_name=j_ok["runner_group_name"])
        j_fall["steps"][1]["conclusion"] = "success"
        self.assertEqual(self.table.verify_pr(g["repo"], r_ok, j_fall, "wharf-runs-landing", captured_merge=g["merge"],
                                              base_tip=g["base"], checkout_action_sha=ACT).checkout_mode, "action")
        j_nopost = copy.deepcopy(j_fall)
        del j_nopost["steps"][5]
        j_badpost = copy.deepcopy(j_fall)
        j_badpost["steps"][5]["conclusion"] = "failure"
        j_seedpost = copy.deepcopy(j_fall)
        j_seedpost["steps"][2]["conclusion"] = "skipped"
        m_nopost = copy.deepcopy(m_j)
        m_nopost["steps"] = [st for st in m_j["steps"] if not st["name"].startswith("Post ")]
        for want, job in (("outcomes", j_nopost), ("post-checkout", j_badpost), ("outcomes", j_seedpost),
                          ("seed step outcome", dict(j_act, labels=j_ok["labels"], runner_group_name="Default")),
                          ("seed step outcome", dict(j_ok, labels=["ubuntu-latest"], runner_group_name="GitHub Actions"))):
            with self.assertRaisesRegex(cp.Unknown, want):
                self.table.verify_pr(g["repo"], r_ok, job, "wharf-runs-landing", captured_merge=g["merge"],
                                     base_tip=g["base"], checkout_action_sha=ACT)
        with self.assertRaisesRegex(cp.Unknown, "checkout step did not"):
            self.table.verify_main(g["repo"], m_r, m_nopost, "wharf-runs-landing", checkout_action_sha=ACT)

        j_tools_red = copy.deepcopy(j_act)
        j_tools_red["conclusion"] = j_tools_red["steps"][3]["conclusion"] = "failure"
        j_tools_red["steps"][4]["conclusion"] = "skipped"
        j_extra = copy.deepcopy(j_ok)
        j_extra["steps"].insert(4, {"number": 5, "name": "extra", "status": "completed", "conclusion": "success"})
        for i, st in enumerate(j_extra["steps"], 1):
            st["number"] = i
        j_swap = copy.deepcopy(m_j)
        j_swap["steps"][3]["name"] = "the suite"
        r1003, j500014 = _rebind(self.api.run(1003, 1),
                                 next(j for j in self.api.jobs(1003, 1)["jobs"] if j["id"] == 500014), g["base"])
        other_repo_main = copy.deepcopy(m_r)
        other_repo_main["repository"] = other_repo_main["head_repository"] = {"full_name": "other/repo"}
        for want, call in (
            ("action revision", lambda: self.table.verify_pr(g["repo"], r_ok, j_ok, "wharf-runs-landing",
                                                             captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"])),
            ("action revision", lambda: self.table.verify_main(g["repo"], m_r, m_j, "wharf-runs-landing")),
            ("action revision", lambda: self.table.verify_pair(g["repo"], r_ok, j_ok, m_r, m_j, "wharf-runs-landing",
                                                               captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"])),
            ("action revision", lambda: self.table.verify_pr(g["repo"], r_ok, j_ok, "wharf-runs-landing",
                                                             captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                                             checkout_action_sha="0" * 40)),
            ("attempt", lambda: self.table.verify_pr(g["repo"], dict(r_ok, run_attempt=2), j_ok, "wharf-runs-landing",
                                                     captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                                     checkout_action_sha=ACT)),
            ("attempt", lambda: self.table.verify_main(g["repo"], dict(m_r, run_attempt=2), m_j, "wharf-runs-landing",
                                                       checkout_action_sha=ACT)),
            ("different repositories", lambda: self.table.verify_pair(
                g["repo"], r_ok, j_ok, other_repo_main, m_j, "wharf-runs-landing",
                captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"], pr_action_sha=ACT, main_action_sha=ACT)),
            ("tools setup", lambda: self.table.verify_pr(g["repo"], r_ok, j_tools_red, "wharf-runs-landing",
                                                         captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                                         checkout_action_sha=ACT)),
            ("step sequence", lambda: self.table.verify_pr(g["repo"], r_ok, j_extra, "wharf-runs-landing",
                                                           captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                                           checkout_action_sha=ACT)),
            ("step sequence", lambda: self.table.verify_main(g["repo"], m_r, j_swap, "wharf-runs-landing",
                                                             checkout_action_sha=ACT)),
            ("bookend", lambda: self.table.verify_main(g["repo"], r1003, j500014, "wharf-runs-vendor",
                                                       checkout_action_sha=ACT)),
            ("suite step outcome", lambda: self.table.verify_main(g["repo"], m_r, dict(m_j, conclusion="failure"),
                                                                  "wharf-runs-landing", checkout_action_sha=ACT)),
        ):
            with self.assertRaisesRegex(cp.Unknown, want):
                call()

        # Execution-context mismatches in verify_pair rejected; dynamic checkout_diffs reflects audited fields.
        pr_wf, main_wf, setup = _fixture_parts()
        for bad_pr in (
            replace(pr_wf, container="ubuntu:24.04"),
            replace(pr_wf, working_directory="modules"),
            replace(pr_wf, self_hosted_roots={"HOME": "other"}),
            replace(pr_wf, checkout_action="actions/checkout@v3"),
        ):
            tbl = cp.ProfileTable((bad_pr, main_wf), (setup,))
            with self.assertRaisesRegex(cp.Unknown, "execution contexts"):
                tbl.verify_pair(g["repo"], r_ok, j_ok, m_r, m_j, "wharf-runs-landing",
                                captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                pr_action_sha=ACT, main_action_sha=ACT)
        # Setup share_verb / fetch_meter mismatch between PR and main setups in the same group is rejected too.
        alt_blobs = dict(PUBLIC_BLOBS)
        alt_blobs[".github/ci/share.sh"] = ("100755", PUBLIC_BLOBS[".github/ci/share.sh"][1] + b"# v2\n")
        g_alt = seed_repo(self.t / "alt", PUBLIC_BLOBS, head_edits={".github/ci/share.sh": alt_blobs[".github/ci/share.sh"]})
        r_a, j_a = _rebind(pr_run, pr_job, g_alt["head"])
        m_a, mj_a = _rebind(main_run, main_job, g_alt["base"])
        alt_setup = replace(_fixture_parts(alt_blobs)[2], id="fixture-setup-v1b", fetch_meter=False)
        tbl_s = cp.ProfileTable((pr_wf, main_wf), (setup, alt_setup))
        with self.assertRaisesRegex(cp.Unknown, "execution contexts"):
            tbl_s.verify_pair(g_alt["repo"], r_a, j_a, m_a, mj_a, "wharf-runs-landing",
                              captured_base=g_alt["base"], captured_merge=g_alt["merge"], base_tip=g_alt["base"],
                              pr_action_sha=ACT, main_action_sha=ACT)
        same_co = cp.ProfileTable((replace(pr_wf, checkout_depth=1, persist_credentials=True), main_wf), (setup,))
        got_same = same_co.verify_pair(g["repo"], r_ok, j_ok, m_r, m_j, "wharf-runs-landing",
                                       captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                       pr_action_sha=ACT, main_action_sha=ACT)
        self.assertEqual(got_same.checkout_diffs, ("seed-or-branch",))

    def test_one_field_off_a_good_pair_is_refused_for_its_own_reason(self) -> None:
        g, shard = seed_repo(self.t / "ok", PUBLIC_BLOBS), "wharf-runs-jobs"
        pr_run, pr_job, main_run, main_job = self._s40_pair(shard)
        good = dict(zip(("pr_run", "pr_job"), _rebind(pr_run, pr_job, g["head"])))
        good.update(zip(("main_run", "main_job"), _rebind(main_run, main_job, g["base"])))

        def pair(change=None, **kw):
            c = copy.deepcopy(good)
            if change:
                change(c)
            args = dict(slug="acme/widget", captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                        pr_action_sha=ACT, main_action_sha=ACT)
            args.update(kw)
            return self.table.verify_pair(g["repo"], c["pr_run"], c["pr_job"], c["main_run"], c["main_job"], shard, **args)

        def put(what, key, value):
            return lambda c: c[what].__setitem__(key, value)

        def step(what, idx, key, value):
            return lambda c: c[what]["steps"][idx].__setitem__(key, value)

        got = pair()
        self.assertEqual((got.pr.runner_lane, got.main.runner_lane), ("self-hosted", "self-hosted"))
        self.assertEqual(pair(put("main_job", "labels", ["Self-Hosted"])).main.runner_lane, "self-hosted")
        cases = [("slug", None, {"slug": "acme/other"}), ("base branch tip", None, {"base_tip": None}),
                 ("not on the base branch", None, {"base_tip": g["fork"]}),
                 ("lanes do not", lambda c: c["main_job"].update(labels=["ubuntu-latest"], runner_group_name="GitHub Actions"), {}),
                 ("labels did not", put("main_job", "labels", None), {}),
                 ("lane is not", put("main_job", "labels", ["linux-light"]), {}),
                 ("lane is not", put("main_job", "runner_group_name", "GitHub Actions"), {}),
                 ("lane is not", put("main_job", "runner_group_name", None), {}),
                 ("bookend", step("pr_job", 0, "conclusion", "failure"), {}),
                 ("numbering", step("pr_job", 1, "number", 1), {}),
                 ("seed step outcome", step("pr_job", 1, "conclusion", "failure"), {}),
                 ("checkout step did not", step("main_job", 1, "conclusion", "failure"), {}),
                 ("audited check-linux", put("pr_run", "event", "push"), {}),
                 ("audited check-linux", put("pr_run", "path", cp.MAIN_WORKFLOW), {}),
                 ("audited scheduled", put("main_run", "path", cp.PR_WORKFLOW), {})]
        for side in ("pr", "main"):
            cases += [("run metadata", put(side + "_run", "id", 0), {}), ("job name", put(side + "_job", "name", "suite (other)"), {}),
                      ("completed pass", put(side + "_job", "status", "in_progress"), {}),
                      ("completed pass", put(side + "_job", "conclusion", "cancelled"), {}),
                      ("job identity", put(side + "_job", "head_sha", "f" * 40), {}),
                      ("job identity", put(side + "_job", "run_id", 99), {})]
        for want, change, kw in cases:
            with self.subTest(want=want), self.assertRaisesRegex(cp.Unknown, want):
                pair(change, **kw)
        # A merge of another head: the second parent alone binds the run's head.
        r_o, j_o = _rebind(pr_run, pr_job, g["fork"])
        with self.assertRaisesRegex(cp.Unknown, "bind run head"):
            self.table.verify_pr(g["repo"], r_o, j_o, shard, captured_merge=g["merge"], base_tip=g["base"],
                                 checkout_action_sha=ACT)
        # The pair compares each audited setup field, and a setup of another group fits no workflow.
        pr_wf, main_wf, setup = _fixture_parts()
        with self.assertRaisesRegex(cp.Unknown, "incompatible with workflow"):
            cp.ProfileTable((pr_wf, main_wf), (replace(setup, group="other"),)).verify_main(
                g["repo"], good["main_run"], good["main_job"], shard, checkout_action_sha=ACT)
        moved = dict(PUBLIC_BLOBS)
        moved[".github/ci/share.sh"] = ("100755", b"#!/usr/bin/env bash\n# v2\n")
        g_m = seed_repo(self.t / "moved", PUBLIC_BLOBS, head_edits={".github/ci/share.sh": moved[".github/ci/share.sh"]})
        rows = (*_rebind(pr_run, pr_job, g_m["head"]), *_rebind(main_run, main_job, g_m["base"]))
        for field in ({"tool_pins": {"ruff": "0"}}, {"share_verb": "other"}, {"fetch_meter": False}):
            alt = replace(_fixture_parts(moved)[2], id="v1b", **field)
            with self.subTest(field=field), self.assertRaisesRegex(cp.Unknown, "execution contexts"):
                cp.ProfileTable((pr_wf, main_wf), (setup, alt)).verify_pair(
                    g_m["repo"], *rows, shard, captured_merge=g_m["merge"], base_tip=g_m["base"],
                    pr_action_sha=ACT, main_action_sha=ACT)

    def test_setup_is_read_at_the_head_and_the_merge_is_the_runs_own(self) -> None:
        shard = "wharf-runs-jobs"
        pr_run, pr_job, main_run, main_job = self._s40_pair(shard)
        bad = {".github/ci/share.sh": ("100755", b"#!/usr/bin/env bash\n# unaudited\n")}

        def pr(g, merge=None, tip=None):
            r, j = _rebind(pr_run, pr_job, g["head"])
            return self.table.verify_pr(g["repo"], r, j, shard, captured_merge=merge or g["merge"],
                                        base_tip=tip or g["base"], checkout_action_sha=ACT)

        self.assertEqual(pr(seed_repo(self.t / "base", PUBLIC_BLOBS, base_edits=bad)).setup.id, "fixture-setup-v1")
        with self.assertRaisesRegex(cp.Unknown, "setup inputs are not audited"):
            pr(seed_repo(self.t / "head", PUBLIC_BLOBS, head_edits=bad,
                         merge_edits={".github/ci/share.sh": PUBLIC_BLOBS[".github/ci/share.sh"]}))

        # Main edited the workflow before the run: a merge onto the older main is not the run's own.
        g = seed_repo(self.t / "older", PUBLIC_BLOBS,
                      base_edits={cp.PR_WORKFLOW: ("100644", PUBLIC_BLOBS[cp.PR_WORKFLOW][1] + b"# edit\n")})
        repo, cfg = Path(g["repo"]), Path(g["cfg"])
        older = _git(repo, cfg, "commit-tree", g["head"] + "^{tree}", "-p", g["fork"], "-p", g["head"], "-m", "older",
                     stamp="2026-12-26T03:40:30Z")
        with self.assertRaisesRegex(cp.Unknown, "edited the workflow between"):
            pr(g, merge=older)
        # The same edit dated after the run changes nothing, and neither does an edit of another file.
        _git(repo, cfg, "checkout", "-q", "-B", "later", g["fork"])
        (repo / "other.txt").write_text("x\n")
        _git(repo, cfg, "add", "-A")
        _git(repo, cfg, "commit", "-qm", "fixture: other", stamp="2026-12-26T03:35:00Z")
        (repo / cp.PR_WORKFLOW).write_bytes(b"# later\n")
        _git(repo, cfg, "commit", "-qam", "fixture: later edit", stamp="2026-12-26T05:00:00Z")
        self.assertEqual(pr(g, merge=older, tip=_git(repo, cfg, "rev-parse", "HEAD")).base_sha, g["fork"])

        # An edit in the run's own second counts. So does a side branch's edit that joined later: only its own commit time
        # is read, so it is refused though it was not on main yet.
        _git(repo, cfg, "checkout", "-q", "-B", "side", g["fork"])
        (repo / cp.PR_WORKFLOW).write_bytes(b"# side\n")
        _git(repo, cfg, "commit", "-qam", "fixture: side edit", stamp=pr_run["created_at"])
        _git(repo, cfg, "checkout", "-q", "-B", "joined", g["fork"])
        _git(repo, cfg, "merge", "-q", "--no-ff", "-m", "fixture: join", "side", stamp="2026-12-26T05:00:00Z")
        with self.assertRaisesRegex(cp.Unknown, "edited the workflow between"):
            pr(g, merge=older, tip=_git(repo, cfg, "rev-parse", "HEAD"))
        # An edit that a merge took back leaves the same bytes at both ends, and still counts.
        _git(repo, cfg, "checkout", "-q", "-B", "undone", g["fork"])
        (repo / cp.PR_WORKFLOW).write_bytes(b"# undone\n")
        _git(repo, cfg, "commit", "-qam", "fixture: undone edit", stamp="2026-12-26T03:35:00Z")
        undone = _git(repo, cfg, "commit-tree", g["fork"] + "^{tree}", "-p", g["fork"], "-p", "HEAD", "-m", "undo",
                      stamp="2026-12-26T03:36:00Z")
        with self.assertRaisesRegex(cp.Unknown, "edited the workflow between"):
            pr(g, merge=older, tip=undone)
        # GitHub makes the merge about a second before the run: one made in the run's own second is the run's.
        g_same = seed_repo(self.t / "same", PUBLIC_BLOBS, merge_stamp=pr_run["created_at"])
        self.assertEqual(pr(g_same).merge_sha, g_same["merge"])
        # A blob a partial clone lacks is unread, never fetched.
        s_repo, s_cfg = Path(g_same["repo"]), Path(g_same["cfg"])
        _git(s_repo, s_cfg, "branch", "-f", "merged", g_same["merge"])
        _git(s_repo, s_cfg, "config", "uploadpack.allowFilter", "true")
        _git(s_repo, s_cfg, "clone", "-q", "--no-checkout", "--filter=blob:none", s_repo.as_uri(), str(self.t / "partial"))
        with self.assertRaisesRegex(cp.Unknown, "missing or unreadable"):
            pr(dict(g_same, repo=str(self.t / "partial")))
        # A name Python cannot import shadows nothing.
        plain = {rel: ("100644", b"x\n") for rel in ("_config.yml", "platform.md", "modules/wharf/lib/json.txt")}
        self.assertEqual(pr(seed_repo(self.t / "plain", PUBLIC_BLOBS, head_edits=plain)).setup.id, "fixture-setup-v1")

        # A file that rewrites the setup's bytes at checkout, or that Python imports first, is refused on each side.
        for n, (rel, want) in enumerate(((".github/ci/.gitattributes", "Git attributes"), ("modules/.gitattributes", "Git attributes"),
                                         ("re.py", "shadows"), ("python_socks.py", "shadows"),
                                         ("modules/wharf/lib/qualitylib/__init__.py", "shadows"),
                                         ("modules/wharf/lib/qualitylib.so", "shadows"),
                                         ("modules/wharf/lib/json.cpython-312-x86_64-linux-gnu.so", "shadows"),
                                         ("yaml/__init__.py", "shadows"),
                                         ("modules/wharf/lib/tarfile.py", "shadows"), ("modules/wharf/bin/_strptime.py", "shadows"))):
            g_p = seed_repo(self.t / ("plant%d" % n), PUBLIC_BLOBS, head_edits={rel: ("100644", b"# planted\n")})
            with self.subTest(planted=rel):
                with self.assertRaisesRegex(cp.Unknown, want):
                    pr(g_p)
                with self.assertRaisesRegex(cp.Unknown, want):
                    self.table.verify_main(g_p["repo"], *_rebind(main_run, main_job, g_p["head"]), shard, checkout_action_sha=ACT)

    def test_fixture_blobs_never_extend_production_trust(self) -> None:
        g = seed_repo(self.t, PUBLIC_BLOBS)
        pr_r, pr_j = _rebind(*self._s40_pair()[:2], g["head"])
        m_r, m_j = _rebind(*self._s40_pair()[2:], g["base"])
        for call in (
            lambda: cp.verify_pr(g["repo"], pr_r, pr_j, "wharf-runs-jobs",
                                 captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"], checkout_action_sha=ACT),
            lambda: cp.verify_main(g["repo"], m_r, m_j, "wharf-runs-jobs", checkout_action_sha=ACT),
            lambda: cp.verify_pair(g["repo"], pr_r, pr_j, m_r, m_j, "wharf-runs-jobs",
                                   captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                   pr_action_sha=ACT, main_action_sha=ACT),
        ):
            with self.assertRaises(cp.Unknown):
                call()

        class Pins:
            """A reader that answers with production's own pins and reads no Git object."""

            def blob(self, _rev, path):
                pins = {b.path: b for st in cp.PRODUCTION._setups.values() for b in st.blobs}
                pins.update({a.workflow.path: a.workflow for a in cp.PRODUCTION._workflows.values()})
                return pins[path].mode, pins[path].sha256

        class Sub(cp.GitRepo):
            """A real repository's reader with its answers changed."""
            blob = Pins.blob

        with self.assertRaises(AttributeError):
            cp.GitRepo(g["repo"]).blob = Pins().blob  # type: ignore[method-assign]
        for reader in (Pins(), None, Sub(g["repo"])):
            with self.assertRaisesRegex(cp.Unknown, "not a local Git repository"):
                cp.verify_pr(reader, pr_r, pr_j, "wharf-runs-jobs", captured_merge=g["merge"], base_tip=g["base"],
                             checkout_action_sha=ACT)
            with self.assertRaisesRegex(cp.Unknown, "not a local Git repository"):
                cp.verify_main(reader, m_r, m_j, "wharf-runs-jobs", checkout_action_sha=ACT)
        with self.assertRaises(TypeError):
            cp.PRODUCTION._workflows = {}  # type: ignore[misc]
        with self.assertRaises(TypeError):
            cp.PRODUCTION._workflows[("pr", cp.PR_WORKFLOW, "100644", "0" * 64)] = None  # type: ignore[index]


class PrivateRealWorkflowTests(unittest.TestCase):
    """Replay both real workflow definitions and setup chain; reject every unreviewed mutation, even identical on both."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.has_real = (REPO / ".helloworld/allowlist.txt").is_file()   # the private repository's own, never published

    def setUp(self) -> None:
        if not self.has_real:
            self.skipTest("private workflow definitions are absent in this standalone/twin tree")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t, self.api = Path(tmp.name), ce.Provider()
        self.real_blobs = {
            rel: ("100755" if os.access(REPO / rel, os.X_OK) else "100644", (REPO / rel).read_bytes())
            for rel in (cp.PR_WORKFLOW, *cp.SETUP_PATHS) if (REPO / rel).is_file()
        }

    def _audited_seed(self) -> dict[str, str]:
        """A scratch repo of the real files. Where one was edited or removed since its audit, prove production refuses it, then skip:
        a pull request that edits check.yml runs wharf's suite alone, so a failure here would first show on main."""
        g = seed_repo(self.t / "real", self.real_blobs)
        pins = {p: cp.BlobPin(p, mode, _sha256(raw)) for p, (mode, raw) in self.real_blobs.items()}
        if (len(pins) == len(cp.SETUP_PATHS) + 1 and all((side, p, pins[p].mode, pins[p].sha256) in cp.PRODUCTION._workflows
                for side, p in (("pr", cp.PR_WORKFLOW), ("main", cp.MAIN_WORKFLOW)))
                and tuple(pins[p] for p in cp.SETUP_PATHS) in cp.PRODUCTION._setups):
            return g
        pr_r, pr_j, m_r, m_j = self._pair_args(g)
        with self.assertRaisesRegex(cp.Unknown, "not audited|missing in Git tree"):
            cp.verify_pair(g["repo"], pr_r, pr_j, m_r, m_j, "wharf-runs-jobs", slug="acme/widget",
                           captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"], pr_action_sha=ACT, main_action_sha=ACT)
        why = "a workflow or setup file changed since its audit: production refuses it until it is reviewed"
        print("skip: " + why)
        self.skipTest(why)

    def _pair_args(self, g: dict[str, str], shard: str = "wharf-runs-jobs") -> tuple:
        pr_r, pr_j = _rebind(self.api.run(1005),
                             next(j for j in self.api.jobs(1005)["jobs"] if j["name"] == "suite (%s)" % shard), g["head"])
        m_r, m_j = _rebind(self.api.run(1004),
                           next(j for j in self.api.jobs(1004)["jobs"] if j["name"] == "nightly-linux (%s)" % shard), g["base"])
        return pr_r, pr_j, m_r, m_j

    def test_real_definitions_pass_production_table(self) -> None:
        g = self._audited_seed()
        for shard in ("wharf-runs-jobs", "wharf-runs-landing"):
            pr_r, pr_j, m_r, m_j = self._pair_args(g, shard)
            pair = cp.verify_pair(g["repo"], pr_r, pr_j, m_r, m_j, shard, slug="acme/widget",
                                  captured_base=g["base"], captured_merge=g["merge"], base_tip=g["base"],
                                  pr_action_sha=ACT, main_action_sha=ACT)
            self.assertEqual((pair.pr.workflow.id, pair.main.workflow.id), ("pr-check-linux-v1", "nightly-check-v1"))
            self.assertEqual(dict(pair.env_diffs), {"ID": (None, shard), "LINUX_TOOLS": ("1", None)})
            self.assertEqual(pair.checkout_diffs, ("checkout-depth", "persist-credentials", "seed-or-branch"))
        linux_tools, checkout = self.real_blobs[".github/ci/linux-tools.sh"][1], self.real_blobs[cp.PR_WORKFLOW][1]
        for fact in (b"node-v%s." % pair.pr.setup.tool_pins["node_major"].encode(),
                     b"websockets-%s-" % pair.pr.setup.tool_pins["websockets"].encode()):
            self.assertIn(fact, linux_tools)
        self.assertRegex(checkout, rb"\n +fetch-depth: 0\n +persist-credentials: false\n")
        tools = json.loads(self.real_blobs["modules/wharf/settings/tools.json"][1])
        self.assertEqual((pair.pr.setup.tool_pins["ruff"], pair.pr.setup.tool_pins["shellcheck"]),
                         (tools["tools"]["ruff"]["version"], tools["tools"]["shellcheck"]["version"]))
        self.assertIn(b"@anthropic-ai/claude-code@" + pair.pr.setup.tool_pins["claude_cli"].encode(),
                      self.real_blobs[cp.MAIN_WORKFLOW][1])

    def test_mutations_and_identical_unreviewed_edits_rejected(self) -> None:
        self._audited_seed()
        pr_src, main_src = self.real_blobs[cp.PR_WORKFLOW][1], self.real_blobs[cp.MAIN_WORKFLOW][1]

        def replace_in_job(src: bytes, job: bytes, old: bytes, new: bytes) -> bytes:
            marker = b"\n  " + job + b":\n"
            start = src.index(marker)
            after = start + len(marker)
            nxt = re.search(rb"\n  [A-Za-z0-9_-]+:\n", src[after:])
            end = after + nxt.start() if nxt else len(src)
            block = src[start:end]
            self.assertIn(old, block, "job %r block lacks %r" % (job.decode(), old))
            edited = block.replace(old, new, 1)
            self.assertNotEqual(edited, block, "job %r block unchanged" % job.decode())
            return src[:start] + edited + src[end:]

        def both(pa: bytes, pb: bytes, ma: bytes, mb: bytes) -> dict[str, tuple[str, bytes]]:
            return {cp.PR_WORKFLOW: ("100644", replace_in_job(pr_src, b"suite", pa, pb)),
                    cp.MAIN_WORKFLOW: ("100644", replace_in_job(main_src, b"nightly-linux", ma, mb))}

        mutations = (
            ("share", {".github/ci/share.sh": ("100755", self.real_blobs[".github/ci/share.sh"][1] + b"\n# edit\n")}),
            ("linux-ids", {".github/ci/linux-ids": ("100644", self.real_blobs[".github/ci/linux-ids"][1] + b"\nextra\n")}),
            ("quality", {"modules/wharf/bin/quality": ("100755", self.real_blobs["modules/wharf/bin/quality"][1] + b"\n# edit\n")}),
            ("qualitylib", {"modules/wharf/lib/qualitylib.py": ("100644", self.real_blobs["modules/wharf/lib/qualitylib.py"][1] + b"\n# edit\n")}),
            ("tools-pin", {"modules/wharf/settings/tools.json": ("100644", self.real_blobs["modules/wharf/settings/tools.json"][1].replace(b"0.17.3", b"0.17.4"))}),
            ("fetch-meter", {".github/ci/fetch-meter.sh": ("100755", self.real_blobs[".github/ci/fetch-meter.sh"][1] + b"\n# edit\n")}),
            ("action-both", both(b"actions/checkout@v4", b"actions/checkout@v5", b"actions/checkout@v4", b"actions/checkout@v5")),
            ("container-both", both(b"    name: suite (${{ matrix.id }})\n", b"    name: suite (${{ matrix.id }})\n    container: ubuntu:24.04\n",
                                    b"    name: nightly-linux (${{ matrix.id }})\n", b"    name: nightly-linux (${{ matrix.id }})\n    container: ubuntu:24.04\n")),
            ("setup-env-both", both(b"      - name: the twin's runner's tools\n", b"      - name: the twin's runner's tools\n        env:\n          EXTRA: '1'\n",
                                    b"      - name: the runner's tools\n", b"      - name: the runner's tools\n        env:\n          EXTRA: '1'\n")),
            ("cond-export-both", both(b'          rc=0; bash "$d/share.sh"', b'          if [ -n "${CI:-}" ]; then export COND=1; fi\n          rc=0; bash "$d/share.sh"',
                                      b'          rc=0; bash .github/ci/share.sh', b'          if [ -n "${CI:-}" ]; then export COND=1; fi\n          rc=0; bash .github/ci/share.sh')),
            ("path-both", both(b'export PATH="$(cat "', b'export PATH="/tmp/x:$(cat "',
                               b'export PATH="$(cat "', b'export PATH="/tmp/x:$(cat "')),
            ("workdir-both", both(b"      - name: the suite\n", b"      - name: the suite\n        working-directory: modules\n",
                                  b"      - name: nightly ${{ matrix.id }}\n", b"      - name: nightly ${{ matrix.id }}\n        working-directory: modules\n")),
            ("extra-step-both", both(b"      - name: the suite\n", b"      - name: extra\n        run: true\n      - name: the suite\n",
                                     b"      - name: nightly ${{ matrix.id }}\n", b"      - name: extra\n        run: true\n      - name: nightly ${{ matrix.id }}\n")),
        )
        for label, patch_blobs in mutations:
            with self.subTest(mutation=label):
                mutated = dict(self.real_blobs)
                for k, v in patch_blobs.items():
                    self.assertNotEqual(mutated[k], v, "mutation %s did not alter %s" % (label, k))
                    mutated[k] = v
                g = seed_repo(self.t / label, mutated)
                pr_r, pr_j, m_r, m_j = self._pair_args(g, "wharf-runs-jobs")
                # Each side by itself: a pair stops at the first refusal, so it would never show the second.
                with self.assertRaisesRegex(cp.Unknown, "not audited", msg="PR side, mutation %s" % label):
                    cp.verify_pr(g["repo"], pr_r, pr_j, "wharf-runs-jobs", captured_merge=g["merge"], base_tip=g["base"],
                                 checkout_action_sha=ACT)
                with self.assertRaisesRegex(cp.Unknown, "not audited", msg="main side, mutation %s" % label):
                    cp.verify_main(g["repo"], m_r, m_j, "wharf-runs-jobs", checkout_action_sha=ACT)


if __name__ == "__main__":
    unittest.main()
