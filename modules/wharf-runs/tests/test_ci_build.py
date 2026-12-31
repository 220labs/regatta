#!/usr/bin/env python3
"""park-wakes-redo S48: validate a build's frozen CI summary at A (bin/ci_build.py).

Exercises S19's real capture/read path, check_compare.Run.read, contract and coverage reconciliation at A and O,
summary target parsing, refusals and unchanged local refusals (whole_line, judge, main_red.stands). No network.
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


class CiBuildSummary(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
