"""knowledge-numbers: vanished transcripts and --no-interruptions. Run through knowledge-numbers.sh."""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

T, TOOL = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(TOOL.parent.parent / "lib"))
import find_core  # noqa: E402

CORE_MOD = Path(find_core.require()).parent
sys.path.insert(0, str(CORE_MOD / "tests"))
import own_config  # noqa: E402

own_config.own(str(T), "knowledge-numbers.sh")
if T not in Path(os.environ.get("CLAUDE_REPOS_JSON", "")).parents:
    sys.exit("knowledge_numbers_cases.py: run it through knowledge-numbers.sh")

EMPTY_INTERRUPTS = json.dumps({
    "total": 0,
    "predictable_pct": 0,
    "channels": {
        "ask": {"n": 0, "kinds": {}},
        "memo": {"n": 0, "kinds": {}},
        "handoff": {"n": 0, "kinds": {}},
        "permission": {"n": 0, "kinds": {}},
        "notice": {"n": 0, "kinds": {}},
    },
})


def load_module(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def write_exec(path, body):
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class KnowledgeNumbersTests(unittest.TestCase):
    def setUp(self):
        self.root = T / f"case-{self._testMethodName}"
        if self.root.exists():
            shutil.rmtree(self.root)
        self.user = self.root / "u"
        self.projects = self.user / "projects"
        self.sessions = self.user / ".claude" / "projects"
        self.archived = self.projects / "transcripts"
        self.cfg = self.root / "cfg"
        self.repo_root = self.root / "regatta-copy"
        self.plumb_bin = self.repo_root / "modules" / "plumb" / "bin"
        self.plumb_lib = self.repo_root / "modules" / "plumb" / "lib"
        for d in (self.sessions, self.archived, self.cfg, self.plumb_bin, self.plumb_lib,
                  self.repo_root / ".claude-plugin", self.root / "code"):
            d.mkdir(parents=True, exist_ok=True)
        (self.repo_root / ".claude-plugin" / "marketplace.json").write_text(
            '{"name":"stub","owner":{"name":"t"},"plugins":[]}\n', encoding="utf-8")
        shutil.copytree(CORE_MOD, self.repo_root / "modules" / "regatta",
                        ignore=shutil.ignore_patterns("__pycache__", "tests"))
        shutil.copy2(TOOL, self.plumb_bin / "knowledge-numbers")
        shutil.copy2(TOOL.parent.parent / "lib" / "find_core.py", self.plumb_lib / "find_core.py")
        write_exec(self.plumb_bin / "usage-report", "#!/bin/sh\nprintf '%s\\n' '{}'\n")
        write_exec(self.plumb_bin / "asks", "#!/bin/sh\nprintf '%s\\n' '{\"measured\": false, \"why\": \"stub\"}'\n")
        self.marker = self.root / "interruptions-called"
        self.install_interruptions_stub(fail=False)
        self.repos_json = self.root / "repos.json"
        self.repos_json.write_text(
            json.dumps({"repos": {"demo-app": {}}, "scopes": {"demo": {"repos": ["demo-app"]}}}),
            encoding="utf-8",
        )

    def install_interruptions_stub(self, fail=False):
        if fail:
            body = (
                "#!/bin/sh\n"
                f": > '{self.marker}'\n"
                "printf '%s\\n' 'FAIL: interruptions must not be called' >&2\n"
                "exit 99\n"
            )
        else:
            body = (
                "#!/bin/sh\n"
                f": > '{self.marker}'\n"
                f"printf '%s\\n' '{EMPTY_INTERRUPTS}'\n"
            )
        write_exec(self.plumb_bin / "interruptions", body)

    def run_cli(self, *args):
        env = dict(os.environ)
        env.update({
            "HOME": str(self.user),
            "REGATTA_CONFIG": str(self.cfg),
            "REGATTA_HOME": str(self.repo_root),
            "CLAUDE_CONFIG_DIR": str(self.root / "no-plugins"),
            "CLAUDE_REPOS_JSON": str(self.repos_json),
            "ACCOUNTS_FILE": str(self.root / "no-accounts"),
            "KNOWLEDGE_NUMBERS_ROOT": str(self.root / "code"),
            "ATLAS_RECORDS": str(self.root / "no-records"),
            "PYTHONDONTWRITEBYTECODE": "1",
        })
        return subprocess.run(
            [sys.executable, str(self.plumb_bin / "knowledge-numbers"), *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_dangling_symlink_in_sessions_is_skipped_and_counted(self):
        proj = self.sessions / "proj-a"
        proj.mkdir()
        (proj / "good.jsonl").write_text('{"type":"user"}\n', encoding="utf-8")
        (proj / "gone.jsonl").symlink_to(self.root / "missing-session.jsonl")

        md = self.run_cli()
        self.assertEqual(md.returncode, 0, md.stderr)
        self.assertIn("| sessions this week / transcripts archived this week | 1 / 0 (1 skipped) |", md.stdout)

        js = self.run_cli("--json")
        self.assertEqual(js.returncode, 0, js.stderr)
        data = json.loads(js.stdout)
        self.assertEqual(data["sessions_7d"], 1)
        self.assertEqual(data["archived_7d"], 0)
        self.assertEqual(data["transcripts_skipped"], 1)

    def test_dangling_symlink_in_archived_only_is_skipped_and_counted(self):
        a_proj = self.archived / "proj-a"
        a_proj.mkdir()
        (a_proj / "good.jsonl").write_text('{"type":"user"}\n', encoding="utf-8")
        (a_proj / "gone-archive.jsonl").symlink_to(self.root / "missing-only-archive.jsonl")

        md = self.run_cli()
        self.assertEqual(md.returncode, 0, md.stderr)
        self.assertIn("| sessions this week / transcripts archived this week | 0 / 1 (1 skipped) |", md.stdout)

        js = self.run_cli("--json")
        self.assertEqual(js.returncode, 0, js.stderr)
        data = json.loads(js.stdout)
        self.assertEqual(data["sessions_7d"], 0)
        self.assertEqual(data["archived_7d"], 1)
        self.assertEqual(data["transcripts_skipped"], 1)

    def test_dangling_symlink_in_archived_and_sessions_counts_both(self):
        s_proj = self.sessions / "proj-a"
        a_proj = self.archived / "proj-a"
        s_proj.mkdir()
        a_proj.mkdir()
        (s_proj / "gone-session.jsonl").symlink_to(self.root / "missing-a.jsonl")
        (a_proj / "good.jsonl").write_text('{"type":"user"}\n', encoding="utf-8")
        (a_proj / "gone-archive.jsonl").symlink_to(self.root / "missing-b.jsonl")

        md = self.run_cli()
        self.assertEqual(md.returncode, 0, md.stderr)
        self.assertIn("| sessions this week / transcripts archived this week | 0 / 1 (2 skipped) |", md.stdout)

        js = self.run_cli("--json")
        self.assertEqual(js.returncode, 0, js.stderr)
        data = json.loads(js.stdout)
        self.assertEqual(data["sessions_7d"], 0)
        self.assertEqual(data["archived_7d"], 1)
        self.assertEqual(data["transcripts_skipped"], 2)

    def test_clean_transcripts_omit_skipped_note_and_keep_limit_hits(self):
        s_proj = self.sessions / "proj-a"
        a_proj = self.archived / "proj-a"
        s_proj.mkdir()
        a_proj.mkdir()
        ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        hit = json.dumps({
            "uuid": "u-1",
            "timestamp": ts,
            "isApiErrorMessage": True,
            "message": "You've hit your session limit",
        }, separators=(",", ":"))
        (s_proj / "good.jsonl").write_text(hit + "\n", encoding="utf-8")
        (a_proj / "arch.jsonl").write_text(hit.replace("u-1", "u-2") + "\n", encoding="utf-8")
        for old in (s_proj / "old.jsonl", a_proj / "old.jsonl"):
            old.write_text(hit.replace("u-1", "u-old") + "\n", encoding="utf-8")
            eight_days_ago = dt.datetime.now().timestamp() - 8 * 86400
            os.utime(old, (eight_days_ago, eight_days_ago))

        md = self.run_cli()
        self.assertEqual(md.returncode, 0, md.stderr)
        self.assertIn("| sessions this week / transcripts archived this week | 1 / 1 |", md.stdout)
        self.assertNotIn("skipped)", md.stdout)
        self.assertIn("episodes at 100%) | 2 session |", md.stdout)

        js = self.run_cli("--json")
        self.assertEqual(js.returncode, 0, js.stderr)
        data = json.loads(js.stdout)
        self.assertEqual(data["sessions_7d"], 1)
        self.assertEqual(data["archived_7d"], 1)
        self.assertEqual(data["transcripts_skipped"], 0)
        self.assertEqual(data["limit_hits_7d"], {"session": 2})
        self.assertEqual(data["transcripts_unread"], 0)

    def test_folder_that_vanishes_before_its_listing_is_skipped(self):
        for name in ("a", "gone", "z"):
            (self.sessions / name).mkdir()
            (self.sessions / name / "s.jsonl").write_text("{}\n", encoding="utf-8")
        kn = load_module("kn_folder", self.plumb_bin / "knowledge-numbers")
        real_glob = Path.glob

        def glob(path, pattern, **kwargs):
            if path.name == "gone":
                raise FileNotFoundError(2, "No such file or directory", str(path))
            return real_glob(path, pattern, **kwargs)

        with patch.object(Path, "glob", glob):
            found, skipped = kn.transcript_mtimes(self.sessions)
        self.assertEqual(sorted(p.parent.name for p, _ in found), ["a", "z"])
        self.assertEqual(skipped, 1)

    def run_vanishing(self, name, usage, *args):
        """main() in this process, over one session whose open() fails after its stat, with usage-report's answer."""
        proj = self.sessions / "proj-a"
        proj.mkdir()
        vanishing = proj / "vanish.jsonl"
        vanishing.write_text('{"type":"user"}\n', encoding="utf-8")
        kn = load_module(name, self.plumb_bin / "knowledge-numbers")
        real_open = open

        def failing_open(file, *args, **kwargs):
            if Path(file) == vanishing:
                raise FileNotFoundError(2, "No such file or directory", str(file))
            return real_open(file, *args, **kwargs)

        with patch.object(kn, "HOME", self.user), \
                patch.object(kn, "PROJECTS", self.projects), \
                patch.object(kn, "LAYER", None), \
                patch.object(kn, "VAULT", None), \
                patch.object(kn, "course_goals", return_value=[]), \
                patch.object(kn, "wharf_goals", return_value=[]), \
                patch.object(kn, "memory_unlinked", return_value=[]), \
                patch.object(kn, "asks_numbers", return_value={"measured": False, "why": "stub"}), \
                patch.object(kn.common, "tool", return_value=None), \
                patch.object(kn.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps(usage), "")), \
                patch("builtins.open", side_effect=failing_open), \
                patch.object(sys, "argv", ["knowledge-numbers", "--no-interruptions", *args]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                kn.main()
        return buf.getvalue()

    def test_vanished_between_stat_and_open_is_a_session_not_read(self):
        data = json.loads(self.run_vanishing("kn_vanish_json", {}, "--json"))
        self.assertEqual((data["sessions_7d"], data["transcripts_skipped"], data["transcripts_unread"]), (1, 0, 1))

    def test_unread_transcript_marks_the_usage_limit_row(self):
        out = self.run_vanishing("kn_vanish_md", {})
        self.assertIn("episodes at 100%) | 0 (1 transcripts not read) |", out)
        self.assertIn("| sessions this week / transcripts archived this week | 1 / 0 |", out)

    def test_plan_data_needs_no_unread_note(self):
        out = self.run_vanishing("kn_vanish_plan", {"limit_hits": {"weekly": 2}, "limits_now": "5h 10%"})
        self.assertIn("episodes at 100%) | 2 weekly |", out)

    def test_no_interruptions_skips_stub_and_says_left_out(self):
        self.install_interruptions_stub(fail=True)

        md = self.run_cli("--no-interruptions")
        self.assertEqual(md.returncode, 0, md.stderr)
        self.assertFalse(self.marker.exists(), "stub interruptions must not be called")
        self.assertIn(
            "| interruptions, last 7 days (`bin/interruptions`; class: hooks/attention.py) | left out (--no-interruptions) |",
            md.stdout,
        )
        self.assertNotIn("0 — questions:", md.stdout)
        self.assertNotIn("⚠ bin/interruptions", md.stdout)

        js = self.run_cli("--no-interruptions", "--json")
        self.assertEqual(js.returncode, 0, js.stderr)
        self.assertFalse(self.marker.exists(), "stub interruptions must not be called")
        data = json.loads(js.stdout)
        self.assertEqual(data["interruptions_7d"], {"skipped": True, "why": "left out (--no-interruptions)"})
        self.assertNotIn("total", data["interruptions_7d"])

    def test_no_interruptions_works_with_scope_in_either_order(self):
        self.install_interruptions_stub(fail=True)
        for args in (("--scope", "demo", "--no-interruptions", "--json"),
                     ("--no-interruptions", "--scope", "demo", "--json")):
            with self.subTest(args=args):
                res = self.run_cli(*args)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertFalse(self.marker.exists())
                data = json.loads(res.stdout)
                self.assertEqual(data["scope"], "demo")
                self.assertEqual(data["interruptions_7d"], {"skipped": True, "why": "left out (--no-interruptions)"})

    def test_default_without_flag_still_calls_interruptions(self):
        md = self.run_cli()
        self.assertEqual(md.returncode, 0, md.stderr)
        self.assertTrue(self.marker.exists(), "default run must call bin/interruptions")
        self.assertIn("0 — questions:", md.stdout)

        self.marker.unlink()
        js = self.run_cli("--json")
        self.assertEqual(js.returncode, 0, js.stderr)
        self.assertTrue(self.marker.exists(), "default --json run must call bin/interruptions")
        data = json.loads(js.stdout)
        self.assertEqual(data["interruptions_7d"]["total"], 0)
        self.assertNotIn("skipped", data["interruptions_7d"])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
