#!/usr/bin/env python3
"""Drive reads through account pick: blocked open/read, copies, and closed tenancy; no live state."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


class DriveReads(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        root = Path(__file__).resolve().parents[3]
        self.account = root / "modules/lighthouse/bin/account"
        self.config = self.scratch / "config"
        self.keys = self.config / "lighthouse"
        self.keys.mkdir(parents=True)
        (self.config / "regatta").mkdir()
        (self.config / "regatta/projects").write_text(str(self.scratch))
        (self.config / "home").write_text(str(root))
        self.drive = self.scratch / "drive"
        self.drive.mkdir()
        self.login = self.scratch / "acct-a"
        self.login.mkdir()
        (self.login / ".claude.json").write_text(json.dumps(dict(oauthAccount=dict(accountUuid="u-drive"))))
        (self.login / ".credentials.json").write_text(json.dumps(dict(claudeAiOauth=dict(accessToken="t"))))
        (self.login / "usage-probe.json").write_text(json.dumps(dict(at=time.time(), limits=dict(
            seven_day=10, five_hour=0, locked=[], seven_day_resets=time.time() + 6 * 86400))))
        self.registry = self.scratch / "accounts.json"
        self.registry.write_text(json.dumps(dict(accounts=[dict(label="acct-a", provider="claude",
            primary=True, home=str(self.login), rules=dict(week_max=80))])))
        self.logins = dict(logins={"acct-a": dict(account_uuid="u-drive")})
        (self.keys / "logins.json").write_text(json.dumps(self.logins))
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(
            ("CLAUDE", "DISPATCH", "REGATTA", "ACCOUNT", "TENANTS", "CODEX", "GEMINI"))}
        self.env.update(HOME=str(self.scratch), REGATTA_CONFIG=str(self.config),
                        REGATTA_DRIVE_ROOTS=str(self.drive), REGATTA_CLAUDE_HOST="1",
                        TENANTS_FILE=str(self.keys / "tenants.json"), ACCOUNT_BUDGETS=str(self.keys / "budgets.json"),
                        ACCOUNTS_FILE=str(self.registry), ACCOUNT_ORCA="false", ACCOUNT_SECURITY="false")

    def blocked(self, name, copy=None, during_read=False):
        target, key = self.drive / name, self.keys / name
        key.unlink(missing_ok=True)
        os.mkfifo(target)
        key.symlink_to(target)
        if copy is not None:
            (self.keys / ("." + name + ".last")).write_text(json.dumps(copy))
        if during_read:
            # An open succeeds, but read never reaches EOF: bound both operations.
            fd = os.open(target, os.O_RDWR | os.O_NONBLOCK)
            os.write(fd, b"{")
            self.addCleanup(os.close, fd)
        return key

    def pick(self, production=False, args=None):
        cmd = [sys.executable, str(self.account)]
        if not production:
            # Keep one real 20-second CLI case; shorten the same deadline for the other failure paths.
            code = '''import importlib.util, importlib.machinery, sys
loader = importlib.machinery.SourceFileLoader("drive_account", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
a = importlib.util.module_from_spec(spec)
loader.exec_module(a)
a.DRIVE_READ_SECONDS = 1
sys.exit(a.main(sys.argv[2:]))
'''
            cmd = [sys.executable, "-c", code, str(self.account)]
        start = time.monotonic()
        args = args or ["pick", "--repo", str(self.scratch / "repo"), "--cached", "--json"]
        # Loaded CI runners can take >7 s to start two Python processes, compile account/common, and run git;
        # 14 s stays below the 20 s production deadline, and 34 s stays below a second 20 s timeout.
        r = subprocess.run(cmd + args,
                           env=self.env, capture_output=True, text=True, timeout=35 if production else 15)
        elapsed = time.monotonic() - start
        self.assertLess(elapsed, 34 if production else 14)
        if production:
            self.assertGreaterEqual(elapsed, 19)
        return r

    def timed_out(self, r, key):
        self.assertEqual(len(r.stderr.splitlines()), 1, r.stderr)
        self.assertIn(str(key), r.stderr)
        self.assertIn("Drive config read timed out", r.stderr)

    def test_production_deadline_uses_logins_copy(self):
        key = self.blocked("logins.json", self.logins)
        copy = self.keys / ".logins.json.last"
        before = copy.stat().st_mtime_ns
        r = self.pick(production=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["account"], "acct-a")
        self.assertEqual(copy.stat().st_mtime_ns, before)
        self.timed_out(r, key)

    def test_blocked_logins_without_copy_refuses(self):
        key = self.blocked("logins.json")
        r = self.pick()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIsNone(json.loads(r.stdout)["account"])
        # transient like a tenants timeout, so dispatch's resets() keeps the queue entry (the landing review)
        self.assertTrue(json.loads(r.stdout)["skipped"][0][1].startswith("Drive config read timed out: "), r.stdout)
        self.assertNotIn("fix it or remove it", r.stdout)
        self.timed_out(r, key)
        r = self.pick(args=["refresh"])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("logins.json timed out; no readable .logins.json.last, nothing holds", r.stdout)
        self.assertNotIn(".logins.json.last holds as it was", r.stdout)

    def test_undecodable_drive_logins_keeps_value_error(self):
        # the reader hands a decode error back as ValueError, the road an in-process read takes (the landing review)
        key = self.keys / "logins.json"
        key.unlink()
        target = self.drive / "logins.json"
        target.write_bytes(b'{"logins": {"u-\xff": {}}}')
        key.symlink_to(target)
        code = """import importlib.util, importlib.machinery, sys
loader = importlib.machinery.SourceFileLoader("drive_account", sys.argv[1])
spec = importlib.util.spec_from_loader(loader.name, loader)
a = importlib.util.module_from_spec(spec)
loader.exec_module(a)
try:
    a.config_text(sys.argv[2])
except ValueError:
    print("value-error")
"""
        r = subprocess.run([sys.executable, "-c", code, str(self.account), str(key)],
                           env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(r.stdout.strip(), "value-error", r.stdout + r.stderr)

    def test_blocked_tenants_with_and_without_copy(self):
        key = self.blocked("tenants.json", {"owner": dict(repos=["*"], logins=["acct-a"])}, during_read=True)
        r = self.pick()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.timed_out(r, key)
        (self.keys / ".tenants.json.last").unlink()
        r = self.pick()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("tenancy does not read", r.stdout)
        self.assertTrue(json.loads(r.stdout)["skipped"][0][1].startswith("Drive config read timed out: "))
        self.timed_out(r, key)

    def test_doctor_names_a_tenants_timeout_as_no_read(self):
        # doctor's advice for a stuck link is the mount and refresh, never "correct the JSON" (the landing review)
        self.blocked("tenants.json")
        r = self.pick(args=["doctor", "--local", "--json"])
        items = [x for x in json.loads(r.stdout) if "tenants.json" in x.get("text", "")]
        self.assertTrue(items, r.stdout + r.stderr)
        for x in items:
            self.assertNotIn("does not parse", x.get("text", ""))
            self.assertNotIn("correct the JSON", x.get("fix", "") or "")
        self.assertIn("reads nothing", items[0]["text"])

    def test_blocked_budgets_keeps_cap(self):
        key = self.blocked("budgets.json", {"acct-a": dict(week_hard_max=5)})
        r = self.pick()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("budgets.json", r.stdout)
        self.timed_out(r, key)

    def test_healthy_drive_reads_refresh_and_plain_edits_apply(self):
        key = self.keys / "logins.json"
        key.unlink()
        target = self.drive / "logins.json"
        target.write_text(json.dumps(self.logins))
        key.symlink_to(target)
        r = self.pick()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads((self.keys / ".logins.json.last").read_text()), self.logins)
        key.unlink()
        key.write_text(json.dumps(dict(logins={"acct-a": dict(account_uuid="other")})))
        r = self.pick()
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("signed in as another account", r.stdout)


if __name__ == "__main__":
    unittest.main()
