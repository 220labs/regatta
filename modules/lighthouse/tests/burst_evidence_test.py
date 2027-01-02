"""S16's evidence/target separation, canonical describes, pre-describe price refresh, observation updates, detached and
pending starts, relisted clocks and yard-joining closing bills (docs/spend-guard-s2-redo-2026-12-22.md).
Synthetic VMs and accounts; no network, cloud or GitHub. Called by burst.sh:
    python3 burst_evidence_test.py <bin/burst> <scratch dir>"""
import copy
import datetime as dt
import io
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "burst.sh")
sys.path[:0] = [str(B.parent.parent / "lib"), str(Path(__file__).resolve().parent)]
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402
import burst_bill as billing  # noqa: E402
import burst_decode as decoder  # noqa: E402
import burst_decode_test as decode_test  # noqa: E402
import burst_evidence as evidence  # noqa: E402
import burst_guard as bguard  # noqa: E402
import burst_limits_test as examples  # noqa: E402
b = common.load_source("burst_cli_evidence", B)
live, rule, nodes = b.live, b.rule, b.nodes

A1, B1, B2, YARD, MT, NOW = examples.A1, examples.B1, examples.B2, examples.YARD, examples.MT, examples.T0
W_ALT = "example-pa/europe-west4-a/fast-9"
W_REP = "example-pb/us-east5-a/fast-1-new"


def write_prices(path, rows, at):
    stamp = dt.datetime.fromtimestamp(at, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.write_text("".join("%s\t%s\t0\t0\t%.6f\t%s\n" % (fam, reg, usd, stamp) for fam, reg, usd in rows))


class Evidence(unittest.TestCase):
    def setUp(self):
        self.root = T / self._testMethodName
        self.cfgd, self.state_d = self.root / "cfg/lighthouse", self.root / "st"
        self.cfgd.mkdir(parents=True)
        self.state_d.mkdir(parents=True)
        self.d = decode_test.Decode()
        self.d.setUp()
        self.clock = [NOW]
        self.labels_file = self.cfgd.parent / "labels.json"
        self.prices_file = self.state_d / "burst-prices.tsv"
        self.labels_file.write_text(json.dumps({
            "%s-r1" % v["runner_prefix"]: ["self-hosted", "Linux", "linux-share", "linux-heavy"]
            for v in self.d.config["vms"]}))
        (self.cfgd / "burst-arm.json").write_text(json.dumps(self.d.arm))
        write_prices(self.prices_file, [("c4a", "us-east5", 0.01)], NOW - 60)
        self.by_where = {w: {"status": "TERMINATED", "machine_type": MT, "spot": True} for w in (A1, B1, B2)}
        self.described = []
        self.args = SimpleNamespace(config=None, status=None, prices=None, reading=None)
        for obj, attr, val in ((common, "CONFIG", self.cfgd.parent), (b, "state_dir", lambda: self.state_d)):
            p = patch.object(obj, attr, val)
            p.start()
            self.addCleanup(p.stop)

    def snap(self, config=None, arm=None, state=None, budgets=None, now=None, rows=()):
        contents = {
            "config": config if isinstance(config, str) else json.dumps(self.d.config if config is None else config),
            "arm": arm if isinstance(arm, str) else json.dumps(self.d.arm if arm is None else arm),
            "state": state if isinstance(state, str) else json.dumps(self.d.state if state is None else state),
            "budgets": budgets if isinstance(budgets, str) or budgets is None else json.dumps(budgets),
        }
        if budgets is None:
            contents["budgets"] = json.dumps({"gcp": self.d.f.gcp})
        return decoder.decode(contents, self.clock[0] if now is None else now,
                              valid_state=live.valid_state, rows=list(rows))

    def fake_describe(self, vm):
        w = rule.where(vm)
        self.described.append((self.clock[0], w, vm["name"], vm.get("gcloud_configuration"), vm.get("gcloud_account")))
        st = self.by_where.get(w)
        return (None, "describe failed") if st is None else (copy.deepcopy(st), None)

    def fake_statuses_of(self, cfg, a):
        out, whys = {}, []
        for vm in cfg["vms"]:
            st, why = self.fake_describe(vm)
            out[vm["name"]] = st
            if why:
                whys.append("%s: %s" % (vm["name"], why))
        return out, whys

    def fake_actions(self, jobs=(), busy=(), err=None, partial=False, rem=4000):
        return SimpleNamespace(remaining=lambda: rem, queue=lambda r: (list(jobs), set(busy), err, partial))

    def test_yard_variants_target_separation_and_corrupt_config_last_cfg(self):
        yard_vm = examples.vm(YARD, name="yard-1", alias="yard-1", runner_prefix="yard-1")
        cfg_ov = copy.deepcopy(self.d.config)
        cfg_ov["vms"].append(yard_vm)
        # 1) Yard overlap: excluded from bill_cfg and target_cfg; drain VM is target but NOT startable; unnamed stays in bill_cfg
        gcp = copy.deepcopy(self.d.f.gcp)
        gcp["roster"].pop(B2)   # B2 no longer in policy roster -> policy["drain"], still in recorded map
        extra_vm = examples.vm(W_ALT, name="fast-9", alias="fast-9", runner_prefix="fast-9")
        cfg_ov["vms"].append(extra_vm)
        snap = self.snap(config=cfg_ov, budgets={"gcp": gcp})
        bcfg = evidence.bill_cfg_of(snap["policy"], snap["cfg"], budgets=snap["budgets"])
        tcfg = evidence.target_cfg_of(snap["policy"], bcfg, budgets=snap["budgets"])
        self.assertEqual(sorted(v["name"] for v in bcfg["vms"]), ["fast-1", "fast-2", "fast-3", "fast-9"])
        self.assertEqual(sorted(v["name"] for v in tcfg["vms"]), ["fast-1", "fast-2", "fast-3"])
        self.assertEqual(evidence.startable_names(snap["policy"]), {"fast-1", "fast-2"})
        self.assertEqual(evidence.skip_units_of(snap["policy"], bcfg, budgets=snap["budgets"]), {"fast-9"})
        # 2) Torn, extra, repeated, absent yard lists and corrupt budgets
        y2 = "example-pa/us-east5-a/yard-2"
        y2_vm = examples.vm(y2, name="yard-2", alias="yard-2", runner_prefix="yard-2")
        cfg_y2 = copy.deepcopy(cfg_ov)
        cfg_y2["vms"].append(y2_vm)
        for label, raw_b, want_targets in (
            ("torn-named", {"gcp": dict(self.d.f.gcp, yard=[{"instance": "yard"}])}, {"fast-1", "fast-2", "fast-3"}),
            ("torn-lost", {"gcp": dict(self.d.f.gcp, yard=["not-a-where"])}, set()),
            ("extra", {"gcp": self.d.f.gcp, "yards": [y2]}, {"fast-1", "fast-2", "fast-3"}),
            ("repeated", {"gcp": dict(self.d.f.gcp, yard=[YARD, YARD])}, {"fast-1", "fast-2", "fast-3"}),
            ("absent", {"gcp": {k: v for k, v in self.d.f.gcp.items() if k != "yard"}}, {"fast-1", "fast-2", "fast-3"}),
            ("corrupt", "{bad json", set()),
        ):
            sn = self.snap(config=cfg_y2, budgets=raw_b)
            bc = evidence.bill_cfg_of(sn["policy"], sn["cfg"], budgets=sn["budgets"])
            tc = evidence.target_cfg_of(sn["policy"], bc, budgets=sn["budgets"])
            self.assertNotIn(YARD, {rule.where(v) for v in bc["vms"]}, label)
            if label == "extra":
                self.assertNotIn(y2, {rule.where(v) for v in bc["vms"]}, label)
            self.assertEqual({v["name"] for v in tc["vms"]}, want_targets, label)
        # 3) Corrupt burst.json with yard VM cached in last_cfg, observations and pending_vms -> excluded everywhere
        st = copy.deepcopy(self.d.state)
        st["guard"]["last_cfg"]["vms"].append(dict(yard_vm, gcloud_configuration="burst", ops_alias="yard-ops",
                                                   disk_gb=50.0, spot=True, held=False, retired=False, bars={}))
        st["guard"]["observations"][YARD] = {"at": NOW - 30, "failed": False, "status": "RUNNING",
                                             "machine_type": MT, "spot": True}
        st["guard"]["pending_vms"][YARD] = dict(yard_vm, gcloud_configuration="burst", ops_alias="yard-ops",
                                                disk_gb=50.0, spot=True, held=False, retired=False, bars={},
                                                started_at=NOW - 10, boot_s=300)
        sn_bad = self.snap(config="{corrupt", state=st)
        with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
            ev = evidence.gather(b, sn_bad, self.args, read_queue=False, clock=lambda: self.clock[0])
        self.assertFalse(ev["listed"])
        self.assertNotIn(YARD, {rule.where(v) for v in ev["bill_cfg"]["vms"]})
        self.assertEqual(ev["target_cfg"]["vms"], [])
        self.assertNotIn(YARD, ev["observations"])
        self.assertNotIn(YARD, ev["pending_vms"])
        self.assertNotIn(YARD, ev["away"])
        self.assertNotIn(YARD, {w for _, w, *_ in self.described})
        # 4) Missing runner_labels -> queue_why set, zero SSH calls
        cfg_nolab = {k: v for k, v in self.d.config.items() if k != "runner_labels"}
        sn_nl = self.snap(config=cfg_nolab)
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", side_effect=AssertionError("no ssh without runner_labels")):
            ev_nl = evidence.gather(b, sn_nl, self.args, clock=lambda: self.clock[0])
        self.assertIsNone(ev_nl["raw_parts"])
        self.assertIn("runner_labels", ev_nl["queue_why"])

    def test_unnamed_vms_skip_ssh_pin_address_roster_and_spurious_units_alarm(self):
        # Corrupt ci-budgets.json makes every VM unnamed: capacity counted in bill_cfg, zero SSH/pin/roster/UNITS_UNREAD
        self.by_where[A1] = {"status": "RUNNING", "last_start": NOW - 600, "ip": "198.51.100.1", "machine_type": MT, "spot": True}
        sn = self.snap(budgets="{corrupt")
        ssh_reads, pins = [], []
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", lambda vm, **kw: (ssh_reads.append(vm["name"]), (False, set()))[1]), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (pins.append(vm["name"]), (True, "198.51.100.1", "ok", False))[1]):
            ev = evidence.gather(b, sn, self.args, actions=self.fake_actions(), clock=lambda: self.clock[0])
            rd, rerr = live._finish_nonadmin_reading(ev["bill_cfg"], ev["view"], ev["raw_parts"], self.clock[0])
            self.assertIsNone(rerr)
            for dt_s in (0, 1200):   # past 3 * boot_s (900 s): still zero UNITS_UNREAD alarm for skipped unnamed VMs
                live.overdue(b, ev["bill_cfg"], ev["statuses"], rd, ev["view"], NOW + dt_s, True,
                             skip_units=ev["skip_units"])
            live.roster(b, ev["target_cfg"], ev["statuses"], ev["view"], NOW, guarded=True)
            live._refresh_addresses(b, ev["target_cfg"], ev["statuses"], ev["view"], NOW, True, 0)
        self.assertEqual((ssh_reads, pins), ([], []))
        self.assertEqual(json.loads((self.state_d / "burst-roster.json").read_text())["hosts"], {})
        self.assertFalse(any(live.UNITS_UNREAD in k for k in (ev["view"].get("alarms_due") or {})))
        self.assertEqual(ev["statuses"]["fast-1"]["status"], "RUNNING")   # unnamed capacity still observed
        # Contrast: an authorized target VM whose units fail for > 3 * boot_s DOES queue UNITS_UNREAD
        sn_ok = self.snap()
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", lambda vm, **kw: (ssh_reads.append(vm["name"]), (False, set()))[1]), \
                patch.object(nodes, "pin_node", lambda vm, gc, **kw: (pins.append(vm["name"]), (False, None, "no pin", False))[1]):
            ev2 = evidence.gather(b, sn_ok, self.args, actions=self.fake_actions(), clock=lambda: self.clock[0])
            rd2, _ = live._finish_nonadmin_reading(ev2["bill_cfg"], ev2["view"], ev2["raw_parts"], self.clock[0])
            ev2["view"].setdefault("rule", {})
            live.overdue(b, ev2["bill_cfg"], ev2["statuses"], rd2, ev2["view"], NOW, True, skip_units=ev2["skip_units"])
            live.overdue(b, ev2["bill_cfg"], ev2["statuses"], rd2, ev2["view"], NOW + 1200, True, skip_units=ev2["skip_units"])
        self.assertEqual(ssh_reads, ["fast-1"])
        self.assertIn(live.UNITS_UNREAD + "fast-1", ev2["view"]["alarms_due"])

    def test_describe_spot_unknowns_canonical_statuses_and_observations(self):
        vm = self.d.config["vms"][0]
        for payload, want_spot, want_mt in (
            ({"status": "RUNNING", "machineType": "m/" + MT}, None, MT),
            ({"status": "RUNNING", "machineType": "m/" + MT, "scheduling": {"provisioningModel": "SPOT"}}, True, MT),
            ({"status": "RUNNING", "machineType": "m/" + MT, "scheduling": {"provisioningModel": "STANDARD"}}, False, MT),
            ({"status": "RUNNING", "scheduling": {"provisioningModel": ""}}, None, None),
        ):
            with patch.object(b, "gcloud", lambda v, verb, extra=(): (0, json.dumps(payload))):
                st, err = b.describe(vm)
            self.assertIsNone(err)
            self.assertEqual((st.get("spot"), st.get("machine_type")), (want_spot, want_mt))
            if want_spot is None:
                self.assertNotIn("spot", st)
        # --status preserves boolean spot and omits non-bool/absent spot
        sf = self.root / "sts.json"
        sf.write_text(json.dumps({"fast-1": {"status": "STOPPED", "machine_type": MT, "spot": True},
                                  "fast-2": {"status": "PENDING_STOP", "spot": False},
                                  "fast-3": {"status": "RUNNING", "spot": "yes"}}))
        cfg_ok, _ = rule.config({k: v for k, v in self.d.config.items() if k != "spend_guard"})
        asked, by_w, by_n, whys = evidence.describe_fleet(
            b, cfg_ok, {}, a=SimpleNamespace(status=str(sf)), clock=lambda: NOW + 5)
        self.assertEqual((asked, whys), (NOW + 5, []))
        self.assertEqual((by_w[A1]["status"], by_w[A1]["spot"]), ("TERMINATED", True))
        self.assertEqual((by_w[B1]["status"], by_w[B1]["spot"], by_w[B1]["machine_type"]), ("STOPPING", False, None))
        self.assertNotIn("spot", by_w[B2])
        self.assertEqual(by_n["fast-1"], by_w[A1])
        # Observations: preserve failed reading's prior at/shape/spot, peer's age, and None for never-read
        obs1 = evidence.update_observations({}, {A1: {"status": "RUNNING", "machine_type": MT, "spot": True},
                                                 B1: {"status": "TERMINATED", "machine_type": MT, "spot": True}}, NOW)
        obs2 = evidence.update_observations(obs1, {A1: None, B2: None}, NOW + 60)
        self.assertEqual(obs2[A1], {"at": NOW, "failed": True, "status": "RUNNING", "machine_type": MT, "spot": True})
        self.assertEqual(obs2[B1], {"at": NOW, "failed": False, "status": "TERMINATED", "machine_type": MT, "spot": True})
        self.assertEqual(obs2[B2], {"at": None, "failed": True, "status": None, "machine_type": None, "spot": None})
        g = copy.deepcopy(self.d.state["guard"])
        g["observations"] = obs2
        self.assertTrue(decoder.valid_guard(g))

    def test_describe_keeps_unknown_provisioning_model_and_malformed_shape_unknown(self):
        vm = self.d.config["vms"][0]
        for model in (None, "", "UNSPECIFIED", "FUTURE_MODEL", False, {}, []):
            with self.subTest(model=model):
                payload = {"status": "RUNNING", "machineType": "m/" + MT,
                           "scheduling": {"provisioningModel": model}}
                with patch.object(b, "gcloud", return_value=(0, json.dumps(payload))):
                    st, err = b.describe(vm)
                self.assertIsNone(err)
                self.assertNotIn("spot", st)
                obs = evidence.update_observations({}, {A1: st}, NOW)
                self.assertIsNone(obs[A1]["spot"])
                self.assertEqual(obs[A1]["machine_type"], MT)
        for shape in (None, "", "m/", 8, False, {}, [MT]):
            with self.subTest(shape=shape):
                payload = {"status": "RUNNING", "machineType": shape,
                           "scheduling": {"provisioningModel": "SPOT"}}
                with patch.object(b, "gcloud", return_value=(0, json.dumps(payload))):
                    st, err = b.describe(vm)
                self.assertIsNone(err)
                self.assertIsNone(st["machine_type"])
                obs = evidence.update_observations({}, {A1: st}, NOW)
                self.assertIsNone(obs[A1]["machine_type"])
                self.assertTrue(obs[A1]["spot"])

    def test_describe_legacy_preemptible_uses_spot_evidence(self):
        vm = self.d.config["vms"][0]
        for scheduling, want in (
            ({"provisioningModel": "STANDARD", "preemptible": True}, True),
            ({"preemptible": True}, True),
            ({"provisioningModel": "SPOT", "preemptible": False}, True),
            ({"provisioningModel": "STANDARD", "preemptible": False}, False),
            ({"provisioningModel": "STANDARD"}, False),
            ({"preemptible": False}, None),
            ({"preemptible": "true"}, None),
            ({"preemptible": 1}, None),
            ({"provisioningModel": "FUTURE_MODEL", "preemptible": True}, None),
            ({"provisioningModel": None, "preemptible": True}, None),
        ):
            with self.subTest(scheduling=scheduling):
                payload = {"status": "RUNNING", "machineType": "m/" + MT, "scheduling": scheduling}
                with patch.object(b, "gcloud", return_value=(0, json.dumps(payload))):
                    st, why = b.describe(vm)
                self.assertIsNone(why)
                self.assertEqual(st.get("spot"), want)
                obs = evidence.update_observations({}, {A1: st}, NOW)
                self.assertEqual(obs[A1]["spot"], want)
                machines = evidence.burst_limits._machines(self.snap()["policy"], obs, (), {}, NOW)
                codes = {c for _, c, *_ in machines[A1]["found"]}
                self.assertEqual("not-spot" in codes, want is False)

    def test_price_refresh_before_describes_missing_region_near_expiry_max_age_zero_and_readonly(self):
        # 1) Fresh mtime (5 s old) but missing required region (europe-west4) past review_by -> refreshes BEFORE asked_at
        self.d.config["vms"].append(examples.vm(W_ALT, name="fast-9", alias="fast-9", runner_prefix="fast-9"))
        self.d.f.gcp["roster"][W_ALT] = {"machine_type": MT, "usd_per_hour": 0.72}
        self.d.f.gcp["rates"]["review_by"] = NOW - 60
        write_prices(self.prices_file, [("c4a", "us-east5", 0.01)], NOW - 5)   # fresh mtime, missing europe-west4
        self.by_where[W_ALT] = {"status": "TERMINATED", "machine_type": MT, "spot": True}
        refreshed = []

        def slow_refresh(cfg, max_age=None):
            refreshed.append((self.clock[0], max_age, [v["name"] for v in cfg["vms"]]))
            self.clock[0] += 30   # slow price fetch must NOT age asked_at
            write_prices(self.prices_file, [("c4a", "us-east5", 0.01), ("c4a", "europe-west4", 0.008)], self.clock[0])
            return True, "refreshed"

        sn = self.snap()
        with patch.object(b, "refresh_prices", slow_refresh), patch.object(b, "statuses_of", self.fake_statuses_of):
            ev = evidence.gather(b, sn, self.args, read_queue=False, clock=lambda: self.clock[0])
        self.assertEqual(len(refreshed), 1)
        self.assertEqual(refreshed[0][1], 0, "forced refresh passes max_age=0")
        self.assertEqual(ev["asked_at"], NOW + 30, "asked_at sampled AFTER price refresh, right before describes")
        self.assertEqual(ev["observations"][W_ALT]["at"], NOW + 30)
        self.assertIn(("c4a", "europe-west4"), ev["dated_prices"])
        # 2) Near-expiry TSV (10780 s old, within 120 s of PRICE_S=10800) forces refresh too
        self.clock[0] = NOW
        write_prices(self.prices_file, [("c4a", "us-east5", 0.01), ("c4a", "europe-west4", 0.008)], NOW - 10780)
        refreshed.clear()
        with patch.object(b, "refresh_prices", slow_refresh), patch.object(b, "statuses_of", self.fake_statuses_of):
            evidence.gather(b, sn, self.args, read_queue=False, clock=lambda: self.clock[0])
        self.assertEqual(len(refreshed), 1)
        # 3) Readers (readonly=True) NEVER refresh prices: saved prices only
        refreshed.clear()
        write_prices(self.prices_file, [("c4a", "us-east5", 0.01)], NOW - 20000)
        with patch.object(b, "refresh_prices", slow_refresh), patch.object(b, "statuses_of", self.fake_statuses_of):
            ev_ro = evidence.gather(b, sn, self.args, readonly=True, read_queue=False, clock=lambda: self.clock[0])
        self.assertEqual(refreshed, [])
        self.assertEqual(list(ev_ro["dated_prices"]), [("c4a", "us-east5")])
        # 4) Real b.refresh_prices(..., max_age=0) bypasses fresh file st_mtime in nodes.fetch_spot_prices
        os.utime(self.prices_file, (NOW + 100, NOW + 100))   # mtime even ahead of wall clock
        with patch.object(nodes.shutil, "which", return_value=None):
            ok, why = b.refresh_prices(ev["bill_cfg"], max_age=0)
        self.assertEqual((ok, why), (False, "gcloud not installed"))

    def test_failed_describe_keeps_fresh_units_drops_preboot_and_readonly_never_pins(self):
        self.d.state["units"] = {A1: {"at": NOW - 30, "runners": ["fast-1-r1"]},
                                 B1: {"at": NOW - 30, "runners": ["fast-2-r1"]}}
        self.d.state["requests"] = {}
        self.by_where[A1] = None   # describe failed on A1
        self.by_where[B1] = {"status": "RUNNING", "machine_type": MT, "spot": True}
        sn = self.snap()
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", lambda vm: (True, {"fast-2-r1"})), \
                patch.object(live.time, "time", lambda: NOW):
            ev = evidence.gather(b, sn, self.args, actions=self.fake_actions(), clock=lambda: NOW)
            rd, err = live._finish_nonadmin_reading(ev["bill_cfg"], ev["view"], ev["raw_parts"], NOW)
        self.assertIsNone(err)
        self.assertIn("fast-1", ev["view"]["units"])
        self.assertFalse(rd["vm_runners"]["fast-1"]["unread"])
        self.assertEqual(rd["vm_runners"]["fast-1"]["online"], 1)
        # Pre-boot units (older than an open start request) ARE dropped even while unread
        self.d.state["requests"] = {A1: NOW - 10}
        sn2 = self.snap()
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", lambda vm: (True, {"fast-2-r1"})), \
                patch.object(live.time, "time", lambda: NOW):
            ev2 = evidence.gather(b, sn2, self.args, actions=self.fake_actions(), clock=lambda: NOW)
        self.assertNotIn("fast-1", ev2["view"]["units"])
        # Readonly gather never calls pin_node even when read_units fails on a running target VM
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", lambda vm: (False, set())), \
                patch.object(nodes, "pin_node", side_effect=AssertionError("reader must not pin")), \
                patch.object(live.time, "time", lambda: NOW):
            ev_ro = evidence.gather(b, sn2, self.args, readonly=True, actions=self.fake_actions(), clock=lambda: NOW)
        self.assertIsNotNone(ev_ro["raw_parts"])

    def test_delayed_boot_under_reused_name_and_settlement(self):
        # W_OLD ("fast-1") had an async start at NOW, then config replaced "fast-1" with W_REP
        old_vm = dict(self.d.state["guard"]["last_cfg"]["vms"][0], gcloud_configuration="old-cfg",
                      started_at=NOW, boot_s=300)
        self.d.state["guard"]["last_cfg"]["vms"][0]["gcloud_configuration"] = "old-cfg"
        self.d.state["requests"] = {A1: NOW}
        self.d.state["guard"]["pending_vms"] = {A1: old_vm}
        cfg_rep = copy.deepcopy(self.d.config)
        cfg_rep["vms"][0] = examples.vm(W_REP, name="fast-1", alias="fast-1", runner_prefix="fast-1",
                                        gcloud_configuration="new-cfg")
        self.by_where = {W_REP: {"status": "RUNNING", "machine_type": MT, "spot": True},
                         B1: {"status": "TERMINATED", "machine_type": MT, "spot": True},
                         B2: {"status": "TERMINATED", "machine_type": MT, "spot": True},
                         A1: {"status": "TERMINATED", "machine_type": MT, "spot": True}}
        state = copy.deepcopy(self.d.state)
        for t, a1_st, want_kept in (
            (NOW + 60, {"status": "TERMINATED", "machine_type": MT, "spot": True}, True),   # settling (< 3*boot_s)
            (NOW + 180, {"status": "RUNNING", "machine_type": MT, "spot": True}, True),     # delayed boot came up!
            (NOW + 1000, {"status": "RUNNING", "machine_type": MT, "spot": True}, True),    # past 3*boot_s, still up
            (NOW + 1060, None, True),                                                       # unread never settles
            (NOW + 1120, {"status": "TERMINATED", "machine_type": MT, "spot": True}, False),  # settled AND confirmed down
        ):
            self.clock[0] = t
            self.by_where[A1] = a1_st
            self.described.clear()
            sn = self.snap(config=cfg_rep, state=state, now=t)
            with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
                ev = evidence.gather(b, sn, self.args, read_queue=False, clock=lambda: self.clock[0])
            a1_calls = [c for c in self.described if c[1] == A1]
            self.assertEqual(len(a1_calls), 1, t)
            self.assertEqual(a1_calls[0][3], "old-cfg", "detached VM described with its own credentials")
            self.assertEqual(ev["statuses"]["fast-1"]["status"], "RUNNING", "replacement status never overwritten")
            self.assertEqual(A1 in ev["pending_vms"], want_kept, t)
            self.assertEqual(A1 in ev["away_requests"], want_kept, t)
            self.assertEqual(A1 in ev["requested"], want_kept, t)
            self.assertNotIn(W_REP, ev["requested"], "replacement inherits no open start request")
            # Persist through burst_guard.save and validate with burst_decode.valid_guard
            ev["view"]["guard"]["pending_vms"] = ev["pending_vms"]
            ev["view"]["guard"]["observations"] = ev["observations"]
            saved = bguard.save(ev["view"], ev["binding"])
            self.assertTrue(decoder.valid_guard(saved["guard"]))
            self.assertEqual(A1 in saved.get("requests", {}), want_kept, t)
            state = saved

    def test_stopped_relisted_vm_resets_clocks_and_power_and_isolates_requests(self):
        # A1 left earlier (not in saved["where"]), kept away with stale clocks, power=RUNNING, draining, held_restarts, dead, request
        st = copy.deepcopy(self.d.state)
        st["where"] = {"fast-1": W_REP, "fast-2": B1, "fast-3": B2}
        st["requests"] = {W_REP: NOW - 10, A1: NOW - 50}
        st["held_restarts"] = {A1: NOW - 400, W_REP: NOW - 20}
        st["dead"] = {A1: NOW - 300}
        for k in evidence.RELIST_STATE_CLOCKS:
            st[k] = {A1: NOW - 2000, W_REP: NOW - 15}
        st["rule"] = {"power": {A1: "RUNNING", W_REP: "RUNNING"}, "unpriced_since": {A1: NOW - 2000, W_REP: NOW - 15},
                      "draining": {A1: NOW - 400}, "held": [A1]}
        old_vm = dict(self.d.state["guard"]["last_cfg"]["vms"][0], started_at=NOW - 500, boot_s=300)
        st["guard"]["pending_vms"] = {A1: old_vm}
        cfg_re = copy.deepcopy(self.d.config)
        cfg_re["vms"][0] = examples.vm(W_REP, name="fast-1", alias="fast-1", runner_prefix="fast-1")
        cfg_re["vms"].append(examples.vm(A1, name="ret-1", alias="ret-1", runner_prefix="ret-1"))
        self.by_where = {W_REP: {"status": "RUNNING", "machine_type": MT, "spot": True},
                         A1: {"status": "TERMINATED", "machine_type": MT, "spot": True},
                         B1: {"status": "TERMINATED", "machine_type": MT, "spot": True},
                         B2: {"status": "TERMINATED", "machine_type": MT, "spot": True}}
        sn = self.snap(config=cfg_re, state=st)
        with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
            ev = evidence.gather(b, sn, self.args, read_queue=False, clock=lambda: NOW)
        self.assertEqual(ev["relisted"], {"ret-1"})
        for k in evidence.RELIST_STATE_CLOCKS:
            self.assertNotIn("ret-1", ev["view"][k], k)
            self.assertEqual(ev["view"][k]["fast-1"], NOW - 15, k)
        for k in evidence.RELIST_RULE_FIELDS:
            self.assertNotIn("ret-1", ev["view"]["rule"][k], k)
            self.assertEqual(ev["view"]["rule"][k]["fast-1"], "RUNNING" if k == "power" else NOW - 15, k)
        # Intent & request survive under the relisted VM's new name, and active request keeps it in pending_vms
        self.assertEqual(ev["view"]["requests"], {"fast-1": NOW - 10, "ret-1": NOW - 50})
        self.assertEqual(ev["view"]["held_restarts"]["ret-1"], NOW - 400)
        self.assertEqual(ev["view"]["rule"]["draining"]["ret-1"], NOW - 400)
        self.assertIn(A1, ev["pending_vms"])
        self.assertEqual(ev["pending_vms"][A1]["name"], "ret-1")
        # Stale vm['name']=='fast-1' on relisted TERMINATED A1 with NO request of its own drops from pending_vms
        next_p, _ = evidence.settle_pending(ev["bill_cfg"], {A1: old_vm}, {"fast-1": NOW + 100}, {}, self.by_where, NOW + 120)
        self.assertEqual(next_p, {})
        self.assertEqual(evidence.requested_wheres(ev["bill_cfg"], {}, {}), set())

    def test_detached_login_borrowing_and_yard_joining_closing_bill(self):
        # 1) Detached VM known only from bill['owed'] borrows login of a listed VM in its project first
        cfg = copy.deepcopy(self.d.config)
        cfg["vms"][0]["gcloud_configuration"] = "cfg-pa"
        cfg["vms"][1]["gcloud_configuration"] = "cfg-pb"
        cfg_ok, _ = rule.config({k: v for k, v in cfg.items() if k != "spend_guard"})
        sn = self.snap(config=cfg)
        bill = {"at": NOW - 60, "where": {}, "owed": {W_ALT: [NOW - 120, NOW - 60]}, "sizes": {W_ALT: [8, "c4a"]}}
        away = evidence.detached_vms(sn["policy"], bill, None, cfg_ok)
        self.assertEqual(away[W_ALT]["gcloud_configuration"], "cfg-pa")
        # 2) CI VM joining the yard: billed once as it joins, unpriced debt named, never billed on later ticks
        y_priced = "example-pa/us-east5-a/joining-1"
        y_unpriced = "example-pb/us-east5-b/joining-2"
        last_vms = [examples.vm(y_priced, name="j1", alias="j1", runner_prefix="j1", usd_per_hour=1.0, spot=False),
                    examples.vm(y_unpriced, name="j2", alias="j2", runner_prefix="j2", spot=True)]
        last_cfg = dict(cfg_ok, vms=cfg_ok["vms"] + last_vms)
        bill_join = {"at": NOW - 3600, "where": {}, "running": [y_priced], "off": {},
                     "unbilled": {}, "owed": {y_unpriced: [NOW - 7200, NOW - 3600]}, "sizes": {y_unpriced: [8, "c4a"]}}
        rows, still_owed = evidence.settle_joining_yard(
            bill_join, {y_priced, y_unpriced}, cfg_ok, last_cfg, {}, NOW, prices={})
        self.assertEqual([(r["vm"], r["where"], round(r["usd"], 2)) for r in rows], [("j1", y_priced, 1.0)])
        self.assertEqual(still_owed, {y_unpriced: [NOW - 7200, NOW - 3600]})
        # After charge() runs without yard machines, both are dropped from bill and never billed again
        after = billing.charge({"bill": bill_join, "uncommitted": []}, None, cfg_ok, {}, self.by_where, [], NOW, NOW, {}, {})
        self.assertEqual(evidence.settle_joining_yard(after["bill"], {y_priced, y_unpriced}, cfg_ok, last_cfg, {}, NOW + 3600),
                         ([], {}))

    def test_legacy_parity_and_adoption_still_refused(self):
        self.assertFalse(decoder.ADOPTION_ALLOWED)
        for rel in ("lib/burst.py", "lib/burst_live.py", "lib/burst_nodes.py", "bin/burst"):
            self.assertNotIn("burst_evidence", (B.parent.parent / rel).read_text(encoding="utf-8"), rel)

    def test_review_settle_pending_last_cfg_boot_s_and_missing_bars(self):
        # Findings 1, 8 & 9: unlisted away_requests honor per-VM boot_s in last_cfg and survive valid_guard last_cfg shapes
        cfg_ok, _ = rule.config({k: v for k, v in self.d.config.items() if k != "spend_guard"})
        bcfg = dict(cfg_ok, vms=[v for v in cfg_ok["vms"] if rule.where(v) != A1])
        last_600 = copy.deepcopy(cfg_ok)
        last_600["vms"][0]["bars"] = {"boot_s": 600}
        # At NOW + 1000 (past 3 * 300 = 900, before 3 * 600 = 1800), A1 must still be settling!
        np1, na1 = evidence.settle_pending(bcfg, {}, {}, {A1: NOW}, {A1: {"status": "TERMINATED"}}, NOW + 1000, last_cfg=last_600)
        self.assertEqual(na1, {A1: NOW})
        self.assertEqual(np1[A1]["boot_s"], 600)
        # Past 3 * 600 = 1800 and confirmed down -> settles cleanly
        np2, na2 = evidence.settle_pending(bcfg, {}, {}, {A1: NOW}, {A1: {"status": "TERMINATED"}}, NOW + 1800, last_cfg=last_600)
        self.assertEqual((np2, na2), ({}, {}))
        # valid_guard-accepted last_cfg shapes without bars / without boot_s / with vm["bars"]=None must not raise
        lc_no_bars = {k: v for k, v in cfg_ok.items() if k != "bars"}
        lc_partial = dict(cfg_ok, bars={})
        lc_none_vmbars = copy.deepcopy(cfg_ok)
        lc_none_vmbars["vms"][0]["bars"] = None
        for lc in (lc_no_bars, lc_partial, lc_none_vmbars):
            np_x, na_x = evidence.settle_pending(
                bcfg if lc is not lc_partial else dict(bcfg, bars={}), {}, {}, {A1: NOW},
                {A1: {"status": "TERMINATED"}}, NOW + 100, last_cfg=lc)
            self.assertEqual(na_x, {A1: NOW})
            if lc is not lc_none_vmbars:
                self.assertIn(A1, np_x)

    def test_review_duplicate_yard_key_torn_entry_excluded_from_detached_and_observations(self):
        # Finding 2: duplicate "yard" key holding a torn instance-only entry excludes yard-2 from away, describes & observations
        y2 = "example-pa/us-east5-a/yard-2"
        y2_vm = examples.vm(y2, name="yard-2", alias="yard-2", runner_prefix="yard-2")
        cfg_y2 = copy.deepcopy(self.d.config)
        cfg_y2["vms"].append(y2_vm)
        st = copy.deepcopy(self.d.state)
        st["bill"] = {"at": NOW - 60, "where": {}, "owed": {y2: [NOW - 120, NOW - 60]}, "sizes": {y2: [8, "c4a"]}}
        st["guard"]["observations"][y2] = {"at": NOW - 30, "failed": False, "status": "RUNNING", "machine_type": MT, "spot": True}
        gcp_txt = json.dumps(self.d.f.gcp)
        dup_budgets = '{"gcp": {"yard": [{"instance": "yard-2"}], ' + gcp_txt[1:] + "}"
        sn = self.snap(config=cfg_y2, state=st, budgets=dup_budgets)
        self.by_where[y2] = {"status": "RUNNING", "machine_type": MT, "spot": True}
        with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
            ev = evidence.gather(b, sn, self.args, read_queue=False, clock=lambda: NOW)
        self.assertIn(y2, ev["yard"])
        self.assertNotIn(y2, {rule.where(v) for v in ev["bill_cfg"]["vms"]})
        self.assertNotIn(y2, ev["away"])
        self.assertNotIn(y2, ev["observations"])
        self.assertNotIn(y2, {w for _, w, *_ in self.described})

    def test_review_gather_prices_rejects_undated_zero_and_nan_tsv_rows(self):
        # Finding 3: gather() derives prices from validated dated_prices, never undated load_prices()
        stamp = dt.datetime.fromtimestamp(NOW - 30, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.prices_file.write_text(
            "c4a\tus-east5\t0\t0\t0.000000\t%s\n"
            "c4a\teurope-west4\t0\t0\t0.001000\n"
            "n4a\tus-east5\t0\t0\tnan\t%s\n" % (stamp, stamp))
        sn = self.snap()
        with patch.object(b, "statuses_of", self.fake_statuses_of):
            ev = evidence.gather(b, sn, self.args, readonly=True, read_queue=False, clock=lambda: NOW)
        self.assertEqual(ev["dated_prices"], {})
        self.assertEqual(ev["prices"], {})
        # And valid dated row passes through into ev["prices"]
        write_prices(self.prices_file, [("c4a", "us-east5", 0.012)], NOW - 30)
        with patch.object(b, "statuses_of", self.fake_statuses_of):
            ev2 = evidence.gather(b, sn, self.args, readonly=True, read_queue=False, clock=lambda: NOW)
        self.assertEqual(ev2["prices"], {("c4a", "us-east5"): 0.012})

    def test_review_unnamed_prunes_stale_and_preboot_units_and_skip_units_clears_unread_clock(self):
        # Findings 4, 5, 11 & 12:
        # 1) Stopped unnamed VM drops cached units (never reads online)
        st = copy.deepcopy(self.d.state)
        st["units"] = {A1: {"at": NOW - 30, "runners": ["fast-1-r1"]}}
        st["requests"] = {}
        self.by_where[A1] = {"status": "TERMINATED", "machine_type": MT, "spot": True}
        sn = self.snap(state=st, budgets="{corrupt")
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", side_effect=AssertionError("unnamed must not ssh")), \
                patch.object(live.time, "time", lambda: NOW):
            ev = evidence.gather(b, sn, self.args, actions=self.fake_actions(), clock=lambda: NOW)
            rd, err = live._finish_nonadmin_reading(ev["bill_cfg"], ev["view"], ev["raw_parts"], NOW)
        self.assertIsNone(err)
        self.assertNotIn("fast-1", ev["view"]["units"])
        self.assertEqual(rd["vm_runners"]["fast-1"]["online"], 0)
        # 2) Rebooting unnamed VM drops pre-boot units so overdue() does NOT falsely pop its open start request
        st2 = copy.deepcopy(self.d.state)
        st2["units"] = {A1: {"at": NOW - 30, "runners": ["fast-1-r1"]}}
        st2["requests"] = {A1: NOW - 10}
        self.by_where[A1] = {"status": "RUNNING", "machine_type": MT, "spot": True}
        sn2 = self.snap(state=st2, budgets="{corrupt")
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", side_effect=AssertionError("unnamed must not ssh")), \
                patch.object(live.time, "time", lambda: NOW):
            ev2 = evidence.gather(b, sn2, self.args, actions=self.fake_actions(), clock=lambda: NOW)
            rd2, _ = live._finish_nonadmin_reading(ev2["bill_cfg"], ev2["view"], ev2["raw_parts"], NOW)
            ev2["view"].setdefault("rule", {})
            live.overdue(b, ev2["bill_cfg"], ev2["statuses"], rd2, ev2["view"], NOW, True, skip_units=ev2["skip_units"])
        self.assertNotIn("fast-1", ev2["view"]["units"])
        self.assertEqual(ev2["view"]["requests"], {"fast-1": NOW - 10})
        # 3) _units_unread clears units_unread_since when skipped so recovery does not fire immediate dead/alarm
        st_u = {"requests": {}, "rule": {}, "units_unread_since": {"fast-1": NOW - 1000},
                "alarms": {live.UNITS_UNREAD + "fast-1": NOW - 100}, "alarms_due": {}}
        rd_unr = {"vm_runners": {n: {"online": 0, "all_online": 0, "unread": True} for n in ("fast-1", "fast-2", "fast-3")}}
        sts_down = {"fast-1": {"status": "TERMINATED"}, "fast-2": {"status": "TERMINATED"}, "fast-3": {"status": "TERMINATED"}}
        live.overdue(b, ev["bill_cfg"], sts_down, rd_unr, st_u, NOW, True, skip_units={"fast-1"})
        self.assertNotIn("fast-1", st_u["units_unread_since"])
        self.assertNotIn(live.UNITS_UNREAD + "fast-1", st_u["alarms"])
        sts_up = {"fast-1": {"status": "RUNNING"}, "fast-2": {"status": "TERMINATED"}, "fast-3": {"status": "TERMINATED"}}
        dead = live.overdue(b, ev["bill_cfg"], sts_up, rd_unr, st_u, NOW + 60, True, skip_units=())
        self.assertEqual(dead, [])
        self.assertEqual(st_u["units_unread_since"]["fast-1"], NOW + 60)
        self.assertNotIn(live.UNITS_UNREAD + "fast-1", st_u["alarms_due"])

    def test_review_borrow_login_no_mix_and_settle_joining_yard_prefers_current_cfg(self):
        # Finding 6: _borrow_login never mixes top-level cfg gcloud_account onto a project-matched VM
        cfg_raw = copy.deepcopy(self.d.config)
        cfg_raw.pop("spend_guard", None)
        cfg_raw.pop("gcloud_configuration", None)
        cfg_raw["gcloud_account"] = "acct-b"
        cfg_raw["vms"][0]["gcloud_configuration"] = "cfg-pa"
        cfg_raw["vms"][0]["gcloud_account"] = None
        cfg_ok, err = rule.config(cfg_raw)
        self.assertIsNone(err)
        sn = self.snap(config=dict(cfg_raw, spend_guard=True))
        bill = {"at": NOW - 60, "where": {}, "owed": {W_ALT: [NOW - 120, NOW - 60]}, "sizes": {W_ALT: [8, "c4a"]}}
        away = evidence.detached_vms(sn["policy"], bill, None, cfg_ok)
        self.assertEqual(away[W_ALT].get("gcloud_configuration"), "cfg-pa")
        self.assertIsNone(away[W_ALT].get("gcloud_account"))
        # Finding 7: settle_joining_yard prefers current cfg entry over stale last_cfg entry
        y_join = "example-pa/us-east5-a/joining-cur"
        cur_vm = examples.vm(y_join, name="j-cur", alias="j-cur", runner_prefix="j-cur", usd_per_hour=2.0, spot=False)
        old_vm = examples.vm(y_join, name="j-old", alias="j-old", runner_prefix="j-old", usd_per_hour=1.0, spot=False)
        bill_j = {"at": NOW - 3600, "where": {}, "running": [y_join], "off": {}, "unbilled": {}, "owed": {}, "sizes": {}}
        rows, _ = evidence.settle_joining_yard(
            bill_j, {y_join}, dict(cfg_ok, vms=[cur_vm]), dict(cfg_ok, vms=[old_vm]), {}, NOW, prices={})
        self.assertEqual([(r["vm"], round(r["usd"], 2)) for r in rows], [("j-cur", 2.0)])

    def test_review_all_yard_cache_survives_save_decode_and_config_repair(self):
        cfg = dict(self.d.config, vms=[examples.vm(YARD, name="yard-1", alias="yard-1", runner_prefix="yard-1")])
        state = copy.deepcopy(self.d.state)
        state.update(where={"yard-1": YARD}, requests={A1: NOW - 50},
                     held_restarts={B1: NOW - 400}, dead={B2: NOW - 300})
        for key in evidence.RELIST_STATE_CLOCKS:
            state[key] = {A1: NOW - 2000}
        state["rule"] = {"power": {A1: "RUNNING"}, "unpriced_since": {A1: NOW - 2000},
                         "draining": {B1: NOW - 400}, "held": [B1]}
        sn = self.snap(config=cfg, state=state)
        self.assertEqual((sn["mode"], sn["writable"]), ("guarded", True))
        with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
            ev = evidence.gather(b, sn, self.args, readonly=True, read_queue=False, clock=lambda: NOW)
        self.assertEqual(ev["bill_cfg"]["vms"], [])
        self.assertNotIn(YARD, {w for _, w, *_ in self.described})
        ev["view"]["guard"].update(last_cfg=ev["bill_cfg"], observations=ev["observations"], pending_vms=ev["pending_vms"])
        saved = bguard.save(ev["view"], ev["binding"])
        for cfg_reads in (False, True):
            self.assertTrue(decoder.valid_guard(saved["guard"], cfg_reads=cfg_reads))
        for current in (cfg, "{corrupt", self.d.config):
            again = self.snap(config=current, state=saved)
            self.assertEqual((again["mode"], again["writable"]), ("guarded", True))
            self.assertNotIn("state-unread", {c for c, _ in again["faults"]})
            if current is self.d.config:
                self.assertEqual(saved["where"], {})
                self.assertEqual(saved["guard"]["last_cfg"]["vms"], [])
                self.by_where[A1] = {"status": "RUNNING", "machine_type": MT, "spot": True}
            with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
                ev_again = evidence.gather(b, again, self.args, readonly=True, read_queue=False, clock=lambda: NOW)
            if current is self.d.config:
                self.assertEqual(ev_again["relisted"], {"fast-1", "fast-2", "fast-3"})
                view = ev_again["view"]
                for key in evidence.RELIST_STATE_CLOCKS:
                    self.assertNotIn("fast-1", view[key], key)
                for key in evidence.RELIST_RULE_FIELDS:
                    self.assertNotIn("fast-1", view["rule"][key], key)
                self.assertEqual(view["requests"], {"fast-1": NOW - 50})
                self.assertEqual(view["held_restarts"], {"fast-2": NOW - 400})
                self.assertEqual(view["rule"]["draining"], {"fast-2": NOW - 400})
                self.assertEqual(view["rule"]["held"], ["fast-2"])
                self.assertEqual(view["dead"], {"fast-3": NOW - 300})
                rd = {"vm_runners": {v["name"]: {"online": 0, "all_online": 0, "unread": True}
                                     for v in ev_again["bill_cfg"]["vms"]}}
                guard = evidence.burst_limits.Guard(again["policy"], {
                    "accounts": {a: {"state": "run"} for a in ("A", "B")}}, ev_again["bill_cfg"])
                dead = live.overdue(b, ev_again["bill_cfg"], ev_again["statuses"], rd, view, NOW, True, guard=guard)
                self.assertEqual(dead, [])
                self.assertEqual(view["units_unread_since"]["fast-1"], NOW)
                self.assertNotIn(live.UNITS_UNREAD + "fast-1", view.get("alarms_due", {}))
            ev_again["view"]["guard"].update(last_cfg=ev_again["bill_cfg"], observations=ev_again["observations"],
                                               pending_vms=ev_again["pending_vms"])
            saved = bguard.save(ev_again["view"], ev_again["binding"])
        # Only the internal cache may be empty; its other fields still validate normally.
        user_cfg = {k: v for k, v in ev["bill_cfg"].items()
                    if v is not None or k not in ("runner_labels", "prices_file", "exclude_labels")}
        self.assertIn("vms", rule.config(user_cfg)[1])
        for key, bad in (("repo", None), ("bars", {"boot_s": -1}), ("vms", None)):
            broken = copy.deepcopy(ev["view"]["guard"])
            broken["last_cfg"][key] = bad
            self.assertFalse(decoder.valid_guard(broken, cfg_reads=True), key)
        lost_places = dict(self.d.state, where={})
        self.assertEqual(self.snap(state=lost_places)["mode"], "fault")

    def test_review_skipped_unit_clock_resets_without_queue_reading_before_recovery(self):
        cfg = self.snap()["cfg"]
        state = {"requests": {}, "rule": {}, "units_unread_since": {"fast-1": NOW - 1000, "fast-2": NOW - 1000}}
        sts = {"fast-1": {"status": "RUNNING"}, "fast-2": {"status": "TERMINATED"}, "fast-3": {"status": "TERMINATED"}}
        self.assertEqual(live.overdue(b, cfg, sts, None, state, NOW, True, skip_units={"fast-1"}), [])
        self.assertNotIn("fast-1", state["units_unread_since"])
        self.assertEqual(state["units_unread_since"]["fast-2"], NOW - 1000)
        rd = {"vm_runners": {n: {"online": 0, "all_online": 0, "unread": True} for n in sts}}
        dead = live.overdue(b, cfg, sts, rd, state, NOW + 60, True)
        self.assertEqual(dead, [])
        self.assertEqual(state["units_unread_since"]["fast-1"], NOW + 60)
        self.assertNotIn("fast-1", state.get("dead", {}))
        self.assertNotIn(live.UNITS_UNREAD + "fast-1", state.get("alarms_due", {}))

    def test_review_nested_duplicate_yard_values_exclude_every_intact_identity(self):
        y2 = "example-pa/us-east5-a/yard-2"
        cfg = dict(self.d.config, vms=self.d.config["vms"] + [examples.vm(y2, name="yard-2", alias="yard-2", runner_prefix="yard-2")])
        state = copy.deepcopy(self.d.state)
        state["guard"]["observations"][y2] = {"at": NOW - 30, "failed": False, "status": "RUNNING", "machine_type": MT, "spot": True}
        self.by_where[y2] = {"status": "RUNNING", "machine_type": MT, "spot": True}
        gcp = dict(self.d.f.gcp, yard=[])
        for torn in ('[{"where":"%s","where":"%s"}]' % (y2, YARD),
                     '[{"nested":{"where":"%s"},"nested":[{"where":"%s"}]}]' % (y2, YARD)):
            with self.subTest(torn=torn):
                budgets = json.dumps({"gcp": gcp}).replace('"yard": []', '"yard": ' + torn)
                sn = self.snap(config=cfg, state=state, budgets=budgets)
                self.assertTrue(sn["policy"]["freeze"])
                self.described.clear()
                with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
                    ev = evidence.gather(b, sn, self.args, readonly=True, read_queue=False, clock=lambda: NOW)
                self.assertTrue({YARD, y2} <= ev["yard"])
                self.assertNotIn(y2, {rule.where(v) for v in ev["bill_cfg"]["vms"]})
                self.assertNotIn(y2, ev["observations"])
                self.assertNotIn(y2, ev["away"])
                self.assertNotIn(y2, {w for _, w, *_ in self.described})
                self.assertEqual(ev["target_cfg"]["vms"], [])

    def evidence_of(self, sn, **kw):
        self.described.clear()
        with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
            return evidence.gather(b, sn, self.args, read_queue=False, clock=lambda: self.clock[0], **kw)

    def test_landing_one_yard_set_bills_no_machine_twice(self):
        # The torn entry's project is known only from an old observation, so the config's VMs alone cannot place it.
        old = "example-pz/us-east5-b/gone-1"
        state = copy.deepcopy(self.d.state)
        state["guard"]["observations"][old] = {"at": NOW - 900, "failed": False, "status": "TERMINATED",
                                               "machine_type": MT, "spot": True}
        sn = self.snap(state=state, budgets={"gcp": dict(self.d.f.gcp, yard=[YARD, "example-pz/fast-2"])})
        ev = self.evidence_of(sn, readonly=True)
        billed = {rule.where(v) for v in ev["bill_cfg"]["vms"]}
        self.assertEqual(ev["yard"], {YARD})
        self.assertIn(B1, billed)
        self.assertNotIn("fast-2", sn["policy"]["yard"])
        self.assertEqual(ev["yard"] & (billed | set(ev["away"]) | set(ev["observations"])), set())
        self.assertEqual(ev["yard"] & {w for _, w, *_ in self.described}, set())

    def test_torn_yard_project_keeps_running_peer_billed_and_counted(self):
        old = "example-pz/us-east5-b/gone-1"
        state = copy.deepcopy(self.d.state)
        state["bill"] = {"at": NOW, "where": {}, "running": [B1, old], "sizes": {B1: [8, "c4a"], old: [8, "c4a"]}}
        self.by_where.update({w: {"status": "RUNNING", "last_start": NOW - 600, "machine_type": MT, "spot": True}
                              for w in (B1, old)})
        rows = []
        for tick in range(1, 21):
            self.clock[0] = now = NOW + tick * 60
            sn = self.snap(state=state, rows=rows, budgets={"gcp": dict(self.d.f.gcp, yard=[YARD, "example-pz/fast-2"])})
            ev = self.evidence_of(sn, readonly=True)
            self.assertEqual(ev["yard"], {YARD})
            self.assertIn("fast-2", sn["policy"]["unnamed"])
            self.assertEqual(ev["target_cfg"]["vms"], [])
            self.assertEqual(sum(w == B1 for _, w, *_ in self.described), 1)
            closing, owed = evidence.settle_joining_yard(
                ev["view"].get("bill"), ev["yard"], sn["cfg"], state["guard"]["last_cfg"], {}, now, prices=ev["prices"])
            self.assertEqual((closing, owed), ([], {}))
            charged = billing.charge(ev["view"], sn["track"], ev["bill_cfg"], ev["away"], ev["statuses_by_where"],
                                     rows, ev["asked_at"], now, ev["prices"], billing.rates(sn["policy"]))
            rows += charged["uncommitted"]
            machines = evidence.burst_limits._machines(sn["policy"], ev["observations"], ev["requested"], ev["dated_prices"], now)
            self.assertTrue(machines[B1]["up"])
            self.assertEqual(machines[B1]["vcpus"], 8)
            judged = evidence.burst_limits.evaluate(sn["policy"], charged["track"], rows, [], ev["observations"],
                                                   ev["requested"], ev["dated_prices"], sn["saved"], now)
            self.assertNotIn("vm-unread", judged["accounts"]["B"]["reasons"])
            ev["view"].update(bill=charged["bill"], uncommitted=[])
            ev["view"]["guard"].update(track=charged["track"], saved=judged["saved"], observations=ev["observations"],
                                      last_cfg=ev["bill_cfg"])
            state = bguard.save(ev["view"], ev["binding"])
        self.assertEqual(sum(r["seconds"] for r in rows if r["where"] == B1), 1200)

    def test_landing_torn_yard_entry_ends_a_detached_start_request(self):
        y2 = "example-pa/us-east5-a/yard-two"
        sn = self.snap(budgets={"gcp": dict(self.d.f.gcp, yard=[YARD, {"instance": "yard-two"}])})
        away = copy.deepcopy(sn["binding"].away)
        away.setdefault("state", {})["requests"] = {y2: NOW - 9000}
        sn["binding"] = bguard.Binding(sn["binding"].places, away)
        ev = self.evidence_of(sn, readonly=True)
        self.assertIn(y2, ev["yard"])
        self.assertNotIn(y2, ev["away_requests"])
        self.assertNotIn(y2, ev["requested"])

    def test_landing_observation_of_a_settled_machine_is_dropped(self):
        gone = "example-pa/us-east5-a/gone-1"
        state = copy.deepcopy(self.d.state)
        for w in (gone, A1):
            state["guard"]["observations"][w] = {"at": NOW - 900, "failed": False, "status": "TERMINATED",
                                                 "machine_type": MT, "spot": True}
        ev = self.evidence_of(self.snap(state=state), readonly=True)
        self.assertNotIn(gone, ev["observations"])
        self.assertIn(A1, ev["observations"])

    def test_landing_price_refresh_skips_unlisted_families_and_says_why_it_failed(self):
        policy = {"rates": {"review_by": NOW - 1}}
        spot = dict(examples.vm(A1, name="fast-1", alias="fast-1", runner_prefix="fast-1"), spot=True)
        for shape, calls in (("t2a-standard-8", 0), (MT, 1)):
            asked, err = [], io.StringIO()
            obs = {A1: {"machine_type": shape}}
            fake = SimpleNamespace(prices_path=lambda cfg, a: self.root / "none.tsv",
                                   refresh_prices=lambda cfg, max_age=None: asked.append(max_age) or (False, "HTTP 403"))
            with patch.object(evidence.sys, "stderr", err):
                evidence.maybe_refresh_prices(fake, policy, {"vms": [spot]}, {}, NOW, obs=obs)
            self.assertEqual(asked, [0] * calls, shape)
            self.assertEqual(err.getvalue(), "burst: WARN Spot prices not refreshed (HTTP 403)\n" * calls, shape)

    def test_landing_named_price_table_is_never_refreshed(self):
        asked = []
        fake = SimpleNamespace(prices_path=lambda cfg, a: Path(a.prices), refresh_prices=lambda cfg, max_age=None: asked.append(1))
        spot = dict(examples.vm(A1, name="fast-1", alias="fast-1", runner_prefix="fast-1"), spot=True)
        got = evidence.maybe_refresh_prices(fake, {"rates": {"review_by": NOW - 1}}, {"vms": [spot]}, {}, NOW,
                                            a=SimpleNamespace(prices="old.tsv"))
        self.assertEqual((got, asked), ({}, []))

    def test_landing_vm_moved_to_the_yard_list_drains_no_account(self):
        # burst.json still lists it and the recorded map does not hold it: nothing describes it as CI from now on.
        sn = self.snap(budgets={"gcp": dict(self.d.f.gcp, yard=[YARD, B1])})
        ev = self.evidence_of(sn, readonly=True)
        self.assertNotIn(B1, ev["observations"])
        machines = evidence.burst_limits._machines(sn["policy"], ev["observations"], ev["requested"], ev["dated_prices"], NOW)
        self.assertNotIn(B1, machines)
        self.assertIn(A1, machines)
        self.assertEqual([c for m in machines.values() for _, c, *_ in m["found"] if c == "vm-unread"], [])

    def test_landing_reader_names_unread_units_and_an_old_reading_is_refused(self):
        self.by_where[A1]["status"] = "RUNNING"
        err = io.StringIO()
        with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe), \
                patch.object(nodes, "read_units", lambda vm: (False, [])), \
                patch.object(nodes, "pin_node", side_effect=AssertionError("a reader pins nothing")), \
                patch.object(live.sys, "stderr", err):
            ev = evidence.gather(b, self.snap(), self.args, readonly=True, actions=self.fake_actions(), clock=lambda: NOW)
        self.assertIn("burst: WARN fast-1 units unreadable over ssh\n", err.getvalue())
        for age, refused in ((90, False), (91, True)):
            rd, why = live._finish_nonadmin_reading(ev["bill_cfg"], copy.deepcopy(ev["view"]), ev["raw_parts"], NOW + age, readonly=True)
            self.assertEqual((rd is None, bool(why)), (refused, refused), (age, why))

    def test_landing_start_request_gets_a_fresh_grace_once_authorized_again(self):
        sn = self.snap()
        ev = self.evidence_of(sn, readonly=True)
        cfg, view = ev["bill_cfg"], ev["view"]
        boot_s = rule.vm_bars(cfg, cfg["vms"][0])["boot_s"]
        view["requests"] = {"fast-1": NOW - 60}
        view.setdefault("rule", {})
        sts = dict(ev["statuses"], **{"fast-1": {"status": "RUNNING"}})
        rd = {"vm_runners": {v["name"]: {"online": 0, "all_online": 0, "unread": v["name"] == "fast-1"} for v in cfg["vms"]}}
        guard = evidence.burst_limits.Guard(sn["policy"], {"accounts": {a: {"state": "run"} for a in ("A", "B")}}, cfg)

        def dead(now, skip=()):
            return live.overdue(b, cfg, sts, rd, view, now, True, guard=guard, skip_units=skip)
        later = NOW + 5 * boot_s
        self.assertEqual(dead(later, {"fast-1"}), [])
        self.assertEqual(dead(later + 60), [])
        self.assertIn("fast-1", view["requests"])
        self.assertNotIn("start failed: fast-1", view.get("alarms_due") or {})
        self.assertEqual(dead(later + 60 + 3 * boot_s), ["fast-1"])

    def test_review_malformed_gcp_containers_preserve_yard_exclusion(self):
        y2 = "example-pa/us-east5-a/yard-2"
        cfg = dict(self.d.config, vms=self.d.config["vms"] + [examples.vm(y2, name="yard-2", alias="yard-2", runner_prefix="yard-2")])
        state = copy.deepcopy(self.d.state)
        state["guard"]["observations"][y2] = {"at": NOW - 30, "failed": False, "status": "RUNNING", "machine_type": MT, "spot": True}
        self.by_where[y2] = {"status": "RUNNING", "machine_type": MT, "spot": True}
        for gcp in ([{"yard": [y2]}], [[{"yard": [y2]}]], [None, {"yard": [y2]}]):
            with self.subTest(gcp=gcp):
                sn = self.snap(config=cfg, state=state, budgets={"gcp": gcp})
                self.assertTrue(sn["policy"]["freeze"])
                self.assertTrue(sn["policy"]["why"])
                self.described.clear()
                with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
                    ev = evidence.gather(b, sn, self.args, readonly=True, read_queue=False, clock=lambda: NOW)
                self.assertTrue({YARD, y2} <= ev["yard"])
                self.assertNotIn(y2, {rule.where(v) for v in ev["bill_cfg"]["vms"]})
                self.assertNotIn(y2, ev["observations"])
                self.assertNotIn(y2, ev["away"])
                self.assertNotIn(y2, {w for _, w, *_ in self.described})
                self.assertEqual(ev["target_cfg"]["vms"], [])

    def test_review_fallback_normalizes_omitted_and_partial_bars_through_reading(self):
        for bars in (None, {}, {"seen_s": 99}):
            with self.subTest(bars=bars):
                state = copy.deepcopy(self.d.state)
                if bars is None:
                    state["guard"]["last_cfg"].pop("bars", None)
                else:
                    state["guard"]["last_cfg"]["bars"] = bars
                original = copy.deepcopy(state)
                sn = self.snap(config="{corrupt", state=state)
                self.assertEqual((sn["mode"], sn["writable"]), ("guarded", True))
                with patch.object(b, "statuses_of", self.fake_statuses_of), patch.object(b, "describe", self.fake_describe):
                    ev = evidence.gather(b, sn, self.args, readonly=True, actions=self.fake_actions(), clock=lambda: NOW)
                rd, why = live._finish_nonadmin_reading(ev["bill_cfg"], ev["view"], ev["raw_parts"], NOW, readonly=True)
                self.assertIsNone(why)
                self.assertIsNotNone(rd)
                self.assertEqual(ev["bill_cfg"]["bars"], dict(rule.BARS, **(bars or {})))
                self.assertEqual(ev["target_cfg"]["vms"], [])
                self.assertEqual(sn["state"], original)
                self.assertEqual(sn["files"]["state"]["text"], json.dumps(original))

    def test_review_gather_handles_first_use_preview_and_corrupt_state_without_crashing(self):
        # Finding 10: snap["view"] is None on first-use legacy preview and corrupt-state fault snapshots
        legacy_state = {"bill": {"at": NOW - 60, "running": ["fast-1"], "where": {"fast-1": A1}},
                        "requests": {"fast-1": NOW - 30}, "rule": {}}
        sn_first = decoder.decode(
            {"config": json.dumps(self.d.config), "arm": json.dumps({"armed": True, "at": NOW - 60}),
             "state": json.dumps(legacy_state), "budgets": json.dumps({"gcp": self.d.f.gcp})},
            NOW, valid_state=live.valid_state, rows=[], preview=True)
        self.assertEqual((sn_first["mode"], sn_first["first_use"], sn_first["view"]), ("unadopted", True, None))
        with patch.object(b, "statuses_of", self.fake_statuses_of), \
                patch.object(nodes, "read_units", side_effect=AssertionError("unverified map must not ssh")):
            ev1 = evidence.gather(b, sn_first, self.args, readonly=True, actions=self.fake_actions(), clock=lambda: NOW)
        self.assertEqual((ev1["away"], ev1["pending_vms"], ev1["target_cfg"]["vms"]), ({}, {}, []))
        self.assertEqual(ev1["observations"][A1]["status"], "TERMINATED")
        # Corrupt state (mode == "fault", view is None, malformed guard/bill/requests)
        corrupt_state = {"where": {"fast-1": A1}, "guard_stops": {}, "bill": "bad", "requests": [],
                         "guard": {"pending_vms": "bad", "observations": "bad", "last_cfg": "bad"}}
        sn_fault = self.snap(state=corrupt_state)
        self.assertEqual((sn_fault["mode"], sn_fault["view"]), ("fault", None))
        with patch.object(b, "statuses_of", self.fake_statuses_of):
            ev2 = evidence.gather(b, sn_fault, self.args, readonly=True, read_queue=False, clock=lambda: NOW)
        self.assertEqual((ev2["away"], ev2["pending_vms"], ev2["view"]), ({}, {}, {}))
        self.assertEqual(ev2["statuses"]["fast-1"]["status"], "TERMINATED")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
