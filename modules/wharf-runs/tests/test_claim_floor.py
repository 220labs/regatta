#!/usr/bin/env python3
"""The claim floor (`wharf-runs/claim-floor`, claim-floor 2026-11-14): the lowest priority a host claims, pinned entries
passing, an unreadable floor refusing every unpinned entry. Run by test_queue.sh. No launchd, ps, network or the
caller's live config: a scratch config dir and HOME per case. Every name is synthetic."""
import argparse
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from sweep_directory import SweepDirectory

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
        self.scratch = SweepDirectory(watch=False)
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

    def test_inherited_login_helpers_and_claim_strip(self):
        q = self.q
        for why, marker in (("chain: preserve the inherited login", "--login-prefer"),
                            ("legacy typed login: queued before model-pin-why", "--login-pin")):
            args = ["--account", "acct-x", marker, "--account-why", why, "--note", "--account-why"]
            e = self.entry(id="inh-1", args=args, account="acct-x", account_why=why)
            self.assertTrue(q.inherited_account(e), why)
            stripped = q.strip_inherited_login(e)
            self.assertEqual(stripped, {"args": ["--note", "--account-why"], "account": "", "account_why": ""})
            with patch.object(q, "login_here", return_value="login acct-x is unavailable here"):
                self.assertIsNone(q.claimable(e, HOST), "inherited/legacy entry walks past login_here: %s" % why)
            # apply_op("claim") strips the inherited login directly on claim
            entries = {"k": dict(e)}
            changed, res = q.apply_op(entries, {"op": "claim", "key": "k", "host": HOST, "at": 100,
                                                "job": "j1", "cond": {"id": "inh-1"}})
            self.assertEqual((changed, res), (True, "claimed"))
            self.assertEqual(entries["k"]["args"], ["--note", "--account-why"])
            self.assertEqual(entries["k"]["account"], "")
            self.assertEqual(entries["k"]["account_why"], "")
        # real typed reason and --force are NOT stripped
        real = self.entry(id="real-1", args=["--account", "acct-x", "--login-pin", "--account-why", "owner pinned it"],
                          account="acct-x", account_why="owner pinned it")
        self.assertFalse(q.inherited_account(real))
        self.assertIsNone(q.strip_inherited_login(real))
        forced = self.entry(id="force-1", args=["--account", "acct-x", "--login-pin", "--force",
                                                "--account-why", "legacy typed login: queued before model-pin-why"],
                            account="acct-x", account_why="legacy typed login: queued before model-pin-why")
        self.assertFalse(q.inherited_account(forced))
        # note value quoting the legacy string is no flag
        noted = self.entry(id="note-1", args=["--note", "--account-why", "--account", "acct-x", "--login-pin",
                                              "--account-why", "real reason"],
                           account="acct-x", account_why="real reason")
        self.assertFalse(q.inherited_account(noted))

    def test_sweep_and_claim_strip_already_queued_inherited_entries(self):
        cli, repo = self.queue()
        # Hold claims with a force floor so sweep strips in place without claiming first
        self.base.write_text("%s:force\n" % HOST)
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-inh-chain",
            "--arg=--account", "--arg=acct-old", "--arg=--login-prefer",
            "--arg=--account-why", "--arg=chain: preserve the inherited login", "--arg=--note", "--arg=keep-chain")
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-inh-leg",
            "--arg=--account", "--arg=acct-old", "--arg=--login-pin",
            "--arg=--account-why", "--arg=legacy typed login: queued before model-pin-why", "--arg=--note", "--arg=keep-leg")
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-typed",
            "--arg=--account", "--arg=acct-keep", "--arg=--login-prefer",
            "--arg=--account-why", "--arg=person: explicit preference")
        cli("sweep")
        rows = self.rows(cli)
        for topic, note in (("inh-chain", "keep-chain"), ("inh-leg", "keep-leg")):
            self.assertEqual(rows[topic]["state"], "queued")
            self.assertEqual(rows[topic].get("account") or "", "", topic)
            self.assertEqual(rows[topic].get("account_why") or "", "", topic)
            self.assertEqual(rows[topic].get("args"), ["--note", note], topic)
        self.assertEqual(rows["typed"].get("account"), "acct-keep")
        self.assertEqual(rows["typed"].get("account_why"), "person: explicit preference")
        self.assertIn("--account", rows["typed"].get("args") or [])
        # Direct claim (no prior sweep) also strips both inherited args on the claimed entry
        self.base.write_text("%s:low\n" % HOST)
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-inh-claim",
            "--arg=--account", "--arg=acct-old", "--arg=--login-prefer",
            "--arg=--account-why", "--arg=chain: preserve the inherited login")
        cli("claim")
        row = self.rows(cli)["inh-claim"]
        self.assertEqual(row["state"], "claimed")
        self.assertEqual(row.get("account") or "", "")
        self.assertEqual(row.get("account_why") or "", "")
        self.assertEqual(row.get("args"), [])

    def test_sweep_strip_clears_stale_inelig_and_refusals(self):
        # Stripping an inherited/legacy login in _sweep must also clear stale peer inelig_* stamps and
        # refused_by/refused_until recorded under that login so the entry walks freely and is never parked unclaimed.
        cli, repo = self.queue()
        q = self.q
        store = q.Fleet(str(Path(self.scratch.name) / "queue.git"))
        br = "claude/laptop/2026-11-14-stale-inh"
        gcfg = ["-c", "user.name=Test", "-c", "user.email=t@t"]
        subprocess.run(["git", "-C", str(repo), *gcfg, "commit", "--allow-empty", "-qm", "init"], check=True)
        subprocess.run(["git", "-C", str(repo), "checkout", "-qb", br], check=True)
        subprocess.run(["git", "-C", str(repo), *gcfg, "commit", "--allow-empty", "-qm", "work"], check=True)
        k = q.key_of(str(repo), br)
        t0 = q.now()
        old_e = {
            "id": "stale-1", "key": k, "repo": q.repo_word(str(repo)), "branch": br, "topic": "stale-inh",
            "priority": "normal", "needs": [], "host": "", "pin_kind": "", "prefer": "", "confined": False,
            "state": "queued", "queued_at": t0 - 30000, "event_at": t0 - 30000, "put_at": t0 - 30000,
            "by": "", "from": HOST, "waiter": "", "attempts": 0, "session": "", "env": {}, "mode": "",
            "job_id": "job-stale-1", "step": 1, "step_since": 0, "history": [], "lease_n": 0,
            "nohost_since": t0 - 29000,
            "inelig_peer": t0 - 28000, "inelig_why_peer": "login acct-old is unavailable here",
            "refused_by": {HOST: t0 - 60}, "refused_until": {HOST: t0 + 3600},
            "account": "acct-old", "account_why": "legacy typed login: queued before model-pin-why",
            "args": ["--account", "acct-old", "--login-pin",
                     "--account-why", "legacy typed login: queued before model-pin-why", "--note", "free-me"],
        }
        res = store.do([{"op": "put", "key": k, "entry": old_e}], "seed stale legacy entry")
        self.assertEqual(res, ["queued"])
        # Hold claims on laptop via claim-floor=force and declare a peer host in ssh+features so unclaimed_sweep_op checks peer
        self.base.write_text("%s:force\n" % HOST)
        (self.config / "wharf-runs/ssh").write_text("peer:peer@example\n")
        (self.config / "wharf-runs/features").write_text("%s:\npeer:\n" % HOST)
        cli("sweep")
        row = self.rows(cli)["stale-inh"]
        self.assertEqual(row["state"], "queued", "stale peer inelig_* must not cause false unclaimed park")
        self.assertEqual(row.get("account") or "", "")
        self.assertEqual(row.get("account_why") or "", "")
        self.assertEqual(row.get("args"), ["--note", "free-me"])
        self.assertNotIn("inelig_peer", row)
        self.assertNotIn("inelig_why_peer", row)
        self.assertEqual(row.get("refused_by") or {}, {})
        self.assertEqual(row.get("refused_until") or {}, {})
        # Once the floor lifts, laptop claims it immediately without waiting out the old refusal cooldown
        self.base.write_text("%s:low\n" % HOST)
        cli("claim")
        self.assertEqual(self.rows(cli)["stale-inh"]["state"], "claimed")

    def test_resume_requeue_and_reput_drop_inherited_logins_only(self):
        q = self.q
        # 1. --resumed put (resume_op -> resume_shape): a copy (relayed, live) or a kept queued entry drops an
        #    inherited or legacy login and keeps what a person typed: a preference, `bound`, a --login-pin
        for label, st0, expect_res, args, acct, why, expect_acct, expect_flag in (
            ("relayed-prefer", q.RELAYED, "queued",
             ["--account", "acct-x", "--login-prefer", "--account-why", "typed pref", "--note", "hi"],
             "acct-x", "typed pref", "acct-x", "--login-prefer"),
            ("live-prefer", "running", "queued",
             ["--account", "acct-x", "--login-prefer", "--account-why", "typed pref", "--note", "hi"],
             "acct-x", "typed pref", "acct-x", "--login-prefer"),
            ("queued-prefer", "queued", "kept",
             ["--account", "acct-x", "--login-prefer", "--account-why", "typed pref", "--note", "hi"],
             "acct-x", "typed pref", "acct-x", "--login-prefer"),
            ("relayed-inherited", q.RELAYED, "queued",
             ["--account", "acct-x", "--login-pin", "--account-why", "legacy typed login: queued before model-pin-why"],
             "acct-x", "legacy typed login: queued before model-pin-why", "", None),
            ("queued-inherited", "queued", "kept",
             ["--account", "acct-x", "--login-prefer", "--account-why", "chain: preserve the inherited login"],
             "acct-x", "chain: preserve the inherited login", "", None),
            ("relayed-bound", q.RELAYED, "queued",
             ["--account", "bound", "--note", "design"], "bound", "", "bound", None),
            ("queued-bound", "queued", "kept",
             ["--account", "bound", "--note", "design"], "bound", "", "bound", None),
            ("relayed-pinned", q.RELAYED, "queued",
             ["--account", "acct-p", "--login-pin", "--account-why", "owner pin"],
             "acct-p", "owner pin", "acct-p", "--login-pin"),
        ):
            extra = {"ran_on": HOST} if st0 == q.RELAYED else ({"running_on": HOST} if st0 == "running" else {})
            cur = self.entry(id="r-" + label, state=st0, args=list(args), account=acct, account_why=why, **extra)
            entries = {"k": cur}
            op = {"op": "resume", "key": "k", "repo": cur["repo"], "branch": cur["branch"], "copy_id": "new-" + label,
                  "ceiling": "default", "cap": "high", "from": HOST, "at": 200}
            changed, res = q.resume_op(entries, op, cur)
            self.assertEqual((changed, res), (True, expect_res), label)
            got = entries["k"]
            self.assertEqual(got.get("account") or "", expect_acct, label)
            self.assertIn("--resumed", got["args"], label)
            if not expect_acct:
                self.assertEqual(got.get("account_why") or "", "", label)
                for f in ("--account", "--login-prefer", "--login-pin", "--account-why"):
                    self.assertNotIn(f, got["args"], (label, f))
            else:
                self.assertIn("--account", got["args"], label)
                if expect_flag:
                    self.assertIn(expect_flag, got["args"], label)
        # 2. A requeue with no args (the sweep's tip requeue) drops an inherited login, with the verdicts and cooldowns
        #    peers recorded under it, and keeps a typed preference (only a usage-limit stop drops that: cmd_requeue)
        for why_label, args, acct, awhy, kept in (
            ("pref-lid", ["--account", "acct-x", "--login-prefer", "--account-why", "typed pref", "--priority", "high"],
             "acct-x", "typed pref", True),
            ("inh-tip", ["--account", "acct-x", "--login-pin", "--account-why", "chain: preserve the inherited login"],
             "acct-x", "chain: preserve the inherited login", False),
        ):
            e = dict(id="rq-" + why_label, state="running", session="s1", running_on=HOST, account=acct,
                     account_why=awhy, args=list(args), priority="high", env={},
                     inelig_peer=250, inelig_why_peer="login acct-x is unavailable here",
                     refused_by={"buildbox": 250}, refused_until={"buildbox": 99999})
            entries = {"rq": e}
            changed, res = q.apply_op(entries, {"op": "requeue", "key": "rq", "host": HOST, "at": 300,
                                                "cond": {"id": e["id"], "session": "s1"}})
            self.assertEqual((changed, res), (True, "requeued"), why_label)
            if kept:
                self.assertEqual((e["account"], e["account_why"]), ("acct-x", "typed pref"), why_label)
                self.assertIn("--login-prefer", e["args"], why_label)
                continue
            self.assertEqual(e["account"], "", why_label)
            self.assertEqual(e["account_why"], "", why_label)
            for f in ("--account", "--login-prefer", "--login-pin", "--account-why"):
                self.assertNotIn(f, e["args"], (why_label, f))
            self.assertFalse([f for f in e if f.startswith("inelig_")], why_label)
            self.assertFalse(q.refusal_active(e, "buildbox", 400), why_label)
        # 2b. cmd_requeue's op (args stripped there, drop_account and drop_stale set) clears the stale state too
        e = dict(id="rq-op", state="running", session="s1", running_on=HOST, account="acct-x",
                 account_why="chain: preserve the inherited login", args=["--account", "acct-x"], env={},
                 inelig_peer=250, refused_by={"buildbox": 250}, refused_until={"buildbox": 99999})
        entries = {"rq": e}
        changed, res = q.apply_op(entries, {"op": "requeue", "key": "rq", "host": HOST, "at": 300, "args": [],
                                            "drop_account": True, "drop_stale": True,
                                            "cond": {"id": e["id"], "session": "s1"}})
        self.assertEqual((changed, res), (True, "requeued"))
        self.assertEqual((e["account"], e["args"]), ("", []))
        self.assertNotIn("inelig_peer", e)
        self.assertFalse(q.refusal_active(e, "buildbox", 400))
        # 2b'. requeue-skip-wiped / requeue-skip-cleared (2026-12-14): a by-hand requeue's skip (its lid's hour) survives
        #      the login clear in the same op, on the drop_stale arm and the no-args arm, while the peer's stale skip goes
        for label, extra in (("skip-drop-stale", {"args": [], "drop_account": True, "drop_stale": True}),
                             ("skip-no-args", {})):
            e = dict(id="rq-" + label, state="running", session="s1", running_on=HOST, account="acct-x",
                     account_why="chain: preserve the inherited login",
                     args=["--account", "acct-x", "--login-pin", "--account-why", "chain: preserve the inherited login"],
                     env={}, inelig_peer=250, refused_by={"buildbox": 250}, refused_until={"buildbox": 99999})
            entries = {"rq": e}
            changed, res = q.apply_op(entries, dict({"op": "requeue", "key": "rq", "host": HOST, "at": 300, "skip": True,
                                                     "cond": {"id": e["id"], "session": "s1"}}, **extra))
            self.assertEqual((changed, res), (True, "requeued"), label)
            self.assertEqual(e["account"], "", label)
            self.assertTrue(q.refusal_active(e, HOST, 400), label)
            self.assertFalse(q.refusal_active(e, "buildbox", 400), label)
        # 2c. a claim's strip clears what was recorded under the stripped login: a refusal at fire puts the entry back
        #     walkable on the peer that had refused it under the old login
        cur = self.entry(id="cl-stale", account="acct-old", account_why="legacy typed login: queued before model-pin-why",
                         args=["--account", "acct-old", "--login-pin", "--account-why",
                               "legacy typed login: queued before model-pin-why"],
                         inelig_peer=250, inelig_why_peer="login acct-old is unavailable here",
                         refused_by={"buildbox": 250}, refused_until={"buildbox": 99999})
        entries = {"cl": cur}
        changed, res = q.apply_op(entries, {"op": "claim", "key": "cl", "host": HOST, "at": 300,
                                            "cond": {"id": "cl-stale", "state": "queued"}})
        self.assertTrue(changed, res)
        got = entries["cl"]
        self.assertEqual((got.get("account"), got.get("args")), ("", []))
        self.assertNotIn("inelig_peer", got)
        self.assertFalse(q.refusal_active(got, "buildbox", 400))
        # 1b. a kept queued entry stripped in place also loses what was recorded under the stripped login (its peer
        #     verdicts and this host's refusal cooldown), since the sweep no longer sees it as one to strip
        for why in q.INHERITED_ACCOUNT_WHYS:
            cur = self.entry(id="r-stale", state="queued", account="acct-old", account_why=why, nohost_since=1000,
                             args=["--account", "acct-old", "--login-pin", "--account-why", why],
                             inelig_peer=1200, inelig_why_peer="login acct-old is unavailable here",
                             refused_by={HOST: 1100}, refused_until={HOST: 35000})
            entries = {"k": cur}
            op = {"op": "resume", "key": "k", "repo": cur["repo"], "branch": cur["branch"], "copy_id": "new-stale",
                  "ceiling": "default", "cap": "high", "from": HOST, "at": 2000}
            self.assertEqual(q.resume_op(entries, op, cur), (True, "kept"), why)
            got = entries["k"]
            self.assertEqual(got.get("account") or "", "", why)
            self.assertFalse([f for f in got if f.startswith("inelig_")], why)
            self.assertEqual((got.get("refused_by"), got.get("refused_until")), ({}, {}), why)
            self.assertFalse(q.refusal_active(got, HOST, 2000), why)
        # 3. reput_dead drops an inherited login, with what was recorded under it, when re-putting a dead entry
        cli, repo = self.queue()
        store = q.Fleet(str(Path(self.scratch.name) / "queue.git"))
        dead_key = q.key_of(str(repo), "claude/laptop/2026-11-14-dead")
        qid = "fleet:" + dead_key
        dead_entry = {"key": dead_key, "repo": q.repo_word(str(repo)), "branch": "claude/laptop/2026-11-14-dead",
                      "topic": "dead", "priority": "normal", "needs": [], "host": "", "pin_kind": "", "prefer": "",
                      "confined": False, "env": {}, "mode": "", "account": "acct-x",
                      "account_why": "chain: preserve the inherited login",
                      "args": ["--account", "acct-x", "--login-prefer", "--account-why",
                               "chain: preserve the inherited login", "--note", "keep"],
                      "inelig_peer": 250, "inelig_why_peer": "login acct-x is unavailable here",
                      "refused_by": {"buildbox": 250}, "refused_until": {"buildbox": q.now() + 99999}}
        dead_path = q.qdir() / q.DEAD_FILE
        dead_path.parent.mkdir(parents=True, exist_ok=True)
        dead_path.write_text(json.dumps({qid: {"at": q.now() - q.REPUT_AFTER - 60, "kind": "queue-gone",
                                               "id": "dead-1", "why": "died", "entry": dead_entry}}))
        with patch.object(q, "no_origin", return_value=True), \
                patch.object(q, "local_judge", return_value=("open", "ahead")):
            res = q.reput_dead(store, {})
        self.assertEqual(res, [(qid, "queued")])
        reput = store.entries()[dead_key]
        self.assertEqual(reput.get("account") or "", "")
        self.assertEqual(reput.get("account_why") or "", "")
        self.assertEqual(reput.get("args"), ["--note", "keep"])
        self.assertNotIn("inelig_peer", reput)
        self.assertFalse(q.refusal_active(reput, "buildbox", q.now()))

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
        env.update(REGATTA_CONFIG=str(self.config), HOME=str(home), DISPATCH_HOST=HOST, HEADROOM_SAMPLE="60 0 0",
                   BUILDERCOIN_PUBLISH="off")
        context = ["--host", HOST, "--cap", "6", "--launchctl", str(lc),
                   "--prefix", "org.example.claude", "--jobbin", str(self.bin / "dispatch")]

        def cli(*args, **extra):
            if args[0] == "sweep":
                self.scratch.watch = True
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

    def test_the_rows_word_at_floor_force(self):
        # queue-root-cause S34: with room to spare the row says `force` alone, and a normal step waits for no claim here
        cli, repo = self.queue()
        cli("switch", "off", "otherbox", "--lane", "builds")   # the hosts ref, there to read
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-step")
        self.assertEqual(json.loads(cli("takes")), {"host": HOST, "takes": {"claude": "low"}, "waits": "normal"})
        self.base.write_text("%s:force\n" % HOST)
        self.assertEqual(json.loads(cli("takes")), {"host": HOST, "takes": {"claude": "force"}})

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
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-11-14-pref", "--prefer", HOST, "--typed")   # typed: kept on the laptop (shared-queue S3)
        cli("claim")
        row = self.rows(cli)["pref"]
        self.assertEqual(row["state"], "queued")
        self.assertTrue(row.get("prefer_off"))
        self.assertIn("is malformed here", row.get("prefer_why") or "")

    HOLD_WHY = "a chain relaunch onto a ready PR is held here (lander-hold, this host's lander.json)"

    def test_the_lander_hold_pin_is_autofinish_runs_own(self):
        # the queue reads the pin by its reason's head, which autofinish-run writes: the two strings move together
        text = (self.bin / "autofinish-run").read_text()
        self.assertIn('CHAIN_HOLD_WHY = "%s"' % self.HOLD_WHY, text)
        self.assertTrue(self.HOLD_WHY.startswith(self.q.LANDER_HOLD_PIN))

    def dying_finish(self, ledger=True, **extra):
        # a finish running on buildbox, typed-pinned there by its put (autofinish-run's `--pin self --why`)
        e = dict(id="fin-1", key="tide", kind="finish", state="running", running_on="buildbox", claimed_by="buildbox",
                 claimed_at=100, session="s-dead", tip="a" * 40, branch="claude/laptop/2026-12-15-tide",
                 repo="/nonexistent/tide", by="s-put", host="buildbox", pin_kind="typed", pin_why=self.HOLD_WHY,
                 finish={"by": "chain", "origin_has_tip": True}, args=[], env={}, needs=[], priority="high")
        if ledger:
            e.update(job_id="job-tide", lease_n=1, step=1, step_since=0, history=[])
        e.update(extra)
        return e

    def test_a_died_finish_lets_go_of_its_lander_hold_pin(self):
        # P6: every road that ends a finish as died (the sweep's end_op, a retirement, the run's own finish-result)
        # leaves its tombstone pinned to no host; the died count and the run's host (ran_on) are kept
        q = self.q
        for ledger in (False, True):
            entries = {"tide": self.dying_finish(ledger)}
            op = q.end_op("tide", entries["tide"], {"session": "s-dead"}, outcome="died", why="its claude is gone")
            changed, res = q.apply_op(entries, op)
            self.assertTrue(changed, res)
            t = entries["tide"]
            self.assertEqual((t["state"], t["outcome"], t["died_n"], t["ran_on"]), ("ended", "died", 1, "buildbox"))
            self.assertEqual((t.get("host"), t.get("pin_kind")), ("", ""), "ledger=%s" % ledger)
            self.assertNotIn("pin_why", t)
        entries = {"tide": self.dying_finish()}
        ops, _ = q.retirement_ops(entries, "buildbox", {"why": "gone", "at": 300})
        self.assertTrue(q.apply_op(entries, ops[0])[0])
        self.assertEqual((entries["tide"]["outcome"], entries["tide"].get("host")), ("died", ""))
        entries = {"tide": self.dying_finish()}
        word = dict(op="finish-result", key="tide", job_id="job-tide", n=1, session="s-dead", at=400, outcome="died",
                    gate="")
        self.assertTrue(q.apply_op(entries, word)[0])
        self.assertEqual((entries["tide"]["outcome"], entries["tide"].get("host")), ("died", ""))

    def test_a_died_finish_keeps_every_other_pin(self):
        # a person's pin, a lander road's and a held pin name something only that host has: a death keeps them
        q = self.q
        # nor does the lander-hold pin of a host that holds what no other has: a tip origin never held (the put's push
        # failed), or a prepared brief's evidence (its reason leads: autofinish-run's enqueue)
        for pin in (dict(finish={"by": "chain"}),
                    dict(pin_why="the prepared brief's evidence is on this host; " + self.HOLD_WHY),
                    dict(pin_why="the camera is on this host"),
                    dict(pin_why="testing the lander-hold label on this host"),
                    dict(pin_why="a --by lander start is this host's road, its caps in this host's lander.json"),
                    dict(pin_kind="", pin_why=None, pinned_why="diverged work: lander-hold")):
            e = self.dying_finish(**pin)
            self.assertEqual(q.died_unpin(e), {}, pin)
            entries = {"tide": e}
            q.apply_op(entries, q.end_op("tide", e, {"session": "s-dead"}, outcome="died"))
            self.assertEqual(entries["tide"]["host"], "buildbox", pin)
        # nor does any other end let go of the lander-hold pin: a stop is the lander's own to judge on that host
        entries = {"tide": self.dying_finish()}
        q.apply_op(entries, q.end_op("tide", entries["tide"], {"session": "s-dead"}, outcome="stopped"))
        self.assertEqual((entries["tide"]["host"], entries["tide"]["pin_kind"]), ("buildbox", "typed"))

    def test_an_unparked_died_finish_carries_no_pin(self):
        # the died tombstone becomes a parked landing (S8's legacy_finish_op); an unpark (a person's word, its wake)
        # queues it in place, pin and all: kept, the landing waits for the dead host again (ci-solid-s6's 3.6 hours);
        # let go of, any host may claim it
        q = self.q
        for unpin, host in ((False, "buildbox"), (True, "")):
            entries = {"tide": self.dying_finish()}
            op = q.end_op("tide", entries["tide"], {"session": "s-dead"}, outcome="died")
            if not unpin:
                for f in ("host", "pin_kind", "pin_why"):
                    op["fields"].pop(f, None)   # the tombstone as it was before P6
            self.assertTrue(q.apply_op(entries, op)[0])
            self.assertTrue(q.apply_op(entries, q.legacy_finish_op("tide", entries["tide"], 450, "laptop"))[0])
            self.assertEqual((entries["tide"]["state"], entries["tide"]["park"]["code"]), (q.PARKED, "died"))
            changed, res = q.apply_op(entries, dict(op="unpark", key="tide", person=True, job_id="job-tide", at=500,
                                                    cond={"id": "fin-1", "state": q.PARKED}))
            self.assertEqual((changed, res), (True, "queued"))
            self.assertEqual(entries["tide"].get("host") or "", host, "P6 applied: %s" % unpin)

    def test_a_claimed_runs_brief_needs_reach_its_entry(self):
        # P9: a brief's needs: line written after the put reaches the claimed entry (needs and --needs, which bad_args
        # holds equal) and judges this host by them: met, the run goes on; not met, exit 3 and the reason
        cli, repo = self.queue()
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-12-15-mac")
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-12-15-cam")
        cli("claim")
        rows = self.rows(cli)
        self.assertEqual((rows["mac"]["state"], rows["cam"]["state"]), ("claimed", "claimed"))

        def word(topic, needs):
            r = subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), "brief-needs", "fleet:" + rows[topic]["key"],
                                "--needs", needs, "--host", HOST],
                               env=dict(os.environ, REGATTA_CONFIG=str(self.config), HOME=self.scratch.name,
                                        DISPATCH_HOST=HOST, HEADROOM_SAMPLE="60 0 0"), capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

        # the verdict the verb reads (eligibility, as the claim's) on a host that is no Mac, whichever this suite runs on
        with patch.object(self.q.sys, "platform", "linux"):
            self.assertIn("needs macos", self.q.eligibility(self.entry(needs=["macos"]), HOST) or "")
        rc, out = word("mac", "macos")
        mac = sys.platform == "darwin"
        self.assertEqual(rc, 0 if mac else 3, out)   # a node: the very road P9 closes
        if not mac:
            self.assertIn("macos", out)
        after = self.rows(cli)["mac"]
        self.assertEqual(after["needs"], ["macos"])
        self.assertEqual(after["args"][after["args"].index("--needs") + 1], "macos")
        self.assertIsNone(self.q.bad_args(after))
        self.assertEqual(word("mac", "macos"), (0, "queue fleet:%s: its needs carry the brief's already\n" % rows["mac"]["key"]),
                         "a second word adds nothing and writes nothing")
        rc, out = word("cam", "camera")
        self.assertEqual(rc, 3, out)
        self.assertIn("lacks camera", out)
        self.assertEqual(self.rows(cli)["cam"]["needs"], ["camera"], "written before the verdict: every claim judges them")
        rc, out = word("cam", "camera,lidar")   # one more name over a need already refused is refused too
        self.assertEqual(rc, 3, out)
        self.assertIn("lacks lidar", out)
        self.assertEqual(word("cam", "Not Names")[0], 2)
        # a vendor's need is never written back onto a run turned to Claude: no host would meet it
        self.assertEqual(word("mac", "codex,macos")[0], 0)
        self.assertEqual(self.rows(cli)["mac"]["needs"], ["macos"])
        # a claim this host does not hold is never written: an entry back in the queue (unclaimed) keeps its needs
        self.base.write_text("%s:force\n" % HOST)   # the floor keeps the next claim off it
        cli("enqueue", "--repo", str(repo), "--branch", "claude/laptop/2026-12-15-back")
        rows = self.rows(cli)
        self.assertEqual(rows["back"]["state"], "queued")
        self.assertEqual(word("back", "camera"), (0, "queue fleet:%s: not this claim's (moved)\n" % rows["back"]["key"]))
        self.assertEqual(self.rows(cli)["back"].get("needs") or [], [])

    def test_a_briefs_needs_are_judged_past_a_standing_refusal(self):
        # eligibility gives its first reason alone, and health's veto is the claim's: the new names are asked by themselves
        q = self.q
        h = q.host_name()
        self.assertIn("lacks camera", q.needs_unmet(["camera"], h))
        self.assertIsNone(q.needs_unmet(["keep"], h))
        with patch.object(q, "health_veto", return_value=({"host-config"}, ["settings drift"])):
            self.assertIn("health withholds host-config", q.needs_unmet(["host-config"], h))
        with patch.object(q.sys, "platform", "linux"):
            self.assertIn("macos", q.needs_unmet(["camera", "macos"], h))

        class Store:
            name, offline = "fleet", None

            def view(self):
                return ({"cam": self.e}, None)

            def do(self, ops, why):
                return ["set"]
        st = Store()
        st.e = self.entry(needs=[], args=[], state="claimed")
        a = argparse.Namespace(qid="fleet:cam", needs="camera")
        with patch.object(q, "eligibility", return_value="its login is signed out here"), \
                patch.object(q, "event"), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(q._fire_brief_needs(a, st, "cam", {}, h), 3)
        self.assertIn("lacks camera", out.getvalue())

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
