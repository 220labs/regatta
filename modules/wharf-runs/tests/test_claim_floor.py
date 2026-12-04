#!/usr/bin/env python3
"""The claim floor (`wharf-runs/claim-floor`, claim-floor 2026-11-14): the lowest priority a host claims, pinned entries
passing, an unreadable floor refusing every unpinned entry. Run by test_queue.sh. No launchd, ps, network or the
caller's live config: a scratch config dir and HOME per case. Every name is synthetic."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

HOST = "laptop"


class ClaimFloor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name, DISPATCH_HOST=HOST)
        loader = importlib.machinery.SourceFileLoader("claim_floor_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)

    @classmethod
    def tearDownClass(cls):
        cls.top.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.config = Path(self.scratch.name) / "config"
        self.config.mkdir()
        (self.config / "home").write_text(str(self.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=self.scratch.name, DISPATCH_HOST=HOST)
        self.q.common.CONFIG = self.config
        self.base = self.config / self.q.CLAIM_FLOOR_KEY
        self.live = self.config / "live" / self.q.CLAIM_FLOOR_KEY
        self.base.parent.mkdir(parents=True)
        self.live.parent.mkdir(parents=True)
        del self.q._CLAIM_FLOOR_WARNED[:]

    def entry(self, **extra):
        # an entry this host could claim but for the floor: queued, a claude/* branch, a clone here
        clone = Path(self.scratch.name) / "tide"
        (clone / ".git").mkdir(parents=True, exist_ok=True)
        e = dict(state="queued", priority="normal", branch="claude/laptop/2026-11-14-tide", repo=str(clone))
        e.update(extra)
        return e

    def claimable(self, **extra):
        return self.q.claimable(self.entry(**extra), self.q.host_name())

    def cli(self, host=HOST):
        env = dict(os.environ, REGATTA_CONFIG=str(self.config), DISPATCH_HOST=host)
        return subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), "claim-floor"],
                              env=env, capture_output=True, text=True)

    def test_absent_floor_claims_everything(self):
        self.assertEqual(self.q.claim_floor_read(), ("low", None))
        for p in ("low", "normal", "high", "force"):
            self.assertIsNone(self.claimable(priority=p), p)

    def test_account_preference_is_no_login_constraint(self):
        q = self.q
        args = ["--account", "acct-x", "--login-prefer", "--note", "keep me"]
        self.assertTrue(q.login_preferred({"args": args}))
        self.assertFalse(q.login_preferred({"args": args + ["--login-pin"]}))
        self.assertFalse(q.login_preferred({"args": ["--note", "--login-prefer", "--account", "acct-x"]}))
        self.assertEqual(q.login_pin_args(args), args, "a preferred login gains no compatibility pin")
        self.assertEqual(q.unprefer_login(args), ["--note", "keep me"])
        self.assertIn("--login-pin", q.login_pin_args(["--account", "acct-x"]), "older explicit binds still hold")
        with patch.object(q, "login_here", return_value="not set up on this host"):
            self.assertIsNone(self.claimable(args=args, account="acct-x"), "another login here may run the preference")
            self.assertIn("not set up", self.claimable(args=["--account", "acct-x", "--login-pin"], account="acct-x"))

    def test_stopped_account_preference_clears_both_fields(self):
        q = self.q
        args = ["--account", "acct-x", "--login-prefer", "--account-why", "a probe of its plan", "--priority", "high"]
        entry = dict(id="pref", state="running", session="s1", running_on=HOST, account="acct-x",
                     account_why="a probe of its plan", args=args, priority="high", env={})
        entries = {"pref": entry}
        changed, why = q.apply_op(entries, dict(op="requeue", key="pref", host=HOST, at=10,
                                               args=q.unprefer_login(args), drop_account=True, keep_priority=True,
                                               cond={"id": "pref", "session": "s1"}))
        self.assertTrue(changed, why)
        self.assertEqual(entry["state"], "queued")
        self.assertEqual(entry["account"], "")
        # the reason goes with the login: a refire holding --account-why alone is refused ("goes with --account")
        self.assertEqual(entry["account_why"], "")
        self.assertEqual(entry["args"], ["--priority", "high"])

    def test_force_floor_takes_force_and_pins_only(self):
        self.base.write_text("%s:force\n" % HOST)
        why = self.claimable(priority="high")
        self.assertEqual(why, "wharf-runs/claim-floor is force here: this host claims only force entries, or one "
                              "pinned to it (this one is high)")
        self.assertIsNotNone(self.claimable(priority="normal"))
        self.assertIsNotNone(self.claimable())   # no priority reads as normal
        self.assertIsNone(self.claimable(priority="force"))
        self.assertIsNone(self.claimable(priority="normal", host=HOST))   # a pin to this host passes
        self.assertIsNone(self.claimable(priority="low", host=HOST.upper()))   # pins compare lower-case
        # a preference is no pin
        self.assertIsNotNone(self.claimable(priority="normal", prefer=HOST))

    def test_high_floor_and_another_hosts_line(self):
        self.base.write_text("%s:high\nother-host:force\n" % HOST)
        self.assertIsNone(self.claimable(priority="high"))
        self.assertIn("claims only high or force entries", self.claimable(priority="normal"))
        # the floor is this host's own: a peer's verdict never reads it
        self.assertIsNone(self.q.claimable(self.entry(priority="normal"), "some-peer"))
        self.assertEqual(self.cli("other-host").stdout.strip(), "force")
        self.assertEqual(self.cli("third-host").stdout.strip(), "low")

    def test_star_line_and_the_live_layer(self):
        self.base.write_text("*:force\n")
        self.assertEqual(self.q.claim_floor_read()[0], "force")
        self.live.write_text("%s:low\n" % HOST)   # the owner's live write for this host stands over the config's `*:`
        self.assertEqual(self.q.claim_floor_read()[0], "low")
        self.live.write_text("%s:force\n" % HOST)
        self.base.write_text("%s:low\n" % HOST)
        self.assertEqual(self.q.claim_floor_read()[0], "force")

    def test_unreadable_floor_refuses_every_unpinned_entry(self):
        shapes = {
            # malformed: the file reads and holds no floor (its refusal lets the S12 prefer release run)
            "bad value": lambda: self.base.write_text("%s:forced\n" % HOST),
            "star bad value": lambda: self.base.write_text("*:sometimes\n"),
            "no host": lambda: self.base.write_text("force\n"),
            "two on a line": lambda: self.base.write_text("other-host:low,%s:force\n" % HOST),
            "empty": lambda: self.base.write_text(""),
            "note only": lambda: self.base.write_text("# nothing\n"),
            # unreadable: the claim loop's torn-read words
            "bytes": lambda: self.base.write_bytes(b"\xff\n"),
            "dangling link": lambda: self.base.symlink_to(Path(self.scratch.name) / "missing"),
            # an unreadable live layer must not fall back to the config's wider line (the narrowing trap)
            "live bytes": lambda: (self.base.write_text("%s:low\n" % HOST), self.live.write_bytes(b"\xff\n")),
        }
        for name, make in shapes.items():
            with self.subTest(shape=name):
                for f in (self.base, self.live):
                    if f.is_symlink() or f.exists():
                        f.unlink()
                del self.q._CLAIM_FLOOR_WARNED[:]
                make()
                floor, why = self.q.claim_floor_read()
                unread = name in ("bytes", "dangling link", "live bytes")
                self.assertEqual(floor, self.q.CLAIM_FLOOR_UNREAD if unread else self.q.CLAIM_FLOOR_MALFORMED)
                self.assertTrue(why)
                for p in ("low", "normal", "high", "force"):
                    self.assertIn("does not read here" if unread else "is malformed here", self.claimable(priority=p) or "")
                self.assertIsNone(self.claimable(priority="normal", host=HOST))   # pinned still passes
                r = self.cli()
                self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)   # limit's trial read refuses it

    def test_listing_says_not_here(self):
        self.base.write_text("%s:force\n" % HOST)
        e = self.entry(priority="normal")
        # the listing's "not here" reason is claimable's; no start-floor hold is named over it
        self.assertIn("wharf-runs/claim-floor is force here", self.q.claimable(e, self.q.host_name()))
        self.assertIsNone(self.q.listed_hold(e))

    def queue(self):
        """(cli, repo): the dispatch-queue CLI on a scratch queue home (the fleet store), this host's context."""
        home = Path(self.scratch.name)
        repo, queue = home / "floorrepo", home / "queue.git"
        for args in (("init", repo), ("init", "--bare", queue)):
            subprocess.run(["git", *map(str, args)], check=True, capture_output=True)
        (self.config / "wharf-runs/queue-repo").write_text(str(queue) + "\n")
        (self.config / "wharf-runs/hosts-sample").write_text("off\n")
        (self.config / "lighthouse").mkdir(exist_ok=True)   # no real detached checkout pass from the sweep
        (self.config / "lighthouse/ff-sweep").write_text("off\n")
        lc = home / "queue-launchctl"
        lc.write_text("#!/bin/sh\nexit 0\n")
        lc.chmod(0o755)
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("CLAUDE", "DISPATCH", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER"))}
        env.update(REGATTA_CONFIG=str(self.config), HOME=str(home), DISPATCH_HOST=HOST, HEADROOM_SAMPLE="60 0 0")
        context = ["--host", HOST, "--cap", "6", "--launchctl", str(lc),
                   "--prefix", "org.example.claude", "--jobbin", str(self.bin / "dispatch")]

        def cli(*args, **extra):
            r = subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), *args, *context],
                               env=dict(env, **extra), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return r.stdout
        return cli, repo

    def rows(self, cli):
        return {e["topic"]: e for e in json.loads(cli("list", "--json"))["entries"]}

    def test_a_claim_pass_at_floor_force(self):
        # the claim itself: a high entry stays queued, a force one and a normal one pinned here are claimed, and the
        # listing names the floor as the high one's "not here"
        cli, repo = self.queue()
        self.base.write_text("%s:force\n" % HOST)
        for topic, flags in (("high", ["--priority", "high"]), ("force", ["--priority", "force"]),
                             ("pinned", ["--pin", HOST])):
            extra = {}
            if topic == "force":
                # the owner's force mark for this case's session (test_priority.sh's fenq): a force put is the owner's word
                mark = Path(self.scratch.name) / "Library/Caches/run-seed/force"
                mark.mkdir(parents=True, exist_ok=True)
                (mark / "s-floor").write_text("")
                extra = {"CLAUDE_CODE_SESSION_ID": "s-floor"}
            cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-" + topic, *flags, **extra)
        cli("claim")
        rows = self.rows(cli)
        self.assertEqual([rows[k]["state"] for k in ("high", "force", "pinned")], ["queued", "claimed", "claimed"])
        self.assertIn("not here: wharf-runs/claim-floor is force here", cli("list"))
        self.base.write_text("%s:low\n" % HOST)   # the floor dropped: the next claim takes the high one
        cli("claim")
        self.assertEqual(self.rows(cli)["high"]["state"], "claimed")

    def test_the_sweep_cards_a_step_only_the_floored_host_may_take(self):
        # this host is the only one the config names (no ssh peers, no feature lines): below its floor, past two
        # sweeps, the unclaimed card names the floor (the build review: eligibility alone carded nothing)
        cli, repo = self.queue()
        self.base.write_text("%s:force\n" % HOST)
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-lone")
        late = str(int(time.time()) + 1500)
        out = cli("sweep", DISPATCH_QUEUE_NOW=late)
        self.assertIn("card queue-unclaimed:", out)
        self.assertIn("%s: wharf-runs/claim-floor is force here" % HOST, out)
        self.assertEqual(self.rows(cli)["lone"]["state"], "queued")
        self.base.write_text("%s:low\n" % HOST)   # lifted: the word is cleared and the next pass claims it
        cli("sweep", DISPATCH_QUEUE_NOW=late)
        self.assertEqual(self.rows(cli)["lone"]["state"], "claimed")

    def test_a_malformed_floor_lets_a_preferring_entry_go(self):
        # S12: an entry that prefers this host is released to its peers at once (prefer_off) when the floor refuses it,
        # a malformed floor included; only a torn read ("does not read") keeps the preference
        cli, repo = self.queue()
        self.base.write_text("%s:forced\n" % HOST)
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-pref", "--prefer", HOST)
        cli("claim")
        row = self.rows(cli)["pref"]
        self.assertEqual(row["state"], "queued")
        self.assertTrue(row.get("prefer_off"))
        self.assertIn("is malformed here", row.get("prefer_why") or "")

    def test_limit_set_and_refusal(self):
        regatta = self.root / "modules/regatta/bin/regatta"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX", "DISPATCH", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER"))}
        env.update(REGATTA_CONFIG=str(self.config), HOME=self.scratch.name, LIMIT_HOST=HOST)

        def limit(*args):
            return subprocess.run([str(regatta), "limit", *args, "--why", "test"], env=env, capture_output=True, text=True)
        r = limit("set", "wharf-runs/claim-floor", "force", "--on", HOST)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.live.read_text().strip(), "%s:force" % HOST)
        self.assertEqual(self.cli().stdout.strip(), "force")
        r = limit("set", "wharf-runs/claim-floor", "forced", "--on", HOST)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(self.live.read_text().strip(), "%s:force" % HOST)   # nothing written
        r = limit("unset", "wharf-runs/claim-floor", HOST)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.cli().stdout.strip(), "low")


if __name__ == "__main__":
    unittest.main(verbosity=2)
