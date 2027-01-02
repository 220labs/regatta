#!/usr/bin/env python3
"""park-wakes-redo S48, S49: validate a build's frozen CI summary at A and resolve its red context (bin/ci_build.py).

Exercises S19's real capture/read path, check_compare.Run.read, contract and coverage reconciliation at A and O,
summary target parsing, O's branch protection, genuine `check` job/step verification, Linux alias/round resolution,
cross-checking across captures/links/attempts/children, and unchanged local refusals. No network.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
LOCAL_HELLO = "python3 modules/helloworld/bin/helloworld check . --ref HEAD"
LOCAL_REFS = "python3 modules/regatta/tests/overlay_refs.py ."
SUITE_A = "bash modules/wharf-runs/tests/check.sh"
SUITE_B = "bash modules/keel/tests/check.sh"
RUN_URL = "https://github.com/acme/widget/actions/runs/1002"
JOB_URL_1 = "https://github.com/acme/widget/actions/runs/1002/job/500006"
JOB_URL_2 = "https://github.com/acme/widget/actions/runs/1002/job/500007"
FAILED_AT = "<the red, during this run>"   # make_capture writes the time in


def _check_yml(commands: list[str]) -> str:
    return (
        "name: check\n"
        "on: [push, schedule]\n"
        "jobs:\n"
        "  check:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - name: check\n"
        "        run: |\n"
        "          %s\n"
        "      - name: done\n"
        "        run: echo ok\n" % " && ".join(commands)
    )


class _CiBuildFixture:
    def __init_subclass__(cls, **kw: object) -> None:
        super().__init_subclass__(**kw)
        cls._class_cleanups = []

    @classmethod
    def setUpClass(cls) -> None:
        cls.top = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.top.cleanup)
        cls.t = Path(cls.top.name).resolve()
        for part in ("seat", "config/wharf-runs", "config/regatta"):
            (cls.t / part).mkdir(parents=True)
        env = {
            "PATH": os.environ["PATH"],
            "HOME": str(cls.t / "seat"),
            "TMPDIR": str(cls.t),
            "REGATTA_CONFIG": str(cls.t / "config"),
            "REGATTA_HOME": str(BIN.parents[2]),
            "CLAUDE_CODE_SESSION_ID": "s48-build-session",
            "CLAUDE_UNATTENDED": "1",
            "CHECK_HOST": "box-a",
            "DISPATCH_HOST": "box-a",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        if "TZ" in os.environ:
            env["TZ"] = os.environ["TZ"]
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        cls.addClassCleanup(p.stop)
        sys.path[:0] = [str(BIN), str(BIN.parents[1] / "regatta/tests")]
        import own_config
        own_config.own(cls.t, "test_ci_build.py")
        (cls.t / "config/regatta/log-dir").write_text(str(cls.t / "logs") + "\n")
        (cls.t / "config/wharf-runs/redrive").write_text("on\n")
        (cls.t / "config/wharf-runs/hosts-sample").write_text("off\n")
        import check_ci
        import check_compare
        import ci_build
        import main_red
        cls.ci_build = ci_build
        cls.cc = check_compare
        cls.check_ci = check_ci
        cls.mr = main_red
        cfg_patch = patch.object(cls.mr.common, "CONFIG", cls.t / "config")
        cfg_patch.start()
        cls.addClassCleanup(cfg_patch.stop)
        assert cls.mr.common.CONFIG == cls.t / "config"

    def setUp(self) -> None:
        self.case = Path(tempfile.mkdtemp(dir=self.t))
        self.repo = self.case / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test" + chr(64) + "example.invalid")
        self.git("config", "core.hooksPath", "/dev/null")
        self.git("config", "maintenance.auto", "false")
        self.git("config", "gc.auto", "0")
        self.branch = "claude/box-a/2026-12-26-s48-case"
        self.session = os.environ["CLAUDE_CODE_SESSION_ID"]
        self.patches = [
            patch.object(self.mr.common, "LOG_DIR", str(self.case / "logs")),
            patch.object(self.mr.common, "host_name", return_value="box-a"),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.seed_repo()

    def git(self, *args: str) -> str:
        return subprocess.check_output(["git", "-C", str(self.repo), *args], text=True, stderr=subprocess.PIPE).strip()

    def write(self, rel: str, text: str) -> None:
        target = self.repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def commit(self, msg: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-qm", msg)
        return self.git("rev-parse", "HEAD")

    def seed_repo(self, *, commands: list[str] | None = None, use_share: bool = True,
                  yml_commands: list[str] | None = None, ci_line: list[str] | None = None) -> None:
        commands = commands if commands is not None else [SUITE_A, SUITE_B, LOCAL_HELLO]
        self.write("AGENTS.md", "- check: `%s`\n" % " && ".join(commands))
        if use_share:
            self.write(".github/ci/share.sh", "#!/usr/bin/env bash\nexit 0\n")
            self.write("modules/keel/hooks/sheep_gate.py", "# guard present\n")
            yml = yml_commands if yml_commands is not None else [
                SUITE_A, "{ [ ! -f modules/keel/hooks/sheep_gate.py ] || %s; }" % SUITE_B
            ]
            self.write(".github/workflows/check.yml", _check_yml(yml))
        else:
            line = ci_line if ci_line is not None else [c for c in commands if c not in self.ci_build.LOCAL_SET]
            self.write(".github/ci/line", "\n".join(line) + "\n")
        self.main_sha = self.commit("fixture: main contract")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch)
        self.write("notes.txt", "branch change\n")
        self.head_sha = self.commit("fixture: branch A")
        self.install_supervisor()

    def install_supervisor(self) -> None:
        runs = self.t / "seat/Library/Logs/claude-weekly/run-seed-runs"
        runs.mkdir(parents=True, exist_ok=True)
        for old in runs.glob("*.json"):
            old.unlink()
        row = {
            "session": self.session, "repo": str(self.repo), "wt": str(self.repo), "branch": self.branch,
            "queue": "local:repo--s48-case", "queue_job_id": "a" * 32, "queue_lease_n": 1, "started": 0,
        }
        (runs / ("fixture.%s.json" % self.session[:8])).write_text(json.dumps(row))

    def make_capture(
        self,
        *,
        summary_lines: list[str] | None = None,
        commands: list[str] | None = None,
        ci_covered: list[str] | None = None,
        ci_known: bool = True,
        road: str = "ci",
        partial: str = "",
        local_rows: list[tuple[int, str, str, str]] | None = None,
        ci_obs: dict | None | str = "default",
        ci_mode: str = "full",
        contexts: list[str] | None = None,
        meta_overrides: dict | None = None,
        capture_overrides: dict | None = None,
        extra_files: dict[str, bytes] | None = None,
        rehash_capture: bool = True,
    ) -> tuple[str, dict, Path]:
        """Build a real S19 frozen capture via check_compare.meta + main_red.capture_build, with optional mutations."""
        out = Path(tempfile.mkdtemp(dir=self.case, prefix="run-"))
        commands = [SUITE_A, SUITE_B, LOCAL_HELLO] if commands is None else commands
        ci_covered = [SUITE_A, SUITE_B] if ci_covered is None else ci_covered
        local_rows = [(0, "local-01-helloworld.log", LOCAL_HELLO, "ok helloworld\n")] if local_rows is None else local_rows
        self.cc.meta(str(self.repo), str(out), road, ci_known, "\n".join(ci_covered), "\n".join(commands), partial)
        if meta_overrides:
            meta = json.loads((out / self.cc.RUN_META).read_text())
            meta.update(meta_overrides)
            (out / self.cc.RUN_META).write_text(json.dumps(meta) + "\n")
        tsv_lines = []
        for rc, log_name, cmd, body in local_rows:
            if body is not None:
                (out / log_name).write_text(body)
            tsv_lines.append("%d\t%s\t%s" % (rc, log_name, cmd))
        (out / self.cc.ROWS).write_text(("\n".join(tsv_lines) + "\n") if tsv_lines else "")
        if summary_lines is None:
            local_ok = sum(1 for rc, *_ in local_rows if rc == 0)
            summary_lines = [
                "12:00 rc=1 0s CI check-linux \u2014 job suite (wharf-runs-jobs) (failure) | FAIL shared; %s" % RUN_URL,
                *("12:00 rc=%d 1s %s" % (rc, cmd) for rc, _, cmd, _ in local_rows),
                ("FAILED %d/%d checks passed; 1/2 CI checks passed" % (1 + local_ok, 2 + len(local_rows))
                 if local_rows else "FAILED 1/2 CI checks passed"),
            ]
        (out / "summary").write_text("\n".join(summary_lines) + "\n")
        if ci_obs == "default":
            ci_obs = {
                "head": self.head_sha, "observed_main": self.main_sha, "failed_at": FAILED_AT,
                "mode": ci_mode, "contexts": contexts or ["check", "ci/circleci: check-linux"],
                "repository": "acme/widget", "pr": 7, "runs": {}, "rows": [
                    {"name": m[1], "bucket": "fail", "link": m[2]} for m in
                    (re.search(r" rc=1 0s CI (.+?) \u2014 .*; (https?://\S+)$", ln) for ln in summary_lines) if m],
            }
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if isinstance(ci_obs, dict) and ci_obs.get("failed_at") == FAILED_AT:
            ci_obs = dict(ci_obs, failed_at=stamp)
        if capture_overrides and capture_overrides.get("ci_failed_at") == FAILED_AT:
            capture_overrides = dict(capture_overrides, ci_failed_at=stamp)
        if isinstance(ci_obs, str):
            (out / ".check-ci.json").write_text(ci_obs)
        elif ci_obs is not None:
            (out / ".check-ci.json").write_text(json.dumps(ci_obs) + "\n")
        loop = {"branch": self.branch, "session": self.session, "started": 0}
        if partial.startswith("--only"):
            folder = self.mr.build_red.folder(self.mr, self.repo)
            folder.mkdir(parents=True, exist_ok=True)
            meta_now = json.loads((out / self.cc.RUN_META).read_text())
            self.cc.write_json(str(folder / self.cc.LATEST),
                               {"out": str(out), "id": meta_now["id"], "session": self.session})
        cid = self.mr.capture_build(self.repo, loop)
        if not cid:
            # Construct a frozen capture directly for negative inputs that build_red.capture itself rejects.
            cid = self._freeze_directly(out, ci_obs if isinstance(ci_obs, dict) else {})
        home = self.mr.root() / "captures" / cid
        rec = json.loads((home / "capture.json").read_text())
        if extra_files:
            for name, body in extra_files.items():
                (home / "run" / name).write_bytes(body)
        if capture_overrides:
            rec.update(capture_overrides)
            if rehash_capture:
                rec["manifest"] = {
                    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted((home / "run").iterdir()) if p.is_file() and not p.is_symlink()
                }
                rec.pop("id", None)
                cid = self.mr.build_red.digest(rec)
                rec["id"] = cid
                new_home = self.mr.root() / "captures" / cid
                if new_home != home:
                    home.rename(new_home)
                    home = new_home
            (home / "capture.json").write_text(json.dumps(rec) + "\n")
        return cid, rec, home

    def _freeze_directly(self, out: Path, ci_obs: dict) -> str:
        meta = json.loads((out / self.cc.RUN_META).read_text())
        contents = {p.name: p.read_bytes() for p in sorted(out.iterdir()) if p.is_file() and not p.is_symlink()}
        rec = {
            "version": 1, "session": self.session, "branch": self.branch,
            "queue": meta.get("queue"), "job_id": meta.get("job_id"), "lease_n": meta.get("lease_n"),
            "worktree": str(self.repo), "tested": self.head_sha, "host": "box-a",
            "check_host": meta.get("host"), "login": meta.get("login"), "mode": meta.get("mode"),
            "observed_main": ci_obs.get("observed_main", self.main_sha),
            "ci_failed_at": ci_obs.get("failed_at"), "failed_at": (out / "summary").stat().st_mtime,
            "pointer": {"out": str(out), "id": meta.get("id"), "session": self.session},
            "manifest": {k: hashlib.sha256(v).hexdigest() for k, v in contents.items()},
            "preparation": None, "restore": {}, "local": None, "matched_at": None,
        }
        cid = self.mr.build_red.digest(rec)
        rec["id"] = cid
        home = self.mr.root() / "captures" / cid
        (home / "run").mkdir(parents=True, exist_ok=True)
        for name, body in contents.items():
            (home / "run" / name).write_bytes(body)
        (home / "capture.json").write_text(json.dumps(rec) + "\n")
        return cid


class CiBuildSummary(_CiBuildFixture, unittest.TestCase):
    def test_local_commands_matches_check_ci(self) -> None:
        self.assertEqual(self.ci_build.LOCAL_COMMANDS, self.check_ci.LOCAL_COMMANDS)
        self.assertEqual(self.ci_build.ROUND_CTXS, self.check_ci.ROUND_CTXS)

    def test_replay_check_linux_and_keep_local_refusals_intact(self) -> None:
        cid, _rec, home = self.make_capture()
        summary = self.ci_build.read_summary(self.mr, self.repo, cid)
        self.assertEqual(summary.capture_id, cid)
        self.assertEqual(summary.tested, self.head_sha)
        self.assertEqual(summary.base, self.main_sha)
        self.assertEqual(summary.observed_main, self.main_sha)
        self.assertEqual(summary.ci_mode, "full")
        self.assertEqual(summary.ci_passed_count, 1)
        self.assertEqual(summary.ci_total_count, 2)
        self.assertEqual([t.name for t in summary.targets], ["check-linux"])
        self.assertEqual(summary.targets[0].slug, "acme/widget")
        self.assertEqual(summary.targets[0].run_id, 1002)
        self.assertIsNone(summary.targets[0].job_id)
        self.assertEqual([lv.command for lv in summary.local_verdicts], [LOCAL_HELLO])
        self.assertEqual(summary.local_verdicts[0].rc, 0)
        # Existing local refusals remain intact on this same frozen CI run.
        run = self.cc.Run.read(str(home / "run"))
        self.assertTrue(self.cc.whole_line(run))
        judged = self.cc.judge(str(self.repo), [str(home / "run")], None, need_main=False)
        self.assertEqual(judged["verdict"], "stop")
        self.assertIn("check-linux", judged["ci_red"])
        stands_why = self.mr.stands(run, self.repo, self.head_sha)
        self.assertEqual(stands_why, "the run is of part of the check line")
        # Even when whole_line passes, main_red.stands still refuses any CI-red run.
        local_only = copy.deepcopy(run)
        local_only.meta = dict(run.meta, commands=[LOCAL_HELLO], ci_covered=[])
        stands_ci = self.mr.stands(local_only, self.repo, self.head_sha)
        self.assertIsNotNone(stands_ci)
        self.assertIn("CI is red", stands_ci)
        # Also works from a worktree moved to restored tip B (reads A and O from Git objects alone).
        self.write("docs/handoff/2026-12-26-s48-case.md", "# brief restored at B\n")
        self.commit("fixture: restore brief to B")
        again = self.ci_build.read_summary(self.mr, self.repo, cid)
        self.assertEqual(again.tested, self.head_sha)

    def test_replay_default_round_and_aggregate_plus_child_summaries(self) -> None:
        cid_r, _, _ = self.make_capture(
            ci_mode="round",
            summary_lines=[
                "12:00 rc=1 0s CI check-linux: round \u2014 job suite (wharf-runs-jobs) (failure) | FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        sr = self.ci_build.read_summary(self.mr, self.repo, cid_r)
        self.assertEqual(sr.ci_mode, "round")
        self.assertEqual([t.name for t in sr.targets], ["check-linux: round"])
        self.assertEqual(sr.targets[0].run_id, 1002)

        # Aggregate plus child summaries, including one child reported twice and a log-failed line without URL.
        cid_c, _, _ = self.make_capture(
            summary_lines=[
                "12:00 rc=0 0s CI check",
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 failed log unavailable; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL one; %s" % JOB_URL_1,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL one | no trailing url",
                "12:00 rc=1 0s CI suite (wharf-runs-landing) \u2014 FAIL two; %s" % JOB_URL_2,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        sc = self.ci_build.read_summary(self.mr, self.repo, cid_c)
        self.assertEqual(sc.ci_passed_contexts, ("check",))
        self.assertEqual([t.name for t in sc.targets], [
            "ci/circleci: check-linux", "suite (wharf-runs-jobs)",
            "suite (wharf-runs-jobs)", "suite (wharf-runs-landing)",
        ])
        self.assertEqual([(t.run_id, t.job_id) for t in sc.targets], [
            (1002, None), (1002, 500006), (None, None), (1002, 500007),
        ])

    def test_ci_line_repo_no_locals_attended_and_symlinked_agents(self) -> None:
        # Clean repo using .github/ci/line and zero local commands.
        self.git("checkout", "-q", "main")
        (self.repo / ".github/ci/share.sh").unlink()
        (self.repo / ".github/workflows/check.yml").unlink()
        self.write("CLAUDE.md", "- check: `%s && %s`\n" % (SUITE_A, SUITE_B))
        (self.repo / "AGENTS.md").unlink()
        os.symlink("CLAUDE.md", self.repo / "AGENTS.md")
        self.write(".github/ci/line", "# comment\n%s\n%s\n" % (SUITE_A, SUITE_B))
        self.main_sha = self.commit("fixture: ci/line + symlinked AGENTS.md")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch + "-line")
        self.branch = self.branch + "-line"
        self.write("notes2.txt", "change\n")
        self.head_sha = self.commit("fixture: branch")
        self.install_supervisor()
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CLAUDE_UNATTENDED", None)
            cid, _, _ = self.make_capture(commands=[SUITE_A, SUITE_B], ci_covered=[SUITE_A, SUITE_B], local_rows=[])
        summary = self.ci_build.read_summary(self.mr, self.repo, cid)
        self.assertEqual(summary.mode, "attended")
        self.assertEqual(summary.local_verdicts, ())
        self.assertEqual(summary.end_line, "FAILED 1/2 CI checks passed")

    def test_false_coverage_and_contract_mismatches_refused(self) -> None:
        # 1. ci_known is False.
        cid, _, _ = self.make_capture(ci_known=False)
        with self.assertRaisesRegex(self.ci_build.Unknown, "CI coverage was not known"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 2. False coverage: LOCAL_COMMANDS claimed in ci_covered instead of running locally.
        cid, _, _ = self.make_capture(ci_covered=[SUITE_A, SUITE_B, LOCAL_HELLO], local_rows=[])
        with self.assertRaisesRegex(self.ci_build.Unknown, "false CI coverage"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 2b. False coverage: guarded command in check.yml whose guard file is absent at A.
        (self.repo / "modules/keel/hooks/sheep_gate.py").unlink()
        self.head_sha = self.commit("fixture: remove guard file at A")
        cid, _, _ = self.make_capture(ci_covered=[SUITE_A, SUITE_B])
        with self.assertRaisesRegex(self.ci_build.Unknown, "false CI coverage"):
            self.ci_build.read_summary(self.mr, self.repo, cid)
        self.write("modules/keel/hooks/sheep_gate.py", "# guard restored\n")
        self.head_sha = self.commit("fixture: restore guard file at A")

        # 3. False coverage: command in AGENTS.md that check.yml only matches as a prefix (--fast), not exact/guarded.
        self.git("checkout", "-q", "main")
        self.write(".github/workflows/check.yml", _check_yml([SUITE_A + " --fast", SUITE_B]))
        self.main_sha = self.commit("fixture: prefix only in check.yml")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch + "-prefix")
        self.branch = self.branch + "-prefix"
        self.write("x.txt", "1\n")
        self.head_sha = self.commit("fixture: branch prefix")
        self.install_supervisor()
        cid, _, _ = self.make_capture(ci_covered=[SUITE_A, SUITE_B])
        with self.assertRaisesRegex(self.ci_build.Unknown, "false CI coverage"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 4. Branch A drops SUITE_B from check.yml while O keeps it.
        self.git("checkout", "-q", "main")
        self.write(".github/workflows/check.yml", _check_yml([SUITE_A, SUITE_B]))
        self.main_sha = self.commit("fixture: both in O")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch + "-drop-ci")
        self.branch = self.branch + "-drop-ci"
        self.write(".github/workflows/check.yml", _check_yml([SUITE_A]))
        self.head_sha = self.commit("fixture: A drops SUITE_B from check.yml")
        self.install_supervisor()
        cid, _, _ = self.make_capture(ci_covered=[SUITE_A, SUITE_B])
        with self.assertRaisesRegex(self.ci_build.Unknown, "false CI coverage"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 5. Uncovered non-local command (omitted on red CI without UNRUN line).
        # It is named for the caller, never counted as passed.
        cid, _, _ = self.make_capture(ci_covered=[SUITE_A])
        self.assertEqual(self.ci_build.read_summary(self.mr, self.repo, cid).unrun, (SUITE_B,))

        # 6. Branch adds a new non-local command to AGENTS.md that O does not cover.
        self.write(".github/workflows/check.yml", _check_yml([SUITE_A, SUITE_B]))
        self.write("AGENTS.md", "- check: `%s && %s && bash modules/extra/tests/check.sh && %s`\n"
                   % (SUITE_A, SUITE_B, LOCAL_HELLO))
        self.head_sha = self.commit("fixture: branch adds extra command")
        cid, _, _ = self.make_capture(
            commands=[SUITE_A, SUITE_B, LOCAL_HELLO, "bash modules/extra/tests/check.sh"],
            ci_covered=[SUITE_A, SUITE_B],
        )
        extra = self.ci_build.read_summary(self.mr, self.repo, cid)
        self.assertEqual(extra.unrun, ("bash modules/extra/tests/check.sh",))
        self.assertNotIn(extra.unrun[0], extra.ci_covered + tuple(v.command for v in extra.local_verdicts))

        # 7. A command CI covers at both A and O, missing from the coverage list, is a contradiction, not unrun.
        cid, _, _ = self.make_capture(
            commands=[SUITE_A, SUITE_B, LOCAL_HELLO, "bash modules/extra/tests/check.sh"], ci_covered=[SUITE_A],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "missing from the coverage list"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

    def test_live_contract_and_check_yml_name_their_unrun_commands(self) -> None:
        """This repo's own AGENTS.md and check.yml together: a real regatta red gives a summary, not Unknown."""
        root = BIN.parents[2]
        texts = [root / p for p in ("AGENTS.md", ".github/workflows/check.yml", ".github/ci/share.sh")]
        if not all(p.is_file() for p in texts):
            self.skipTest("no check contract beside this checkout")
        for p in texts:
            self.write(str(p.relative_to(root)), p.read_text())
        self.write("modules/keel/hooks/sheep_gate.py", "# guard present\n")
        self.write("TODO.md", "# TODO\n")
        self.git("checkout", "-q", "main")
        self.main_sha = self.commit("fixture: the live contract")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch + "-live")
        self.branch += "-live"
        self.write("notes.txt", "live branch\n")
        self.head_sha = self.commit("fixture: branch on the live contract")
        self.install_supervisor()
        repo = self.ci_build.cp.GitRepo(self.repo, None)
        commands = self.ci_build._contract_at(repo, self.head_sha)
        kind, exact, share = self.ci_build._ci_coverage_at(repo, self.head_sha)
        covered = [c for c in commands if self.ci_build._covers(repo, self.head_sha, kind, exact, share, c)]
        local = [c for c in commands if c in self.ci_build.LOCAL_SET]
        self.assertIn(SUITE_A, covered)
        cid, _, _ = self.make_capture(
            commands=list(commands), ci_covered=covered,
            local_rows=[(0, "local-%02d.log" % i, c, "ok\n") for i, c in enumerate(local, 1)],
        )
        got = self.ci_build.read_summary(self.mr, self.repo, cid)
        self.assertEqual(got.unrun, tuple(c for c in commands if c not in covered and c not in local))

    def test_observation_from_another_run_refused(self) -> None:
        now = time.time()
        iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
        for label, at in (("before it began", now - 3600), ("after it ended", now + 3600)):
            with self.subTest(red=label):
                cid, _, _ = self.make_capture(ci_obs={
                    "head": self.head_sha, "observed_main": self.main_sha, "failed_at": iso(at), "mode": "full",
                    "contexts": ["check", "ci/circleci: check-linux"], "rows": [], "runs": {},
                })
                with self.assertRaisesRegex(self.ci_build.Unknown, "outside this check run"):
                    self.ci_build.read_summary(self.mr, self.repo, cid)

    def test_link_from_the_log_text_is_dropped(self) -> None:
        other = "https://github.com/other/repo/actions/runs/77/job/88"
        cid, _, _ = self.make_capture(
            ci_obs={
                "head": self.head_sha, "observed_main": self.main_sha, "failed_at": FAILED_AT, "mode": "full",
                "contexts": ["check", "ci/circleci: check-linux"], "runs": {},
                "rows": [{"name": "check-linux", "bucket": "fail", "link": RUN_URL}],
            },
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL case: got x; %s" % other,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        target = self.ci_build.read_summary(self.mr, self.repo, cid).targets[0]
        self.assertEqual((target.link, target.slug, target.run_id, target.job_id), (None,) * 4)
        self.assertIn(other, target.detail)

    def test_empty_and_mismatched_commands_refused(self) -> None:
        for bad_cmds in ([], [SUITE_A, LOCAL_HELLO], [SUITE_A, SUITE_B, LOCAL_HELLO, "bash extra.sh"]):
            cid, _, _ = self.make_capture(commands=bad_cmds)
            with self.assertRaises(self.ci_build.Unknown):
                self.ci_build.read_summary(self.mr, self.repo, cid)
        # Empty ci_covered refused.
        cid, _, _ = self.make_capture(ci_covered=[])
        with self.assertRaisesRegex(self.ci_build.Unknown, "CI coverage list"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

    def test_lost_duplicate_and_unconsumed_tsv_rows_and_bad_logs_refused(self) -> None:
        # 1. Lost row: summary has local verdict, TSV is empty.
        cid, _, _ = self.make_capture(
            local_rows=[],
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "incomplete or unreadable verdicts"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 2. Unconsumed extra row in TSV (frozen by S19 even when Run.read did not consume it).
        cid, _, _ = self.make_capture(
            local_rows=[
                (0, "local-01-helloworld.log", LOCAL_HELLO, "ok\n"),
                (1, "local-02-extra.log", LOCAL_REFS, "FAIL hidden\n"),
            ],
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "TSV rows do not match"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 3. Duplicate row in TSV for the same local command (first passes, second fails).
        cid, _, _ = self.make_capture(
            local_rows=[
                (0, "local-01-helloworld.log", LOCAL_HELLO, "ok\n"),
                (1, "local-02-helloworld.log", LOCAL_HELLO, "FAIL hidden\n"),
            ],
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "repeats a command"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 4. Missing log file referenced by TSV.
        cid, _, home = self.make_capture()
        (home / "run" / "local-01-helloworld.log").unlink()
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.read_summary(self.mr, self.repo, cid)

    def test_stale_dirty_tampered_and_identity_refusals(self) -> None:
        # 1. Stale output: run head is an older commit than tested A, or tested A is stale vs expected commit.
        cid, rec, home = self.make_capture(meta_overrides={"head": self.main_sha})
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not read"):
            self.ci_build.read_summary(self.mr, self.repo, cid)
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not match capture tested commit"):
            self.ci_build.validate_summary(self.repo, rec, home / "run")

        cid_ok, rec_ok, home_ok = self.make_capture()
        with self.assertRaisesRegex(self.ci_build.Unknown, "tested commit is stale"):
            self.ci_build.read_summary(self.mr, self.repo, cid_ok, tested=self.main_sha)
        mutated_run = self.cc.Run.read(str(home_ok / "run"))
        mutated_run.lines = []
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not match frozen check output"):
            self.ci_build.validate_summary(self.repo, rec_ok, mutated_run)

        # 2. Dirty or untracked A.
        for bad in ({"dirty": True}, {"dirty": None}, {"untracked": True}, {"untracked": None}):
            cid, _, _ = self.make_capture(meta_overrides=bad)
            with self.assertRaisesRegex(self.ci_build.Unknown, "not clean"):
                self.ci_build.read_summary(self.mr, self.repo, cid)

        # 3. Local road instead of CI road.
        cid, _, _ = self.make_capture(road="local")
        with self.assertRaisesRegex(self.ci_build.Unknown, "CI road"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 4. Missing supervisor queue/job_id/lease_n.
        cid, _, _ = self.make_capture(meta_overrides={"queue": None, "job_id": "", "lease_n": None})
        with self.assertRaisesRegex(self.ci_build.Unknown, "supervisor"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 5. Conflicting observed_main argument.
        cid, _, _ = self.make_capture()
        with self.assertRaisesRegex(self.ci_build.Unknown, "observed main SHA conflicts"):
            self.ci_build.read_summary(self.mr, self.repo, cid, observed_main=self.head_sha)

        # 6. Stale .check-ci.json for an older head, incomplete unknown marker, pending-only (no failed_at),
        # malformed JSON, context count mismatch, or full-mode round contradiction.
        cid, _, _ = self.make_capture(ci_obs={
            "head": self.main_sha, "observed_main": self.main_sha, "failed_at": FAILED_AT,
            "mode": "full", "contexts": ["check", "ci/circleci: check-linux"],
        })
        with self.assertRaisesRegex(self.ci_build.Unknown, "another commit"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        cid, _, _ = self.make_capture(ci_obs={
            "head": self.head_sha, "observed_main": self.main_sha, "failed_at": FAILED_AT,
            "mode": "full", "contexts": ["check", "ci/circleci: check-linux"], "unknown": "Timeout",
        })
        with self.assertRaisesRegex(self.ci_build.Unknown, "incomplete"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        cid, _, _ = self.make_capture(ci_obs={
            "head": self.head_sha, "observed_main": self.main_sha,
            "mode": "full", "contexts": ["check", "ci/circleci: check-linux"],
        })
        with self.assertRaisesRegex(self.ci_build.Unknown, "failed_at is missing"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        cid, _, _ = self.make_capture(ci_obs={
            "head": self.head_sha, "observed_main": self.main_sha, "failed_at": FAILED_AT,
            "mode": "full", "contexts": ["check"],
        })
        with self.assertRaisesRegex(self.ci_build.Unknown, "disagree with FAILED"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        cid, _, _ = self.make_capture(ci_obs="{not json", capture_overrides={"observed_main": self.main_sha})
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not read"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        cid, _, _ = self.make_capture(
            ci_mode="full",
            summary_lines=[
                "12:00 rc=1 0s CI check-linux: round \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "round-only context"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # 7. Tampered frozen file, symlinked local log, or extra unmanifested file in frozen run folder.
        cid, rec, home = self.make_capture()
        (home / "run" / "extra.txt").write_text("sneaky\n")
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not match capture manifest"):
            self.ci_build.validate_summary(self.repo, rec, home / "run")
        (home / "run" / "extra.txt").unlink()
        log_f = home / "run" / "local-01-helloworld.log"
        target_f = self.case / "real.log"
        target_f.write_bytes(log_f.read_bytes())
        log_f.unlink()
        os.symlink(target_f, log_f)
        with self.assertRaisesRegex(self.ci_build.Unknown, "not a regular file"):
            self.ci_build.validate_summary(self.repo, rec, home / "run")

    def test_symlinked_coverage_and_prose_contract_refused(self) -> None:
        # Symlinked share.sh refused.
        self.write("real-share.sh", "#!/usr/bin/env bash\nexit 0\n")
        (self.repo / ".github/ci/share.sh").unlink()
        os.symlink("../../real-share.sh", self.repo / ".github/ci/share.sh")
        self.head_sha = self.commit("fixture: symlinked share.sh")
        cid, _, _ = self.make_capture()
        with self.assertRaisesRegex(self.ci_build.Unknown, "not a regular file"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # Prose-only `- check:` refused.
        (self.repo / ".github/ci/share.sh").unlink()
        self.write(".github/ci/share.sh", "#!/usr/bin/env bash\nexit 0\n")
        self.write("AGENTS.md", "- check: run suites by hand\n")
        self.head_sha = self.commit("fixture: prose check contract")
        cid, _, _ = self.make_capture()
        with self.assertRaisesRegex(self.ci_build.Unknown, "not a command line"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

        # Escaping AGENTS.md symlink refused.
        (self.repo / "AGENTS.md").unlink()
        os.symlink("../outside.md", self.repo / "AGENTS.md")
        self.head_sha = self.commit("fixture: escaping AGENTS.md symlink")
        cid, _, _ = self.make_capture()
        with self.assertRaisesRegex(self.ci_build.Unknown, "outside the tree"):
            self.ci_build.read_summary(self.mr, self.repo, cid)

    def test_real_check_ci_complete_capture_and_ci_diagnostics_end_to_end(self) -> None:
        # Drive real check_ci.CI.complete + wait_verdict + ci_capture.observe + build_red.capture + ci_build.read_summary.
        import ci_actions
        self.write("modules/helloworld/bin/helloworld", "#!/usr/bin/env python3\nprint('ok helloworld')\n")
        self.head_sha = self.commit("fixture: real local command stub")
        out = Path(tempfile.mkdtemp(dir=self.case, prefix="real-ci-"))
        self.cc.meta(str(self.repo), str(out), "ci", True,
                     "\n".join([SUITE_A, SUITE_B]), "\n".join([SUITE_A, SUITE_B, LOCAL_HELLO]), "")
        ci = self.check_ci.CI(self.repo, out, 1, False)
        ci.slug, ci.common, ci.round = "acme/widget", self.mr.common, True
        ci.local_head = self.head_sha
        pr = {"number": 7, "base": {"ref": "main"}}
        ci.rest = lambda p, _t=None: pr if p.startswith("pulls/") else {"object": {"sha": self.main_sha}}
        ci.same_head = lambda *_a, **_kw: True
        ci.unask_ci = lambda *_a, **_kw: None
        rows = [
            {"name": "check", "bucket": "pass", "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
            {"name": "check-linux: round", "bucket": "fail", "link": RUN_URL},
            {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
        ]
        groups = [[rows[0]], [rows[1]]]
        ci.wait = lambda n, h, names, finish=False: ci.wait_verdict(n, h, names, rows, groups, True, finish)
        ci.gh = lambda *a, **_kw: subprocess.CompletedProcess(a, 0, "suite (wharf-runs-jobs)\tthe suite\tFAIL shared\n", "")
        api = SimpleNamespace(
            run=lambda rid: {"id": rid, "run_attempt": 1, "run_number": 9, "created_at": "2026-12-26T11:00:00Z",
                             "status": "completed"},
            jobs=lambda rid, att: [{"id": 500006, "name": "suite (wharf-runs-jobs)", "run_attempt": att,
                                    "conclusion": "failure"}],
            log=lambda *_a: SimpleNamespace(text="Set up job\nFAIL shared\n", sha256="b" * 64),
        )
        with patch.object(ci_actions, "Actions", return_value=api), contextlib.redirect_stdout(io.StringIO()):
            rc = ci.complete(7, self.head_sha, ["check", "ci/circleci: check-linux"], [LOCAL_HELLO])
        self.assertEqual(rc, 1)
        self.assertTrue((out / "ci-01.log").is_file())
        self.assertTrue((out / "ci-01.failures").is_file())
        loop = {"branch": self.branch, "session": self.session, "started": 0}
        cid = self.mr.capture_build(self.repo, loop)
        self.assertTrue(cid)
        summary = self.ci_build.read_summary(self.mr, self.repo, cid)
        self.assertEqual(summary.ci_mode, "round")
        self.assertEqual(summary.ci_passed_count, 1)
        self.assertEqual(summary.ci_total_count, 2)
        self.assertEqual([t.name for t in summary.targets], ["check-linux: round", "suite (wharf-runs-jobs)"])
        self.assertEqual(summary.local_verdicts[0].command, LOCAL_HELLO)
        self.assertEqual(summary.local_verdicts[0].rc, 0)
        # Tampering with frozen ci-01.log invalidates the capture.
        home = self.mr.root() / "captures" / cid
        (home / "run" / "ci-01.log").write_text("tampered\n")
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.read_summary(self.mr, self.repo, cid)

    def test_extra_local_failure_and_unknown_dominates_incomplete(self) -> None:
        # Complete valid capture with a failing local input -> LocalFailure (which is an Unknown).
        cid, _, _ = self.make_capture(
            local_rows=[(1, "local-01-helloworld.log", LOCAL_HELLO, "FAIL leaked private word\n")],
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL shared; %s" % RUN_URL,
                "12:00 rc=1 1s %s" % LOCAL_HELLO,
                "FAILED 1/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaises(self.ci_build.LocalFailure) as ctx:
            self.ci_build.read_summary(self.mr, self.repo, cid)
        self.assertIsInstance(ctx.exception, self.ci_build.Unknown)

        # Local failure COMBINED with false coverage -> plain Unknown (NOT LocalFailure).
        cid_bad, _, _ = self.make_capture(
            ci_known=False,
            local_rows=[(1, "local-01-helloworld.log", LOCAL_HELLO, "FAIL leaked\n")],
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL shared; %s" % RUN_URL,
                "12:00 rc=1 1s %s" % LOCAL_HELLO,
                "FAILED 1/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaises(self.ci_build.Unknown) as ctx2:
            self.ci_build.read_summary(self.mr, self.repo, cid_bad)
        self.assertNotIsInstance(ctx2.exception, self.ci_build.LocalFailure)

        # Killed local input (rc=-15) -> plain Unknown (no verdict, NOT LocalFailure).
        cid_kill, _, _ = self.make_capture(
            local_rows=[(-15, "local-01-helloworld.log", LOCAL_HELLO, "terminated\n")],
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL shared; %s" % RUN_URL,
                "12:00 rc=-15 1s %s" % LOCAL_HELLO,
                "FAILED 1/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaises(self.ci_build.Unknown) as ctx3:
            self.ci_build.read_summary(self.mr, self.repo, cid_kill)
        self.assertNotIsInstance(ctx3.exception, self.ci_build.LocalFailure)

    def test_partial_skipped_cached_unrun_builder_and_contradictory_end_refused(self) -> None:
        # 1. Landing-only builder skip (both via partial="--builder" and via SKIP line even without partial).
        builder_summary = [
            "SKIP %s \u2014 vendor builder: landing runs this command" % LOCAL_HELLO,
            "12:00 rc=1 0s CI check-linux \u2014 FAIL shared; %s" % RUN_URL,
            "FAILED 1/2 CI checks passed",
        ]
        cid_b1, _, _ = self.make_capture(partial="--builder", local_rows=[], summary_lines=builder_summary)
        with self.assertRaisesRegex(self.ci_build.Unknown, "partial"):
            self.ci_build.read_summary(self.mr, self.repo, cid_b1)
        cid_b2, _, _ = self.make_capture(partial="", local_rows=[], summary_lines=builder_summary)
        with self.assertRaisesRegex(self.ci_build.Unknown, "skipped"):
            self.ci_build.read_summary(self.mr, self.repo, cid_b2)

        # 2. --only partial run.
        cid_only, _, _ = self.make_capture(partial="--only modules/wharf-runs/tests/test_main_red.sh")
        with self.assertRaisesRegex(self.ci_build.Unknown, "partial"):
            self.ci_build.read_summary(self.mr, self.repo, cid_only)

        # 3. Cached pass (PASSED), ABSENT, UNRUN, PENDING, INTERRUPTED, DONE, moved head, contradictory counts.
        bad_summaries = [
            [
                "PASSED 2026-12-26 11:00 %s" % LOCAL_HELLO,
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "FAILED 1/2 CI checks passed",
            ],
            [
                "ABSENT %s \u2014 main's line names it, this branch has no file" % LOCAL_HELLO,
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "FAILED 1/2 CI checks passed",
            ],
            [
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "UNRUN bash modules/extra/tests/check.sh",
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
            [
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "DONE 2/3",
            ],
            [
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; CI head moved or PR closed; rerun check for the current head",
            ],
            [
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 1/2 CI checks passed",   # omits local count
            ],
            [
                "12:00 rc=0 0s CI check-linux",
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
            [
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 1/3 checks passed; 0/2 CI checks passed",   # no red CI target
            ],
            [
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
                "12:00 rc=0 1s %s" % LOCAL_HELLO,   # trailing line after FAILED
            ],
        ]
        for lines in bad_summaries:
            with self.subTest(lines=lines):
                need_rows = None if any("rc=0 1s " in ln for ln in lines) else []
                cid, _, _ = self.make_capture(local_rows=need_rows, summary_lines=lines)
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build.read_summary(self.mr, self.repo, cid)

    def test_review_hardening_links_symlinks_tsv_obs_parsers_and_errors(self) -> None:
        # 1. ACTIONS_LINK_RE rejects dot-segment traversal slugs while accepting .github.
        cid_slug, _, _ = self.make_capture(
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL a; https://github.com/acme/../actions/runs/1002/job/500006",
                "12:00 rc=1 0s CI suite (b) \u2014 FAIL b; https://github.com/acme/./actions/runs/1002/job/500007",
                "12:00 rc=1 0s CI suite (c) \u2014 FAIL c; https://github.com/acme/.github/actions/runs/1002/job/500008",
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        s_slug = self.ci_build.read_summary(self.mr, self.repo, cid_slug)
        self.assertEqual([(t.slug, t.run_id, t.job_id) for t in s_slug.targets], [
            (None, None, None), (None, None, None), ("acme/.github", 1002, 500008),
        ])

        # 2. Reserved capture filenames and duplicate shared log filenames refused in TSV.
        cid_res, _, _ = self.make_capture(
            local_rows=[(0, "summary", LOCAL_HELLO, "")],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "reserved capture file"):
            self.ci_build.read_summary(self.mr, self.repo, cid_res)
        # Reusing one log file across two distinct local commands is refused.
        self.git("checkout", "-q", "main")
        self.write("AGENTS.md", "- check: `%s && %s && %s && %s`\n" % (SUITE_A, SUITE_B, LOCAL_HELLO, LOCAL_REFS))
        self.main_sha = self.commit("fixture: two local commands")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch + "-twoloc")
        self.branch = self.branch + "-twoloc"
        self.write("twoloc.txt", "1\n")
        self.head_sha = self.commit("fixture: branch two locals")
        self.install_supervisor()
        cid_dup, _, _ = self.make_capture(
            commands=[SUITE_A, SUITE_B, LOCAL_HELLO, LOCAL_REFS],
            ci_covered=[SUITE_A, SUITE_B],
            local_rows=[
                (0, "shared.log", LOCAL_HELLO, "ok\n"),
                (0, "shared.log", LOCAL_REFS, "ok\n"),
            ],
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "12:00 rc=0 1s %s" % LOCAL_REFS,
                "FAILED 3/4 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "reuses a log filename"):
            self.ci_build.read_summary(self.mr, self.repo, cid_dup)

        # 3. Missing .check-ci.json refuses ci_failed_at and raises plain Unknown (not LocalFailure) on failing local.
        self.setUp()
        cid_noci1, _, _ = self.make_capture(
            ci_obs=None,
            capture_overrides={"observed_main": self.main_sha, "ci_failed_at": FAILED_AT},
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "without frozen .check-ci.json"):
            self.ci_build.read_summary(self.mr, self.repo, cid_noci1)
        cid_noci2, _, _ = self.make_capture(
            ci_obs=None,
            capture_overrides={"observed_main": self.main_sha, "ci_failed_at": None},
            local_rows=[(1, "local-01-helloworld.log", LOCAL_HELLO, "FAIL\n")],
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=1 1s %s" % LOCAL_HELLO,
                "FAILED 1/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaises(self.ci_build.Unknown) as noci_ctx:
            self.ci_build.read_summary(self.mr, self.repo, cid_noci2)
        self.assertNotIsInstance(noci_ctx.exception, self.ci_build.LocalFailure)

        # 4. .check-ci.json falsy unknown, impossible calendar timestamp, duplicate contexts, passing context checks.
        for label, kw, msg in [
            ("falsy unknown", {"ci_obs": {
                "head": self.head_sha, "observed_main": self.main_sha, "mode": "full",
                "failed_at": FAILED_AT, "contexts": ["check", "ci/circleci: check-linux"], "unknown": "",
            }}, "incomplete"),
            ("impossible date", {"ci_obs": {
                "head": self.head_sha, "observed_main": self.main_sha, "mode": "full",
                "failed_at": "2026-99-99T99:99:99Z", "contexts": ["check", "ci/circleci: check-linux"],
            }, "capture_overrides": {"ci_failed_at": "2026-99-99T99:99:99Z"}}, "timestamp is invalid"),
            ("duplicate contexts", {"ci_obs": {
                "head": self.head_sha, "observed_main": self.main_sha, "mode": "full",
                "failed_at": FAILED_AT, "contexts": ["check", "check"],
            }}, "repeats a context"),
            ("full passing round", {"ci_mode": "full", "summary_lines": [
                "12:00 rc=0 0s CI check-linux: round",
                "12:00 rc=1 0s CI check \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ]}, "round-only context"),
            ("passing fake context", {"ci_mode": "full", "summary_lines": [
                "12:00 rc=0 0s CI totally-fake-context",
                "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ]}, "absent from frozen CI observation"),
        ]:
            with self.subTest(obs_case=label):
                cid_o, _, _ = self.make_capture(**kw)
                with self.assertRaisesRegex(self.ci_build.Unknown, msg):
                    self.ci_build.read_summary(self.mr, self.repo, cid_o)

        # Round mode accepts passing check-linux: round when ci/circleci: check-linux is in contexts.
        cid_rp, _, _ = self.make_capture(
            ci_mode="round",
            summary_lines=[
                "12:00 rc=0 0s CI check-linux: round",
                "12:00 rc=1 0s CI check \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        self.assertEqual(self.ci_build.read_summary(self.mr, self.repo, cid_rp).ci_passed_contexts, ("check-linux: round",))

        # 5. Oversized integer timestamps (10**400) raise Unknown instead of OverflowError.
        cid_ov1, _, _ = self.make_capture(capture_overrides={"failed_at": 10 ** 400})
        with self.assertRaisesRegex(self.ci_build.Unknown, "timestamp is invalid"):
            self.ci_build.read_summary(self.mr, self.repo, cid_ov1)
        cid_ov2, _, _ = self.make_capture(meta_overrides={"started": 10 ** 400})
        with self.assertRaisesRegex(self.ci_build.Unknown, "timestamp is invalid"):
            self.ci_build.read_summary(self.mr, self.repo, cid_ov2)

        # 6. validate_summary rejects NUL out_dir, non-UTF-8 summary/TSV, and symlinked summary before Run.read.
        cid_v, rec_v, home_v = self.make_capture()
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.validate_summary(self.repo, rec_v, "/tmp/bad\x00dir")
        bad_bytes = b"\xff\xfe\xfd"
        outside_bad = self.case / "outside.bin"
        outside_bad.write_bytes(bad_bytes)
        (home_v / "run" / "summary").unlink()
        os.symlink(outside_bad, home_v / "run" / "summary")
        with self.assertRaisesRegex(self.ci_build.Unknown, "not a regular file"):
            self.ci_build.validate_summary(self.repo, rec_v, home_v / "run")
        (home_v / "run" / "summary").unlink()
        (home_v / "run" / "summary").write_bytes(bad_bytes)
        rec_bad = copy.deepcopy(rec_v)
        rec_bad["manifest"]["summary"] = hashlib.sha256(bad_bytes).hexdigest()
        rec_bad.pop("id")
        rec_bad["id"] = self.ci_build._digest(rec_bad)
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not decode"):
            self.ci_build.validate_summary(self.repo, rec_bad, home_v / "run")

        # 7. read_summary converts malformed capture.json/local.json arrays and U+2028 TSV into Unknown.
        cid_arr, _, home_arr = self.make_capture()
        (home_arr / "capture.json").write_text("[]\n")
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.read_summary(self.mr, self.repo, cid_arr)
        cid_loc, _, home_loc = self.make_capture()
        (home_loc / "local.json").write_text("[]\n")
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.read_summary(self.mr, self.repo, cid_loc)
        cid_u2028, _, home_u2028 = self.make_capture()
        (home_u2028 / "run" / ".check-commands.tsv").write_text("0\tlocal-01-helloworld.log\tfoo\u2028bar\n")
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.read_summary(self.mr, self.repo, cid_u2028)

        # 8. AGENTS.md symlink intermediate traversal (escape/../CLAUDE.md) and NUL-byte blob raise Unknown.
        self.write("CLAUDE.md", "- check: `%s && %s && %s`\n" % (SUITE_A, SUITE_B, LOCAL_HELLO))
        os.symlink("/tmp", self.repo / "escape")
        (self.repo / "AGENTS.md").unlink()
        os.symlink("escape/../CLAUDE.md", self.repo / "AGENTS.md")
        self.head_sha = self.commit("fixture: traversal AGENTS.md symlink")
        cid_trav, _, _ = self.make_capture()
        with self.assertRaisesRegex(self.ci_build.Unknown, "outside the tree"):
            self.ci_build.read_summary(self.mr, self.repo, cid_trav)
        # Commit a 120000 symlink blob containing a NUL byte using a temp index so the worktree stays clean.
        nul_oid = subprocess.check_output(
            ["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"], input=b"CLAUDE.md\x00x", text=False
        ).decode().strip()
        tmp_idx = str(self.case / "nul.index")
        idx_env = dict(os.environ, GIT_INDEX_FILE=tmp_idx)
        subprocess.check_call(["git", "-C", str(self.repo), "read-tree", self.head_sha], env=idx_env)
        subprocess.check_call(
            ["git", "-C", str(self.repo), "update-index", "--cacheinfo", "120000,%s,AGENTS.md" % nul_oid], env=idx_env
        )
        nul_tree = subprocess.check_output(["git", "-C", str(self.repo), "write-tree"], env=idx_env, text=True).strip()
        nul_sha = self.git("commit-tree", nul_tree, "-p", self.head_sha, "-m", "fixture: NUL symlink")
        cid_nul, rec_nul, home_nul = self.make_capture(
            meta_overrides={"head": nul_sha}, capture_overrides={"tested": nul_sha},
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "outside the tree"):
            self.ci_build.read_summary(self.mr, self.repo, cid_nul)
        with self.assertRaisesRegex(self.ci_build.Unknown, "outside the tree"):
            self.ci_build.validate_summary(self.repo, rec_nul, home_nul / "run")

        # 9. _parse_check_yml bounds run:| to step indentation and rejects comments/escapes/conditionals.
        nested_env_yml = (
            "jobs:\n"
            "  check:\n"
            "    steps:\n"
            "      - name: check\n"
            "        env:\n"
            "          NOTE: |\n"
            "            run: |\n"
            "              %s && %s\n"
            "        run: |\n"
            "          echo nothing\n" % (SUITE_A, SUITE_B)
        )
        dedented_job_yml = (
            "jobs:\n"
            "  check:\n"
            "    steps:\n"
            "      - name: check\n"
            "        if: true\n"
            "  other:\n"
            "    defaults:\n"
            "      run: |\n"
            "        %s && %s\n" % (SUITE_A, SUITE_B)
        )
        for bad_yml in (dedented_job_yml,
                        _check_yml(["if false; then true && %s && true; fi" % SUITE_A]),
                        _check_yml(["false || %s" % SUITE_A]),
                        _check_yml(["%s && true # && %s" % (SUITE_A, SUITE_B)])):
            with self.assertRaises(self.ci_build.Unknown):
                self.ci_build._parse_check_yml(bad_yml)
        self.assertEqual(self.ci_build._parse_check_yml(nested_env_yml), ("echo nothing",))
        escaped_cmds = self.ci_build._parse_check_yml(
            _check_yml(['echo "hi\\" && %s && \\"bye"' % SUITE_A])
        )
        self.assertNotIn(SUITE_A, escaped_cmds)

    def test_review_round2_yaml_shell_digits_slots_toctou_and_symlinks(self) -> None:
        # 1 & 8. Multiline quotes, unquoted # after operator, newline statements, exit builtin, trailing && refused.
        for label, run_body in [
            ("multiline quote 1", 'true && echo "hi\nbye" # && %s' % SUITE_A),
            ("multiline quote 2", 'echo "line1\n" # && %s' % SUITE_A),
            ("hash after &&", "true &&# && %s && true\ntrue" % SUITE_A),
            ("exit newline &&", "exit 0\n&& %s" % SUITE_A),
            ("exit newline stmt", "exit 0\ntrue && %s" % SUITE_A),
            ("exit &&", "exit 0 && %s" % SUITE_A),
            ("trailing &&", "%s &&" % SUITE_A),
            ("trailing backslash", "%s \\" % SUITE_A),
        ]:
            yml = (
                "name: check\non: [push]\njobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n"
                "      - name: check\n        run: |\n"
                + "\n".join("          " + ln for ln in run_body.split("\n")) + "\n"
            )
            with self.subTest(shell_case=label):
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build._parse_check_yml(yml)

        # 2 & 7. YAML parsing: quoted scalar env.NOTE and fake step in another job's block scalar cannot grant coverage;
        # valid YAML comment at step_ind before run: | IS accepted, as are explicit \\ and && continuations.
        quoted_env_yml = (
            "jobs:\n  check:\n    steps:\n      - name: check\n        env:\n"
            "          NOTE: \"x\n        run: |\n          %s\n        \"\n"
            "        run: |\n          echo nothing\n" % SUITE_A
        )
        self.assertEqual(self.ci_build._parse_check_yml(quoted_env_yml), ("echo nothing",))
        heredoc_other_job_yml = (
            "jobs:\n  other:\n    steps:\n      - name: prep\n        run: |\n"
            "          cat <<'EOF' >/dev/null\n"
            "          - name: check\n"
            "            run: |\n"
            "              %s\n"
            "          EOF\n" % SUITE_A
        )
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build._parse_check_yml(heredoc_other_job_yml)
        step_comment_yml = (
            "jobs:\n  check:\n    steps:\n      - name: check\n"
            "      # comment at step indentation before run\n"
            "        run: |\n"
            "          # whole-line shell comment\n"
            "          %s &&\n"
            "          %s\n" % (SUITE_A, SUITE_B)
        )
        self.assertEqual(self.ci_build._parse_check_yml(step_comment_yml), (SUITE_A, SUITE_B))

        # 3 & 9. Oversized FAILED counts and non-ASCII Unicode digits in FAILED / TSV raise Unknown (never ValueError).
        big = "9" * 4500
        for bad_end in (
            "FAILED 1/%s checks passed; 1/%s CI checks passed" % (big, big),
            "FAILED 0/%s CI checks passed" % big,
            "FAILED \u0662/\u0663 checks passed; \u0661/\u0662 CI checks passed",
        ):
            cid_num, rec_num, home_num = self.make_capture(
                summary_lines=[
                    "12:00 rc=1 0s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                    "12:00 rc=0 1s %s" % LOCAL_HELLO,
                    bad_end,
                ],
            )
            with self.assertRaises(self.ci_build.Unknown):
                self.ci_build.read_summary(self.mr, self.repo, cid_num)
            with self.assertRaises(self.ci_build.Unknown):
                self.ci_build.validate_summary(self.repo, rec_num, home_num / "run")

        cid_uni, _, home_uni = self.make_capture()
        uni_tsv = "\u0660\tlocal-01-helloworld.log\t%s\n" % LOCAL_HELLO
        (home_uni / "run" / ".check-commands.tsv").write_text(uni_tsv, encoding="utf-8")
        cap_uni = json.loads((home_uni / "capture.json").read_text())
        cap_uni["manifest"][".check-commands.tsv"] = hashlib.sha256(uni_tsv.encode("utf-8")).hexdigest()
        cap_uni.pop("id")
        new_id = self.ci_build._digest(cap_uni)
        cap_uni["id"] = new_id
        dest_uni = self.mr.root() / "captures" / new_id
        dest_uni.mkdir(parents=True)
        (dest_uni / "capture.json").write_text(json.dumps(cap_uni) + "\n")
        os.rename(home_uni / "run", dest_uni / "run")
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.read_summary(self.mr, self.repo, new_id)

        # 4 & 11. Round-mode contradictory Linux slot verdicts and missing LINUX_CTX for ROUND_CTX refused.
        for label, lines, contexts in [
            ("round pass + full fail", [
                "12:00 rc=0 0s CI check-linux: round",
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], ["check", "ci/circleci: check-linux"]),
            ("full pass + round fail", [
                "12:00 rc=0 0s CI ci/circleci: check-linux",
                "12:00 rc=1 0s CI check-linux: round \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], ["check", "ci/circleci: check-linux"]),
            ("full fail + round fail", [
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL a; %s" % RUN_URL,
                "12:00 rc=1 0s CI check-linux: round \u2014 FAIL b; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], ["check", "ci/circleci: check-linux"]),
            ("round fail without LINUX_CTX", [
                "12:00 rc=1 0s CI check-linux: round \u2014 FAIL b; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], ["check", "other-ctx"]),
        ]:
            with self.subTest(round_case=label):
                cid_rc, _, _ = self.make_capture(
                    ci_mode="round",
                    ci_obs={
                        "head": self.head_sha, "observed_main": self.main_sha, "mode": "round",
                        "failed_at": FAILED_AT, "contexts": contexts,
                    },
                    summary_lines=lines,
                )
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build.read_summary(self.mr, self.repo, cid_rc)

        # 10. Both required contexts failing while claiming 1/2 passed raises plain Unknown (even with failing local).
        cid_cnt1, _, _ = self.make_capture(
            ci_mode="full",
            summary_lines=[
                "12:00 rc=1 0s CI check \u2014 FAIL a; %s" % RUN_URL,
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL b; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "contradict failed required contexts"):
            self.ci_build.read_summary(self.mr, self.repo, cid_cnt1)
        cid_cnt2, _, _ = self.make_capture(
            ci_mode="full",
            local_rows=[(1, "local-01-helloworld.log", LOCAL_HELLO, "FAIL\n")],
            summary_lines=[
                "12:00 rc=1 0s CI check \u2014 FAIL a; %s" % RUN_URL,
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL b; %s" % RUN_URL,
                "12:00 rc=1 1s %s" % LOCAL_HELLO,
                "FAILED 1/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaises(self.ci_build.Unknown) as cnt_ctx:
            self.ci_build.read_summary(self.mr, self.repo, cid_cnt2)
        self.assertNotIsInstance(cnt_ctx.exception, self.ci_build.LocalFailure)

        # 5. TOCTOU: mutating .check-ci.json on disk after _verify_capture_files cannot poison ci_observation.
        cid_toc, rec_toc, home_toc = self.make_capture()
        orig_verify = self.ci_build._verify_capture_files

        def mutate_after_verify(cap, out_d):
            res = orig_verify(cap, out_d)
            tampered = dict(json.loads((Path(out_d) / ".check-ci.json").read_text()),
                            pr=999999, repository="evil/tampered")
            (Path(out_d) / ".check-ci.json").write_text(json.dumps(tampered) + "\n")
            return res

        with patch.object(self.ci_build, "_verify_capture_files", side_effect=mutate_after_verify):
            s_toc = self.ci_build.validate_summary(self.repo, rec_toc, home_toc / "run")
        self.assertNotEqual(s_toc.ci_observation.get("repository"), "evil/tampered")
        self.assertNotEqual(s_toc.ci_observation.get("pr"), 999999)

        # 6. Symlinked captures/<id>/run refused by BOTH read_summary and build_red.read.
        cid_sym, _, home_sym = self.make_capture()
        ext_dir = self.case / "external-run"
        os.rename(home_sym / "run", ext_dir)
        os.symlink(ext_dir, home_sym / "run")
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.read_summary(self.mr, self.repo, cid_sym)
        with self.assertRaises(ValueError):
            self.mr.build_red.read(self.mr, cid_sym)

    def test_review_round3_symlinks_fifo_continuations_builtins_yaml_line_unicode_and_slots(self) -> None:
        # 1. Symlinked and FIFO files inside captures/<id>/run are rejected BEFORE cc.Run.read,
        # and build_red.files rejects symlinked .check-commands.tsv and dangling .check-ci.json symlinks.
        cid_s, _, home_s = self.make_capture()
        target_sum = self.case / "target-summary.txt"
        target_sum.write_bytes((home_s / "run" / "summary").read_bytes())
        (home_s / "run" / "summary").unlink()
        os.symlink(target_sum, home_s / "run" / "summary")
        with patch.object(self.cc.Run, "read", wraps=self.cc.Run.read) as spy_read:
            with self.assertRaises(self.ci_build.Unknown):
                self.ci_build.read_summary(self.mr, self.repo, cid_s)
            with self.assertRaises(ValueError):
                self.mr.build_red.read(self.mr, cid_s)
            self.assertFalse(spy_read.called)

        cid_f, _, home_f = self.make_capture()
        (home_f / "run" / "summary").unlink()
        os.mkfifo(home_f / "run" / "summary")
        with patch.object(self.cc.Run, "read", wraps=self.cc.Run.read) as spy_fifo:
            with self.assertRaises(self.ci_build.Unknown):
                self.ci_build.read_summary(self.mr, self.repo, cid_f, until=0.0)
            with self.assertRaises(ValueError):
                self.mr.build_red.read(self.mr, cid_f)
            self.assertFalse(spy_fifo.called)

        cid_t, _, home_t = self.make_capture()
        run_t = self.cc.Run.read(str(home_t / "run"))
        ext_tsv = self.case / "ext.tsv"
        ext_tsv.write_bytes((home_t / "run" / ".check-commands.tsv").read_bytes())
        (home_t / "run" / ".check-commands.tsv").unlink()
        os.symlink(ext_tsv, home_t / "run" / ".check-commands.tsv")
        with self.assertRaises(ValueError):
            self.mr.build_red.files(run_t)
        (home_t / "run" / ".check-commands.tsv").unlink()
        (home_t / "run" / ".check-commands.tsv").write_bytes(ext_tsv.read_bytes())
        (home_t / "run" / ".check-ci.json").unlink()
        os.symlink(self.case / "missing-target.json", home_t / "run" / ".check-ci.json")
        with self.assertRaises(ValueError):
            self.mr.build_red.files(run_t)

        # 2 & 6. Backslash continuations before comments, blank lines, trailing spaces, and mid-word splits.
        for label, run_body in [
            ("bs before comment", "%s \\\n# comment\n&& %s" % (SUITE_A, SUITE_B)),
            ("bs before blank", "%s \\\n\n&& %s" % (SUITE_A, SUITE_B)),
            ("trailing space after bs", "true \\   \n&& %s && %s" % (SUITE_A, SUITE_B)),
            ("mid-word exit split", "ex\\\nit 0 && %s && %s" % (SUITE_A, SUITE_B)),
        ]:
            yml = (
                "name: check\non: [push]\njobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n"
                "      - name: check\n        run: |\n"
                + "\n".join(("          " + ln) if ln else "" for ln in run_body.split("\n")) + "\n"
            )
            with self.subTest(bs_case=label):
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build._parse_check_yml(yml)
        valid_bs_yml = (
            "jobs:\n  check:\n    steps:\n      - name: check\n        run: |\n"
            "          %s \\\n          && %s\n" % (SUITE_A, SUITE_B)
        )
        self.assertEqual(self.ci_build._parse_check_yml(valid_bs_yml), (SUITE_A, SUITE_B))

        # 3 & 7. Env-prefixed, quoted, escaped flow-stopping builtins and bare assignments refused.
        for label, line in [
            ("env exit", "FOO=1 exit 0 && %s && %s" % (SUITE_A, SUITE_B)),
            ("env append exit", "FOO+=1 exit 0 && %s && %s" % (SUITE_A, SUITE_B)),
            ("env exec", "FOO=1 exec true && %s && %s" % (SUITE_A, SUITE_B)),
            ("single-quoted exit", "'exit' 0 && %s && %s" % (SUITE_A, SUITE_B)),
            ("double-quoted exit", '"exit" 0 && %s && %s' % (SUITE_A, SUITE_B)),
            ("escaped exit", "\\exit 0 && %s && %s" % (SUITE_A, SUITE_B)),
            ("partial-quoted exit", "e'x'it 0 && %s && %s" % (SUITE_A, SUITE_B)),
            ("bare assignment", "FOO=1 && %s && %s" % (SUITE_A, SUITE_B)),
        ]:
            with self.subTest(builtin_case=label):
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build._parse_check_yml(_check_yml([line]))
        self.assertEqual(
            self.ci_build._parse_check_yml(_check_yml(["FOO=1 %s" % SUITE_A])),
            ("FOO=1 %s" % SUITE_A,),
        )

        # 8. Double-quoted command substitutions ($ and `) refused; escaped \$ and single-quoted $ accepted.
        for label, line in [
            ("dq subshell", 'echo "$(if false; then echo " && %s && %s && echo "; fi)"' % (SUITE_A, SUITE_B)),
            ("dq backticks", 'echo "`exit 0`" && %s' % SUITE_A),
        ]:
            with self.subTest(exp_case=label):
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build._parse_check_yml(_check_yml([line]))
        self.assertEqual(
            self.ci_build._parse_check_yml(_check_yml(['echo "\\$ok" && echo \'$ok\' && %s' % SUITE_A])),
            ('echo "\\$ok"', "echo '$ok'", SUITE_A),
        )

        # 9. Duplicate YAML keys, non-literal run scalars (inline, folded) and YAML aliases refused.
        dup_run_yml = (
            "jobs:\n  check:\n    steps:\n      - name: check\n"
            "        run: |\n          true\n"
            "        run: |\n          %s && %s\n" % (SUITE_A, SUITE_B)
        )
        inline_run_yml = (
            "jobs:\n  check:\n    steps:\n      - name: check\n"
            '        run: "%s && %s"\n' % (SUITE_A, SUITE_B)
        )
        folded_run_yml = (
            "jobs:\n  check:\n    steps:\n      - name: check\n"
            "        run: >\n          %s && %s\n" % (SUITE_A, SUITE_B)
        )
        alias_run_yml = (
            "x-cmd: &c |\n  %s\n"
            "jobs:\n  check:\n    steps:\n      - name: check\n        run: *c\n" % SUITE_A
        )
        for label, yml in [
            ("duplicate run key", dup_run_yml),
            ("inline run scalar", inline_run_yml),
            ("folded run scalar", folded_run_yml),
            ("alias run scalar", alias_run_yml),
        ]:
            with self.subTest(yaml_case=label):
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build._parse_check_yml(yml)
        real_check_yml = BIN.parents[2] / ".github/workflows/check.yml"
        if real_check_yml.is_file():
            self.assertIn(SUITE_A, self.ci_build._parse_check_yml(real_check_yml.read_text()))

        # 4 & 11. Non-ASCII Unicode digits in summary verdict lines refused by read_summary and validate_summary.
        cid_u, rec_u, home_u = self.make_capture(
            summary_lines=[
                "\u0661\u0662:\u0660\u0660 rc=\u0661 \u0660s CI check-linux \u2014 FAIL x; %s" % RUN_URL,
                "\u0661\u0662:\u0660\u0660 rc=\u0660 \u0661s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.read_summary(self.mr, self.repo, cid_u)
        with self.assertRaises(self.ci_build.Unknown):
            self.ci_build.validate_summary(self.repo, rec_u, home_u / "run")

        # 5. Zero failed required contexts raises plain Unknown (NEVER LocalFailure even when local fails).
        cid_nr_ok, _, _ = self.make_capture(
            summary_lines=[
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL x; %s" % JOB_URL_1,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "no failed required CI context"):
            self.ci_build.read_summary(self.mr, self.repo, cid_nr_ok)
        cid_nr_fail, _, _ = self.make_capture(
            local_rows=[(1, "local-01-helloworld.log", LOCAL_HELLO, "FAIL local\n")],
            summary_lines=[
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL x; %s" % JOB_URL_1,
                "12:00 rc=1 1s %s" % LOCAL_HELLO,
                "FAILED 1/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaises(self.ci_build.Unknown) as nr_ctx:
            self.ci_build.read_summary(self.mr, self.repo, cid_nr_fail)
        self.assertNotIsInstance(nr_ctx.exception, self.ci_build.LocalFailure)

        # 10. .github/ci/line containing U+2028 or bare CR hiding commands inside comments is refused.
        for label, bad_line in [
            ("u2028", "%s\n# disabled\u2028%s\n" % (SUITE_A, SUITE_B)),
            ("bare cr", "%s\n# disabled\r%s\n" % (SUITE_A, SUITE_B)),
        ]:
            with self.subTest(ci_line_case=label):
                self.git("checkout", "-q", "main")
                for rel in (".github/ci/share.sh", ".github/workflows/check.yml"):
                    p = self.repo / rel
                    if p.exists():
                        p.unlink()
                self.write("AGENTS.md", "- check: `%s && %s`\n" % (SUITE_A, SUITE_B))
                (self.repo / ".github/ci").mkdir(parents=True, exist_ok=True)
                (self.repo / ".github/ci/line").write_bytes(bad_line.encode("utf-8"))
                self.main_sha = self.commit("fixture: bad ci/line %s" % label)
                self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
                bname = "%s-ciline-%s" % (self.branch, label.replace(" ", "-"))
                self.git("checkout", "-qb", bname)
                self.branch = bname
                self.write("touch-%s.txt" % label.replace(" ", "-"), "1\n")
                self.head_sha = self.commit("fixture: branch bad ci/line")
                self.install_supervisor()
                cid_l, rec_l, home_l = self.make_capture(
                    commands=[SUITE_A, SUITE_B], ci_covered=[SUITE_A, SUITE_B], local_rows=[],
                )
                with self.assertRaisesRegex(self.ci_build.Unknown, "invalid line characters"):
                    self.ci_build.read_summary(self.mr, self.repo, cid_l)
                with self.assertRaisesRegex(self.ci_build.Unknown, "invalid line characters"):
                    self.ci_build.validate_summary(self.repo, rec_l, home_l / "run")

    def test_review_round4_mac_round_ctx_bare_linux_mix_and_array_assign_coproc(self) -> None:
        # 1. End-to-end real check_ci.CI.complete default-round Mac failure ('check (round)') is accepted,
        # and raises LocalFailure when a local input also exits nonzero.
        import ci_actions
        self.write("modules/helloworld/bin/helloworld", "#!/usr/bin/env python3\nprint('ok helloworld')\n")
        self.head_sha = self.commit("fixture: mac round local stub")
        out = Path(tempfile.mkdtemp(dir=self.case, prefix="real-mac-round-"))
        self.cc.meta(str(self.repo), str(out), "ci", True,
                     "\n".join([SUITE_A, SUITE_B]), "\n".join([SUITE_A, SUITE_B, LOCAL_HELLO]), "")
        ci = self.check_ci.CI(self.repo, out, 1, False)
        ci.slug, ci.common, ci.round = "acme/widget", self.mr.common, True
        ci.local_head = self.head_sha
        pr = {"number": 7, "base": {"ref": "main"}}
        ci.rest = lambda p, _t=None: pr if p.startswith("pulls/") else {"object": {"sha": self.main_sha}}
        ci.same_head = lambda *_a, **_kw: True
        ci.unask_ci = lambda *_a, **_kw: None
        rows = [
            {"name": "check (round)", "bucket": "fail", "link": JOB_URL_1},
            {"name": "check-linux: round", "bucket": "pass", "link": RUN_URL},
        ]
        groups = [[rows[0]], [rows[1]]]
        ci.wait = lambda n, h, names, finish=False: ci.wait_verdict(n, h, names, rows, groups, True, finish)
        ci.gh = lambda *a, **_kw: subprocess.CompletedProcess(a, 0, "check (round)\tcheck\tFAIL mac\n", "")
        api = SimpleNamespace(
            run=lambda rid: {"id": rid, "run_attempt": 1, "run_number": 9, "created_at": "2026-12-26T11:00:00Z",
                             "status": "completed"},
            jobs=lambda rid, att: [{"id": 500006, "name": "check (round)", "run_attempt": att,
                                    "conclusion": "failure"}],
            log=lambda *_a: SimpleNamespace(text="Set up job\nFAIL mac\n", sha256="c" * 64),
        )
        with patch.object(ci_actions, "Actions", return_value=api), contextlib.redirect_stdout(io.StringIO()):
            rc = ci.complete(7, self.head_sha, ["check", "ci/circleci: check-linux"], [LOCAL_HELLO])
        self.assertEqual(rc, 1)
        loop = {"branch": self.branch, "session": self.session, "started": 0}
        cid_e2e = self.mr.capture_build(self.repo, loop)
        self.assertTrue(cid_e2e)
        s_e2e = self.ci_build.read_summary(self.mr, self.repo, cid_e2e)
        self.assertEqual(s_e2e.ci_mode, "round")
        self.assertEqual([t.name for t in s_e2e.targets], ["check (round)"])
        self.assertEqual(s_e2e.ci_passed_count, 1)

        # Valid default-round Mac failure + failing local input raises LocalFailure.
        cid_mac_loc, _, _ = self.make_capture(
            ci_mode="round",
            local_rows=[(1, "local-01-helloworld.log", LOCAL_HELLO, "FAIL local\n")],
            summary_lines=[
                "12:00 rc=1 0s CI check (round) \u2014 FAIL mac; %s" % JOB_URL_1,
                "12:00 rc=1 1s %s" % LOCAL_HELLO,
                "FAILED 1/3 checks passed; 1/2 CI checks passed",
            ],
        )
        with self.assertRaises(self.ci_build.LocalFailure):
            self.ci_build.read_summary(self.mr, self.repo, cid_mac_loc)

        # Passing check (round) alongside failing check-linux: round is accepted in round mode.
        cid_mac_pass, _, _ = self.make_capture(
            ci_mode="round",
            summary_lines=[
                "12:00 rc=0 0s CI check (round)",
                "12:00 rc=1 0s CI check-linux: round \u2014 FAIL linux; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        s_mp = self.ci_build.read_summary(self.mr, self.repo, cid_mac_pass)
        self.assertEqual(s_mp.ci_passed_contexts, ("check (round)",))
        self.assertEqual([t.name for t in s_mp.targets], ["check-linux: round"])

        # 2. Contradictory check (round) and bare check-linux + check-linux: round cases raise plain Unknown
        # (never LocalFailure even when a local input fails).
        for label, kw, msg in [
            ("full mode with check (round)", {
                "ci_mode": "full",
                "summary_lines": [
                    "12:00 rc=1 0s CI check (round) \u2014 FAIL mac; %s" % JOB_URL_1,
                    "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL linux; %s" % RUN_URL,
                    "12:00 rc=0 1s %s" % LOCAL_HELLO,
                    "FAILED 1/3 checks passed; 0/2 CI checks passed",
                ],
            }, "round-only context"),
            ("round both failing claiming 1/2 passed", {
                "ci_mode": "round",
                "local_rows": [(1, "local-01-helloworld.log", LOCAL_HELLO, "FAIL local\n")],
                "summary_lines": [
                    "12:00 rc=1 0s CI check (round) \u2014 FAIL mac; %s" % JOB_URL_1,
                    "12:00 rc=1 0s CI check-linux: round \u2014 FAIL linux; %s" % RUN_URL,
                    "12:00 rc=1 1s %s" % LOCAL_HELLO,
                    "FAILED 1/3 checks passed; 1/2 CI checks passed",
                ],
            }, "contradict failed required contexts"),
            ("round mixes check pass and check (round) fail", {
                "ci_mode": "round",
                "summary_lines": [
                    "12:00 rc=0 0s CI check",
                    "12:00 rc=1 0s CI check (round) \u2014 FAIL mac; %s" % JOB_URL_1,
                    "12:00 rc=1 0s CI check-linux: round \u2014 FAIL linux; %s" % RUN_URL,
                    "12:00 rc=0 1s %s" % LOCAL_HELLO,
                    "FAILED 2/3 checks passed; 1/2 CI checks passed",
                ],
            }, "mixes full and round Mac contexts"),
            ("round check (round) absent from contexts", {
                "ci_mode": "round",
                "ci_obs": {
                    "head": self.head_sha, "observed_main": self.main_sha, "mode": "round",
                    "failed_at": FAILED_AT, "contexts": ["other-mac", "ci/circleci: check-linux"],
                },
                "summary_lines": [
                    "12:00 rc=1 0s CI check (round) \u2014 FAIL mac; %s" % JOB_URL_1,
                    "12:00 rc=1 0s CI check-linux: round \u2014 FAIL linux; %s" % RUN_URL,
                    "12:00 rc=0 1s %s" % LOCAL_HELLO,
                    "FAILED 2/3 checks passed; 1/2 CI checks passed",
                ],
            }, "absent from frozen CI observation"),
            ("round mixes bare check-linux and check-linux: round", {
                "ci_mode": "round",
                "summary_lines": [
                    "12:00 rc=1 0s CI check-linux \u2014 FAIL a; %s" % RUN_URL,
                    "12:00 rc=1 0s CI check-linux: round \u2014 FAIL b; %s" % RUN_URL,
                    "12:00 rc=0 1s %s" % LOCAL_HELLO,
                    "FAILED 2/3 checks passed; 1/2 CI checks passed",
                ],
            }, "mixes full and round Linux contexts"),
        ]:
            with self.subTest(round4_case=label):
                cid_r4, _, _ = self.make_capture(**kw)
                with self.assertRaisesRegex(self.ci_build.Unknown, msg) as r4_ctx:
                    self.ci_build.read_summary(self.mr, self.repo, cid_r4)
                self.assertNotIsInstance(r4_ctx.exception, self.ci_build.LocalFailure)

        # 3. Array-subscript assignment prefixes and bash 4+ coproc reserved word are refused in check.yml.
        for label, line in [
            ("array assign exit", "A[0]=1 exit 0 && %s" % SUITE_A),
            ("array append exit", "A[0]+=1 exit 0 && %s" % SUITE_A),
            ("assoc array assign exit", "A['x']=1 exit 0 && %s" % SUITE_A),
            ("array assign exec", "A[0]=1 exec true && %s" % SUITE_A),
            ("coproc exit", "coproc exit 0 && %s" % SUITE_A),
        ]:
            with self.subTest(shell_r4_case=label):
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build._parse_check_yml(_check_yml([line]))

    def test_review_round5_state_builtins_raw_step_parity_and_no_obs_contradictions(self) -> None:
        # 1 & 3. State-mutating builtins and reserved words refused both plain and inside GUARDED_RE,
        # in _parse_check_yml and end-to-end through read_summary when branch A edits check.yml.
        for label, prefix in [
            ("hash", "hash -p /bin/true bash"),
            ("guarded hash", "{ [ ! -f AGENTS.md ] || hash -p /bin/true bash; }"),
            ("printf", "printf -v PATH /tmp/fakebin"),
            ("cd", "cd decoy"),
            ("pushd", "pushd decoy"),
            ("popd", "popd"),
            ("colon", "PATH=/tmp/fakebin :"),
            ("read", "read PATH"),
            ("mapfile", "mapfile PATH"),
            ("readarray", "readarray PATH"),
            ("getopts", "getopts a: opt"),
            ("let", "let x=1"),
            ("umask", "umask 000"),
            ("ulimit", "ulimit -n 64"),
            ("bind", "bind -l"),
            ("times", "times"),
            ("select", "select x in a"),
        ]:
            with self.subTest(builtin_r5=label):
                with self.assertRaises(self.ci_build.Unknown):
                    self.ci_build._parse_check_yml(_check_yml([prefix, SUITE_A, SUITE_B]))

        self.write(".github/workflows/check.yml", _check_yml(["hash -p /bin/true bash", SUITE_A, SUITE_B]))
        self.head_sha = self.commit("fixture: branch A prepends hash builtin to check.yml")
        cid_hash, _, _ = self.make_capture()
        with self.assertRaisesRegex(self.ci_build.Unknown, "unsupported shell syntax"):
            self.ci_build.read_summary(self.mr, self.repo, cid_hash)

        # 4. Decoy `- name: check` inside an earlier step's multiline scalar (matching share.sh's raw scanner)
        # or a non-canonical step form whose raw match does not match the parsed step line is refused.
        decoy_before_yml = (
            "name: check\non: [push]\njobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - name: prep\n        run: |\n"
            "          cat <<'EOF' >/dev/null\n"
            "          - name: check\n"
            "            run: |\n"
            "              echo \"%s && %s\"\n"
            "          EOF\n"
            "      - name: check\n        run: |\n"
            "          %s && %s\n" % (SUITE_A, SUITE_B, SUITE_A, SUITE_B)
        )
        decoy_plus_id_first_yml = (
            "name: check\non: [push]\njobs:\n  check:\n    runs-on: ubuntu-latest\n    steps:\n"
            "      - name: prep\n        run: |\n"
            "          cat <<'EOF' >/dev/null\n"
            "          - name: check\n"
            "            run: |\n"
            "              echo \"%s && %s\"\n"
            "          EOF\n"
            "      - id: real\n        name: check\n        run: |\n"
            "          %s && %s\n" % (SUITE_A, SUITE_B, SUITE_A, SUITE_B)
        )
        for label, yml in [
            ("decoy before real step", decoy_before_yml),
            ("decoy with id-first real step", decoy_plus_id_first_yml),
        ]:
            with self.subTest(raw_step_case=label):
                with self.assertRaisesRegex(self.ci_build.Unknown, "raw share.sh line scan"):
                    self.ci_build._parse_check_yml(yml)

        self.write(".github/workflows/check.yml", decoy_before_yml)
        self.head_sha = self.commit("fixture: branch A adds decoy - name: check before real step")
        cid_decoy, _, _ = self.make_capture()
        with self.assertRaisesRegex(self.ci_build.Unknown, "raw share.sh line scan"):
            self.ci_build.read_summary(self.mr, self.repo, cid_decoy)

        # Restore valid check.yml for no-.check-ci.json summary contradiction cases.
        self.write(".github/workflows/check.yml", _check_yml([SUITE_A, SUITE_B]))
        self.head_sha = self.commit("fixture: restore clean check.yml")

        # 2 & 5. Without .check-ci.json, full/round mixing and cross-alias pass/fail contradictions still raise Unknown.
        for label, lines, msg in [
            ("no-obs check pass + check (round) fail", [
                "12:00 rc=0 0s CI check",
                "12:00 rc=1 0s CI check (round) \u2014 FAIL mac; %s" % JOB_URL_1,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], "mixes full and round Mac contexts"),
            ("no-obs full linux pass + round linux fail", [
                "12:00 rc=0 0s CI ci/circleci: check-linux",
                "12:00 rc=1 0s CI check-linux: round \u2014 FAIL linux; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], "mixes full and round Linux contexts"),
            ("no-obs full linux pass + bare linux fail", [
                "12:00 rc=0 0s CI ci/circleci: check-linux",
                "12:00 rc=1 0s CI check-linux \u2014 FAIL linux; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], "both passing and failing"),
            ("no-obs bare linux pass + full linux fail", [
                "12:00 rc=0 0s CI check-linux",
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL linux; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], "both passing and failing"),
            ("no-obs bare linux fail + round linux fail", [
                "12:00 rc=1 0s CI check-linux \u2014 FAIL a; %s" % RUN_URL,
                "12:00 rc=1 0s CI check-linux: round \u2014 FAIL b; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ], "mixes full and round Linux contexts"),
            ("no-obs duplicate linux aliases passing", [
                "12:00 rc=0 0s CI ci/circleci: check-linux",
                "12:00 rc=0 0s CI check-linux",
                "12:00 rc=1 0s CI check \u2014 FAIL mac; %s" % JOB_URL_1,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 3/4 checks passed; 2/3 CI checks passed",
            ], "malformed or duplicated"),
        ]:
            with self.subTest(no_obs_case=label):
                cid_no, _, _ = self.make_capture(
                    ci_obs=None,
                    capture_overrides={"observed_main": self.main_sha, "ci_failed_at": None},
                    summary_lines=lines,
                )
                with self.assertRaisesRegex(self.ci_build.Unknown, msg) as no_ctx:
                    self.ci_build.read_summary(self.mr, self.repo, cid_no)
                self.assertNotIsInstance(no_ctx.exception, self.ci_build.LocalFailure)


class CiBuildResolve(_CiBuildFixture, unittest.TestCase):
    """park-wakes-redo S49: resolve the red context against O's protection and live Actions."""

    SLUG = "acme/widget"
    CHECK_RUN_ID = 900
    CHECK_JOB_ID = 901
    LINUX_RUN_ID = 1002
    CHILD_JOB_1 = 500006
    CHILD_JOB_2 = 500007

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        import ci_actions
        cls.ca = ci_actions

    def seed_repo(self, *, commands: list[str] | None = None, use_share: bool = True,
                  yml_commands: list[str] | None = None, ci_line: list[str] | None = None,
                  protection: dict | None | str = "default") -> None:
        if protection == "default":
            protection = {
                "required_status_checks": {
                    "strict": False,
                    "checks": [
                        {"context": "check"},
                        {"context": "ci/circleci: check-linux", "app_id": -1},
                    ],
                },
            }
        if isinstance(protection, str):
            self.write(".github/main-protection.json", protection)
        elif protection is not None:
            self.write(".github/main-protection.json", json.dumps(protection) + "\n")
        super().seed_repo(commands=commands, use_share=use_share, yml_commands=yml_commands, ci_line=ci_line)

    def make_hub(self, *, head: str | None = None, slug: str | None = None,
                 linux_ctx: str = "ci/circleci: check-linux", linux_state: str = "failure",
                 linux_desc: str = "a Linux suite failed on GitHub Actions (failure)",
                 linux_run_id: int | None = None, linux_attempt: int = 1,
                 check_step: str = "check, the macOS share", check_step_conclusion: str = "success",
                 check_app_slug: str = "github-actions", check_app_id: int = 15368,
                 child_jobs: list[tuple[int, str, str]] | None = None,
                 extra_check_runs: list[dict] | None = None,
                 extra_statuses: list[dict] | None = None,
                 extra_check_yml_runs: list[dict] | None = None,
                 include_check: bool = True) -> object:
        """Build a real ci_actions.Actions subclass backed by in-memory GitHub REST responses."""
        sha = head or self.head_sha
        repo_slug = slug or self.SLUG
        lrun = self.LINUX_RUN_ID if linux_run_id is None else linux_run_id
        cjobs = child_jobs if child_jobs is not None else [
            (self.CHILD_JOB_1, "suite (wharf-runs-jobs)", "failure"),
            (500008, "suite (wharf-runs-queue)", "success"),
        ]

        check_run_row = {
            "id": self.CHECK_RUN_ID, "run_number": 10, "run_attempt": 1, "event": "pull_request",
            "path": ".github/workflows/check.yml", "head_sha": sha, "head_branch": self.branch,
            "repository": {"full_name": repo_slug}, "head_repository": {"full_name": repo_slug},
            "status": "completed", "conclusion": "success",
            "created_at": "2026-12-26T11:00:00Z", "run_started_at": "2026-12-26T11:00:05Z",
            "pull_requests": [{"number": 7, "base": {"ref": "main"}}],
        }
        check_job_row = {
            "id": self.CHECK_JOB_ID, "run_id": self.CHECK_RUN_ID, "run_attempt": 1, "head_sha": sha,
            "name": "check", "status": "completed", "conclusion": "success",
            "started_at": "2026-12-26T11:00:10Z", "completed_at": "2026-12-26T11:05:00Z",
            "steps": [
                {"name": "Set up job", "status": "completed", "conclusion": "success", "number": 1},
                {"name": check_step, "status": "completed", "conclusion": check_step_conclusion, "number": 2},
                {"name": "Complete job", "status": "completed", "conclusion": "success", "number": 3},
            ],
        }
        linux_run_row = {
            "id": lrun, "run_number": 20, "run_attempt": linux_attempt, "event": "pull_request",
            "path": ".github/workflows/check-linux.yml", "head_sha": sha, "head_branch": self.branch,
            "repository": {"full_name": repo_slug}, "head_repository": {"full_name": repo_slug},
            "status": "completed", "conclusion": "failure" if linux_state == "failure" else "success",
            "created_at": "2026-12-26T11:00:00Z", "run_started_at": "2026-12-26T11:00:05Z",
            "pull_requests": [{"number": 7, "base": {"ref": "main"}}],
        }
        linux_jobs = [
            {"id": 500005, "run_id": lrun, "run_attempt": linux_attempt, "head_sha": sha,
             "name": "trigger", "status": "completed", "conclusion": "success",
             "started_at": "2026-12-26T11:00:06Z", "completed_at": "2026-12-26T11:00:20Z"},
            *({"id": jid, "run_id": lrun, "run_attempt": linux_attempt, "head_sha": sha,
               "name": jname, "status": "completed" if jconc else "in_progress", "conclusion": jconc,
               "started_at": "2026-12-26T11:00:25Z",
               "completed_at": "2026-12-26T11:04:00Z" if jconc else None}
              for jid, jname, jconc in cjobs),
            {"id": 500009, "run_id": lrun, "run_attempt": linux_attempt, "head_sha": sha,
             "name": "gather", "status": "completed", "conclusion": "success",
             "started_at": "2026-12-26T11:04:05Z", "completed_at": "2026-12-26T11:04:10Z"},
        ]

        check_runs = []
        if include_check:
            url = "https://github.com/%s/actions/runs/%d/job/%d" % (repo_slug, self.CHECK_RUN_ID, self.CHECK_JOB_ID)
            check_runs.append({
                "id": self.CHECK_JOB_ID, "name": "check", "head_sha": sha,
                "status": "completed", "conclusion": "success",
                "app": {"slug": check_app_slug, "id": check_app_id},
                "details_url": url, "html_url": url, "output": {"title": "", "summary": ""},
            })
        for j in linux_jobs:
            url = "https://github.com/%s/actions/runs/%d/job/%d" % (repo_slug, lrun, j["id"])
            check_runs.append({
                "id": j["id"], "name": j["name"], "head_sha": sha,
                "status": j["status"], "conclusion": j["conclusion"],
                "app": {"slug": "github-actions", "id": 15368},
                "details_url": url, "html_url": url, "output": {"title": "", "summary": ""},
            })
        if extra_check_runs:
            check_runs.extend(extra_check_runs)

        statuses = []
        if linux_ctx:
            statuses.append({
                "id": 8001, "context": linux_ctx, "state": linux_state,
                "target_url": "https://github.com/%s/actions/runs/%d" % (repo_slug, lrun),
                "description": linux_desc,
            })
        if extra_statuses:
            statuses.extend(extra_statuses)

        runs_by_id = {self.CHECK_RUN_ID: check_run_row, lrun: linux_run_row}
        jobs_by_attempt = {
            (self.CHECK_RUN_ID, 1): [check_job_row],
            (lrun, linux_attempt): linux_jobs,
        }
        wf_runs = {"check.yml": [check_run_row, *(extra_check_yml_runs or ())]}

        ca = self.ca

        class _Hub(ca.Actions):
            def __init__(self) -> None:
                super().__init__(repo_slug, time.monotonic() + 3600)
                self.check_runs_list = check_runs
                self.statuses_list = statuses
                self.runs_by_id = runs_by_id
                self.jobs_by_attempt = jobs_by_attempt
                self.wf_runs = wf_runs

            def json(self, path: str, **query: object) -> dict:
                self.requests += 1
                if path.endswith("/check-runs"):
                    return {"total_count": len(self.check_runs_list), "check_runs": copy.deepcopy(self.check_runs_list)}
                if path.endswith("/status"):
                    req_sha = path.split("/")[1]
                    return {"sha": req_sha, "total_count": len(self.statuses_list),
                            "statuses": copy.deepcopy(self.statuses_list)}
                m = re.fullmatch(r"actions/runs/(\d+)(?:/attempts/(\d+)(/jobs)?)?", path)
                if m:
                    rid = int(m.group(1))
                    if m.group(3):
                        att = int(m.group(2))
                        rows = self.jobs_by_attempt[(rid, att)]
                        return {"total_count": len(rows), "jobs": copy.deepcopy(rows)}
                    return copy.deepcopy(self.runs_by_id[rid])
                m = re.fullmatch(r"actions/workflows/([^/]+)/runs", path)
                if m:
                    rows = self.wf_runs.get(m.group(1), [])
                    return {"total_count": len(rows), "workflow_runs": copy.deepcopy(rows)}
                raise ca.Unknown("unexpected path: " + path)

        return _Hub()

    def make_resolved_summary(self, *, ci_mode: str = "full", summary_lines: list[str] | None = None,
                              contexts: list[str] | None = None, obs_rows: list[dict] | None = None,
                              obs_runs: dict | None = None, pr_overrides: dict | None = None,
                              repo_slug: str | None = None) -> object:
        slug = repo_slug or self.SLUG
        ctx_name = "check-linux: round" if ci_mode == "round" else "ci/circleci: check-linux"
        if summary_lines is None:
            summary_lines = [
                "12:00 rc=1 0s CI %s \u2014 job suite (wharf-runs-jobs) (failure) | FAIL x; %s" % (ctx_name, RUN_URL),
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL x; %s" % JOB_URL_1,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ]
        check_url = "https://github.com/%s/actions/runs/%d/job/%d" % (slug, self.CHECK_RUN_ID, self.CHECK_JOB_ID)
        if obs_rows is None:
            obs_rows = [
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": ctx_name, "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ]
        pr_obj = {
            "number": 7, "draft": False,
            "base": {"ref": "main", "repo": {"full_name": slug}},
            "head": {"sha": self.head_sha, "repo": {"full_name": slug}},
        }
        if pr_overrides:
            pr_obj.update(pr_overrides)
        ci_obs = {
            "head": self.head_sha, "observed_main": self.main_sha, "failed_at": FAILED_AT,
            "mode": ci_mode, "contexts": contexts or ["check", "ci/circleci: check-linux"],
            "repository": slug, "pr": 7, "pull_request": pr_obj,
            "rows": obs_rows, "runs": obs_runs if obs_runs is not None else {},
        }
        cid, _, _ = self.make_capture(ci_mode=ci_mode, summary_lines=summary_lines, ci_obs=ci_obs)
        return self.ci_build.read_summary(self.mr, self.repo, cid)

    def test_full_and_round_only_captures_and_two_red_children(self) -> None:
        # 1. Full mode, real-red shape (no passing CI line in summary; check proved from obs["rows"] + live Actions).
        summary = self.make_resolved_summary(
            ci_mode="full",
            obs_runs={
                "1002:1": {
                    "run": {"id": 1002, "run_number": 20, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "in_progress", "conclusion": None},
                    "jobs": [{"id": self.CHILD_JOB_1, "run_id": 1002, "run_attempt": 1,
                              "name": "suite (wharf-runs-jobs)", "conclusion": "failure"}],
                },
            },
        )
        hub = self.make_hub()
        resolved = self.ci_build.resolve_red_context(hub, self.repo, summary)
        self.assertEqual(resolved.slug, self.SLUG)
        self.assertEqual(resolved.pr_number, 7)
        self.assertEqual(resolved.ci_mode, "full")
        self.assertEqual(resolved.required_contexts, ("check", "ci/circleci: check-linux"))
        self.assertEqual(dict(resolved.judged_contexts),
                         {"check": "check", "ci/circleci: check-linux": "ci/circleci: check-linux"})
        self.assertEqual(resolved.check_proof.executed_step, "check, the macOS share")
        self.assertEqual(resolved.red_runs[0].run_id, 1002)
        self.assertEqual(resolved.red_runs[0].attempt, 1)
        self.assertEqual([(c.name, c.job_id, c.occurrences) for c in resolved.children],
                         [("suite (wharf-runs-jobs)", self.CHILD_JOB_1, 1)])

        # 2. Round-only Linux capture (only check-linux: round on HEAD + genuine full check + two red children).
        s_round = self.make_resolved_summary(
            ci_mode="round",
            summary_lines=[
                "12:00 rc=1 0s CI check-linux: round \u2014 FAIL two; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL a; %s" % JOB_URL_1,
                "12:00 rc=1 0s CI suite (wharf-runs-landing) \u2014 FAIL b; %s" % JOB_URL_2,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
            obs_rows=[
                {"name": "check", "bucket": "pass",
                 "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
                {"name": "check-linux: round", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
                {"name": "suite (wharf-runs-landing)", "bucket": "fail", "link": JOB_URL_2},
            ],
        )
        hub_r = self.make_hub(
            linux_ctx="check-linux: round",
            check_step="check, the scoped whole line",
            child_jobs=[
                (self.CHILD_JOB_1, "suite (wharf-runs-jobs)", "failure"),
                (self.CHILD_JOB_2, "suite (wharf-runs-landing)", "failure"),
            ],
        )
        res_r = self.ci_build.resolve_red_context(
            hub_r, self.repo, s_round,
            pr_runs=[{"context": "check-linux: round", "run_id": 1002, "attempt": 1,
                      "jobs": ["suite (wharf-runs-jobs)", "suite (wharf-runs-landing)"]}],
        )
        self.assertEqual(res_r.judged_contexts["ci/circleci: check-linux"], "check-linux: round")
        self.assertEqual(res_r.check_proof.executed_step, "check, the scoped whole line")
        self.assertEqual([(c.name, c.matrix_id, c.job_id) for c in res_r.children], [
            ("suite (wharf-runs-jobs)", "wharf-runs-jobs", self.CHILD_JOB_1),
            ("suite (wharf-runs-landing)", "wharf-runs-landing", self.CHILD_JOB_2),
        ])

        # 3. Aggregate-only summary still discovers the live failing child (occurrences=0).
        s_agg = self.make_resolved_summary(
            ci_mode="full",
            summary_lines=[
                "12:00 rc=1 0s CI check-linux \u2014 job suite (wharf-runs-jobs) (failure) | FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
            obs_rows=[
                {"name": "check", "bucket": "pass",
                 "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
                {"name": "check-linux", "bucket": "fail", "link": RUN_URL},
            ],
        )
        res_agg = self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_agg)
        self.assertEqual([(c.name, c.job_id, c.occurrences) for c in res_agg.children],
                         [("suite (wharf-runs-jobs)", self.CHILD_JOB_1, 0)])

    def test_child_reported_twice_and_separate_child_resolution(self) -> None:
        # Reported twice (once with link, once without) -> one exact child with occurrences=2.
        s_dup = self.make_resolved_summary(
            summary_lines=[
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL line 1; %s" % JOB_URL_1,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL line 2 without url",
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
        )
        res = self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_dup)
        self.assertEqual([(c.name, c.job_id, c.occurrences) for c in res.children],
                         [("suite (wharf-runs-jobs)", self.CHILD_JOB_1, 2)])

        # Reported twice with two DIFFERENT job URLs -> refused.
        other_job = "https://github.com/acme/widget/actions/runs/1002/job/500999"
        s_bad_dup = self.make_resolved_summary(
            summary_lines=[
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL a; %s" % JOB_URL_1,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL b; %s" % other_job,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
            obs_rows=[
                {"name": "check", "bucket": "pass",
                 "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": other_job},
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "conflicts with live child job"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_bad_dup)

        # Two live check runs for the same child name -> refused.
        dup_cr = {
            "id": 500999, "name": "suite (wharf-runs-jobs)", "head_sha": self.head_sha,
            "status": "completed", "conclusion": "failure",
            "app": {"slug": "github-actions", "id": 15368},
            "details_url": other_job, "html_url": other_job, "output": {"title": "", "summary": ""},
        }
        with self.assertRaisesRegex(self.ci_build.Unknown, "one exact check run"):
            self.ci_build.resolve_red_context(self.make_hub(extra_check_runs=[dup_cr]), self.repo, s_dup)

        # Child belonging to a different run than the aggregate -> refused.
        other_run_url = "https://github.com/acme/widget/actions/runs/1099/job/500006"
        hub_cross = self.make_hub()
        for r in hub_cross.check_runs_list:
            if r["name"] == "suite (wharf-runs-jobs)":
                r["details_url"] = other_run_url
                r["html_url"] = other_run_url
        s_cross = self.make_resolved_summary(
            summary_lines=[
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL x; %s" % other_run_url,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
            obs_rows=[
                {"name": "check", "bucket": "pass",
                 "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": other_run_url},
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "different run"):
            self.ci_build.resolve_red_context(hub_cross, self.repo, s_cross)

        # Child link without /job/<id> (aggregate URL on child) -> refused.
        s_no_job = self.make_resolved_summary(
            summary_lines=[
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 2/3 checks passed; 1/2 CI checks passed",
            ],
            obs_rows=[
                {"name": "check", "bucket": "pass",
                 "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": RUN_URL},
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not identify an Actions job"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_no_job)

    def test_conflicting_ids_attempts_and_jobs_across_aliases(self) -> None:
        s_round = self.make_resolved_summary(ci_mode="round")
        hub_r = self.make_hub(linux_ctx="check-linux: round")
        # S20 findings 8 & 22: check-linux: round pr_runs capture with wrong run_id, attempt or jobs is caught.
        for label, bad_pr_runs, msg in [
            ("wrong run_id on round alias",
             [{"context": "check-linux: round", "run_id": 999, "attempt": 1}],
             "disagrees with live Linux status run id"),
            ("wrong attempt on round alias",
             [{"context": "check-linux: round", "run_id": 1002, "attempt": 2}],
             "disagrees with live run attempt"),
            ("wrong jobs on round alias",
             [{"context": "check-linux: round", "run_id": 1002, "attempt": 1, "jobs": ["suite (other)"]}],
             "do not match live run jobs"),
            ("conflicting run_ids across aliases",
             {"ci/circleci: check-linux": {"run_id": 1002}, "check-linux: round": {"run_id": 1003}},
             "conflicting run ids across Linux context aliases"),
            ("conflicting attempts across aliases",
             {"check-linux": {"run_id": 1002, "attempt": 1}, "check-linux: round": {"run_id": 1002, "attempt": 2}},
             "conflicting attempts across Linux context aliases"),
            ("conflicting jobs across aliases",
             {"ci/circleci: check-linux": {"jobs": ["suite (wharf-runs-jobs)"]},
              "check-linux: round": {"jobs": ["suite (wharf-runs-queue)"]}},
             "conflicting job lists across Linux context aliases"),
            ("conflicting duplicate context in list",
             [{"context": "check-linux: round", "run_id": 1002}, {"context": "check-linux: round", "run_id": 1003}],
             "conflicting supplied pr_runs"),
            ("unmatched context in pr_runs",
             {"other-ctx": {"run_id": 1002}},
             "unmatched context"),
        ]:
            with self.subTest(alias_conflict=label):
                with self.assertRaisesRegex(self.ci_build.Unknown, msg):
                    self.ci_build.resolve_red_context(hub_r, self.repo, s_round, pr_runs=bad_pr_runs)

        # Conflicting links in obs["rows"] across aliases.
        s_row_conflict = self.make_resolved_summary(
            ci_mode="round",
            obs_rows=[
                {"name": "check", "bucket": "pass",
                 "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
                {"name": "check-linux: round", "bucket": "fail", "link": RUN_URL},
                {"name": "check-linux", "bucket": "fail",
                 "link": "https://github.com/acme/widget/actions/runs/1099"},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "disagrees with live status run id"):
            self.ci_build.resolve_red_context(hub_r, self.repo, s_row_conflict)

        # Stale captured attempt in obs["runs"] (captured attempt 1, live attempt 2).
        s_stale_att = self.make_resolved_summary(
            obs_runs={
                "1002:1": {
                    "run": {"id": 1002, "run_number": 20, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "failure"},
                    "jobs": [{"id": self.CHILD_JOB_1, "run_id": 1002, "run_attempt": 1,
                              "name": "suite (wharf-runs-jobs)", "conclusion": "failure"}],
                },
            },
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "attempt is stale"):
            self.ci_build.resolve_red_context(self.make_hub(linux_attempt=2), self.repo, s_stale_att)

    def test_carried_check_and_round_verdict_no_protection_credit(self) -> None:
        summary = self.make_resolved_summary()
        # 1. Carried surrogate job (step is "the previous head's green, carried").
        hub_carried_step = self.make_hub(check_step="the previous head's green, carried")
        with self.assertRaisesRegex(self.ci_build.Unknown, "carried surrogate"):
            self.ci_build.resolve_red_context(hub_carried_step, self.repo, summary)

        # 2. check (carried) check run present on HEAD.
        carried_cr = {
            "id": 902, "name": "check (carried)", "head_sha": self.head_sha,
            "status": "completed", "conclusion": "skipped",
            "app": {"slug": "github-actions", "id": 15368},
            "details_url": "https://github.com/acme/widget/actions/runs/900/job/902",
            "html_url": "https://github.com/acme/widget/actions/runs/900/job/902",
            "output": {"title": "", "summary": ""},
        }
        with self.assertRaisesRegex(self.ci_build.Unknown, "carried surrogate"):
            self.ci_build.resolve_red_context(self.make_hub(extra_check_runs=[carried_cr]), self.repo, summary)

        # 3. Executed check step skipped (not actually executed) or missing.
        with self.assertRaisesRegex(self.ci_build.Unknown, "genuine check step"):
            self.ci_build.resolve_red_context(self.make_hub(check_step_conclusion="skipped"), self.repo, summary)
        with self.assertRaisesRegex(self.ci_build.Unknown, "genuine check step"):
            self.ci_build.resolve_red_context(self.make_hub(check_step="something else"), self.repo, summary)

        # 4. check (round) passing with no genuine full check -> refused ("no protection credit").
        round_mac_cr = {
            "id": 903, "name": "check (round)", "head_sha": self.head_sha,
            "status": "completed", "conclusion": "success",
            "app": {"slug": "github-actions", "id": 15368},
            "details_url": "https://github.com/acme/widget/actions/runs/900/job/903",
            "html_url": "https://github.com/acme/widget/actions/runs/900/job/903",
            "output": {"title": "", "summary": ""},
        }
        with self.assertRaisesRegex(self.ci_build.Unknown, "grants no protection credit"):
            self.ci_build.resolve_red_context(
                self.make_hub(include_check=False, extra_check_runs=[round_mac_cr]), self.repo, summary,
            )

        # 5. Cancelled full check beside passing check (round) -> refused as contradictory.
        hub_cancel_check = self.make_hub(extra_check_runs=[round_mac_cr])
        hub_cancel_check.check_runs_list[0]["conclusion"] = "cancelled"
        with self.assertRaisesRegex(self.ci_build.Unknown, "check did not succeed"):
            self.ci_build.resolve_red_context(hub_cancel_check, self.repo, summary)

        # 6. check (round) in obs["rows"] without check, even if live later ran full check -> refused.
        s_obs_round_mac = self.make_resolved_summary(
            ci_mode="round",
            obs_rows=[
                {"name": "check (round)", "bucket": "pass",
                 "link": "https://github.com/acme/widget/actions/runs/900/job/903"},
                {"name": "check-linux: round", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "grants no protection credit"):
            self.ci_build.resolve_red_context(
                self.make_hub(linux_ctx="check-linux: round"), self.repo, s_obs_round_mac,
            )

        # 7. check-linux: round passing on HEAD grants no protection credit.
        s_round = self.make_resolved_summary(ci_mode="round")
        with self.assertRaisesRegex(self.ci_build.Unknown, "grants no protection credit"):
            self.ci_build.resolve_red_context(
                self.make_hub(linux_ctx="check-linux: round", linux_state="success"), self.repo, s_round,
            )

        # 8. Newer check.yml run on HEAD supersedes green check.
        newer_check = {
            "id": 905, "run_number": 11, "run_attempt": 1, "event": "pull_request",
            "path": ".github/workflows/check.yml", "head_sha": self.head_sha, "head_branch": self.branch,
            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
            "status": "completed", "conclusion": "skipped",
            "created_at": "2026-12-26T11:10:00Z", "run_started_at": "2026-12-26T11:10:05Z",
            "pull_requests": [],
        }
        with self.assertRaisesRegex(self.ci_build.Unknown, "supersedes check"):
            self.ci_build.resolve_red_context(
                self.make_hub(extra_check_yml_runs=[newer_check]), self.repo, summary,
            )

    def test_wrong_repo_app_forwarded_status_missing_protection_pending_and_unrelated(self) -> None:
        summary = self.make_resolved_summary()

        # 1. Wrong repository in Actions provider / observation / PR fork / status link.
        with self.assertRaisesRegex(self.ci_build.Unknown, "repository does not match"):
            self.ci_build.resolve_red_context(self.make_hub(slug="other/repo"), self.repo, summary)
        s_fork = self.make_resolved_summary(
            pr_overrides={"head": {"sha": self.head_sha, "repo": {"full_name": "fork/widget"}}},
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "repository does not match"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_fork)
        hub_other_url = self.make_hub()
        hub_other_url.statuses_list[0]["target_url"] = "https://github.com/other/repo/actions/runs/1002"
        with self.assertRaisesRegex(self.ci_build.Unknown, "another repository"):
            self.ci_build.resolve_red_context(hub_other_url, self.repo, summary)

        # 2. Wrong app on `check` or child check run.
        with self.assertRaisesRegex(self.ci_build.Unknown, "github-actions app"):
            self.ci_build.resolve_red_context(self.make_hub(check_app_slug="third-party"), self.repo, summary)
        hub_child_app = self.make_hub()
        for cr in hub_child_app.check_runs_list:
            if cr["name"] == "suite (wharf-runs-jobs)":
                cr["app"] = {"slug": "other-bot", "id": 999}
        with self.assertRaisesRegex(self.ci_build.Unknown, "github-actions app"):
            self.ci_build.resolve_red_context(hub_child_app, self.repo, summary)

        # 3. Forwarded status (target run's head_sha is an older commit, OR carried/waits-on description).
        hub_fwd = self.make_hub()
        hub_fwd.runs_by_id[self.LINUX_RUN_ID]["head_sha"] = self.main_sha
        with self.assertRaisesRegex(self.ci_build.Unknown, "another commit"):
            self.ci_build.resolve_red_context(hub_fwd, self.repo, summary)
        hub_fwd_desc = self.make_hub(linux_desc="carried from %s: a Linux suite failed" % self.main_sha[:8])
        with self.assertRaisesRegex(self.ci_build.Unknown, "carried or forwarded"):
            self.ci_build.resolve_red_context(hub_fwd_desc, self.repo, summary)

        # 4. Pending peer (pending suite child, pending check, pending check.yml run).
        hub_pend_suite = self.make_hub(child_jobs=[
            (self.CHILD_JOB_1, "suite (wharf-runs-jobs)", "failure"),
            (500008, "suite (wharf-runs-queue)", None),
        ])
        with self.assertRaisesRegex(self.ci_build.Unknown, "still pending"):
            self.ci_build.resolve_red_context(hub_pend_suite, self.repo, summary)
        hub_pend_check = self.make_hub()
        hub_pend_check.check_runs_list[0]["status"] = "in_progress"
        hub_pend_check.check_runs_list[0]["conclusion"] = None
        with self.assertRaisesRegex(self.ci_build.Unknown, "still pending"):
            self.ci_build.resolve_red_context(hub_pend_check, self.repo, summary)

        # 5. Unrelated failure (unrelated check run, failed trigger job, unrelated commit status, cancelled child).
        unrel_cr = {
            "id": 9991, "name": "lint", "head_sha": self.head_sha,
            "status": "completed", "conclusion": "failure",
            "app": {"slug": "github-actions", "id": 15368},
            "details_url": "https://github.com/acme/widget/actions/runs/9990/job/9991",
            "html_url": "https://github.com/acme/widget/actions/runs/9990/job/9991",
            "output": {"title": "", "summary": ""},
        }
        with self.assertRaisesRegex(self.ci_build.Unknown, "unrelated failing check run"):
            self.ci_build.resolve_red_context(self.make_hub(extra_check_runs=[unrel_cr]), self.repo, summary)
        unrel_st = {
            "id": 8002, "context": "deploy/preview", "state": "failure",
            "target_url": "https://example.invalid/deploy", "description": "failed",
        }
        with self.assertRaisesRegex(self.ci_build.Unknown, "unrelated failing commit status"):
            self.ci_build.resolve_red_context(self.make_hub(extra_statuses=[unrel_st]), self.repo, summary)
        hub_cancel_child = self.make_hub(child_jobs=[(self.CHILD_JOB_1, "suite (wharf-runs-jobs)", "cancelled")])
        with self.assertRaisesRegex(self.ci_build.Unknown, "did not end in failure"):
            self.ci_build.resolve_red_context(hub_cancel_child, self.repo, summary)

        # 6. Missing protection at O (and mismatched contexts vs O's protection).
        self.git("checkout", "-q", "main")
        (self.repo / ".github/main-protection.json").unlink()
        self.main_sha = self.commit("fixture: remove protection at O")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch + "-noprot")
        self.branch += "-noprot"
        self.write("noprot.txt", "1\n")
        self.head_sha = self.commit("fixture: branch without O protection")
        self.install_supervisor()
        s_noprot = self.make_resolved_summary()
        with self.assertRaisesRegex(self.ci_build.Unknown, "main protection file is missing"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_noprot)
        late = self.ci_build.cp.GitRepo(self.repo, 0.0)
        with self.assertRaisesRegex(self.ci_build.Unknown, "at observed main: out of time"):
            self.ci_build._read_protection_at(late, self.main_sha, None)

        # 7. Missing ci_observation on summary refused cleanly.
        cid_no_obs, _, _ = self.make_capture(
            ci_obs=None, capture_overrides={"observed_main": self.main_sha, "ci_failed_at": None},
        )
        s_no_obs = self.ci_build.read_summary(self.mr, self.repo, cid_no_obs)
        with self.assertRaisesRegex(self.ci_build.Unknown, "frozen CI observation is missing"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_no_obs)

    def test_third_required_context_and_two_red_required_contexts_refused(self) -> None:
        # O requires a third context `policy` with pinned app_id.
        self.git("checkout", "-q", "main")
        self.write(".github/main-protection.json", json.dumps({
            "required_status_checks": {
                "strict": False,
                "checks": [
                    {"context": "check", "app_id": 15368},
                    {"context": "ci/circleci: check-linux", "app_id": -1},
                    {"context": "policy", "app_id": 4242},
                ],
            },
        }) + "\n")
        self.main_sha = self.commit("fixture: 3 required contexts")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch + "-three")
        self.branch += "-three"
        self.write("three.txt", "1\n")
        self.head_sha = self.commit("fixture: branch with 3 required contexts")
        self.install_supervisor()

        s_three = self.make_resolved_summary(
            contexts=["check", "ci/circleci: check-linux", "policy"],
            summary_lines=[
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL x; %s" % JOB_URL_1,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 3/4 checks passed; 2/3 CI checks passed",
            ],
            obs_rows=[
                {"name": "check", "bucket": "pass",
                 "link": "https://github.com/acme/widget/actions/runs/900/job/901"},
                {"name": "policy", "bucket": "pass", "link": ""},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
        )
        policy_cr = {
            "id": 7777, "name": "policy", "head_sha": self.head_sha,
            "status": "completed", "conclusion": "success",
            "app": {"slug": "policy-app", "id": 4242},
            "details_url": "", "html_url": "", "output": {"title": "", "summary": ""},
        }
        res = self.ci_build.resolve_red_context(self.make_hub(extra_check_runs=[policy_cr]), self.repo, s_three)
        self.assertEqual(res.required_contexts, ("check", "ci/circleci: check-linux", "policy"))

        # Wrong app_id on `policy` -> refused.
        bad_policy_cr = dict(policy_cr, app={"slug": "policy-app", "id": 9999})
        with self.assertRaisesRegex(self.ci_build.Unknown, "app_id does not match"):
            self.ci_build.resolve_red_context(self.make_hub(extra_check_runs=[bad_policy_cr]), self.repo, s_three)

        # Two red required contexts (`policy` + `check-linux` both red) -> refused.
        red_policy_cr = dict(policy_cr, conclusion="failure")
        with self.assertRaisesRegex(self.ci_build.Unknown, "not passing on HEAD"):
            self.ci_build.resolve_red_context(self.make_hub(extra_check_runs=[red_policy_cr]), self.repo, s_three)

        # Protection mismatch (obs["contexts"] omits `policy`) -> refused.
        s_miss_ctx = self.make_resolved_summary(contexts=["check", "ci/circleci: check-linux"])
        with self.assertRaisesRegex(self.ci_build.Unknown, "do not match protection"):
            self.ci_build.resolve_red_context(self.make_hub(extra_check_runs=[policy_cr]), self.repo, s_miss_ctx)

    def test_additional_edges_round_override_timestamps_snapshots_and_provider_unknown(self) -> None:
        summary = self.make_resolved_summary()

        # 1. Commit status cannot stand in for Actions `check` job.
        check_st = {"id": 8010, "context": "check", "state": "success",
                    "target_url": "https://example.invalid/check", "description": "ok"}
        with self.assertRaisesRegex(self.ci_build.Unknown, "commit status cannot stand in"):
            self.ci_build.resolve_red_context(
                self.make_hub(include_check=False, extra_statuses=[check_st]), self.repo, summary,
            )

        # 2. `check` job timestamps predating `run_started_at` (copied from an earlier attempt).
        hub_old_ts = self.make_hub()
        hub_old_ts.jobs_by_attempt[(self.CHECK_RUN_ID, 1)][0]["started_at"] = "2026-12-26T10:59:00Z"
        with self.assertRaisesRegex(self.ci_build.Unknown, "timestamps do not belong"):
            self.ci_build.resolve_red_context(hub_old_ts, self.repo, summary)

        # 3. Pending `check.yml` run on HEAD even before a check run is created.
        pend_wf = {
            "id": 906, "run_number": 11, "run_attempt": 1, "event": "pull_request",
            "path": ".github/workflows/check.yml", "head_sha": self.head_sha, "head_branch": self.branch,
            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
            "status": "in_progress", "conclusion": None,
            "created_at": "2026-12-26T11:10:00Z", "run_started_at": "2026-12-26T11:10:05Z",
            "pull_requests": [],
        }
        with self.assertRaisesRegex(self.ci_build.Unknown, "still pending"):
            self.ci_build.resolve_red_context(
                self.make_hub(extra_check_yml_runs=[pend_wf]), self.repo, summary,
            )

        # 4. Non-Actions provider URL (CircleCI) and wrong PR number in run.pull_requests.
        hub_cci = self.make_hub()
        hub_cci.statuses_list[0]["target_url"] = "https://app.circleci.com/pipelines/github/acme/widget/10"
        with self.assertRaisesRegex(self.ci_build.Unknown, "not a GitHub Actions URL"):
            self.ci_build.resolve_red_context(hub_cci, self.repo, summary)
        hub_other_pr = self.make_hub()
        hub_other_pr.runs_by_id[self.LINUX_RUN_ID]["pull_requests"] = [{"number": 99, "base": {"ref": "main"}}]
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not match PR number"):
            self.ci_build.resolve_red_context(hub_other_pr, self.repo, summary)

        # 5. Round rules: full ci/circleci: check-linux passing overrides check-linux: round,
        # conflicting full+round both failing refused, and round status in full mode refused.
        s_round = self.make_resolved_summary(ci_mode="round")
        full_pass = {"id": 8011, "context": "ci/circleci: check-linux", "state": "success",
                     "target_url": RUN_URL, "description": "every Linux suite passed"}
        with self.assertRaisesRegex(self.ci_build.Unknown, "is passing on HEAD"):
            self.ci_build.resolve_red_context(
                self.make_hub(linux_ctx="check-linux: round", extra_statuses=[full_pass]), self.repo, s_round,
            )
        full_fail = dict(full_pass, state="failure", description="a Linux suite failed")
        with self.assertRaisesRegex(self.ci_build.Unknown, "conflicting full and round"):
            self.ci_build.resolve_red_context(
                self.make_hub(linux_ctx="check-linux: round", extra_statuses=[full_fail]), self.repo, s_round,
            )
        round_fail = {"id": 8012, "context": "check-linux: round", "state": "failure",
                      "target_url": RUN_URL, "description": "round failed"}
        with self.assertRaisesRegex(self.ci_build.Unknown, "contradicts full-mode"):
            self.ci_build.resolve_red_context(
                self.make_hub(extra_statuses=[round_fail]), self.repo, summary,
            )

        # 6. Captured completed snapshot in obs["runs"] with extra failing job, and unaccounted live job failure.
        s_snap_extra = self.make_resolved_summary(
            obs_runs={
                "1002:1": {
                    "run": {"id": 1002, "run_number": 20, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "failure"},
                    "jobs": [
                        {"id": self.CHILD_JOB_1, "run_id": 1002, "run_attempt": 1,
                         "name": "suite (wharf-runs-jobs)", "conclusion": "failure"},
                        {"id": self.CHILD_JOB_2, "run_id": 1002, "run_attempt": 1,
                         "name": "suite (wharf-runs-landing)", "conclusion": "failure"},
                    ],
                },
            },
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "failing jobs disagree"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_snap_extra)

        hub_extra_live = self.make_hub()
        hub_extra_live.jobs_by_attempt[(self.LINUX_RUN_ID, 1)].append({
            "id": 500010, "run_id": self.LINUX_RUN_ID, "run_attempt": 1, "head_sha": self.head_sha,
            "name": "supersede", "status": "completed", "conclusion": "cancelled",
            "started_at": "2026-12-26T11:04:11Z", "completed_at": "2026-12-26T11:04:12Z",
        })
        with self.assertRaisesRegex(self.ci_build.Unknown, "unaccounted non-green job"):
            self.ci_build.resolve_red_context(hub_extra_live, self.repo, summary)

        # 7. Child pr_runs conflict and check (round) in pr_runs refused; ci_actions.Unknown wrapped as ci_build.Unknown.
        with self.assertRaisesRegex(self.ci_build.Unknown, "conflicts with live child job"):
            self.ci_build.resolve_red_context(
                self.make_hub(), self.repo, summary,
                pr_runs={"suite (wharf-runs-jobs)": {"run_id": 1002, "job_id": 500999}},
            )
        with self.assertRaisesRegex(self.ci_build.Unknown, "grants no protection credit"):
            self.ci_build.resolve_red_context(
                self.make_hub(), self.repo, summary, pr_runs={"check (round)": {"run_id": 900}},
            )
        hub_err = self.make_hub()
        with patch.object(hub_err, "statuses", side_effect=self.ca.Unknown("out of time")):
            with self.assertRaisesRegex(self.ci_build.Unknown, "out of time"):
                self.ci_build.resolve_red_context(hub_err, self.repo, summary)

        # 8. Symlinked .github/main-protection.json at O refused.
        self.git("checkout", "-q", "main")
        self.write("prot-target.json", (self.repo / ".github/main-protection.json").read_text())
        (self.repo / ".github/main-protection.json").unlink()
        os.symlink("../prot-target.json", self.repo / ".github/main-protection.json")
        self.main_sha = self.commit("fixture: symlink protection at O")
        self.git("update-ref", "refs/remotes/origin/main", self.main_sha)
        self.git("checkout", "-qb", self.branch + "-symprot")
        self.branch += "-symprot"
        self.write("sym.txt", "1\n")
        self.head_sha = self.commit("fixture: branch on symlink protection")
        self.install_supervisor()
        s_sym = self.make_resolved_summary()
        with self.assertRaisesRegex(self.ci_build.Unknown, "main protection file is missing or unreadable"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_sym)

    def test_cross_run_snapshots_conclusions_obs_rows_and_third_context_caps(self) -> None:
        summary = self.make_resolved_summary()

        # 1. obs["runs"] holding a different check-linux.yml run id, a different check.yml run id,
        # or a snapshot belonging to another head/repo is refused.
        for label, bad_runs, msg in [
            ("other linux run id", {
                "1001:1": {
                    "run": {"id": 1001, "run_number": 19, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "failure"},
                    "jobs": [],
                },
            }, "conflicts with live run"),
            ("other check run id", {
                "899:1": {
                    "run": {"id": 899, "run_number": 9, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [{"id": 8991, "name": "check", "status": "completed", "conclusion": "success"}],
                },
            }, "conflicts with live check run"),
            ("wrong head in obs_runs", {
                "1001:1": {
                    "run": {"id": 1001, "run_number": 19, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/other.yml", "head_sha": self.main_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [],
                },
            }, "does not belong to this PR head"),
        ]:
            with self.subTest(obs_run_case=label):
                s_bad = self.make_resolved_summary(obs_runs=bad_runs)
                with self.assertRaisesRegex(self.ci_build.Unknown, msg):
                    self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_bad)

        # 2. check.yml conclusion != success, sibling racing attempt, check (round) in same attempt,
        # and conflicting pr_runs["check"]["jobs"].
        hub_chk_conc = self.make_hub()
        hub_chk_conc.runs_by_id[self.CHECK_RUN_ID]["conclusion"] = "failure"
        with self.assertRaisesRegex(self.ci_build.Unknown, "check.yml run did not succeed"):
            self.ci_build.resolve_red_context(hub_chk_conc, self.repo, summary)

        hub_chk_race = self.make_hub()
        hub_chk_race.wf_runs["check.yml"][0] = dict(hub_chk_race.wf_runs["check.yml"][0], run_attempt=2)
        with self.assertRaisesRegex(self.ci_build.Unknown, "check.yml run changed"):
            self.ci_build.resolve_red_context(hub_chk_race, self.repo, summary)

        hub_chk_round_job = self.make_hub()
        hub_chk_round_job.jobs_by_attempt[(self.CHECK_RUN_ID, 1)].append({
            "id": 909, "run_id": self.CHECK_RUN_ID, "run_attempt": 1, "head_sha": self.head_sha,
            "name": "check (round)", "status": "completed", "conclusion": "skipped",
            "started_at": "2026-12-26T11:00:10Z", "completed_at": "2026-12-26T11:00:11Z", "steps": [],
        })
        with self.assertRaisesRegex(self.ci_build.Unknown, "carried or round surrogate"):
            self.ci_build.resolve_red_context(hub_chk_round_job, self.repo, summary)

        with self.assertRaisesRegex(self.ci_build.Unknown, "capture jobs for check conflict"):
            self.ci_build.resolve_red_context(
                self.make_hub(), self.repo, summary,
                pr_runs={"check": {"run_id": self.CHECK_RUN_ID, "jobs": ["other-job"]}},
            )

        # 3. check-linux.yml conclusion != failure, non-fail / missing obs_rows Linux row,
        # non-fail obs_rows child, duplicate child name in attempt jobs, and unrelated obs_rows failure.
        hub_lin_cancel = self.make_hub()
        hub_lin_cancel.runs_by_id[self.LINUX_RUN_ID]["conclusion"] = "cancelled"
        with self.assertRaisesRegex(self.ci_build.Unknown, "did not conclude in failure"):
            self.ci_build.resolve_red_context(hub_lin_cancel, self.repo, summary)

        check_url = "https://github.com/%s/actions/runs/%d/job/%d" % (self.SLUG, self.CHECK_RUN_ID, self.CHECK_JOB_ID)
        for label, bad_obs_rows, msg in [
            ("obs linux cancel", [
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "ci/circleci: check-linux", "bucket": "cancel", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ], "does not record Linux context failing"),
            ("obs missing linux row", [
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ], "lacks a failing Linux row"),
            ("obs child cancel", [
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "cancel", "link": JOB_URL_1},
            ], "does not record failing child"),
            ("obs unrelated failure", [
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
                {"name": "lint", "bucket": "fail", "link": ""},
            ], "unrelated failing check"),
        ]:
            with self.subTest(obs_rows_case=label):
                s_rows = self.make_resolved_summary(obs_rows=bad_obs_rows)
                with self.assertRaisesRegex(self.ci_build.Unknown, msg):
                    self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_rows)

        hub_dup_job = self.make_hub()
        hub_dup_job.jobs_by_attempt[(self.LINUX_RUN_ID, 1)].append({
            "id": 500099, "run_id": self.LINUX_RUN_ID, "run_attempt": 1, "head_sha": self.head_sha,
            "name": "suite (wharf-runs-jobs)", "status": "completed", "conclusion": "success",
            "started_at": "2026-12-26T11:00:25Z", "completed_at": "2026-12-26T11:04:00Z",
        })
        with self.assertRaisesRegex(self.ci_build.Unknown, "one exact job in live attempt"):
            self.ci_build.resolve_red_context(hub_dup_job, self.repo, summary)

        # 4. Third required context: obs_rows non-passing or unverified pr_runs entry is refused.
        policy_cr = {
            "id": 7777, "name": "policy", "head_sha": self.head_sha,
            "status": "completed", "conclusion": "success",
            "app": {"slug": "policy-app", "id": 4242},
            "details_url": "", "html_url": "", "output": {"title": "", "summary": ""},
        }
        s_pol_fail = self.make_resolved_summary(
            contexts=["check", "ci/circleci: check-linux", "policy"],
            summary_lines=[
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL x; %s" % JOB_URL_1,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 3/4 checks passed; 2/3 CI checks passed",
            ],
            obs_rows=[
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "policy", "bucket": "fail", "link": ""},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "non-passing required context policy"):
            self.ci_build.resolve_red_context(
                self.make_hub(extra_check_runs=[policy_cr]), self.repo, s_pol_fail,
                required=["check", "ci/circleci: check-linux", "policy"],
            )
        s_pol_ok = self.make_resolved_summary(
            contexts=["check", "ci/circleci: check-linux", "policy"],
            summary_lines=[
                "12:00 rc=1 0s CI ci/circleci: check-linux \u2014 FAIL x; %s" % RUN_URL,
                "12:00 rc=1 0s CI suite (wharf-runs-jobs) \u2014 FAIL x; %s" % JOB_URL_1,
                "12:00 rc=0 1s %s" % LOCAL_HELLO,
                "FAILED 3/4 checks passed; 2/3 CI checks passed",
            ],
            obs_rows=[
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "policy", "bucket": "pass", "link": ""},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "missing GitHub Actions URL"):
            self.ci_build.resolve_red_context(
                self.make_hub(extra_check_runs=[policy_cr]), self.repo, s_pol_ok,
                required=["check", "ci/circleci: check-linux", "policy"],
                pr_runs={"policy": {"run_id": 9999}},
            )

    def test_review_fixes_empty_jobs_siblings_full_round_plain_payloads_and_conclusions(self) -> None:
        summary = self.make_resolved_summary()
        check_url = "https://github.com/%s/actions/runs/%d/job/%d" % (self.SLUG, self.CHECK_RUN_ID, self.CHECK_JOB_ID)

        # 1. Explicit empty `jobs: []` in pr_runs is rejected for Linux aggregate aliases, check, and children.
        for ctx in ("ci/circleci: check-linux", "check-linux", "check", "suite (wharf-runs-jobs)"):
            with self.subTest(empty_jobs_ctx=ctx):
                with self.assertRaisesRegex(self.ci_build.Unknown, "jobs list is empty"):
                    self.ci_build.resolve_red_context(
                        self.make_hub(), self.repo, summary,
                        pr_runs={ctx: {"run_id": self.LINUX_RUN_ID if ctx != "check" else self.CHECK_RUN_ID,
                                       "attempt": 1, "jobs": []}},
                    )
        s_round = self.make_resolved_summary(ci_mode="round")
        with self.assertRaisesRegex(self.ci_build.Unknown, "jobs list is empty"):
            self.ci_build.resolve_red_context(
                self.make_hub(linux_ctx="check-linux: round"), self.repo, s_round,
                pr_runs={"check-linux: round": {"run_id": self.LINUX_RUN_ID, "attempt": 1, "jobs": []}},
            )

        # 2. Draft-to-ready capture (older skipped `check (draft)` run 899 in obs_runs) and benign check-linux.yml
        # siblings (held-skip trigger-only 1001, newer -label no-op 1003) are accepted; competing/pending/failing
        # siblings are still refused.
        draft_check_run = {
            "id": 899, "run_number": 9, "run_attempt": 1, "event": "pull_request",
            "path": ".github/workflows/check.yml", "head_sha": self.head_sha, "head_branch": self.branch,
            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
            "status": "completed", "conclusion": "skipped",
            "created_at": "2026-12-26T10:50:00Z", "run_started_at": "2026-12-26T10:50:05Z",
            "pull_requests": [{"number": 7, "base": {"ref": "main"}}],
        }
        draft_check_cr = {
            "id": 8991, "name": "check (draft)", "head_sha": self.head_sha,
            "status": "completed", "conclusion": "skipped",
            "app": {"slug": "github-actions", "id": 15368},
            "details_url": "https://github.com/%s/actions/runs/899/job/8991" % self.SLUG,
            "html_url": "https://github.com/%s/actions/runs/899/job/8991" % self.SLUG,
            "output": {"title": "", "summary": ""},
        }
        s_siblings = self.make_resolved_summary(
            obs_rows=[
                {"name": "check (draft)", "bucket": "skipping",
                 "link": "https://github.com/%s/actions/runs/899/job/8991" % self.SLUG},
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
            obs_runs={
                "899:1": {
                    "run": draft_check_run,
                    "jobs": [{"id": 8991, "name": "check (draft)", "status": "completed", "conclusion": "skipped"}],
                },
                "1001:1": {
                    "run": {"id": 1001, "run_number": 19, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [
                        {"id": 500001, "name": "trigger", "status": "completed", "conclusion": "success"},
                        {"id": 500002, "name": "suite (${{ matrix.id }})", "status": "completed", "conclusion": "skipped"},
                        {"id": 500003, "name": "gather", "status": "completed", "conclusion": "skipped"},
                        {"id": 500004, "name": "supersede", "status": "completed", "conclusion": "skipped"},
                    ],
                },
                "1003:1": {
                    "run": {"id": 1003, "run_number": 21, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "skipped"},
                    "jobs": [
                        {"id": 500031, "name": "trigger", "status": "completed", "conclusion": "skipped"},
                        {"id": 500032, "name": "suite (${{ matrix.id }})", "status": "completed", "conclusion": "skipped"},
                        {"id": 500033, "name": "gather", "status": "completed", "conclusion": "skipped"},
                        {"id": 500034, "name": "supersede", "status": "completed", "conclusion": "skipped"},
                    ],
                },
            },
        )
        res_sib = self.ci_build.resolve_red_context(
            self.make_hub(extra_check_runs=[draft_check_cr], extra_check_yml_runs=[draft_check_run]),
            self.repo, s_siblings,
        )
        self.assertEqual(res_sib.check_proof.run_id, self.CHECK_RUN_ID)
        self.assertEqual(res_sib.red_runs[0].run_id, self.LINUX_RUN_ID)

        # The no-op's matrix job is the name GitHub shows unexpanded, as check-linux.yml spells it.
        workflow = Path(__file__).resolve().parents[3] / ".github/workflows/check-linux.yml"
        if workflow.is_file():
            self.assertIn("name: %s\n" % self.ci_build.LINUX_UNFILLED, workflow.read_text())
        else:
            print("skip the no-op job's name against check-linux.yml: the public copy has no such file")

        # A round's own run started again whole: the capture holds the round's attempt 1, the live `check` is attempt 2.
        def rerun_hub():
            hub = self.make_hub()
            hub.runs_by_id[self.CHECK_RUN_ID]["run_attempt"] = 2
            job = hub.jobs_by_attempt.pop((self.CHECK_RUN_ID, 1))[0]
            job["run_attempt"] = 2
            hub.jobs_by_attempt[(self.CHECK_RUN_ID, 2)] = [job]
            return hub

        def round_summary(jobs, conclusion="success"):
            return self.make_resolved_summary(obs_runs={
                "%d:1" % self.CHECK_RUN_ID: {
                    "run": {"id": self.CHECK_RUN_ID, "run_number": 10, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": conclusion},
                    "jobs": [{"id": 8990 + i, "name": n, "status": "completed", "conclusion": c,
                              "run_id": self.CHECK_RUN_ID, "run_attempt": 1, "head_sha": self.head_sha}
                             for i, (n, c) in enumerate(jobs)],
                },
            })

        ok_round = [("plan", "skipped"), ("check (round)", "success")]
        res_round = self.ci_build.resolve_red_context(rerun_hub(), self.repo, round_summary(ok_round))
        self.assertEqual(res_round.check_proof.run_attempt, 2)
        for label, jobs, conclusion in (
            ("earlier attempt ran check", [*ok_round, ("check", "success")], "success"),
            ("earlier attempt carried check", [*ok_round, ("check (carried)", "success")], "success"),
            ("earlier attempt is no round", [("plan", "skipped")], "success"),
            ("earlier round failed", [("check (round)", "failure")], "failure"),
        ):
            with self.subTest(label), self.assertRaisesRegex(self.ci_build.Unknown, "captured check attempt conflicts"):
                self.ci_build.resolve_red_context(rerun_hub(), self.repo, round_summary(jobs, conclusion))

        # Newer check.yml snapshot or unrelated check-linux.yml snapshot containing a suite/gather job is refused.
        for label, bad_runs, msg in [
            ("newer check.yml snapshot", {
                "905:1": {
                    "run": {"id": 905, "run_number": 11, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "skipped"},
                    "jobs": [],
                },
            }, "conflicts with live check run"),
            ("pending check-linux sibling", {
                "1001:1": {
                    "run": {"id": 1001, "run_number": 19, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "in_progress", "conclusion": None},
                    "jobs": [{"id": 500001, "name": "trigger", "status": "in_progress", "conclusion": None}],
                },
            }, "conflicts with live run"),
            ("unrelated check-linux run with gather", {
                "1001:1": {
                    "run": {"id": 1001, "run_number": 19, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [
                        {"id": 500001, "name": "trigger", "status": "completed", "conclusion": "success"},
                        {"id": 500002, "name": "gather", "status": "completed", "conclusion": "success"},
                    ],
                },
            }, "conflicts with live run"),
            ("unrelated check-linux run with expanded skipped suite", {
                "1001:1": {
                    "run": {"id": 1001, "run_number": 19, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [
                        {"id": 500001, "name": "trigger", "status": "completed", "conclusion": "success"},
                        {"id": 500002, "name": "suite (wharf-runs-queue)", "status": "completed", "conclusion": "skipped"},
                    ],
                },
            }, "conflicts with live run"),
            ("empty-job check-linux sibling", {
                "1005:1": {
                    "run": {"id": 1005, "run_number": 25, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [],
                },
            }, "conflicts with live run"),
            ("closed-PR supersede check-linux sibling", {
                "1005:1": {
                    "run": {"id": 1005, "run_number": 25, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [
                        {"id": 500041, "name": "trigger", "status": "completed", "conclusion": "skipped"},
                        {"id": 500042, "name": "suite (${{ matrix.id }})", "status": "completed", "conclusion": "skipped"},
                        {"id": 500043, "name": "gather", "status": "completed", "conclusion": "skipped"},
                        {"id": 500044, "name": "supersede", "status": "completed", "conclusion": "success"},
                    ],
                },
            }, "conflicts with live run"),
            ("non-noop trigger+supersede check-linux sibling", {
                "1005:1": {
                    "run": {"id": 1005, "run_number": 25, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [
                        {"id": 500051, "name": "trigger", "status": "completed", "conclusion": "success"},
                        {"id": 500052, "name": "suite (${{ matrix.id }})", "status": "completed", "conclusion": "skipped"},
                        {"id": 500053, "name": "gather", "status": "completed", "conclusion": "skipped"},
                        {"id": 500054, "name": "supersede", "status": "completed", "conclusion": "success"},
                    ],
                },
            }, "conflicts with live run"),
            ("unknown job check-linux sibling", {
                "1005:1": {
                    "run": {"id": 1005, "run_number": 25, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "success"},
                    "jobs": [{"id": 500061, "name": "other-job", "status": "completed", "conclusion": "success"}],
                },
            }, "conflicts with live run"),
        ]:
            with self.subTest(bad_sibling=label):
                with self.assertRaisesRegex(self.ci_build.Unknown, msg):
                    self.ci_build.resolve_red_context(
                        self.make_hub(), self.repo, self.make_resolved_summary(obs_runs=bad_runs),
                    )

        # 3. Full-mode capture retaining an earlier passing `check-linux: round` status in both live HEAD and
        # obs_rows (plus its earlier completed passing round run 1001:1 in obs_runs, including an overlapping
        # passing `suite (wharf-runs-jobs)` job on run 1001) succeeds without crediting round.
        prior_round_url = "https://github.com/%s/actions/runs/1001" % self.SLUG
        prior_round_job_url = "%s/job/500002" % prior_round_url
        prior_round_run = {
            "id": 1001, "run_number": 19, "run_attempt": 1, "event": "pull_request",
            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha, "head_branch": self.branch,
            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
            "status": "completed", "conclusion": "success",
            "created_at": "2026-12-26T10:55:00Z", "run_started_at": "2026-12-26T10:55:05Z",
            "pull_requests": [{"number": 7, "base": {"ref": "main"}}],
        }
        prior_round_child_cr = {
            "id": 500002, "name": "suite (wharf-runs-jobs)", "head_sha": self.head_sha,
            "status": "completed", "conclusion": "success",
            "app": {"slug": "github-actions", "id": 15368},
            "details_url": prior_round_job_url, "html_url": prior_round_job_url,
            "output": {"title": "", "summary": ""},
        }
        s_full_with_prior_round = self.make_resolved_summary(
            ci_mode="full",
            obs_rows=[
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "check-linux: round", "bucket": "pass", "link": prior_round_url},
                {"name": "suite (wharf-runs-jobs)", "bucket": "pass", "link": prior_round_job_url},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
            obs_runs={
                "1001:1": {
                    "run": prior_round_run,
                    "jobs": [
                        {"id": 500001, "name": "trigger", "status": "completed", "conclusion": "success"},
                        {"id": 500002, "name": "suite (wharf-runs-jobs)", "status": "completed", "conclusion": "success"},
                        {"id": 500003, "name": "gather", "status": "completed", "conclusion": "success"},
                    ],
                },
            },
        )
        round_pass_st = {"id": 8015, "context": "check-linux: round", "state": "success",
                         "target_url": prior_round_url, "description": "round: every Linux suite passed"}
        hub_fr = self.make_hub(extra_check_runs=[prior_round_child_cr], extra_statuses=[round_pass_st])
        hub_fr.runs_by_id[1001] = prior_round_run
        res_fr = self.ci_build.resolve_red_context(hub_fr, self.repo, s_full_with_prior_round)
        self.assertEqual(res_fr.red_runs[0].judged_as, "ci/circleci: check-linux")
        self.assertNotIn("check-linux: round", res_fr.red_runs[0].aliases)
        self.assertEqual([(c.name, c.run_id, c.job_id) for c in res_fr.children],
                         [("suite (wharf-runs-jobs)", self.LINUX_RUN_ID, self.CHILD_JOB_1)])

        # Duplicate child check_run or obs_row from an unrelated run (or invalid/newer prior round) is still refused.
        unrel_child_url = "https://github.com/%s/actions/runs/1005/job/500095" % self.SLUG
        unrel_child_cr = dict(prior_round_child_cr, id=500095, details_url=unrel_child_url, html_url=unrel_child_url)
        hub_unrel_dup = self.make_hub(extra_check_runs=[unrel_child_cr], extra_statuses=[round_pass_st])
        hub_unrel_dup.runs_by_id[1001] = prior_round_run
        with self.assertRaisesRegex(self.ci_build.Unknown, "one exact check run on HEAD"):
            self.ci_build.resolve_red_context(hub_unrel_dup, self.repo, s_full_with_prior_round)
        s_unrel_obs_dup = self.make_resolved_summary(
            ci_mode="full",
            obs_rows=[
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "check-linux: round", "bucket": "pass", "link": prior_round_url},
                {"name": "suite (wharf-runs-jobs)", "bucket": "pass", "link": unrel_child_url},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
            obs_runs=s_full_with_prior_round.ci_observation["runs"],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "does not record failing child"):
            self.ci_build.resolve_red_context(hub_fr, self.repo, s_unrel_obs_dup)
        hub_newer_round = self.make_hub(extra_check_runs=[prior_round_child_cr], extra_statuses=[round_pass_st])
        hub_newer_round.runs_by_id[1001] = dict(prior_round_run, run_number=25)
        with self.assertRaisesRegex(self.ci_build.Unknown, "prior round Linux run is invalid"):
            self.ci_build.resolve_red_context(hub_newer_round, self.repo, s_full_with_prior_round)

        # Non-passing, uncorroborated, foreign, malformed, job-level or disagreeing `check-linux: round` rows
        # in full mode are refused and never whitelist an unrelated full-share sibling in obs_runs.
        s_full_bad_round = self.make_resolved_summary(
            ci_mode="full",
            obs_rows=[
                {"name": "check", "bucket": "pass", "link": check_url},
                {"name": "check-linux: round", "bucket": "fail", "link": prior_round_url},
                {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
            ],
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "mixes full mode with round"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_full_bad_round)
        with self.assertRaisesRegex(self.ci_build.Unknown, "no matching live round status"):
            self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_full_with_prior_round)
        foreign_round_url = "https://github.com/other/repo/actions/runs/999"
        for label, live_url, obs_url, msg in [
            ("obs foreign link", prior_round_url, foreign_round_url, "another repository"),
            ("obs malformed link", prior_round_url, "not-a-url", "not a GitHub Actions URL"),
            ("obs job link", prior_round_url, prior_round_url + "/job/500001", "single job"),
            ("obs different run", prior_round_url, "https://github.com/%s/actions/runs/999" % self.SLUG, "disagrees with live"),
            ("live empty obs linked", "", prior_round_url, "disagrees with live"),
            ("live foreign link", foreign_round_url, prior_round_url, "another repository"),
            ("live malformed link", "not-a-url", prior_round_url, "not a GitHub Actions URL"),
            ("live job link", prior_round_url + "/job/500001", prior_round_url, "single job"),
            ("live matches failing full run", RUN_URL, RUN_URL, "conflicts with failing Linux run"),
        ]:
            with self.subTest(full_round_link=label):
                st = dict(round_pass_st, target_url=live_url)
                s_case = self.make_resolved_summary(
                    ci_mode="full",
                    obs_rows=[
                        {"name": "check", "bucket": "pass", "link": check_url},
                        {"name": "check-linux: round", "bucket": "pass", "link": obs_url},
                        {"name": "ci/circleci: check-linux", "bucket": "fail", "link": RUN_URL},
                        {"name": "suite (wharf-runs-jobs)", "bucket": "fail", "link": JOB_URL_1},
                    ],
                    obs_runs=s_full_with_prior_round.ci_observation["runs"],
                )
                with self.assertRaisesRegex(self.ci_build.Unknown, msg):
                    self.ci_build.resolve_red_context(self.make_hub(extra_statuses=[st]), self.repo, s_case)

        # 4. ResolvedRun and ResolvedChild expose plain dict/list payloads accepted by ci_profile and ci_log directly.
        import ci_log
        import ci_profile
        hub_plain = self.make_hub()
        for j in hub_plain.jobs_by_attempt[(self.LINUX_RUN_ID, 1)]:
            if j["id"] == self.CHILD_JOB_1:
                j["labels"] = ["ubuntu-latest"]
                j["runner_group_name"] = "GitHub Actions"
                j["runner_name"] = "GitHub Actions 1"
                j["steps"] = [
                    {"name": "Set up job", "status": "completed", "conclusion": "success", "number": 1,
                     "started_at": "2026-12-26T11:00:25Z", "completed_at": "2026-12-26T11:00:27Z"},
                    {"name": "Complete job", "status": "completed", "conclusion": "success", "number": 2,
                     "started_at": "2026-12-26T11:03:58Z", "completed_at": "2026-12-26T11:04:00Z"},
                ]
        res_plain = self.ci_build.resolve_red_context(hub_plain, self.repo, summary)
        rr, ch = res_plain.red_runs[0], res_plain.children[0]
        self.assertIs(type(rr.run), dict)
        self.assertIs(type(rr.status_row), dict)
        self.assertIs(type(ch.job), dict)
        self.assertIs(type(ch.check_run), dict)
        self.assertIs(type(ch.job["steps"]), list)
        self.assertEqual(ci_profile._check_run(rr.run, self.SLUG), (self.SLUG, self.head_sha))
        ci_profile._check_pr_metadata(rr.run, "main", 7)
        self.assertEqual(ci_profile._runner_lane(ch.job), "hosted")
        raw_log = (
            "2026-12-26T11:00:25.0000000Z Current runner version: '2.321.0'\n"
            "2026-12-26T11:00:25.5000000Z Hosted Compute Agent\n"
            "2026-12-26T11:00:26.0000000Z Complete job name: suite (wharf-runs-jobs)\n"
            "2026-12-26T11:03:59.0000000Z Cleaning up orphan processes\n"
        )
        steps = ci_log.split_steps(ch.job, raw_log)
        self.assertEqual(list(steps), ["Set up job", "Complete job"])
        self.assertEqual(ci_log._runner_class(ch.job, steps["Set up job"]), "hosted")

        # 5. Unaccounted non-green conclusions outside the old blocklist are refused in live jobs and snapshots.
        for conc in ("action_required", "startup_failure", "stale", "error", None):
            with self.subTest(live_bad_conc=conc):
                hub_c = self.make_hub()
                hub_c.jobs_by_attempt[(self.LINUX_RUN_ID, 1)].append({
                    "id": 500010, "run_id": self.LINUX_RUN_ID, "run_attempt": 1, "head_sha": self.head_sha,
                    "name": "supersede", "status": "completed", "conclusion": conc,
                    "started_at": "2026-12-26T11:04:11Z", "completed_at": "2026-12-26T11:04:12Z",
                })
                with self.assertRaisesRegex(self.ci_build.Unknown, "unaccounted non-green job"):
                    self.ci_build.resolve_red_context(hub_c, self.repo, summary)
            with self.subTest(snap_bad_conc=conc):
                s_sc = self.make_resolved_summary(
                    obs_runs={
                        "1002:1": {
                            "run": {"id": 1002, "run_number": 20, "run_attempt": 1, "event": "pull_request",
                                    "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                                    "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                                    "status": "completed", "conclusion": "failure"},
                            "jobs": [
                                {"id": self.CHILD_JOB_1, "run_id": 1002, "run_attempt": 1,
                                 "name": "suite (wharf-runs-jobs)", "conclusion": "failure"},
                                {"id": 500010, "run_id": 1002, "run_attempt": 1,
                                 "name": "supersede", "conclusion": conc},
                            ],
                        },
                    },
                )
                with self.assertRaisesRegex(self.ci_build.Unknown, "failing jobs disagree"):
                    self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_sc)

        # 6. Completed check.yml snapshots reject contradictory run_number/conclusion, job metadata,
        # duplicate/failing sibling jobs, malformed steps, and carried steps; valid completed snapshot passes.
        good_chk_run = {
            "id": self.CHECK_RUN_ID, "run_number": 10, "run_attempt": 1, "event": "pull_request",
            "path": ".github/workflows/check.yml", "head_sha": self.head_sha,
            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
            "status": "completed", "conclusion": "success",
            "pull_requests": [{"number": 7, "base": {"ref": "main"}}],
        }
        good_chk_job = {
            "id": self.CHECK_JOB_ID, "run_id": self.CHECK_RUN_ID, "run_attempt": 1, "head_sha": self.head_sha,
            "name": "check", "status": "completed", "conclusion": "success",
            "steps": [{"name": "Set up job"}, {"name": "check, the macOS share"}, {"name": "Complete job"}],
        }
        s_chk_ok = self.make_resolved_summary(obs_runs={"900:1": {"run": good_chk_run, "jobs": [good_chk_job]}})
        self.assertEqual(self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_chk_ok).check_proof.run_id, 900)
        for label, r_patch, jobs_val, msg in [
            ("wrong run_number", {"run_number": 999}, [good_chk_job], "conflicts with live check run"),
            ("failed conclusion", {"conclusion": "failure"}, [good_chk_job], "conflicts with live check run"),
            ("job wrong run_id", {}, [dict(good_chk_job, run_id=888)], "invalid or failing job"),
            ("job wrong attempt", {}, [dict(good_chk_job, run_attempt=9)], "invalid or failing job"),
            ("job wrong head_sha", {}, [dict(good_chk_job, head_sha=self.main_sha)], "invalid or failing job"),
            ("failing sibling job", {}, [good_chk_job, dict(good_chk_job, id=903, name="carry", conclusion="failure")],
             "invalid or failing job"),
            ("duplicate check job", {}, [good_chk_job, dict(good_chk_job, id=902)], "conflicts with live check job"),
            ("carried step", {}, [dict(good_chk_job, steps=[{"name": "the previous head's green, carried"}])],
             "carried surrogate"),
            ("malformed steps", {}, [dict(good_chk_job, steps="bad")], "malformed steps"),
        ]:
            with self.subTest(bad_check_snap=label):
                s_bad_chk = self.make_resolved_summary(
                    obs_runs={"900:1": {"run": dict(good_chk_run, **r_patch), "jobs": jobs_val}},
                )
                with self.assertRaisesRegex(self.ci_build.Unknown, msg):
                    self.ci_build.resolve_red_context(self.make_hub(), self.repo, s_bad_chk)

        # 7. Supplied pr_runs[child_name]["jobs"] rejects nonexistent live job names and jobs absent from snapshot.
        with self.assertRaisesRegex(self.ci_build.Unknown, "conflict with live attempt jobs"):
            self.ci_build.resolve_red_context(
                self.make_hub(), self.repo, summary,
                pr_runs={"suite (wharf-runs-jobs)": {
                    "run_id": self.LINUX_RUN_ID, "job_id": self.CHILD_JOB_1,
                    "jobs": ["suite (wharf-runs-jobs)", "suite (nonexistent)"],
                }},
            )
        s_cap_snap = self.make_resolved_summary(
            obs_runs={
                "1002:1": {
                    "run": {"id": 1002, "run_number": 20, "run_attempt": 1, "event": "pull_request",
                            "path": ".github/workflows/check-linux.yml", "head_sha": self.head_sha,
                            "repository": {"full_name": self.SLUG}, "head_repository": {"full_name": self.SLUG},
                            "status": "completed", "conclusion": "failure"},
                    "jobs": [
                        {"id": self.CHILD_JOB_1, "run_id": 1002, "run_attempt": 1,
                         "name": "suite (wharf-runs-jobs)", "conclusion": "failure"},
                    ],
                },
            },
        )
        with self.assertRaisesRegex(self.ci_build.Unknown, "conflict with captured run snapshot"):
            self.ci_build.resolve_red_context(
                self.make_hub(), self.repo, s_cap_snap,
                pr_runs={"suite (wharf-runs-jobs)": {
                    "run_id": self.LINUX_RUN_ID, "job_id": self.CHILD_JOB_1,
                    "jobs": ["suite (wharf-runs-jobs)", "gather"],
                }},
            )


if __name__ == "__main__":
    unittest.main()
