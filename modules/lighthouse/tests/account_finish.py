#!/usr/bin/env python3
"""Finish picks through the real account CLI and cached provider readings; no probes or live state."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


class FinishCeiling(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.home = Path(self.scratch.name)
        self.root = Path(__file__).resolve().parents[3]
        self.account = self.root / "modules/lighthouse/bin/account"
        self.config = self.home / "config"
        (self.config / "lighthouse").mkdir(parents=True)
        (self.config / "home").write_text(str(self.root) + "\n")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH", "REGATTA", "ACCOUNT", "CODEX", "GEMINI"))}
        self.env.update(HOME=str(self.home), REGATTA_CONFIG=str(self.config),
                        ACCOUNTS_FILE=str(self.home / "accounts.json"), LIMIT_HOST="laptop")
        rows = []
        for provider in ("claude", "codex", "antigravity"):
            label = "acct-" + provider
            # an Antigravity row's home is the one an agy run here uses (account's run_home, .gemini in the home); a Claude
            # row is signed in, as the login guard reads a home (account.sh's `signed`)
            home = self.home / (".gemini" if provider == "antigravity" else label)
            home.mkdir()
            if provider == "claude":
                (home / ".claude.json").write_text(json.dumps(dict(oauthAccount=dict(
                    accountUuid="u-fin-0001"))))
                (home / ".credentials.json").write_text(json.dumps(dict(claudeAiOauth=dict(
                    accessToken="t", refreshToken="t"))))
                # a landing needs a home that holds /finish (account's finish_skill_off), or pick skips the row
                (home / "skills/finish").mkdir(parents=True)
                (home / "skills/finish/SKILL.md").write_text("fixture\n")
            rows.append(dict(label=label, provider=provider, home=str(home), rules=dict(week_max=90)))
            (home / "usage-probe.json").write_text(json.dumps(dict(at=time.time(), limits=dict(
                seven_day=95, five_hour=0, locked=[], seven_day_resets=time.time() + 86400))))
        (self.home / "accounts.json").write_text(json.dumps(dict(accounts=rows)))
        # an Antigravity row reads Orca's card (account's ORCA_SEEN under --cached), not a usage probe
        seen = self.home / "orca-seen.json"
        seen.write_text(json.dumps(dict(antigravity=dict(at=time.time(), limits=dict(
            seven_day=95, five_hour=0, locked=[], seven_day_resets=time.time() + 86400)))))
        self.env["ACCOUNT_ORCA_SEEN"] = str(seen)
        self.finish = self.config / "lighthouse/week-max-finish"

    def cli(self, *args, finish=False):
        if finish:
            # The merged launcher protocol proves a finish with a one-use receipt;
            # a build's --kind word alone never raises its ceiling.
            code = '''import subprocess, sys
sys.path.insert(0, sys.argv[1])
import common
with common.finish_pick_env() as (env, fds):
    result = subprocess.run([sys.executable, sys.argv[2], *sys.argv[3:], "--for", "finish"],
                            env=env, pass_fds=fds)
sys.exit(result.returncode)
'''
            cmd = [sys.executable, "-c", code, str(self.root / "modules/regatta/hooks"), str(self.account), *args]
        else:
            cmd = [str(self.account), *args]
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True)

    def test_provider_picks_and_named_limits(self):
        self.finish.write_text("\n".join("acct-" + p + ":100" for p in ("claude", "codex", "antigravity")))
        for provider in ("claude", "codex", "antigravity"):
            with self.subTest(provider=provider):
                self.assertEqual(self.cli("pick", "--provider", provider, "--cached", "--json").returncode, 3)
                self.assertEqual(self.cli("pick", "--provider", provider, "--kind", "finish", "--cached").returncode, 3)
                self.assertEqual(self.cli("pick", "--provider", provider, "--for", "finish", "--cached").returncode, 3)
                r = self.cli("pick", "--provider", provider, "--cached", "--json", finish=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("finish ceiling", json.loads(r.stdout)["reason"])
                r = self.cli("limits", "acct-" + provider, "--cached", "--json")
                self.assertFalse(json.loads(r.stdout)[0]["eligible"], r.stdout + r.stderr)
        # The ship's pinned-row judge must use the finish ceiling too.
        for _ in range(2):
            r = self.cli("pick", "--provider", "codex", "--ship", "test", "--json", finish=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_absent_invalid_and_provider_lock(self):
        self.assertEqual(self.cli("pick", "--provider", "codex", "--cached", finish=True).returncode, 3)
        self.finish.write_text("acct-codex:bad\n*:100\n")
        self.assertEqual(self.cli("pick", "--provider", "codex", "--cached", finish=True).returncode, 3)
        self.finish.write_text("acct-codex:100\n")
        cache = self.home / "acct-codex/usage-probe.json"
        d = json.loads(cache.read_text())
        d["limits"]["locked"] = ["seven_day"]
        cache.write_text(json.dumps(d))
        r = self.cli("pick", "--provider", "codex", "--cached", "--json", finish=True)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("locked by Codex", r.stdout)

    def test_live_limit_roundtrip(self):
        regatta = self.root / "modules/regatta/bin/regatta"
        for value in ("acct-codex:100", "acct-antigravity:99"):
            r = subprocess.run([str(regatta), "limit", "set", "lighthouse/week-max-finish", value,
                                "--on", "laptop", "--why", "test"], env=self.env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.cli("week-max", "acct-codex", "--for", "finish")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip(), "100 (lighthouse/week-max-finish acct-codex:)")
        r = subprocess.run([str(regatta), "limit", "get", "lighthouse/week-max-finish", "--on", "laptop"],
                           env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("acct-codex:100", r.stdout)

    def test_pick_keeps_the_window_soft_bar_and_words(self):
        accounts = self.home / "accounts.json"
        data = json.loads(accounts.read_text())
        data["accounts"][-1]["rules"].update(window_soft_max=20, window_hard_max=70)
        accounts.write_text(json.dumps(data))
        sampled = time.time()
        seen = Path(self.env["ACCOUNT_ORCA_SEEN"])
        seen.write_text(json.dumps(dict(antigravity=dict(at=sampled, limits=dict(
            seven_day=10, five_hour=63, locked=[], five_hour_resets=sampled + 6840)))))
        picked = self.cli("pick", "--provider", "antigravity", "--cached", "--json")
        self.assertEqual(picked.returncode, 3, picked.stdout + picked.stderr)
        self.assertIn("5h 63% ≥ 20%, over pace 62%; resets", picked.stdout)
        listed = self.cli("limits", "acct-antigravity", "--cached", "--json")
        row = json.loads(listed.stdout)[0]
        self.assertIs(row["eligible"], False)
        self.assertIs(row["window_soft"], True)
        self.assertEqual(row["window_hard"], 70)


if __name__ == "__main__":
    unittest.main()
