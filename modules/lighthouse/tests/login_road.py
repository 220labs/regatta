"""Multiple vendor rows, shared delivery and empty-keyring rules, without a real login."""
import argparse
import importlib.machinery
import importlib.util
from contextlib import ExitStack, redirect_stdout
from io import StringIO
import json
import os
import pwd
from pathlib import Path
import shutil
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

    @unittest.skipUnless((ROOT / "modules/wharf-runs/node/node-up.py").is_file(),
                         "node identity handover needs the private node/node-up.py installer")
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

    def test_probe_agy_blocks_security_cli_under_moved_home_on_darwin(self):
        """A moved-HOME agy probe on macOS blocks /usr/bin/security so token refreshes fall back to file storage
        without spawning SecurityAgent."""
        moved_env = {"HOME": str(Path(self.rows[0]["home"]).parent)}
        native_env = {"HOME": str(self.base)}
        link_home = self.base / "home-link"
        link_home.symlink_to(self.base, target_is_directory=True)
        with patch.object(self.account, "sys", SimpleNamespace(platform="linux", path=sys.path)):
            self.assertEqual(self.account._agy_sandbox_prefix(moved_env), [])
        with patch.object(self.account, "sys", SimpleNamespace(platform="darwin", path=sys.path)), \
                patch.object(self.account, "_SANDBOX_EXEC_OK", None), \
                patch.object(self.account.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run_mock:
            self.assertEqual(self.account._agy_sandbox_prefix({}), [])
            self.assertEqual(self.account._agy_sandbox_prefix(native_env), [])
            self.assertEqual(self.account._agy_sandbox_prefix({"HOME": str(link_home)}), [])
            self.assertEqual(run_mock.call_count, 0)
            prefix = self.account._agy_sandbox_prefix(moved_env)
            self.assertEqual(prefix[1:2], ["-p"])
            self.assertTrue(prefix[0].endswith("/sandbox-exec"))
            self.assertIn("/usr/bin/security", prefix[2])
            self.assertEqual(run_mock.call_count, 1)
            # the availability probe runs the wall itself, not a bare profile
            self.assertEqual(run_mock.call_args[0][0], prefix + ["/usr/bin/true"])
            # Cached True avoids re-probing on subsequent calls.
            self.assertEqual(self.account._agy_sandbox_prefix(moved_env), prefix)
            self.assertEqual(run_mock.call_count, 1)
        # Probe failure (e.g. nested seatbelt or missing binary) caches False and returns [] without re-probing.
        for outcome in (SimpleNamespace(returncode=71), OSError("no sandbox-exec"), subprocess.TimeoutExpired("s", 5)):
            with self.subTest(outcome=outcome), \
                    patch.object(self.account, "sys", SimpleNamespace(platform="darwin", path=sys.path)), \
                    patch.object(self.account, "_SANDBOX_EXEC_OK", None), \
                    patch.object(self.account.subprocess, "run", side_effect=[outcome]) as run_mock:
                self.assertEqual(self.account._agy_sandbox_prefix(moved_env), [])
                self.assertEqual(self.account._agy_sandbox_prefix(moved_env), [])
                self.assertEqual(run_mock.call_count, 1)
        # Core / vendorbox absent or refusing fails safe to [].
        with patch.object(self.account, "sys", SimpleNamespace(platform="darwin", path=sys.path)), \
                patch.object(self.account, "_SANDBOX_EXEC_OK", None), \
                patch.object(self.account, "core", side_effect=ImportError("no core")):
            self.assertEqual(self.account._agy_sandbox_prefix(moved_env), [])

    def test_probe_agy_puts_the_wall_on_agys_argv(self):
        """On every OS: the prefix _agy_sandbox_prefix answers heads agy's argv, so a probe that lost it fails
        here and not only in the darwin-only real-seatbelt case."""
        argvs = []

        def popen(argv, **kw):
            argvs.append(list(argv))
            raise OSError("stop")
        # On a Mac shadow_refusal's own `security` call would meet the patched Popen and end the probe before agy.
        with patch.object(self.account, "_agy_sandbox_prefix", return_value=["/wall", "-p", "x"]), \
                patch.object(road, "shadow_refusal", return_value=None), \
                patch.object(self.account.subprocess, "Popen", side_effect=popen):
            self.assertIsNone(self.account.probe_agy(dict(self.rows[0], home=Path(self.rows[0]["home"]))))
        self.assertTrue(argvs)
        for argv in argvs:
            self.assertEqual(argv[:3], ["/wall", "-p", "x"])
            self.assertEqual(argv[3], self.account.agy_bin())

    @unittest.skipUnless(sys.platform == "darwin", "sandbox-exec is macOS only")
    def test_probe_agy_runs_under_a_real_security_deny_on_darwin(self):
        """The real sandbox-exec wraps the probe: the stand-in agy's exec of /usr/bin/security is refused.
        Only an exec refusal counts as blocked: `security help` touches no keychain and exits 0 when it runs,
        so a probe that lost its prefix fails here instead of passing on a keychain-less HOME's error."""
        moved_env = {"HOME": str(Path(self.rows[0]["home"]).parent)}
        bare = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        if bare.returncode != 0:
            self.skipTest("sandbox-exec unusable here")
        with patch.object(self.account, "_SANDBOX_EXEC_OK", None):
            self.assertTrue(self.account._agy_sandbox_prefix(moved_env), "sandbox-exec works but the wall does not start")
        agy = self.base / "agy-security-probe"
        agy.write_text('''#!/usr/bin/env python3
import errno, json, pathlib, subprocess, sys
try:
    subprocess.run(["/usr/bin/security", "help"], capture_output=True)
except OSError as e:
    if e.errno != errno.EPERM:
        raise
else:
    sys.stderr.write("/usr/bin/security ran: the probe is not under sandbox-exec\\n")
    sys.exit(3)
pathlib.Path(sys.argv[sys.argv.index("--log-file") + 1]).write_text(
    "Print mode: authenticated as " + "a" + "@example.invalid")
print(json.dumps({"groups": [{"name": "Gemini", "buckets": [
    {"name": "week", "window": "7d", "remaining_fraction": 0.75, "reset_time": "2030-01-01T00:00:00Z"}]}]}))
''')
        agy.chmod(0o700)
        actual_run = subprocess.run
        probe_run = lambda argv, **kw: (subprocess.CompletedProcess(argv, 44) if argv[0] == "/usr/bin/security"
                                       else actual_run(argv, **kw))
        with patch.dict(os.environ, ACCOUNT_AGY=str(agy)), \
                patch.object(self.account, "_SANDBOX_EXEC_OK", None), \
                patch.object(road.subprocess, "run", side_effect=probe_run):
            got = self.account.probe_agy(dict(self.rows[0], home=Path(self.rows[0]["home"])))
        self.assertIsNotNone(got)
        self.assertEqual(round(got["seven_day"]), 25)

    def nodes_config(self, folders, **keys):
        """A fresh wharf-runs/nodes (folder → its files) beside the named keys, `/` spelled `__`."""
        shutil.rmtree(self.config / "wharf-runs/nodes", ignore_errors=True)
        for folder, files in folders.items():
            (self.config / "wharf-runs/nodes" / folder).mkdir(parents=True)
            for name, text in files.items():
                (self.config / "wharf-runs/nodes" / folder / name).write_text(text + "\n")
        for key, text in keys.items():
            path = self.config / key.replace("__", "/")
            path.parent.mkdir(exist_ok=True)
            path.write_text(text + "\n")

    def test_a_node_folder_named_for_this_host_keeps_its_fence(self):
        """A folder whose `name` reads as this host stays a node, and one that is this host is no target; either way a
        peer or fleet-ssh line reaching it meets its logins fence, and this host's own row makes no node builder."""
        self.nodes_config({"farm": dict(ssh="farm-ssh", name="laptop", logins="acct-a")},
                          **{"wharf-runs__ssh": "vm:farm-ssh", "wharf-runs__features": "laptop-agy:agy",
                             "regatta__fleet-ssh": "laptop-agent-agy:antigravity@farm-ssh"})
        got = {t[0]: (t[1], t[3]) for t in self.tokens.discover_targets()}
        self.assertEqual(got, {"laptop": ("local", None), "farm": ("node", {"acct-a"}),
                               "laptop-agent-agy": ("builder-antigravity", {"acct-a"})})
        self.assertIn("farm", [t[0] for t in self.tokens.discover_targets(want_host="farm")])
        # this host's own builder row (`laptop-agy`) alone plans nothing on the node that borrows its name
        (self.config / "regatta/fleet-ssh").write_text("")
        self.assertEqual([t[0] for t in self.tokens.discover_targets()], ["laptop", "farm"])
        for folder in ("laptop", "laptop-agent"):   # the folder is this host's: no target, its fence still read by both lines
            self.nodes_config({folder: dict(ssh="farm-ssh", logins="acct-a", wants="agy")},
                              **{"regatta__fleet-ssh": "box-agy:antigravity@farm-ssh"})
            with patch.object(self.tokens, "this_host", return_value=folder):
                got = {t[0]: (t[1], t[3]) for t in self.tokens.discover_targets()}
            self.assertEqual(got, {folder: ("local", None), "vm": ("node", {"acct-a"}),
                                   "box-agy": ("builder-antigravity", {"acct-a"})})

    def test_this_hosts_own_folder_never_fences_or_hides_its_own_builder(self):
        """This host's own vendor builder stays unfenced where a node folder carries this host's name, `ephemeral` or
        not; the guest that folder describes, and a builder on it, still meet the folder's fence."""
        for extra, away in (({}, ["laptop-agent-agy"]), ({"ephemeral": ""}, [])):
            self.nodes_config({"laptop": dict(ssh="guest-ssh", logins="acct-a", **extra)},
                              **{"wharf-runs__ssh": "", "wharf-runs__features": "laptop-agy:agy", "regatta__fleet-ssh":
                                 "laptop-agy:antigravity@localhost\nlaptop-agent-agy:antigravity@guest-ssh"})
            got = {t[0]: (t[1], t[3]) for t in self.tokens.discover_targets()}
            self.assertEqual(got.pop("laptop"), ("local", None))
            self.assertEqual(got.pop("laptop-agy"), ("builder-antigravity", None), extra)
            self.assertEqual(got, {n: ("builder-antigravity", {"acct-a"}) for n in away}, extra)
        # an ssh-config alias for this host's own builder, whose HostName is localhost, is this host's too
        (self.config / "regatta/fleet-ssh").write_text("laptop-agy:own-builder\n")
        with patch.object(self.tokens, "ssh_config_of", return_value=("antigravity", "localhost")):
            got = {t[0]: t[3] for t in self.tokens.discover_targets()}
        self.assertEqual(got, {"laptop": None, "laptop-agy": None})

    def test_a_peer_line_to_this_hosts_own_guest_is_that_node(self):
        """A wharf-runs/ssh line reaching the guest of a folder named for this host is planned as a node under the
        folder's fence, with a builder on it: never dropped, never unfenced."""
        for line in ("guest:guest", "vm:guest", "vm:agent@guest"):
            name, _, road_alias = line.partition(":")
            self.nodes_config({"laptop": dict(ssh="guest", logins="acct-a")},
                              **{"wharf-runs__ssh": line, "wharf-runs__features": "",
                                 "regatta__fleet-ssh": f"{name}-agy:antigravity@{name}"})
            got = {t[0]: t[1:] for t in self.tokens.discover_targets()}
            self.assertEqual(got, {"laptop": ("local", None, None), name: ("node", road_alias, {"acct-a"}),
                                   f"{name}-agy": ("builder-antigravity", f"antigravity@{name}", {"acct-a"})})
            self.assertEqual([t[0] for t in self.tokens.discover_targets(want_host=name)], [name])
            (self.config / "wharf-runs/nodes/laptop/ephemeral").write_text("")
            self.assertEqual([t[0] for t in self.tokens.discover_targets()], ["laptop"])
            self.assertEqual([t[0] for t in self.tokens.discover_targets(want_host=name)], [name])

    def test_a_derived_agent_name_never_takes_another_folder(self):
        """Folders `a` and `a-agent` are two nodes, each with its own fence, alias and builder; `--host a-agent` is
        the folder of that name."""
        self.nodes_config({"a": dict(ssh="a-ssh", logins="acct-a"), "a-agent": dict(ssh="x-ssh", logins="acct-b")},
                          **{"wharf-runs__ssh": "", "wharf-runs__features": "a-agent-agy:agy", "regatta__fleet-ssh": ""})
        got = {t[0]: t[2:] for t in self.tokens.discover_targets()}
        self.assertEqual(got, {"laptop": (None, None), "a": ("a-ssh", {"acct-a"}), "a-agent": ("x-ssh", {"acct-b"}),
                               "a-agent-agy": (("x-ssh", "antigravity"), {"acct-b"})})
        self.assertEqual([t[0] for t in self.tokens.discover_targets(want_host="a-agent")], ["a-agent", "a-agent-agy"])

    def test_an_alias_never_takes_another_folders_name(self):
        """Folder names own their keys in either sort order: a builder is judged by its own node's fence and reached
        over its own node's alias, though another folder's ssh alias ends in that node's name."""
        for other in ("a", "c"):   # sorted before and after the folder `b`
            self.nodes_config({other: dict(ssh="agent@b", logins="acct-other", ephemeral=""),
                               "b": dict(ssh="b-ssh", logins="acct-b")},
                              **{"wharf-runs__features": "b-agy:agy", "regatta__fleet-ssh": "b-gpt:codex@b"})
            got = {t[0]: t for t in self.tokens.discover_targets()}
            self.assertEqual(got["b-gpt"][3], {"acct-b"}, other)
            self.assertEqual(got["b-agent-agy"][2:], (("b-ssh", "antigravity"), {"acct-b"}), other)
            self.assertNotIn(other, got)

    def test_no_folder_loses_its_place_to_anothers_alias_or_name(self):
        """Each of two folders whose names, aliases or `name` files collide keeps its own node, fence and builder, in
        either sort order: an alias or a derived name skips no folder, and no builder takes the other's row name."""
        def plan(folders, features, fleet=""):
            self.nodes_config(folders, **{"wharf-runs__ssh": "", "wharf-runs__features": features,
                                          "regatta__fleet-ssh": fleet})
            return {t[0]: t[2:] for t in self.tokens.discover_targets() if t[0] != "laptop"}
        agy = lambda alias: (alias, "antigravity")
        # `x` has no ssh file: its default alias is the other folder's name
        self.assertEqual(plan({"x": dict(logins="acct-a"), "x-agent": dict(ssh="far-ssh", logins="acct-b")},
                              "x-agent-agy:agy"),
                         {"x": ("x-agent", {"acct-a"}), "x-agent": ("far-ssh", {"acct-b"}),
                          "x-agent-agy": (agy("far-ssh"), {"acct-b"})})
        for other in ("a", "c"):   # its alias is the folder `b`'s bare name, sorted before and after it
            self.assertEqual(plan({other: dict(ssh="b", logins="acct-other"), "b": dict(ssh="b-ssh", logins="acct-b")},
                                  "b-agy:agy", "b-gpt:codex@b"),
                             {other: ("b", {"acct-other"}), "b": ("b-ssh", {"acct-b"}),
                              "b-gpt": ("codex@b", {"acct-b"}), "b-agent-agy": (agy("b-ssh"), {"acct-b"})}, other)
        self.assertEqual(plan({"a": dict(ssh="a-ssh", logins="acct-a", wants="agy"),
                               "a-agent": dict(ssh="x-ssh", logins="acct-b", wants="agy")}, ""),
                         {"a": ("a-ssh", {"acct-a"}), "a-agent": ("x-ssh", {"acct-b"}),
                          "a-agy": (agy("a-ssh"), {"acct-a"}), "a-agent-agy": (agy("x-ssh"), {"acct-b"})})
        for other in ("abc", "zed"):   # its `name` file is the folder `yard`'s name
            self.assertEqual(plan({other: dict(ssh="o-ssh", name="yard", logins="acct-a", wants="agy"),
                                   "yard": dict(ssh="y-ssh", logins="acct-b", wants="agy")}, ""),
                             {other: ("o-ssh", {"acct-a"}), "yard": ("y-ssh", {"acct-b"}),
                              f"{other}-agy": (agy("o-ssh"), {"acct-a"}),
                              "yard-agent-agy": (agy("y-ssh"), {"acct-b"})}, other)
            self.assertEqual({t[0] for t in self.tokens.discover_targets(want_host="yard")}, {"yard", "yard-agent-agy"})

    def test_this_hosts_builder_is_read_by_each_of_its_names(self):
        """This host's own builder row plans nothing on the guest its folder describes where the kernel's name is not
        the folder's, and `--host <folder>` never adds it where the folder's `name` alone reads as this host."""
        self.nodes_config({"laptop": dict(ssh="guest", logins="acct-a")},
                          **{"wharf-runs__ssh": "", "wharf-runs__features": "laptop-agy:agy",
                             "regatta__fleet-ssh": "laptop-agy:antigravity@laptop"})
        with patch.object(self.tokens, "this_host", return_value="dhcp-7"), \
                patch.object(self.tokens, "local_names", return_value=("dhcp-7", "laptop")):
            self.assertEqual([(t[0], t[1], t[3]) for t in self.tokens.discover_targets()],
                             [("dhcp-7", "local", None), ("laptop-agy", "builder-antigravity", None)])
        self.nodes_config({"farm": dict(ssh="farm-ssh", name="laptop", logins="acct-a")},
                          **{"wharf-runs__features": "", "regatta__fleet-ssh":
                             "laptop-agy:antigravity@localhost\nfarm-agy:antigravity@localhost"})
        got = {t[0]: t[3] for t in self.tokens.discover_targets()}
        # a tunnel to the node, named for it, keeps the node's fence
        self.assertEqual(got, {"laptop": None, "farm": {"acct-a"}, "laptop-agy": None, "farm-agy": {"acct-a"}})
        self.assertEqual([t[0] for t in self.tokens.discover_targets(want_host="farm")], ["farm", "farm-agy"])

    def test_a_login_named_at_another_vendors_builder_fails(self):
        """`--host <builder> --label <another vendor's login>` is a fail in every mode, never an empty pass."""
        self.rows[0]["token_secret"] = "agy-a.json"
        self.save_rows()
        self.nodes_config({"yard": dict(ssh="yard-ssh", logins="acct-antigravity-a")},
                          **{"wharf-runs__ssh": "", "wharf-runs__features": "yard-agent-gpt:codex",
                             "regatta__fleet-ssh": ""})
        for mode in (("--check",), ("--dry-run",), ()):
            r = self.cli("account-tokens", *mode, "--label", "acct-antigravity-a", "--host", "yard-agent-gpt", "--json",
                         env=dict(self.env, ACCOUNT_TOKENS_SSH="false"))
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            row, = json.loads(r.stdout)["results"]
            self.assertEqual((row["host"], row["status"]), ("yard-agent-gpt", "fail"))
            self.assertIn("antigravity login is not delivered to builder-codex", row["why"])

    def test_node_folder_builder_dry_run_delivery_and_check(self):
        """A yard node folder with an antigravity builder (listed in wharf-runs/features, run-cap or the node folder's
        wants) plans and delivers a labelled agy login into the builder's .regatta-logins/<label>/.gemini over the
        node's ssh alias and sudo, reads that home in --check, keeps the node's own user routing-only skipped, and
        leaves a refreshed native sign-in on the builder untouched."""
        tilde = lambda *parts: os.path.join("~", *parts)
        native_owner = self.base / road.facts("antigravity")["dir"]
        second_owner = self.base / ".regatta-logins" / "acct-antigravity-b" / road.facts("antigravity")["dir"]
        native_owner.mkdir(parents=True, exist_ok=True)
        second_owner.mkdir(parents=True, exist_ok=True)
        self.rows[0]["home"] = str(native_owner)
        self.rows[0]["token_secret"] = "agy-a.json"
        self.rows[1]["home"] = str(second_owner)
        self.rows[1]["token_secret"] = "agy-b.json"
        self.save_rows()

        vault = self.base / "vault"
        vault.mkdir()
        mint = time.time() - 3600
        (vault / "agy-a.json").write_text(self.signin("a" + "@example.invalid"))
        (vault / "agy-b.json").write_text(self.signin("b" + "@example.invalid"))
        for vf in (vault / "agy-a.json", vault / "agy-b.json"):
            os.utime(vf, (mint, mint))
        road.write("antigravity", native_owner, self.signin("a" + "@example.invalid"), mint)
        road.write("antigravity", second_owner, self.signin("b" + "@example.invalid"), mint)

        yard_dir = self.config / "wharf-runs/nodes/yardbox"
        plain_dir = self.config / "wharf-runs/nodes/plainbox"
        yard_dir.mkdir(parents=True)
        plain_dir.mkdir(parents=True)
        (yard_dir / "ssh").write_text("yardbox-ssh\n")
        (yard_dir / "logins").write_text("acct-antigravity-a\nacct-antigravity-b\n")
        (plain_dir / "ssh").write_text("plainbox-agent\n")
        (plain_dir / "logins").write_text("acct-claude-x\n")
        (self.config / "regatta").mkdir(exist_ok=True)
        # Split-line features (as bootstrap writes one word per line), plus a node-user fleet-ssh line.
        (self.config / "wharf-runs/features").write_text("yardbox-agent-antigravity:\nagy\n")
        (self.config / "regatta/fleet-ssh").write_text("yardbox-agent:yardbox-ssh\n")

        with patch.object(self.tokens, "ssh_config_of", return_value=("regatta", "yardbox-ssh")):
            targets = self.tokens.discover_targets()
        # named by the current row (`-agy`), whichever generation the fleet's keys list
        self.assertEqual([t[0] for t in targets], ["laptop", "plainbox", "yardbox", "yardbox-agent-agy"])
        btarget = next(t for t in targets if t[0] == "yardbox-agent-agy")
        self.assertEqual(btarget[1:], ("builder-antigravity", ("yardbox-ssh", "antigravity"),
                                       {"acct-antigravity-a", "acct-antigravity-b"}))
        for flag in ("yardbox", "yardbox-agent", "yardbox-ssh"):
            self.assertEqual([t[0] for t in self.tokens.discover_targets(want_host=flag)],
                             ["yardbox", "yardbox-agent-agy"], flag)
        for flag in ("yardbox-agent-antigravity", "yardbox-agent-agy", "YARDBOX-AGY"):   # every row spelling
            self.assertEqual([t[0] for t in self.tokens.discover_targets(want_host=flag)], ["yardbox-agent-agy"], flag)
        # a token_skip_hosts entry naming either generation of the row keeps the builder's own sign-in
        for skip in ("yardbox-agent-agy", "yardbox-agent-antigravity"):
            kept, skipped = self.tokens.token_targets(
                {"label": "acct-antigravity-b", "provider": "antigravity", "token_skip_hosts": [skip]}, [btarget])
            self.assertEqual((kept, [s["host"] for s in skipped]), ([], ["yardbox-agent-agy"]), skip)

        # run-cap and node-folder wants discover the same builder when features is absent.
        (self.config / "wharf-runs/features").unlink()
        (self.config / "wharf-runs/run-cap").write_text("yardbox-agent-antigravity: 2\n")
        with patch.object(self.tokens, "ssh_config_of", return_value=("regatta", "yardbox-ssh")):
            self.assertIn("yardbox-agent-agy", [t[0] for t in self.tokens.discover_targets()])
        # both row generations naming one node's builder (features' legacy row, run-cap's new one) are one target
        (self.config / "wharf-runs/features").write_text("yardbox-agent-antigravity:agy\n")
        (self.config / "wharf-runs/run-cap").write_text("yardbox-agent-agy:15\nyardbox-agent-antigravity:15\n")
        with patch.object(self.tokens, "ssh_config_of", return_value=("regatta", "yardbox-ssh")):
            got = [t[0] for t in self.tokens.discover_targets() if t[1] == "builder-antigravity"]
        self.assertEqual(got, ["yardbox-agent-agy"])
        # builder tenancy judges each row the fleet lists (the registry names a builder by one spelling), and any
        # one refusing holds the login: a narrowing fails closed
        with patch.object(self.tokens, "ssh_config_of", return_value=("regatta", "yardbox-ssh")):
            btarget = next(t for t in self.tokens.discover_targets() if t[1] == "builder-antigravity")
        self.assertEqual(btarget[2].rows, ("yardbox-agent-antigravity", "yardbox-agent-agy"))
        args = argparse.Namespace(host=None, label=None)
        for refused_row, held in (("yardbox-agent-antigravity", True), ("yardbox-agent-agy", True), ("other", False)):
            with patch.object(self.tokens, "builder_tenancy_refusal",
                              side_effect=lambda label, host, r=refused_row: "confined" if host == r else None):
                got_held = self.tokens.builder_held("acct-antigravity-b", btarget[0], btarget[1], args, btarget[2])
            self.assertEqual(bool(got_held), held, refused_row)
        # the legacy row listed alone: its verdict holds the login, never one on the target's own `-agy` name
        (self.config / "wharf-runs/run-cap").unlink()
        with patch.object(self.tokens, "ssh_config_of", return_value=("regatta", "yardbox-ssh")):
            btarget = next(t for t in self.tokens.discover_targets() if t[1] == "builder-antigravity")
        self.assertEqual((btarget[0], btarget[2].rows), ("yardbox-agent-agy", ("yardbox-agent-antigravity",)))
        for refused_row, held in (("yardbox-agent-antigravity", True), ("yardbox-agent-agy", False)):
            with patch.object(self.tokens, "builder_tenancy_refusal",
                              side_effect=lambda label, host, r=refused_row: "confined" if host == r else None):
                got_held = self.tokens.builder_held("acct-antigravity-b", btarget[0], btarget[1], args, btarget[2])
            self.assertEqual(bool(got_held), held, refused_row)
        # a row spelled on the node's ssh alias names the one builder: `--host` and token_skip_hosts take it
        (self.config / "wharf-runs/features").write_text("yardbox-ssh-agy:agy\n")
        with patch.object(self.tokens, "ssh_config_of", return_value=("regatta", "yardbox-ssh")):
            self.assertEqual([t[0] for t in self.tokens.discover_targets(want_host="yardbox-ssh-agy")],
                             ["yardbox-agent-agy"])
            btarget = next(t for t in self.tokens.discover_targets() if t[1] == "builder-antigravity")
        self.assertEqual(btarget[2].rows, ("yardbox-ssh-agy",))
        kept, skipped = self.tokens.token_targets(
            {"label": "acct-antigravity-b", "provider": "antigravity", "token_skip_hosts": ["yardbox-ssh-agy"]},
            [btarget])
        self.assertEqual((kept, [s["host"] for s in skipped]), ([], ["yardbox-agent-agy"]))
        (self.config / "wharf-runs/run-cap").write_text("yardbox-agent-agy:15\n")
        (self.config / "wharf-runs/features").unlink()
        (self.config / "wharf-runs/run-cap").unlink()
        # a folder word names no row, so the builder takes the core's new suffix (`-agy`, main's short rows)
        (yard_dir / "wants").write_text("agy\ngh\n")
        with patch.object(self.tokens, "ssh_config_of", return_value=("regatta", "yardbox-ssh")):
            self.assertIn("yardbox-agent-agy", [t[0] for t in self.tokens.discover_targets()])
        (yard_dir / "wants").unlink()
        (self.config / "wharf-runs/features").write_text("yardbox-agent-antigravity:\nagy\n")

        node_home = self.base / "node-user"
        builder_home = self.base / "builder-user"
        stub_bin = self.base / "stub-bin"
        for d, mode in ((node_home, 0o750), (builder_home, 0o700), (stub_bin, 0o700)):
            d.mkdir()
            os.chmod(d, mode)
        (node_home / "config/wharf-runs/node").mkdir(parents=True)
        (node_home / "config/wharf-runs/node/logins").write_text("acct-antigravity-a\nacct-antigravity-b\n")

        sudo_log = self.base / "sudo-calls.jsonl"
        sudo_stub = stub_bin / "sudo"
        sudo_stub.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys
assert os.getcwd() == "/", f"expected cwd /, got {os.getcwd()}"
assert sys.argv[1:5] == ["-n", "-u", "antigravity", "-H"], sys.argv
log_p = pathlib.Path(os.environ["SUDO_LOG"])
with log_p.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps({"cwd": os.getcwd(), "sudo": sys.argv[1:5], "cmd": sys.argv[5]}) + "\\n")
env = dict(os.environ, HOME=os.environ["BUILDER_HOME"])
os.execvpe(sys.argv[5], sys.argv[5:], env)
''')
        sudo_stub.chmod(0o700)

        ssh_stub = self.base / "ssh-node-stub"
        ssh_stub.write_text('''#!/bin/sh
set -eu
[ "$1" = "yardbox-ssh" ] || { echo "unexpected ssh alias: $1" >&2; exit 9; }
shift
export HOME="$NODE_HOME" REGATTA_CONFIG="$NODE_HOME/config" GEMINI_CLI_HOME="$NODE_HOME/leaked-gemini"
export PATH="$STUB_BIN:$PATH"
cd "$NODE_HOME"
exec sh -c "$*"
''')
        ssh_stub.chmod(0o700)

        env = dict(self.env, SECRETS_DIR=str(vault), ACCOUNT_TOKENS_SSH=str(ssh_stub),
                   ACCOUNT_TOKENS_SSH_G="false", NODE_HOME=str(node_home),
                   BUILDER_HOME=str(builder_home), STUB_BIN=str(stub_bin), SUDO_LOG=str(sudo_log))

        want_b_home = tilde(".regatta-logins", "acct-antigravity-b", ".gemini")
        want_b_file = tilde(".regatta-logins", "acct-antigravity-b", ".gemini",
                            "antigravity-cli", "antigravity-oauth-token")

        # 1. --dry-run plans delivery through ssh + sudo into .regatta-logins/<label>/.gemini and writes nothing.
        r = self.cli("account-tokens", "--dry-run", "--label", "acct-antigravity-b", "--json", env=env)
        doc = json.loads(r.stdout)
        by_host = {it["host"]: it for it in doc["results"]}
        if by_host.get("yardbox-agent-agy", {}).get("why", "").startswith("agy keychain"):
            self.skipTest("this host's keychain answers for the builder stand-in")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("fake", r.stdout + r.stderr)
        self.assertEqual(by_host["yardbox"]["status"], "skipped")
        self.assertIn("routing only", by_host["yardbox"]["why"])
        self.assertEqual(by_host["yardbox-agent-agy"]["status"], "would-deliver")
        self.assertEqual(by_host["yardbox-agent-agy"]["home"], want_b_home)
        self.assertIn("via ssh yardbox-ssh (sudo -u antigravity)", by_host["yardbox-agent-agy"]["why"])
        self.assertIn(want_b_file, by_host["yardbox-agent-agy"]["why"])
        self.assertFalse((builder_home / ".regatta-logins").exists())
        self.assertFalse((node_home / ".regatta-logins").exists())
        self.assertTrue(sudo_log.is_file())
        self.assertNotIn("fake", sudo_log.read_text())

        # 2. --check before delivery reads that same builder home as owed (missing), node user skipped.
        r = self.cli("account-tokens", "--check", "--label", "acct-antigravity-b", "--json", env=env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        by_host = {it["host"]: it for it in json.loads(r.stdout)["results"]}
        self.assertEqual(by_host["yardbox"]["status"], "skipped")
        self.assertEqual(by_host["yardbox-agent-agy"]["status"], "owed")
        self.assertEqual(by_host["yardbox-agent-agy"]["home"], want_b_home)
        self.assertIn("missing", by_host["yardbox-agent-agy"]["why"])

        # 3. Delivery writes 0600 into the builder's .regatta-logins/<label>/.gemini, leaving the node user untouched.
        r = self.cli("account-tokens", "--label", "acct-antigravity-b", "--json", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("fake", r.stdout + r.stderr + sudo_log.read_text())
        by_host = {it["host"]: it for it in json.loads(r.stdout)["results"]}
        self.assertEqual(by_host["yardbox"]["status"], "skipped")
        self.assertEqual(by_host["yardbox-agent-agy"]["status"], "delivered")
        self.assertEqual(by_host["yardbox-agent-agy"]["home"], want_b_home)
        delivered = road.signin_path("antigravity", builder_home / ".regatta-logins/acct-antigravity-b/.gemini")
        self.assertTrue(delivered.is_file())
        self.assertEqual(delivered.stat().st_mode & 0o777, 0o600)
        for anc in (delivered.parent, delivered.parent.parent, delivered.parent.parent.parent,
                    delivered.parent.parent.parent.parent):
            self.assertEqual(anc.stat().st_mode & 0o777, 0o700, anc)
        self.assertFalse((node_home / ".regatta-logins").exists())
        self.assertFalse((node_home / ".gemini").exists())

        # 4. --check after delivery reads ok (fleet-wide and with --host yardbox).
        for extra in ((), ("--host", "yardbox")):
            r = self.cli("account-tokens", "--check", "--label", "acct-antigravity-b", "--json", *extra, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            by_host = {it["host"]: it for it in json.loads(r.stdout)["results"]}
            self.assertEqual(by_host["yardbox"]["status"], "skipped")
            self.assertEqual(by_host["yardbox-agent-agy"]["status"], "ok")
            self.assertEqual(by_host["yardbox-agent-agy"]["home"], want_b_home)

        # 5. The builder's refreshed native sign-in (owner's native home) stays untouched.
        builder_native = builder_home / road.facts("antigravity")["dir"]
        road.write("antigravity", builder_native, self.signin("a" + "@example.invalid"), mint)
        native_file = road.signin_path("antigravity", builder_native)
        native_file.write_text(json.dumps(dict(auth_method="oauth", id_token_email="a" + "@example.invalid",
                                               token="newer")))
        os.utime(native_file, (mint + 60, mint + 60))
        r = self.cli("account-tokens", "--label", "acct-antigravity-a", "--host", "yardbox", "--json", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        by_host = {it["host"]: it for it in json.loads(r.stdout)["results"]}
        self.assertEqual(by_host["yardbox"]["status"], "skipped")
        self.assertEqual(by_host["yardbox-agent-agy"]["status"], "ok")
        self.assertEqual(by_host["yardbox-agent-agy"]["home"], tilde(".gemini"))
        self.assertIn("newer", native_file.read_text())

        # 6. A label absent from the node's logins fence is skipped before ssh/sudo runs.
        (yard_dir / "logins").write_text("acct-antigravity-a\n")
        before_calls = len(sudo_log.read_text().splitlines())
        r = self.cli("account-tokens", "--dry-run", "--label", "acct-antigravity-b", "--json", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        by_host = {it["host"]: it for it in json.loads(r.stdout)["results"]}
        self.assertEqual(by_host["yardbox-agent-agy"]["status"], "skipped")
        self.assertIn("its node's logins fence", by_host["yardbox-agent-agy"]["why"])
        self.assertEqual(len(sudo_log.read_text().splitlines()), before_calls)

if __name__ == "__main__":
    unittest.main()
