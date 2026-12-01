#!/usr/bin/env python3
"""`dispatch-queue claimable` (reef-run-demand, 2026-11-17): the queued entries this host could claim now, which
lighthouse's reef counts as run demand. claimable() decides each (a need the host lacks, the start floor and a refusal
here drop an entry), a live run's own --next counts none, an --after counts only once the after test's last word here,
said since the entry's put, names no hold, and a host that claims nothing or a store that did not read counts none.
Run by test_queue.sh. No launchd, ps, network or the caller's live
config: a scratch config dir and HOME per case. Every name is synthetic."""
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
import unittest

HOST = "laptop"


class Store:
    """A store as claimable_here reads one: its name (no Fleet, so the fleet fence is not judged)."""
    def __init__(self, name="local=open"):
        self.name = name


class ClaimableHere(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name, DISPATCH_HOST=HOST)
        loader = importlib.machinery.SourceFileLoader("claimable_here_queue", str(cls.bin / "dispatch-queue"))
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
        self.now = self.q.now()

    def entry(self, topic="tide", **extra):
        # an entry this host could claim: queued, a claude/* branch, a clone here
        clone = Path(self.scratch.name) / "tide"
        (clone / ".git").mkdir(parents=True, exist_ok=True)
        e = dict(state="queued", priority="normal", branch="claude/laptop/2026-11-17-%s" % topic, repo=str(clone),
                 topic=topic)
        e.update(extra)
        return e

    def count(self, *entries, said=None):
        rs = [(Store(), e["topic"], e) for e in entries]
        return self.q.claimable_here(rs, said={} if said is None else said)

    def test_a_plain_entry_counts_and_a_claimed_one_does_not(self):
        self.assertEqual(self.count(self.entry("a"), self.entry("b")), ["local=open:a", "local=open:b"])
        self.assertEqual(self.count(self.entry("a", state="claimed"), self.entry("b", state="ended")), [])

    def test_a_need_the_host_lacks_is_no_demand(self):
        self.assertEqual(self.count(self.entry("a", needs=["agy"])), [])

    def test_the_start_floor_holds_an_entry_out(self):
        floor = self.config / self.q.START_FLOOR_KEY
        floor.parent.mkdir(parents=True, exist_ok=True)
        floor.write_text("claude:high\n")
        self.assertEqual(self.count(self.entry("a"), self.entry("b", priority="high")), ["local=open:b"])

    def test_a_refusal_here_counts_none_even_at_the_cap(self):
        # a bigger cap would not take it: claimable() keeps it off this host for the hour, whatever the cap (one waiting
        # entry would otherwise grow the cap a step each cooldown: round 1's verified finding)
        cap = self.entry("a", refused_by={HOST: self.now - 60},
                         last_refusal="the run cap (4 of 4 busy on %s)" % HOST)
        other = self.entry("b", refused_by={HOST: self.now - 60}, last_refusal="memory: no room: 30 MB/s swapping")
        self.assertEqual(self.count(cap, other, self.entry("c")), ["local=open:c"])

    def test_a_live_runs_own_next_counts_none(self):
        # busy holds the run, and the claim gives its --next that run's slot
        self.assertEqual(self.count(self.entry("a", running_on=HOST)), [])

    def test_an_entry_that_does_not_read_is_skipped_not_the_count(self):
        self.assertEqual(self.count(self.entry("a", running_on=1, branch=7), self.entry("b")), ["local=open:b"])

    def test_a_host_that_claims_nothing_counts_none(self):
        mode = self.config / "wharf-runs" / "queue-mode"
        mode.parent.mkdir(parents=True, exist_ok=True)
        mode.write_text("%s:writes\n" % HOST)
        self.assertFalse(self.q.claims_here())
        r = self.cli("--json")
        self.assertEqual(json.loads(r.stdout)["count"], 0, r.stderr)

    def test_a_store_that_did_not_read_counts_none(self):
        q, entries = self.q, {"c": self.entry("c"), "d": self.entry("d")}

        class Offline(q.Fleet):
            def __init__(self):
                self.name, self.retirements = "fleet", {}

            def view(self, timeout=30, cached=False):
                return entries, "unreachable (the stand-in)"

        class Retired(Offline):
            def view(self, timeout=30, cached=False):
                return entries, None

        old = q.stores
        self.addCleanup(setattr, q, "stores", old)
        out = []
        q.stores = lambda *a, **k: [Offline()]
        self.assertEqual(len(q.rows()[0]), 2, "rows() shows the last fetch")
        for store in (Offline(), Retired()):
            q.stores = (lambda st: lambda *a, **k: [st])(store)
            if isinstance(store, Retired):
                store.retirements = {HOST: {"retired": True, "why": "the stand-in"}}
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                q.cmd_claimable(type("A", (), {"json": True})(), None)
            out.append(json.loads(buf.getvalue())["count"])
        self.assertEqual(out, [0, 0], "an unreachable home's last fetch, and a retired host: none")
        q.stores = lambda *a, **k: [Retired()]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            q.cmd_claimable(type("A", (), {"json": True})(), None)
        self.assertEqual(json.loads(buf.getvalue())["count"], 2, "the same store, read and not retired: both")

    def test_an_after_counts_once_its_last_word_here_names_no_hold(self):
        after = [{"branch": "claude/laptop/2026-11-16-ebb"}]
        e = self.entry("a", after=after)
        self.assertEqual(self.count(e), [], "never judged here: waits")
        self.assertEqual(self.count(e, said={"local=open:a": ["after claude/laptop/2026-11-16-ebb: waiting", 5]}), [])
        self.assertEqual(self.count(e, said={"local=open:a": [None, 5]}), ["local=open:a"])
        put = dict(e, put_at=self.now - 60)
        self.assertEqual(self.count(put, said={"local=open:a": [None, self.now - 86400]}), [],
                         "a word said before this entry's put (an earlier entry under the key): waits")
        self.assertEqual(self.count(put, said={"local=open:a": [None, self.now - 30]}), ["local=open:a"])
        self.assertEqual(self.count(e, said={"local=open:a": "torn"}), [], "a word that does not read: waits")
        self.assertEqual(self.count(e, said={"local=open:a": [None]}), [], "a short row: waits")

    def cli(self, *args):
        env = dict(os.environ, REGATTA_CONFIG=str(self.config), HOME=self.scratch.name, DISPATCH_HOST=HOST)
        return subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), "claimable"] + list(args), env=env,
                              capture_output=True, text=True, timeout=120)

    def test_the_verb_prints_a_count(self):
        r = self.cli()
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "0"), r.stderr)
        self.assertEqual(json.loads(self.cli("--json").stdout)["count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
