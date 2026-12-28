"""Synthetic MCP rows and scope registries; no connections or tool arguments."""
from contextlib import nullcontext
import io
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODULE.parent / "regatta" / "tests"))
import own_config

T = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else Path("")
own_config.own(T, "connector_guard.sh")
sys.path.insert(0, str(MODULE / "hooks"))
import connector_guard as guard


class Connectors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.user, self.config = self.root / "user", self.root / "config"
        self.projects = self.user / "projects"
        self.inside, self.outside = self.projects / "privy", self.projects / "public"
        for path in (self.inside, self.outside, self.config / "lighthouse", self.config / "wharf",
                     self.config / "regatta", self.user / ".claude"):
            path.mkdir(parents=True, exist_ok=True)
        self.rows_path = self.config / "lighthouse" / "connectors.json"
        self.registry_path = self.config / "wharf" / "repos.json"
        self.accounts_path = self.config / "lighthouse" / "accounts.json"
        # another login's home on this Mac: a home named here must exist to count as one
        (self.root / "w-config").mkdir()
        self.write(self.accounts_path, {"accounts": [{"label": "acct-w", "home": str(self.user / ".claude")}]})
        self.registry = {"repos": {"privy": {}, "public": {}},
                         "scopes": {"scope-w": {"repos": ["privy"], "confidential": True}}}
        self.write(self.registry_path, self.registry)
        self.server = "plugin_example_slack"
        self.tool = "mcp__" + self.server + "__slack_read_channel"
        self.env = {"HOME": str(self.user), "REGATTA_CONFIG": str(self.config),
                    "CLAUDE_REPOS_JSON": str(self.registry_path), "ACCOUNTS_FILE": str(self.accounts_path),
                    "CLAUDE_PROJECT_DIR": str(self.outside), "PATH": os.environ.get("PATH", ""),
                    "PYTHONDONTWRITEBYTECODE": "1"}

    @staticmethod
    def write(path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def rows(self, scope="open", label="*", server=None):
        self.write(self.rows_path, {"closed": ["slack"], "servers": {label: {server or self.server: scope}}})

    def run_guard(self, tool=None, cwd=None, explain=False, label=None, transcript=None, script=None):
        tool = self.tool if tool is None else tool
        cwd = self.outside if cwd is None else cwd
        args = [sys.executable, str(script or MODULE / "hooks" / "connector_guard.py")]
        data = {"tool_name": tool, "cwd": str(cwd), "tool_input": {}}
        if transcript:
            data["transcript_path"] = str(transcript)
        if explain:
            args += ["--explain", tool.split("__", 2)[1], "--cwd", str(cwd)]
            if label is not None:
                args += ["--login", label]
            if transcript:
                args += ["--transcript", str(transcript)]
            if self.env.get("CLAUDE_PROJECT_DIR"):
                # the hook reads its start folder from the environment; explain is told it
                args += ["--project-dir", self.env["CLAUDE_PROJECT_DIR"]]
        result = subprocess.run(args, input=json.dumps(data), env=self.env, capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.stderr, "")
        if explain:
            value = json.loads(result.stdout)
            self.assertEqual(result.returncode, 0 if value["decision"] == "pass" else 3)
            return value
        self.assertEqual(result.returncode, 0)
        if not result.stdout:
            return None
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertEqual(output["permissionDecision"], "deny")
        return output["permissionDecisionReason"]

    def expect(self, number, allow, **kwargs):
        actual = self.run_guard(**kwargs)
        if allow:
            self.assertIsNone(actual)
        else:
            self.assertIn(f"verdict {number}:", actual)
        return actual

    def identity_rows(self, kind="direct"):
        row = {"label": "acct-w", "home": str(self.user / ".claude")}
        orca = {}
        if kind != "direct":
            row = {"label": "acct-w", "via": "orca"}
            orca = {"acct-w": {"home": str(self.user / ".claude")}}
        self.write(self.accounts_path, {"accounts": [] if kind == "implicit" else [row]})
        self.write(self.user / ".claude" / "account-orca.json", orca)
        self.write(self.rows_path, {"closed": ["slack"], "servers": {
            "*": {self.server: "open"}, "acct-w": {self.server: "scope-w"}}})

    def identity_main(self, explain=False, missing_core=False):
        common = guard.core()
        argv = ["connector_guard.py"]
        if explain:
            argv += ["--explain", self.server, "--cwd", str(self.outside)]
        payload = json.dumps({"tool_name": self.tool, "cwd": str(self.outside), "tool_input": {}})
        output = io.StringIO()
        unavailable = patch.object(guard, "core", side_effect=guard.CoreMissing("absent")) if missing_core else nullcontext()
        with patch.object(common, "CONFIG", self.config), patch.object(common, "PROJECTS", self.projects), \
                patch.object(guard.fence, "CONFIG", str(self.config)), patch.object(guard, "CONFIG", self.config), \
                patch.object(guard, "ROWS", self.rows_path), patch.dict(os.environ, self.env, clear=True), \
                patch.object(sys, "argv", argv), patch.object(sys, "stdin", io.StringIO(payload)), \
                patch.object(sys, "stdout", output), unavailable:
            status = guard.main()
        if explain:
            result = json.loads(output.getvalue())
            self.assertEqual(status, 0 if result["decision"] == "pass" else 3)
            return result["verdict"], result["reason"]
        self.assertEqual(status, 0)
        if not output.getvalue():
            return None, ""
        result = json.loads(output.getvalue())["hookSpecificOutput"]
        self.assertEqual(result["permissionDecision"], "deny")
        reason = result["permissionDecisionReason"]
        return int(re.search(r"verdict (\d+):", reason)[1]), reason

    def test_identity_read_failures_never_select_wildcard_open(self):
        read_text = Path.read_text
        orca = self.user / ".claude" / "account-orca.json"
        for kind in ("direct", "orca", "implicit"):
            for missing_core in (False, True):
                self.identity_rows(kind)
                expected = 6 if missing_core else 5
                self.assertEqual(self.identity_main(missing_core=missing_core)[0], expected)
                for path in (self.accounts_path, orca):
                    saved = read_text(path)
                    for failure in ("json", "permission"):
                        def denied(p, *args, **kwargs):
                            if p == path:
                                raise PermissionError("synthetic identity read refused")
                            return read_text(p, *args, **kwargs)

                        if failure == "json":
                            path.write_text("{")
                        blocked = patch.object(Path, "read_text", denied) if failure == "permission" else nullcontext()
                        with blocked:
                            for explain in (False, True):
                                with self.subTest(kind=kind, missing_core=missing_core, path=path.name,
                                                  failure=failure, explain=explain):
                                    number, reason = self.identity_main(explain, missing_core)
                                    self.assertEqual(number, 6)
                                    self.assertIn(path.name, reason)
                        path.write_text(saved)

    def test_successful_unlabeled_identity_still_uses_wildcard(self):
        self.identity_rows()
        orca = self.user / ".claude" / "account-orca.json"
        elsewhere = {"label": "acct-w", "home": str(self.root / "w-config")}
        for accounts in ([elsewhere], [elsewhere, {"label": "acct-other", "home": str(self.root / "another-config")}]):
            self.write(self.accounts_path, {"accounts": accounts})
            self.assertEqual(self.identity_main()[0], None)
            self.assertEqual(self.identity_main(explain=True)[0], 3)
        # A named login with no home here may be this session: it refuses rather than read `*`.
        for accounts in ([], [{"label": "acct-other", "home": str(self.root / "another-config")}]):
            self.write(self.accounts_path, {"accounts": accounts})
            self.assertEqual(self.identity_main()[0], 6)
        self.accounts_path.unlink()
        orca.unlink()
        self.assertEqual(self.identity_main()[0], 6)
        self.write(self.rows_path, {"closed": ["slack"], "servers": {
            "*": {self.server: "open"}, "acct-w": {"plugin_example_other": "scope-w"}}})
        self.assertEqual(self.identity_main()[0], None)
        self.assertEqual(self.identity_main(explain=True)[0], 3)
        self.write(self.rows_path, {"closed": ["slack"], "servers": {
            "*": {self.server: "open"}, "acct-w": {self.server: "scope-w"}}})
        # No accounts file must not hide an identity still present in Orca's read-back.
        self.write(orca, {"acct-w": {"home": str(self.user / ".claude")}})
        self.assertEqual(self.identity_main()[0], 5)

    def test_bad_identity_shapes_and_dangling_links_refuse(self):
        orca = self.user / ".claude" / "account-orca.json"
        documents = ((self.accounts_path, [[], {"accounts": {}}, {"accounts": [1]}]),
                     (orca, [[], {"acct-w": []}]))
        for path, bad in documents:
            for doc in bad:
                self.identity_rows("orca")
                self.write(path, doc)
                with self.subTest(path=path.name, doc=doc):
                    self.assertEqual(self.identity_main()[0], 6)
            self.identity_rows("orca")
            path.unlink()
            path.symlink_to(self.root / "missing-identity")
            self.assertEqual(self.identity_main()[0], 6)
            path.unlink()

    def test_orca_identity_is_resolved_from_one_checked_read(self):
        self.identity_rows("orca")
        orca = self.user / ".claude" / "account-orca.json"
        read_text = Path.read_text
        reads = []

        def once(path, *args, **kwargs):
            if path == orca:
                if reads:
                    raise PermissionError("synthetic second identity read refused")
                reads.append(path)
            return read_text(path, *args, **kwargs)

        with patch.object(guard, "CONFIG", self.config), patch.dict(os.environ, self.env, clear=True), \
                patch.object(Path, "read_text", once):
            self.assertEqual(guard.login(), "acct-w")
        self.assertEqual(reads, [orca])

    def test_overlay_without_accounts_refuses_a_login_row(self):
        self.identity_rows("direct")
        (self.config / "regatta" / "overlay").write_text("x", encoding="utf-8")
        self.accounts_path.unlink()
        del self.env["ACCOUNTS_FILE"]
        self.assertEqual(self.identity_main()[0], 6)
        self.write(self.rows_path, {"closed": ["slack"], "servers": {"*": {self.server: "open"}}})
        self.assertEqual(self.identity_main()[0], None)

    def test_overlay_accounts_relinked_mid_read_refuses(self):
        # `ln -sfn` unlinks before it links: the file exists at any earlier check and is gone at the read.
        self.identity_rows("direct")
        (self.config / "regatta" / "overlay").write_text("x", encoding="utf-8")
        del self.env["ACCOUNTS_FILE"]
        read_text = Path.read_text

        def relinked(path, *args, **kwargs):
            if path == self.accounts_path:
                raise FileNotFoundError(str(path))
            return read_text(path, *args, **kwargs)

        with patch.object(Path, "read_text", relinked):
            self.assertEqual(self.identity_main()[0], 6)
            self.assertEqual(self.identity_main(explain=True)[0], 6)

    def test_unmatched_session_and_named_logins_with_and_without_core(self):
        # P1: a registry Orca row no server row names, unread back, never refuses another login's server.
        self.write(self.accounts_path, {"accounts": [{"label": "acct-w", "home": str(self.root / "w-config")},
                                                     {"label": "acct-p", "via": "orca"}]})
        self.write(self.user / ".claude" / "account-orca.json", {})
        self.write(self.rows_path, {"closed": ["slack"], "servers": {
            "*": {self.server: "open"}, "acct-w": {self.server: "scope-w"}}})
        for missing_core in (False, True):
            with self.subTest(case="P1", missing_core=missing_core):
                self.assertEqual(self.identity_main(missing_core=missing_core)[0], None)
        # P2/implicit: an owner in no registry row, read back without a home or not at all, refuses.
        self.write(self.rows_path, {"closed": ["slack"], "servers": {
            "*": {self.server: "open"}, "acct-o": {self.server: "scope-w"}}})
        for read_back in ({"acct-o": {"provider": "claude"}}, {}):
            self.write(self.user / ".claude" / "account-orca.json", read_back)
            for missing_core in (False, True):
                with self.subTest(case="P2", read_back=read_back, missing_core=missing_core):
                    number, reason = self.identity_main(missing_core=missing_core)
                    self.assertEqual(number, 6)
                    self.assertIn("acct-o", reason)

    def test_explain_refuses_a_tool_name(self):
        self.rows("open")
        for name in (self.tool, "plugin__example_slack"):
            with self.subTest(name=name):
                result = subprocess.run([sys.executable, str(MODULE / "hooks" / "connector_guard.py"), "--explain", name,
                                         "--cwd", str(self.outside)], env=self.env, capture_output=True, text=True, timeout=30)
                self.assertEqual((result.returncode, json.loads(result.stdout)["verdict"]), (3, 7))

    def test_orca_login_without_read_back_refuses_its_server(self):
        # A `via: orca` login that orca-sync never read back on this Mac may be this session.
        orca = self.user / ".claude" / "account-orca.json"
        for read_back in ({}, None):
            self.identity_rows("orca")
            if read_back is None:
                orca.unlink()
            else:
                self.write(orca, read_back)
            with self.subTest(read_back=read_back):
                number, reason = self.identity_main()
                self.assertEqual(number, 6)
                self.assertIn("orca-sync", reason)
                self.assertEqual(self.identity_main(explain=True)[0], 6)
                self.assertEqual(self.identity_main(missing_core=True)[0], 6)
        # A login row naming only another server leaves this one to `*`.
        self.write(self.rows_path, {"closed": ["slack"], "servers": {
            "*": {self.server: "open"}, "acct-w": {"plugin_example_other": "scope-w"}}})
        self.assertEqual(self.identity_main(explain=True)[0], 3)

    def test_stale_orca_home_is_no_home_here(self):
        # An Orca read-back whose recorded home is gone on this Mac names no home here.
        self.identity_rows("orca")
        self.write(self.user / ".claude" / "account-orca.json", {"acct-w": {"home": str(self.root / "orca-gone")}})
        self.env["CLAUDE_CONFIG_DIR"] = str(self.root / "orca-new")
        (self.root / "orca-new").mkdir()
        number, reason = self.identity_main()
        self.assertEqual(number, 6)
        self.assertIn("acct-w", reason)
        self.assertEqual(self.identity_main(missing_core=True)[0], 6)

    def test_explain_judges_its_own_start_not_the_callers(self):
        self.rows("scope-w")
        script = MODULE / "hooks" / "connector_guard.py"

        def explain(env, *extra):
            result = subprocess.run([sys.executable, str(script), "--explain", self.server, *extra],
                                    env=env, capture_output=True, text=True, timeout=30)
            return json.loads(result.stdout)["verdict"]

        bare = {k: v for k, v in self.env.items() if k != "CLAUDE_PROJECT_DIR"}
        # a session started outside that cd'd in is refused by the hook; explain told so agrees
        self.env["CLAUDE_PROJECT_DIR"] = str(self.outside)
        self.expect(5, False, cwd=self.inside)
        self.assertEqual(explain(bare, "--cwd", str(self.inside), "--project-dir", str(self.outside)), 5)
        # an inherited project dir is the caller's, never the session's: --cwd alone judges a start there
        self.assertEqual(explain(dict(bare, CLAUDE_PROJECT_DIR=str(self.outside)), "--cwd", str(self.inside)), 4)
        self.assertEqual(explain(bare, "--cwd", str(self.inside)), 4)

    def test_identity_tear_leaves_servers_no_login_row_names(self):
        self.write(self.user / ".claude" / "account-orca.json", [])
        self.env["ACCOUNT_ORCA_FILE"] = str(self.user / ".claude" / "account-orca.json")
        self.expect(8, True, tool="mcp__example-browser__navigate")
        self.rows("open")
        self.expect(3, True)
        self.write(self.rows_path, {"closed": ["slack"], "servers": {"acct-w": {self.server: "scope-w"}}})
        self.expect(6, False)

    def test_deep_nesting_refuses_and_explain_keeps_its_exit(self):
        self.rows_path.write_text("[" * 200000, encoding="utf-8")
        self.assertEqual(self.run_guard(explain=True)["verdict"], 2)
        self.expect(2, False)

    def test_01_bash_is_silent_even_with_broken_rows(self):
        self.rows_path.write_text("{")
        self.expect(1, True, tool="Bash")

    def test_02_unlisted_unclosed_server(self):
        self.expect(8, True, tool="mcp__example__read")

    def test_03_slack_needs_row_and_repair_line(self):
        reason = self.expect(7, False)
        for text in ("add", self.server, "servers", "acct-w", "lighthouse/connectors.json"):
            self.assertIn(text, reason)

    def test_04_claude_ai_slack_capital_s(self):
        self.expect(7, False, tool="mcp__claude_ai_Slack__slack_read_channel")
        self.rows("scope-w", server="claude_ai_Slack")
        self.env["CLAUDE_PROJECT_DIR"] = str(self.inside)
        self.expect(4, True, tool="mcp__claude_ai_Slack__slack_read_channel", cwd=self.inside)

    def test_05_open_row(self):
        self.rows()
        self.expect(3, True)

    def test_06_inside_scope(self):
        self.rows("scope-w")
        self.env["CLAUDE_PROJECT_DIR"] = str(self.inside)
        self.expect(4, True, cwd=self.inside)

    def test_07_outside_scope_names_only_scope(self):
        self.rows("scope-w")
        self.assertIn("this server is `scope-w`'s on this login", self.expect(5, False))

    def test_08_another_login_does_not_authorize(self):
        self.rows(label="acct-other")
        self.expect(7, False)

    def test_09_own_row_beats_wildcard_both_directions(self):
        for own, wildcard, allowed in (("scope-w", "open", False), ("open", "scope-w", True)):
            with self.subTest(own=own):
                self.write(self.rows_path, {"closed": ["slack"],
                                           "servers": {"*": {self.server: wildcard}, "acct-w": {self.server: own}}})
                self.expect(3 if allowed else 5, allowed)
        self.accounts_path.unlink()
        # no label, and acct-w has no home here: this session may be acct-w, so no row decides
        self.assertIn("no home here for `acct-w`", self.expect(6, False))

    def test_10_torn_rows_refuse_every_mcp(self):
        self.rows_path.write_text("{")
        self.expect(2, False)
        self.expect(2, False, tool="mcp__example__read")

    def test_11_torn_registry_scope_refuses_open_passes(self):
        self.registry_path.write_text("{")
        self.rows("scope-w")
        self.expect(6, False)
        self.rows()
        self.expect(3, True)

    def test_12_unknown_or_open_scope_refused(self):
        for scope in ("unknown", "scope-w"):
            with self.subTest(scope=scope):
                self.registry["scopes"]["scope-w"]["confidential"] = False
                self.write(self.registry_path, self.registry)
                self.rows(scope)
                self.expect(6, False)

    def test_13_umbrella_before_confidential(self):
        self.registry["scopes"] = {"umbrella": {"repos": ["*"]}, **self.registry["scopes"]}
        self.write(self.registry_path, self.registry)
        self.rows("scope-w")
        self.expect(5, False)
        self.env["CLAUDE_PROJECT_DIR"] = str(self.inside)
        self.expect(4, True, cwd=self.inside)

    def test_14_glob_and_absolute_scope_members(self):
        for member in ("pri*", str(self.inside)):
            with self.subTest(member=member):
                self.registry["scopes"]["scope-w"]["repos"] = [member]
                self.write(self.registry_path, self.registry)
                self.rows("scope-w")
                self.env["CLAUDE_PROJECT_DIR"] = str(self.inside)
                self.expect(4, True, cwd=self.inside)
                self.env["CLAUDE_PROJECT_DIR"] = str(self.outside)
                self.expect(5, False)

    def test_15_malformed_tool_is_closed(self):
        for tool in ("mcp__slack", "mcp__slack__", "mcp____read"):
            with self.subTest(tool=tool):
                self.expect(7, False, tool=tool)

    def test_16_explain_agrees_with_hook(self):
        for scope, inside, number in ((None, False, 7), ("open", False, 3),
                                      ("scope-w", True, 4), ("scope-w", False, 5)):
            with self.subTest(number=number):
                if scope:
                    self.rows(scope)
                cwd = self.inside if inside else self.outside
                self.env["CLAUDE_PROJECT_DIR"] = str(cwd)
                hook = self.run_guard(cwd=cwd)
                info = self.run_guard(explain=True, cwd=cwd)
                self.assertEqual(info["verdict"], number)
                if hook:
                    self.assertTrue(hook.endswith(info["reason"]))
                else:
                    self.assertEqual(info["decision"], "pass")
        self.rows(label="acct-other")
        self.assertEqual(self.run_guard(explain=True, label="acct-other")["verdict"], 3)

    def test_17_matcher_leaves_existing_hooks_in_place(self):
        hooks = json.loads((MODULE / "hooks" / "hooks.json").read_text())["hooks"]

        def matched(tool):
            return [Path(hook["command"].split("/")[-1].strip('"')).name
                    for entry in hooks["PreToolUse"] if re.fullmatch(entry["matcher"], tool)
                    for hook in entry["hooks"]]

        self.assertEqual(matched("Bash"), ["scratch_allow.py", "secrets_guard.py"])
        self.assertEqual(matched("Read"), ["secrets_guard.py"])
        self.assertEqual(matched("Artifact"), ["design_route.py"])
        self.assertEqual(matched(self.tool), ["connector_guard.py"])
        self.assertEqual(matched("mcp__claude_ai_Slack__read"), ["connector_guard.py"])
        self.assertEqual(len(hooks["PostToolUse"]), 1)
        entry = next(e for e in hooks["PreToolUse"] if e["matcher"] == "mcp__.*")["hooks"][0]
        self.assertGreater(guard.BUDGET, 0)
        self.assertLess(guard.BUDGET, entry["timeout"])
        self.assertEqual(entry["onFailure"], "block")

    def test_explain_preserves_transcript_proof_after_cd(self):
        self.rows("scope-w")
        self.env["CLAUDE_PROJECT_DIR"] = str(self.inside)
        slug = re.sub(r"[^A-Za-z0-9]", "-", str(self.inside))
        transcript = self.user / ".claude" / "projects" / slug / "session.jsonl"
        self.expect(4, True, transcript=transcript)
        self.assertEqual(self.run_guard(explain=True, transcript=transcript)["verdict"], 4)
        self.expect(5, False)
        self.assertEqual(self.run_guard(explain=True)["verdict"], 5)
        self.env["CLAUDE_CODE_PROJECT_DIR_NAME"] = "chosen"
        self.expect(5, False, transcript=transcript)
        self.assertEqual(self.run_guard(explain=True, transcript=transcript)["verdict"], 5)

    def test_scope_and_scratch_share_worktree_reads(self):
        common = guard.core()
        extra = self.projects / "extra"
        extra.mkdir()
        self.registry["repos"]["extra"] = {}
        self.registry["scopes"]["scope-w"]["repos"].append("extra")
        self.write(self.registry_path, self.registry)
        self.rows("scope-w")
        calls = []

        def records(top):
            calls.append(str(top))
            return [str(top)]

        guard.fence._trees.cache_clear()
        self.addCleanup(guard.fence._trees.cache_clear)
        with patch.object(common, "CONFIG", self.config), patch.object(common, "PROJECTS", self.projects), \
                patch.object(guard.fence, "CONFIG", str(self.config)), \
                patch.object(guard, "ROWS", self.rows_path), patch.object(guard.fence, "_worktrees", records), \
                patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(guard.judge(self.tool, str(self.outside), label="acct-w")["verdict"], 5)
        self.assertCountEqual(calls, [str(self.inside), str(extra)])

    def test_deadline_emits_denial_and_reaps_git(self):
        self.rows("scope-w")
        binary = self.root / "bin"
        binary.mkdir()
        pid = self.root / "git.pid"
        git = binary / "git"
        # A /bin/sh stub starts in milliseconds; a python one could be killed at the 0.5 s budget before it
        # wrote its pid on a loaded Linux runner (check-linux, 2026-11-27), leaving no file to read.
        git.write_text(f'#!/bin/sh\necho $$ > {str(pid)!r}\nexec sleep 2\n')
        git.chmod(0o755)
        self.env["PATH"] = str(binary) + os.pathsep + self.env["PATH"]
        script = self.root / "bounded_guard.py"
        # The worktrees are read from git's records, so the stub stands for any program a check may wait on.
        script.write_text(f'import subprocess, sys\nsys.path.insert(0, {str(MODULE / "hooks")!r})\n'
                          'import connector_guard as guard\nguard.BUDGET = 0.5\n'
                          'guard.fence._worktrees = lambda top: subprocess.run(["git"], check=True) and []\n'
                          'raise SystemExit(guard.main())\n')
        for explain in (False, True):
            with self.subTest(explain=explain):
                start = time.monotonic()
                answer = self.run_guard(explain=explain, script=script)
                self.assertLess(time.monotonic() - start, 2)
                if explain:
                    self.assertEqual(answer["verdict"], 6)
                else:
                    self.assertIn("verdict 6:", answer)
                self.assertIn("budget", answer["reason"] if explain else answer)
                # Killed before it wrote is reaped too; one that lived would write within the grace.
                time.sleep(0.3)
                if pid.exists():
                    with self.assertRaises(ProcessLookupError):
                        os.kill(int(pid.read_text()), 0)
                    pid.unlink()

    def test_wrong_rows_shapes_fail_closed(self):
        documents = [[], {}, {"closed": "slack", "servers": {}}, {"closed": [1], "servers": {}},
                     {"closed": [], "servers": []}, {"closed": [], "servers": {"*": []}},
                     {"closed": [], "servers": {"*": {self.server: []}}},
                     {"closed": [], "servers": {"*": {self.server: ""}}},
                     {"closed": [], "servers": {"*": {"claude_ai_Slack": "open"}}},
                     {"closed": [], "servers": {"acct-other": {"CLAUDE_AI_Slack": "open"}}},
                     {"closed": [], "servers": {}, "server": {}}]
        for document in documents:
            with self.subTest(document=document):
                self.write(self.rows_path, document)
                self.expect(2, False, tool="mcp__example__read")

    def test_dangling_links_and_nonfile_rows(self):
        self.rows_path.symlink_to(self.root / "missing")
        self.expect(2, False, tool="mcp__example__read")
        self.rows_path.unlink()
        self.rows_path.mkdir()
        self.expect(2, False)

    def test_dangling_rows_folder_link_is_unreadable_not_absent(self):
        # A moved lighthouse/ target must not drop the owner's rows and fragments to the default.
        folder = self.config / "lighthouse"
        shutil.rmtree(folder)
        folder.symlink_to(self.root / "moved-away")
        self.expect(2, False, tool="mcp__example__read")
        folder.unlink()
        self.config.rename(self.root / "config-real")
        self.config.symlink_to(self.root / "config-gone")
        self.expect(2, False, tool="mcp__example__read")
        # a link above the config dir, its target moved, is no rows file either
        above = self.root / "above"
        above.symlink_to(self.root / "above-gone")
        self.env["REGATTA_CONFIG"] = str(above / "regatta")
        self.expect(2, False, tool="mcp__example__read")

    def test_identity_under_a_dangling_folder_link_refuses(self):
        # the login dir a link whose target moved: the Orca read-back is unreadable, not absent
        self.identity_rows("orca")
        claude = self.user / ".claude"
        claude.rename(self.user / "dir-held")
        claude.symlink_to(self.user / "dir-moved")
        self.assertEqual(self.identity_main()[0], 6)
        claude.unlink()
        (self.user / "dir-held").rename(claude)
        # ACCOUNTS_FILE under a dangling folder: the same
        self.identity_rows("direct")
        gone = self.root / "accounts-dir"
        gone.symlink_to(self.root / "accounts-gone")
        self.env["ACCOUNTS_FILE"] = str(gone / "accounts.json")
        self.assertEqual(self.identity_main()[0], 6)

    def test_explain_from_a_deleted_cwd_keeps_its_exit(self):
        gone = self.root / "gone"
        gone.mkdir()
        script = MODULE / "hooks" / "connector_guard.py"
        result = subprocess.run(["/bin/sh", "-c", 'cd "$1" && rmdir "$1" && exec "$2" "$3" --explain "$4"',
                                 "sh", str(gone), sys.executable, str(script), self.server],
                                env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 3)
        self.assertEqual(json.loads(result.stdout)["decision"], "refuse")

    def test_duplicate_rows_keys_cannot_replace_a_restriction(self):
        self.rows_path.write_text('{"closed":["slack"],"servers":{"*":{"plugin_example_slack":"scope-w",'
                                  '"plugin_example_slack":"open"}}}')
        self.expect(2, False, tool="mcp__example__read")

    def test_registry_shapes_and_dangling_link(self):
        self.rows("scope-w")
        for registry in ([], {"repos": []}, {"scopes": {"scope-w": {"confidential": True, "repos": "*"}}}):
            with self.subTest(registry=registry):
                self.write(self.registry_path, registry)
                self.expect(6, False)
        self.registry_path.unlink()
        self.registry_path.symlink_to(self.root / "missing")
        self.expect(6, False)

    def test_core_missing_or_broken_keeps_open_rows(self):
        copied = self.root / "standalone" / "lighthouse"
        (copied / "hooks").mkdir(parents=True)
        (copied / "lib").mkdir()
        for name in ("connector_guard.py", "design_route.py", "secrets_guard.py", "secrets_shell.py", "secrets_policy.py",
                     "secrets_out.py", "secrets_door.py"):
            shutil.copyfile(MODULE / "hooks" / name, copied / "hooks" / name)
        shutil.copyfile(MODULE / "lib" / "find_core.py", copied / "lib" / "find_core.py")
        script = copied / "hooks" / "connector_guard.py"
        for broken in (False, True):
            if broken:
                core_dir = copied.parent / "regatta" / "hooks"
                core_dir.mkdir(parents=True)
                (core_dir / "common.py").write_text("raise RuntimeError('broken core')\n")
            with self.subTest(broken=broken):
                self.rows("scope-w")
                self.expect(6, False, script=script)
                for label in ("*", "acct-w"):
                    self.rows(label=label)
                    self.expect(3, True, script=script)
        # account_rows inserts implicit Orca homes before the primary, even with a broken core.
        self.write(self.accounts_path, {"accounts": [{"label": "acct-main", "primary": True,
                                                     "home": str(self.user / ".claude")}]})
        self.write(self.user / ".claude" / "account-orca.json", {"acct-orca": {"home": str(self.user / ".claude")}})
        self.write(self.rows_path, {"closed": ["slack"], "servers": {
            "*": {self.server: "open"}, "acct-orca": {self.server: "scope-w"}}})
        self.expect(6, False, script=script)

    def test_orca_label_and_config_link(self):
        self.write(self.accounts_path, {"accounts": []})
        self.write(self.user / ".claude" / "account-orca.json", {"acct-orca": {"home": str(self.user / ".claude")}})
        linked = self.root / "linked-config"
        linked.symlink_to(self.user / ".claude")
        self.env["CLAUDE_CONFIG_DIR"] = str(linked)
        self.rows(label="acct-orca")
        self.expect(3, True)

    def test_project_start_and_transcript_rules(self):
        self.rows("scope-w")
        self.expect(5, False, cwd=self.inside)  # cd into a scope opens nothing
        self.env["CLAUDE_PROJECT_DIR"] = str(self.inside)
        self.expect(5, False)  # cd out without transcript proof
        slug = re.sub(r"[^A-Za-z0-9]", "-", str(self.inside))
        transcript = self.user / ".claude" / "projects" / slug / "session.jsonl"
        self.expect(4, True, transcript=transcript)
        self.env["CLAUDE_CODE_PROJECT_DIR_NAME"] = "chosen"
        self.expect(5, False, transcript=transcript)

    def test_scratch_empty_and_overlapping_scopes_do_not_grant(self):
        self.rows("scope-w")
        self.registry["scopes"]["scope-other"] = {"repos": ["public"], "confidential": True}
        self.write(self.registry_path, self.registry)
        self.expect(5, False)
        self.registry["scopes"]["scope-w"]["repos"] = []
        self.write(self.registry_path, self.registry)
        self.expect(5, False)
        self.registry["scopes"]["scope-w"]["repos"] = ["privy"]
        self.write(self.registry_path, self.registry)
        slug = re.sub(r"[^A-Za-z0-9]", "-", str(self.inside))
        scratch = self.root / "scratch" / slug / "session"
        scratch.mkdir(parents=True)
        self.env["SECRETS_GUARD_SCRATCH_ROOT"] = str(scratch.parent.parent)
        self.env["CLAUDE_PROJECT_DIR"] = str(scratch)
        self.expect(5, False, cwd=scratch)

    def test_custom_closed_fragment_is_case_insensitive(self):
        self.write(self.rows_path, {"closed": ["slack", "EXAMPLE"], "servers": {}})
        self.expect(7, False, tool="mcp__example__read")

    def test_missing_absolute_member_does_not_grant_a_scope(self):
        missing = str(self.projects / "gone")
        self.registry["repos"][missing] = {}
        self.registry["scopes"]["scope-w"]["repos"] = [missing]
        self.write(self.registry_path, self.registry)
        self.rows("scope-w")
        self.expect(5, False)

    def test_snapshot_cannot_tear_between_scope_reads(self):
        # The imported start judgement must not re-open the live registry after validation.
        class Common:
            registry_unreadable = staticmethod(lambda: False)
            read_registry = staticmethod(lambda: (self.registry, False))

            @staticmethod
            def scope_paths(name, reg, worktrees=None):
                self.assertEqual(set(reg["scopes"]), {"scope-w"})
                self.registry_path.write_text("{")
                return [self.inside]

        with patch.object(guard, "core", return_value=Common), \
                patch.object(guard.fence, "CONFIG", str(self.config)), \
                patch.dict(os.environ, self.env, clear=True):
            original = guard.fence._registry
            self.assertEqual(guard.scoped("scope-w", str(self.outside), None)["verdict"], 5)
            self.assertIs(guard.fence._registry, original)
            self.env["CLAUDE_PROJECT_DIR"] = str(self.inside)
            with patch.dict(os.environ, self.env, clear=True):
                self.assertEqual(guard.scoped("scope-w", str(self.inside), None)["verdict"], 4)

    def test_median_runtime_twenty_calls(self):
        self.rows("scope-w")
        elapsed = []
        for _ in range(20):
            start = time.perf_counter()
            self.expect(5, False)
            elapsed.append((time.perf_counter() - start) * 1000)
        print(f"connector_guard median over 20 calls: {statistics.median(elapsed):.1f} ms", flush=True)


if __name__ == "__main__":
    unittest.main()
