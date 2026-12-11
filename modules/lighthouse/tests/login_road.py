"""Multiple vendor rows, shared delivery and empty-keyring rules, without a real login."""
import importlib.machinery
import importlib.util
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
                    if not k.startswith(("CLAUDE", "REGATTA", "ACCOUNT", "CODEX", "GEMINI", "DISPATCH", "SECRETS"))}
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

    def save_rows(self):
        Path(self.env["ACCOUNTS_FILE"]).write_text(json.dumps(dict(accounts=self.rows)))

    def cli(self, tool, *args, env=None):
        return subprocess.run([sys.executable, str(ROOT / "modules/lighthouse/bin" / tool), *args],
                              env=env or self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)

    def signin(self, email=None):
        email = email or "a" + "@example.invalid"
        return json.dumps(dict(auth_method="oauth", id_token_email=email, token="fake"))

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
        native = self.base / ".gemini"
        self.assertEqual(road.environment("antigravity", native, {"HOME": str(self.base)}, "darwin")["HOME"],
                         str(self.base))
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
        (config / "regatta/fleet-ssh").write_text("nodebox-agy:antigravity@nodebox-agent2\n"
                                                 "laptop-antigravity:antigravity@localhost\n"
                                                 "buildbox-antigravity:antigravity@buildbox-owner\n")
        fences = {x[0]: x[3] for x in self.tokens.discover_targets()}
        self.assertEqual(fences["nodebox-agy"], frozenset())
        self.assertIsNone(fences["laptop-antigravity"])
        self.assertIsNone(fences["buildbox-antigravity"])
        stray = [x for x in self.tokens.discover_targets() if x[0] == "nodebox-agy"]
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
        (config / "regatta/fleet-ssh").write_text("nodebox-agy:antigravity@nodebox-agent2\n"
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
        """builder-host's own rule (its _open_repos): no tenants written passes; a login in no tenant is the owner's;
        another tenant's login never reaches a builder; an owner-tenant login confined passes only where its
        confinement holds one of the builder's open repos, #350's first form confining to nothing; a tenancy that does
        not read, no vault key or two owners refuse (the landing reviews, 2026-12-08)."""
        reader = SimpleNamespace(CLOSED="(tenancy unread)", tenants_file=lambda: True,
                                 tenant_entry=lambda r: r.strip("/") if isinstance(r, str) else None,
                                 tenant_confined=lambda t: t.get("confined") or {},
                                 first_form=lambda t: t.get("confine") or {},
                                 tenant_members=lambda t: list(t.get("logins") or []) + list(t.get("confined") or {}))
        tenants = {"emp": {"repos": ["open-*"], "logins": ["acct-emp"]},
                   "own": {"repos": ["vault-v", "open-a", "secret-b"], "logins": ["acct-own", "acct-old"],
                           "confined": {"acct-route": ["secret-b"], "acct-ok": ["open-*"]}, "confine": {"acct-old": ["open-a"]}},
                   "str": {"repos": "open-*", "logins": ["acct-str"]}}
        seen_hosts = []
        core = SimpleNamespace(read_registry=lambda: ({}, False),
                               open_scope_repos=lambda reg, host: seen_hosts.append(host) or ["open-a", "tool-x"])
        reader.read_tenants_file = lambda quiet=False: tenants
        judge = self.tokens.builder_tenancy_refusal
        vault = ["vault-v"]
        with patch.object(self.tokens, "account_reader", return_value=reader), patch.dict(sys.modules, common=core), \
                patch.object(self.tokens, "config_lines", side_effect=lambda rel: vault if rel == "lighthouse/vault" else []):
            for label, want in (("acct-free", None), ("acct-own", None), ("acct-ok", None),
                                ("acct-emp", "other than the vault's owner"), ("acct-str", "other than the vault's owner"),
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
        judge.cache_clear()
        # the real reader with no tenants file at all: nothing written, nothing filtered (builder-host's tenants())
        judge.cache_clear()
        real = self.tokens.account_reader()
        self.assertFalse(real.tenants_file())
        self.assertIsNone(judge("acct-any", "box-antigravity"))
        judge.cache_clear()

if __name__ == "__main__":
    unittest.main()
