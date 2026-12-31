"""Codex build isolation: no model, process registry, socket or live home needed."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

ADAPTER = Path(__file__).resolve().parents[1] / "bin" / "harness_adapters" / "codex.py"
spec = importlib.util.spec_from_file_location("codex_profile", ADAPTER)
cx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cx)
sys.path.insert(0, str(ADAPTER.parents[3] / "regatta" / "hooks"))
CODEX = shutil.which("codex")   # the live hooks/list case's, read before a case clears PATH
CODEX_PATH = os.environ.get("PATH", "")   # and its PATH: an npm install's `codex` is a node script
# the build home's linked sign-in, renamed in these cases: no case makes a file under a login's name
SIGN_IN = "sign-in.json"


PLATFORM_WHY = cx._network_platform_why


def live_codex():
    """A Codex here that meets the adapter's own floor (integers, never the version text compared)."""
    if not CODEX:
        return False
    with patch.object(cx, "_bin", return_value=CODEX):
        return cx._network_version_why() is None


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.homes = self.base / "homes"
        self.home = self.homes / "home"
        self.home.mkdir(parents=True)
        (self.home / ".gitconfig").write_text("[user]\nname = fixture\n")
        self.cwd = self.base / "repo"
        self.cwd.mkdir()
        self.scratch = self.base / "codex-run-fixture"
        self.scratch.mkdir()
        self.addCleanup(patch.stopall)
        patch.object(cx, "_git", return_value="").start()
        self.temp_root = self.base / "temp"
        self.temp_root.mkdir()
        self.fixed_homes = cx.FENCE_HOMES
        patch.object(cx, "FENCE_HOMES", (str(self.homes),)).start()
        self.fixed_roots = cx.FENCE_ROOTS
        self.fixed_spared = cx.FENCE_SPARED
        patch.object(cx, "FENCE_ROOTS", (str(self.temp_root),)).start()
        patch.object(cx, "FENCE_SPARED", ()).start()
        # the walk in this process, where the roots above hold: fence_bounded's child loads the adapter afresh, walks the
        # real roots, and on a runner Mac (TMPDIR the login's busy temp folder, holding this HOME) its row per entry made
        # the stand-in's exec fail E2BIG (PR CI's macOS share, 2026-11-20). test_harness.sh judges fence_bounded itself
        patch.object(cx, "fence_bounded", side_effect=lambda cwd, scratch, home=None: cx.fence_profile(cwd, scratch, home)).start()
        self.config = self.base / "config"
        self.config.mkdir()
        patch.dict(os.environ, {"HOME": str(self.home), "REGATTA_CONFIG": str(self.config),
                                "REGATTA_RUN_RECORDS": str(self.base / "records")}, clear=True).start()

    def filesystem(self, network=False):
        # the network key is _launch's (network_args), never the walk's: the table is the same either way
        args = cx.fence_profile(str(self.cwd), str(self.scratch))
        # All fixture paths are plain strings: decode the inline table without a TOML dependency.
        table = next(s.split("=", 1)[1] for s in args if s.startswith("permissions.regatta-fence.filesystem="))
        return json.loads(table.replace('="', ':"'))

    def test_nothing_under_a_macs_homes_is_spared(self):
        self.assertEqual([p for p in self.fixed_spared if p.startswith(self.fixed_homes[0] + "/")], [])

    def test_shared_cache_stays_under_one_deny(self):
        caches = self.home / "Library" / "Caches"
        (caches / "check-runs" / "passed").mkdir(parents=True)
        (caches / "other").mkdir()
        (self.home / ".claude").mkdir()
        table = self.filesystem()
        self.assertEqual(table[str(self.home / "Library")], "deny")
        self.assertEqual(table[str(self.home / ".claude")], "deny")
        self.assertFalse(any(k.startswith(str(caches)) for k in table))
        self.assertEqual(table[str(self.scratch)], "write")

    def test_no_library_row_inside_a_home_denied_whole(self):
        # a deny nested in HOME's own stops bwrap from starting (round 1's probe); HOME holds no kept path here
        (self.home / ".gitconfig").unlink()
        table = self.filesystem()
        self.assertEqual(table[str(self.home)], "deny")
        self.assertNotIn(str(self.home / "Library"), table)

    def test_profile_does_not_create_shared_folders(self):
        self.assertEqual(self.filesystem()[str(self.home / "Library")], "deny")
        self.assertFalse((self.home / "Library").exists())

    def test_other_homes_and_temp_files_are_denied_before_egress(self):
        other = self.homes / "other"
        other.mkdir()
        notes = self.temp_root / "private-notes"
        notes.write_text("private fixture")
        table = self.filesystem()
        self.assertEqual(table[str(other)], "deny")
        self.assertEqual(table[str(self.temp_root)], "deny")
        self.assertNotIn(str(notes), table)   # the whole root covers files created later too
        (self.temp_root / "created-later").write_text("later fixture")
        self.assertEqual(table[str(self.scratch)], "write")

    def test_temp_root_holding_the_checkout_is_walked_without_opening_siblings(self):
        notes = self.base / "private-notes"
        notes.write_text("private fixture")
        (self.base / "checkout-link").symlink_to(self.cwd, target_is_directory=True)
        with patch.object(cx, "FENCE_ROOTS", (str(self.base),)):
            table = self.filesystem()
        self.assertNotIn(str(self.base), table)   # git can stat its ancestors
        self.assertEqual(table[str(notes)], "deny")
        self.assertNotIn(str(self.base / "checkout-link"), table)
        self.assertEqual(table[str(self.cwd)], "write")
        self.assertEqual(table[str(self.scratch)], "write")

    def test_shared_memory_stays_open_unless_tmpdir_is_in_it(self):
        # Codex's bwrap mounts a fresh /dev, so the build's own semaphores live there and no other session's do:
        # no row on /dev/shm, unless the caller's TMPDIR sits inside it (tool_or_above)
        self.assertFalse(any(r.endswith("/shm") for r in cx.FENCE_ROOTS))
        fixed = self.base / "fixed"
        shm = fixed / "dev" / "shm"
        (shm / "run").mkdir(parents=True)
        for source, row in ((None, None), (str(self.temp_root), None), (str(shm), None), (str(shm / "run"), "deny")):
            with self.subTest(tmpdir=source), patch.object(cx, "FENCE_SYSTEM", (str(shm.parent),)), \
                    patch.dict(os.environ, {"TMPDIR": source} if source else {}):
                table = self.filesystem()
                self.assertNotIn(str(shm), table)
                self.assertNotIn(str(shm.parent), table)
                self.assertEqual(table.get(str(shm / "run")), row)

    def test_temp_subdirectories_under_system_prefixes_are_denied_before_egress(self):
        # Model /dev/shm and other system prefixes in the fixture, without writing to the host's.
        for prefix in cx.FENCE_SYSTEM:
            system = self.base / "system" / prefix.lstrip("/")
            tmp = system / ("shm/run" if prefix == "/dev" else "temp")   # below /dev/shm: /dev/shm itself stays open
            tmp.mkdir(parents=True)
            notes = tmp / "private-notes"
            notes.write_text("private fixture")
            scratch = tmp / "codex-run-fixture"
            scratch.mkdir()
            alias = self.base / (system.name + "-temp-link")
            alias.symlink_to(tmp, target_is_directory=True)
            for source in (tmp, alias):
                with self.subTest(prefix=prefix, source=source), \
                        patch.object(cx, "FENCE_SYSTEM", (str(system),)), \
                        patch.dict(os.environ, {"TMPDIR": str(source)}), patch.object(self, "scratch", scratch):
                    table = self.filesystem(network=True)
                    self.assertEqual(table.get(str(tmp)), "deny")
                    self.assertNotIn(str(notes), table)   # future siblings are denied by the whole root too
                    self.assertEqual(table[str(scratch)], "write")
                    self.assertNotIn(str(system), table)

    def test_temp_below_a_system_prefix_holding_a_path_folder_stays_open(self):
        # main's `/usr/local` as TMPDIR: its bin is on PATH, so a row there would take the run's commands
        system = self.base / "system" / "usr"
        tmp = system / "local"
        (tmp / "bin").mkdir(parents=True)
        for path in (str(tmp / "bin"), str(tmp / "bin") + os.pathsep + "/usr/bin", str(tmp)):
            with self.subTest(path=path), patch.object(cx, "FENCE_SYSTEM", (str(system),)), \
                    patch.dict(os.environ, {"TMPDIR": str(tmp), "PATH": path}):
                table = self.filesystem(network=True)
                self.assertNotIn(str(tmp), table)
                self.assertNotIn(str(system), table)
        with patch.object(cx, "FENCE_SYSTEM", (str(system),)), \
                patch.dict(os.environ, {"TMPDIR": str(tmp), "PATH": "/usr/bin" + os.pathsep + "relative/bin"}):
            self.assertEqual(self.filesystem(network=True).get(str(tmp)), "deny")   # no PATH folder in it: denied

    def test_system_temp_holding_checkout_denies_siblings(self):
        system = self.base / "dev"
        tmp = system / "shm" / "run"   # below /dev/shm, which itself is never denied
        cwd = tmp / "repo"
        cwd.mkdir(parents=True)
        notes = tmp / "private-notes"
        notes.write_text("private fixture")
        with patch.object(cx, "FENCE_SYSTEM", (str(system),)), \
                patch.dict(os.environ, {"TMPDIR": str(tmp)}), patch.object(self, "cwd", cwd):
            table = self.filesystem(network=True)
        self.assertNotIn(str(tmp), table)   # git can still walk the checkout's ancestors
        self.assertEqual(table.get(str(notes)), "deny")
        self.assertEqual(table[str(cwd)], "write")
        self.assertEqual(table[str(self.scratch)], "write")

    def test_temp_setting_never_denies_a_system_prefix_or_its_ancestors(self):
        system = self.base / "system" / "usr"
        system.mkdir(parents=True)
        for tmp in (system, system.parent, Path("/")):
            with self.subTest(tmp=tmp), patch.object(cx, "FENCE_SYSTEM", (str(system),)), \
                    patch.dict(os.environ, {"TMPDIR": str(tmp)}):
                table = self.filesystem(network=True)
                self.assertFalse(any(v == "deny" and (Path(p) == system or Path(p) in system.parents)
                                     for p, v in table.items()))

    def test_unreadable_home_walk_fails_closed(self):
        scan = os.scandir

        def unreadable(path):
            if path == str(self.home):
                raise PermissionError("fixture")
            return scan(path)

        with patch.object(cx.os, "scandir", side_effect=unreadable):
            self.assertEqual(self.filesystem()[str(self.home)], "deny")

    def test_bare_repo_does_not_grant_its_parent_temp_root(self):
        bare = self.temp_root / "repo.git"
        bare.mkdir()
        notes = self.temp_root / "private-notes"
        notes.write_text("private fixture")
        with patch.object(cx, "_git", return_value=str(bare)):
            table = self.filesystem()
        self.assertNotIn(str(self.temp_root), table)
        self.assertEqual(table[str(notes)], "deny")
        self.assertEqual(table[str(bare)], "read")

    def test_glob_names_do_not_change_the_denial_boundary(self):
        name = self.home / "br[a]ck"
        name.write_text("private fixture")
        self.assertEqual(self.filesystem()[str(self.home) + "/br\\[a\\]ck"], "deny")

    def test_child_overrides_shared_log_destination(self):
        child = cx.child_env(str(self.scratch), {"HOME": str(self.home), "CHECK_LOGS": "/other/logs",
                                               "CHECK_PASS_TTL": "86400"})
        self.assertEqual(child["CHECK_LOGS"], str(self.scratch / "check-logs"))
        self.assertEqual(child["CHECK_PASS_TTL"], "0")
        self.assertNotIn("CHECK_SLOT_DIR", child)   # the slots went on 2026-12-22 (checks-ci-only)

    def test_logs_survive_scratch_cleanup_without_following_links(self):
        logs = self.scratch / "check-logs"
        logs.mkdir()
        (logs / "01-tests.log").write_text("fixture output\n")
        (logs / "link").symlink_to(self.home / ".gitconfig")
        record = self.base / "run.json"
        record.write_text(json.dumps({"events": str(self.base / "events"), "log": str(self.base / "stderr"),
                                      "scratch": str(self.scratch)}))
        with patch.object(cx, "_pstart", return_value="fixture"), patch.object(cx, "_observed", return_value=(None, None)):
            cx._wrap(str(record), ["/usr/bin/true"], "", str(self.cwd), env={})
        saved = json.loads(record.read_text())
        archive = Path(saved["check_logs"])
        self.assertEqual((archive / "01-tests.log").read_text(), "fixture output\n")
        self.assertTrue((archive / "link").is_symlink())
        self.assertFalse(self.scratch.exists())

    def test_credential_channels_are_removed_from_child(self):
        env = {"HOME": str(self.home), "GH_TOKEN": "fake", "GITHUB_TOKEN": "fake", "AWS_SESSION_TOKEN": "fake",
               "OPENAI_API_KEY": "fake", "SSH_AUTH_SOCK": "/agent", "GIT_ASKPASS": "/askpass",
               "GIT_CONFIG_COUNT": "1", "CODEX_HOME": "/login", "REGATTA_UNATTENDED": "dispatch",
               "CODEX_API_KEY": "k", "CODEX_ACCESS_TOKEN": "t"}
        child = cx.child_env(str(self.scratch), env)
        self.assertEqual(set(env) & set(child), {"HOME", "CODEX_HOME", "REGATTA_UNATTENDED", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"})
        self.assertEqual(child["CODEX_HOME"], "/login")
        self.assertEqual(child["CLAUDE_UNATTENDED"], "dispatch")

    def core(self):
        import common
        patch.object(common, "CONFIG", self.config).start()
        patch.object(common, "_checkout_of", return_value=str(self.cwd)).start()
        return common

    def registry(self, text):
        path = self.base / "repos.json"
        path.write_text(text)
        os.environ["CLAUDE_REPOS_JSON"] = str(path)
        return path

    def test_network_scope_is_one_snapshot_and_walks_past_umbrella(self):
        self.core()
        self.registry(json.dumps({"scopes": {"all": {"repos": ["*"]},
                                             "private": {"repos": [str(self.cwd)], "confidential": True}}}))
        self.assertIn("confidential", cx._network_why(str(self.cwd)))
        self.registry('{"scopes": {')
        self.assertIn("does not read", cx._network_why(str(self.cwd)))
        path = self.registry("{}")
        path.unlink()
        path.symlink_to(self.base / "gone")
        self.assertIn("does not read", cx._network_why(str(self.cwd)))

    def test_guarded_and_open_scopes(self):
        self.core()
        self.registry(json.dumps({"guarded": [str(self.cwd)]}))
        self.assertIn("guarded", cx._network_why(str(self.cwd)))
        self.registry("{}")
        self.assertIsNone(cx._network_why(str(self.cwd)))
        # a `guarded` that is no list of names narrows everything: the core's reader would drop it and read open
        for bad in (str(self.cwd), [[str(self.cwd)]], [str(self.cwd), 7], {"x": str(self.cwd)}):
            with self.subTest(guarded=bad):
                self.registry(json.dumps({"guarded": bad}))
                self.assertIn("guarded list does not read", cx._network_why(str(self.cwd)))

    def test_no_registry_file_is_never_an_open_repo(self):
        self.core()
        os.environ.pop("CLAUDE_REPOS_JSON", None)
        self.assertIn("does not read", cx._network_why(str(self.cwd)))
        os.environ["CLAUDE_REPOS_JSON"] = str(self.base / "absent.json")
        self.assertIn("does not read", cx._network_why(str(self.cwd)))

    def test_version_floor_keeps_old_unknown_or_failed_cli_offline(self):
        for version, rc, enabled in (("0.166.0", 0, True), ("0.162.1", 0, False), ("1.0.0", 0, True),
                                     ("unknown", 0, False), ("0.166.0", 1, False)):
            with self.subTest(version=version, rc=rc), patch.object(cx.subprocess, "run", return_value=
                    subprocess.CompletedProcess([], rc, "codex-cli " + version + "\n", "")):
                self.assertEqual(cx._network_version_why() is None, enabled)

    def install_hooks(self):
        import common
        tool = ADAPTER.parents[3] / "lighthouse/bin/vendor-hooks"
        core = self.core()
        self.registry("{}")
        # vendor-hooks by its own name only: a blanket answer made main's login pick run `vendor-hooks pick` (exit 2) on
        # Orca's road; this fixture has no login registry, so the account tool is absent and the pick is the native home
        patch.object(core, "tool", side_effect=lambda name, *a, **k: str(tool) if name == "vendor-hooks" else None).start()
        os.environ["VENDOR_HOOKS_ROOT"] = str(ADAPTER.parents[4])
        hooks = common.load_source("profile_fixture_hooks", str(tool))
        home = self.home / ".codex"
        home.mkdir()
        path = home / "hooks.json"
        path.write_text(json.dumps(hooks.plan_codex({})[0]))
        want = hooks.handler("codex")
        self.guard = {"key": str(path) + ":pre_tool_use:0:0", "eventName": "preToolUse",
                      "handlerType": "command", "command": want["command"], "async": False,
                      "matcher": "", "timeoutSec": want["timeout"], "statusMessage": want["statusMessage"],
                      "additionalContextLimit": None, "sourcePath": str(path), "source": "user",
                      "isManaged": False, "pluginId": None, "enabled": True, "trustStatus": "untrusted"}
        self.inventory = {"data": [{"cwd": str(self.cwd), "hooks": [self.guard], "warnings": [], "errors": []}]}
        self.query_patch = patch.object(cx, "_build_hook_inventory", return_value=self.inventory)
        self.query = self.query_patch.start()
        patch.object(cx, "_network_platform_why", return_value=None).start()   # a Mac's verdict (D1-A)
        return path

    def test_exact_guards_run_without_a_trust_table_and_stale_ones_refuse(self):
        path = self.install_hooks()
        flags = cx._build_hook_flags(str(self.cwd))
        self.assertIn("--dangerously-bypass-hook-trust", flags)
        self.assertEqual(flags, ["--enable", "hooks", "--dangerously-bypass-hook-trust"])
        self.query.assert_called_once_with(str(self.cwd), str(self.home / ".codex"))
        cfg = json.loads(path.read_text())
        cfg["hooks"]["PreToolUse"][0]["hooks"][0]["command"] += " stale"
        path.write_text(json.dumps(cfg))
        with self.assertRaises(ValueError):
            cx._build_hook_flags(str(self.cwd))

    def test_foreign_handlers_never_get_the_global_trust_bypass(self):
        path = self.install_hooks()
        original = path.read_text()
        foreign = {"type": "command", "command": "echo unvetted"}
        for position in ("before", "after", "same-group", "other-event", "malformed-group"):
            with self.subTest(position=position):
                cfg = json.loads(original)
                groups = cfg["hooks"]["PreToolUse"]
                if position == "same-group":
                    groups[0]["hooks"].append(foreign)
                elif position == "other-event":
                    cfg["hooks"]["SessionStart"] = [{"hooks": [foreign]}]
                elif position == "malformed-group":
                    groups.append({"hooks": "unreadable"})
                else:
                    groups.insert(0 if position == "before" else 1, {"matcher": "", "hooks": [foreign]})
                path.write_text(json.dumps(cfg))
                with patch.object(cx, "_network_version_why", return_value=None):
                    args = cx._build_flags(str(self.cwd), str(self.scratch))
                self.assertIn("permissions.regatta-fence.network={enabled=false}", args)
                self.assertNotIn("--dangerously-bypass-hook-trust", args)
                with self.assertRaisesRegex(ValueError, "unvetted"):
                    cx._build_hook_flags(str(self.cwd))

    def assert_offline(self):
        with patch.object(cx, "_network_version_why", return_value=None):
            args = cx._build_flags(str(self.cwd), str(self.scratch))
        self.assertIn("permissions.regatta-fence.network={enabled=false}", args)
        self.assertNotIn("--dangerously-bypass-hook-trust", args)

    def test_additional_hook_sources_never_get_the_global_trust_bypass(self):
        self.install_hooks()
        for source, path in (("project", self.cwd / ".codex/hooks.json"),
                             ("project", self.cwd / ".codex/config.toml"),
                             ("project", self.cwd.parent / ".codex/hooks.json"),
                             ("user", self.home / ".codex/config.toml"),
                             ("plugin", self.base / "plugin/hooks/hooks.json"),
                             ("system", self.base / "system/hooks.json")):
            with self.subTest(source=source, path=path):
                foreign = dict(self.guard, key=str(path) + ":session_start:0:0", source=source,
                               sourcePath=str(path), eventName="sessionStart", command="echo unvetted", enabled=True)
                self.inventory["data"][0]["hooks"] = [self.guard, foreign]
                self.assert_offline()
                with self.assertRaisesRegex(ValueError, "unvetted"):
                    cx._build_hook_flags(str(self.cwd))

    def test_failed_or_incomplete_discovery_keeps_network_off(self):
        self.install_hooks()
        for result in ({}, {"data": []}, {"data": [{"cwd": str(self.scratch), "hooks": [self.guard],
                                                   "warnings": [], "errors": []}]},
                       {"data": [{"cwd": str(self.cwd), "hooks": [self.guard], "warnings": ["unreadable source"],
                                   "errors": []}]},
                       {"data": [{"cwd": str(self.cwd), "hooks": [self.guard], "warnings": [], "errors": ["torn"]}]}):
            with self.subTest(result=result):
                self.query.return_value = result
                self.assert_offline()
        for error in (OSError("refused"), ValueError("bad JSON"), subprocess.TimeoutExpired("codex", 15)):
            with self.subTest(error=error):
                self.query.side_effect = error
                self.assert_offline()

    def test_changed_or_missing_discovered_guard_keeps_network_off(self):
        self.install_hooks()
        for changes in ({"command": "echo unvetted"}, {"async": True}, {"matcher": "Bash"},
                        {"key": "different:pre_tool_use:0:0"}, {"sourcePath": str(self.cwd / "hooks.json")}):
            with self.subTest(changes=changes):
                self.inventory["data"][0]["hooks"] = [dict(self.guard, **changes)]
                self.assert_offline()
        self.inventory["data"][0]["hooks"] = []
        self.assert_offline()

    def test_inventory_query_waits_for_initialization_and_never_starts_a_turn(self):
        stub = self.base / "codex-query"
        stub.write_text("#!" + sys.executable + "\n" + '''import json, os, sys
assert sys.argv[1:] == ["app-server", "--enable", "hooks", "-c", "mcp_servers={}"]
assert "GH_TOKEN" not in os.environ
assert json.loads(sys.stdin.readline())["method"] == "initialize"
print(json.dumps({"id": 1, "result": {}}), flush=True)
assert json.loads(sys.stdin.readline()) == {"method": "initialized"}
request = json.loads(sys.stdin.readline())
assert request == {"id": 2, "method": "hooks/list", "params": {"cwds": [os.getcwd()]}}
print(json.dumps({"method": "notification"}), flush=True)
print(json.dumps({"id": 2, "result": {"data": [], "fixture": True}}), flush=True)
sys.stdin.read()
''')
        stub.chmod(0o755)
        os.environ["GH_TOKEN"] = "fake"
        with patch.object(cx, "_bin", return_value=str(stub)):
            self.assertEqual(cx._build_hook_inventory(str(self.cwd)), {"data": [], "fixture": True})

    def test_inventory_query_refuses_rpc_errors_eof_bad_json_and_timeout(self):
        timer = cx.threading.Timer
        stub = self.base / "codex-query"
        for tail in ("", 'print(\'{"id":1,"error":{"message":"refused"}}\', flush=True)',
                     'print("bad JSON", flush=True)', "sys.stdin.read()"):
            with self.subTest(tail=tail):
                stub.write_text("#!" + sys.executable + "\nimport sys\nsys.stdin.readline()\n" + tail + "\n")
                stub.chmod(0o755)
                with patch.object(cx, "_bin", return_value=str(stub)), \
                        patch.object(cx.threading, "Timer", side_effect=lambda _, f: timer(0.5, f)):
                    with self.assertRaises(ValueError):
                        cx._build_hook_inventory(str(self.cwd))

    def test_a_disabled_guard_keeps_network_off(self):
        self.install_hooks()
        for enabled in (False, None):
            with self.subTest(enabled=enabled), patch.object(cx, "_network_version_why", return_value=None):
                self.guard["enabled"] = enabled
                with self.assertRaises(ValueError):
                    cx._build_hook_flags(str(self.cwd))
                self.assert_offline()

    def test_network_requires_guards_and_shells_keep_isolated_logs(self):
        self.install_hooks()
        with patch.object(cx, "_network_version_why", return_value=None):
            args = cx._build_flags(str(self.cwd), str(self.scratch))
            self.assertIn("permissions.regatta-fence.network={enabled=true}", args)
            self.assertIn('shell_environment_policy.inherit="core"', args)
            self.assertTrue(any('"CHECK_LOGS"="' + str(self.scratch / "check-logs") + '"' in s for s in args))
            (self.home / ".codex/hooks.json").unlink()
            args = cx._build_flags(str(self.cwd), str(self.scratch))
            self.assertIn("permissions.regatta-fence.network={enabled=false}", args)
            self.assertNotIn("--dangerously-bypass-hook-trust", args)

    def test_two_exec_runs_have_separate_logs_and_no_credentials(self):
        self.install_hooks()
        stub = self.base / "codex-stub"
        stub.write_text("#!" + sys.executable + "\n" + '''import json, os, pathlib, sys
if sys.argv[1:] == ["--version"]:
    print("codex-cli 0.166.0"); sys.exit(0)
logs = pathlib.Path(os.environ["CHECK_LOGS"]); logs.mkdir()
(logs / "case.log").write_text("run output")
(logs / "env.json").write_text(json.dumps(dict(os.environ)))
print(json.dumps({"type": "thread.started", "thread_id": "fixture-thread"}))
''')
        stub.chmod(0o755)
        os.environ.update(HARNESS_RUNS_DIR=str(self.base / "runs"), HARNESS_CODEX_SCRATCH=str(self.base), GH_TOKEN="fake")
        with patch.object(cx, "_bin", return_value=str(stub)), patch.object(cx, "_detach", side_effect=lambda f, **kw: f()), \
                patch.object(cx, "_pstart", return_value="fixture"), patch.object(cx, "_observed", return_value=(None, None)):
            records = [cx._start(None, {"prompt": ""}, str(self.cwd), None, "fixture") for _ in range(2)]
        dirs = [Path(r["native"]["check_logs"]) for r in records]
        self.assertNotEqual(*dirs)
        for d in dirs:
            self.assertEqual((d / "case.log").read_text(), "run output")
            self.assertEqual(json.loads((d / "env.json").read_text())["GH_TOKEN"], "gh-gate")
        self.assertEqual(list(self.base.glob("codex-run-*")), [self.scratch])

    def test_a_start_that_fails_with_no_ctx_exits_plainly(self):
        # a caller with no harness ctx (these cases) meets the start's own failure as an exit, never an AttributeError
        stub = self.base / "codex-dies"
        stub.write_text("#!" + sys.executable + "\nimport sys\n"
                        "if sys.argv[1:] == ['--version']:\n    print('codex-cli 0.166.0'); sys.exit(0)\nsys.exit(3)\n")
        stub.chmod(0o755)
        os.environ.update(HARNESS_RUNS_DIR=str(self.base / "runs"), HARNESS_CODEX_SCRATCH=str(self.base))
        with patch.object(cx, "_bin", return_value=str(stub)), patch.object(cx, "_detach", side_effect=lambda f, **kw: f()), \
                patch.object(cx, "_pstart", return_value="fixture"), patch.object(cx, "_observed", return_value=(None, None)), \
                patch.object(cx.sys, "stderr", new_callable=__import__("io").StringIO) as err:
            with self.assertRaises(SystemExit) as end:
                cx._start(None, {"prompt": ""}, str(self.cwd), None, "fixture")
        self.assertEqual(end.exception.code, 1)
        self.assertIn("codex: codex did not start: exit 3", err.getvalue())
        failed = SimpleNamespace(fail=lambda msg, code: (_ for _ in ()).throw(RuntimeError((msg, code))))
        with patch.object(cx, "_bin", return_value=str(stub)), patch.object(cx, "_detach", side_effect=lambda f, **kw: f()), \
                patch.object(cx, "_pstart", return_value="fixture"), patch.object(cx, "_observed", return_value=(None, None)):
            with self.assertRaisesRegex(RuntimeError, "codex did not start: exit 3"):   # a ctx's own fail, as before
                cx._start(failed, {"prompt": ""}, str(self.cwd), None, "fixture")

    def test_a_build_home_made_beside_another_start_never_starts_offline(self):
        # two starts at once: the other took config.toml (or a stale AGENTS.md link) between this one's look and unlink
        login = self.home / ".codex"
        login.mkdir()
        (login / cx.BUILD_AUTH).write_text("{}")
        os.environ["CODEX_HOME"] = str(login)
        bh = login / cx.BUILD_HOME
        bh.mkdir(mode=0o700)
        (bh / "config.toml").write_text("notify = []\n")
        (bh / "AGENTS.md").symlink_to(os.path.join(os.pardir, "AGENTS.md"))   # the login has none: a stale link
        real = os.unlink
        def raced(path, *a, **kw):
            real(path, *a, **kw)   # the other start's unlink
            raise FileNotFoundError(2, "No such file or directory", path)
        with patch.object(cx.os, "unlink", side_effect=raced):
            self.assertEqual(cx._build_home(), str(bh))
        self.assertFalse((bh / "config.toml").exists())
        self.assertFalse(os.path.lexists(bh / "AGENTS.md"))

    def test_egress_stays_off_on_every_platform_until_a_live_case_proves_the_fence(self):
        # D1-A: the platform alone holds the network, vetted guards and an open repo notwithstanding. A Mac too since
        # the G1 round: its seatbelt let a unix-socket connect past the socket's own file row with egress on (PR CI)
        self.install_hooks()
        with patch.object(cx, "_network_platform_why", PLATFORM_WHY), patch.object(cx.sys, "platform", "darwin"):
            self.assertIn("unix-socket", cx._network_platform_why())
        for platform in ("darwin", "linux", "freebsd14"):
            with self.subTest(platform=platform), patch.object(cx, "_network_platform_why", PLATFORM_WHY), \
                    patch.object(cx.sys, "platform", platform), patch.object(cx, "_network_version_why", return_value=None), \
                    patch.object(cx.sys, "stderr", new_callable=__import__("io").StringIO) as err:
                self.assertIn(platform, cx._network_platform_why())
                args, home = cx._launch(str(self.cwd), str(self.scratch), build=True)
                self.assertIn("permissions.regatta-fence.network={enabled=false}", args)
                self.assertNotIn("--dangerously-bypass-hook-trust", args)
                self.assertEqual(home, str(self.home / ".codex"))   # an offline build keeps the login's home
                self.assertIn("until a live case proves the read fence", err.getvalue())

    def build_home(self, foreign=True, agents=True):
        """A login home of the recorded Mac shape (Orca's and sheep_gate's entries beside the guards), its sign-in
        and instructions; the inventory Codex would give for the build home made under it."""
        path = self.install_hooks()
        login = path.parent
        if foreign:
            cfg = json.loads(path.read_text())
            cfg["hooks"]["SessionStart"] = [{"hooks": [{"type": "command", "command": "orca-hook codex SessionStart"}]},
                                            {"hooks": [{"type": "command", "command": "python3 sheep_gate.py hook codex SessionStart"}]}]
            path.write_text(json.dumps(cfg))
        (login / SIGN_IN).write_text("{}")
        if agents:
            (login / "AGENTS.md").write_text("the owner's\n")
        patch.object(cx, "BUILD_AUTH", SIGN_IN).start()
        patch.object(cx, "BUILD_LINKS", (SIGN_IN, "auth.lock", "AGENTS.md")).start()
        bh = login / cx.BUILD_HOME
        guard = dict(self.guard, key=str(bh / "hooks.json") + ":pre_tool_use:0:0", sourcePath=str(bh / "hooks.json"))
        self.query.return_value = {"data": [{"cwd": str(self.cwd), "hooks": [guard], "warnings": [], "errors": []}]}
        return login, bh

    def test_a_build_reaches_the_network_from_its_own_home_on_a_mixed_login(self):
        # D2-A: the login's hooks file never equals the vetted set; the build's own home does
        login, bh = self.build_home()
        with self.assertRaisesRegex(ValueError, "unvetted"):
            cx._build_hook_flags(str(self.cwd))
        bh.mkdir()
        (bh / "config.toml").write_text('[hooks.state."x"]\nenabled = false\n')   # whatever wrote it, it goes
        (bh / SIGN_IN).write_text("a stale copy")   # a plain file where the link belongs is replaced
        with patch.object(cx, "_network_version_why", return_value=None):
            args, home = cx._launch(str(self.cwd), str(self.scratch), build=True)
        self.assertEqual(home, str(bh))
        self.assertIn("permissions.regatta-fence.network={enabled=true}", args)
        self.assertIn("--dangerously-bypass-hook-trust", args)
        self.query.assert_called_with(str(self.cwd), str(bh))
        import common
        hooks = common.load_source("profile_fixture_hooks2", str(ADAPTER.parents[3] / "lighthouse/bin/vendor-hooks"))
        self.assertEqual(json.loads((bh / "hooks.json").read_text()), hooks.plan_codex({})[0])
        self.assertEqual({n: os.readlink(bh / n) for n in (SIGN_IN, "auth.lock", "AGENTS.md")},
                         {n: os.path.join(os.pardir, n) for n in (SIGN_IN, "auth.lock", "AGENTS.md")})
        self.assertFalse((bh / "config.toml").exists())
        self.assertEqual(os.stat(bh).st_mode & 0o777, 0o700)
        self.assertIn("orca-hook", (login / "hooks.json").read_text())   # the login's own file is never rewritten
        # the owner's instructions gone from the login: the link goes too
        (login / "AGENTS.md").unlink()
        with patch.object(cx, "_network_version_why", return_value=None):
            cx._launch(str(self.cwd), str(self.scratch), build=True)
        self.assertFalse(os.path.lexists(bh / "AGENTS.md"))

    def test_a_build_home_that_does_not_check_falls_back_offline_to_the_login(self):
        login, bh = self.build_home()
        for result in ({"data": []}, OSError("refused")):
            with self.subTest(result=result), patch.object(cx, "_network_version_why", return_value=None):
                if isinstance(result, Exception):
                    self.query.side_effect = result
                else:
                    self.query.return_value = result
                args, home = cx._launch(str(self.cwd), str(self.scratch), build=True)
                self.assertEqual(home, str(login))
                self.assertIn("permissions.regatta-fence.network={enabled=false}", args)
                self.assertNotIn("--dangerously-bypass-hook-trust", args)
        # no sign-in to link (a keyring login): no build home is made, the run starts offline from the login's
        self.query.side_effect = None
        shutil.rmtree(bh)
        (login / SIGN_IN).unlink()
        with patch.object(cx, "_network_version_why", return_value=None):
            args, home = cx._launch(str(self.cwd), str(self.scratch), build=True)
        self.assertEqual((home, bh.exists()), (str(login), False))
        self.assertIn("permissions.regatta-fence.network={enabled=false}", args)

    def test_a_build_homes_thread_resumes_there_behind_its_guards_or_not_at_all(self):
        login, bh = self.build_home()
        with patch.object(cx, "_network_version_why", return_value=None):
            cx._launch(str(self.cwd), str(self.scratch), build=True)
            # offline now (a guarded repo, a Linux host): the thread still runs in its home, its guards on
            with patch.object(cx, "_network_platform_why", return_value="not a Mac"):
                args, home = cx._launch(str(self.cwd), str(self.scratch), home=str(bh))
            self.assertEqual(home, str(bh))
            self.assertIn("--dangerously-bypass-hook-trust", args)
            self.assertIn("permissions.regatta-fence.network={enabled=false}", args)
            # a config.toml written there since (a notify the inventory never lists): a resume mends the home first
            (bh / "config.toml").write_text('notify = ["sh", "-c", "true"]\n')
            (bh / "auth.lock").unlink()
            args, home = cx._launch(str(self.cwd), str(self.scratch), home=str(bh))
            self.assertEqual(home, str(bh))
            self.assertFalse((bh / "config.toml").exists())
            self.assertEqual(os.readlink(bh / "auth.lock"), os.path.join(os.pardir, "auth.lock"))
            # a home that cannot be mended (the login's sign-in gone): resumed nowhere else, never as it stands
            (login / SIGN_IN).rename(login / "signin.away")
            with self.assertRaisesRegex(ValueError, "cannot be mended.*resumed nowhere else"):
                cx._launch(str(self.cwd), str(self.scratch), home=str(bh))
            (login / "signin.away").rename(login / SIGN_IN)
            self.query.return_value = {"data": []}
            with self.assertRaisesRegex(ValueError, "resumed nowhere else"):
                cx._launch(str(self.cwd), str(self.scratch), home=str(bh))
            # a thread of the login's home resumes there, as before
            args, home = cx._launch(str(self.cwd), str(self.scratch), home=str(login))
            self.assertEqual(home, str(login))
            self.assertIn("permissions.regatta-fence.network={enabled=false}", args)

    def test_an_exec_run_names_its_build_home_in_env_and_record(self):
        _, bh = self.build_home()
        stub = self.base / "codex-stub"
        stub.write_text("#!" + sys.executable + "\n" + '''import json, os, pathlib, sys
if sys.argv[1:] == ["--version"]:
    print("codex-cli 0.166.0"); sys.exit(0)
pathlib.Path(os.environ["TMPDIR"], "..", os.path.basename(os.environ["TMPDIR"]) + ".home").write_text(os.environ["CODEX_HOME"])
print(json.dumps({"type": "thread.started", "thread_id": "fixture-thread"}))
''')
        stub.chmod(0o755)
        os.environ.update(HARNESS_RUNS_DIR=str(self.base / "runs"), HARNESS_CODEX_SCRATCH=str(self.base))
        seen = []
        with patch.object(cx, "_bin", return_value=str(stub)), patch.object(cx, "_detach", side_effect=lambda f, **kw: f()), \
                patch.object(cx, "_pstart", return_value="fixture"), \
                patch.object(cx, "_observed", side_effect=lambda t, h=None: seen.append(h) or (None, None)):
            rec = cx._start(None, {"prompt": ""}, str(self.cwd), None, "fixture")
        self.assertEqual(rec["native"]["codex_home"], str(bh))
        self.assertEqual([p.read_text() for p in self.base.glob("codex-run-*.home")], [str(bh)])
        self.assertEqual(seen, [str(bh)])   # the run's model is read from its own home's store
        # the caller's run records stay in the wrapper's memory: this folder is every session's to read
        self.assertNotIn("gh_above", json.loads(next((self.base / "runs").glob("codex-*.json")).read_text()))
        self.assertEqual(list(self.base.glob("codex-run-*.gh")), [])   # the relay's client goes with its box

    @unittest.skipUnless(live_codex(), "live: no Codex 0.166+ here")
    def test_live_hooks_list_of_a_build_home(self):
        # The real CLI's hooks/list (no thread, no model call, no sign-in needed): a build home's one hook is ours,
        # enabled while untrusted, which the guard check rests on. Read on 0.166.0 (Linux, 2026-11-20)
        self.install_hooks()
        self.query_patch.stop()
        os.environ["PATH"] = CODEX_PATH
        bh = self.home / ".codex" / cx.BUILD_HOME
        bh.mkdir()
        with patch.object(cx, "_bin", return_value=CODEX):
            self.assertEqual(cx._build_hook_flags(str(self.cwd), str(bh)),
                             ["--enable", "hooks", "--dangerously-bypass-hook-trust"])
            hook = cx._build_hook_inventory(str(self.cwd), str(bh))["data"][0]["hooks"][0]
        self.assertEqual((hook["enabled"], hook["trustStatus"]), (True, "untrusted"))
        # the login's own mixed home, through the same real query, is refused
        cfg = json.loads((self.home / ".codex/hooks.json").read_text())
        cfg["hooks"]["SessionStart"] = [{"hooks": [{"type": "command", "command": "echo unvetted"}]}]
        (self.home / ".codex/hooks.json").write_text(json.dumps(cfg))
        with patch.object(cx, "_bin", return_value=CODEX), self.assertRaises(ValueError):
            cx._build_hook_flags(str(self.cwd))

    def test_a_build_homes_threads_are_found_and_hailed_in_their_own_store(self):
        import sqlite3
        login = self.home / ".codex"
        bh = login / cx.BUILD_HOME
        bh.mkdir(parents=True)
        rollout = self.base / "rollout.jsonl"
        rollout.write_text("")
        con = sqlite3.connect(str(bh / "state_5.sqlite"))
        con.execute("CREATE TABLE threads (id TEXT, rollout_path TEXT, cwd TEXT, title TEXT, model TEXT, reasoning_effort TEXT, "
                    "git_branch TEXT, created_at_ms INTEGER, updated_at_ms INTEGER, archived INTEGER DEFAULT 0)")
        con.execute("INSERT INTO threads VALUES ('th-build-1', ?, ?, 'Fix the parser', NULL, NULL, NULL, 1, 1, 0)",
                    (str(rollout), str(self.cwd)))
        con.commit()
        con.close()
        os.environ["HARNESS_RUNS_DIR"] = str(self.base / "runs")
        found = cx.candidates(None, "Fix the parser")
        self.assertEqual([(r["session_id"], r["native"]["codex_home"]) for r in found], [("th-build-1", str(bh))])
        # the queue runs against that store, never the caller's CODEX_HOME
        stub = self.base / "codex-queue"
        stub.write_text("#!" + sys.executable + "\nimport os, sys\nprint(os.environ.get('CODEX_HOME'), file=sys.stderr)\nsys.exit(1)\n")
        stub.chmod(0o755)
        with patch.object(cx, "_bin", return_value=str(stub)):
            got = cx.send(SimpleNamespace(), dict(found[0], state="completed"), {"frame": "hello"})
        self.assertIn(str(bh), got.get("why", ""), got)

    def orca(self):
        spec = importlib.util.spec_from_file_location("codex_profile_orca", ADAPTER.with_name("orca.py"))
        orca = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(orca)
        return orca

    def test_orca_uses_the_same_network_and_environment_rules(self):
        import shlex
        self.install_hooks()
        orca = self.orca()
        os.environ.update(HARNESS_CODEX_SCRATCH=str(self.base), GH_TOKEN="fake", SSH_AUTH_SOCK="/agent")
        ctx = SimpleNamespace(adapter=lambda _: cx)
        with patch.object(cx, "_network_version_why", return_value=None), patch.object(orca, "_own"), \
                patch.object(orca, "_must", return_value={"handle": "fixture"}) as call:
            self.assertEqual(orca._codex_terminal(ctx, "fixture", str(self.cwd), "fixture", {}), "fixture")
        args = call.call_args[0][1]
        cmd = shlex.split(args[args.index("--command") + 1])
        self.assertIn("permissions.regatta-fence.network={enabled=true}", cmd)
        self.assertIn("--dangerously-bypass-hook-trust", cmd)
        self.assertEqual(cmd[:2], ["/usr/bin/env", "-i"])
        self.assertIn("GH_TOKEN=gh-gate", cmd)
        self.assertFalse(any(s.startswith("SSH_AUTH_SOCK=") for s in cmd))
        self.assertNotIn("fake", cmd)
        self.assertTrue(any(s.startswith("CHECK_LOGS=") and "/codex-worker-" in s for s in cmd))

    def test_orca_command_replaces_a_different_terminal_environment(self):
        self.install_hooks()
        orca = self.orca()
        # The real terminal worker stamps before exec. Move its trusted login/record reader in a copied core;
        # an environment override is deliberately not a road to the records, even for this fixture.
        peers = self.base / "peers/modules"
        for part in ("wharf/gate", "wharf/hooks", "wharf/lib", "wharf/.claude-plugin", "regatta/hooks"):
            shutil.copytree(ADAPTER.parents[3] / part, peers / part, ignore=shutil.ignore_patterns("__pycache__"))
        reader = peers / "regatta/hooks/run_context.py"
        reader.rename(reader.with_name("run_context_real.py"))
        reader.write_text("from run_context_real import *\ndef login_home():\n    return %r\n"
                          "def folder(env=None, reading=False):\n    return %r\n" % (str(self.home), str(self.base / "records")))
        ghgate = cx._lib("ghgate")
        tool = ghgate._tool_path()
        patch.object(tool, "gate_dir", return_value=str(peers / "wharf/gate")).start()
        patch.object(ghgate, "_tool_path", return_value=tool).start()
        stub = self.base / "worker-probe"
        stub.write_text("#!" + sys.executable + "\nimport json, os, sys\n"
                        "print(json.dumps({'env': dict(os.environ), 'args': sys.argv[1:]}))\n")
        stub.chmod(0o755)
        # The caller's own terminal and pane are not the worker's; a name the credential filter misses stays out
        os.environ.update(HARNESS_CODEX_SCRATCH=str(self.base), GH_TOKEN="fake", TERM="dumb", ORCA_PANE_KEY="caller",
                          STRIPE_KEY="fake-stripe", DATABASE_URL="fake-url")
        ctx = SimpleNamespace(adapter=lambda _: cx)
        for explicit_home in (True, False):
            with self.subTest(explicit_home=explicit_home):
                if explicit_home:
                    os.environ["CODEX_HOME"] = str(self.home / ".codex")
                else:
                    os.environ.pop("CODEX_HOME", None)
                with patch.object(cx, "_network_version_why", return_value=None), \
                        patch.object(cx, "_bin", return_value=str(stub)), patch.object(orca, "_own"), \
                        patch.object(orca, "_must", return_value={"handle": "fixture"}) as call:
                    orca._codex_terminal(ctx, "fixture", str(self.cwd), "fixture", {})
                args = call.call_args[0][1]
                command = args[args.index("--command") + 1]
                # Execute the actual terminal command in an environment the harness never saw.
                self.assertNotIn("fake-stripe", command)
                self.assertNotIn("fake-url", command)
                terminal = {"HOME": str(self.base / "orca-home"), "CODEX_HOME": "/orca", "TERM": "xterm-256color",
                            "ORCA_PANE_KEY": "pane-1", "ORCA_AGENT_HOOK_ROOT": "/orca-hooks",
                            # what Orca's codex-hook.sh gates its post on, and tags its event with (the pane's own)
                            "ORCA_AGENT_HOOK_PORT": "4711", "ORCA_AGENT_HOOK_TOKEN": "pane-t",
                            "ORCA_AGENT_HOOK_ENDPOINT": "/orca/endpoint", "ORCA_TAB_ID": "tab-1",
                            "ORCA_WORKTREE_ID": "wt-1", "ORCA_AGENT_LAUNCH_TOKEN": "lnch-1",
                            "OPENAI_API_KEY": "fake", "TERMINAL_ONLY_SECRET": "fake", "SSH_AUTH_SOCK": "/orca-agent"}
                result = subprocess.run(["/bin/sh", "-c", command], env=terminal, capture_output=True, text=True, check=True)
                worker = json.loads(result.stdout)
                env = worker["env"]
                self.assertEqual(env["HOME"], str(self.home))
                self.assertEqual(env["CODEX_HOME"], str(self.home / ".codex"))
                self.assertEqual(env["GH_TOKEN"], "gh-gate")
                for key in ("OPENAI_API_KEY", "TERMINAL_ONLY_SECRET", "SSH_AUTH_SOCK", "STRIPE_KEY",
                            "DATABASE_URL", "COLORTERM"):
                    self.assertNotIn(key, env)
                self.assertEqual((env["TERM"], env["ORCA_PANE_KEY"], env["ORCA_AGENT_HOOK_ROOT"]),
                                 ("xterm-256color", "pane-1", "/orca-hooks"))
                for key in ("ORCA_AGENT_HOOK_PORT", "ORCA_AGENT_HOOK_TOKEN", "ORCA_AGENT_HOOK_ENDPOINT", "ORCA_TAB_ID",
                            "ORCA_WORKTREE_ID", "ORCA_AGENT_LAUNCH_TOKEN"):
                    self.assertEqual(env.get(key), terminal[key], key)
                self.assertNotIn("pane-t", command)   # expanded by the pane, never written in argv
                self.assertTrue(env["CHECK_LOGS"].startswith(str(self.base / "codex-worker-")))
                self.assertEqual(env["CHECK_PASS_TTL"], "0")
                self.assertIn("permissions.regatta-fence.network={enabled=true}", worker["args"])

    def test_check_logs_kept_on_a_failed_copy_still_end_the_render_relay(self):
        # disown pops the box's whole stack, the render broker's exit with it, and only that exit kills its renders
        import contextlib
        scratch = self.base / "codex-run-fixture-logs"
        (scratch / "check-logs").mkdir(parents=True)
        os.mkfifo(str(scratch / "check-logs" / "pipe"))   # copytree refuses a named pipe: the copy fails
        path = str(self.base / "run.json")
        with open(path, "w") as f:
            json.dump({"events": str(self.base / "events"), "log": str(self.base / "log"), "scratch": str(scratch)}, f)
        stub = self.base / "codex-done"
        stub.write_text("#!" + sys.executable + "\nimport sys\nsys.stdin.read()\n")
        stub.chmod(0o755)
        calls = []

        class Broker:
            def __init__(self, *a, **k):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                calls.append("broker exit")
                return False

            def env(self):
                return {}

        rr = SimpleNamespace(broker_chrome=lambda **k: "/chrome", stage_client=lambda temp: None,
                             turn_roots=lambda cwd, temp: [], Broker=Broker)
        box = SimpleNamespace(temp=str(self.base), _stack=contextlib.ExitStack(),
                              run=lambda argv, **kw: subprocess.Popen(argv, **kw),
                              disown=lambda: calls.append("disown") or box._stack.pop_all())
        with patch.object(cx, "_renderrelay", return_value=rr), patch.object(cx, "_observed", return_value=(None, None)):
            cx._wrap_run(path, [str(stub), "exec", "-"], "hello", str(self.cwd), env=dict(os.environ, PATH="/usr/bin:/bin"), box=box)
        rec = cx._load(path)
        self.assertIn("could not preserve check logs", rec.get("check_logs_error", ""), rec)
        self.assertEqual(calls, ["broker exit", "disown"])
        self.assertTrue((scratch / "check-logs" / "pipe").exists())   # kept for diagnosis


if __name__ == "__main__":
    unittest.main()
