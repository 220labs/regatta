#!/usr/bin/env python3
"""The lane switches (fleet-switch, 2026-11-20): `dispatch host on|off [HOST] [--lane builds|finishes]`, each host's lanes
held or opened in real time from any host, through SWITCH_FILE at the root of the fleet's hosts ref. Off holds this
host's new claims (claimable()), a name covers its builder rows, an entry or a file that does not read holds (fail
closed), an unattended caller turns on only what its own session turned off, every other writer of the ref keeps the
file, an on says who sent it (switch-wiped), an off may end by itself and a program may match its own by its words
(node-autoscale S3), and eligibility() (the enqueue's need test) never reads it. Run by test_queue.sh. A scratch bare repo is the
queue home; no launchd, ps or network, and a scratch config dir and HOME per case. Every name is synthetic."""
import errno
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import sweep_directory
from sweep_directory import SweepDirectory

HOST = "laptop"
DROP = ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "CLAUDE_CODE_SESSION_ID",
        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "DISPATCH_TASK", "DISPATCH_MODE", "DISPATCH_BRIEF", "DISPATCH_LABEL")


class FleetSwitch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for k in list(os.environ):
            if k in DROP or k == "CLAUDE_REPOS_JSON" or k.startswith("DISPATCH_"):
                os.environ.pop(k)
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        gc = Path(cls.top.name) / "gitconfig"
        gc.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
        os.environ["GIT_CONFIG_GLOBAL"] = str(gc)
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name, DISPATCH_HOST=HOST)
        loader = importlib.machinery.SourceFileLoader("fleet_switch_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)

    @classmethod
    def tearDownClass(cls):
        cls.top.cleanup()

    def setUp(self):
        self.scratch = SweepDirectory(watch=False)
        self.addCleanup(self.scratch.cleanup)
        self.dir = Path(self.scratch.name)
        self.bare = self.dir / "qhome.git"
        subprocess.run(["git", "init", "-q", "--bare", str(self.bare)], check=True)
        self.config = self.dir / "config"
        (self.config / "wharf-runs").mkdir(parents=True)
        (self.config / "home").write_text(str(self.root) + "\n")
        (self.config / "wharf-runs/queue-repo").write_text(str(self.bare) + "\n")
        (self.config / "wharf-runs/hosts-sample").write_text("off\n")
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=str(self.dir), DISPATCH_HOST=HOST)
        self.q.common.CONFIG = self.config
        self.fresh()

    def fresh(self):
        """A new process's view: the switch memo, the down and fresh caches cleared."""
        self.q._SWITCH.clear()
        self.q._DOWN.clear()
        self.q._FRESH.clear()

    def cli(self, *args, **env):
        e = dict(os.environ)
        for k, v in env.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        r = subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), "switch", *args, "--host", e.get("DISPATCH_HOST", HOST)],
                           capture_output=True, text=True, env=e)
        self.fresh()
        return r.returncode, r.stdout + r.stderr

    def entry(self, topic="tide", **extra):
        clone = self.dir / "tide"
        (clone / ".git").mkdir(parents=True, exist_ok=True)
        e = dict(state="queued", priority="normal", branch="claude/laptop/2026-11-20-%s" % topic, repo=str(clone),
                 topic=topic)
        e.update(extra)
        return e

    def finish(self):
        return self.entry("fin", kind="finish", tip="f" * 40, finish={"by": "sweep"})

    def hold(self, e, h=HOST):
        self.fresh()
        return self.q.switch_hold(e, h)

    def plant(self, body):
        """SWITCH_FILE at the hosts ref's root on the home holding BODY (bytes as given), the rest of its tree kept."""
        g = ["git", "--git-dir=%s" % self.bare]
        tip = subprocess.run(g + ["rev-parse", "-q", "--verify", self.q.HOSTS_REF], capture_output=True, text=True).stdout.strip()
        top = []
        if tip:
            ls = subprocess.run(g + ["ls-tree", tip], capture_output=True, text=True, check=True).stdout.splitlines()
            top = [x for x in ls if not x.endswith("\t" + self.q.SWITCH_FILE)]
        body = body if isinstance(body, bytes) else body.encode()
        blob = subprocess.run(g + ["hash-object", "-w", "--stdin"], input=body, capture_output=True, check=True).stdout.decode().strip()
        top.append("100644 blob %s\t%s" % (blob, self.q.SWITCH_FILE))
        tree = subprocess.run(g + ["mktree"], input="\n".join(top) + "\n", capture_output=True, text=True, check=True).stdout.strip()
        c = subprocess.run(g + ["commit-tree", tree, "-m", "plant"], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(g + ["update-ref", self.q.HOSTS_REF, c], check=True)

    def home_file(self, path):
        g = ["git", "--git-dir=%s" % self.bare]
        r = subprocess.run(g + ["show", "%s:%s" % (self.q.HOSTS_REF, path)], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None

    # ---- what an off strands (ev26-dead-waits) ----

    def put(self, *entries):
        """ENTRIES on the scratch home's queue ref as they stand, each under its topic's key."""
        g = ["git", "--git-dir=%s" % self.bare]
        rows = []
        for e in entries:
            blob = subprocess.run(g + ["hash-object", "-w", "--stdin"], input=json.dumps(e), capture_output=True, text=True,
                                  check=True).stdout.strip()
            rows.append("100644 blob %s\ttide--%s.json" % (blob, e["topic"]))
        tree = subprocess.run(g + ["mktree"], input="\n".join(rows) + "\n", capture_output=True, text=True, check=True).stdout.strip()
        top = subprocess.run(g + ["mktree"], input="040000 tree %s\tqueue\n" % tree, capture_output=True, text=True,
                             check=True).stdout.strip()
        c = subprocess.run(g + ["commit-tree", top, "-m", "put"], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(g + ["update-ref", self.q.REF, c], check=True)
        self.fresh()

    def pinned(self, topic, host="shed", **extra):
        return self.entry(topic, id="id-" + topic, host=host, **dict(dict(pin_kind="typed", pin_why="its disk"), **extra))

    def cards(self):
        log = self.dir / "Library/Logs/claude-weekly/queue.jsonl"
        rows = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
        return [r for r in rows if r.get("event") == "card" and r.get("card") == "queue-host-off"]

    def test_an_off_names_what_it_strands_and_files_one_card(self):
        self.put(self.pinned("ebb"), self.pinned("row", host="shed-gpt"), self.pinned("held", state="parked"),
                 self.pinned("fin", kind="finish"), self.pinned("other", host="barn"), self.entry("free", id="id-free"),
                 self.pinned("over", state="done"))
        before = subprocess.run(["git", "--git-dir=%s" % self.bare, "rev-parse", self.q.REF], capture_output=True, text=True).stdout
        rc, out = self.cli("off", "shed")
        self.assertEqual(rc, 0, out)
        self.assertIn("4 queued or parked entries are pinned to shed", out)
        self.assertIn("fleet:tide--ebb (queued, pinned to shed): dispatch-queue repin fleet:tide--ebb any", out)
        self.assertIn("fleet:tide--row (queued, pinned to shed-gpt): dispatch-queue repin fleet:tide--row any", out)
        self.assertIn("fleet:tide--held (parked, pinned to shed): dispatch claude/laptop/2026-11-20-held --cancel", out)
        self.assertIn("fleet:tide--fin (queued finish, pinned to shed): dispatch claude/laptop/2026-11-20-fin --cancel", out)
        for t in ("other", "free", "over"):
            self.assertNotIn("tide--" + t, out)
        self.assertEqual([(c["key"], c["running_on"]) for c in self.cards()], [("host:shed", "shed")])
        self.assertIn("4 queued or parked entries are pinned to it", self.cards()[0]["why"])
        rc, out = self.cli("off", "shed")
        self.assertIn("already off", out)
        self.assertIn("repin fleet:tide--ebb any", out)
        self.assertEqual(len(self.cards()), 1)   # a second off says it again and files none
        after = subprocess.run(["git", "--git-dir=%s" % self.bare, "rev-parse", self.q.REF], capture_output=True, text=True).stdout
        self.assertEqual(before, after)   # no entry, and no pin, was touched

    def test_one_lane_off_strands_that_lane_alone(self):
        self.put(self.pinned("ebb"), self.pinned("fin", kind="finish"))
        _, out = self.cli("off", "shed", "--lane", "finishes")
        self.assertIn("1 queued or parked entry is pinned to shed", out)
        self.assertNotIn("tide--ebb", out)
        _, out = self.cli("off", "shed", "--lane", "builds")   # the card is for the build alone: the finish has its own
        self.assertEqual(len(self.cards()), 2)
        self.assertIn("ebb", self.cards()[1]["why"])
        self.assertNotIn("-fin ", self.cards()[1]["why"])

    def test_an_off_that_strands_nothing_says_and_files_nothing(self):
        self.put(self.pinned("other", host="barn"))
        rc, out = self.cli("off", "shed")
        self.assertEqual((rc, "pinned" in out, self.cards()), (0, False, []), out)

    def test_the_card_closes_once_nothing_waits_on_the_switch(self):
        self.put(self.pinned("ebb"))
        self.cli("off", "shed")
        it = {"title": "Queue: host shed switched off with pinned entries (queue-host-off)", "number": 1}
        self.assertEqual(self.q.card_title(it["title"]), ("host:shed", "queue-host-off"))
        proof, why, _ = self.q.card_proof(it, {}, [])
        self.assertIsNone(proof)
        self.assertIn("1 still pinned to shed", why)
        self.cli("on", "shed")
        self.assertIn("nothing pinned to shed", self.q.card_proof(it, {}, [])[0])

    def test_a_card_the_logbook_or_the_queue_refused_is_filed_later_once(self):
        self.put(self.pinned("ebb"))
        view = {"rows": {"shed": {"off": ["builds", "finishes"], "at": 1}}, "bad": set(), "unreadable": None, "offline": None}
        with patch.object(self.q, "logbook_card", return_value=False) as ask:
            self.assertFalse(self.q.host_off_card("shed", view, None, "m1"))
        with patch.object(self.q.Fleet, "view", side_effect=self.q.Torn("x")), patch.object(self.q, "logbook_card") as unread:
            self.assertFalse(self.q.host_off_card("shed", view, None, "m1"))
        with patch.object(self.q, "logbook_card", return_value=True) as again, \
                patch.object(self.q, "switch_look", return_value=view):
            self.q.host_off_owed()
            self.q.host_off_owed()
        self.assertEqual((ask.call_count, unread.call_count, again.call_count), (1, 0, 1))

    def test_entries_in_a_queue_other_hosts_may_not_read_are_judged_where_they_were_counted(self):
        d = self.q.qdir().parent / "queue-local/acme"
        d.mkdir(parents=True)
        (d / "tide--ebb.json").write_text(json.dumps(self.pinned("ebb")))
        with patch.object(self.q, "logbook_card", return_value=True) as ask:
            self.cli("off", "shed")
            self.fresh()
            self.assertTrue(self.q.host_off_card("shed", self.q.switch_look(), None, "m1"))
        kind, qid, e, why = ask.call_args[0]
        self.assertNotIn("ebb", why)
        title, body, _ = self.q._logbook_card_copy(kind, qid, e, why, HOST, False)
        self.assertIn("as %s reads them" % HOST, title)   # its own title, so no other card joins it
        self.assertEqual(self.q.card_title(title), ("host:shed", "queue-host-off"))
        it = {"title": title, "body": body, "number": 1}
        self.assertIn("1 still pinned", self.q.card_proof(it, {}, [])[1])
        with patch.object(self.q, "claims_here", return_value=False):
            self.assertIn("close this issue by hand", self.q._logbook_card_copy(kind, qid, e, why, HOST, False)[1])
        (d / "tide--ebb.json").unlink()
        with patch.object(self.q, "host_name", return_value="barn"):
            self.assertEqual(self.q.card_proof(it, {}, [])[0], None)
        self.assertIn("nothing pinned", self.q.card_proof(it, {}, [])[0])
        self.assertNotIn("v", self.q._SWITCH)   # the claim after the closer reads the lanes afresh

    def test_an_off_cut_short_in_its_reads_is_carded_by_the_next(self):
        self.put(self.pinned("ebb"))
        with patch.object(self.q, "switch_pins", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.q.switch_stranded("shed", {}, None, "m1")
        self.assertEqual(self.q._jread(self.q.HOST_OFF_OWED), {"shed": "m1"})
        self.cli("off", "shed")
        self.cli("off", "shed")
        self.assertEqual((len(self.cards()), self.q._jread(self.q.HOST_OFF_OWED)), (1, {}))

    def test_a_queue_unread_beside_pinned_entries_is_said_on_the_card(self):
        self.put(self.pinned("ebb"))
        view = {"rows": {"shed": {"off": ["builds", "finishes"], "at": 1}}, "bad": set(), "unreadable": None, "offline": None}
        got = self.q.switch_pins("shed", view)
        with patch.object(self.q, "switch_pins", return_value=(got[0], 0, ["scope=x"])), \
                patch.object(self.q, "logbook_card", return_value=True) as ask:
            self.assertTrue(self.q.host_off_card("shed", view, None, "m1"))
        kind, qid, e, why = ask.call_args[0]
        self.assertIn("1 of the queues did not read", why)
        self.assertIn("as %s reads them" % HOST, self.q._logbook_card_copy(kind, qid, e, why, HOST, False)[0])

    def test_a_held_worktrees_pin_says_what_a_cancel_leaves_behind(self):
        e = dict(self.pinned("ebb"), pin_kind=None, pinned_why="its worktree here holds 2 unpushed commits")
        self.assertIn("2 unpushed commits: push or reconcile that there first", self.q.pin_lift("fleet:tide--ebb", e))
        self.assertTrue(self.q.pin_lift("fleet:tide--ebb", self.pinned("ebb")).endswith(" any"))

    def test_a_relayed_or_failed_end_pinned_there_is_named_and_keeps_the_card_open(self):
        self.put(self.pinned("ask", state="relayed", job_id="j1"),
                 self.pinned("dud", state="ended", outcome="failed", job_id="j2"),
                 self.pinned("shut", state="ended", outcome="cancelled", job_id="j3"))
        _, out = self.cli("off", "shed")
        self.assertIn("2 queued or parked entries are pinned to shed", out)
        self.assertIn("tide--ask (relayed, pinned to shed): answer the question it relayed", out)
        self.assertIn("tide--dud (ended, pinned to shed): dispatch ", out)
        it = {"title": "Queue: host shed switched off with pinned entries (queue-host-off)", "number": 1}
        self.assertIn("2 still pinned to shed", self.q.card_proof(it, {}, [])[1])

    def test_the_lift_names_the_repo_and_a_built_parks_landing(self):
        at = "~" + "/projects/tide"
        with patch.object(self.q.common, "PROJECTS", self.q.Path.home() / "projects"):
            lift = self.q.pin_lift("fleet:k", self.pinned("held", state="parked", repo="tide"))
        self.assertIn("-held --cancel --repo %s, then dispatch it again with --repo %s" % (at, at), lift)
        built = self.pinned("done", state="parked", park={"code": "land", "reason": "built"}, history=[{"outcome": "built"}])
        self.assertEqual(self.q.pin_lift("fleet:k", built), self.q.built_park_road(built))

    def test_an_owed_card_ends_with_its_off_and_is_one_line_while_the_logbook_refuses(self):
        self.put(self.pinned("ebb"))
        off = {"rows": {"shed": {"off": ["builds", "finishes"], "at": 1}}, "bad": set(), "unreadable": None, "offline": None}
        with patch.object(self.q, "logbook_card", return_value=False) as ask:
            self.q.host_off_card("shed", off, None, "m1")
            with patch.object(self.q, "switch_look", return_value=off):
                self.q.host_off_owed()
                self.q.host_off_owed()
            self.assertEqual((ask.call_count, len(self.cards())), (3, 1))
            with patch.object(self.q, "switch_look", return_value=dict(off, rows={})), \
                    patch.object(self.q.Fleet, "view", side_effect=self.q.Torn("x")):
                self.q.host_off_owed()
        self.assertEqual((ask.call_count, self.q._jread(self.q.HOST_OFF_OWED)), (3, {}))

    def test_an_off_over_an_entry_that_did_not_read_files_its_card(self):
        self.put(self.pinned("ebb"), self.pinned("row", host="shed-gpt"))
        for n, torn in enumerate(("shed", "shed-gpt"), 1):   # its own entry, or a builder row's
            self.plant(json.dumps({torn: "torn"}))
            self.cli("off", "shed")
            self.cli("off", "shed")
            self.assertEqual(len(self.cards()), n)
            self.assertIn("-row ", self.cards()[-1]["why"])

    def test_a_torn_rows_pins_are_carded_by_the_lane_that_strands_them(self):
        self.put(self.pinned("fin", kind="finish", host="shed-gpt"))
        self.plant(json.dumps({"shed-gpt": "torn"}))
        for lane, n in (("builds", 0), ("finishes", 1), ("finishes", 1)):
            self.cli("off", "shed", "--lane", lane)
            self.assertEqual(len(self.cards()), n, lane)

    def test_an_end_that_waits_for_nothing_is_not_named(self):
        self.put(self.pinned("fin", kind="finish", state="ended", outcome="stopped"),
                 self.pinned("lfin", kind="finish", state="ended", job_id="j1"),
                 self.pinned("old", state="ended", outcome="failed"))
        _, out = self.cli("off", "shed")
        self.assertEqual(("pinned" in out, self.cards()), (False, []), out)

    def test_a_lease_files_no_card_and_the_off_that_replaces_it_does(self):
        self.put(self.pinned("ebb"))
        now, seen = int(time.time()), []
        lease, proof = ("off", "shed", "--for", "30m", "--why", "careen: roll"), ("off", "shed", "--only-why", "careen: roll")
        for minute, args in ((0, lease), (10, lease), (25, lease), (60, lease), (70, proof), (71, proof),
                             (72, ("off", "shed", "--why", "gone for weeks"))):
            rc, out = self.cli(*args, DISPATCH_QUEUE_NOW=str(now + 60 * minute))
            self.assertEqual(rc, 0, out)
            self.assertIn("tide--ebb", out)   # what waits is printed under a lease too
            self.assertEqual("ends by itself in 30m" in out, args is lease, out)
            seen.append(len(self.cards()))
        self.assertEqual(seen, [0, 0, 0, 0, 1, 1, 1])
        self.assertEqual(self.q._jread(self.q.HOST_OFF_OWED), {})

    def test_a_card_owed_before_a_lease_is_not_filed_under_it(self):
        self.put(self.pinned("ebb"))
        far = {"at": 1, "why": "careen: roll", "marked": True, "until": int(time.time()) + 3600}
        row = {"off": ["builds", "finishes"], "at": 1, "lanes": {"builds": far, "finishes": far}}
        view = {"rows": {"shed": row}, "bad": set(), "unreadable": None, "offline": None}
        self.q._jupdate(self.q.HOST_OFF_OWED, lambda d: d.__setitem__("shed", "m1"))
        with patch.object(self.q, "logbook_card", return_value=True) as ask:
            with patch.object(self.q, "switch_look", return_value=view):
                self.q.host_off_owed()
            self.assertEqual((ask.call_count, self.q._jread(self.q.HOST_OFF_OWED)), (0, {}))
            view["rows"]["shed"] = dict(row, lanes=dict(row["lanes"], builds={"at": 1, "why": "its disk"}))
            self.assertTrue(self.q.host_off_card("shed", view, None, "m2"))   # a lane off with no end beside a leased one
        self.assertEqual(ask.call_count, 1)

    def test_a_card_of_several_repos_is_shut_by_any_a_confidential_scope_takes(self):
        hl = self.q.SimpleNamespace(guarded=lambda r: r == "shut")
        reg = {"repos": {}, "scopes": {"nx": {"confidential": True, "repos": ["nx/*"]}}}
        with patch.object(self.q, "_queue_repo_key", side_effect=lambda w: w), \
                patch.object(self.q.common, "read_registry", return_value=(reg, False)):
            self.assertEqual([self.q._repo_shut(hl, r) for r in ("nx/secretrepo", "shut", "open/one")], [True, True, False])
        with patch.object(self.q, "_queue_repo_key", side_effect=OSError):
            self.assertTrue(self.q._repo_shut(hl, "open/one"))

    def test_a_writes_only_hosts_sweep_files_the_card_it_owes(self):
        self.put(self.pinned("ebb"))
        self.cli("off", "shed")
        (self.config / "wharf-runs/queue-mode").write_text("writes\n")
        # Detached health --ff-only can create health-ff.json during cleanup.
        (self.config / "lighthouse").mkdir()
        (self.config / "lighthouse/ff-sweep").write_text("off\n")
        owed = self.q.qdir() / self.q.HOST_OFF_OWED
        owed.write_text(json.dumps({"shed": "m2"}))
        self.scratch.watch = True
        r = subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), "sweep", "--host", HOST, "--cap", "0"],
                           capture_output=True, text=True, env=dict(os.environ, BUILDERCOIN_PUBLISH="off"))
        self.assertEqual((len(self.cards()), json.loads(owed.read_text())), (2, {}), r.stdout + r.stderr)

    def test_the_card_names_no_entry_of_a_guarded_repo(self):
        e = {"running_on": "shed", "repo": "", "repos": ["r"], "branch": ""}
        why = "shed was switched off and 1 queued or parked entry is pinned to it: claude/x/2026-11-20-secret-plan (queued): x"
        shut = self.q._logbook_card_copy("queue-host-off", "host:shed", e, why, HOST, True)
        self.assertNotIn("secret-plan", " ".join(shut))
        self.assertIn("secret-plan", self.q._logbook_card_copy("queue-host-off", "host:shed", e, why, HOST, False)[1])
        self.assertEqual(self.q.card_title(shut[0]), ("host:shed", "queue-host-off"))

    # ---- off and on ----

    def test_no_switch_holds_nothing(self):
        self.assertIsNone(self.hold(self.entry()))
        self.assertIsNone(self.q.claimable(self.entry(), HOST))

    def test_off_holds_this_hosts_claims_and_on_clears_them(self):
        rc, out = self.cli("off")
        self.assertEqual(rc, 0, out)
        self.assertIn("laptop: off (builds, finishes)", out)
        self.assertIn("build lane switched off on laptop", self.hold(self.entry()))
        self.assertIn("finish lane switched off on laptop", self.hold(self.finish()))
        self.fresh()
        self.assertIn("switched off", self.q.claimable(self.entry(), HOST))
        rc, out = self.cli("off")
        self.assertEqual((rc, "already off" in out), (0, True), out)
        rc, out = self.cli("on")
        self.assertEqual(rc, 0, out)
        self.assertIsNone(self.hold(self.entry()))
        self.assertIsNone(self.hold(self.finish()))
        # on of every lane keeps the entry, its lanes off none, saying who switched each on (switch-wiped)
        row = json.loads(self.home_file(self.q.SWITCH_FILE))[HOST]
        self.assertEqual((row["off"], sorted(row["on"]), row["on"]["builds"]["by"]), ([], ["builds", "finishes"], HOST))

    def test_one_lane(self):
        rc, out = self.cli("off", "--lane", "finishes")
        self.assertEqual(rc, 0, out)
        self.assertIsNone(self.hold(self.entry()))
        self.assertIn("finish lane", self.hold(self.finish()))
        rc, out = self.cli("off", "--lane", "builds")
        self.assertEqual(json.loads(self.home_file(self.q.SWITCH_FILE))[HOST]["off"], ["builds", "finishes"])
        rc, out = self.cli("on", "--lane", "finishes")
        self.assertIsNone(self.hold(self.finish()))
        self.assertIn("build lane", self.hold(self.entry()))

    def test_another_host_flips_this_one(self):
        # from any host: the word is on the home, not in this host's config
        rc, out = self.cli("off", HOST, "--why", "focus on local tasks", DISPATCH_HOST="buildbox")
        self.assertEqual(rc, 0, out)
        row = json.loads(self.home_file(self.q.SWITCH_FILE))[HOST]
        self.assertEqual((row["by"], row["why"]), ("buildbox", "focus on local tasks"))
        self.assertIn("switched off on laptop", self.hold(self.entry()))
        self.assertIsNone(self.hold(self.entry(), "buildbox"))

    # ---- a host's name covers its builder rows ----

    def test_a_host_covers_its_builder_rows(self):
        self.cli("off", "skiff")
        for h in ("skiff", "skiff-codex", "skiff-antigravity"):
            self.assertIn("switched off on skiff", self.hold(self.entry(), h), h)
        self.assertIn("for skiff-codex", self.hold(self.entry(), "skiff-codex"))
        self.assertIsNone(self.hold(self.entry(), "skiffx"))   # no builder row of skiff
        self.assertIsNone(self.hold(self.entry(), "laptop-codex"))
        rc, out = self.cli("on", "skiff-codex")
        self.assertIn("still held: builds by skiff; finishes by skiff", out)
        self.assertTrue(self.hold(self.entry(), "skiff-codex"))
        rc, out = self.cli("on", "skiff")
        for h in ("skiff", "skiff-codex", "skiff-antigravity"):
            self.assertIsNone(self.hold(self.entry(), h), h)

    def test_a_rows_own_name_is_that_row_alone_and_its_hosts_on_clears_it(self):
        self.cli("off", "skiff-codex")
        self.assertTrue(self.hold(self.entry(), "skiff-codex"))
        self.assertIsNone(self.hold(self.entry(), "skiff"))
        self.assertIsNone(self.hold(self.entry(), "skiff-antigravity"))
        self.cli("on", "skiff")   # the host's on covers its rows' own switches
        self.assertIsNone(self.hold(self.entry(), "skiff-codex"))

    # ---- fail closed ----

    def test_a_file_that_does_not_read_holds_every_host(self):
        self.plant("{not json")
        self.assertIn("lane switch does not read", self.hold(self.entry()))
        self.assertIn("lane switch does not read", self.hold(self.entry(), "buildbox"))
        self.plant("[]")
        self.assertIn("lane switch does not read", self.hold(self.entry()))
        self.plant(b"{\"skiff\": {\"off\": [], \"at\": 1, \"why\": \"\xff\"}}")   # no UTF-8: torn, never a crash
        self.assertIn("lane switch does not read", self.hold(self.entry()))
        rc, out = self.cli("list")
        self.assertEqual(rc, 4, out)
        # an unattended caller rewrites nothing; the owner's word writes every host this host knows off, then the word
        rc, out = self.cli("off", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        self.assertEqual(rc, 4, out)
        self.assertIn("owner's word", out)
        (self.config / "wharf-runs/features").write_text("buildbox:chrome\nlaptop:chrome\n")
        rc, out = self.cli("on", "laptop")
        self.assertEqual(rc, 0, out)
        self.assertIn("every host this host knows switched off", out)
        self.assertIsNone(self.hold(self.entry()))
        self.assertTrue(self.hold(self.entry(), "buildbox"))   # what the torn file may have held stays held
        self.assertIsNone(self.hold(self.entry(), "skiff"))    # a name this host never knew of: nothing to carry

    def test_the_owners_off_of_one_lane_over_a_torn_file_holds_the_other(self):
        self.plant("{not json")
        rc, out = self.cli("off", "skiff", "--lane", "builds")
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.hold(self.finish(), "skiff"))

    def test_a_git_failure_is_no_torn_file(self):
        # a read that errs (a timeout) writes nothing, never a rebuild, and holds the claims meanwhile
        self.cli("off", "skiff")
        self.cli("off", "buildbox")
        before = self.home_file(self.q.SWITCH_FILE)
        real = self.q.Hosts.gitb
        def failing(hs, *args, **kw):
            if args[:1] == ("show",) and args[1].endswith(":" + self.q.SWITCH_FILE):
                return subprocess.CompletedProcess(args, 124, b"", b"timed out after 60 s")
            return real(hs, *args, **kw)
        self.q.Hosts.gitb = failing
        try:
            self.fresh()
            with self.assertRaises(self.q.Refused) as cm:
                self.q.cmd_switch(type("A", (), dict(switch_verb="on", name="laptop", lane=None, why="",
                                                            lease=None, only_why=None, json=False))(), None)
            self.assertEqual(cm.exception.code, 6)
            self.fresh()
            self.assertIn("lane switch does not read", self.q.switch_hold(self.entry(), "laptop"))
        finally:
            self.q.Hosts.gitb = real
        self.assertEqual(self.home_file(self.q.SWITCH_FILE), before)

    def test_an_entry_that_does_not_read_holds_its_name_alone(self):
        self.plant(json.dumps({"laptop": {"off": ["sometimes"], "at": 1}, "skiff": {"off": "builds", "at": 1},
                               "buildbox": {"off": [], "at": 1}}))
        self.assertIn("laptop's lane switch does not read", self.hold(self.entry()))
        self.assertIn("skiff's lane switch does not read", self.hold(self.entry(), "skiff-codex"))
        self.assertIsNone(self.hold(self.entry(), "buildbox"))
        rc, out = self.cli("on", "laptop")   # rewrites the bad entry
        self.assertEqual(rc, 0, out)
        self.assertIsNone(self.hold(self.entry()))
        self.assertIn("skiff", json.loads(self.home_file(self.q.SWITCH_FILE)))   # another name's bad entry kept as written

    def test_one_lane_over_an_entry_that_does_not_read_keeps_the_other_held(self):
        self.plant(json.dumps({"skiff": {"off": "builds", "at": 1}}))
        rc, out = self.cli("on", "skiff", "--lane", "builds")
        self.assertEqual(rc, 0, out)
        self.assertIsNone(self.hold(self.entry(), "skiff"))
        self.assertTrue(self.hold(self.finish(), "skiff"))
        self.plant(json.dumps({"skiff": {"off": "builds", "at": 1}}))
        rc, out = self.cli("off", "skiff", "--lane", "builds")
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.hold(self.finish(), "skiff"))
        # and no unattended run opens a lane such an entry holds
        self.plant(json.dumps({"skiff": {"off": "builds", "at": 1}}))
        rc, out = self.cli("on", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        self.assertEqual(rc, 2, out)

    def test_a_home_that_never_answered_holds_and_no_home_holds_nothing(self):
        (self.config / "wharf-runs/queue-repo").write_text(str(self.dir / "gone.git") + "\n")
        self.assertIn("never fetched here", self.hold(self.entry()))
        (self.config / "wharf-runs/queue-repo").write_text("off\n")
        self.assertIsNone(self.hold(self.entry()))

    def test_a_home_down_reads_its_last_fetched_copy(self):
        self.cli("off")
        self.assertTrue(self.hold(self.entry()))   # fetched here once
        os.rename(self.bare, self.dir / "moved.git")
        self.assertIn("switched off", self.hold(self.entry()))

    def test_a_busy_queue_clone_reads_the_copy_here_without_a_second_wait(self):
        import fcntl
        import time
        self.cli("off")
        self.assertTrue(self.hold(self.entry()))   # fetched here once
        lock = open(self.q.qdir() / "clone.lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            t = time.monotonic()
            why = self.hold(self.entry())
            self.assertLess(time.monotonic() - t, 5)
            self.assertIn("switched off on laptop", why)
        finally:
            lock.close()

    # ---- who may flip ----

    def test_an_unattended_run_turns_off_and_on_only_its_own(self):
        rc, out = self.cli("off", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        self.assertEqual(rc, 0, out)
        rc, out = self.cli("on", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-2")
        self.assertEqual(rc, 2, out)
        self.assertIn("owner's word", out)
        self.assertTrue(self.hold(self.entry(), "skiff"))
        rc, out = self.cli("on", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        self.assertEqual(rc, 0, out)
        self.assertIsNone(self.hold(self.entry(), "skiff"))
        # the owner's off is no unattended run's to turn on, whatever session it names
        self.cli("off", "skiff")
        rc, out = self.cli("on", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="")
        self.assertEqual(rc, 2, out)
        rc, out = self.cli("on", "skiff", REGATTA_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        self.assertEqual(rc, 2, out)

    def test_an_unattended_off_of_another_lane_makes_no_owners_lane_its_own(self):
        self.cli("off", "skiff", "--lane", "builds", "--why", "owner meeting")
        u = dict(CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        rc, out = self.cli("off", "skiff", "--lane", "finishes", **u)
        self.assertEqual(rc, 0, out)
        row = json.loads(self.home_file(self.q.SWITCH_FILE))["skiff"]
        self.assertEqual((row["lanes"]["builds"]["session"], row["lanes"]["builds"]["why"]), ("", "owner meeting"))
        rc, out = self.cli("on", "skiff", **u)
        self.assertEqual(rc, 2, out)
        self.assertTrue(self.hold(self.entry(), "skiff"))
        self.assertTrue(self.hold(self.finish(), "skiff"))
        rc, out = self.cli("on", "skiff", "--lane", "finishes", **u)   # its own lane alone
        self.assertEqual(rc, 0, out)
        self.assertIsNone(self.hold(self.finish(), "skiff"))
        self.assertIn("switched off", self.hold(self.entry(), "skiff"))

    def test_a_bad_name_is_refused(self):
        rc, out = self.cli("off", "Bad;name")
        self.assertEqual(rc, 2, out)
        self.assertIsNone(self.home_file(self.q.SWITCH_FILE))

    # ---- the ref's other writers keep it ----

    def test_a_hosts_put_and_the_register_copy_keep_the_switches(self):
        self.cli("off", "skiff")
        url = str(self.bare)
        row = {"host": HOST, "at": self.q.now(), "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}
        self.assertEqual(self.q.Hosts(url).put(HOST, row, refresh=True)[0], "pushed")
        hs = self.q.Hosts(url)
        base = hs.fetch()
        st, _ = hs.push(hs.register_commit(base, {}), base)
        self.assertEqual(st, "ok")
        self.assertIn("skiff", json.loads(self.home_file(self.q.SWITCH_FILE)))
        # start permission, the ref's third writer, and a put from another host (a builder row's) keep it too
        self.assertEqual(self.q.Hosts(url).start_permission(HOST)[0], "pushed")
        self.assertEqual(self.q.Hosts(url).put("skiff-codex", dict(row, host="skiff-codex"), refresh=True)[0], "pushed")
        self.assertIsNotNone(self.home_file("starts.json"))
        self.assertIn("switched off", self.hold(self.entry(), "skiff"))
        # and a switch write keeps the rows and the register's copy
        self.cli("off", "buildbox")
        self.assertIsNotNone(self.home_file("hosts/%s.json" % HOST))
        self.assertIsNotNone(self.home_file("retired.json"))
        self.assertEqual(sorted(json.loads(self.home_file(self.q.SWITCH_FILE))), ["buildbox", "skiff"])

    def test_the_list_leaves_out_a_retired_host_its_row_kept(self):
        # the gone Azure nodes kept their hosts rows and read "on" in `dispatch host` for days (host-list-retired)
        url = str(self.bare)
        row = {"at": self.q.now(), "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}
        for h in ("oldbox", "keptbox", "heldbox"):
            self.assertEqual(self.q.Hosts(url).put(h, dict(row, host=h), refresh=True)[0], "pushed")
        rec = {"retired": True, "at": 1, "who": "t", "why": "gone", "from": HOST}
        hs = self.q.Hosts(url)
        base = hs.fetch()
        reg = {"oldbox": rec, "keptbox": dict(rec, retired=False), "heldbox": rec}
        self.assertEqual(hs.push(hs.register_commit(base, reg), base)[0], "ok")
        self.cli("off", "heldbox")   # a retired host's own switch still shows: it holds the host if un-retired
        rc, out = self.cli("list")
        self.assertEqual(rc, 0, out)
        names = [ln.split()[0] for ln in out.splitlines() if ln and not ln.startswith("retired")]
        self.assertNotIn("oldbox", names, out)
        self.assertIn("keptbox", names, out)
        self.assertIn("heldbox", names, out)
        self.assertIn("retired, not listed: oldbox", out)
        rc, out = self.cli("list", "--json")
        got = json.loads(out)
        self.assertEqual((got["retired"], "oldbox" in got["hosts"], "keptbox" in got["hosts"]), (["oldbox"], False, True))

    def test_a_retired_host_shows_only_while_its_switch_holds_it(self):
        # an `on` entry (off: [], kept by design) holds nothing, so its retired host is left out; an entry that does not
        # read holds the host's claims, so it still shows (the landing review of host-list-retired)
        url = str(self.bare)
        row = {"at": self.q.now(), "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}
        for h in ("onbox", "badbox"):
            self.assertEqual(self.q.Hosts(url).put(h, dict(row, host=h), refresh=True)[0], "pushed")
        rec = {"retired": True, "at": 1, "who": "t", "why": "gone", "from": HOST}
        hs = self.q.Hosts(url)
        base = hs.fetch()
        self.assertEqual(hs.push(hs.register_commit(base, {"onbox": rec, "badbox": rec}), base)[0], "ok")
        self.plant(json.dumps({"onbox": {"off": [], "at": 1}, "badbox": "garbage"}))
        rc, out = self.cli("list", "--json")
        self.assertEqual(rc, 0, out)
        got = json.loads(out)
        self.assertEqual((got["retired"], sorted(got["hosts"]), got["bad"]), (["onbox"], ["badbox"], ["badbox"]), out)

    # ---- an on is said, never a file that went missing (switch-wiped, 2026-11-21) ----

    def test_an_on_says_who_switched_it_on(self):
        self.cli("off", "skiff", "--why", "held until the owner turns it on")
        rc, out = self.cli("on", "skiff", "--lane", "builds", DISPATCH_HOST="dory")
        self.assertEqual(rc, 0, out)
        row = json.loads(self.home_file(self.q.SWITCH_FILE))["skiff"]
        self.assertEqual((row["off"], list(row["on"]), row["on"]["builds"]["by"]), (["finishes"], ["builds"], "dory"))
        self.assertEqual(row["lanes"]["finishes"]["why"], "held until the owner turns it on")
        self.assertIsNone(self.hold(self.entry(), "skiff"))
        self.assertIn("switched off", self.hold(self.finish(), "skiff"))
        rc, out = self.cli("on", "skiff", "--why", "back after the meeting")
        self.assertEqual(rc, 0, out)
        row = json.loads(self.home_file(self.q.SWITCH_FILE))["skiff"]
        self.assertEqual((row["off"], row["on"]["builds"]["by"], row["on"]["finishes"]["why"]),
                         ([], "dory", "back after the meeting"))
        self.assertIsNone(self.hold(self.finish(), "skiff"))
        # the commit says the word, for a clone's objects to answer whose write erased an off
        msg = subprocess.run(["git", "--git-dir=%s" % self.bare, "log", "-1", "--format=%B", self.q.HOSTS_REF],
                             capture_output=True, text=True).stdout
        self.assertIn("on skiff (builds, finishes) by %s" % HOST, msg)
        # the listing names each lane's author, whatever second each wrote in, and an on of a lane already on writes
        # nothing
        rc, out = self.cli("list")
        self.assertRegex(out, r"skiff +on — switched on: builds by dory · \d+ min ago; finishes by %s · \d+ min ago · "
                              r"back after the meeting" % HOST)
        self.cli("off", "skiff")
        self.cli("on", "skiff", "--why", "back")
        rc, out = self.cli("list")
        self.assertRegex(out, r"skiff +on — switched on by %s · \d+ min ago · back\n" % HOST)
        sha = subprocess.run(["git", "--git-dir=%s" % self.bare, "rev-parse", self.q.HOSTS_REF], capture_output=True, text=True).stdout
        rc, out = self.cli("on", "skiff")
        self.assertEqual((rc, "already on" in out), (0, True), out)
        self.assertEqual(subprocess.run(["git", "--git-dir=%s" % self.bare, "rev-parse", self.q.HOSTS_REF],
                                        capture_output=True, text=True).stdout, sha)
        # an off over it keeps the record of a lane still on, and drops the one it turns off
        self.cli("off", "skiff", "--lane", "builds")
        row = json.loads(self.home_file(self.q.SWITCH_FILE))["skiff"]
        self.assertEqual((row["off"], list(row["on"])), (["builds"], ["finishes"]))

    def test_an_on_folds_a_name_written_in_two_cases(self):
        rec = {"at": 1, "by": "dory", "session": "", "why": ""}
        self.plant(json.dumps({"SKIFF": {"off": ["builds", "finishes"], "at": 1, "by": "dory", "why": "", "lanes": {}},
                               "skiff": {"off": [], "at": 1, "by": "dory", "why": "", "lanes": {}, "on": {"builds": rec}}}))
        self.assertIn("does not read", self.hold(self.entry(), "skiff"))
        rc, out = self.cli("on", "skiff")
        self.assertEqual(rc, 0, out)
        self.assertEqual(list(json.loads(self.home_file(self.q.SWITCH_FILE))), ["skiff"])
        self.assertIsNone(self.hold(self.entry(), "skiff"))
        self.assertIsNone(self.hold(self.finish(), "skiff"))

    def test_an_on_record_reads_as_on_and_one_that_does_not_read_holds_nothing(self):
        # the shape #868's readers judge (switch_rows is theirs unchanged): an entry with no lane off reads, holds nothing
        rec = {"at": 1, "by": "dory", "session": "", "why": ""}
        self.plant(json.dumps({"skiff": {"off": [], "at": 1, "by": "dory", "why": "", "lanes": {},
                                         "on": {"builds": rec, "finishes": "torn", "sails": rec}}}))
        self.assertIsNone(self.hold(self.entry(), "skiff"))
        self.assertIsNone(self.hold(self.finish(), "skiff"))
        rows, bad = self.q.switch_rows(json.loads(self.home_file(self.q.SWITCH_FILE)))
        self.assertEqual((list(rows), bad), (["skiff"], set()))
        self.cli("off", "skiff", "--lane", "finishes")
        row = json.loads(self.home_file(self.q.SWITCH_FILE))["skiff"]
        self.assertEqual((row["off"], row["on"]), (["finishes"], {"builds": rec}))

    # ---- what reads it, and what never does ----

    def test_eligibility_never_reads_it(self):
        # enqueue's "no host meets the need" test: a switched-off host still counts, so the work queues for later
        self.cli("off")
        self.fresh()
        self.assertIsNone(self.q.eligibility(self.entry(), HOST))

    def test_a_preference_for_a_host_switched_off_waits_for_nothing(self):
        e = self.entry(prefer="skiff", put_at=self.q.now())
        self.fresh()
        self.assertIsNone(self.q.eligibility(e, "skiff"))   # the berths let skiff take it: a wait it would hold
        self.assertIn("prefers skiff", self.q.prefer_wait(e, HOST, self.q.now()))
        self.cli("off", "skiff")
        self.assertIsNone(self.q.prefer_wait(e, HOST, self.q.now()))

    def test_the_listing_names_every_host_the_config_knows(self):
        (self.config / "wharf-runs/features").write_text("skiff-codex:codex\nskiff-antigravity:agy\nbuildbox:chrome\n")
        (self.config / "wharf-runs/run-cap").write_text("skiff-codex:2 skiff-antigravity:2\n")
        self.cli("off", "skiff", "--why", "a meeting")
        rc, out = self.cli("list")
        self.assertEqual(rc, 0, out)
        lines = {ln.split()[0]: ln for ln in out.splitlines() if ln.strip()}
        self.assertIn("off: builds, finishes", lines["skiff"])
        self.assertIn("a meeting", lines["skiff"])
        self.assertIn("by skiff's switch", lines["skiff-codex"])
        self.assertIn("by skiff's switch", lines["skiff-antigravity"])
        self.assertTrue(lines["buildbox"].rstrip().endswith(" on"))
        rc, out = self.cli("--json")
        v = json.loads(out)
        self.assertEqual(v["hosts"]["skiff-codex"], {"builds": "off:skiff", "finishes": "off:skiff"})
        self.fresh()
        foot = self.q.switch_footer()
        self.assertIn("skiff (builds, finishes)", foot)
        self.assertIn("skiff-codex (builds, finishes by skiff's switch)", foot)

    def test_an_empty_queue_listing_ends_on_the_footer(self):
        self.cli("off", "skiff")
        r = subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), "list", "--all", "--host", HOST],
                           capture_output=True, text=True)
        self.assertIn("the queue is empty", r.stdout)
        self.assertIn("lane switches: off on skiff (builds, finishes)", r.stdout)

    def test_the_dispatch_word(self):
        r = subprocess.run(["bash", str(self.bin / "dispatch"), "host", "off", "skiff", "--lane", "finishes"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("skiff: off (finishes)", r.stdout)
        self.fresh()
        self.assertTrue(self.hold(self.finish(), "skiff"))
        r = subprocess.run(["bash", str(self.bin / "dispatch"), "host"], capture_output=True, text=True)
        self.assertIn("off: finishes", r.stdout)

    def test_the_unread_holds_keep_the_prefer_release_out(self):
        # the claim's release keeps any hold naming SWITCH_UNREAD: a read that failed is no word from this host
        self.plant("{not json")
        self.assertIn(self.q.SWITCH_UNREAD, self.hold(self.entry()))
        self.plant(json.dumps({HOST: {"off": "x", "at": 1}}))
        self.assertIn(self.q.SWITCH_UNREAD, self.hold(self.entry()))
        src = (self.bin / "dispatch-queue").read_text()
        self.assertIn("SWITCH_UNREAD not in why_not", src)

    def test_a_vendor_draw_counts_no_builder_switched_off(self):
        (self.config / "wharf-runs/features").write_text("skiff-codex:codex\n")
        (self.config / "wharf").mkdir(parents=True, exist_ok=True)
        (self.config / "wharf/repos.json").write_text(json.dumps({
            "repos": {"tide": {"github": "example/tide"}}, "scopes": {"open": {"repos": ["*"]}}}))
        hs = self.q.Hosts(str(self.bare))
        row = {"host": "skiff-codex", "at": self.q.now(), "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}
        self.assertEqual(hs.put("skiff-codex", row, refresh=True)[0], "pushed")
        repo = self.dir / "projects" / "tide"
        repo.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)

        def fresh():
            return subprocess.run([sys.executable, str(self.bin / "dispatch-queue"), "fresh", "--repo", str(repo),
                                   "--needs", "codex", "--host", HOST], capture_output=True, text=True)
        r = fresh()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.cli("off", "skiff", "--lane", "builds")
        r = fresh()
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("its builds lane is switched off (by skiff's switch)", r.stdout)
        self.plant("{not json")
        r = fresh()
        self.assertIn("lane switch does not read", r.stdout)

    # ---- round 2 ----

    def test_the_owners_off_takes_a_lane_a_run_switched_off(self):
        u = dict(CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        self.cli("off", "skiff", **u)
        rc, out = self.cli("off", "skiff", "--why", "owner meeting")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("already off", out)
        row = json.loads(self.home_file(self.q.SWITCH_FILE))["skiff"]
        self.assertEqual({w["session"] for w in row["lanes"].values()}, {""})
        self.assertEqual(row["why"], "owner meeting")
        rc, out = self.cli("on", "skiff", **u)
        self.assertEqual(rc, 2, out)
        self.assertTrue(self.hold(self.entry(), "skiff"))
        # another run's off is never a run's to take, so its on stays refused
        self.cli("on", "skiff")
        self.cli("off", "skiff", **u)
        self.cli("off", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-2")
        rc, out = self.cli("on", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-2")
        self.assertEqual(rc, 2, out)

    def test_a_torn_rewrite_keeps_every_host_the_ref_has_a_row_for(self):
        hs = self.q.Hosts(str(self.bare))
        row = {"host": "yard1-codex", "at": self.q.now(), "load": {}, "mem": {}, "limits": {}, "headroom": {}, "slots": {}, "runs": []}
        self.assertEqual(hs.put("yard1-codex", row, refresh=True)[0], "pushed")
        self.plant("{not json")
        rc, out = self.cli("off", "laptop")
        self.assertEqual(rc, 0, out)
        for h in ("yard1-codex", "yard1"):
            self.assertTrue(self.hold(self.entry(), h), h)

    def test_the_switch_read_never_marks_the_home_down(self):
        real = self.q.Hosts.fetch
        url = str(self.bare)
        def slow(hs, timeout=30):
            self.q._DOWN[hs.url] = (0, "timed out after %d s" % timeout)
            raise self.q.Unreachable("timed out after %d s" % timeout)
        self.cli("off")   # a copy here
        self.q.Hosts.fetch = slow
        try:
            self.fresh()
            self.assertIn("switched off", self.q.switch_hold(self.entry(), HOST))
            self.assertNotIn(url, self.q._DOWN)
        finally:
            self.q.Hosts.fetch = real

    def test_a_home_with_no_hosts_ref_and_a_busy_lock_holds_nothing(self):
        import fcntl
        import threading
        self.assertIsNone(self.hold(self.entry()))   # fetched: the home has no hosts ref, so no copy here
        lock = open(self.q.qdir() / "clone.lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
        threading.Timer(2, lock.close).start()   # a sweep's fetch that ends: the read waits for it
        self.assertIsNone(self.hold(self.entry()))

    def test_an_unattended_on_leaves_a_builder_row_another_switched_off(self):
        self.cli("off", "skiff-codex")
        u = dict(CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        self.cli("off", "skiff", **u)
        rc, out = self.cli("on", "skiff", **u)
        self.assertEqual(rc, 0, out)
        self.assertIn("still held: skiff-codex's builds, finishes", out)
        self.assertIsNone(self.hold(self.entry(), "skiff"))
        self.assertTrue(self.hold(self.entry(), "skiff-codex"))

    def test_hand_edits_that_do_not_read_hold(self):
        self.plant(json.dumps({"SKIFF": {"off": ["builds", "finishes"], "at": 1}, "skiff": {"off": [], "at": 1}}))
        self.assertIn("lane switch does not read", self.hold(self.entry(), "skiff"))
        self.plant(json.dumps({"skiff": {"off": ["builds", "finishes"], "at": 1,
                                         "lanes": {"builds": {"at": "soon"}, "finishes": {"at": 1}}}}))
        self.assertIn("lane switch does not read", self.hold(self.entry(), "skiff"))
        rc, out = self.cli("on", "skiff", "--lane", "finishes")
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.hold(self.entry(), "skiff"))
        self.assertIsNone(self.hold(self.finish(), "skiff"))
        self.plant(json.dumps({"*": 1}))
        self.fresh()
        self.assertNotIn("*", self.q.switch_footer())

    def test_on_names_a_finishes_lane_its_host_still_holds(self):
        self.cli("off", "skiff", "--lane", "finishes")
        rc, out = self.cli("on", "skiff-codex")
        self.assertIn("still held: finishes by skiff", out)

    # ---- a lease: an off that ends by itself, and the words a program matches its own off by (node-autoscale S3) ----

    MARK = "careen: roll"

    def at(self, minutes):
        """The clock, here and in every cli() after it, MINUTES past the case's first call of this."""
        if not hasattr(self, "t0"):
            self.t0 = self.q.now()
            self.addCleanup(os.environ.pop, "DISPATCH_QUEUE_NOW", None)
        os.environ["DISPATCH_QUEUE_NOW"] = str(self.t0 + 60 * minutes)
        self.fresh()

    def ok(self, *args, **env):
        rc, out = self.cli(*args, **env)
        self.assertEqual(rc, 0, out)
        return out

    def refused(self, *args, code=2, **env):
        """The refusal of ARGS, which wrote nothing."""
        before = self.tip()
        rc, out = self.cli(*args, **env)
        self.assertEqual(rc, code, out)
        self.assertEqual(self.tip(), before)
        return out

    def tip(self):
        return subprocess.run(["git", "--git-dir=%s" % self.bare, "rev-parse", self.q.HOSTS_REF], capture_output=True, text=True).stdout

    def row(self, name="skiff"):
        return json.loads(self.home_file(self.q.SWITCH_FILE))[name]

    def lease(self, *args, **env):
        return self.ok("off", "skiff", "--for", "30m", "--why", self.MARK, *args, **env)

    def held(self, h="skiff"):
        return bool(self.hold(self.entry(), h)), bool(self.hold(self.finish(), h))

    def test_a_lease_holds_until_its_end_and_no_longer(self):
        self.at(0)
        self.assertIn("off (builds, finishes) for 30m", self.lease())
        self.assertEqual({w["until"] for w in self.row()["lanes"].values()}, {self.t0 + 1800})
        self.assertIn("ends in 30 min", self.ok("list"))
        self.at(29)
        self.assertEqual((self.held(), self.held("skiff-codex")), ((True, True), (True, True)))
        self.at(30)
        self.assertEqual((self.held(), self.held("skiff-codex")), ((False, False), (False, False)))
        self.assertIsNone(self.q.switch_off("skiff", "builds"))
        self.at(35)
        self.assertRegex(self.ok("list"), r"skiff +on — builds, finishes: the off ended 5 min ago · by laptop · careen: roll")
        self.assertEqual(json.loads(self.ok("--json"))["hosts"]["skiff"], {"builds": "on", "finishes": "on"})
        self.assertNotIn("skiff (", self.q.switch_footer())

    def test_a_hosts_own_claim_reads_the_end(self):
        self.at(0)
        self.ok("off", "--for", "2h", "--why", self.MARK)   # this host's
        self.at(119)
        self.assertIn("build lane switched off on laptop", self.q.claimable(self.entry(), HOST))
        self.at(120)
        self.assertIsNone(self.q.claimable(self.entry(), HOST))

    def test_a_kept_view_older_than_an_end_is_read_again(self):
        # a sweep claims again long after its first read: the lease it saw end was renewed meanwhile
        self.at(0)
        self.ok("off", "skiff", "--for", "30m", "--why", self.MARK)
        self.at(10)
        for h in ("skiff", "skiff-codex"):
            self.assertIn("switched off", self.q.switch_hold(self.entry(), h))
        kept = dict(self.q._SWITCH)
        self.at(20)
        self.lease()
        self.at(35)
        for h in ("skiff", "skiff-codex"):
            self.q._SWITCH.update(kept)
            self.assertIn("switched off", self.q.switch_hold(self.entry(), h))
            self.q._SWITCH.update(kept)
            self.assertTrue(self.q.switch_off(h, "builds"))
            # an advisory reader fetches nothing: an end the view is too old to know is still a hold
            self.q._SWITCH.update(kept)
            self.assertTrue(self.q.switched_off(h, "builds"))
        self.assertIsNone(self.q.prefer_wait(self.entry(prefer="skiff", put_at=self.q.now()), HOST, self.q.now()))
        # a home that does not answer leaves the end in hand standing, and is asked once
        self.at(51)
        self.q._SWITCH.update(kept)
        with patch.object(self.q, "switch_fetch", side_effect=self.q.Unreachable("away")) as asked:
            self.assertIsNone(self.q.switch_hold(self.entry(), "skiff"))
            self.assertIsNone(self.q.switch_hold(self.entry(), "skiff"))
        self.assertEqual(asked.call_count, 1)

    def test_a_busy_clones_old_copy_is_no_word_on_an_end(self):
        # the lease was renewed since this host last fetched, and another call holds its clone's lock for a while
        import fcntl
        import threading
        self.at(0)
        self.ok("off", "--for", "30m", "--why", self.MARK)
        self.assertTrue(self.hold(self.entry()))
        old = self.tip().strip()
        self.at(25)
        self.ok("off", "--for", "30m", "--why", self.MARK)
        clone = self.q.Hosts(str(self.bare)).clone
        subprocess.run(["git", "--git-dir=%s" % clone, "update-ref", self.q.HOSTS_REF, old], check=True)
        self.at(35)
        self.assertTrue(self.q.switched_off(HOST, "builds"))   # the copy here alone, older than the end it shows
        self.fresh()
        lock = open(self.q.qdir() / "clone.lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
        threading.Timer(2, lock.close).start()
        self.assertIn("switched off", self.q.claimable(self.entry(), HOST))
        self.at(56)
        self.assertIsNone(self.hold(self.entry()))

    def test_a_copy_written_after_an_end_knows_it_came(self):
        self.at(0)
        self.ok("off", "skiff", "--for", "30m", "--why", self.MARK)
        g = ["git", "--git-dir=%s" % self.bare]
        for written, off in ((29, True), (31, False)):   # another host's write of the ref, before the end and after it
            self.at(written)
            c = subprocess.run(g + ["commit-tree", self.q.HOSTS_REF + "^{tree}", "-m", "hosts: buildbox"], capture_output=True, text=True,
                               check=True, env=dict(os.environ, GIT_COMMITTER_DATE="@%d +0000" % self.q.now())).stdout.strip()
            subprocess.run(g + ["update-ref", self.q.HOSTS_REF, c], check=True)
            self.assertEqual(self.q.Hosts(str(self.bare)).fetch(), c)
            self.at(40)
            self.assertEqual(self.q.switched_off("skiff", "builds"), off, written)

    def test_a_retired_host_leaves_the_list_when_its_lease_ends(self):
        self.at(0)
        hs = self.q.Hosts(str(self.bare))
        base = hs.fetch()
        rec = {"retired": True, "at": 1, "who": "t", "why": "gone", "from": HOST}
        self.assertEqual(hs.push(hs.register_commit(base, {"skiff": rec}), base)[0], "ok")
        self.lease()
        self.assertIn("skiff", json.loads(self.ok("--json"))["hosts"])
        self.at(31)
        self.assertEqual(json.loads(self.ok("--json"))["retired"], ["skiff"])

    def test_the_list_tells_two_ends_apart(self):
        self.at(0)
        self.ok("off", "skiff", "--lane", "builds", "--for", "30m", "--why", self.MARK)
        self.ok("off", "skiff", "--lane", "finishes", "--for", "1h", "--why", self.MARK)
        self.assertIn("builds: ends in 30 min, finishes: ends in 60 min", self.ok("list"))
        self.at(70)
        self.assertRegex(self.ok("list"), r"skiff +on — builds: the off ended 40 min ago · by laptop · careen: roll; "
                                          r"finishes: the off ended 10 min ago · by laptop · careen: roll\n")

    def test_an_ended_lease_is_no_lane_to_carry_over(self):
        self.at(0)
        self.lease()
        self.at(31)
        self.ok("off", "skiff", "--lane", "finishes")
        self.assertEqual((self.row()["off"], self.held()), (["finishes"], (False, True)))
        self.at(32)
        self.ok("on", "skiff")
        self.lease()   # ended under any words, a lane is on: the next lease takes it
        self.at(63)
        self.ok("on", "skiff", CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")   # opens nothing another holds
        self.assertEqual(self.row()["off"], [])

    def test_an_end_that_does_not_read_never_comes(self):
        for until in ("soon", None, True, 1.5):
            rec = {"at": 1, "by": "dory", "session": "", "why": self.MARK, "until": until}
            self.plant(json.dumps({"skiff": {"off": ["builds"], "at": 1, "lanes": {"builds": rec}}}))
            self.assertEqual(self.held(), (True, False), until)
            self.assertIn("its end does not read", self.ok("list"))
            self.assertIn("no end", self.refused("off", "skiff", "--for", "30m", "--why", self.MARK))
        self.ok("off", "skiff")   # a person's off is one with no end that reads
        self.assertNotIn("until", self.row()["lanes"]["builds"])

    def test_a_lease_over_an_owners_off_is_refused(self):
        self.ok("off", "skiff", "--lane", "finishes", "--why", "a meeting")
        for lanes in ([], ["--lane", "builds"]):
            self.assertIn("a meeting", self.refused("off", "skiff", "--for", "30m", "--why", self.MARK, *lanes))
        self.assertEqual(self.held(), (False, True))
        self.ok("on", "skiff")
        self.ok("off", "skiff")   # an off that gave no reason is no lease's either
        self.assertIn("no reason given", self.refused("off", "skiff", "--for", "30m", "--why", self.MARK))
        self.ok("off", "skiff", "--why", self.MARK)   # nor one in the lease's own words, with no end
        self.assertIn("with no end", self.refused("off", "skiff", "--for", "30m", "--why", self.MARK))

    def test_an_owners_off_over_a_lease_stands_past_its_end(self):
        for words in ([], ["--why", "a meeting"], ["--why", self.MARK]):
            self.at(0)
            self.ok("on", "skiff")
            self.lease()
            self.at(5)
            self.assertNotIn("already off", self.ok("off", "skiff", *words))
            self.assertEqual([("until" in w, w["why"]) for w in self.row()["lanes"].values()], [(False, (words or [0, ""])[1])] * 2)
            self.refused("off", "skiff", "--for", "30m", "--why", self.MARK)   # the lease is lost: no renewal
            self.assertIn("nothing off under", self.ok("on", "skiff", "--only-why", self.MARK))   # and no lift
            self.at(31)
            self.assertEqual(self.held(), (True, True))
        # one lane alone: the other stays the lease's, and ends with it
        self.at(0)
        self.ok("on", "skiff")
        self.lease()
        self.ok("off", "skiff", "--lane", "builds")
        self.at(31)
        self.assertEqual(self.held(), (True, False))
        self.assertIn("finishes: the off ended 1 min ago", self.ok("list"))

    def test_a_renewal_moves_the_end(self):
        self.at(0)
        self.lease()
        self.at(20)
        self.lease()
        self.at(45)
        self.assertEqual(self.held(), (True, True))
        self.assertIn(self.MARK, self.refused("off", "skiff", "--for", "30m", "--why", "other words"))
        self.at(50)
        self.assertEqual(self.held(), (False, False))
        self.lease()   # late: the lane is on, and taken again
        self.assertEqual(self.held(), (True, True))

    def test_a_failed_proofs_off_has_no_end(self):
        self.at(0)
        self.lease()
        self.ok("off", "skiff", "--only-why", self.MARK)
        self.assertIn("already off", self.ok("off", "skiff", "--only-why", self.MARK))
        self.assertIn("with no end", self.refused("off", "skiff", "--for", "30m", "--why", self.MARK))
        self.at(24 * 60)
        self.assertEqual(self.held(), (True, True))
        self.ok("on", "skiff", "--only-why", self.MARK)
        self.assertEqual(self.held(), (False, False))
        self.lease()   # and one written after the lease ran out
        self.at(25 * 60)
        self.ok("off", "skiff", "--only-why", self.MARK)
        self.at(48 * 60)
        self.assertEqual(self.held(), (True, True))

    def test_a_persons_bare_off_over_a_failed_proofs_off_is_theirs(self):
        self.lease()
        self.ok("off", "skiff", "--only-why", self.MARK)
        self.assertNotIn("already off", self.ok("off", "skiff"))
        self.assertIn("nothing off under those words", self.ok("on", "skiff", "--only-why", self.MARK))
        self.assertEqual(self.held(), (True, True))
        self.assertIn("already off", self.ok("off", "skiff"))

    def test_a_failed_proof_after_a_persons_off_leaves_it(self):
        self.lease()
        self.ok("off", "skiff", "--lane", "builds", "--why", "a meeting")
        self.assertIn("a meeting", self.refused("off", "skiff", "--only-why", self.MARK))
        self.ok("off", "skiff", "--only-why", self.MARK, "--lane", "finishes")   # the lane still the lease's own
        row = self.row()["lanes"]
        self.assertEqual((row["builds"]["why"], row["finishes"]["why"], "until" in row["finishes"]), ("a meeting", self.MARK, False))
        out = self.ok("on", "skiff", "--only-why", self.MARK)
        self.assertIn("skiff: on (finishes); still held: builds by skiff", out)
        self.assertEqual(self.held(), (True, False))
        self.assertIn("nothing off under those words", self.ok("on", "skiff", "--only-why", self.MARK))

    def test_a_lease_and_a_builder_rows_own_off(self):
        self.ok("off", "skiff-codex", "--why", "a meeting")
        self.assertIn("skiff-codex's builds: a meeting", self.refused("off", "skiff", "--for", "30m", "--why", self.MARK))
        self.ok("on", "skiff-codex")
        self.lease()
        self.assertEqual(self.held("skiff-codex"), (True, True))
        self.ok("off", "skiff-codex", "--why", "a meeting")   # in the middle of the roll: the lease goes on
        self.lease()
        self.ok("off", "skiff", "--only-why", self.MARK)
        self.assertIn("still held: skiff-codex's builds, finishes", self.ok("on", "skiff", "--only-why", self.MARK))
        self.assertEqual((self.held(), self.held("skiff-codex")), ((False, False), (True, True)))
        self.ok("off", "skiff", "--why", "a meeting")   # and a row's own lease meets its host's off
        self.ok("on", "skiff-antigravity")
        self.assertIn("skiff's builds", self.refused("off", "skiff-antigravity", "--for", "30m", "--why", self.MARK))

    def test_a_reader_and_a_writer_older_than_leases(self):
        self.at(0)
        self.lease()
        self.at(31)
        # the older reader's whole test of a lane: the entry reads, and the lane is in `off`. It holds past the end
        rows, bad = self.q.switch_rows(json.loads(self.home_file(self.q.SWITCH_FILE)))
        self.assertEqual((bad, "until" in rows["skiff"], rows["skiff"]["off"]), (set(), False, ["builds", "finishes"]))
        self.ok("on", "skiff", "--only-why", self.MARK)   # so an on over an ended lease is written, for that reader
        self.assertEqual(self.row()["off"], [])
        # the older writer carries a lane it does not name over as its record stands
        self.at(0)
        self.lease("--lane", "builds")
        self.assertEqual(self.q.lane_who(self.row(), "builds")["until"], self.t0 + 1800)
        self.ok("off", "skiff", "--lane", "finishes")
        self.assertEqual(self.row()["lanes"]["builds"]["until"], self.t0 + 1800)

    def test_an_unattended_run_ends_no_lease_by_an_off_and_an_on(self):
        u = dict(CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID="s-1")
        self.at(0)
        self.lease()
        self.refused("on", "skiff", "--only-why", self.MARK, **u)
        nobody = dict(CLAUDE_UNATTENDED="dispatch", CLAUDE_CODE_SESSION_ID=None)   # it could not renew or lift its own
        self.assertIn("no session id", self.refused("off", "buildbox", "--for", "30m", "--why", self.MARK, **nobody))
        self.assertIn("another session", self.refused("off", "skiff", "--for", "9h", "--why", self.MARK, **u))
        self.ok("off", "skiff", **u)   # any plain off drops the end
        self.refused("on", "skiff", **u)
        self.at(31)
        self.assertEqual(self.held(), (True, True))
        self.ok("on", "skiff")
        self.lease(**u)   # its own lease it renews, takes over and opens
        self.lease(**u)
        self.ok("off", "skiff", **u)
        self.ok("on", "skiff", **u)
        self.assertEqual(self.held(), (False, False))

    def test_marked_words_that_do_not_read_write_nothing(self):
        for args in (("off", "skiff", "--for", "30m"), ("off", "skiff", "--for", "30m", "--why", " "),
                     ("off", "skiff", "--for", "0m", "--why", "x"), ("off", "skiff", "--for", "30", "--why", "x"),
                     ("off", "skiff", "--for", "", "--why", "x"), ("off", "skiff", "--for", "30m", "--why", "x" * 201),
                     ("off", "skiff", "--for", "30m", "--only-why", "x"), ("off", "skiff", "--only-why", ""),
                     ("off", "skiff", "--only-why", "x", "--why", "y"), ("on", "skiff", "--only-why", ""),
                     ("on", "skiff", "--for", "30m"), ("list", "--only-why", "x"), ("list", "--for", "30m")):
            self.refused(*args)
        self.plant("{not json")   # a torn file is the owner's to rewrite, an entry that does not read too
        for args in (("off", "--for", "30m", "--why", "x"), ("off", "--only-why", "x"), ("on", "--only-why", "x")):
            self.assertIn("does not read", self.refused(args[0], "skiff", *args[1:], code=4))
        self.plant(json.dumps({"skiff": {"off": "builds", "at": 1}}))
        self.assertIn("does not read", self.refused("off", "skiff", "--for", "30m", "--why", "x"))
        self.assertIn("does not read", self.refused("off", "skiff", "--only-why", "x"))
        self.assertIn("still held", self.ok("on", "skiff", "--only-why", "x"))

    def test_a_marked_off_is_judged_on_the_tip_it_replaces(self):
        # a person's off lands between the lease's read and its push: the retry meets it
        real, args = self.q.Hosts.push, dict(switch_verb="off", name="skiff", lane=None, why=self.MARK, lease="30m", only_why=None, json=False)

        def raced(hs, commit, base):
            self.q.Hosts.push = real
            self.ok("off", "skiff", "--why", "a meeting")
            return real(hs, commit, base)
        self.q.Hosts.push = raced
        try:
            with self.assertRaises(self.q.Refused) as cm:
                self.q.cmd_switch(type("A", (), args)(), None)
        finally:
            self.q.Hosts.push = real
        self.assertIn("a meeting", str(cm.exception))
        self.assertEqual({w["why"] for w in self.row()["lanes"].values()}, {"a meeting"})


class SweepCleanup(unittest.TestCase):
    def run_writer(self, seconds):
        """Clean up beside a writer that works for `seconds`, on a fake clock: a real child and real seconds
        fail on a loaded runner whose stall lands between the last write and the last removal."""
        scratch = SweepDirectory()
        path = Path(scratch.name)
        self.addCleanup(shutil.rmtree, path, ignore_errors=True)
        clock = SimpleNamespace(now=100.0, removals=0)

        def write():
            if clock.now < 100 + seconds:
                path.mkdir(exist_ok=True)
                (path / "late").touch()

        def rmtree(name):
            shutil.rmtree(name)
            clock.removals += 1
            if clock.removals == 1:  # a file added between scandir and rmdir
                write()
                raise OSError(errno.ENOTEMPTY, "Directory not empty", name)

        def sleep(length):
            write()  # the folder comes back after a removal that worked
            clock.now += length

        errors = io.StringIO()
        case = unittest.FunctionTestCase(lambda: None)
        case.addCleanup(scratch.cleanup)
        with patch.object(sweep_directory, "time", SimpleNamespace(monotonic=lambda: clock.now, sleep=sleep)), \
                patch.object(sweep_directory, "shutil", SimpleNamespace(rmtree=rmtree)), \
                patch.object(sys, "stderr", errors):
            result = case.run()
        self.assertTrue(result.wasSuccessful(), result.errors)
        self.assertEqual(clock.now, 103)  # the whole three seconds, never more
        return path, errors.getvalue()

    def test_cleanup_retries_until_the_writer_finishes(self):
        path, warning = self.run_writer(1)
        self.assertFalse(path.exists())
        self.assertEqual(warning, "")

    def test_cleanup_reports_one_leftover_when_the_writer_outlasts_it(self):
        path, warning = self.run_writer(30)
        self.assertTrue((path / "late").exists())
        self.assertEqual(warning.splitlines(), [f"Sweep cleanup left {path} behind"])

    def test_cleanup_preserves_an_assertion_failure(self):
        scratch = SweepDirectory()
        case = unittest.FunctionTestCase(lambda: self.fail("failed in the body"))
        case.addCleanup(scratch.cleanup)
        result = case.run()
        self.assertEqual(len(result.failures), 1)
        self.assertIn("failed in the body", result.failures[0][1])
        self.assertFalse(Path(scratch.name).exists())


if __name__ == "__main__":
    unittest.main(verbosity=1)
