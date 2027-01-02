#!/usr/bin/env python3
"""Builder kicks: a node's ssh road and local sudo relay, with no real ssh, sudo or user manager.
Run by test_queue.sh; every config read and receiver exec uses a scratch folder or a mock.
Peer row readers: modules/helm/bin/stalls.py, modules/helm/bin/stalls_tick.py,
modules/plumb/bin/day-report, modules/lighthouse/bin/account-tokens, modules/tailscale-rig/bin/tailscale-rig.
"""
import argparse
import datetime as dt
from contextlib import ExitStack, redirect_stdout
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class BuilderKick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        os.environ.update(HOME=cls.tmp.name, REGATTA_CONFIG=cls.tmp.name)
        loader = importlib.machinery.SourceFileLoader("builder_kick_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)
        cls.k = cls.q.kl()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name)
        self.cfg = self.base / "config"
        self.cfg.mkdir()
        self.env = patch.dict(os.environ, HOME=str(self.base), REGATTA_CONFIG=str(self.cfg),
                              DISPATCH_HOST="buildbox-agent")
        self.env.start()
        os.environ.pop("DISPATCH_SUDO", None)   # the suites' stand-in; these cases judge the default
        self.addCleanup(self.env.stop)
        self.q.common.CONFIG = self.cfg
        self.write("wharf-runs/kick-roads", "buildbox-agent:ssh\n")
        self.write("wharf-runs/kick-ssh", "buildbox-agent:buildbox-ssh\n")
        self.pl = {"kick": 1, "from": "laptop", "full": ["laptop"]}

    def write(self, key, value):
        p = self.cfg / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value)

    def test_builder_ssh_uses_parent_but_shared_alias_reader_does_not(self):
        for suffix, vendor in (("-gpt", "codex"), ("-codex", "codex"),
                               ("-agy", "antigravity"), ("-antigravity", "antigravity")):
            peer = "buildbox-agent" + suffix
            self.assertEqual(self.k.roads_for(peer, "laptop"), (["ssh"], "derived"))
            self.assertTrue(self.k.reached(peer))
            self.assertIsNone(self.k.ssh_alias(peer))   # hail and placement gain no builder login
            with patch.object(self.k.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
                self.assertTrue(self.k.road_ssh(peer, self.pl)[0])
            args = run.call_args.args[0]
            self.assertEqual(args[-2], "buildbox-ssh")
            self.assertIn('--claim --full laptop --from laptop', args[-1])
            self.assertNotIn(vendor, args[-1])   # no login or special payload sent over ssh

    def load_reader(self, module, tool):
        path = self.root / "modules" / module / "bin" / tool
        if not path.is_file():
            self.skipTest("optional reader is not installed: %s/%s" % (module, tool))
        return self.q.common.load_source("short_rows_" + tool.replace("-", "_"), str(path))

    def node_script(self):
        path = self.bin.parent / "node/node-up.py"
        if not path.is_file():
            self.skipTest("node setup is not published or installed here")
        return path

    def test_core_builder_rows(self):
        c = self.q.common
        for vendor, suffix, old in (("codex", "-gpt", "-codex"), ("antigravity", "-agy", "-antigravity"),
                                    ("claude", "-cc", "-cc")):
            self.assertEqual(c.builder_row("buildbox", vendor), "buildbox" + suffix)
            for s in (suffix, old):
                self.assertEqual(c.split_builder_row("buildbox" + s), ("buildbox", vendor))
                self.assertEqual(self.q.switch_base("buildbox" + s), "buildbox")
        for plain in ("codex", "antigravity", "claude", "mycodex", "gpt", "agy", "cc", "buildbox-codex-extra"):
            self.assertEqual(c.split_builder_row(plain), (plain, None))
            self.assertIsNone(self.q.switch_base(plain))
        self.assertEqual(c.split_builder_row("buildbox-gpt-agy"), ("buildbox-gpt", "antigravity"))

    def test_shared_slot_discovery_reserves_for_both_generations(self):
        q = self.q
        peer_row = q.rc_mod().peer_row   # the real one: share_peers and peer_cap name a peer's row through it
        share = self.base / "slots"
        share.mkdir()
        for vendor, feature, suffix in (("codex", "codex", "-gpt"), ("codex", "codex", "-codex"),
                                         ("antigravity", "agy", "-agy"), ("antigravity", "agy", "-antigravity")):
            (share / vendor).mkdir(exist_ok=True)
            row = "buildbox" + suffix
            pub = {"cap": 1, "slots": 0}

            def read_peer(folder, name):
                if name != vendor:
                    raise KeyError(name)
                return 1234, pub

            m = SimpleNamespace(slot_share=lambda: str(share), _me=lambda: "acct-owner", read_peer=read_peer,
                                fresh=lambda data: True, shared_cap=lambda cap: cap, builder_total=lambda: None,
                                builder_refusal=lambda: None, own_cap=lambda host: None, peer_row=peer_row)
            spec = q.common.BUILDER_ROWS[vendor]
            other_row = next("buildbox" + s for s in (spec["suffix"], *spec["legacy"]) if s != suffix)
            # bound: no binding, one to the row the features name, or (mid-move: fleet-ssh is per host and edited by
            # hand) one to the other generation's row, which must not take the reservation from the features' row
            for bound, cap_row in ((None, None), (row, None), (None, other_row), (other_row, None)):
                with self.subTest(row=row, bound=bound, cap_row=cap_row):
                    self.write("regatta/fleet-ssh", bound + ":" + vendor + "@localhost\n" if bound else "")
                    self.write("wharf-runs/features", row + ":" + feature + "\n")
                    # During a move the cap can name the other generation; reservations must still use the
                    # feature-bearing row, or peer_taker refuses it and the owner consumes the builder's slot.
                    self.write("wharf-runs/run-cap", "buildbox:3\n" + (cap_row + ":2\n" if cap_row else ""))
                    peer_entry = {"state": "queued", "kind": "build", "repo": "shop", "needs": [feature],
                                  "branch": "claude/fixture/2026-12-15-peer", "at": 1}
                    own = dict(peer_entry, branch="claude/fixture/2026-12-15-own", needs=[], at=2)
                    fleet = object.__new__(q.Fleet)
                    fleet.name, fleet.retirements = "fleet", {}
                    fleet.view = lambda: ({"peer": peer_entry, "own": own}, None)
                    ctx = SimpleNamespace(cap=1, launchctl="fixture-launchctl")
                    fixed = {"rc_mod": m, "only_here": [], "host_name": "buildbox", "stores": [fleet],
                             "claims_here": True, "dark_wake": False, "records": [], "store_blame": None,
                             "start_floors": {}, "lift_ranks": {}, "headroom_refuses": None, "busy": 0,
                             "after_holds": False, "own_proof": None, "own_agy_refusal": None, "now": 10000,
                             "peer_holds_read": {}, "peer_holds_write": True, "switched_off": False,
                             "claims_dir": self.base / "claims", "repo_path": self.base / "shop",
                             "start_lock": object(), "start_unlock": None, "event": None, "release_passed": None}
                    with ExitStack() as stack:
                        mocks = {name: stack.enter_context(patch.object(q, name, return_value=value))
                                 for name, value in fixed.items()}
                        stack.enter_context(patch.object(q, "rank", side_effect=lambda e, *a, **kw: (0, 1, e["at"], 0, "")))
                        stack.enter_context(patch.object(q, "claimable", side_effect=lambda e, h, **kw:
                            "buildbox lacks " + feature if h == "buildbox" and e["needs"] else None))
                        self.assertEqual(set(q.share_peers("buildbox")), {row})
                        self.assertEqual(q.peer_taker(peer_entry, "buildbox", q.share_peers("buildbox")), row)
                        self.assertEqual(q._claim(ctx), [])
                    self.assertIn("a slot kept for " + row, ctx.no_room)
                    self.assertEqual(set(mocks["peer_holds_write"].call_args.args[0]), {row})

    def test_shared_slot_local_binding_selects_custom_row_once(self):
        share = self.base / "slots"
        (share / "codex").mkdir(parents=True)
        self.write("regatta/fleet-ssh", "custom-row:codex@localhost\n")
        self.write("wharf-runs/features", "custom-row:codex\nbuildbox-gpt:codex\nbuildbox-codex:codex\n")
        m = SimpleNamespace(slot_share=lambda: str(share), _me=lambda: "acct-owner",
                            read_peer=lambda *args: (1234, {"cap": 1, "slots": 0}), fresh=lambda data: True,
                            peer_row=self.q.rc_mod().peer_row)
        with patch.object(self.q, "rc_mod", return_value=m), patch.object(self.q, "only_here", return_value=[]):
            self.assertEqual(set(self.q.share_peers("buildbox")), {"custom-row"})

    def test_peer_cap_and_slot_starts_read_both_generations(self):
        rc = self.q.rc_mod()
        self.write("regatta/fleet-ssh", "")
        self.write("wharf-runs/features", "")
        with patch.dict(os.environ, DISPATCH_HOST="buildbox"):
            # no binding: the owner's run-cap row for the builder, short or legacy, is the one read
            for caps, want in (("buildbox:3\nbuildbox-gpt:5\n", 5), ("buildbox:3\nbuildbox-codex:4\n", 4),
                               ("buildbox:3\n", 3)):
                self.write("wharf-runs/run-cap", caps)
                with self.subTest(caps=caps):
                    self.assertEqual(rc.peer_cap("codex"), want)
            self.write("wharf-runs/run-cap", "buildbox:3\n")
            self.assertEqual(rc.peer_row("antigravity"), "buildbox-agy")
            self.assertEqual(rc.peer_row("antigravity", feats={"buildbox-antigravity": {"agy"}}), "buildbox-antigravity")
            self.assertEqual(rc.peer_row("someone"), "buildbox-someone")
            # mid-move, run-cap naming the new row while the features still grant the legacy one: the reservation keys
            # the row the features name (peer_taker judges that line), the cap road the run-cap's row
            self.write("wharf-runs/run-cap", "buildbox:3\nbuildbox-gpt:2\n")
            self.assertEqual(rc.peer_row("codex", feats={"buildbox-codex": {"codex"}}), "buildbox-codex")
            self.assertEqual(rc.peer_row("codex"), "buildbox-gpt")
            self.assertEqual(rc.peer_cap("codex"), 2)
            self.write("wharf-runs/run-cap", "buildbox:3\n")
            self.write("regatta/fleet-ssh", "custom-row:\ncodex@localhost\n")   # one word per line, the overlay's form
            self.assertEqual(rc.peer_row("codex"), "custom-row")
        # a builder still claiming under its legacy row starts the slot kept under its short one, and the reverse
        names = set(self.q.peer_names("buildbox-codex", "buildbox"))
        self.assertEqual(names, {"buildbox-codex", "buildbox-gpt"})
        self.assertEqual(set(self.q.peer_names("buildbox-agy", "buildbox")), {"buildbox-agy", "buildbox-antigravity"})
        self.assertEqual(self.q.peer_names("buildbox-other", "buildbox"), ["buildbox-other"])
        rec = {"buildbox-gpt": {"since": 100, "kept_at": 100}}
        started = {n: 150 for n in self.q.peer_names("buildbox-codex", "buildbox")}
        self.assertEqual(self.q.peer_holds_settle(rec, set(), {"buildbox-gpt"}, started, 200), {})

    def test_custom_peer_start_resets_reservation_grace(self):
        q = self.q
        share = self.base / "slots"
        (share / "codex").mkdir(parents=True)
        self.write("regatta/fleet-ssh", "custom-row:codex@localhost\n")
        self.write("wharf-runs/features", "custom-row:codex\n")
        m = SimpleNamespace(slot_share=lambda: str(share), _me=lambda: "acct-owner",
                            read_peer=lambda *args: (1234, {"cap": 1, "slots": 0}), fresh=lambda data: True,
                            shared_cap=lambda cap: cap, builder_total=lambda: None, builder_refusal=lambda: None, own_cap=lambda host: None,
                            peer_row=q.rc_mod().peer_row)
        t = 10000
        rec = {"custom-row": {"since": t - q.PEER_GRACE, "kept_at": t - 1}}
        queued = {"state": "queued", "kind": "build", "repo": "shop", "needs": ["codex"],
                  "branch": "claude/fixture/2026-12-17-pending", "at": 1}
        started = dict(queued, state="running", claimed_by="custom-row", claimed_at=t - 5,
                       branch="claude/fixture/2026-12-17-started")
        own = dict(queued, needs=[], at=2, branch="claude/fixture/2026-12-17-owner")
        fleet = object.__new__(q.Fleet)
        fleet.name, fleet.retirements = "fleet", {}
        for first in (True, False):
            with self.subTest(started_first=first):
                entries = [("started", started), ("pending", queued), ("own", own)]
                fleet.view = lambda: (dict(entries if first else reversed(entries)), None)
                fixed = {"rc_mod": m, "only_here": [], "host_name": "buildbox", "stores": [fleet],
                         "claims_here": True, "dark_wake": False, "records": [], "store_blame": None,
                         "start_floors": {}, "lift_ranks": {}, "headroom_refuses": None, "busy": 1,
                         "after_holds": False, "own_proof": None, "own_agy_refusal": None, "now": t,
                         "peer_holds_read": rec, "peer_holds_write": True, "switched_off": False,
                         "claims_dir": self.base / "claims", "repo_path": self.base / "shop",
                         "start_lock": object(), "start_unlock": None, "event": None, "release_passed": None}

                def claimable(entry, host, **kwargs):
                    if entry["state"] != "queued":
                        return "already running"
                    return "buildbox lacks codex" if host == "buildbox" and entry["needs"] else None

                with ExitStack() as stack:
                    mocks = {name: stack.enter_context(patch.object(q, name, return_value=value))
                             for name, value in fixed.items()}
                    stack.enter_context(patch.object(q, "rank", side_effect=lambda e, *a, **kw: (0, 1, e["at"], 0, "")))
                    stack.enter_context(patch.object(q, "claimable", side_effect=claimable))
                    self.assertEqual(set(q.share_peers("buildbox")), {"custom-row"})
                    self.assertEqual(q._claim(SimpleNamespace(cap=1, launchctl="fixture-launchctl")), [])
                # A recent start clears the old grace at its boundary instead of lapsing the peer for an hour.
                self.assertEqual(mocks["peer_holds_write"].call_args.args[0], {})

    def test_absent_node_builder_withdraws_all_its_rows(self):
        node = self.q.common.load_source("short_rows_absent_node", str(self.node_script()))
        for vendor, feature in (("codex", "codex"), ("antigravity", "agy")):
            spec = self.q.common.BUILDER_ROWS[vendor]
            rows = ["buildbox-agent" + suffix for suffix in (spec["suffix"], *spec["legacy"])]
            for built in (False, True):
                with self.subTest(vendor=vendor, built=built):
                    self.write("wharf-runs/features", "\n".join(r + ":" + feature + ",chrome" for r in
                               rows + ["custom-row", "remote-row"]))
                    self.write("regatta/fleet-ssh", "custom-row:" + vendor + "@localhost\nremote-row:" + vendor + "@peer\n")
                    with patch.object(node, "CFG", self.cfg), patch.object(node, "HOME", self.base), \
                            patch.object(node, "on_linux", return_value=True), \
                            patch.object(node, "getent", return_value=[]), patch.object(node, "as_root") as root, \
                            patch.object(node, "say"):
                        node.step_builder_host(vendor, "buildbox-agent", built)
                    root.assert_not_called()
                    for row in rows + ["custom-row"]:
                        self.assertEqual(self.q.features().get(row), {"chrome"})
                    self.assertEqual(self.q.features().get("remote-row"), {feature, "chrome"})

    def test_node_builder_cleanup_uses_complete_uncommented_bindings(self):
        node = self.q.common.load_source("short_rows_binding_node", str(self.node_script()))
        bindings = (
            "# remote-row:{v}@localhost\nremote-row:remote-alias\n",
            "other-row:remote-alias # remote-row:{v}@localhost\nremote-row:remote-alias\n",
            "( remote-row:{v}@localhost\nremote-row:remote-alias\n",
            "other-row:remote-alias ( remote-row:{v}@localhost\nremote-row:remote-alias\n",
            "remote-row:{v}@localhost extra\n",
            "remote-row:\n{v}@localhost\nextra\n",
            "remote-row:{v}@localhost#note\n",
            "remote-row:{v}@localhost-other\n",
            "remote-row:{v}@localhost :extra\n",
            "remote-row:{v}@localhost invalid#row:value\n",
            "remote-row:{v}@localhost invalid(row:value\n",
            "remote-row:{v}@peer\n",
            "custom-row:{v}@localhost\n",
            "custom-row: {v}@localhost\n",
            "custom-row:\n{v}@localhost\n",
            "custom-row:{v}@localhost # trailing note\n",
            "custom-row:{v}@localhost ( trailing note\n",
            "other-row:remote-alias CUSTOM-ROW:{v}@localhost\n",
        )
        for vendor, feature in (("codex", "codex"), ("antigravity", "agy")):
            spec = self.q.common.BUILDER_ROWS[vendor]
            standard = {"buildbox-agent" + suffix for suffix in (spec["suffix"], *spec["legacy"])}
            rows = standard | {"custom-row", "remote-row", "other-row"}
            for template in bindings:
                text = template.format(v=vendor)
                with self.subTest(vendor=vendor, bindings=text):
                    self.write("regatta/fleet-ssh", text)
                    self.write("wharf-runs/features", "".join(row + ":" + feature + ",chrome\n" for row in sorted(rows)))
                    owned = standard | {row for row, alias in self.q.common.config_entries(text.splitlines())
                                        if row and alias == vendor + "@localhost"}
                    with patch.object(node, "CFG", self.cfg), patch.object(node, "HOME", self.base), \
                            patch.object(node, "on_linux", return_value=True), \
                            patch.object(node, "getent", return_value=[]), patch.object(node, "as_root") as root, \
                            patch.object(node, "say"):
                        node.step_builder_host(vendor, "buildbox-agent", False)
                        self.assertEqual(node.builder_rows_of(vendor, "buildbox-agent"), owned)
                    root.assert_not_called()
                    features = self.q.features()
                    for row in rows:
                        self.assertEqual(features.get(row), {"chrome"} if row in owned else {feature, "chrome"}, row)

    def test_failed_node_row_probe_withdraws_installed_grants(self):
        node = self.q.common.load_source("short_rows_failed_node", str(self.node_script()))
        for vendor, feature, suffix in (("codex", "codex", "-gpt"), ("antigravity", "agy", "-agy")):
            builder = self.base / vendor
            own_feature = builder / ".config/regatta/wharf-runs/features"
            own_feature.parent.mkdir(parents=True)
            short, old = "buildbox-agent" + suffix, "buildbox-agent-" + vendor
            for built in (False, True):
                own_feature.write_text(old + ":" + feature + "\n")
                self.write("wharf-runs/features", "\n".join(r + ":" + feature + ",chrome" for r in
                           (short, old, "custom-row", "other-row")))
                self.write("regatta/fleet-ssh", "custom-row:" + vendor + "@localhost\nother-row:" + vendor + "@peer\n")

                def root(*args, **kwargs):
                    if args[0] == "python3":
                        return SimpleNamespace(returncode=1, stdout="other-row", stderr="unreadable")
                    self.assertEqual(args, ("rm", "-f", str(own_feature)))
                    self.assertEqual(kwargs["user"], vendor)
                    own_feature.unlink()
                    return SimpleNamespace(returncode=0)

                with patch.object(node, "CFG", self.cfg), patch.object(node, "on_linux", return_value=True), \
                        patch.object(node, "getent", return_value=[[vendor, "x", "1234", "1234", "", str(builder)]]), \
                        patch.object(node, "as_root", side_effect=root), patch.object(node, "say"):
                    node.step_builder_host(vendor, "buildbox-agent", built)
                self.assertFalse(own_feature.exists())
                for row in (short, old, "custom-row"):
                    self.assertNotIn(feature, self.q.features().get(row, set()))
                    self.assertIn("chrome", self.q.features().get(row, set()))
                self.assertIn("other-row:" + feature + ",chrome", (self.cfg / "wharf-runs/features").read_text())

    def test_readers_accept_both_generations(self):
        berth = self.load_reader("wharf-runs", "berth")
        rig = self.load_reader("tailscale-rig", "tailscale-rig")
        day = self.load_reader("plumb", "day-report")
        stalls = self.load_reader("helm", "stalls.py")
        tick = self.load_reader("helm", "stalls_tick.py")
        rows = ["buildbox" + s for s in ("-gpt", "-codex", "-agy", "-antigravity", "-cc")]
        self.write("lighthouse/hosts", "buildbox\n" + "\n".join(rows))
        with patch.object(berth, "_ref_hosts", return_value=([], set(), [])), \
                patch.object(berth, "_ref_held", return_value=False):
            self.assertEqual(berth.fleet_hosts("buildbox"), ["buildbox"])
            self.assertEqual(set(berth.fleet_hosts("buildbox", builders=True)), set(rows + ["buildbox"]))
        for row in rows:
            self.assertEqual(rig.builder_base(row), "buildbox")
            drift_rows, _, drift = rig.compute_drift(
                {"buildbox": {"tailnet": {"id": "n1"}}, row: {}}, {},
                [{"id": "n1", "host": "buildbox", "label": "buildbox", "os": "linux", "expiry": None}],
                dt.datetime.now(dt.timezone.utc))
            self.assertFalse(drift)
            self.assertEqual(dict(drift_rows)["fleet machines (rows less builder rows)"], ["buildbox"])
            self.assertEqual(day.name_forms(row), {"buildbox", row})
            self.assertIn(row, stalls._owned("buildbox"))
            self.assertIn(row, tick._owned_hosts("buildbox"))
            self.assertEqual(stalls._card_owner({"from": row}, {"buildbox"}), "buildbox")
        self.write("wharf-runs/ssh", "")
        self.write("regatta/fleet-ssh", "\n".join(row + ":codex@localhost" for row in rows)
                   + "\notherbox-gpt:codex@localhost\n")
        with patch.dict(os.environ), patch.object(stalls.helmlib, "host", return_value="buildbox"):
            os.environ.pop("STALLS_PEERS", None)
            self.assertEqual(set(stalls.peers()), set(rows))
        # The agy confinement filter must drop either suffix, while keeping this builder's own row.
        reg = {"repos": {"shop": {}}, "scopes": {"open": {"repos": ["shop"]}}}
        with patch.object(berth, "fleet_hosts", return_value=rows), \
                patch.object(berth, "antigravity_takes", return_value=False), \
                patch.object(berth.common, "read_registry", return_value=(reg, False)):

            order, _ = berth.candidates("shop", me="buildbox-gpt")
            self.assertEqual(order, ["buildbox-gpt", "buildbox-codex", "buildbox-cc"])
            # an agy row stays only for itself judging itself (main's rule: ME and here() alike), in either generation
            for own, other in (("buildbox-agy", "buildbox-antigravity"), ("buildbox-antigravity", "buildbox-agy")):
                with patch.dict(os.environ, BERTH_HOST=own):
                    order, _ = berth.candidates("shop", me=own)
                self.assertIn(own, order)
                self.assertNotIn(other, order)
            order, _ = berth.candidates("shop", me="buildbox-agy")   # judged by another host: no self-vouching
            self.assertNotIn("buildbox-agy", order)

    def test_token_targets_keep_node_fence_for_both_suffixes(self):
        tokens = self.load_reader("lighthouse", "account-tokens")
        self.write("wharf-runs/nodes/buildbox/name", "buildbox-agent\n")
        self.write("wharf-runs/nodes/buildbox/logins", "acct-seat\n")
        rows = ["buildbox-agent" + s for s in ("-gpt", "-codex", "-agy", "-antigravity")]
        self.write("regatta/fleet-ssh", "\n".join(row + ":" + (
            "codex" if row.endswith(("-gpt", "-codex")) else "antigravity") + "@localhost" for row in rows))
        with patch.object(tokens, "CONFIG", self.cfg), patch.object(tokens, "this_host", return_value="laptop"):
            got = {row[0]: row[3] for row in tokens.discover_targets()}
        self.assertEqual({r: got[r] for r in rows}, {r: {"acct-seat"} for r in rows})
        for row in rows:
            vendor = "codex" if row.endswith(("-gpt", "-codex")) else "antigravity"
            self.assertTrue(tokens.login_road.token_host_skipped(
                {"token_skip_hosts": ["buildbox"]}, self.cfg, row, "builder-" + vendor))

    def test_node_setup_uses_table_and_keeps_installed_row(self):
        node = self.q.common.load_source("short_rows_node_up", str(self.node_script()))
        self.assertEqual(node.builder_row(" buildbox-agent ", "codex"), "buildbox-agent-gpt")
        self.assertTrue({"buildbox-agent-codex", "buildbox-agent-gpt", "buildbox-agent-agy",
                         "buildbox-agent-antigravity", "buildbox-agent-cc"} <= node.own_rows("buildbox-agent"))
        # The ssh bundle carries this same table, in the login road's source, before the receiver has a core checkout.
        road = Path(self.q.common.__file__).with_name("login_road.py").read_text(encoding="utf-8")
        with patch.dict(node.__dict__, LOGIN_ROAD_SOURCE=road), \
                patch.object(node, "core", side_effect=AssertionError("no receiver checkout")):
            node.__dict__.pop("_LOGIN_ROAD", None)
            self.assertEqual(node.builder_row("buildbox-agent", "antigravity"), "buildbox-agent-agy")
            self.assertEqual(node.builder_rows(), self.q.common.BUILDER_ROWS)
        cfg = self.base / ".config/regatta/wharf-runs"
        cfg.mkdir(parents=True)

        def read_row(*args, **kwargs):
            return subprocess.run([sys.executable] + list(args[1:]), env=dict(os.environ, HOME=str(self.base)),
                                  capture_output=True, text=True, timeout=5)

        node_cfg = self.base / "node-config"
        (node_cfg / "regatta").mkdir(parents=True)
        (node_cfg / "regatta/fleet-ssh").write_text("custom-builder:codex@localhost\n")
        for form in ("custom-builder:codex@localhost\n", "custom-builder: codex@localhost\n",
                     "custom-builder:\ncodex@localhost\n"):   # inline, spaced, and one word per line (the core's rule)
            (node_cfg / "regatta/fleet-ssh").write_text(form)
            with patch.object(node, "CFG", node_cfg):
                self.assertIn("custom-builder", node.builder_rows_of("codex", "buildbox-agent"), form)
        (node_cfg / "regatta/fleet-ssh").write_text("other:\nantigravity@localhost\ncustom-builder:codex@peer\n")
        with patch.object(node, "CFG", node_cfg):
            self.assertEqual(node.builder_rows_of("codex", "buildbox-agent"), {"buildbox-agent-gpt", "buildbox-agent-codex"})
        (node_cfg / "regatta/fleet-ssh").write_text("custom-builder:codex@localhost\n")
        for row in ("buildbox-agent-codex", "buildbox-agent-gpt", "custom-builder"):
            (cfg / "host").write_text(row + "\n")
            with patch.object(node, "getent", return_value=[["codex"]]), \
                    patch.object(node, "CFG", node_cfg), \
                    patch.object(node, "on_linux", return_value=True), \
                    patch.object(node, "as_root", side_effect=read_row), \
                    patch.object(node.os, "access", return_value=True), \
                    patch.object(node, "say"), patch.object(node, "builder_feature_off") as off:
                node.step_builder_host("codex", "buildbox-agent", False)
            off.assert_called_once_with(row, "step 8 failed above", "codex")
        # a row the builder writes that neither the table nor the node's binding gives it (the node's own row, another
        # vendor's) never chooses a features line: read as one that does not read, the canonical rows withdrawn
        (node_cfg / "regatta/fleet-ssh").write_text("")
        for row in ("buildbox-agent", "buildbox-agent-agy", "custom-builder"):
            (cfg / "host").write_text(row + "\n")
            with patch.object(node, "getent", return_value=[["codex"]]), \
                    patch.object(node, "CFG", node_cfg), \
                    patch.object(node, "on_linux", return_value=True), \
                    patch.object(node, "as_root", side_effect=read_row), \
                    patch.object(node, "say") as said, patch.object(node, "write_features") as wf, \
                    patch.object(node, "builder_feature_off") as off:
                node.step_builder_host("codex", "buildbox-agent", True)
            off.assert_called_once_with("buildbox-agent-gpt", "the builder's existing host row does not read", "codex")
            self.assertIn("host row %s is no row of this node's codex" % row, said.call_args_list[0].args[1])
            self.assertEqual([c.args[0] for c in wf.call_args_list], ["buildbox-agent-codex"])
        (cfg / "host").unlink()
        result = read_row("python3", "-I", "-c", node.BUILDER_HOST_ROW, "buildbox-agent-gpt")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "buildbox-agent-gpt"))

    def test_node_table_reads_before_overlay_config_is_complete(self):
        self.write("regatta/overlay", str(self.base / "overlay"))
        probe = '''import importlib.util, sys
spec = importlib.util.spec_from_file_location("node", sys.argv[1])
node = importlib.util.module_from_spec(spec)
spec.loader.exec_module(node)
print(node.builder_row("buildbox-agent", "codex"))
'''
        result = subprocess.run([sys.executable, "-c", probe, str(self.node_script())],
                                env=dict(os.environ), capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "buildbox-agent-gpt")

    def test_builder_host_defaults_and_explicit_rename(self):
        bh = self.load_reader("wharf-runs", "builder-host")
        homes = self.base / "homes"
        cfg = homes / "codex/.config/regatta"
        host = cfg / "wharf-runs/host"
        host.parent.mkdir(parents=True)
        owner_cfg = homes / "acct-owner/.config/regatta"
        owner_cfg.mkdir(parents=True)
        repo = homes / "acct-owner/projects/regatta"
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        with patch.object(bh, "HOMES", homes), patch.dict(os.environ, DISPATCH_HOST="buildbox"):
            self.assertEqual(bh.Host("codex", owner="acct-owner").host, "buildbox-gpt")
            self.assertEqual(bh.Host("antigravity", owner="acct-owner").host, "buildbox-agy")
            # a custom row stands only where the owner's fleet-ssh binds it to this builder
            ssh = owner_cfg / "regatta/fleet-ssh"
            ssh.parent.mkdir(parents=True)
            ssh.write_text("custom-row: codex@localhost\n")
            for row in ("buildbox-codex", "buildbox-gpt", "custom-row"):
                host.write_text(row + "\n")
                kept = bh.Host("codex", owner="acct-owner")
                self.assertEqual(kept.host, row)
                self.assertFalse(kept.row_unread)
                self.assertEqual(kept.rename_steps(), [])
            # a row the builder wrote that is neither this host's table row for its vendor nor bound to it is never
            # taken: the owner's own row, another vendor's, another host's, an unbound custom row
            ssh.unlink()
            for row in ("buildbox", "buildbox-agy", "otherhost-gpt", "custom-row"):
                host.write_text(row + "\n")
                foreign = bh.Host("codex", owner="acct-owner")
                self.assertEqual((foreign.host, foreign.old_host, foreign.row_unread), ("buildbox-gpt", None, True), row)
                with self.assertRaisesRegex(SystemExit, "the existing host row does not read"), \
                        patch.object(bh, "is_root", return_value=True):
                    bh.cmd_make(SimpleNamespace(vendor="codex", host=None, owner="acct-owner", cap=None,
                                                 dry_run=False, sessions_key_stdin=False, signin_stdin=False))
                self.assertEqual(host.read_text(), row + "\n")
            host.write_text("buildbox-codex\n")
            for key in ("wharf-runs/run-cap", "wharf-runs/features", "regatta/fleet-ssh"):
                p = owner_cfg / key
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("buildbox:7 buildbox-codex:2\n" if key == "wharf-runs/run-cap" else "buildbox-codex:value\n")
            reg = owner_cfg / "wharf/repos.json"
            reg.parent.mkdir()
            reg.write_text(json.dumps({"repos": {"shop": {"hosts": ["buildbox-codex"]}},
                                       "scopes": {"open": {"berths": ["buildbox-codex"],
                                                           "logins": ["buildbox-codex"]}}}))
            h = bh.Host("codex", host="buildbox-gpt", owner="acct-owner")
            steps = h.rename_steps()
            for key in ("wharf-runs/run-cap", "wharf-runs/features", "regatta/fleet-ssh",
                        "repos.shop.hosts", "scopes.open.berths",
                        "dispatch-queue retire buildbox-codex --why 'renamed to buildbox-gpt'"):
                self.assertTrue(any(key in s for s in steps), (key, steps))
            self.assertFalse(any("logins" in s for s in steps))
            self.assertEqual(bh.rc_mod().parse_run_cap("buildbox-codex", ["buildbox:7 buildbox-codex:2"])[1], 2)
            # run-cap allows whitespace before the colon; fleet-ssh can put the old row second on a line.
            (owner_cfg / "wharf-runs/run-cap").write_text("buildbox:7 buildbox-codex : 2\n")
            (owner_cfg / "regatta/fleet-ssh").write_text("buildbox:acct-owner@localhost buildbox-codex:codex@localhost\n")
            self.assertEqual(bh.rc_mod().parse_run_cap("buildbox-codex", ["buildbox-codex : 2"])[1], 2)
            with patch.object(bh.common, "CONFIG", owner_cfg):
                self.assertEqual(bh.rc_mod().peer_row("codex", "buildbox"), "buildbox-codex")
            steps = h.rename_steps()
            for key in ("wharf-runs/run-cap", "regatta/fleet-ssh", "wharf-runs/features"):
                self.assertTrue(any(key + ": replace buildbox-codex" in x for x in steps), (key, steps))
            # a run-cap word dispatch folds to the old row (parse_run_cap) is named too; a missing registry has no lists
            (owner_cfg / "wharf-runs/run-cap").write_text("buildbox:7 --BuildBox_codex--:2\n")
            reg.unlink()
            steps = h.rename_steps()
            self.assertTrue(any("wharf-runs/run-cap: replace buildbox-codex" in x for x in steps), steps)
            self.assertFalse(any("registry" in x for x in steps), steps)
            # an installed row spelled with `_` is the fleet row host_name() folds it to, and its owner entries are named
            host.write_text("build_box-codex\n")
            (owner_cfg / "wharf-runs/run-cap").write_text("buildbox:7 build_box-codex:2\n")
            (owner_cfg / "wharf-runs/features").write_text("build_box-codex:codex\n")
            # (on a host dispatch names `build_box`, so the folded row is this host's own)
            with patch.dict(os.environ, DISPATCH_HOST="build_box"):
                folded = bh.Host("codex", host="buildbox-gpt", owner="acct-owner")
                self.assertEqual(folded.old_host, "build-box-codex")
                steps = folded.rename_steps()
                for key in ("wharf-runs/run-cap", "wharf-runs/features", "dispatch-queue retire build-box-codex"):
                    self.assertTrue(any(key in x for x in steps), (key, steps))
                self.assertFalse(bh.Host("codex", host="Build_Box-codex", owner="acct-owner").renamed())
            host.write_text("buildbox-codex\n")
            (owner_cfg / "wharf-runs/features").write_text("buildbox:codex buildbox-codex:codex\n")
            self.assertFalse(any("the owner's wharf-runs/features:" in s for s in h.rename_steps()))
            with patch.object(bh, "step_user", return_value=False), \
                    patch.object(bh, "on_linux", return_value=False), patch.object(bh, "on_mac", return_value=True), redirect_stdout(io.StringIO()) as out:
                bh.cmd_make(SimpleNamespace(vendor="codex", host="buildbox-gpt", owner="acct-owner", cap=None,
                                             dry_run=True, sessions_key_stdin=False, signin_stdin=False))
            self.assertIn("builder-host rename: buildbox-codex -> buildbox-gpt", out.getvalue())
            self.assertIn("owed   dispatch-queue retire buildbox-codex --why 'renamed to buildbox-gpt'", out.getvalue())
            self.assertEqual(host.read_text(), "buildbox-codex\n")
            host.unlink()
            host.symlink_to(self.base / "missing-binding")
            # An existing but unreadable key cannot cause a plain make to derive and write a new row.
            with self.assertRaisesRegex(SystemExit, "the existing host row does not read"), \
                    patch.object(bh, "is_root", return_value=True):
                bh.cmd_make(SimpleNamespace(vendor="codex", host=None, owner="acct-owner", cap=None,
                                             dry_run=False, sessions_key_stdin=False, signin_stdin=False))
            self.assertTrue(host.is_symlink())
            # check, probe, repos and a dry run go on (the owner meets a node builder's 0700 home) with the row the
            # owner's own config gives: here its fleet-ssh binds buildbox-codex, the installed legacy row
            unread = bh.Host("codex", owner="acct-owner")
            self.assertEqual((unread.host, unread.old_host, unread.row_unread, unread.row_shown),
                             ("buildbox-codex", None, True, "inferred"))
            # with no binding, a table row the owner's run-cap names, either generation
            (owner_cfg / "regatta/fleet-ssh").write_text("buildbox:acct-owner@localhost\n")
            (owner_cfg / "wharf-runs/run-cap").write_text("buildbox:7 buildbox-codex:2\n")
            self.assertEqual(bh.Host("codex", owner="acct-owner").host, "buildbox-codex")
            # and with nothing in the owner's config, the derived default, said as such
            for key in ("wharf-runs/run-cap", "wharf-runs/features"):
                (owner_cfg / key).write_text("buildbox:7\n" if key == "wharf-runs/run-cap" else "buildbox:codex\n")
            derived = bh.Host("codex", owner="acct-owner")
            self.assertEqual((derived.host, derived.row_shown), ("buildbox-gpt", "derived"))
            self.assertIn("the row shown is derived", derived.unread_line())
            (owner_cfg / "regatta/fleet-ssh").write_text("buildbox:acct-owner@localhost buildbox-codex:codex@localhost\n")
            with patch.object(bh, "step_user", return_value=False), \
                    patch.object(bh, "on_linux", return_value=False), patch.object(bh, "on_mac", return_value=True), \
                    redirect_stdout(io.StringIO()) as out:
                bh.cmd_make(SimpleNamespace(vendor="codex", host=None, owner="acct-owner", cap=None,
                                             dry_run=True, sessions_key_stdin=False, signin_stdin=False))
                bh.cmd_make(SimpleNamespace(vendor="codex", host="buildbox-gpt", owner="acct-owner", cap=None,
                                             dry_run=True, sessions_key_stdin=False, signin_stdin=False))
            self.assertIn("host row buildbox-codex", out.getvalue())
            self.assertIn("the row shown is inferred (run as root for the installed one)", out.getvalue())
            self.assertIn("host row buildbox-gpt", out.getvalue())
            self.assertIn("the existing host row does not read, so entries under a previous row are not listed",
                          out.getvalue())
            self.assertTrue(host.is_symlink())

    def test_mac_builders_use_configured_loopback_aliases(self):
        self.write("regatta/fleet-ssh", "laptop-agy:antigravity@localhost\nlaptop-gpt:codex@127.0.0.1\n")
        self.write("wharf-runs/kick-roads", "")
        with patch.object(self.k.common, "host_name", return_value="laptop"):
            for peer, alias in (("laptop-agy", "antigravity@localhost"), ("laptop-gpt", "codex@127.0.0.1")):
                self.assertEqual(self.k.roads_for(peer, "laptop"), (["ssh"], "derived"))
                self.assertTrue(self.k.reached(peer))
                self.assertIsNone(self.k.ssh_alias(peer))   # message and placement readers keep their old reach
                with patch.object(self.k.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
                    self.assertTrue(self.k.road_ssh(peer, self.pl)[0])
                self.assertEqual(run.call_args.args[0][-2], alias)
            rows = ["laptop-agy", "laptop-gpt"]
            self.assertEqual(self.k.receiver_groups(rows, "laptop"), [(r, [r]) for r in rows])
            with patch.object(self.k, "listener_loaded", return_value=False), \
                    patch.object(self.k, "press_ready", return_value="unavailable"):
                self.assertIn("laptop-gpt:ssh", self.k.roads_lines("laptop", "fixture-launchctl"))

    def test_local_alias_never_borrows_another_mac_or_builder_user(self):
        self.write("regatta/fleet-ssh", "laptop-gpt:codex@localhost\nbuildbox-gpt:codex@localhost\n"
                   "laptop-agy:antigravity@192.0.2.1\nlaptop-other:other@localhost\n")
        self.assertIsNone(self.k.local_builder_alias("buildbox-gpt", "laptop"))
        self.assertIsNone(self.k.local_builder_alias("laptop-agy", "laptop"))
        self.assertIsNone(self.k.local_builder_alias("laptop-other", "laptop"))
        self.write("wharf-runs/builder-source", '{"owner":"deckhand"}')
        self.assertIsNone(self.k.local_builder_alias("laptop-gpt", "laptop"))

    def test_mac_explicit_none_and_direct_alias_win(self):
        self.write("regatta/fleet-ssh", "laptop-codex:codex@[::1]\n")
        self.write("wharf-runs/kick-roads", "laptop-codex:none\n")
        self.assertEqual(self.k.roads_for("laptop-codex", "laptop")[0], [])
        with patch.object(self.k.common, "host_name", return_value="laptop"):
            self.assertFalse(self.k.reached("laptop-codex"))
        self.assertEqual(self.k.ssh_target("laptop-codex", "laptop"), ("codex@[::1]", "laptop-codex"))
        self.write("wharf-runs/kick-ssh", "laptop-codex:direct-builder\n")
        self.assertEqual(self.k.ssh_target("laptop-codex", "laptop"), ("direct-builder", "laptop-codex"))

    def test_mac_no_road_log_becomes_ssh_verdict(self):
        self.write("wharf-runs/kick-roads", "")
        with patch.object(self.k, "log") as log:
            self.assertIsNone(self.k.kick_peer("laptop-gpt", "laptop", self.pl, "test"))
        self.assertEqual(log.call_args.kwargs["why"], "no road (derived)")
        self.assertIsNone(log.call_args.kwargs["road"])
        self.write("regatta/fleet-ssh", "laptop-gpt:codex@localhost\n")
        with patch.object(self.k, "log") as log, \
                patch.object(self.k.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            self.assertEqual(self.k.kick_peer("laptop-gpt", "laptop", self.pl, "test"), "ssh")
        self.assertEqual(log.call_args.kwargs["road"], "ssh")
        self.assertTrue(log.call_args.kwargs["ok"])

    def test_none_switch_and_other_suffixes_do_not_inherit(self):
        peer = "buildbox-agent-codex"
        self.write("wharf-runs/kick-roads", "buildbox-agent:none\n")
        self.assertFalse(self.k.reached(peer))
        self.assertEqual(self.k.roads_for(peer, "laptop")[0], [])
        self.write("wharf-runs/kick-roads", "buildbox-agent:ssh\nbuildbox-agent-codex:none\n")
        self.assertFalse(self.k.reached(peer))
        self.assertEqual(self.k.roads_for(peer, "laptop")[0], [])
        for peer in ("buildbox-agent-unknown", "buildbox-agent-codex-extra", "buildbox-codex"):
            self.assertIsNone(self.k.ssh_target(peer)[0])
        (self.cfg / self.k.ROADS_KEY).unlink()
        self.assertFalse(self.k.reached("buildbox-agent-antigravity"))

    def test_direct_alias_wins_and_roads_lists_builder_features(self):
        self.write("wharf-runs/features", "buildbox-agent-codex:codex\nbuildbox-agent-antigravity:agy\n")
        with patch.object(self.k, "listener_loaded", return_value=False), \
                patch.object(self.k, "press_ready", return_value="unavailable"):
            lines = self.k.roads_lines("laptop", "fixture-launchctl")
        self.assertIn("buildbox-agent-codex:ssh", lines)
        self.assertIn("buildbox-agent-antigravity:ssh", lines)
        self.write("wharf-runs/ssh", "buildbox-agent-codex:direct-builder\n")
        self.assertEqual(self.k.ssh_target("buildbox-agent-codex"), ("direct-builder", "buildbox-agent-codex"))

    def test_one_kick_per_receiver(self):
        # a plain entry eligible for the node and both builder rows sends one kick, on the node's own row
        self.write("wharf-runs/kick-roads", "")
        rows = ["buildbox-agent", "buildbox-agent-antigravity", "buildbox-agent-codex"]
        self.assertEqual(self.k.receiver_groups(rows, "laptop"), [("buildbox-agent", rows)])
        calls = []
        with patch.object(self.k, "kick_peer", side_effect=lambda p, *a: calls.append(p) or "ssh"), \
                patch.object(self.k, "log") as log:
            got = self.k.kick(rows, "laptop", ["laptop"])
        self.assertEqual(calls, ["buildbox-agent"])
        self.assertEqual(got, {r: "ssh" for r in rows})
        self.assertEqual(log.call_count, 2)
        # without the node among the peers, the two builder rows still share one kick
        self.assertEqual(self.k.receiver_groups(rows[1:], "laptop"), [(rows[1], rows[1:])])
        # a builder row whose own line says none keeps its own (no road) verdict, never folded into its node's kick
        self.write("wharf-runs/kick-roads", "buildbox-agent-codex:none\n")
        self.assertEqual(self.k.receiver_groups(rows, "laptop"),
                         [("buildbox-agent", rows[:2]), ("buildbox-agent-codex", [rows[2]])])
        # a builder row whose own line names another road is kicked as itself, never folded: its orca or sheep
        # road reaches its own receiver, which never relays, so a sibling's verdict must not ride on it
        for line in ("buildbox-agent-antigravity: orca\n", "buildbox-agent-antigravity: sheep, ssh\n"):
            self.write("wharf-runs/kick-roads", line)
            self.assertEqual(self.k.receiver_groups(rows[1:], "laptop"), [(rows[1], [rows[1]]), (rows[2], [rows[2]])])
        self.write("wharf-runs/kick-roads", "buildbox-agent: ssh\nbuildbox-agent-codex: sheep, ssh\n")
        self.assertEqual(self.k.receiver_groups(rows, "laptop"),
                         [("buildbox-agent", rows[:2]), ("buildbox-agent-codex", [rows[2]])])
        # a row with its own alias is its own receiver
        self.write("wharf-runs/kick-roads", "")
        self.write("wharf-runs/kick-ssh", "buildbox-agent:buildbox-ssh\nbuildbox-agent-codex:codex-ssh\n")
        self.assertEqual(self.k.receiver_groups(rows, "laptop"),
                         [("buildbox-agent", rows[:2]), ("buildbox-agent-codex", [rows[2]])])

    def test_node_relays_as_each_builder_with_clean_environment(self):
        # Node receivers need no outgoing kick config (NEVER_ON_NODE).
        (self.cfg / self.k.ROADS_KEY).unlink()
        (self.cfg / self.k.KICK_SSH_KEY).unlink()
        users = {v: SimpleNamespace(pw_uid=os.getuid() + i + 1, pw_dir=str(self.base / v))
                 for i, v in enumerate(self.k.BUILDERS)}
        heard = SimpleNamespace(returncode=0, stdout="kick heard; the sweep started\n", stderr="")
        with patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", side_effect=users.__getitem__), \
                patch.object(self.k.subprocess, "run", return_value=heard) as run, \
                patch.object(self.k, "log") as log:
            got = self.k.kick_builders("buildbox-agent", self.pl)
        self.assertEqual(got, {"buildbox-agent-agy": True, "buildbox-agent-gpt": True})
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            args = call.args[0]
            vendor = args[3]
            self.assertEqual(args[:8], ["/usr/bin/sudo", "-n", "-u", vendor, "-H", "/usr/bin/env", "-i",
                                       "HOME=" + users[vendor].pw_dir])
            self.assertEqual(args[-8:], [",".join("buildbox-agent" + suf for suf in (self.q.common.BUILDER_ROWS[vendor]["suffix"],
                                                            *self.q.common.BUILDER_ROWS[vendor]["legacy"])),
                                        "deckhand", self.k.BUILDERS[vendor],
                                        "--claim", "--full", "laptop", "--from", "laptop"])
            self.assertEqual(call.kwargs["cwd"], "/")
            self.assertEqual(call.kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(call.kwargs["timeout"], 10)
            self.assertNotIn("REGATTA_CONFIG=", " ".join(args))
            self.assertNotIn("DISPATCH_HOST=", " ".join(args))
        self.assertEqual(log.call_count, 2)
        self.assertFalse((self.cfg / self.k.ROADS_KEY).exists())
        self.assertFalse((self.cfg / self.k.KICK_SSH_KEY).exists())

    def test_node_kick_and_own_rows_serve_a_bound_custom_row(self):
        # node-up's step 9 keeps a builder under a row the node user's fleet-ssh binds to `<vendor>@localhost`; the kick
        # sends that row to the receiver and own_rows lists it, for each vendor (issue [node-custom-builder-row])
        (self.cfg / self.k.ROADS_KEY).unlink()
        (self.cfg / self.k.KICK_SSH_KEY).unlink()
        node = self.q.common.load_source("short_rows_bound_custom", str(self.node_script()))
        for vendor in self.k.BUILDERS:
            spec = self.q.common.BUILDER_ROWS[vendor]
            table = ["buildbox-agent" + s for s in (spec["suffix"], *spec["legacy"])]
            other = next(v for v in self.k.BUILDERS if v != vendor)
            for form in ("custom-%s:%s@localhost\n", "custom-%s: %s@localhost\n", "custom-%s:\n%s@localhost\n"):
                with self.subTest(vendor=vendor, form=form):
                    custom = "custom-" + vendor
                    # another vendor's binding, a remote binding and a commented one are never this builder's rows
                    self.write("regatta/fleet-ssh", form % (vendor, vendor) + "far-row:%s@peer\nmine:%s@localhost\n"
                               "# noted:%s@localhost\n" % (vendor, other, vendor))
                    self.assertEqual(self.k.builder_kick_rows("buildbox-agent", vendor), table + [custom])
                    users = {v: SimpleNamespace(pw_uid=os.getuid() + i + 1, pw_dir=str(self.base / v))
                             for i, v in enumerate(self.k.BUILDERS)}

                    def heard(cmd, **kwargs):
                        row = custom if cmd[3] == vendor else common_row(cmd[3])
                        return SimpleNamespace(returncode=0, stdout="builder row: %s\nkick heard\n" % row, stderr="")

                    def common_row(v):
                        return self.q.common.builder_row("buildbox-agent", v)

                    with patch.object(self.k.sys, "platform", "linux"), \
                            patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                            patch("pwd.getpwnam", side_effect=users.__getitem__), \
                            patch.object(self.k.subprocess, "run", side_effect=heard) as run, \
                            patch.object(self.k, "log"):
                        got = self.k.kick_builders("buildbox-agent", self.pl)
                    self.assertEqual(got, {custom: True, common_row(other): True})
                    sent = {c.args[0][3]: c.args[0][-8] for c in run.call_args_list}
                    self.assertEqual(sent[vendor], ",".join(table + [custom]))
                    self.assertNotIn(custom, sent[other].split(","))
                    with patch.object(node, "CFG", self.cfg):
                        mine = node.own_rows("buildbox-agent")
                        self.assertTrue({custom, "mine"} <= mine)
                        self.assertFalse({"far-row", "noted"} & mine)
                        # a timer pass's --config rewrites the table's rows; the custom row's line comes back
                        self.write("wharf-runs/features", "%s:%s\nbuildbox-agent:chrome\nother-host:chrome\n" % (
                            custom, self.k.BUILDERS[vendor]))
                        kept = node.own_features("buildbox-agent")
                        self.write("wharf-runs/features", "buildbox-agent:chrome\nother-host:chrome\n")
                        with patch.object(node, "say"):
                            node.put_features_back("buildbox-agent", kept)
                    self.assertEqual(self.q.features().get(custom), {self.k.BUILDERS[vendor]})
                    self.assertEqual(self.q.features().get("other-host"), {"chrome"})

    def test_receiver_takes_a_bound_custom_row_it_is_sent(self):
        self.cfg = self.base / ".config" / "regatta"
        self.write("wharf-runs/host", "custom-codex\n")
        self.write("wharf-runs/only", "codex\n")
        self.write("wharf-runs/builder-source", json.dumps({"owner": "deckhand"}))
        core = self.base / "core"
        dispatch = core / "modules/wharf-runs/bin/dispatch"
        dispatch.parent.mkdir(parents=True)
        dispatch.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        dispatch.chmod(0o755)
        self.write("home", str(core) + "\n")
        for rows, rc in (("buildbox-agent-gpt,buildbox-agent-codex", 2),
                         ("buildbox-agent-gpt,buildbox-agent-codex,custom-codex", 0)):
            r = subprocess.run([sys.executable, "-c", self.k.BUILDER_RECEIVER, rows, "deckhand", "codex"]
                               + self.k.receiver_args(self.pl), capture_output=True, text=True,
                               env=dict(os.environ, HOME=str(self.base)))
            self.assertEqual(r.returncode, rc, (rows, r.stderr))
        self.assertEqual(r.stdout.splitlines()[0], "builder row: custom-codex")

    def test_builder_and_macos_never_relay(self):
        with patch.object(self.k.sys, "platform", "darwin"), patch("pwd.getpwnam") as lookup:
            self.assertEqual(self.k.kick_builders("buildbox-agent", self.pl), {})
            lookup.assert_not_called()
        self.write("wharf-runs/only", "codex\n")
        self.write("wharf-runs/builder-source", json.dumps({"owner": "deckhand"}))
        with patch.object(self.k.sys, "platform", "linux"), patch("pwd.getpwnam") as lookup:
            self.assertEqual(self.k.kick_builders("buildbox-agent-codex", self.pl), {})
            lookup.assert_not_called()
        # a receipt that will not read (a dangling link) still marks a builder
        (self.cfg / "wharf-runs/builder-source").unlink()
        (self.cfg / "wharf-runs/builder-source").symlink_to(self.base / "gone")
        with patch.object(self.k.sys, "platform", "linux"), patch("pwd.getpwnam") as lookup:
            self.assertEqual(self.k.kick_builders("buildbox-agent-codex", self.pl), {})
            lookup.assert_not_called()

    def test_relayed_payload_always_names_the_sender(self):
        # a hand press may carry an empty full, which parse_payload takes; the relay never hands a builder `--full ""`
        frm, full = self.k.parse_payload('{"from":"laptop","kick":1}')
        self.assertEqual(full, [])
        self.assertEqual(self.k.receiver_args(self.k.payload(frm, full)),
                         ["--claim", "--full", "laptop", "--from", "laptop"])
        src = (self.bin / "dispatch-queue").read_text()
        self.assertIn("kick_builders(h, kl().payload(frm, full))", src)

    def test_builder_role_node_with_only_still_relays(self):
        # a builder-role node's own user carries `only` (yard-node's only_files) and still has builder users
        self.write("wharf-runs/only", "codex\n")
        users = {v: SimpleNamespace(pw_uid=os.getuid() + i + 1, pw_dir=str(self.base / v))
                 for i, v in enumerate(self.k.BUILDERS)}
        heard = SimpleNamespace(returncode=0, stdout="kick heard; the sweep started\n", stderr="")
        with patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", side_effect=users.__getitem__), \
                patch.object(self.k.subprocess, "run", return_value=heard) as run, \
                patch.object(self.k, "log"):
            got = self.k.kick_builders("buildbox-agent", self.pl)
        self.assertEqual(got, {"buildbox-agent-agy": True, "buildbox-agent-gpt": True})
        self.assertEqual(run.call_count, 2)

    def test_missing_setup_refusal_and_timeout_are_independent(self):
        def answer(args, **kwargs):
            if args[3] == "antigravity":
                return SimpleNamespace(returncode=3, stdout="", stderr="")
            raise subprocess.TimeoutExpired(args, 10)
        with patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=os.getuid() + 1, pw_dir=str(self.base))), \
                patch.object(self.k.subprocess, "run", side_effect=answer), patch.object(self.k, "log") as log:
            self.assertEqual(self.k.kick_builders("buildbox-agent", self.pl), {"buildbox-agent-gpt": False})
        self.assertEqual(log.call_args.kwargs["why"], "TimeoutExpired")

    def test_dispatch_sudo_names_the_stand_in(self):
        users = {v: SimpleNamespace(pw_uid=os.getuid() + i + 1, pw_dir=str(self.base / v))
                 for i, v in enumerate(self.k.BUILDERS)}
        skipped = SimpleNamespace(returncode=3, stdout="", stderr="")
        with patch.dict(os.environ, DISPATCH_SUDO="/stand-in/sudo"), \
                patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", side_effect=users.__getitem__), \
                patch.object(self.k.subprocess, "run", return_value=skipped) as run, \
                patch.object(self.k, "log"):
            got = self.k.kick_builders("buildbox-agent", self.pl)
        self.assertEqual(got, {})
        self.assertEqual(sorted(c.args[0][0] for c in run.call_args_list), ["/stand-in/sudo"] * 2)

    def test_sudo_refusal_does_not_stop_the_other_builder(self):
        def answer(args, **kwargs):
            return SimpleNamespace(returncode=1 if args[3] == "antigravity" else 0,
                                   stdout="the sweep started", stderr="sudo: not permitted")
        with patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=os.getuid() + 1, pw_dir=str(self.base))), \
                patch.object(self.k.subprocess, "run", side_effect=answer), patch.object(self.k, "log") as log:
            self.assertEqual(self.k.kick_builders("buildbox-agent", self.pl), {
                "buildbox-agent-agy": False, "buildbox-agent-gpt": True})
        failures = [c.kwargs for c in log.call_args_list if not c.kwargs["ok"]]
        self.assertEqual(failures[0]["why"], "sudo: not permitted")

    def receiver_script(self):
        return subprocess.run([sys.executable, "-c", self.k.BUILDER_RECEIVER,
                               "buildbox-agent-gpt,buildbox-agent-codex", "deckhand", "codex"] + self.k.receiver_args(self.pl),
                              capture_output=True, text=True, env=dict(os.environ, HOME=str(self.base)))

    def test_receiver_script_reads_builder_setup_and_executes_its_own_core(self):
        # Execute the actual sudo child's code as this test user, against the builder's default config path.
        self.cfg = self.base / ".config" / "regatta"
        self.write("wharf-runs/host", "buildbox-agent-codex\n")
        self.write("wharf-runs/only", "codex\n")
        self.write("wharf-runs/builder-source", json.dumps({"owner": "deckhand"}))
        core = self.base / "core with spaces"
        dispatch = core / "modules/wharf-runs/bin/dispatch"
        dispatch.parent.mkdir(parents=True)
        dispatch.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        dispatch.chmod(0o755)
        self.write("home", str(core) + "\n")
        r = self.receiver_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), ["builder row: buildbox-agent-codex"] + self.k.receiver_args(self.pl))
        self.write("wharf-runs/host", "buildbox-agent-gpt\n")
        r = self.receiver_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), ["builder row: buildbox-agent-gpt"] + self.k.receiver_args(self.pl))
        for key, bad in (("wharf-runs/host", "other-agent-codex"), ("wharf-runs/only", "agy"),
                         ("wharf-runs/builder-source", '{"owner":"someone-else"}')):
            p = self.cfg / key
            before = p.read_text()
            p.write_text(bad)
            r = self.receiver_script()
            self.assertEqual(r.returncode, 2, (key, r.stderr))
            # a refusal after the row read names the row it met, so the kick is logged under it, legacy rows too
            self.assertEqual(r.stdout, "" if key == "wharf-runs/host" else "builder row: buildbox-agent-gpt\n")
            p.write_text(before)
        (self.cfg / "wharf-runs/host").unlink()
        self.assertEqual(self.receiver_script().returncode, 3)
        (self.cfg / "wharf-runs/host").symlink_to(self.base / "missing-host")
        self.assertEqual(self.receiver_script().returncode, 2)   # torn setup is a failure, not absent setup

    def test_builder_receiver_kicks_suffixed_service_in_its_own_domain(self):
        a = argparse.Namespace(from_stream=False, from_="laptop", full="laptop")
        ctx = argparse.Namespace(prefix="org.example.claude", prefix_previous="", launchctl="fixture-launchctl")
        self.write("wharf-runs/queue-repo", "example/queue\n")
        sweep = self.q.agents() / "org.example.claude.queue-sweep.codex.plist"
        sweep.parent.mkdir(parents=True)
        sweep.touch()
        with patch("getpass.getuser", return_value="codex"), \
                patch.object(self.q, "domain", return_value="user/1234"), \
                patch.object(self.q.sys, "platform", "linux"), \
                patch.object(self.q.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(self.k, "kick_builders", return_value={}) as relay, redirect_stdout(io.StringIO()):
            self.assertEqual(self.q.cmd_kicked(a, ctx), 0)
        self.assertEqual(run.call_args.args[0], ["fixture-launchctl", "kickstart",
                                               "user/1234/org.example.claude.queue-sweep.codex"])
        relay.assert_called_once_with("buildbox-agent", self.pl)
        notes = list(self.q.kicks_dir().glob("*.json"))
        self.assertEqual(len(notes), 1)
        self.assertEqual(json.loads(notes[0].read_text())["full"], ["laptop"])

    def test_builder_receiver_tries_previous_suffixed_sweep_after_a_refusal(self):
        a = argparse.Namespace(from_stream=False, from_="laptop", full="laptop")
        ctx = argparse.Namespace(prefix="org.example.claude", prefix_previous="org.old.jobs",
                                 launchctl="fixture-launchctl")
        self.write("wharf-runs/queue-repo", "example/queue\n")
        with patch.object(self.q, "daemon_sweep", side_effect=lambda ctx, prefix: self.base / (
                prefix + ".queue-sweep.codex.plist")), \
                patch.object(self.q, "domain", return_value="user/1234"), \
                patch.object(self.q.sys, "platform", "linux"), \
                patch.object(self.q.subprocess, "run", side_effect=[SimpleNamespace(returncode=1),
                                                                   SimpleNamespace(returncode=0)]) as run, \
                patch.object(self.k, "kick_builders", return_value={}), redirect_stdout(io.StringIO()):
            self.assertEqual(self.q.cmd_kicked(a, ctx), 0)
        self.assertEqual([c.args[0][-1] for c in run.call_args_list], [
            "user/1234/org.example.claude.queue-sweep.codex", "user/1234/org.old.jobs.queue-sweep.codex"])


if __name__ == "__main__":
    unittest.main()
