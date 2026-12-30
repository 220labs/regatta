#!/usr/bin/env python3
"""park-wakes-redo S45 to S47: audited workflow, setup and shard profiles (bin/ci_profile.py).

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

import check_compare  # noqa: E402
import ci_examples as ce  # noqa: E402
import ci_log as cl  # noqa: E402
import ci_profile as cp  # noqa: E402

REPO = HERE.parents[2] if len(HERE.parents) >= 3 else Path("/nonexistent")
ADDR = "ci" + chr(64) + "example.invalid"
ACT = cp.CHECKOUT_ACTION_SHA

JOBS, LANDING = "wharf-runs-jobs", "wharf-runs-landing"
MEMBERS = {JOBS: ("node", "test_hail", "test_clock", "test_berth", "test_canary_probe"), LANDING: ("test_autofinish_run",)}
LOGS = {JOBS: (500025, 500020), LANDING: (500026, 500021)}   # one self-hosted lane: the pull request's job, the nightly's
SUITE = "modules/wharf-runs/tests/%s.sh"
LISTER = ("100755", b'#!/usr/bin/env bash\ncase "$1" in --list-shards) echo fixture ;; esac\n')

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
    "modules/helm/tests/check.sh": LISTER,
    "modules/keel/tests/check.sh": LISTER,
    "modules/wharf-runs/tests/check.sh": LISTER,
    "modules/wharf-runs/tests/suites": ("100644", b"".join(m.encode() + b"\n" for ms in MEMBERS.values() for m in ms)),
    "modules/wharf/tests/check.sh": LISTER,
    "modules/wharf/bin/quality": ("100755", b"#!/usr/bin/env python3\n# fixture quality\n"),
    "modules/wharf/lib/qualitylib.py": ("100644", b"# fixture qualitylib\n"),
    "modules/wharf/settings/tools.json": ("100644", b'{"tools":{"ruff":{"version":"0.17.3"},"shellcheck":{"version":"0.11.0"}}}\n'),
}
# What the two fixture shards could read: their members, a delegate, a peer and a folder outside the modules. As in
# production, `main_red.py` is unread by the first alone.
OUTSIDE, TEMPLATES, PEER, DELEGATE, MAIN_RED = "docs/profiles/", "modules/wharf-runs/node/", "modules/regatta/hooks/common.py", "modules/wharf-runs/bin/hail", "modules/wharf-runs/bin/main_red.py"
SHARD_BLOBS: dict[str, tuple[str, bytes]] = {
    **{SUITE % m: ("100755", b"#!/usr/bin/env bash\n# fixture member\n") for ms in MEMBERS.values() for m in ms},
    PEER: ("100644", b"# fixture core\n"), DELEGATE: ("100755", b"#!/usr/bin/env python3\n# fixture delegate\n"),
    MAIN_RED: ("100644", b"# fixture reader\n"), TEMPLATES + "profiles/x/os": ("100644", b"fixture\n"),
    OUTSIDE + "x/os": ("100644", b"fixture\n"), "modules/helm/CHANGELOG.md": ("100644", b"# fixture\n"),
    "modules/helm/x/CHANGELOG.md": ("100644", b"# fixture\n"),
}
REASONS = {"ID: unset -> %r": "no member reads it", "LINUX_TOOLS: '1' -> unset": "only wharf's quality reads it",
           "checkout-depth: 0 -> 1": "no member reads the checkout's history", "persist-credentials: False -> True": "no member calls the forge",
           "seed-or-branch: True -> False": "no member reads the checkout's branch", cp.EVENT_VARIABLES: "no member reads one"}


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


def fixture_shard(repo: str, rev: str, shard: str, **changes: object) -> cp.ShardAudit:
    """A review of one fixture shard as it stands at `rev`: a test edits the tree, or one field, after it."""
    inputs = ("modules/", OUTSIDE)
    unread = {"modules/*/CHANGELOG.md": "prose", **({MAIN_RED: "no member loads it"} if shard == JOBS else {})}
    audit = cp.ShardAudit(
        id=shard, group="fixture-setup-v1", command="bash modules/wharf-runs/tests/check.sh --shard " + shard.rsplit("-", 1)[-1],
        members=MEMBERS[shard], inputs=inputs, unread=unread, sha256=cp.GitRepo(repo).inputs_sha256(rev, inputs, unread),
        reasons={(k % shard if "%" in k else k): v for k, v in REASONS.items()})
    return replace(audit, **changes)


def standing(table: cp.ProfileTable, repo: str | Path, rev: str) -> dict[str, cp.ShardAudit | None]:
    """The review `table` holds each of its ids to at `rev`, None where it refuses the id: by id, since a renewed review
    stands beside the older ones. An answer whose digest is not `rev`'s own is an error."""
    r, out = cp.GitRepo(repo), {}
    for matrix_id in sorted({a.id for a in table._shards}):
        try:
            audit = table.shard_at(repo, rev, matrix_id)
        except cp.Unknown:
            out[matrix_id] = None
            continue
        if audit not in table._shards or audit.id != matrix_id or r.inputs_sha256(rev, audit.inputs, audit.unread) != audit.sha256:
            raise AssertionError("%s is held to a review that does not hold at %s" % (matrix_id, rev))
        out[matrix_id] = audit
    return out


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
    _write_blobs(repo, {"README.md": ("100644", b"base\n"), "docs/index.md": ("100644", b"base\n")})
    _git(repo, cfg, "add", "-A")
    _git(repo, cfg, "commit", "-qm", "fixture: fork", stamp="2026-12-25T12:00:00Z")
    fork = _git(repo, cfg, "rev-parse", "HEAD")

    _git(repo, cfg, "checkout", "-qb", "topic-3")
    if head_edits:
        _write_blobs(repo, head_edits)
    for rel in head_deletes:
        (repo / rel).unlink()
    _write_blobs(repo, {"docs/topic.txt": ("100644", b"pr change\n")})   # not at the root: a shard's digest holds the root's names
    _git(repo, cfg, "add", "-A")
    _git(repo, cfg, "commit", "-qm", "fixture: pr head", stamp="2026-12-26T03:40:00Z")
    head = _git(repo, cfg, "rev-parse", "HEAD")

    _git(repo, cfg, "checkout", "-q", "main")
    if base_edits:
        _write_blobs(repo, base_edits)
    _write_blobs(repo, {"docs/main.txt": ("100644", b"main move\n")})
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


class ShardTests(unittest.TestCase):
    """S46: which ids have a review, what it binds, and what each difference between the two jobs needs."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t, self.api = Path(tmp.name), ce.Provider()
        self.blobs = {**PUBLIC_BLOBS, **SHARD_BLOBS}

    def seed(self, name: str = "g", **edits: dict) -> dict[str, str]:
        return seed_repo(self.t / name, self.blobs, **edits)

    def table(self, g: dict[str, str], shard: str = JOBS, **changes: object) -> cp.ProfileTable:
        """The fixture's table with one review of `shard`, made at the fork every later commit came from."""
        pr_wf, main_wf, setup = _fixture_parts()
        return cp.ProfileTable((pr_wf, main_wf), (setup,), (fixture_shard(g["repo"], g["fork"], shard, **changes),))

    def jobs(self, g: dict[str, str], shard: str = JOBS) -> list[tuple[dict, dict, str]]:
        """The saved jobs of one shard with the scratch repository's commits in place of their own, in the log too."""
        out = []
        for rid, jid, tip in zip((1005, 1004), LOGS[shard], (g["head"], g["base"])):
            job = next(j for j in self.api.jobs(rid)["jobs"] if j["id"] == jid)
            run, new = _rebind(self.api.run(rid), job, tip)
            old = job["head_sha"]   # git prints it short too
            log = re.sub(r"\b%s[0-9a-f]{0,33}\b" % old[:7], lambda m, old=old, tip=tip: tip[:len(m[0])] if old.startswith(m[0]) else m[0],
                         self.api.job_log(jid))
            out.append((run, new, log))
        return out

    def pair(self, table: cp.ProfileTable, g: dict[str, str], shard: str = JOBS) -> cp.PairRecord:
        (pr_r, pr_j, _pl), (m_r, m_j, _ml) = self.jobs(g, shard)
        return table.verify_pair(g["repo"], pr_r, pr_j, m_r, m_j, shard, slug="acme/widget", captured_base=g["base"],
                                 captured_merge=g["merge"], base_tip=g["base"], pr_action_sha=ACT, main_action_sha=ACT)

    def suites(self, table: cp.ProfileTable, g: dict[str, str], shard: str = JOBS) -> list[cl.SuiteResult]:
        """Both logs read through `ci_log`, held to the command and members the review gives."""
        audit = table.shard_at(g["repo"], g["base"], shard)
        return [cl.read_suite(job, log, run=run, expected_sha=job["head_sha"], expected_cmd=audit.command,
                              expected_members=audit.members) for run, job, log in self.jobs(g, shard)]

    def test_both_mappings_verify_from_the_saved_logs(self) -> None:
        g = self.seed()
        for shard in (JOBS, LANDING):
            table = self.table(g, shard)
            got = table.verify_shard(g["repo"], self.pair(table, g, shard), *self.suites(table, g, shard))
            self.assertEqual((got.pr.id, got.main.members), (shard, MEMBERS[shard]))
            self.assertEqual(set(got.reasons), {k % shard if "%" in k else k for k in REASONS})
            with self.assertRaises(TypeError):
                got.reasons["ID"] = ""   # type: ignore[index]

    def test_a_changed_input_member_or_folder_ends_the_review_and_an_unread_literal_does_not(self) -> None:
        unread = {MAIN_RED: ("100644", b"# fixture reader\nWORDS = ('LINUX_TOOLS', 'ID', 'quality')\n"),
                  "modules/helm/CHANGELOG.md": ("100644", b"# more\n"), "docs/other.md": ("100644", b"x\n")}
        g = self.seed("unread", head_edits=unread)
        table = self.table(g)
        self.assertEqual(table.shard_at(g["repo"], g["head"], JOBS).id, JOBS)
        self.assertTrue(table.verify_shard(g["repo"], self.pair(table, g), *self.suites(table, g)))
        # The same edit does reach the shard whose member may load that file.
        with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
            self.table(g, LANDING).shard_at(g["repo"], g["head"], LANDING)
        for name, edits in (
                ("member", {"head_edits": {SUITE % "test_clock": ("100755", b"echo $LINUX_TOOLS\n")}}),
                ("mode", {"head_edits": {SUITE % "test_clock": ("100644", SHARD_BLOBS[SUITE % "test_clock"][1])}}),
                ("delegate", {"head_edits": {DELEGATE: ("100755", b"import os; os.environ['ID']\n")}}),
                ("peer", {"head_edits": {PEER: ("100644", b"# another core\n")}}),
                ("a template", {"head_edits": {TEMPLATES + "profiles/x/os": ("100644", b"other\n")}}),
                ("one more template", {"head_edits": {TEMPLATES + "profiles/y/os": ("100644", b"fixture\n")}}),
                ("gone", {"head_deletes": (DELEGATE,)}),
                ("a peer no member names", {"head_edits": {"modules/helm/tests/check.sh": LISTER, "modules/zz/lib/x.py": ("100644", b"x\n")}}),
                ("outside", {"head_edits": {OUTSIDE + "x/os": ("100644", b"other\n")}}),
                ("a changelog of no module's own", {"head_edits": {"modules/helm/x/CHANGELOG.md": ("100644", b"x\n")}}),
                ("a module at the root", {"head_edits": {"core_path.py": ("100644", b"x\n")}}),
                ("a package at the root", {"head_edits": {"asklib/__init__.py": ("100644", b"x\n")}}),
                ("attributes over the outside", {"head_edits": {"docs/.gitattributes": ("100644", b"* text eol=crlf\n")}}),
                ("new tool", {"head_edits": {"modules/wharf-runs/bin/node": ("100755", b"exit 0\n")}}),
                ("mode of a name", {"head_edits": {MAIN_RED: ("100755", SHARD_BLOBS[MAIN_RED][1])}}),
                ("new module", {"head_edits": {"modules/aaa/bin/hail": ("100755", b"exit 0\n")}}),
                ("attributes", {"head_edits": {"modules/regatta/.gitattributes": ("100644", b"* text eol=crlf\n")}})):
            with self.subTest(name):
                g = self.seed(name, **edits)
                table = self.table(g)
                self.assertEqual(table.shard_at(g["repo"], g["base"], JOBS).id, JOBS)
                with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
                    table.shard_at(g["repo"], g["head"], JOBS)
                with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
                    table.verify_shard(g["repo"], self.pair(table, g), *self.suites(table, g))

    def test_a_link_in_place_of_an_input_and_a_changed_lister_are_refused(self) -> None:
        g = self.seed()
        repo, cfg = Path(g["repo"]), Path(g["cfg"])
        table = self.table(g)
        _git(repo, cfg, "checkout", "-q", "--detach", g["head"])
        (repo / DELEGATE).unlink()
        (repo / DELEGATE).symlink_to("berth")
        _git(repo, cfg, "commit", "-qam", "fixture: a link")
        with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
            table.shard_at(g["repo"], _git(repo, cfg, "rev-parse", "HEAD"), JOBS)
        # A whole module that is a link holds tools no row could list.
        _git(repo, cfg, "checkout", "-q", "--detach", g["head"])
        (repo / "modules/zz").symlink_to("wharf-runs")
        _git(repo, cfg, "add", "-A")
        _git(repo, cfg, "commit", "-qm", "fixture: a linked module")
        with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
            table.shard_at(g["repo"], _git(repo, cfg, "rev-parse", "HEAD"), JOBS)
        # share.sh follows a link to a script that answers --list-shards, so none may stand on the way to one.
        for link, target in (("modules/plumb/tests/check.sh", "real.sh"), ("modules/plumb/tests", "../wharf/tests"), ("modules/plumb", "wharf")):
            with self.subTest(link):
                _git(repo, cfg, "checkout", "-q", "--detach", g["head"])
                (repo / link).parent.mkdir(parents=True, exist_ok=True)
                (repo / link).symlink_to(target)
                _git(repo, cfg, "add", "-A")
                _git(repo, cfg, "commit", "-qm", "fixture: a linked lister")
                tip = _git(repo, cfg, "rev-parse", "HEAD")
                with self.assertRaisesRegex(cp.Unknown, "not a regular file of its own"):
                    cp.GitRepo(repo).shard_listers(tip)
                with self.assertRaises(cp.Unknown):
                    table.shard_at(g["repo"], tip, JOBS)
                (repo / link).unlink()
        # share.sh asks every module that answers --list-shards: a changed one, one more or one less is another setup.
        more = {"modules/plumb/tests/check.sh": LISTER}
        less = {"modules/keel/tests/check.sh": ("100755", b"exit 0\n")}
        for name, edits, why in (("more", more, "list their shards"), ("less", less, "not audited"),
                                 ("changed", {"modules/helm/tests/check.sh": ("100755", LISTER[1] + b"# x\n")}, "not audited")):
            with self.subTest(name):
                g = self.seed(name, head_edits=edits)
                with self.assertRaises(cp.Unknown):
                    self.table(g).shard_at(g["repo"], g["head"], JOBS)
                with self.assertRaisesRegex(cp.Unknown, why):
                    self.pair(self.table(g), g)

    def test_the_readers_own_clone_and_config_never_shorten_an_answer(self) -> None:
        more = {"modules/plumb/tests/check.sh": ("100755", LISTER[1] + b"# plumb\n")}
        g = self.seed(head_edits=more)
        repo, cfg = Path(g["repo"]), Path(g["cfg"])
        _git(repo, cfg, "config", "color.ui", "always")   # `git grep` would colour the names it lists
        self.assertEqual(cp.GitRepo(repo).shard_listers(g["base"]), cp.SHARD_LISTERS)
        self.assertEqual(self.table(g).shard_at(g["repo"], g["base"], JOBS).id, JOBS)
        self.assertEqual(set(cp.GitRepo(repo).shard_listers(g["head"])), {*cp.SHARD_LISTERS, *more})
        # A blob this clone lacks is no answer, for the listers as for the digest.
        oid = _git(repo, cfg, "rev-parse", g["head"] + ":modules/plumb/tests/check.sh")
        (repo / ".git/objects" / oid[:2] / oid[2:]).unlink()
        audit = self.table(g)._shards[0]
        for read in (lambda r: r.shard_listers(g["head"]), lambda r: r.inputs_sha256(g["head"], audit.inputs, audit.unread)):
            with self.assertRaisesRegex(cp.Unknown, "missing or unreadable"):
                read(cp.GitRepo(repo))
        # A path the tree lacks is a review of nothing: it holds nowhere, and stands in no other review's way.
        gone = ("modules/", "docs/profile/")
        self.assertEqual(cp.GitRepo(repo).inputs_sha256(g["base"], gone, ()), "")
        pr_wf, main_wf, setup = _fixture_parts()
        lost = replace(audit, inputs=gone, sha256="0" * 64)
        for shards in ((lost, audit), (audit, lost)):
            self.assertEqual(cp.ProfileTable((pr_wf, main_wf), (setup,), shards).shard_at(g["repo"], g["base"], JOBS), audit)
        with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
            cp.ProfileTable((pr_wf, main_wf), (setup,), (lost,)).shard_at(g["repo"], g["base"], JOBS)
        with self.assertRaisesRegex(ValueError, "two reviews of one shard"):
            cp.ProfileTable((pr_wf, main_wf), (setup,), (replace(audit, reasons={}), audit))

    def test_an_id_stands_by_any_review_that_holds_and_a_refused_setup_is_no_error(self) -> None:
        """What the live-tree case rests on once a review is renewed: an older entry of the id says nothing against it."""
        pr_wf, main_wf, setup = _fixture_parts()
        g = self.seed("renewed")
        old, new = fixture_shard(g["repo"], g["base"], JOBS, sha256="0" * 64), fixture_shard(g["repo"], g["base"], JOBS)
        for shards, want in (((old, new), new), ((new, old), new), ((old,), None)):
            table = cp.ProfileTable((pr_wf, main_wf), (setup,), shards)
            self.assertEqual(standing(table, g["repo"], g["base"]), {JOBS: want})
        for name, edit in (("lister", {"modules/atlas/tests/check.sh": LISTER}), ("attributes", {".github/.gitattributes": ("100644", b"* text\n")}), ("link", {})):
            with self.subTest(setup=name):
                g = self.seed(name, head_edits=edit)
                tip = g["head"]
                if not edit:
                    repo, cfg = Path(g["repo"]), Path(g["cfg"])
                    _git(repo, cfg, "checkout", "-q", "--detach", tip)
                    (repo / ".github/ci/linux-ids").unlink()
                    (repo / ".github/ci/linux-ids").symlink_to("share.sh")
                    _git(repo, cfg, "add", "-A")
                    _git(repo, cfg, "commit", "-qm", "fixture: link")
                    tip = _git(repo, cfg, "rev-parse", "HEAD")
                # The digest is this commit's own, so only the setup can refuse it.
                table = cp.ProfileTable((pr_wf, main_wf), (setup,), (fixture_shard(g["repo"], tip, JOBS),))
                self.assertEqual(standing(table, g["repo"], tip), {JOBS: None})

    def test_one_set_of_inputs_may_be_reviewed_under_two_setups(self) -> None:
        g = self.seed()
        pr_wf, main_wf, setup = _fixture_parts()
        old = replace(setup, id="fixture-setup-v0", group="fixture-setup-v0",
                      blobs=tuple(replace(b, sha256="0" * 64) if b.path == ".github/ci/share.sh" else b for b in setup.blobs))
        now = fixture_shard(g["repo"], g["fork"], JOBS)
        before = replace(now, group=old.group)
        for shards in ((before, now), (now, before)):
            table = cp.ProfileTable((pr_wf, main_wf), (old, setup), shards)
            self.assertEqual(table.shard_at(g["repo"], g["base"], JOBS).group, setup.group)
        with self.assertRaises(cp.Unknown):
            cp.ProfileTable((pr_wf, main_wf), (old, setup), (before,)).shard_at(g["repo"], g["base"], JOBS)

    def test_two_reviews_of_one_shard_must_agree_and_each_must_explain(self) -> None:
        g = self.seed(head_edits={PEER: ("100644", b"# another core\n")})   # so the two sides hold two reviews
        pr_wf, main_wf, setup = _fixture_parts()
        main_audit = fixture_shard(g["repo"], g["base"], JOBS)
        pr_audit = replace(main_audit, sha256=cp.GitRepo(g["repo"]).inputs_sha256(g["head"], main_audit.inputs, main_audit.unread))
        less = {k: v for k, v in main_audit.reasons.items() if k != cp.EVENT_VARIABLES}
        for name, a, b, why in (("both", pr_audit, main_audit, ""), ("the pull request's", replace(pr_audit, reasons=less), main_audit, "no reviewed reason"),
                                ("the nightly's", pr_audit, replace(main_audit, reasons=less), "no reviewed reason"),
                                ("members", replace(pr_audit, members=pr_audit.members[:-1]), main_audit, "different shard definitions")):
            with self.subTest(name):
                table = cp.ProfileTable((pr_wf, main_wf), (setup,), (a, b))
                pair, (pr, main) = self.pair(table, g), self.suites(table, g)
                pr = pr._replace(members=pr.members[:len(a.members)])
                if why:
                    with self.assertRaisesRegex(cp.Unknown, why):
                        table.verify_shard(g["repo"], pair, pr, main)
                else:
                    got = table.verify_shard(g["repo"], pair, pr, main)
                    self.assertEqual((got.pr, got.main), (pr_audit, main_audit))

    def test_selector_members_tools_architecture_and_lane_must_be_the_audited_ones(self) -> None:
        g = self.seed()
        table = self.table(g)
        pair, (pr, main) = self.pair(table, g), self.suites(table, g)

        def context(suite: cl.SuiteResult, **new: str) -> cl.SuiteResult:
            return suite._replace(setup=suite.setup._replace(context=suite.setup.context._replace(**new)))

        def other(suite: cl.SuiteResult, **new: object) -> cl.SuiteResult:
            return suite._replace(setup=suite.setup._replace(**new))

        guard = "{ [ ! -f modules/wharf-runs/hooks/x.py ] || %s; }" % pr.command
        for label, a, b, why in (
                ("selector", pr._replace(command=pr.command.replace("jobs", "landing")), main, "command is not the audited"),
                ("guard", pr._replace(command=guard), main._replace(command=guard), "command is not the audited"),
                ("direct", pr._replace(laned=False), main, "command is not the audited"),
                ("member gone", pr._replace(members=pr.members[:-1]), main, "members are not the audited"),
                ("members swapped", pr, main._replace(members=main.members[::-1]), "members are not the audited"),
                ("node", context(pr, node="v23.0.0"), main, r"differ \(node\)$"),
                ("quality tools", pr, context(main, ruff="0.17.4", shellcheck="0.10.0"), r"differ \(ruff, shellcheck\)$"),
                ("architecture", context(pr, arch="x64"), main, r"differ \(arch\)$"),
                ("lane", context(pr, runner_class="hosted"), main, "not this job's"),
                ("swapped sides", main, pr, "not this job's"),
                ("the other workflow", other(pr, workflow="nightly"), main, "not this job's"),
                ("another id", other(pr, suite_id=LANDING), main, "not this job's"),
                ("another commit", other(pr, checkout=pr.setup.checkout._replace(head_sha="f" * 40)), main, "not this job's")):
            with self.subTest(label), self.assertRaisesRegex(cp.Unknown, why):
                table.verify_shard(g["repo"], pair, a, b)
        # A red shard is as comparable as a green one: the environments are judged, never the verdicts.
        self.assertTrue(table.verify_shard(g["repo"], pair, pr._replace(rc=1), main))

    def test_every_difference_needs_its_own_pinned_reason(self) -> None:
        g = self.seed()
        full = fixture_shard(g["repo"], g["fork"], JOBS).reasons
        for gone in full:
            with self.subTest(gone):
                table = self.table(g, reasons={k: v for k, v in full.items() if k != gone})
                with self.assertRaisesRegex(cp.Unknown, "no reviewed reason"):
                    table.verify_shard(g["repo"], self.pair(table, g), *self.suites(table, g))
        # A relevant variable: one more export, or another value of a known one, is a difference nobody reviewed.
        pr_wf, main_wf, setup = _fixture_parts()
        for exports in ({"LINUX_TOOLS": "1", "HELM_BOARD_ANY_OS": "1"}, {"LINUX_TOOLS": "2"}):
            with self.subTest(exports=exports):
                table = cp.ProfileTable((replace(pr_wf, exports=exports), main_wf), (setup,), (fixture_shard(g["repo"], g["fork"], JOBS),))
                with self.assertRaisesRegex(cp.Unknown, "no reviewed reason"):
                    table.verify_shard(g["repo"], self.pair(table, g), *self.suites(table, g))
        # So is another value of a checkout setting that differed before, or the same two values the other way round.
        for new_pr, new_main in (({}, {"checkout_depth": 50}), ({"checkout_depth": 7}, {}), ({"persist_credentials": True}, {"persist_credentials": False})):
            with self.subTest(pr=new_pr, main=new_main):
                table = cp.ProfileTable((replace(pr_wf, **new_pr), replace(main_wf, **new_main)), (setup,), (fixture_shard(g["repo"], g["fork"], JOBS),))
                with self.assertRaisesRegex(cp.Unknown, "no reviewed reason"):
                    table.verify_shard(g["repo"], self.pair(table, g), *self.suites(table, g))
        # A pair another table verified is no pair of this one.
        table = self.table(g)
        with self.assertRaisesRegex(cp.Unknown, "not verified by this table"):
            cp.verify_shard(g["repo"], self.pair(table, g), *self.suites(table, g))
        # Nor is one with a side's workflow or setup from elsewhere, equal or not, and no pair can hide its differences.
        pair, suites = self.pair(table, g), self.suites(table, g)
        for new in ({"workflow": replace(pair.pr.workflow)}, {"setup": replace(pair.pr.setup)}):
            with self.subTest(new), self.assertRaisesRegex(cp.Unknown, "not verified by this table"):
                table.verify_shard(g["repo"], replace(pair, pr=replace(pair.pr, **new)), *suites)
        table = self.table(g, reasons={cp.EVENT_VARIABLES: "x"})
        with self.assertRaisesRegex(cp.Unknown, "no reviewed reason"):
            table.verify_shard(g["repo"], replace(self.pair(table, g), env_diffs={}, checkout_diffs=()), *suites)

    def test_an_unreviewed_or_guarded_id_is_unknown_even_at_exit_zero(self) -> None:
        g = self.seed()
        table = self.table(g)
        for mid in ("regatta", "plugin", "keel-dlist", "keel-side", "helm-ask-old", "helm-ships", "wharf-tools", "wharf-runs-queue",
                    LANDING, "", None):
            for reads in (table, cp):   # production refuses each too, its own landing review aside: these are not its commits
                with self.subTest(mid), self.assertRaises(cp.Unknown) as got:
                    reads.shard_at(g["repo"], g["base"], mid)
                if mid != LANDING or reads is table:
                    self.assertEqual(str(got.exception), "matrix id has no reviewed shard")
        # The saved regatta nightly: a complete record, and still no review of what it reaches.
        run, job = self.api.run(1006), next(j for j in self.api.jobs(1006)["jobs"] if j["id"] == 500029)
        self.assertEqual(cl.read_suite(job, self.api.job_log(500029), run=run).command, "bash modules/regatta/tests/check.sh")

    def test_no_audit_can_hold_a_guard_or_shell_syntax(self) -> None:
        g = self.seed()
        plain = "bash modules/keel/tests/check.sh --shard dlist"
        for command in ("{ [ ! -f modules/keel/hooks/sheep_gate.py ] || %s; }" % plain,    # keel's guard as the line has it
                        "{ [ ! -d modules/keel ] || %s; }" % plain, plain + "; }", plain + " && true", plain + " #", plain + "\n",
                        "bash modules/keel/tests/check.sh", "claude plugin validate --strict .", "LINUX_TOOLS=1 " + plain,
                        "bash modules/$X/tests/check.sh --shard dlist", ""):
            with self.subTest(command), self.assertRaisesRegex(ValueError, "one plain check.sh shard"):
                fixture_shard(g["repo"], g["fork"], JOBS, id="keel-dlist", command=command)
        for changes, why in (({"members": ()}, "members"), ({"members": ("node", "node")}, "members"), ({"inputs": (PEER,)}, "member's script"),
                             ({"unread": {"modules/*/tests/": "x"}}, "member's script"), ({"unread": {MAIN_RED: ""}}, "empty reason"),
                             ({"sha256": "0"}, "digest"), ({"reasons": {"ID": ""}}, "empty reason"), ({"id": LANDING}, "of its id")):
            with self.subTest(changes), self.assertRaisesRegex(ValueError, why):
                fixture_shard(g["repo"], g["fork"], JOBS, **changes)
        # check_compare's splitter is never asked: a guard's words would come back as files.
        table = self.table(g)
        with patch.object(check_compare, "files_of", side_effect=AssertionError("shell syntax handed to files_of")):
            self.assertTrue(table.verify_shard(g["repo"], self.pair(table, g), *self.suites(table, g)))


class AcrossCommitsTests(unittest.TestCase):
    """S47: when one commit's run speaks for another, and what a pull request's merge base must be."""

    HELM_LOG, NOTE = "modules/helm/CHANGELOG.md", "docs/index.md"
    READ, PATHS = "^a path the shard could read differs between the commits$", "^the commits track different paths or modes$"

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name)
        self.g = seed_repo(self.t / "g", {**PUBLIC_BLOBS, **SHARD_BLOBS})
        self.repo, self.cfg, self.fork = Path(self.g["repo"]), Path(self.g["cfg"]), self.g["fork"]

    def git(self, *args: str, inp: bytes | None = None) -> str:
        return _git(self.repo, self.cfg, *args, inp=inp)

    def commit(self, parent: str, edits: dict[str, tuple[str, bytes] | None], *more: str) -> str:
        """A child of `parent` with `edits` made (None deletes; a mode of 120000 or 160000 stands for a link or a submodule).
        It is built in an index of its own: the checkout stays where the seed left it."""
        index = {"GIT_INDEX_FILE": str(self.t / "index")}
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, **index, "GIT_CONFIG_GLOBAL": str(self.cfg)}

        def run(*args: str) -> str:
            return subprocess.run(["git", "-C", str(self.repo), *args], env=env, check=True, capture_output=True, text=True,
                                  stdin=subprocess.DEVNULL).stdout.strip()
        run("read-tree", parent)
        for path, blob in edits.items():
            if blob is None:
                run("update-index", "--force-remove", path)
                continue
            oid = blob[1].decode() if blob[0] == "160000" else self.git("hash-object", "-w", "--stdin", inp=blob[1])
            run("update-index", "--add", "--cacheinfo", "%s,%s,%s" % (blob[0], oid, path))
        return self.git("commit-tree", run("write-tree"), "-p", parent, *more, "-m", "fixture: child")

    def review(self, rev: str, shard: str = JOBS, unread: dict[str, str] | None = None, **changes: object) -> cp.ShardAudit:
        """A review of `shard` made at `rev`, with more paths named as unread."""
        audit = fixture_shard(str(self.repo), rev, shard)
        skip = {**audit.unread, **(unread or {})}
        return replace(audit, unread=skip, sha256=cp.GitRepo(self.repo).inputs_sha256(rev, audit.inputs, skip), **changes)

    def table(self, *reviews: cp.ShardAudit, setups: tuple[cp.SetupAudit, ...] = ()) -> cp.ProfileTable:
        pr_wf, main_wf, setup = _fixture_parts()
        return cp.ProfileTable((pr_wf, main_wf), (setup, *setups), tuple({(a.id, a.sha256): a for a in reviews}.values()))

    def refused(self, table: cp.ProfileTable, a: str, b: str, why: str, shard: str = JOBS) -> None:
        for one, two in ((a, b), (b, a)):
            with self.assertRaisesRegex(cp.Unknown, why):
                table.same_inputs(self.repo, one, two, shard)

    def test_a_run_speaks_across_an_edit_its_review_names_as_unread(self) -> None:
        text = ("100644", b"# more\n")
        newer = self.commit(self.fork, {self.HELM_LOG: text, MAIN_RED: text})
        table = self.table(self.review(self.fork))
        for a, b in ((self.fork, newer), (newer, self.fork)):
            got = table.same_inputs(self.repo, a, b, JOBS)
            self.assertEqual((got.matrix_id, got.revs, got.unread), (JOBS, (a, b), (self.HELM_LOG, MAIN_RED)))
            self.assertEqual(got.audits, table._shards * 2)
        self.assertEqual(table.same_inputs(self.repo, newer, newer, JOBS).unread, ())
        # The other shard may load main_red.py, so the same two commits differ for it, reviewed at both or not.
        self.refused(self.table(*(self.review(rev, LANDING) for rev in (self.fork, newer))), self.fork, newer, self.READ, LANDING)
        self.refused(self.table(self.review(self.fork, LANDING)), self.fork, newer, "^shard inputs are not audited$", LANDING)
        # A document outside the inputs ends no review, and is compared all the same until one names it.
        note = self.commit(newer, {self.NOTE: text})
        self.assertEqual(table.shard_at(self.repo, note, JOBS), table._shards[0])
        self.refused(table, self.fork, note, self.READ)
        named = self.table(self.review(self.fork, unread={self.NOTE: "no member opens it"}))
        self.assertEqual(named.same_inputs(self.repo, self.fork, note, JOBS).unread, (self.NOTE, self.HELM_LOG, MAIN_RED))

    def test_any_other_difference_is_refused_though_each_commit_is_reviewed(self) -> None:
        text, dep = ("100644", b"# more\n"), {"modules/regatta/lib/dep.py": ("100644", b"x\n")}
        for name, edits, why in (
                ("delegate", {DELEGATE: ("100755", b"# other\n")}, self.READ), ("peer", {PEER: text}, self.READ),
                ("member", {SUITE % "node": ("100755", b"# other\n")}, self.READ),
                ("outside", {OUTSIDE + "x/os": text}, self.READ), ("at the root", {"README.md": text}, self.READ),
                ("the pull request's workflow", {cp.PR_WORKFLOW: text}, self.READ),
                ("mode", {DELEGATE: ("100644", SHARD_BLOBS[DELEGATE][1])}, self.PATHS),
                ("mode of an unread path", {MAIN_RED: ("100755", SHARD_BLOBS[MAIN_RED][1])}, self.PATHS),
                ("a dependency", dep, self.PATHS), ("a delegate gone", {DELEGATE: None}, self.PATHS),
                ("an unread path gone", {MAIN_RED: None}, self.PATHS), ("one more document", {"docs/new.md": text}, self.PATHS),
                ("one more changelog", {"modules/keel/CHANGELOG.md": text}, self.PATHS)):
            with self.subTest(name):
                newer = self.commit(self.fork, edits)
                table = self.table(*(self.review(rev) for rev in (self.fork, newer)))
                for rev in (self.fork, newer):
                    self.assertEqual(table.shard_at(self.repo, rev, JOBS).id, JOBS)
                self.refused(table, self.fork, newer, why)

    def test_a_setup_file_is_compared_though_a_review_calls_its_folder_unread(self) -> None:
        path, text = "modules/helm/tests/check.sh", ("100755", LISTER[1] + b"# more\n")
        beside = "modules/helm/tests/test_x.sh"
        start = self.commit(self.fork, {beside: ("100755", b"# x\n")})
        newer = self.commit(start, {path: text})
        setup = replace(_fixture_parts({**PUBLIC_BLOBS, path: text})[2], id="fixture-setup-v2")
        audit = self.review(start, unread={"modules/helm/tests/": "another module's suite"})
        table = self.table(audit, setups=(setup,))
        for rev in (start, newer):
            self.assertEqual(table.shard_at(self.repo, rev, JOBS), audit)
        self.refused(table, start, newer, self.READ)
        self.assertEqual(table.same_inputs(self.repo, start, self.commit(start, {beside: ("100755", b"# y\n")}), JOBS).unread, (beside,))

    def test_a_third_checkout_changes_no_answer_and_none_of_its_scripts_run(self) -> None:
        dep, marker = "modules/regatta/lib/dep.py", self.t / "ran"
        added = self.commit(self.fork, {dep: ("100644", b"x\n")})
        edited = self.commit(added, {dep: ("100644", b"y\n")})
        later = self.commit(added, {self.HELM_LOG: ("100644", b"# more\n")})
        table = self.table(*(self.review(rev) for rev in (self.fork, added, edited)))
        third = self.t / "third"
        self.git("worktree", "add", "-q", "--detach", str(third), self.g["head"])
        self.assertFalse((third / dep).exists())
        for rel in ("modules/wharf-runs/tests/check.sh", DELEGATE, ".github/ci/share.sh"):
            (third / rel).write_text("#!/usr/bin/env bash\ntouch '%s'\n" % marker)
        for where in (self.repo, third):
            with self.subTest(where.name):
                self.assertEqual(table.same_inputs(where, added, later, JOBS).unread, (self.HELM_LOG,))
                for a, b, why in ((self.fork, added, self.PATHS), (added, edited, self.READ)):
                    for one, two in ((a, b), (b, a)):
                        with self.assertRaisesRegex(cp.Unknown, why):
                            table.same_inputs(where, one, two, JOBS)
        self.assertFalse(marker.exists())

    def test_the_shard_must_be_one_definition_at_both_ends(self) -> None:
        # An older end whose reviewed member list was another.
        newer = self.commit(self.fork, {DELEGATE: ("100755", b"# other\n")})
        table = self.table(self.review(self.fork, members=MEMBERS[JOBS][:-1]), self.review(newer))
        self.refused(table, self.fork, newer, "^the commits do not hold one shard definition$")
        # An older end whose own list of suites nobody reviewed.
        older = self.commit(self.fork, {"modules/wharf-runs/tests/suites": ("100644", b"node\n")})
        self.refused(self.table(self.review(older), self.review(self.fork)), older, self.fork, "^checked-out setup inputs are not audited$")
        self.refused(table, self.fork, newer, "^matrix id has no reviewed shard$", "regatta")

    def test_a_peer_newly_read_at_one_end_is_read_at_both(self) -> None:
        skip, newer = {PEER: "no member loads it"}, self.commit(self.fork, {PEER: ("100644", b"# other\n")})
        before, after = self.review(self.fork, unread=skip), self.review(newer)
        self.assertEqual(self.table(before).same_inputs(self.repo, self.fork, newer, JOBS).unread, (PEER,))
        # The older review holds at the newer commit too: whichever is listed first, the one that reads the peer decides.
        for reviews in ((before, after), (after, before)):
            self.refused(self.table(*reviews), self.fork, newer, self.READ)

    def test_links_submodules_and_missing_objects_are_refused(self) -> None:
        for name, blob in (("link", ("120000", b"../modules/helm/CHANGELOG.md")), ("submodule", ("160000", self.fork.encode()))):
            with self.subTest(name):
                older = self.commit(self.fork, {"docs/profiles-2": blob})
                newer = self.commit(older, {self.HELM_LOG: ("100644", b"# more\n")})
                table = self.table(self.review(older))
                self.assertEqual(table.shard_at(self.repo, newer, JOBS).id, JOBS)
                self.refused(table, older, newer, "^a link or a submodule stands in one of the trees$")
                self.refused(table, self.fork, newer, "^a link or a submodule stands in one of the trees$")
        newer, table = self.commit(self.fork, {self.NOTE: ("100644", b"# more\n")}), self.table(self.review(self.fork))
        self.refused(table, self.fork, "0" * 39 + "1", "missing or unreadable")
        self.refused(table, self.fork, "main", "^invalid commit SHA$")
        with self.assertRaisesRegex(cp.Unknown, "^out of time$"):
            table.same_inputs(cp.GitRepo(self.repo, until=time.monotonic() - 1), self.fork, self.fork, JOBS)
        for spec in (newer + ":docs", self.fork + ":" + DELEGATE):   # a folder no input is in, then an input
            oid = self.git("rev-parse", spec)
            (self.repo / ".git/objects" / oid[:2] / oid[2:]).unlink()
            self.refused(table, self.fork, newer, "missing or unreadable")

    def test_a_pull_request_has_one_merge_base_with_the_shard_reviewed_there(self) -> None:
        g, table = self.g, self.table(self.review(self.fork))
        got = table.fork_of(self.repo, g["head"], g["base"], JOBS)
        self.assertEqual((got.matrix_id, got.head, got.base, got.main), (JOBS, g["head"], self.fork, g["base"]))
        self.assertEqual(got.audits, table._shards * 3)
        self.assertEqual(table.fork_of(self.repo, g["merge"], g["base"], JOBS).base, g["base"])   # main merged in
        # A branch that edits an input still has a fork, where its own state was reviewed: the record claims no equality.
        edited = self.commit(self.fork, {DELEGATE: ("100755", b"# other\n")})
        both = self.table(self.review(self.fork), self.review(edited))
        self.assertEqual([a.sha256 for a in both.fork_of(self.repo, edited, g["base"], JOBS).audits],
                         [self.review(rev).sha256 for rev in (edited, self.fork, self.fork)])
        with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
            table.fork_of(self.repo, edited, g["base"], JOBS)
        # Put back to the reviewed state, only the fork itself is unreviewed.
        restored = [self.commit(edited, {DELEGATE: SHARD_BLOBS[DELEGATE], "docs/%s.md" % n: ("100644", b"x\n")}) for n in "ab"]
        self.assertEqual({table.shard_at(self.repo, rev, JOBS).id for rev in restored}, {JOBS})
        with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
            table.fork_of(self.repo, *restored, JOBS)
        other = self.table(self.review(self.fork), self.review(edited, members=MEMBERS[JOBS][:-1]))
        with self.assertRaisesRegex(cp.Unknown, "^the commits do not hold one shard definition$"):
            other.fork_of(self.repo, *restored, JOBS)

    def test_a_missing_doubled_or_shortened_history_gives_no_merge_base(self) -> None:
        g, table = self.g, self.table(self.review(self.fork))
        orphan = self.git("commit-tree", self.fork + "^{tree}", "-m", "fixture: orphan")
        with self.assertRaisesRegex(cp.Unknown, "^commits have no merge base$"):
            table.fork_of(self.repo, g["head"], orphan, JOBS)
        crossed = [self.commit(a, {}, "-p", b) for a, b in ((g["head"], g["base"]), (g["base"], g["head"]))]
        self.assertEqual(set(cp.GitRepo(self.repo).merge_bases(*crossed)), {g["head"], g["base"]})
        with self.assertRaisesRegex(cp.Unknown, "^the pull request has no single merge base$"):
            table.fork_of(self.repo, *crossed, JOBS)
        shallow = self.t / "shallow"
        subprocess.run(["git", "clone", "-q", "--depth", "2", "--no-single-branch", self.repo.as_uri(), str(shallow)], check=True,
                       capture_output=True, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_CONFIG_GLOBAL": str(self.cfg)})
        with self.assertRaisesRegex(cp.Unknown, "^a shallow clone cannot show the merge base$"):
            table.fork_of(shallow, g["head"], g["base"], JOBS)

    def test_the_two_production_calls_take_no_fixtures_trust(self) -> None:
        g = self.g
        for call in (lambda r: cp.same_inputs(r, self.fork, self.fork, JOBS), lambda r: cp.fork_of(r, g["head"], g["base"], JOBS)):
            with self.assertRaisesRegex(cp.Unknown, "^shard inputs are not audited$"):
                call(self.repo)
            with self.assertRaisesRegex(cp.Unknown, "^not a local Git repository$"):
                call(None)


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

    def test_the_reviewed_shards_are_the_check_lines_own(self) -> None:
        """Each production review's command, members and Linux eligibility where `check.sh` and `linux-ids` are the pinned ones, and
        what production answers at this commit: the review, or a refusal once anything it could read has moved."""
        lister = subprocess.run(["bash", "modules/wharf-runs/tests/check.sh", "--list-shards"], cwd=REPO, capture_output=True,
                                text=True, stdin=subprocess.DEVNULL, check=True).stdout
        shards = dict(row.split("\t") for row in lister.splitlines())
        text = (REPO / "modules/wharf-runs/tests/check.sh").read_text()
        ids = (REPO / ".github/ci/linux-ids").read_text().split()
        self.assertEqual({a.id for a in cp.PRODUCTION._shards}, {JOBS, LANDING})
        self.assertEqual({a.id for a in cp.PRODUCTION._shards if MAIN_RED in a.unread}, {JOBS})
        cfg = self.t / "cfg"
        cfg.write_text("")
        # The files read above are the working tree's: judge them where they are the pinned ones, committed or not.
        here = {p: _sha256((REPO / p).read_bytes()) for p in ("modules/wharf-runs/tests/check.sh", ".github/ci/linux-ids")}
        for matrix_id in (JOBS, LANDING):
            reviews = [a for a in cp.PRODUCTION._shards if a.id == matrix_id]
            groups = {a.group for a in reviews}
            if any(s.group in groups and here.items() <= {b.path: b.sha256 for b in s.blobs}.items() for s in cp.PRODUCTION._setups.values()):
                linux_ok = re.search(r'^LINUX_OK="([^"]*)"$', text, re.M)
                self.assertIsNotNone(linux_ok)
                members = tuple(shards[matrix_id.rsplit("-", 1)[-1]].split())
                self.assertIn(members, [a.members for a in reviews])
                self.assertLessEqual(set(members), set(linux_ok.group(1).split()))
                self.assertIn(matrix_id, ids)
        stale = [mid for mid, audit in standing(cp.PRODUCTION, REPO, _git(REPO, cfg, "rev-parse", "HEAD")).items() if audit is None]
        if stale:
            why = "%s: an input changed since its audit, so production refuses it until it is reviewed" % ", ".join(stale)
            print("skip: " + why)
            self.skipTest(why)


if __name__ == "__main__":
    unittest.main()
