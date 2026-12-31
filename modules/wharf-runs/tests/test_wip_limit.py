#!/usr/bin/env python3
"""Per-repo work-in-progress limit (wharf-runs/wip-limit) regressions, isolated in scratch dirs."""
import contextlib
from contextlib import redirect_stderr
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import pty
import stat
import subprocess
import sys
import tempfile
import time
from typing import Any, Optional
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True

UNATTENDED_VARS = (
    "CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED",
    "WEEKLY_RUN", "SKIPPER_SCOPE", "REGATTA_DOOR", "DISPATCH_SHIP", "DISPATCH_PLAN",
    "DISPATCH_DEPTH", "DISPATCH_LABEL", "DISPATCH_WIP_ATTENDED", "DISPATCH_WIP_UNATTENDED",
    "DISPATCH_WIP_NEXT", "DISPATCH_WIP_AT_DEFAULT", "CLAUDECODE", "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "CODEX_SESSION_ID", "CODEX_THREAD_ID",
    "AGY_SESSION_ID", "AGY_CLI", "GEMINI_SESSION_ID", "GEMINI_CLI",
    "PLAN_NO_GH", "CLAUDE_HOOK_NO_GITHUB", "GH_TOKEN", "GITHUB_TOKEN",
)


def load_mod(name: str, path: Path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def run_reparented(cmd: list, env: dict, timeout: int = 30) -> subprocess.CompletedProcess:
    """Run CMD reparented to init (ppid 1) so outer agent-CLI ancestors do not leak into ps checks."""
    helper = (
        "import json, os, subprocess, sys\n"
        "cmd, out_path = json.loads(sys.argv[1]), sys.argv[2]\n"
        "if os.fork() > 0:\n"
        "    os._exit(0)\n"
        "os.setsid()\n"
        "if os.fork() > 0:\n"
        "    os._exit(0)\n"
        "r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=%d)\n"
        "tmp = out_path + '.tmp'\n"
        "open(tmp, 'w').write(json.dumps({'rc': r.returncode, 'out': r.stdout, 'err': r.stderr}))\n"
        "os.replace(tmp, out_path)\n"
        "os._exit(0)\n" % timeout
    )
    with tempfile.TemporaryDirectory() as td:
        out_path = os.path.join(td, "res.json")
        subprocess.run([sys.executable, "-B", "-c", helper, json.dumps(cmd), out_path],
                       env=env, stdin=subprocess.DEVNULL, check=True, timeout=10)
        import time
        deadline = time.monotonic() + timeout + 5
        while not os.path.exists(out_path):
            if time.monotonic() > deadline:
                raise TimeoutError("reparented command timed out: %r" % (cmd,))
            time.sleep(0.05)
        data = json.loads(Path(out_path).read_text())
        return subprocess.CompletedProcess(cmd, data["rc"], data["out"], data["err"])


def _scratch_dir() -> tempfile.TemporaryDirectory:
    tdir = "/tmp" if os.path.isdir("/tmp") and os.access("/tmp", os.W_OK) else None
    return tempfile.TemporaryDirectory(prefix="wr-wip-", dir=tdir)


class WipLimitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root_scratch = _scratch_dir()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        cls.own_config = load_mod("wip_own_config", cls.root / "modules/regatta/tests/own_config.py")
        cfg = Path(cls.root_scratch.name) / "config"
        (cfg / "wharf-runs").mkdir(parents=True)
        (cfg / "home").write_text(str(cls.root) + "\n")
        (cfg / "wharf-runs/host").write_text("alpha\n")
        for k in list(os.environ):
            if k.startswith(("CLAUDE", "DISPATCH")) or k in UNATTENDED_VARS:
                os.environ.pop(k, None)
        os.environ.update(
            REGATTA_CONFIG=str(cfg),
            HOME=cls.root_scratch.name,
            DISPATCH_HOST="alpha",
            GIT_AUTHOR_NAME="t",
            GIT_AUTHOR_EMAIL="t@t",
            GIT_COMMITTER_NAME="t",
            GIT_COMMITTER_EMAIL="t@t",
        )
        cls.own_config.own(cls.root_scratch.name, "test_wip_limit.py")
        cls.q = load_mod("wip_queue", cls.bin / "dispatch-queue")
        cls.holds = load_mod("wip_holds", cls.bin / "queue_holds.py")

    @classmethod
    def tearDownClass(cls):
        cls.root_scratch.cleanup()

    def setUp(self):
        old_stdin = sys.stdin
        self.addCleanup(setattr, sys, "stdin", old_stdin)
        sys.stdin = io.StringIO("")
        self.scratch = _scratch_dir()
        self.addCleanup(self.scratch.cleanup)
        self.uhome = Path(self.scratch.name) / "u"
        (self.uhome / "Library/LaunchAgents").mkdir(parents=True)
        self.config = Path(self.scratch.name) / "config"
        (self.config / "wharf-runs").mkdir(parents=True)
        (self.config / "live/wharf-runs").mkdir(parents=True)
        (self.config / "lighthouse").mkdir(parents=True)
        (self.config / "wharf").mkdir(parents=True)
        (self.config / "home").write_text(str(self.root) + "\n")
        (self.config / "wharf-runs/host").write_text("alpha\n")
        (self.config / "wharf-runs/hosts-sample").write_text("off\n")
        (self.config / "wharf-runs/features").write_text("alpha:finish-queue\n")
        (self.config / "lighthouse/ff-sweep").write_text("off\n")
        (self.config / "wharf/repos.json").write_text(json.dumps({"repos": {}, "scopes": {}}) + "\n")
        (self.uhome / ".claude/skills/finish").mkdir(parents=True)
        (self.uhome / ".claude/skills/finish/SKILL.md").write_text("")
        wordlist = Path(self.scratch.name) / "wordlist.txt"
        wordlist.write_text("zz-fixture-word\n")
        flc = Path(self.scratch.name) / "finish-launchctl"
        flc.write_text("#!/bin/sh\n[ \"$1\" = print ] || exit 64\nexit 0\n")
        flc.chmod(0o755)
        self.systemctl = Path(self.scratch.name) / "systemctl"
        self.systemctl.write_text(
            "#!/bin/sh\n[ \"$1 $2\" = \"--user is-system-running\" ] && [ \"$#\" = 2 ] || exit 1\necho running\n"
        )
        self.systemctl.chmod(0o755)
        self.gitconfig = Path(self.scratch.name) / "gitconfig"
        self.gitconfig.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        for k in list(os.environ):
            if k.startswith(("CLAUDE", "DISPATCH")) or k in UNATTENDED_VARS:
                os.environ.pop(k, None)
        os.environ.update(
            REGATTA_CONFIG=str(self.config),
            HOME=str(self.uhome),
            GIT_CONFIG_GLOBAL=str(self.gitconfig),
            DISPATCH_HOST="alpha",
            DISPATCH_DEFAULT_ON="",
            DISPATCH_MAX_RUNS="8",
            DISPATCH_WATCH_S="1",
            DISPATCH_QUEUE_PUT_PAUSE="0",
            HEADROOM_SAMPLE="60 0 0",
            WHARF_RUNS_LAUNCHCTL=str(flc),
            SYSTEMD_LAUNCHCTL_SYSTEMCTL=str(self.systemctl),
            HELLOWORLD_WORDLIST=str(wordlist),
        )
        self.own_config.own(self.scratch.name, "test_wip_limit.py")
        self.q.common.CONFIG = self.config
        self.q.common.PROJECTS = self.uhome / "projects"
        self.q.common._host = None
        self.q._WIP_COUNTS.clear()
        self.q._WIP_WARNED.clear()
        self.q._ANC.clear()
        self.base = self.config / self.q.WIP_LIMIT_KEY
        self.live = self.config / "live" / self.q.WIP_LIMIT_KEY

        self.launchctl = Path(self.scratch.name) / "launchctl"
        self.calls = Path(self.scratch.name) / "launchctl.calls"
        self.launchctl.write_text("#!/bin/sh\nprintf '%%s\\n' \"$*\" >> %s\nexit 0\n" % self.calls)
        self.launchctl.chmod(0o755)
        os.environ["DISPATCH_LAUNCHCTL"] = str(self.launchctl)

        self.gh_calls = Path(self.scratch.name) / "gh.calls"
        self.gh = Path(self.scratch.name) / "gh"
        self.write_gh(0)
        os.environ["DISPATCH_GH"] = str(self.gh)

    def write_gh(self, count=0, fail_msg="", raw_out=""):
        body = [
            "#!/usr/bin/env python3",
            "import json, sys",
            "open(%r, 'a').write(' '.join(sys.argv[1:]) + '\\n')" % str(self.gh_calls),
        ]
        if fail_msg:
            body += ["sys.stderr.write(%r + '\\n')" % fail_msg, "sys.exit(1)"]
        elif raw_out:
            body += ["sys.stdout.write(%r + '\\n')" % raw_out]
        else:
            body += ["print(json.dumps([{'number': i + 1} for i in range(%d)]))" % count]
        self.gh.write_text("\n".join(body) + "\n")
        self.gh.chmod(self.gh.stat().st_mode | stat.S_IXUSR)
        self.q._WIP_COUNTS.clear()
        self.q._WIP_WARNED.clear()

    def make_repo(self, name="steprepo", with_queue=True, parent: Path = None):
        projects = parent if parent is not None else (self.uhome / "projects")
        projects.mkdir(parents=True, exist_ok=True)
        origin = Path(self.scratch.name) / (name + "-origin.git")
        repo = projects / name
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", str(origin)], check=True)
        (repo / "README.md").write_text("hi\n")
        (repo / "docs").mkdir(parents=True, exist_ok=True)
        (repo / "docs/plan.md").write_text(
            "# Plan\n\nStatus: building\n\n## Action plan\n\n"
            "- **S1 — first step** · status: not started\n"
            "- **S2 — second step** · status: not started\n"
            "- **S3 — third step** · status: not started\n"
            "- **S4 — fourth step** · status: not started\n"
            "- **S5 — fifth step** · status: not started\n"
        )
        subprocess.run(["git", "-C", str(repo), "add", "README.md", "docs/plan.md"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "-u", "origin", "main"], check=True)
        if with_queue:
            qbare = Path(self.scratch.name) / "queue.git"
            if not qbare.exists():
                subprocess.run(["git", "init", "-q", "--bare", str(qbare)], check=True)
            (self.config / "wharf-runs/queue-repo").write_text(str(qbare) + "\n")
        return repo, origin

    def seed_branch(self, repo: Path, topic: str, brief_text: str, subject: str = "Seed: step", extra_file: bool = False) -> str:
        branch = "claude/alpha/2026-11-25-%s" % topic
        subprocess.run(["git", "-C", str(repo), "checkout", "-qb", branch, "main"], check=True)
        hdir = repo / "docs/handoff"
        hdir.mkdir(parents=True, exist_ok=True)
        (hdir / ("2026-11-25-%s.md" % topic)).write_text(brief_text)
        subprocess.run(["git", "-C", str(repo), "add", "docs/handoff"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", subject], check=True)
        if extra_file:
            (repo / "work.txt").write_text("done\n")
            subprocess.run(["git", "-C", str(repo), "add", "work.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-qm", "work"], check=True)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "-u", "origin", branch], check=True)
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], check=True)
        return branch

    def clean_env(self, **extra) -> dict:
        env = {
            k: v for k, v in os.environ.items()
            if not k.startswith(("CLAUDE", "DISPATCH")) and k not in UNATTENDED_VARS
        }
        env.update(
            HOME=str(self.uhome),
            REGATTA_CONFIG=str(self.config),
            GIT_CONFIG_GLOBAL=str(self.gitconfig),
            DISPATCH_HOST="alpha",
            DISPATCH_DEFAULT_ON="",
            DISPATCH_MAX_RUNS="8",
            DISPATCH_WATCH_S="1",
            DISPATCH_QUEUE_PUT_PAUSE="0",
            HEADROOM_SAMPLE="60 0 0",
            DISPATCH_LAUNCHCTL=str(self.launchctl),
            SYSTEMD_LAUNCHCTL_SYSTEMCTL=str(self.systemctl),
            DISPATCH_GH=str(self.gh),
            ACCOUNTS_FILE=str(Path(self.scratch.name) / "no-accounts.json"),
        )
        for k, v in extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = str(v)
        return env

    def argv_shim(self) -> tuple:
        """(PATH, wip_calls): a python3 first on PATH that logs its arguments, and a reader of the `wip-limit` ones."""
        shim = Path(tempfile.mkdtemp(dir=self.scratch.name))
        log = shim / "argv"
        log.write_text("")
        (shim / "python3").write_text(
            "#!/bin/sh\nprintf '%%s\\n' \"$*\" >> '%s'\nexec '%s' \"$@\"\n" % (log, sys.executable))
        (shim / "python3").chmod(0o755)
        # dispatch puts the home's own bin, then Homebrew's folders, ahead of the PATH it was given: a Mac's python3
        # there would hide the shim, so the fixture home's own bin holds it too
        home_py = self.uhome / ".local/bin/python3"
        home_py.parent.mkdir(parents=True, exist_ok=True)
        home_py.unlink(missing_ok=True)
        home_py.symlink_to(shim / "python3")

        def wip_calls() -> list:
            return [x.split(" wip-limit ", 1)[1] for x in log.read_text().splitlines() if " wip-limit " in x]

        return "%s:%s" % (shim, os.environ["PATH"]), wip_calls

    def ctx_args(self):
        return ["--host", "alpha", "--cap", "3", "--jobbin", "/bin/true",
                "--prefix", "test.wip", "--launchctl", str(self.launchctl)]

    def test_brief_step_definition(self):
        is_step = self.q.is_design_step_brief
        self.assertTrue(is_step("Task: Build S5 of docs/imessage-rig-2026-11-25.md\nSteps: S5 of docs/imessage-rig-2026-11-25.md\n"))
        self.assertTrue(is_step("Task: Build S4 of regatta docs/crew-design-2026-10-18.md\nTier: worker\n"))
        self.assertTrue(is_step("Task: build lookout-realtime S7, the take, from docs/lookout-realtime-2026-11-20.md.\n"))
        self.assertTrue(is_step("Task: Build step S9 of `docs/overhead-roi-2026-11-16.md` (\"trim advise\").\n"))
        self.assertTrue(is_step("Task: Wire helper\nDo: run `python3 modules/keel/bin/keel step docs/plan.md S2 done --stamp`\n"))
        self.assertTrue(is_step("Task: Wire helper\nDo: do not push; run `python3 modules/keel/bin/keel step docs/plan.md S2 done --stamp`\n"))
        self.assertTrue(is_step("Task: Wire helper\nDo: ensure no regressions and run `keel step docs/plan.md S2 done`\n"))
        # Negated keel step, quoted thread, fenced code (including single-line triple-backtick spans and 4-backtick outer fences),
        # plain task, PR landing, requeue and fix rounds are NOT new design steps.
        self.assertFalse(is_step("Task: Fix bug\nDo not run `keel step docs/plan.md S2 done`.\n"))
        self.assertFalse(is_step("Task: Fix bug\nDo not run `python3 modules/keel/bin/keel step docs/plan.md S2 done`.\n"))
        self.assertFalse(is_step("Task: Plain bugfix\n\n```sh\nkeel step docs/plan.md S2 done\n```\n"))
        self.assertFalse(is_step("Steps: S1 of docs/plan.md\n\n```cmd``` runs the check\n\n## Fix round 1\nFix it.\n"))
        self.assertFalse(is_step("# Bugfix\n\n````markdown\n```sh\necho hi\n```\nSteps: S1 of docs/plan.md\n````\n"))
        self.assertFalse(is_step("Task: Plain bugfix\n> Steps: S2 of docs/plan.md\n"))
        self.assertFalse(is_step("Task: Review thread\nThe threads, as the lookout read them:\nSteps: S2 of docs/plan.md\n"))
        self.assertFalse(is_step("Task: Build a standalone helper in dispatch.\nWhy: answered D6-A of docs/mega-tidy.md.\n"))
        self.assertFalse(is_step("Task: Land org/repo#99. Rebase and run /finish.\nWhy: docs/mega-tidy.md S1.\n"))
        self.assertFalse(is_step("Task: Restart and land org/repo#77.\n"))
        self.assertFalse(is_step("Steps: S2 of docs/plan.md\n\n## Fix round 1\nFix the finding.\n"))
        self.assertFalse(is_step("Steps: S2 of docs/plan.md\n\n## Build fix round\nFix S2 finding.\n"))
        self.assertFalse(is_step("# topic — fix round after landing review\nSteps: S2 of docs/plan.md\n"))
        self.assertFalse(is_step("Steps: S2 of docs/plan.md\n\n## Continue from here\nRequeued.\n"))

    def test_limit_key_round_trip_and_overrides(self):
        lim_mod = load_mod("wip_regatta_limit", self.root / "modules/regatta/libexec/limit")
        lim_mod.common.CONFIG = self.config
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = lim_mod.main(["get", "wharf-runs/wip-limit"])
        self.assertEqual(rc, 0)
        self.assertIn("15", buf.getvalue())
        self.assertEqual(self.q.wip_limit(), 15)

        # 0 or unset means default 15, and passes regatta limit set's trial read.
        for val, exp_default, exp_repo, exp_other in (
            ("0", 15, 15, 15),
            ("20", 20, 20, 20),
            ("20,steprepo=6", 20, 6, 20),
            ("steprepo=25", 15, 25, 15),
            ("steprepo=0", 15, 15, 15),
        ):
            with self.subTest(val=val):
                rc = lim_mod.main(["set", "wharf-runs/wip-limit", val, "--on", "alpha", "--over", "--why", "test limit value"])
                self.assertEqual(rc, 0)
                self.assertEqual(self.q.wip_limit(), exp_default)
                self.assertEqual(self.q.wip_limit("steprepo"), exp_repo)
                self.assertEqual(self.q.wip_limit("otherrepo"), exp_other)

        # Live layer replaces comment-only or malformed base file whole without error, and comment-only base alone reads as unset.
        self.live.unlink(missing_ok=True)
        self.base.write_text("# comment only\n   \n")
        self.assertEqual(self.q.wip_limit_read(), (None, {}, "", None))
        self.assertEqual(self.q.wip_limit("steprepo"), 15)
        self.live.write_text("25\n")
        self.assertEqual(self.q.wip_limit_read(), (25, {}, "25", None))
        self.assertEqual(self.q.wip_limit("steprepo"), 25)
        self.base.write_text("malformed!\n")
        self.assertEqual(self.q.wip_limit_read(), (25, {}, "25", None))
        rc = lim_mod.main(["set", "wharf-runs/wip-limit", "28", "--on", "alpha", "--over", "--why", "override bad base"])
        self.assertEqual(rc, 0)
        self.assertEqual(self.q.wip_limit("steprepo"), 28)

        # Multi-line overlay formatting (one word per line) reads identically.
        self.live.unlink(missing_ok=True)
        self.base.write_text("22\nsteprepo=8\n")
        self.assertEqual(self.q.wip_limit("steprepo"), 8)
        self.assertEqual(self.q.wip_limit("otherrepo"), 22)

        # Invalid values exit 2 on --trial so regatta limit set refuses them.
        for bad in ("abc", "-3", "03", "10,20", "steprepo=5,steprepo=6", ","):
            with self.subTest(bad=bad):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    rc = lim_mod.main(["set", "wharf-runs/wip-limit", bad, "--on", "alpha", "--over", "--why", "bad syntax"])
                self.assertEqual(rc, 2)

        self.base.write_text("# comment only\n")
        rc = lim_mod.main(["unset", "wharf-runs/wip-limit", "--on", "alpha", "--over", "--why", "restore default"])
        self.assertEqual(rc, 0)
        self.assertEqual(self.q.wip_limit("steprepo"), 15)
        self.base.unlink(missing_ok=True)

    def test_new_step_over_limit_waits_and_starts_when_count_drops(self):
        repo, _ = self.make_repo("steprepo", with_queue=True)
        step_b = self.seed_branch(repo, "plan-s1", "Task: Build S1 of docs/plan.md\nSteps: S1 of docs/plan.md\n")
        self.write_gh(16)

        # Direct unattended dispatch over the limit queues the entry (does not claim/start it) in the cap's waiting words.
        r = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo)],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("held: steprepo has 16 open PRs (limit 15)", r.stdout)
        self.assertIn("the next step waits for a run to end", r.stdout)
        self.assertFalse(self.calls.exists() and "dispatch.steprepo" in self.calls.read_text())

        # `dispatch --queue` and `list --json` and `queue_holds` show the held reason.
        ql = subprocess.run(
            ["bash", str(self.bin / "dispatch"), "--queue"],
            env=self.clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(ql.returncode, 0)
        self.assertIn("held: steprepo has 16 open PRs (limit 15)", ql.stdout)

        qj = subprocess.run(
            ["bash", str(self.bin / "dispatch"), "--queue", "--json"],
            env=self.clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )
        entries = json.loads(qj.stdout)["entries"]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["state"], "queued")
        self.assertEqual(entries[0]["wip_hold"], "held: steprepo has 16 open PRs (limit 15)")

        h = self.holds.Holds(self.bin / "dispatch-queue")
        self.assertIn("held: steprepo has 16 open PRs (limit 15)", h.why(str(repo), step_b) or "")

        # While still at 16 (> 15), a cron/sweep seed start (no session above it) also queues held, and claim calls `gh` once.
        step_b2 = self.seed_branch(repo, "plan-s2", "Task: Build S2 of docs/plan.md\nSteps: S2 of docs/plan.md\n")
        run_reparented(["bash", str(self.bin / "dispatch"), step_b2, "--repo", str(repo)], env=self.clean_env())
        self.gh_calls.unlink(missing_ok=True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.q.main(["claim", *self.ctx_args()]), 0)
        self.assertEqual(out.getvalue().strip(), "")
        gh_lines = self.gh_calls.read_text().splitlines() if self.gh_calls.exists() else []
        self.assertEqual(len(gh_lines), 1, gh_lines)

        # Once open PRs drop to the limit (15 <= 15), the next claim starts both queued steps!
        self.write_gh(15)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.q.main(["claim", *self.ctx_args()]), 0)
        self.assertIn("claimed fleet:steprepo--plan-s1", out.getvalue())
        self.assertIn("claimed fleet:steprepo--plan-s2", out.getvalue())

        # `--next` over the limit also stays queued in the cap's waiting words; fire-time gate returns a claimed
        # entry to queued (without 1-hour skip) if open PRs rose after claim.
        self.write_gh(17)
        next_b = self.seed_branch(repo, "plan-s3", "Task: Build S3 of docs/plan.md\nSteps: S3 of docs/plan.md\n")
        r_next = subprocess.run(
            ["bash", str(self.bin / "dispatch"), next_b, "--next", "--repo", str(repo)],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_next.returncode, 0, r_next.stderr + r_next.stdout)
        self.assertIn("held: steprepo has 17 open PRs (limit 15)", r_next.stdout)
        self.assertIn("the next step waits for a run to end", r_next.stdout)

        # Claim when count drops to 15, then raise count to 19 before the claimed job fires -> queued again, held.
        self.write_gh(15)
        out = io.StringIO()
        # a slow runner's detached waiter of the --next put can hold the cap's last slot for one claim (check-linux,
        # the wip-limit fix round 1: claimable, yet the claim took nothing): claim again while the entry stays queued
        for _ in range(10):
            with contextlib.redirect_stdout(out):
                self.assertEqual(self.q.main(["claim", *self.ctx_args()]), 0)
            qj2 = subprocess.run(
                ["bash", str(self.bin / "dispatch"), "--queue", "--json"],
                env=self.clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
            )
            s3_ent = next(x for x in json.loads(qj2.stdout)["entries"] if x["topic"] == "plan-s3")
            if s3_ent["state"] != "queued" or self.q.claimable(s3_ent, "alpha", fleet=True) is not None:
                break
            time.sleep(2)
        # this claim, or one a detached kick or waiter of the --next put made once the count dropped (a slow CI runner
        # met that order twice): either way a claim took the step at the limit
        logs = Path(self.uhome, "Library/Logs/claude-weekly")
        try:
            why_here = self.q.claimable(s3_ent, "alpha", fleet=True)
        except Exception as x:   # the case's own diagnosis: any answer is the evidence
            why_here = "%s: %s" % (type(x).__name__, x)
        diag = "entry %r\nclaimable here: %r\n" % (s3_ent, why_here) + out.getvalue() + "".join("\n== %s\n%s" % (f.name, f.read_text()[-3000:])
                                        for f in sorted(logs.glob("*")) if f.is_file() and f.suffix in (".log", ".jsonl"))
        self.assertEqual(s3_ent["state"], "claimed", diag)
        self.write_gh(19)
        flog = Path(self.scratch.name) / "fire.log"
        r_fire = subprocess.run(
            ["bash", str(self.bin / "dispatch"), next_b, "--repo", str(repo), "--from-queue", s3_ent["qid"]],
            env=self.clean_env(DISPATCH_LABEL=s3_ent["job"], DISPATCH_LOG=str(flog)),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_fire.returncode, 1)
        self.assertIn("queued again: held: steprepo has 19 open PRs (limit 15)", flog.read_text())
        rows = [json.loads(x) for x in flog.with_name("attempts.jsonl").read_text().splitlines()]
        self.assertEqual([(r["event"], r.get("outcome"), r.get("gate"), r["store"]) for r in rows],
                         [("attempt", None, None, "fleet"), ("failed", "refused", "wip-limit", "fleet")], "queue-root-cause S18")
        qj3 = subprocess.run(
            ["bash", str(self.bin / "dispatch"), "--queue", "--json"],
            env=self.clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )
        s3_back = next(x for x in json.loads(qj3.stdout)["entries"] if x["topic"] == "plan-s3")
        self.assertEqual(s3_back["state"], "queued")
        self.assertEqual(s3_back["wip_hold"], "held: steprepo has 19 open PRs (limit 15)")
        self.assertEqual(s3_back.get("refused_by") or {}, {})

    def test_under_limit_fix_round_finish_attended_and_unreadable_start(self):
        repo, _ = self.make_repo("steprepo", with_queue=True)
        self.write_gh(25)

        # 1. Fix round over the limit starts unattended.
        fix_b = self.seed_branch(
            repo, "fix-s1",
            "Steps: S1 of docs/plan.md\n\n## Fix round 1\nFix the review finding.\n",
        )
        r_fix = subprocess.run(
            ["bash", str(self.bin / "dispatch"), fix_b, "--repo", str(repo)],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_fix.returncode, 0, r_fix.stderr + r_fix.stdout)
        self.assertIn("started from the queue:", r_fix.stdout)

        # 2. Finish (`kind: finish`) over the limit starts unattended.
        fin_b = self.seed_branch(repo, "land-s1", "Steps: S1 of docs/plan.md\n")
        tip = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "refs/heads/" + fin_b], text=True).strip()
        fin_rights = json.dumps({"by": "sweep", "rule": "C", "merge": False, "hold": False, "from": "alpha"})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = self.q.main([
                "enqueue", "--kind", "finish", "--repo", str(repo), "--branch", fin_b,
                "--tip", tip, "--finish", fin_rights, "--claim", *self.ctx_args(),
            ])
        self.assertEqual(rc, 0)
        enq = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertEqual(enq["claimed"], [enq["qid"]])

        # 3. Typed (attended) dispatch over the limit starts — across Claude, Codex, Antigravity/Gemini, pty, and fired
        #    `--at` one-shot plists (`DISPATCH_DEPTH=1` + `DISPATCH_WIP_ATTENDED=1`), including replacing a held entry.
        att_b = self.seed_branch(repo, "att-s3", "Steps: S3 of docs/plan.md\n")
        r_held = run_reparented(["bash", str(self.bin / "dispatch"), att_b, "--repo", str(repo)], env=self.clean_env())
        self.assertIn("held: steprepo has 25 open PRs (limit 15)", r_held.stdout)

        r_sess = subprocess.run(
            ["bash", str(self.bin / "dispatch"), att_b, "--repo", str(repo)],
            env=self.clean_env(AGY_SESSION_ID="agy-01234567"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_sess.returncode, 0, r_sess.stderr + r_sess.stdout)
        self.assertIn("started from the queue:", r_sess.stdout)

        self.q._ANC[:] = [[(99, "launchd")]]
        try:
            for var, val in (("CODEX_THREAD_ID", "th-1"), ("AGY_CLI", "1"), ("GEMINI_SESSION_ID", "gm-1"), ("GEMINI_CLI", "1")):
                os.environ[var] = val
                try:
                    self.assertEqual(self.q.is_unattended_new_step(str(repo), att_b), (True, False, True), var)
                finally:
                    os.environ.pop(var, None)
        finally:
            self.q._ANC.clear()

        # Fired one-shot plist scheduled from an attended session (`DISPATCH_DEPTH=1` + `DISPATCH_WIP_ATTENDED=1`) starts!
        at_b = self.seed_branch(repo, "at-att", "Steps: S3 of docs/plan.md\n")
        at_log = Path(self.scratch.name) / "at-fire.log"
        r_at_fire = subprocess.run(
            ["bash", str(self.bin / "dispatch"), at_b, "--repo", str(repo)],
            env=self.clean_env(
                DISPATCH_LABEL="test.wip.dispatch.steprepo.at-att.202611261200",
                DISPATCH_DEPTH="1",
                DISPATCH_WIP_ATTENDED="1",
                DISPATCH_LOG=str(at_log),
            ),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_at_fire.returncode, 0, r_at_fire.stderr + r_at_fire.stdout + (at_log.read_text() if at_log.exists() else ""))
        self.assertIn("claimed here, started by its own job", at_log.read_text())

        pty_b = self.seed_branch(repo, "pty-s4", "Steps: S4 of docs/plan.md\n")
        mfd, sfd = pty.openpty()
        try:
            r_pty = subprocess.run(
                ["bash", str(self.bin / "dispatch"), pty_b, "--repo", str(repo)],
                env=self.clean_env(), stdin=sfd, capture_output=True, text=True, timeout=30,
            )
        finally:
            os.close(mfd)
            os.close(sfd)
        self.assertEqual(r_pty.returncode, 0, r_pty.stderr + r_pty.stdout)
        self.assertIn("started from the queue:", r_pty.stdout)

        # 4. Unreadable open-PR count prints one stderr line and lets the step go (fail open).
        self.write_gh(fail_msg="gh auth missing")
        unread_b = self.seed_branch(repo, "unread-s5", "Steps: S5 of docs/plan.md\n")
        r_unread = subprocess.run(
            ["bash", str(self.bin / "dispatch"), unread_b, "--repo", str(repo)],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_unread.returncode, 0, r_unread.stderr + r_unread.stdout)
        self.assertIn("started from the queue:", r_unread.stdout)
        warn_lines = [ln for ln in r_unread.stderr.splitlines() if "wip-limit could not count open PRs" in ln]
        self.assertEqual(len(warn_lines), 1, r_unread.stderr)
        self.assertIn("letting the step go", warn_lines[0])

    def test_build_review_round_1(self):
        """The wip-limit build review's round 1: what it confirmed, each held to its fix."""
        q = self.q
        # a pick-up of an open pull request and a step's finish or completion are work under way, never a new step
        self.assertFalse(q.is_design_step_brief(
            "Task: PR #1069 open: finish it — its last build failed the check (engine-room S5); docs/engine-room-2026-11-02.md\n"))
        self.assertFalse(q.is_design_step_brief("Task: Finish S4 of docs/plan.md\n"))
        self.assertFalse(q.is_design_step_brief("Task: Complete step S11 of docs/plan.md\n"))
        self.assertTrue(q.is_design_step_brief("Task: Build S4 of docs/plan.md\n"))
        # a started ledger job put back (a settle that goes on, a wake) is no new step
        for f, v in (("continue", True), ("woke", {"wake": "ci"}), ("vendor_wake", "ci green")):
            self.assertFalse(q.entry_wip_step({"wip_step": True, f: v}), f)
        self.assertTrue(q.entry_wip_step({"wip_step": True}))
        # the hold names a repo every reader reads, whatever the folder's characters
        self.assertTrue(q.is_wip_hold("held: %s has 16 open PRs (limit 15)" % q._wip_name(Path("/x/c++ lib"))))
        # an uncloned repo inside a git-tracked folder counts no PRs of that folder
        enc = Path(self.scratch.name) / "enc"
        (enc / ".git").mkdir(parents=True)
        self.assertEqual(q._wip_repo_root(str(enc / "projects/notcloned")), enc / "projects/notcloned")
        # a ledger entry's fire-time WIP hold is stored by its settle op, as the plain refuse op stores it
        import argparse
        hold = "held: steprepo has 16 open PRs (limit 15)"
        ra = argparse.Namespace(why=hold, cls=None, code=None, wait_s=0, host_failure=False, start_held=True,
                                skip_hour=False, refused_at=None)
        op, _ = q._refused_settle_op(ra, "steprepo--x", {"job_id": "j" * 32, "state": "claimed", "wip_unjudged": "unattended"},
                                  "alpha", {"state": "claimed"})
        flds = op.get("fields") or {}
        self.assertEqual((flds.get("wip_step"), flds.get("wip_hold"), "wip_unjudged" in flds, flds.get("wip_unjudged")),
                         (True, hold, True, None), op)
        # pickup's and keel's typed --next is the owner's start: over the limit it goes; unattended, it waits
        repo, _ = self.make_repo("steprepo", with_queue=True)
        self.write_gh(16)
        door_b = self.seed_branch(repo, "door-s3", "Steps: S3 of docs/plan.md\n")
        r_door = subprocess.run(
            ["bash", str(self.bin / "dispatch"), door_b, "--next", "--repo", str(repo)],
            env=self.clean_env(REGATTA_DOOR="pickup", CLAUDE_CODE_SESSION_ID="0123abcd-0000-4000-8000-000000000000",
                               DISPATCH_NEXT_WAIT="2"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertNotIn("open PRs (limit 15)", r_door.stdout + r_door.stderr)
        door_u = self.seed_branch(repo, "door-s4", "Steps: S4 of docs/plan.md\n")
        r_door_u = subprocess.run(
            ["bash", str(self.bin / "dispatch"), door_u, "--next", "--repo", str(repo)],
            env=self.clean_env(REGATTA_DOOR="pickup", REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch",
                               DISPATCH_NEXT_WAIT="2"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
        )
        self.assertIn("held: steprepo has 16 open PRs (limit 15)", r_door_u.stdout + r_door_u.stderr)
        qj = subprocess.run(["bash", str(self.bin / "dispatch"), "--queue", "--json"], env=self.clean_env(),
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
        by = {x["topic"]: x for x in json.loads(qj.stdout)["entries"]}
        self.assertFalse(by.get("door-s3", {}).get("wip_step"), qj.stdout)
        self.assertTrue(by["door-s4"].get("wip_step"), qj.stdout)

    def test_build_review_round_2(self):
        """The wip-limit build review's round 2: what it confirmed, each held to its fix."""
        q = self.q
        # a Task line names a step only as keel does (a capital S) of a docs/ design doc: no TODO id, no other .md
        for t in ("Task: Fix issue [lookout-main-doc]: the S3 Save on a doc in AGENTS.md\n",
                  "Task: Update CHANGELOG.md for S4's rename\n",
                  "Task: Review docs/x.md S5's findings and file them in TODO.md\n",
                  "Task: close TODO.md \u005bhelm-s5] by wiring the board view\n"):
            self.assertFalse(q.is_design_step_brief(t), t)
        for t in ("Task: measure S9 of docs/stuck-ships-2026-10-31.md.\n",
                  "Task: Build step S2 of `docs/overhead-roi-2026-11-16.md`\n",
                  "Task: Build the next open step of docs/never-block-redesign-2026-11-24.md's action plan (S1\n",
                  # "fix round" names a fix round only at the Task's head
                  "Task: add a counter for each fix round to the ledger\nSteps: S3 of docs/rounds.md\n"):
            self.assertTrue(q.is_design_step_brief(t), t)
        self.assertFalse(q.is_design_step_brief("Task: the landing's fix round\nSteps: S3 of docs/rounds.md\n"))
        # a step's own --next starts its own vendor retry count: a carried one read as work under way
        t0, k = q.now(), "steprepo--step"
        cur = {"id": "a" * 32, "key": k, "repo": "steprepo", "branch": "claude/alpha/2026-11-25-step", "topic": "step",
               "state": "running", "priority": "normal", "queued_at": t0 - 900, "put_at": t0 - 900, "event_at": t0 - 900,
               "by": "sess-s3", "from": "alpha", "session": "sess-s3", "running_on": "alpha", "claimed_by": "alpha",
               "started": t0 - 600, "args": [], "env": {"DISPATCH_ARM": "codex"}, "mode": "", "account": "",
               "attempts": 1, "vendor_retries": 1, "wip_step": False}
        new = dict(cur, id="b" * 32, state="queued", queued_at=t0, put_at=t0, event_at=t0, session="", attempts=0,
                   env={"DISPATCH_ARM": "claude"}, wip_step=True, wip_hold="held: steprepo has 20 open PRs (limit 15)")
        for f in ("running_on", "claimed_by", "started", "vendor_retries"):
            new.pop(f)
        entries = {k: dict(cur)}
        q.apply_op(entries, {"op": "put", "key": k, "entry": dict(new), "at": t0, "host": "alpha", "guard": "sess-s3",
                             "next_start": True})
        self.assertNotIn("vendor_retries", entries[k])
        self.assertTrue(q.entry_wip_step(entries[k]))
        # an entry's repo word is PROJECTS's, never a same-named folder in the caller's cwd
        repo, _ = self.make_repo("steprepo", with_queue=True)
        other = Path(self.scratch.name) / "elsewhere"
        (other / "steprepo" / ".git").mkdir(parents=True)
        old = os.getcwd()
        os.chdir(other)
        try:
            self.assertEqual(q._wip_repo_root("steprepo"), q._wip_repo_root(str(repo)))
        finally:
            os.chdir(old)
        # a listing never asks GitHub: the count a decision noted, else the entry's stored hold
        self.write_gh(16)
        self.assertEqual(q.open_pr_count(str(repo))[0], 16)
        q._WIP_COUNTS.clear()
        self.write_gh(fail_msg="must not be asked")
        e = {"repo": str(repo), "wip_step": True, "state": "queued", "branch": "claude/alpha/2026-11-25-x"}
        self.assertEqual(q.wip_limit_hold(e, quiet=True), "held: steprepo has 16 open PRs (limit 15)")
        q._wip_seen_path().unlink()
        self.assertIsNone(q.wip_limit_hold(e, quiet=True))
        self.assertEqual(q.wip_limit_hold(dict(e, wip_hold="held: steprepo has 17 open PRs (limit 15)"), quiet=True),
                         "held: steprepo has 17 open PRs (limit 15)")
        q._WIP_COUNTS.clear()
        # the owner's typed --next (/todo's road) and door.py's child are attended; a run's own chained --next is not
        self.write_gh(16)
        for topic, extra in (("typed-s3", dict(CLAUDE_CODE_SESSION_ID="0123abcd-0000-4000-8000-000000000001")),
                             ("doorchild-s3", dict(REGATTA_DOOR="vault", CLAUDECODE="1"))):
            b = self.seed_branch(repo, topic, "Steps: S3 of docs/plan.md\n")
            r = subprocess.run(["bash", str(self.bin / "dispatch"), b, "--next", "--repo", str(repo)],
                               env=self.clean_env(DISPATCH_NEXT_WAIT="2", **extra),
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
            self.assertNotIn("open PRs (limit 15)", r.stdout + r.stderr, topic)
        chain_b = self.seed_branch(repo, "chain-s4", "Steps: S4 of docs/plan.md\n")
        r = subprocess.run(["bash", str(self.bin / "dispatch"), chain_b, "--next", "--repo", str(repo)],
                           env=self.clean_env(DISPATCH_NEXT_WAIT="2", DISPATCH_DEPTH="1", CLAUDE_UNATTENDED="dispatch",
                                              REGATTA_UNATTENDED="dispatch",
                                              CLAUDE_CODE_SESSION_ID="0123abcd-0000-4000-8000-000000000002"),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertIn("held: steprepo has 16 open PRs (limit 15)", r.stdout + r.stderr)

    def test_build_review_fix_round_1(self):
        """The wip-limit build review's fix round 1: what its verifier confirmed, each held to its fix."""
        q = self.q
        # a Task that leads with work on a started or finished step names no new step; a Steps: line still does
        for t in ("Task: Fix S4's finding in docs/x.md\n", "Task: Review S5 of docs/x.md and file findings\n",
                  "Task: Continue S7 of docs/charterer-2026-11-01.md\n", "Task: mark renders S4 done in docs/renders.md\n",
                  "Task: Fix every S1 and S2 in docs/principal-council-review-2026-10-28.md\n",
                  "Task: Amend S1 of docs/principal-council-isolation-2026-10-29.md\n",
                  "Task: the measurement in\n`docs/x.md` S3 of docs/y.md\n"):
            self.assertFalse(q.is_design_step_brief(t), t)
        for t in ("Task: Build S3 of docs/plan.md\n", "Task: Fixture S3 of docs/x.md\n",
                  "Task: Fix the reader\nSteps: S3 of docs/x.md\n"):
            self.assertTrue(q.is_design_step_brief(t), t)
        # a value the overlay wrote with its note one word a line reads as the value, a number in the note included
        for lines, want in ((["30", "#", "owner,", "2026-11-25"], (30, {})), (["30", "#", "was", "4"], (30, {})),
                            (["# the fleet's limit", "30"], (30, {})),
                            (["20", "#", "was", "4", "steprepo=40"], (20, {"steprepo": 40}))):
            bare, over, _, why = q._wip_tokens(lines)
            self.assertEqual((bare, over, why), want + (None,), lines)
        # a brief read from origin's tracking ref alone may be a fetch behind: the verdict waits for the fire's brief
        repo, origin = self.make_repo("steprepo", with_queue=True)
        b = self.seed_branch(repo, "remote-s3", "Steps: S3 of docs/plan.md\n")
        os.environ["REGATTA_UNATTENDED"] = "dispatch"
        try:
            self.assertEqual(q.is_unattended_new_step(str(repo), b), (True, True, True))
            subprocess.run(["git", "-C", str(repo), "branch", "-qD", b], check=True)
            self.assertEqual(q.is_unattended_new_step(str(repo), b), (False, False, False))
        finally:
            os.environ.pop("REGATTA_UNATTENDED", None)
        # door.py's dispatch child carries the attended mark: admit refused every unattended caller, and the child runs
        # with stdin closed and no session id, which dispatch alone cannot tell from a run's call
        ld = importlib.machinery.SourceFileLoader("door_t", str(self.bin / "door.py"))
        door = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
        ld.exec_module(door)
        seen = []

        def fake_run(cmd, **kw):
            seen.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        door.admit = lambda kind, argv, cwd: ("qz-sealed", str(repo), None)
        door.open_log = lambda repo_, kind: (None, None)
        door.summary = lambda *a: []
        old_env = os.environ.pop(door.DOOR_ENV, None)
        real_run = door.subprocess.run
        door.subprocess.run = fake_run
        try:
            self.assertEqual(door.run("dispatch", "/x/dispatch", [b, "--next", "--repo", str(repo)], cwd=str(repo)), 0)
        finally:
            door.subprocess.run = real_run
            if old_env is not None:
                os.environ[door.DOOR_ENV] = old_env
        self.assertEqual(seen[0][-2:], ["--wip-caller", "attended"], seen)

    def test_no_queue_direct_and_dry_run_roads(self):
        repo, origin = self.make_repo("steprepo", with_queue=False)
        step_b = self.seed_branch(repo, "direct-s1", "Task: Build S1 of docs/plan.md\nSteps: S1 of docs/plan.md\n")

        # Over the limit with no queue home: refuses in the cap's waiting words (exit 2).
        self.write_gh(18)
        r_over = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo)],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_over.returncode, 2)
        self.assertIn("held: steprepo has 18 open PRs (limit 15)", r_over.stderr)
        self.assertIn("the next step waits for a run to end", r_over.stderr)

        # `--dry-run` prints the held line when over the limit, and the go line with the count when under or attended.
        d_held = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo), "--on", "here", "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(d_held.returncode, 0, d_held.stderr + d_held.stdout)
        self.assertIn("DRY RUN: held: steprepo has 18 open PRs (limit 15)", d_held.stdout)
        self.assertNotIn("DRY RUN: would fetch", d_held.stdout)

        # Remote-only unfetched branch on `--dry-run` reports open PR count, limit, and unfetched note without fetching.
        other_clone = Path(self.scratch.name) / "pusher"
        subprocess.run(["git", "clone", "-q", str(origin), str(other_clone)], check=True)
        rem_b = "claude/beta/2026-11-25-remote-only"
        subprocess.run(["git", "-C", str(other_clone), "checkout", "-qb", rem_b, "main"], check=True)
        (other_clone / "docs/handoff").mkdir(parents=True, exist_ok=True)
        (other_clone / "docs/handoff/2026-11-25-remote-only.md").write_text("Steps: S2 of docs/plan.md\n")
        subprocess.run(["git", "-C", str(other_clone), "add", "docs/handoff"], check=True)
        subprocess.run(["git", "-C", str(other_clone), "commit", "-qm", "Seed: remote step"], check=True)
        subprocess.run(["git", "-C", str(other_clone), "push", "-q", "origin", rem_b], check=True)
        d_unfetched = subprocess.run(
            ["bash", str(self.bin / "dispatch"), rem_b, "--repo", str(repo), "--on", "here", "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(d_unfetched.returncode, 0, d_unfetched.stderr + d_unfetched.stdout)
        self.assertIn("DRY RUN: wip-limit: steprepo has 18 open PRs (limit 15); %s is not fetched locally yet" % rem_b,
                      d_unfetched.stdout)
        ref_chk = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + rem_b],
                                 capture_output=True)
        self.assertNotEqual(ref_chk.returncode, 0)

        # Peer `--on beta --dry-run` and `--fallback here` check wip-limit once (not twice).
        (self.config / "wharf-runs/ssh").write_text("beta:beta-box\n")
        ssh_stub = Path(self.scratch.name) / "ssh-stub"
        ssh_stub.write_text(
            "#!/bin/sh\n"
            "while [ \"$#\" -gt 2 ]; do shift; done\n"
            "[ \"${STUB_SSH_DOWN:-0}\" = 1 ] && exit 255\n"
            "exec /bin/sh -c \"$2\"\n"
        )
        ssh_stub.chmod(0o755)
        self.gh_calls.unlink(missing_ok=True)
        d_peer_held = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo), "--on", "beta", "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch", DISPATCH_SSH=str(ssh_stub)),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(d_peer_held.returncode, 0, d_peer_held.stderr + d_peer_held.stdout)
        self.assertEqual(d_peer_held.stdout.count("DRY RUN: held:"), 1, d_peer_held.stdout)
        self.assertNotIn("<plist", d_peer_held.stdout)
        self.assertEqual(len(self.gh_calls.read_text().splitlines()), 1)

        self.gh_calls.unlink(missing_ok=True)
        d_peer_fb = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo), "--on", "beta", "--fallback", "here", "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch",
                               DISPATCH_SSH=str(ssh_stub), STUB_SSH_DOWN="1"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(d_peer_fb.returncode, 0, d_peer_fb.stderr + d_peer_fb.stdout)
        self.assertEqual(d_peer_fb.stdout.count("DRY RUN: held:"), 1, d_peer_fb.stdout)
        self.assertEqual(len(self.gh_calls.read_text().splitlines()), 1)

        self.write_gh(4)
        self.gh_calls.unlink(missing_ok=True)
        d_peer_go = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo), "--on", "beta", "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch", DISPATCH_SSH=str(ssh_stub)),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(d_peer_go.returncode, 0, d_peer_go.stderr + d_peer_go.stdout)
        self.assertEqual(d_peer_go.stdout.count("DRY RUN: wip-limit go:"), 1, d_peer_go.stdout)
        self.assertIn("<plist", d_peer_go.stdout)
        self.assertEqual(len(self.gh_calls.read_text().splitlines()), 1)
        (self.config / "wharf-runs/ssh").unlink(missing_ok=True)

        d_go = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo), "--on", "here", "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(d_go.returncode, 0, d_go.stderr + d_go.stdout)
        self.assertIn("DRY RUN: wip-limit go: steprepo has 4 open PRs (limit 15)", d_go.stdout)
        self.assertIn("DRY RUN: would fetch", d_go.stdout)

        # Linked worktree under .claude folds to its main repo name (steprepo).
        wt = repo / ".claude" / "worktrees" / "wt-check"
        subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "-d", str(wt), "main"], check=True)
        d_wt = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(wt), "--on", "here", "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(d_wt.returncode, 0, d_wt.stderr + d_wt.stdout)
        self.assertIn("DRY RUN: wip-limit go: steprepo has 4 open PRs (limit 15)", d_wt.stdout)

        # Under the limit with no queue home: schedules the one-shot!
        r_under = subprocess.run(
            ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo)],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_under.returncode, 0, r_under.stderr + r_under.stdout)
        self.assertIn("scheduled ", r_under.stdout)

    def test_repo_resolution_refs_seed_diff_scoped_qid_and_reput(self):
        repo, origin = self.make_repo("steprepo", with_queue=True)
        self.base.write_text("15,steprepo=30\n")
        self.write_gh(20)

        # 1. Omitted `--repo` / `.` in `cwd=<projects>/steprepo` and relative checkout outside `PROJECTS`.
        old_cwd = os.getcwd()
        try:
            os.chdir(repo)
            self.assertEqual(self.q._wip_repo_root("."), repo.resolve())
            self.assertEqual(self.q.wip_limit(""), 30)
            self.assertEqual(self.q.wip_limit("."), 30)
            self.assertEqual(self.q.open_pr_count("."), (20, None))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(self.q.main(["wip-limit"]), 0)
            self.assertEqual(out.getvalue().strip(), "30")
        finally:
            os.chdir(old_cwd)

        outside = Path(self.scratch.name) / "outside"
        ext_repo, _ = self.make_repo("extrepo", with_queue=False, parent=outside)
        self.base.write_text("15,extrepo=12\n")
        ext_b = self.seed_branch(ext_repo, "ext-s1", "Steps: S1 of docs/plan.md\n")
        try:
            os.chdir(outside)
            self.assertEqual(self.q._wip_repo_root("extrepo"), ext_repo.resolve())
            self.assertEqual(self.q.wip_limit("extrepo"), 12)
            self.assertEqual(self.q.open_pr_count("extrepo"), (20, None))
            self.assertIn("Steps: S1", self.q.branch_brief_text("extrepo", ext_b) or "")
            self.assertTrue(self.q.is_seed_first_start("extrepo", ext_b))
        finally:
            os.chdir(old_cwd)

        # 2. Lagging local ref behind `origin/<branch>` reads `origin`'s `## Fix round` brief and code commit.
        lag_b = self.seed_branch(repo, "fixme", "Steps: S1 of docs/plan.md\n")
        seed_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "refs/heads/" + lag_b], text=True).strip()
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", lag_b], check=True)
        (repo / "feature.py").write_text("x = 1\n")
        (repo / "docs/handoff/2026-11-25-fixme.md").write_text("Steps: S1 of docs/plan.md\n\n## Fix round 1\nFix bug.\n")
        subprocess.run(["git", "-C", str(repo), "add", "feature.py", "docs/handoff/2026-11-25-fixme.md"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "fix round"], check=True)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", lag_b], check=True)
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], check=True)
        subprocess.run(["git", "-C", str(repo), "update-ref", "refs/heads/" + lag_b, seed_sha], check=True)
        self.assertEqual(self.q.is_unattended_new_step(str(repo), lag_b, next_start=True), (False, False, True))
        self.assertFalse(self.q.is_seed_first_start(str(repo), lag_b))

        # 3. Tip commit touching both code and `docs/handoff/` (`bsha == ref`, no run records) is NOT seed first start,
        #    including when a fired one-shot plist carries `DISPATCH_LABEL` + `DISPATCH_DEPTH=1` (`d0=0` at schedule time).
        built_b = self.seed_branch(repo, "built", "Steps: S2 of docs/plan.md\n")
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", built_b], check=True)
        (repo / "code.py").write_text("y = 2\n")
        (repo / "docs/handoff/2026-11-25-built.md").write_text("Steps: S2 of docs/plan.md\nUpdated note.\n")
        subprocess.run(["git", "-C", str(repo), "add", "code.py", "docs/handoff/2026-11-25-built.md"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "build and note"], check=True)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", built_b], check=True)
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], check=True)
        self.assertFalse(self.q.is_seed_first_start(str(repo), built_b))
        self.q._ANC[:] = [[(99, "launchd")]]
        os.environ["DISPATCH_LABEL"] = "test.wip.dispatch.steprepo.built.202611261200"
        os.environ["DISPATCH_DEPTH"] = "1"
        try:
            self.assertEqual(self.q.is_unattended_new_step(str(repo), built_b), (True, False, True))
        finally:
            os.environ.pop("DISPATCH_LABEL", None)
            os.environ.pop("DISPATCH_DEPTH", None)
            self.q._ANC.clear()

        # 4. `_under_agent_cli()` recognizes Claude, Codex, Antigravity and Gemini CLI ancestors.
        for comm, want in (
            ("codex", True),
            ("/opt/@openai/codex/bin/run", True),
            ("agy", True),
            ("/tmp/antigravity-cli/agy", True),
            ("gemini", True),
            ("systemd", False),
        ):
            self.q._ANC[:] = [[(99, comm)]]
            self.assertEqual(self.q._under_agent_cli(), want, comm)
        self.q._ANC.clear()

        # 5. `_wip_check_subject` / `wip-limit --check --qid` supports `local=<scope>:...` and `scope=<hex>:...` QIDs.
        self.base.write_text("15\n")
        self.q._WIP_COUNTS.clear()
        self.write_gh(20)
        (self.config / "wharf/repos.json").write_text(json.dumps({
            "repos": {"steprepo": {"path": str(repo)}},
            "scopes": {"vault": {"confidential": True, "repos": ["steprepo"], "berths": ["alpha"],
                                 "queue_repo": "steprepo"}},
        }) + "\n")
        loc_store = self.q.Local("vault")
        loc_store.do([{"op": "put", "key": "steprepo--built", "entry": {
            "id": "loc1", "key": "steprepo--built", "repo": str(repo), "branch": built_b,
            "state": "claimed", "wip_step": False, "args": [],
        }}], "seed local")
        sc_store, sc_why = self.q.shared_store("vault")
        self.assertIsNone(sc_why)
        sc_store.do([{"op": "put", "key": "steprepo--att", "entry": {
            "id": "sc1", "key": "steprepo--att", "repo": str(repo), "branch": built_b,
            "state": "claimed", "wip_step": False, "args": [],
        }}, {"op": "put", "key": "steprepo--step", "entry": {
            "id": "sc2", "key": "steprepo--step", "repo": str(repo), "branch": built_b,
            "state": "claimed", "wip_step": True, "args": [],
        }}], "seed scope")
        os.environ["DISPATCH_DEPTH"] = "1"
        try:
            self.assertEqual(self.q.main(["wip-limit", "--check", "--repo", str(repo), "--branch", built_b,
                                          "--qid", "local=vault:steprepo--built"]), 0)
            self.assertEqual(self.q.main(["wip-limit", "--check", "--repo", str(repo), "--branch", built_b,
                                          "--qid", sc_store.name + ":steprepo--att"]), 0)
            out_hold = io.StringIO()
            with contextlib.redirect_stdout(out_hold):
                self.assertEqual(self.q.main(["wip-limit", "--check", "--repo", str(repo), "--branch", built_b,
                                              "--qid", sc_store.name + ":steprepo--step"]), 3)
            self.assertIn("held: steprepo has 20 open PRs (limit 15)", out_hold.getvalue())
            # Missing/unreadable scoped entry fails open rather than falling back to `is_unattended_new_step`.
            self.assertEqual(self.q.main(["wip-limit", "--check", "--repo", str(repo), "--branch", built_b,
                                          "--qid", "local=vault:steprepo--missing"]), 0)
        finally:
            os.environ.pop("DISPATCH_DEPTH", None)
        (self.config / "wharf/repos.json").write_text(json.dumps({"repos": {}, "scopes": {}}) + "\n")

        # 6. `REPUT_FIELDS`, `dead_note`, and `reput_dead` preserve `wip_step=True` and stamp `wip_hold`.
        self.assertIn("wip_step", self.q.REPUT_FIELDS)
        self.assertIn("wip_unjudged", self.q.REPUT_FIELDS)
        reput_b = self.seed_branch(repo, "reput-s4", "Steps: S4 of docs/plan.md\n")
        fl = self.q.Fleet(str(Path(self.scratch.name) / "queue.git"))
        dead_ent = {
            "id": "dead1", "key": "steprepo--reput-s4", "repo": "steprepo", "branch": reput_b,
            "topic": "reput-s4", "priority": "normal", "needs": [], "host": "", "pin_kind": "",
            "prefer": "", "confined": False, "args": [], "env": {}, "mode": "default",
            "account": "", "wip_step": True, "state": "claimed",
        }
        t0 = self.q.now() - self.q.REPUT_AFTER - 10
        os.environ["DISPATCH_QUEUE_NOW"] = str(t0)
        try:
            self.q.dead_note("queue-failed", "fleet:steprepo--reput-s4", dead_ent, "job bootstrap failed")
        finally:
            os.environ.pop("DISPATCH_QUEUE_NOW", None)
        res = self.q.reput_dead(fl, fl.entries())
        self.assertEqual(res, [("fleet:steprepo--reput-s4", "queued")])
        reput_got = fl.entries()["steprepo--reput-s4"]
        self.assertIs(reput_got.get("wip_step"), True)
        self.assertEqual(reput_got.get("wip_hold"), "held: steprepo has 20 open PRs (limit 15)")
        self.assertEqual(self.q.claimable(reput_got, "alpha", fleet=True), "held: steprepo has 20 open PRs (limit 15)")

        # 7. Non-`--replace` unattended put over a queued attended entry (`wip_step=False`) preserves `wip_step=False`.
        fl.do([{"op": "put", "key": "steprepo--keep-att", "replace": True, "entry": {
            "id": "att1", "key": "steprepo--keep-att", "repo": "steprepo", "branch": reput_b,
            "state": "queued", "queued_at": 100, "wip_step": False, "args": [],
        }}], "seed attended")
        fl.do([{"op": "put", "key": "steprepo--keep-att", "replace": False, "entry": {
            "id": "unatt2", "key": "steprepo--keep-att", "repo": "steprepo", "branch": reput_b,
            "state": "queued", "queued_at": 110, "wip_step": True,
            "wip_hold": "held: steprepo has 20 open PRs (limit 15)", "args": [],
        }}], "unattended put without replace")
        kept_att = fl.entries()["steprepo--keep-att"]
        self.assertIs(kept_att.get("wip_step"), False)
        self.assertNotIn("wip_hold", kept_att)

        # 8. Unfetched remote step branch enqueued unattended carries `wip_unjudged`, defers before fetch (`--unjudged` -> 4),
        #    and once fetched at fire time hands back held with `wip_step=True` and `wip_hold`.
        peer_clone = Path(self.scratch.name) / "peer-pusher"
        subprocess.run(["git", "clone", "-q", str(origin), str(peer_clone)], check=True)
        unf_b = "claude/beta/2026-11-25-unfetched-s5"
        subprocess.run(["git", "-C", str(peer_clone), "checkout", "-qb", unf_b, "main"], check=True)
        (peer_clone / "docs/handoff").mkdir(parents=True, exist_ok=True)
        (peer_clone / "docs/handoff/2026-11-25-unfetched-s5.md").write_text("Steps: S5 of docs/plan.md\n")
        subprocess.run(["git", "-C", str(peer_clone), "add", "docs/handoff"], check=True)
        subprocess.run(["git", "-C", str(peer_clone), "commit", "-qm", "Seed: unfetched step"], check=True)
        subprocess.run(["git", "-C", str(peer_clone), "push", "-q", "origin", unf_b], check=True)
        out_enq = io.StringIO()
        os.environ["REGATTA_UNATTENDED"] = "dispatch"
        try:
            with contextlib.redirect_stdout(out_enq):
                self.assertEqual(self.q.main([
                    "enqueue", "--repo", str(repo), "--branch", unf_b, "--claim", *self.ctx_args(),
                ]), 0)
        finally:
            os.environ.pop("REGATTA_UNATTENDED", None)
        enq_d = json.loads(out_enq.getvalue().strip().splitlines()[-1])
        unf_qid = enq_d["qid"]
        unf_ent = fl.entries()["steprepo--unfetched-s5"]
        self.assertEqual(unf_ent.get("wip_unjudged"), "unattended")
        # the enqueue's own fetch of a shared store's branch may leave origin's ref here: take it away, so the check
        # meets a branch this host has not fetched yet, as a berth that never ran it does
        subprocess.run(["git", "-C", str(repo), "update-ref", "-d", "refs/remotes/origin/" + unf_b], check=True)
        # main moves before the fire: the fire's base merge (fire-merge-main) would bring a file in that reads as work
        # after the brief, so the gate judges the brief before that merge (the build review's finding 7, this road)
        subprocess.run(["git", "-C", str(peer_clone), "checkout", "-q", "main"], check=True)
        (peer_clone / "moved-on-main.txt").write_text("main moved\n")
        subprocess.run(["git", "-C", str(peer_clone), "add", "moved-on-main.txt"], check=True)
        subprocess.run(["git", "-C", str(peer_clone), "commit", "-qm", "main moves"], check=True)
        subprocess.run(["git", "-C", str(peer_clone), "push", "-q", "origin", "main"], check=True)
        self.assertEqual(self.q.main([
            "wip-limit", "--check", "--repo", str(repo), "--branch", unf_b, "--qid", unf_qid, "--unjudged",
        ]), 4)
        unf_log = Path(self.scratch.name) / "unf-fire.log"
        # a stand-in claude: should the gate let the step go, the fire reaches a real launch, and the real CLI started a
        # whole unattended session in the fixture (seen when the gate ran after the base merge)
        no_claude = Path(self.scratch.name) / "no-claude"
        no_claude.write_text("#!/bin/sh\nexit 1\n")
        no_claude.chmod(0o755)
        shim_path, wip_calls = self.argv_shim()
        r_unf_fire = subprocess.run(
            ["bash", str(self.bin / "dispatch"), unf_b, "--repo", str(repo), "--from-queue", unf_qid, "--priority", "low"],
            env=self.clean_env(DISPATCH_LABEL=unf_ent["job"], DISPATCH_LOG=str(unf_log), DISPATCH_CLAUDE=str(no_claude),
                               PATH=shim_path),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_unf_fire.returncode, 1)
        # the fire's gate hands the check the rank it was fired with (wip-limit-force)
        gate_calls = [c for c in wip_calls() if "--qid" in c]
        self.assertTrue(gate_calls)
        for c in gate_calls:
            self.assertIn("--priority low", c)
        self.assertIn("queued again: held: steprepo has 20 open PRs (limit 15)", unf_log.read_text())
        unf_after = fl.entries()["steprepo--unfetched-s5"]
        self.assertEqual(unf_after["state"], "queued")
        self.assertIs(unf_after.get("wip_step"), True)
        self.assertNotIn("wip_unjudged", unf_after)
        self.assertEqual(unf_after.get("wip_hold"), "held: steprepo has 20 open PRs (limit 15)")

    def test_relay_resumes_stall_retries_and_in_progress_continuations(self) -> None:
        repo, _ = self.make_repo("steprepo", with_queue=True)
        self.write_gh(22)
        stall_retry = "stalls: re-dispatched (retry 1 of 3) — usage limit"
        stall_next = "stalls: started (retry 1 of 3) — next step ready after S1"

        # 1. `stalls` mid-step `re-dispatched` notes start over wip-limit (with and without queue).
        for idx, note in enumerate((stall_retry,)):
            br = self.seed_branch(repo, "cont-%d" % idx, "Steps: S1 of docs/plan.md\n")
            r_q = subprocess.run(
                ["bash", str(self.bin / "dispatch"), br, "--repo", str(repo), "--note", note],
                env=self.clean_env(SKIPPER_SCOPE="s1", DISPATCH_SHIP="ship-1", DISPATCH_PLAN="ship-1"),
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r_q.returncode, 0, r_q.stderr + r_q.stdout)
            self.assertIn("started from the queue:", r_q.stdout)

        # `stalls: started ... after S1` on a fresh step brief stays gated over wip-limit.
        s2_b = self.seed_branch(repo, "stall-s2", "Steps: S2 of docs/plan.md\n")
        r_s2 = run_reparented(
            ["bash", str(self.bin / "dispatch"), s2_b, "--repo", str(repo), "--note", stall_next],
            env=self.clean_env(DISPATCH_SHIP="ship-1", DISPATCH_PLAN="ship-1"),
        )
        self.assertEqual(r_s2.returncode, 0, r_s2.stderr + r_s2.stdout)
        self.assertIn("held: steprepo has 22 open PRs (limit 15)", r_s2.stdout)

        # Attended session with `DISPATCH_SHIP`/`DISPATCH_PLAN` set (e.g. `ask --plan`) still starts as attended.
        att_ship_b = self.seed_branch(repo, "att-ship", "Steps: S3 of docs/plan.md\n")
        r_att = subprocess.run(
            ["bash", str(self.bin / "dispatch"), att_ship_b, "--repo", str(repo)],
            env=self.clean_env(AGY_SESSION_ID="agy-att-1", DISPATCH_SHIP="ship-1", DISPATCH_PLAN="ship-1"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_att.returncode, 0, r_att.stderr + r_att.stdout)
        self.assertIn("started from the queue:", r_att.stdout)

        # Without a queue home, a `stalls` mid-step retry schedules (`exit 0`) instead of refusing `exit 2`.
        noq_repo, _ = self.make_repo("noqrepo", with_queue=False)
        (self.config / "wharf-runs/queue-repo").unlink(missing_ok=True)
        noq_b = self.seed_branch(noq_repo, "noq-ask", "Steps: S1 of docs/plan.md\n")
        r_noq = subprocess.run(
            ["bash", str(self.bin / "dispatch"), noq_b, "--repo", str(noq_repo), "--note", stall_retry],
            env=self.clean_env(SKIPPER_SCOPE="s1", DISPATCH_SHIP="ship-1", DISPATCH_PLAN="ship-1"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_noq.returncode, 0, r_noq.stderr + r_noq.stdout)
        self.assertIn("scheduled ", r_noq.stdout)

        # 2. Already-started step (matching `brief_blob` run record, post-brief commit, or `relayed` queue entry) continues.
        (self.config / "wharf-runs/queue-repo").write_text(str(Path(self.scratch.name) / "queue.git") + "\n")
        inprog_b = self.seed_branch(repo, "inprog-s1", "Steps: S1 of docs/plan.md\n", extra_file=True)
        self.q._ANC[:] = [[(99, "launchd")]]
        os.environ["DISPATCH_SHIP"] = "ship-1"
        try:
            self.assertEqual(self.q.is_unattended_new_step(str(repo), inprog_b), (False, False, True))
            self.assertEqual(self.q.is_unattended_new_step(str(repo), inprog_b, next_start=True), (True, True, True))
        finally:
            os.environ.pop("DISPATCH_SHIP", None)
            self.q._ANC.clear()

        rec_b = self.seed_branch(repo, "rec-s2", "Steps: S2 of docs/plan.md\n")
        rec_blob = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "refs/heads/%s:docs/handoff/2026-11-25-rec-s2.md" % rec_b], text=True
        ).strip()
        rdir = self.uhome / "Library/Logs/claude-weekly/run-seed-runs"
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "s-prev.json").write_text(json.dumps({
            "session": "s-prev", "branch": rec_b, "repo": str(repo), "topic": "rec-s2",
            "started": self.q.now() - 120, "ended": self.q.now() - 30,
            "brief": "docs/handoff/2026-11-25-rec-s2.md", "brief_blob": rec_blob,
        }))
        os.environ["REGATTA_UNATTENDED"] = "dispatch"
        try:
            self.assertEqual(self.q.is_unattended_new_step(str(repo), rec_b), (False, False, True))
        finally:
            os.environ.pop("REGATTA_UNATTENDED", None)

        fl = self.q.Fleet(str(Path(self.scratch.name) / "queue.git"))
        rel_b = self.seed_branch(repo, "rel-s3", "Steps: S3 of docs/plan.md\n")
        fl.do([{"op": "put", "key": "steprepo--rel-s3", "entry": {
            "id": "rel0", "key": "steprepo--rel-s3", "repo": "steprepo", "branch": rel_b,
            "state": "relayed", "relayed_at": self.q.now() - 10, "ran_on": "alpha", "args": [],
        }}], "seed relayed")
        fl.do([{"op": "put", "key": "steprepo--rel-s3", "entry": {
            "id": "put1", "key": "steprepo--rel-s3", "repo": "steprepo", "branch": rel_b,
            "state": "queued", "queued_at": self.q.now(), "wip_step": True,
            "wip_hold": "held: steprepo has 22 open PRs (limit 15)", "args": [],
        }}], "replace relayed without --next")
        rel_after = fl.entries()["steprepo--rel-s3"]
        self.assertIs(rel_after.get("wip_step"), False)
        self.assertNotIn("wip_hold", rel_after)

    def test_peer_ssh_unattended_forwarding_and_no_queue_refusal(self) -> None:
        repo, _ = self.make_repo("steprepo", with_queue=False)
        self.write_gh(18)
        # Branch where S1 ran and committed S2's brief at tip (`is_seed_first_start == False`, `_step_already_started == False`).
        s2_b = self.seed_branch(repo, "peer-s2", "Steps: S1 of docs/plan.md\n")
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", s2_b], check=True)
        (repo / "s1.py").write_text("x = 1\n")
        (repo / "docs/handoff/2026-11-25-peer-s2.md").write_text("Steps: S2 of docs/plan.md\n")
        subprocess.run(["git", "-C", str(repo), "add", "s1.py", "docs/handoff/2026-11-25-peer-s2.md"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-qm", "S1 done, S2 brief"], check=True)
        subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", s2_b], check=True)
        subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], check=True)
        self.assertFalse(self.q.is_seed_first_start(str(repo), s2_b))

        (self.config / "wharf-runs/ssh").write_text("beta:beta-box\n")
        ssh_clean = Path(self.scratch.name) / "ssh-clean"
        ssh_clean.write_text(
            "#!/bin/sh\n"
            "while [ \"$#\" -gt 2 ]; do shift; done\n"
            "unset REGATTA_UNATTENDED CLAUDE_UNATTENDED AUTOFINISH_CALLER_UNATTENDED WEEKLY_RUN SKIPPER_SCOPE REGATTA_DOOR\n"
            "unset CLAUDECODE CLAUDE_CODE_SESSION_ID AGY_SESSION_ID AGY_CLI CODEX_SESSION_ID GEMINI_SESSION_ID\n"
            "exec /bin/sh -c \"$2\"\n"
        )
        ssh_clean.chmod(0o755)

        # 1. Depth-0 unattended `--on beta --dry-run` on non-seed S2 branch holds (does NOT fall back to `; attended`).
        d_peer = run_reparented(
            ["bash", str(self.bin / "dispatch"), s2_b, "--repo", str(repo), "--on", "beta", "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch", DISPATCH_SSH=str(ssh_clean)),
        )
        self.assertEqual(d_peer.returncode, 0, d_peer.stderr + d_peer.stdout)
        self.assertIn("DRY RUN: held: steprepo has 18 open PRs (limit 15)", d_peer.stdout)
        self.assertNotIn("; attended", d_peer.stdout)
        self.assertNotIn("<plist", d_peer.stdout)

        # 2. Peer without `queue-repo` refuses `exit 2` in the cap's waiting words instead of scheduling a launchd job (`exit 0`).
        r_peer_noq = run_reparented(
            ["bash", str(self.bin / "dispatch"), s2_b, "--repo", str(repo), "--on", "beta"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch", DISPATCH_SSH=str(ssh_clean)),
        )
        self.assertEqual(r_peer_noq.returncode, 2, r_peer_noq.stderr + r_peer_noq.stdout)
        self.assertIn("held: steprepo has 18 open PRs (limit 15)", r_peer_noq.stderr)
        self.assertIn("the next step waits for a run to end", r_peer_noq.stderr)

        # 3. Scheduled `--at` one-shot plist from depth-0 unattended caller carries `DISPATCH_WIP_UNATTENDED=1` and holds at fire.
        fut_ep = "@%d" % (self.q.now() + 600)
        d_at = run_reparented(
            ["bash", str(self.bin / "dispatch"), s2_b, "--repo", str(repo), "--on", "here", "--at", fut_ep, "--dry-run"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
        )
        self.assertEqual(d_at.returncode, 0, d_at.stderr + d_at.stdout)
        self.assertIn("<key>DISPATCH_WIP_UNATTENDED</key><string>1</string>", d_at.stdout)
        self.assertIn("DRY RUN: held: steprepo has 18 open PRs (limit 15)", d_at.stderr)

        qbare = Path(self.scratch.name) / "queue.git"
        subprocess.run(["git", "init", "-q", "--bare", str(qbare)], check=True)
        (self.config / "wharf-runs/queue-repo").write_text(str(qbare) + "\n")
        at_log = Path(self.scratch.name) / "unatt-at-fire.log"
        r_fire = run_reparented(
            ["bash", str(self.bin / "dispatch"), s2_b, "--repo", str(repo)],
            env=self.clean_env(
                DISPATCH_LABEL="test.wip.dispatch.steprepo.peer-s2.202611261200",
                DISPATCH_DEPTH="1",
                DISPATCH_WIP_UNATTENDED="1",
                DISPATCH_LOG=str(at_log),
            ),
        )
        self.assertEqual(r_fire.returncode, 0, r_fire.stderr + r_fire.stdout)
        self.assertIn("held: steprepo has 18 open PRs (limit 15)", at_log.read_text())

    def test_listing_holds_quiet_reads_and_token_api_fallback(self) -> None:
        repo, _ = self.make_repo("steprepo", with_queue=True)
        (self.config / "wharf-runs/features").write_text("alpha:finish-queue\nbeta:codex,finish-queue\n")
        (self.config / "wharf-runs/ssh").write_text("beta:beta-box\n")
        (self.config / "wharf/repos.json").write_text(json.dumps({
            "repos": {"steprepo": {"path": str(repo), "github": "example/steprepo"}},
            "scopes": {"open": {"repos": ["*"], "berths": ["beta", "alpha"]}},
        }) + "\n")
        fl = self.q.Fleet(str(Path(self.scratch.name) / "queue.git"))
        self.q.Hosts(fl.url).put("beta", {
            "host": "beta", "at": self.q.now(), "load": {"load5_per_core": 0.1},
            "headroom": {"ok": True}, "slots": {"busy": 0, "cap": 4}, "limits": {}, "runs": [],
        }, refresh=True)
        self.write_gh(18)

        # 1. Enqueue with `--needs codex` (ineligible on `alpha`) and default berth preference still reports WIP hold everywhere.
        codex_b = self.seed_branch(repo, "codex-s1", "Steps: S1 of docs/plan.md\n")
        r_enq = subprocess.run(
            ["bash", str(self.bin / "dispatch"), codex_b, "--repo", str(repo), "--harness", "codex"],
            env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch"),
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_enq.returncode, 0, r_enq.stderr + r_enq.stdout)
        self.assertIn("held: steprepo has 18 open PRs (limit 15)", r_enq.stdout)
        self.assertNotIn("left to beta", r_enq.stdout)
        self.assertNotIn("no room on this Mac now", r_enq.stdout)

        ql = subprocess.run(
            ["bash", str(self.bin / "dispatch"), "--queue"],
            env=self.clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )
        self.assertIn("held: steprepo has 18 open PRs (limit 15)", ql.stdout)
        self.assertIn("not here: alpha lacks codex", ql.stdout)

        # 2. `PLAN_NO_GH=1`, missing local `.git`, or failing `gh` in `cmd_list` skips warnings and keeps stored `wip_hold`.
        self.gh_calls.unlink(missing_ok=True)
        qj_nogh = subprocess.run(
            [sys.executable, "-B", str(self.bin / "dispatch-queue"), "list", "--all", "--json"],
            env=self.clean_env(PLAN_NO_GH="1"), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(qj_nogh.returncode, 0)
        self.assertEqual(qj_nogh.stderr, "")
        self.assertFalse(self.gh_calls.exists())
        ent_nogh = json.loads(qj_nogh.stdout)["entries"][0]
        self.assertEqual(ent_nogh["wip_hold"], "held: steprepo has 18 open PRs (limit 15)")

        # Uncloned fleet repo + failing `gh`: `list --all --json` emits zero stderr and keeps stored `wip_hold`.
        fl.do([{"op": "put", "key": "uncloned--s2", "entry": {
            "id": "unc1", "key": "uncloned--s2", "repo": "uncloned", "branch": "claude/beta/2026-11-25-s2",
            "topic": "s2", "priority": "normal", "needs": [], "host": "", "pin_kind": "", "prefer": "beta",
            "confined": False, "state": "queued", "queued_at": self.q.now(), "put_at": self.q.now(),
            "args": [], "env": {}, "mode": "default", "wip_step": True,
            "wip_hold": "held: uncloned has 19 open PRs (limit 15)",
        }}], "seed uncloned")
        self.write_gh(fail_msg="network down")
        qj_fail = subprocess.run(
            [sys.executable, "-B", str(self.bin / "dispatch-queue"), "list", "--all", "--json"],
            env=self.clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(qj_fail.returncode, 0)
        self.assertNotIn("letting the step go", qj_fail.stderr)
        by_key = {x["key"]: x for x in json.loads(qj_fail.stdout)["entries"]}
        self.assertEqual(by_key["steprepo--codex-s1"]["wip_hold"], "held: steprepo has 18 open PRs (limit 15)")
        self.assertEqual(by_key["uncloned--s2"]["wip_hold"], "held: uncloned has 19 open PRs (limit 15)")

        # Once a decision's fresh count reads `<= limit`, the listing (which never asks GitHub) clears it on cloned repos.
        self.write_gh(12)
        self.q._WIP_COUNTS.clear()
        self.assertEqual(self.q.open_pr_count(str(repo)), (12, None))
        qj_clear = subprocess.run(
            [sys.executable, "-B", str(self.bin / "dispatch-queue"), "list", "--all", "--json"],
            env=self.clean_env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20,
        )
        by_key_clear = {x["key"]: x for x in json.loads(qj_clear.stdout)["entries"]}
        self.assertIsNone(by_key_clear["steprepo--codex-s1"]["wip_hold"])
        self.assertEqual(by_key_clear["uncloned--s2"]["wip_hold"], "held: uncloned has 19 open PRs (limit 15)")

        # 3. `open_pr_count` with `DISPATCH_GH` unset passes `common.token()` (`GH_TOKEN`) to `gh` and falls back to `common.api`.
        subprocess.run(["git", "-C", str(repo), "remote", "set-url", "origin", "https://github.com/example/steprepo.git"],
                       check=True)
        tok = "t123"
        (self.uhome / ".git-credentials").write_text("@".join(("https://acct-a:" + tok, "github.com\n")))
        old_dgh = os.environ.pop("DISPATCH_GH", None)
        old_path = os.environ.get("PATH", "")
        old_api = self.q.common.api
        try:
            gdir = Path(self.scratch.name) / "gh-bin"
            gdir.mkdir(exist_ok=True)
            gh_tok_stub = gdir / "gh"
            gh_tok_stub.write_text(
                "#!/usr/bin/env python3\nimport json, os, sys\n"
                "if os.environ.get('GH_TOKEN') != %r:\n    sys.exit(4)\n"
                "print(json.dumps([{'number': i} for i in range(17)]))\n" % tok
            )
            gh_tok_stub.chmod(0o755)
            os.environ["PATH"] = "%s:%s" % (gdir, old_path)
            self.q._WIP_COUNTS.clear()
            self.assertEqual(self.q.open_pr_count(str(repo)), (17, None))

            # Missing/failing `gh` falls back to paged `common.api` (`/repos/example/steprepo/pulls?...`).
            gh_tok_stub.write_text("#!/bin/sh\nexit 127\n")
            seen_api: list = []

            def fake_api(method: str, path: str, body: object = None, tok: str = None, timeout: int = 15) -> tuple:
                _ = body, timeout
                seen_api.append((method, path, tok))
                if path.endswith("&page=1"):
                    return 200, [{"number": i} for i in range(100)]
                return 200, [{"number": 101 + i} for i in range(6)]

            self.q.common.api = fake_api
            self.q._WIP_COUNTS.clear()
            self.q._WIP_WARNED.clear()
            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                self.assertEqual(self.q.open_pr_count(str(repo)), (106, None))
            self.assertEqual(err_buf.getvalue(), "")
            self.assertEqual(len(seen_api), 2)
            self.assertEqual(seen_api[0][2], tok)
            self.assertIn("/repos/example/steprepo/pulls?state=open&per_page=100&page=1", seen_api[0][1])
        finally:
            self.q.common.api = old_api
            os.environ["PATH"] = old_path
            if old_dgh is not None:
                os.environ["DISPATCH_GH"] = old_dgh


    def test_force_ceiling(self) -> None:
        """wharf-runs/wip-limit-force: a forced step meets the higher of it and the plain limit; nothing else reads it."""
        repo, _ = self.make_repo("steprepo", with_queue=False)
        step_b = self.seed_branch(repo, "force-s1", "Task: Build S1 of docs/plan.md\nSteps: S1 of docs/plan.md\n")
        fkey = self.config / self.q.WIP_FORCE_KEY
        flive = self.config / "live" / self.q.WIP_FORCE_KEY
        self.base.write_text("15\n")
        entry = {"wip_step": True, "repo": str(repo)}

        def hold(count, prio=None, **extra):
            self.write_gh(count)
            e = dict(entry, **extra)
            if prio:
                e["priority"] = prio
            return self.q.wip_limit_hold(e)

        # the key unset: a forced entry is held exactly as an unforced one
        self.assertFalse(fkey.exists())
        self.assertEqual(self.q.wip_limit_read(self.q.WIP_FORCE_KEY), (None, {}, "", None))
        self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 15)
        self.assertEqual(hold(16, "force"), "held: steprepo has 16 open PRs (limit 15)")
        self.assertEqual(hold(16), "held: steprepo has 16 open PRs (limit 15)")

        # a forced entry over the plain limit and at or below the ceiling goes; above it, the hold names the ceiling
        fkey.write_text("30\n")
        self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 30)
        self.assertEqual(self.q.wip_limit(str(repo), priority="high"), 15)
        self.assertEqual(self.q.wip_limit(str(repo)), 15)
        self.assertIsNone(hold(16, "force"))
        self.assertIsNone(hold(30, "force"))
        self.assertEqual(hold(31, "force"), "held: steprepo has 31 open PRs (limit 30)")
        self.assertTrue(self.q.is_wip_hold(hold(31, "force")))
        # unforced entries (no priority, normal, high) never read it
        for prio in (None, "normal", "high", "low"):
            self.assertEqual(hold(16, prio), "held: steprepo has 16 open PRs (limit 15)", prio)

        # a ceiling below the plain limit never lowers it; 0 is the plain limit; a repo override beats the fleet number
        for val, want in (("10", 15), ("0", 15), ("15", 15), ("8,steprepo=40", 40), ("40,steprepo=0", 15),
                          ("steprepo=22", 22), ("otherrepo=99", 15)):
            with self.subTest(val=val):
                fkey.write_text(val + "\n")
                self.assertEqual(self.q.wip_limit(str(repo), priority="force"), want)
        # the plain limit above the ceiling: the higher stands
        fkey.write_text("20\n")
        self.base.write_text("25\n")
        self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 25)
        self.base.write_text("15\n")

        # malformed: the plain limit, and one stderr line, once
        for bad in ("abc", "10,20", "steprepo=5,steprepo=6", "03"):
            with self.subTest(bad=bad):
                self.q._WIP_WARNED.clear()
                fkey.write_text(bad + "\n")
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 15)
                    self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 15)
                self.assertEqual(len(err.getvalue().splitlines()), 1, err.getvalue())
                self.assertIn(self.q.WIP_FORCE_KEY, err.getvalue())
        # comments only: unset, and silent; the live layer replaces the base file whole, as the plain key does
        fkey.write_text("# nothing yet\n")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 15)
        self.assertEqual(err.getvalue(), "")
        fkey.write_text("50\n")
        flive.write_text("33\n")
        self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 33)
        flive.unlink()
        self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 50)
        # a malformed ceiling leaves the plain key's own warning alone
        self.assertEqual(self.q.wip_limit_read(), (15, {}, "15", None))

        # the old readers keep their names and their answers
        self.assertEqual(self.q._wip_tokens(["20,steprepo=6"]), (20, {"steprepo": 6}, "20,steprepo=6", None))
        self.assertEqual(self.q.wip_limit_read(self.q.WIP_LIMIT_KEY), self.q.wip_limit_read())

        # `wip-limit` prints the effective number for --priority
        fkey.write_text("50\n")
        for prio, want in (("force", "50"), ("normal", "15"), ("high", "15")):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(self.q.main(["wip-limit", "--repo", str(repo), "--priority", prio]), 0)
            self.assertEqual(out.getvalue().strip(), want, prio)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.q.main(["wip-limit", "--repo", str(repo)]), 0)
        self.assertEqual(out.getvalue().strip(), "15")

        # --check --priority: exit 3 and the hold above the ceiling, 0 over the plain limit and under it
        check = ["wip-limit", "--check", "--repo", str(repo), "--branch", step_b, "--unattended"]
        for count, prio, rc, text in (
            (20, "force", 0, ""), (50, "force", 0, ""), (51, "force", 3, "held: steprepo has 51 open PRs (limit 50)"),
            (20, "normal", 3, "held: steprepo has 20 open PRs (limit 15)"), (20, "", 3, "held: steprepo has 20 open PRs (limit 15)"),
        ):
            with self.subTest(count=count, prio=prio):
                self.write_gh(count)
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    got = self.q.main(check + (["--priority", prio] if prio else []))
                self.assertEqual((got, out.getvalue().strip()), (rc, text))
        # --dry-run says the limit the step met
        self.write_gh(51)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.q.main(check + ["--priority", "force", "--dry-run"]), 3)
        self.assertIn("DRY RUN: held: steprepo has 51 open PRs (limit 50)", out.getvalue())

        # --check --qid: the entry's own priority stands where no flag is given; a flag wins
        (self.config / "wharf/repos.json").write_text(json.dumps({
            "repos": {"steprepo": {"path": str(repo)}},
            "scopes": {"vault": {"confidential": True, "repos": ["steprepo"], "berths": ["alpha"],
                                 "queue_repo": "steprepo"}},
        }) + "\n")
        store, why = self.q.shared_store("vault")
        self.assertIsNone(why)
        store.do([{"op": "put", "key": "steprepo--force", "entry": {
            "id": "f1", "key": "steprepo--force", "repo": str(repo), "branch": step_b,
            "state": "claimed", "wip_step": True, "priority": "force", "args": [],
        }}, {"op": "put", "key": "steprepo--plain", "entry": {
            "id": "f2", "key": "steprepo--plain", "repo": str(repo), "branch": step_b,
            "state": "claimed", "wip_step": True, "args": [],
        }}], "seed scope")
        qchk = ["wip-limit", "--check", "--repo", str(repo), "--branch", step_b]
        os.environ["DISPATCH_DEPTH"] = "1"
        try:
            for key, extra, count, rc, text in (
                ("force", [], 30, 0, ""),
                ("force", [], 51, 3, "held: steprepo has 51 open PRs (limit 50)"),
                ("force", ["--priority", "normal"], 30, 3, "held: steprepo has 30 open PRs (limit 15)"),
                ("plain", [], 30, 3, "held: steprepo has 30 open PRs (limit 15)"),
                ("plain", ["--priority", "force"], 30, 0, ""),
            ):
                with self.subTest(key=key, extra=extra, count=count):
                    self.write_gh(count)
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        got = self.q.main(qchk + ["--qid", store.name + ":steprepo--" + key] + extra)
                    self.assertEqual((got, out.getvalue().strip()), (rc, text))
        finally:
            os.environ.pop("DISPATCH_DEPTH", None)
        (self.config / "wharf/repos.json").write_text(json.dumps({"repos": {}, "scopes": {}}) + "\n")

        # dispatch hands its own --priority to the check, in a dry run and in a start with no queue home (refused before
        # it starts); an unattended caller may not type force, so the case reads the arguments at a rank it may
        self.write_gh(30)
        for dry, prio_args, rc in ((["--dry-run"], [], 0), (["--dry-run"], ["--priority", "low"], 0),
                                   ([], ["--priority", "low"], 2)):
            with self.subTest(dry=dry, prio_args=prio_args):
                shim_path, wip_calls = self.argv_shim()
                r = subprocess.run(
                    ["bash", str(self.bin / "dispatch"), step_b, "--repo", str(repo), *dry, *prio_args],
                    env=self.clean_env(REGATTA_UNATTENDED="dispatch", CLAUDE_UNATTENDED="dispatch", PATH=shim_path),
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
                self.assertIn("held: steprepo has 30 open PRs (limit 15)", r.stdout + r.stderr)
                calls = wip_calls()
                self.assertTrue(calls)
                for c in calls:
                    self.assertEqual("--priority low" in c, bool(prio_args), c)

        # a listing with no recent count: a hold stored before the entry was raised to force meets the ceiling now
        self.q._wip_seen_path().unlink(missing_ok=True)
        fkey.write_text("30\n")
        for count, prio, want in (
            (20, "force", None), (30, "force", None), (40, "force", "held: steprepo has 40 open PRs (limit 30)"),
            (20, "normal", "held: steprepo has 20 open PRs (limit 15)"),
        ):
            with self.subTest(stored=count, prio=prio):
                e = dict(entry, priority=prio, wip_hold="held: steprepo has %d open PRs (limit 15)" % count)
                self.assertEqual(self.q.wip_limit_hold(e, quiet=True), want)
        # no ceiling above the plain limit (unset, 0, below it, malformed): the stored hold stands for force as for any
        # rank, a plain limit raised since included
        self.base.write_text("25\n")
        for val in (None, "0", "10", "abc"):
            with self.subTest(no_ceiling=val):
                if val is None:
                    fkey.unlink(missing_ok=True)
                else:
                    fkey.write_text(val + "\n")
                e = dict(entry, priority="force", wip_hold="held: steprepo has 20 open PRs (limit 15)")
                self.assertEqual(self.q.wip_limit_hold(e, quiet=True), "held: steprepo has 20 open PRs (limit 15)")
        self.base.write_text("15\n")

        # `regatta limit set` takes the key (same grammar, 0 included) and refuses what its reader refuses
        lim_mod = load_mod("wip_regatta_limit_force", self.root / "modules/regatta/libexec/limit")
        lim_mod.common.CONFIG = self.config
        self.assertEqual(lim_mod.table()["wharf-runs/wip-limit-force"].get("builders"), "same")
        fkey.unlink()
        for val, want in (("100", 100), ("0", 15), ("100,steprepo=70", 70), ("steprepo=60", 60)):
            with self.subTest(set=val):
                rc = lim_mod.main(["set", "wharf-runs/wip-limit-force", val, "--on", "alpha", "--over", "--why", "test"])
                self.assertEqual(rc, 0)
                self.assertEqual(self.q.wip_limit(str(repo), priority="force"), want)
        for bad in ("abc", "-3", "03", "10,20", ","):
            with self.subTest(bad=bad):
                with contextlib.redirect_stderr(io.StringIO()):
                    rc = lim_mod.main(["set", "wharf-runs/wip-limit-force", bad, "--on", "alpha", "--over", "--why", "bad"])
                self.assertEqual(rc, 2)
        rc = lim_mod.main(["unset", "wharf-runs/wip-limit-force", "--on", "alpha", "--over", "--why", "back"])
        self.assertEqual(rc, 0)
        self.assertEqual(self.q.wip_limit(str(repo), priority="force"), 15)

    # -- ship-order S4: the brake counts, for a step, the open PRs of ships as old as its own --------------------
    def ship_prs(self, prs: list) -> None:
        """The scene's open pull requests are now PRS [(head branch, creation time)]."""
        def iso(at: float) -> str:
            return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))
        self.write_gh(raw_out=json.dumps(
            [{"number": i, "headRefName": br, "createdAt": iso(at) if at else None} for i, (br, at) in enumerate(prs)]))

    def ship_scene(self, prs: list, ceiling: str = "6") -> tuple:
        """(repo, entry maker, hold): a repo whose open pull requests are PRS [(head branch, creation time)], limit 3,
        forced ceiling CEILING, and what the brake says of an entry in it."""
        repo, _ = self.make_repo("steprepo", with_queue=True)
        self.base.write_text("3\n")
        (self.config / self.q.WIP_FORCE_KEY).write_text(ceiling + "\n")
        self.ship_prs(prs)

        def step(topic: str, at: int, **more) -> dict:
            return dict({"id": "id-" + topic, "key": "steprepo--" + topic, "repo": "steprepo", "branch": self.ship_br(topic),
                         "topic": topic, "priority": "normal", "needs": [], "host": "", "pin_kind": "", "prefer": "",
                         "confined": False, "state": "queued", "queued_at": at, "put_at": at, "args": [], "env": {},
                         "mode": "default", "wip_step": True}, **more)

        def hold(e: dict, **kw) -> Optional[str]:
            self.q._WIP_COUNTS.clear()
            return self.q.wip_limit_hold(e, **kw)
        return repo, step, hold

    @staticmethod
    def ship_br(topic: str) -> str:
        return "claude/alpha/2026-12-30-" + topic

    def ship_doc_step(self, step: str, at: int) -> dict:
        """The identity of STEP of the fixture's plan, first put at AT, as an entry carries it."""
        ship = self.q.shipid().ship_id("steprepo", doc="docs/plan.md")
        return {"kind": "doc", "ship": ship, "repo": "steprepo", "doc": "docs/plan.md", "step": step, "id": "id-" + step, "at": at}

    def ship_put(self, *entries: dict) -> Any:
        fl = self.q.Fleet(str(Path(self.scratch.name) / "queue.git"))
        fl.do([{"op": "put", "key": e["key"], "entry": e} for e in entries], "seed")
        return fl

    def test_newer_ships_never_hold_an_older_step(self) -> None:
        q, now = self.q, int(self.q.now())
        _, step, hold = self.ship_scene([("x%d" % i, now - 1000 * i) for i in range(1, 7)])
        self.assertIsNone(hold(step("old", now - 3500)), "6 open, 3 of ships as old: at the limit, so it starts")
        self.assertEqual(hold(step("mid", now - 2500)), "held: steprepo has 6 open PRs, 4 of ships as old (limit 3)")
        self.assertEqual(hold(step("new", now)), "held: steprepo has 6 open PRs (limit 3)", "the newest ship meets the whole count")
        self.assertEqual(hold(step("same", now - 3000)), "held: steprepo has 6 open PRs, 4 of ships as old (limit 3)",
                         "a PR of a ship begun the same second counts")
        for text in ("held: steprepo has 6 open PRs, 4 of ships as old (limit 3)", "held: steprepo has 6 open PRs (limit 3)"):
            self.assertTrue(q.is_wip_hold(text))
        self.assertFalse(q.is_wip_hold("held: steprepo has 6 open PRs, of ships as old (limit 3)"))
        # force's own ceiling, over the same count
        (self.config / q.WIP_FORCE_KEY).write_text("5\n")
        self.assertIsNone(hold(step("f", now - 1500, priority="force")), "5 as old, at force's ceiling")
        self.assertEqual(hold(step("f", now, priority="force")), "held: steprepo has 6 open PRs (limit 5)")
        calls = self.gh_calls.read_text().splitlines()
        self.assertTrue(calls and all(c == "pr list --state open --limit 1000 --json number,headRefName,createdAt" for c in calls), calls)
        # a PR that says no creation time counts for every step, and a count that does not read lets the step go
        self.write_gh(4)
        self.assertEqual(hold(step("old", now - 9000)), "held: steprepo has 4 open PRs (limit 3)")
        self.write_gh(fail_msg="network down")
        with redirect_stderr(io.StringIO()) as err:
            self.assertIsNone(hold(step("new", now)))
        self.assertIn("letting the step go", err.getvalue())

    def test_the_whole_count_past_the_forced_ceiling_holds_an_older_step_too(self) -> None:
        q, now = self.q, int(self.q.now())
        prs = [("x%d" % i, now - 1000 * i) for i in range(1, 8)]
        _, step, hold = self.ship_scene(prs[:6])
        old = step("old", now - 3500)
        self.assertIsNone(hold(old), "6 open, over the limit of 3, 3 of ships as old: at the ceiling, so it starts")
        self.ship_prs(prs)
        self.assertIsNone(hold(step("oldest", now - 9000, priority="force")), "force's own rule: none is as old")
        for e in (step("oldest", now - 9000), step("oldest", now - 9000, priority="high")):
            self.assertEqual(hold(e), "held: steprepo has 7 open PRs (limit 6)", "none is as old, but 7 are open")
        self.assertTrue(q.is_wip_hold(hold(step("oldest", now - 9000))))
        self.assertEqual(hold(step("mid", now - 5500)), "held: steprepo has 7 open PRs (limit 6)")
        self.assertEqual(hold(step("mid", now - 3500)), "held: steprepo has 7 open PRs, 4 of ships as old (limit 3)",
                         "its own limit is named first")

    def test_ships_ready_newest_first_stop_at_the_ceiling(self) -> None:
        # each step is of an older ship than every one before it, so no open PR is ever as old as the next
        now = int(self.q.now())
        _, step, hold = self.ship_scene([])
        for ceiling, starts in (("6", 7), ("0", 4), ("2", 4)):   # more than the limit holds: one past it, as ever
            with self.subTest(ceiling=ceiling):
                (self.config / self.q.WIP_FORCE_KEY).write_text(ceiling + "\n")
                prs: list = []
                for i in range(1, 31):
                    self.ship_prs(prs)
                    if hold(step("s%d" % i, now - 1000 * i)):
                        break
                    prs.append((self.ship_br("s%d" % i), now - 1000 * i))
                self.assertEqual(len(prs), starts)
                self.assertEqual(hold(step("next", now - 90000)), "held: steprepo has %d open PRs (limit %d)" % (starts, starts - 1))

    def test_a_put_is_judged_as_the_ship_its_brief_names(self) -> None:
        # the whole road: the put learns its ship from the brief's `Ship:` line, with no DISPATCH_SHIP handed to it
        q, now = self.q, int(self.q.now())
        prs = [("x%d" % i, now - 1000 * i) for i in range(1, 8)]
        repo, _, hold = self.ship_scene([])
        fl = q.Fleet(str(Path(self.scratch.name) / "queue.git"))
        judged = []

        def berth(e: dict, *_a, **_k) -> tuple:
            judged.append(q.wip_limit_hold(e))   # as claim_hold_here asks it
            return "beta", "test"

        def put(topic: str, step: str, at: int, *more: str, head: str = "") -> dict:
            q._WIP_COUNTS.clear()
            judged.clear()
            br = self.seed_branch(repo, topic, head + "Ship: %s\nTask: Build %s of %s\n" % (step, *reversed(step.split())))
            env = {"REGATTA_UNATTENDED": "dispatch", "DISPATCH_QUEUE_NOW": str(at)}
            with patch.dict(os.environ, env), patch.object(q, "berth_preference", berth), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(q.main(["enqueue", "--repo", str(repo), "--branch", br, "--prefer-berth", *more, *self.ctx_args()]), 0)
            return fl.entries()["steprepo--" + topic]
        put("doc-s1", "docs/plan.md S1", now - 9000)
        self.ship_prs(prs[:6])
        e = put("doc-s2", "docs/plan.md S2", now)
        self.assertTrue(e["wip_step"], "the scene: a step the brake reads")
        self.assertEqual((e.get("wip_hold"), judged), (None, [None]), "an old doc's later step, put as its claim judges it")
        self.assertIsNone(hold(e))
        e = put("new-s1", "docs/newer.md S1", now)
        self.assertEqual((e.get("wip_hold"), judged), ("held: steprepo has 6 open PRs (limit 3)", []), "a new doc's is the newest")
        # a redo (S2): its put links it to the ship it replaces, so the same put is judged as that one
        e = put("redo", "docs/redo.md S1", now, head="Replaces: docs/plan.md\n")
        self.assertEqual((e.get("wip_hold"), judged), (None, [None]), "a redo of the old doc")
        self.assertIsNone(hold(e))
        e = put("redo-new", "docs/redo2.md S1", now, head="Replaces: docs/newer.md\n")
        self.assertEqual((e.get("wip_hold"), judged), ("held: steprepo has 6 open PRs (limit 3)", []), "a redo of a new one")
        # a re-put inheriting force: held at its normal rank by the whole count, judged again at force as the same ship
        self.ship_prs(prs)
        br = "claude/alpha/2026-11-25-doc-s3"
        fl.do([{"op": "put", "key": "steprepo--doc-s3", "entry": {
            "id": "r3", "key": "steprepo--doc-s3", "repo": "steprepo", "branch": br, "state": "queued", "queued_at": now,
            "put_at": now, "priority": "force", "wip_step": True, "prefer": "beta", "prefer_berth": True, "args": []}}], "seed")
        e = put("doc-s3", "docs/plan.md S3", now, "--inherit-priority")
        self.assertEqual((e["priority"], e.get("wip_hold"), judged), ("force", None, [None]))

    def test_a_pr_stands_at_its_ships_start(self) -> None:
        # each PR opened just now; one's branch is a step of an old ship, one's began long ago by itself, two are of no entry
        q, now = self.q, int(self.q.now())
        _, step, hold = self.ship_scene([(self.ship_br(b), now - 5) for b in ("late", "gone", "none")] + [("x", now - 5)])
        doc = self.ship_doc_step("S1", now - 8000)
        self.ship_put(step("late", now - 10, cohort=doc), step("gone", now - 7000))

        def starts() -> list:
            hold(step("new", now))
            return [now - at for at in q._WIP_STARTS[q._wip_key(q._wip_repo_root("steprepo"))]]
        with patch.object(q, "ship_doc", return_value={}):
            self.assertEqual(starts(), [8000, 7000, 5, 5], "its entry's `ship_at`, else its creation")
        with patch.object(q, "SHIP_AT", "no_such_field"):
            self.assertEqual(starts(), [8000, 7000, 5, 5], "entries that carry none: its branch's own start in ships.json")
            with patch.object(q, "ship_doc", return_value={}):
                self.assertEqual(starts(), [5, 5, 5, 5], "a store that knows neither: when each was opened")
        with patch.object(q.Fleet, "read", side_effect=q.Torn("torn")):
            self.assertEqual(starts(), [5, 5, 5, 5], "nor one that does not read")
        # a put's own entry has no `ship_at` yet: the store's word on its ship is read
        self.base.write_text("1\n")
        self.assertIsNone(hold(step("next", now, cohort=dict(doc, step="S2"))), "a later step of the oldest ship, being put")
        self.assertEqual(hold(step("next", now)), "held: steprepo has 4 open PRs (limit 1)")

    def test_a_redo_in_the_store_is_judged_by_its_own_stamp(self) -> None:
        """Its claim reads what its start will (`--check` copies no `replaces`), whatever became of the link."""
        now, doc = int(self.q.now()), "doc-a"
        _, step, hold = self.ship_scene([("x%d" % i, now - 5000) for i in range(4)])
        born = {"born": {doc: now - 100}}

        def said(rows: Any, **more) -> Optional[str]:
            with patch.object(self.q, "ship_doc", return_value=born):
                return hold(step("redo", now, replaces=rows, **more))
        held, old = "held: steprepo has 4 open PRs (limit 3)", [{"ship": "s", "of": ["doc-b"], "logged": {"doc-b": now - 9000}}]
        self.assertIsNone(said(old), "being put: as the ship it names, whose start the log has")
        self.assertEqual(said(old, ship_at=now - 50), held, "in the store, its link refused")
        self.assertIsNone(said([{"ship": "s", "of": [doc], "logged": {doc: now - 9000}}]), "the earlier of the store's start and the log's, as link_ship")
        self.assertEqual(said([{"ship": "s", "of": [doc], "logged": {doc: now - 50}}]), held, "a log's start later than the store's changes nothing")
        for rows in ("torn", [7], [{"of": [["x"], {}, None]}], [{"of": 5, "logged": 5}]):
            self.assertEqual(said(rows), held, rows)

    def test_the_start_judges_as_the_claim_and_the_listing_as_stored(self) -> None:
        q, now = self.q, int(self.q.now())
        _, step, hold = self.ship_scene([("x%d" % i, now - 1000 * i) for i in range(1, 7)])
        # `old` and `new` are put now; `old` is a later step of a ship that began before every open PR but the last two
        doc = self.ship_doc_step("S1", now - 4500)
        self.ship_put(step("first", now - 4500, cohort=doc, wip_step=False), step("old", now, cohort=dict(doc, step="S2", at=now)), step("new", now))

        def cli(*args) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, "-B", str(self.bin / "dispatch-queue"), *args], env=self.clean_env(),
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        for topic, rc, text in (("old", 0, ""), ("new", 3, "held: steprepo has 6 open PRs (limit 3)")):
            r = cli("wip-limit", "--check", "--repo", "steprepo", "--branch", self.ship_br(topic), "--qid", "fleet:steprepo--" + topic)
            self.assertEqual((r.returncode, r.stdout.strip()), (rc, text), topic + r.stderr)
        r = cli("wip-limit", "--check", "--dry-run", "--repo", "steprepo", "--branch", self.ship_br("old"), "--qid", "fleet:steprepo--old")
        self.assertIn("DRY RUN: wip-limit go: steprepo has 6 open PRs, 2 of ships as old (limit 3)", r.stdout)
        # a listing asks no GitHub: the count and the starts a decision read stand for it, then the hold stored on the entry
        self.gh_calls.unlink()

        def listed() -> dict:
            return {e["topic"]: e["wip_hold"] for e in json.loads(cli("list", "--all", "--json").stdout)["entries"]}
        self.assertEqual(listed(), {"first": None, "old": None, "new": "held: steprepo has 6 open PRs (limit 3)"})
        q._wip_seen_path().unlink()
        stored = "held: steprepo has 9 open PRs, 4 of ships as old (limit 3)"
        self.assertEqual(hold(step("old", now, wip_hold=stored), quiet=True), stored)
        self.assertIsNone(hold(step("old", now, wip_hold=stored, priority="force"), quiet=True), "4 as old, under force's ceiling, not 9")
        self.assertFalse(self.gh_calls.exists())

    def test_force_reput_keeps_its_berth_preference(self) -> None:
        """A re-put that inherits force has its open-PR hold judged at force, so the berth is asked for, not passed over."""
        repo, _ = self.make_repo("steprepo", with_queue=True)
        step_b = self.seed_branch(repo, "reput-s1", "Task: Build S1 of docs/plan.md\nSteps: S1 of docs/plan.md\n")
        self.base.write_text("15\n")
        self.write_gh(20)
        fl = self.q.Fleet(str(Path(self.scratch.name) / "queue.git"))
        old, asked = self.q.berth_preference, []

        def pick(judged, *_a, **_k):
            asked.append(judged.get("priority"))
            return "beta", "test"

        self.q.berth_preference = pick
        self.addCleanup(setattr, self.q, "berth_preference", old)
        os.environ["REGATTA_UNATTENDED"] = "dispatch"
        self.addCleanup(os.environ.pop, "REGATTA_UNATTENDED", None)
        for rank, ceiling, want_asked, held in (
            ("force", "30", ["force"], False), ("force", "0", [], True), ("high", "30", [], True),
        ):
            with self.subTest(rank=rank, ceiling=ceiling):
                (self.config / self.q.WIP_FORCE_KEY).write_text(ceiling + "\n")
                asked.clear()
                t = int(self.q.now())
                fl.do([{"op": "put", "key": "steprepo--reput-s1", "replace": True, "entry": {
                    "id": "r-%s-%s" % (rank, ceiling), "key": "steprepo--reput-s1", "repo": "steprepo", "branch": step_b,
                    "state": "queued", "queued_at": t, "put_at": t, "priority": rank, "wip_step": True,
                    "prefer": "beta", "prefer_berth": True, "args": [],
                }}], "seed the first put")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(self.q.main([
                        "enqueue", "--repo", str(repo), "--branch", step_b, "--inherit-priority", "--prefer-berth",
                        *self.ctx_args(),
                    ]), 0)
                self.assertEqual(asked, want_asked)
                e = fl.entries()["steprepo--reput-s1"]
                self.assertEqual(e.get("priority"), rank)
                self.assertEqual(bool(e.get("wip_hold")), held, e.get("wip_hold"))


if __name__ == "__main__":
    unittest.main()
