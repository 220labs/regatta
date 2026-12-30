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

    def test_scope_never_lists_nonmembers_for_repos_or_memory_names(self):
        self.check_scoped_discovery()

    def test_scope_preserves_members_under_a_linked_projects_root(self):
        physical = self.root / "storage"
        self.projects.mkdir(exist_ok=True)
        self.projects.rename(physical)
        self.projects.symlink_to(physical, target_is_directory=True)
        self.check_scoped_discovery(physical_members=True)

    def test_scope_preserves_registered_member_links_outside_projects(self):
        self.check_scoped_discovery(physical_members=True, individual_links=True)

    def test_scope_preserves_unregistered_link_to_an_explicit_physical_member(self):
        self.check_scoped_discovery(physical_members=True, individual_links=True, unregistered_link=True)

    def test_scope_preserves_physical_registry_aliases_below_linked_projects(self):
        physical = self.root / "storage" / "projects"
        physical.parent.mkdir()
        self.projects.rename(physical)
        self.projects.symlink_to(physical, target_is_directory=True)
        self.check_scoped_discovery(physical_members=True, individual_links=True, physical_registry=True)

    def check_scoped_discovery(self, physical_members=False, individual_links=False, physical_registry=False,
                               unregistered_link=False):
        kn = load_module("kn_pruned", self.plumb_bin / "knowledge-numbers")
        big = self.projects / "a-nonmember"
        for i in range(128):
            (big / str(i)).mkdir(parents=True)
        members = [self.projects / "group" / "z-nested", self.projects / "z-member"]
        other = self.projects / "group" / "a-outsider"
        other.mkdir(parents=True)
        for n, p in enumerate(members):
            if individual_links:
                target = self.root / "member-storage" / str(n) / "app"
                target.mkdir(parents=True)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.symlink_to(target, target_is_directory=True)
            subprocess.run(["git", "init", "-q", str(p)], check=True)
            (p / "TODO.md").write_text("**Decide:** fixture choice\n", encoding="utf-8")
        reg = {"repos": {"a-nonmember": {}, "group/z-nested": {}, "group/a-outsider": {}, "z-member": {}},
               "scopes": {"demo": {"repos": ["group/z-nested", "z-*"]},
                          "sealed": {"repos": ["group/a-outsider"], "confidential": True}}}
        if physical_members:
            reg["scopes"]["demo"]["repos"] = [str(p.resolve()) for p in members]
        if unregistered_link:
            del reg["repos"]["z-member"]
            (self.projects / "a-linked-outsider").symlink_to(other, target_is_directory=True)
            (self.projects / "a-linked-nonmember").symlink_to(big, target_is_directory=True)
        if physical_registry:
            reg["repos"] = {str(self.projects.resolve() / k): v for k, v in reg["repos"].items()}
            reg["scopes"]["sealed"]["repos"] = [str(other.resolve())]
        vault = self.root / "vault"
        vault.mkdir()
        session = self.sessions / kn.slug(members[1])
        session.mkdir()
        (session / "s.jsonl").write_text('{"type":"user"}\n', encoding="utf-8")
        listed = []
        real_scandir = os.scandir
        forbidden = [big.resolve(), other.resolve()]

        def blocked(path):
            p = Path(os.path.realpath(path))
            return any(p == x or x in p.parents for x in forbidden)

        class Listing:
            def __call__(self, path):
                p = Path(path)
                listed.append(p)
                if blocked(p):
                    raise PermissionError("nonmember listed")
                return real_scandir(path)

        with patch.object(kn, "HOME", self.user), patch.object(kn, "PROJECTS", self.projects), \
                patch.object(kn, "VAULT", vault), patch.object(kn, "LAYER", None), \
                patch.object(kn.common, "PROJECTS", self.projects), \
                patch.object(kn.common, "scope_registry", return_value=(reg["repos"], reg["scopes"])), \
                patch.object(kn.common, "read_registry", return_value=(reg, False)), \
                patch.object(kn, "course_goals", return_value=[]), patch.object(kn, "wharf_goals", return_value=[]), \
                patch.object(kn, "claude_dirs", return_value=[self.user / ".claude"]), \
                patch.object(kn.common, "tool", return_value=None), patch.object(kn.os, "scandir", Listing()), \
                patch.object(sys, "argv", ["knowledge-numbers", "--scope", "demo", "--no-interruptions", "--json"]):
            match = kn.common.scope_match("demo")
            fence = kn.common.gather_fence("demo")
            for member in members:
                self.assertTrue(match(member))
                self.assertEqual(fence(member), "quote")
            self.assertEqual(fence(other), "fenced")
            self.assertEqual(fence(big), "outside")
            if unregistered_link:
                self.assertEqual(fence(self.projects / "a-linked-outsider"), "fenced")
                self.assertEqual(fence(self.projects / "a-linked-nonmember"), "outside")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                kn.main()
        data = json.loads(buf.getvalue())
        self.assertEqual([r["project"] for r in data["projects"]], ["group/z-nested", "z-member"])
        self.assertEqual(data["decide_items"], 2)
        self.assertEqual(data["memory_unlinked_projects"], ["z-member"])
        self.assertFalse(any(blocked(p) for p in listed), listed)

    def test_scope_finds_members_behind_links_and_reports_one_it_cannot(self):
        kn = load_module("kn_links", self.plumb_bin / "knowledge-numbers")
        out = self.root / "outside"
        for name in ("fleet/svc", "fleet/other", "ext/app", "ext/lone"):
            (out / name).mkdir(parents=True)
        for name in ("group/member", "far"):
            (self.projects / name).mkdir(parents=True)
        (self.projects / "fleet").symlink_to(out / "fleet", target_is_directory=True)
        (self.projects / "group" / "app").symlink_to(out / "ext" / "app", target_is_directory=True)
        (self.projects / "far" / "lone").symlink_to(out / "ext" / "lone", target_is_directory=True)   # no member in far
        members = ["group/member"] + [str((out / n).resolve()) for n in ("fleet/svc", "ext/app", "ext/lone")]
        reg, unfound = ({"group/member": {}}, {"demo": {"repos": members}}), []
        real_iterdir, listed = Path.iterdir, []

        def iterdir(path):
            listed.append(os.path.realpath(path))
            return real_iterdir(path)

        with patch.object(kn, "PROJECTS", self.projects), patch.object(kn.common, "PROJECTS", self.projects), \
                patch.object(Path, "iterdir", iterdir):
            found = {str(p.relative_to(self.projects)) for p in kn.project_dirs("demo", None, reg, unfound)}
        self.assertLessEqual({"group/member", "fleet/svc", "group/app"}, found)
        self.assertNotIn("fleet/other", found)
        self.assertEqual(unfound, members[-1:])
        self.assertNotIn(os.path.realpath(self.projects / "far"), listed)

    def scoped_run(self, members):
        kn = load_module("kn_run", self.plumb_bin / "knowledge-numbers")
        reg = {"repos": {m: {} for m in members if not m.startswith("/")}, "scopes": {"demo": {"repos": members}}}
        out, err = io.StringIO(), io.StringIO()
        with patch.object(kn, "HOME", self.user), patch.object(kn, "PROJECTS", self.projects), \
                patch.object(kn, "VAULT", self.root / "vault"), patch.object(kn, "LAYER", None), \
                patch.object(kn.common, "PROJECTS", self.projects), \
                patch.object(kn.common, "scope_registry", return_value=(reg["repos"], reg["scopes"])), \
                patch.object(kn.common, "read_registry", return_value=(reg, False)), \
                patch.object(kn, "course_goals", return_value=[]), patch.object(kn, "wharf_goals", return_value=[]), \
                patch.object(kn, "claude_dirs", return_value=[self.user / ".claude"]), \
                patch.object(kn.common, "tool", return_value=None), \
                patch.object(sys, "argv", ["knowledge-numbers", "--scope", "demo", "--no-interruptions", "--json"]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kn.main()
        return kn, json.loads(out.getvalue()), err.getvalue()

    def test_scope_passes_a_folder_this_login_cannot_open(self):
        for name in ("group/ok", "group/shut", "g2/m"):
            (self.projects / name).mkdir(parents=True)
        for name in ("group/ok", "g2/m"):
            subprocess.run(["git", "init", "-q", str(self.projects / name)], check=True)
        (self.root / "far").mkdir()
        closed = {self.projects / "group" / "shut": 0, self.projects / "g2": 0o311}
        try:
            for path, mode in closed.items():
                path.chmod(mode)
            _, data, err = self.scoped_run(["group", "g2/m", str((self.root / "far").resolve())])
        finally:
            for path in closed:
                path.chmod(0o755)
        self.assertEqual([r["project"] for r in data["projects"]], ["g2/m", "group/ok"])
        self.assertIn("1 of the scope's repos lie outside", err)

    def test_a_member_met_through_another_ones_folder_is_not_reported_missing(self):
        target = self.root / "ext" / "m"
        target.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(target)], check=True)
        (self.projects / "g").mkdir(parents=True)
        (self.projects / "g" / "m").symlink_to(target, target_is_directory=True)
        _, data, err = self.scoped_run(["g", str(target.resolve())])
        self.assertEqual([r["project"] for r in data["projects"]], ["g/m"])
        self.assertNotIn("not counted", err)

    def test_scope_passes_a_group_folder_this_login_can_list_but_not_search(self):
        for name in ("group/ok", "g2/m"):
            (self.projects / name).mkdir(parents=True)
            subprocess.run(["git", "init", "-q", str(self.projects / name)], check=True)
        (self.root / "far").mkdir()
        shut = self.projects / "g2"
        for mode in (0o644, 0o444):
            with self.subTest(mode=oct(mode)):
                shut.chmod(mode)
                try:
                    _, data, _ = self.scoped_run(["group", "g2/m", str((self.root / "far").resolve())])
                finally:
                    shut.chmod(0o755)
                self.assertIn("group/ok", [r["project"] for r in data["projects"]])

    def test_an_unlinked_memory_beside_a_member_is_named_without_the_projects_folder(self):
        kn = load_module("kn_slug", self.plumb_bin / "knowledge-numbers")
        (self.root / "vault").mkdir()
        (self.projects / "foo").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.projects / "foo")], check=True)
        session = self.sessions / kn.slug(self.projects / "foo-wt")
        session.mkdir()
        (session / "s.jsonl").write_text('{"type":"user"}\n', encoding="utf-8")
        _, data, _ = self.scoped_run(["foo"])
        self.assertEqual(data["memory_unlinked_projects"], ["foo-wt"])

    def test_a_torn_registry_is_no_missing_scope(self):
        kn = load_module("kn_torn_start", self.plumb_bin / "knowledge-numbers")
        err = io.StringIO()
        with patch.object(kn.common, "read_registry", return_value=(None, True)), contextlib.redirect_stderr(err), \
                patch.object(sys, "argv", ["knowledge-numbers", "--scope", "demo"]):
            self.assertEqual(kn.main(), 2)
        self.assertIn("cannot be read, so no scope can be", err.getvalue())

    def test_a_registry_torn_during_a_scoped_run_judges_no_memory_and_ends_no_report(self):
        kn = load_module("kn_torn", self.plumb_bin / "knowledge-numbers")
        with patch.object(kn, "VAULT", self.root / "vault"), patch.object(kn, "PROJECTS", self.projects), \
                patch.object(kn.common, "read_registry", return_value=(None, True)), \
                patch.object(kn.common, "scope_registry", return_value=({}, {})), \
                contextlib.redirect_stderr(io.StringIO()):
            got = kn.memory_unlinked(0, dirs=[], scope="demo", registry=({}, {"demo": {"repos": []}}))
        self.assertEqual(got, [kn.UNREADABLE])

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
