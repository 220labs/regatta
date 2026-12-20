"""Multiple vendor rows, shared delivery and empty-keyring rules, without a real login."""
import importlib.machinery
import importlib.util
from contextlib import ExitStack, redirect_stdout
from io import StringIO
import json
import os
import pwd
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "modules/regatta/hooks"))
import login_road as road


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


class LoginRoad(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="login-road.")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.config = self.base / "config"
        (self.config / "lighthouse").mkdir(parents=True)
        (self.config / "home").write_text(str(ROOT))
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("CLAUDE", "REGATTA", "ACCOUNT", "CODEX", "GEMINI", "AGY", "DISPATCH", "SECRETS"))}
        self.env.update(HOME=str(self.base), REGATTA_CONFIG=str(self.config),
                        ACCOUNTS_FILE=str(self.base / "accounts.json"), ACCOUNT_HOST="laptop")
        self.env_patch = patch.dict(os.environ, self.env, clear=True)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.account = load("login_road_account", ROOT / "modules/lighthouse/bin/account")
        self.tokens = load("login_road_tokens", ROOT / "modules/lighthouse/bin/account-tokens")
        self.rows = []
        for provider in ("antigravity", "codex"):
            for suffix in ("a", "b"):
                home = self.base / (provider + "-" + suffix) / road.facts(provider)["dir"]
                home.mkdir(parents=True)
                self.rows.append(dict(label="acct-" + provider + "-" + suffix, provider=provider,
                                      home=str(home), email=suffix + "@example.invalid",
                                      rules=dict(week_max=90)))
        self.save_rows()
        (self.config / "lighthouse/drain").write_text("*:mode=advise\n")   # registry order and own bars; the shipped default is on (S7)

    def save_rows(self):
        Path(self.env["ACCOUNTS_FILE"]).write_text(json.dumps(dict(accounts=self.rows)))

    def cli(self, tool, *args, env=None):
        return subprocess.run([sys.executable, str(ROOT / "modules/lighthouse/bin" / tool), *args],
                              env=env or self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)

    def signin(self, email=None):
        email = email or "a" + "@example.invalid"
        return json.dumps(dict(auth_method="oauth", id_token_email=email, token="fake"))

    def token_host_row(self, skip):
        self.rows = [dict(label="acct-token", provider="claude", home=str(self.base / ".claude"),
                          token_secret="TOKEN", token_skip_hosts=skip)]
        self.save_rows()
        return self.rows[0]

    def test_token_skip_local_in_every_mode_without_vault_or_home_reads(self):
        self.token_host_row(["LAPTOP"])
        for mode in ([], ["--dry-run"], ["--check"]):
            for selector in (["--local"], ["--host", "laptop"]):
                with self.subTest(mode=mode, selector=selector):
                    r = self.cli("account-tokens", *mode, *selector, "--label", "acct-token", "--json")
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    result = json.loads(r.stdout)["results"]
                    self.assertEqual([x["status"] for x in result], ["skipped"])
                    self.assertIn("token_skip_hosts", result[0]["why"])
        self.assertFalse((self.base / ".claude").exists())
        self.assertFalse((self.base / ".claude.json").exists())

    def test_token_skip_bad_policy_refuses_before_delivery(self):
        for policy in (None, "laptop", {}, [""], ["laptop", None], ["*"], [" laptop"]):
            with self.subTest(policy=policy):
                self.token_host_row(policy)
                r = self.cli("account-tokens", "--dry-run", "--local", "--label", "acct-token", "--json")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("token_skip_hosts", json.loads(r.stdout)["results"][0]["why"])
                self.assertNotIn("secrets folder", r.stdout)

    def test_token_skip_peer_node_names_and_fleet_delivery(self):
        row = self.token_host_row(["LAPTOP", "buildbox", "node-name"])
        nd = self.config / "wharf-runs/nodes/yard"
        nd.mkdir(parents=True)
        (nd / "name").write_text("node-name\n")
        targets = [("laptop", "local", None, None), ("buildbox", "peer", "buildbox-ssh", None),
                   ("yard", "node", "yard-ssh", {row["label"]}),
                   ("runner", "node", "runner-ssh", {row["label"]}),
                   ("other", "peer", "other-ssh", None), ("closed", "node", "closed-ssh", set())]
        for mode in ("deliver", "dry-run", "check"):
            args = SimpleNamespace(label=row["label"], host=None, local_only=False,
                                   check=mode == "check", dry_run=mode == "dry-run")
            with self.subTest(mode=mode), patch.object(self.tokens, "row_email", return_value=None), \
                    patch.object(self.tokens, "resolve_local_home", side_effect=AssertionError("excluded local read")), \
                    patch.object(self.tokens, "resolve_secret", return_value=("tok-a", 1789000000, "fixture")), \
                    patch.object(self.tokens, "run_remote", return_value=dict(ok=True, status="ok")) as remote:
                result, bad = self.tokens.process_row(row, targets, args)
                self.assertFalse(bad, result)
                self.assertEqual([c.args[0] for c in remote.call_args_list], ["runner-ssh", "other-ssh"])
                self.assertEqual([c.args[2] for c in remote.call_args_list], [mode, mode])
                self.assertEqual([c.args[5] for c in remote.call_args_list],
                                 ["tok-a", "tok-a"] if mode == "deliver" else [None, None])
                statuses = {x["host"]: x["status"] for x in result}
                self.assertEqual(statuses, dict(laptop="skipped", buildbox="skipped", yard="skipped",
                                                runner="ok", other="ok", closed="skipped"))
        row["token_skip_hosts"] = ["yard"]
        kept, _ = self.tokens.token_targets(row, targets)
        self.assertNotIn("yard", [t[0] for t in kept])
        row.pop("token_skip_hosts")
        self.assertEqual(self.tokens.token_targets(row, targets), (targets, []))

    def test_token_skip_builders_and_the_macs_own_name(self):
        row = self.token_host_row(["yard", "studio"])
        nd = self.config / "wharf-runs/nodes/yard"
        nd.mkdir(parents=True)
        (nd / "name").write_text("node-name\n")
        # a builder user is on its host: the host's exclusion covers it, by the node's folder or name or a Mac's name
        for host, kind, want in (("yard-agy", "builder-antigravity", True),
                                 ("node-name-gpt", "builder-codex", True),
                                 ("studio-gpt", "builder-codex", True),
                                 ("yard-antigravity", "builder-antigravity", True),
                                 ("node-name-codex", "builder-codex", True),
                                 ("studio-codex", "builder-codex", True),
                                 ("other-codex", "builder-codex", False),
                                 ("yard", "builder-codex", True)):
            with self.subTest(host=host):
                self.assertEqual(road.token_host_skipped(row, self.config, host, kind), want)
        # another vendor's builder never takes a Claude row: no line for it, even on an excluded host
        kept, skipped = self.tokens.token_targets(dict(row, provider="claude"),
                                                  [("studio-codex", "builder-codex", "codex@studio", None)])
        self.assertEqual((kept, skipped), ([], []))
        kept, skipped = self.tokens.token_targets(dict(row, provider="codex"),
                                                  [("studio-codex", "builder-codex", "codex@studio", None)])
        self.assertEqual([x["host"] for x in skipped], ["studio-codex"])
        # a Mac whose kernel name is DHCP's still matches by its LocalHostName, the name `account` uses
        self.tokens.local_names.cache_clear()
        self.addCleanup(self.tokens.local_names.cache_clear)
        with patch.dict(os.environ, clear=False), patch.object(sys, "platform", "darwin"), \
                patch.object(self.tokens.subprocess, "run", return_value=SimpleNamespace(stdout="Studio\n")):
            os.environ.pop("ACCOUNT_HOST", None)
            with patch.object(self.tokens.os, "uname", return_value=SimpleNamespace(nodename="dhcp-10-0-0-7")):
                self.assertEqual(self.tokens.local_names(), ("dhcp-10-0-0-7", "studio"))
                kept, skipped = self.tokens.token_targets(row, [("dhcp-10-0-0-7", "local", None, None)])
        self.assertEqual((kept, [x["host"] for x in skipped]), ([], ["dhcp-10-0-0-7"]))

    def test_excluded_default_dir_row_routes_as_oauth(self):
        # on its excluded host a default-dir token row is the default VS Code profile's login, never Terminal-only
        proj = self.base / "projects"
        (proj / "ownrepo" / ".git").mkdir(parents=True)
        (self.base / ".claude").mkdir()
        for extra, default, term in (({}, "acct-four", []),
                                     (dict(token_secret="K", token_skip_hosts=["laptop"]), "acct-four", []),
                                     (dict(token_secret="K"), None, ["acct-four"])):
            row = dict(label="acct-four", provider="claude", home=self.account.DEFAULT_DIR.absolute(), enabled=True,
                       tenant="owner", **extra)
            reg = {"accounts": [row], "tenants": {"owner": ["ownrepo"]}}
            with self.subTest(extra=extra), patch.object(self.account, "vscode_state", return_value=({}, {})), \
                    patch.object(self.account, "projects_dir", return_value=proj):
                routes = self.account.routes_for(reg, dict(label="other", tenant=None))
                self.assertEqual({(v["default"], tuple(v["term_only"])) for v in routes.values()}, {(default, tuple(term))})
                ties = self.account.tenant_ties(reg)
                self.assertEqual([t[1] for t in ties], ["ok" if default else "info"], ties)

    def test_token_node_exclusions_match_parent_and_local_guest(self):
        nd = self.config / "wharf-runs/nodes/yard"
        nd.mkdir(parents=True)
        (nd / "name").write_text("node-name\n")
        node = self.config / "wharf-runs/node"
        node.mkdir()
        (node / "logins").write_text("acct-token\n")
        # A guest is recognised as a node on Linux only (a Mac may hold its node's copy of the fence), so the
        # guest's own local road runs in-process under a Linux platform, on any host the suite runs on.
        guest = [("node-name-agent", "local", None, None)]
        for name in ("yard", "NODE-NAME", "node-name-agent"):
            row = self.token_host_row([name])
            with self.subTest(name=name):
                self.assertTrue(road.token_host_skipped(row, self.config, "yard", "node"))
                for mode in ("deliver", "check", "dry-run"):
                    args = SimpleNamespace(label=row["label"], host=None, local_only=True,
                                           check=mode == "check", dry_run=mode == "dry-run")
                    with patch.object(sys, "platform", "linux"), \
                            patch.dict(os.environ, ACCOUNT_HOST="node-name-agent"), \
                            patch.object(self.tokens, "resolve_local_home", side_effect=AssertionError("excluded home")), \
                            patch.object(self.tokens, "resolve_secret", side_effect=AssertionError("excluded vault")):
                        result, bad = self.tokens.process_row(row, guest, args)
                    self.assertFalse(bad, result)
                    self.assertEqual([x["status"] for x in result], ["skipped"], (mode, result))
                # Off Linux the same host is no node: only its own name matches.
                with patch.object(sys, "platform", "darwin"):
                    self.assertEqual(road.token_host_skipped(row, self.config, "node-name-agent"),
                                     name == "node-name-agent")
        (nd / "name").unlink()
        self.assertTrue(road.token_host_skipped(dict(row, token_skip_hosts=["yard-agent"]), self.config, "yard", "node"))

    def test_token_node_identity_handover_survives_without_parent_inventory(self):
        up = load("node_token_hosts", ROOT / "modules/wharf-runs/node/node-up.py")
        names = ["yard", "node-name", "node-name-agent"]
        with patch.object(up, "CFG", self.config), patch.object(up, "login_road", return_value=road), \
                patch.object(up, "TOKEN_HOST_NAMES", names, create=True), redirect_stdout(StringIO()), \
                patch.object(sys, "platform", "linux"):
            self.assertTrue(up.step_token_host_names("node-name-agent"))
            key = self.config / "wharf-runs/node/token-host-names"
            self.assertEqual(set(key.read_text().splitlines()), set(names))
            (key.parent / "logins").write_text("acct-token\n")
            for name in names:
                row = self.token_host_row([name.upper()])
                self.assertTrue(road.token_host_skipped(row, self.config, "node-name-agent"))
            before = key.read_bytes()
            self.assertFalse(up.step_token_host_names("other-agent"))
            self.assertEqual(key.read_bytes(), before)
        key.unlink()
        with patch.object(sys, "platform", "linux"):
            self.assertTrue(road.token_host_skipped(dict(row, token_skip_hosts=["node-name"]), self.config, "node-name-agent"))
            with self.assertRaisesRegex(ValueError, "identity is unknown"):
                road.token_host_skipped(dict(row, token_skip_hosts=["yard"]), self.config, "node-name-agent")

    def test_token_node_unreadable_identity_refuses_before_any_delivery(self):
        row = self.token_host_row(["laptop", "node-name"])
        nd = self.config / "wharf-runs/nodes/yard"
        nd.mkdir(parents=True)
        target = nd / "name"
        targets = [("laptop", "local", None, None), ("yard", "node", "yard-ssh", {row["label"]})]
        for shape in ("utf8", "empty", "dangling", "directory"):
            if shape == "utf8":
                target.write_bytes(b"\xff")
            elif shape == "empty":
                target.write_text("")
            elif shape == "dangling":
                target.symlink_to(nd / "absent")
            else:
                target.mkdir()
            for mode in ("deliver", "check", "dry-run"):
                args = SimpleNamespace(label=row["label"], host=None, check=mode == "check", dry_run=mode == "dry-run")
                with self.subTest(shape=shape, mode=mode), patch.object(self.tokens, "run_remote") as remote, \
                        patch.object(self.tokens, "resolve_secret") as secret:
                    result, bad = self.tokens.process_row(row, targets, args)
                    self.assertTrue(bad, result)
                    self.assertEqual(result[0]["status"], "fail")
                    self.assertIn("node identity", result[0]["why"])
                    remote.assert_not_called()
                    secret.assert_not_called()
            target.rmdir() if shape == "directory" else target.unlink()
        # Truly absent optional configuration still uses the directory's name and guest suffix.
        self.assertFalse(road.token_host_skipped(row, self.config, "yard", "node"))

    def test_excluded_oauth_diagnostics_keep_identity_and_health_checks(self):
        raw = self.token_host_row(["LAPTOP"])
        raw.update(email="a" + "@example.invalid", primary=True, enabled=True, rules={})
        home = self.base / ".claude"
        home.mkdir()
        profile = self.base / ".claude.json"
        profile.write_text(json.dumps(dict(oauthAccount=dict(accountUuid="seat-a", emailAddress=raw["email"]))))
        (home / ".credentials.json").write_text(json.dumps(dict(claudeAiOauth=dict(accessToken="fake"))))
        logins = {raw["label"]: dict(email=raw["email"], macs=["laptop"])}

        def diagnose(skip, *, token=True, logged_in=True, live=True):
            row = dict(raw, home=home, token_skip_hosts=skip)
            if not token:
                row.pop("token_secret")
            reg = dict(accounts=[row], capabilities={})
            healthy = dict(link_problems=[], first_start_missing=None, settings_line=None, guard_state=None,
                           note_login_ends=None, login_end_note="active", login_ends=(None, None), login_end_refusal=None,
                           probe_verdict=None, probe_state=None, cooldown=None, exhaustion_state=None,
                           credential_expiry=None, worktree_allow_present=False, vscode_state=(None, None),
                           logged_out=False, fable_room=dict(fable=True), guard_logins=logins,
                           limits=(dict(plan="paid", seven_day=1, five_hour=1) if live else None, time.time()),
                           auth_status=dict(loggedIn=logged_in, email=raw["email"]),
                           seed_tenants=None, load_logins=(self.base / "logins.json", logins),
                           first_start_line=None, claude_version="2.1.0")
            with ExitStack() as stack:
                for name, value in healthy.items():
                    stack.enter_context(patch.object(self.account, name, return_value=value))
                output = StringIO()
                with redirect_stdout(output):
                    status = self.account.cmd_check(reg)
                    findings = self.account.doctor_local(reg, logins)
                    self.setup_rc = self.account.cmd_setup(dict(reg, accounts=[dict(row)]), record=False)
                return status, output.getvalue(), findings

        for token in (False, True):
            status, output, findings = diagnose(["LAPTOP"], token=token)
            self.assertEqual(status, 0, output)
            self.assertEqual(self.setup_rc, 0, output)   # setup owes no token there either
            self.assertNotIn("owed", output)
            self.assertFalse([f for f in findings if f["level"] == "fix"], findings)
        for policy in ([], None):
            status, output, findings = diagnose(policy)
            self.assertEqual(status, 1, output)
            self.assertEqual(self.setup_rc, 1, output)
            self.assertIn(".oauth-token owed", output)
            self.assertIn("OAuth fallback active, token owed", output)
            self.assertTrue(any(".oauth-token owed" in f["text"] for f in findings), findings)
        status, output, findings = diagnose(["laptop"], logged_in=False)
        self.assertEqual(status, 1)
        self.assertTrue(any("logged out" in f["text"] for f in findings), findings)
        # an excluded host's lapsed sign-in is fixed by signing in: account-tokens skips the host
        self.assertNotIn("account-tokens", output + json.dumps(findings))
        row = dict(raw, home=home, token_skip_hosts=["laptop"])
        with patch.object(self.account, "guard_logins", return_value=logins):
            self.assertIsNone(self.account._login_refusal(dict(row)))
            profile.unlink()
            why = self.account._login_refusal(dict(row))
            self.assertIn("claude auth login", why or "")
            self.assertNotIn("account-tokens", why or "")
            self.assertIn("account-tokens", self.account._login_refusal(dict(raw, home=home, token_skip_hosts=[])) or "")
        profile.write_text(json.dumps(dict(oauthAccount=dict(accountUuid="seat-a", emailAddress=raw["email"]))))
        _, _, findings = diagnose(["laptop"], live=False)
        self.assertTrue(any("live call" in f["text"] for f in findings), findings)
        profile.write_text(json.dumps(dict(oauthAccount=dict(accountUuid="seat-b", emailAddress="b" + "@example.invalid"))))
        status, _, findings = diagnose(["laptop"])
        self.assertEqual(status, 1)
        self.assertTrue([f for f in findings if f["level"] == "fix"], findings)

    def test_two_rows_pick_apart(self):
        for i, row in enumerate(self.rows):
            limits = dict(seven_day=95 if i % 2 == 0 else 10, five_hour=0, locked=[],
                          seven_day_resets=time.time() + 86400, email=row["email"])
            (Path(row["home"]) / "usage-probe.json").write_text(json.dumps(dict(at=time.time(), limits=limits)))
        for provider in ("antigravity", "codex"):
            r = self.cli("account", "pick", "--provider", provider, "--cached", "--json")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            pick = json.loads(r.stdout)
            self.assertEqual(pick["account"], "acct-" + provider + "-b")
            self.assertEqual(pick["env"][road.facts(provider)["env"]], pick["home"])
        self.rows[1]["home"] = self.rows[0]["home"]
        self.save_rows()
        r = self.cli("account", "pick", "--provider", "antigravity", "--cached", "--json")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)

    def test_three_rows_and_a_login_bar(self):
        # agy-two-logins S2: N rows, never a pair. The first holds its own week bar (70%, drain false): at 71% its own
        # row refuses it and the pick goes on; at 69% it runs; the third stands when the second is spent too.
        homes = [self.base / ("agy-" + s) / ".gemini" for s in ("x", "y", "z")]
        rows = [dict(label="acct-row-" + s, provider="antigravity", home=str(h), email=s + "@example.invalid",
                     rules=dict(week_max=90)) for s, h in zip("xyz", homes)]
        rows[0]["rules"] = dict(week_max=70, week_hard_max=70, drain=False)
        self.rows = rows
        self.save_rows()

        def week(*used):
            for row, h, pct in zip(rows, homes, used):
                h.mkdir(parents=True, exist_ok=True)
                limits = dict(seven_day=pct, five_hour=0, locked=[], seven_day_resets=time.time() + 86400,
                              email=row["email"])
                (h / "usage-probe.json").write_text(json.dumps(dict(at=time.time(), limits=limits)))
            r = self.cli("account", "pick", "--provider", "antigravity", "--cached", "--json")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return json.loads(r.stdout)

        pick = week(71, 10, 10)
        self.assertEqual(pick["account"], "acct-row-y")
        self.assertIn("71", json.dumps(pick.get("skipped")))
        self.assertEqual(week(69, 10, 10)["account"], "acct-row-x")
        self.assertEqual(week(71, 95, 10)["account"], "acct-row-z")

    def test_builder_home_by_the_owner_row(self):
        b, owner = self.base / "builder", self.base / "owner"
        tilde = lambda *parts: os.path.join("~", *parts)   # the owner's own spelling, relative to the owner's home
        self.assertEqual(road.builder_home("antigravity", "acct-t", tilde(".gemini"), b), b / ".gemini")
        # the owner's native home spelled absolute is native too, read against the owner's home as account-tokens reads it
        self.assertEqual(road.builder_home("antigravity", "acct-t", str(owner / ".gemini"), b, owner_home=owner),
                         b / ".gemini")
        for spelling in (tilde(".regatta-logins", "acct-z", ".gemini"), str(owner / "agy-acct-z" / ".gemini")):
            self.assertEqual(road.builder_home("antigravity", "acct-z", spelling, b, owner_home=owner),
                             b / ".regatta-logins/acct-z/.gemini")
        # `~user/…` naming the owner is the owner's `~/…`, as tilde_home reads it
        me, mine = pwd.getpwuid(os.getuid()), Path(pwd.getpwuid(os.getuid()).pw_dir)
        self.assertEqual(road.builder_home("antigravity", "acct-t", "~" + me.pw_name + "/.gemini", b, owner_home=mine),
                         b / ".gemini")
        for label, spelling in (("../x", tilde("x", ".gemini")), ("acct-z", "~nouser-acct-qz/.gemini")):
            with self.assertRaises(ValueError):
                road.builder_home("antigravity", label, spelling, b)

    def test_probes_use_each_row_home(self):
        # Each stand-in rejects a home or selector mismatch before returning its own figure.
        agy = self.base / "agy-probe"
        agy.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys
h = pathlib.Path(os.environ["GEMINI_CLI_HOME"])
if os.environ["LOGIN_ROAD_PROBE_PLATFORM"].startswith("linux"):
 assert pathlib.Path(os.environ["HOME"]) / ".gemini" == h
 assert os.environ["DBUS_SESSION_BUS_ADDRESS"] == "unix:path=/dev/null"
else:
 assert pathlib.Path(os.environ["HOME"]) / ".gemini" == h   # agy reads HOME/.gemini on macOS too
i = 20 if h.parent.name.endswith("a") else 40
pathlib.Path(sys.argv[sys.argv.index("--log-file") + 1]).write_text(
    "Print mode: authenticated as " + h.parent.name[-1] + "@example.invalid")
print(json.dumps({"groups": [{"name": "Gemini", "buckets": [
 {"name": "week", "window": "7d", "remaining_fraction": 1-i/100, "reset_time": "2030-01-01T00:00:00Z"}]}]}))
''')
        agy.chmod(0o700)
        actual_run = subprocess.run
        probe_run = lambda argv, **kw: (subprocess.CompletedProcess(argv, 44) if argv[0] == "/usr/bin/security"
                                       else actual_run(argv, **kw))
        for platform in ("linux", "darwin"):
            with patch.dict(os.environ, ACCOUNT_AGY=str(agy), LOGIN_ROAD_PROBE_PLATFORM=platform), \
                    patch.object(self.account, "sys", SimpleNamespace(platform=platform, path=sys.path)), \
                    patch.object(road.subprocess, "run", side_effect=probe_run):
                values = [self.account.probe_agy(dict(row, home=Path(row["home"]))) for row in self.rows[:2]]
            self.assertEqual([round(x["seven_day"]) for x in values], [20, 40], platform)
        codex = self.base / "codex-probe"
        codex.write_text('''#!/usr/bin/env python3
import json, os, sys
for line in sys.stdin:
 r=json.loads(line); method=r.get("method")
 if "id" not in r: continue
 pct = 25 if "codex-a" in os.environ["CODEX_HOME"] else 45
 value = {"rateLimits": {"primary": {"usedPercent": pct, "windowDurationMins": 10080}}} if method == "account/rateLimits/read" else {}
 print(json.dumps({"id": r["id"], "result": value}), flush=True)
''')
        codex.chmod(0o700)
        with patch.object(self.account, "codex_bin", return_value=str(codex)):
            values = [self.account.probe_codex(dict(row, home=Path(row["home"]))) for row in self.rows[2:]]
        self.assertEqual([x["seven_day"] for x in values], [25, 45])

    def test_orca_card_stays_at_native_home(self):
        row = dict(self.rows[0], home=Path(self.rows[0]["home"]))
        result = self.account.limits_antigravity(row, cached=True, reg=dict(accounts=[row]))
        self.assertIsNone(result[0])
        self.assertIn("native home", result[2])

    def test_unread_confinement_refuses_every_routing_row(self):
        tenants = self.base / "tenants.json"
        tenants.write_text(json.dumps({"owner": {"repos": ["app"], "logins": [],
                                                  "confined": {"acct-typo": ["app"]}}}))
        env = dict(self.env, TENANTS_FILE=str(tenants))
        for provider in ("codex", "antigravity"):
            r = self.cli("account", "pick", "--provider", provider, "--repo", "app", "--cached", "--json", env=env)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)

    def test_opaque_delivery_local_and_ssh_check(self):
        vault = self.base / "vault"
        vault.mkdir()
        (vault / "agy.json").write_text(self.signin())
        self.rows[0]["token_secret"] = "agy.json"
        self.save_rows()
        env = dict(self.env, SECRETS_DIR=str(vault))
        # Call the writer with a synthetic sign-in; the real CLI's unattended write guard is tested below.
        status, _ = self.tokens.write_local_token("acct-antigravity-a", self.rows[0]["home"], self.signin(),
                                                (vault / "agy.json").stat().st_mtime, provider="antigravity")
        self.assertEqual(status, "delivered")
        self.assertFalse((Path(self.rows[0]["home"]) / ".oauth-token").exists())
        r = self.cli("account-tokens", "--check", "--local", "--label", self.rows[0]["label"], "--json", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("ends ", r.stdout)
        self.assertNotIn("fake", r.stdout)
        # ssh reparses a command string, including its quoted bundled table and agent.
        peer = self.base / "peer"
        peer.mkdir()
        ssh = self.base / "ssh-stub"
        ssh.write_text('#!/bin/sh\nshift\nexport HOME="$PEER_HOME" REGATTA_CONFIG="$PEER_HOME/config"\nexec sh -c "$*"\n')
        ssh.chmod(0o700)
        canonical = road.payload("antigravity", self.signin())
        with patch.dict(os.environ, ACCOUNT_TOKENS_SSH=str(ssh), PEER_HOME=str(peer)):
            ans = self.tokens.run_remote("buildbox", "peer", "deliver", "acct-antigravity-a",
                                         self.rows[0], canonical, self.tokens.token_digest(canonical),
                                         time.time())
        self.assertTrue(ans["ok"], ans)
        delivered = peer / "antigravity-a/.gemini/antigravity-cli/antigravity-oauth-token"
        self.assertTrue(delivered.is_file())
        before = delivered.stat().st_mtime_ns
        with patch.dict(os.environ, ACCOUNT_TOKENS_SSH=str(ssh), PEER_HOME=str(peer)):
            ans = self.tokens.run_remote("buildbox", "peer", "check", "acct-antigravity-a",
                                         self.rows[0], None, self.tokens.token_digest(canonical), time.time())
        self.assertTrue(ans["ok"], ans)
        self.assertEqual(delivered.stat().st_mtime_ns, before)
        with patch.dict(os.environ, REGATTA_UNATTENDED="1"):
            r = self.cli("account-tokens", env=dict(env, REGATTA_UNATTENDED="1"))
        self.assertEqual(r.returncode, 2)

    def test_refreshed_agy_file_stands(self):
        # agy saves a refreshed token back into its file: the same login, newer than the vault copy, is ok and kept
        home = Path(self.rows[0]["home"])
        mint = time.time() - 3600
        road.write("antigravity", home, self.signin(), mint)
        target = road.signin_path("antigravity", home)
        target.write_text(json.dumps(dict(auth_method="oauth", id_token_email="a" + "@example.invalid", token="newer")))
        os.utime(target, (mint + 60, mint + 60))
        self.assertTrue(road.refreshed("antigravity", home, "A" + "@example.invalid", mint))
        self.assertFalse(road.refreshed("antigravity", home, "b" + "@example.invalid", mint))
        self.assertFalse(road.refreshed("antigravity", home, "a" + "@example.invalid", mint + 120))
        self.assertFalse(road.refreshed("antigravity", home, None, mint))
        self.assertFalse(road.refreshed("claude", home, "a" + "@example.invalid", mint))
        canonical = road.payload("antigravity", self.signin())
        peer = self.base / "peer"
        peer.mkdir()
        far = peer / "antigravity-a/.gemini"
        road.write("antigravity", far, self.signin(), mint)
        far_file = road.signin_path("antigravity", far)
        far_file.write_text(target.read_text())
        os.utime(far_file, (mint + 60, mint + 60))
        ssh = self.base / "ssh-stub"
        ssh.write_text('#!/bin/sh\nshift\nexport HOME="$PEER_HOME" REGATTA_CONFIG="$PEER_HOME/config"\nexec sh -c "$*"\n')
        ssh.chmod(0o700)
        with patch.dict(os.environ, ACCOUNT_TOKENS_SSH=str(ssh), PEER_HOME=str(peer)), \
                patch.object(road, "shadow_refusal", return_value=None):
            check = self.tokens.run_remote("buildbox", "peer", "check", "acct-antigravity-a", self.rows[0], None,
                                           self.tokens.token_digest(canonical), mint)
            deliver = self.tokens.run_remote("buildbox", "peer", "deliver", "acct-antigravity-a", self.rows[0], canonical,
                                             self.tokens.token_digest(canonical), mint)
        if check.get("why", "").startswith("agy keychain"):
            self.skipTest("this host's keychain answers for the peer stand-in")
        self.assertTrue(check["ok"], check)
        self.assertTrue(deliver["ok"], deliver)
        self.assertIn("newer", far_file.read_text())
        # a vendor builder takes the row in a home it reads: the native one for the owner's native home, else its
        # .regatta-logins/<label> home under its home folder, never the owner's own path (the build review's item 6)
        owner_native = self.base / road.facts("antigravity")["dir"]
        owner_native.mkdir()
        rows = {"native": dict(self.rows[0], label="acct-native", home=str(owner_native)),
                "other": dict(self.rows[0], label="acct-other", home=str(self.base / "elsewhere/.gemini"))}
        want = {"native": peer / road.facts("antigravity")["dir"],
                "other": peer / ".regatta-logins/acct-other" / road.facts("antigravity")["dir"]}
        for name, row in rows.items():
            with self.subTest(builder=name), patch.dict(os.environ, ACCOUNT_TOKENS_SSH=str(ssh), PEER_HOME=str(peer)):
                ans = self.tokens.run_remote("buildbox-antigravity", "builder-antigravity", "deliver", row["label"], row,
                                             canonical, self.tokens.token_digest(canonical), mint)
                if ans.get("why", "").startswith("agy keychain"):
                    self.skipTest("this host's keychain answers for the builder stand-in")
                self.assertTrue(ans["ok"], ans)
                self.assertTrue(road.signin_path("antigravity", want[name]).is_file(), ans)
        self.assertFalse((peer / "elsewhere").exists())

    def test_no_expected_login_keeps_the_vault_logins_newer_file(self):
        # a row that names no login (no email, no logins file entry): a newer host file of the vault copy's own login
        # stands, and one of another login is replaced (the build review's fix round)
        home = Path(self.rows[0]["home"])
        row = {k: v for k, v in self.rows[0].items() if k != "email"}
        row["token_secret"] = "agy.json"
        mint = time.time() - 3600
        target = road.signin_path("antigravity", home)
        for who, kept in (("a", True), ("b", False)):
            with self.subTest(host_login=who):
                road.write("antigravity", home, self.signin(), mint)
                target.write_text(json.dumps(dict(auth_method="oauth", id_token_email=who + "@example.invalid",
                                                  token="newer")))
                os.utime(target, (mint + 60, mint + 60))
                with patch.object(self.tokens, "resolve_local_home", return_value=(str(home), None, False, False)), \
                        patch.object(self.tokens, "resolve_secret", return_value=(self.signin(), mint, "vault")), \
                        patch.object(road, "shadow_refusal", return_value=None):
                    out, bad = self.tokens.process_row(row, [("laptop", "local", None, None)],
                                                       SimpleNamespace(check=False, dry_run=False, host=None, label=None,
                                                                       local_only=False))
                self.assertFalse(bad, out)
                self.assertEqual("newer" in target.read_text(), kept, out)

    def test_row_email_falls_back_to_the_logins_file(self):
        # a live agy row keeps its address in the logins file alone (the landing review, round 2)
        row = dict(self.rows[0]); row.pop("email")
        self.assertIsNone(self.tokens.row_email(row))
        logins = self.config / "lighthouse" / "logins.json"
        logins.write_text(json.dumps(dict(logins={row["label"]: dict(email=" a" + "@example.invalid ")})))
        self.assertEqual(self.tokens.row_email(row), "a" + "@example.invalid")
        (self.config / "lighthouse" / ".logins.json.last").write_text(
            json.dumps(dict(logins={row["label"]: dict(email="c" + "@example.invalid")})))
        self.assertEqual(self.tokens.row_email(row), "a" + "@example.invalid")   # a plain file first
        self.assertEqual(self.tokens.row_email(dict(row, email="b" + "@example.invalid")), "b" + "@example.invalid")
        with patch.object(self.tokens, "resolve_local_home", return_value=(None, "no home here", False, False)), \
                patch.object(self.tokens, "resolve_secret",
                             return_value=(self.signin("b" + "@example.invalid"), time.time(), "vault")):
            out, bad = self.tokens.process_row(row, [], SimpleNamespace(check=True, dry_run=False))
        self.assertTrue(bad)
        self.assertIn("another login", out[0]["why"])
        # a logins file that exists and does not read leaves the expected login unknown, never absent: an agy row
        # fails rather than deliver past the identity check (the build review's item 3); a Claude row goes on
        logins.write_text('{"logins": {')
        (self.config / "lighthouse" / ".logins.json.last").unlink()
        with self.assertRaises(self.tokens.LoginsUnreadable):
            self.tokens.row_email(row)
        with patch.object(self.tokens, "resolve_local_home", return_value=(None, "no home here", False, False)), \
                patch.object(self.tokens, "resolve_secret") as secret:
            out, bad = self.tokens.process_row(row, [], SimpleNamespace(check=True, dry_run=False))
            secret.assert_not_called()
        self.assertTrue(bad)
        self.assertIn("expected login does not read", out[0]["why"])
        logins.unlink()
        self.assertIsNone(self.tokens.row_email(row))

    def test_row_email_source_order_and_missing_label_fallback(self):
        row = dict(self.rows[0]); row.pop("email")
        reader = self.tokens.account_reader()
        drive = self.base / "drive"
        drive.mkdir()
        file_email, copy_email = "new" + "@example.invalid", "old" + "@example.invalid"
        def contents(email):
            return json.dumps(dict(logins={row["label"]: dict(email=email)}))
        for override in (False, True):
            lp = self.base / "override.json" if override else self.config / "lighthouse/logins.json"
            copy = reader.local_copy(lp)
            for source in ("plain", "local-link", "drive-link"):
                for host in ("0", "1"):
                    with self.subTest(override=override, source=source, host=host):
                        lp.unlink(missing_ok=True)
                        target = lp if source == "plain" else (drive if source == "drive-link" else self.base) / "source.json"
                        target.write_text(contents(file_email))
                        if target != lp:
                            lp.symlink_to(target)
                        copy.write_text(contents(copy_email))
                        env = dict(ACCOUNT_LOGINS=str(lp) if override else "",
                                   REGATTA_CLAUDE_HOST=host, REGATTA_DRIVE_ROOTS=str(drive))
                        with patch.dict(os.environ, env):
                            reader.on_host.cache_clear()
                            local_only = source == "drive-link" and host == "0"
                            read = reader.config_text
                            def checked(path):
                                if local_only and path == lp:
                                    self.fail("opened a Drive link outside claude-host")
                                return read(path)
                            with patch.object(reader, "config_text", side_effect=checked):
                                self.assertEqual(self.tokens.row_email(row), copy_email if local_only else file_email)
                                self.assertEqual(copy.read_text(), contents(copy_email), "lookup must not update the copy")
                                target.write_text('{"logins":{}}')
                                self.assertEqual(self.tokens.row_email(row), copy_email)
                                target.write_text(contents(file_email))
                                copy.write_text('{"logins":{}}')
                                self.assertEqual(self.tokens.row_email(row), None if local_only else file_email)
                                target.write_text("{")
                                copy.write_text(contents(copy_email))
                                self.assertEqual(self.tokens.row_email(row), copy_email)
                                # the build review's round 2: a link this host may not open with no copy that reads,
                                # and an entry whose address is there and empty, are unknown logins, never absent
                                target.write_text(contents(file_email))
                                copy.unlink()
                                if local_only:
                                    with self.assertRaises(self.tokens.LoginsUnreadable):
                                        self.tokens.row_email(row)
                                else:
                                    self.assertEqual(self.tokens.row_email(row), file_email)
                                target.write_text(json.dumps(dict(logins={row["label"]: dict(email="")})))
                                copy.write_text(json.dumps(dict(logins={row["label"]: "not an entry"})))
                                with self.assertRaises(self.tokens.LoginsUnreadable):
                                    self.tokens.row_email(row)
                        reader.on_host.cache_clear()

    def test_pick_reasons_and_codex_without_rows(self):
        def answer(code, skipped):
            return subprocess.CompletedProcess([], code, json.dumps(dict(account=None, skipped=skipped)), "")
        spent = [["acct-codex-a", "week 95% >= 90%"]]
        with patch.object(road.subprocess, "run", return_value=answer(3, spent)):
            with self.assertRaises(ValueError) as e:
                road.picked("codex", self.base, "account")
            self.assertIn("week 95%", str(e.exception))
        norow = [["codex", "no enabled codex account in /x/accounts.json"]]
        with patch.object(road.subprocess, "run", return_value=answer(3, norow)):
            self.assertIsNone(road.picked("codex", self.base, "account"))
        # Antigravity too ran natively before rows existed (council's Gemini arm: the landing review, round 2)
        with patch.object(road.subprocess, "run", return_value=answer(3, [["antigravity", "no enabled antigravity account in /x"]])):
            self.assertIsNone(road.picked("antigravity", self.base, "account"))
        with patch.object(road.subprocess, "run", return_value=answer(3, [["claude", "no enabled claude account in /x"]])):
            with self.assertRaises(ValueError):
                road.picked("claude", self.base, "account")

    def test_orca_codex_default_yields_to_a_registry_row_at_its_home(self):
        # Orca's synced Codex default at HOME/.codex is the same login as a registry Codex row there: the registry's
        # row stays, the implicit one goes, and no pick reads a shared home (the landing review, 2026-12-08)
        native = self.base / ".codex"
        native.mkdir()
        self.rows[2]["home"] = str(native)
        self.save_rows()
        orca = self.base / "account-orca.json"
        orca.write_text(json.dumps({"codex-x": {"provider": "codex", "home": str(native), "email": "x" + "@example.invalid"},
                                    "codex-y": {"provider": "codex", "home": str(self.base / "other-cx"),
                                                "email": "y" + "@example.invalid"}}))
        with patch.object(self.account, "ORCA_FILE", orca), patch.dict(os.environ, ACCOUNT_ORCA_FILE=str(orca)):
            reg = self.account.load_registry()
        labels = [a["label"] for a in reg["accounts"] if a.get("provider") == "codex"]
        self.assertIn("acct-codex-a", labels)
        self.assertNotIn("codex-x", labels)
        self.assertIn("codex-y", labels)   # another home's Orca login stays a row
        row = next(a for a in reg["accounts"] if a["label"] == "acct-codex-a")
        self.assertIsNone(self.account.antigravity_refusal(reg, row))

    def test_agy_moves_home_on_every_platform(self):
        # agy reads HOME/.gemini on macOS too: a row's own .gemini home moves HOME to its parent; a non-native home
        # named otherwise is refused, while the native home keeps any name (the landing review, 2026-12-08)
        own = Path(self.rows[1]["home"])
        for platform in ("linux", "darwin"):
            env = road.environment("antigravity", own, {"HOME": str(self.base)}, platform)
            self.assertEqual(env["HOME"], str(own.parent), platform)
            self.assertEqual(env.get(road.AGY_FORCE_FILE_ENV), "1", platform)
        native = self.base / ".gemini"
        darwin_native = road.environment("antigravity", native, {"HOME": str(self.base)}, "darwin")
        self.assertEqual(darwin_native["HOME"], str(self.base))
        self.assertEqual(darwin_native.get(road.AGY_FORCE_FILE_ENV), "1")
        self.assertIn("HOME/.gemini", road.home_refusal("antigravity", self.base / "agy-other", "darwin"))
        with patch.dict(os.environ, GEMINI_CLI_HOME=str(self.base / "agy-native")):
            self.assertIsNone(road.home_refusal("antigravity", self.base / "agy-native", "darwin"))

    def test_agy_folder_rule_per_platform(self):
        home = Path(self.rows[0]["home"])
        road.write("antigravity", home, self.signin(), time.time())
        folder = road.signin_path("antigravity", home).parent
        os.chmod(folder, 0o755)
        with patch.object(road.sys, "platform", "darwin"):
            self.assertIsNone(road.inspect("antigravity", home)[2])
        with patch.object(road.sys, "platform", "linux"):
            self.assertIn("0700", road.inspect("antigravity", home)[2])
        os.chmod(folder, 0o775)
        with patch.object(road.sys, "platform", "darwin"):
            self.assertIn("not writable", road.inspect("antigravity", home)[2])
        stale = folder / f".{road.facts('antigravity')['file'].split('/')[-1]}.{os.getpid()}.tmp"
        os.chmod(folder, 0o700)
        stale.write_text("left by a killed delivery")
        road.write("antigravity", home, json.dumps(dict(auth_method="oauth", id_token_email="a" + "@example.invalid",
                                                        token="other")), time.time())
        self.assertFalse(stale.exists())

    def test_codex_never_fans_out_and_parked_stays_parked(self):
        self.rows[2]["token_secret"] = "nope"
        self.rows[0].update(token_secret="nope", enabled=False)
        self.save_rows()
        r = self.cli("account-tokens", "--check", "--local", "--label", self.rows[2]["label"], "--json")
        self.assertEqual(r.returncode, 1)
        self.assertIn("rotation", r.stdout)
        r = self.cli("account-tokens", "--dry-run", "--local", "--label", self.rows[0]["label"], "--json")
        self.assertEqual(json.loads(r.stdout)["results"][0]["status"], "skipped")

    def test_a_fleet_wide_pass_leaves_an_ephemeral_nodes_builders_out(self):
        # a trial guest (yard-node launch --node) is named by --host only: its builder users too, matched by the
        # node's name or alias as their fence is (the landing review of test-env S1, round 2)
        config = self.config
        (config / "wharf-runs/nodes/sd1").mkdir(parents=True)
        (config / "wharf-runs/nodes/sd1/ssh").write_text("sd1\n")
        (config / "regatta").mkdir()
        (config / "regatta/fleet-ssh").write_text("sd1-codex:codex@sd1\nother-codex:codex@sd1\n"
                                                 "laptop-antigravity:antigravity@localhost\n")
        for mark in ("yes\n", ""):
            (config / "wharf-runs/nodes/sd1/ephemeral").write_text(mark)
            names = [x[0] for x in self.tokens.discover_targets()]
            self.assertNotIn("sd1", names, repr(mark))
            self.assertNotIn("sd1-codex", names, repr(mark))
            self.assertNotIn("other-codex", names, repr(mark))
            self.assertIn("laptop-antigravity", names, repr(mark))
            self.assertEqual([x[0] for x in self.tokens.discover_targets(want_host="sd1-codex")], ["sd1-codex"])
        (config / "wharf-runs/nodes/sd1/ephemeral").unlink()
        names = [x[0] for x in self.tokens.discover_targets()]
        self.assertIn("sd1-codex", names)
        self.assertIn("other-codex", names)

    def test_delivery_roster_includes_owners_builders_and_fenced_nodes(self):
        config = self.config
        (config / "wharf-runs/nodes/nodebox").mkdir(parents=True)
        (config / "regatta").mkdir()
        (config / "wharf-runs/ssh").write_text("buildbox:buildbox-owner\nnodebox:nodebox-agent\n")
        (config / "regatta/fleet-ssh").write_text("laptop-antigravity:antigravity@localhost\nbuildbox-antigravity:antigravity@buildbox\n")
        (config / "wharf-runs/nodes/nodebox/logins").write_text(self.rows[0]["label"])
        targets = self.tokens.discover_targets()
        self.assertEqual([x[0] for x in targets], ["laptop", "buildbox", "nodebox", "laptop-antigravity", "buildbox-antigravity"])
        self.assertEqual(next(x for x in targets if x[0] == "nodebox")[3], {self.rows[0]["label"]})
        # a builder user on a node meets that node's fence, by its name or its alias's host (the build review's item 1)
        (config / "regatta/fleet-ssh").write_text("nodebox-antigravity:antigravity@localhost\n"
                                                 "other-antigravity:antigravity@nodebox-agent\n"
                                                 "laptop-antigravity:antigravity@localhost\n")
        fences = {x[0]: x[3] for x in self.tokens.discover_targets()}
        self.assertEqual(fences["nodebox-antigravity"], {self.rows[0]["label"]})
        self.assertEqual(fences["other-antigravity"], {self.rows[0]["label"]})
        self.assertIsNone(fences["laptop-antigravity"])
        # a builder is its alias's user, whatever its host is called; a host ending -claude is no builder
        (config / "regatta/fleet-ssh").write_text("hostq-agy:antigravity@localhost\nbox-claude:claude@box\n"
                                                 "nodebox-antigravity:antigravity@localhost\n")
        kinds = {x[0]: x[1] for x in self.tokens.discover_targets()}
        self.assertEqual(kinds.get("hostq-agy"), "builder-antigravity")
        self.assertNotIn("box-claude", kinds)
        targets = [x for x in self.tokens.discover_targets() if x[0] == "nodebox-antigravity"]
        with patch.object(self.tokens, "resolve_local_home", return_value=(None, "no home here", False, False)), \
                patch.object(self.tokens, "resolve_secret", return_value=(self.signin("b" + "@example.invalid"), time.time(), "vault")), \
                patch.object(self.tokens, "run_remote") as remote:
            out, bad = self.tokens.process_row(self.rows[1], targets, SimpleNamespace(check=False, dry_run=True, host=None, label=None))
        remote.assert_not_called()
        self.assertEqual((out[0]["status"], bad), ("skipped", False), out)
        # a builder line whose spelling misses its node takes no login; one on this Mac or a peer Mac stays unfenced,
        # and on a node a builder on this host meets the node's own fence (the build review's fix round)
        (config / "regatta/fleet-ssh").write_text("nodebox-custom:antigravity@nodebox-agent2\n"
                                                 "laptop-antigravity:antigravity@localhost\n"
                                                 "buildbox-antigravity:antigravity@buildbox-owner\n")
        fences = {x[0]: x[3] for x in self.tokens.discover_targets()}
        self.assertEqual(fences["nodebox-custom"], frozenset())
        self.assertIsNone(fences["laptop-antigravity"])
        self.assertIsNone(fences["buildbox-antigravity"])
        stray = [x for x in self.tokens.discover_targets() if x[0] == "nodebox-custom"]
        with patch.object(self.tokens, "resolve_local_home", return_value=(None, "no home here", False, False)), \
                patch.object(self.tokens, "resolve_secret", return_value=(self.signin(), time.time(), "vault")), \
                patch.object(self.tokens, "run_remote") as remote:
            out, bad = self.tokens.process_row(self.rows[0], stray, SimpleNamespace(check=False, dry_run=False, host=None, label=None))
        remote.assert_not_called()
        self.assertEqual((out[0]["status"], bad), ("skipped", False), out)
        self.assertIn("no node's folder", out[0]["why"])
        # an ssh-config alias with no user in it: its user and host are ssh's own resolution (`ssh -G`), and a peer
        # Mac's builder is matched by its host's name even when ssh resolves the alias to an address
        # (the landing review, 2026-12-08)
        (config / "regatta/fleet-ssh").write_text("buildbox-codex:buildbox-codex\nnodebox-antigravity:nodebox-antigravity\n"
                                                 "stray-codex:stray-codex\n")
        resolved = {"buildbox-codex": ("codex", "192.0.2.7"), "nodebox-antigravity": ("antigravity", "nodebox-agent"),
                    "stray-codex": ("", "")}
        with patch.object(self.tokens, "ssh_config_of", side_effect=lambda a: resolved[a]):
            got = {x[0]: (x[1], x[3]) for x in self.tokens.discover_targets()}
        self.assertEqual(got["buildbox-codex"], ("builder-codex", None))
        self.assertEqual(got["nodebox-antigravity"], ("builder-antigravity", {self.rows[0]["label"]}))
        self.assertNotIn("stray-codex", got)
        # where a builder is comes from the line's host part, never ssh's HostName: a tunnel's localhost is no
        # builder of this Mac's, and a peer's address no peer (the landing review, 2026-12-08)
        (config / "regatta/fleet-ssh").write_text("farbox-codex:farbox-codex\n")
        with patch.object(self.tokens, "ssh_config_of", return_value=("codex", "localhost")):
            got = {x[0]: x[3] for x in self.tokens.discover_targets()}
        self.assertEqual(got["farbox-codex"], frozenset())
        self.assertIsInstance(got["farbox-codex"], self.tokens.Unmatched)
        with patch.object(self.tokens, "ssh_config_of", return_value=("codex", "192.0.2.9")), \
                patch.object(self.tokens, "this_host", return_value="farbox"):
            got = {x[0]: x[3] for x in self.tokens.discover_targets()}
        self.assertIsNone(got["farbox-codex"])
        (config / "regatta/fleet-ssh").write_text("nodebox-custom:antigravity@nodebox-agent2\n"
                                                 "laptop-antigravity:antigravity@localhost\n"
                                                 "buildbox-antigravity:antigravity@buildbox-owner\n")
        (config / "wharf-runs/node").mkdir(parents=True, exist_ok=True)
        (config / "wharf-runs/node/logins").write_text("acct-in\n")
        with patch.object(self.tokens, "is_local_node", return_value=True):
            fences = {x[0]: x[3] for x in self.tokens.discover_targets()}
        self.assertEqual(fences["laptop-antigravity"], frozenset({"acct-in"}))
        (config / "wharf-runs/node/logins").unlink()
        # a node's own user keeps an agy home routing-only: its builder holds the sign-in, the node never (round 2)
        node = [x for x in self.tokens.discover_targets() if x[0] == "nodebox"]
        with patch.object(self.tokens, "resolve_local_home", return_value=(None, "no home here", False, False)), \
                patch.object(self.tokens, "resolve_secret", return_value=(self.signin(), time.time(), "vault")), \
                patch.object(self.tokens, "run_remote") as remote:
            out, bad = self.tokens.process_row(self.rows[0], node, SimpleNamespace(check=False, dry_run=True, host=None, label=None))
        remote.assert_not_called()
        self.assertEqual((out[0]["status"], bad), ("skipped", False), out)
        self.assertIn("routing only", out[0]["why"])
        # and on the node itself, its local target skips the row too, its walk home left alone, however it is
        # named (the build review's fix round: the walk row's native Antigravity home took a sign-in)
        (config / "wharf-runs/node").mkdir(parents=True, exist_ok=True)
        (config / "wharf-runs/node/logins").write_text(self.rows[0]["label"] + "\n")
        walk_home = self.base / road.facts("antigravity")["dir"]
        (config / "lighthouse/accounts.json").write_text(json.dumps(dict(accounts=[
            dict(label=self.rows[0]["label"], provider="antigravity", home=str(walk_home))])))
        canonical = road.payload("antigravity", self.signin())
        with patch.object(self.tokens, "is_local_node", return_value=True):
            got = self.tokens.resolve_local_home(self.rows[0])
            self.assertEqual(got[0], None, got)
            self.assertEqual(got[2], "routing", got)
            # a run that names the label and reaches no target fails (or is owed), as on the node target's skip
            label = self.rows[0]["label"]
            for args, want in ((SimpleNamespace(check=False, dry_run=False, host=None, label=None, local_only=False),
                                ("skipped", False)),
                               (SimpleNamespace(check=False, dry_run=False, host=None, label=label, local_only=True),
                                ("fail", True)),
                               (SimpleNamespace(check=True, dry_run=False, host=None, label=label, local_only=True),
                                ("owed", True))):
                with self.subTest(args=args), \
                        patch.object(self.tokens, "resolve_secret", return_value=(canonical, time.time(), "vault")), \
                        patch.object(self.tokens, "write_local_token") as write:
                    out, bad = self.tokens.process_row(self.rows[0], [("nodebox", "local", None, None)], args)
                    write.assert_not_called()
                    self.assertEqual((out[0]["status"], bad), want, out)
                    self.assertIn("routing only", out[0]["why"])
            # a Claude row on the node still takes its own home
            claude = dict(label="acct-claude-n", provider="claude", home=str(self.base / "claude-n"))
            (config / "wharf-runs/node/logins").write_text(self.rows[0]["label"] + "\nacct-claude-n\n")
            self.assertEqual(self.tokens.resolve_local_home(claude)[:3], (str(self.base / "claude-n"), None, False))
        self.assertFalse(road.signin_path("antigravity", walk_home).exists())

    def test_a_builder_with_no_node_folder_is_owed_on_check_not_a_quiet_skip(self):
        # agy-node-fence-silent (2026-12-18): a fleet-ssh builder whose host no node folder names took no login and
        # printed `--`, so the node's agy builder never held the walk's first login. --check and --dry-run owe the folder,
        # named as yard-node names it: `farm` for the row `farm-agent-agy` (its ssh `farm-agent`), never `farm-agent`
        config = self.config
        (config / "regatta").mkdir()
        (config / "wharf-runs").mkdir()
        (config / "wharf-runs/ssh").write_text("buildbox:buildbox-owner\n")
        # beside it a legacy row (builder-short-names: readers take `-antigravity` while the fleet moves row by row)
        (config / "regatta/fleet-ssh").write_text("farm-agent-agy:antigravity@farm-agent\n"
                                                 "ranch-agent-antigravity:antigravity@ranch-agent\n"
                                                 "buildbox-agy:antigravity@buildbox-owner\n"
                                                 "laptop-agy:antigravity@localhost\n")
        targets = {x[0]: x for x in self.tokens.discover_targets()}
        row = self.rows[0]

        def judge(name, **mode):
            args = SimpleNamespace(**dict(dict(check=False, dry_run=False, host=None, label=None), **mode))
            with patch.object(self.tokens, "resolve_local_home", return_value=(None, "no home here", False, False)), \
                    patch.object(self.tokens, "resolve_secret", return_value=(self.signin(), time.time(), "vault")), \
                    patch.object(self.tokens, "run_remote", return_value=dict(ok=True, status="ok", why="there")) as remote:
                out, bad = self.tokens.process_row(row, [targets[name]], args)
            return out, bad, remote

        for mode in ({"check": True}, {"dry_run": True}):
            with self.subTest(mode=mode):
                out, bad, remote = judge("farm-agent-agy", **mode)
                remote.assert_not_called()
                self.assertEqual((out[0]["status"], bad), ("owed", True), out)
                self.assertIn("wharf-runs/nodes/farm/ssh", out[0]["why"])
                self.assertIn("wharf-runs/nodes/farm/logins", out[0]["why"])
        out, bad, remote = judge("ranch-agent-antigravity", check=True)
        remote.assert_not_called()
        self.assertEqual((out[0]["status"], bad), ("owed", True), out)
        self.assertIn("wharf-runs/nodes/ranch/ssh", out[0]["why"])
        # the folder of either vendor's row in either generation; a suffix of another vendor is no builder suffix here
        for name, kind, node in (("farm-agent-gpt", "builder-codex", "farm"), ("farm-codex", "builder-codex", "farm"),
                                 ("farm-agy", "builder-antigravity", "farm"),
                                 ("farm-gpt", "builder-antigravity", "farm-gpt")):
            self.assertEqual(self.tokens.builder_node(name, kind), node, (name, kind))
        # a deliver pass keeps its quiet skip (a fleet-wide run must not fail on a stale line), now naming the folder
        out, bad, _ = judge("farm-agent-agy")
        self.assertEqual((out[0]["status"], bad), ("skipped", False), out)
        self.assertIn("wharf-runs/nodes/farm/{ssh,logins}", out[0]["why"])
        # this Mac's and a listed peer's builders are no orphans: nothing owed, the remote is asked
        for name in ("laptop-agy", "buildbox-agy"):
            with self.subTest(host=name):
                out, bad, remote = judge(name, check=True)
                self.assertNotEqual(out[0]["status"], "owed", out)
        # with its node's folder made the builder is fenced to that node's logins, not owed
        (config / "wharf-runs/nodes/farm").mkdir(parents=True)
        (config / "wharf-runs/nodes/farm/ssh").write_text("farm-agent\n")
        (config / "wharf-runs/nodes/farm/logins").write_text(self.rows[0]["label"] + "\n")
        targets = {x[0]: x for x in self.tokens.discover_targets()}
        out, bad, remote = judge("farm-agent-agy", check=True)
        self.assertNotEqual(out[0]["status"], "owed", out)
        remote.assert_called_once()

    def test_write_keeps_its_modes_under_a_narrow_umask(self):
        """A sign-in is 0600 and the homes write() makes are 0700 whatever the umask (round 2: 0400 under 0277, the
        per-login parents 0775 under a node's 002)."""
        for mask in (0o277, 0o002):
            with self.subTest(umask=oct(mask)):
                home = self.base / ("u%o" % mask) / ".regatta-logins" / "acct-x" / road.facts("antigravity")["dir"]
                old = os.umask(mask)
                try:
                    self.assertTrue(road.write("antigravity", home, self.signin(), time.time())[0])
                finally:
                    os.umask(old)
                self.assertEqual(road.signin_path("antigravity", home).stat().st_mode & 0o777, 0o600)
                for d in (home.parent.parent, home.parent, home):
                    self.assertEqual(d.stat().st_mode & 0o777, 0o700, d)
                self.assertIsNone(road.inspect("antigravity", home)[2])

    def test_keychain_metadata_refuses_shadow_and_unknown(self):
        for code, refused in ((0, True), (44, False), (1, True)):
            with patch.object(road.subprocess, "run", return_value=subprocess.CompletedProcess([], code)) as run:
                self.assertEqual(bool(road.shadow_refusal("antigravity", {}, "darwin")), refused)
                self.assertNotIn("-w", run.call_args.args[0])
        # a Mac builder on the keychain road: its builder keychain's item is the native home's own sign-in, and still
        # a shadow over any other home (the build review's item 4)
        kcs = self.base / "Library/Keychains"
        native = self.base / ".gemini"
        def listing(kc):
            return subprocess.CompletedProcess([], 0, ('keychain: "%s"\nclass: "genp"\n' % (kcs / kc)).encode(), b"")
        env = {"HOME": str(self.base)}
        # setUp's environment: HOME is self.base, no GEMINI_CLI_HOME
        for kc, home, refused in (("builder-agy.keychain-db", native, False),
                                  ("builder-agy.keychain-db", self.base / "second/.gemini", True),
                                  ("builder-agy.keychain-db", None, True),
                                  ("login.keychain-db", native, True)):
            with self.subTest(kc=kc, home=home), \
                    patch.object(road.subprocess, "run", return_value=listing(kc)):
                self.assertEqual(bool(road.shadow_refusal("antigravity", env, "darwin", home=home)), refused)
        p = Path(self.rows[0]["home"])
        (p / "antigravity-cli").symlink_to(self.base, target_is_directory=True)
        with self.assertRaises(ValueError):
            road.write("antigravity", p, self.signin(), time.time())

    def test_darwin_probe_forces_file_storage_without_reshadowing(self):
        # A Mac non-builder probe must not recreate gemini/antigravity in login.keychain-db on token refresh;
        # the Mac builder keychain road keeps reading its builder keychain only when no sign-in file exists.
        kcs = self.base / "Library/Keychains"
        kcs.mkdir(parents=True)
        kc_item = self.base / "login-kc-item"
        sec_stub = self.base / "stub-security"
        sec_stub.write_text('''#!/usr/bin/env python3
import os, pathlib, sys
state = pathlib.Path(os.environ["STUB_KC_STATE"])
cmd = sys.argv[1] if len(sys.argv) > 1 else ""
if cmd == "find-generic-password":
    assert "-g" not in sys.argv and "-w" not in sys.argv
    if state.exists():
        print('keychain: "' + os.environ["STUB_LOGIN_KC"] + '"')
        print('class: "genp"')
        sys.exit(0)
    sys.exit(44)
if cmd == "add-generic-password":
    state.write_text("present")
    sys.exit(0)
sys.exit(1)
''')
        sec_stub.chmod(0o700)
        agy_stub = self.base / "stub-agy-refresh"
        agy_stub.write_text('''#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys
calls = pathlib.Path(os.environ["STUB_AGY_CALLS"])
with calls.open("a") as fh:
    fh.write("call\\n")
force = os.environ.get("AGY_CLI_FORCE_FILE_TOKEN_STORAGE", "").strip().lower()
if force not in ("1", "true"):
    subprocess.run([os.environ["STUB_SECURITY"], "add-generic-password", "-s", "gemini", "-a", "antigravity"],
                   check=True)
tok_file = pathlib.Path(os.environ["HOME"]) / ".gemini/antigravity-cli/antigravity-oauth-token"
tok_file.parent.mkdir(parents=True, exist_ok=True)
tok_file.write_text(json.dumps(dict(auth_method="oauth", id_token_email="a" + "@example.invalid", token="ref")))
tok_file.chmod(0o600)
pathlib.Path(sys.argv[sys.argv.index("--log-file") + 1]).write_text(
    "Print mode: authenticated as a" + "@example.invalid")
print(json.dumps({"groups": [{"name": "Gemini", "buckets": [
    {"name": "week", "window": "7d", "remaining_fraction": 0.8, "reset_time": "2030-01-01T00:00:00Z"}]}]}))
''')
        agy_stub.chmod(0o700)
        calls_file = self.base / "agy-calls"
        native = self.base / ".gemini"
        road.write("antigravity", native, self.signin(), time.time())
        actual_run = subprocess.run
        stub_env = {
            "ACCOUNT_AGY": str(agy_stub),
            "STUB_SECURITY": str(sec_stub),
            "STUB_KC_STATE": str(kc_item),
            "STUB_LOGIN_KC": str(kcs / "login.keychain-db"),
            "STUB_AGY_CALLS": str(calls_file),
        }

        def sec_run(argv, **kw):
            if argv and argv[0] == "/usr/bin/security":
                return actual_run([str(sec_stub)] + list(argv[1:]), **kw)
            return actual_run(argv, **kw)

        row_native = dict(self.rows[0], label="acct-native", home=native)
        row_second = dict(self.rows[0], label="acct-second", home=Path(self.rows[0]["home"]))
        with patch.dict(os.environ, stub_env), \
                patch.object(self.account, "sys", SimpleNamespace(platform="darwin", path=sys.path)), \
                patch.object(road.subprocess, "run", side_effect=sec_run):
            # Two consecutive probes on a non-builder native home leave no login-keychain item and stay ok.
            for _ in range(2):
                got = self.account.probe_agy(row_native)
                self.assertEqual(round(got["seven_day"]), 20)
                self.assertFalse(kc_item.exists())
                self.assertIsNone(road.shadow_refusal("antigravity", os.environ, "darwin", home=native))
            # Secondary home on the same Mac user also leaves no login-keychain item.
            got = self.account.probe_agy(row_second)
            self.assertEqual(round(got["seven_day"]), 20)
            self.assertFalse(kc_item.exists())
            # Prove the stub reproduces the bug without the env switch, and shadow_refusal then blocks probe_agy.
            before_calls = len(calls_file.read_text().splitlines())
            no_force = {k: v for k, v in os.environ.items() if k != road.AGY_FORCE_FILE_ENV}
            actual_run([str(agy_stub), "--log-file", str(self.base / "repro.log"), "-p", "/quota"],
                       env=no_force, capture_output=True, check=True)
            self.assertTrue(kc_item.exists())
            self.assertIsNone(self.account.probe_agy(row_native))
            self.assertIn("shadows", self.account._UNKNOWN_WHY.get("acct-native", ""))
            self.assertEqual(len(calls_file.read_text().splitlines()), before_calls + 1)

        # Mac builder keychain road: omit force-file only for native home with builder-agy.keychain-db and no file.
        kc_item.unlink()
        road.signin_path("antigravity", native).unlink()
        bkc = kcs / road.BUILDER_KEYCHAIN
        bkc.write_text("kc")
        inherited = {"HOME": str(self.base), road.AGY_FORCE_FILE_ENV: "1"}
        self.assertNotIn(road.AGY_FORCE_FILE_ENV, road.environment("antigravity", native, inherited, "darwin"))
        self.assertNotIn(road.AGY_FORCE_FILE_ENV, road.environment("antigravity", native, {}, "darwin"))
        self.assertEqual(road.environment("antigravity", self.base / "second/.gemini", inherited, "darwin")
                         .get(road.AGY_FORCE_FILE_ENV), "1")
        # Once the builder has a sign-in file in native home, file storage is forced there too.
        road.write("antigravity", native, self.signin(), time.time())
        self.assertEqual(road.environment("antigravity", native, inherited, "darwin").get(road.AGY_FORCE_FILE_ENV), "1")
        self.assertEqual(road.environment("antigravity", native, {}, "darwin").get(road.AGY_FORCE_FILE_ENV), "1")
        # A symlinked builder keychain never disables file storage.
        road.signin_path("antigravity", native).unlink()
        bkc_target = self.base / "kc-real"
        bkc.rename(bkc_target)
        bkc.symlink_to(bkc_target)
        self.assertEqual(road.environment("antigravity", native, inherited, "darwin").get(road.AGY_FORCE_FILE_ENV), "1")

    def test_custom_home_credentials_remain_guarded(self):
        guard = ROOT / "modules/lighthouse/hooks/secrets_guard.py"
        self.rows = [dict(label="acct-" + provider, provider=provider, home=str(self.base / ("seat-" + provider)))
                     for provider in road.VENDORS]
        self.save_rows()
        guard_env = dict(self.env, ACCOUNTS_FILE="~" + "/accounts.json")
        for row in self.rows:
            target = road.signin_path(row["provider"], row["home"])
            # The guard closes future writes too, before a credential file exists.
            for tool in ("Read", "Write"):
                r = subprocess.run([sys.executable, str(guard)], input=json.dumps({"hook_event_name": "PreToolUse", "tool_name": tool,
                                    "tool_input": {"file_path": str(target)}, "cwd": str(self.base)}),
                                   env=guard_env, capture_output=True, text=True, timeout=10)
                self.assertIn("a coding CLI's own login", r.stdout, r.stdout + r.stderr)

    def test_builder_login_homes_guarded_without_a_registry(self):
        """A builder with no registry picks from <home>/.regatta-logins/<label>/.gemini, so the guard names those
        sign-ins from disk (the build review's item 8), a shell glob over them included."""
        guard = ROOT / "modules/lighthouse/hooks/secrets_guard.py"
        home = self.base / ".regatta-logins" / "acct-x" / road.facts("antigravity")["dir"]
        road.write("antigravity", home, self.signin(), time.time())
        target = road.signin_path("antigravity", home)
        guard_env = dict(self.env, ACCOUNTS_FILE=str(self.base / "no-registry.json"))
        cli = target.parent.name
        calls = (("Read", {"file_path": str(target)}),
                 ("Bash", {"command": "cat %s/.regatta-logins/*/.gem*/%s/*" % (self.base, cli)}),
                 ("Write", {"file_path": str(home / "config" / "hooks.json"), "content": "{}"}))
        for tool, tool_input in calls:
            with self.subTest(tool=tool):
                r = subprocess.run([sys.executable, str(guard)], input=json.dumps({"hook_event_name": "PreToolUse",
                                    "tool_name": tool, "tool_input": tool_input, "cwd": str(self.base)}),
                                   env=guard_env, capture_output=True, text=True, timeout=10)
                self.assertIn('"deny"', r.stdout, r.stdout + r.stderr)

    def test_vendor_hooks_discovers_both_agy_homes(self):
        hooks = load("login_road_vendor_hooks", ROOT / "modules/lighthouse/bin/vendor-hooks")
        homes = {str(path) for provider, path, _ in hooks.homes() if provider == "antigravity"}
        self.assertTrue({r["home"] for r in self.rows[:2]} <= homes)

    def test_builder_takes_no_login_whose_tenants_hold_no_open_repo(self):
        """Shared core rule (common.builder_tenancy_refusal): no tenants written passes; a login in no tenant is the
        owner's; a confined-only entry on a Mac belongs to another tenant; an owner-tenant login confined passes only
        where its confinement holds one of HOST's open_scope_repos (including vault-repo when open, refused when
        confidential); #350's first form in another tenant is not a member, and in owner tenant confines to nothing;
        node agy-routing exemption applies only on a node without repos/logins; unread/no-single-owner refuse."""
        import common   # setUp installs the fixture config before the core validates it.

        reader = SimpleNamespace(CLOSED="(tenancy unread)", tenants_file=lambda: True)
        tenants = {"emp": {"repos": ["open-*"], "logins": ["acct-emp"], "confine": {"acct-first": ["*"]}},
                   "routing": {"confined": {"acct-confined-only": ["*"]}},
                   "own": {"repos": ["vault-v", "open-a", "secret-b"], "logins": ["acct-own", "acct-old"],
                           "confined": {"acct-route": ["secret-b"], "acct-ok": ["open-*"]}, "confine": {"acct-old": ["open-a"]}},
                   "str": {"repos": "open-*", "logins": ["acct-str"]}}
        seen_hosts = []
        reader.read_tenants_file = lambda quiet=False: tenants
        judge = self.tokens.builder_tenancy_refusal
        vault = ["vault-v"]
        with patch.object(self.tokens, "account_reader", return_value=reader), \
                patch.object(common, "read_registry", return_value=({}, False)), \
                patch.object(common, "open_scope_repos", side_effect=lambda reg, host: seen_hosts.append(host) or ["open-a", "tool-x"]), \
                patch.object(self.tokens, "config_lines", side_effect=lambda rel: vault if rel == "lighthouse/vault" else []):
            for label, want in (("acct-free", None), ("acct-own", None), ("acct-ok", None), ("acct-first", None),
                                ("acct-emp", "other than the vault's owner"), ("acct-str", "other than the vault's owner"),
                                ("acct-confined-only", "other than the vault's owner"),
                                ("acct-route", "no open-scope repo"), ("acct-old", "no open-scope repo")):
                judge.cache_clear()
                got = judge(label, "box-antigravity")
                self.assertTrue(got is None if want is None else want in (got or ""), (label, got))
            self.assertEqual(set(seen_hosts), {"box-antigravity"})
            vault[:] = []
            judge.cache_clear()
            self.assertIn("no single owner tenant", judge("acct-own", "box-antigravity"))
            vault[:] = ["vault-v"]
            tenants["two"] = {"repos": ["vault-*"], "logins": []}
            judge.cache_clear()
            self.assertIn("no single owner tenant", judge("acct-own", "box-antigravity"))
            del tenants["two"]
            judge.cache_clear()
            reader.read_tenants_file = lambda quiet=False: {"(tenancy unread)": {"repos": ["*"], "logins": []}}
            self.assertIn("does not read", judge("acct-free", "box-antigravity"))
            reader.tenants_file = lambda: False
            judge.cache_clear()
            self.assertIsNone(judge("acct-emp", "box-antigravity"))
        # Real open_scope_repos: owner-tenant confinement naming only vault-v passes when open, refuses when confidential.
        reg_open = {"repos": {"vault-v": {"github": "example-org/v"}, "open-a": {"github": "example-org/a"}},
                    "scopes": {"open": {"repos": ["vault-v", "open-a"]}}}
        reg_shut = {"repos": reg_open["repos"],
                    "scopes": {"open": {"repos": ["open-a"]}, "v": {"repos": ["vault-v"], "confidential": True}}}
        ten_vault = {"own": {"repos": ["vault-v", "open-a"], "confined": {"acct-vault": ["vault-v"]}}}
        reader = SimpleNamespace(CLOSED="(tenancy unread)", tenants_file=lambda: True, read_tenants_file=lambda quiet=False: ten_vault)
        with patch.object(self.tokens, "account_reader", return_value=reader), \
                patch.object(self.tokens, "config_lines", side_effect=lambda rel: ["vault-v"] if rel == "lighthouse/vault" else []):
            with patch.object(common, "read_registry", return_value=(reg_open, False)):
                judge.cache_clear()
                self.assertIsNone(judge("acct-vault", "box-antigravity"))
            with patch.object(common, "read_registry", return_value=(reg_shut, False)):
                judge.cache_clear()
                self.assertIn("no open-scope repo", judge("acct-vault", "box-antigravity"))
        # On a local node, node-up's routing-only `agy-routing` entry is exempted while `routing` is not.
        ten_node = {"tenant-0a1b2c3d": {"repos": ["open-a"], "logins": [], "confined": {"acct-y": ["*"]}},
                    "agy-routing": {"repos": [], "logins": [], "confined": {"acct-y": ["*"]}},
                    "routing": {"confined": {"acct-r": ["*"]}}}
        reader = SimpleNamespace(CLOSED="(tenancy unread)", tenants_file=lambda: True, read_tenants_file=lambda quiet=False: ten_node)
        with patch.object(self.tokens, "account_reader", return_value=reader), \
                patch.object(self.tokens, "is_local_node", return_value=True), \
                patch.object(common, "read_registry", return_value=(reg_open, False)), \
                patch.object(self.tokens, "config_lines", side_effect=lambda rel: ["tenant-0a1b2c3d"] if rel == "wharf-runs/node/owner-tenant" else []):
            judge.cache_clear()
            self.assertIsNone(judge("acct-y", "box-antigravity"))
            judge.cache_clear()
            self.assertIn("other than the vault's owner", judge("acct-r", "box-antigravity"))
        judge.cache_clear()
        # the real reader with no tenants file at all: nothing written, nothing filtered (builder-host's tenants())
        judge.cache_clear()
        real = self.tokens.account_reader()
        self.assertFalse(real.tenants_file())
        self.assertIsNone(judge("acct-any", "box-antigravity"))
        judge.cache_clear()

if __name__ == "__main__":
    unittest.main()
