"""Local eligibility, exercised by test_charter.sh inside its own HOME/config."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parents[1] / "regatta" / "tests"))
import own_config
own_config.own(T, "test_charter.sh")
sys.path.insert(0, str(B))
import charternotify as n


class NotificationProbes(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "sess-probe", "TERM_PROGRAM": "vscode",
                                          "CLAUDE_CODE_SESSION_ATTENDED": "1",
                                          "ACCOUNTS_FILE": str(T / "accounts-notify.json")})
        self.env.start()
        os.environ.pop("CLAUDE_CODE_ENTRYPOINT", None)   # the runner's own value
        self.addCleanup(self.env.stop)
        self.samples = n.surfaces.CONFIG / "state" / "helm" / "presence"
        self.samples.mkdir(parents=True, exist_ok=True)
        for p in self.samples.iterdir():
            p.unlink()
        self.accounts = Path(os.environ["ACCOUNTS_FILE"])
        self.rows = [{"label": "acct-a", "home": str(T / "acct-a"), "primary": True},
                     {"label": "acct-b", "home": str(T / "acct-b")}]
        self.write_rows()
        os.environ["CLAUDE_CONFIG_DIR"] = str(T / "acct-a")

    def write_rows(self):
        self.accounts.write_text(json.dumps({"accounts": self.rows}))

    def sample(self, **kw):
        self.samples.joinpath("window.json").write_text(json.dumps(dict(t=100, focused=True, active=True, **kw)))

    def test_presence_needs_fresh_focused_active_booleans(self):
        self.assertFalse(n.presence(100)[0])
        for d in ({"t": 100, "focused": True, "active": True},
                  {"t": 55, "focused": True, "active": True}):
            self.samples.joinpath("window.json").write_text(json.dumps(d))
            self.assertTrue(n.presence(100)[0])
        for field, value in (("t", 54), ("t", 101), ("t", True), ("t", "100"), ("t", float("nan")),
                             ("t", float("inf")), ("t", 10**400), ("focused", False), ("active", False),
                             ("focused", "true"), ("active", 1)):
            d = dict(t=100, focused=True, active=True)
            d[field] = value
            self.samples.joinpath("window.json").write_text(json.dumps(d))
            self.assertFalse(n.presence(100)[0], (field, value))

    def test_unreadable_samples_and_multiple_windows(self):
        for text in ("{", "[]", "null", '{"t":100}'):
            self.samples.joinpath("window.json").write_text(text)
            self.assertFalse(n.presence(100)[0])
        self.sample()
        self.samples.joinpath("torn.json").write_text("{")
        self.samples.joinpath("closed.json").mkdir()
        self.addCleanup(self.samples.joinpath("closed.json").rmdir)
        self.assertTrue(n.presence(100)[0], "another window's failed sample is no denial of this window")

    def test_primary_is_a_unique_explicit_claude_row(self):
        self.assertTrue(n.primary()[0])
        os.environ["CLAUDE_CONFIG_DIR"] = str(T / "acct-b")
        self.assertFalse(n.primary()[0])
        os.environ["CLAUDE_CONFIG_DIR"] = str(T / "acct-a")
        for rows in ([], self.rows * 2, [dict(self.rows[0], primary="true")],
                     [dict(self.rows[0], provider="codex")], [dict(self.rows[0], home=None)],
                     [self.rows[0], dict(self.rows[1], home=self.rows[0]["home"])], [None]):
            self.accounts.write_text(json.dumps({"accounts": rows}))
            self.assertFalse(n.primary()[0], rows)
        for text in ("{", "[]", "null", "{}", '{"accounts":{}}'):
            self.accounts.write_text(text)
            self.assertFalse(n.primary()[0])
        self.accounts.unlink()
        self.assertFalse(n.primary()[0])

    def test_primary_resolves_links_and_default_config_dir(self):
        target = T / "acct-a"
        target.mkdir(exist_ok=True)
        link = T / "acct-link"
        if not link.exists():
            link.symlink_to(target)
        os.environ["CLAUDE_CONFIG_DIR"] = str(link)
        self.assertTrue(n.primary()[0])
        os.environ.pop("CLAUDE_CONFIG_DIR")
        self.rows[0]["home"] = str(Path.home() / ".claude")
        self.write_rows()
        self.assertTrue(n.primary()[0])

    def test_deep_json_holds_only_the_affected_eligibility(self):
        # deep enough that every supported interpreter's decoder gives up (3.12+ parses far past the recursion limit)
        nested = "[" * 1000000 + "0" + "]" * 1000000
        with self.assertRaises(RecursionError):
            json.loads(nested)
        self.samples.joinpath("torn.json").write_text(nested)
        self.assertFalse(n.presence(100)[0])
        self.sample()
        self.assertTrue(n.presence(100)[0], "a malformed window must not hide a valid one")
        self.accounts.write_text(nested)
        with patch.object(n, "presence", return_value=(True, "present")):
            rows = n.probe()
        self.assertTrue(rows["vscode-question"]["eligible"])
        self.assertFalse(rows["claude-app"]["eligible"])

    def test_missing_core_and_looped_account_path_establish_no_primary(self):
        with patch.object(n.charterlib.helmlib, "_common", side_effect=ImportError("no core")):
            self.assertFalse(n.primary()[0])
        loop = T / "account-loop"
        loop.symlink_to(loop.name)
        self.addCleanup(loop.unlink)
        self.rows[0]["home"] = str(loop)
        self.write_rows()
        self.assertFalse(n.primary()[0])
        # another row's looped home matches nothing and does not hold the primary
        self.rows[0]["home"], self.rows[1]["home"] = str(T / "acct-a"), str(loop)
        self.write_rows()
        self.assertTrue(n.primary()[0])

    def test_all_unattended_markers_and_no_session_hold_both_channels(self):
        with patch.object(n, "presence", return_value=(True, "present")):
            self.assertTrue(all(r["eligible"] for r in n.probe().values()))
            for mark in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
                         "AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_LABEL", "DISPATCH_DEPTH", "DISPATCH_SHIP"):
                with patch.dict(os.environ, {mark: "1"}):
                    self.assertFalse(any(r["eligible"] for r in n.probe().values()), mark)
            for att, why in (("0", "non-interactive"), ("", "not established"), ("yes", "not established")):
                with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": att}):
                    for r in n.probe().values():
                        self.assertFalse(r["eligible"], att)
                        self.assertIn(why, r["why"])
            with patch.dict(os.environ):
                del os.environ["CLAUDE_CODE_SESSION_ATTENDED"]   # absent: no proof that anyone is there
                self.assertFalse(any(r["eligible"] for r in n.probe().values()))
            os.environ.pop("CLAUDE_CODE_SESSION_ID")
            self.assertFalse(any(r["eligible"] for r in n.probe().values()))

    def test_eligibility_is_not_a_tool_call_or_delivery(self):
        with patch.object(n, "presence", return_value=(True, "present")):
            rows = n.probe()
            self.assertEqual({r["road"] for r in rows.values()}, {"none"})
            os.environ["TERM_PROGRAM"] = "other"
            self.assertFalse(n.probe()["vscode-question"]["eligible"])
            self.assertTrue(n.probe()["claude-app"]["eligible"])
            del os.environ["TERM_PROGRAM"]   # VS Code's side panel: no TERM_PROGRAM, its own entrypoint
            for ep, ok in (("claude-vscode", True), ("cli", False)):
                with patch.dict(os.environ, {"CLAUDE_CODE_ENTRYPOINT": ep}):
                    self.assertEqual(n.probe()["vscode-question"]["eligible"], ok, ep)
            # another terminal's session that inherited the entrypoint, or a panel in a VS Code that terminal started
            with patch.dict(os.environ, {"CLAUDE_CODE_ENTRYPOINT": "claude-vscode", "TERM_PROGRAM": "Apple_Terminal"}):
                row = n.probe()["vscode-question"]
                self.assertFalse(row["eligible"])
                self.assertIn("VS Code not established", row["why"])
        hm = str(B.parent / "libexec" / "helm")
        out = subprocess.run([hm, "charter", "--notify-probe", "--json"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(set(json.loads(out.stdout)), {"vscode-question", "claude-app"})
        for args in (("p1",), ("--scope", "s"), ("--join", "p1"), ("--by", "another-session")):
            out = subprocess.run([hm, "charter", "--notify-probe", *args], capture_output=True, text=True)
            self.assertEqual(out.returncode, 2, (args, out.stdout, out.stderr))


unittest.main(argv=[sys.argv[0]])
